"""A game's sites table: the named places of an engine's game, in ONE data file (docs/SITES.md).

    T = sitetable.load('my_game')        docs/sites/my_game.json
    T.site('plotter.entry')              -> the address (int); a KeyError names the missing site
    T.bank('plotter.entry')              -> the 128K bank or None
    T.check(snap)                        -> [(name, expected hex, found hex)] of sites whose bytes differ (the footprint test)
    T.accepts(snap)                      -> True when every code / data site matches (a detector may use this)
    T.equates()                          -> {SITE_<NAME>: value, HW_<NAME>: value}: names for the hook assembly
    T.defines()                          -> ['SITE_X=0x8000', ...] for sjasmplus -D (asm2profile does this when the profile
                                            hooks section has "sites": "<game>")

Engine module, hook assembly and verify module read this one table. Names are the shared vocabulary
(docs/sites/vocabulary.json) or start with `local.`. Format (JSON): {"game", "machine": "48K"|"128K", "also_machines": ["48K"]
(optional: 48K code whose first dump was saved on a 128K machine; dumps of it from a 48K one are the same game), "edition_of"
and "address_map" (reserved, ignored), "sites": [{"name", "kind": "code" (default) | "data" | "field" | "value", "addr" (int
or "0x.." string; field: "offset"; value: "value"), "bank" (128K), "bytes" (hex expected at addr in the UNPATCHED game),
"mask" (hex, same length: ff = compare, 00 = may vary, e.g. an absolute operand), "note"}]}.
A table is data and a dependency of its game (records `data`); the vocabulary is shared data.
"""
import glob
import json
import os
import re

from . import hwaddr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, 'docs', 'sites')
RESERVED = ('vocabulary', 'exemptions', 'grandfathered')       # files in docs/sites that are not game tables
KINDS = ('code', 'data', 'field', 'value')
MIN_SITE_BYTES = 4              # unmasked expected bytes a code / data site must hold
MIN_TABLE_BYTES = 16            # and the whole table
NAME_RE = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$')


def _int(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def vocabulary(directory=DIR):
    """-> {standard name: one-line meaning}"""
    with open(os.path.join(directory, 'vocabulary.json'), encoding='utf-8') as f:
        return json.load(f)['names']


def vocabulary_kinds(directory=DIR):
    """-> {standard name: allowed kinds}; a name without an entry may be code or data."""
    with open(os.path.join(directory, 'vocabulary.json'), encoding='utf-8') as f:
        return json.load(f).get('kinds', {})


def asm_name(name):
    """plotter.entry -> SITE_PLOTTER_ENTRY"""
    return 'SITE_' + name.upper().replace('.', '_')



def machine_of(snap):
    """'48K' / '128K' of a SkoolKit snapshot (.machine) or of the converter's own (.is128): a site check from a build step
    reported "machine: None" for a good 48K dump (seen in bulk runs)."""
    m = getattr(snap, 'machine', None)
    if m is None and hasattr(snap, 'is128'):
        m = '128K' if snap.is128 else '48K'
    return m

class Table:
    def __init__(self, data, directory=DIR):
        self.data = data
        self.game = data.get('game', '?')
        self.machine = data.get('machine')
        self.also = tuple(data.get('also_machines', ()))      # dumps of the same code saved on another machine type
        self.sites = {}
        for s in data.get('sites', []):
            self.sites[s['name']] = s
        self.directory = directory

    def with_directory(self, directory):
        self.directory = directory                  # where the vocabulary is, for problems()
        return self

    # ---- reading
    def _s(self, name):
        if name not in self.sites:
            raise KeyError('site %r is not in the %s sites table' % (name, self.game))
        return self.sites[name]

    def site(self, name):
        s = self._s(name)
        for k in ('addr', 'offset', 'value'):
            if k in s:
                return _int(s[k])
        raise KeyError('site %r has no address or value' % name)

    def bank(self, name):
        b = self._s(name).get('bank')
        return None if b is None else int(b)

    def expected(self, name):
        s = self._s(name)
        return bytes.fromhex(s['bytes']) if s.get('bytes') else b''

    # ---- footprint
    def effective(self, name):
        """Number of expected bytes of the site that are really compared (mask byte not 00)."""
        s = self._s(name)
        exp = self.expected(name)
        if not exp:
            return 0
        mask = bytes.fromhex(s['mask']) if s.get('mask') else b'\xff' * len(exp)
        return sum(1 for m in mask[:len(exp)] if m)

    def effective_total(self):
        return sum(self.effective(n) for n in self.sites)

    def check(self, snap):
        """-> mismatches [(name, expected, found)]; a table without machine, a snapshot without machine or of another
        type, a table too weak to identify anything: reported as 'machine' / 'table'."""
        out = []
        sm = machine_of(snap)
        if self.machine not in ('48K', '128K'):
            out.append(('machine', 'table declares none', str(sm)))
        elif sm != self.machine and sm not in self.also:
            out.append(('machine', self.machine, str(sm)))
        if self.effective_total() < MIN_TABLE_BYTES:
            out.append(('table', '>=%d compared bytes' % MIN_TABLE_BYTES, str(self.effective_total())))
        for name, s in self.sites.items():
            exp = self.expected(name)
            if not exp:
                continue
            mask = bytes.fromhex(s['mask']) if s.get('mask') else b'\xff' * len(exp)
            flat = sm == '48K' and self.machine == '128K'     # one address space: the address alone names the byte
            got = read(snap, self.site(name), len(exp), None if flat else self.bank(name))
            if got is None or len(got) < len(exp) or any((g ^ e) & m for g, e, m in zip(got, exp, mask)):
                out.append((name, exp.hex(), '' if got is None else bytes(got).hex()))
        return out

    def accepts(self, snap):
        """A detector's alternative to the single signature: machine type right and every expected byte of every
        site matches. A table with too few compared bytes accepts nothing."""
        return not self.check(snap)

    # ---- names for the assembler
    def equates(self):
        out = {}
        for name in self.sites:
            out[asm_name(name)] = self.site(name)
            if self.bank(name) is not None:
                out[asm_name(name) + '_BANK'] = self.bank(name)
        out.update({'HW_' + k: v for k, v in hwaddr.names().items()})
        return out

    def defines(self):
        return ['%s=0x%X' % (k, v) for k, v in sorted(self.equates().items())]

    def equ_text(self):
        """An include file: the same names as EQU lines."""
        return ''.join('%s EQU 0x%X\n' % (k, v) for k, v in sorted(self.equates().items()))

    # ---- table problems
    def problems(self, vocab=None, kinds_of=None):
        vocab = vocabulary(self.directory) if vocab is None else vocab
        kinds_of = vocabulary_kinds(self.directory) if kinds_of is None else kinds_of
        bad, seen = [], set()
        if self.machine not in ('48K', '128K'):
            bad.append('machine %r is not 48K or 128K (required)' % self.machine)
        for s in self.data.get('sites', []):
            n = s.get('name', '')
            if n in seen:
                bad.append('%s: name twice' % n)
            seen.add(n)
            if not NAME_RE.match(n):
                bad.append('%r: not a dotted lower-case name' % n)
            elif not (n in vocab or n.startswith('local.')):
                bad.append('%s: neither a standard name (docs/sites/vocabulary.json) nor local.<name>' % n)
            kind = s.get('kind', 'code')
            if kind not in KINDS:
                bad.append('%s: kind %r' % (n, kind))
                continue
            if n in vocab and kind not in kinds_of.get(n, ['code', 'data']):
                bad.append('%s: kind %s, the vocabulary allows %s' % (n, kind, '/'.join(kinds_of.get(n, ['code', 'data']))))
            key = {'field': 'offset', 'value': 'value'}.get(kind, 'addr')
            v = None
            try:
                v = _int(s[key])
                if kind in ('code', 'data') and not 0 <= v <= 0xFFFF:
                    bad.append('%s: addr out of range' % n)
            except (KeyError, ValueError, TypeError):
                bad.append('%s: %s missing or not a number' % (n, key))
            bank = None
            if s.get('bank') is not None:
                try:
                    bank = int(s['bank'])
                    if not 0 <= bank <= 7:
                        bad.append('%s: bank %r is not 0-7' % (n, s['bank']))
                except (ValueError, TypeError):
                    bad.append('%s: bank %r is not a number' % (n, s['bank']))
            if self.machine == '48K' and s.get('bank') is not None:
                bad.append('%s: a 48K table has no banks' % n)
            if self.machine == '128K' and kind in ('code', 'data') and bank is None and isinstance(v, int) and v >= 0xC000:
                bad.append('%s: a 128K site at 0xC000+ needs its bank' % n)
            if kind in ('code', 'data'):
                try:
                    b = bytes.fromhex(s.get('bytes', ''))
                except ValueError:
                    b = b''
                if not b:
                    bad.append('%s: bytes missing (hex of what the unpatched game holds there)' % n)
                try:
                    mask = bytes.fromhex(s['mask']) if s.get('mask') is not None else b'\xff' * len(b)
                except ValueError:
                    mask = None
                    bad.append('%s: mask is not hex' % n)
                if mask is not None and b:
                    if len(mask) != len(b):
                        bad.append('%s: mask and bytes differ in length' % n)
                    elif sum(1 for m in mask if m) < MIN_SITE_BYTES:
                        bad.append('%s: only %d compared bytes (mask), at least %d needed to identify a site%s' % (
                            n, sum(1 for m in mask if m), MIN_SITE_BYTES, '' if kind == 'code' else
                            ' (a variable whose bytes change: kind "value" with its address as the value, no bytes)'))
        if self.effective_total() < MIN_TABLE_BYTES:
            bad.append('the table compares %d bytes in all, at least %d needed' % (self.effective_total(), MIN_TABLE_BYTES))
        return bad


def read(snap, addr, n, bank=None):
    """n bytes at a 64K address (or at offset addr & 0x3FFF of RAM bank `bank`); None when out of range."""
    try:
        if bank is not None:
            banks = getattr(snap, 'banks', None)
            if banks is None:
                banks = getattr(getattr(snap, 'memory', None), 'banks', None)
            data = banks[bank] if banks is not None else snap.ram(bank)
            if data is None:                        # a banked site read from a snapshot without that bank (a 48K one)
                return None
            o = addr & 0x3FFF
            return bytes(data[o:o + n])
        if addr + n > 0x10000:
            return None
        mem = getattr(snap, 'memory', None)
        if mem is not None:                     # the 64K address space (SkoolKit snapshot, enginekit's synthetic ones)
            return bytes(mem[addr:addr + n])
        from . import enginekit
        rd = enginekit.peek(snap)
        return bytes(rd(addr + i) for i in range(n))
    except (IndexError, AttributeError, KeyError):
        return None


def load(game, directory=DIR):
    with open(os.path.join(directory, game + '.json'), encoding='utf-8') as f:
        return Table(json.load(f), directory)


def name_clash(names, neighbours=False):
    """The first pair where one site name is the start of another: the assembler's defines would substitute the short one inside
    the long one. neighbours: only pairs next to each other in order, the test finished games were built under (not made to
    fail afterwards)."""
    keys = sorted(_upper(n) for n in names)
    if neighbours:
        return next(((a, b) for a, b in zip(keys, keys[1:]) if b.startswith(a + '_')), None)
    for a in keys:                                      # every pair: `X`, `X0`, `X_B` puts a name between the two
        for b in keys:
            if b.startswith(a + '_'):
                return a, b
    return None


def _upper(name):
    return re.sub(r'[^A-Za-z0-9]', '_', name).upper()


def unclash_hint(game):
    return 'python -m nexclash.sites unclash %s' % game


def unclash(root, game):
    """Rename every site name that is the start of another (`X` -> `X.main`, or `X.on` beside an `X.off`) in the sites table
    (or its .planned form), the hook sources, the profile and the game's engine modules -> [(old, new)]. A game with a record
    keeps its names (ValueError)."""
    if os.path.exists(os.path.join(root, 'docs', 'records', game + '.json')):
        raise ValueError('%s has its record: a finished game keeps its names' % game)
    table = os.path.join(root, 'docs', 'sites', game + '.json')
    if not os.path.exists(table):
        table += '.planned'
    with open(table, encoding='utf-8') as f:
        names = [x['name'] for x in json.load(f).get('sites', [])]
    done = []
    for i, n in enumerate(list(names)):
        longer = [m for m in names if m != n and _upper(m).startswith(_upper(n) + '_')]
        if not longer:
            continue
        for tail in ('.on' if any(_upper(m).endswith('_OFF') for m in longer) else '.main', '.first', '.own'):
            new = n + tail
            u = _upper(new)
            if not any(_upper(m) == u or _upper(m).startswith(u + '_') or u.startswith(_upper(m) + '_') for m in names if m != n):
                break
        else:
            raise ValueError('%s: no free name beside %s: rename it by hand' % (game, n))
        names[i] = new
        done.append((n, new))
    tables = glob.glob(os.path.join(root, 'docs', 'sites', '*.json*'))
    others = [s for s in (os.path.basename(p).split('.')[0] for p in tables) if s.startswith(game + '_')]   # another game's files
    paths = [table, os.path.join(root, 'docs', 'profiles', game + '.json'), os.path.join(root, 'nexclash', game + '.py'),
             os.path.join(root, 'asm', game + '_hooks.asm')]
    paths += glob.glob(os.path.join(root, 'nexclash', game + '_*.py')) + glob.glob(os.path.join(root, 'asm', game + '_*.asm'))
    for path in sorted(set(paths)):
        stem = os.path.basename(path).split('.')[0]
        if not os.path.isfile(path) or any(stem == s or stem.startswith(s + '_') for s in others):
            continue
        with open(path, encoding='utf-8', newline='') as f:
            was = text = f.read()
        for n, new in done:
            text = re.sub(r'SITE_%s(?![A-Za-z0-9_])' % _upper(n), 'SITE_' + _upper(new), text)
            text = re.sub(r'(["\'])%s\1' % re.escape(n), lambda m: m[1] + new + m[1], text)
        if text != was:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
    return done


def load_any(game, directory=DIR):
    """A real table, else the DERIVED one (docs/sites/derived/<game>.json, tools/gen_sites.py): reference data for the
    footprint test of an existing engine, never a dependency of the game (records.sites_data ignores it)."""
    if os.path.exists(os.path.join(directory, game + '.json')):
        return load(game, directory)
    return load(game, os.path.join(directory, 'derived')).with_directory(directory)


def has_table(game, directory=DIR):
    return game not in RESERVED and os.path.exists(os.path.join(directory, game + '.json'))

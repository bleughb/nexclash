"""Poke sanity check: does each POKE of a trainer land on a byte the game keeps as a play value, or patch code that runs?

    python -m nexclash.pokecheck GAME.z80 --rzx R.rzx --pok FILE.pok [--only "Name,Name"] [--stop N]
    python -m nexclash.pokecheck GAME.z80 --rzx R.rzx --poke 0x9C40[,0x9C41] [--stop N]

One replay of the recording watches each POKE address. A POKE is one of:
- code: the byte is part of an instruction that ran (the trainer changes code; it must have run in the recording);
- value: a byte the game's own play code writes (a counter: lives, time, energy) and reads back;
and is SUSPICIOUS (never passed silently) when:
- no executed instruction holds it and no executed code wrote it (the game never keeps a value there in this recording:
  the wrong release, the wrong bank, or a byte read only at start),
- it sits in a table: one instruction read 16+ addresses around it (a walk over a pointer, graphics or level table; a POKE
  there changes data for every user of the table), or it is half of a word read as a pointer (LD rr,(nn) / the next byte
  of a pair loaded through HL),
- no read of it is followed by a screen write within READ_TO_SCREEN instructions (no HUD or display routine shows it): a
  warning, weaker than the others (a flag such as "invincible" is never shown).
Limits: one recording; 128K: addresses 0xC000 up are taken in the bank paged when each access happens, a .pok bank 0-7
line is checked only when that bank is paged; free run without --rzx (keys none) sees less. Game-independent.
"""
import argparse
import collections
import sys

from . import codescan

TABLE_SPAN = 16          # distinct addresses one instruction reads around the POKE: a table walk
READ_TO_SCREEN = 400     # instructions from a read of the value to a screen write: a display routine shows it


class Tracker:
    def __init__(self, addrs, banks=None):
        self.addrs = set(addrs)
        self.banks = banks or {}                     # addr -> 16K bank the .pok names at 0xC000 (128K), else any
        self.ran = bytearray(0x10000)                # instruction starts (CPU view)
        self.writers = collections.defaultdict(collections.Counter)    # addr -> pc -> writes
        self.readers = collections.defaultdict(collections.Counter)    # addr -> pc -> reads
        self.near = collections.defaultdict(set)     # pc that read a watched addr -> addresses it read within TABLE_SPAN*2
        self.lo, self.hi = min(self.addrs) - 2 * TABLE_SPAN, max(self.addrs) + 2 * TABLE_SPAN
        self.pending = {}                            # addr -> instructions left for a screen write after its read
        self.shown = collections.Counter()           # addr -> reads followed by a screen write
        self.screen_by = collections.defaultdict(collections.Counter)  # addr -> screen-writing pc after its read
        self.sim = None

    def on_sim(self, sim):
        self.sim = sim

    def _here(self, a, mem):
        b = self.banks.get(a)
        return b is None or a < 0xC000 or (getattr(mem, 'o7ffd', 0) & 7) == b

    def before(self, pc):
        self.ran[pc] = 1
        if self.pending:
            for a in list(self.pending):
                self.pending[a] -= 1
                if self.pending[a] <= 0:
                    del self.pending[a]

    def on_read(self, a, pc, mem):
        if a == pc or not self.lo <= a <= self.hi:
            return
        if a in self.addrs and self._here(a, mem):
            self.readers[a][pc] += 1
            self.pending[a] = READ_TO_SCREEN
        if len(self.near[pc]) <= 4 * TABLE_SPAN:
            self.near[pc].add(a)

    def on_write(self, a, v, pc, mem):
        if a in self.addrs and self._here(a, mem):
            self.writers[a][pc] += 1
        if 0x4000 <= a < 0x5B00 and self.pending:
            for x in self.pending:
                self.shown[x] += 1
                self.screen_by[x][pc] += 1
            self.pending.clear()


# One-byte values that, on an instruction's first byte, remove or redirect it: NOP, RET / RET cc, JR / JR cc, JP / CALL.
SKIP_OPS = {0x00: 'NOP', 0xC9: 'RET', 0x18: 'JR', 0xC3: 'JP', 0xCD: 'CALL', 0x10: 'DJNZ'}
SKIP_OPS.update({0xC0 + 8 * i: 'RET cc' for i in range(8)})
SKIP_OPS.update({0x20 + 8 * i: 'JR cc' for i in range(4)})


def judge(mem, t, a, value=None):
    """-> (verdict, [reasons]) for POKE address a (value: the byte it stores, if known) after the replay: verdict 'code',
    'value' or 'SUSPICIOUS'. In code the reason gives the byte offset inside the instruction and whether that byte is
    opcode or operand; a NOP / RET / JR / JP / CALL value on an operand byte is SUSPICIOUS (a trainer that removes or
    redirects an instruction stores it on the first byte; on an operand it only changes a number or an address)."""
    why, code = [], None
    for s in range(a - 3, a + 1):
        if 0 <= s < 0x10000 and t.ran[s] and s + codescan.length(mem, s) > a:
            code = s
            break
    if code is not None:
        off = a - code
        part = 'opcode' if off in codescan.opcode_offsets(mem, code) else 'operand'
        why = ['patches byte %d (%s) of the instruction at 0x%04X, which ran%s' % (off, part, code, ' (%s also wrote it: '
               'self-modifying)' % ', '.join('0x%04X' % p for p in sorted(t.writers[a])[:3]) if t.writers[a] else '')]
        if value in SKIP_OPS and part == 'operand':
            why.append('the value 0x%02X is %s as an opcode, but it lands on operand byte %d, not the first byte: it changes '
                       'a number or address there, it does not skip the instruction; check the address' % (value, SKIP_OPS[value], off))
            return 'SUSPICIOUS', why
        return 'code', why
    w = {pc: n for pc, n in t.writers[a].items() if t.ran[pc]}
    r = t.readers[a]
    bad = False
    if not w and not r:
        return 'SUSPICIOUS', ['nothing ran, read or wrote it in the recording: code for an event the recording does not reach (a '
                              'death, a level end, the game start) or data never used: unproven; record that event and check again']
    if not w:
        bad = True
        why.append('no executed code wrote it in the recording (read %d times): not a value the game keeps there' % sum(r.values()))
    else:
        why.append('written by %s' % ', '.join('0x%04X x%d' % x for x in sorted(w.items(), key=lambda x: -x[1])[:3]))
    walk = [pc for pc in r if len({x for x in t.near[pc] if abs(x - a) <= TABLE_SPAN}) >= TABLE_SPAN]
    if walk:
        bad = True
        why.append('inside a table: %s read %d+ addresses around it (a pointer, graphics or level table)' % (
            ', '.join('0x%04X' % p for p in walk[:3]), TABLE_SPAN))
    words = [pc for pc in r if mem[pc] in (0x2A,) or (mem[pc] == 0xED and mem[(pc + 1) & 0xFFFF] in (0x4B, 0x5B, 0x6B, 0x7B))
             or (mem[pc] in (0xDD, 0xFD) and mem[(pc + 1) & 0xFFFF] == 0x2A)]
    words += [pc for pc in t.readers.get(a - 1, {}) if mem[pc] in (0x2A,)]
    if words:
        bad = True
        why.append('read as part of a 16-bit word by %s (a pointer or a two-byte value: poke both bytes)' % ', '.join('0x%04X' % p for p in words[:3]))
    if r and not t.shown[a]:
        why.append('warning: no read of it was followed by a screen write (no HUD routine shows it; fine for a flag)')
    elif t.shown[a]:
        why.append('shown: a screen write by %s follows its reads' % ', '.join('0x%04X' % p for p, _ in t.screen_by[a].most_common(2)))
    if not r:
        why.append('never read in the recording')
        bad = True
    return ('SUSPICIOUS' if bad else 'value'), why


JUMPS = {0xC3, 0xCD} | set(range(0xC2, 0x100, 8)) | set(range(0xC4, 0x100, 8))        # JP / CALL nn: byte 1 is the target


def judge_site(mem, t, a):
    """A hook or patch site in code, after the replay -> ('start' | 'target' | 'INSIDE' | 'never ran', text)."""
    if t.ran[a]:
        return 'start', 'an instruction ran from here'
    for s in range(a - 1, a - 4, -1):
        if 0 <= s and t.ran[s] and s + codescan.length(mem, s) > a:
            if a == s + 1 and mem[s] in JUMPS:
                return 'target', 'the target of the JP / CALL at 0x%04X, which ran' % s
            return 'INSIDE', 'byte %d of the instruction at 0x%04X, which ran: a JP or CALL put here is not reached as code' % (a - s, s)
    return 'never ran', 'no instruction ran here: an event the recording does not reach, or not code'


def site_pokes(table):
    """A site table's code sites -> [(name, address, bank or None)]."""
    out = []
    for x in table.data.get('sites') or []:
        if x.get('kind', 'code') == 'code' and x.get('addr') is not None:
            out.append((x['name'], table.site(x['name']), table.bank(x['name'])))
    return out


def check(z80, rzx=None, pokes=(), stop=None, frames=None, sites=False):
    """pokes: [(name, address, bank or None[, value])] -> [(name, address, verdict, reasons)] after one replay. sites: they are
    hook sites (judge_site), not POKEs."""
    from .simrun import run, addr_view
    from skoolkit.snapshot import Snapshot
    t = Tracker([p[1] for p in pokes], {p[1]: p[2] for p in pokes if p[2] is not None})
    run(z80, [rzx] if isinstance(rzx, str) else rzx, t, frames=frames, stop=stop)
    mem = t.sim.memory if t.sim is not None and len(t.sim.memory) == 0x10000 else addr_view(Snapshot.get(z80))
    if sites:
        return [(p[0], p[1]) + judge_site(mem, t, p[1]) for p in pokes]
    return [(p[0], p[1]) + judge(mem, t, p[1], p[3] if len(p) > 3 else None) for p in pokes]


def pok_pokes(text, only=None):
    from .nxc import parse_pok
    out = []
    for name, lines in parse_pok(text):
        if only and name not in only:
            continue
        for bank, addr, value, orig in lines:
            out.append((name, addr, bank if bank < 8 and addr >= 0xC000 else None, value if 0 <= value < 256 else None))
    return out


def report(rows):
    lines = []
    for name, a, verdict, why in rows:
        lines.append('%-10s %s POKE 0x%04X (%d): %s' % (verdict, name, a, a, '; '.join(why)))
    n = sum(1 for r in rows if r[2] == 'SUSPICIOUS')
    lines.append('%d POKE(s), %d suspicious%s' % (len(rows), n, ': read the code at each before keeping it (a suspicious POKE '
                                                               'is reported, never passed)' if n else ''))
    return '\n'.join(lines)


def selfcheck():
    """Planted machine: a lives counter written and shown, a table byte walked by one reader, a byte never written, a code
    byte that ran."""
    bad = []
    mem = [0] * 0x10000
    mem[0x8000:0x8002] = [0x3E, 0x05]                                 # LD A,5 (its operand 0x8001 is a code POKE)
    t = Tracker([0x9000, 0x9100, 0x9200, 0x8001])
    for pc in (0x8000, 0x8100, 0x8200, 0x8300):
        t.ran[pc] = 1
    t.on_write(0x9000, 3, 0x8100, mem)                                # lives: written by play code ...
    t.on_read(0x9000, 0x8200, mem)                                    # ... read ...
    t.on_write(0x4000, 0xFF, 0x8300, mem)                             # ... then a screen write: shown
    for x in range(0x9100 - 20, 0x9100 + 20):                         # a table walk by 0x8300
        t.on_read(x, 0x8300, mem)
    t.on_write(0x9100, 1, 0x8100, mem)
    t.on_read(0x9200, 0x8200, mem)                                    # read, never written
    got = {a: judge(mem, t, a) for a in (0x9000, 0x9100, 0x9200, 0x8001)}
    if got[0x9000][0] != 'value' or not any('shown' in w for w in got[0x9000][1]):
        bad.append('pokecheck: lives counter %r' % (got[0x9000],))
    if got[0x9100][0] != 'SUSPICIOUS' or not any('table' in w for w in got[0x9100][1]):
        bad.append('pokecheck: table byte %r' % (got[0x9100],))
    if got[0x9200][0] != 'SUSPICIOUS' or not any('no executed code wrote' in w for w in got[0x9200][1]):
        bad.append('pokecheck: never-written byte %r' % (got[0x9200],))
    if got[0x8001][0] != 'code' or 'byte 1 (operand)' not in got[0x8001][1][0]:
        bad.append('pokecheck: code byte %r' % (got[0x8001],))
    if judge(mem, t, 0x8001, 0xC9)[0] != 'SUSPICIOUS':
        bad.append('pokecheck: a RET value on an operand byte passed')
    mem[0x8010] = 0x35                                                # DEC (HL), NOPed out on its first byte
    t.ran[0x8010] = 1
    if judge(mem, t, 0x8010, 0x00)[0] != 'code' or 'byte 0 (opcode)' not in judge(mem, t, 0x8010, 0)[1][0]:
        bad.append('pokecheck: NOP on an opcode byte %r' % (judge(mem, t, 0x8010, 0),))
    mem[0x8020:0x8025] = [0x06, 0x05, 0xCD, 0x00, 0x90]                 # LD B,5 / CALL 0x9000
    t.ran[0x8020] = t.ran[0x8022] = 1
    got = [judge_site(mem, t, x)[0] for x in (0x8020, 0x8021, 0x8023, 0x8024, 0x8030)]
    if got != ['start', 'INSIDE', 'target', 'INSIDE', 'never ran']:
        bad.append('pokecheck: hook sites %r' % got)
    rows = pok_pokes('NInfinite lives\nZ 8 36864 0 3\nNPage\nM 3 49152 1 0\nZ 8 37120 0 0\nY\n')
    if rows != [('Infinite lives', 0x9000, None, 0), ('Page', 0xC000, 3, 1), ('Page', 0x9100, None, 0)]:
        bad.append('pokecheck: .pok lines %r' % rows)
    if 'SUSPICIOUS' not in report([('x', 1, 'SUSPICIOUS', ['y'])]):
        bad.append('pokecheck: report hides a suspicious POKE')
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.pokecheck', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('--rzx', action='append', help='recording(s) of play (strongly advised)')
    ap.add_argument('--pok', help='a .pok file')
    ap.add_argument('--only', help='trainers to check, comma-separated, as the .pok names them')
    ap.add_argument('--poke', help='addresses, comma-separated (0x hex or decimal), each optionally =VALUE')
    ap.add_argument('--sites', metavar='GAME', help='docs/sites/GAME.json: is each code site the first byte of an instruction that ran')
    ap.add_argument('--stop', type=int, help='frames per recording')
    ap.add_argument('--frames', type=int, help='free run frames without --rzx (default 500)')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('pokecheck selfcheck %s' % ('OK' if not bad else 'FAIL %s' % bad))
        return 1 if bad else 0
    if not a.z80 or not (a.pok or a.poke or a.sites):
        ap.error('give GAME.z80 and --pok FILE, --poke ADDR or --sites GAME')
    if a.sites:
        from . import sitetable
        rows = check(a.z80, a.rzx, site_pokes(sitetable.load(a.sites)), a.stop, a.frames, sites=True)
        for name, at, verdict, why in rows:
            print('%-9s %s 0x%04X: %s' % (verdict, name, at, why))
        n = sum(1 for r in rows if r[2] == 'INSIDE')
        print('%d code site(s), %d inside an instruction, %d never ran' % (len(rows), n, sum(1 for r in rows if r[2] == 'never ran')))
        return 1 if n else 0
    pokes = []
    if a.pok:
        with open(a.pok, encoding='latin-1') as f:
            pokes += pok_pokes(f.read(), [x.strip() for x in a.only.split(',')] if a.only else None)
    if a.poke:
        pokes += [('poke', int(x.split('=')[0], 0), None, int(x.split('=')[1], 0) if '=' in x else None) for x in a.poke.split(',')]
    rows = check(a.z80, a.rzx, pokes, a.stop, a.frames)
    print(report(rows))
    return 1 if any(r[2] == 'SUSPICIOUS' for r in rows) else 0


if __name__ == '__main__':
    sys.exit(main())

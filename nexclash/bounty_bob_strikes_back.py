"""Bounty Bob Strikes Back! (U.S. Gold 1985, 48K): Bob, mutants, lifts, the hoist's cage and the cannon as hardware sprites.
Facts and design: games/bounty_bob_strikes_back.md; hooks: asm/bounty_bob_strikes_back_hooks.asm; the game's places:
docs/sites/bounty_bob_strikes_back.json (no game address stands in this module).

One plotter draws everything through a few draw bodies. In the build the bodies that draw figures store the scenery back (CP for
XOR / OR: the same time, fetches and registers) and figures colour no cell, so the screen holds the bare scenery. The figures are
ready-made pictures, made here from the game's own graphics at build time, all in sprite memory from the start: 1 body, 2 the gaps
inside, 3 the outline, 4-15 free for painting. A figure the game XORs comes in, and goes when it is XORed at the same place again.

Verify: the original and the patched code from the same recorded state at every patched place: registers (R too), memory, the bare
scenery, the time, and the sprite layer dot for dot against the bytes the original's plotter was given (never the build's tables).
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, startpics, tailplace, visiblecheck

GAME = 'bounty_bob_strikes_back'
T = sitetable.load(GAME)
S = T.site

RAM, PAGE = hwaddr.BANK_SIZE, 0x2000                    # not-address: a Next memory page
ALT_PAGE, SPAGE, LIB_PAGE = 24, 25, 26                  # not-address: Next pages: alt ROM image, the asm's SPAGE, LIB
ROM_ORG = 0x2800                                        # not-address: the hooks' origin in the alt ROM image (asm ORG)
ROM_REACH = (0x3800, 0x4000)                            # not-address: ROM the game reads: plot addresses above the screen's top
STATE = 6 * PAGE                                        # not-address: slot 6, where the state page stands in a hook
SCREEN_END = hwaddr.ATTR + 0x300                        # not-address: end of the screen memory
XOR, BOB, PUT, DIE = S('local.xor.body'), S('local.bob.body'), S('local.bob.putback'), S('local.bob.dying')
CLR, SCR, BLD, PLOT = S('screen.clear'), S('local.screen.scroll'), S('local.build.draw.call'), S('plotter.entry')
PASS, PASS_TO = S('local.pass'), S('local.first_routine')
AT, GR, DATA, BACK = S('local.plot.at'), S('local.plot.graphic'), S('local.plot.data'), S('local.plot.back')
WID, ROWS, TABLE, DISPATCH = S('local.plot.width'), S('local.plot.rows'), S('local.plot.table'), S('local.plot.dispatch')
TAIL = S('local.tail.free')
HIGH_SCORES = 0xC000                                    # not-address: callers up there: the high-score screen's machine
# place: (site, hook, bytes replaced, name)
HOOKS = {XOR: ('local.xor.body', 'e_xor', 4, 'XOR draws'), BOB: ('local.bob.body', 'e_bob', 4, 'Bob draws'),
         PUT: ('local.bob.putback', 'e_put', 3, 'put-backs'), DIE: ('local.bob.dying', 'e_die', 4, 'teleport dots'),
         CLR: ('screen.clear', 'e_clr', 3, 'screen clears'), SCR: ('local.screen.scroll', 'e_scr', 5, 'scrolls'),
         BLD: ('local.build.draw.call', 'e_build', 3, 'build draws'),
         PASS: ('local.pass', 'e_pass', 3, 'passes')}
NLIVE = 40                                              # not-address: the asm's places
SWAPS = (('local.bob.composite', 1, 0xBE), ('local.bob.composite', 5, 0xBE), ('local.attr.store', 0, 0xBE))     # not-address: CP opcodes
INTERIORS = {a + k: a for a, h in HOOKS.items() for k in range(1, h[2])}
CMP = hooklib.CMP_R                                     # R included: the game draws its chances from it
DEAD = 8                                                # not-address: game stack bytes below SP a hook may use
FAST = 6.5                                              # 28 MHz over 3.5 with the memory's waits, the slower core's
RSP, RPC, RT = 12, 24, 25                               # not-address: simulator register indexes

# ---- the pictures ----------------------------------------------------------------------------------------------------------
CANNON, CAGE = 115, 63                                  # not-address: graphic numbers
KINDS = {'bob': (0, 16, 1, 2, 3, 4, 17, 18, 23, 24), 'mutant': (30, 33), 'mutant_yellow': (28, 29, 31, 32),
         'lift': (74, 116, 117, 121, 64), 'cage': (CAGE,), 'cannon': (CANNON,)}         # not-address: graphic numbers
KIND_NO = {'bob': 4, 'mutant': 1, 'mutant_yellow': 1, 'lift': 1, 'cage': 2, 'cannon': 3}       # the asm's kinds
FIRST = {2: 100, 3: 104, 4: 124}                        # not-address: first sprites (the asm's CAGESPR, CANSPR, BOBSPR)
BODY, INSIDE, OUTLINE = 1, 2, 3
WHITE, GREEN, YELLOW, BLACK = 0xB6, 0x14, 0xFC, 0x00    # colours, RRRGGGBB
ROWS_OF = ('bob', 'mutant', 'mutant_yellow', 'lift', 'cannon')                          # palette rows
ROW_KIND = {'cage': 'lift'}
COLOUR_OF = {'bob': WHITE, 'mutant': GREEN, 'mutant_yellow': YELLOW, 'lift': WHITE, 'cannon': GREEN}
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)         # not-address: entries 4-15: the computer's colours
OUTLINED = ('bob', 'mutant', 'mutant_yellow')           # lifts, cage and cannon have the room, not the dots
SMALL_GAP = 24                                          # not-address: dots: a closed gap up to this size belongs to the figure


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_bounty_bob_strikes_back(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0]))
    return T.accepts(snap)


def record(get, g):
    """Address of a graphic's record: width in bytes, lines, dots across, shift, then the lines."""
    e = TABLE + 4 + 4 * g
    return TABLE + (get(e) | get(e + 1) << 8)


def dots(get, at, w, h, shift):
    """The lines as they lie in memory, moved back by their shift -> dots."""
    np = _np()
    rows = [int.from_bytes(bytes(get(at + r * w + b) for b in range(w)), 'big') << shift & (1 << 8 * w) - 1 for r in range(h)]
    return np.unpackbits(np.array([list(r.to_bytes(w, 'big')) for r in rows], np.uint8), axis=1).astype(bool)


def graphic(get, g):
    r = record(get, g)
    return dots(get, r + 4, get(r), get(r + 1), get(r + 3) & 7)


def beside(d):
    """Dots up, down, left or right of a dot."""
    np = _np()
    p = np.pad(d, 1)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def look(ink, outlined=True):
    """Ink with a margin of one dot -> the picture: body, closed small gaps, outline."""
    np = _np()
    d = np.pad(ink, 1)
    out = np.zeros(d.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = True, True, True, True
    out &= ~d
    while True:
        more = (out | beside(out)) & ~d
        if (more == out).all():
            break
        out = more
    gap, left = np.zeros(d.shape, bool), ~d & ~out
    while left.any():                       # each closed gap on its own: a large one (the cage) is a window
        one = np.zeros(d.shape, bool)
        one[tuple(np.argwhere(left)[0])] = True
        while True:
            more = (one | beside(one)) & left
            if (more == one).all():
                break
            one = more
        left &= ~one
        if one.sum() <= SMALL_GAP:
            gap |= one
    img = d * BODY + gap * INSIDE
    if outlined:
        img[beside(d) & (img == 0)] = OUTLINE
    return img.astype(np.uint8)


class Art:
    """Every picture cut into patterns, and the hook's table. cmap: a painted map (recolour)."""

    def __init__(self, get, cmap=None):
        np = _np()
        self.tiles, self.at, self.boxes, self.table, self.kind = [], {}, {}, bytearray(256 * 8), {}     # not-address: entries, bytes
        used = set()
        for kind, numbers in KINDS.items():
            for g in numbers:
                ink = graphic(get, g)
                ink = ink[:, :int(np.nonzero(ink.any(0))[0].max()) + 1]
                img = look(ink, kind in OUTLINED)
                for (y, x), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, g)):
                    if y < img.shape[0] and 8 * x < img.shape[1]:
                        part = img[y, 8 * x:8 * x + 8]
                        new = np.array(v[:len(part)], np.uint8)
                        part[:] = np.where((new > 0) & (part > 0), new, part)
                        used.add((kind, g, y, x))
                down, across = -(-img.shape[0] // 16), -(-img.shape[1] // 16)
                full = np.zeros((16 * down, 16 * across), np.uint8)
                full[:img.shape[0], :img.shape[1]] = img
                first = len(self.tiles)
                for ty in range(down):
                    for tx in range(across):
                        q = full[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
                        self.tiles.append((q[:, 0::2] << 4 | q[:, 1::2]).tobytes())
                self.at['%s:%d' % (kind, g)] = (across, list(range(first, len(self.tiles))))
                self.boxes[g], self.kind[g] = full, kind
                row = ROWS_OF.index(ROW_KIND.get(kind, kind))
                self.table[8 * g:8 * g + 8] = bytes((KIND_NO[kind], first, 16 * row, 0, across, down)) + (record(get, g) + 3).to_bytes(2, 'little')
        left = set(cmap or {}) - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))
        if len(self.tiles) > 120:                       # not-address: eight stay for the cut Bob (the asm's CROP, CROP2)
            raise ValueError('%d patterns, 120 places' % len(self.tiles))


def recipe(art, get, cmap=None):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule on each graphic's own lines"""
    np = _np()
    ink, gap, line, org = 1, 2, 4, 16                   # org: where the picture's margin stands on the canvas

    def rule(edge):
        def steps(q):
            if edge:
                q.near(ink, ink | gap, line)
            q.map({ink: BODY, gap: INSIDE, line: OUTLINE}, 0)
        return steps
    r = startpics.Recipe()
    for kind, numbers in KINDS.items():
        for g in numbers:
            at = record(get, g)
            w, h, shift = get(at), get(at + 1), get(at + 3) & 7
            shown = graphic(get, g)
            shown = shown[:, :int(np.nonzero(shown.any(0))[0].max()) + 1]
            across, tiles = art.at['%s:%d' % (kind, g)]
            r.size(org + max(8 * w, shown.shape[1]) + 2, org + h + 2)
            r.read(ink, at + 4, w, h, x=org + 1 - shift, y=org + 1)
            if shift:
                r.keep(org + 1 - shift, org + 1, shift, h)          # the dots moved out of their bytes are none
            gaps = [(org + x, org + y) for n, (x, y) in startpics.closed(np.pad(shown, 1)) if n <= SMALL_GAP]
            if gaps:                                    # a larger one is a window (the cage)
                r.fill(gaps, ink | gap, 0, gap)
            r.piece('outlined' if kind in OUTLINED else 'plain', rule(kind in OUTLINED))
            rows = [(org + 8 * k[3], org + k[2], v) for k, v in (cmap or {}).items() if k[:2] == (kind, g) and any(v)
                    and k[2] < shown.shape[0] + 2 and 8 * k[3] < shown.shape[1] + 2]
            if rows:
                r.paint(rows)
            r.dest(LIB_PAGE // 2, 128 * tiles[0])       # not-address: bytes of a pattern
            r.cut([(org + 16 * (i % across), org + 16 * (i // across)) for i in range(len(tiles))])
    return r


def palette():
    return b''.join(bytes((c, 1 if c & 3 else 0)) for k in ROWS_OF for c in (0, COLOUR_OF[k], BLACK, BLACK, *FREE))


# ---- the patch ---------------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Bounty Bob figures -> hardware sprites (the draw bodies leave the bare scenery; ready-made pictures)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game reads 0x5B00-0x5BFF (30 bytes); NEXLOAD overwrites it
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label: bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap = prof or load_profile(), cmap
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code_at = y['page_end'] - len(h['page']) // 2
        parts = {k: (bytearray.fromhex(h[k]), o) for k, o in (('rom', ROM_ORG), ('page', code_at), ('setup', self.setup_call))}

        def put(key, at, data):
            b, org = parts[key]
            b[at - org:at - org + len(data)] = data
        put('setup', y['colours'], palette())
        for k, v in (poke or {}).items():
            put('rom' if y[k] < RAM else 'page', y[k], v)
        self.rom_code, self.page_code, self.stub_extra = (bytes(parts[k][0]) for k in ('rom', 'page', 'setup'))
        self.code_at, self.tail_addr = code_at - STATE, TAIL
        regs = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, regs), (ROM_ORG, regs + 20)
        rom = rom48()
        if not PAGE <= ROM_ORG < regs + 20 <= ROM_REACH[0]:
            raise ValueError('the hooks reach the ROM bytes the game reads')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (site, sym, n, _name) in HOOKS.items():
            if a not in unhook:
                new = (b'\xcd' if a in (BLD, PASS) else b'\xc3') + y[sym].to_bytes(2, 'little')
                self.sites.append((a, T.expected(site)[:n], new.ljust(n, b'\0')))
        self.sites += [(S(n) + k, T.expected(n)[k:k + 1], bytes((v,))) for n, k, v in SWAPS if (n, k) not in unhook]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, get):
        self.art = Art(get, self.cmap)
        st = bytearray(PAGE)
        st[0x400:0xC00] = self.art.table                # not-address: the asm's PICT
        st[self.code_at:self.code_at + len(self.page_code)] = self.page_code
        tiles = b''.join(self.art.tiles).ljust(2 * PAGE, b'\0')
        self.pages = {SPAGE: bytes(st), LIB_PAGE: tiles[:PAGE], LIB_PAGE + 1: tiles[PAGE:]}
        self.start_pictures = recipe(self.art, get, self.cmap)

    def apply(self, snap):
        if not is_bounty_bob_strikes_back(snap):
            raise ValueError('Not the supported Bounty Bob Strikes Back! snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.pages[SPAGE], LIB_PAGE // 2: self.pages[LIB_PAGE] + self.pages[LIB_PAGE + 1]}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------
COLOURS = 'docs/profiles/bounty_bob_strikes_back_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(LIB_PAGE // 2,), body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:graphic:line,byte of the picture (its margin included); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind, int(n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' graphics, whatever their shift."""
    d = hashlib.md5()
    for kind, numbers in KINDS.items():
        for g in numbers:
            d.update(b'%d' % g + graphic(peek, g).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': GAME + '-1: KIND:graphic:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or LIB_PAGE // 2 not in have:
        raise ValueError('not a Bounty Bob sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): KIND:graphic."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    good, patch = True, Patch(cmap=colour_map())
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.tail_addr = TAIL
    for label, tail, p in (('Plain', '', plain), ('Sprites', '_sprites', patch)):
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, p) + tailplace.boot_check(path, z80, p, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say(tailplace.line(p.info))
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, patch


# ---- the verifier: what the screen must show, from the bytes the original's plotter was given ----------------------------------
def place(at, shift):
    """Screen address and shift -> the plot's first dot (one line above the screen: line -1)."""
    lo, hi = at & 0xFF, at >> 8
    y = (hi & 0x18) << 3 | (lo & 0xE0) >> 2 | hi & 7
    return (lo & 31) * 8 + shift, y - 256 if y >= 192 else y                            # not-address: 192 lines


class Figures:
    """The figures the original has on its screen. A picture is made from the plotter's bytes at the draw."""
    looks = {}

    def __init__(self):
        self.on, self.bob, self.rise = collections.OrderedDict(), None, 0
        self.ix = {}                    # key -> the game's IX at the draw: the figure's record
        self.gone, self.bobgone = [], None      # wiped and still allowed on show: [ix, row, key, picture, pass marks], [(key, picture), marks]

    def copy(self):
        f = Figures()
        f.on, f.bob, f.rise, f.ix = collections.OrderedDict(self.on), self.bob, self.rise, dict(self.ix)
        f.gone, f.bobgone = [list(q) for q in self.gone], self.bobgone and list(self.bobgone)
        return f

    def picture(self, v, g, kind):
        """-> (place, dots): the bytes the body was given, as they lie at their shift, cut where the draw is cut."""
        np = _np()
        w, h, data, at = v[WID], v[ROWS], v[DATA] | v[DATA + 1] << 8, v[AT] | v[AT + 1] << 8
        rec = record(v.__getitem__, g)
        shift = v[rec + 3] & 7                          # not-address: a record's shift byte
        first = (data - rec - 4) // w
        key = g, shift, first, h, bytes(v[rec:rec + 4 + w * v[rec + 1]])
        if key not in self.looks:
            ink = dots(v.__getitem__, rec + 4, w, v[rec + 1], shift)
            img = look(ink, kind in OUTLINED)
            if (first, h) != (0, v[rec + 1]):           # cut: the lines drawn alone
                keep = np.zeros(img.shape[0], bool)
                keep[first + 1:first + 1 + h] = True
                img[~keep] = 0
            self.looks[key] = img
        x, y = place(at, shift)
        return (g, at, shift, first, h), (x - 1, y - 1 - first, self.looks[key], ROWS_OF.index(ROW_KIND.get(kind, kind)))

    def plot(self, v, kind, g, ix=0):
        """An XOR draw: a wipe when it stands there already (the picture may stay until drawn again, two pass marks at most), else
        a draw: it takes over from a wiped figure of the same record and colour row."""
        key, pic = self.picture(v, g, kind)
        if kind == 'bob':
            if self.bob and self.bob[0] == key:
                self.wipe_bob()
            else:
                self.bob, self.bobgone = (key, pic), None
            return
        single = kind in ('cage', 'cannon')
        if key in self.on:
            self.gone.append([self.ix.pop(key, ix), pic[3], key, self.on.pop(key), 0])
            return
        if single:
            for k in [k for k in self.on if k[0] == g]:
                del self.on[k]
            self.gone = [q for q in self.gone if q[2][0] != g]
        else:
            listed = [q for q in self.gone if q[2][0] not in (CAGE, CANNON)]
            old = next((q for q in listed if q[:2] == [ix, pic[3]]), None)
            if old is None and listed and len(listed) + sum(k[0] not in (CAGE, CANNON) for k in self.on) >= NLIVE:
                old = listed[0]
            if old is not None:
                self.gone = [q for q in self.gone if q is not old]
        self.on[key], self.ix[key] = pic, ix

    def wipe_bob(self):
        if self.bob:
            self.bobgone, self.bob = [self.bob, 0], None

    def drop_bob(self):
        self.bob = self.bobgone = None

    def mark(self):
        """A pass begins: what was wiped a whole pass ago and not drawn again is gone."""
        for q in self.gone:
            q[4] += 1
        self.gone = [q for q in self.gone if q[4] < 2]
        if self.bobgone:
            self.bobgone = [self.bobgone[0], self.bobgone[1] + 1] if self.bobgone[1] < 1 else None

    def scroll(self):
        self.rise = max(self.rise - 1, 0)

    def _all(self):
        front = self.bob or (self.bobgone and self.bobgone[0])
        return [(q[2], q[3]) for q in self.gone] + list(self.on.items()) + ([front] if front else [])

    def clear(self, level):
        """A level is built in black below the screen's edge and rises into view, a character row a scroll."""
        self.__init__()
        self.rise = 24 if level else 0          # not-address: character rows

    def layer(self):
        """(the dots of the figures, the dots under more than one): 224 x 320, 32 dots of room round the screen."""
        np = _np()
        img, two = np.zeros((288, 352), np.uint8), np.zeros((288, 352), bool)           # not-address: dots
        for x, y, p, row in (q for _k, q in self._all()):
            y += 8 * self.rise
            if y > 220:                                 # not-address: wholly below
                continue
            ys, xs = slice(y + 32, y + 32 + p.shape[0]), slice(x + 32, x + 32 + p.shape[1])
            box, up = img[ys, xs], p > 0
            two[ys, xs] |= up & (box > 0)
            box[up] = 16 * row + p[up]
        front = self.bob or (self.bobgone and self.bobgone[0])
        if front:
            x, y, p, _r = front[1]
            two[y + 32 + 8 * self.rise:, x + 32:][:p.shape[0], :p.shape[1]][(p > 0)[:max(0, 256 - y - 8 * self.rise)]] = False  # he is in front of all
        return img, two


def shown(nx):
    """The machine's sprite layer, the same way."""
    np = _np()
    img = np.zeros((288, 352), np.uint8)                # not-address: dots
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        raw = np.frombuffer(bytes(nx.pattern[p * 128:p * 128 + 128]), np.uint8).reshape(16, 8)
        d = np.stack([raw >> 4, raw & 15], 2).reshape(16, 16)
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        if y >= 288:                                    # not-address: below everything
            continue
        box = img[y:y + 16, x:x + 16]
        d = d[:box.shape[0], :box.shape[1]]
        box[d > 0] = (a[2] & 0xF0) + d[d > 0]
    return img


class Next(hooklib.NextModel):
    """hooklib's Next with slots 6 and 7."""

    def __init__(self, sim, patch, **k):
        self.store = {p: bytearray(b) for p, b in patch.pages.items()}
        self.slots = {6: 0, 7: 1}                       # not-address: slots: the game's own pages in a 48K layout
        hooklib.NextModel.__init__(self, sim, **k)
        self.write_port(None, hwaddr.PORT_NEXT_REG_SELECT, 7)      # as the start-up and every hook leave it
        self.pattern[:len(patch.art.tiles) * 128] = b''.join(patch.art.tiles)           # not-address: as the start-up left them

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        self.store[old] = bytearray(mem[at:at + PAGE])
        mem[at:at + PAGE] = self.store[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x56, 0x57):                         # not-address: slots 6 and 7
            self.slot_to(reg - 0x50, v)                 # not-address: NextReg number


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.speed = patch, speed
        self.rom, self.rom_p = bytes(rom48()), bytes(rom48())[:PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST)
        self.nx.nr[0x56], self.nx.nr[0x57] = 0, 1       # not-address: slots 6 and 7 in a 48K layout
        self.fig = Figures()
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.frame, self.played, self.seen = [], collect, 0, False, set()
        # the replay plays the game over Sinclair's ROM: what the game can read there must be the same in the build's
        lo, hi = ROM_REACH
        if self.rom[lo:hi] != self.rom_p[lo:hi]:
            self.fail('ROM the game reads differs in the build')

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, _sim=None):
        self.frame += 1

    def on_pc(self, pc, sim):
        if pc in HOOKS:
            self.played = True                  # the original's screen is whole: made-up states have none
            self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))               # not-address: 64K

    def patched(self, pc, R, mem, stop, sp):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        r[RPC], low = pc, R[RSP]
        for _ in range(400000):                 # not-address: instruction budget
            if r[RPC] == stop and r[RSP] == sp:
                self.depth = R[RSP] - low
                return None
            ops[m[r[RPC]]]()
            if RAM < r[RSP] < STATE:
                low = min(low, r[RSP])
        return 'the patched code did not come back'

    def figure(self, pc, v):
        """What the plot is: a kind of figure, or None (scenery, digits, prizes: the screen's)."""
        g = v[GR]
        kind = next((k for k, n in KINDS.items() if g in n), None)
        return g, kind

    def step(self, pc, R, mem, speed=None):
        np, c, nx = _np(), self.c, self.nx
        name = HOOKS[pc][3]
        c[name] += 1
        n, sp = HOOKS[pc][2], R[RSP]
        stop = pc + n
        g, kind = self.figure(pc, mem)
        ret = mem[sp] | mem[sp + 1] << 8
        if pc == PASS:                          # the replaced CALL, to its routine
            stop, sp = PASS_TO, sp - 2
        if pc in (XOR, BOB):                    # with the draw body, to the caller's return
            stop, sp = ret, sp + 2
            if pc == XOR and ret >= HIGH_SCORES:
                kind = None
        if self.collect and (pc, kind, g in (0, 16)) not in {s[3] for s in self.states[-400:]} or (
                self.collect and sum(s[3][0] == pc and s[3][1] == kind for s in self.states) < self.collect):
            self.states.append((pc, list(R), mem, (pc, kind, g in (0, 16)), nx_state(nx), self.fig.copy()))
        om, oR = quick_run(mem, R, pc, stop)
        clock, start = nx.nr[7] & 3, nx.now()
        del nx.events[:]
        nx.real, nx.t_last = start, R[RT]
        try:
            bad = self.patched(pc, R, mem, stop, sp)
        except Exception as e:                  # a broken hook running away (a negative control)
            bad = 'the patched code crashed: %s' % str(e)[:80]
        if bad:
            self.fail('%s: did not return' % name, (bad,))
            return
        took = nx.now() - start
        m, r = self.sim.memory, self.sim.registers
        c['T original'] += oR[RT] - R[RT]
        c['T build'] += took
        c['T added by ' + name] += took - (oR[RT] - R[RT])
        cmp = [i for i in CMP if pc != BLD or g != CANNON or i in (8, 9, 10, 11, RSP)]       # not-address: IX, IY, SP: the rest is loaded anew
        diff = [(i, oR[i], r[i]) for i in cmp if oR[i] != r[i]]
        if diff:
            self.fail('%s: registers' % name, diff[:4])
        if nx.nr.get(7, 0) & 3 != clock:
            self.fail('%s: speed not put back' % name, (clock, nx.nr.get(7, 0)))
        if nx.slots != {6: 0, 7: 1} or nx.sel != 7:
            self.fail('%s: a page or the NextReg selection left' % name, (dict(nx.slots), nx.sel))
        if self.depth > (DEAD if pc != BLD else 14):                       # not-address: bytes of the game's stack
            self.fail('%s: stack' % name, (self.depth,))
        if bytes(m[:RAM]) != self.rom_p:
            if pc not in (XOR, BOB) or mem[AT + 1] >= 0x40:         # not-address: the game's own plot over the top edge is lost, as in a ROM
                self.fail('%s: the ROM image was written' % name)
            m[:RAM] = self.rom_p
        a, b = np.frombuffer(bytes(om[0:0x10000]), np.uint8).copy(), np.frombuffer(bytes(m[0:0x10000]), np.uint8).copy()   # not-address: 64K
        was = np.frombuffer(mem, np.uint8)
        for q, _old, new in self.patch.sites:
            b[q:q + len(new)] = a[q:q + len(new)]
        a[sp - 32:sp] = b[sp - 32:sp] = 0                                                  # not-address: dead stack
        d = np.nonzero(a[SCREEN_END:] != b[SCREEN_END:])[0]
        if len(d):
            self.fail('%s: memory' % name, [hex(SCREEN_END + int(i)) for i in d[:4]])
        scr = slice(RAM, SCREEN_END)
        want = a[scr]
        if pc == XOR and kind or pc == BLD and g == CANNON:
            want = was[scr]                     # a figure: not on the screen
        elif pc == BOB:                         # his place: the scenery the game kept
            want, back = was.copy(), mem[BACK] | mem[BACK + 1] << 8
            x, y = place(mem[AT] | mem[AT + 1] << 8, 0)
            w = mem[WID]
            for i in range(mem[ROWS]):
                if 0 <= y + i < 192:            # not-address: lines
                    q = hwaddr.SCREEN | (y + i & 0xC0) << 5 | (y + i & 7) << 8 | (y + i & 0x38) << 2 | x // 8
                    want[q:q + w] = was[back + i * w:back + i * w + w]
            want = want[scr]
        if (want != b[scr]).any():
            self.fail('%s: the screen' % name, (int((want != b[scr]).sum()),))
        if pc == XOR and kind:
            self.fig.plot(mem, kind, g, R[8] << 8 | R[9])                  # not-address: IX
        elif pc == PASS:
            self.fig.mark()
        elif pc == BLD and g == CANNON:
            self.fig.plot(bytes(a[:]), 'cannon', g)
        elif pc == BOB:
            self.fig.bob, self.fig.bobgone = self.fig.picture(mem, g, 'bob'), None
        elif pc == PUT:
            self.fig.wipe_bob()
        elif pc == DIE:
            self.fig.drop_bob()
        elif pc == CLR:
            outer = mem[R[RSP] + 2 & 0xFFFF] | mem[R[RSP] + 3 & 0xFFFF] << 8
            self.fig.clear(ret == S('local.build.clear.call') + 3 and outer == S('local.level.rise.call') + 3)
        elif pc == SCR:
            self.fig.scroll()
        self.compare(name, was, a)

    def compare(self, name, was, now):
        np, c = _np(), self.c
        want, two = self.fig.layer()
        have = shown(self.nx)
        see = np.zeros(want.shape, bool)
        see[32:224, 32:288] = True              # not-address: the screen
        bad = (want != have) & see & ~(two & (have > 0))
        c['sprite dots compared'] += int((want > 0).sum())
        on = sum(1 for a in self.nx.attrs if a[3] & 0x80)
        c['most sprites'] = max(c['most sprites'], on)
        figs = self.fig._all()
        c['most figures'] = max(c['most figures'], len(figs))
        for k, _p in figs:
            c['kind %d' % k[0]] += 1
        if bad.any():
            y, x = np.argwhere(bad)[0]
            less = bool(((want > 0) & (have == 0) & see).any())
            self.fail('a figure for a pass without its sprite' if less else 'the sprites are not the figures',
                      (name, int(bad.sum()), 'first dot', int(x) - 32, int(y) - 32, int(want[y, x]), int(have[y, x])))
        cells = lambda q: q[32:224, 32:288].reshape(24, 8, 32, 8).any((1, 3))               # not-address: cells of the screen
        body = want & 15 == BODY
        c['cells checked'] += int(cells(body).sum())
        c['cells with an uncovered figure'] += int(cells(body & (have == 0)).sum())
        if name == 'Bob draws' or name == 'XOR draws':
            c['cells with a figure, original'] += int(cells(body).sum())
        if name == 'Bob draws' and self.played:
            self.seen &= set(self.fig.on)
            for k in self.fig.on:
                if not self.empty(now, k):
                    self.seen.add(k)            # (XORed over a bar of the scenery just like it, a lift shows nothing in the original)
                elif k in self.seen:
                    self.fail('a figure stands where the original no longer shows it', (k,))

    def empty(self, v, k):
        """No dot of the original's screen is lit in the figure's box."""
        x, y, p, _r = self.fig.on[k]
        rows = [hwaddr.SCREEN | (n & 0xC0) << 5 | (n & 7) << 8 | (n & 0x38) << 2 for n in range(max(y, 0), min(y + p.shape[0], 192))]
        return not any(v[q + max(x, 0) // 8:q + min((x + p.shape[1] + 7) // 8, 32)].any() for q in rows)

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def nx_state(nx):
    return ({p: bytes(b) for p, b in nx.store.items()}, [list(a) for a in nx.attrs], bytes(nx.pattern), dict(nx.nr))


def nx_load(nx, st, code=None):
    """A kept state into a machine; code: this build's own page (a broken build's code with the kept figures)."""
    store, attrs, pat, nr = st
    for p, b in store.items():
        nx.store[p] = bytearray(b)
    if code is not None:
        nx.store[SPAGE][0x400:] = code[0x400:]          # not-address: the asm's PICT and the code behind it
    for i, a in enumerate(attrs):
        nx.attrs[i][:] = a
    nx.pattern[:] = pat
    nx.nr.update(nr)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:           # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, tuple(HOOKS), chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    if not chk.c['sprite dots compared']:
        chk.fail('no figure shown: nothing verified')
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's), waits included."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------
UNIT_EX = {}


def _word(m, a, v):
    m[a], m[a + 1] = v & 255, v >> 8


def _plotted(mem, R, g, col, y, shift, body, first=0, lines=None):
    """A state at a draw body as the plotter hands it over: graphic g moved to the shift in its own record."""
    m, R = bytearray(mem), list(R)
    rec = record(m.__getitem__, g)
    w, h, had = m[rec], m[rec + 1], m[rec + 3] & 7
    for i in range(h):
        q = rec + 4 + i * w
        v = int.from_bytes(m[q:q + w], 'big') << had & (1 << 8 * w) - 1
        m[q:q + w] = (v >> shift).to_bytes(w, 'big')
    m[rec + 3] = shift
    y &= 0xFF
    _word(m, AT, (hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col) if y < 192 else (0x18 | 7) << 8 | 0xE0 | col)
    if y >= 192:                                # not-address: the line above the screen
        _word(m, AT, 0x3FE0 | col)              # not-address: as the game reckons that line
    m[GR], m[WID], m[ROWS] = g, w, h - first if lines is None else lines
    _word(m, DATA, rec + 4 + first * w)
    _word(m, S('local.plot.shift'), rec + 3)
    R[RPC] = body
    return bytes(m), R


def unit_tests(patch, states, enough=None):
    """Every kept state again at four speeds, and made-up ones: every picture at every shift and at the screen's edges, every cut of
    Bob, a full list, the callers of the high-score screen, the cannon of the level build. -> Counter, failures end in '!'."""
    UNIT_EX.clear()
    total = collections.Counter()
    code = patch.pages[SPAGE]
    full = lambda: enough and sum(v for k, v in total.items() if k.endswith('!')) >= enough

    def run(steps, st=None, fig=None, speed=0):
        chk = Checker(patch, speed=speed)
        if st:
            nx_load(chk.nx, st, code)
            chk.nx.nr[7] = speed
            chk.fig = fig.copy()
        for pc, R, mem in steps:
            chk.step(pc, R, mem)
        total['unit cases'] += 1
        for k, v in chk.c.items():
            if k.endswith('!'):
                total[k] += v
                UNIT_EX.setdefault(k, chk.ex[k[:-1]][:1])
    if not states:
        return total
    for pc, R, mem, _k, st, fig in states:
        for speed in (0, 1, 2, 3):              # not-address: CPU speeds
            if full():
                return total
            run([(pc, R, mem)], st, fig, speed)
    pick = lambda pc: next((s for s in states if s[0] == pc), None)
    xor = next((s for s in states if s[0] == XOR and s[3][1]), None)
    bob = pick(BOB)
    if not xor or not bob:
        return total
    cases = []
    base, Rx = xor[2], xor[1]
    x = lambda g, col, y, sh, **k: (XOR,) + _plotted(base, Rx, g, col, y, sh, XOR, **k)[::-1]
    for kind, numbers in KINDS.items():
        for g in numbers:
            for sh in range(8):
                cases.append([x(g, 3 + sh, 40 + g % 60, sh), x(g, 3 + sh, 40 + g % 60, sh)] if kind != 'bob' else [
                    (BOB,) + _plotted(bob[2], bob[1], g, 3 + sh, 60 + sh, sh, BOB)[::-1]])
            if kind != 'bob':
                cases.append([x(g, 0, 8, 0), x(g, 28, 150, 7), x(g, 0, 8, 0), x(g, 27, 151, 0)])
    for g in (0, 16):                           # not-address: graphic numbers
        for first in range(0, 24, 4):           # not-address: he sinks four lines a step
            cases.append([x(g, 9, 70, 3, first=first), x(g, 9, 70, 3, first=first), x(g, 9, 70, 3, first=min(first + 4, 20))])
        for lines in range(1, 24):              # not-address: he rises line by line
            cases.append([x(g, 9, 70, 5, lines=lines), x(g, 9, 70, 5, lines=lines)])
    cases.append([(BOB,) + _plotted(bob[2], bob[1], 0, 9, -1, 4, BOB)[::-1]])
    many = [x(28 + i % 6, 2 + 5 * (i % 5), 16 + 16 * (i // 5), i % 8) for i in range(40)]
    cases.append(many + many[7:9] + [x(30, 27, 100, 1)])
    everything = [x(30, 4, 60, 2), x(CAGE, 9, 60, 2), x(CANNON, 15, 60, 2), (BOB,) + _plotted(bob[2], bob[1], 3, 20, 60, 1, BOB)[::-1]]
    for pc in (PUT, DIE, CLR):
        st = pick(pc)
        R = list(st[1] if st else Rx)
        R[RPC] = pc
        cases.append(everything + [(pc, R, st[2] if st else base)])
    Rs = list(Rx)
    Rs[RPC] = SCR
    lv, Rl = bytearray(base), list(Rx)
    _word(lv, Rx[RSP], S('local.build.clear.call') + 3)
    _word(lv, Rx[RSP] + 2, S('local.level.rise.call') + 3)
    Rl[RPC] = CLR
    cases.append([(CLR, Rl, bytes(lv))] + everything + [(SCR, Rs, base)] * 25)
    _word(lv, Rx[RSP] + 2, ATTRACT_RET)         # the attract demo's build: no scroll follows, the figures stand at once
    cases.append([(CLR, Rl, bytes(lv))] + everything)
    m = bytearray(base)                         # the high-score screen's own machine: left as the original's
    sp = Rx[RSP]
    _word(m, sp, HIGH_SCORES + 0x1000)
    cases.append([(XOR, Rx, bytes(m))])
    for shift in (0, 5):
        m, R = _plotted(base, Rx, CANNON, 9, 80, shift, BLD)
        m = bytearray(m)
        _word(m, DISPATCH + 1, S('local.over.body'))
        m[S('local.plot.x')] = 9 * 8 + shift
        cases.append([(BLD, R, bytes(m)), x(CANNON, 9, 80, shift)])
    Rp = list(Rx)
    Rp[RPC] = PASS
    P = (PASS, Rp, base)                        # a pass mark

    def rec(step, ix):                          # the same draw from another figure's record
        pc, R, mem = step
        R = list(R)
        R[8], R[9] = ix >> 8, ix & 255          # not-address: IXh, IXl
        return pc, R, mem
    R1, R2, R3 = 0xF916, 0xF920, 0xFB00          # not-address: made-up figure records (IX)
    one, other = rec(x(30, 4, 60, 2), R1), rec(x(33, 12, 90, 4), R2)
    moved = rec(x(30, 5, 60, 0), R1)
    lift, lift2 = x(116, 9, 100, 2), x(116, 9, 104, 2)
    cage, cage2 = x(CAGE, 9, 60, 2), x(CAGE, 9, 62, 2)
    cannon = x(CANNON, 15, 60, 2)
    man = (BOB,) + _plotted(bob[2], bob[1], 3, 20, 60, 1, BOB)[::-1]
    Ru = list(Rx)
    Ru[RPC] = PUT
    put = (PUT, Ru, base)
    cases += [[one, other, one, P, P, P],                   # killed: wiped and never drawn again
              [one, one, P, moved, P, P, P],                # wiped late, drawn early in the next pass
              [one, other, one, moved, other, rec(x(33, 13, 90, 0), R2), P, P],
              [one, one, one, one, one, P, P],              # wiped and drawn twice in a pass
              [one, other, one, rec(x(30, 20, 120, 0), R3), P, P],         # another figure's draw between
              [lift, lift, P, lift2, lift2, P, P],
              [cage, cage, P, cage2, cage2, P, P, P], [cage, cage, cage, P, P],
              [cannon, cannon, P, P, P], [cannon, cannon, cannon, P, P],
              [man, put, P, P, P], [man, put, P, man, P, P],
              [x(0, 9, 70, 3), x(0, 9, 70, 3), P, x(0, 9, 70, 3, first=4), P, P, P]]
    fill = [x(28 + i % 6, 2 + 5 * (i % 5), 16 + 16 * (i // 5), i % 8) for i in range(40)]
    cases.append(fill + [fill[3], x(30, 27, 100, 1), P, P])     # a full list: the wiped figure's place is taken
    for steps in cases:
        if full():
            break
        run(steps)
    return total


NOP3 = bytes(3)
ATTRACT_RET = 0xA498                                    # not-address: after the attract demo's CALL of the level build
NEGATIVES = (('R not put back', dict(poke={'neg_r': b'\0\0'})),
             ('28 MHz left on', dict(poke={'neg_spd': NOP3})),
             ('a figure still XORed onto the screen', dict(poke={'neg_bare': b'\xae'})),
             ('Bob still drawn on the screen', dict(unhook=(('local.bob.composite', 5),))),
             ('a figure never found again in the list', dict(poke={'neg_find': NOP3})),
             ('digits and prizes taken for figures', dict(poke={'neg_none': b'\0\0'})),
             ('eight lines too high', dict(poke={'neg_y': b'\0\0\0'})),
             ('sprites never switched on', dict(poke={'neg_show': b'\xe6\x3f'})),
             ('sprites never switched off', dict(poke={'hide': b'\xb7\xc9'})),
             ('Bob never hidden', dict(poke={'neg_bob': b'\xb7\xc9'})),
             ('Bob never cut', dict(poke={'cut': b'\xb7\xc9'})),
             ('the cannon of the level build left out', dict(poke={'neg_can': b'\xb7\xc9\0'})),
             ('sprites stay at a screen clear', dict(poke={'neg_clr': b'\xc9'})),
             ('figures do not rise with a new level', dict(poke={'neg_scr': b'\xd6\0'})),
             ('a level with no scroll-in left below the screen', dict(poke={'neg_att': b'\x18'})),
             ('a killed figure that stays on the screen', dict(poke={'neg_stay': b'\xfe\xff'})),
             ('figures hidden at the wipe, as before', dict(poke={'neg_old': b'\0\0'})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------
VIS_METHOD = 'after every patched place: colour cells with a body dot of a figure, and those where no sprite dot covers it'
PACE = (960, 1040)              # per mille of the original's time over all patched places


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the draw bodies leave the bare scenery; every figure as ready-made sprites)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d, %d patterns, all in sprite memory from the start' % (len(patch.art.at), len(patch.art.tiles)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        frames = max(1, c['frames']) * 69888            # not-address: T a frame
        pace = 1000 * frames / (frames + c['T build'] - c['T original'])
        if not PACE[0] <= pace <= PACE[1]:
            fails['not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        if u['unit cases'] < 100:                       # not-address: fewer: the kept states were missing
            fails['unit cases not run'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d, most figures %d; figures for a pass without their sprite: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[h[3]], h[3]) for h in HOOKS.values()), c['sprite dots compared'],
            c['most sprites'], c['most figures'], c['a figure for a pass without its sprite!'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            pace %.4f of the original; added T a call: %s' % (pace / 1000, ', '.join(
            '%s %d' % (h[3], c['T added by ' + h[3]] / max(1, c[h[3]])) for h in HOOKS.values())))
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c[k] for k in ('cells checked', 'cells with an uncovered figure', 'cells with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : cells a figure stands in %d; with a figure dot no sprite covers %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

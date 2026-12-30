"""Lemmings (128K): lemmings, the bombers' numbers and the cursor as hardware sprites over the game's own double screen.
asm/lemmings_hooks.asm, facts games/lemmings.md, addresses docs/sites/lemmings.json.

The game draws up to twenty lemmings a pass into the hidden screen and shows it in the interrupt of its HALT. The build leaves
their draws out: a lemming's patterns and place go to the sprite set that is not on show, and the flip changes both together.
Pictures are made at start-up from the player's own copy (startpics.Recipe); the PC makes the same for the build's check."""
import collections
import hashlib
import json
import os

from . import figoutline, hooklib, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = 'Lemmings (128K)'
RECORD = 'lemmings'
T = sitetable.load('lemmings')


def at_(n):
    return T.site(n)


BANK, PAGE = 0x4000, 0x2000                     # not-address: a 128K bank, a Next page
SCREEN = 0x4000                                 # not-address: the screen
PG_HOOK, PG_TAB, PG_PAT = 40, 41, 42            # not-address: Next pages: h_flip, the pictures' table, the patterns
CODE_ORG = TAB_ORG = 0xC000                     # not-address: slot 6: h_flip, or the table
PAT_ORG = 0xE000                                # not-address: slot 7: the patterns
ROM_PAGE = 24                                   # not-address: the Next pages with the 128K's ROM 1 and ROM 0
FIRST = at_('local.pictures')
# job, pictures, bytes of one: the lemmings' pictures lie one behind the other
JOBS = (('walker', 18, 20), ('faller', 8, 20), ('blocker', 8, 20), ('miner', 48, 26), ('builder', 32, 26), ('shrug', 16, 20),
        ('basher', 64, 20), ('digger', 16, 28), ('climber', 16, 24), ('hoist', 16, 24), ('splat', 16, 20), ('floater', 16, 32),
        ('exit', 8, 26), ('ohno', 16, 20))
KINDS = tuple(j[0] for j in JOBS)
CLOTHES, HAIR, OUTLINE, SKIN, UMBRELLA, TOOL, NUMBER, NUMLINE, CURSOR, CUREDGE = range(1, 11)       # palette entries
# three bits each of red, green, blue. Clothes: one blue that reads on the black levels and on the two blue ones
COLOURS9 = {CLOTHES: (4, 6, 7), HAIR: (2, 5, 2), OUTLINE: (0, 0, 0), SKIN: (6, 5, 4), UMBRELLA: (5, 4, 3), TOOL: (5, 5, 5),
            NUMBER: (6, 6, 6), NUMLINE: (0, 0, 0), CURSOR: (6, 6, 6), CUREDGE: (0, 0, 0)}
ROLE = {'h': (2, HAIR), 'f': (4, SKIN), 'u': (8, UMBRELLA), 't': (16, TOOL)}        # a part's letter: its bit on the canvas, its entry
INK, EDGE = 1, 32                               # bits on the canvas: the game's dots, the ring round them
WIDE, HIGH = 46, 34                             # not-address: the canvas; a picture stands at 1, 1
SETN, NUM0, NUMN, CURS, PNUM, PCUR, STATIC = 40, 80, 20, 120, 80, 87, 9        # not-address: as in the asm
DIGITS = 7
LINES = 128                                     # not-address: the play field's lines
DRAW, NUMB, FLIP = (at_(n) for n in ('local.draw.call', 'local.number.call', 'local.flip.call'))
RECORDS, OBJECTS, LEAVING, SCROLL, BANKM, SHOWN = (at_('local.' + n) for n in ('records', 'objects', 'var.leaving', 'var.scroll',
                                                                                'var.bankm', 'var.shown'))
INKBYTE, CX, CY, CKIND = (at_('local.' + n) for n in ('var.ink', 'cursor.x', 'cursor.y', 'cursor.kind'))
NUMBERS, CURSORS = at_('local.numbers'), at_('local.cursors')
HOME = at_('local.scratch.area')
# what the draw of a record takes in the original: 680 + 97.5 T a byte (measured, every shift alike), 8 T more on average where it
# crosses a third of the screen; the hook's own way with one sprite, with two (980 and 1,460 T measured in the verifier) and 300 T for
# what the build adds elsewhere in a pass (the flip, the look at every door's draw); 13 T a turn of its wait
T_DRAW = lambda size: 688 + 97.5 * size                                 # noqa: E731
T_HOOK = {1: 1280, 2: 1760}
TURN = 13                                       # not-address: T
CMP = [i for i in hooklib.CMP_R if i != 15]     # R: the game has no LD A,R (counted over every run)
# not compared at the return of a draw or a number, and what overwrites each before anything reads it (tools/deadcheck.py):
# A, F, BC, DE, HL and AF' (the drawer's own work registers); see games/lemmings.md
FREE = {0, 1, 2, 3, 4, 5, 6, 7, 16, 17}
# memory only the drawers use: written anew by each draw before it is read
SCRATCH = ((0x83E0, 0x83E1), (0x86D8, 0x8700), (0x8301, 0x8302))        # not-address: jump distance, picture buffer, port copy


def pictures():
    """[(job, number in the job, address, bytes)]"""
    out, a = [], FIRST
    for job, n, size in JOBS:
        for k in range(n):
            out.append((job, k, a, size))
            a += size
    return out


PICTURES = pictures()
AT = {p[2]: i for i, p in enumerate(PICTURES)}
NAMES = ['%s:%d' % p[:2] for p in PICTURES]


def _np():
    import numpy
    return numpy


def load_profile():
    with open(os.path.join(HERE, 'docs', 'profiles', 'lemmings.json'), encoding='utf-8') as f:
        return json.load(f)


_PARTS = {}


def parts(n):
    """[(bit, x, y, w, h)]: the rectangles of picture n that are not clothes"""
    if not _PARTS:
        _PARTS.update(load_profile()['parts']['pictures'])
    return [(ROLE[p[0]][0], int(p[1], 16), int(p[2], 16), int(p[3], 16) + 1, int(p[4], 16) + 1) for p in _PARTS['%04X' % PICTURES[n][2]].split()]


def is_lemmings(snap):
    return T.accepts(snap)


def ink_of(data):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(data), np.uint8)).reshape(-1, 16).astype(bool)


def ring(ink):
    out = ink.copy()
    out[1:] |= ink[:-1]
    out[:-1] |= ink[1:]
    out[:, 1:] |= ink[:, :-1]
    out[:, :-1] |= ink[:, 1:]
    return out & ~ink


def entries(outline):
    """The canvas's bits -> palette entries (the recipe's map)"""
    table = {INK: CLOTHES}
    table.update({INK | bit: e for bit, e in ROLE.values()})
    if outline:
        table.update({EDGE | b: OUTLINE for b in range(0, 32, 2)})
    return table


def dots(n, data, outline=True, paint=None):
    """Picture n's bytes -> the canvas of palette entries, the picture at 1, 1. paint: {(line, byte): eight values}"""
    np = _np()
    ink = ink_of(data)
    bits = np.zeros((HIGH, WIDE), np.uint8)
    bits[1:1 + len(ink), 1:17] = ink
    edge = ring(bits > 0)
    for bit, x, y, w, h in parts(n):
        bits[1 + y:1 + y + h, 1 + x:1 + x + w] |= bit
    bits[edge] |= EDGE
    look = np.zeros(64, np.uint8)               # not-address: every value of the canvas
    for k, v in entries(outline).items():
        look[k] = v
    out = look[bits]
    for (line, byte), values in (paint or {}).items():
        for i, v in enumerate(values):
            if v and out[1 + line, 1 + 8 * byte + i]:
                out[1 + line, 1 + 8 * byte + i] = v
    return out


def cuts(data):
    """The canvas places of a picture's one or two patterns: the ink and a margin of one dot"""
    np = _np()
    ys, xs = np.nonzero(ink_of(data))
    x, y, w, h = int(xs.min()), int(ys.min()), int(xs.max() - xs.min()) + 3, int(ys.max() - ys.min()) + 3
    if w > 16 and h > 16:                       # not-address: a pattern
        raise ValueError('lemmings: a picture needs four patterns')
    return [(x, y)] + ([(x + 16, y)] if w > 16 else [(x, y + 16)] if h > 16 else [])


def marks(ram0, outline=True):
    """The patterns that stay: seven digits, the cross, the box -> their canvases"""
    np = _np()
    out = []
    byte8 = lambda a: np.unpackbits(np.frombuffer(bytes(ram0[a - TAB_ORG:a - TAB_ORG + 8]), np.uint8)).reshape(8, 8).astype(bool)      # noqa: E731
    for n in range(DIGITS):
        c = np.zeros((HIGH, WIDE), np.uint8)
        c[1:9, 1:9] = byte8(NUMBERS + 8 * n)
        e = ring(c > 0)
        c[c > 0] = NUMBER
        c[e] = NUMLINE if outline else 0
        out.append(c)
    for mask, shape in ((0, 8), (24, 16)):      # not-address: the cursors' order
        c = np.zeros((HIGH, WIDE), np.uint8)
        c[1:9, 1:9] = np.where(byte8(CURSORS + shape), CURSOR, np.where(byte8(CURSORS + mask), 0, CUREDGE))
        out.append(c)
    return out


def pattern(box, x, y):
    p = box[y:y + 16, x:x + 16]
    return (p[:, 0::2] << 4 | p[:, 1::2]).astype(_np().uint8).tobytes()


def dest(k):
    """Pattern k: (bank, offset)"""
    page, at = PG_PAT + k // 64, k % 64 * 128   # not-address: patterns a page
    return page // 2, page % 2 * PAGE + at


def recipe(where, outline=True, cmap=None):
    """where: [(first pattern, [cuts])] of every picture; the marks behind them"""
    r = startpics.Recipe()

    def finish(r):
        r.near(INK, INK, EDGE)
        r.map(entries(outline), 0)
    by = {}
    for (pic, y, b), v in sorted((cmap or {}).items()):
        if any(v):
            by.setdefault(pic, []).append((1 + 8 * b, 1 + y, v))
    last, tall = 0, HIGH
    r.size(WIDE, HIGH)                          # the whole canvas once; then only the lines and columns a picture uses
    for n, (_job, _k, a, size) in enumerate(PICTURES):
        k, at = where[n]
        r.mark()
        if tall > size // 2 + 2:                # not-address: lines of the picture before
            r.size(18, tall)                    # not-address: 16 dots and the ring
        tall = size // 2 + 2
        r.size(18, tall)                        # not-address: 16 dots and the ring
        r.read(INK, a, 2, size // 2, x=1, y=1)
        for bit, x, y, w, h in parts(n):
            r.box(1 + x, 1 + y, w, h, bit)
        r.piece('finish', finish)
        if n in by:
            r.paint(by[n])
        r.dest(*dest(k))
        r.cut(at)
        last = k + len(at)
    for n in range(DIGITS):
        r.size(18, 18)                          # not-address: a pattern and more
        r.read(INK, NUMBERS + 8 * n, 1, 8, x=1, y=1)
        r.near(INK, INK, EDGE)
        r.map({INK: NUMBER, EDGE: NUMLINE if outline else 0}, 0)
        r.dest(*dest(last + n))
        r.cut([(0, 0)])
    for n, (mask, shape) in enumerate(((0, 8), (24, 16))):      # not-address: the cursors' order
        r.size(18, 18)                          # not-address: a pattern and more
        r.read(2, CURSORS + mask, 1, 8, x=1, y=1, invert=True)
        r.read(INK, CURSORS + shape, 1, 8, x=1, y=1)
        r.map({1: CURSOR, 3: CURSOR, 2: CUREDGE}, 0)
        r.dest(*dest(last + DIGITS + n))
        r.cut([(0, 0)])
    return r


class Patch:
    name = 'Lemmings figures -> hardware sprites (pictures made at start-up; the screen keeps the bare level)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                         # not-address: the stub bank's setup

    def __init__(self, prof=None, poke=None, outline=True, cmap=None):
        """poke: {label or (label, offset): bytes} for a broken build (negative controls)"""
        self.prof, self.poke, self.outline, self.cmap = prof or load_profile(), dict(poke or {}), outline, dict(cmap or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        area, code, setup = (bytearray.fromhex(h[k]) for k in ('area', 'code', 'setup'))
        for k, v in self.poke.items():
            label, off = k if isinstance(k, tuple) else (k, 0)
            at = y[label] + off
            for buf, org in ((area, HOME), (code, CODE_ORG), (setup, y['SETUP_ORG'])):
                if org <= at < org + len(buf):
                    buf[at - org:at - org + len(v)] = v
        c = y['colours'] - y['SETUP_ORG']
        for e, (r, g, b) in COLOURS9.items():
            setup[c + 2 * e:c + 2 * e + 2] = bytes((r << 5 | g << 2 | b >> 1, b & 1))
        self.area, self.code, self.setup = area, code, setup
        call = lambda a: b'\xcd' + a.to_bytes(2, 'little')       # noqa: E731
        self.sites = [(DRAW, T.expected('local.draw.call')[:3], call(y['r_draw'])), (NUMB, T.expected('local.number.call')[:3], call(y['r_num'])),
                      (FLIP, T.expected('local.flip.call')[:3], call(y['r_flip'])), (HOME, bytes(len(area)), bytes(area))]
        self.extra_banks, self.boxes, self.where, self.ram, self.stub_extra = {}, [], [], None, bytes(setup)
        # the game calls PIXEL-ADD of the 48K ROM (0x22B0), which NextZXOS's ROM does not hold: the build brings the 128K's own
        tailplace.bring_rom128(self, ROM_PAGE)

    def table(self, ram0):
        """The pictures' table: at a picture's place page, patterns, wait, sprites less 1, then X and Y of each"""
        tab, k = bytearray(PAGE), 0
        for n, (_job, _k, a, size) in enumerate(PICTURES):
            at = cuts(ram0[a - TAB_ORG:a - TAB_ORG + size])
            self.where.append((k, at))
            wait = max(1, round((T_DRAW(size) - T_HOOK[len(at)]) / TURN))
            row = bytes((PG_PAT + k // 64,)) + (PAT_ORG + k % 64 * 128).to_bytes(2, 'little') + bytes((wait, len(at) - 1))
            if k % 64 + len(at) > 64:           # not-address: both in one page
                raise ValueError('lemmings: a picture over the end of a page')
            for x, y in at:
                row += bytes((x - 1 + 24, y - 1 + 32))  # not-address: sprite X 32 is dot 0; the record's x is 8 more than the screen's
            tab[a - FIRST:a - FIRST + len(row)] = row
            k += len(at)
        tab[-1] = 0xA7                          # not-address: the page's mark, as in the asm
        if ram0[PAGE - 1] == tab[-1]:
            raise ValueError('lemmings: the mark is the game\'s own byte')
        return bytes(tab), k

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Lemmings patch expects the 128K snapshot')
        banks = {b: bytearray(snap.banks[b]) for b in snap.banks}
        self.ram = {b: bytes(v) for b, v in snap.banks.items()}
        for a, old, new in self.sites:
            mem, off = banks[5 if a < 0x8000 else 2 if a < TAB_ORG else 0], a & 0x3FFF      # not-address: slots 1 and 2
            if bytes(mem[off:off + len(old)]) != bytes(old):
                raise ValueError('not the Lemmings dump: unexpected bytes at %04X' % a)
            mem[off:off + len(new)] = new
        for b, v in banks.items():
            snap.banks[b] = bytes(v)
        ram0 = self.ram[0]
        self.where, self.boxes = [], []
        tab, last = self.table(ram0)
        paint = {}
        for (pic, y, b), v in self.cmap.items():
            paint.setdefault(pic, {})[y, b] = v
        pats = {}

        def put(k, data):
            b, o = dest(k)
            pats.setdefault(b, bytearray(BANK))[o:o + 128] = data
        for n, (_job, _k, a, size) in enumerate(PICTURES):
            box = dots(n, ram0[a - TAB_ORG:a - TAB_ORG + size], self.outline, paint.get(n))
            self.boxes.append(box)
            k, at = self.where[n]
            for i, (x, y) in enumerate(at):
                put(k + i, pattern(box, x, y))
        self.marks = marks(ram0, self.outline)
        for i, box in enumerate(self.marks):
            put(last + i, pattern(box, 0, 0))
        self.count = last + len(self.marks)
        s = self.syms['statics'] - self.syms['SETUP_ORG']
        self.setup[s:s + 3] = bytes((PG_PAT + last // 64,)) + (PAT_ORG + last % 64 * 128).to_bytes(2, 'little')
        if last % 64 + STATIC > 64:             # not-address: all in one page
            raise ValueError('lemmings: the marks over the end of a page')
        self.stub_extra = bytes(self.setup)
        self.start_pictures = recipe(self.where, self.outline, self.cmap)
        self.extra_banks = {PG_HOOK // 2: bytes(self.code).ljust(PAGE, b'\0') + tab, ROM_PAGE // 2: self.page + self.altrom_low[1]}
        self.extra_banks.update({b: bytes(v) for b, v in pats.items()})


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/lemmings_colours.json'     # a painted colour map; none yet: the colours above
PAT_BANKS = tuple(range(PG_PAT // 2, PG_PAT // 2 + 3))  # not-address: the patterns' banks
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=PAT_BANKS, count=309, body=CLOTHES, inside=SKIN, outline=OUTLINE),      # not-address: patterns
            'note': 'key = JOB:number:line,byte of the picture (2 bytes a line); eight values 1-15, 0 = the default. Entries: 1 clothes, '
                    '2 hair, 3 outline, 4 face and hands, 5 umbrella, 6 handle, pick, chips, 7 number, 8 its ring, '
                    '9 cursor, 10 its edge; 3, 8 and 10 take the level\'s paper while v_line is 1; 11-15 free'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    job, n, at = k.split(':')
    y, b = at.split(',')
    return NAMES.index(job + ':' + n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(HERE, p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def nex_peek(nex):
    """peek(address) of the pictures' memory in a .nex of this game"""
    from .recolour import banks
    have = banks(nex)[0]
    return lambda a: have[a - TAB_ORG]


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture."""
    d = hashlib.md5(bytes(peek(a + i) for _j, _k, a, size in PICTURES for i in range(size)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'lemmings-1: JOB:number:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    """The patch of this engine's sprite .nex, its pictures made again from the banks the .nex holds"""
    import types
    from .recolour import banks
    have = banks(nex)
    p = Patch(cmap=cmap, outline=outline)
    if have.get(PG_HOOK // 2, b'')[:len(p.code)] != bytes(p.code):
        raise ValueError('not a Lemmings sprite build of this version')
    ram = {b: bytearray(v) for b, v in have.items() if b < 8}     # not-address: the game's banks
    for a, old, _new in p.sites:
        ram[5 if a < 0x8000 else 2 if a < TAB_ORG else 0][a & 0x3FFF:(a & 0x3FFF) + len(old)] = old   # not-address: slots 1 and 2
    p.apply(types.SimpleNamespace(is128=True, banks={b: bytes(v) for b, v in ram.items()}))
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the start-up recipe made again with the colours"""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {b: p.extra_banks[b] for b in PAT_BANKS if b in p.extra_banks})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by job and number"""
    have = nex_peek(nex)
    out, k = {}, 0
    for n, (_job, _k, a, size) in enumerate(PICTURES):
        at = cuts(bytes(have(a + i) for i in range(size)))
        x0, y0 = at[0]
        out[NAMES[n]] = ('at', [(x - x0, y - y0, k + i) for i, (x, y) in enumerate(at)])
        k += len(at)
    return out


def look_pictures(snapshot):
    """For the look check: every picture as the game holds it -> [(name, ink, body, line, mask)]"""
    from skoolkit.snapshot import Snapshot
    ram0, out = bytes(Snapshot.get(snapshot).ram(0)), []
    pick = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for n, (_job, _k, a, size) in enumerate(PICTURES):
        ink = ink_of(ram0[a - TAB_ORG:a - TAB_ORG + size])
        dot = pick(ink)
        out.append((NAMES[n], dot, dot, dot, dot))
    return out


# ---- the verifier ---------------------------------------------------------------------------------------------------------

LOOP_END, NUMB_END, FLIP_END = DRAW + 3, NUMB + 3, FLIP + 3
VIEW = (8, 248, 0, LINES)                       # not-address: the sprites' window
PAPERS = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)    # not-address: colours


def _screen_rows():
    np = _np()
    y = np.arange(192)
    return ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2)          # not-address: the screen's lines


class Next(hooklib.NextModel):
    """hooklib's Next with every slot's page, port 0x7FFD as the machine takes it, and the sprites' palette."""

    def __init__(self, sim, patch, **k):
        self.pages = {}
        for b in patch.extra_banks:
            if b >= PG_HOOK // 2:
                for i in (0, 1):
                    self.pages[2 * b + i] = bytearray(patch.extra_banks[b][i * PAGE:(i + 1) * PAGE])
        self.at_slot, self.colour, self.pal_at, self.second = {}, [0] * 256, 0, None
        hooklib.NextModel.__init__(self, sim, **k)

    def load(self, mem, port):
        """The game's 128K, put into the slots as port 0x7FFD says"""
        for p in range(16):                     # not-address: the game's pages
            self.pages[p] = bytearray(mem[p * PAGE:(p + 1) * PAGE])
        self.at_slot = {}
        for s, p in ((2, 10), (3, 11), (4, 4), (5, 5), (6, 2 * (port & 7)), (7, 2 * (port & 7) + 1)):      # not-address: slots, pages
            self.at_slot[s] = p
            self.sim.memory[s * PAGE:(s + 1) * PAGE] = self.pages[p]

    def slot_to(self, s, p):
        if self.at_slot.get(s) == p:
            return
        m, a = self.sim.memory, s * PAGE
        self.pages[self.at_slot[s]][:] = bytes(m[a:a + PAGE])
        self.at_slot[s] = p
        m[a:a + PAGE] = self.pages.setdefault(p, bytearray(PAGE))       # a draw an interrupt cut short may name any page: it reads and starts anew

    def paged(self, v):
        """A write to port 0x7FFD puts slots 6 and 7 back to the bank (0 and 1 to the ROM: no hook uses them)"""
        self.slot_to(6, 2 * (v & 7))
        self.slot_to(7, 2 * (v & 7) + 1)

    def store(self):
        """The 128K after a run"""
        for s, p in self.at_slot.items():
            self.pages[p][:] = bytes(self.sim.memory[s * PAGE:(s + 1) * PAGE])
        return b''.join(bytes(self.pages[p]) for p in range(16))        # not-address: the game's pages

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0:                  # not-address: how a 128K decodes the port
            self.paged(value)
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def nextreg(self, reg, v):
        if reg == 0x78:                         # not-address: attribute 3, then the next sprite
            hooklib.NextModel.nextreg(self, 0x38, v)
            self.aidx = self.aidx + 1 & 127
            return
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x57:                 # not-address: the slots' registers
            self.slot_to(reg - 0x50, v)         # not-address: the slots' registers
        elif reg == 0x40:                       # not-address: palette index
            self.pal_at, self.second = v, None
        elif reg == 0x41:                       # not-address: a colour of eight bits
            self.colour[self.pal_at] = v << 1 | (1 if v & 3 else 0)
            self.pal_at = self.pal_at + 1 & 255
        elif reg == 0x44:                       # not-address: a colour of nine bits, two writes
            if self.second is None:
                self.second = v
            else:
                self.colour[self.pal_at] = self.second << 1 | v & 1
                self.second, self.pal_at = None, self.pal_at + 1 & 255

    def figure(self, i):
        """Sprite i's place and its 16 x 16 entries"""
        np = _np()
        a = self.attrs[i]
        p = (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1)
        b = np.frombuffer(bytes(self.pattern[128 * p:128 * p + 128]), np.uint8).reshape(16, 8)
        return a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, np.stack((b >> 4, b & 15), 2).reshape(16, 16)

    def layer(self):
        """The sprites over the screen inside their window: 192 x 256 entries, later numbers in front"""
        np = _np()
        out = np.zeros((192, 256), np.uint8)
        if self.nr.get(0x15, 0) & 1:            # not-address: sprites on
            for i, a in enumerate(self.attrs):
                if a[3] & 0x80:
                    x, y, d = self.figure(i)
                    lay(out, d, x, y)
        return window(out)


def lay(out, d, x, y):
    """The dots of d that are not see-through, at x, y"""
    np = _np()
    h, w = d.shape
    y0, y1, x0, x1 = max(y, 0), min(y + h, out.shape[0]), max(x, 0), min(x + w, out.shape[1])
    if y0 < y1 and x0 < x1:
        part = d[y0 - y:y1 - y, x0 - x:x1 - x]
        out[y0:y1, x0:x1] = np.where(part > 0, part, out[y0:y1, x0:x1])


def window(out):
    x0, x1, y0, y1 = VIEW
    out[:, :x0] = 0
    out[:, x1:] = 0
    out[:y0] = 0
    out[y1:] = 0
    return out


class Checker:
    """Original and build from one state at every patched place. mem: the 128K in bank order, R: the registers, port: 0x7FFD's value."""

    def __init__(self, patch, speed=0, collect=0):
        from .sk import _rw_simulator
        from . import z80tonex as zt
        if patch.ram is None:
            raise ValueError('apply() the patch to the snapshot first')
        self.patch = patch
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: the whole memory
        self.nx = Next(self.sim, patch, speed=speed, fast=6.5)      # not-address: 28 MHz with its waits
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.frame, self.states, self.collect, self.rows = 0, [], collect, _screen_rows()
        self.list, self.numbers, self.ran, self.hit, self.speed = [], [], False, None, speed
        self.areas = [(HOME, HOME + len(patch.area))] + [(a, a + 3) for a in (DRAW, NUMB)]
        m, r = self.sim.memory, self.sim.registers
        m[0:BANK] = zt.rom48()
        self.nx.load(b''.join(patch.ram[b] for b in range(8)), 0)
        at, back, sp = patch.syms['SETUP_ORG'], 0x3000, 0x5E00      # not-address: the way back and a stack for the set-up
        m[at:at + len(patch.stub_extra)] = patch.stub_extra
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        self.nx.at_slot[7] = 21                 # not-address: the stub's own page
        self.nx.pages[21] = bytearray(PAGE)     # not-address: the stub's own page
        self.run(back)
        self.area = bytes(patch.area)
        self.c.clear()

    def run(self, stop, limit=400_000):
        sim, m, r = self.sim, self.sim.memory, self.sim.registers
        ops, n = sim.opcodes, 0
        while r[24] != stop or not n:
            ops[m[r[24]]]()
            n += 1
            if n == self.hit:                   # an interrupt of the game: its write to port 0x7FFD
                self.nx.paged(0)
            if n > limit:
                return False
        self.steps = n
        return True

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def pair(self, pc, R, mem, stop, port):
        """Original and build from the same state to `stop` -> [(128K, registers, T)] of both"""
        r, out, hit = self.sim.registers, [], self.hit
        for patched in (False, True):
            self.nx.load(mem, port)
            m = self.sim.memory
            if patched:
                for a, _old, new in self.patch.sites[:3]:
                    if a < TAB_ORG or port & 7 == 0:
                        m[a:a + len(new)] = new
                m[HOME:HOME + len(self.area)] = self.area
            r[:] = R
            r[24] = pc
            self.nx.t_last = R[25]
            real = self.nx.now()
            self.hit = hit if patched else None
            if not self.run(stop):
                self.fail('a run does not come back', (hex(pc), patched))
            t = self.nx.now() - real if patched else r[25] - R[25]
            if patched:
                self.area = bytes(m[HOME:HOME + len(self.area)])
                if (self.nx.at_slot[6], self.nx.at_slot[7]) != self.slots:
                    self.fail('slots 6 and 7 are not the original\'s', (hex(pc), self.nx.at_slot[6], self.nx.at_slot[7]))
                if self.nx.nr[7] != self.speed:
                    self.fail('the speed is not the caller\'s', (hex(pc), self.nx.nr[7]))
            else:
                self.slots = (self.nx.at_slot[6], self.nx.at_slot[7])
            out.append((self.nx.store(), list(r), t))
        self.hit = hit
        return out

    def compare(self, o, p, R, what, free=(), screen=None):
        """Memory (screen: the bank whose dots the build must leave as before) and registers of the two runs"""
        np = _np()
        a, b = np.frombuffer(o[0], np.uint8), np.frombuffer(p[0], np.uint8)
        bad = np.flatnonzero(a != b)
        if len(bad):
            sp = R[12]
            keep = []
            for i in bad.tolist():
                bank, off = i >> 14, i & 0x3FFF
                at = off + {5: SCREEN, 2: 0x8000}.get(bank, TAB_ORG)      # not-address: the game's slots
                if bank in (2, 5) and any(lo <= at < hi for lo, hi in self.areas + (list(SCRATCH) if free else [])):
                    continue
                if bank == 0 and FLIP <= at < FLIP_END or bank == 5 and sp - 40 <= at < sp:      # not-address: dead stack
                    continue
                if screen is not None and bank == screen and off < 6144:      # not-address: the screen's dots
                    continue
                keep.append((bank, hex(at)))
            if keep:
                self.fail(what + ': memory', (len(keep), keep[:4]))
        for i in CMP:
            if i not in free and o[1][i] != p[1][i]:
                self.fail(what + ': register %d' % i, (o[1][i], p[1][i]))
        self.c['T original'] += o[2]
        self.c['T build'] += int(p[2])

    def on_pc(self, pc, R, mem, port):
        """One stop of the original at a patched place"""
        if pc == FLIP:
            self.flip(R, mem, port)
        else:
            (self.draw if pc == DRAW else self.number)(R, mem, port)

    @staticmethod
    def game(mem, a):
        return mem[(5 * BANK if a < 0x8000 else 2 * BANK if a < TAB_ORG else 0) + (a & 0x3FFF)]       # not-address: the game's slots

    def word(self, mem, a):
        return self.game(mem, a) | self.game(mem, a + 1) << 8

    def draw(self, R, mem, port):
        np = _np()
        self.ran = True
        iy, y = R[10] << 8 | R[11], R[0]
        a = self.word(mem, iy + 10)
        x = (R[6] << 8 | R[7]) + 16 - self.word(mem, SCROLL) & 0xFFFF
        o, p = self.pair(DRAW, R, mem, LOOP_END, port)
        n = AT.get(a)
        playing = self.game(mem, LEAVING) == 0xFF
        lemming = (iy - RECORDS) // 20 >= 6 + self.game(mem, OBJECTS)      # not-address: bytes of a record
        if lemming and n is None:
            self.fail('a lemming with an unlisted picture', (hex(a),))
        if n is not None and not lemming:
            self.fail('a level object with a lemming\'s picture', (hex(a),))
        if n is None or not playing or y >= LINES:
            self.compare(o, p, R, 'a draw left to the game', FREE if n is None else FREE)
            self.c['draws left to the game'] += 1
            if n is not None:
                self.c['lemmings left to the game: ' + ('fade' if not playing else 'line %d' % y)] += 1
            return
        bank = 7 if self.game(mem, SHOWN) == 0 else 5       # not-address: the hidden screen's bank
        self.compare(o, p, R, 'draw', FREE, bank)
        if p[0][bank * BANK:bank * BANK + 6144] != mem[bank * BANK:bank * BANK + 6144]:    # not-address: the screen's dots
            self.fail('the build writes the figure to the screen', (NAMES[n],))
        if x >= 248:                            # not-address: the game's own limit
            self.c['lemmings out of view'] += 1
            return
        size = PICTURES[n][3]
        self.c['draws'] += 1
        self.c['T draws original'] += o[2]
        self.c['T draws build'] += int(p[2])
        self.c['steps'] = self.steps
        w = self.c, ('two' if len(self.patch.where[n][1]) > 1 else 'one')
        w[0]['T %s sprites %d bytes' % (w[1], size)] += int(p[2])
        w[0]['n %s sprites %d bytes' % (w[1], size)] += 1
        self.list.append((n, x - 8, y))
        if self.collect and len(self.states) < self.collect:
            self.states.append((list(R), bytes(mem), port))
        # the figure's own dots: lit on the ORIGINAL's hidden screen after its draw, in the picture as its drawer read it
        scr = o[0][bank * BANK:bank * BANK + 6912]          # not-address: the screen
        lit = np.unpackbits(np.frombuffer(scr[:6144], np.uint8)[self.rows[:, None] + np.arange(32)], axis=1).astype(bool)      # not-address: the dots
        ink = np.zeros((192, 256), np.uint8)
        off = a - TAB_ORG
        lay(ink, ink_of(mem[off:off + size]).astype(np.uint8), x - 8, y)
        want = window(ink) > 0
        if (want & ~lit).any():
            self.fail('the original does not show the picture', (NAMES[n], x, y))
        have = np.zeros((192, 256), np.uint8)
        k, at = self.patch.where[n]
        nxt = self.area[self.patch.syms['v_next'] - HOME]
        for i in range(nxt - len(at), nxt):
            sx, sy, d = self.nx.figure(i)
            lay(have, d, sx, sy)
        body = (window(have) > 0) & (have != OUTLINE)
        spot = lambda d: {(int(xx), int(yy)) for yy, xx in np.argwhere(d)}       # noqa: E731
        if want.any() or body.any():
            lost, added = self.own.add(self.frame, PICTURES[n][0], spot(body), spot(want), screen=scr if self.c['draws'] % 200 == 1 else None)
            if lost or added:
                self.fail('the figure is not the original\'s dots', (NAMES[n], x, y, len(lost), len(added)))
        self.c['figure dots compared'] += int(want.sum())

    def number(self, R, mem, port):
        o, p = self.pair(NUMB, R, mem, NUMB_END, port)
        x, y, n = R[2] + 8, R[3], (R[9] - (NUMBERS & 255)) // 8     # not-address: bytes of a digit
        shown = self.game(mem, LEAVING) == 0xFF and x < 256 and y < LINES
        bank = 7 if self.game(mem, SHOWN) == 0 else 5       # not-address: the hidden screen's bank
        self.compare(o, p, R, 'number', FREE, bank if shown else None)
        self.c['T numbers original'] += o[2]
        self.c['T numbers build'] += int(p[2])
        self.c['numbers'] += 1
        if shown:
            self.numbers.append((n, x, y))
            self.nstate = (list(R), bytes(mem), port)

    def expected(self, mem):
        """The sprites' layer worked out from the original's own draws of this pass"""
        np = _np()
        out = np.zeros((192, 256), np.uint8)
        if not self.ran or self.game(mem, LEAVING) != 0xFF:
            return out
        for n, x, y in self.list:
            lay(out, self.patch.boxes[n], x - 1, y - 1)
        for n, x, y in self.numbers:
            lay(out, self.patch.marks[n], x - 1, y - 1)
        x, y = self.game(mem, CX) + 8, self.game(mem, CY)
        if x < 256 and y < LINES:
            lay(out, self.patch.marks[DIGITS + (self.game(mem, CKIND) & 1)], x - 1, y - 1)
        return window(out)

    def flip(self, R, mem, port):
        np = _np()
        o, p = self.pair(FLIP, R, mem, FLIP_END, port)
        self.compare(o, p, R, 'flip')
        self.c['flips'] += 1
        self.c['T flips build'] += int(p[2])
        self.c['T flips original'] += o[2]
        self.c['T most in a flip'] = max(self.c['T most in a flip'], int(p[2]))
        want, have = self.expected(mem), self.nx.layer()
        if (want != have).any():
            y, x = np.argwhere(want != have)[0]
            self.fail('the sprites are not the original\'s figures', (int((want != have).sum()), int(x), int(y), int(have[y, x]), int(want[y, x]), len(self.list)))
        self.c['sprite dots compared'] += int((want > 0).sum())
        on = {i for i, a in enumerate(self.nx.attrs) if a[3] & 0x80} if self.nx.nr.get(0x15, 0) & 1 else set()       # not-address: sprites on
        if self.list and want.any():
            self.c['most lemmings'] = max(self.c['most lemmings'], len(self.list))
            self.c['most numbers'] = max(self.c['most numbers'], len(self.numbers))
            keys, k = set(), min((i for i in on if i < NUM0), default=0)
            have_ = set()
            for i, (n, _x, _y) in enumerate(self.list):
                keys.add(i)
                if set(range(k, k + len(self.patch.where[n][1]))) <= on:
                    have_.add(i)
                k += len(self.patch.where[n][1])
            self.seen.add(self.frame, keys, have_)
            paper = PAPERS[self.game(mem, INKBYTE) >> 3 & 15]
            if any(self.nx.colour[e] >> 1 != paper for e in (OUTLINE, NUMLINE, CUREDGE)):
                self.fail('the outline is not the level\'s paper', (self.nx.colour[OUTLINE] >> 1, paper))
        elif not want.any() and on and self.game(mem, LEAVING) != 0xFF:
            self.fail('sprites on show while the level fades')
        self.list, self.numbers, self.ran = [], [], False


PCS = [DRAW, NUMB, FLIP]


def look(chk, sample=1):
    """-> hit(n, machine) for designsim: every patched place the original comes to; sample: of so many passes one"""
    def hit(_n, q):
        pc = q.reg('pc')
        if pc >= TAB_ORG and q.out7ffd & 7:
            return False
        chk.passes = getattr(chk, 'passes', 0)
        if chk.passes % sample == 0:
            chk.on_pc(pc, list(q.R), bytes(q.mem[:0x20000]), q.out7ffd)       # not-address: the 128K
        if pc == FLIP:
            chk.passes += 1
        return False
    return hit


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import designsim as sim
    chk = Checker(patch, collect=collect)

    def each(n, _m):
        chk.frame = n
        if progress and not n % 1000:           # not-address: frames between progress lines
            progress(n, chk.c)
    _m, n, err = sim.walk(rzx_path, PCS, look(chk), each=each, last=stop)
    chk.c['frames'] = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    return (chk.c, dict(chk.ex), chk.states) if collect else (chk.c, dict(chk.ex))


def hook_times(checker):
    """The patched places' 3.5 MHz T: (the original's, the build's)"""
    c = checker.chk.c                           # looppace hands over what the step function of verify() closes over
    return c['T original'], c['T build']


# ---- driven runs: the game's own code with jobs given as its own assign code does --------------------------------------------

CARD, CARD_SP, LEVEL = 0x8F54, 0x5B67, 0xF55A                   # not-address: the level's card and what it reads (drive only)
JOBS_OF = ((), (4,), (5,), (6,), (7,), (8,), (9,), (10,), (11,), (4, 5, 6, 7, 8, 9, 10, 11))     # the game's numbers of the jobs
DRIVEN = ((3, 3, 900), (1, 4, 1500), (7, 7, 1500), (9, 9, 2000), (4, 8, 1500), (20, 0, 1500))       # level, row of JOBS_OF, frames


def drive(patch, z80, level, jobs, frames, sample=1, seed=1, each_job=17, into=None):
    """A level played by the game itself from its card; every each_job frames a lemming gets the next job of `jobs` through the game's own
    assign code (0xA600) -> the Checker. into: a Checker whose lists of figures seen and compared go on"""
    import random
    from . import designsim as sim
    chk, rng = Checker(patch), random.Random(seed)
    if into is not None:
        chk.seen, chk.own = into.seen, into.own
    m = sim.openstart(z80)

    def poke(a, v):
        m.mem[(5 * BANK if a < 0x8000 else 2 * BANK if a < TAB_ORG else 0) + (a & 0x3FFF)] = v       # not-address: the game's slots
    poke(LEVEL, level)
    poke(0xF58C, 0)                             # not-address: the keyboard, as the game's options leave it (drive only)
    poke(0xF58D, 0)                             # not-address: as above
    m.R[sim.PC], m.R[sim.SP], m.R[sim.IFF] = CARD, CARD_SP, 1
    todo, old, turn, given = [], [None], [0], collections.Counter()
    seen = look(chk, sample)
    assign, logic, halt = 0xA600, 0x9910, 0x965E            # not-address: the game's assign code, its lemmings' turn, its HALT (drive only)

    def hit(n, q):
        pc = q.reg('pc')
        if pc == assign and todo:
            job, rec = todo.pop()
            old[0] = q.peek(0xF587)             # not-address: the chosen job (drive only)
            for a in range(0x5B6F, 0x5B77):     # not-address: how many of each job are left (drive only)
                poke(a, 50)                     # not-address: enough of each
            for a, v in ((0xF587, job), (0xF56D, 1), (0xF56F, 1), (0xF56E, 1), (0xF580, rec & 255), (0xF581, rec >> 8)):    # not-address: drive only
                poke(a, v)
            given[job] += 1
        if pc in (logic, halt) and old[0] is not None:
            poke(0xF587, old[0])                # not-address: the chosen job (drive only)
            old[0] = None
        return seen(n, q) if pc in PCS else False

    def each(f, q):
        chk.frame = f
        if jobs and f > 250 and f % each_job == 0:          # not-address: frames until the doors open
            first = 6 + q.peek(OBJECTS)
            recs = [RECORDS + 20 * i for i in range(first, first + q.peek(0xF569))]      # not-address: how many lemmings (drive only)
            able = [r for r in recs if q.peek(r) & 31 in (1, 2)]
            walk = [r for r in able if q.peek(r) & 31 == 1]
            if able:
                todo[:] = [(jobs[turn[0] % len(jobs)], rng.choice(walk or able))]
                turn[0] += 1
    sim.play(m, frames, PCS + [assign, logic, halt], hit, lambda f: ['SPACE'] if f % 100 < 10 and f < 120 else [], each=each)     # not-address: frames
    chk.c['frames'] = frames
    chk.given = given
    return chk


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _case(chk, base, n, x, y, screen_x=None):
    """The state `base` of a lemming's draw with picture n, its screen x + 8 = x and line y -> (R, mem)"""
    R, mem, port = base
    R, mem = list(R), bytearray(mem)
    iy = R[10] << 8 | R[11]
    at = lambda a: (5 * BANK if a < 0x8000 else 2 * BANK if a < TAB_ORG else 0) + (a & 0x3FFF)     # noqa: E731  # not-address: the game's slots
    a, size = PICTURES[n][2:]
    mem[at(iy + 10)], mem[at(iy + 11)], mem[at(iy + 15)] = a & 255, a >> 8, size
    v = x - 16 + (mem[at(SCROLL)] | mem[at(SCROLL + 1)] << 8) & 0xFFFF
    R[0], R[6], R[7] = y, v >> 8, v & 255
    return R, bytes(mem)


def _flip_state(mem, kind=0, cx=100, cy=60, leaving=0xFF, ink=None):
    """-> (R, mem) at the flip in the interrupt"""
    mem = bytearray(mem)
    for a, v in ((CX, cx), (CY, cy), (CKIND, kind), (LEAVING, leaving)):
        mem[a & 0x3FFF] = v
    if ink is not None:
        mem[5 * BANK + (INKBYTE & 0x3FFF)] = ink
    R = [0] * 29                                # not-address: the simulator's registers
    return R, bytes(mem)


def unit_tests(patch, states, enough=None):
    """Every picture at the edges, an interrupt at every step of a draw, a full set of twenty with numbers, every paper, the fade, the
    cursor's places, every speed -> Counter"""
    from .sk import _rw_simulator
    chk = Checker(patch)
    c = chk.c
    unit_tests.ex = chk.ex
    if not states:
        c['no state!'] += 1
        return c
    base = states[0]
    port = base[2]
    blank = bytearray(base[1])
    bad = lambda: enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough       # noqa: E731
    for k in (5, 7):                            # an empty screen: the original's dots stand alone
        blank[k * BANK:k * BANK + 6144] = bytes(6144)       # not-address: the screen's dots
    base = (base[0], bytes(blank), port)
    regs = list(base[0])

    def flip(**k):
        R, mem = _flip_state(base[1], **k)
        R[:] = regs
        R[8:12] = [0x8C, 0x2D, 0x50, 0]         # not-address: IX and IY as the interrupt loads them
        chk.flip(R, mem, 0x10)                  # not-address: port 0x7FFD in the interrupt
        c['unit cases'] += 1
    edge = [(0, 0), (1, 61), (7, 127), (247, 120), (246, 3), (200, 64), (8, 118), (240, 50)]
    for n in range(len(PICTURES)):
        for i in range(3):
            x, y = edge[(n + 3 * i) % len(edge)]
            R, mem = _case(chk, base, n, x, y)
            chk.draw(R, mem, port)
            c['unit cases'] += 1
        flip(kind=n & 1, cx=(3 * n) & 255, cy=(5 * n) % 150)
        if bad():
            return c
    # the game's own limits: out of view on either side, below the field
    for x, y in ((248, 10), (0xFFFF, 10), (300, 10), (255, 10), (40, 128), (40, 200)):
        R, mem = _case(chk, base, 0, x, y)
        chk.draw(R, mem, port)
        c['unit cases'] += 1
    flip()
    # twenty lemmings of two patterns each with twenty numbers, twice (both sets), then fewer
    two = [n for n, (_k, at) in enumerate(patch.where) if len(at) > 1]
    R0 = list(regs)
    for many in (20, 20, 5, 0, 1):
        for i in range(many):
            nR = list(R0)
            nR[2], nR[3], nR[8], nR[9] = 10 * i, 5 * i, NUMBERS >> 8, (NUMBERS & 255) + 8 * (i % DIGITS)
            chk.number(nR, base[1], port)
        for i in range(max(many, 1)):
            R, mem = _case(chk, base, two[i % len(two)] if many else 0, 12 * i + 5 if many else 300, 6 * i)
            chk.draw(R, mem, port)
        flip(kind=1)
    # numbers at the edges
    for x, y in ((0, 0), (247, 20), (248, 20), (255, 20), (100, 127), (100, 128)):
        nR = list(R0)
        nR[2], nR[3], nR[8], nR[9] = x, y, NUMBERS >> 8, NUMBERS & 255
        chk.number(nR, base[1], port)
    R, mem = _case(chk, base, 3, 50, 50)
    chk.draw(R, mem, port)
    flip()
    if bad():
        return c
    # every paper, bright or not
    for ink in range(0, 128, 8):
        chk.draw(*_case(chk, base, 5, 90, 40), port)
        flip(ink=ink | 6)
    # the fade: the game draws again, no sprite; then play once more
    for leaving in (5, 0, 0xFF):
        R, mem = _case(chk, base, 9, 70, 30)
        mem = bytearray(mem)
        mem[LEAVING & 0x3FFF] = leaving
        nR = list(R0)
        nR[2], nR[3], nR[8], nR[9] = 60, 20, NUMBERS >> 8, NUMBERS & 255
        chk.number(nR, bytes(mem), port)
        chk.draw(R, bytes(mem), port)
        flip(leaving=leaving)
    flip()                                      # a flip with no draw loop before it: a card
    # an interrupt after any step of a draw: slots 0, 1, 6 and 7 go back to the game's
    for n in (0, two[0]):
        R, mem = _case(chk, base, n, 77, 33)
        chk.draw(R, mem, port)
        steps = chk.steps
        flip()
        for hit in list(range(1, min(steps, 330))) + list(range(steps - 6, steps)):
            chk.hit = hit
            chk.draw(R, mem, port)
            chk.hit = None
            flip()
            if bad():
                return c
        c['interrupts inside a draw'] += min(steps, 330) + 5
    # entered at every speed
    for speed in (1, 2, 3):
        fast = Checker(patch, speed=speed)
        fast.area = chk.area
        fast.nx.pages[PG_HOOK][:] = chk.nx.pages[PG_HOOK]
        fast.nx.attrs[:] = [list(a) for a in chk.nx.attrs]
        fast.draw(*_case(chk, base, 4, 100, 50), port)
        R, mem = _flip_state(base[1])
        R[:] = regs
        fast.flip(R, mem, 0x10)                 # not-address: port 0x7FFD in the interrupt
        for k, v in fast.c.items():
            if k.endswith('!'):
                c[k] += v
                chk.ex[k] += fast.ex[k]
        c['unit cases'] += 2
    return c


def negative_patches():
    """name -> a build with one fault planted"""
    return [('the figure also goes to the screen', Patch(poke={'r_draw': b'\xc3\x0a\x81'})),
            ('no sprites off while the level fades', Patch(poke={('neg_off', 3): b'\x01'})),
            ('the old set stays on show', Patch(poke={'neg_old': b'\x00\x00\x00'})),
            ('an interrupt in a draw is not seen', Patch(poke={'neg_again': b'\x00\x00'})),
            ('slot 6 not given back', Patch(poke={('neg_slot', 3): b'\x05'})),
            ('no numbers', Patch(poke={'neg_num': b'\x00\x00\x00'})),
            ('the flip does nothing for the sprites', Patch(poke={'neg_flip': b'\x00\x00\x00'})),
            ('the outline in a fixed colour', Patch(poke={('neg_paper', 1): b'\x91\x7f'})),
            ('a picture from the next place', Patch())]


def plant_shifted(patch):
    """Negative control: the table's first picture gives the second one's patterns"""
    b = bytearray(patch.extra_banks[PG_TAB // 2])
    at = PG_TAB % 2 * PAGE
    b[at + 1:at + 3] = (int.from_bytes(b[at + 1:at + 3], 'little') + 128).to_bytes(2, 'little')       # not-address: one pattern on
    patch.extra_banks[PG_TAB // 2] = bytes(b)


# ---- the build and its checks --------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.Plain128(keep_printer_buffer=True)),
                               ('Outline', '_nooutline', Patch(outline=False, cmap=cmap)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        boot = tailplace.boot_check if patch.tail_addr is None and getattr(patch, 'tail_place', None) else None
        bad = (boot(path, z80, copy.deepcopy(patch)) + boot(path, z80, copy.deepcopy(patch), nexload=True) if boot else
               check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
    return good, patch


def _merge(into, chk):
    """A driven run's sprites and dots into the recording's report"""
    for k, v in chk.c.items():
        if k.startswith('most') or k == 'T most in a flip':
            into.c[k] = max(into.c[k], v)
        elif k != 'frames':
            into.c[k] += v
    for k, v in chk.ex.items():
        into.ex[k] = (into.ex[k] + v)[:4]


def random_reads(patch):
    """The game's own LD A,R / LD R,A in the banks its code runs from (0, 2, 5, 6, 7): none, so R is not kept"""
    return [(b, hex(i)) for b in (0, 2, 5, 6, 7) for i in range(BANK - 1) if patch.ram[b][i] == 0xED and patch.ram[b][i + 1] in (0x5F, 0x4F)]     # not-address: the two instructions


def auto(a, z80, name, out, say):
    import copy
    say('Game      : %s' % name)
    say('Engine    : %s (lemmings, numbers and cursor as sprites over the bare level, pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex',
                   'toggles': figoutline.toggle(name + '_nooutline.nex'), 'other': []}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        chk = verify.last
        frames, given, runs = c['frames'], collections.Counter(), 0
        if not i:
            for level, row, n in DRIVEN:
                d = drive(patch, z80, level, JOBS_OF[row], n, sample=1 if quick is None else 3, into=chk)
                runs += 1
                _merge(chk, d)
                given.update(d.given)
        c, ex = chk.c, chk.ex
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['draws'] or not c['flips'] or (runs and not c['numbers']):
            fails['nothing checked'] = 1
        rand = random_reads(patch)
        if rand:
            fails['the game reads R'] = rand[:3]
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        # the dots wanted: lit on the ORIGINAL's hidden screen after its draw, inside the picture as its drawer read it
        looks = lookcheck.own(runchecks.RUN, chk.own, source='screen')
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, all %d pictures, edges, twenty lemmings with twenty numbers, %d interrupts inside a draw -> %s' % (
            u['unit cases'], len(PICTURES), u['interrupts inside a draw'],
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s %s' % (dict(u), str(dict(unit_tests.ex))[:400])))
        say('Verify    : %s  %d frames and %d driven runs (jobs given %s); %d draws, %d numbers, %d flips, at most %d lemmings, %d sprite dots; %s -> %s' % (
            os.path.basename(str(r)), frames, runs, dict(sorted(given.items())), c['draws'], c['numbers'], c['flips'], c['most lemmings'],
            c['sprite dots compared'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            hooks T original %d, build %d; draws %.3f, numbers %.3f, a flip %d T more, at most %d' % (
            c['T original'], c['T build'], c['T draws build'] / max(1, c['T draws original']), c['T numbers build'] / max(1, c['T numbers original']),
            (c['T flips build'] - c['T flips original']) / max(1, c['flips']), c['T most in a flip']))
        say('            ' + looks)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches():
                for k in ('ram', 'boxes', 'where', 'marks', 'count'):
                    setattr(p, k, getattr(patch, k))
                p.extra_banks = dict(patch.extra_banks)
                p.extra_banks[PG_HOOK // 2] = bytes(p.code).ljust(PAGE, b'\0') + patch.extra_banks[PG_HOOK // 2][PAGE:]
                p.stub_extra = patch.stub_extra
                if n == 'a picture from the next place':
                    plant_shifted(p)
                found = sorted(k for k in unit_tests(p, states, enough=2) if k.endswith('!'))
                outcomes[n] = bool(found)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % found[0][:-1] if found else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['draws'] * 6, 0, c['draws']]        # not-address: cells under a lemming
            ok = visiblecheck.report(runchecks.RUN, 'the screen bytes under each draw: the build writes none of the figure', *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s dots %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

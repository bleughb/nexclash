"""Batman: The Movie (Ocean, 1989, 128K) engine 'batman_the_movie': in levels 1 and 5 (the platform levels) every figure, shot and
spark as hardware sprites over the untouched scenery; levels 2-4 run as in the original. Facts and design: games/batman_the_movie.md;
hooks: asm/batman_the_movie_hooks.asm; sites: docs/sites/batman_the_movie.json (cards patch.display-atomic-switch, patch.preserve-r,
optimise.pattern-cache).

Every pass the game builds the view in a back buffer, draws the figure parts into it with masks and copies it to the screen. The
stores of its drawers are NOPs here, so they run on with their own time, R and registers while the buffer keeps the scenery alone;
hooks at their entries put each part's 16 x 16 pieces into a sprite list, shown in one burst while the beam is outside the play area.
The pieces are made at build time from the snapshot's own pictures: index 1 the drawing (black, as in the game), 2 the light inside
the body in one fixed colour a figure kind, 3 the 1-pixel outline. Level 5 lies in the banks while level 1 is in place: the build lets
the game's own routine bring it in, reads its pictures there and patches the stored bytes, found by content.
The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, playercolour, recolour as rc, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'batman_the_movie'
T = sitetable.load(ENGINE)
S = T.site
L5 = S('local.level5.offset')
DRAW, AFTER, DRAW5, AFTER5 = S('local.draw'), S('local.after.copy'), S('local.level5.draw'), S('local.level5.after')
STORED, MIRROR, SHOT = S('plotter.entry'), S('local.plot.mirror'), S('local.shot')
COPY, BAND = S('copier.entry'), S('local.copy.band')
REVEAL, PIECE, PIECE_END, REVEAL_END = S('local.reveal'), S('local.piece.draw'), S('local.piece.done'), S('local.view.done')
EXIT, SPARE, SAVES = S('plotter.exit') + 2, S('local.spare'), (S('local.sp.stored'), S('local.sp.mirror'))
CLEAR, SWAP, LEVEL_NOW = S('screen.clear'), S('local.level.swap'), S('local.level.now')
OPER_SHOT, SHOTS, SHOTS5 = S('local.operand.shot'), S('local.missiles'), S('local.level5.shots')
FIGURES, FIGURES5, OBJECTS = S('figure.table'), S('local.level5.figures'), S('local.objects')
BUFFER, TAIL = S('buffer.base'), S('start.tail')
MIRROR1, MIRROR5 = S('mask.table'), S('local.level5.mirror.table')
WRITES = ((S('plotter.write'), S('plotter.write') + 0x70, bytes([0xA5, 0xB4, 0x12]), 14),           # not-address: length, code bytes
          (S('local.write.mirror'), S('local.write.mirror') + 0x8C, bytes([0x68, 0xB6, 0x12]), 14),   # not-address: length, code bytes
          (S('local.write.shot'), S('local.write.shot') + 0x1C, bytes([0xA5, 0xB4, 0x12]), 4))        # not-address: length, code bytes
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: the alt ROM image's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
DIR_BANK, PAT_BANK, L2_BANK = 13, 14, 22                    # not-address: banks (as in the asm)
PAT_STEP, MAX_PAT = 8, 512              # not-address: pages and patterns a level (as in the asm)
D_SHOT, DIR_FREE = 0x180, 0x200         # not-address: places in a level's picture list (as in the asm)
V_LEV, V_UPD, V_NS, V_DONE, V_PEND, V_ON, V_MELT, V_LOST, V_UPN = 4, 5, 6, 7, 8, 9, 10, 11, 0x21       # not-address: state page offsets (as in the asm)
INKS, ROWT, LIST, STAMP, OWNER, SLOT = 0x40, 0x60, 0x100, 0x400, 0x500, 0x600                   # not-address: state page offsets (as in the asm)
CLEAR2 = 0xE3                           # not-address: Layer 2's see-through colour
BANK_N = hwaddr.BANK_SIZE
PAGE_N = 0x2000                         # not-address: an 8K page
PLAY = (16, 232, 8, 136)                # not-address: the play area on the screen: x0, x1, line0, line1
ORDER_N, ORDER_L = 1, 5                 # not-address: NextReg 0x15: sprites in front of the ULA / the same behind Layer 2

# The figure kinds: (name, paint key, RRRGGGBB). One fixed colour a kind, the palette row is its place here; the same bytes as asm
# figpal. Change both after a board test (agent-chosen but Batman's, provisional).
KINDS = (('Batman', 'batman', 0xB6), ('the Joker\'s men', 'gunmen', 0xFC), ('shots, bombs, gas', 'shots', 0xFF),
         ('falling stones, the rope ladder', 'stones', 0xB4), ('the Joker', 'joker', 0xE7), ('acid', 'acid', 0x1C), ('rats', 'rats', 0xE0))
OUTLINE = 0xB6                          # not-address: dark white: every figure's outline
_row = lambda c: bytes([0, 0, c, OUTLINE]) + bytes(12)
FIGPAL = b''.join(_row(k[2]) for k in KINDS) + _row(0xB6) * (16 - len(KINDS))
# record number -> kind, for the objects' table (Batman's own table is kind 0)
KIND1 = dict([(k, 5) for k in (38, 39, 40, 41, 58, 59, 60, 61, 62, 63)] + [(k, 2) for k in (36, 37, 42, 43, 44, 45, 46)])
KIND5 = dict([(k, 2) for k in (42, 43)] + [(k, 3) for k in (44, 45, 46, 47, 55, 56)] + [(k, 6) for k in (48, 49)] + [(k, 4) for k in (50, 51, 52, 53, 54)])
SHOT_KIND = 2
LYING = (13, 53)                        # not-address: records: the body every fallen man shares, the fallen Joker's upper part
JOKER, FALLEN = 4, 13                   # not-address: the Joker's kind; the record every fallen man shares: after his own two parts it is his
# time won by a line of a drawing w bytes wide at 28 MHz, in units of 8 T: as stored, mirrored (fitted to the simulator's own times)
ROW_TIME = [0] + [round((30.9 * w + 30.1) / 8) for w in range(1, 8)] + [0] + [round((43 * w + 37) / 8) for w in range(1, 8)]
K_PART = 86                             # not-address: the asm's refresh count of a part hook (a negative control changes it)
INK16 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)    # not-address: the ULA's colours

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'one fixed colour a figure kind (RRRGGGBB for all eight pixels): %s' % ', '.join(k[1] for k in KINDS)}
PAINT_KEYS = {k[1]: 16 * i + 2 for i, k in enumerate(KINDS)}        # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the view stays on the screen as the game draws it: its cells are its map
GAME_COLOUR = 0x1F                      # not-address: bright cyan, the paper Batman's lines have in the game


def figpal(cmap=None):
    """FIGPAL with a colour map's figure kinds changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure kind %r (kinds: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= 255:
            raise ValueError('%s: one colour (0-255) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                      # 0: the default
            pal[PAINT_KEYS[k]] = min(c)
    return bytes(pal)


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the figure kinds of the pictures whose unpatched code these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and k in ('main.loop', 'local.draw', 'local.after.copy', 'attr.writer', 'local.piece.done'):
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure kind, one RRRGGGBB colour (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build with the figure kinds' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    if STUB_BANK not in b or DIR_BANK not in b:
        raise ValueError('not a Batman: The Movie sprite build (banks %d and %d)' % (STUB_BANK, DIR_BANK))
    new = bytearray(b[STUB_BANK])
    have = bytearray(new[SETUP_AT:SETUP_AT + len(setup)])
    have[k:k + len(FIGPAL)] = FIGPAL
    if bytes(have) != setup:
        raise ValueError('not this version\'s Batman: The Movie sprite build (its start-up code differs)')
    new[SETUP_AT + k:SETUP_AT + k + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


def flat_of(banks, top=0):
    """The 64K address space of eight banks (the ROM's place empty)."""
    return bytearray(hwaddr.SCREEN) + bytearray(banks[5]) + bytearray(banks[2]) + bytearray(banks[top])


class _View:
    """What the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, banks):
        self.banks = [bytes(b) for b in banks]
        self.memory = bytes(flat_of(self.banks))


def is_batman_the_movie(snap):
    return T.accepts(snap)


# ---- the levels ----------------------------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


class _Bank(object):
    """A 128K memory the game's own level routine runs in: eight banks, 7FFD at 0xC000."""

    def __init__(self, banks, top=0):
        self.b, self.o7ffd = [bytearray(x) for x in banks], top
        self.rom = bytes(BANK_N)

    def _at(self, a):
        return (self.rom, self.b[5], self.b[2], self.b[self.o7ffd & 7])[a >> 14], a & BANK_N - 1

    def __getitem__(self, a):
        b, o = self._at(a)
        return b[o]

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            b, o = self._at(a)
            b[o] = v


def swapped(banks, level):
    """The banks after the game's own routine at SWAP has brought level block `level` in (1 = level 1, 3 = level 5)."""
    m = _Bank(banks)
    sim = _rw()(m, {})
    stop, r = TAIL + 0x60, sim.registers        # not-address: a free address past the tail as the return
    sp = S('local.level.stack')
    keep = bytes(m[sp - 40 + i] for i in range(40))

    class Ports:
        def read_port(self, regs, port):
            return 0xFF

        def write_port(self, regs, port, v, *x):
            if not port & 0x8002:               # not-address: the paging port's decoded bits
                m.o7ffd = v
    sim.set_tracer(Ports())
    r[12] = sp - 2
    m[sp - 2], m[sp - 1] = stop & 255, stop >> 8
    r[0], r[24], r[26] = level, SWAP, 0
    ops = sim.opcodes
    n = 0
    while r[24] != stop:
        ops[m[r[24]]]()
        n += 1
        if n > 4000000:                         # not-address: instruction budget
            raise ValueError('the level routine does not end')
    for i, v in enumerate(keep):
        m[sp - 40 + i] = v
    return [bytes(x) for x in m.b]


def level_views(banks):
    """-> [64K view with level 1 in place, 64K view with level 5 in place]"""
    now = _word(flat_of(banks), LEVEL_NOW) & 255
    one = [bytes(b) for b in banks]
    if T.check(_View(one)):
        raise ValueError('not the known Batman: The Movie (128K) with level 1 in place (block %d): %s' % (now, T.check(_View(one))[:2]))
    return [flat_of(one), flat_of(swapped(one, 3))]


def find_stored(banks, view, sites, around=14):
    """Where the bytes at some addresses of a level's view are kept: {address: (bank, offset)}. The hooks' places are found by
    content, each exactly once; the drawers' stores repeat, so they are taken from the same run of bytes as a hook's place."""
    out, runs = {}, []
    want = lambda a: bytes(view[a - around:a + around])
    for a, old, _new in sites:
        hit = []
        for b in range(8):
            o = banks[b].find(want(a))
            while o >= 0:
                hit.append((b, o + around))
                o = banks[b].find(want(a), o + 1)
        if len(hit) == 1:
            out[a] = hit[0]
            runs.append((hit[0][0], hit[0][1] - a))
        elif len(old) > 1:
            raise ValueError('the stored copy of %04X was found %d times' % (a, len(hit)))
    for a, _old, _new in sites:
        if a not in out:
            hit = {(b, a + d) for b, d in runs if a + d >= around and bytes(banks[b][a + d - around:a + d + around]) == want(a)}
            if len(hit) != 1:
                raise ValueError('the stored copy of %04X fits %d runs' % (a, len(hit)))
            out[a] = hit.pop()
    return out


# ---- the pictures --------------------------------------------------------------------------------------------------------

def _word(m, a):
    return m[a] | m[a + 1] << 8


def _signed(v):
    return v - 256 if v & 128 else v


def decode(m, a, rows=None, w=None, data=None):
    """A picture [rows][width] (mask, data), odd rows right to left -> (rows, width, ink, clear, through): sets of (x, y)."""
    if rows is None:
        rows, w, data = m[a], m[a + 1], a + 2
    ink, clear, through = set(), set(), set()
    p = data
    for y in range(rows):
        for i in range(w):
            c = w - 1 - i if y & 1 else i
            k, d = m[p], m[p + 1]
            p += 2
            for b in range(8):
                bit = 0x80 >> b
                (ink if d & bit else through if k & bit else clear).add((8 * c + b, y))
    return rows, w, ink, clear, through


def joined(kind, number):
    """Whether a part's picture has another part above or below it: not the rats, stones and drops, nor the bodies of fallen men."""
    return kind not in (3, 5, 6) and (kind == 0 or number not in LYING)


def solid(ink, clear, through, width, outline=True, joint=True):
    """{(x, y): 1 the drawing / 2 the light inside the body / 3 outline}. The game's own mask clears a surround of paper round every
    part; what of it touches the drawing only corner to corner, or not at all, is left out: 1 pixel, up, down, left and right. The
    pictures end at a joint with the next part, so light at a picture's own top or bottom line is outline only where the drawing is right behind it
    and the line of light runs out of the figure; joint=False: a picture that stands alone."""
    near = figoutline.NEAR4
    clear, out = set(clear), set(through)
    while ink:
        off = {p for p in clear if not any((p[0] + a, p[1] + b) in ink for a, b in near) and any((p[0] + a, p[1] + b) in out for a, b in near)}
        if not off:
            break
        clear -= off
        out |= off
    d, foot = dict.fromkeys(ink, 1), max(y for _x, y in ink | clear | out)

    def open_row(x, y):                         # the light run of this line ends outside the figure, not between two pieces of drawing
        for step in (-1, 1):
            i = x
            while (i, y) in clear:
                i += step
            if (i, y) not in ink:
                return True
        return False
    for x, y in clear:
        edge = bool(ink) and (any((x + a, y + b) in out for a, b in near) or x in (0, 8 * width - 1)
                             or not joint and y in (0, foot) or y == 0 and (x, 1) in ink and open_row(x, 0) or y == foot and (x, foot - 1) in ink and open_row(x, foot))
        d[x, y] = 3 if edge else 2
    at = lambda p, k: any(d.get((p[0] + a, p[1] + b)) == k for a, b in near)
    for p in [p for p, v in d.items() if v == 2 and at(p, 3) and not at(p, 2)]:
        d[p] = 3                                # one pixel of the surround in a corner of the drawing, no light of the body beside it
    return d if outline else {p: v for p, v in d.items() if v != 3}


def _pattern(d, tx, ty):
    return bytes(d.get((tx + 2 * k, ty + j), 0) << 4 | d.get((tx + 2 * k + 1, ty + j), 0) for j in range(16) for k in range(8))


def tiles(d, whole, w):
    """The 16 x 16 pieces of a picture w bytes wide -> [(dx, dx mirrored, dy, pattern)]; whole: the picture with its outline, so the
    pieces are the same with and without it."""
    x0, y0 = min(a for a, b in whole), min(b for a, b in whole)
    x1, y1 = max(a for a, b in whole), max(b for a, b in whole)
    return [(tx, 8 * w - 16 - tx, ty, _pattern(d, tx, ty)) for ty in range(y0, y1 + 1, 16) for tx in range(x0, x1 + 1, 16)
            if any(tx <= a < tx + 16 and ty <= b < ty + 16 for a, b in whole)]


def records(m, level):
    """[(table, number, y offset, x offset, picture, kind)] of a level's part records; table 0 Batman, 1 the rest, 2 the same half a
    cell on. A table ends at an empty record or a picture that cannot be one."""
    out = []
    kinds = KIND5 if level else KIND1
    for t, base in ((0, FIGURES5 if level else FIGURES), (1, OBJECTS), (2, OBJECTS + 256)):     # not-address: the next page
        for i in range(64):
            a = base + 4 * i
            g = _word(m, a + 2)
            if not g or t == 2 and not _word(m, OBJECTS + 4 * i + 2):
                break
            out.append((t, i, m[a], _signed(m[a + 1]), g, kinds.get(i, 1) if t else 0))
    return out


def build_level(m, level, outline=True, solidf=solid):
    """-> (the level's picture list, its patterns)"""
    page, pats, known = bytearray(DIR_FREE), bytearray(), {}

    def entry(place, pic, kind, y, x, joint=True):
        rows, w, ink, clear, through = pic
        if not 1 <= rows <= 48 or not 1 <= w <= 5:
            raise ValueError('level %d: a picture of %d x %d' % (level, rows, w))
        whole = solidf(ink, clear, through, w, True, joint)
        t = tiles(whole if outline else solidf(ink, clear, through, w, False, joint), whole, w)
        page[place:place + 2] = len(page).to_bytes(2, 'little')
        page.extend([len(t), kind << 4, y, x & 255, w, rows])
        for dx, mx, dy, pat in t:
            if pat not in known:
                known[pat] = len(pats) // 128
                pats.extend(pat)
            page.extend([dx, mx & 255, dy, known[pat] & 255, known[pat] >> 8])
    for t, i, y, x, g, kind in records(m, level):
        entry(128 * t + 2 * i, decode(m, g), kind, y, x, joined(kind, i))
    for i in range(32):
        a = _word(m, (SHOTS5 if level else SHOTS) + 2 * i)
        if m[a + 1] != 2 or not 1 <= m[a] <= 12:
            raise ValueError('level %d: shot picture %d is not one' % (level, i))
        entry(D_SHOT + 2 * i, decode(m, a, m[a], 2, a + 2), SHOT_KIND, 0, 0)
    if len(page) > PAGE_N or len(known) > MAX_PAT:
        raise ValueError('level %d: %d bytes of list, %d patterns' % (level, len(page), len(known)))
    return bytes(page), bytes(pats)


def state_page():
    p = bytearray(SLOT + MAX_PAT)
    p[V_LEV], p[V_UPD], p[V_DONE] = 0xFF, 2, 1
    p[INKS:INKS + 16] = bytes(INK16)
    p[ROWT:ROWT + 16] = bytes(ROW_TIME)
    p[OWNER:OWNER + 256] = b'\xFF' * 256        # not-address: 128 slots, 2 bytes each
    p[SLOT:SLOT + MAX_PAT] = b'\xFF' * MAX_PAT
    return bytes(p)


# ---- the build -----------------------------------------------------------------------------------------------------------

HOOKS1 = {STORED: 'e_s1', MIRROR: 'e_m1', SHOT: 'e_t1', COPY: 'e_c1', EXIT: 'e_x1'}
HOOKS5 = {a + L5: n[:-1] + '5' for a, n in HOOKS1.items()}
HOOKS0 = {REVEAL: 'e_rv', REVEAL_END: 'e_re', CLEAR: 'e_cl'}


class Patch:
    name = 'Batman: The Movie: levels 1 and 5: figures and shots -> hardware sprites, the drawers\' stores NOPs (alt ROM image 0 hooks)'

    def __init__(self, hooks=True, rom_code=None, outline=True, cmap=None, leave=(), break_page=None, solidf=solid, stores=False, game_colour=False):
        self.hooks, self.outline, self.leave, self.solidf = hooks, outline, leave, solidf
        self.break_page, self.stores = break_page, stores                       # negative controls only
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.pal = FIGPAL
        if hooks:
            pal = bytearray(figpal(load_colours() if cmap is None else cmap))
            if game_colour:
                pal[2] = GAME_COLOUR
            self.pal = bytes(pal)
            o = self.syms['figpal'] - self.syms['setup']
            if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
                raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
            self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
        self.hook_page_data = state_page() if hooks else b''
        if break_page:
            self.hook_page_data = bytes(break_page(bytearray(self.hook_page_data)))
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game's font lies there
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + max(1, len(self.rom_code))
        if self.regblock + 20 > 0x3D00:         # not-address: the ROM's font
            raise ValueError('ROM hooks too long')
        self.sites, self.sites0, self.sites5, self.stored, self.extra_banks = [], [], [], [], {}
        if not hooks:
            return
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = self.altrom0 = (0x2000, self.regblock + 20)               # not-address: the image's upper half
        page = bytearray(PAGE_N)
        page[ROM_ORG - PAGE_N:ROM_ORG - PAGE_N + len(self.rom_code)] = self.rom_code
        self.page = page

    def wanted(self, view, level):
        """[(address, original, new)] of a level's own sites (level 0: level 1, 1: level 5)."""
        off = L5 if level else 0
        out = []
        for a, n in (HOOKS5 if level else HOOKS1).items():
            if n not in self.leave:
                out.append((a, bytes(view[a:a + 3]), b'\xC3' + self.syms[n].to_bytes(2, 'little')))
                want = b'\x31' if a - off == EXIT else _expected(a - off)       # LD SP,nn: its operand is rewritten
                if bytes(view[a:a + 1]) != want[:1] or a - off not in (COPY, EXIT) and bytes(view[a:a + 3]) != want[:3]:
                    raise ValueError('level %d: %04X holds %s' % (5 if level else 1, a, bytes(view[a:a + 3]).hex()))
        for lo, hi, code, count in () if self.stores else WRITES:
            got = [lo + off + i + 2 for i in range(hi - lo) if bytes(view[lo + off + i:lo + off + i + 3]) == code]
            if len(got) != count:
                raise ValueError('level %d: %d stores at %04X, not %d' % (5 if level else 1, len(got), lo + off, count))
            out += [(a, b'\x12', b'\x00') for a in got]                         # LD (DE),A -> NOP
        for a in SAVES:                         # LD (nn),SP: its operand no longer lies in the drawer's last instruction (e_x1's site)
            old = (EXIT + off + 1).to_bytes(2, 'little')
            if bytes(view[a + off + 1:a + off + 5]) != b'\xED\x73' + old:
                raise ValueError('level %d: SP is not saved at %04X' % (5 if level else 1, a + off))
            out.append((a + off + 3, old, (SPARE + off).to_bytes(2, 'little')))
        return out

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Batman: The Movie must be a 128K snapshot with bank 0 selected')
        banks = [bytearray(snap.banks[b]) for b in range(8)]
        views = level_views(banks)
        if self.hooks:
            dirs, pats = [], []
            for lv in (0, 1):
                d, p = build_level(views[lv], lv, self.outline, self.solidf)
                dirs.append(d + bytes(PAGE_N - len(d)))
                pats.append(p + bytes(PAT_STEP * PAGE_N - len(p)))
            self.extra_banks[DIR_BANK] = dirs[0] + dirs[1]
            for k in range(PAT_STEP):
                self.extra_banks[PAT_BANK + k] = (pats[0] + pats[1])[k * BANK_N:(k + 1) * BANK_N]
            for k in range(3):
                self.extra_banks[L2_BANK + k] = bytes([CLEAR2]) * BANK_N
            old = [bytes(b) for b in banks]
            self.views, self.bank_views = views, old
            one = [(a, bytes(views[0][a:a + 3]), b'\xC3' + self.syms[n].to_bytes(2, 'little')) for a, n in HOOKS0.items() if n not in self.leave]
            self.sites0 = one                   # in place in every level
            self.sites = one + self.wanted(views[0], 0)
            self.sites5 = one + self.wanted(views[1], 1)
            self.stored = []
            for a, o, new in self.sites:
                b = 5 if a < 0x8000 else 2 if a < 0xC000 else 0                 # not-address: the slots' borders
                self.stored.append((b, a & BANK_N - 1, o, new))
            own = self.sites5[len(one):]
            where = find_stored(old, views[1], own)
            for a, o, new in own:
                b, at = where[a]
                self.stored.append((b, at, o, new))
            for b, at, o, new in self.stored:
                if bytes(banks[b][at:at + len(new)]) != o:
                    raise ValueError('bank %d %04X holds other bytes' % (b, at))
                banks[b][at:at + len(new)] = new
        for b in range(8):
            snap.banks[b] = bytes(banks[b])
        if self.hooks:
            from . import z80tonex as zt
            regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]             # not-address: a trial place
            self.page[self.regblock - PAGE_N:self.regblock - PAGE_N + len(regs)] = regs
            self.extra_banks[ALT_BANK] = bytes(self.page) + bytes(PAGE_N)


class PlainPatch(Patch):
    name = 'Batman: The Movie plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


def _expected(a):
    for k in T.sites:
        if T.expected(k) and S(k) == a:
            return T.expected(k)
    raise KeyError('no site at %04X' % a)


# ---- machines ------------------------------------------------------------------------------------------------------------

FRAME, LINE_T, LINES, TOP_T = 70908, 228, 311, 14364    # not-address: 128K: T a frame, a line, lines, the interrupt to the first picture line
FIRST, FIRST5 = S('local.first.draw'), S('local.level5.first')
DRAWERS = {STORED: (0, False), MIRROR: (0, True), SHOT: (0, None), STORED + L5: (1, False), MIRROR + L5: (1, True), SHOT + L5: (1, None)}
# F and A are dead after a pass's copy, a reveal and a card's clearing (each caller loads what it uses).
CMP = [i for i in hooklib.CMP_R]
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
T_LOW, T_HIGH = -4000, 12000            # not-address: the most a converted pass may be shorter / longer, in T (a pass waits for its frame)


def alt_of(patch):
    return bytes(PAGE_N) + bytes(patch.page)


class Ns:
    """The Next side that lasts: sprite attributes, pattern RAM, NextRegs, the state page, Layer 2, the screen of the last pass."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(BANK_N)
        self.nr, self.layer = {7: 0, 0x15: ORDER_N}, 0
        self.state = bytearray(PAGE_N)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data
        self.l2 = bytearray([CLEAR2]) * (3 * BANK_N)
        self.screen = None

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state, q.l2 = bytearray(self.pattern), dict(self.nr), bytearray(self.state), bytearray(self.l2)
        q.layer, q.screen = self.layer, self.screen
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus the hooks' pages: slot 0 = alt ROM, a picture list, a pattern page, a Layer 2 page or the screen; slot 2 = the
    state page or the screen; slot 3 = a Layer 2 page or the screen's upper part."""

    def __init__(self, sim, ns, patch, t=0, banks=None, **kw):
        self.ns, self.patch, self.at, self.alt = ns, patch, {0: 0xFF, 2: 10, 3: 11}, alt_of(patch)
        self.back, self.bad, self.palw, self.torn, self.keys = {}, 0, 0, 0, None
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=LINES, **kw)
        self.real = float((t - TOP_T) % FRAME)
        self.attrs, self.pattern, self.nr = ns.attrs, ns.pattern, ns.nr
        self.pager = Pager(sim, banks) if banks else None

    def _page(self, v):
        k = v // 2
        if v == STATE:
            return self.ns.state
        if L2_BANK <= k < L2_BANK + 3:
            o = (v - 2 * L2_BANK) * PAGE_N
            return self.ns.l2[o:o + PAGE_N]
        b = self.patch.extra_banks.get(k) if DIR_BANK <= k < L2_BANK else None
        return b[(v & 1) * PAGE_N:(v & 1) * PAGE_N + PAGE_N] if b else None

    def _slot(self, s, v):
        m, lo = self.sim.memory, s * PAGE_N
        if v == self.at[s]:
            return
        old, home = self.at[s], {0: 0xFF, 2: 10, 3: 11}
        now = bytes(m[lo:lo + PAGE_N])
        if old == home[s]:
            self.back[s] = now
        elif old == STATE:
            self.ns.state[:] = now
        elif 2 * L2_BANK <= old < 2 * L2_BANK + 6:
            o = (old - 2 * L2_BANK) * PAGE_N
            self.ns.l2[o:o + PAGE_N] = now
        elif old == 10 and now != self.loaded:
            self.bad += 1                       # the screen is only read through slot 0
        if v == home[s]:
            new = self.back[s]
        elif s == 0 and v == 10:
            new = self.back.get(2) if self.at[2] != 10 else bytes(m[2 * PAGE_N:3 * PAGE_N])
        else:
            new = self._page(v)
        if new is None:
            self.bad += 1
            return
        m[lo:lo + PAGE_N], self.at[s] = new, v
        if s == 0 and v == 10:
            self.loaded = bytes(new)

    def nextreg(self, reg, v):
        if reg in (0x40, 0x41, 0x43, 0x44):
            self.palw += 1                      # the colours are set once at start-up, never while playing
        if reg in (0x50, 0x52, 0x53):
            self._slot(reg - 0x50, v)
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.ns.layer = value & 2
        if self.pager and not port & 0x8002 and port & 1:       # not-address: the paging port's decoded bits
            if self.at[0] != 0xFF:
                self.bad += 1                   # a 7FFD write puts the ROM back at slot 0
            self.pager.write(port, value)
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        if not port & 1:
            return 0xFF
        return 0 if port & 0xFF == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def _attr(self, n, k, v):
        if self.attrs[n][k] != v and PLAY[2] <= self.line() < PLAY[3] and not self.ns.layer:
            self.torn += 1
        hooklib.NextModel._attr(self, n, k, v)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def level_of(mem):
    """0 / 1 when level 1 / 5 is in place, else None: its drawer's bytes."""
    code = T.expected('plotter.entry')
    return 0 if bytes(mem[STORED:STORED + len(code)]) == code else 1 if bytes(mem[STORED + L5:STORED + L5 + len(code)]) == code else None


def with_sites(patch, mem, level):
    p = bytearray(mem)
    p[0:BANK_N] = alt_of(patch)
    for a, old, new in _of(patch, level):
        p[a:a + len(new)] = new
    return p


def _of(patch, level):
    """The sites in place in level 1 (0), level 5 (1), any other level (None)."""
    return patch.sites0 if level is None else patch.sites5 if level else patch.sites


def silent(mem, level):
    """The original with its drawers' stores left out: the reference for memory, buffer and screen."""
    p = bytearray(mem)
    off = L5 if level else 0
    for lo, hi, code, _n in WRITES if level is not None else ():
        for i in range(lo + off, hi + off):
            if bytes(p[i:i + 3]) == code:
                p[i + 2] = 0
    return p


class Pager:
    """7FFD's part of a flat 64K machine: the bank at 0xC000 changes places with its own copy (the music plays from bank 3)."""

    def __init__(self, sim, banks, top=0):
        self.sim, self.top, self.b, self.used = sim, top, {i: bytes(b) for i, b in enumerate(banks)}, {top}

    def write(self, port, v):
        if port & 0x8002 or v & 7 == self.top:  # not-address: the paging port's decoded bits
            return
        m = self.sim.memory
        self.b[self.top] = bytes(m[0xC000:0x10000])             # not-address: the paged slot
        self.top = v & 7
        self.used.add(self.top)
        m[0xC000:0x10000] = self.b[self.top]    # not-address: the paged slot


class _Ports:
    """The original's machine: no key pressed, 7FFD works."""

    def __init__(self, sim=None, banks=None, top=0):
        self.pager = Pager(sim, banks, top) if banks else None

    def read_port(self, regs, port):
        return 0xFF if port & 0xFF != 0x1F else 0

    def write_port(self, regs, port, value, *x):
        if self.pager:
            self.pager.write(port, value)


def _run(sim, stop, limit=600000, seen=None):              # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        pc = R[24]
        if stop(R):
            return True
        if seen:
            seen(pc, R, mem)
        ops[mem[pc]]()
    return False


def drawn(pc, R, mem):
    """What the drawer at pc is about to draw: (level, picture address, rows, width, data, byte column, first line, mirrored, kind), by the
    game's own rules (0xDED2, 0xE0DE, 0xDA82)."""
    level, back = DRAWERS[pc]
    D, E, HL = R[4], R[5], R[6] << 8 | R[7]
    if back is None:
        a = _word(mem, OPER_SHOT + (L5 if level else 0))
        a = _word(mem, a)
        return level, a, mem[a], 2, a + 2, E - 1, R[0], False, SHOT_KIND, True
    top = 2 * D - mem[HL] & 255
    if top & 128:
        top = (top & 0xFE) - 256
    odd = E & 1
    xoff = mem[HL + 1 + 256 * odd]
    g = _word(mem, HL + 2 + 256 * odd)
    c = _signed(E) >> 1
    c = _signed(c + odd + xoff & 255) - mem[g + 1] + 1 if back else _signed(c - xoff & 255)
    number = (HL & 255) >> 2
    kind = 0 if HL >> 8 == (FIGURES5 if level else FIGURES) >> 8 else (KIND5 if level else KIND1).get(number, 1)
    return level, g, mem[g], mem[g + 1], g + 2, c, top, back, kind, joined(kind, number)


def add_drawn(figs, pc, R, mem):
    """drawn() added to the list of a pass; the body all fallen men share is the Joker's when it follows his own parts."""
    g = drawn(pc, R, mem)
    if g[0] and g[7] is not None and DRAWERS[pc][1] is not None and (R[7] >> 2, R[6]) == (FALLEN, OBJECTS >> 8) and figs and figs[-1][8] == JOKER:
        g = g[:8] + (JOKER, g[9])
    figs.append(g)
    return g


class Shapes:
    """The picture of each drawing, decoded from the bytes the game would draw, kept by those bytes."""

    def __init__(self, outline=True):
        self.outline, self.d = outline, {}

    def get(self, mem, rows, w, data, back, joint):
        k = bytes(mem[data:data + 2 * rows * w]), rows, w, back, joint
        if k not in self.d:
            _r, _w, ink, clear, through = decode(mem, 0, rows, w, data)
            d = solid(ink, clear, through, w, self.outline, joint)
            self.d[k] = {(8 * w - 1 - x if back else x, y): v for (x, y), v in d.items()}
        return self.d[k]


def expected(patch, mem, figs, shapes):
    """{(x, line): RRRGGGBB} the sprites of a list must show inside the play area."""
    out = {}
    for _lv, _g, rows, w, data, c, top, back, kind, joint in figs:
        for (a, b), v in shapes.get(mem, rows, w, data, back, joint).items():
            x, y = 16 + 8 * c + a, 8 + top + b
            if PLAY[0] <= x < PLAY[1] and PLAY[2] <= y < PLAY[3]:
                out[x, y] = patch.pal[16 * kind + v]
    return out


def sprite_pixels(ns, pal):
    """{(x, line): RRRGGGBB} the visible 4-bit sprites show inside the play area (the clip window), higher numbers in front."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        four = a[3] & 0x40 and a[4] & 0x80
        base, row = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128, 16 * (a[2] >> 4)
        for j in range(16):
            y = (Y + j) % 512 - 32
            if not PLAY[2] <= y < PLAY[3]:
                continue
            for i in range(16):
                x = (X + (15 - i if a[2] & 8 else i)) % 512 - 32
                if not PLAY[0] <= x < PLAY[1]:
                    continue
                b = ns.pattern[base + j * 8 + (i >> 1)]
                v = b >> 4 if not i & 1 else b & 15
                if not four or a[2] & 6:
                    out[x, y] = -1              # an 8-bit, turned or upside-down sprite is never built
                elif v:
                    out[x, y] = pal[row + v]
    return out


def shown(ns):
    return sum(1 for a in ns.attrs if a[3] & 0x80)


def plotted(mem, R, pc, slot='x'):
    """The pixels the game's own drawer stores from this state on an empty and on a full buffer -> ({ink}, {mask only}) in the play area."""
    from .simpool import machine
    out = []
    for fill in (0, 255):
        m = bytearray(mem)
        m[BUFFER:0x10000] = bytes([fill]) * (0x10000 - BUFFER)
        sim = machine(_rw(), m, list(R), slot, copy=True)
        sim.set_tracer(_Ports())
        r = sim.registers
        level, back = DRAWERS[pc]
        m = sim.memory
        m[(MIRROR5 if level else MIRROR1) + 0x3A] = 0x5C             # not-address: the game's own table has 0x4C here, one pixel short
        sp = r[12]
        end = S('local.missile.end') + (L5 if level else 0)
        stop = (lambda q: q[24] == end) if back is None else (lambda q: q[12] == sp + 2 and q[24] not in (pc,))
        if not _run(sim, stop, 60000):          # not-address: instruction budget
            return None
        out.append(bytes(sim.memory[BUFFER:0x10000]))
    ink, msk = set(), set()
    for i in range(0x1000):                     # not-address: the buffer's size
        v0, v1 = out[0][i], out[1][i]
        if v0 or v1 != 255:
            line, c = (i >> 8) + (i >> 5 & 7) * 16, i & 31
            if 1 <= c <= 27 and line < 128:
                for k in range(8):
                    if v0 & 0x80 >> k:
                        ink.add((8 + 8 * c + k, 8 + line))
                    elif not v1 & 0x80 >> k:
                        msk.add((8 + 8 * c + k, 8 + line))
    return ink, msk


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def _sites(patch, level):
    return {a + i for a, old, new in _of(patch, level) for i in range(len(new))}


def _common(patch, f, nm, ns, speed, oa, pa, sp0, level):
    """Checks every hook shares: pages and speed given back, no colour written, the game's memory and screen equal."""
    if nm.at != {0: 0xFF, 2: 10, 3: 11} or nm.bad:
        f.append(('a page left mapped or a stray MMU write', str(nm.at), nm.bad))
    if nm.palw:
        f.append('a sprite colour changed in play')
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.c['upload into a shown pattern!']:
        f.append('a pattern sent into one on show')
    if nm.torn:
        f.append(('a sprite changed while the beam is in the play area', nm.torn))
    if ns.state[V_LOST]:
        f.append(('a piece lost', ns.state[V_LOST]))
        ns.state[V_LOST] = 0
    sites = _sites(patch, level) | {(SPARE + (L5 if level else 0)) + i for i in (0, 1)}
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
    if md:
        f.append(('memory or screen differs', len(md), ['%04X' % a for a in md[:4]]))


def pass_event(patch, mem, R, ns, shapes, level, banks, speed=0, plot=False):
    """A pass from its first drawing (DRAW) to the end of its copy: the original without its figures and the patched game from the same
    state. -> ([failures], info)"""
    from .simpool import machine
    f, off = [], L5 if level else 0
    stop = lambda q: q[24] == (AFTER5 if level else AFTER)
    so = machine(_rw(), silent(mem, level), list(R), 'o', copy=True)
    so.set_tracer(_Ports(so, banks))
    figs, truth = [], []

    def seen(pc, r, m):
        if pc in DRAWERS and DRAWERS[pc][0] == level:
            g = add_drawn(figs, pc, r, m)
            if plot:
                src = bytearray(m)
                src[hwaddr.SCREEN:] = src[hwaddr.SCREEN:]
                for lo, hi, code, _n in WRITES:                 # its stores back
                    for i in range(lo + off, hi + off):
                        if bytes(src[i:i + 2]) == code[:2] and src[i + 2] == 0:
                            src[i + 2] = code[2]
                truth.append((g, plotted(src, r, pc)))
    if not _run(so, stop, seen=seen):
        return ['the original did not reach the end'], None
    sp = machine(_rw(), with_sites(patch, mem, level), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, patch, t=R[25], banks=banks, speed=speed)
    t0 = nm.now()
    try:
        ok = _run(sp, stop)
    except Exception as e:                      # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None
    if not ok:
        return ['patched did not reach the end'], None
    t_new, t_old = nm.now() - t0, so.registers[25] - R[25]
    ro, rp = so.registers, sp.registers
    bad = [(hooklib.R_NAMES[i] if hasattr(hooklib, 'R_NAMES') else i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if bad:
        f.append(('registers', bad[:4]))
    oa, pa = so.memory, sp.memory
    _common(patch, f, nm, ns, speed, oa, pa, R[12], level)
    if ns.state[V_PEND]:
        f.append('the list was not shown during the copy')
    want, got = expected(patch, oa, figs, shapes), sprite_pixels(ns, patch.pal)
    if want != got:
        d = [k for k in set(want) | set(got) if want.get(k) != got.get(k)]
        f.append(('sprite pixels differ from the figures', len(d), [(k, want.get(k), got.get(k)) for k in sorted(d)[:3]]))
    for g, tr in truth:                         # the decoded picture against the game's own drawer
        if tr is None:
            f.append('the game\'s drawer did not end')
            continue
        d = {(16 + 8 * g[5] + a, 8 + g[6] + b): v for (a, b), v in shapes.get(oa, g[2], g[3], g[4], g[7], g[9]).items()}
        ink = {k for k, v in d.items() if v == 1 and PLAY[0] <= k[0] < PLAY[1] and PLAY[2] <= k[1] < PLAY[3]}
        light = {k for k, v in d.items() if v > 1 and PLAY[0] <= k[0] < PLAY[1] and PLAY[2] <= k[1] < PLAY[3]}
        if ink != tr[0] or light - tr[1]:
            f.append(('a decoded picture is not what the game draws', '%04X' % g[1], len(ink ^ tr[0]), len(light - tr[1])))
    d = t_new - t_old
    if not T_LOW <= d <= T_HIGH and speed == 0:
        f.append(('the pass\'s time is not the original\'s', int(t_new), int(t_old)))
    ns.screen = bytes(pa[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])
    cells = {(y >> 3) * 32 + (x >> 3) for x, y in want}
    held = sum(1 for c in cells if pa[hwaddr.ATTR + c] != oa[hwaddr.ATTR + c])
    return f, {'figs': len(figs), 'shots': sum(1 for g in figs if g[8] == SHOT_KIND and g[3] == 2 and g[1] != 0 and g[4] == g[1] + 2 and mem[g[1] + 1] == 2 and g[7] is False),
               'pics': {(g[0], g[1], g[7]) for g in figs}, 'pixels': len(want), 'sprites': shown(ns), 't': d, 'nshot': sum(1 for g in figs if g[2] <= 12 and g[3] == 2 and mem[g[1] + 1] == 2 and mem[g[1]] == g[2] and g[4] == g[1] + 2 and g[8] == SHOT_KIND), 'cells': cells, 'held': held,
               'end': R[25] + t_new, 'plots': len(truth), 'sent': nm.c['pattern bytes'] // 128}


# ---- reveals, with interrupts --------------------------------------------------------------------------------------------

def ula_colour(b, at, k):
    """RRRGGGBB of pixel k of byte b in a cell at."""
    return INK16[(at & 7 if b & 0x80 >> k else at >> 3 & 7) | (at >> 3 & 8)]


def picture(scr):
    """{(x, line): RRRGGGBB} the play area of 6912 screen bytes."""
    out = {}
    for y in range(PLAY[2], PLAY[3]):
        o, a = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2, hwaddr.SCREEN_SIZE + (y >> 3) * 32
        for c in range(PLAY[0] >> 3, PLAY[1] >> 3):
            for k in range(8):
                out[8 * c + k, y] = ula_colour(scr[o + c], scr[a + c], k)
    return out


def seen_picture(ns, scr, sprites):
    """What the build shows in the play area: the screen, the sprites, Layer 2 where it is on, in the order NextReg 0x15 sets."""
    out = picture(scr)
    out.update(sprites)
    if ns.layer:
        for x, y in out:
            v = ns.l2[y * 256 + x]
            if v != CLEAR2:
                if ns.nr.get(0x15) != ORDER_L:
                    return None
                out[x, y] = v
    return out


class Clocked:
    """A machine that runs on with its frames: real time, the game's own IM 2 handler, HALT."""

    def __init__(self, sim, now, t0):
        self.sim, self.now, self.next, self.frame, self.ei = sim, now, t0 // FRAME * FRAME + FRAME, 0, False

    def step(self):
        """One instruction (or the interrupt)."""
        R, m = self.sim.registers, self.sim.memory
        pc, now = R[24], self.now()
        if now >= self.next:
            self.frame += 1
            self.next += FRAME
            self.due = True
        if self.due and now - (self.next - FRAME) > 300:                        # not-address: the interrupt line's length and some
            self.due = False
        if self.due and R[26] and not self.ei:
            self.due = False
            if m[pc] == 0x76:
                pc += 1
            R[26] = 0
            sp = R[12] - 2 & 0xFFFF
            m[sp], m[sp + 1], R[12] = pc & 255, pc >> 8, sp
            v = R[14] << 8 | 0xFF
            R[24] = m[v] | m[v + 1 & 0xFFFF] << 8
            R[25] += 19
            R[15] = R[15] & 0x80 | R[15] + 1 & 0x7F
            return
        op = m[pc]
        if op == 0x76:
            if not R[26]:
                raise ValueError('HALT with interrupts off')
            R[25] += 4
            R[15] = R[15] & 0x80 | R[15] + 1 & 0x7F
            self.ei = False
            return
        self.ei = op == 0xFB
        self.sim.opcodes[op]()

    def until(self, stop, seen=None, limit=3000000):                            # not-address: instruction budget
        R = self.sim.registers
        for _ in range(limit):
            if stop(R):
                return
            if seen:
                seen(R)
            self.step()
        raise ValueError('a reveal does not go on (at %04X)' % R[24])
    due = False


def piece_at(R):
    """The first pixel of the 4 x 4 piece at the PIECE site: (x, line)."""
    de, c = R[4] << 8 | R[5], R[3]
    return (de & 31) * 8 + (4 if c & 1 else 0), (de >> 8 & 0x18) << 3 | (de & 0xE0) >> 2 | de >> 8 & 7


def reveal_event(patch, mem, R, ns, shapes, level, banks, every=60, speed=0):
    """A whole reveal, the original without its figures beside the build, frame by frame: the old view's sprites leave with the
    pieces of the old view, the first view's come with the new pieces. Starts at REVEAL, or at FIRST (Batman drawn, then the
    reveal). -> ([failures], info)"""
    from .simpool import machine
    f, first = [], R[24] in (FIRST, FIRST5)
    mem = bytearray(mem)
    if not first and ns.screen:
        mem[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER] = ns.screen                    # the build's screen: without the figures
    sp0 = R[12]
    if first:
        stop = lambda q: q[24] == R[24] + 6 and q[12] == sp0
    else:
        ret = _word(mem, sp0)
        stop = lambda q: q[24] == ret and q[12] == sp0 + 2
    so = machine(_rw(), silent(mem, level), list(R), 'o', copy=True)
    so.set_tracer(_Ports(so, banks))
    sp = machine(_rw(), with_sites(patch, mem, level), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, patch, t=R[25], banks=banks, speed=speed)
    base = R[25] - nm.now()
    co = Clocked(so, lambda: so.registers[25], R[25])
    cp = Clocked(sp, lambda: nm.now() + base, R[25])
    old = picture(mem[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])
    old.update(sprite_pixels(ns, patch.pal) if not first else {})
    figs, done, new, n, samples = [], set(), None, 0, 0
    at_piece = lambda q: q[24] == PIECE_END or stop(q)
    pics = None
    lag, cells, held = 0, set(), 0

    def noted(q):
        pc = q[24]
        if pc in DRAWERS and DRAWERS[pc][0] == level:
            add_drawn(figs, pc, q, so.memory)
        elif pc == PIECE:
            x, y = piece_at(q)
            if PLAY[0] <= x < PLAY[1] and PLAY[2] <= y < PLAY[3]:
                done.add((x, y))
    while True:
        co.until(at_piece, noted)               # the original, then the build, to the next piece
        cp.until(at_piece)
        if new is None:
            b = so.memory[BUFFER:0x10000]
            scr = bytearray(so.memory[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])
            for y in range(128):                # the new view as the buffer holds it: byte 1 of a line at column 2
                yy = y + 8
                o = (yy & 0xC0) << 5 | (yy & 7) << 8 | (yy & 0x38) << 2
                k = (y & 15) * 256 + (y >> 4) * 32
                scr[o + 2:o + 29] = b[k + 1:k + 28]
            new = picture(scr)
            want = expected(patch, so.memory, figs, shapes)
            new.update(want)
            cells = {(y >> 3) * 32 + (x >> 3) for x, y in want}
        lag = max(lag, abs(co.frame - cp.frame))
        end = stop(so.registers)
        if end != stop(sp.registers):
            f.append('the reveals do not end together')
            break
        if n % every == 0 or end:
            samples += 1
            if pics is None:
                pics = sprite_pixels(ns, patch.pal)
            got = seen_picture(ns, sp.memory[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER], sprite_pixels(ns, patch.pal) if end else pics)
            bad = [q for q, v in old.items() if (got or {}).get(q) != (new[q] if (q[0] & ~3, q[1] & ~3) in done else v)]
            if bad:
                f.append(('a reveal shows another picture', n, len(bad), [(q, got and got[q], old[q], new[q]) for q in sorted(bad)[:3]]))
                break
        if end:
            break
        n += 1
        co.step()
        cp.step()
    ro, rp = so.registers, sp.registers
    bad = [(i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i] and i != 15]        # R: the interrupts fall between other instructions
    if bad and not f:
        f.append(('registers after a reveal', bad[:4]))
    _common(patch, f, nm, ns, speed, so.memory, sp.memory, sp0, level)
    if ns.layer or ns.nr.get(0x15, ORDER_N) != ORDER_N or bytes(ns.l2) != bytes([CLEAR2]) * len(ns.l2):
        f.append('Layer 2 not off and clear after a reveal')
    if len(done) != (PLAY[1] - PLAY[0]) * (PLAY[3] - PLAY[2]) // 16:
        f.append(('a reveal leaves pieces out', len(done)))
    if shown(ns) and not first:
        f.append(('sprites left on after a view has gone', shown(ns)))
    ns.screen = bytes(sp.memory[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])
    return f, {'frames': (co.frame, cp.frame), 'pieces': n, 'samples': samples, 'sprites': len(pics or ()), 'lag': lag,
               'cells': cells, 'held': held, 'first': first}


def short_event(patch, mem, R, ns, level, banks, stop, speed=0, dead=()):
    """A hook from its site to stop(registers): registers, memory and what is shown afterwards. -> [failures]"""
    from .simpool import machine
    f = []
    mem = bytearray(mem)
    so = machine(_rw(), silent(mem, level), list(R), 'o', copy=True)
    so.set_tracer(_Ports(so, banks))
    sp = machine(_rw(), with_sites(patch, mem, level), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, patch, t=R[25], banks=banks, speed=speed)
    if not _run(so, stop) or not _run(sp, stop):
        return ['a hook did not reach its end']
    ro, rp = so.registers, sp.registers
    bad = [(i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i] and i not in dead]
    if bad:
        f.append(('registers', bad[:4]))
    if R[24] == CLEAR:                          # the cells go black over some lines of the beam, as in the original: no better moment
        nm.torn = 0
    _common(patch, f, nm, ns, speed, so.memory, sp.memory, R[12], level)
    return f


# ---- the replay ----------------------------------------------------------------------------------------------------------

PCS = {DRAW: 'pass', DRAW5: 'pass', FIRST: 'first view', FIRST5: 'first view', REVEAL: 'reveal', REVEAL_END: 'reveal end', CLEAR: 'clear'}
PLOT_EVERY = 16                         # not-address: every so many passes the game's own drawer runs for each drawing
VIS_METHOD = ('at every pass of the replay: the colour cells of the converted build after the pass against the original run without '
              'its figures; cells checked = the cells the pass\'s sprites show in; original = the cells the whole original shows a figure in')
VIS_ZERO = 'the figure drawers write no colour cell: every figure is black on the one paper colour of the view'


def _event(patch, st, ns, shapes, speed):
    kind, R, mem, _ns, pc, level, banks = st
    mem, R = bytearray(mem), list(R)
    if kind == 'pass':
        return pass_event(patch, mem, R, ns, shapes, level, banks, speed=speed)[0]
    if kind in ('first view', 'view goes'):
        return reveal_event(patch, mem, R, ns, shapes, level, banks, every=200, speed=speed)[0]
    return _short(patch, kind, mem, R, ns, level, banks, speed)


def _short(patch, kind, mem, R, ns, level, banks, speed=0):
    sp0 = R[12]
    if kind == 'reveal':
        stop = lambda q: q[24] == REVEAL + 3
    elif kind == 'clear':
        stop = lambda q: q[24] == CLEAR + 4
    else:
        stop = lambda q: q[12] == sp0 + 4
    f = short_event(patch, mem, R, ns, level, banks, stop, speed, (1,) if kind == 'reveal' else ())          # not-address: F: OR A follows
    if kind == 'clear' and shown(ns):
        f.append(('sprites left on when the cells go black', shown(ns)))
    return f


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every pass of levels 1 and 5 the original without its figures and the build run from the same
    state; at a reveal with sprites on show, and at each level's first view, both run through the whole reveal with their interrupts;
    every other time a hook is reached, the hook alone. -> (Counter, examples[, states])"""
    from . import rzx as RZ
    c, ex, states, hits = collections.Counter(), collections.defaultdict(list), [], collections.Counter()
    ns, shapes = Ns(patch), Shapes(patch.outline)
    st = {'frame': 0, 'lo': 10 ** 9, 'hi': -10 ** 9, 'sum': 0, 'pics': set(), 'skip': False}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def keep(kind, R, mem, pc, level, banks, limit):
        if collect and c['kept ' + kind] < limit:
            c['kept ' + kind] += 1
            states.append((kind.split(',')[0], R, bytes(mem), ns.copy(), pc, level, banks))

    def on_pc(pc, sim):
        hits[pc] += 1
        kind = PCS.get(pc)
        if kind is None:
            return
        mem = flat64(sim.memory)
        level = level_of(mem) if not sim.memory.o7ffd & 7 else None
        if kind in ('pass', 'first view') and (level is None or pc != ((DRAW, DRAW5) if kind == 'pass' else (FIRST, FIRST5))[level]):
            return
        if st['skip'] and kind in ('reveal', 'reveal end'):     # inside a reveal already watched whole
            st['skip'] = kind != 'reveal end'
            return
        R, banks = list(sim.registers), [bytes(b) for b in sim.memory.banks]
        if kind == 'pass':
            before = ns.copy()
            fl, info = pass_event(patch, mem, R, ns, shapes, level, banks, plot=c['pass'] % PLOT_EVERY == 1)
            if info is None and fl == ['the original did not reach the end']:   # the level ends here: the pass goes on into the reveal
                ns.__dict__.update(before.__dict__)
                # what its hooks have put into the list was never shown: the build's state as they leave it
                last_pass(patch, mem, R, ns, level, banks)
                c['passes that end a level'] += 1
                return
            c['pass'] += 1
            c['passes in level %d' % (5 if level else 1)] += 1
            if info:
                rich = min(info['figs'], 24) // 3
                if collect and c['kept pass %d,%d' % (level, rich)] < collect:
                    c['kept pass %d,%d' % (level, rich)] += 1
                    states.append(('pass', R, bytes(mem), before, pc, level, banks))
                c['drawings'] += info['figs']
                c['sprite pixels compared'] += info['pixels']
                c['most sprites'] = max(c['most sprites'], info['sprites'])
                c['drawings run by the game itself'] += info['plots']
                c['patterns sent'] += info['sent']
                c['most patterns sent in a pass'] = max(c['most patterns sent in a pass'], info['sent'])
                st['lo'], st['hi'], st['sum'] = min(st['lo'], info['t']), max(st['hi'], info['t']), st['sum'] + info['t']
                st['pics'] |= info['pics']
                c['passes a frame longer'] += int((info['end'] + 3000) // FRAME) != int((info['end'] - info['t'] + 3000) // FRAME)      # not-address: T of the calls left
                c['visible colour cells checked'] += len(info['cells'])
                c['visible colour cells holding a figure colour'] += info['held']
                c['visible colour cells the original shows a figure in'] += len(info['cells'])
        elif kind == 'first view' or kind == 'reveal' and shown(ns):
            kind = 'first view' if kind == 'first view' else 'view goes'
            keep(kind, R, mem, pc, level, banks, 1)
            fl, info = reveal_event(patch, mem, R, ns, shapes, level, banks)
            st['skip'] = True
            c['views come' if info['first'] else 'views go'] += 1
            c['reveal pictures compared'] += info['samples']
            c['reveal frames out of step at most'] = max(c['reveal frames out of step at most'], info['lag'])
            c['reveal sprite pixels'] += info['sprites']
        else:
            keep(kind, R, mem, pc, level, banks, 2)
            fl = _short(patch, kind, mem, R, ns, level, banks)
            c['other hooks reached'] += 1
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    if c['pass']:
        c['pass T over the original: mean'] = int(st['sum'] / c['pass'])
        c['pass T over the original: least'] = int(st['lo'])
        c['pass T over the original: most'] = int(st['hi'])
    c['different drawings'] = len(st['pics'])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def last_pass(patch, mem, R, ns, level, banks):
    """The pass that ends a level: the build alone, from its first drawing to the reveal it goes on into."""
    from .simpool import machine
    sp = machine(_rw(), with_sites(patch, mem, level), list(R), 'p', copy=True)
    ns.nr[7] = 0
    _Nm(sp, ns, patch, t=R[25], banks=banks, speed=0)
    _run(sp, lambda q: q[24] == REVEAL)


# ---- cases the recording may not reach -----------------------------------------------------------------------------------

def list_event(patch, level, items, ns, t=0, speed=0):
    """A made-up pass on a level's own memory: items [(site, HL or the shot's number, D or line, E)] go through the drawers and hooks, then
    the copy. -> [failures]"""
    from .simpool import machine
    f, mem = [], bytearray(patch.views[level])
    off, back = L5 if level else 0, TAIL + 0x60             # not-address: a free address past the tail as the return
    shots = SHOTS5 if level else SHOTS
    so = machine(_rw(), silent(mem, level), None, 'o', copy=True)
    so.set_tracer(_Ports(so, patch.bank_views))
    sp = machine(_rw(), with_sites(patch, mem, level), None, 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, patch, t=t, banks=patch.bank_views, speed=speed)
    figs, sp0 = [], S('local.level5.spare.stack')
    for n, (site, hl, d, e) in enumerate(list(items) + [(COPY + off, 0, 0, 0)]):
        for sim in (so, sp):
            q, m = sim.registers, sim.memory
            for i in range(24):
                q[i] = (37 * i + 11 * n) & 255
            q[24], q[26], q[12] = site, 0, sp0
            m[sp0], m[sp0 + 1] = back & 255, back >> 8
            if site == SHOT + off:
                m[OPER_SHOT + off] = (shots & 255) + 2 * hl
                m[OPER_SHOT + off + 1] = shots >> 8
                q[0], q[5] = d, e
            else:
                q[4], q[5], q[6], q[7] = d, e, hl >> 8, hl & 255
        if site != COPY + off:
            add_drawn(figs, site, so.registers, so.memory)
        end = S('local.missile.end') + off
        stop = (lambda q: q[24] == end) if site == SHOT + off else (lambda q: q[24] == back)
        if not _run(so, stop) or not _run(sp, stop):
            return ['a made-up drawing does not end']
        bad = [i for i in CMP if so.registers[i] != sp.registers[i]]
        if bad:
            f.append(('registers after a made-up drawing', n, bad))
    _common(patch, f, nm, ns, speed, so.memory, sp.memory, sp0, level)
    want, got = expected(patch, so.memory, figs, Shapes(patch.outline)), sprite_pixels(ns, patch.pal)
    if want != got:
        f.append(('made-up drawings: sprite pixels differ', len([k for k in set(want) | set(got) if want.get(k) != got.get(k)]), figs[0][1]))
    return f


def picture_cases(patch, every=1):
    """Every record and every shot picture of both levels, as stored and mirrored, whole and cut at each side of the play area."""
    c = collections.Counter()
    places = ((30, 20), (4, 40), (62, 60), (40, 254), (20, 106), (2, 0), (50, 81))          # not-address: y / 2 and x / 4 of a drawing
    for level in (0, 1):
        off, ns, work = L5 if level else 0, Ns(patch), []
        base = {0: FIGURES5 if level else FIGURES, 1: OBJECTS, 2: OBJECTS}
        for k, (t, i, _y, _x, _g, _kind) in enumerate(records(patch.views[level], level)):
            for back in (False, True):
                d, e = places[(k + back) % len(places)]
                e = e & 0xFE | (t == 2)
                work.append(((MIRROR if back else STORED) + off, base[t] + 4 * i, d, e))
        for i in range(32):
            work.append((SHOT + off, i, 8 * (i & 15), 1 + i % 28))
        for n in range(0, len(work), 6 * every):
            c['picture cases'] += len(work[n:n + 6])
            for k in list_event(patch, level, work[n:n + 6], ns, t=n * 977 % FRAME, speed=n // 6 & 3):
                c['level %d pictures: %s!' % (5 if level else 1, k[0] if isinstance(k, tuple) else k)] += 1
                if c['  example'] < 3:
                    c['  example'] += 1
                    c['  %s' % str(k)[:200]] += 1
    return c


def crowd_case(patch):
    """Passes with so many different pieces that pattern slots must be used again, some of them on show: never one of those."""
    c = collections.Counter()
    for level in (0, 1):
        off, ns = L5 if level else 0, Ns(patch)
        base = (FIGURES5 if level else FIGURES, OBJECTS)
        big = [base[t] + 4 * i for t, i, _y, _x, g, _k in records(patch.views[level], level) if t < 2 and patch.views[level][g] * patch.views[level][g + 1] >= 24]
        item = lambda n: (STORED + off, big[n % len(big)], 28 + n % 5, 20 + 2 * (n % 7))
        stay = [item(n) for n in range(6)]      # the same six at the end of every pass, new ones before them
        lists = [[item(6 + 8 * k + j) for j in range(8)] + stay for k in range(20)]
        for n, work in enumerate(lists):
            c['crowded passes'] += 1
            for k in list_event(patch, level, work, ns, t=n * 7919 % FRAME):
                c['level %d, a crowded pass: %s!' % (5 if level else 1, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def swap_case(patch):
    """The game's own routine brings each level block in from the patched banks: the hooks and the NOPs arrive with it."""
    out = []
    banks = [bytearray(b) for b in patch.bank_views]
    for b, at, _old, new in patch.stored:
        banks[b][at:at + len(new)] = new
    m = swapped(banks, 3)
    for _round in range(2):
        v = flat_of(m)
        out += ['level 5 comes in without its hook at %04X' % a for a, _o, new in patch.sites5 if bytes(v[a:a + len(new)]) != new]
        m = swapped(m, 1)
        v = flat_of(m)
        out += ['level 1 comes back without its hook at %04X' % a for a, _o, new in patch.sites if bytes(v[a:a + len(new)]) != new]
        m = swapped(m, 3)
    return out


def setup_case(patch):
    """The start-up code: palette, clip windows, order, Layer 2 off, no sprite shown."""
    from .simpool import machine
    m = bytearray(0x10000)
    at = patch.syms['setup']
    m[at:at + len(patch.stub_extra)] = patch.stub_extra
    R = [0] * 30
    R[12], R[24] = 0xBFF0, at                   # not-address: a stack of the case's own
    sim = machine(_rw(), m, R, 'p', copy=True)
    log = []

    class Nm(hooklib.NextModel):
        def nextreg(self, reg, v):
            log.append((reg, v))
            hooklib.NextModel.nextreg(self, reg, v)
    nm = Nm(sim)
    for a in nm.attrs:
        a[3] = 0x80
    if not _run(sim, lambda q: q[12] == 0xBFF2):            # not-address: the stack after its RET
        return ['the start-up code does not return']
    bad = []
    if bytes(v for r, v in log if r == 0x41) != patch.pal:
        bad.append('start-up: palette')
    if [v for r, v in log if r == 0x19] != [PLAY[0], PLAY[1] - 1, PLAY[2], PLAY[3] - 1] or (0x15, ORDER_N) not in log or (0x4B, 0) not in log:
        bad.append('start-up: clip window, order or see-through colour')
    if (0x12, L2_BANK) not in log:
        bad.append('start-up: Layer 2\'s bank')
    if any(a[3] & 0x80 for a in nm.attrs):
        bad.append('start-up: a sprite left on')
    return bad


def unit_tests(patch, states, neg=None, every=1):
    """The collected events again at the four speeds, every hide hook with sprites shown, every picture of both levels, the level routine
    on the patched banks, the start-up code."""
    c = collections.Counter()
    shapes = Shapes(patch.outline)
    name = lambda k: k[0] if isinstance(k, tuple) else k
    for st in states:
        for speed in hooklib.CLOCKS if st[0] not in ('first view', 'view goes') or neg is None else (0,):
            c['cases'] += 1
            for k in _event(patch, st, st[3].copy(), shapes, speed):
                c['%s at speed %d: %s!' % (st[0], speed, name(k))] += 1
    passes = [s for s in states if s[0] == 'pass']

    def run(pc, st, speed):
        _k, R, mem, ns0, _pc, level, banks = st
        ns, R, mem = ns0.copy(), list(R), bytearray(mem)
        for i in range(40):
            ns.attrs[i][:] = [100, 100, 0, 0xC0, 0x80]
        ns.state[V_ON] = 40                     # not-address: sprites shown
        R[24] = pc
        return [name(k) for k in _short(patch, 'clear', mem, R, ns, level, banks, speed)], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
    h = hooklib.hide_cases(passes, {CLEAR: 'cells black'}, run)
    c.update(h)
    c['hide cases'] = sum(v for k, v in h.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    c.update(picture_cases(patch, every))
    c.update(crowd_case(patch))
    for k in swap_case(patch) + setup_case(patch):
        c[k + '!'] += 1
    return c


# ---- negative controls ---------------------------------------------------------------------------------------------------

def _diagonal(ink, clear, through, width, outline=True, joint=True):
    d = solid(ink, clear, through, width, outline, joint)
    for x, y in [q for q, v in d.items() if v != 3]:
        for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            if (x + a, y + b) in through:
                d.setdefault((x + a, y + b), 3)
    return d


def _filled(ink, clear, through, width, outline=True, joint=True):
    d = solid(ink, clear, through, width, outline, joint)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 2)
    return d


NEGATIVES = ('a drawer still writes into the buffer', 'figures in another kind\'s colour', 'speed left at 28 MHz', 'R one short', 'sprites changed under the beam',
             'a pattern slot on show used again', 'mirrored pieces not turned', 'view goes and its sprites stay', 'the first view\'s sprites not covered',
             'level 5 parts not hooked', 'diagonal outline pixel', 'gap in a figure filled', 'sprites left on when the cells go black')


def negative_patches(patch):
    rom_ = bytes.fromhex(patch.prof['hooks']['rom'])

    def rom(old, new, times=1):
        if rom_.count(old) != times:
            raise ValueError('negative control: %s found %d times' % (old.hex(), rom_.count(old)))
        return Patch(rom_code=rom_.replace(old, new))

    def pal():
        p = Patch()
        p.break_dir = 1
        return p
    k = patch.syms
    call = lambda n: b'\xCD' + k[n].to_bytes(2, 'little')
    make = {'a drawer still writes into the buffer': lambda: Patch(stores=True), 'figures in another kind\'s colour': pal,
            'speed left at 28 MHz': lambda: rom(b'\xED\x92\x07\xF1', b'\x00\x00\x00\xF1', rom_.count(b'\xED\x92\x07\xF1')),
            'R one short': lambda: rom(b'\xC6' + bytes([K_PART]) + b'\xE6\x7F', b'\xC6' + bytes([K_PART - 1]) + b'\xE6\x7F', rom_.count(b'\xC6' + bytes([K_PART]) + b'\xE6\x7F')),
            'sprites changed under the beam': lambda: rom(b'\xFE\x88\xD8', b'\xFE\x88\x00'),
            'a pattern slot on show used again': lambda: rom(b'\x96\xFE\x02\x30', b'\x96\xFE\x01\x30'),
            'mirrored pieces not turned': lambda: rom(b'\xE6\x01\x07\x07\x07\xB1', b'\xE6\x00\x07\x07\x07\xB1', 2),
            'view goes and its sprites stay': lambda: Patch(leave=('e_rv',)), 'the first view\'s sprites not covered': lambda: rom(call('cover'), b'\x00\x00\x00'),
            'level 5 parts not hooked': lambda: Patch(leave=('e_s5',)), 'diagonal outline pixel': lambda: Patch(solidf=_diagonal),
            'gap in a figure filled': lambda: Patch(solidf=_filled), 'sprites left on when the cells go black': lambda: Patch(leave=('e_cl',))}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    if getattr(p, 'break_dir', 0):              # every picture one palette row on
        for b in (DIR_BANK,):
            d = bytearray(p.extra_banks[b])
            for lv in (0, 1):
                for i in range(0, DIR_FREE, 2):
                    a = d[lv * PAGE_N + i] | d[lv * PAGE_N + i + 1] << 8
                    if a:
                        d[lv * PAGE_N + a + 1] ^= 0x10          # not-address: the palette row
            p.extra_banks[b] = bytes(d)
    return p


# ---- the run -------------------------------------------------------------------------------------------------------------

TAIL_SIZE = 0x100                       # not-address: the start-up tail's place


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and the tail, with and without NEXLOAD: at the snapshot's PC registers, paging and every bank are the
    (patched) snapshot's, the start-up tail's place aside; the hooks are in alt ROM image 0; the pictures are in place."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.copy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload)
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game', str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s.banks, s.port7ffd & 7)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_SIZE]
        if diffs:
            bad.append((nexload, 'RAM differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if st['p7ffd'] != s.port7ffd:
            bad.append((nexload, 'paging', st['p7ffd']))
        banks = nextboot.load_nex(nex)[0]
        if any(bytes(banks[b]) != bytes(s.banks[b]) for b in range(8)):
            bad.append((nexload, 'a bank differs'))
        if p.hooks:
            lo, hi = p.altrom0
            if bytes(st['alt'][0][lo:hi]) != bytes(p.page[lo - PAGE_N:hi - PAGE_N]):
                bad.append((nexload, 'alt ROM image 0'))
            if any(bytes(banks.get(b, b'')) != d for b, d in p.extra_banks.items() if DIR_BANK <= b < L2_BANK + 3):
                bad.append((nexload, 'a picture bank is not in place'))
            if (0x15, ORDER_N) not in st['nrlog']:
                bad.append((nexload, 'sprites not switched on'))
    return bad


def rom_paths(a, out, name, runtime, say):
    """The generic check of every ROM byte the game uses in the recordings, and of the start-up tail (nextboot.rom_paths). -> passed"""
    import glob
    from . import nextboot
    nexes = sorted(glob.glob(os.path.join(glob.escape(out), glob.escape(name) + '*.nex')))
    res = nextboot.rom_paths(nexes, list(a.rzx), stop=getattr(a, 'quick', None), z80=runtime)
    status, why, cov = runchecks.rom_paths(res, list(a.rzx), nexes)
    runchecks.add(runchecks.RUN, 'rom_paths', status, why, coverage=cov)
    say('ROM paths : ROM model %s: %s' % (nextboot.rom_model(), status))
    for n in nexes:
        for x in res[n][1]:
            say('            ' + x)
    return status == 'pass'


def _convert(z80, path, patch):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch)
    data = zt.automap_off(open(path, 'rb').read())
    with open(path, 'wb') as f:
        f.write(data)


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (levels 1 and 5: Batman, gunmen, the Joker, shots, bombs, drops, rats, stones -> 4-bit sprites in one fixed colour a kind '
        'with a 1-pixel outline; scenery, rope and panel on the ULA; levels 2-4 as the original)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain, spr = os.path.join(out, name + '.nex'), os.path.join(out, name + '_sprites.nex')
    ok = True
    pp, patch = PlainPatch(), Patch()
    toggles, options = {}, []
    todo = [('Plain     ', plain, pp, None, None), ('Sprites   ', spr, patch, None, None)]
    todo += [('Toggle    ', os.path.join(out, '%s_%s.nex' % (name, x)), Patch(**kw), mod, x)
             for mod, x, kw in ((figoutline, 'nooutline', {'outline': False}), (playercolour, 'gamecolour', {'game_colour': True}))]
    for label, path, p, mod, x in todo:
        _convert(z80, path, p)
        bad = boot_check(path, z80, p)
        if mod and os.path.getsize(path) != os.path.getsize(spr):
            bad.append('another length than the default build')
        ok = ok and not bad
        say('%s: %s%s  %s  boot %s' % (label, '"%s"  ' % mod.MENU if mod else '', os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        if mod:
            toggles.update(mod.toggle(os.path.basename(path)))
            options.append((mod.MENU, p))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    outcomes, quick = {}, getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['pass'] > 0
        say('Verify    : %s  %d frames; passes %d (level 1 %d, level 5 %d), drawings %d, %d different ones; views come %d, go %d; other hooks %d; %d sprite pixels '
            'compared; most sprites %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['pass'], cc['passes in level 1'], cc['passes in level 5'], cc['drawings'], cc['different drawings'],
                cc['views come'], cc['views go'], cc['other hooks reached'], cc['sprite pixels compared'], cc['most sprites'],
                'IDENTICAL' if not fails and cc['pass'] else 'FAILED %s' % (fails or 'no pass reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        say('            pass time over the original: mean %d T, least %d, most %d (a pass waits for its third frame of 70908 T); passes a frame longer %d; '
            'patterns sent %d, most in a pass %d; %d drawings run by the game itself' % (
                cc['pass T over the original: mean'], cc['pass T over the original: least'], cc['pass T over the original: most'], cc['passes a frame longer'],
                cc['patterns sent'], cc['most patterns sent in a pass'], cc['drawings run by the game itself']))
        say('            reveals: %d pictures compared while a view came or went, with %d sprite pixels; at most %d frame(s) out of step; %d passes that end a level' % (
            cc['reveal pictures compared'], cc['reveal sprite pixels'], cc['reveal frames out of step at most'], cc['passes that end a level']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding a figure colour'], cc['visible colour cells the original shows a figure in'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (cells the original shows a figure in, black on the view\'s paper)' % ((VIS_METHOD,) + vis))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected events x 4 speeds), %d hide cases, %d picture cases (every record and shot of both levels), %d crowded passes, level blocks swapped in and '
            'out -> %s' % (u['cases'], u['hide cases'], u['picture cases'], u['crowded passes'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:600]))
        for menu, p in options:
            co, _ = verify(p, r, stop=min(quick or 1500, 1500))
            cf = {k: v for k, v in co.items() if k.endswith('!')}
            ok = ok and not cf and co['pass'] > 0
            say('Option    : %s: %d frames, %d passes, %d sprite pixels -> %s' % (
                menu, co['frames'], co['pass'], co['sprite pixels compared'], 'IDENTICAL' if not cf else 'FAILED %s' % cf))
        few = [s for s in states if s[0] != 'pass'] + sorted((s for s in states if s[0] == 'pass'), key=lambda s: -s[4])[:2]
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 700, 700))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            if not k:
                k = sum(v for kk, v in unit_tests(p, few, neg=n, every=2).items() if kk.endswith('!'))
            got = bool(k) if nc['pass'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = rom_paths(a, out, name, z80, say) and ok
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

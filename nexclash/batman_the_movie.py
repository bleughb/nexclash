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
DRAW, AFTER = S('local.draw'), S('local.after.copy')
STORED, MIRROR, SHOT = S('plotter.entry'), S('local.plot.mirror'), S('local.shot')
COPY, BAND = S('copier.entry'), S('local.copy.band')
REVEAL, PIECE, PIECE_END, REVEAL_END = S('local.reveal'), S('local.reveal.piece'), S('local.reveal.piece.end'), S('local.reveal.end')
CLEAR, SWAP, LEVEL_NOW = S('screen.clear'), S('local.level.swap'), S('local.level.now')
OPER_SHOT, SHOTS, SHOTS5 = S('local.operand.shot'), S('local.shots'), S('local.level5.shots')
FIGURES, FIGURES5, OBJECTS = S('figure.table'), S('local.level5.figures'), S('local.objects')
BUFFER, TAIL = S('buffer.base'), S('start.tail')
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
INKS, LIST, STAMP, OWNER, SLOT = 0x40, 0x100, 0x400, 0x500, 0x600                   # not-address: state page offsets (as in the asm)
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
        if T.expected(k) and k in ('main.loop', 'local.draw', 'local.after.copy', 'attr.writer', 'local.reveal.piece.end'):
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


def solid(ink, clear, through, width, outline=True):
    """{(x, y): 1 the drawing / 2 the light inside the body / 3 outline}. The game's own mask clears a surround of paper round every
    part; what of it touches the drawing only corner to corner, or not at all, is left out: 1 pixel, up, down, left and right. The
    pictures end at a joint with the next part, so a picture's own top and bottom edge is no outside."""
    near = figoutline.NEAR4
    clear, out = set(clear), set(through)
    while ink:
        off = {p for p in clear if not any((p[0] + a, p[1] + b) in ink for a, b in near) and any((p[0] + a, p[1] + b) in out for a, b in near)}
        if not off:
            break
        clear -= off
        out |= off
    d = dict.fromkeys(ink, 1)
    for x, y in clear:
        edge = bool(ink) and (any((x + a, y + b) in out for a, b in near) or x in (0, 8 * width - 1))
        if outline or not edge:
            d[x, y] = 3 if edge else 2
    return d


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

    def entry(place, pic, kind, y, x):
        rows, w, ink, clear, through = pic
        if not 1 <= rows <= 48 or not 1 <= w <= 5:
            raise ValueError('level %d: a picture of %d x %d' % (level, rows, w))
        whole = solidf(ink, clear, through, w)
        t = tiles(whole if outline else solidf(ink, clear, through, w, False), whole, w)
        page[place:place + 2] = len(page).to_bytes(2, 'little')
        page.extend([len(t), kind << 4, y, x & 255, w])
        for dx, mx, dy, pat in t:
            if pat not in known:
                known[pat] = len(pats) // 128
                pats.extend(pat)
            page.extend([dx, mx & 255, dy, known[pat] & 255, known[pat] >> 8])
    for t, i, y, x, g, kind in records(m, level):
        entry(128 * t + 2 * i, decode(m, g), kind, y, x)
    for i in range(32):
        a = _word(m, (SHOTS5 if level else SHOTS) + 2 * i)
        if m[a + 1] != 2 or not 1 <= m[a] <= 12:
            raise ValueError('level %d: shot picture %d is not one' % (level, i))
        entry(D_SHOT + 2 * i, decode(m, a, 2 * m[a], 2, a + 2), SHOT_KIND, 0, 0)
    if len(page) > PAGE_N or len(known) > MAX_PAT:
        raise ValueError('level %d: %d bytes of list, %d patterns' % (level, len(page), len(known)))
    return bytes(page), bytes(pats)


def state_page():
    p = bytearray(SLOT + MAX_PAT)
    p[V_LEV], p[V_UPD], p[V_DONE] = 0xFF, 2, 1
    p[INKS:INKS + 16] = bytes(INK16)
    p[OWNER:OWNER + 256] = b'\xFF' * 256        # not-address: 128 slots, 2 bytes each
    p[SLOT:SLOT + MAX_PAT] = b'\xFF' * MAX_PAT
    return bytes(p)


# ---- the build -----------------------------------------------------------------------------------------------------------

HOOKS1 = {STORED: 'e_s1', MIRROR: 'e_m1', SHOT: 'e_t1', COPY: 'e_c1', BAND: 'e_b1'}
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
        self.sites, self.stored, self.extra_banks = [], [], {}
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
                if bytes(view[a:a + 1]) != _expected(a - off)[:1] or a - off != COPY and bytes(view[a:a + 3]) != _expected(a - off)[:3]:
                    raise ValueError('level %d: %04X holds %s' % (5 if level else 1, a, bytes(view[a:a + 3]).hex()))
        for lo, hi, code, count in () if self.stores else WRITES:
            got = [lo + off + i + 2 for i in range(hi - lo) if bytes(view[lo + off + i:lo + off + i + 3]) == code]
            if len(got) != count:
                raise ValueError('level %d: %d stores at %04X, not %d' % (5 if level else 1, len(got), lo + off, count))
            out += [(a, b'\x12', b'\x00') for a in got]                         # LD (DE),A -> NOP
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
            one = [(a, bytes(views[0][a:a + 3]), b'\xC3' + self.syms[n].to_bytes(2, 'little')) for a, n in HOOKS0.items() if n not in self.leave]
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

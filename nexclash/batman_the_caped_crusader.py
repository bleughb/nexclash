"""Batman: The Caped Crusader, A Fete Worse than Death (Ocean, 1988, 128K) engine 'batman_the_caped_crusader': Batman, the
villains, the batarang and the small ground figures as hardware sprites over the untouched comic panel. Facts and design:
games/batman_the_caped_crusader.md; hooks: asm/batman_the_caped_crusader_hooks.asm; sites:
docs/sites/batman_the_caped_crusader.json (cards patch.display-atomic-switch, patch.preserve-r).

Every pass the game copies the panel to the screen and draws its figures over it, with interrupts off. The figure hooks sit
past the game's own cutting, make the figure's sprites and spend the drawing's own time; e_show shows them in one burst after
the pass's last drawing. The door frame and the items stay on the screen as the game draws them; their copies as sprites keep
them in front of the figures. The patterns are made here, at build time, from the snapshot's own picture table: pixel 1 the
figure in one fixed colour a kind (FIGPAL, never read from the screen), 2 the paper inside its body, 3 a 1-pixel outline.
The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os
import zlib

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, seethrough, sitetable, visiblecheck

ENGINE = 'batman_the_caped_crusader'
T = sitetable.load(ENGINE)
S = T.site
CALLS, COMMIT, AFTER = S('local.figures.call'), S('local.commit'), S('local.after.commit')
WIDE, NARROW, SOURCE = S('local.fig.wide'), S('local.fig.narrow'), S('local.fig.source')
BAT, SMALL, ITEMS = S('local.bat.draw'), S('local.small.draw'), S('local.items')
OLD, ROUND, NEXT, FILL = S('local.panel.copy'), S('local.fade.round'), S('local.fade.next'), S('attr.writer')
WAIT, FADE_TO, MESSAGE, BOXED = S('local.fade.wait'), S('local.operand.fade'), S('local.message'), S('local.box.fill')
PLOTTER, RECORDS, OBJECTS = S('plotter.entry'), S('figure.table'), S('local.objects')
TURN, RANDOM, HIT, ENERGY = S('local.turn'), S('local.random'), S('local.hit'), S('local.energy')
PANEL, SP_SAVE = S('local.panel.x'), S('local.sp.save')
FLAG, DOOR_X, FLOOR = S('local.door.flag'), S('local.door.x'), S('local.floor.y')
ITEM_TABLE, LIGHT, TICK = S('local.floor.list'), S('local.light'), S('local.tick')
ROOM, SHADES = S('local.room'), S('local.shades')
G_TABLE, G_LISTS = S('gfx.table'), S('local.gfx.offsets')
G_CLIMB, G_BAT, G_SMALL = S('local.climb.pictures'), S('local.bat.pictures'), S('local.small.pictures')
G_ITEM, G_DOOR, G_POST = S('local.item.pictures'), S('local.door.pictures'), S('local.door.posts')
RETS = (S('local.ret.slot1'), S('local.ret.slot2'), S('local.ret.slot3'))
TILE_COLOURS = S('local.tile.colours')    # one colour byte a scenery block, read when a panel is built, never written
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1, so no byte of the game's memory is lost
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
PIC_BANK, PIC_PAGES = 20, 7             # not-address: the pictures' first bank (Next pages 40-46), 5 pictures a page
STAT_PAGE = 47                          # not-address: the patterns sent at start-up (asm PAGE_ST)
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
V_BOXED, V_ON = 0x23, 0x3B              # not-address: state page offsets (as in the asm)
V_DONE, V_SMN, V_SRC, SLOTS, T_DOOR = 0x10, 0x11, RECORDS & 0xFF, 0x80, 0xA0    # not-address: state page offsets (as in the asm)
T_ID, T_LO, T_SM, LIST, IMG, IMG_SIZE = 0x100, 0x200, 0x300, 0x400, 0x800, 64   # not-address: state page offsets (as in the asm)
N_FIG, L_DOOR, L_BAT, L_SM, L_IT, N_LIST = 12, 36, 50, 51, 59, 63               # not-address: places in LIST (as in the asm)
P_STAT, P_DOOR, P_BAT, P_SM, P_ITEM, N_ITEM = 72, 72, 78, 82, 98, 24            # not-address: pattern halves (as in the asm)
ID_BAT, ID_SM = 35, 39                  # not-address: picture numbers of the batarang and the ground figures (as in the asm)
ROW_ITEM, ROW_DOOR = 5, 7               # not-address: palette rows (as in the asm)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {WIDE: 3, NARROW: 3, SOURCE: 3, BAT: 4, SMALL: 4, COMMIT: 3, OLD: 3, ROUND: 3, NEXT: 3, FILL: 3, MESSAGE: 9,
              BOXED: 3}                 # bytes of game code
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
HIDES = {OLD: 3, FILL: None}            # not-address: site -> bytes to the instruction it goes on at (None: it returns)
BOX = (48, 64, 208, 136)                # not-address: the message box: x0, line0, x1, line1 (cells 6-25, rows 8-16)
# F, B, C, D, E, H, L, A and AF' are dead after a drawing and after the items (each caller loads what it uses);
# R's low bits are loaded afresh at 0x9D57 in every pass before anything reads them, and bit 7 is compared.
DEAD = (0, 1, 2, 3, 4, 5, 6, 7, 16, 17)         # not-address: register numbers
CMP = [i for i in hooklib.CMP_R if i != 15]
TIME_FAIL = 'the pass\'s time is not the original\'s'
T_LOW, T_HIGH = -1500, 2500             # not-address: the most a converted pass may be shorter / longer, in T, no new picture
T_NEW = 4500                            # not-address: ... longer when a climbing figure cut to a few lines gets a new picture

# The figure kinds: (name, paint key, picture numbers, RRRGGGBB). One fixed colour a kind, the palette row is its place here;
# the same bytes as asm figpal. Change both after a board test (agent-chosen but Batman's, provisional).
KINDS = (('Batman', 'batman', tuple(range(28)) + (30, 31), 0xB6), ('the man in striped trousers', 'striped_man', (32, 33, 34, 35), 0xFC),
         ('the man with the balloon', 'balloon_man', (36, 37, 38, 39), 0x1F), ('the small ground figures', 'ground_figures', (), 0x1C),
         ('the batarang', 'batarang', (), 0xFF))
BODY = OUTLINE = 0x00                   # not-address: black
CELL_INK = {2: 0xA0, 3: 0xA2, 4: 0x14, 5: 0x16, 6: 0xB4, 7: 0xB6, 66: 0xE0, 67: 0xE3, 68: 0x1C, 69: 0x1F, 70: 0xFC, 71: 0xFF}  # not-address: attribute & 0x47 -> RRRGGGBB
INK_AT = {a: 4 + (a & 7) - 2 + (6 if a & 64 else 0) for a in CELL_INK}      # an item pattern's index of a cell's ink
DOOR_ROWS = (71, 7, 69, 5, 70, 6, 66, 2, 68)    # not-address: attribute & 0x47 of palette rows 7-15
_row = lambda c: bytes([0, c, BODY, OUTLINE]) + bytes(12)
_items = lambda a, b: bytes([0, a, b, 0]) + bytes(CELL_INK[k] for k in sorted(CELL_INK))
FIGPAL = (b''.join(_row(k[3]) for k in KINDS) + _items(0, 0) + _items(0xE0, 0xA0) + b''.join(_row(CELL_INK[a]) for a in DOOR_ROWS))
SKIP = (28, 29)                         # not-address: picture numbers: the batarang (its own drawer) and the status screen's hand
CLIMB = (26, 27)                        # not-address: picture numbers of the climbing pictures
N_TABLE = 40                            # not-address: pictures in the table

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            # count: the items' patterns come last and are opaque copies of their cells in the cells' colours, no figures
            'roles': dict(banks=tuple(range(PIC_BANK, PIC_BANK + 4)), count=64 * PIC_PAGES + P_ITEM - P_STAT, body=1, inside=2,
                          outline=3, bare={'door': 'an opaque copy of the door frame: ink and paper, drawn over the figures'}),
            'note': 'one fixed colour a figure kind (RRRGGGBB for all eight pixels): %s' % ', '.join(k[1] for k in KINDS)}
PAINT_KEYS = {k[1]: 16 * i + 1 for i, k in enumerate(KINDS)}        # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the panels stay on the screen as the game draws them: its cells are its map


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
    """What a paint file's keys mean: the figure kinds of the pictures whose unpatched code and tables these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in SITES_HOOK:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure kind, one RRRGGGBB colour (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def paint_figures(nex):
    """The pictures of a build (figpaint): the table of the state page, the batarang, the ground figures and the door frame."""
    page = rc.banks(nex)[STUB_BANK][hwaddr.BANK_SIZE // 2:]
    stat, out = 64 * PIC_PAGES, {}                  # not-address: the last page's first pattern
    for i in range(1, ID_SM + 8):
        e = IMG + IMG_SIZE * i
        if not page[e]:
            continue
        if i < ID_BAT:                              # a picture: its 8K page and its place in it
            first = (page[e + 1] - 2 * PIC_BANK) * 64 + (page[e + 2] | page[e + 3] << 8) // 128
        else:                                       # batarang, ground figure: its pattern half
            first = stat + page[e + 5] - P_STAT
        out['%s:%d' % (KINDS[page[e + 4] >> 4][1], i)] = ('at', [(page[e + 16 + 2 * k] - 16, (page[e + 17 + 2 * k] + 128 & 255) - 128,
                                                                   first + k) for k in range(page[e])])
    for k in range(6):                              # not-address: the frame's six pieces
        out['door:%d' % k] = ('at', [(0, 0, stat + P_DOOR - P_STAT + k)])
    return out


def recolour(nex, cmap):
    """A sprite build with the figure kinds' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    if STUB_BANK not in b or PIC_BANK not in b:
        raise ValueError('not a Batman: The Caped Crusader sprite build (banks %d and %d)' % (STUB_BANK, PIC_BANK))
    new = bytearray(b[STUB_BANK])
    have = bytearray(new[SETUP_AT:SETUP_AT + len(setup)])
    have[k:k + len(FIGPAL)] = FIGPAL
    if bytes(have) != setup:
        raise ValueError('not this version\'s Batman: The Caped Crusader sprite build (its start-up code differs)')
    new[SETUP_AT + k:SETUP_AT + k + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * BANK_N:(i + 1) * BANK_N])


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_batman_the_caped_crusader(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'port7ffd', 0) & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


# ---- the pictures: read from the game's own table --------------------------------------------------------------------------

def _word(m, a):
    return m[a] | m[a + 1] << 8


def decode(m, a, w, h, back=False):
    """A masked picture at a: w (mask, data) pairs a line, the lines written left to right and right to left by turns, as the
    game's drawers read them (0xA6CF; back: the other way round, a mirrored one). -> ({ink pixels}, {pixels only masked})."""
    ink, msk = set(), set()
    for j in range(h):
        for i in range(w):
            c = i if (j & 1 == 0) != back else w - 1 - i
            k, d = m[a], m[a + 1]
            a += 2
            for b in range(8):
                if d & 0x80 >> b:
                    ink.add((8 * c + b, j))
                elif not k & 0x80 >> b:
                    msk.add((8 * c + b, j))
    return ink, msk


def sources(m):
    """{graphic address: (kind, bytes a line, lines)} of every picture of the game's table (0x8F00), all its offsets."""
    out = {}
    for p in range(N_TABLE):
        if p in SKIP:
            continue
        kind = next(i for i, k in enumerate(KINDS) if p in k[2])
        e = G_TABLE + 6 * p                     # not-address: 6 bytes a picture
        base, flags, lst = _word(m, e + 2), m[e + 4], m[e + 5]
        if p in CLIMB:
            for k in range(4):                  # the entry names one of the four by turns
                out[G_CLIMB + 288 * k] = kind, 3, 48                # not-address: 48 lines of 6 bytes
            continue
        for k in range(8):                      # by bits 2-4 of x (0xA5D1)
            a = base + _word(m, G_LISTS + ((lst + 2 * k) & 0xFF)) & 0xFFFF
            out[a] = kind, 4, 2 * (flags & 63)
    return out


def solid(ink, msk, outline=True):
    """{(x, y): 1 figure / 2 the paper inside its body / 3 outline}: the game's own mask without its surround (figoutline)."""
    body, edge = figoutline.trim(ink, msk)
    d = {q: 1 if q in ink else 2 for q in body}
    if outline:
        d.update(dict.fromkeys(edge, 3))
    return d


def _pattern(d, tx, ty):
    return bytes(d.get((tx + 2 * k, ty + j), 0) << 4 | d.get((tx + 2 * k + 1, ty + j), 0) for j in range(16) for k in range(8))


def tiles(ink, msk, w, outline=True, solidf=solid):
    """A picture's 16 x 16 pieces -> [(dx, dx mirrored in a picture w bytes wide, dy, pattern)]; the same pieces with and without
    the outline."""
    whole, shown = solidf(ink, msk, True), solidf(ink, msk, outline)
    x0, y0 = min(a for a, b in whole), min(b for a, b in whole)
    x1, y1 = max(a for a, b in whole), max(b for a, b in whole)
    out = []
    for ty in range(y0, y1 + 1, 16):
        for tx in range(x0, x1 + 1, 16):
            if any(tx <= a < tx + 16 and ty <= b < ty + 16 for a, b in whole):
                out.append((tx, 8 * w - 16 - tx, ty, _pattern(shown, tx, ty)))
    return out


def item_picture(m, n):
    """{(x, y): palette index} of item n: 8 lines of 2 bytes, its two cells' colours."""
    a, d = G_ITEM + 18 * n, {}                  # not-address: 18 bytes an item
    for j in range(8):
        for i in range(2):
            at = m[a + 16 + i]
            for b in range(8):
                on = m[a + 2 * j + i] & 0x80 >> b
                d[8 * i + b, j] = INK_AT.get(at & 71, 9) if on else 1 if at & 64 else 2       # not-address: ink, bright
    return d


def door_pictures(m):
    """The six 8 x 8 pieces of the door frame: the top's four cells, the left post, the right post ({(x, y): 1 ink, 2 paper})."""
    rows = []
    for k in range(4):                          # 0xA896: E D D E' / D E E D back, as the stores go
        e, d, e1, d1, e2, d2 = m[G_DOOR + 6 * k:G_DOOR + 6 * k + 6]
        rows += [None, None]
        rows[2 * k] = [e, d, d, e1]
        rows[2 * k + 1] = [d2, e2, e2, d1]
    lp, rp = m[G_POST + 1], m[G_POST + 2]
    cells = [[r[c] for r in rows] for c in range(4)] + [[lp, lp] * 4, [rp, rp] * 4]
    out = [{(b, j): 1 if v & 0x80 >> b else 2 for j, v in enumerate(col) for b in range(8)} for col in cells]
    for k, q in door_corners(m):
        del out[k][q]
    return out


def door_corners(m):
    """[(piece, (x, y))]: the black pixels at the frame's outer corners, which touch its white only corner to corner: left out of the
    copy (the screen shows them black as the game drew them), so its black edge follows the outline rule."""
    rows = []
    for k in range(2):
        e, d, e1, d1, e2, d2 = m[G_DOOR + 6 * k:G_DOOR + 6 * k + 6]
        rows += [[e, d, d, e1], [d2, e2, e2, d1]]
    on = lambda x, y: 0 <= x < 32 and 0 <= y < 4 and bool(rows[y][x >> 3] & 0x80 >> (x & 7))            # not-address: the frame's width, lines read
    return [(x >> 3, (x & 7, y)) for y in range(3) for x in range(32) if (y == 0 or x in (0, 31)) and not on(x, y)
            and not any(on(x + i, y + j) for i, j in figoutline.NEAR4)]


def build_tables(m, outline=True, solidf=solid):
    """m: 64K with the game. -> (state page, {bank: picture pages})."""
    page = bytearray(IMG + IMG_SIZE * (ID_SM + 8))
    page[V_DONE] = 1
    pages = [bytearray() for _ in range(PIC_PAGES)] + [bytearray(0x2000)]       # not-address: 8K page size
    srcs = sources(m)
    if len(srcs) >= ID_BAT or len({a >> 8 for a in srcs}) != len(srcs):
        raise ValueError('the picture table is not the known one (%d pictures)' % len(srcs))

    def head(i, kind, t):
        e = IMG + IMG_SIZE * i
        page[e], page[e + 4] = len(t), kind << 4
        for k, (dx, mx, dy, _p) in enumerate(t):
            page[e + 16 + 2 * k:e + 18 + 2 * k] = bytes([dx + 16, dy & 255])
            page[e + 40 + 2 * k:e + 42 + 2 * k] = bytes([mx + 16, dy & 255])
        return e
    for i, (a, (kind, w, h)) in enumerate(sorted(srcs.items()), 1):
        t = tiles(*decode(m, a, w, h), w, outline, solidf)
        if len(t) > N_FIG:
            raise ValueError('picture %04X: %d pieces' % (a, len(t)))
        e = head(i, kind, t)
        p = (i - 1) // 5
        page[e + 1] = 2 * PIC_BANK + p
        page[e + 2:e + 4] = len(pages[p]).to_bytes(2, 'little')
        pages[p] += b''.join(x[3] for x in t)
        page[T_ID + (a >> 8)], page[T_LO + (a >> 8)] = i, a & 255
    stat = pages[PIC_PAGES]

    def put(n, pat):
        stat[(n - P_STAT) * 128:(n - P_STAT + 1) * 128] = pat
    n = P_BAT
    for k in range(4):
        t = tiles(*decode(m, G_BAT + 32 * k, 2, 8), 2, outline, solidf)         # not-address: 32 bytes a picture
        if len(t) != 1:
            raise ValueError('batarang %d: %d pieces' % (k, len(t)))
        page[head(ID_BAT + k, 4, t) + 5] = n
        put(n, t[0][3])
        n += 1
    for k in range(8):
        a = G_SMALL + 72 * k                    # not-address: 72 bytes a picture
        t = tiles(*decode(m, a, 3, 12), 3, outline, solidf)
        if len(t) > 2:
            raise ValueError('ground figure %d: %d pieces' % (k, len(t)))
        page[head(ID_SM + k, 3, t) + 5] = P_SM + 2 * k
        page[T_SM + (a & 255)] = ID_SM + k
        for j, x in enumerate(t):
            put(P_SM + 2 * k + j, x[3])
    for k in range(N_ITEM):
        put(P_ITEM + k, _pattern(item_picture(m, k), 0, 0))
    for k, d in enumerate(door_pictures(m)):
        put(P_DOOR + k, _pattern(d, 0, 0))
    for s in range(3):
        at = SLOTS + 8 * s
        page[at + 1] = 1                        # the first picture goes to half 0
        page[at + 2:at + 4] = (LIST + 5 * N_FIG * s).to_bytes(2, 'little')
        page[at + 4], page[at + 5] = 2 * N_FIG * s, 2 * N_FIG * s + N_FIG
        page[at + 6] = OFF_FIG + (OFF_SHOW if s == 0 else 0)
    for k in range(16):
        at = k & 7 | (64 if k & 8 else 0)
        page[T_DOOR + k] = (ROW_DOOR + (DOOR_ROWS.index(at) if at in DOOR_ROWS else 0)) << 4
    whole = b''.join(bytes(p) + bytes(0x2000 - len(p)) for p in pages)          # not-address: 8K page size
    return bytes(page), {PIC_BANK + k: whole[k * BANK_N:(k + 1) * BANK_N] for k in range(4)}


OFF_FIG, OFF_SHOW = 25, 55              # not-address: units of 26 T: a figure hook's own time; e_show's, taken off the first figure's


class Patch:
    name = 'Batman: The Caped Crusader: figures, batarang, ground figures -> hardware sprites, each drawing\'s time kept (alt ROM hooks)'

    def __init__(self, hooks=True, rom_code=None, outline=True, original=False, cmap=None, leave=(), break_page=None, solidf=solid, early=False):
        self.hooks, self.outline, self.original, self.leave = hooks, outline, original, leave
        self.break_page, self.solidf, self.early = break_page, solidf, early            # negative controls only
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        if early:                               # the first build: off when the panel is finished, 2.5 frames before it is copied over
            self.syms['e_early'] = ROM_ORG + len(self.rom_code)
            self.rom_code += (b'\xF3\xCD' + self.syms['sprites_off'].to_bytes(2, 'little') + b'\x21' + S('buffer.base').to_bytes(2, 'little')
                              + b'\xC3' + (S('local.panel.old') + 4).to_bytes(2, 'little'))
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.pal = FIGPAL
        if hooks:
            self.pal = figpal(load_colours() if cmap is None else cmap)
            o = self.syms['figpal'] - self.syms['setup']
            if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
                raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
            self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
            if ROM_ORG + len(self.rom_code) > TAIL_ROM:
                raise ValueError('ROM hooks too long')
        self.hook_page_data = b''               # apply() makes it from the snapshot's own graphics
        self.uses_printer_buffer = True         # the game's scenery colours lie at 0x5B00-0x5C7E: no start-up tail in RAM ...
        self.keep_printer_buffer = True         # ... and the loader's own bytes there are put back
        self.tail_in_rom = TAIL_ROM
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        self.rom = open(ROM128[1], 'rb').read()
        self.altrom_low = (ALT_PAGE + 1, self.rom[:8192])
        self.slot1 = (ALT_PAGE, REGS_ROM)
        page = bytearray(self.rom[0x2000:0x4000])       # not-address: size, mask or offset
        if any(page[TAIL_ROM - 0x2000:REGS_ROM - 0x2000 + 20]):     # not-address: size, mask or offset
            raise ValueError('the start-up tail\'s place in the 128K ROM 1 is not free')
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites, self.extra_banks = [], {}

    def hook_sites(self, ram):
        s = self.syms
        want = [(WIDE, 'e_fig'), (NARROW, 'e_nar'), (SOURCE, 'e_src'), (BAT, 'e_bat'), (SMALL, 'e_small'), (COMMIT, 'e_show'),
                (OLD, 'e_old'), (ROUND, 'e_round'), (NEXT, 'e_next'), (FILL, 'e_fill'), (MESSAGE, 'e_msg'), (BOXED, 'e_box')]
        if self.early:
            want.append((S('local.panel.old'), 'e_early'))
        out = [(a, bytes(ram[a - BANK_N:a - BANK_N + 3]), b'\xC3' + s[n].to_bytes(2, 'little')) for a, n in want if n not in self.leave]
        return out

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Batman: The Caped Crusader must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Batman: The Caped Crusader (part 2) dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            data, banks = build_tables(bytes(BANK_N) + bytes(ram), self.outline, self.solidf)
            if self.break_page:
                data = self.break_page(bytearray(data))
            self.hook_page_data = bytes(data)
            self.extra_banks.update(banks)
            self.sites = [] if self.original else self.hook_sites(ram)      # the original's look: the game's own drawing
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
        snap.banks[5] = bytes(ram[:BANK_N])
        snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
        snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]

    def patterns(self):
        """The 128 pattern halves after start-up."""
        b = self.extra_banks[PIC_BANK + PIC_PAGES // 2]
        o = 0x2000 * (PIC_PAGES & 1)            # not-address: 8K page size
        return bytearray(P_STAT * 128) + bytearray(b[o:o + (128 - P_STAT) * 128])


class PlainPatch(Patch):
    name = 'Batman: The Caped Crusader plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one pass -----------------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from pass to pass: sprite attributes, pattern RAM, NextReg 7, the clip window, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = patch.patterns()
        self.nr, self.clip = {7: 0}, [0, 255, 0, 191]
        self.state = bytearray(8192)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state, q.clip = bytearray(self.pattern), dict(self.nr), bytearray(self.state), list(self.clip)
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus the pages: NextReg 0x50 = STATE or a picture page at 0x0000-0x1FFF, 0xFF = the alt ROM; 0x53 = a picture page
    at slot 3 (the cutting), 11 = the game's own."""

    def __init__(self, sim, ns, alt, patch, **kw):
        self.ns, self.alt, self.patch, self.at, self.over, self.bad, self.palw, self.scr = ns, alt, patch, 0xFF, 11, 0, 0, None
        hooklib.NextModel.__init__(self, sim, **kw)
        self.attrs, self.pattern, self.nr = ns.attrs, ns.pattern, ns.nr

    def pages(self, v):
        k = v - 2 * PIC_BANK
        b = self.patch.extra_banks[PIC_BANK + k // 2] if 0 <= k < 8 else None
        return b[(k & 1) * 0x2000:(k & 1) * 0x2000 + 0x2000] if b else None         # not-address: 8K page size

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg in (0x40, 0x41, 0x43, 0x44):
            self.palw += 1                      # the colours are set once at start-up (setup), never while playing
        if reg == 0x50 and v != self.at:
            if self.at == STATE:
                self.ns.state[:] = m[0:0x2000]
            new = self.ns.state if v == STATE else self.alt[:0x2000] if v == 0xFF else self.pages(v)
            if new is None:
                self.bad += 1
            else:
                m[0:0x2000], self.at = new, v
        elif reg == 0x53:
            if self.scr is None:
                self.scr = bytes(m[0x6000:0x8000])                              # not-address: MMU slot 3
            new = self.scr if v == 11 else self.pages(v)
            if new is None:
                self.bad += 1
            else:
                m[0x6000:0x8000], self.over = new, v                            # not-address: MMU slot 3
                if v == 11:
                    self.scr = None
        elif reg == 0x1C and v & 2:
            self.ci = 0
        elif reg == 0x19:
            self.ns.clip[self.ci & 3] = v
            self.ci += 1
        hooklib.NextModel.nextreg(self, reg, v)
    ci, keys = 0, None

    def read_port(self, regs, port):
        if self.keys and not port & 1:
            return self.keys.read_port(regs, port)
        if self.keys and port & 255 == 0x1F:                # not-address: Kempston, at rest
            return 0
        return hooklib.NextModel.read_port(self, regs, port)


def step(r, m, ops):
    """One instruction; HALT waits here (the simulator ends it by a 48K frame of its own clock)."""
    if m[r[24]] == 0x76:                                    # not-address: HALT
        r[25] += 4
    else:
        ops[m[r[24]]]()


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=400000):              # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class _Ports:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def reference(mem, R, skip=True):
    """The original's pass from R (at CALLS) to AFTER. skip: every figure, batarang and ground figure is left out at its hook's
    place. -> (simulator, [(drawer, slot, address, x, line, bytes a line, lines, mirrored)] in draw order)."""
    from .simpool import machine
    sim = machine(_rw(), mem, list(R), 'o' if skip else 'r', copy=True)
    r, m, ops = sim.registers, sim.memory, sim.opcodes
    sim.set_tracer(_Ports())
    sp0, figs, n = R[12], [], 0
    small = 0
    while r[24] != AFTER or r[12] != sp0:
        pc = r[24]
        if skip and pc in (WIDE, NARROW, BAT, SMALL):
            sp = r[12]
            ret = m[sp] | m[sp + 1] << 8
            de, hl, bc = r[4] << 8 | r[5], r[6] << 8 | r[7], r[2] << 8 | r[3]
            back = bool(r[15] & 0x80)
            m[SP_SAVE:SP_SAVE + 2] = sp.to_bytes(2, 'little')
            if pc == WIDE:
                figs.append((pc, RETS.index(ret), bc, r[5] & 0xF8, m[PANEL + 1] + r[4] & 255, 4, 2 * (r[16] & 63), back))
            elif pc == NARROW:
                h, y = 2 * (r[16] & 63), m[PANEL + 1] + r[4] & 255
                figs.append((pc, RETS.index(ret), bc, m[PANEL] + r[5] & 0xF8, y, 3, h, back))
            else:
                x, y = (de & 31) * 8, (de >> 8 & 0x18) << 3 | (de & 0xE0) >> 2 | (de >> 8 & 7)
                figs.append((pc, small if pc == SMALL else 0, hl, x, y, *((2, 8) if pc == BAT else (3, 12)), False))
                small += pc == SMALL
            r[24], r[12] = ret, sp + 2
            continue
        ops[m[pc]]()
        n += 1
        if n > 400000:                                      # not-address: instruction budget
            return None, figs
    return sim, figs


def plotted(mem, f, slot='x'):
    """The pixels the game's own drawer stores for figure f of reference(), on an empty and on a full screen, from the
    state before it (its cutting included). -> ({ink}, {mask only})."""
    from .simpool import machine
    out = []
    for fill in (0, 255):
        m = bytearray(mem)
        m[hwaddr.SCREEN:hwaddr.ATTR] = bytes([fill]) * (hwaddr.ATTR - hwaddr.SCREEN)
        sim = machine(_rw(), m, None, slot, copy=True)
        r, mm = sim.registers, sim.memory
        sp = 0xFFE0                             # not-address: the game's own stack
        r[12], r[24], r[26] = sp, PLOTTER, 0
        r[0], r[7] = 0, (RECORDS & 0xFF) + 5 * f[1]
        mm[sp:sp + 2] = AFTER.to_bytes(2, 'little')
        if not _run(sim, lambda q: q[24] == AFTER, 60000):  # not-address: instruction budget
            return None
        out.append(bytes(mm[hwaddr.SCREEN:hwaddr.ATTR]))
    ink, msk = set(), set()
    for i, (v0, v1) in enumerate(zip(*out)):
        if v0 or v1 != 255:
            h, l = i >> 8, i & 255
            line, c = (h & 7) | (l >> 2 & 0x38) | ((h & 0x18) << 3), (l & 31) * 8
            for k in range(8):
                if v0 & 0x80 >> k:
                    ink.add((c + k, line))
                elif not v1 & 0x80 >> k:
                    msk.add((c + k, line))
    return ink, msk


class Shapes:
    """The solid picture of each graphic, decoded from the bytes the game would draw, kept by those bytes."""

    def __init__(self, outline=True):
        self.outline, self.d = outline, {}

    def get(self, mem, a, w, h, back):
        k = zlib.crc32(mem[a:a + 2 * w * h]), w, h, back
        if k not in self.d:
            self.d[k] = solid(*decode(mem, a, w, h, back), self.outline)
        return self.d[k]


def dark(m):
    """The rooms the game shows in one colour (0xA9EF): no torch, no shades."""
    return bool(m[FLAG] & 0x80) and not m[SHADES if m[ROOM] == 3 else LIGHT] & 0x80


def expected(patch, mem, figs, shapes):
    """What the sprites of a pass must show inside the panel: {(x, line): RRRGGGBB}. mem: the original's memory at the pass's end."""
    px, py, pw, ph = mem[PANEL:PANEL + 4]
    out, pal = {}, patch.pal
    inside = lambda x, y: px <= x < px + pw and py <= y < py + ph and y < 192

    def lay(d, x, y, row):
        for (a, b), v in d.items():
            if inside(x + a, y + b):
                out[x + a, y + b] = pal[16 * row + v]
    hidden = dark(mem)
    order = {WIDE: 0, NARROW: 0, BAT: 2, SMALL: 3}
    door = bool(mem[FLAG] & 0x20)
    for stage in range(4):
        for pc, slot, a, x, y, w, h, back in figs:
            if hidden or order[pc] != stage:
                continue
            if pc == NARROW:                    # whole: the cut at the panel's top and foot is the clip window's
                o = RECORDS + 5 * slot
                a, y, h = _word(mem, o), (mem[PANEL + 1] + mem[o + 3] + 48 & 255) - 48, 48              # not-address: a figure's lines
            d = shapes.get(mem, a, w, h, back)
            if pc in (WIDE, NARROW):
                # the kind by the object's own picture number, not by the build's table
                p = mem[OBJECTS + 6 * slot + 2]
                row = next(i for i, k in enumerate(KINDS) if p in k[2])
            else:
                row = 4 if pc == BAT else 3
            lay(d, x, y, row)
        if stage == 1 and door and not hidden:
            x0, y0 = mem[PANEL] + mem[DOOR_X], mem[PANEL + 1] + mem[FLOOR] - 48                         # not-address: a figure's lines
            off = {(8 * k + a, b) for k, (a, b) in door_corners(mem)}
            for dy in range(48):
                for dx in range(32):
                    if (dx, dy) not in off and (dy < 8 or dx < 8 or dx >= 24) and inside(x0 + dx, y0 + dy):
                        out[x0 + dx, y0 + dy] = ('screen',)
    if not mem[FLAG] & 0x80 or mem[LIGHT]:
        for k in range(4):
            n, x, y = mem[ITEM_TABLE + 3 * k:ITEM_TABLE + 3 * k + 3]
            if n & 0x80:
                continue
            x0, y0 = mem[PANEL] + x & 0xF8, mem[PANEL + 1] + y
            for dy in range(8):
                for dx in range(16):
                    if inside(x0 + dx, y0 + dy):
                        out[x0 + dx, y0 + dy] = ('screen',)
    return out


def screen_colour(mem, x, y):
    """RRRGGGBB the screen shows at (x, y): the original's own cells, for the scenery's copies in front."""
    b = mem[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3]
    at = mem[hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)]
    if b & 0x80 >> (x & 7):
        return CELL_INK.get(at & 71, 0)         # not-address: ink and bright
    return {0: 0, 2: 0xE0 if at & 64 else 0xA0}.get(at >> 3 & 7, -1)


def sprite_pixels(ns, pal=FIGPAL):
    """{(x, line): RRRGGGBB} the visible 4-bit sprites show inside the clip window, higher sprite numbers on top."""
    out = {}
    cx0, cx1, cy0, cy1 = ns.clip
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        four = a[3] & 0x40 and a[4] & 0x80
        base, row = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128, 16 * (a[2] >> 4)
        for j in range(16):
            y = (Y + j) % 512 - 32
            if not cy0 <= y <= min(cy1, 191):
                continue
            for i in range(16):
                x = (X + (15 - i if a[2] & 8 else i)) % 512 - 32
                if not cx0 <= x <= cx1:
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


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def _sites(patch):
    return {a + i for a, old, new in patch.sites for i in range(len(new))}


def _patched(patch, mem, R, ns, alt, stop, speed=0):
    """The patched game from the same state to stop(registers). -> (simulator, model, real T, problem or None)."""
    from .simpool import machine
    sp = machine(_rw(), patched_mem(patch, mem, alt), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, patch, speed=speed, t_line=228, lines=311)
    t0 = nm.now()
    try:
        if not _run(sp, stop):
            return sp, nm, 0, 'patched did not reach the end'
    except Exception as e:                      # a model failure is a failure of the case
        return sp, nm, 0, 'patched code raised %s' % str(e)[:80]
    return sp, nm, nm.now() - t0, None


def _common(patch, f, nm, ns, speed, oa, pa, sp0, own=False):
    """Checks every hook shares: page and speed given back, no colour written, the game's memory and screen equal."""
    if nm.at != 0xFF or nm.over != 11 or nm.bad:
        f.append(('a page left mapped or a stray MMU write', nm.at, nm.over, nm.bad))
    if nm.palw:
        f.append('a sprite colour changed in play')
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.c['upload into a shown pattern!'] and not own:     # own: a sprite only loses pixels (the fade)
        f.append('a pattern sent into one on show')
    sites = _sites(patch)
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
    if md:
        f.append(('memory or screen differs', len(md), ['%04X' % a for a in md[:4]]))
    return md


def pass_event(patch, mem, R, ns, alt, shapes, c, speed=0, plot=False):
    """One pass from CALLS: the original without its figures (reference), the original whole (its time and what it paints), the
    patched game, all from one state. -> (failures, measures)."""
    f, info = [], {}
    so, figs = reference(mem, R, not patch.original)
    sr, _ = reference(mem, R, False)
    if so is None or sr is None:
        return ['original did not reach the pass\'s end'], info
    oa, ro, sp0 = bytes(so.memory), list(so.registers), R[12]
    ids = [ns.state[SLOTS + 8 * s] for s in range(3)]
    sp, nm, t_new, why = _patched(patch, mem, R, ns, alt, lambda r: r[24] == AFTER and r[12] == sp0, speed)
    if why:
        return [why], info
    rp, pa = list(sp.registers), bytes(sp.memory)
    t_old = (sr.registers[25] - R[25]) / (1.0, 2.0, 4.0, nm.fast)[speed]
    want = expected(patch, oa, figs, shapes) if not patch.original else {}
    for q, v in want.items():
        if v == ('screen',):
            want[q] = screen_colour(oa, *q)
    got = sprite_pixels(ns, patch.pal)
    new = [s for s in range(3) if ns.state[SLOTS + 8 * s] != ids[s]]
    info.update(figs=len(figs), t_old=t_old, t_new=t_new, sprites=shown(ns), pixels=len(set(want) | set(got)), want=want, new=len(new),
                pics={(a, back) for pc, s, a, x, y, w, h, back in figs if pc in (WIDE, NARROW)},
                kinds=collections.Counter(pc for pc, *_x in figs), hidden=dark(oa))
    diff = [k for k in CMP + [24] if ro[k] != rp[k] and k not in DEAD]
    if (ro[15] ^ rp[15]) & 0x80:
        diff.append(15)
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    md = _common(patch, f, nm, ns, speed, oa, pa, sp0)
    A0, A1 = hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE
    info['cells'] = sum(1 for a in md if A0 <= a < A1)
    whole = bytes(sr.memory[A0:A1])
    info['orig_cells'] = sum(1 for i in range(A1 - A0) if whole[i] != oa[A0 + i])
    bad = [q for q in set(want) | set(got) if want.get(q) != got.get(q)]
    cbad = sum(1 for q in bad if q in want and q in got)
    if cbad:
        f.append(('a sprite\'s colour is not the figure\'s fixed colour (or the cell\'s, for the door frame and the items)', cbad, len(bad), min(bad)))
    if len(bad) > cbad:
        f.append(('sprite pixels differ from the figures (shape, outline or place)', len(bad) - cbad, len(want), min(bad)))
    d = t_new - t_old
    cut = any(pc == NARROW and h < 48 for pc, s, a, x, y, w, h, back in figs)                           # not-address: a figure's lines
    if speed == 0 and not patch.original and not T_LOW <= d <= (T_NEW if cut and new else T_HIGH):
        f.append((TIME_FAIL, int(d), len(figs), len(new)))
    if plot:                                    # the game's own drawer against the picture decoded for the model
        px, py, pw, ph = oa[PANEL:PANEL + 4]
        for g in figs:
            if g[0] not in (WIDE, NARROW):
                continue
            r = plotted(mem, g)
            ink, msk = decode(mem, g[2], g[5], g[6], g[7])
            on = lambda ps: {(g[3] + a, g[4] + b) for a, b in ps if px <= g[3] + a < px + pw}
            keep = lambda ps: {q for q in ps if px <= q[0] < px + pw}          # the climbing drawer does not cut at the sides
            if r is None or keep(r[0]) != on(ink) or keep(r[1]) != on(msk):
                f.append(('the drawer stores other pixels than its picture', g[0], g[2]))
            info['plots'] = info.get('plots', 0) + 1
    return f, info


FRAME_T = 70908                         # not-address: a 128K frame
WHOLE_EVERY = 16


def turn(m):
    """The game's random number (0x7971) turned once in memory m."""
    c = (m[RANDOM] >> 3 ^ m[RANDOM + 1]) & 1
    for a in (RANDOM + 2, RANDOM + 1, RANDOM):
        v = m[a] << 1 | c
        m[a], c = v & 255, v >> 8


def whole_event(patch, mem, R, ns, alt):
    """From this pass's CALLS to the next one, the original and the patched game each with its own clock and the frame interrupts,
    from one state (the general divergence check does not run 128K games): registers, R's flag bit and all memory equal.
    -> (failures, reached?)"""
    from .simpool import machine
    ends, turns, hits = [], [], []
    for side in 'op':
        sim = machine(_rw(), patched_mem(patch, mem, alt) if side == 'p' else mem, list(R), side, copy=True)
        r, m, ops = sim.registers, sim.memory, sim.opcodes
        nm = _Nm(sim, ns, alt, patch, speed=0, t_line=228, lines=311)       # the original writes no NextReg: a plain clock and ports
        at, n = nm.now() + FRAME_T - R[25] % FRAME_T, 0
        turns.append(0)
        hits.append([])
        while True:
            if nm.now() >= at:
                at += FRAME_T
                if r[26]:
                    if m[r[24]] == 0x76:                    # not-address: HALT
                        r[24] = r[24] + 1 & 0xFFFF
                    sim.accept_interrupt(r, m, 0)
            turns[-1] += r[24] == TURN
            if r[24] == HIT:
                hits[-1].append(turns[-1])
            step(r, m, ops)
            n += 1
            if r[24] == CALLS:
                break
            if n > 300000 or r[24] in (OLD, ROUND, MESSAGE, FILL):            # not-address: instruction budget; the panel ends
                return [], 0
        ends.append((list(r), bytearray(m)))
    (ro, oa), (rp, pa) = ends
    # R's low bits follow the time waited for the interrupt, and AF' is a scratch register each user loads first (0xA6CB, 0xA84A ...)
    diff = [k for k in CMP + [24] if ro[k] != rp[k] and k not in (16, 17)] + [15] * bool((ro[15] ^ rp[15]) & 0x80)
    f = [('registers differ at the next pass', diff, [ro[k] for k in diff], [rp[k] for k in diff])] if diff else []
    sites = _sites(patch)
    # the hiss sound turns the random number in every round of its wait for the interrupt: a round more or less is time alone, and the
    # number turned as often must be the same one
    less = oa if turns[0] < turns[1] else pa
    for _ in range(abs(turns[0] - turns[1])):
        turn(less)
    # the picture of the pass is on the screen: the figures the original draws there are the build's sprites
    # a number turned once more, or once less so far, also picks another of the four bars a hit is taken from (0xAE43): the same sum
    bars = range(ENERGY, ENERGY + 4)
    luck = hits[0] != hits[1] and len(hits[0]) == len(hits[1]) and sum(oa[a] for a in bars) == sum(pa[a] for a in bars)
    md = [a for a in _diffs(oa, pa, hwaddr.ATTR) if not (luck and a in bars) and not 0 < (R[12] - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
    if md:
        f.append(('memory differs at the next pass', len(md), ['%04X' % a for a in md[:6]]))
    return f, 1 + (turns[0] != turns[1])


def source_event(patch, mem, R, ns, alt, speed=0):
    """0xA5E3 .. the jump on the direction: the same registers and memory, the graphic noted. -> failures"""
    f = []
    end = SOURCE + 3                            # not-address: past POP DE / LD A,R
    from .simpool import machine
    so = machine(_rw(), mem, list(R), 'o', copy=True)
    _run(so, lambda r: r[24] == end)
    sp, nm, _t, why = _patched(patch, mem, R, ns, alt, lambda r: r[24] == end, speed)
    if why:
        return [why]
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP + [24] if ro[k] != rp[k] and k not in (0, 1)]          # A = R, dead; the sign is what is read
    if diff or (ro[1] ^ rp[1]) & 0x80 or (ro[15] ^ rp[15]) & 0x80:
        f.append(('registers differ', diff))
    _common(patch, f, nm, ns, speed, bytes(so.memory), bytes(sp.memory), R[12] + 2)
    k = R[9]
    if ns.state[k] | ns.state[k + 1] << 8 != (R[6] << 8 | R[7]):
        f.append('the graphic is not the one noted')
    return f


def _twin(patch, mem, R, ns, alt, stop, speed):
    """The original and the patched game from one state to stop(registers). -> (original, patched, model, problem or None)"""
    from .simpool import machine
    so = machine(_rw(), mem, list(R), 'o', copy=True)
    so.set_tracer(_Ports())
    _run(so, stop)
    sp, nm, _t, why = _patched(patch, mem, R, ns, alt, stop, speed)
    return so, sp, nm, why


def _same(so, sp, f, dead=()):
    diff = [k for k in CMP + [24] if so.registers[k] != sp.registers[k] and k not in dead]
    if diff or (so.registers[15] ^ sp.registers[15]) & 0x80:
        f.append(('registers differ', diff))


def cells_off(px, covered):
    """Sprite pixels less those in covered cells."""
    return {q: v for q, v in px.items() if not covered(q[0] >> 3, q[1] >> 3)}


in_box = lambda x, y: 6 <= x < 26 and 8 <= y < 17          # not-address: the message box's cells


def hide_event(patch, mem, R, ns, alt, pc, speed=0):
    """The finished panel's copy, or all cells filled with one colour: every sprite off at its end. -> failures"""
    f = []
    sp0 = R[12]
    end = pc + HIDES[pc] if HIDES[pc] else mem[sp0] | mem[sp0 + 1] << 8
    so, sp, nm, why = _twin(patch, mem, R, ns, alt, lambda r: r[24] == end, speed)
    if why:
        return [why]
    _same(so, sp, f, (0, 1, 2, 3, 4, 5, 6, 7))              # not-address: register numbers; every caller loads what it uses
    _common(patch, f, nm, ns, speed, bytes(so.memory), bytes(sp.memory), sp0)
    if shown(ns):
        f.append('sprites left on')
    return f


def fade_event(patch, mem, R, ns, alt, speed=0):
    """One round of the fade (0xAFE9 to the next round's wait or the end): the sprites lose exactly the cells that have the fade's
    colour, the round takes the original's time. -> (failures, pixels lost, T longer)"""
    f = []
    before = sprite_pixels(ns, patch.pal)
    on = shown(ns)
    stop = lambda r: r[24] in (WAIT, NEXT + 3)              # not-address: past POP BC / DJNZ
    so, sp, nm, why = _twin(patch, mem, R, ns, alt, stop, speed)
    if why:
        return [why], 0, 0
    _same(so, sp, f, (0, 1))                                # not-address: A and F, loaded next by both ways out
    oa = bytes(so.memory)
    _common(patch, f, nm, ns, speed, oa, bytes(sp.memory), R[12] + 2, own=True)
    at = lambda x, y: hwaddr.ATTR + 32 * y + x
    boxed = bool(ns.state[V_BOXED])
    want = cells_off(before, lambda x, y: oa[at(x, y)] == oa[FADE_TO] or boxed and in_box(x, y))
    got = sprite_pixels(ns, patch.pal)
    if got != want:
        f.append(('the fade cuts the sprites elsewhere', sum(1 for q in set(want) | set(got) if want.get(q) != got.get(q)), on))
    d = nm.now() - (so.registers[25] - R[25]) / (1.0, 2.0, 4.0, nm.fast)[speed]
    if speed == 0 and not -3000 <= d <= 30000:               # not-address: T; the next round waits for the interrupt (many sprites take longer)
        f.append(('the round\'s time is not the original\'s', int(d), on))
    return f, len(before) - len(want), d


def message_event(patch, mem, R, ns, alt, speed=0):
    """The message box from its frame to its filling: until then the sprites show what they showed, then the same less the box.
    -> (failures, sprite pixels left, pixels under the box)"""
    f = []
    before = sprite_pixels(ns, patch.pal)
    so, sp, nm, why = _twin(patch, mem, R, ns, alt, lambda r: r[24] == MESSAGE + 9, speed)          # not-address: past the call that draws the frame
    if why:
        return [why], 0, 0
    _same(so, sp, f)
    _common(patch, f, nm, ns, speed, bytes(so.memory), bytes(sp.memory), R[12])
    if sprite_pixels(ns, patch.pal) != before:
        f.append('sprites cut before the box is there')
    so, sp, nm, why = _twin(patch, mem, R, ns, alt, lambda r: r[24] == BOXED + 3 and r[12] == R[12], speed)       # not-address: past the filling
    if why:
        return f + [why], 0, 0
    _same(so, sp, f)
    _common(patch, f, nm, ns, speed, bytes(so.memory), bytes(sp.memory), R[12])
    want = cells_off(before, in_box)
    got = sprite_pixels(ns, patch.pal)
    if got != want:
        f.append(('sprites over the message box, or cut elsewhere', sum(1 for q in set(want) | set(got) if want.get(q) != got.get(q))))
    return f, len(want), len(before) - len(want)


# ---- frame by frame: do the figures go when the original's go? -----------------------------------------------------------

LEAVE_FRAMES = 60                       # not-address: frames watched after the last pass of a panel
KEY_DOWN = lambda f: f % 24 in range(12, 18)     # not-address: a key is down in these frames (the message box waits for one)
ROWS_LATE = 16                          # not-address: screen rows a frame's picture may differ in: a sweep the beam meets half way


class _Keys(_Ports):
    down = False

    def read_port(self, regs, port):
        return 0xE0 if self.down and not port & 1 else 0xFF                     # not-address: port 0xFE, every key


def _row_top(ns, y):
    """The figure pixels of screen line y (x), the door frame's and the items' copies (which hide a figure) left out."""
    if not ns.clip[2] <= y <= ns.clip[3]:
        return set()
    out = {}
    for i, a in enumerate(ns.attrs[:N_LIST]):
        if not a[3] & 0x80:
            continue
        j = y + 32 - a[1]
        if not 0 <= j < 16:
            continue
        b0 = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128 + 8 * j
        X = (a[0] | (a[2] & 1) << 8) - 32
        for k in range(16):
            b = ns.pattern[b0 + (k >> 1)]
            if (b & 15 if k & 1 else b >> 4):
                x = X + (15 - k if a[2] & 8 else k)
                if ns.clip[0] <= x <= ns.clip[1]:
                    out[x] = i
    return {x for x, i in out.items() if i < L_DOOR or L_BAT <= i < L_IT}


class _Reel(list):
    """The frames of a film; .objects: the game's three objects at the end of each."""
    def __init__(self, *a):
        list.__init__(self, *a)
        self.objects = []


def _film(patch, mem, R, ns, alt, build, frames):
    """The game from a pass's CALLS with its clock, its interrupts and the beam: for every frame and screen line the line's 32
    bytes, its 32 cells and the figure pixels of the sprites, each as the beam finds them."""
    from .simpool import machine
    sim = machine(_rw(), patched_mem(patch, mem, alt) if build else mem, list(R), 'p' if build else 'o', copy=True)
    r, m, ops = sim.registers, sim.memory, sim.opcodes
    nm = _Nm(sim, ns, alt, patch, speed=0, t_line=228, lines=311)
    keys = _Keys()
    nm.keys = keys
    at0 = nm.now() - R[25] % FRAME_T
    film, f, y, nxt = _Reel([[]]), 0, 0, at0 + 64 * 228            # not-address: lines before the picture, T a line
    ends = at0 + FRAME_T
    while f < frames:
        t = nm.now()
        while y < 192 and t >= nxt:
            a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
            c = hwaddr.ATTR + (y >> 3) * 32
            film[-1].append((bytes(m[a:a + 32]), bytes(m[c:c + 32]), _row_top(ns, y) if build else None))
            y += 1
            nxt += 228                                      # not-address: T a line
        if t >= ends:
            f, y = f + 1, 0
            film.objects.append(bytes(m[OBJECTS:OBJECTS + 18]))            # not-address: three objects of 6 bytes
            film.append([])
            nxt, ends = ends + 64 * 228, ends + FRAME_T     # not-address: as above
            keys.down = f >= 12 and KEY_DOWN(f)              # not-address: frames
            if r[26]:
                if m[r[24]] == 0x76:                        # not-address: HALT
                    r[24] = r[24] + 1 & 0xFFFF
                sim.accept_interrupt(r, m, 0)
        step(r, m, ops)
    return film


def leave_event(patch, mem, R, ns, alt, frames=LEAVE_FRAMES, say=None, box=False):
    """The last pass of a panel and what follows (the panel's end, a message box and its key, the fade to the status screen), the original
    and the build side by side, each frame as the beam draws it: in every frame the rows in which a figure is seen are the same (a
    cell in one colour shows none). box: a message box opens: the cells of its frame, which the build draws at another moment of the same
    frame, are left out for the original (its sprites are not). -> (failures, frames with a figure, worst rows)"""
    o = _film(patch, mem, R, Ns(patch), alt, False, frames)
    b = _film(patch, mem, R, ns, alt, True, frames)
    ros, rbs = [], []
    for k, (fo, fb) in enumerate(zip(o, b)):
        ro, rb = set(), set()
        for y, (lo, lb) in enumerate(zip(fo, fb)):
            solid_ = [at >> 3 & 7 == at & 7 for at in lo[1]]
            edge = (lambda x: 6 <= x < 26 and 8 <= y >> 3 < 17 and (x in (6, 25) or y >> 3 in (8, 16))) if box else lambda x: False   # not-address: cells
            cells = [i for i, (p, q) in enumerate(zip(lo[0], lb[0])) if p != q and not solid_[i] and not edge(i)]
            if len(cells) > 14:                 # no figure: the panel's copy, a few T apart where the beam is
                continue
            if cells:
                ro.add(y)
            seen_ = [x for x in lb[2] if 0 <= x < 256]
            if sum(not lb[1][x >> 3] >> 3 & 7 == lb[1][x >> 3] & 7 for x in seen_) >= 3:                 # less is an outline's edge at the panel's side
                rb.add(y)
            elif seen_ and any(solid_[x >> 3] for x in seen_):
                rb.add(-1 - y)                  # a figure over a cell of one colour: never in the original
        ros.append(ro)
        rbs.append(rb)
        if say:
            say(k, len(ro), len([q for q in rb if q >= 0]), len([q for q in rb if q < 0]))
    # once the random number (turned in the hiss sound) has led the two games apart, their figures are no longer the same ones
    apart = [x != y for x, y in zip(o.objects, b.objects)]
    frames = next((k for k in range(len(apart) - 1) if apart[k] and apart[k + 1]), frames)
    # until the panel's figures are gone the frames must be the same ones; after that new ones may come a frame apart (the game shows a
    # figure while it still draws the others, the build when the pass's last drawing is done)
    seen, worst, bad, gone = 0, 0, [], False
    for k, (ro, rb) in enumerate(zip(ros, rbs)):
        seen += bool(ro)
        if not k:                               # the first frame still shows the pass before
            continue
        gone = gone or not ro and not rb
        near = [ros[j] for j in (k - 1, k, k + 1) if 0 < j < len(ros) - 1] if gone else [ro]
        d = min([len(x ^ rb) for x in near] or [0])
        if k >= frames - 1:
            break
        worst = max(worst, d)
        if d > ROWS_LATE:
            bad.append((k, len(ro), len(rb)))
    f = [('figures and sprites are not seen in the same frames', len(bad), bad[:4])] if bad else []
    return f, seen, worst


PLOT_EVERY = 8
LEAVE_EVERY = 4                         # not-address: one panel's end in four is watched frame by frame
PCS = {CALLS, SOURCE, MESSAGE, ROUND} | set(HIDES) | set(INTERIORS)
LEAVES = {OLD, MESSAGE, ROUND}          # where a panel's figures begin to go


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every pass run the original without its figures and the patched game from the same
    state: registers (R's low bits and the dead ones left out, see DEAD), memory, screen and colour cells must be equal, the sprites
    must show the figures decoded from the bytes the game draws, the time must stay the original's; at every other hook the
    same. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt, ns, shapes = alt_of(patch), Ns(patch), Shapes(patch.outline)
    states, hits = [], collections.Counter()
    st = {'frame': 0, 'lo': 10 ** 9, 'hi': -10 ** 9, 'sum': 0, 'pics': set(), 'last': None}
    names = {OLD: 'old panel', ROUND: 'fade', FILL: 'fill', SOURCE: 'source', MESSAGE: 'message', CALLS: 'pass'}
    live = not patch.original

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        if pc != CALLS and not live:
            return
        R, mem = list(sim.registers), flat64(sim.memory)
        c[names[pc]] += 1
        if collect and pc not in (CALLS, ROUND) and (pc not in HIDES or shown(ns)) and c['kept ' + names[pc]] < collect and (pc != SOURCE or R[15] & 0x80 or not c['kept source']):
            c['kept ' + names[pc]] += 1
            states.append((names[pc], R, bytes(mem), ns.copy(), pc))
        if pc in LEAVES and st['last'] and live:            # the panel's figures begin to go: watched frame by frame from its last pass
            c['panel ends'] += 1
            if c['panel ends'] % LEAVE_EVERY == 1 % LEAVE_EVERY:
                fw, seen, worst = leave_event(patch, st['last'][1], st['last'][0], st['last'][2], alt, box=pc == MESSAGE)
                c['panel ends watched frame by frame'] += 1
                c['frames with a figure watched'] += seen
                c['rows out of step at most'] = max(c['rows out of step at most'], worst)
                for k in fw:
                    fail('leaving a panel: %s' % k[0], k[1:])
                if collect and c['kept leave'] < 3:
                    c['kept leave'] += 1
                    states.append(('leave', st['last'][0], bytes(st['last'][1]), st['last'][2], pc))
            st['last'] = None
        if pc == SOURCE:
            fl = source_event(patch, mem, R, ns, alt)
        elif pc == MESSAGE:
            fl, left, under = message_event(patch, mem, R, ns, alt)
            c['message pixels left'] += left
            c['message pixels under the box'] += under
        elif pc == ROUND:
            was = ns.copy() if collect and c['kept fade'] < collect else None
            fl, lost, _d = fade_event(patch, mem, R, ns, alt)
            c['pixels the fade took'] += lost
            if was and lost:                                # a round that takes something from the sprites
                c['kept fade'] += 1
                states.append(('fade', R, bytes(mem), was, pc))
        elif pc in HIDES:
            c['sprites switched off'] += shown(ns)
            fl = hide_event(patch, mem, R, ns, alt, pc)
        else:
            before = ns.copy()
            st['last'] = R, mem, before
            fw = []
            if c['pass'] % WHOLE_EVERY == 1:
                fw, reached = whole_event(patch, mem, R, ns.copy(), alt)
                c['passes run on to the next one'] += bool(reached)
                c['... with another number of rounds in the hiss sound'] += reached == 2
            fl, info = pass_event(patch, mem, R, ns, alt, shapes, c, plot=c['pass'] % PLOT_EVERY == 1)
            fl = fl + fw
            if info:
                n = info['figs']
                c['figures'] += n
                c['climbing figures'] += info['kinds'][NARROW]
                c['batarangs'] += info['kinds'][BAT]
                c['ground figures'] += info['kinds'][SMALL]
                c['new pictures'] += info['new']
                c['passes in a dark room'] += info['hidden']
                c['sprite pixels compared'] += info['pixels']
                c['most sprites'] = max(c['most sprites'], info['sprites'])
                c['drawings run by the game itself'] += info.get('plots', 0)
                d = info['t_new'] - info['t_old']
                st['lo'], st['hi'], st['sum'] = min(st['lo'], d), max(st['hi'], d), st['sum'] + d
                st['pics'] |= info['pics']
                c['visible colour cells checked'] += len({(y >> 3) * 32 + (x >> 3) for x, y in info['want']})
                c['visible colour cells holding a figure colour'] += info['cells']
                c['visible colour cells the original paints'] += info['orig_cells']
                if collect:
                    rich = n + 2 * info['kinds'][BAT] + 2 * bool(info['kinds'][SMALL]) + 3 * bool(info['kinds'][NARROW])
                    key = 'kept pass %d' % rich
                    if n and c[key] < collect:
                        c[key] += 1
                        states.append(('pass', R, bytes(mem), before, pc))
        for k in fl:
            fail('%s: %s' % (names[pc], k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    seen = {}
    for a, b in INTERIORS.items():              # only the instructions inside a site, as often as its first one
        seen.setdefault(b, []).append(hits[a])
    for b, v in seen.items():
        top = hits[b] if b in PCS else None
        if top is not None and max(v) > top:
            c['jump into a patched instruction (%X)!' % b] += 1
    c['frames'] = fc
    if c['pass']:
        c['pass T over the original: mean'] = int(st['sum'] / c['pass'])
        c['pass T over the original: least'] = int(st['lo'])
        c['pass T over the original: most'] = int(st['hi'])
    c['different drawings'] = len(st['pics'])
    ex2 = dict(ex)
    if progress:
        progress(fc, c)
    return (c, ex2, states) if collect else (c, ex2)


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def posed(mem, objs, R, patch, ns, alt):
    """A state at CALLS whose three figures are objs = [(x, y, picture number)], their records made by the game's own routine
    (0xA581, original and patched alike: the patched run notes the graphics)."""
    m = bytearray(mem)
    make = S('local.figures.make')
    for k in range(3):
        x, y, p = objs[k] if k < len(objs) else (0, 0, 0)
        m[OBJECTS + 6 * k:OBJECTS + 6 * k + 3] = bytes([x & 255, y & 255, p])
        if k:
            m[OBJECTS + 6 * k - 1] = 0 if k < len(objs) else 0xFF       # bit 7: absent (the call tests for 255)
    m[S('local.figures.count')] = 4                                     # not-address: one more than the figures
    m[S('local.pair.flag')] = 0
    r = list(R)
    r[24], r[12] = make, R[12] - 2
    m[r[12]:r[12] + 2] = AFTER.to_bytes(2, 'little')
    from .simpool import machine
    so = machine(_rw(), m, list(r), 'o', copy=True)
    _run(so, lambda q: q[24] == AFTER)
    sp, nm, _t, why = _patched(patch, m, r, ns, alt, lambda q: q[24] == AFTER)
    if why:
        raise ValueError(why)
    out = bytearray(so.memory)
    return out, [a for a in _diffs(bytes(so.memory), bytes(sp.memory), hwaddr.SCREEN) if a not in _sites(patch)
                 and not 0 < (R[12] - a) & 0xFFFF <= MAX_CLEARANCE]


def picture_cases(patch, state, every=1):
    """Every picture of the game's table in every step of its walk, both ways round, at places over the panel and across its edges,
    at the four speeds, beside a second and a third figure."""
    c = collections.Counter()
    _k, R, mem, _ns, _pc = state
    alt, shapes = alt_of(patch), Shapes(patch.outline)
    pw, ph = mem[PANEL + 2], mem[PANEL + 3]
    n = 0
    for p in range(N_TABLE):
        if p in SKIP:
            continue
        for x in ([0, 40, 44, 52, 56, 60, 64, 68, 72, 240, pw - 24, pw - 10] if p in (0, 1) or p > 31 else [40, 244, pw - 20]):
            n += 1
            if n % every:
                continue
            ys = (ph - 48, -20, ph - 16) if p in CLIMB else (ph - 48,)          # not-address: a figure's lines
            y = ys[n % len(ys)]
            ns = Ns(patch)
            other = (pw // 2, ph - 48, 36 if p < 32 else 0)                     # not-address: another kind's picture
            m, md = posed(mem, [(x, y, p), other, (20, ph - 48, 33)][:1 + n % 3], R, patch, ns, alt)
            for i in range(8):                              # sprites of an earlier pass
                ns.attrs[N_LIST - 1 - i][:] = [100, 100, 0, 0xC0 | P_ITEM >> 1, 0x80]
            c['picture cases'] += 1
            if md:
                c['picture %d: memory differs after the game\'s own set-up!' % p] += 1
            fl, _i = pass_event(patch, m, list(R), ns, alt, shapes, collections.Counter(), speed=n % 4, plot=True)
            for k in fl:
                if k[0] == TIME_FAIL and p in CLIMB:
                    continue
                c['picture %d: %s!' % (p, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def setup_case(patch):
    """The start-up code run once: the sprite memory, the palette, all sprites off. -> failures."""
    from .simpool import machine
    code, org = patch.stub_extra, patch.syms['setup']
    m = bytearray(65536)
    m[org:org + len(code)] = code
    pal, last, f = [], {}, []
    sim = machine(_rw(), m, None, 'x', copy=True)
    nm = hooklib.NextModel(sim)
    base = nm.nextreg
    page = patch.extra_banks[STAT_PAGE // 2][0x2000 * (STAT_PAGE & 1):][:0x2000]            # not-address: 8K page size

    def nextreg(reg, v):
        if reg == 0x50 and v == STAT_PAGE:                  # not-address: NextReg 0x50, MMU slot 0
            sim.memory[0:0x2000] = page
        elif reg == 0x41:
            pal.append(v)
        last[reg] = v
        base(reg, v)
    from . import z80n
    z80n.install(sim, nextreg)
    nm.attrs = [[0, 0, 0, 0xC0, 0] for _ in range(128)]
    r = sim.registers
    r[12], r[24] = 0xBFF0, org                              # not-address: a stack for the case
    if not _run(sim, lambda q: q[24] == 0, 2000000):        # not-address: instruction budget
        return ['the start-up code does not return']
    if bytes(nm.pattern) != bytes(patch.patterns()):
        f.append('the sprite memory is not the picture bank\'s')
    if bytes(pal) != patch.pal:
        f.append('the sprite palette is not the build\'s')
    if last.get(0x15) != 1 or last.get(0x50) != 0xFF or last.get(0x4B) != 0 or any(a[3] & 0x80 for a in nm.attrs):
        f.append('sprite switch, page or hidden sprites wrong')
    return f


def _event(patch, st, ns, alt, shapes, speed):
    kind, R, mem, _ns, pc = st
    mem, R = bytearray(mem), list(R)
    if kind == 'pass':
        return pass_event(patch, mem, R, ns, alt, shapes, collections.Counter(), speed=speed)[0]
    if kind == 'source':
        return source_event(patch, mem, R, ns, alt, speed)
    if kind == 'message':
        return message_event(patch, mem, R, ns, alt, speed)[0]
    if kind == 'fade':
        return fade_event(patch, mem, R, ns, alt, speed)[0]
    if kind == 'leave':
        return leave_event(patch, mem, R, ns, alt, box=pc == MESSAGE)[0] if speed == 0 else []
    return hide_event(patch, mem, R, ns, alt, pc, speed)


def unit_tests(patch, states, neg=None, every=1):
    """The collected events again at the four speeds, every hide hook with sprites shown, the message box over figures all round it,
    every picture of the table, the start-up code."""
    c = collections.Counter()
    alt = alt_of(patch)
    shapes = Shapes(patch.outline)
    name = lambda k: k[0] if isinstance(k, tuple) else k
    for st in states:
        for speed in hooklib.CLOCKS:
            c['cases'] += 1
            for k in _event(patch, st, st[3].copy(), alt, shapes, speed):
                c['%s at speed %d: %s!' % (st[0], speed, name(k))] += 1
    passes = [s for s in states if s[0] == 'pass']
    if not passes:
        return c

    def run(pc, st, speed):
        _k, R, mem, ns0, _pc = st
        ns, R = ns0.copy(), list(R)
        R[24] = pc
        if pc == FILL:                                      # called with the colour at HL', returns
            R[12] -= 2
            mem = bytearray(mem)
            mem[R[12]:R[12] + 2] = AFTER.to_bytes(2, 'little')
        ns.state[V_ON] = 1
        for i in range(N_LIST):
            ns.attrs[i][:] = [100, 100, 0, 0xC0, 0x80]
            ns.state[LIST + 5 * i:LIST + 5 * i + 5] = bytes(ns.attrs[i])
        fl = hide_event(patch, bytearray(mem), R, ns, alt, pc, speed)
        return [name(k) for k in fl], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
    h = hooklib.hide_cases(passes, {a: {OLD: 'old panel', FILL: 'fill'}[a] for a in HIDES}, run)
    c.update(h)
    c['hide cases'] = sum(v for k, v in h.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    for i, st in enumerate(passes[:4]):                     # the box over whatever this pass shows, moved about under it
        for k, (px, py) in enumerate(((16, 16), (40, 40), (24, 56), (64, 24), (8, 88))):
            mem, R, ns = bytearray(st[2]), list(st[1]), st[3].copy()
            mem[PANEL], mem[PANEL + 1] = px, py
            fl, _i = pass_event(patch, mem, R, ns, alt, shapes, collections.Counter())
            if [x for x in fl if name(x) not in (TIME_FAIL,)]:
                continue                                    # judged by the passes; the box needs a good picture first
            R[24] = MESSAGE
            c['message cases'] += 1
            fl, left, under = message_event(patch, mem, R, ns, alt, k & 3)
            c['message pixels under the box'] += under
            c['message pixels left'] += left
            for x in fl:
                c['message case: %s!' % name(x)] += 1
    c.update(room_cases(patch, passes[0]))
    c.update(picture_cases(patch, passes[0], every))
    for k in setup_case(patch):
        c[k + '!'] += 1
    return c


def room_cases(patch, state):
    """The same pass in a dark room, a dazzling one and one with a door frame over the figures."""
    c = collections.Counter()
    _k, R, mem, ns0, _pc = state
    alt, shapes = alt_of(patch), Shapes(patch.outline)
    for name, flag, room, light, shades in (('dark', 0x80, 0, 0, 0), ('dark, torch', 0x80, 0, 0x80, 0), ('dazzling', 0x80, 3, 0x80, 0),
                                            ('dazzling, shades', 0x80, 3, 0, 0x80), ('door', 0x20, 0, 0, 0), ('door, dark', 0xA0, 0, 0, 0)):
        for k in range(3):
            m = bytearray(mem)
            m[FLAG], m[ROOM], m[LIGHT], m[SHADES] = flag, room, light, shades
            m[DOOR_X] = max(0, m[OBJECTS] - 8 + 8 * k) & 0x78
            m[ITEM_TABLE:ITEM_TABLE + 6] = bytes([k, m[OBJECTS] & 0x78, m[FLOOR] - 8, 23 - k, 40, m[FLOOR] - 8])
            m[TICK] = k
            c['room cases'] += 1
            fl, _i = pass_event(patch, m, list(R), ns0.copy(), alt, shapes, collections.Counter(), speed=k)
            for x in fl:
                c['%s room: %s!' % (name, x[0] if isinstance(x, tuple) else x)] += 1
    return c


def negative_states(states):
    """A few of the collected events: the richest pass, and the first of every other kind."""
    out, seen = [], set()
    for s in sorted(states, key=lambda q: -sum(1 for k in range(3) if q[2][OBJECTS + 6 * k - 1] != 0xFF)):
        if s[0] not in seen or s[0] == 'pass' and len([q for q in out if q[0] == 'pass']) < 2 or s[0] == 'source' and s[1][15] & 0x80:
            seen.add(s[0])
            out.append(s)
    return out


def _heads(data):
    return [IMG + IMG_SIZE * i for i in range(1, ID_SM + 8) if data[IMG + IMG_SIZE * i]]


def _other_colour(data):
    for e in _heads(data):
        data[e + 4] ^= 0x10                                 # not-address: the next kind's palette offset
    return data


def _not_mirrored(data):
    for e in _heads(data):
        data[e + 40:e + 64] = data[e + 16:e + 40]           # not-address: the mirrored pieces' places
    return data


def _no_time(data):
    for s in range(3):
        data[SLOTS + 8 * s + 6] = 255                       # not-address: no wait left
    return data


def _diagonal(ink, msk, outline=True):
    d = solid(ink, msk, outline)
    for x, y in [q for q, v in d.items() if v != 3]:
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            d.setdefault((x + dx, y + dy), 3)
    return d


def _holes_filled(ink, msk, outline=True):
    d = solid(ink, msk, outline)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 2)
    return d


NEGATIVES = ('figure in another kind\'s colour', 'mirrored pieces in the wrong order', 'the drawing\'s time not given back', 'speed left at 28 MHz',
             'the graphic before mirroring not noted', 'new picture sent into the half on show', 'diagonal outline pixel', 'gap in a figure filled',
             'sprites left on at a fade', 'sprites off before the panel turns to hatching', 'sprites left on over the message box', 'figures shown in a dark room', 'door frame not in front')


def negative_patches(patch):
    rom_ = bytes.fromhex(patch.prof['hooks']['rom'])

    def rom(old, new, times=1):
        if rom_.count(old) != times:
            raise ValueError('negative control: %s found %d times' % (old.hex(), rom_.count(old)))
        return rom_.replace(old, new)
    make = {'figure in another kind\'s colour': lambda: Patch(break_page=_other_colour),
            'mirrored pieces in the wrong order': lambda: Patch(break_page=_not_mirrored),
            'the drawing\'s time not given back': lambda: Patch(break_page=_no_time),
            'speed left at 28 MHz': lambda: Patch(rom_code=rom(b'\xF1\xED\x92\x07', b'\xF1\x00\x00\x00', rom_.count(b'\xF1\xED\x92\x07'))),
            'the graphic before mirroring not noted': lambda: Patch(rom_code=rom(b'\x7D\x12\x1C\x7C\x12', b'\x7D\x12\x1C\x7C\x00')),
            'new picture sent into the half on show': lambda: Patch(rom_code=rom(b'\xEE\x01\xDD\x77\x01', b'\xEE\x00\xDD\x77\x01')),
            'diagonal outline pixel': lambda: Patch(solidf=_diagonal), 'gap in a figure filled': lambda: Patch(solidf=_holes_filled),
            'sprites left on at a fade': lambda: Patch(leave=('e_round', 'e_next')),
            'sprites off before the panel turns to hatching': lambda: Patch(early=True), 'sprites left on over the message box': lambda: Patch(leave=('e_msg', 'e_box')),
            'figures shown in a dark room': lambda: Patch(rom_code=rom(b'\x2F\xE6\x80\xC0', b'\x2F\xF6\x80\xC0')),
            'door frame not in front': lambda: Patch(rom_code=rom(b'\xE6\x20\xC4', b'\xE6\x00\xC4'))}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and the tail, with and without NEXLOAD: at the snapshot's PC every register and every RAM byte
    0x4000-0xFFFF is the snapshot's own (patched sites aside). No byte is left out: a start-up tail in RAM is a fault here."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN]]
        if diffs:
            bad.append((nexload, 'RAM differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if p.hooks:
            if any(st['pages'].get(2 * b + k, b'') != d[k * 0x2000:(k + 1) * 0x2000] for b, d in p.extra_banks.items() if b >= PIC_BANK for k in (0, 1)):
                bad.append((nexload, 'a picture bank is not in place'))
            if bytes(st['pages'][STATE][:len(p.hook_page_data)]) != p.hook_page_data:
                bad.append((nexload, 'the state page is not in place'))
    return bad


TAIL_CONTROL = 'start-up tail left in the scenery colours'


def tail_control(z80, out, name):
    """Builds 1.0's fault, planted: the start-up tail stays at 0x5C00, on 53 scenery colours the game reads only from the second third
    of the recording on. The boot check must name them, with no recording and however short the run. -> True when it does"""
    from . import z80tonex as zt
    f, p = os.path.join(out, name + '_tail_control.tmp'), PlainPatch()
    try:
        zt.convert(z80, f, TILE_COLOURS + 0x100, True, quiet=True, patch=p)     # not-address: the block number where the tail lay
        return any(b[1] == 'RAM differs' for b in boot_check(f, z80, p))
    finally:
        if os.path.exists(f):
            os.remove(f)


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


VIS_METHOD = ('at every pass of the replay: the colour cells of the converted build after the pass against the original run without '
              'its figures (any difference would be a figure\'s colour on the screen); cells checked = the cells the pass\'s '
              'sprites show in; original = the cells the whole original paints for a figure')
VIS_ZERO = ('the figure drawers write pixels only: each figure takes the colours of the scenery cells it crosses')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (Batman, villains, batarang, ground figures -> 4-bit sprites in one fixed colour a kind with a 1-pixel outline; door frame '
        'and items also shown in front; panels, captions, boxes on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    toggles, options = {}, []
    for mod, suffix, kw in ((seethrough, 'original', {'original': True}),):
        f = os.path.join(out, '%s_%s.nex' % (name, suffix))
        p = Patch(**kw)
        zt.convert(z80, f, None, True, quiet=True, patch=p)
        bad3 = boot_check(f, z80, p)
        same = os.path.getsize(f) == os.path.getsize(spr)
        ok = ok and not bad3 and same
        say('Toggle    : "%s"  %s  %s  boot %s' % (mod.MENU, os.path.basename(f), md5(f), 'OK' if not bad3 and same else 'MISMATCH %s' % str(bad3[:3])[:200]))
        toggles.update(mod.toggle(os.path.basename(f)))
        options.append((mod.MENU, p))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    outcomes = {TAIL_CONTROL: tail_control(z80, out, name)}
    say('Tail      : in the alternate ROM (0x%04X), no byte of the game\'s memory; planted at 0x%04X -> %s' % (
        TAIL_ROM, TILE_COLOURS + 0x100, 'caught' if outcomes[TAIL_CONTROL] else 'MISSED'))     # not-address: as in tail_control
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['pass'] > 0
        say('Verify    : %s  %d frames; passes %d, figures %d (climbing %d, batarang %d, ground figures %d), new pictures %d, different drawings %d; graphics '
            'noted %d; panels finished %d, fade rounds %d, messages %d; %d sprite pixels compared; most sprites %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['pass'], cc['figures'], cc['climbing figures'], cc['batarangs'], cc['ground figures'],
                cc['new pictures'], cc['different drawings'], cc['source'], cc['old panel'], cc['fade'], cc['message'],
                cc['sprite pixels compared'], cc['most sprites'], 'IDENTICAL' if not fails and cc['pass'] else 'FAILED %s' % (fails or 'no pass reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        say('            pass time over the original: mean %d T, least %d, most %d (a pass takes three frames of 70908 T); %d drawings run by the game '
            'itself; %d passes run on to the next one, interrupts and all; %d passes in a dark room; message boxes: %d sprite pixels left, %d taken away' % (
                cc['pass T over the original: mean'], cc['pass T over the original: least'], cc['pass T over the original: most'],
                cc['drawings run by the game itself'], cc['passes run on to the next one'], cc['passes in a dark room'], cc['message pixels left'], cc['message pixels under the box']))
        say('            panel ends %d, %d of them watched for %d frames each: figures and sprites seen in the same frames, %d frames with a figure, %d rows '
            'of a sweep out of step at most (allowed %d); %d sprite pixels taken by the fade' % (
                cc['panel ends'], cc['panel ends watched frame by frame'], LEAVE_FRAMES, cc['frames with a figure watched'],
                cc['rows out of step at most'], ROWS_LATE, cc['pixels the fade took']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding a figure colour'], cc['visible colour cells the original paints'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected events x 4 speeds), %d hide cases, %d message cases (%d pixels taken away), %d room cases, %d picture cases (every '
            'picture of the table) -> %s' % (u['cases'], u['hide cases'], u['message cases'], u['message pixels under the box'], u['room cases'], u['picture cases'],
                              'PASS' if not uf else 'FAIL %s' % str(uf)[:600]))
        for menu, p in options:
            co, _ = verify(_applied(p, z80), r, stop=min(quick or 1500, 1500))
            cf = {k: v for k, v in co.items() if k.endswith('!')}
            ok = ok and not cf and co['pass'] > 0
            say('Option    : %s: %d frames, %d passes, %d sprite pixels -> %s' % (
                menu, co['frames'], co['pass'], co['sprite pixels compared'], 'IDENTICAL' if not cf else 'FAILED %s' % cf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 700, 700))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            k += sum(v for kk, v in unit_tests(p, negative_states(states), every=7).items() if kk.endswith('!'))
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

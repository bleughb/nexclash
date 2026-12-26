"""Rod-Land's figures as ready sprite patterns and boss pictures (engine rod_land), made once at build time from the
snapshot: the game's own scene loader runs in the simulator to unpack the enemies and bosses, and every picture gets its
kind's one fixed colour. Facts: games/rod_land.md; how the hook reads the tables: asm/rod_land_hooks.asm.

A picture (24 x 24, 16 x 16, the wand 48 x 8, the blast 104 x 56) has ink and mask bits; the mask's dots are black in the
game (body lines and surround). A lit dot at the edge of the picture's box gets the 1-pixel outline outside it (up, down,
left, right; a mask dot that touches the drawing only diagonally, or not at all, is left out), so pictures are cut into 16 x 16 tiles from one dot left of and above the box: every figure has the margin.
Pattern values: 0 transparent, 1 inside (black dots the drawing encloses), 2 outline (the black dots round it), 3 the body
colour of the palette offset, 4-15 twelve paint colours, the same in every offset, that no hook ever writes.
The ladder's piece and the cells in front of a boss are scenery: their black dots are all value 1, outline or not.
Paint (docs/COLOURS.md): a key is PICTURE:row:byte, row and byte from one before the box to one past it.
"""
import hashlib

from . import coloursheet as cs, figoutline, recolour as rc, sitetable

T = sitetable.load('rod_land')
S = T.site
BANK_N, WIN, SCREEN = 0x4000, 0xC000, 0x4000        # not-address: a bank's size, where it is paged, where RAM starts
PAGE, PATLEN = 0x2000, 128                          # not-address: an 8K page, a 16 x 16 4-bit pattern
TILES_A_PAGE = PAGE // PATLEN
COLOURS = 'docs/profiles/rod_land_colours.json'
INSIDE, LINE, BODY, NOTILE = 1, 2, 3, 0xFFFF        # not-address: pattern values, "no sprite here"
FIXED = bytes.fromhex('6DE01CE71FFCB603A21416B4')  # pattern values 4-15: the paint colours (RRRGGGBB)

# one fixed colour a kind (RRRGGGBB), only colours the original's screen shows over the whole recording: white, yellow, green, cyan
# and blue, bright and plain; no red and no magenta. The girl keeps her own, ink 7 bright 1 (owner 2026-12-26); the others are told
# apart by colour, which is the build's gain: in the original every figure and the scenery are the same white. SKY is bright blue, one
# step lighter: plain blue is lost on the black ground.
WHITE, GREY, YELLOW, GOLD, GREEN, LEAF, CYAN, TEAL, SKY = 0xFF, 0xB6, 0xFC, 0xB4, 0x1C, 0x14, 0x1F, 0x16, 0x27
COLOUR = dict(player_one=WHITE, ladder=WHITE, front=WHITE, player_two=CYAN, star=YELLOW, wand=YELLOW, swing=YELLOW, ball=GOLD, spiked_ball=GOLD,
              blast=YELLOW, cloud=GREY, sweet=CYAN, gnome=LEAF, letter_monster=GREEN, hurry_monster=CYAN, coin=YELLOW, letter=CYAN, points=GREEN, bomb=GOLD, stone=GOLD,
              drop=SKY, spark=YELLOW, shot=YELLOW, small_crocodile=GREEN, small_whale=SKY, small_elephant=GREY, small_letter_monster=GREEN,
              melon=GREEN, carrot=GOLD, cherry=YELLOW, strawberry=CYAN, plum=SKY,
              cat=GOLD, clam=TEAL, shark=SKY, snake=GREEN, tube_worm=CYAN, moth=YELLOW, long_hair=GOLD, bat=SKY, imp=CYAN, locust=GREEN,
              knight=TEAL, star_man=YELLOW)
BOSS8 = dict(crocodile=GREEN, whale=SKY, elephant=GREY, last_boss=GOLD)

# the enemies' twelve picture sets, by the address of their packed data in bank 4
SETS = ((0xD88C, 'cat'), (0xD228, 'clam'), (0xD570, 'shark'), (0xC1F8, 'snake'), (0xC778, 'tube_worm'), (0xC000, 'moth'),      # not-address: names in bank 4 data
        (0xDD18, 'long_hair'), (0xCBB4, 'bat'), (0xCF34, 'imp'), (0xE0B8, 'locust'), (0xC4A0, 'knight'), (0xDA38, 'star_man'))  # not-address: names in bank 4 data
SETLEN, FIRST_A, FIRST_B, SCENES = 20, 84, 104, 35  # not-address: pictures a set; the picture numbers of a scene's two sets; scenes
KIND24 = ((25, 'player_one'), (48, 'player_two'), (51, 'star'), (63, 'letter_monster'), (73, 'hurry_monster'), (79, 'cloud'),
          (80, 'melon'), (81, 'carrot'), (82, 'cherry'), (83, 'strawberry'), (84, 'plum'))
KIND16 = ((6, 'small_crocodile'), (12, 'small_whale'), (16, 'small_elephant'), (22, 'small_letter_monster'), (30, 'shot'), (31, 'bomb'),
          (32, 'spark'), (33, 'shot'), (35, 'drop'), (38, 'coin'), (43, 'letter'), (45, 'stone'), (47, 'gnome'), (48, 'bomb'), (53, 'points'),
          (57, 'sweet'), (60, 'star'), (62, 'drop'), (63, 'stone'), (65, 'shot'))
N24, N16, NWAND, NBUB = 84, 65, 6, 4                # not-address: pictures
ID_SET, ID_16 = N24, N24 + len(SETS) * SETLEN
ID_WAND = ID_16 + N16
ID_BUB = ID_WAND + NWAND
NIMG, RECLEN = ID_BUB + NBUB, 10                    # not-address: records the hook indexes, bytes a record
BUBS = ('ball', 'spiked_ball', 'swing', 'swing')


def kind_of(table, n):
    return next(k for end, k in table if n < end)


def kind_of_picture(i):
    """The kind of the hook's picture number i."""
    if i < N24:
        return kind_of(KIND24, i)
    if i < ID_16:
        return SETS[(i - ID_SET) // SETLEN][1]
    if i < ID_WAND:
        return kind_of(KIND16, i - ID_16)
    return 'wand' if i < ID_BUB else BUBS[i - ID_BUB]


class Picture:
    """name (its paint key), kind, w and h of its box, .ink / .mask {(x, y)}: lit dots, black dots."""

    def __init__(self, name, kind, w, h, ink, mask, ring=True):
        self.name, self.kind, self.w, self.h, self.ink, self.mask = name, kind, w, h, ink, mask - ink
        room = {(x, y) for x in range(-1, w + 1) for y in range(-1, h + 1)} - ink
        todo = [(-1, -1)]
        self.around = set(todo)                     # the dots round the drawing; the other unlit ones are inside it
        while todo:
            x, y = todo.pop()
            for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if q in room and q not in self.around:
                    self.around.add(q)
                    todo.append(q)
        # the outline outside the box, where the game's own mask has no room for it
        self.edge = {p for x, y in ink for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                     if not (0 <= p[0] < w and 0 <= p[1] < h)} if ring else set()
        if not ring:                                # a piece of scenery: nothing of it is an outline
            self.around = set()
        # the outline is 1 dot, up / down / left / right only (owner): the game's mask dots further out or only diagonal are left out
        body = self.ink | (self.mask - self.around)
        self.corner = {(x, y) for x, y in (self.mask | self.edge) & self.around
                       if not body & {(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)}}

    def values(self, body, ring=True, cmap=None, used=None):
        """{(x, y): pattern value}"""
        out = {p: LINE if p in self.around else INSIDE for p in (self.mask | self.edge) - self.corner
               if ring or p not in self.around}
        out.update(dict.fromkeys(self.ink, body))
        for y in range(-1, self.h + 1) if cmap else ():
            for b in range(-1, self.w // 8 + 1):
                key = '%s:%d:%d' % (self.name, y, b)
                e = cmap.get(key)
                if e is None:
                    continue
                if used is not None:
                    used.add(key)
                for i in range(8):
                    if len(e) > 3 and e[3] >> (7 - i) & 1:
                        out.pop((8 * b + i, y), None)
                    elif e[2][i]:
                        out[(8 * b + i, y)] = e[2][i]
        return out


def dots(rows, inverse=False):
    """rows of bytes -> {(x, y)} of the set (or clear) bits"""
    return {(8 * i + b, y) for y, r in enumerate(rows) for i, v in enumerate(r) for b in range(8) if (v >> (7 - b) & 1) != inverse}


# ---- the game's scene loader, run in the simulator --------------------------------------------------------------------------

def load_scene(banks, scene, fill=0, stop=20000000):    # not-address: instruction budget
    """The game's own scene loader (interrupts off) from the snapshot's banks. -> {bank: bytearray} after it."""
    from skoolkit.simulator import Simulator
    from skoolkit import ROM128
    b = {i: bytearray(banks[i]) for i in range(8)}
    lo, hi = S('local.data.enemy.area') - SCREEN, S('local.data.enemy.end') - SCREEN
    b[5][lo:hi] = bytes([fill]) * (hi - lo)
    b[2][S('local.data.scene.number') - 0x8000] = scene       # not-address: where bank 2 stands
    rom = open(ROM128[1], 'rb').read()
    mem = list(rom) + list(b[5]) + list(b[2]) + list(b[7])
    ret, sp = 3, S('local.data.stack.top') - 2                # not-address: a return address in the ROM nobody else uses
    mem[sp], mem[sp + 1] = ret, 0
    cur = [7]

    class Io:
        def write_port(self, regs, port, value, *x):
            if port & 0x8002 == 0 and value & 7 != cur[0]:      # not-address: port 0x7FFD's decoding
                b[cur[0]][:] = mem[WIN:]
                cur[0] = value & 7
                mem[WIN:] = b[cur[0]]

        def read_port(self, regs, port):
            return 0xFF

    sim = Simulator(mem, {'PC': S('local.scene.load'), 'SP': sp, 'I': 0x88}, {'iff': 0, 'im': 2})
    sim.set_tracer(Io())
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(stop):
        if R[24] == ret:
            break
        ops[mem[R[24]]]()
    else:
        raise ValueError('the scene loader did not return (scene %d)' % scene)
    b[5][:], b[2][:], b[cur[0]][:] = mem[SCREEN:0x8000], mem[0x8000:WIN], mem[WIN:]     # not-address: where bank 2 stands
    return b


class Memory:
    """The banks as the plotters read them: bank 5, bank 2 and one bank at 0xC000."""

    def __init__(self, banks, high):
        self.m = bytes(banks[5]) + bytes(banks[2]) + bytes(banks[high])

    def __call__(self, a, n):
        return self.m[a - SCREEN:a - SCREEN + n]

    def word(self, a):
        return int.from_bytes(self(a, 2), 'little')


def art24(m, a, name, kind):
    r = [m(a + 6 * y, 6) for y in range(24)]
    return Picture(name, kind, 24, 24, dots([q[:3] for q in r]), dots([q[3:] for q in r], True))


def pairs(m, a, w, h):
    """(mask, ink) byte pairs, every second line from the right -> ink rows, mask rows"""
    rows = [[(m(a + 2 * (y * w + i), 2)) for i in range(w)][::-1 if y & 1 else 1] for y in range(h)]
    return [bytes(q[1] for q in r) for r in rows], [bytes(q[0] for q in r) for r in rows]


def pictures(banks):
    """-> ([Picture or None] by picture number of the hook, extras {'blast': [2], 'ladder', 'front'}, bosses, scene table)."""
    m7, m3 = Memory(banks, 7), Memory(banks, 3)
    out = [None] * NIMG
    for n in range(N24):
        out[n] = art24(m7, m7.word(S('local.data.table24') + 2 * n), 'P%d' % n, kind_of(KIND24, n))
    b6 = banks[6]
    at = S('local.data.scene.sets') - WIN
    sets = [[int.from_bytes(b6[at + 8 * s + 4 * i:at + 8 * s + 4 * i + 2], 'little') for i in (0, 1)] for s in range(SCENES)]
    names = [a for a, _ in SETS]
    scenes, todo = {}, {(a, i) for q in sets for i, a in enumerate(q) if a in names}
    for s in range(SCENES):
        if s in BOSS_SCENES or any((a, i) in todo for i, a in enumerate(sets[s])):
            scenes[s] = [load_scene(banks, s, f) for f in (0, 0xFF)]                # not-address: two fills tell what the loader wrote
            todo -= set((a, i) for i, a in enumerate(sets[s]))
    for s, (x, y) in scenes.items():
        for i, first in enumerate((FIRST_A, FIRST_B)):
            if sets[s][i] not in names:
                continue
            k = names.index(sets[s][i])
            for j in range(SETLEN):
                a = m7.word(S('local.data.table24') + 2 * (first + j))
                d = Memory(x, 7)
                if d(a, 144) != Memory(y, 7)(a, 144):               # the loader does not write it: the set has no such picture
                    continue
                p = art24(d, a, '%s%d' % (SETS[k][1], j), SETS[k][1])
                q = out[ID_SET + k * SETLEN + j]
                if q and (q.ink, q.mask) != (p.ink, p.mask):
                    raise ValueError('set %s picture %d differs between its two places' % (SETS[k][1], j))
                out[ID_SET + k * SETLEN + j] = p
    for n in range(N16):
        a = m3.word(S('local.data.table16') + 2 * n)
        r = [m3(a + 4 * y, 4) for y in range(16)]
        out[ID_16 + n] = Picture('S%d' % n, kind_of(KIND16, n), 16, 16, dots([q[:2] for q in r]), dots([q[2:] for q in r], True))
    for n in range(NWAND):
        i, k = pairs(m7, m7.word(S('local.data.table.wand') + 2 * n), 6, 8)
        out[ID_WAND + n] = Picture('W%d' % n, 'wand', 48, 8, dots(i), dots(k, True))
    for n in range(NBUB):
        a = m7.word(S('local.data.table.ball') + 2 * n) if n < 2 else S('local.data.art.swing%d' % (n - 1))
        i, k = pairs(m7, a, 3, 24)
        out[ID_BUB + n] = Picture('B%d' % n, BUBS[n], 24, 24, dots(i), dots(k, True))
    blast = []
    for n, a in enumerate((S('local.data.art.blast.one'), S('local.data.art.blast.two'))):
        rows = [[m3(a + 2 * (y * 13 + i), 2) for i in range(13)] for y in range(56)]
        rows = [[q[::-1] for q in r[::-1]] if y & 1 else r for y, r in enumerate(rows)]    # every second line backwards, byte by byte
        blast.append(Picture('X%d' % n, 'blast', 104, 56, dots([bytes(q[1] for q in r) for r in rows]), dots([bytes(q[0] for q in r) for r in rows], True)))
    ink = bytes.fromhex('700E600C700E6FFC77FE62AC700E600C')                     # the ladder's piece as its plotter 0xA735 writes it
    keep = [(0x07, 0xE0)] * 2 + [(0, 0)] * 5 + [(0x07, 0xE0)]                   # not-address: its AND values
    ladder = Picture('L', 'ladder', 16, 16, dots([ink[2 * (y & 7):2 * (y & 7) + 2] for y in range(16)]),
                     dots([bytes(keep[y & 7]) for y in range(16)], True), ring=False)
    half = Picture('l', 'ladder', 16, 16, {p for p in ladder.ink if p[1] < 8}, {p for p in ladder.mask if p[1] < 8}, ring=False)
    front = cell(Memory(scenes[ELEPHANT][0], 7))
    return out, dict(blast=blast, ladder=ladder, half=half, front=front), bosses(scenes), sets


def cell(m):
    """The scene's platform cell (code 4): the 16 x 16 picture its drawing code writes, read from its own instructions."""
    a, rows, r, c, v = m.word(S('local.data.cell.routines') + 4), [bytearray(2) for _ in range(16)], 0, 0, 0
    while True:
        x = m(a, 1)[0]
        a += 1
        if x == 0x36 or x == 0x3E:                  # not-address: LD (HL),n / LD A,n
            n = m(a, 1)[0]
            a += 1
            if x == 0x3E:                           # not-address: LD A,n
                v = n
            else:
                rows[r][c] = n
        elif x == 0x77:                             # not-address: LD (HL),A
            rows[r][c] = v
        elif x == 0xAF:                             # not-address: XOR A
            v = 0
        elif x in (0x2C, 0x2D):                     # not-address: INC L / DEC L
            c += 1 if x == 0x2C else -1             # not-address: INC L
        elif x in (0x24, 0x19, 0x25):               # not-address: INC H / ADD HL,DE / DEC H
            r += -1 if x == 0x25 else 1             # not-address: DEC H
        elif x == 0xDD:                             # not-address: JP (IX)
            break
        elif x != 0xD9:                             # not-address: EXX
            raise ValueError('cell routine: opcode %02X' % x)
    ink = dots(rows)
    return Picture('F', 'front', 16, 16, ink, {(x, y) for x in range(16) for y in range(16)} - ink, ring=False)


# ---- the bosses, whole boxes on Layer 2 ----------------------------------------------------------------------------------------

CROCS, WHALE, ELEPHANT, LAST = 3, 12, 29, 34        # not-address: scenes
BOSS_SCENES = (CROCS, WHALE, ELEPHANT, LAST)
CROC_W, CROC_H = 56, 40                             # not-address: a crocodile's box
CROC_PICS = (0, 1, 2, 3, 4, 5, 13, 14, 15, 16, 17, 18, 19)
# picture number -> (scene, kind, width in bytes, lines), then its place on a Layer 2 picture: (picture, x, y)
BOSS_PICS = {6: (WHALE, 'whale', 21, 114), 7: (WHALE, 'whale', 16, 114), 8: (ELEPHANT, 'elephant', 13, 80), 9: (ELEPHANT, 'elephant', 13, 80),
             10: (ELEPHANT, 'elephant', 13, 80), 11: (ELEPHANT, 'elephant', 13, 80), 12: (LAST, 'last_boss', 13, 116)}
BOSS_AT = {6: (0, 0, 0), 7: (1, 0, 0), 8: (2, 0, 0), 9: (2, 104, 0), 10: (2, 0, 80), 11: (2, 104, 80), 12: (3, 0, 0)}
ELEPHANT_SHIFT = {9: 2, 10: 4, 11: 6}               # dots to the right
L2_BANKS = (2, 2, 3, 2)                             # 16K banks of each Layer 2 picture (64 lines a bank)


def boss_rows(scenes, n):
    scene, kind, w, h = BOSS_PICS[n] if n in BOSS_PICS else (CROCS, 'crocodile', CROC_W // 8, CROC_H)
    m = Memory(scenes[scene][0], 7)
    if n in ELEPHANT_SHIFT:                         # the game makes these three from the first one
        first = boss_rows(scenes, 8)[1]
        return kind, [(int.from_bytes(r, 'big') >> ELEPHANT_SHIFT[n]).to_bytes(w, 'big') for r in first]
    a = m.word(S('local.data.table.boss') + 2 * n)
    return kind, [m(a + w * y, w) for y in range(h)]


def bosses(scenes):
    return {n: boss_rows(scenes, n) for n in CROC_PICS + tuple(BOSS_PICS)}


def boss_bytes(row, colour):
    return bytes(colour if v >> (7 - b) & 1 else 0 for v in row for b in range(8))


def boss_banks(pics, white=False):
    """-> (the Layer 2 pictures' banks [bytes], the crocodiles' page bytes)"""
    out = []
    for i, n in enumerate(L2_BANKS):
        pic = bytearray(n * BANK_N)
        for b, (l2, x, y) in BOSS_AT.items():
            if l2 == i:
                kind, rows = pics[b]
                for r, row in enumerate(rows):
                    o = (y + r) * 256 + x
                    pic[o:o + 8 * len(row)] = boss_bytes(row, WHITE if white else BOSS8[kind])
        out += [bytes(pic[k:k + BANK_N]) for k in range(0, len(pic), BANK_N)]
    croc = b''
    for n in CROC_PICS:
        kind, rows = pics[n]
        croc += b''.join(boss_bytes(r, WHITE if white else BOSS8[kind]) for r in rows)
    return out, croc


# ---- tiles, records, palette ---------------------------------------------------------------------------------------------------

def palette(white=False):
    """-> ({kind: (palette offset, pattern value)}, the 256 palette bytes): one body colour an offset (value BODY), the paint
    colours in every one. white: every body colour bright white, as the original draws its figures (the option "Original
    colours"; patterns unchanged)."""
    uniq = []
    for c in COLOUR.values():
        if c not in uniq:
            uniq.append(c)
    if len(uniq) > 16:                              # not-address: 16 offsets
        raise ValueError('%d body colours, room for 16' % len(uniq))
    where = {c: (i, BODY) for i, c in enumerate(uniq)}
    pal = bytearray()
    for p in range(16):
        one = (WHITE if white else uniq[p]) if p < len(uniq) else 0
        pal += bytes([0, 0, 0, one]) + FIXED
    return {k: where[c] for k, c in COLOUR.items()}, bytes(pal)


class Tiles:
    """The patterns, each once. .add(values, x, y) -> its number, NOTILE when nothing is in it."""

    def __init__(self):
        self.data, self.index, self.edges, self.lines = [], {}, {}, []

    def add(self, val, x, y, edge=(), line=(), room=()):
        t = bytearray(PATLEN)
        for r in range(16):
            for c in range(16):
                v = val.get((x + c, y + r), 0)
                t[r * 8 + c // 2] |= v if c & 1 else v << 4
        t = bytes(t)
        ring = {(p - x, q - y) for p, q in edge if x <= p < x + 16 and y <= q < y + 16}
        self.edges[t] = self.edges.get(t, ring) & ring              # the outline's dots outside the game's own box, for the verifier
        gone = {(p - x, q - y) for p, q in line if x <= p < x + 16 and y <= q < y + 16}
        need = frozenset((p - x, q - y) for p, q in room if x <= p < x + 16 and y <= q < y + 16)   # where an outline could go
        if not any(t) and not need and not gone:
            return NOTILE
        key = t, need, frozenset(gone)
        if key not in self.index:       # one tile only for figures that would outline it alike and leave the same dots out
            self.index[key] = len(self.data)
            self.data.append(t)
            self.lines.append(key[2])   # by tile number: where the build leaves the background for a black dot of the mask
        return self.index[key]


def compile_art(pics, extras, sets, cmap=None, ring=True):
    """-> dict(tiles=[bytes], records, blast, ladder, front, scenes, palette): what the hook reads."""
    where, pal = palette()
    ts, used = Tiles(), set()
    val = lambda p: p.values(where[p.kind][1], ring, cmap, used)
    gone = lambda p: p.corner if ring else p.around & (p.mask | p.edge)    # the game's black dots this build leaves out
    # a sprite for every place an outline could go (painting), also where the game's own mask has none
    room = lambda p: figoutline.outline(p.ink | (p.mask - p.around)) if p.name[0] not in 'LlF' else ()
    rec = bytearray()
    for i, p in enumerate(pics):
        if p is None:
            rec += bytes([0, 0]) + b'\xFF' * 8
            continue
        v = val(p)
        at = [(-1 + 16 * c, -1) for c in range(4)] if p.w == 48 else [(-1, -1), (15, -1), (-1, 15), (15, 15)]
        rec += bytes([where[p.kind][0] << 4, 0]) + b''.join(ts.add(v, x, y, p.edge, gone(p), room(p)).to_bytes(2, 'little') for x, y in at)
    lists = []
    for p in extras['blast']:
        v = val(p)
        lists.append(b''.join(ts.add(v, -1 + 16 * c, -1 + 16 * r, p.edge, gone(p), room(p)).to_bytes(2, 'little') for r in range(4) for c in range(7)))
    one = lambda p: ts.add(val(p), 0, 0, line=gone(p)).to_bytes(2, 'little')
    names = [a for a, _ in SETS]
    sc = b''.join((ID_SET + SETLEN * names.index(a) if a in names else 0).to_bytes(2, 'little') for q in sets for a in q)
    if cmap and set(cmap) - used:
        raise ValueError('unknown paint keys: %s' % sorted(set(cmap) - used)[:4])
    return dict(tiles=ts.data, edges=ts.edges, lines=ts.lines, records=bytes(rec), blast=lists, ladder=one(extras['ladder']) + one(extras['half']), front=one(extras['front']),
                scenes=sc, palette=pal, attr={k: v[0] << 4 for k, v in where.items()})


def load_colours():
    import os
    return cs.load(rc.build_colours_path(os.path.join(rc.HERE, COLOURS)))


def identity(banks):
    """docs/COLOURS.md RECOLOUR: what a paint file's keys and colours mean."""
    return dict(schema=1, game='rod_land', engine='rod_land', keys='picture:row:byte of the unshifted picture, one round its box v1',
                inputs={'graphics': hashlib.md5(b''.join(bytes(banks[b]) for b in (3, 4, 7))).hexdigest()}, geometry=None)

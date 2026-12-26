"""SWIV (Storm, 1991, 128K) - engine 'swiv': every moving figure and every shot as hardware sprites over the game's own
scrolling scenery. Facts, design and results: games/swiv.md and docs/sites/swiv.json.

The game draws all figures through one plotter into a buffer, puts the shots in by XOR, copies the buffer to the screen and
takes everything out again. The hooks note the figures instead of drawing them, send their patterns to the half of the pattern
memory that is not on show, and change sprites and scenery together while the beam is out of the picture; what the left-out
work would have taken is waited out behind the copy (asm/swiv_hooks.asm).

The patterns are made here, at the build, from the game's own pictures: 4 bits a dot, cut to the drawing with one dot of
margin on every side, the line, the inside and the outline in entries of their own (LINE, the kind's inside entry, OUTLINE).
So a paint file changes any dot, any colour and the outline in the finished .nex (recolour) and no code.
The pictures of an area are the ones the game itself makes at the area's start (PICTURE_MAKER, run in a simulator); areas 3 and
4 need the tape's two blocks. No game data is stored here: the profile holds the pictures' places and sizes.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable, z80tonex as zt

ENGINE = 'swiv'
T = sitetable.load(ENGINE)
S = T.site
BANK = hwaddr.BANK_SIZE
PAGED = 0xC000                                  # not-address: where the 128K pages its banks in
CODE_PAGE, TABLE_PAGE, FIX_PAGE, PAT_PAGE, PAT_PAGES, TAPE_PAGE = 24, 25, 27, 28, 6, 40     # Next pages (asm: PG_*)
TAIL_ADDR = S('local.free.tail')                # never read or written by the game over both recordings
CMP = hooklib.CMP_R
MARGIN = 1

# hook site -> its entry in the asm; a JP each
SITES = {'plotter.entry': 'h_plot', 'local.shots.draw': 'h_shot', 'local.screen.copy': 'h_copy', 'local.fade.step': 'h_fade',
         'screen.clear': 'h_cls', 'local.gameover.column': 'h_go', 'local.tape.load': 'h_tape'}
INTERIORS = tuple(S(n) + k for n in SITES for k in (1, 2))
TAPE_BLOCKS = {4: 15568, 6: 16224}              # bank -> bytes the tape loader puts there for a pair of areas


def is_swiv(snap):
    return T.matches(snap)


def load_profile():
    return enginekit.load_profile(ENGINE)


# ---------------------------------------------------------------------------------------------------- colours
LINE, OUTLINE = 1, 3                            # entries of every figure's palette; the insides are 2, 4, 5 and 6; 7-15 are free
rgb = lambda r, g, b: r << 6 | g << 3 | b       # noqa: E731  a Next colour, RRRGGGBBB
BLACK, WHITE, ORANGE = 0, rgb(7, 7, 7), rgb(7, 4, 0)
RED, PINK, BLUE, VIOLET = rgb(7, 1, 5), rgb(7, 4, 6), rgb(3, 4, 7), rgb(5, 3, 7)
BROWN, STONE, OLIVE = rgb(5, 3, 1), rgb(5, 5, 4), rgb(4, 5, 1)
CLEAR = -1                                      # an outline that is not shown: its dots are see-through in the patterns
GROUND = -2                                     # the ground's colour, from the game's own list of strips
# kind -> (palette, entry of the inside, inside, outline)
KINDS = {
    'player': (0, 2, GROUND, GROUND), 'player2': (1, 2, GROUND, GROUND), 'player2_gun': (1, 2, GROUND, GROUND),
    'rotor': (2, 2, WHITE, CLEAR), 'icon': (2, 4, WHITE, CLEAR),
    'explosion': (3, 2, ORANGE, CLEAR), 'flash': (3, 4, WHITE, CLEAR),
    'helicopter': (5, 2, RED, CLEAR), 'gunship': (5, 4, RED, CLEAR), 'flyer': (5, 5, RED, CLEAR), 'flyer_nose': (5, 6, ORANGE, CLEAR),
    'helicopter_2': (6, 2, BLUE, CLEAR),
    'car': (7, 2, VIOLET, CLEAR), 'boat': (7, 4, VIOLET, CLEAR), 'truck': (7, 5, BROWN, CLEAR), 'hopper': (7, 6, BROWN, CLEAR),
    'tank': (8, 2, OLIVE, CLEAR), 'tank_gun': (8, 4, OLIVE, CLEAR), 'small_tank': (8, 5, VIOLET, CLEAR),
    'saucer': (9, 2, VIOLET, CLEAR), 'sea_mine': (9, 4, RED, CLEAR), 'missile': (9, 5, RED, CLEAR),
    'homing_missile': (10, 2, RED, CLEAR), 'charge': (10, 4, ORANGE, CLEAR), 'beam': (10, 5, RED, CLEAR), 'dart': (10, 6, ORANGE, CLEAR),
    'ball': (12, 6, ORANGE, CLEAR),
    'pod': (11, 2, PINK, CLEAR), 'head': (11, 4, PINK, CLEAR), 'walker': (11, 5, PINK, CLEAR), 'big_walker': (11, 6, PINK, CLEAR),
    'gun_pit': (12, 2, STONE, CLEAR), 'base_gun': (12, 4, RED, CLEAR),
    'base_turret': (13, 2, VIOLET, CLEAR), 'round_turret': (13, 4, VIOLET, CLEAR),
}
SHOT_PALETTE = 4
SHOTS = {'own_shot': (2, WHITE, BLACK), 'enemy_shot': (4, ORANGE, BLACK), 'homing': (5, ORANGE, BLACK)}      # all with black round them
OUTLINE_ON = {None: rgb(7, 7, 7)}               # the option's outline colour for the kinds that have none by default
ULA = lambda c: rgb(*((7 if c & 8 else 5) if c & b else 0 for b in (2, 4, 1)))      # noqa: E731  one of the machine's 16 colours


def next2(c):
    """A colour as the two bytes of NextReg 0x44."""
    return bytes((c >> 1, c & 1))


def palettes(outlines=False):
    """-> ([256 colours], GROUND3, GROUND2): the sprites' palette and which entries follow the ground (1, 2: under which player)."""
    pal, g3, g2 = [0] * 256, bytearray(16), bytearray(16)
    for kind, (p, e, inside, outline) in KINDS.items():
        pal[16 * p + LINE] = BLACK
        who = 2 if p == 1 else 1
        if inside == GROUND:
            g2[p], inside = who, ULA(14)
        if outline == GROUND:
            g3[p], outline = who, ULA(14)
        pal[16 * p + e] = inside
        pal[16 * p + OUTLINE] = OUTLINE_ON[None] if outline == CLEAR else outline
    for e, inside, line in SHOTS.values():
        pal[16 * SHOT_PALETTE + LINE], pal[16 * SHOT_PALETTE + e], pal[16 * SHOT_PALETTE + OUTLINE] = line, inside, WHITE
    return pal, bytes(g3), bytes(g2)


# ---------------------------------------------------------------------------------------------------- pictures
def kind_list():
    """The profile's pictures: [(area or 0 for bank 0, bank, address, bytes wide, rows, kind)]. A picture is stored once in
    each place of its dots inside a byte."""
    return [(a, b, int(at, 16), w, h, kind) for a, b, at, w, h, kind in load_profile()['pictures']]


def tape_blocks(paths):
    """The two blocks of areas 3 and 4 in the given tapes, by their content: {bank: bytes}, {} without a tape."""
    want = {int(b): m for b, m in load_profile()['tape'].items()}
    out = {}
    from . import tapeset
    for path in paths or ():
        with open(path, 'rb') as f:
            data = f.read()
        for block in tapeset.data_blocks(data, tapeset.kind(str(path))):
            for bank, n in TAPE_BLOCKS.items():
                for at in range(0, min(3, len(block) - n + 1) if len(block) >= n else 0):
                    if hashlib.md5(block[at:at + n]).hexdigest() == want[bank]:
                        out[bank] = block[at:at + n]
    if paths and len(out) != 2:
        raise ValueError('the tape does not hold the two blocks of areas 3 and 4 of this game')
    return out


def area_pictures(banks, sp, area, blocks):
    """Bank 3 as the game makes it at the start of an area: its own routine, run on a copy of the 8 banks."""
    from skoolkit import CSimulator
    from skoolkit.pagingtracer import Memory, PagingTracer
    from skoolkit.simulator import Simulator
    banks = [bytearray(banks[i]) for i in range(8)]
    for b, data in blocks.items():
        banks[b][:len(data)] = data
    mem = Memory([list(b) for b in banks], 1)
    mem.convert()
    a = S('local.var.area')
    mem.memory[a // BANK][a % BANK] = area
    stop, sp = S('local.pictures.call') + 3, sp - 2
    mem.memory[sp // BANK][sp % BANK], mem.memory[sp // BANK][sp % BANK + 1] = stop & 255, stop >> 8

    class Tracer(PagingTracer):
        simulator, out7ffd, outfffd, ay, border, outfe = None, 1, 0, [0] * 16, 0, 0

        def read_port(self, registers, port):
            return 255
    sim = (CSimulator or Simulator)(mem, {'SP': sp, 'PC': S('local.pictures.make'), 'I': 0x3F}, {'iff': 0})
    t = Tracer()
    t.simulator = sim
    sim.set_tracer(t)
    for _ in range(3000000):
        sim.run()
        if sim.registers[24] == stop:
            return bytes(mem.banks[3])
    raise ValueError('the pictures of area %d were not made' % area)


def four(z):
    """The dots outside z that touch it up, down, left or right."""
    import numpy as np
    r = np.zeros_like(z)
    r[1:] |= z[:-1]
    r[:-1] |= z[1:]
    r[:, 1:] |= z[:, :-1]
    r[:, :-1] |= z[:, 1:]
    return r & ~z


def classes(raw, w, h, kind):
    """A picture's bytes (pairs mask, ink) -> the dots: 0 see-through, 1 line, 2 inside, 3 outline, with 2 dots round the box.
    The rim of paper colour that the masks add outside the line is not part of the drawing: it is the outline's place."""
    import numpy as np
    d = np.frombuffer(raw, np.uint8).reshape(h, w, 2)
    mask = np.pad(np.unpackbits(d[:, :, 0], axis=1).astype(bool), 2, constant_values=True)
    ink = np.pad(np.unpackbits(d[:, :, 1], axis=1).astype(bool), 2)
    if kind == 'rotor':
        line, body = ink, ink & False
    elif kind == 'explosion':
        line, body = ink & False, ink
    elif kind == 'gun_pit':
        line, body = ink, ~mask & ~ink
    else:
        out = mask & ~ink
        near = np.zeros_like(out)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                near |= np.roll(np.roll(out, a, 0), b, 1)
        body = ~mask & ~ink & ~near
        line = ink | four(body)
    o = np.zeros(mask.shape, np.uint8)
    o[four(line | body)] = 3
    o[body] = 2
    o[line] = 1
    return o


class Art:
    """The images made from the game's pictures: images = [(kind, name, dots)], places = {(area, bank, address): (image, x, y,
    rows)}, pieces = {image: [(x, y, pattern)]}, count = patterns of 16 x 16."""

    def __init__(self, bank0, area3):
        self.images, self.places, self.pieces, self.count = [], {}, [], 0
        seen = {}
        for area, bank, at, w, h, kind in kind_list():
            src = bank0 if bank == 0 else area3.get(area)
            if src is None:
                continue
            a = at - PAGED
            c = classes(src[a:a + 2 * w * h], w, h, kind)
            ys, xs = c.any(1).nonzero()[0], c.any(0).nonzero()[0]
            x0, y0 = int(xs[0]) & ~1, int(ys[0])
            dots = c[y0:int(ys[-1]) + 1, x0:int(xs[-1]) + 1]
            key = (kind, dots.shape, dots.tobytes())
            if key not in seen:
                seen[key] = len(self.images)
                self.images.append((kind, '%s-%d-%04X' % (kind, area, at), dots))
            self.places[area, bank, at] = (seen[key], x0 - 2, y0 - 2, h)
        store = {}
        for kind, name, dots in self.images:
            got = []
            for y in range(0, dots.shape[0], 16):
                for x in range(0, dots.shape[1], 16):
                    p = dots[y:y + 16, x:x + 16]
                    if p.any():
                        # a kind's patterns are its own, so that painting one figure leaves the others
                        got.append((x, y, store.setdefault((KINDS[kind][:2], p.shape, p.tobytes()), len(store))))
            self.pieces.append(got)
        self.count = len(store)

    def nibbles(self, n, outlines=False):
        """Image n as palette entries."""
        import numpy as np
        kind, _, dots = self.images[n]
        _, e, _, outline = KINDS[kind]
        return np.array([0, LINE, e, OUTLINE if outlines or outline != CLEAR else 0], np.uint8)[dots]


def patterns(art, painted, outlines=False):
    """The pattern pages' bytes. painted: {image: array of entries} in place of the default ones."""
    import numpy as np
    out = np.zeros((art.count, 16, 16), np.uint8)
    for n in range(len(art.images)):
        z = painted.get(n)
        if z is None:
            z = art.nibbles(n, outlines)
        for x, y, p in art.pieces[n]:
            q = z[y:y + 16, x:x + 16]
            out[p, :q.shape[0], :q.shape[1]] = q
    return (out[:, :, 0::2] << 4 | out[:, :, 1::2]).astype(np.uint8).tobytes()


def shot_patterns(bank1):
    """18 fixed patterns: own shot, enemies' shot, homing shot in 16 directions, from the game's pictures (bank 1), with a
    line round each."""
    import numpy as np
    base = S('local.shots.pictures') - PAGED
    word = lambda a: bank1[a] | bank1[a + 1] << 8       # noqa: E731
    out = []

    def one(at, rows, wide, entry):
        a = at - PAGED
        ink = np.zeros((16, 16), bool)
        for y in range(rows):
            bits = np.unpackbits(np.frombuffer(bank1[a + wide * y:a + wide * y + wide], np.uint8))
            ink[1 + y, 1:1 + len(bits)] = bits[:15]
        z = np.zeros((16, 16), np.uint8)
        z[four(ink)] = LINE
        z[ink] = entry
        out.append((z[:, 0::2] << 4 | z[:, 1::2]).astype(np.uint8).tobytes())
    one(word(base), 2, 1, SHOTS['own_shot'][0])
    one(word(base + 8), 4, 2, SHOTS['enemy_shot'][0])
    for d in range(16):
        one(word(base + 16) + 64 * d, 8, 2, SHOTS['homing'][0])
    return b''.join(out)


# ---------------------------------------------------------------------------------------------------- the tables page
# the original's plotter: T with the memory's waits and R, by width in bytes: (T, T a row, R, R a row) masked, then OR only;
# and of putting the ground back under it (games/swiv.md, Pace plan)
PLOT_T = {0: [(700, 93, 71, 16), (698, 136.8, 70, 23), (696, 181.4, 68, 30), (673, 223.2, 64, 37)],
          1: [(700, 95, 73, 17), (672, 133, 72, 23), (672, 170, 70, 29), (672, 205.2, 66, 35)]}
BACK_T = [(345, 85, 40, 9), (340, 99, 38, 11), (325, 117, 36, 13), (304, 136, 33, 15)]
HOOK_T = 0                                      # what a plot's hook spends outside its own count of lines, T


def tables(art, g3, g2):
    s = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
    base = s['INDEX']
    page = bytearray(0x2000)                    # not-address: one 8K page
    ends = s['IMAGES'] - base + 2 * len(art.images)
    records = []
    for n, (kind, _, dots) in enumerate(art.images):
        records.append(ends)
        rec = bytes((len(art.pieces[n]), KINDS[kind][0] << 4))
        for x, y, p in art.pieces[n]:
            pg, at = divmod(128 * p, 0x2000)    # not-address: a page's size
            rec += bytes((x, y, PAT_PAGE + pg)) + zt.w16(hwaddr.SCREEN + at)
        page[ends:ends + len(rec)] = rec
        ends += len(rec)
    for n, r in enumerate(records):
        page[s['IMAGES'] - base + 2 * n:s['IMAGES'] - base + 2 * n + 2] = zt.w16(base + r)
    lists = {}
    for (area, bank, at), (n, x, y, h) in sorted(art.places.items()):
        lists.setdefault((area, (at >> 8) & 63), []).append(bytes((at & 255, n, x & 255, y & 255, h)))
    for (area, hi), rec in lists.items():
        page[128 * area + 2 * hi:128 * area + 2 * hi + 2] = zt.w16(base + ends)
        rec = b''.join(rec) + b'\xFF'
        page[ends:ends + len(rec)] = rec
        ends += len(rec)
    if ends > len(page):
        raise ValueError('the tables take %d bytes' % ends)
    for way in (0, 1):
        for w in range(4):
            t, th, r, rh = PLOT_T[way][w]
            bt, bh, br, brh = BACK_T[w]
            at = s['COST'] - base + 64 * way + 16 * w
            page[at:at + 9] = zt.w16(round((t - HOOK_T) / 4)) + bytes((round(th / 4), r & 127, rh, round(bt / 4), round(bh / 4), br, brh))
    page[s['GROUND3'] - base:s['GROUND3'] - base + 16] = g3
    page[s['GROUND2'] - base:s['GROUND2'] - base + 16] = g2
    page[s['PAPERS'] - base:s['PAPERS'] - base + 32] = b''.join(next2(ULA(c)) for c in range(16))
    return bytes(page)


class Patch:
    name = 'SWIV: every figure and shot as hardware sprites'
    uses_printer_buffer = False
    keep_printer_buffer = True                  # the entries behind the tail lie in it
    hook_page_data = b''
    setup_call = 0xD000                         # not-address: the loader stub's own setup origin, outside game memory
    max_tail = 0x70
    altrom = None

    def __init__(self, tapes=(), cmap=None, outlines=False, hooks=True):
        self.hooks, self.outlines, self.cmap = hooks, outlines, cmap or {}
        self.sites, self.extra_banks, self.stub_extra = [], {}, b''
        if not hooks:
            self.setup_call = None
            return
        self.tapes = tapes
        self.prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in self.prof['syms'].items()}
        self.code = {k: bytes.fromhex(self.prof[k]) for k in ('stub1', 'stub2', 'page', 'setup')}
        self.blocks = tape_blocks(tapes)
        for name, sym in SITES.items():
            if name == 'local.tape.load' and not self.blocks:
                continue                        # without the tape's blocks the game asks for its tape, as it always did
            self.sites.append((S(name), bytes.fromhex(T.sites[name]['bytes'])[:3], b'\xC3' + zt.w16(self.syms[sym]),
                               T.sites[name].get('bank')))

    def art(self, banks, sp):
        areas = {n: {} for n in (1, 2)}
        if self.blocks:
            areas.update({3: self.blocks, 4: self.blocks})
        return Art(bytes(banks[0]), {n: area_pictures(banks, sp, n, b) for n, b in areas.items()})

    def data_banks(self, art):
        """{bank: bytes} of everything a paint file may change (patterns, tables), and the palette's bytes."""
        pal, g3, g2 = palettes(self.outlines)
        painted = {}
        if self.cmap:
            painted, pal, g3, g2 = paint(art, self.cmap, self.outlines, pal, g3, g2)
        store = patterns(art, painted, self.outlines)
        room = 0x2000 * PAT_PAGES               # not-address: pages of 8K
        if len(store) > room:
            raise ValueError('%d patterns, room for %d' % (art.count, room // 128))
        store = store.ljust(room, b'\0')
        return {PAT_PAGE // 2 + k: store[BANK * k:BANK * k + BANK] for k in range(PAT_PAGES // 2)}, tables(art, g3, g2), \
            b''.join(next2(c) for c in pal)

    def fill(self, banks, sp):
        art = self.art(banks, sp)
        pats, table, pal = self.data_banks(art)
        self.extra_banks = dict(pats)
        self.extra_banks[CODE_PAGE // 2] = self.code['page'].ljust(0x2000, b'\0') + table       # not-address: page size
        self.extra_banks[FIX_PAGE // 2] = bytes(0x2000) + shot_patterns(bytes(banks[1])).ljust(0x2000, b'\0')   # not-address: page size
        if self.blocks:
            for k, src in enumerate(({}, self.blocks)):
                for i, b in enumerate((4, 6)):
                    data = bytearray(banks[b])
                    data[:len(src.get(b, b''))] = src.get(b, b'')
                    self.extra_banks[TAPE_PAGE // 2 + 2 * k + i] = bytes(data)
        setup = bytearray(self.code['setup'])
        at = self.syms['stub1_img'] - self.setup_call
        setup[at:at + len(self.code['stub1'])] = self.code['stub1']
        at = self.syms['palette'] - self.setup_call
        setup[at:at + len(pal)] = pal
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        bad = [c for c in T.check(snap) if c[0] != 'machine']       # (the converter's snapshot has no machine name)
        if bad or not snap.is128:
            raise ValueError('Not the supported SWIV snapshot: %s' % (bad[:3],))
        if not self.hooks:
            return
        if any(hashlib.md5(bytes(snap.banks[b])[:n]).hexdigest() != load_profile()['blocks'][str(b)] for b, n in TAPE_BLOCKS.items()):
            raise ValueError('the snapshot does not hold the blocks of areas 1 and 2')
        self.fill(snap.banks, snap.sp)
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new, bank in self.sites:
            b = 5 if a < 2 * BANK else 2 if a < 3 * BANK else bank
            at = a % BANK
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        at = self.syms['stub2'] % BANK
        banks[5][at:at + len(self.code['stub2'])] = self.code['stub2']
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


class PlainPatch(Patch):
    name = 'SWIV plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


def build(source, destination, tapes=(), **how):
    p = Patch(tapes, **how)
    zt.convert(str(source), str(destination), TAIL_ADDR, True, quiet=True, patch=p, keep_printer_buffer=True)
    return p


def paint(art, cmap, outlines, pal, g3, g2):
    raise NotImplementedError


scenery_map = scenerypaint.ula_map              # the rows' colours are the screen's own cells

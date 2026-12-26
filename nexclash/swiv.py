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
BLACK, DARK, WHITE, ORANGE = 0, rgb(5, 5, 5), rgb(7, 7, 7), rgb(7, 4, 0)
RED, PINK, BLUE, VIOLET = rgb(7, 1, 5), rgb(7, 4, 6), rgb(3, 4, 7), rgb(5, 3, 7)
BROWN, STONE, OLIVE = rgb(5, 3, 1), rgb(5, 5, 4), rgb(4, 5, 1)
CLEAR = -1                                      # an outline that is not shown: its dots are see-through in the patterns
GROUND = -2                                     # the ground's colour, from the game's own list of strips
# kind -> (palette, entry of the inside, inside, outline)
KINDS = {
    'player': (0, 2, GROUND, DARK), 'player2': (1, 2, GROUND, DARK), 'player2_gun': (1, 2, GROUND, DARK),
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
    """-> ([256 colours], GROUND2): the sprites' palette and which inside entries follow the ground (1, 2: under which player)."""
    pal, g2 = [0] * 256, bytearray(16)
    for kind, (p, e, inside, outline) in KINDS.items():
        pal[16 * p + LINE] = BLACK
        who = 2 if p == 1 else 1
        if inside == GROUND:
            g2[p], inside = who, ULA(14)
        pal[16 * p + e] = inside
        pal[16 * p + OUTLINE] = OUTLINE_ON[None] if outline == CLEAR else outline
    for e, inside, line in SHOTS.values():
        pal[16 * SHOT_PALETTE + LINE], pal[16 * SHOT_PALETTE + e], pal[16 * SHOT_PALETTE + OUTLINE] = line, inside, WHITE
    return pal, bytes(g2)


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
HOOK_T = 250                                    # what a plot's hook spends outside its own count of lines, T


MARK = 0x3FFF                                   # not-address: a tables page's last byte in its bank: 1 = the build with outlines on


def tables(art, g2, outlines=False):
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
    if ends >= len(page):
        raise ValueError('the tables take %d bytes' % ends)
    for way in (0, 1):
        for w in range(4):
            t, th, r, rh = PLOT_T[way][w]
            bt, bh, br, brh = BACK_T[w]
            at = s['COST'] - base + 64 * way + 16 * w
            page[at:at + 9] = zt.w16(round((t - HOOK_T) / 4)) + bytes((round(th / 4), r & 127, rh, round(bt / 4), round(bh / 4), br, brh))
    page[s['GROUND2'] - base:s['GROUND2'] - base + 16] = g2
    page[s['PAPERS'] - base:s['PAPERS'] - base + 32] = b''.join(next2(ULA(c)) for c in range(16))
    page[-1] = int(outlines)                    # MARK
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
        pal, g2 = palettes(self.outlines)
        painted = {}
        if self.cmap:
            painted, pal, g2 = paint(art, self.cmap, self.outlines, pal, g2)
        store = patterns(art, painted, self.outlines)
        room = 0x2000 * PAT_PAGES               # not-address: pages of 8K
        if len(store) > room:
            raise ValueError('%d patterns, room for %d' % (art.count, room // 128))
        store = store.ljust(room, b'\0')
        return {PAT_PAGE // 2 + k: store[BANK * k:BANK * k + BANK] for k in range(PAT_PAGES // 2)}, tables(art, g2, self.outlines), \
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


# ---------------------------------------------------------------------------------------------------- painting
RECOLOUR = {'game': 'SWIV', 'output': '{stem}_painted.nex', 'colours': '{stem}_painted_colours.json', 'clear': True, 'palette': True,
            'note': 'every dot of every figure and of its outline, 1 dot round the drawing, takes any of the 15 colours of its '
                    'palette; "palette": {"16 x palette + entry": RRRGGGBBB} changes a colour for all figures of that palette'}
KEYS = 'image-row-8-dots-1'


def paint(art, cmap, outlines, pal, g2):
    """A colour map -> ({image: painted entries}, palette, GROUND2). Keys: IMAGE:ROW:8 DOTS (Art.images' names) ->
    [check, 0, 8 entries (0 the default), mask of dots made see-through]; "palette": {index: colour}. An entry of the palette
    given here no longer follows the ground."""
    names = {name: n for n, (_, name, _) in enumerate(art.images)}
    out, pal, g2 = {}, list(pal), bytearray(g2)
    for key, e in cmap.items():
        if key == 'palette':
            for i, c in e.items():
                i = int(i)
                if not (0 <= i < 256 and i & 15 and 0 <= int(c) < 512):
                    raise ValueError('palette entry %s: %s is no colour' % (i, c))
                pal[i] = int(c)
                if i & 15 == 2:
                    g2[i >> 4] = 0
            continue
        name, row, col = key.rsplit(':', 2)
        if name not in names:
            raise ValueError('paint entry %s is no figure of this build' % key)
        n, row, col = names[name], int(row), int(col)
        z = out.setdefault(n, art.nibbles(n, outlines).copy())
        if not (0 <= row < z.shape[0] and 0 <= 8 * col < z.shape[1]) or e[0] != check(art, n, row, col):
            raise ValueError('paint entry %s was made for another picture' % key)
        clear = e[3] if len(e) > 3 else 0
        for bit, v in enumerate(e[2]):
            x = 8 * col + bit
            if x < z.shape[1]:
                if clear & (0x80 >> bit):
                    z[row, x] = 0
                elif v:
                    z[row, x] = v
    return out, pal, bytes(g2)


def check(art, n, row, col):
    """A byte that tells whether a map's key means the same 8 dots: from the drawing, not from its colours."""
    v = 0
    for d in art.images[n][2][row, 8 * col:8 * col + 8]:
        v = (v * 5 + int(d) + 1) & 255
    return v


def _peek_banks(peek):
    """The 128K's banks of a build or a snapshot, as peek(bank, offset) shows them."""
    return [bytes(peek(b, a) for a in range(BANK)) for b in range(8)]


def nex_peek(nex):
    from . import recolour as rc
    banks = rc.banks(nex)
    return lambda b, a: banks[b][a]


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity). The pictures come from banks 0, 1, 4 and 6."""
    h = hashlib.md5()
    for b in (0, 4, 6):
        h.update(bytes(peek(b, a) for a in range(TAPE_BLOCKS.get(b, BANK))))
    geometry = hashlib.md5(json.dumps(load_profile()['pictures']).encode()).hexdigest()
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': KEYS, 'inputs': h.hexdigest(), 'geometry': geometry}


def _original(nex_banks):
    """The snapshot's 8 banks from a build's: the hook sites and the entries behind the tail put back."""
    banks = {b: bytearray(nex_banks[b]) for b in range(8)}
    for name in SITES:
        a, old = S(name), bytes.fromhex(T.sites[name]['bytes'])[:3]
        b = 5 if a < 2 * BANK else 2 if a < 3 * BANK else T.sites[name]['bank']
        banks[b][a % BANK:a % BANK + 3] = old
    return banks


def _from_nex(nex, cmap, outlines=False):
    """(the build's banks, the patch that gives them with cmap and without its data banks' code)."""
    from . import recolour as rc
    banks = rc.banks(nex)
    p = Patch(cmap=cmap, outlines=outlines)
    code = banks.get(CODE_PAGE // 2, b'')
    if code[:len(p.code['page'])] != p.code['page']:
        raise ValueError('not a SWIV sprite build of this version')
    was = _original(banks)
    if TAPE_PAGE // 2 + 2 in banks:
        p.blocks = {b: bytes(banks[TAPE_PAGE // 2 + 2 + i][:n]) for i, (b, n) in enumerate(TAPE_BLOCKS.items())}
        for i, b in enumerate(TAPE_BLOCKS):
            was[b] = bytearray(banks[TAPE_PAGE // 2 + i])
    return banks, p, was


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info): the pattern pages, the tables page and the palette in the stub's setup
    data change, no code. ValueError for any .nex that is not this build."""
    from . import recolour as rc
    banks, p, was = _from_nex(nex, cmap)
    outlines = banks[TABLE_PAGE // 2][MARK] == 1
    p.outlines = outlines
    art = p.art(was, TAIL_ADDR + 0x4000)        # not-address: any stack in RAM the picture maker leaves alone
    pats, table, pal = p.data_banks(art)
    new = dict(pats)
    new[CODE_PAGE // 2] = banks[CODE_PAGE // 2][:0x2000] + table      # not-address: page size
    stub = bytearray(banks[zt.STUB_BANK])
    at = 0x1000 + p.syms['palette'] - p.setup_call       # not-address: the setup's place in the stub's bank
    stub[at:at + len(pal)] = pal
    new[zt.STUB_BANK] = bytes(stub)
    out, changed = rc.splice(nex, new)
    return out, {'banks changed': changed, 'figures painted': len({k.rsplit(':', 2)[0] for k in cmap if k != 'palette'})}


scenery_map = scenerypaint.ula_map              # the rows' colours are the screen's own cells


# ----------------------------------------------------------------------------------------------------------- verify
# The recording runs the ORIGINAL. At every hooked site the original's instructions and the patched code run from the same state
# (registers, all 8 banks) and are compared where both leave the routine: every bank but the bytes the design changes, R, SP,
# the interrupt state and the paging. What a figure looks like comes from the picture the original plots, dot by dot.
import collections

FRAME_T, LINE_T, LINES = 70908, 228, 311        # 128K timing
FAST = 6.5                                      # 28 MHz's real factor with the read wait states (hooklib.NextModel)
PLOT, SHOT, COPY, FADE, CLS, OVER, TAPE = (S(n) for n in SITES)
RESTORE, COPY_END = S('local.restore'), S('local.copy.done')
BUFFER = (0x8000, 0xB040)                       # not-address: the ring of lines and its clean copy (games/swiv.md)
LISTED = ('local.var.restore', 2), ('local.var.sp', 2)
VIEW_W = 192


class Mem:
    """The 64K a routine sees, through the Next's 8 slots: pages 0-15 are the game's banks, the rest the build's."""

    def __init__(self, banks, o7ffd, extra=None):
        self.pages = {}
        for b in range(8):
            v = bytearray(banks[b])
            self.pages[2 * b], self.pages[2 * b + 1] = v[:0x2000], v[0x2000:]        # not-address: page size
        if extra:
            self.pages.update(extra)
        self.rom = bytearray(0x2000)            # not-address: page size
        self.slots = [self.rom] * 2 + [self.pages[p] for p in (10, 11, 4, 5)] + [None, None]
        self.page(o7ffd)

    def page(self, v):
        self.o7ffd = v
        self.slots[0] = self.slots[1] = self.rom
        self.slots[6], self.slots[7] = self.pages[2 * (v & 7)], self.pages[2 * (v & 7) + 1]

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:                 # not-address: NextRegs
            self.slots[reg - 0x50] = self.rom if v == 0xFF else self.pages[v]

    def __getitem__(self, a):
        return self.slots[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        s = self.slots[a >> 13]
        if s is not self.rom:
            s[a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def bank(self, b):
        return bytes(self.pages[2 * b]) + bytes(self.pages[2 * b + 1])


class Model(hooklib.NextModel):
    """hooklib's Next with paging; what is on show lives on between the hooks."""

    def __init__(self, sim, st):
        super().__init__(sim, 0, t_line=LINE_T, lines=LINES, fast=FAST)
        self.st, self.real = st, st.real
        self.nr.update(st.nr)
        self.nr[7] = 0
        self.pattern, self.attrs, self.shown_now = st.pattern, st.attrs, None
        self.clip, self.t_attr = st.clip, []
        self.pal_at = 0

    def nextreg(self, reg, v):
        super().nextreg(reg, v)
        self.sim.memory.nextreg(reg, v)
        if reg == 0x40:                         # not-address: NextRegs from here on
            self.pal_at, self.second = v, None
        elif reg == 0x44:
            if self.second is None:
                self.second = v
            else:
                self.st.palette[self.pal_at] = self.second << 1 | v & 1
                self.pal_at, self.second = self.pal_at + 1 & 255, None
        elif reg == 0x1C and v & 2:
            self.st.clip_i = 0
        elif reg == 0x19:
            self.clip[self.st.clip_i & 3] = v
            self.st.clip_i += 1

    def _attr(self, n, k, v):
        super()._attr(n, k, v)
        self.t_attr[1:] = [self.now()]
        if len(self.t_attr) == 1:
            self.t_attr *= 2

    def write_port(self, regs, port, v, *args):
        if port & 0x8002 == 0:
            self.sim.memory.page(v)
        elif port & 255 == 0x5B:
            if self.shown_now is None:
                self.shown_now = set() if not self.nr.get(0x15, 0) & 1 else {
                    (a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}
            if self.pidx >> 7 in self.shown_now:
                self.c['upload into a pattern on show!'] += 1
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port & 255 != 0xFE:
            super().write_port(regs, port, v, *args)


class Ports:
    """The original's ports: only the paging counts."""

    def __init__(self, sim):
        self.sim = sim
        sim.set_tracer(self)

    def read_port(self, regs, port, *a):
        return 255

    def write_port(self, regs, port, v, *a):
        if port & 0x8002 == 0:
            self.sim.memory.page(v)


class State:
    """What persists between hooks: the build's own pages, the sprites, the palette, the clock."""

    def __init__(self, patch):
        self.patch = patch
        self.extra = {}
        for b, data in patch.extra_banks.items():
            self.extra[2 * b], self.extra[2 * b + 1] = bytearray(data[:0x2000]), bytearray(data[0x2000:])
        self.stub = bytearray(patch.code['stub1'])
        self.pattern, self.attrs = bytearray(BANK), [[0] * 5 for _ in range(128)]
        at = 2 * patch.syms['HALF'] * 128
        fix = self.extra[FIX_PAGE][:18 * 128]
        self.pattern[at:at + len(fix)] = fix
        self.nr, self.clip, self.clip_i, self.real = {0x15: 0}, [0, 255, 0, 191], 0, 0.0
        pal = patch.stub_extra[patch.syms['palette'] - patch.setup_call:][:512]
        self.palette = [pal[2 * i] << 1 | pal[2 * i + 1] & 1 for i in range(256)]
        self.t_last = None

    def v(self, name, n=1):
        at = self.patch.syms[name]
        return int.from_bytes(self.extra[CODE_PAGE][at:at + n], 'little')


def _machine(mem, regs, slot, next_=False):
    from .sk import _rw_simulator
    from skoolkit.simulator import Simulator
    from . import simpool
    return simpool.machine(_rw_simulator() if next_ else Simulator, mem, list(regs), 'swiv-' + slot)


def _go(sim, stop, sp, limit=3000000):
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    n = 0
    while n == 0 or R[24] != stop or (sp is not None and R[12] != sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('did not reach %04X (at %04X)' % (stop, R[24]))
    return n


def run_original(banks, o7ffd, regs, stop, sp=None):
    m = Mem(banks, o7ffd)
    s = _machine(m, regs, 'o')
    Ports(s)
    _go(s, stop, sp)
    return list(s.registers), m


def run_patched(patch, st, banks, o7ffd, regs, stop, sp=None):
    m = Mem(banks, o7ffd, st.extra)
    a = patch.syms['stub1'] - 2 * 0x2000 & 0x1FFF        # not-address: its place in page 10
    m.pages[10][a:a + len(st.stub)] = st.stub
    at = patch.syms['stub2'] & 0x1FFF
    m.pages[10][at:at + len(patch.code['stub2'])] = patch.code['stub2']
    if patch.syms['stub1'] >> 13 != 2 or patch.syms['stub2'] >> 13 != 2:
        raise ValueError('the entries are not in page 10')
    for site, old, new, bank in patch.sites:
        b = 5 if site < 2 * BANK else 2 if site < 3 * BANK else bank
        q = m.pages[2 * b + (site >> 13 & 1)]
        q[site & 0x1FFF:(site & 0x1FFF) + 3] = new
    s = _machine(m, regs, 'p', True)
    nm = Model(s, st)
    _go(s, stop, sp)
    st.stub[:] = m.pages[10][a:a + len(st.stub)]
    st.real, st.nr = nm.now(), {k: v for k, v in nm.nr.items() if k in (0x15,)}
    return list(s.registers), m, nm


def same_memory(patch, mo, mp, skip=()):
    """The places where the two runs leave the game's banks different: [(bank, address in it)]. The hooks' own bytes and the
    patched sites are the build's; skip: (bank, first, last)."""
    out = []
    own = [(5, patch.syms['stub1'] - BANK, patch.syms['stub1'] - BANK + len(patch.code['stub1'])),
           (5, patch.syms['stub2'] - BANK, patch.syms['stub2'] - BANK + len(patch.code['stub2']))]
    for site, old, new, bank in patch.sites:
        b = 5 if site < 2 * BANK else 2 if site < 3 * BANK else bank
        own.append((b, site % BANK, site % BANK + 3))
    for b in range(8):
        x, y = mo.bank(b), mp.bank(b)
        if x == y:
            continue
        x, y = bytearray(x), bytearray(y)
        for q, lo, hi in list(skip) + own:
            if q == b:
                x[lo:hi] = y[lo:hi]
        if x != y:
            out += [(b, i) for i in range(BANK) if x[i] != y[i]][:20]
    return out


class Truth:
    """The figures a pass of the original draws, from what its plotter is given, as the sprite layer has to show them."""

    def __init__(self, patch):
        self.patch, self.kinds = patch, {(a, b, at): k for a, b, at, w, h, k in kind_list()}
        self.items, self.cache, self.shots = [], {}, None

    def note(self, m, regs):
        """The original's plot from its registers -> 'figure', 'piece' or 'out of view'."""
        import numpy as np
        A, B, C, D, E, H, L = regs[0], regs[2], regs[3], regs[4], regs[5], regs[6], regs[7]
        if L >= B and L >= 0xC0 and L - B >= 0xBF:
            return 'out of view'
        bank, de, area = A & 7, D << 8 | E, m[S('local.var.area')]
        kind = self.kinds.get((area if bank else 0, bank, de)) if bank in (0, 3) else None
        src = m.bank(bank)
        raw = (src + src)[de % BANK:de % BANK + 2 * B * C]
        or_only = m[S('local.var.or_only')]
        key = (raw, B, C, kind, or_only)
        if key not in self.cache:
            d = np.frombuffer(raw, np.uint8).reshape(B, C, 2)
            ink = np.unpackbits(d[:, :, 1], axis=1).astype(bool)
            mask = ~np.unpackbits(d[:, :, 0], axis=1).astype(bool)
            self.cache[key] = (ink, (mask & (not or_only)) | ink)
        ink, cover = self.cache[key]
        self.items.append((kind, 8 * H - 32, 191 - L, ink, cover, (area if bank else 0, bank, de), B))
        return 'figure' if kind else 'piece'

    def layer(self):
        """-> (ink dots {(x, y)} the sprites must show as lines, dots they may cover, by the drawing order; drawings)."""
        import numpy as np
        H, W, M = 320, 320, 48                  # a margin round the view
        top = np.zeros((H, W), np.int16)        # 0 nothing, n + 1 the figure in front
        ink = np.zeros((H, W), bool)
        for n, (kind, x, y, i, c, _, _) in enumerate(self.items):
            ys, xs = slice(max(0, y + M), y + M + i.shape[0]), slice(x + M, x + M + i.shape[1])
            t, k = top[ys, xs], ink[ys, xs]
            i, c = i[-t.shape[0]:, :t.shape[1]], c[-t.shape[0]:, :t.shape[1]]
            if kind is None:
                t[c] = 0
                k[c] = False
            else:
                t[c] = n + 1
                k[c] = i[c]
        return top, ink, M


def sprite_dots(st, sprites=None):
    """The sprite layer as an array of palette entries (0 nothing), 48 dots of margin round the view, and the sprite in front."""
    import numpy as np
    out, who = np.zeros((352, 352), np.int16), np.full((352, 352), -1, np.int16)
    for n in range(128):
        a = st.attrs[n]
        if not a[3] & 0x80 or (sprites is not None and n not in sprites):
            continue
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        x, y = (x - 512 if x > 400 else x) - 32 + 48, (y - 512 if y > 400 else y) - 32 + 48
        at = (a[3] & 63) << 8 | (a[4] >> 6 & 1) << 7
        p = np.frombuffer(bytes(st.pattern[at:at + 128]), np.uint8).reshape(16, 8)
        z = np.stack((p >> 4, p & 15), 2).reshape(16, 16).astype(np.int16)
        if x < 0 or y < 0 or x > 336 or y > 336:
            continue
        q = out[y:y + 16, x:x + 16]
        z = z[:q.shape[0], :q.shape[1]]
        q[z > 0] = z[z > 0] + 16 * (a[2] >> 4)
        who[y:y + 16, x:x + 16][z > 0] = n
    return out, who


def ground_at(m, line):
    """The paper of the row of the picture in the buffer at a figure's line, from the game's strips (Python's own reading)."""
    lst, b = m[S('local.var.colour_list')] | m[S('local.var.colour_list') + 1] << 8, m[S('local.var.colour_row')]
    row = (203 - line & 255) >> 3
    at = lst - 2 if b == 0 or row < (192 - b) >> 3 else lst - 6
    strip = m[at] | m[at + 1] << 8 or S('local.colour.areas') + 32 * (m[S('local.var.area')] - 1)
    return m[strip + 12] >> 3 & 15


def shot_dots(m):
    """The shots of the three lists, from the game's own pictures: [(kind, {(x, y)} dots)], x and y in the view."""
    bank1, base = m.bank(1), S('local.shots.pictures') - PAGED
    word = lambda a: bank1[a] | bank1[a + 1] << 8       # noqa: E731
    out = []
    for name, table, rows, count, lst in (('own_shot', 0, 2, 'own_count', 'own'), ('enemy_shot', 8, 4, 'enemy_count', 'enemy'),
                                          ('homing', 16, 8, 'homing_count', 'homing')):
        a = S('local.shots.' + lst)
        for _ in range(m[S('local.shots.' + count)]):
            while m[a] == 255:
                a += 4
            x, y, d = m[a], m[a + 1], m[a + 2]
            a += 4
            at = word(base + table) - PAGED + (64 * (d & 15) if name == 'homing' else 0)
            wide = 1 if name == 'own_shot' else 2
            y = y - 256 if y > 223 else y
            dots = {(2 * x - 32 + 8 * c + k, y + r) for r in range(rows) for c in range(wide) for k in range(8)
                    if bank1[at + r * wide + c] & (0x80 >> k)}
            out.append((name, dots))
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0):
    """Replay the recording (the section's note). -> (Counter, examples[, states]); failure keys end in '!'."""
    import numpy as np
    from .rzx import trace
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    st, truth = State(patch), Truth(patch)
    frame, tsum = [0], collections.defaultdict(float)
    back = [0]                               # R of the ground not put back: owed by the hooks, taken by the original
    view = (2, BUFFER[0] - 2 * BANK, BUFFER[1] - 2 * BANK)
    a = S('local.var.restore') - 2 * BANK
    lists = (2, a, a + 2), (2, S('local.restore.list') - 2 * BANK, S('local.restore.list') - 2 * BANK + 4 * 48)
    sp_word = (2, S('local.var.sp') - 2 * BANK, S('local.var.sp') - 2 * BANK + 2)

    def on_frame_end(sim):
        frame[0] += 1
        if progress and frame[0] % 1000 == 0:
            progress(start + frame[0], c)

    def fail(key, detail=()):
        c[key + '!'] += 1
        if len(ex[key]) < 5:
            ex[key].append((start + frame[0],) + tuple(detail))

    def on_pc(pc, sim):
        mem, R = sim.memory, list(sim.registers)
        banks, o7 = mem.banks, mem.o7ffd
        now = frame[0] * FRAME_T + R[25]
        if st.t_last is not None:
            st.real += max(0, now - st.t_last)
        st.t_last = now
        ret, sp = mem[R[12]] | mem[(R[12] + 1) & 0xFFFF] << 8, (R[12] + 2) & 0xFFFF
        kind = NAMES[pc]
        if collect and sum(1 for x in states if x[0] == pc) < collect and (pc != PLOT or len(truth.items) in (0, 3)):
            states.append((pc, R, [bytes(b) for b in banks], o7, snapshot(st), list(truth.items)))
        got = event(patch, st, truth, pc, R, banks, o7, ret, sp, fail, c, ex, back, (view, lists, sp_word))
        c['hooks run'] += 1
        c[kind] += 1
        tsum[kind] += got[0]
        st.t_last = now + got[1]                # the original's own time of the routine is not counted again

    inner = collections.Counter()
    pcs = set(NAMES) | set(INTERIORS)
    frames, err = trace(str(rzx_path), pcs, lambda pc, sim: on_pc(pc, sim) if pc in NAMES else inner.update((pc,)),
                        stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        fail('the recording lost sync', (str(err)[:160],))
    ex['real T of a hook at 3.5 MHz'].append({k: round(v / max(1, c[k])) for k, v in tsum.items()})
    for site, name in NAMES.items():            # the original's own next instructions inside a site run once for each entry
        for k in (1, 2):
            n = inner[site + k]
            if n and n != (c[name] if k in SEQUELS.get(site, ()) else 0):
                fail('jump into a hook', (hex(site + k), n, c[name]))
    c['figures or pieces left out'] = st.v('V_DROP')
    if st.v('V_DROP'):
        fail('a figure was left out')
    return (c, dict(ex), states) if collect else (c, dict(ex))


SEQUELS = {PLOT: (1, 2), FADE: (2,), OVER: (1, 2)}
NAMES = {PLOT: 'plots', SHOT: 'shots', COPY: 'copies', FADE: 'fades', CLS: 'clears', OVER: 'game over', TAPE: 'tape', RESTORE: 'restores'}


def snapshot(st):
    import copy
    q = copy.copy(st)
    q.extra = {k: bytearray(v) if k in (CODE_PAGE, TABLE_PAGE, CODE_PAGE + 2) else v for k, v in st.extra.items()}
    q.stub, q.pattern, q.attrs = bytearray(st.stub), bytearray(st.pattern), [list(a) for a in st.attrs]
    q.nr, q.clip, q.palette = dict(st.nr), list(st.clip), list(st.palette)
    return q


def event(patch, st, truth, pc, R, banks, o7, ret, sp, fail, c, ex, back, skips):
    """One site: original and patched code from the same state, compared. -> (real T of the hook, the original's T)."""
    import numpy as np
    view, lists, sp_word = skips
    if pc == RESTORE:                           # not patched: the R the hooks added for the figures it no longer has to take out
        ro, mo = run_original(banks, o7, R, ret, sp)
        c['ground put back'] += 1
        return 0, ro[25] - R[25]
    if pc in (FADE, OVER, CLS):
        stop, sp = pc + 3, None
    elif pc == COPY:
        stop, sp = COPY_END, R[12]
    else:
        stop = ret
    own = pc == TAPE
    ro = mo = None
    if not own:
        ro, mo = run_original(banks, o7, R, stop, sp)
    if pc == PLOT:
        what = truth.note(Mem(banks, o7), R)
        drawn = what != 'figure'
    t0 = st.real
    rp, mp, nm = run_patched(patch, st, banks, o7, R, stop, sp)
    for k, v in nm.c.items():
        if k.endswith('!'):
            fail(k[:-1], (NAMES[pc], v))
    t = nm.now() - t0
    if own:
        return t, 0
    skip = []
    if pc == PLOT and not drawn:
        skip = [view, *lists, sp_word]
    elif pc == SHOT:
        skip = [view]
    elif pc == COPY:
        skip = [sp_word]
    low = R[12] - 2 * BANK
    skip.append((2, low - 40, low))             # below the stack pointer
    bad = same_memory(patch, mo, mp, skip)
    if bad:
        fail('memory differs', (NAMES[pc], [(b, hex(i)) for b, i in bad[:4]]))
    c['bytes compared'] += 8 * BANK
    if pc in (FADE, OVER, CLS):
        regs = {FADE: (0, 2, 6, 7), OVER: (4, 5, 6, 7, 2, 3), CLS: (6, 7)}[pc]
    else:
        regs = ()
    if any(ro[i] != rp[i] for i in regs) or ro[12] != rp[12] or bool(ro[26]) != bool(rp[26]) or mo.o7ffd != mp.o7ffd or \
            nm.nr[7] != 0 or any(mp.slots[i] is not mp.rom for i in (0, 1)) or mp.slots[2] is not mp.pages[10] or \
            mp.slots[3] is not mp.pages[11]:
        fail('registers or paging differ', (NAMES[pc], [i for i in range(28) if ro[i] != rp[i]]))
    owed = 0
    if pc == PLOT and not drawn and R[0] & 0x80:
        owed = 1
    if pc in (PLOT, COPY) and ro[15] != rp[15]:
        fail('R differs', (NAMES[pc], ro[15] - rp[15] & 127, [hex(v) for v in R[:8]]))
    if pc == PLOT:
        c[what] += 1
    if pc == SHOT:
        first = st.v('V_PH') == 1
        extra = 0 if first else back[0]
        if (ro[15] + extra - rp[15]) & 127:
            fail('R differs', ('shots', ro[15] + extra - rp[15] & 127, first))
        c['first calls' if first else 'second calls'] += 1
        if first:
            truth.shots = shot_dots(Mem(banks, o7))
        else:
            back[0] = 0
            truth.items = []
    if pc == PLOT and owed:                     # the restore's R for this item, by the original's own routine
        back[0] += restore_r(banks, o7, R, mo)
    if pc == COPY:
        look(patch, st, truth, nm, Mem(banks, o7), fail, c)
        if truth.shots is None:
            truth.items = []
        truth.shots = None
    if pc == CLS and nm.nr.get(0x15, 1) & 1:
        fail('the emptied screen keeps the sprites')
    if pc in (FADE, OVER):
        window(st, nm, pc, R, fail, c, Mem(banks, o7))
    return t, ro[25] - R[25]


_RESTORE_R = {}


def restore_r(banks, o7, R, mo):
    """What the original's own routine fetches to put the ground back under the plot just made (its last list entry)."""
    a = S('local.var.restore')
    end = mo[a] | mo[a + 1] << 8
    rec = bytes(mo[end - 4 + k] for k in range(4))
    key = rec
    if key not in _RESTORE_R:
        got = []
        lst = S('local.restore.list')
        for body in (b'', rec):
            m = Mem([mo.bank(b) for b in range(8)], 1)
            for k, v in enumerate(body + b'\0\0'):
                m[lst + k] = v
            regs = list(R)
            regs[24], regs[12], regs[15] = RESTORE, R[12], 0
            m[R[12]], m[R[12] + 1] = 0, 0x5B    # not-address: any stop
            s = _machine(m, regs, 'r')
            Ports(s)
            s.registers[25] = 0
            n = _go(s, 0x5B00, None)
            got.append((n, s.registers[15], s.registers[25]))
        _RESTORE_R[key] = (got[1][1] - got[0][1]) & 127
    return _RESTORE_R[key]


def window(st, nm, pc, R, fail, c, m):
    """The fade and the end of the game: every row or column that is black already is outside the sprites' window."""
    on = nm.nr.get(0x15, 0) & 1
    x1, x2, y1, y2 = st.clip
    if pc == OVER:
        n = R[7] & 31                           # columns n.. and ..23 - n are black
        want = {x for x in range(24) if 23 - n < x < n}
        got = {x // 8 for x in range(192) if on and x1 <= x <= x2}
    else:
        a = R[0] - 256 if R[0] > 127 else R[0]
        down = m[S('local.var.fade_way')] == 6
        want = {y for y in range(24) if (y >= a if down else y < a + 7)}
        got = {y // 8 for y in range(192) if on and y1 <= y <= y2}
    if want != got:
        fail('the window does not follow the black', (NAMES[pc], sorted(want ^ got)[:6]))
    c['windows checked'] += 1


def look(patch, st, truth, nm, m, fail, c):
    """The sprites after a copy against the figures and shots of the pass."""
    import numpy as np
    lines = [nm.t_attr[0], nm.t_attr[1]] if nm.t_attr else []
    if lines and not all(191 <= t // LINE_T % LINES or t // LINE_T % LINES < 2 for t in lines):
        fail('sprites changed while the beam is in the picture', ([round(t // LINE_T % LINES) for t in lines],))
    top, ink, M = truth.layer()
    fig, _ = sprite_dots(st, None if truth.shots is None else set(range(st.v('V_NS') - len(truth.shots))))
    inside = np.zeros(fig.shape, bool)
    inside[M:M + 192, M:M + VIEW_W] = True
    H, W = top.shape
    F = fig[:H, :W]
    v = inside[:H, :W]
    owner = {n + 1: it for n, it in enumerate(truth.items)}
    # every ink dot in front is a line (an explosion's: its inside); every other dot shown lies on what the original covers or
    # beside it, in the palette of its kind
    bad = 0
    for n in np.unique(top[v]):
        if not n:
            continue
        kind, x, y, i, cov, ref, rows = owner[int(n)]
        p, e, _, _ = KINDS[kind]
        w = v & (top == n) & ink
        want = 16 * p + (e if kind == 'explosion' else LINE)
        if ref[1] == 3 and ref[2] <= STRAY < ref[2] + 2 * i.size // 8:
            c['figures with the stray byte'] += 1
            continue
        miss = w & (F != want)
        c['figure dots compared'] += int(w.sum())
        if miss.any():
            # the outline of a figure in front of this one may lie over it by one dot
            yy, xx = miss.nonzero()
            for y1, x1 in zip(yy.tolist(), xx.tolist()):
                f = int(F[y1, x1])
                near = top[max(0, y1 - 1):y1 + 2, max(0, x1 - 1):x1 + 2]
                if f and (near > n).any():
                    c['dots under the outline or edge of a figure in front'] += 1
                else:
                    bad += 1
    if bad:
        fail('a figure\'s lines are not in the sprites', (bad, len(truth.items)))
    reach = np.zeros(top.shape, bool)
    some = top > 0
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            reach |= np.roll(np.roll(some, dy, 0), dx, 1)
    stray = v & (F > 0) & ~reach
    if stray.any():
        fail('sprite dots where the original has no figure', (int(stray.sum()), [int(q) for q in np.argwhere(stray)[0]]))
    c['sprite dots compared'] += int((v & (F > 0)).sum())
    if truth.shots is not None:
        full, _ = sprite_dots(st)
        ents = {n: 16 * SHOT_PALETTE + e for n, (e, _, _) in SHOTS.items()}
        front = {}
        for name, dots in truth.shots:
            for x, y in dots:
                if 0 <= x < VIEW_W and 0 <= y < 192:
                    front[x, y] = ents[name]
        shot_line = 16 * SHOT_PALETTE + LINE
        for (x, y), want in front.items():
            got = int(full[y + M, x + M])
            if got != want and got != shot_line:
                fail('a shot is not in the sprites', (x, y, want, got))
                break
        c['shots compared'] += len(truth.shots)
        c['shot dots compared'] += len(front)
    n = sum(1 for a in st.attrs if a[3] & 0x80)
    if [bool(a[3] & 0x80) for a in st.attrs] != [k < st.v('V_NS') for k in range(128)]:
        fail('sprites on show are not the ones made', (n, st.v('V_NS')))
    c['most sprites on show'] = max(c['most sprites on show'], n)
    if not nm.nr.get(0x15, 0) & 1 or st.clip != [0, 191, 0, 191]:
        fail('the layer or its window is not on', (nm.nr.get(0x15), list(st.clip)))
    pal, g2 = palettes(patch.outlines)
    for p in range(16):
        want = pal[16 * p + 2]
        if g2[p]:
            want = ULA(ground_at(m, m[S('local.var.player' if g2[p] == 1 else 'local.var.jeep')]))
            c['ground colours checked'] += 1
        if st.palette[16 * p + 2] != want or st.palette[16 * p + 3:16 * p + 16] != pal[16 * p + 3:16 * p + 16]:
            fail('the palette is not the build\'s, the ground\'s colour in its entry', (p, st.palette[16 * p:16 * p + 4], want))
    c['colour cells checked'] += 24 * 24
    c['passes'] += 1


STRAY = 0xD5F3                                  # not-address: a byte of bank 3 the original itself overwrites (games/swiv.md)

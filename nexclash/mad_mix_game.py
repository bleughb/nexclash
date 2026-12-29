"""Mad Mix Game (Topo Soft, 1988, 128K) - engine 'mad_mix_game': every figure of the scrolling view as hardware sprites. Facts
and decisions: games/mad_mix_game.md; hooks: asm/mad_mix_game_hooks.asm; places: docs/sites/mad_mix_game.json (cards
patch.display-atomic-switch, patch.preserve-r).

The game queues its figures (0x91D0, at most 10) and its interrupt handler copies the whole view to the screen, then masks the
queue over it (0x945A). The build keeps all of that running: the plotter's AND E / OR D become AND A / OR A, so it writes back
what it read; one hook notes each figure as it is queued, one shows the queue's sprites in a burst just after the copy, one
hides them when the frame or the menu is drawn. The pictures come from the user's file, 62 figures of up to four 4-bit parts, all
in the sprite memory from the start: body in the figure type's one fixed colour, the game's own lines black.

verify() replays the recording on the original; at every figure queued, every update and every wipe it runs the original's code
and the build's from the same state: registers (R included), memory and time, then the picture: the build's screen with its
sprites against the screen the original has just drawn, pixel for pixel.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck
from . import recolour as rc

NAME = 'mad_mix_game'
T = sitetable.load(NAME)
S = T.site
NOTE, NOTE_END = S('local.queue.place'), S('local.queue.end') + 4       # not-address: its RET
QUEUE = S('local.queue.entry')
UPDATE = S('local.update')
PORT_ON, SHOW, AFTER, PORT_OFF = UPDATE + 5, UPDATE + 7, UPDATE + 10, UPDATE + 11       # not-address: places in it
IRQ, IRQ_EXIT = S('irq.handler'), S('local.irq.exit')
WIPES = (S('local.wipe.frame'), S('local.wipe.menu'))
COUNT, QX, QY = S('local.queue.count'), S('local.queue.x'), S('local.queue.y')
RECORDS, GTAB = S('figure.table'), S('gfx.table')
FRIGHT = S('local.fright')
VIEW_COLOUR, PLAYER_COLOUR = S('local.view.colour'), S('local.player.colour')
TAIL = S('start.tail')
BUFFER = S('buffer.base')
PORTS = (S('local.copy.port') + 2, PORT_ON, PORT_OFF)                  # not-address: the OUT after the LD A
MASKS = tuple(S('plotter.write') + 2 + 6 * k for k in range(6))        # not-address: the six AND E / OR D
SQUARE = S('local.square.colour')
SLOT1, SLOT1_N = 0x2000, 0x2000                      # not-address: MMU slot 1, the hook page's place
SIDE, INFO, REGBLOCK = 0x2400, 0x2800, 0x3F00        # not-address: places in the hook page (asm SIDE, INFO)
PADT, PADFIX = 0x2600, 0x2620                        # not-address: asm PADT, PADFIX
NOTE_T = 182                                         # not-address: T e_note takes
TURN = 26                                            # not-address: T of a turn of e_after's wait
# The wait that gives an update its original time back, measured on both codes: at 28 MHz the plotter is done 2871 T sooner for
# a whole figure and 227.6 T less for each row pair cut off; e_note took 182 T of that; an update's own hook time is 124 T. In the
# emulator (memory waits at 28 MHz, and the game's code meeting the beam elsewhere) an update still came 60 T and about 100 T a
# figure late, so the wait is that much shorter: no update misses the HALT the original makes.
CONTENTION = 104                                     # not-address: T a figure
PAD = [0] + [int(2871 - 227.6 * (12 - k) - NOTE_T - CONTENTION) // TURN for k in range(1, 13)]    # not-address: turns by row pairs
SENT_BY = 70908 + 17900 - 260                        # not-address: T from local.update to the view's first line
PAD_FIXED = -13                                      # not-address: turns an update starts with
HOOK_PAGE, PAT_BANK = 24, 13                         # not-address: Next page of the hooks, first bank of the patterns (two)
SETUP_ORG = 0xD000                                   # not-address: the loader stub's setup origin
LINE, PAGE_PARTS = 16, 64                            # not-address: bytes a picture and way in INFO; patterns a Next page
PART_TURNS = 12                                      # not-address: turns of the wait one part's pattern takes to send (256 T, more in the emulator)
PANEL = (0x90, 0xE0)                                 # not-address: a queued y here is the panel's (asm PANEL0, PANEL1)
CLIP = (32, 223, 16, 159)                            # not-address: the view
NPICS, W = 63, 24                                    # not-address: pictures (the 64th is blank), their size
TYPES = ('player', 'shot', 'ghost', 'scared ghost', 'pill eater', 'pill dropper', 'burst')
BODY = (0xB6, 0xFC, 0xE0, 0x1F, 0x1C, 0xE7, 0xFF)    # RRRGGGBB, one fixed colour a type
RING = 15                                            # not-address: the outline's palette place, bright white in every type
SPECTRUM = (0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF)       # palette places 3-15
TYPE_OF = tuple(next(t for t, r in ((0, range(26)), (1, (26,)), (2, range(27, 33)), (3, range(33, 37)), (4, range(37, 40)),
                                    (6, range(40, 45)), (5, range(45, 54)), (6, range(54, 57)), (0, range(57, 62)), (6, (62,)))
                     if n in r) for n in range(NPICS))
HUNTERS, SCARED = range(27, 33), 3                   # not-address: hunting ghosts' pictures; the frightened ones' type
CMP = hooklib.CMP_R                                  # every register, R included
DEAD = 80                                            # not-address: dead stack below SP at a compare point
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                # body: the figure's black lines; inside: its type's colour
                roles=dict(banks=(PAT_BANK, PAT_BANK + 1), body=2, inside=1, outline=RING),
                note='Key picture:row:byte (pictures 0-62 of the game\'s table, not mirrored; byte 0-2); nibbles index the type\'s 16 '
                     'colours: 1 its fixed colour, 2 black, 3-15 the Spectrum\'s.')
scenery_map = scenerypaint.ula_map
VIS_METHOD = ('every update, the 18 x 24 view cells of the build\'s screen against the view\'s one colour; cells checked = the cells the '
              'shown sprites\' opaque pixels lie in')


def is_mad_mix_game(snap):
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: from the game's own graphics
# ---------------------------------------------------------------------------------------------

def _rev(v, bits=24):
    return int(format(v, '0%db' % bits)[::-1], 2)


def picture(peek, n):
    """Picture n as the file draws it facing its first way -> (mask rows, graphic rows), 24 ints of 24 bits, bit 23 left. The
    game turns a picture round in place (flags bit 7: mirrored now, bit 6: upside down now)."""
    e = GTAB + 4 * n
    a, fl = peek(e) | peek(e + 1) << 8, peek(e + 2)
    rows = [[peek(a + 6 * y + 3 * p) << 16 | peek(a + 6 * y + 3 * p + 1) << 8 | peek(a + 6 * y + 3 * p + 2) for p in (0, 1)] for y in range(W)]
    if fl & 0x40:
        rows.reverse()
    if fl & 0x80:
        rows = [[_rev(v) for v in r] for r in rows]
    return [r[0] for r in rows], [r[1] for r in rows]


def _set(rows):
    return {(x, y) for y, r in enumerate(rows) for x in range(W) if r >> (W - 1 - x) & 1}


def art(peek, n):
    """-> (black, body, halo, ring): the picture's ink; the plain pixels its lines close in; the plain pixels its mask clears
    outside them (the light surround that keeps the original's figures off the black pattern of the floor); the build's outline in
    its place, 1 pixel, up, down, left and right only. A picture with no body (the shot: four dots) shows its ink in the type's
    colour in a black line of its own."""
    mk, gr = picture(peek, n)
    ink = _set(gr)
    clear = {(x, y) for x in range(W) for y in range(W)} - _set(mk) - ink
    seen, todo = set(), [(-1, -1)]
    while todo:
        p = todo.pop()
        if p in seen or p in ink or not (-1 <= p[0] <= W and -1 <= p[1] <= W):
            continue
        seen.add(p)
        todo += [(p[0] + dx, p[1] + dy) for dx, dy in figoutline.NEAR4]
    body, halo = clear - seen, clear & seen
    if not body:
        body, ink = ink, figoutline.outline(ink)
        halo = halo - ink
    return ink, body, halo, figoutline.outline(ink | body)


def parts(peek):
    """The 16 x 16 parts of every picture -> [[(x, y)]] a picture: its box, outline and all, cut from its left top."""
    out = []
    for n in range(NPICS):
        ink, body, _h, ring = art(peek, n)
        px = ink | body | ring
        x0, y0 = min(p[0] for p in px), min(p[1] for p in px)
        out.append(sorted({(x0 + 16 * ((x - x0) // 16), y0 + 16 * ((y - y0) // 16)) for x, y in px}, key=lambda p: (p[1], p[0])))
    return out


def patterns(peek, cmap=None, outline=True, layout=None):
    """The 4-bit patterns, 128 bytes each, picture by picture: 1 the type's colour, 2 black, RING the outline; a colour map
    replaces pixels of the figure itself."""
    data = bytearray()
    ent = rc.entries(cmap or {})
    for n, cut in enumerate(parts(peek)):
        ink, body, _h, ring = art(peek, n)
        _mk, gr = picture(peek, n)
        px = {p: 2 for p in ink}
        px.update({p: 1 for p in body})
        for (x, y) in list(px):
            e = ent.get('%d:%d:%d' % (n, y, x // 8))
            if e and e[0] == gr[y] >> (16 - 8 * (x // 8)) & 255:
                px[(x, y)] = e[2][x & 7] or px[(x, y)]
                if len(e) > 3 and e[3] & (0x80 >> (x & 7)):
                    px[(x, y)] = 0
        if outline:
            px.update({p: RING for p in ring})
        data += bytes(-len(data) % (128 * PAGE_PARTS) if len(data) // 128 % PAGE_PARTS + len(cut) > PAGE_PARTS else 0)
        if layout is not None:
            first = len(data) // 128
            layout['%s:%d' % (TYPES[TYPE_OF[n]], n)] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(cut)])
        for x0, y0 in cut:
            for y in range(16):
                for x in range(0, 16, 2):
                    data.append(px.get((x0 + x, y0 + y), 0) << 4 | px.get((x0 + x + 1, y0 + y), 0))
    return bytes(data).ljust(2 * hwaddr.BANK_SIZE, b'\0')


def info(peek):
    """The hook page's table: 64 pictures x (as the file's first way, mirrored) x 16 bytes: parts (bit 7: a hunting ghost),
    Next page and address of the first pattern, palette offset and mirror, x and y to add for each part, and the turns (less than 0) sending them takes from the
    wait. A mirrored picture lies 0, 4 or 6 pixels further left (its flags' low bits, the game's own shift)."""
    out, k = bytearray(64 * 2 * LINE), 0
    for n, cut in enumerate(parts(peek)):
        if k % PAGE_PARTS + len(cut) > PAGE_PARTS:   # a picture's patterns lie in one page
            k += -k % PAGE_PARTS
        left = peek(GTAB + 4 * n + 2) & 7
        for m in (0, 1):
            o = (2 * n + m) * LINE
            out[o:o + 5] = bytes((len(cut) | (0x80 if n in HUNTERS else 0), 2 * PAT_BANK + k // PAGE_PARTS)) + (128 * (k % PAGE_PARTS)).to_bytes(2, 'little') + \
                bytes((TYPE_OF[n] << 4 | (8 if m else 0),))
            for i, (x0, y0) in enumerate(cut):
                out[o + 5 + 2 * i:o + 7 + 2 * i] = bytes((32 + (W - 16 - x0 - left if m else x0), 48 + y0))
            out[o + 14:o + 16] = (-PART_TURNS * len(cut) & 0xFFFF).to_bytes(2, 'little')
        k += len(cut)
    return bytes(out)


def palette():
    """The 112 palette bytes the start-up sends."""
    return b''.join(bytes((0, b, 0)) + bytes(SPECTRUM) for b in BODY)


def _gfx(peek):
    """The pictures as the game holds them, facing their first way: what a build depends on."""
    d = hashlib.md5()
    for n in range(NPICS):
        for rows in picture(peek, n):
            d.update(b''.join(r.to_bytes(3, 'big') for r in rows))
        d.update(bytes((peek(GTAB + 4 * n + 2) & 7,)))
    return d.hexdigest()


GFX_MD5 = '35fb387435eea3e01f2a7384887b2a6d'


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

def _flat(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class Patch:
    name = 'Mad Mix Game figures -> hardware sprites (hook page at slot 1, every picture in the sprite memory)'
    uses_printer_buffer = False
    hook_page_data = b''
    max_tail = 0xFF                                  # not-address: the printer buffer from its second byte

    def __init__(self, prof=None, cmap=None, sprites=True, outline=True):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.sprites, self.outline = sprites, outline
        self.code = bytes.fromhex(h['rom'])
        if len(self.code) > SIDE - SLOT1:
            raise ValueError('the hook code runs into its tables')
        self.stub_extra = bytes.fromhex(h['setup']) if sprites else b''
        self.setup_call = SETUP_ORG if sprites else None
        self.cmap = cmap if cmap is not None else _load_map()
        self.tail_addr = TAIL
        self.extra_banks = {}
        self.page = b''
        if sprites:
            self.slot1 = (HOOK_PAGE, REGBLOCK)
        self.sites = [(a, b'\xD3\xFF', b'\xDB\xFF') for a in PORTS[:2 if sprites else 3]]
        if sprites:
            call = lambda a, old, e: (a, old, b'\xCD' + self.syms[e].to_bytes(2, 'little'))
            self.sites += [(a, b'\xA3\xB2', b'\xA7\xB7') for a in MASKS]
            self.sites += [call(NOTE, T.expected('local.queue.place')[:3], 'e_note'), call(SHOW, T.expected('local.update')[7:10], 'e_show'),
                           (AFTER, T.expected('local.update')[10:13], b'\xC3' + self.syms['e_after'].to_bytes(2, 'little')),
                           call(WIPES[0], T.expected('local.wipe.frame')[:3], 'e_hide'), call(WIPES[1], T.expected('local.wipe.menu')[:3], 'e_hide')]
            self.sites.append((SQUARE, T.expected('local.square.colour')[:3], b'\x3A' + VIEW_COLOUR.to_bytes(2, 'little')))

    def make(self, peek):
        """The hook page and the patterns from the game's memory."""
        page = bytearray(SLOT1_N)
        page[:len(self.code)] = self.code
        t = info(peek)
        page[INFO - SLOT1:INFO - SLOT1 + len(t)] = t
        for k, v in enumerate(PAD):
            page[PADT - SLOT1 + 2 * k:PADT - SLOT1 + 2 * k + 2] = (v & 0xFFFF).to_bytes(2, 'little')
        page[PADFIX - SLOT1:PADFIX - SLOT1 + 2] = (PAD_FIXED & 0xFFFF).to_bytes(2, 'little')
        self.page = bytes(page)
        self.pats = patterns(peek, self.cmap, self.outline)

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Mad Mix Game patch expects the 128K snapshot with bank 0 at 0xC000')
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Mad Mix Game dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        n = hwaddr.BANK_SIZE
        ram = bytearray(_flat(snap))
        peek = lambda a: ram[a - n]
        if _gfx(peek) != GFX_MD5:
            raise ValueError('the pictures are not the expected ones: %s' % _gfx(peek))
        if self.sprites:
            self.make(bytes(n).__add__(bytes(ram)).__getitem__)
            self.extra_banks = {HOOK_PAGE // 2: self.page + bytes(SLOT1_N),
                                PAT_BANK: self.pats[:hwaddr.BANK_SIZE], PAT_BANK + 1: self.pats[hwaddr.BANK_SIZE:]}
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def _load_map():
    from . import coloursheet as cs
    p = rc.build_colours_path(COLOURS)
    return cs.load(p) if os.path.exists(p) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to (the build leaves the game's pictures as they are)."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:row:byte v1', geometry=None, inputs={'graphics': _gfx(peek)})


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as patterns() lays them: 16 x 16 parts of each."""
    out = {}
    patterns(rc.nex_peek(nex), layout=out)
    return out


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the pattern banks change."""
    banks = rc.banks(nex)
    peek = rc.nex_peek(nex)
    if PAT_BANK not in banks or _gfx(peek) != GFX_MD5 or bytes(banks[HOOK_PAGE // 2][:len(load_profile()['hooks']['rom']) // 2]) != \
            bytes.fromhex(load_profile()['hooks']['rom']):
        raise ValueError('not a Mad Mix Game sprite build of this version')
    at = {}                                             # has it the outline (in any colour)? one outline dot of picture 0
    patterns(peek, layout=at)
    x, y = min(art(peek, 0)[3])
    ox, oy, p = next(q for q in next(iter(at.values()))[1] if 0 <= x - q[0] < 16 and 0 <= y - q[1] < 16)
    outline = banks[PAT_BANK][128 * p + 8 * (y - oy) + (x - ox) // 2] >> (0 if x - ox & 1 else 4) & 15 != 0
    new, n = patterns(peek, cmap, outline), hwaddr.BANK_SIZE
    out, changed = rc.splice(nex, {PAT_BANK: new[:n], PAT_BANK + 1: new[n:]})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The build as a machine
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it, with the sprite palette and the clip window."""

    def __init__(self, sim, **kw):
        self.clip, self.clipi, self.pal, self.pages, self.sent = [0, 255, 0, 191], 0, {}, None, None
        hooklib.NextModel.__init__(self, sim, t_line=228, lines=311, **kw)

    def nextreg(self, reg, v):
        if reg == 0x1C and v & 2:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = v
            self.clipi += 1
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        elif reg == hwaddr.NR_MMU0 and self.pages:       # (pattern bytes, the ROM): slot 0
            pats, rom = self.pages
            k = v - 2 * PAT_BANK
            self.sim.memory[:SLOT1] = rom[:SLOT1] if v == 0xFF else pats[k * SLOT1_N:(k + 1) * SLOT1_N]
            self.sent = self.now()
        hooklib.NextModel.nextreg(self, reg, v)


def _rom():
    from skoolkit import ROM128
    with open(ROM128[1], 'rb') as f:
        return bytearray(f.read())


class Next:
    cache = {}

    """What lasts from event to event on the build's side: the hook page, the sprites, their patterns, palette and clip window
    (made by the start-up routine itself)."""

    def __init__(self, patch):
        from .simpool import machine
        from .sk import _rw_simulator
        self.patch, self.sim_class = patch, _rw_simulator()
        self.rom = _rom()
        self.page = bytearray(patch.page)
        m = bytearray(0x10000)
        m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        sim = machine(self.sim_class, m, [0] * 29, 's', copy=False)
        nx = Model(sim)
        R = sim.registers
        R[12], R[24], n = 0xBFF0, SETUP_ORG, 0       # not-address: any stack
        while R[24] and n < 200000:                  # not-address: the pushed return address, 0
            sim.opcodes[sim.memory[R[24]]]()
            n += 1
        self.done = n < 200000 and nx.nr.get(0x15) == 1
        self.attrs, self.pattern, self.nr = nx.attrs, nx.pattern, nx.nr
        self.clip, self.pal = nx.clip, nx.pal

    def copy(self):
        q = copy.copy(self)
        q.page, q.attrs, q.nr, q.pattern = bytearray(self.page), [list(a) for a in self.attrs], dict(self.nr), bytearray(self.pattern)
        return q

    def shape(self, base):
        """A 4-bit pattern -> [(opaque, black, both mirrored)] 16 rows of 16 bits."""
        key = bytes(self.pattern[base:base + 128])
        if key not in self.cache:
            rows = []
            for y in range(16):
                op = bl = 0
                for x in range(16):
                    v = self.pattern[base + 8 * y + x // 2] >> (0 if x & 1 else 4) & 15
                    op, bl = op << 1 | (v > 0), bl << 1 | (v == 2)
                rows.append((op, bl, _rev(op, 16), _rev(bl, 16)))
            self.cache[key] = rows
        return self.cache[key]

    def layer(self):
        """-> (opaque rows, black rows, problems): 192 ints of 256 bits (bit 255 left), the higher sprite number in front, cut by the
        clip window."""
        op, bl, bad = [0] * 192, [0] * 192, []
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            if a[3] & 0x40 == 0 or a[4] & 0x80 == 0 or a[4] & 0x3F or a[2] & 6:
                bad.append('not a plain 4-bit sprite')
                continue
            x, y = (a[2] & 1) << 8 | a[0], a[1]
            sh = 256 - 16 - (x - 32)
            rows = self.shape((a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0))
            for k in range(16):
                yy = y - 32 + k
                if 0 <= yy < 192:
                    o, b = rows[k][2:] if a[2] & 8 else rows[k][:2]
                    o, b = (o << sh, b << sh) if sh >= 0 else (o >> -sh, b >> -sh)
                    bl[yy] = bl[yy] & ~o | b
                    op[yy] |= o
        x0, x1, y0, y1 = self.clip
        win = ((1 << (x1 - x0 + 1)) - 1) << (255 - x1)
        for y in range(192):
            w = win if y0 <= y <= y1 else 0
            op[y] &= w
            bl[y] &= w
        return op, bl, bad

    def shown(self):
        return [a for a in self.attrs if a[3] & 0x80]


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


ROW_AT = [hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) for y in range(192)]


def screen_rows(m):
    return [int.from_bytes(bytes(m[a:a + 32]), 'big') for a in ROW_AT]


def _run(sim, end, sp, limit=400000):                # not-address: instruction budget
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    n, low = 0, R[12]
    ops[m[R[24]]]()
    while R[24] != end or R[12] != sp:
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def both(ns, mem, R, end, sp, screen=None, speed=0):
    """The original and the build from one state to one place -> (failures, original memory, build memory, extra T). screen: the
    build's own screen bytes {address: value}."""
    from .simpool import machine
    f = []
    a = bytearray(mem)
    a[:0x4000] = ns.rom                              # not-address: the ROM's 16K
    so = machine(ns.sim_class, a, list(R), 'o', copy=False)
    if not _run(so, end, sp):
        return ['the original did not get there'], None, None, 0
    b = bytearray(mem)
    b[:SLOT1] = ns.rom[:SLOT1]
    b[SLOT1:SLOT1 + SLOT1_N] = ns.page
    for k, v in (screen or {}).items():
        b[k] = v
    for at, _old, new in ns.patch.sites:
        b[at:at + len(new)] = new
    sp_ = machine(ns.sim_class, b, list(R), 'p', copy=False)
    ns.nr[7] = speed
    nm = Model(sp_, speed=speed)
    nm.attrs, nm.pattern, nm.nr, nm.clip = ns.attrs, ns.pattern, ns.nr, ns.clip
    nm.pages = ns.patch.pats, ns.rom
    t0 = nm.now()
    try:
        if not _run(sp_, end, sp):
            return ['the build did not get there'], None, None, 0
    except Exception as e:                           # a model failure is a failure of the case
        return ['the build\'s code raised %s' % str(e)[:80]], None, None, 0
    extra = nm.now() - t0 - (so.registers[25] - R[25]) / (1, 2, 4, 8)[speed]
    ro, rp, om, pm = so.registers, sp_.registers, so.memory, sp_.memory
    d = [k for k in CMP if ro[k] != rp[k]]
    if d:
        f.append(('registers differ', d, [ro[k] for k in d], [rp[k] for k in d]))
    if nm.nr[7] & 3 != speed:
        f.append(('speed not given back', nm.nr[7]))
    if nm.nr.get(hwaddr.NR_MMU0, 0xFF) != 0xFF:
        f.append(('the pattern page left at slot 0',))
    ns.sent = nm.sent - t0 if nm.sent is not None else 0
    ns.page[:] = pm[SLOT1:SLOT1 + SLOT1_N]
    n = len(ns.patch.code)
    if ns.page[:n] != ns.patch.page[:n] or ns.page[PADT - SLOT1:] != ns.patch.page[PADT - SLOT1:]:
        f.append(('the hook page\'s code or tables changed',))
        ns.page[:] = ns.patch.page
    lo = hwaddr.ATTR + hwaddr.ATTR_SIZE
    if om[lo:] != pm[lo:]:
        own = set()
        for at, _old, new in ns.patch.sites:
            own.update(range(at, at + len(new)))
        w = [k for k in range(lo, 0x10000) if om[k] != pm[k] and k not in own and not 0 < (sp - k) & 0xFFFF <= DEAD]
        if w:
            f.append(('memory differs', len(w), ['%04X' % k for k in w[:4]]))
    return f, om, pm, extra


# ---------------------------------------------------------------------------------------------
# The picture an update must show
# ---------------------------------------------------------------------------------------------

class Shapes:
    """Every picture both ways as rows -1 to 24 of (black, body, halo, ring) ints of 26 bits (x -1 to 24), from the start state."""

    def __init__(self, peek, outline=True):
        self.left = [peek(GTAB + 4 * n + 2) & 7 for n in range(NPICS)]
        self.nparts = [len(p) for p in parts(peek)]
        self.rows = {}
        for n in range(NPICS):
            sets = art(peek, n)
            sets = sets if outline else (*sets[:3], ())
            r = [[sum(1 << (W - x) for x, y in s if y == yy) for s in sets] for yy in range(-1, W + 1)]
            self.rows[n, 0] = r
            self.rows[n, 1] = [[_rev(v, W + 2) for v in q] for q in r]


def expected(shapes, figs):
    """figs [(picture, mirrored, x, y, type)] in queue order, x and y as the game queues them -> (opaque, black, halo, ink) rows:
    halo = the pixels not to compare: the frontmost mark of the original is a figure's cleared surround, or it cuts the pixel off,
    or the shot's added outline lies there; ink = the pixels of the figures the original shows as ink (their black, and the shot's dots)."""
    op, bl, ha, ik = [0] * 192, [0] * 192, [0] * 192, [0] * 192
    x0, x1, y0, y1 = CLIP
    win = ((1 << (x1 - x0 + 1)) - 1) << (255 - x1)
    for n, mir, x, y, _t in figs:
        cell = ((1 << W) - 1) << (256 - W - (x & 0xF8))
        x -= shapes.left[n] if mir else 0
        sh = 255 - W - x
        y = (y + 16) & 255
        y -= 256 if y > 240 else 0                   # not-address: a figure coming in over the top
        for k, q in enumerate(shapes.rows[n, mir]):
            yy = y + k - 1
            if y0 <= yy <= y1:
                b, o, h, r = ((v << sh if sh >= 0 else v >> -sh) & win for v in q)
                # the original draws three bytes a row: it cuts what its shift moves out of them; an outline pixel it did not clear is
                # the build's own
                h = h & cell & ~r | (b | o) & ~cell | r & ~(h & cell)
                shot = TYPE_OF[n] == 1
                if shot:                             # its outline is the build's own: the original has no mark there
                    h |= b
                every = b | o | r
                bl[yy] = bl[yy] & ~every | b
                ik[yy] = ik[yy] & ~every | (o if shot else b)
                op[yy] |= every
                ha[yy] = ha[yy] & ~(every & ~h) | h
    return op, bl, ha, ik


def compare(orig, build, layer, want, c):
    """The original's screen rows against the build's with its sprites -> [failures]."""
    op, bl, bad = layer
    eop, ebl, ha, ik = want
    f = [(b,) for b in set(bad)]
    if op != eop:
        f.append(('sprite pixels differ from the queued figures', [y for y in range(192) if op[y] != eop[y]][:4]))
    elif bl != ebl:
        f.append(('black pixels differ from the queued figures', [y for y in range(192) if bl[y] != ebl[y]][:4]))
    for y in range(192):
        o, b = orig[y], build[y]
        if o != b or op[y]:
            w = ((op[y] & (ik[y] ^ o)) | (~op[y] & (b ^ o))) & ~ha[y]
            if w:
                f.append(('a pixel differs from the original\'s', y, 255 - (w.bit_length() - 1)))
                break
            c['figure pixels compared'] += (op[y] & ~ha[y]).bit_count()
            c['surround pixels left as scenery'] += (ha[y] & ~op[y] & (o ^ b)).bit_count()
    return f


def note_of(mem, R):
    """The figure at local.queue.place -> (record, picture, mirrored, x, y, type): the game's own values."""
    flags = R[6] << 8 | R[7]
    rec = ((R[8] << 8 | R[9]) - RECORDS) // 10       # not-address: a record's bytes
    n = (flags - 2 - GTAB) // 4
    return rec, n, mem[flags] >> 7, mem[QX], mem[QY], type_now(mem, n)


def type_now(mem, n):
    """The figure's type: its picture's, but a hunter's picture is a frightened ghost while the game's own flag says so: from
    behind it has one picture for both, and for the last 50 updates it shows both faces in turn."""
    if n in HUNTERS and mem[FRIGHT]:
        return SCARED
    return TYPE_OF[n]


def update(ns, shapes, mem, R, figs, over, c, speed=0):
    """One update from local.copy.call to the handler's exit, both machines -> (failures, original memory, new over)."""
    f, om, pm, extra = both(ns, mem, R, IRQ_EXIT, R[12] + 22, over, speed)      # not-address: ten pushed words and a CALL
    if om is None:
        return f, None, {}
    view = [q for q in figs if not PANEL[0] <= q[3] < PANEL[1]]
    if mem[VIEW_COLOUR] & 7 == mem[VIEW_COLOUR] >> 3 & 7:
        c['updates with the view in one colour, figures queued'] += bool(view)
        view = []                                    # nothing of the view can be seen: no sprite may be on
    else:
        f += compare(screen_rows(om), screen_rows(pm), ns.layer(), expected(shapes, view), c)
    if any(bytes(pm[ROW_AT[y] + 4:ROW_AT[y] + 28]) != bytes(mem[BUFFER + 32 * (y - 16):BUFFER + 32 * (y - 16) + 24]) for y in range(16, 160)):
        f.append('the build\'s screen is not the game\'s view buffer: a figure is on the ULA')
    types = [a[2] >> 4 for a in ns.shown()]
    if types != [t for n, _m, _x, _y, t in view for _k in range(shapes.nparts[n])]:
        f.append(('a figure in another type\'s colour', types))
    A, col = hwaddr.ATTR, mem[VIEW_COLOUR]
    diff = [k for k in range(hwaddr.ATTR_SIZE) if om[A + k] != pm[A + k]]
    square = {(row * 32 + x) for row in (10, 11) for x in (16, 17)}
    if any(k not in square or pm[A + k] != col for k in diff):
        f.append(('a cell\'s colour differs', diff[:4]))
    c['visible colour cells the original gives the player'] += len(diff)
    other = sum(1 for row in range(2, 20) for x in range(4, 28) if pm[A + row * 32 + x] != col)
    c['view cells still another colour'] += other
    if other:
        f.append(('a cell of the view holds a figure\'s colour', other))
    op = ns.layer()[0]
    for row in range(24):
        v = 0
        for k in range(8):
            v |= op[8 * row + k]
        c['visible colour cells checked'] += sum(1 for x in range(32) if v >> 8 * x & 255)
    new = {a: pm[a] for a in range(hwaddr.SCREEN, A + hwaddr.ATTR_SIZE) if pm[a] != om[a]}
    c['T extra (report)'] += int(extra)
    late = int(extra) + NOTE_T * len(figs)
    # the copy (68,140 T from local.update) ends in the next frame; the view's first line comes 17,900 T into it
    c['last pattern sent, T from the update (report)'] = max(c['last pattern sent, T from the update (report)'], int(ns.sent))
    if speed == 0 and ns.sent > SENT_BY:
        f.append(('patterns still sent when the beam reaches the view', int(ns.sent)))
    c['worst T extra an update (report)'] = max(c['worst T extra an update (report)'], late)
    c['updates more than 60 T late (report)'] += late > 60
    # the wait is set for the emulator's times (CONTENTION, PART_TURNS): up to 300 T a figure early here;
    # a figure cut at the view's side takes the original's plotter up to 216 T less; the lives cost more, when a life starts
    # and figures cut at the top or bottom save less than their patterns cost: with nothing left of the wait an update is that late
    turns = PAD_FIXED + sum(PAD[mem[RECORDS + 10 * k + 4]] - PART_TURNS * shapes.nparts[q[0]] for k, q in enumerate(figs))
    if speed == 0 and len(view) == len(figs) and not -400 - 300 * len(figs) <= late <= 300 + 216 * len(figs) + TURN * max(0, -turns):
        f.append(('an update does not take the original\'s time', late))
    return f, om, new


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

INTERIORS = {a + k: a for a in (NOTE, SHOW, *WIPES, SQUARE) for k in (1, 2)}     # AFTER's displaced XOR A and OUT run in the original
INTERIORS.update({a + 1: a for a in PORTS})      # the plotter's pairs are two one-byte instructions: no inside


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original; at every figure queued, every update and every wipe both codes from the same state; at
    every interrupt the screen the original shows against the build's (its own screen bytes and the sprites it has on).
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    ns = Next(patch)
    if not ns.done:
        c['the start-up routine did not finish!'] = 1
    if tuple(ns.clip) != CLIP or bytes(ns.pal.get(i, 256) & 255 for i in range(112)) != palette():
        c['clip window or palette not the ones designed!'] = 1
    st = dict(frame=0, shapes=None, figs={}, over={}, after=None, want=None, seen=None)

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def fails(kind, fl):
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def on_pc(pc, sim):
        if pc in INTERIORS:
            fail('jump into a patched instruction', (hex(pc),))
            return
        R = list(sim.registers)
        if pc == IRQ:
            return still(sim)
        mem = flat64(sim.memory)
        if st['shapes'] is None:
            st['shapes'] = Shapes(mem.__getitem__, patch.outline)
        if pc == NOTE:
            q = note_of(mem, R)
            st['figs'][q[0]] = q[1:]
            c['figures queued'] += 1
            c['figures: %s' % ('lives in the panel' if PANEL[0] <= q[4] < PANEL[1] else TYPES[q[5]])] += 1
            sp = R[12]
            fl, _om, _pm, extra = both(ns, mem, R, NOTE_END, sp + 8)          # not-address: four words popped
            c['T extra (report)'] += int(extra)
            c['T extra a figure queued (report)'] = max(c['T extra a figure queued (report)'], int(extra))
            fails('queue', fl)
        elif pc == UPDATE:
            figs = [st['figs'][k] for k in range(mem[COUNT])]
            if collect and len(states) < collect and c['updates'] % 60 == 59:
                states.append((R, bytes(mem), figs))
            c['updates'] += 1
            c['updates with %d sprites (report)' % (len(ns.shown()))] += 1
            fl, om, st['over'] = update(ns, st['shapes'], mem, R, figs, st['over'], c)
            fails('update', fl)
            if om is not None:
                st['after'] = bytes(om[hwaddr.SCREEN:hwaddr.ATTR + hwaddr.ATTR_SIZE])
                st['want'] = expected(st['shapes'], [q for q in figs if not PANEL[0] <= q[3] < PANEL[1]])
                st['seen'] = st['after']
        elif pc in WIPES:
            c['wipes'] += 1
            c['wipes with sprites on'] += bool(ns.shown())
            fl, _om, _pm, _t = both(ns, mem, R, pc + 3, R[12])
            fails('wipe', fl)
            if ns.shown():
                fail('sprites left shown on a wipe')

    def still(sim):
        """A frame's start, no update running: whatever the game has drawn since the last update, the sprites on must still be
        what the original shows there."""
        if not ns.shown():
            return
        now = bytes(sim.memory.memory[1][:hwaddr.ATTR + hwaddr.ATTR_SIZE - hwaddr.SCREEN])
        if now == st['seen']:
            return
        st['seen'] = now
        c['frames with something drawn over a shown view'] += 1
        for a in [a for a in st['over'] if now[a - hwaddr.SCREEN] != st['after'][a - hwaddr.SCREEN]]:
            del st['over'][a]
        o = bytes(hwaddr.SCREEN) + now
        b = bytearray(o)
        for a, v in st['over'].items():
            b[a] = v
        fails('between updates', compare(screen_rows(o), screen_rows(b), ns.layer(), st['want'], c))
        if all(v & 7 == v >> 3 & 7 for v in now[-hwaddr.ATTR_SIZE:]):
            fail('between updates: sprites shown over a screen in one colour')

    def frame_end(_sim):
        st['frame'] += 1
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)

    pcs = {NOTE, UPDATE, IRQ, *WIPES, *INTERIORS}
    c['frames'], err = RZ.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    if not c['updates'] or not c['figures queued'] or not c['figure pixels compared']:
        c['nothing verified!'] = 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture, both ways, at the view's edges, through the game's own queue routine
# ---------------------------------------------------------------------------------------------

BACK = S('local.irq.exit')                                 # any game address the queue routine's RET can go to
EDGE_E = (4, 5, 8, 15, 33, 64, 90, 107, 113, 115)    # not-address: x / 2, the queue takes 4 to 115
EDGE_D = (0, 2, 56, 120, 122, 130, 142, 234, 240, 254)      # not-address: y, 232 and up come in over the top
CENTRED = 13                                         # not-address: a picture of the player, only ever at the view's middle (x / 2 = 64): the
#                                                      game's shift for it is 8 pixels out at x MOD 8 = 6, which never comes
REFUSED = ((0, 3, 10, 3), (0, 3, 10, 116), (0, 3, 10, 200), (0, 3, 150, 40), (0, 64, 10, 40))      # A, B, D, E the queue refuses


def queued(ns, mem, R, calls, c, speed=0):
    """The queue filled by the game's own routine from (A, B, D, E) calls -> (failures, memory, figures taken)."""
    mem, f, figs = bytearray(mem), [], []
    mem[COUNT] = 0
    for a, b, d, e in calls:
        r = list(R)
        sp = (r[12] - 2) & 0xFFFF
        r[0], r[2], r[4], r[5], r[12], r[24] = a, b, d, e, sp, QUEUE
        mem[sp], mem[sp + 1] = BACK & 255, BACK >> 8
        n = mem[COUNT]
        fl, om, _pm, _t = both(ns, mem, r, BACK, sp + 2, speed=speed)
        f += fl
        if om is None:
            return f, mem, figs
        mem[hwaddr.SCREEN:] = om[hwaddr.SCREEN:]
        if mem[COUNT] > n:
            figs.append((b, a >> 7, 2 * e & 255, d & 0xFE, type_now(mem, b)))
        c['figures queued by the unit cases'] += 1
    return f, mem, figs


def unit_tests(patch, states, neg=False):
    """From captured updates: every picture both ways at the edges of the view, full queues, refused figures, the panel's lives, a
    view in one colour, both hide hooks with sprites on, at the four speeds. -> Counter, failures end in '!'."""
    c = collections.Counter()
    ns = Next(patch)
    cases = []
    todo = [(m << 7, n) for n in range(NPICS) for m in (0, 1)]
    for k in range(0, len(todo), 9):
        cases.append(('pictures', [(a, n, EDGE_D[(k + 3 * i) % 10], 64 if n == CENTRED else EDGE_E[(k // 9 + i) % 10])
                                   for i, (a, n) in enumerate(todo[k:k + 9])], None))
    cases.append(('full queue', [(0, 27 + i % 10, 8 * i, 8 + 9 * i) for i in range(11)], None))
    cases.append(('refused figures', list(REFUSED) + [(0, 3, 56, 64)], None))
    cases.append(('lives in the panel', [(0x20, 2, 154, 36), (0x20, 2, 154, 48), (0, 30, 60, 60), (0x20, 2, 154, 60)], None))
    cases.append(('empty queue', [], None))
    cases.append(('view in one colour', [(0, 27, 56, 64)], 0))
    cases += [('frightened ghosts', [(0, 31, 20, 30), (0, 27, 60, 80), (0, 33, 90, 40)], (f,)) for f in (1, 0)]
    for si, (R, mem, _figs) in enumerate(states[:2]):
        shapes = Shapes(states[0][1].__getitem__, patch.outline)
        for k, (label, calls, colour) in enumerate(cases):
            speed = hooklib.CLOCKS[(k + si) % 4]
            start = bytearray(mem)
            if isinstance(colour, tuple):
                start[FRIGHT] = colour[0]
            f, m, figs = queued(ns, start, R, calls, c, speed)
            if colour is not None and not isinstance(colour, tuple):
                m[VIEW_COLOUR] = colour
            if label == 'refused figures' and len(figs) != 1 or label == 'full queue' and len(figs) != 10:
                f.append('the game took other figures than the case expects')
            if not f:
                f, _om, _over = update(ns, shapes, m, R, figs, {}, collections.Counter(), speed)
            c['cases'] += 1
            c['cases: %s' % label] += 1
            for q in f:
                c['%s at speed %d: %s!' % (label, speed, q[0] if isinstance(q, tuple) else q)] += 1
        for k, at in enumerate(WIPES * 4):
            speed = hooklib.CLOCKS[(k // 2) % 4]
            f, m, figs = queued(ns, mem, R, [(0, 5, 56, 64), (0, 30, 20, 30)], c)
            f += update(ns, shapes, m, R, figs, {}, collections.Counter())[0]
            r = list(R)
            r[24] = at
            f += both(ns, m, r, at + 3, r[12], speed=speed)[0]
            if ns.shown():
                f.append('sprites left on')
            c['cases'] += 1
            c['cases: hide'] += 1
            for q in f:
                c['hide at speed %d: %s!' % (speed, q[0] if isinstance(q, tuple) else q)] += 1
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + off - SLOT1
    q.page = patch.page[:a] + new + patch.page[a + len(new):]
    q.code = q.page[:len(patch.code)]
    return q


def negative_patches(patch):
    def table(fn):
        q, t = copy.copy(patch), bytearray(patch.page)
        for n in range(NPICS):
            for m in (0, 1):
                fn(t, INFO - SLOT1 + (n * 2 + m) * LINE, m)
        q.page = bytes(t)
        return q

    def unmirrored(t, o, m):
        t[o + 4] &= 0xF7

    def shifted(t, o, m):
        for i in range(t[o] & 7):
            t[o + 5 + 2 * i] += 2 if m else 0

    def colour(t, o, m):
        t[o + 4] = t[o + 4] & 15 | 0x20
    lines = copy.copy(patch)
    lines.pats = bytes(v if v >> 4 != RING and v & 15 != RING else 0 for v in patch.pats)
    drawn, clip = copy.copy(patch), copy.copy(patch)
    drawn.sites = [s for s in patch.sites if s[0] not in MASKS]
    k = patch.syms['setup.cw'] - SETUP_ORG + 3
    clip.stub_extra = patch.stub_extra[:k] + b'\xBF' + patch.stub_extra[k + 1:]
    square = copy.copy(patch)
    square.sites = [s for s in patch.sites if s[0] != SQUARE]
    return [('figures still drawn on the ULA', drawn),
            ('mirrored figures not turned round', table(unmirrored)),
            ('mirrored figures 2 pixels off', table(shifted)),
            ('every figure in the ghosts\' red', table(colour)),
            ('outline missing', lines),
            ('a frightened ghost in the hunters\' red', _broken(patch, 'e_show.ghost', b'\xCB\xB8\xC9')),
            ('left-over sprites not hidden', _broken(patch, 'e_show.hd', bytes(8))),
            ('R not given back by the queue hook', _broken(patch, 'e_note.rn', b'\xD6\x05')),
            ('R not given back by the show hook', _broken(patch, 'e_show.rs', b'\xD6\x04')),
            ('no wait after the plotter', _broken(patch, 'e_after.late', bytes(2), -2)),
            ('lives not drawn in the panel', _broken(patch, 'lives', b'\xC9')),
            ('sprites not hidden by the hide hooks', _broken(patch, 'e_hide.hh', bytes(8))),
            ('the player\'s square kept', square),
            ('clip window to the bottom of the screen', clip)]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

NEG_FRAMES = 1500                                    # not-address: frames of a negative control's replay (play starts at 744)


def boot_check(nex, z80, patch):
    """Boot the .nex through its start-up, with and without NEXLOAD: registers and memory are the snapshot's (the patched bytes, the
    start-up tail in the printer buffer and what NEXLOAD leaves there apart), the hook page is at slot 1."""
    from . import nextboot, z80tonex as zt
    bad = []
    n = len(zt.build_tail(zt.Z80Snapshot(z80), TAIL, getattr(patch, 'slot1', None))[0])
    for nexload in (False, True):
        tail = (TAIL - 1, TAIL + 0xFF) if nexload else (TAIL, TAIL + n)       # not-address: the printer buffer
        bad += [(nexload, *b) for b in nextboot.check(nex, z80, patch, tail, nexload=nexload)]
    return bad


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, first = True, None
    # the outline's on/off option: figpaint, from the patterns
    for label, end, p in (('Plain', '.nex', Patch(sprites=False)), ('Sprites', '_sprites.nex', Patch())):
        path = os.path.join(str(out), name + end)
        zt.convert(str(z80), path, TAIL, True, quiet=True, patch=p)
        bad = boot_check(path, str(z80), p)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        first = p if label == 'Sprites' else first
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}, f, indent=1)
    return ok, first


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (queued figures: sprites shown after each view copy, the game\'s plotter kept running without effect)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s; lines black' % ', '.join('%s 0x%02X' % q for q in zip(TYPES, BODY)))
    say('Outline   : bright white, 1 pixel, round every figure in place of the light surround the game clears')
    outcomes = {}
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        if not u['cases']:
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('!') for k in unit_tests(q, states[:1])) or \
                any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            outcomes[nm] = outcomes.get(nm, False) or hit
        missed = [nm for nm, hit in outcomes.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %d cases (%s), %d figures queued -> %s; negative controls: %d of %d caught' % (
            u['cases'], ', '.join('%s %d' % (k[7:], v) for k, v in sorted(u.items()) if k.startswith('cases: ')),
            u['figures queued by the unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL', len(outcomes) - len(missed), len(outcomes)))
        vis = (c['visible colour cells checked'], c['view cells still another colour'], c['visible colour cells the original gives the player'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis, '')
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (the player\'s square)' % (VIS_METHOD, *vis))
        ok = ok and not fails
        n = max(c['updates'], 1)
        say('Verify    : %s  %d frames, %d updates, %d figures queued (%s), %d figure pixels, %d wipes, %d frames drawn over a shown view -> %s' % (
            os.path.basename(str(r)), c['frames'], c['updates'], c['figures queued'],
            ', '.join('%s %d' % (k[9:], v) for k, v in sorted(c.items()) if k.startswith('figures: ')), c['figure pixels compared'], c['wipes'],
            c['frames with something drawn over a shown view'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Cost      : an update with all its hooks takes %+.1f T against the original (worst %+d; %d updates more than 60 T late); the queue '
            'hook %d T a figure, made up for after the plotter (3.5 MHz T, contention not modelled)' % (
                c['T extra (report)'] / n, c['worst T extra an update (report)'], c['updates more than 60 T late (report)'],
                c['T extra a figure queued (report)']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

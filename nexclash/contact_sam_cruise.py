"""Contact Sam Cruise (Microsphere, 1986, 48K) - engine 'contact_sam_cruise': every figure in its own colour on Layer 2.
Facts and decisions: games/contact_sam_cruise.md; hooks: asm/contact_sam_cruise_hooks.asm; places:
docs/sites/contact_sam_cruise.json ("register": true; no game address stands in this module).

The game makes each cell of its 32 x 20 window in one routine: the map's tile, the figures behind, the scenery in front, the
figures before it, then the cell goes to the screen. The hooks do every step twice: the screen gets the cell without its
figures, Layer 2 the figures' pixels in one colour a figure type, cut by the scenery in front. Layer 2 follows the view as a
ring. The random numbers of the game read all memory: they get the original's bytes (a copy of the screen the original
would show is kept).

verify() replays the recording on the original. For every cell composed, every scroll, blue screen, hop, shot and random
number the build's real hooks run from the same state on a model of the Next: registers and memory must be the original's,
its screen must hold the cell without figures, its copy the original's whole cell, and Layer 2 the figure pixels, which are
worked out from the original's own steps and tiles, not from the build's tables.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, seethrough, sitetable, visiblecheck

GAME = 'contact_sam_cruise'
T = sitetable.load(GAME)
S = T.site
CELL, OBJCELL, FRONT, CELLEND = S('local.cell.entry'), S('local.object.cell'), S('local.front'), S('local.cell.end')
BGF, BGP, BLUE, SHOT, RND = S('local.bg.front'), S('local.bg.plain'), S('local.blue'), S('local.shot.store'), S('local.random')
STEPS = {S('local.scroll.%s.top' % n): n for n in ('left', 'right', 'up', 'down')}
VIEWS = {S('local.scroll.%s.view' % n): n for n in ('left', 'right', 'up', 'down')}
UP, DOWN = S('local.scroll.up.top'), S('local.scroll.down.top')
HOPS = {UP: S('local.scroll.up.view'), DOWN: S('local.scroll.down.view')}      # a RET there: the hop calls the rows' loop alone
RET = 0xC9                                      # not-address: an instruction
ENDS = {S('local.scroll.%s.end' % n): n for n in ('left', 'right', 'up', 'down')}
VIEW, CLOTHES, SCRATCH, OBJECTS, TILES, KEPT = (S(n) for n in ('local.view', 'local.clothes.worn', 'local.scratch', 'figure.table',
                                                              'local.tiles', 'local.kept.row'))
TAIL, FLOOR = S('start.tail'), S('local.stack.floor')   # between them the start-up tail, later the long hooks' stack
MAX_TAIL = 96                                   # not-address: the tail's length
PG, ROMPG, SHPG, DIRPG, L2PG, ARTPG = 24, 25, 26, 27, 32, 38      # not-address: Next pages
ORG = 0x2000                                    # not-address: slot 1, where page PG stands
SLOT3 = 0x6000                                  # not-address: where a borrowed page is mapped
ROWS, COLS, RING = 20, 32, 24
PAGE = hwaddr.BANK_SIZE // 2
TRANS, BLACK, DARK_WHITE = 0xE3, 0x00, 0xB6     # not-address: Layer 2 colours
BLUE_, RED, MAGENTA, GREEN, CYAN, YELLOW = 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4          # not-address: Layer 2 colours, not bright
B_MAGENTA, B_CYAN, B_YELLOW = 0xE7, 0x1F, 0xFC                                         # not-address: Layer 2 colours, bright
# a picture's colours: (its black, its white). The people in light clothes keep their black lines, the ones in dark clothes
# have the dark area in their colour. By picture // 8, then the single pictures.
KINDS = {0: ('Sam', BLACK, DARK_WHITE), 1: ('Sam', BLACK, DARK_WHITE), 2: ('policeman', BLUE_, DARK_WHITE),
         3: ('policeman', BLUE_, DARK_WHITE), 4: ('gangster', BLACK, GREEN), 5: ('gangster', BLACK, GREEN),
         6: ('woman in a dress', BLACK, MAGENTA), 7: ('fat man', BLACK, CYAN), 8: ('man in a long coat', BLACK, YELLOW),
         9: ('woman with long hair', BLACK, RED), 10: ('woman with a hat', BLACK, B_CYAN),
         11: ('woman with a tall hat', BLACK, B_MAGENTA), 12: ('woman in a skirt', RED, DARK_WHITE),
         13: ('man in a suit', MAGENTA, DARK_WHITE), 14: ('man in overalls', GREEN, DARK_WHITE), 15: ('bird', BLACK, DARK_WHITE)}
COLOUR_NAMES = {DARK_WHITE: 'dark white', BLUE_: 'blue', RED: 'red', MAGENTA: 'magenta', GREEN: 'green', CYAN: 'cyan',
                YELLOW: 'yellow', B_MAGENTA: 'bright magenta', B_CYAN: 'bright cyan', B_YELLOW: 'bright yellow'}
GROWER = 0x36                                   # not-address: the man who climbs out of the ground
SINGLE = {GROWER: ('man from the ground', BLACK, B_YELLOW), 0x3E: ('rolling thing', BLACK, DARK_WHITE),
          0x46: ('rolling thing', BLACK, DARK_WHITE), 0x75: ('cat', BLACK, DARK_WHITE), 0x76: ('cat', BLACK, DARK_WHITE),
          0x1F: ('Sam', BLACK, DARK_WHITE)}
ROLL = (0x0F, 0x09, 0x1F, 0x0A)                 # not-address: Sam's roll: the pictures in the order the game turns them
LYING = 0xFA                                    # not-address: the tiles of a lying figure are 0xF8-0xFF
# the grower's cells: his picture (cell -> tile) in its two poses; tiles of the second pose only
GROWN = ({1: 0x6D, 2: 0x05, 3: 0x70, 6: 0x6E, 7: 0x6F, 8: 0x71}, {1: 0x6D, 2: 0xEA, 6: 0x6E, 7: 0xEB, 8: 0x71})    # not-address
CMP = tuple(hooklib.CMP)                        # all but R (the game never reads it: survey exec.game_reads_r), T, MEMPTR
DEAD = 48                                       # not-address: stack bytes below SP that calls and interrupts leave behind
SITES = {BGF: ('local.bg.front', 0, 'CALL', 'h_bg'), BGP: ('local.bg.plain', 0, 'CALL', 'h_bg'),
         FRONT: ('local.front', 0, 'JP', 'h_front'), OBJCELL: ('local.object.cell', 0, 'JP', 'h_obj'),
         CELLEND: ('local.cell.end', 0, 'JP', 'h_end'), BLUE: ('local.blue', 0, 'JP', 'h_blue'),
         SHOT: ('local.shot.store', 0, 'JP', 'h_shot'), RND + 3: ('local.random', 3, 'JP', 'h_rnd')}
for _a, _n in STEPS.items():
    SITES[_a] = ('local.scroll.%s.top' % _n, 0, 'JP', 'h_s%s' % _n[0])
for _a, _n in ENDS.items():
    SITES[_a] = ('local.scroll.%s.end' % _n, 0, 'CALL', 'h_s%sc' % _n[0])
OPCODE = {'JP': 0xC3, 'CALL': 0xCD}
COLOURS = 'docs/profiles/%s_colours.json' % GAME
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Key picture:clothes:cell:line (picture 0-127 as the game numbers it; clothes 0-7, Sam\'s; cell = column x '
                    'height + row): [the line\'s ink and mask bytes, its 8 colours RRRGGGBB; null = the figure\'s own colour]'}
scenery_map = scenerypaint.ula_map


def load_profile():
    return enginekit.load_profile(GAME)


def is_contact_sam_cruise(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


# ---- the pictures -----------------------------------------------------------------------------------------------------
def size(g):
    """(columns, rows) of picture g, as the game's painter counts them."""
    return (2, 2) if g >= 0x78 else (5, 3) if g & 7 == 7 else (3, 5)       # not-address: picture numbers


def kind_of(g):
    return SINGLE.get(g) or KINDS[g >> 3]


def tile_list(peek, g):
    """The tile numbers of a picture's cells, column by column (0: nothing)."""
    w, h = size(g)
    low = (g if g & 7 else g + 2) | 0x80
    return [peek(OBJECTS + 256 * i + low) for i in range(w * h)]


def tile(peek, n):
    """Eight (ink, mask) byte pairs; tile 0 is nothing (mask all kept)."""
    return tuple((peek(TILES + 512 * y + n), peek(TILES + 256 + 512 * y + n)) for y in range(8)) if n else ((0, 255),) * 8


def content(peek, g):
    return tuple(tile(peek, n) for n in tile_list(peek, g))


def coloured(tiles, w, h, ink, paper, outline=True, player=None):
    """The picture (its cells' tiles) -> [64 colours of each cell]. The mask's white rim goes; what is left (ink, and white
    that touches nothing clear) is the figure: solid, ink and white in its two colours; round it one line of dark white,
    above, below, left and right only, in the place of the original's own rim."""
    H, W = 8 * h, 8 * w
    p = {}
    for i, t in enumerate(tiles):
        for y, (o, m) in enumerate(t):
            for x in range(8):
                b = 0x80 >> x
                if not m & b:
                    p[i // h * 8 + x, i % h * 8 + y] = 1            # white
                elif o & b:
                    p[i // h * 8 + x, i % h * 8 + y] = 2            # ink
    body = {}
    for (x, y), v in p.items():
        if v == 2:
            body[x, y] = ink
        elif all((x + i, y + j) in p for i in (-1, 0, 1) for j in (-1, 0, 1)):
            body[x, y] = paper
    out = dict.fromkeys(figoutline.outline(body), DARK_WHITE) if outline else {}
    out.update(body)
    return [bytes(out.get((i // h * 8 + x, i % h * 8 + y), TRANS) for y in range(8) for x in range(8)) for i in range(w * h)]


def picture(tiles, g, outline=True):
    """The coloured cells of picture g. A lying figure is turned from the standing one with its empty cells too: they come out
    as white squares beside him in the original, which are no part of him: left out."""
    _name, ink, paper = kind_of(g)
    if g & 7 == 7 and g not in ROLL:
        tiles = [((0, 255),) * 8 if t == ((0, 0),) * 8 else t for t in tiles]
    return coloured(tiles, *size(g), ink, paper, outline)


def grown(peek, outline=True):
    """{tile AND 15: 64 colours} of the man who climbs out of the ground: he grows by new tiles, so his cells go by tile."""
    out = {}
    for pose in GROWN:
        got = picture([tile(peek, pose.get(i, 0)) for i in range(15)], GROWER, outline)
        for i, n in pose.items():
            out.setdefault(n & 15, got[i])
    return out


def machine(peek):
    """A simulator with the game's memory, to run its own picture routines (clothes, the roll)."""
    from .build import rom48
    from .sk import _rw_simulator
    m = list(rom48()) + [peek(a) for a in range(hwaddr.SCREEN, 0x10000)]    # not-address: the end of memory
    return _rw_simulator()(m, {'SP': SLOT3 - 0x100, 'iff': 0})


def wardrobe(peek):
    """[memory with clothes n on] for n = 0-7, and [{picture: tiles} of the roll and of everyone lying down], whose tiles
    the game makes when they are needed: made by the game's own routines."""
    mems, rolls = [], []
    for n in range(8):
        sim = machine(peek)
        sim.memory[CLOTHES] = n
        hooklib.call(sim, S('local.clothes.set'))
        mems.append(list(sim.memory))
        roll = {}
        for k, g in enumerate(ROLL):
            hooklib.call(sim, S('local.roll.turn') if k else S('local.roll.first'))
            roll[g] = content(sim.memory.__getitem__, g)
        for g in range(7, 0x78, 8):                             # not-address: the lying pictures: one set of tiles for all
            if g not in roll and LYING <= max(tile_list(peek, g)[1:3]):
                hooklib.call(sim, S('local.lying.turn'), {0: g & 0x78})
                roll[g] = content(sim.memory.__getitem__, g)
        rolls.append(roll)
    return mems, rolls


def rowkey(t, y):
    return '%02X%02X' % t[y]


def art(peek, outline=True, cmap=None):
    """-> (the four directory pages, the pages of coloured cells). Directory: clothes (0-7), picture, cell -> number in its
    page, page (0: nothing to show)."""
    mems, rolls = wardrobe(peek)
    d, pages, seen, made = bytearray(4 * PAGE), [bytearray()], {}, {}
    empty = bytes([TRANS]) * 64
    for n in range(8):
        pk = mems[n].__getitem__
        for g in range(128):
            if g == GROWER:
                cells = [(i, c, None) for i, c in grown(pk, outline).items()]
            else:
                tl = rolls[n].get(g) or content(pk, g)
                if (g, tl) not in made:
                    made[g, tl] = picture(tl, g, outline)
                cells = [(i, c, tl[i]) for i, c in enumerate(made[g, tl])]
            for i, c, t in cells:
                if cmap and t:
                    c = bytearray(c)
                    for y in range(8):
                        e = cmap.get('%d:%d:%d:%d' % (g, n, i, y))
                        if e and e[0] == rowkey(t, y):
                            for x, v in enumerate(e[1]):
                                if v is not None and c[8 * y + x] != TRANS:
                                    c[8 * y + x] = v
                    c = bytes(c)
                if c == empty:
                    continue
                if c not in seen:
                    if len(pages[-1]) == PAGE:
                        pages.append(bytearray())
                    seen[c] = len(pages[-1]) // 64, ARTPG + len(pages) - 1
                    pages[-1] += c
                a = 0x1000 * n + 32 * g + 2 * i                 # not-address: a place in the directory
                d[a:a + 2] = bytes(seen[c])
    return [bytes(d[k:k + PAGE]) for k in range(0, len(d), PAGE)], [bytes(p).ljust(PAGE, b'\0') for p in pages]


def load_colours():
    from . import recolour as rc
    p = rc.build_colours_path(os.path.join(rc.HERE, COLOURS))
    if not p or not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d)


def colour_identity(peek):
    b = repr([content(peek, g) for g in range(128)]).encode()
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'contact-sam-cruise-lines-1: picture:clothes:cell:line',
            'inputs': hashlib.md5(b).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the directory and the coloured cells change."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    if not {5, 2, 0, PG // 2, ARTPG // 2} <= set(have):
        raise ValueError('not a Contact Sam Cruise sprite build')
    built = nex_peek(nex)
    p = Patch(cmap=cmap)
    fix = {}
    for a, old, new in p.sites:
        if bytes(built(a + k) for k in range(len(new))) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
        fix.update({a + k: b for k, b in enumerate(old)})
    peek = lambda a: fix.get(a, built(a))
    old = [bytes(have[ARTPG // 2 + k]) for k in range(4) if ARTPG // 2 + k in have]
    for outline in (True, False):                               # which of the builds this is: its cells tell
        q = Patch(cmap={}, outline=outline).make(peek)
        if q.artbanks()[ARTPG // 2] == old[0]:
            break
    else:
        raise ValueError("the coloured cells differ from this version's (rebuild with nexclash.py auto)")
    p = Patch(cmap=cmap, outline=outline).make(peek)
    if len(p.art) > len(q.art) + len(q.art) % 2:
        raise ValueError('the map makes more different cells than the build has room for')
    out, changed = splice(nex, {**p.artbanks(), **p.dirbanks()})
    used = sum(1 for k, e in cmap.items() if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Contact Sam Cruise figures -> Layer 2, cell by cell with the game\'s own composer (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True              # the game keeps data there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, MAX_TAIL
    altrom = (0x2000, 0x2000)               # not-address: Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, prof=None, outline=True, cmap=None, code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = code or bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.outline = outline
        self.cmap = load_colours() if cmap is None else cmap
        self.rom = rom48()[ORG:hwaddr.BANK_SIZE]
        self.slot1 = (PG, self.syms['regs'])
        self.sites = [(a + 0, T.expected(nm)[k:k + 3], bytes([OPCODE[op]]) + self.syms[sym].to_bytes(2, 'little'))
                      for a, (nm, k, op, sym) in sorted(SITES.items())]
        self.extra_banks = {}

    def make(self, peek):
        """The hooks' page, the copy of the screen, the directory and the coloured cells, from the unpatched game."""
        self.dir, self.art = art(peek, self.outline, self.cmap)
        page = bytearray(self.rom)
        page[:len(self.code)] = self.code
        at = self.syms['vtab']
        changes = hooklib.vread_changes(self.sites, extra={a: peek(a) for a in range(TAIL, FLOOR)})
        table, blob, _r = hooklib.vread_build(changes, at)
        if at + len(table) + len(blob) > self.syms['code_end']:
            raise ValueError('the list of patched places needs %d bytes' % (len(table) + len(blob)))
        page[at - ORG:at - ORG + len(table) + len(blob)] = table + blob
        self.page = bytes(page)
        sh = bytearray(PAGE)
        for y in range(8 * RING):
            for x in range(COLS):
                sh[(y >> 3) << 8 | (y & 7) << 5 | x] = peek(scraddr(x, y))
        self.shadow = bytes(sh)
        return self

    def apply(self, snap):
        if not is_contact_sam_cruise(snap):
            raise ValueError('Not the supported Contact Sam Cruise snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        self.make(bytes(n).__add__(bytes(ram)).__getitem__)
        for a, _old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.extra_banks = {PG // 2: self.page + self.rom}
        self.extra_banks.update(self.dirbanks())
        self.extra_banks.update(self.artbanks())

    def dirbanks(self):
        """The copy of the screen (page 26), the directory (27-30)."""
        b = self.shadow + b''.join(self.dir) + bytes(PAGE)
        n = hwaddr.BANK_SIZE
        return {SHPG // 2 + k // n: b[k:k + n] for k in range(0, len(b), n)}

    def artbanks(self):
        n, a = hwaddr.BANK_SIZE, b''.join(self.art)
        a += bytes(-len(a) % n)
        return {ARTPG // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


def scraddr(x, y):
    """The screen address of byte column x, line y."""
    return hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x      # not-address: masks


# ---- the build as a machine -------------------------------------------------------------------------------------------
GAME3 = 11                                      # not-address: the game's page at slot 3
RA, RF, RB, RC, RD, RE, RH, RL, RSP, XE, XH, RPC, RT = 0, 1, 2, 3, 4, 5, 6, 7, 12, 21, 22, 24, 25     # not-address: registers
WINDOW = 8 * ROWS                               # not-address: lines of the window


class Model(hooklib.NextModel):
    """The Next as the hooks see it: slot 1 is plain memory here (page PG), slot 3 borrowed pages; the Layer 2 registers.
    skip: lines the beam jumps at each reading of its position (a replay does not wait in real time)."""

    def __init__(self, sim, pages, skip=0, **kw):
        self.pages, self.at, self.skip = pages, GAME3, skip
        self.clip, self.clipn, self.shows, self.outs = [0, 255, 0, WINDOW - 1], 0, True, []
        hooklib.NextModel.__init__(self, sim, **kw)
        self.nr.update({0x16: 0, 0x17: 0})      # not-address: the Layer 2 scroll registers

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0 + 3 and v != self.at:
            m = self.sim.memory
            self.pages[self.at] = m[SLOT3:SLOT3 + PAGE]
            m[SLOT3:SLOT3 + PAGE] = self.pages[v]
            self.at = v
        elif reg == 0x1C and v & 1:             # not-address: clip window index reset
            self.clipn = 0
        elif reg == 0x18:                       # not-address: Layer 2 clip window
            self.clip[self.clipn] = v
            self.clipn = (self.clipn + 1) & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if self.skip and port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 0x1E:
            self.real += self.skip * self.t_line
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
        elif port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)
        else:
            self.outs.append(value)

    def page(self, n):
        return self.sim.memory[SLOT3:SLOT3 + PAGE] if n == self.at else self.pages[n]


class Twin:
    """The build's machine from the original's memory and registers (patch.make done), or the original itself."""

    def __init__(self, patch, mem, regs, patched=True, skip=0):
        from .build import rom48
        from .sk import _rw_simulator
        rom = rom48()
        m = list(rom[:PAGE]) + list(patch.page if patched else rom[PAGE:2 * PAGE]) + list(mem[hwaddr.SCREEN:0x10000])
        self.sites = patch.sites if patched else []
        self.sim = _rw_simulator()(m, dict())
        self.sim.low_writes = True              # slot 1 is RAM
        self.mem, self.R = self.sim.memory, self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        pages = {n: [TRANS] * PAGE for n in range(L2PG, L2PG + 6)}
        if patched:
            pages[ROMPG] = list(patch.rom)
            pages[SHPG] = [0] * PAGE
            pages.update({DIRPG + i: list(p) for i, p in enumerate(patch.dir)})
            pages.update({ARTPG + i: list(p) for i, p in enumerate(patch.art)})
        self.nx = Model(self.sim, pages, skip)
        self.syms = patch.syms
        self.put_sites()
        if patched:
            self.shadow_from(mem)

    def put_sites(self):
        m = self.mem
        for a, _old, new in self.sites:
            m[a:a + 3] = new

    def shadow_from(self, mem):
        """The copy of the screen as it is at the start: the ring at 0, 0."""
        p = self.nx.pages[SHPG]
        for y in range(8 * RING):
            a = scraddr(0, y)
            o = (y >> 3) << 8 | (y & 7) << 5
            p[o:o + 32] = mem[a:a + 32]

    def load(self, mem, regs, lines=WINDOW):
        """The original's memory and registers, all but the window's pixels (the build's own)."""
        m = self.mem
        for y in range(128, 136):                               # not-address: the third with the panel, line by line
            a = scraddr(0, y) + 0x80
            m[a:a + 0x80] = mem[a:a + 0x80]
        m[hwaddr.ATTR:] = mem[hwaddr.ATTR:]
        self.put_sites()
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t

    def run(self, pc, sp, limit=30000000):
        """On to pc with this stack pointer -> reached?"""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        for _n in range(limit):
            ops[m[R[RPC]]]()
            if R[RPC] == pc and R[RSP] == sp:
                return True
        return False

    def ring(self, row, col):
        s = self.syms
        return (row + self.mem[s['v_oy']]) % RING, (col + self.mem[s['v_ox']]) % COLS

    def cell(self, row, col):
        """A window cell -> (the screen's 8 bytes, the copy's 8 bytes, Layer 2's 64 pixels as the registers show them)."""
        m, nx = self.mem, self.nx
        a = scraddr(col, 8 * row)
        r, c = self.ring(row, col)
        sh = nx.page(SHPG)
        y, x = (8 * row + nx.nr[0x17]) % 192, (8 * col + nx.nr[0x16]) & 255        # not-address: the scroll registers
        pg = nx.page(L2PG + (y >> 5))
        px = []
        for k in range(8):
            o = ((y + k) & 31) << 8 | x
            px += pg[o:o + 8]
        return m[a:a + 0x800:256], sh[r << 8 | c:(r << 8 | c) + 256:32], px       # not-address: eight lines

    def shown(self):
        """Layer 2 over the window, 160 x 256, TRANS where it shows nothing."""
        import numpy as np
        nx = self.nx
        a = np.array([nx.page(L2PG + i) for i in range(6)], dtype=np.uint8).reshape(192, 256)
        a = np.roll(np.roll(a, -nx.nr[0x17], 0), -nx.nr[0x16], 1)[:WINDOW].copy()   # not-address: the scroll registers
        if not nx.shows:
            a[:] = TRANS
        a[nx.clip[3] + 1:] = TRANS
        return a

    def shadow(self):
        """The copy of the screen as window cells (row, column, line)."""
        import numpy as np
        a = np.array(self.nx.page(SHPG)[:256 * RING], dtype=np.uint8).reshape(RING, 8, 32).transpose(0, 2, 1)
        r, c = self.ring(0, 0)
        return np.roll(np.roll(a, -r, 0), -c, 1)[:ROWS]


def window(mem):
    """The window's pixels in a memory as cells (row, column, line)."""
    import numpy as np
    a = np.array(mem[hwaddr.SCREEN:hwaddr.SCREEN + 0x1800], dtype=np.uint8).reshape(3, 8, 8, 32)     # not-address: the pixels
    return a.transpose(0, 2, 3, 1).reshape(RING, 32, 8)[:ROWS]


# ---- what the original draws ----------------------------------------------------------------------------------------------
class Truth:
    """The window as it must look, from the original's own steps and memory (nothing of the hooks or their tables): the cells
    without figures, and the colour each pixel must have on Layer 2. A picture's colours come from the tiles the game's
    memory holds when it paints the picture."""
    EMPTY = bytes([TRANS]) * 64

    def __init__(self, mem, outline=True):
        import numpy as np
        self.np, self.outline = np, outline
        self.clean = window(mem).copy()
        self.l2 = np.full((ROWS, COLS, 8, 8), TRANS, np.uint8)
        self.any = np.zeros((ROWS, COLS), bool)
        self.pics, self.grown = {}, None
        self.seen = collections.Counter()
        self.at = None

    def pic(self, m, g):
        if g == GROWER:
            if self.grown is None:
                self.grown = grown(m.__getitem__, self.outline)
            return self.grown
        t = content(m.__getitem__, g)
        if (g, t) not in self.pics:
            self.pics[g, t] = picture(t, g, self.outline)
        return self.pics[g, t]

    def begin(self, row, col):
        self.at, self.stage, self.full = (row, col), self.np.full((8, 8), TRANS, self.np.uint8), False

    def tile(self, m):
        self.base = m[SCRATCH:SCRATCH + 0x800:256]              # not-address: eight pages

    def figure(self, m, page, cell, n):
        g = m[page << 8]
        turned, g = g >> 7, g & 127
        c = self.pic(m, g)
        c = c.get(n & 15, self.EMPTY) if g == GROWER else c[cell]
        self.seen[g, turned] += 1
        if c == self.EMPTY:
            return
        a = self.np.frombuffer(c, self.np.uint8).reshape(8, 8)
        if turned:
            a = a[:, ::-1]
        self.stage[a != TRANS] = a[a != TRANS]
        self.full = True

    def front(self, m, bc):
        for half in (0, 1):
            n = m[bc + 256 * half]
            for k in range(4):
                y = 4 * half + k
                o, a = m[0x8000 + 512 * k + n], m[0x8100 + 512 * k + n]            # not-address: the tiles the game's LD H names
                self.base[y] = (self.base[y] | o) & a
                hide = o | a ^ 255
                for x in range(8):
                    if hide & 0x80 >> x:
                        self.stage[y, x] = TRANS

    def end(self):
        self.clean[self.at], self.l2[self.at], self.any[self.at] = self.base, self.stage, self.full
        self.at = None

    def shot(self, de):
        row, col, y = (de >> 8 & 0x18) | (de >> 5 & 7), de & 31, de >> 8 & 7       # not-address: a screen address's parts
        self.clean[row, col, y] = (self.clean[row, col, y] | 0x3C) & 0xBD          # not-address: the shot
        if self.any[row, col]:
            self.l2[row, col, y, 1:7] = [DARK_WHITE, BLACK, BLACK, BLACK, BLACK, DARK_WHITE]

    def move(self, way):
        for a in (self.clean, self.l2, self.any):
            if way == 'left':
                a[:, :-1] = a[:, 1:].copy()
            elif way == 'right':
                a[:, 1:] = a[:, :-1].copy()
            elif way == 'up':
                a[:-1] = a[1:].copy()
            else:
                a[1:] = a[:-1].copy()

    def blank(self):
        self.l2[:], self.any[:] = TRANS, False

    def picture(self):
        return self.l2.transpose(0, 2, 1, 3).reshape(WINDOW, 256)


VIS_METHOD = ('every colour byte of the build against the original after every cell, scroll and blue screen; the cells Layer 2 '
              'shows figure pixels in')
VIS_ZERO = 'the game never writes a colour for a figure: figures are black ink on the colours of the scenery, in the original too'
STEP_OF_COLLECT = 97                            # not-address: which of the many cells are kept as states for the unit tests


def state_diff(o, oR, t, tR, sites, irq=False, skip=()):
    """Registers and all memory but the window's pixels, the patched bytes, the dead stack (and, when the ROM's interrupt came
    in between, its system variables): the original (o) against the build (t)."""
    bad = ['register %d: original %02X, build %02X' % (i, oR[i], tR[i]) for i in CMP if oR[i] != tR[i]]
    sp, pos = oR[RSP], hwaddr.ATTR
    out = [(a, a + 3) for a, _o, _n in sites] + [(TAIL, FLOOR), (sp - DEAD, sp)] + list(skip)      # the hooks' own stack: the
    # game never reads it, and the random reader gets the original's bytes there (reader())
    if irq:
        out.append((hwaddr.SYSVARS, hwaddr.SYSVARS + 0xB6))     # not-address: the size of the system variables
    for a, b in sorted(out) + [(0x10000, 0x10000)]:             # not-address: the end of memory
        if a > pos and o[pos:a] != t[pos:a]:
            k = next(i for i in range(pos, a) if o[i] != t[i])
            bad.append('memory %04X: original %02X, build %02X' % (k, o[k], t[k]))
            break
        pos = max(pos, b)
    for y in range(128, 136):                                   # not-address: the panel's pixels
        a = scraddr(0, y) + 0x80
        if o[a:a + 0x80] != t[a:a + 0x80]:
            bad.append('the panel differs')
            break
    return bad


def span_end(pc, m, R):
    """(kind, address, stack pointer) where the piece of the original that starts here ends."""
    sp = R[RSP]
    word = lambda a: m[a] | m[a + 1] << 8
    if pc == CELL:
        return 'cell', word(sp), sp + 2
    if pc in HOPS and m[HOPS[pc]] == RET:
        return ('hop up' if pc == UP else 'hop down'), word(sp), sp + 2
    if pc in STEPS:                                             # to the RET after its loops; up and down the count is pushed by now
        return 'scroll', S('local.scroll.%s.end' % STEPS[pc]) + 11, sp + (2 if pc in HOPS else 0)
    if pc == BLUE:
        return 'blue screen', BLUE + 10, sp
    if pc == SHOT - 5:
        return 'shot', S('local.shot.next'), sp
    return 'random number', word(sp + 2), sp + 4


STARTS = {CELL, BLUE, SHOT - 5, RND + 3} | set(STEPS)
EVENTS = {BGF + 3, BGP + 3, OBJCELL, FRONT, CELLEND, SHOT} | set(VIEWS)


def follow(truth, pc, m, R):
    """One step of the original's drawing into the truth."""
    if pc == CELL:
        truth.begin(R[RH], R[RL])
    elif pc == BGF + 3 or pc == BGP + 3:
        truth.tile(m)
    elif pc == OBJCELL:
        truth.figure(m, R[RH], R[XH] - (OBJECTS >> 8), R[XE])
    elif pc == FRONT:
        truth.front(m, R[RB] << 8 | R[RC])
    elif pc == CELLEND:
        truth.end()
    elif pc == SHOT:
        truth.shot(R[RD] << 8 | R[RE])
    elif pc in VIEWS and m[pc] != RET:
        truth.move(VIEWS[pc])
    elif pc == BLUE:
        truth.blank()


def compare_cell(tw, truth, m, row, col):
    """-> what is wrong in one cell of the build's picture"""
    ula, sh, px = tw.cell(row, col)
    a = scraddr(col, 8 * row)
    bad = []
    if ula != truth.clean[row, col].tolist():
        bad.append('the screen does not hold the cell without figures')
    if sh != m[a:a + 0x800:256]:                                # not-address: eight lines
        bad.append('the copy of the screen is not the original\'s')
    if px != truth.l2[row, col].reshape(64).tolist():
        bad.append('Layer 2 is not the figures\' pixels')
    return bad


def compare_window(tw, truth, m, copy_too=True):
    np = truth.np
    bad = []
    if (window(tw.mem) != truth.clean).any():
        bad.append('the screen does not hold the cell without figures')
    if copy_too and (tw.shadow() != window(m)).any():
        bad.append('the copy of the screen is not the original\'s')
    if (tw.shown() != truth.picture()).any():
        k = np.argwhere(tw.shown() != truth.picture())
        bad.append('Layer 2 is not the figures\' pixels (window: %d, first %s)' % (len(k), k[0]))
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0):
    """The recording on the original; every piece the hooks replace runs on the build too, from the same state.
    -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c, ex = collections.Counter(), collections.defaultdict(list)
    FIRST = {a for a, _o, _n in patch.sites}
    inter = {a + k for a in FIRST for k in (1, 2)} - FIRST
    # the second instructions of a site run after its first; a jump into one from elsewhere would meet the hook's bytes
    before2 = {}
    for a in FIRST:
        before2[a + 1] = before2[a + 2] = a
    WATCH = STARTS | EVENTS | inter
    states, seen = [], collections.Counter()

    class H:
        R = mem = tw = truth = span = None
        frame, last, hop, kept, irq = 0, 0, False, None, 0

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem, h.tw, h.span = sim.registers, m.m if hasattr(m, 'm') else m, None, None

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            h.irq += 1
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=(), n=1):
            c[k + '!'] += n
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def before(h, pc):
            sp = h.span
            if sp is not None and pc == sp[1] and h.R[RSP] == sp[2]:
                h.close(pc)
                sp = None
            prev, h.last = h.last, pc
            if pc not in WATCH or h.frame < start:
                return
            m, R = h.mem, h.R
            if pc in inter:
                a = before2[pc]
                if not a <= prev < pc and prev != FRONT + 0x15 and prev > ORG:  # not-address: the front loop's second round; an interrupt
                    h.fail('jump into a patched instruction', (hex(prev), hex(pc)))
                if pc not in EVENTS:
                    return
            if h.tw is None:
                if pc not in STARTS:
                    return
                patch.make(m.__getitem__)
                h.tw = Twin(patch, m, R, skip=6)
                h.truth = Truth(m, patch.outline)
                h.screen = m[hwaddr.SCREEN:hwaddr.ATTR]
            if pc in STARTS and sp is None:
                h.open(pc)
            follow(h.truth, pc, m, R)
            if pc in STEPS and h.span and h.span[0] == 'scroll':
                c['scroll steps'] += 1

        def open(h, pc):
            m, R, tw = h.mem, h.R, h.tw
            h.forward(m)
            kind, at, spv = span_end(pc, m, R)
            h.irq = 0
            tw.load(m, R)
            if kind == 'hop up':                                      # the game's own bytes, moved with the screen
                h.kept = (h.truth.clean.copy(), h.truth.l2.copy(), h.truth.any.copy())
            if pc == SHOT - 5:                                  # its line is read from the build's own screen
                tw.nx.nr[7] = 0
            seen[kind] += 1
            if collect and (seen[kind] <= collect or (kind == 'cell' and seen[kind] % STEP_OF_COLLECT == 0
                                                      and seen[kind] < 40 * collect * STEP_OF_COLLECT)):
                states.append((pc, list(R), bytes(m[hwaddr.SCREEN:]), kind))
            if not tw.run(at, spv):
                h.fail('the build does not come back', (kind, hex(tw.R[RPC])))
                h.tw = h.span = None
                return
            h.span = (kind, at, spv, R[RH], R[RL], R[RD] << 8 | R[RE])

        def forward(h, m):
            """What the game itself wrote into the window since the last hook (the hop's saved row): on the build too."""
            now = m[hwaddr.SCREEN:hwaddr.ATTR]
            if now == h.screen:
                return
            for i, (a, b) in enumerate(zip(h.screen, now)):
                if a != b and not (i >= 0x1000 and i & 0x80):   # not-address: the panel is the game's own
                    row, col, y = (i >> 8 & 0x18) | (i >> 5 & 7), i & 31, i >> 8 & 7        # not-address: a screen address's parts
                    v = int(h.kept[0][row, col, y]) if h.hop == 2 and row == 0 else b
                    h.tw.mem[hwaddr.SCREEN + i] = v
                    h.truth.clean[row, col, y] = v
                    c['bytes the game itself put into the window'] += 1
            h.screen = now

        def close(h, pc):
            kind, _at, _sp, row, col, de = h.span
            m, R, tw, truth = h.mem, h.R, h.tw, h.truth
            h.span = None
            c[kind + 's compared'] += 1
            if kind == 'hop up':
                truth.move('up')
                truth.l2[-1], h.hop = TRANS, 1
            elif kind == 'hop down':
                truth.move('down')
                truth.l2[:], truth.any[:], h.hop = h.kept[1], h.kept[2], 2
            why = state_diff(m, R, tw.mem, tw.R, patch.sites, h.irq, [(KEPT, KEPT + 256)] if h.hop else ())
            if tw.nx.nr[hwaddr.NR_TURBO] & 3:
                why.append('speed not restored')
            if tw.nx.at != GAME3:
                why.append('a page left in slot 3')
            if kind == 'cell' and seen[kind] % 64:              # not-address: every cell alone, the whole window now and then
                why += compare_cell(tw, truth, m, row, col)
                k = int((truth.l2[row, col] != TRANS).sum())
                c['figure pixels compared'] += k
                c['visible colour cells checked'] += k > 0
            elif kind != 'random number':
                why += compare_window(tw, truth, m, not h.hop)
                k = truth.l2 != TRANS
                c['figure pixels compared'] += int(k.sum())
                c['visible colour cells checked'] += int(k.any(axis=(2, 3)).sum())
                c['whole windows compared'] += 1
            for w in why[:4]:
                h.fail('%s: %s' % (kind, w.split(':')[0] if w.startswith(('register', 'memory')) else w.split(' (window')[0]),
                       (hex(pc), w, row, col))
            h.screen = m[hwaddr.SCREEN:hwaddr.ATTR]
            if h.hop == 2 and kind != 'hop down':
                h.hop = False
            if kind == 'hop up':
                h.hop = 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.truth is not None:
        c['pictures seen'] = len({g for g, _t in h.truth.seen})
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit tests --------------------------------------------------------------------------------------------------------
STOPAT = 0x5B80                                 # not-address: a return address of a unit case (never run)


def pair(patch, m, regs, speed, truth, tilesof=None):
    """(the original, the build) from one state; the build's Layer 2 empty, its screen the truth's."""
    o, t = Twin(patch, m, regs, False), Twin(patch, m, regs)
    t.nx.set_speed(speed)
    return o, t


def trace(tw, truth, at, sp, limit=6000000):
    """The original on to an address, its drawing followed."""
    R, ops, m = tw.R, tw.sim.opcodes, tw.mem
    for _n in range(limit):
        pc = R[RPC]
        if pc in EVENTS or pc in STARTS:
            follow(truth, pc, m, R)
        ops[m[pc]]()
        if R[RPC] == at and R[RSP] == sp:
            return True
    return False


def unit_tests(patch, states, neg=True, few=False):
    """Every captured state again at each speed; every picture in both directions and all clothes through the game's own
    composer; the random reader over the patched places, the screen, the ROM; a step of the view and the hop against the beam
    and the clock."""
    import random
    c = collections.Counter()
    if not states:
        return c

    def result(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (label, '; '.join(why[:3]))] += 1

    def mem_of(st):
        return [0] * hwaddr.SCREEN + list(st[2])
    speeds = collections.Counter()
    for i, st in enumerate(states):
        pc, regs, _ram, kind = st
        if few and (i % 4 if kind == 'cell' else i % 2 and kind != 'blue screen'):
            continue
        m = mem_of(st)
        speed = speeds[kind] % 4
        speeds[kind] += 1
        truth = Truth(m, patch.outline)
        o, t = pair(patch, m, regs, speed, truth)
        t.nx.skip = 6
        if kind == 'shot' and speeds[kind] % 2:                 # over a figure too: its cell flagged
            de = regs[RD] << 8 | regs[RE]
            row, col = (de >> 8 & 0x18) | (de >> 5 & 7), de & 31                   # not-address: a screen address's parts
            truth.any[row, col] = True
            t.mem[t.syms['v_flags'] + 32 * row + col] = 1
        _k, at, sp = span_end(pc, m, regs)
        if not trace(o, truth, at, sp) or not t.run(at, sp):
            result('state: ' + kind, ['did not come back'])
            continue
        if kind == 'hop up':
            truth.move('up')
            truth.l2[-1] = TRANS
        elif kind == 'hop down':
            truth.move('down')
        why = state_diff(o.mem, o.R, t.mem, t.R, patch.sites, False, [(KEPT, KEPT + 256)] if kind.startswith('hop') else ())
        if t.nx.nr[hwaddr.NR_TURBO] & 3 != speed:
            why.append('speed')
        if t.nx.at != GAME3:
            why.append('a page left in slot 3')
        if kind != 'random number':
            why += compare_window(t, truth, o.mem, not kind.startswith('hop'))
        result('state: ' + kind, why)
    cell = next(s for s in states if s[3] == 'cell')
    pictures(patch, mem_of(cell), cell[1], result, c, few)
    shots(patch, mem_of(cell), cell[1], result)
    reader(patch, mem_of(cell), cell[1], result, few, random.Random(7))
    for kind in ('scroll', 'hop up', 'hop down', 'blue screen'):
        done = set()
        for st in states:
            if st[3] == kind and st[0] not in done and not (few and done):
                done.add(st[0])
                beam(patch, mem_of(st), st, result, c)
    return c


def pictures(patch, m, regs, result, c, few):
    """Every picture, turned and not, a set of clothes each: the last object alone in the window, all its cells composed; and
    two figures over one another."""
    vx, vy = m[VIEW], m[VIEW + 1]
    mems, rolls = wardrobe(m.__getitem__)
    for g in range(128):
        if few and g % 9:
            continue
        w, h = size(g)
        for turned in (0, 1):
            n = (g + 3 * turned) & 7
            q = list(m)
            q[TILES:0x10000] = mems[n][TILES:0x10000]           # not-address: the end of memory
            q[CLOTHES] = n
            if g in rolls[n]:                                   # its tiles as the game makes them for this picture
                for num, t in zip(tile_list(q.__getitem__, g), rolls[n][g]):
                    if num:
                        for y, (a, b) in enumerate(t):
                            q[TILES + 512 * y + num], q[TILES + 256 + 512 * y + num] = a, b
            if g == GROWER:
                for i, num in GROWN[turned].items():
                    q[OBJECTS + 256 * i + (g | 0x80)] = num
            for o in range(16):
                a = OBJECTS + 256 * o
                q[a:a + 5] = [0, 0, 0, 0, 0]
            layer = (1, 2, 4)[g % 3]
            q[OBJECTS + 0xF00:OBJECTS + 0xF05] = [g | turned << 7, (vx + 8) & 255, vy + 9, 0, layer]        # not-address: the last object's record
            q[OBJECTS + 0x300:OBJECTS + 0x305] = [0x10, (vx + 9) & 255, vy + 9, 0, 2]                       # not-address: another object's record
            truth = Truth(q, patch.outline)
            o, t = pair(patch, q, regs, 0, truth)
            why = []
            for x in range(w):
                for y in range(h):
                    for tw in (o, t):
                        sp = 0x5D50                             # not-address: the game's stack
                        tw.mem[sp:sp + 2] = [STOPAT & 255, STOPAT >> 8]
                        tw.R[RSP], tw.R[RPC], tw.R[RH], tw.R[RL] = sp, CELL, 9 + y, 8 + x
                    trace(o, truth, STOPAT, sp + 2)
                    if not t.run(STOPAT, sp + 2):
                        why.append('did not come back')
                    why += compare_cell(t, truth, o.mem, 9 + y, 8 + x)
            c['pictures'] += 1
            result('picture', ['%02X turned %d clothes %d: %s' % (g, turned, n, x) for x in sorted(set(why))])


def shots(patch, m, regs, result):
    """A shot at eight places of the window, over a figure's cell and not (a recording may show its first one late)."""
    for i in range(8):
        row, col, y = (5 * i + 2) % ROWS, (11 * i + 3) % COLS, (3 * i + 1) % 8
        a = scraddr(col, 8 * row + y)
        r = list(regs)
        r[RD], r[RE], r[RPC] = a >> 8, a & 255, SHOT - 5
        truth = Truth(m, patch.outline)
        o, t = pair(patch, m, r, i % 4, truth)
        if i % 2:
            truth.any[row, col] = True
            t.mem[t.syms['v_flags'] + 32 * row + col] = 1
        _k, at, sp = span_end(SHOT - 5, m, r)
        if not trace(o, truth, at, sp, 100) or not t.run(at, sp, 5000):
            result('shot', ['did not come back'])
            continue
        why = state_diff(o.mem, o.R, t.mem, t.R, patch.sites) + compare_window(t, truth, o.mem)
        if t.nx.nr[hwaddr.NR_TURBO] & 3 != i % 4 or t.nx.at != GAME3:
            why.append('speed or page')
        result('shot', why)


def reader(patch, m, regs, result, few, rnd):
    """The random numbers' read at the patched places and their neighbours, in the ROM, the window, the panel, elsewhere; the
    ring turned."""
    import numpy as np
    spots = {a + k for a, _o, _n in patch.sites for k in range(-1, 4)}
    spots |= {TAIL - 1, TAIL, TAIL + 50, FLOOR - 90, FLOOR - 20, FLOOR - 1, ORG - 1, ORG, 0x3CFF, 0x3D00, 0x3FFF}      # not-address: edges
    spots |= {patch.syms[k] for k in ('h_bg', 'v_flags', 'v_ox', 'vtab')} | {scraddr(x, y) for x in (0, 31) for y in (0, 159, 160, 191)}
    spots |= {rnd.randrange(0x10000) for _i in range(60 if few else 600)} | {rnd.randrange(hwaddr.SCREEN, hwaddr.ATTR) for _i in range(200)}
    spots = [a for a in spots if not FLOOR <= a < 0x5D60]       # not-address: the stack at work
    truth = Truth(m, patch.outline)
    o, t = pair(patch, m, regs, 0, truth)
    s = t.syms
    for ox, oy in ((0, 0), (31, 23), (13, 7)):
        t.mem[s['v_ox']], t.mem[s['v_oy']] = ox, oy
        a = np.zeros((RING, COLS, 8), np.uint8)
        a[:ROWS] = window(m)
        a = np.roll(np.roll(a, oy, 0), ox, 1)
        t.nx.pages[SHPG][:256 * RING] = a.transpose(0, 2, 1).reshape(-1).tolist()
        bad = []
        for y in range(WINDOW):                                 # the build's own screen: other bytes
            k = scraddr(0, y)
            t.mem[k:k + 32] = [b ^ 0x5A for b in m[k:k + 32]]   # not-address: any other value
        for k in sorted(spots):
            for tw in (o, t):
                sp = 0x5D50                                     # not-address: the game's stack
                tw.mem[sp:sp + 4] = [0x34, 0x12, STOPAT & 255, STOPAT >> 8]        # not-address: HL, then the return address
                tw.R[RA], tw.R[RH], tw.R[RL], tw.R[RSP], tw.R[RPC] = 0x5A, k >> 8, k & 255, sp, RND + 3      # not-address: FRAMES
                if not tw.run(STOPAT, sp + 4, 60000):               # not-address: instructions at most
                    bad.append('%04X: did not come back' % k)
            if [o.R[i] for i in CMP] != [t.R[i] for i in CMP]:
                bad.append('%04X: original %02X, build %02X' % (k, o.R[RA], t.R[RA]))
        result('random reader', bad)


def beam(patch, m, st, result, c):
    """One step of the view, the hop or the blue screen in real time: no line of a picture shows the screen's half of it without
    Layer 2's, and the time is the original's."""
    pc, regs, _ram, kind = st
    m = list(m)
    truth = Truth(m, patch.outline)
    for first in (0, 90, 161, 250):                             # not-address: the beam's line at the start
        o, t = pair(patch, m, regs, 0, truth)
        t.nx.real, t.nx.t_last = float(first * t.nx.t_line), t.R[RT]
        t.mem[t.syms['v_cont']] = 1                             # no waits in this model
        if kind == 'hop down':                                  # the picture is up: Layer 2 too
            t.nx.nr[0x17] = 8                                   # not-address: the scroll register, a row
        way = STEPS.get(pc)
        if way:                                                 # one step only: the loop's count
            if kind != 'scroll':
                way = None
            elif pc in HOPS:
                for tw in (o, t):
                    tw.mem[tw.R[RSP] + 1] = 1
            else:
                t.R[RB] = o.R[RB] = 1
        _k, at, sp = span_end(pc, m, regs)
        t0 = o.R[RT]
        o.run(at, sp)
        want = (o.R[RT] - t0) / 224.0                           # not-address: T a line
        ref = [bytes(m[scraddr(1, y):scraddr(31, y)]) for y in range(WINDOW)]          # what each line shows before and after
        dx, dy = {'left': (1, 0), 'right': (-1, 0), 'up': (0, 8), 'down': (0, -8)}[way or ('up' if kind == 'hop up' else 'down')]
        new = [bytes(m[scraddr(1 + dx, y + dy):scraddr(31 + dx, y + dy)]) if 0 <= y + dy < WINDOW else ref[y] for y in range(WINDOW)]
        base = (t.nx.nr[0x16], t.nx.nr[0x17])                   # not-address: the scroll registers
        torn, last, begin = set(), t.nx.line(), t.nx.now()
        R, ops, mem = t.R, t.sim.opcodes, t.mem
        while not (R[RPC] == at and R[RSP] == sp):
            ops[mem[R[RPC]]]()
            if t.nx.real - begin > 3e6:                         # not-address: far too long
                break
            now = t.nx.line()
            if now != last:
                last = now
                if now < WINDOW and now % 8 == 3 and kind != 'blue screen':
                    k = scraddr(0, now)
                    row = bytes(mem[k:k + 32])[1:31]
                    moved = (t.nx.nr[0x16], t.nx.nr[0x17]) != base
                    if new[now] != ref[now] and row in (ref[now], new[now]) and (row == new[now]) != moved:
                        torn.add(now)
        took = (t.nx.now() - begin) / 224.0                     # not-address: T a line
        why = []
        if torn:
            why.append('%d lines torn, first %d' % (len(torn), min(torn)))
        late = WINDOW if kind == 'blue screen' else 0           # it waits for the beam to leave the window (paid back later)
        if not -0.12 * want <= took - want <= 0.12 * want + late:
            why.append('%s: %.0f lines, the original %.0f' % (way or kind, took, want))
        key = 'time of a %s, %% of the original (report)' % (way or kind)
        c[key] = max(c[key], int(round(100 * took / want)))
        result('against the beam: ' + kind, why)


def negative_patches(patch):
    """Broken builds the checks must catch."""
    def code(sym, new, off=0):
        q = copy.copy(patch)
        b = bytearray(patch.code)
        a = patch.syms[sym] - ORG + off
        b[a:a + len(new)] = new
        q.code = bytes(b)
        return q

    def without(*addrs):
        q = copy.copy(patch)
        q.sites = [x if x[0] not in addrs else (x[0], x[1], x[1]) for x in patch.sites]
        return q

    def red():
        q = copy.copy(patch)

        def make(peek):
            Patch.make(q, peek)
            q.art = [bytes(RED if v == DARK_WHITE else v for v in p) for p in q.art]
            return q
        q.make = make
        return q
    x = patch.syms['ob_x']
    return [('figures not on Layer 2', code('neg_obj', bytes([0xC3, x & 255, x >> 8]))),                # not-address: JP
            ('the scenery in front hides nothing', code('neg_front', b'\xC3')),
            ('no copy of the screen', code('neg_shadow', bytes([ROMPG]), 3)),
            ('the random numbers see the build\'s screen', code('neg_scr', b'\xAF')),
            ('the random numbers see the hooks', without(RND + 3)),
            ('Layer 2 does not follow the view', code('neg_ring', bytes(3))),
            ('figures stay on the blue screen', code('neg_blue', b'\xC3')),
            ('a shot in another colour', code('neg_shot', bytes([RED]), 1)),
            ('dark white in red', red())]


# ---- auto ---------------------------------------------------------------------------------------------------------------
def build(z80, out, name, say=print):
    from . import nextboot
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    tail = (TAIL, TAIL + MAX_TAIL)
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = nextboot.check(plain, str(z80), None, tail)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False))):
        p = Patch(**kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = nextboot.check(f, str(z80), p, tail)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or p
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    toggles.update(seethrough.toggle(name + '.nex'))            # the original's own black figures: the plain build
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


NEG_FRAMES = 1500                               # not-address: frames of a negative control's replay
COLLECT = 6                                     # not-address: states of each kind for the unit tests


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on Layer 2, cell by cell with the game\'s own composer)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join(sorted({'%s %s' % (k[0], COLOUR_NAMES[k[2] if k[1] == BLACK else k[1]])
                                             for k in list(KINDS.values()) + list(SINGLE.values())})))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=COLLECT)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u['picture ok']:
            fails['no unit case ran'] = 1
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            if not hit:
                q.make(([0] * hwaddr.SCREEN + list(states[0][2])).__getitem__)
                hit = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True))
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:240])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d cells, %d scroll steps, %d figure pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['cells compared'], c['scroll steps'], c['figure pixels compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'cells compared', 'scroll steps', 'figure pixels compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

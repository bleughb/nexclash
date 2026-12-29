"""Draconus (Zeppelin Games, 48K): every figure as a hardware sprite over the game's own screen. Facts and design:
games/draconus.md; hooks: asm/draconus_hooks.asm; the game's places: docs/sites/draconus.json.

The game draws figures into a back buffer, copies it to the screen and restores what each figure covered. The build writes NOP over
the drawer's one store, so the buffer holds no figure; everything else of the drawer runs, and the restore writes back what it
saved. Hooks note every figure (frame, place, turned) and show the noted ones as sprites behind the copy. The pictures are
not carried: a recipe (startpics.py) makes their patterns at start-up from the game's own bytes: 4 bits a dot, 1 body, 2 inside (an
enclosed place of at most SMALL dots), 3 outline (up, down, left, right); entries 4-15 free for painting. One colour a kind.

Verify: at every patched place the original and the patched code from the same recorded state: registers with R, memory; the drawer
leaves the buffer as it was; the sprite layer behind the copy dot for dot against the figures the ORIGINAL's drawer was given
(the picture its table entry names at that call, its place), never against the build's lists or patterns.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'draconus'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: alt ROM image 1; the asm's PG_HOOK, PG_PAT
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern
OTHERS, NPIC, MOST, HALF = 35, 35 + 104, 24, 64         # not-address: as in the asm

PLAYER, OTHER, ENTRY = S('local.draw.player'), S('local.draw.other'), S('local.draw.entry')
STORE = S('local.draw.store') + 6               # not-address: the drawer's LD (DE),A
COPY, CLEAR, CLS, CLS2 = S('local.copy.jp'), S('local.clear.jp'), S('local.cls.jp'), S('local.cls.call')
BODY_COPY, BUFFER, TICKS = S('local.copy.body'), S('local.buffer'), S('local.var.ticks')
TAB_PLAYER, TAB_OTHER, PLACE, TURNED = S('local.tab.player'), S('local.tab.other'), S('local.var.place'), S('local.var.turned')
BUF_END = BUFFER + 30 * 176     # not-address: 30 bytes a line, 176 lines

# place, entry, name, opcode, original instruction
HOOKS = ((PLAYER, 't_player', "the player's parts", 0xCD), (OTHER, 't_other', 'other figures', 0xCD),
         (COPY, 't_copy', 'copies', 0xC3), (CLEAR, 't_clear', 'view clears', 0xC3), (CLS, 't_cls', 'screen clears', 0xC3),
         (CLS2, 't_cls', 'second screen clears', 0xCD))
SITE_OF = {PLAYER: 'local.draw.player', OTHER: 'local.draw.other', COPY: 'local.copy.jp', CLEAR: 'local.clear.jp',
           CLS: 'local.cls.jp', CLS2: 'local.cls.call'}
NAMES = {a: n for a, _e, n, _o in HOOKS}
PCS = tuple(NAMES) + (ENTRY,)
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in

BODY, INSIDE, OUTLINE = 1, 2, 3
SMALL = 24                      # not-address: dots of an enclosed place that is still the figure's own inside
KINDS = ('player', 'lizard', 'molecule', 'bubble', 'bird', 'diamond', 'spider', 'claw', 'flame', 'explosion', 'head', 'skull',
         'fish', 'dart', 'sparkle', 'ring')
# the Spectrum's own colours as the Next's bytes: calm, bright only for small effects and the player, who is this green in the game's panel
GREEN, MAGENTA, CYAN, RED, WHITE, BRED, BYELLOW, BWHITE = 0x1C, 0xA2, 0x16, 0xA0, 0xB6, 0xE0, 0xFC, 0xFF      # not-address: a plain number
COLOUR = dict(player=GREEN, lizard=MAGENTA, molecule=MAGENTA, bubble=CYAN, bird=CYAN, diamond=CYAN, spider=RED, claw=RED,
              flame=BRED, explosion=BYELLOW, head=RED, skull=WHITE, fish=WHITE, dart=WHITE, sparkle=BWHITE, ring=BWHITE)
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
VIEW = (0, 16, 240, 192)        # not-address: the view: x0, y0, x1, y1


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_draconus(snap):
    return T.accepts(snap)


def word(m, a):
    return m[a] | m[a + 1] << 8


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def bits(get, a, w, lines):
    np = _np()
    out = np.array([[get(a + y * w + i) for i in range(w)] for y in range(lines)], np.uint8)
    return np.unpackbits(out, axis=1).astype(bool)


def _near(ink):
    np = _np()
    near = np.zeros_like(ink)
    near[1:] |= ink[:-1]
    near[:-1] |= ink[1:]
    near[:, 1:] |= ink[:, :-1]
    near[:, :-1] |= ink[:, 1:]
    return near


def look(ink, how):
    """Dots with one dot of margin -> 0 nothing, 1 body, 2 inside, 3 outline. how: 'solid' (enclosed places of at most SMALL dots
    are the inside, larger ones are outlined and see-through), 'glass' (every enclosed place stays open: the bubble), 'scatter'
    (fading dots: the body alone)"""
    np = _np()
    if how == 'scatter':
        return np.where(ink, BODY, 0).astype(np.uint8)
    inside = np.zeros_like(ink)
    if how == 'solid':
        for n, (x, y) in startpics.closed(ink):
            if n <= SMALL:
                inside |= _fill(~ink, x, y)
    return np.where(ink, BODY, np.where(inside, INSIDE, np.where(_near(ink), OUTLINE, 0))).astype(np.uint8)


def _fill(free, x, y):
    np = _np()
    out = np.zeros_like(free)
    out[y, x] = True
    todo = [(y, x)]
    for y, x in todo:
        for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= q[0] < free.shape[0] and 0 <= q[1] < free.shape[1] and free[q] and not out[q]:
                out[q] = True
                todo.append(q)
    return out


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


class Art:
    """Every picture's patterns, its entry for the hooks and its list of pieces. cmap: {(name, line, byte): 8 entries}."""

    def __init__(self, get, pictures, table_at, cmap=None):
        np = _np()
        self.patterns, self.at, self.boxes, self.ink, self.byidx = [], {}, {}, {}, {}
        index, table, lists = bytearray(2 * NPIC), bytearray(), bytearray()
        lists_at = table_at + 8 * len(pictures)
        for n, (idx, place, w, lines, kind, how) in enumerate(pictures):
            a, name = int(place, 16), '%s:%d' % (kind, idx)
            ink = bits(get, a, w, lines)
            pic = look(np.pad(ink, 1), how)
            for (nm, y, b), v in (cmap or {}).items():
                if nm == name:
                    for i in range(8):
                        if 8 * b + i < pic.shape[1] and pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            first, spots = len(self.patterns), pieces(np.where(pic > 0, 1, _near(pic > 0)))     # room for an outline, shown or not
            big = np.pad(pic, ((0, 16), (0, 16)))
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                self.patterns.append(bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel()))
            self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots)])
            self.boxes[name], self.ink[name] = pic, ink
            self.byidx[idx] = (name, len(spots))
            index[2 * idx:2 * idx + 2] = (table_at + 8 * n).to_bytes(2, 'little')
            table += bytes([len(spots), KINDS.index(kind) << 4, 8 * w, 0xFF]) + first.to_bytes(2, 'little') + \
                (lists_at + len(lists)).to_bytes(2, 'little')
            for x, y in spots:
                lists += bytes([x - 1 & 255, y - 1 & 255])
        self.index, self.table = bytes(index), bytes(table + lists)


def recipe(art, pictures, cmap):
    """The same patterns as steps for the start-up (startpics.py)"""
    np = _np()
    ink, closed, line = 1, 2, 4

    def solid(q):
        q.near(ink, ink | closed, line)
        q.map({ink: BODY, closed: INSIDE, line: OUTLINE}, 0)

    def scatter(q):
        q.map({ink: BODY}, 0)
    r = startpics.Recipe(printer=True)          # some pictures lie in the printer buffer
    r.dest(PAT_PAGE // 2)
    for idx, place, w, lines, kind, how in pictures:
        name = '%s:%d' % (kind, idx)
        r.size(8 * w + 2, lines + 2)
        r.read(ink, int(place, 16), w, lines, x=1, y=1)
        if how == 'solid':
            gaps = [at for n, at in startpics.closed(np.pad(art.ink[name], 1)) if n <= SMALL]
            if gaps:
                r.fill(gaps, ink | closed, 0, closed)
        r.piece(*(('scatter', scatter) if how == 'scatter' else ('solid', solid)))
        painted = [(8 * b, y, v) for (n, y, b), v in (cmap or {}).items() if n == name and any(v)]
        if painted:
            r.paint(painted)
        r.cut([(x, y) for x, y, _n in art.at[name][1]])
    return r


def palette():
    out = bytearray()
    for k in KINDS:
        out += bytes((0, COLOUR[k], 0, 0)) + bytes(FREE)
    return bytes(out)


class Patch:
    name = 'Draconus figures -> hardware sprites over the game\'s own screen (pictures made at start-up)'
    uses_printer_buffer = True          # pictures live at 0x5B00: the tail must not go there
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = 0xBFA6                  # not-address: 90 free bytes behind the game's data
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset) or 'palette': bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        if 'neg_ix' in self.poke:                                       # the one planted fault in the ROM's entries
            at = y['neg_ix'] - y['ROM_ORG']
            self.rom_code = self.rom_code[:at] + self.poke['neg_ix'] + self.rom_code[at + 2:]
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        pal = bytearray(palette())
        for i, v in self.poke.get('palette', {}).items():
            pal[i] = v
        self.stub_extra = bytes(setup) + bytes(pal)
        self.sites = []
        for a, e, _n, op in HOOKS:
            if a not in unhook:
                self.sites.append((a, T.expected(SITE_OF[a])[:3], bytes([op]) + y[e].to_bytes(2, 'little')))
        if STORE not in unhook:
            self.sites.append((STORE, T.expected('local.draw.store')[6:7], b'\0'))
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        y = self.syms
        pictures = self.prof['pictures']
        self.art = art = Art(lambda a: ram[a - RAM], pictures, y['t_pics'], self.cmap)
        page = bytearray(self.code[:y['t_index']])
        page += art.index
        page += art.table
        page[y['v_count']] = len(pictures)
        for k, v in self.poke.items():
            if k in ('palette', 'neg_ix'):
                continue
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE:
            raise ValueError('the lists do not fit: %d bytes' % len(page))
        data = b''.join(art.patterns)
        n = -(-len(data) // RAM)
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0')}
        for i in range(2 * n):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.start_pictures = recipe(art, pictures, self.cmap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages) + 1, 2):
            self.extra_banks[p // 2] = self.pages.get(p, bytes(PAGE)) + self.pages.get(p + 1, bytes(PAGE))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Draconus patch expects a 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for s in T.check(_view(ram)):
            raise ValueError('not the Draconus program this was made from: site %s holds %s, expected %s' % (s[0], s[2], s[1]))
        self.set_art(ram)
        self.ram = bytes(ram)
        for a, _old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/draconus_colours.json'    # a painted colour map; none yet

RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(14, 15, 16, 17), count=429, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (one dot of margin round it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for idx, place, w, lines, kind, _how in load_profile()['pictures']:
        d.update(('%s:%d' % (kind, idx)).encode() + bits(peek, int(place, 16), w, lines).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'draconus-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(HOOK_PAGE // 2, b'')[:64] != p.code[:64]:
        raise ValueError('not a Draconus sprite build of this version')
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    from .recolour import banks
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    have = banks(nex)
    new = {b: p.extra_banks[b] for b in range(PAT_PAGE // 2, max(p.extra_banks) + 1)}
    if any(len(have.get(b, b'')) != len(v) for b, v in new.items()):
        raise ValueError('not a Draconus sprite build of this version')
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


# ---- build -------------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        if label == 'Plain':
            patch.tail_addr = Patch.tail_addr
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, patch


# ---- the verifier -----------------------------------------------------------------------------------------------------------

def quick_run(mem, R, start, stop):
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0
        self.clip, self.clip_i = [0, 255, 0, 191], 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255
        elif reg == 0x1C and v & 2:             # not-address: NextReg number
            self.clip_i = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip[self.clip_i] = v
            self.clip_i = self.clip_i + 1 & 3

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % PAT == 0:
                self.loads += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, first colour, mirrored)] of those on show, later in front"""
        out = []
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBE != 0x80 or a[2] & 0x06:
                    raise ValueError('a sprite of another kind: %s' % a)
                y = a[1] + 256 * (a[4] & 1)
                if y >= 400:            # not-address: the nine bits' negative places
                    y -= 512
                x = a[0] + 256 * (a[2] & 1)
                if x >= 400:            # not-address: as above
                    x -= 512
                out.append((x - 32, y - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0, a[2] >> 3 & 1))
        return out

    def dots(self, place, mirrored=0):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
        return d[:, ::-1] if mirrored else d


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 256) at x, y, cut at the view"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(VIEW[1], y), min(VIEW[3], y + h), max(VIEW[0], x), min(VIEW[2], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.rom = bytes(rom48())
        rom = bytearray(self.rom)
        rom[patch.syms['ROM_ORG']:patch.syms['ROM_ORG'] + len(patch.rom_code)] = patch.rom_code
        self.build_rom = bytes(rom)
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.build_rom
        self.nx = Next(self.sim, patch, self.build_rom, speed=speed, fast=FAST)
        self.kinds = {p[0]: (p[4], p[5]) for p in patch.prof['pictures']}
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.noted, self.figs, self.looked, self.drawn_on = None, [], {}, []
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def reset(self):
        """A window's start: both sides know no figure"""
        self.nx.hook[:] = self.patch.pages[HOOK_PAGE]
        for a in self.nx.attrs:
            a[3] = 0
        self.noted, self.figs, self.drawn_on = None, [], []

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def patched(self, pc, R, mem, stop, interrupt=None):
        """-> error or None; the machine is left as the patched code leaves it. interrupt: inject one after so many instructions"""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 200000:                      # not-address: instruction budget
            p = r[24]
            if p == stop and n and r[12] == R[12] + (2 if stop == word(mem, R[12]) and pc in (COPY, CLEAR, CLS) else 0):
                self.depth, self.steps = R[12] - low, n
                return None
            if p == BODY_COPY and nx.slots == {0: 0xFF, 1: 0xFF}:       # the game's own copy: on the fast simulator
                back = word(m, r[12])
                m2, r2 = quick_run(m, list(r), p, back)
                m[RAM:] = m2[RAM:]
                r[:] = r2
                continue
            ops[m[p]]()
            n += 1
            if interrupt is not None and n >= interrupt and r[26]:
                self.interrupt(sim)
                interrupt = None
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def interrupt(self, sim):
        """An IM 2 interrupt taken now"""
        m, r = sim.memory, sim.registers
        r[12] = r[12] - 2 & 0xFFFF
        m[r[12]], m[r[12] + 1] = r[24] & 255, r[24] >> 8
        r[24] = word(m, (r[14] << 8 | 0xFF) & 0xFFFF)
        r[15] = r[15] & 0x80 | (r[15] + 1) & 0x7F
        r[26] = 0

    def drawer(self, R, mem):
        """The drawer with its store left out: the same registers, the same memory but the buffer, which stays as it was"""
        back = word(mem, R[12])
        (m1, r1) = quick_run(mem, R, ENTRY, back)
        two = bytearray(mem)
        for a, _old, new in self.patch.sites:
            if a == STORE:
                two[a] = new[0]
        (m2, r2) = quick_run(two, R, ENTRY, back)
        self.c['draws'] += 1
        if [r1[i] for i in CMP] != [r2[i] for i in CMP]:
            self.fail('the drawer leaves other registers', ([(i, r1[i], r2[i]) for i in CMP if r1[i] != r2[i]],))
        if bytes(m2[BUFFER:BUF_END]) != bytes(mem[BUFFER:BUF_END]):
            self.fail('the drawer still writes the buffer')
        a, b = bytearray(m1[RAM:]), bytearray(m2[RAM:])
        a[BUFFER - RAM:BUF_END - RAM] = b[BUFFER - RAM:BUF_END - RAM]
        a[STORE - RAM] = b[STORE - RAM]
        if a != b:
            self.fail('the drawer\'s memory differs', (['%04X' % (i + RAM) for i in range(len(a)) if a[i] != b[i]][:6],))

    def observe(self, R, mem):
        """The original's drawer is about to run: the figure it was given"""
        self.drawer(R, mem)
        if self.noted is None:
            return self.fail('a figure drawn by nobody we know', (word(mem, R[12]),))
        idx = self.noted
        self.noted = None
        a, hl = R[0], R[6] << 8 | R[7]
        e = hl + 4 * a
        w, lines, at = mem[e], mem[e + 1], word(mem, e + 2)
        d, y = R[4], R[5]
        if idx not in self.kinds:
            self.c['unlisted picture %d' % idx] += 1
            return
        kind, how = self.kinds[idx]
        ink = bits(lambda q: mem[q], at, w, lines)
        x = 8 * (d - 256 if d >= 128 else d)
        y = (y if y < 176 else y - 256) + 16          # not-address: the buffer's lines
        self.figs.append((idx, kind, how, ink, x, y, at, w, lines, R, hl))

    def want(self):
        np = _np()
        want = np.zeros((192, 256), np.uint16)
        for idx, kind, how, ink, x, y, *_r in self.figs:
            key = (ink.shape, how, np.packbits(ink).tobytes())
            pic = self.looked.get(key)
            if pic is None:
                pic = self.looked[key] = look(np.pad(ink, 1), how)
            first = KINDS.index(kind) << 4
            table = np.array([0, 256 * BODY + COLOUR[kind], 256 * INSIDE, 256 * OUTLINE], np.uint16)
            del first
            lay(want, table[pic], x - 1, y - 1)
        return want

    def have(self, shown):
        np, nx = _np(), self.nx
        have = np.zeros((192, 256), np.uint16)
        for x, y, place, first, mir in shown:
            d = nx.dots(place, mir)
            table = np.array([0] + [256 * e + nx.colour[first + e] for e in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
        return have

    def compare(self, mem, name):
        np, c = _np(), self.c
        shown = self.nx.sprites()
        want, have = self.want(), self.have(shown)
        c['sprite layers compared'] += 1
        c['sprite dots compared'] += int((want != 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        lines = np.zeros(192 + 128, np.int32)
        for _x, y, *_r in shown:
            lines[y + 64:y + 80] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        c['most patterns on show'] = max(c['most patterns on show'], len({s[2] for s in shown}))
        c['most figures'] = max(c['most figures'], len(self.figs))
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (name, int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x])))

    def passes(self, mem):
        """Behind a copy: every figure has its sprites; every 16th time, its body dots are those the original's drawer sets"""
        np, nx = _np(), self.nx
        shown = self.nx.sprites()
        want, got, i = [], [], 0
        for k, (idx, kind, _how, ink, x, y, at, w, lines, R, hl) in enumerate(self.figs):
            n = self.patch.art.byidx[idx][1]
            mine, i = shown[i:i + n], i + n
            want.append('%d' % k)
            if len(mine) == n:
                got.append('%d' % k)
            if self.c['copies'] % 16 == 1 and mine:
                clean = bytearray(self.drawn_on[k])
                back = word(clean, R[12])
                clean[BUFFER:BUF_END] = bytes(BUF_END - BUFFER)
                m2, _r = quick_run(clean, R, ENTRY, back)
                buf = np.unpackbits(np.frombuffer(bytes(m2[BUFFER:BUF_END]), np.uint8).reshape(176, 30), axis=1)
                theirs = np.zeros((192, 256), np.uint8)
                theirs[16:, :240] = buf
                body = np.zeros((192, 256), np.uint8)
                for sx, sy, place, _first, mir in mine:
                    lay(body, np.where(nx.dots(place, mir) == BODY, 1, 0).astype(np.uint8), sx, sy)
                self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(body))),
                             zip(*(v.tolist() for v in np.nonzero(theirs))))
        self.seen.add(self.frame, want, got)

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + bytes(m[RAM:]) if isinstance(m, bytearray) else self.rom + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
        self.step(pc, list(sim.registers), mem)

    def step(self, pc, R, mem, speed=None):
        if pc == ENTRY:
            n = len(self.figs)
            self.observe(R, mem)
            if len(self.figs) > n:
                self.drawn_on.append(mem)
            return None
        nx, c, name = self.nx, self.c, NAMES[pc]
        c[name] += 1
        if pc == PLAYER:
            self.noted = R[0]
        elif pc == OTHER:
            self.noted = OTHERS + (R[0] & 127)
        if self.collect and self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        stop = word(mem, R[12]) if pc in (COPY, CLEAR, CLS) else pc + 3
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0, loads = nx.real, nx.loads
        mo, ro = quick_run(mem, R, pc, stop)
        err = self.patched(pc, R, mem, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent)
        c['T most ' + name] = max(c['T most ' + name], round(spent - (ro[25] - R[25])))
        c['most patterns loaded at once'] = max(c['most patterns loaded at once'], nx.loads - loads)
        c['patterns loaded'] += nx.loads - loads
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x, _old, new in self.patch.sites:
            b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if pc == COPY:
            self.compare(mem, name)
            self.passes(mem)
            self.figs, self.drawn_on = [], []
        elif pc in (CLEAR, CLS, CLS2):
            self.figs, self.drawn_on = [], []
            c['sprites left after a clear'] += len(nx.sprites())
            if nx.sprites():
                self.fail('sprites left after a clear', (name, len(nx.sprites())))
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, windows=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


class Scene:
    """Made-up figures on the start state: the game's own code from the patched place to the drawer gives its registers"""

    def __init__(self, chk, ram):
        self.chk = chk
        self.m = bytearray(chk.rom) + bytearray(ram)
        self.sp = 0x63E0            # not-address: a stack where the game has its own

    def regs(self, sp):
        R = [0x55] * 29
        R[12], R[14], R[15], R[24], R[25] = sp, 0xFE, 0x22, 0, 0                  # not-address: I, R
        R[26], R[27], R[28] = 1, 2, 0
        return R

    def figure(self, idx, column, line, turned=0, speed=None):
        m = self.m
        m[self.sp - 2:self.sp] = (0x8000).to_bytes(2, 'little')         # not-address: made-up caller of the case
        R = self.regs(self.sp - 2)
        if idx < OTHERS:
            at, R[0] = PLAYER, idx
            m[PLACE], m[PLACE + 1], m[TURNED] = line & 255, column & 255, turned
        else:
            at, R[0] = OTHER, idx - OTHERS | 128 * turned
            R[4], R[5] = column & 255, line & 255
        self.chk.step(at, R, bytes(m), speed)
        got, R = quick_run(m, R, at, ENTRY)
        self.m = m = bytearray(got)
        self.chk.step(ENTRY, R, bytes(m))
        self.m = bytearray(quick_run(m, R, ENTRY, word(m, R[12]))[0])

    def plain(self, at, speed=None):
        m = self.m
        m[self.sp - 2:self.sp] = (0x8000).to_bytes(2, 'little')         # not-address: made-up caller of the case
        R = self.regs(self.sp - 2)
        if at == CLS2:
            R = self.regs(self.sp)
        self.chk.step(at, R, bytes(m), speed)


def interrupts(chk, states, every=1, enough=None):
    """An interrupt taken inside a hook, at every `every`th instruction of it, against the same interrupt taken in the original
    before the place: the same registers with R and memory, the game's counter one up in both. -> cases"""
    n = 0
    for pc, R, mem in states:
        stop = word(mem, R[12]) if pc in (COPY, CLEAR, CLS) else pc + 3
        chk.reset()
        if chk.patched(pc, R, mem, stop):
            continue
        total = chk.steps
        # the original with the interrupt taken first
        m = bytearray(mem)
        sim = chk.sim
        chk.nx.slot_to(0, 0xFF)
        from skoolkit import CSimulator
        s = CSimulator(m)
        for i in range(len(R)):
            s.registers[i] = R[i]
        s.registers[24] = pc
        chk.interrupt(s)
        s.registers[26] = R[26]
        s.run(s.registers[24], pc)
        s.run(pc, stop)
        ro, mo = list(s.registers), bytearray(s.memory)
        for k in range(1, total + 1, every):
            chk.reset()
            err = chk.patched(pc, R, mem, stop, interrupt=k)
            n += 1
            r = list(sim.registers)
            if err:
                chk.fail('interrupt: ' + err, (k,))
                continue
            d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i] and i != 26]
            a, b = bytearray(mo[RAM:]), bytearray(sim.memory[RAM:])
            for x, _old, new in chk.patch.sites:
                b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
            a[R[12] - STACK_MAX - RAM:R[12] - RAM] = b[R[12] - STACK_MAX - RAM:R[12] - RAM]
            if d:
                chk.fail('interrupt: registers differ', (pc, k, d))
            if a != b:
                chk.fail('interrupt: memory differs', (pc, k, ['%04X' % (i + RAM) for i in range(len(a)) if a[i] != b[i]][:6]))
            if word(sim.memory, TICKS) != (word(mem, TICKS) + 1) & 0xFFFF:
                chk.fail('interrupt: not counted once', (pc, k))
            if enough and sum(v for q, v in chk.c.items() if q.endswith('!')) >= enough:
                return n
    return n


def unit_tests(patch, states=(), enough=None, irq_every=7):
    """Every picture at every edge, turned and not, the player's and the others' places, the clears, four speeds; an interrupt
    inside the hooks. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    pics = [(p[0], p[2], p[3]) for p in patch.prof['pictures']]
    irqs = 0
    try:
        sc = Scene(chk, patch.ram)
        sc.plain(CLS)
        sc.figure(1, 4, 60)
        sc.figure(1, 10, 60, 1, speed=1)
        sc.figure(OTHERS + 25, 20, 40, speed=2)
        sc.figure(OTHERS + 25, 24, 40, 1, speed=3)
        sc.plain(COPY)
        sc.plain(COPY)          # nothing drawn: the sprites go
        sc.figure(2, 12, 80)
        sc.plain(COPY)
        sc.plain(CLEAR)
        sc.figure(3, 12, 80)
        sc.plain(COPY)
        sc.plain(CLS)
        sc.figure(3, 12, 80)
        sc.plain(COPY)
        sc.plain(CLS2)
        # every picture at the four edges, turned and not
        for n, (idx, w, lines) in enumerate(pics):
            if full():
                break
            for k, (col, line) in enumerate(((0, 0), (30 - w, 176 - lines), (256 - 1 - n % 2, 200 + n % 50), (29, 170))):
                sc.figure(idx, col, line, (n + k) & 1, speed=n % 4)
            sc.plain(COPY)
        # many figures: the pattern memory runs round
        big = sorted(pics, key=lambda q: -q[1] * q[2])
        for j in range(0, len(big), 9):
            if full():
                break
            for k, (idx, w, lines) in enumerate(big[j:j + 9]):
                sc.figure(idx, (k * 3) % 27, 20 + 14 * k, k & 1)
            sc.plain(COPY)
        if states:
            got = [s for s in states if s[0] in (PLAYER, OTHER, COPY, CLEAR)]
            picked = []
            for kind in (PLAYER, OTHER, COPY, CLEAR, CLS):
                picked += [s for s in states if s[0] == kind][:1]
            irqs = interrupts(chk, picked or got, irq_every, enough)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values()) + chk.c['draws']
    u['interrupts inside a hook'] = irqs
    u['most sprites'], u['most patterns on show'] = chk.c['most sprites'], chk.c['most patterns on show']
    return u


NOP3 = b'\0\0\0'
NEGATIVES = (('the player\'s parts are not noted', dict(poke={'neg_player': NOP3})),
             ('the other figures are not noted', dict(poke={'neg_other': NOP3})),
             ('no sprites behind the copy', dict(poke={'neg_copy': NOP3})),
             ('sprites stay on over the view\'s clear', dict(poke={'neg_clear': NOP3})),
             ('sprites stay on over the screen clear', dict(poke={'neg_cls': NOP3})),
             ('the list is never emptied', dict(poke={'neg_keep': NOP3})),
             ('sprites no longer used stay', dict(poke={('neg_off', 3): NOP3 + b'\0'})),
             ('a picture one row off', dict(poke={('neg_y', 1): b'\x31'})),
             ('IX is lost', dict(poke={'neg_ix': b'\xdd\x23'})),
             ('a turned picture stands wrong', dict(poke={'neg_mirx': b'\x19\0'})),
             ('the player\'s colour is another', dict(poke={'palette': {1: 0x16}})),
             ('the drawer still writes the buffer', dict(unhook=(STORE,))),
             ('the player\'s draws have no hook', dict(unhook=(PLAYER,))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**dict(k)), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------

SHORTEST = 2500
VIS_METHOD = 'figure dots in the game\'s back buffer at every draw: how many the build leaves there, the original beside it'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure a sprite, its pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['draws']:
            fails['nothing checked'] = 1
        if c['sprites left after a clear']:
            fails['sprites left after a clear'] = c['sprites left after a clear']
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own, source='screen')
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d with an interrupt inside a hook, every picture at the edges -> %s' % (
            u['unit cases'], u['interrupts inside a hook'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s, %d draws; %d sprite layers, %d dots; most figures %d, sprites %d, on a line %d, patterns on show %d, loaded at once %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in NAMES.values()), c['draws'],
            c['sprite layers compared'], c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'],
            c['most patterns on show'], c['most patterns loaded at once'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T added by a hook at 28 MHz as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in NAMES.values() if c[k]), c['stack, most bytes']))
        say('            unlisted pictures: %s' % (sorted(k.split()[-1] for k in c if k.startswith('unlisted picture')) or 'none'))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['draws'], 0, c['draws']]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

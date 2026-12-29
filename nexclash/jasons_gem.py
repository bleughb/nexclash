"""Jason's Gem (48K) - engine 'jasons_gem': every moving figure as hardware sprites over the game's own screen.
Facts and design: games/jasons_gem.md; hooks: asm/jasons_gem_hooks.asm; the game's places: docs/sites/jasons_gem.json
(no game address stands in this module).

Overlay: the game's plotters still draw the screen as the original (no store changed). Hooks at the three callers of the
overwrite plotter and at the four draws of the XOR plotter show each figure as sprites; the screen clears and the wipe of the
man at the end of his last walk hide them. Five figures: the man, the lander, the craft, and the XOR pair (two creatures).
Pictures: all 37 are made here from the game's own graphic bytes at build time as 4-bit patterns (78, all in the sprite memory from the
start: nothing is uploaded while the game runs): 1 ink, 2 the inside, 3 the 1-pixel outline, 4-15 free for paint.
Memory: every byte the hooks write is in the hook page (the stub bank's upper 8K page), mapped at slot 0 only inside the
hooks; the game's RAM holds the site patches and constant entry stubs only. An interrupt inside a hook lands on the page's
0x0038 (p_isr): marked pending, R left as it was; the stub's exit runs the ROM handler there (s_pend), so none is lost
and R counts it as the original does.
Verify: at every hook site the original code and the patched code from the same recorded state up to the instruction after
the patched ones (every register, R included, and memory: the game goes on from one and the same state), and the sprites
against a model of the figures made from the graphic bytes in that state (pixels, parts, depth); at the frames' ends no figure
may stand where the original's screen no longer shows it; the stubs and the ROM unchanged, slot 0 given back; a unit case takes
an interrupt inside each kind of hook against the original taking it at the hook's return.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hwaddr, runchecks, scenerypaint, seethrough, sitetable, startauto, startpics, tailplace, visiblecheck
from .z80tonex import rom48
from .hooklib import CMP_R as CMP

TREG = 25                       # not-address: SkoolKit's T register index
IFF_REG = 26                    # not-address: SkoolKit's IFF register index
GAME = 'jasons_gem'

T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
SCREEN, SCREEN_SIZE = hwaddr.SCREEN, hwaddr.SCREEN_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin (stub bank)
STUB = S('scratch.area')
STUB_LEN = 1536                 # not-address: bytes of scratch.area
PAGE8K = 0x2000                 # not-address: one 8K page
PAGE, ROMPG = 21, 0xFF          # not-address: z80tonex.STUB_PAGE_HI, the ROM in slot 0
ALT_PAGE, ALT_ORG, REGBLOCK = 24, 0x2000, 0x386E      # not-address: the upper half of Sinclair's ROM, the start-up's registers in it
PATBANK = 11                    # not-address: the extra bank of patterns (asm PATPAGE = its first page)
WINDOW, SLOT5 = 0xA000, 5       # not-address: slot 5, the setup's window on the patterns, and the 48K's page there
IM1 = 0x0038                    # not-address: the IM 1 vector (ROM; the hook page's own while it is in slot 0)
NFIG, FSPR, PAT = 5, 4, 128     # not-address: figures, sprites a figure, bytes a pattern
INK, INSIDE, RING = 1, 2, 3     # palette entries (asm pal): white (not bright), blue, blue
PALETTE = {INK: 0xB6, INSIDE: 0x02, RING: 0x02}     # not-address: RRRGGGBB, the game's own white ink on blue paper

E8, E16, E32, XENTRY = S('local.fig8.entry'), S('local.fig16.entry'), S('local.fig32.entry'), S('local.xor.entry')
XDRAWS = {S('local.xor.call2'): 3, S('local.xor.call3'): 3, S('local.xor.call5'): 4, S('local.xor.call6'): 4}   # site -> figure
CLEAR_NAMES = ('screen.clear', 'local.clear.title', 'local.clear.lost', 'local.clear.over', 'local.clear.won', 'local.clear.menu')
CLEARS = tuple(S(n) for n in CLEAR_NAMES)
WIPE = S('local.man.wipe')
POS8, BIT8, GFX8 = S('local.fig8.pos'), S('local.fig8.bit'), S('local.fig8.gfx')
POS16, BIT16, GFX16 = S('local.fig16.pos'), S('local.fig16.bit'), S('local.fig16.gfx')
POS32, BIT32, GFX32 = S('local.fig32.pos'), S('local.fig32.bit'), S('local.fig32.gfx')
ENTRY = {E8: 'man', E16: 'lander', E32: 'craft'}
PLOTS = ('man', 'lander', 'craft', 'creature')
FIGURE = {'man': 0, 'lander': 1, 'craft': 2}
KIND = dict(ENTRY)
KIND.update({a: 'creature' for a in XDRAWS})
KIND.update({a: 'clear' for a in CLEARS})
KIND[WIPE] = 'wipe'
INTERIORS = tuple(a + k for a in KIND for k in (1, 2))
SEQUELS = {E16 + 1: E16, E16 + 2: E16 + 1}      # one-byte PUSHes inside the patched site

# every picture of the game: the man's 8 (walking right and left), the lander's 4, the craft, 8 creatures of 3 (100 bytes apart)
MAN, LANDER, CREATURES = S('local.gfx.man'), S('local.gfx.lander'), S('local.gfx.creatures')
PICTURES = ([('man', k, MAN + 16 * k) for k in range(8)] + [('lander', k, LANDER + 32 * k) for k in range(4)] + [('craft', 0, GFX32)]
            + [('creature', 3 * i + k, CREATURES + 100 * i + 32 * k) for i in range(8) for k in range(3)])


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'jasons_gem.json')


def load_profile():
    with open(_profile_path(), encoding='utf-8') as f:
        return json.load(f)


def is_jasons_gem(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------------------------------
# the pictures (from the graphic bytes)
# ---------------------------------------------------------------------------------------------------------------------

def rows_at(kind, g, get):
    """The 16 rows of a graphic as its caller hands them to the plotter."""
    if kind == 'man':
        return [[get(g + r)] for r in range(16)]
    if kind == 'lander':
        return [[get(g + 16 * (r >> 3) + 8 * k + (r & 7)) for k in range(2)] for r in range(16)]
    if kind == 'craft':
        return [[get(g + 32 * (r >> 3) + 8 * k + (r & 7)) for k in range(4)] for r in range(16)]
    return [[get(g + 2 * r + k) for k in range(2)] for r in range(16)]


_VALUES = {}


def values(rows):
    """-> {(x, y): palette entry} from the graphic's corner: the ink; the inside (ink somewhere left and right in the row and
    above and below in the column); the outline, 1 pixel up, down, left and right of both."""
    key = bytes(b for r in rows for b in r) + bytes([len(rows[0])])
    if key not in _VALUES:
        wid = 8 * len(rows[0])
        ink = {(c, r) for r in range(16) for c in range(wid) if rows[r][c >> 3] & 0x80 >> (c & 7)}
        out = {p: INK for p in ink}
        xs, ys = collections.defaultdict(list), collections.defaultdict(list)
        for x, y in ink:
            xs[y].append(x)
            ys[x].append(y)
        for y in xs:
            for x in range(min(xs[y]), max(xs[y])):
                if (x, y) not in ink and x in ys and min(ys[x]) < y < max(ys[x]):
                    out[x, y] = INSIDE
        out.update({p: RING for p in figoutline.outline(out)})
        _VALUES[key] = out
    return _VALUES[key]


def grid(v):
    """A picture's box -> (left, top, columns, rows of 16 x 16 sprites)."""
    x0, y0 = min(x for x, _ in v), min(y for _, y in v)
    return x0, y0, (max(x for x, _ in v) - x0) // 16 + 1, (max(y for _, y in v) - y0) // 16 + 1


class Art:
    """The pattern bytes, the hooks' picture table and each picture's place in them. cmap: a colour map (docs/COLOURS.md):
    KIND:picture:line,byte of its box -> eight values 1-15 (0 = the default); see: the creatures left to the game's own drawing."""

    def __init__(self, get, cmap=None, see=False):
        pats, lib, self.at, self.val, known = bytearray(), bytearray(), {}, {}, set()
        for kind, n, g in PICTURES:
            v = values(rows_at(kind, g, get))
            x0, y0, cols, rows = grid(v)
            first = len(pats) // PAT
            self.at['%s:%d' % (kind, n)] = (cols, list(range(first, first + cols * rows)))
            self.val[g] = v
            lib += g.to_bytes(2, 'little') + bytes([first, x0 + 32, y0 + 32, (cols == 2) | (rows == 2) << 1])
            box = {}
            for (x, y), e in v.items():
                key = '%s:%d:%d,%d' % (kind, n, y - y0, (x - x0) >> 3)
                known.add(key)
                box[x - x0, y - y0] = (cmap[key][(x - x0) & 7] if cmap and key in cmap else 0) or e
            if see and kind == 'creature':
                box = {}
            for r in range(rows):
                for c in range(cols):
                    pats += bytes(box.get((16 * c + x, 16 * r + y), 0) << 4 | box.get((16 * c + x + 1, 16 * r + y), 0)
                                  for y in range(16) for x in range(0, 16, 2))
        lost = sorted(set(cmap or ()) - known)
        if lost:
            raise ValueError('colour map keys that are no part of a picture: %s' % lost[:4])
        self.pats, self.lib = bytes(pats), bytes(lib)


class _View:
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


class Patch:
    name = "Jason's Gem: the figures as hardware sprites over the game's own screen (overlay, RAM stubs)"
    uses_printer_buffer = True          # the game keeps its figure records in 0x5B00-0x5BFF
    keep_printer_buffer = True
    setup_call = SETUP_ORG

    def __init__(self, prof=None, cmap=None, see=False):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs = bytes.fromhex(h['stubs'])
        self.hooks = bytearray.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.syms['stubs'] != STUB or len(self.stubs) > STUB_LEN:
            raise ValueError('the stubs are not assembled into scratch.area')
        if self.syms['page'] != 0 or len(self.hooks) > PAGE8K:
            raise ValueError('the hook page is not assembled at slot 0 in one 8K page')
        self.tail_addr = None
        # Sinclair's ROM as the build's own (as tailplace.PlainAltrom): the game calls BEEPER (0xC2D0), which NextZXOS's ROM continues
        # in a second ROM
        self.page = rom48()[ALT_ORG:][:PAGE8K]
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, REGBLOCK), (REGBLOCK, REGBLOCK + 20), True
        self.cmap, self.see, self.art, self.pats = cmap, see, None, b''
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        call = lambda t: b'\xCD' + t.to_bytes(2, 'little')
        hook = {'local.fig8.entry': jp(self.syms['e_f8']), 'local.fig16.entry': jp(self.syms['e_f16']),
                'local.fig32.entry': jp(self.syms['e_f32']), 'local.man.wipe': call(self.syms['e_off'])}
        hook.update({'local.xor.call%d' % i: call(self.syms['e_x']) for i in (2, 3, 5, 6)})
        hook.update({n: call(self.syms['e_clr']) for n in CLEAR_NAMES})
        self.set_sites([(S(n), T.expected(n)[:3], new) for n, new in hook.items()])

    def set_sites(self, sites):
        self.sites = sites
        self.psite = {a + k: b for a, old, new in sites for k, b in enumerate(new)}

    @property
    def hook_page_data(self):
        return bytes(self.hooks)

    @property
    def extra_banks(self):
        return {PATBANK: self.pats.ljust(RAM, b'\0'), ALT_PAGE // 2: bytes(self.page) + bytes(PAGE8K)}

    def set_art(self, get):
        self.art = Art(get, self.cmap, self.see)
        self.pats = self.art.pats
        at = self.syms['LIB']
        if at + len(self.art.lib) != len(self.hooks):
            raise ValueError('the picture table does not fit its place in the hook page')
        self.hooks[at:] = self.art.lib
        self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and (
            lambda: {PATBANK: Art(get, {}, self.see).pats.ljust(RAM, b'\0')}))

    def apply(self, snap):
        if snap.is128:
            raise ValueError("Jason's Gem patch expects the 48K snapshot")
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError("not the Jason's Gem dump: site %s holds %s, expected %s" % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('original bytes differ at %04X' % a)
        if any(ram[STUB - RAM:STUB - RAM + STUB_LEN]):
            raise ValueError('scratch.area is not free (zero) in this dump')
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        ram[STUB - RAM:STUB - RAM + len(self.stubs)] = self.stubs
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.tail_info = tailplace.place(self, snap, True)


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------

COLOURS = 'docs/profiles/jasons_gem_colours.json'       # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PATBANK,), count=78, body=INK, inside=INSIDE, outline=RING),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (its outline included); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p)


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' graphics."""
    data = bytes(b for kind, _n, g in PICTURES for r in rows_at(kind, g, peek) for b in r)
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'jgem-1: KIND:picture:line,byte',
            'inputs': hashlib.md5(data).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks, splice
    have, p = banks(nex), Patch()
    ram = have[5] + have[2] + have[0]
    if PATBANK not in have or ram[STUB - RAM:STUB - RAM + len(p.stubs)] != p.stubs:
        raise ValueError("not a Jason's Gem sprite build of this version")
    art = Art(lambda a: ram[a - RAM], cmap)
    out, changed = splice(nex, {PATBANK: art.pats.ljust(RAM, b'\0')})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    from .recolour import banks
    have = banks(nex)
    ram = have[5] + have[2] + have[0]
    return Art(lambda a: ram[a - RAM]).at


# ---- the builds -----------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain and the sprite build and the see-through option, with their boot checks. -> (ok, patch)"""
    from . import z80tonex as zt
    from .nextboot import check
    cmap, good, patches = colour_map(), True, []
    for label, tail, patch in (('Plain', '', None), ('Sprites', '_sprites', Patch(cmap=cmap)), ('See', '_seethrough', Patch(cmap=cmap, see=True))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail_at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), tail_at) + check(path, z80, copy.deepcopy(patch), tail_at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if patch:
            good = startpics.told(path, patch, say) and good
        patches.append(patch)
    return good, patches[1]


# ---------------------------------------------------------------------------------------------------------------------
# the model of the figures
# ---------------------------------------------------------------------------------------------------------------------

def screen_xy(addr):
    o = addr - SCREEN
    return (o & 31) * 8, (o >> 8 & 7) | (o >> 2 & 0x38) | (o >> 5 & 0xC0)


def bit_x(c):
    for k in range(8):
        if c & (0x80 >> k):
            return k
    return 8


def figure_at(pc, m, R):
    """-> (figure number, graphic, screen address, start bit, rows) at a hook site, from the game's own memory and registers."""
    w = lambda a: m[a] | m[a + 1] << 8
    kind = KIND[pc]
    if kind == 'creature':
        g, addr, bit, f = R[4] << 8 | R[5], R[6] << 8 | R[7], 0x80, XDRAWS[pc]
    else:
        g, addr, bit = {'man': lambda: (w(GFX8), w(POS8), m[BIT8]), 'lander': lambda: (w(GFX16), w(POS16), m[BIT16]),
                        'craft': lambda: (GFX32, w(POS32), m[BIT32])}[kind]()
        f = FIGURE[kind]
    return f, g, addr, bit, rows_at(kind, g, lambda a: m[a & 0xFFFF])


def placed(rows, addr, bit):
    x0, y0 = screen_xy(addr)
    x0 += bit_x(bit)
    return {(x0 + x, y0 + y): v for (x, y), v in values(rows).items()}


_SPR = {}


def sprite_pixels(nm, ids):
    """-> ({(x, y): entry} the given hardware sprites show, problems)."""
    out, bad = {}, []
    for i in ids:
        a = nm.attrs[i]
        if not a[3] & 0x80:
            continue
        if a[2] & 0xFE or not a[3] & 0x40 or a[4] & 0xBF != 0x80:
            bad.append('sprite attribute form %02X %02X %02X' % (a[2], a[3], a[4]))
        at = PAT * ((a[3] & 63) << 1 | a[4] >> 6 & 1)
        d = bytes(nm.pattern[at:at + PAT])
        if d not in _SPR:
            _SPR[d] = [(2 * (k & 7) + j, k >> 3, v) for k, b in enumerate(d) for j, v in ((0, b >> 4), (1, b & 15)) if v]
        x, y = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32
        out.update({(x + p, y + q): v for p, q, v in _SPR[d]})
    return out, bad


class Model:
    """What the sprites should be: each figure's shown pixels, and the order they were drawn in."""

    def __init__(self):
        self.img = {}                   # figure -> {(x, y): entry}
        self.order = list(range(NFIG))  # the last drawn on top
        self.gone = collections.Counter()   # figure -> checks in a row its ink is no longer on the original's screen


def shown(nm):
    return sum(1 for a in nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------------------------------
# machines
# ---------------------------------------------------------------------------------------------------------------------

_PSIM = []
_PG = [0]                       # writes below this address land (0x2000 while the hook page is at slot 0, else none)


def paged_simulator():
    """SkoolKit Simulator whose writes below 0x4000 land only in slot 0 while the hook page is there (_PG); the ROM
    drops them as the Next does (the XOR plotter XORs past 0xFFFF into the ROM). Built once per process."""
    if not _PSIM:
        import re
        import types
        import skoolkit.simulator as sm
        src = open(sm.__file__).read()
        new, n = re.subn(r'\b(\w+) > 0x3FFF', r'(\1 > 0x3FFF or \1 < _PG[0])', src)
        if not n:
            raise RuntimeError('SkoolKit simulator.py has no "> 0x3FFF" write guard: check requirements.txt')
        mod = types.ModuleType('sim_jg_paged')
        mod.__dict__.update({'__name__': 'sim_jg_paged', '_PG': _PG})
        exec(compile(new, 'sim_jg_paged', 'exec'), mod.__dict__)
        _PSIM.append(mod.Simulator)
    return _PSIM[0]


class PagedNM(object):
    """Mixin for hooklib.NextModel: slot 0 is the hook page while NR 0x50 selects PAGE, the ROM otherwise. The bound
    simulator's memory 0x0000-0x1FFF is swapped at each switch (the page kept in self.page)."""

    def nextreg(self, reg, v):
        if reg == 0x40:
            self.palix = v
        elif reg == 0x41:                       # an 8-bit palette write, auto-increment
            self.pal[self.palix & 255] = v
            self.palix += 1
        elif reg == hwaddr.NR_MMU0 + 5 and v != SLOT5:      # the setup's window on the patterns
            self.sim.memory[WINDOW:WINDOW + PAGE8K] = self.bank[(v - 2 * PATBANK) * PAGE8K:][:PAGE8K]
        if reg == hwaddr.NR_MMU0:
            cur, mem = self.nr.get(reg, ROMPG), self.sim.memory
            if v == PAGE and cur != PAGE:
                self.rom_lo = bytes(mem[0:PAGE8K])
                mem[0:PAGE8K] = self.page
            elif v != PAGE and cur == PAGE:
                self.page[:] = mem[0:PAGE8K]
                mem[0:PAGE8K] = self.rom_lo
            if v not in (PAGE, ROMPG):
                self.c['slot 0 given another page!'] += 1
            _PG[0] = PAGE8K if v == PAGE else 0
        self._base_nextreg(reg, v)


FAST = 6.5                      # 28 MHz over 3.5 with the memory's waits, the slower core's


def _nm(bank=b''):
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    cls = type('JGNextModel', (PagedNM, NextModel), {'_base_nextreg': NextModel.nextreg})
    nm = cls(Simulator(bytearray(65536), {}), speed=0, fast=FAST)
    nm.nr[hwaddr.NR_MMU0] = ROMPG
    nm.page, nm.bank, nm.pal, nm.palix = bytearray(PAGE8K), bank, {}, 0
    return nm


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[TREG]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, sp=None, limit=2000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _flat(mem, regs, slot, paged=False):
    from . import simpool
    from skoolkit.simulator import Simulator
    if paged:
        _PG[0] = 0
    return simpool.machine(paged_simulator() if paged else Simulator, mem, regs, slot)


SETUP_SP = 0xFFF0               # not-address: the verifier's own stack for the setup run


def _run_irq(sim, nm, stop, sp, after, c, limit=2000000):
    """_run with one IM 1 interrupt taken after `after` instructions in the hook page, interrupts on (negative: after -after
    instructions with the page at slot 0 wherever they are, the stub's own included: before and inside R's latch) (as the Z80
    takes it: PC pushed, IFF off, R one on, PC = 0x0038). Counts the ROM handler's runs (PC 0x0038 with the ROM at slot 0)."""
    from skoolkit.simutils import IFF
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = inpage = 0
    pending = True
    while R[24] != stop or R[12] != sp:
        if R[24] == IM1 and nm.nr.get(hwaddr.NR_MMU0) == ROMPG:
            c['ROM interrupt handler runs'] += 1
        if pending and nm.nr.get(hwaddr.NR_MMU0) == PAGE and (R[24] < PAGE8K or after < 0):
            inpage += 1
            if inpage > abs(after) and R[IFF]:
                pending = False
                s2 = (R[12] - 2) & 0xFFFF
                mem[s2], mem[(s2 + 1) & 0xFFFF] = R[24] & 255, R[24] >> 8
                R[12], R[24], R[IFF] = s2, IM1, 0
                R[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F
                c['interrupts taken in the hook page'] += 1
                continue
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    c['IFF on after the hook'] += R[IFF] & 1
    return True


def setup_machine(patch):
    """The Next model as the loader stub's setup call leaves it (its page = the hook page as built), and the stub area
    as built (constant code)."""
    from skoolkit.simulator import Simulator
    nm = _nm(patch.extra_banks[PATBANK])
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sim = Simulator(mem, {'SP': SETUP_SP, 'PC': SETUP_ORG})
    _bind(nm, sim)
    mem[SETUP_SP], mem[SETUP_SP + 1] = 0xFE, 0xFF
    _run(sim, 0xFFFE, None, 200000)       # not-address: SETUP_SP's pushed return address
    nm.set_speed(0)
    nm.c.clear()
    nm.page = bytearray(PAGE8K)
    nm.page[:len(patch.hooks)] = patch.hooks
    stub = bytearray(STUB_LEN)
    stub[:len(patch.stubs)] = patch.stubs
    return nm, stub


def event(patch, pc, m, R, nm, stub, model, c, irq=None):
    """One hook site from the recorded state (m, R): the original's and the build's code, the plot included, up to its return (the
    clears and the wipe: to the instruction after the patched one) -> failures. Updates nm (its hook page) and model as the run goes on; the stubs
    must come back unchanged. irq: take an IM 1 interrupt after that many instructions in the hook page (unit case): the ROM
    handler must run once, at the ROM, and the hook carry on."""
    fl = []
    sp = R[12]
    kind = KIND[pc]
    stop, stop_sp = (m[sp] | m[sp + 1] << 8, (sp + 2) & 0xFFFF) if pc in ENTRY else (pc + 3, sp)
    so = _flat(bytearray(m), R, 'o')
    t0 = so.registers[TREG]
    if not _run(so, stop, stop_sp):
        return ['original did not get to the end of the site']
    c['T original'] += so.registers[TREG] - t0
    c['T original, %s' % kind] += so.registers[TREG] - t0
    if irq is not None:                     # the original takes the interrupt at the hook's return (the latest point)
        ro_ = so.registers
        s2 = (ro_[12] - 2) & 0xFFFF
        so.memory[s2], so.memory[(s2 + 1) & 0xFFFF] = ro_[24] & 255, ro_[24] >> 8
        ro_[12], ro_[24], ro_[IFF_REG] = s2, IM1, 0
        ro_[15] = ro_[15] & 0x80 | (ro_[15] + 1) & 0x7F
        if not _run(so, stop, stop_sp):
            return ['original did not return from the interrupt']
    ro, mo = list(so.registers), bytes(so.memory[:65536])
    pm = bytearray(m)
    for a, v in patch.psite.items():
        pm[a] = v
    pm[STUB:STUB + STUB_LEN] = stub
    sp_ = _flat(pm, R, 'p', paged=True)
    _bind(nm, sp_)
    speed, at = nm.nr.get(7, 0) & 3, nm.now()
    if irq is None:
        ok = _run(sp_, stop, stop_sp)
    else:
        ok = _run_irq(sp_, nm, stop, stop_sp, irq, c)
    if nm.nr.get(hwaddr.NR_MMU0) != ROMPG:
        fl.append('slot 0 not given back')
        nm.nextreg(hwaddr.NR_MMU0, ROMPG)
    if not ok:
        return fl + ['patched code did not return']
    c['T build'] += nm.now() - at
    c['T build, %s' % kind] += nm.now() - at
    rp, pmem = list(sp_.registers), bytearray(sp_.memory[:65536])
    if pmem[STUB:STUB + STUB_LEN] != stub:
        fl.append('hook wrote the game RAM stubs')
    if pmem[:RAM] != m[:RAM]:
        fl.append('hook wrote the ROM')
    diff = [(i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if diff:
        fl.append('registers differ %s' % diff[:4])
        if any(i == 15 for i, a, b in diff):
            c['R add %s %d' % (kind, (ro[15] - rp[15]) & 0x7F)] += 1
    if (nm.nr.get(7, 0) & 3) != speed:
        fl.append('speed not restored')
    lo = max(RAM, stop_sp - (64 if irq is None else 128))
    pmem[lo:stop_sp] = mo[lo:stop_sp]       # the stack below SP is dead (deeper with the interrupt's)
    pmem[STUB:STUB + STUB_LEN] = mo[STUB:STUB + STUB_LEN]
    if irq is not None:                     # the ROM handler ran once: the frame counter one on (both sides)
        fr = lambda b: b[hwaddr.FRAMES] | b[hwaddr.FRAMES + 1] << 8 | b[hwaddr.FRAMES + 2] << 16
        c['frame counter one on'] += (fr(pmem) - fr(m)) & 0xFFFFFF == 1
    for a, v in patch.psite.items():
        pmem[a] = mo[a]
    if pmem[RAM:] != mo[RAM:]:
        d = [a for a in range(RAM, 65536) if pmem[a] != mo[a]]
        fl.append('memory differs at %d bytes from %04X' % (len(d), d[0]))
    for k in list(nm.c):
        if k.endswith('!') or k == 'pattern bytes':
            fl.append(k)
    nm.c.clear()
    want, f = None, None
    if kind == 'clear':
        if shown(nm):
            fl.append('sprites left shown at the screen clear')
        model.img = {}
    elif kind == 'wipe':
        model.img.pop(FIGURE['man'], None)
    else:
        f, g, addr, bit, rows = figure_at(pc, m, R)
        if not SCREEN <= addr < SCREEN + SCREEN_SIZE:
            c['figures off the screen'] += 1
        elif g not in patch.art.val:
            c['figures with no picture'] += 1
        else:
            want = placed(rows, addr, bit)
        if want is None:
            model.img.pop(f, None)
        else:
            model.img[f] = want
            model.gone[f] = 0
            model.order.remove(f)           # drawn last: in front
            model.order.append(f)
    c['%s checked' % kind] += 1
    o = patch.syms['ORD']
    if list(nm.page[o:o + NFIG]) != model.order:
        fl.append('front/back swapped (the last drawn figure is not in front)')
    for h, g in enumerate(model.order):
        got, bad = sprite_pixels(nm, range(FSPR * h, FSPR * h + FSPR))
        fl += bad
        img = model.img.get(g, {})
        if got != img:
            fl.append('sprite pixels differ (figure %d: %d wanted, %d shown)' % (g, len(img), len(got)))
            if any(v == INSIDE and q not in got for q, v in img.items()):
                fl.append('holes inside a figure')
    if any(a[3] & 0x80 for a in nm.attrs[NFIG * FSPR:]):
        fl.append('sprites shown that no figure owns')
    c['max sprites shown'] = max(c['max sprites shown'], shown(nm))
    if want is None:
        return fl
    c['figure pixels compared'] += len(want)
    c['overlaps checked'] += sum(1 for g, img in model.img.items() if g != f and not want.keys().isdisjoint(img))
    cells = {hwaddr.ATTR + 32 * (y >> 3) + (x >> 3) for x, y in want if 0 <= x < 256 and 0 <= y < 192}
    c['visible colour cells checked'] += len(cells)
    c['visible colour cells holding a figure colour'] += sum(pmem[a] != m[a] for a in cells)
    c['attribute bytes the original plot wrote'] += sum(mo[a] != m[a] for a in range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE))
    lost = 0 if kind == 'creature' else len(off_screen(want, mo))
    if lost:
        fl.append('the picture\'s ink is not where the original draws it (%d pixels)' % lost)
    return fl


def off_screen(img, m):
    """The figure's ink pixels that the screen does not show."""
    return [(x, y) for (x, y), v in img.items() if v == INK and 0 <= x < 256 and 0 <= y < 192
            and not m[SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] & 0x80 >> (x & 7)]


class Checker:
    """Replays the RZX (the original); at every hook site the original and the patched code from the same state. After `stop` frames
    it goes on (all sites checked, state kept) until each figure kind and the clears have `seek` checks, or the recording ends."""
    STAND = 4                               # frames between two looks at the original's screen; three looks in a row

    class Enough(Exception):
        pass

    def __init__(self, patch, stop=None, collect=0, progress=None, first_fail=False, seek=4):
        self.patch, self.stop, self.collect, self.progress, self.first, self.seek = patch, stop, collect, progress, first_fail, seek
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
        self.nm, self.stub = setup_machine(patch)
        self.model, self.frame, self.seq = Model(), 0, None

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))
        if self.first:
            raise self.Enough()

    def on_frame_end(self, sim):
        self.frame += 1
        model = self.model
        if self.frame % self.STAND == 0:
            for f, img in model.img.items():
                gone = 1.25 * len(off_screen(img, sim.memory)) > sum(v == INK for v in img.values())
                model.gone[f] = model.gone[f] + 1 if gone else 0
                self.c['looks at the original\'s screen'] += 1
                if model.gone[f] == 3:
                    self.fail('a figure stands where the original no longer shows it', (f,))
        if self.progress and self.frame % 2000 == 0:
            self.progress(self.frame, self.c)
        if self.stop and self.frame >= self.stop:
            self.c['frames'] = self.frame
            if all(self.c['%s checked' % k] >= self.seek for k in PLOTS + ('clear',)):
                raise self.Enough()

    def on_pc(self, pc, sim):
        if pc in INTERIORS:
            if SEQUELS.get(pc) != self.seq:
                self.fail('jump into a patched instruction', (pc,))
            self.seq = pc if pc in SEQUELS else None
            return
        self.seq = pc
        m, R = bytes(sim.memory[0:65536]), list(sim.registers)
        if self.stop and self.frame >= self.stop:
            self.c['checked after the quick window'] += 1
        self.c['IFF on at %s' % KIND[pc]] += R[IFF_REG] & 1
        if len(self.states[pc]) < self.collect:
            self.states[pc].append((list(R), m))
        for f in event(self.patch, pc, m, R, self.nm, self.stub, self.model, self.c):
            self.fail(f.split(' (')[0].split(' %')[0].split(' at ')[0][:60], (pc, f))

    def verify(self, rzx_path):
        from . import rzx
        try:
            n, err = rzx.trace(rzx_path, set(KIND) | set(INTERIORS), self.on_pc, on_frame_end=self.on_frame_end)
            self.c['frames'] = n
            if err:
                self.fail('replay desynchronised', (err[:80],))
        except self.Enough:
            pass
        return self.c, self.ex, self.states


def verify(patch, rzx_path, stop=None, collect=0, progress=None, first_fail=False, seek=4):
    """-> (Counter, examples, states); failures end in '!'."""
    if patch.art is None:
        raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
    return Checker(patch, stop, collect, progress, first_fail, seek).verify(rzx_path)


def hook_times(checker):
    """The hook sites' total 3.5 MHz T, each with its plot: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---------------------------------------------------------------------------------------------------------------------
# unit cases (paths the recording does not reach) and negative controls
# ---------------------------------------------------------------------------------------------------------------------

def all_states(states):
    """One state or more for every hook site: a site the replay did not reach gets the first state of its kind, or of any, with PC
    there (the clears and the wipe load one register pair and nothing else)."""
    out = {pc: list(lst[:2]) for pc, lst in states.items() if lst}
    some = [(pc, s) for pc, lst in out.items() for s in lst]
    for pc in KIND:
        if pc not in out and some:
            R, m = next((s for q, s in some if KIND[q] == KIND[pc]), some[0][1])
            R = list(R)
            R[24] = pc
            out[pc] = [(R, m)]
    return out


def unit_tests(patch, states):
    """-> Counter; failures end in 'FAIL!'."""
    u, c = collections.Counter(), collections.Counter()

    def check(name, ok):
        u[name + (' ok' if ok else ' FAIL!')] += 1

    states = all_states(states)
    at = {}
    for pc in sorted(states):
        at.setdefault(KIND[pc], (pc,) + states[pc][0])
    if len(at) < 6:
        check('a state of every kind of site', False)
        return u
    pal = setup_machine(patch)[0]
    check('the setup: patterns and palette', bytes(pal.pattern[:len(patch.pats)]) == patch.pats and all(pal.pal.get(k) == v for k, v in PALETTE.items()))

    def put(kind, g, x, y, pc=None):
        """A state in which the figure is drawn with graphic g at x, y."""
        p, R, m = at[kind]
        p, R, m = pc or p, list(R), bytearray(m)
        R[24] = p
        a = SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
        if kind == 'creature':
            R[4], R[5], R[6], R[7] = g >> 8, g & 255, a >> 8, a & 255
        else:
            pos, bit, gfx = {'man': (POS8, BIT8, GFX8), 'lander': (POS16, BIT16, GFX16), 'craft': (POS32, BIT32, None)}[kind]
            m[pos], m[pos + 1], m[bit] = a & 255, a >> 8, 0x80 >> (x & 7)
            if gfx:
                m[gfx], m[gfx + 1] = g & 255, g >> 8
        return p, bytes(m), R

    for pc, lst in sorted(states.items()):
        for R, m in lst:
            for speed in range(4):          # every incoming speed: given back on the way out
                nm, stub = setup_machine(patch)
                nm.set_speed(speed)
                check('%s hook at each speed' % KIND[pc], not event(patch, pc, m, R, nm, stub, Model(), c))
    nm, stub = setup_machine(patch)         # every picture, at places over the whole screen, one machine
    model = Model()
    for i, (kind, _n, g) in enumerate(PICTURES):
        x, y = (37 * i) % (224 if kind == 'craft' else 240), (29 * i) % 177
        x = x & ~7 if kind == 'creature' else x
        check('every picture shown', not event(patch, *put(kind, g, x, y), nm, stub, model, c))
    for pc in sorted(p for p in KIND if KIND[p] in ('clear', 'wipe')):
        nm, stub = setup_machine(patch)
        model = Model()
        fl = [event(patch, *put(*q), nm, stub, model, c) for q in (
            ('man', MAN, 20, 30), ('lander', LANDER, 60, 30), ('craft', GFX32, 100, 30), ('creature', CREATURES, 160, 30))]
        n = shown(nm)
        R, m = states[pc][0]
        fl.append(event(patch, pc, m, R, nm, stub, model, c))
        check('%s with four figures shown' % KIND[pc], not any(fl) and n and len(model.img) == (3 if pc == WIPE else 0))
    nm, stub = setup_machine(patch)
    model = Model()
    fl = event(patch, *put('man', MAN, 20, 30), nm, stub, model, c) + event(patch, *put('man', MAN - 32, 20, 30), nm, stub, model, c)
    check('a graphic with no picture shows no sprite', not fl and not shown(nm))
    p, m, R = put('creature', CREATURES, 160, 30)
    R[6], R[7] = 0xFF, 0xE0                 # not-address: the game's own place for no creature
    fl = event(patch, *put('creature', CREATURES, 160, 30), nm, stub, model, c) + event(patch, p, m, R, nm, stub, model, c)
    check('a creature off the pixel area is hidden', not fl and not shown(nm))
    a, b = sorted(q for q in XDRAWS if XDRAWS[q] == 3)[0], sorted(q for q in XDRAWS if XDRAWS[q] == 4)[0]
    fl = [event(patch, *put('creature', CREATURES, 80, 60, q), nm, stub, model, c) for q in (a, b)]
    check('both creatures at one place', not any(fl) and set(model.img) == {3, 4})
    for first, then in (('man', 'creature'), ('creature', 'man'), ('lander', 'craft'), ('craft', 'lander')):
        nm, stub = setup_machine(patch)
        model, n = Model(), c['overlaps checked']
        pic = {'man': MAN, 'lander': LANDER, 'craft': GFX32, 'creature': CREATURES}
        fl = [event(patch, *put(k, pic[k], 80, 60), nm, stub, model, c) for k in (first, then)]
        check('drawn later, in front', not any(fl) and c['overlaps checked'] > n and nm.page[patch.syms['ORD'] + NFIG - 1] == model.order[-1])
    for kind, (pc, R, m) in sorted(at.items()):     # an IM 1 interrupt inside the hook page, early and late in the hook
        R = list(R)
        R[IFF_REG] = 1
        for after in (-1, -2, -3, 3, 100) + ((700,) if kind in PLOTS else ()):      # 700: in the wait after the plot
            nm, stub = setup_machine(patch)
            q = collections.Counter()
            fl = event(patch, pc, m, R, nm, stub, Model(), q, irq=after)
            ok = not fl and q['interrupts taken in the hook page'] == 1 and q['ROM interrupt handler runs'] == 1 \
                and q['IFF on after the hook'] == 1 and q['frame counter one on'] == 1
            check('%s hook: an interrupt inside it runs the ROM handler once' % kind, ok)
    return u


NOPS = b'\0\0\0'
FAULTS = {                      # name -> [(symbol, offset, bytes)] written over the hook page
    'the man not made': [('neg_f8', 0, NOPS)], 'the lander not made': [('neg_f16', 0, NOPS)],
    'the craft not made': [('neg_f32', 0, NOPS)], 'the creatures not made': [('neg_fx', 0, NOPS)],
    'the two creatures taken for one': [('neg_xb', 0, b'\x18')],       # JR: always the first
    'a screen clear leaves the sprites': [('neg_clr', 0, NOPS)], 'the wiped man stays': [('neg_off', 0, NOPS)],
    'speed left at 28 MHz': [('spd_f8', 5, NOPS)], 'front/back swapped': [('neg_top', 0, NOPS)],
    'a figure at the wrong height': [('neg_y', 0, b'\0')],
    'interrupt inside a hook not handled': [('neg_isr', 0, b'\xC9')],  # RET at the page's 0x0038: interrupts left off
}
NEGATIVES = tuple(FAULTS) + ('interrupt moves R', 'holes inside a figure', 'no outline', 'one clear not patched')


def _broken(patch, what):
    q = copy.deepcopy(patch)
    for sym, off, new in FAULTS.get(what, ()):
        a = q.syms[sym] + off
        q.hooks[a:a + len(new)] = new
    if what == 'interrupt moves R':
        a = q.syms['p_isr'] + 10
        assert q.hooks[a] == 0xD6                    # SUB ISR_K -> one less: R one on after the interrupt
        q.hooks[a + 1] -= 1
    elif what in ('holes inside a figure', 'no outline'):
        e = INSIDE if what.startswith('holes') else RING
        q.pats = bytes((0 if b >> 4 == e else b & 0xF0) | (0 if b & 15 == e else b & 15) for b in q.pats)
    elif what == 'one clear not patched':
        q.set_sites([s for s in q.sites if s[0] != CLEARS[1]])
    return q


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not all(c['%s checked' % k] for k in PLOTS):
        fails['a kind of figure not reached'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        res = {}
        for nname, q in negative_patches(patch):
            res[nname] = any(k.endswith('FAIL!') for k in unit_tests(q, states)) \
                or any(k.endswith('!') for k in verify(q, r, stop=quick, first_fail=True)[0])
        runchecks.negatives(runchecks.RUN, res)
        wrote = c['attribute bytes the original plot wrote']
        visiblecheck.report(runchecks.RUN, 'at every figure plot, each colour cell holding a figure pixel: the build\'s '
                            'attribute byte after the hook against the byte before the plot; the sprite layer over every figure '
                            'pixel; the original\'s attribute writes over every plot',
                            c['visible colour cells checked'], c['visible colour cells holding a figure colour'], wrote,
                            '' if wrote else
                            'the figures have no colour of their own in the original: both plotters write pixel bytes '
                            'only, so a figure shows in the ink of the cell it is in')
        missed = [k for k, v in res.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(NEGATIVES) - len(missed), len(NEGATIVES),
                                               ' (missed: %s)' % ', '.join(missed) if missed else ''))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %s -> %s' % (os.path.basename(r), c['frames'], ', '.join(
        '%s %d' % (k, v) for k, v in sorted(c.items()) if not k.endswith('!') and k != 'frames'), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say("Engine    : jasons_gem (figures as sprites over the game's own screen)")
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': seethrough.toggle(name + '_seethrough.nex')}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(outs, f, indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

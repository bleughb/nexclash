"""Under Ground (System 4, 1988, 48K) - engine 'underground': every XORed figure as a hardware sprite.
Facts and design: games/underground.md; hooks: asm/underground_hooks.asm; the game's places: docs/sites/underground.json
("register": true; no game address stands in this module).

The game XORs 16 x 16 figures on the screen, painting the cells under them, and takes one off by drawing it again. Its two
plotters still run, with their stores turned into CP (HL): the same time and the same number of instructions (the game takes
random numbers from R), nothing on the screen. One switched list says which figures are on; it is shown as sprites right after
the interrupt, or, for a draw outside the game's two drawing lists, at once with the beam elsewhere. The 105 pictures are
unshifted, so their patterns are made here once and loaded at the start.
"""
import collections
import copy
import json
import os

from . import enginekit, figmask, figoutline, hwaddr, runchecks, scenerypaint, seethrough, sitetable

ENGINE = 'underground'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x386E                # not-address: the free block of the 48K ROM
ROM_END = 0x3D00                # not-address: no code from here on (docs/BRIEFING.md C2)
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
PAT_BANK = 13                   # the patterns: pages 26 and 27, read by the start-up only
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
TAIL = 0x5CC0                   # not-address: 128 bytes no instruction reads or writes
SPAGE = 21                      # not-address: z80tonex.STUB_PAGE_HI: the hooks' list, variables and stack, at slot 3 inside a hook
SLOT3 = (3 * PAGE, 4 * PAGE)
V_DROP = 0x1E84                 # not-address: in that page: figures that found no place
NPLACE = 16
FIELD = 128                     # lines of the play area
SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
BLACK, BWHITE = 8, 15           # palette values: 1-7 the Spectrum inks, 8 black, 9-15 bright; BWHITE: the player

GFX, POINTER, OBJTAB = S('gfx.table'), S('local.pointer.gfx'), S('local.object.table')
NGFX, NPIC = 104, 105           # pictures of the table; and the menu's pointer
OBJECTS = range(23, 33)
KINDS = (('player', range(0, 14)), ('shot', range(14, 17)), ('object', OBJECTS), ('creature', range(17, 104)), ('pointer', (104,)))
WAITS = (None, 14, 15, 16, 17, 18)       # pictures whose taking off shows with the draw that follows it (puffs, the drop)
DEPTH = {'object': 0, 'creature': 1, 'shot': 2, 'pointer': 2, 'player': 3}

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'underground_colours.json')     # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/underground_colours.json', 'clear': False,
            'note': 'Under Ground colour map (docs/COLOURS.md): key = graphics byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel takes the Spectrum colour given (dark blue shows as bright blue), the rest keep the figure\'s'}
scenery_map = scenerypaint.ula_map

PLOT, PLOTC = S('plotter.entry'), S('local.plotter.creature')
LISTP, LISTC = S('local.player.list.head'), S('local.creature.list.head')
CALLS = {S('local.call.' + n): ('e_draw', PLOT) for n in (
    'room_object', 'pick_nine', 'pick_eight', 'mine_shot', 'mine_hit', 'bomb_hit', 'death', 'puff', 'piece_taken', 'object_moved', 'pointer')}
CALLS.update({S('local.call.' + n): ('e_drawc', PLOTC) for n in ('drop_off', 'drop_on')})
PIECE = S('local.call.piece_panel')
STORES = [S('local.store.' + n) for n in ('player_cell', 'player_right', 'player_middle', 'player_left',
                                          'creature_cell', 'creature_right', 'creature_middle', 'creature_left')]
CELLS = [S('local.object.cells_top'), S('local.object.cells_bottom')]
ROOM, ENDING, TITLE, WIPE = S('local.room.clear'), S('local.ending.clear'), S('local.title.clear'), S('local.wipe.step')
FLASH = S('local.call.death_sound')     # a death: every cell of the room has just turned bright green
SOUND = S('local.sound.entry')
GREEN = 12                              # palette value: bright green
JOY = S('local.joystick.port')
JUMPS = {LISTP: ('e_listp', S('local.player.list.loop')), LISTC: ('e_listc', S('local.creature.list.loop')),
         ROOM: ('e_room', S('local.room.goes_on')), ENDING: ('e_ending', ENDING + 3), TITLE: ('e_title', TITLE + 3),
         WIPE: ('e_wipe', WIPE + 3)}                    # site: (hook, where both versions meet again)
HIDES = (ROOM, ENDING, TITLE)
INTERIORS = tuple(a + k for a in list(JUMPS) + list(CALLS) + [PIECE, FLASH] for k in (1, 2))
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_underground(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the pictures -> patterns
# ---------------------------------------------------------------------------------------------

def gfx_of(n):
    return POINTER if n == NGFX else GFX + 32 * n


def number_of(a):
    """The picture number of a graphic's address; None: the game's empty picture, nothing to show."""
    if a == POINTER:
        return NGFX
    n, r = divmod(a - GFX, 32)
    return n if 0 <= n < NGFX and not r else None


def kind_of(n):
    return next(k for k, ns in KINDS if n in ns)


def ink_of(peek, n):
    """{(x, y): (graphics byte address, bit from the left)} of picture n."""
    a = gfx_of(n)
    return {(x, y): (a + 2 * y + x // 8, x % 8) for y in range(16) for x in range(16) if peek(a + 2 * y + x // 8) >> (7 - x % 8) & 1}


def body_of(ink):
    """The opaque pixels: the ink and the paper it shuts in."""
    return figmask.body_masks([(16, 16, set(ink))])[0].body


def object_colours(peek, n):
    """The palette values of an object's four quarters: the colours the game writes in its four cells."""
    a = OBJTAB + 6 * (n - OBJECTS[0]) + 2
    return [(v & 7) | (8 if v & 0x40 else 0) for v in (peek(a + k) for k in range(4))]


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def picture(peek, n, cmap=None, solid=True):
    """{(x, y): palette value} of picture n: ink 1 (the row's colour) or, for an object, its quarter's colour; paper shut in
    by the figure black (solid) or left out."""
    ink = ink_of(peek, n)
    quarters = object_colours(peek, n) if n in OBJECTS else None
    out = {p: BLACK for p in body_of(ink)} if solid else {}
    for p, (a, bit) in ink.items():
        v = quarters[p[1] // 8 * 2 + p[0] // 8] if quarters else 1
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
            v = 9 if v == 1 and not quarters else v
        out[p] = v
    return out


def pattern(pix):
    t = bytearray(128)
    for (x, y), v in pix.items():
        t[y * 8 + x // 2] |= v << (0 if x & 1 else 4)
    return bytes(t)


def patterns(peek, cmap=None, solid=True):
    return b''.join(pattern(picture(peek, n, cmap, solid)) for n in range(NPIC)).ljust(hwaddr.BANK_SIZE, b'\0')


def colour_identity(peek):
    import hashlib
    h = hashlib.md5()
    for n in range(NPIC):
        h.update(bytes(peek(gfx_of(n) + k) for k in range(32)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'underground-gfx-1: %04X graphics byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Under Ground figures -> hardware sprites (alt ROM; the plotters run on and store nothing)'

    def __init__(self, prof=None, colours=None, outline=True, solid=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline, self.solid = outline, solid
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(bytes.fromhex(h['rom']))
        if not outline:                 # the four moves of the black copies out: each lies under its own figure
            e = self.syms['h_show.edges'] - ROM_ORG
            for o in (0, 4, 5, 9, 10, 14, 15, 19):
                if code[e + o] not in (0x04, 0x05, 0x13, 0x1B):
                    raise ValueError('h_show.edges is not the expected code')
                code[e + o] = 0
        self.rom_code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the drawing list lives there
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if self.altrom[1] > ROM_END or any(b != 0xFF for b in rom[ROM_ORG:self.altrom[1]]):
            raise ValueError('the hooks do not fit the free block of the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        w = lambda s: self.syms[s].to_bytes(2, 'little')      # noqa: E731
        self.sites = [(a, None, b'\xC3' + w(h_)) for a, (h_, _) in JUMPS.items()]
        self.sites += [(a, None, b'\xCD' + w(h_)) for a, (h_, _) in CALLS.items()] + [(PIECE, None, b'\xCD' + w('e_piece'))]
        self.sites += [(a, None, b'\xBE') for a in STORES] + [(a, None, bytes(4)) for a in CELLS]
        self.sites.append((FLASH, None, b'\xCD' + w('e_flash')))
        self.sites.append((JOY + 1, None, b'\x1F'))
        self.extra_banks, self.hook_page_data = {}, b''

    def prepare(self, peek):
        self.extra_banks = {12: self.page + bytes(PAGE), PAT_BANK: patterns(peek, self.cmap, self.solid)}
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Under Ground patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Under Ground dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern bank only. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek, p = banks(nex), nex_peek(nex), Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    if have.get(12) != p.extra_banks[12]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    out, changed = splice(nex, {PAT_BANK: p.extra_banks[PAT_BANK]})
    return out, {'banks changed': changed}


VARIANTS = (('sprites', 'Sprites   ', {}), ('nooutline', 'No outline', {'outline': False}),
            ('seethrough', 'See-through', {'outline': False, 'solid': False}))


def _convert(z80, path, patch, say, label):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    for suffix, label, kw in VARIANTS:
        ok = _convert(z80, os.path.join(out, '%s_%s.nex' % (name, suffix)), Patch(**kw), say, label) and ok
    return ok, Patch()


# ---------------------------------------------------------------------------------------------
# the patched machine beside the original
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory: writes stay in ov; code: the patched bytes; m: the patched machine (its page at slot 3 while a
    hook has it there); low: the ROM."""

    def __init__(self, get, low, code=None, m=None):
        self.get, self.low, self.code, self.m, self.ov, self.romw = get, low, code or {}, m, {}, 0

    def __getitem__(self, a):
        if a < RAM:
            return self.low[a]
        if SLOT3[0] <= a < SLOT3[1] and self.m is not None and self.m.paged():
            return self.m.own[a - SLOT3[0]]
        v = self.ov.get(a)
        if v is None:
            v = self.code.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a < RAM:
            self.romw += 1
        elif SLOT3[0] <= a < SLOT3[1] and self.m is not None and self.m.paged():
            self.m.own[a - SLOT3[0]] = v
        else:
            self.ov[a] = v

    def __len__(self):
        return 65536


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, sp=None, limit=70000):
    """To PC = stop (at stack sp); a HALT ends at once, as if its interrupt had come. -> False at the limit."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        pc = R[24]
        if pc == stop and (sp is None or R[12] == sp):
            return True
        if mem[pc] == 0x76:                             # HALT: R + 1, on
            R[24], R[15], R[25] = pc + 1, (R[15] & 0x80) | (R[15] + 1 & 0x7F), R[25] + 4
        else:
            ops[mem[pc]]()
    return False


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run


def _model():
    from .hooklib import NextModel

    class Nm(NextModel):
        """The Next model, with the palette, the clip window and the auto-incrementing attribute registers."""
        def __init__(self, *a, **k):
            self.pal, self.clip, self.at, self.wrote = [0] * 512, [0, 255, 0, 191], [0, 0], []
            NextModel.__init__(self, *a, **k)

        def _attr(self, n, k, v):
            self.wrote.append((n, self.line()))
            NextModel._attr(self, n, k, v)

        def nextreg(self, reg, v):
            if reg == 0x40:
                self.at[0] = v
            elif reg == 0x41:
                self.pal[self.at[0] + (256 if self.nr.get(0x43, 0) & 0x40 else 0)] = v    # first or second palette
                self.at[0] = (self.at[0] + 1) & 255
            elif reg == 0x1C and v & 2:
                self.at[1] = 0
            elif reg == 0x19:
                self.clip[self.at[1]] = v
                self.at[1] = (self.at[1] + 1) & 3
            if 0x75 <= reg <= 0x79:
                self._attr(self.aidx, reg - 0x75, v)
                self.aidx = (self.aidx + 1) & 127
            else:
                NextModel.nextreg(self, reg, v)
    return Nm


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), the hooks' RAM, the alt ROM."""

    def __init__(self, patch):
        from .build import rom48
        from skoolkit.simulator import Simulator
        self.patch, self.start = patch, None
        self.rom = bytes(rom48())
        self.alt = self.rom[:PAGE] + patch.page
        self.code = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.own = bytearray(PAGE)
        mem = bytearray(65536)
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        nm = self.nm = _model()(Simulator(mem, {}), speed=0)
        sim = Simulator(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        win = S('local.room.cells') + PAGE          # slot 5, the pattern pages' window
        old = nm.nextreg

        def paged(reg, v):
            if reg == hwaddr.NR_MMU0 + 5 and v >= 2 * PAT_BANK:
                mem[win:win + PAGE] = patch.extra_banks[PAT_BANK][(v - 2 * PAT_BANK) * PAGE:][:PAGE]
            old(reg, v)
        nm.nextreg = paged
        self.bind(sim)
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, 0xFFFE, None, 200000):         # not-address: the return word above
            raise ValueError('setup does not return')
        del nm.nextreg
        nm.set_speed(0)
        nm.events = []

    def paged(self):
        return self.nm.nr.get(hwaddr.NR_MMU0 + 3) == SPAGE

    def bind(self, sim):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        nm.real = nm.now() if self.start is None else self.start
        nm.sim, nm.R = sim, sim.registers
        nm.t_last = sim.registers[TREG]
        install(sim, nm.nextreg)
        sim.set_tracer(nm)

    def layer(self):
        """{(x, y): RRRGGGBB} the sprites show; a higher number in front."""
        nm, out = self.nm, {}
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x43 == 1 else ():
            if a[3] & 0x80:
                x, y, row = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, a[2] >> 4
                pat = nm.pattern[(a[3] & 63) * 256 + (a[4] >> 6 & 1) * 128:][:128]
                for i in range(256):
                    v = pat[i >> 1] >> (0 if i & 1 else 4) & 15
                    q = x + (i & 15), y + (i >> 4)
                    if v and nm.clip[0] <= q[0] <= nm.clip[1] and nm.clip[2] <= q[1] <= nm.clip[3]:
                        out[q] = nm.pal[row * 16 + v + (256 if nm.nr.get(0x43, 0) & 8 else 0)]
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------
# what the sprites must show: the figures the original has on its screen
# ---------------------------------------------------------------------------------------------

class Figures:
    """The original's XOR figures as they stand: {(graphic, x, y): colour}, switched by every draw; what the layer must be."""

    def __init__(self, patch):
        self.patch, self.on, self.closed, self.pics = patch, {}, 0, {}
        self.green = set()          # the figures that stood when the room turned green

    def switch(self, g, x, y, colour):
        if number_of(g) is None:
            return False
        k = (g, x, y)
        self.green.discard(k)
        if k in self.on:
            del self.on[k]
            return False
        self.on[k] = colour
        return True

    def wrapped(self, n):
        """A puff over the right edge: the original's screen address runs on, so the part past it shows at the left, a
        character row lower. (Its rows at the foot of a third of the screen, and those past the play area, are left out.)"""
        pix = self.pics[n].items()
        return list(pix) + [((i - 256, j + 8), v) for (i, j), v in pix]

    def wanted(self, get):
        """{(x, y): set of the colours allowed}: figures of one kind that overlap may lie either way round."""
        out, depth = {}, {}
        lo, hi = 8 * self.closed, 255 - 8 * self.closed
        for (g, x, y), colour in self.on.items():
            n = number_of(g)
            if n not in self.pics:
                pix = picture(get, n, self.patch.cmap, self.patch.solid)
                ring = figoutline.outline(pix) if self.patch.outline else ()
                self.pics[n] = {**{p: BLACK for p in ring}, **pix}
            kind = kind_of(n)
            c = (colour & 7) | (8 if colour & 0x40 else 0) or BLACK
            c = BWHITE if kind == 'player' else c
            green = (g, x, y) in self.green
            for (i, j), v in self.pics[n].items() if x <= 240 else self.wrapped(n):
                q = x + i, y + j
                if lo <= q[0] <= hi and lo <= q[1] <= FIELD - 1 - lo:
                    v = c if v == 1 and kind != 'object' else v
                    v = SPECTRUM[GREEN if green and v != BLACK else v]
                    d = DEPTH[kind]
                    if depth.get(q, -1) < d:
                        depth[q], out[q] = d, {v}
                    elif depth[q] == d:
                        out[q].add(v)
        return out


def _w(get, a):
    return get(a) | get(a + 1) << 8


def list_of(get, ix):
    """The entries of a drawing list: [(graphic, x, y, colour)]."""
    out = []
    while get(ix) != 0xFF and len(out) < 40:
        out.append((_w(get, ix + 2), get(ix), get(ix + 1), get(ix + 4)))
        ix += 5
    return out


def _both(m, get, R, stop, slot, sp=None, limit=70000):
    """(original, patched) simulators run from the same state to stop. -> (so, sp, problems)"""
    from . import simpool
    so = simpool.machine(_rw(), _Ov(get, m.rom), list(R), slot=ENGINE + slot + 'o')
    so.set_tracer(None)
    mem = _Ov(get, m.alt, m.code, m)
    sp_ = simpool.machine(_rw(), mem, list(R), slot=ENGINE + slot + 'p')
    m.bind(sp_)
    fl = [] if _run(so, stop, sp, limit) else ['original did not come back']
    if not _run(sp_, stop, sp, limit):
        fl.append('hook did not come back')
    if m.paged():
        fl.append('the game\'s page not back at slot 3')
    return so, sp_, fl


REGNAMES = 'A F B C D E H L IXh IXl IYh IYl SP SP2 I R xA xF xB xC xD xE xH xL PC T IFF IM'.split()


def _same(so, sp, floor, skip=(), regs=CMP):
    """The two runs' ends: registers and memory. floor: stack bytes below it are free."""
    a, b = so.registers, sp.registers
    fl = ['register %s: original %02X, build %02X' % (REGNAMES[i], a[i], b[i]) for i in regs if a[i] != b[i]]
    ma, mb = so.memory, sp.memory
    free = lambda q: floor - 40 <= q < floor or q in skip        # noqa: E731
    bad = [q for q in set(ma.ov) | set(mb.ov) if ma[q] != mb[q] and not free(q)]
    if bad:
        fl.append('memory: at %s, original %02X, build %02X' % (', '.join('%04X' % q for q in sorted(bad)[:4]), ma[bad[0]], mb[bad[0]]))
    if mb.romw:
        fl.append('writes to the ROM: %d' % mb.romw)
    return fl


def event(m, figs, pc, get, R, c):
    """One site of the replay on both machines, then the sprite layer against the original's figures."""
    c['events %s' % T_NAMES[pc]] += 1
    figs_on = None
    if pc == FLASH:
        stop, sp, figs_on = SOUND + 5, None, True     # behind the sound's XOR A: A and F are its own
        figs.green = set(figs.on)
    elif pc in JUMPS:
        stop, sp = JUMPS[pc][1], None
        if pc in (LISTP, LISTC):
            for g, x, y, col in list_of(get, R[8] << 8 | R[9]):
                figs.switch(g, x, y, col)
        elif pc in HIDES:
            figs.on, figs.closed, figs.green = {}, 0, set()
        else:
            figs.closed = 11 - get(R[12] + 1)
            if figs.closed >= 8:
                figs.on, figs.closed, figs.green = {}, 0, set()
        figs_on = True
    else:
        stop, sp = pc + 3, None
        g = R[6] << 8 | R[7]
        # the plotter's colour is in the other AF
        figs_on = figs.switch(g, R[3], R[2], R[16]) or number_of(g) not in WAITS
    nm = m.nm
    # the beam: a list is read behind its HALT, the interrupt at line 248; a draw anywhere
    m.start = float(line_for(pc, c) * 224)
    nm.wrote, was = [], [list(a) for a in nm.attrs]
    so, sp_, fl = _both(m, get, R, stop, 'e', sp)
    fl += _same(so, sp_, R[12], range(hwaddr.SCREEN, hwaddr.ATTR_END + 1) if pc in CALLS else ())
    if nm.nr[7] & 3:
        fl.append('speed not given back')
    late, kind = int(nm.now() - m.start - so.registers[25] + R[25]), 'list' if pc in (LISTP, LISTC) else 'other'
    c['T added, %s' % kind] += late
    c['late, %s, less than -500' % kind] += late < -500
    c['T added, %s, most' % kind] = max(c['T added, %s, most' % kind], late)
    c['hooks, %s' % kind] += 1
    if m.own[V_DROP]:
        fl.append('a figure found no place')
    if figs_on:
        got, want = m.layer(), figs.wanted(get)
        bad = [q for q in set(got) | set(want) if got.get(q) not in want.get(q, ())]
        c['layers compared'] += 1
        c['sprite pixels compared'] += len(want)
        c['most figures'] = max(c['most figures'], len(figs.on))
        if bad:
            fl.append('sprite layer: %d pixels differ, first %s: shown %s, wanted %s' % (len(bad), min(bad), got.get(min(bad)), want.get(min(bad))))
    if pc not in HIDES and pc not in (WIPE, FLASH):     # never change a sprite while the beam draws it
        for n, line in nm.wrote:
            if was[n] != nm.attrs[n] and any(q[3] & 0x80 and q[1] - 33 <= line < q[1] - 15 for q in (was[n], nm.attrs[n])):
                fl.append('a sprite changed with the beam on it: sprite %d, line %d' % (n, line))
                break
    return fl


def line_for(pc, c):
    """The beam line a hook starts at: 249 behind a HALT; else another one each time, all of them in turn."""
    if pc in (LISTP, LISTC):
        return 249
    c['beam lines tried'] += 1
    return c['beam lines tried'] * 37 % 312


T_NAMES = {S(n): n for n in T.sites}


def plot_event(m, pc, get, R, c, st):
    """One draw by a plotter: the build's copy ends with the same registers and memory and leaves the screen alone; the
    original's changes exactly the picture's pixels at its place, and paints its cells."""
    ret = _w(get, R[12])
    so, sp_, fl = _both(m, get, R, ret, 'd', R[12] + 2)
    scr = range(hwaddr.SCREEN, hwaddr.ATTR_END + 1)
    fl += _same(so, sp_, R[12] + 2, scr)
    c['draws'] += 1
    if any(q in scr for q in sp_.memory.ov):
        fl.append('the build\'s plotter wrote the screen')
        c['visible cells painted by the build'] += sum(q >= hwaddr.ATTR for q in sp_.memory.ov if q in scr)
    g, x, y = R[6] << 8 | R[7], R[3], R[2]
    n = number_of(g)
    changed = set()
    for q, v in so.memory.ov.items():
        if hwaddr.SCREEN <= q < hwaddr.ATTR:
            yy = (q >> 5 & 0xC0) | (q >> 2 & 0x38) | (q >> 8 & 7)
            d = v ^ get(q)
            changed |= {((q & 31) * 8 + b, yy) for b in range(8) if d >> (7 - b) & 1}
        elif q in scr:
            c['visible cells painted by the original'] += 1
    want = set() if n is None else {(x + i, y + j) if x + i < 256 else (x + i - 256, y + j + 8 - 64 * (y + j & 56 == 56)) for i, j in ink_of(get, n)}
    if changed != want:
        fl.append('the original\'s draw of %04X at %d,%d is not its picture' % (g, x, y))
    if n is None and any(get(g + k) for k in range(32)):
        fl.append('graphic %04X is not in the table and not empty' % g)
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    st = {'frame': 0, 'm': None, 'f': None}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        get = sim.memory.__getitem__
        R = list(sim.registers)
        if st['m'] is None:
            if not patch.extra_banks:
                patch.prepare(get)
            st['m'], st['f'] = Machine(patch), Figures(patch)
        if collect and len(states[pc]) < collect:
            states[pc].append((R, bytes(sim.memory[0:65536])))
        if pc in (PLOT, PLOTC):
            if _w(get, R[12]) == PIECE + 3:         # the panel: event() of the call has compared it
                return
            fl = plot_event(st['m'], pc, get, R, c, st)
        elif pc == PIECE:
            fl = piece_event(st['m'], get, R, c)
        elif pc in CELLS:
            fl = cells_event(st['m'], pc, get, R, c)
        else:
            fl = event(st['m'], st['f'], pc, get, R, c)
        for f in fl:
            fail(f.split(':')[0][:60], ('%04X' % pc, f[:200]))

    n, err = rzx.trace(rzx_path, set(JUMPS) | set(CALLS) | {PLOT, PLOTC, PIECE, FLASH} | set(CELLS), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


def piece_event(m, get, R, c):
    """An object laid in the panel: the build draws it as the original does, and its plotter is silent again."""
    c['pieces laid in the panel'] += 1
    so, sp_, fl = _both(m, get, R, PIECE + 3, 'e')
    code = [a for a in STORES]
    fl += _same(so, sp_, R[12], code)
    left = [a for a in code if sp_.memory[a] != 0xBE]
    if left:
        fl.append('stores not silent after a piece: %s' % ['%04X' % a for a in left])
    if not any(hwaddr.SCREEN <= q < hwaddr.ATTR for q in sp_.memory.ov):
        fl.append('no piece drawn in the panel')
    return fl


def cells_event(m, pc, get, R, c):
    """The object's cell colours: the build writes none; the registers that differ are loaded again before they are used."""
    c['object cells'] += 1
    stop = CELLS[1] + 4
    if pc == CELLS[1]:
        return []
    so, sp_, fl = _both(m, get, R, stop, 'e')
    fl += _same(so, sp_, R[12], range(hwaddr.ATTR, hwaddr.ATTR_END + 1), [i for i in CMP if i not in (0, 1, 2, 3, 4, 5, 6, 7)])
    if any(hwaddr.ATTR <= q <= hwaddr.ATTR_END for q in sp_.memory.ov):
        fl.append('the build wrote an object\'s cells')
    return fl


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def _at(R, pc, **kw):
    """Registers R at pc: BC (y, x), HL (graphic), the other A (colour), IX."""
    R = list(R)
    R[24] = pc
    if 'g' in kw:
        R[2], R[3], R[6], R[7], R[16] = kw['y'], kw['x'], kw['g'] >> 8, kw['g'] & 255, kw['c']
    if 'ix' in kw:
        R[8], R[9] = kw['ix'] >> 8, kw['ix'] & 255
    return R


def _with_list(mem, base, entries):
    mem = bytearray(mem)
    for k, (g, x, y, c) in enumerate(entries):
        mem[base + 5 * k:base + 5 * k + 5] = bytes([x, y, g & 255, g >> 8, c])
    mem[base + 5 * len(entries)] = 0xFF
    return bytes(mem)


def unit_tests(patch, states):
    """What the recordings do not reach: every picture at every shift, crowds, all four speeds, every step of the wipe, every hide with
    all places full, the ten objects, each of the eight pieces laid in the panel."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u.setdefault('why ' + '; '.join(fl)[:200], 1)
    got = [s for pc in list(CALLS) + [LISTP] for s in states.get(pc, [])]
    if not got:
        return u
    R0, mem0 = got[0]
    if not patch.extra_banks:
        patch.prepare(mem0.__getitem__)
    rnd, c = random.Random(1988), collections.Counter()
    call = {PLOT: S('local.call.puff'), PLOTC: S('local.call.drop_on')}
    base = {pc: _w(mem0.__getitem__, pc - 2) for pc in (LISTP, LISTC)}       # the operand of the LD IX before the head
    for n in range(NPIC):
        m, f = Machine(patch), Figures(patch)
        m.nm.set_speed(0)
        for shift in range(8):
            pc = call[PLOT if n < 17 or n in OBJECTS or n == NGFX else PLOTC]
            x, y, col = 8 * rnd.randrange(0, 29) + shift, rnd.randrange(0, 113), rnd.choice((2, 3, 5, 0x44, 0x47))
            fl = []
            for _ in range(2):              # on, off
                fl += event(m, f, pc, mem0.__getitem__, _at(R0, pc, g=gfx_of(n), x=x, y=y, c=col), c)
            fl += event(m, f, LISTP, _with_list(mem0, base[LISTP], []).__getitem__, _at(R0, LISTP, ix=base[LISTP]), c)
            if m.shown():
                fl.append('%d sprites left after the picture was taken off' % m.shown())
            ok('every picture, on and off', fl)
    names = [n for n in range(17, 104) if n not in OBJECTS]
    for k in range(60):
        m, f = Machine(patch), Figures(patch)
        m.nm.set_speed(k % 4)
        here, fl = {}, []
        for turn in range(6):
            for pc, pool, most in ((LISTC, names, 8), (LISTP, range(0, 14), 2)):
                L = []
                for key in list(here):
                    if key[0] == pc and rnd.random() < 0.7:
                        L.append(here.pop(key)[:3] + (2,))
                while sum(1 for q in here if q[0] == pc) < rnd.randrange(most + 1):
                    e = (gfx_of(rnd.choice(pool)), rnd.randrange(241), rnd.randrange(113), rnd.choice((2, 3, 4, 5, 6, 7, 0x47)))
                    if (pc,) + e[:3] not in here:
                        here[(pc,) + e[:3]] = e
                        L.append(e)
                fl += event(m, f, pc, _with_list(mem0, base[pc], L).__getitem__, _at(R0, pc, ix=base[pc]), c)
        fl = [q for q in fl if 'speed' not in q or k % 4 == 0]
        ok('random crowd', fl)
        if m.nm.nr[7] & 3 != k % 4:
            ok('the caller\'s speed back', ['speed %d, was %d' % (m.nm.nr[7] & 3, k % 4)])
        if k < 12:                          # the wipe over the crowd, then nothing is left
            mem = bytearray(mem0)
            for step in range(10, 0, -1):
                mem[R0[12] + 1] = step
                ok('a step of the wipe', [q for q in event(m, f, WIPE, bytes(mem).__getitem__, _at(R0, WIPE), c) if 'speed' not in q or k % 4 == 0])
            ok('nothing left by the wipe', ['%d sprites left' % m.shown()] if m.shown() or m.nm.clip != [0, 255, 0, FIELD - 1] else [])
        elif k < 36:                        # a hide over the crowd
            pc = HIDES[k % 3]
            fl = [q for q in event(m, f, pc, mem0.__getitem__, _at(R0, pc), c) if 'speed' not in q or k % 4 == 0]
            ok('%s with figures on show' % T_NAMES[pc], fl or (['%d sprites left' % m.shown()] if m.shown() else []))
    for way in (ROOM, TITLE, ENDING, WIPE):     # the green flash after a death, and every way out of it
        m, f = Machine(patch), Figures(patch)
        m.nm.set_speed(0)

        def draw(name, g, x, y, col):
            pc = S('local.call.' + name)
            return event(m, f, pc, mem0.__getitem__, _at(R0, pc, g=g, x=x, y=y, c=col), c)
        L = [(gfx_of(20 + 13 * k), 20 + 40 * k, 30, col) for k, col in enumerate((2, 7, 4, 5, 0x47))]   # 0x47: bright white, the puffs' own colour
        fl = event(m, f, LISTC, _with_list(mem0, base[LISTC], L).__getitem__, _at(R0, LISTC, ix=base[LISTC]), c)
        fl += draw('room_object', gfx_of(OBJECTS[0] + 4), 120, 80, 0)
        fl += event(m, f, LISTP, _with_list(mem0, base[LISTP], [(gfx_of(2), 90, 70, 0x47)]).__getitem__, _at(R0, LISTP, ix=base[LISTP]), c)
        ok('a crowd before the flash', fl)
        ok('the green flash', event(m, f, FLASH, mem0.__getitem__, _at(R0, FLASH), c))
        ok('a puff in the flash, white', draw('puff', gfx_of(15), 200, 90, 0x47))
        if way == WIPE:
            mem = bytearray(mem0)
            mem[R0[12] + 1] = 3                 # eight steps done
            fl = event(m, f, WIPE, bytes(mem).__getitem__, _at(R0, WIPE), c)
        else:
            fl = event(m, f, way, mem0.__getitem__, _at(R0, way), c)
        ok('out of the flash', fl or (['%d sprites left' % m.shown()] if m.shown() else []))
        fl = event(m, f, LISTC, _with_list(mem0, base[LISTC], L).__getitem__, _at(R0, LISTC, ix=base[LISTC]), c)
        fl += draw('room_object', gfx_of(OBJECTS[0] + 4), 120, 80, 0)
        fl += event(m, f, LISTP, _with_list(mem0, base[LISTP], [(gfx_of(2), 90, 70, 0x47)]).__getitem__, _at(R0, LISTP, ix=base[LISTP]), c)
        ok('own colours after the flash', fl)
    m, f = Machine(patch), Figures(patch)
    for piece in range(8):
        R = _at(R0, PIECE, g=gfx_of(OBJECTS[0] + piece), x=48 + 16 * (piece % 5), y=152 + 16 * (piece // 5), c=0)
        ok('a piece laid in the panel', piece_event(m, mem0.__getitem__, R, c))
        q = _at(R0, PLOT, g=GFX, x=40, y=40, c=7)
        ret = bytearray(mem0)
        ret[R0[12]:R0[12] + 2] = b'\x00\x90'            # not-address: a return the plotter never reaches by itself
        ok('the plotter silent after it', plot_event(m, PLOT, bytes(ret).__getitem__, q, c, None))
    if m.code[JOY + 1] != 0x1F:
        ok('the joystick port', ['port %02X' % m.code[JOY + 1]])
    return u


def _byte(sym, new, off=0):
    def f(patch):
        prof = copy.deepcopy(patch.prof)
        h = prof['hooks']
        b = bytearray(bytes.fromhex(h['rom']))
        o = int(h['syms'][sym], 16) - ROM_ORG + off
        b[o:o + len(new)] = new
        h['rom'] = b.hex().upper()
        return Patch(prof=prof, colours=patch.cmap, outline=patch.outline, solid=patch.solid)
    return f


def _loud(patch):
    q = Patch(prof=patch.prof, colours=patch.cmap)
    q.sites = [s for s in q.sites if s[0] != STORES[3]]
    return q


def _thick(patch):
    q = Patch(prof=patch.prof, colours=patch.cmap)
    base = q.prepare

    def prepare(peek):
        base(peek)
        b = bytearray(q.extra_banks[PAT_BANK])
        for n in range(NPIC):
            pix = picture(peek, n, q.cmap)
            for p in figoutline.outline(pix):
                if 0 <= p[0] < 16 and 0 <= p[1] < 16:
                    pix[p] = BLACK
            b[128 * n:128 * n + 128] = pattern(pix)
        q.extra_banks[PAT_BANK] = bytes(b)
        return q
    q.prepare = prepare
    return q


NEGATIVES = {
    'one store of the plotter left in': _loud,
    'a list never shown': _byte('neg_list', b'\xC9\x00'),
    'a new room leaves the sprites': _byte('neg_clear', b'\x00\x00\x00'),
    'the window does not close with the wipe': _byte('neg_wipe', b'\xC9'),
    'the figures keep their own colours in the green flash': _byte('e_flash', b'\x00' * 4),
    'the figures stay green after the flash': _byte('neg_unflash', b'\x00' * 4),
    'a bright white creature stays white in the green flash': _byte('h_switch.cre', b'\x00', 5),
    'sprites changed with the beam on them': _byte('h_beam', b'\xC9'),
    'the player in the draw\'s own colour': _byte('h_switch.white', b'\x00\x00'),
    # LD A,E / AND 7 at h_switch.known made LD A,E / LD A,7: every creature white, whatever ink the game gives it
    'a creature in another colour than the game\'s': _byte('h_switch', b'\x3E\x07', 32),
    'an outline two pixels thick': _thick,
}


def negative_patches(patch):
    return [(n, f(patch)) for n, f in NEGATIVES.items()]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['draws'] or not c['layers compared']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'the colour cells each draw of a figure touches: the bytes the original\'s plotter paints '
                            'against those the build\'s writes', c['visible cells painted by the original'],
                            c['visible cells painted by the build'], c['visible cells painted by the original'])
        outcome = {}
        for nname, q in negative_patches(patch):
            caught = [k for k in verify(q, r, stop=min(quick or 800, 800))[0] if k.endswith('!')]
            outcome[nname] = bool(caught or [k for k in unit_tests(q, states) if k.endswith('FAIL!')])
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    for w in why[:5]:
        say('            %s' % w)
    say('Verify    : %s  %d frames, %d draws of the plotters, %d lists, %d draws outside them, %d object cells, %d layers compared '
        '(%d sprite pixels), max %d figures; cells painted: original %d, build %d -> %s' % (
            os.path.basename(r), c['frames'], c['draws'], c['hooks, list'], c['hooks, other'], c['object cells'], c['layers compared'],
            c['sprite pixels compared'], c['most figures'], c['visible cells painted by the original'],
            c['visible cells painted by the build'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for kind in ('list', 'other'):
        n = c['hooks, ' + kind]
        if n:
            say('            T a hook adds, %s: mean %d, most %d' % (kind, c['T added, ' + kind] // n, c['T added, %s, most' % kind]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : underground (the XOR plotters store nothing; one switched list of figures shown as sprites)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex',
            'toggles': dict(figoutline.toggle(name + '_nooutline.nex'), **seethrough.toggle(name + '_seethrough.nex'))}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

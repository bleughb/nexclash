"""Marsport (48K) - engine 'marsport': the figures as hardware sprites, one fixed colour each, over the game's own screen. Facts
and decisions: games/marsport.md; hooks: asm/marsport_hooks.asm; the game's places: docs/sites/marsport.json (no game address
stands in this module).

The game composes a picture in a back buffer and copies it to the screen. The drawers run unchanged, so every buffer and screen
byte is the original's. The hooks record each figure as it is drawn (its graphic, place, mirroring) and each opaque block drawn
after one; the show routine is wrapped: the figures' patterns, made from the game's own graphics when the build is made, go into
the hidden half of the pattern memory, the sprites change over while the beam is below the play area, the game's copy follows at
28 MHz ahead of the beam, and the rest of the original's time is waited out.

The verify replays the ORIGINAL: at every site the original against the patched code (registers but R, memory outside the stub
block, speed, MMU, ports); the expected picture of the figures comes from running the original's own drawing loops over an empty
and a filled buffer, block by block in draw order, and is held against the original's screen and against the sprite layer.
"""
import collections
import copy
import hashlib
import os

import numpy as np

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck
from .build import rom48

ENGINE = 'marsport'
T = sitetable.load(ENGINE)
S = T.site
OBJ, PL, PR, MENU, SHOW = (S('local.' + n) for n in ('object.place', 'player.draw', 'player.restore', 'menu.clear', 'show'))
MODE, SHOWF, SIZE_V, STRIDE_V, CLIP_V = (S('local.var.' + n) for n in ('mode', 'show', 'size', 'stride', 'clip'))
DATA_V, POSE = S('local.var.data'), S('local.var.pose')
GFX = S('local.gfx.table')
BUF, STUB = S('buffer.base'), S('scratch.area')
BUF_END = BUF + S('buffer.size')
LINEB, LINES = 34, 80                            # not-address: buffer bytes a pixel line, pixel lines in the play area
RAM = hwaddr.BANK_SIZE
OUTLINE_TOGGLE = 'Outline off'                           # the NXC menu name (at most 25 characters); ON = the outline gone
OUTLINE_WHAT = "the outline round each figure (in the room's own colour) removed: the figures solid inside their own shape only"
HPAGE, GPAGE, PPAGE = 24, 1, 28                  # not-address: 8K pages: the hooks (asm HPAGE), the game's in slot 7, the first pattern page
RPAGE = 26                                       # not-address: the upper half of Sinclair's ROM, for the alternate ROM
ROM_REGS = 0x386E                                # not-address: the ROM's unused bytes: the start-up's register block
SLOT1, SLOT7 = 0x2000, 0xE000                    # not-address: where the hook page and the pattern pages stand
NGFX = 144                                       # not-address: graphics in the game's table
WALK = ((2, 32), (3, 33), (4, 34), (5, 35), (6, 36), (7, 37), (9, 32), (10, 33), (11, 34), (12, 35), (13, 36), (14, 37), (16, 38),
        (18, 39), (19, 39), (20, 40), (21, 41))   # not-address: the player's poses, each with its mask
CREATURE, BALL, BELL, SHOT, HIT = tuple(range(49, 55)), tuple(range(61, 67)), tuple(range(55, 61)), 77, (78, 79)     # not-address: graphics
PALETTES = {**{g: 1 for g in CREATURE}, **{g: 2 for g in BALL}, **{g: 3 for g in BELL}, SHOT: 4, **{g: 4 for g in HIT}}
FIGURES = WALK + tuple((g, None) for g in CREATURE) + tuple((g, 42) for g in BALL) + tuple((g, 43) for g in BELL) + \
    ((SHOT, None),) + tuple((g, None) for g in HIT)      # (graphic, mask): None = drawn over the scenery with no mask of its own
COLOURS = [(0, 0)] * 5                           # RRRGGGBB, last blue bit: asm pal: every figure black, as in the original
ROOM, PAPERS = S('local.room.colour'), (0, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # asm papers: the outline and gaps
SPRITE_CLIP = (0, 255, 0, LINES - 1)
CMP = list(hooklib.CMP)                          # every register but R: the game does not read R (A1, survey)
FAST = 6.5                                       # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T, T_LINE, NLINES, TOP = 69888, 224, 312, 64   # not-address: T a 48K frame, T a line, lines a frame, lines from the interrupt to the display
WINDOW_TOL = (0.985, 1.03)                       # the show routine's time over the original's
CONTROL_SPAN = 12000                             # frames each negative control replays: past the first creature (10,384)
LATE_TOL, LATE_LINES, LATE_ONE_IN = 1.10, (LINES, LINES + 2), 10000      # not-address: a show ready just past the last line the sprites
#   may change on waits most of a frame's picture for the next chance and can end some lines late: allowed only then, up to this, and
#   for no more than one show in so many (the game's own wait, 4 frames a pass, takes it up)
DEAD = 96                                        # stack bytes below SP a hook may leave different
SITES = {   # addr: (kind, resume)
    OBJ: ('object draw', OBJ + 3), PL: ('player draw', PL + 4), PR: ('erase', PR + 3), MENU: ('menu', MENU + 3), SHOW: ('show', SHOW + 3)}
SITE_ENTRY = {'local.object.place': 'e_ob', 'local.player.draw': 'e_pl', 'local.player.restore': 'e_pr', 'local.menu.clear': 'e_mn', 'local.show': 'e_sh'}
P0 = S('plotter.entry')
LOOPS = {P0 + 0x16A: P0 + 0x199, P0 + 0x19C: P0 + 0x214, P0 + 0x217: P0 + 0x236, P0 + 0x239: P0 + 0x288, PL: PL + 0x1F}
#                                 the drawing loops -> their ends: masked aligned, masked half a cell, opaque aligned, opaque half, the player
MASKED = tuple(LOOPS)[:2]
SHOW_RET = SHOW + 0x33                           # the show routine's RET, whole or shutter
INTERIORS = {a + k: a for a, (_k, r) in SITES.items() for k in range(1, 3)}
COLOUR_NOTE = ('every figure black, as in the original; inside and round them the colour of the room')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_marsport(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- the pictures: patterns from the game's own graphics ------------------------------------------------------------
def graphic(mem, g, base=0):
    """Graphic g of the game's table -> (its rows as a bool array, its bytes a row, mirrored now)."""
    p = GFX + 4 * g
    a, h, w = (mem[p] | mem[p + 1] << 8) + base & 0xFFFF, (mem[p + 2] & 127) * 8, mem[p + 3] & 127
    return np.unpackbits(np.frombuffer(bytes(mem[a:a + h * w]), np.uint8)).reshape(h, 8 * w).astype(bool), w, mem[p + 3] >> 7


def table_base(mem):
    """What the game's start adds to the table's addresses: 0 once it has run. The table's first graphic follows the table's end in both."""
    a = mem[GFX + 8] | mem[GFX + 9] << 8
    return 0 if a >= RAM else FIRST_GFX - a


FIRST_GFX = S('local.gfx.data')


def picture(ink, inside, outline=True, inner=2):
    """The pixels of one figure with a margin of 4 columns and 1 row: 1 its ink, 2 black (inside its mask, or the outline)."""
    h, w = ink.shape
    q = np.zeros((h + 2, w + 8), np.uint8)
    body = np.zeros(q.shape, bool)
    body[1:-1, 4:-4] = inside | ink
    if outline:
        ring = body.copy()
        ring[1:] |= body[:-1]
        ring[:-1] |= body[1:]
        ring[:, 1:] |= body[:, :-1]
        ring[:, :-1] |= body[:, 1:]
        q[ring & ~body] = 2
    q[body] = inner
    q[1:-1, 4:-4][ink] = 1
    return q


def cut_tiles(q):
    """A picture -> [(x in 4-pixel steps, y, its 128 pattern bytes)], from the figure's own corner; empty tiles left out."""
    out = []
    rows = np.flatnonzero(q.any(1))
    y = rows[0]
    while y <= rows[-1]:
        band = np.zeros((16, q.shape[1] + 16), np.uint8)
        part = q[y:y + 16]
        band[:len(part), :part.shape[1]] = part
        cols = np.flatnonzero(band.any(0))
        if len(cols):
            x = cols[0] // 4 * 4
            while x <= cols[-1]:
                t = band[:, x:x + 16]
                if t.any():
                    out.append((int(x) // 4 - 1, int(y) - 1, (t[:, ::2] << 4 | t[:, 1::2]).astype(np.uint8).tobytes()))
                x += 16
        y += 16
    return out


class Patch:
    name = 'Marsport: the figures as hardware sprites over the game\'s own screen (overlay, RAM stubs, hook page at slot 1)'
    hook_page_data = b''
    uses_printer_buffer = True          # the player block's copy lives in the printer buffer
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    inner = 2

    def __init__(self, prof=None, outline=True):
        h = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs = bytes.fromhex(h['stubs'])
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[self.syms['pal'] - self.setup_call:][:2 * len(COLOURS)] != bytes(b for c in COLOURS for b in c):
            raise ValueError('the setup\'s colours are not COLOURS')
        if self.syms['stubs'] != STUB:
            raise ValueError('the stubs are not assembled at scratch.area')
        self.code = bytes.fromhex(h['page'])
        self.poke = {}                  # a negative control's bytes in the hook page
        self.page, self.pages = bytearray(self.code.ljust(8192, b'\0')), []
        self.outline = outline          # the NXC option (ON by default)
        self.tail_addr = None
        # Sinclair's ROM as the build's own (alternate ROM image 1). The snapshot stands in BASIC's PAUSE and goes on through the ROM's
        # statement loop, which NextZXOS's 48K ROM does not have there (a reset at the first key); and that ROM's interrupt routine calls
        # 0x386E, in the slot the hook page stands in
        self.slot1, self.altrom = (RPAGE, ROM_REGS), (ROM_REGS, ROM_REGS + 20)          # not-address: the register block's bytes
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        self.sites = [(S(n), T.expected(n)[:3], jp(self.syms[e])) for n, e in SITE_ENTRY.items()]
        self.extra_banks = {}
        self._mk()

    def _mk(self):
        self.psite = {}
        for a, old, new in self.sites:
            for k, b in enumerate(new):
                self.psite[a + k] = b
        for k, b in enumerate(self.stubs):
            self.psite[STUB + k] = b

    def pictures(self, mem):
        """The hook page's tables and the pattern pages from the game's graphics (mem: 64K)."""
        y = self.syms
        page, base = bytearray(self.code.ljust(8192, b'\0')), table_base(mem)
        put = lambda a, b: page.__setitem__(slice(a - SLOT1, a - SLOT1 + len(b)), b)
        pages, places = [bytearray()], bytearray()
        self.tiles = {}
        for n, (g, mask) in enumerate(FIGURES):
            ink, w, m = graphic(mem, g, base)
            inside = ink if mask is None else graphic(mem, mask, base)[0] ^ (base == 0)      # the game's start turns the masks over
            if m:
                raise ValueError('graphic %d is held mirrored in this snapshot' % g)
            tl = cut_tiles(picture(ink, inside, self.outline, self.inner))
            self.tiles[g] = tl
            if len(pages[-1]) + 128 * len(tl) > 8192:
                pages.append(bytearray())
            put(y['v_ft'] + g, bytes([n]))
            put(y['v_pal'] + g, bytes([PALETTES.get(g, 0) << 4]))
            put(y['v_fr'] + 8 * n, bytes([PPAGE + len(pages) - 1]) + (SLOT7 + len(pages[-1])).to_bytes(2, 'little') + bytes([len(tl), 2 * w]) +
                (y['v_tiles'] + len(places)).to_bytes(2, 'little'))
            for x, ty, b in tl:
                places += bytes([x & 255, ty & 255])
                pages[-1] += b
        put(y['v_tiles'], bytes(places))
        if len(places) > y['vars_end'] - y['v_tiles']:
            raise ValueError('the tile places do not fit')
        for a, b in self.poke.items():
            put(a, b)
        self.page, self.pages = page, [bytes(q.ljust(8192, b'\0')) for q in pages]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Marsport patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Marsport dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
        self.pictures(bytes(RAM) + bytes(ram))
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        ram[STUB - RAM:STUB - RAM + len(self.stubs)] = self.stubs
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {HPAGE // 2: bytes(self.page) + bytes(8192), RPAGE // 2: rom48()[8192:16384] + bytes(8192)}      # not-address: the ROM's upper half
        for k in range(0, len(self.pages), 2):
            self.extra_banks[(PPAGE + k) // 2] = b''.join(self.pages[k:k + 2]).ljust(RAM, b'\0')


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the hook page, the stub block, the Next's registers, sprite attributes, patterns."""
    def __init__(self, patch):
        self.code, self.stub = bytearray(patch.page), {}
        self.nr = {7: 0, 0x51: 255, 0x57: GPAGE, 0x15: 1}
        self.attrs, self.pattern = [[0] * 5 for _ in range(128)], bytearray(16384)               # not-address: the pattern memory's size
        self.pal = {16 * k + 2: 0 for k in range(len(COLOURS))}       # the outline's entries: black from the start-up, then what the hooks write

    def shown(self):
        return [s for s in range(128) if self.attrs[s][3] & 0x80]

    def layer(self, problems=None):
        """The sprite layer inside the clip window: 192 x 256 colour indexes, 0 where no sprite pixel is; later sprites on top."""
        out = np.zeros((544, 544), np.uint8)          # not-address: the 9-bit sprite plane with a margin
        pat = np.frombuffer(bytes(self.pattern), np.uint8).reshape(128, 16, 8)
        for a0, a1, a2, a3, a4 in self.attrs:
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80) or a2 & 6 or a4 & 0x3F:
                if problems is not None:
                    problems.append('not a plain 4-bit sprite')
                continue
            p = pat[(a3 & 0x3F) << 1 | a4 >> 6 & 1]
            t = np.empty((16, 16), np.uint8)
            t[:, ::2], t[:, 1::2] = p >> 4, p & 15
            if a2 & 8:
                t = t[:, ::-1]
            q = out[a1:a1 + 16, (a2 & 1) * 256 + a0:(a2 & 1) * 256 + a0 + 16]
            q[t > 0] = (a2 & 0xF0) + t[t > 0]
        out = out[32:224, 32:288].copy()
        x0, x1, y0, y1 = SPRITE_CLIP
        out[:y0], out[y1 + 1:], out[:, :x0], out[:, x1 + 1:] = 0, 0, 0, 0
        return out


class _Model(hooklib.NextModel):
    """Notes what the hooks write into the sprite palette (a method of its own: the Z80N instructions are bound when it is made)."""
    pal = None

    def nextreg(self, reg, v):
        if reg == 0x41 and self.pal is not None:
            self.pal[self.nr.get(0x40)] = v
        super().nextreg(reg, v)


class _Ov:
    """64K view of the live memory; writes stay in ov."""
    def __init__(self, get, psite=None):
        self.get, self.ov, self.psite, self.romw = get, {}, psite or {}, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: the hook page in slot 1 and a pattern page in slot 7 while the MMU maps them; notes the line of each screen row."""
    def __init__(self, get, patch, st):
        _Ov.__init__(self, get, patch.psite)
        self.patch, self.st, self.rows, self.nm = patch, st, None, None
        self.ov.update(st.stub)

    def __getitem__(self, a):
        if a < RAM:
            if a >= SLOT1 and self.st.nr.get(0x51) == HPAGE:
                return self.st.code[a - SLOT1]
        elif a >= SLOT7 and self.st.nr.get(0x57) != GPAGE:
            return self.patch.pages[self.st.nr[0x57] - PPAGE][a - SLOT7]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if SLOT1 <= a < RAM and self.st.nr.get(0x51) == HPAGE:
            self.st.code[a - SLOT1] = v
        elif a >= SLOT7 and self.st.nr.get(0x57) != GPAGE:
            self.romw += 1                                        # a pattern page is only read
        else:
            if self.rows is not None and a & 31 == 31 and RAM <= a < hwaddr.ATTR:
                y = (a >> 5 & 0xC0) | (a >> 2 & 0x38) | (a >> 8 & 7)
                self.rows.append((y, self.nm.now()))
            _Ov.__setitem__(self, a, v)


class _Ports:
    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _run(sim, stop, stop_sp, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while n == 0 or R[24] != stop or R[12] != stop_sp:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _stub_area(a):
    return STUB <= a < STUB + 68


def show_step(get):
    """The time table's index for this show: the shutter's step, or 23 for a whole picture with its colours."""
    return get(SHOWF + 2) if get(SHOWF) & 0x10 else 23


def shift_of(get):
    """How far down the shutter shows the buffer, in pixel lines (None: nothing of it)."""
    a = show_step(get)
    return 0 if a in (0, 22, 23) else None if a == 12 else 8 * a if a < 12 else 8 * (a - 22)


def event(patch, pc, get, R, st, whole=True, speed=0):
    """The original's and the patched code from this state to the site's resume point (the show: to its return; whole False: without the
    copy, whose code and time are the original's). -> (failures, original's view, figures: the time added; the show: its time over the
    original's, the change-over's video line, how far the copy stays ahead of the beam)."""
    from .simpool import machine
    fl, info = [], {}
    Sim = _rw()
    o = _Ov(get)
    show = pc == SHOW
    ret, sp0 = (get(R[12]) | get(R[12] + 1) << 8, R[12] + 2) if show else (SITES[pc][1], R[12])
    so = machine(Sim, o, list(R), 'mp-o')
    po = _Ports()
    so.set_tracer(po)
    if whole or not show:
        if not _run(so, ret, sp0):
            fl.append('original did not reach the end of the site')
        t_o = so.registers[25] - R[25]
    p = _OvP(get, patch, st)
    sp = machine(Sim, p, list(R), 'mp-p')
    nm = _Model(sp, speed=speed, fast=FAST)
    nm.pattern, nm.attrs = st.pattern, st.attrs
    nm.pal = st.pal
    st.nr[7] = speed
    nm.nr = st.nr
    p.nm = nm
    t0 = nm.real = float(((R[25] % FRAME_T) // T_LINE - TOP) % NLINES * T_LINE)
    try:
        if show:
            y = patch.syms
            if not _run(sp, y['e_sh'] + 3, R[12]):
                return fl + ['hook did not reach the show routine'], o, info
            info['line'] = nm.line()
            info['flip'] = nm.now()
            want = {k: R[k] for k in CMP}
            want[6], want[7] = SHOWF >> 8, SHOWF & 255
            for i in CMP:
                if sp.registers[i] != want[i]:
                    fl.append('register %d: before the show routine' % i)
            if st.nr.get(7) != 3:
                fl.append('the copy does not run at 28 MHz')
            if whole:
                p.rows = []
                if not _run(sp, y['e_en'], R[12]):
                    return fl + ['the show routine did not return'], o, info
                start = info['flip'] // T_LINE // NLINES * NLINES * T_LINE
                info['ahead'] = min([(start + (NLINES + ln) * T_LINE - t) / T_LINE for ln, t in p.rows] or [0])
                p.rows = None
            else:
                t_o = TIMES(patch)[show_step(get)] * T_LINE
                nm.real, nm.t_last = nm.now() + t_o / FAST, sp.registers[25]
                sp.registers[24] = y['e_en']
        reached = _run(sp, ret, sp0)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, info
    if not reached:
        return fl + ['hook did not reach the end of the site'], o, info
    if whole or not show:
        for i in CMP:
            if so.registers[i] != sp.registers[i]:
                fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM or a pattern page')
    if st.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, st.nr.get(7, 0)))
    if st.nr.get(0x51) != 255 or st.nr.get(0x57) != GPAGE:
        fl.append('MMU not restored')
    if nm.c['upload into a shown pattern!']:
        fl.append('a pattern on show was written over')
    if po.ports:
        fl.append('the original writes a port at a site')
    if whole or not show:
        top = sp.registers[12]
        for a in set(o.ov) | set(p.ov):
            if top - DEAD <= a < top or _stub_area(a):
                continue
            if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
                fl.append('memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
                break
    st.stub = {a: v for a, v in p.ov.items() if _stub_area(a)}
    info['time'] = nm.now() - t0
    info['orig'] = t_o
    return fl, o, info


def TIMES(patch):
    a = patch.syms['v_time'] - SLOT1
    return [patch.code[a + 2 * k] | patch.code[a + 2 * k + 1] << 8 for k in range(24)]


# ---- what the original draws ----------------------------------------------------------------------------------------
def drawn(pc, get, R, memo):
    """One draw of the original by its own loop, run over an empty and a filled buffer: (ink, settled) as 80 x 256 arrays: the pixels it
    sets, the pixels it settles whatever lay there (its ink and the holes inside its mask, or a whole opaque block)."""
    from .simpool import machine
    rows, w, stride = get(SIZE_V), get(SIZE_V + 1), get(STRIDE_V)
    ptr = R[12] if pc != PL else None
    d = get(ptr) | get(ptr + 1) << 8 if ptr else get(DATA_V) | get(DATA_V + 1) << 8
    m = get(DATA_V) | get(DATA_V + 1) << 8 if ptr else R[4] << 8 | R[5]
    n = rows * (stride if ptr else w)
    key = (pc, R[6] << 8 | R[7], rows, w, stride, get(CLIP_V) & 3, bytes(get(a & 0xFFFF) for a in range(d - 1, d + n)), bytes(get(a & 0xFFFF) for a in range(m - 1, m + n)))
    if key in memo:
        return memo[key]
    res = []
    for fill in (0, 0xFF):
        o = _Ov(get)
        for a in range(BUF - LINEB, BUF_END + 9 * LINEB):
            o.ov[a] = fill
        sim = machine(_rw(), o, list(R), 'mp-f')
        sim.set_tracer(_Ports())
        if not _run(sim, LOOPS[pc], R[12] + (0 if pc == PL else 2)):          # the object loops pop the data pointer
            return None
        b = np.frombuffer(bytes(o.ov[a] for a in range(BUF, BUF_END)), np.uint8).reshape(LINES, LINEB)[:, :32]
        res.append(np.unpackbits(b, axis=1).astype(bool))
    memo[key] = res[0], res[0] == res[1]
    return memo[key]


def ring_of(body):
    r = np.zeros_like(body)
    r[1:] |= body[:-1]
    r[:-1] |= body[1:]
    r[:, 1:] |= body[:, :-1]
    r[:, :-1] |= body[:, 1:]
    return r & ~body


SCREEN_IDX = np.array([[hwaddr.SCREEN + (y & 0xC0) * 32 + (y & 7) * 256 + (y & 0x38) * 4 + x for x in range(32)] for y in range(LINES)]) - hwaddr.SCREEN


def play_area(mem):
    """The play area of the original's screen as 80 x 256 bits."""
    b = np.frombuffer(bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 0x1000]), np.uint8)               # not-address: the first two thirds
    return np.unpackbits(b[SCREEN_IDX], axis=1).astype(bool)


def raw_area(mem):
    return bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 0x800]) + b''.join(bytes(mem[a:a + 64]) for a in range(hwaddr.SCREEN + 0x800, hwaddr.SCREEN + 0x1000, 256))    # not-address: the play area's thirds


def expected(draws, dy, outline=True):
    """(the sprite layer as it must be, the ink of the figures that nothing drawn later touches), shifted by dy lines."""
    e, ink_seen, plain_seen = np.zeros((LINES, 256), np.uint8), np.zeros((LINES, 256), bool), np.zeros((LINES, 256), bool)
    if dy is None:
        return e, ink_seen, plain_seen
    for pal, ink, settled in draws:
        if pal is None:                      # an opaque block over whatever was drawn before
            e[settled] = 0
            ink_seen[settled] = plain_seen[settled] = False
            continue
        if outline:
            e[ring_of(settled)] = pal << 4 | 2
        e[settled & ~ink] = pal << 4 | 2
        e[ink] = pal << 4 | 1
        ink_seen |= ink
        plain_seen &= ~ink
        hole = settled & ~ink
        plain_seen |= hole
        ink_seen &= ~hole
    if dy:
        out = []
        for q in (e, ink_seen, plain_seen):
            t = np.zeros_like(q)
            if dy > 0:
                t[dy:] = q[:-dy]
            else:
                t[:dy] = q[-dy:]
            out.append(t)
        return tuple(out)
    return e, ink_seen, plain_seen


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sample=97):
    """Replay the recording (the original); every site against the patched code; every show: the sprite layer against the figures the
    original drew and against its screen. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c, ex, states, cnt = collections.Counter(), collections.defaultdict(list), [], collections.Counter()
    memo, late = {}, []
    v = {'frame': 0, 'st': State(patch), 'draws': [], 'cur': None, 'real': 0.0, 'orig': 0.0, 'area': None, 'busy': False, 'ahead': 999, 'worst': 0.0, 'debt': 0.0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((v['frame'],) + tuple(info))

    def on_frame_end(sim):
        v['frame'] += 1
        if v['area'] is not None and not v['busy'] and v['st'].shown():
            c['frames with figures between two shows: the screen under them as it was'] += 1
            if raw_area(sim.memory) != v['area']:
                fail('the play area changed under the sprites outside the show routine')
                v['area'] = None
        if progress and v['frame'] % 20000 == 0:          # not-address: a count of frames
            progress(v['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        get = m.__getitem__
        R = list(sim.registers)
        if pc in INTERIORS:
            cnt[pc] += 1
            return
        if pc == SHOW_RET:
            return after_show(m, get)
        if pc in LOOPS and (pc != PL):
            r = drawn(pc, get, R, memo)
            if r is None:
                return fail('figure model did not reach the loop end')
            g = v['cur']
            own = g is not None and pc in MASKED and g[0] in patch.tiles
            if own and g[0] in (SHOT,):
                r = r[0], r[0]               # its own mask: the original wipes the whole block behind it; the sprite is its ink
            if own:
                v['draws'].append((PALETTES[g[0]],) + r)
                c['object draws shown as sprites'] += 1
            elif pc not in MASKED or (g is not None and g[0] == g[1]):
                v['draws'].append((None,) + r)
                c['opaque blocks'] += 1
            else:
                c['masked draws that are no known figure (stay in the screen)'] += 1
            return
        kind = SITES[pc][0]
        c[kind] += 1
        st = v['st']
        if collect and sum(1 for x in states if x[0] == pc and (pc != SHOW or x[2][SHOWF] & 16 == get(SHOWF) & 16)) < collect and c[kind] % 5 == 1:
            states.append((pc, R, bytes(m[0:65536]), bytes(st.code), [list(a) for a in st.attrs], bytes(st.pattern)))
        if pc == OBJ:
            ix = R[8] << 8 | R[9]
            v['cur'] = (get(ix + 11), get(ix + 12)) if get(MODE) != 3 else None        # not-address: the object's graphic and its mask
        elif pc == PL:
            g = get(POSE)
            r = drawn(pc, get, R, memo)
            if g in patch.tiles and r is not None:
                v['draws'].append((0,) + r)
            else:
                fail('a pose of the player with no picture', (g,))
        elif pc in (PR, MENU):
            v['draws'] = []
        elif pc == SHOW:
            v['busy'] = True
        whole = pc != SHOW or c['show'] % sample == 1
        fl, o, info = event(patch, pc, get, R, st, whole)
        for k in fl:
            fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
        if 'time' in info:
            v['real'] += info['time']
            v['orig'] += info['orig']
        if pc == SHOW and not fl:
            q = (info['time'] + v['debt']) / info['orig']         # with the record hooks since the last show, which it gives back
            v['debt'] = 0.0
            v['worst'] = max(v['worst'], q)
            c['shows run whole, with the copy'] += whole
            if WINDOW_TOL[1] < q <= LATE_TOL and LATE_LINES[0] <= info['line'] <= LATE_LINES[1]:
                c['shows that ended late behind the wait for the beam'] += 1
                late.append((v['frame'], round(q, 3)))
            elif not WINDOW_TOL[0] <= q <= WINDOW_TOL[1]:
                fail('show: its time is not the original\'s', (round(q, 3), show_step(get)))
            if not LINES <= info['line'] <= 311:
                fail('the sprites changed over while the beam was in the play area', (info['line'],))
            if 'ahead' in info:
                v['ahead'] = min(v['ahead'], info['ahead'])
                if info['ahead'] < 1:
                    fail('the beam overtook the copy', (round(info['ahead'], 1),))
        elif pc != SHOW and not fl:
            c['T the record hooks add (3.5 MHz)'] += info['time'] - info['orig']
            v['debt'] += info['time'] - info['orig']
        if pc == MENU and st.shown():
            fail('sprites left shown over the menu', (len(st.shown()),))
        if fl:
            v['st'] = State(patch)              # on from a clean state: one fault is not counted at every later check
        c['records or sprites lost (a table full)'] = st.code[patch.syms['v_lost'] - SLOT1]

    def after_show(m, get):
        st = v['st']
        v['busy'] = False
        v['area'] = raw_area(m)
        dy = shift_of(get)
        want, ink, hole = expected(v['draws'], dy, getattr(patch, 'judge_outline', patch.outline))
        scr = play_area(m)
        bad = int((ink & ~scr).sum()) + int((hole & scr).sum())
        shots = any(p == PALETTES[SHOT] for p, _i, _s in v['draws'])
        if bad and not shots:
            fail('model: the original\'s screen does not show the figure so', (bad,))
        probs = []
        lay = st.layer(probs)[:LINES]
        for p in probs[:1]:
            fail('show: ' + p)
        c['pictures checked'] += 1
        c['with the shutter moving'] += dy != 0
        c['figure pixels compared'] += int((want > 0).sum())
        c['most sprites on show'] = max(c['most sprites on show'], len(st.shown()))
        c['most figures in a picture'] = max(c['most figures in a picture'], sum(1 for d in v['draws'] if d[0] is not None))
        diff = lay != want
        edge = diff & (want == 0) & (lay & 15 == 2)
        edge[:, 1:255] = False               # the outline of a figure part that lies past the screen's edge
        c['outline pixels at the screen edge, of parts past it'] += int(edge.sum())
        diff &= ~edge
        miss, extra, wrong = diff & (lay == 0), diff & (want == 0), diff & (lay > 0) & (want > 0)
        for nm, q in (('figure pixels with no sprite pixel', miss), ('sprite pixels where no figure pixel is', extra), ('a pixel in another colour', wrong)):
            if q.any():
                ys, xs = np.nonzero(q)
                fail('show: ' + nm, (int(q.sum()), int(xs[0]), int(ys[0])))
        c['visible: cells checked'] += int(np.count_nonzero(np.add.reduceat(np.add.reduceat(lay > 0, np.arange(0, LINES, 8), 0), np.arange(0, 256, 8), 1)))
        n = [d[0] for d in v['draws'] if d[0] is not None]
        c['pictures with the player'] += 0 in n
        if n:
            c['pictures with the outline in the room\'s colour'] += 1
            if [st.pal.get(16 * k + 2) for k in range(len(COLOURS))] != [PAPERS[get(ROOM) >> 3 & 15]] * len(COLOURS):
                fail('show: the outline has not the colour of the room')

    pcs = set(SITES) | set(INTERIORS) | set(LOOPS) | {SHOW_RET}
    n, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if len(late) > max(1, c['show'] // LATE_ONE_IN):
        fail('too many shows end late behind the wait for the beam', (len(late), c['show']))
    if late:
        ex['shows that ended late behind the wait for the beam (frame, time over the original\'s)'] = late[:8]
    if err:
        fail('replay desynchronised', (err[:80],))
    ex['pace: the show routine\'s time and the hooks over the original\'s (28 MHz as %.1f x)' % FAST] = [round(v['real'] / max(1, v['orig']), 4)]
    ex['pace: the longest show over the original\'s'] = [round(v['worst'], 4)]
    ex['the copy ahead of the beam, least, in lines'] = [round(v['ahead'], 1)]
    for a in INTERIORS:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _case(patch, case, speed, shown=False, pc=None, whole=True):
    """One site run from a captured state with this patch's own hook page (a control's) and the state's variables."""
    pc0, R, mem, code, attrs, pattern = case
    st = State(patch)
    y = patch.syms
    lo, hi = y['v_spd'] - SLOT1, y['v_ft'] - SLOT1            # the variables and records; code and tables are the patch's
    st.code[lo:hi] = code[lo:hi]
    for a, b in patch.poke.items():
        st.code[a - SLOT1:a - SLOT1 + len(b)] = b
    st.attrs, st.pattern = [list(a) for a in attrs], bytearray(pattern)
    if shown:
        for k in range(8):
            st.attrs[k] = [40, 40, 0, 0xC0 | k >> 1, 0x80 | (k & 1) << 6]
        st.code[y['v_shown'] - SLOT1] = 8
    R2 = list(R)
    R2[24] = pc or pc0
    st.code[y['v_calls'] - SLOT1] = 0
    fl, _o, info = event(patch, R2[24], mem.__getitem__, R2, st, whole, speed)
    return fl, st, info


def unit_tests(patch, states):
    """Every site entered at each CPU speed from captured states (exit speed, same result); the menu's hide, which the recording never
    reaches, from the show states with sprites on show (hooklib.hide_cases); the shutter's every step, its time and its shift; a show
    begun on every 13th video line, the beam and the time held."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    for s in states:
        by[s[0]].append(s)
    for pc, lst in by.items():
        def run(site, clock):
            fl, st, _i = _case(patch, lst[0], clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (SITES[site][0], clock, k[:60])] += 1
            return st.nr.get(7, 0), (st.layer().tobytes(), [tuple(a) for a in st.attrs], bytes(st.code[patch.syms['v_n'] - SLOT1:patch.syms['v_n'] - SLOT1 + 2]))
        k, _rows = hooklib.every_site([pc], run)
        c.update(k)

    def run_hide(pc, case, speed):
        fl, st, _i = _case(patch, case, speed, shown=True, pc=pc)
        n = patch.syms['v_n'] - SLOT1
        return fl + (['the records are kept'] if st.code[n] or st.code[n + 1] else []), st.shown()
    if by[SHOW]:
        c.update(hooklib.hide_cases(by[SHOW], {MENU: 'menu'}, run_hide))
    whole = [s for s in by[SHOW] if s[3][patch.syms['v_nfig'] - SLOT1]][:2]
    for s in whole:
        rest = None
        for step in range(23):
            mem = bytearray(s[2])
            mem[SHOWF] |= 0x10
            mem[SHOWF + 2] = step
            fl, st, info = _case(patch, (SHOW, s[1], mem) + s[3:], 0)
            lay, dy = st.layer()[:LINES], shift_of(mem.__getitem__)
            rest = lay if rest is None else rest
            want = np.zeros_like(rest)
            if dy is not None and abs(dy) < LINES:
                want[max(0, dy):LINES + min(0, dy)] = rest[max(0, -dy):LINES - max(0, dy)]
            if not rest.any() or not np.array_equal(want, lay):
                fl = fl + ['the figures do not stand with the moving picture']
            q = info.get('time', 0) / max(1, info.get('orig', 1))
            ok = not fl and WINDOW_TOL[0] <= q <= WINDOW_TOL[1]
            c['the shutter\'s steps: time and picture ok' if ok else 'the shutter at step %d: %s, time %.3f FAIL!' % (step, fl[:1], q)] += 1
        for line in range(0, NLINES, 13):                      # not-address: a stride over the frame's lines
            R = list(s[1])
            R[25] = R[25] // FRAME_T * FRAME_T + (line + TOP) % NLINES * T_LINE
            fl, _st, info = _case(patch, (SHOW, R) + s[2:], 0)
            q = info.get('time', 0) / max(1, info.get('orig', 1))
            ok = not fl and LINES <= info['line'] <= 311 and info['ahead'] >= 1 and WINDOW_TOL[0] <= q <= WINDOW_TOL[1]
            c['a show from any video line ok' if ok else 'a show begun on line %d: %s changed over on %s, time %.3f FAIL!' % (line, fl[:1], info.get('line'), q)] += 1
    return c


def _broken(patch, sym, new, skip=0, **attr):
    q = copy.copy(patch)
    a = patch.syms[sym] + skip
    q.poke = {**patch.poke, a: new}
    page = bytearray(patch.page)
    page[a - SLOT1:a - SLOT1 + len(new)] = new
    q.page = page
    for k, v in attr.items():
        setattr(q, k, v)
    return q


def _redrawn(patch, mem, **attr):
    """The build made again from the game's graphics with other settings (a control)."""
    q = copy.copy(patch)
    for k, v in attr.items():
        setattr(q, k, v)
    q.pictures(mem)
    return q


def negative_patches(patch, mem):
    return [('sprites one pixel right', _broken(patch, 'fig.neg_x', b'\x21', 1)),
            ('outline missing', _redrawn(patch, mem, outline=False, judge_outline=True)),
            ('holes inside a figure', _redrawn(patch, mem, inner=0)),
            ('the outline does not follow the room\'s colour', _broken(patch, 'room', b'\xC9')),
            ('one pose of the creature in another colour', _broken(patch, 'v_pal', b'\x30', CREATURE[2])),
            ('the player in the creature\'s colour', _broken(patch, 'figd.neg', b'\xF6\x10\x00', -4)),
            ('figures mirrored the wrong way', _broken(patch, 'figd.neg', b'\x00', -1)),
            ('the pillar in front ignored', _broken(patch, 'fig.negc', b'\x00\x00')),
            ('the erase leaves the figures', _broken(patch, 'do_pr.neg', bytes(6))),
            ('the figures stand still while the shutter moves', _broken(patch, 'do_sh.negd', bytes(3))),
            ('the beam is not waited for', _broken(patch, 'beam.neg', b'\xC9')),
            ('the saved time is not given back', _broken(patch, 'do_en.neg', b'\x01\x01\x00', -3)),
            ('too much time given back', _broken(patch, 'v_time', b'\xE6\x00', 46)),          # not-address: a whole picture's time as 230 lines
            ('the menu leaves the sprites', _broken(patch, 'do_mn.neg', bytes(3)))]


def auto(a, z80, name, out, say):
    from . import nextboot
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : marsport (the figures as sprites in fixed colours over the unchanged screen, RAM stubs, hook page at slot 1)')
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)          # it brings Sinclair's ROM too (z80tonex.plain_patch)
    _pc, t0, tn = nextboot.tail_of(plain)
    bad = nextboot.check(plain, str(z80), tail=(t0, t0 + tn))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, builds = not bad, []
    for patch, file in ((Patch(), name + '_sprites.nex'), (Patch(outline=False), name + '_nooutline.nex')):
        path = os.path.join(str(out), file)
        zt.convert(str(z80), path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        _pc, t0, tn = nextboot.tail_of(path)
        bad = nextboot.check(path, str(z80), patch, tail=(t0, t0 + tn))
        ok = ok and not bad
        builds.append(patch)
        say('%s: %s  %s  boot %s' % ('Sprites   ' if patch.outline else 'Toggle    ', file, md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch, offp = builds
    say('Pictures  : %d figures, %d tiles in %d pages (without the outline %d tiles)' % (
        len(FIGURES), sum(len(t) for t in patch.tiles.values()), len(patch.pages), sum(len(t) for t in offp.tiles.values())))
    say('Tail      : %d bytes at 0x%04X (below the stack); stubs %d bytes at 0x%04X (scratch.area)' % (tn, t0, len(patch.stubs), STUB))
    say('Colours   : %s' % COLOUR_NOTE)
    import json
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', plain=os.path.basename(plain), colours={},
                       toggles={OUTLINE_TOGGLE: dict(logic=False, what=OUTLINE_WHAT, default=name + '_nooutline.nex',
                                                     loading=None, colours={})}, other=[]), f, indent=1)
    snap = zt.load_snapshot(str(z80))
    mem = bytes(RAM) + bytes(snap.banks[5] + snap.banks[2] + snap.banks[0])
    neg_out = {}
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3, progress=lambda f, c: print('  ... %d frames' % f, flush=True))
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['pictures checked'] or not c['figure pixels compared']:
            fails['no figure shown: nothing verified'] = 1
        visiblecheck.report(runchecks.RUN, 'the screen colour cells under every sprite at every show: the build leaves every attribute the original\'s',
                            c['visible: cells checked'], 0, 0,
                            'the figures have no colour of their own in the original: no drawer writes an attribute')
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        span = min(quick or CONTROL_SPAN, CONTROL_SPAN)
        oc = verify(offp, r, stop=span)[0]     # the toggle's own state: outline off
        fails.update({'outline off: ' + k: v for k, v in oc.items() if k.endswith('!')})
        say('Toggle    : outline off verified over %d frames, %d pictures, %d figure pixels' % (oc['frames'], oc['pictures checked'], oc['figure pixels compared']))
        if quick and quick < CONTROL_SPAN:
            span = CONTROL_SPAN
            if any(k.endswith('!') for k in verify(patch, r, stop=span)[0]):
                fails['unbroken build fails over the controls\' %d frames' % span] = 1
        base = set(k for k in c if k.endswith('!'))
        for nm, q in negative_patches(patch, mem):
            nc = verify(q, r, stop=span)[0]
            hit = [k for k in nc if k.endswith('!') and k not in base] or [k for k in unit_tests(q, states) if k.endswith('!')]
            neg_out[nm] = bool(hit) or neg_out.get(nm, False)
            say('Control   : %s: %s' % (nm, 'caught, ' + hit[0][:100] if hit else 'NOT CAUGHT'))
        say('Units     : %d cases%s' % (sum(v for k, v in u.items() if not k.startswith('  ')),
                                         '' if not any(k.endswith('!') for k in u) else ' (failures %s)' % [k for k in u if k.endswith('!')][:3]))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d shows, %d object draws, %d player draws, %d pictures checked, '
            '%d figure pixels, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['show'], c['object draw'], c['player draw'], c['pictures checked'],
                c['figure pixels compared'], c['most sprites on show'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames',):
                say('            %s: %s' % (k, round(c[k])))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    if neg_out:
        runchecks.negatives(runchecks.RUN, neg_out)
        missed = sorted(nm for nm, v in neg_out.items() if v is not True)
        say('Negatives : %d of %d caught%s' % (len(neg_out) - len(missed), len(neg_out),
                                               '; not caught: %s' % ', '.join(missed) if missed else ''))
        ok = ok and not missed
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

"""Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - engine 'dan_dare': the three figures the compositor draws
(Dan and the two enemy slots: Treens, the flying mines, the Mekon) and the wall guns' shots become hardware sprites;
the ULA keeps the scenery, panel, text and the figures' bullets. Facts and decisions: games/dan_dare.md; hooks:
asm/dan_dare_hooks.asm (the design is in its header).

The pixel stores of the compositor's two passes, of the shots and of the forced ink become LD A,(HL) (same length,
time and memory cycle; A dead after each), so nothing of a figure reaches the screen. The compositor's two entries
and the shot routine's call are wrapped: after the original returns, its record gives the sprites - the shape's
pixels where the draw pass ORed them, masked columns left out, colours from a table built here from the colour map.
"""
import collections
import json
import os

from . import enginekit

RECORD = 'dan_dare'
ROM_ORG = 0x386E
ALT_PAGE = 24                   # the alt ROM image's page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 4 (0x8000) inside the hooks
CTP = 26                        # colour table pages 26-30 (banks 13-15), at slot 0 inside the figure hook
CT_PAGES = 5
TAIL_ADDR = 0x5B00              # the converter's default: the printer buffer, untouched in the recording
SPRTAB, GFX0 = 0xCF00, 0xD100
DRAWF, SHOTS = 0x6296, 0x6299
SLOTS = (0xC011, 0xC03B, 0xC065)          # Dan, enemy 1, enemy 2
E_ERASE, E_DRAW, BODY = 0xAF37, 0xAF3A, 0xAF3F
SHOT_CALL, SHOT_RET, SHOT_RTN = 0x9CEB, 0x9CEE, 0xAE33
FORCE = 0xA8D8                            # the ink forcing routine (43160)
STORES = (45133, 45143, 45153, 45163, 45173,     # the erase pass's LD (HL),A (0xB03E)
          45220, 45229, 45238, 45247, 45256,     # the draw pass's (0xB096)
          44630, 44679, 43257)                   # the shots' erase and draw, the forced ink
SPR_SHOT, PAT_SHOT = 36, 40
COLOURS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', 'dan_dare_colours.json')

SITES = {   # addr: (original, new opcode or None, hook symbol, kind, continuation)
    E_ERASE: ('af1802', 0xC3, 'e_c0', 'figure', None),
    E_DRAW: ('3eff32', 0xC3, 'e_c1', 'figure', None),
    SHOT_CALL: ('cd33ae', 0xCD, 'e_sh', 'shots', SHOT_RET),
    0xB556: ('112100', 0xC3, 'e_clr', 'play-area clear', 0xB559),
    0xB54C: ('3e4711', 0xC3, 'e_pnl', 'panel', 0xB551),
    0x9D37: ('af3201', 0xC3, 'e_fad', 'fade', 0x9D3B),
    0xB105: ('dc0cb1', 0xDC, 'e_mir', 'mirror', 0xB108),
}
# interior addresses the original's own flow reaches inside a site (expected counts: the site's) and the rest (never)
SEQUELS = {0xAF38: (E_ERASE,), 0xAF3C: (E_ERASE, E_DRAW), 0xB54E: (0xB54C,), 0x9D38: (0x9D37,)}
INTERIORS = tuple(a + k for a, s in SITES.items() for k in (1, 2))
CMP = [i for i in list(range(0, 24)) + [26, 27]]              # all but T, MEMPTR; R (15) included (patch.preserve-r)


def load_profile():
    return enginekit.load_profile(RECORD)


def is_dan_dare(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


# ---------------------------------------------------------------------------------------------
# colours: the palette, the default colour of each type, the colour map (graphics byte -> 8 nibbles)
# ---------------------------------------------------------------------------------------------

def load_colours(path=None):
    """{'palette': [16 x RRRGGGBB], 'types': {type: index}, 'map': {graphics address: [8 indexes, bit 7 first]}}."""
    d = json.load(open(path or COLOURS))
    return {'palette': [int(v, 16) for v in d['palette']],
            'types': {int(k): v for k, v in d['types'].items()},
            'map': {int(k, 16): [int(c, 16) for c in v] for k, v in d.get('map', {}).items()}}


def type_info(mem, t):
    e = SPRTAB + 4 * t
    return mem[e] | ((mem[e + 1] + 209) & 255) << 8, mem[e + 2], mem[e + 3]


def colour_of(cols, t, g, bit):
    """Palette index of bit `bit` (7 = left) of graphics byte g of type t."""
    m = cols['map'].get(g)
    if m and m[7 - bit]:
        return m[7 - bit]
    return cols['types'].get(t, 1)


def pixel_colour(mem, cols, t, r, x, mirrored):
    """Colour index of pixel x (0 = left) of line r of type t as drawn (0 = not set). mem holds the graphics as the
    tape has them; mirrored: the game has flipped them (the colour map is keyed by the tape's bytes)."""
    g0, w, h = type_info(mem, t)
    if mirrored:
        x = 8 * w - 1 - x
    g, bit = g0 + r * w + x // 8, 7 - x % 8
    return colour_of(cols, t, g, bit) if mem[g] >> bit & 1 else 0


def colour_table(mem, cols):
    """-> (pages bytes (CT_PAGES x 8K), directory 192 bytes, mirrored directory 192 bytes): per type, 4 pattern bytes
    per graphics byte, as the tape has the graphics and mirrored; no block across a page."""
    pages = bytearray(CT_PAGES * 8192)
    dirs = [bytearray(192), bytearray(192)]
    pg, off = 0, 0
    for t in range(64):
        g0, w, h = type_info(mem, t)
        if not w or not h:
            continue
        n = 4 * w * h
        for mir in (0, 1):
            if off + n > 8192:
                pg, off = pg + 1, 0
            if pg >= CT_PAGES:
                raise ValueError('colour table: more than %d pages' % CT_PAGES)
            dirs[mir][3 * t:3 * t + 3] = bytes([pg, off & 255, off >> 8])
            k = pg * 8192 + off
            for r in range(h):
                for x in range(0, 8 * w, 2):
                    pages[k] = pixel_colour(mem, cols, t, r, x, mir) << 4 | pixel_colour(mem, cols, t, r, x + 1, mir)
                    k += 1
            off += n
    return bytes(pages), bytes(dirs[0]), bytes(dirs[1])


SHOT_TYPE = 64                  # the colour table's key for the shots' default colour


def shot_patterns(mem, cols):
    """The four shot shapes (direction & 3) as 4-bit 16 x 16 patterns, 8 x 8 at the top left."""
    out = bytearray()
    for d in range(4):
        g = mem[49717 + 2 * d] | mem[49718 + 2 * d] << 8
        pat = bytearray(128)
        for r in range(8):
            b = mem[g + r]
            for q in range(4):
                hi, lo = 7 - 2 * q, 6 - 2 * q
                pat[r * 8 + q] = (colour_of(cols, SHOT_TYPE, g + r, hi) if b >> hi & 1 else 0) << 4 | \
                    (colour_of(cols, SHOT_TYPE, g + r, lo) if b >> lo & 1 else 0)
        out += pat
    return bytes(out)


# ---------------------------------------------------------------------------------------------
# the patch
# ---------------------------------------------------------------------------------------------

class DanDarePatch:
    name = 'Dan Dare figures and shots -> hardware sprites (altrom + state page at slot 4, colour table at slot 0)'

    def __init__(self, prof=None, cols=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.cols = cols or load_colours()
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (old, op, sym, kind, cont) in SITES.items():
            self.sites.append((a, bytes.fromhex(old), bytes([op]) + self.syms[sym].to_bytes(2, 'little')))
        for a in STORES:
            self.sites.append((a, b'\x77', b'\x7e'))
        self.hook_page_data = self.page_code
        self.ct = b''
        self.extra_banks = {}

    def tables(self, mem):
        """The state page and colour table from the game's graphics (mem: 64K view) and the colours."""
        ct, dirb, dir2 = colour_table(mem, self.cols)
        p = bytearray(self.page_code)
        s = self.syms
        p[s['DIR'] - 0x8000:s['DIR'] - 0x8000 + 192] = dirb
        p[s['DIR2'] - 0x8000:s['DIR2'] - 0x8000 + 192] = dir2
        p[s['SHOTPAT'] - 0x8000:s['SHOTPAT'] - 0x8000 + 512] = shot_patterns(mem, self.cols)
        p[s['PALETTE'] - 0x8000:s['PALETTE'] - 0x8000 + 16] = bytes(self.cols['palette'])
        return bytes(p), ct

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dan Dare patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        mem = bytes(0x4000) + bytes(ram)
        self.hook_page_data, self.ct = self.tables(mem)
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        ct = self.ct + bytes(6 * 8192 - len(self.ct))
        self.extra_banks = {12: self.page + bytes(8192), 13: ct[:16384], 14: ct[16384:32768], 15: ct[32768:]}


# ---------------------------------------------------------------------------------------------
# machines
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below 0x4000 (the ROM) are dropped."""

    def __init__(self, get, blank=False):
        self.get, self.ov, self.blank, self.romw = get, {}, blank, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if self.blank and 0x4000 <= a < 0x5800:
            return 0
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000 (a colour table page at slot 0 when NR 0x50 names one), site bytes
    patched, the state page at 0x8000 when NR 0x54 = STATE."""

    def __init__(self, get, alt, psite, nm, state, ct):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.nm, self.state, self.ct = alt, psite, nm, state, ct
        self.statew = 0

    def __getitem__(self, a):
        if a < 0x2000:
            p = self.nm.nr.get(0x50, 0xFF)
            if CTP <= p < CTP + CT_PAGES:
                return self.ct[(p - CTP) * 8192 + a]
            return self.alt[a]
        if a < 0x4000:
            return self.alt[a]
        if 0x8000 <= a < 0xA000 and self.nm.nr.get(0x54) == STATE:
            return self.state[a - 0x8000]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.romw += 1
        elif 0x8000 <= a < 0xA000 and self.nm.nr.get(0x54) == STATE:
            self.state[a - 0x8000] = v
            self.statew += 1
        else:
            self.ov[a] = v


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page
    return alt


def _nm(speed=0):
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x54] = 4
    nm.nr[0x50] = 0xFF
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[T]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run_to(sim, pc, sp, limit=600000):
    """Run until PC == pc with SP == sp (the caller's return)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (R[24] == pc and R[12] == sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---------------------------------------------------------------------------------------------
# truth and the sprite layer
# ---------------------------------------------------------------------------------------------

def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def pixels(ov):
    """{(x, y)} of the set bits the run left in the (blank) screen."""
    out = set()
    for a, v in ov.items():
        if 0x4000 <= a < 0x5800 and v:
            x, y = screen_xy(a)
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
    return out


def sprite_pixels(nm, slots):
    """{(x, y): colour index} of the visible 4-bit sprites among slots."""
    out = {}
    for s in slots:
        a0, a1, a2, a3, a4 = nm.attrs[s]
        if not a3 & 0x80:
            continue
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = nm.pattern[(base + j * 8 + k) & 0x3FFF]
                for h, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        out[(x + 2 * k + h, y + j)] = v
    return out


def expected_colours(cols, tape, get, ix, truth, mirrored):
    """{(x, y): index} the colour map gives the figure's pixels (tape: the graphics as the tape has them)."""
    t, y, xb = get(ix + 3), get(ix + 1), get(ix + 2)
    g0, w, h = type_info(tape, t)
    top = (y + 1 - h) & 255
    return {(px, py): pixel_colour(tape, cols, t, py - top, px - 8 * xb, mirrored) for (px, py) in truth}


class _Get:
    def __init__(self, get):
        self.get = get

    def __getitem__(self, a):
        return self.get(a)


def type_info_get(get, t):
    return type_info(_Get(get), t)


# ---------------------------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------------------------

def _compare(fl, so, sp, o, p, get, skip=(), screen_ok=False, attr_ok=False, cmp=CMP):
    for i in cmp:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    top = sp.registers[12]
    for a in sorted(set(o.ov) | set(p.ov)):
        if a in skip or _dead(a, top):
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if 0x4000 <= a < 0x5800:
            if a in p.ov and p.ov[a] != get(a):
                fl.append('patched wrote the screen at %04X' % a)
                return
            continue
        if 0x5800 <= a < 0x5B00 and attr_ok:
            if a in p.ov and p.ov[a] != get(a):
                fl.append('patched wrote an attribute at %04X' % a)
                return
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            return


def figure_event(patch, pc, R, get, nm, state, alt, psite, ct):
    """At 0xAF37 / 0xAF3A: original, original on a blank screen, patched, each to the caller's return.
    -> (failures, truth pixels, slot index or None)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run_to(so, ret, (sp0 + 2) & 0xFFFF):
        return ['original did not return'], set(), None
    ob = _Ov(get, blank=True)
    sb = machine(Sim, ob, list(R), 'b')
    sb.set_tracer(_NoPorts())
    _run_to(sb, ret, (sp0 + 2) & 0xFFFF)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        if not _run_to(sp, ret, (sp0 + 2) & 0xFFFF):
            return ['hook did not return'], set(), None
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], set(), None
    _compare(fl, so, sp, o, p, get)
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(0x54) != 4 or nm.nr.get(0x50) != 0xFF:
        fl.append('slots left mapped: 0x50 %s 0x54 %s' % (nm.nr.get(0x50), nm.nr.get(0x54)))
    ix = R[8] << 8 | R[9]
    k = SLOTS.index(ix) if ix in SLOTS else None
    return fl, pixels(ob.ov), k


def call_event(patch, pc, R, get, nm, state, alt, psite, ct, stop, blank=False, cmp=CMP):
    """A wrapped call or a hide site: original and patched to `stop` (SP as at the site, a CALL's return popped).
    -> (failures, truth pixels of the original on a blank screen)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run_to(so, stop, sp0):
        return ['original did not reach %04X' % stop], set()
    truth = set()
    if blank:
        ob = _Ov(get, blank=True)
        sb = machine(Sim, ob, list(R), 'b')
        sb.set_tracer(_NoPorts())
        _run_to(sb, stop, sp0)
        truth = pixels(ob.ov)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        if not _run_to(sp, stop, sp0):
            return ['hook did not reach %04X' % stop], truth
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], truth
    _compare(fl, so, sp, o, p, get, cmp=cmp)
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if nm.nr.get(0x54) != 4 or nm.nr.get(0x50) != 0xFF:
        fl.append('slots left mapped')
    return fl, truth


def force_event(patch, R, get, nm, state, alt, psite, ct):
    """At 0xA8D8 (the ink forcing): original and patched to its return; the patched writes no attribute, the rest
    equal. -> (failures, cells the original forced)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run_to(so, ret, (sp0 + 2) & 0xFFFF, 20000)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    sp.set_tracer(_NoPorts())
    if not _run_to(sp, ret, (sp0 + 2) & 0xFFFF, 20000):
        return ['forcing did not return'], {}
    _compare(fl, so, sp, o, p, get, attr_ok=True)
    forced = {a: v for a, v in o.ov.items() if 0x5800 <= a < 0x5B00 and v != get(a)}
    return fl, forced


def run_setup(patch, nm, state):
    """The stub's setup call (0xD000, the state page at 0xE000) on the Next model: palette, every sprite hidden, the
    shot patterns uploaded. -> failures"""
    from .simpool import machine
    m = bytearray(65536)
    m[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    m[0xE000:0xE000 + len(state)] = state[:8192]
    m[0xBFFE:0xC000] = b'\x00\xC0'
    regs = [0] * 30
    regs[12], regs[24] = 0xBFFE, 0xD000
    sim = machine(_rw(), m, regs, 's')
    _bind(nm, sim)
    if not _run_to(sim, 0xC000, 0xC000, 100000):
        return ['setup did not return']
    if nm.visible():
        return ['setup left %d sprites shown' % len(nm.visible())]
    return []


SHOT_CMP = [i for i in CMP if i != 0]    # A at 0x9CEE: the shots' last LD (HL),A left the screen byte in A (the patch:
                                         # the old byte); dead: 0x9CEE CALL 0xB93F loads A first


def slot_sprites(k):
    return range(12 * k, 12 * k + 12)


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, nm=None):
    """Replay the RZX (C simulator); an event at every site: the figure (registers incl. R, memory, no screen write,
    the slot's sprite pixels against the original's draw on a blank screen, colours against the map, every other
    slot as it last was), the shots (the same, three shots), the ink forcing (no attribute written, the rest equal),
    the clears and the fade (every sprite hidden). The fade length with the patched attributes is checked against
    the original's. -> (Counter, examples[, states])"""
    from . import rzx
    from .simrun import addr_view
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm = nm or _nm()
    states = []
    cur = {'frame': 0, 'truth': [set(), set(), set()], 'shots': set(), 'diff': {}}
    seen = collections.Counter()
    prep = {}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((cur['frame'],) + tuple(info))

    def on_frame_end(sim):
        cur['frame'] += 1
        if progress and cur['frame'] % 5000 == 0:
            progress(cur['frame'], c)

    def tables(get):
        if 'state' not in prep:
            mem = [get(a) for a in range(65536)]
            pg, ct = patch.tables(mem)
            prep['state'], prep['ct'], prep['tape'] = bytearray(pg), ct, mem
            for f in run_setup(patch, nm, prep['state']):
                fail('setup: %s' % f)
        return prep['state'], prep['ct']

    def layer_check(where):
        for k in range(3):
            got = set(sprite_pixels(nm, slot_sprites(k)))
            if got != cur['truth'][k]:
                fail('%s: slot %d sprites != its last drawing' % (where, k), (len(got), len(cur['truth'][k])))
        got = set(sprite_pixels(nm, range(SPR_SHOT, SPR_SHOT + 3)))
        if got != cur['shots']:
            fail('%s: shot sprites != the shots drawn' % where, (sorted(got)[:3], sorted(cur['shots'])[:3]))

    def on_pc(pc, sim):
        R = list(sim.registers)
        mem = sim.memory
        get = mem.__getitem__
        seen[pc] += 1
        if pc in SEQUELS or pc in INTERIORS:
            return
        state, ct = tables(get)
        if pc in (E_ERASE, E_DRAW):
            c['figure'] += 1
            if collect and len(states) < collect and c['figure'] % 397 == 5:
                states.append(('figure', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, truth, k = figure_event(patch, pc, R, get, nm, state, alt, psite, ct)
            for f in fl:
                fail('figure: %s' % f)
            if k is None:
                fail('figure: a record outside the three slots')
                return
            ix = SLOTS[k]
            c['figure slot %d' % k] += 1
            got = sprite_pixels(nm, slot_sprites(k))
            if set(got) != truth:
                fail('figure: sprites != the draw', (k, get(ix + 3), len(got), len(truth),
                                                     sorted(set(got) ^ truth)[:3]))
            else:
                c['sprite pixels compared'] += len(got)
                mir = state[patch.syms['MIRB'] - 0x8000 + get(ix + 3)] & 1
                want = expected_colours(patch.cols, prep['tape'], get, ix, truth, mir) if truth else {}
                if any(got[xy] != want[xy] for xy in truth):
                    fail('figure: colours != the map', (k, get(ix + 3)))
            c['drawn' if truth else 'not drawn or hidden'] += 1
            cur['truth'][k] = truth
            layer_check('figure')
            c['max sprites shown'] = max(c['max sprites shown'], len(nm.visible()))
        elif pc == SHOT_CALL:
            c['shots'] += 1
            fl, truth = call_event(patch, pc, R, get, nm, state, alt, psite, ct, SHOT_RET, blank=True, cmp=SHOT_CMP)
            for f in fl:
                fail('shots: %s' % f)
            cur['shots'] = truth
            c['shot pixels compared'] += len(truth)
            layer_check('shots')
        elif pc == FORCE:
            c['forcing'] += 1
            fl, forced = force_event(patch, R, get, nm, state, alt, psite, ct)
            for f in fl:
                fail('forcing: %s' % f)
            for a, v in forced.items():
                c['forced cells left with the scenery\'s colour'] += 1
                cur['diff'].setdefault(a, get(a))
        elif pc == 0xB105:
            if R[1] & 1:                                  # CALL C taken: a type's graphics mirrored
                c['mirror'] += 1
                fl, _ = call_event(patch, pc, R, get, nm, state, alt, psite, ct, 0xB108)
                for f in fl:
                    fail('mirror: %s' % f)
        elif pc in SITES:
            kind = SITES[pc][3]
            c[kind] += 1
            if collect and c[kind] <= 2:
                states.append(('hide', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, _ = call_event(patch, pc, R, get, nm, state, alt, psite, ct, SITES[pc][4])
            for f in fl:
                fail('%s: %s' % (kind, f))
            if nm.visible():
                fail('%s: %d sprites left shown' % (kind, len(nm.visible())))
            cur['truth'] = [set(), set(), set()]
            cur['shots'] = set()
            if kind == 'fade':
                def mx(g):
                    return max(max(g(0x5800 + 32 * r + q) & 7, g(0x5800 + 32 * r + q) >> 3 & 7)
                               for r in range(1, 19) for q in range(1, 31))
                d = cur['diff']
                if mx(get) != mx(lambda a: d.get(a, get(a))):
                    fail('fade length differs with the scenery\'s own colours')
                else:
                    c['fades of the same length'] += 1
            if kind == 'play-area clear':
                cur['diff'] = {}

    pcs = set(SITES) | {FORCE} | set(INTERIORS) | set(SEQUELS)
    frames, desync = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = cur['frame']
    if desync:
        fail('replay desynchronised', (desync[:120],))
    for a in INTERIORS:
        if a in SEQUELS:
            want = sum(seen[s] for s in SEQUELS[a])
            if seen[a] != want:
                fail('interior %04X reached %d times, its sites %d' % (a, seen[a], want))
        elif seen[a]:
            fail('jump into a patched instruction (%04X) x%d' % (a, seen[a]))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# unit tests: figures the recording never drew (the Mekon 45-47, Dan 11-12, Treen 37), edges, masks, mirrored
# graphics, four speeds; the shots' four shapes; the hide hooks with every sprite shown
# ---------------------------------------------------------------------------------------------

def _mirror(m, t):
    """The game's mirror (0xB10C) of type t's graphics in m: each byte bit-reversed, the columns of a line swapped."""
    g0, w, h = type_info(m, t)
    for r in range(h):
        row = [int('{:08b}'.format(m[g0 + r * w + c])[::-1], 2) for c in range(w)]
        m[g0 + r * w:g0 + r * w + w] = bytes(row[::-1])


def _figure_case(patch, st, typ, y, xb, masks, speed, mir, alt, psite, ct):
    kind, pc, R, mem, stt, attrs = st
    m = bytearray(mem)
    ix = R[8] << 8 | R[9]
    state = bytearray(stt)
    mb = patch.syms['MIRB'] - 0x8000
    if (state[mb + typ] & 1) != mir:                # the graphics as the case wants them, the hook's bit with them
        _mirror(m, typ)
    state[mb + typ] = mir
    tape = bytearray(m)                             # the tape's orientation, for the colour map's keys
    if mir:
        _mirror(tape, typ)
    m[ix + 1], m[ix + 2], m[ix + 3] = y, xb, typ
    g0, w, h = type_info(m, typ)
    top = (y + 1 - h) & 255
    for r in range(6):                              # the cell map's scenery-in-front bit over the figure's cells
        for c in range(w):
            a = 0x5C00 + ((top >> 3) + r) * 32 + xb + c
            if a < 0x5F00:
                m[a] = m[a] & 0x7F | (0x80 if masks >> (5 - r) & 1 and c == 1 else 0)
    R2 = list(R)
    R2[24] = E_DRAW
    nm = _nm(speed)
    for k in range(128):
        nm.attrs[k] = list(attrs[k])
    fl, truth, k = figure_event(patch, E_DRAW, R2, m.__getitem__, nm, state, alt, psite, ct)
    got = sprite_pixels(nm, slot_sprites(k))
    if set(got) != truth:
        fl.append('sprite != draw (%d / %d pixels)' % (len(got), len(truth)))
    elif truth:
        want = expected_colours(patch.cols, tape, m.__getitem__, ix, truth, mir)
        if any(got[xy] != want[xy] for xy in truth):
            fl.append('colours != map')
    return fl, truth


def unit_tests(patch, states):
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    figs = [s for s in states if s[0] == 'figure'][:3]
    hides = [s for s in states if s[0] == 'hide']
    ct = None
    for n, st in enumerate(figs):
        if ct is None:
            _, ct = patch.tables(list(st[3]))
        cases = []
        for typ in (11, 12, 37, 45, 46, 47, 33, 34, 49, 0, 20):     # never drawn in the recording first
            cases.append((typ, 120, 10, 0))
        for xb in (0, 1, 27, 28, 29):                                # the right edge: 29 for 3 wide, 28 for 4
            cases.append((35 if xb == 28 else 3, 100, xb, 0))
        for y in (31, 39, 47, 63, 100, 151):
            cases.append((45 if y > 40 else 3, y, 12, 0))
        for masks in (0x3F, 0x21, 0x0C):                             # scenery in front of column 1, some rows
            cases.append((2, 90, 14, masks))
        for k, (typ, y, xb, masks) in enumerate(cases):
            for mir in (0, 1):
                fl, truth = _figure_case(patch, st, typ, y, xb, masks, (k + n) % 4, mir, alt, psite, ct)
                key = 'figure case'
                c[key + (' FAIL!' if fl else ' ok')] += 1
                if not fl and not truth and typ not in (19,):
                    c['figure case with no pixels'] += 1
                if fl and c['  example'] < 6:
                    c['  example'] += 1
                    c['  type %d y %d x %d masks %02X mirrored %d: %s' % (typ, y, xb, masks, mir, fl[:2])] += 1
    # the hide hooks from captured states (and from figure states at each site) with every sprite shown
    cases = [(s[1], s[2], s[3], s[4]) for s in hides]
    for st in figs[:2]:
        for pc in (0xB556, 0xB54C, 0x9D37):
            R = list(st[2])
            R[24] = pc
            cases.append((pc, R, st[3], st[4]))
    for pc, R, mem, stt in cases:
        if ct is None:
            _, ct = patch.tables(list(mem))
        for speed in range(4):
            nm = _nm(speed)
            for k in range(128):
                nm.attrs[k] = [40, 40, 0, 0xC0 | (k >> 1), 0x80]
            fl, _ = call_event(patch, pc, R, mem.__getitem__, nm, bytearray(stt), alt, psite, ct, SITES[pc][4])
            if nm.visible():
                fl.append('%d sprites left shown' % len(nm.visible()))
            c['%s hook' % SITES[pc][3] + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 6:
                c['  example'] += 1
                c['  hide %04X: %s' % (pc, fl[:2])] += 1
    if not figs:
        c['no figure state captured FAIL!'] += 1
    return c


def _broken(patch, sym, new, page=False):
    import copy
    q = copy.copy(patch)
    if page:
        a = patch.syms[sym] - 0x8000
        b = bytearray(patch.page_code)
        b[a:a + len(new)] = new
        q.page_code = bytes(b)
    else:
        a = patch.syms[sym] - 0x2000
        b = bytearray(patch.page)
        b[a:a + len(new)] = new
        q.page = bytes(b)
    return q


def negative_patches(patch):
    import copy
    stores = copy.copy(patch)
    stores.sites = [s for s in patch.sites if s[0] not in STORES]
    wrong_r = _broken(patch, 'back11', bytes([0x47, 0xD6, 10]))   # SUB 11 -> SUB 10: R one off
    return [('figure makes no sprite', _broken(patch, 'neg_fig', b'\0\0\0')),
            ('new set never shown', _broken(patch, 'neg_show', b'\0\0\0', page=True)),
            ('shots make no sprite', _broken(patch, 'neg_sh', b'\0\0\0')),
            ('play-area clear leaves the sprites', _broken(patch, 'neg_clr', b'\0\0\0')),
            ('panel leaves the sprites', _broken(patch, 'neg_pnl', b'\0\0\0')),
            ('fade leaves the sprites', _broken(patch, 'neg_fad', b'\0\0\0')),
            ('mirror not tracked', _broken(patch, 'neg_mir', b'\0')),
            ('R one off on the way out', wrong_r),
            ('pixel stores left writing', stores)]


# ---------------------------------------------------------------------------------------------
# build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = DanDarePatch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    from skoolkit.snapshot import Snapshot
    screen = bytes(Snapshot.get(z80).ram(-1)[:6912])
    if hashlib.md5(screen).hexdigest() == LOADING_MD5:
        dst = spr[:-4] + '_loading.nex'
        open(dst, 'wb').write(loading_nex(open(spr, 'rb').read(), screen))
        say('Loading   : %s  %s  (the tape\'s loading screen, as the snapshot holds it)' % (os.path.basename(dst), md5(dst)))
    else:
        say('Loading   : the snapshot\'s screen is not the loading screen (MD5 %s): no loading variant' % hashlib.md5(screen).hexdigest())
    return not bad and not bad2, patch


LOADING_MD5 = '79a31bf1197750abc0246bc9a7ac5471'   # the tape's SCREEN$, in the TOSEC .z80's screen memory (games/dan_dare.md)


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading screen in the NEX file (header byte 10 = 2)."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('Expected a .nex without a screen and a 6,912-byte loading screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dan_dare (the compositor\'s figures and the wall guns\' shots as sprites, the passes read only)')
    ok, patch = build(z80, out, name, say)
    rzxs = list(a.rzx or [])
    if not rzxs:
        say('Verify    : no recording: built only')
    for r in rzxs:
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=12)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure'] or not c['sprite pixels compared']:
            fails['no figure reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nname, q in negs:
            cq = verify(q, r, stop=min(quick or 3000, 3000))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d figure calls (%d drawn), %d shot calls, %d mirrors, %d forcings (%d cells keep '
            'the scenery\'s colour), clears %d / panels %d / fades %d, %d sprite pixels, %d shot pixels, max %d sprites -> %s' % (
                os.path.basename(r), c['frames'], c['figure'], c['drawn'], c['shots'], c['mirror'], c['forcing'],
                c['forced cells left with the scenery\'s colour'], c['play-area clear'], c['panel'], c['fade'],
                c['sprite pixels compared'], c['shot pixels compared'], c['max sprites shown'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

"""Fairlight (The Edge, 1985; 128K release) engine 'fairlight'. Additive module: reachable only through is_fairlight().

The original has no attribute clash: each room is one attribute (0xF0CC fills 0x5800-0x5AFF with (0xFF8E)) and the
figures are monochrome. This engine adds colour without touching the game's picture: the figures (characters and
movable objects) get a body colour on a Layer 2 overlay, the ULA screen underneath stays the original's byte for
byte. asm/fairlight_hooks.asm says how; games/fairlight.md "## Design" says why.

Game facts (probes in C:\\1NEXT\\fairlight_survey\\probes, games/fairlight.md ## Facts):
  composer 0xE3E4 / 0xE3F3 (bank 0): per screen byte screen = (screen AND d8) OR (image / background under d9, da,
  db), tables 0xD800-0xDBFF indexed by C; the row ends at 0xE4DA (POP HL / INC C / INC H);
  room clear 0xE5BA (LD HL,0x5B00: attributes, then pixels, by PUSH);
  callers of the composer: 0xED44 (object pass), 0xECA0, 0xEC3F, 0xEC72 (HUD).
  Snapshot (the RZX's own): 128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000), IM 1, DI.
"""
import copy
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from . import hooklib

PUBLISHER = 'The Edge, 1985'
CMP = tuple(hooklib.CMP_R)              # every register, R included
ROM_ORG = 0x386E                        # the 48K ROM's spare bytes (0x386E-0x3CFF): never read or run (probe romread)
ROM_END = 0x3D00
ALT_PAGE = 24                           # 8K page: the alt ROM image of 0x2000-0x3FFF (bank 12, lower half)
L2_PAGE = 32                            # Layer 2 bank 16 = 8K pages 32-37 (asm L2_BANK)
TRANS = 0xE3
P_SHOW = 0x02
ROOM_ATTR = 0xFF8E

# (site, original bytes, symbol, opcode of the new instruction); bank 0 at 0xC000, or bank 5
SITES = (
    (0xE4DA, 'e10c24', 'h_row', 0xCD),      # POP HL / INC C / INC H: the row's end
    (0xE5BA, '21005b', 'h_clear', 0xC3),    # LD HL,0x5B00: the room clear
    (0xED44, 'c3e4e3', 'h_obj', 0xC3),      # JP 0xE3E4: the object pass
    (0xECA0, 'cde4e3', 'h_hud', 0xCD),      # CALL 0xE3E4: the HUD item box
    (0xEC3F, 'cdf3e3', 'h_hud3', 0xCD),     # CALL 0xE3F3: HUD text
    (0xEC72, 'c3f3e3', 'h_hud3', 0xC3),     # JP 0xE3F3: HUD icons
    (0x7C3B, '2100c0', 'h_title', 0xC3),    # LD HL,0xC000 (bank 5): the title picture's copy to the screen
    # paging (both builds): OUT (FD),A at A = 0x1n is 1FFD on a Next; the hooks write the value to 0x7FFD
    (0x7C18, '3233b7d3fd', 'h_pg1', 0xC3),  # LD (0xB733),A / OUT (FD),A (bank 5)
    (0x7C21, '3233b7d3fd', 'h_pg2', 0xC3),
    (0x7C2F, '3233b7d3fd', 'h_pg3', 0xC3),
    (0x7C46, '3e13d3fd', 'h_pg4', 0xC3),    # LD A,0x13 / OUT (FD),A
    (0x7C4D, '3e10d3fd', 'h_pg5', 0xC3),    # LD A,0x10 / OUT (FD),A
    (0xB709, '3e13d3fd', 'h_pg6', 0xC3),    # the IM 2 handler (bank 2): LD A,0x13 / OUT (FD),A
    (0xB710, '3a33b7d3fd', 'h_pg7', 0xC3),  # the IM 2 handler: LD A,(0xB733) / OUT (FD),A
    # pace (both builds): the update locked to PACE_K frames at 28 MHz; the beeper engine at 3.5 MHz
    (0xFF26, 'cd38e0', 'h_pace', 0xC3),     # CALL 0xE038: once an update (the main loop's draw)
    (0xC049, '211dc0', 'h_snd', 0xC3),      # LD HL,0xC01D: the beeper sound engine's entry
)
TARGET = {0xE4DA: 0xE4DD, 0xE5BA: 0xE5BD, 0x7C3B: 0x7C3E, 0xED44: 0xE3E4, 0xECA0: 0xE3E4, 0xEC3F: 0xE3F3, 0xEC72: 0xE3F3,
          0x7C18: 0x7C1D, 0x7C21: 0x7C26, 0x7C2F: 0x7C34, 0x7C46: 0x7C4A, 0x7C4D: 0x7C51, 0xB709: 0xB70D, 0xB710: 0xB715,
          0xFF26: 0xE038, 0xC049: 0xC04C}
PAGING = (0x7C18, 0x7C21, 0x7C2F, 0x7C46, 0x7C4D, 0xB709, 0xB710)
PACE = (0xFF26, 0xC049)                 # speed sites: h_pace leaves 28 MHz (NR 7 = 3), h_snd 3.5 MHz (0)
SPEED_OUT = {0xFF26: 3, 0xC049: 0}
BOTH = PAGING + PACE                    # the sites of both builds (the plain build has only these)
PACE_PAGE = 38                          # asm PACE_PAGE: the frame tick's 8K page, TICK at its offset 0
PACE_K = 2                              # asm PACE_K: frames an update (the quiet rooms' walking pace)
TICK_ISR = 0xB709                       # h_pg6 counts the interrupts (saturating at 255)
INNER = {0x7C1B: 0x7C18, 0x7C24: 0x7C21, 0x7C32: 0x7C2F, 0x7C48: 0x7C46, 0x7C4F: 0x7C4D, 0xB70B: 0xB709, 0xB713: 0xB710}
ISR = {0xB709, 0xB710, 0xB70B, 0xB713}      # the IM 2 handler's sites: they can land inside any other site's run
MODE = {0xED44: 1, 0xECA0: 0, 0xEC3F: 0, 0xEC72: 0}
COMPOSER = (0xE3E4, 0xE3F3)
WRITES = (0xE4A0, 0xE4D9)               # the composer's two screen writes (LD (HL),A)
BODIES = ((0xFF, 7), (0x1F, 5), (0xFC, 6))   # bright white, cyan, yellow: (Layer 2 colour, its ULA colour)
DECISIONS = {'figures': 'body (owned paper pixels) in a colour by room attribute: bright white, else bright cyan '
                        '(white rooms), else bright yellow; outlines stay the ULA ink',
             'scenery': 'original (ULA, unchanged)', 'hud': 'original (Layer 2 transparent)',
             'pace': 'slowdown removed (user 2026-11-30): every update PACE_K = 2 frames (as in the quiet rooms: '
                     'walking pace), the update at 28 MHz; the beeper engine at 3.5 MHz', 'outline': 'none',
             'per-object colours': 'not yet (a follow-up: a hook at the per-object draw 0xEE8D)'}

_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}


def _profile_path():
    for p in (os.path.join(_HERE, '..', 'docs', 'profiles', 'fairlight.json'), os.path.join(_HERE, 'fairlight.json')):
        if os.path.exists(p):
            return p
    raise FileNotFoundError('fairlight.json profile not found')


def load_profile():
    return json.load(open(_profile_path()))


def _sig():
    if 'sig' not in _CACHE:
        _CACHE['sig'] = {int(a, 16): bytes.fromhex(v) for a, v in load_profile()['signature'].items()}
    return _CACHE['sig']


def _read(banks, port7ffd, a):
    bank = 5 if 0x4000 <= a < 0x8000 else 2 if 0x8000 <= a < 0xC000 else port7ffd & 7
    return banks[bank][a & 0x3FFF]


def is_fairlight(snap):
    """The 128K release: the profile's signature bytes (composer row end, room clear, attribute fill, object pass)
    with bank 0 at 0xC000. snap: zt.Z80Snapshot or skoolkit's Snapshot (engines.find)."""
    banks = getattr(snap, 'banks', None)
    try:
        if banks is not None and hasattr(snap, 'is128'):
            if not snap.is128:
                return False
            return all(bytes(_read(banks, snap.port7ffd, a + i) for i in range(len(v))) == v for a, v in _sig().items())
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v)]) == v for a, v in _sig().items())
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def body(attr):
    """Layer 2 colour of a figure's body in a room of attribute attr: the first of BODIES whose ULA colour is
    neither the room's ink nor its paper (FLASH and BRIGHT ignored)."""
    ink, paper = attr & 7, attr >> 3 & 7
    for colour, ula in BODIES:
        if ula not in (ink, paper):
            return colour
    return BODIES[0][0]


def sites(syms):
    """(site, original bytes, new bytes): the new instruction, then 0x00 over the rest of the replaced bytes (never
    run: the hooks rejoin after them; verify flags a jump into them)."""
    out = []
    for a, old, sym, op in SITES:
        old = bytes.fromhex(old)
        new = bytes([op]) + syms[sym].to_bytes(2, 'little')
        out.append((a, old, new + bytes(len(old) - len(new))))
    return out


def io_ok(pc, ref_io, got_io):
    """The hook's port writes against the original's: none at a colour site; at a paging site the original's one
    OUT (FD),A (port A * 256 + 0xFD, value A) and the hook's one write of the same value to 0x7FFD."""
    if pc not in PAGING:
        return not ref_io and not got_io
    return (len(ref_io) == 1 and ref_io[0][0] == ref_io[0][1] << 8 | 0xFD and
            got_io == [(0x7FFD, ref_io[0][1])])


class FairlightPatch:
    name = 'Fairlight: figures in colour on Layer 2 (alt ROM row mirror)'

    def __init__(self, prof=None, bodies=None, paging_only=False):
        """bodies: {attribute: colour} over body() (tests, a later owner choice). paging_only: the plain build, only
        the paging sites patched (the alt ROM image is the same, nothing else of it runs), no Layer 2 setup."""
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(bytes.fromhex(h['rom']))
        if self.syms['rom_start'] != ROM_ORG or ROM_ORG + len(code) != ROM_END:
            raise ValueError('fairlight_hooks.asm: the alt ROM block must be 0x%04X-0x%04X' % (ROM_ORG, ROM_END))
        tab = self.syms['bodytab'] - ROM_ORG
        for a in range(256):
            code[tab + a] = ((bodies or {}).get(a, body(a))) ^ TRANS
        self.code = bytes(code)
        self.regblock = self.syms['rom_code_end']
        if self.regblock + 20 > self.syms['bodytab']:
            raise ValueError('ROM hooks too long: the register block would overlap bodytab')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, ROM_END)
        hi = bytearray(rom48()[0x2000:0x4000])
        hi[ROM_ORG - 0x2000:ROM_END - 0x2000] = self.code
        self.page = bytes(hi)
        self.extra_banks = {12: self.page + bytes(8192)}
        self.stub_extra = b'' if paging_only else bytes.fromhex(h['setup'])
        self.setup_call = None if paging_only else self.syms['setup']
        if paging_only:
            self.name = 'Fairlight: the original, its paging writes sent to port 0x7FFD (alt ROM hooks)'
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True        # the game's data at 0x5B00: the stub puts it back after NEXLOAD
        self.tail_addr = None
        self.max_tail = None
        self.sites = [x for x in sites(self.syms) if not paging_only or x[0] in BOTH]

    def image(self):
        """The alt ROM image (0x0000-0x3FFF) the hooks run in, the register block aside."""
        from .build import rom48
        return rom48()[:0x2000] + self.page

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Fairlight patch expects the 128K snapshot')
        if snap.port7ffd & 0x17 != 0x10:
            raise ValueError('snapshot must select ROM 1 (48K BASIC) and bank 0 at C000')
        banks = {k: bytearray(snap.banks[k]) for k in (0, 2, 5)}
        for a, old, new in self.sites:
            b = banks[0 if a >= 0xC000 else 2 if a >= 0x8000 else 5]
            cur = bytes(b[a & 0x3FFF:(a & 0x3FFF) + len(old)])
            if cur != old:
                raise ValueError('unexpected code at 0x%04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            b[a & 0x3FFF:(a & 0x3FFF) + len(new)] = new
        for k, b in banks.items():
            snap.banks[k] = bytes(b)


def build(z80, nex, quiet=False, plain=False):
    from . import z80tonex
    return z80tonex.convert(z80, nex, patch=FairlightPatch(paging_only=plain), quiet=quiet, keep_printer_buffer=True)


# ---------------------------------------------------------------------------------------------- the model
# Independent of the hooks: from the composer's own screen writes (the trace), what Layer 2 must hold.

def l2_index(addr):
    """ULA pixel byte address -> offset of its 8 pixels in Layer 2 (256 x 192, one byte a pixel)."""
    y = (addr >> 8 & 7) | (addr >> 2 & 0x38) | (addr >> 5 & 0xC0)
    return y << 8 | (addr & 31) << 3


def model_write(l2, peek, addr, value, keep, idx, pass_on, colour):
    """One composer write: value at addr, keep = the d8 mask in force (D), idx = C, pass_on = the row's da / db pass
    (its JR offset 0). Written pixels: owned paper -> colour, any other -> TRANS; kept pixels unchanged."""
    w = ~keep & 255
    if not w:
        return
    d9 = peek(0xD900 | idx)
    fixed = d9 & peek(0xDA00 | idx) if pass_on else 0
    owned = w & (~d9 & 255 | fixed)
    paper = owned & ~value
    base = l2_index(addr)
    for k in range(8):
        bit = 0x80 >> k
        if w & bit:
            l2[base + k] = colour if paper & bit else TRANS


# ---------------------------------------------------------------------------------------------- the hook runner

class Model(hooklib.NextModel):
    """The Next as the hooks see it: NextRegs (MMU slot 4, NR $7F, speed), the zxnDMA, port 0x123B; any other port
    is recorded (the hooks must not touch one)."""

    def __init__(self, sim):
        super().__init__(sim, 0)
        self.nr.update({0x54: 4, 0x7F: 0})
        self.p123b = P_SHOW
        self.io = []

    def write_port(self, regs, port, v, *x):
        if port == 0x123B:
            self.p123b = v
        elif port in (0x243B, 0x253B) or port & 255 == 0x6B:
            super().write_port(regs, port, v, *x)
        else:
            self.io.append((port, v))


class View:
    """64K as a hook sees it: the alt ROM image below 0x4000 (writes there go to Layer 2 under write-over, or are
    errors); Layer 2 pages in slot 4 when NR $54 maps one; else the game's memory (base, read live), with the
    hook's writes kept apart in w and the patch's site bytes over bank 0's."""

    def __init__(self, image, l2, site_bytes):
        self.image, self.l2, self.site_bytes = image, l2, site_bytes
        self.tick = bytearray(8192)                 # PACE_PAGE (TICK at offset 0)
        self.base, self.w, self.model, self.bad = None, {}, None, []

    def __len__(self):
        return 65536

    def _slot4(self, a):
        p = self.model.nr.get(0x54, 4)
        if p == 4:
            return None
        if L2_PAGE <= p < L2_PAGE + 6:
            return (p - L2_PAGE) * 8192 + (a - 0x8000)
        if p == PACE_PAGE:
            return 49152 + (a - 0x8000)
        self.bad.append(('slot 4 page', p))
        return -1

    def __getitem__(self, a):
        if a < 0x4000:
            return self.image[a]
        if 0x8000 <= a < 0xA000:
            i = self._slot4(a)
            if i is not None:
                if i >= 49152:
                    return self.tick[i - 49152]
                return self.l2[i] if i >= 0 else 0xFF
        v = self.w.get(a)
        if v is not None:
            return v
        v = self.site_bytes.get(a)
        return self.base[a] if v is None else v

    def __setitem__(self, a, v):
        if a < 0x4000:
            p = self.model.p123b
            if p & 1 and not p & 8 and p >> 6 < 3:
                self.l2[(p >> 6) * 16384 + a] = v
            else:
                self.bad.append(('ROM write', a))
            return
        if 0x8000 <= a < 0xA000:
            i = self._slot4(a)
            if i is not None:
                if i >= 49152:
                    self.tick[i - 49152] = v
                elif i >= 0:
                    self.l2[i] = v
                return
        self.w[a] = v


class Overlay:
    """The game's memory (base) with writes kept apart: the original instructions' reference run."""

    def __init__(self):
        self.base, self.w = None, {}

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        v = self.w.get(a)
        return self.base[a] if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.w[a] = v


class _Ports:
    """The original instructions' port writes."""

    def __init__(self):
        self.io = []

    def write_port(self, regs, port, v, *x):
        self.io.append((port, v))


class Runner:
    """One persistent simulator each for the hooks (alt ROM, z80n) and for the original instructions."""

    def __init__(self, patch, l2=None):
        from .dizzy6 import _rw_simulator
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.l2 = l2 if l2 is not None else bytearray([TRANS]) * 49152
        self.view = View(patch.image(), self.l2, {a + k: v for a, _, new in patch.sites for k, v in enumerate(new)})
        self.sim = _rw_simulator()(self.view, {})
        # No interrupt is accepted inside a hook run, so SkoolKit's LD A,I quirk window (P/V 0 when an interrupt
        # would be accepted at its end) cannot apply; the hooks read LD A,I twice for the machine that takes it.
        self.sim.int_active = 0
        self.halts = 0                      # HALTs in the last hook run (h_pace's wait)
        self.halt_ticks = True              # a HALT ends with the frame interrupt, whose h_pg6 counts a tick
        self.model = Model(self.sim)
        self.view.model = self.model
        self.ov = Overlay()
        self.ref = Simulator(self.ov, {})
        self.ref_ports = _Ports()
        self.ref.set_tracer(self.ref_ports)

    def original(self, base, regs, pc):
        """The original instructions from the site to its target -> (registers, RAM writes)."""
        o, s = self.ov, self.ref
        o.base, o.w = base, {}
        self.ref_ports.io = []
        s.registers[:] = list(regs)
        n = 0
        while n == 0 or s.registers[24] != TARGET[pc]:
            s.opcodes[o[s.registers[24]]]()
            n += 1
            if n > 8:
                raise AssertionError('original site 0x%04X did not reach its target' % pc)
        return list(s.registers), dict(o.w)

    def hook(self, base, regs, pc, limit=400000):
        """The patched site and its hook to the target -> (registers, RAM writes, instructions)."""
        v, s = self.view, self.sim
        v.base, v.w, v.bad = base, {}, []
        self.model.io = []
        s.registers[:] = list(regs)
        n = self.halts = 0
        while n == 0 or s.registers[24] != TARGET[pc]:
            if v[s.registers[24]] == 0x76 and s.registers[26]:   # HALT, interrupts on: the frame interrupt ends it
                self.halts += 1
                if self.halt_ticks:
                    v.tick[0] = min(v.tick[0] + 1, 255)
                s.registers[24] += 1
            else:
                s.opcodes[v[s.registers[24]]]()
            n += 1
            if n > limit:
                raise AssertionError('hook at 0x%04X did not reach its target' % pc)
        return list(s.registers), dict(v.w), n


def _regs_differ(a, b):
    return [i for i in CMP if (bool(a[i]) != bool(b[i]) if i == 26 else a[i] != b[i])]


# ---------------------------------------------------------------------------------------------- verify

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The differential test, at every patched site the game reaches in bank 0 (every composer row, room clear and
    composer entry), on the original's own replay:

    - the original instructions from the site to its target vs the patched site with its hook, both from the
      replay's state there: every register (R included), the RAM writes (the hook's scratch below the final SP
      counted apart: a push area the original leaves as it was, nothing reads it), MMU slot 4, port 0x123B (0x02),
      NR $07 (the caller's speed back), no other port, no ROM write;
    - Layer 2: the hooks' Layer 2 (persisting over the whole replay) against an independent model built from the
      composer's own screen writes (0xE4A0 / 0xE4D9: value, D, C, the row's pass switch) in the mode of the site
      that entered the composer; compared whole (48K) after every hook but the paging hooks, which must leave
      Layer 2 unchanged (the IM 2 handler's can run in the middle of a row, before its row hook);
    - the IM 2 handler's sites keep their own site tracking, so an interrupt inside another site's run is not a
      jump into a changed instruction;
    - every composer entry (0xE3E4 / 0xE3F3) comes from a mode site (no unhooked caller).
    -> (Counter, examples[, states]); failure keys end in '!'."""
    from .martianoids import trace
    c = Counter()
    examples = defaultdict(list)
    states = []
    run = Runner(patch)
    model = bytearray([TRANS]) * 49152
    st = {'mode': 0, 'armed': False, 'last': None, 'isr': None}
    seen = Counter()
    pcs = set(TARGET) | {a + k for a, old, _, _ in SITES for k in range(1, len(old) // 2)} | set(COMPOSER) | set(WRITES)

    def fail(key, detail):
        c[key + '!'] += 1
        if len(examples[key]) < 5:
            examples[key].append(detail)

    def on_pc(pc, sim, frame, fetch):
        mem = sim.memory
        if pc >= 0xC000 and getattr(mem, 'o7ffd', 0) & 7 != 0:
            return                                  # another bank's code at that address
        regs = list(sim.registers)
        peek = mem.__getitem__
        if pc in WRITES:
            if pc == 0xE4A0:
                pass_on = peek(0xE487) == 0
            else:
                pass_on = peek(0xE4BD) == 0
            colour = body(peek(ROOM_ATTR)) if st['mode'] else TRANS
            model_write(model, peek, regs[6] << 8 | regs[7], regs[0], regs[4], regs[3], pass_on, colour)
            c['composer writes'] += 1
            return
        if pc in COMPOSER:
            if pc == 0xE3F3 and st['last'] == 0xE3E4:
                pass
            elif not st['armed']:
                fail('composer entered from an unhooked caller', {'pc': pc, 'frame': frame, 'sp': regs[12]})
            st['armed'] = False
            st['last'] = pc
            return
        key = 'isr' if pc in ISR else 'last'
        if pc not in TARGET:
            if INNER.get(pc) == st[key]:
                st[key] = pc                        # the original's own OUT (FD),A after its LD
                c['original paging writes'] += 1
                return
            if pc in (0xE4DB, 0xE4DC) and st['last'] in (0xE4DA, 0xE4DB):
                st['last'] = pc                     # the original's own INC C / INC H after POP HL
                return
            fail('jump into a changed instruction', {'pc': pc, 'frame': frame})
            return
        st[key] = pc
        if pc in MODE:
            st['mode'], st['armed'] = MODE[pc], True
        if pc in (0xE5BA, 0x7C3B):
            model[:] = bytes([TRANS]) * 49152
        if collect and seen[pc] < collect:
            seen[pc] += 1
            states.append((pc, regs, bytes(peek(a) for a in range(65536))))
        ref, ref_w = run.original(mem, regs, pc)
        speed = run.model.nr[7]
        l2_before = bytes(run.l2) if pc in BOTH else None
        tick0 = run.view.tick[0]
        if pc == 0xFF26:
            c['pace: updates with %s interrupts counted' % (tick0 if tick0 < 9 else '9+')] += 1
        got, got_w, n = run.hook(mem, regs, pc)
        if pc == 0xFF26:                            # each HALT modelled as the frame interrupt (h_pg6 counts it)
            c['pace: updates that waited %d frames' % run.halts] += 1
            if run.halts != max(0, PACE_K - tick0) * (regs[26] != 0):
                fail('pace wait', {'frame': frame, 'before': tick0, 'iff': regs[26], 'halts': run.halts})
        want_tick = 0 if pc == 0xFF26 else min(tick0 + 1, 255) if pc == TICK_ISR else tick0
        if run.view.tick[0] != want_tick:
            fail('frame tick', {'pc': pc, 'frame': frame, 'before': tick0, 'after': run.view.tick[0]})
        c['hook instructions'] += n
        d = _regs_differ(ref, got)
        if d:
            fail('registers differ', {'pc': pc, 'frame': frame, 'registers': d,
                                      'original': [ref[i] for i in d], 'patched': [got[i] for i in d]})
        sp = got[12]
        scratch = {a for a in got_w if sp - 64 <= a < sp and a not in ref_w}
        c['scratch bytes below SP'] += len(scratch)
        bad = sorted(a for a in set(got_w) | set(ref_w) if a not in scratch and got_w.get(a) != ref_w.get(a))
        if bad:
            fail('RAM writes differ', {'pc': pc, 'frame': frame, 'addresses': [hex(a) for a in bad[:8]]})
        m = run.model
        if m.nr.get(0x54) != 4:
            fail('MMU slot 4 not restored', {'pc': pc, 'frame': frame, 'value': m.nr.get(0x54)})
        if m.p123b != P_SHOW:
            fail('port 0x123B not restored', {'pc': pc, 'frame': frame, 'value': m.p123b})
        if m.nr[7] != SPEED_OUT.get(pc, speed):
            fail('speed not restored', {'pc': pc, 'frame': frame, 'value': m.nr[7], 'wanted': SPEED_OUT.get(pc, speed)})
        if not io_ok(pc, run.ref_ports.io, m.io):
            fail('game I/O differs', {'pc': pc, 'frame': frame, 'original': run.ref_ports.io[:4], 'hook': m.io[:4]})
        if run.view.bad:
            fail('hook memory map', {'pc': pc, 'frame': frame, 'what': run.view.bad[:4]})
        if pc in MODE and m.nr.get(0x7F) != MODE[pc]:
            fail('mode differs', {'pc': pc, 'frame': frame, 'value': m.nr.get(0x7F)})
        if l2_before is not None:
            if run.l2 != l2_before:
                fail('paging hook wrote Layer 2', {'pc': pc, 'frame': frame})
            c['Layer 2 unchanged checks'] += 1
        elif run.l2 != model:
            diff = [i for i in range(49152) if run.l2[i] != model[i]]
            fail('Layer 2 differs', {'pc': pc, 'frame': frame, 'pixels': len(diff),
                                     'first': [(i >> 8, i & 255, model[i], run.l2[i]) for i in diff[:4]]})
            run.l2[:] = model                       # one report per divergence, not one per later row
        c['hooks'] += 1
        c['hooks at 0x%04X' % pc] += 1
        c['R comparisons'] += 1
        c['Layer 2 bytes compared'] += 49152 if l2_before is None else 0
        if pc == 0xE4DA:
            run_attrs.add(peek(ROOM_ATTR))
        if progress and c['hooks'] % 100000 == 0:
            progress('frame %d, %d hooks, %d failures' % (frame, c['hooks'], sum(v for k, v in c.items()
                                                                               if k.endswith('!'))))

    run_attrs = set()
    c['frames'], error = trace(rzx_path, pcs, on_pc, stop)
    if error:
        fail('recording desynced', error)
    c['room attributes seen'] = len(run_attrs)
    examples['room attributes'] = sorted('%02X' % a for a in run_attrs)
    patch.coloured_pixels = sum(1 for v in model if v != TRANS)
    return (c, dict(examples), states) if collect else (c, dict(examples))


# ---------------------------------------------------------------------------------------------- unit tests

def _row_state(rng, mode_attr=None):
    """A random composer row-end state: (regs, mem 64K bytearray, mode)."""
    mem = bytearray(rng.getrandbits(8) for _ in range(65536))
    n = rng.choice((1, 1, 2, 3, 4, 5, 6, 8))
    mem[0xFFF3] = n
    mem[0xE487] = mem[0xE4BD] = rng.choice((0, 0x0D))
    mem[0xE4AD] = rng.choice((0, 0x2C))
    mem[ROOM_ATTR] = rng.getrandbits(8) if mode_attr is None else mode_attr
    y = rng.randrange(192)
    x = rng.randrange(0, 32 - n)
    start = 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x
    sp = 0x6300                                     # the row start, pushed at 0xE45C, on top
    mem[sp:sp + 2] = start.to_bytes(2, 'little')
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[12], regs[13] = sp, 0                      # 13: SkoolKit's SP2 scratch
    regs[24] = 0xE4DA
    regs[25] = 0
    hl = start + n
    regs[6], regs[7] = hl >> 8, hl & 255
    for a, old, new in sites(load_profile_syms()):
        mem[a:a + len(old)] = old
    return regs, mem, rng.getrandbits(1)


def load_profile_syms():
    return {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}


def _row_model(regs, mem, mode, l2):
    """The row's Layer 2 from the composer rule (games/fairlight.md ## Facts: the row end): bytes start+k, index
    C - n + k, keep d8; the last byte (when (0xE4AD) = 0) at HL, index C, keep D."""
    peek = mem.__getitem__
    sp = regs[12]
    start = mem[sp] | mem[sp + 1] << 8
    n = mem[0xFFF3] or 256
    cc = regs[3]
    colour = body(mem[ROOM_ATTR]) if mode else TRANS
    for k in range(n):
        idx = (cc - n + k) & 255
        model_write(l2, peek, start + k, mem[start + k], mem[0xD800 | idx], idx, mem[0xE487] == 0, colour)
    if mem[0xE4AD] == 0:
        model_write(l2, peek, regs[6] << 8 | regs[7], mem[regs[6] << 8 | regs[7]], regs[4], cc, mem[0xE4BD] == 0,
                    colour)


def _row_case(p, regs, mem, mode):
    """One composer row through the original and the hook: -> (register differences, RAM differences, Layer 2 == model, runner)."""
    run = Runner(p)
    run.model.nr[0x7F] = mode
    ref, ref_w = run.original(mem, regs, 0xE4DA)
    got, got_w, _ = run.hook(mem, regs, 0xE4DA)
    want = bytearray([TRANS]) * 49152
    _row_model(regs, mem, mode, want)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    return _regs_differ(ref, got), bad, run.l2 == want, run


def negative_controls(patch, c):
    """Two broken builds the unit tests must catch: the row mirror ignoring the pass switch (on rows with the pass
    off, E487 != 0), and h_row's RLEAVE -8 made -7. Adds '... detected' (or '... missed!') to the Counter c."""
    import random
    rows = [_row_state(random.Random(7 + k)) for k in range(60)]
    rows = [(r, m, 1) for r, m, _ in rows if m[0xE487] != 0]
    broken = copy.copy(patch)                   # the pass switch ignored: rows with the pass off mirror as if on
    code = bytearray(patch.code)
    mb = patch.syms['mbyte'] - ROM_ORG
    at = code.index(bytes([0xD9, 0xA3, 0xD9]), mb)          # EXX / AND E / EXX
    code[at + 1] = 0xA7                                     # AND A (keeps A: the pass always on)
    broken.code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_END - 0x2000] = broken.code
    broken.page = bytes(page)
    caught = any(not _row_case(broken, r, m, 1)[2] for r, m, _ in rows)
    c['Layer 2 negative detected' if caught else 'Layer 2 negative missed!'] += 1
    broken = copy.copy(patch)                   # h_row's RLEAVE -8 -> -7
    code = bytearray(patch.code)
    hr = patch.syms['h_row'] - ROM_ORG
    at = code.index(bytes([0xC6, 0xF8, 0xA8]), hr)          # ADD A,-8 / XOR B
    code[at + 1] = 0xF9
    broken.code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_END - 0x2000] = broken.code
    broken.page = bytes(page)
    r, m, _ = rows[0] if rows else _row_state(random.Random(3))
    c['R negative detected' if 15 in _row_case(broken, r, m, 1)[0] else 'R negative missed!'] += 1
    pg = patch.syms['h_pg1'] - ROM_ORG
    for what, old, new in (('paging port', bytes([0x01, 0xFD, 0x7F]), bytes([0x01, 0xFD, 0x13])),   # LD BC,0x13FD
                           ('paging R', bytes([0xC6, 0xF5]), bytes([0xC6, 0xF6]))):               # RLEAVE -11 -> -10
        broken = copy.copy(patch)
        code = bytearray(patch.code)
        at = code.index(old, pg)
        code[at:at + len(old)] = new
        broken.code = bytes(code)
        page = bytearray(patch.page)
        page[ROM_ORG - 0x2000:ROM_END - 0x2000] = broken.code
        broken.page = bytes(page)
        d, _, iok = _pg_case(broken, 0x7C18, *_pg_state(random.Random(11), 0x7C18))
        caught = not iok if what == 'paging port' else 15 in d
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    for what, sym, old, new, pc, iff, tick in (
            ('pace count not zeroed', 'h_pace', bytes([0xAF, 0x32, 0x00, 0x80]), bytes([0xAF, 0x00, 0x00, 0x00]),
             0xFF26, 1, PACE_K),                                    # XOR A / LD (TICK),A -> NOPs
            ('pace speed', 'h_pace', bytes([0xED, 0x91, 0x07, 0x03]), bytes([0xED, 0x91, 0x07, 0x02]),
             0xFF26, 0, 0),                                         # NEXTREG 7,3 -> 7,2
            ('sound speed', 'h_snd', bytes([0xED, 0x91, 0x07, 0x00]), bytes([0xED, 0x91, 0x07, 0x03]),
             0xC049, 1, 0),                                         # NEXTREG 7,0 -> 7,3
            ('pace no wait', 'h_pace', bytes([0x76, 0x10]), bytes([0x00, 0x10]),
             0xFF26, 1, 0)):                                        # HALT -> NOP
        broken = copy.copy(patch)
        code = bytearray(patch.code)
        at = code.index(old, patch.syms[sym] - ROM_ORG)
        code[at:at + len(old)] = new
        broken.code = bytes(code)
        page = bytearray(patch.page)
        page[ROM_ORG - 0x2000:ROM_END - 0x2000] = broken.code
        broken.page = bytes(page)
        _, _, t, nr7, halts, _ = _pace_case(broken, pc, iff, tick, 0, random.Random(13))
        caught = (t != 0 if what == 'pace count not zeroed' else halts != PACE_K if what == 'pace no wait'
                  else nr7 != SPEED_OUT[pc])
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1


def unit_tests(patch, states, neg=True):
    """- random composer rows (masks, widths, edge byte on / off, pass on / off, mode, room attribute): the row hook's
      Layer 2 against the row model, its registers (R at every refresh phase) and RAM against the original's;
    - the collected replay states at every caller speed, IFF and refresh phase: the ABI (registers, speed, slot 4,
      0x123B, I/O);
    - the body table against body() for all 256 attributes;
    - negative controls: a build whose row mirror drops the da / db pass, and one whose R fix is one off, must fail.
    -> Counter, failure keys ending in '!'."""
    import random
    c = Counter()
    rng = random.Random(1985)
    tab = patch.syms['bodytab'] - ROM_ORG
    for a in range(256):
        if patch.code[tab + a] ^ TRANS != body(a):
            c['body table differs!'] += 1
    c['body table entries'] += 256

    for i in range(400):
        regs, mem, mode = _row_state(rng)
        regs[15] = rng.choice((0, 1, 126, 127, 128, 129, 254, 255, rng.getrandbits(8)))
        d, bad, l2ok, run = _row_case(patch, regs, mem, mode)
        if d:
            c['row registers differ!'] += 1
        if bad:
            c['row RAM differs!'] += 1
        if not l2ok:
            c['row Layer 2 differs!'] += 1
        if run.model.p123b != P_SHOW or run.model.io or run.view.bad:
            c['row ports / map!'] += 1
        c['random rows'] += 1
    for pc, regs, mem in states:
        for speed in range(4):
            for iff in (0, 1):
                for refresh in (0, 1, 126, 127, 128, 129, 254, 255):
                    rr = list(regs)
                    rr[15], rr[26] = refresh, iff
                    run = Runner(patch)
                    run.model.nr[7] = speed
                    run.view.tick[0] = PACE_K if pc == 0xFF26 else 0
                    ref, ref_w = run.original(mem, rr, pc)
                    got, got_w, _ = run.hook(mem, rr, pc)
                    if _regs_differ(ref, got):
                        c['ABI registers differ!'] += 1
                    sp = got[12]
                    if any(not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a) for a in set(got_w) | set(ref_w)):
                        c['ABI RAM differs!'] += 1
                    m = run.model
                    if (m.nr[7] != SPEED_OUT.get(pc, speed) or m.nr.get(0x54) != 4 or m.p123b != P_SHOW or run.view.bad or
                            not io_ok(pc, run.ref_ports.io, m.io)):
                        c['ABI machine state!'] += 1
                    c['ABI cases'] += 1
    for i in range(70):
        pc = PAGING[i % len(PAGING)]
        d, bad, iok = _pg_case(patch, pc, *_pg_state(rng, pc))
        if d:
            c['paging registers differ!'] += 1
        if bad:
            c['paging RAM differs!'] += 1
        if not iok:
            c['paging I/O differs!'] += 1
        c['paging cases'] += 1
    for case in _PACE_CASES:
        _pace_unit(patch, c, rng, *case)
    if neg:
        negative_controls(patch, c)
    return c


# (pc, IFF, tick before, wanted tick after, wanted NR 7, wanted HALTs, the interrupt counts a tick)
_PACE_CASES = ((0xFF26, 0, 0, 0, 3, 0, True),       # interrupts off: no wait
               (0xFF26, 1, PACE_K, 0, 3, 0, True),
               (0xFF26, 1, 200, 0, 3, 0, True),
               (0xFF26, 1, 0, 0, 3, PACE_K, True),  # waits PACE_K frames
               (0xFF26, 1, PACE_K - 1, 0, 3, 1, True),
               (0xFF26, 1, 0, 0, 3, 8, False),      # interrupts on, none counted: gives up after 8 HALTs
               (0xC049, 1, 7, 7, 0, 0, True),
               (0xC049, 0, 0, 0, 0, 0, True),
               (TICK_ISR, 0, 5, 6, None, 0, True),
               (TICK_ISR, 0, 255, 255, None, 0, True))   # saturates


def _pace_case(p, pc, iff, tick, speed, rng, counts=True):
    """One speed / tick site through the original and the hook -> (register differences, RAM differences, tick after,
    NR 7 after, HALTs, machine state ok)."""
    regs, mem = _pg_state(rng, pc)
    regs[26] = iff
    run = Runner(p)
    run.halt_ticks = counts
    run.model.nr[7] = speed
    run.view.tick[0] = tick
    ref, ref_w = run.original(mem, regs, pc)
    got, got_w, n = run.hook(mem, regs, pc)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    m = run.model
    ok = m.nr.get(0x54) == 4 and m.p123b == P_SHOW and not run.view.bad and io_ok(pc, run.ref_ports.io, m.io)
    return _regs_differ(ref, got), bad, run.view.tick[0], m.nr[7], run.halts, ok


def _pace_unit(p, c, rng, pc, iff, tick, want_tick, want_speed, want_halts, counts):
    for speed in (0, 3):
        d, bad, t, nr7, halts, ok = _pace_case(p, pc, iff, tick, speed, rng, counts)
        if d or bad or not ok:
            c['pace site 0x%04X ABI!' % pc] += 1
        if t != want_tick:
            c['pace site 0x%04X tick!' % pc] += 1
        if nr7 != (speed if want_speed is None else want_speed):
            c['pace site 0x%04X speed!' % pc] += 1
        if halts != want_halts:
            c['pace wait / HALT limit!'] += 1
        c['pace cases'] += 1


def _pg_state(rng, pc):
    """A random state at a paging site: (regs, mem)."""
    mem = bytearray(rng.getrandbits(8) for _ in range(65536))
    for a, old, _ in sites(load_profile_syms()):
        mem[a:a + len(old)] = old
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[15] = rng.choice((0, 1, 126, 127, 128, 129, 254, 255, rng.getrandbits(8)))
    regs[12], regs[13], regs[24], regs[25] = 0x6300, 0, pc, 0
    return regs, mem


def _pg_case(p, pc, regs, mem):
    """One paging site through the original and the hook -> (register differences, RAM differences, I/O ok)."""
    run = Runner(p)
    ref, ref_w = run.original(mem, regs, pc)
    got, got_w, _ = run.hook(mem, regs, pc)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    return _regs_differ(ref, got), bad, io_ok(pc, run.ref_ports.io, run.model.io) and not run.view.bad


# ---------------------------------------------------------------------------------------------- boot check

def _boot_to_game(nextboot, nex, pc, nexload, tail_addr):
    """nextboot.boot to the game's PC. The snapshot's PC (0xC085) is also inside the stub's own range (it runs at
    0xC000 and passes 0xC085 first), so the stop counts only after the start-up tail is reached: its step count
    (the first step at tail_addr, found by bisecting boot's limit), plus one."""
    lo, hi = 0, 5_000_000                           # boot(limit=lo) never reaches the tail, boot(limit=hi) does
    while hi - lo > 1:
        mid = (lo + hi) // 2
        try:
            nextboot.boot(nex, tail_addr, limit=mid, nexload=nexload)
            hi = mid
        except RuntimeError:
            lo = mid
    return nextboot.boot(nex, pc, nexload=nexload, min_steps=hi + 1)


def boot_check(nex, z80, patch):
    """The converter's loader, with and without NEXLOAD, to the snapshot's PC: registers (R included), the mapped
    48K against the (patched) snapshot (the start-up tail excepted), the banks not mapped, the engine's banks and
    the alt ROM image with the register block. patch: the build's (paging_only for the plain build). -> [problem]."""
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(str(z80))
    slot1 = patch.slot1 if patch else None
    probe = zt.build_tail(s, 0x8000, slot1, patch is not None)[0]
    tail_addr = zt.choose_tail_addr(s, len(probe), None, True)[0]     # keep_printer_buffer: never 0x5B00
    tail, _, _, block = zt.build_tail(s, tail_addr, slot1, patch is not None)
    if patch:
        copy.copy(patch).apply(s)
    want = {0: s.a, 1: s.f, 2: s.bc >> 8, 3: s.bc & 255, 4: s.de >> 8, 5: s.de & 255, 6: s.hl >> 8, 7: s.hl & 255,
            8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8, 11: s.iy & 255, 12: s.sp, 14: s.i, 15: s.r, 16: s.a_, 17: s.f_,
            18: s.bc_ >> 8, 19: s.bc_ & 255, 20: s.de_ >> 8, 21: s.de_ & 255, 22: s.hl_ >> 8, 23: s.hl_ & 255,
            26: s.iff1, 27: s.im}
    bad = []
    banks, _, _ = nextboot.load_nex(str(nex))
    for b in (1, 3, 4, 6, 7):
        if b != s.port7ffd & 7 and bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('unmapped bank', b))
    image = None
    if patch:
        for b, data in patch.extra_banks.items():
            if bytes(banks[b]) != bytes(data):
                bad.append(('extra bank', b))
        rp = copy.copy(patch)
        page = bytearray(patch.page)
        page[patch.regblock - 0x2000:patch.regblock - 0x2000 + len(block)] = block
        rp.page = bytes(page)
        image = bytes(nextboot.alt_image(rp))
    for nexload in (False, True):
        st = _boot_to_game(nextboot, str(nex), s.pc, nexload, tail_addr)
        bad += [('loader', nexload) + tuple(x) for x in st['bad']]
        bad += [('register', nexload, i, v, st['R'][i]) for i, v in want.items()
                if (bool(st['R'][i]) != bool(v) if i == 26 else st['R'][i] != v)]
        for a in range(0x4000, 0x10000):
            if tail_addr <= a < tail_addr + len(tail):
                continue
            v = _read(s.banks, s.port7ffd, a)
            if st['mem'][a] != v:
                bad.append(('RAM', nexload, hex(a), v, st['mem'][a]))
                if len(bad) > 20:
                    return bad
        if image is not None and bytes(st['alt'][1]) != image:
            bad.append(('alt ROM image', nexload))
    return bad


# ---------------------------------------------------------------------------------------------- auto

def auto(a, z80, name, out, say):
    """Plain build (the original, its paging writes sent to 0x7FFD) and the colour build, boot checks, the
    differential verify on each `a.rzx` (`a.quick` = frames), unit tests with the negative controls. -> True on PASS."""
    from . import z80tonex as zt
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for key, value in dict(publisher=PUBLISHER, title='Fairlight', fix_label='Colour').items():
        if not getattr(a, key, None):
            setattr(a, key, value)
    say('Game      : %s' % name)
    say('Engine    : fairlight (figures in colour on a Layer 2 overlay; the ULA picture is the original\'s)')
    ok = True
    patch = None
    for label, suffix, plain in (('Plain', '', True), ('Colour', '_colour', False)):
        nex = out / (name + suffix + '.nex')
        patch = FairlightPatch(paging_only=plain)
        zt.convert(str(z80), str(nex), quiet=True, patch=patch, keep_printer_buffer=True)
        bad = boot_check(nex, z80, patch)
        ok &= not bad
        say('%-10s: %s %s boot %s' % (label, nex.name, hashlib.md5(nex.read_bytes()).hexdigest(),
                                      'OK' if not bad else str(bad[:3])))
    states = []
    for rec in list(getattr(a, 'rzx', None) or []):
        c, ex, st = verify(patch, rec, stop=getattr(a, 'quick', None), collect=2,
                           progress=lambda s: say('Progress  : ' + s))
        states += st
        failed = {k: v for k, v in c.items() if k.endswith('!')}
        ok &= not failed
        say('Verify    : %s %s' % (Path(rec).name, dict(c)))
        for key, value in ex.items():
            say('            %s: %s' % (key, value[:3]))
        (out / (name + '_' + Path(rec).stem + '_verification.json')).write_text(
            json.dumps(dict(counts=c, examples=ex), indent=1, default=str) + chr(10))
    u = unit_tests(patch, states, neg=True)
    ok &= not any(v for k, v in u.items() if k.endswith('!'))
    say('Unit      : %s' % dict(u))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


if __name__ == '__main__':
    import sys
    build(sys.argv[1], sys.argv[2], plain='--plain' in sys.argv[3:])

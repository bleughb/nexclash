"""Fairlight (The Edge, 1985; 128K release) engine 'fairlight'. Additive module: reachable only through is_fairlight().

The original has no attribute clash: each room is one attribute (0xF0CC fills 0x5800-0x5AFF with (0xFF8E)) and the
figures are monochrome. This engine adds colour without touching the game's picture: the figures (characters and
movable objects) get a body colour on a Layer 2 overlay, the ULA screen underneath stays the original's byte for
byte. asm/fairlight_hooks.asm says how; games/fairlight.md "## Design" says why.

Game facts (probes in C:\\1NEXT\\fairlight_survey\\probes, games/fairlight.md ## Facts):
  composer 0xE3E4 / 0xE3F3 (bank 0): per screen byte screen = (screen AND d8) OR (image / background under d9, da,
  db), tables 0xD800-0xDBFF indexed by C; the row ends at 0xE4DA (POP HL / INC C / INC H);
  room clear 0xE5BA (LD HL,0x5B00: attributes, then pixels, by PUSH);
  callers of the composer: 0xED44 (a region pass, begun at 0xECBD with HL = the record that owns the region),
  0xECA0, 0xEC3F, 0xEC72 (HUD).
  Snapshot (the RZX's own): 128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000), IM 1, DI.
"""
import copy
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from . import hooklib
from .detectors import fairlight__read as _read, fairlight_load_profile as load_profile

PUBLISHER = 'The Edge, 1985'
CMP = tuple(hooklib.CMP_R)              # every register, R included
ROM_ORG = 0x386E                        # the hook entries: the 48K ROM's spare bytes (0x386E-0x3CFF)
ROM_END = 0x3D00
LO_ORG = 0x0300                         # the sprite code in the alt ROM's low half (probes/rom_use.py: free 02B3-22AF)
ALT_PAGE = 24                           # 8K page: the alt ROM image of 0x2000-0x3FFF (bank 12; page 25 = 0x0000-0x1FFF)
ROOM_ATTR = 0xFF8E
DATA_PAGE = 38                          # asm DATA_PAGE: at slot 4 while a hook runs (bank 19, lower half)
# the data page's layout at 0x8000 (asm: OWN, DIRTY, ...; checked against the profile's symbols)
OWN, DIRTY, CELLSPR, FREE = 0x8000, 0x9800, 0x98C0, 0x9980
TICK, V_MAPPED, V_NFREE, V_NPEND, V_ATTR = 0x99C0, 0x99C1, 0x99C2, 0x99C3, 0x99C4
NSPR, NCELLS, NPEND = 64, 192, 80
MENU_PAGE, BACKUP_PAGE, HOME_ART, OPTIONS_ART = 39, 36, 0x9000, 0x9800     # the in-game menu (asm: the same names)
# the trainers (bank 0), each (name, address, the POKE's value, the game's): the archive POKEs are the 48K release's
# (the "128K" .pok repeats its addresses, which hold other code here); each is at its routine's place in this release,
# found by the 48K routine's own instructions (games/fairlight.md "Decisions")
TRAINERS = (('Infinite energy', 0xF196, 0x00, 0xFF),     # LD (0xFF95),HL -> (0x0095): LIFE is never stored (48K 0xF1C5)
            ('No weight limit', 0xF51E, 0x18, 0x38),     # CP 8 / JR C -> JR: never too heavy (48K 0xF54D)
            ('No locked doors', 0xF7C7, 0x18, 0x28))     # CP (IX+19) / JR Z -> JR: every door opens (48K 0xF7F6)
# The intro pages ("Welcome to the 128K version", improvements, credits, produced by) at every new game: sub-script 28 of
# the bank-1 script language (the list at (0xEE50); interpreter 0xDFF2, run from 0x7C2A), which holds the pages and
# nothing else; the main script chooses it by game state, and nothing calls it by number. Its first byte made 0xFF (the
# script end): it returns at once. Owner, 2026-12-09: "can we disable the 128 has these features... everytime you
# start a new game?". Measured in OverSpec: at the first update, banks 0 and 2 and the screen are the same with and
# without the pages (only the interpreter's scratch, the music's place and dead stack differ). Sprite build only.
SKIP_INTRO = (1, 0x3589, 0xDF, 0xFF)    # bank, offset (0xF589 with bank 1 paged), the game's byte, the new one
MENU_TEXT = ('FAIRLIGHT', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
             ('3 INFINITE ENERGY', '4 NO WEIGHT LIMIT', '5 NO LOCKED DOORS'), '1  BACK', 'ENTER  RESUME')
RGB332 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


def data_page():
    """The data page as the build loads it: the plane and the marks clear, no cell with a sprite, the whole pool free,
    no palette set yet (V_ATTR 0xFF)."""
    d = bytearray(8192)
    d[CELLSPR - 0x8000:CELLSPR - 0x8000 + NCELLS] = b'\xff' * NCELLS
    d[FREE - 0x8000:FREE - 0x8000 + NSPR] = bytes(range(NSPR))
    d[V_NFREE - 0x8000] = NSPR
    d[V_ATTR - 0x8000] = 0xFF
    return bytes(d)


def menu_page(block):
    """The menu page: its code (the profile's menu block) at 0x8000 and the two pictures at HOME_ART / OPTIONS_ART."""
    from . import pausemenu
    (hp, _h), (op, _o) = pausemenu.pictures(*MENU_TEXT)
    if 0x8000 + len(block) > HOME_ART or HOME_ART + len(hp) > OPTIONS_ART or OPTIONS_ART + len(op) > 0x9F00:
        raise ValueError('the menu page overflows: code %d, pictures %d and %d bytes' % (len(block), len(hp), len(op)))
    page = bytearray(8192)
    page[0:len(block)] = block
    page[HOME_ART - 0x8000:HOME_ART - 0x8000 + len(hp)] = hp
    page[OPTIONS_ART - 0x8000:OPTIONS_ART - 0x8000 + len(op)] = op
    return bytes(page)


def palette_for(attr):
    """Sprite palette entries 1 (paper) and 2 (ink) for a room attribute, as RGB332 (FLASH ignored)."""
    bright = 8 if attr & 0x40 else 0
    return RGB332[(attr >> 3 & 7) + bright], RGB332[(attr & 7) + bright]


# (site, original bytes, symbol, opcode of the new instruction); bank 0 at 0xC000, or bank 5
SITES = (
    (0xE4DA, 'e10c24', 'h_row', 0xCD),      # POP HL / INC C / INC H: the row's end
    (0xE5BA, '21005b', 'h_clear', 0xC3),    # LD HL,0x5B00: the room clear
    (0xECBD, '11e4ff', 'h_pass', 0xC3),     # LD DE,0xFFE4: a region pass, HL = the record that owns it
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
    (0xFF29, '2190bc', 'h_commit', 0xC3),   # LD HL,0xBC90: just after the update returns: the cells as sprites
    (0xC049, '211dc0', 'h_snd', 0xC3),      # LD HL,0xC01D: the beeper sound engine's entry
)
TARGET = {0xE4DA: 0xE4DD, 0xE5BA: 0xE5BD, 0x7C3B: 0x7C3E, 0xECBD: 0xECC0, 0xECA0: 0xE3E4, 0xEC3F: 0xE3F3, 0xEC72: 0xE3F3,
          0x7C18: 0x7C1D, 0x7C21: 0x7C26, 0x7C2F: 0x7C34, 0x7C46: 0x7C4A, 0x7C4D: 0x7C51, 0xB709: 0xB70D, 0xB710: 0xB715,
          0xFF26: 0xE038, 0xC049: 0xC04C, 0xFF29: 0xFF2C}
PAGING = (0x7C18, 0x7C21, 0x7C2F, 0x7C46, 0x7C4D, 0xB709, 0xB710)
PACE = (0xFF26, 0xC049)                 # speed sites: h_pace leaves 28 MHz (NR 7 = 3), h_snd 3.5 MHz (0)
SPEED_OUT = {0xFF26: 3, 0xC049: 0}
BOTH = PAGING + PACE                    # the sites of both builds (the plain build has only these)
PACE_K = 2                              # asm PACE_K: frames an update (the quiet rooms' walking pace)
TICK_ISR = 0xB709                       # h_pg6 counts the interrupts (saturating at 255)
COMMIT = 0xFF29
INNER = {0x7C1B: 0x7C18, 0x7C24: 0x7C21, 0x7C32: 0x7C2F, 0x7C48: 0x7C46, 0x7C4F: 0x7C4D, 0xB70B: 0xB709, 0xB713: 0xB710}
ISR = {0xB709, 0xB710, 0xB70B, 0xB713}      # the IM 2 handler's sites: they can land inside any other site's run
MODE = {0xECBD: 1, 0xECA0: 0, 0xEC3F: 0, 0xEC72: 0}   # 1: the flag from the region owner's byte 16 (HL + 16)
COMPOSER = (0xE3E4, 0xE3F3)
WRITES = (0xE4A0, 0xE4D9)               # the composer's two screen writes (LD (HL),A)
DECISIONS = {'figures': 'the animate objects (record byte 16 != 0) as 4-bit hardware sprites in front of the '
                        'unchanged screen, in the room\'s own ink and paper (the look as released)',
             'scenery': 'original (ULA, unchanged); mapped in the recipe for a later colour pass', 'hud': 'original',
             'pace': 'slowdown removed (owner 2026-11-30): every update PACE_K = 2 frames (as in the quiet rooms: '
                     'walking pace), the update at 28 MHz; the beeper engine at 3.5 MHz',
             'option': 'none: the sprites are the build (a one-colour game, owner 2026-12-08)'}

_HERE = os.path.dirname(os.path.abspath(__file__))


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
    name = 'Fairlight: the moving characters as hardware sprites (alt ROM hooks, an owner plane)'

    def __init__(self, prof=None, paging_only=False):
        """paging_only: the plain build, only the paging and pace sites patched (the alt ROM image and the data page
        are the same: h_pg6's frame tick is in it), no sprite setup."""
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        for k, v in (('OWN', OWN), ('DIRTY', DIRTY), ('CELLSPR', CELLSPR), ('FREE', FREE), ('TICK', TICK),
                     ('V_MAPPED', V_MAPPED), ('V_NFREE', V_NFREE), ('V_NPEND', V_NPEND), ('V_ATTR', V_ATTR),
                     ('NSPR', NSPR), ('NCELLS', NCELLS), ('NPEND', NPEND), ('DATA_PAGE', DATA_PAGE),
                     ('MENU_PAGE', MENU_PAGE), ('BACKUP_PAGE', BACKUP_PAGE), ('HOME_ART', HOME_ART),
                     ('OPTIONS_ART', OPTIONS_ART), ('T_LIVES', TRAINERS[0][1]), ('T_WEIGHT', TRAINERS[1][1]),
                     ('T_DOORS', TRAINERS[2][1])):
            if self.syms.get(k) != v:
                raise ValueError('fairlight_hooks.asm %s = %r, fairlight.py has %r' % (k, self.syms.get(k), v))
        code, lo = bytes.fromhex(h['rom']), bytes.fromhex(h['lo'])
        if self.syms['rom_start'] != ROM_ORG or self.syms['lo_start'] != LO_ORG:
            raise ValueError('fairlight_hooks.asm: the alt ROM blocks must start at 0x%04X and 0x%04X' % (ROM_ORG, LO_ORG))
        self.code, self.lo = code, lo
        self.regblock = self.syms['rom_code_end']
        if self.regblock + 20 > ROM_END:
            raise ValueError('ROM hooks too long: the register block would pass 0x%04X' % ROM_END)
        self.slot1 = (ALT_PAGE, self.regblock)
        rom = rom48()
        hi = bytearray(rom[0x2000:0x4000])
        hi[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        low = bytearray(rom[0:0x2000])
        low[LO_ORG:LO_ORG + len(lo)] = lo
        self.page, self.low = bytes(hi), bytes(low)
        self.altrom = (0x2000, 0x4000)
        self.altrom_low = (ALT_PAGE + 1, self.low)
        self.data = data_page()
        self.menu = menu_page(bytes.fromhex(h['menu']))
        self.extra_banks = {12: self.page + self.low, DATA_PAGE // 2: self.data + self.menu}
        self.stub_extra = b'' if paging_only else bytes.fromhex(h['setup'])
        self.setup_call = None if paging_only else self.syms['setup']
        if paging_only:
            self.name = 'Fairlight: the original, its paging writes sent to port 0x7FFD (alt ROM hooks)'
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True        # the game's data at 0x5B00: the stub puts it back after NEXLOAD
        self.tail_addr = None
        self.max_tail = None
        self.paging_only = paging_only
        self.sites = [x for x in sites(self.syms) if not paging_only or x[0] in BOTH]

    def image(self):
        """The alt ROM image (0x0000-0x3FFF) the hooks run in, the register block aside."""
        return self.low + self.page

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
        if not self.paging_only:                # the intro pages: their sub-script ends at its first byte
            bank, at, old, new = SKIP_INTRO
            b = bytearray(snap.banks[bank])
            if b[at] != old:
                raise ValueError('unexpected byte at bank %d 0x%04X (%02X, expected %02X): the intro sub-script'
                                 % (bank, at, b[at], old))
            b[at] = new
            snap.banks[bank] = bytes(b)


def build(z80, nex, quiet=False, plain=False):
    from . import z80tonex
    return z80tonex.convert(z80, nex, patch=FairlightPatch(paging_only=plain), quiet=quiet, keep_printer_buffer=True)


# ---------------------------------------------------------------------------------------------- the model
# Independent of the hooks: from the composer's own screen writes (the trace), what the owner plane must hold.

def own_write(plane, peek, addr, keep, idx, pass_on, animate):
    """One composer write at addr (0x4000-0x57FF), keep = the d8 mask in force (D), idx = C, pass_on = the row's
    da / db pass (its JR offset 0): the written pixels' owner bits become 1 where owned by an animate object, else 0;
    kept pixels keep theirs. plane: 6,144 bytes, the screen's layout."""
    w = ~keep & 255
    if not w:
        return
    d9 = peek(0xD900 | idx)
    fixed = d9 & peek(0xDA00 | idx) if pass_on else 0
    owned = w & (~d9 & 255 | fixed) if animate else 0
    off = addr - 0x4000
    plane[off] = plane[off] & keep | owned


# ---------------------------------------------------------------------------------------------- the hook runner

class Model(hooklib.NextModel):
    """The Next as the hooks see it: NextRegs (MMU slot 4, NR $7F, speed, palette), the sprite ports; any other port
    is recorded (the hooks must not touch one)."""

    def __init__(self, sim):
        super().__init__(sim, 0)
        self.nr.update({0x50: 255, 0x51: 255, 0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5, 0x56: 0, 0x57: 1, 0x7F: 0,
                        0x43: 0, 0x15: 1, 0x68: 0, 0x69: 0, 0x6B: 0})
        self.io = []
        self.palette = {}                       # sprite palette (NR $43 = 0x2n) index -> RGB332
        self.keyboard = None                    # f(port high byte) -> the half-row (pausemenu.keyboard); None: no key
        self.ay = bytearray(16)
        self.ay_sel = 0

    def read_port(self, regs, port):
        if port & 255 == 0xFE:
            return self.keyboard(port >> 8) if self.keyboard else 0xFF
        if port == 0xFFFD:
            return self.ay[self.ay_sel]
        return super().read_port(regs, port)

    def nextreg(self, reg, v):
        if reg == 0x41 and (self.nr.get(0x43, 0) >> 4 & 7) == 2:
            i = self.nr.get(0x40, 0)
            self.palette[i] = v
            if not self.nr.get(0x43, 0) & 0x80:
                super().nextreg(0x40, (i + 1) & 255)
            self.nr[0x41] = v
            return
        super().nextreg(reg, v)

    def write_port(self, regs, port, v, *x):
        if port in (0x243B, 0x253B, 0x303B) or port & 255 in (0x6B, 0x57, 0x5B):
            super().write_port(regs, port, v, *x)
        else:
            if port == 0xFFFD:
                self.ay_sel = v & 15
            elif port == 0xBFFD:
                self.ay[self.ay_sel] = v
            self.io.append((port, v))


class View:
    """64K as a hook sees it: the alt ROM image below 0x4000 (a write there is an error); slot 4 (0x8000-0x9FFF) the
    data page or the menu page when NR $54 maps one; slot 6 (0xC000-0xDFFF) the menu's screen copy when NR $56 maps
    BACKUP_PAGE; else the game's memory (base, read live), with the hook's writes kept apart in w and the patch's site
    bytes over the game's."""

    def __init__(self, image, data, menu, site_bytes):
        self.image, self.data, self.menu, self.site_bytes = image, data, menu, site_bytes
        self.backup = bytearray(8192)
        self.base, self.w, self.model, self.bad = None, {}, None, []

    def __len__(self):
        return 65536

    def _page(self, a):
        """The page array a slot-4 or slot-6 address is in, or None for the game's memory."""
        if 0x8000 <= a < 0xA000:
            p = self.model.nr.get(0x54, 4)
            if p == 4:
                return None
            if p == DATA_PAGE:
                return self.data
            if p == MENU_PAGE:
                return self.menu
            self.bad.append(('slot 4 page', p))
            return None
        if 0xC000 <= a < 0xE000:
            p = self.model.nr.get(0x56, 0)
            if p == BACKUP_PAGE:
                return self.backup
            if p not in (0, 6, 2, 8, 12, 14):           # a 7FFD bank's first half: the game's own
                self.bad.append(('slot 6 page', p))
        return None

    def __getitem__(self, a):
        if a < 0x4000:
            return self.image[a]
        if a >= 0x8000:
            pg = self._page(a)
            if pg is not None:
                return pg[a & 0x1FFF]
        v = self.w.get(a)
        if v is not None:
            return v
        v = self.site_bytes.get(a)
        return self.base[a] if v is None else v

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.bad.append(('ROM write', a))
            return
        if a >= 0x8000:
            pg = self._page(a)
            if pg is not None:
                pg[a & 0x1FFF] = v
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
    """One persistent simulator each for the hooks (alt ROM, z80n) and for the original instructions; the data page
    and the sprite hardware persist between hook runs, as on the machine."""

    def __init__(self, patch, data=None):
        from .sk import _rw_simulator
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.data = bytearray(data if data is not None else patch.data)
        self.view = View(patch.image(), self.data, bytearray(patch.menu),
                         {a + k: v for a, _, new in patch.sites for k, v in enumerate(new)})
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
        self.unsafe = []                    # interrupts on with slot 4 and V_MAPPED disagreeing: (pc, MMU4, V_MAPPED)

    @property
    def tick(self):
        return self.data[TICK - 0x8000]

    @tick.setter
    def tick(self, v):
        self.data[TICK - 0x8000] = v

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

    def hook(self, base, regs, pc, limit=2000000):
        """The patched site and its hook to the target -> (registers, RAM writes, instructions). Before every
        instruction run with interrupts on: the data page is at slot 4 exactly when V_MAPPED is 1 (h_pg6, in the
        IM 2 handler, puts page 4 back otherwise)."""
        v, s = self.view, self.sim
        v.base, v.w, v.bad = base, {}, []
        self.model.io = []
        self.unsafe = []
        s.registers[:] = list(regs)
        n = self.halts = 0
        R = s.registers
        while n == 0 or R[24] != TARGET[pc]:
            if R[26] and pc not in ISR and (self.model.nr.get(0x54) == DATA_PAGE) != (self.data[V_MAPPED - 0x8000] == 1):
                if len(self.unsafe) < 4:
                    self.unsafe.append((R[24], self.model.nr.get(0x54), self.data[V_MAPPED - 0x8000]))
            if v[R[24]] == 0x76 and R[26]:   # HALT, interrupts on: the frame interrupt ends it
                self.halts += 1
                if self.halt_ticks:
                    self.tick = min(self.tick + 1, 255)
                R[24] += 1
            else:
                s.opcodes[v[R[24]]]()
            n += 1
            if n > limit:
                raise AssertionError('hook at 0x%04X did not reach its target' % pc)
        return list(R), dict(v.w), n


def _regs_differ(a, b):
    return [i for i in CMP if (bool(a[i]) != bool(b[i]) if i == 26 else a[i] != b[i])]


# ---------------------------------------------------------------------------------------------- verify

def expected(plane, mem):
    """The sprite layer the owner plane and the screen ask for: {(x, y): 1 | 2}."""
    from .spritecells import expected_layer
    return expected_layer(plane, bytes(mem[0x4000 + i] for i in range(6144)))


def shown(model):
    from .spritecells import sprite_layer
    problems = []
    return sprite_layer(model.attrs, model.pattern, visible=model.nr.get(0x15, 1) & 1, problems=problems), problems


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, warm=0):
    """The differential test, at every patched site the game reaches, on the original's own replay:

    - the original instructions from the site to its target vs the patched site with its hook, both from the
      replay's state there: every register (R included), the RAM writes (the hook's scratch below the final SP
      counted apart), MMU slot 4, NR $07 (the caller's speed back), no other port, no ROM write; at every hook
      instruction run with interrupts on, slot 4 is the data page exactly when V_MAPPED is 1;
    - the owner plane: the hooks' (persisting in the data page) against an independent model built from the
      composer's own screen writes (0xE4A0 / 0xE4D9: D, C, the row's pass switch) and the animate flag of the
      region's owner (the record HL names at 0xECBD, its byte 16); compared whole after the update
      (0xFF29), and cleared with the room clear and the title copy;
    - after the update: the sprite layer (patterns and attributes the hooks wrote) against the pixels the model
      plane and the screen give; sprite palette entries 1 and 2 against the room's attribute;
    - every composer entry (0xE3E4 / 0xE3F3) comes from a mode site (no unhooked caller).
    A chunk of a longer recording (chunkverify): start = its first frame (for reports), warm = lead-in frames run
    but not counted. -> (Counter, examples[, states]); failure keys end in '!'."""
    from .replaytrace import trace
    c = Counter()
    examples = defaultdict(list)
    states = []
    run = Runner(patch)
    plane = bytearray(6144)
    st = {'anim': False, 'armed': False, 'last': None, 'isr': None, 'frame': 0}
    seen = Counter()
    base = {}
    pcs = set(TARGET) | {a + k for a, old, _, _ in SITES for k in range(1, len(old) // 2)} | set(COMPOSER) | set(WRITES)

    def fail(key, detail):
        if st['frame'] < warm:
            return
        c[key + '!'] += 1
        if len(examples[key]) < 5:
            examples[key].append(detail)

    def on_pc(pc, sim, frame, fetch):
        st['frame'] = frame
        if warm and frame >= warm and not base:
            base['c'] = Counter(c)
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
            addr = regs[6] << 8 | regs[7]
            if 0x4000 <= addr < 0x5800:
                own_write(plane, peek, addr, regs[4], regs[3], pass_on, st['anim'])
            c['composer writes'] += 1
            return
        if pc in COMPOSER:
            if pc == 0xE3F3 and st['last'] == 0xE3E4:
                pass
            elif not st['armed']:
                fail('composer entered from an unhooked caller', {'pc': pc, 'frame': start + frame, 'sp': regs[12]})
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
            if pc in (0xFF2A, 0xFF2B):
                fail('jump into a changed instruction', {'pc': pc, 'frame': start + frame})
                return
            fail('jump into a changed instruction', {'pc': pc, 'frame': start + frame})
            return
        st[key] = pc
        if pc in MODE:
            hl = regs[6] << 8 | regs[7]
            st['anim'] = bool(MODE[pc]) and peek((hl + 16) & 0xFFFF) != 0
            st['armed'] = True
        if pc in (0xE5BA, 0x7C3B):
            plane[:] = bytes(6144)
        if collect and seen[pc] < collect:
            seen[pc] += 1
            states.append((pc, regs, bytes(peek(a) for a in range(65536)), bytes(run.data)))
        ref, ref_w = run.original(mem, regs, pc)
        speed = run.model.nr[7]
        tick0 = run.tick
        if pc == 0xFF26:
            c['pace: updates with %s interrupts counted' % (tick0 if tick0 < 9 else '9+')] += 1
        got, got_w, n = run.hook(mem, regs, pc)
        if pc == 0xFF26:                            # each HALT modelled as the frame interrupt (h_pg6 counts it)
            c['pace: updates that waited %d frames' % run.halts] += 1
            if run.halts != max(0, PACE_K - tick0) * (regs[26] != 0):
                fail('pace wait', {'frame': start + frame, 'before': tick0, 'iff': regs[26], 'halts': run.halts})
        want_tick = 0 if pc == 0xFF26 else min(tick0 + 1, 255) if pc == TICK_ISR else tick0
        if run.tick != want_tick:
            fail('frame tick', {'pc': pc, 'frame': start + frame, 'before': tick0, 'after': run.tick})
        c['hook instructions'] += n
        d = _regs_differ(ref, got)
        if d:
            fail('registers differ', {'pc': pc, 'frame': start + frame, 'registers': d,
                                      'original': [ref[i] for i in d], 'patched': [got[i] for i in d]})
        sp = got[12]
        scratch = {a for a in got_w if sp - 64 <= a < sp and a not in ref_w}
        c['scratch bytes below SP'] += len(scratch)
        bad = sorted(a for a in set(got_w) | set(ref_w) if a not in scratch and got_w.get(a) != ref_w.get(a))
        if bad:
            fail('RAM writes differ', {'pc': pc, 'frame': start + frame, 'addresses': [hex(a) for a in bad[:8]]})
        m = run.model
        if m.nr.get(0x54) != 4:
            fail('MMU slot 4 not restored', {'pc': pc, 'frame': start + frame, 'value': m.nr.get(0x54)})
        if run.data[V_MAPPED - 0x8000]:
            fail('V_MAPPED left set', {'pc': pc, 'frame': start + frame})
        if run.unsafe:
            fail('interrupts on with slot 4 and V_MAPPED apart', {'pc': pc, 'frame': start + frame, 'at': run.unsafe})
        if m.nr[7] != SPEED_OUT.get(pc, speed):
            fail('speed not restored', {'pc': pc, 'frame': start + frame, 'value': m.nr[7], 'wanted': SPEED_OUT.get(pc, speed)})
        if not io_ok(pc, run.ref_ports.io, m.io):
            fail('game I/O differs', {'pc': pc, 'frame': start + frame, 'original': run.ref_ports.io[:4], 'hook': m.io[:4]})
        if run.view.bad:
            fail('hook memory map', {'pc': pc, 'frame': start + frame, 'what': run.view.bad[:4]})
        if pc in MODE and m.nr.get(0x7F) != int(st['anim']):
            fail('animate flag differs', {'pc': pc, 'frame': start + frame, 'value': m.nr.get(0x7F)})
        if pc == COMMIT:
            hook_plane = bytes(run.data[0:6144])
            if hook_plane != bytes(plane):
                diff = [i for i in range(6144) if hook_plane[i] != plane[i]]
                fail('owner plane differs', {'frame': start + frame, 'bytes': len(diff), 'first': [hex(0x4000 + i) for i in diff[:4]]})
                run.data[0:6144] = plane
            want = expected(plane, mem)
            got_layer, problems = shown(m)
            if got_layer != want or problems:
                dd = set(got_layer.items()) ^ set(want.items())
                fail('sprite layer differs', {'frame': start + frame, 'pixels': len(dd), 'sample': sorted(dd)[:4],
                                              'problems': problems[:3]})
            attr = peek(ROOM_ATTR)
            if got_layer and (m.palette.get(1), m.palette.get(2)) != palette_for(attr):
                fail('sprite palette differs', {'frame': start + frame, 'attr': hex(attr), 'palette': (m.palette.get(1), m.palette.get(2))})
            on = sum(1 for a in m.attrs if a[3] & 0x80)
            c['most sprites on show'] = max(c['most sprites on show'], on)
            c['sprite pixels compared'] += len(want)
            c['commits'] += 1
        c['hooks'] += 1
        c['hooks at 0x%04X' % pc] += 1
        c['R comparisons'] += 1
        if progress and c['hooks'] % 100000 == 0:
            progress('frame %d, %d hooks, %d failures' % (start + frame, c['hooks'], sum(v for k, v in c.items()
                                                                                       if k.endswith('!'))))

    c['frames'], error = trace(rzx_path, pcs, on_pc, stop)
    if error:
        st['frame'] = max(st['frame'], warm)
        fail('recording desynced', error)
    if warm:
        if not base:
            base['c'] = Counter(c)
        for k, v in base['c'].items():
            if not k.endswith('!') and k != 'most sprites on show':
                c[k] -= v
        c['frames'] = max(0, c['frames'] - warm)
    return (c, dict(examples), states) if collect else (c, dict(examples))


# ---------------------------------------------------------------------------------------------- unit tests

def _row_state(rng):
    """A random composer row-end state: (regs, mem 64K bytearray, animate)."""
    mem = bytearray(rng.getrandbits(8) for _ in range(65536))
    n = rng.choice((1, 1, 2, 3, 4, 5, 6, 8))
    mem[0xFFF3] = n
    mem[0xE487] = mem[0xE4BD] = rng.choice((0, 0x0D))
    mem[0xE4AD] = rng.choice((0, 0x2C))
    y = rng.randrange(192)
    x = rng.choice((rng.randrange(0, 32 - n), rng.randrange(32 - n, 32)))      # a third of rows run past column 31
    if rng.random() < 0.15:
        y = (y & 0xC7) | 0x38                       # the page's last character row: the low byte wraps to 0x00
    start = 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x
    sp = 0x6300                                     # the row start, pushed at 0xE45C, on top
    mem[sp:sp + 2] = start.to_bytes(2, 'little')
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[12], regs[13] = sp, 0                      # 13: SkoolKit's SP2 scratch
    regs[24] = 0xE4DA
    regs[25] = 0
    hl = (start & 0xFF00) | ((start + n) & 0xFF)    # the composer steps with INC L
    regs[6], regs[7] = hl >> 8, hl & 255
    for a, old, new in sites(load_profile_syms()):
        mem[a:a + len(old)] = old
    return regs, mem, rng.getrandbits(1)


def load_profile_syms():
    return {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}


def _row_model(regs, mem, animate, plane):
    """The row's owner bits from the composer rule (games/fairlight.md "Original renderer"): bytes start+k, index
    C - n + k, keep d8; the last byte (when (0xE4AD) = 0) at HL, index C, keep D. -> the cells it touched."""
    peek = mem.__getitem__
    sp = regs[12]
    start = mem[sp] | mem[sp + 1] << 8
    n = mem[0xFFF3] or 256
    cc = regs[3]
    cells = set()
    from .spritecells import line_of
    cell = lambda a: (line_of(a - 0x4000) >> 4) * 16 + ((a & 31) >> 1)
    for k in range(n):
        idx = (cc - n + k) & 255
        a = (start & 0xFF00) | ((start + k) & 0xFF)  # INC L: the low byte wraps within its page
        own_write(plane, peek, a, mem[0xD800 | idx], idx, mem[0xE487] == 0, animate)
        cells.add(cell(a))
    if mem[0xE4AD] == 0:
        a = regs[6] << 8 | regs[7]
        own_write(plane, peek, a, regs[4], cc, mem[0xE4BD] == 0, animate)
        cells.add(cell(a))
    return cells


def _row_case(p, regs, mem, animate, data=None):
    """One composer row through the original and the hook: -> (register differences, RAM differences, plane and
    marks as the model, runner)."""
    run = Runner(p, data)
    run.model.nr[0x7F] = animate
    plane = bytearray(run.data[0:6144])
    ref, ref_w = run.original(mem, regs, 0xE4DA)
    got, got_w, _ = run.hook(mem, regs, 0xE4DA)
    cells = _row_model(regs, mem, animate, plane)
    marks = {i for i in range(NCELLS) if run.data[DIRTY - 0x8000 + i]}
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    return _regs_differ(ref, got), bad, bytes(run.data[0:6144]) == bytes(plane) and marks == cells, run


def _commit_state(rng, cells, attr=None):
    """A data page with owner bits in the given cells (each marked), a screen, the commit site's registers:
    -> (regs, mem, data)."""
    data = bytearray(data_page())
    mem = bytearray(rng.getrandbits(8) for _ in range(65536))
    for a, old, _ in sites(load_profile_syms()):
        mem[a:a + len(old)] = old
    mem[ROOM_ATTR] = rng.getrandbits(8) if attr is None else attr
    for cell in cells:
        r, col = divmod(cell, 16)
        for line in range(16):
            y = r * 16 + line
            off = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col * 2
            data[off] = rng.getrandbits(8) | 1
            data[off + 1] = rng.getrandbits(8)
        data[DIRTY - 0x8000 + cell] = 1
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[12], regs[13], regs[24], regs[25] = 0x6300, 0, COMMIT, 0
    return regs, mem, data


def _commit_case(p, regs, mem, data, run=None):
    """The commit hook from that state -> (register differences, RAM differences, shown, wanted, problems, run)."""
    run = run or Runner(p, data)
    ref, ref_w = run.original(mem, regs, COMMIT)
    got, got_w, _ = run.hook(mem, regs, COMMIT)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    layer, problems = shown(run.model)
    return _regs_differ(ref, got), bad, layer, expected(bytes(run.data[0:6144]), mem), problems, run


def _broken(patch, sym, old, new):
    """The patch with the bytes at a symbol replaced (a negative control), in its alt ROM block."""
    broken = copy.copy(patch)
    a = patch.syms[sym]
    if a >= ROM_ORG:
        code = bytearray(patch.code)
        at = code.index(old, a - ROM_ORG)
        code[at:at + len(old)] = new
        broken.code = bytes(code)
        page = bytearray(patch.page)
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        broken.page = bytes(page)
    else:
        lo = bytearray(patch.lo)
        at = lo.index(old, a - LO_ORG)
        lo[at:at + len(old)] = new
        broken.lo = bytes(lo)
        low = bytearray(patch.low)
        low[LO_ORG:LO_ORG + len(lo)] = lo
        broken.low = bytes(low)
    return broken


def negative_controls(patch, c):
    """Broken builds the unit cases must catch. Adds '... detected' (or '... missed!') to the Counter c."""
    import random
    rows = [_row_state(random.Random(7 + k)) for k in range(40)]

    def row_caught(broken, animate=None):
        for r, m, an in rows:
            d, bad, ok, _ = _row_case(broken, r, m, an if animate is None else animate)
            if d or bad or not ok:
                return True
        return False

    def commit_caught(broken, ncells=12, twice=False):
        rng = random.Random(29)
        cells = rng.sample(range(NCELLS), ncells)
        regs, mem, data = _commit_state(rng, cells)
        d, bad, layer, want, problems, run = _commit_case(broken, regs, mem, data)
        if d or bad or layer != want or problems:
            return True
        if twice:                                   # the figures move away: every marked cell now empty
            for cell in cells:
                r, col = divmod(cell, 16)
                for line in range(16):
                    y = r * 16 + line
                    off = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col * 2
                    run.data[off] = run.data[off + 1] = 0
                run.data[DIRTY - 0x8000 + cell] = 1
            d, bad, layer, want, problems, _ = _commit_case(broken, regs, mem, None, run)
            return bool(d or bad or layer != want or problems)
        return False

    for what, sym, old, new, test in (
            ('animate flag ignored', 'obyte', bytes([0xD9, 0xA1, 0xD9]), bytes([0xD9, 0xA7, 0xD9]),
             lambda b: row_caught(b, 0)),                                  # EXX / AND C / EXX -> AND A
            ('pass switch ignored', 'obyte', bytes([0xD9, 0xA3, 0xD9]), bytes([0xD9, 0xA7, 0xD9]), row_caught),
            ('a wrapped row\'s last cells never marked', 'mark.neg_wrap', bytes([0x36, 0x01]), bytes([0x00, 0x00]),
             row_caught),                                                  # LD (HL),1 -> NOPs
            ('row R off by one', 'h_row', bytes([0xC6, 0xF8, 0xA8]), bytes([0xC6, 0xF9, 0xA8]),
             lambda b: any(15 in _row_case(b, r, m, an)[0] for r, m, an in rows[:4])),
            ('ink not masked by the owners', 'pattern.neg_ink', bytes([0xA2]), bytes([0x00]), commit_caught),
            ('a sprite never shown', 'show.neg_show', bytes([0xED, 0x79]), bytes([0x00, 0x00]), commit_caught),
            ('an old sprite never hidden', 'commit.neg_free', bytes([0xED, 0x92, 0x34]), bytes([0x00, 0x00, 0x00]),
             lambda b: commit_caught(b, twice=True)),
            ('V_MAPPED never set', 'dmap', bytes([0x32, V_MAPPED & 255, V_MAPPED >> 8]), bytes([0x00, 0x00, 0x00]),
             lambda b: any(_row_case(b, r[:26] + [1] + r[27:], m, an)[3].unsafe for r, m, an in rows[:6]))):
        broken = _broken(patch, sym, old, new)
        caught = test(broken)
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    pg = 'h_pg1'
    for what, old, new in (('paging port', bytes([0x01, 0xFD, 0x7F]), bytes([0x01, 0xFD, 0x13])),   # LD BC,0x13FD
                           ('paging R', bytes([0xC6, 0xF5]), bytes([0xC6, 0xF6]))):               # RLEAVE -11 -> -10
        broken = _broken(patch, pg, old, new)
        d, _, iok = _pg_case(broken, 0x7C18, *_pg_state(random.Random(11), 0x7C18))
        caught = not iok if what == 'paging port' else 15 in d
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    for what, sym, old, new, pc, iff, tick in (
            ('pace count not zeroed', 'h_pace', bytes([0xAF, 0x32, TICK & 255, TICK >> 8]), bytes([0xAF, 0x00, 0x00, 0x00]),
             0xFF26, 1, PACE_K),                                    # XOR A / LD (TICK),A -> NOPs
            ('pace speed', 'h_pace', bytes([0xED, 0x91, 0x07, 0x03]), bytes([0xED, 0x91, 0x07, 0x02]),
             0xFF26, 0, 0),                                         # NEXTREG 7,3 -> 7,2
            ('sound speed', 'h_snd', bytes([0xED, 0x91, 0x07, 0x00]), bytes([0xED, 0x91, 0x07, 0x03]),
             0xC049, 1, 0),                                         # NEXTREG 7,0 -> 7,3
            ('pace no wait', 'h_pace', bytes([0x76, 0x10]), bytes([0x00, 0x10]),
             0xFF26, 1, 0)):                                        # HALT -> NOP
        broken = _broken(patch, sym, old, new)
        _, _, t, nr7, halts, _ = _pace_case(broken, pc, iff, tick, 0, random.Random(13))
        caught = (t != 0 if what == 'pace count not zeroed' else halts != PACE_K if what == 'pace no wait'
                  else nr7 != SPEED_OUT[pc])
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1


def unit_tests(patch, states, neg=True):
    """- random composer rows (masks, widths, edge byte on / off, pass on / off, animate or not): the row hook's owner
      plane and marks against the row model, its registers (R at every refresh phase) and RAM against the original's;
    - commits from random marked cells (1 to 30, a full pool at 70, more than NPEND at 90): the sprite layer against
      the plane and the screen (a full pool: the rest of the cells shown by the screen alone, no wrong pixel), the
      palette against the room's attribute; then every figure gone: no sprite left; the room clear hides them all;
    - the collected replay states at every caller speed, IFF and refresh phase: the ABI (registers, speed, slot 4,
      I/O, slot 4 and V_MAPPED together whenever interrupts are on);
    - paging and pace cases; negative controls (broken builds) must fail.
    -> Counter, failure keys ending in '!'."""
    import random
    c = Counter()
    rng = random.Random(1985)
    for i in range(300):
        regs, mem, animate = _row_state(rng)
        regs[15] = rng.choice((0, 1, 126, 127, 128, 129, 254, 255, rng.getrandbits(8)))
        d, bad, ok, run = _row_case(patch, regs, mem, animate)
        if d:
            c['row registers differ!'] += 1
        if bad:
            c['row RAM differs!'] += 1
        if not ok:
            c['row plane or marks differ!'] += 1
        if run.model.io or run.view.bad or run.unsafe or run.model.nr.get(0x54) != 4:
            c['row ports / map / interrupt safety!'] += 1
        c['random rows'] += 1
    for n in (1, 3, 8, 16, 30, 70, 90):
        for attr in (0x38, 0x47, 0x0E):
            regs, mem, data = _commit_state(rng, rng.sample(range(NCELLS), n), attr)
            d, bad, layer, want, problems, run = _commit_case(patch, regs, mem, data)
            if d or bad:
                c['commit registers or RAM differ!'] += 1
            if problems:
                c['commit sprite problems!'] += 1
            if n <= NSPR and n <= NPEND:
                if layer != want:
                    c['commit sprite layer differs!'] += 1
            elif any(want.get(k) != v for k, v in layer.items()):
                c['commit shows a wrong pixel with the pool full!'] += 1
            if layer and (run.model.palette.get(1), run.model.palette.get(2)) != palette_for(attr):
                c['commit palette differs!'] += 1
            for i in range(6144):                       # the figures gone: no sprite may stay
                if run.data[i]:
                    run.data[i] = 0
            for i in range(NCELLS):
                run.data[DIRTY - 0x8000 + i] = 1
            d, bad, layer, want, problems, run = _commit_case(patch, regs, mem, None, run)
            if layer:
                c['a sprite left when its cell emptied!'] += 1
            c['commit cases'] += 1
            regs2 = list(regs)
            regs2[24] = 0xE5BA                          # the room clear after sprites were shown
            run.data[0] = 0xFF
            ref, _ = run.original(mem, regs2, 0xE5BA)
            got, _, _ = run.hook(mem, regs2, 0xE5BA)
            if shown(run.model)[0] or any(run.data[0:6144]) or run.data[V_NFREE - 0x8000] != NSPR:
                c['room clear leaves sprites, owners or used sprites!'] += 1
            c['room clear cases'] += 1
    for pc, regs, mem, data in states:
        for speed in range(4):
            for iff in (0, 1):
                for refresh in (0, 1, 126, 127, 128, 129, 254, 255):
                    rr = list(regs)
                    rr[15], rr[26] = refresh, iff
                    run = Runner(patch, data)
                    run.model.nr[7] = speed
                    if pc == 0xFF26:
                        run.tick = PACE_K
                    ref, ref_w = run.original(mem, rr, pc)
                    got, got_w, _ = run.hook(mem, rr, pc)
                    if _regs_differ(ref, got):
                        c['ABI registers differ!'] += 1
                    sp = got[12]
                    if any(not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a) for a in set(got_w) | set(ref_w)):
                        c['ABI RAM differs!'] += 1
                    m = run.model
                    if (m.nr[7] != SPEED_OUT.get(pc, speed) or m.nr.get(0x54) != 4 or run.view.bad or run.unsafe or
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
    if not patch.paging_only:
        c.update(menu_tests(patch, states, neg))
        c.update(intro_tests())
    if neg:
        negative_controls(patch, c)
    return c


def intro_tests():
    """The intro pages' sub-script: the sprite build ends it at its first byte (SKIP_INTRO), the plain build keeps the
    game's; a snapshot whose byte there is not the game's is refused. -> Counter"""
    c = Counter()
    bank, at, old, new = SKIP_INTRO
    for plain, want in ((False, new), (True, old)):
        snap = _intro_snap(old)
        FairlightPatch(paging_only=plain).apply(snap)
        if snap.banks[bank][at] != want:
            c['intro byte in the %s build!' % ('plain' if plain else 'sprite')] += 1
        c['intro skip cases'] += 1
    snap = _intro_snap(old ^ 0x55)
    try:
        FairlightPatch().apply(snap)
        c['intro byte not checked!'] += 1
    except ValueError:
        c['intro byte checked'] += 1
    return c


def _intro_snap(intro_byte):
    """A stand-in 128K snapshot carrying every site's original bytes and the intro sub-script's first byte."""
    from types import SimpleNamespace
    banks = {k: bytearray(16384) for k in range(8)}
    for a, old, _ in sites(load_profile_syms()):
        b = banks[0 if a >= 0xC000 else 2 if a >= 0x8000 else 5]
        b[a & 0x3FFF:(a & 0x3FFF) + len(old)] = old
    banks[SKIP_INTRO[0]][SKIP_INTRO[1]] = intro_byte
    return SimpleNamespace(is128=True, port7ffd=0x10, banks={k: bytes(v) for k, v in banks.items()})


MENU_SCRIPT = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('5',), (), ('enter',))


def _menu_case(patch, regs, mem, data, script):
    """h_commit from one state with no key and with the keyboard script: -> (registers no key, registers menu,
    effective RAM differences outside the trainers and the dead stack, the trainers' bytes after, run no key, run
    menu)."""
    from . import pausemenu
    runs = []
    for keys in (None, script):
        run = Runner(patch, data)
        run.model.ay[8:11] = b'\x0f\x0c\x0a'
        if keys:
            run.model.keyboard = pausemenu.keyboard(keys, hold=96)
        got, w, _ = run.hook(mem, regs, COMMIT, limit=40000000)
        runs.append((got, w, run))
    (r0, w0, run0), (r1, w1, run1) = runs
    tr = {a for _, a, _, _ in TRAINERS}
    sp = r0[12]
    diff = sorted(a for a in set(w0) | set(w1) if a not in tr and not sp - 64 <= a < sp
                  and w0.get(a, mem[a]) != w1.get(a, mem[a]))
    after = [w1.get(a, mem[a]) for _, a, _, _ in TRAINERS]
    return r0, r1, diff, after, run0, run1


def menu_tests(patch, states, neg=True):
    """The in-game menu at the update's end (h_commit), from replay states there (and random ones): with G and H held
    it opens; Options; 3, 4 and 5 switch the three trainers on; ENTER resumes. Against the same hook with no key: the
    same registers and R, the same RAM but the trainers' bytes (the screen, the borrowed 0xBEF0 and the game's stack
    back), the AY's volumes silenced and put back, the MMU, the display registers and the sprite layer back, slot 4
    page 4. The same script again switches them off. The control: a hook that never calls the menu is caught. ->
    Counter"""
    import random
    c = Counter()
    rng = random.Random(41)
    cases = [(r, m, d) for pc, r, m, d in states if pc == COMMIT][:2]
    for k in range(2):
        cases.append(_commit_state(rng, rng.sample(range(NCELLS), 6), 0x47))
    want_on = [v for _, _, v, _ in TRAINERS]
    for regs, mem, data in cases:
        mem = bytearray(mem)
        for _, a, _, orig in TRAINERS:
            mem[a] = orig
        r0, r1, diff, after, run0, run1 = _menu_case(patch, regs, mem, data, MENU_SCRIPT)
        name = 'in-game menu'
        if _regs_differ(r0, r1):
            c[name + ': registers or R differ from the hook with no key!'] += 1
        if after != want_on:
            c[name + ': the trainers were not switched on!'] += 1
        if diff:
            c[name + ': RAM differs!'] += 1
        m0, m1 = run0.model, run1.model
        if bytes(m1.ay[8:11]) != b'\x0f\x0c\x0a' or not any(p == 0xBFFD and v == 0 for p, v in m1.io):
            c[name + ': the AY\'s volumes not silenced or not put back!'] += 1
        if any(m1.nr.get(r) != m0.nr.get(r) for r in (0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57, 0x15, 0x68,
                                                         0x69, 0x6B, 0x07)):
            c[name + ': MMU, speed or display registers not restored!'] += 1
        if shown(m1)[0] != shown(m0)[0]:
            c[name + ': the sprite layer differs after the menu!'] += 1
        if run1.view.bad or run1.unsafe:
            c[name + ': memory map or interrupt safety!'] += 1
        on = bytearray(mem)
        for _, a, v, _ in TRAINERS:
            on[a] = v
        _, _, _, after2, _, _ = _menu_case(patch, regs, on, data, MENU_SCRIPT)
        if after2 != [v for _, _, _, v in TRAINERS]:
            c[name + ': the trainers were not switched back off!'] += 1
        c[name + ': opened, three trainers on and off, resumed: cases'] += 1
    if neg and cases:
        regs, mem, data = cases[-1]
        mem = bytearray(mem)
        for _, a, _, orig in TRAINERS:
            mem[a] = orig
        broken = _broken(patch, 'h_commit.neg_pz', bytes([0xCD]), bytes([0x21]))     # CALL pz_enter -> LD HL,nn
        after = _menu_case(broken, regs, mem, data, MENU_SCRIPT)[3]
        c['in-game menu never called negative detected' if after != want_on else
          'in-game menu never called negative missed!'] += 1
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
    run.tick = tick
    ref, ref_w = run.original(mem, regs, pc)
    got, got_w, n = run.hook(mem, regs, pc)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    m = run.model
    ok = m.nr.get(0x54) == 4 and not run.view.bad and io_ok(pc, run.ref_ports.io, m.io)
    return _regs_differ(ref, got), bad, run.tick, m.nr[7], run.halts, ok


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


# ---------------------------------------------------------------------------------------------- the .nxc
# The release tapes a player may have that load to the recording's start state (each tried with nxc.add_target: it
# gives every build byte for byte; probes/tapes.py in the work folder): (file name, SHA-256). Two releases, each under
# two names in the collections. Refused (other loaders or the 48K version: 26,745 to 69,756 start bytes not on them):
# the ABC Soft and Micro Selection re-releases, the Alkatraz and Matasoft tapes, the 48K and 48K-128K dumps.
TAPES = (('Fairlight - A Prelude (1985)(The Edge Software)(128K).Tap',
          '16cbd5d7f2812e4fe661f1bad89c6ee73ba45a3e8e91a642cd3ac024a726f421'),
         ('Fairlight - A Prelude - The Light Revealed (1985)(Edge, The)(128K).tap',
          '16cbd5d7f2812e4fe661f1bad89c6ee73ba45a3e8e91a642cd3ac024a726f421'),
         ('Fairlight - A Prelude (1985)(The Edge Software)(128k)[a].tzx',
          '50c291941833a86ca633e2e3f4e44e91c08ed786ce13967aadc1eed95d8aec91'),
         ('Fairlight - A Prelude - The Light Revealed (1985)(Edge, The)(128K)[h].tzx',
          '50c291941833a86ca633e2e3f4e44e91c08ed786ce13967aadc1eed95d8aec91'))
TAPE_RESIDUAL = 0x800                   # not-address: the start state's bytes no tape block holds, at most (1,423 measured)
LOADING = '5915fe081946d698d30ac9a86a0ccb2aa6f15eb1f1266908df52e7da1d59111a'   # the loading picture as the tapes hold it
TESTED = ('Verified against its recording (the whole replay identical: every hook, the owner plane and the sprite '
          'layer); started in OverSpec through the NXC menu; not yet played on a ZX Spectrum Next.')
NOTES = ('A new game starts straight from the title (no intro pages). G and H together in play: the in-game menu (resume; Options: Infinite energy, No weight limit and No locked '
         'doors on and off). The moving characters are hardware sprites in the room\'s own colours, in front of the '
         'unchanged screen: the look as released, without the slowdown.')


def _poke_at(ad):
    """A trainer's address -> (bank, offset): bank 0 at 0xC000 (the 128K release's .pok, bank 0)."""
    return 0, ad - 0xC000


def _loading(tape, nxc):
    """-> the offset in the tape file of the loading picture (the 6,912 bytes after its screen block's flag), or None."""
    for at, n in nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap')):
        if n == 6914 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING:
            return at + 1
    return None


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot (the trainers from GAME.pok), then each trainer checked against
    the game's code and every build (it changes only its own byte), INF1 tested / hardware / notes, and every release
    tape of TAPES found beside --tape or beside the snapshot as one more file it accepts, each checked to give the
    build and every trainer's build byte for byte."""
    import hashlib
    from . import nxc, nxcout
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    from . import z80tonex as zt
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    snap = zt.Z80Snapshot(str(z80))
    for tname, ad, on, off in TRAINERS:
        b, at = _poke_at(ad)
        if snap.banks[b][at] != off:
            raise ValueError('%s: the game\'s byte at %04X is not the one the trainer replaces' % (tname, ad))
    f = dst.read_bytes()
    got = {n.lower(): n for _flags, n, _p in nxc.trainers(f)}
    if sorted(got) != sorted(t[0].lower() for t in TRAINERS):
        raise ValueError('the .nxc\'s trainers are %s, not this engine\'s' % sorted(got))
    f = nxc.set_field(f, game, 'cheats_source', 'the archive POKEs for the 128K release, each checked against the '
                                                  'game\'s code and seen running in the recording')
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'tested', TESTED)
    f = nxc.set_field(f, game, 'notes', NOTES)
    f = nxc.set_field(f, game, 'main_line', 'none')   # one colour a room: the sprite build is the game; no on/off line

    def check(src, label):
        if nxc.apply(f, game=src) != want:
            raise ValueError('applied to %s the .nxc does not give the build' % label)
        for tname, ad, on, off in TRAINERS:
            exp = {k: bytearray(v) for k, v in nxc.nex_banks(want).items()}
            b, at = _poke_at(ad)
            if exp[b][at] != off:
                raise ValueError('%s: the build\'s byte at %04X is not the game\'s' % (tname, ad))
            exp[b][at] = on
            if {k: bytes(v) for k, v in exp.items()} != nxc.nex_banks(nxc.apply(f, game=src, chosen=(got[tname.lower()],))):
                raise ValueError('applied to %s the trainer %s changes more than its own byte' % (label, tname))
    check(game, 'the start snapshot')
    sha = lambda b: hashlib.sha256(b).hexdigest()
    known = {}
    for n, h in TAPES:
        known.setdefault(h, n)
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    found = []
    for t in given:
        if sha(t.read_bytes()) not in known:
            raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/fairlight.py)' % t.name)
        found.append((t, t.read_bytes()))
    folders = {t.parent for t in given} or {Path(z80).parent, Path(z80).parent / 'tapes'}
    for folder in sorted(folders):
        for tname, h in TAPES:
            t = folder / tname
            if t.is_file():
                data = t.read_bytes()
                if sha(data) == h and all(data != d for _p, d in found):
                    found.append((t, data))
    for _path, data in found:
        tname = known[sha(data)]
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title='Fairlight'), TAPE_RESIDUAL)
        check(data, tname)
    check(game, 'the start snapshot')
    dst.write_bytes(f)
    say('            trainers: %s (off unless chosen; each changes only its own byte, checked in every build)'
        % ', '.join(sorted(got.values())))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['loading-screens'],
                description='The tape\'s loading picture: its 6,912-byte screen block (byte %d of %s). The build starts '
                            'in play and does not show it. Mapped for export from the player\'s tape; preview only.'
                            % (at, known[sha(first)]),
                source='nexclash/fairlight.py: LOADING', verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='loading-screens', access='preview',
                                               file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}),
                                               spans=[])})
        say('            also accepts %d tape(s): %s; each gives the build and every trainer\'s build byte for byte (%d '
            'bytes in all)' % (len(found), ', '.join(known[sha(d)] for _p, d in found), len(f)))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside '
            'the snapshot')
    return str(dst)


# ---------------------------------------------------------------------------------------------- the recipe
# Every graphic the object pass draws (0xEE8D: IX+2 width in pixels, IX+3 height, IX+4/5 the pointer), from the whole
# recording (probes/graphics.py in the work folder): (address, width, height, drawn for an object with a behaviour,
# byte 16 != 0, when first seen). Each is a picture of width x height (a bit a pixel, rows top to bottom) followed by
# its mask of the same size (a set bit keeps the background), packed back to back from 0x5B00 to 0xA8FB; the object
# type tables (0xB734, 11 bytes an entry, and 0xB9AA, 9 bytes) point at the first frame of each, and none points
# anywhere else. The two short runs between them (36 bytes at 0x8736, 96 at 0x9E68) are referenced by nothing and are
# not pictures at any width. The start-up (0xC48C) copies 0x686 bytes from 0xA924 to 0x5B00 (the printer buffer: the
# first 19 graphics) and the type tables from 0xD2F0 to 0xB734: in the build's start image those 19 are at 0xA924 on.
GRAPHICS = (
    (0x5B00, 8, 8, 1), (0x5B10, 8, 8, 1), (0x5B20, 8, 8, 1), (0x5B30, 16, 23, 1), (0x5B8C, 16, 23, 1),
    (0x5BE8, 16, 23, 1), (0x5C44, 8, 16, 1), (0x5C64, 8, 16, 1), (0x5C84, 24, 24, 1), (0x5D14, 24, 24, 1),
    (0x5DA4, 24, 24, 1), (0x5E34, 24, 14, 1), (0x5E88, 16, 32, 1), (0x5F08, 16, 32, 1), (0x5F88, 48, 21, 0),
    (0x6084, 16, 32, 1), (0x6104, 16, 10, 1), (0x612C, 16, 10, 1), (0x6154, 16, 10, 1), (0x7D00, 40, 34, 1),
    (0x7E54, 16, 13, 1), (0x7E88, 24, 21, 1), (0x7F06, 24, 14, 1), (0x7F5A, 32, 24, 0), (0x801A, 24, 20, 0),
    (0x8092, 16, 17, 0), (0x80D6, 16, 10, 1), (0x80FE, 16, 9, 1), (0x8122, 16, 10, 1), (0x814A, 24, 13, 1),
    (0x8198, 24, 29, 1), (0x8246, 16, 16, 1), (0x8286, 16, 5, 1), (0x829A, 16, 10, 1), (0x82C2, 24, 26, 1),
    (0x835E, 24, 41, 0), (0x8454, 24, 21, 1), (0x84D2, 40, 18, 0), (0x8586, 24, 24, 0), (0x8616, 24, 24, 0),
    (0x86A6, 24, 24, 0), (0x875A, 24, 17, 0), (0x87C0, 24, 8, 1), (0x87F0, 16, 24, 0), (0x8850, 40, 26, 1),
    (0x8954, 24, 51, 1), (0x8A86, 24, 51, 1), (0x8BB8, 24, 38, 1), (0x8C9C, 24, 38, 1), (0x8D80, 24, 38, 1),
    (0x8E64, 24, 38, 1), (0x8F48, 24, 38, 1), (0x902C, 24, 38, 1), (0x9110, 24, 31, 1), (0x91CA, 24, 31, 1),
    (0x9284, 24, 31, 1), (0x933E, 24, 31, 1), (0x93F8, 24, 31, 1), (0x94B2, 24, 31, 1), (0x956C, 24, 31, 1),
    (0x9626, 24, 31, 1), (0x96E0, 24, 31, 1), (0x979A, 24, 31, 1), (0x9854, 24, 31, 1), (0x990E, 24, 31, 1),
    (0x99C8, 24, 31, 1), (0x9A82, 24, 31, 1), (0x9B3C, 16, 23, 1), (0x9B98, 8, 24, 0), (0x9BC8, 8, 24, 0),
    (0x9BF8, 40, 24, 1), (0x9CE8, 24, 24, 0), (0x9D78, 40, 24, 0), (0x9EC8, 8, 32, 0), (0x9F08, 16, 13, 1),
    (0x9F3C, 24, 26, 1), (0x9FD8, 24, 26, 1), (0xA074, 24, 26, 1), (0xA110, 24, 26, 1), (0xA1AC, 24, 26, 1),
    (0xA248, 24, 26, 1), (0xA2E4, 24, 26, 1), (0xA380, 24, 26, 1), (0xA41C, 24, 26, 1), (0xA4B8, 24, 26, 1),
    (0xA554, 24, 26, 1), (0xA5F0, 24, 26, 1), (0xA68C, 24, 26, 1), (0xA728, 24, 26, 1), (0xA7C4, 24, 26, 1),
    (0xA860, 24, 26, 1),
)
ROOMS_AT, ROOMS = 0x68B0, 91            # the room table (bank 5): length-prefixed records, room n the n-th (0xE55F)
LOW_COPY = (0x5B00, 0xA924, 0x686)      # the start-up's copy (0xC48C): run-time address, stored address, length
FILLS_AT, FILLS = 0xE0A4, 26            # room item 0xE6 + k flood-fills an area with pattern k (8 x 32, bank 0), to 0xE3E3


def stored(addr):
    """Where a graphic's bytes are in the build's start image (before the start-up's copy)."""
    run, src, n = LOW_COPY
    return src + addr - run if run <= addr < run + n else addr


def _spans(addr, n):
    """Spans of n bytes from addr in 0x4000-0xBFFF: bank 5 below 0x8000, bank 2 above."""
    out = []
    while n:
        bank, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000)
        k = min(n, base + 0x4000 - addr)
        out.append(dict(bank=bank, offset=addr - base, length=k))
        addr, n = addr + k, n - k
    return out


def room_records(bank5):
    """The ROOMS room records from the table: [(address, length, colour)]; each must end with 0xE5."""
    out, a = [], ROOMS_AT
    for _ in range(ROOMS):
        n = bank5[a - 0x4000] | bank5[a - 0x3FFF] << 8
        if n < 4 or bank5[a - 0x4000 + n - 1] != 0xE5:
            raise ValueError('room table: the record at %04X does not end with 0xE5' % a)
        out.append((a, n, bank5[a - 0x4000 + 2]))
        a += n
    return out


def features(snap):
    """a.nxcr_features: where the game's graphics, rooms and colours are in the build's banks, read from this
    snapshot. Everything is access 'preview': nothing has been put through the Workbench for this game."""
    src = 'nexclash/fairlight.py: features'
    figs, objs = {}, {}
    for addr, w, h, animate in GRAPHICS:
        (figs if animate else objs)['graphic-%04x' % addr] = dict(
            label='Graphic %04X, %d x %d' % (addr, w, h), kind='sprites',
            access='preview', file='graphic-%04x.png' % addr, codec='nxcr.mono@1', params=dict(width=w, height=2 * h),
            spans=_spans(stored(addr), 2 * (w // 8) * h),
            notes='The picture (the top %d lines) then its mask (the bottom %d): a set mask bit keeps what is behind. The '
                  'game draws it at any pixel and mirrors it for the other facing.%s' % (
                      h, h, ' Stored at %04X; the start-up copies it to %04X, where the game draws it from.'
                      % (stored(addr), addr) if stored(addr) != addr else ''))
    rooms = room_records(bytes(snap.banks[5]))
    end = rooms[-1][0] + rooms[-1][1]
    colours = Counter(c for _, _, c in rooms)
    return {
        'pause-menu': dict(label='In-game menu', binding='base', effect='input',
                           description='G and H together in play: the shared NexClash menu. ENTER resumes; Options switches '
                                       'Infinite energy, No weight limit and No locked doors on and off in the running game.',
                           source='asm/pause; asm/fairlight_hooks.asm',
                           verification='Open it in play, switch each trainer on and off, resume.'),
        'figures': dict(label='Characters and objects that act', binding='base', effect='display',
                        categories=['sprites', 'animations', 'masks'],
                        description='%d graphics drawn for objects with a behaviour (record byte 16 not 0): the player, the '
                                    'guards and the other creatures in every frame, the doors, and the things that can be '
                                    'pushed or carried. The build shows these objects as hardware sprites in front of the '
                                    'unchanged screen, in the room\'s ink and paper.' % len(figs), source=src,
                        verification='Export a sheet and compare it with the figures in play; preview only.', mapped=figs),
        'objects': dict(label='Fixed furniture', binding='base', effect='display', categories=['sprites', 'masks'],
                        description='%d graphics drawn for objects without a behaviour: furniture and fittings that never '
                                    'move. They stay on the screen as the game draws them.' % len(objs), source=src,
                        verification='Export a sheet and compare it with a room in play; preview only.', mapped=objs),
        'rooms': dict(label='Rooms and their colours', binding='base', effect='display', categories=['maps', 'playfields'],
                      description='The %d rooms, one record each in a table in bank 5 from offset 0x%04X (%d bytes): a '
                                  'two-byte length, the room\'s colour (one attribute for the whole room: the game copies it '
                                  'to 0xFF8E and fills the play area\'s attributes with it), then the room\'s items up to '
                                  'a 0xE5: wall and arch lines (codes below 0xC0: the walls are drawn as isometric lines, '
                                  'no bitmap), objects placed from the type tables (the graphics above), exits. Room n is '
                                  'the n-th record. Colours in use: %s. Not mapped: no codec for the room table yet; the '
                                  'colour byte of room n is its record\'s third byte.'
                                  % (ROOMS, ROOMS_AT - 0x4000, end - ROOMS_AT,
                                     ', '.join('%02X (%d room%s)' % (c, n, 's' if n > 1 else '') for c, n in sorted(colours.items()))),
                      source=src, verification='Walk the table: every record ends with 0xE5; compare a room\'s colour '
                                               'with the room in play (the recording: 47 rooms, numbers 1 to 69, each '
                                               'coloured as its record says).'),
        'fills': dict(label='Floor and wall fill patterns', binding='base', effect='display', categories=['tiles', 'playfields'],
                      description='The %d patterns the rooms\' floors and wall faces are filled with: a room item 0xE6 + k '
                                  'flood-fills the area under the pen with pattern k (0xE6EF / 0xE71F), repeated over it. '
                                  'Each is 8 x 32 pixels, a byte a row. The last two are empty.' % FILLS, source=src,
                      verification='Export the sheet and compare a floor in play; preview only.',
                      mapped={'fill-patterns': dict(label='Fill patterns, %d of 8 x 32' % FILLS, kind='tiles',
                                                    access='preview', file='fill-patterns.png', codec='nxcr.mono@1',
                                                    params=dict(width=8, height=32 * FILLS),
                                                    spans=[dict(bank=0, offset=FILLS_AT - 0xC000, length=32 * FILLS)],
                                                    notes='Pattern k is lines 32k to 32k + 31; room item 0xE6 + k uses it.')}),
        'title': dict(label='Title picture', binding='base', effect='display', categories=['title'],
                      description='The title screen: a Spectrum screen (6,912 bytes, the ULA\'s own layout and attributes) at '
                                  'bank 4 offset 0, copied to the screen by 0x7C39 whenever the title shows. Not the same '
                                  'picture as the tape\'s loading screen. Not mapped: no codec yet for a screen kept in a '
                                  'bank.', source=src, verification='Compare it with the title in play.'),
        'hud': dict(label='Life and carried item', binding='base', effect='display', categories=['hud', 'inventory', 'fonts'],
                    description='Bottom left of the play screen: LIFE and its number in the Spectrum ROM\'s own font (the '
                                'game reads its glyphs at 0x3D00-0x3FFF; the build keeps that ROM), and the carried '
                                'item\'s picture (one of the graphics above), drawn by the game\'s composer (0xECA0, 0xEC3F, '
                                '0xEC72). Nothing of its own to map.', source=src,
                    verification='Compare the corner with the game in play.'),
        'music': dict(label='128K music', binding='base', effect='audio', categories=['music'],
                      description='The AY player and its data: bank 3 from offset 0 (code at 0xC000 with bank 3 paged) to '
                                  'offset 0x996, called every frame by the interrupt handler (0xB70D). Not mapped: no codec '
                                  'for this player yet.', source=src, verification='Listen to the title and play.'),
    }


# ---------------------------------------------------------------------------------------------- auto

def auto(a, z80, name, out, say):
    """Plain build (the original, its paging writes sent to 0x7FFD) and the sprite build, boot checks, the
    differential verify on each `a.rzx` (`a.quick` = frames; the whole recording in chunks side by side,
    nexclash/chunkverify.py), unit tests with the negative controls. -> True on PASS."""
    from . import z80tonex as zt
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for key, value in dict(publisher=PUBLISHER, title='Fairlight').items():
        if not getattr(a, key, None):
            setattr(a, key, value)
    say('Game      : %s' % name)
    say('Engine    : fairlight (the moving characters as hardware sprites in front of the unchanged screen; G+H: the '
        'in-game menu with three trainers; no intro pages at a new game)')
    a.tape_packager = package
    a.nxcr_features = features(zt.Z80Snapshot(str(z80)))
    ok = True
    patch = None
    for label, suffix, plain in (('Plain', '', True), ('Sprites', '_sprites', False)):
        nex = out / (name + suffix + '.nex')
        patch = FairlightPatch(paging_only=plain)
        zt.convert(str(z80), str(nex), quiet=True, patch=patch, keep_printer_buffer=True)
        bad = boot_check(nex, z80, patch)
        ok &= not bad
        say('%-10s: %s %s boot %s' % (label, nex.name, hashlib.md5(nex.read_bytes()).hexdigest(),
                                      'OK' if not bad else str(bad[:3])))
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=name + '_sprites.nex', plain=name + '.nex',
                                                                colours={}), indent=1) + chr(10))
    say('Recipe    : %d features, %d mapped assets' % (len(a.nxcr_features), sum(len(f.get('mapped', {}))
                                                                              for f in a.nxcr_features.values())))
    states = []
    for rec in list(getattr(a, 'rzx', None) or []):
        quick = getattr(a, 'quick', None)
        if quick and quick < 20000:
            c, ex, st = verify(patch, rec, stop=quick, collect=2, progress=lambda s: say('Progress  : ' + s))
        else:
            from . import chunkverify
            c, ex, st = chunkverify.run(verify, patch, rec, stop=quick, collect=2, maxkeys=('most sprites on show',))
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

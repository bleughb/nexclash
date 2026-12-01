"""Cisco Heat (Image Works 1991, 128K): the smooth engine (games/cisco_heat.md).

The original draws about 6 frames a second (one race update = 4..12 frames). This engine runs the real update
unchanged at 28 MHz, keeps the original's pace (each update lasts as long as it did: P = 7.24 D + 1.87 frames,
D its 28 MHz time) and fills the rest of that time with in-between frames on a 25 fps cadence: the next update run
ahead with a fraction of its forward step, presented, then every byte it wrote put back (asm/cisco_heat_hooks.asm).
The tape stages load from Next pages.

Inputs beside the snapshot: the stage snapshots, .z80 or .rzx under any name (the user's CiscoHeat1-5 and
CiscoHeatEnd recordings): each was taken at the STOP TAPE wait after its stage's load and holds the unpacked
block in bank 1; they are found by content (STAGE_MD5). Nothing of the game is in this repository.

Evidence (verify / unit_tests):
  V1 the real update: the patched update (smooth frames off) against the original 0x8AFE from the same state,
     interrupts delivered at the same game instruction in both (the patched run decides where), the LD A,R
     random reads supplied (R_SITES; R itself is the documented exception: games/cisco_heat.md "R").
     Exact: registers CMP, all RAM but hook RAM and the dead stack, port writes.
  V2 the in-between frames: smooth on against smooth off, same start line, interrupts by the line clock.
     Exact on all RAM but the display (screens, back buffer, 0x5B8B/0x5B8C), hook RAM, bank 6; the ISR's
     sound port writes identical.
"""
import collections
import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path

from . import z80tonex as zt, hooklib

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / 'docs' / 'profiles'
PUBLISHER = 'Image Works, 1991'
STAGE_KEYS = '12345X'
LOAD_SCREEN = 'cisco_heat_loading.scr'        # the tape's cisco$ block (6,912 bytes), beside the snapshot
LOAD_MD5 = 'dcada32d9b00f736b583beae1cc4760d'
START_DELAY = 0                                # NEX header byte 133 (boot_wait holds the screen: 4 s or a key)
SCR_PAGE = 27                                  # asm SCR_PAGE: the snapshot's display bytes in a loading screen build
STAGE_PAGES = (16, 17, 18, 19, 22, 23)       # asm STAGE_PAGE0.. (bank 10 = pages 20/21 is the stub's)
STAGE_MD5 = {'1': 'dbe4ab364061deaf540cfd7e37ad3a63', '2': '4d9eda09cd622f457b83fa7a532bee16',     # header + block
             '3': '61f5d23e7c806680914df41d37c43b8f', '4': 'e131dc4ddd4fcec0ca64b96751a65667',
             '5': '7103c3459413b7afbbde57f2639af50f', 'X': '69b7b0505f354fff006e2cac035131ab'}
TAIL_ADDR = 0x7C80                             # hook RAM area (0x7B00-0x7D7C, never used by the game)
HOOK_RAM = (0x7B00, 0x7D7D)
V = 0x7B00
V_EN, V_DMA, DMA_LEN = V + 2, V + 208, 15
V_CAD = V + 0x148                              # asm v_cad: spec frame cadence, 1 (up to 50 a second) or 2 (25)
V_FAST = V + 0x144                             # asm v_fast: the fast paths (copy by zxnDMA, sprite rows)
V_CAR = 0x7CD8                                 # asm CAR: c_on (the player's car as sprites, Patch.fast), then its state
DMA_CYCLES = 6                                 # model: 28 MHz cycles a DMA byte (3 + 3 after reset; docs/DDMA.md)
G_STAGE, G_HDR = 0x8E4C, 0x851C
R_SITES = (0x98AC, 0xA468)                     # the only LD A,R in the game
CMP = tuple(i for i in hooklib.CMP_R if i != 15)
FRAME = 228 * 311                              # 128K frame, T at 3.5 MHz
FAST = 7.17     # 28 MHz against 3.5: 8 T a T less one per memory read (the recordings' median, games/cisco_heat.md)
SCREENS = ((5, 0x0000, 0x1B00), (7, 0x0000, 0x1B00), (5, 0x2000, 0x3B00))   # (bank, from, to): screens, back buffer
DISPLAY = (0x5B8B, 0x5B8C)
HANDLER_SCRATCH = (0x9E47, 0x9E69)            # the handler's saved SP and own stack: dead after it returns
SP_SCRATCH = (0xA62D, 0xA62F)                 # a draw routine's saved SP (LD (0xA62D),SP .. LD SP,(0xA62D)): one call level deeper


def _profile_path(name='cisco_heat'):
    return PROFILES / (name + '.json')


def load_profile(name='cisco_heat'):
    return json.loads(_profile_path(name).read_text())


def _sig():
    return {int(a, 16): bytes.fromhex(v) for a, v in load_profile()['signature'].items()}


def _read(banks, port7ffd, a):
    bank = 5 if 0x4000 <= a < 0x8000 else 2 if 0x8000 <= a < 0xC000 else port7ffd & 7
    return banks[bank][a & 0x3FFF]


def is_cisco_heat(snap):
    """128K and the profile's signature bytes (zt.Z80Snapshot or skoolkit's Snapshot)."""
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


# ----------------------------------------------------------------------------------------------- stages

def stage_block(snap):
    """(key, 16 header bytes, unpacked block) of a snapshot taken after a stage load, else None."""
    if not getattr(snap, 'is128', False):
        return None
    b2 = snap.banks[2]
    key = chr(b2[G_STAGE - 0x8000])
    hdr = bytes(b2[G_HDR - 0x8000:G_HDR - 0x8000 + 16])
    if key not in STAGE_KEYS or hdr[:6] != ('STAGE' + key).encode():
        return None
    n = hdr[10] | hdr[11] << 8
    if not 0 < n <= 0x1FE0:
        return None
    return key, hdr, bytes(snap.banks[1][:n])


def _md5(hdr, data):
    return hashlib.md5(hdr + data).hexdigest()


def _snapshot(path):
    """zt.Z80Snapshot of a .z80 or of an RZX's first snapshot."""
    path = str(path)
    if path.lower().endswith('.rzx'):
        from . import rzx as RZ
        with tempfile.TemporaryDirectory() as d:
            out, ext = RZ.extract(path, os.path.join(d, 'x.z80'))
            if ext != 'z80':
                return None
            return zt.Z80Snapshot(out)
    return zt.Z80Snapshot(path)


def find_stages(directory):
    """{key: (hdr, data)} from the snapshots / recordings in directory, by content."""
    found = {}
    for p in sorted(Path(directory).iterdir()):
        if p.suffix.lower() not in ('.z80', '.rzx'):
            continue
        try:
            s = _snapshot(p)
            blk = s and stage_block(s)
        except Exception:
            continue
        if blk and (not STAGE_MD5 or STAGE_MD5.get(blk[0]) == _md5(blk[1], blk[2])):
            found.setdefault(blk[0], blk[1:])
    return found


def stage_page(hdr, data):
    p = bytearray(8192)
    p[:len(data)] = data
    p[0x1FE0:0x1FF0] = hdr
    p[0x1FFE:0x2000] = zt.w16(len(data))
    return bytes(p)


# ----------------------------------------------------------------------------------------------- the patch

class Patch:
    """The z80tonex patch object. stages: {key: (hdr, data)} (find_stages); smooth: in-between frames on."""
    uses_printer_buffer = False
    tail_addr = TAIL_ADDR
    max_tail = HOOK_RAM[1] - TAIL_ADDR
    stub_extra = b''
    setup_call = None
    hook_page_data = b''

    def __init__(self, stages, smooth=True, screen=None, fast=True, fps50=True, car=True, hold=True):
        missing = [k for k in STAGE_KEYS if k not in stages]
        if missing:
            raise ValueError('Cisco Heat: stage blocks missing: %s (games/cisco_heat.md "Inputs")' % ','.join(missing))
        self.stages, self.smooth, self.screen, self.fast = stages, smooth, screen, fast
        self.fps50 = fps50                      # in-between frames up to 50 a second (v_cad 1), else 25 (2)
        self.car = car                          # the player's car as sprites (with fast); False: its cells red as the game's
        self.hold = hold                        # the loading screen held 4 s or a key after loading; False: none (NXC)
        self.name = 'Cisco Heat smooth engine' + ('' if smooth else ' (in-between frames off)')
        prof = load_profile()
        h = prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        rom = bytes.fromhex(h['rom'])
        self.page = bytearray(8192)
        self.page[:len(rom)] = rom
        self.page = bytes(self.page)
        self.altrom = self.altrom0 = (0x2000, self.syms['rom_end'])
        self.slot1 = (24, self.syms['regblock'])
        self.sites = []
        for a, old, op, sym in prof['sites']:
            old = bytes.fromhex(old)
            self.sites.append((int(a, 16), old, bytes.fromhex(op) + zt.w16(self.syms[sym]) + bytes(len(old) - 3)))
        banks = {}
        for k, pg in zip(STAGE_KEYS, STAGE_PAGES):
            b = bytearray(banks.get(pg >> 1, bytes(16384)))
            b[(pg & 1) * 8192:(pg & 1) * 8192 + 8192] = stage_page(*stages[k])
            banks[pg >> 1] = bytes(b)
        banks[12] = self.page + bytes(8192)
        self.extra_banks = banks

    def variant(self, smooth):
        if smooth == self.smooth:
            return self
        q = copy.copy(self)
        q.smooth = smooth
        return q

    def plain(self):
        """This patch with the fast paths off (the game's own copy and sprite loop run, the car's cells red
        as the game's, no sprites). V1 uses it: its
        interrupt replay counts game instructions, which a fast path does not run; V3 shows the two equal."""
        q = copy.copy(self)
        q.fast = False
        return q

    def hook_ram(self):
        """The initial hook RAM (0x7B00..): zeros, v_en, the DMA program."""
        v = bytearray(HOOK_RAM[1] - HOOK_RAM[0])
        v[V_EN - V] = 1 if self.smooth else 0
        v[V_FAST - V] = 1 if self.fast else 0
        v[V_CAD - V] = 1 if self.fps50 else 2
        mg = self.syms['MG_50' if self.fps50 else 'MG_25']
        v[V_CAD - V + 1:V_CAD - V + 3] = bytes((mg & 255, mg >> 8))
        v[V_CAR - V] = 1 if self.fast and self.car else 0
        t = self.syms['dma_tpl'] - 0x2000
        v[V_DMA - V:V_DMA - V + DMA_LEN] = self.page[t:t + DMA_LEN]
        return bytes(v)

    def patch_banks(self, banks):
        """Sites + hook RAM into a list/dict of 8 banks (bytearrays), in place. Refuses differing bytes."""
        for a, old, new in self.sites:
            bank = 5 if a < 0x8000 else 2
            off = a & 0x3FFF
            if bytes(banks[bank][off:off + len(old)]) != old:
                raise ValueError('Cisco Heat site %04X: %s, expected %s' % (a, bytes(banks[bank][off:off + len(old)]).hex(),
                                                                           old.hex()))
            banks[bank][off:off + len(new)] = new
        lo, hi = HOOK_RAM[0] - 0x4000, HOOK_RAM[1] - 0x4000
        # leftover bytes there: never read or written by the game in the six recordings (games/cisco_heat.md)
        banks[5][lo:hi] = self.hook_ram()
        if any(banks[6]):
            raise ValueError('Cisco Heat: bank 6 (the in-between frames\' save area) is not free')

    def apply(self, snap):
        if not snap.is128 or not is_cisco_heat(snap):
            raise ValueError('Cisco Heat: not the 128K game')
        banks = {n: bytearray(snap.banks[n]) for n in range(8)}
        self.patch_banks(banks)
        for n in range(8):
            snap.banks[n] = bytes(banks[n])
        self.set_boot(snap)
        if self.screen is not None:
            self.extra_banks[SCR_PAGE >> 1] = bytes(8192) + bytes(snap.banks[5][:6912]) + bytes(8192 - 6912)
        self.original_pc = snap.pc
        snap.pc = self.syms['boot_resume']

    def set_boot(self, snap):
        """The boot continuation's data: the snapshot's 0x5B00-0x5BFF, its IFF and PC."""
        page = bytearray(self.page)
        a = self.syms['printer_saved'] - 0x2000
        page[a:a + 256] = snap.banks[5][0x1B00:0x1C00]
        page[self.syms['boot_iff'] - 0x2000] = 0xFB if snap.iff1 else 0x00
        page[self.syms['boot_scr'] - 0x2000] = 1 if self.screen is not None else 0
        page[self.syms['boot_shadow'] - 0x2000] = 0x40 if snap.port7ffd & 8 else 0
        if not self.hold:
            page[self.syms['boot_frames'] - 0x2000] = 0
        a = self.syms['boot_jump'] - 0x2000
        page[a + 1:a + 3] = zt.w16(snap.pc)
        self.page = bytes(page)
        self.extra_banks[12] = self.page + bytes(8192)


def find_screen(directory):
    """The loading screen beside the snapshot, or None. A different file is refused."""
    p = Path(directory) / LOAD_SCREEN
    if not p.is_file():
        return None
    data = p.read_bytes()
    if hashlib.md5(data).hexdigest() != LOAD_MD5:
        raise ValueError("%s is not the tape's loading screen (MD5 %s)" % (p.name, LOAD_MD5))
    return data


def with_screen(raw, screen):
    """The .nex with the loading screen: in the header (byte 10 = 2: NEXLOAD shows it before the banks), in the
    file's bank 5 too (loaded first, it would replace the picture; boot_resume puts the snapshot's bytes back from
    SCR_PAGE). After loading, boot_resume keeps it 4 s or until a key (START_DELAY 0: no NEXLOAD wait)."""
    raw = bytearray(raw)
    if raw[10] != 0 or len(screen) != 6912 or not raw[18 + 5] or zt.BANK_FILE_ORDER[0] != 5:
        raise ValueError('Cisco Heat: expected a .nex without a screen, bank 5 first, and a 6,912-byte screen')
    raw[10] = 2
    raw[133] = START_DELAY
    raw[512:512 + 6912] = screen
    return bytes(raw[:512]) + screen + bytes(raw[512:])


def build(z80, out, stages=None, smooth=True, screen=None, **kw):
    """kw: Patch's fps50, car, hold (the NXC menu's toggles and its build: games/cisco_heat.md "NXC patch")."""
    stages = stages if stages is not None else find_stages(Path(z80).resolve().parent)
    patch = Patch(stages, smooth, screen, **kw)
    zt.convert(str(z80), str(out), quiet=True, patch=patch)
    if screen is not None:
        Path(out).write_bytes(with_screen(Path(out).read_bytes(), screen))
    return patch


def boot_check(nex, z80, patch):
    """The converter's loader and NEXLOAD, to the game's PC: registers with R, the mapped 48K against the patched
    snapshot (the tail's bytes in the hook RAM excepted), unmapped banks, the stage pages, both alt ROM images."""
    from . import nextboot
    s = zt.Z80Snapshot(str(z80))
    tail = zt.build_tail(s, TAIL_ADDR, patch.slot1, True)[0]
    copy.copy(patch).apply(s)
    s.pc = patch.original_pc
    want = {0: s.a, 1: s.f, 2: s.bc >> 8, 3: s.bc & 255, 4: s.de >> 8, 5: s.de & 255, 6: s.hl >> 8, 7: s.hl & 255,
            8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8, 11: s.iy & 255, 12: s.sp, 14: s.i, 15: s.r, 16: s.a_, 17: s.f_,
            18: s.bc_ >> 8, 19: s.bc_ & 255, 20: s.de_ >> 8, 21: s.de_ & 255, 22: s.hl_ >> 8, 23: s.hl_ & 255,
            26: s.iff1, 27: s.im}
    bad = []
    banks, _, _ = nextboot.load_nex(str(nex))
    for b in (1, 3, 4, 6, 7):
        if b != s.port7ffd & 7 and bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('unmapped bank', b))
    for b, data in patch.extra_banks.items():
        if bytes(banks[b]) != bytes(data):
            bad.append(('extra bank', b))
    for nexload in (False, True):
        st = nextboot.boot(str(nex), s.pc, nexload=nexload)
        bad += [('loader', nexload) + tuple(x) for x in st['bad']]
        bad += [('register', nexload, i, v, st['R'][i]) for i, v in want.items()
                if (bool(st['R'][i]) != bool(v) if i == 26 else st['R'][i] != v)]
        for a in range(0x4000, 0x10000):
            if TAIL_ADDR <= a < TAIL_ADDR + len(tail) or V + 60 <= a < V + 63:    # tail; HLIB_V_R (boot_resume)
                continue
            v = _read(s.banks, s.port7ffd, a)
            if st['mem'][a] != v:
                bad.append(('RAM', nexload, hex(a), v, st['mem'][a]))
                if len(bad) > 20:
                    return bad
        rp = copy.copy(patch)
        page = bytearray(patch.page)
        block = zt.build_tail(zt.Z80Snapshot(str(z80)), TAIL_ADDR, patch.slot1, True)[3]
        page[patch.syms['regblock'] - 0x2000:patch.syms['regblock'] - 0x2000 + len(block)] = block
        rp.page = bytes(page)
        for n, img in ((0, nextboot.alt_image0(rp)), (1, nextboot.alt_image(rp))):
            if bytes(st['alt'][n]) != bytes(img):
                bad.append(('hidden ROM', nexload, n))
    return bad


# ----------------------------------------------------------------------------------------------- simulation

def _sim_class():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


class NextMem(object):
    """128K memory as the Next maps it for this game: 7FFD paging (bank at 0xC000, ROM 0/1 = alt images 0/1),
    MMU slot 0 = a RAM page when NextReg 0x50 is not 0xFF. pages: {page: bytearray(8192)} beyond the 128K."""

    def __init__(self, banks, o7ffd, roms, pages):
        self.banks = [bytearray(b) for b in banks]
        self.roms = [bytearray(r) for r in roms]
        self.pages = pages
        self.mmu0 = 0xFF
        self.o7ffd = o7ffd
        self.map = [None] * 4
        self.out7ffd(o7ffd)

    def out7ffd(self, v):
        self.mmu0 = 0xFF                # the Next: a 7FFD write maps ROM back into slots 0-1 (z80tonex build_tail)
        self.o7ffd = v
        self.map = [self.roms[(v >> 4) & 1], self.banks[5], self.banks[2], self.banks[v & 7]]

    def _page(self, p):
        if p < 16:
            b = self.banks[p >> 1]
            return memoryview(b)[(p & 1) * 8192:(p & 1) * 8192 + 8192]
        return (self.pages.get(p) or self.pages.setdefault(p, bytearray(8192)))

    def __getitem__(self, a):
        if a < 0x2000 and self.mmu0 != 0xFF:
            return self._page(self.mmu0)[a]
        return self.map[a >> 14][a & 0x3FFF]

    def __setitem__(self, a, v):
        if a < 0x4000:
            if a < 0x2000 and self.mmu0 != 0xFF:
                self._page(self.mmu0)[a] = v
            return
        self.map[a >> 14][a & 0x3FFF] = v

    def __len__(self):
        return 65536


class Model(hooklib.NextModel):
    """NextModel + this game's machine: 7FFD paging, MMU slot 0, ports logged (AY, ULA), no keys pressed."""

    def __init__(self, sim, mem, line=0):
        self.mem = mem
        self.log = []
        super().__init__(sim, speed=0, t_line=228, lines=311, fast=FAST, line=line)
        self.dma.stall = self._stall

    def _stall(self, n):
        """A DMA job holds the CPU: DMA_CYCLES 28 MHz cycles a byte (counted as CPU T at the current clock)."""
        self.R[hooklib.T] += DMA_CYCLES * n

    def nextreg(self, reg, v):
        if reg == 0x50:
            self.mem.mmu0 = v
        super().nextreg(reg, v)

    def read_port(self, regs, port):
        if port & 0xFF in (0x3B,):
            return super().read_port(regs, port)
        if port & 0xFF == 0x1F:
            return 0
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0:
            self.mem.out7ffd(value)
            self.log.append(('7ffd', value))
        elif port & 0xC002 == 0xC000:
            self.log.append(('ay sel', value))
        elif port & 0xC002 == 0x8000:
            self.log.append(('ay', value))
        elif port & 1 == 0:
            self.log.append(('fe', value & 0x18))
        else:
            super().write_port(regs, port, value, *x)


class Machine(object):
    """One run from a captured state (state: {'regs', 'o7ffd', 'banks'} at 0x8BDE, outside the handler).
    patch None: the original. ints: None = interrupts by the clock (every FRAME of real time, from `line`);
    a list = interrupts at those counts of game instructions (counted outside the hook ROM, the sites and the
    handler). rseq: the values the LD A,R at R_SITES return."""

    def __init__(self, state, patch=None, smooth=False, line=0, ints=None, rseq=None, img=None):
        banks = [bytearray(b) for b in state['banks']]
        if patch is not None:
            q = patch.variant(smooth)
            q.patch_banks(banks)
            for n, b in getattr(patch, 'break_banks', {}).items():      # negative controls
                banks[n][:] = b
            roms = img or _images(patch)
            pages = {pg: bytearray(stage_page(*patch.stages[k])) for k, pg in zip(STAGE_KEYS, STAGE_PAGES)}
        else:
            roms, pages = (zt.rom128_0(), zt.rom48()), {}
        self.mem = NextMem(banks, state['o7ffd'], roms, pages)
        self.sim = _sim_class()(self.mem, {}, config={'int_active': 0})
        self.R = self.sim.registers
        self.R[:] = list(state['regs'])
        self.model = Model(self.sim, self.mem, line)
        self.patched = patch is not None
        self.ints, self.rseq, self.rk = ints, rseq or [0], 0
        self.next_int = (int(self.model.now()) // FRAME + 1) * FRAME
        self.game = 0              # game instructions run
        self.taken = []            # game-instruction count at each interrupt taken
        self.isr = []              # (return PC, SP) of the handlers running
        self.c = collections.Counter()
        self.dbg = None
        self.watch, self.events = None, []      # diagnostics: PCs to time
        self.skip = _site_bytes()

    def _interrupt(self, prev):
        R = self.R
        ret, sp = R[24], R[12]
        if self.sim.accept_interrupt(R, self.mem, prev):
            self.isr.append((ret, sp))
            self.taken.append(self.game)
            return True
        return False

    def run(self, stop_pc, limit=60_000_000):
        """Run to stop_pc at the starting SP + 2 (the race loop's return), interrupts as configured."""
        R, m, ops, model = self.R, self.mem, self.sim.opcodes, self.model
        stop_sp = R[12] if stop_pc == 0x8BE1 else None
        pend, prev, n = None, R[24], 0
        ints = list(self.ints) if self.ints is not None else None
        while True:
            pc = R[24]
            if self.isr and pc == self.isr[-1][0] and R[12] == self.isr[-1][1]:
                self.isr.pop()
            in_isr = bool(self.isr)
            if ints is None:
                now = model.now()
                if now >= self.next_int:
                    pend = self.next_int
                    self.next_int += FRAME
                    while self.next_int <= now:
                        self.next_int += FRAME
                        self.c['interrupt lost (clock)'] += 1
                if pend is not None:
                    if R[26] and self._interrupt(prev):
                        pend = None
                        continue
                    if model.now() - pend > 32:
                        self.c['interrupt lost (DI)'] += 1
                        if self.dbg is not None:
                            self.dbg.append((pc, R[26], pend))
                        pend = None
            elif ints and not in_isr and self.game >= ints[0]:
                if R[26] and self._interrupt(prev):
                    ints.pop(0)
                    continue
            if pc == stop_pc and not in_isr and (stop_sp is None or R[12] == stop_sp):
                if ints:
                    self.c['interrupts left at the stop'] += 1
                    self._interrupt(prev)
                    ints.pop(0)
                    continue
                return
            if not in_isr and pc not in self.skip and not (0x2000 <= pc < 0x4000):
                self.game += 1
            if self.watch is not None and pc in self.watch:
                self.events.append((pc, model.now()))
            prev = pc
            ops[m[pc]]()
            if pc in R_SITES and m[pc] == 0xED:
                a = self.rseq[self.rk % len(self.rseq)]
                self.rk += 1
                R[0] = a
                R[1] = (R[1] & 1) | (a & 0xA8) | (0x40 if a == 0 else 0) | (4 if R[26] else 0)
            n += 1
            if n > limit:
                raise RuntimeError('no return to %04X (PC %04X)' % (stop_pc, R[24]))

    def peek(self, a):
        return self.mem[a]

    def hook(self, off):
        return self.mem.banks[5][V - 0x4000 + off]


_CACHE = {}


def _site_bytes():
    if 'sites' not in _CACHE:
        _CACHE['sites'] = frozenset(int(a, 16) + i for a, old, op, sym in load_profile()['sites']
                                    for i in range(len(old) // 2))
    return _CACHE['sites']


def _images(patch):
    key = ('img', hashlib.md5(patch.page).hexdigest())
    if key not in _CACHE:
        from . import nextboot
        _CACHE[key] = (bytes(nextboot.alt_image0(patch)), bytes(nextboot.alt_image(patch)))
    return _CACHE[key]


def _mem_diff(a, b, skip=lambda bank, off: False, limit=8):
    """[(bank, offset, a, b)] over the 8 banks."""
    out = []
    for n in range(8):
        x, y = a.mem.banks[n], b.mem.banks[n]
        if x == y:
            continue
        for i in range(16384):
            if x[i] != y[i] and not skip(n, i):
                out.append((n, i, x[i], y[i]))
                if len(out) >= limit:
                    return out
    return out


def _hookram(n, i):
    """Hook RAM and the patched site bytes (the original's code there differs by construction)."""
    if n in (2, 5) and (0x4000 if n == 5 else 0x8000) + i in _site_bytes():
        return True
    if n == 2 and (HANDLER_SCRATCH[0] <= 0x8000 + i < HANDLER_SCRATCH[1] or SP_SCRATCH[0] <= 0x8000 + i < SP_SCRATCH[1]):
        return True
    return n == 5 and HOOK_RAM[0] - 0x4000 <= i < HOOK_RAM[1] - 0x4000


def _dead_stack(sp):
    def f(n, i):
        a = 0x4000 + i
        return n == 5 and 0x7F01 <= a < sp
    return f


def _display(n, i):
    if any(n == b and lo <= i < hi for b, lo, hi in SCREENS):
        return True
    return n == 5 and 0x4000 + i in DISPLAY or n == 6


def case_v1(patch, state, line=0, rseq=None):
    """The real update: patched (smooth off) vs the original. -> list of problems."""
    rseq = rseq or [(37 * k + 11) & 0xFF for k in range(97)]
    p = Machine(state, patch.plain(), smooth=False, line=line, rseq=rseq)
    p.run(0x8BE1)
    o = Machine(state, None, ints=p.taken, rseq=rseq)
    o.run(0x8BE1)
    bad = []
    bad += [('register', i, o.R[i], p.R[i]) for i in CMP if i not in (25, 29) and o.R[i] != p.R[i]]
    sp = p.R[12]
    bad += [('RAM',) + d for d in _mem_diff(o, p, lambda n, i: _hookram(n, i) or n == 6 or _dead_stack(sp)(n, i))]
    lo = [x for x in o.model.log if x[0] != 'nr']
    lp = [x for x in p.model.log if x[0] != 'nr']
    if lo != lp:
        bad.append(('ports', len(lo), len(lp)))
    if p.rk != o.rk:
        bad.append(('R reads', o.rk, p.rk))
    for k, v in p.c.items():
        bad.append(('patched ' + k, v))
    return bad, p, o


def case_v2(patch, state, line=0, rseq=None):
    """The in-between frames: smooth on vs off, same start. -> (problems, on machine, off machine)."""
    rseq = rseq or [(53 * k + 7) & 0xFF for k in range(89)]
    on = Machine(state, patch, smooth=True, line=line, rseq=rseq)
    on.run(0x8BE1)
    off = Machine(state, patch, smooth=False, line=line, rseq=rseq)
    off.run(0x8BE1)
    bad = []
    bad += [('register', i, off.R[i], on.R[i]) for i in CMP if i not in (25, 29) and off.R[i] != on.R[i]]
    sp = on.R[12]
    bad += [('RAM',) + d for d in _mem_diff(off, on, lambda n, i: _hookram(n, i) or _display(n, i) or
                                             _dead_stack(sp)(n, i))]
    snd = lambda m: [x for x in m.model.log if x[0] != '7ffd']
    if snd(on) != snd(off):
        bad.append(('sound ports', len(snd(off)), len(snd(on))))
    if abs(on.model.now() - off.model.now()) > 228 * 4:
        bad.append(('return time', off.model.now(), on.model.now()))
    if on.c != off.c:
        bad.append(('interrupts', dict(off.c), dict(on.c)))
    return bad, on, off


def spec_stats(m):
    """Diagnostics of a smooth run from hook RAM: (spec frames, aborted, late presents)."""
    return m.hook(33), m.hook(34), m.hook(35)


# ----------------------------------------------------------------------------------------------- verify

def capture(rzx_path, every=25, stop=None):
    """States at 0x8BDE (outside the handler), every `every`th update of a recording."""
    from .simrun import play_rzx
    out = []

    class H(object):
        def __init__(s):
            s.ist, s.n = [], 0

        def on_sim(s, sim):
            s.sim = sim

        def on_desync(s, f, msg):
            raise RuntimeError('%s: replay desynchronised at frame %d (%s)' % (rzx_path, f, msg))

        def on_interrupt(s, sim, prev):
            s.ist.append((sim.registers[24], sim.registers[12]))

        def before(s, pc):
            R = s.sim.registers
            if s.ist and pc == s.ist[-1][0] and R[12] == s.ist[-1][1]:
                s.ist.pop()
            if pc == 0x8BDE and not s.ist:
                s.n += 1
                if s.n % every == 0:
                    m = s.sim.memory
                    out.append({'regs': list(R), 'o7ffd': m.o7ffd, 'banks': [bytes(b) for b in m.banks]})
    play_rzx(rzx_path, H(), stop=stop)
    return out


def check_state(patch, st, k, c, examples, keep=5):
    line = (k * 97) % 311
    bad1 = case_v1(patch, st, line)[0]
    bad2, on, off = case_v2(patch, st, line)
    ns, nab, nlate = spec_stats(on)
    c['cases'] += 1
    c['in-between frames'] += ns
    c['in-between aborted'] += nab
    c['in-between late'] += nlate
    for key, bad in (('real update', bad1), ('in-between', bad2)):
        if bad:
            c[key + ' mismatch!'] += 1
            if len(examples.setdefault(key, [])) < keep:
                examples[key].append((k, bad[:6]))
        else:
            c[key + ' exact'] += 1


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=25):
    """V1 + V2 on every `every`th race update of the recording. -> (Counter, examples, states)."""
    states = capture(rzx_path, every, stop)
    c, examples = collections.Counter(), {}
    for k, st in enumerate(states):
        check_state(patch, st, k, c, examples)
        if progress and k % 10 == 9:
            progress('%s %d/%d' % (Path(rzx_path).name, k + 1, len(states)))
    return c, examples, states[:collect] if collect else []


# ----------------------------------------------------------------------------------------------- unit tests

def unit_tests(patch, states, neg=True):
    """Stage loads (each block lands as the snapshot holds it, loader exit carry), the pace formula against the
    asm, and the negative controls: a W range left out must fail V2, no supplied R must fail V1."""
    c = collections.Counter()
    patch.unit_failures = []
    for key in STAGE_KEYS:
        hdr, data = patch.stages[key]
        if _md5(hdr, data) != STAGE_MD5.get(key):
            c['stage md5!'] += 1
        ok = _t_load(patch, key, states[0] if states else None)
        c['stage load ' + ('exact' if ok is True else 'differs!')] += 1
        if ok is not True:
            patch.unit_failures.append(('load', key, ok))
    if states:
        for shown in (0, 8):
            ok = _t_copy(patch, states[0], shown)
            c['copy DMA = LDI ' + ('exact' if ok is True else 'differs!')] += 1
            if ok is not True:
                patch.unit_failures.append(('copy', shown, ok))
    if states:
        for st in states[::max(1, len(states) // 6)]:
            for call in sprite_calls(patch, st):
                bad = t_sprite(patch, call)
                c['sprite fast = game ' + ('exact' if not bad else 'differs!')] += 1
                if bad:
                    patch.unit_failures.append(('sprite', bad[:4]))
            for call in car_calls(patch, st):
                bad = t_car(patch, call)
                c['car sprites = blit ' + ('exact' if not bad else 'differs!')] += 1
                if bad:
                    patch.unit_failures.append(('car', bad[:4]))
                bad, mir = t_clear(patch, call)
                c['car outline clear ' + ('exact' if not bad else 'differs!')] += 1
                c['car outline clear mirrored'] += bool(mir and not bad)
                if bad:
                    patch.unit_failures.append(('clear', bad[:4]))
                if neg and not c['negative clear caught']:
                    c['negative clear caught'] += bool(t_clear(negative_clear(patch), call)[0])
    if neg and states:
        st = states[len(states) // 2]
        nb = negative_patch(patch)
        for cand in states[::-1]:            # a state whose in-between frames run (speed above 0)
            bad, on, off = case_v2(nb, cand, 50)
            if spec_stats(on)[0]:
                break
        else:
            bad = None
        c['negative W' + (' caught' if bad else ' missed!' if bad is not None else ' no spec frames!')] += 1
        p = Machine(st, patch, smooth=False, line=50, rseq=[1, 2, 3])
        p.run(0x8BE1)
        o = Machine(st, None, ints=p.taken, rseq=[200, 100, 50])
        o.run(0x8BE1)
        diff = _mem_diff(o, p, lambda n, i: _hookram(n, i) or n == 6 or _dead_stack(p.R[12])(n, i), 1)
        c['negative R' + (' caught' if (diff or p.rk == 0) else ' missed!')] += 1
    return c


def _t_copy(patch, st, shown):
    """h_copy (site 0x8847) on a random back buffer, zxnDMA vs the game's LDI copy: the screen written (bank 5
    or 7 as 0x5B8B selects), A and the flags, the bytes around it. -> True or the difference."""
    import random
    rnd = random.Random(shown + 1)
    buf = bytes(rnd.randrange(256) for _ in range(0x1B00))
    out = []
    for cpm in (1, 0):
        m = Machine(st, patch, smooth=False, ints=[])
        R, mem = m.R, m.mem
        mem.banks[5][0x2000:0x3B00] = buf
        mem.banks[5][0x5B8B - 0x4000] = shown
        mem[V_FAST] = cpm
        if shown:                                   # registers: A 0, F 1, D 4, E 5, H 6, L 7, SP 12, PC 24
            R[0], R[6], R[7], R[4], R[5] = 0, 0x60, 0, 0x40, 0
        else:
            mem.out7ffd((mem.o7ffd & 0xF8) | 0x17)
            R[0], R[6], R[7], R[4], R[5] = 8, 0x60, 0, 0xC0, 0
        R[1] = 0x55
        mem[0x5CFE], mem[0x5CFF] = 0x4A, 0x88
        R[12] = 0x5CFE
        R[24] = patch.syms['h_copy']
        t0 = R[25]
        m.run(0x884A)
        out.append((bytes(mem.banks[5][:0x1B00]), bytes(mem.banks[7][:0x1B00]), R[0], R[1], R[12], R[25] - t0))
    d, l = out
    if d[5] * 5 > l[5] * 4:
        return 'the DMA path did not run (%d T against %d)' % (d[5], l[5])
    if d[:5] == l[:5]:
        return True
    return [(k, d[k] == l[k]) for k in range(5)]


def sprite_calls(patch, st, n=8, pc=0x9144):
    """Machine states at a fast path's routine entry (the sprite blit 0x9144, the plot 0xA7F1; outside the
    interrupt handler) in a plain update."""
    m = Machine(st, patch.plain(), smooth=False, line=50)
    out = []

    class L(list):
        def append(s, x):
            if len(out) < n and not m.isr:
                banks = [bytearray(b) for b in m.mem.banks]
                for a, old, new in patch.sites:              # the game as it was (Machine patches it again)
                    banks[5 if a < 0x8000 else 2][a & 0x3FFF:(a & 0x3FFF) + len(old)] = old
                banks[6][:] = bytes(16384)
                out.append({'regs': list(m.R), 'o7ffd': m.mem.o7ffd, 'banks': [bytes(b) for b in banks]})
    m.watch, m.events = {pc}, L()
    m.run(0x8BE1)
    return out


def t_sprite(patch, call):
    """One routine call (a sprite_calls state) to its return, fast path vs the game's code, no interrupts.
    -> list of differences (registers but T, RAM but hook RAM and the stack below SP)."""
    ms = []
    for q in (patch, patch.plain()):
        m = Machine(call, q, smooth=False, ints=[])
        ret = m.mem[m.R[12]] | m.mem[m.R[12] + 1] << 8
        m.run(ret)
        ms.append(m)
    f, o = ms
    bad = [('register', i, o.R[i], f.R[i]) for i in CMP if i not in (25, 29) and o.R[i] != f.R[i]]
    bad += [('RAM',) + d for d in _mem_diff(o, f, lambda n, i: _hookram(n, i) or _dead_stack(f.R[12])(n, i))]
    return bad


CAR_DRAW = 0x8F48                               # the player's car: two blits (0x9042, 0x90C0), red ink (0x9078)
CAR_VIEW = (24, 231, 48, 151)                   # asm car_present: the clip window stays inside the road view


def car_calls(patch, st, n=1):
    """Machine states at the car routine 0x8F48 in a plain update."""
    return sprite_calls(patch, st, n, CAR_DRAW)


def car_pixels(model, clip):
    """The visible 4-bit sprites' non-transparent pixels inside clip (x1, x2, y1, y2) as screen (x, y); X mirror
    honoured (the car's only transform)."""
    px = set()
    x1, x2, y1, y2 = clip
    for a in model.attrs:
        if not a[3] & 0x80:
            continue
        x, y = a[0] | (a[2] & 1) << 8, a[1]
        base = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for r in range(16):
            for c in range(16):
                b = model.pattern[base + r * 8 + c // 2]
                if (b >> 4 if c % 2 == 0 else b) & 15:
                    q = (x + (15 - c if a[2] & 8 else c) - 32, y + r - 32)      # attribute 2 bit 3: X mirror
                    if x1 <= q[0] <= x2 and y1 <= q[1] <= y2:
                        px.add(q)
    return px


def t_car(patch, call):
    """The car routine on a clear back buffer (pixels 0, attributes paper 5 ink 0), the game's code (red ink
    into the car's cells) against the car as sprites (car_note, car_present, car_flip in the model): the
    sprites show exactly the car pixels the game makes red (inside the road view), the attributes stay.
    -> list of differences (t_car.red: the red pixels compared)."""
    out = []
    for q, on in ((patch.plain(), 0), (patch, 1)):
        m = Machine(call, q, smooth=False, ints=[])
        mem, R = m.mem, m.R
        for a in range(0x6000, 0x7800):
            mem[a] = 0
        for a in range(0x7800, 0x7B00):
            mem[a] = 0x28
        mem[V_CAR], mem[V_CAR + 2] = on, on
        m.run(mem[R[12]] | mem[R[12] + 1] << 8)
        ula = bytes(mem[a] for a in range(0x6000, 0x7B00))
        if on:
            for sym in ('car_present', 'car_flip'):
                R[12] = (R[12] - 2) & 0xFFFF
                mem[R[12]], mem[R[12] + 1] = 0x00, 0xFF
                R[24] = patch.syms[sym]
                while R[24] != 0xFF00:
                    m.sim.opcodes[mem[R[24]]]()
            clip = tuple(mem[patch.syms['c_cpd'] + k] for k in range(4))
            sh = patch.syms['c_sh']                      # the shown frame's two parts (CP_LEN 7)
            red = car_pixels(m.model, clip) if mem[sh] or mem[sh + 7] else set()
        else:
            x1, x2, y1, y2 = CAR_VIEW
            red = set()
            for i in range(0x1800):
                y, cx = i >> 5, i & 31
                if not ula[0x1800 + (y >> 3) * 32 + cx] & 2:
                    continue
                for k in range(8):
                    if ula[i] & 0x80 >> k and x1 <= cx * 8 + k <= x2 and y1 <= y <= y2:
                        red.add((cx * 8 + k, y))
        out.append((ula, red))
    (uo, ro), (uf, rf) = out
    bad = []
    if uf[:0x1800] != uo[:0x1800]:
        bad.append(('pixels differ',))
    if any(v != 0x28 for v in uf[0x1800:]):
        bad.append(('attributes changed',))
    bad += sorted((p, p in ro, p in rf) for p in ro ^ rf)
    t_car.red = len(ro)
    return bad


def _call(m, addr, hl=None):
    """Run the hook routine at addr to its return (pushed 0xFF00), no interrupts."""
    mem, R = m.mem, m.R
    if hl is not None:
        R[6], R[7] = hl >> 8, hl & 0xFF
    R[12] = (R[12] - 2) & 0xFFFF
    mem[R[12]], mem[R[12] + 1] = 0x00, 0xFF
    R[24] = addr
    while R[24] != 0xFF00:
        m.sim.opcodes[mem[R[24]]]()


def _scr(y, x):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x


def t_clear(patch, call, seed=1):
    """car_clear: the car routine on a random back buffer (attributes paper 5 ink 0), car_present, the back
    buffer copied to the bank 5 screen, car_clear. Expected, from the game's own drawing: the body as the
    game blits it (the back buffer at 0x9045 in a run on a clear buffer), and the clip window from the cells
    the game's code makes red (inside the road view); in each body row from its first to its last pixel,
    inside the clip window, the screen shows the body's pixels only; everywhere else the copy. The back
    buffer and BC DE HL unchanged. -> (list of differences, mirrored)"""
    import random
    rnd = random.Random(seed)
    bg = bytes(rnd.randrange(256) for _ in range(0x1800))
    body, red = [None], set()
    for q, buf in ((patch.plain(), bytes(0x1800)), (patch, bg)):
        m = Machine(call, q, smooth=False, ints=[])
        mem, R = m.mem, m.R
        for a in range(0x1800):
            mem[0x6000 + a] = buf[a]
        for a in range(0x7800, 0x7B00):
            mem[a] = 0x28
        if q is patch:
            mem[V_CAR], mem[V_CAR + 2] = 1, 1
        else:
            m.watch = {0x9045}

            class E(list):
                def append(s, x):
                    if body[0] is None:
                        body[0] = bytes(mem[0x6000 + a] for a in range(0x1800))
            m.events = E()
        m.run(mem[R[12]] | mem[R[12] + 1] << 8)
        if q is not patch:
            red = {(a >> 5, a & 31) for a in range(0x300) if mem[0x7800 + a] & 2}
    if body[0] is None or not red:
        return [('no body blit or no red cells',)], 0
    x1, x2, y1, y2 = CAR_VIEW
    rows, cols = [r for r, c in red], [c for r, c in red]
    x1, x2 = max(x1, min(cols) * 8), min(x2, max(cols) * 8 + 7)
    y1, y2 = max(y1, min(rows) * 8), min(y2, max(rows) * 8 + 7)
    _call(m, patch.syms['car_present'])
    bb = bytes(mem[0x6000 + a] for a in range(0x1800))
    for y in range(192):
        for x in range(32):
            mem[_scr(y, x)] = bb[y * 32 + x]
    R[6], R[7] = 0x40, 0x00
    regs = [R[i] for i in range(2, 8)]
    _call(m, patch.syms['car_clear'])
    bad = []
    if bytes(mem[0x6000 + a] for a in range(0x1800)) != bb:
        bad.append(('back buffer changed',))
    if [R[i] for i in range(2, 8)] != regs:
        bad.append(('registers', regs, [R[i] for i in range(2, 8)]))
    for y in range(192):
        bits = [x for x in range(256) if body[0][y * 32 + x // 8] & 0x80 >> (x & 7)]
        for x in range(256):
            got = mem[_scr(y, x // 8)] >> (7 - (x & 7)) & 1
            inside = bits and bits[0] <= x <= bits[-1] and x1 <= x <= x2 and y1 <= y <= y2
            want = (body[0] if inside else bb)[y * 32 + x // 8] >> (7 - (x & 7)) & 1
            if got != want and len(bad) < 12:
                bad.append((x, y, want, got))
    return bad, mem[patch.syms['c_bd'] + 4]


def negative_clear(patch):
    """The published v1.2: no car_clear (RET at its entry)."""
    q = Patch(patch.stages, patch.smooth)
    page = bytearray(q.page)
    page[q.syms['car_clear'] - 0x2000] = 0xC9
    q.page = bytes(page)
    return q


def _t_load(patch, key, st):
    """h_load from a state with the stage digit set: bank 1 and the header copy as the stage snapshot has them."""
    if st is None:
        return 'no state'
    hdr, data = patch.stages[key]
    st = dict(st)
    banks = [bytearray(b) for b in st['banks']]
    banks[2][G_STAGE - 0x8000] = ord(key)
    st['banks'] = banks
    m = Machine(st, patch, smooth=True)
    m.mem.out7ffd((m.mem.o7ffd & 0xF8) | 0x11)
    R = m.R
    R[26] = 1
    sp = (R[12] - 2) & 0xFFFF
    m.mem[sp], m.mem[sp + 1] = 0x00, 0xFF      # return to 0xFF00 (a stop)
    R[12], R[24] = sp, patch.syms['h_load']
    n = 0
    while R[24] != 0xFF00:
        m.sim.opcodes[m.mem[R[24]]]()
        n += 1
        if n > 200000:
            return 'no return'
    b1 = m.mem.banks[1]
    if bytes(b1[:len(data)]) != data:
        return 'bank 1'
    if bytes(m.mem.banks[2][G_HDR - 0x8000:G_HDR - 0x8000 + 16]) != hdr:
        return 'header'
    if not R[1] & 1:
        return 'carry'
    if m.mem.mmu0 != 0xFF or not R[26]:
        return 'mmu0 / iff'
    return True


def negative_patch(patch):
    """A broken build from its own table: the in-between frames' save table (wtab) keeps 1 byte of the main
    variables range 0x5B90-0x5F7F, so a spec frame's writes there are not put back."""
    q = Patch(patch.stages, patch.smooth)
    page = bytearray(q.page)
    i = q.syms['wtab'] - 0x2000
    while page[i] | page[i + 1]:
        if page[i] | page[i + 1] << 8 == 0x5B90:
            page[i + 2:i + 4] = zt.w16(1)
            break
        i += 5
    else:
        raise ValueError('wtab has no 0x5B90 range')
    q.page = bytes(page)
    return q


# ----------------------------------------------------------------------------------------------- the tape start
# The delivery in the start state (owner's three layers, 2026-12-01; docs/NXC_PATCHES.md 2): TAP1 is applied with
# the fix on and off, SIT1 only with it on. The start (cisco_heat.z80, stage 1 loaded) gets our own stage loader, so
# the fix off loads every stage from the tape banks 8, 9, 11 (Next pages 16-19, 22, 23) as the build's h_load does.

START_MD5 = 'ff69b2836af7163b521d2ee2469c5a8c'     # cisco_heat.z80 (inputs.snapshot)
TAPE_MD5 = '7cf4c47830a587bb0d79fbbc72bb0992'      # Ciscoheat.tap (inputs.tapes), the NXC 1.x target
TAPE_BANKS = (8, 9, 11)                            # the stage pages: STAGE_PAGES
LOADER_BANK = 6                 # 128K bank 6 (Next page 12): zero in every stage snapshot, never paged by the game
LOADER_PAGE = 2 * LOADER_BANK   # the loader runs there at 0x2000 (MMU slot 1)
TRAMP = 0x8361                  # the stage load's entry: JP 0x837C (the game's tape loader) and 24 bytes no code uses
TRAMP_ORIG = bytes.fromhex('c37c833ec932ffffcdffff3b3be1010b00a7ed42545d01cb0109e9')   # 0x8361-0x837B in the start
TRAMP_BACK = 0x8371             # the trampoline's second half, where the loader returns
TAPE_LOADER = 0x837C            # the game's own tape loader: reaching it is a tape wait
LOAD_SITE = 0x8E33              # CALL 0x8361 (the build's h_load site)


LOADER_TABLE = 64              # the loader's table: per stage ('1'-'5', 'X') its page, data length and 16 header bytes
ENTRY = 19


def start_code(stages):
    """Our own resident stage loader (hook code, no game code) -> (trampoline at TRAMP, loader at 0x2000 of LOADER_PAGE).
    The trampoline replaces 0x8361-0x837B: the JP to the game's tape loader and 24 bytes after it that nothing calls
    (the only reference into 0x8361-0x837B is the CALL at 0x8E33, in the start and in all six stage snapshots):
    HLIB_IFF_DI (ld a,i / jp pe / ld a,i / di) / push af / nextreg $51,LOADER_PAGE / jp $2000; back: nextreg $51,$FF /
    pop af / HLIB_IFF_EI (jp po / ei) / scf / ret. The loader, as the build's h_load: the stage ($8E4C: '1'-'5', else
    'X') picks a table entry (page, length, header: stages {key: (hdr, data)}; with the fix off TAP1 fills the pages
    with the tape's data only, so the length and the game's header, not on this tape, come from here);
    nextreg $50,page / length bytes from 0 to $C000 (bank 1) / the header to $851C / nextreg $50,$FF /
    jp TRAMP_BACK. Every register as h_load leaves it (A, F from the entry with carry set, BC = 0, DE = $852C,
    HL = $1FF0); interrupts as on entry."""
    tramp = bytes((0xED, 0x57, 0xEA)) + zt.w16(TRAMP + 7) + bytes((0xED, 0x57, 0xF3, 0xF5,
                                                                    0xED, 0x91, 0x51, LOADER_PAGE, 0xC3, 0x00, 0x20,
                                                                    0xED, 0x91, 0x51, 0xFF, 0xF1, 0xE2))         + zt.w16(TRAMP_BACK + 9) + bytes((0xFB, 0x37, 0xC9))
    loader = (b':' + zt.w16(G_STAGE)                  # ld a,(G_STAGE)
              + bytes((0xD6, 0x31, 0xFE, 0x05, 0x38, 0x02, 0x3E, 0x05))   # sub '1' / cp 5 / jr c,+2 / ld a,5
              + bytes((0x6F, 0x26, 0x00, 0x54, 0x5D))   # ld l,a / ld h,0 / ld d,h / ld e,l
              + bytes((0x29, 0x29, 0x29, 0x29, 0x19, 0x19, 0x19))         # hl = 19 * index
              + b'' + zt.w16(0x2000 + LOADER_TABLE) + b''      # ld de,table / add hl,de
              + bytes((0x7E, 0x23, 0xED, 0x92, 0x50))   # ld a,(hl) / inc hl / nextreg $50,a
              + bytes((0x4E, 0x23, 0x46, 0x23, 0xE5))   # ld c,(hl) / inc hl / ld b,(hl) / inc hl / push hl
              + bytes((0x21, 0x00, 0x00, 0x11, 0x00, 0xC0, 0xED, 0xB0, 0xE1))   # ld hl,0 / ld de,$C000 / ldir / pop hl
              + b'' + zt.w16(G_HDR) + bytes((0x01, 0x10, 0x00, 0xED, 0xB0))  # ld de,G_HDR / ld bc,16 / ldir
              + bytes((0x21, 0xF0, 0x1F, 0xED, 0x91, 0x50, 0xFF, 0xC3)) + zt.w16(TRAMP_BACK))
    assert len(loader) == LOADER_TABLE and TRAMP + 16 == TRAMP_BACK and len(tramp) == len(TRAMP_ORIG)
    for k, pg in zip(STAGE_KEYS, STAGE_PAGES):
        hdr, data = stages[k]
        loader += bytes((pg,)) + zt.w16(len(data)) + bytes(hdr)
    return tramp, loader


def _with(raw, edits):
    """A start (.z80 bytes) with [(bank, offset, bytes)] written, as nxc writes a start."""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}
    for b, o, new in edits:
        banks[b][o:o + len(new)] = new
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


def _snap(raw):
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(raw))
    try:
        return zt.Z80Snapshot(path)
    finally:
        os.remove(path)


def tape_start(start, path=None, stages=None):
    """The tape route's start: cisco_heat.z80 with start_code's trampoline at 0x8361 and the loader in bank 6, so the
    fix off loads every stage from the tape banks with no tape. The builds keep the original start, their bytes
    unchanged (bank 6 and 0x8361-0x837B come back from it with the fix on). -> bytes."""
    raw = Path(start).read_bytes()
    if hashlib.md5(raw).hexdigest() != START_MD5:
        raise ValueError('expected the Cisco Heat start snapshot (MD5 %s)' % START_MD5)
    s = _snap(raw)
    if bytes(s.banks[2][TRAMP - 0x8000:TRAMP - 0x8000 + len(TRAMP_ORIG)]) != TRAMP_ORIG or any(s.banks[LOADER_BANK]):
        raise ValueError('Cisco Heat start: unexpected bytes at 0x%04X or in bank %d' % (TRAMP, LOADER_BANK))
    stages = stages if stages is not None else find_stages(Path(start).resolve().parent)
    if any(STAGE_MD5[k] != _md5(*stages[k]) for k in STAGE_KEYS):
        raise ValueError('Cisco Heat: stage headers not as the recordings have them')
    tramp, loader = start_code(stages)
    out = _with(raw, [(2, TRAMP - 0x8000, tramp), (LOADER_BANK, 0, loader)])
    if path:
        Path(path).write_bytes(out)
    return out


def tape_stage_data(tape):
    """{key: data} of the six stage blocks of the player's tape (by content: the header named cisco-K, then its
    data block), checked against the stage recordings' MD5s when headers are given. -> {key: bytes}."""
    from . import tapeset
    if hashlib.md5(tape).hexdigest() != TAPE_MD5:
        raise ValueError('expected the Cisco Heat tape Ciscoheat.tap (MD5 %s)' % TAPE_MD5)
    bl = tapeset.data_blocks(tape, 'tap')
    out = {}
    for i, b in enumerate(bl[:-1]):
        if len(b) == 19 and b[0] == 0 and b[2:8] == b'cisco-' and b[8:9].decode('latin-1') in STAGE_KEYS \
                and b[9:12] == b'   ' and bl[i + 1][:1] == b'\xff':
            out[b[8:9].decode()] = bl[i + 1][1:-1]
    if sorted(out) != sorted(STAGE_KEYS):
        raise ValueError('Cisco Heat tape: stage blocks %s not found' % sorted(set(STAGE_KEYS) - set(out)))
    return out


def tape_banks(tape, stages):
    """{bank: 16K} of the stage pages as TAP1 places them (banks 8, 9, 11): each stage's data from the tape, nothing
    else (the length word and header of a fix-on page are not on this tape: SIT1 writes them, the fix on only).
    stages {key: (hdr, data)}: the recordings' blocks, whose data must be the tape's."""
    data = tape_stage_data(tape)
    pages = {}
    for k, pg in zip(STAGE_KEYS, STAGE_PAGES):
        hdr, want = stages[k]
        if data[k] != want or STAGE_MD5.get(k) != _md5(hdr, data[k]):
            raise ValueError('Cisco Heat tape: stage %s differs from the recordings' % k)
        pages[pg] = data[k] + bytes(8192 - len(data[k]))
    return {b: pages[2 * b] + pages[2 * b + 1] for b in TAPE_BANKS}


class _TapeWait(Exception):
    pass


class _LoadMem(object):
    """CPU view of the Next for one stage load: 8K pages through MMU slots; a slot holding $FF reads rom (16K)."""

    def __init__(self, banks, rom, bank_c000):
        self.pages = {}
        for b, data in banks.items():
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(data[:8192]), bytearray(data[8192:16384])
        self.rom = rom
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 2 * bank_c000, 2 * bank_c000 + 1]

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = v

    def __getitem__(self, a):
        m = self.mmu[a >> 13]
        return self.rom[a] if m == 0xFF else self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF]

    def __setitem__(self, a, v):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            raise _TapeWait('write to ROM at %04X' % a)
        self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def flat(self):
        return bytes(self[a] for a in range(0x4000, 0x10000))


def load_run(banks, key, sp, iff, rom=None, limit=1_000_000):
    """The stage load from 0x8E33 (CALL 0x8361; HL = 0x8E47, DE = 0xC000, BC = 0x6000 as the game passes them) with
    stage key at $8E4C and bank 1 at 0xC000, on banks {bank: 16K} (0-7 and the tape banks), to its return at 0x8E36.
    rom: the alt ROM image (the build's hooks) or None (the fix off). A tape wait raises _TapeWait: the game's tape
    loader 0x837C, or with no alt ROM a PC in the ROM. -> (flat 0x4000-0xFFFF, registers, the MMU)."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import SP, PC, IFF, A, F, B, C, D, E, H, L
    from . import z80n
    m = _LoadMem(banks, rom or bytes(16384), 1)
    m[G_STAGE] = ord(key)
    sim = Simulator(m, {})
    R = sim.registers
    R[A], R[F], R[B], R[C], R[D], R[E], R[H], R[L] = 0x11, 0x00, 0x60, 0x00, 0xC0, 0x00, 0x8E, 0x47
    R[SP], R[PC], R[IFF] = sp, LOAD_SITE, iff
    z80n.install(sim, m.nextreg)
    ops = sim.opcodes
    n = 0
    while not (R[PC] == LOAD_SITE + 3 and R[SP] == sp):
        pc = R[PC]
        if pc == TAPE_LOADER or (rom is None and pc < 0x4000 and m.mmu[pc >> 13] == 0xFF):
            raise _TapeWait('tape wait at 0x%04X' % pc)
        ops[m[pc]]()
        n += 1
        if n > limit:
            raise _TapeWait('no return in %d instructions (PC 0x%04X)' % (limit, R[PC]))
    return m.flat(), list(R), list(m.mmu)


def delivery_tests(start, tapes, neg=True, build=None, stages=None):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1, no alt ROM: the fix off) loads every stage
    without a tape. start: the tape start (.z80 path or bytes); tapes: [Ciscoheat.tap] (TAP1's pages: the tape's data
    only, as the fix off has them); stages: {key: (hdr, data)}
    (default: find_stages beside the tape, the stage recordings); build: the smooth build's .nex, whose own h_load
    (alt ROM, SIT1's site) then runs the same loads for comparison. For each of the six stages, interrupts on and off,
    the load from 0x8E33 on the start with the tape banks reaches neither the game's tape loader nor the ROM, and at its
    return: the stage's data in bank 1 from 0xC000, its header at $851C, carry set, interrupts as on entry, the MMU as
    before, every other byte of 0x4000-0xFFFF the start's (the stack below SP apart); with build, every register but R
    (and the T count) and those bytes equal the build's own load (its hook RAM and site apart). Negative controls:
    the start with the original 0x8361 waits for the tape; the loader's table a page off differs. -> Counter, ! = failure"""
    from collections import Counter
    from skoolkit.simutils import F, IFF
    raw = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    tape = Path(tapes[0]).read_bytes()
    stages = stages if stages is not None else find_stages(Path(tapes[0]).resolve().parent)
    tb = tape_banks(tape, stages)
    hook = None
    if build is not None:
        from . import nxc
        nb = nxc.nex_banks(Path(build).read_bytes())
        syms = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
        img = bytearray(16384)
        img[0x2000:syms['rom_end']] = nb[12][:syms['rom_end'] - 0x2000]
        lo, hi = HOOK_RAM[0] - 0x4000, HOOK_RAM[1] - 0x4000
        hook = (bytes(img), bytes(nb[5][lo:hi]), b'\xCD' + zt.w16(syms['h_load']), {b: bytes(nb[b]) for b in TAPE_BANKS})

    def check(raw_start, key, iff):         # -> None (a tape wait) or the list of differences
        s = _snap(raw_start)
        banks = {b: bytes(s.banks[b]) for b in range(8)}
        banks.update(tb)
        sp = s.sp
        try:
            flat, R, mmu = load_run(banks, key, sp, iff)
        except _TapeWait:
            return None
        hdr, data = stages[key]
        exp = bytearray(bytes(banks[5]) + bytes(banks[2]) + bytes(banks[1]))
        exp[G_STAGE - 0x4000] = ord(key)
        exp[0x8000:0x8000 + len(data)] = data
        exp[G_HDR - 0x4000:G_HDR - 0x4000 + 16] = hdr
        stack = range(sp - 64 - 0x4000, sp - 0x4000)
        bad = ['RAM %04X' % (0x4000 + i) for i in range(len(exp)) if flat[i] != exp[i] and i not in stack][:1]
        if not R[F] & 1 or R[IFF] != iff:
            bad.append('carry / interrupts')
        if mmu != [0xFF, 0xFF, 10, 11, 4, 5, 2, 3]:
            bad.append('MMU')
        if hook:
            img, ram, site, pages = hook                 # the build's pages: SIT1 adds their lengths and headers
            b5, b2 = bytearray(banks[5]), bytearray(banks[2])
            b5[HOOK_RAM[0] - 0x4000:HOOK_RAM[1] - 0x4000] = ram
            b2[LOAD_SITE - 0x8000:LOAD_SITE - 0x8000 + 3] = site
            b2[TRAMP - 0x8000:TRAMP - 0x8000 + len(TRAMP_ORIG)] = TRAMP_ORIG      # the build's bytes there
            b = dict(banks)
            b.update({5: bytes(b5), 2: bytes(b2)})
            b.update(pages)
            flat2, R2, mmu2 = load_run(b, key, sp, iff, rom=img)
            if [v for i, v in enumerate(R) if i not in (15, 25)] != [v for i, v in enumerate(R2) if i not in (15, 25)]:
                bad.append('registers against the build')
            if mmu2 != mmu:
                bad.append('MMU against the build')
            skip = lambda a: (HOOK_RAM[0] <= a < HOOK_RAM[1] or LOAD_SITE <= a < LOAD_SITE + 3
                              or TRAMP <= a < TRAMP + len(TRAMP_ORIG) or a - 0x4000 in stack)
            if any(flat[i] != flat2[i] for i in range(len(flat)) if not skip(0x4000 + i)):
                bad.append('RAM against the build')
        return bad
    c = Counter()
    for key, pg in zip(STAGE_KEYS, STAGE_PAGES):
        for iff in (1, 0):
            d = check(raw, key, iff)
            c['delivery: stage %s from page %d, no tape, interrupts %s (RAM, registers, MMU%s)' % (
                key, pg, 'on' if iff else 'off', '; = the build\'s h_load' if hook else '') if d == []
              else 'delivery: stage %s interrupts %s %s!' % (key, iff, 'waits for the tape' if d is None else d[:3])] += 1
    if neg:
        c['negative: start with the original 0x8361 waits for the tape'
          if check(_with(raw, [(2, TRAMP - 0x8000, TRAMP_ORIG)]), '2', 1) is None
          else 'negative: start with the original 0x8361 loaded the stage!'] += 1
        loader = bytearray(start_code(stages)[1])
        for i in range(len(STAGE_KEYS)):                      # every stage a page off
            loader[LOADER_TABLE + ENTRY * i] += 1
        d = check(_with(raw, [(LOADER_BANK, 0, bytes(loader))]), '2', 1)
        c['negative: loader a page off differs' if d else 'negative: loader a page off matched!'] += 1
    return c


# ----------------------------------------------------------------------------------------------- auto

def auto(a, z80, name, out, say):
    """Smooth build (default) and the in-between-frames-off build, boot checks, V1/V2 on each `a.rzx`."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for key, value in dict(publisher=PUBLISHER, title='Cisco Heat', fix_label='Smooth').items():
        if not getattr(a, key, None):
            setattr(a, key, value)
    say('Game      : %s' % name)
    stages = find_stages(Path(z80).resolve().parent)
    missing = [k for k in STAGE_KEYS if k not in stages]
    if missing:
        say('Inputs    : stage blocks %s not found beside the snapshot (games/cisco_heat.md "Inputs")' % ','.join(missing))
        say('Result    : FAILED')
        return False
    screen = find_screen(Path(z80).resolve().parent)
    say('Screen    : %s' % ('%s (4 s after loading, or a key)' % LOAD_SCREEN if screen else
                            'none (%s not beside the snapshot)' % LOAD_SCREEN))
    ok = True
    patches = []
    for label, suffix, smooth in (('Smooth', '', True), ('Plain', '_orig_pace', False)):
        nex = out / (name + suffix + '.nex')
        p = build(z80, nex, stages, smooth, screen)
        bad = boot_check(nex, z80, p)
        ok &= not bad
        patches.append(p)
        say('%-10s: %s %s boot %s' % (label, nex.name, hashlib.md5(nex.read_bytes()).hexdigest(),
                                      'OK' if not bad else str(bad[:3])))
    tapes = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    a.tape = []
    tape = next((t for t in tapes if hashlib.md5(t.read_bytes()).hexdigest() == TAPE_MD5), None)
    if tapes and tape is None:
        say('Tape      : not Ciscoheat.tap (MD5 %s)' % TAPE_MD5)
        ok = False
    elif tape is not None and hashlib.md5(Path(z80).read_bytes()).hexdigest() == START_MD5:
        ts = out / (name + '_tape_start.z80')                # the NXC's start (TAP1): our stage loader in it
        tape_start(z80, ts)
        dl = delivery_tests(ts, [tape], build=out / (name + '.nex'), stages=stages)
        ok &= not any(k.endswith('!') for k in dl)
        say('Tape start: %s %s (stage loader at 0x%04X, bank %d)' % (ts.name, hashlib.md5(ts.read_bytes()).hexdigest(),
                                                                    TRAMP, LOADER_BANK))
        say('Delivery  : %s' % dict(dl))
        (out / (name + '_tape_outputs.json')).write_text(json.dumps(
            {'tape': {'start': ts.name, 'tape_banks': list(TAPE_BANKS)}}, indent=1) + '\n')
    states = []
    for rec in list(getattr(a, 'rzx', None) or []):
        c, ex, st = verify(patches[0], rec, stop=getattr(a, 'quick', None), collect=3,
                           progress=lambda s: say('Progress  : ' + s))
        states += st
        ok &= not any(v for k, v in c.items() if k.endswith('!'))
        say('Verify    : %s %s' % (Path(rec).name, dict(c)))
        (out / (name + '_' + Path(rec).stem + '_verification.json')).write_text(
            json.dumps(dict(counts=c, examples=ex), indent=1, default=str) + '\n')
    if states:
        u = unit_tests(patches[0], states)
        ok &= not any(v for k, v in u.items() if k.endswith('!'))
        say('Unit      : %s' % dict(u))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


# ----------------------------------------------------------------------------------------------- the .nxc (tape target)

ZXDB = '968'                    # Spectrum Computing / ZXDB entry of this release
PATCH_VERSION = '1.3'           # 1.3: the stage loader in the start (the fix off plays with no tape); 1.2: the car solid
NXC_TOGGLES = (('25 pictures a second', 'fps25', dict(fps50=False)),
               ('Original picture rate', 'nospec', dict(smooth=False)),
               ('Original car colours', 'carorig', dict(car=False)))
NXC_HELP = {'fix': 'Smooth pictures, the car red by sprites. OFF: your own game',
            'toggle_1': 'At most 25 pictures a second, more evenly spaced',
            'toggle_2': 'One picture per game update, as the original',
            'toggle_3': "The car in the game's red cells, with the colour clash"}
NXC_CHANGE = ('1.3: with the colour fix off the game now plays all five stages and the end with no tape: our own '
              'stage loader in the start reads each stage from memory, as the fix on does (nexclash, 2026-12-01)')


def nxc_builds(ref_dir, build_dir):
    """The .nxc's builds: the default (no loading-screen hold, DivMMC automap off) and one per toggle. -> {key: path}."""
    ref_dir, build_dir = Path(ref_dir), Path(build_dir)
    z80 = ref_dir / 'cisco_heat.z80'
    stages, screen = find_stages(ref_dir), find_screen(ref_dir)
    out = {}
    for key, kw in [('base', {})] + [(o, kw) for _, o, kw in NXC_TOGGLES]:
        kw = dict(kw)
        smooth = kw.pop('smooth', True)
        n = build_dir / ('cisco_heat_nxc_%s.nex' % key)
        p = build(z80, n, stages, smooth, screen, hold=False, **kw)
        n.write_bytes(zt.automap_off(n.read_bytes()))
        bad = boot_check(n, z80, p)
        if bad:
            raise ValueError('Cisco Heat %s build: boot check %s' % (key, bad[:3]))
        out[key] = n
    return out


def make_nxc(ref_dir, build_dir, out, published, patch_by=None):
    """GAME.nxc 1.3 from the player's tape: the start is tape_start (our stage loader; TAP1, applied with the fix on and
    off), the stage pages from the tape into banks 8, 9, 11, the three display toggles, the published patch's trainer,
    help lines and INF1/PRF1 text carried (version, nex_md5 and the new changes line apart). Checked: every build and
    toggle rebuilds exactly and as the published patch does; the fix off writes the tape start and the tape banks, and
    delivery_tests passes on it against the build's own loads. -> (path, checks)."""
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    ref_dir, build_dir = Path(ref_dir), Path(build_dir)
    tap = ref_dir / 'Ciscoheat.tap'
    game = tap.read_bytes()
    pub = Path(published).read_bytes()
    nb = nxc_builds(ref_dir, build_dir)
    checks = []
    for label, o in [(None, 'base')] + [(lb, o) for lb, o, _ in NXC_TOGGLES]:
        if nxc.apply(pub, game=game, toggles=[label] if label else []) != nb[o].read_bytes():
            raise ValueError('the %s build is not what the published patch builds' % o)
    checks.append('builds = published %s' % nxc.text_fields(pub, b'INF1').get('version'))
    ts = build_dir / 'cisco_heat_tape_start.z80'
    tape_start(ref_dir / 'cisco_heat.z80', ts)
    inf = nxc.text_fields(pub, b'INF1')
    proof = dict(nxc.text_fields(pub, b'PRF1'))
    trainers = [nxc.trn1(name, pokes) for _, name, pokes in nxc.trainers(pub)]
    info = {k: v for k, v in inf.items() if k not in ('version', 'nex_md5', 'changes')}
    info.update(version=PATCH_VERSION, nex_md5=hashlib.md5(nb['base'].read_bytes()).hexdigest(),
                changes=NXC_CHANGE + nxc.CHANGE_SEP + inf.get('changes', ''))
    if patch_by:
        info['patch_by'] = patch_by
    target = dict(file=tap.name, title='Cisco Heat', zxdb_entry=ZXDB)
    summary = {}
    f, _ = nxc.make(str(tap), str(nb['base']), target, info, proof=proof, trainer_blocks=trainers,
                    toggles={lb: (str(nb[o]), False) for lb, o, _ in NXC_TOGGLES}, rules=nxc.rules_from(
                        type('A', (), dict(excludes=[], needs=[], implies=[], no_cap=True))),
                    start=str(ts), tape_banks=list(TAPE_BANKS), tape_summary=summary)
    f = nxc.set_help(f, game, NXC_HELP)
    for k, v in inf.items():                             # INF1 fields make does not take, in the published order
        if k not in ('version', 'nex_md5', 'changes') and nxc.text_fields(f, b'INF1').get(k) != info.get(k, v):
            f = nxc.set_field(f, game, k, info.get(k, v))
    if nxc.text_fields(f, b'INF1').get('changes') != info['changes']:
        f = nxc.set_field(f, game, 'changes', info['changes'])
    for k in ('version', 'nex_md5', 'changes'):
        if nxc.text_fields(f, b'INF1').get(k) != info[k]:
            raise ValueError('INF1 %s not as made' % k)
    if nxc.help_texts(f) != nxc.help_texts(pub) or nxc.trainers(f) != nxc.trainers(pub):
        raise ValueError('help or trainers differ from the published patch')
    if nxc.text_fields(f, b'PRF1') != nxc.text_fields(pub, b'PRF1'):
        raise ValueError('PRF1 differs from the published patch')
    for label, o in [(None, 'base')] + [(lb, o) for lb, o, _ in NXC_TOGGLES]:
        if nxc.apply(f, game=game, toggles=[label] if label else []) != nb[o].read_bytes():
            raise ValueError('the .nxc does not rebuild the %s build' % o)
    checks.append('rebuilds base and %d toggles exactly' % len(NXC_TOGGLES))
    if nxc.chosen_pokes(f, [1]) != nxc.chosen_pokes(pub, [1]):
        raise ValueError('the trainer POKEs differ')
    off = nxc.original_with_pokes(f, game, [])                    # the colour fix off: TAP1 alone
    have = nxc.game_snapshot(nxc.check_key(f, game), game).banks
    stages = find_stages(ref_dir)
    if off != ts.read_bytes() or any(bytes(have[b]) != v for b, v in tape_banks(game, stages).items()):
        raise ValueError('the .nxc with the fix off is not the tape start and the stage pages')
    dl = delivery_tests(off, [tap], build=nb['base'], stages=stages)
    if any(k.endswith('!') for k in dl):
        raise ValueError('the .nxc with the fix off: %s' % dict(dl))
    checks.append('fix off: %d stage loads = the build\'s h_load, %d negatives' % (
        sum(v for k, v in dl.items() if k.startswith('delivery')), sum(v for k, v in dl.items() if k.startswith('negative'))))
    checks.append('tape: %s' % summary)
    Path(out).write_bytes(f)
    return out, checks


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 6 and sys.argv[1] == 'nxc':
        path, checks = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5],
                                patch_by=sys.argv[6] if len(sys.argv) > 6 else None)
        print('wrote %s %d bytes MD5 %s' % (path, len(Path(path).read_bytes()), hashlib.md5(Path(path).read_bytes()).hexdigest()))
        print('\n'.join(checks))
    else:
        print('python -m nexclash.cisco_heat nxc REFERENCE_DIR BUILD_DIR OUT.nxc PUBLISHED.nxc [PATCH_BY]')

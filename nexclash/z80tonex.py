#!/usr/bin/env python3
"""
z80tonex.py - convert a ZX Spectrum .z80 snapshot into a ZX Spectrum Next .nex file.

The result starts the snapshot exactly where it was saved, with the Next set up
to behave like the original machine:

  * CPU at 3.5MHz, 48K (or 128K) display timing, RAM/IO contention enabled
  * 48K BASIC ROM paged in (or the ROM selected by the snapshot for 128K)
  * 7FFD paging locked for 48K snapshots
  * DivMMC automatic paging disabled (so RST 38 / IM 1 reaches the real ROM)
  * 50Hz video forced by default (game speed depends on the frame rate)
  * every Z80 register restored, including the alternate set, IX, IY, I, R,
    the interrupt mode, interrupt enable state and the border colour

How it starts:
  The NEX loader starts a small setup stub held in a spare 16K bank (bank 10,
  mapped at C000 by the NEX "entry bank" field). The stub configures the Next,
  then copies a short "tail" routine into a few bytes of the game's memory and
  jumps to it. The tail pages the ROM and bank 0 back in, sets the machine
  timing, restores every register from a block stored with it, and jumps to
  the snapshot's PC.

  By default the tail goes into the 48K printer buffer (0x5B00) if those bytes
  are all zero in the snapshot, otherwise just below the snapshot's stack
  pointer. The tail's bytes stay in memory after the game starts, so the tail
  location must be memory the game never uses. Check this for each game, or
  choose a location with --tail.

Usage:
  python z80tonex.py game.z80 [-o game.nex] [--tail ADDR] [--allow-60hz]

48K and 128K snapshots (128K builds run on hardware: Crystal Kingdom Dizzy, Rainbow Islands,
Everyone's a Wally, Commando). The main CLI is `python nexclash.py convert` (same options).
"""

import argparse
import os
import struct
import sys

STUB_BANK = 10          # spare 16K bank for the setup stub (outside the 128K banks)
STUB_ORG = 0xC000       # entry bank is mapped at C000..FFFF by the loader
STUB_PAGE_HI = 21      # upper 8K page of the stub bank (mapped at E000 by the loader)
STUB_PAGE_LO = 20      # lower 8K page of the stub bank (mapped at C000 by the loader)
STUB_SP = 0xDFFE       # top of the stub's 8K page (C000-DFFF)
ROM48_BANK = 47         # Sinclair's 48K ROM, the source of the whole alt ROM image (pages 94/95, the last
                        # bank of a 768K Next); read only by the stub, before the game starts
ROM128_0_BANK = 46      # the 128K editor ROM (ROM 0), source of alt ROM image 0 for builds that set
                        # patch.altrom0 (pages 92/93; read only by the stub)
ALTROM_FILL = 'whole'   # alt ROM image 1 = Sinclair's ROM + the build's bytes (2026-11-04, docs/REFACTOR.md 1).
                        # 'rom3' = the fill before it (the system ROM3, NextZXOS's, + the hook bytes only):
                        # `nexclash.py ... --altrom-fill rom3` reproduces those builds for the records


# --------------------------------------------------------------------------
# .z80 snapshot reader
# --------------------------------------------------------------------------

class Z80Snapshot:
    def __init__(self, path):
        data = open(path, 'rb').read()
        h = data[:30]
        self.a, self.f = h[0], h[1]
        self.bc = h[2] | h[3] << 8
        self.hl = h[4] | h[5] << 8
        pc = h[6] | h[7] << 8
        self.sp = h[8] | h[9] << 8
        self.i = h[10]
        flags12 = h[12] if h[12] != 255 else 1
        self.r = (h[11] & 0x7F) | ((flags12 & 1) << 7)
        self.border = (flags12 >> 1) & 7
        compressed_v1 = bool(flags12 & 0x20)
        self.de = h[13] | h[14] << 8
        self.bc_ = h[15] | h[16] << 8
        self.de_ = h[17] | h[18] << 8
        self.hl_ = h[19] | h[20] << 8
        self.a_, self.f_ = h[21], h[22]
        self.iy = h[23] | h[24] << 8
        self.ix = h[25] | h[26] << 8
        self.iff1 = 1 if h[27] else 0
        self.iff2 = 1 if h[28] else 0
        self.im = h[29] & 3
        self.issue2 = (h[29] >> 2) & 1

        self.is128 = False
        self.port7ffd = 0
        self.port1ffd = 0
        self.ay_regs = [0] * 16
        self.ay_last = 0
        self.banks = {}          # 16K bank number -> bytes

        if pc != 0:
            # version 1: 48K only, one 48K block
            self.version = 1
            self.pc = pc
            body = data[30:]
            if compressed_v1:
                if body.endswith(b'\x00\xED\xED\x00'):
                    body = body[:-4]
                ram = self._decompress(body)
            else:
                ram = body
            if len(ram) < 49152:
                raise ValueError('48K block is too short (%d bytes)' % len(ram))
            ram = ram[:49152]
            self.banks = {5: ram[0:16384], 2: ram[16384:32768], 0: ram[32768:49152]}
        else:
            ext_len = data[30] | data[31] << 8
            ext = data[32:32 + ext_len]
            self.version = 2 if ext_len == 23 else 3
            self.pc = ext[0] | ext[1] << 8
            hw = ext[2]
            if self.version == 2:                       # 3, 4 as the format says; Pentagon, +3, +2 and +2A as in version 3
                self.is128 = hw in (3, 4, 7, 9, 12, 13)
            else:
                self.is128 = hw in (4, 5, 6, 7, 9, 12, 13)
            if hw in (7, 12, 13) and self.version == 3 and ext_len >= 55:
                self.port1ffd = ext[54]
            if self.is128:
                self.port7ffd = ext[3]
                self.ay_last = ext[6]
                self.ay_regs = list(ext[7:23])
            j = 32 + ext_len
            while j < len(data):
                blen = data[j] | data[j + 1] << 8
                page = data[j + 2]
                j += 3
                if blen == 0xFFFF:
                    block = data[j:j + 16384]
                    j += 16384
                else:
                    block = self._decompress(data[j:j + blen])
                    j += blen
                if len(block) != 16384:
                    raise ValueError('page %d decompressed to %d bytes' % (page, len(block)))
                if self.is128:
                    if 3 <= page <= 10:
                        self.banks[page - 3] = block
                else:
                    bank = {8: 5, 4: 2, 5: 0}.get(page)
                    if bank is not None:
                        self.banks[bank] = block
            needed = range(8) if self.is128 else (5, 2, 0)
            missing = [b for b in needed if b not in self.banks]
            if missing:
                raise ValueError('snapshot is missing RAM banks %s' % missing)

    @staticmethod
    def _decompress(src):
        out = bytearray()
        i = 0
        n = len(src)
        while i < n:
            if src[i] == 0xED and i + 3 < n and src[i + 1] == 0xED:
                out += bytes([src[i + 3]]) * src[i + 2]
                i += 4
            else:
                out.append(src[i])
                i += 1
        return bytes(out)

    def read(self, addr):
        """Read a byte from the 64K address space as paged at snapshot time."""
        if addr < 0x4000:
            return None
        if addr < 0x8000:
            return self.banks[5][addr - 0x4000]
        if addr < 0xC000:
            return self.banks[2][addr - 0x8000]
        top = (self.port7ffd & 7) if self.is128 else 0
        return self.banks[top][addr - 0xC000]


SNAPSHOT_TYPES = ('.z80', '.szx', '.sna')


def load_snapshot(path):
    """Any start state the converter's commands take (`auto` and `convert` read it with SkoolKit's Snapshot.get) as a
    Z80Snapshot: a .z80 as it is; a .szx or .sna through Snapshot.get, with the fields read here (registers, pc, sp, is128,
    port7ffd, banks, read()). A .szx read as a .z80 came out as "48K block is too short" (the_sentinel B1: the ROM path
    check, the hook spans). Another file type: ValueError naming the types."""
    ext = os.path.splitext(path)[1].lower()
    with open(path, 'rb') as f:
        data = f.read()
    magic = data[:4]
    if ext == '.z80' and magic != b'ZXST':
        return Z80Snapshot(path)
    if ext not in SNAPSHOT_TYPES:
        raise ValueError('%s: not a snapshot the converter reads (%s)' % (os.path.basename(path), ' / '.join(SNAPSHOT_TYPES)))
    from skoolkit.snapshot import Snapshot
    try:
        s = Snapshot.get(data, 'szx' if magic == b'ZXST' else ext[1:])     # by content: a .szx named .z80 too
    except Exception as e:      # noqa: BLE001 - SkoolKit's own errors: the file is named instead
        raise ValueError('%s: SkoolKit could not read it as a snapshot (%s)' % (os.path.basename(path), e))
    z = Z80Snapshot.__new__(Z80Snapshot)
    z.version = 'szx' if magic == b'ZXST' else ext[1:]
    for k in ('a', 'f', 'bc', 'de', 'hl', 'sp', 'pc', 'i', 'ix', 'iy', 'im', 'iff1', 'iff2'):
        setattr(z, k, getattr(s, k))
    z.r, z.border = s.r & 0xFF, s.border & 7
    z.a_, z.f_, z.bc_, z.de_, z.hl_ = s.a2, s.f2, s.bc2, s.de2, s.hl2
    z.issue2, z.port1ffd, z.ay_regs, z.ay_last = 0, 0, list(getattr(s, 'ay', None) or [0] * 16)[:16], 0
    z.is128 = s.machine != '48K'
    if z.is128:
        z.port7ffd = s.out7ffd & 0xFF
        z.banks = {b: bytes(s.memory.banks[b]) for b in range(8)}
    else:
        ram = bytes(s.ram(-1))
        z.port7ffd, z.banks = 0, {5: ram[0:16384], 2: ram[16384:32768], 0: ram[32768:49152]}
    return z


# --------------------------------------------------------------------------
# Minimal Z80/Z80N encoder helpers
# --------------------------------------------------------------------------

def w16(v):
    return bytes([v & 0xFF, (v >> 8) & 0xFF])


def nextreg(reg, val):              # NEXTREG reg,val
    return bytes([0xED, 0x91, reg, val & 0xFF])


def nextreg_a(reg):                 # NEXTREG reg,A
    return bytes([0xED, 0x92, reg])


def read_nextreg(reg):              # A = NextReg[reg]
    return (b'\x01' + w16(0x243B) +      # LD BC,$243B
            bytes([0x3E, reg]) +         # LD A,reg
            b'\xED\x79' +                # OUT (C),A
            b'\x04' +                    # INC B  -> BC = $253B
            b'\xED\x78')                 # IN A,(C)


def out_port(port, val):            # LD BC,port / LD A,val / OUT (C),A
    return b'\x01' + w16(port) + bytes([0x3E, val & 0xFF]) + b'\xED\x79'


# --------------------------------------------------------------------------
# Tail routine (runs from game memory, restores the CPU state)
# --------------------------------------------------------------------------

def build_tail(snap, org, slot1=None, altrom=False, ram_slot1_after_alt=False, rom=False, rom0=False):
    """Return (tail bytes, offset of the NextReg $08 value byte, offset of restore label,
    register block or None).

    slot1 = (page, regblock_addr) selects the compact tail used when a patch keeps
    its code in a RAM page mapped at 0x2000-0x3FFF (MMU slot 1): the border, I and
    interrupt mode are set by the stub instead, the register block lives in that
    page (the stub writes it), and the tail maps the page in after the legacy ROM
    paging writes (which reset slots 0-1 to ROM).
    altrom=True (with slot1): the register block is in the alt ROM (image 1, filled by the
    stub) and the tail enables it with NEXTREG $8C,$80 instead of mapping a RAM page.
    rom=True (tail_in_rom): the tail itself runs from alt ROM image 1 (the stub writes it there and enables the alt
    ROM before jumping to it), so it takes the $08 value in E (LD A,E / NEXTREG $08,A) and has no byte to patch:
    the offset returned is None.
    rom0=True (with rom, tail_in_rom0): a 128K snapshot with ROM 0 paged. The paging writes keep ROM3 (image 1 stays
    under the PC); the tail ends 'LD SP,SP-2 / EI / NEXTREG $8E,0' (ROM 0 again, with the game's bank, screen and lock
    as they are: $8E writes always change the ROM) and the next fetch is ROM 0's own RET just after it, which
    takes the game's PC from the two bytes below its SP (convert puts it there)."""
    code = bytearray()

    # Paging: select ROM and bank at C000. On the Next this also remaps MMU6/7,
    # which pages the stub bank out and the game's bank back in.
    if snap.is128:
        v7ffd = snap.port7ffd
        if snap.port1ffd:
            v1ffd = snap.port1ffd                 # +2A/+3 snapshot: use its own value
        else:
            # 128K: 7FFD bit 4 picks the 128 editor ROM (Next ROM 0) or 48 BASIC (ROM 3)
            v1ffd = 0x04 if v7ffd & 0x10 else 0x00
    else:
        v1ffd = 0x04            # ROM 3 (48K BASIC) = 1FFD bit 2 + 7FFD bit 4
        v7ffd = 0x30            # bit 4: ROM select, bit 5: lock paging, bank 0 at C000
    if rom0:
        v7ffd, v1ffd = v7ffd | 0x10, v1ffd | 0x04
    code += out_port(0x1FFD, v1ffd)
    code += out_port(0x7FFD, v7ffd)

    # Peripheral 3 ($08): value is computed by the stub and patched in here (in ROM: handed over in E).
    if rom:
        code += b'\x7B\xED\x92\x08'           # LD A,E / NEXTREG $08,A
        p3_off = None
    else:
        code += b'\xED\x91\x08'
        p3_off = len(code)
        code += b'\x00'

    # Display timing, after the paging writes (VHDL 3.01.09: 48K timing does NOT stop
    # 7FFD/1FFD decoding; the 7FFD write above, bit 5, is what locks 48K paging).
    timing = 0x02 if snap.is128 else 0x01
    code += nextreg(0x03, 0x80 | (timing << 4) | 0x03)

    if slot1 is not None:
        if altrom:
            code += nextreg(0x8C, 0x80)                   # alt ROM on for reads (low nibble 0)
        if not altrom or ram_slot1_after_alt:
            code += nextreg(0x51, slot1[0])               # patch page into slot 1
    else:
        # Border (port FE bits 0-2; MIC/EAR bits left at 0)
        code += bytes([0x3E, snap.border, 0xD3, 0xFE])    # LD A,b / OUT ($FE),A
        # I register and interrupt mode
        code += bytes([0x3E, snap.i, 0xED, 0x47])         # LD A,i / LD I,A
        code += {0: b'\xED\x46', 1: b'\xED\x56', 2: b'\xED\x5E'}[snap.im]

    restore_off = len(code)
    # LD SP,regblock  (address patched below once the code length is known)
    code += b'\x31\x00\x00'
    sp_fix = len(code) - 2
    # alternate set
    code += b'\xC1\xD1\xE1'          # POP BC / POP DE / POP HL
    code += b'\xD9'                  # EXX
    code += b'\xF1'                  # POP AF
    code += b'\x08'                  # EX AF,AF'
    # index registers and main set
    code += b'\xDD\xE1\xFD\xE1'      # POP IX / POP IY
    code += b'\xC1\xD1\xE1'          # POP BC / POP DE / POP HL
    # R register: set it so it reads correctly when the game's first
    # instruction is fetched. Fetches after LD R,A: POP AF, LD SP, [EI], JP = 3 or 4
    fetches = 4 if snap.iff1 else 3
    if rom0:
        fetches = 6                              # POP AF, LD SP, EI, NEXTREG (2), RET
    r_set = ((snap.r - fetches) & 0x7F) | (snap.r & 0x80)
    code += bytes([0x3E, r_set, 0xED, 0x4F])     # LD A,r / LD R,A
    code += b'\xF1'                              # POP AF
    if rom0:
        code += b'\x31' + w16(snap.sp - 2)       # LD SP,game SP - 2 (the game's PC there)
        code += b'\xFB'                          # EI (takes effect after the NEXTREG: ROM 0 by then)
        code += b'\xED\x91\x8E\x00'              # NEXTREG $8E,0: ROM 0; ROM 0's RET follows
    else:
        code += b'\x31' + w16(snap.sp)           # LD SP,game SP
        if snap.iff1:
            code += b'\xFB'                      # EI (takes effect after the JP)
        code += b'\xC3' + w16(snap.pc)           # JP game PC

    regblock_addr = org + len(code) if slot1 is None else slot1[1]
    code[sp_fix:sp_fix + 2] = w16(regblock_addr)

    def pair(hi, lo):
        return bytes([lo, hi])
    regs = bytearray()
    regs += w16(snap.bc_) + w16(snap.de_) + w16(snap.hl_)
    regs += pair(snap.a_, snap.f_)
    regs += w16(snap.ix) + w16(snap.iy)
    regs += w16(snap.bc) + w16(snap.de) + w16(snap.hl)
    regs += pair(snap.a, snap.f)
    if slot1 is not None:
        return bytes(code), p3_off, restore_off, bytes(regs)
    code += regs
    return bytes(code), p3_off, restore_off, None


# --------------------------------------------------------------------------
# Setup stub (runs from the entry bank at C000)
# --------------------------------------------------------------------------

def rom48():
    """Sinclair's 48K ROM (SkoolKit's copy; never in this repo)."""
    from skoolkit import ROM48, read_bin_file
    return bytes(read_bin_file(ROM48, 16384))


def rom128_0():
    """The 128K editor ROM, ROM 0 (SkoolKit's copy): NOT NextZXOS's ROM0, which the Next pages as ROM 0."""
    from skoolkit import ROM128, read_bin_file
    return bytes(read_bin_file(ROM128[0], 16384))


def rom128_1():
    """The 128K's second ROM (SkoolKit's copy): what a 128K game reads below 0x4000 in play. It differs from the 48K's in a few
    bytes (0x004B, 0x0B52, 0x1349, 0x1B7D, 0x1BF4, 0x2646) and from 0x386E on."""
    from skoolkit import ROM128, read_bin_file
    return bytes(read_bin_file(ROM128[1], 16384))


def whole_rom(patch):
    """The ROM an altrom_whole() build brings: Sinclair's 48K one, or the 128K's second for a patch with rom128 = True (its game reads ROM bytes as
    numbers past 0x0B51), with patch.rom_bytes = {address: bytes} in it: a second part's code, where the game reads and runs no ROM. The build's own
    bytes lo..hi go over it."""
    rom = bytearray(rom128_1() if getattr(patch, 'rom128', False) else rom48())
    for a, b in getattr(patch, 'rom_bytes', {}).items():
        rom[a:a + len(b)] = b
    if len(rom) != 0x4000:
        raise ValueError('patch.rom_bytes leaves the ROM')
    return bytes(rom)


def altrom0(patch):
    """(lo, hi) when the stub fills alt ROM image 0 (what a 128K game sees with ROM 0 selected) from the
    128K editor ROM + the build's bytes lo..hi of patch.page: patch.altrom0 on any alt ROM build of the new
    fill, whether image 1 takes Sinclair's ROM as its source (altrom_whole) or is the build's own complete image
    (altrom (0x2000, 0x4000) + altrom_low): image 0 does not depend on that choice. The legacy pin (ALTROM_FILL
    'rom3') never fills it. Target Renegade reads its sound data at 0x3500 there; the Next's own ROM0 has other
    bytes."""
    a0 = getattr(patch, 'altrom0', None)
    if a0 is None or getattr(patch, 'altrom', None) is None or ALTROM_FILL == 'rom3':
        return None
    return tuple(a0)


# Where NextZXOS's ROM 3, the ROM under a build that brings none, holds other code than Sinclair's 48K ROM (ranges with up to 24 equal bytes
# between; 0x004B, the interrupt's CALL, left out: it ends in the same routine). A game that goes on into BASIC there runs into other code: at
# 0x1B76, the statement loop, it is filler. Up to 0x386D: behind it Sinclair's ROM is empty
ROM3_OTHER = tuple((int(r[:4], 16), int(r[5:], 16)) for r in (
    '0002-0022 0067-0073 04AA-04C1 0550-0553 0605-09BF 0A33-0A49 0B52-0B55 0C6C-0C85 0CA7-0CB5 0EAC-0EB1 0ECD-0ED8 0FA7-1000 1059-107E 10A8-10AE '
    '1197-1390 1555-15BF 165B-168E 1793-187C 191C-1924 194C-1959 1979-197F 19B9-19F2 1A48-1C00 1C38-1C38 1C6D-1C78 1CDC-1E78 1EA1-1F39 1F5F-1FDE '
    '2089-209F 20C1-21D5 24FC-250D 253B-253E 2558-25B2 25F6-2693 26B1-2A51 2AA4-2AB9 2B04-2D4E 2E25-2E37 2F01-2F17 3029-303B 30DE-30E6 3200-3200 '
    '3223-323E 32C5-32DC 3339-335A 3374-3393 33B9-3438 34B3-34E6 35C2-35C7 361F-3644 3678-3678').split())
BASIC_FRAME = (0x1B76, 0x1303, 0x2D2B, 0x3365)           # return addresses BASIC's ROM pushes itself: the statement loop, the main loop, USR, the calculator


def rom_start(snap, pc=None, sp=None, read=None):
    """How the start of this snapshot hangs on the 48K ROM under it -> ([address], [address]): the ROM code that runs before the game's own does
    (the start itself, then the return addresses above it on the stack up to the first in RAM) and is other code in NextZXOS's ROM: such a build does
    not get past its title without Sinclair's ROM; and the return addresses into BASIC deeper down, under the game's own: they matter only if the
    game itself ever returns to BASIC. 128K: with ROM 1 selected. pc, sp, read: the state a build really starts in, where that is not the snapshot's."""
    if snap.is128 and not snap.port7ffd & 0x10:
        return [], []
    other = lambda w: any(a < w + 4 and w <= b for a, b in ROM3_OTHER)                      # noqa: E731
    pc, a, read = snap.pc if pc is None else pc, snap.sp if sp is None else sp, read or snap.read
    words = []
    while len(words) < 16 and 0x4000 <= a < 0xFFFF:
        words.append(read(a) | read(a + 1) << 8)
        a += 2
    first, rest = [], list(words)
    if pc < 0x4000:
        first = [pc]
        # inside the interrupt routine its own saved registers lie on top: no return addresses (Cauldron: AF 0x155C)
        del rest[:next((k for a, b, k in ((0x39, 0x39, 1), (0x3A, 0x48, 2), (0x49, 0x49, 3), (0x4A, 0x4D, 4), (0x4E, 0x4E, 3), (0x4F, 0x4F, 2), (0x50, 0x50, 1)) if a <= pc <= b), 0)]
        rom, was = rom48(), 0x38 <= pc <= 0x52                   # the first word under the interrupt routine is where it came, wherever that was
        while rest and 0x100 <= rest[0] < 0x4000:               # not-address: below it the ROM has restarts and tables
            w = rest.pop(0)
            if not was and w not in BASIC_FRAME and rom[w - 1] & 0xC7 != 0xC7 and rom[w - 3] != 0xCD and rom[w - 3] & 0xC7 != 0xC4:
                continue                                        # no CALL or RST stands before it: a register the ROM saved (HL' 0x2758)
            was = False
            first.append(w)
            if first[-1] == 0x1303:                             # the main loop: the bottom of BASIC's stack
                break
    return [w for w in first if other(w)], [w for w in rest if w in BASIC_FRAME and other(w)] if not any(other(w) for w in first) else []


ROM3_KEYS = 0x386E, b'\xC3\xBF\x02'     # not-address: where NextZXOS's interrupt routine calls (0x004A), and the JP 0x02BF its ROM has there
PLAIN_ROM = None             # 'sinclair', '128' (both of the 128K's ROMs): the record's "plain_rom" of the game being built (buildcore), where a run showed the need and no byte does


def plain_patch(snap, tail=None, keep_printer_buffer=False):
    """The patch a plain build of this snapshot gets when none is given: Sinclair's ROM as its own where the start hangs on it (rom_start()) or
    the game's record says so (PLAIN_ROM; '128': both of the 128K's ROMs), else None. convert() and nextboot.check() ask it alike."""
    if PLAIN_ROM not in (None, 'sinclair', '128'):
        raise ValueError('the record\'s plain_rom is %r, not sinclair or 128' % PLAIN_ROM)
    if PLAIN_ROM == '128':
        from .tailplace import Plain128
        patch = Plain128(keep_printer_buffer)
        patch.tail_addr = tail
        return patch
    if not rom_start(snap)[0] and PLAIN_ROM is None:
        return None
    from .tailplace import PlainAltrom
    patch = PlainAltrom(keep_printer_buffer)
    patch.tail_addr, patch.sinclair_rom = tail, True
    return patch


def rom_note(snap, found=None):
    """rom_start() (or found, its answer) in words for a report, or None."""
    now, later = found or rom_start(snap)
    hx = lambda ws: ', '.join('0x%04X' % w for w in ws[:4])                                    # noqa: E731
    if now:
        return ('the start goes on through ROM code that NextZXOS\'s 48K ROM does not have (%s): a build must bring Sinclair\'s ROM (the plain build does; '
                'an engine: patch.altrom, card patch.whole-altrom-image)' % hx(now))
    if later:
        return 'return addresses into BASIC stand deeper on the stack (%s): without Sinclair\'s ROM it goes wrong only if the game itself returns to BASIC' % hx(later)
    return None


def altrom_whole(patch):
    """True when the stub writes alt ROM image 1 from Sinclair's ROM (bank ROM48_BANK) + the build's bytes
    lo..hi: every alt ROM build, except one that already writes all of 0x0000-0x3FFF itself (altrom =
    (0x2000, 0x4000) + altrom_low: Cauldron, unchanged) and the old builds (ALTROM_FILL 'rom3')."""
    alt = getattr(patch, 'altrom', None)
    if getattr(patch, 'sinclair_rom', False):                    # a build that needs Sinclair's bytes: the record's pin does not reach it
        return True
    if alt is None or ALTROM_FILL == 'rom3':
        return False
    return not (tuple(alt) == (0x2000, 0x4000) and getattr(patch, 'altrom_low', None))


# NextZXOS v2.10 (System/Next 26.11) replaces some ROM3 instructions with NEXTREG $8C,$80 trampolines into its own alt
# ROM, and points PLOT/POINT/DRAW/CIRCLE at new layer-aware code that ends in one. A 'rom3' fill copies those into alt image
# 1, where they no longer switch anything: BEEPER (0x03C1) then runs JP (IX) into RAM (Cyclone hangs). After the copy the
# stub puts v2.09's bytes back at each site whose RUNNING ROM3 holds exactly v2.10's: on v2.09 nothing matches and the
# image is unchanged. Every v2.09 sequence here is also Sinclair's. (site, v2.10 bytes, v2.09 bytes)
ROM3_V210_FIXUPS = (
    (0x03C1, b'\xED\x91\x8C\x80', b'\xDD\x21\xD1\x03'),                  # BEEPER: NEXTREG $8C,$80 -> LD IX,$03D1
    (0x22CB, b'\xCD\xB6\x1F', b'\xCD\x07\x23'),                          # POINT-SUB: CALL $1FB6 -> CALL STK-TO-BC
    (0x22DC, b'\xCD\xB6\x1F', b'\xCD\x07\x23'),                          # PLOT
    (0x24B7, b'\xCD\xB6\x1F', b'\xCD\x07\x23'),                          # DRAW-LINE
    (0x232D, b'\x00\xCD\xE5\x2B', b'\xEF\x2A\x3D\x38'),                  # CIRCLE: CALL $2BE5 -> RST 28 / abs / re-stack / end
    (0x2408, b'\x21\x7D\x5C\xCD\x63\x18', b'\x3A\x7D\x5C\xCD\x28\x2D'),  # DRAW arcs: LD HL,COORDS / CALL $1863
    (0x2413, b'\x21\x7E\x5C\xCD\x63\x18', b'\x3A\x7E\x5C\xCD\x28\x2D'),  #   -> LD A,(COORDS) / CALL STACK-A
    (0x2441, b'\x21\x7D\x5C\xCD\x63\x18', b'\x3A\x7D\x5C\xCD\x28\x2D'),
    (0x2450, b'\x21\x7E\x5C\xCD\x63\x18', b'\x3A\x7E\x5C\xCD\x28\x2D'),
    (0x2464, b'\x21\x7D\x5C\xCD\x63\x18', b'\x3A\x7D\x5C\xCD\x28\x2D'),
    (0x246E, b'\x21\x7E\x5C\xCD\x63\x18', b'\x3A\x7E\x5C\xCD\x28\x2D'),
)


def rom3_fixups(img, rom3):
    """img (alt image 1 after the ROM3 copy, a bytearray) with ROM3_V210_FIXUPS applied as the stub applies them: only
    where rom3 (the running ROM3) holds a site's v2.10 bytes exactly. For the models (nextboot.alt_image)."""
    for at, new, old in ROM3_V210_FIXUPS:
        if bytes(rom3[at:at + len(new)]) == new:
            img[at:at + len(old)] = old
    return img


def rom3_fixup_sites(lo, hi, low=None):
    """The ROM3_V210_FIXUPS entries a 'rom3' fill still needs: those with a byte the build does not write itself
    (outside lo..hi, and outside 0x0000-0x1FFF when altrom_low supplies that half). A build that writes the whole
    image (lo..hi = 0x2000..0x4000 + low: Cauldron, Knight Tyme, Spellbound) needs none and its stub is unchanged."""
    def own(a):
        return lo <= a < hi or (low is not None and a < 0x2000)
    return tuple(x for x in ROM3_V210_FIXUPS if not all(own(a) for a in range(x[0], x[0] + len(x[2]))))


def rom3_fixup_code(addr, sites=ROM3_V210_FIXUPS):
    """Z80 for the fix-up sites (ROM3_V210_FIXUPS), run at addr right after the ROM3 copy (NR $8C=$C0: reads come
    from the running ROM3, writes go to alt image 1) and before the build's bytes go over it: per site, compare, and
    write v2.09's bytes on a full match. No stack (slots 6/7 are remapped there). Falls through to the byte after
    its table; no sites, no code. Source (sjasmplus), as these bytes:
        fix:  LD HL,table
        next: LD E,(HL) / INC HL / LD D,(HL) / INC HL / LD A,(HL) / INC HL   ; DE = site, A = length (0 ends)
              OR A / JR Z,done / LD C,A / LD B,A
        cmp:  LD A,(DE) / CP (HL) / JR NZ,miss / INC DE / INC HL / DJNZ cmp ; the running ROM3 against v2.10's
              LD A,E / SUB C / LD E,A / JR NC,$+3 / DEC D / LDIR / JR next   ; matched: v2.09's bytes over the copy
        miss: LD A,B / ADD A,C / ADD A,L / LD L,A / JR NC,next / INC H / JR next   ; skip the rest of the entry
        done: JP <after the table>
        table: per site DW site / DB length / DB v2.10 bytes / DB v2.09 bytes; DW 0 / DB 0"""
    if not sites:
        return b''
    table = b''.join(w16(at) + bytes((len(new),)) + new + old for at, new, old in sites) + b'\x00\x00\x00'
    body = bytes.fromhex('5E2356237E23B7281D4F471ABE200E132310F87B915F30011' '5EDB018E3788185' '6F30DD2418DA')
    code = b'\x21' + w16(addr + 3 + len(body) + 3) + body      # LD HL,table
    code += b'\xC3' + w16(addr + len(code) + 3 + len(table))   # done: JP past the table
    return code + table


def _img0_fill(img0, page, first=False):
    """altrom_fill's alt image 0: ROM 0 selected, the 128K editor ROM from bank ROM128_0_BANK, then bytes lo0..hi0 of
    the page. first: before image 1, so write mode is turned on here."""
    c = out_port(0x1FFD, 0x00) + out_port(0x7FFD, 0x00)          # ROM 0 = alt image 0
    if first:
        c += nextreg(0x8C, 0xC0)
    for k in range(2):
        c += nextreg(0x55, 2 * ROM128_0_BANK + k)
        c += b'\x21\x00\xA0\x11' + w16(0x2000 * k) + b'\x01\x00\x20\xED\xB0'
    c += nextreg(0x55, page)
    if img0[1] > img0[0]:
        c += b'\x21' + w16(0xA000 + img0[0] - 0x2000) + b'\x11' + w16(img0[0]) + b'\x01' + w16(img0[1] - img0[0])
        c += b'\xED\xB0'
    return c


def altrom_fill(org, page, lo, hi, low=None, whole=False, img0=None, img1_last=False):
    """Stub code (assembled for address org in the stub page at C000) that fills alt ROM image 1:
    ROM3 (48K BASIC) copied 0x0000-0x3FFF in write mode ($8C bits 7+6), then bytes lo..hi-1 of
    RAM page `page` (the patch image of 0x2000-0x3FFF) written over it, then, with `low`
    (patch.altrom_low: a RAM page holding an image of 0x0000-0x1FFF), all of 0x0000-0x1FFF from that
    page. With lo..hi = 0x2000..0x4000 and `low` the image no longer depends on the system ROM3,
    which is NextZXOS's, not Sinclair's (BRIEFING C2 #5; Cauldron's hooks in ROM routines below
    0x2000). whole=True (the default, altrom_whole): the first copy is Sinclair's ROM from bank
    ROM48_BANK (pages 94/95, two 8K copies through slot 5) instead of the system ROM3, so every byte of
    0x0000-0x3FFF comes from the build: NextZXOS's ROM3 sends IM 1 (0x004A CALL 0x386E) and the UDG print
    (0x0B52 JP 0x387E) into the hook area (Starquake). img0 = (lo0, hi0) (altrom0): then alt image 0
    too, ROM 0 selected (1FFD = 0, 7FFD = 0): the 128K editor ROM from bank ROM128_0_BANK, then bytes
    lo0..hi0 of the page. $8C is left at 0 (the tail enables reads). The legacy 1FFD/7FFD writes that select ROM3
    remap MMU slots 6/7 (where the stub runs), so the routine runs from an alias of the stub page in
    slot 4, with the patch page in slot 5 as the copy source, restores slots 6/7 and jumps back; no
    stack use in between. img1_last (tail_in_rom, with img0): image 0 is filled first, so ROM3 (image 1) is the one
    selected at the end, where the start-up tail then runs."""
    c = bytearray()
    c += nextreg(0x54, STUB_PAGE_LO) + nextreg(0x55, page)
    c += b'\xC3' + w16(org + len(c) + 3 - 0x4000)               # JP into the slot-4 alias
    c += read_nextreg(0x08) + b'\xF6\x80' + nextreg_a(0x08)     # OR $80: unlock 7FFD paging
    if img0 is not None and img1_last:
        c += _img0_fill(img0, page, True)
        img0 = None
    c += out_port(0x1FFD, 0x04) + out_port(0x7FFD, 0x10)         # ROM3 (alt image 1)
    c += nextreg(0x8C, 0xC0)                                     # alt ROM write mode
    if whole:                                                    # Sinclair's ROM, 8K at a time
        for k in range(2):
            c += nextreg(0x55, 2 * ROM48_BANK + k)
            c += b'\x21\x00\xA0\x11' + w16(0x2000 * k) + b'\x01\x00\x20\xED\xB0'
        c += nextreg(0x55, page)
    else:
        c += b'\x21\x00\x00\x11\x00\x00\x01\x00\x40\xED\xB0'   # LD HL,0 / LD DE,0 / LD BC,$4000 / LDIR
        c += rom3_fixup_code(org + len(c) - 0x4000, rom3_fixup_sites(lo, hi, low))   # NextZXOS v2.10 (slot-4 alias)
    if hi > lo:  # zero-length LDIR would copy 65536 bytes
        c += b'\x21' + w16(0xA000 + lo - 0x2000) + b'\x11' + w16(lo) + b'\x01' + w16(hi - lo) + b'\xED\xB0'
    if low is not None:
        c += nextreg(0x55, low) + b'\x21\x00\xA0\x11\x00\x00\x01\x00\x20\xED\xB0'
    if img0 is not None:
        c += _img0_fill(img0, page)
    c += nextreg(0x8C, 0x00)
    c += nextreg(0x56, STUB_PAGE_LO) + nextreg(0x57, STUB_PAGE_HI)
    c += b'\xC3' + w16(org + len(c) + 3)                          # JP back to C000 space
    c += nextreg(0x54, 4) + nextreg(0x55, 5)                      # bank 2 back in slots 4/5
    return bytes(c)


def build_stub(snap, tail, tail_addr, p3_off, force50, setup_call=None, slot1=None, regs=None, altrom=None,
               printer=None, altrom_low=None, altrom_whole=False, altrom0=None, tail_rom=False, maker=None, early_printer=False):
    """maker: the page of the start-up picture maker (startpics.py), called once before the setup.
    tail_rom (tail_in_rom): tail_addr is in alt ROM image 1 (0x2000-0x3FFF, inside the patch page's altrom
    range): the tail is copied into the page with the register block, before the alt ROM is filled, and the stub
    ends LD E,A / NEXTREG $8C,$80 / JP tail."""
    code = bytearray()
    code += b'\xF3'                          # DI
    code += b'\x31' + w16(STUB_SP)           # LD SP,$FFFE
    code += nextreg(0x07, 0x00)              # CPU 3.5MHz

    # Peripheral 2 ($06): clear bit 4 (DivMMC automatic paging)
    code += read_nextreg(0x06) + b'\xE6\xEF' + nextreg_a(0x06)       # AND $EF
    # Unmap DivMMC memory: OUT ($E3),0
    code += b'\xAF\xD3\xE3'                                           # XOR A / OUT ($E3),A

    if JOYSTICK is not None:
        # the NXC joystick option's build (nexclash/joystick): joystick 1's mode and the 50 Hz bit in one write
        from . import joystick
        code += joystick.stub_code(JOYSTICK, force50)
    elif force50:
        # Peripheral 1 ($05): clear bit 2 -> 50Hz
        code += read_nextreg(0x05) + b'\xE6\xFB' + nextreg_a(0x05)   # AND $FB

    # Sprites, Layer 2 and hardware IM2 off (normally already off after NEXLOAD)
    code += nextreg(0x15, 0x00)
    code += out_port(0x123B, 0x00)
    code += nextreg(0xC0, 0x00)

    # 128K: restore AY registers now (the ports are always available)
    if snap.is128:
        for reg, val in enumerate(snap.ay_regs):
            code += out_port(0xFFFD, reg)
            code += out_port(0xBFFD, val)
        code += out_port(0xFFFD, snap.ay_last)

    early_fix = None
    if maker is not None:
        from . import startpics
        if printer is not None and early_printer:     # pictures in the printer buffer: the game's bytes first
            early_fix = len(code) + 1
            code += b'\x21\x00\x00\x11' + w16(0x5B00) + b'\x01' + w16(len(printer)) + b'\xED\xB0'
        code += startpics.stub_call(maker)

    # optional patch setup routine (e.g. sprite pattern upload), in the stub bank
    if setup_call is not None:
        code += b'\xCD' + w16(setup_call)       # CALL setup

    if slot1 is not None:
        # compact tail: border, I and interrupt mode are set here, and the register
        # block is written into the slot-1 patch page (mapped at E000 for the copy)
        code += bytes([0x3E, snap.border, 0xD3, 0xFE])          # LD A,b / OUT ($FE),A
        code += bytes([0x3E, snap.i, 0xED, 0x47])               # LD A,i / LD I,A
        code += {0: b'\xED\x46', 1: b'\xED\x56', 2: b'\xED\x5E'}[snap.im]
        code += nextreg(0x57, slot1[0])
        regs_src_fix = len(code) + 1
        code += b'\x21\x00\x00'                                # LD HL,regs (patched)
        code += b'\x11' + w16(0xE000 + slot1[1] - 0x2000)       # LD DE,page copy
        code += b'\x01' + w16(len(regs))                        # LD BC,len
        code += b'\xED\xB0'                                     # LDIR
        if tail_rom:
            trom_src_fix = len(code) + 1
            code += b'\x21\x00\x00'                            # LD HL,tail (patched)
            code += b'\x11' + w16(0xE000 + tail_addr - 0x2000)   # LD DE,its place in the page
            code += b'\x01' + w16(len(tail))                     # LD BC,len
            code += b'\xED\xB0'                                 # LDIR
        code += nextreg(0x57, STUB_PAGE_HI)
        if altrom is not None:                  # (lo, hi): patch bytes of the page for the alt ROM
            fill = (STUB_ORG + len(code), slot1[0], altrom[0], altrom[1], altrom_low, altrom_whole, altrom0)
            # img1_last only when used: engines that put their own altrom_fill in place (renegade_v12's _v210) take 7
            code += altrom_fill(*fill, img1_last=True) if tail_rom else altrom_fill(*fill)

    # Peripheral 3 ($08) value for the tail:
    #   keep bit 5 (AY stereo) and bit 4 (internal speaker) from the current setting,
    #   bit 7: 1 = clear the 7FFD lock (128K unless snapshot locked it) / 0 = no change
    #          (48K stays locked by the tail's 7FFD write, bit 5; VHDL 3.01.09)
    #   bit 6: 0 = contention enabled
    #   bits 3-1: 0 (DACs, port FF read, TurboSound off)
    #   bit 0: issue 2 keyboard from the snapshot
    extra = snap.issue2
    if snap.is128 and not (snap.port7ffd & 0x20):
        extra |= 0x80
    code += read_nextreg(0x08) + b'\xE6\x30' + bytes([0xF6, extra])   # AND $30 / OR extra

    # printer (opt-in, 48K or 128K): put the snapshot's printer buffer 0x5B00-0x5BFF back. NextZXOS keeps
    # its paging routines and system variables there (SWAP 0x5B00.., BANKM 0x5B5C, BANK678 0x5B67,
    # OLDSP / TSTACK) and the .nex loader writes them AFTER loading bank 5, so a 48K game that keeps
    # data there (Match Day: icons, team names) starts with it overwritten (hardware 2026-10-20).
    prn_fix = None
    if printer is not None:
        prn_fix = len(code) + 1
        code += b'\x21\x00\x00'                  # LD HL,copy (patched)
        code += b'\x11' + w16(0x5B00)             # LD DE,0x5B00
        code += b'\x01' + w16(len(printer))       # LD BC,256
        code += b'\xED\xB0'                      # LDIR

    if tail_rom:                                 # the tail is already in alt ROM image 1, selected now
        code += b'\x5F'                          # LD E,A ($08 value)
        code += nextreg(0x8C, 0x80)              # alt ROM on for reads
        code += b'\xC3' + w16(tail_addr)         # JP tail
        code[trom_src_fix:trom_src_fix + 2] = w16(STUB_ORG + len(code))
        code += tail
        code[regs_src_fix:regs_src_fix + 2] = w16(STUB_ORG + len(code))
        code += regs
        if printer is not None:
            code[prn_fix:prn_fix + 2] = w16(STUB_ORG + len(code))
            code += printer
            if early_fix is not None:
                code[early_fix:early_fix + 2] = w16(STUB_ORG + len(code) - len(printer))
        return bytes(code)
    # copy tail into place, then patch the $08 value
    src_label_fix = len(code) + 1
    code += b'\x21\x00\x00'                      # LD HL,tail source (patched)
    code += b'\x11' + w16(tail_addr)             # LD DE,tail address
    code += b'\x01' + w16(len(tail))             # LD BC,length
    # A holds the $08 value; LDIR does not change A
    code += b'\xED\xB0'                          # LDIR
    code += b'\x32' + w16(tail_addr + p3_off)    # LD (tail+p3),A
    code += b'\xC3' + w16(tail_addr)             # JP tail
    src = STUB_ORG + len(code)
    code[src_label_fix:src_label_fix + 2] = w16(src)
    code += tail
    if slot1 is not None:
        code[regs_src_fix:regs_src_fix + 2] = w16(STUB_ORG + len(code))
        code += regs
    if printer is not None:
        code[prn_fix:prn_fix + 2] = w16(STUB_ORG + len(code))
        code += printer
        if early_fix is not None:
            code[early_fix:early_fix + 2] = w16(STUB_ORG + len(code) - len(printer))
    return bytes(code)


# --------------------------------------------------------------------------
# Tail placement
# --------------------------------------------------------------------------

def rom3_at_start(snap):
    """True when the tail's own paging writes select ROM3 (alt image 1): every 48K snapshot, and a 128K one with
    7FFD bit 4 set (and 1FFD bit 2 when the snapshot has a 1FFD). Then a tail in image 1 (tail_in_rom) stays under
    the PC through them. The 128K editor ROM (image 0) has no run of free bytes for it."""
    if not snap.is128:
        return True
    return bool(snap.port7ffd & 0x10) and (not snap.port1ffd or bool(snap.port1ffd & 0x04))


def rom0_tail_ok(snap, ret):
    """True when a 128K snapshot with ROM 0 paged (no 1FFD ROM bit) can start through tail_in_rom0: interrupts on
    (an interrupt may come at any instruction and would write the same two bytes below SP, so the program cannot
    rely on them), those two bytes in RAM, and ROM 0 holding RET (0xC9) at ret."""
    return bool(snap.is128 and not snap.port7ffd & 0x10 and not snap.port1ffd & 0x04 and snap.iff1
                and snap.sp >= 0x4002 and rom128_0()[ret] == 0xC9)


def choose_tail_addr(snap, length, requested, avoid_printer_buffer=False):
    """48K and 128K: the tail must end below 0xC000. The stub copies it while its own bank 10 is at
    C000, and the tail's first 7FFD write remaps slots 6/7, so a tail at 0xC000-0xFFFF vanishes from
    under the PC (48K too: El Capitan Trueno, tail at 0xFF97). Refused even with --tail; never chosen
    by default (boot simulation confirmed the failure)."""
    if requested is not None:
        if requested + length > 0xC000:
            raise ValueError('--tail 0x%04X: the start-up tail must end below 0xC000 (the top 16K '
                             'is swapped out by the tail\'s own 7FFD write); %s' % (requested, _TAIL_HINT))
        return requested, 'requested with --tail'
    if not avoid_printer_buffer and (not snap.is128 or 0x5B00 + length <= 0x5C00):
        if all(snap.read(a) == 0 for a in range(0x5B00, 0x5B00 + length)):
            return 0x5B00, 'printer buffer (0x5B00), all zero in the snapshot'
    addr = snap.sp - length - 16
    if addr >= 0x4000 + 6912 and addr + length <= 0xC000:
        return addr, 'below the stack pointer (0x%04X)' % snap.sp
    if snap.sp >= 0xC000:
        raise ValueError('snapshot with SP=0x%04X in the paged top 16K: no automatic place for the '
                         'start-up tail; %s' % (snap.sp, _TAIL_HINT))
    raise ValueError('could not find a place for the start-up tail; use --tail ADDR')


_TAIL_HINT = ('use --tail ADDR in 0x5B00-0xBFFF on memory the game never reads before writing '
              '(access scan: e.g. a zeroed printer buffer, dead stack, or a back buffer the game '
              'redraws; Rainbow Islands: 0x9F00)')


# --------------------------------------------------------------------------
# NEX writer
# --------------------------------------------------------------------------

BANK_FILE_ORDER = [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112))


def sp_problem(data):
    """The .nex header's SP (bytes 12-13) is the loader's stack while it loads: ROM or divMMC space resets a real Next. SP 0
    (the top of memory) and anything with two writable bytes under it from 0x4000 on pass; a file with PC 0 does not start.
    -> the fault, or None."""
    if len(data) < 16 or data[:4] != b'Next' or not (data[14] | data[15]):
        return None
    sp = data[12] | data[13] << 8
    if sp == 0 or sp >= 0x4002:
        return None
    return 'the header\'s stack pointer 0x%04X is below 0x4002: it must be in RAM while the file loads' % sp


def write_nex(path, snap, banks):
    header = bytearray(512)
    header[0:4] = b'Next'
    header[4:8] = b'V1.2'
    header[8] = 0                       # RAM required: 768K
    header[9] = len(banks)              # number of 16K banks
    header[10] = 0                      # no loading screen
    header[11] = snap.border
    header[12:14] = w16(STUB_SP)
    header[14:16] = w16(STUB_ORG)       # PC: start of the stub in the entry bank
    for b in banks:
        header[18 + b] = 1
    header[134] = 0                     # reset NextRegs to defaults before starting
    header[135:138] = bytes([3, 0, 0])  # minimum core version 3.00.00
    header[139] = STUB_BANK             # entry bank, mapped at C000
    out = bytearray(header)
    for b in BANK_FILE_ORDER:
        if b in banks:
            data = banks[b]
            out += data + bytes(16384 - len(data))
    open(path, 'wb').write(out)
    return len(out)


AUTOMAP_OFF_AT = 0x1E00     # entry-bank offset of automap_off()'s code: 0xDE00, below the stub's stack (0xDFFE)


def _automap_place(d):
    """File offset of AUTOMAP_OFF_AT in a .nex's entry bank, or ValueError for a file too short for its header."""
    from .nextboot import nex_screen_size
    if len(d) < 512 or d[:4] != b'Next':
        raise ValueError('not a .nex')
    entry = d[139]
    if entry >= 112 or not d[18 + entry]:
        raise ValueError('entry bank %d is not in the file' % entry)
    off = 512 + nex_screen_size(d[10]) + 16384 * sum(1 for b in BANK_FILE_ORDER[:BANK_FILE_ORDER.index(entry)] if d[18 + b])
    if len(d) < off + 16384:
        raise ValueError('the file ends before its entry bank %d' % entry)
    return off + AUTOMAP_OFF_AT


def automap_off_code(target):
    """DI, NextReg $0A bit 4 off (DivMMC automap from core 3.01.10), JP target: 19 bytes."""
    return b'\xF3' + read_nextreg(0x0A) + b'\xE6\xEF' + nextreg_a(0x0A) + b'\xC3' + w16(target)


def automap_off(nex):
    """A finished .nex -> the same .nex starting with DivMMC automap turned off.

    NextZXOS and NEXLOAD leave automap on (NextReg $0A bit 4; they clear only $06 bit 4, its place up to core
    3.01.05), so every IM 1 interrupt maps DivMMC over 0000-3FFF under the game (Bubbler on a Tang board,
    2026-11-20). automap_off_code() goes at AUTOMAP_OFF_AT in the entry bank and the header's PC points at it,
    so nothing of the build moves. Applied last, to every output (nexclash.py finish_outputs); idempotent.
    Refuses a window that is not zero."""
    d = bytearray(nex)
    at, pc, here = _automap_place(d), d[14] | d[15] << 8, 0xC000 + AUTOMAP_OFF_AT
    if pc == here:
        if d[at:at + 17] != automap_off_code(0)[:17]:
            raise ValueError('PC is 0x%04X but the automap code is not there' % here)
        return bytes(d)
    code = automap_off_code(pc)
    if any(d[at:at + len(code)]):
        raise ValueError('entry bank %d is not zero at 0x%04X: no room for the automap code' % (d[139], AUTOMAP_OFF_AT))
    d[at:at + len(code)] = code
    d[14:16] = w16(here)
    return bytes(d)


def automap_off_undo(nex):
    """automap_off() taken back: the build as it was before (for proving a rebuild = automap_off(the old build))."""
    d = bytearray(nex)
    at, here = _automap_place(d), 0xC000 + AUTOMAP_OFF_AT
    if (d[14] | d[15] << 8) != here:
        return bytes(d)
    code = d[at:at + 19]
    if code[:17] != automap_off_code(0)[:17]:
        raise ValueError('PC is 0x%04X but the automap code is not there' % here)
    d[14:16] = code[17:19]
    d[at:at + 19] = bytes(19)
    return bytes(d)


ALLOW_60HZ = False          # set by `nexclash.py ... --allow-60hz`: no build forces 50 Hz then
JOYSTICK = None             # nexclash/joystick.Option while an engine builds the joystick option's variant; None: unchanged


def _check_patch_data(patch):
    """Refuse patch data convert() would lose without a word: the stub bank holds the stub at 0x0000, stub_extra at
    0x1000 and hook_page_data at 0x2000, and the stub itself is written last into bank STUB_BANK. A game bank in
    extra_banks is allowed: it replaces the snapshot's (Nodes of Yesod's bank 7)."""
    extra, hook = len(patch.stub_extra), len(patch.hook_page_data)
    if extra > (0x1000 if hook else 0x3000):
        raise ValueError('stub_extra is %d bytes: %s' % (extra, 'hook_page_data at 0x2000 would overwrite it' if hook
                                                          else 'the stub bank has 0x3000 after the stub'))
    if hook > 0x2000:
        raise ValueError('hook_page_data is %d bytes: the stub bank\'s upper page holds 8192' % hook)
    for b, data in patch.extra_banks.items():
        if b == STUB_BANK:
            raise ValueError('extra_banks names bank %d, the stub\'s own (z80tonex.STUB_BANK)' % b)
        if len(data) > 16384:
            raise ValueError('extra_banks[%d] is %d bytes: a bank holds 16384' % (b, len(data)))


def convert(src, dst, tail_req=None, force50=True, quiet=False, patch=None, keep_printer_buffer=False):
    """patch (optional) is an object with:
         apply(snap)         modify snap.banks (pokes) before conversion
         stub_extra          bytes placed in the stub bank at STUB_ORG+0x1000 (setup routine)
         setup_call          address to CALL from the stub (or None)
         hook_page_data      bytes for the stub bank's upper 8K page (or b'')
         extra_banks         {bank: bytes}
         start_pictures      (optional) startpics.Recipe: these pictures are made at start-up, not carried
         uses_printer_buffer True if the tail must not go at 0x5B00
         keep_printer_buffer (optional) True: the stub restores the snapshot's 0x5B00-0x5BFF after
                             NEXLOAD (games that keep data or their stack there; 48K and 128K;
                             build_stub `printer`)
    """
    force50 = force50 and not ALLOW_60HZ
    snap = load_snapshot(src)                       # .z80, or a .szx / .sna start state
    if patch is None:
        patch = plain_patch(snap, tail_req, keep_printer_buffer)
    if patch is not None:
        patch.apply(snap)
        from .patchreads import patch_reads_problem
        found = patch_reads_problem(patch)
        if found and found[0]:
            raise ValueError(found[1])
        if found:
            print('WARNING: ' + found[1])
    avoid = bool(patch is not None and patch.uses_printer_buffer) or keep_printer_buffer
    slot1 = getattr(patch, 'slot1', None) if patch is not None else None
    altrom = getattr(patch, 'altrom', None) if patch is not None else None
    probe = build_tail(snap, 0x8000, slot1, altrom is not None, getattr(patch, 'ram_slot1_after_alt', False))[0]
    if tail_req is None and patch is not None and getattr(patch, 'tail_addr', None) is not None:
        tail_req = patch.tail_addr
    tail_rom = False
    wanted = getattr(patch, 'tail_in_rom', None) if patch is not None else None
    if tail_req is not None and tail_req == wanted and tail_req < 0x4000 and altrom is not None and slot1 is not None \
            and rom3_at_start(snap) and not getattr(patch, 'ram_slot1_after_alt', False):
        tail_addr, tail_rom = tail_req, True      # an engine that asks for it: every byte of RAM may be read before it is written
        why = 'alt ROM image 1, as the engine asks; nothing written to the game\'s memory'
    try:
        if not tail_rom:
            tail_addr, why = choose_tail_addr(snap, len(probe), tail_req, avoid)
    except ValueError:
        trom = getattr(patch, 'tail_in_rom', None) if patch is not None else None
        rom0_ret = getattr(patch, 'tail_in_rom0', None)
        if tail_req is not None or trom is None or altrom is None or slot1 is None \
                or not (rom3_at_start(snap) or (rom0_ret is not None and rom0_tail_ok(snap, rom0_ret))) \
                or getattr(patch, 'ram_slot1_after_alt', False):
            raise
        tail_addr, tail_rom = trom, True
        why = 'alt ROM image 1 (no place in RAM: SP=0x%04X); nothing written to the game\'s memory' % snap.sp
    rom0 = tail_rom and not rom3_at_start(snap)
    if rom0:
        ret = patch.tail_in_rom0
        n = len(build_tail(snap, 0x3000, slot1, True, False, True, True)[0])
        tail_addr = ret - n
        a = snap.sp - 2                                  # the game's PC below its SP, for ROM 0's RET
        for k, v in ((a, snap.pc & 255), (a + 1, snap.pc >> 8)):
            bank = {0x4000: 5, 0x8000: 2, 0xC000: snap.port7ffd & 7}[k & 0xC000]
            b = bytearray(snap.banks[bank])
            b[k & 0x3FFF] = v
            snap.banks[bank] = bytes(b)
        why = 'alt ROM image 1 ending at ROM 0\'s RET 0x%04X (no place in RAM: SP=0x%04X); the PC at SP-2' % (
            ret, snap.sp)
    max_tail = getattr(patch, 'max_tail', None) if patch is not None else None
    if max_tail is not None and len(probe) > max_tail:
        raise ValueError('start-up tail is %d bytes but only %d are free' % (len(probe), max_tail))
    tail, p3_off, restore_off, regs = build_tail(snap, tail_addr, slot1, altrom is not None,
                                                 getattr(patch, 'ram_slot1_after_alt', False), tail_rom,
                                                 *((True,) if rom0 else ()))
    if tail_rom and not (altrom[0] <= tail_addr and tail_addr + len(tail) <= min(altrom[1], 0x3D00, slot1[1])):
        raise ValueError('tail_in_rom 0x%04X: %d bytes do not fit below the register block' % (tail_addr, len(tail)))
    printer = None
    if keep_printer_buffer or getattr(patch, 'keep_printer_buffer', False):
        printer = bytes(snap.banks[5][0x1B00:0x1C00])   # bank 5 is at 0x4000 on 128K too: the same bytes back
    recipe, maker = getattr(patch, 'start_pictures', None), None
    if recipe is not None:                          # the pictures are made at start-up (startpics.py): the banks as they go out
        from . import startpics
        _check_patch_data(patch)
        if callable(getattr(recipe, 'worked', None)):               # by the finder (startauto.py), from the banks as they go out
            recipe = recipe.worked(snap.banks, patch.extra_banks)
        made, maker = startpics.install(recipe, {**snap.banks, **patch.extra_banks})
    stub = build_stub(snap, tail, tail_addr, p3_off, force50,
                      patch.setup_call if patch is not None else None, slot1, regs, altrom, printer,
                      getattr(patch, 'altrom_low', (None,))[0] if patch is not None and getattr(patch, 'altrom_low', None) else None,
                      altrom_whole(patch), altrom0(patch), tail_rom, maker, bool(recipe and recipe.printer))
    if len(stub) > 0x1000:
        raise ValueError('stub too long')

    banks = dict(snap.banks)
    bank10 = bytearray(16384)
    bank10[0:len(stub)] = stub
    if patch is not None:
        _check_patch_data(patch)
        bank10[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
        bank10[0x2000:0x2000 + len(patch.hook_page_data)] = patch.hook_page_data
        banks.update(patch.extra_banks if recipe is None else made)
    if altrom_whole(patch):
        if ROM48_BANK in banks:
            raise ValueError('bank %d holds the whole alt ROM image source (z80tonex.ROM48_BANK); the build uses it'
                             % ROM48_BANK)
        banks[ROM48_BANK] = whole_rom(patch)
    if altrom0(patch):
        if ROM128_0_BANK in banks:
            raise ValueError('bank %d holds alt image 0\'s source (z80tonex.ROM128_0_BANK); the build uses it'
                             % ROM128_0_BANK)
        banks[ROM128_0_BANK] = rom128_0()
    banks[STUB_BANK] = bytes(bank10)
    size = write_nex(dst, snap, banks)
    if maker is not None:                           # the Z80 code itself, once a build: the same bytes, and how long
        recipe.seconds = startpics.checked(banks, maker)

    if not quiet:
        kind = '128K' if snap.is128 else '48K'
        print('Snapshot : %s (version %s, %s)' % (os.path.basename(src), snap.version, kind))
        print('  PC=%04X SP=%04X  IM %d  interrupts %s  border %d' % (
            snap.pc, snap.sp, snap.im, 'enabled' if snap.iff1 else 'disabled', snap.border))
        if snap.iff1 != snap.iff2:
            print('  note: IFF1 and IFF2 differ in the snapshot; both are set to IFF1')
        print('Tail     : %d bytes at 0x%04X-0x%04X - %s' % (
            len(tail), tail_addr, tail_addr + len(tail) - 1, why))
        if not tail_rom:
            print('           these bytes stay in memory; the game must not use them')
        print('Stub     : %d bytes in bank %d' % (len(stub), STUB_BANK))
        if patch is not None:
            print('Patch    : %s' % getattr(patch, 'name', 'applied'))
        print('Video    : %s' % ('50Hz forced' if force50 else 'left as configured'))
        print('Wrote    : %s (%d bytes, %d banks)' % (dst, size, len(banks)))
    return snap, tail_addr, tail, restore_off


def main():
    ap = argparse.ArgumentParser(description='Convert a .z80 snapshot to a ZX Spectrum Next .nex file.')
    ap.add_argument('z80', help='input .z80 snapshot')
    ap.add_argument('-o', '--output', help='output .nex file (default: same name with .nex)')
    ap.add_argument('--tail', type=lambda s: int(s, 0), default=None,
                    help='address for the start-up tail (e.g. 0x5B00); must be unused by the game; '
                         '128K: must end below 0xC000')
    ap.add_argument('--allow-60hz', action='store_true',
                    help='do not force 50Hz video (the game will run faster at 60Hz)')
    args = ap.parse_args()
    dst = args.output or os.path.splitext(args.z80)[0] + '.nex'
    try:
        convert(args.z80, dst, args.tail, not args.allow_60hz)
        with open(dst, 'rb') as f:
            done = automap_off(f.read())
        with open(dst, 'wb') as f:
            f.write(done)
    except (ValueError, OSError) as e:
        sys.exit('Error: %s' % e)


if __name__ == '__main__':
    main()

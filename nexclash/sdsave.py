"""SD save: a program's tape SAVE / LOAD goes to a .TAP file on the SD card (docs/SDSAVE.md; asm/sdsave.asm).

    python -m nexclash.sdsave scan GAME.z80                 what in the snapshot saves, loads or prints, and how
    python -m nexclash.sdsave build GAME.z80 OUT.nex [--tail ADDR] [--skip-manual-check]   plain conversion with SD
                                                            save (48K / 128K); the option: the manual check always
                                                            passes (nexclash/manualskip.py)
    python -m nexclash.sdsave check                         the module test (a Next model with a fake esxDOS)
    python -m nexclash.sdsave hwtest DIR                    SDTEST.nex + SDTEST128.nex for the hardware test (model first)
    python -m nexclash.sdsave render JOB SCREEN.png [PAGE.png]   a COPY job (.pcl / .ps) through GhostPCL / Ghostscript,
                                                            compared with the 256 x 192 screen it should print

The module (asm/sdsave.asm, assembled into docs/profiles/sdsave.json) runs from its own page; the build's copy of the
48K ROM jumps to it from SA-BYTES (0x04C6) and LD-BYTES (0x0562). scan() is the detection: it lists every way the
snapshot reaches tape, microdrive, disk or printer, and says which of them the module takes over.
"""
import collections
import json
import os
import re
import sys

from . import z80tonex as zt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE = os.path.join(ROOT, 'docs', 'profiles', 'sdsave.json')

MP = 90                         # the module's page (asm MP)
MP2 = 91                        # its second page (asm MP2): kept free for the save / load side to grow into
MP_BANK = MP // 2
PP = 88                         # the print page (asm PP): every printing routine; page 89 kept free for printing
PP_BANK = PP // 2
ALT_HI_PAGE, ALT_LO_PAGE = 24, 26   # alt ROM image sources: banks 12 / 13 (as Inferno's BootstrapPatch)
REGBLOCK = 0x3CE0               # the start-up register block in the alt ROM: 0xFF in the 48K ROM, below 0x3D00
TAIL_ROM = 0x3C80               # the start-up tail in the alt ROM when RAM has no place for it (SP in the top 16K)
TAIL_ROM0_RET = 0x3C62          # 128K with ROM 0 paged: a RET in ROM 0; the tail ends just before it, in image 1
OSCOPY_OFF = 0xF800 - 0xE000    # asm OSCOPY in the module page
SETUP_ORG = zt.STUB_ORG + 0x1000
SA_SITE, LD_SITE = 0x04C6, 0x0562
SA_ORIG, LD_ORIG = bytes.fromhex('21801f'), bytes.fromhex('dbfe1f')
EI_RET = b'\xFB\xC9'
RST8_ORIG = bytes.fromhex('2a5d5c')     # 0x0008: LD HL,(CH_ADD), the first of the error report's three instructions


def profile():
    return json.load(open(PROFILE))['hooks']


def tape_name(z80):
    """The .TAP name on the card: the snapshot's name, 8 characters of A-Z 0-9 _ -, then .TAP."""
    base = re.sub(r'[^A-Z0-9_-]', '', os.path.splitext(os.path.basename(str(z80)))[0].upper())
    return (base[:8] or 'SAVES') + '.TAP'


def module_page(name, p7ffd=0x30, space=False):
    """The module's bank (page MP, then page MP2, free): the file name, and cfg_7f = the program's 7FFD bits 4-5 (48K: 0x30, ROM 1 and locked; 128K:
    ROM 1 and the snapshot's lock bit). space: the code behind the module too, and its two jumps back to the ROM's tape routines through it: a
    SPACE still down when the card has answered is no BREAK. Every build whose ROM tape calls go to the card has it."""
    h = profile()
    mod = bytearray(bytes.fromhex(h['module']))
    at = int(h['syms']['cfg_name'], 16) - 0xE000
    nm = name.encode('ascii')
    if len(nm) > 12:
        raise ValueError('SD file name %r is longer than 8.3' % name)
    mod[at:at + 13] = nm + bytes(13 - len(nm))
    mod[int(h['syms']['cfg_7f'], 16) - 0xE000] = 0x10 | (p7ffd & 0x20)
    if space:
        y = {k: int(v, 16) for k, v in h['syms'].items()}
        for op, old, new in ((0xCA, 'sa_back', 'sp_sa'), (0xC3, 'ld_back', 'sp_ld')):
            jump = bytes((op,)) + zt.w16(y[old])
            if mod.count(jump) != 1:
                raise ValueError('the module\'s jump to %s is there %d times (assemble asm/sdsave.asm again)' % (old, mod.count(jump)))
            mod = mod.replace(jump, bytes((op,)) + zt.w16(y[new]))
        if len(mod) != y['sp_start'] - 0xE000:
            raise ValueError('the code for SPACE does not stand behind the module (assemble asm/sdsave.asm again)')
        if zt.rom48()[y['SP_EIRET']:y['SP_EIRET'] + 2] != EI_RET:
            raise ValueError('no EI, RET in the ROM at 0x%04X' % y['SP_EIRET'])
        mod += bytes.fromhex(h['space'])
    return bytes(mod) + bytes(16384 - len(mod))


def print_page():
    """The print bank (page PP, then page PP + 1, free): every printing routine (docs/SDSAVE.md "Pages")."""
    prn = bytes.fromhex(profile()['print'])
    return prn + bytes(16384 - len(prn))


def setup_code():
    """Run by the stub (CALL SETUP_ORG) after NEXLOAD and before the game: the system's 0x5B00-0x5CFF into the
    module page (OSCOPY), through slot 5."""
    c = zt.nextreg(0x55, MP)
    c += b'\x21\x00\x5B' + b'\x11' + zt.w16(0xA000 + OSCOPY_OFF) + b'\x01\x00\x02\xED\xB0'   # LD HL / DE / BC, LDIR
    c += zt.nextreg(0x55, 5)
    return c + b'\xC9'


def alt_images(gdos=False, p3=False, trdos=False):
    """(low 8K, high 8K) of alt ROM image 1: Sinclair's 48K ROM with the two jumps and the stubs. gdos: also RST 8
    (0x0008) to g_stub, the +D / DISCiPLE hooks (only for a program that calls them: gdos_sites). p3: also p3_tape,
    the PAW +3 runtime's save / load as a tape one (only for a program that has it: p3paw_sites). trdos: the G+DOS
    stub block (t_stub is in it) without the RST 8 jump (a program that saves through TR-DOS: trdos_sites)."""
    rom = zt.rom48()
    h = profile()
    low = bytearray(rom[:0x2000])
    for site, orig in ((SA_SITE, SA_ORIG), (LD_SITE, LD_ORIG)):
        if bytes(low[site:site + 3]) != orig:
            raise ValueError('48K ROM differs at 0x%04X' % site)
    for site, orig in ((0x09F4, b'\xCD\x03\x0B'), (0x0EAC, b'\xF3\x06\xB0'),        # PRINT-OUT, COPY,
                       (0x15F2, b'\xD9\xE5\x2A')):                                    # PRINT-A-2 (RST 16)
        if bytes(low[site:site + 3]) != orig:
            raise ValueError('48K ROM differs at 0x%04X' % site)
    sa = bytes.fromhex(h['romsa'])
    low[SA_SITE:SA_SITE + len(sa)] = sa
    low[LD_SITE:LD_SITE + 3] = bytes.fromhex(h['romld'])
    low[0x09F4:0x09F7] = bytes.fromhex(h['rompo'])
    low[0x0EAC:0x0EAF] = bytes.fromhex(h['romcp'])
    low[0x15F2:0x15F5] = bytes.fromhex(h['rompa'])
    hi =bytearray(rom[0x2000:])
    if set(hi[TAIL_ROM - 0x2000:REGBLOCK - 0x2000 + 20]) != {0xFF}:
        raise ValueError('register block site is not free in the 48K ROM')
    st, stubs = int(h['syms']['po_stub'], 16) - 0x2000, bytes.fromhex(h['romhi'])
    if set(hi[st:st + len(stubs)]) != {0xFF}:
        raise ValueError('the print stubs\' place is not free in the 48K ROM')
    hi[st:st + len(stubs)] = stubs
    if gdos:
        if bytes(low[0x0008:0x000B]) != RST8_ORIG:
            raise ValueError('48K ROM differs at 0x0008')
        low[0x0008:0x000B] = bytes.fromhex(h['rom08'])
    if gdos or trdos:
        g, code = int(h['syms']['g_stub'], 16) - 0x2000, bytes.fromhex(h['romgd'])
        if set(hi[g:g + len(code)]) != {0xFF}:
            raise ValueError('the G+DOS stub\'s place is not free in the 48K ROM')
        hi[g:g + len(code)] = code
    if p3:
        g, code = int(h['syms']['p3_tape'], 16) - 0x2000, bytes.fromhex(h['romp3'])
        if set(hi[g:g + len(code)]) != {0xFF}:
            raise ValueError('the PAW +3 stub\'s place is not free in the 48K ROM')
        hi[g:g + len(code)] = code
    return bytes(low), bytes(hi)


class SdPatch:
    """Plain conversion + SD save, for z80tonex.convert. 128K: alt ROM image 0 (what the program sees with ROM 0
    paged) is the 128K editor ROM, as Target Renegade's build, since the alt ROM stays on; the module is told the
    snapshot's 7FFD lock."""
    name = 'SD save (plain conversion)'
    uses_printer_buffer = False
    keep_printer_buffer = True      # NEXLOAD's 0x5B00-0x5BFF is copied by setup (before this) and the game's put back
    hook_page_data = b''
    setup_call = SETUP_ORG

    def __init__(self, name='SAVES.TAP', skip_manual=False):
        low, hi = alt_images()
        self.tape = name
        self.skip_manual = skip_manual          # manualskip: the game's manual check always passes (off by default)
        self.manual = []
        self.slot1 = (ALT_HI_PAGE, REGBLOCK)
        self.tail_in_rom = TAIL_ROM
        self.tail_in_rom0 = TAIL_ROM0_RET
        self.altrom = (0x2000, 0x4000)
        self.altrom_low = (ALT_LO_PAGE, low)
        self.page = hi
        self.stub_extra = setup_code()
        self.extra_banks = {ALT_HI_PAGE // 2: hi + bytes(8192), ALT_LO_PAGE // 2: low + bytes(8192),
                            MP_BANK: module_page(name, space=True), PP_BANK: print_page()}

    def apply(self, snap):
        if snap.is128:
            if snap.port1ffd & 1:
                raise ValueError('SD save: a +3 all-RAM snapshot (1FFD bit 0) is not handled')
            self.altrom0 = (0x2000, 0x2000)          # the editor ROM as it is: no bytes of the build over it
            self.extra_banks[MP_BANK] = module_page(self.tape, snap.port7ffd, space=True)
        unsure = copies_unsure(_ram(snap))                   # (before the jumps go in)
        self.copies = patch_copies(snap)
        for at, why in unsure:
            if (at, 'LD') in self.copies:
                print('WARNING: SD save: ' + unsure_text(at, why), file=sys.stderr)
        rom1 = not snap.is128 or snap.port7ffd & 0x10
        self.gdos = gdos_sites(_ram(snap)) if rom1 else []
        self.p3 = patch_p3paw(snap) if rom1 else []
        self.trdos = patch_trdos(snap)
        self.own = patch_ownp3(snap) if rom1 else []
        self.d2t = patch_disk2tape(snap) if rom1 else []     # DISK choice -> the program's TAPE routine (to the card)
        if self.gdos or self.p3 or self.trdos or self.own:      # RST 8 to the G+DOS hooks, p3_tape, t_stub (alt ROM image 1)
            low, hi = alt_images(gdos=bool(self.gdos), p3=bool(self.p3), trdos=bool(self.trdos or self.own))
            self.altrom_low = (ALT_LO_PAGE, low)
            self.page = hi
            self.extra_banks[ALT_HI_PAGE // 2] = hi + bytes(8192)
            self.extra_banks[ALT_LO_PAGE // 2] = low + bytes(8192)
        if self.skip_manual:
            from . import manualskip
            self.manual = manualskip.apply(snap)
            if not self.manual:
                raise ValueError('--skip-manual-check: no manual check this build knows how to skip in the snapshot')


# PRINTER.CFG as the build leaves it beside the .nex (never over one already there): the setting first (the module reads
# 127 bytes), its xxx meaning no printer until it is filled in, then what each part means as comments.
PRINTER_TEMPLATE = b'\r\n'.join([
    b'192.168.1.xxx 9100 PC8 COPY=PCL',
    b'# PRINTER.CFG: printing to a network printer from NexClash SD builds (LPRINT, LLIST, COPY).',
    b'# Put the printer\'s address on the first line above, replacing xxx. While xxx is there nothing is sent;',
    b'# printing still goes to the program\'s .TXT file on the card.',
    b'# The line is: ADDRESS [PORT] [CHARACTERS] [COPY=TYPE]',
    b'#   ADDRESS     the printer\'s IP address (or its name on the network), e.g. 192.168.1.40',
    b'#   PORT        raw printing port, 9100 if left out (most network printers); ADDRESS:PORT works too',
    b'#   CHARACTERS  PC8    pound sign and block graphics in the PC-8 set (HP and most laser printers); the default',
    b'#               UTF8   UTF-8 as it is, for printers that take UTF-8',
    b'#               ASCII  plain ASCII only; anything else prints as #',
    b'#   COPY=TYPE   how COPY (a picture of the screen, 8.7 x 6.5 cm) is sent; COPY=PCL if left out',
    b'#               COPY=PCL      PCL in colour (HP colour printers and most other colour lasers); the default',
    b'#               COPY=PCLMONO  PCL in black and white, for a printer without colour (most mono lasers)',
    b'#               COPY=PS       PostScript in colour, for a printer that takes PostScript but not PCL',
    b'#               COPY=PSMONO   PostScript in black and white',
    b'#               COPY=ESCP     Epson ESC/P bit image in black, for Epson dot-matrix printers (not lasers)',
    b'#               COPY=OFF      not sent to the printer (it still goes to the card as a .BMP)',
    b'#   A mono printer may print COPY=PCL as greys or not at all: use COPY=PCLMONO.',
    b'#   If a COPY prints as pages of odd characters, the printer takes neither: use COPY=OFF.',
    b'# Lines starting with #, ; or / are comments, as are blank lines. The setting must start within the',
    b'# file\'s first 127 bytes, so keep any comment lines above it short.',
    b'# Looked for in the program\'s own folder first, then in the root of the card.',
    b''])


def write_printer_cfg(folder):
    """The PRINTER.CFG template into folder, unless one is there -> its path, or None if one was there."""
    p = os.path.join(str(folder), 'PRINTER.CFG')
    if os.path.exists(p):
        return None
    with open(p, 'wb') as f:
        f.write(PRINTER_TEMPLATE)
    return p


def build(z80, out, name=None, quiet=True, tail=None, skip_manual=False, printer_cfg=True):
    """z80tonex.convert with SdPatch, then the automap-off preamble every build gets (z80tonex.main); then the
    PRINTER.CFG template beside out (printer_cfg, and none there yet). skip_manual: the game's manual check always
    passes (nexclash/manualskip.py)."""
    r = zt.convert(str(z80), str(out), tail, patch=SdPatch(name or tape_name(z80), skip_manual), quiet=quiet)
    with open(out, 'rb') as f:
        done = zt.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(done)
    if printer_cfg:
        write_printer_cfg(os.path.dirname(os.path.abspath(str(out))))
    return r


# ---------------------------------------------------------------------------------------------------- detection
ROM_TAPE = {0x04C2: 'SA-BYTES', 0x04C6: 'SA-BYTES (after its push)', 0x0556: 'LD-BYTES',
            0x0562: 'LD-BYTES (after its push)'}
IF1_HOOKS = {0x1B: 'console input', 0x1C: 'console output', 0x1D: 'RS232 input', 0x1E: 'RS232 output',
             0x1F: 'printer output', 0x20: 'keyboard test', 0x21: 'select drive', 0x22: 'open temporary M channel',
             0x23: 'close M channel', 0x24: 'erase', 0x25: 'read sequential', 0x26: 'write record',
             0x27: 'read random record', 0x28: 'read sector', 0x29: 'read next sector', 0x2A: 'write sector',
             0x2B: 'open temporary M channel', 0x2C: 'reclaim M buffer', 0x2D: 'open N channel',
             0x2E: 'close N channel', 0x2F: 'get packet', 0x30: 'send packet', 0x31: 'make IF1 variables',
             0x32: 'call IF1 ROM'}
PORTS = {0xE7: 'Interface 1 microdrive data / +D', 0xEF: 'Interface 1 control / +D', 0xF7: 'Interface 1 RS232 / network',
         0xFB: 'ZX Printer / +D data', 0x1F: 'Beta disk (WD1793)', 0x3F: 'Beta disk', 0x5F: 'Beta disk',
         0x7F: 'Beta disk / Kempston...', 0xE3: '+D / DISCiPLE'}
BC_PORTS = {0x0FFD: '+2A/+3 printer port', 0x2FFD: '+3 disk controller (status)', 0x3FFD: '+3 disk controller (data)',
            0x1FFD: '+3 paging (disk motor, ROM 2: +3DOS)'}


# The program's own copies of the ROM tape routines (moved, often retimed). Taken over by a jump in the program's code
# (in the .nex; never the .z80) to the ROM entry the alt ROM already hooks, at the copy's own point of that entry:
# - SA-BYTES: 'LD HL,1F80 / BIT 7,A / JR Z,+3 / LD HL,0C98 / EX AF,AF' / INC DE / DEC IX' = ROM 04C6 on (the DI
#   after it or not: Level 9's copies leave it out); JP 04C6 there. A copy that pushes its own SA/LD-RET first keeps
#   that push (it runs before the jump).
# - LD-BYTES: 'IN A,(FE) / RRA / AND 20 / OR n / LD C,A / CP A / RET NZ / CALL' = ROM 0562 on, with 'INC D /
#   EX AF,AF' / DEC D' (ROM 0556; Mosaic's copies have no DI) within 48 bytes before it; JP 0562 there. A load the
#   card cannot answer goes on to the ROM's tape loader at the ROM's speed, not the copy's.
# Copies are taken over only when the program saves (a SA-BYTES copy, or a ROM save call), so a program that only
# loads with its own copy keeps it as it is.
SA_COPY = re.compile(rb'\x21[\x00-\xff]{2}\xCB\x7F\x28\x03\x21[\x00-\xff]{2}\x08\x13\xDD\x2B')
LD_COPY = re.compile(rb'\xDB\xFE\x1F\xE6\x20\xF6[\x00-\x07]\x4F\xBF\xC0\xCD')
SAVER_SHAPE = re.compile(rb'\xD3\xFE[\x00-\xff]{0,6}\xEE[\x08\x0F]|\xEE[\x08\x0F][\x00-\xff]{0,6}\xD3\xFE')
SHIFT = re.compile(rb'\xCB[\x00-\x3F]|[\x07\x0F\x17\x1F]')   # a saver's own: SA-BYTES' shape, not its copy (2026-12-11
#   survey: the older 'MIC bit then OUT' rule matched 1,299 loaders' border writes and 26 beeper sounds, no saver)
ROM_SAVE_CALLS = [bytes([op]) + t for op in (0xCD, 0xC3) for t in (b'\xC2\x04', b'\xC6\x04')]


# Copies with their own opening (2026-12-12). The ROM's body is proven instruction by instruction (SA_RX, LD_RX):
# only what changes the tape's timing, the border and MIC colours, or BREAK may differ (any NOPs between
# instructions, 'LD A,n / OR A' for 'XOR A / INC A', another BREAK key, no BREAK test or 'RET M' for 'RET NC' (S is
# 0 there, from the RL L that ended the byte, so it never returns), no closing pause), every relative jump lands on
# its own instruction, and every absolute jump agrees on one place for the whole routine (where it runs: here, where
# it is moved to before use, or the ROM itself). Then what reaches the tape is the ROM's block from the registers at
# the body's start, whatever the opening did, so the jump goes there:
# - SA-BYTES: 'EX AF,AF' / INC DE / DEC IX (/ DI)' (ROM 04D0) right before the body (04D5 LD A,02 on): A = the flag,
#   IX = start, DE = length at the EX AF,AF', as at 04C6. JP 04C6 over the EX AF,AF'. A body that goes on to code of
#   its own after the block instead of the ROM's RET (Ocean's paging back, say) gets 'CALL 04C6', its own BREAK
#   ending (RET NC / JP NC,n: carry is 'saved' from the module) and a JP to that code instead; the module leaves
#   IX and DE as SA-BYTES does (IX past the block, DE = FFFF). An ending 'JP NC,0' (BREAK resets the machine) becomes
#   RET NC: a failed card save must not reset the game (owner, 2026-12-13); it returns to the caller with carry
#   clear, as the ROM's SA-BYTES does on BREAK.
# - LD-BYTES: the body (0562 IN A,(FE) ... RET) reached from 'INC D / EX AF,AF' / DEC D' (_ld_opened). JP 0562 over
#   the IN.
# - Two speeds (Ficheiro Astor, owner 2026-12-13): 'DEC B / JP Z' into the ROM's own body, at the same instruction,
#   before the copy's (SA: 'EX AF,AF' / DEC B / JP Z,04D1 / INC DE / DEC IX (/ DI)'; LD: 'LD C,A / DEC B /
#   JP Z,056B / CP A'): either way it is the ROM's block from the same registers, so the same jump goes over the
#   EX AF,AF' or the IN, and both speeds go to the card. JP Z anywhere else is not this.
# Not taken over: a body the rules above do not prove (one that saves backwards, sends no flag or another checksum,
# encodes the bits otherwise: none of these is the ROM's block), or one with a jump or call from outside it into the
# bytes the jump covers.
def _rx(*ins):
    """The instructions (hex with .. for any byte, (?P<name>) labels and groups kept) joined by optional NOPs."""
    out = []
    for i in ins:
        out.append(re.sub(rb'([0-9A-F]{2})', lambda m: b'\\x' + m.group(1), i.encode()).replace(b' ', b''))
    return re.compile(rb'\x00*'.join(out), re.S)


SA_RX = _rx('3E.', '47', '(?P<L1>)10FE', 'D3FE', 'EE.', '06.', '2D', '20(?P<jr_L1>.)', '05', '25',
            'F2(?P<jp_L1>..)', '06.', '10FE', 'D3FE', '3E.', '06.', '10FE', 'D3FE', '01..', '08', '6F',
            'C3(?P<jp_L5>..)', '(?P<L2>)7A', 'B3', '28(?P<jr_L3>.)', 'DD6E00', '(?P<L4>)7C', 'AD', '(?P<L5>)67',
            '3E.', '37', 'C3(?P<jp_L7>..)', '(?P<L3>)6C', '18(?P<jr_L4>.)', '(?P<L6>)79', 'CB78',
            '(?P<L8>)10FE', '30(?P<jr_L9>.)', '06.', '10FE', '(?P<L9>)D3FE', '06.', '20(?P<jr_L6>.)', '05',
            '(?:AF\x00*3C|3E[^\x00]\x00*B7)', '(?P<L7>)CB15', 'C2(?P<jp_L8>..)', '1B', 'DD23', '06.',
            '(?:3E.DBFE(?:\x00*1F)+\x00*(?P<brk_ret>D0)|3E.DBFE(?:\x00*1F)+\x00*D2(?P<brk_jp>..)'
            '|3E.DBFE(?:\x00*1F)+\x00*F8|3E.DBFE|E5E1|)',
            '7A', '3C', 'C2(?P<jp_L2>..)', '(?:06.\x00*10FE)?(?P<end>)')
LD_RX = _rx('DBFE', '1F', 'E620', 'F6.', '4F', '(?:05\x00*CA(?P<rom_LB>..)\x00*)?BF', '(?P<LB>)C0', '(?P<LS>)CD(?P<c_Pa>..)', '30(?P<jr_LBa>.)',
            '21..', '(?P<LW>)10FE', '2B', '7C', 'B5', '20(?P<jr_LW>.)', 'CD(?P<c_Qa>..)', '30(?P<jr_LBb>.)',
            '(?P<LL>)06.', 'CD(?P<c_Qb>..)', '30(?P<jr_LBc>.)', '3E.', 'B8', '30(?P<jr_LS>.)', '24',
            '20(?P<jr_LL>.)', '(?P<LY>)06.', 'CD(?P<c_Pb>..)', '30(?P<jr_LBd>.)', '78', 'FE.', '30(?P<jr_LY>.)',
            'CD(?P<c_Pc>..)', 'D0', '79', 'EE.', '4F', '2600', '06.', '18(?P<jr_LM>.)', '(?P<LP>)08',
            '20(?P<jr_LF>.)', '30(?P<jr_LV>.)', 'DD7500', '18(?P<jr_LN>.)', '(?P<LF>)CB11', 'AD', 'C0', '79', '1F',
            '4F', '13', '18(?P<jr_LD>.)', '(?P<LV>)DD7E00', 'AD', 'C0', '(?P<LN>)DD23', '(?P<LD>)1B', '08', '06.',
            '(?P<LM>)2E01', '(?P<LE>)CD(?P<c_Qc>..)', 'D0', '3E.', 'B8', 'CB15', '06.', 'D2(?P<jp_LE>..)', '7C',
            'AD', '67', '7A', 'B3', '20(?P<jr_LP>.)', '7C', 'FE01', 'C9(?P<end>)')
# The same block read by a loader that starts on the leader at once (Compact Editor's flag-0x56 loader, owner
# 2026-12-13): no wait for the first edges and no BREAK test before the leader; a leader edge too soon or too few
# start the leader again (jr_LH); the border colour may be set in its own way. The data part is LD-BYTES' own.
# Its edge routines are always proven (_edge): LD-EDGE-1 and -2 but for the delay and the border.
LD_RX2 = _rx('DBFE', '1F', 'E620', '4F', '(?P<LH>)2600', '(?P<LL>)06.', 'CD(?P<c_Qa>..)', '30(?P<jr_LHa>.)', '3E.',
             'B8', '30(?P<jr_LHb>.)', '24', '20(?P<jr_LL>.)', '(?P<LY>)06.', 'CD(?P<c_Pb>..)', '30(?P<jr_LHc>.)', '78',
             'FE.', '30(?P<jr_LY>.)', 'CD(?P<c_Pc>..)', 'D0', '(?:3E.\x00*32..|79\x00*EE.\x00*4F)?', '2600', '06.',
             '18(?P<jr_LM>.)', '(?P<LP>)08',
            '20(?P<jr_LF>.)', '30(?P<jr_LV>.)', 'DD7500', '18(?P<jr_LN>.)', '(?P<LF>)CB11', 'AD', 'C0', '79', '1F',
            '4F', '13', '18(?P<jr_LD>.)', '(?P<LV>)DD7E00', 'AD', 'C0', '(?P<LN>)DD23', '(?P<LD>)1B', '08', '06.',
            '(?P<LM>)2E01', '(?P<LE>)CD(?P<c_Qc>..)', 'D0', '3E.', 'B8', 'CB15', '06.', 'D2(?P<jp_LE>..)', '7C',
            'AD', '67', '7A', 'B3', '20(?P<jr_LP>.)', '7C', 'FE01', 'C9(?P<end>)')
SA_OPEN = re.compile(rb'\x08\x13\xDD\x2B\xF3?')
SA_OPEN_B = re.compile(rb'\x08\x05\xCA\xD1\x04\x13\xDD\x2B\xF3?')     # B=1: on in the ROM's own body (04D1)


def _proved(m, edges=False):
    """A body match whose jumps all land as the ROM's -> (where it runs, its end), or None. edges: every edge
    routine it calls must be proven (_edge), not only when it calls two."""
    g, runs, calls = m.groupdict(), set(), {}
    for k, v in g.items():
        if v is None or not k.startswith(('jr_', 'jp_', 'c_', 'rom_')):
            continue
        at = m.start(k)
        if k.startswith('rom_'):                    # a jump into the ROM's own copy of the same instruction
            if (v[0] | v[1] << 8) != {'rom_LB': 0x056B}[k]:
                return None
            continue
        if k.startswith('jr_'):
            if at + 1 + (v[0] - 256 if v[0] > 127 else v[0]) != m.start(k[3:].rstrip('abcd')):
                return None
        elif k.startswith('jp_'):
            runs.add((v[0] | v[1] << 8) - m.start(k[3:]))
        else:
            calls.setdefault(k[2], set()).add(v[0] | v[1] << 8)
    if len(runs) != 1:
        return None
    off = runs.pop()
    for kind, ts in calls.items():                 # one routine each, or (two speeds) each one proven an edge
        if (edges or len(ts) > 1) and not all(_edge(m.string, t, kind, off) for t in ts):
            return None
    return m.start() + off, m.end('end')


# LD-BYTES' LD-EDGE-1 (05E7) and LD-EDGE-2 (05E3, CALL LD-EDGE-1 / RET NC first): a copy may differ in its delay
# (timing) and the border colour only. Used when a body calls two routines for one of them (Ficheiro Astor's
# turbo data, ROM's for the leader): each must be the ROM's or such a copy.
EDGE1_RX = _rx('(?:3E.\x00*3D\x00*20FD\x00*)?A7', '04', 'C8', '3E7F', 'DBFE', '1F', 'D0', 'A9', 'E620', '28F3', '79', '2F',
               '4F', '(?:E6.\x00*F6.|3E.)', 'D3FE', '37', 'C9')


def _edge(ram, t, kind, off):
    """True when t (where the body runs; off = run - here) is LD-EDGE-1 (kind 'P', as LD_RX names it) or LD-EDGE-2
    ('Q'): the ROM's, or a copy by EDGE1_RX (LD-EDGE-2: CALL to such a copy / RET NC first)."""
    if t < 0x4000:
        return t == {'P': 0x05E7, 'Q': 0x05E3}[kind]
    a = t - off
    if not 0x4000 <= a < len(ram) - 4:
        return False
    if kind == 'Q':
        if ram[a] != 0xCD or ram[a + 3] != 0xD0:
            return False
        return _edge(ram, ram[a + 1] | ram[a + 2] << 8, 'P', off)
    return bool(EDGE1_RX.match(ram, a))


def _entered(ram, targets):
    """Jumps and calls in ram (JR / DJNZ by their offset; JP / CALL, conditional too, by address) to any of targets."""
    out = []
    for t in targets:
        for d in range(-126, 130):
            a = t - d
            if 0x4000 <= a < len(ram) - 1 and ram[a] in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38) and \
                    (ram[a + 1] - 256 if ram[a + 1] > 127 else ram[a + 1]) == d - 2:
                out.append(a)
        pat = bytes([t & 255, t >> 8])
        a = ram.find(pat, 0x4001)
        while a >= 0:
            if ram[a - 1] in (0xC3, 0xCD) or ram[a - 1] & 0xC7 in (0xC2, 0xC4):
                out.append(a - 1)
            a = ram.find(pat, a + 1)
    return out


LD_OPEN_B = re.compile(rb'\x3E[^\x00]\xB7\x37\x08')     # LD A,flag (not 0) / OR A / SCF / EX AF,AF': NZ, LOAD


def _ld_opened(ram, p, run):
    """True when the LD-BYTES body at p (running at run) is reached from the ROM's opening 'INC D / EX AF,AF' /
    DEC D', so F' holds NZ (the first byte is the flag) and the caller's carry (LOAD or VERIFY), as at 0562: that
    opening within 48 bytes before the body, or before every jump or call to it, one jump-table JP followed (the
    3D Game Maker library's loaders are reached so)."""
    def opened(a):
        return ram.find(b'\x14\x08\x15', max(a - 48, 0x4000), a) >= 0 or \
            LD_OPEN_B.search(ram, max(a - 48, 0x4000), a) is not None
    if opened(p):
        return True
    refs = _entered(ram, {p, run})
    if not refs:
        return False
    for r in refs:
        via = _entered(ram, {r}) if ram[r] == 0xC3 else []
        if not (opened(r) or (via and all(opened(v) for v in via))):
            return False
    return True


def _outside(ram, span, lo, hi):
    """Jumps and calls to any address in span from code outside lo-hi (the body's own jumps go dead with it)."""
    return [r for r in _entered(ram, span) if not lo <= r < hi]


def _paired(ram, p, sa):
    """An LD_RX2 loader at p is taken only as one half of a pair (Compact Editor's own save and load, flag 0x56):
    'LD A,flag / OR A / SCF / EX AF,AF'' within 48 bytes before it, and an SA copy taken (sa) with 'LD A,flag' within
    12 bytes before its site. A loader alone (a game's own level loader, say) stays on the tape."""
    o = LD_OPEN_B.search(ram, max(p - 48, 0x4000), p)
    return o is not None and any(ram[x] == 0x3E and ram[x + 1] == ram[o.start() + 1]
                                 for site, _ in sa for x in range(site - 12, site))


def body_sites(ram):
    """Copies with their own opening (above) -> ([(SA site, bytes)], [(LD site, bytes)], [(at, why) not taken])."""
    sa, ld, left = [], [], []
    for m in SA_RX.finditer(ram, 0x4000):
        p, proof = m.start(), _proved(m)
        if not proof:
            continue
        run, end = proof
        op = SA_OPEN.fullmatch(ram, p - 5, p) or SA_OPEN.fullmatch(ram, p - 4, p) or \
            SA_OPEN_B.fullmatch(ram, p - 9, p) or SA_OPEN_B.fullmatch(ram, p - 8, p)
        if not op:
            left.append((p, 'SA-BYTES body without EX AF,AF\' / INC DE / DEC IX before it'))
            continue
        site, d = op.start(), run - p
        if ram[end] == 0xC9:
            jp = b'\xC3\xC6\x04'
        else:                                   # its own code after the block: CALL, its BREAK ending, JP there
            brk = b'\xD0' if m.group('brk_ret') else b'\xD2' + m.group('brk_jp') if m.group('brk_jp') else b''
            if brk == b'\xD2\x00\x00':          # BREAK = reset: a failed card save returns NC instead (owner)
                brk = b'\xD0'
            jp = b'\xCD\xC6\x04' + brk + b'\xC3' + zt.w16(end + d)
        span = set(range(site + 1, site + len(jp))) | set(range(site + d + 1, site + d + len(jp)))
        if _outside(ram, span, site, end):
            left.append((site, 'a jump into the bytes the JP would cover'))
        else:
            sa.append((site, jp))
    for m in [*LD_RX.finditer(ram, 0x4000), *LD_RX2.finditer(ram, 0x4000)]:
        p, proof = m.start(), _proved(m, m.re is LD_RX2)
        if not proof:
            continue
        run, end = proof
        if not _ld_opened(ram, p, run):
            left.append((p, 'LD-BYTES body not reached from INC D / EX AF,AF\' / DEC D'))
        elif m.re is LD_RX2 and not _paired(ram, p, sa):
            left.append((p, 'loader on the leader at once with no SA copy saving its flag'))
        elif _outside(ram, {p + 1, p + 2, run + 1, run + 2}, p, end):
            left.append((p, 'a jump into the bytes the JP would cover'))
        else:
            ld.append((p, b'\xC3\x62\x05'))
    return sa, ld, left


ROM_LOAD_CALLS = [bytes([op]) + t for op in (0xCD, 0xC3) for t in (b'\x56\x05', b'\x62\x05')]
# LD-BYTES' byte loop in a copy: LD B,n / JR to the first bit / EX AF,AF' / JR NZ to the flag test (/ JR NC to the
# verify) / LD (IX+0),L. The JR NC is what makes carry mean LOAD or VERIFY; many copies leave it out.
LD_LOOP = re.compile(rb'\x06.\x18.\x08\x20(?P<flag>.)(?:\x30(?P<verify>.))?\xDD\x75\x00', re.S)
JP_LOAD = b'\x08\x37\x08\xC3\x62\x05'               # EX AF,AF' / SCF / EX AF,AF' (Z stays: the flag comes first) / JP 0562


def loader_carry(ram, at):
    """What carry means to the LD-BYTES copy whose first edge test is at `at` -> ('caller', None): LOAD or VERIFY, as in
    the ROM (its loop has the ROM's JR NC to a verify); ('load', None): nothing, it always loads (no JR NC, or one to
    the next instruction), so its callers need not set carry and the jump must; ('unknown', why): the loop is not one
    of these. A copy an engine entered itself just before `at` (JP 0562 there) is the engine's: 'caller'."""
    if ram[at - 3:at] == b'\xC3\x62\x05':
        return 'caller', None
    m = LD_LOOP.search(ram, at, at + 0x60)
    if not m:
        return 'unknown', 'its byte loop is not the ROM\'s: it may keep the flag byte or decode what it loads'
    to = lambda k: m.end(k) + (m.group(k)[0] ^ 0x80) - 0x80             # noqa: E731
    if ram[to('flag'):to('flag') + 3] != b'\xCB\x11\xAD':
        return 'unknown', 'its flag test is not the ROM\'s'
    if m.group('verify') not in (None, b'\x00'):
        if ram[to('verify'):to('verify') + 5] == b'\xDD\x7E\x00\xAD\xC0':
            return 'caller', None
        return 'unknown', 'its JR NC does not go to the ROM\'s verify'
    if _outside(ram, range(at + 1, at + len(JP_LOAD)), at, at + 0xA0):
        return 'unknown', 'it always loads, but a jump into its first bytes leaves no room to set carry'
    return 'load', None


def copies_unsure(ram):
    """The LD-BYTES copies taken over of which it is not known that a load through the ROM's entry does what the copy
    did -> [(address, why)]. With carry clear the ROM's entry verifies, and the memory stays as it was."""
    return [(a, why) for a, (k, _) in sorted(copy_patches(ram).items()) if k == 'LD'
            and not any(x.match(ram, a) for x in (LD_RX, LD_RX2)) for how, why in [loader_carry(ram, a)] if how == 'unknown']


def unsure_text(at, why):
    return 'the LD-BYTES copy at 0x%04X: a load from the card may check the memory instead of filling it (%s)' % (at, why)


def copy_patches(ram, left=None):
    """Every copy taken over when the program saves -> {address: (kind, jump bytes)}: the ROM's opening first (SA_COPY
    / LD_COPY), then the copies found by their body only (body_sites). A body-only SA-BYTES copy is taken only when the
    program can read the card back: an LD-BYTES copy taken over or a call to the ROM's LD-BYTES (a save to the card
    that its own tape loader would look for on the tape is worse than the tape). left: gets (at, why) for the rest."""
    out = {m.start(): ('SA', b'\xC3\xC6\x04') for m in SA_COPY.finditer(ram, 0x4000)}
    out.update({m.start(): ('LD', JP_LOAD if loader_carry(ram, m.start())[0] == 'load' else b'\xC3\x62\x05')
                for m in LD_COPY.finditer(ram, 0x4000)
                if ram.find(b'\x14\x08\x15', m.start() - 48, m.start()) >= 0})
    bsa, bld, why = body_sites(ram)
    sa0 = [a for a, (k, _) in out.items() if k == 'SA']
    for s_, jp in bld:
        out.setdefault(s_, ('LD', jp))
    reads = any(k == 'LD' for k, _ in out.values()) or any(ram.find(c, 0x4000) >= 0 for c in ROM_LOAD_CALLS)
    for s_, jp in bsa:
        if any(s_ - 16 <= a <= s_ for a in sa0):
            continue
        if reads:
            out[s_] = ('SA', jp)
        else:
            why.append((s_, 'nothing in the program reads the card back (no LD-BYTES copy or ROM LD-BYTES call)'))
    if left is not None:                       # (one already taken at the ROM's opening is not 'left')
        left += [(a, w) for a, w in why if not any(a - 16 <= b <= a for b in sa0)]
    return out


def copy_sites(ram):
    """The tape-routine copies in ram (the 64K view; 0x0000-0x3FFF ignored) -> ([SA entries], [LD entries], saves):
    saves = the program saves, by a copy or a ROM call (the condition for taking copies over)."""
    cp = copy_patches(ram)
    sa = sorted(a for a, (k, _) in cp.items() if k == 'SA')
    ld = sorted(a for a, (k, _) in cp.items() if k == 'LD')
    saves = bool(sa) or any(ram.find(c, 0x4000) >= 0 for c in ROM_SAVE_CALLS)
    return sa, ld, saves


def patch_copies(snap):
    """Jumps to the hooked ROM entries at each copy in the snapshot's 64K view, when it saves -> [(addr, 'SA'|'LD')].
    128K: only with ROM 1 (the 48K ROM, alt ROM image 1) paged in the snapshot: a jump to 04C6 / 0562 with ROM 0
    paged would land in the 128K editor ROM."""
    if _skip or (snap.is128 and not snap.port7ffd & 0x10):
        return []
    ram = _ram(snap)
    if not copy_sites(ram)[2]:
        return []
    top = snap.port7ffd & 7 if snap.is128 else 0
    done = []
    for at, (kind, jp) in sorted(copy_patches(ram).items()):
        bank, off = {0x4000: 5, 0x8000: 2, 0xC000: top}[at & 0xC000], at & 0x3FFF
        if off > 0x4000 - len(jp):
            continue                                  # a jump across two banks: left as it is
        b = bytearray(snap.banks[bank])
        b[off:off + len(jp)] = jp
        snap.banks[bank] = bytes(b)
        done.append((at, kind))
    return done


# +D / DISCiPLE (G+DOS) file hooks: RST 8 + code, IX = the UFIA (docs/SDSAVE.md "Disk saving"). The module takes
# HOFLE / HSVBK / CFSM (save) and HGFLE / LBYT / HLDBK (load), HERAZ, PATCH, REST and select drive (0x21); any other
# code from 0x33 to 0x47 returns an error (carry).
GDOS_HOOKS = {0x33: 'HXFER', 0x34: 'OFSM', 0x35: 'HOFLE', 0x36: 'SBYT', 0x37: 'HSVBK', 0x38: 'CFSM', 0x39: 'PNTP',
              0x3A: 'COPS', 0x3B: 'HGFLE', 0x3C: 'LBYT', 0x3D: 'HLDBK', 0x3E: 'WSAD', 0x3F: 'RSAD', 0x40: 'REST',
              0x41: 'HERAZ', 0x42: 'large dump', 0x43: 'PCAT', 0x44: 'HRSAD', 0x45: 'HWSAD', 0x46: 'streams',
              0x47: 'PATCH'}
GDOS_TAKEN = {0x35, 0x37, 0x38, 0x3B, 0x3C, 0x3D, 0x40, 0x41, 0x47}


def gdos_sites(ram):
    """The program's G+DOS file routines: [(at, what)] for each RST 8 / HOFLE or HGFLE with LD IX,nn within 32 bytes
    before it and its block hook (HSVBK, or LBYT / HLDBK) within 96 bytes after, every hook of that routine set
    being one the module takes (the plan's rule, the local disks.py, less the variants no
    program was found with)."""
    out = []
    for m in re.finditer(rb'\xCF[\x35\x3B]', ram[0x4000:]):
        a = 0x4000 + m.start()
        if b'\xDD\x21' not in ram[max(0x4000, a - 32):a]:
            continue
        after = ram[a + 2:a + 98]
        want = (b'\xCF\x37',) if ram[a + 1] == 0x35 else (b'\xCF\x3C', b'\xCF\x3D')
        if not any(w in after for w in want):
            continue
        hooks = {ram[k + 1] for k in range(max(0x4000, a - 32), min(len(ram) - 1, a + 98))
                 if ram[k] == 0xCF and ram[k + 1] in GDOS_HOOKS}
        if hooks <= GDOS_TAKEN:
            out.append((a, ' '.join(GDOS_HOOKS[h] for h in sorted(hooks))))
    return out


# The PAW +3 disk runtime (Zenobi, Delbert the Hamster, The Spud, ...; DISK_PLAN.md "+3DOS"): its save / load entry
# is CALL name builder / LD L,(IX+0B) / LD H,(IX+0C) / LD C,(IX+0D) / LD B,(IX+0E) / CALL its +3DOS routine (OPEN,
# WRITE, READ) / DI / LD BC,7FFD. The build makes the first five bytes CALL p3_tape (alt ROM image 1) / JR to the DI:
# the position is saved and loaded as a tape SAVE / LOAD "NAME" CODE, so to <NAME>.TAP on the card.
P3PAW_ENTRY = re.compile(rb'\xCD[\x00-\xff]{2}\xDD\x6E\x0B\xDD\x66\x0C\xDD\x4E\x0D\xDD\x46\x0E\xCD([\x00-\xff]{2})'
                         rb'\xF3\x01\xFD\x7F', re.S)


def p3paw_sites(ram):
    """The PAW +3 runtime's save / load entries: [at] where P3PAW_ENTRY calls a routine that, within 0x100 bytes,
    calls +3DOS OPEN (0x0106), WRITE (0x0115) and READ (0x0112)."""
    out = []
    for m in P3PAW_ENTRY.finditer(ram, 0x4000):
        t = m.group(1)[0] | m.group(1)[1] << 8
        body = ram[t:t + 0x100] if t >= 0x4000 else b''
        if all(c in body for c in (b'\xCD\x06\x01', b'\xCD\x15\x01', b'\xCD\x12\x01')):
            out.append(m.start())
    return out


def patch_p3paw(snap):
    """CALL p3_tape / JR over the rest at each PAW +3 entry in the snapshot's 64K view -> [at]."""
    ram = _ram(snap)
    top = snap.port7ffd & 7 if snap.is128 else 0
    p3 = int(profile()['syms']['p3_tape'], 16)
    done = []
    for at in p3paw_sites(ram):
        bank, off = {0x4000: 5, 0x8000: 2, 0xC000: top}[at & 0xC000], at & 0x3FFF
        if off > 0x4000 - 5:
            continue
        b = bytearray(snap.banks[bank])
        b[off:off + 5] = bytes([0xCD, p3 & 255, p3 >> 8, 0x18, 0x0D])
        snap.banks[bank] = bytes(b)
        done.append(at)
    return done


# TR-DOS (Beta 128; DISK_PLAN.md "TR-DOS"): CALL / JP 3D13 with LD C,n (the function) within 8 bytes before. A
# program with a save among them (0B save CODE, 06 write sectors) gets every such call made CALL / JP t_stub (alt ROM
# image 1, so only with the 48K ROM paged, as TR-DOS itself); the module answers on <NAME>.TAP (docs/SDSAVE.md).
TRDOS_FNS = {0x00: 'restart', 0x01: 'select drive', 0x05: 'read sectors', 0x06: 'write sectors', 0x07: 'catalogue',
             0x08: 'read descriptor', 0x0A: 'find', 0x0B: 'save CODE', 0x12: 'delete', 0x13: 'name to 5CDD',
             0x14: 'name from 5CDD', 0x18: 'disk type'}


def trdos_sites(ram):
    """[(at, function)] for each CALL / JP 3D13 with LD C,n within 8 bytes before, when one of them saves (0B / 06)."""
    out = []
    for m in re.finditer(rb'[\xCD\xC3]\x13\x3D', ram[0x4000:]):
        a = 0x4000 + m.start()
        w = ram[max(0x4000, a - 8):a]
        k = w.rfind(b'\x0E')
        if k >= 0 and k + 1 < len(w):
            out.append((a, w[k + 1]))
    return out if any(f in (0x06, 0x0B) for _, f in out) else []


def patch_trdos(snap):
    """CALL / JP t_stub for each of trdos_sites in the snapshot's 64K view -> [(at, function)]."""
    ram = _ram(snap)
    top = snap.port7ffd & 7 if snap.is128 else 0
    t = int(profile()['syms']['t_stub'], 16)
    done = []
    for at, fn in trdos_sites(ram):
        bank, off = {0x4000: 5, 0x8000: 2, 0xC000: top}[at & 0xC000], at & 0x3FFF
        if off > 0x4000 - 3:
            continue
        b = bytearray(snap.banks[bank])
        b[off + 1:off + 3] = bytes([t & 255, t >> 8])
        snap.banks[bank] = bytes(b)
        done.append((at, fn))
    return done


# Games with their own +3DOS code (DISK_PLAN.md "+3DOS"): each entry is matched by its bytes in any bank. Its save /
# load routines become LD HL,block / LD DE,length / LD C,1E (save) or 1F (load) / CALL t_stub / RET; the block (8
# name characters, the start) goes in the dead routine. `force` turns the game's own tape-or-disk test into the disk
# routine, so its saves go to the card. Echelon: the disk path saves 0x5B00-0x5D5F ("ECHELDATA.BIN").
OWN_P3 = [
    dict(game='Echelon',
         save=bytes.fromhex('CD93A5010200110302212CA5CD0601010000116002 2178F8CD1501'.replace(' ', '')),
         load=bytes.fromhex('CD93A5010100110200212CA5CD0601010000116002 2178F8CD1201'.replace(' ', '')),
         name=b'ECHELDAT', start=0x5B00, length=0x260,
         force=[(bytes.fromhex('3AD4A5B7C238A5'), 4), (bytes.fromhex('3AD4A5B7C255A5'), 4)]),
]


def ownp3_sites(snap):
    """-> [(game, (bank, offset) of save, of load, [(bank, offset) to make JP])] for the OWN_P3 games in the snapshot."""
    out = []
    for g in OWN_P3:
        sv = ld = None
        force = []
        for b, d in snap.banks.items():
            d = bytes(d)
            if sv is None and d.find(g['save']) >= 0:
                sv = (b, d.find(g['save']))
            if ld is None and d.find(g['load']) >= 0:
                ld = (b, d.find(g['load']))
            for pat, k in g['force']:
                at = d.find(pat)
                if at >= 0:
                    force.append((b, at + k))
        if sv and ld and len(force) == len(g['force']) and sv[0] == ld[0] and sv[0] in (5, 2):
            out.append((g, sv, ld, force))
    return out


def patch_ownp3(snap):
    """The OWN_P3 patches in the snapshot's banks -> [game]."""
    t = int(profile()['syms']['t_stub'], 16)
    done = []
    for g, sv, ld, force in ownp3_sites(snap):
        base = {5: 0x4000, 2: 0x8000}[sv[0]]
        blk = base + sv[1] + 12

        def call(code):
            return (b'\x21' + blk.to_bytes(2, 'little') + b'\x11' + g['length'].to_bytes(2, 'little') +
                    bytes([0x0E, code, 0xCD, t & 255, t >> 8, 0xC9]))
        b = bytearray(snap.banks[sv[0]])
        b[sv[1]:sv[1] + 22] = call(0x1E) + g['name'] + g['start'].to_bytes(2, 'little')
        b[ld[1]:ld[1] + 12] = call(0x1F)
        snap.banks[sv[0]] = bytes(b)
        for fb, fo in force:
            c = bytearray(snap.banks[fb])
            c[fo] = 0xC3
            snap.banks[fb] = bytes(c)
        done.append(g['game'])
    return done


# A DISK choice next to the program's own TAPE choice (2026-12-13): the program's tape path already reaches the card
# (its wrapper jumps straight into the hooked ROM entries), but its disk path drives the +3 disk controller itself
# (ports 2FFD / 3FFD), which a Next stops with "attempted to access the +3 FDC hardware". Matched by the bytes of the
# TAPE menu routine with the DISK one right after it (the same registers in, the same result out); the DISK routine's
# first CALL becomes JP to the TAPE routine, so either choice saves to / loads from the card. 3D Construction Kit's
# 128K editor (FILE > SAVE / LOAD > TAPE | DISK): world files KITDATAn-K, n the file number typed.
DISK_TO_TAPE = [
    dict(game='3D Construction Kit', what='save',
         rx=re.compile(rb'(\xCD..\x3C\x28\x0F\x3D\xFE\x3F\x28\xF5\x21..\xED\x4B..\xCD..\xCD..\xC3..)'
                       rb'(\xCD..\x3C\x28\x15\x3D\xFE\x3F\x28\xF5\x21..\xED\x4B..\xCD..\xB7\x3E\x53\xC2..)', re.S)),
    dict(game='3D Construction Kit', what='load',
         rx=re.compile(rb'(\xCD..\x3C\x28\x0F\x3D\x21..\x01..\xCD..\xB7\x3E\x4C\x20.\xCD..\xC3..)'
                       rb'(\xCD..\x3C\x28\x13\x3D\xFE\x3F\x28\xF5\x21..\x01..\xCD..\xB7\x3E\x4C\x20.)', re.S)),
]


def disk2tape_sites(snap):
    """-> [(game, what, bank, offset of the DISK routine, address of the TAPE routine)] for DISK_TO_TAPE in the banks
    the snapshot has paged in (5, 2 and the top bank)."""
    top = snap.port7ffd & 7 if snap.is128 else 0
    out = []
    for g in DISK_TO_TAPE:
        for b, base in ((5, 0x4000), (2, 0x8000), (top, 0xC000)):
            for m in g['rx'].finditer(bytes(snap.banks[b])):
                out.append((g['game'], g['what'], b, m.start(2), base + m.start(1)))
    return out


def patch_disk2tape(snap):
    """JP to the TAPE routine over the first CALL of each DISK_TO_TAPE DISK routine -> [(game, what, address)]."""
    done = []
    for game, what, b, off, tape in disk2tape_sites(snap):
        d = bytearray(snap.banks[b])
        d[off:off + 3] = bytes([0xC3, tape & 255, tape >> 8])
        snap.banks[b] = bytes(d)
        done.append((game, what, {5: 0x4000, 2: 0x8000}.get(b, 0xC000) + off))
    return done


# ------------------------------------------------------------------------------- dedicated engines (A227, 2026-12-22)
# A dedicated engine whose game saves with its OWN tape code (no ROM call, no copy of SA-BYTES / LD-BYTES the scan
# finds) declares each save and load entry; the build then sends them to the module, as every SD build's ROM tape
# calls go. Nothing here knows a game: the entries (site, block, the game's bytes there) live in the engine.
#   EngineTape(kind, site, start, length, orig, flag=0xFF, ei=False, then=None)
#     kind    'save' or 'load'
#     site    where the game's own routine is entered (or the point after its own set-up, the engine's choice)
#     start, length   the block: the bytes the game's LOAD reads, where it reads them (a save writes exactly those,
#             so a load finds it: the module serves a headerless load the newest block of that flag and length)
#     orig    the game's bytes at site (hex), at least as long as the entry: they are checked in the snapshot and
#             the entry goes over them (the game's tape code is dead once the card answers)
#     ei      EI before returning (the game's routine returned with interrupts on); then: JP there instead of RET
#     name    (address, 1-10 bytes): the save's name in the game's memory, when the game tells its saves apart by bytes
#             of its own (a key it asks for) and its load tries again until they match. Then a save writes a tape
#             header (CODE, that name) before the block and a load searches the headers newest first for the name
#             the game's memory holds (the module serves each search the next older header), so the game's own retry
#             is never fed the same block forever. buf: the 17-byte header buffer (default: after the entry), inside
#             the game's own tape bytes declared (orig) of any entry
# The entry is LD IX,start / LD DE,length / LD A,flag [/ SCF / EX AF,AF' for a load] / CALL 04C6 | 0562 [/ EI] /
# RET | JP then: the module's own SA-BYTES / LD-BYTES entries, after their pushes (no SA/LD-RET: no BORDCR border, no
# BREAK report into the game). Return: carry set = saved / loaded, clear = the card refused (as BREAK on a tape); a
# load with no block on the card goes on to the ROM's tape loader, as every SD build's does (SPACE gives up).
# The ROM-paging trampoline is the module's call cell: ROM in slots 0 / 1, alt ROM off, automap on for the call only,
# then the game's NR 0x0A / 0x8C / MMU 0, 1 and 7 back. The engine's build keeps its own alt ROM image: only its low
# half (0x0000-0x1FFF) gains the module's two jumps and stubs (SA-BYTES's body), from a page of its own.
ENGINE_KINDS = {'save': SA_SITE, 'load': LD_SITE}


class EngineTape(collections.namedtuple('EngineTape', 'kind site start length orig flag ei then name buf')):
    __slots__ = ()

    def __new__(cls, kind, site, start, length, orig, flag=0xFF, ei=False, then=None, name=None, buf=None):
        return super().__new__(cls, kind, site, start, length, bytes.fromhex(orig) if isinstance(orig, str) else
                               bytes(orig), flag, ei, then, tuple(name) if name else None, buf)

    def _tail(self):
        return (b'\xFB' if self.ei else b'') + (b'\xC9' if self.then is None else b'\xC3' + zt.w16(self.then))

    def _block(self, load):
        c = b'\xDD\x21' + zt.w16(self.start) + b'\x11' + zt.w16(self.length) + bytes((0x3E, self.flag))
        return c + (b'\x37\x08\xCD' + zt.w16(LD_SITE) if load else b'\xCD' + zt.w16(SA_SITE))

    def code(self):
        """The bytes that go at site. Without a name: the block alone. With one: a tape header (CODE, the name, the
        block's length and start; built in the buffer) before the block on a save; on a load, headers newest first
        until one holds the name the game's memory holds now (as a tape is searched), then the block after it."""
        if not self.name:
            return self._block(self.kind == 'load') + self._tail()
        at, n = self.name
        hb = self.buf_at()
        if self.kind == 'save':
            c = b'\x21' + zt.w16(at) + b'\x11' + zt.w16(hb + 1) + b'\x01' + zt.w16(n) + b'\xED\xB0'   # name into header
            c += b'\xDD\x21' + zt.w16(hb) + b'\x11\x11\x00\xAF\xCD' + zt.w16(SA_SITE)              # the header, flag 0
            blk = self._block(False)
            return c + b'\x30' + bytes((len(blk),)) + blk + self._tail()                       # JR NC,done
        look = b'\xDD\x21' + zt.w16(hb) + b'\x11\x11\x00\xAF\x37\x08\xCD' + zt.w16(LD_SITE)   # a header, flag 0
        test = b'\x21' + zt.w16(hb + 1) + b'\x11' + zt.w16(at) + bytes((0x06, n)) + b'\x1A\xBE'   # LD A,(DE) / CP (HL)
        blk = self._block(True)
        # look / JR NC,fail / test / JR NZ,look / INC HL / INC DE / DJNZ cmp / blk / fail: tail
        c = look + b'\x30' + bytes((len(test) + 2 + 4 + len(blk),)) + test
        c += b'\x20' + bytes(((-(len(c) + 2)) & 255,))
        c += b'\x23\x13\x10' + bytes(((len(look) + 2 + len(test) - 2 - (len(c) + 4)) & 255,))     # DJNZ cmp
        return c + blk + self._tail()

    def buf_at(self):
        """The 17-byte header buffer (entries with a name): buf, else right after the code."""
        if not self.name:
            return None
        if self.buf is not None:
            return self.buf
        return self.site + len(self._replace(buf=0).code())

    def header(self):
        """The buffer's first bytes: a tape header for the block, its name spaces (the game's bytes go in at run time)."""
        return bytes([3]) + b' ' * 10 + zt.w16(self.length) + zt.w16(self.start) + b'\x00\x80'

    def spans(self):
        """[(first, end, what)] of the RAM this entry writes into the build (code, buffer)."""
        out = [(self.site, self.site + len(self.code()), 'entry')]
        if self.name:
            out.append((self.buf_at(), self.buf_at() + 17, 'header buffer'))
        return out

def engine_problems(entries, engine_sites=()):
    """Why these EngineTape entries cannot go into a build -> [text]; engine_sites: the engine's own (addr, old, new)."""
    out, spans = [], []
    if not entries:
        return ['no entry declared']
    for e in entries:
        if e.kind not in ENGINE_KINDS:
            out.append('0x%04X: kind %r is not save or load' % (e.site, e.kind))
            continue
        if e.name and not (1 <= e.name[1] <= 10 and 0x4000 <= e.name[0] <= 0x10000 - e.name[1]):
            out.append('0x%04X: the name (address, 1 to 10 bytes) %r' % (e.site, e.name))
            continue
        n = len(e.code())
        if len(e.orig) < n:
            out.append('0x%04X: the entry is %d bytes, over the %d of the game\'s own bytes declared there' % (e.site, n,
                                                                                                         len(e.orig)))
        if not (0x4000 <= e.site and e.site + len(e.orig) <= 0x10000):
            out.append('0x%04X: the entry is not in RAM' % e.site)
        if not (0 < e.length and 0x4000 <= e.start and e.start + e.length <= 0x10000):
            out.append('0x%04X: the block 0x%04X, %d bytes, is not in RAM' % (e.site, e.start, e.length))
        if not 0 <= e.flag <= 255:
            out.append('0x%04X: flag %r' % (e.site, e.flag))
        spans += [(a, b, what, e) for a, b, what in e.spans()]
    dead = [(e.site, e.site + len(e.orig)) for e in entries]
    for a, b, what, e in spans:
        if what != 'entry' and not any(c <= a and b <= d for c, d in dead):
            out.append('0x%04X: its %s 0x%04X-0x%04X is not inside the game\'s own tape bytes declared' % (
                e.site, what, a, b - 1))
        for f in entries:
            if f.start < b and a < f.start + f.length:
                out.append('0x%04X: the %s block 0x%04X-0x%04X holds the %s at 0x%04X (a load would write over it)' % (
                    f.site, f.kind, f.start, f.start + f.length - 1, what, a))
        for c, d, w2, g in spans:
            if (c, w2) != (a, what) and a < d and c < b:
                out.append('0x%04X: the %s at 0x%04X and the %s at 0x%04X overlap' % (e.site, what, a, w2, c))
        for at, old, new in engine_sites:
            if at < b and a < at + max(len(old), len(new)):
                out.append('0x%04X: the %s covers the engine\'s own site 0x%04X' % (e.site, what, at))
    saves = {(e.flag, e.length, bool(e.name)) for e in entries if e.kind == 'save'}
    for e in entries:
        if e.kind == 'load' and saves and (e.flag, e.length, bool(e.name)) not in saves:
            out.append('0x%04X: the load asks for flag 0x%02X, %d bytes%s; no save writes that (the card would never '
                       'answer it): the lengths and the name must be the same' % (
                           e.site, e.flag, e.length, ', named' if e.name else ''))
    return sorted(set(out), key=out.index)

LD_TAPE, LD_NONE = bytes.fromhex('DBFE1FC36505'), b'\xB7\xC9'      # the load stub's way on to the tape; OR A, RET (carry clear)


def engine_low_image(tape=True):
    """Alt ROM image 1's low half for a dedicated engine: Sinclair's 0x0000-0x1FFF with only the module's tape jumps
    and SA-BYTES's body stubs (no print, COPY or RST 8 hook: their stubs would need the high half, the engine's).
    tape=False, for a game that never had a tape (a disk game): a load the card cannot answer comes back with carry clear, as
    a bad load does, instead of waiting for a tape on a black screen."""
    rom, h = zt.rom48(), profile()
    low = bytearray(rom[:0x2000])
    for site, orig in ((SA_SITE, SA_ORIG), (LD_SITE, LD_ORIG)):
        if bytes(low[site:site + 3]) != orig:
            raise ValueError('48K ROM differs at 0x%04X' % site)
    sa = bytes.fromhex(h['romsa'])
    low[SA_SITE:SA_SITE + len(sa)] = sa
    low[LD_SITE:LD_SITE + 3] = bytes.fromhex(h['romld'])
    if not tape:
        at = low.find(LD_TAPE, SA_SITE, SA_SITE + len(sa))
        if at < 0:
            raise ValueError('the load stub\'s way to the tape is not where it was')
        low[at:at + len(LD_NONE)] = LD_NONE
    return bytes(low)


def add_to_engine(patch, entries, name, low_page=ALT_LO_PAGE, tape=True):
    """A dedicated engine's Patch made to save to the card through its own tape code's entries: sdengine.install, which also takes a game that
    calls the ROM's tape routines (no entries). -> patch (changed in place)."""
    from . import sdengine
    if not entries:
        raise ValueError('SD for a dedicated engine: no entry declared (ROM tape calls: sdengine.install)')
    return sdengine.install(patch, name, entries, tape, low_page=low_page)


def write_entries(snap, entries):
    """Each EngineTape entry over the game's own bytes in the snapshot's paged RAM (refused where they differ)."""
    top = snap.port7ffd & 7 if snap.is128 else 0
    where = {0x4000: 5, 0x8000: 2, 0xC000: top}
    for e in entries:
        base = e.site & 0xC000
        b = bytearray(snap.banks[where[base]])
        off = e.site - base
        if off + len(e.orig) > 0x4000:
            raise ValueError('SD for a dedicated engine: the entry at 0x%04X crosses a bank' % e.site)
        if bytes(b[off:off + len(e.orig)]) != e.orig:
            raise ValueError('SD for a dedicated engine: the game\'s bytes at 0x%04X are not the declared ones' % e.site)
    for e in entries:                                  # every site checked first: a buffer may sit in another's bytes
        for at, data in [(e.site, e.code())] + ([(e.buf_at(), e.header())] if e.name else []):
            bank, off = where[at & 0xC000], at & 0x3FFF
            b = bytearray(snap.banks[bank])
            b[off:off + len(data)] = data
            snap.banks[bank] = bytes(b)


def _ram(snap):
    if snap.is128:
        return bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[snap.port7ffd & 7]
    return bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0]


def _runs(ram, rom, lo, hi, least=16):
    """RAM addresses holding a copy of rom[lo:hi] runs of at least `least` bytes: [(ram addr, rom addr, length)]."""
    out, seen = [], set()
    for k in range(lo, hi - least + 1, least // 2):
        frag = rom[k:k + least]
        p = ram.find(frag, 0x4000)
        while p >= 0:
            if p - k not in seen:
                s, r = p, k
                while s > 0x4000 and r > lo and ram[s - 1] == rom[r - 1]:
                    s, r = s - 1, r - 1
                n = 0
                while s + n < len(ram) and r + n < hi and ram[s + n] == rom[r + n]:
                    n += 1
                seen.add(s - r)
                out.append((s, r, n))
            p = ram.find(frag, p + 1)
    return sorted(set(out))


def _set_up(ram, a, span=16):
    """True when the span bytes before a hold LD IX,nn / LD IX,(nn) / LD DE,(nn) and a LD DE,nn: the registers a
    tape call needs, set just before it (a call made of stray data bytes rarely has them)."""
    w = ram[max(a - span, 0x4000):a]
    return (b'\xDD\x21' in w or b'\xDD\x2A' in w) and (b'\x11' in w or b'\xED\x5B' in w)


def scan(z80):
    """What the snapshot does to save, load or print, statically: [{kind, at, what, handled, sure}]. sure: the code
    around it looks like a real call (registers set for it, Interface 1 present); otherwise a lead, as code bytes can
    also be data. Either is proven only when a recording or a scripted run reaches it."""
    snap = zt.Z80Snapshot(str(z80))
    ram = _ram(snap)
    rom = zt.rom48()
    chans = ram[0x5C4F] | ram[0x5C50] << 8
    if1 = 0x5CF0 <= chans < 0x6000               # Interface 1's variables at 0x5CB6 push CHANS up
    found = []

    def add(kind, at, what, handled, sure):
        found.append({'kind': kind, 'at': at, 'what': what, 'handled': handled, 'sure': sure})

    for a in range(0x4000, 0x10000 - 2):
        op = ram[a]
        if op in (0xCD, 0xC3) or (op & 0xC7) in (0xC4, 0xC2):          # CALL / JP, conditional too
            t = ram[a + 1] | ram[a + 2] << 8
            how = 'CALL' if op == 0xCD or op & 0xC7 == 0xC4 else 'JP'
            if t in ROM_TAPE:
                add('rom tape', a, '%s %04X %s' % (how, t, ROM_TAPE[t]), True, _set_up(ram, a))
            elif 0x04C9 <= t < 0x053F or 0x0565 <= t < 0x05E3:
                add('rom tape inside', a, '%s %04X: inside SA-BYTES / LD-BYTES' % (how, t), False, _set_up(ram, a))
            elif t == 0x0EAC:
                add('printer', a, '%s 0EAC COPY (to NAME.PBM)' % how, True, op in (0xCD, 0xC3))
            elif t == 0x0EDF:
                add('printer', a, '%s 0EDF CLEAR-PRB (the ZX Printer buffer)' % how, False, op in (0xCD, 0xC3))
        if op == 0xCF and ram[a + 1] in IF1_HOOKS:
            add('interface 1', a, 'RST 8 / %02X %s' % (ram[a + 1], IF1_HOOKS[ram[a + 1]]), False, if1)
        if op in (0xD3, 0xDB) and ram[a + 1] in PORTS:
            add('port', a, '%s (%02X) %s' % ('OUT' if op == 0xD3 else 'IN', ram[a + 1], PORTS[ram[a + 1]]), False,
                False)
        if op == 0x01:
            bc = ram[a + 1] | ram[a + 2] << 8
            if bc in BC_PORTS:
                add('port', a, 'LD BC,%04X %s' % (bc, BC_PORTS[bc]), False, ram[a + 3:a + 5] in (b'\xED\x79',
                                                                                                b'\xED\x78'))
    sa, ld, saves = copy_sites(ram)
    rom1 = not snap.is128 or bool(snap.port7ffd & 0x10)
    for at, hooks in gdos_sites(ram):
        add('+d disk', at, 'G+DOS file routine (RST 8: %s): to <NAME>.TAP on the card' % hooks if rom1 else
            'G+DOS file routine (RST 8: %s): not taken over (ROM 0 paged in the snapshot)' % hooks, rom1, True)
    for at, fn in trdos_sites(ram):
        add('tr-dos disk', at, 'TR-DOS function %02X %s: on <NAME>.TAP on the card' % (fn, TRDOS_FNS.get(fn, '?'))
            if fn in TRDOS_FNS and fn != 0x0E else 'TR-DOS function %02X: answered with an error' % fn, True, True)
    from .diskset import sector_code
    for at, how, what in sector_code(ram):
        if how == 'own':
            add('tr-dos disk', at, 'its own sector code through 0x3D2F (disk ROM routines %s): needs an engine (docs/SDSAVE.md "A disk '
                'game")' % ', '.join('%04X' % w for w in what), False, True)
    for at in p3paw_sites(ram):
        add('+3 disk', at, 'PAW +3 runtime save / load (+3DOS OPEN, WRITE, READ): to <NAME>.TAP on the card as a tape '
            'SAVE / LOAD CODE' if rom1 else 'PAW +3 runtime: not taken over (ROM 0 paged in the snapshot)', rom1, True)
    for game, what, b, off, tape in disk2tape_sites(snap):
        add('disk menu', {5: 0x4000, 2: 0x8000}.get(b, 0xC000) + off, '%s DISK %s: JP to its TAPE routine at %04X (to '
            'the card)' % (game, what, tape) if rom1 else '%s DISK %s: not taken over (ROM 0 paged in the snapshot)' %
            (game, what), rom1, True)
    taken = [a for a in sa + (ld if saves else []) if rom1]
    for lo, hi, what in ((0x04C2, 0x053F, 'SA-BYTES'), (0x0556, 0x0605, 'LD-BYTES')):
        for s_, r, n in _runs(ram, rom, lo, hi):
            if n >= 24:
                inside = any(s_ - 16 <= a < s_ + n for a in taken)
                add('rom tape copy', s_, '%d bytes = ROM %04X-%04X (%s)%s' % (n, r, r + n - 1, what, ', taken over at '
                    'its entry' if inside else ''), inside, n >= 48)
    cp = copy_patches(ram)
    for at in sa:
        jp = cp[at][1]
        how = 'JP 04C6' if len(jp) == 3 else 'CALL 04C6, its own ending at %04X' % (jp[-2] | jp[-1] << 8)
        add('tape routine copy', at, 'SA-BYTES copy (%s here: to the card)' % how if rom1 else
            'SA-BYTES copy: not taken over (ROM 0 paged in the snapshot)', rom1, True)
    unsure = dict(copies_unsure(ram))
    for at in ld:
        add('tape routine copy', at, 'LD-BYTES copy (JP 0562 here: from the card, else the ROM tape loader%s)' %
            ('; NOT KNOWN TO LOAD: ' + unsure[at] if at in unsure else '')
            if saves and rom1 else 'LD-BYTES copy: left as it is (%s)' % ('the program does not save' if rom1 else
                                                                         'ROM 0 paged in the snapshot'),
            saves and rom1, saves)
    left = []
    copy_patches(ram, left)
    for at, why in left:
        add('tape routine copy', at, 'ROM tape routine body: not taken over (%s)' % why, False, True)
    copied = set(sa) | set(ld)
    for m in SAVER_SHAPE.finditer(ram, 0x4000):
        a = m.start()
        w = ram[max(0x4000, a - 48):a + 48]
        if b'\x10\xFE' in w and SHIFT.search(w) and not any(a - 0x80 <= c <= a + 0x10 for c in copied):
            add('own tape saver', a, 'OUT (FE) next to a MIC flip, a bit shift and a DJNZ $ timing loop', False, False)
    for m in re.finditer(rb'\xDB\xFE[\x00-\xff]{0,4}(\xE6\x40|\xCB\x77|\x1F[\x00-\xff]{0,2}\xA9)', ram[0x4000:]):
        add('own tape loader', 0x4000 + m.start(), 'IN (FE) then the EAR bit', False, False)
    if if1:
        add('interface 1', 0x5C4F, 'CHANS = %04X: Interface 1 variables present' % chans, False, True)
    if 0x5C00 < chans < 0xFF00:
        ch = chans
        for _ in range(16):
            if ram[ch] == 0x80:
                break
            out_a, name = ram[ch] | ram[ch + 1] << 8, chr(ram[ch + 4]) if 32 < ram[ch + 4] < 127 else '?'
            normal = (0x09F4, 0x5B34) if snap.is128 else (0x09F4,)          # 128K: ROM 0's channel P
            if name == 'P' and out_a not in normal:
                add('printer', ch, 'channel P output at %04X (a printer interface or driver; its RST 16 output goes '
                    'to NAME.TXT)' % out_a, True, True)
            if name in 'MNTB':
                add('interface 1', ch, 'channel %s open' % name, False, True)
            ch += 5 if name in 'KSRP' else 11
    return snap, found


def report(z80):
    """The scan as text: sure finds by kind, then the leads counted."""
    snap, found = scan(z80)
    lines = ['SD save scan: %s (%s)' % (os.path.basename(str(z80)), '128K' if snap.is128 else '48K')]
    sure = [f for f in found if f['sure']]
    if not sure:
        lines.append('  nothing found that clearly saves, loads or prints')
    kinds = {}
    for f in sure:
        kinds.setdefault(f['kind'], []).append(f)
    for k, fs in kinds.items():
        h = sum(1 for f in fs if f['handled'])
        lines.append('  %-16s %3d, %s' % (k, len(fs), 'taken over by the SD module' if h == len(fs) else
                                         'not handled yet' if not h else '%d taken over' % h))
        for f in fs[:6]:
            lines.append('      %04X  %s' % (f['at'], f['what']))
        if len(fs) > 6:
            lines.append('      ... %d more' % (len(fs) - 6))
    leads = {}
    for f in found:
        if not f['sure']:
            leads[f['kind']] = leads.get(f['kind'], 0) + 1
    if leads:
        lines.append('  leads (bytes that may be data): ' + ', '.join('%s %d' % kv for kv in leads.items()))
    return '\n'.join(lines), found


# ---------------------------------------------------------------------------------------------------- module test
class _Fault(Exception):
    pass


FRAME_T = 69888                 # a frame at 3.5 MHz
SP0 = 0xFE80                    # the program's stack in the test: slot 7, as BASIC's


def _same(a, b, skip=()):
    """Addresses (0x4000-) where RAM images a and b differ, outside the (lo, hi) ranges in skip."""
    return [hex(0x4000 + k) for k in range(len(a)) if a[k] != b[k]
            and not any(lo <= 0x4000 + k < hi for lo, hi in skip)][:6]


class FakeEsp:
    """The Next's Wi-Fi chip (ESP, AT firmware, one connection) with a raw TCP printer behind it, at the UART's ports.
    jobs: what each connection brought the printer; log: the commands. echo: on until ATE0 (as the chip starts);
    refuse: no connection is made; hang_up: the printer closes the connection after so many sends (its job ended);
    absent: no chip at all. CIPSEND takes only a plain number (no leading 0). on_connect: called at each connection
    made (hwtest keeps the screen there)."""

    def __init__(self, echo=True, refuse=False, hang_up=None, absent=False):
        self.echo, self.refuse, self.hang_up, self.absent = echo, refuse, hang_up, absent
        self.rx, self.cmd, self.need, self.sends = bytearray(), bytearray(), 0, 0
        self.conn, self.jobs, self.log, self.ctl = None, [], [], []
        self.on_connect = None

    def say(self, text):
        self.rx += text.encode()

    def write(self, b):
        if self.absent:
            return
        if self.need:
            self.jobs[-1].append(b)
            self.need -= 1
            if not self.need:
                self.sends += 1
                self.say('\r\nRecv bytes\r\n\r\nSEND OK\r\n')
                if self.hang_up and self.sends % self.hang_up == 0:
                    self.conn = None
                    self.say('CLOSED\r\n')
            return
        if self.echo:
            self.rx.append(b)
        self.cmd.append(b)
        if self.cmd.endswith(b'\r\n'):
            c = self.cmd[:-2].decode('latin-1')
            self.cmd = bytearray()
            self.command(c)

    def command(self, c):
        self.log.append(c)
        if c in ('AT', 'AT+CIPMUX=0'):
            self.say('\r\nOK\r\n' if not (c.endswith('=0') and self.conn) else '\r\nlink is builded\r\n\r\nERROR\r\n')
        elif c == 'ATE0':
            self.echo = False
            self.say('\r\nOK\r\n')
        elif c == 'AT+CIPCLOSE':
            self.say('CLOSED\r\n\r\nOK\r\n' if self.conn else '\r\nERROR\r\n')
            self.conn = None
        elif c.startswith('AT+CIPSTART="TCP","'):
            host, _, port = c[19:].partition('",')
            if self.conn:
                self.say('ALREADY CONNECTED\r\n\r\nERROR\r\n')
            elif self.refuse or not port.isdigit():
                self.say('ERROR\r\nCLOSED\r\n')
            else:
                self.conn = (host, int(port))
                self.jobs.append(bytearray())
                if self.on_connect:
                    self.on_connect()
                self.say('CONNECT\r\n\r\nOK\r\n')
        elif c.startswith('AT+CIPSEND='):
            n = c[11:]
            if not self.conn:
                self.say('\r\nlink is not valid\r\n\r\nERROR\r\n')
            elif not (n.isdigit() and n[0] != '0' and 0 < int(n) <= 2048):
                self.say('\r\nERROR\r\n')
            else:
                self.need = int(n)
                self.say('\r\nOK\r\n> ')
        else:
            self.say('\r\nERROR\r\n')


class Machine:
    """A Next as a plain SD build leaves it in the game: 48K, alt ROM image 1 on, automap off, 7FFD locked. RST 8 at
    0x0008 with automap on is the fake esxDOS: each call is checked against what NextZXOS needs (R-Type's loader,
    hardware: games/r_type.md), and the system's 0x5B00-0x5CFF must be the system's own."""
    SYS_OK = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]

    def __init__(self, nex, files=None, fail_write=False, im=1, game_area=True, p7ffd=None, esp=None, alt=None,
                 setup=SETUP_ORG):
        """p7ffd: a 128K build, the program's 7FFD (its bank at the top, the screen it shows, ROM 1, the lock).
        esp: a FakeEsp at the UART (none: the UART holds nothing and takes all). alt: alt ROM image 1 (16K) when the
        build is not the plain SD conversion (a dedicated engine's: nextboot.alt_image(patch)); setup: its setup_call."""
        from . import nextboot
        self.esp = esp
        banks, _, _ = nextboot.load_nex(str(nex))
        self.pages = {}
        for b, data in banks.items():
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(data[:8192]), bytearray(data[8192:])
        self.alt = bytes(alt) if alt is not None else bytes(self.pages[ALT_LO_PAGE]) + bytes(self.pages[ALT_HI_PAGE])
        self.setup_at = setup
        self.sysrom = zt.rom48()
        self.mmu = list(self.SYS_OK)
        self.nr = {0x8C: 0x80, 0x0A: 0x01, 0x08: 0x00}
        self.nr.update({0x50 + k: v for k, v in enumerate(self.mmu)})
        self.p7ffd, self.p1ffd, self.locked, self.sel = 0x30, 0x04, True, 0
        if p7ffd is not None:
            self.p7ffd, self.locked = p7ffd, bool(p7ffd & 0x20)
            self.mmu[6], self.mmu[7] = 2 * (p7ffd & 7), 2 * (p7ffd & 7) + 1
        self.nr.update({0x56: self.mmu[6], 0x57: self.mmu[7], 0x69: 0x40 if self.p7ffd & 8 else 0})
        self.game = (list(self.mmu), self.p7ffd, self.locked)
        self.files = {} if files is None else files
        self.fail_write, self.im, self.bad, self.calls, self.open = fail_write, im, [], [], {}
        # SPACE still down when the card has answered: space = frames after the last card call (None: never down, inf: never let go)
        self.space, self.up_at, self.border = None, 0, None
        # LOAD "": the keys down at each frame (the last stays down), the frames seen, what line 23 showed at each;
        # the folder's other entries (a folder named like a tape file, a text file) come before the files
        self.keys, self.frame, self.line, self.shown = ['', 'ENTER', ''], 0, 0, []
        self.dir_extra = [(0x10, 'GAMES.TAP'), (0x20, 'README.TXT')]
        # NEXLOAD's 0x5B00-0x5BFF and the system variables, then the boot copy (the stub's setup), then the game's own
        self.os = bytearray(range(256)) * 2
        self.os[0x5C] = 0x10
        self.os[0x67] = 0x04
        own = bytes(self.peek(0x5B00 + k) for k in range(0x200))  # the program's, as the .nex holds them
        for k in range(0x200):
            self.poke(0x5B00 + k, self.os[k])
        self._run_setup()
        if game_area:                                            # a pattern, to show what moves
            for k in range(0x500):
                self.poke(0x5B00 + k, (k * 7 + 3) & 255)
        else:                                                    # the program's own, put back as the build does
            for k in range(0x200):
                self.poke(0x5B00 + k, own[k])

    def page(self, m):
        return self.pages.setdefault(m, bytearray(8192))

    def peek(self, a):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            return (self.alt if self.nr[0x8C] & 0x80 else self.sysrom)[a]
        return self.page(m)[a & 0x1FFF]

    def poke(self, a, v):
        m = self.mmu[a >> 13]
        if m != 0xFF:
            self.page(m)[a & 0x1FFF] = v

    def setnr(self, reg, val):
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = val
        if reg == 0x08 and val & 0x80:
            self.locked = False

    def _sim(self, regs):
        from .sk import rw_simulator
        from skoolkit.simulator import R2
        m = self

        class Mem(list):
            def __getitem__(s, a):
                return m.peek(a & 0xFFFF)

            def __setitem__(s, a, v):
                m.poke(a & 0xFFFF, v)
        sim = rw_simulator()(Mem([0] * 65536), regs)
        R = sim.registers

        def nn():
            p = R[24]
            m.setnr(sim.memory[p + 2], sim.memory[p + 3])
            R[15] = R2[R[15]]
            R[24] = (p + 4) & 0xFFFF

        def na():
            p = R[24]
            m.setnr(sim.memory[p + 2], R[0])
            R[15] = R2[R[15]]
            R[24] = (p + 3) & 0xFFFF
        sim.after_ED[0x91], sim.after_ED[0x92] = nn, na

        class Tr:
            def read_port(s, regs_, port):
                if port == 0x253B:
                    return m.raster() if m.sel == 0x1F else m.nr.get(m.sel, 0)
                if port & 0xFF == 0xFE:
                    down = m.space is not None and regs_[25] < m.up_at and not port >> 15
                    return m.keyport(port >> 8) & (0xFE if down else 0xFF)
                if port == 0x133B:                                 # the UART: bit 0 a byte waits
                    return 1 if m.esp and m.esp.rx else 0
                if port == 0x143B:
                    return m.esp.rx.pop(0) if m.esp and m.esp.rx else 0
                return 0xFF

            def write_port(s, regs_, port, value, *x):
                if port == 0x133B:
                    if m.esp:
                        m.esp.write(value)
                elif port in (0x143B, 0x153B):
                    if m.esp:
                        m.esp.ctl.append((port, value))
                elif port & 0xFF == 0xFE:
                    m.border = value & 7
                elif port == 0x243B:
                    m.sel = value
                elif port == 0x253B:
                    m.setnr(m.sel, value)
                elif port == 0x7FFD:
                    if not m.locked:
                        m.p7ffd = value
                        m.setnr(0x56, 2 * (value & 7))
                        m.setnr(0x57, 2 * (value & 7) + 1)
                        m.nr[0x69] = (m.nr.get(0x69, 0) & 0xBF) | (0x40 if value & 8 else 0)
                        m.locked = bool(value & 0x20)
                elif port == 0x1FFD:
                    if not m.locked:
                        m.p1ffd = value
        sim.set_tracer(Tr())
        return sim

    KEYS = {'6': (4, 4), '7': (4, 3), 'Q': (2, 0), 'A': (1, 0), 'ENTER': (6, 0), 'SPACE': (7, 0)}

    def raster(self):
        """NextReg 0x1F: each read a line later (312 a frame); at line 192 a frame has passed."""
        self.line = (self.line + 1) % 312
        if self.line == 192:
            self.frame += 1
            self.shown.append(self.line23())
        return self.line & 255

    def keyport(self, rows):
        k = self.keys[min(self.frame, len(self.keys) - 1)] if self.keys else ''
        v = 0xFF
        for name in filter(None, k.split('+')):
            r, b = self.KEYS[name]
            if not rows >> r & 1:
                v &= ~(1 << b)
        return v

    def line23(self):
        """Screen line 23 read back as the ROM's characters ('?' for anything else)."""
        font = {bytes(self.peek(0x3D00 + 8 * c + j) for j in range(8)): chr(0x20 + c) for c in range(96)}
        return ''.join(font.get(bytes(self.peek(0x50E0 + col + 256 * j) for j in range(8)), '?') for col in range(32))

    def _run_setup(self):
        save = list(self.mmu)
        self.setnr(0x56, 2 * zt.STUB_BANK)
        self.setnr(0x57, 2 * zt.STUB_BANK + 1)
        sim = self._sim({'PC': self.setup_at, 'SP': 0xDFF0})
        R = sim.registers
        self.poke(0xDFF0, 0x00)
        self.poke(0xDFF1, 0xFF)                                  # return to 0xFF00
        n = 0
        while R[24] != 0xFF00:
            sim.opcodes[sim.memory[R[24]]]()
            n += 1
            if n > 100000:
                raise _Fault('setup does not return')
        if self.mmu[5] != 5:
            raise _Fault('setup left slot 5 at %d' % self.mmu[5])
        for k, v in enumerate(save):
            self.setnr(0x50 + k, v)

    # ------------------------------------------------------------------ the fake esxDOS
    def esx(self, R, sim):
        mem = sim.memory
        sp = R[12]
        ret = mem[sp] | mem[sp + 1] << 8
        fn = mem[ret]
        ix, hl = R[8] << 8 | R[9], R[6] << 8 | R[7]
        a, bc, de = R[0], R[2] << 8 | R[3], R[4] << 8 | R[5]

        def bad(*x):
            self.bad.append(('esx %02X' % fn,) + x)
        if self.mmu != self.SYS_OK:
            bad('slots', self.mmu)
        if self.nr[0x8C] & 0x80:
            bad('alt ROM on')
        if not self.nr[0x0A] & 0x10:
            bad('automap off')
        if (self.p7ffd, self.p1ffd) != (0x10 | self.game[1] & 8, 0x04) or mem[0x5B5C] != self.p7ffd or \
                mem[0x5B67] != 0x04:
            bad('paging', hex(self.p7ffd), hex(self.p1ffd), hex(mem[0x5B5C]), hex(mem[0x5B67]))
        if (R[10] << 8 | R[11]) != 0x5C3A:
            bad('IY')
        if not 0x4000 <= sp < 0xBFE0:
            bad('stack', hex(sp))
        if hl != ix:
            bad('HL != IX')
        sysarea = bytes(mem[0x5B00 + k] for k in range(0x200))
        osnow = bytearray(self.os)
        osnow[0x5C] = self.p7ffd                                 # BANKM: as the cell writes 7FFD for the call
        if sysarea != bytes(osnow):
            bad('0x5B00-0x5CFF is not the system\'s', [hex(0x5B00 + k) for k in range(0x200)
                                                       if sysarea[k] != osnow[k]][:4])
        if self.im == 2:
            i = R[14] << 8
            vec = mem[i] * 257
            if i < 0x4000 or len({mem[i + k] for k in range(257)}) != 1 or [mem[vec], mem[vec + 1], mem[vec + 2]] \
                    != [0xFB, 0xED, 0x4D]:
                bad('an IM 2 interrupt would not reach EI / RETI', hex(i))
        err = False
        if fn in (0x9A, 0x9D, 0x9E) and not (0x4000 <= ix and ix + (bc if fn != 0x9A else 13) <= 0xBFE0):
            bad('buffer', hex(ix), bc)
        if fn == 0x9A:
            name, p = '', ix
            while mem[p] and len(name) < 64:
                name, p = name + chr(mem[p]), p + 1
            self.calls.append(('open', name, R[2]))
            mode = R[2]
            if a != ord('*'):
                bad('drive', a)
            if mode == 0x01 and name in self.files:
                h = 3 + len(self.open)
                self.open[h], a = [name, 0, 'r'], h
            elif mode == 0x06 and name in self.files:                # a new file only: one is there
                a, err = 0x12, True
            elif mode in (0x0A, 0x0E, 0x06) and not self.fail_write:
                if mode == 0x0E:
                    self.files[name] = b''
                self.files.setdefault(name, b'')
                h = 3 + len(self.open)
                self.open[h], a = [name, 0, 'w'], h
            else:
                a, err = 5, True
        elif fn in (0x9D, 0x9E):
            f = self.open.get(a)
            self.calls.append(('read' if fn == 0x9D else 'write', bc))
            if f is None or (fn == 0x9E and f[2] != 'w'):
                bad('read / write on handle', a)
                err = True
            elif fn == 0x9D:
                d = self.files[f[0]][f[1]:f[1] + bc]
                for k, x in enumerate(d):
                    mem[ix + k] = x
                f[1] += len(d)
                bc = len(d)
            else:
                old = self.files[f[0]]
                new = bytes(mem[ix + k] for k in range(bc))
                self.files[f[0]] = old[:f[1]] + new + old[f[1] + len(new):]
                f[1] += len(new)
        elif fn == 0x9F:
            f = self.open.get(a)
            off = bc << 16 | de
            self.calls.append(('seek', off))
            if f is None or (R[7] != 0):
                bad('seek', a, R[7])
                err = True
            elif off > len(self.files[f[0]]):
                err = True
            else:
                f[1] = off
        elif fn == 0xA1:
            f = self.open.get(a)
            self.calls.append(('fstat',))
            if f is None or not (0x4000 <= ix and ix + 11 <= 0xBFE0):
                bad('fstat', a, hex(ix))
                err = True
            else:
                st = bytes(7) + len(self.files[f[0]]).to_bytes(4, 'little')
                for k, x in enumerate(st):
                    mem[ix + k] = x
        elif fn == 0xA3:
            name, p = '', ix
            while mem[p] and len(name) < 64:
                name, p = name + chr(mem[p]), p + 1
            self.calls.append(('opendir', name, R[2]))
            if a != ord('*') or name != '.' or R[2] != 0 or not 0x4000 <= ix < 0xBFE0:
                bad('opendir', a, name, R[2])
                err = True
            else:
                h = 3 + len(self.open)
                self.open[h], a = ['.', 0, 'd', self.dir_extra + [(0x20, n) for n in self.files]], h
        elif fn == 0xA4:
            f = self.open.get(a)
            self.calls.append(('readdir',))
            if f is None or f[2] != 'd' or not (0x4000 <= ix and ix + 32 <= 0xBFE0):
                bad('readdir', a, hex(ix))
                err = True
            elif f[1] < len(f[3]):
                attr, n = f[3][f[1]]
                st = bytes([attr]) + n.encode() + bytes(5) + len(self.files.get(n, b'')).to_bytes(4, 'little')
                for k, x in enumerate(st):
                    mem[ix + k] = x
                f[1] += 1
                a = 1
            else:
                a = 0
        elif fn == 0xAD:                                             # F_UNLINK
            name, p = '', ix
            while mem[p] and len(name) < 64:
                name, p = name + chr(mem[p]), p + 1
            self.calls.append(('unlink', name))
            if a != ord('*') or not 0x4000 <= ix < 0xBFE0:
                bad('unlink', a, hex(ix))
            if name in self.files and not self.fail_write:
                del self.files[name]
            else:
                a, err = 5, True
        elif fn == 0x9B:
            self.calls.append(('close',))
            err = self.open.pop(a, None) is None
        else:
            bad('function')
            err = True
        self.os[0x10] = (self.os[0x10] + 1) & 255                # the system keeps something of its own there
        mem[0x5B10] = self.os[0x10]
        R[0], R[2], R[3] = a, bc >> 8, bc & 255
        R[1] = (R[1] & 0xFE) | (1 if err else 0)
        for k in (4, 5, 6, 7, 10, 11, 16, 17, 18, 19, 20, 21, 22, 23):
            R[k] = (R[k] * 7 + 0x5A) & 255
        R[26] = 1                                                  # back with interrupts on
        R[12], R[24] = sp + 2, (ret + 1) & 0xFFFF
        self.up_at = R[25] + (self.space or 0) * FRAME_T

    # ------------------------------------------------------------------ one call of the program
    def call(self, entry, regs, limit=3000000, caller=None, sp=None, leaves=None):
        """Run the program's CALL entry with regs (A, F, IX, DE, alternates...) from a stack at SP0 (slot 7, as
        BASIC's) -> ('ret' | 'tape', registers, problems). caller: the return address the call seems to come from
        (0x0771: the ROM's LOAD header search); the run ends when it returns there. sp: the program's own stack, below
        0xC000, for a 128K program that pages banks in the called code. leaves: the value of 7FFD the program itself
        leaves behind (its own routine does not put the bank back)."""
        self.bad = []
        sp0, ret = SP0 if sp is None else sp, 0xFFF0
        if caller is not None:
            ret, sp0 = caller, sp0 - 2
        self.poke(sp0 - 2, ret & 255)
        self.poke(sp0 - 1, ret >> 8)
        base = dict(IY=0x5C3A, **{'^BC': 0x1357, '^DE': 0x2468, '^HL': 0x9ABC})
        base.update(regs)
        sim = self._sim(dict(base, PC=entry, SP=sp0 - 2))
        R = sim.registers
        R[14], R[26], R[27] = 0x3F, 1, self.im
        kept = [R[k] for k in (10, 11, 14, 18, 19, 20, 21, 22, 23)]
        self.up_at = R[25] + (self.space or 0) * FRAME_T
        n, how = 0, None
        while True:
            pc = R[24]
            if pc == ret and R[12] == sp0:
                how = 'ret'
                break
            if pc == 0x0565 and R[12] < sp0:
                how = 'tape'
                break
            if pc == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx(R, sim)
                continue
            if pc == 0x0008 and self.peek(0x0008) != 0xC3:          # not a G+DOS build's JP g_stub
                self.bad.append(('RST 8 with automap off',))
                break
            sim.opcodes[sim.memory[pc]]()
            n += 1
            if n > limit:
                self.bad.append(('no return', hex(pc)))
                break
        if how == 'ret':
            mmu, p7 = self.game[0], self.game[1]
            if leaves is not None:
                mmu, p7 = mmu[:6] + [2 * (leaves & 7), 2 * (leaves & 7) + 1], leaves
            if self.mmu != mmu or self.nr[0x8C] != 0x80 or self.nr[0x0A] != 0x01:
                self.bad.append(('state after', self.mmu, self.nr))
            if (self.p7ffd, self.locked, self.p1ffd) != (p7, self.game[2], 0x04):
                self.bad.append(('7FFD after', hex(self.p7ffd), self.locked, hex(self.p1ffd)))
            if [R[k] for k in (10, 11, 14, 18, 19, 20, 21, 22, 23)] != kept:
                self.bad.append(('IY / I / alternate set not kept',))
            if self.open:
                self.bad.append(('files left open', self.open))
        return how, R, self.bad

    def ram(self):
        return bytes(self.peek(a) for a in range(0x4000, 0x10000))


def tap_block(flag, data):
    s = flag
    for x in data:
        s ^= x
    return bytes([(len(data) + 2) & 255, (len(data) + 2) >> 8, flag]) + bytes(data) + bytes([s])


def header(name, length, start=0x8000, kind=3):
    n = name.encode()[:10].ljust(10)
    return bytes([kind]) + n + bytes([length & 255, length >> 8, start & 255, start >> 8, 0x00, 0x80])


def _test_snapshot(path):
    """A 48K v1 .z80 made here (no game data): RAM filled with a pattern, PC at a JR $ at 0x8000, IM 1."""
    ram = bytearray((a * 31 + (a >> 8) * 7) & 255 for a in range(49152))
    ram[0x4000:0x4002] = b'\x18\xFE'
    ram[0x4010:0x401B] = bytes.fromhex('dd2100801100 01afcdc604'.replace(' ', ''))   # a save call the scan must find
    h = bytearray(30)
    h[6:8] = (0x8000).to_bytes(2, 'little')
    h[8:10] = (0xBF00).to_bytes(2, 'little')
    h[10] = 0x3F
    h[12] = 0x00
    h[23:25] = (0x5C3A).to_bytes(2, 'little')
    h[27] = h[28] = 1
    h[29] = 1
    open(path, 'wb').write(bytes(h) + bytes(ram))


def _test_snapshot128(path, p7ffd):
    """A 128K v3 .z80 made here (no game data): each bank a pattern of its own, PC at a JR $ at 0x8000, the same save
    call as the 48K test, IM 1; p7ffd as given (ROM 1 paged)."""
    banks = {b: bytearray((a * 31 + (a >> 8) * 7 + b * 59) & 255 for a in range(16384)) for b in range(8)}
    banks[2][0:2] = b'\x18\xFE'
    banks[2][0x10:0x1B] = bytes.fromhex('dd2100801100 01afcdc604'.replace(' ', ''))
    h = bytearray(30)
    h[8:10] = (0xBF00).to_bytes(2, 'little')
    h[10] = 0x3F
    h[23:25] = (0x5C3A).to_bytes(2, 'little')
    h[27] = h[28] = 1
    h[29] = 1
    ext = bytearray(54)
    ext[0:2] = (0x8000).to_bytes(2, 'little')
    ext[2] = 4
    ext[3] = p7ffd
    body = b''.join(b'\xFF\xFF' + bytes([b + 3]) + bytes(banks[b]) for b in range(8))
    open(path, 'wb').write(bytes(h) + (54).to_bytes(2, 'little') + bytes(ext) + body)
    return banks


def check128(tmp, probs):
    """128K builds on the model: the program's bank at the top, the screen it shows and its lock are its own again
    after every call (Machine checks each), a save from that bank holds its bytes, a load puts them back there."""
    from . import nextboot as nb
    for p7 in (0x18, 0x13, 0x36):                 # bank 0 + bank 7's screen, bank 3, bank 6 locked (48K mode)
        z80 = os.path.join(tmp, 'sd128_%02x.z80' % p7)
        nex = os.path.join(tmp, 'sd128_%02x.nex' % p7)
        banks = _test_snapshot128(z80, p7)
        build(z80, nex, 'SDTEST.TAP')
        what = '128K 7FFD=%02X' % p7
        sure = [(f['at'], f['handled']) for f in scan(z80)[1] if f['sure']]
        if sure != [(0x8018, True)]:
            probs.append((what, 'scan', sure))
        _, t0, tn = nb.tail_of(nex)
        boot = nb.automap_check(nex)
        if not p7 & 7:                            # nextboot.check compares bank 0 at the top
            boot += nb.check(nex, z80, patch=SdPatch('SDTEST.TAP'), nexload=True, tail=(t0, t0 + tn))
        for p in boot:
            probs.append((what, 'boot') + (tuple(p) if isinstance(p, tuple) else (p,)))
        m = Machine(nex, p7ffd=p7)
        top = bytes(banks[p7 & 7])
        if bytes(m.peek(0xC000 + a) for a in range(0x4000)) != top:
            probs.append((what, 'the model does not show the program\'s bank at the top'))
            continue
        hd = header('BANK', 0x3000, 0xC800)
        for a, v in enumerate(hd):
            m.poke(0xB000 + a, v)
        for entry, regs in ((0x04C2, dict(A=0x00, IX=0xB000, DE=17)), (0x04C2, dict(A=0xFF, IX=0xC800, DE=0x3000))):
            how, R, bad = m.call(entry, regs)
            probs.extend((what, 'save') + tuple(b) for b in bad)
            if how != 'ret' or not R[1] & 1:
                probs.append((what, 'save', how))
        want = tap_block(0, hd) + tap_block(0xFF, top[0x800:0x3800])
        if m.files.get('SDTEST.TAP') != want or m.files.get('BANK.TAP') != want:
            probs.append((what, 'the file is not the bank\'s bytes', len(m.files.get('SDTEST.TAP', b''))))
        for a in range(0xC800, 0xF800):
            m.poke(a, 0)
        m2 = Machine(nex, files=dict(m.files), p7ffd=p7)
        for a in range(0xC800, 0xF800):
            m2.poke(a, 0)
        for regs in (dict(A=0x00, F=1, IX=0xA000, DE=17), dict(A=0xFF, F=1, IX=0xC800, DE=0x3000)):
            how, R, bad = m2.call(0x0556, regs)
            probs.extend((what, 'load') + tuple(b) for b in bad)
            if how != 'ret' or not R[1] & 1:
                probs.append((what, 'load', how))
        # 128K printing: channel P is 0x5B34 (ROM 0's RS232 LPRINT); RST 16 with it current goes to the card (the
        # ROM's print path uses the alternate set, as in print_check)
        m.poke(0xA100, 0x34)
        m.poke(0xA101, 0x5B)
        m.poke(0xA104, ord('P'))
        m.poke(0x5C51, 0x00)
        m.poke(0x5C52, 0xA1)
        for c in b'Hi\r':
            how, R, bad = m.call(0x0010, dict(A=c))
            probs.extend((what, 'print') + tuple(b) for b in bad if b != ('IY / I / alternate set not kept',))
            if how != 'ret':
                probs.append((what, 'print', how))
        if m.files.get('SDTEST.TXT') != b'Hi\r\n':
            probs.append((what, 'channel P 0x5B34 text', m.files.get('SDTEST.TXT')))
        if bytes(m2.peek(a) for a in range(0xC800, 0xF800)) != top[0x800:0x3800]:
            probs.append((what, 'the load did not put the bank back'))
        page = bytes(m2.pages[2 * (p7 & 7)]) + bytes(m2.pages[2 * (p7 & 7) + 1])
        if page[0x800:0x3800] != top[0x800:0x3800]:
            probs.append((what, 'the load went to another bank'))


def print_check(nex):
    """Printing on the Next model -> [problems]: text through PRINT-OUT (0x09F4) with FLAGS bit 1 set, every keyword
    against the ROM's own PO-TOKENS (its letters reach the hook one by one), COPY to a PBM roll, a refusing card."""
    probs = []
    FLAGS = 0x5C3B

    def ck(cond, *what):
        if not cond:
            probs.append(what)

    def machine(**kw):
        m = Machine(nex, **kw)
        m.poke(FLAGS, (m.peek(FLAGS) | 0x02) & 0xFE)              # the printer; FLAGS bit 0 (leading space) clear
        m.poke(0xA100, 0xF4)                                      # a channel P record for the ROM's RST 16
        m.poke(0xA101, 0x09)
        m.poke(0x5C51, 0x00)
        m.poke(0x5C52, 0xA1)                                      # CURCHL
        return m

    def out(m, codes):
        for c in codes:
            how, R, bad = m.call(0x09F4, dict(A=c))
            if how != 'ret' or bad or R[26] != 1:
                probs.append(('character %02X' % c, how, bad[:2], 'IFF %d' % R[26]))
                return
        if m.open:
            probs.append(('files left open',))

    m = machine()
    before = m.ram()
    out(m, b'10' + bytes([0xF5]) + b'"Hi\x60\x7F";' + bytes([13]))
    out(m, bytes([0x80, 0x83, 0x8F, 0x90, 6]) + b'x' + bytes([23, 3, 0]) + b'y' + bytes([22, 5, 1]) + b'z' +
        bytes([16, 2]) + b'a' + bytes([0xA5, 13]))
    want = ('10 PRINT "Hi£©";\r\n ▀█?' + ' ' * 12 + 'x\r\n   y\r\n z' + 'aRND\r\n').encode()
    ck(m.files.get('SDTEST.TXT') == want, 'text', m.files.get('SDTEST.TXT'), want)
    ck(not _same(m.ram(), before, ((SP0 - 32, SP0),)), 'printing changed memory', _same(m.ram(), before,
                                                                                       ((SP0 - 32, SP0),))[:4])
    # characters wait in the module until ENTER: none on the card before it
    m = machine()
    out(m, b'abc')
    ck('SDTEST.TXT' not in m.files, 'text written before its line ended')
    out(m, b'x' * 600 + b'\r')
    ck(m.files.get('SDTEST.TXT') == b'abc' + b'x' * 600 + b'\r\n', 'a 603-character line',
       len(m.files.get('SDTEST.TXT', b'')))
    # every keyword: the module's spelling = the ROM's (PO-TOKENS at 0x0C10 printing it through the hook)
    mine, rom = machine(), machine()
    for t in range(0xA5, 0x100):
        out(mine, b'x' + bytes([t]) + b'y\r')
        out(rom, b'x')
        rom.poke(FLAGS, rom.peek(FLAGS) & 0xFE)
        how, R, bad = rom.call(0x0C10, dict(A=t - 0xA5))
        if how != 'ret' or bad:
            probs.append(('ROM PO-TOKENS', hex(t), how, bad[:2]))
            break
        out(rom, b'y\r')
    a, b = mine.files.get('SDTEST.TXT', b'').split(b'\r\n'), rom.files.get('SDTEST.TXT', b'').split(b'\r\n')
    ck(a == b and len(a) == 92, 'keywords differ from the ROM', [(x, y) for x, y in zip(a, b) if x != y][:5], len(a))
    # COPY: a new PBM, then a second COPY below it (the height rewritten)
    m = machine()
    for k in range(0x1800):
        m.poke(0x4000 + k, (k * 13 + (k >> 8)) & 255)
    for _ in range(2):
        how, R, bad = m.call(0x0EAC, {})
        ck(how == 'ret' and not bad and R[26] == 1, 'COPY', how, bad[:2])
    rows = b''.join(bytes(m.peek(0x4000 | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5 | x) for x in range(32))
                    for y in range(176))
    ck(m.files.get('SDTEST.PBM') == b'P4\n256 00352\n' + rows * 2, 'PBM roll', m.files.get('SDTEST.PBM', b'')[:13],
       len(m.files.get('SDTEST.PBM', b'')))
    # RST 16 to a channel P with the program's own driver (Tasword's Centronics one waits on a port for ever): the
    # card takes it, the driver is never run; through 0x09F4 as before; another channel's driver still runs
    for drv, name, to_card in ((0xA200, 'P', True), (0x09F4, 'P', True), (0xA200, 'X', False)):
        m = machine()
        m.poke(0xA200, 0x18)
        m.poke(0xA201, 0xFE)                                      # the driver: JR $
        m.poke(0xA100, drv & 255)
        m.poke(0xA101, drv >> 8)
        m.poke(0xA104, ord(name))
        m.poke(0xA300, 0xC9)
        ran = []
        for c in b'Hi\x60\r':
            how, R, bad = m.call(0x0010, dict(A=c), limit=200000)
            ran.append(how)
        if to_card:
            ck(ran == ['ret'] * 4 and m.files.get('SDTEST.TXT') == 'Hi£\r\n'.encode(), 'RST 16 channel %s at %04X'
               % (name, drv), ran, m.files.get('SDTEST.TXT'))
        else:
            ck('ret' not in ran and not m.files, 'RST 16 channel %s: its own driver' % name, ran, m.files)
    # a card that refuses: printing and COPY still return
    m = machine(fail_write=True)
    out(m, b'no card\r')
    how, R, bad = m.call(0x0EAC, {})
    ck(how == 'ret' and not bad and not m.files, 'refused card', how, bad[:2])
    return probs


def patch_module(m, old, new):
    """The bytes old, once in the module's page or the print page, made new in Machine m (a negative control)."""
    for pg in (m.page(MP), m.page(PP)):
        at = bytes(pg).find(old)
        if at >= 0:
            pg[at:at + len(old)] = new
            return
    raise ValueError('not in the module: %s' % old.hex())


def module_bytes():
    """Both pages' code, for counting a negative control's site."""
    h = profile()
    return bytes.fromhex(h['module']) + bytes.fromhex(h['print'])


def screen_bmp(peek):
    """The Spectrum screen (peek: address -> byte) as the module's COPY BMP: 4 bits a pixel, 256 x 192 from the
    bottom line up, ink / paper / BRIGHT from the attributes, FLASH not swapped, 16 colours at 0xD7 / 0xFF."""
    import struct
    pal = b''.join(bytes([lv if i & 1 else 0, lv if i & 4 else 0, lv if i & 2 else 0, 0])
                   for i in range(16) for lv in [0xFF if i & 8 else 0xD7])
    out = bytearray(b'BM' + struct.pack('<IIIIiiHHIIiiII', 118 + 24576, 0, 118, 40, 256, 192, 1, 4, 0, 24576, 2835,
                                        2835, 16, 0) + pal)
    for y in range(191, -1, -1):
        for x in range(32):
            p = peek(0x4000 | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5 | x)
            at = peek(0x5800 + (y >> 3) * 32 + x)
            br = 8 if at & 0x40 else 0
            ink, paper = (at & 7) | br, (at >> 3 & 7) | br
            for k in range(4):
                out.append((ink if p >> (7 - 2 * k) & 1 else paper) << 4 | (ink if p >> (6 - 2 * k) & 1 else paper))
    return bytes(out)


BRIGHT = bytes.fromhex('e6401f1f1f')                  # the module's BMP: BRIGHT (attribute bit 6) -> colours 8-15


def bmp_check(nex, patch=None):
    """COPY's colour BMP on the model -> [problems]: one new numbered file each COPY (SDTEST: SDTES001.BMP ...), equal
    to screen_bmp; a number already on the card left alone and skipped; the PBM roll as before. patch = (old, new)."""
    probs = []
    m = Machine(nex, files={'SDTES002.BMP': b'keep'})
    if patch:
        patch_module(m, *patch)
    for k in range(0x1B00):
        m.poke(0x4000 + k, (k * 13 + (k >> 8)) & 255 if k < 0x1800 else (k * 37 + 5) & 255)
    want = []
    for n in range(2):
        how, R, bad = m.call(0x0EAC, {})
        if how != 'ret' or bad:
            probs.append(('BMP: COPY', how, bad[:2]))
        want.append(screen_bmp(m.peek))
        for k in range(0x300):                                   # the second COPY sees other colours
            m.poke(0x5800 + k, (k * 11 + 0x47) & 255)
    got = {n: v for n, v in m.files.items() if n.endswith('.BMP')}
    if got != {'SDTES001.BMP': want[0], 'SDTES002.BMP': b'keep', 'SDTES003.BMP': want[1]}:
        probs.append(('BMP: the files', {n: (len(v), v == want[0], v == want[1]) for n, v in got.items()}))
    if len(m.files.get('SDTEST.PBM', b'')) != 13 + 2 * 176 * 32:
        probs.append(('BMP: the PBM roll', len(m.files.get('SDTEST.PBM', b''))))
    return probs


# What a printer given raw text reads (PC-8, code page 437: HP's default, and most printers'), from NAME.TXT's UTF-8:
# the module's pc8_next (asm/sdsave.asm). The ZX block graphics 0x80-0x8F in PC-8 (shades for the quadrant mixes).
PC8_BLOCKS = {0x2580: 0xDF, 0x2584: 0xDC, 0x2588: 0xDB, 0x258C: 0xDD, 0x2590: 0xDE, 0x2596: 0xB0, 0x2597: 0xB0,
              0x2598: 0xB0, 0x259D: 0xB0, 0x259A: 0xB1, 0x259E: 0xB1, 0x2599: 0xB2, 0x259B: 0xB2, 0x259C: 0xB2,
              0x259F: 0xB2}
PC8_SYMBOLS = bytes([0x9C, ord('c'), 0x20, 0xB0, 0xB0, 0xDF, 0xB0, 0xDE, 0xB1, 0xB2, 0xB0, 0xB1, 0xDD, 0xB2, 0xDC,
                     0xB2, 0xB2, 0xDB]) + b'\r\n'   # 0x60, 0x7F, 0x80-0x8F, ENTER as the printer gets them


def pc8(text, charset='pc8'):
    """NAME.TXT's UTF-8 as the module sends it to a network printer (one TBUF, nothing cut). charset: PRINTER.CFG's
    word after the address: pc8 (the default; code page 437, what most printers read raw text as), utf8 (as it is),
    ascii (as pc8, then every byte above 0x7F a '#')."""
    if charset == 'utf8':
        return bytes(text)
    out = bytearray()
    for ch in text.decode('utf-8'):
        o = ord(ch)
        out.append(o if o < 0x80 else 0x9C if o == 0xA3 else ord('c') if o == 0xA9 else PC8_BLOCKS.get(o, ord('?')))
    return bytes(b if b < 0x80 or charset != 'ascii' else ord('#') for b in out)


def net_check(nex, patch=None):
    """Printing to a network printer (PRINTER.CFG) through the fake ESP -> [problems]: each line to the printer as to
    NAME.TXT, the folder's file before the root's, a port given, the printer hanging up, no chip, no connection, no
    file (the chip left alone). patch = (old, new) bytes in the module."""
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(what)

    def run(files, text, **kw):
        esp = FakeEsp(**kw)
        m = Machine(nex, files=dict(files), esp=esp)
        if patch:
            patch_module(m, *patch)
        m.poke(0x5C3B, (m.peek(0x5C3B) | 0x02) & 0xFE)
        for c in text:
            how, R, bad = m.call(0x09F4, dict(A=c), limit=6000000)
            if how != 'ret' or bad:
                probs.append(('network print, character %02X' % c, how, bad[:2]))
                break
        return m, esp

    text = b'Hello\rWorld!\r' + b'x' * 600 + b'\rHi\r'
    want = b'Hello\r\nWorld!\r\n' + b'x' * 600 + b'\r\nHi\r\n'
    m, esp = run({'PRINTER.CFG': b'192.168.1.50\r\n'}, text)
    ck(m.files.get('SDTEST.TXT') == want, 'network print: NAME.TXT', m.files.get('SDTEST.TXT', b'')[:20])
    ck([bytes(j) for j in esp.jobs] == [want] and esp.conn == ('192.168.1.50', 9100),
       'network print: the printer got the text (one job, port 9100)', [len(j) for j in esp.jobs], esp.conn)
    sym = bytes([0x60, 0x7F]) + bytes(range(0x80, 0x90)) + b'\r'
    m2, esp2 = run({'PRINTER.CFG': b'192.168.1.50\r\n'}, sym)
    ck([bytes(j) for j in esp2.jobs] == [pc8(m2.files.get('SDTEST.TXT', b''))] and
       bytes(esp2.jobs[0] if esp2.jobs else b'') == PC8_SYMBOLS,
       'network print: pound, copyright and block graphics in PC-8', [bytes(j) for j in esp2.jobs][:1])
    for cfg, cs, conn in ((b'192.168.1.50 9100 UTF8\r\n', 'utf8', ('192.168.1.50', 9100)),
                          (b'1.2.3.4 ascii\n', 'ascii', ('1.2.3.4', 9100)),
                          (b'1.2.3.4:631 pc8\n', 'pc8', ('1.2.3.4', 631))):
        m2, esp2 = run({'PRINTER.CFG': cfg}, sym)
        txt = m2.files.get('SDTEST.TXT', b'')
        ck([bytes(j) for j in esp2.jobs] == [pc8(txt, cs)] and esp2.conn == conn and b'\xe2\x96' in txt,
           'network print: PRINTER.CFG %r' % cfg, [bytes(j) for j in esp2.jobs][:1], esp2.conn)
    ck(esp.log[:4] == ['AT', 'ATE0', 'AT+CIPCLOSE', 'AT+CIPMUX=0'] and esp.log.count('AT') == 1,
       'network print: the chip set up once', esp.log[:6])
    ck((0x153B, 0x10) in esp.ctl, 'network print: the ESP\'s UART not chosen', esp.ctl[:3])
    sends = [c for c in esp.log if c.startswith('AT+CIPSEND=')]
    ck(sends == ['AT+CIPSEND=7', 'AT+CIPSEND=8', 'AT+CIPSEND=255', 'AT+CIPSEND=255', 'AT+CIPSEND=92',
                 'AT+CIPSEND=4'], 'network print: the sends', sends)
    m, esp = run({'PRINTER.CFG': b'  printer.lan 9101\r\n', '/PRINTER.CFG': b'1.2.3.4\n'}, b'A\r')
    ck(esp.conn == ('printer.lan', 9101), 'network print: the folder\'s PRINTER.CFG, its port', esp.conn)
    m, esp = run({'/PRINTER.CFG': b'1.2.3.4:631'}, b'A\r')
    ck(esp.conn == ('1.2.3.4', 631), 'network print: the root\'s PRINTER.CFG, HOST:PORT', esp.conn)
    m, esp = run({'PRINTER.CFG': b'10.0.0.9\n'}, b'one\rtwo\rthree\r', hang_up=1)
    ck([bytes(j) for j in esp.jobs] == [b'one\r\n', b'two\r\n', b'three\r\n'], 'network print: the printer hung up',
       [bytes(j) for j in esp.jobs])
    for kw, what in ((dict(refuse=True), 'no connection'), (dict(absent=True), 'no chip')):
        m, esp = run({'PRINTER.CFG': b'10.0.0.9\n'}, b'one\rtwo\r', **kw)
        ck(m.files.get('SDTEST.TXT') == b'one\r\ntwo\r\n', 'network print, %s: NAME.TXT' % what)
        ck(len([c for c in esp.log if c.startswith('AT+CIPSTART')]) <= 1, 'network print, %s: tried again' % what,
           esp.log)
    m, esp = run({'PRINTER.CFG': b'# the printer\r\n\r\n; and\r\n// comments\r\n10.0.0.7 9102 utf8\r\n# after\r\n'}, b'A\r')
    ck(esp.conn == ('10.0.0.7', 9102), 'network print: comment and blank lines before the setting', esp.conn)
    m, esp = run({'PRINTER.CFG': b'xerox.lan\r\n'}, b'A\r')
    ck(esp.conn == ('xerox.lan', 9100), 'network print: an x in a name is not the template\'s xxx', esp.conn)
    for files, what in (({}, 'no PRINTER.CFG'), ({'PRINTER.CFG': b'\r\n'}, 'an empty PRINTER.CFG'),
                        ({'PRINTER.CFG': PRINTER_TEMPLATE}, 'the template (xxx)'),
                        ({'PRINTER.CFG': b'# only\r\n; comments\r\n'}, 'a PRINTER.CFG of comments')):
        m, esp = run(files, b'one\r')
        ck(not esp.log and not esp.ctl and m.files.get('SDTEST.TXT') == b'one\r\n', 'network print, %s: the chip '
           'was used' % what, esp.log[:3])
    return probs


# COPY to the network printer (asm/sdsave.asm net_copy), as a job of its own, all 192 lines, one dot a pixel at 75 dpi
# (8.7 x 6.5 cm). Kinds (PRINTER.CFG COPY=): pcl (the default) and ps in colour from the attributes (ink / paper /
# BRIGHT, FLASH not swapped, the BMP's 16 colours but plain white printed as the page's white: print_rgb); pclmono and
# psmono in black and white (the pixels as they are).
# Built here independently of the module.
PCL_HEAD = b'\x1b%-12345X\x1bE\x1b*t75R\x1b*p150x150Y'
PCL_CID = b'\x1b*v6W\x00\x01\x04\x08\x08\x08'          # RGB, indexed by pixel, 4 bits an index, 8 bits a primary
PCL_GO = b'\x1b*r256s1A\x1b*b2M'                        # 256 pixels a row, at the cursor, rows packed (mode 2)
PCL_END = b'\x1b*rB\x1bE\x1b%-12345X'
PS_HEAD = b'%!PS\n% ZX Spectrum screen, COPY from a NexClash SD build\n'
PS_MONO = (b'/r 32 string def gsave 40 559.68 translate 245.76 184.32 scale\n'
           b'256 192 true [256 0 0 -192 0 192] {currentfile r readhexstring pop} imagemask\n')
PS_COL = b'/p 6144 string def /a 768 string def currentfile p readhexstring\n'
PS_ATTR = b'pop pop currentfile a readhexstring\n'
PS_DRAW = (b'pop pop\n'
           b'/k 215 255 div def /c 8 string def /v {and 0 ne {L} {0} ifelse} def\n'
           b'/col {dup 7 and 7 eq {pop 1 1 1} {dup 2 v exch dup 4 v exch 1 v} ifelse setrgbcolor} def\n'
           b'gsave 40 744 translate 0.96 -0.96 scale\n'
           b'0 1 23 {/y exch def 0 1 31 {/x exch def /t a y 32 mul x add get def\n'
           b'/L t 64 and 0 ne {1} {k} ifelse def\n'
           b't -3 bitshift col x 8 mul y 8 mul moveto 8 0 rlineto 0 8 rlineto -8 0 rlineto closepath fill\n'
           b't col 0 1 7 {/r exch def c r p y 8 mul r add 32 mul x add get put} for\n'
           b'8 8 true [1 0 0 1 x -8 mul y -8 mul] {c} imagemask} for} for\n')
PS_END = b'grestore showpage\n'
COPY_CHUNK = 1024                                     # the module's NBLEN: bytes in one AT+CIPSEND at most
COPY_KINDS = ('pcl', 'ps', 'pclmono', 'psmono')       # the kinds a page-language interpreter renders (render_check)
# COPY=ESCP (never the default): Epson ESC/P, the 1980s dot-matrix standard (FX / LX / LQ, and ESC/P2), in black: reset
# (ESC @), one direction (ESC U 1), line spacing 24/216 inch (ESC 3 24: 8 dots of 1/72 inch on 9-pin printers, of 1/60
# on 24-pin, where n is in 180ths), then 24 bands of ESC * 0 (8-dot single density, 60 dpi across), 256 column bytes
# (top dot the high bit) and CR LF; a form feed and ESC @ at the end. 4.3 x 2.7 inches on a 9-pin printer.
ESCP_HEAD = b'\x1b@\x1bU\x01\x1b3\x18'
ESCP_BAND = b'\x1b*\x00\x00\x01'
ESCP_END = b'\x0c\x1b@'


def screen_rows(peek):
    """The screen's 192 pixel lines, top first, 32 bytes each."""
    return [bytes(peek(0x4000 | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5 | x) for x in range(32))
            for y in range(192)]


def spectrum_rgb(n):
    """Colour n (BRIGHT 8, green 4, red 2, blue 1) -> (r, g, b): 0xD7 a primary, 0xFF if BRIGHT."""
    lv = 0xFF if n & 8 else 0xD7
    return (lv if n & 2 else 0, lv if n & 4 else 0, lv if n & 1 else 0)


def print_rgb(n):
    """Colour n as COPY prints it in colour (PCL and PS): spectrum_rgb, but plain white (7, BRIGHT 0) as the page's
    white (0xFF), as BRIGHT white is (owner 2026-12-13: white paper prints white; the BMP keeps the screen's 0xD7)."""
    return (255, 255, 255) if n == 7 else spectrum_rgb(n)


def screen_colours(peek):
    """The screen as 192 lists of 256 colour numbers (0-15), from the pixels and the attributes."""
    out = []
    for y, row in enumerate(screen_rows(peek)):
        line = []
        for x in range(256):
            at = peek(0x5800 + (y >> 3) * 32 + (x >> 3))
            on = row[x >> 3] >> (7 - (x & 7)) & 1
            line.append((at if on else at >> 3) & 7 | (8 if at & 0x40 else 0))
        out.append(line)
    return out


def packbits(data):
    """TIFF PackBits as the module packs a row: a run of 3 or more equal bytes (128 at most) as 1 - n and the byte;
    anything else as n - 1 and the bytes (128 at most), until a run of 3 or more starts."""
    out, i, n = bytearray(), 0, len(data)

    def run(i):
        j = i
        while j < n and j - i < 128 and data[j] == data[i]:
            j += 1
        return j - i

    while i < n:
        r = run(i)
        if r >= 3:
            out += bytes([(1 - r) & 255, data[i]])
            i += r
            continue
        s = i
        i += 1
        while i < n and i - s < 128 and run(i) < 3:
            i += 1
        out += bytes([i - s - 1]) + data[s:i]
    return bytes(out)


def unpackbits(data):
    """PackBits back to bytes (for the decoder)."""
    out, i = bytearray(), 0
    while i < len(data):
        c = data[i]
        if c < 128:
            out += data[i + 1:i + 2 + c]
            i += 2 + c
        elif c > 128:
            out += bytes([data[i + 1]]) * (257 - c)
            i += 2
        else:
            i += 1
    return bytes(out)


def copy_print(peek, kind='pcl'):
    """What COPY sends the network printer for kind (COPY_KINDS, or 'escp')."""
    rows = screen_rows(peek)
    if kind == 'escp':
        bands = []
        for b in range(0, 192, 8):
            cols = bytes(sum((rows[b + k][x >> 3] >> (7 - (x & 7)) & 1) << (7 - k) for k in range(8))
                         for x in range(256))
            bands.append(ESCP_BAND + cols + b'\r\n')
        return ESCP_HEAD + b''.join(bands) + ESCP_END
    if kind == 'psmono':
        return PS_HEAD + PS_MONO + b''.join(r.hex().upper().encode() + b'\n' for r in rows) + PS_END
    if kind == 'ps':
        at = bytes(peek(0x5800 + k) for k in range(768))
        return (PS_HEAD + PS_COL + b''.join(r.hex().upper().encode() + b'\n' for r in rows) + PS_ATTR +
                b''.join(at[k:k + 32].hex().upper().encode() + b'\n' for k in range(0, 768, 32)) + PS_DRAW + PS_END)
    if kind == 'pclmono':
        lines, head = rows, PCL_HEAD
    else:
        lines = [bytes(l[x] << 4 | l[x + 1] for x in range(0, 256, 2)) for l in screen_colours(peek)]
        head = PCL_HEAD + PCL_CID + b''.join(b'\x1b*v%da%db%dc%dI' % (print_rgb(n) + (n,)) for n in range(16))
    body = b''.join(b'\x1b*b%dW' % len(p) + p for p in map(packbits, lines))
    return head + PCL_GO + body + PCL_END


def pcl_decode(data):
    """The PCL COPY sends, read back by a small reader of its own (not the encoder): -> (palette or None, rows of
    pixel values: colour indexes, or 1 for a black dot), or a string saying what it could not read."""
    pal, cid, rows, mode, i, comp = {}, None, [], 0, 0, [0, 0, 0]
    while i < len(data):
        if data[i] != 27:
            return 'a byte outside a command at %d' % i
        if data[i + 1:i + 9] == b'%-12345X':
            i += 9
            continue
        if data[i + 1] in b'E':
            i += 2
            continue
        grp, i = data[i + 1:i + 3], i + 3                   # ESC * x, then parameters: value + letter, upper ends
        while True:
            j = i
            while data[j] in b'-0123456789.':
                j += 1
            val, ch, i = int(data[i:j] or b'0'), chr(data[j]), j + 1
            key = (grp, ch.upper())
            if key == (b'*v', 'W'):
                cid, i = data[i:i + val], i + val
            elif key == (b'*v', 'A'):
                comp[0] = val
            elif key == (b'*v', 'B'):
                comp[1] = val
            elif key == (b'*v', 'C'):
                comp[2] = val
            elif key == (b'*v', 'I'):
                pal[val], comp = tuple(comp), [0, 0, 0]
            elif key == (b'*b', 'M'):
                mode = val
            elif key == (b'*b', 'W'):
                raw = data[i:i + val]
                i += val
                row = unpackbits(raw) if mode == 2 else raw
                if cid:
                    rows.append([row[x >> 1] >> (4 if x % 2 == 0 else 0) & 15 for x in range(len(row) * 2)])
                else:
                    rows.append([row[x >> 3] >> (7 - (x & 7)) & 1 for x in range(len(row) * 8)])
            elif key in ((b'*t', 'R'), (b'*p', 'X'), (b'*p', 'Y'), (b'*r', 'S'), (b'*r', 'A'), (b'*r', 'B')):
                pass
            else:
                return 'an unknown command %r%s at %d' % (grp, ch, i)
            if ch.isupper():
                break
    if cid is not None and cid != PCL_CID[5:]:
        return 'Configure Image Data %s' % cid.hex()
    return (pal if cid is not None else None), rows


def escp_decode(data, pins=9):
    """An ESC/P job read back as a printer puts its dots, by a reader of its own (not the encoder): ESC @, ESC U n,
    ESC 3 n (n/216 inch on 9-pin printers, n/180 on 24-pin), ESC A n (n/72, n/60), ESC * m / ESC K (8-dot, 60 dpi
    across; 1/72 inch a dot down on 9-pin, 1/60 on 24-pin), CR, LF and FF. -> 192 rows of 256 (1: a black dot), the dots
    on a grid of one 8-dot pitch, or a string saying what it could not read (an unknown command, a dot between grid
    lines, a form feed missing, dots outside 256 x 192)."""
    unit = 216 if pins == 9 else 180                  # ESC 3 n: n / unit inch
    pitch = unit // (72 if pins == 9 else 60)          # one 8-dot graphics dot down, in those units
    y, x, sp, i, dots, fed, ff = 0, 0, unit // 6, 0, set(), False, False
    while i < len(data):
        c = data[i]
        if ff:
            if data[i:i + 2] == b'\x1b@' and i + 2 == len(data):
                break
            return 'bytes after the form feed at %d' % i
        if c == 13:
            x, i = 0, i + 1
        elif c == 10:
            y, i = y + sp, i + 1
        elif c == 12:
            ff, i = True, i + 1
        elif c == 27:
            cmd = data[i + 1:i + 2]
            if cmd == b'@':
                sp, i = unit // 6, i + 2
            elif cmd == b'U':
                i += 3
            elif cmd == b'3':
                sp, i = data[i + 2], i + 3
            elif cmd == b'A':
                sp, i = data[i + 2] * (unit // (72 if pins == 9 else 60)), i + 3
            elif cmd in (b'*', b'K'):
                if cmd == b'*':
                    if data[i + 2] != 0:
                        return 'bit image mode %d' % data[i + 2]
                    i += 1
                n = data[i + 2] | data[i + 3] << 8
                cols, i = data[i + 4:i + 4 + n], i + 4 + n
                if len(cols) != n:
                    return 'a bit image cut short'
                for k, v in enumerate(cols):
                    for b in range(8):
                        if v >> (7 - b) & 1:
                            dots.add((x + k, y + b * pitch))
                x += n
            else:
                return 'an unknown command ESC %r at %d' % (cmd, i)
        else:
            return 'a byte outside a command (%02X) at %d' % (c, i)
    if not ff:
        return 'no form feed (the page stays in the printer)'
    rows = [[0] * 256 for _ in range(192)]
    for dx, dy in dots:
        if dy % pitch or not (0 <= dx < 256 and 0 <= dy // pitch < 192):
            return 'a dot off the grid at %d,%d (bands overlap or leave gaps)' % (dx, dy)
        rows[dy // pitch][dx] = 1
    if y // pitch != 192:
        return 'the paper fed %d dots, not 192' % (y // pitch)
    return rows


def escp_check(peek=None, neg=True):
    """COPY=ESCP's job (copy_print) printed by escp_decode on a 9-pin and on a 24-pin printer -> each dot the screen's
    pixel (ink black). Negative controls (neg): the column's bits upside down, line spacing 18/216 (bands overlap) and
    the form feed dropped must each fail. -> [problems]"""
    peek = peek or (lambda a: copy_screen(a - 0x4000))
    want = [[r[x >> 3] >> (7 - (x & 7)) & 1 for x in range(256)] for r in screen_rows(peek)]
    job = copy_print(peek, 'escp')
    probs = []
    for pins in (9, 24):
        got = escp_decode(job, pins)
        if got != want:
            probs.append(('COPY=ESCP does not print as the screen on a %d-pin printer' % pins,
                          got if isinstance(got, str) else sum(a != b for r, q in zip(got, want) for a, b in zip(r, q))))
    if neg:
        flip = bytearray(job)
        k = job.index(ESCP_BAND) + len(ESCP_BAND)
        flip[k:k + 256] = bytes(int('{:08b}'.format(v)[::-1], 2) for v in job[k:k + 256])
        for what, bad in (('the column bits upside down', bytes(flip)),
                          ('line spacing 18/216', job.replace(ESCP_HEAD, ESCP_HEAD[:-1] + b'\x12', 1)),
                          ('no form feed', job[:-len(ESCP_END)])):
            if escp_decode(bad) == want:
                probs.append(('negative control passed', 'COPY=ESCP: ' + what))
    return probs


def png_bytes(w, h, rgb_rows):
    """A plain RGB PNG (rows of (r, g, b))."""
    import struct
    import zlib

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b''.join(b'\0' + bytes(c for px in r for c in px) for r in rgb_rows)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def copy_page_png(pcl):
    """A picture of the page the PCL COPY prints (pcl_decode), an A4 page at 75 dpi with a grey frame: the screen at
    0.5 inch from the top left, one pixel a dot, as the printer puts it (exactly the size on paper at 75 dpi)."""
    got = pcl_decode(pcl)
    if isinstance(got, str):
        raise ValueError(got)
    pal, rows = got
    w, h = 620, 877
    page = [[(255, 255, 255)] * w for _ in range(h)]
    for x in range(w):
        page[0][x] = page[h - 1][x] = (160, 160, 160)
    for y in range(h):
        page[y][0] = page[y][w - 1] = (160, 160, 160)
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            page[37 + y][37 + x] = pal[v] if pal else ((0, 0, 0) if v else (255, 255, 255))
    return png_bytes(w, h, page)


def copy_screen(k):
    """COPY's test screen (k: 0 ... 0x1AFF from 0x4000): the top third mixed bytes, the middle runs of 0 and 255 of
    many lengths, the bottom pairs (runs of 2, which stay as they are when packed); attributes of every kind."""
    if k >= 0x1800:
        return (k * 37 + 5) & 255
    if k < 0x800:
        return (k * 13 + (k >> 8)) & 255
    if k < 0x1000:
        return 255 if (k * k >> 7) & 1 else 0
    return (k >> 1) * 29 & 255


def copy_net_check(nex, patch=None, quick=None):
    """COPY to the network printer through the fake ESP -> [problems]: the picture as copy_print makes it for each
    COPY= kind (PCL also as the default), read back by pcl_decode as the screen's colours (or pixels); a job of its
    own between text jobs, in chunks of at most COPY_CHUNK; the words in either order and case, the characters still
    read; COPY=OFF or any other word sends nothing; no printer, the template or no chip leave COPY to the card; a
    printer that hangs up mid-picture loses only the picture. patch = (old, new) bytes in the module. quick: only
    these kinds' first setting, text then the PCL picture, and COPY=OFF (for the negative controls)."""
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(what)

    def run(files, steps, **kw):
        esp = FakeEsp(**kw)
        m = Machine(nex, files=dict(files), esp=esp)
        if patch:
            patch_module(m, *patch)
        for k in range(0x1B00):
            m.poke(0x4000 + k, copy_screen(k))
        m.poke(0x5C3B, (m.peek(0x5C3B) | 0x02) & 0xFE)
        for st in steps:
            if st == 'COPY':
                how, R, bad = m.call(0x0EAC, {}, limit=400000000)
                if how != 'ret' or bad:
                    probs.append(('network COPY: COPY', how, bad[:2]))
                    break
                continue
            for c in st:
                how, R, bad = m.call(0x09F4, dict(A=c), limit=6000000)
                if how != 'ret' or bad:
                    probs.append(('network COPY, character %02X' % c, how, bad[:2]))
                    break
        return m, esp

    sym = bytes([0x60, 0x7F]) + bytes(range(0x80, 0x90)) + b'\r'
    pics, seen = {}, set()
    for cfg, kind in ((b'10.0.0.5\r\n', 'pcl'), (b'10.0.0.5 copy=ps\n', 'ps'), (b'10.0.0.5 COPY=PCLMONO\r\n', 'pclmono'),
                      (b'10.0.0.5 COPY=PSMONO\r\n', 'psmono'), (b'10.0.0.5 9100 PC8 COPY=PCL\r\n', 'pcl'),
                      (b'# a comment\r\n10.0.0.5:9101\tCopy=Ps ascii\r\n', 'ps'),
                      (b'10.0.0.5 utf8 copy=PclMono\r\n', 'pclmono'), (b'10.0.0.5:9100 COPY=psmono PC8\r\n', 'psmono'),
                      (b'10.0.0.5 COPY=ESCP\r\n', 'escp'), (b'10.0.0.5:9100 pc8 Copy=EscP\r\n', 'escp')):
        if quick is not None and (kind not in quick or kind in seen):
            continue
        seen.add(kind)
        m, esp = run({'PRINTER.CFG': cfg}, ['COPY'])
        want = pics[kind] = copy_print(m.peek, kind)
        jobs = [bytes(j) for j in esp.jobs]
        ck(jobs == [want], 'network COPY: %r sent the %s picture' % (cfg, kind), [len(j) for j in jobs], len(want),
           next((k for k in range(min(len(want), len(jobs[0]) if jobs else 0)) if jobs[0][k] != want[k]), None))
        sends = [int(c[11:]) for c in esp.log if c.startswith('AT+CIPSEND=')]
        ck(sends and max(sends) <= COPY_CHUNK and sum(sends) == len(want), 'network COPY: the chunks', sends[:4])
        ck(esp.log[-1:] == ['AT+CIPCLOSE'] and esp.conn is None, 'network COPY: the job not ended', esp.log[-2:])
        ck(m.files.get('SDTES001.BMP') == screen_bmp(m.peek) and len(m.files.get('SDTEST.PBM', b'')) == 13 + 176 * 32,
           'network COPY: the card files', sorted(m.files))
        if kind.startswith('pcl') and jobs:                     # read back: the screen's colours, or its pixels
            got = pcl_decode(jobs[0])
            if kind == 'pcl':
                pal = {n: print_rgb(n) for n in range(16)}
                ok = not isinstance(got, str) and got[0] == pal and got[1] == screen_colours(m.peek)
            else:
                ok = not isinstance(got, str) and got[0] is None and got[1] == [
                    [r[x >> 3] >> (7 - (x & 7)) & 1 for x in range(256)] for r in screen_rows(m.peek)]
            ck(ok, 'network COPY: the %s picture read back is not the screen' % kind,
               got if isinstance(got, str) else len(got[1]))
        if kind == 'escp' and jobs:                              # printed back by the ESC/P reader
            got = escp_decode(jobs[0])
            ck(got == [[r[x >> 3] >> (7 - (x & 7)) & 1 for x in range(256)] for r in screen_rows(m.peek)],
               'network COPY: the ESC/P picture prints other than the screen', got if isinstance(got, str) else '')
    if 'ps' in pics and quick is None:
        m, esp = run({'PRINTER.CFG': b'10.0.0.5:9101 COPY=PS UTF8\r\n'}, [sym, 'COPY', b'after\r'])
        jobs = [bytes(j) for j in esp.jobs]
        ck(jobs == [pc8(m.files.get('SDTEST.TXT', b'')[:-7], 'utf8'), pics['ps'], b'after\r\n'] and
           esp.conn == ('10.0.0.5', 9101),
           'network COPY: text, picture, text as three jobs (COPY=PS before UTF8)', [len(j) for j in jobs], esp.conn)
    if 'pcl' in pics:
        m, esp = run({'PRINTER.CFG': b'10.0.0.5 ascii\r\n'}, [sym, 'COPY'])
        jobs = [bytes(j) for j in esp.jobs]
        ck(jobs == [pc8(m.files.get('SDTEST.TXT', b''), 'ascii'), pics['pcl']],
           'network COPY: text then the PCL picture', [len(j) for j in jobs])
    offs = (b'10.0.0.5 9100 ASCII COPY=OFF\r\n', b'10.0.0.5 copy=off\r\n', b'10.0.0.5 COPY=XYZ PC8\r\n',
            b'10.0.0.5 COPY=PCLX\r\n', b'10.0.0.5 COPY=PC\r\n', b'10.0.0.5 COPY=MONO\r\n', b'10.0.0.5 COPY=\r\n',
            b'10.0.0.5 COPY=ESC\r\n', b'10.0.0.5 COPY=ESCPX\r\n', b'10.0.0.5 COPY=EPSON\r\n')
    for cfg in offs[:1] if quick is not None else offs:
        m, esp = run({'PRINTER.CFG': cfg}, [sym, 'COPY', b'after\r'])
        cs = 'ascii' if b'ASCII' in cfg else 'pc8'
        ck([bytes(j) for j in esp.jobs] == [pc8(m.files.get('SDTEST.TXT', b''), cs)] and
           'SDTES001.BMP' in m.files, 'network COPY: %r sent the picture or lost the text' % cfg,
           [len(j) for j in esp.jobs])
        m, esp = run({'PRINTER.CFG': cfg}, ['COPY'])
        ck(not esp.log and not esp.ctl and 'SDTES001.BMP' in m.files, 'network COPY: %r used the chip' % cfg,
           esp.log[:3])
    if quick is not None:
        return probs
    for files, what in (({}, 'no PRINTER.CFG'), ({'PRINTER.CFG': PRINTER_TEMPLATE}, 'the template (xxx)')):
        m, esp = run(files, ['COPY'])
        ck(not esp.log and not esp.ctl and 'SDTES001.BMP' in m.files, 'network COPY, %s: the chip was used' % what,
           esp.log[:3])
    m, esp = run({'PRINTER.CFG': b'10.0.0.5\r\n'}, ['COPY'], absent=True)
    ck(not esp.jobs and 'SDTES001.BMP' in m.files, 'network COPY, no chip', esp.log[:3])
    m, esp = run({'PRINTER.CFG': b'10.0.0.5\r\n'}, ['COPY', b'after\r'], hang_up=HANG_UP)
    jobs = [bytes(j) for j in esp.jobs]
    ck(len(pics['pcl']) > (HANG_UP + 1) * COPY_CHUNK and len(jobs) == 2 and
       jobs[0] == pics['pcl'][:HANG_UP * COPY_CHUNK] and jobs[1] == b'after\r\n',
       'network COPY: the printer hung up mid-picture', [len(j) for j in jobs])
    return probs


HANG_UP = 3                                          # copy_net_check: the fake printer hangs up after so many sends


# ---------------------------------------------------------------------------------------------------- render check
# The COPY jobs through real printer-language interpreters: Ghostscript (PostScript) and GhostPCL (PCL), each page at
# RENDER_DPI (two device dots a screen pixel), the picture found near where its language puts it and compared device
# dot by device dot with the screen as it should print (print_rgb, or ink black / paper white). The tools are not
# required: NEXCLASH_GS / NEXCLASH_GPCL, else gswin64c / gs and gpcl6win64 / gpcl6 on the PATH, else tools\ghostscript
# beside the checkout (bin\gswin64c.exe, pcl\ghostpcl-*\gpcl6win64.exe); absent, the check is skipped with a message.
RENDER_DPI = 150
RENDER_AT = {'ps': (40, -744), 'pcl': (54, 72)}        # the picture's top left in points: PS up from the page's
RENDER_SLACK = 8                                        # bottom (-), PCL down from the top (0.5 inch + margins); dots


def print_tools():
    """-> {'ps': Ghostscript, 'pcl': GhostPCL}: each a path, or None when not found."""
    import glob
    import shutil
    here = os.path.join(os.path.dirname(os.path.realpath(ROOT)), 'tools', 'ghostscript')
    out = {}
    for kind, env, names, beside in (
            ('ps', 'NEXCLASH_GS', ('gswin64c', 'gswin32c', 'gs'), [os.path.join(here, 'bin', 'gswin64c.exe')]),
            ('pcl', 'NEXCLASH_GPCL', ('gpcl6win64', 'gpcl6win32', 'gpcl6'),
             sorted(glob.glob(os.path.join(here, 'pcl', 'ghostpcl-*', 'gpcl6win64.exe'))))):
        found = [os.environ.get(env)] + [shutil.which(n) for n in names] + beside
        out[kind] = next((f for f in found if f and os.path.isfile(f)), None)
    return out


def render_job(job, tools=None, png=None):
    """A COPY job (PCL or PostScript, from its first bytes) rendered by its interpreter at RENDER_DPI -> an RGB PIL
    image of its one page (png: also saved there), or a string saying what went wrong (no tool, no page, two pages)."""
    import subprocess
    import tempfile
    from PIL import Image
    kind = 'ps' if job[:4] == b'%!PS' else 'pcl'
    tool = (tools or print_tools())[kind]
    if not tool:
        return 'no %s interpreter' % ('Ghostscript' if kind == 'ps' else 'GhostPCL')
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'job.' + kind)
        open(src, 'wb').write(job)
        args = [tool, '-q', '-dNOPAUSE', '-dBATCH', '-dSAFER', '-sDEVICE=png16m', '-r%d' % RENDER_DPI,
                '-sOutputFile=' + os.path.join(tmp, 'page%d.png')]
        if kind == 'ps':
            args += ['-sPAPERSIZE=a4', '-dFIXEDMEDIA']
        r = subprocess.run(args + [src], capture_output=True, timeout=120)
        pages = sorted(f for f in os.listdir(tmp) if f.startswith('page'))
        if r.returncode or len(pages) != 1:
            return '%s: exit %d, %d pages %s' % (os.path.basename(tool), r.returncode, len(pages),
                                                 (r.stdout + r.stderr)[-200:])
        im = Image.open(os.path.join(tmp, pages[0])).convert('RGB')
        im.load()
    if png:
        im.save(png)
    return im


def render_compare(im, want, kind):
    """The rendered page im against want (192 rows of 256 (r, g, b)), the picture looked for within RENDER_SLACK dots
    of where kind ('ps' or 'pcl') puts it -> None if every device dot of the picture is the colour it should be,
    else a string: the best place and the screen pixels that differ there."""
    import numpy as np
    page = np.asarray(im, dtype=np.uint8)
    k = RENDER_DPI * 96 // 7200                             # device dots a screen pixel (0.96 point)
    exp = np.repeat(np.repeat(np.array(want, dtype=np.uint8), k, 0), k, 1)
    h, w = exp.shape[:2]
    x0, y0 = RENDER_AT[kind]
    x0 = x0 * RENDER_DPI / 72.0
    y0 = y0 * RENDER_DPI / 72.0 + (page.shape[0] if y0 < 0 else 0)
    best = None
    for oy in range(int(y0) - RENDER_SLACK, int(y0) + RENDER_SLACK + 1):
        for ox in range(int(x0) - RENDER_SLACK, int(x0) + RENDER_SLACK + 1):
            if oy < 0 or ox < 0 or oy + h > page.shape[0] or ox + w > page.shape[1]:
                continue
            bad = (page[oy:oy + h, ox:ox + w] != exp).any(axis=2)
            n = int(bad.sum())
            if best is None or n < best[0]:
                best = (n, ox, oy, bad)
            if n == 0:
                return None
    if best is None:
        return 'the page is too small for the picture'
    n, ox, oy, bad = best
    ys, xs = np.nonzero(bad)
    px = sorted({(int(y) // k, int(x) // k) for y, x in zip(ys[:4000], xs[:4000])})
    y, x = px[0]
    return '%d dots differ at best (picture at %d,%d); first screen pixel x %d y %d: %s, not %s' % (
        n, ox, oy, x, y, tuple(int(c) for c in page[oy + y * k, ox + x * k]), tuple(want[y][x]))


def print_screen(peek, kind):
    """The screen as COPY kind should print it: 192 rows of 256 (r, g, b)."""
    if kind.endswith('mono'):
        return [[(0, 0, 0) if r[x >> 3] >> (7 - (x & 7)) & 1 else (255, 255, 255) for x in range(256)]
                for r in screen_rows(peek)]
    return [[print_rgb(n) for n in line] for line in screen_colours(peek)]


def render_check(peek=None, tools=None, neg=True, quiet=False):
    """Each COPY= kind's job (copy_print, of copy_screen unless peek) through Ghostscript / GhostPCL, its page compared
    with print_screen; negative controls (neg): plain white printed grey (the PCL palette entry, the PS colour) and
    one PCL row a pixel out must fail. -> [problems], or None when an interpreter is absent (the check is skipped)."""
    tools = tools or print_tools()
    if not all(tools.values()):
        if not quiet:
            print('sdsave render check: SKIPPED, no %s (NEXCLASH_GS / NEXCLASH_GPCL, the PATH, or tools\\ghostscript '
                  'beside the checkout; docs/SDSAVE.md)' % ' or '.join(
                      n for k, n in (('ps', 'Ghostscript'), ('pcl', 'GhostPCL')) if not tools[k]))
        return None
    peek = peek or (lambda a: copy_screen(a - 0x4000))
    probs = []

    def one(job, kind, what):
        im = render_job(job, tools)
        return im if isinstance(im, str) else render_compare(im, print_screen(peek, kind), kind[:-4]
                                                             if kind.endswith('mono') else kind)
    jobs = {kind: copy_print(peek, kind) for kind in COPY_KINDS}
    for kind, job in jobs.items():
        bad = one(job, kind, kind)
        if bad:
            probs.append(('render: COPY=%s does not print as the screen' % kind.upper(), bad))
    if neg:
        grey = b'\x1b*v215a215b215c7I'
        ps_grey = (jobs['ps'], b'{pop 1 1 1}', b'{pop k k k}')
        row = jobs['pcl'].index(b'\x1b*b', len(PCL_HEAD))
        shifted = bytearray(jobs['pcl'])                    # the first row's first packed byte changed
        shifted[shifted.index(b'W', row) + 2] ^= 0x11
        for what, kind, job in (
                ('plain white printed grey (PCL palette)', 'pcl', jobs['pcl'].replace(b'\x1b*v255a255b255c7I', grey)),
                ('plain white printed grey (PS colour)', 'ps', ps_grey[0].replace(ps_grey[1], ps_grey[2])),
                ('a PCL row changed', 'pcl', bytes(shifted))):
            if job == jobs[kind]:
                probs.append(('render negative control site', what))
            elif not one(job, kind, what):
                probs.append(('render negative control passed', what))
    if not quiet:
        print('sdsave render check: %s' % ('PASSED' if not probs else 'FAILED'))
        for p in probs[:10]:
            print('  ', p)
    return probs



NDEC = bytes.fromhex('1e000664')                     # the module's n_dec: ld e,0 (no digit yet) / ld b,100


def case_load(nex, files, wanted, rom=True, patch=None):
    """The ROM's LOAD "wanted" header search (CALL LD-BYTES from 0x076E, or a program's own loader with rom=False)
    with these card files -> (how, the 17 header bytes loaded, problems). patch = (old, new) bytes in the module."""
    m = Machine(nex)
    m.files = dict(files)
    if patch:
        patch_module(m, *patch)
    for a, v in enumerate(header(wanted, 0)):
        m.poke(0xC000 + a, v)
    how, R, bad = m.call(0x0556, dict(A=0x00, F=0x01, IX=0xC011, DE=17), caller=0x0771 if rom else None)
    return how, bytes(m.peek(0xC011 + a) for a in range(17)), bad


FOLD = bytes.fromhex('fe61d8fe7bd0d620c9')                 # the module's a-z -> A-Z


COPY_SA_PUSH, COPY_SA, COPY_LD, COPY_LD_NC = 0x9000, 0x9040, 0x9200, 0x9260
LD_BYTE = '06b0 181f 08 2007 300f dd7500 180f cb11 ad c0 79 1f 4f 13 1807 dd7e00 ad c0 dd23 1b'     # the ROM's byte loop
LD_BYTE_NC = '06b0 1818 08 2005 dd7500 180a cb11 ad c0 79 1f 4f 13 1802 dd23 1b'               # one without a verify
BODY_SA, BODY_LD, BODY_LD_AT = 0x9600, 0x9300, 0x9A00


def _copies_snapshot(path):
    """The 48K test snapshot with tape-routine copies of the kinds programs carry (made here, no game data):
    0x9000 a SA-BYTES copy that pushes its own return (0x9100: marks 0xA000 = 0x99, then RET), 0x9040 one that does
    not, 0x9200 a loader in Level 9's form (its own prefix, CALL to the LD-BYTES copy at 0x9220, then marks
    0xA001 = 0x55), 0x9260 a loader with no verify in its loop (Nosferatu's form: its callers leave carry clear; marks
    0xA004 = 0x44). The copies' bodies end in RET at once, so unpatched they return having saved / loaded nothing.
    Copies found by their body only (body_sites), made from the ROM's own bytes: 0x9600 an SA-BYTES copy with an
    opening of its own and code of its own after the block (marks 0xA002 = 0x77, then RET); 0x9300 a loader with the
    ROM's prefix that reaches the LD-BYTES body at 0x9A00 through a jump table at 0x9340 (then marks 0xA003 = 0x66).
    Both bodies keep the ROM's timing loops, so unpatched they wait on the tape."""
    _test_snapshot(path)
    d = bytearray(open(path, 'rb').read())

    def put(a, hx):
        b = bytes.fromhex(hx.replace(' ', '')) if isinstance(hx, str) else hx
        d[30 + a - 0x4000:30 + a - 0x4000 + len(b)] = b

    sa = '21801f cb7f 2803 21980c 08 13 dd2b f3 c9'
    put(COPY_SA_PUSH, '210091 e5' + sa)
    put(0x9100, 'f5 3e99 3200a0 f1 c9')
    put(COPY_SA, sa)
    put(COPY_LD, '14 08 15 f3 3e0f d3fe cd2092 f5 3e55 3201a0 f1 c9')
    put(0x9220, 'dbfe 1f e620 f602 4f bf c0 cd0094 c9' + LD_BYTE)
    put(COPY_LD_NC, '14 08 15 f3 3e0f d3fe cd8092 f5 3e44 3204a0 f1 c9')
    put(0x9280, 'dbfe 1f e620 f602 4f bf c0 cd0094 c9' + LD_BYTE_NC)
    put(0x9400, 'c9')
    rom = bytes(zt.rom48())
    for rx, lo, at in ((SA_RX, 0x04D5, BODY_SA + 8), (LD_RX, 0x0562, BODY_LD_AT)):
        m = rx.match(rom, lo)
        b = bytearray(rom[lo:m.end('end')])
        for k in m.groupdict():
            if k.startswith('jp_'):
                v = (rom[m.start(k)] | rom[m.start(k) + 1] << 8) - lo + at
                b[m.start(k) - lo:m.start(k) - lo + 2] = zt.w16(v)
        put(at, bytes(b))
    put(BODY_SA, '21980c 08 13 dd2b f3')
    put(BODY_SA + 8 + 0x053E - 0x04D5, 'f5 3e77 3202a0 f1 c9')
    put(BODY_LD, '14 08 15 f3 cd4093 f5 3e66 3203a0 f1 c9')
    put(0x9340, 'c3' + zt.w16(BODY_LD_AT).hex())
    open(path, 'wb').write(bytes(d))


class _NoCopies(SdPatch):
    """SdPatch without the copies taken over: the negative control of copies_check."""
    def apply(self, snap):
        global _skip
        _skip = True
        try:
            super().apply(snap)
        finally:
            _skip = False


_skip = False                   # True only while _NoCopies builds


def tail_rom_check():
    """Snapshots with SP in the top 16K (made here, no game data): the start-up tail goes to TAIL_ROM in alt ROM image 1
    and the build boots to the snapshot exactly (nextboot.check: registers, all RAM, the ROM view with the tail, paging,
    MMU, $8C), for 48K and for 128K with ROM 1 and bank 1 at 0xC000. 128K with ROM 0 paged (unlocked and locked):
    the tail ends at TAIL_ROM0_RET, ROM 0's RET takes the PC from below SP, and the boot is exact but for those two
    bytes; with interrupts off it is refused. Without tail_in_rom the 48K build must fail as before, and without
    tail_in_rom0 the ROM 0 one. -> problems."""
    import tempfile
    from . import nextboot
    probs = []

    class _NoTailRom(SdPatch):
        def __init__(self, name):
            super().__init__(name)
            self.tail_in_rom = None

    class _NoTailRom0(SdPatch):
        def __init__(self, name):
            super().__init__(name)
            self.tail_in_rom0 = None
    with tempfile.TemporaryDirectory() as tmp:
        for kind, p7, iff in (('48K', None, 1), ('128K ROM 1', 0x11, 1), ('128K ROM 0', 0x01, 1),
                              ('128K ROM 0 locked', 0x21, 1), ('128K ROM 0, DI', 0x01, 0)):
            z = os.path.join(tmp, 't.z80')
            if p7 is None:
                _test_snapshot(z)
            else:
                _test_snapshot128(z, p7)
            d = bytearray(open(z, 'rb').read())
            d[8:10] = (0xFFF0).to_bytes(2, 'little')
            d[27] = d[28] = iff
            open(z, 'wb').write(bytes(d))
            nex = os.path.join(tmp, 't.nex')
            try:
                r = build(z, nex, 'T.TAP')
            except ValueError as e:
                if iff:
                    probs.append(('tail in ROM', kind, 'build refused: %s' % e))
                continue
            if not iff:
                probs.append(('tail in ROM', kind, 'built with interrupts off at 0x%04X' % r[1]))
                continue
            n = nextboot.tail_of(nex)[2]
            if r[1] != (TAIL_ROM if not p7 or p7 & 0x10 else TAIL_ROM0_RET - n):
                probs.append(('tail in ROM', kind, 'tail at 0x%04X' % r[1]))
            bad = nextboot.check(nex, z, SdPatch('T.TAP'), None, nexload=True)
            if bad:
                probs.append(('tail in ROM', kind, bad[:2]))
            for no, when in ((_NoTailRom, p7 is None), (_NoTailRom0, p7 == 0x01)):
                if when:
                    try:
                        zt.convert(z, nex, None, patch=no('T.TAP'), quiet=True)
                        probs.append(('tail in ROM', 'negative control passed', kind, no.__name__))
                    except ValueError:
                        pass
    return probs


def body_rule_check():
    """Copies the body rule must not take over (made here from the ROM's bytes) -> [problems]: the checksum started
    from 0 instead of the flag (the JP into the body one byte early), BIT 7,A for BIT 7,B, an LD-BYTES body with no
    'INC D / EX AF,AF' / DEC D' before it or before its callers, a jump from outside into the bytes the JP covers.
    Two speeds (DEC B / JP Z into the ROM's body): only into the same instruction (04D1, 056B), and a data edge
    routine of its own only when it is LD-EDGE-1 but for timing and border.
    And the unaltered copy must be taken, or the check proves nothing. A copy with its own ending keeps its BREAK exit
    'JP NC,n', but 'JP NC,0' (a reset) becomes RET NC."""
    rom, probs = bytes(zt.rom48()), []

    def copy(rx, lo, at, opening=b''):
        m = rx.match(rom, lo)
        b = bytearray(rom[lo:m.end('end')])
        for k in m.groupdict():
            if k.startswith('jp_'):
                b[m.start(k) - lo:m.start(k) - lo + 2] = zt.w16((rom[m.start(k)] | rom[m.start(k) + 1] << 8) - lo + at)
        ram = bytearray(0x10000)
        ram[at - len(opening):at] = opening
        ram[at:at + len(b)] = b
        return ram, m
    op = bytes.fromhex('08 13 dd2b f3')
    ram, m = copy(SA_RX, 0x04D5, 0x8005, op)
    if [a for a, _ in body_sites(ram)[0]] != [0x8000]:
        probs.append(('body rule', 'the ROM SA-BYTES body not taken', body_sites(ram)))
    k = m.start('jp_L5') - 0x04D5 + 0x8005
    ram[k] -= 1
    if body_sites(ram)[0]:
        probs.append(('body rule', 'checksum from 0 taken over',))
    ram[k] += 1
    k = rom.index(b'\xCB\x78', 0x04D5) - 0x04D5 + 0x8005
    ram[k + 1] = 0x7F
    if body_sites(ram)[0]:
        probs.append(('body rule', 'BIT 7,A taken over',))
    ram[k + 1] = 0x78
    ram[0x9000:0x9003] = b'\xC3\x01\x80'
    if body_sites(ram)[0]:
        probs.append(('body rule', 'a jump into the covered bytes taken over',))
    ram[0x9000:0x9003] = b'\x00\x00\x00'
    for jnc, want in ((b'\xD2\x34\x12', b'\xD2\x34\x12'), (b'\xD2\x00\x00', b'\xD0')):
        r2 = bytearray(ram)                        # its own BREAK ending JP NC,n and its own code after the block
        k = r2.index(b'\x3E\x7F\xDB\xFE\x1F\xD0', 0x8005) + 5
        r2[k:] = jnc + r2[k + 1:-2]
        e = 0x8005 + m.end('end') - 0x04D5 + 2       # where the ROM's RET would be (the copy stops before it)
        r2[e:e + 3] = b'\xC3\x00\x90'
        got = body_sites(r2)[0]
        if got != [(0x8000, b'\xCD\xC6\x04' + want + b'\xC3' + zt.w16(e))]:
            probs.append(('body rule', 'own ending %s: shim' % jnc.hex(), got))
    for z, want in ((0x04D1, [0x8000]), (0x04D2, [])):     # two speeds: B=1 on in the ROM's body at 04D1 only
        r2, _ = copy(SA_RX, 0x04D5, 0x8009, bytes.fromhex('08 05 ca') + zt.w16(z) + bytes.fromhex('13 dd2b f3'))
        if [a for a, _ in body_sites(r2)[0]] != want:
            probs.append(('body rule', 'two speeds SA, JP Z,%04X' % z, body_sites(r2)[0]))
    ram, m = copy(LD_RX, 0x0562, 0x8030, bytes.fromhex('14 08 15'))
    k = m.start('jp_LE') - 0x0562 + 0x8030
    two = bytearray(ram)                              # LD C,A / DEC B / JP Z,056B / CP A ...
    two[k:k + 2] = zt.w16((ram[k] | ram[k + 1] << 8) + 4)
    two[0x8038:] = b'\x05\xCA\x6B\x05' + two[0x8038:-4]
    edge = rom.index(bytes.fromhex('3e163d20fd'), 0x05E7)
    for z, e, want in ((0x056B, None, [0x8030]), (0x056C, None, []), (0x056B, b'\xE6\x20', [0x8030]),
                       (0x056B, b'\xE6\x40', [])):
        r2 = bytearray(two)
        r2[0x803A:0x803C] = zt.w16(z)
        if e:                                          # the data's LD-EDGE-1 is a copy (another speed) at 0x8200
            r2[0x8200:0x821E] = rom[edge:edge + 30].replace(b'\xE6\x20', e)
            c = m.start('c_Pc') - 0x0562 + 0x8030 + 4
            r2[c:c + 2] = b'\x00\x82'
        if [a for a, _ in body_sites(r2)[1]] != want:
            probs.append(('body rule', 'two speeds LD, JP Z,%04X edge %s' % (z, e and e.hex()), body_sites(r2)[1]))
    lm = LD_RX.match(rom, 0x0562)                     # a loader starting on the leader at once (LD_RX2), at 0x8100

    def quick(open_=True, edge=b'\xE6\x20', lh=0, flag=0x56):
        r = bytearray(0x10000)
        if open_:
            r[0x80F0:0x80F9] = bytes.fromhex('3e56b73708 21 0081 e5')
        b = bytearray(bytes.fromhex('dbfe1fe6204f 2600 0690cd2082 30f7 3ebfb8 30f2 24 20f1'
                                    '06c3cd0082 30e8 78fed4 30f4 cd0082 d0 2600 06c0 18'))
        b[14] = (b[14] + lh) & 255                       # leader JR NC (to LH)
        tail = bytearray(rom[lm.start('LP'):lm.end('end')])
        at = 0x8100 + len(b) + 1
        b.append(lm.start('LM') - lm.start('LP'))
        k = lm.start('jp_LE') - lm.start('LP')
        tail[k:k + 2] = zt.w16((rom[lm.start('jp_LE')] | rom[lm.start('jp_LE') + 1] << 8) - lm.start('LP') + at)
        k = lm.start('c_Qc') - lm.start('LP')
        tail[k:k + 2] = b'\x20\x82'
        r[0x8100:0x8100 + len(b) + len(tail)] = b + tail
        r[0x8200:0x821E] = rom[edge_at:edge_at + 30].replace(b'\xE6\x20', edge)
        r[0x8220:0x8224] = bytes.fromhex('cd0082d0')
        if flag is not None:                             # its save half: LD A,flag ... the ROM's SA-BYTES body
            sr, _ = copy(SA_RX, 0x04D5, 0x9009, bytes.fromhex('3e') + bytes([flag]) + bytes.fromhex('2180c0e5 21980c'
                                                                                               ' 08 13 dd2b f3'))
            r[0x8FF0:0xA000] = sr[0x8FF0:0xA000]
        return [a for a, _ in body_sites(r)[1]]
    edge_at = rom.index(bytes.fromhex('3e163d20fd'), 0x05E7)
    for kw, want in ((dict(), [0x8100]), (dict(open_=False), []), (dict(edge=b'\xE6\x40'), []), (dict(lh=-1), []),
                     (dict(flag=None), []), (dict(flag=0x57), [])):
        if quick(**kw) != want:
            probs.append(('body rule', 'loader on the leader at once %s' % kw, quick(**kw)))
    if [a for a, _ in body_sites(ram)[1]] != [0x8030]:
        probs.append(('body rule', 'the ROM LD-BYTES body not taken', body_sites(ram)))
    ram[0x802D:0x8030] = b'\x00\x00\x00'
    if body_sites(ram)[1]:
        probs.append(('body rule', 'LD-BYTES body without INC D / EX AF,AF\' / DEC D taken over',))
    return probs


def copies_check(neg=False):
    """The program's own SA-BYTES / LD-BYTES copies on the model -> [problems]: a save through each SA copy reaches the
    card (and the copy's own return runs), a load through the LD copy reads it back (and its own ending runs); the
    scan lists them as handled. neg: built without the jumps -> must give problems."""
    import tempfile
    probs = []
    with tempfile.TemporaryDirectory() as tmp:
        z80, nex = os.path.join(tmp, 'sdtest.z80'), os.path.join(tmp, 'sdtest.nex')
        _copies_snapshot(z80)
        if neg:
            r = zt.convert(z80, nex, None, patch=_NoCopies('SDTEST.TAP'), quiet=True)
            done = zt.automap_off(open(nex, 'rb').read())
            open(nex, 'wb').write(done)
        else:
            build(z80, nex, 'SDTEST.TAP')
            got = sorted((f['at'], f['handled']) for f in scan(z80)[1] if f['kind'] == 'tape routine copy')
            if got != [(COPY_SA_PUSH + 4, True), (COPY_SA, True), (COPY_LD + 0x20, True),
                       (COPY_LD_NC + 0x20, True), (BODY_SA + 3, True),
                       (BODY_LD_AT, True)]:
                probs.append(('scan of the copies', got))
        m = Machine(nex)
        small = bytes(m.peek(0x8100 + a) for a in range(0x20))
        how, R, bad = m.call(COPY_SA, dict(A=0xFF, IX=0x8100, DE=0x20))
        probs += [('SA copy',) + tuple(b) for b in bad]
        data = bytes(m.peek(0x8000 + a) for a in range(0x100))
        how2, R, bad = m.call(COPY_SA_PUSH, dict(A=0xFF, IX=0x8000, DE=0x100))
        probs += [('SA copy (own return)',) + tuple(b) for b in bad]
        want = tap_block(0xFF, small) + tap_block(0xFF, data)
        if (how, how2) != ('ret', 'ret') or m.files.get('SDTEST.TAP') != want:
            probs.append(('saves through the copies', how, how2, len(m.files.get('SDTEST.TAP', b''))))
        if m.peek(0xA000) != 0x99:
            probs.append(('the copy\'s own return did not run',))
        for a in range(0x100):
            m.poke(0x8000 + a, 0)
        how, R, bad = m.call(COPY_LD, dict(A=0xFF, F=0x01, IX=0x8000, DE=0x100))
        probs += [('LD copy',) + tuple(b) for b in bad]
        if how != 'ret' or bytes(m.peek(0x8000 + a) for a in range(0x100)) != data or not R[1] & 1:
            probs.append(('load through the copy', how, bool(R[1] & 1)))
        if m.peek(0xA001) != 0x55:
            probs.append(('the loader\'s own ending did not run',))
        for a in range(0x100):
            m.poke(0x8000 + a, 0)
        how, R, bad = m.call(COPY_LD_NC, dict(A=0xFF, F=0x00, IX=0x8000, DE=0x100))    # no SCF: this copy always loads
        probs += [('LD copy without a verify',) + tuple(b) for b in bad]
        if how != 'ret' or bytes(m.peek(0x8000 + a) for a in range(0x100)) != data or not R[1] & 1 or m.peek(0xA004) != 0x44:
            probs.append(('load through the copy without a verify, carry clear', how, bool(R[1] & 1), m.peek(0xA004)))
        m.files.pop('SDTEST.TAP', None)
        data = bytes(m.peek(0x8000 + a) for a in range(0x80))
        how, R, bad = m.call(BODY_SA, dict(A=0xFF, IX=0x8000, DE=0x80))
        probs += [('SA body copy',) + tuple(b) for b in bad]
        if how != 'ret' or m.files.get('SDTEST.TAP') != tap_block(0xFF, data) or m.peek(0xA002) != 0x77:
            probs.append(('save through the body copy (own ending)', how, len(m.files.get('SDTEST.TAP', b'')),
                          m.peek(0xA002)))
        elif (R[8] << 8 | R[9], R[4] << 8 | R[5]) != (0x8080, 0xFFFF):
            probs.append(('IX, DE after the body copy\'s save', R[8] << 8 | R[9], R[4] << 8 | R[5]))
        for a in range(0x80):
            m.poke(0x8000 + a, 0)
        how, R, bad = m.call(BODY_LD, dict(A=0xFF, F=0x01, IX=0x8000, DE=0x80))
        probs += [('LD body copy',) + tuple(b) for b in bad]
        if how != 'ret' or bytes(m.peek(0x8000 + a) for a in range(0x80)) != data or m.peek(0xA003) != 0x66:
            probs.append(('load through the body copy (jump table)', how, m.peek(0xA003)))
    return probs


def loader_carry_check():
    """loader_carry on byte loops made here -> [problems]: the ROM's, one without the verify, one whose JR NC goes to the next
    instruction, what it must not claim to know (a verify of its own, the flag byte kept, another flag test, a jump into the
    bytes), and an engine's own JP 0562 before the copy."""
    probs = []
    loop, nc, own = LD_BYTE.replace(' ', ''), LD_BYTE_NC.replace(' ', ''), b'\xC3\x62\x05'
    for what, text, extra, want, jp in (
            ('the ROM\'s', loop, None, 'caller', own), ('no verify', nc, None, 'load', JP_LOAD),
            ('JR NC,+0', '06b0181a0820073000dd7500180acb11adc0791f4f131802dd231b', None, 'load', JP_LOAD),
            ('a verify of its own', loop.replace('dd7e00ad', 'dd7e00ae'), None, 'unknown', own),
            ('the flag byte kept', '06b01810083e003e00dd75001800dd231b', None, 'unknown', own),
            ('another flag test', nc.replace('cb11ad', 'cb11ae'), None, 'unknown', own),
            ('a jump into the bytes', nc, (0x9000, b'\xC3\x04\x80'), 'unknown', own),
            ('an engine\'s own entry', nc, (0x7FFD, own), 'caller', own)):
        ram = bytearray(0x10000)
        ram[0x7FE8:0x7FEB] = b'\x14\x08\x15'
        b = bytes.fromhex('dbfe1fe620f6024fbfc0cd0094' + text)
        ram[0x8000:0x8000 + len(b)] = b
        if extra:
            ram[extra[0]:extra[0] + len(extra[1])] = extra[1]
        ram = bytes(ram)
        got = loader_carry(ram, 0x8000)[0], copy_patches(ram).get(0x8000), [a for a, _ in copies_unsure(ram)]
        if got != (want, ('LD', jp), [0x8000] if want == 'unknown' else []):
            probs.append(('carry of a loader copy', what, got))
    return probs


def space_check(neg=True):
    """SPACE still down when the card has answered -> [problems]: a save and a load through the ROM's own entries (SA/LD-RET stacked, as
    the ROM does it), SPACE up again after 10 frames, never down, never let go: both come back with carry, interrupts on, the game's border,
    BC, IX and DE as the ROM leaves them; the game gets the press no more once it is let go; a block the card has not got still goes to the
    tape with SA/LD-RET behind it. The stack in every slot, and its return address across 0xE000. neg: the module without the code for SPACE
    must fail each save and each load with SPACE down, and no other."""
    import tempfile
    probs, inf = [], float('inf')

    def one(nex, what, space, sp, p7ffd, bad):
        m = Machine(nex, p7ffd=p7ffd)
        m.space = space
        m.poke(0x5C48, 0x28)                                            # BORDCR: border 5
        data = bytes(m.peek(0x8100 + a) for a in range(0x40))
        for entry, regs, ends in ((0x04C2, dict(A=0xFF), (0x8140, 0xFFFF, 0x000E)), (0x0556, dict(A=0xFF, F=1), (0x8140, 0, 0xB001))):
            if entry == 0x0556:
                for a in range(0x40):
                    m.poke(0x8100 + a, 0)
            m.border, f = None, m.frame
            how, R, b = m.call(entry, dict(regs, IX=0x8100, DE=0x40), sp=sp)
            after = (R[8] << 8 | R[9], R[4] << 8 | R[5], R[2] << 8 | R[3])
            ok = how == 'ret' and not b and R[1] & 1 and R[26] and m.border == 5 and after == ends and \
                bytes(m.peek(0x8100 + a) for a in range(0x40)) == data
            if ok and space is not None and space != inf and R[25] < m.up_at:
                ok, b = False, ['the game gets the same press']
            if ok and space is None and m.frame != f:
                ok, b = False, ['waited for nothing']
            if not ok:
                bad.append((what, 'save' if entry == 0x04C2 else 'load', how, b[:2], [hex(x) for x in after], m.border))
        if m.files.get('SP.TAP') != tap_block(0xFF, data):
            bad.append((what, 'the block on the card'))
        how, R, b = m.call(0x0556, dict(A=0xFF, F=1, IX=0x8100, DE=0x41), sp=sp)
        back = m.peek(R[12]) | m.peek((R[12] + 1) & 0xFFFF) << 8
        if how != 'tape' or b or back != 0x053F:
            bad.append((what, 'a block that is not on the card', how, b[:2], hex(back)))
    with tempfile.TemporaryDirectory() as tmp:
        for p7ffd in (None, 0x13):
            z80, nex = os.path.join(tmp, 's%s.z80' % p7ffd), os.path.join(tmp, 's%s.nex' % p7ffd)
            _test_snapshot(z80) if p7ffd is None else _test_snapshot128(z80, p7ffd)
            build(z80, nex, 'SP.TAP')
            for space in (10, None, inf):
                for sp in (SP0, 0xE003, 0xE002, 0xD000, 0xBE00, 0x5FF0):
                    one(nex, 'SPACE %s, SP %04X, 7FFD %s' % (space, sp, p7ffd), space, sp, p7ffd, probs)
        if neg:
            old = bytearray(open(nex, 'rb').read())
            y = {k: int(v, 16) for k, v in profile()['syms'].items()}
            for op, now, was in ((0xCA, 'sp_sa', 'sa_back'), (0xC3, 'sp_ld', 'ld_back')):
                at = old.index(bytes((op,)) + zt.w16(y[now]))
                old[at:at + 3] = bytes((op,)) + zt.w16(y[was])
            open(nex, 'wb').write(bytes(old))
            for space in (10, None, inf):
                bad = []
                one(nex, 'old', space, 0xBE00, 0x13, bad)
                back = sorted(b[1] for b in bad if b[1] in ('save', 'load') and b[2] != 'ret')
                if back != ([] if space is None else ['load', 'save']):
                    probs.append(('the module without the code for SPACE, SPACE %s' % space, bad))
    return probs


def _asm(org, items):
    """A few bytes of Z80 with labels: items are bytes, 'name:' (a label) or ('jr', op, 'name') -> bytes."""
    lab, at, fix, out = {}, org, [], bytearray()
    for it in items:
        if isinstance(it, str):
            lab[it[:-1]] = org + len(out)
        elif isinstance(it, tuple):
            out += bytes([it[1], 0])
            fix.append((len(out) - 1, it[2]))
        else:
            out += it
    for k, name in fix:
        out[k] = (lab[name] - (org + k + 1)) & 255
    return bytes(out)


GD_UFIA, GD_HEAD, GD_SAVE, GD_LOAD, GD_MISC = 0xA000, 0xA100, 0x9000, 0x9040, 0x9200
GD_DATA, GD_LEN = 0xDF80, 0x0200            # the block crosses into slot 7


def _gdos_snapshot(path, name=b'SAVEGAME1 '):
    """A 48K .z80 made here (no game data) with a G+DOS file routine in PAW's call order (IX = the UFIA; HOFLE /
    HSVBK / CFSM after HERAZ, as Cyrus II; HGFLE, 9 x LBYT, HLDBK) and a UFIA: CODE, GD_LEN bytes at GD_DATA."""
    _test_snapshot(path)
    raw = bytearray(open(path, 'rb').read())
    ram = memoryview(raw)[30:]

    def put(a, b):
        ram[a - 0x4000:a - 0x4000 + len(b)] = b
    put(GD_SAVE, _asm(GD_SAVE, [b'\xDD\x21' + GD_UFIA.to_bytes(2, 'little'), b'\xCF\x41', b'\xCF\x35',
                                ('jr', 0x38, 'f'), b'\xED\x5B' + (GD_UFIA + 18).to_bytes(2, 'little'),
                                b'\xED\x4B' + (GD_UFIA + 16).to_bytes(2, 'little'), b'\xCF\x37', ('jr', 0x38, 'f'),
                                b'\xCF\x38', ('jr', 0x38, 'f'), b'\xB7\xC9', 'f:', b'\x37\xC9']))
    put(GD_LOAD, _asm(GD_LOAD, [b'\xDD\x21' + GD_UFIA.to_bytes(2, 'little'), b'\xCF\x3B', ('jr', 0x38, 'f'),
                                b'\x11' + GD_HEAD.to_bytes(2, 'little'), b'\x06\x09', 'l:', b'\xC5\xD5\xCF\x3C\xD1\xC1\x12\x13',
                                ('jr', 0x10, 'l'), b'\xED\x5B' + (GD_HEAD + 3).to_bytes(2, 'little'),
                                b'\xED\x4B' + (GD_HEAD + 1).to_bytes(2, 'little'), b'\xCF\x3D', ('jr', 0x38, 'f'),
                                b'\xB7\xC9', 'f:', b'\x37\xC9']))
    put(GD_MISC, bytes.fromhex('210000cf47c9' 'cf36c9' '3e01cf21c9' 'cf05'))    # PATCH; SBYT; select drive; error 6
    put(GD_UFIA, bytes([1, 0, 0, ord('d'), 4]) + name + bytes([3]) + GD_LEN.to_bytes(2, 'little') +
        GD_DATA.to_bytes(2, 'little') + b'\xFF\xFF\x00\x00')
    open(path, 'wb').write(bytes(raw))


def gdos_check(neg=True):
    """The +D / DISCiPLE (G+DOS) hooks on the model -> [problems]: a synthetic program saves through HOFLE / HSVBK /
    CFSM (after HERAZ) and loads back through HGFLE / LBYT / HLDBK; <program>.TAP and <NAME>.TAP hold the tape header
    and the data block as a ROM SAVE "NAME" CODE would; a second save replaces <NAME>.TAP; a missing name, SBYT
    (not taken) fail with carry; PATCH gives HL = 1; any other RST 8 code still reaches the ROM's error report;
    IM 2. Negative controls: a build without the RST 8 jump, and a module that saves the header from game memory."""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('G+DOS',) + what)

    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'gdtest.z80')
        _gdos_snapshot(z80)
        nex = os.path.join(tmp, 'gdtest.nex')
        build(z80, nex, 'GDTEST.TAP', printer_cfg=False)
        sure = [(f['kind'], f['handled']) for f in scan(z80)[1] if f['sure']]
        ck(sure.count(('+d disk', True)) == 2, 'scan', sure)
        plain = os.path.join(tmp, 'sdtest.z80')
        _test_snapshot(plain)
        ck(not gdos_sites(_ram(zt.Z80Snapshot(plain))), 'a program without G+DOS calls found to have them')
        from . import nextboot as nb
        _, t0, tn = nb.tail_of(nex)
        for p in nb.check(nex, z80, patch=SdPatch('GDTEST.TAP'), nexload=True, tail=(t0, t0 + tn)):
            probs.append(('G+DOS boot',) + (tuple(p) if isinstance(p, tuple) else (p,)))
        for im in (1, 2):
            m = Machine(nex, im=im)
            data = bytes((k * 11 + 5) & 255 for k in range(GD_LEN))
            for k, v in enumerate(data):
                m.poke(GD_DATA + k, v)
            how, R, bad = m.call(GD_SAVE, {})
            ck(how == 'ret' and not bad and not R[1] & 1 and R[26] == 1, 'save', im, how, bad[:2], R[1] & 1)
            hd = bytes([3]) + b'SAVEGAME1 ' + GD_LEN.to_bytes(2, 'little') + GD_DATA.to_bytes(2, 'little') + b'\xFF\xFF'
            pair = tap_block(0, hd) + tap_block(0xFF, data)
            ck(m.files.get('GDTEST.TAP') == pair, 'the program\'s file', len(m.files.get('GDTEST.TAP', b'')))
            ck(m.files.get('SAVEGAME.TAP') == pair, 'SAVEGAME.TAP', len(m.files.get('SAVEGAME.TAP', b'')))
            for k in range(GD_LEN):
                m.poke(GD_DATA + k, 0)
            for k in range(9):
                m.poke(GD_HEAD + k, 0)
            how, R, bad = m.call(GD_LOAD, {})
            ck(how == 'ret' and not bad and not R[1] & 1 and R[26] == 1, 'load', im, how, bad[:2], R[1] & 1)
            ck(bytes(m.peek(GD_DATA + k) for k in range(GD_LEN)) == data, 'the data loaded back')
            ck(bytes(m.peek(GD_HEAD + k) for k in range(9)) == bytes([3]) + GD_LEN.to_bytes(2, 'little') +
               GD_DATA.to_bytes(2, 'little') + b'\xFF\xFF\x00\x00', 'the 9-byte header from LBYT',
               bytes(m.peek(GD_HEAD + k) for k in range(9)).hex())
        data2 = bytes(range(256)) * 2
        for k, v in enumerate(data2):
            m.poke(GD_DATA + k, v)
        how, R, bad = m.call(GD_SAVE, {})
        ck(m.files.get('SAVEGAME.TAP') == tap_block(0, hd) + tap_block(0xFF, data2), 'a second save does not replace')
        ck(('unlink', 'SAVEGAME.TAP') in m.calls, 'HERAZ did not delete the file')
        ck(len(m.files.get('GDTEST.TAP', b'')) == 2 * len(pair), 'the program\'s file has not both saves')
        for k, v in enumerate(b'NOFILE    '):
            m.poke(GD_UFIA + 5 + k, v)
        how, R, bad = m.call(GD_LOAD, {})
        ck(how == 'ret' and not bad and R[1] & 1, 'a missing file loads', how, bad[:2])
        how, R, bad = m.call(GD_SAVE, {})                           # HERAZ of a missing file: no error
        ck(how == 'ret' and not bad and not R[1] & 1 and 'NOFILE.TAP' in m.files, 'save after HERAZ of nothing')
        how, R, bad = m.call(GD_MISC, {})
        ck(how == 'ret' and not bad and (R[6] << 8 | R[7]) == 1, 'PATCH', how, R[6] << 8 | R[7])
        how, R, bad = m.call(GD_MISC + 6, {})
        ck(how == 'ret' and not bad and R[1] & 1 and R[0] == 6, 'SBYT not taken: carry, A = 6', how, R[1] & 1, R[0])
        how, R, bad = m.call(GD_MISC + 9, {})
        ck(how == 'ret' and not bad and not R[1] & 1, 'select drive', how, bad[:2])
        sim = m._sim(dict(PC=GD_MISC + 14, SP=0xFF00, IY=0x5C3A))     # RST 8 / 05: the ROM's error report as before
        m.poke(0x5C5D, 0x34)
        m.poke(0x5C5E, 0x12)
        n = 0
        while sim.registers[24] != 0x000B and n < 200:
            sim.opcodes[sim.memory[sim.registers[24]]]()
            n += 1
        R = sim.registers
        ck(R[24] == 0x000B and (R[6] << 8 | R[7]) == 0x1234 and R[12] == 0xFEFE and
           (m.peek(0xFEFE) | m.peek(0xFEFF) << 8) == GD_MISC + 15, 'another RST 8 code does not reach the ROM',
           hex(R[24]), hex(R[12]))
        if neg:
            g = globals()
            real = g['gdos_sites']
            try:
                g['gdos_sites'] = lambda ram: []
                nex2 = os.path.join(tmp, 'gdneg.nex')
                build(z80, nex2, 'GDTEST.TAP', printer_cfg=False)
            finally:
                g['gdos_sites'] = real
            m = Machine(nex2)
            how, R, bad = m.call(GD_SAVE, {})
            if how == 'ret' and not bad and 'SAVEGAME.TAP' in m.files:
                probs.append(('negative control passed', 'G+DOS without the RST 8 jump'))
            src = bytes.fromhex('3aebf2b7c0')                     # mem_at: V_SRC, the header in the module's page
            if module_bytes().count(src) != 1:
                probs.append(('negative control site', 'G+DOS header from game memory'))
            else:
                m = Machine(nex)
                patch_module(m, src, bytes.fromhex('3aebf2b700'))
                m.call(GD_SAVE, {})
                if m.files.get('SAVEGAME.TAP', b'')[:21] == tap_block(0, hd):
                    probs.append(('negative control passed', 'G+DOS header from game memory'))
    return probs



P3_AT, P3_NAMER, P3_DOS, P3_HEAD = 0x9400, 0x9480, 0x9500, 0xA200


def _p3paw_snapshot(path):
    """A 48K .z80 made here (no game data) with the PAW +3 runtime's entry shape at P3_AT (CALL its name builder,
    the four header loads, CALL its +3DOS routine, then DI / page ROM 1 / EI, here RET) and PAW's header at P3_HEAD:
    'P3SAVE    ', CODE, GD_LEN bytes at GD_DATA."""
    _test_snapshot(path)
    raw = bytearray(open(path, 'rb').read())
    ram = memoryview(raw)[30:]

    def put(a, b):
        ram[a - 0x4000:a - 0x4000 + len(b)] = b
    put(P3_AT, b'\xDD\x21' + P3_HEAD.to_bytes(2, 'little') + b'\xCD' + P3_NAMER.to_bytes(2, 'little') +
        bytes.fromhex('dd6e0bdd660cdd4e0ddd460e') + b'\xCD' + P3_DOS.to_bytes(2, 'little') +
        bytes.fromhex('f301fd7f3a5c5bf610325c5bed79fbc9'))
    put(P3_NAMER, b'\xC9')
    put(P3_DOS, bytes.fromhex('110101010f02cd0601' 'cd1501' 'cd1201' 'c9'))     # +3DOS OPEN, WRITE, READ
    put(P3_HEAD, bytes([3]) + b'P3SAVE    ' + GD_LEN.to_bytes(2, 'little') + GD_DATA.to_bytes(2, 'little') +
        b'\x00\x80' + bytes(17))
    open(path, 'wb').write(bytes(raw))


def p3paw_check(neg=True):
    """The PAW +3 runtime on the model -> [problems]: a synthetic program with its entry shape saves (T_ADDR 0) to
    <program>.TAP and P3SAVE.TAP as a ROM SAVE "P3SAVE" CODE (no "Start tape" wait), then loads back (T_ADDR 1);
    a program without it gets no patch. Negative control: a build without the patch must not save."""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('PAW +3',) + what)

    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'p3test.z80')
        _p3paw_snapshot(z80)
        nex = os.path.join(tmp, 'p3test.nex')
        build(z80, nex, 'P3TEST.TAP', printer_cfg=False)
        sure = [(f['kind'], f['at'], f['handled']) for f in scan(z80)[1] if f['sure']]
        ck(('+3 disk', P3_AT + 4, True) in sure, 'scan', sure)
        plain = os.path.join(tmp, 'sdtest.z80')
        _test_snapshot(plain)
        ck(not p3paw_sites(_ram(zt.Z80Snapshot(plain))), 'a program without the PAW +3 runtime found to have it')
        hd = bytes([3]) + b'P3SAVE    ' + GD_LEN.to_bytes(2, 'little') + GD_DATA.to_bytes(2, 'little') + b'\x00\x80'
        data = bytes((k * 7 + 3) & 255 for k in range(GD_LEN))
        for im in (1, 2):
            m = Machine(nex, im=im)
            for k, v in enumerate(data):
                m.poke(GD_DATA + k, v)
            m.poke(0x5C74, 0)
            how, R, bad = m.call(P3_AT, {})
            pair = tap_block(0, hd) + tap_block(0xFF, data)
            ck(how == 'ret' and not bad, 'save', im, how, bad[:2])
            ck(m.files.get('P3TEST.TAP') == pair, 'the program\'s file', im, len(m.files.get('P3TEST.TAP', b'')))
            ck(m.files.get('P3SAVE.TAP') == pair, 'P3SAVE.TAP', im, len(m.files.get('P3SAVE.TAP', b'')))
            ck((R[8] << 8 | R[9]) == P3_HEAD, 'IX not kept', hex(R[8] << 8 | R[9]))
            for k in range(GD_LEN):
                m.poke(GD_DATA + k, 0)
            m.poke(0x5C74, 1)
            how, R, bad = m.call(P3_AT, {})          # the ROM prints 'Bytes: P3SAVE' (RST 16 uses the alternate set)
            bad = [b for b in bad if b != ('IY / I / alternate set not kept',)]
            ck(how == 'ret' and not bad, 'load', im, how, bad[:2])
            ck(bytes(m.peek(GD_DATA + k) for k in range(GD_LEN)) == data, 'the data loaded back', im)
        if neg:
            g = globals()
            real = g['patch_p3paw']
            try:
                g['patch_p3paw'] = lambda snap: []
                nex2 = os.path.join(tmp, 'p3neg.nex')
                build(z80, nex2, 'P3TEST.TAP', printer_cfg=False)
            finally:
                g['patch_p3paw'] = real
            m = Machine(nex2)
            m.poke(0x5C74, 0)
            how, R, bad = m.call(P3_AT, {})
            if 'P3SAVE.TAP' in m.files:
                probs.append(('negative control passed', 'PAW +3 without the patch'))
    return probs


TR_NAME, TR_SAVE, TR_LOAD, TR_WR, TR_DEL, TR_DST = 0x9600, 0x9620, 0x9640, 0x9680, 0x96C0, 0xA400


def _trdos_snapshot(path):
    """A 48K .z80 made here (no game data) calling TR-DOS as Sex Tetris does: 13 (name), 0B (save GD_LEN - 0x80
    bytes at GD_DATA, so not whole sectors); 13, 0A, 08, then 05 with D / E from 0x5CEB and B from 0x5CEA (to TR_DST);
    13, 0A, 08, 06 (one write over the file); 13, 12."""
    _test_snapshot(path)
    raw = bytearray(open(path, 'rb').read())
    ram = memoryview(raw)[30:]

    def put(a, b):
        ram[a - 0x4000:a - 0x4000 + len(b)] = b

    def w(v):
        return v.to_bytes(2, 'little')
    nm = b'\x0e\x13\x21' + w(TR_NAME) + b'\xcd\x13\x3d'
    find = nm + b'\x0e\x0a\xcd\x13\x3d\x79\x0e\x08\xcd\x13\x3d'
    put(TR_NAME, b'TRSAVE  C' + bytes(7))
    put(TR_SAVE, nm + b'\x0e\x0b\x21' + w(GD_DATA) + b'\x11' + w(GD_LEN - 0x80) + b'\xcd\x13\x3d\xc9')
    put(TR_LOAD, find + b'\xed\x5b\xeb\x5c\x3a\xea\x5c\x47\x21' + w(TR_DST) + b'\x0e\x05\xcd\x13\x3d\xc9')
    put(TR_WR, find + b'\xed\x5b\xeb\x5c\x06\x02\x21' + w(GD_DATA) + b'\x0e\x06\xcd\x13\x3d\xc9')
    put(TR_DEL, nm + b'\x0e\x12\xc3\x13\x3d')
    open(path, 'wb').write(bytes(raw))


def trdos_check(neg=True):
    """TR-DOS on the model -> [problems]: the synthetic program saves TRSAVE.TAP in whole sectors (a CODE header of
    GD_LEN and the data), finds it (C = 0), reads its descriptor and its sectors back, rewrites it with a sector write,
    deletes it; a missing name gives C = 0xFF; a program that only loads gets no patch. Negative control: a build
    without the patch must not save."""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('TR-DOS',) + what)

    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'trtest.z80')
        _trdos_snapshot(z80)
        nex = os.path.join(tmp, 'trtest.nex')
        build(z80, nex, 'TRTEST.TAP', printer_cfg=False)
        ram = _ram(zt.Z80Snapshot(z80))
        ck(len(trdos_sites(ram)) == 12, 'sites', len(trdos_sites(ram)))
        ck(not trdos_sites(ram[:TR_SAVE] + bytes(0x20) + ram[TR_SAVE + 0x20:TR_WR] + bytes(0x20) +
                           ram[TR_WR + 0x20:]), 'a program that only loads is patched')
        for im in (1, 2):
            m = Machine(nex, im=im)
            data = bytes((k * 13 + 1) & 255 for k in range(GD_LEN))
            for k, v in enumerate(data):
                m.poke(GD_DATA + k, v)
            how, R, bad = m.call(TR_SAVE, {})
            hd = bytes([3]) + b'TRSAVE    ' + GD_LEN.to_bytes(2, 'little') + GD_DATA.to_bytes(2, 'little') + b'\x00\x80'
            pair = tap_block(0, hd) + tap_block(0xFF, data)
            ck(how == 'ret' and not bad, 'save', im, how, bad[:2])
            ck(m.files.get('TRSAVE.TAP') == pair, 'TRSAVE.TAP', im, len(m.files.get('TRSAVE.TAP', b'')))
            how, R, bad = m.call(TR_LOAD, {})
            ck(how == 'ret' and not bad, 'load', im, how, bad[:2])
            ck(bytes(m.peek(0x5CE5 + k) for k in range(8)) == b'C' + GD_DATA.to_bytes(2, 'little') +
               GD_LEN.to_bytes(2, 'little') + bytes([GD_LEN >> 8, 0, 1]), 'descriptor',
               bytes(m.peek(0x5CE5 + k) for k in range(8)).hex())
            ck(bytes(m.peek(TR_DST + k) for k in range(GD_LEN)) == data, 'the sectors read back', im)
            data2 = bytes(255 - c for c in data)
            for k, v in enumerate(data2):
                m.poke(GD_DATA + k, v)
            how, R, bad = m.call(TR_WR, {})
            ck(m.files.get('TRSAVE.TAP') == tap_block(0, hd) + tap_block(0xFF, data2), 'sector write', im)
            how, R, bad = m.call(TR_DEL, {})
            ck(('unlink', 'TRSAVE.TAP') in m.calls, 'delete', im)
            m.files.pop('TRSAVE.TAP', None)
        if neg:
            g = globals()
            real = g['patch_trdos']
            try:
                g['patch_trdos'] = lambda snap: []
                nex2 = os.path.join(tmp, 'trneg.nex')
                build(z80, nex2, 'TRTEST.TAP', printer_cfg=False)
            finally:
                g['patch_trdos'] = real
            m = Machine(nex2)
            how, R, bad = m.call(TR_SAVE, {})
            if 'TRSAVE.TAP' in m.files:
                probs.append(('negative control passed', 'TR-DOS without the patch'))
    return probs


OWN_SV, OWN_LD, OWN_F = 0x9700, 0x9740, 0x9780


def ownp3_check(neg=True):
    """Own +3DOS code (OWN_P3) on the model -> [problems]: a 48K .z80 made here with Echelon's routine bytes (code only)
    at OWN_SV / OWN_LD and its tape-or-disk tests at OWN_F: the save writes ECHELDAT.TAP (CODE header, 0x5B00, 0x260
    bytes), the load puts it back, the tests become JP. Negative control: without the patch nothing is saved."""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('own +3DOS',) + what)

    g = OWN_P3[0]
    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'own.z80')
        _test_snapshot(z80)
        raw = bytearray(open(z80, 'rb').read())
        for at, b in ((OWN_SV, g['save']), (OWN_LD, g['load']), (OWN_F, g['force'][0][0]), (OWN_F + 0x10, g['force'][1][0])):
            raw[30 + at - 0x4000:30 + at - 0x4000 + len(b)] = b
        open(z80, 'wb').write(bytes(raw))
        snap = zt.Z80Snapshot(z80)
        ck(len(ownp3_sites(snap)) == 1, 'sites')
        nex = os.path.join(tmp, 'own.nex')
        build(z80, nex, 'OWN.TAP', printer_cfg=False)
        ck(patch_ownp3(snap) == ['Echelon'] and _ram(snap)[OWN_F + 4] == 0xC3 and _ram(snap)[OWN_F + 0x14] == 0xC3, 'tests to JP')
        for im in (1, 2):
            m = Machine(nex, im=im)
            data = bytes((k * 7 + 3) & 255 for k in range(0x260))
            for k, v in enumerate(data):
                m.poke(0x5B00 + k, v)
            how, R, bad = m.call(OWN_SV, {})
            hd = bytes([3]) + b'ECHELDAT  ' + (0x260).to_bytes(2, 'little') + (0x5B00).to_bytes(2, 'little') + b'\x00\x80'
            ck(how == 'ret' and not bad, 'save', im, how, bad[:2])
            ck(m.files.get('ECHELDAT.TAP') == tap_block(0, hd) + tap_block(0xFF, data), 'ECHELDAT.TAP', im)
            for k in range(0x260):
                m.poke(0x5B00 + k, 0)
            how, R, bad = m.call(OWN_LD, {})
            ck(how == 'ret' and not bad, 'load', im, how, bad[:2])
            ck(bytes(m.peek(0x5B00 + k) for k in range(0x260)) == data, 'loaded back', im)
            m.files.pop('ECHELDAT.TAP')
            m.poke(0x5B00, 0x55)
            m.call(OWN_LD, {})
            ck(m.peek(0x5B00) == 0x55, 'a load with no file changes nothing', im)
        if neg:
            gl = globals()
            real = gl['patch_ownp3']
            try:
                gl['patch_ownp3'] = lambda snap: []
                nex2 = os.path.join(tmp, 'ownneg.nex')
                build(z80, nex2, 'OWN.TAP', printer_cfg=False)
            finally:
                gl['patch_ownp3'] = real
            m = Machine(nex2)
            m.call(OWN_SV, {})
            if 'ECHELDAT.TAP' in m.files:
                probs.append(('negative control passed', 'own +3DOS without the patch'))
    return probs


D2T_SV, D2T_LD, D2T_STUB = 0x9800, 0x9840, 0x9A00


def disk2tape_check(neg=True):
    """DISK_TO_TAPE on the model -> [problems]: a 48K .z80 made here with the TAPE / DISK menu routines' shapes (code
    only, 3D Construction Kit's layout) at D2T_SV / D2T_LD, their calls pointed at stubs: the file number (A = '3'),
    a save of 0x5E00-0x5E3F through SA-BYTES, a load of it through LD-BYTES, a DISK routine that fails (A = 1). The
    DISK save writes the block to the card and the DISK load puts it back; a TAPE routine is not touched. Negative
    control: without the patch the DISK save writes nothing."""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('disk to tape',) + what)

    def w(a):
        return bytes([a & 255, a >> 8])
    name, sv, ld, ret, disk = D2T_STUB, D2T_STUB + 0x10, D2T_STUB + 0x20, D2T_STUB + 0x30, D2T_STUB + 0x40
    tsave = (b'\xCD' + w(name) + b'\x3C\x28\x0F\x3D\xFE\x3F\x28\xF5\x21\x00\x5E\xED\x4B\x04\x5E\xCD' + w(sv) + b'\xCD' +
             w(ret) + b'\xC3' + w(ret))
    dsave = (b'\xCD' + w(name) + b'\x3C\x28\x15\x3D\xFE\x3F\x28\xF5\x21\x00\x5E\xED\x4B\x04\x5E\xCD' + w(disk) +
             b'\xB7\x3E\x53\xC2' + w(ret))
    tload = (b'\xCD' + w(name) + b'\x3C\x28\x0F\x3D\x21\x00\x5E\x01\x00\x36\xCD' + w(ld) + b'\xB7\x3E\x4C\x20\x25\xCD' +
             w(ret) + b'\xC3' + w(ret))
    dload = (b'\xCD' + w(name) + b'\x3C\x28\x13\x3D\xFE\x3F\x28\xF5\x21\x00\x5E\x01\x00\x36\xCD' + w(disk) +
             b'\xB7\x3E\x4C\x20\x06')
    code = {D2T_SV: tsave + dsave, D2T_LD: tload + dload, name: b'\x3E\x33\xC9',
            sv: b'\xDD\x21\x00\x5E\x11\x40\x00\x3E\xFF\xCD\xC2\x04\xC9',
            ld: b'\xDD\x21\x00\x5E\x11\x40\x00\x3E\xFF\x37\xCD\x56\x05\x3E\x00\xC9', ret: b'\xC9', disk: b'\x3E\x01\xC9'}
    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'd2t.z80')
        _test_snapshot(z80)
        raw = bytearray(open(z80, 'rb').read())
        for at, b in code.items():
            raw[30 + at - 0x4000:30 + at - 0x4000 + len(b)] = b
        open(z80, 'wb').write(bytes(raw))
        snap = zt.Z80Snapshot(z80)
        ds, dl = D2T_SV + len(tsave), D2T_LD + len(tload)
        ck(sorted((x[1], x[4]) for x in disk2tape_sites(snap)) == [('load', D2T_LD), ('save', D2T_SV)], 'sites')
        ck(sorted(a for _, _, a in patch_disk2tape(snap)) == [ds, dl], 'patched')
        ck(_ram(snap)[ds:ds + 3] == b'\xC3' + w(D2T_SV) and _ram(snap)[dl:dl + 3] == b'\xC3' + w(D2T_LD), 'JP bytes')
        ck(_ram(snap)[D2T_SV:D2T_SV + len(tsave)] == tsave, 'TAPE routine untouched')
        nex = os.path.join(tmp, 'd2t.nex')
        build(z80, nex, 'KIT.TAP', printer_cfg=False)
        data = bytes((k * 5 + 1) & 255 for k in range(0x40))
        for im in (1, 2):
            m = Machine(nex, im=im)
            for k, v in enumerate(data):
                m.poke(0x5E00 + k, v)
            how, R, bad = m.call(ds, {})
            ck(how == 'ret' and not bad, 'DISK save', im, how, bad[:2])
            ck(m.files.get('KIT.TAP') == tap_block(0xFF, data), 'KIT.TAP', im)
            for k in range(0x40):
                m.poke(0x5E00 + k, 0)
            how, R, bad = m.call(dl, {})
            ck(how == 'ret' and not bad, 'DISK load', im, how, bad[:2])
            ck(bytes(m.peek(0x5E00 + k) for k in range(0x40)) == data, 'loaded back', im)
        if neg:
            gl = globals()
            real = gl['patch_disk2tape']
            try:
                gl['patch_disk2tape'] = lambda snap: []
                nex2 = os.path.join(tmp, 'd2tneg.nex')
                build(z80, nex2, 'KIT.TAP', printer_cfg=False)
            finally:
                gl['patch_disk2tape'] = real
            m = Machine(nex2)
            m.call(ds, {})
            if 'KIT.TAP' in m.files:
                probs.append(('negative control passed', 'DISK menu without the patch'))
    return probs


ENG_SV, ENG_LD, ENG_BLK, ENG_LEN = 0x9000, 0x9040, 0xA000, 0x100
ENG_NSV, ENG_NLD = 0x9100, 0x9180                # the named pair's sites: 64 bytes of the game's each
# the test game's own tape code (made here): DI / LD A,8 / OUT (FE),A / AND A / EI / RET and NOPs: it saves nothing
ENG_OWN = bytes.fromhex('f33e08d3fea7fbc9') + bytes(12)


class _TestEngine:
    """A dedicated engine made here (no game data), shaped as one with an alt ROM image: its page (the image of
    0x2000-0x3FFF) with a byte of its own and the register block at 0x3C00-0x3CFF, its own setup (a mark in the stub
    bank), one site of its own at 0x8010."""
    name = 'SD test engine'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    MARK = 0xD800

    def __init__(self):
        rom = zt.rom48()
        self.page = bytearray(rom[0x2000:0x4000])
        self.page[0x3C00 - 0x2000] = 0xC9
        self.altrom = (0x3C00, 0x3D00)
        self.slot1 = (25, REGBLOCK)
        self.extra_banks = {12: bytes(8192) + bytes(self.page)}
        self.stub_extra = b'\x3E\x5A\x32' + zt.w16(self.MARK) + b'\xC9'       # LD A,5A / LD (MARK),A / RET
        self.setup_call = SETUP_ORG
        self.sites = [(0x8010, b'\x00\x00\x00', b'\xCD\x00\x3C')]

    def apply(self, snap):
        b = bytearray(snap.banks[2])
        b[0x10:0x13] = b'\xCD\x00\x3C'
        snap.banks[2] = bytes(b)


def _engine_entries(length=ENG_LEN, start=ENG_BLK):
    return [EngineTape('save', ENG_SV, start, ENG_LEN, ENG_OWN, ei=True),
            EngineTape('load', ENG_LD, start, length, ENG_OWN, ei=True)]


def engine_check(neg=True):
    """A dedicated engine's own tape code to the card (add_to_engine, A227) on the model -> [problems]: a 48K .z80
    made here with a save and a load routine of its own (ENG_OWN) and _TestEngine's alt ROM image. The save writes the
    block to <name>.TAP as a tape image, carry set, interrupts on (ei); the load puts it back; IM 1 and IM 2; the
    engine's own setup still runs, its alt ROM bytes stay; a card that refuses writes gives carry clear; no file: the
    load goes on to the ROM tape loader and changes nothing; the build boots. Negative controls: the engine built
    without the entries saves nothing; a load of another length, a block over an entry, an entry longer than the
    game's bytes, one over the engine's own site and bytes that differ in the snapshot are refused."""
    import tempfile
    from . import nextboot as nb
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(('dedicated engine',) + what)

    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'eng.z80')
        _test_snapshot(z80)
        raw = bytearray(open(z80, 'rb').read())
        for at in (ENG_SV, ENG_LD):
            raw[30 + at - 0x4000:30 + at - 0x4000 + len(ENG_OWN)] = ENG_OWN
        raw[30 + 0x8010 - 0x4000:30 + 0x8013 - 0x4000] = bytes(3)
        for at in (ENG_NSV, ENG_NLD):
            raw[30 + at - 0x4000:30 + at - 0x4000 + 64] = bytes(64)
        open(z80, 'wb').write(bytes(raw))
        nex = os.path.join(tmp, 'eng.nex')
        def make(patch, out):                       # as every build: then automap off (z80tonex.automap_off)
            zt.convert(z80, out, patch=patch, quiet=True)
            d = open(out, 'rb').read()
            open(out, 'wb').write(zt.automap_off(d))
        p = add_to_engine(_TestEngine(), _engine_entries(), 'ENGTEST.TAP')
        make(p, nex)
        alt = nb.alt_image(p)
        ck(alt[0x3C00] == 0xC9 and alt[SA_SITE:SA_SITE + 3] != SA_ORIG and alt[LD_SITE] == 0xC3, 'alt ROM image')
        _, t0, tn = nb.tail_of(nex)
        for b in nb.check(nex, z80, patch=p, nexload=True, tail=(t0, t0 + tn)) + nb.automap_check(nex):
            probs.append(('dedicated engine', 'boot') + (tuple(b) if isinstance(b, tuple) else (b,)))
        data = bytes((k * 13 + 5) & 255 for k in range(ENG_LEN))
        for im in (1, 2):
            m = Machine(nex, im=im, alt=alt, setup=p.setup_call)
            ck(m.page(2 * zt.STUB_BANK)[p.MARK & 0x1FFF] == 0x5A, 'the engine\'s own setup ran', im)
            for k, v in enumerate(data):
                m.poke(ENG_BLK + k, v)
            how, R, bad = m.call(ENG_SV, {'A': 0, 'F': 0})
            ck(how == 'ret' and not bad and R[1] & 1 and R[26], 'save: carry, interrupts on', im, how, bad[:2])
            ck(m.files.get('ENGTEST.TAP') == tap_block(0xFF, data), 'ENGTEST.TAP', im)
            for k in range(ENG_LEN):
                m.poke(ENG_BLK + k, 0)
            how, R, bad = m.call(ENG_LD, {'A': 0, 'F': 0})
            ck(how == 'ret' and not bad and R[1] & 1, 'load: carry', im, how, bad[:2])
            ck(bytes(m.peek(ENG_BLK + k) for k in range(ENG_LEN)) == data, 'loaded back byte for byte', im)
            m.files.clear()
            m.poke(ENG_BLK, 0x55)
            how, R, bad = m.call(ENG_LD, {'A': 0, 'F': 0})
            ck(how == 'tape' and m.peek(ENG_BLK) == 0x55, 'no file: on to the tape, nothing changed', im, how)
        # a disk game: no tape behind the card; the program's own stack; the bank it leaves paged
        nt = os.path.join(tmp, 'engnotape.nex')
        q = add_to_engine(_TestEngine(), _engine_entries(), 'ENGTEST.TAP', tape=False)
        make(q, nt)
        qalt = nb.alt_image(q)
        ck(sum(x != y for x, y in zip(alt, qalt)) == 2, 'tape=False changes two bytes of the ROM image')
        for im in (1, 2):
            m = Machine(nt, im=im, alt=qalt, setup=q.setup_call)
            m.poke(ENG_BLK, 0x55)
            how, R, bad = m.call(ENG_LD, {'A': 0, 'F': 1}, sp=0xBE00)
            ck(how == 'ret' and not bad and not R[1] & 1 and m.peek(ENG_BLK) == 0x55, 'no file, no tape: back with carry clear', im, how, bad[:2])
            m.call(ENG_SV, {'A': 0, 'F': 0}, sp=0xBE00)
            m.poke(ENG_BLK, 0xAA)
            how, R, bad = m.call(ENG_LD, {'A': 0, 'F': 0}, sp=0xBE00)
            ck(how == 'ret' and not bad and R[1] & 1 and m.peek(ENG_BLK) == 0x55, 'no tape: a save still loads', im, how, bad[:2])
        m = Machine(nt, alt=qalt, setup=q.setup_call, p7ffd=0x10)
        for k, v in enumerate(b'\x01\xFD\x7F\x3E\x16\xED\x79\xC9'):          # the program pages bank 6 and returns
            m.poke(0xBD00 + k, v)
        ck(m.call(0xBD00, {}, sp=0xBE00, leaves=0x16)[0::2] == ('ret', []), 'a bank the program leaves paged')
        ck(m.p7ffd == 0x16 and m.call(0xBD00, {}, sp=0xBE00)[2], 'a bank left paged and not said is not seen')
        m = Machine(nex, alt=alt, setup=p.setup_call, fail_write=True)
        how, R, bad = m.call(ENG_SV, {'A': 0, 'F': 1})
        ck(how == 'ret' and not R[1] & 1 and not m.files, 'a card that refuses: carry clear', how, bad[:2])
        # named saves (the game's key at 0x7000): two keys, a load of the older one finds it, a missing key goes to tape
        nn = os.path.join(tmp, 'engname.nex')
        named = [EngineTape('save', ENG_NSV, ENG_BLK, ENG_LEN, bytes(64), name=(0x7000, 1), ei=True),
                 EngineTape('load', ENG_NLD, ENG_BLK, ENG_LEN, bytes(64), name=(0x7000, 1), ei=True)]
        pn = add_to_engine(_TestEngine(), named, 'ENGTEST.TAP')
        make(pn, nn)
        m = Machine(nn, alt=nb.alt_image(pn), setup=pn.setup_call)
        blocks = {}
        for key in b'AB':
            blocks[key] = bytes((k * 3 + key) & 255 for k in range(ENG_LEN))
            for k, v in enumerate(blocks[key]):
                m.poke(ENG_BLK + k, v)
            m.poke(0x7000, key)
            how, R, bad = m.call(ENG_NSV, {})
            ck(how == 'ret' and not bad and R[1] & 1, 'named save', chr(key), how, bad[:2])
        hd = lambda key: bytes([3, key]) + b' ' * 9 + zt.w16(ENG_LEN) + zt.w16(ENG_BLK) + b'\x00\x80'
        ck(m.files.get('ENGTEST.TAP') == b''.join(tap_block(0, hd(k)) + tap_block(0xFF, blocks[k]) for k in b'AB'),
           'named saves: header and block each, as a tape')
        for key in b'AB':
            for k in range(ENG_LEN):
                m.poke(ENG_BLK + k, 0)
            m.poke(0x7000, key)
            how, R, bad = m.call(ENG_NLD, {})
            ck(how == 'ret' and not bad and R[1] & 1 and bytes(m.peek(ENG_BLK + k) for k in range(ENG_LEN)) == blocks[key],
               'named load finds its own block', chr(key), how, bad[:2])
        m.poke(0x7000, ord('C'))
        how, R, bad = m.call(ENG_NLD, {})
        ck(how == 'tape', 'a key with no save: on to the tape (SPACE gives up), never the same block again', how)
        if neg:
            plain = _TestEngine()
            nex2 = os.path.join(tmp, 'engneg.nex')
            make(plain, nex2)
            m = Machine(nex2, alt=nb.alt_image(plain), setup=plain.setup_call)
            m.call(ENG_SV, {})
            if m.files:
                probs.append(('negative control passed', 'dedicated engine without the entries'))
            wrong = [('another length', _engine_entries(length=ENG_LEN - 4)),
                     ('a block over an entry', _engine_entries(start=ENG_SV - 0x10)),
                     ('an entry longer than the game\'s bytes', [EngineTape('save', ENG_SV, ENG_BLK, ENG_LEN, ENG_OWN[:8])]),
                     ('over the engine\'s own site', [EngineTape('save', 0x800C, ENG_BLK, ENG_LEN, bytes(16))])]
            for what, ents in wrong:
                try:
                    add_to_engine(_TestEngine(), ents, 'ENGTEST.TAP')
                    probs.append(('negative control passed', 'dedicated engine: %s was not refused' % what))
                except ValueError:
                    pass
            for what, ents in (('a header buffer outside the game\'s bytes', [EngineTape(
                    'save', ENG_NSV, ENG_BLK, ENG_LEN, bytes(64), name=(0x7000, 1), buf=0x7100)]),
                    ('a named load with no named save', [EngineTape('save', ENG_NSV, ENG_BLK, ENG_LEN, bytes(64)),
                                                         EngineTape('load', ENG_NLD, ENG_BLK, ENG_LEN, bytes(64),
                                                                    name=(0x7000, 1))])):
                try:
                    add_to_engine(_TestEngine(), ents, 'ENGTEST.TAP')
                    probs.append(('negative control passed', 'dedicated engine: %s was not refused' % what))
                except ValueError:
                    pass
            q = add_to_engine(_TestEngine(), [EngineTape('save', ENG_SV, ENG_BLK, ENG_LEN, ENG_OWN[:-1] + b'\x01')],
                              'ENGTEST.TAP')
            try:
                make(q, os.path.join(tmp, 'engneg2.nex'))
                probs.append(('negative control passed', 'dedicated engine: other bytes at the site were not refused'))
            except ValueError:
                pass
    return probs


def selfcheck(neg=True, quiet=False):
    """The module on the Next model: saves (header + data, across 0x5B00, 0x6000, 0xE000 and up to 0xFFFF), the file
    against a tape image made here, loads back newest first, the next older header, the data after a header, a
    headerless block, VERIFY good and bad, a load the file cannot answer (on to the tape), a card that refuses
    writes, IM 2, both entries of each routine; then broken builds that must fail. -> [problems]"""
    import tempfile
    probs = []

    def ck(cond, *what):
        if not cond:
            probs.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        z80 = os.path.join(tmp, 'sdtest.z80')
        _test_snapshot(z80)
        nex = os.path.join(tmp, 'sdtest.nex')
        build(z80, nex, 'SDTEST.TAP')
        sure = [(f['at'], f['handled']) for f in scan(z80)[1] if f['sure']]
        ck(sure == [(0x8018, True)], 'scan of the test snapshot', sure)
        probs.extend(gdos_check(neg))               # +D / DISCiPLE (G+DOS) file hooks
        probs.extend(p3paw_check(neg))              # the PAW +3 runtime (+3DOS save / load)
        probs.extend(trdos_check(neg))              # TR-DOS function calls
        probs.extend(ownp3_check(neg))              # games' own +3DOS code (OWN_P3)
        probs.extend(disk2tape_check(neg))          # a DISK menu choice made the program's TAPE one (DISK_TO_TAPE)
        probs.extend(engine_check(neg))             # a dedicated engine's own tape code (add_to_engine)
        from . import manualskip                    # --skip-manual-check: each kind on its own synthetic routine
        probs.extend(manualskip.selfcheck())
        from . import nextboot as nb                 # the build boots to the game as a plain conversion does
        _, t0, tn = nb.tail_of(nex)
        for p in nb.check(nex, z80, patch=SdPatch('SDTEST.TAP'), nexload=True, tail=(t0, t0 + tn)) + \
                nb.automap_check(nex):
            probs.append(('boot',) + (tuple(p) if isinstance(p, tuple) else (p,)))

        def run(m, entry, **regs):
            how, R, bad = m.call(entry, regs)
            for b in bad:
                probs.append((hex(entry),) + tuple(b))
            return how, R

        F_CARRY = 0x01
        m = Machine(nex)
        before = m.ram()
        blocks = [(0x5A80, 0x0700), (0xDF80, 0x0100), (0xFF00, 0x0100), (0x8000, 0x1234)]
        skip = ((0xB000, 0xB011), (SP0 - 16, SP0))
        expect = b''
        pairs = {}
        for k, (start, n) in enumerate(blocks):
            hd = header('BLOCK%d' % k, n, start)
            for a, v in enumerate(hd):
                m.poke(0xB000 + a, v)
            expect += tap_block(0, hd)
            run(m, 0x04C2, A=0x00, IX=0xB000, DE=17)
            data = bytes(m.peek(start + a) for a in range(n))
            expect += tap_block(0xFF, data)
            pairs['BLOCK%d.TAP' % k] = tap_block(0, hd) + tap_block(0xFF, data)
            run(m, 0x04C6 if k & 1 else 0x04C2, A=0xFF, IX=start, DE=n)
        ck(m.files.get('SDTEST.TAP') == expect, 'the file is not the tape image of the saves',
           len(m.files.get('SDTEST.TAP', b'')), len(expect))
        for fn, want in pairs.items():
            ck(m.files.get(fn) == want, 'named file is not its header + data', fn, len(m.files.get(fn, b'')))
        # names: made into 8.3, replaced on a second save, never the program's file, blank = none, one data block
        m5 = Machine(nex)

        def save5(name, data, at=0x8000):
            for a, v in enumerate(header(name, len(data), at)):
                m5.poke(0xB000 + a, v)
            run(m5, 0x04C2, A=0x00, IX=0xB000, DE=17)
            for a, v in enumerate(data):
                m5.poke(at + a, v)
            run(m5, 0x04C2, A=0xFF, IX=at, DE=len(data))
            return tap_block(0, header(name, len(data), at)) + tap_block(0xFF, data)

        save5('my game!', b'first')
        pair = save5('my game!', b'second')
        ck(m5.files.get('MY_GAME_.TAP') == pair, 'a second save under a name does not replace the first')
        long_ = save5('LONGNAME12', b'xy')
        ck(m5.files.get('LONGNAME.TAP') == long_, 'a 10-letter name is not cut to 8')
        save5('SDTEST', b'own')
        save5(' ' * 10, b'blank')
        run(m5, 0x04C2, A=0xFF, IX=0x8000, DE=3)            # headerless, after a whole named SAVE
        ck(m5.files.get('LONGNAME.TAP') == long_, 'a later headerless block went into a named file')
        ck(len(m5.files.get('SDTEST.TAP', b'')) == 5 * (2 + 19) + sum(n + 4 for n in (5, 6, 2, 3, 5, 3)),
           'the program\'s file lost blocks (a save named as it is?)', len(m5.files.get('SDTEST.TAP', b'')))
        # a program's own 19-byte header (Castle Master's type 30), then a flag-0 block that is not a header
        own = bytes([30]) + b'INSIDE    ' + bytes(range(1, 9))
        for a, v in enumerate(own):
            m5.poke(0xB000 + a, v)
        run(m5, 0x04C2, A=0x00, IX=0xB000, DE=19)
        run(m5, 0x04C2, A=0xFF, IX=0x8000, DE=4)
        ck(m5.files.get('INSIDE.TAP') == tap_block(0, own) + tap_block(0xFF, bytes(m5.peek(0x8000 + a)
                                                                               for a in range(4))),
           'a 19-byte header and its data', len(m5.files.get('INSIDE.TAP', b'')))
        m5.poke(0xB003, 0x01)
        run(m5, 0x04C2, A=0x00, IX=0xB000, DE=19)
        ck(sorted(m5.files) == ['INSIDE.TAP', 'LONGNAME.TAP', 'MY_GAME_.TAP', 'SDTEST.TAP'],
           'files made (a name with a control code makes none)', sorted(m5.files))
        # LOAD by name: the ROM's header search (from 0x076E) for a name with a NAME.TAP reads that file first; its
        # data block follows from it; when it has no (more) headers, the program's file from its newest
        newest_own = header(' ' * 10, 5)

        def load_by_name(wanted, rom=True, files=None, keys=None):
            m6 = Machine(nex)
            m6.files = dict(files or m5.files)
            if keys is not None:
                m6.keys = keys + ['']
            hd = header(wanted, 0) if wanted is not None else bytes([3, 0xFF]) + bytes(15)
            for a, v in enumerate(hd):
                m6.poke(0xC000 + a, v)
            how, R, bad = m6.call(0x0556, dict(A=0x00, F=F_CARRY, IX=0xC011, DE=17), caller=0x0771 if rom else None)
            for b in bad:
                probs.append(('load by name', wanted) + tuple(b))
            return m6, how, bytes(m6.peek(0xC011 + a) for a in range(17))

        m6, how, got = load_by_name('my game!')
        ck(how == 'ret' and got == header('my game!', 6), 'LOAD "name": its NAME.TAP header', how, got[:11])
        how, R, bad = m6.call(0x0556, dict(A=0xFF, F=F_CARRY, IX=0x9000, DE=6))
        ck(how == 'ret' and R[1] & 1 and not bad and bytes(m6.peek(0x9000 + a) for a in range(6)) == b'second',
           'LOAD "name": its data block from NAME.TAP', how, bad[:2])
        how, R, bad = m6.call(0x0556, dict(A=0x00, F=F_CARRY, IX=0xC011, DE=17), caller=0x0771)
        got = bytes(m6.peek(0xC011 + a) for a in range(17))
        ck(how == 'ret' and got == header('my game!', 6), 'a second LOAD "name" finds NAME.TAP again', got[:11])
        m6, how, got = load_by_name('my game!')
        how, R, bad = m6.call(0x0556, dict(A=0x00, F=F_CARRY, IX=0xC011, DE=17), caller=0x0771)
        got = bytes(m6.peek(0xC011 + a) for a in range(17))
        ck(how == 'ret' and got == newest_own, 'LOAD "name" not matched: on to the program\'s file', got[:11])
        for wanted, rom, what in (('nothere', True, 'no NOTHERE.TAP'), (None, True, 'LOAD ""'),
                                  ('SDTEST', True, 'the program\'s own name'),
                                  ('my game!', False, 'a program\'s own loader (not the ROM\'s LOAD)')):
            m6, how, got = load_by_name(wanted, rom)
            ck(how == 'ret' and got == newest_own, 'load by name: %s reads the program\'s file' % what, got[:11])
            ck(sorted(m6.files) == sorted(m5.files) and m6.files == m5.files, 'a load changed the card', what)
        # names on the card ignore case: a header whose name is the wanted one but for case takes the wanted name, so
        # the ROM's own name test passes (LOAD "MY GAME!" finds 'my game!'); only the ROM's LOAD, only letters
        hdr = header('my game!', 6)
        for wanted, rom, want, what in (
                ('MY GAME!', True, header('MY GAME!', 6), 'LOAD "MY GAME!" gets \'my game!\' named as asked'),
                ('My Game!', True, header('My Game!', 6), 'LOAD "My Game!" likewise'),
                ('my game!', True, hdr, 'the same case: unchanged'),
                ('MY GAME?', True, hdr, 'not only case: unchanged, the ROM refuses it'),
                ('MY GAME!', False, newest_own, 'a program\'s own loader: the program\'s file, unchanged')):
            how, got, bad = case_load(nex, m5.files, wanted, rom)
            probs.extend(('load ignoring case', wanted) + tuple(b) for b in bad)
            ck(how == 'ret' and got == want, 'load ignoring case: ' + what, how, got[:11])
        m6, how, got = load_by_name('nothere', files={'NOTHERE.TAP': b''})
        ck(how == 'tape', 'load by name: no file at all goes on to the tape', how)
        # LOAD "": line 23 shows the program's file, then the other .TAP files (the folder's own order: SDTEST,
        # MY_GAME_, LONGNAME, INSIDE; no folder, no text file); 6 / 7 step round, ENTER loads, SPACE: the program's
        line0 = None
        for keys, want, shows, what in (
                (['', 'ENTER'], newest_own, ['SDTEST.TAP'], 'ENTER at once'),
                (['', '6', '', 'ENTER'], header('my game!', 6), ['SDTEST.TAP', 'MY_GAME_.TAP'], '6 once'),
                (['', '7', '', '7', '', 'ENTER'], header('LONGNAME12', 2),
                 ['SDTEST.TAP', 'INSIDE.TAP', 'LONGNAME.TAP'], '7 twice (round from the first)'),
                (['', 'A', '', 'A', 'Q', '', 'ENTER'], header('my game!', 6), None, 'A, A, Q'),
                (['', '6', '', '6', '', '6', '', '6', '', 'ENTER'], newest_own, None, '6 four times (round)'),
                (['ENTER', 'ENTER', '', '6', '', 'ENTER'], header('my game!', 6), None, 'ENTER held at the start'),
                (['', '6', '', 'SPACE'], newest_own, None, 'SPACE'),
                (['', '7', '', 'ENTER'], newest_own, None, 'INSIDE.TAP (no 17-byte header): the program\'s')):
            m6 = Machine(nex)
            m6.files = dict(m5.files)
            m6.keys = keys + ['']
            for a in range(8):
                for c in range(32):
                    m6.poke(0x50E0 + 256 * a + c, (a * 37 + c * 11) & 255)
            for c in range(32):
                m6.poke(0x5AE0 + c, (c * 5 + 1) & 255)
            line_before = bytes(m6.peek(0x50E0 + 256 * a + c) for a in range(8) for c in range(32)) + \
                bytes(m6.peek(0x5AE0 + c) for c in range(32))
            hd = bytes([3, 0xFF]) + bytes(15)
            for a, v in enumerate(hd):
                m6.poke(0xC000 + a, v)
            how, R, bad = m6.call(0x0556, dict(A=0x00, F=F_CARRY, IX=0xC011, DE=17), caller=0x0771, limit=20000000)
            for b in bad:
                probs.append(('LOAD "" line', what) + tuple(b))
            got = bytes(m6.peek(0xC011 + a) for a in range(17))
            ck(how == 'ret' and got == want, 'LOAD "" line: %s' % what, how, got[:11])
            names = []
            for s in m6.shown:
                if not s.startswith(' LOAD '):             # line 23 put back, keys being let go
                    continue
                n = s[6:18].strip()
                if not names or names[-1] != n:
                    names.append(n)
            if shows is not None:
                ck(names == shows, 'LOAD "" line: %s shows' % what, names)
            if line0 is None and m6.shown:
                line0 = m6.shown[0]
            line_after = bytes(m6.peek(0x50E0 + 256 * a + c) for a in range(8) for c in range(32)) + \
                bytes(m6.peek(0x5AE0 + c) for c in range(32))
            ck(line_after == line_before, 'LOAD "" line: line 23 not put back', what)
            ck(m6.files == m5.files, 'LOAD "" line changed the card', what)
        ck(line0 == ' LOAD SDTEST.TAP'.ljust(20) + '^7 v6 ENTER ', 'LOAD "" line: its text', line0)
        m6, how, got = load_by_name('my game!', keys=['', '6', '', 'ENTER'])
        ck(m6.frame == 0, 'LOAD "name" showed the line', m6.frame)
        for files, what in (({'SDTEST.TAP': m5.files['SDTEST.TAP']}, 'only the program\'s file'),
                            ({}, 'no files')):
            m6, how, got = load_by_name(None, files=files or {'X': b''}, keys=['', 'SPACE'])
            ck(m6.frame == 0, 'LOAD "" with %s showed the line' % what, m6.frame)
        m6, how, got = load_by_name(None, files={'OTHER.TAP': tap_block(0, header('other', 3)) +
                                                 tap_block(0xFF, b'abc')}, keys=['', 'ENTER'])
        ck(how == 'ret' and got == header('other', 3) and m6.shown and 'OTHER.TAP' in m6.shown[0],
           'LOAD "": no program\'s file, the other one first', how, got[:11])
        probs.extend(('print',) + p for p in print_check(nex))
        probs.extend(net_check(nex))
        probs.extend(bmp_check(nex))
        probs.extend(copy_net_check(nex))
        probs.extend(escp_check(neg=neg))
        probs.extend(render_check(neg=neg, quiet=quiet) or [])  # None: no Ghostscript / GhostPCL here, skipped
        probs.extend(copies_check())
        probs.extend(body_rule_check())
        probs.extend(loader_carry_check())
        probs.extend(space_check(neg))
        probs.extend(tail_rom_check())
        check128(tmp, probs)
        after = m.ram()
        ck(not _same(after, before, skip), 'saving changed memory', _same(after, before, skip))
        # LOAD: the newest header first, then the next older one, then its data block into a cleared place
        how, R = run(m, 0x0556, A=0x00, F=F_CARRY, IX=0xA000, DE=17)
        got = bytes(m.peek(0xA000 + a) for a in range(17))
        ck(how == 'ret' and R[1] & 1 and got == header('BLOCK3', 0x1234, 0x8000), 'newest header', how, got[:11])
        ck((R[8] << 8 | R[9]) == 0xA011 and (R[4] << 8 | R[5]) == 0, 'IX / DE after a load')
        how, R = run(m, 0x0556, A=0x00, F=F_CARRY, IX=0xA000, DE=17)
        got = bytes(m.peek(0xA000 + a) for a in range(17))
        ck(how == 'ret' and got == header('BLOCK2', 0x100, 0xFF00), 'next older header', got[:11])
        want = bytes(before[0xFF00 - 0x4000 + a] for a in range(0x100))
        for a in range(0x100):
            m.poke(0xFF00 + a, 0)
        how, R = run(m, 0x0556, A=0xFF, F=F_CARRY, IX=0xFF00, DE=0x100)
        ck(how == 'ret' and R[1] & 1 and bytes(m.peek(0xFF00 + a) for a in range(0x100)) == want,
           'data block after its header (0xFF00, slot 7)')
        # headerless, into 0x5A80-0x617F (swapped area) through the 0x0562 entry (A' / F' set by the caller)
        want = bytes(before[0x5A80 - 0x4000 + a] for a in range(0x700))
        for a in range(0x700):
            m.poke(0x5A80 + a, 0x55)
        how, R = run(m, 0x0562, IX=0x5A80, DE=0x700, **{'^A': 0xFF, '^F': F_CARRY})
        ck(how == 'ret' and R[1] & 1 and bytes(m.peek(0x5A80 + a) for a in range(0x700)) == want,
           'headerless block into 0x5A80-0x617F')
        # VERIFY: good, then one byte changed
        how, R = run(m, 0x0556, A=0xFF, F=0, IX=0x8000, DE=0x1234)
        ck(how == 'ret' and R[1] & 1, 'VERIFY of an equal block')
        m.poke(0x8100, m.peek(0x8100) ^ 1)
        how, R = run(m, 0x0556, A=0xFF, F=0, IX=0x8000, DE=0x1234)
        ck(how == 'ret' and not R[1] & 1, 'VERIFY of a changed block passed')
        # a length nobody saved: on to the tape
        how, R = run(m, 0x0556, A=0xFF, F=F_CARRY, IX=0x8000, DE=0x777)
        ck(how == 'tape', 'an unknown block did not go on to the tape', how)
        # header search past the oldest: on to the tape
        m2 = Machine(nex, files={'SDTEST.TAP': tap_block(0, header('ONLY', 4)) + tap_block(0xFF, b'abcd')})
        run(m2, 0x0556, A=0x00, F=F_CARRY, IX=0xA000, DE=17)
        how, R = run(m2, 0x0556, A=0x00, F=F_CARRY, IX=0xA000, DE=17)
        ck(how == 'tape', 'a second header search past the oldest did not go on to the tape', how)
        # no file: load goes to the tape; a card that refuses writes: SAVE returns, memory unchanged
        m3 = Machine(nex, fail_write=True)
        how, R = run(m3, 0x0556, A=0x00, F=F_CARRY, IX=0xA000, DE=17)
        ck(how == 'tape', 'no file: not the tape', how)
        b3 = m3.ram()
        how, R = run(m3, 0x04C2, A=0xFF, IX=0x8000, DE=0x200)
        ck(how == 'ret' and not R[1] & 1 and not _same(m3.ram(), b3, skip) and not m3.files,
           'a refused write: NC (as BREAK), memory unchanged', how)
        # IM 2 (the cell's table)
        m4 = Machine(nex, im=2)
        how, R = run(m4, 0x04C2, A=0xFF, IX=0x8000, DE=0x80)
        ck(how == 'ret' and len(m4.files.get('SDTEST.TAP', b'')) == 0x84, 'IM 2 save', how)

        if neg:
            mod = bytes.fromhex(profile()['module'])
            for what, old, new in (('no relock', bytes.fromhex('01fd7f3aef5fed79'), bytes(8)),
                                   ('alt ROM left on', bytes.fromhex('ed918c00'), bytes(4)),
                                   ('system area not kept', bytes.fromhex('21005b1100f8010002edb0'),
                                    bytes.fromhex('21005b1100f8010002') + bytes(2))):
                at = mod.find(old)
                if at < 0 or mod.find(old, at + 1) >= 0:
                    probs.append(('negative control site', what))
                    continue
                mb = Machine(nex)
                mb.page(MP)[at:at + len(old)] = new
                for _ in range(2):
                    how, R, bad = mb.call(0x04C2, dict(A=0xFF, IX=0x8000, DE=0x40))
                    if bad:
                        break
                if not bad:
                    probs.append(('negative control passed', what))
            if module_bytes().count(FOLD) != 1:
                probs.append(('negative control site', 'case not ignored'))
            elif case_load(nex, {'MY_GAME_.TAP': tap_block(0, header('my game!', 6))}, 'MY GAME!',
                           patch=(FOLD, bytes.fromhex('fe7bd8fe7bd0d620c9')))[1] == header('MY GAME!', 6):
                probs.append(('negative control passed', 'case not ignored'))
            if module_bytes().count(NDEC) != 1:   # CIPSEND=007: the chip refuses, nothing printed
                probs.append(('negative control site', 'network lengths with leading zeros'))
            elif not net_check(nex, patch=(NDEC, bytes.fromhex('1e010664'))):
                probs.append(('negative control passed', 'network lengths with leading zeros'))
            pound = bytes.fromhex('fea33e9c28')                  # pc8_next: the pound as PC-8 9C, not UTF-8's A3
            if module_bytes().count(pound) != 1:
                probs.append(('negative control site', 'network text not in PC-8'))
            elif not net_check(nex, patch=(pound, bytes.fromhex('fea33ea328'))):
                probs.append(('negative control passed', 'network text not in PC-8'))
            xxx = bytes.fromhex('f620fe7820')                    # n_parse: xxx in the address, no printer
            if module_bytes().count(xxx) != 1:
                probs.append(('negative control site', 'the template\'s xxx address used'))
            elif not net_check(nex, patch=(xxx, bytes.fromhex('f620fe7920'))):
                probs.append(('negative control passed', 'the template\'s xxx address used'))
            hsh = re.search(rb'\xFE\x23\x28.\xFE\x3B\x28', module_bytes(), re.S)  # n_parse: # starts a comment
            if not hsh or len(re.findall(rb'\xFE\x23\x28.\xFE\x3B\x28', module_bytes(), re.S)) != 1:
                probs.append(('negative control site', 'comments in PRINTER.CFG read as the setting'))
            elif not net_check(nex, patch=(hsh.group(), b'\xFE\x24' + hsh.group()[2:])):
                probs.append(('negative control passed', 'comments in PRINTER.CFG read as the setting'))
            slot6 = bytes.fromhex('cd005df1ed9256')              # c_call: slot 6 put back after a card call
            if not copies_check(neg=True):
                probs.append(('negative control passed', 'own tape-routine copies not taken over'))
            if module_bytes().count(slot6) != 1:
                probs.append(('negative control site', 'slot 6 not put back after a card call'))
            elif not bmp_check(nex, patch=(slot6, bytes.fromhex('cd005df1000000'))):
                probs.append(('negative control passed', 'slot 6 not put back after a card call'))
            if module_bytes().count(BRIGHT) != 1:
                probs.append(('negative control site', 'BMP without BRIGHT'))
            elif not bmp_check(nex, patch=(BRIGHT, bytes.fromhex('e6001f1f1f'))):
                probs.append(('negative control passed', 'BMP without BRIGHT'))
            for what, kinds, old, new in (              # COPY to the network printer
                    ('COPY=OFF not honoured', 'pcl', '3ae5f2fe05d0', '3ae5f2fe0500'),   # net_copy: V_PCOPY 5, ret nc
                    ('COPY in the open text job', 'pcl', 'fe042006', 'fe041806'),       # net_copy: the text job not ended
                    ('COPY lengths with leading zeros', 'pcl', 'cb43c8', 'cb4300'),     # n_dec16: a leading 0 sent
                    ('COPY in colour without the attributes', 'pcl', 'c51a13d5', 'c53e38d5'),  # bmp_row: all 0x38
                    ('COPY=PS without the attributes', 'ps', '210058', '210050'),       # cp_ps: the pixels sent again
                    ('COPY plain white printed grey', 'pcl', '79fe072806', '79fe0f2806'),  # cp_pcl: 7 at 0xD7
                    ('COPY=PS plain white printed grey', 'ps', b'{pop 1 1 1}'.hex(), b'{pop k k k}'.hex()),  # s_ps_draw
                    ('COPY=PCLMONO in colour', 'pclmono', '70636c6d6f6e6f0002', '70636c6d6f6e6f0000'),  # t_copy
                    ('COPY rows not packed', 'pcl', '78fe033815', '78fe813815'),        # cp_pack: no runs
                    ('COPY row lengths with leading zeros', 'pcl', 'cb432805', 'cb430000'),     # cp_dec
                    ('COPY=ESCP sent as PCL', 'escp', '65736370000400', '65736370000000'),   # t_copy: escp 0
                    ('COPY=ESCP columns upside down', 'escp', 'a1c6ffcb13', 'a1c6ffcb1b'),  # cp_escp: rl e -> rr e
                    ('COPY=ESCP bands overlap', 'escp', '1b55011b3318', '1b55011b3312'),  # s_esc_head: ESC 3 18
                    ('COPY=ESCP no form feed', 'escp', '0c1b40', '001b40')):    # s_esc_end
                if module_bytes().count(bytes.fromhex(old)) != 1:
                    probs.append(('negative control site', what, module_bytes().count(bytes.fromhex(old))))
                elif not copy_net_check(nex, patch=(bytes.fromhex(old), bytes.fromhex(new)), quick=(kinds,)):
                    probs.append(('negative control passed', what))
            g = globals()                           # 128K: the bank, the screen, the lock each lost in turn
            real_profile, real_page = profile, module_page
            try:
                for what, old, new in (('128K bank lost', '3a06f21fe607', '3a06f21fe600'),
                                       ('128K screen lost', 'e6400f0f0f', 'e6000f0f0f'), ('128K lock from 48K', '', '')):
                    h = dict(real_profile())
                    h['module'] = h['module'].lower()
                    if old:
                        if h['module'].count(old) != 1:
                            probs.append(('negative control site', what))
                            continue
                        h['module'] = h['module'].replace(old, new)
                    else:
                        g['module_page'] = lambda name, p7ffd=0x30, space=False: real_page(name, 0x30, space)
                    g['profile'] = lambda h=h: h
                    p128 = []
                    check128(tmp, p128)
                    if not p128:
                        probs.append(('negative control passed', what))
            finally:
                g['profile'], g['module_page'] = real_profile, real_page
    from . import sdauto                        # the builds auto makes from it, and the NXC toggle (docs/SDSAVE_AUTO.md)
    probs.extend(sdauto.selfcheck())
    probs.extend(sdauto.any_build_selfcheck())     # the skip on a build that is not an SD build (nxcout)
    probs.extend(sdauto.tape_skip_selfcheck())     # the skip where an engine makes the .nxc itself (tape targets)
    if not quiet:
        print('sdsave check: %s' % ('PASSED' if not probs else 'FAILED'))
        for p in probs[:20]:
            print('  ', p)
    return probs


# ---------------------------------------------------------------------------------------------------- hardware test
HW_PROFILE = os.path.join(ROOT, 'docs', 'profiles', 'sdsave_hwtest.json')


def hwtest_snapshot(path):
    """The hardware test program (asm/sdsave_hwtest.asm) as a 48K v1 .z80: code at 0x8000, PC 0x8000, SP 0x7FF0,
    IM 1, interrupts off, IY = 0x5C3A, a blank screen and the system variables the ROM's interrupt and tape code read."""
    h = json.load(open(HW_PROFILE))['hooks']
    code = bytes.fromhex(h['hwtest_code'])
    ram = bytearray(49152)
    ram[0x1800:0x1B00] = bytes([0x38]) * 0x300
    sv = {0x5C00: 0xFF, 0x5C04: 0xFF, 0x5C09: 35, 0x5C0A: 5, 0x5C48: 0x38, 0x5C8D: 0x38, 0x5C8F: 0x38}
    for a, v in sv.items():
        ram[a - 0x4000] = v
    ram[0x5C4F - 0x4000:0x5C51 - 0x4000] = (0x5CB6).to_bytes(2, 'little')
    ram[0x5C10 - 0x4000:0x5C10 - 0x4000 + 14] = bytes.fromhex('0100' '0600' '0b00' '0100' '0100' '0600' '1000')  # STRMS
    ram[0x5C51 - 0x4000:0x5C53 - 0x4000] = (0x5CBB).to_bytes(2, 'little')                         # CURCHL: S
    ram[0x5CB6 - 0x4000:0x5CB6 - 0x4000 + 21] = bytes.fromhex('f409a8104b' 'f409c41553' '810fc41552' 'f409c41550' '80')
    ram[0x8000 - 0x4000:0x8000 - 0x4000 + len(code)] = code
    hd = bytearray(30)
    hd[6:8] = (0x8000).to_bytes(2, 'little')
    hd[8:10] = (0x7FF0).to_bytes(2, 'little')
    hd[10] = 0x3F
    hd[12] = 7 << 1
    hd[23:25] = (0x5C3A).to_bytes(2, 'little')
    hd[29] = 1
    open(path, 'wb').write(bytes(hd) + bytes(ram))
    return int(h['syms']['test'], 16), int(h['syms']['RES'], 16)


def hwtest_snapshot128(path, p7ffd=0x13):
    """The same test as a 128K v3 .z80: bank 5 and 2 as the 48K one, its 0xC000-0xFFFF in the bank p7ffd pages in
    (bank 3: not the 48K layout's bank 0), the other banks zero, ROM 1 paged."""
    v1 = path + '.48k'
    test, res = hwtest_snapshot(v1)
    d = open(v1, 'rb').read()
    os.remove(v1)
    hd, ram = bytearray(d[:30]), d[30:]
    banks = {b: bytes(16384) for b in range(8)}
    banks[5], banks[2], banks[p7ffd & 7] = ram[:16384], ram[16384:32768], ram[32768:]
    ext = bytearray(54)
    ext[0:2] = hd[6:8]
    ext[2], ext[3] = 4, p7ffd
    hd[6:8] = b'\x00\x00'
    body = b''.join(b'\xFF\xFF' + bytes([b + 3]) + banks[b] for b in range(8))
    open(path, 'wb').write(bytes(hd) + (54).to_bytes(2, 'little') + bytes(ext) + body)
    return test, res


def hwtest(outdir, quiet=False):
    """Build SDTEST.nex (the hardware test) into outdir and run it on the Next model first: every step must pass
    there, every disk call in the hardware layout. Writes SDTEST.nex and SDTEST_expected.tap (the file a first run on
    an empty folder leaves). Control: a card that refuses writes shows step 1 FAIL. With a network printer (fake ESP):
    the text job, then the COPY for each COPY= kind, written as SDTEST_expected_copy.pcl / .ps (colour) and
    SDTEST_expected_copy_mono.pcl / .ps, with a picture of each PCL page (.png). -> [problems]"""
    os.makedirs(outdir, exist_ok=True)
    z80 = os.path.join(outdir, 'SDTEST.z80')
    nex = os.path.join(outdir, 'SDTEST.nex')
    test, res = hwtest_snapshot(z80)
    build(z80, nex, 'SDTEST.TAP')
    probs = []
    from . import nextboot as nb
    _, t0, tn = nb.tail_of(nex)
    probs += [('boot', p) for p in nb.check(nex, z80, patch=SdPatch('SDTEST.TAP'), nexload=True, tail=(t0, t0 + tn))]
    probs += [('automap', p) for p in nb.automap_check(nex)]
    for run in (1, 2):                                   # an empty folder, then a second run adding to the file
        if run == 1:
            m = Machine(nex, game_area=False)
        else:
            m = Machine(nex, files=dict(m.files), game_area=False)
        how, R, bad = m.call(test, {}, limit=60000000)
        steps = [m.peek(res + k) for k in range(11)]
        probs += [('run %d' % run,) + tuple(b) for b in bad]
        if how != 'ret' or steps != [1] * 11 or m.peek(res + 15) != 0xA5:
            probs.append(('run %d' % run, how, 'steps', steps))
        if run == 1:
            first = m.files.get('SDTEST.TAP', b'')
            txt, pbm = m.files.get('SDTEST.TXT', b''), m.files.get('SDTEST.PBM', b'')
            bmp = m.files.get('SDTES001.BMP', b'')
            if len(bmp) != 24694 or bmp[:2] != b'BM':
                probs.append(('SDTES001.BMP', bmp[:2], len(bmp)))
        elif m.files.get('SDTEST.TXT') != txt * 2 or m.files.get('SDTEST.PBM', b'')[13:] != pbm[13:] * 2 or \
                m.files.get('SDTEST.PBM', b'')[:13] != b'P4\n256 00352\n':
            probs.append(('run 2: the text and the picture were not added to', len(m.files.get('SDTEST.TXT', b''))))
        elif m.files.get('SDTES002.BMP') != bmp or m.files.get('SDTES001.BMP') != bmp:
            probs.append(('run 2: no second BMP beside the first',))
    want_txt = ('10 PRINT "Hi\u00a3\u00a9";\r\nSD PRINT TEST   A \u2580\u2588\u258c\u2590\r\n'
                'x=RND OR PEEK 1 THEN IF \r\n').encode()
    if txt != want_txt:
        probs.append(('SDTEST.TXT', txt, want_txt))
    if pbm[:13] != b'P4\n256 00176\n' or len(pbm) != 13 + 176 * 32:
        probs.append(('SDTEST.PBM', pbm[:13], len(pbm)))
    open(os.path.join(outdir, 'SDTEST_expected.txt'), 'wb').write(txt)
    open(os.path.join(outdir, 'SDTEST_expected.pbm'), 'wb').write(pbm)
    open(os.path.join(outdir, 'SDTEST_expected.bmp'), 'wb').write(bmp)
    hdr = lambda n, ln, st: bytes([3]) + n.encode().ljust(10) + bytes([ln & 255, ln >> 8, st & 255, st >> 8, 0, 0x80])
    pat = lambda a0, n, d: bytes(((a & 255) ^ (a >> 8) ^ d) for a in range(a0, a0 + n))
    want = (tap_block(0, hdr('SDTEST1', 0x2000, 0xD000)) + tap_block(0xFF, pat(0xD000, 0x2000, 0x5A)) +
            tap_block(0, hdr('SDTEST2', 0x100, 0x5B00)) + tap_block(0xFF, pat(0x5B00, 0x100, 0xA5)) +
            tap_block(0xFF, pat(0x8C00, 0x300, 0x3C)))
    mc = Machine(nex, game_area=False, fail_write=True)  # control: a card that refuses writes fails step 1 on screen
    how, _, _ = mc.call(test, {}, limit=60000000)      # ... and step 4 then waits on the real tape (row left on RUN)
    if mc.peek(res) != 0 or how != 'tape':
        probs.append(('control: refused writes did not show step 1 FAIL', how, [mc.peek(res + k) for k in range(11)]))
    if first != want:
        probs.append(('the first run\'s SDTEST.TAP is not the expected tape image', len(first), len(want)))
    open(os.path.join(outdir, 'SDTEST_expected.tap'), 'wb').write(want)
    z128, n128 = os.path.join(outdir, 'SDTEST128.z80'), os.path.join(outdir, 'SDTEST128.nex')
    hwtest_snapshot128(z128)                             # 128K: bank 3 at the top; the same file must come out
    build(z128, n128, 'SDTEST.TAP')
    probs += [('128K automap', p) for p in nb.automap_check(n128)]
    m = Machine(n128, game_area=False, p7ffd=0x13)
    how, R, bad = m.call(test, {}, limit=60000000)
    probs += [('128K',) + tuple(b) for b in bad]
    if how != 'ret' or [m.peek(res + k) for k in range(11)] != [1] * 11:
        probs.append(('128K', how, 'steps', [m.peek(res + k) for k in range(11)]))
    if m.files.get('SDTEST.TAP') != want or m.files.get('SDTEST.TXT') != txt or m.files.get('SDTES001.BMP') != bmp:
        probs.append(('128K: the files differ from the 48K run\'s',))
    tools = print_tools()
    if not all(tools.values()) and not quiet:
        print('sdsave hwtest: no Ghostscript / GhostPCL, the COPY pages are not rendered (docs/SDSAVE.md)')
    for kind, cfg in (('pcl', b'10.0.0.5\r\n'), ('ps', b'10.0.0.5 COPY=PS\r\n'), ('pclmono', b'10.0.0.5 COPY=PCLMONO\r\n'),
                      ('psmono', b'10.0.0.5 COPY=PSMONO\r\n'), ('escp', b'10.0.0.5 COPY=ESCP\r\n')):  # a network printer
        esp, shots = FakeEsp(), []
        mp = Machine(nex, files={'PRINTER.CFG': cfg}, game_area=False, esp=esp)
        esp.on_connect = lambda: shots.append({a: mp.peek(a) for a in range(0x4000, 0x5B00)})
        how, R, bad = mp.call(test, {}, limit=400000000)
        probs += [('printer run',) + tuple(b) for b in bad]
        if how != 'ret' or [mp.peek(res + k) for k in range(11)] != [1] * 11:
            probs.append(('printer run', kind, how, 'steps', [mp.peek(res + k) for k in range(11)]))
        jobs = [bytes(j) for j in esp.jobs]
        pic = copy_print(shots[1].__getitem__, kind) if len(shots) == 2 else None
        if jobs != [pc8(txt), pic] or mp.files.get('SDTES001.BMP') != bmp:
            probs.append(('printer run: the printer did not get the text, then the COPY', kind, [len(j) for j in jobs]))
        if kind == 'escp':                                     # ESC/P: the job (.prn) and the page it prints
            open(os.path.join(outdir, 'SDTEST_expected_copy.prn'), 'wb').write(pic or b'')
            got = escp_decode(pic) if pic else 'no picture'
            want_rows = [[r[x >> 3] >> (7 - (x & 7)) & 1 for x in range(256)] for r in screen_rows(shots[1].__getitem__)]
            if got != want_rows:
                probs.append(('the expected ESC/P does not print as the screen', got if isinstance(got, str) else ''))
            else:
                open(os.path.join(outdir, 'SDTEST_expected_copy_prn.png'), 'wb').write(
                    png_bytes(256, 192, [[(0, 0, 0) if v else (255, 255, 255) for v in r] for r in got]))
            continue
        name = 'SDTEST_expected_copy' + ('_mono' if kind.endswith('mono') else '')
        open(os.path.join(outdir, name + ('.pcl' if kind.startswith('pcl') else '.ps')), 'wb').write(pic or b'')
        if pic and kind.startswith('pcl'):                     # the page as the PCL reads back
            got = pcl_decode(pic)
            if kind == 'pcl' and (isinstance(got, str) or got[1] != screen_colours(shots[1].__getitem__)):
                probs.append(('the expected colour PCL does not read back as the screen',))
            open(os.path.join(outdir, name + '.png'), 'wb').write(copy_page_png(pic))
        if pic:                                                # the screen as it should print, and the real render
            scr = print_screen(shots[1].__getitem__, kind)
            open(os.path.join(outdir, name + '_screen.png'), 'wb').write(png_bytes(256, 192, scr))
            if all(tools.values()):
                lang = 'ps' if kind.startswith('ps') else 'pcl'
                im = render_job(pic, tools, png=os.path.join(outdir, '%s_%s_gs.png' % (name, lang)))
                bad = im if isinstance(im, str) else render_compare(im, scr, lang)
                if bad:
                    probs.append(('render: the expected COPY=%s does not print as the screen' % kind.upper(), bad))
    if not quiet:
        print('sdsave hwtest: %s on the model -> %s' % ('PASSED' if not probs else 'FAILED', nex))
        for p in probs[:20]:
            print('  ', p)
    return probs


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if a[:1] == ['scan'] and len(a) == 2:
        print(report(a[1])[0])
    elif a[:1] == ['build'] and len(a) >= 3:
        rest, tail, skip = a[3:], None, False
        if '--skip-manual-check' in rest:
            rest.remove('--skip-manual-check'); skip = True
        if rest[:1] == ['--tail'] and len(rest) == 2:
            tail = int(rest[1], 0); rest = []
        if rest:
            print(__doc__)
            return 2
        build(a[1], a[2], quiet=False, tail=tail, skip_manual=skip)
        print(report(a[1])[0])
    elif a[:1] == ['hwtest'] and len(a) == 2:
        return 1 if hwtest(a[1]) else 0
    elif a[:1] == ['check']:
        return 1 if selfcheck() else 0
    elif a[:1] == ['render'] and len(a) in (3, 4):      # a COPY job file against the screen it should print
        from PIL import Image
        job = open(a[1], 'rb').read()
        im = render_job(job, png=a[3] if len(a) == 4 else None)
        if isinstance(im, str):
            print('sdsave render: %s' % im)
            return 0 if im.startswith('no ') else 1
        want = Image.open(a[2]).convert('RGB')
        rows = [[want.getpixel((x, y)) for x in range(256)] for y in range(192)]
        bad = render_compare(im, rows, 'ps' if job[:4] == b'%!PS' else 'pcl')
        print('sdsave render: %s %s' % (a[1], bad or 'prints as the screen, dot for dot'))
        return 1 if bad else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""The New Zealand Story (Ocean, 1989, 128K): the colour build, from the game's two tape files and a start state.
GPL-3.0-or-later. Facts, decisions and evidence: games/new_zealand_story.md.

The first engine whose build reads tapes (nexclash/tapeset.py): the snapshot is the emulator start state (the 128K game
loaded from Side A, world 1 in memory, on the title screen); the worlds the game loads later come from the tapes,
`--tape SIDE_A.tap|.tzx --tape SIDE_B.tzx`, checked against the releases in the profile (tape_sets).

Three stages, as the published patch (github.com/jattree/nxc, v1.2; v1.3 = + the v2.10 fix-up) was built, now one engine:
  1. multiload from RAM (stage1()): the 37 world-load blocks raw from the tapes in banks 12-22 (no block across an 8K
     page), their headers and directory and the loader (asm/new_zealand_story_loader.asm) in bank 11; a 12-byte stub
     replaces the game's LD-BYTES entry (bank 1 0x11EA, copied to 0x43AF), so a world load reads RAM, not the tape.
  2. colour (nexclash/new_zealand_story_paint.py): tilemap scenery from each level's map and char set, every figure
     a painted 4-bit sprite program; hooks (asm/new_zealand_story_hooks.asm) in alt ROM image 1 0x2000-0x3FFF, the
     1.1 speed pass in them (drawing at 28 MHz; before the player update a wait for the original's time, capped); "Smooth scrolling" toggle.
  3. "Painted scenery" toggle (1.2 to 1.6 "Backdrops"): Layer 2 backdrops behind the sky
     (nexclash/new_zealand_story_backdrops.py; original tiles by Jon Attree, assets/new_zealand_story/backdrops),
     asm/new_zealand_story_backdrop.asm at alt ROM 0x34C0. 1.7: the tiles are in the picture pack beside the patch
     (docs/formats/NXB.md), read once at start-up by asm/new_zealand_story_pack.asm (page 80, in every build).
The hooks are assembled at build time with the pinned sjasmplus (their tables come from the tapes; herbert does the
same), so there is no hook hex in the profile and no asm2profile check.

Outputs: NAME_sprites.nex (default), NAME_smooth.nex, NAME_backdrops.nex, NAME_smooth_backdrops.nex, the picture pack
NAME.nxb; NAME_outputs.json names the two toggles, NAME_nxb.json the pack's entries.

Two things are kept as published, both local to this engine:
  - alt ROM image 1 is filled as v1.2 filled it (_altrom_fill_v209: NextZXOS's ROM3 + the hooks) plus, since v1.3,
    NextZXOS v2.10's ROM3 fix-ups (_altrom_fill_v210): the 11-byte ROM3 copy becomes a JP to the copy + the fix-ups
    (z80tonex.rom3_fixup_code, every site) in the stub page's free tail at V210_AT, which jumps back, so every other
    stub byte keeps its v1.2 address (the bytes the v2.10 fix's patch_nex gave the published v1.3);
  - the start-up tail goes in the game's dead stack below SP in bank 0 (0xFFxx), with a setup that maps bank 0's upper
    page at MMU7 for the copy and a tail that writes 7FFD before 1FFD (_stage1_tail(), patched into z80tonex for the
    one convert() call and restored).

Proof: no recording of this game, so not an RZX verifier. new_zealand_story_verify.py plays the original and each finished
build side by side from 17 start states with the same key presses, and checks the state at every screen copy and every
pixel against the maps, the colour rules and the backdrop model; auto runs it when the states are beside the snapshot.
JNext pace, flicker and soak runs: the games page.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

from . import enginekit, tapeset
from . import z80tonex
from .detectors import new_zealand_story_load_profile as load_profile

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
ASM = os.path.join(ROOT, 'asm')
RECORD = 'new_zealand_story'
CMP = None                                  # no register comparison here: see verify()

# ---------------------------------------------------------------- stage 1: multiload from RAM
HOOK_BANK = 11
HOOK_PAGE = 2 * HOOK_BANK                   # 22
DATA_BANK0 = 12
NBLK = 37                                   # world blocks 0..36; 36 (header seq 37, 'M@') is on Side B only
STUB_OFF = 0x11EA                           # bank 1 offset of the game's LD-BYTES entry (its 0x43AF copy)
STUB_ORIG = bytes.fromhex('37140815f33e0fd3fec36205')
CV, BCV = 0x43, 0xB021                      # C at LD-FLAG and BC after the last edge, measured on a real-tape load
SETUP = 0xD000                              # stub bank, STUB_ORG + 0x1000 (z80tonex stub_extra)

# ---------------------------------------------------------------- stage 2/3: hook sites (address: original, label)
SITES = {0xA397: ('cd2ec2', 'h_paced_player'), 0xA388: ('cd14d8', 'h_fast_scroll'), 0xA38E: ('cdd1d9', 'h_fast_scenery'),
         0xA391: ('cd26db', 'h_fast_figures'), 0xA3A0: ('cdc1da', 'h_fast_copy'), 0xA461: ('fbed4d', 'h_irq_return'),
         0xFDFD: ('c304a4', 'h_irq'), 0xD5C3: ('2104a4', 'h_setim'), 0xDAC1: ('010012', 'h_copy'),
         0xDB16: ('7bc620', 'h_row'), 0xD973: ('214001', 'h_level'), 0xA2E1: ('21b5d1', 'h_ready'),
         0xA200: ('f33100', 'h_title'), 0xDDCC: ('ebd5d9', 'h_plot'),
         0xDAC4: ('2100e7', 'bd_copy'), 0xA404: ('f5c5d5', 'bd_irq'), 0xA300: ('cd48a9', 'bd_ready'),
         0xA394: ('cd5da7', 'bd_pre')}     # the last four: Backdrops only
BD_ORG = 0x34C0
VARIANTS = (('sprites', 0, 0), ('smooth', 1, 0), ('backdrops', 0, 1), ('smooth_backdrops', 1, 1))
TOGGLES = {'smooth': 'Smooth scrolling', 'backdrops': 'Painted scenery'}
PACK_PAGE, PACK_BANK = 80, 40           # the picture pack's reader: a page no build used, bank 40's lower one


def tape_sets():
    """The releases the build accepts: [[md5 Side A, md5 Side B], ...] (profile tape_sets)."""
    return [s['md5'] for s in load_profile()['tape_sets']]


# ---------------------------------------------------------------- the tapes' world blocks
def world_blocks(ts):
    """[(header 16 bytes, data block flag..checksum)] for world blocks 0..36: each header (flag 0xAA, sequence k+1)
    and the block after it in the same file, the first found in set order. Found by content, so the .tap and the .tzx
    of Side A give the same blocks although their block numbers differ."""
    out = []
    for k in range(NBLK):
        hits = ts.after(lambda b, k=k: len(b) == 16 and b[0] == 0xAA and b[1] == k + 1)
        if not hits or hits[0][1] is None:
            raise ValueError('the tapes have no world block %d (header sequence %d): Side B missing?' % (k, k + 1))
        hdr, data = hits[0]
        if data[:1] != bytes([0x81 + k]) or len(data) - 2 != hdr[13] | hdr[14] << 8:
            raise ValueError('world block %d: its data block does not match its header' % k)
        out.append((hdr, data))
    return out


def level_blocks(wb):
    """{name: data bytes without flag and checksum} of world blocks 0..35, as the game names them (the header's 2
    letters; the sprite set CK is CK0)."""
    res = {}
    for k in range(36):
        h, d = wb[k]
        nm = h[2:4].decode()
        res[nm + (str(k) if nm == 'CK' else '')] = d[1:-1]
    return res


# ---------------------------------------------------------------- assembling (pinned sjasmplus)
def _sjasm():
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
    import sjasm
    return sjasm.find()


def assemble(src, out, defs, wd, raw_defs=None):
    """asm/<src> into wd as gen_<out>.asm: SAVEBIN "OUT.bin" -> <out>.bin, each def NAME=v set by replacing the source's
    own `NAME = 0` (or STAGEF's `= 1`) line, as the build always did -> (bytes, {label: address})."""
    s = open(os.path.join(ASM, src)).read().replace('"OUT.bin"', '"%s.bin"' % out)
    for k, v in defs.items():
        s = s.replace('%s = %d' % (k, 1 if k == 'STAGEF' else 0), '%s = %d' % (k, v), 1)
    g = os.path.join(wd, 'gen_' + out + '.asm')
    open(g, 'w').write(s)
    r = subprocess.run([_sjasm(), '--nologo', '--msg=war', '--inc=' + ASM, '--sym=%s.sym' % out, g], cwd=wd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('sjasmplus %s:\n%s' % (src, r.stdout + r.stderr))
    syms = {m[1]: int(m[2], 16) for m in re.finditer(r'(?m)^([A-Za-z_]\w*):\s+EQU\s+0x([0-9A-Fa-f]+)',
                                                    open(os.path.join(wd, out + '.sym')).read())}
    return open(os.path.join(wd, out + '.bin'), 'rb').read(), syms


def loader_code(wd):
    """The stage 1 loader (asm/new_zealand_story_loader.asm), org 0x0100 of page 22."""
    out = os.path.join(wd, 'loader.bin')
    r = subprocess.run([_sjasm(), '--nologo', '--zxnext', '--raw=' + out, '-DCV=0x%02X' % CV, '-DBCV=0x%04X' % BCV,
                        os.path.join(ASM, 'new_zealand_story_loader.asm')], cwd=wd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('sjasmplus loader:\n%s' % (r.stdout + r.stderr))
    return open(out, 'rb').read()


# ---------------------------------------------------------------- stage 1
def stage1(wb, wd):
    """-> ({page: 8K} of banks 11-22, the 12-byte stub). The 37 raw data blocks packed largest first, no block
    across a page; page 22: loader at 0x0100, directory (page, length, source) at 0x0200, headers at 0x0400."""
    code = loader_code(wd)
    blocks = [d for _, d in wb]
    order = sorted(range(NBLK), key=lambda k: -len(blocks[k]))
    free, place = [], {}
    for k in order:
        n = len(blocks[k])
        for i, f in enumerate(free):
            if f >= n:
                place[k] = (i, 8192 - f)
                free[i] -= n
                break
        else:
            free.append(8192 - n)
            place[k] = (len(free) - 1, 0)
    npages = len(free)
    hook = bytearray(8192)
    hook[0x100:0x100 + len(code)] = code
    data = [bytearray(8192) for _ in range(npages + (npages & 1))]
    for k in range(NBLK):
        hdr, b = wb[k]
        hook[0x400 + 16 * k:0x410 + 16 * k] = hdr
        i, off = place[k]
        data[i][off:off + len(b)] = b
        n, src = len(b) - 2, 0x2000 + off + 1
        hook[0x200 + 5 * k:0x205 + 5 * k] = bytes((2 * DATA_BANK0 + i, n & 255, n >> 8, src & 255, src >> 8))
    pages = {HOOK_PAGE: bytes(hook), HOOK_PAGE + 1: bytes(8192)}
    for i, d in enumerate(data):
        pages[2 * DATA_BANK0 + i] = bytes(d)
    stub = bytes((0xED, 0x91, 0x50, HOOK_PAGE, 0xC3, 0x00, 0x01, 0xED, 0x91, 0x50, 0xFF, 0xC9))
    banks = {p // 2: pages[p] + pages.get(p + 1, bytes(8192)) for p in sorted(pages) if p % 2 == 0}
    return banks, stub


# ---------------------------------------------------------------- frozen stub pieces (published bytes)
def _altrom_fill_v209(org, page, lo, hi):
    """z80tonex.altrom_fill as it was before NextZXOS v2.10's fix-ups (main 2026-11-06): NextZXOS's ROM3 copied into
    alt ROM image 1, then bytes lo..hi-1 of page over it. The published 1.2 has these bytes."""
    Z = z80tonex
    c = bytearray()
    c += Z.nextreg(0x54, Z.STUB_PAGE_LO) + Z.nextreg(0x55, page)
    c += b'\xC3' + Z.w16(org + len(c) + 3 - 0x4000)
    c += Z.read_nextreg(0x08) + b'\xF6\x80' + Z.nextreg_a(0x08)
    c += Z.out_port(0x1FFD, 0x04) + Z.out_port(0x7FFD, 0x10)
    c += Z.nextreg(0x8C, 0xC0)
    c += b'\x21\x00\x00\x11\x00\x00\x01\x00\x40\xED\xB0'
    c += b'\x21' + Z.w16(0xA000 + lo - 0x2000) + b'\x11' + Z.w16(lo) + b'\x01' + Z.w16(hi - lo) + b'\xED\xB0'
    c += Z.nextreg(0x8C, 0x00)
    c += Z.nextreg(0x56, Z.STUB_PAGE_LO) + Z.nextreg(0x57, Z.STUB_PAGE_HI)
    c += b'\xC3' + Z.w16(org + len(c) + 3)
    c += Z.nextreg(0x54, 4) + Z.nextreg(0x55, 5)
    return bytes(c)


ROM3_COPY = bytes.fromhex('210000110000010040EDB0')     # LD HL,0 / LD DE,0 / LD BC,$4000 / LDIR (the ROM3 copy)
V210_AT = 0x1D3B                            # stub page offset of the v2.10 fix-up routine: the page's free tail, below
                                            # the stub's stack (0x1E00-0x1FFF), as the v2.10 fix's patch_nex put it


def _v210_routine(at, back):
    """The 1.3 ROM3 copy with NextZXOS v2.10's fix-ups (v2.10 fix tools/patch_nex.py + fix/rom3fix.asm, bytes as the
    published 1.3): run at `at` (slot-4 alias), the 11-byte copy, then z80tonex.rom3_fixup_code for every site of
    ROM3_V210_FIXUPS (this build writes none of them itself: the hooks are 0x2000-0x3FFF) ending in JP back."""
    Z = z80tonex
    fx = bytearray(Z.rom3_fixup_code(at + len(ROM3_COPY)))
    tlen = sum(3 + len(new) + len(old) for _, new, old in Z.ROM3_V210_FIXUPS) + 3
    j = len(fx) - tlen - 3
    assert fx[j] == 0xC3, fx[j]
    fx[j + 1:j + 3] = Z.w16(back)
    return ROM3_COPY + bytes(fx)


def _altrom_fill_v210(org, page, lo, hi):
    """_altrom_fill_v209 with the v2.10 fix-up (1.3): its 11-byte ROM3 copy becomes JP to _v210_routine at V210_AT
    (the copy and the fix-ups there, then back to the overlay copy) + 8 zero bytes, so every other byte stays at its
    1.2 address. -> (fill code, routine at V210_AT)."""
    c = bytearray(_altrom_fill_v209(org, page, lo, hi))
    k = c.find(ROM3_COPY)
    assert k > 0 and c.count(ROM3_COPY) == 1
    at = org - 0x4000 - (SETUP - 0xC000) + V210_AT          # the routine's address in the slot-4 alias of the page
    c[k:k + len(ROM3_COPY)] = b'\xC3' + z80tonex.w16(at) + bytes(8)
    return bytes(c), _v210_routine(at, org - 0x4000 + k + len(ROM3_COPY))


def _with_v210(setup, routine):
    """The setup code (stub_extra at SETUP) padded with zeros to V210_AT, then the fix-up routine."""
    o = V210_AT - (SETUP - 0xC000)
    assert len(setup) <= o and o + len(routine) <= 0x2000 - 0x200, (len(setup), o)
    return setup + bytes(o - len(setup)) + routine


def _bd_fill(org, page, lo, hi):
    """_altrom_fill_v209 without its ROM3 copy: only bytes lo..hi-1 of page into alt ROM image 1 (run after the colour
    fill, so the colour hooks stay), alt ROM left on for reads as the setup left it."""
    Z = z80tonex
    c = bytearray()
    c += Z.nextreg(0x54, Z.STUB_PAGE_LO) + Z.nextreg(0x55, page)
    c += b'\xC3' + Z.w16(org + len(c) + 3 - 0x4000)
    c += Z.read_nextreg(0x08) + b'\xF6\x80' + Z.nextreg_a(0x08)
    c += Z.out_port(0x1FFD, 0x04) + Z.out_port(0x7FFD, 0x10)
    c += Z.nextreg(0x8C, 0xC0)
    c += b'\x21' + Z.w16(0xA000 + lo - 0x2000) + b'\x11' + Z.w16(lo) + b'\x01' + Z.w16(hi - lo) + b'\xED\xB0'
    c += Z.nextreg(0x8C, 0x80)
    c += Z.nextreg(0x56, Z.STUB_PAGE_LO) + Z.nextreg(0x57, Z.STUB_PAGE_HI)
    c += b'\xC3' + Z.w16(org + len(c) + 3)
    c += Z.nextreg(0x54, 4) + Z.nextreg(0x55, 5)
    return bytes(c)


class _stage1_tail:
    """The start-up tail in the game's dead stack below SP (0xFFFE, bank 0), not in game data: z80tonex refuses a tail
    above 0xC000 because the stub copies it with its own bank 10 at C000 and the tail's 7FFD write swaps C000-FFFF.
    Here the setup maps bank 0's upper page (Next page 1) at MMU7 first (NEXTREG $57,1), so the copy lands in bank 0;
    and the tail writes 7FFD before 1FFD, so each legacy paging write leaves bank 0, and the tail, in place.
    A context manager: z80tonex's own functions are back as soon as the build's convert() returns."""

    def __enter__(self):
        Z = z80tonex
        self.saved = Z.build_tail, Z.choose_tail_addr
        orig = Z.build_tail

        def build_tail(snap, org, slot1=None, altrom=False, *rest):
            code, p3, rest_, regs = orig(snap, org, slot1, altrom, *rest)
            a, b = code[0:7], code[7:14]
            assert a[:3] == b'\x01\xfd\x1f' and b[:3] == b'\x01\xfd\x7f', (a.hex(), b.hex())
            return b + a + code[14:], p3, rest_, regs

        def choose_tail_addr(snap, length, requested, avoid_printer_buffer=False):
            assert snap.is128 and snap.port7ffd & 7 == 0 and snap.sp >= 0xFF00 + length + 16
            return snap.sp - length - 16, 'dead stack below SP, bank 0 (MMU7 = page 1 for the copy)'
        Z.build_tail, Z.choose_tail_addr = build_tail, choose_tail_addr
        return self

    def __exit__(self, *exc):
        z80tonex.build_tail, z80tonex.choose_tail_addr = self.saved
        return False


# ---------------------------------------------------------------- the picture pack's reader (1.7)
def reader_page(wd, neg=None):
    """-> (page 80 as every build lists it: asm/new_zealand_story_pack.asm with its tables and the pack it reads; a test
    build's has the pack's path too, $NEXCLASH_PACK_PATH), its symbols."""
    from . import nxb, new_zealand_story_backdrops as BD
    open(os.path.join(wd, 'pk_layout.inc'), 'w').write(BD.pack_inc())
    code, syms = assemble('new_zealand_story_pack.asm', 'pack', {'NEG_OPAQUE': 1} if neg == 'NEG_OPAQUE' else {}, wd)
    return bytes(nxb.reader_page(code, syms, 0xE000, (BD.GAME_ID, BD.FITS, BD.CODEC), os.environ.get('NEXCLASH_PACK_PATH') or None)), syms


# ---------------------------------------------------------------- stages 2 and 3
HOOK_FAULTS = ('NEG_TILE', 'NEG_LAG', 'NEG_DE', 'NEG_SMSTEP', 'NEG_SMFIG', 'NEG_SMCLIP')    # the hooks' own; the paint
#                                                       module and the backdrop code take the rest (NEG_ROW, NEG_LEVEL ..)


def variant(wd, smooth=0, bd=0, neg=None):
    """-> (pages {8K page: bytes}, info, hook code, symbols, setup code) for one build. neg: a deliberate fault, for the
    replay proof's negative controls."""
    from . import new_zealand_story_paint as G
    from . import new_zealand_story_backdrops as BD
    pages, info = G.build_all(wd, 'own', neg)
    if IMPORTED:
        open(os.path.join(wd, 'spal.bin'), 'wb').write(_imported(pages, info))
    reader, rsyms = reader_page(wd, neg)
    if neg != 'NEG_OUTLINE':                # (outlined, the patterns reach page 80: that fault's run needs no reader)
        assert not {PACK_PAGE, *BD.PAGES} & set(pages)
        pages[PACK_PAGE] = reader
    defs = {'STAGEF': 1}
    if smooth:
        defs['SMOOTH'] = 1
    if neg in HOOK_FAULTS:
        defs[neg] = 1
    code, syms = assemble('new_zealand_story_hooks.asm', 'hooks', defs, wd)
    img = bytearray(8192)
    img[0:len(code)] = code
    pages[G.ALTPG] = bytes(img)
    fill, v210 = _altrom_fill_v210(SETUP, G.ALTPG, 0x2000, 0x2000 + len(code))
    open(os.path.join(wd, 'altfill.bin'), 'wb').write(fill)
    # Painted scenery's tables (page 81) and tiles (45, 67, 83): zeros in every build (both sides of a menu toggle need the
    # same bank list); the start-up read fills them.
    for p in BD.PAGES:
        pages.setdefault(p, bytes(8192))
    if not bd:
        setup, ss = assemble('new_zealand_story_setup.asm', 'setup', {}, wd)
        return pages, info, code, dict(syms, spal=ss['spal']), _with_v210(setup, v210)
    k = syms['speed_irq_original'] - syms['h_irq'] - (3 if smooth else 0)   # where the smooth build has its JP h_irq_smooth
    assert k == 63, k
    open(os.path.join(wd, 'bd_layout.inc'), 'w').write(BD.layout_inc(k))
    bdefs = {n: 1 for n in ('NEG_SCROLL', 'NEG_LEVEL') if neg == n}
    bcode, bsyms = assemble('new_zealand_story_backdrop.asm', 'backdrop', bdefs, wd)
    assert bsyms['bd_start'] == BD_ORG and BD_ORG + len(bcode) <= 0x3D00   # 0x3D00-0x3DFF: no code (DivMMC automap)
    o = BD_ORG - 0x2000
    assert len(code) <= o and not any(img[o:o + len(bcode)])
    img[o:o + len(bcode)] = bcode
    pages[G.ALTPG] = bytes(img)
    syms = dict(syms)
    syms.update({n: v for n, v in bsyms.items() if n in ('bd_copy', 'bd_irq', 'bd_start', 'bd_end', 'bd_ctail', 'bd_itail',
                                                       'bd_ready', 'bd_rtail', 'bd_pre', 'bd_ptail')})
    n = len(_bd_fill(SETUP, G.ALTPG, BD_ORG, BD_ORG + len(bcode)))
    open(os.path.join(wd, 'bdfill.bin'), 'wb').write(bytes(n))          # placeholder of the right length: where is bdfill?
    sdefs = {'BACKDROP': 1, 'PACKPG': PACK_PAGE, 'NXB_RUN': rsyms['nxb_run']}
    _, ss = assemble('new_zealand_story_setup.asm', 'setup', sdefs, wd)
    open(os.path.join(wd, 'bdfill.bin'), 'wb').write(_bd_fill(ss['bdfill'], G.ALTPG, BD_ORG, BD_ORG + len(bcode)))
    setup, ss2 = assemble('new_zealand_story_setup.asm', 'setup', sdefs, wd)
    assert ss2['bdfill'] == ss['bdfill']
    syms.update({n: v for n, v in rsyms.items() if n.startswith(('nxb_', 'pk_'))}, packread=ss2['packread'], spal=ss2['spal'])
    return pages, info, code, syms, _with_v210(setup, v210)


class Patch:
    """The colour build over stage 1: stage 1's banks 11-22 and stub, the colour data pages, hooks at SITES."""
    name = 'The New Zealand Story colour (tilemap scenery + sprite figures) on the multiload from RAM'
    uses_printer_buffer = False
    hook_page_data = b''

    def __init__(self, pages, syms, setup, s1banks, s1stub):
        self.syms, self.stub_extra, self.setup_call = syms, setup, SETUP
        self.s1stub, self.pages = s1stub, pages
        self.extra_banks = dict(s1banks)
        for p in sorted(pages):
            if p >= 16:
                bk = p // 2
                base = s1banks.get(bk, bytes(16384))      # stage 1's half of a shared bank is kept
                for half, pg in ((0, 2 * bk), (1, 2 * bk + 1)):
                    if pg in pages and bk in s1banks:
                        assert not any(base[half * 8192:(half + 1) * 8192]), "page %d is stage 1's" % pg
                self.extra_banks[bk] = pages.get(2 * bk, base[:8192]) + pages.get(2 * bk + 1, base[8192:])

    def apply(self, snap):
        b1 = bytearray(snap.banks[1])
        if bytes(b1[STUB_OFF:STUB_OFF + 12]) != STUB_ORIG:
            raise ValueError('bank 1 0x%04X differs from the release: not this start state' % STUB_OFF)
        b1[STUB_OFF:STUB_OFF + 12] = self.s1stub
        snap.banks[1] = bytes(b1)
        for a, (orig, lab) in SITES.items():
            if lab not in self.syms:
                continue
            bk, off = (0, a - 0xC000) if a >= 0xC000 else (2, a - 0x8000)
            b = bytearray(snap.banks[bk])
            if b[off:off + 3].hex() != orig:
                raise ValueError('site 0x%04X differs from the release' % a)
            t = self.syms[lab]
            b[off:off + 3] = bytes([0xC3, t & 255, t >> 8])
            snap.banks[bk] = bytes(b)
        snap.banks[7] = self.pages[14] + self.pages[15]


def check_figure_programs(nex, directory):
    """Compare every sprite program in a finished NEX with the source figure, including transparent space."""
    from . import new_zealand_story_paint as G
    from .recolour import banks
    from struct import unpack_from

    image = banks(nex)
    def page(number):
        start = (number % 2) * 8192
        return image[number // 2][start:start + 8192]

    table = page(G.ALTPG)
    cases = pixels = 0
    for set_id, name, frame in G.frame_list():
        mem = G.memory(name)
        for mirror in (0, 1):
            expected, desc = G.figure_indices(mem, frame, name, mirror, outline=False)
            expected = expected or {}
            width = desc['w'] * 8
            hot = width - desc['hx'] if mirror else desc['hx']
            origin = 2 * ((hot + 1) // 2)
            pos = directory - 0x2000 + 4 * G.dir_index(set_id, frame, mirror)
            prog, offset, count = unpack_from('<BHB', table, pos)
            program = page(prog)
            actual = {}
            for part in range(count):
                dx, dy, pattern, attr, hy = unpack_from('<hbHBB', program, offset + 7 * part)
                if (attr >> 4, bool(attr & 8), hy) != (G.palette_plan()[0][name, frame], bool(mirror), desc['hy']):
                    raise ValueError('sprite attributes differ for %s frame %d' % (name, frame))
                data = page(G.PTBASE + pattern // 64)
                start = 128 * (pattern % 64)
                for y in range(16):
                    for x in range(16):
                        byte = data[start + 8 * y + x // 2]
                        colour = (byte if x % 2 else byte >> 4) & 15
                        if colour:
                            actual[dx + origin + (15 - x if mirror else x), dy + y] = colour
            if actual != expected:
                raise ValueError('sprite pixels differ for %s frame %d mirror %d' % (name, frame, mirror))
            cases += 1
            pixels += len(actual)
    return cases, pixels


MADE = {}                               # {build: what variant() made of it}: the last build()'s, for the proof and the recipe
IMPORTED = {}                           # a recipe's export read back (import_recipe): the builds and the pack are made from it


def level_asset(level):
    """The names of a level's two recipe assets (nexclash/new_zealand_story_backdrops.py NAMES)."""
    from . import new_zealand_story_backdrops as BD
    return 'level-%s-tiles' % BD.NAMES[level], 'level-%s-colours' % BD.NAMES[level]


def import_recipe(folder):
    """IMPORTED and the backdrops' from a recipe's export in folder (recipe.nxcr beside the files) -> how many assets. The
    loading screen and the cheats are the packaging's (evidence make_release.py), not the builds'."""
    from . import recipe_codecs, new_zealand_story_backdrops as BD
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr'), encoding='utf-8'))
    IMPORTED.clear()
    BD.IMPORTED.clear()
    for key, a in dict(doc['assets'], **doc.get('pending_assets', {})).items():
        path = os.path.join(folder, a['file'])
        if a['codec'] == BD.CODEC:
            w = int(a['params']['key'], 16)
            BD.IMPORTED[w] = recipe_codecs.import_file(a, path)
            BD.IMPORTED.setdefault('sources', {})[w] = [dict(file=a['file'], md5=hashlib.md5(open(path, 'rb').read()).hexdigest())]
        elif a['kind'] not in ('loading-screens', 'trainers'):
            IMPORTED[key] = recipe_codecs.import_file(a, path)
    want = {'figures', 'figure-colours'} | {n for lv in range(21) for n in level_asset(lv)}
    if set(IMPORTED) != want or set(BD.IMPORTED) != set(BD.WORLDS) | {'sources'}:
        raise ValueError('the recipe\'s export is not all here: %s' % sorted(want ^ set(IMPORTED)))
    return len(IMPORTED) + len(BD.WORLDS)


def _imported(pages, info):
    """The export's figures, colours and level tiles in the place of the ones made by the rules."""
    from . import new_zealand_story_paint as G
    data = IMPORTED['figures']
    if len(data) != 128 * len(info['plist']):
        raise ValueError('figures: %d bytes for %d patterns' % (len(data), len(info['plist'])))
    for k in range(0, len(data), 8192):
        pages[G.PTBASE + k // 8192] = data[k:k + 8192].ljust(8192, b'\0')
    pal = IMPORTED['figure-colours']
    info['spal'] = [pal[2 * i] << 1 | pal[2 * i + 1] & 1 for i in range(256)]
    for lv in range(21):
        tiles, colours = (IMPORTED[n] for n in level_asset(lv))
        pg = bytearray(pages[G.LVBASE + lv])
        if len(tiles) != 32 * pg[0] or len(colours) != 512:
            raise ValueError('level %d: its tiles or colours are not the length they were' % lv)
        pg[0x100:0x300], pg[0x500:0x500 + len(tiles)] = colours, tiles
        pages[G.LVBASE + lv] = bytes(pg)
        info['lvinfo'][lv] = dict(info['lvinfo'][lv], tiles={n + 1: tiles[32 * n:32 * n + 32] for n in range(pg[0])},
                                  palette=[colours[2 * i] << 1 | colours[2 * i + 1] & 1 for i in range(256)])
    return pal


def load_game(z80, tapes):
    """The tape files (in order) and the start state, for the paint module -> (the world blocks, the tape set, its index)."""
    from skoolkit.snapshot import Snapshot
    from . import new_zealand_story_paint as G
    ts, si = tapeset.load(tapes, tape_sets())
    wb = world_blocks(ts)
    G.use(level_blocks(wb), bytes(Snapshot.get(z80).memory[0:65536]))
    return wb, ts, si


def build(z80, tapes, out, name, say, variants=VARIANTS):
    """Every variant from the start state z80 and the tape files (in order) -> {key: path}. ValueError on the wrong
    tapes or start state."""
    sets = load_profile()['tape_sets']
    try:
        wb, ts, si = load_game(z80, tapes)
    except ValueError as e:
        raise ValueError('%s. The releases: %s' % (e, '; or '.join(' + '.join(s['files']) for s in sets)))
    say('Tapes     : set %s: %s' % (sets[si]['set'], ', '.join('%s %s' % (os.path.basename(p), m[:8])
                                                             for p, m in zip(ts.paths, ts.md5s))))
    want = load_profile()['start']['md5']
    got = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    if got != want:
        say('Start     : %s md5 %s, the verified start state is %s: building anyway, outputs will differ' % (
            os.path.basename(z80), got, want))
    res = {}
    with tempfile.TemporaryDirectory(prefix='nzs_') as wd:
        s1banks, s1stub = stage1(wb, wd)
        say('Stage 1   : %d world blocks from the tapes in banks %d-%d, loader in bank %d' % (
            len(wb), DATA_BANK0, max(s1banks), HOOK_BANK))
        for key, smooth, bd in variants:
            vd = os.path.join(wd, key)
            os.makedirs(vd)
            pages, info, code, syms, setup = variant(vd, smooth, bd)
            p = os.path.join(out, '%s_%s.nex' % (name, key))
            with _stage1_tail():
                z80tonex.convert(z80, p, None, patch=Patch(pages, syms, setup, s1banks, s1stub), quiet=True)
            if IMPORTED:
                say('Figures   : %s, from the recipe\'s export' % key)
            else:
                with open(p, 'rb') as built:
                    cases, pixels = check_figure_programs(built.read(), syms['DIRT'])
                say('Figures   : %s, %d sprite programs, %d opaque pixels match the outline-free source' % (key, cases, pixels))
            res[key] = p
            MADE[key] = pages, info, code, syms, setup
            say('%-10s: %s  %s  (hooks %d bytes%s)' % (
                {'sprites': 'Sprites', 'smooth': 'Smooth', 'backdrops': 'Backdrops'}.get(key, 'Both'), os.path.basename(p),
                hashlib.md5(open(p, 'rb').read()).hexdigest(), len(code), ', toggle ' + ' + '.join(
                    TOGGLES[t] for t in key.split('_') if t in TOGGLES) if key != 'sprites' else ''))
    return res


# ---------------------------------------------------------------- the recipe (.nxcr)
def recipe(patch, syms, info, screen_sha, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch -> dict(descriptions, declarations, pending,
    coverage) for nxcr.create. patch: the finished .nxc; syms, info: variant()'s; screen_sha: the loading screen's SHA-256;
    pack_name: the .nxb beside the patch; pack_made: what its entries are made from (picture_pack)."""
    from . import nxc, new_zealand_story_backdrops as BD, new_zealand_story_paint as G
    scenery, smooth = TOGGLES['backdrops'], TOGGLES['smooth']
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}[scenery]
    page = lambda pg, offset, length: dict(bank=pg // 2, offset=(pg & 1) * 8192 + offset, length=length)
    count = len(info['plist'])
    pat = [page(G.PTBASE + k // 64, 0, 128 * min(64, count - k)) for k in range(0, count, 64)]
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='Replayed beside the original from 17 start states (nexclash new_zealand_story_verify.py): the state at '
                     'every screen copy, every tile, figure and Layer 2 pixel, with deliberate faults that must be caught.',
        **({'mapped': mapped} if mapped else {}))
    figures = {
        'figures': dict(
            label='The figures: the player, enemies, bosses, items and shots as %d sprite patterns of 16 x 16, in the order '
                  'their programs name them (pages %d-%d)' % (count, G.PTBASE, G.PTBASE + len(pat) - 1),
            kind='sprites', access='editable', file='figures.png', codec='nxc.next-patterns-4bpp@1', params=dict(patterns=count),
            spans=pat),
        'figure-colours': dict(label='The figures\' 256 colours: 16 lines of 16, a line for each pattern\'s program',
                               kind='palettes', access='editable', file='figure-colours.png', codec='nxc.next-palette@1',
                               params=dict(colours=256), spans=[dict(bank=10, offset=syms['spal'] - 0xC000, length=512)])}
    colours, pending = {}, {}
    for lv in range(21):
        tiles, pal = level_asset(lv)
        where, li = 'World %s, stage %s' % tuple(BD.NAMES[lv].split('-')), info['lvinfo'][lv]
        colours[pal] = dict(label='%s: its scenery\'s colours, a line of 16 for each kind of character (line 0 the background\'s: '
                                  '1 and 3 its paper, 2 its ink)' % where, kind='palettes', access='editable', file=pal + '.png',
                            codec='nxc.next-palette@1', params=dict(colours=256), spans=[page(G.LVBASE + lv, 0x100, 512)])
        pending[tiles] = dict(
            label='%s: its scenery\'s %d tiles of 8 x 8, in the order of the characters the stage uses. Keep a background '
                  'tile\'s paper colours 1 and 3 and its ink 2: Painted scenery makes 1 and 3 see-through at start-up'
                  % (where, len(li['codes'])), kind='tiles', view='base', access='editable', owner='base', file=tiles + '.png',
            codec='nxc.image-4bpp@1', params=dict(width=8, height=8),
            spans=[page(G.LVBASE + lv, 0x500, 32 * len(li['codes']))])
    for m in pack_made:
        w = m['number']
        pending['world-%d' % w] = dict(
            label='World %d\'s backdrop: the picture that repeats behind its stages, its four stages\' colours and where each '
                  'stage\'s floor is' % w, kind='playfields', view='set-%d' % stream, access='editable', owner=stream,
            file='world-%d.png' % w, codec=BD.CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'], crc32=m['crc32'],
                        sources=m['from'], room=BD.PLACE[w][2]))
    descriptions = {
        smooth: 'The camera glides two pixels an interrupt towards the game\'s own steps: the interrupt hook in alternate ROM '
                'image 1 sets the tilemap offset and moves the figures with it. The game\'s logic is untouched. Off by default.',
        scenery: 'Jon Attree\'s painted backdrops on Layer 2 behind the sky, one picture a world, varied a stage (world-1 to '
                 'world-5), read once at start-up from the .nxb picture pack beside the patch. Without the pack, or for a world '
                 'whose entry is damaged, the sky keeps its own colour. Off by default.'}
    declarations = {
        'multiload': hook('The worlds from memory', 'other', 'base', 'The 37 blocks the game loads between worlds, raw from '
                          'the player\'s own tapes in banks 12 to 22, with a loader in bank 11 behind the game\'s tape '
                          'routine (bank 1, 0x11EA): no tape is asked for.'),
        'scenery': hook('Scenery on the tilemap', 'display', 'base', 'Each stage\'s map drawn with 8 x 8 tiles made from '
                        'the game\'s own characters and coloured by what each one is (background, solid, water, waterfall, '
                        'spikes): pages 46 to 66 hold a stage each, its colours at 0x0100, the tile and the colour line of '
                        'each character at 0x0300 and 0x0400, its tiles at 0x0500.', colours),
        'figures-as-sprites': hook('Figures as sprites', 'display', 'base', 'Every figure the game plots drawn with hardware '
                                   'sprites from a program of parts (pages 68 and 69) in its own colours; the game\'s plotter '
                                   'and screen copy are hooked at 0xDDCC, 0xDAC1 and 0xDB16.', figures),
        'pace': hook('The original\'s pace, without its slowdown', 'timing', 'base', 'The game\'s drawing runs at 28 MHz; '
                     'before each player update the patch waits until the original\'s time for that update has passed, at most '
                     '81 ms, so light scenes keep their pace and busy ones no longer slow down.'),
        'set-up': hook('Set-up (0xD000, the start-up stub)', 'other', 'base', 'Alternate ROM image 1 filled with the '
                       'hooks, the figures\' colours uploaded, the sprites\' clip and the see-through colours set; with '
                       'Painted scenery, Layer 2 set up and the picture pack read.'),
        'reader': hook('The picture pack\'s reader (bank 40)', 'other', scenery, 'Bank 40\'s lower page in every build: the '
                       'shared reader (lib/nxb_reader.asm) and this game\'s job: each world\'s tiles into page 45, 67, 81 or 83, '
                       'its colours and floors into page 81, and the background paper of its stages\' tiles made see-through. '
                       'INF1 nxb names it (BANK:1024, the path the loader writes).'),
        'backdrop': hook('Layer 2 in play', 'display', scenery, 'A ring of 320 x 256 pixels in banks 42 to 46, drawn a strip '
                         'at a time as the camera moves; its scroll follows the camera, or the glided view with Smooth '
                         'scrolling. Hooks at 0xDAC4, 0xA404, 0xA300 and 0xA394.'),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The tape\'s own loading screen, shown while the patch '
                               'applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable', file='loading-screen.png',
                                   codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={'target-0': screen_sha}), spans=[])}),
        'cheats': hook('Cheats', 'logic', 'base', 'From the archive\'s POKEs for this release, all off by default: Infinite '
                       'lives, No enemies, Immunity to pain!, Unlimited oxygen.',
                       {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                                              access='editable', file='trainer-table.csv', codec='nxc.trainers@1', params={},
                                              spans=[])})}

    def coverage(sets, cov):
        cov = dict(cov, sprites='complete', palettes='complete', tiles='complete', trainers='complete', options='complete',
                   **{'loading-screens': 'complete'})
        if scenery in {x['name'] for x in sets}:
            cov['playfields'] = 'complete'
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


# ---------------------------------------------------------------- the contract
def auto(a, z80, name, out, say):
    """The four builds and the picture pack from the start state and the tapes (--tape, in order), then the proof
    (nexclash/new_zealand_story_verify.py): the start-up read of the pack and every figure always; the replays and their
    deliberate faults when the 17 start states (nzs_*.sna) are beside the snapshot (a selftest --verify puts them there).
    $NEXCLASH_ASSETS_FROM: a recipe's export the builds and the pack are made from. $NEXCLASH_PACK_PATH: a test build's pack
    path. Result: PASSED with the replays, BUILT without."""
    from . import runchecks, new_zealand_story_backdrops as BD, new_zealand_story_verify as NV
    say('Game      : %s' % name)
    say('Engine    : new_zealand_story (The New Zealand Story, 128K, tape set)')
    tapes, src = list(getattr(a, 'tape', None) or []), os.environ.get('NEXCLASH_ASSETS_FROM')
    IMPORTED.clear()
    BD.IMPORTED.clear()
    try:
        if src:
            say('Assets    : %d read back from the recipe\'s export in %s' % (import_recipe(src), src))
        res = build(z80, tapes, out, name, say)
        pack, made = BD.picture_pack()
    except ValueError as e:
        say('Refused   : %s' % e)
        say('Result    : FAILED')
        return False
    open(os.path.join(out, name + '.nxb'), 'wb').write(pack)
    json.dump({'file': name + '.nxb', 'game_id': BD.GAME_ID, 'fits': BD.FITS, 'codec': BD.CODEC, 'entries': made},
              open(os.path.join(out, name + '_nxb.json'), 'w'), indent=1)
    say('Pack      : %s.nxb  %d bytes, worlds 1-5 (%s bytes), SHA-256 %s, fits %s, codec %s' % (
        name, len(pack), ', '.join(str(m['length']) for m in made), hashlib.sha256(pack).hexdigest(), BD.FITS, BD.CODEC))
    json.dump({'default': os.path.basename(res['sprites']),
               'toggles': {TOGGLES['smooth']: os.path.basename(res['smooth']),
                           TOGGLES['backdrops']: os.path.basename(res['backdrops'])},
               'combined': {'+'.join((TOGGLES['smooth'], TOGGLES['backdrops'])): os.path.basename(res['smooth_backdrops'])}},
              open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    say('Boot      : not simulated (128K tape build; the published builds boot in JNext, games/new_zealand_story.md)')
    if os.environ.get('NEXCLASH_BUILD_ONLY'):   # selftest's rebuild stage: the bytes only
        say('Verify    : not run (NEXCLASH_BUILD_ONLY: a rebuild; the proof runs in the verify stage)')
        say('Result    : BUILT')
        return True
    if src:
        say('Verify    : not run: what the pictures must be is the recipe\'s export, not the rules\'')
        say('Result    : BUILT')
        return True
    ok, states = True, os.path.dirname(os.path.abspath(z80))
    for key in ('backdrops', 'smooth_backdrops'):
        b = NV.Build(MADE[key], key, res[key], pack)
        c = NV.start_up_cases(b, pack)
        bad = [k for k in c if k.endswith('!')]
        good = sum(v for k, v in c.items() if k.endswith(' ok'))
        runchecks.measured(runchecks.RUN, 'start-up read (%s)' % key, good + len(bad), len(bad))
        say('Pack read : %s, on a simulated card: %d checks -> %s' % (key, good + len(bad), 'PASS' if not bad else 'FAILED %s' % bad))
        ok = ok and not bad
        if key == 'backdrops':
            say('Pack time : once, at start-up, before the game runs: %d T at 28 MHz and %d bytes from the card, about %d ms; '
                'nothing is read during play' % (c['T read'], len(pack), round(NV.read_time(c['T read'], pack))))
            caught = NV.start_up_negatives(b, pack)
            runchecks.negatives(runchecks.RUN, caught, 'start-up read negatives')
            for k, v in caught.items():
                say('Negative  : pack read: %s -> %s' % (k, 'DETECTED' if v else 'NOT DETECTED'))
            ok = ok and all(caught.values())
    missing = NV.missing_states(states)
    if missing:
        say('Verify    : not run: %d of the %d start states are not beside the snapshot (%s ..)' % (len(missing), len(NV.STATES), missing[0]))
        say('Result    : %s' % ('BUILT (the pack read and every figure program checked; no gameplay replay in this run)' if ok else 'FAILED'))
        return ok
    for key in ('sprites', 'smooth'):
        n, wrong = NV.figure_cases(NV.Build(MADE[key], key, res[key]), NV.state_path(states, 'n1_s04200'))
        runchecks.measured(runchecks.RUN, 'figures (%s)' % key, n, len(wrong))
        say('Unit      : %s, %d figure cases through the sprite code -> %s' % (key, n, 'PASS' if not wrong else 'FAILED %s' % wrong[:3]))
        ok = ok and not wrong
    C, faults = NV.verify(z80, tapes, res, states, pack, stop=getattr(a, 'quick', None))
    for look, c in C.items():
        seen = ', '.join('%d %s' % (v, k) for k, v in sorted(c.items()) if k not in ('runs', 'frames', 'copies') and not k.endswith('!'))
        runchecks.measured(runchecks.RUN, 'replays: %s' % look, c['runs'], len(faults[look]))
        say('Verify    : %s: %d runs, %d frames, %d screen copies, %s -> %s' % (
            look, c['runs'], c['frames'], c['copies'], seen, 'IDENTICAL' if not faults[look] else 'FAILED %s' % faults[look][:4]))
        ok = ok and not faults[look]
    caught = NV.negatives(z80, tapes, res, states, pack)
    runchecks.negatives(runchecks.RUN, {k: bool(v) for k, v in caught.items()}, 'replay negatives')
    for k, v in caught.items():
        say('Negative  : %s -> %s' % (k, 'DETECTED by %s' % ', '.join(v) if v else 'NOT DETECTED'))
    ok = ok and all(caught.values())
    say('Result    : %s' % ('PASSED (replays from start states, on the simulator; no recording, no hardware proof in this run)' if ok else 'FAILED'))
    return ok


def verify(z80, tapes, nexes, states, pack, stop=None, progress=None):
    """Not a recording's verifier: the replays from the start states in folder states of the finished builds nexes
    ({build: .nex}) and the pack's bytes -> ({look: Counter}, {look: faults}). new_zealand_story_verify.py."""
    from . import new_zealand_story_verify as NV
    return NV.verify(z80, tapes, nexes, states, pack, stop, progress)


def unit_tests(z80, tapes, nexes, states, pack):
    """The replays' deliberate faults -> {fault: the checks that caught it}. new_zealand_story_verify.py."""
    from . import new_zealand_story_verify as NV
    return NV.negatives(z80, tapes, nexes, states, pack)

"""Gauntlet (US Gold, 1986; 48K code, the 128K's AY) engine 'gauntlet'. Additive module: reachable only through
is_gauntlet(). Facts, design, results: games/gauntlet.md.

The game draws blocks and projectile pixels into a hidden copy of the screen and sends it to the
screen with three stack copies. The build changes nothing of the game: before the first copy a hook looks every cell of
the 32 x 20 play window up by its 8 bytes and its attribute and shows a painted tile of the Next's tile layer over it
(asm/gauntlet_hooks.asm); the copies run at 28 MHz and their own time is waited out. "Steady speed" (an option of the
build) runs the game at 28 MHz and shows every update a fixed number of frames after the last.
"""
from . import enginekit, gauntlet_art as art
from . import l2pal
import collections
import hashlib
import json
import os

from . import hooklib, nxb
from .detectors import (
    gauntlet_SIGNATURE as SIGNATURE,
    gauntlet_TITLE_SIG as TITLE_SIG,
    gauntlet_play_view as play_view)

ROM_ORG = 0x2800
ALT_PAGE, WORK, TPAGE, EPAGE, DPAGE = 24, 26, 14, 28, 31
A_, F_, SP_, R_, PC_, T_, IFF_ = 0, 1, 12, 15, 24, 25, 26
CMP = list(hooklib.CMP_R)
STACK = 6                               # bytes below SP a hook writes on the game's stack
T_LINE, LINES = 228, 311                # the 128K's frame
PRE, C1, C2, C3, CL = 0x9CD9, 0x9CE1, 0x9CE9, 0x9CF1, 0x9CFE
LD0, LOAD, LOADED = 0x9203, 0x9247, 0x924A     # the level loader: its first CALL, its CALL of the ROM's loader, after it
TAPE_SITES = {LD0: ('cdffb4', 'e_ld0', 0xC3), LOAD: ('cd6b05', 'e_load', 0xCD)}
REWIND = (0xB494, 'dd21b7b4', 'c921b7b4')    # the "rewind tape to start of side 2, then press space" prompt: a RET in its place
TITLE_SITE = (0xFF12, '210000', 'e_main')       # its LD HL,0 after the front end returns: the two blocks from memory instead
MAIN_AT, B81_AT = 0x8400, 0x73DA        # where the loader puts side A's blocks 0x82 (the main game) and 0x81
MPAGE = 52                              # from here: those two blocks
LPAGE = 40                              # from here: the tape's level blocks, one after another
NBLK = 31
SITES_ORIG = {PRE: ('cdfbb8', 'e_pre'), C1: ('cd3b9d', 'e_c1'), C2: ('cda39d', 'e_c2'), C3: ('cd3b9d', 'e_c3'), CL: ('cdffb4', 'e_cl')}
KIND, WIDE, ROCK = 0x8CB6, 0x8DFB, 0x8EBF
SHOT_SITES = {KIND: ('ddcb0376', 'e_kind'), WIDE: ('f3f97a', 'e_wide'), ROCK: ('f3f97a', 'e_rock')}
SHOTPAGE = 58
ISR = 0xDADA
FRAMES = 0x8497                         # the game's frame counter
ROWS, COLS = 20, 32                     # the play window, in cells
SLOTS = [s for s in range(1, 256) if not 10 <= s < 60]     # usable definition slots (10-59 are the window's map bytes)
L2PAGE = 18                             # Layer 2: bank 9; its last page (lines 160-191) is the panel
PANEL = range(20, 24)                   # the status panel's rows: read from the screen, known by their bytes alone
ANY = 255                               # the attribute a panel cell is stored under
EPAGE4 = 57                             # the cell table's fourth page, at 0xE000 during a tile pass (the hooks have their own stack)
NLOW = 3 * 8192 // 15                   # cell entries in the three pages at 0x6000; the rest from 0xE000


NMAIN = NLOW + 8192 // 15
# Panel cache lines use columns 0x80..0xFF. The 128 unused bytes
# immediately after the bucket heads can hold eight additional entries.
EXTRA_TABLE = 0x1800
EXTRA_ENTRIES = 8


def ent_addr(n):
    """Where cell entry n sits during a tile pass."""
    if n >= NMAIN:
        return EXTRA_TABLE + (n - NMAIN) * ENTRY
    return 0x6000 + n * ENTRY if n < NLOW else 0xE000 + (n - NLOW) * ENTRY


def ent_at(a):
    """(page, offset) of a table address."""
    if EXTRA_TABLE <= a < EXTRA_TABLE + EXTRA_ENTRIES * ENTRY:
        return WORK, a
    return (EPAGE4, a - 0xE000) if a >= 0xE000 else (EPAGE + (a - 0x6000) // 8192, (a - 0x6000) % 8192)


ENTRY = 15                              # bytes a cell entry: next, 8 bytes, attribute, slot, palette << 4, page, number
E_SLOT = 11
CH = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_{|}~'
COLOURS_NAME = 'gauntlet_colours.json'  # the painted map, beside the snapshot (it holds the game's pictures: not in the repo)
T_COPY = {C1: 35796, C2: 10587, C3: 53684}
T_CLEAR = 34357                          # the clear of the hidden copy: its own time, T
FAST = 8.0                              # 28 MHz against 3.5
#          # the three copies' own time, T (they run the same instructions every time)
TAIL_ADDR = 0x5D00                      # BASIC's spare memory: no recording reads or writes 0x5CFC-0x5EFF
STEADY = 3                              # frames an update with the steady-speed option: the original's fastest
_HERE = os.path.dirname(os.path.abspath(__file__))
# Painted scenery: the front end's five painted pages (title, credits, instructions, hero selection, controls) in the
# .nxb picture pack beside the patch (docs/formats/NXB.md), read once by the set-up (asm/gauntlet_hooks.asm "Painted
# scenery") into the Layer 2 banks the front end's hooks show (31 to 46: empty in the .nex, so without the pictures the
# game's own screens show). Entry kind 1, number 1 to 5 (gauntlet_art.PACK_VIEWS), codec PACK_CODEC: 256 x 192 in the
# Layer 2 palette's numbers (the palette stays in the set-up).
PACK_PAGE = 6                               # bank 3's lower page: the reader, the pack's path (INF1 nxb=... 3:1024)
PACK_BANK = PACK_PAGE // 2
PACK_GAME_ID = 'gauntlet-1986'              # nxc-common catalogue/zx-spectrum.json
PACK_FITS = 'gauntlet.front.1'              # what the patch accepts: these five entries in this codec
PACK_CODEC = 'nxc.layer2-256x192-zx0@1'
PACK_SYSTEM = 'spectrum-next'
PACK_TOGGLE = 'Painted scenery'
PACK_KIND = 1                               # the patch's own painted screens
FRONT_BANKS = range(31, 47)                 # 31: the hero selection's centre and pointers; 32 to 46: the five pages
SETUP_PALETTES = {'layer2-palette': ('pal2', 512), 'tile-palette': ('pal9', 512), 'shot-palette': ('shotpal', 96)}
IMPORTED = {}                               # a recipe's export read back (import_recipe): the builds and the pack take it


def load_profile():
    return enginekit.load_profile('gauntlet')


def tape_sets():
    """The tapes the build accepts (profile tape_sets): [[md5 of the levels' side], ...]."""
    return [s['md5'] for s in load_profile()['tape_sets']]


def level_blocks(ts):
    """The 31 level blocks of a tape set's last file, in tape order: the first with flag 0x80, the rest 0xC0, each ending
    in its 0xFF mark and its checksum byte. ValueError when it does not hold them."""
    bl = [b for b in ts.blocks[-1] if b[0] in (0x80, 0xC0) and len(b) <= 0x1101]
    if len(bl) != NBLK or bl[0][0] != 0x80 or any(b[0] != 0xC0 for b in bl[1:]) or any(b[-2] != 0xFF for b in bl):
        raise ValueError('the tape does not hold the %d level blocks expected' % NBLK)
    return [bytes(b[1:]) for b in bl]          # as the ROM's loader stores them: the data and the checksum byte


def main_blocks(ts):
    """Side A's two blocks the loader takes after the front end: (flag 0x81's 2,881 bytes, flag 0x82's 30,583: the main
    game), or None when the set is the levels' side alone."""
    if len(ts.blocks) < 2:
        return None
    b81 = [b for b in ts.blocks[0] if b[0] == 0x81]
    b82 = [b for b in ts.blocks[0] if b[0] == 0x82]
    if len(b81) != 1 or len(b82) != 1 or len(b81[0]) != 2883 or len(b82[0]) != 30585:
        raise ValueError('side A does not hold the two blocks expected after the front end')
    return bytes(b81[0][1:-1]), bytes(b82[0][1:-1])


def load_colours(z80=None, path=None):
    """The painted map (the painting folder's sheet2colours.py): colours, and for each cell (8 bytes, attribute) its 64
    painted pixels. None when there is none beside the snapshot."""
    p = path or (os.path.join(os.path.dirname(os.path.abspath(str(z80))), COLOURS_NAME) if z80 else None)
    return json.load(open(p)) if p and os.path.exists(p) else None


def cell_keys(cell, attr):
    """The hook's chain number for a cell's 8 bytes and its attribute; None for a cell whose two sums are zero (a
    blank cell is one: it is never looked up)."""
    b = c = 0
    for v in cell:
        b ^= v
        b = ((b << 1) | (b >> 7)) & 255
        c = (c + v) & 255
    if not b and not c:
        return None
    return (b ^ attr) | (c & 3) << 8


def rgb9(c):
    r, g, b = c
    return (r * 7 + 127) // 255 << 6 | (g * 7 + 127) // 255 << 3 | (b * 7 + 127) // 255


def palette_lines(cmap):
    """The cells grouped into palette lines of at most 15 colours -> ([characters of each line], {pixels: line})."""
    sets = sorted({frozenset(px) for _, at, px in cmap['cells'] if at != ANY}, key=lambda s: (-len(s), sorted(s)))
    lines, line_of = [], {}
    for s in sets:
        for li, ln in enumerate(lines):
            if len(set(ln) | s) <= 15:
                ln += sorted(s - set(ln))
                line_of[s] = li
                break
        else:
            if len(lines) == 16:
                raise ValueError('the painted cells need more than 16 palette lines')
            lines.append(sorted(s))
            line_of[s] = len(lines) - 1
    return lines, line_of


def colour_tables(cmap, syms):
    """-> (chain heads for the state page, {page: 8K} of the cell table and the definitions, palette of 256 9-bit colours,
    {(cell bytes, attribute): (palette << 4, the definition's 32 bytes)} for the verifier)."""
    lines, line_of = palette_lines(cmap)
    pal = [0] * 256
    for li, ln in enumerate(lines):
        for k, ch in enumerate(ln):
            pal[li * 16 + 1 + k] = rgb9(cmap['colours'][CH.index(ch)])
    heads = bytearray(2048)
    table = bytearray((NMAIN + EXTRA_ENTRIES) * ENTRY)                 # entry n at n * ENTRY here; split over the pages below
    defs = bytearray()
    panel, panel_at = bytearray(), []
    nd = 0
    want = {}
    n = 0
    for hx, attr, px in cmap['cells']:
        cell = bytes.fromhex(hx)
        k = cell_keys(cell, attr)
        if k is None:
            continue
        if n >= NMAIN + EXTRA_ENTRIES:
            raise ValueError('too many painted cells for the cell table')
        if attr == ANY:                 # a panel cell: 64 pixels of Layer 2 (colour number + 1; 0 is the transparent one)
            at = n * ENTRY
            table[at:at + 2] = heads[2 * k:2 * k + 2]
            table[at + 2:at + 10] = cell
            table[at + 10], table[at + 11], table[at + 12] = attr, 0, 0
            table[at + 13], table[at + 14] = 0xFF, len(panel) // 64       # (the page is filled in below)
            heads[2 * k:2 * k + 2] = ent_addr(n).to_bytes(2, 'little')
            blk = bytes(1 + CH.index(ch) for ch in px)
            panel_at.append(at + 13)
            want[(cell, attr)] = blk
            panel += blk
            n += 1
            continue
        li = line_of[frozenset(px)]
        d = bytearray(32)
        for i, ch in enumerate(px):
            idx = 1 + lines[li].index(ch)
            d[i >> 1] |= idx << 4 if not i & 1 else idx
        at = n * ENTRY
        table[at:at + 2] = heads[2 * k:2 * k + 2]
        table[at + 2:at + 10] = cell
        table[at + 10], table[at + 11], table[at + 12] = attr, 0, li << 4
        table[at + 13], table[at + 14] = DPAGE + nd // 256, nd % 256
        heads[2 * k:2 * k + 2] = ent_addr(n).to_bytes(2, 'little')
        defs += d
        want[(cell, attr)] = (li << 4, bytes(d))
        n += 1
        nd += 1
    ndp = (len(defs) + 8191) // 8192
    if len(panel) > 8192:
        raise ValueError('too many painted panel cells for one page')
    for at in panel_at:
        table[at] = 59 if DPAGE + ndp >= LPAGE else DPAGE + ndp
    low = bytes(table[:NLOW * ENTRY]).ljust(3 * 8192, b'\0')
    pages = {EPAGE + i: low[i * 8192:(i + 1) * 8192] for i in range(3)}
    pages[EPAGE4] = bytes(table[NLOW * ENTRY:NMAIN * ENTRY]).ljust(8192, b'\0')
    for i in range(ndp):
        pages[DPAGE + i] = bytes(defs[i * 8192:(i + 1) * 8192]).ljust(8192, b'\0')
    if panel:
        pages[59 if DPAGE + ndp >= LPAGE else DPAGE + ndp] = bytes(panel).ljust(8192, b'\0')
    pal2 = [0x1C7] + [rgb9(c) for c in cmap['colours']]          # colour 0: the transparent magenta (0xE3)
    pal2 = l2pal.fix(pal2, '9bit', keep=(0,))                 # opaque 0xE3 -> 0xE7 (a Next shows it see-through)
    heads.extend(table[NMAIN * ENTRY:n * ENTRY])
    return bytes(heads), pages, pal, want, pal2 + [0] * (256 - len(pal2))


class Patch:
    name = 'Gauntlet: every cell of the play window a painted tile of the tile layer (alt ROM hooks, the game unchanged)'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000
    tail_addr = TAIL_ADDR

    def __init__(self, z80=None, mem=None, colours=None, rom=None, steady=0, times=None, blocks=None, main=None,
                 painted=False, pack_path=None):
        """painted: Painted scenery's line on (pk_on in the pack page: the set-up reads the front end's pages from the
        pack). pack_path: a test build's pack path, written into the reader's page (a release build leaves it to the
        loader). Both only for a build from the title."""
        self.prof = load_profile()
        h = self.prof['hooks']
        self.syms = sy = {k: int(v, 16) for k, v in h['syms'].items()}
        self.z80, self.colours, self.steady, self.blocks = z80, colours, steady, blocks
        self.painted, self.pack_path = painted, pack_path
        self.pictures = {}
        if mem is None and z80 is not None:
            from skoolkit.snapshot import Snapshot
            mem = play_view(Snapshot.get(str(z80)))
        self.title = mem is not None and mem[TITLE_SIG[0]:TITLE_SIG[0] + len(TITLE_SIG[1])] == TITLE_SIG[1]
        self.main = main
        if self.title:
            if not (blocks and main):
                raise ValueError('this snapshot is the tape\'s front end: the build needs both sides of the tape (--tape SIDE_A --tape SIDE_B)')
        elif mem is None or mem[SIGNATURE[0]:SIGNATURE[0] + len(SIGNATURE[1])] != SIGNATURE[1]:
            raise ValueError('not the supported Gauntlet: the screen copies are not where they are expected')
        rc = bytearray(bytes.fromhex(h['rom']) if rom is None else rom)
        if rom is None:
            tm = dict(T_COPY if times is None else times)
            if not steady:              # the clear runs at 28 MHz with no wait: the time it saves is waited out here
                tm[C1] += int(T_CLEAR * (1 - 1 / FAST))
            for site, sym in ((C1, 'T_C1'), (C2, 'T_C2'), (C3, 'T_C3')):
                o = sy[sym] - ROM_ORG
                rc[o:o + 2] = hooklib.lines16(tm[site], T_LINE).to_bytes(2, 'little')
        lpages = {}
        if blocks:                      # the level blocks, one after another from LPAGE; a block may run into the next page
            blob = b''.join(blocks)
            at = 0
            for i, b in enumerate(blocks):
                o = sy['BLKT'] - ROM_ORG + 5 * i
                if rom is None:
                    rc[o:o + 5] = bytes((LPAGE + at // 8192,)) + (0x4000 + at % 8192).to_bytes(2, 'little') + len(b).to_bytes(2, 'little')
                at += len(b)
            for i in range((len(blob) + 8191) // 8192):
                lpages[LPAGE + i] = blob[i * 8192:(i + 1) * 8192].ljust(8192, b'\0')
        self.rom_code = bytes(rc)
        self.regblock = ROM_ORG + len(rc)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        page = bytearray(rom48()[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(rc)] = rc
        self.page = bytes(page)
        work = bytearray(8192)
        work[sy['V_STEADY']] = steady
        self.want = {}
        self.planes = {}
        pal = [0] * 256
        pal2 = [0x1C7] + [0] * 255
        if colours:
            font = main[0][0x77B0-B81_AT:] if self.title else mem[0x77B0:0x7B00]
            tiles = main[1][0xD080-MAIN_AT:] if self.title else mem[0xE000:]
            self.colours = art.play_colours(colours, font, tiles)
            heads, self.planes, pal, self.want, pal2 = colour_tables(self.colours, sy)
            work[sy['BKT']:sy['BKT'] + len(heads)] = heads
        self.planes.update(lpages)
        self.planes[SHOTPAGE] = bytes(8192)
        materials = art.shot_styles().ljust(16384, b"\0")
        self.planes[60], self.planes[61] = materials[:8192], materials[8192:]
        self.work = bytes(work)
        self.palette = pal
        st = bytearray(bytes.fromhex(h['setup']))
        o = sy['pal9'] - 0xD000
        for i, c in enumerate(pal):
            st[o + 2 * i], st[o + 2 * i + 1] = c >> 1, c & 1
        front = {}
        if self.title and colours:      # the front end's painted pages: in the pack (Painted scenery), their banks empty
            folder = os.path.join(os.path.dirname(str(z80)), 'gauntlet_front') if z80 else None
            self.pictures = art.pack_pictures(art.front_rasters(mem, pal2, len(colours['colours'])+1, folder))
            if 'pictures' in IMPORTED:
                self.pictures = dict(IMPORTED['pictures'])
            front = {b: bytes(16384) for b in FRONT_BANKS}
            start = sy['front_setup'] - 0xD000          # its two NEXTREGs -> CALL front_pack (the pack read, Layer 2 on)
            st[start:start + 8] = b'\xCD' + sy['front_pack'].to_bytes(2, 'little') + bytes(5)
            st += bytes.fromhex(h['tsetup'])
        o = sy['pal2'] - 0xD000
        for i, c in enumerate(pal2):
            st[o + 2 * i], st[o + 2 * i + 1] = c >> 1, c & 1
        o = sy['shotpal'] - 0xD000
        for line in art.SHOT_COLOURS:
            for colour in line:
                value = rgb9(bytes.fromhex(colour))
                st[o:o + 2] = bytes((value >> 1, value & 1))
                o += 2
        o = sy['pbuf'] - 0xD000
        st[o:o + 256] = mem[0x5B00:0x5C00]
        if steady:
            st[sy['speed'] - 0xD000 + 3] = 3
        if self.title and colours:      # a recipe's palettes read back (IMPORTED): the build takes them as they are
            for key, (sym, n) in SETUP_PALETTES.items():
                if key in IMPORTED:
                    if len(IMPORTED[key]) != n:
                        raise ValueError('%s: %d bytes, the palette %d' % (key, len(IMPORTED[key]), n))
                    st[sy[sym] - 0xD000:sy[sym] - 0xD000 + n] = IMPORTED[key]
        o = sy['pal2'] - 0xD000
        self.palette2 = [st[o + 2 * i] << 1 | (st[o + 2 * i + 1] & 1) for i in range(256)]
        self.stub_extra = bytes(st)
        self.sites = [(a, bytes.fromhex(old), b'\xCD' + sy[sym].to_bytes(2, 'little')) for a, (old, sym) in SITES_ORIG.items()
                      if not (steady and a == CL)]
        for site, (old, sym) in SHOT_SITES.items():
            self.sites.append((site, bytes.fromhex(old), b'\xC3' + sy[sym].to_bytes(2, 'little') + bytes(len(old) // 2 - 3)))
        if blocks:
            self.sites += [(a, bytes.fromhex(old), bytes((op,)) + sy[sym].to_bytes(2, 'little')) for a, (old, sym, op) in TAPE_SITES.items()]
            self.sites.append((REWIND[0], bytes.fromhex(REWIND[1]), bytes.fromhex(REWIND[2])))
        self.game_sites = list(self.sites)
        if self.title:                  # the main game is not in memory yet: its CALLs go into the block the hand-over copies
            img = bytearray(main[1])
            for a, old, new in self.game_sites:
                o = a - MAIN_AT
                if bytes(img[o:o + len(old)]) != old:
                    raise ValueError('unexpected code in the tape\'s main game at 0x%04X' % a)
                img[o:o + len(new)] = new
            self.image = bytes(img)
            pieces = [(MPAGE, 0x4000, B81_AT, main[0])]
            for k in range(0, len(img), 8192):
                pieces.append((MPAGE + 1 + k // 8192, 0x4000, MAIN_AT + k, bytes(img[k:k + 8192])))
            rc2 = bytearray(self.rom_code)
            for i, (pg, src, dst, data) in enumerate(pieces):
                o = sy['MAINT'] - ROM_ORG + 7 * i
                if rom is None:
                    rc2[o:o + 7] = bytes((pg,)) + src.to_bytes(2, 'little') + dst.to_bytes(2, 'little') + len(data).to_bytes(2, 'little')
                self.planes[pg] = data.ljust(8192, b'\0')
            self.rom_code = bytes(rc2)
            page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(rc2)] = rc2
            self.page = bytes(page)
            self.sites = [(TITLE_SITE[0], bytes.fromhex(TITLE_SITE[1]), b'\xC3' + sy[TITLE_SITE[2]].to_bytes(2, 'little'))]
        self.extra_banks = {12: self.page + bytes(8192), 13: self.work + bytes(8192)}
        if front:
            for a, orig, symbol, op in (
                (0xCE3E, '210040', 'front_clear', 0xC3),
                (0xC83C, '111800', 'front_text_start', 0xC3),
                (0xC859, '3a05c9', 'front_text_done', 0xCD),
                (0xC2FB, 'cdc9c5', 'front_players', 0xCD),
                (0xC41E, 'cd21c7', 'front_heroes', 0xCD),
                (0xC4DA, 'cd21c7', 'front_heroes', 0xCD),
                (0xC79C, 'cd4ecc', 'front_pointer', 0xCD),
                (0xC7BB, 'dd21fbc8', 'front_unpoint', 0xC3),
                (0xC44F, 'cd42c6', 'front_second', 0xCD),
            ):
                self.sites.append((a, bytes.fromhex(orig), (bytes([op])+sy[symbol].to_bytes(2,'little')).ljust(len(orig)//2, b'\0')))
        self.extra_banks.update(front)
        for pg, data in self.planes.items():
            cur = self.extra_banks.get(pg // 2, bytes(16384))
            o = (pg & 1) * 8192
            self.extra_banks[pg // 2] = cur[:o] + data + cur[o + 8192:]
        if front:                       # the pack page in bank 3's lower half, the snapshot's upper half kept
            b3 = bytes(16384)
            if z80 is not None:
                from .z80tonex import Z80Snapshot
                b3 = bytes(Z80Snapshot(str(z80)).banks[PACK_BANK])
            if any(b3[:8192]):
                raise ValueError('bank %d\'s lower page is not empty in the snapshot: the pack page goes there' % PACK_BANK)
            self.extra_banks[PACK_BANK] = bytes(self.pack_page()) + b3[8192:]

    def pack_page(self):
        """The reader's page (PACK_PAGE): the shared reader with this build's pack IDs, pk_on = Painted scenery's line,
        a test build's pack path."""
        page = nxb.reader_page(bytes.fromhex(self.prof['hooks']['pack']), self.syms, 0xE000,
                               (PACK_GAME_ID, PACK_FITS, PACK_CODEC), self.pack_path)
        page[self.syms['pk_on'] - 0xE000] = 1 if self.painted else 0
        return page

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('the Gauntlet patch expects the 128K snapshot')
        for a, old, new in self.sites:
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else snap.port7ffd & 7
            b = bytearray(snap.banks[bank])
            o = a & 0x3FFF
            if bytes(b[o:o + len(old)]) != old:
                raise ValueError('unexpected code at 0x%04X (%s, expected %s)' % (a, bytes(b[o:o + len(old)]).hex(), old.hex()))
            b[o:o + len(new)] = new
            snap.banks[bank] = bytes(b)


# ---------------------------------------------------------------------------------------------
# The Next side, as a hook sees it
# ---------------------------------------------------------------------------------------------

class State:
    """What stays between hooks: the state page, the tile layer's page, the cell table (its slot bytes change)."""
    def __init__(self, patch):
        self.work = bytearray(patch.work)
        self.tpage = bytearray(b'\xAA' * 8192)      # (bank 7 as the 128K left it: anything)
        self.table = {pg: bytearray(patch.planes.get(pg, bytes(8192))) for pg in (EPAGE, EPAGE + 1, EPAGE + 2, EPAGE4)}
        self.table[WORK] = self.work
        self.l2 = bytearray(b'\x55' * 8192)        # Layer 2's last page (lines 160-191), as anything left it
        self.l2x = bytearray(8192)                  # (its other pages: only cleared)
        self.shadow = bytearray(patch.planes[SHOTPAGE])
        self.attrs = [[0] * 5 for _ in range(128)]
        self.sprite_select = 0
        self.pattern = bytearray(16384)
        self.t = collections.Counter()
        self.line = 0.0
        self.t_in = 0.0


class View:
    """64K as the hooks see it: the alt ROM image, the state page at slot 0, the tile layer's page or a definitions page
    at slot 2, the cell table at slots 3-5, the game's memory."""
    def __init__(self, mem, rom, st, planes):
        self.mem, self.rom, self.st, self.planes = mem, rom, st, planes
        self.model = None

    def __len__(self):
        return 65536

    def _page(self, a):
        nr = self.model.nr
        if a < 0x2000:
            return ('work', None) if nr.get(0x50, 255) == WORK else ('rom', None)
        if a < 0x4000:
            return 'rom', None
        if a < 0x6000:
            p = nr.get(0x52, 10)
            if p == SHOTPAGE:
                return 'shadow', None
            return ('mem', None) if p == 10 else ('tile', None) if p == TPAGE else ('l2', p) if L2PAGE <= p < L2PAGE + 6 else ('def', p)
        if a < 0xC000:
            reg = 0x53 + (a - 0x6000) // 0x2000
            p = nr.get(reg, (11, 4, 5)[reg - 0x53])
            return ('table', p) if EPAGE <= p < EPAGE + 3 else ('def', p) if p in self.planes else ('mem', None)
        if a < 0xE000 and nr.get(0x56) == SHOTPAGE:
            return 'shadow', None
        if a >= 0xE000 and nr.get(0x57, 1) == EPAGE4:
            return 'table', EPAGE4
        return 'mem', None

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        kind, p = self._page(a)
        if kind == 'mem':
            return self.mem[a]
        if kind == 'shadow':
            return self.st.shadow[a & 8191]
        if kind == 'rom':
            return self.rom[a]
        if kind == 'work':
            return self.st.work[a]
        if kind == 'tile':
            return self.st.tpage[a - 0x4000]
        if kind == 'def':
            return self.planes[p][a & 0x1FFF]
        if kind == 'l2':
            return (self.st.l2 if p == L2PAGE + 5 else self.st.l2x)[a - 0x4000]
        return self.st.table[p][a & 0x1FFF]

    def __setitem__(self, a, v):
        kind, p = self._page(a)
        if kind == 'mem':
            self.mem[a] = v
        elif kind == 'shadow':
            self.st.shadow[a & 8191] = v
        elif kind == 'work':
            self.st.work[a] = v
        elif kind == 'tile':
            self.st.tpage[a - 0x4000] = v
        elif kind == 'table':
            self.st.table[p][a & 0x1FFF] = v
        elif kind == 'l2':
            (self.st.l2 if p == L2PAGE + 5 else self.st.l2x)[a - 0x4000] = v
        elif kind == 'def':
            self.model.c['write to a definitions page!'] += 1


class Model(hooklib.NextModel):
    def __init__(self, sim, st, speed=0):
        super().__init__(sim, speed, t_line=T_LINE, lines=LINES)
        self.attrs, self.pattern = st.attrs, st.pattern
        self.nr[0x34] = st.sprite_select
        self.real = st.line


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def run_hook(patch, st, rom, mem, regs, site, stop, sp_stop, limit=6000000, on_halt=None, plain=False, speed=None):
    """Run the patched code from `site` on a copy of the game's memory until PC = stop with SP = sp_stop and the ROM back
    at slot 0. on_halt(memory): called at every HALT the hook runs (a unit case's interrupt). -> (registers, copy, model)."""
    from . import simpool
    m2 = bytearray(mem)
    for a, old, new in patch.sites:
        m2[a:a + len(new)] = new
    v = View(m2, rom, st, patch.planes)
    s = simpool.machine(_rw(), v, list(regs), 'gauntlet-hook')
    model = Model(s, st, speed=(3 if patch.steady else 0) if speed is None else speed)   # speed: the caller's NR 7
    v.model = model
    R = s.registers
    R[PC_] = site
    n = 0
    while True:
        op = v[R[PC_]]
        if op == 0x76 and on_halt:
            on_halt(m2)
            R[PC_] = (R[PC_] + 1) & 0xFFFF
        else:
            s.opcodes[op]()
        n += 1
        if plain and model.nr.get(0x50, 255) != 255:
            model.c['the state page mapped with interrupts on!'] += 1
        if R[PC_] == stop and R[SP_] == sp_stop and model.nr.get(0x50, 255) == 255:
            break
        if n > limit:
            raise AssertionError('hook at %04X did not end (PC %04X)' % (site, R[PC_]))
    st.t[site] += model.now() - st.line
    st.t_in = st.line
    st.line = model.now()
    st.sprite_select = model.nr[0x34]
    model.n = n
    for a, old, new in patch.sites:
        if site != TITLE_SITE[0] or not MAIN_AT <= a < MAIN_AT + len(patch.image):
            m2[a:a + len(old)] = old
    return list(R), m2, model


def run_orig(rom, mem, regs, stop, sp=None, limit=6000000):
    from . import simpool
    m2 = bytearray(rom[:0x4000]) + bytearray(mem[0x4000:])
    s = simpool.machine(_rw(), m2, list(regs), 'gauntlet-orig')
    R = s.registers
    n = 0
    while True:
        s.opcodes[m2[R[PC_]]]()
        n += 1
        if R[PC_] == stop and (sp is None or R[SP_] == sp):
            break
        if n > limit:
            raise AssertionError('original from %04X did not reach %04X' % (regs[PC_], stop))
    return list(R), m2


def _group(ds):
    out = collections.defaultdict(list)
    for d, n in ds:
        out[n // 64 * 64].append(d)
    return out


def cell_at(mem, base, row, col):
    """(the cell's 8 bytes, its attribute) from a screen-shaped area at `base` (0x4000 the screen, 0xC000 the copy)."""
    o = base + ((row & 0x18) << 8 | (row & 7) << 5 | col)
    return bytes(mem[o + (k << 8)] for k in range(8)), mem[base + 0x1800 + row * 32 + col]


def want_layer(patch, mem):
    """What the tile layer must show for a state: the painted tile of each window cell of the hidden copy."""
    out = {}
    for row in range(ROWS):
        for col in range(COLS):
            w = patch.want.get(cell_at(mem, 0xC000, row, col))
            if w:
                out[(row, col)] = w
    return out


def original_shot(rom, mem, regs, rock):
    """Run the unmodified plotter over blank cells. Its bitmap writes are the reference mask."""
    wide = regs[PC_] == WIDE
    address = regs[4] * 256 + regs[5]
    col = address & 31
    row = ((address >> 8) & 24) + ((address & 255) >> 5)
    size = 2 if wide else 1
    cells = [(row + dy, col + dx) for dy in range(size) for dx in range(size)]
    blank = bytearray(mem)
    for y, x in cells:
        offset = 0xC000 + ((y & 24) << 8) + ((y & 7) << 5) + x
        blank[offset:offset + 2048:256] = bytes(8)
    _, result = run_orig(rom, blank, regs, 0x8EB4 if wide else 0x8EE8)
    mask = bytearray(256)
    for y, x in cells:
        lines, _ = cell_at(result, 0xC000, y, x)
        for k, v in enumerate(lines):
            start = ((y - row) * 8 + k) * 16 + (x - col) * 8
            mask[start:start + 8] = bytes((v >> bit) & 1 for bit in range(7, -1, -1))
    owner = regs[8] * 256 + regs[9]
    colour = mem[0xFFFF] if owner == 0x8430 else mem[0xFFFE] if owner == 0x8450 else 4 + int(rock)
    source = regs[6] * 256 + regs[7]
    direction = ((source >> 5) & 3) + ((source >> 8) & 1) * 4
    ink = art.shot_paint(colour, direction, compact=colour == 5, impact=mem[owner + 2] == 0x20)
    return (col * 8, row * 8, colour, bytes(i * bit for i, bit in zip(ink, mask))), cells


def shot_sprites(st):
    out = []
    for x, y, flags, pat, ext in st.attrs:
        if pat & 128:
            start = (pat & 63) * 256
            out.append((x + ((flags & 1) << 8) - 32, y - 32, flags >> 4,
                        bytes(st.pattern[start:start + 256])))
    return out


def want_panel(patch, mem):
    """Layer 2's last page for a state: each panel cell of the screen (known by its bytes alone) as its 64 painted
    pixels, any other cell clear."""
    out = bytearray(8192)
    n = 0
    for row in PANEL:
        for col in range(COLS):
            cell, at = cell_at(mem, 0x4000, row, col)
            blk = patch.want.get((cell, ANY))
            cursor = row == 20 and any(mem[actor+14] and mem[actor+25] < 3 and col == x+mem[actor+25]
                                       for actor,x in ((0x8420,6),(0x8440,23)))
            if blk and not cursor and (col >= 16 or at & 7 != at >> 3 & 7):     # (ink = paper: the game hides the cell; the logo's half is shown steady)
                n += 1
                for k in range(8):
                    o = ((row - 20) * 8 + k) * 256 + col * 8
                    out[o:o + 8] = blk[k * 8:k * 8 + 8]
    return bytes(out), n


def layer(st):
    """{(row, col): (palette << 4, definition bytes)} of the window's cells the tile layer shows something for."""
    out = {}
    for row in range(ROWS):
        for col in range(COLS):
            e = ((row + 4) * 40 + col + 4) * 2
            slot, attr = st.tpage[e], st.tpage[e + 1]
            if slot:
                out[(row, col)] = (attr, bytes(st.tpage[slot * 32:slot * 32 + 32]))
    return out


def flat(m):
    return b''.join(bytes(p) for p in m.memory)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, timing=False, on_show=None, every=4):
    """Replay the original (PLAYBOOK 6). At each of the four sites the patched code runs on a copy of the state, the Next
    side carried from site to site, and must leave every register (R too) and all the game's memory as the original
    does. After the first copy's hook the tile layer must show, for every cell of the window, the painted tile of that
    cell of the hidden copy (an independent lookup of the painted map) or nothing; every `every`th frame the layer is
    checked against the visible screen's cells. -> (Counter, examples, states)."""
    from . import rzx as RZ
    from .nextboot import alt_image
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    kept = collections.Counter()
    rom = bytes(alt_image(patch))
    st = State(patch)
    sy = patch.syms
    box = {'t': collections.defaultdict(set), 'orig_t': 0, 'upd': 0, 'tcl': set()}

    def fail(key, detail):
        c[key + '!'] += 1
        if len(ex[key]) < 5:
            ex[key].append(detail)

    def same(name, Ro, mo, Rp, mp, sp):
        bad = [(i, Ro[i], Rp[i]) for i in CMP if Ro[i] != Rp[i]]
        if bad:
            fail('registers after %s' % name, bad)
        if mp[0x4000:sp - STACK] != mo[0x4000:sp - STACK] or mp[sp:] != mo[sp:]:
            fail('%s writes game memory' % name, [hex(a) for a in range(0x4000, 65536) if mp[a] != mo[a] and not sp - STACK <= a < sp][:8])

    draws = []
    backgrounds = {}
    after_plot = {}

    def on(pc, sim):
        if box.get('dead'):
            return
        try:
            on_(pc, sim)
        except AssertionError as e:
            box['dead'] = True
            fail('a hook does not end', str(e))

    def on_(pc, sim):
        m, R = sim.memory, sim.registers
        if pc == ISR:
            c['frames seen'] += 1
            if box.get('shot screen'):
                c['interrupts with shots checked'] += 1
                for cell, finished in box['shot screen'].items():
                    if cell_at(m, 0x4000, *cell) != finished:
                        fail('visible shot cell changed before the sprite commit', (c['frames seen'], cell))
                        break
            if c['frames seen'] % every or not box.get('shown'):
                return
            c['frames checked'] += 1
            scr = m.memory[1]
            got = layer(st)
            for (row, col), (attr, d) in got.items():
                o = (row & 0x18) << 8 | (row & 7) << 5 | col
                key = (bytes(scr[o + (k << 8)] for k in range(8)), scr[0x1800 + row * 32 + col])
                clean, composite = box.get('under shots', {}).get((row, col), (key, key))
                if patch.want.get(clean if key == composite else key) != (attr, d):
                    c['frames a tile is not the screen cell\'s'] += 1
                    if len(ex['frames a tile is not its screen cell\'s']) < 5:
                        ex['frames a tile is not its screen cell\'s'].append((c['frames seen'], row, col))
                    break
            return
        if pc in (0x8EB4, 0x8EE8):
            for cell in box.pop('plot cells', ()):
                after_plot[cell] = cell_at(m, 0xC000, *cell)
            return
        regs = list(R)
        mem = bytearray(flat(m))
        if bytes(mem[SIGNATURE[0]:SIGNATURE[0] + len(SIGNATURE[1])]) != SIGNATURE[1]:
            return
        sp = regs[SP_]
        if collect and kept[pc] < collect:
            kept[pc] += 1
            states.append((pc, bytes(mem), tuple(regs), bytes(st.work)))
        if pc == LOAD:                  # the game asks the tape for a block: the hook's bytes, checked when the tape's arrive
            c['blocks asked for'] += 1
            Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, LOADED, sp)
            box['load'] = bytes(mp[0xC000:0xD011])
            box['blkn'] = st.work[sy['V_BLKN']]
            other = [a for a in range(0x4000, 0xC000) if mp[a] != mem[a]][:4] + [a for a in range(0xD011, sp - STACK) if mp[a] != mem[a]][:4]
            if other:
                fail('the load writes outside the block\'s place', [hex(a) for a in other])
            end = max((i for i in range(0x1001) if box['load'][i]), default=0)      # the game's own test (0x924A): the last byte
            if box['load'][end] != 0xFF and box['load'][end - 1] != 0xFF:           # that is not 0 is the 0xFF mark, or the one before it is
                fail('a block the game would not accept', box['blkn'])
            if any(model.nr.get(r, d) != d for r, d in ((0x52, 10), (0x53, 11))) or regs[IFF_]:
                fail('the load leaves a page mapped, or runs with interrupts on', box['blkn'])
            return
        if pc == LOADED:                # the recording's own tape load has finished: the same bytes
            if box.get('load') is not None:
                c['blocks compared with the tape\'s load'] += 1
                if bytes(mem[0xC000:0xD011]) != box['load']:
                    fail('the block is not what the tape loaded', box['blkn'])
                box['load'] = None
            return
        if pc in SHOT_SITES:
            end = pc + (4 if pc == KIND else 3)
            target_sp = sp if pc == KIND else regs[6] * 256 + regs[7]
            Ro, mo = run_orig(rom, mem, regs, end, target_sp)
            Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, end, target_sp)
            same('shot site %04X' % pc, Ro, mo, Rp, mp, sp)
            if model.nr.get(0x52, 10) != 10 or model.nr[7] != (3 if patch.steady else 0):
                fail('shot capture did not restore the machine', hex(pc))
            box['uh'] = box.get('uh', 0) + st.line - st.t_in
            box['uo'] = box.get('uo', 0) + Ro[T_] - regs[T_]
            box['orig_t'] += Ro[T_] - regs[T_]
            if pc == KIND:
                box['rock'] = bool(mem[regs[8] * 256 + regs[9] + 3] & 64)
            else:
                shot, cells = original_shot(rom, mem, regs, box.get('rock', False))
                draws.append(shot)
                c['compact rock plots' if pc == ROCK else 'wide plots'] += 1
                box['plot cells'] = cells
                for cell in cells:
                    backgrounds.setdefault(cell, cell_at(mem, 0xC000, *cell))
            return
        if pc == CL:
            if patch.steady:
                return
            c['clears'] += 1
            Ro, mo = run_orig(rom, mem, regs, pc + 3, sp)
            Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, pc + 3, sp, plain=True)
            same('the clear', Ro, mo, Rp, mp, sp)
            box['tcl'].add(Ro[T_] - regs[T_])
            box['orig_t'] += Ro[T_] - regs[T_]
            box['uh'] = box.get('uh', 0) + (st.line - st.t_in)
            box['uo'] = box.get('uo', 0) + Ro[T_] - regs[T_]
            if model.nr[7] & 3:
                fail('the clear leaves its speed', model.nr[7])
            return
        if pc == PRE:
            c['updates'] += 1
            Ro, mo = run_orig(rom, mem, regs, 0xB8FB)
            if patch.steady:            # the wait runs the game's handler: here each HALT counts a frame, R is not compared
                def tick(m_):
                    c['frames waited (steady speed)'] += 1
                    m_[FRAMES] = (m_[FRAMES] + 1) & 255
                Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, 0xB8FB, (sp - 2) & 0xFFFF, on_halt=tick)
                mo[FRAMES] = mp[FRAMES]
                Rp[R_] = Ro[R_]
            else:
                Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, 0xB8FB, (sp - 2) & 0xFFFF)
            same('the wait before the copies', Ro, mo, Rp, mp, (sp - 2) & 0xFFFF)
            return
        if regs[IFF_]:
            fail('interrupts on at a copy', hex(pc))
        Ro, mo = run_orig(rom, mem, regs, pc + 3, sp)
        Rp, mp, model = run_hook(patch, st, rom, mem, regs, pc, pc + 3, sp)
        same('the copy at %04X' % pc, Ro, mo, Rp, mp, sp)
        t = Ro[T_] - regs[T_]
        box['t'][pc].add(t)
        box['orig_t'] += t
        if model.nr[7] & 3 != (3 if patch.steady else 0):
            fail('a copy leaves its speed', model.nr[7])
        if pc == C1:
            box['on'] = box.get('on') or (model.nr.get(0x6B) == 0x81)
            if not box['on']:
                fail('the tile layer is not switched on by the first pass', model.nr.get(0x6B))
        if any(model.nr.get(r, d) != d for r, d in ((0x52, 10), (0x53, 11), (0x54, 4), (0x55, 5))):
            fail('a copy leaves a page mapped', {hex(r): model.nr.get(r) for r in (0x52, 0x53, 0x54, 0x55)})
        bad = {k: v for k, v in model.c.items() if k.endswith('!')}
        if bad:
            fail('a write where none may be', bad)
        box['uh'] = box.get('uh', 0) + (st.line - st.t_in)
        box['uo'] = box.get('uo', 0) + t
        if pc == C3:
            d = int(box.pop('uh') - box.pop('uo'))
            c['most T an update\'s copies take over the original'] = max(c['most T an update\'s copies take over the original'], d)
            c['most T an update\'s copies take under the original'] = max(c['most T an update\'s copies take under the original'], -d)
            c['updates more than 5000 T off the original'] += abs(d) > 5000
            box.setdefault('ds', []).append((d, box.get('shown_n', 0)))
            return
        if pc == C2:
            return
        # the tile layer after the pass
        c['tile passes'] += 1
        got = layer(st)
        want = want_layer(patch, mem)
        c['cells compared'] += (ROWS + 4) * COLS
        box['under shots'] = {}
        box['shot screen'] = after_plot.copy()
        for cell, finished in after_plot.items():
            if cell_at(mem, 0xC000, *cell) != finished:
                fail('original erased a shot before the sprite commit', (c['tile passes'], cell))
        after_plot.clear()
        for cell, clean in backgrounds.items():
            composite = cell_at(mem, 0xC000, *cell)
            box['under shots'][cell] = (clean, composite)
            want.pop(cell, None)
            if clean in patch.want:
                want[cell] = patch.want[clean]
                c['painted scenery cells under shots'] += 1
        visible = shot_sprites(st)
        if visible != draws:
            fail('sprites differ from the original shot drawings', (c['tile passes'], len(visible), len(draws),
                 [(a[:3], b[:3], a[3] == b[3]) for a,b in zip(visible, draws) if a != b][:2]))
        c['shots compared'] += len(draws)
        c['shots erased'] += max(0, box.get('previous shots', 0) - len(draws))
        c['max simultaneous shots'] = max(c['max simultaneous shots'], len(draws))
        box['previous shots'] = len(draws)
        draws.clear()
        backgrounds.clear()
        wp, np_ = want_panel(patch, mem)
        c['painted panel cells shown'] += np_
        if bytes(st.l2) != wp:
            fail('Layer 2 is not the painted panel', (c['tile passes'], [i for i in range(8192) if st.l2[i] != wp[i]][:4]))
        c['painted cells shown'] += len(got)
        box['shown_n'] = len(got)
        full = st.work[sy['V_FULL']]
        c['cells left unpainted for want of a free definition'] += full
        c['most distinct tiles in a pass'] = max(c['most distinct tiles in a pass'], len({v for v in got.values()}))
        if full:
            c['passes with no free definition'] += 1
            if any(want.get(k) != v for k, v in got.items()) or len(want) - len(got) != full:
                fail('the tile layer is not the painted cells (a pass with no free definition)', c['tile passes'])
        elif got != want:
            dk = [k for k in set(got) | set(want) if got.get(k) != want.get(k)]
            fail('the tile layer is not the painted cells', (c['tile passes'], len(dk), sorted(dk)[:4]))
        box['shown'] = True
        if on_show:
            on_show(c['tile passes'], mem, got, st)

    fc, err = RZ.trace(rzx_path, {PRE, C1, C2, C3, CL, ISR, 0x8EB4, 0x8EE8} | set(SHOT_SITES) | ({LOAD, LOADED} if patch.blocks else set()), on, stop=stop)
    c['frames'] = fc
    if err:
        c['replay stopped!'] += 1
        ex['replay'].append(err)
    if c['frames a tile is not the screen cell\'s'] > 0.002 * c['frames checked'] + 1:
        fail('tiles shown over a screen that is not their cells', c['frames a tile is not the screen cell\'s'])
    c['T original copies'] = box['orig_t']
    c['T hooks'] = int(sum(st.t[k] for k in (C1, C2, C3, CL, KIND, WIDE, ROCK)))
    # Pace: a screen with more than about 250 painted cells costs the pass up to 4,000 T more than the copies give back
    # (about a twentieth of a frame, once an update); over the recording the hooks take the copies' time to 0.5%.
    if any(T_COPY.values()) and not patch.steady and c['updates']:
        if c['updates more than 5000 T off the original'] > 0.01 * c['updates'] + 5 or abs(c['T hooks'] - box['orig_t']) > 0.005 * fc * LINES * T_LINE:
            fail('the copies do not take the original\'s time', (c['updates more than 5000 T off the original'], c['updates'], c['T hooks'], box['orig_t']))
    ex['update T over the original, by painted cells shown (in 64s)'] = sorted((k, int(sum(v) / len(v)), max(v), len(v)) for k, v in
                                                                                 _group(box.get('ds', [])).items())
    ex['clear T'] = sorted(box['tcl'])
    ex['copy T'] = sorted((hex(k), sorted(v)) for k, v in box['t'].items())
    return c, dict(ex), states


def boot_check(nex, z80, patch):
    """Booted with and without NEXLOAD's printer buffer: every register with R and all 48K RAM against the patched
    snapshot, except the start-up tail's own bytes (and the printer buffer NEXLOAD overwrites). -> problems."""
    from . import nextboot
    from . import z80tonex as zt
    s = zt.Z80Snapshot(str(z80))
    if patch is not None:
        patch.apply(s)
    size = len(zt.build_tail(s, 0x8000, getattr(patch, 'slot1', None), patch is not None)[0])
    tail = zt.choose_tail_addr(s, size, TAIL_ADDR, False)[0]
    want = {0: s.a, 1: s.f, 2: s.bc >> 8, 3: s.bc & 255, 4: s.de >> 8, 5: s.de & 255, 6: s.hl >> 8, 7: s.hl & 255,
            8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8, 11: s.iy & 255, 12: s.sp, 14: s.i, 15: s.r, 16: s.a_, 17: s.f_,
            18: s.bc_ >> 8, 19: s.bc_ & 255, 20: s.de_ >> 8, 21: s.de_ & 255, 22: s.hl_ >> 8, 23: s.hl_ & 255, 26: s.iff1, 27: s.im}
    bad = []
    for nexload in (False, True):
        st = nextboot.boot(str(nex), s.pc, nexload=nexload)
        bad += [('register', nexload, i, v, st['R'][i]) for i, v in want.items()
                if (bool(st['R'][i]) != bool(v) if i == 26 else st['R'][i] != v)]
        for a in range(0x4000, 65536):
            if tail <= a < tail + size or (nexload and patch is None and 0x5B00 <= a < 0x5C00):
                continue                # (a patched build's setup puts the printer buffer back: compared)
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else s.port7ffd & 7
            if st['mem'][a] != s.banks[bank][a & 16383]:
                bad.append(('RAM', nexload, hex(a), s.banks[bank][a & 16383], st['mem'][a]))
    return bad


def _differs(Ro, mo, Rp, mp, sp):
    bad = [(i, Ro[i], Rp[i]) for i in CMP if Ro[i] != Rp[i]]
    return bad, [a for a in range(0x4000, 65536) if mp[a] != mo[a] and not sp - STACK <= a < sp][:6]


def unit_tests(patch, states, neg=None):
    """The paths the recordings do not reach, from captured states (site, memory, registers, state page)."""
    from .nextboot import alt_image
    c = collections.Counter()
    rom = bytes(alt_image(patch))
    sy = patch.syms
    by = collections.defaultdict(list)
    for pc, mem, regs, work in states:
        by[pc].append((bytearray(mem), list(regs)))

    def ok(name, cond):
        c[name if cond else name + '!'] += 1

    def want_of(mem):
        return want_layer(patch, mem)

    def run_c1(st, mem, regs):
        sp = regs[SP_]
        Ro, mo = run_orig(rom, mem, regs, C1 + 3, sp)
        Rp, mp, model = run_hook(patch, st, rom, mem, regs, C1, C1 + 3, sp)
        return _differs(Ro, mo, Rp, mp, sp) == ([], [])

    if not patch.steady:                        # the clear entered at each faster speed gives the caller's speed back
        for mem, regs in by[CL][-2:]:
            sp = regs[SP_]
            Ro, mo = run_orig(rom, mem, regs, CL + 3, sp)
            for speed in (1, 2, 3):
                Rp, mp, model = run_hook(patch, State(patch), rom, mem, regs, CL, CL + 3, sp, plain=True, speed=speed)
                ok('the clear keeps the caller\'s speed', _differs(Ro, mo, Rp, mp, sp) == ([], []) and model.nr[7] & 3 == speed)
    for mem, regs in by[C1][-3:]:
        want = want_of(mem)
        # the first pass on a page full of what the 128K left: cleared, then the painted cells
        st = State(patch)
        ok('first pass clears the tile layer\'s page and Layer 2', run_c1(st, mem, regs) and layer(st) == want and st.work[sy['V_INIT']] == 1
           and bytes(st.l2) == want_panel(patch, mem)[0])
        # the panel changes on the screen (a digit): only that cell is drawn again, and it is the painted one
        m2 = bytearray(mem)
        for k in range(8):
            m2[0x5080 + 5 + (k << 8)], m2[0x5080 + 6 + (k << 8)] = m2[0x5080 + 6 + (k << 8)], m2[0x5080 + 5 + (k << 8)]
        ok('panel cell changed', run_c1(st, m2, regs) and bytes(st.l2) == want_panel(patch, m2)[0])
        run_c1(st, mem, regs)
        # a second pass over the same picture: the same slots, nothing uploaded again
        before = bytes(st.tpage)
        ok('same picture again', run_c1(st, mem, regs) and bytes(st.tpage) == before)
        # the pass counter wraps from 255 to 1
        st.work[sy['V_STAMP']] = 255
        ok('pass counter wraps', run_c1(st, mem, regs) and st.work[sy['V_STAMP']] == 1 and layer(st) == want)
        # every slot shown by "this" pass already: no free definition, the new cells stay clear, the game the same
        st = State(patch)
        st.work[sy['V_INIT']] = 1
        st.tpage[:] = bytes(8192)
        for s_ in range(256):
            st.work[sy['STAMPS'] + s_] = 1          # the stamp this pass will take
        same = run_c1(st, mem, regs)
        ok('no free definition', same and not layer(st) and st.work[sy['V_FULL']] == min(255, len(want)) % 256 or (same and not layer(st) and len(want) > 255))
        # every slot owned by a cell that is not on screen: each new cell takes one, its old owner loses it
        st = State(patch)
        st.work[sy['V_INIT']] = 1
        st.tpage[:] = bytes(8192)
        onscreen = {k for k in (cell_at(mem, 0xC000, r, cc) for r in range(ROWS) for cc in range(COLS))}

        ents = [i for i, (hx, attr, px) in enumerate(e for e in patch.colours['cells'] if cell_keys(bytes.fromhex(e[0]), e[1]) is not None)]
        cells = [e for e in patch.colours['cells'] if cell_keys(bytes.fromhex(e[0]), e[1]) is not None]
        off = [i for i in ents if (bytes.fromhex(cells[i][0]), cells[i][1]) not in onscreen][:len(SLOTS)]
        for slot, i in zip(SLOTS, off):
            at = ent_addr(i) + E_SLOT
            st.table[ent_at(at)[0]][ent_at(at)[1]] = slot
            st.work[sy['OWNER'] + 2 * slot:sy['OWNER'] + 2 * slot + 2] = at.to_bytes(2, 'little')
        same = run_c1(st, mem, regs)
        stale = sum(1 for slot, i in zip(SLOTS, off)
                    if st.table[ent_at(ent_addr(i) + E_SLOT)[0]][ent_at(ent_addr(i) + E_SLOT)[1]] == slot
                    and st.work[sy['STAMPS'] + slot] == st.work[sy['V_STAMP']])
        ok('slots taken from cells off the screen', same and layer(st) == want and not stale)
    # Both player records, every class, and both hostile shooters including
    # the shared impact. The last pass fills all 18 slots on the same scenery.
    if by[C1]:
        source, copy_regs = by[C1][0]
        mem = bytearray(source)
        st = State(patch)
        expected = []
        clear_tiles = want_of(mem)
        for index in range(18):
            owner = (0x8430, 0x8450)[index] if index < 2 else 0x5B20 + 4 * (index - 2)
            rock = index >= 2 and index % 2 == 1
            site = ROCK if rock and index % 4 == 3 else WIDE
            regs = list(copy_regs)
            regs[8:10] = divmod(owner, 256)
            regs[PC_] = KIND
            mem[owner + 3] = 0xC0 if rock else 0x80 if index >= 2 else 0
            run_hook(patch, st, rom, mem, regs, KIND, KIND + 4, regs[SP_])
            impact = index >= 2 and site == WIDE and index % 4 in (0, 1)
            mem[owner + 2] = 0x20 if impact else 0
            mem[owner + 3] &= ~64                # impact can discard the shooter's kind
            for hero in (range(4) if index < 2 else (0,)):
                mem[0xFFFF - min(index, 1)] = hero
                regs[PC_] = site
                regs[6:8] = divmod(0xDD59 if impact else 0xDD79 if site == ROCK else 0xD081, 256)
                regs[4:6] = divmod(0xC0FE, 256)  # right edge, crosses a screen third
                if index < 2 and hero < 3:
                    trial = State(patch)
                    run_hook(patch, trial, rom, mem, regs, site, site + 3, regs[6] * 256 + regs[7])
                    run_c1(trial, mem, copy_regs)
                    ok('player shot matches the plotter and selected class',
                       shot_sprites(trial) == [original_shot(rom, mem, regs, rock)[0]])
                else:
                    _, _, model = run_hook(patch, st, rom, mem, regs, site, site + 3, regs[6] * 256 + regs[7])
                    expected.append(original_shot(rom, mem, regs, rock)[0])
                    ok('capture restores speed and pages', model.nr[7] == (3 if patch.steady else 0)
                       and model.nr[0x50] == 255 and model.nr[0x52] == 10)
                    # Let the real plotter write on top of every previous shot.
                    _, mem = run_orig(rom, mem, regs, 0x8EE8 if site == ROCK else 0x8EB4)
        ok('eighteen overlapping shots and clean scenery at the screen edge',
           run_c1(st, mem, copy_regs) and shot_sprites(st) == expected and layer(st) == clear_tiles)
        for address, word in ((0xDD79, 0), (0xDD99, 1), (0xDDB9, 2), (0xDDD9, 3)):
            memory = bytearray(source)
            regs[PC_] = ROCK
            regs[6:8] = divmod(address, 256)
            # Asymmetric source rows exercise both bytes of each stack word.
            memory[address:address + 16] = bytes((n * 29 + word) & 255 for n in range(16))
            trial = State(patch)
            regs[PC_] = KIND
            memory[owner + 3] = 0xC0
            run_hook(patch, trial, rom, memory, regs, KIND, KIND + 4, regs[SP_])
            regs[PC_] = ROCK
            run_hook(patch, trial, rom, memory, regs, ROCK, ROCK + 3, address)
            run_c1(trial, memory, copy_regs)
            ok('compact rock shape from live source bytes', shot_sprites(trial) == [original_shot(rom, memory, regs, True)[0]])
        ok('all eighteen slots hidden on the first empty copy',
           run_c1(st, source, copy_regs) and not shot_sprites(st))
    for mem, regs in by[TITLE_SITE[0]][:1]:
        # the front end has returned to the loader: both blocks where the loader puts them, the main game with this
        # build's CALLs, nothing else touched, the stack not used, then the jump to the main game
        st = State(patch)
        Rp, mp, model = run_hook(patch, st, rom, mem, regs, TITLE_SITE[0], MAIN_AT, regs[SP_])
        other = [a for a in range(0x4000, 0x10000) if mp[a] != mem[a] and not B81_AT <= a < B81_AT + len(patch.main[0])
                 and not MAIN_AT <= a < MAIN_AT + len(patch.image)]
        ok('main game handed over after the front end', bytes(mp[B81_AT:B81_AT + len(patch.main[0])]) == patch.main[0]
           and bytes(mp[MAIN_AT:MAIN_AT + len(patch.image)]) == patch.image and not other and model.nr.get(0x52, 10) == 10 and not Rp[IFF_])
        # and that image is the tape's main game but for this build's sites
        diff = [a for a in range(len(patch.image)) if patch.image[a] != patch.main[1][a]]
        inside = all(any(s_ <= MAIN_AT + a < s_ + len(new) for s_, old, new in patch.game_sites) for a in diff)
        ok('the main game is the tape\'s but for the build\'s sites', bool(diff) and inside)
    for mem, regs in by[LOAD][:1]:
        # the blocks in tape order: the first for flag 0x80, then each next 0xC0 block, the second again after the last
        st = State(patch)
        order = []
        for flag, want_n in [(0x80, 0)] + [(0xC0, n) for n in range(1, NBLK)] + [(0xC0, 1), (0xC0, 2), (0x80, 0), (0xC0, 1)]:
            r2 = list(regs)
            r2[16] = flag
            Rp, mp, model = run_hook(patch, st, rom, mem, r2, LOAD, LOADED, regs[SP_])
            b = patch.blocks[want_n]
            order.append(bytes(mp[0xC000:0xC000 + len(b)]) == b and st.work[sy['V_BLKN']] == want_n
                         and (Rp[8] << 8 | Rp[9]) == 0xC000 + len(b) and bytes(mp[0x4000:0xC000]) == bytes(mem[0x4000:0xC000]))
        ok('blocks in tape order, round again after the last', all(order))
    for mem, regs in by[PRE][-2:]:
        # steady speed: the hook waits, the game's handler counting, until the update is 3 frames after the last
        q = Patch(z80=patch.z80, colours=patch.colours, steady=STEADY)
        for done in (0, 1, 2, 3, 7):
            st = State(q)
            m2 = bytearray(mem)
            st.work[sy['V_LAST']] = (m2[FRAMES] - done) & 255
            halts = [0]

            def tick(m):
                halts[0] += 1
                m[FRAMES] = (m[FRAMES] + 1) & 255
            sp = regs[SP_]
            Rp, mp, model = run_hook(q, st, rom, m2, regs, PRE, 0xB8FB, (sp - 2) & 0xFFFF, on_halt=tick)
            Ro, mo = run_orig(rom, m2, regs, 0xB8FB)
            mo[FRAMES] = mp[FRAMES]
            regs_same = all(Ro[i] == Rp[i] for i in CMP if i not in (R_, IFF_))
            ok('steady speed waits out the frames', halts[0] == max(0, STEADY - done) and regs_same and bytes(mp[0x4000:sp - STACK]) == bytes(mo[0x4000:sp - STACK])
               and st.work[sy['V_LAST']] == mp[FRAMES] and not Rp[IFF_])
    return c


def title_state(z80):
    """(site, memory, registers, state page) for the hand-over's unit case: the title snapshot's own memory with the
    registers the snapshot has, at the loader's instruction after the front end."""
    from skoolkit.snapshot import Snapshot
    sn = Snapshot.get(str(z80))
    mem = bytearray(play_view(sn))
    regs = [0] * 30
    regs[SP_] = 0x5BFE
    regs[PC_] = TITLE_SITE[0]
    regs[IFF_] = 1
    return TITLE_SITE[0], bytes(mem), tuple(regs), b''


# ----------------------------------------------------------------------------------------------- Painted scenery
# The picture pack (.nxb), its read at start-up on a model card, and the recipe's assets both ways. A rebuild from a
# recipe's export: NEXCLASH_ASSETS_FROM names the folder the assets were exported into (the recipe beside them as
# recipe.nxcr); auto reads them back into IMPORTED, and the builds and the pack are made from them. Exported and read
# back unchanged, they give the same builds and pack byte for byte.

PACK_WHAT = ('the title page', 'the credits page', 'the instructions page',
             'the hero selection (its centre the player count\'s medallion; the pointers\' copies are made from it)',
             'the controls page')


def pack_entry(picture):
    """A picture (49,152 palette numbers, row after row) -> its entry in PACK_CODEC: six u16 lengths, then the six
    8K strips (32 lines each) packed with the pinned zx0."""
    from . import nxc, nxcout
    if len(picture) != 256 * 192:
        raise ValueError('a front-end page is 256 x 192, 49,152 bytes')
    nxc.ZX0_DIR = nxcout.zx0_dir()
    packed = [nxc.zx0(bytes(picture[k * 8192:(k + 1) * 8192])) for k in range(6)]
    return b''.join(len(z).to_bytes(2, 'little') for z in packed) + b''.join(packed)


def picture_sources(z80, number):
    """What entry number is made from: the owner's sheet(s) beside the snapshot, else the snapshot (paint_front)."""
    if 'files' in IMPORTED:
        f, sha = IMPORTED['files'][number]
        return [dict(file=f, sha256=sha)]
    view = art.PACK_VIEWS[number - 1]
    folder = os.path.join(os.path.dirname(str(z80)), 'gauntlet_front')
    names = [view + '_painting.png'] + (['players_painting.png'] if view == 'heroes' else [])
    got = [dict(file='gauntlet_front/' + n, sha256=hashlib.sha256(open(os.path.join(folder, n), 'rb').read()).hexdigest())
           for n in names if os.path.isfile(os.path.join(folder, n))]
    return got or [dict(file=os.path.basename(str(z80)), sha256=hashlib.sha256(open(str(z80), 'rb').read()).hexdigest(),
                        made='gauntlet_art.paint_front from the game\'s own screen')]


def picture_pack(z80, patch):
    """-> (the .nxb's bytes, [what each entry is made from], {number: picture}). Kind 1, numbers 1 to 5: the front
    end's pages (PACK_VIEWS), each 256 x 192 of the Layer 2 palette's numbers (PACK_CODEC)."""
    pics = patch.pictures
    if sorted(pics) != [1, 2, 3, 4, 5] or any(len(v) != 256 * 192 for v in pics.values()):
        raise ValueError('five front-end pages, 49,152 bytes each')
    made = [dict(key=nxb.key(PACK_KIND, n), kind=PACK_KIND, number=n, what=PACK_WHAT[n - 1],
                 **{'from': picture_sources(z80, n)}) for n in range(1, 6)]
    entries = {nxb.key(PACK_KIND, n): pack_entry(pics[n]) for n in range(1, 6)}
    data, made = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, PACK_CODEC, entries, made)
    return data, made, pics


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder -> how many assets were read back."""
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    every = dict(doc['assets'], **doc.get('pending_assets', {}))
    IMPORTED.clear()
    got = recipe_codecs.import_folder(dict(doc, assets={k: a for k, a in doc['assets'].items()
                                                        if a['codec'] != 'nxc.trainers@1'}), folder)
    pics, files = {}, {}
    for key, value in got.items():
        a = every[key]
        if a['codec'] == PACK_CODEC:
            n = int(a['params']['key'], 16) & 0xFFFF
            pics[n] = bytes(value)
            files[n] = (a['file'], hashlib.sha256(open(os.path.join(folder, a['file']), 'rb').read()).hexdigest())
        else:
            IMPORTED[key] = bytes(value)
    if pics:
        IMPORTED['pictures'], IMPORTED['files'] = pics, files
    return len(got)


def recipe(f, patch, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage). f: the finished .nxc (its options' stream numbers name the views); patch: a build's Patch from the title
    (its symbols and set-up); pack_name: the .nxb's file name beside the patch; pack_made: what each of its entries is
    made from (nxb.build)."""
    from . import nxc
    syms = patch.syms
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(f)}
    scen = stream[PACK_TOGGLE]
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    at = lambda sym: 0x1000 + syms[sym] - patch.setup_call             # bank 10: the stub at 0x0000, the set-up at 0x1000
    pal2 = span(10, at('pal2'), 512)
    palettes = {
        'layer2-palette': dict(
            label='Layer 2 palette: 256 colours (0 see-through; the panel\'s painted colours, then the front end\'s)',
            kind='palettes', access='editable', file='layer2-palette.png', codec='nxc.next-palette@1',
            params=dict(colours=256), spans=[pal2]),
        'tile-palette': dict(
            label='Tile layer palette: 16 lines of 16 colours (the painted play window\'s)', kind='palettes',
            access='editable', file='tile-palette.png', codec='nxc.next-palette@1', params=dict(colours=256),
            spans=[span(10, at('pal9'), 512)]),
        'shot-palette': dict(
            label='Shot sprites\' palette: six lines of eight colours (sprite palette lines 0 to 5, indices 1 to 8)',
            kind='palettes', access='editable', file='shot-palette.png', codec='nxc.next-palette@1',
            params=dict(colours=48), spans=[span(10, at('shotpal'), 96)])}
    descriptions = {
        'Steady speed': 'The game runs at 28 MHz and waits for three frames per update. Tested in simulation.',
        PACK_TOGGLE: 'The front end\'s five painted pages (the title, credits, instructions, hero selection and '
                     'controls), read once at start-up from the .nxb picture pack beside the patch (front-title, '
                     'front-credits, front-instructions, front-heroes, front-controls) into Layer 2 banks 32 to 46, '
                     'the hero selection\'s centre and pointers into bank 31. Sets pk_on in the pack page (bank %d, '
                     '0x%04X) from 0 to 1. Without the pack, or with another, the front end shows the game\'s own '
                     'screens. The playfield and the panel are the base build\'s, painted either way.'
                     % (PACK_BANK, syms['pk_on'])}
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='Replayed against the original game\'s recordings at every hook (nexclash gauntlet.verify): '
                     'every register with R and all game memory, the tile layer against the painted map; the pack '
                     'read on a model card through every path (gauntlet.setup_cases).', **({'mapped': mapped} if mapped else {}))
    declarations = {
        'setup': hook('Set-up (0xD000, the start-up stub)', 'display', 'base',
                      'Before the game starts: the tile layer\'s, Layer 2\'s and the shot sprites\' palettes '
                      '(tile-palette, layer2-palette, shot-palette), the tile layer\'s window, the printer buffer put '
                      'back; then front_pack: with Painted scenery the pack read (below), and Layer 2 on at the '
                      'title\'s bank.', palettes),
        'pack-reader': hook('Painted scenery: the pack reader', 'display', PACK_TOGGLE,
                            'The shared .nxb reader (asm/lib/nxb_reader.asm) in the pack page (bank %d\'s lower page, '
                            'at 0xE000 while it runs), called once from the set-up: each of the five entries read into '
                            'pages 16 to 18 (an entry over 24K refused), checked (CRC-32, its six strips\' lengths), '
                            'and its six zx0 strips unpacked into its Layer 2 pages, each exactly 8K; from the hero '
                            'selection its centre into page 62 and the pointers\' copies into page 63. An entry that '
                            'fails leaves its pages empty: that screen is the game\'s own. Nothing is read in play.'
                            % PACK_BANK),
        'front-hooks': hook('The front end\'s screen switches', 'display', 'base',
                            'Nine calls in the front end (0xCE3E, 0xC83C, 0xC859, 0xC2FB, 0xC41E, 0xC4DA, 0xC79C, '
                            '0xC7BB, 0xC44F) switch Layer 2 between the pages, cut and restore the hero selection\'s '
                            'centre and its pointers; the game\'s own screens draw underneath through colour 0.'),
        'cheats': hook('Cheats', 'logic', 'base', 'From the archive\'s POKEs for this release, eight lines, all off by '
                       'default (trainer-table).',
                       {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                                              access='editable', file='trainer-table.csv', codec='nxc.trainers@1',
                                              params={}, spans=[])}),
    }
    pending = {}
    for m in pack_made:
        n = m['number']
        view = art.PACK_VIEWS[n - 1]
        pending['front-' + view] = dict(
            label='Front end, %s: 256 x 192, the Layer 2 palette\'s numbers' % PACK_WHAT[n - 1],
            kind='title' if n == 1 else 'menus', view='set-%d' % scen, access='editable', owner=scen,
            file='front-%s.png' % view, codec=PACK_CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from'], width=256, height=192, fill=0, palette=pal2,
                        shown='Layer 2 banks %d to %d' % (art.PACK_BANKS[n - 1], art.PACK_BANKS[n - 1] + 2)))

    def coverage(sets, cov):
        names = {s['name'] for s in sets}
        cov = dict(cov, trainers='complete', options='complete')
        if PACK_TOGGLE in names:
            cov.update(title='complete', menus='complete')
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


class SetupRun(object):
    """The stub's set-up (0xD000 to its RET) on a SkoolKit Simulator: the stub page at slot 6, its upper page at slot 7
    until front_pack maps the pack page there; slots 3 to 7 paged (8K pages: the snapshot's, the buffer, the Layer 2
    pages 62 to 93 empty as the .nex lists them, the pack page); NextReg; the esxDOS calls on a card, as
    nexclash.nxbreader.Machine models them."""
    SLOTS = {0x53: 0x6000, 0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}

    def __init__(self, patch, card, pack_page=None, mem=None):
        from skoolkit.simulator import Simulator
        from . import nxbreader, z80n
        from . import z80tonex as zt
        self._esx = nxbreader.Machine.esx
        m = [0] * 65536
        if mem is not None:
            m[0x4000:0x10000] = mem[0x4000:0x10000]
        stub = bytearray(8192)
        stub[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
        m[0xC000:0xE000] = stub
        self.sim = Simulator(m, {'SP': zt.STUB_SP})
        self.m, self.R = m, self.sim.registers
        self.nr = {0x07: 0, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, 0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5,
                   0x56: zt.STUB_PAGE_LO, 0x57: zt.STUB_PAGE_HI}
        self.pages = {PACK_PAGE: bytes(pack_page if pack_page is not None else patch.pack_page()),
                      10: bytes(m[0x4000:0x6000]), 11: bytes(m[0x6000:0x8000]), 4: bytes(m[0x8000:0xA000]),
                      5: bytes(m[0xA000:0xC000]), zt.STUB_PAGE_HI: bytes(8192)}
        self.pages.update({p: b'\xA5' * 8192 for p in (16, 17, 18, 19)})       # the buffer: anything
        self.pages.update({p: bytes(8192) for b in FRONT_BANKS for p in (2 * b, 2 * b + 1)})
        self.sel, self.card, self.files, self.calls, self.bad = 0, card, {}, [], []
        self.steady = patch.steady
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            base, old = self.SLOTS[reg], self.nr[reg]
            self.pages[old] = bytes(self.m[base:base + 8192])
            if val not in self.pages:
                self.bad.append('page %d mapped: not one the build lists' % val)
            if any(self.nr[r] == val for r in self.SLOTS if r != reg):
                self.bad.append('page %d at two slots at once (the model keeps one copy a slot)' % val)
            self.m[base:base + 8192] = self.pages.get(val, bytes(8192))
        self.nr[reg] = val

    def page(self, p):
        for reg, base in self.SLOTS.items():
            if self.nr[reg] == p:
                return bytes(self.m[base:base + 8192])
        return self.pages.get(p, bytes(8192))

    def front(self):
        """Banks 31 to 46 as the set-up left them."""
        return {b: self.page(2 * b) + self.page(2 * b + 1) for b in FRONT_BANKS}

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)

    def esx(self):
        return self._esx(self)

    def run(self, limit=80000000):
        """The set-up to its RET. -> T-states it took (its own; the card calls cost none here)."""
        R, m = self.R, self.m
        stop = 0x0005
        sp = (R[12] - 2) & 0xFFFF
        m[sp], m[sp + 1] = stop, 0
        R[12], R[24] = sp, Patch.setup_call
        R[26] = 0
        before = {k: self.nr[k] for k in (0x53, 0x54, 0x55, 0x56, 0x57)}
        t0, n, ops = R[25], 0, self.sim.opcodes
        while R[24] != stop:
            if R[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError('the set-up did not return (PC %04X)' % R[24])
        if R[12] != (sp + 2) & 0xFFFF:
            self.bad.append('the set-up\'s stack not given back')
        after = {k: self.nr[k] for k in before}
        if after != before:
            self.bad.append('slots not given back: %s' % {k: (before[k], v) for k, v in after.items() if v != before[k]})
        if self.nr[0x0A] & 0x10:
            self.bad.append('the DivMMC automap left on')
        if (self.nr.get(0x12), self.nr.get(0x69)) != (art.FIRST_BANK, 0x80):
            self.bad.append('Layer 2 not on at the title\'s bank: NR 0x12 %s, NR 0x69 %s' % (self.nr.get(0x12), self.nr.get(0x69)))
        if self.nr[0x07] != (3 if self.steady else 0):
            self.bad.append('the speed after the set-up is %d' % self.nr[0x07])
        self.instructions = n
        return R[25] - t0


def noise_entry(seed=1986):
    """An entry of six strips that do not pack (zx0 of noise): over 24K, more than the job lets the reader fill."""
    import random
    rnd = random.Random(seed)
    return pack_entry(bytes(rnd.randrange(1, 256) for _ in range(256 * 192)))


def setup_cases(patch, pics, pack_data, mem, mutate=None):
    """The set-up's pack read through every path, on the shared reader's own code and the job's: -> (Counter (failures
    end in '!'), {case: (T-states, instructions, card calls)}). patch: a build from the title with Painted scenery on
    and a test path; pics: {number: picture}; pack_data: the pack; mem: the title snapshot's 64K."""
    import copy
    c = collections.Counter()
    path = patch.pack_path
    page = patch.pack_page()
    if mutate:
        mutate(page, patch.syms)
    timing = {}
    card_with = lambda data: {path: data} if data is not None else {}

    def run(name, pt, card, want, pg=None, pictures=None):
        mc = SetupRun(pt, card, page if pg is None else pg, mem)
        try:
            t = mc.run()
        except Exception as e:                 # a reader that runs wild
            c['%s: %s!' % (name, str(e)[:80])] += 1
            timing[name] = (0, 0, 0)
            return mc
        shown = {**pics, **(pictures or {})}
        model = art.front_banks_of({n: shown[n] for n in want}, mem)
        got = mc.front()
        ok = not mc.bad and got == model
        c[name + (' ok' if ok else '!')] += 1
        if not ok:
            wrong = sorted(b for b in FRONT_BANKS if got[b] != model[b])
            c['%s: %s, banks %s' % (name, mc.bad[:2], wrong[:6]) + '!'] += 1
        timing[name] = (t, mc.instructions, len(mc.calls))
        return mc
    hdr = nxb.header(pack_data)
    every = {k: nxb.entry(pack_data, k) for k, *_ in nxb.table(pack_data)}
    key = lambda n: nxb.key(PACK_KIND, n)
    write = lambda es, game_id=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC: nxb.write(
        None, hdr['target_system'], game_id, fits, codec, es)
    with_entry = lambda n, data: write({**every, key(n): data})
    all5 = [1, 2, 3, 4, 5]

    def spoilt(n):
        at, size, _ = nxb.find(pack_data, key(n))
        bad = bytearray(pack_data)
        bad[at + size // 2] ^= 0x20
        return bytes(bad)

    def lengths(e):
        return [e[2 * k] | e[2 * k + 1] << 8 for k in range(6)]

    def strips_of(e):
        ls, out, at = lengths(e), [], 12
        for n in ls:
            out.append(e[at:at + n])
            at += n
        return out

    def entry_of(parts, ls=None):
        ls = ls or [len(p) for p in parts]
        return b''.join(n.to_bytes(2, 'little') for n in ls) + b''.join(parts)
    run('the pack: all five pages', patch, card_with(pack_data), all5)
    run('the title\'s entry spoilt: the other four', patch, card_with(spoilt(1)), [2, 3, 4, 5])
    run('the hero selection\'s entry spoilt: the other four', patch, card_with(spoilt(4)), [1, 2, 3, 5])
    run('no pack at the path', patch, {}, [])
    run('another game\'s pack (game_id)', patch, card_with(write(every, game_id='another-game-1986')), [])
    run('another fit', patch, card_with(write(every, fits='gauntlet.front.2')), [])
    run('another codec', patch, card_with(write(every, codec='nxc.layer2-256x160-zx0@1')), [])
    run('the title alone in the pack', patch, card_with(write({key(1): every[key(1)]})), [1])
    run('a damaged header', patch, card_with(pack_data[:100] + bytes([pack_data[100] ^ 1]) + pack_data[101:]), [])
    e3 = every[key(3)]
    run('the instructions\' lengths one short of the entry: the other four', patch,
        card_with(with_entry(3, e3 + b'\0')), [1, 2, 4, 5])
    p2 = strips_of(every[key(2)])
    run('a stream one byte shorter than its length (the byte over at the entry\'s end): the other four', patch,
        card_with(with_entry(2, entry_of(p2 + [b'\x55'], [len(p2[0]) + 1] + [len(x) for x in p2[1:]]))), [1, 3, 4, 5])
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    short = nxc.zx0(bytes(pics[5][2 * 8192:3 * 8192 - 1]))
    p5 = strips_of(every[key(5)])
    run('a strip that unpacks one byte short: the other four, the controls\' pages empty', patch,
        card_with(with_entry(5, entry_of(p5[:2] + [short] + p5[3:]))), [1, 2, 3, 4])
    p1 = strips_of(every[key(1)])
    blank = bytearray(pics[1])
    blank[5 * 8192:] = bytes(8192)
    run('a strip of length 0 (all colour 0): the title with its last strip empty', patch,
        card_with(with_entry(1, entry_of(p1[:5] + [b''], [len(x) for x in p1[:5]] + [0]))), all5,
        pictures={1: bytes(blank)})
    run('an entry over 24K (strips that do not pack): the other four', patch,
        card_with(with_entry(3, noise_entry())), [1, 2, 4, 5])
    run('an entry of 11 bytes (less than its lengths): the other four', patch,
        card_with(with_entry(2, bytes(11))), [1, 3, 4, 5])
    off = copy.copy(patch)
    off.painted = False
    pg = bytearray(page)
    pg[patch.syms['pk_on'] - 0xE000] = 0
    mc = run('Painted scenery off, the pack there', off, card_with(pack_data), [], pg)
    c['no card call with Painted scenery off' + (' ok' if not mc.calls else '!')] += 1
    nopath = bytearray(page)
    nopath[nxb.READER_PATH:nxb.READER_PATH + nxb.PATH_AREA] = bytes(nxb.PATH_AREA)
    mc = run('no path (a loader that knows no packs)', patch, card_with(pack_data), [], nopath)
    c['no card call without a path' + (' ok' if not mc.calls else '!')] += 1
    return c, timing


def setup_negatives(patch, pics, pack_data, mem):
    """Readers with one fault in Gauntlet's own job: each must fail setup_cases. -> {name: caught}."""
    def at(label, old, new, reach=512):
        def mutate(page, syms):
            i = syms[label] - 0xE000
            j = bytes(page).find(old, i, i + reach)
            if j < 0:
                raise ValueError('negative at %s: pattern %s not found' % (label, old.hex()))
            page[j:j + len(new)] = new
        return mutate
    cases = {
        'pk_on not read': at('nxb_job', bytes.fromhex('B7C8'), bytes(2)),                     # OR A / RET Z
        'slot 3 not given back': at('nxb_job', bytes.fromhex('ED9253C9'), bytes.fromhex('000000C9')),
        'the 24K limit not checked': at('pk_entry', bytes.fromhex('ED52D2'), bytes.fromhex('ED52000000')),
        'the lengths\' sum not checked': at('pk_check', bytes.fromhex('ED52C8'), bytes.fromhex('ED52B7C9')),
        'a stream\'s end not checked': at('pk_unpack', bytes.fromhex('B7ED5220'), bytes.fromhex('B7ED520000')),
        'a strip\'s size not checked': at('pk_unpack', bytes.fromhex('7AFE8020'), bytes(9)),     # both of DE's bytes
        'a failed entry\'s pages kept': at('pk_entry', b'\xCD' + patch.syms['pk_clear'].to_bytes(2, 'little'), bytes(3)),
        'the centre not cut out': at('pk_heroes', bytes.fromhex('3600'), bytes(2), 1024),
        'the see-through copies opaque': at('pk_heroes', bytes.fromhex('CB4128'), bytes.fromhex('CB4118'), 1024),
    }
    out = {}
    for name, mutate in cases.items():
        try:
            c, _ = setup_cases(patch, pics, pack_data, mem, mutate)
            out[name] = any(k.endswith('!') for k in c)
        except Exception as e:                    # a reader that crashes is caught too
            out[name] = 'crashed: %s' % str(e)[:80]
    return out


# ----------------------------------------------------------------------------------------------- the tape start
# The owner's three layers (2026-12-01; docs/NXC_PATCHES.md 2): TAP1 is applied with the fix on and off, SIT1 only with
# it on. The start (gauntlet_start.z80: the front end loaded, the main game not yet) gets our own hand-over and level
# loader at 0x5D00, so the fix off takes the main game from pages 52-56 and every level from pages 40-51 (the tape's
# bytes, which TAP1 puts there) with no tape, as the build's e_main and e_load do.

START_MD5 = '596acf039452f18c2b052671886279bf'     # gauntlet_start.z80 (inputs.snapshot)
CODE, CODE_END = 0x5D00, 0x5F00     # BASIC's spare memory (TAIL_ADDR): no recording reads or writes 0x5CFC-0x5EFF
HAND_SITE = TITLE_SITE[0]           # 0xFF12 LD HL,0, after the front end returns: JP HAND
PROMPT = (0x9206, 0x9221)           # after the level loader's CALL 0xB4FF (the clear): JP over its "start the tape"
KEY_WAIT = (0x8A08, 0x8B8E)         # that prompt's message and its key wait (also the rewind prompt's message)
TAPE_BANKS = tuple(range(LPAGE // 2, MPAGE // 2 + 3))   # 20-28: the level blocks (pages 40-51), the main game (52-56)


def _asm(org, items):
    """items at org: bytes, 'label:', ('w', label) its address, ('jr', opcode, label). -> (bytes, {label: address})"""
    labels = {}
    for final in (False, True):
        out = bytearray()
        for it in items:
            if isinstance(it, str):
                labels[it[:-1]] = org + len(out)
            elif it[0] == 'w':
                out += (labels[it[1]] if final else 0).to_bytes(2, 'little')
            elif it[0] == 'jr':
                d = labels[it[2]] - (org + len(out) + 2) if final else 0
                if not -128 <= d < 128:
                    raise ValueError('jr to %s out of range' % it[2])
                out += bytes((it[1], d & 255))
            else:
                out += it
    return bytes(out), labels


def site_spans(extra=()):
    """[(address, length)] of the main game's bytes a build changes (SITES_ORIG, SHOT_SITES, TAPE_SITES, REWIND) and
    extra's, joined where fewer than nxc.MIN_RUN bytes apart: a TAP1 copy needs that many matching bytes in a row, so with
    the fix off any byte of a span may be missing from pages 53-56 (Gauntlet 1.5 leaves 52 out)."""
    from .nxc import MIN_RUN
    s = sorted([(a, len(v[0]) // 2) for a, v in list(SITES_ORIG.items()) + list(SHOT_SITES.items()) + list(TAPE_SITES.items())]
               + [(REWIND[0], len(REWIND[1]) // 2)] + list(extra))
    out = []
    for a, n in s:
        if out and a - sum(out[-1]) < MIN_RUN:
            out[-1] = (out[-1][0], max(sum(out[-1]), a + n) - out[-1][0])
        else:
            out.append((a, n))
    return out


def _blkt(blocks):
    """(page, offset, length) of each level block as the build packs them from LPAGE (Patch: BLKT, lpages)."""
    out, at = [], 0
    for b in blocks:
        out.append((LPAGE + at // 8192, at % 8192, len(b)))
        at += len(b)
    return out


def _mtab(main):
    """(page, offset, destination, length) of the two main blocks as the build places them from MPAGE (Patch: MAINT)."""
    m81, m82 = main
    return [(MPAGE, 0, B81_AT, len(m81))] + [(MPAGE + 1 + k // 8192, 0, MAIN_AT + k, min(8192, len(m82) - k))
                                             for k in range(0, len(m82), 8192)]


def start_code(main, blocks, fills=True):
    """Our own hand-over and level loader at CODE (hook code; of the game only the tape's bytes of site_spans, which
    TAP1 may leave out with the fix off) -> (bytes, {label: address}).
    HAND (JP from 0xFF12, as the build's e_main): DI; each MTAB piece (page, offset, destination, length) copied with
    MMU slot 0 on its page (block 0x81 to 0x73DA from page 52, the main game to 0x8400 from pages 53-56); slot 0 back on
    the ROM; FTAB (address, length, bytes; length 0 ends): over each span the tape's bytes with our sites in them
    (0x9206 JP 0x9221 past the "start the tape" prompt, 0x9247 CALL T_LOAD, 0xB494 RET for the rewind prompt);
    JP 0x8400. fills False: an FTAB with nothing in it (a negative control).
    T_LOAD (CALL at 0x9247 in place of the ROM's LD-BYTES, as the build's e_load): on its own stack, the flag asked for
    (A') 0x80 picks block 0, any other the next block, back to block 1 after the last; BLKT (page, offset, length);
    slots 0-1 on the page and the next, the block to 0xC000, both slots back on the ROM; IX = DE = the end; HL the
    source's end where the build's window at 0x4000 has it; A, F as on entry; A', F' as the build leaves them."""
    m81, m82 = main
    mtab = b''.join(bytes((p,)) + o.to_bytes(2, 'little') + d.to_bytes(2, 'little') + n.to_bytes(2, 'little')
                    for p, o, d, n in _mtab(main)) + b'\0'
    blkt = b''.join(bytes((p,)) + o.to_bytes(2, 'little') + n.to_bytes(2, 'little') for p, o, n in _blkt(blocks))

    def items(ftab):
        return [b'\xF3\xDD\x21', ('w', 'MTAB'),
                'hl:', b'\xDD\x7E\x00\xB7', ('jr', 0x28, 'hf'), b'\xED\x92\x50',
                b'\xDD\x6E\x01\xDD\x66\x02\xDD\x5E\x03\xDD\x56\x04\xDD\x4E\x05\xDD\x46\x06\xED\xB0',
                b'\x11\x07\x00\xDD\x19', ('jr', 0x18, 'hl'),
                'hf:', b'\xED\x91\x50\xFF\x21', ('w', 'FTAB'),
                'hg:', b'\x5E\x23\x56\x23\x4E\x23\x06\x00\x79\xB7', ('jr', 0x28, 'hj'), b'\xED\xB0', ('jr', 0x18, 'hg'),
                'hj:', b'\xC3' + MAIN_AT.to_bytes(2, 'little'),
                'T_LOAD:', b'\xED\x73', ('w', 'V_SP'), b'\x31' + CODE_END.to_bytes(2, 'little'),
                b'\x08\xFE\x80\x3E\x00', ('jr', 0x28, 'first'),
                b'\x3A', ('w', 'V_BLKN'), b'\x3C\xFE' + bytes((NBLK,)), ('jr', 0x38, 'first'), b'\x3E\x01',
                'first:', b'\x32', ('w', 'V_BLKN'), b'\x6F\x26\x00\x54\x5D\x29\x29\x19\x11', ('w', 'BLKT'), b'\x19',
                b'\x7E\xED\x92\x50\x3C\xED\x92\x51\x23\x5E\x23\x56\x23\x4E\x23\x46\xEB\x11\x00\xC0\xED\xB0',
                b'\xED\x91\x50\xFF\xED\x91\x51\xFF\xD5\xDD\xE1\xF5\x7C\xC6\x40\x67\xF1\x08\xED\x7B', ('w', 'V_SP'), b'\xC9',
                'V_SP:', b'\0\0', 'V_BLKN:', b'\0', 'MTAB:', mtab, 'BLKT:', blkt, 'FTAB:', ftab]

    def ftab_of(t_load):
        img = bytearray(m82)
        ours = our_sites(t_load)
        for a, new in ours:
            img[a - MAIN_AT:a - MAIN_AT + len(new)] = new
        out = b''
        for a, n in site_spans((a, len(new)) for a, new in ours):
            out += a.to_bytes(2, 'little') + bytes((n,)) + bytes(img[a - MAIN_AT:a - MAIN_AT + n])
        return (out if fills else b'') + b'\0\0\0'
    _, labels = _asm(CODE, items(ftab_of(0)))
    code, labels = _asm(CODE, items(ftab_of(labels['T_LOAD'])))
    if CODE + len(code) > CODE_END - 16:
        raise ValueError('the tape start\'s code runs into its stack')
    return code, labels


def our_sites(t_load):
    """[(address, bytes)] our hand-over writes into the main game."""
    return [(PROMPT[0], b'\xC3' + PROMPT[1].to_bytes(2, 'little')), (LOAD, b'\xCD' + t_load.to_bytes(2, 'little')),
            (REWIND[0], b'\xC9')]


def _start_with(raw, edits):
    """A start (.z80 bytes) with [(bank, offset, bytes)] written, as nxc writes a start."""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}
    for b, o, new in edits:
        banks[b][o:o + len(new)] = new
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


def _start_banks(raw):
    from . import nxc
    return {b: bytes(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}


def _tape(tapes):
    """(main blocks, level blocks) of the two sides (tape_sets)."""
    from . import tapeset
    ts, _ = tapeset.load([str(t) for t in tapes], tape_sets())
    main = main_blocks(ts)
    if not main:
        raise ValueError('Gauntlet: the tape start needs both sides of the tape')
    return main, level_blocks(ts)


def tape_start(start, tapes, path=None):
    """The tape route's start: gauntlet_start.z80 with JP HAND at 0xFF12 and start_code at 0x5D00, so the fix off plays
    every level with no tape. The builds keep their own bytes there (SIT1, the fix on). -> bytes."""
    raw = start if isinstance(start, (bytes, bytearray)) else open(start, 'rb').read()
    if hashlib.md5(raw).hexdigest() != START_MD5:
        raise ValueError('expected the Gauntlet start snapshot gauntlet_start.z80 (MD5 %s)' % START_MD5)
    main, blocks = _tape(tapes)
    code, labels = start_code(main, blocks)
    bk = _start_banks(raw)
    if bk[0][HAND_SITE - 0xC000:HAND_SITE - 0xC000 + 3] != bytes.fromhex(TITLE_SITE[1]):
        raise ValueError('Gauntlet start: unexpected bytes at 0x%04X' % HAND_SITE)
    out = _start_with(raw, [(5, CODE - 0x4000, code), (0, HAND_SITE - 0xC000, b'\xC3' + CODE.to_bytes(2, 'little'))])
    if path:
        with open(path, 'wb') as f:
            f.write(out)
    return out


def tape_pages(main, blocks, holes=True):
    """{page: 8K} TAP1 puts in the tape banks with the fix off: the level blocks from LPAGE, the main blocks from MPAGE;
    holes: every byte of site_spans zero, the most TAP1 can leave out there."""
    blob = b''.join(blocks)
    pages = {LPAGE + i // 8192: blob[i:i + 8192].ljust(8192, b'\0') for i in range(0, len(blob), 8192)}
    img = bytearray(main[1])
    if holes:
        for a, n in site_spans():
            img[a - MAIN_AT:a - MAIN_AT + n] = bytes(n)
    pages[MPAGE] = main[0].ljust(8192, b'\0')
    for k in range(0, len(img), 8192):
        pages[MPAGE + 1 + k // 8192] = bytes(img[k:k + 8192]).ljust(8192, b'\0')
    return pages


class _Wait(Exception):
    pass


class _Mem(object):
    """The Next as a CPU sees it: 8K pages through MMU slots; a slot holding $FF reads rom (16K)."""

    def __init__(self, pages, rom, mmu):
        self.pages = {p: bytearray(v) for p, v in pages.items()}
        self.rom, self.mmu = rom, list(mmu)

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = v

    def __getitem__(self, a):
        m = self.mmu[a >> 13]
        return self.rom[a] if m == 0xFF else self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF]

    def __setitem__(self, a, v):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            raise _Wait('write to ROM at %04X' % a)
        self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def flat(self):
        return bytes(self[a] for a in range(0x4000, 0x10000))


GAME_MMU = (0xFF, 0xFF, 10, 11, 4, 5, 0, 1)     # 0x8000 bank 2, 0xC000 bank 0 (7FFD 0xD0)


def _pages_of(banks):
    out = {}
    for b, d in banks.items():
        out[2 * b], out[2 * b + 1] = d[:8192], d[8192:16384]
    return out


def _run(m, pc, stop, regs=None, sp=None, rom=None, waits=(), limit=3_000_000):
    """Run from pc until PC is stop (and SP sp). rom None (the fix off): a PC in the ROM is a tape wait, as is any PC of
    waits. -> the registers."""
    from skoolkit.simutils import PC, SP
    from . import z80n
    sim = _rw()(m, {})              # writes below 0x4000 kept: a page in slot 0 or 1 (a write to the ROM is a _Wait)
    R = sim.registers
    for k, v in (regs or {}).items():
        R[k] = v
    R[PC] = pc
    z80n.install(sim, m.nextreg)
    ops = sim.opcodes
    n = 0
    while not (R[PC] == stop and (sp is None or R[SP] == sp)):
        p = R[PC]
        if p in waits or (rom is None and p < 0x4000 and m.mmu[p >> 13] == 0xFF):
            raise _Wait('waits at 0x%04X' % p)
        ops[m[p]]()
        n += 1
        if n > limit:
            raise _Wait('no end in %d instructions (PC 0x%04X)' % (limit, R[PC]))
    return list(R)


def _build_side(build):
    """(alt ROM image, pages) of the build's .nex: its own e_main and e_load run on them."""
    from . import nxc
    with open(build, 'rb') as f:
        nb = nxc.nex_banks(f.read())
    img = bytearray(16384)
    img[0x2000:] = nb[ALT_PAGE // 2][:8192]
    return bytes(img), _pages_of({b: bytes(v) for b, v in nb.items()})


LOAD_ORDER = [(0x80, 0)] + [(0xC0, n) for n in range(1, NBLK)] + [(0xC0, 1), (0xC0, 2), (0x80, 0), (0xC0, 1)]


def delivery_tests(start, tapes, neg=True, build=None, pages=None):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1, no alt ROM: the fix off) plays every level
    with no tape. start: the tape start (.z80 path or bytes); tapes: [side A, side B]; pages: {page: 8K} of the tape
    banks with the fix off (default tape_pages: the tape's bytes, every byte of site_spans left out); build: the
    painted build's .nex, whose own e_main and e_load then run the same cases for comparison.
    Hand-over: from 0xFF12 (the title snapshot's SP, interrupts on) to 0x8400 with no tape: block 0x81 at 0x73DA, the
    main game at 0x8400 the tape's but for our three sites, nothing else written, interrupts off, the MMU as before; with
    build, the loaded bytes equal the build's but for both sets of sites. Prompt: 0x9203 reaches 0x9221 with no key wait.
    Rewind: 0xB494 returns. Level loads: from 0x9221 (the flag at IY+0x4E) to 0x924A, in LOAD_ORDER (block 0, each
    next, round to block 1, 0x80 to block 0 again): the block at 0xC000, the rest of 0x4000-0xFFFF as before (our
    0x5D00-0x5EFF and the stack apart), the MMU as before; with build, every register but R (and T) and those bytes equal
    the build's. Negative controls: the original start waits for the tape; the original 0x9206 waits for a key and
    0xB494 shows the rewind prompt; FTAB empty keeps the holes; BLKT a page off loads the wrong bytes. -> Counter"""
    from skoolkit.simutils import A, F, SP, IFF
    IY = {10: 0x84, 11: 0x7F}         # the game's IY (0xBDED: LD IY,0x847F)
    raw = start if isinstance(start, (bytes, bytearray)) else open(start, 'rb').read()
    main, blocks = _tape(tapes)
    tp = pages if pages is not None else tape_pages(main, blocks)
    code, labels = start_code(main, blocks)
    image = bytearray(main[1])
    for a, new in our_sites(labels['T_LOAD']):
        image[a - MAIN_AT:a - MAIN_AT + len(new)] = new
    c = collections.Counter()
    bside = _build_side(build) if build else None

    def mem_of(raw_start, rom_pages=None):
        p = _pages_of(_start_banks(raw_start))
        p.update(tp if rom_pages is None else rom_pages)
        return _Mem(p, bytes(16384), GAME_MMU)

    def hand(raw_start):            # -> (memory, list of differences) or (None, None): a tape wait
        m = mem_of(raw_start)
        before = m.flat()
        try:
            R = _run(m, HAND_SITE, MAIN_AT, {SP: 0x5BFE, IFF: 1})
        except _Wait:
            return None, None
        exp = bytearray(before)
        exp[B81_AT - 0x4000:B81_AT - 0x4000 + len(main[0])] = main[0]
        exp[MAIN_AT - 0x4000:MAIN_AT - 0x4000 + len(image)] = image
        after = m.flat()
        bad = ['RAM %04X' % (0x4000 + i) for i in range(len(exp)) if after[i] != exp[i]][:1]
        if R[IFF] or m.mmu != list(GAME_MMU):
            bad.append('interrupts / MMU')
        if bside:
            mb = _Mem(dict(bside[1]), bside[0], GAME_MMU)
            _run(mb, HAND_SITE, MAIN_AT, {SP: 0x5BFE, IFF: 1}, rom=bside[0])
            skip = set()
            for a, n in site_spans((a, len(new)) for a, new in our_sites(labels['T_LOAD'])):
                skip.update(range(a, a + n))
            fb = mb.flat()
            loaded = list(range(B81_AT, B81_AT + len(main[0]))) + list(range(MAIN_AT, MAIN_AT + len(image)))
            if any(after[a - 0x4000] != fb[a - 0x4000] for a in loaded if a not in skip) or mb.mmu != m.mmu or R[IFF] != 0:
                bad.append('against the build\'s e_main')
            return (m, mb), bad
        return (m, None), bad

    ms, d = hand(raw)
    c['hand-over: the main game from pages %d-%d, no tape (RAM, interrupts, MMU%s)' % (
        MPAGE, MPAGE + 4, '; = the build\'s e_main' if bside else '') if d == []
      else 'hand-over %s!' % ('waits for the tape' if d is None else d[:3])] += 1
    if d is None:
        return c
    m, mb = ms
    after = m.flat()

    def prompt(mem):                # 0x9203 -> 0x9221 with no key wait?
        mm = _Mem(mem.pages, mem.rom, mem.mmu)
        try:
            _run(mm, 0x9203, PROMPT[1], dict(IY) | {SP: 0xFFF0}, waits=KEY_WAIT)
            return True
        except _Wait:
            return False

    def rewind(mem):
        mm = _Mem(mem.pages, mem.rom, mem.mmu)
        mm[0xFFEE], mm[0xFFEF] = 0x00, 0xB0
        try:
            _run(mm, REWIND[0], 0xB000, {SP: 0xFFEE}, sp=0xFFF0, waits=KEY_WAIT)
            return True
        except _Wait:
            return False
    c['prompt: 0x9203 reaches 0x9221 with no key wait' if prompt(m) else 'prompt: 0x9203 waits for a key!'] += 1
    c['rewind: 0xB494 returns with no prompt' if rewind(m) else 'rewind: 0xB494 shows the prompt!'] += 1

    def loads(mm, mbb, blkt_off=0):     # -> list of differences over LOAD_ORDER
        bad = []
        sp = 0xFFF0
        for flag, n in LOAD_ORDER:
            pre = mm.flat()
            mm[0x847F + 0x4E] = flag
            regs = dict(IY) | {SP: sp, 8: 0x12, 9: 0x34, A: 0x5A, F: 0x41, IFF: 0}
            try:
                R = _run(mm, PROMPT[1], LOADED, regs, sp=sp)
            except _Wait as e:
                return ['block %d waits (%s)' % (n, e)]
            b = blocks[n]
            exp = bytearray(pre)
            exp[0xC000 - 0x4000:0xD011 - 0x4000] = bytes(0xD011 - 0xC000)    # 0x9222: the game clears 0xC000-0xD010
            exp[0xC000 - 0x4000:0xC000 - 0x4000 + len(b)] = b
            exp[0x847F + 0x4E - 0x4000] = flag
            got = mm.flat()
            ours = range(CODE - 0x4000, CODE_END - 0x4000)
            stack = range(sp - 16 - 0x4000, sp - 0x4000)
            if any(got[i] != exp[i] for i in range(len(exp)) if i not in ours and i not in stack) or mm.mmu != list(GAME_MMU):
                bad.append('block %d (flag %02X)' % (n, flag))
            if mbb is not None:
                mbb[0x847F + 0x4E] = flag
                Rb = _run(mbb, PROMPT[1], LOADED, regs, sp=sp, rom=bside[0])
                gb = mbb.flat()
                if [v for i, v in enumerate(R) if i not in (15, 25)] != [v for i, v in enumerate(Rb) if i not in (15, 25)] \
                        or gb[0xC000 - 0x4000:0xD011 - 0x4000] != got[0xC000 - 0x4000:0xD011 - 0x4000] or mbb.mmu != mm.mmu:
                    bad.append('block %d against the build\'s e_load' % n)
        return bad
    d = loads(_Mem(m.pages, m.rom, m.mmu), _Mem(mb.pages, mb.rom, mb.mmu) if mb else None)
    c['delivery: %d level loads (%d blocks from pages %d-%d, round again after the last), no tape (RAM, MMU%s)' % (
        len(LOAD_ORDER), NBLK, LPAGE, LPAGE + 11, '; registers = the build\'s e_load' if bside else '') if not d
      else 'delivery: %s!' % d[:3]] += 1
    if neg:
        c['negative: the original start waits for the tape' if hand(_start_with(raw, [(0, HAND_SITE - 0xC000, bytes.fromhex(TITLE_SITE[1]))]))[1] is None
          else 'negative: the original start loaded the game!'] += 1
        empty, _ = start_code(main, blocks, fills=False)
        _, d2 = hand(_start_with(raw, [(5, CODE - 0x4000, empty)]))
        c['negative: FTAB empty keeps the holes' if d2 else 'negative: FTAB empty matched!'] += 1
        orig = _Mem(m.pages, m.rom, m.mmu)
        for a in (PROMPT[0], REWIND[0]):
            for i in range(4):
                orig[a + i] = main[1][a - MAIN_AT + i]
        c['negative: the original 0x9206 waits for a key' if not prompt(orig) else 'negative: the original 0x9206 matched!'] += 1
        c['negative: the original 0xB494 shows the rewind prompt' if not rewind(orig) else 'negative: the original 0xB494 matched!'] += 1
        off = _Mem(m.pages, m.rom, m.mmu)
        for i in range(NBLK):
            off[labels['BLKT'] + 5 * i] += 1
        c['negative: BLKT a page off loads other bytes' if loads(off, None) else 'negative: BLKT a page off matched!'] += 1
    return c


def _code_patch(patch, sym, new):
    rc = bytearray(patch.rom_code)
    a = patch.syms[sym] - ROM_ORG
    rc[a:a + len(new)] = new
    return Patch(z80=patch.z80, colours=patch.colours, rom=bytes(rc), steady=patch.steady, blocks=patch.blocks, main=patch.main)


NEG_STOP = {name: 100 for name in ('a shot remains after erase', 'a shot has the wrong colour', 'a shot is missed')}


def negative_patches(patch):
    """Broken builds a verify run on a recording must catch: [(name, patch)]."""
    r = patch.rom_code[patch.syms['e_pre.n_r'] - ROM_ORG + 1]
    return [('a shot remains after erase', _code_patch(patch, 'shotpass.erase', bytes(8))),
            ('a shot has the wrong colour', _code_patch(patch, 'save_shot.colour', bytes((0xF6, 1)))),
            ('a shot is missed', _code_patch(patch, 'shotpass.visible', bytes((0xAF,)))),
            ('a tile\'s palette line is not written', _code_patch(patch, 'onecell.n_pal', b'\x00\x00\x00')),
            ('only half the chains are looked in', _code_patch(patch, 'find.n_bk', b'\xE6\x01')),
            ('a hidden panel cell is shown', _code_patch(patch, 'tilepass.n_vis', b'\xF6\x01')),
            ('the window\'s time is not read during the pass', _code_patch(patch, 'tilepass.n_tick', b'\x00\x00\x00')),
            ('the first copy\'s time is not waited out', _code_patch(patch, 'c1_end.w', b'\x00' * 8)),
            ('R one more after the wait before the copies', _code_patch(patch, 'e_pre.n_r', bytes((0xC6, (r + 1) & 255)))),
            ('the clear leaves 28 MHz', _code_patch(patch, 'e_cl.n_spd', b'\x00\x00\x00'))] + (
        [('a level block is not copied', _code_patch(patch, 'e_load.n_cp', b'\x00\x00'))] if patch.blocks else [])


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    os.makedirs(out, exist_ok=True)
    say('Game      : %s' % name)
    cmap = load_colours(z80)
    if not cmap:
        say('Engine    : gauntlet: no %s beside the snapshot (the build is the painted tiles: there is nothing to build without it)' % COLOURS_NAME)
        say('Result    : FAILED')
        return False
    blocks = main = None
    if getattr(a, 'tape', None):        # the tape: the levels' 31 blocks, and for a start at the title side A's two blocks
        from . import tapeset
        try:
            ts, si = tapeset.load(list(a.tape), tape_sets())
            blocks = level_blocks(ts)
            main = main_blocks(ts)
        except ValueError as e:
            say('Tape      : %s' % e)
            say('Result    : FAILED')
            return False
        say('Tape      : %s: %d level blocks, %d bytes, answered from memory (no "start the tape" wait)%s' % (
            load_profile()['tape_sets'][si]['name'], len(blocks), sum(len(b) for b in blocks),
            '; the main game (%d + %d bytes) handed over from memory after the front end' % (len(main[0]), len(main[1])) if main else ''))
    else:
        say('Tape      : none given: the build asks for the tape when its levels run out (--tape SIDE_B.tzx puts them in)')
    given = os.environ.get('NEXCLASH_ASSETS_FROM')
    if given:
        say('Assets    : %d read back from the recipe\'s export in %s: the builds and the pack made from them' % (
            import_recipe(given), given))
    pack_path = getattr(a, 'pack_path', None) or os.environ.get('NEXCLASH_PACK_PATH') or None
    if pack_path:
        say('Pack path : %s, written into every build (a test build)' % pack_path)
    mk = lambda **k: Patch(z80=z80, colours=cmap, blocks=blocks, main=main, pack_path=pack_path, **k)
    try:
        patch = mk()
        steady = mk(steady=STEADY)
    except ValueError as e:
        say('Engine    : gauntlet: %s' % e)
        say('Result    : FAILED')
        return False
    lines, _ = palette_lines(patch.colours)
    say('Engine    : gauntlet (nothing of the game changes; each cell of the play window the game is about to show -> a painted tile of the '
        'tile layer: %d painted cells, %d palette lines, %d pages)' % (len(patch.want), len(lines), len(patch.planes)))
    ok = True
    plain = os.path.join(out, name + '.nex')
    zt.convert(str(z80), plain, TAIL_ADDR, quiet=True, keep_printer_buffer=True)   # stack in 0x5B00-0x5BFF (tape start)
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    builds = [('Sprites', '_sprites', patch, {}), ('Steady', '_steady', steady, dict(steady=STEADY))]
    if patch.title:                     # Painted scenery's line on: the set-up reads the front end's pages from the pack
        builds += [('Painted', '_painted', mk(painted=True), dict(painted=True)),
                   ('Steady+P', '_steady_painted', mk(steady=STEADY, painted=True), dict(steady=STEADY, painted=True))]
    for label, suffix, pt, kw in builds:
        nex = os.path.join(out, name + suffix + '.nex')
        zt.convert(str(z80), nex, patch=pt, quiet=True)
        bad = boot_check(nex, z80, mk(**kw))
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s%s' % (label, os.path.basename(nex), md5(nex), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
                                         {'Sprites': '', 'Steady': '  (the game at 28 MHz, every update %d frames after the last)' % STEADY,
                                          'Painted': '  (Painted scenery: pk_on 1 in the pack page)',
                                          'Steady+P': '  (both)'}[label]))
    if patch.title:
        from skoolkit.snapshot import Snapshot
        pack, made, pics = picture_pack(z80, patch)
        with open(os.path.join(out, name + '.nxb'), 'wb') as f:
            f.write(pack)
        with open(os.path.join(out, name + '_pack.json'), 'w', newline='\n') as f:
            f.write(json.dumps(dict(file=name + '.nxb', game_id=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC,
                                    sha256=hashlib.sha256(pack).hexdigest(), size=len(pack),
                                    entries=[dict(m, key='0x%08X' % m['key']) for m in made]), indent=1) + '\n')
        say('Pack      : %s  %d bytes, %d pictures, SHA-256 %s  (%s, fits %s)' % (
            name + '.nxb', len(pack), len(made), hashlib.sha256(pack).hexdigest(), PACK_CODEC, PACK_FITS))
        mem = play_view(Snapshot.get(str(z80)))
        pt = mk(painted=True) if pack_path else Patch(z80=z80, colours=cmap, blocks=blocks, main=main, painted=True,
                                                      pack_path='c:/nxc/Gauntlet/Gauntlet (1986)(US Gold).nxb')
        c, timing = setup_cases(pt, pics, pack, mem)
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fail
        say('Pack read : %d set-up cases on a model card, the shared reader\'s own code and the job\'s: %s' % (
            sum(c.values()), 'PASS' if not fail else 'FAIL %s' % fail))
        t, n, calls = timing['the pack: all five pages']
        t0 = timing['Painted scenery off, the pack there'][0]
        say('            the read at start-up, before the title: %d instructions, %d T-states more than with the line off '
            '(%.1f frames at 28 MHz, card time apart), %d card calls; nothing is read in play' % (
                n, t - t0, (t - t0) / (69888 * 8.0), calls))
        if not getattr(a, 'quick', None):
            neg = setup_negatives(pt, pics, pack, mem)
            missed = [k for k, v in neg.items() if v is not True]
            ok = ok and not missed
            say('            negative controls: %d of %d readers with a fault caught%s' % (
                len(neg) - len(missed), len(neg), '; MISSED %s' % missed if missed else ''))
    if patch.title and hashlib.md5(open(z80, 'rb').read()).hexdigest() == START_MD5:
        ts = os.path.join(out, name + '_tape_start.z80')        # the NXC's start (TAP1): our hand-over and level loader
        tape_start(z80, list(a.tape), ts)
        dl = delivery_tests(ts, list(a.tape), build=os.path.join(out, name + '_sprites.nex'))
        ok = ok and not any(k.endswith('!') for k in dl)
        say('Tape start: %s  %s  (hand-over and level loader at 0x%04X)' % (os.path.basename(ts), md5(ts), CODE))
        say('Delivery  : %s' % dict(dl))
        with open(os.path.join(out, name + '_tape_outputs.json'), 'w', newline='\n') as f:
            f.write(json.dumps({'tape': {'start': os.path.basename(ts), 'tape_banks': list(TAPE_BANKS)}}, indent=1) + '\n')
    states = []
    quick = getattr(a, 'quick', None)
    for r in list(getattr(a, 'rzx', None) or []):
        cc, ex, st = verify(patch, r, stop=quick, collect=3)
        states += st
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d updates, %d tile passes, %d cells compared, %d painted cells shown, most distinct tiles in a pass %d, '
            '%d cells left unpainted for want of a free definition, %d frames checked against the visible screen (%d off) -> %s' % (
                os.path.basename(r), cc['frames'], cc['updates'], cc['tile passes'], cc['cells compared'], cc['painted cells shown'],
                cc['most distinct tiles in a pass'], cc['cells left unpainted for want of a free definition'], cc['frames checked'],
                cc['frames a tile is not the screen cell\'s'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Shots     : %d compared, %d slots erased, %d simultaneous at most, %d painted scenery cells under shots' %
            (cc['shots compared'], cc['shots erased'], cc['max simultaneous shots'], cc['painted scenery cells under shots']))
        say('Shot draws: %d wide, %d compact, %d interrupts checked with shots on screen' %
            (cc['wide plots'], cc['compact rock plots'], cc['interrupts with shots checked']))
        say('Pace      : %s  the copies and the clear %d T in the original, the hooks %d T (%+.3f%% of the recording\'s time); an update at most '
            '%d T over, %d T under; %d of %d more than 5000 T off' % (
                os.path.basename(r), cc['T original copies'], cc['T hooks'], 100.0 * (cc['T hooks'] - cc['T original copies']) / max(1, cc['frames'] * LINES * T_LINE),
                cc['most T an update\'s copies take over the original'], cc['most T an update\'s copies take under the original'],
                cc['updates more than 5000 T off the original'], cc['updates']))
        if blocks:
            say('Levels    : %s  %d blocks asked for, %d of them loaded from the tape in the recording and equal to the build\'s' % (
                os.path.basename(r), cc['blocks asked for'], cc['blocks compared with the tape\'s load']))
        cs, exs, _ = verify(steady, r, stop=min(quick or 3000, 3000))
        fs = {k: v for k, v in cs.items() if k.endswith('!')}
        ok = ok and not fs
        say('Steady    : %s  %d frames, %d updates: the hooks and the tile layer as the other build -> %s' % (
            os.path.basename(r), cs['frames'], cs['updates'], 'IDENTICAL' if not fs else 'FAILED %s' % fs))
        if patch.title:                 # Painted scenery's builds: the same hooks, the pack page's pk_on 1
            for label, kw, lim in (('Painted', dict(painted=True), quick), ('Painted+st', dict(painted=True, steady=STEADY),
                                                                             min(quick or 3000, 3000))):
                cp, exp, _ = verify(mk(**kw), r, stop=lim)
                fp = {k: v for k, v in cp.items() if k.endswith('!')}
                ok = ok and not fp
                say('%-10s: %s  %d frames, %d updates -> %s' % (label, os.path.basename(r), cp['frames'], cp['updates'],
                                                               'IDENTICAL' if not fp else 'FAILED %s' % fp))
        for k, v in list(ex.items()) + list(exs.items()):
            if not k.startswith('copy T') and not k.startswith('clear T') and not k.startswith('update T'):
                say('            %s: %s' % (k, str(v)[:300]))
    if patch.title:                     # the hand-over has no recording: its unit case runs from the snapshot itself
        states = states + [title_state(z80)]
    if states:
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.endswith('!')), 'PASS' if not uf else 'FAIL %s' % uf))
    if getattr(a, 'rzx', None):
        r0 = list(a.rzx)[0]
        missed = []
        if patch.title:                 # the game's own hooks never run in the front end's recording (they are proven on the
            negs = [('the main game is not copied', _code_patch(patch, 'e_main.n_cp', b'\x00\x00'))]      # main game's): the hand-over's
            for nm, q in negs:
                if not any(k.endswith('!') for k in unit_tests(q, [title_state(z80)])):
                    missed.append(nm)
        else:
            negs = negative_patches(patch)
            for nm, q in negs:
                cc, _, _ = verify(q, r0, stop=NEG_STOP.get(nm, quick or 2500))
                if (not cc['sprites differ from the original shot drawings!'] if nm in NEG_STOP else not any(k.endswith('!') for k in cc)):
                    missed.append(nm)
        ok = ok and not missed
        say('Negative  : %d broken builds (%s), %d detected%s' % (len(negs), os.path.basename(r0), len(negs) - len(missed),
                                                                 '' if not missed else '; NOT detected: ' + ', '.join(missed)))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


PATCH_VERSION = '1.7'
TAPE_NAMES = ('Gauntlet (1986)(US Gold)(Side A).tzx', 'Gauntlet (1986)(US Gold)(Side B).tzx')
NXC_CHANGE = ('1.7: the front end\'s five painted pages (title, credits, instructions, hero selection, controls) move '
              'out of the patch into the .nxb picture pack beside it, read once at the start; their line is Painted '
              'scenery, off to begin with; without it, or without the pack, the front end shows the game\'s own '
              'screens. The playfield and the panel stay painted. The main line is the standard Colour clash fix | '
              '1.7: needs a .NEXCLASH loader that knows picture packs for Painted scenery')
TOGGLE_BUILDS = (('base', ()), ('steady', ('Steady speed',)), ('painted', (PACK_TOGGLE,)),
                 ('steady_painted', ('Steady speed', PACK_TOGGLE)))


def _fix_off_z80(got):
    """What original_with_pokes returns for the fix off, as the start's .z80: it is that file, or, for a 128K start with
    banks above 7 and room for the tail, the plain .nex, whose banks 0-7 and header (in the stub's bank) make the .z80 again."""
    if got[:8] != b'NextV1.2':
        return got
    from . import nxc
    banks = nxc.nex_banks(got)
    return nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)


def make_nxc(ref_dir, builds, out, published, info=None, proof=None, trainers=None, key=None, name='gauntlet_start'):
    """GAME.nxc 1.7 from the two tape sides: the start is tape_start (our hand-over and level loader; TAP1, applied with
    the fix on and off), the level and main blocks in banks 20-28, nexclash's own builds from auto's folder builds
    (NAME_sprites.nex the base, NAME_steady.nex "Steady speed", NAME_painted.nex "Painted scenery", both in
    NAME_steady_painted.nex; NAME_tape_start.z80), the published 1.6's trainers (or trainers: [(name, [(bank, offset,
    value)])]), ROM1 and INF1/PRF1 text carried, info and proof the fields to set over them; key: (nonce, master) for
    the same file again. INF1's nxb key last, then PAK1. Checked: every build rebuilds exactly, each toggle alone and
    both; the fix off writes the tape start, and delivery_tests passes on the pages it puts in the tape banks against
    the base build's own hooks; the trainers' POKEs miss every span the hand-over writes. -> (path, checks)."""
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    tapes = [os.path.join(ref_dir, n) for n in TAPE_NAMES]
    datas = [open(t, 'rb').read() for t in tapes]
    game = nxc.FileSet(datas, [nxc.kind_of_name(t) for t in tapes])
    pub = open(published, 'rb').read()
    nb = {o: os.path.join(builds, '%s_%s.nex' % (name, {'base': 'sprites'}.get(o, o))) for o, _ in TOGGLE_BUILDS}
    ts = os.path.join(builds, name + '_tape_start.z80')
    inf = nxc.text_fields(pub, b'INF1')
    checks = ['builds: nexclash\'s own (%s)' % ', '.join(os.path.basename(v) for v in nb.values())]
    want_proof = dict(nxc.text_fields(pub, b'PRF1'), **(proof or {}))
    if trainers is None:
        trainers = [(n, p) for _, n, p in nxc.trainers(pub)]
    blocks_t = [nxc.trn1(n, p) for n, p in trainers]
    base_md5 = hashlib.md5(open(nb['base'], 'rb').read()).hexdigest()
    want = {k: v for k, v in inf.items() if k not in ('fix_label',)}
    want.update(version=PATCH_VERSION, nex_md5=base_md5, changes=NXC_CHANGE + nxc.CHANGE_SEP + inf.get('changes', ''))
    want.update(info or {})
    made_info = {k: v for k, v in want.items() if k in nxc.INFO_KEYS}
    summary = {}
    rom = dict(nxc.blocks(pub)[1])[b'ROM1'][0]
    f, _ = nxcout.nxc_make(tapes, nb['base'], dict(file=list(TAPE_NAMES), title='Gauntlet'), made_info, rom=rom,
                           proof=want_proof, trainer_blocks=blocks_t,
                           toggles={'Steady speed': (nb['steady'], False), PACK_TOGGLE: (nb['painted'], False)},
                           rules=None, start=ts, tape_banks=list(TAPE_BANKS), tape_summary=summary,
                           **(dict(nonce=key[0], master=key[1]) if key else {}))
    for k, v in want.items():                           # INF1 fields make does not take, in the published order
        if nxc.text_fields(f, b'INF1').get(k) != v:
            f = nxc.set_field(f, game, k, v)
    got = nxc.text_fields(f, b'INF1')
    if any(got.get(k) != v for k, v in want.items()) or 'fix_label' in got:
        raise ValueError('INF1 not as made: %s' % sorted(k for k, v in want.items() if got.get(k) != v))
    if nxc.text_fields(f, b'PRF1') != want_proof:
        raise ValueError('PRF1 not as made')
    if [(n, [tuple(x) for x in p]) for _, n, p in nxc.trainers(f)] != [(n, [tuple(x) for x in p]) for n, p in trainers]:
        raise ValueError('the trainers are not as given')
    pack = os.path.join(builds, name + '.nxb')
    h = nxb.header(open(pack, 'rb').read())
    if (h['game_id'], h['fits'], h['codec']) != (PACK_GAME_ID, PACK_FITS, PACK_CODEC):
        raise ValueError('%s is not this patch\'s pack' % pack)
    inf1 = nxb.inf1_value(h['game_id'], h['fits'], nxb.pack_toggle(f, PACK_TOGGLE), PACK_BANK)
    f = nxb.set_inf1(f, game, inf1)
    f = nxc.with_pak(f, game)
    if nxb.inf1_of(f) != nxb.parse_inf1(inf1):
        raise ValueError('INF1 nxb is not where a loader reads it')
    for o, tg in TOGGLE_BUILDS:
        if nxc.apply(f, game=game, toggles=list(tg)) != open(nb[o], 'rb').read():
            raise ValueError('the .nxc does not rebuild the %s build' % o)
    checks.append('rebuilds the base, "Steady speed", "%s" and both exactly' % PACK_TOGGLE)
    checks.append('INF1 nxb=%s' % inf1)
    n_tr = len(trainers)
    main, blocks = _tape(tapes)
    code, labels = start_code(main, blocks)
    spans = site_spans((a, len(new)) for a, new in our_sites(labels['T_LOAD']))
    for b, o, _ in nxc.chosen_pokes(f, list(range(1, n_tr + 1))):
        if MPAGE // 2 <= b <= MPAGE // 2 + 2:
            a = MAIN_AT + (2 * b + o // 8192 - MPAGE - 1) * 8192 + o % 8192
            if 2 * b + o // 8192 > MPAGE and any(s <= a < s + n for s, n in spans):
                raise ValueError('a trainer POKE at 0x%04X is in a span the hand-over writes' % a)
    off = _fix_off_z80(nxc.original_with_pokes(f, game, []))                    # the painted graphics off: TAP1 alone
    have = nxc.game_snapshot(nxc.check_key(f, game), game).banks
    if off != open(ts, 'rb').read():
        raise ValueError('the .nxc with the fix off is not the tape start')
    pages = _pages_of({b: bytes(have[b]) for b in TAPE_BANKS})
    held = tape_pages(main, blocks, holes=False)
    left = [MAIN_AT + (p - MPAGE - 1) * 8192 + i for p in range(MPAGE + 1, MPAGE + 5) for i in range(8192)
            if pages[p][i] != held[p][i]]
    if any(pages[p] != held[p] for p in range(LPAGE, MPAGE + 1)) or any(not any(s <= a < s + n for s, n in spans) for a in left):
        raise ValueError('the fix off\'s tape banks differ from the tape outside the spans the hand-over writes')
    dl = delivery_tests(off, tapes, build=nb['base'], pages={p: pages[p] for p in range(LPAGE, MPAGE + 5)})
    if any(k.endswith('!') for k in dl):
        raise ValueError('the .nxc with the fix off: %s' % dict(dl))
    checks.append('fix off: the hand-over and %d level loads = the build\'s e_main and e_load (%d bytes TAP1 leaves out, all '
                  'in the spans the hand-over writes), %d negatives' % (len(LOAD_ORDER), len(left),
                                                                     sum(v for k, v in dl.items() if k.startswith('negative'))))
    checks.append('tape: %s' % summary)
    with open(out, 'wb') as g:
        g.write(f)
    return out, checks


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 6 and sys.argv[1] == 'nxc':
        path, checks = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
        data = open(path, 'rb').read()
        print('wrote %s %d bytes MD5 %s' % (path, len(data), hashlib.md5(data).hexdigest()))
        print('\n'.join(checks))
    else:
        print('python -m nexclash.gauntlet nxc REFERENCE_DIR BUILDS OUT.nxc PUBLISHED.nxc   (BUILDS: auto\'s output from '
              'gauntlet_start.z80 and both tape sides)')

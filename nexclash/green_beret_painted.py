"""Green Beret: "Painted scenery", the owner's painted stages and stage intros on Layer 2 (a toggle over 1.3).

    python -m nexclash.green_beret_painted build BUILD_DIR PAINT_DIR [-o OUT]
        BUILD_DIR holds green_beret_sprites_loading.nex and green_beret_enhanced_loading.nex (auto --nex);
        PAINT_DIR the owner's pictures (green_beret_stage1_missile_base_painted.png ... and the unpainted
        green_beret_stage1_missile_base.png with its layout). Writes OUT/green_beret_painted_loading.nex and
        OUT/green_beret_enhanced_painted_loading.nex: each colour build plus the same bytes (the toggle).

Layer 2 and the stage store (asm/green_beret_painted.asm has the whole design): each picture is cut into 8 x 8
blocks of Layer 2 colour indices (64 bytes, 128 to a page) and a column-major map (2 bytes a block); every page
of them is ZX0-packed into pages 40-51, which are zero in both colour builds of 1.3, and unpacked at run time
into pages the build does not load (58-70). The palette is every colour of the eight pictures on the Next's
9-bit palette, index 0 the global transparent colour (0xE3): a pixel set to 0 shows the ULA.
auto builds these outputs itself when the pictures are beside the snapshot (green_beret.auto, present()).
verify() runs the toggle's own hook code at every hook event of a recording of the original on a model Next and
reads Layer 2 back against the painting after every update (the record's verify, through auto).
The rocket noses: the owner's stage 1 has the background where the noses stand (blocks x 187-188, 202-203,
217-218, 232-233, rows 7-8); nose() puts the game's own nose there, its ink in the darkest colour of his
painted rocket below and the inside in his rocket's light colour.
"""
import collections
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ASM = os.path.join(_HERE, '..', 'asm', 'green_beret_painted.asm')

STAGES = ('stage1_missile_base', 'stage2_harbour', 'stage3_bridge', 'stage4_prison_camp')
INTROS = ('stage_intro_1_missile_base', 'stage_intro_2_harbour', 'stage_intro_3_bridge',
          'stage_intro_4_prison_camp')
PAINTED = ['green_beret_%s_painted.png' % n for n in STAGES + INTROS]
ORIGINAL = 'green_beret_stage1_missile_base.png'
ORIGINAL_LAYOUT = 'green_beret_stage1_missile_base_layout.json'
NOSES = (187, 202, 217, 232)             # stage 1: the noses' first block column; rows 7-8, 2 blocks wide
LEVELS = [v * 255 // 7 for v in range(8)]
TRANSPARENT = 0xE3                        # NR 0x14 (1.3 leaves it at reset)

CODE_PAGE = 39
DATA_PAGES = tuple(range(40, 46))         # zero in both colour builds of 1.3 (46-47: the run-time UNDO list)
ROM_FREE = (0x3CB0, 0x3D00)               # alt ROM bytes 0xFF in both, past each build's hook range
ROM48_PAGE = 95                           # z80tonex.ROM48_BANK's upper half: the stub copies it whole into the
                                          # alt ROM, then the build's hook range (0x386E to its register block)
STAGE_BLK, STAGE_MAP = 61, 68             # run time: the stage's blocks (7 pages) and map (3 pages)
INTRO_BLK, INTRO_MAP = 58, 60
DIR, PAL, PARKREF = 0x1A00, 0x1C00, 0x1E00
PARK = (27, 30, 24, 64)                   # buffer columns 27-29, lines 24-63 (screen 128-167): AF12's copy
PARK_FFB1 = 960

# game sites: (address, original bytes, opcode, trampoline)
SITES = ((0xA38C, 'cdb9a9', 0xCD, 't_pre'),
         (0xAEC6, 'cd60ab', 0xCD, 't_shot'), (0xB061, 'cd60ab', 0xCD, 't_shot'), (0xB404, 'cd60ab', 0xCD, 't_shot'),
         (0xAC8A, 'ed7b3c', 0xC3, 't_shend'), (0xAD03, 'ed7b3c', 0xC3, 't_shend'),
         (0x6416, 'cd3664', 0xCD, 't_txt'), (0x6425, 'cd3664', 0xCD, 't_txt'),
         (0x64EF, '75edb0', 0xC3, 't_wipe'),
         (0x6644, 'cd5266', 0xCD, 't_col'))


def snap(c):
    return tuple(LEVELS[min(7, max(0, round(v * 7 / 255)))] for v in c[:3])


def nine_bit(c):
    r, g, b = (min(7, round(v * 7 / 255)) for v in c[:3])
    return (r << 5) | (g << 2) | (b >> 1), b & 1


# ---------------------------------------------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------------------------------------------

def _rgb(path):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    w, h = im.size
    p = im.load()
    return [[snap(p[x, y]) for x in range(w)] for y in range(h)]


def original_ink(paint_dir):
    """Stage 1's unpainted picture -> rows of 0/1 (ink) per pixel; None where a block's ink and paper match."""
    from PIL import Image
    im = Image.open(os.path.join(paint_dir, ORIGINAL)).convert('RGB')
    lay = json.load(open(os.path.join(paint_dir, ORIGINAL_LAYOUT)))
    pal = [(0, 0, 0), (0, 0, 215), (215, 0, 0), (215, 0, 215), (0, 215, 0), (0, 215, 215), (215, 215, 0),
           (215, 215, 215), (0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255), (0, 255, 0), (0, 255, 255),
           (255, 255, 0), (255, 255, 255)]
    w, h = im.size
    p = im.load()
    bits = [[None] * w for _ in range(h)]
    for b in lay['blocks']:
        a = b['attribute']
        br = 8 if a & 64 else 0
        ink, paper = pal[(a & 7) + br], pal[((a >> 3) & 7) + br]
        if ink == paper:
            continue
        for y in range(8):
            for x in range(8):
                v = p[b['pixel_x'] + x, b['pixel_y'] + y]
                bits[b['pixel_y'] + y][b['pixel_x'] + x] = 1 if v == ink else 0
    return bits


def nose(pic, ink):
    """The four noses into stage 1's painting (rows 56-71): the original's ink pixels in the darkest colour his
    rocket uses below them, the pixels the nose's outline encloses in his rocket's commonest light colour."""
    out = [row[:] for row in pic]
    report = []
    for bx in NOSES:
        x0, x1 = bx * 8, bx * 8 + 16
        below = collections.Counter()
        dark = collections.Counter()
        for y in range(72, 88):
            for x in range(x0, x1):
                if ink[y][x] == 1:
                    dark[pic[y][x]] += 1
                elif ink[y][x] == 0:
                    below[pic[y][x]] += 1
        line = min(dark, key=lambda c: (sum(c), -dark[c]))
        fill_candidates = [c for c, _ in below.most_common() if c != line]
        fill = max(fill_candidates[:3], key=sum) if fill_candidates else line
        # outside: 4-connected to the area's top, left or right edge through non-ink pixels
        out_px = set()
        todo = [(x, 56) for x in range(x0, x1)] + [(x0, y) for y in range(56, 72)] + [(x1 - 1, y) for y in range(56, 72)]
        while todo:
            x, y = todo.pop()
            if (x, y) in out_px or not (x0 <= x < x1 and 56 <= y < 72) or ink[y][x] == 1:
                continue
            out_px.add((x, y))
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        n_line = n_fill = 0
        for y in range(56, 72):
            for x in range(x0, x1):
                if ink[y][x] == 1:
                    out[y][x] = line
                    n_line += 1
                elif (x, y) not in out_px:
                    out[y][x] = fill
                    n_fill += 1
        report.append({'blocks': [bx, bx + 1], 'line': line, 'fill': fill, 'line_px': n_line, 'fill_px': n_fill})
    return out, report


def read_pictures(paint_dir):
    pics = [_rgb(os.path.join(paint_dir, f)) for f in PAINTED]
    for i, n in enumerate(STAGES):
        h, w = len(pics[i]), len(pics[i][0])
        if h != 144 or w % 8:
            raise ValueError('%s is %dx%d: the stage pictures are 144 high, a multiple of 8 wide' % (PAINTED[i], w, h))
    for i in range(4, 8):
        if (len(pics[i]), len(pics[i][0])) != (192, 256):
            raise ValueError('%s: the intro screens are 256 x 192' % PAINTED[i])
    ink = original_ink(paint_dir)
    pics[0], noses = nose(pics[0], ink)
    return pics, ink, noses


def palette(pics):
    cnt = collections.Counter(c for pic in pics for row in pic for c in row)
    cols = sorted(cnt, key=lambda c: -cnt[c])
    for c in cols:
        if nine_bit(c)[0] == TRANSPARENT:
            raise ValueError('colour %s is the transparent colour 0xE3' % (c,))
    if len(cols) > 255:
        raise ValueError('%d colours: Layer 2 has 255' % len(cols))
    return cols, {c: i + 1 for i, c in enumerate(cols)}


def blocks_and_map(pic, index):
    """-> (block bytes, 64 each, by first use), map bytes (column-major, 2 bytes a block, a column never split
    over a page), rows, columns, columns per map page."""
    rows, cols = len(pic) // 8, len(pic[0]) // 8
    seen = {}
    order = []
    m = []
    for c in range(cols):
        for r in range(rows):
            b = bytes(index[pic[r * 8 + y][c * 8 + x]] for y in range(8) for x in range(8))
            if b not in seen:
                seen[b] = len(order)
                order.append(b)
            m.append(seen[b])
    cpp = 8192 // (rows * 2)
    pages = []
    for p0 in range(0, cols, cpp):
        pg = bytearray()
        for c in range(p0, min(cols, p0 + cpp)):
            for r in range(rows):
                pg += m[c * rows + r].to_bytes(2, 'little')
        pages.append(bytes(pg))
    return b''.join(order), pages, rows, cols, cpp, len(order)


def park_reference(ink):
    """Stage 1's original ground where AF12 parks the truck (FFB1 960): buffer lines 24-63, columns 27-29 ->
    120 bytes. World x = 2*(960-112) + screen x - 16."""
    c0, c1, l0, l1 = PARK
    out = bytearray()
    for line in range(l0, l1):
        y = 104 + line - 32
        for c in range(c0, c1):
            v = 0
            for b in range(8):
                x = 2 * (PARK_FFB1 - 112) + c * 8 + b - 16
                bit = ink[y][x]
                if bit is None:
                    raise ValueError('park reference: no ink known at (%d, %d)' % (x, y))
                v = v << 1 | bit
            out.append(v)
    return bytes(out)


# ---------------------------------------------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------------------------------------------

def assemble(work):
    """asm -> (rom bytes at ROM_FREE[0], page 39 code, symbols)."""
    sys.path.insert(0, os.path.join(_HERE, '..', 'tools', 'sjasmplus'))
    import sjasm
    exe = sjasm.bundled()
    os.makedirs(work, exist_ok=True)
    r = subprocess.run([exe, '--nologo', '--msg=war', '--sym=gbp.sym', os.path.abspath(ASM)], cwd=work,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('sjasmplus: ' + r.stdout + r.stderr)
    syms = {}
    for line in open(os.path.join(work, 'gbp.sym')):
        k, _, v = line.partition(': EQU ')
        if v:
            syms[k.strip()] = int(v.strip(), 16)
    return open(os.path.join(work, 'gbp_rom.bin'), 'rb').read(), open(os.path.join(work, 'gbp_page.bin'), 'rb').read(), syms


def zx0(data):
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return nxc.zx0(data)


def build_pages(paint_dir, work):
    """-> ({page: 8192 bytes}, rom bytes, symbols, info)."""
    pics, ink, noses = read_pictures(paint_dir)
    cols, index = palette(pics)
    rom, code, syms = assemble(work)
    if len(rom) > ROM_FREE[1] - ROM_FREE[0]:
        raise ValueError('trampolines %d bytes, room for %d' % (len(rom), ROM_FREE[1] - ROM_FREE[0]))
    page = bytearray(8192)
    page[:len(code)] = code
    data = bytearray()
    chunk_lists = []
    info = {'colours': len(cols), 'noses': noses, 'pictures': []}
    for p, pic in enumerate(pics):
        blk, maps, rows, ncols, cpp, nblocks = blocks_and_map(pic, index)
        stage = p < 4
        blk_pg, map_pg = (STAGE_BLK, STAGE_MAP) if stage else (INTRO_BLK, INTRO_MAP)
        if len(blk) > (STAGE_MAP - STAGE_BLK if stage else INTRO_MAP - INTRO_BLK) * 8192 or \
                len(maps) > (3 if stage else 1):
            raise ValueError('%s: too many blocks for its store' % PAINTED[p])
        chunks = []
        for i in range(0, len(blk), 8192):
            chunks.append((blk_pg + i // 8192, blk[i:i + 8192]))
        for i, mp in enumerate(maps):
            chunks.append((map_pg + i, mp))
        lst = []
        npacked = 0
        storage = []
        for dest, raw in chunks:
            packed = zx0(raw)
            npacked += len(packed)
            off = len(data)
            if off + len(packed) > len(DATA_PAGES) * 8192:
                raise ValueError('packed data past page %d' % DATA_PAGES[-1])
            data += packed
            spans = []
            cursor = off
            while cursor < len(data):
                page_index, page_offset = divmod(cursor, 8192)
                page_number = DATA_PAGES[page_index]
                length = min(8192 - page_offset, len(data) - cursor)
                spans.append(dict(bank=page_number // 2, offset=(page_number % 2) * 8192 + page_offset,
                                  length=length))
                cursor += length
            storage.append(dict(spans=spans, destination_page=dest, decoded_length=len(raw)))
            lst.append((dest, DATA_PAGES[0] + off // 8192, 0xC000 + off % 8192))
        chunk_lists.append(lst)
        e = DIR + p * 16
        page[e - 0x0000] = rows
        page[e + 1] = 32 if stage else 0
        page[e + 2:e + 4] = ncols.to_bytes(2, 'little')
        page[e + 4:e + 6] = cpp.to_bytes(2, 'little')
        page[e + 6] = blk_pg
        page[e + 7] = map_pg
        page[e + 8] = rows * 2
        info['pictures'].append({'file': PAINTED[p], 'blocks': nblocks, 'columns': ncols, 'rows': rows,
                                 'raw': len(blk) + sum(map(len, maps)),
                                 'packed': npacked, 'chunks': storage})
    if len(data) > len(DATA_PAGES) * 8192:
        raise ValueError('packed pictures %d bytes, room for %d' % (len(data), len(DATA_PAGES) * 8192))
    at = DIR + 8 * 16
    for p, lst in enumerate(chunk_lists):
        page[DIR + p * 16 + 9:DIR + p * 16 + 11] = at.to_bytes(2, 'little')
        for dest, src, addr in lst:
            page[at:at + 4] = bytes([dest, src]) + addr.to_bytes(2, 'little')
            at += 4
        page[at] = 0
        at += 1
    if at > PAL:
        raise ValueError('chunk lists overrun the palette')
    page[PAL] = len(cols) + 1
    q = PAL + 1
    for c in [(255, 0, 255)] + cols:
        hi, lo = nine_bit(c)
        if c == (255, 0, 255):
            hi, lo = TRANSPARENT, 1
        page[q:q + 2] = bytes([hi, lo])
        q += 2
    if q > PARKREF:
        raise ValueError('palette overruns the park reference')
    ref = park_reference(ink)
    page[PARKREF:PARKREF + len(ref)] = ref
    if syms['page_code_end'] > 0x1600:
        raise ValueError('code overruns SNAP')
    pages = {CODE_PAGE: bytes(page)}
    for i, pg in enumerate(DATA_PAGES):
        pages[pg] = bytes(data[i * 8192:(i + 1) * 8192]).ljust(8192, b'\0')
    info['packed'] = len(data)
    info['palette'] = ['%02X%02X' % nine_bit(c) for c in cols]
    return pages, rom, syms, info


# ---------------------------------------------------------------------------------------------------------------
# The .nex
# ---------------------------------------------------------------------------------------------------------------

BANK_ORDER = [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112))


def nex_banks(d):
    """-> {16K bank: offset of its bytes in the file} (banks stored last, in the NEX order)."""
    present = [i for i in range(112) if d[18 + i]]
    lst = [b for b in BANK_ORDER if b in present]
    start = len(d) - len(lst) * 16384
    return {b: start + i * 16384 for i, b in enumerate(lst)}


def page_offset(banks, page):
    return banks[page // 2] + (page & 1) * 8192


def ram_offset(banks, addr):
    bank = {0x4000: 5, 0x8000: 2, 0xC000: 0}[addr & 0xC000]
    return banks[bank] + (addr & 0x3FFF)


def changes(nex, pages, rom, syms):
    """-> {file offset: new byte}: the toggle. Refuses a site or page not as 1.3 left it."""
    d = bytearray(nex)
    banks = nex_banks(d)
    out = {}
    for addr, old, op, tramp in SITES:
        o = ram_offset(banks, addr)
        if d[o:o + 3] != bytes.fromhex(old):
            raise ValueError('site %04X holds %s, not %s' % (addr, d[o:o + 3].hex(), old))
        for k, v in enumerate(bytes([op]) + syms[tramp].to_bytes(2, 'little')):
            out[o + k] = v
    hook = page_offset(banks, 24) + ROM_FREE[0] - 0x2000          # the build's hook page: copied only to its end
    o = page_offset(banks, ROM48_PAGE) + ROM_FREE[0] - 0x2000      # Sinclair's ROM, copied whole into the alt ROM
    for at in (hook, o):
        if any(b != 0xFF for b in d[at:at + ROM_FREE[1] - ROM_FREE[0]]):
            raise ValueError('alt ROM 0x%04X-0x%04X not free' % ROM_FREE)
    for k, v in enumerate(rom):
        out[o + k] = v
    for pg, data in pages.items():
        o = page_offset(banks, pg)
        if any(d[o:o + 8192]):
            raise ValueError('page %d not empty in this build' % pg)
        for k, v in enumerate(data):
            if v:
                out[o + k] = v
    return out


def apply(nex, ch):
    d = bytearray(nex)
    for o, v in ch.items():
        d[o] = v
    return bytes(d)


def build(build_dir, paint_dir, out, name='green_beret', say=print):
    """BUILD_DIR's NAME_sprites_loading.nex and NAME_enhanced_loading.nex (auto with the loading screen) + the toggle
    -> OUT/NAME_painted_loading.nex and OUT/NAME_enhanced_painted_loading.nex; the toggle's bytes the same on both and
    none of them a byte Enhanced changes. -> info (MD5s, sizes)."""
    import hashlib
    work = os.path.join(out, 'asm')
    pages, rom, syms, info = build_pages(paint_dir, work)
    res = []
    for src, dst in ((name + '_sprites_loading.nex', name + '_painted_loading.nex'),
                     (name + '_enhanced_loading.nex', name + '_enhanced_painted_loading.nex')):
        nex = open(os.path.join(build_dir, src), 'rb').read()
        ch = changes(nex, pages, rom, syms)
        res.append((nex, ch))
        new = apply(nex, ch)
        open(os.path.join(out, dst), 'wb').write(new)
        info[dst] = hashlib.md5(new).hexdigest()
        say('Painted   : %s  %s  (%d bytes the toggle changes)' % (dst, info[dst], len(ch)))
    (b0, c0), (b1, c1) = res
    if c0 != c1:
        raise ValueError('the toggle differs between the two colour builds')
    both = {i for i in c0 if b0[i] != b1[i]}
    if both:
        raise ValueError('the toggle writes %d bytes Enhanced changes' % len(both))
    info['toggle_bytes'] = len(c0)
    json.dump(info, open(os.path.join(out, name + '_painted_info.json'), 'w'), indent=1)
    return info


def present(paint_dir):
    """True when the owner's pictures are all in paint_dir (auto builds the painted outputs then)."""
    return all(os.path.exists(os.path.join(paint_dir, f)) for f in PAINTED + [ORIGINAL, ORIGINAL_LAYOUT])


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.green_beret_painted',
                                 description='Green Beret: the painted stages as a toggle over the 1.3 builds.')
    ap.add_argument('cmd', choices=['build'])
    ap.add_argument('build_dir', help="auto's output folder (NAME_sprites_loading.nex, NAME_enhanced_loading.nex)")
    ap.add_argument('paint_dir', help="the owner's painted pictures")
    ap.add_argument('-o', '--out', default='.')
    ap.add_argument('--name', default='green_beret')
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    info = build(a.build_dir, a.paint_dir, a.out, a.name)
    print(json.dumps({k: v for k, v in info.items() if k != 'palette'}, indent=1))


# ---------------------------------------------------------------------------------------------------------------
# Verify: the hooks' own code run at every event of a recording of the original (rzx.trace), on a model Next.
# Each hook must hand the game back exactly what the original has at that point (registers but R, memory), and
# Layer 2 must read back as the painting at the game's scroll position after every update (the read-back).
# ---------------------------------------------------------------------------------------------------------------

PC_, SP_, IFF_ = 24, 12, 26
CMP = [i for i in range(28) if i not in (13, 15, 24, 25)]   # all but MEMPTR, R, PC (the stop address), T
GAME_PAGES = ((0x4000, 10), (0x6000, 11), (0x8000, 4), (0xA000, 5), (0xC000, 0), (0xE000, 1))


class NextMem:
    """64K as the processor sees it through MMU slots 0-7 (0xFF in slots 0-1: the alt ROM)."""

    def __init__(self, rom, pages):
        self.rom = rom
        self.pages = pages
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]

    def page(self, n):
        p = self.pages.get(n)
        if p is None:
            p = self.pages[n] = bytearray(8192)
        return p

    def __getitem__(self, a):
        s = self.mmu[a >> 13]
        if s == 0xFF:
            return self.rom[a]
        return self.page(s)[a & 0x1FFF]

    def __setitem__(self, a, v):
        s = self.mmu[a >> 13]
        if s != 0xFF:
            self.page(s)[a & 0x1FFF] = v

    def __len__(self):
        return 65536


class NextRegs:
    def __init__(self, mem):
        self.mem = mem
        self.nr = {7: 0, 0x43: 0x20, 0x69: 0, 0x16: 0, 0x12: 8}
        self.clip = [0, 255, 0, 191]
        self.ci = 0
        self.pal = [0] * 512
        self.pi = 0
        self.sel = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mem.mmu[reg - 0x50] = val
        elif reg == 0x1C and val & 1:
            self.ci = 0
        elif reg == 0x18:
            self.clip[self.ci & 3] = val
            self.ci += 1
        elif reg == 0x40:
            self.pi = val * 2
        elif reg == 0x44 and (self.nr.get(0x43, 0) & 0x70) == 0x10:
            self.pal[self.pi % 512] = val
            self.pi += 1

    def read_port(self, regs, port):
        if port & 0xFFFF == 0x253B:
            v = self.nr.get(self.sel, 0)
            return (v & 3) << 4 | (v & 3) if self.sel == 7 else v
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFFFF == 0x243B:
            self.sel = value


ROWOFF = [((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + c for y in range(192) for c in range(32)]


def _layer2(pages):
    """Layer 2 as rows of 256 bytes (pages 52-57)."""
    data = b''.join(bytes(pages.get(52 + i, bytes(8192))) for i in range(6))
    return [data[y * 256:(y + 1) * 256] for y in range(192)]


def verify(nex_path, paint_dir, rzx_path, stop=None, say=None):
    """-> (Counter, examples). Failure keys end in '!'."""
    from skoolkit.simulator import Simulator
    from .dizzy6 import _rw_simulator
    from . import rzx as RZ, z80n
    d = open(nex_path, 'rb').read()
    banks = nex_banks(d)
    rom = bytes(d[banks[47]:banks[47] + 16384])
    pages = {}
    for pg in (CODE_PAGE,) + DATA_PAGES:
        pages[pg] = bytearray(d[page_offset(banks, pg):page_offset(banks, pg) + 8192])
    import tempfile
    with tempfile.TemporaryDirectory() as work:
        rom_code, code, syms = assemble(work)
    if bytes(pages[CODE_PAGE][:len(code)]) != code or rom[ROM_FREE[0]:ROM_FREE[0] + len(rom_code)] != rom_code:
        raise ValueError('%s does not hold this asm/green_beret_painted.asm' % nex_path)
    pics, ink, noses = read_pictures(paint_dir)
    cols, index = palette(pics)
    import numpy as np
    pidx = [[bytes(index[c] for c in row) for row in pic] for pic in pics]
    parr = [np.array([list(r) for r in p], dtype=np.uint8) for p in pidx]
    ref = park_reference(ink)
    mem = NextMem(rom, pages)
    ns = NextRegs(mem)
    sim = _rw_simulator()(mem, {})        # writes below 0x4000 kept: page 39 at slot 0
    sim.int_active = 0
    sim.set_tracer(ns)
    z80n.install(sim, ns.nextreg)
    R = sim.registers
    ops = sim.opcodes
    cnt = collections.Counter()
    ex = collections.defaultdict(list)
    st = {'snap': None, 'text': set()}

    def bad(key, what):
        cnt[key] += 1
        if len(ex[key]) < 5:
            ex[key].append(what)

    def run(o, entry, push, stop_pcs, limit=3_000_000):
        m = o.memory
        for base, pg in GAME_PAGES:
            mem.page(pg)[:] = bytes(m[base:base + 8192])
        mem.mmu[:] = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        regs = list(o.registers)
        R[:] = type(R)(R.typecode, regs) if hasattr(R, 'typecode') else regs
        if push is not None:
            R[SP_] = (R[SP_] - 2) & 0xFFFF
            mem[R[SP_]] = push & 255
            mem[(R[SP_] + 1) & 0xFFFF] = push >> 8
        R[PC_] = entry
        n = 0
        while R[PC_] not in stop_pcs:
            ops[mem[R[PC_]]]()
            n += 1
            if n > limit:
                return None, n
        cnt['hook instructions'] += n
        cnt['longest hook (instructions)'] = max(cnt['longest hook (instructions)'], n)
        return list(R), n

    def game_ram():
        return b''.join(bytes(mem.page(pg)) for _b, pg in GAME_PAGES)

    def expect_same(o, key, after, ram_before, sp_after=None, pc_after=None):
        if after is None:
            bad(key + ' never returned!', o.registers[PC_])
            return False
        exp = list(o.registers)
        if sp_after is not None:
            exp[SP_] = sp_after
        diffs = [i for i in CMP if after[i] != exp[i]]
        if diffs:
            bad(key + ' registers!', (diffs, [after[i] for i in diffs], [exp[i] for i in diffs]))
        ram = game_ram()
        if ram != ram_before:
            k = [i for i in range(len(ram)) if ram[i] != ram_before[i]][:8]
            bad(key + ' game memory!', ['%04X' % (0x4000 + i) for i in k])
        return True

    def v_mode_play():
        return mem.page(CODE_PAGE)[syms['v_mode']] == 3

    def window_check(o, key, clip=(16, 239, 32, 175)):
        import numpy as np
        m = o.memory
        s = m[0xFFB1] | m[0xFFB2] << 8
        stage = m[0xFFDF] & 3
        if not ns.nr.get(0x69, 0) & 0x80:
            bad(key + ' Layer 2 off in play!', s)
            return
        S = ns.nr.get(0x16, 0)
        if S != (2 * (s - 112) - 16) & 255:
            bad(key + ' scroll!', (s, S))
        if ns.clip != list(clip):
            bad(key + ' clip!', list(ns.clip))
        if ns.nr.get(0x12) != 26:
            bad(key + ' Layer 2 bank!', ns.nr.get(0x12))
        L2 = l2_array()
        w0 = 2 * (s - 112) - 16
        xs = np.arange(16, 240)
        got = L2[32:176][:, (xs + S) & 255]
        pic = parr[stage]
        if w0 + 16 < 0 or w0 + 240 > pic.shape[1]:
            bad(key + ' view outside the picture!', s)
            return
        exp = pic[:, w0 + 16:w0 + 240]
        diff = got != exp
        cnt[key + ' read-back pixels'] += 224 * 144
        if not diff.any():
            return
        ys, xi = np.nonzero(diff)
        wrong = opened = 0
        for y, i in zip(ys + 32, xi):
            x = int(i) + 16
            if got[y - 32, i] == 0 and ((stage == 0 and s == PARK_FFB1 and 216 <= x < 240 and 128 <= y < 168)
                                       or (w0 + x, int(y)) in st['text']):
                opened += 1
                continue
            wrong += 1
            if wrong <= 3:
                bad(key + ' read-back!', (s, stage, x, int(y), int(got[y - 32, i]), int(exp[y - 32, i])))
        cnt[key + ' opened (park, text)'] += opened

    def l2_array():
        import numpy as np
        return np.frombuffer(b''.join(bytes(pages.get(52 + i, bytes(8192))) for i in range(6)), dtype=np.uint8).reshape(192, 256)

    def on(pc, o):
        import numpy as np
        m = o.memory
        cnt['events'] += 1
        s = m[0xFFB1] | m[0xFFB2] << 8
        if pc == 0xA38C:
            ram = game_ram_from(o)
            after, n = run(o, syms['t_pre'], 0xA38F, {0xA9B9})
            cnt['pre'] += 1
            cnt['pre instructions'] += n
            if expect_same(o, 'pre', after, ram_push(ram, o, 0xA38F), sp_after=(o.registers[SP_] - 2) & 0xFFFF):
                if 112 <= s:
                    window_check(o, 'pre')
                    cnt['pre checked'] += 1
        elif pc in (0xAEC6, 0xB061, 0xB404):
            ram = game_ram_from(o)
            st['snap'] = (bytes(m[0x4000:0x5800]), s)
            hl = o.registers[6] << 8 | o.registers[7]
            st['obj'] = ('%04X' % pc, '%04X' % hl, bytes(m[hl:hl + 4]).hex(), m[0xAC0C], m[0xAC90])
            after, n = run(o, syms['t_shot'], pc + 3, {0xAB60})
            cnt['shot'] += 1
            expect_same(o, 'shot', after, ram_push(ram, o, pc + 3), sp_after=(o.registers[SP_] - 2) & 0xFFFF)
        elif pc in (0xAC8A, 0xAD03):
            ram = game_ram_from(o)
            sp = m[0xA13C] | m[0xA13D] << 8
            ret = m[sp] | m[(sp + 1) & 0xFFFF] << 8
            after, n = run(o, syms['t_shend'], None, {ret})
            cnt['shot end'] += 1
            if expect_same(o, 'shot end', after, ram, sp_after=(sp + 2) & 0xFFFF) and st['snap'] and \
                    ns.nr.get(0x69, 0) & 0x80 and 112 <= s:
                import numpy as np
                before, s0 = st['snap']
                now = bytes(m[0x4000:0x5800])
                S = ns.nr.get(0x16, 0)
                L2 = l2_array()
                b0 = np.unpackbits(np.frombuffer(before, dtype=np.uint8)[ROWOFF].reshape(192, 32), axis=1)
                b1 = np.unpackbits(np.frombuffer(now, dtype=np.uint8)[ROWOFF].reshape(192, 32), axis=1)
                ch = (b0 != b1)[32:176, 16:240]
                n = int(ch.sum())
                if n:
                    cnt['shot pixels changed'] += n
                    got = L2[32:176][:, (np.arange(16, 240) + S) & 255]
                    miss = ch & (got != 0)
                    if miss.any():
                        ys, xs = np.nonzero(miss)
                        pg = mem.page(CODE_PAGE)
                        rect = [pg[syms[k]] for k in ('v_c0', 'v_c1', 'v_y0', 'v_y1')]
                        cy, cx = np.nonzero(ch)
                        bad('shot pixel not shown!', (s, int(xs[0]) + 16, int(ys[0]) + 32, int(miss.sum()), 'rect', rect,
                                                      'changed x %d-%d y %d-%d' % (cx.min() + 16, cx.max() + 16, cy.min() + 32, cy.max() + 32),
                                                      'object', st['obj']))
                st['snap'] = None
        elif pc in (0x6416, 0x6425):
            ram = game_ram_from(o)
            after, n = run(o, syms['t_txt'], pc + 3, {0x6436})
            cnt['text'] += 1
            if expect_same(o, 'text', after, ram_push(ram, o, pc + 3), sp_after=(o.registers[SP_] - 2) & 0xFFFF):
                hl = o.registers[6] << 8 | o.registers[7]
                row, col = (hl >> 8 & 0x18) | (hl >> 5 & 7), hl & 31
                if 112 <= s and 4 <= row < 22 and 2 <= col < 30 and 0x4000 <= hl < 0x5800 and v_mode_play():
                    cnt['text cells opened in play'] += 1
                    if len(ex['text cell (example)']) < 5:
                        ex['text cell (example)'].append((s, row, col, '%04X' % hl))
                    w0 = 2 * (s - 112) - 16
                    for y in range(row * 8, row * 8 + 8):
                        for x in range(col * 8, col * 8 + 8):
                            st['text'].add((w0 + x, y))
        elif pc == 0x64EF:
            ram = game_ram_from(o)
            sim2 = Simulator(bytearray(bytes(m[0:65536])), {})
            regs = list(o.registers)
            sim2.registers[:] = type(sim2.registers)(sim2.registers.typecode, regs) if hasattr(sim2.registers, 'typecode') else regs
            sp = o.registers[SP_]
            ret = m[sp] | m[(sp + 1) & 0xFFFF] << 8
            while sim2.registers[PC_] != ret:
                sim2.opcodes[sim2.memory[sim2.registers[PC_]]]()
            after, n = run(o, syms['t_wipe'], None, {ret})
            cnt['wipe'] += 1
            exp = list(sim2.registers)
            if after is None or [after[i] for i in CMP] != [exp[i] for i in CMP]:
                bad('wipe registers!', None if after is None else [i for i in CMP if after[i] != exp[i]])
            if game_ram() != bytes(sim2.memory[0x4000:0x10000]):
                bad('wipe game memory!', None)
            if ns.nr.get(0x69, 0) & 0x80:
                bad('wipe left Layer 2 on!', s)
            st['text'] = set()
        elif pc == 0x6644:
            ram = game_ram_from(o)
            after, n = run(o, syms['t_col'], 0x6647, {0x6652}, limit=20_000_000)
            cnt['column'] += 1
            if expect_same(o, 'column', after, ram_push(ram, o, 0x6647), sp_after=(o.registers[SP_] - 2) & 0xFFFF):
                col = ((m[0x6DF7] | m[0x6DF8] << 8) + 1) & 31
                if ns.clip[1] != (255 if s == 0 and col >= 29 else col * 8 + 7):
                    bad('column clip!', (col, list(ns.clip)))
                if s == 0:
                    x2 = ns.clip[1]          # the revealed part: Layer 2 drawn by then up to the clip
                    dif = l2_array()[:, :x2 + 1] != parr[4 + (m[0xFFDF] & 3)][:, :x2 + 1]
                    wrong = int(dif.sum())
                    cnt['intro read-back pixels'] += 192 * (x2 + 1)
                    if wrong:
                        ys, xs = np.nonzero(dif)
                        bad('intro read-back!', (m[0xFFDF] & 3, wrong, 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max())))
                    if ns.nr.get(0x16, 0) != 0:
                        bad('intro scroll!', ns.nr.get(0x16))
                elif s == 112:
                    window_check(o, 'reveal', clip=(16, col * 8 + 7, 32, 175))

    def game_ram_from(o):
        return bytes(o.memory[0x4000:0x10000])

    def ram_push(ram, o, ret):
        sp = (o.registers[SP_] - 2) & 0xFFFF
        r = bytearray(ram)
        for k, v in ((sp, ret & 255), ((sp + 1) & 0xFFFF, ret >> 8)):
            if k >= 0x4000:
                r[k - 0x4000] = v
        return bytes(r)

    RZ.trace(rzx_path, [0xA38C, 0xAEC6, 0xB061, 0xB404, 0xAC8A, 0xAD03, 0x6416, 0x6425, 0x64EF, 0x6644], on, stop=stop)
    return cnt, ex


if __name__ == '__main__':
    main()

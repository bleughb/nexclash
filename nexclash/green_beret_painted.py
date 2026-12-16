"""Green Beret: "Painted scenery", Jon Attree's painted stages and stage intros on Layer 2 (a toggle over 1.3).

    python -m nexclash.green_beret_painted build BUILD_DIR PAINT_DIR [-o OUT]
        BUILD_DIR holds green_beret_sprites_loading.nex and green_beret_enhanced_loading.nex (auto --nex);
        PAINT_DIR Jon Attree's pictures (green_beret_stage1_missile_base_painted.png ... and the unpainted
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
The rocket noses: Jon Attree's stage 1 has the background where the noses stand (blocks x 187-188, 202-203,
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
READER_PAGE = 40                          # the picture pack's reader, its path and its state (bank 20's lower page)
PACK_BUF = 72                             # run time: the reader's buffer (NXB_BUF), pages 72-79: an entry below 64K
CL_STAGE, CL_INTRO = 0x1A80, 0x1AB0       # the chunk lists the hooks make from the entry in each buffer

# The picture pack (docs/formats/NXB.md): kind 0 = stage n (1-4), kind 1 = stage n's intro, kind 2 number 0 = the
# palette every picture uses; codec CODEC (below).
PACK_SYSTEM = 'spectrum-next'
PACK_GAME_ID = 'green-beret-1986'
PACK_FITS = 'green-beret.stages.1'
PACK_TOGGLE = 'Painted scenery'
CODEC = 'nxc.layer2-blocks8-zx0@1'
KEY_PALETTE = 2 * 65536
ROM_FREE = (0x3CB0, 0x3D00)               # alt ROM bytes 0xFF in both, past each build's hook range
ROM48_PAGE = 95                           # z80tonex.ROM48_BANK's upper half: the stub copies it whole into the
                                          # alt ROM, then the build's hook range (0x386E to its register block)
STAGE_BLK, STAGE_MAP = 61, 68             # run time: the stage's blocks (7 pages) and map (3 pages)
INTRO_BLK, INTRO_MAP = 58, 60
DIR, PARKREF = 0x1A00, 0x1E00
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
    exe = sjasm.find()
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


# ---------------------------------------------------------------------------------------------------------------
# The pack's entries: codec nxc.layer2-blocks8-zx0@1 (docs/formats/NXB.md)
# ---------------------------------------------------------------------------------------------------------------

def pack_key(p):
    """Picture p (0-3 stage p+1, 4-7 its intro) -> its key in the pack."""
    return (0 if p < 4 else 65536) + (p % 4) + 1


ENTRY_HEAD = 5                            # rows, columns (2), block pages, map pages; then a u16 length a stream


def encode_entry(blk, maps, rows, cols, pack=None):
    """A picture's blocks (64 bytes each) and map pages -> the entry: its geometry, then a ZX0 stream for each 8K of
    blocks and each map page, every stream at most 8K (the hooks read a stream through two pages from where it
    starts)."""
    pack = pack or zx0
    raw = [blk[i:i + 8192] for i in range(0, len(blk), 8192)] + list(maps)
    streams = [pack(r) for r in raw]
    for s in streams:
        if not 1 <= len(s) <= 8192:
            raise ValueError('a stream of %d bytes: 1 to 8192' % len(s))
    nblk = (len(blk) + 8191) // 8192
    head = bytes([rows]) + cols.to_bytes(2, 'little') + bytes([nblk, len(maps)])
    return head + b''.join(len(s).to_bytes(2, 'little') for s in streams) + b''.join(streams), raw


def decode_entry(data):
    """-> (rows, cols, [block page bytes], [map page bytes]), or ValueError when the entry breaks the codec."""
    from .nxc import unzx0
    if len(data) < ENTRY_HEAD:
        raise ValueError('shorter than its head')
    rows, cols, nblk, nmap = data[0], int.from_bytes(data[1:3], 'little'), data[3], data[4]
    n = nblk + nmap
    at = ENTRY_HEAD + 2 * n
    if not n or len(data) < at:
        raise ValueError('no streams, or shorter than its lengths')
    out = []
    for i in range(n):
        k = int.from_bytes(data[ENTRY_HEAD + 2 * i:ENTRY_HEAD + 2 * i + 2], 'little')
        if not 1 <= k <= 8192 or at + k > len(data):
            raise ValueError('stream %d: %d bytes' % (i, k))
        page = unzx0(bytes(data[at:at + k]), 8192)
        if not page or len(page) > 8192:
            raise ValueError('stream %d gives %d bytes' % (i, len(page)))
        out.append(page)
        at += k
    if at != len(data):
        raise ValueError('the lengths do not add up to the entry')
    return rows, cols, out[:nblk], out[nblk:]


def palette_entry(cols):
    """The palette's entry: a count, then each colour's two bytes as NEXTREG 0x44 takes them; index 0 the global
    transparent colour (0xE3), so a pixel set to 0 shows the ULA."""
    out = bytearray([(len(cols) + 1) & 255, TRANSPARENT, 1])
    for c in cols:
        out += bytes(nine_bit(c))
    return bytes(out)


def picture_entry(p, pic, index, what):
    """Picture p (0-3 a stage, 4-7 its intro) as rows of colours, index {colour: Layer 2 index} -> (its entry, the
    streams' raw pages, rows, columns, columns per map page, distinct blocks, raw bytes), refused unless it fits the
    hooks' store and the reader's buffer."""
    blk, maps, rows, ncols, cpp, nblocks = blocks_and_map(pic, index)
    stage = p < 4
    if len(blk) > (STAGE_MAP - STAGE_BLK if stage else INTRO_MAP - INTRO_BLK) * 8192 or len(maps) > (3 if stage else 1):
        raise ValueError('%s: too many blocks for its store' % what)
    entry, raw = encode_entry(blk, maps, rows, ncols)
    if len(entry) > 65535:              # nxb_load reads an entry below 64K into the buffer
        raise ValueError('%s: its entry is %d bytes, the buffer takes 65535' % (what, len(entry)))
    return entry, raw, rows, ncols, cpp, nblocks, len(blk) + sum(map(len, maps))


def dir_entry(p, rows, ncols):
    """Picture p's 11 bytes in page 39's directory: rows, the first screen line, columns, columns per map page, its
    store's block and map pages, a map column's bytes, its chunk list. Only its size decides them."""
    stage = p < 4
    cpp = 8192 // (rows * 2)
    return (bytes([rows, 32 if stage else 0]) + ncols.to_bytes(2, 'little') + cpp.to_bytes(2, 'little') +
            bytes((STAGE_BLK, STAGE_MAP) if stage else (INTRO_BLK, INTRO_MAP)) + bytes([rows * 2]) +
            (CL_STAGE if stage else CL_INTRO).to_bytes(2, 'little'))


def build_pages(paint_dir, work):
    """-> ({page: 8192 bytes}, rom bytes, symbols, info, {key: entry bytes}). The pages are the hooks' code page and
    the reader's page; the pictures go in the pack, one entry each, and the palette in an entry of its own."""
    pics, ink, noses = read_pictures(paint_dir)
    cols, index = palette(pics)
    rom, code, syms = assemble(work)
    if len(rom) > ROM_FREE[1] - ROM_FREE[0]:
        raise ValueError('trampolines %d bytes, room for %d' % (len(rom), ROM_FREE[1] - ROM_FREE[0]))
    page = bytearray(8192)
    page[:len(code)] = code
    entries = {KEY_PALETTE: palette_entry(cols)}
    made = [dict(key=KEY_PALETTE, kind=2, number=0, what='the palette every picture uses (%d colours)' % len(cols),
                 **{'from': list(PAINTED)})]
    info = {'colours': len(cols), 'noses': noses, 'pictures': []}
    for p, pic in enumerate(pics):
        entry, raw, rows, ncols, cpp, nblocks, size = picture_entry(p, pic, index, PAINTED[p])
        entries[pack_key(p)] = entry
        made.append(dict(key=pack_key(p), kind=0 if p < 4 else 1, number=p % 4 + 1,
                         what=('stage %d' if p < 4 else "stage %d's intro") % (p % 4 + 1), **{'from': [PAINTED[p]]}))
        page[DIR + p * 16:DIR + p * 16 + 11] = dir_entry(p, rows, ncols)
        info['pictures'].append({'file': PAINTED[p], 'blocks': nblocks, 'columns': ncols, 'rows': rows,
                                 'raw': size, 'packed': len(entry), 'key': '0x%08X' % pack_key(p),
                                 'streams': len(raw)})
    ref = park_reference(ink)
    page[PARKREF:PARKREF + len(ref)] = ref
    if syms['page_code_end'] > 0x1600:
        raise ValueError('code overruns SNAP')
    if syms['BUF'] != PACK_BUF or syms['READER'] != READER_PAGE:
        raise ValueError('asm/green_beret_painted.asm: BUF %d, READER %d; this module says %d, %d' % (
            syms['BUF'], syms['READER'], PACK_BUF, READER_PAGE))
    pages = {CODE_PAGE: bytes(page), READER_PAGE: reader_page(work, syms)}
    made.sort(key=lambda m: m['key'])
    info['packed'] = sum(len(v) for v in entries.values())
    info['palette'] = ['%02X%02X' % nine_bit(c) for c in cols]
    info['made'] = made
    return pages, rom, syms, info, entries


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
    held = sorted(set(banks) & set(range(PACK_BUF // 2, PACK_BUF // 2 + 4)))
    if held:
        raise ValueError('the build lists bank(s) %s: the reader\'s buffer (pages %d-%d) must be memory no build loads'
                         % (held, PACK_BUF, PACK_BUF + 7))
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


def reader_page(work, syms, path=None):
    """Page READER_PAGE: the pack's reader (lib/nxb_reader.asm) and this game's job for it, its CRC-32 tables, the
    pack it reads (game_id, fits, codec: any other is refused), and a test build's path (none in a release build: the
    loader writes it)."""
    from . import nxb
    code = open(os.path.join(work, 'gbp_reader.bin'), 'rb').read()
    return bytes(nxb.reader_page(code, syms, 0xE000, (PACK_GAME_ID, PACK_FITS, CODEC), path))


def write_pack(entries, made, path=None):
    """The picture pack: (its bytes, made with each entry's offset, length and CRC-32), checked as a tool checks it,
    every picture's entry decoded as the codec says; written to path too."""
    from . import nxb
    data, rows = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, CODEC, entries, made)
    for k in entries:
        if k != KEY_PALETTE:
            decode_entry(nxb.entry(data, k))
    if path:
        with open(path, 'wb') as f:
            f.write(data)
    return data, rows


REBUILD = ('python nexclash.py auto green_beret.z80 --nex, Jon Attree\'s pictures beside the snapshot: writes '
           'green_beret.nxb beside the builds (NEXCLASH_PACK_PATH=PATH: a test build that carries the path)')


def build(build_dir, paint_dir, out, name='green_beret', say=print, pack_path=None):
    """BUILD_DIR's NAME_sprites_loading.nex and NAME_enhanced_loading.nex (auto with the loading screen) + the toggle
    -> OUT/NAME_painted_loading.nex and OUT/NAME_enhanced_painted_loading.nex, and the pictures' pack OUT/NAME.nxb;
    the toggle's bytes the same on both and none of them a byte Enhanced changes. pack_path (a test build only, for a
    loader that does not write it): the pack's path written into the build. -> info (MD5s, sizes)."""
    import hashlib
    work = os.path.join(out, 'asm')
    from . import nxb
    pages, rom, syms, info, entries = build_pages(paint_dir, work)
    made = info.pop('made')
    pack, made = write_pack(entries, made, os.path.join(out, name + '.nxb'))
    if pack_path:
        pages[READER_PAGE] = reader_page(work, syms, pack_path)
        say('Pack path : %s (a test build: the path is in it)' % pack_path)
    info['pack'] = nxb.declare(pack, made, PACK_TOGGLE, READER_PAGE // 2, REBUILD, pack_path)
    say('Pack      : %s  %d bytes, %d entries, SHA-256 %s' % (name + '.nxb', len(pack), len(entries),
                                                              hashlib.sha256(pack).hexdigest()))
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
    shown = dict(info, pack={k: v for k, v in info['pack'].items() if k != 'data'})
    shown['pack']['sha256'] = hashlib.sha256(pack).hexdigest()
    json.dump(shown, open(os.path.join(out, name + '_painted_info.json'), 'w'), indent=1)
    return info


def present(paint_dir):
    """True when Jon Attree's pictures are all in paint_dir (auto builds the painted outputs then)."""
    return all(os.path.exists(os.path.join(paint_dir, f)) for f in PAINTED + [ORIGINAL, ORIGINAL_LAYOUT])


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.green_beret_painted',
                                 description='Green Beret: the painted stages as a toggle over the 1.3 builds, their '
                                             'pictures in the picture pack; the recipe\'s assets both ways.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='the toggle and the pack from Jon Attree\'s paintings')
    b.add_argument('build_dir', help="auto's output folder (NAME_sprites_loading.nex, NAME_enhanced_loading.nex)")
    b.add_argument('paint_dir', help="Jon Attree's painted pictures")
    b.add_argument('-o', '--out', default='.')
    b.add_argument('--name', default='green_beret')
    e = sub.add_parser('export', help="the pack's entries as the recipe's files")
    e.add_argument('nxb')
    e.add_argument('folder')
    i = sub.add_parser('import', help='the recipe\'s files (changed or not) back: the .nxc and the .nxb rebuilt')
    for x, h in (('nxc', 'the patch'), ('nxb', 'its pack'), ('game', 'the original the patch is for'),
                 ('folder', "the recipe's files")):
        i.add_argument(x, help=h)
    i.add_argument('-o', '--out', required=True, help='a folder for the rebuilt pair (same names)')
    r = sub.add_parser('roundtrip', help='export, import unchanged, rebuild: byte for byte; then one real edit')
    for x in ('nxc', 'nxb', 'game'):
        r.add_argument(x)
    a = ap.parse_args(argv)
    if a.cmd == 'build':
        os.makedirs(a.out, exist_ok=True)
        info = build(a.build_dir, a.paint_dir, a.out, a.name)
        print(json.dumps({k: v for k, v in info.items() if k not in ('palette', 'pack')}, indent=1))
        return 0
    if a.cmd == 'export':
        for k, f in export_assets(open(a.nxb, 'rb').read(), a.folder).items():
            print('%-28s %s' % (k, os.path.join(a.folder, f)))
        return 0
    read = [open(x, 'rb').read() for x in (a.nxc, a.nxb, a.game)]
    if a.cmd == 'import':
        f, pk, changed = rebuild(read[0], read[2], read[1], a.folder)
        os.makedirs(a.out, exist_ok=True)
        for src, data in ((a.nxc, f), (a.nxb, pk)):
            with open(os.path.join(a.out, os.path.basename(src)), 'wb') as out:
                out.write(data)
        print('changed: %s; .nxc %s, .nxb %s' % (', '.join(changed) or 'nothing', 'unchanged' if f == read[0] else
                                                  'rebuilt', 'unchanged' if pk == read[1] else 'rebuilt'))
        return 0
    import tempfile
    with tempfile.TemporaryDirectory() as work:
        bad = roundtrip(read[0], read[2], read[1], work)
    print('Round trip: %s' % ('FAILED %s' % bad if bad else 'PASSED'))
    return 1 if bad else 0


# ---------------------------------------------------------------------------------------------------------------
# The recipe's assets: every entry of the pack, both ways (codec CODEC, docs/formats/NXB.md). Export: each picture
# as a PNG of its colours, the palette as a strip of 8 x 8 swatches. Import: the same files, changed or not, encoded
# again as the build encodes Jon Attree's pictures; unchanged, they give the pack byte for byte. Nothing in the .nxc
# depends on a picture but its size (dir_entry), so an import that keeps every size leaves the .nxc as it is.
# ---------------------------------------------------------------------------------------------------------------

ASSETS = ['stage1-missile-base', 'stage2-harbour', 'stage3-bridge', 'stage4-prison-camp',
          'stage-intro-1-missile-base', 'stage-intro-2-harbour', 'stage-intro-3-bridge', 'stage-intro-4-prison-camp']
PALETTE_ASSET = 'layer2-palette'
OWNER = 'nxc.nxb-entry@1'


def colour_of(pair):
    """A palette entry's two bytes (NEXTREG 0x44) -> the colour (each channel one of LEVELS)."""
    hi, lo = pair
    return LEVELS[hi >> 5], LEVELS[(hi >> 2) & 7], LEVELS[(hi & 3) << 1 | lo & 1]


def palette_colours(data):
    """The palette's entry -> its colours, index 1 on (index 0 is the transparent colour)."""
    n = data[0] or 256
    if len(data) != 1 + 2 * n or data[1:3] != bytes((TRANSPARENT, 1)):
        raise ValueError('the palette entry is %d bytes for %d colours, or its index 0 is not 0xE3' % (len(data), n))
    return [colour_of(data[1 + 2 * i:3 + 2 * i]) for i in range(1, n)]


def entry_picture(data, cols):
    """A picture's entry and the palette's colours -> rows of colours."""
    rows, ncols, blks, maps = decode_entry(data)
    blk, m = b''.join(blks), b''.join(maps)
    if len(m) != rows * ncols * 2:
        raise ValueError('its map holds %d bytes for %d x %d blocks' % (len(m), ncols, rows))
    out = [[None] * (ncols * 8) for _ in range(rows * 8)]
    for c in range(ncols):
        for r in range(rows):
            b = int.from_bytes(m[(c * rows + r) * 2:(c * rows + r) * 2 + 2], 'little') * 64
            if b + 64 > len(blk):
                raise ValueError('its map names block %d of %d' % (b // 64, len(blk) // 64))
            for y in range(8):
                row = out[r * 8 + y]
                for x in range(8):
                    i = blk[b + y * 8 + x]
                    if not 1 <= i <= len(cols):
                        raise ValueError('a pixel of index %d: the palette has 1 to %d' % (i, len(cols)))
                    row[c * 8 + x] = cols[i - 1]
    return out


def _png(path, rows):
    from PIL import Image
    im = Image.new('RGB', (len(rows[0]), len(rows)))
    im.putdata([c for row in rows for c in row])
    im.save(path)


def export_assets(pack, folder):
    """The pack's every entry as the recipe's files in folder -> {asset ID: file name}."""
    from . import nxb
    os.makedirs(folder, exist_ok=True)
    cols = palette_colours(nxb.entry(pack, KEY_PALETTE))
    _png(os.path.join(folder, PALETTE_ASSET + '.png'),
         [[c for c in cols for _ in range(8)] for _ in range(8)])
    out = {PALETTE_ASSET: PALETTE_ASSET + '.png'}
    for p, a in enumerate(ASSETS):
        _png(os.path.join(folder, a + '.png'), entry_picture(nxb.entry(pack, pack_key(p)), cols))
        out[a] = a + '.png'
    return out


def import_assets(pack, folder):
    """The recipe's files in folder (changed or not) -> (the new pack, made, [asset IDs whose entries changed]).
    The palette strip gives each index its colour: a colour changed there changes it in every picture, and a picture
    may use any of its colours (or, where the strip changed one, the colour it had). A picture keeps its size."""
    from . import nxb
    from PIL import Image
    old = palette_colours(nxb.entry(pack, KEY_PALETTE))
    im = Image.open(os.path.join(folder, PALETTE_ASSET + '.png')).convert('RGB')
    w, h = im.size
    if h != 8 or w % 8 or not 8 <= w <= 255 * 8:
        raise ValueError('%s.png is %d x %d: a strip of 8 x 8 swatches, 1 to 255 of them' % (PALETTE_ASSET, w, h))
    px = im.load()
    cols = []
    for i in range(w // 8):
        sw = {px[i * 8 + x, y] for x in range(8) for y in range(8)}
        c = snap(px[i * 8, 0])
        if len(sw) != 1 or c != px[i * 8, 0][:3]:
            raise ValueError('%s.png swatch %d: one colour of the Next\'s 512, 8 x 8' % (PALETTE_ASSET, i + 1))
        if nine_bit(c)[0] == TRANSPARENT:
            raise ValueError('%s.png swatch %d is the transparent colour 0xE3' % (PALETTE_ASSET, i + 1))
        cols.append(c)
    if len(set(cols)) != len(cols):
        raise ValueError('%s.png: a colour is in two swatches' % PALETTE_ASSET)
    index = {c: i + 1 for i, c in enumerate(cols)}
    for i, c in enumerate(old[:len(cols)]):
        if c != cols[i] and c not in index:
            index[c] = i + 1            # a colour the strip changed: the pictures' pixels of it follow
    entries = {KEY_PALETTE: palette_entry(cols)}
    changed = [PALETTE_ASSET] if entries[KEY_PALETTE] != nxb.entry(pack, KEY_PALETTE) else []
    made = [dict(key=KEY_PALETTE, kind=2, number=0, what='the palette every picture uses (%d colours)' % len(cols),
                 **{'from': [PALETTE_ASSET + '.png']})]
    for p, a in enumerate(ASSETS):
        rows, ncols = decode_entry(nxb.entry(pack, pack_key(p)))[:2]
        pic = _rgb(os.path.join(folder, a + '.png'))
        if (len(pic), len(pic[0])) != (rows * 8, ncols * 8):
            raise ValueError('%s.png is %d x %d: it must stay %d x %d' % (a, len(pic[0]), len(pic), ncols * 8, rows * 8))
        missing = sorted({c for row in pic for c in row} - set(index))
        if missing:
            raise ValueError('%s.png uses %d colour(s) not in %s.png, such as %s' % (
                a, len(missing), PALETTE_ASSET, missing[:3]))
        entry = picture_entry(p, pic, index, a + '.png')[0]
        entries[pack_key(p)] = entry
        if entry != nxb.entry(pack, pack_key(p)):
            changed.append(a)
        made.append(dict(key=pack_key(p), kind=0 if p < 4 else 1, number=p % 4 + 1,
                         what=('stage %d' if p < 4 else "stage %d's intro") % (p % 4 + 1), **{'from': [a + '.png']}))
    made.sort(key=lambda m: m['key'])
    data, made = write_pack(entries, made)
    return data, made, changed


def rebuild(patch, game, pack, folder):
    """The pair rebuilt from the recipe's files in folder with the original game -> (.nxc, .nxb, changed asset
    IDs). The .nxc is the patch itself when every picture keeps its size (page 39's directory, checked against the
    patch's own Painted scenery build); a size change is refused: rebuild from the paintings (auto)."""
    from . import nxc, nxb
    new, _made, changed = import_assets(pack, folder)
    build = nxc.apply(patch, game=game, toggles=[PACK_TOGGLE])
    banks = nex_banks(build)
    page = build[page_offset(banks, CODE_PAGE):page_offset(banks, CODE_PAGE) + 8192]
    for p in range(8):
        rows, ncols = decode_entry(nxb.entry(new, pack_key(p)))[:2]
        if page[DIR + p * 16:DIR + p * 16 + 11] != dir_entry(p, rows, ncols):
            raise ValueError('%s: the patch\'s directory does not hold this size' % ASSETS[p])
    return patch, new, changed


def roundtrip(patch, game, pack, work, say=print):
    """Export every entry, import them all unchanged, rebuild: the .nxc and the .nxb must come back byte for byte.
    Then one real edit (a block of stage 1 to another palette colour): only that entry changes, it decodes to the
    edited picture, and the .nxc stays. -> list of failures."""
    import hashlib
    from . import nxb
    bad = []
    folder = os.path.join(work, 'export')
    files = export_assets(pack, folder)
    f2, p2, changed = rebuild(patch, game, pack, folder)
    say('Round trip: %d entries exported (%s), imported unchanged: .nxc %s, .nxb %s, changed %s' % (
        len(files), ', '.join(sorted(files.values())), 'identical' if f2 == patch else 'DIFFERS',
        'identical' if p2 == pack else 'DIFFERS', changed or 'none'))
    if f2 != patch or p2 != pack or changed:
        bad.append('unchanged import')
    edit = os.path.join(work, 'edit')
    export_assets(pack, edit)
    cols = palette_colours(nxb.entry(pack, KEY_PALETTE))
    pic = _rgb(os.path.join(edit, ASSETS[0] + '.png'))
    want = next(c for c in cols if c != pic[0][0])
    for y in range(8):
        for x in range(8):
            pic[y][x] = want
    _png(os.path.join(edit, ASSETS[0] + '.png'), pic)
    f3, p3, changed = rebuild(patch, game, pack, edit)
    back = entry_picture(nxb.entry(p3, pack_key(0)), cols)
    others = all(nxb.entry(p3, k) == nxb.entry(pack, k) for k in [KEY_PALETTE] + [pack_key(p) for p in range(1, 8)])
    say('Edit      : stage 1\'s first block painted another palette colour: changed %s, the entry decodes to the '
        'edited picture: %s, other entries identical: %s, .nxc %s, .nxb SHA-256 %s' % (
            changed, back == pic, others, 'identical' if f3 == patch else 'DIFFERS',
            hashlib.sha256(p3).hexdigest()[:16]))
    if changed != [ASSETS[0]] or back != pic or not others or f3 != patch or nxb.tool_check(
            p3, PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, [CODEC]):
        bad.append('edit')
    pal = os.path.join(work, 'palette')
    export_assets(pack, pal)
    new = next(c for c in ((r, g, b) for r in LEVELS for g in LEVELS for b in LEVELS)
               if c not in cols and nine_bit(c)[0] != TRANSPARENT)
    strip = [[c for c in [new] + cols[1:] for _ in range(8)] for _ in range(8)]
    _png(os.path.join(pal, PALETTE_ASSET + '.png'), strip)
    f4, p4, changed = rebuild(patch, game, pack, pal)
    cols4 = palette_colours(nxb.entry(p4, KEY_PALETTE))
    follow = all(entry_picture(nxb.entry(p4, pack_key(p)), cols4) == [[new if c == cols[0] else c for c in row]
                 for row in entry_picture(nxb.entry(pack, pack_key(p)), cols)] for p in range(8))
    same = all(nxb.entry(p4, pack_key(p)) == nxb.entry(pack, pack_key(p)) for p in range(8))
    say('Palette   : swatch 1 %s -> %s: changed %s, every picture follows it: %s, picture entries identical: %s, '
        '.nxc %s' % (cols[0], new, changed, follow, same, 'identical' if f4 == patch else 'DIFFERS'))
    if changed != [PALETTE_ASSET] or not follow or not same or f4 != patch:
        bad.append('palette edit')
    return bad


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
        self.nr = {7: 0, 0x43: 0x20, 0x69: 0, 0x16: 0, 0x12: 8, 0x0A: 0x01, 0x8C: 0x80}   # automap off, alt ROM on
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
            if 0x50 <= self.sel <= 0x57:
                return self.mem.mmu[self.sel - 0x50]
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


TEST_PATH = 'c:/nxc/Green Beret (1986)(Imagine)/Green Beret (1986)(Imagine)[a2][a2].nxb'


def verify(nex_path, paint_dir, rzx_path, stop=None, say=None, pack=None, damage=()):
    """-> (Counter, examples). Failure keys end in '!'. pack: the .nxb's bytes on the model's card (default: NAME.nxb
    beside the .nex; b'' none; one with another game_id, fits or codec is refused, so none), at the path the build
    carries, or else written into the reader's page as a loader writes it. damage: pictures (0-7) whose entries are spoilt on the card (one byte flipped): those show the game's
    own scenery, the others theirs."""
    from skoolkit.simulator import Simulator
    from .sk import _rw_simulator
    from . import rzx as RZ, z80n, esxsim, nxb
    d = open(nex_path, 'rb').read()
    banks = nex_banks(d)
    rom = bytes(d[banks[47]:banks[47] + 16384])
    pages = {}
    for pg in (CODE_PAGE, READER_PAGE):
        pages[pg] = bytearray(d[page_offset(banks, pg):page_offset(banks, pg) + 8192])
    import tempfile
    with tempfile.TemporaryDirectory() as work:
        rom_code, code, syms = assemble(work)
        reader = reader_page(work, syms)
    rd = pages[READER_PAGE]
    path_at = nxb.READER_PATH
    if bytes(pages[CODE_PAGE][:len(code)]) != code or rom[ROM_FREE[0]:ROM_FREE[0] + len(rom_code)] != rom_code or \
            bytes(rd[:path_at]) != reader[:path_at] or bytes(rd[path_at + 256:]) != reader[path_at + 256:]:
        raise ValueError('%s does not hold this asm/green_beret_painted.asm' % nex_path)
    if pack is None:
        folder = os.path.dirname(os.path.abspath(nex_path))
        found = [f for f in os.listdir(folder) if f.lower().endswith('.nxb')]
        if len(found) != 1:
            raise ValueError('pack: give it, or have one .nxb beside %s' % nex_path)
        pack = open(os.path.join(folder, found[0]), 'rb').read()
    path = bytes(rd[path_at:path_at + 256]).split(b'\0')[0].decode('latin-1')
    if not path:
        path = TEST_PATH
        rd[path_at:path_at + 256] = (path.encode() + bytes(256))[:256]
    card_pack = bytearray(pack)
    missing = set()
    if not pack:
        missing = set(range(8))
    elif tuple(nxb.header(pack)[k] for k in ('game_id', 'fits', 'codec')) != (PACK_GAME_ID, PACK_FITS, CODEC):
        missing = set(range(8))         # another game's pack, or one this build does not read: the reader refuses it
    for p in damage:
        at, n, _crc = nxb.find(pack, pack_key(p))
        card_pack[at + n // 2] ^= 0x20
        missing.add(p)
    card = esxsim.Card({path: bytes(card_pack)} if pack else {})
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
        got = card.read_bytes
        while R[PC_] not in stop_pcs:
            if R[PC_] == 0x0008 and mem.mmu[0] == 0xFF:
                card.rst8(R, mem, ns.nr)          # the reader's card call (RST 8)
                continue
            ops[mem[R[PC_]]]()
            n += 1
            if n > limit:
                return None, n
        cnt['hook instructions'] += n
        cnt['longest hook (instructions)'] = max(cnt['longest hook (instructions)'], n)
        if ns.nr.get(0x0A, 0) & 0x10 or ns.nr.get(0x8C, 0) & 0x80 == 0:
            bad('automap or alternate ROM not as the game has them after a hook!', (entry, ns.nr.get(0x0A), ns.nr.get(0x8C)))
        if card.read_bytes != got:                # a hook that read the card: where, how much, how long
            m = o.memory
            # the intro (its wall revealed, FFB1 = 0), the stage's first view revealed (the column hook, FFB1 = 112),
            # or play (any other hook: the game scrolling); only the first two are pauses the game makes itself
            where = 'intro' if not (m[0xFFB1] | m[0xFFB2] << 8) else 'first view' if entry == syms['t_col'] else 'play'
            card.hooks.append((where, entry, m[0xFFDF] & 3, card.read_bytes - got, n))
            k = 'card reads at the %s' % where
            cnt[k] += 1
            cnt['longest %s hook with a card read (instructions)' % where] = max(
                cnt['longest %s hook with a card read (instructions)' % where], n)
        else:
            cnt['longest hook without a card read (instructions)'] = max(
                cnt['longest hook without a card read (instructions)'], n)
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
        if stage in missing:                  # no picture for this stage: the game's own scenery
            cnt[key + ' without a picture'] += 1
            if ns.nr.get(0x69, 0) & 0x80:
                bad(key + ' Layer 2 on with no picture!', (s, stage))
            return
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
                pic = 4 + (m[0xFFDF] & 3) if s == 0 else m[0xFFDF] & 3
                if pic in missing and s in (0, 112):
                    cnt['column without a picture'] += 1
                    if ns.nr.get(0x69, 0) & 0x80:
                        bad('column Layer 2 on with no picture!', (s, pic, col))
                elif ns.clip[1] != (255 if s == 0 and col >= 29 else col * 8 + 7):
                    bad('column clip!', (col, list(ns.clip)))
                if pic in missing and s in (0, 112):
                    pass
                elif s == 0:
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
    for why in card.bad:
        bad('card call!', why)
    for where, entry, stage, nbytes, n in card.hooks:
        ex['card read hooks'].append('%s stage %d hook %04X: %d bytes, %d instructions' % (where, stage + 1, entry, nbytes, n))
    cnt['card calls'] = len(card.log)
    cnt['card bytes read'] = card.read_bytes
    cnt['card opens'] = sum(1 for fn, _c in card.log if fn == esxsim.F_OPEN)
    return cnt, ex


if __name__ == '__main__':
    sys.exit(main())

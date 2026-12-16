"""Cobra: Enhanced colours and Painted scenery (1.5), two toggles over the sprite build. GPL-3.0-or-later.

    python -m nexclash.cobra_enhanced build SPRITES_NEX PAINT_DIR [-o OUT] [--pack-path PATH]
        SPRITES_NEX: cobra_sprites.nex (auto); PAINT_DIR: the painted set (present(); specnext reference/cobra/).
        Writes OUT/cobra_sprites.nex (the base: the sprite build listing the options' banks), cobra_enhanced.nex,
        cobra_scenery.nex, cobra_both.nex and cobra.nxb.

auto builds them when the painted set is beside the snapshot (cobra.auto); the .nxc offers two toggles, independent of
each other (llmwiki patch-menu): Enhanced colours (the figures, items and panel) and Painted scenery (each stage's
painting, read from the picture pack beside the patch, docs/formats/NXB.md). A toggle's bytes are a change to the base,
so the two never change the same byte (nxc.py refuses that): each has its own code page, its own part of bank 2's free
run and its own game sites, and each reads the other's one state byte (e_cfg, s_scen). The base is the sprite build
with the options' banks listed (21, 22, 30, 31, zero): the game runs exactly as the sprite build.
- Enhanced colours: every painted frame (SPRITE_LAYOUT names each frame's PNG and image; SPRITE_PALETTE, index 0 =
  default) becomes a colour map for cobra.colour_tables and repaints the prepared-pattern store. The upload tries the
  stored whole image first; a top-clipped plot finds its prepared image by its end (asm/cobra_enhanced_clipped.asm,
  hook page 0x4B90) and a clipped plane must fit its image (plane_fits, 0x5F40). The panel: cobra_enhanced_hud.make
  per weapon (pages 60-63) on the tilemap's rows 22-27, kept live by asm/cobra_enhanced_hud.asm. Code: page 42
  (asm/cobra_enhanced_display.asm), bridge_e in bank 2 (asm/cobra_enhanced_bridge.asm), E_SITES.
- Painted scenery: each stage's 2048 x 144 painting (rows 0-127) as deduplicated 8 x 8 Layer 2 tiles and its 48 x 16
  ground in 4 fine phases as tilemap patterns (rows 20-21), moved with the game's ground. Factory's code-0 cells share
  one stripe whose 8 colours turn with the game's rib phase (palette 240-247). The pictures are not in the .nex: a
  stage is one entry of the .nxb (codec nxc.cobra-stage-zx0@1, asm/cobra_nxb.asm), read at each round start into the
  stage pages 46-51 by the shared reader (page 44, INF1 nxb=cobra-1986 cobra.stages.1 <choice> 22:1024) unless they
  hold it. Code: page 43 (asm/cobra_scenery_display.asm), bridge_s in bank 2, S_SITES. A stage the pack lacks or that
  fails its check shows the game's own scenery.
The assembler is the pinned sjasmplus (tools/sjasmplus), run on files this build writes beside the sources. Every write
checks the sprite build's bytes there first (replace).
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

from . import cobra, nxb, nxc
from . import cobra_enhanced_hud as hud

_HERE = os.path.dirname(os.path.abspath(__file__))
ASM = os.path.join(_HERE, '..', 'asm')
PAGE = 8192
STAGES = ('city', 'country', 'factory')     # RoundNumber 0, 1, 2: the pack's keys (kind 0, that number)
PICTURE = 'cobra_%s_painted.png'            # 2048 x 144: the stage's scenery (rows 0-127) over its ground
GROUND = 'cobra_%s_ground_painted.png'      # 48 x 16: the scrolling ground
SPRITE_LAYOUT = 'cobra_sprites_painted_layout.json'     # [{address, file, row_pairs | bullet}]
SPRITE_PALETTE = 'cobra_sprites_palette.json'           # {"colours": 16 RGB333 digit strings}
FACTORY_MAP = 0x63DE                        # Factory's map: 8 rows of 256 bytes, (code, colour) per 16 x 16 cell
E_PAGE, S_PAGE, READER_PAGE = 42, 43, 44    # Enhanced colours' code, Painted scenery's code, the pack's reader
STAGE_PAGE, STAGE_PAGES = 46, 6             # the stage pages (runtime: filled from the pack), banks 23-25
NXB_BUF = 52                                # the reader's buffer, pages 52-59 (banks 26-29, runtime)
HUD_PAGE = 60                               # the panel's four pictures, pages 60-63
LISTED = (21, 22, 30, 31)                   # the banks every build lists beyond the sprite build's
PACK_BANK = READER_PAGE // 2
PACK_SYSTEM, PACK_GAME_ID, PACK_FITS = 'spectrum-next', 'cobra-1986', 'cobra.stages.1'
CODEC = 'nxc.cobra-stage-zx0@1'
CS_HEAD = 14                                # n, 0, six u16 stream lengths
E_TOGGLE, S_TOGGLE = 'Enhanced colours', 'Painted scenery'
BRIDGE = 0xAE36                             # bank 2's free run: 0xAE36-0xAF0F (the game's own bytes from 0xAF10)
# game sites in bank 2: (address, the sprite build's bytes, opcode, the bridge symbol it reaches)
E_SITES = ((0xA241, '111113181a', 'c3', 'e_duck'),     # snake and duck attributes -> panel
           (0x8EA4, '32d8fc', 'cd', 'e_life'),          # life counter store -> panel
           (0x9D0B, 'fd21b0fc', 'c3', 'e_map'),         # DrawMap epilogue -> panel, tilemap on
           (0x8DDD, 'c36239', 'c3', 'e_round'),         # round start: Layer 2 and the tilemap off (then 0x3962)
           (0x8F15, 'cd69a3', 'cd', 'e_sprint'),        # GameOver's Sprint: the same
           (0x8F2F, 'cd1ba9', 'cd', 'e_swap'))          # LevelComplete's SwapInGameMap: the same
S_SITES = ((0x9E24, '2af68b', 'cd', 's_cap'),          # BuildScrollCode: the ground's x captured
           (0x9D10, 'cd539d', 'cd', 's_ground'),        # DrawGround's PushGroundGraphics -> tilemap ground
           (0x8E48, 'cd4da0', 'cd', 's_stars'),         # MainLoop's DrawStars -> the picture, then stars through it
           (0x8DF9, 'cd179a', 'cd', 's_round'),         # PlayGameNoReset's SetupRound: off; the stage from the .nxb
           (0x8F08, 'f1280a', 'c3', 's_over'),          # the death sequence's POP AF / JR Z,GameOver: off
           (0x8F32, 'fd342c', 'c3', 's_level'))         # LevelComplete's INC (IY+$2C): off


def word(n):
    return struct.pack('<H', n)


def pal9(rgb):
    r, g, b = (round(v * 7 / 255) for v in rgb)
    return bytes([r << 5 | g << 2 | b >> 1, b & 1])


def replace(bank, offset, before, after):
    """Write after at offset only where the bank holds before (the sprite build's bytes)."""
    if len(before) != len(after) or bank[offset:offset + len(before)] != before:
        raise ValueError('cobra_enhanced: offset 0x%04X does not hold the sprite build\'s bytes' % offset)
    bank[offset:offset + len(after)] = after


def present(paint_dir):
    """True when the whole painted set is in paint_dir (auto builds cobra_enhanced.nex then)."""
    if not all(os.path.exists(os.path.join(paint_dir, n)) for n in inputs()):
        return False
    layout = json.load(open(os.path.join(paint_dir, SPRITE_LAYOUT)))
    return all(os.path.exists(os.path.join(paint_dir, item['file'])) for item in layout)


def inputs():
    """The painted set's fixed files; SPRITE_LAYOUT names the frames."""
    return [PICTURE % s for s in STAGES] + [GROUND % s for s in STAGES] + [SPRITE_LAYOUT, SPRITE_PALETTE]


def sprites(paint_dir, banks, work):
    """The painted frames -> colour planes, prepared-pattern store and clip tables in banks; -> (sprite palette, info)."""
    from PIL import Image
    mem = bytes(16384) + banks[5] + banks[2] + banks[0]
    colours = json.load(open(os.path.join(paint_dir, SPRITE_PALETTE)))['colours']
    palette = [tuple(round(int(c) * 255 / 7) for c in s) for s in colours]
    lookup = {c: i for i, c in enumerate(palette)}
    cmap = {}
    prof = cobra.load_profile()
    known = set(cobra.images(prof))
    for item in json.load(open(os.path.join(paint_dir, SPRITE_LAYOUT))):
        im = Image.open(os.path.join(paint_dir, item['file'])).convert('RGBA')
        addr = int(item['address'], 16)
        if item.get('row_pairs') and (addr, item['row_pairs']) not in known:
            prof['colour_images'].append([addr, item['row_pairs']])
        part = (cobra.image_part(mem.__getitem__, addr, item['row_pairs']) if item.get('row_pairs')
                else cobra.bullet_part(mem.__getitem__, addr))
        if im.size != (part['w'], part['h']):
            raise ValueError('%s is %dx%d, the image is %dx%d' % (item['file'], *im.size, part['w'], part['h']))
        for x, y, key, bit, code, _ in part['pixels']:
            r, g, b, a = im.getpixel((x, y))
            if bool(a) != bool(code):
                raise ValueError('%s (%d, %d): paint where the game draws nothing, or a hole where it draws' % (item['file'], x, y))
            index = lookup[r, g, b] if a else 0
            entry = cmap.setdefault(key, [mem[int(key, 16)], 'g', [0] * 8])
            if entry[2][bit] not in (0, index):
                raise ValueError('%s (%d, %d): graphics byte %s bit %d painted two ways' % (item['file'], x, y, key, bit))
            entry[2][bit] = index
    table, pages, info = cobra.colour_tables(mem.__getitem__, cmap, prof)
    if info['map entries ignored (check byte differs)'] or info['map entries for no known image']:
        raise ValueError('cobra_enhanced: painted frames that match no image of the build: %s' % info)
    if cobra.OVIDX + len(table) > cobra.PENT:
        raise ValueError('cobra_enhanced: colour index overruns the store entries')
    idx, entries = cobra.store_index(prof)
    if cobra.PENT + len(entries) > cobra.PIDX:
        raise ValueError('cobra_enhanced: store entries overrun the store index')
    banks[13][cobra.PENT:cobra.PENT + len(entries)] = entries
    banks[13][cobra.PIDX:cobra.PIDX + len(idx)] = idx
    banks[13][cobra.OVIDX:cobra.OVIDX + len(table)] = table
    for pg, data in pages.items():
        start = (pg % 2) * PAGE
        banks[pg // 2][start:start + PAGE] = data
    layout = cobra.store_layout(prof)
    # clipped.asm finds a top-clipped plot's prepared image by its graphics end: per high byte 0xB5-0xF0 the first
    # entry, then (end, row pairs, page, address) sorted by end
    ends = sorted((start + 12 * pairs, pairs, pg, 0xC000 + off) for start, pairs, pg, off in layout)
    if not all(0xB5 <= end >> 8 <= 0xF0 for end, _, _, _ in ends):
        raise ValueError('cobra_enhanced: a stored image ends outside 0xB500-0xF0FF')
    open(os.path.join(work, 'clipidx.bin'), 'wb').write(
        bytes(sum(end >> 8 < hi for end, _, _, _ in ends) for hi in range(0xB5, 0xF1)))
    open(os.path.join(work, 'clipframes.bin'), 'wb').write(
        b''.join(bytes((end >> 8, end & 255, pairs, pg)) + word(addr) for end, pairs, pg, addr in ends))
    for start, pairs, pg, off in layout:
        part = cobra.image_part(mem.__getitem__, start, pairs)
        px = {(x, y): (cmap[key][2][bit] if key in cmap and cmap[key][2][bit] else code)
              for x, y, key, bit, code, _ in part['pixels']}
        packed = bytearray()
        for band in range((pairs + 7) // 8):
            for x0 in (0, 16):
                for y in range(band * 16, band * 16 + 16):
                    for x in range(x0, x0 + 16, 2):
                        packed.append(px.get((x, y), 0) * 16 + px.get((x + 1, y), 0))
        pos = pg % 2 * PAGE + off
        banks[pg // 2][pos:pos + len(packed)] = packed
    # the upload sets vpat first and tries the stored whole image; clipped and unknown plots still build theirs
    before = bytes.fromhex('cd0048 d1 7b 8787 320b40 3a5040 b7 2004 cd1b4b c8')
    after = bytes.fromhex('d1 7b 8787 320b40 cd1b4b c8 cd904b c8 cd0048').ljust(len(before), b'\0')
    replace(banks[12], 0x1A26, before, after)
    replace(banks[12], 0x18B9, bytes.fromhex('ed9241'), bytes(3))
    return b''.join(map(pal9, palette)), info


def stage_picture(paint_dir, name):
    """The painted set's stage: its 2048 x 144 picture (rows 128-143: the ground, repeated), checked against the
    48 x 16 ground beside it. -> an RGB image."""
    from PIL import Image
    world = Image.open(os.path.join(paint_dir, PICTURE % name)).convert('RGB')
    ground = Image.open(os.path.join(paint_dir, GROUND % name)).convert('RGB')
    if world.size != (2048, 144) or ground.size != (48, 16):
        raise ValueError('%s: the stage is 2048 x 144, its ground 48 x 16' % name)
    if any(world.getpixel((x, 128 + y)) != ground.getpixel((x % 48, y)) for x in range(48) for y in range(16)):
        raise ValueError('%s: rows 128-143 of %s are not %s' % (name, PICTURE % name, GROUND % name))
    return world


def factory_cells(mem):
    """Factory's code-0 cells (8 x 8, by column then row): the rib stripe shows there, its colours turning."""
    return {(x0, y0) for x0 in range(0, 2048, 8) for y0 in range(0, 128, 8)
            if mem[FACTORY_MAP + (y0 // 16) * 256 + (x0 // 16) * 2] == 0}


def stage_pages(world, name, mem):
    """One stage's picture (an RGB image, 2048 x 144: the scenery in rows 0-127, the ground repeated in 128-143) ->
    (the stage pages [map, ground, tiles...], each 8,192 bytes, as STAGE_PAGE on; tiles). The scenery's colours are
    the ones it shows, in RGB order; Factory's code-0 cells share one stripe (palette 240-247, turned by cycle_ribs)."""
    if world.size != (2048, 144):
        raise ValueError('%s: the stage is 2048 x 144' % name)
    px = world.load()
    ribs = factory_cells(mem) if name == 'factory' else set()
    shown = {px[x, y] for x in range(2048) for y in range(128) if (x & ~7, y & ~7) not in ribs}
    colours = sorted(shown)
    if not 0 < len(colours) < 240:
        raise ValueError('%s: %d colours, at most 239' % (name, len(colours)))
    lookup = {c: i for i, c in enumerate(colours)}
    patterns, tilemap, stripe = {}, bytearray(), None
    for x0 in range(0, 2048, 8):
        for y0 in range(0, 128, 8):
            if (x0, y0) in ribs:
                row = [px[x0 + x, y0] for x in range(8)]
                if stripe is not None and row != stripe:
                    raise ValueError('factory: the code-0 cells must share one stripe (x %d, y %d)' % (x0, y0))
                stripe = row
                data = bytes(240 + x for x in range(8) for y in range(8))
            else:
                data = bytes(lookup[px[x0 + x, y0 + y]] for x in range(8) for y in range(8))
            idx = patterns.setdefault(data, len(patterns))
            tilemap.extend((idx % 128, STAGE_PAGE + 2 + idx // 128))
    ground = [[px[x, 128 + y] for x in range(48)] for y in range(16)]
    if any(px[x, 128 + y] != ground[y][x % 48] for x in range(2048) for y in range(16)):
        raise ValueError('%s: rows 128-143 must repeat the 48 x 16 ground' % name)
    ground_palette = sorted({c for row in ground for c in row})
    if len(ground_palette) > 15:
        raise ValueError('%s: the ground has %d colours, at most 15' % (name, len(ground_palette)))
    gp = {c: i for i, c in enumerate(ground_palette)}
    ground_tiles = bytes(gp[ground[y0 + y][(x0 + x + shift) % 48]] * 16 + gp[ground[y0 + y][(x0 + x + shift + 1) % 48]]
                         for shift in (0, 2, 4, 6) for y0 in (0, 8) for x0 in range(0, 48, 8)
                         for y in range(8) for x in range(0, 8, 2))
    ground_maps = bytes(byte for phase in range(0, 48, 2) for row in (0, 1) for col in range(27)
                        for byte in (12 * ((phase % 8) // 2) + 6 * row + (phase // 8 + col) % 6, 0))
    gpage = bytearray(PAGE)
    body = ground_tiles + b''.join(map(pal9, ground_palette)).ljust(32, b'\0') + ground_maps
    gpage[:len(body)] = body
    pal = bytes([len(colours)]) + b''.join(map(pal9, colours))
    gpage[0x1800:0x1800 + len(pal)] = pal
    rib = b''.join(map(pal9, stripe or []))
    gpage[0x1A00:0x1A00 + 2 * len(rib)] = rib * 2
    patt = b''.join(patterns)
    pages = [bytes(tilemap), bytes(gpage)] + [patt[i:i + PAGE].ljust(PAGE, b'\0') for i in range(0, len(patt), PAGE)]
    if len(pages) > STAGE_PAGES:
        raise ValueError('%s: %d tiles need %d pages, the stage has %d' % (name, len(patterns), len(pages), STAGE_PAGES))
    return pages, len(patterns)


def _zx0(data):
    """ZX0, the format the reader page's decoder takes (the compressor the .nxc packager uses, nxcout.zx0_dir)."""
    from . import nxcout
    exe = os.path.join(nxcout.zx0_dir(), 'zx0.exe' if os.name == 'nt' else 'zx0')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        open(a, 'wb').write(data)
        subprocess.run([exe, '-f', a, b], check=True, capture_output=True)
        return open(b, 'rb').read()


def entry_of(pages):
    """The stage pages -> a pack entry, codec nxc.cobra-stage-zx0@1 (asm/cobra_nxb.asm): n, 0, six u16 lengths, then
    one ZX0 stream a page. Each stream must end within the 8K page after the one it starts in."""
    streams = [_zx0(p) for p in pages]
    for p, s in zip(pages, streams):
        if nxc.unzx0(s, limit=PAGE) != p:
            raise ValueError('a stage page does not unpack to itself')
    lengths = [len(s) for s in streams] + [0] * (STAGE_PAGES - len(streams))
    at = CS_HEAD
    for s in streams:
        if at % PAGE + len(s) > 2 * PAGE:
            raise ValueError('a stage stream crosses two page boundaries (at %d, %d bytes)' % (at, len(s)))
        at += len(s)
    data = bytes([len(pages), 0]) + struct.pack('<6H', *lengths) + b''.join(streams)
    if len(data) >= 65536:
        raise ValueError('a stage entry is %d bytes, the reader takes less than 64K' % len(data))
    return data


def pages_of(entry):
    """A pack entry (nxc.cobra-stage-zx0@1) -> its stage pages."""
    n = entry[0]
    if not 2 <= n <= STAGE_PAGES or entry[1]:
        raise ValueError('not a Cobra stage entry')
    lengths = struct.unpack_from('<6H', entry, 2)
    if any(lengths[n:]) or not all(lengths[:n]) or CS_HEAD + sum(lengths) != len(entry):
        raise ValueError('a Cobra stage entry\'s lengths do not add up')
    out, at = [], CS_HEAD
    for size in lengths[:n]:
        page = nxc.unzx0(entry[at:at + size], limit=PAGE)
        if len(page) != PAGE:
            raise ValueError('a Cobra stage page unpacks to %d bytes' % len(page))
        out.append(page)
        at += size
    return out


def _rgb(two):
    c = two[0] << 1 | (two[1] & 1)
    return tuple(round(((c >> s) & 7) * 255 / 7) for s in (6, 3, 0))


def stage_export(entry):
    """A stage entry -> its picture as the painted set has it (PNG bytes, RGB 2048 x 144): the scenery as the tiles
    show it, Factory's code-0 cells in the stripe's first colours, the ground repeated in rows 128-143."""
    import io
    from PIL import Image
    pages = pages_of(entry)
    tilemap, gpage, tiles = pages[0], pages[1], b''.join(pages[2:])
    n = gpage[0x1800]
    pal = [_rgb(gpage[0x1801 + 2 * i:0x1803 + 2 * i]) for i in range(n)]
    pal += [(0, 0, 0)] * (240 - n) + [_rgb(gpage[0x1A00 + 2 * i:0x1A02 + 2 * i]) for i in range(8)]
    im = Image.new('RGB', (2048, 144))
    px = im.load()
    for s in range(256):
        for t in range(16):
            tile, page = tilemap[2 * (s * 16 + t)], tilemap[2 * (s * 16 + t) + 1]
            at = ((page - STAGE_PAGE - 2) * 128 + tile) * 64
            for x in range(8):
                for y in range(8):
                    px[s * 8 + x, t * 8 + y] = pal[tiles[at + x * 8 + y]]
    gpal = [_rgb(gpage[1536 + 2 * i:1538 + 2 * i]) for i in range(16)]
    for y0 in (0, 8):
        for c in range(6):
            at = (y0 // 8 * 6 + c) * 32
            for y in range(8):
                for x in range(0, 8, 2):
                    b = gpage[at + y * 4 + x // 2]
                    for k in range(c * 8 + x, 2048, 48):
                        px[k, 128 + y0 + y] = gpal[b >> 4]
                    for k in range(c * 8 + x + 1, 2048, 48):
                        px[k, 128 + y0 + y] = gpal[b & 15]
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def stage_import(path, name, mem):
    """A stage's picture (stage_export's PNG, or the painted set's) -> its pack entry."""
    from PIL import Image
    with Image.open(path) as im:
        return entry_of(stage_pages(im.convert('RGB'), name, mem)[0])


def assemble(work, source, sym=None):
    """asm/SOURCE with the pinned sjasmplus in work (its INCBINs and INCLUDEs come from there, then asm/). -> its
    symbols when sym names a file to write them to."""
    import re
    sys.path.insert(0, os.path.join(_HERE, '..', 'tools', 'sjasmplus'))
    import sjasm
    r = subprocess.run([sjasm.find(), '--nologo', '--zxnext', '--msg=war', '-I' + work, '-I' + os.path.abspath(ASM)]
                       + (['--sym=' + sym] if sym else []) + [os.path.abspath(os.path.join(ASM, source))],
                       cwd=work, capture_output=True, text=True)
    msg = r.stdout + r.stderr
    if r.returncode or 'error' in msg.lower() or 'warning' in msg.lower():
        raise RuntimeError('sjasmplus %s: %s' % (source, msg[-600:]))
    if sym:
        pat = re.compile(r'^([A-Za-z_][\w.]*):\s+EQU\s+0x([0-9A-Fa-f]+)')
        return {m.group(1): int(m.group(2), 16) for m in map(pat.match, open(os.path.join(work, sym))) if m}


def site_bytes(sites, syms):
    """(address, the sprite build's bytes, the build's bytes) for each site: its opcode to the bridge symbol, NOPs after."""
    return [(a, bytes.fromhex(before), (bytes.fromhex(op) + word(syms[name])).ljust(len(bytes.fromhex(before)), b'\0'))
            for a, before, op, name in sites]


def write_inc(path, syms, names):
    open(path, 'w').write(''.join('%s equ $%04X\n' % (n, syms[n]) for n in names))


def build(base, paint_dir, pack_path=None, imported=None):
    """The sprite build's bytes + the painted set -> dict(base=, enhanced=, scenery=, both= .nex bytes, pack=, made=,
    info=, syms=). imported: a recipe's export read back (import_recipe): its stage pictures, sprite and panel colours
    in place of the painted set's."""
    imported = imported or {}
    banks0 = {k: bytearray(v) for k, v in nxc.nex_banks(base).items()}
    need = {0, 2, 5, 12, 13} | set(cobra.COLOUR_BANKS) | set(cobra.STORE_BANKS)
    if not need <= set(banks0):
        raise ValueError('not a Cobra sprite build: banks %s missing' % sorted(need - set(banks0)))
    if set(LISTED) & set(banks0):
        raise ValueError('the sprite build lists banks %s already' % sorted(set(LISTED) & set(banks0)))
    mem = bytes(16384) + banks0[5] + banks0[2] + banks0[0]
    e = {k: bytearray(v) for k, v in banks0.items()}             # Enhanced colours' bytes, then Painted scenery's
    s = {k: bytearray(v) for k, v in banks0.items()}
    for b in LISTED:
        for d in (banks0, e, s):
            d[b] = bytearray(2 * PAGE)
    info = {}
    with tempfile.TemporaryDirectory() as work:
        spritepal, sinfo = sprites(paint_dir, e, work)
        info.update(sinfo)
        bsyms = assemble(work, 'cobra_enhanced_bridge.asm', 'bridge.sym')
        write_inc(os.path.join(work, 'bridge.inc'), bsyms, ('e_cfg', 's_scen'))
        for weapon in range(4):
            page = HUD_PAGE + weapon
            e[page // 2][page % 2 * PAGE:(page % 2 + 1) * PAGE] = hud.make(mem, weapon).ljust(PAGE, b'\0')
        open(os.path.join(work, 'hudpal.bin'), 'wb').write(imported.get('panel-colours') or
            b''.join(pal9(tuple(int(c) * 255 / 7 for c in rgb)) for rgb in hud.COLOURS))
        open(os.path.join(work, 'palette.bin'), 'wb').write(imported.get('sprite-colours') or spritepal)
        dsyms = assemble(work, 'cobra_enhanced_display.asm', 'display.sym')
        assemble(work, 'cobra_enhanced_clipped.asm')
        rsyms = assemble(work, 'cobra_nxb.asm', 'reader.sym')
        write_inc(os.path.join(work, 'reader.inc'), rsyms, ('nxb_run', 'pk_tstack', 'pk_held'))
        ssyms = assemble(work, 'cobra_scenery_display.asm', 'scenery.sym')
        out = {n: open(os.path.join(work, n + '.bin'), 'rb').read()
               for n in ('clipped', 'display', 'plane', 'bridge_e', 'bridge_s', 'nxbpage', 'scenery')}
    for name, data in (('display', out['display']), ('scenery', out['scenery'])):
        if len(data) > PAGE:
            raise ValueError('cobra_enhanced: %s code is %d bytes, a page holds %d' % (name, len(data), PAGE))
    # Enhanced colours
    replace(e[13], 0xB90, bytes(len(out['clipped'])), out['clipped'])
    replace(e[13], 0x1F40, bytes(len(out['plane'])), out['plane'])
    replace(e[13], 0x82A, bytes.fromhex('19cb3c'), bytes.fromhex('c3405f'))     # the plane search -> plane_fits
    replace(e[E_PAGE // 2], E_PAGE % 2 * PAGE, bytes(len(out['display'])), out['display'])
    replace(e[2], bsyms['bridge_e'] - 0x8000, bytes(len(out['bridge_e'])), out['bridge_e'])
    for address, before, after in site_bytes(E_SITES, bsyms):
        replace(e[2], address - 0x8000, before, after)
    # Painted scenery
    replace(s[S_PAGE // 2], S_PAGE % 2 * PAGE, bytes(len(out['scenery'])), out['scenery'])
    reader = nxb.reader_page(out['nxbpage'], rsyms, 0xE000, (PACK_GAME_ID, PACK_FITS, CODEC), pack_path)
    replace(s[READER_PAGE // 2], READER_PAGE % 2 * PAGE, bytes(PAGE), bytes(reader))
    replace(s[2], bsyms['bridge_s'] - 0x8000, bytes(len(out['bridge_s'])), out['bridge_s'])
    for address, before, after in site_bytes(S_SITES, bsyms):
        replace(s[2], address - 0x8000, before, after)
    if bsyms['bridge_e'] != BRIDGE or bsyms['bridge_s_end'] > 0xAF10:
        raise ValueError('cobra_enhanced: the bridge is not within 0x%04X-0xAF0F' % BRIDGE)
    # the two toggles never change the same byte: both on = each one's bytes over the base
    both = {k: bytearray(v) for k, v in banks0.items()}
    for b in both:
        for i in range(len(both[b])):
            de, ds = e[b][i] != banks0[b][i], s[b][i] != banks0[b][i]
            if de and ds:
                raise ValueError('Enhanced colours and Painted scenery both change bank %d offset 0x%04X' % (b, i))
            if de or ds:
                both[b][i] = (e if de else s)[b][i]
    # the pack: one entry a stage, read into the stage pages at its round's start
    entries, made = {}, []
    for number, name in enumerate(STAGES):
        world = imported['stages'][number] if 'stages' in imported else stage_picture(paint_dir, name)
        pages, tiles = stage_pages(world, name, mem)
        info['%s tiles' % name] = tiles
        k = nxb.key(nxb.KIND_PLACE, number)
        entries[k] = entry_of(pages)
        made.append(dict(key=k, kind=nxb.KIND_PLACE, number=number, what='%s stage' % name.capitalize(),
                         **{'from': [PICTURE % name, GROUND % name]}))
    pack, rows = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, CODEC, entries, made)

    def nex(banks):
        header = nxc.extended_header(base[:512], dict(added=sorted(set(banks) - set(nxc.nex_banks(base)))))
        return bytes(header) + nxc.nex_screen(base) + b''.join(bytes(banks[b]) for b in nxc.ORDER if b in banks)
    info['banks listed'] = ', '.join(map(str, LISTED))
    info['bridge'] = '0x%04X-0x%04X' % (BRIDGE, bsyms['bridge_s_end'] - 1)
    return dict(base=nex(banks0), enhanced=nex(e), scenery=nex(s), both=nex(both), pack=pack, made=rows, info=info,
                syms=dict(bridge=bsyms, reader=rsyms, display=dsyms, scenery=ssyms))


# ---------------------------------------------------------------------------------------------------------------
# The recipe (.nxcr): every asset both ways where a codec exists. A rebuild from a recipe's export: NEXCLASH_ASSETS_FROM
# names the folder (each asset under its recipe file name, the recipe beside them as recipe.nxcr); auto reads the
# stage pictures and the two palettes back (import_recipe) and builds from them; exported and read back unchanged they
# give the same builds and pack byte for byte.
# ---------------------------------------------------------------------------------------------------------------
STAGE_ASSETS = dict(zip(STAGES, ('City', 'Country', 'Factory')))


def import_recipe(folder, mem):
    """A recipe's export in folder -> build()'s imported: {'stages': {n: RGB picture}, 'sprite-colours': bytes,
    'panel-colours': bytes}."""
    from PIL import Image
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    out, stages = {}, {}
    for key, a in dict(doc.get('assets') or {}, **(doc.get('pending_assets') or {})).items():
        path = os.path.join(folder, a['file'])
        if a['codec'] == CODEC:
            n = int(a['params']['key'], 16) & 0xFFFF
            with Image.open(path) as im:
                stages[n] = im.convert('RGB')
        elif key in ('sprite-colours', 'panel-colours'):
            out[key] = recipe_codecs.import_file(a, path)
    if sorted(stages) != [0, 1, 2]:
        raise ValueError('the recipe\'s export has no picture for every stage')
    out['stages'] = stages
    return out


def recipe(patch, syms, screen_sha, pack_name, made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage) for nxcr.create. patch: the finished .nxc; syms: build()'s; made: the pack's rows (nxb.build)."""
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
    scen, tid = stream[S_TOGGLE], 'target-0'
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    d, b = syms['display'], syms['bridge']
    e_at = lambda name: span(E_PAGE // 2, E_PAGE % 2 * PAGE + d[name] - 0xC000, 0)
    sprite_pal = dict(e_at('sprite_pal'), length=32)
    panel_pal = dict(e_at('hud_pal'), length=30)
    site_text = lambda sites: ', '.join('0x%04X (%s, was %s)' % (a, name, before.upper()) for a, before, op, name in sites)
    descriptions = {
        E_TOGGLE: 'Coloured hardware sprites for Cobretti, the enemies, Ingrid, burgers, weapons and effects '
                  '(sprite-colours; the painted poses in the prepared-pattern store, banks 18-20), and the painted '
                  'instrument panel on the tilemap: a jade cobra, boxing-glove lives, a live SKORE, four weapon cards '
                  'and the dissolving duck meter (panel-colours, banks 30-31). Its code: bank 21 (0xC000 while it '
                  'runs), the bridge at 0x%04X and the game sites %s. Off by default.' % (b['bridge_e'], site_text(E_SITES)),
        S_TOGGLE: 'Painted City, Country and Factory scenery on Layer 2 with independently scrolling painted ground on '
                  'the tilemap (city, country, factory), read from the .nxb picture pack beside the patch at the start '
                  'of each round, only when the stage changes. Its code: bank 21 (0xE000), the pack\'s reader in bank '
                  '22, the bridge at 0x%04X and the game sites %s. Without the pack, or with another, the game shows its '
                  'own scenery. Off by default.' % (b['bridge_s'], site_text(S_SITES)),
    }
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='The base replayed against the original game\'s recordings (nexclash cobra.verify); each option '
                     'against the base at every site the recordings reach (cobra_enhanced.verify_options), unit tests '
                     'on the paths they do not reach.', **({'mapped': mapped} if mapped else {}))
    poses = {}
    prof = cobra.load_profile()
    for start, pairs, pg, off in cobra.store_layout(prof):
        bands = (pairs + 7) // 8
        poses['pose-%04x' % start] = dict(
            label='Painted pose 0x%04X' % start, kind='sprites', access='preview', file='pose-%04x.png' % start,
            codec='nxc.indexed-blocks@1',
            params=dict(width=32, height=16 * bands, runs=[dict(w=16, h=16, cols=2, rows=bands)],
                        palettes=[dict(span=sprite_pal, first=0)], packed_nibbles=True, transparent=0),
            spans=[span(pg // 2, pg % 2 * PAGE + off, 256 * bands)],
            notes='The prepared hardware pose in 16-pixel tiles. Made from the painted set\'s frames '
                  '(cobra_sprite_<address>_<name>_painted.png) by nexclash/cobra_enhanced.py.')
    declarations = {
        'hook-sprites': hook('Figures as sprites', 'display', 'base', 'The masked plotter, the bullets, the frame '
                             'ends, the round start and the text printers (nexclash/cobra.py SITES_ORIG) put the '
                             'figures on hardware sprites in the game\'s own colours; the game still decides every '
                             'collision.'),
        'enhanced-colours': hook('Painted figures and panel', 'display', E_TOGGLE, descriptions[E_TOGGLE], dict(
            poses, **{'sprite-colours': dict(label='The figures\' 16 colours (0: see-through)', kind='palettes',
                                             access='editable', file='sprite-colours.png', codec='nxc.next-palette@1',
                                             params=dict(colours=16, see_through=0), spans=[sprite_pal]),
                      'panel-colours': dict(label='The panel\'s 15 colours (tilemap palette 1)', kind='hud',
                                            access='editable', file='panel-colours.png', codec='nxc.next-palette@1',
                                            params=dict(colours=15), spans=[panel_pal])})),
        'painted-scenery': hook('Painted scenery', 'display', S_TOGGLE, descriptions[S_TOGGLE]),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The game\'s own loading screen, shown while the '
                               'patch applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable',
                                   file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={tid: screen_sha}), spans=[])}),
        'cheats': hook('Cheats', 'logic', 'base', 'Infinite lives, Immunity, Unlimited weaponry (trainer-table), all '
                       'off by default.', {'trainer-table': dict(
                           label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers', access='editable',
                           file='trainer-table.csv', codec='nxc.trainers@1', params={}, spans=[])}),
    }
    pending = {}
    for m in made:
        name = STAGES[m['number']]
        pending[name] = dict(
            label='%s: the stage\'s painting (rows 0-127) over its ground (rows 128-143, 48 pixels repeated)' %
                  STAGE_ASSETS[name], kind='playfields', view='set-%d' % scen, access='editable', owner=scen,
            file=name + '.png', codec=CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from'], picture='RGB 2048 x 144, at most 239 colours in rows '
                        '0-127 and 15 in the ground; Factory\'s code-0 cells (the game\'s map at 0x63DE) share one '
                        '8-colour stripe, turned with the game\'s ribs'))

    def coverage(sets, cov):
        names = {x['name'] for x in sets}
        cov = dict(cov, trainers='complete', options='complete', **{'loading-screens': 'complete'})
        if E_TOGGLE in names:
            cov.update(sprites='partial', palettes='partial', hud='partial')
        if S_TOGGLE in names:
            cov.update(playfields='complete')
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


def export_stage(pack, a, folder):
    """A pending stage asset (CODEC) written into folder under its file name. -> the entry's bytes."""
    raw = nxb.entry(pack, int(a['params']['key'], 16))
    if raw is None:
        raise ValueError('entry %s is not in the pack, or fails its CRC' % a['params']['key'])
    open(os.path.join(folder, a['file']), 'wb').write(stage_export(raw))
    return raw


class BootPatch(object):
    """nextboot.check's patch for an option build: the sprite build's patch, then the option's own game bytes and its
    changes to the alternate ROM image's hook half (bank 12's first page, 0x2000-0x3FFF: Enhanced colours' upload)."""

    def __init__(self, patch, diff, base=None, option=None):
        self.__dict__['_p'], self.__dict__['_diff'] = patch, dict(diff)
        if base is not None:
            page = bytearray(patch.page)
            b12, o12 = nxc.nex_banks(base)[12], nxc.nex_banks(option)[12]
            for i in range(PAGE):
                if b12[i] != o12[i]:
                    page[i] = o12[i]
            self.__dict__['page'] = bytes(page)

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return getattr(self.__dict__['_p'], name)

    def apply(self, snap):
        self.__dict__['_p'].apply(snap)
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, v in self.__dict__['_diff'].items():
            ram[a - 0x4000] = v
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:16384]), bytes(ram[16384:32768]), bytes(ram[32768:])


# ---------------------------------------------------------------------------------------------------------------
# Verification of the two toggles (PLAYBOOK 6). The base's game code is the sprite build's (cobra.verify replays it
# against the original). Each toggle changes the game only at its sites (E_SITES, S_SITES): at every site the
# recording reaches, the base and each option build run from the same state, to the place the site's original code
# would go next (CONT), and must arrive with the same registers (all but R and T) and the same game memory (all but
# the option's own code bytes and the stack below SP), with the Next as the game had it (slots, clock, interrupts).
# Painted scenery's card calls are simulated (nxbreader.Machine's esxDOS model) against the pack.
# ---------------------------------------------------------------------------------------------------------------
GAME_NR = {0x50: 0xFF, 0x51: 0xFF, 0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5, 0x56: 0, 0x57: 1}
SLOT_AT = {0x52: 0x4000, 0x53: 0x6000, 0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}
# where each site's original code goes next: (PC, or 'ret' for the return address on the stack at the site; SP change)
CONT = {0xA241: ('ret', 2), 0x8EA4: (0x8EA7, 0), 0x9D0B: ('ret', 2), 0x8DDD: (0x3962, 0), 0x8F15: (0xA369, -2),
        0x8F2F: (0xA91B, -2), 0x9E24: (0x9E27, 0), 0x9D10: (0x9D13, 0), 0x8E48: (0x8E4B, 0), 0x8DF9: (0x9A17, -2),
        0x8F08: ((0x8F0B, 0x8F15), 2), 0x8F32: (0x8F35, 0)}
# the sites' original instructions after the first, reached only from the one before (else a jump lands inside a site)
SEQUEL = {0xA244: 0xA241, 0x8F09: 0x8F08}
SPSTR = 0xA2F9                  # PushGroundGraphics' LD (SPStr),SP: the SP it was called with, read back in that call only
NAMES = {'enhanced': E_TOGGLE, 'scenery': S_TOGGLE, 'both': E_TOGGLE + ' + ' + S_TOGGLE}


def pages_of_nex(nex):
    out = {}
    for b, data in nxc.nex_banks(nex).items():
        out[2 * b], out[2 * b + 1] = bytearray(data[:PAGE]), bytearray(data[PAGE:])
    return out


class OptMachine(object):
    """One build on the simulator as the Next pages it: the 64K the CPU sees, every other 8K page kept by number,
    NextReg (ports 0x243B / 0x253B and the Z80N opcode), the card (nxbreader.Machine's esxDOS model) and the
    alternate ROM image at 0-0x3FFF. Pages no build lists (the stage pages, the buffer, bank 7, Layer 2) start zero
    and are kept from run to run, as on the Next."""
    esx = __import__('nexclash.nxbreader', fromlist=['Machine']).Machine.esx

    def __init__(self, nex, rom, card=None):
        self.pages = pages_of_nex(nex)
        self.rom = bytes(rom)
        self.card, self.files, self.calls, self.bad, self.kept = card or {}, {}, [], [], {}
        self.nr = {**GAME_NR, 0x07: 0, 0x0A: 0x01, 0x8C: 0x80}
        self.sel = 0

    def page(self, n):
        return self.pages.setdefault(n, bytearray(PAGE))

    def start(self, game, regs):
        """The game's 64K (0x4000-0xFFFF as the game has it) with the default pages: -> a simulator at regs."""
        from skoolkit.simulator import Simulator
        from . import z80n
        self.nr.update(GAME_NR)
        self.nr[0x07] = 0
        m = list(self.rom[:0x4000]) + list(game[0x4000:])
        self.m = m
        sim = Simulator(m, {})
        sim.registers[:] = regs
        self.sim, self.R = sim, sim.registers
        z80n.install(sim, self.nextreg)
        sim.set_tracer(self)
        return sim

    def nextreg(self, reg, val):
        if reg in SLOT_AT and self.nr[reg] != val:
            base = SLOT_AT[reg]
            self.page(self.nr[reg])[:] = bytes(self.m[base:base + PAGE])
            live = [SLOT_AT[r] for r in SLOT_AT if r != reg and self.nr[r] == val]     # another slot shows it
            self.m[base:base + PAGE] = self.m[live[0]:live[0] + PAGE] if live else list(self.page(val))
        self.nr[reg] = val

    def read_port(self, registers, port):
        if port == 0x253B:
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)

    def run(self, stop, limit=3000000):
        """Run until stop(R) at an instruction start. -> instructions run, or None past the limit."""
        R, m, ops, n = self.R, self.m, self.sim.opcodes, 0
        while not stop(R):
            if R[cobra.PC] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[cobra.PC]]]()
            n += 1
            if n > limit:
                return None
        return n

    def finish(self):
        """The game's 64K after a run, every slot back on the game's page (what the next run starts from)."""
        for reg in SLOT_AT:
            self.page(self.nr[reg])[:] = bytes(self.m[SLOT_AT[reg]:SLOT_AT[reg] + PAGE])
        return bytes(self.rom[:0x4000]) + b''.join(bytes(self.page(GAME_NR[r])) for r in sorted(SLOT_AT))


def game_diff(nex_a, nex_b):
    """{address: byte} where build b's banks 5, 2 and 0 differ from build a's."""
    a, b = nxc.nex_banks(nex_a), nxc.nex_banks(nex_b)
    out = {}
    for bank, base in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        for i, (x, y) in enumerate(zip(a[bank], b[bank])):
            if x != y:
                out[base + i] = y
    return out


def stop_at(site, regs, mem):
    pc, dsp = CONT[site]
    sp = (regs[cobra.SP] + dsp) & 0xFFFF
    if pc == 'ret':
        pc = mem[regs[cobra.SP]] | mem[(regs[cobra.SP] + 1) & 0xFFFF] << 8
    want = set(pc) if isinstance(pc, tuple) else {pc}
    return lambda R: R[cobra.PC] in want and R[cobra.SP] == sp


class OptionCheck(object):
    """The base and the three option builds, run from one state at a site and compared (see above)."""

    def __init__(self, patch, builds, pack, pack_name='c:/cobra.nxb'):
        from .nextboot import alt_image
        rom = alt_image(patch)
        self.base_fix = {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}
        self.base = OptMachine(builds['base'], rom)
        self.opts = {}
        for role in ('enhanced', 'scenery', 'both'):
            mc = OptMachine(builds[role], rom, {pack_name: pack} if pack else {})
            diff = game_diff(builds['base'], builds[role])
            self.opts[role] = (mc, diff)
            if role != 'enhanced':                 # the loader writes the pack's path for the reader (INF1 nxb)
                path = pack_name.encode('ascii') + b'\0'
                pg = mc.page(READER_PAGE)
                pg[nxb.READER_PATH:nxb.READER_PATH + len(path)] = path
        import collections
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.sites = {a for a, *_ in E_SITES} | {a for a, *_ in S_SITES}
        self.roles_of = {a: [r for r, t in (('enhanced', E_SITES), ('scenery', S_SITES), ('both', E_SITES + S_SITES))
                             if a in {s[0] for s in t}] for a in self.sites}
        self.held_t = []

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append(info)

    def event(self, site, regs, mem, frame=None):
        """The recording at site (the original game's registers and 64K): each option against the base."""
        game = bytearray(mem)
        for a, b in self.base_fix.items():
            game[a] = b
        stop = stop_at(site, regs, game)
        self.base.start(bytes(game), list(regs))
        n = self.base.run(stop)
        if n is None:
            self.fail('the base did not reach where the site goes', ('%04X' % site, frame))
            return
        want_regs, want = list(self.base.R), self.base.finish()
        sp = want_regs[cobra.SP]
        self.c['site %04X' % site] += 1
        for role in self.roles_of[site]:
            mc, diff = self.opts[role]
            g = bytearray(game)
            for a, b in diff.items():
                g[a] = b
            for a, b in mc.kept.items():                # the bridge's own state, kept from run to run
                g[a] = b
            mc.start(bytes(g), list(regs))
            t0, calls0 = mc.R[cobra.TS], len(mc.calls)
            got = mc.run(stop)
            if got is None:
                self.fail('%s: did not reach where the site goes' % role, ('%04X' % site, frame))
                continue
            mem2, R2 = mc.finish(), list(mc.R)
            mc.kept = {a: mem2[a] for a in self.state_bytes(role)}
            bad = [i for i in cobra.CMP if R2[i] != want_regs[i]]
            if bad:
                self.fail('%s: registers differ at %04X' % (role, site), (frame, bad, [(want_regs[i], R2[i]) for i in bad]))
            lo = sp - 64
            wrong = [a for a in range(0x4000, 0x10000) if mem2[a] != want[a] and a not in diff and not lo <= a < sp
                     and not BRIDGE <= a < 0xAF10]
            spstr = [a for a in wrong if a in (SPSTR, SPSTR + 1)]
            if spstr and site == 0x9D10:     # PushGroundGraphics' saved SP: one CALL deeper from the bridge (s_ground)
                w = lambda m: m[SPSTR] | m[SPSTR + 1] << 8
                if w(want) - w(mem2) == 2:
                    wrong = [a for a in wrong if a not in spstr]
                    self.c['%s: SPStr 2 lower (s_ground\'s CALL)' % role] += 1
            if wrong:
                self.fail('%s: game memory differs at %04X' % (role, site), (frame, len(wrong), ['%04X' % a for a in wrong[:6]]))
            if {r: mc.nr[r] for r in GAME_NR} != GAME_NR or mc.nr[0x07] != 0:
                self.fail('%s: the Next not as the game had it after %04X' % (role, site), (frame, dict(mc.nr)))
                mc.nr.update(GAME_NR)
            if mc.bad:
                self.fail('%s: card calls' % role, (frame, mc.bad[:3]))
                del mc.bad[:]
            self.c['%s %04X' % (role, site)] += 1
            t = (mc.R[cobra.TS] - t0) - (self.base.R[cobra.TS] - regs[cobra.TS])
            self.c['%s T added' % role] += max(t, 0)
            if site == 0x8DF9:
                self.c['%s pack reads' % role] += len(mc.calls) - calls0 > 0
                if role != 'enhanced':
                    self.held_t.append((role, frame, t, len(mc.calls) - calls0))

    def state_bytes(self, role):
        b = self.syms['bridge']
        return [a for a in (b.get('s_scen'),) if a is not None and role != 'enhanced']


def verify_options(patch, r, rzx_path, stop=None, progress=None):
    """Replay the recording (the original game) and check each option at every site it reaches (OptionCheck).
    -> (Counter, examples, check)."""
    import collections
    import skoolkit.rzxplay as rzxplay
    from skoolkit.simulator import Simulator
    chk = OptionCheck(patch, r, r['pack'])
    chk.syms = r['syms']
    watch = chk.sites | set(SEQUEL) | {a + k for a, before, *_ in E_SITES + S_SITES
                                       for k in range(1, len(bytes.fromhex(before)))}
    hits = collections.Counter()
    st = {'frame': 0}

    class Sm(Simulator):
        def __init__(self, memory, registers=None, state_=None, config=None):
            super().__init__(memory, registers, state_, config)
            R, mem, ops = self.registers, self.memory, self.opcodes

            def mk(fn):
                def g():
                    pc = R[cobra.PC]
                    if pc in watch:
                        hits[pc] += 1
                        if pc in chk.sites:
                            chk.event(pc, list(R), bytes(mem), st['frame'])
                    fn()
                return g
            for i in range(256):
                ops[i] = mk(ops[i])
    _nf = rzxplay.RZXTracer.next_frame

    def next_frame(self):
        st['frame'] += 1
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], chk.c)
        return _nf(self)
    old = (rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator)
    rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = next_frame, Sm, None
    try:
        rzxplay.main(['--python', '--quiet', '--no-screen', '--fps', '0'] + (['--stop', str(stop)] if stop else [])
                     + [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = old
    chk.c['frames'] = st['frame']
    for a, b in SEQUEL.items():
        if hits[a] != hits[b]:
            chk.fail('%04X reached other than from %04X' % (a, b), (hits[a], hits[b]))
    for a in watch - chk.sites - set(SEQUEL):
        if hits[a]:
            chk.fail('a jump into a site (%04X)' % a, (hits[a],))
    return chk.c, chk.ex, chk


def _picture_check(mc, pictures, stage):
    """After s_frame: the Layer 2 window (x 24-239, rows 0-127) shows the stage's picture at the scroll it set.
    -> (pixels compared, pixels wrong)."""
    sp = mc.page(S_PAGE)
    syms = mc.syms
    world = sp[syms['world'] - 0xC000] | sp[syms['world'] - 0xC000 + 1] << 8
    pal = {}
    g = mc.page(STAGE_PAGE + 1)
    for i in range(g[0x1800]):
        pal[i] = _rgb(g[0x1801 + 2 * i:0x1803 + 2 * i])
    ribs = factory_cells(mc.mem0) if stage == 2 else set()
    px = pictures[stage].load()
    n = bad = 0
    for y in range(128):
        row = mc.page(78 + y // 32)
        for x in range(24, 240):
            wx = (world + x) % 2048
            v = row[(y % 32) * 256 + ((world + x) & 255)]
            if v >= 240 or (wx & ~7, y & ~7) in ribs:
                continue                                    # a star shown through, or Factory's turning stripe
            n += 1
            bad += pal.get(v) != px[wx, y]
    return n, bad


def unit_options(patch, r, negatives=True):
    """The paths the recordings do not reach (see verify_options): the pack present, missing, without a path, damaged,
    another game's or another codec's, a stage held, each stage's picture on Layer 2 at several scrolls; then each
    negative control (an option with one fault) must be caught. -> Counter ('...!' = a failure)."""
    import collections
    import random
    c = collections.Counter()
    rnd = random.Random(1986)
    base = nxc.nex_banks(r['base'])
    mem0 = bytes(16384) + base[5] + base[2] + base[0]
    pictures = {n: stage_export_image(nxb.entry(r['pack'], nxb.key(nxb.KIND_PLACE, n))) for n in range(3)}
    regs = [0x5A, 0x00, 0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0x11, 0x22, 0x5C, 0x3A, 0x61A2, 0x3F, 0, 0x80,
            0x21, 0x43, 0x65, 0x87, 0xA9, 0xCB, 0xED, 0x0F, 0, 0, 0, 2]
    b, rs, ss = r['syms']['bridge'], r['syms']['reader'], None

    def state(site, stage, scroll=None):
        m = bytearray(mem0)
        m[0xFCDD] = stage
        if scroll is not None:
            m[0x8BF2], m[0x89FD], m[0x89FE], m[0x8BFE], m[0x8BFB] = scroll
        R = list(regs)
        R[cobra.PC] = site
        ret = 0x8E4B if site == 0x8E48 else site + 3
        R[cobra.SP] = 0x61A2
        m[0x61A2], m[0x61A3] = ret & 255, ret >> 8
        return R, bytes(m)

    def check(ok, name):
        c[name if ok else name + '!'] += 1

    def run(pack, steps, label, builds=None, path_in=True):
        chk = OptionCheck(patch, builds or r, pack)
        chk.syms = r['syms']
        for role in ('scenery', 'both'):
            mc = chk.opts[role][0]
            mc.syms, mc.mem0 = r['syms']['scenery'], mem0
            if not path_in:
                pg = mc.page(READER_PAGE)
                pg[nxb.READER_PATH:nxb.READER_PATH + 64] = bytes(64)
        for site, stage, want in steps:
            calls = {role: mc.calls.count(0x9D) for role, (mc, _) in chk.opts.items()}
            chk.event(site, *state(site, stage), frame=label)
            for role in ('scenery', 'both'):
                mc = chk.opts[role][0]
                if site == 0x8DF9:
                    scen = mc.kept.get(b['s_scen'])
                    held = mc.page(READER_PAGE)[rs['pk_held'] - 0xE000]
                    read = mc.calls.count(0x9D) > calls[role]        # F_READ: the pack's bytes read
                    check(scen == want[0] and read == want[1], '%s: stage %d shown %s, read %s' % (label, stage, *want))
                    if want[0]:
                        pages = pages_of(nxb.entry(r['pack'], nxb.key(nxb.KIND_PLACE, stage)))
                        check(held == stage and all(bytes(mc.page(STAGE_PAGE + k)) == p for k, p in enumerate(pages)),
                              '%s: stage %d in the stage pages' % (label, stage))
        bad = {k: v for k, v in chk.c.items() if k.endswith('!')}
        check(not bad, '%s: every option as the base' % label)
        if bad:
            c.update({'%s: %s' % (label, k): v for k, v in bad.items()})
        return chk
    pack = r['pack']
    h = nxb.header(pack)
    rows = nxb.table(pack)
    # the pack present: each stage once, a held stage not read again, then back to City
    run(pack, [(0x8DF9, 0, (1, True)), (0x8DF9, 0, (1, False)), (0x8DF9, 1, (1, True)), (0x8DF9, 2, (1, True)),
               (0x8DF9, 0, (1, True))], 'pack')
    run(None, [(0x8DF9, n, (0, False)) for n in (0, 1, 2)], 'no pack')
    run(pack, [(0x8DF9, n, (0, False)) for n in (0, 1)], 'no path (an older loader)', path_in=False)
    damaged = bytearray(pack)
    damaged[rows[1][1] + 100] ^= 0x55                    # Country's entry: its CRC fails
    run(bytes(damaged), [(0x8DF9, 0, (1, True)), (0x8DF9, 1, (0, True)), (0x8DF9, 0, (1, False)),
                         (0x8DF9, 1, (0, False)), (0x8DF9, 2, (1, True))], 'one damaged entry')
    entries = {k: nxb.entry(pack, k) for k, *_ in rows}
    other = nxb.write(None, h['target_system'], 'wizball-1987', PACK_FITS, CODEC, entries)
    run(other, [(0x8DF9, 0, (0, True))], 'another game\'s pack')
    other = nxb.write(None, h['target_system'], PACK_GAME_ID, 'cobra.stages.2', CODEC, entries)
    run(other, [(0x8DF9, 0, (0, True))], 'another fit')
    other = nxb.write(None, h['target_system'], PACK_GAME_ID, PACK_FITS, nxb.L2_320, entries)
    run(other, [(0x8DF9, 0, (0, True))], 'another codec')
    bent = dict(entries)
    bent[nxb.key(0, 1)] = bytes([7]) + entries[nxb.key(0, 1)][1:]            # seven pages: not this codec
    run(nxb.write(None, h['target_system'], PACK_GAME_ID, PACK_FITS, CODEC, bent),
        [(0x8DF9, 1, (0, True)), (0x8DF9, 1, (0, False)), (0x8DF9, 2, (1, True))], 'an entry the codec refuses')
    # each stage's picture on Layer 2: the stage read, then frames at random scrolls
    chk = OptionCheck(patch, r, pack)
    chk.syms = r['syms']
    for role in ('scenery', 'both'):
        chk.opts[role][0].syms, chk.opts[role][0].mem0 = r['syms']['scenery'], mem0
    for stage in range(3):
        chk.event(0x8DF9, *state(0x8DF9, stage), frame='stage %d' % stage)
        for k in range(6):
            scroll = (rnd.choice((0, 0x80)), rnd.randrange(256), rnd.randrange(8), rnd.randrange(256), rnd.randrange(24))
            for site in (0x9E24, 0x8E48, 0x9D10, 0x9D0B):
                chk.event(site, *state(site, stage, scroll), frame='stage %d scroll %d' % (stage, k))
            for role in ('scenery', 'both'):
                n, wrong = _picture_check(chk.opts[role][0], pictures, stage)
                c['picture pixels compared'] += n
                check(n > 5000 and not wrong, '%s: %s picture on Layer 2' % (role, STAGES[stage]))
    bad = {k: v for k, v in chk.c.items() if k.endswith('!')}
    check(not bad, 'stages and scrolls: every option as the base')
    c.update(bad)
    if not negatives:
        return c
    # negative controls: each fault must be caught
    def faulty(role_bytes):
        out = dict(r)
        for role, at, data in role_bytes:
            banks = {k: bytearray(v) for k, v in nxc.nex_banks(r[role]).items()}
            bank, off = at
            banks[bank][off:off + len(data)] = data
            out[role] = (bytes(nxc.extended_header(r[role][:512], dict(added=[]))) + nxc.nex_screen(r[role]) +
                         b''.join(bytes(banks[k]) for k in nxc.ORDER if k in banks))
        return out

    def find(role, page, start, pat):
        pg = nxc.nex_banks(r[role])[page // 2][page % 2 * PAGE:(page % 2 + 1) * PAGE]
        return (page // 2, page % 2 * PAGE + pg.index(bytes.fromhex(pat), start - 0xC000))
    neg = {
        'bridge s_cap without the game\'s LD HL': [(ro, (2, b['s_cap'] - 0x8000), bytes(3)) for ro in ('scenery', 'both')],
        'bridge e_life without the game\'s store': [(ro, (2, b['e_life'] - 0x8000), bytes(3)) for ro in ('enhanced', 'both')],
        'bridge s_cap leaving Painted scenery\'s page in slot 6': [(ro, (2, b['s_cap'] + 10 - 0x8000), bytes(4))
                                                                   for ro in ('scenery', 'both')],
        's_round showing a stage it does not hold': [(ro, find(ro, S_PAGE, r['syms']['scenery']['s_round'], '2001'),
                                                     bytes(2)) for ro in ('scenery', 'both')],
    }
    caught = 0
    for label, change in neg.items():
        f = faulty(change)
        sub = collections.Counter()
        chk = OptionCheck(patch, f, None if 'does not hold' in label else pack)
        chk.syms = r['syms']
        for site, stage in ((0x9E24, 0), (0x8EA4, 0), (0x8DF9, 0)):
            chk.event(site, *state(site, stage), frame=label)
        mc = chk.opts['scenery'][0]
        hit = any(k.endswith('!') for k in chk.c) or ('does not hold' in label and mc.kept.get(b['s_scen']) == 1)
        caught += hit
        check(hit, 'negative control caught: %s' % label)
    # the reader's CRC check off, with Country damaged: the stage must not show
    f = faulty([(ro, (READER_PAGE // 2, READER_PAGE % 2 * PAGE + rs['nxb_crc_cmp'] - 0xE000), b'\xB7\xC9')
                for ro in ('scenery', 'both')])
    chk = OptionCheck(patch, f, bytes(damaged))
    chk.syms = r['syms']
    chk.event(0x8DF9, *state(0x8DF9, 1), frame='crc off')
    hit = chk.opts['scenery'][0].kept.get(b['s_scen']) == 1
    caught += hit
    check(hit, 'negative control caught: the reader\'s CRC check off (a damaged stage shown)')
    c['negative controls caught'] = caught
    return c


def stage_export_image(entry):
    import io
    from PIL import Image
    return Image.open(io.BytesIO(stage_export(entry))).convert('RGB')


OUTPUTS = (('base', 'cobra_sprites.nex'), ('enhanced', 'cobra_enhanced.nex'), ('scenery', 'cobra_scenery.nex'),
           ('both', 'cobra_both.nex'))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.cobra_enhanced', description=__doc__.split('\n\n')[0])
    ap.add_argument('cmd', choices=['build'])
    ap.add_argument('sprites_nex', help="auto's cobra_sprites.nex before the options (the sprite build)")
    ap.add_argument('paint_dir', help='the painted set (specnext reference/cobra/)')
    ap.add_argument('-o', '--out', default='.')
    ap.add_argument('--pack-path', help="a test build's path of the pack (a release build leaves it to the loader)")
    a = ap.parse_args(argv)
    if not present(a.paint_dir):
        sys.exit('the painted set is not complete in %s (%s and the frames it names)' % (a.paint_dir, ', '.join(inputs())))
    r = build(open(a.sprites_nex, 'rb').read(), a.paint_dir, a.pack_path)
    os.makedirs(a.out, exist_ok=True)
    for role, name in OUTPUTS:
        open(os.path.join(a.out, name), 'wb').write(r[role])
        print('%s  %s' % (name, hashlib.md5(r[role]).hexdigest()))
    open(os.path.join(a.out, 'cobra.nxb'), 'wb').write(r['pack'])
    print('cobra.nxb  %d bytes  %s  %s' % (len(r['pack']), hashlib.sha256(r['pack']).hexdigest(), r['info']))


if __name__ == '__main__':
    main()

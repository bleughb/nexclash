"""Cobra: "Enhanced colours" (1.4), the painted set over the sprite build. GPL-3.0-or-later.

    python -m nexclash.cobra_enhanced build SPRITES_NEX PAINT_DIR [-o OUT]
        SPRITES_NEX: cobra_sprites.nex (auto); PAINT_DIR: the painted set (present(); specnext reference/cobra/).
        Writes OUT/cobra_enhanced.nex.

auto builds it when the painted set is beside the snapshot (cobra.auto); the .nxc offers it as Enhanced colours
(nxcout: NAME_enhanced.nex). It starts from the sprite build's banks and adds:
- Sprites: every painted frame (SPRITE_LAYOUT names each frame's PNG and image; SPRITE_PALETTE, index 0 = default)
  becomes a colour map for cobra.colour_tables and repaints the prepared-pattern store. The upload tries the stored
  whole image first; a top-clipped plot finds its prepared image by its end (asm/cobra_enhanced_clipped.asm, hook
  page 0x4B90) and a clipped plane must fit its image (plane_fits, 0x5F40).
- Scenery: each stage's 2048 x 144 painting as deduplicated 8 x 8 Layer 2 tiles from page 43 (a map page, a ground
  page, the pattern pages), its own palette (at most 239 colours). Factory's code-0 cells share one stripe whose 8
  colours turn with the game's rib phase (palette 240-247).
- Ground: the 48 x 16 painting in 4 fine phases as tilemap patterns and 24 maps, moved with the game's ground.
- Panel: cobra_enhanced_hud.make per weapon (pages 60-63) on the tilemap, kept live by asm/cobra_enhanced_hud.asm.
- Code: page 42 (asm/cobra_enhanced_display.asm); trampolines in bank 2 at 0xAE36 (asm/cobra_enhanced_bridge.asm)
  and the nine game SITES. Every write checks the sprite build's bytes there first (replace).
The assembler is the pinned sjasmplus (tools/sjasmplus), run on files this build writes beside the sources.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

from . import cobra, nxc
from . import cobra_enhanced_hud as hud

_HERE = os.path.dirname(os.path.abspath(__file__))
ASM = os.path.join(_HERE, '..', 'asm')
PAGE = 8192
STAGES = ('city', 'country', 'factory')
PICTURE = 'cobra_%s_painted.png'            # 2048 x 144: the stage's scenery (rows 0-127) over its ground
GROUND = 'cobra_%s_ground_painted.png'      # 48 x 16: the scrolling ground
SPRITE_LAYOUT = 'cobra_sprites_painted_layout.json'     # [{address, file, row_pairs | bullet}]
SPRITE_PALETTE = 'cobra_sprites_palette.json'           # {"colours": 16 RGB333 digit strings}
FACTORY_MAP = 0x63DE                        # Factory's map: 8 rows of 256 bytes, (code, colour) per 16 x 16 cell
FIRST_PAGE, HUD_PAGE, CODE_PAGE = 43, 60, 42
# game sites in bank 2: (address, the sprite build's bytes, the jump or call into the trampolines at 0xAE36)
SITES = ((0xA241, '111113181a', 'c3f2ae0000'),      # snake and duck attributes -> panel
         (0x8EA4, '32d8fc', 'cdfdae'),              # life counter store -> panel
         (0x9E24, '2af68b', 'cd60ae'),              # ground scroll position captured
         (0x9D0B, 'fd21b0fc', 'c370ae00'),          # DrawMap epilogue -> Layer 2 scenery
         (0x9D10, 'cd539d', 'cd80ae'),              # PushGroundGraphics -> tilemap ground
         (0x8E48, 'cd4da0', 'cd90ae'),              # DrawStars -> stars through Layer 2
         (0x8DDD, 'c36239', 'c3e0ae'),              # round start: Layer 2 and the tilemap off
         (0x8F15, 'cd69a3', 'cdc0ae'),              # Sprint (text screens): the same
         (0x8F2F, 'cd1ba9', 'cdd0ae'))              # SwapInGameMap: the same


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


def stage_art(paint_dir, name, first, mem):
    """One stage's painting -> ([map page, ground page, pattern pages...], palette bytes, stripe palette bytes, tiles)."""
    from PIL import Image
    world = Image.open(os.path.join(paint_dir, PICTURE % name)).convert('RGB')
    ground = Image.open(os.path.join(paint_dir, GROUND % name)).convert('RGB')
    if world.size != (2048, 144) or ground.size != (48, 16):
        raise ValueError('%s: the stage is 2048 x 144, its ground 48 x 16' % name)
    colours = sorted(c for count, c in world.getcolors(256) or ())
    if not 0 < len(colours) < 240:
        raise ValueError('%s: %d colours, at most 239' % (PICTURE % name, len(colours)))
    lookup = {c: i for i, c in enumerate(colours)}
    patterns = {}
    tilemap = bytearray()
    stripe = None
    for x0 in range(0, 2048, 8):
        for y0 in range(0, 128, 8):
            if name == 'factory' and mem[FACTORY_MAP + (y0 // 16) * 256 + (x0 // 16) * 2] == 0:
                row = [world.getpixel((x0 + x, y0)) for x in range(8)]
                if stripe is not None and row != stripe:
                    raise ValueError('factory: the code-0 cells must share one stripe (x %d, y %d)' % (x0, y0))
                stripe = row
                data = bytes(240 + x for x in range(8) for y in range(8))
            else:
                data = bytes(lookup[world.getpixel((x0 + x, y0 + y))] for x in range(8) for y in range(8))
            idx = patterns.setdefault(data, len(patterns))
            tilemap.extend((idx % 128, first + 2 + idx // 128))
    ground_palette = sorted(c for count, c in ground.getcolors(16) or ())
    if not 0 < len(ground_palette) <= 15:
        raise ValueError('%s: at most 15 colours' % (GROUND % name))
    gp = {c: i for i, c in enumerate(ground_palette)}
    ground_tiles = bytes(gp[ground.getpixel(((x0 + x + shift) % 48, y0 + y))] * 16
                         + gp[ground.getpixel(((x0 + x + shift + 1) % 48, y0 + y))]
                         for shift in (0, 2, 4, 6) for y0 in (0, 8) for x0 in range(0, 48, 8)
                         for y in range(8) for x in range(0, 8, 2))
    ground_maps = bytes(byte for phase in range(0, 48, 2) for row in (0, 1) for col in range(27)
                        for byte in (12 * ((phase % 8) // 2) + 6 * row + (phase // 8 + col) % 6, 0))
    ground_data = ground_tiles + b''.join(map(pal9, ground_palette)).ljust(32, b'\0') + ground_maps
    patt = b''.join(patterns)
    return ([tilemap, ground_data] + [patt[i:i + PAGE] for i in range(0, len(patt), PAGE)],
            bytes([len(colours)]) + b''.join(map(pal9, colours)), b''.join(map(pal9, stripe or [])), len(patterns))


def assemble(work, source):
    """asm/SOURCE with the pinned sjasmplus in work (its INCBINs come from there)."""
    sys.path.insert(0, os.path.join(_HERE, '..', 'tools', 'sjasmplus'))
    import sjasm
    r = subprocess.run([sjasm.find(), '--nologo', '--zxnext', '--msg=war', '-I' + work,
                        os.path.abspath(os.path.join(ASM, source))], cwd=work, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('sjasmplus %s: %s' % (source, (r.stdout + r.stderr)[-600:]))


def build(base, paint_dir):
    """The sprite build's bytes + the painted set -> (Enhanced .nex bytes, info)."""
    banks = {k: bytearray(v) for k, v in nxc.nex_banks(base).items()}
    need = {0, 2, 5, 12, 13} | set(cobra.COLOUR_BANKS) | set(cobra.STORE_BANKS)
    if not need <= set(banks):
        raise ValueError('not a Cobra sprite build: banks %s missing' % sorted(need - set(banks)))
    with tempfile.TemporaryDirectory() as work:
        spritepal, info = sprites(paint_dir, banks, work)
        mem = bytes(16384) + banks[5] + banks[2] + banks[0]
        pages, meta, pg = {}, [], FIRST_PAGE
        for name in STAGES:
            data, pal, stripe, tiles = stage_art(paint_dir, name, pg, mem)
            info['%s tiles' % name] = tiles
            meta.append((pg, pal))
            for p in data:
                pages[pg] = bytes(p).ljust(PAGE, b'\0')
                pg += 1
            if stripe:
                open(os.path.join(work, 'stripes.bin'), 'wb').write(stripe * 2)
        if pg > HUD_PAGE:
            raise ValueError('cobra_enhanced: the stages need pages %d-%d, the panel starts at %d' % (FIRST_PAGE, pg - 1, HUD_PAGE))
        for weapon in range(4):
            pages[HUD_PAGE + weapon] = hud.make(mem, weapon).ljust(PAGE, b'\0')
        open(os.path.join(work, 'hudpal.bin'), 'wb').write(
            b''.join(pal9(tuple(int(c) * 255 / 7 for c in rgb)) for rgb in hud.COLOURS))
        open(os.path.join(work, 'palette.bin'), 'wb').write(spritepal)
        for i, (_, pal) in enumerate(meta):
            open(os.path.join(work, 'stage%d.bin' % i), 'wb').write(pal)
        open(os.path.join(work, 'maps.inc'), 'w').write('map_pages: db ' + ','.join(str(m[0]) for m in meta) + '\n')
        for source in ('cobra_enhanced_display.asm', 'cobra_enhanced_bridge.asm', 'cobra_enhanced_clipped.asm'):
            assemble(work, source)
        out = {n: open(os.path.join(work, n + '.bin'), 'rb').read() for n in ('clipped', 'display', 'plane', 'bridge')}
    replace(banks[13], 0xB90, bytes(len(out['clipped'])), out['clipped'])
    if len(out['display']) > PAGE:
        raise ValueError('cobra_enhanced: display code is %d bytes, a page holds %d' % (len(out['display']), PAGE))
    pages[CODE_PAGE] = out['display'].ljust(PAGE, b'\0')
    for number, data in pages.items():
        bank = banks.setdefault(number // 2, bytearray(2 * PAGE))
        bank[(number % 2) * PAGE:(number % 2 + 1) * PAGE] = data
    replace(banks[13], 0x1F40, bytes(len(out['plane'])), out['plane'])
    replace(banks[13], 0x82A, bytes.fromhex('19cb3c'), bytes.fromhex('c3405f'))     # the plane search -> plane_fits
    replace(banks[2], 0x2E36, bytes(len(out['bridge'])), out['bridge'])
    for address, before, after in SITES:
        replace(banks[2], address - 0x8000, bytes.fromhex(before), bytes.fromhex(after))
    added = sorted(set(banks) - set(nxc.nex_banks(base)))
    header = nxc.extended_header(base[:512], dict(added=added))
    info['banks added'] = '%d-%d' % (added[0], added[-1])
    return bytes(header) + nxc.nex_screen(base) + b''.join(banks[b] for b in nxc.ORDER if b in banks), info


def main(argv=None):
    import argparse
    import hashlib
    ap = argparse.ArgumentParser(prog='python -m nexclash.cobra_enhanced', description=__doc__.split('\n\n')[0])
    ap.add_argument('cmd', choices=['build'])
    ap.add_argument('sprites_nex', help="auto's cobra_sprites.nex")
    ap.add_argument('paint_dir', help='the painted set (specnext reference/cobra/)')
    ap.add_argument('-o', '--out', default='.')
    a = ap.parse_args(argv)
    if not present(a.paint_dir):
        sys.exit('the painted set is not complete in %s (%s and the frames it names)' % (a.paint_dir, ', '.join(inputs())))
    nex, info = build(open(a.sprites_nex, 'rb').read(), a.paint_dir)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, 'cobra_enhanced.nex')
    open(path, 'wb').write(nex)
    print('%s  %s  %s' % (path, hashlib.md5(nex).hexdigest(), info))


if __name__ == '__main__':
    main()

"""Recipe assets both ways: the file a .nxcr asset exports to, and back to the bytes the build uses.

A recipe (.nxcr) lists every asset a patch or its picture pack adds or changes, each with a codec: how its bytes become
a file a person edits (a PNG, a CSV) and how that file becomes the bytes again. Every codec here reads the file the nxc
tools write (tools/nxcr_preview.py export, which NXC Workbench uses) and gives back exactly the bytes it came from, so an
asset exported and imported unchanged rebuilds the same .nxc and .nxb byte for byte (docs/formats/NXB.md, "Recipes").

Codecs the nxc tools export today (import here):
  nxc.next-patterns-4bpp@1        4-bit sprite patterns: a PNG 16 wide, a pattern every 16 rows, palette index = the nibble
  nxc.next-palette@1              Next colours, two bytes each (RRRGGGBB, then the blue's last bit): an RGB PNG, 16 a row,
                                  8 x 8 pixels a colour
  nxc.trainers@1                  the patch's cheats (TRN1): a CSV, a row a POKE (trainer, name, poke, bank, offset, value)
  nxc.spectrum-loading-screen@1   the loading screen: a 256 x 192 PNG in the 16 Spectrum colours. A picture does not say
                                  which colour of a cell is ink, so a cell that shows what the original shows keeps the
                                  original's bytes; a changed cell gets paper = its top left pixel's colour, ink = its other.
  nxcr.mono@1                     one bit a pixel: a PNG width x height, the bytes row after row, the top bit leftmost
  nxcr.text@1, nxcr.text-slot@1   text in a one-byte glyph map: a UTF-8 line; text@1 padded to its span with the pad
                                  glyph, text-slot@1 ended by its terminator (the same length: the code goes on after it)
  nxc.next-pattern-bytes@1        bytes as they are: an indexed PNG 16 wide, a byte a pixel
  nxc.indexed-blocks@1            palette numbers laid out as rectangles (runs): an indexed PNG; zx0_lengths: each 8K page
                                  packed with zx0, read back as the pages unpacked (the build packs them again)
Codecs only this toolkit reads and writes so far (pending in the recipe: the nxc tools do not export them yet):
  nxc.layer2-320x256-zx0@1        a picture pack entry (nxb.py): an indexed PNG 320 x 256, its palette the entry's colours,
                                  and the palette's own bytes (the priority bit too) in a text chunk, nxc-next-palette
  nxc.layer2-256x160-zx0@1        a picture pack entry: five u16 lengths, then five zx0 streams of 32 lines of 256 (a
                                  length of 0: the strip is all palette number params.fill); an indexed PNG 256 x 160,
                                  shown in the palette at params.palette (the patch's: the entry holds palette numbers only)
  nxc.layer2-256x192-zx0@1        a picture pack entry: six u16 lengths, then six zx0 streams of 32 lines of 256 (a
                                  length of 0: the strip is all palette number params.fill); an indexed PNG 256 x 192,
                                  shown in the palette at params.palette (the patch's: the entry holds palette numbers only)
  nxc.u16-table@1                 a table of 16-bit values, least significant byte first: a CSV, index and value
  nxc.byte-lines@1                records each ended by params.terminator: a text file, a line a record, its bytes in
                                  hex (the terminator included), params.lines of them
  nxc.image-4bpp@1                images of width x height pixels, 4 bits a pixel (the high nibble the left one), a row
                                  at a time, one after another (the Next's 8 x 8 tiles are width = height = 8): an
                                  indexed PNG, per_row images a row, index = the nibble, 255 outside the images
  nxc.keep-planes-4bpp@1          image lines width pixels wide: width / 2 bytes of 4-bit colours, then width / 2 bytes
                                  of 4-bit keep masks (0: the colour shows, 15: the pixel under it stays), rows[i]
                                  lines for image i: an indexed PNG, per_row images a row, index = the colour where
                                  the mask is 0 and 16 + the colour where it is 15, 255 outside the images
  nxc.tilemap-8bit@1              a tilemap, a byte a tile, columns a row: a CSV, a line a row of the map
  nxc.next-palette-8bit@1         Next colours, a byte each (RRRGGGBB, as NEXTREG 0x41 takes them): an RGB PNG as
                                  nxc.next-palette@1's, the blue's third bit as the Next makes it (the OR of the two)
  nxc.nzs-backdrop-zx0@1          The New Zealand Story's picture pack entry (a world's backdrop): an indexed PNG, the
                                  world's repeating picture in its first stage's colours (index 0-15) above four rows of
                                  16 swatches, its four stages' colours (index 0-63), their own bytes in the text chunk
                                  nxc-next-palette; the stages' shifts and the levels' floors as JSON in nxc-nzs-layout
  nxc.nodes-of-yesod-backdrop-zx0@1  Nodes of Yesod's picture pack entry (a plane): an indexed PNG 256 x 192, a pixel its
                                  Layer 2 palette number (params.first to params.first + 15), the PNG's palette the
                                  entry's 16 colours at those numbers, their own bytes in the text chunk nxc-next-palette
  nxc.ula-plus-palette@1          (import) ULA+ colours, one byte each (GGGRRRBB), as nxcr_preview exports them: an RGB
                                  PNG, 16 a row, 8 x 8 pixels a colour
  nxc.super-tank-simulator-scenery-zx0@1
                                  Super Tank Simulator's painted scenery (its .nxb's entry): an indexed PNG 256 x 448,
                                  the panel (rows 0-191, both Layer 2 buffers) above the seven tile pages and the font
                                  page (16 x 8 slots of 8 x 8 each, two pages a row); its palette the entry's, with the
                                  palette's bytes in nxc-next-palette and the tile and level tables in nxc-sts-layout
  nxc.match-day-pitch-zx0@1       Match Day's picture pack entry: an indexed PNG 1024 x 208, the pitch in rows 0-183 and
                                  the twelve crowd tiles (32 x 24, the game's order) side by side in rows 184-207, the
                                  rest of those rows index 0; its palette the entry's colours, their own bytes in the text
                                  chunk nxc-next-palette
"""
import csv
import io
import json

from PIL import Image, PngImagePlugin

L2_CHUNK = 'nxc-next-palette'


def _rgb(hi, lo):
    """Two palette bytes -> (r, g, b) at 8 bits, as nxcr_preview.next_palette shows them."""
    c = hi << 1 | (lo & 1)
    return tuple(((c >> s) & 7) * 255 // 7 for s in (6, 3, 0))


def _nine(rgb):
    """(r, g, b) at 8 bits -> the two bytes: each channel back to its 3 bits (exact for any colour _rgb gives)."""
    r, g, b = (round(v * 7 / 255) for v in rgb[:3])
    return r << 5 | g << 2 | b >> 1, b & 1

# ---- nxc.next-palette-8@1 ----
# The Next's 8-bit colours as NextReg 0x41 takes them, a byte each: RRRGGGBB (Army Moves' ULA colours under the panel
# and on the menus). The file is nxc.next-palette-8bit@1's swatch grid (palette8_export / palette8_import below: each
# colour as the Next shows it, its ninth bit the OR of its two blue bits), so the two codecs share one file format.

NEXT_PALETTE_8 = 'nxc.next-palette-8@1'


# ---- nxc.next-patterns-4bpp@1 ----

def patterns_4bpp_import(path, length):
    """-> length bytes of 4-bit patterns from the exported PNG (mode P, 16 x length / 8, indices 0-15)."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (16, length // 8) or length % 128:
            raise ValueError('%s: 4-bit patterns are an indexed PNG 16 x %d' % (path, length // 8))
        px = im.tobytes()
    if max(px) > 15:
        raise ValueError('%s: a 4-bit pattern uses indices 0 to 15' % path)
    return bytes(px[i] << 4 | px[i + 1] for i in range(0, len(px), 2))


# ---- nxc.next-palette@1 ----

def palette_import(path, length):
    """-> length bytes (length / 2 colours) from the exported RGB PNG: 16 colours a row, 8 x 8 pixels each."""
    count = length // 2
    with Image.open(path) as im:
        im = im.convert('RGB')
        if length % 2 or im.size != (128, 8 * ((count + 15) // 16)):
            raise ValueError('%s: %d colours are an RGB PNG 128 x %d' % (path, count, 8 * ((count + 15) // 16)))
        out = bytearray()
        for i in range(count):
            x, y = 8 * (i % 16), 8 * (i // 16)
            colour = im.getpixel((x, y))
            if any(im.getpixel((x + dx, y + dy)) != colour for dx in range(8) for dy in range(8)):
                raise ValueError('%s: colour %d is not one colour over its 8 x 8 square' % (path, i))
            out += bytes(_nine(colour))
    return bytes(out)


# ---- nxc.layer2-256x128@1 (a picture pack entry, palette numbers as they are) ----
# Pending in the recipe (the nxc tools do not export it yet). The entry: 32,768 bytes, 256 x 128 palette numbers row
# after row, not packed (Game Over's world backdrops, shown from their pages as they are). The file: an indexed PNG
# 256 x 128 shown in the palette at params.palette (the patch's: the entry holds palette numbers only, so a repainted
# backdrop keeps to that palette's numbers).

L2_256X128 = 'nxc.layer2-256x128@1'


def l2_256x128_export(pixels, palette):
    """(32,768 palette numbers, 512 palette bytes) -> PNG bytes: indexed 256 x 128 in that palette."""
    if len(pixels) != 256 * 128 or len(palette) != 512:
        raise ValueError('a 256 x 128 picture is 32,768 palette numbers, shown in 256 colours (512 bytes)')
    im = Image.frombytes('P', (256, 128), bytes(pixels))
    im.putpalette([v for i in range(256) for v in _rgb(palette[2 * i], palette[2 * i + 1])])
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def l2_256x128_import(path):
    """-> the 32,768 palette numbers of an indexed PNG 256 x 128."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 128):
            raise ValueError('%s: a 256 x 128 picture is an indexed PNG 256 x 128' % path)
        return im.tobytes()


# ---- nxc.layer2-256x192-zx0@1 (a picture pack entry, palette numbers only: a whole screen) ----
# Pending in the recipe (the nxc tools do not export it yet). The entry: six u16 lengths, then six zx0 streams, stream
# k lines 32k to 32k + 31 of 256 (an 8K Layer 2 page; a length of 0: the strip is all palette number params.fill)
# (Gauntlet's front-end pages). The file: an indexed PNG 256 x 192 shown in the palette at params.palette (the
# patch's: the entry holds palette numbers only, so a repainted page keeps to that palette's numbers); the build packs
# it again.

L2_256X192 = 'nxc.layer2-256x192-zx0@1'


def l2_256x192_decode(entry, fill):
    """A pack entry -> its 49,152 palette numbers, row after row."""
    from . import nxc
    if len(entry) < 12:
        raise ValueError('a 256 x 192 entry starts with its six strips\' lengths')
    out, at = bytearray(), 12
    for k in range(6):
        n = entry[2 * k] | entry[2 * k + 1] << 8
        strip = nxc.unzx0(entry[at:at + n], 8192) if n else bytes((fill,)) * 8192
        if len(strip) != 8192:
            raise ValueError('a 256 x 192 entry\'s strip %d unpacks to %d bytes, not 8,192' % (k, len(strip)))
        out += strip
        at += n
    if at != len(entry):
        raise ValueError('a 256 x 192 entry\'s lengths do not add up to it')
    return bytes(out)


def l2_256x192_encode(pixels):
    """49,152 palette numbers, row after row -> a pack entry: six u16 lengths, then the six 8K strips (32 lines each)
    packed with the pinned zx0."""
    from . import nxc, nxcout
    if len(pixels) != 256 * 192:
        raise ValueError('a 256 x 192 picture is 49,152 palette numbers')
    nxc.ZX0_DIR = nxcout.zx0_dir()
    packed = [nxc.zx0(bytes(pixels[k * 8192:(k + 1) * 8192])) for k in range(6)]
    return b''.join(len(z).to_bytes(2, 'little') for z in packed) + b''.join(packed)


def l2_256x192_export(pixels, palette):
    """(49,152 palette numbers, 512 palette bytes) -> PNG bytes: indexed 256 x 192 in that palette."""
    if len(pixels) != 256 * 192 or len(palette) != 512:
        raise ValueError('a 256 x 192 picture is 49,152 palette numbers, shown in 256 colours (512 bytes)')
    im = Image.frombytes('P', (256, 192), bytes(pixels))
    im.putpalette([v for i in range(256) for v in _rgb(palette[2 * i], palette[2 * i + 1])])
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def l2_256x192_import(path):
    """-> the 49,152 palette numbers of an indexed PNG 256 x 192."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 192):
            raise ValueError('%s: a 256 x 192 picture is an indexed PNG 256 x 192' % path)
        return im.tobytes()


# ---- nxc.trainers@1 ----

def trainers_import(path):
    """-> [(name, [(bank, offset, value)])] in the order of the CSV, as TRN1 blocks hold them (nxc.trn1)."""
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != ['trainer', 'name', 'poke', 'bank', 'offset', 'value']:
        raise ValueError('%s: not a trainer table' % path)
    out = []
    for row in rows[1:]:
        n, name, k, bank, offset, value = row
        n, k = int(n), int(k)
        if n == len(out) + 1 and k == 1:
            out.append((name, []))
        elif n != len(out) or k != len(out[-1][1]) + 1 or name != out[-1][0]:
            raise ValueError('%s: rows out of order at trainer %s, poke %s' % (path, n, k))
        out[-1][1].append((int(bank), int(offset), int(value)))
    return out


# ---- nxc.spectrum-loading-screen@1 ----

def _screen_cell(scr, cx, cy):
    """The 64 pixels of a cell as palette indices (bright + ink or paper), as nxcr_preview.spectrum_screen draws them."""
    attr = scr[6144 + cy * 32 + cx]
    ink, paper, bright = attr & 7, (attr >> 3) & 7, (attr >> 3) & 8
    out = []
    for y in range(cy * 8, cy * 8 + 8):
        byte = scr[(y // 64) * 2048 + (y % 8) * 256 + (y % 64 // 8) * 32 + cx]
        out += [bright + (ink if byte & (128 >> b) else paper) for b in range(8)]
    return out


def screen_import(path, original):
    """-> the 6,912 bytes from the exported PNG. original: the screen the patch carries, whose bytes a cell keeps while
    it shows the same; a changed cell: paper the top left pixel's colour, ink its other colour, bright from them."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 192):
            raise ValueError('%s: a loading screen is an indexed PNG 256 x 192' % path)
        px = im.tobytes()
    if max(px) > 15:
        raise ValueError('%s: the 16 Spectrum colours are indices 0 to 15' % path)
    out = bytearray(original)
    for cy in range(24):
        for cx in range(32):
            cell = [px[(cy * 8 + y) * 256 + cx * 8 + x] for y in range(8) for x in range(8)]
            if cell == _screen_cell(original, cx, cy):
                continue
            colours = sorted(set(cell), key=cell.index)
            paper = colours[0]
            ink = colours[1] if len(colours) > 1 else paper
            if len(colours) > 2 or (paper & 8) != (ink & 8) and paper & 7 and ink & 7:
                raise ValueError('%s: cell (%d, %d) has more than a Spectrum cell can show' % (path, cx, cy))
            bright = (paper | ink) & 8
            out[6144 + cy * 32 + cx] = bright << 3 | (paper & 7) << 3 | (ink & 7)
            for y in range(8):
                row = cy * 8 + y
                byte = 0
                for x in range(8):
                    if cell[y * 8 + x] == ink and ink != paper:
                        byte |= 128 >> x
                out[(row // 64) * 2048 + (row % 8) * 256 + (row % 64 // 8) * 32 + cx] = byte
    return bytes(out)


# ---- nxc.layer2-320x256-zx0@1 (a picture pack entry) ----

def l2_export(pixels, palette):
    """(81,920 bytes a column at a time, 512 palette bytes) -> PNG bytes: indexed 320 x 256, its palette the entry's
    colours, the palette's own bytes in the text chunk nxc-next-palette (hex)."""
    if len(pixels) != 320 * 256 or len(palette) != 512:
        raise ValueError('a 320 x 256 picture is 81,920 bytes and its palette 512')
    rows = bytes(pixels[x * 256 + y] for y in range(256) for x in range(320))
    im = Image.frombytes('P', (320, 256), rows)
    im.putpalette([v for i in range(256) for v in _rgb(palette[2 * i], palette[2 * i + 1])])
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, palette.hex())
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


def l2_import(path):
    """-> (pixels a column at a time, palette). A colour whose RGB is the chunk's keeps the chunk's two bytes (the
    priority bit with them); a changed colour gets its RGB at 9 bits and the chunk's priority bit for that index."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (320, 256):
            raise ValueError('%s: a picture pack entry is an indexed PNG 320 x 256' % path)
        rows = im.tobytes()
        rgb = (im.getpalette() or []) + [0] * 768
        kept = bytes.fromhex(im.text.get(L2_CHUNK, '')) if hasattr(im, 'text') else b''
    kept = kept if len(kept) == 512 else bytes(512)
    palette = bytearray()
    for i in range(256):
        colour = tuple(rgb[3 * i:3 * i + 3])
        hi, lo = kept[2 * i], kept[2 * i + 1]
        if _rgb(hi, lo) != colour:
            hi, lo = _nine(colour)[0], _nine(colour)[1] | (kept[2 * i + 1] & 0x80)
        palette += bytes((hi, lo))
    pixels = bytes(rows[y * 320 + x] for x in range(320) for y in range(256))
    return pixels, bytes(palette)


# ---- nxc.layer2-256x160-zx0@1 (a picture pack entry, palette numbers only) ----

def l2_256_decode(entry, fill):
    """A pack entry -> its 40,960 palette numbers, row after row."""
    from . import nxc
    if len(entry) < 10:
        raise ValueError('a 256 x 160 entry starts with its five strips\' lengths')
    out, at = bytearray(), 10
    for k in range(5):
        n = entry[2 * k] | entry[2 * k + 1] << 8
        out += nxc.unzx0(entry[at:at + n], 8192) if n else bytes((fill,)) * 8192
        at += n
    if at != len(entry) or len(out) != 256 * 160:
        raise ValueError('a 256 x 160 entry\'s lengths do not add up to it')
    return bytes(out)


def l2_256_export(pixels, palette):
    """(40,960 palette numbers, 512 palette bytes) -> PNG bytes: indexed 256 x 160 in that palette (its bytes in the
    text chunk nxc-next-palette)."""
    if len(pixels) != 256 * 160 or len(palette) != 512:
        raise ValueError('a 256 x 160 picture is 40,960 bytes and its palette 512')
    im = Image.frombytes('P', (256, 160), bytes(pixels))
    im.putpalette([v for i in range(256) for v in _rgb(palette[2 * i], palette[2 * i + 1])])
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, palette.hex())
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


def l2_256_import(path):
    """-> the 40,960 palette numbers. The colours are the patch's (its palette asset): only the numbers are read."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 160):
            raise ValueError('%s: a 256 x 160 entry is an indexed PNG 256 x 160' % path)
        return im.tobytes()


# ---- nxcr.mono@1 ----

def mono_import(path, width, height):
    """-> the bytes of a one-bit picture, row after row (the top bit leftmost), as nxcr_preview draws them."""
    with Image.open(path) as im:
        if im.size != (width, height):
            raise ValueError('%s: %d x %d, not %d x %d' % (path, im.size[0], im.size[1], width, height))
        if im.mode != '1':
            im = im.convert('L').point(lambda v: 255 if v >= 128 else 0).convert('1')
        return im.tobytes()


# ---- nxcr.text@1, nxcr.text-slot@1 ----

def text_import(a, path, length):
    """-> the span's bytes from the exported line, through the asset's glyph map."""
    p = a['params']
    glyphs, first = p['glyphs'], p['first']
    with open(path, encoding='utf-8', newline='') as f:
        text = f.read()
    text = text[:-1] if text.endswith('\n') else text
    text = text[:-1] if text.endswith('\r') else text
    if any(ch not in glyphs for ch in text):
        raise ValueError('%s: %r is not in the glyph map' % (path, next(ch for ch in text if ch not in glyphs)))
    data = bytes(first + glyphs.index(ch) for ch in text)
    if a['codec'] == 'nxcr.text@1':
        if len(data) > length:
            raise ValueError('%s: %d characters, the span holds %d' % (path, len(data), length))
        return data + bytes((first + glyphs.index(p['pad']),)) * (length - len(data))
    if p['end'] == 'terminator':
        data += bytes((p['terminator'],))
    elif p['end'] == 'length-u8':
        data = bytes((len(data),)) + data
    if len(data) != length:
        raise ValueError('%s: the slot holds %d bytes, its end included: the text gives %d' % (path, length, len(data)))
    return data


# ---- nxc.next-pattern-bytes@1 ----

def pattern_bytes_import(path, length):
    with Image.open(path) as im:
        if im.mode not in ('P', 'L') or im.size != (16, length // 16) or length % 16:
            raise ValueError('%s: %d bytes are an indexed PNG 16 x %d' % (path, length, length // 16))
        return im.tobytes()


# ---- nxc.indexed-blocks@1 ----

def indexed_blocks_import(a, path):
    """-> the bytes the asset's runs lay out (with zx0_lengths: its pages unpacked, for the build to pack again). A
    layout with bytes it does not show (skip, stride, tail) is refused: those bytes are not in the file."""
    p = a['params']
    if p.get('tail') or any(r.get('skip') or r.get('stride') not in (None, r['w'] * r['h']) for r in p['runs']):
        raise ValueError('%s: a layout with bytes it does not show cannot be read back' % a['file'])
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (p['width'], p['height']):
            raise ValueError('%s: an indexed PNG %d x %d' % (path, p['width'], p['height']))
        out = bytearray()
        for r in p['runs']:
            w, h = r['w'], r['h']
            for row in range(r['rows']):
                for col in range(r['cols']):
                    x, y = r.get('x', 0) + col * r.get('dx', w), r.get('y', 0) + row * r.get('dy', h)
                    out += im.crop((x, y, x + w, y + h)).tobytes()
    if p.get('packed_nibbles'):
        if max(out, default=0) > 15 or len(out) % 2:
            raise ValueError('%s: packed nibbles are palette numbers 0 to 15, in pairs' % path)
        out = bytearray(out[i] << 4 | out[i + 1] for i in range(0, len(out), 2))
    want = 8192 * len(p['zx0_lengths']) if 'zx0_lengths' in p else sum(s['length'] for s in a['spans'])
    if len(out) != want:
        raise ValueError('%s: the runs give %d bytes, the asset %d' % (path, len(out), want))
    return bytes(out)


# ---- nxc.u16-table@1 ----

def u16_export(data):
    """-> CSV text: index, value; a row a 16-bit value (least significant byte first in the bytes)."""
    if len(data) % 2:
        raise ValueError('a table of 16-bit values has an even length')
    out = io.StringIO()
    w = csv.writer(out, lineterminator='\n')
    w.writerow(['index', 'value'])
    for i in range(0, len(data), 2):
        w.writerow([i // 2, data[i] | data[i + 1] << 8])
    return out.getvalue()


def u16_import(path, length):
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != ['index', 'value'] or len(rows) - 1 != length // 2:
        raise ValueError('%s: a table of %d values (index, value)' % (path, length // 2))
    out = bytearray()
    for n, (i, v) in enumerate(rows[1:]):
        if int(i) != n or not 0 <= int(v) <= 0xFFFF:
            raise ValueError('%s: row %d' % (path, n + 1))
        out += int(v).to_bytes(2, 'little')
    return bytes(out)


# ---- nxc.byte-lines@1 ----

def byte_lines_export(data, terminator):
    """-> text: a line for each record, its bytes as two hex digits apart, the terminator last."""
    lines, cur = [], []
    for b in data:
        cur.append('%02X' % b)
        if b == terminator:
            lines.append(' '.join(cur))
            cur = []
    if cur:
        raise ValueError('the last record has no terminator')
    return '\n'.join(lines) + '\n'


def byte_lines_import(a, path, length):
    p = a['params']
    out = bytearray()
    with open(path, encoding='utf-8') as f:
        lines = [l.split() for l in f.read().splitlines() if l.strip()]
    if len(lines) != p['lines']:
        raise ValueError('%s: %d lines, %d records' % (path, len(lines), p['lines']))
    for n, line in enumerate(lines, 1):
        rec = bytes(int(x, 16) for x in line)
        if not rec or rec[-1] != p['terminator'] or p['terminator'] in rec[:-1]:
            raise ValueError('%s: line %d does not end with its terminator %02X, once' % (path, n, p['terminator']))
        out += rec
    if len(out) != length:
        raise ValueError('%s: %d bytes, the span holds %d (a new text the same length)' % (path, len(out), length))
    return bytes(out)


# ---- nxc.image-4bpp@1, nxc.keep-planes-4bpp@1: indexed sheets of images ----

PAD = 255           # an exported sheet's pixels outside the images: they must stay 255


def _sheet_palette(colours, keep=False):
    """An indexed sheet's palette: 0-15 the colours given ('#rrggbb'; shades of grey without), 16-31 magenta (a kept
    pixel, keep planes only), 255 mid grey."""
    pal = [0] * 768
    for i in range(16):
        c = colours[i] if colours and i < len(colours) else None
        pal[3 * i:3 * i + 3] = [int(c[1:][k:k + 2], 16) for k in (0, 2, 4)] if c else [i * 17] * 3
    if keep:
        for i in range(16, 32):
            pal[3 * i:3 * i + 3] = [255, 0, 255]
    pal[3 * PAD:3 * PAD + 3] = [128, 128, 128]
    return pal


def _sheet(cells, cw, ch, per_row, colours, keep=False):
    """cells: [rows of palette indices] -> indexed PNG bytes, per_row cells a row, each cw x ch, PAD around them."""
    per_row = max(1, min(per_row, len(cells)))
    height = ch * ((len(cells) + per_row - 1) // per_row)
    px = bytearray([PAD]) * (cw * per_row * height)
    for n, rows in enumerate(cells):
        x0, y0 = cw * (n % per_row), ch * (n // per_row)
        for y, row in enumerate(rows):
            px[(y0 + y) * cw * per_row + x0:(y0 + y) * cw * per_row + x0 + len(row)] = bytes(row)
    im = Image.frombytes('P', (cw * per_row, height), bytes(px))
    im.putpalette(_sheet_palette(colours, keep))
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def _unsheet(path, sizes, cw, ch, per_row, top):
    """An indexed sheet -> [rows of indices] for cells of sizes [(w, h)]; every index inside a cell at most top,
    every pixel outside the cells PAD."""
    per_row = max(1, min(per_row, len(sizes)))
    width, height = cw * per_row, ch * ((len(sizes) + per_row - 1) // per_row)
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (width, height):
            raise ValueError('%s: an indexed PNG %d x %d' % (path, width, height))
        px = bytearray(im.tobytes())
    cells = []
    for n, (w, h) in enumerate(sizes):
        x0, y0 = cw * (n % per_row), ch * (n // per_row)
        rows = []
        for y in range(h):
            at = (y0 + y) * width + x0
            row = bytes(px[at:at + w])
            if max(row) > top:
                raise ValueError('%s: image %d, line %d: an index above %d' % (path, n, y, top))
            rows.append(row)
            px[at:at + w] = bytes([PAD]) * w
        cells.append(rows)
    if any(v != PAD for v in px):
        raise ValueError('%s: a pixel outside the images is not %d' % (path, PAD))
    return cells


def image4_export(data, width, height, per_row=16, colours=None):
    """-> PNG bytes: the images, each width x height at 4 bits a pixel, per_row a row."""
    size = width * height // 2
    if width % 2 or not data or len(data) % size:
        raise ValueError('4-bit images of %d x %d are %d bytes each' % (width, height, size))
    cells = []
    for n in range(len(data) // size):
        img = data[n * size:(n + 1) * size]
        cells.append([bytes(v for b in img[y * width // 2:(y + 1) * width // 2] for v in (b >> 4, b & 15))
                      for y in range(height)])
    return _sheet(cells, width, height, per_row, colours)


def image4_import(path, length, width, height, per_row=16):
    size = width * height // 2
    if width % 2 or not length or length % size:
        raise ValueError('4-bit images of %d x %d are %d bytes each' % (width, height, size))
    cells = _unsheet(path, [(width, height)] * (length // size), width, height, per_row, 15)
    return bytes(row[x] << 4 | row[x + 1] for rows in cells for row in rows for x in range(0, width, 2))


def keep_planes_export(data, width, rows, per_row=16, colours=None):
    """-> PNG bytes: each image rows[i] lines of width pixels, index the colour (mask 0) or 16 + the colour (mask 15)."""
    if width % 2 or len(data) != width * sum(rows):
        raise ValueError('keep planes of %d lines, %d bytes a line, are %d bytes' % (sum(rows), width, width * sum(rows)))
    cells, at, half = [], 0, width // 2
    for n in rows:
        lines = []
        for y in range(n):
            colour, mask = data[at:at + half], data[at + half:at + width]
            at += width
            line = []
            for x in range(width):
                c = colour[x // 2] >> 4 if not x & 1 else colour[x // 2] & 15
                m = mask[x // 2] >> 4 if not x & 1 else mask[x // 2] & 15
                if m not in (0, 15):
                    raise ValueError('a keep mask nibble is 0 or 15, not %d' % m)
                line.append(c if m == 0 else 16 + c)
            lines.append(bytes(line))
        cells.append(lines)
    return _sheet(cells, width, max(rows), per_row, colours, keep=True)


def keep_planes_import(path, length, width, rows, per_row=16):
    if width % 2 or length != width * sum(rows):
        raise ValueError('keep planes of %d lines, %d bytes a line, are %d bytes' % (sum(rows), width, width * sum(rows)))
    out = bytearray()
    for lines in _unsheet(path, [(width, n) for n in rows], width, max(rows), per_row, 31):
        for line in lines:
            out += bytes((line[x] & 15) << 4 | line[x + 1] & 15 for x in range(0, width, 2))
            out += bytes((15 if line[x] & 16 else 0) << 4 | (15 if line[x + 1] & 16 else 0) for x in range(0, width, 2))
    return bytes(out)


# ---- nxc.tilemap-8bit@1 ----

def tilemap8_export(data, columns, rows):
    """-> CSV text: a line a row of the map, its tile numbers."""
    if len(data) != columns * rows:
        raise ValueError('a map of %d x %d is %d bytes' % (columns, rows, columns * rows))
    out = io.StringIO()
    w = csv.writer(out, lineterminator='\n')
    for y in range(rows):
        w.writerow(list(data[y * columns:(y + 1) * columns]))
    return out.getvalue()


def tilemap8_import(path, length, columns, rows):
    with open(path, newline='', encoding='utf-8') as f:
        lines = list(csv.reader(f))
    if length != columns * rows or len(lines) != rows or any(len(r) != columns for r in lines):
        raise ValueError('%s: a map of %d rows of %d tile numbers' % (path, rows, columns))
    out = bytes(int(v) for r in lines for v in r if 0 <= int(v) <= 255)
    if len(out) != length:
        raise ValueError('%s: a tile number is 0 to 255' % path)
    return out


# ---- nxc.next-palette-8bit@1 ----

def _blue3(v):
    """An 8-bit colour's ninth bit as the Next makes it: the OR of its two blue bits."""
    return (v | v >> 1) & 1


def palette8_export(data):
    """-> PNG bytes: RGB, 16 colours a row, 8 x 8 pixels each (nxc.next-palette@1's layout)."""
    count = len(data)
    im = Image.new('RGB', (16, (count + 15) // 16))
    for i, v in enumerate(data):
        im.putpixel((i % 16, i // 16), _rgb(v, _blue3(v)))
    im = im.resize((im.width * 8, im.height * 8), Image.Resampling.NEAREST)
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def palette8_import(path, length):
    out = bytearray()
    for hi, lo in zip(*[iter(palette_import(path, 2 * length))] * 2):
        if lo != _blue3(hi):
            raise ValueError('%s: colour %d is not one an 8-bit palette write gives' % (path, len(out)))
        out.append(hi)
    return bytes(out)


SPAN_CODECS = ('nxc.image-4bpp@1', 'nxc.keep-planes-4bpp@1', 'nxc.tilemap-8bit@1', 'nxc.next-palette-8bit@1')


def span_export(codec, data, p):
    """The bytes of a span asset -> its file's contents (bytes for a PNG, text for a CSV)."""
    if codec == 'nxc.image-4bpp@1':
        return image4_export(data, p['width'], p['height'], p.get('per_row', 16), p.get('colours'))
    if codec == 'nxc.keep-planes-4bpp@1':
        return keep_planes_export(data, p['width'], p['rows'], p.get('per_row', 16), p.get('colours'))
    if codec == 'nxc.tilemap-8bit@1':
        return tilemap8_export(data, p['columns'], p['rows'])
    if codec == 'nxc.next-palette-8bit@1':
        return palette8_export(data)
    raise ValueError('no exporter for %s' % codec)


# ---- nxc.nzs-backdrop-zx0@1 ----
# The entry: four stages of 16 colours (two bytes each, as NEXTREG 0x44 takes them); five levels of four bytes (number,
# stage, floor as u16; an unused one 255, 0, 0, 0); the tile set's length (u16); the tile set, one ZX0 stream. The tile set
# as the game's page holds it at its address: a 32-byte header (0 texture or 1 horizon; the unit's columns and rows in
# tiles; its sky, band and ground rows; half its columns; 16 x sky; four stages' column shift, row shift and stagger; the
# tiles' and the unit map's addresses, the band's and the sky's heights, u16 each; four zeros), the unit map (a tile number
# a cell, row by row), the 16 x 16 tiles in order of first use (128 bytes each: by column, two rows a byte, the upper one
# in the high nibble).
NZS_BACKDROP, NZS_LAYOUT = 'nxc.nzs-backdrop-zx0@1', 'nxc-nzs-layout'
NZS_LEVELS, NZS_STREAM = 5, 150


def nzs_backdrop_set(address, picture, layout):
    """A picture ([rows of 4-bit pixels], whole tiles) and its layout -> the tile set for that address."""
    cx, cy = len(picture[0]) // 16, len(picture) // 16
    sky, band, ground = layout['rows']
    order, cells = {}, bytearray()
    for r in range(cy):
        for c in range(cx):
            tile = bytes(picture[16 * r + y][16 * c + x] << 4 | picture[16 * r + y + 1][16 * c + x]
                         for x in range(16) for y in range(0, 16, 2))
            cells.append(order.setdefault(tile, len(order)) & 255)
    if len(order) > 256 or not 0 < cx < 256 or not 0 < cy < 256 or (sky + band + ground != cy if sky else band or ground):
        raise ValueError('a backdrop is whole tiles, at most 256 different ones, and its sky, band and ground rows add up')
    shifts = layout['shifts']
    head = bytes((1 if sky else 0, cx, cy, sky, band, ground, cx // 2, sky * 16 & 255))
    head += bytes(s[k] for k in range(3) for s in shifts)
    for v in (address + 32 + cx * cy, address + 32, band * 16, sky * 16):
        head += v.to_bytes(2, 'little')
    return head + bytes(4) + bytes(cells) + b''.join(order)


def nzs_backdrop_parts(blob):
    """A tile set -> (its address, the picture, the layout but its levels), or ValueError where it breaks the codec."""
    if len(blob) < 32 + 1 + 128:
        raise ValueError('a New Zealand Story tile set is too short')
    cx, cy = blob[1], blob[2]
    cells, tiles = blob[32:32 + cx * cy], blob[32 + cx * cy:]
    address = (blob[22] | blob[23] << 8) - 32
    if not cx or not cy or len(cells) != cx * cy or len(tiles) % 128 or 128 * max(cells) >= len(tiles):
        raise ValueError('a New Zealand Story tile set whose map does not fit its tiles')
    picture = [bytearray(16 * cx) for _ in range(16 * cy)]
    for k, n in enumerate(cells):
        y0, x0, t = k // cx * 16, k % cx * 16, tiles[128 * n:128 * n + 128]
        for i, b in enumerate(t):
            x, y = divmod(i, 8)
            picture[y0 + 2 * y][x0 + x], picture[y0 + 2 * y + 1][x0 + x] = b >> 4, b & 15
    layout = dict(address=address, rows=list(blob[3:6]), shifts=[[blob[8 + 4 * k + s] for k in range(3)] for s in range(4)])
    if nzs_backdrop_set(address, picture, layout) != blob:
        raise ValueError('a New Zealand Story tile set not in the order its picture gives')
    return address, picture, layout


def nzs_backdrop_decode(raw):
    """The entry -> (its 128 palette bytes, its levels [(number, stage, floor)], its tile set), or ValueError."""
    from .nxc import unzx0
    if len(raw) <= NZS_STREAM:
        raise ValueError('a New Zealand Story backdrop entry is too short')
    rows = [raw[128 + 4 * k:132 + 4 * k] for k in range(NZS_LEVELS)]
    levels = [(q[0], q[1], q[2] | q[3] << 8) for q in rows if q[0] != 255]
    size = raw[148] | raw[149] << 8
    blob = bytes(unzx0(bytes(raw[NZS_STREAM:]), 8192))
    if len(blob) != size or any(lv > 20 or stage > 3 for lv, stage, _ in levels):
        raise ValueError('a New Zealand Story backdrop entry whose levels or length are wrong')
    nzs_backdrop_parts(blob)
    return bytes(raw[:128]), levels, blob


def nzs_backdrop_encode(palettes, levels, blob, pack):
    """(palettes, levels, tile set) -> the entry. pack: bytes -> one ZX0 stream."""
    nzs_backdrop_parts(blob)
    if len(palettes) != 128 or not 0 < len(levels) <= NZS_LEVELS:
        raise ValueError('a New Zealand Story backdrop has four stages of 16 colours and one to five levels')
    rows = b''.join(bytes((lv, stage)) + floor.to_bytes(2, 'little') for lv, stage, floor in levels)
    return (bytes(palettes) + rows + bytes((255, 0, 0, 0)) * (NZS_LEVELS - len(levels)) + len(blob).to_bytes(2, 'little')
            + pack(bytes(blob)))


def nzs_backdrop_export(palettes, levels, blob):
    """-> PNG bytes."""
    _, picture, layout = nzs_backdrop_parts(blob)
    wide = max(64, len(picture[0]))
    rows = [bytes(line).ljust(wide, b'\0') for line in picture]
    rows += [bytes(16 * s + x // 4 for x in range(64)).ljust(wide, b'\0') for s in range(4) for _ in range(8)]
    im = Image.frombytes('P', (wide, len(rows)), b''.join(rows))
    im.putpalette([v for i in range(64) for v in _rgb(palettes[2 * i], palettes[2 * i + 1])])
    layout['columns'] = len(picture[0]) // 16
    layout['levels'] = [list(q) for q in levels]
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, bytes(palettes).hex())
    info.add_text(NZS_LAYOUT, json.dumps(layout, sort_keys=True))
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


# ---- nxc.nodes-of-yesod-backdrop-zx0@1 ----
# The entry: its 16 colours (two bytes each, as NEXTREG 0x44 takes them), n = 6, n x (page, offset, length: u8, u16,
# u16), the six ZX0 streams, each one 8K page of the 256 x 192 plane (a byte a pixel, row after row).
NY_PAGES = 6


def ny_backdrop_planes(raw):
    """The entry -> (its 32 palette bytes, the 49,152 pixels), or ValueError where it breaks the codec."""
    import struct
    from .nxc import unzx0
    if len(raw) < 33 + 5 * NY_PAGES or raw[32] != NY_PAGES:
        raise ValueError('a Nodes of Yesod plane entry starts with 16 colours and its 6 pages')
    out, end = bytearray(), 33 + 5 * NY_PAGES
    for k in range(NY_PAGES):
        pg, off, ln = struct.unpack_from('<BHH', raw, 33 + 5 * k)
        if k and pg != raw[33] + k or off != end or not ln:
            raise ValueError('the pages of a Nodes of Yesod plane entry are not in order')
        page = unzx0(bytes(raw[off:off + ln]), 8192)
        if len(page) != 8192:
            raise ValueError('a stream of a Nodes of Yesod plane entry does not give 8K')
        out += page
        end = off + ln
    if end != len(raw):
        raise ValueError('the streams of a Nodes of Yesod plane entry do not add up to it')
    return bytes(raw[:32]), bytes(out)


def ny_backdrop_png(palette, pixels, first):
    """(32 palette bytes, 49,152 pixels, the first palette number) -> PNG bytes (indexed 256 x 192)."""
    if len(palette) != 32 or len(pixels) != 256 * 192 or any(not first <= v < first + 16 for v in pixels):
        raise ValueError('a Nodes of Yesod plane is 256 x 192 in palette numbers %d to %d' % (first, first + 15))
    im = Image.frombytes('P', (256, 192), bytes(pixels))
    rgb = [0] * (3 * (first + 16))
    for i in range(16):
        rgb[3 * (first + i):3 * (first + i) + 3] = _rgb(palette[2 * i], palette[2 * i + 1])
    im.putpalette(rgb)
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, palette.hex())
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


def nzs_backdrop_import(path, room):
    """The PNG -> (palettes, levels, tile set). A colour whose RGB is the chunk's keeps the chunk's two bytes. room: the
    most bytes the game's page holds for this world."""
    with Image.open(path) as im:
        if im.mode != 'P' or not hasattr(im, 'text') or NZS_LAYOUT not in im.text or len(im.text.get(L2_CHUNK, '')) != 256:
            raise ValueError('%s: the exported indexed PNG, with its text chunks %s and %s' % (path, L2_CHUNK, NZS_LAYOUT))
        layout, kept = json.loads(im.text[NZS_LAYOUT]), bytes.fromhex(im.text[L2_CHUNK])
        (wide, high), px, rgb = im.size, im.tobytes(), (im.getpalette() or []) + [0] * 192
    across = 16 * layout['columns']
    if wide != max(64, across) or high <= 32 or high % 16:
        raise ValueError('%s: keep the picture\'s size' % path)
    picture = [px[wide * y:wide * y + across] for y in range(high - 32)]
    if max(max(line) for line in picture) > 15:
        raise ValueError('%s: the picture uses palette numbers 0 to 15' % path)
    palettes = bytearray()
    for i in range(64):
        colour, two = tuple(rgb[3 * i:3 * i + 3]), kept[2 * i:2 * i + 2]
        palettes += two if _rgb(*two) == colour else bytes(_nine(colour))
    blob = nzs_backdrop_set(layout['address'], picture, layout)
    if len(blob) > room:
        raise ValueError('%s: %d different tiles are more than the game has room for (%d)' % (
            path, (len(blob) - 32 - len(picture) // 16 * layout['columns']) // 128,
            (room - 32 - len(picture) // 16 * layout['columns']) // 128))
    return bytes(palettes), [tuple(q) for q in layout['levels']], blob


# ---- nxc.ula-plus-palette@1 (the nxc tools export it) ----

def _ulap(v):
    return (((v >> 2) & 7) * 255 // 7, (v >> 5) * 255 // 7, (v & 3) * 255 // 3)


def ulaplus_import(path, length):
    """-> length bytes (GGGRRRBB) from nxcr_preview's PNG: 16 colours a row, 8 x 8 pixels each."""
    back = {_ulap(v): v for v in range(256)}
    with Image.open(path) as im:
        im = im.convert('RGB')
        if im.size != (128, 8 * ((length + 15) // 16)):
            raise ValueError('%s: %d colours are an RGB PNG 128 x %d' % (path, length, 8 * ((length + 15) // 16)))
        out = bytearray()
        for i in range(length):
            x, y = 8 * (i % 16), 8 * (i // 16)
            colour = im.getpixel((x, y))
            if any(im.getpixel((x + dx, y + dy)) != colour for dx in range(8) for dy in range(8)) or colour not in back:
                raise ValueError('%s: colour %d is not one ULA+ colour over its 8 x 8 square' % (path, i))
            out.append(back[colour])
    return bytes(out)


# ---- nxc.super-tank-simulator-scenery-zx0@1 ----

STS_TABLES = 0x7990 - 0x7200        # page 27's TIDX (7 x 256), LVSEC (16), L2PAL (128) in the entry after n
STS_PAGES = tuple(range(48, 60)) + tuple(range(64, 72))
STS_LAYOUT = 'nxc-sts-layout'


def sts_decode(entry):
    """The entry -> (page 27's 1,936 table bytes, {page: 8K}) as the game's reader leaves them."""
    from .nxc import unzx0
    n = entry[0]
    pages = {}
    for k in range(n):
        d = 1 + STS_TABLES + 5 * k
        pg, off, ln = entry[d], int.from_bytes(entry[d + 1:d + 3], 'little'), int.from_bytes(entry[d + 3:d + 5], 'little')
        out = unzx0(entry[off:off + ln])
        if len(out) != 8192:
            raise ValueError('page %d: %d bytes unpacked' % (pg, len(out)))
        pages[pg] = bytes(out)
    return bytes(entry[1:1 + STS_TABLES]), pages


def sts_export(entry):
    """-> PNG bytes (the codec's layout above). The layout chunk: {sections: [{levels, tiles: {tile: slot}}]}."""
    import json
    area, pages = sts_decode(entry)
    if sorted(pages) != list(STS_PAGES) or any(pages[p] != pages[p + 6] for p in range(48, 54)):
        raise ValueError('the entry fills pages %s, not both Layer 2 buffers alike and pages 64-71' % sorted(pages))
    px = bytearray(256 * 448)
    panel = b''.join(pages[p] for p in range(48, 54))
    px[:256 * 192] = panel
    for k, pg in enumerate(range(64, 72)):
        bx, by = 128 * (k % 2), 192 + 64 * (k // 2)
        for slot in range(128):
            sx, sy = bx + 8 * (slot % 16), by + 8 * (slot // 16)
            for y in range(8):
                px[(sy + y) * 256 + sx:(sy + y) * 256 + sx + 8] = pages[pg][slot * 64 + y * 8:slot * 64 + y * 8 + 8]
    tidx, lvsec, pal = area[:1792], area[1792:1808], area[1808:]
    layout = {'sections': [{'levels': [lv for lv in range(16) if lvsec[lv] == s],
                            'tiles': {str(t): tidx[s * 256 + t] - 1 for t in range(256) if tidx[s * 256 + t]}}
                           for s in range(7)],
              'levels_without_section': [lv for lv in range(16) if lvsec[lv] == 255]}
    im = Image.frombytes('P', (256, 448), bytes(px))
    im.putpalette([v for i in range(64) for v in _rgb(pal[2 * i], pal[2 * i + 1])] + [0] * 576)
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, bytes(pal).hex())
    info.add_text(STS_LAYOUT, json.dumps(layout, sort_keys=True))
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


# ---- nxc.match-day-pitch-zx0@1 ----
# The entry: n (1 to 255), n colours (two bytes each, as NEXTREG 0x44 takes them), 34 stream lengths (u16), 34 ZX0
# streams, each one 8K page: pages 0-31 the pitch (column x at page x / 32, (x % 32) * 256 + row, rows 0-183), pages
# 32-33 the crowd tiles (tile t at page 32 + t / 8, (t % 8) * 768 + 32 * row + column). Only the rows and tiles are kept:
# the other bytes of each page are 0.
MD_STREAMS, MD_W, MD_H, MD_TILES = 34, 1024, 184, 12


def md_pitch_pages(raw):
    """The entry -> (palette bytes, the 34 pages), or ValueError where it breaks the codec."""
    import struct
    from .nxc import unzx0
    if not raw or not raw[0] or len(raw) < 1 + 2 * raw[0] + 2 * MD_STREAMS:
        raise ValueError('a Match Day pitch entry starts with its colours and its 34 lengths')
    n = raw[0]
    lengths = struct.unpack_from('<%dH' % MD_STREAMS, raw, 1 + 2 * n)
    at, pages = 1 + 2 * n + 2 * MD_STREAMS, []
    for k in lengths:
        page = unzx0(bytes(raw[at:at + k]), 8192)
        if len(page) != 8192:
            raise ValueError('a stream of a Match Day pitch entry does not give 8K')
        pages.append(page)
        at += k
    if at != len(raw):
        raise ValueError('the stream lengths of a Match Day pitch entry do not add up to it')
    return bytes(raw[1:1 + 2 * n]), pages


def md_pitch_export(raw):
    """The entry -> PNG bytes (indexed 1024 x 208). Refuses an entry whose pages hold bytes the picture cannot show."""
    return md_pitch_png(*md_pitch_pages(raw))


def md_pitch_png(palette, pages):
    """(palette bytes, the 34 pages) -> PNG bytes."""
    pix = bytearray(MD_W * 208)
    for x in range(MD_W):
        col = pages[x // 32][(x % 32) * 256:(x % 32) * 256 + 256]
        if any(col[MD_H:]):
            raise ValueError('a pitch column holds bytes below row 183')
        for y in range(MD_H):
            pix[y * MD_W + x] = col[y]
    for t in range(MD_TILES):
        tile = pages[32 + t // 8][(t % 8) * 768:(t % 8) * 768 + 768]
        for y in range(24):
            pix[(MD_H + y) * MD_W + 32 * t:(MD_H + y) * MD_W + 32 * t + 32] = tile[32 * y:32 * y + 32]
    if any(pages[32][8 * 768:]) or any(pages[33][4 * 768:]):
        raise ValueError('a crowd page holds bytes past its tiles')
    n = len(palette) // 2
    if max(pix) >= n:
        raise ValueError('the picture uses a colour its palette does not have')
    im = Image.frombytes('P', (MD_W, 208), bytes(pix))
    im.putpalette([v for i in range(n) for v in _rgb(palette[2 * i], palette[2 * i + 1])])
    info = PngImagePlugin.PngInfo()
    info.add_text(L2_CHUNK, palette.hex())
    out = io.BytesIO()
    im.save(out, 'PNG', pnginfo=info)
    return out.getvalue()


def ny_backdrop_export(raw, first):
    """The entry -> PNG bytes."""
    return ny_backdrop_png(*ny_backdrop_planes(raw), first)


def ny_backdrop_import(path, first):
    """The PNG -> (32 palette bytes, 49,152 pixels). A colour whose RGB is the chunk's keeps the chunk's two bytes; a
    changed colour gets its RGB at 9 bits."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 192):
            raise ValueError('%s: a Nodes of Yesod plane is an indexed PNG 256 x 192' % path)
        pix = im.tobytes()
        rgb = (im.getpalette() or []) + [0] * 768
        kept = bytes.fromhex(im.text.get(L2_CHUNK, '')) if hasattr(im, 'text') else b''
    if any(not first <= v < first + 16 for v in pix):
        raise ValueError('%s: palette numbers %d to %d only' % (path, first, first + 15))
    palette = bytearray()
    for i in range(16):
        colour = tuple(rgb[3 * (first + i):3 * (first + i) + 3])
        hi, lo = (kept[2 * i], kept[2 * i + 1]) if len(kept) == 32 else _nine(colour)
        if _rgb(hi, lo) != colour:
            hi, lo = _nine(colour)
        palette += bytes((hi, lo))
    return bytes(palette), bytes(pix)


def sts_import(path):
    """-> (page 27's 1,936 table bytes, {page: 8K}). A colour whose RGB is the chunk's keeps the chunk's two bytes; a
    changed one gets its RGB at 9 bits (index 0 stays the see-through 0xE3)."""
    import json
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (256, 448):
            raise ValueError('%s: the painted scenery is an indexed PNG 256 x 448' % path)
        px = im.tobytes()
        rgb = (im.getpalette() or []) + [0] * 768
        kept = bytes.fromhex(im.text.get(L2_CHUNK, ''))
        layout = json.loads(im.text.get(STS_LAYOUT, '{}'))
    if len(kept) != 128 or len(layout.get('sections', [])) != 7:
        raise ValueError('%s: its palette chunk (128 bytes) or layout chunk (7 sections) is missing' % path)
    if max(px) > 63:
        raise ValueError('%s: the painting uses palette indices 0 to 63' % path)
    pal = bytearray()
    for i in range(64):
        hi, lo = kept[2 * i], kept[2 * i + 1]
        if i and _rgb(hi, lo) != tuple(rgb[3 * i:3 * i + 3]):
            hi, lo = _nine(rgb[3 * i:3 * i + 3])
        pal += bytes((hi, lo))
    tidx, lvsec = bytearray(7 * 256), bytearray(b'\xff' * 16)
    for s, sec in enumerate(layout['sections']):
        for lv in sec['levels']:
            lvsec[lv] = s
        for t, slot in sec['tiles'].items():
            if not 0 <= int(t) < 256 or not 0 <= slot < 128:
                raise ValueError('%s: section %d tile %s slot %s' % (path, s, t, slot))
            tidx[s * 256 + int(t)] = slot + 1
    pages = {}
    panel = px[:256 * 192]
    for i in range(6):
        pages[48 + i] = pages[54 + i] = bytes(panel[i * 8192:(i + 1) * 8192])
    for k, pg in enumerate(range(64, 72)):
        bx, by = 128 * (k % 2), 192 + 64 * (k // 2)
        page = bytearray(8192)
        for slot in range(128):
            sx, sy = bx + 8 * (slot % 16), by + 8 * (slot // 16)
            for y in range(8):
                page[slot * 64 + y * 8:slot * 64 + y * 8 + 8] = px[(sy + y) * 256 + sx:(sy + y) * 256 + sx + 8]
        pages[pg] = bytes(page)
    return bytes(tidx) + bytes(lvsec) + bytes(pal), pages


def md_pitch_import(path):
    """The PNG -> (palette bytes, the 34 pages). A colour whose RGB is the chunk's keeps the chunk's two bytes; a changed
    or added colour gets its RGB at 9 bits. Rows 184-207 past the twelfth tile must be index 0."""
    with Image.open(path) as im:
        if im.mode != 'P' or im.size != (MD_W, 208):
            raise ValueError('%s: a Match Day pitch is an indexed PNG 1024 x 208' % path)
        pix = im.tobytes()
        rgb = (im.getpalette() or []) + [0] * 768
        kept = bytes.fromhex(im.text.get(L2_CHUNK, '')) if hasattr(im, 'text') else b''
    n = max(len(kept) // 2, max(pix) + 1)
    if n > 255:
        raise ValueError('%s: 255 colours at most' % path)
    palette = bytearray()
    for i in range(n):
        colour = tuple(rgb[3 * i:3 * i + 3])
        hi, lo = (kept[2 * i], kept[2 * i + 1]) if 2 * i + 1 < len(kept) else _nine(colour)
        if _rgb(hi, lo) != colour:
            hi, lo = _nine(colour)
        palette += bytes((hi, lo))
    if any(any(pix[(MD_H + y) * MD_W + 32 * MD_TILES:(MD_H + y + 1) * MD_W]) for y in range(24)):
        raise ValueError('%s: rows 184-207 hold only the twelve crowd tiles (x 0-383)' % path)
    pages = [bytearray(8192) for _ in range(MD_STREAMS)]
    for x in range(MD_W):
        pages[x // 32][(x % 32) * 256:(x % 32) * 256 + MD_H] = bytes(pix[y * MD_W + x] for y in range(MD_H))
    for t in range(MD_TILES):
        o = (t % 8) * 768
        for y in range(24):
            pages[32 + t // 8][o + 32 * y:o + 32 * y + 32] = pix[(MD_H + y) * MD_W + 32 * t:(MD_H + y) * MD_W + 32 * t + 32]
    return bytes(palette), [bytes(p) for p in pages]


# ---- a recipe's assets, all of them ----

def view_options(view):
    """A recipe view's sets -> nxc.apply's keyword arguments (as nxcr_preview.options)."""
    out = {"toggles": []}
    for s in view["sets"]:
        if s["kind"].startswith("toggle"):
            out["toggles"].append(s["name"])
        else:
            out[s["kind"]] = s["name"]
    return out


def view_banks(doc, vid, patch, game, cache=None):
    """The banks of a recipe view: the patch applied to the game with the view's options."""
    from . import nxc
    cache = {} if cache is None else cache
    if vid not in cache:
        cache[vid] = nxc.nex_banks(nxc.apply(patch, game=game, **view_options(doc["views"][vid])))
    return cache[vid]


def span_bytes(banks, spans):
    return b"".join(bytes(banks[s["bank"]][s["offset"]:s["offset"] + s["length"]]) for s in spans)


def export_pending(doc, patch, game, packs, folder):
    """Write each of the recipe's pending assets (the ones the nxc tools do not export yet) into folder under its file
    name. packs: {pack file name: its bytes}. -> {id: the bytes it was exported from}."""
    import os
    from . import nxb
    cache, out = {}, {}
    for key, a in (doc.get("pending_assets") or {}).items():
        if a["codec"] == NEXT_PALETTE_8:
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            open(os.path.join(folder, a["file"]), "wb").write(palette8_export(raw))
            out[key] = raw
            continue
        path = os.path.join(folder, a["file"])
        if a["codec"] == L2_256X128:
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            palette = span_bytes(view_banks(doc, a["view"], patch, game, cache), [a["params"]["palette"]])
            open(path, "wb").write(l2_256x128_export(raw, palette))
            out[key] = raw
            continue
        if a["codec"] == "nxc.layer2-320x256-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(l2_export(*nxb.l2_decode(raw)))
        elif a["codec"] == "nxc.layer2-256x160-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            palette = span_bytes(view_banks(doc, a["view"], patch, game, cache), [a["params"]["palette"]])
            open(path, "wb").write(l2_256_export(l2_256_decode(raw, a["params"]["fill"]), palette))
        elif a["codec"] == L2_256X192:
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            palette = span_bytes(view_banks(doc, a["view"], patch, game, cache), [a["params"]["palette"]])
            pixels = l2_256x192_decode(raw, a["params"]["fill"])
            open(path, "wb").write(l2_256x192_export(pixels, palette))
            out[key] = pixels
            continue
        elif a["codec"] == "nxc.u16-table@1":
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            open(path, "w", encoding="utf-8", newline="").write(u16_export(raw))
        elif a["codec"] == "nxc.byte-lines@1":
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            open(path, "w", encoding="utf-8", newline="").write(byte_lines_export(raw, a["params"]["terminator"]))
        elif a["codec"] in SPAN_CODECS:
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            data = span_export(a["codec"], raw, a["params"])
            if isinstance(data, str):
                open(path, "w", encoding="utf-8", newline="").write(data)
            else:
                open(path, "wb").write(data)
        elif a["codec"] == NZS_BACKDROP:
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(nzs_backdrop_export(*nzs_backdrop_decode(raw)))
        elif a["codec"] == "nxc.nodes-of-yesod-backdrop-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(ny_backdrop_export(raw, a["params"]["first"]))
        elif a["codec"] == "nxc.super-tank-simulator-scenery-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(sts_export(raw))
        elif a["codec"] == "nxc.match-day-pitch-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(md_pitch_export(raw))
        else:
            raise ValueError("%s: no exporter for %s" % (key, a["codec"]))
        out[key] = raw
    return out


def import_file(a, path, original=None):
    """One exported file -> what the build takes: bytes for spans; (pixels, palette) for a picture pack entry; the
    trainers' list for a trainer table. original: the screen the patch carries, for a loading screen."""
    if a["codec"] == NEXT_PALETTE_8:
        return palette8_import(path, sum(s["length"] for s in a["spans"]))
    length = sum(s["length"] for s in a["spans"])
    codec = a["codec"]
    if codec == L2_256X128:
        return l2_256x128_import(path)
    if codec == "nxc.next-patterns-4bpp@1":
        return patterns_4bpp_import(path, length)
    if codec == "nxc.next-palette@1":
        return palette_import(path, length)
    if codec == "nxc.u16-table@1":
        return u16_import(path, length)
    if codec == "nxc.trainers@1":
        return trainers_import(path)
    if codec == "nxc.spectrum-loading-screen@1":
        if original is None:
            raise ValueError("a loading screen is read back against the one the patch carries")
        return screen_import(path, original)
    if codec == "nxc.layer2-320x256-zx0@1":
        return l2_import(path)
    if codec == "nxc.layer2-256x160-zx0@1":
        return l2_256_import(path)
    if codec == L2_256X192:
        return l2_256x192_import(path)
    if codec == "nxc.byte-lines@1":
        return byte_lines_import(a, path, length)
    if codec == "nxcr.mono@1":
        return mono_import(path, a["params"]["width"], a["params"]["height"])
    if codec in ("nxcr.text@1", "nxcr.text-slot@1"):
        return text_import(a, path, length)
    if codec == "nxc.next-pattern-bytes@1":
        return pattern_bytes_import(path, length)
    if codec == "nxc.indexed-blocks@1":
        return indexed_blocks_import(a, path)
    p = a["params"]
    if codec == "nxc.image-4bpp@1":
        return image4_import(path, length, p["width"], p["height"], p.get("per_row", 16))
    if codec == "nxc.keep-planes-4bpp@1":
        return keep_planes_import(path, length, p["width"], p["rows"], p.get("per_row", 16))
    if codec == "nxc.tilemap-8bit@1":
        return tilemap8_import(path, length, p["columns"], p["rows"])
    if codec == "nxc.next-palette-8bit@1":
        return palette8_import(path, length)
    if codec == NZS_BACKDROP:
        return nzs_backdrop_import(path, p["room"])
    if codec == "nxc.nodes-of-yesod-backdrop-zx0@1":
        return ny_backdrop_import(path, a["params"]["first"])
    if codec == "nxc.ula-plus-palette@1":
        return ulaplus_import(path, length)
    if codec == "nxc.super-tank-simulator-scenery-zx0@1":
        return sts_import(path)
    if codec == "nxc.match-day-pitch-zx0@1":
        return md_pitch_import(path)
    raise ValueError("no importer for %s" % codec)


def import_folder(doc, folder, original_screen=None):
    """Every asset of the recipe (assets and pending_assets) read back from folder -> {id: import_file()}."""
    import os
    every = dict(doc.get("assets") or {}, **(doc.get("pending_assets") or {}))
    return {key: import_file(a, os.path.join(folder, a["file"]), original_screen) for key, a in every.items()}


def selfcheck():
    """Each codec both ways on made-up data: -> [problems]."""
    import os
    import random
    import tempfile
    rnd = random.Random(1988)
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'x')
        pal = bytearray()
        for i in range(256):
            pal += bytes((rnd.randrange(256), rnd.randrange(2) | (0x80 if i % 7 == 0 else 0)))
        pix = bytes(rnd.randrange(256) for _ in range(320 * 256))
        open(p + '.png', 'wb').write(l2_export(pix, bytes(pal)))
        if l2_import(p + '.png') != (pix, bytes(pal)):
            bad.append('nxc.layer2-320x256-zx0@1: not the same after export and import')
        tab = bytes(rnd.randrange(256) for _ in range(128))
        open(p + '.csv', 'w').write(u16_export(tab))
        if u16_import(p + '.csv', 128) != tab:
            bad.append('nxc.u16-table@1: not the same after export and import')
        pix = bytes(rnd.randrange(256) for _ in range(256 * 128))
        open(p + '.b128.png', 'wb').write(l2_256x128_export(pix, bytes(pal)))
        if l2_256x128_import(p + '.b128.png') != pix:
            bad.append('nxc.layer2-256x128@1: not the same after export and import')
        for hi in range(256):
            for lo in (0, 1):
                if _nine(_rgb(hi, lo)) != (hi, lo):
                    bad.append('a Next colour %02X %02X does not come back' % (hi, lo))
        eight = bytes(range(256))
        open(p + '.p8.png', 'wb').write(palette8_export(eight))
        if palette8_import(p + '.p8.png', 256) != eight:
            bad.append('nxc.next-palette-8@1: not the same after export and import')
        pages = [bytearray(8192) for _ in range(MD_STREAMS)]
        for x in range(MD_W):
            pages[x // 32][(x % 32) * 256:(x % 32) * 256 + MD_H] = bytes(rnd.randrange(40) for _ in range(MD_H))
        for t in range(MD_TILES):
            pages[32 + t // 8][(t % 8) * 768:(t % 8) * 768 + 768] = bytes(rnd.randrange(40) for _ in range(768))
        mdpal = b''.join(bytes((rnd.randrange(256), rnd.randrange(2))) for _ in range(40))
        open(p + '.md.png', 'wb').write(md_pitch_png(mdpal, [bytes(q) for q in pages]))
        if md_pitch_import(p + '.md.png') != (mdpal, [bytes(q) for q in pages]):
            bad.append('nxc.match-day-pitch-zx0@1: not the same after export and import')
        scr = bytes(rnd.randrange(256) for _ in range(6912))
        im = Image.frombytes('P', (256, 192), bytes(i for cy in range(24) for y in range(8) for cx in range(32)
                                                    for i in _screen_cell(scr, cx, cy)[y * 8:y * 8 + 8]))
        im.putpalette([v if i & b else 0 for v in (205, 255) for i in range(8) for b in (2, 4, 1)])   # as nxc's export
        im.save(p + '.scr.png')
        if screen_import(p + '.scr.png', scr) != scr:
            bad.append('nxc.spectrum-loading-screen@1: an unchanged screen does not keep its bytes')
        # the codecs the nxc tools export (nxcr_preview), each written here as they write it
        pix = bytes(rnd.randrange(256) for _ in range(256 * 160))
        open(p + '.r.png', 'wb').write(l2_256_export(pix, bytes(pal)))
        if l2_256_import(p + '.r.png') != pix:
            bad.append('nxc.layer2-256x160-zx0@1: not the same after export and import')
        pix = bytes(rnd.randrange(256) for _ in range(256 * 192))
        open(p + '.s.png', 'wb').write(l2_256x192_export(pix, bytes(pal)))
        if l2_256x192_import(p + '.s.png') != pix:
            bad.append('nxc.layer2-256x192-zx0@1: not the same after export and import')
        try:
            from . import nxc, nxcout
            nxc.ZX0_DIR = nxcout.zx0_dir()
            strips = [nxc.zx0(pix[k * 8192:(k + 1) * 8192]) for k in (0, 1, 2, 3)]
            entry = b''.join(len(z).to_bytes(2, 'little') for z in strips + [b'', b'']) + b''.join(strips)
            if l2_256x192_decode(entry, 7) != pix[:4 * 8192] + bytes((7,)) * 16384:
                bad.append('nxc.layer2-256x192-zx0@1: an entry does not unpack to its strips')
        except RuntimeError:
            pass                                    # no pinned zx0 here: the PNG both ways is checked above
        mono = bytes(rnd.randrange(256) for _ in range(4 * 40))
        Image.frombytes('1', (32, 40), mono).save(p + '.m.png')
        if mono_import(p + '.m.png', 32, 40) != mono:
            bad.append('nxcr.mono@1: not the same after export and import')
        glyphs = ''.join(chr(c) for c in range(0x20, 0x5B))
        for codec, data, params in (
                ('nxcr.text@1', b'HELLO WORLD' + b' ' * 5, dict(glyphs=glyphs, first=0x20, pad=' ')),
                ('nxcr.text-slot@1', b'AT THE END\xff', dict(glyphs=glyphs, first=0x20, end='terminator', terminator=0xFF))):
            text = data.rstrip(b' \xff').decode('ascii')
            open(p + '.t.txt', 'w', encoding='utf-8').write(text + '\n')
            if text_import(dict(codec=codec, params=params), p + '.t.txt', len(data)) != data:
                bad.append('%s: not the same after export and import' % codec)
        raw = bytes(rnd.randrange(256) for _ in range(512))
        im = Image.frombytes('P', (16, 32), raw)
        im.putpalette([v for i in range(256) for v in (i, i, i)])
        im.save(p + '.b.png')
        lines = bytes(b for _ in range(6) for b in [rnd.randrange(255) for _ in range(rnd.randrange(1, 9))] + [0xFF])
        open(p + '.l.txt', 'w').write(byte_lines_export(lines, 0xFF))
        if byte_lines_import(dict(params=dict(terminator=0xFF, lines=6)), p + '.l.txt', len(lines)) != lines:
            bad.append('nxc.byte-lines@1: not the same after export and import')
        if pattern_bytes_import(p + '.b.png', 512) != raw:
            bad.append('nxc.next-pattern-bytes@1: not the same after export and import')
        runs = [dict(w=4, h=2, rows=2, cols=3, x=0, y=0), dict(w=8, h=3, rows=1, cols=1, x=0, y=4)]
        blocks = bytes(rnd.randrange(256) for _ in range(6 * 8 + 24))
        im = Image.new('P', (12, 7))
        at = 0
        for r in runs:
            for row in range(r['rows']):
                for col in range(r['cols']):
                    im.paste(Image.frombytes('P', (r['w'], r['h']), blocks[at:at + r['w'] * r['h']]),
                             (r['x'] + col * r['w'], r['y'] + row * r['h']))
                    at += r['w'] * r['h']
        im.putpalette([v for i in range(256) for v in (i, 255 - i, i // 2)])     # nxcr_preview: 256 colours
        im.save(p + '.i.png')
        a = dict(file='x', spans=[dict(bank=0, offset=0, length=len(blocks))], params=dict(width=12, height=7, runs=runs))
        if indexed_blocks_import(a, p + '.i.png') != blocks:
            bad.append('nxc.indexed-blocks@1: not the same after export and import')
        for codec, data, params in (
                ('nxc.image-4bpp@1', bytes(rnd.randrange(256) for _ in range(512 * 21)), dict(width=32, height=32)),
                ('nxc.image-4bpp@1', bytes(rnd.randrange(256) for _ in range(32 * 11)), dict(width=8, height=8)),
                ('nxc.keep-planes-4bpp@1', bytes(rnd.randrange(16) * 17 * (k % 32 < 16) + (k % 32 >= 16) * rnd.choice(
                    (0, 15, 240, 255)) for k in range(32 * 29)), dict(width=32, rows=[3, 24, 2], per_row=2)),
                ('nxc.tilemap-8bit@1', bytes(rnd.randrange(256) for _ in range(40 * 32)), dict(columns=40, rows=32)),
                ('nxc.next-palette-8bit@1', bytes(range(256)), {})):
            f = p + ('.csv' if codec == 'nxc.tilemap-8bit@1' else '.png')
            out = span_export(codec, data, params)
            open(f, 'w' if isinstance(out, str) else 'wb').write(out)
            a = dict(codec=codec, params=params, spans=[dict(bank=0, offset=0, length=len(data))])
            if import_file(a, f) != data:
                bad.append('%s: not the same after export and import' % codec)
        for address, rows, cx, cy in ((0x6000, [0, 0, 0], 4, 8), (0x7040, [8, 8, 1], 8, 17)):
            cells = [bytes(rnd.randrange(16) for _ in range(256)) for _ in range(20)]
            unit = [[rnd.choice(cells) for _ in range(cx)] for _ in range(cy)]
            picture = [b''.join(t[16 * y:16 * y + 16] for t in line) for line in unit for y in range(16)]
            shifts = [[rnd.randrange(cx), rnd.randrange(cy), k & 1] for k in range(4)]
            blob = nzs_backdrop_set(address, picture, dict(rows=rows, shifts=shifts))
            one = bytes(rnd.randrange(256) if k % 2 == 0 else rnd.randrange(2) for k in range(128)), [(12, 0, 256), (16, 3, 752)], blob
            open(p + '.nzs.png', 'wb').write(nzs_backdrop_export(*one))
            if nzs_backdrop_import(p + '.nzs.png', len(blob)) != one:
                bad.append('nxc.nzs-backdrop-zx0@1: not the same after export and import')
            try:
                nzs_backdrop_import(p + '.nzs.png', len(blob) - 1)
                bad.append('nxc.nzs-backdrop-zx0@1: more tiles than the game has room for are taken')
            except ValueError:
                pass
        for first in (0, 16):
            ny_pal = bytes(rnd.randrange(256) if k % 2 == 0 else rnd.randrange(2) for k in range(32))
            ny_pix = bytes(first + rnd.randrange(16) for _ in range(256 * 192))
            open(p + '.ny.png', 'wb').write(ny_backdrop_png(ny_pal, ny_pix, first))
            if ny_backdrop_import(p + '.ny.png', first) != (ny_pal, ny_pix):
                bad.append('nxc.nodes-of-yesod-backdrop-zx0@1: not the same after export and import')
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'recipe_codecs selfcheck OK')
    raise SystemExit(1 if problems else 0)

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
Codecs only this toolkit reads and writes so far (pending in the recipe: the nxc tools do not export them yet):
  nxc.layer2-320x256-zx0@1        a picture pack entry (nxb.py): an indexed PNG 320 x 256, its palette the entry's colours,
                                  and the palette's own bytes (the priority bit too) in a text chunk, nxc-next-palette
  nxc.u16-table@1                 a table of 16-bit values, least significant byte first: a CSV, index and value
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
"""
import csv
import io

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
        path = os.path.join(folder, a["file"])
        if a["codec"] == "nxc.layer2-320x256-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(l2_export(*nxb.l2_decode(raw)))
        elif a["codec"] == "nxc.u16-table@1":
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            open(path, "w", encoding="utf-8", newline="").write(u16_export(raw))
        elif a["codec"] in SPAN_CODECS:
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            data = span_export(a["codec"], raw, a["params"])
            if isinstance(data, str):
                open(path, "w", encoding="utf-8", newline="").write(data)
            else:
                open(path, "wb").write(data)
        else:
            raise ValueError("%s: no exporter for %s" % (key, a["codec"]))
        out[key] = raw
    return out


def import_file(a, path, original=None):
    """One exported file -> what the build takes: bytes for spans; (pixels, palette) for a picture pack entry; the
    trainers' list for a trainer table. original: the screen the patch carries, for a loading screen."""
    length = sum(s["length"] for s in a["spans"])
    codec = a["codec"]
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
    p = a["params"]
    if codec == "nxc.image-4bpp@1":
        return image4_import(path, length, p["width"], p["height"], p.get("per_row", 16))
    if codec == "nxc.keep-planes-4bpp@1":
        return keep_planes_import(path, length, p["width"], p["rows"], p.get("per_row", 16))
    if codec == "nxc.tilemap-8bit@1":
        return tilemap8_import(path, length, p["columns"], p["rows"])
    if codec == "nxc.next-palette-8bit@1":
        return palette8_import(path, length)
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
        for hi in range(256):
            for lo in (0, 1):
                if _nine(_rgb(hi, lo)) != (hi, lo):
                    bad.append('a Next colour %02X %02X does not come back' % (hi, lo))
        scr = bytes(rnd.randrange(256) for _ in range(6912))
        im = Image.frombytes('P', (256, 192), bytes(i for cy in range(24) for y in range(8) for cx in range(32)
                                                    for i in _screen_cell(scr, cx, cy)[y * 8:y * 8 + 8]))
        im.putpalette([v if i & b else 0 for v in (205, 255) for i in range(8) for b in (2, 4, 1)])   # as nxc's export
        im.save(p + '.scr.png')
        if screen_import(p + '.scr.png', scr) != scr:
            bad.append('nxc.spectrum-loading-screen@1: an unchanged screen does not keep its bytes')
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
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'recipe_codecs selfcheck OK')
    raise SystemExit(1 if problems else 0)

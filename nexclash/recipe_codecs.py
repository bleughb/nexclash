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
  nxc.match-day-pitch-zx0@1       Match Day's picture pack entry: an indexed PNG 1024 x 208, the pitch in rows 0-183 and
                                  the twelve crowd tiles (32 x 24, the game's order) side by side in rows 184-207, the
                                  rest of those rows index 0; its palette the entry's colours, their own bytes in the text
                                  chunk nxc-next-palette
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
        path = os.path.join(folder, a["file"])
        if a["codec"] == "nxc.layer2-320x256-zx0@1":
            raw = nxb.entry(packs[a["params"]["pack"]], int(a["params"]["key"], 16))
            if raw is None:
                raise ValueError("%s: entry %s is not in %s, or fails its CRC" % (key, a["params"]["key"], a["params"]["pack"]))
            open(path, "wb").write(l2_export(*nxb.l2_decode(raw)))
        elif a["codec"] == "nxc.u16-table@1":
            raw = span_bytes(view_banks(doc, a["view"], patch, game, cache), a["spans"])
            open(path, "w", encoding="utf-8", newline="").write(u16_export(raw))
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
        for hi in range(256):
            for lo in (0, 1):
                if _nine(_rgb(hi, lo)) != (hi, lo):
                    bad.append('a Next colour %02X %02X does not come back' % (hi, lo))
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
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'recipe_codecs selfcheck OK')
    raise SystemExit(1 if problems else 0)

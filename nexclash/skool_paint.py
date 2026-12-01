"""The Skool family's painted look, shared by Skool Daze and Back to Skool: the owner's painted sheets and painted
school turned into Next data. Nothing here knows a game's addresses; the engines pass their frames and maps in.

Figures (the painted sheets: <game>_PAINTING_SPRITES_painted.png with the layout beside it):
  read_poses(sheets)        {frame key: Pose}: each picture's shape is the pixel list of ITS layout (the owner's tool
                            adds pixels to it) and its colours are the painted pixels, on the Next's palette (RGB
                            3 bits a channel); grey 100,100,100 = see-through. Keyed by skool_daze.frame_key (canonical
                            over mirroring), so a mirrored frame and the same picture in the other game find it.
  palettes(poses)           {character: [colours]}: the colours each character's pictures use, both sheets together,
                            black first; refuses (ValueError naming the character) more than 15.
  pose_grid(pose, mirrored) the 32 x 24 colours in a frame's own orientation.
  pose_patterns(grid, pal)  four 16 x 16 4-bit patterns (512 bytes) indexing the character's palette bank.
  nine_bit(colour)          (RRRGGGBB, 0000000B): the two NEXTREG 0x44 writes of a 9-bit palette entry.

  nine9(colour)             the same as one 9-bit RRRGGGBBB number (what the palette holds; the verifiers compare it).

School (the painted school picture, 8 x 8 blocks over the game's map):
  school_columns(png, palette)   column-major Layer 2 bytes (each 8-pixel column: rows top to bottom, 8 bytes a row)
  school_palette(png)            the picture's colours -> Layer 2 indices 1.. (0 = see-through, 240-255 = the
                                 Spectrum's 16 colours for the game's own drawing over the painting)
  reference_cells(...)           what the painting depicts, per map cell: 8 pixel bytes + attribute; a cell of the
                                 screen that differs from it is drawn over the painting (the layer's change rule).
  school_image(school, rows, mapw)   the column-major store back as one picture of Layer 2 indices (the verifiers').
  layer2_expected(...)           what Layer 2 must hold for a screen, cell by cell, by the change rule
                                 (asm/skool_layer.inc update_cell): REF-equal -> his painting; same attribute -> his
                                 painting with the differing pixels in ink or paper; another attribute -> see-through.
"""
import collections
import json
import os

LEVELS = [v * 255 // 7 for v in range(8)]
SEE_THROUGH = (100, 100, 100)
SAME_CHARACTER = {'older boys': 'little boys'}
SPECTRUM = [(0, 0, 0), (0, 0, 0xD7), (0xD7, 0, 0), (0xD7, 0, 0xD7), (0, 0xD7, 0), (0, 0xD7, 0xD7), (0xD7, 0xD7, 0),
            (0xD7, 0xD7, 0xD7), (0, 0, 0), (0, 0, 0xFF), (0xFF, 0, 0), (0xFF, 0, 0xFF), (0, 0xFF, 0), (0, 0xFF, 0xFF),
            (0xFF, 0xFF, 0), (0xFF, 0xFF, 0xFF)]
SPECTRUM_BASE = 240                      # Layer 2 indices 240-255: Spectrum colour 0-15 (ink / paper + BRIGHT * 8)


def snap(c):
    return tuple(LEVELS[min(7, max(0, round(v * 7 / 255)))] for v in c[:3])


def nine_bit(c):
    r, g, b = (min(7, round(v * 7 / 255)) for v in c[:3])
    return (r << 5) | (g << 2) | (b >> 1), b & 1


def nine9(c):
    a, b = nine_bit(c)
    return a << 1 | b


class Pose:
    def __init__(self, character, grid, source):
        self.character, self.grid, self.source = character, grid, source


def read_poses(sheets):
    """sheets: [(painted png path, layout path)] -> {frame key: Pose}. The first sheet holding a key wins (the
    shared pictures are on Skool Daze's sheet only)."""
    from PIL import Image
    poses = {}
    for png, lay_path in sheets:
        lay = json.load(open(lay_path))
        im = Image.open(png).convert('RGB')
        if list(im.size) != lay['size']:
            raise ValueError('%s is %dx%d, its layout says %dx%d' % ((png,) + im.size + tuple(lay['size'])))
        p = im.load()
        for i, comp in enumerate(lay['composites']):
            part = comp['parts'][0]
            key = part['id'].rstrip('m')
            if key in poses:
                continue
            grid = [[None] * 24 for _ in range(32)]
            px = part['pixels']
            for j in range(0, len(px), 6):
                c, r = px[j], px[j + 1]
                if not (0 <= c < 24 and 0 <= r < 32):
                    raise ValueError('%s picture %d: pixel (%d, %d) outside the 24 x 32 frame' % (png, i + 1, c, r))
                x = part['dx'] + (part['w'] - 1 - c if part.get('dmir') else c)
                y = part['dy'] + (part['h'] - 1 - r if part.get('vmir') else r)
                v = p[comp['x'] + x - comp.get('ox', 0), comp['y'] + y - comp.get('oy', 0)]
                grid[r][c] = None if v == SEE_THROUGH else snap(v)
            if part['id'].endswith('m'):
                grid = [list(reversed(row)) for row in grid]
            poses[key] = Pose(SAME_CHARACTER.get(comp['group'], comp['group']), grid, '%s #%d' % (os.path.basename(png), i + 1))
    return poses


def palettes(poses):
    use = collections.defaultdict(collections.Counter)
    for pose in poses.values():
        for row in pose.grid:
            for v in row:
                if v is not None:
                    use[pose.character][v] += 1
    out = {}
    for ch, cnt in use.items():
        if len(cnt) > 15:
            raise ValueError('%s has %d colours on the painted sheets; the most is 15' % (ch, len(cnt)))
        black = [(0, 0, 0)] if (0, 0, 0) in cnt else []
        out[ch] = black + sorted((c for c in cnt if c != (0, 0, 0)), key=lambda c: -cnt[c])
    return out


def pose_grid(pose, mirrored):
    return [list(reversed(row)) for row in pose.grid] if mirrored else [list(row) for row in pose.grid]


def pose_patterns(grid, pal):
    """32 x 24 colours (None = see-through) -> 512 bytes: top left, top right, bottom left, bottom right 16 x 16
    4-bit patterns, index = 1 + position in pal (the character's bank)."""
    idx = {c: i + 1 for i, c in enumerate(pal)}
    out = bytearray()
    for r0 in (0, 16):
        for c0 in (0, 16):
            for y in range(r0, r0 + 16):
                row = [idx[v] if v is not None else 0 for v in grid[y][c0:c0 + 16]] + [0] * (16 - len(grid[y][c0:c0 + 16]))
                out += bytes(row[2 * i] << 4 | row[2 * i + 1] for i in range(8))
    return bytes(out)


def school_palette(png):
    """-> ([colours], {colour: Layer 2 index}): the picture's colours on the Next's palette, indices 1.. ."""
    from PIL import Image
    im = Image.open(png).convert('RGB')
    cnt = collections.Counter(snap(v) for v in im.getdata())
    cols = sorted(cnt, key=lambda c: -cnt[c])
    if len(cols) > SPECTRUM_BASE - 1:
        raise ValueError('%s has %d colours; Layer 2 has room for %d' % (png, len(cols), SPECTRUM_BASE - 1))
    return cols, {c: i + 1 for i, c in enumerate(cols)}


def school_columns(png, index):
    """Column-major Layer 2 bytes: column c (8 pixels wide) = rows 0..H-1, 8 bytes each."""
    from PIL import Image
    im = Image.open(png).convert('RGB')
    w, h = im.size
    p = im.load()
    out = bytearray()
    for c in range(w // 8):
        for y in range(h):
            out += bytes(index[snap(p[c * 8 + x, y])] for x in range(8))
    return bytes(out)


def layer2_palette(school_cols, transparent):
    """256 colours: 0 = the see-through colour, 1.. the school's, 240-255 the Spectrum's."""
    pal = [transparent] + list(school_cols) + [(0, 0, 0)] * (SPECTRUM_BASE - 1 - len(school_cols)) + list(SPECTRUM)
    return pal[:256]


def free_transparent(used):
    """An 8-bit RRRGGGBB colour (as the global transparency NEXTREG 0x14 compares) no used colour shares."""
    taken = {nine_bit(c)[0] for c in used}
    for v in (0xE3, 0x25, 0x4A, 0x6E, 0x93):
        if v not in taken:
            r, g, b = v >> 5, (v >> 2) & 7, v & 3
            return v, (LEVELS[r], LEVELS[g], LEVELS[(b << 1) | (1 if b else 0)])
    raise ValueError('no free transparency colour')


def reference_cells(picture_png, layout_json, tile_bits):
    """What the painting depicts per map cell: {(row, map column): (8 pixel bytes, attribute)}. The pixels come
    from the delivered school picture (the game's own drawing in its colours, blackboards blank) read back through
    each cell's attribute; a cell whose ink and paper are one colour takes tile_bits(row, column)."""
    from PIL import Image
    lay = json.load(open(layout_json))
    im = Image.open(picture_png).convert('RGB')
    p = im.load()
    out = {}
    for r, row in enumerate(lay['rows']):
        for c, cell in enumerate(row):
            a = cell['attribute']
            br = 8 if a & 64 else 0
            ink, paper = SPECTRUM[(a & 7) + br], SPECTRUM[((a >> 3) & 7) + br]
            if ink == paper:
                lines = tile_bits(r, c)
            else:
                lines = [sum(0x80 >> b for b in range(8) if p[c * 8 + b, r * 8 + n] == ink) for n in range(8)]
            out[(r, c)] = (bytes(lines), a & 0x7F)          # FLASH is the game's change, never the painting's
    return out


def school_image(school, rows, mapw):
    """The column-major store (school_columns) -> a rows*8 x mapw*8 array of Layer 2 indices."""
    import numpy
    col = numpy.frombuffer(school, numpy.uint8).reshape(mapw, rows * 8, 8)
    return col.transpose(1, 0, 2).reshape(rows * 8, mapw * 8).copy()


def layer2_expected(school_img, ref_pix, ref_attr, left, pix, attr, own=None):
    """Layer 2 for the view whose left map column is `left`: school_img (school_image), ref_pix (rows x mapw x 8)
    and ref_attr (rows x mapw) from reference_cells, the screen's cells pix (rows x 32 x 8) and attr (rows x 32);
    own (rows x 32, optional): cells the game draws itself whatever their attribute (a speech bubble's tiles).
    -> (rows*8 x 256 indices, mode per cell: 0 his painting, 1 with the game's pixels, 2 see-through)."""
    import numpy
    R = pix.shape[0]
    rp, ra = ref_pix[:, left:left + 32], ref_attr[:, left:left + 32]
    mode = numpy.where(attr != ra, 2, numpy.where((pix == rp).all(-1), 0, 1))
    if own is not None:
        mode = numpy.where(own, 2, mode)
    exp = school_img[:, left * 8:left * 8 + 256].copy()
    bits = numpy.unpackbits(pix[..., None], axis=-1)
    diff = numpy.unpackbits((pix ^ rp)[..., None], axis=-1)
    br = (attr >> 3) & 8
    ink = (SPECTRUM_BASE + (attr & 7) + br).astype(numpy.uint8)[..., None, None]
    pap = (SPECTRUM_BASE + ((attr >> 3) & 7) + br).astype(numpy.uint8)[..., None, None]
    chalk = numpy.where(bits == 1, ink, pap)
    m1 = (mode == 1)[..., None, None] & (diff == 1)
    m2 = numpy.broadcast_to((mode == 2)[..., None, None], m1.shape)
    lay = lambda a: a.transpose(0, 2, 1, 3).reshape(R * 8, 256)
    return numpy.where(lay(m2), 0, numpy.where(lay(m1), lay(chalk), exp)), mode

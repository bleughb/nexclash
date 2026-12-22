"""Paint applied to Gauntlet's original drawings. All source pixels come from the player's tape."""
from math import hypot


def pixels(im):
    """A picture's pixels in reading order under every Pillow requirements.txt allows: get_flattened_data() is new in 12.1, and
    getdata(), which older ones have, is deprecated from there on."""
    return (getattr(im, 'get_flattened_data', None) or im.getdata)()


def pixels_selfcheck():
    """pixels() with an old Pillow's picture, one of a Pillow without getdata, and the Pillow installed here. -> failures"""
    from types import SimpleNamespace
    from PIL import Image
    im = Image.new('RGB', (2, 2))
    im.putpixel((1, 0), (1, 2, 3))
    want = [(0, 0, 0), (1, 2, 3), (0, 0, 0), (0, 0, 0)]
    got = {'old': SimpleNamespace(getdata=lambda: want), 'new': SimpleNamespace(get_flattened_data=lambda: want), 'here': im}
    return ['gauntlet_art.pixels: %s Pillow' % k for k, v in got.items() if list(pixels(v)) != want]

# Six sprite palette lines. Zero on each line is transparent. Metal, wood,
# flame and stone each have their own highlight, midtone and shadow.
SHOT_COLOURS = (
    ('492412', 'a45b24', 'dc9249', '492424', '924924', '9292b6', 'b6dbdb', 'dbffff'),
    ('492412', '925b36', 'db9249', 'b69224', 'ffdb49', '496d92', '92b6db', 'dbffff'),
    ('922424', 'db4924', 'ff9224', 'ffb624', 'ffdb49', 'ffff92', 'ffffdb', 'ffffff'),
    ('244924', '499249', '92db6d', '6d4924', 'db9249', '496d92', '92b6b6', 'dbffff'),
    ('6d0024', 'b62424', 'db4924', 'ff6d24', 'ff9224', 'ffb649', 'ffdb6d', 'ffffb6'),
    ('494949', '6d4949', '926d49', '926d6d', 'b6926d', 'b6b692', 'dbdbb6', 'ffdbb6'),
)
DIRECTIONS = ((0,-1),(1,-1),(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1))


def shot_paint(kind, direction, compact=False, impact=False):
    """A material at each position. The runtime clips these to the live plotter mask."""
    dx, dy = DIRECTIONS[direction]
    norm = hypot(dx, dy)
    pixels = bytearray()
    for y in range(16):
        for x in range(16):
            u, v = x - 7.5, y - 7.5
            along, across = (dx*u + dy*v)/norm, (dx*v - dy*u)/norm
            light = int(across < 0) + int(across < -1.1)
            if impact:
                ink = 8 - min(7, int(hypot(u+1, v+1)))
            elif kind == 0:
                ink = (6 + light if along > 1.5 else 2 + int(across < 0)) if along > -4 else 1 + int(across < 0)
            elif kind == 1:
                ink = 6 + light if along > -1 else 4 + int(across < 0) if along > -3.5 else 1 + light
            elif kind in (2, 4):
                ink = 8 - min(7, int(hypot(across+0.8, (along-2)*0.70)))
            elif kind == 3:
                ink = 6 + light if along > 2 else 4 + int(across < 0) if along > -3 else 1 + light
            else:
                cx, cy = (3, 2) if compact else (7, 6)
                ink = max(1, 8 - int(hypot(x-cx, y-cy)*1.25))
            pixels.append(ink)
    return bytes(pixels)


def shot_styles():
    return b''.join(shot_paint(k, d, compact=k == 5) for k in range(6) for d in range(8)) + shot_paint(0, 0, impact=True)

# Three consecutive 16K Layer 2 banks per picture. The second hero view
# restores the centre medallion after the game removes its player prompt.
FRONT_NAMES = ('title', 'credits', 'instructions', 'players', 'heroes', 'controls')
FIRST_BANK = 32
RAMP = {
    'steel': ('112138', '385677', '6998a9', 'accdd3', 'def4ef'),
    'skin': ('55282a', '90503e', 'bb7852', 'dfaa76', 'f4cf9b'),
    'gold': ('5d3025', '9b5627', 'c88928', 'ecd058', 'ffeb9b'),
    'red': ('491b29', '7b2630', 'a73330', 'df4a34', 'ff9a56'),
    'green': ('163328', '295238', '4d8147', '83b662', 'c4dd8a'),
    'stone': ('192033', '303449', '494a60', '62637b', '7b8092'),
    'ice': ('182b49', '244d71', '347d9d', '78b5c5', 'c1dfe1'),
    'violet': ('30203b', '523455', '795075', 'a0769c', 'c9a2bb'),
}


def spectrum_picture(mem, address):
    return mem[address:address + 6912]


def text_picture(mem, address):
    # C83C takes 32 characters and one attribute per row from IX. C8A4
    # indexes the eight-line font at A100 starting at character 32.
    data = bytearray(6912)
    for row in range(24):
        line = mem[address + row*33:address + (row+1)*33]
        data[6144 + 32*row:6144 + 32*(row+1)] = bytes([line[32]]) * 32
        for col, char in enumerate(line[:32]):
            glyph = 0xa100 + (char-32)*8
            for k in range(8):
                data[(row//8)*2048 + k*256 + row%8*32 + col] = mem[glyph+k]
    return bytes(data)


def front_sources(mem):
    return dict(title=spectrum_picture(mem, 0x8600), heroes=spectrum_picture(mem, 0xa500),
                credits=text_picture(mem, 0xce71), instructions=text_picture(mem, 0xd189),
                controls=text_picture(mem, 0xd4c2))


def spectrum_ink(scr, x, y):
    a = scr[6144 + y//8*32 + x//8]
    b = scr[(y//64)*2048 + (y%8)*256 + (y//8%8)*32 + x//8]
    return (a if b & (128 >> (x%8)) else a >> 3) & 7


POINTERS = ((64,72),(64,104),(168,104),(176,72))


def live_pixel(name, x, y, scr=None):
    if name in ('heroes', 'players'):
        if name == 'players' and 80 <= x < 176 and 64 <= y < 112:
            return True
        return False
    return name == 'controls' and (y >= 184 or 64 <= y < 96 and (32 <= x < 96 or 152 <= x < 216))


def paint_front(name, scr):
    """Paint connected areas of the original line art and bevel the lettering."""
    from collections import deque
    from functools import lru_cache
    from PIL import Image
    ink = bytes(spectrum_ink(scr, x, y) for y in range(192) for x in range(256))
    out = Image.new('RGB', (256,192))
    pix = out.load()
    seen = bytearray(49152)
    ramps = {k: [tuple(bytes.fromhex(v)) for v in values] for k, values in RAMP.items()}

    @lru_cache(None)
    def shade(material, step):
        a, b = divmod(max(0, min(32, step)), 8)
        lo, hi = ramps[material][a], ramps[material][min(4,a+1)]
        return tuple(round(((8-b)*l+b*h)/8/255*7)*255//7 for l,h in zip(lo,hi))

    for start, colour in enumerate(ink):
        if not colour or seen[start]:
            continue
        todo = deque([start])
        seen[start] = 1
        area = []
        while todo:
            i = todo.popleft()
            area.append(i)
            for j in (i-256, i+256, i-1 if i%256 else -1, i+1 if i%256<255 else -1):
                if 0 <= j < 49152 and not seen[j] and ink[j] == colour:
                    seen[j] = 1
                    todo.append(j)
        left, right = min(i%256 for i in area), max(i%256 for i in area)
        top, bottom = min(i//256 for i in area), max(i//256 for i in area)
        for i in area:
            x, y = i%256, i//256
            u, v = (x-left)/max(1,right-left), (y-top)/max(1,bottom-top)
            step = round(29 - 19*hypot((u-.28)*1.35, (v-.25)*.9))
            if name == 'title':
                if y >= 120:
                    if colour == 2:
                        material, step = 'stone', round(3 + 4*(1-y/192))
                    else:
                        material, step = 'red', round(30 - 20*(y-128)/57)
                        if y in (128,129) or (x and ink[i-1] == 0 and y<151):
                            material, step = 'gold', 26
                elif colour == 7:
                    material = 'skin'
                elif colour == 5:
                    material = 'steel' if x<68 or x>179 else 'ice'
                    if x < 30 and y>30 or x>222 and y>32: material = 'stone'
                else:
                    material = {1:'steel', 2:'red', 6:'gold'}.get(colour,'ice')
            elif name in ('heroes','players'):
                hero = ('red' if x<128 else 'green') if y<90 else ('ice' if x<128 else 'gold')
                material = hero
                if len(area)>1000:
                    step = round(5+11*(1-hypot((x%128-60)/110,(y%96-45)/115)))
                elif colour == 7:
                    material, step = 'steel', max(24,step)
                elif colour == 1:
                    material = 'violet' if 84<x<170 and y<150 else 'ice'
                elif colour == 6 and y<81 and x<115:
                    material = 'gold'
                elif hero=='red' and 9<x<109 and 18<y<70:
                    material = 'skin'
                elif hero=='green' and 204<x<220 and 25<y<44:
                    material = 'skin'
                elif hero=='ice' and 24<x<53 and 125<y<156:
                    material = 'skin'
                elif hero=='gold' and 181<x<243 and 115<y<166:
                    material = 'skin' if x<207 or x>220 else 'gold'
            else:
                if y<24 or (y<32 and (x<48 or x>=208) and name != 'credits'):
                    material = 'red' if 65<=x<193 else 'gold'
                elif name=='controls' and 40<=y<168:
                    material = 'ice' if x>=128 else 'gold'
                else:
                    material = {2:'red',4:'ice',6:'gold',7:'steel'}.get(colour,'steel')
                step = (31,31,28,26,25,22,19,16)[y%8]
            pix[x,y] = shade(material,step)
    return out


def front_rasters(mem, palette, used, directory=None):
    """Encode the paintings in the panel palette. Optional owner sheets use the same coordinates. -> {view: 49,152
    palette numbers} for every view in FRONT_NAMES, palette extended in place with the colours they add ('players'
    with its live window see-through, 'heroes' whole: the medallion in the centre)."""
    from pathlib import Path
    from PIL import Image
    from .gauntlet import rgb9
    sources = front_sources(mem)
    rasters = {}
    lookup = {palette[i]: i for i in range(1, used)}
    for name in FRONT_NAMES:
        scr = sources['heroes' if name == 'players' else name]
        painting = paint_front(name, scr)
        def sheet_image(view):
            path = Path(directory) / (view + '_painting.png') if directory else None
            if path and path.is_file():
                with Image.open(path) as im:
                    if im.width != 256 or im.height < 200 or im.height % 8:
                        raise ValueError('invalid Gauntlet painting sheet size: ' + str(path))
                    return im.convert('RGB').crop((0,im.height-192,256,im.height))
            return None

        if name in ('heroes', 'players') and directory:
            # Both screens share their quarters in RAM. Accept an edit made on
            # either sheet. The prompt and restored centre belong to each view.
            own = sheet_image(name)
            other = sheet_image('players' if name == 'heroes' else 'heroes')
            if own or other:
                for y in range(192):
                    for x in range(256):
                        point = x, y
                        base = painting.getpixel(point)
                        chosen = own.getpixel(point) if own else base
                        if other and not live_pixel('players', x, y):
                            shared = other.getpixel(point)
                            if chosen != base and shared not in (chosen, base):
                                raise ValueError('conflicting hero sheet edits at %r' % (point,))
                            if shared != base:
                                chosen = shared
                        painting.putpixel(point, chosen)
        else:
            painting = sheet_image(name) or painting
        raster = bytearray()
        for i, rgb in enumerate(pixels(painting)):
            if live_pixel(name, i%256, i//256, scr):
                raster.append(0)
                continue
            colour = rgb9(rgb)
            if colour >> 1 == 0xe3:
                raise ValueError('front painting uses the transparent RGB at pixel %d of %s' % (i,name))
            if colour not in lookup:
                if used == 256:
                    raise ValueError('front paintings exceed the available Layer 2 palette')
                lookup[colour] = used
                palette[used] = colour
                used += 1
            raster.append(lookup[colour])
        rasters[name] = bytes(raster)
    return rasters


# The picture pack's entries (kind 1, numbers 1 to 5): the five pages a player sees, each whole (the hero selection
# with its medallion), and the Layer 2 bank each is shown from.
PACK_VIEWS = ('title', 'credits', 'instructions', 'heroes', 'controls')
PACK_BANKS = (32, 35, 38, 41, 44)
CENTRE = (80, 64, 96, 48)       # the hero selection's centre: x, y, width, height (the player count's prompt)


def hero_extras(heroes, scr):
    """What the hooks show of the hero selection besides its page: -> (the centre, 96 x 48 (page 62), the pointers'
    opaque then ULA-revealing 16 x 16 copies (page 63)). heroes: its whole picture; scr: the game's hero screen."""
    x0, y0, w, h = CENTRE
    # Only the 96 by 48 centre changes. Page 62 supplies its pixels
    # when the original restores the medallion after the prompt.
    centre = b''.join(heroes[y*256+x0:y*256+x0+w] for y in range(y0, y0+h))
    # Page 63 contains one opaque and one ULA-revealing copy of
    # each pointer. Its native pixels flash only while selected.
    patches = bytearray()
    for reveal in (False, True):
        for left, top in POINTERS:
            for y in range(top, top+16):
                for x in range(left, left+16):
                    bits = scr[(y//64)*2048+(y%8)*256+(y//8%8)*32+x//8]
                    patches.append(0 if reveal and bits & (128 >> (x%8)) else heroes[y*256+x])
    return centre, bytes(patches)


def see_through_centre(heroes):
    """The hero selection's picture with its centre see-through: the player count's page (banks 41 to 43)."""
    x0, y0, w, h = CENTRE
    out = bytearray(heroes)
    for y in range(y0, y0+h):
        out[y*256+x0:y*256+x0+w] = bytes(w)
    return bytes(out)


def pack_pictures(rasters):
    """The pack's five pictures from front_rasters: {number: 49,152 palette numbers}."""
    return {n: rasters[v] for n, v in enumerate(PACK_VIEWS, 1)}


def front_banks_of(pictures, mem):
    """The Layer 2 banks 31 to 46 as the set-up's pack read leaves them from the pack's pictures {number: picture}
    (a number missing: its pages empty, zeros): the model the hooks show from, and 1.6's banks byte for byte."""
    banks = {b: bytes(16384) for b in range(31, 47)}
    for n, bank in enumerate(PACK_BANKS, 1):
        pic = pictures.get(n)
        if pic is None:
            continue
        if n == 4:
            centre, patches = hero_extras(pic, front_sources(mem)['heroes'])
            banks[31] = centre.ljust(8192, bytes(1)) + patches.ljust(8192, bytes(1))
            pic = see_through_centre(pic)
        for k in range(3):
            banks[bank + k] = bytes(pic[16384*k:16384*(k+1)])
    return banks


def front_banks(mem, palette, used, directory=None):
    """Encode the paintings in the panel palette (front_rasters) -> the banks 31 to 46 1.6 carried in the build."""
    return front_banks_of(pack_pictures(front_rasters(mem, palette, used, directory)), mem)


def score_colours(cmap, font):
    """Add every possible initial and BCD digit in each class's own ink."""
    from .gauntlet import ANY, CH
    cells = list(cmap['cells'])
    present = {(key, attr) for key, attr, pixels in cells}
    # Palette entries come from the existing private painting, matched by RGB
    # so a replacement palette keeps its own shades.
    def ramp(material):
        shades = [bytes.fromhex(v) for v in RAMP[material][1:]]
        return [CH[min(range(len(cmap['colours'])), key=lambda i: sum(
            (a-b)**2 for a,b in zip(cmap['colours'][i], rgb)))] for rgb in shades]
    paper = CH[min(range(len(cmap['colours'])),key=lambda i: sum(cmap['colours'][i]))]
    for attr, material, heading in ((66,'red',b'WARRIOR'),(69,'ice',bytes(range(129,138))),
                                    (70,'gold',b')*+,-./'),(68,'green',b'ELF'),(ANY,'steel',b'')):
        ink = ramp(material)
        chars = b'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        if attr == ANY:
            chars += b'\x60'  # multiplication sign in the panel font
        else:
            chars += b'0123456789\x80' + heading
        for char in sorted(set(chars)):
            glyph = font[(char-32)*8:(char-31)*8]
            key = (glyph.hex(),attr)
            if key in present or not any(glyph):
                continue
            pixels = ''.join(ink[(3,3,3,2,2,1,1,0)[y]] if bits & (128>>x) else paper
                             for y,bits in enumerate(glyph) for x in range(8))
            cells.append([*key,pixels])
            present.add(key)
    return dict(cmap, cells=cells)


def play_colours(cmap, font, tiles):
    """Cover the dormant exit numeral and spare keys as well as recorded art."""
    from .gauntlet import CH
    result = score_colours(cmap, font)
    present = {(bits, attr) for bits, attr, _ in result['cells']}
    for index, material in ((1, 'steel'), (21, 'gold')):
        start = index * 33
        face = tiles[start + 1:start + 33]
        attr = tiles[start]
        # Use the exit sign's existing paper or the black behind the keys.
        donor = 0 if index == 1 else 20
        ref = tiles[donor * 33 + 1:donor * 33 + 33]
        cell = ref[:16:2]
        donor_pixels = next((px for bits, at, px in result['cells'] if bits == cell.hex() and at == attr), '')
        darkest = min(range(len(cmap['colours'])), key=lambda j: sum(cmap['colours'][j]))
        paper = next((v for i,v in enumerate(donor_pixels) if not cell[i//8] & (128 >> (i%8))), CH[darkest])
        shades = [bytes.fromhex(v) for v in RAMP[material][1:]]
        inks = [CH[min(range(len(cmap['colours'])), key=lambda j: sum(
            (a-b)**2 for a,b in zip(rgb, cmap['colours'][j])))] for rgb in shades]
        for y in (0, 8):
            for col in range(2):
                bits = face[2*y+col:2*y+col+16:2]
                if (bits.hex(), attr) in present or not any(bits):
                    continue
                paint = ''.join(inks[(3,3,2,2,1,1,1,0)[row]] if v & (128 >> x) else paper
                                for row,v in enumerate(bits) for x in range(8))
                result['cells'].append([bits.hex(), attr, paint])
                present.add((bits.hex(), attr))
    return result

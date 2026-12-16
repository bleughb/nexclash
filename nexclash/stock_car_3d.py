"""3D Stock Car Championship (Ace Software / Firebird, 1988, 48K) engine 'stock_car_3d'. Additive module:
reachable only through is_stock_car_3d().

Game facts (survey of the reference snapshot and a scripted race; details in
games/3d_stock_car_championship.md):
  0xC55A  draw all cars, once a frame: waits for the frame (HALT at 0xC57C), restores the screen
          under each car's old place, then stores each car's prepared 24 x 8 block and paints the
          car's colour into up to six cells (LD (HL),B at 0xC8AE .. 0xC8E0).
  0xC3E7  prepare one car: screen address from x (IX+0x46), y (IX+0x43) through the ROM's pixel
          address routine, its image (IX+0x5F; table 0xBA86, 26 bytes an image: 8 rows of 2 bytes that
          are drawn, then 5 rows that never are) shifted into the car's record.
  0xD900  car records, 0x100 bytes each, four of them; count at 0xF994; ink (IX+0x3F).
  0xF9D0  clear the screen (0xF9CE = the same with attribute 0x43): every screen change starts here.
  Game logic READS the screen: a car's image ANDed with the screen at 0xC750 (collisions with the
  fences and with other cars' pixels), and a probe along a line at 0xD1A2. So every pixel write stays.
Hooks (asm/stock_car_3d_hooks.asm, alt ROM image 1, stateless): the overlay of docs/techniques
patch.xor-overlay-keep-ula - the game draws its cars as before; the six colour writes are removed
(no clash) and one sprite per car, set when the draw routine has settled each car's move, covers the car's ink
in the car's colour. Options, each its own build (auto): painted cars, engine sound, painted scenery, the circuits' and menu's pictures read from the .nxb picture pack beside the patch.
"""
from . import enginekit, l2pal, nxb
import collections
import json
import os
from .detectors import stock_car_3d_load_profile as load_profile

ROM_ORG = 0x386E
ALT_PAGE = 24
TAIL_ADDR = 0x5B00          # printer buffer: holds old bytes in the snapshot, never read by the game (rom_paths)
GFX = 0xBA86
IMAGES = 28                 # image 28 is the game's blank
ROWS = 8                    # rows of an image that are drawn
CARS, NCARS = 0xD900, 0xF994
SITES_ORIG = {0xC90D: '3dc2fd', 0xF9D0: '265b06', 0xD27B: '16d6d9'}
SITE_SYM = {0xC90D: 'e_done', 0xF9D0: 'e_cls', 0xD27B: 'e_track'}
COLOUR_WRITES = (0xC8AE, 0xC8B7, 0xC8BF, 0xC8CF, 0xC8D8, 0xC8E0)    # LD (HL),B: the car's colour into a cell
SCREEN_PATCHES = [(a, '70', '00') for a in COLOUR_WRITES]
# bytes that must never be executed as an instruction start (interiors of patched instructions)
INTERIORS = (0xC90E, 0xC90F, 0xC910, 0xC911, 0xF9D1, 0xF9D2, 0xD27C, 0xD27D)   # 0xC910-0xC911: the rest of the JP and the RET the hook now does
BODY, GLASS = 1, 2          # pattern colour indexes of the plain cars (the game's own shapes)
LIVERIES = 4                # painted cars: cyan, green, yellow, white, picked in the hook by the car's ink
L2_BANK, L2_BANKS = 16, 5   # the backdrop: Layer 2 at 320 x 256, within banks 8-31 (all a NextTang's Layer 2 reaches)
PAL_AT = 0x3800             # in bank 11, after the patterns: the sprite palette
PACK_BANK, PACK_PAGE = 13, 26       # the picture pack's reader (nxb_run, lib/nxb_reader.asm), its path, its state: bank 13's lower page
BUF_BANK, BUF_BANKS = 21, 4         # where a picture is read to from the pack: 64K, in memory every Next has
MENU_KEY = 1                        # the menu picture's key in the hooks: no track's data is there
PACK_GAME_ID = '3d-stock-car-championship-1988'
PACK_FITS = 'stock-car-3d.circuits.1'   # what the patch accepts: these entries, this codec, Layer 2 320 x 256
PACK_SYSTEM = 'spectrum-next'
PACK_TOGGLE = 'Painted scenery'
COVER_COLOURS = 64          # colours kept for the pixels that cover the game's own stands, trees and flags

_HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------------------------
# Patterns: image n -> pattern n, 16 x 16, the image in rows 0-7 (1 = body, 2 = glass, 0 = clear)
# ---------------------------------------------------------------------------------------------

def image_rows(peek, n):
    """The 8 drawn rows of image n, 16 bits each, the first byte the left eight pixels."""
    a = GFX + 26 * n
    return [peek(a + 2 * r) << 8 | peek(a + 2 * r + 1) for r in range(ROWS)]


def image_cells(peek, n):
    """16 x 16 colour indexes. A clear pixel with the car's ink on both sides of it in its row and
    above and below it in its column is glass, so the windows are not see-through."""
    rows = image_rows(peek, n)
    lit = [[rows[y] >> (15 - x) & 1 for x in range(16)] for y in range(ROWS)]
    out = [[0] * 16 for _ in range(16)]
    for y in range(ROWS):
        for x in range(16):
            if lit[y][x]:
                out[y][x] = BODY
            elif (any(lit[y][:x]) and any(lit[y][x + 1:]) and any(lit[r][x] for r in range(y))
                  and any(lit[r][x] for r in range(y + 1, ROWS))):
                out[y][x] = GLASS
    return out


def patterns(peek):
    out = bytearray()
    for n in range(IMAGES):
        for row in image_cells(peek, n):
            for k in range(0, 16, 2):
                out.append(row[k] << 4 | row[k + 1])
    return bytes(out)


# ---------------------------------------------------------------------------------------------
# Painted cars and the backdrop (specnext reference/3d_stock_car_championship/assets)
# ---------------------------------------------------------------------------------------------

def _asset(name):
    """The painted art lives in the maintainers' reference repo (reference/3d_stock_car_championship/assets), not here:
    common.reference_dir(): $NEXCLASH_REFERENCE, else ../specnext/reference."""
    from .common import reference_dir
    staged = os.environ.get('NEXCLASH_INPUT_ROOT')           # selftest: the record's inputs.assets, staged and MD5-checked
    if staged and os.path.exists(os.path.join(staged, 'assets', name)):
        return os.path.join(staged, 'assets', name)
    p = os.path.join(reference_dir(), '3d_stock_car_championship', 'assets', name)
    if os.path.exists(p):
        return p
    raise FileNotFoundError("3D Stock Car art %s: not at %s (set NEXCLASH_REFERENCE to specnext/reference)" % (name, p))


def nine_bit(rgb):
    """A colour on the Next's 512 grid -> the two bytes NEXTREG 0x44 takes."""
    r, g, b = (round(v * 7 / 255) for v in rgb)
    return bytes([r << 5 | g << 2 | b >> 1, b & 1])


def painted_cars():
    """-> (patterns: LIVERIES * IMAGES x 128 bytes, palette: LIVERIES x 16 colours x 2 bytes). A cell of the
    sheet is 16 x 16 with the game's image in rows 4-11; the sheet's grey is see-through (index 0)."""
    if 'cars-painted' in IMPORTED:
        return IMPORTED['cars-painted'], IMPORTED['cars-painted-palette']
    from PIL import Image
    lay = json.load(open(_asset('cars_layout.json')))
    sheet = Image.open(_asset('cars.png')).convert('RGB')
    clear = tuple(lay['transparent'])
    at = {(c['car'], c['image']): (c['x'], c['y']) for c in lay['cells']}
    pats, pal = bytearray(), bytearray()
    for car in range(1, LIVERIES + 1):
        colours = [tuple(c) for c in lay['cars'][car - 1]['colours']]
        if len(colours) > 15:
            raise ValueError('car %d has %d colours: a 4-bit sprite has 15' % (car, len(colours)))
        index = {c: i + 1 for i, c in enumerate(colours)}
        pal += bytes(2) + b''.join(nine_bit(c) for c in colours) + bytes(2 * (15 - len(colours)))
        for image in range(IMAGES):
            x0, y0 = at[(car, image)]
            for y in range(16):
                row = []
                for x in range(16):
                    p = sheet.getpixel((x0 + x, y0 + y))
                    row.append(0 if p == clear else index[p])
                for k in range(0, 16, 2):
                    pats.append(row[k] << 4 | row[k + 1])
    return bytes(pats), bytes(pal)


PLAIN_INKS = ((0, 255, 255), (0, 255, 0), (255, 255, 0), (255, 255, 255))   # livery 0-3: cyan, green, yellow, white


def plain_cars(peek):
    """-> (patterns, palette) as painted_cars(): the game's own shapes, each car in the colour the game gives it,
    its windows black. The image sits in rows 4-11 of its cell, where the painted ones have it."""
    if 'cars-plain' in IMPORTED:
        return IMPORTED['cars-plain'], IMPORTED['cars-plain-palette']
    pats, pal = bytearray(), bytearray()
    for ink in PLAIN_INKS:
        pal += bytes(2) + nine_bit(ink) + nine_bit((0, 0, 0)) + bytes(2 * 13)
        for image in range(IMAGES):
            cells = image_cells(peek, image)
            for y in range(16):
                row = cells[y - 4] if 4 <= y < 4 + ROWS else [0] * 16
                for k in range(0, 16, 2):
                    pats.append(row[k] << 4 | row[k + 1])
    return bytes(pats), bytes(pal)


def _pack(data):
    """ZX0, the format the hooks' decoder reads (the compressor the .nxc packager uses)."""
    import subprocess
    import tempfile
    from . import nxcout
    exe = os.path.join(nxcout.zx0_dir(), 'zx0.exe' if os.name == 'nt' else 'zx0')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        open(a, 'wb').write(data)
        subprocess.run([exe, '-f', a, b], check=True, capture_output=True)
        return open(b, 'rb').read()


def circuit_picture(path, cover_path):
    """One circuit's backdrop -> (Layer 2 bytes for 320 x 256, a column at a time: 81,920; palette: 256 x 2 bytes).
    cover_path is a 256 x 192 picture, white over the game's own stands, trees and flags: the backdrop's pixels
    there are redrawn in at most COVER_COLOURS colours whose palette entries carry the priority bit, so Layer 2
    draws them over the ULA and the game's decoration is not seen. Screen memory is not touched."""
    from PIL import Image
    im = Image.open(path).convert('RGB')
    if im.size != (320, 256):
        raise ValueError('%s must be 320 x 256' % path)
    px = im.load()
    cover = set()
    if cover_path:
        mask = Image.open(cover_path).convert('L')
        if mask.size != (256, 192):
            raise ValueError('%s must be 256 x 192' % cover_path)
        mp = mask.load()
        cover = set((32 + x, 32 + y) for x in range(256) for y in range(192) if mp[x, y])
    base = sorted(set(px[x, y] for x in range(320) for y in range(256) if (x, y) not in cover))
    if (0, 0, 0) in base or len(base) > 256:
        raise ValueError('%s has %d colours, or black: 256 at most, black is the see-through colour' % (path, len(base)))
    top, where = [], {}
    if cover:
        room = min(COVER_COLOURS, 256 - len(base))
        if room < 4:
            raise ValueError('%s uses %d colours: no room for the colours that cover the game\'s stands' % (path, len(base)))
        spots = sorted(cover)
        strip = Image.new('RGB', (len(spots), 1))
        strip.putdata([px[p] for p in spots])
        few = strip.quantize(room, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGB')
        snap = lambda v: round(round(v * 7 / 255) * 255 / 7)
        for p, colour in zip(spots, few.getdata()):
            colour = tuple(snap(v) for v in colour)
            if colour == (0, 0, 0):
                colour = (0, 0, 36)
            if colour not in top:
                top.append(colour)
            where[p] = len(base) + top.index(colour)
    index = {c: i for i, c in enumerate(base)}
    data = bytes(where[(x, y)] if (x, y) in where else index[px[x, y]] for x in range(320) for y in range(256))
    pal = b''.join(nine_bit(c) for c in base)
    pal += b''.join(bytes([nine_bit(c)[0], nine_bit(c)[1] | 0x80]) for c in top)      # bit 15: over every other layer
    pal = l2pal.fix(pal, 'pairs')                             # the game sets NR $14 = $E3: opaque 0xE3 -> 0xE7
    return data, pal + bytes(512 - len(pal))


_PACKED = []


def circuit_tracks():
    """[track data address of circuit 1, 2, ...] (circuits.json: one address a circuit, numbered from 1 in order)."""
    listed = json.load(open(_asset('circuits.json')))
    if [c['circuit'] for c in listed] != list(range(1, len(listed) + 1)) or any(len(c['track_data']) != 1 for c in listed):
        raise ValueError('circuits.json: the circuits numbered 1, 2, ... in order, one track data address each')
    return [int(c['track_data'][0], 16) for c in listed]


def picture_pack():
    """picture_pack_(), packed once a run: every build reads the same pack."""
    if not _PACKED:
        _PACKED.append(picture_pack_())
    return _PACKED[0]


def picture_pack_():
    """-> (the .nxb's bytes, {hook key: (Layer 2 bytes, palette)}, [what each entry is made from]). The pack beside the
    patch (docs/formats/NXB.md): kind 0, number n = circuit n's picture; kind 1, number 0 = the menu's; each in codec
    nxc.layer2-320x256-zx0@1 (palette, the ten streams' lengths, ten ZX0 streams, one for each 8K of Layer 2)."""
    import hashlib
    entries, pictures, made = {}, {}, []
    sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
    shown = lambda p: 'assets/' + os.path.basename(p)
    if 'pictures' in IMPORTED:                               # a rebuild from a recipe's export: the pictures as given
        return _pack_from(IMPORTED['pictures'])
    for n, track in enumerate(circuit_tracks(), 1):
        path, cover = _asset('circuit_%02d.png' % n), _asset('circuit_%02d_cover.png' % n)
        data, pal = circuit_picture(path, cover)
        k = nxb.key(nxb.KIND_PLACE, n)
        entries[k] = nxb.l2_encode(data, pal, _pack)
        pictures[track] = (data, pal)
        made.append(dict(key=k, kind=nxb.KIND_PLACE, number=n, what='circuit %d (track data 0x%04X)' % (n, track),
                         **{'from': [dict(file=shown(path), sha256=sha(path)), dict(file=shown(cover), sha256=sha(cover))]}))
    menu = _asset('menu.png')
    data, pal = circuit_picture(menu, None)
    k = nxb.key(nxb.KIND_SCREEN, 0)
    entries[k] = nxb.l2_encode(data, pal, _pack)
    pictures[MENU_KEY] = (data, pal)
    made.append(dict(key=k, kind=nxb.KIND_SCREEN, number=0, what='the menu, the instructions and the final positions',
                     **{'from': [dict(file=shown(menu), sha256=sha(menu))]}))
    if max(map(len, entries.values())) > BUF_BANKS * 16384 - 1:
        raise ValueError('a picture is more than the hooks\' buffer holds (%d bytes)' % (BUF_BANKS * 16384 - 1))
    for e in entries.values():
        nxb.l2_layout(e)                                     # every stream within the reader's two-page window
    pack, made = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, nxb.L2_320, entries, made)
    return pack, pictures, made


def _pack_from(given):
    """picture_pack_() from pictures given as {(kind, number): (pixels, palette, file, sha256)}: a rebuild from the
    recipe's export (IMPORTED). The same checks and the same pack as from the painted sources."""
    entries, pictures, made, tracks = {}, {}, [], circuit_tracks()
    for (kind, number), (data, pal, file, sha) in sorted(given.items()):
        k = nxb.key(kind, number)
        entries[k] = nxb.l2_encode(data, pal, _pack)
        if kind == nxb.KIND_PLACE:
            pictures[tracks[number - 1]] = (data, pal)
            what = 'circuit %d (track data 0x%04X)' % (number, tracks[number - 1])
        else:
            pictures[MENU_KEY] = (data, pal)
            what = 'the menu, the instructions and the final positions'
        made.append(dict(key=k, kind=kind, number=number, what=what, **{'from': [dict(file=file, sha256=sha)]}))
    if sorted(entries) != sorted([nxb.key(nxb.KIND_PLACE, n) for n in range(1, len(tracks) + 1)] + [nxb.key(nxb.KIND_SCREEN, 0)]):
        raise ValueError('the recipe\'s pictures are not one for each circuit and one for the menu')
    for e in entries.values():
        nxb.l2_layout(e)
    pack, made = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, nxb.L2_320, entries, made)
    return pack, pictures, made


# ---------------------------------------------------------------------------------------------
# The recipe (.nxcr): every asset the patch and its pack add, each both ways (nexclash/recipe_codecs.py)
# ---------------------------------------------------------------------------------------------
# A rebuild from a recipe's export: NEXCLASH_ASSETS_FROM names the folder the assets were exported into (each under
# its recipe file name, the recipe beside them as recipe.nxcr); auto reads them back into IMPORTED, and every build
# and the pack are made from them instead of from the painted sources. Exported and read back unchanged, they give the
# same builds and pack byte for byte.
IMPORTED = {}
PAT_LEN, PAL_LEN, PITCH_LEN = LIVERIES * IMAGES * 128, LIVERIES * 32, 128


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder -> how many assets were read back."""
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    got = recipe_codecs.import_folder(dict(doc, assets={k: a for k, a in doc['assets'].items()
                                                        if a['codec'] not in ('nxc.trainers@1', 'nxc.spectrum-loading-screen@1')}),
                                      folder)
    IMPORTED.clear()
    pictures = {}
    for key, value in got.items():
        a = dict(doc['assets'], **doc.get('pending_assets', {}))[key]
        if a['codec'] == nxb.L2_320:
            k = int(a['params']['key'], 16)
            path = os.path.join(folder, a['file'])
            data, pal = value
            pictures[(k >> 16, k & 0xFFFF)] = (data, l2pal.fix(pal, 'pairs'), a['file'],
                                               __import__('hashlib').sha256(open(path, 'rb').read()).hexdigest())
        else:
            IMPORTED[key] = value
    if pictures:
        IMPORTED['pictures'] = pictures
    want = {'cars-plain': PAT_LEN, 'cars-plain-palette': PAL_LEN, 'cars-painted': PAT_LEN,
            'cars-painted-palette': PAL_LEN, 'engine-pitch': PITCH_LEN}
    for key, n in want.items():
        if len(IMPORTED.get(key, b'')) != n:
            raise ValueError('the recipe\'s export has no %s of %d bytes' % (key, n))
    return len(got)


def recipe(patch, syms, screen_sha, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage) for nxcr.create. patch: the finished .nxc (its options' stream numbers name the views); syms: the hooks';
    screen_sha: the loading screen's SHA-256; pack_name: the .nxb's file name beside the patch; pack_made: what each of
    its entries is made from (nxb.build)."""
    from . import nxc
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
    enh, eng, scen = stream['Enhanced colours'], stream['Engines'], stream[PACK_TOGGLE]
    tid = 'target-0'
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    cars = lambda what, owner: {
        'cars-%s' % what: dict(label='The four cars, %s: 28 images each, 16 x 16, 4 bits a pixel' % (
            'the game\'s own shapes in its own colours' if what == 'plain' else 'painted, each in its livery'),
            kind='sprites', access='editable', file='cars-%s.png' % what, codec='nxc.next-patterns-4bpp@1',
            params=dict(images=IMAGES, liveries=LIVERIES, image_rows='4-11 of each pattern'),
            spans=[span(11, 0, PAT_LEN)]),
        'cars-%s-palette' % what: dict(label='Their colours: 16 for each livery (cyan, green, yellow, white car)',
            kind='palettes', access='editable', file='cars-%s-palette.png' % what, codec='nxc.next-palette@1',
            params=dict(liveries=LIVERIES, colours=16, see_through=0), spans=[span(11, PAL_AT, PAL_LEN)])}
    pitch_at = syms['pitch'] - 0x2000
    descriptions = {
        'Enhanced colours': 'The four cars painted, each in its own livery: the sprite patterns and colours in bank 11 '
                            '(cars-painted, cars-painted-palette) in place of the game\'s own shapes in its own colours. '
                            'No code changes. Off by default.',
        'Engines': 'An engine note for every car on the Next\'s sound chips: cars 1 to 3 on chip 1\'s channels A to C, '
                   'car 4 on chip 2\'s channel A, crash and skid noise on chip 2\'s channel B, each pitch from the car\'s '
                   'speed (engine-pitch). Sets one byte of the hooks, engines (bank 12, the alternate ROM, 0x%04X), from 0 '
                   'to 1. The game\'s own beeper sound stays. Off by default.' % syms['engines'],
        PACK_TOGGLE: 'A painted picture for each of the 25 circuits and for the menu, 320 x 256 on Layer 2, read one at a '
                     'time from the .nxb picture pack beside the patch (circuit-01 to circuit-25, menu-picture). Adds the '
                     'hook at 0xD27B and sets pk_on in the pack page (bank 13, 0x%04X). Without the pack, or with another, '
                     'the game draws its own scenery. Off by default.' % syms['pk_on'],
    }
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='Replayed against the original game\'s recording at every hook (nexclash stock_car_3d.verify) and '
                     'unit tests on the paths the recording does not reach.', **({'mapped': mapped} if mapped else {}))
    declarations = {
        'hook-draw': hook('Cars as sprites (0xC90D)', 'display', 'base',
                          '0xC90D, the end of the game\'s "draw all cars" (JP e_done, was 3D C2 FD): the four cars are put '
                          'on hardware sprites over the game\'s own, in each car\'s livery, the image picked from the '
                          'game\'s own. The game\'s cars still decide every collision.'),
        'hook-colour': hook('No car colour in the screen\'s cells', 'display', 'base',
                            '0xC8AE, 0xC8B7, 0xC8BF, 0xC8CF, 0xC8D8, 0xC8E0 (LD (HL),B, now NOP): the car\'s colour is no '
                            'longer written into the cells under it; the sprite carries it, so the scenery keeps its own.'),
        'hook-cls': hook('Screen clear (0xF9D0)', 'display', 'base',
                         '0xF9D0, the game\'s screen clear before a track or a text screen (JP e_cls, was 26 5B 06): '
                         'takes the sprites away; with Painted scenery, the menu\'s picture goes behind a text screen.'),
        'hook-track': hook('Circuit picture (0xD27B)', 'display', PACK_TOGGLE,
                           '0xD27B, before the game draws a circuit (JP e_track, was 16 D6 D9): its picture is read from '
                           'the pack and shown on Layer 2 (banks 16 to 20); a picture Layer 2 already holds is not read '
                           'again. Only with Painted scenery.'),
        'setup': hook('Set-up (0xD000, the start-up stub)', 'other', 'base',
                      'Before the game starts: the sprite patterns and colours uploaded from bank 11, the sprites and '
                      'Layer 2 set up, the second sound chip for Engines, and with Painted scenery the menu\'s picture '
                      'read from the pack.'),
        'cars': hook('The cars', 'display', 'base', 'The sprites the base draws: the game\'s own car shapes in its own '
                     'colours, made from the game\'s images at build time.', cars('plain', 'base')),
        'painted-cars': hook('The painted cars', 'display', 'Enhanced colours', 'The sprites Enhanced colours draws: Jon '
                             'Attree\'s painted cars, one livery for each car colour the game gives.', cars('painted', enh)),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The game\'s own loading screen, shown while the '
                               'patch applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable',
                                   file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={tid: screen_sha}), spans=[])}),
        'cheats': hook('Cheats', 'logic', 'base', 'Written for this patch and tested against this exact release, all off '
                       'by default (trainer-table): One minute qualifying, POKEs 0xC14F = 1 and 0xC154 = 60; Easy computer '
                       'cars, POKEs 0xF99B, 0xF99F, 0xF9A3 = 6; Hard computer cars, the same three = 15.',
                       {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                                              access='editable', file='trainer-table.csv', codec='nxc.trainers@1',
                                              params={}, spans=[])}),
    }
    pending = {'engine-pitch': dict(
        label='Engine note: the tone period for each speed, 0 to 252 in steps of 4 (110837 / (60 + 5.4 n))',
        kind='sfx', view='base', access='editable', owner='base', file='engine-pitch.csv', codec='nxc.u16-table@1',
        params=dict(values=PITCH_LEN // 2, unit='AY tone period'), spans=[span(12, pitch_at, PITCH_LEN)])}
    for m in pack_made:
        place = m['kind'] == nxb.KIND_PLACE
        aid = 'circuit-%02d' % m['number'] if place else 'menu-picture'
        pending[aid] = dict(
            label=('Circuit %d\'s picture' % m['number']) if place else 'The menu\'s picture (menu, instructions, final positions)',
            kind='playfields' if place else 'menus', view='set-%d' % scen, access='editable', owner=scen,
            file=aid + '.png', codec=nxb.L2_320, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from'], fix='an opaque 0xE3 colour moves to 0xE7 (the game\'s '
                        'Layer 2 transparency)'))

    def coverage(sets, cov):
        names = {s['name'] for s in sets}
        cov = dict(cov, sprites='complete', palettes='complete', trainers='complete', options='complete',
                   sfx='partial', **{'loading-screens': 'complete'})
        if PACK_TOGGLE in names:
            cov.update(playfields='partial', menus='partial', palettes='partial')
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class StockCar3dPatch:
    name = '3D Stock Car Championship cars -> hardware sprites over the game\'s own (altrom, stateless hooks)'

    def __init__(self, prof=None, rom_code=None, sound=False, backdrops=False, painted=False, pack_path=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code or bytes.fromhex(h['rom']))
        if 'engine-pitch' in IMPORTED:
            at = self.syms['pitch'] - ROM_ORG
            code[at:at + len(IMPORTED['engine-pitch'])] = IMPORTED['engine-pitch']
        self.engine_sound = bool(sound)
        code[self.syms['engines'] - ROM_ORG] = int(self.engine_sound)      # the "engine sound for every car" option
        self.rom_code = bytes(code)
        # Painted scenery: each circuit's picture and the menu's, read from the picture pack beside the patch (.nxb) when
        # they are needed. Off, the track is drawn as the game draws it, on black.
        self.with_backdrops = bool(backdrops)
        # pack_path: the pack's path written into the build (a test build for a loader that does not write it yet)
        self.pack_path = pack_path
        # The cars: painted ("Enhanced colours"), or the game's own shapes in the game's own four colours
        self.painted = bool(painted)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, old in SITES_ORIG.items():
            if a == 0xD27B and not self.with_backdrops:
                continue                                       # the track is drawn as the game draws it, on black
            self.sites.append((a, bytes.fromhex(old), b'\xC3' + self.syms[SITE_SYM[a]].to_bytes(2, 'little')))
        for a, old, new in SCREEN_PATCHES:
            self.sites.append((a, bytes.fromhex(old), bytes.fromhex(new)))
        self.extra_banks = {}
        self.pats = None
        self.num_patterns = LIVERIES * IMAGES

    def apply(self, snap):
        if snap.is128:
            raise ValueError('3D Stock Car Championship patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at 0x%04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        self.plain = patterns(lambda a: ram[a - 0x4000])      # the game's own shapes: what a sprite must cover
        self.plain_rows = [image_rows(lambda a: ram[a - 0x4000], n) for n in range(IMAGES)]
        self.pats, self.sprite_palette = painted_cars() if self.painted else plain_cars(lambda a: ram[a - 0x4000])
        self.tracks = circuit_tracks()
        self.menu_picture = None                               # Layer 2 starts empty: setup reads the menu's picture
        if self.with_backdrops:
            self.pack, self.pictures, self.pack_made = picture_pack()
        else:
            self.pack, self.pictures, self.pack_made = None, {}, []
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        bank = bytearray(16384)
        bank[0:len(self.pats)] = self.pats
        bank[PAL_AT:PAL_AT + len(self.sprite_palette)] = self.sprite_palette
        # Every build lists the same banks, so that Painted scenery is a toggle: its bytes are the track hook and pk_on.
        self.extra_banks = {11: bytes(bank), 12: self.page + bytes(8192), PACK_BANK: self.pack_page() + bytes(8192)}
        for b in list(range(L2_BANK, L2_BANK + L2_BANKS)) + list(range(BUF_BANK, BUF_BANK + BUF_BANKS)):
            self.extra_banks[b] = bytes(16384)                 # Layer 2, then the buffer a picture is read to

    def pack_page(self, on=None):
        """The pack page: the reader, the CRC-32 tables, each circuit's track data address, pk_on, the path if the build
        carries one."""
        sym = lambda n: self.syms[n] - 0xE000
        page = nxb.reader_page(bytes.fromhex(self.prof['hooks']['pack']), self.syms, 0xE000,
                               (PACK_GAME_ID, PACK_FITS, nxb.L2_320), self.pack_path)
        for i, t in enumerate(self.tracks):
            page[sym('pk_tracks') + 2 * i:sym('pk_tracks') + 2 * i + 2] = t.to_bytes(2, 'little')
        page[sym('pk_on')] = int(self.with_backdrops if on is None else on)
        return bytes(page)


# ---------------------------------------------------------------------------------------------
# Verification (PLAYBOOK 6): the recording runs the original game; at each hook the original and the
# patched code run from the same state and are compared.
# ---------------------------------------------------------------------------------------------
# What differs by design, and why it cannot matter (games/3d_stock_car_championship.md "Divergent state"):
#   the attribute cells under a car (the six colour writes are gone: the sprite carries the colour), and
#   the six bytes in each car's record where the game keeps the cells' old attributes to put them back.
# The patched game's own copy of those bytes is carried from event to event (the "shadow"), and the patched
# code runs on it, so anything else that came to depend on them would show as a difference.
from .hooklib import CMP                          # every register but R, T and MEMPTR
# R: the game has no LD A,R (nor LD A,I) anywhere in its 48K, so R has no consumer and the hooks do not
# restore it (ENGINE_CONTRACT: an evidence-backed exception; unit_tests checks the "no LD A,R" claim).

DRAW, DRAW_END = 0xC55A, 0xC912                   # "draw all cars": 0xC55A to its RET at 0xC911
WAIT = 0xC57C                                     # its HALT: the frame wait
CLS, CLS_ON, TRACK, TRACK_ON = 0xF9D0, 0xF9D4, 0xD27B, 0xD27E
BEFORE_TRACK = 0xBEE1                             # the clear that is called from 0xBEDE returns here
DONE = 0xC90D
CARS, NCARS = 0xD900, 0xF994
KEPT = tuple(CARS + 0x100 * n + k for n in range(4) for k in range(0x52, 0x58))   # attributes kept under a car
ATTRS = (0x5800, 0x5B00)
PRINTER = (0x5B00, 0x5C00)                        # the hooks' own stack while the game's memory is paged out
LIVERY = (0, 0, 0, 0, 1, 0, 2, 3)                 # by ink, as the hook's table
KEEPERS = (0xC8A7, 0xC8B0, 0xC8B9, 0xC8C8, 0xC8D1, 0xC8DA)   # the only readers of attributes: each keeps one cell
GAME_PAGES = {0x54: 4, 0x55: 5, 0x56: 0, 0x57: 1}
SITE_KIND = {DRAW: 'draw', CLS: 'cls', TRACK: 'track'}


def image_of(high, mid):
    """The game's own heading -> image rule (0xC35D), on the accepted heading (IX+0x0B), (IX+0x0A)."""
    a, top = high, mid >> 7
    if a == 0:
        return a + top
    a += 1
    if a < 0x0C:
        return a
    if a == 0x0C:
        return a + top
    a += 1
    if a == 0x0E:
        return a + top
    a += 1
    if a < 0x1A:
        return a
    return a + top


class NextState:
    """The part of the Next the hooks drive: sprites, Layer 2 and its palette, the pages, the sound chips."""

    TEST_PATH = 'c:/nxc/games/3D Stock Car Championship/3D Stock Car Championship.nxb'

    def __init__(self, patch, card=None, path=None):
        """card: {path: bytes}, the files the card's calls may open; path: what the loader wrote into nxb_path. By default
        a build with Painted scenery has its pack on the card, and its path written as a loader writes it."""
        self.nr = {0x07: 0, 0x08: 0, 0x69: 0x80 if patch.menu_picture else 0, 0x0A: 0x00, 0x8C: 0x80, 0x50: 0xFF,
                   0x51: 0xFF, **GAME_PAGES}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank] = bytearray(data[:8192])
            self.pages[2 * bank + 1] = bytearray(data[8192:])
        self.mmu = [None] * 4                     # slots 4-7: None = the game's own page
        self.l2pal = bytearray(patch.menu_picture[1] if patch.menu_picture else bytes(512))
        written = patch.pack_path
        if card is None and getattr(patch, 'pack', None):
            path = path if path is not None else written or self.TEST_PATH
            card = {path: patch.pack}
        self.card, self.files, self.esx_log, self.esx_bad = dict(card or {}), {}, [], []
        if path is not None and 2 * PACK_BANK in self.pages and not written:
            at = patch.syms['nxb_path'] - 0xE000
            self.pages[2 * PACK_BANK][at:at + nxb.PATH_AREA] = (path.encode() + bytes(nxb.PATH_AREA))[:nxb.PATH_AREA]
        self.pal_at = 0
        self.select = 0
        self.chip, self.reg = 0xFF, 0
        self.ay = {0xFF: {}, 0xFE: {}}
        self.uploaded = bytearray()
        self.events = []

    def esx(self, sim):
        """RST 8 with the DivMMC automap on: NextZXOS's esxDOS API, as far as the hooks use it, on self.card. Checks the
        state the card test proved the calls in; the registers the API does not hand back are left scrambled."""
        R, mem = sim.registers, sim.memory
        sp = R[12]
        ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        R[12] = (sp + 2) & 0xFFFF
        fn = mem[ret]
        R[24] = (ret + 1) & 0xFFFF
        nr = self.nr
        if nr.get(0x50) != 0xFF or nr.get(0x51) != 0xFF or nr.get(0x8C, 0) & 0x80 or R[26] or ret < 0x4000:
            self.esx_bad.append(('card call with the ROM, the alternate ROM, interrupts or the caller wrong', fn,
                                 nr.get(0x50), nr.get(0x51), nr.get(0x8C), R[26], ret))
        ix = R[8] << 8 | R[9]
        a, bc = R[0], R[2] << 8 | R[3]
        carry, out_a, out_bc = False, a, bc
        if fn == 0x9A:                                       # F_OPEN
            name = bytearray()
            while ix + len(name) < 0x10000 and mem[ix + len(name)] and len(name) < 256:
                name.append(mem[ix + len(name)])
            if a != 0x2A or R[2] != 1 or ix < 0x4000:
                self.esx_bad.append(('F_OPEN not as the card test made it', a, R[2], ix))
            data = self.card.get(name.decode('latin-1'))
            if data is None:
                carry, out_a = True, 5
            else:
                h = 1 + max(self.files, default=0)
                self.files[h] = [data, 0]
                out_a = h
        elif fn == 0x9F:                                     # F_SEEK
            if a not in self.files or R[9] != 0:
                carry, out_a = True, 0x0B
            else:
                self.files[a][1] = R[2] << 24 | R[3] << 16 | R[4] << 8 | R[5]
        elif fn == 0x9D:                                     # F_READ
            if a not in self.files or ix < 0x4000 or ix + bc > 0x10000:
                carry, out_a = True, 0x0B
                self.esx_bad.append(('F_READ to a place a call cannot write', a, ix, bc))
            else:
                f = self.files[a]
                part = f[0][f[1]:f[1] + bc]
                for i, v in enumerate(part):
                    mem[ix + i] = v
                f[1] += len(part)
                out_bc = len(part)
                self.esx_log.append(('read', len(part)))
        elif fn == 0x9B:                                     # F_CLOSE
            if self.files.pop(a, None) is None:
                carry, out_a = True, 0x0B
        else:
            self.esx_bad.append(('card call this test does not know', fn))
            carry = True
        self.esx_log.append((fn, carry))
        R[0], R[2], R[3] = out_a & 255, out_bc >> 8, out_bc & 255
        R[1] = (R[1] & 0xFE) | int(carry)
        for i in (4, 5, 6, 7, 8, 9, 10, 11) + tuple(range(16, 24)):
            R[i] = (R[i] * 7 + 0x5A + i) & 255            # what the API leaves there: nothing to rely on

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg in GAME_PAGES:
            self.mmu[reg - 0x54] = None if val == GAME_PAGES[reg] else val
        elif reg == 0x40:
            self.pal_at = 2 * val
        elif reg == 0x44 and self.nr.get(0x43) == 0x10:
            self.l2pal[self.pal_at % 512] = val
            self.pal_at += 1
        self.events.append(('nr', reg, val))

    def out(self, port, value):
        self.events.append(('out', port, value))
        if port == 0x243B:
            self.select = value
        elif port == 0x253B:
            self.nextreg(self.select, value)
        elif port == 0xFFFD:
            if value >= 0xFC:
                self.chip = value
            else:
                self.reg = value
        elif port == 0xBFFD:
            self.ay.setdefault(self.chip, {})[self.reg] = value
        elif port & 0xFF == 0x5B:
            self.uploaded.append(value)              # a sprite pattern byte

    def inp(self, port):
        self.events.append(('in', port))
        return self.nr.get(self.select, 0) if port == 0x253B else 0xFF

    def layer2(self):
        return b''.join(bytes(self.pages[2 * L2_BANK + i]) for i in range(2 * L2_BANKS))

    def sprite(self, i):
        """-> None if hidden, else (x, y, pattern, palette offset) of a 4-bit sprite."""
        a = self.attr[i]
        if not a[3] & 0x80:
            return None
        return (a[0] | (a[2] & 1) << 8, a[1], (a[3] & 0x3F) << 1 | (a[4] >> 6 & 1), a[2] >> 4)


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page
    return alt


def _overlays(patch, get, alt, ns, shadow):
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    class O:
        def __init__(s):
            s.ov = {}

        def __getitem__(s, a):
            v = s.ov.get(a)
            return get(a) if v is None else v

        def __setitem__(s, a, v):
            if a >= 0x4000:
                s.ov[a] = v
            else:
                s.romw = getattr(s, 'romw', []) + [a]   # the game itself writes below 0x4000 (ignored, as on a 48K)

        def __len__(s):
            return 65536

    class P(O):
        def __getitem__(s, a):
            if a < 0x4000:
                return alt[a]
            if a >= 0x8000:
                page = ns.mmu[(a >> 13) - 4]
                if page is not None:
                    return ns.pages[page][a & 0x1FFF]
            v = psite.get(a)
            if v is not None:
                return v
            v = s.ov.get(a)
            if v is not None:
                return v
            v = shadow.get(a)
            return get(a) if v is None else v

        def __setitem__(s, a, v):
            if a < 0x4000:
                s.romw = getattr(s, 'romw', []) + [a]
            elif a >= 0x8000 and ns.mmu[(a >> 13) - 4] is not None:
                ns.pages[ns.mmu[(a >> 13) - 4]][a & 0x1FFF] = v
            else:
                if a in psite:
                    s.sitew = True                   # the read above would go on returning the patch
                s.ov[a] = v
    return O, P


def _machine(Sim, mem, regs, ns, slot):
    from . import z80n
    from .simpool import machine
    sim = machine(Sim, mem, regs, slot)
    sim.nxc_esx = ns.esx if getattr(ns, 'card', None) is not None else None

    class Tr:
        def read_port(s, registers, port):
            return ns.inp(port)

        def write_port(s, registers, port, value, *x):
            ns.out(port, value)
    z80n.install(sim, ns.nextreg, strict=False)
    sim.set_tracer(Tr())
    return sim


def _run(sim, stop, limit=4000000):
    """Run to stop(R). The game's frame wait (the HALT at 0xC57C, and no other) is stepped over, in both runs
    alike: the handler is an empty IM 2 one."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    esx = getattr(sim, 'nxc_esx', None)
    n = 0
    while not stop(R):
        if R[24] == 0x0008 and esx is not None and esx.__self__.nr.get(0x0A, 0) & 0x10:
            esx(sim)                                 # RST 8 with the automap on: the card's call
            continue
        if mem[R[24]] == 0x76:
            if R[24] != WAIT:
                return False                         # a HALT anywhere else would hang the machine
            R[24] = (R[24] + 1) % 65536
            continue
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


AY_PORTS = (0x243B, 0x253B, 0xFFFD, 0xBFFD)
PICTURE_REGS = set(range(0x34, 0x3A)) | {0x07, 0x40, 0x43, 0x44, 0x54, 0x55, 0x56, 0x57, 0x69, 0x0A, 0x8C, 0x50, 0x51}


def _held(patch, ns):
    """The hook's key of the picture the pack page says Layer 2 holds (0: none), or None in a build without it."""
    page = ns.pages.get(2 * PACK_BANK)
    if page is None or 'pk_held' not in patch.syms:
        return None
    at = patch.syms['pk_held'] - 0xE000
    return page[at] | page[at + 1] << 8


def _readable(patch, ns, key):
    """Can the picture for key come from the card as ns has it: the path written, the pack there, whole, its entry
    for key passing its CRC and its streams the codec's (nxb.l2_layout)? (Otherwise no picture: Layer 2 off.)"""
    page = ns.pages.get(2 * PACK_BANK)
    if page is None:
        return False
    at = patch.syms['nxb_path'] - 0xE000
    name = bytes(page[at:at + nxb.PATH_AREA]).split(b'\0', 1)[0].decode('latin-1')
    data = ns.card.get(name) if name and page[patch.syms['pk_on'] - 0xE000] else None
    if data is None or nxb.table_check(data) or nxb.crc(data[:508]) != nxb.header(data)['header_crc']:
        return False
    k = nxb.key(nxb.KIND_SCREEN, 0) if key == MENU_KEY else (
        nxb.key(nxb.KIND_PLACE, patch.tracks.index(key) + 1) if key in patch.tracks else None)
    e = nxb.entry(data, k) if k is not None else None
    if e is None:
        return False
    try:
        nxb.l2_layout(e)
    except ValueError:
        return False
    return True


def expected_sprites(peek):
    """What the four sprites must be after "draw all cars", from the game's own memory: None = hidden."""
    out = []
    for n in range(4):
        rec = CARS + 0x100 * n
        if n >= peek(NCARS) or peek(rec + 0x5F) >= IMAGES:
            out.append(None)
            continue
        livery = LIVERY[peek(rec + 0x3F) & 7]
        out.append((peek(rec + 0x08) + 32, peek(rec + 0x05) + 28,
                    IMAGES * livery + image_of(peek(rec + 0x0B), peek(rec + 0x0A)), livery))
    return out


def _lit(peek, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return True
    return peek(0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3) >> (7 - (x & 7)) & 1


def event(patch, kind, get, R, ns, alt, Sim, shadow, start=None):
    """One hook event: original and patched from the same state. -> (failures, car pixels checked).
    kind: 'draw' (0xC55A to its return), 'cls' (0xF9D0 to 0xF9D4), 'track' (0xD27B to 0xD27E), 'done' (0xC90D to
    the routine's return: unit tests only)."""
    f, sp0, npx = [], R[12], 0
    w = lambda a: get(a) | get(a + 1) << 8
    if kind in ('draw', 'done'):
        ret = w(sp0)
        stop = lambda r: r[24] == ret and r[12] == (sp0 + 2) % 65536
    elif kind == 'cls':
        stop = lambda r: r[24] == CLS_ON
    else:
        stop = lambda r: r[24] == TRACK_ON
    O, P = _overlays(patch, get, alt, ns, shadow)
    o, p = O(), P()
    so = _machine(Sim, o, list(R), NextState.__new__(NextState), 'o')
    ns.events = []
    speed, was = ns.nr.get(0x07, 0), [list(a) for a in ns.attr]
    held = _held(patch, ns)
    calls = len(getattr(ns, 'esx_log', []))
    sp_ = _machine(Sim, p, list(R), ns, 'p')
    if not _run(so, stop):
        return [('original did not return',)], 0
    if not _run(sp_, stop):
        return [('patched did not return', sp_.registers[24])], 0
    ro, rp = so.registers, sp_.registers
    diff = [i for i in CMP if ro[i] != rp[i]]
    if diff:
        f.append(('registers differ', diff, [ro[i] for i in diff], [rp[i] for i in diff]))
    if getattr(p, 'romw', []) != getattr(o, 'romw', []):
        f.append(('patched code wrote ROM', len(getattr(o, 'romw', [])), len(getattr(p, 'romw', []))))
    if getattr(p, 'sitew', False):
        f.append(('patched code wrote a patch site',))
    if any(m is not None for m in ns.mmu):
        f.append(('memory left paged', list(ns.mmu)))
        ns.mmu = [None] * 4
    if ns.nr.get(0x07, 0) != speed:
        f.append(('CPU speed not put back', ns.nr.get(0x07)))
    if ns.nr.get(0x0A, 0) & 0x10 or ns.nr.get(0x8C) != 0x80 or ns.nr.get(0x50) != 0xFF or ns.nr.get(0x51) != 0xFF:
        f.append(('the automap, the alternate ROM or slots 0 and 1 not put back',))
    if getattr(ns, 'esx_bad', None):
        f.append(('a card call not as the card test made it', ns.esx_bad[:2]))
        ns.esx_bad = []
    dead = range(ro[12] - 32, ro[12])               # below the final SP: dead stack (the hooks push 22 bytes at most)
    keys = set(o.ov) | set(p.ov)
    own = set(KEPT) | set(range(*ATTRS))
    md = [a for a in keys if a not in own and a not in dead and not PRINTER[0] <= a < PRINTER[1]
          and o[a] != (p.ov[a] if a in p.ov else get(a))]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in sorted(md)[:4]]))
    # The patched game never colours a cell: whatever it writes to an attribute is what the cell already held
    # (the routine putting back what it kept). A colour write left in would write the car's ink here.
    tinted = [a for a, v in p.ov.items() if ATTRS[0] <= a < ATTRS[1] and v != (shadow[a] if a in shadow else get(a))]
    if tinted and kind in ('draw', 'done'):
        f.append(('patched code changed an attribute', len(tinted), '%04X' % tinted[0]))
    for a, v in p.ov.items():                       # the patched game's own attributes and kept bytes, carried on
        if a in own:
            shadow[a] = v
    ports = [e for e in ns.events if e[0] in ('in', 'out')]
    if any(e[1] not in AY_PORTS for e in ports):
        f.append(('port access other than the Next registers and the sound chips',))
    if not patch.engine_sound and kind in ('draw', 'done') and ports:
        f.append(('port access with the engine option off',))
    peek = lambda a: o[a]
    if kind in ('draw', 'done'):
        if any(e[0] == 'nr' and not (0x34 <= e[1] <= 0x39 or e[1] == 0x08) for e in ns.events):
            f.append(('NEXTREG other than sprite attributes',))
        want = expected_sprites(peek)
        got = [ns.sprite(i) for i in range(4)]
        if got != want:
            f.append(('sprites are not on the cars', want, got))
        for i, s in enumerate(want):                # every attribute byte: no mirror, rotation or scale, 4-bit pattern
            if s is not None and ns.attr[i] != [s[0] & 255, s[1], s[3] << 4 | s[0] >> 8, 0xC0 | s[2] >> 1, 0x80 | (s[2] & 1) << 6]:
                f.append(('sprite attributes are not the plain 4-bit ones', i, list(ns.attr[i])))
        for n, s in enumerate(want):                # ... and the car the game drew is there, under its sprite
            if s is None or kind == 'done':         # ('done' alone: the cars are not drawn in it)
                continue
            image = s[2] % IMAGES
            for r, row in enumerate(patch.plain_rows[image]):
                for k in range(16):
                    if row >> (15 - k) & 1:
                        npx += 1
                        if not _lit(peek, s[0] - 32 + k, s[1] - 28 + r):
                            f.append(('the game\'s car is not where its sprite is', n))
                            break
                else:
                    continue
                break
        if any(ns.attr[i] != was[i] for i in range(4, 128)):
            f.append(('other sprites changed',))
        if patch.engine_sound:
            bad = [e for e in ns.events if e[0] == 'out' and e[1] == 0xFFFD and not (e[2] in (0xFF, 0xFE) or e[2] <= 10)]
            if bad:
                f.append(('sound chip register out of range', bad[:2]))
    else:
        odd = sorted({e[1] for e in ns.events if e[0] == 'nr'} - PICTURE_REGS)
        if odd:
            f.append(('NEXTREG the picture hooks have no business with', ['%02X' % r for r in odd]))
        if any(ns.sprite(i) for i in range(4)) and kind == 'cls':
            f.append(('sprite visible after the screen clear',))
        if kind == 'cls':
            loud = [(c, r) for c in (0xFF, 0xFE) for r in (8, 9, 10) if ns.ay[c].get(r, 0)]
            if loud:
                f.append(('sound left on after the screen clear', loud))
        if any(0x4000 <= a < 0x5B00 for a in p.ov):
            f.append(('patched code wrote the screen',))
        key = None
        if patch.with_backdrops:
            if kind == 'track':
                key = w(0xD4B9)
            elif w(sp0) != BEFORE_TRACK:
                key = MENU_KEY
        if key is None and len(getattr(ns, 'esx_log', [])) != calls:
            f.append(('the card read with no picture to show',))
        if key is None:
            if kind == 'cls' and ns.nr.get(0x69):
                f.append(('Layer 2 on after the clear before a track',))
        elif key in patch.pictures and _readable(patch, ns, key):
            data, pal = patch.pictures[key]
            loads = [i for i, e in enumerate(ns.events) if e[:2] == ('nr', 0x44)]
            if held == key:
                if len(ns.esx_log) != calls:
                    f.append(('the card read for a picture Layer 2 already held',))
                if loads:
                    f.append(('a picture Layer 2 already held was unpacked again',))
            elif not loads or ('nr', 0x69, 0) not in ns.events[:loads[0]]:
                f.append(('Layer 2 was not off while the picture was unpacked',))
            if ns.nr.get(0x69) != 0x80:
                f.append(('Layer 2 not on',))
            if ns.layer2() != data:
                f.append(('Layer 2 does not hold the picture', '%04X' % key))
            if bytes(ns.l2pal) != pal:
                f.append(('Layer 2 palette is not the picture\'s', '%04X' % key))
            if _held(patch, ns) != key:
                f.append(('the note of which picture Layer 2 holds is wrong',))
        elif ns.nr.get(0x69):
            f.append(('Layer 2 on with no picture for this',))
    return f, npx


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (original game); at every hook site run original and patched code from the same state and
    compare. Returns (Counter, examples[, states]); failure keys end in '!'."""
    import skoolkit.rzxplay as rzxplay
    from skoolkit.simulator import Simulator
    G, S = list.__getitem__, list.__setitem__
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    site_bytes = {a + k for a, old, new in patch.sites for k in range(len(new))}
    own = set(KEPT) | set(range(*ATTRS))
    printer = set(range(*PRINTER))
    colour = set(COLOUR_WRITES)
    st = {'frame': 0, 'on': False, 'draw': None, 'R': None}
    ns = NextState(patch)
    cnt = collections.Counter()
    watch = set(SITE_KIND) | set(INTERIORS) | colour | {DONE}
    states, shadow, readers = [], {}, collections.Counter()

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    class Mem(list):
        def __getitem__(s, a):
            if st['on'] and type(a) is int:
                if a in own:
                    pc = st['R'][24]
                    readers[pc] += 1
                    if not (pc in KEEPERS if a < ATTRS[1] else DRAW <= pc < DRAW_END):
                        fail('attributes or a car\'s kept bytes read by other code', ('%04X' % pc, '%04X' % a))
                elif a in printer and not PRINTER[0] <= st['R'][24] < PRINTER[1]:
                    fail('the game read the printer buffer', ('%04X' % st['R'][24],))
            return G(s, a)

        def __setitem__(s, a, v):
            if st['on'] and type(a) is int:
                if a in site_bytes:
                    fail('game wrote a patch site', ('%04X' % a,))
                elif a in own:
                    if st['draw'] is None:
                        shadow[a] = v               # written outside the draw routine: the patched game does the same
                elif a in printer:
                    fail('the game wrote the printer buffer', ('%04X' % st['R'][24],))
            S(s, a, v)

    class Sm(Simulator):
        def __init__(self, memory, registers=None, state_=None, config=None):
            super().__init__(Mem(memory), registers, state_, config)
            R, mem, ops = self.registers, self.memory, self.opcodes
            st['R'] = R
            st['mem'] = mem
            get = lambda a: G(mem, a)
            for a in own:
                shadow[a] = get(a)
            st['on'] = True

            def mk(fn):
                def g():
                    pc = R[24]
                    d = st['draw']
                    if d is not None and pc == d[0] and R[12] == d[1]:
                        st['draw'] = d = None
                    if pc in watch:
                        cnt[pc] += 1
                        kind = SITE_KIND.get(pc)
                        if kind:
                            if collect and c['collected ' + kind] < collect:
                                c['collected ' + kind] += 1
                                states.append((kind, list(R), bytes(G(mem, a) for a in range(65536)), dict(shadow)))
                            fl, npx = event(patch, kind, get, R, ns, alt, _rw(), shadow)
                            c[kind] += 1
                            c['car pixels checked under their sprites'] += npx
                            for k in fl:
                                fail('%s: %s' % (kind, k[0]), k[1:])
                            if kind == 'draw':
                                st['draw'] = (get(R[12]) | get(R[12] + 1) << 8, (R[12] + 2) % 65536)
                        elif pc in colour and d is None:
                            fail('a colour write ran outside the draw routine', ('%04X' % pc,))
                        elif pc == DONE:
                            if d is None:
                                # the routine's last loop, called on its own (the cars are placed, not drawn): the
                                # hook runs here too, and must leave the same state
                                fl, npx = event(patch, 'done', get, R, ns, alt, _rw(), shadow)
                                c['done'] += 1
                                for k in fl:
                                    fail('done: %s' % (k[0],), k[1:])
                                st['draw'] = (get(R[12]) | get(R[12] + 1) << 8, (R[12] + 2) % 65536)
                            elif collect and R[0] == 1 and c['collected done'] < collect:
                                c['collected done'] += 1
                                states.append(('done', list(R), bytes(G(mem, a) for a in range(65536)), dict(shadow)))
                    fn()
                return g
            for i in range(256):
                ops[i] = mk(ops[i])

    _nf = rzxplay.RZXTracer.next_frame

    def next_frame(self):
        st['frame'] += 1
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)
        return _nf(self)
    old = (rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator)
    rzxplay.RZXTracer.next_frame = next_frame
    rzxplay.Simulator = Sm
    rzxplay.CSimulator = None
    try:
        rzxplay.main(['--python', '--quiet', '--no-screen', '--fps', '0'] +
                     (['--stop', str(stop)] if stop else []) + [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = old
    # a site whose first instruction is one or two bytes: the original runs the rest of the three itself
    for site, sequel in ((DONE, 0xC90E), (CLS, 0xF9D2), (TRACK, 0xD27D)):
        if cnt[site] != cnt[sequel]:
            c['%04X reached other than from %04X!' % (sequel, site)] += 1
    if cnt[0xC911] != c['draw'] + c['done'] and not stop:
        c['the draw routine\'s RET reached %d times for %d calls!' % (cnt[0xC911], c['draw'])] += 1
    for a in (0xC90F, 0xC910, 0xF9D1, 0xD27C):
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    c['attribute cells and kept bytes where the patched game differs at the end'] = sum(
        1 for a in own if shadow[a] != G(st['mem'], a)) if 'mem' in st else 0
    c['readers of the kept bytes and attributes (addresses)'] = len(readers)
    c['frames'] = st['frame']
    if not c['draw']:
        c['the recording reached no car draw: nothing was verified!'] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


_SIM = []


def _rw():
    if not _SIM:
        from .sk import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


def variant(patch, sound=None, backdrops=None):
    """The same applied patch with an option changed: what the other builds of the .nxc hold."""
    import copy
    q = copy.copy(patch)
    if sound is not None:
        q.engine_sound = bool(sound)
        code = bytearray(q.rom_code)
        code[q.syms['engines'] - ROM_ORG] = int(q.engine_sound)
        q.rom_code = bytes(code)
        page = bytearray(q.page)
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        q.page = bytes(page)
    if backdrops is False:
        q.with_backdrops, q.pictures, q.menu_picture, q.pack = False, {}, None, None
        q.sites = [x for x in q.sites if x[0] != TRACK]
        q.extra_banks = dict(q.extra_banks)
        q.extra_banks[PACK_BANK] = q.pack_page(on=False) + bytes(8192)
    return q


def negative_patches(patch):
    """Broken copies, each of which a different check must catch: the sprite one pixel off its car; a colour
    write left in the game (the car tints its cell again)."""
    import copy
    tint = copy.copy(patch)
    tint.sites = [x for x in patch.sites if x[0] != COLOUR_WRITES[0]]
    return [negative_patch(patch), tint]


def setup_check(patch, R):
    """Run the setup stub as the loader does and look at what it leaves: the patterns, the palettes, Layer 2."""
    f, ns = [], NextState(patch)
    ns.nr, ns.l2pal = {0x0A: 0, 0x8C: 0, 0x50: 0xFF, 0x51: 0xFF, **GAME_PAGES}, bytearray(512)
    base = bytearray(65536)
    base[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    base[0xCFF0], base[0xCFF1] = 0xF0, 0xFF
    O, P = _overlays(patch, base.__getitem__, _alt(patch), ns, {})
    r = list(R)
    r[24], r[12] = 0xD000, 0xCFF0
    sim = _machine(_rw(), P(), r, ns, 'p')
    if not _run(sim, lambda x: x[24] == 0xFFF0):
        return [('setup did not return',)]
    if bytes(ns.uploaded) != patch.pats:
        f.append(('setup did not upload the car patterns', len(ns.uploaded)))
    pal, which, at = {0x00: {}, 0x10: {}, 0x20: {}}, 0, 0
    for e in ns.events:
        if e[0] != 'nr':
            continue
        if e[1] == 0x43:
            which = e[2]
        elif e[1] == 0x40:
            at = 2 * e[2]
        elif e[1] == 0x44:
            pal.setdefault(which, {})[at] = e[2]
            at += 1
        elif e[1] == 0x41:
            pal.setdefault(which, {})[at] = e[2]
            at += 2
    if bytes(pal[0x20].get(i, 0) for i in range(len(patch.sprite_palette))) != patch.sprite_palette:
        f.append(('setup did not load the sprite palette',))
    if pal[0x00].get(32) != 0xE3 or pal[0x00].get(48) != 0xE3:
        f.append(('black paper is not the see-through colour',))
    if ns.esx_bad:
        f.append(('setup made a card call not as the card test made it', ns.esx_bad[:2]))
    if ns.nr.get(0x0A, 0) & 0x10 or ns.nr.get(0x8C) != 0:
        f.append(('setup left the automap on or the alternate ROM changed',))
    menu = patch.pictures.get(MENU_KEY) if patch.with_backdrops and _readable(patch, ns, MENU_KEY) else None
    if menu:
        if bytes(pal[0x10].get(i, 0) for i in range(512)) != menu[1]:
            f.append(('setup did not load the menu picture\'s palette',))
        if ns.nr.get(0x69) != 0x80:
            f.append(('setup did not turn Layer 2 on for the menu',))
        if ns.layer2() != menu[0]:
            f.append(('Layer 2 does not start with the menu picture',))
        if _held(patch, ns) != MENU_KEY:
            f.append(('the note of which picture Layer 2 holds is wrong after setup',))
    elif ns.nr.get(0x69):
        f.append(('setup turned Layer 2 on in a build without pictures',))
    if any(ns.sprite(i) for i in range(128)):
        f.append(('setup left a sprite showing',))
    if ns.nr.get(0x15) != 0x09 or ns.nr.get(0x70) != 0x10 or ns.nr.get(0x12) != L2_BANK:
        f.append(('layer order, Layer 2 mode or its bank not set',))
    return f


def negative_patch(patch):
    """Broken copy: every sprite one pixel right of its car (the sprite check must fail)."""
    import copy
    q = copy.copy(patch)
    code = bytearray(q.rom_code)
    at = code.index(bytes.fromhex('2e087ec620'))      # ld l,0x08 / ld a,(hl) / add a,32
    code[at + 4] = 33
    q.rom_code = bytes(code)
    page = bytearray(q.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def wrapped_pack(patch, n):
    """patch's pack with circuit n's entry swapped for one nxb.build will not make (a hand-made pack or another tool's):
    its ten stream lengths each within the reader's two-page window but adding up past 64K, the entry as long as that
    sum is in 16 bits (so a 16-bit total agrees) and its CRC good."""
    import struct
    entries = {k: patch.pack[off:off + length] for k, off, length, _ in nxb.table(patch.pack)}
    k = nxb.key(nxb.KIND_PLACE, n)
    size = (nxb.L2_HEAD + 10 * 8000) % 65536                # 14,996: the ninth stream's end wraps
    entry = entries[k][:512] + struct.pack('<10H', *[8000] * 10) + entries[k][nxb.L2_HEAD:]
    entries[k] = entry[:size].ljust(size, b'\0')
    return nxb.write(None, PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, nxb.L2_320, entries)


def wrap_negative(patch):
    """Broken copy: the Layer 2 check lets lengths that add up past 64K through (its RET C a NOP; before 2026-12-16
    it passed them at once, the rest unchecked)."""
    import copy
    q = copy.copy(patch)
    page = bytearray(q.extra_banks[PACK_BANK])
    fixed = bytes.fromhex('E119D8DD23DD2310')                # pop hl / add hl,de / ret c / inc ix / inc ix / djnz
    if page.count(fixed) != 1:
        raise ValueError('the Layer 2 check\'s RET C is not in the reader page once')
    page[page.index(fixed) + 2] = 0x00
    q.extra_banks = dict(q.extra_banks)
    q.extra_banks[PACK_BANK] = bytes(page)
    return q


def unit_tests(patch, states, neg=None):
    """states from verify(collect=n): (kind, registers, 64K memory, the patched game's attributes and kept bytes). Cases the recording does not reach: every
    image and livery, one to four cars, hidden cars, the screen's edges; every picture; the text screens;
    interrupts off; the builds with an option off. neg: a broken patch that must FAIL."""
    c = collections.Counter()
    Sim = _rw()

    class Memory(bytearray):
        shadow = None                                # the patched game's attributes and kept bytes at that moment

    def one(pt, kind, R, mem, attrs=None):
        ns = NextState(pt)
        if attrs:
            ns.attr = [list(a) for a in attrs]
        return event(pt, kind, mem.__getitem__, R, ns, _alt(pt), Sim, dict(getattr(mem, 'shadow', None) or {}))

    def note(name, fl):
        if fl:
            c[name + ' FAILED!'] += 1
            c['%s: %s' % (name, fl[0][0])] += 1
        else:
            c[name + ' ok'] += 1

    by = collections.defaultdict(list)
    for kind, R, mem, shadow in states:
        by[kind].append((R, Memory(mem)))
        by[kind][-1][1].shadow = shadow
    for kind in ('draw', 'done', 'cls', 'track'):
        if not by[kind]:
            c['no %s state collected!' % kind] += 1

    # the claims the R exception and the overlay rest on
    if states:
        mem = by[states[0][0]][0][1]
        if any(mem[a] == 0xED and mem[a + 1] in (0x5F, 0x57) for a in range(0x5B00, 0xFFFF)):
            c['the game holds an LD A,R or LD A,I: R must be preserved!'] += 1
        else:
            c['no LD A,R or LD A,I in the game ok'] += 1
    for livery in range(LIVERIES):
        for image in range(IMAGES):
            pat = patch.pats[(livery * IMAGES + image) * 128:][:128]
            bare = [(k, r) for r, row in enumerate(patch.plain_rows[image]) for k in range(16)
                    if row >> (15 - k) & 1 and not (pat[(r + 4) * 8 + k // 2] >> (0 if k & 1 else 4)) & 15]
            if bare:
                c['painted car leaves the game\'s car showing (livery %d image %d)!' % (livery, image)] += 1
            else:
                c['painted car covers the game\'s car ok'] += 1

    quiet = variant(patch, sound=False)
    base = variant(quiet, backdrops=False)
    loud_base = variant(patch, backdrops=False)
    for R, mem in by['draw']:
        note('draw, engine option off', one(quiet, 'draw', R, mem)[0])
        note('draw, no pictures', one(loud_base, 'draw', R, mem)[0])
        for bad in (neg if isinstance(neg, (list, tuple)) else [neg] if neg else []):
            fl = one(bad, 'draw', R, mem)[0]
            c['negative control detected' if fl else 'negative control NOT DETECTED!'] += 1

    # the hook alone, on car records set by hand (the screen is not redrawn, so no pixel check: plain_rows off)
    for R, mem in by['done'][:2]:
        for cars in (1, 2, 3, 4):
            for heading in range(0, 24):
                for half in (0, 0x80):
                    for x, y in ((0, 0), (120, 90), (240, 184), (255, 100)):
                        m = bytearray(mem)
                        m[NCARS] = cars
                        for n in range(4):
                            rec = CARS + 0x100 * n
                            m[rec + 0x08], m[rec + 0x05] = (x + 7 * n) & 255, (y + 3 * n) & 255
                            m[rec + 0x0B], m[rec + 0x0A] = (heading + n) % 24, half
                            m[rec + 0x3F] = 4 + (n + heading) % 4
                            m[rec + 0x5F] = 0x1C if (heading + n) % 7 == 0 else 0
                            m[rec + 0x01], m[rec + 0x10] = (37 * heading + 11 * n) & 255, 0xC0 if n == heading % 4 else 0
                        note('hook on set cars', one(patch, 'done', R, m)[0])
                        note('hook on set cars, engine option off', one(quiet, 'done', R, m)[0])

    for name, pt in (('setup', patch), ('setup, no pictures', base)):
        if states:
            note(name, setup_check(pt, states[0][1]))

    # every picture, a track with none, and the same one twice (the second is not unpacked again)
    for R, mem in by['track'][:1]:
        ns = NextState(patch)
        for key in list(patch.pictures) + [0x1234] + list(patch.pictures)[:1] * 2:
            if key == MENU_KEY:
                continue
            m = bytearray(mem)
            m[0xD4B9], m[0xD4BA] = key & 255, key >> 8
            if key == 0x1234:
                ns.nr[0x69] = 0                      # the clear before a track has turned Layer 2 off
            fl = event(patch, 'track', m.__getitem__, R, ns, _alt(patch), Sim, {})[0]
            note('track picture', fl)
        note('track, no pictures', one(base, 'track', R, mem)[0])
        # a circuit's entry whose stream lengths wrap past 64K (CRC good): refused, the game's own scenery; a reader
        # that lets the wrap through must fail here
        if patch.with_backdrops:
            circuit = next(k for k in patch.pictures if k != MENU_KEY)
            where = patch.pack_path or NextState.TEST_PATH
            card = {where: wrapped_pack(patch, patch.tracks.index(circuit) + 1)}
            m = bytearray(mem)
            m[0xD4B9], m[0xD4BA] = circuit & 255, circuit >> 8
            for pt in (patch, wrap_negative(patch)):
                ns = NextState(pt, card=card, path=where)
                ns.nr[0x69] = 0                          # the clear before a track has turned Layer 2 off
                try:
                    fl = event(pt, 'track', m.__getitem__, R, ns, _alt(pt), Sim, {})[0]
                except Exception as e:                   # the broken reader may run the simulator off its rails
                    fl = [('simulator stopped', repr(e)[:80])]
                if pt is patch:
                    note('track picture, stream lengths past 64K: refused', fl)
                else:
                    c['negative control detected' if fl else 'negative control NOT DETECTED!'] += 1

    # the clears: before a track, and a text screen (any other caller), interrupts on and off
    for R, mem in by['cls'][:1]:
        for ret in (BEFORE_TRACK, 0xBE24, 0xC010):
            for iff in (0, 1):
                m, r = bytearray(mem), list(R)
                m[r[12]], m[r[12] + 1] = ret & 255, ret >> 8
                r[26] = iff
                attrs = [[0, 0, 0, 0x80, 0] for _ in range(128)]
                note('clear', one(patch, 'cls', r, m, attrs)[0])
                note('clear, no pictures', one(base, 'cls', r, m, attrs)[0])
        # a text screen after a race: Layer 2 holds a circuit's picture, the menu's must come back
        circuit = next(k for k in patch.pictures if k != MENU_KEY)
        ns = NextState(patch)
        m, r = bytearray(mem), list(R)
        m[0xD4B9], m[0xD4BA] = circuit & 255, circuit >> 8
        for track_R, track_mem in by['track'][:1]:
            tm = bytearray(track_mem)
            tm[0xD4B9], tm[0xD4BA] = circuit & 255, circuit >> 8
            note('race then text screen', event(patch, 'track', tm.__getitem__, track_R, ns, _alt(patch), Sim, {})[0])
        m[r[12]], m[r[12] + 1] = 0x24, 0xBE
        note('race then text screen', event(patch, 'cls', m.__getitem__, r, ns, _alt(patch), Sim, {})[0])
    return c


def auto(a, z80, name, out, say):
    import hashlib
    from . import z80tonex as zt, rzx as RZ
    from .nextboot import check
    for option, value in (('publisher', 'Firebird, 1988'), ('fix_label', 'Colour')):
        if not getattr(a, option, None):               # only what is unset: an override on the command line stays
            setattr(a, option, value)
    say('Game      : %s' % name)
    say('Engine    : stock_car_3d (3D Stock Car Championship: sprites over the game\'s cars, painted circuits, engines)')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s  (tail 0x%04X = printer buffer, never touched in the reference RZX)' % (
        os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], TAIL_ADDR))
    ok = not bad
    given = os.environ.get('NEXCLASH_ASSETS_FROM')
    if given:
        say('Assets    : %d read back from the recipe\'s export in %s: every build and the pack made from them' % (
            import_recipe(given), given))
    # A test build for a loader that does not write the pack's path yet: the path written into every build.
    pack_path = getattr(a, 'pack_path', None) or os.environ.get('NEXCLASH_PACK_PATH') or None
    a.pack_path = pack_path

    def build(suffix, label, sound, backdrops, painted):
        nonlocal ok
        patch = StockCar3dPatch(sound=sound, backdrops=backdrops, painted=painted, pack_path=pack_path)
        path = os.path.join(out, name + suffix)
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
        wrong = check(path, z80, patch, (conv[1], conv[1] + len(conv[2])))
        data = bytearray(open(path, 'rb').read())
        if any(data[18 + b] for b in range(48, 112)) and not data[8]:
            data[8] = 1                              # "needs 2MB": the converter writes 0 whatever the banks
            open(path, 'wb').write(data)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5(path),
                                         'OK' if not wrong else 'MISMATCH %s' % str(wrong[:3])[:200]))
        ok = ok and not wrong
        return patch, path

    # The base keeps the game's look: its own car shapes in its own colours, as sprites. Each option is one change,
    # a toggle: Enhanced colours (the painted cars), Engines, Painted scenery (the circuits' and the menu's pictures, read
    # from the picture pack beside the patch). Every build lists the same banks, all of them in a 1MB Next's memory.
    base, spr = build('_sprites.nex', 'Sprites', False, False, False)
    _, painted = build('_painted.nex', 'Painted', False, False, True)
    _, engines = build('_engines.nex', 'Engines', True, False, False)
    scenery_patch, scenery = build('_scenery.nex', 'Scenery', False, True, False)
    patch, _ = build('_everything.nex', 'Everything', True, True, True)
    pack_file = os.path.join(out, name + '.nxb')
    with open(pack_file, 'wb') as f:
        f.write(patch.pack)
    say('Pack      : %s  %d bytes, %d pictures, SHA-256 %s  (%s, fits %s)' % (
        os.path.basename(pack_file), len(patch.pack), len(patch.pack_made), hashlib.sha256(patch.pack).hexdigest(),
        nxb.L2_320, PACK_FITS))
    if getattr(a, 'pack_path', None):
        say('            path written into every build: %s' % a.pack_path)
    name_of = os.path.basename
    json.dump({'default': name_of(spr), 'loading': None, 'plain': name_of(plain),
               'toggles': {'Enhanced colours': {'logic': False, 'default': name_of(painted), 'loading': None,
                                                'what': 'The four cars painted, each in its own livery'},
                           'Engines': {'logic': False, 'default': name_of(engines), 'loading': None,
                                       'what': 'An engine note for every car, crash and skid noise'},
                           PACK_TOGGLE: {'logic': False, 'default': name_of(scenery), 'loading': None,
                                         'what': 'A painted picture for each of the 25 circuits and the menu, read from '
                                                 'the .nxb beside the patch'}},
               'other': [name_of(pack_file)]},
              open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    a.nxc_no_cap = True                              # three toggles, any of them on together (OPR1 with no rule)
    a.nxc_pack = nxb.declare(patch.pack, patch.pack_made, PACK_TOGGLE, PACK_BANK, path=pack_path,
                             rebuild='python nexclash.py auto <game>.z80 --rzx <game>.rzx writes <game>.nxb beside the '
                                     '.nxc (the toolkit\'s assets for this game, docs/records/3d_stock_car_championship.json)')
    states = []
    for r in list(a.rzx or []):
        from skoolkit.rzxplay import parse_rzx
        from skoolkit.snapshot import Snapshot as SS
        nsnap = sum(1 for b in parse_rzx(r) if isinstance(b.obj, SS))
        if nsnap > 1:
            s2 = os.path.join(out, os.path.splitext(os.path.basename(r))[0] + '_stripped.rzx')
            RZ.strip(r, s2)
            say('RZX       : %s had %d autosave snapshots -> %s' % (os.path.basename(r), nsnap - 1, os.path.basename(s2)))
            r = s2
        for label, pt in (('every option', patch), ('base', base)):
            c, ex, st = verify(pt, r, stop=getattr(a, 'quick', None), collect=3)
            if pt is patch:
                states += st
            fails = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fails
            say('Verify    : %s (%s)  %d frames, draws %d, clears %d, tracks %d, %d car pixels under their sprites -> %s' % (
                os.path.basename(r), label, c['frames'], c['draw'], c['cls'], c['track'],
                c['car pixels checked under their sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:200]))
    if list(a.rzx or []) and not states:
        say('Unit      : no machine state was collected from the recordings -> FAIL')
        ok = False
    if states:
        u = unit_tests(patch, states, negative_patches(patch))
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        good = sum(v for k, v in u.items() if k.endswith(' ok'))
        say('Unit      : %d cases ok, negative control %d/%d -> %s' % (
            good, u['negative control detected'], u['negative control detected'] + u['negative control NOT DETECTED!'],
            'PASS' if not uf else 'FAIL %s' % uf))
        for k, v in sorted(u.items()):
            if not k.endswith('!'):
                say('            %s: %d' % (k, v))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


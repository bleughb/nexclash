"""3D Stock Car Championship: the ingredients adapter for tools/export_ingredients.py.

The painted cars: each of the game's 28 car images painted in four liveries (one for each car colour the game gives), a
16 x 16 cell with the game's 16 x 8 image in its rows 4 to 11 (reference assets cars.png and cars_layout.json). Each
becomes a figure whose frame-shape hash is the game's own image, read from the player's file by the engine's own
reader, and each livery's colours a palette. The figures and palettes are checked against the build: turned back into
sprite patterns and colours, they equal what the engine's painted_cars() makes from the reference sheet."""
import json
import os

LIVERY_ASSET, PALETTE_ASSET = 'cars-painted', 'cars-painted-palette'


def export(ctx):
    from PIL import Image
    from nexclash import stock_car_3d as sc
    lay = json.load(open(ctx.asset('cars_layout.json'), encoding='utf-8'))
    sheet = Image.open(ctx.asset('cars.png')).convert('RGB')
    clear = tuple(lay['transparent'])
    at = {(c['car'], c['image']): (c['x'], c['y']) for c in lay['cells']}
    top = lay['original_offset'][1]                           # the game's image sits in rows top .. top + 7 of a cell
    pack, made_pats, made_pal = ctx.pack, bytearray(), bytearray()
    figures, palettes = [], []
    for car in range(1, sc.LIVERIES + 1):
        info = lay['cars'][car - 1]
        livery = info['name'].split('/')[0].strip().lower()
        colours = [tuple(c) for c in info['colours']]
        pid = 'cars.%s' % livery
        pack.palette(pid, 'Enhanced colours: car %d, the %s livery (index 0 is see-through)' % (car, livery),
                     [(0, 0, 0)] + colours, ctx.source(PALETTE_ASSET), transparent_index=0,
                     notes='The painted car\'s own colours as the published build loads them for a %s car.' % livery)
        palettes.append(pid)
        n9 = pack.doc['palettes'][pid]['next_9bit'][1:]
        nine = {c: i + 1 for i, c in enumerate(colours)}
        # the build's palette for the car: slot 0 (see-through), then its colours, two bytes each, padded to 16
        made_pal += bytes(2) + b''.join(bytes([(v >> 6 & 7) << 5 | (v >> 3 & 7) << 2 | (v & 7) >> 1, v & 1])
                                        for v in n9) + bytes(2 * (15 - len(colours)))
        for image in range(sc.IMAGES):
            x0, y0 = at[(car, image)]
            cell = [[sheet.getpixel((x0 + x, y0 + y)) for x in range(16)] for y in range(16)]
            rows = sc.image_rows(ctx.peek, image)
            aid = 'figure.car-%s.%02d' % (livery, image + 1)
            pack.figure(aid, 'Car %d (%s livery), image %d of %d, painted (Enhanced colours); the game\'s 16 x %d '
                        'image is the painting\'s rows %d to %d, counted from 0' % (
                            car, livery, image + 1, sc.IMAGES, sc.ROWS, top, top + sc.ROWS - 1),
                        [[(0, 0, 0, 0) if p == clear else p + (255,) for p in row] for row in cell],
                        (16, sc.ROWS, lambda x, y, rows=rows: rows[y] >> (15 - x) & 1), ctx.source(LIVERY_ASSET))
            figures.append(aid)
            for row in cell:
                idx = [0 if p == clear else nine[p] for p in row]
                made_pats += bytes(idx[k] << 4 | idx[k + 1] for k in range(0, 16, 2))
    pats, pal = _build_cars(ctx, sc)
    ok = bytes(made_pats) == pats and bytes(made_pal) == pal
    if not ok:
        raise ValueError('the exported cars do not give back the build\'s painted patterns and palette')
    shapes = {pack.doc['art'][a]['tiers']['zx-1x']['source_graphics']['frame_sha256'] for a in figures}
    pack.credit('Jon Attree', 'art', figures + palettes)
    return {'checks': ['%d painted cars (%d liveries x %d images, %d distinct frame shapes from the game file) and %d '
                       'palettes give back the build\'s painted sprite patterns and palette byte for byte'
                       % (len(figures), sc.LIVERIES, sc.IMAGES, len(shapes), len(palettes))],
            'left_out': ['the 25 circuit pictures and the menu picture: 320 x 256 Layer 2 paintings, a size no 0.3 art '
                         'tier holds (zx-1x is the 256 x 192 grid)',
                         'the plain cars and their palette: the game\'s own shapes and inks, nothing painted',
                         'the engine note table (Engines): a tone table, not AY register frames',
                         'the loading screen: the game\'s own']}


def _build_cars(ctx, sc):
    """The engine's own painted_cars() from the same reference folder (its staged-input path)."""
    old = os.environ.get('NEXCLASH_INPUT_ROOT')
    os.environ['NEXCLASH_INPUT_ROOT'] = os.path.dirname(os.path.dirname(ctx.asset('cars.png')))
    try:
        return sc.painted_cars()
    finally:
        if old is None:
            os.environ.pop('NEXCLASH_INPUT_ROOT', None)
        else:
            os.environ['NEXCLASH_INPUT_ROOT'] = old

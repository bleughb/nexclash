"""Apply edited score and initials sheets to a private Gauntlet colour map."""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexclash.gauntlet_art import pixels as picture_pixels  # noqa: E402


def apply_sheets(colour_map, layouts):
    cells = {(bits, attr): pixels for bits, attr, pixels in colour_map['cells']}
    changes = {}
    for path in layouts:
        layout = json.loads(path.read_text())
        if layout.get('format') != 'gauntlet-glyphs-1':
            raise ValueError('expected a score or name-entry layout in ' + str(path))
        rgb = {tuple(row['rgb']): row['symbol'] for row in layout['palette']}
        with Image.open(path.parent / layout['sheet']) as opened:
            image = opened.convert('RGB')
        top = layout['image_y']
        if image.size != (256, 192 + top):
            raise ValueError('sheet dimensions changed: ' + str(path))
        for cell in layout['cells']:
            x, y = cell['xy']
            tile = image.crop((x, top + y, x + 8, top + y + 8))
            baseline = cell['pixels']
            old = {row['symbol']: tuple(row['rgb']) for row in layout['palette']}
            pixels = []
            for colour, original in zip(picture_pixels(tile), baseline):
                if colour == old[original]:
                    pixels.append(original)
                elif colour in rgb:
                    pixels.append(rgb[colour])
                else:
                    raise ValueError('use a swatch colour at %s in %s' % ((x, y), path))
            painted = ''.join(pixels)
            if painted == baseline:
                continue
            key = cell['bits'], cell['attribute']
            if changes.setdefault(key, painted) != painted:
                raise ValueError('different edits to the same glyph in ' + str(path))
    cells.update(changes)
    return dict(colour_map, cells=[[b, a, pixels] for (b, a), pixels in cells.items()]), len(changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('layouts', nargs='+', type=Path)
    args = parser.parse_args()
    result, count = apply_sheets(json.loads(args.source.read_text()), args.layouts)
    args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print(f'{count} edited glyphs written to {args.output}')

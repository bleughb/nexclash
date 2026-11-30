"""Read the retail Space Harrier painting and compile its cropped graphics into 4bpp."""

from collections import defaultdict
from hashlib import md5, sha256
import json
from pathlib import Path

from PIL import Image

from . import coloursheet as sheet
from .master_palette import MASTER_RGB888

RETAIL = "016f0165b184de742cd25977efa06bfe"
LAYOUT = "8b2a3221e8846ee65c6658b60149dfef1d5bd2fa3f6390377ce5bc5c077dd180"
BASELINE = "29f0681b6129dc42ea5999f9c9a40b62d5187f1b03b2db329cad85ccd8dba1ff"
PROFILE = Path(__file__).resolve().parents[1] / "docs/profiles/space_harrier_paint.json"


def _native_surface(image, baseline, composites, swatches):
    """Recover the front part's pen where a joined view shows a lower part."""
    singles = {
        c["native_parts"][0]["graphic"]: c
        for c in composites
        if len(c["native_parts"]) == 1
    }
    surface = image.copy()
    for comp in composites:
        if len(comp["native_parts"]) == 1:
            continue
        # The layout names the original frontmost part at each position.
        # Its erased pen can expose another part's colour on a flattened PNG.
        # Keep independent brush marks everywhere else in the joined view.
        visible = {}
        exposed = set()
        for part in comp["native_parts"]:
            source = singles[part["graphic"]]
            ox, oy = part["offset"]
            for y in range(source["h"]):
                for x in range(source["w"]):
                    pos = source["x"] + x, source["y"] + y
                    original = baseline.getpixel(pos)
                    if original == sheet.TRANSP_RGB:
                        continue
                    colour = image.getpixel(pos)
                    if original == (0, 0, 0) or colour not in swatches:
                        colour = original
                    dest = comp["x"] + ox + x, comp["y"] + oy + y
                    if colour == sheet.TRANSP_RGB:
                        if dest in visible:
                            exposed.add(dest)
                    else:
                        visible[dest] = colour
                        exposed.discard(dest)
        for pos in exposed:
            if image.getpixel(pos) == visible[pos]:
                surface.putpixel(pos, sheet.TRANSP_RGB)
    return surface


def import_sheet(game, layout, baseline, painted, *, prior=None):
    """Return a compact build profile and every refused location, in sheet coordinates.

    A shared texel has one runtime value. Without a previous painting, conflicting
    edits fail. With one, retain its agreed colour at disputed texels for review.
    """
    if (
        md5(game.read_bytes()).hexdigest() != RETAIL
        or sha256(layout.read_bytes()).hexdigest() != LAYOUT
    ):
        raise ValueError(
            "The snapshot and original layout must match the retail edition"
        )
    lay = json.loads(layout.read_bytes())
    base = Image.open(baseline).convert("RGB")
    image = Image.open(painted)
    if image.convert("RGBA").getchannel("A").getextrema() != (255, 255):
        raise ValueError("Use the sheet grey for transparency")
    image = image.convert("RGB")
    if sha256(base.tobytes()).hexdigest() != BASELINE or image.size != base.size:
        raise ValueError(
            "Unpainted baseline or painting dimensions differ from the retail layout"
        )
    previous = Image.open(prior).convert("RGB") if prior else None
    if previous and previous.size != base.size:
        raise ValueError("Previous painting has different dimensions")
    # 0 is transparent. 1..256 are master bytes plus one, including opaque black.
    swatches = {MASTER_RGB888[v]: v + 1 for v in lay["next_master_bytes"][1:]}
    swatches[sheet.TRANSP_RGB] = 0
    surface = _native_surface(image, base, lay["composites"], swatches)
    if previous:
        previous = _native_surface(previous, base, lay["composites"], swatches)
    views = defaultdict(list)
    sprites = {}
    refused = []
    owned = bytearray(base.width * base.height)
    for comp in lay["composites"]:
        x, y = comp["x"], comp["y"]
        (part,) = comp["parts"]
        # On black-ink stages the entire energy ring uses the ink bit.
        # It has no separate outline. Keep its native holes and silhouette.
        shot_ring = comp["counterpart"] == "Harrier shot / black ring"
        if len(comp["native_parts"]) == 1:
            uid = comp["native_parts"][0]["graphic"]
            size = comp["w"] * comp["h"]
            sprites[uid] = comp["w"], comp["h"], [0] * size, [0] * size
        for dx, dy, ki, bit, code, default in zip(*[iter(part["pixels"])] * 6):
            pos = x + dx, y + dy
            owned[pos[1] * base.width + pos[0]] = 1
            old, new = base.getpixel(pos), surface.getpixel(pos)
            locked = old == (0, 0, 0) and new != old and (
                not shot_ring or new == sheet.TRANSP_RGB
            )
            if not code or locked or new not in swatches:
                if new != old:
                    reason = (
                        "hole"
                        if not code
                        else "black line"
                        if locked
                        else "off swatch"
                    )
                    refused.append([*pos, comp["counterpart"], reason, list(new)])
                new = old
            if code:
                key, row, col = part["keys"][ki].split("/")
                views[key, int(row, 16), int(col, 16) * 8 + bit].append(
                    (pos, swatches[new], comp["counterpart"], swatches[old])
                )
    for i, (old, new) in enumerate(zip(base.getdata(), image.getdata())):
        if not owned[i] and old != new:
            refused.append(
                [i % base.width, i // base.width, "sheet", "outside graphic", list(new)]
            )
    for (uid, row, col), copies in views.items():
        defaults = {d for pos, v, name, d in copies}
        if len(defaults) != 1:
            raise ValueError(f"Inconsistent baseline for {uid} at ({col}, {row})")
        (default,) = defaults
        values = {v for pos, v, name, d in copies if v != d} or {default}
        if len(values) > 1:
            if not previous:
                raise ValueError(
                    f"Conflicting paint for {uid} at ({col}, {row}): {copies}"
                )
            old = {swatches[previous.getpixel(pos)] for pos, v, name, d in copies}
            if len(old) != 1:
                raise ValueError(
                    f"Previous painting also disagrees for {uid} at ({col}, {row})"
                )
            (value,) = old
            for pos, v, name, d in copies:
                if v != value:
                    refused.append(
                        [
                            *pos,
                            name,
                            "conflicting shared pixel",
                            list(image.getpixel(pos)),
                        ]
                    )
        else:
            (value,) = values
        w, h, pixels, defaults = sprites[uid]
        defaults[row * w + col] = default
        pixels[row * w + col] = value
    # Store paint runs only. Native shape, opacity and unpainted texels come
    # from the game supplied at build time.
    graphics = {}
    for uid, (w, h, pixels, defaults) in sorted(sprites.items()):
        colours = sorted(set(pixels) - {0})
        alphabet = {value: i for i, value in enumerate([0] + colours)}
        runs = []
        i = 0
        while i < len(pixels):
            if defaults[i] == pixels[i]:
                i += 1
                continue
            start = i
            while i < len(pixels) and defaults[i] != pixels[i]:
                i += 1
            runs.append([start, bytes(alphabet[v] for v in pixels[start:i]).hex()])
        graphics[uid] = dict(colours=[v - 1 for v in colours], runs=runs)
    aliases = {}
    for r in lay["space_harrier"]["atlas_aliases"]:
        key = ",".join(
            str(r[k])
            for k in ("plot_pc", "plot_source", "height", "parameter", "raw_sha256")
        )
        group = aliases.setdefault(key, {})
        group.setdefault(r["selection"], set()).add(r["graphic"])
    aliases = {
        k: {s: sorted(ids) for s, ids in v.items()} for k, v in sorted(aliases.items())
    }
    return dict(
        retail=RETAIL,
        layout=LAYOUT,
        painting=sha256(painted.read_bytes()).hexdigest(),
        graphics=graphics,
        aliases=aliases,
    ), sorted(refused, key=lambda r: (r[1], r[0]))


def compile_paint(lookup, poses, native_patterns, profile):
    """Translate validated retail lookups into newly interned pose and tile indices."""
    if profile["retail"] != RETAIL or profile["layout"] != LAYOUT:
        raise ValueError("Space Harrier paint profile identity mismatch")
    graphics = profile["graphics"]
    palettes = []
    assignment = {}
    for uid, art in sorted(
        graphics.items(), key=lambda item: (-len(item[1]["colours"]), item[0])
    ):
        colors = set(art["colours"])
        if len(colors) > 15 or any(
            type(c) is not int or not 0 <= c <= 255 for c in colors
        ):
            raise ValueError(f"Invalid 4bpp master palette for {uid}")
        options = [
            (len(colors - bank), i)
            for i, bank in enumerate(palettes)
            if len(colors | bank) <= 15
        ]
        if options:
            bank = min(options)[1]
        else:
            bank = len(palettes)
            palettes.append(set())
        palettes[bank].update(colors)
        assignment[uid] = bank
    if len(palettes) > 12:
        raise ValueError("Actor colours exceed the 12 available palette banks")
    banks = [[0] + sorted(b) for b in palettes]
    native = sorted(native_patterns, key=native_patterns.__getitem__)
    shapes = sorted(poses, key=poses.__getitem__)
    textures = {}
    appearances = {}
    patterns = {}
    descriptors = {}
    compiled = {}

    def paint(uid, pose):
        if (uid, pose) in textures:
            return textures[uid, pose]
        art = graphics[uid]
        bank = assignment[uid]
        shape = shapes[pose]
        opaque = {}
        for tx, ty, tile in shape:
            for n, byte in enumerate(native[tile]):
                for half, code in enumerate((byte >> 4, byte & 15)):
                    if code:
                        opaque[tx + 2 * (n % 8) + half, ty + n // 8] = code
        ox, oy = map(min, zip(*opaque))
        w = max(x for x, y in opaque) - ox + 1
        h = max(y for x, y in opaque) - oy + 1
        mask = bytearray(w * h)
        for (x, y), code in opaque.items():
            mask[(y - oy) * w + x - ox] = code
        family, digest = uid.split(".")
        if sha256(bytes((w, h)) + mask).hexdigest()[:14] != digest:
            raise ValueError(f"Wrong native mask for {uid}")
        ground = family.startswith("d80")
        ink = (
            3
            if ground or family.endswith("~lit") or family in ("g79CC", "g7A34")
            else 0
        )
        paper = 0x1C if ground else 0xE3
        native_colours = (None, ink, paper)
        master = [native_colours[code] for code in mask]
        local = [None, *art["colours"]]
        previous_end = 0
        for start, encoded in art["runs"]:
            edits = bytes.fromhex(encoded)
            end = start + len(edits)
            if start < previous_end or end > len(mask) or not all(mask[start:end]):
                raise ValueError(f"Invalid paint run for {uid} at {start}")
            master[start:end] = [local[i] for i in edits]
            previous_end = end
        if set(master) - {None} != set(art["colours"]):
            raise ValueError(f"Inconsistent colour register for {uid}")
        appearances[uid] = master
        pens = {c: i + 1 for i, c in enumerate(banks[bank][1:])}
        dots = bytes(0 if c is None else pens[c] for c in master)
        translated = []
        for tx, ty, tile in shape:
            raw = bytearray(128)
            for y in range(max(oy, ty), min(oy + h, ty + 16)):
                for x in range(max(ox, tx), min(ox + w, tx + 16)):
                    raw[(y - ty) * 8 + (x - tx) // 2] |= dots[
                        (y - oy) * w + x - ox
                    ] << (4 if (x - tx) % 2 == 0 else 0)
            translated.append((tx, ty, patterns.setdefault(bytes(raw), len(patterns))))
        textures[uid, pose] = bank, tuple(translated)
        return textures[uid, pose]

    for (key, raw), pose in lookup.items():
        token = ",".join(map(str, (*key, sha256(raw).hexdigest())))
        selections = profile["aliases"][token]
        variants = []
        for selection in (
            ["all"]
            if "all" in selections
            else ["black stage ink", "nonblack stage ink"]
        ):
            choices = [paint(uid, pose) for uid in selections[selection]]
            # Multiple families can generate identical tiny black silhouettes.
            # Require identical visible output before sharing their resolver leaf.
            ids = selections[selection]
            if any(appearances[uid] != appearances[ids[0]] for uid in ids[1:]):
                raise ValueError(
                    f"Different family colours at indistinguishable draw key {key}"
                )
            variants.append(choices[0])
        desc = tuple(variants)
        compiled[key, raw] = descriptors.setdefault(desc, len(descriptors))
    if len(profile["aliases"]) != len(lookup):
        raise ValueError("Paint profile does not cover precisely the retail atlas")
    return compiled, descriptors, patterns, banks


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "layout", "baseline", "painting"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--prior",
        type=Path,
        help="previous reviewed painting for shared-pixel conflicts",
    )
    parser.add_argument(
        "--report",
        required=True,
        type=Path,
        help="coordinate register for refused pixels",
    )
    parser.add_argument(
        "-o", "--output", required=True, type=Path, help="compiled paint profile"
    )
    args = parser.parse_args()
    paths = [
        p.resolve()
        for p in (
            args.game,
            args.layout,
            args.baseline,
            args.painting,
            args.prior,
            args.report,
            args.output,
        )
        if p is not None
    ]
    if len(set(paths)) != len(paths):
        parser.error("use separate paths for the inputs, report and profile")
    profile, refused = import_sheet(
        args.game, args.layout, args.baseline, args.painting, prior=args.prior
    )
    args.report.write_text(
        json.dumps(
            dict(columns=["x", "y", "figure", "reason", "rgb"], refused=refused),
            indent=1,
        )
    )
    args.output.write_text(json.dumps(profile, separators=(",", ":")) + "\n")
    print(
        f"Imported {len(profile['graphics'])} graphics. {len(refused)} refused locations in {args.report}."
    )


if __name__ == "__main__":
    main()

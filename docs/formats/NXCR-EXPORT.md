# Contributor recipe for a patch build

The shared packager emits a same-stem NXCR 1.0 recipe after verifying the NXC against the player's original.
It reconstructs the starting bank image for each supported combination of sets with trainers off. A plain
view is included when the original can be represented without extra tape banks. An untitled target uses the
output filename stem for its recipe title.
An engine packaging a tape sets `a.nxcr_media` to the actual target files in order. The private start snapshot
belongs to the build and is not the player's input.

Set `a.nxcr_features` during the build when authoritative data is available. Key features by stable ID. Give each
a label, description, verification procedure, effect, categories and binding (`base` or the exact NXC option name).
Supply `mapped` keyed by asset ID only when each asset has verified spans, access, codec, parameters and filename.
The packager resolves the owner and views, checks that each span fits in its reconstructed bank and masks editable
bytes for the layout guard. Keep the same ID for the same asset on later builds.

See `nexclash/chuckie.py` for a mapped mono sheet and `nexclash/green_beret.py` for scenery identified by its painter.
A feature can include informational storage details such as compressed chunks while its editing codec is pending.
Use names, page locations, lengths and provenance here. Keep game bytes, private inputs and machine-specific paths out.
The generated recipe lists unchecked categories separately from recognised features that still need mappings.
The vendored schema in `docs/formats/NXCR-1.0.schema.json` follows the NXC project's NXCR 1.0 format.

Rebuilding in the same folder checks the generated recipe and the existing patch's SHA-256 before replacing
the pair. If either file has been edited, use a separate output folder to preserve that work. The build report
records the published patch's SHA-256. Contribution archives check that fingerprint against the patch and
its recipe. A report with no published artifact contributes only the report. Older success reports that
explicitly name an NXC can still contribute that patch.

## Original graphics with translations

For a new multilingual Next patch, supply the verified English sprite build as the default.
Before the normal paired export, the game adapter can declare the other builds on its arguments:

```python
a.nxc_language_profile = {
    "stock": stock_english_nex,
    "translations": {
        "Russian": {"code": "ru", "builds": {
            None: enhanced_russian_nex,
            "Painted": painted_russian_nex,
            "Original graphics": stock_russian_nex,
        }},
    },
}
```

List the actual colour inputs in the engine output manifest when reference filenames could be mistaken for colour sets.
Use a build path for each value. The keys must match the colour sets selected for this run.
Omit Painted when the game offers only enhanced and original graphics. Omit `stock` (and the Original graphics
entries) for a game with no colour to clash, such as a monochrome one: English and its language sets alone. Add another entry
for each translated language. Supply its working font, printer and pointers in each relevant
reference. The exporter checks every translated combination before publishing the pair.
The original-graphics route uses an ordinary final SET2 stream and the NXC stock-graphics
profile. It supports trainers. A custom tape packager must produce the same options and
declare its player input in nxcr_media. Use nxcr_features to describe the mapped assets
of each translation. Keep the reference NEX files private.

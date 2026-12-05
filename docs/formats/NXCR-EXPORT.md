# Contributor recipe for a patch build

The shared packager emits a same-stem NXCR 1.0 recipe after verifying the NXC against the player's original.
It reconstructs the starting bank images for the original and the supported combinations of sets, with trainers off.
An engine packaging a tape sets `a.nxcr_media` to the actual target files in order. The private start snapshot
belongs to the build and is not the player's input.

Set `a.nxcr_features` during the build when authoritative data is available. Key features by stable ID. Give each
a label, description, verification procedure, effect, categories and binding (`base` or the exact NXC option name).
Supply `mapped` keyed by asset ID only when each asset has verified spans, access, codec, parameters and filename.
The packager resolves the owner and views, checks the spans against the reconstructed banks and masks editable
bytes for the layout guard. Keep the same ID for the same asset on later builds.

See `nexclash/chuckie.py` for a mapped mono sheet and `nexclash/green_beret.py` for scenery identified by its painter.
A feature can include informational storage details such as compressed chunks while its editing codec is pending.
Use names, page locations, lengths and provenance here. Keep game bytes, private inputs and machine-specific paths out.
The generated recipe lists unchecked categories separately from recognised features that still need mappings.
The vendored schema in `docs/formats/NXCR-1.0.schema.json` follows the NXC project's NXCR 1.0 format.

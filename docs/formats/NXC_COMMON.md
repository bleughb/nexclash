# nxc-common: what NXC shares between machines

`jattree/nxc-common` is Jon's private repository of what NXC shares between the machines it patches for: the
Spectrum Next (through `jattree/nxc`) and the Amstrad CPC / Aurora. This page is a pointer and the rules that touch
NexClash, in our own words. Nothing from that repository is copied here, and nothing from it goes in this public
repository: no spec text, schema, pack, art, font, text, music, catalogue row or test vector. Only our own work and
metadata (hashes, game IDs, refs) may appear here.

Access: ask Jon (`jattree`). NexClash does not need it to build or verify a game.

## The model

- **Recipe** (`.nxcr`, per machine): that machine's map of its version of the game and how its patch is built
  (docs/formats/NXCR-EXPORT.md).
- **Ingredients** (shared): what is the same on every machine: the game ID, cheats by name, credits, art, palettes,
  fonts, text, music.
- **Entrée** (`.nxc`): the patch the player runs.
- **Garnish** (`.nxb`): the picture pack beside the patch, made from the shared art (docs/formats/NXB.md).

A recipe works both ways: ingredients plus the player's own original make the `.nxc`/`.nxb`; the `.nxc`/`.nxb` plus
the original give the ingredients back.

## Standards in force

| Standard | Version | Settled |
|---|---|---|
| INGREDIENTS | 0.3 | signed by both sides 2026-12-18 |
| NXB | 1.0 | frozen by both sides 2026-12-16; NexClash implements it (docs/formats/NXB.md, `nexclash/nxb.py`) |

A change to either is a new version, signed by both sides; the signed files are never edited.

## Rules for NexClash

- **A game ID is assigned once**, by the first machine to add the game, and never re-derived (not from a new title
  or year). A game's `PACK_GAME_ID` is the ID in the Spectrum side's catalogue there; look it up, never make one.
- **Each side writes only its own catalogue file.** Ingredient packs are shared: change one only by adding to it or
  by agreement.
- **No colour reduction without a painter**, on any machine.
- **Ingredient files carry no CPU address, bank or offset**: those stay in the recipe.
- **Nothing from it is published.** The Spectrum side's exporter and game-file check are in Jon's private
  `jattree/nxc-export`, not here.

## Exporting a game's ingredients

`tools/export_ingredients.py GAME --game FILE --reference DIR --recipe PUBLISHED.nxcr --out DIR [--nxc-common CHECKOUT]`
writes a 0.3 pack folder outside this repository: the record's title, the catalogue's game ID (never made), the
recipe's cheats and credits, and what the game's adapter in `tools/ingredients/` adds: painted figures with their
original frame's shape hash, and palettes (`tools/ingredients/3d_stock_car_championship.py`). `--into` adds to an
existing pack and stops on any change to it; with a checkout, its own format check runs on a copy. Then follow that
repository's README to open a pull request there. `--selfcheck` uses a made-up game.

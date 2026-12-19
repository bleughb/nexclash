# nxc-common: what NXC shares between machines

`jattree/nxc-common` is Jon's private repository of what NXC shares between the machines it patches for: the
Spectrum Next (through `jattree/nxc`) and the Amstrad CPC / Aurora. This page is a pointer and the rules that touch
NexClash, in our own words. Nothing from that repository is copied here, and nothing from it goes in this public
repository: no spec text, schema, pack, art, font, text, music, catalogue row or test vector. Only our own work and
metadata (hashes, game IDs, refs) may appear here.

Access: ask Jon (`jattree`). NexClash does not need it to build or verify a game.

## The model

- **Recipe** (`.nxcr`): written for one machine; it says where that machine's release keeps each part of the game
  and how the patch is put together (docs/formats/NXCR-EXPORT.md).
- **Ingredients**: the machine-neutral parts, kept once for all machines: the game's ID, credits, cheats (named, not
  placed), art, palettes, fonts, text and music.
- **Entrée** (`.nxc`): the patch the player runs.
- **Garnish** (`.nxb`): the picture pack beside the patch, built from the shared art (docs/formats/NXB.md).

The recipe runs in either direction: from ingredients and the player's original it builds the `.nxc`/`.nxb`, and
from the `.nxc`/`.nxb` and the original it recovers the ingredients.

## Standards in force

| Standard | Version | Settled |
|---|---|---|
| INGREDIENTS | 0.3 | signed by both sides 2026-12-18 |
| NXB | 1.0 | frozen by both sides 2026-12-16; NexClash implements it (docs/formats/NXB.md, `nexclash/nxb.py`) |

A change to either is a new version, signed by both sides; the signed files are never edited.

## Rules for NexClash

- **Game IDs are fixed at first use.** Whichever machine brings a game in first gives it its ID; nobody derives it
  again, even if the title or year later changes. A game's `PACK_GAME_ID` is the ID the Spectrum side's catalogue
  there already holds: look it up, never make one.
- **Catalogues are per machine.** NexClash's side edits the Spectrum catalogue file and no other. The shared packs
  only grow, or change when both sides agree.
- **Colours are reduced only by a painter**, never by a tool, whichever machine it is for.
- **Ingredients name things, they do not locate them**: CPU addresses, banks and offsets belong in the recipe.
- **It stays private.** Only our own work and metadata may be published. The Spectrum side's exporter and game-file
  check sit in Jon's private `jattree/nxc-export`, not here.

## Exporting a game's ingredients

`tools/export_ingredients.py GAME --game FILE --reference DIR --recipe PUBLISHED.nxcr --out DIR [--nxc-common
CHECKOUT]` writes a 0.3 pack folder outside this repository: the record's title, the catalogue's game ID (never made),
the recipe's cheats and its credits to Jon (a pack credits Jon only), and what the game's adapter in
`tools/ingredients/` adds: painted figures with their original frame's shape hash, and palettes
(`tools/ingredients/3d_stock_car_championship.py`). `--into` adds to an existing pack and stops on any change to it;
with a checkout, its own format check runs on a copy. Then follow that repository's README to open a pull request
there. `--selfcheck` uses a made-up game.

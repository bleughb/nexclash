# .nxb picture packs on the Next

A game's painted backdrops and gamefields live outside the `.nxc`, in a picture pack beside it with the patch's stem
and `.nxb`. The container is format 1.0, frozen 2026-12-16: a 512-byte header, a table of 16-byte entries sorted by
key, then the entries' bytes, each entry with its own CRC-32. Both sides of the 0.2 ingredients agreed it as a draft
on 2026-12-15 and froze it with the layout unchanged. The freeze also settles two rules this page follows: an entry's
CRC-32 is checked the first time it is read in a session, and a reader may remember that it passed; and the codec is
checked by the game when it first uses the pack, not by the loader. The writer and checker is `nexclash/nxb.py`;
`python -c "from nexclash import nxb; nxb.selftest()"` writes the 1.0 test vector and checks its SHA-256.
The standard is shared with the other NXC machines through `jattree/nxc-common` (private): docs/formats/NXC_COMMON.md.

## Keys

`key = kind * 65536 + number`. Kind 0 is the game's own places (rooms, stages, circuits), numbered as the game
numbers them; kind 1 is other painted screens (menu, title, results), numbered by the patch; kinds 2 and up are left
to the codec.

## Checks, and where each is made

| When | What | If it fails |
|---|---|---|
| The loader's menu | the header: magic, version, sizes, header CRC, file length, `target_system`, and `game_id` and `fits` against INF1 `nxb` | the option is greyed out |
| The game, first need | the header's CRC, its `game_id`, `fits` and `codec` against those the build wrote, the table's CRC, keys ascending, entries in place | no pictures this session |
| The game, each entry | its CRC-32, the first time it is read this session | no picture for that entry |
| Tools | all of that, the zero bytes, the whole file's SHA-256 against the `.nxcr`'s | refused |

The SHA-256 is never in the pack. The `.nxcr` records it under `packs`, with where each entry comes from and how the
pack is rebuilt.

## Next codecs

### `nxc.layer2-320x256-zx0@1`

One Layer 2 picture at 320 x 256, 256 colours (Layer 2 held a column at a time, ten 8K pages):

| Offset | Size | What |
|---:|---:|---|
| 0 | 512 | the palette: 256 colours, two bytes each, as NEXTREG 0x44 takes them (bit 7 of the second byte: priority) |
| 512 | 20 | the ten streams' lengths, u16 little-endian |
| 532 | the rest | ten ZX0 streams (v2, standard), one after another; stream k unpacks to exactly 8,192 bytes, Layer 2's page k |

The lengths add up to the entry, less 532. Each stream is 1 byte or more and ends within the 8K page after the one
it starts in (a reader maps two pages to read it). `nxb.l2_layout()` and `nxb.l2_decode()` check both. A reader that
adds them in 16 bits refuses a carry: ten lengths that each fit can wrap past 64K to the entry's length.

### `nxc.layer2-blocks8-zx0@1`

One picture as 8 x 8 blocks of Layer 2 colour indices and a map of them, for a game that draws its picture a column at
a time (Green Beret's stages are 144 lines high and as wide as the stage, up to 2,048 pixels):

| Offset | Size | What |
|---:|---:|---|
| 0 | 1 | rows of blocks |
| 1 | 2 | columns of blocks, u16 little-endian |
| 3 | 1 | block pages: the blocks, 64 bytes each in order of first use, cut into 8K pages |
| 4 | 1 | map pages: the map, column by column, a u16 block number for each row; a column never split over a page |
| 5 | 2 per stream | each stream's length, u16 little-endian: the block pages', then the map pages' |
| then | the rest | the ZX0 streams (v2, standard), one after another; each 1 to 8,192 bytes, unpacking to at most 8,192 |

The lengths add up to the entry, less the head. The palette is an entry of its own (kind 2, number 0): a count of
colours (mod 256), then two bytes a colour as NEXTREG 0x44 takes them, index 0 the global transparent colour (0xE3,
so the game's own drawing shows through it). `green_beret_painted.decode_entry()` checks a picture entry.

### `nxc.layer2-256x160-zx0@1`

A play window's picture on Layer 2, 256 x 160, palette numbers only (the patch holds the palette: a pack fits one
palette layout, its `fits`), five strips of 32 lines (8,192 bytes, Layer 2 row after row):

| Offset | Size | What |
|---:|---:|---|
| 0 | 10 | the five strips' stream lengths, u16 little-endian; 0: the strip is all one palette number, the game's |
| 10 | the rest | the streams, ZX0 (v2, standard), one after another; each unpacks to exactly 8,192 bytes |

The lengths add up to the entry, less 10. The recipe's export is an indexed PNG 256 x 160 shown in the patch's
palette (`params.palette`, a bank span; `params.fill`, the number an empty strip holds); only the numbers are read back.

### `nxc.pang-painted-zx0@1`

Everything "Painted scenery" of Pang shows, 63 entries. Colours are two bytes each, as NEXTREG 0x44 takes them; lengths are u16
little-endian; every stream is ZX0 (v2, standard) and unpacks to exactly 8,192 bytes; streams stand one after another, their lengths
add up to the entry less its head. Layer 2 is 256 x 192. In a stage: 0 to 199 the place, 200 to 210 bars and ladders, 211 to 253
frame and panel, 254 black, 255 see-through. A page outside the stages has all 256 in its entry.

| Kind, number | Head | Streams |
|---|---|---|
| 0, stage 0 to 50: its place | 400 bytes: colours 0 to 199; then five lengths | five: lines 0 to 159, 32 a page; 255 outside the window (8 to 247, 8 to 151) |
| 1, 0: frame and panel | 86 bytes: colours 211 to 253; then nine lengths | nine: the six pages of a 256 x 192 picture (255 in the window); a page of 105 glyphs of 64 bytes; two pages of digits, faces and blanks on the ground of their cells |
| 2, 0 day, 1 sunset, 2 night: bars and ladders | none: 22 bytes: colours 200 to 210; 14 tiles of 8 x 8; a ladder piece of 16 x 8 | none, 1,046 bytes |
| 3, 0: the figures | 512 bytes: 16 sets of 16 sprite colours; 96: the balls of day, sunset and night; 768: the hooks' picture tables; two lengths | two: 128 patterns of 4 bits |
| 4, 0 title, 1 map, 2 to 4 bonus page (player 1, player 2, both), 5 ending, 6 opening picture | 512 bytes: 256 colours (0 to 199 the picture, 200 and 201 its letters, 211 to 255 as in a stage); seven lengths | seven: the six pages of a 256 x 192 picture; a page of parts |

The page of parts: glyphs of 64 bytes from 0 in the order 0 to 9 : - . ! ? A to Z and the (c) sign (the title: dark blue, then A to Z in gold;
the bonus pages gold; the ending white; map and opening picture none); the title's three mouths of 24 x 16 at 0x1100; the ending's car: 16 sprite colours
at 0x1580, 12 patterns of 4 bits at 0x1600. What a page does not use is 0.

### `nxc.bomb-jack-painted-zx0@1`

Everything "Painted scenery" of Bomb Jack shows, 12 entries (11 without the opening picture, as in 1.5). Colours are two bytes each, as NEXTREG 0x44 takes them (bit 7 of the second:
in front of the sprites); lengths are u16 little-endian; every stream is ZX0 (v2, standard) and unpacks to exactly 8,192 bytes; streams
stand one after another, their lengths add up to the entry less its head. Layer 2 is 256 x 192: 0 to 79 the place or the page, 80 to 145
the fixed colours, 190 to 222 the panel, 255 see-through; columns 0 to 207 are the window, 208 to 255 the panel.

| Kind, number | Head | Streams |
|---|---|---|
| 0, 0 to 4: a place | 180 bytes: colours 0 to 79, the platforms' four in this place, six lengths | six: 256 x 192, 32 lines a page; 255 in the panel's columns |
| 1, 0 menu, 1 high scores, 2 name entry, 3 bonus | as a place; the platforms' four are 0 | as a place |
| 2, 0: panel, letters, platforms | 218 bytes: colours 80 to 145, colours 190 to 222, ten lengths | ten: the six pages of a 256 x 192 picture with the panel, 255 in the window; four pages of parts |
| 3, 0: the figures | 939 bytes: 256 sprite colours, the hooks' table of 98 blocks (4 bytes: left pattern, its column, right pattern or 255, palette offset), 15 platform patterns, 4 score labels as blocks, two lengths | two: 128 patterns of 4 bits |
| 4, 0: the opening picture | 524 bytes: 256 colours, six lengths | six: 256 x 192, 32 lines a page, with colours of its own in Layer 2's second palette |

The pages of parts: three alphabets (yellow, ice blue, pink) of 96 glyphs of 64 bytes for the codes 32 to 127; behind the first the
digits of both players and the panel without them, behind the second a life of each player and the panel without them; the fourth
has GAME OVER, 128 x 40, 15 platform tiles of 8 x 6 and the players' names, 46 x 8, plain and lit. asm/bomb_jack_shared.asm has the places.

### `nxc.barbarian-painted-zx0@1`

Everything "Painted scenery" of Barbarian: The Ultimate Warrior shows but the figures (those are in the build, "Enhanced colours"), 6 entries. Colours
are two bytes each, as NEXTREG 0x44 takes them; lengths are u16 little-endian; every stream is ZX0 (v2, standard) and unpacks to exactly 8,192 bytes;
streams stand one after another, their lengths add up to the entry less its head. Layer 2 is 256 x 192: 0 see-through, 1 black, 2 to 205 the pictures,
206 to 218 a page's text.

| Kind, number | Head | Streams |
|---|---|---|
| 0, 0 the wall behind the menu, 1 the throne room, 2 the arena, 3 the arena with its two windows empty | 12 bytes: six lengths | six: 256 x 192, 32 lines a page |
| 1, 0: the opening picture | 450 bytes: colours 0 to 218, six lengths | as a place |
| 2, 0: the parts | 4 bytes: two lengths | two pages |

The pages of parts: 49 letters of 64 bytes cold, then 49 warm; four life marks of 8 x 8 (whole, half, none, the last one left); eight steps of the text's thirteen
colours, from the wall's to their own; the left serpent's head quiet and hissing, 24 x 23. The second page: the letters again in the numbers 206 to 218, and the
right serpent. asm/barbarian_the_ultimate_warrior_painted.asm has the places (G_*).

## The patch's side

The build no longer carries the pictures. A pack is read through one shared reader, and a builder hands the packager
one declaration; nothing about either is game-specific but the keys, the codec and what the game does with a picture.

### A game's reader: `asm/lib/nxb_reader.asm`

INCLUDE it at the start of a RAM page of its own that every build lists (ORG on the page's first byte, a multiple of
0x2000 above 0x4000), mapped at that slot whenever the reader runs. Define `NXB_MAXE` (most entries, a multiple of 8,
8 to 248), `NXB_BUF` (the first of eight 8K pages it may use as a buffer: memory every Next has) and `NXB_STACK` (the
top of its own stack, in the page) before the INCLUDE, and a routine `nxb_job` after it. The path is then always the
page's offset 1024: INF1 `nxb=<game_id> <fits> <choice> BANK:1024`.

| Routine | Does |
|---|---|
| `nxb_run` | The entry, from the game's hook with the page at its slot and DE = the game's argument: saves every register, the interrupt state, the CPU speed and slots 4 to 6; DI, 28 MHz; calls `nxb_job` with DE; puts it all back. |
| `nxb_avail` | NC when there is a path and the pack has not failed this session. |
| `nxb_find` | BC = number, HL = kind: opens the pack at first need (header CRC; `game_id`, `fits` and `codec` those at `nxb_ids`; table CRC, keys ascending, entries in place; once a session) and finds the entry. Carry: no pack, not there, or it failed before. |
| `nxb_load` | DE = the codec's least length: the whole entry (below 64K) into the buffer, its CRC-32 checked the first time it is read this session. Carry: refused, and never read again this session. |
| `nxb_verify` | The entry's CRC-32 without keeping it, once a session (for a game that reads an entry in pieces). |
| `nxb_range` | BC bytes from `nxb_roff` (4 bytes) within the entry to IX; checks the entry first if it has not passed. |
| `nxb_fail` | Marks the entry failed (a codec that refuses it). |

Card calls are made as the card test proved them on a Next: RST 8 with the DivMMC automap on only around each call,
the alternate ROM off and the 48K ROM in slots 0 and 1, interrupts off, the code, stack, path and buffers above
0x4000. The pack stays open for the session. `asm/lib/nxb_l2zx0.asm` is the codec below for it (`nxb_l2_check`,
`nxb_l2_show`). `python -m nexclash.nxbreader` (in `selftest.py --tools`) runs the reader on the simulator against a
pack on a simulated card, every path above, with negative controls.

### A game's builder: `nexclash/nxb.py`

- `nxb.build(system, game_id, fits, codec, entries, made)`: the pack's bytes, checked at every stage of the check
  table, and each entry's offset, length and CRC-32 added to `made` (what each entry was made from).
- `nxb.reader_page(code, syms, base, ids, path=None)`: the reader's page as the build lists it, CRC tables in place,
  `ids` = (`game_id`, `fits`, `codec`) of the pack it reads at `nxb_ids`, so that the game itself refuses any other
  pack, as the loader's menu does; `path` only in a test build for a loader that does not write it yet
  (`NEXCLASH_PACK_PATH`), which no loader's check stands in front of.
- `nxb.declare(data, made, toggle, bank, rebuild, path=None)` as `a.nxc_pack`: the packager (`nexclash/nxcout.py`)
  then sets INF1's one key `nxb` (below) after every menu key, checks it changes nothing the patch gives, writes
  `<stem>.nxb` beside the `.nxc`, and records the pack in the `.nxcr` (`packs`: file, size, SHA-256, every entry's
  sources, offset, length and CRC-32, how it is rebuilt). The `.nxb` is renamed with the `.nxc` when the pair is
  published.
- `nxb.inf1_value(game_id, fits, choice, bank, offset)`, `nxb.set_inf1(f, game, value)`, `nxb.inf1_of(f)`,
  `nxb.parse_inf1(value)`: the key itself, for a game whose packaging sets a menu key after the packager's step (a
  tape step's `build_screen`): call `set_inf1` again last. `nxb.inf1_check` runs in `selftest.py --tools`.

### The patch's INF1 key: `nxb`

`nxb=<game_id> <fits> <choice> <bank>:<offset>`, single spaces, decimal: the pack's `game_id` and `fits` as its header
has them, the choice ID of the toggle that reads the pack (`nxc.sets`), and where the 256 bytes of its path are (the
reader's page: offset 1024). It is written after every menu key, `build_screen` included, and a build refuses it
unless the line ends within the first 252 bytes of INF1, where a loader reads it. The patch does not name the codec:
`fits` changes whenever the codec does, and the game checks the header's codec, `game_id` and `fits` itself when it
first opens the pack (a mismatch: no pictures this session, as a damaged table). The first draft's five keys
(`game_id`, `pack_fits`, `pack_codec`, `pack_toggle`, `pack_path`) are gone; `set_inf1` takes them out.

### 3D Stock Car Championship, the first

The reader's page is bank 13's lower page, its buffer banks 21 to 24, Layer 2 banks 16 to 20; INF1
`nxb=3d-stock-car-championship-1988 stock-car-3d.circuits.1 3 13:1024` (Painted scenery is choice 3). An entry is
circuit n's picture (kind 0, number n) or the menu's (kind 1, number 0), in the codec above. A picture
Layer 2 already holds is not read again.

### Green Beret, the second

The reader's page is bank 20's lower page (`nxb=green-beret-1986 green-beret.stages.1 1 20:1024`), its buffer pages
72 to 79 (banks 36 to 39), all below page 96, so a 1MB Next holds it. Stage n's picture is kind 0 number n, its
intro's kind 1 number n, the shared palette kind 2 number 0, in the codec above. The pack is read where the game
already stops: at an intro's first column, the palette (once) and the intro's picture; at its second, the stage's.
Never while the game scrolls: on the four recordings every card read is in an intro (green_beret_painted.verify
counts reads by hook and fails on one in play). A picture that cannot be read leaves that stage or intro with the
game's own scenery, and is not tried again. The recipe's export and import of every entry: `python -m
nexclash.green_beret_painted export|import|roundtrip`; in the recipe each entry is a pending asset (`nxcr_pending`).

### La Abadia del Crimen

The reader's page is page 74 (bank 37's lower half: the path area must be in a 16K bank's first 8K), the buffers
pages 78 and 79; INF1 `nxb=la-abadia-del-crimen-1988 rooms.611814ed 2 37:1024` (Painted scenery is choice 2). An
entry is room n's picture (kind 0, the game's own room number, 1 to 127), in the codec above: 92 rooms, at most
16K each (what the two buffers hold). `fits` is `rooms.` and the CRC-32 of the set-up's painted palette (pal9): a pack
painted for another palette layout is another pack. The game reads a room's entry as William walks in; a room the
pack lacks, or one that fails its CRC, shows the game's own tiles.

### Pang

The reader's page is page 26 (bank 13's lower half), its buffer pages 60 to 67, Layer 2 pages 48 to 53, the clean place 54 to 58
(before the first stage the opening picture, 54 to 59), letters and digits 68 to 70, the panel's ground 80; a page
outside the stages has its picture in pages 72 to 77, its parts in 78 and the lines its text goes over in 79. All are below page 96, so a
1MB Next holds them. INF1 `nxb=pang-1990 pang.stages.1 4 13:1024` (Painted scenery is choice 4). The opening picture, frame, panel
and figures are read once, by the start-up, in this order, the picture on show meanwhile; a stage's place when the game sets the stage up, and not again after a lost life; a page outside the stages when the
game clears the screen for it. Nothing is read in play. An entry that cannot be read leaves its part the game's own: a place or the bars:
the game's picture inside the painted frame; the panel: the whole screen; the figures: the plain colours of the clash fix; a page: the
game's page with its blue border; the opening picture: the game's own. While a painted page is on show the border is black and the Copper runs the ending's bands; both go
back with the next stage.

### Bomb Jack

The reader's page is page 26 (bank 13's lower half), the drawing page 27, the reader's buffer pages 60 to 67, Layer 2 pages 48 to 53, the
picture on show without its texts 54 to 59, the parts 68 to 71. INF1 `nxb=bomb-jack-1986 bombjack.places.1 1 13:1024` (Painted scenery is
choice 1). The start-up reads the whole pack once and closes the file, the opening picture first:
it is on show from pages 54 to 59 while the rest is read, and until the game's first clear; the nine pictures stay packed in pages 72 to 89, two each, and
are unpacked from there at a level's start or when a page comes up; nothing is read from the card after the start. All pages are below
90, so a 1MB Next holds them. An entry that cannot be read leaves its part the game's own: a place or a page: the game's picture in the
painted panel's window, the figures over it; the figures: those of the clash fix; the opening picture: the game's own;
the parts: no painting at all but the opening picture.

### Barbarian: The Ultimate Warrior

The reader's page is page 26 (bank 13's lower half), the drawing page 27, the reader's buffer pages 36 to 43, the parts 44 and 45, Layer 2 pages 64 to 69, the four
places 70 to 93. INF1 `nxb=barbarian-the-ultimate-warrior-1987 barbarian.scenery.1 1 13:1024` (Painted scenery is choice 1, the second toggle). The start-up reads and unpacks the whole pack once, the opening
picture first, which is on show meanwhile, and closes the file; nothing is read while the game runs. All pages are below 94, so a 1MB Next holds them. If one entry
cannot be read there is no painting at all: the opening screen gets its own colours back and the game plays as with "Enhanced colours" alone.

## Recipes

Everything a patch or its pack adds or changes is in its recipe (`.nxcr`), and every recipe asset works both ways:
exported, then read back changed or unchanged, the build is made again from the files, and unchanged it is the same
`.nxc` and `.nxb` byte for byte (Jon, 2026-12-16). `nexclash/recipe_codecs.py` reads back each file the nxc tools
export (`jattree/nxc/tools/nxcr_preview.py`, which NXC Workbench uses) and writes and reads the codecs the nxc tools lack.

- NXCR assets: what the nxc tools export today, with bank spans (sprite patterns and palettes, the loading screen,
  the cheats).
- `pending_assets`: NXCR assets in every field, kept apart until the format and the tools take them. A pack's
  entries: codec `nxc.layer2-320x256-zx0@1`, `requires` `nxcr.pack-entry@1`, no spans, `params` the pack's file, the
  entry's key, offset, length and CRC-32, and the files it was made from. A table the nxc tools have no codec for:
  `nxc.u16-table@1`, bank spans.
- `nxcr.create(..., pending=, coverage=)` validates the pending assets as NXCR assets, masks an editable one's bank
  spans in every view its owner reaches (as a mapped asset's are: nxc refuses an edit a view does not mask), and lets
  the builder say which categories its assets cover completely.
- A game reads a recipe's export back (3D Stock Car: `NEXCLASH_ASSETS_FROM=FOLDER`, the export with its
  `recipe.nxcr`) and builds every option and the pack from the files.
- Read back as well (2026-12-16, La Abadia del Crimen): `nxcr.mono@1`, `nxcr.text@1` and `nxcr.text-slot@1` (the
  same glyph map; a slot keeps its length), `nxc.next-pattern-bytes@1`, `nxc.indexed-blocks@1` (a layout that hides
  no bytes; with `zx0_lengths`, the pages unpacked: the build packs and lays them out again). Pending, written and
  read here: `nxc.layer2-256x160-zx0@1` (above) and `nxc.byte-lines@1` (records ended by a terminator byte: a text
  line each, its bytes in hex).
- What a build derives from its assets (a table made from the game's own graphics, the tiles' opacity, a night
  palette) is not an asset: the recipe names it, where it is and what it is made from, in a feature.

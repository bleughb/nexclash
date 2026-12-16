# .nxb picture packs on the Next

A game's painted backdrops and gamefields live outside the `.nxc`, in a picture pack beside it with the patch's stem
and `.nxb`. The container is the one both sides of the 0.2 ingredients agreed on 2026-12-15 (draft 1.0): a 512-byte
header, a table of 16-byte entries sorted by key, then the entries' bytes, each entry with its own CRC-32. The
writer and checker is `nexclash/nxb.py`; `python -c "from nexclash import nxb; nxb.selftest()"` writes the draft's
test vector and checks its SHA-256.

## Keys

`key = kind * 65536 + number`. Kind 0 is the game's own places (rooms, stages, circuits), numbered as the game
numbers them; kind 1 is other painted screens (menu, title, results), numbered by the patch; kinds 2 and up are left
to the codec.

## Checks, and where each is made

| When | What | If it fails |
|---|---|---|
| The loader's menu | the header: magic, version, sizes, header CRC, file length, `target_system`, `game_id`, `fits`, `codec` | the option is greyed out |
| The game, first need | the table's CRC, keys ascending, entries in place | no pictures this session |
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
it starts in (a reader maps two pages to read it). `nxb.l2_layout()` and `nxb.l2_decode()` check both.

## The patch's side (3D Stock Car Championship, the first)

The build no longer carries the pictures. The reader runs from a RAM page the build lists (3D Stock Car: bank 13's
lower page): RST 8 with the DivMMC automap on only around each call, the alternate ROM off and the 48K ROM in slots 0
and 1, interrupts off, at 28 MHz; the code, its stack, the path and the buffers above 0x4000. The path is a 256-byte
area of that page, zero in the build, which a loader fills when the pack's toggle is on and the pack passed its menu
check. A test build can carry the path itself (`NEXCLASH_PACK_PATH`), for a loader that does not write it yet.

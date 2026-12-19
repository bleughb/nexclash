# Keep pixel owners through destructive draws and screen saves

```json
{
  "schema": 4,
  "id": "patch.pixel-ownership",
  "revision": 5,
  "kind": "patch",
  "title": "Keep pixel owners through destructive draws and screen saves",
  "question": "How can sprites follow a game that overwrites parts of figures or saves them with the scenery?",
  "tags": ["masked", "overlap", "sprites", "save-under", "scenery"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": ["screen.other_writers_change_figure_bits", "design.no_figure_clash"],
  "rejects": [],
  "conflicts": [],
  "phases": ["entry", "exit", "commit"],
  "order": {"cross": ["capture source owners before writing the destination", "publish affected patterns and retire empty ones together"]},
  "owns": {"next_pages": "param", "sprite_ids": "param", "pattern_slots": "param"},
  "examples": ["heartbroken"],
  "sources": ["games/heartbroken.md"]
}
```

## Use / do not use
Track an owner and palette index beside every pixel the game's producers write. Scenery is
owner zero. Each engine supplies actor identities, source colours, mask polarity, address
layout, transfer order.

**Assumptions.** Starting ownership is known or replayable; the engine identifies
every writer, printers, clears and copies included.

**Cheap forms.** A tile equal to the ULA picture can hide at any later write (games/cabal.md).
A game that rebuilds its buffer and adds figures only by masked draws: rerun the masked
routine on scratch planes instead (games/platoon.md).

**Validation gap.** A correct map proves nothing about freshness or pace: check publication
apart; rerun planes against the game's buffer.

## Recognise
A blank plot restores saved pixels. An OR claims ink over lit pixels. A save holds
many producers' ink.

## Probe and stop
Trace mask and image before composition and both ends of every transfer, with the
same-colour overlap, a partial erase and a save made with a figure visible.
Stop if a visible sample's owner or colour is unknown.

## Contract
- State: the game's bitmap and attributes stay readable at their addresses.
- Masked draw: select the new owner's ink or paper on set mask bits. On clear bits take
  owner and colour from the game's actual source, maybe an older save.
- Scenery writes replace owners. A copy moves its labels in machine order, overlaps
  included; a restore can revive removed figure pixels.
- Time: measure the whole hook (paging, uploads, slot retirement, interrupt work)
  against the original update.
- Display: software = return/boundary only; hardware = checklist item "partial erases, restores and room changes leave exactly the surviving figure pixels"
- Leaving play: sprites and any shadow screen off at each exit from the draw loop
  (game over, level end).

## Resources owned
Owner planes (live and saved), the pattern cache and its slots. Keep transparency apart
from opaque black. A particle tile can hold samples from several particles after XOR
cancellations: pass `group_owners=True` to `sprite_tiles` when they share
palette and layer; compare each tile with the original before counting slots.

## Failure lookup
| Symptom | Test | Correction |
|---|---|---|
| Ghost in a firebolt crossing | Compare the old owner's surviving mask | Apply the whole written rectangle, saved background included |
| Right ink, wrong actor after restore | Compare identities | Copy the saved owner and colour |
| Sprite stays after its last pixel is erased | Read back enabled slots | Hide keys not in the set |
| Wrong colours during a correct erase | Stop before the first and after the last store | Stage patterns off screen; publish with the scanlines |
| Room in the figure's ink | Compare scenery attributes outside the mask | Track scenery and actor paints apart |
| Old field stays at game over or level end | Compare the picture with the original's outside the loop | Show the native screen at each exit |
| Ghost or wrong shape, rerun planes | Planes against the buffer | Clear after uncopied pauses; copy slot-read graphics per section |
| Figure over a frame or margin | Owned pixels against their cells' attributes | Show and expect them only where ink and paper differ |

## Verification
Compare the reconstruction with the game's stores and an independent oracle. Decode
the published patterns, coordinates, colours and slots. Check reads, pace and interim
display apart. Inject the three ownership faults above. Record game over and a level end.

## Evidence
`nexclash/pixel_ownership.py`, `_test.py`, games/heartbroken.md.
r2: games/comando_tracer.md. r5: games/kosmos.md.
Active: records/bravestarr.json#bravestarr.owners

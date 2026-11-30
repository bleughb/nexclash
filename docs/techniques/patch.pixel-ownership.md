# Keep pixel owners through destructive draws and screen saves

```json
{
  "schema": 4,
  "id": "patch.pixel-ownership",
  "revision": 3,
  "kind": "patch",
  "title": "Keep pixel owners through destructive draws and screen saves",
  "question": "How can sprites follow a game that overwrites parts of figures or saves them with the scenery?",
  "tags": ["masked", "overlap", "sprites", "save-under", "scenery"],
  "lifecycle": "candidate",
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
layout and transfer order.

**Assumptions.** Starting ownership is known or replayable, and the engine identifies
every writer, printers, clears and copies included.

**Cheap form.** A game that rebuilds its buffer and adds figures only by masked draws needs no
owner plane: rerun the masked routine on scratch planes (games/platoon.md).

**Validation gap.** A correct map proves nothing about freshness or pace: check publication
separately, and rerun planes against the game's buffer.

## Recognise
A blank plot restores saved pixels. An OR claims ink over an already lit destination. A
save holds ink from several producers.

## Probe and stop
Trace the mask and image before composition and both ends of every transfer. Include the
same-colour overlap, partial erase and a save made with a figure visible.
Stop if a visible sample's owner or colour is unknown.

## Contract
- State: keep the game's logical bitmap and attributes readable at the original addresses.
- Masked draw: select the new owner's ink or paper on set mask bits. On clear bits take
  the owner and colour from the game's actual source, which can be an older save.
- Scenery writes replace owners. A copy moves its source labels in machine order, overlaps
  included; a later restore can revive removed figure pixels.
- Time: measure the whole hook (page changes, uploads, slot retirement, interrupt work)
  against the original update.
- Display: software = return/boundary only; hardware = checklist item "partial erases, restores and room changes leave exactly the surviving figure pixels"
- Leaving play: turn sprites and any shadow screen off at each exit from the draw loop that
  draws over the field (game over, level end).

## Resources owned
Live and saved owner planes, the pattern cache and its slots. Reserve transparency apart
from opaque black. A shared particle tile can hold samples from several particles after the
game's XOR cancellations: pass `group_owners=True` to `sprite_tiles` when they share a
palette and layer, and compare each tile with the original before counting slots.

## Failure lookup
| Symptom | Test | Correction |
|---|---|---|
| Ghost in a firebolt crossing | Compare the old owner's surviving mask | Apply the whole written rectangle, saved background included |
| Right ink, wrong actor after restore | Compare identities | Copy the saved owner with its colour |
| Sprite stays after its last pixel is erased | Read back enabled slots | Hide keys missing from the new set |
| Wrong colours during a correct erase | Stop before the first bitmap store and after the last | Stage patterns off screen; publish in step with the affected scanlines |
| Room appears in the figure's ink | Compare scenery attributes outside the mask | Track scenery and actor paints apart |
| Old field stays up at game over or level end | Compare the shown picture with the original's outside the loop | Show the native screen at each exit |
| Ghost or wrong shape, rerun planes | Planes against the game's buffer | Clear after uncopied pauses; copy slot-read graphics each section |

## Verification
Compare the reconstruction with the game's stores and an independent label oracle. Decode
the published patterns, coordinates, colours and slots. Check reads, pace and interim
display separately. Inject the three ownership faults above. Record game over and a level end.

## Evidence
`nexclash/pixel_ownership.py`, `nexclash/pixel_ownership_test.py` and the Heartbroken game notes.
r2: games/comando_tracer.md.

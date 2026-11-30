# Keep pixel owners through destructive draws and screen saves

```json
{
  "schema": 4,
  "id": "patch.pixel-ownership",
  "revision": 1,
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
Track an owner and a palette index beside every pixel written by the game's producers.
Scenery has owner zero. Each engine supplies actor identities, source colours, mask
polarity, address layout and the game's transfer order.

No owner plane is needed when the game rebuilds its buffer and only masked draws add figures
(Platoon): rerun its masked routine on scratch planes; a colour per kind: three 0xFF planes, image OR
off where the colour's bit is clear (games/platoon.md).

**Assumptions.** The starting ownership is known or can be replayed from a known start.
The engine can identify each writer, including printers, clears and copies.

**Validation gap.** Host reconstruction and runtime publication need separate checks: a correct
map proves nothing about freshness or pace, and rerun planes need checking against the game's buffer.

## Recognise
A blank plot restores saved pixels. An OR claims ink even when the destination was
already lit. A save contains ink from more than one producer.

## Probe and stop
Trace the mask and image before composition. Trace both ends of every transfer. Include
the same-colour overlap, partial erase and a save made with a figure still visible.
Stop the proof if the owner or the colour of a visible sample is unknown.

## Contract
- State: keep the game's logical bitmap and attributes readable at the original addresses.
- Masked draw: select the new owner's ink or paper on set mask bits. On clear bits take
  the owner and colour from the game's actual source, which can be an older save.
- Scenery writes replace owners. A copy transfers its source labels in machine order,
  including overlaps. A later restore can legitimately revive a removed figure's pixels.
- Time: measure the complete hook including page changes, pattern uploads, slot retirement
  and interrupt work against the original update.
- Display: software = return/boundary only; hardware = checklist item "partial erases, restores and room changes leave exactly the surviving figure pixels"

## Resources owned
Live and saved owner planes, the sprite pattern cache and its slots. Reserve palette
transparency separately from opaque black. A shared particle tile can hold the final
samples from several particles after the game's XOR cancellations. Pass
`group_owners=True` to `sprite_tiles` when these samples share a palette and layer.
Compare each tile against the original after cancellation before counting the slots.

## Failure lookup
| Symptom | Test | Correction |
|---|---|---|
| Ghost in a firebolt crossing | Compare the old owner's surviving mask | Apply the entire written rectangle, including its saved background |
| Correct ink, wrong actor after restore | Compare identities even when colours match | Copy the saved owner together with colour |
| Sprite remains after the final pixel is erased | Read back enabled slots | Hide keys missing from the new set |
| Wrong colours during a correct erase | Stop before the first bitmap store and after the last | Stage patterns off screen and coordinate publication with the affected scanlines |
| Room appears in the figure's ink | Compare scenery attributes outside the mask | Track scenery paints independently of actor paints |
| Ghost or wrong shape (Platoon 1.0) | Planes against the game's buffer | Clear after uncopied pauses; copy slot-read graphics per section |

## Verification
Compare the source-level reconstruction with the game's stores and an independent label
oracle. Decode the published patterns, coordinates, colours and enabled slots. Check screen
reads, pace and interim display separately. Inject each of the three ownership faults above.

## Evidence
`nexclash/pixel_ownership.py`, `nexclash/pixel_ownership_test.py` and the Heartbroken game notes.

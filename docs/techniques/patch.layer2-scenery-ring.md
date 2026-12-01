# Painted scenery on a Layer 2 ring under the sprites, the game's own drawing kept by one rule per cell

```json
{
  "schema": 4,
  "id": "patch.layer2-scenery-ring",
  "revision": 1,
  "kind": "patch",
  "title": "Painted scenery on a Layer 2 ring under the sprites, the game's own drawing kept by one rule per cell",
  "question": "Can a painted picture of a column-scrolling map replace the ULA scenery while everything the game draws over it (writing, bubbles, flashing) still shows, in place and in step, without redrawing the screen each frame?",
  "tags": ["scenery", "layer2", "scroll", "ring", "painted", "overlay", "see-through", "hybrid"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["routine.display_only_effects"],
  "rejects": [],
  "conflicts": [],
  "phases": ["setup", "commit"],
  "order": {"commit": {"after": ["patch.display-atomic-switch"]},
            "cross": ["the ring is updated after the game's scroll step and refresh, at the commit", "writers outside the refresh are hooked and measure the cells they change"]},
  "owns": {"next_pages": "param", "hook_state": ["v_scen", "v_l2left", "v_attr", "v_ovl", "v_pend", "v_watch"]},
  "examples": ["skool_daze"],
  "sources": ["asm/skool_layer.inc (l2_commit, l2_column, update_cell, attr_scan, l2_pend, watch_add)",
              "nexclash/skool_paint.py (school_columns, reference_cells, layer2_expected)", "games/skool_daze.md"]
}
```

## Use / do not use
Use when the scenery is a map drawn cell by cell from tiles, the view scrolls by whole columns, and an artist's picture of the whole map should replace it. Layer 2 (256 x 192) holds 32 map columns as a ring: map column m at ring column m AND 31, the X scroll register following the game's left column, so a scroll step costs one new column. The ULA stays under Layer 2 and keeps everything the game draws. Each cell is measured against REF, what the picture depicts (the map as the game draws it, with changeable parts blank): equal -> the picture; same attribute, other pixels -> the picture with those pixels in the cell's ink or paper; another attribute (or a tile the game reserves for its own overlays) -> see-through, so the game's drawing shows from the ULA with its own colours and FLASH at no cost while it changes. Do not use when the game scrolls by pixels or draws its scenery with no map, or when its overlays must appear above the sprites (a see-through cell is still under them).

**Assumptions.** Every change to a play-area cell outside the refresh and the scroll steps goes through a routine that can be hooked or through the game's own mark-for-refresh call; a whole-recording write trace lists them.

**Validation gap.** Skool Daze only, emulators only; the copper variant (overlays above the sprites) is not built.

## Recognise
The colour clash is in the scenery and the owner paints the map; the game writes text and boxes over the scenery (bubbles, chalk) and flashes cells.

## Probe and stop
Trace every play-area write outside the composer and the scroll over the whole recording (PC, routine, cells); trace writes to the tile graphics and the map. Stop if a writer cannot be hooked or a changed cell is never redrawn by a routine the build sees.

## Contract
- State: display only (Layer 2, its palette and clip; hook-page variables).
- Time: a scroll step = one column copy (168 lines of 8 bytes) and 21 cell measures at 28 MHz; a writer = its own cells. Hook stack: about 24 bytes; interrupt headroom: interrupts on.
- Display: software = return/boundary only; hardware = checklist item "the painted school scrolls with the view and the game's writing, bubbles and flashing appear over it in place"

## Resources owned
Layer 2 banks (6 pages), the picture store (one page per few columns), REF (16 bytes a map cell), hook-page state.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| one ring column striped | LDIR's DE carries into D at x 255 | dump Layer 2, compare by cell | restore DE per line | - |
| first window not drawn at column 0 | 0xFF (none) + 1 = 0 taken for a step | unit: whole window at each edge | test 0xFF first | - |
| bubble drawn as chalk | the school uses the bubble's attribute | REF attributes | reserved tiles see-through | per-call text redraw (too slow) |

## Verification
After every event of the recording: Layer 2 against the rule for the patched screen at the game's left column (layer2_expected), the scroll, clip and bank registers; units at the map edges and across the ring's wrap; negatives: ring one column off, see-through drawn as the picture, writers not measured, waiting cells never measured.

## Evidence
Observed, Skool Daze: the whole recording, units, negatives, OverSpec screenshots (games/skool_daze.md).

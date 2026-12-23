# Clean scenery: tile colours inside the drawn shapes, as one option

```json
{
  "schema": 4,
  "id": "patch.clean-scenery",
  "revision": 1,
  "kind": "patch",
  "title": "Clean scenery: tile colours inside the drawn shapes, as one option",
  "question": "Can the scenery lose its 8 x 8 colour squares without a hand-painted picture, a changed shape or a slower game?",
  "tags": ["scenery", "layer2", "colour", "clash", "8x8", "tiles", "scroll", "option", "nxc"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["routine.display_only_effects"],
  "rejects": [],
  "conflicts": [],
  "phases": ["setup", "commit", "clear"],
  "order": {"cross": ["a room or column is drawn on Layer 2 before the game's own copy shows it"]},
  "owns": {"next_pages": "param", "hook_state": ["CS_CUR", "CS_SHP", "CS_MODE", "CS_INV"]},
  "examples": [],
  "sources": ["nexclash/cleanscenery.py (rule, sheet, pack, checks)", "nexclash/cleanedges.py (contacts)", "asm/lib/clean_scenery.asm (rooms)",
              "asm/lib/clean_scenery_ring.asm (column scroll)", "asm/lib/clean_scenery_setup.asm"]
}
```

## Use / do not use
The option is `Clean scenery` (`cleanscenery.MENU`), off on every menu. Default 2 stays: the ULA keeps the scenery. A1 writes one line:
`- Clean scenery: possible | not: <kind>, <what decides it>, <layer, pages, writers to hook>`.

| Kind | Option |
|---|---|
| rooms or screens from tiles; whole pictures | yes |
| scrolls by whole cells | yes, ring form |
| scrolls by pixels | not this card: all scenery must move (patch.layer2-half-pixel-scroll) |
| one ink, art cut to the cells, 3D, vector, text | no |

Dark lines on coloured paper come clean; bright shapes on black mostly keep the game's colours. Layer 2 already used by the build: no.
A hand-painted picture is `Painted scenery`; never both.

**Assumptions.** The game draws scenery from tile numbers it keeps in a map; every routine that changes one can be hooked.

**Validation gap.** Two games, emulators only, no board.

## Recognise
A coloured box round a tree, a hill with stairs.

## Probe and stop
1. Decode every room from the game's data. Two proposers: `cleanedges.sheet` (try first; corrections by `hand`) and
   `solve` + `make_sheet`. `picture` both, take the better. Leave out tiles whose graphics change in play.
2. The sheet is looked at ONCE, at design: that picture goes with the A1
   message, or in bulk with the test build. Doubtful entries keep the game's colours (`keep`).
3. Say what stays boxy or wrong. No clear gain in the picture: no option.
4. The build reads the sheet only: a later correction changes data, not hooks.

## Contract
- State: registers (R too), memory and the ULA as the default build's; the default build byte for byte unchanged.
- Time: pace minimum with the option ON; a scrolling game is also measured WHILE it scrolls (simulator and emulator, keys that
  walk). Fill Layer 2 before the game shows a room or column; wait out time saved at 28 MHz. Hook stack: about 30 bytes;
  interrupt headroom: interrupts as the game has them (ring form: off).
- Display: software = return/boundary only; hardware = checklist item "scenery colours stay inside their shapes, in step, nothing left behind"
  A changed cell shows only while its tile is there; else the game's own cell. Off while figures are drawn on the ULA, but the ring
  form clears pixels a figure covers.

## Resources owned
Layer 2 (4 to 6 pages, run-time only), one page of code and tables, two for the ring form. Its own bank: docs/NXC_PATCHES.md 1.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| colours on black pixels after a tile change | tile graphics animated in play | compare the tile table at every pass | leave those tiles out | - |
| items reported as faults | check started from the original's screen and buffer | failures beside items | carry the build's own screen and buffer | ignoring them |
| old squares for some frames in a new room | shown before it was filled | consecutive frames | fill first, show with the room | - |

## Verification
Whole recording: `expected`, `problems` after every pass, room, step, tile change; all rooms as unit cases; pairs with every other option.
Negatives: writer, room or scroll not followed; one cell off; wrong colour; black pixel coloured; last room left.

## Evidence
Observed in simulation and emulators: a room game (72 rooms) and a column scroller (11 maps, 4,320 steps), no mismatch.

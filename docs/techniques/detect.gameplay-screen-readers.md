# Does game logic read figure pixels from the screen?

```json
{
  "schema": 4,
  "id": "detect.gameplay-screen-readers",
  "revision": 2,
  "kind": "detect",
  "title": "Does game logic read figure pixels from the screen?",
  "question": "Would removing a figure from the ULA change what the game decides?",
  "tags": ["analysis", "screen-reads", "collision", "virtual-read"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": [],
  "order": {},
  "owns": {},
  "examples": ["atic_atac", "treasure_island_dizzy", "dizzy1", "cauldron"],
  "sources": []
}
```

## Use / do not use
Find every read of a screen byte that holds figure pixels and decide whether the result depends on
the figure. Run it before choosing between removing figures from the ULA (patch.xor-shadow,
patch.scratch-redirect) and keeping them (patch.xor-overlay-keep-ula, or a virtual read). It sets
`screen.gameplay_reads_figure_pixels` for the stated scope only.

**Assumptions.** The recording reaches the gameplay whose reads matter; a reader's result can be
compared with and without the figure (patched-screen model).

**Validation gap.** Byte-level reads classed in four games; bit-level dependence is inferred
(Cauldron POINT) unless a model check was run.

## Recognise
- Collision or landing tests that read pixels (Treasure Island Dizzy's bubbles read Dizzy's pixels;
  Dizzy 1's falling objects land on him: 472 of 736 tests).
- Reads that are only a drawer's own read-modify-write do not count (Atic Atac: room-line OR,
  scenery drawers' XOR/OR (HL)).
- A virtual read is wrong where boxes overwrite the player (Dizzy 3/4: screen XOR undo no longer holds).
- A reader whose address walks (random routine, checksum) and also hits ROM and RAM is no collision
  test: patch.virtual-read, classed over the whole recording.

## Probe and stop
With a design file, the design check's step `readers` does 1-3 over the whole recording (docs/DESIGN_CHECK.md).
1. List screen reads by PC: `scan GAME.z80 --rzx R --range 0x4000-0x57FF --writers` (its readers;
   attributes: `--range 0x5800-0x5AFF`). Compiled BASIC reads through runtime PEEK / POINT / ATTR
   routines (Cauldron 0x61D8, 0x61F1): find those first, then class reads by return address;
   `tools/probes/rzx_census.py R --pc <routine> --hl` counts them fast.
2. Drop reads by the plotters and by drawers' own read-modify-write.
3. For each remaining reader: does its result change with the figure removed (patched-screen model)?
4. Scope: name the recording, frames, and paths not reached (survey coverage gate).
Stop when every reader in scope is classed; unreached code paths are listed as unknowns, never as
"no reader".

## Contract
- Output: `screen.gameplay_reads_figure_pixels` true / false / unknown with scope, and the reader
  PCs. "Not seen in this recording" is scoped evidence, not absence.
- It does not choose the patch; the design and the user do.

## Resources owned
None.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Behaviour differs only with figures removed (falls through, misses a pickup) | a gameplay reader of figure pixels | this card on that scene's recording | overlay or virtual read | assuming no reader from one recording |
| Virtual read gives wrong results | an overwriter covered the player | list overwriters | no virtual read there | - |

## Verification
For the design it feeds: every screen / attribute read in the patched run sees the original's value
(the verifier's read check); unit cases for readers the recording does not reach.

## Evidence
- games/atic_atac.md "Engine" (no logic reads figure pixels, whole recording; observed).
- games/tid_engine.md (bubbles -> virtual read); games/treasure_island_dizzy.md; LEARNINGS 2.1a
  (screen-reading logic); BRIEFING B3.
- `grep -n 'def guard_read\|def attr_cells' nexclash/atic_atac.py`.
Active: records/abu_simbel.json#abu_simbel.screen-readers

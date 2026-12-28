# A covered part takes its outline and inside with it

```json
{
  "schema": 4,
  "id": "patch.covered-outline",
  "revision": 1,
  "kind": "patch",
  "title": "A covered part takes its outline and inside with it",
  "question": "Scenery, a front figure or a window cuts a sprite: do outline or inside dots stay on show beside the part that is gone?",
  "tags": ["sprites", "outline", "occlusion", "scenery", "clip"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": ["entry", "commit"],
  "order": {"commit": {"after": ["patch.scenery-edge-masks"]},
            "cross": ["trim after every cut of the body is known, before the pattern upload"]},
  "owns": {"hook_state": ["two planes a tile, or a table of a picture's edge dots"]},
  "examples": ["saboteur", "saboteur_ii"],
  "sources": ["saboteur and saboteur_ii hooks: routine trim, verify rule seen_of (2026-12-28)", "nexclash/figoutline.py lone()"]
}
```

## Use / do not use
Use in every engine that cuts figures dot by dot (scenery masks, depth, a window edge) and bakes an outline or inside dots into the pattern. Not needed when a figure is shown whole or not at all.

**Assumptions.** The hook knows which body dots it cut.

**Validation gap.** Two engines, emulator only; the cut's cost varies with the game.

## Recognise
Short dashes where a figure's hidden part would be: under a figure standing in water, beside a pillar.

## Probe and stop
In the verify, once a pass: `figoutline.Hidden().add(frame, [(body, body_on_show, line_on_show)])` with the dots the BUILD shows; `figoutline.report(checks, seen)` once. 0 passes: done.

## Contract
- State: display only.
- Time: per cut tile. Skip figures that nothing covers (test their cells first). Measure the pace: where the cure costs too much, declare `report(checks, seen, most=N, why=...)` and write the limit in the game's notes; it is printed on every run.
- Display: software = return/boundary only; hardware = checklist item "no lone outline dots beside a covered figure"

The rule (`figoutline.lone`): a dot of the outline or inside beside (up, down, left, right) a covered body dot shows only when it also touches a body dot on show. Dots away from the cut stay. In a hook: with each tile keep the dots one step round its edge in two planes (those that count when covered, and the body's), and clear the dot from the pattern copy.

## Resources owned
Pattern pages only; the trimmed tile is a run-time copy.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| dashes at tile borders only | the neighbour tile's body not seen | cut a figure at x = 16 | planes one dot wider than the tile on every side | - |
| pace under 0.96 | every figure trimmed | hook times | test the figure's cells first; a declared limit | dropping the outline |

## Verification
`figoutline.Hidden` in the verify; negative control: the trim call removed must fail it.

## Evidence
`grep -n '^def lone\|^class Hidden' nexclash/figoutline.py`; `grep -n '^trim' asm/saboteur_hooks.asm`.

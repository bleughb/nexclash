# Sprite list in the Copper: switch every sprite below the view, no interrupt, no waiting

```json
{
  "schema": 4,
  "id": "patch.copper-sprite-list",
  "revision": 1,
  "kind": "patch",
  "title": "Sprite list in the Copper: switch every sprite below the view, no interrupt, no waiting",
  "question": "The game keeps interrupts off and draws at any beam position: who writes the sprite attributes outside the figures' lines?",
  "tags": ["copper", "sprites", "tearing", "timing", "interrupts-off", "pattern-cache"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["hook.updates_visible_image", "sprite.working_set_fits"],
  "rejects": [],
  "conflicts": ["patch.copper-palette-bands"],
  "phases": ["commit"],
  "order": {
    "commit": {"after": ["optimise.pattern-cache"]},
    "cross": ["a pattern the shown list or the waiting list uses is never overwritten",
              "the Copper is not stopped on the line it works in"]
  },
  "owns": {"sprite_ids": "param", "pattern_slots": "param", "hook_state": ["COPPER_LIST"]},
  "examples": ["inferno"],
  "sources": ["games/fist_ii_the_legend_continues.md (the game's own pull request)", "asm/inferno_hooks.asm: one list at line 224"]
}
```

## Use / do not use
Use when interrupts are off for whole updates, or the figures' copy runs at any beam position, and waiting for the beam costs
pace. Not when the frame's interrupt is free and the attributes fit into the border: `hlib_commit` is simpler.

**Assumptions.** Nothing else uses the Copper; sprites end above the list's line; two sets of patterns fit into 128 slots.

**Validation gap.** Simulator, JNext, OverSpec; no board. The bulk look runs a list whole when it is started.

## Recognise
IFF1 is 0 on most lines (`cost`, the pace report's "interrupts off"), and no routine runs once a frame.

## Probe and stop
Mean and worst beam wait at the copy: if the hooks win that time back, poll. Else this card.

## Contract
What the engine needs:
- Two marks a pattern slot: on show, in the waiting list. Upload only into slots with neither.
- The list's last MOVE writes a running number (1-127) to NR 0x7F. The next hook reads it: equal = shown, the marks move on;
  not equal = never shown, that list's slots are free and its sprites count as still unset.
- WAIT line below the view first, then all sprites, those no longer used off, the number, HALT (0xFF 0xFF); mode 01 (once).
- Beam already between that line and the top of the view (a copy after a HALT): replace the WAIT by two NOPs, else the
  sprites come a frame late.
- Before stopping the Copper: not while the beam is on its line or the next.
- Hiding all is an empty list; clip window changes go into it too.
- State: none of the game's; the Copper belongs to the build.
- Time: 5 MOVEs a sprite, no waiting; a list of 27 sprites ends within 4 lines. Hook stack: as the hook; interrupt headroom: interrupts off: n/a.
- Display: software = return/boundary only; hardware = checklist item "no flicker while figures move or animate"

## Resources owned
Copper list memory (2 KB), NR 0x61-0x64, NR 0x7F, pattern slots with their marks.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Figures trail a scroll step by a frame | the copy began below the line, the list waits a whole frame | film a step | run at once there | an earlier line |
| A pose shows parts of the next | slot of an unshown list reused | `upload into a shown pattern!` | marks and the number in NR 0x7F | a fixed back half |

## Verification
Model the Copper in the verifier (line, NR 0x7F read back); compare every sprite pixel with the game's objects. Negative
controls: the list never started; hiding left out.

## Evidence
games/fist_ii_the_legend_continues.md: the whole recording.

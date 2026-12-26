# No busy-scene slowdown: an NXC option that keeps the usual speed when much is on the screen

```json
{
  "schema": 4,
  "id": "patch.steady-busy-scenes",
  "revision": 1,
  "kind": "patch",
  "title": "No busy-scene slowdown: an NXC option that keeps the usual speed when much is on the screen",
  "question": "Does the original slow down in busy scenes, and can the player be offered the usual speed there?",
  "tags": ["pace", "speed", "timing", "nxc-option", "hook-library"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["hook.faster_than_original"],
  "rejects": [],
  "conflicts": [],
  "phases": ["exit"],
  "order": {"exit": {"after": ["patch.pace-limiter"], "before": ["patch.restore-speed"]},
            "cross": ["the option's build only: the default build keeps patch.pace-limiter as it is"]},
  "owns": {"hook_state": ["HLIB_V_STEADY"]},
  "examples": ["exolon"],
  "sources": ["owner decision 2026-12-27: an option, never the default (a game can rely on its slowdown)",
              "asm/lib/hlib_steady.asm + nexclash/steady.py; pilot: asm/exolon_hooks.asm under HLIB_STEADY"]
}
```

## Use / do not use
OFF by default. The hooks' windows do not wait: their time left goes to a bank, and one call at the loop's end
gives it back, up to the usual pass (the median of the original's passes in recorded play). A longer pass ends when its
work is done, not sooner than the usual one. The game's own 3.5 MHz code is not sped up.

A game suits when ALL hold (`python -m nexclash.steady scan DIR` answers 1-3 from stored speed runs):
1. It slows down: the 90th of 100 passes is 1.10 of the median or more, in RECORDED play (random keys show less).
2. Its loop is not tied to the interrupt: under 80% of the passes take whole frames.
3. Its hooks wait with the current hlib_pace.asm (not HLIB_PACE_V1, no own copy).
4. By reading the code: no music or sound timed by the loop, or those waits are kept as they are (Exolon's noise loop).
5. No beam-timed drawing.
6. Its busy passes are drawing, not game code: else there is no time to win.

**Assumptions.** The recording's median pass is typical.

**Validation gap.** One pilot, JNext and simulator; no board run; unplayed.

## Recognise
The pace meter's busy third takes longer per pass than the quiet third in the ORIGINAL.

## Probe and stop
1. `python -m nexclash.pace` with the recording's keys (`update_holds`), probe right after the loop's key read.
2. `python -m nexclash.steady target OUT/original/run.log T_LINE`: HLIB_STEADY_LINES.
3. Quiet passes (original within the target) at 1.00: set the loop-end call's HL until they are.
4. Stop when the busy passes gain under 3%: the time is the game's own.

## Contract
- `STEADY_PASS`, `steady_build()` in the engine, the notes' feature line: head of nexclash/steady.py. Off: not one byte differs.
- State: none of the game's; R by the hook's exit as ever. The state after every pass is the original's.
- Time: a window or debt hook each frame of a pass; `hlib_steady_stop` where the loop is left.
- Display: software = return/boundary only; hardware = checklist item "busy scenes at the usual speed, quiet ones as before"

## Resources owned
HLIB_V_STEADY, 9 bytes; about 270 bytes of code.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| a pass a frame too long | a frame without a hook | hook times | a debt hook in the gap | - |
| quiet passes a few % slow | what the hooks leave unmeasured | quiet third | the loop-end call's HL | a lower target |
| noise or tone changed | a sound's wait banked | port FE times | keep that wait | - |
| keys a pass early | the probe before the wait | lockstep | probe after the key read | - |

## Verification
`nexclash/steady.py selfcheck`: passes of known work, four planted faults; a twin equal to the default build refused.

## Evidence
Exolon, 2,476 recorded passes in JNext, mean lines of 228 T (original / default / option):
| Passes | Original | Default | Option |
|---|---|---|---|
| usual or shorter (to 677), 1,009 | 600 | 603 | 601 (1.00) |
| busy (677-1000), 1,139 | 779 | 779 | 725 (0.93) |
| very busy (over 1000), 328 | 1267 | 1270 | 1200 (0.95) |
Busy passes at the usual speed: 11%, with the option 61%. The rest: mostly game code (explosion noise 670
lines, a table turned round 510). Game state equal after every pass.

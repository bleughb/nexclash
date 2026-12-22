# Figure kit contract tests: each sprite fault class as a test with its negative

```json
{
  "schema": 4,
  "id": "verify.figure-kit-contract",
  "revision": 1,
  "kind": "verify",
  "title": "Figure kit contract tests: each sprite fault class as a test with its negative",
  "question": "Does a figure kit hide, order, fill, clip, outline, set up, upload, keep R and cost what the original's figures need?",
  "tags": ["verification", "sprites", "figures", "depth", "mask", "outline", "clip", "preserve-r", "pace"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": [],
  "order": {},
  "owns": {},
  "examples": [],
  "sources": ["sprite fault rows of the PR history (stale hide, depth, see-through, missing mask, outline/clip, stray, two poses)",
              "nexclash/figkit.py selfcheck (K1: no game uses the kit yet)"]
}
```

## Use / do not use
Use on the shared figure kit and on any engine built on it: `python -m nexclash.figkit` (selftest.py --tools).
Each test runs the made-up game (hookdiff's, with a busy background band, two poses, a second figure, a
frame path that draws no figure, cells with ink = paper) against the kit. Do not read a pass as a game
verified: the game's own verify, parity and pace still decide.

**Assumptions.** Frame-end pictures in the simulator; the sprite layer over the ULA; 8-bit patterns.

**Validation gap.** A model kit in the tests only; the shared kit (K2) and pilots are not built.

## Recognise
- A new engine shows figures as sprites, or an owner/user report is one of the fault classes below.

## Probe and stop
1. `FigSpec(...).problems()`: the spec is complete (outline kind from figoutline.KINDS, sprite range, budget, play box).
2. Run T1-T9; each must pass, and each negative must fail. Stop at the first test that does not.

## Contract
| Test | Guarantee | Negative control |
|---|---|---|
| T1 | a frame that draws no figure shows none (hide at the frame end) | no end-of-frame hide |
| T2 | later drawn in front, NR 0x15 bit 6 clear | sprite numbers reversed |
| T3 | solid inside the mask over busy ink | holes transparent |
| T4 | clipped to the play area (cells with ink = paper) | no clip window |
| T5 | outline default per kind, toggle changes only the ring; X past 255; clip units over the border | default off, layout moved, X bit 8 dropped, display units |
| T6 | set-up hides all 128 records | own range only |
| T7 | no pattern written while a shown sprite uses it | upload to the front half |
| T8 | R and IFF at every game point as the original's | no R restore, DI left |
| T9 | kit T a figure within the budget, pace >= 0.96 | a slow kit |

The picture test compares visible ink both ways: the original's ULA (hookdiff.ink) against the build's ULA
with the top sprite's ink or paper over it. With an outline, ink under a sprite's edge may be hidden.

## Resources owned
None.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| T2 fails on the right order | an ink-only render shows a lower sprite's ink through the top one's paper | the pixel's top sprite | ink only where the top sprite has ink | rendering ink alone |
| T8 off by one on some frames | the original's routine runs more M1s on one path | R per path, run alone | per-path delta (hlib_r_add) | one constant |
| hookdiff FAULT on a correct kit (T1) | it loses the lockstep on frames that draw no figure | its lost frames | the picture test decides T1 | hookdiff as the T1 verdict |

## Verification
`python -m nexclash.figkit`: the model kit passes T1-T9 and every negative fails; hookdiff agrees on T4 and T6.

## Evidence
- `grep -n 'def contract\|NEGATIVES' nexclash/figkit.py`.

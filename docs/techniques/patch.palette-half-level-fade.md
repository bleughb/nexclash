# Half-level palette fade: two interleaved palette sets instead of visible steps

```json
{
  "schema": 4,
  "id": "patch.palette-half-level-fade",
  "revision": 1,
  "kind": "patch",
  "title": "Half-level palette fade: two interleaved palette sets instead of visible steps",
  "question": "A palette fade on the Next jumps, because a channel has only 8 levels; can a picture fade in steps too small to see?",
  "tags": ["palette", "fade", "layer2", "dither", "transition", "showpiece", "title-screen", "smoothness"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": ["menu"],
  "order": {"cross": ["the picture is built with both sets of entries before the first stage shows",
                      "a stage's entries are written while the beam is outside the lines that use them"]},
  "owns": {"mmu_slots": [6], "hook_state": ["STAGE"]},
  "examples": [],
  "sources": ["Lantern Lake demo (owner, 2026-12-02; not in this repo): gen_assets.py quant, build, fade; lanterns.asm skyfade"]
}
```

## Use / do not use
Use for a slow fade of a picture we make ourselves (title, backdrop, day to night). Give every
colour that fades TWO palette entries and lay them as a fine checker in the picture
(`(x + (y >> 1)) & 1`; a plain `(x + y) & 1` where rows are not halved). Compute each stage's
colour as a fraction, then round the two entries at different thresholds: set A at 0.25 / 0.75 /
0.25 for red / green / blue, set B at 0.75 / 0.25 / 0.75. The eye mixes the checker, so the picture
moves half a level at a time and one channel at a time. Store the stages in spare pages (the demo:
128 stages of 512 bytes, 16 a page) and write one stage a step. For a step in between, show the two
neighbouring stages on alternate frames. Colours one or two levels above black gain most: with one entry
each has a single visible jump. Not for a game's own screen (its pixels cannot be re-indexed);
not for fast fades.

**Assumptions.** Spare palette entries (twice the fading colours); a 1-pixel checker is
acceptable in flat areas; spare pages for the stages.

**Validation gap.** CSpect only. Whether the frame-alternated in-between step shimmers on a real
display is not checked; nor is the checker's look on a CRT against an LCD.

## Recognise
A fade with bands or jumps; dark colours that snap to black; an owner request for a more
gradual change.

## Probe and stop
Preview offline: every stage through its palette as a PNG strip; look for a stage where a whole
area changes at once. Stop if none does.

## Contract
- State: none of the game's (start-up, menu or a display-only scene); the palette selected in
  NR 0x43 and the page in the borrowed slot restored.
- Time: the demo writes 46 entries to each of two palettes (184 NR 0x44 writes) in 9 lines at 28
  MHz, in the lower border. Hook stack: 4 bytes for its own calls and pushes; interrupt
  headroom: not measured.
- Display: software = return/boundary only; hardware = checklist item "fade has no visible step or band from first stage to last"

## Resources owned
Twice the fading colours' palette entries; stage tables in spare pages (demo: 64 KB); one MMU
slot while a stage is read.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| horizontal stripes move through the fade | a different threshold for every entry | stage strip | two sets only, in a checker | per-index thresholds |
| dark areas jump to black | colours 1-2 levels up with one entry | stage strip of that area | second set for those colours too | a longer fade |
| the picture flickers during the fade | stage written while its lines are drawn | video line at the write | write in the border, or the half not being drawn | - |
| a colour vanishes | an entry rounded to the transparent colour (0xE3) | assert in the generator | nudge it one level | - |

## Verification
Screenshot at the first, middle and last stage; the offline strip has no stage where an area
changes by more than half a level. Negative control: both sets at one threshold shows the jumps.

## Evidence
- Demo `skyfade` and `quant` (observed in CSpect, 2026-12-02): sky, land and water over 128
  stages; the owner preferred the two-set fade to per-entry thresholds.

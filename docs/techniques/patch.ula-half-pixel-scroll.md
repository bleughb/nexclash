# ULA half-pixel scrolling between a game's coarse steps: Copper band, sprites glide along

```json
{
  "schema": 4,
  "id": "patch.ula-half-pixel-scroll",
  "revision": 1,
  "kind": "patch",
  "title": "ULA half-pixel scrolling between a game's coarse steps: Copper band, sprites glide along",
  "question": "A game shifts its window sideways by a few pixels every few frames and copies it to the ULA screen: can it scroll every frame without changing the game or moving the scenery to another layer?",
  "tags": ["scroll", "ula", "half-pixel", "copper", "smoothness", "judder", "back-buffer", "clip"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["routine.display_only_effects"],
  "rejects": [],
  "conflicts": [],
  "phases": ["setup", "commit", "isr"],
  "order": {"commit": {"after": ["patch.display-atomic-switch"]},
            "cross": ["window copy, sprites and offset change together while the beam is off the window",
                      "the interrupt writes the next offset before the window's first line, also when it lands inside a hook"]},
  "owns": {"hook_state": ["COPPER_LIST", "REMAINING", "FRAME_OF_CYCLE", "GLIDE_LIST"]},
  "examples": ["dun_darach"],
  "sources": ["asm/dun_darach_hooks.asm (tick, guard, sm_commit, sm_fig, coplist)", "nexclash/dun_darach.py (Rig.offsets)"]
}
```

## Use / do not use
Use when a game shifts a window by N pixels every P frames in a back buffer and copies it to the ULA screen, and its figures are sprites. After the copy, set the picture back by N with the ULA scroll and take that offset away over the P frames; the game stays N pixels ahead inside, the eye sees an even glide. Scenery and colour cells stay the game's own (cells scroll with the pixels). Do not use while figures are still in the ULA picture (they would shake), for vertical steps (untested), or for scenery on Layer 2 (patch.layer2-half-pixel-scroll).

**Assumptions.** Cycles last P frames nearly always; the figures are sprites.

**Validation gap.** One game, 4 pixels every 5 frames, 50 Hz.

## Recognise
Shift loops over a line buffer (RLD / RRD), one window copy a cycle, a wait on FRAMES; per-frame steps 4,0,0,0,0.

## Probe and stop
Log frame and line at the copy's start and end, and the frames a cycle: uneven cycles must be cured first. Dun Darach: 5.07 frames a cycle; the shift loops and the copy at 28 MHz gave 5.01.

## Contract
- State: display only; buffer, screen bytes and logic unchanged.
- Time: one interrupt tick a frame at 28 MHz; the faster loops pay for it. Hook stack: 14 bytes past the ROM handler's own pushes, at every interrupt.
- Display: software = return/boundary only; hardware = checklist item "the street glides, text above and below stands still"

NR 0x26 moves the ULA left by whole pixels, NR 0x68 bit 2 half a pixel more. 4 pixels over 5 frames = 2, 1, 2, 1, 2 half pixels. The Copper sets both on the window's lines only. The scroll wraps at 256: clip N pixels at both sides (NR 0x1A in the band, NR 0x19 for the sprites, NR 0x4A black). A figure's offset = its old place minus its new one, so one that walks beside the hero stays still. Unfinished half pixels are added to the next cycle.

## Resources owned
Copper list, ULA scroll and clip, a tick at the frame interrupt, one byte a sprite.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| tearing | copy and offset split by the beam | halves of the window measured apart | copy at 28 MHz, wait while the beam is in the window | - |
| one frame late now and then | the interrupt fell into a hook | offsets at every interrupt | tick from the page's own handler too | after the hook |
| walkers shake | glided with the scenery | place per frame | glide by their own step | - |
| text moves | WAIT in the left border | lines above and below | WAIT at H 40 (right border) of the line before | - |
| figures gone after a cut | the next copy shows the same buffer, nothing redrawn | frames after a room change | keep the sprites for that copy | - |

## Verification
Check the Copper bytes and sprite places at every copy and interrupt against the original's own places. Planted faults: wrong side, half pixel left out, no tick, shift not counted, figures glided with the scenery. In pictures: steps 1, 0.5, 1, 0.5, 1 and both window halves equal.

## Evidence
Dun Darach: 4,000 frames identical; JNext and OverSpec per frame; a KS3 board, by its owner (2026-12-26, trial build).

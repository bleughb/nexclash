# Light layer: add glow to an unchanged picture with the hardware blend mode

```json
{
  "schema": 4,
  "id": "patch.blend-light-layer",
  "revision": 1,
  "kind": "patch",
  "title": "Light layer: add glow to an unchanged picture with the hardware blend mode",
  "question": "Can a scene get light (lamp glow, moonlight, shimmer on water) in many smooth grades without redrawing the picture under it?",
  "tags": ["blend", "layer2", "ula", "light", "glow", "copper", "timex", "showpiece", "smoothness"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": ["setup", "commit"],
  "order": {"cross": ["the light layer's palette is a ramp from black, loaded before NR 0x15 selects the blend",
                      "the light is redrawn a few rows a frame, only when its shape changes, never the whole layer in one frame"]},
  "owns": {"hook_state": ["LIGHT_ROW", "LIGHT_STEP"]},
  "examples": [],
  "sources": ["Lantern Lake demo (owner, 2026-12-02; not in this repo): lanterns.asm ulaband, copper; gen_assets.py light, ulatab",
              "tools/hwtests/nxsuite_claims.json V14 (blend 110 and 111 on a board), V16 (port 0xFF Timex mode)"]
}
```

## Use / do not use
Use when one layer holds the picture and the other is free. NR 0x15 bits 4:2 = %110 with NR 0x68
bits 6:5 = %00 shows Layer 2 + ULA, each channel clamped at 7. Draw only the light on the free
layer, in a palette that ramps up from black (black adds nothing).
The picture's bytes never change, so a game's reads see the original. A game on the ULA
takes its light from Layer 2. A picture on Layer 2 takes it from the ULA in
Timex hi-colour (NR 0x69 = 0x82: attributes for every 8 x 1 cell at pixel address + 0x2000): ink =
step n + 1, paper = step n, four pixel patterns between them (the demo: 56 grades). The Copper
can scroll the light with the picture (NR 0x26 beside NR 0x16).
Not for shade: the blend only adds (darken by palette: `patch.palette-half-level-fade`).
Not for figures: sprites show above the blended pair.

**Assumptions.** The free layer is free in that scene; a hi-colour light's edge may move in
8-pixel cells; "no light" is black, never the transparent colour (CSpect shows black there, not the picture).

**Validation gap.** The blend sum is confirmed on boards (V14, one colour pair). Hi-colour
attributes, the ULA scroll by Copper, light from Layer 2 over a ULA picture: CSpect only.

## Recognise
An owner request for glow, moonlight, a torch, sparkle on water; or a light drawn into the
picture that costs most of a frame.

## Probe and stop
Poke NR 0x15 = 0x18 and a ramp palette in CSpect, write a few light bytes: the picture
brightens only there. Stop if the scene uses both layers.

## Contract
- State: none of the game's; the picture layer's memory is not written. NR 0x15, 0x68, 0x69 and the
  light layer's palette saved and restored when the scene ends.
- Time: 8 rows of 32 cells a frame at 28 MHz; the demo's frame ends by line 21 with a steady
  light (redraw frames not measured). Hook stack: 8
  bytes for its own calls and pushes; interrupt headroom: not measured.
- Display: software = return/boundary only; hardware = checklist item "light adds smoothly, picture under it unchanged, no flicker at the bottom rows"

## Resources owned
The free layer and its palette for the scene; one page of tables (mask, fall-off) if the light
has a shape; the Copper list if it scrolls.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| bottom rows flicker, light cut off | light drawn per pixel every frame, about 225 lines, loop at 25 fps | record the video line after each call | blend layer, a few rows a frame | faster pixel loop |
| light shows over things in front of it | no mask | screenshot over scenery | 1 bit a pixel mask, cell ink only where the mask is set | - |

## Verification
Screenshot with the light smallest and largest; picture memory equal before and after; video
line at the end of the frame's work. Negative control: NR 0x15 back to SLU shows no sum.

## Evidence
- Demo `ulaband` and `copper` (observed in CSpect, 2026-12-02): light to the bottom row.
- blendtest (owner demo, CSpect, 2026-12-29): ULA picture + Layer 2 light, all 47,360 pixels
  equal the clamped sum; the sprite stays unlit.
- nxsuite V14 (operator, N-Go 3.03.00 and KS3 3.03.03): blend 110 adds and clamps at 7.

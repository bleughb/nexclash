# Colour map for patterns built at run time: per-image override tables applied at the upload

```json
{
  "schema": 4,
  "id": "patch.runtime-colour-map",
  "revision": 3,
  "kind": "patch",
  "title": "Colour map for patterns built at run time: per-image override tables applied at the upload",
  "question": "How does a painted colour sheet reach sprites whose patterns the hooks build from game graphics at each draw?",
  "tags": ["colour", "recolour", "outline", "sprites"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": ["sprite.patterns_built_at_runtime", "mem.hook_page_slot_free"],
  "rejects": [],
  "conflicts": [],
  "phases": ["entry"],
  "order": {
    "entry": {"after": ["patch.xor-overlay-keep-ula"]},
    "exit": {"after": []},
    "cross": ["the outline is computed from the real ink before transparent pixels are taken out",
              "the colour pages are mapped only while the pattern bytes are written"]
  },
  "owns": {"mmu_slots": "param", "next_pages": "param", "memory": "param", "hook_state": ["override flag, stream pointer, stride"]},
  "examples": ["cauldron"],
  "sources": []
}
```

## Use / do not use
Recolour needs no rebuild. Hooks converting graphics at the draw: painting as per-image OVERRIDE TABLES in
pages the game never reads. Build-time patterns: colour them there (Dizzy 1). Static graphics: painted images
copied in (Rick Dangerous: +3.1% live, 0% copied).

**Assumptions.** The image list is known; graphics are never written (else a run-time check per entry; Arc of
Yesod's rewritten figure: a pixel-position table ANDed with its live ink); an MMU slot is free at the upload. One composed buffer (Crystal Kingdom Dizzy): run the
composer on every source and shift; key the patterns by the hook's signature.

**Validation gap.** Cauldron, Nemesis, Crystal Kingdom: unit cases, synthetic paint, replays; no hardware.

## Recognise
- Patterns built by the hook from the graphic at each draw (Cauldron `upload`).
- Outlines beyond the graphic's bytes: those pixels need own keys.

## Probe and stop
1. Capture every image the recording draws (Cauldron `capture`): geometry, inks; keep the list in the profile.
2. Size the worst case (every image painted) against the free pages. Stop when both are known.

## Contract
- State: game memory untouched; tables only in pages the game never maps (recolour splices only them). Keys: a canvas pixel inside the graphic's bytes = the
  graphics byte (address; check = its value; shared by every image drawing it); ring pixels =
  per-image keys (graphic:WxR:line,col). Paint: a colour (ink, outline or paper -> opaque) or
  transparent (any pixel).
- Time: one index search per draw (7-byte entries), then, painted images only, a mask pass and one AND / OR a byte:
  byte = (default AND KEEP[v]) OR v, KEEP[v] keeps the nibbles v leaves 0. Unpainted images: fast path. hook stack: none beyond the upload's; interrupt headroom: unchanged.
- Display: transparent pixels leave the canvases after the outline; colours replace the default nibble.
- Display: software = return/boundary only; hardware = checklist item "painted colours shown, unpainted unchanged"

## Resources owned
Colour pages + one slot during the upload (Cauldron: pages 28-35 at slot 6, KEEP in page 27).

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Stripes of colour in the next line | stream stride shorter than the canvas bytes the patterns read | unit case per image width | stride = 4 x canvas bytes read per line | stride from the image width alone |
| Paint on the wrong image | key by address alone | two images sharing bytes | bytes shared, rings per (graphic, width, rows) | - |
| Wrong colours on hits | byte-only key | shared bytes | key the address | - |
| Paint from ROM | ISR's 7FFD resets MMU0/1 | inject it | map, copy, check, retry | DI |
| Painted build slower than the original | the image cache serves only map-less builds | JNext pace, painted vs not | bake the map into the cache: paint fixed, the rest in a stored ink no paint uses (XLT) | per-image bypass |

## Verification
The verify model applies the map per canvas pixel; unit cases with a synthetic map per geometry,
shift and screen edge; a wrong check byte must be ignored; negative controls
(map left out, transparent mask ignored, check byte not checked); recolour both ways
equals a full build (selftest guard).

## Evidence
- games/cauldron.md "Colour map" (observed: unit cases, painting run).
- games/nemesis_the_warlock.md "Colour map" (no canvas: AND/OR pair per pattern byte).
- `grep -n 'def colour_tables\|def recolour' nexclash/cauldron.py`; asm `ovfind`, `.bpo`. Bake: cauldron_v11.image_cache.
Active: records/abu_simbel.json#abu_simbel.colour-map

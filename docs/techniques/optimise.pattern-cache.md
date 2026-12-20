# Pattern cache: reuse sprite patterns instead of re-uploading

```json
{
  "schema": 4,
  "id": "optimise.pattern-cache",
  "revision": 4,
  "kind": "optimise",
  "title": "Pattern cache: reuse sprite patterns instead of re-uploading",
  "question": "Do figures show far fewer distinct images than plots, so uploads can be skipped?",
  "tags": ["cache", "patterns", "speed", "sprites", "content-cache", "hook-library"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": ["sprite.working_set_fits"],
  "rejects": [],
  "conflicts": [],
  "phases": ["commit"],
  "order": {
    "commit": {"before": ["patch.display-atomic-switch"]},
    "cross": ["slots shown in the current frame are never evicted (no tearing between pattern and attribute)",
              "a mutable image's upload invalidates its slot's key"]
  },
  "owns": {"pattern_slots": "param", "memory": "param", "hook_state": ["HLIB_PCACHE"]},
  "examples": ["midnight_resistance", "commando", "target_renegade", "cyclone", "ghosts_n_goblins", "inferno"],
  "sources": ["pilot runs/atic_atac SPEED.md, work/PERFORMANCE.md (content cache after Rainbow Islands)",
              "asm/lib/hlib_pcache.asm + nexclash/hooklib.py (the shared library)"]
}
```

## Use / do not use
Reuse a slot when an image shows again and the working set fits; not when graphics change in place
with no stable key, or the worst scene's distinct images exceed the cache. NEW engines: the library's content cache (`hlib_pc_upload`):
- an immutable image's key names its bytes for good (`hooklib.pcache_key(page, row)`, never 0);
- a mutable image (a work buffer the hook rebuilds): key 0, always uploaded, the slot's key invalidated;
- free, hide and clear keep pattern RAM and the keys; other pattern writers call `hlib_pc_inval` / `_reset`.
- rewritten in place (GnG): address key, each hit checked byte for byte.

**Assumptions.** The game never rewrites the bytes behind an immutable key; keys are per physical slot.

**Validation gap.** The Atic Atac v1.1 candidate in JNext; the library on the simulator only.

## Recognise
- Distinct images far fewer than plots (Commando: ~110 frames in ~4,300 plots).
- Keys identify the image: (page, frame offset, lines) Commando; (source page, row) Atic Atac.

## Probe and stop
1. `cost GAME.z80 --rzx R --at PLOTTER --group IX`: draws per frame and per object.
2. Distinct images per frame in the worst scene; graphics changed in place?
Stop at the worst scene's working set.

## Contract
- State: none.
- Time: hit = 101 T, attributes only; miss = 256 OUTI (4,096 T; `HLIB_PC_OTIR`: 5,371 T, 508 bytes less code).
  Hook stack: 2 bytes; interrupt headroom: as the hook.
- Display: a slot shown this frame is never overwritten; a miss takes its probe window's oldest unshown
  slot, not the first from the hash (that thrashed animation frames: Jack the Nipper II).

## Resources owned
Pattern slots (or a store in Next pages); HLIB_PCACHE (128 bytes, 256-aligned).

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Busy scenes slow (Midnight tank) | 16 entries thrash | distinct images there | larger cache | - |
| Bigger cache no help (Cyclone; Spellbound colour cycling) | images rarely repeat | distinct / renders | faster misses | larger cache |
| Wrong image flashes | took the last update's slot (still shown) | shown-slot check | skip it too | - |
| Old image after a partial one | key kept on a mutable upload | 'stale pattern!' | key 0 | - |

## Verification
Sprite layer identical with the cache off; unit cases: full cache, eviction, a masked image never
reused. Negative control: the invalidation removed (`hooklib.NEGATIVES`
"missing cache invalidation") must give 'stale pattern!'.

### Measurements
| Game | Workload | Payload | Hits / misses | Worst scene | CPU, core |
|---|---|---|---|---|---|
| Commando | RZX | 4-bit patterns, 32 slots of 4 | 2,764 reused / 4,332 plots | - | 28 MHz |
| Midnight Resistance | 2 RZX | 16 entries | - | tank: 340-410K T (thrash) | 28 MHz |
| Cyclone | RZX + bookmarks | mask cache, 3 entries | 157 distinct in 682 renders | - | 28 MHz |
| Atic Atac v1.1 | 1,300 frames | 4-bit pairs | draw 2.98M -> 0.25M T | setup 20 ms | JNext |
| Ghosts 'n Goblins | c8 | 32 groups | 3,073 / 747 | hooks -42% T | 28 MHz |
| Inferno | gate | 128 slots, recency | 0 evictions | L1 | 28 MHz |
| B.C. Bill | pace run, 1,500 frames | 4-bit, per slot the entry and graphic, plus a 1 KB byte-to-4-pattern-bytes table | not counted | figure hook 1,665 -> 1,242 T a pass (3.5 MHz T) | 28 MHz, simulator |

## Evidence
- games/commando.md, midnight_resistance.md, cyclone.md, jack_the_nipper_2.md, rick_dangerous_2.md; LEARNINGS 2.1e.
- labels `alloc`, `sigadr`, `sigeq`, `mksig`: asm/midres_hooks.asm; `alloc`, `pat`: asm/commando_hooks.asm;
  `hlib_pc_upload`, `.inv`: asm/lib/hlib_pcache.asm.
Active: records/altered_beast.json#altered_beast.commit.pattern-cache

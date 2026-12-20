# Overlay: keep every ULA write, cover XOR figures with sprites

```json
{
  "schema": 4,
  "id": "patch.xor-overlay-keep-ula",
  "revision": 3,
  "kind": "patch",
  "title": "Overlay: keep every ULA write, cover XOR figures with sprites",
  "question": "Can figures become sprites without changing a single screen byte the game reads?",
  "tags": ["xor", "overlay", "sprites", "screen-reads"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": ["render.composition.xor", "design.figures_in_front"],
  "rejects": [],
  "conflicts": ["patch.xor-shadow"],
  "phases": ["entry", "exit", "clear"],
  "order": {
    "entry": {"after": ["patch.isr-deferral"]},
    "exit": {"after": []},
    "cross": ["sprites cover the figure's ink pixels from plot entry to exit (patch.display-atomic-switch)"]
  },
  "owns": {"mmu_slots": "param", "memory": "param", "sprite_ids": "param", "pattern_slots": "param"},
  "examples": ["incredible_shrinking_fireman-add-OPUS", "cauldron", "darkman"],
  "sources": []
}
```

## Use / do not use
Leave the plotter writing the ULA as the original; put sprites exactly on each figure's ink, in
front. Use when figures go in front and gameplay may read XOR figure pixels (the ULA is unchanged); masked plots too, each
sprite covering the whole mask opaque. Not when figures go behind scenery (the hole shows).

**Assumptions.** Figure pixels change only by their own plots, or every other writer is hooked.

**Validation gap.** Fireman OPUS, Cauldron, Dingo (XOR); Yie Ar Kung-Fu, Darkman (masked).

## Recognise
- XOR figures logic may read, wanted in front (Fireman).
- Every ULA pixel off the clean scenery is figure ink under its own sprite: picture = scenery +
  sprites; the sprite covers the XOR hole where a figure crosses scenery ink.
- Figure-cell attribute painting usually causes the clash: remove it if no logic reads those
  attributes (Fireman: 0xBCDF LD (IX+0),A NOPed, value dead), else patch.attribute-shadow
  (a memory-walking reader: patch.virtual-read).
- No object table (compiled BASIC, Cauldron): key = (graphic, x, y, rows, width); a plot toggles it.

## Probe and stop
1. `render.composition.xor` per plotter.
2. `design.figures_in_front` from the stage-1 answer.
3. Attribute readers in scope before removing figure-cell painting.
4. `cost GAME.z80 --rzx R --at PLOTTER`: long plots need patch.display-atomic-switch.
5. Plots a pass (`tools/probes/rzx_census.py`): one = redraw ends sprites.
Stop when the requirements are settled and no attribute write to be removed has a reader.

## Contract
- State: the ULA bitmap identical to the original at every moment; attributes differ only where
  painting was removed and nothing reads them.
- Time: hooks at plot entry and exit add time: check patch.isr-deferral's predicates.
- Display: sprite pixels = the figure's ink (+ an approved outline / mask); covered from entry to
  exit. Approved changes recorded per game (Fireman: a black 4-neighbour mask, Dean's request).

- Display: software = entry-to-exit coverage (verify); hardware = checklist item "figures solid over scenery; no cell-colour flashes"

## Resources owned
Sprites per figure (+ pending set for the switch), pattern store pages and the slot they map to
during hooks, alt ROM hook ranges.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Cell-colour flashes beside figures (Fireman round 1) | sprite moved only at exit; half-done plot visible | `cost --at` | patch.display-atomic-switch | - |
| Extra figures / garbage in one room (Fireman round 2) | added hook time let the ISR nest a plot | patch.isr-deferral probes | patch.isr-deferral | save/restore globals |
| Sprite left where the figure was wiped or moved (Cauldron) | clears, scrolls, text overwrite XOR figures without an erase | byte trace of the figure's rows between plots | hook every other writer: it ends the sprite | XOR parity alone |
| Figures lose their sprite after a while; shown minus hidden reaches the table size (B.C. Bill) | the verifier skipped plots made by interrupts inside another hook's span, and the table was below the peak of open figures (24); no other writer wiped a figure (`lesson.xor-slot-leak-count-parity-first`) | replay the original with a key set toggled per plot: non-XOR writes inside open figures, peak open keys | check nested plots in the verify; size the table from the peak (big and small slots) | freeing slots in other writers' hooks (no wipe to free) |

## Did not work when
- Commit placed at a call read from a listing (Dingo 0x93CD, a per-level init): count executions first.
- Patterns built from a snapshot whose shifted images are zero: convert lazily from live RAM.
- Old place equal to new taken as "XOR cancels, hide": decide hiding from a layer model.

## Verification
Registers and memory at every hook; plot screen change = old ^ new image of the model; sprite layer
incl. mask vs the model; old + new covered from entry to exit; attribute reads vs the removed
painter; negative controls.

## Evidence
- games/incredible_shrinking_fireman-add-OPUS.md "Build", "Hardware round 1-2"; PLAYBOOK 4 (overlay row);
  LEARNINGS 2.1a (coordinate unit from the address helper).
- `grep -n 'class Model\|def event\|def cover_of\|def verify' nexclash/incredible_shrinking_fireman_add_opus.py`;
  labels `e_ent`, `e_plot`, `e_item`: asm/incredible_shrinking_fireman-add-OPUS_hooks.asm.
Active: records/auf_wiedersehen_monty.json#auf_wiedersehen_monty.overlay

# Keep a wiped figure's sprites until the draw that follows moves them

```json
{
  "schema": 4,
  "id": "patch.keep-until-redraw",
  "revision": 1,
  "kind": "patch",
  "title": "Keep a wiped figure's sprites until the draw that follows moves them",
  "question": "Do figures flicker because the hook hides them at the game's wipe and shows them again at its next draw?",
  "tags": ["sprites", "flicker", "erase", "xor", "object-identity"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": ["entry", "commit"],
  "order": {"cross": ["a once-a-pass hook expires what no draw took over", "a screen clear still hides everything at once"]},
  "owns": {"hook_state": ["a pending byte and the record's identity for each figure"]},
  "examples": ["bounty_bob_strikes_back", "phantomas"],
  "sources": ["bounty_bob_strikes_back hooks: e_pass, x_list (2026-12-28)", "asm/phantomas_hooks.asm: h_later"]
}
```

## Use / do not use
Use when the game takes a figure off (XOR draw, restore) and draws it again later in the same pass, or the next, and the hook follows each call. Not when the wipe and draw are read together and the sprites change once (a list read whole).

**Assumptions.** A draw can be matched to the wipe: the same record pointer and kind.

**Validation gap.** Emulator only; games with two passes between wipe and draw need their own count.

## Recognise
Figures blink or thin out in play though every verify passes; the sprite count drops between a pass's wipes and draws.

## Probe and stop
Over a recording count, each frame, figures the original shows with no sprite (`nexclash/spritecheck.py`). Short gaps that end at the next draw of the same record: this card.

## Contract
- State: display only.
- Time: a search of the live list at each draw. Hook stack: as the hook.
- Display: software = return/boundary only; hardware = checklist item "no figure blinks"

The way:
1. At the wipe keep the sprites on show; mark the figure pending.
2. A draw takes over the pending figure with the same record and palette row and moves its sprites (when the beam is off old and new lines); else it takes a free place.
3. Once a pass, hide what has been pending for two pass marks.
4. Death, pickup, screen clear: hide at once.
Patterns on show are never rewritten: a cut or turned figure takes a second set.

## Resources owned
Pending byte, record pointer and palette row for each listed figure.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| a killed figure stays | no expiry | kill one, step two passes | the once-a-pass hook | a frame timer |
| two figures swap places | matched by record only | two of a kind | record AND palette row | matching by nearness |

## Verification
The verify takes the same rule (pending figures wanted until expiry, and no longer); negative controls: no expiry, and hidden at the wipe.

## Evidence
`grep -n '^e_pass\|^x_list\|^xl_add' asm/bounty_bob_strikes_back_hooks.asm`; `grep -n '^h_later\|^later' asm/phantomas_hooks.asm`.

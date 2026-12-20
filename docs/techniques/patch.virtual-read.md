# Virtual read: a memory-walking reader sees the original byte for every byte the build changes

```json
{
  "schema": 4,
  "id": "patch.virtual-read",
  "revision": 1,
  "kind": "patch",
  "title": "Virtual read: a memory-walking reader sees the original byte for every byte the build changes",
  "question": "Does a reader whose address is not a screen address (random routine, checksum, memory walk) reach bytes the build changes?",
  "tags": ["virtual-read", "random", "checksum", "screen-reads", "hook-library"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": ["mem.reader_walks_changed_bytes"],
  "rejects": [],
  "conflicts": [],
  "phases": ["entry"],
  "order": {"entry": {"after": ["patch.preserve-r"]},
            "cross": ["the painter whose screen write was removed writes the hidden copy instead, every other writer of those cells writes both",
                      "hlib_vread runs with the game's memory map in: hook pages mapped out first"]},
  "owns": {"memory": "param", "hook_state": ["HLIB_V_VREAD"]},
  "examples": ["metabolis", "incredible_shrinking_fireman-add-GPT6_ASTRA", "dizzy1", "treasure_island_dizzy", "heartland"],
  "sources": ["asm/lib/hlib_vread.asm + nexclash/hooklib.py (the shared library)"]
}
```

## Use / do not use
A reader whose address is not a screen address (entropy, checksum, generic memory walk) must see the
original byte for every byte the build changes. Hook the read instruction: the address goes to HL,
`CALL hlib_vread` returns (i) the original attribute where painting was removed (a hidden copy the
painter writes), (ii) the original byte of every patched byte (hook sites, stub, tail, alt-ROM bytes in
0x0000-0x3FFF), (iii) the live byte elsewhere. Collision readers of figure pixels: per-game virtual reads
(the examples; detect.gameplay-screen-readers). No such reader: not needed.

**Assumptions.** The game never writes a patched byte (the verifier's site-write count shows it); the
hidden copy lives where the game never writes; the table and original bytes lie where the reader cannot
read (a page mapped in only during the hook).

**Validation gap.** Library unit tests and controls on the simulator only; no game uses the shared
helper yet. Wait states at 28 MHz are not in the cost.

## Recognise
A read whose address register walks (a step each call, an R-made address), hitting ROM, screen and
RAM in one recording; an unclassified non-plot reader in the survey list. False positive: a drawer's
own read-modify-write.

## Probe and stop
1. Over the WHOLE recording (a short survey misses it): `scan GAME.z80 --rzx R --range 0x0000-0x3FFF
   --range 0x4000-0x5AFF --range 0x5B00-0xFFFF --writers`; a reader PC in all three = a walker.
2. Classify its hits against the build's changes (figure bits, painted cells, patched bytes).
3. Callers decide whether the value matters (score, timer, placement). Stop when every changed byte
   the walk can reach is either covered by the table or proven unread.

## Contract
- State: A = the original's byte, every other register and F as `LD A,(HL)` leaves them; R through
  patch.preserve-r (the helper's M1 count is a constant: `hooklib.vread_cost`). Table:
  `hooklib.vread_changes` (Patch.sites, alt-ROM image against the ROM, extras) then `vread_build`;
  merging gaps only over bytes never written (ROM).
- Time: 273 + 242 N T at the CPU clock (N ranges; N = 0: 279), the same for every address. Hook stack:
  12 bytes (CALL + 10); interrupt headroom: as the hook. One hook level.
- Display: software = return/boundary only; hardware = checklist item "same keys give the original's random events (enemies, timers, score) as the plain build"

## Resources owned
HLIB_V_VREAD (4 bytes of hook RAM); HLIB_VREAD_TAB (1 + 6 N bytes) and the original bytes in a hook-only
page; the hidden copy (game RAM never written, or covered by the table).

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| Play drifts thousands of frames in; pictures all pass | walker read a patched or painted byte | whole-recording reader census | this card | dropping the painter (random sequence changes) |
| 'patched byte reads the build's byte!' at ROM addresses | alt-ROM bytes left out | vread_changes with rom + image | add them | - |
| 'virtual read table N bytes > M reserved' (B.C. Bill: 398 > 208) | the changed alt-ROM span is covered by many ranges from one unchanged source run | the build's `VRead : N table ranges` line | move cold hook code to a page mapped only inside the hook, so the changed alt-ROM span shrinks (B.C. Bill: 19 ranges to 11) | a bigger reserve inside the same alt ROM |

## Verification
`hooklib.vread_verify(read, changes, peek, expect, ranges)`: every patched byte reads the original, the
hidden-copy cells the kept values, the byte either side of each range and random probes the live
byte. The engine's verifier also compares every reader result with the original over the recording.
Negative controls (library): no alt-ROM bytes, every range one byte long, the helper reading live.

## Evidence
- `grep -n 'hlib_vread\|\.sel' asm/lib/hlib_vread.asm`; `grep -n 'def vread_\|def _t_vread' nexclash/hooklib.py`
  (observed: library tests).
- Per-game forms: games/metabolis.md (5,110 placement reads returned the original byte), lesson
  `lesson.r-address-random-reads-all-memory` (heartland), `lesson.add-virtual-read-only-where-data-shows`.

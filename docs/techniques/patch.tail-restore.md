# Tail restore: a temporary start-up tail whose bytes are put back before the game starts

```json
{
  "schema": 4,
  "id": "patch.tail-restore",
  "revision": 1,
  "kind": "patch",
  "title": "Tail restore: a temporary start-up tail whose bytes are put back before the game starts",
  "question": "Where does the start-up tail go when the converter refuses (stack in the top 16K, printer buffer in use) and no game memory is proven dead?",
  "tags": ["tail", "boot", "stub", "alt-rom", "printer-buffer", "stack", "start-up"],
  "lifecycle": "candidate",
  "superseded_by": null,
  "requires": [],
  "rejects": [],
  "conflicts": [],
  "phases": ["setup"],
  "order": {"cross": ["place() / restore_tail run last in apply(), before extra_banks take patch.page",
                      "the restore runs after the tail and before the game's first instruction"]},
  "owns": {"memory": "param"},
  "examples": ["green_beret", "cyberun", "batman", "alien_8", "knight_lore", "pentagram", "gunfright", "jack_the_nipper"],
  "sources": ["nexclash/enginekit.py restore_tail, restored_boot_check", "nexclash/tailplace.py"]
}
```

## Use / do not use
Use in an engine build when `z80tonex.choose_tail_addr` refuses ("no automatic place for the start-up tail") or its place is not proven unread. `enginekit.restore_tail(p, s)`, last in `apply()`, `p.tail_addr` set: the tail's overwritten bytes and a routine go into the alt ROM after the register block (`slot1[1]+20`); the tail jumps there, the routine copies them back (DI, LDIR), repeats the register restore, jumps to the game. `tailplace.place(p, s)` decides: the converter's place if any (byte-identical), else 0x5B00 restored.
Not for: plain conversions (`convert`, survey: no alt ROM; an engine's plain output can use `tailplace.PlainAltrom`); 128K (unproven: `restored_boot_check` compares bank 0 at 0xC000; the register block shows only with ROM 1 selected); `ram_slot1_after_alt` (tail 4 bytes longer than the backup); alt ROM bytes after the register block (`restore_tail` ends `p.altrom` at its code); a register block outside the 48K ROM's 0xFF block (Smash TV style); a game reading that block. No predicate covers these yet.

**Assumptions.** About 95 free 0xFF bytes after the register block, ending by 0x3D00; the game never reads them. The tail ends below 0xC000.

**Validation gap.** No record lists this card in `techniques`; scoped passes are the evidence games' boot checks and ROM paths. Hardware status per game in games/<game>.md; the interrupt window below is unexercised.

## Recognise
The converter's or survey's refusal; `rom_paths` MISMATCH "reads the start-up tail"; tail bytes on screen at start (Green Beret before the restore: 0-26 frames).

## Probe and stop
Call `tailplace.place()` last in `apply()`, print `tailplace.line(info)`, run `tailplace.boot_check(nex, z80, p)` with and without `nexload`; then `nextboot.rom_paths` with recordings (bytes put back are credited; the alt ROM bytes compared). Stop on any problem.

## Contract
- State: at the game's PC every register and RAM 0x4000-0xFFFF equals the patched snapshot, tail bytes included. The alt ROM span after the register block holds the backup, not 0xFF.
- Time: setup only. With interrupts on, the tail's EI lets one interrupt in before the restore's DI: the game's ISR runs once with the tail's bytes present and pushes the restore's address below SP. hook stack: 0 bytes for its own calls and pushes; interrupt headroom: 2 more bytes, once, at start.
- Display: keep the temporary tail out of 0x4000-0x5AFF (`place()` does); then nothing visible changes.
- Display: software = return/boundary only; hardware = checklist item "the game starts as the plain build"

## Resources owned
Alt ROM image 1 after the register block (backup + routine); the tail's bytes in game RAM only until the restore.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| "not in the 48K ROM's free span" | register block too high | `place()` message | fewer hook bytes | code at 0x3D00 |
| RAM differs at the tail | backup short or broken | `restored_boot_check` | restore after every site poke | tail in "dead" memory |
| ROM paths MISMATCH 0x38xx | game reads the free block | `rom_paths` | other strategy | - |

## Verification
`restored_boot_check` boots through the restore; negative control: one backup byte flipped is caught (`selftest --tools`, tailplace).

## Evidence
turmoil: the converter's place under the stack (0x5C83) covered 0x5C8F, which the ROM's print code reads at frame 4,527, and the survey's untouched place (0x5EE0) holds picture data; restored in the printer buffer, both builds, `boot_check` and ROM paths pass (simulator). `enginekit.restore_tail` (from Alien 8): green_beret (0x8342), cyberun (0x5B00), batman_layer2 (0x7BFF), all booted with `restored_boot_check` or ROM paths. Known duplicates, left as they are: `alien_8.apply_restore`, `gunfright` (inline), `knight_lore.restore_tail`, `pentagram.restore_tail` (0x3900/0x3940); `jack_the_nipper.restore_tail` (also jack_the_nipper_2) uses a RAM slot-1 page at 0x3E00. None can switch byte-identically (2026-12-07): the shared backup goes to register block + 20 (0x3C14, 0x2454; alien_8, gunfright: 0x3E04, refused), not 0x3900. Five refused reference snapshots (SP 0xFFCC-0x0000, IFF on/off, PC in ROM) booted clean through `PlainAltrom` (2026-12-07).

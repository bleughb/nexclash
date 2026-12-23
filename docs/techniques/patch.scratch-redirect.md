# Redirect the game's own plotters into a scratch buffer

```json
{
  "schema": 3,
  "id": "patch.scratch-redirect",
  "revision": 2,
  "kind": "patch",
  "title": "Redirect the game's own plotters into a scratch buffer",
  "question": "Can the game's plotters draw a figure somewhere the screen never shows, unchanged, so the hook can turn it into a sprite?",
  "tags": ["back-buffer", "scratch", "redirect", "paging", "sprites"],
  "lifecycle": "active",
  "superseded_by": null,
  "requires": ["render.target.back_buffer", "plot.call_target_redirectable", "mem.hook_page_slot_free"],
  "rejects": ["screen.gameplay_reads_figure_pixels"],
  "conflicts": [],
  "phases": ["entry", "exit", "commit"],
  "order": {
    "entry": {"after": []},
    "exit": {"after": []},
    "commit": {"after": []},
    "cross": ["every plotter loop exit maps the address back before the game sees it",
              "the scratch page is unmapped and the CPU speed restored at every exit"]
  },
  "owns": {"mmu_slots": "param", "memory": "param", "sprite_ids": "param"},
  "examples": ["midnight_resistance", "smash_tv", "jack_the_nipper", "jack_the_nipper_2"],
  "sources": []
}
```

## Use / do not use
Replace the shared CALL target (or entry) giving the plotters their buffer address, so the game's
own unchanged loop draws a converted figure into a scratch copy of the buffer; build its sprite at
the commit. For back-buffer composers whose plotters share an address helper. Do not use when
gameplay reads the buffer's figure pixels, or no slot is free from the ISR while interrupts are on.

**Check first.** 5 of 8 games did not use it: Altered Beast, Solomon's Key (lesson.clean-buffer-composers), Heartbroken (destination is the live ULA),
Inferno (tile writes carry collision ownership), Rick Dangerous (nothing gained).

## Recognise
- A back buffer copied to the screen by a block copy (survey rows).
- Several plotters calling one address helper (Midnight Resistance: CALL 0x7EC1).
- Address in a register: point it at ROM; time and R exact (fist_ii_the_legend_continues, replay only).
- Plotters using SP as a row pointer (Smash TV: `LD (op),SP`): redirect at entry with a trampoline.

## Probe and stop
1. `render.target.back_buffer`: the copy and its source range.
2. `plot.call_target_redirectable`: disassemble each plotter's entry.
3. `isr GAME.z80 --rzx R`: a slot the handler never touches (Midnight Resistance: 2, 4, 5).
4. Every loop exit of every converted plotter (JP NZ / DJNZ / RET).
Stop when each exit has a map-back and the slot is proven free.

## Contract
- State: the game's loop runs unchanged; the buffer under a converted figure is what the original
  would leave minus the figure; flags at loop exits redone on the real address (Midnight Resistance FIXDEF).
- Time: page mapped only inside hooks; 28 MHz inside, 3.5 MHz restored. Hook stack: in the hook
  page; interrupt headroom when IFF is on (Midnight Resistance: ISR uses 20 bytes).
- Display: converted figures appear at the commit, not as the screen copy passes (approved).
- Display: software = return/boundary only; hardware = checklist item "figures appear every frame; none left after level end or shop"

## Resources owned
Scratch pages and slots, hook state, sprites; values in the record.

## Failure lookup
| Symptom | Cause | Probe | Fix | Rejected |
|---|---|---|---|---|
| A figure stuck on screen after level end (Midnight Resistance) | a loop exit (shop / next level) not hiding | list every exit of the game loop | hide all sprites on that exit | - |
| Plot corrupts game memory | a loop exit not mapped back | list the exits | FIX table on every exit | - |
| Commit writes wrong sprites past 51 | 8-bit SPR + N*5 overflow | full-table unit case | 16-bit arithmetic | - |
| A register differs after a redirected draw (H', IY) | the moved address left behind | run the original on from its end, once with the patched values, in lockstep | dead when all registers and memory agree again (same PC each step) | one register's check (EXX / EX DE,HL move it) |
| The commit misses scenes (Jack the Nipper) | hooked at one caller of the copier | every caller | hook the copier's entry | - |

## Verification
Registers and memory at every converted plot and commit; sprite layer = the original plots' bytes;
interrupt safety at every hook instruction; negative control; full-table and exit unit cases;
leftover differences: the lockstep run-on above.

## Evidence
- games/midnight_resistance.md "Patch (phase B)"; games/smash_tv.md (slot 7); jack_the_nipper.md, jack_the_nipper_2.md (slot 1, `dead_after` / `dead_regs`).
- Not applicable: games/altered_beast.md, solomons_key.md, heartbroken.md, inferno.md, rick_dangerous.md.
- asm `decide`, `commit`, `x_m`: asm/midres_hooks.asm; `e_s8`, `commit`: asm/smashtv_hooks.asm.
Active: records/midnight_resistance.json#midres.figures.scratch-redirect

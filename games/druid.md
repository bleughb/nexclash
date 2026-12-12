# druid (48K, top-down maze action: the Druid and monsters in a back-buffered maze)

Techniques: `patch.xor-overlay-keep-ula` (the idea, with an OR plotter: the ULA drawing stays, sprites cover it), `patch.pixel-ownership`, `patch.pattern-cache` idea from `optimise.pattern-cache` (92 figure images)

## Next session
Stage: 2 (analysis decided; build not started). Engine `druid`, sites docs/sites/druid.json (committed, matches the snapshot).
Inputs: game.z80 (sha256 afb06fbc034f), rec.rzx (144,553 frames, human, no autosaves). Branch add-druid.
Start with: the builder reads RESUME.md (private, untracked): facts with addresses, hook list, memory, colours, verify shape.
Open: pattern upload method (DMA or OTIR, evaluate docs/DDMA.md), start-up tail confirmation, palette round with the owner.

## Snapshot and start (0b)
48K. PC 0x0038 (ROM IM 1 handler) interrupting game code (stack returns to 0x705D): a running game, not a loader snapshot. IM 1, DI, I 0x3F, SP 0x68DD, border 0. Plain tail 0x687D lies in 0x6000-0x68DC, whose first access is a write in all 144,553 frames (dead at start); it ends below 0xC000.

## Suitability and coverage (stage 0, whole recording)
Moving figures: yes. Gate: 1 unreached CALL (0x92DD, text printer). No desync. The survey lists no figure plotter because the figures are OR-drawn into the buffer (0x6000-0x6FFF) and copied by 0x8245.

## Observations (measured over the whole recording unless said)
- Drawing model: three copies of the play area (screen rows 64-191): the screen (0x4800-0x57FF), the back buffer (+0x1800, 0x6000-0x6FFF) and a clean scenery copy (+0x5500, 0x9D00-0xACFF, written by the room build 0x7219). The game updates every 3 frames (wait on FRAMES >= 3 at 0x81EF; 61,736 samples of 144,553 frames sit in that wait). Per update: restore each old figure rectangle in the buffer from the clean copy (0x836D, slot 7 by 0x8483), plot the 7 figure slots (0x82B1, once per slot, hidden ones return early), plot the spell shot (0x83BB), then copy buffer to screen for the old and the new rectangles (0x8245 x7, twice; 0x8461 for the shot). A room change redraws all from the clean copy (0x717A, 625 calls).
- Figure plotter 0x82B1: A = slot (0-6), D = y, E = x; hidden if E = 0 or >= 248 or D = 0 or >= 149. The buffer address goes to 0x5B46[slot]; graphic = 0xB000 + 64 x idx (idx at 0x5B2E[slot]); 21 rows of 3 bytes ORed into the buffer, 4 bytes wide after the shift, only rows whose buffer address is in 0x60-0x6F. Pixel model, checked on 1,900 plots: left x = E - 8, top y = D + 43, 24 x 21; exact for E >= 8; for E < 8 the original wraps 1-3 bytes to the right edge of the previous cell row (3% of plots).
- Spell shot (slot 7, 8 x 8, first byte of 8 rows of idx 16-21): x = C + 8 - (C and 1), y from the buffer address, hook point 0x8416 (15 of 15 checked).
- Callers: 0x82B1 only from 0x81E1 (every slot every update). Graphics are never written in the recording (0xB000-0xCCFF).
- Images drawn: slot 0 Druid idx 0-15 (40,549 plots), slots 2-5 monsters idx 32-106 (about 17-18.5k each; types by eights: 32 hooded, 40 beetle, 48 skeleton, 56 snake, 64 bat, 72 eye, 80 slime, 88 demon, 96-106 flames), slot 1 idx 111 (25 plots, a Golem-like piece), slot 6 never. Spell shots idx 16-21 (2,353 draws). Static pictures by 0x9315 (idx 111, 118-120) only in the last 400 frames (title), not figures.
- Windows: the spell / inventory window (draws over the play area, clears attributes at 0x86F9, waits for a key at 0x897A: about 100 stays of 100-930 frames) and the screen clears (0x70BF: new game, title).
- Attributes and pixels: the figure code (0x82B1-0x8460) writes no attribute. No instruction reads a figure's pixels or attributes for logic (see RESUME / Dependency).

## Patch plan (STANDARD 4-5)
- Chosen: overlay. The game draws, erases and copies unchanged; hooks stage each figure at its plotter and commit hardware sprites at the end of the update, after the copy loops. Sprites exactly cover the ULA figure. No game byte changes except the JPs to the hooks. Uncovered levels cannot break a collision read because nothing is removed.
- Rejected: skipping the OR loop (patch.scratch-redirect style): correct for what the recording shows but unproven where it does not reach; gain about 15% of an update.
- Rejected: patch.preserve-r (R never read), patch.attribute-shadow (no figure attribute writes, no readers).
- Hooks: figure.draw 0x8322, missile.draw 0x8416, update.commit 0x823C, and hide-all at screen.clear 0x70BF, copier.entry 0x717A, menu 0x86F9.
- Sprites per figure: 4 of 16 x 16 (24 x 21); 92 images x 4 patterns exceed the 128 4-bit patterns: Druid and shots resident, monsters uploaded on change (pattern cache).

## Not covered (owner: only what the recording shows)
Levels, rooms and monsters never drawn (idx 107-110, 112+; slot 6; the Golem for real), other spell effects, message windows over the play area other than the spell window (0x92DD, 0x8F40, 0x8F83 unreached), the title / intro pictures (left on the ULA).

## Lessons
- [kb lesson.writer-ranking-finds-copier: confirmed here, the figure plotter was found by scanning the buffer] A plotter that ORs into the back buffer is absent from the survey table: scan the buffer range with --writers.
- [local: one game's layout] The hook point can be the OR loop's start (state complete there), not the routine entry.

## Friction
- reuse: [none: survey reused]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: probes were scratch scripts over simrun hooks, dropped]
- scratch: [none: scratch outside the repo]

## Technique use
- patch.xor-overlay-keep-ula: helped: the overlay idea fits an OR plotter, nothing run yet
- patch.scratch-redirect: no help: skipping the OR loop is unproven on uncovered levels

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 12 tool calls.
- 2026-12-13 stage 2 (analysis: drawing model, no attribute or pixel reads, overlay design, sites table, hook list (build not started)): about 1.5 h, about 75 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).

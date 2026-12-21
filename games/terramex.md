# Terramex (128K, flick-screen arcade adventure with an explorer team)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: terramex.z80 sha256 03499608235f, terramex.rzx sha256 cbe8563ad21d, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 24415 (0x5F5F); IM 2, DI, I = 0x8E; up to 28 bytes below the interrupted SP; border 0. Plain: terramex.nex: tail at 0x5C8E (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (142 bytes the game reads there, first 0x5B04); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: the explorer and creatures move over coloured scenery in the 256x128 play area; pixel memory redrawn through 99% of the analysed seconds). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 51148 frames; survey/open_calls.json lists no open site)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer at 0xE000-0xEFFF (256x128 play area, 4096 bytes) copied to the screen by 0x9BEB (93% of pixel bytes, 75% by block copy; called from 0x9BCE and 0x9BD5); back-buffer writers 0x9C7E and 0x9D48 (about 2.9M and 2.4M bytes into 0xE000-0xEFFF) and 0x99A4 (room build, 4096 bytes a call, 36 calls from 0x9911); 0x9DF8 masked/OR plotter (from 0x9DED and 0x9BC7) reading tile data 0x8400-0x883F and two code maps 0xE2C0-0xE57F / 0xE7C0-0xEB7F; HUD panel plotters 0x9EBD / 0x9EE3 (y 136-183, inventory icons); 0xC37F full-screen draw (title/loading screens, bank code at 0xC000). Pacing: IM 2 (I=0x8E, vector 0x8EFF -> 0x5F5F -> 0x9491), 15000 interrupts in 15001 frames; the ISR pages 7FFD (banks 0, 1, 4, 6 at 0xC000) and plays music. Screen bank 5 only. LD A,R at 0x91FB (random, AND n follows) and 0x93A6. 25 self-modified instruction bytes at 0x5FE6-0x5FEE written by 0xC0DB. Clash CLEAR (2.2% of frames, worst 32 cells).
- inferred: figures are composed into the back buffer (0x9C7E / 0x9D48 lead) and the play-area colours are per-cell attributes the copier does not touch; hooks must name banks for any site at 0xC000+.
- unknown: which of 0x9C7E / 0x9D48 draws the explorer and creatures vs scenery; figure colour source; whether the game reads figure pixels back from 0xE000 (collision). Snapshot code: not yet (stage 0) compared beyond the A0 check's clean-dump step.

## Patch plan (STANDARD 4-5)
- Roles (read, A1): main loop 0x9018 (no HALT: CPU-paced; 0x9040 CALL 0x9B22 once a loop); 0x9B22 draws the five figure slots of the table 0x5B04 (4 bytes each: x, y, graphic, flags bit 7 = mirrored; graphic 127 = empty slot) into the back buffer 0xE000-0xEFFF (screen layout, 128 lines) by the masked plotter 0x9C7E (graphic 0x6000 + 72 * n, 3 columns x 24 rows; mask from the game's table 0xFF00 over the row above, the row and the row below: a 1-pixel paper surround), then the item plotter 0x9DF8 (slots 0x5C0E, 0x5C13, 0x5B99: graphic 0x8400 + 72 * n, x on a cell column) writes the back buffer and the screen, then the dirty-box copier 0x9BEB copies the old (0x5AE4 table) and new boxes (0x5B04 table) to the screen, then 0x9D3C (0x9D48) puts the room tiles (map 0xF800, tile data from (0x5B72)) back under every figure. 0x9880 sets up a room (0x99A4 builds the whole buffer, screen and attributes); 0x906D leaves play (game over / quit to the front end). The game reads no figure pixel back: every back-buffer read is the plotters' own read-modify-write (0x9CB8, 0x9CBD, 0x9CE7, 0x9E3E) or the copier (scan over 6000 frames); collisions use the tile map 0xF800.
- Routine 0x9C7E: figure plotter. Evidence: 0x9CBB LD (BC),A
- Routine 0x9DF8: figure plotter. Evidence: 0x9E41 LD (DE),A
- Routine 0x9BEB: screen copier. Evidence: 0x9BFF LDI
- Routine 0x9D48: erase. Evidence: 0x9D7E LD (HL),A
- Routine 0x99A4: back buffer writer. Evidence: 0x99DF LD (BC),A
- Chosen: patch.scratch-redirect (call target redirectable true: the plotter stores 0x9CBB, 0x9CC0, 0x9CEA and 0x9E41, 0x9E46 are single LD (BC),A / LD (DE),A that become LD A,(BC) / LD A,(DE), same length and time, A reloaded after each; hook page slot free true for a hook with interrupts held off (the ISR 0x5F5F -> 0x9491 writes 7FFD, which maps the ROM over slots 0-1, so hooks run DI and give IFF back); gameplay reads figure pixels false: buffer readers above). Rejected: patch.xor-shadow (composition is masked AND/OR into a back buffer, not XOR: 0x9CB9 AND E / 0x9CBA OR H); patch.attribute-shadow (no figure routine writes an attribute: 0x5800-0x5AFF writers are the room build 0x99BC, the HUD 0x9528 / 0x9464 / 0x8F9C and the front end 0xC38C / 0xC399 / 0xC1D2).
- Blitter evaluation: not used in the first build because the copier 0x9BEB runs unchanged (dirty boxes of 4 x 24 bytes, zig-zag LDI/LDD: short rows a DMA set-up would not repay) and the figures leave the ULA; candidate for later: none measured (docs/DDMA.md).
- Default 1: every figure a sprite: the five 0x5B04 slots (0x9C7E, one caller chain 0x9B52 -> 0x9C6A) and the three item slots (0x9DF8 from 0x9DED and 0x9DF4), shown at the commit after the copier (0x9BD5), solid inside the game's own mask with the mask surround in the paper colour (black: the play area's paper is black or bright black at every figure, measured).
- Default 2: scenery, HUD (score, inventory 0x9EBD / 0x9EE3), text stay on the ULA.
- Default 3: depth: the original's draw order: slot 0 (the explorer) first, slots 1-4, then items; later on top.
- Default 4: colour: figures write no attribute and take the cell's ink, so (standing answer, Colour none) each figure type's most common on-screen ink, measured over 15000 frames: the explorer (graphics 0-35) white; creatures 81-84 white, 88-91 bright white, 92-95 white, 96-99 bright magenta, 100-103 white, 36 / 44 / 153 / 154 yellow; items: their own most common ink (bright magenta, white or yellow).
- Default 5: sprites off at room set-up (0x9880) and on leaving play (0x906D); the next commit shows them again.
- Not covered: 0x9A09 / 0x9A2F redraws a foreground tile block over the explorer (11 loops in 51148 frames): the sprite stays in front there; listed as unconvertible.
- See-through: no (the plotter masks: 0x9CB9 AND E).
- Design asks: effects, outlines, unconvertible, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Open
Toolkit: the A0 survey crashes on 128K recordings in survey.tile_layer_maps (slice of the paging Memory); fix belongs in a toolkit PR.

## Lessons
- [deferred Open: reconsider when the 128K survey slice fix lands in a toolkit PR] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (slice of SkoolKit's paging Memory through simrun.W, TypeError), about 15 minutes lost, not counted; rerun with a slice-capable Memory outside the checkout passed. Warning sign: any 128K snapshot.
- [none: intake only, nothing new worked] worked: none

## Friction
- reuse: [none: intake only]
- retries: [none: the survey crash was not counted as an attempt]
- environment: [local: 128K survey crash worked around outside the checkout] a preload that gives SkoolKit's paging Memory a slice path, no toolkit file changed.
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).

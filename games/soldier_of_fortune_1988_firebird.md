# soldier_of_fortune_1988_firebird (48K, side-scrolling platform action, elemental quest)

## Next session
Stage: B1 open (stopped early 2026-12-20, no attempt spent): predicates settled and the build design below; sites table docs/sites/soldier_of_fortune_1988_firebird.json written (17 sites, footprint matches). No hooks, engine or build yet. Inputs: Soldier of Fortune (1988)(Firebird)[a].z80 (md5 f9290117, a cracked snapshot; the owner approved using it on 2026-12-20 because the original is no longer on the owner's games database), machine.rzx + aim.rzx (machine played, 6,871 frames). Start with: B1 step 3, the three hooks in "B1 build design".

## Snapshot and start (0b)
48K, PC 0x0298 (ROM), IM 2 with interrupts off, I = 0x3F, SP 0xFFF8, border 0. The snapshot is taken before the game starts. The plain-.nex build fails: SP is in the paged top 16K, so no place for the start-up tail (survey asks for --tail on memory the game never reads before writing).

## Suitability and coverage (stage 0)
- Moving figures: unclear (49% of seconds redrawn); the preview shows a hero and a monster walking over a scrolling map, so figures move.
- Gameplay reached: yes, the preview shows the hero sprite and a monster inside the game window, HUD with score, lives, diamonds.
- GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 10 (recording: machine.rzx + aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: IM 2, handler JP at 0xFDFD (vector table 0xFE00-0xFF00 filled 0xFD) entered 1,819 times in 6,871 frames; pacing frame-wait; xor yes. Writers: 0xD431 (1.1 MB pixel bytes, 77% block-style stack writes), 0xC2F3 and 0xC280 (cell printers, 8 rows per call, text and HUD), 0xEAEC / 0xEAEE (clear screen), sprite writers around 0xCB16 and 0xCD4D..0xCDA2 (read, XOR, write).
- observed: machine controls: start Y, ENTER, SPACE; key 7 moves ink down; the code reads ports 0x7FFE, 0xDFFE, 0xEFFE; the machine found one room set only.
- inferred: 0xD431 draws the tile background by stack writes, the sprite writers XOR over it on screen (no separate back buffer; see Source comparison in OUT/SF1.md).
- inferred: 0xCB18 XORs the screen byte with sprite data (read, XOR, write back); 0xCD4D writes the 4-wide sprites; 0xD3D5 PUSH DE fills tiles; 0xC304 prints 8 font rows; 0xEAEC clears pixels and attributes.
- unknown: which keys are left, right, jump, fire; the survey's "back buffer" guess at 0xC4C0-0xC4FF; the figure colour model.

## Patch plan (STANDARD 4-5)
- Routine 0xCB16: figure plotter. Evidence: 0xCB18 LD (DE),A
- Routine 0xCD4D: figure plotter. Evidence: 0xCD4D LD (DE),A
- Routine 0xC2F3: character printer. Evidence: 0xC304 LD (DE),A
- Routine 0xEAEC: other. Evidence: 0xEAF8 LDIR
- Chosen: none: 0 eligible, 20 deferred; design.no_figure_clash, routine.display_only_effects and screen.gameplay_reads_figure_pixels are not settled (the XOR plotter reads the screen it draws on, so patch.xor-overlay-keep-ula and patch.xor-shadow wait on a B1-style probe). Rejected: none ruled out.
- Blitter evaluation: not used because no figure copier exists to speed up (figures XOR straight onto the screen, the background is drawn by stack writes) and the design is not yet chosen (docs/DDMA.md).
- Design asks: effects, see-through, outlines, colour differs
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## B1 probes (predicates settled; scope: machine.rzx 6,001 + aim.rzx 870 frames)
- render.composition.xor true for the figure pixels: 0xCB16 LD A,(DE) / XOR (HL) / LD (DE),A and 0xCD6D LD A,(DE) / XOR L / LD (DE),A; the same plotters overwrite attributes (render.paints_figure_attributes true: 0xCB02 and 0xCD4D..0xCD53 LD (DE),A with the entry's colour).
- screen.gameplay_reads_figure_pixels false: pixel readers are the plotters' own XOR, the scenery renderer's edge-join OR (HL) (0xD18A, 0xD19C, 0xD1CF, 0xD1E1, 0xD309, 0xD31F, 0xD353, 0xD369, 0xD210, 0xD222, 0xD397, 0xD3AD), the clear (0xEAF8 LDIR), a HUD cell copy (0xA690) and the screen packer 0xA887 (whole screen into the 0xEBFD work buffer, display only). Attribute readers: 0xC178/0xC180 (HUD cell 0x5A88), 0xEB04 (clear), the packer. Not reached: other levels.
- design.figures_in_front true: standing answer 3 (depth as the original) and the original draws figures last: the list dispatcher 0xC9FA runs inside the renderer after each tile row (0xCA05 CP E against the row key), XOR on top, no mask.
- One plot per scenery pass: 0xCA22 (JP (IX), one per figure) 1,589 times, 0xD431 1,568 times in 6,000 frames: no XOR erase pass; the next pass redraws the scenery over the figure. Clear 0xEAEC once.
- IM 2 handler 0xA223 returns with RET and no EI: interrupts are off everywhere but the frame wait 0xA25F (EI, spin); the renderer and plotters use SP as a data pointer, so a hook there must not push.
- design.no_figure_clash, routine.display_only_effects: not needed by the design; no_figure_clash goes to the B2 visible-colour gate.

## B1 build design (patch.xor-overlay-keep-ula: ULA bitmap unchanged)
- Chosen at B1: patch.xor-overlay-keep-ula (render.composition.xor true: 0xCB18 LD (DE),A; design.figures_in_front true: standing answer 3). Rejected: patch.xor-shadow (the renderer ORs onto the screen and packs it: every such writer would need a fold; overlay keeps them exact).
- Figure-cell colour removed: OR operand 0x58 at 0xCAF6 and 0xCD49 to 0x38 sends the fill stores into ROM (ignored), so cells keep the scenery colour; nothing reads those cells in scope. CLAIM: check the Next ignores the writes with the build's alt ROM mapping (no Layer 2 write paging).
- Hooks (alt ROM stubs, hook page mapped at slot 4 by NEXTREG only, own stack): 0xCA1E figure start (store SP to the list pointer as the game does, copy the screen window at DE: 6 bytes x 40 rows), 0xC9FA figure end (window XOR copy = the figure's ink; 4-bit patterns, sprite at the window, colour = the entry's attribute ink), 0xD431 frame start and 0xEAEC clear (hide all figure sprites).
- Verify: registers and memory equal at each hook; attributes may differ only in cells the original fill painted (the patched value = the value before the fill); sprite layer = window diff in the entry colour.

## Lessons
- [card patch.xor-overlay-keep-ula] process: count plots per scenery pass before choosing when a sprite ends: one dispatch per pass (0xCA22 1,589 times, 0xD431 1,568 times in 6,000 frames) means the next pass ends it, two means an XOR erase pass.
- [backlog] process: a figure-cell colour fill whose high byte comes from OR 0x58 can be sent into ROM (OR 0x38) instead of hooked, if the build leaves ROM writes ignored; untested claim, needs a hardware round (BACKLOG A123).
- [backlog] process: design.figures_in_front reads "false when figures keep the game's own depth rule", but an XOR game's own depth already puts figures in front (standing answer 3); the definition should say which (BACKLOG A124).
- [none: nothing new worked at stage 0] worked: none

## Friction
- reuse: [none: no known engine]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 B1 started (Claude Opus 5.5): probes, predicates, design, sites table; stopped early before the hooks.

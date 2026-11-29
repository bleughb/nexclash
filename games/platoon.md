# Platoon (Ocean, 1988, 128K)

## Next session

Stage 0, recording coverage. Branch `add-platoon`, source `77983489`. The owner's visual and timing decisions are settled.
Supply a short original-game RZX showing a soldier examining a booby-trapped object in a village hut. Start before pressing Up to examine and continue until the animation finishes and control returns.
Replay it in overlay 0. Check the object type at 0x7648, the trap at 0x7695 and the CALL at 0x7A93 to the masked figure renderer at 0x82F9. Capture the figure IDs and positions at entry.
The archive, nine supplementary RZXs and the original TOSEC inputs are in `reference-local/platoon/`. Private logs and capture scripts are in the pilot's `runs/platoon/to-test/`.

## Intake and reachability

The archive played all 38,624 frames without desync. It reaches the honourable discharge and returns to the title. The 128K program exchanges code starting at 0x7100. The section selector at 0x704B changes at frames 19,335 (0 to 1), 33,666 (1 to 2) and 38,381 (2 to 0). The full instruction census counted 189,720,291, 130,352,673 and 52,447,370 instructions in the three states. The archive describes the tunnel and bunker separately as cheat levels 2 and 3. Both occupy overlay 1.

| Survey question | Evidence |
|---|---|
| Why does 0x67CB have 9,854,720 pixel-byte writes attributed to it? | The routine indexes a word table. Its own instructions read two bytes and return a pointer in HL. The survey uses a shadow call stack. The game's stack-driven screen copies and nonlocal returns defeat this attribution. |
| Does the original use 0x70FD? | The saved start already has the relocated loader. Code at 0x636A copies the loader from 0x70F1 to 0xFD00 on first setup. The equivalent CALL at 0xFD0C reads the section-length table. It ran three times. The source CALL ran zero times. |
| What is the missed block at 0x85C8? | The jungle's five-soldier selection panel. 0x85C8, 0x85D5 and 0x85E2 fetch row addresses for the two supplies and the hit marks. 0x85F2 draws one eight-row mark per wound. 0x8609 selects the soldier, 0x8618 and 0x8641 select areas to highlight, and 0x86BA checks the candidate soldier. The short survey table truncates the last two addresses. |
| Can the panel run from original play? | From archive frame 3,000, 155 frames holding 6 led to an injury. Symbol Shift opened the panel. The 270-frame input-only branch reached the eight sites 5, 5, 5, 1, 3, 3, 3 and 2 times respectively. All 270 frames replayed. |
| Which real figure callers were missed? | Overlay 0 missed 0x7A93 and 0x8258 to 0x82F9. Overlay 1 missed 0x7C19 to 0x8BA6. Overlay 2 missed 0x7C62, 0x7C85, 0x7D9A, 0x7E59, 0x7E90 and 0x7EC7 to 0x84ED. The archive reached those three renderers 9,610, 6,291 and 1,015 times. |

Input-only branches recovered eight of the nine figure sites. They replayed for 144, 194, 19, 20, 67, 3, 3 and 3 frames respectively (see the addresses in the record). Including the panel, the nine supplementary recordings replayed for 723 frames without a desync. The search ran 162 input trials over 72,292 frames in the first two overlays and 22 over 7,315 frames in the last. Thirty more trials over 2,250 frames started beside the village objects.

One real CALL still has zero executions. In overlay 0, examining object type 0x0F branches at 0x764A to 0x7695, applies a wound, selects action 9 and seeds an 18-count animation. The loop at 0x7A6F selects graphics 0x34 through 0x37 and calls 0x82F9 at 0x7A93. The message table includes “A VIET CONG BOOBY TRAP”. The existing playthrough bypasses this event. Seeing the same graphic from a different caller does not establish its placement or clipping here.

## Target, loading and boot

The original TOSEC Ocean [128K] snapshot and the RZX start have identical contents in all eight 16K RAM banks. PC is 0x0298 versus 0x029B. Both have SP 0xFFFA, IM 2 and 7FFD 0x10. Packaging can use the original dump with the recording's saved registers. A diagnostic made by the toolkit rebuilt to exactly 154,880 bytes, with zero changed game-bank sites and one new stub bank (10). No unpacker installation is needed at startup. Runtime hooks in overlay memory would still need to survive its three exchanges.

The original [48-128K] TZX uses SpeedLock. SkoolKit simulated the tape on a 128K machine for 185 emulated seconds. The resulting 6,912-byte picture has MD5 `fbd7815d275e476af3afa86d275f8060`. Comparison with the snapshot picture found 48 bitmap bytes and six attribute bytes differing, all within the visible loader counter at x 184 through 231 and y 120 through 127. The diagnostic uses SCR1 and `build_screen=nex`. An OverSpec menu run showed the picture while patching and then reached the scrolling jungle.

The full access scan found 0x8BDD through 0x94FC write-first. The 79-byte start-up tail occupies 0x8C00 through 0x8C4E. With printer-buffer restoration the resume-state diagnostic passed both boot models with zero errors, including the NEXLOAD starting state. The toolkit register comparison excludes R. The DivMMC automap check passed. The plain CLI rebuild from the TOSEC target is separate (147,968 bytes, MD5 `2ffca4dbbee3dad56f7b2365fdbceac3`). Direct CLI conversion from the RZX start left 256 printer-buffer differences under NEXLOAD. The menu diagnostic restores those bytes.

## Feasibility and standing decisions

Original colours, opaque black lines, no white outline. Move every moving figure, pickup and figure-drawn effect into the 128-sprite setup. Preserve foreground cover, the HUD, screen reads, AY sound and original pace. All trainers default off. Enhanced colours are deferred. No engine, hook profile or release build has passed intake.

The three SP-driven screen writers at 0x8134, 0x8A84 and 0x88ED ran 555,174, 400,023 and 117,126 times in their respective overlays. They publish bytes that already combine the scenery and figures. The jungle plot at 0x83F6 and tunnel plot at 0x8C19 apply mask and image bytes in the back buffer. The final overlay shifts mask and ink in separate register sets and combines them at 0x860C. Replacing the three display stores would lose the source masks.

| 240-frame archive slice | Sampled byte stores | Source-owned pixels | Owned pixels invisible to a screen difference | Distinct before/after byte pairs with multiple true masks |
|---|---:|---:|---:|---:|
| Jungle, frame 3,000 | 5,202 | 25,944 | 13,397 | 113 |
| Tunnel, frame 21,000 | 4,800 | 28,200 | 14,873 | 30 |
| 3D jungle, frame 34,500 | 2,416 | 6,277 | 3,264 | 122 |

All 12,418 sampled stores matched the source formula. Track ownership where scenery covers a live figure, starting at the source-level mask and continuing through foreground overwrites and screen copies. The shared pixel-ownership renderer expects those inputs. The display stores alone cannot supply them. After closing coverage, test the shared renderer against overlapping figures, including the trap and the mirrored jungle path. Build the atlas from game graphics ahead of play. DMA is a candidate for pattern publication. Core-gated DDMA also needs a measured fallback and cannot compute these per-bit masks. No merge or timing claim was made from this probe.

The game accepted 30,699 interrupts in the 38,624 archive frames. Before its display copy it enters 0x69CB, saves SP, installs the vector target 0x6863 and enables interrupts. That target restores the saved SP and vector. The old path polls 0x5CE8 and dispatches the section callback. The resident handler reads R, scans controls, and pages bank 1 for the AY player at 0xC0C1. Keep the interruptible wait and the original sound path.

| Original pacing sample | Update intervals | Median T per update | T from limiter to first interrupt, min / median | Share below 5 ms |
|---|---:|---:|---:|---:|
| Jungle | 50 | 264,738 | 2,000 / 28,403 | 18% |
| Tunnel | 39 | 366,438 | 5,799 / 40,090 | 2.56% |
| 3D jungle | 50 | 327,820 | 621 / 16,861 | 54% |

Each cut contains 240 archive frames. The pacing probe reports 241 boundaries per cut. These are uncontended original-game samples. The release needs measured pace within 2% over the full run and each third, the extra DI limit of 5 ms, flicker and soak checks.

## Trainers

The two 128K sources contain 21 candidates. All 30 archive writes matched their intended live overlay bytes or supplied guards. Level 1 lives in fixed banks 5 and 2. Archive levels 2 and 3 need physical bank 6 at offset (address minus 0x7100). Level 4 uses bank 3 at that offset. Applying the later trainers directly to the start's CPU addresses would alter the wrong game code.

| Decision for further work | Measured effect on original play |
|---|---|
| Keep jungle infinite ammo, grenades, hits and morale as candidates | All 16 combinations passed both scripted branches (415 frames per combination). Shooting spent two rounds, a throw spent one grenade and an injury added one hit in the controls. Each option held its own counter. |
| Hold jungle infinite lives and immunity | In a 240-frame walk both suppressed the normal hit. Lives changes a conditional damage path. The trap calls 0x7A31 directly. Immunity changes an action-table pointer and also patches morale. Their names overstate the proven coverage. |
| Drop all three entries in the short 128K file | The grenade option blocked the throw. The control threw four grenades. The morale option still lost morale and the hits option still took a hit. All five supplied original-byte guards matched. The separate 48K file is outside this release. |
| Tunnel hits, morale and ammo are candidates | Two 600-frame branches per variant. Hits held at zero against two or three in control. Morale held at 29,850. Firing held ammo at 144 against 66. Of the two patched wound sites, 0x7BED was exercised in these branches. |
| Drop “Harmless Tunnel Enemies” under that label | It jumps to the encounter exit at 0x74DC. The normal damage path disappeared, and the firing run spent 89 rounds against 78 in control. It skips the encounter. |
| Bunker hits and morale are candidates. Hold bunker ammo | In idle play the control took one hit and lost 1,967 morale. The respective options held each value. Ammo stayed at 133 in both firing runs and the patched spend site was absent. |
| Final-scene ammo and infinite time are candidates. Hold hits, morale and immunity pending matched damage | Control firing spent 22 rounds from 137. Patched ammo stayed at 137. The individual hits and morale trials did not trigger the damage store. Immune to enemy fire clears the hit-request value, but the control took zero recorded hits in that comparison. |
| Two new candidates, one-hit Barnes and five-minute airstrike | The final overlay initializes Barnes to five hits and the timer to two minutes. Setting the original operands at 0x7141 and 0x714B to 1 and 5 respectively worked from the physical bank before loading. Together with archive infinite time, all eight combinations reached the real victory printer. An ordinary win took five direct hits. One-hit took one and reached zero 325 frames earlier. Infinite time held either selected starting value. Publication elsewhere is unknown. |

These are original-game checks. Cross-section NXC trainer combinations on a release build remain unverified.

## Hardware checklist

- Boot from the original Ocean file. See the loading picture, title and first scrolling scene. Check DivMMC automap and controls on the board.
- Open the squad panel with a wounded soldier. Switch soldier, close it, and check for old sprites. Examine the booby-trapped object and watch its complete animation.
- Test the village, tunnels, dark bunker, 3D jungle and foxhole. Check shots, pickups, foreground cover and opaque black lines. Listen for changes to AY music and effects across section changes.
- Check the default-off trainers, death and ending on the release build. Hardware testing awaits that build.

## Lessons

- [local: Platoon's word-table helper was misidentified by call-stack attribution. The three live overlay identities and native instruction counts identify the real masked plotters.]
- [local: the same CPU address can be a plot CALL in the jungle and a shift instruction in the final section. Scope every coverage count and trainer to its overlay.]

## Technique use

- detect.pacing-structure: used the pacing census to sample the original wait before each of the three display copiers. The final overlay had the shortest observed slack.
- pacing_census.py: helped locate the section-specific callers and measure the first accepted interrupt after the wait.

## Friction

- reuse: [local: used the toolkit plain converter, RZX replay, boot model, NXC writer and pacing census.]
- retries: [local: used the converter's printer-buffer restoration for the menu diagnostic after the stricter NEXLOAD check.]
- environment: [local: extracted the named main dumps from the local TOSEC archive.]
- hand-rolled: [local: counted actual instructions per loaded overlay and recorded control-only branches from archive checkpoints.]
- scratch: [local: the private pilot folder retains the input search, renderer samples, trainer tests and menu captures.]

## Stage log

2026-11-28, stage 0. One intake session, about 20 minutes, one owner brief. Coverage remains open at the village trap. No release stamp.

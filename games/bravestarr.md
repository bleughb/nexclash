# BraveStarr (Go!, 1987)

## Next session

The 1.0 build targets the original Go! 128K TOSEC file. The hardware checklist is the next owner step. The trainer diagnostic remains separately available. See the release measurements below. The checkout contains sources and recipes. The private reference directory holds the retail inputs and painting sheets.

## Release 1.0

The player, walking and flying actors, pickups, bullets and burst effects use the native mask and image data. All native game writes still reach the back buffer and the ULA. The renderer takes the last masked writer at every covered pixel, including writes that leave its colour unchanged. Odd XOR parity displays black wherever the resulting native bit is ink. Even parity cancels. Erased pixels reveal the underlying screen.

The original graphics have black ink and opaque paper with no separate actor colour byte. We selected the most frequent paper observed in unclashed poses. The player, most figures and small objects use bright cyan. The 16-row actors use ordinary yellow. The original mask determines holes and edges. No white outline is added. The map arrow, dialogue portraits, text, HUD and score entry remain native UI.

The builder unpacks the player's file and compiles the masked poses in 4bpp for their shifts and orientations. In play, the hook combines atlas pixels in draw order, stages occupied tiles in the hidden half of pattern memory, then runs the native bitmap and attribute copy. It commits sprite attributes outside rows 64 to 175. The first version overlapped the scan in 886 of 916 free-running transfers. The round 4 build crossed the active rows on zero of 944 free-running transfers over 4,000 fields and zero of 1,200 update-keyed transfers on two JNext routes. It initializes all 128 slots. Up to 64 fit in one pattern half. The archive needed at most 40.

Verification uses the pinned OverSpec core and SkoolKit. The archive exercises 6,459 gameplay copies, 64 victory copies and one reset copy. For each copy the original stores supply the independent ownership oracle. The Z80 hook is checked against 30,360,064 hardware pattern samples including transparent pixels. The per-call comparison covers CPU, refresh, MMU and the 48K game window. A separate continuous replay starts from the identified archive state and checks the visible screen and back buffer after every field, plus the exact native game read and sound output streams. The packed installer is independently tested at the earlier unpacked entry.

The earlier build was 4.44% slow on updates 441 through 460. In this street scene the player jumps amid four actors. There are 0 to 4 live shots per update, 8 XOR bursts, and a masked effect on the last 5 updates. The display uses 18 to 33 occupied tiles per copy. Four transfers missed the first safe border and the line counter wrapped before the limiter sampled it again. Clearing only touched 32-byte strips cut preparation from 3.87 to 1.99 ms. Unrolled masked rows and the early occupied-tile test cut the mean ownership and upload phases from 8.97 and 6.41 ms to 7.24 and 4.19 ms. Both builds still sent the same 461 tiles across those updates.

The hook counts time while waiting for the border, reserves space for the sound interrupt before a visible transfer and allows for the original copy's memory contention at its starting scanline. It does the work at 28 MHz, runs the native interrupt at the caller's speed and restores that speed on return. All three copy callers returned correctly at 3.5, 7, 14 and 28 MHz. The copy takes 77,119 uncontended T states.

JNext measured 48.19718 s original and 48.21744 s release over 600 update-keyed intervals (seed 1), a 0.042% slowdown. Seven state bytes matched at every update. Updates 441 through 460 improved from +4.44% to +1.111%. Across all 581 overlapping 20-update windows the range was -0.011% to +1.269%. The slowest was 455 through 474. Chronological thirds rounded to 0.00%, 0.00% and +0.12%. Original-cost thirds rounded to 0.00%, 0.00% and +0.11%. Seed 2 also passed every window, from -1.314% to +1.892%. Seed 1 delivered 50 interrupts per second on both builds. The longest gaps were 20.2643 ms and 20.2650 ms. The 300-frame flicker comparison saw 84 picture changes over 83 updates on the sprite build and 156 over 83 on the original. It found zero out-of-step frames, vanishings, attribute flashes or picture transients.

Rebuild the release patch with `python -m nexclash.bravestarr patch TARGET.z80 BraveStarr.nxc`. A normal `auto` build also selects the three checked trainers. `python -m nexclash.bravestarr sheets TARGET.z80 OUTPUT_FOLDER` regenerates the reference and painting sheets for 56 masked poses. XOR colours depend on the final native screen. The owner can repaint the masked poses using the toolkit's recolour command.

The 15-minute JNext soak reached 45,000 video frames on each build. Of 451 samples, the release had 450 distinct pictures and the original had 451. Neither run reported a freeze, loop or crash. All eight trainer combinations also ran 9,000 free-running frames apiece from the final NXC. Both gargoyle types appeared with the cheat off and were absent with it on. All four full-firepower selections reached 16 active projectiles. Cold OverSpec captures cover the menu, original loading picture, title, combat and scrolling.

## Target

- The original Go! 128K TOSEC file has MD5 54806bd3eb71452ae2342a5d034ac015. PC is 0x5BAD with bank 0 paged in. The 48K original e71532aeaa70240c72ead895b197960e is already at the title. Its three banks differ from the RZX in 282 bytes.
- SkoolKit 10.1 reached the first title interrupt at 0x8181 from the 128K dump in 150,024 instructions. Only 36 bytes differed across all eight banks. At entry 71, all 131,072 bytes matched the recording except stack bytes 0xBB33 and 0xBB37 through 0xBB39. This identifies the 128K original and accounts for the apparently close 48K match.
- The survey's 0x5B00 tail applies to the RZX start. The packed target executes in that printer buffer. Any packed-start build must establish its own tail location and preserve the unpacker through NEXLOAD.
- Four single-byte trials from the packed original reached the same first interrupt. A marker at 0xF7D8 changed only live 0xF355, inside a player-plot branch operand. Changing the starting gun at packed 0xC9EC also changed live 0xD7FB and 0xE7D5. The two gargoyle markers each changed only their intended byte.
- An ordinary snapshot patch of the plain survey build would carry 21,327 changed bytes from the game's banks in 618 runs. Its 24,419-byte site table fits the loader but includes game code. In the initial images, 3,201 opcode addresses visited during replay in the range 0xC800 through 0xFA64 differ between packed and loaded memory. The toolkit refuses a separate --start on a snapshot target.
- The original TZX has five data blocks. Its reconstruction table found four matching runs totalling 70 bytes. It would carry 41,589 bytes across 359 sites, above the 8,192-byte allowance. The table would take 43,487 bytes against a 24,576-byte limit.
- loading.scr comes from a simulated load of that TZX, before unpacking. All 6,912 bytes match the loading picture in bank 5 of the original 128K dump. MD5 4362c0b070148efa29c4019d4a4a0d78. The raw sequence is absent from the TZX. Use SCR1 and build_screen=nex for a snapshot patch.
- The post-unpack comparison described below resolves the packed-target question.

## Packed-start diagnostic

The NXC changes the byte at 0x5DAD from C8 to 20. The unpacker runs to its own final branch, which enters the installer at 0x2000 in Next bank 10. The installer applies the selected trainers, restores that byte and clears the 53-byte startup tail at 0x5DC0. Its exit unmaps the high page and returns through the original branch at the original stack depth. DivMMC automap is off at handoff.

NEXLOAD may overwrite 0x5B00 through 0x5BFF while those addresses still hold executing unpacker code. The NEX keeps its own file handle, seeks to offset 0x3800, reads 256 bytes into bank 10, closes the handle, then copies them to bank 5. The player supplies those bytes. An intentional 256-byte overwrite broke the control without recovery at PC 0x5BD3. The recovery build reached 0xC800 for all eight trainer combinations. All 131,072 bytes and CPU and paging registers matched the independent 128K run, allowing only selected trainer bytes. With all options off the entire game RAM was identical.

With the diagnostic switch off, the NextZXOS dot command writes a Z80. Two packed locations feed only the gargoyle tests. The other cheats use two of the original unpacker's three post-decompression write records at 0x5BE8. At handoff that table accounts for zero, three or six extra bytes in bank 5. Across all eight masks there were zero unexplained differences. With every option off the packed file itself is identical.

The native dot menu produced all 16 outputs byte-for-byte and showed the tape picture during patching. The toolkit's optional embedded NEX menu cannot retain the NEXLOAD file handle. On this machine the OverSpec sidecar boots a private NextZXOS 2.10 card and uses the original dot menu. The owner copy is named trainer diagnostic. It leaves the game's original renderer active.

## Feasibility

- The unmodified RZX completed all 37,218 frames in one segment. The supplied survey found 14,993 accepted interrupts in its first 15,001 frames. It attributed 2,492 calls to the main copy in that prefix. Full replay reached the main copy at 0xCA0A 6,459 times, the ending copy at 0xCEFF 64 times and the title/reset copy at 0xC99E once.
- 0xF7D8 transfers 32 bytes from 36-byte source rows, starting at 0xB604, into ULA scanlines 64 through 175. It also copies 14 rows of 32 attributes from 0xC5C0. Each call transfers 3,584 pixel bytes and 448 attributes.
- A writer scan through frame 1,600 identified masked AND/OR draws with saved backgrounds at 0xF357, 0xF426 and 0xDBAD. The XOR projectile at 0xF03F draws eight rows. A separate effect at 0xEEAA toggles two bytes on each of eight rows. Late masked writes also reach the attribute buffer. Following only the large copy loses figure identity. Removing only masked figures leaves the XOR effects.
- The full recording reached 0xF32D 6,524 times, 0xDBAD 3,511 times, 0xF03F 51,156 times, and 0xEEAA 6,459 times, including inactive checks.
- HALT at 0xCA09 precedes the in-play copy. The pacing probe measured 372 intervals through frame 2,100. Median 282,203 T-states per update. The wait before the next interrupt had 128 T minimum and 30,936 T median. One interval spanned a 111-frame transition. A 1 ms addition exceeded the measured slack in 4.03% of intervals. The probe saw sound-port writes at 0x830F and 0xCCEC. No patch timing budget or speedup has been established.
- The shared skip-call probe accepts only a flat 48K state. A bank-aware check is still needed for registers, original RAM, screen reads, sound and interrupt delivery. DMA is a candidate for sprite uploads. DDMA cannot perform the masked and XOR operations by itself. A CPU fallback, core gating and measured whole-hook costs remain open.

## Design

The requested default uses 128 hardware sprites with DivMMC automap off. Convert every moving figure, including plotted effects and pickups. Keep the original colours, black lines, depth, gameplay, screen reads and pace. Add no white outline. Enhanced colours are deferred. Trainers start off. The plain diagnostic rebuilt by the CLI equals the survey NEX with its automap-off start applied. MD5 f28ed7efe28b7087f4d3806c666ee520.

## Projectile prototype

A separate opt-in hook copies four patterns from the unpacked game at 0xC788 into hardware pattern memory and positions up to 16 projectile slots. It clears all 128 sprite slots before use. The hook changes 18 game bytes at entry (a 16-byte gate and a two-byte CALL operand). All eight masks matched exactly those bytes and their selected trainers. The prototype keeps the original back-buffer writes running so the game can read them.

Across 37,218 recorded frames there were 6,459 gameplay screen copies. Shots appeared in 5,212. Independent black sprites cannot reproduce the game's XOR composition. Of 154,506 pixel positions covered across copies, 11,432 cancelled through overlaps on 2,426 copies. Other writes changed 3,249 positions on 954 copies. A later masked draw also claimed 1,649 pixels on 684 copies while leaving the predicted final bit unchanged. The counts can overlap. The next implementation needs the writer order and per-pixel coverage for masked bodies, pickups and effects. It also needs a clean background for the display while leaving original game reads intact.

For the projectile prototype alone, JNext kept seven state bytes equal through 600 update-locked intervals. Overall pace was +0.08%. Chronological thirds were 0.00%, 0.00% and +0.24%. Quiet, middle and busy thirds by original cost were 0.00%, +0.25% and 0.00%. The maximum interrupt gap rounded to 20.3 ms on both runs. The worst individual 20-update window was +2.47%. The 15-minute soak reached 45,000 frames on each build, with 451 distinct pictures apiece and zero freeze, loop or crash findings. A separate 300-frame flicker check warned about 2.03 versus 1.88 picture changes per game update. It found zero one-frame sprite disappearances. The complete renderer still needs its own checks.

## Cheats

All addresses below are **live bank 0**. Each proposed change was checked against the original instruction. Tests used the unmodified recording's routine-entry states and 128K free play from its title.

| Candidate | Live change | Result |
|---|---|---|
| No gargoyles, archive | 0xD65F and 0xD68A, DD to C9 | Both type 4 and type 5 return before activating the slot. Original play reached them 69 and 113 times. Both types appeared in all four scripted runs with the cheat off and in zero runs with it on. |
| Time, archive | 0xCA5B, 3A 3C to 18 12 | Drop. The jump skips timeout, victory and the restart-key test. At frame 36,162 it skips the recorded victory at 0xCA86 and continues play. |
| Keep nine days, replacement | 0xE7CD, DEC A to OR A (3D to B7) | The hours still roll over. Days 9 and 1 remain 9 and 1, with expiry clear. The original produced 8 and 0 and raised expiry at 0. The normal victory branch survives. |
| Start with full firepower, new candidate | 0xC9EC, 01 to 04 | Four fire presses from empty groups use 4, 8, 12 and 16 projectile slots. The original stays at 4. Later losses and pickups still work. |

Four archive on/off combinations were checked at the normal, expiry and victory branches. All eight combinations of the three retained candidates passed the spawn, day rollover, fire and branch tests. Each combination then ran for 9,000 simulated frames with scripted movement, jumping and firing, 72,000 frames total. All four full-firepower runs reached 16 active projectile slots. Those free runs applied the bytes after unpacking. Round 2 independently checked the packed loader and fix-off outputs for the same eight combinations. Physical hardware remains untested.
The archive and the Hackers Anonymous listing do not establish worldwide novelty. The latter lists the same untested time jump. [Hackers Anonymous](https://worldofspectrum.net/hackersanon/ha3/b02.htm)

## Hardware checklist

Open BraveStarr.nxc from the NextZXOS Browser on a physical Spectrum Next. Check the loading screen at Enter and start with every trainer off. Move, jump and fire past the jail and the scrolling buildings. Check bullets crossing the player, pickups, black contours and the busy street. Open the map and a conversation and return to play. Check that F8 clock selections survive busy play. Listen through transitions, try the three trainers and play through victory. Physical hardware remains untested.

Techniques: `patch.pixel-ownership`, `patch.xor-overlay-keep-ula`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/bravestarr.json)

## Technique use

- patch.xor-overlay-keep-ula: used: preserved all native bitmap writes and the original game read stream.
- patch.pixel-ownership: used: resolved masked and XOR intersections in native draw order.
- patch.pace-limiter: used: held the original copy cadence with interrupts enabled in play.
- verify.update-locked-pace: used: compared 600 game updates in lockstep.
- verify.frame-layer-capture: used: checked frame-to-frame transitions against the original.

- detect.buffer-layout-producer: used: followed the final copy into the masked and XOR writers.
- detect.pacing-structure: used: measured the HALT gap and sound output.
- detect.routine-removal: no help: its shared probe requires flat 48K memory.

## Lessons

- [local: packed source aliases] One packed byte may supply several live instructions. A correct byte at the intended address proves only one of its destinations.
- [local: archive time jump] The winning frame is an effective negative control for an infinite-time trainer. An expiry-only test accepts the broken jump.

- [local: display-copy timing] Sample elapsed raster time on both sides of a border wait. A busy upload plus the wait can span a whole frame and make the limiter charge for it again. Check overlapping windows in both directions.
- [local: XOR overlap] Independent sprite visibility loses erased projectile bits. Check parity and later masked writes against the original at the display copy.
- [local: printer buffer] The packed snapshot executes from the same bytes NEXLOAD can use as workspace. The diagnostic reads them from its generated NEX before starting the unpacker.

## Friction

- reuse: [local: shared tools] The survey, scan, pacing census, tape reconstruction and plain converter provided usable measurements.
- retries: [local: bank-qualified ranges] Split the scan at 0xC000 and name bank 0 above it.
- environment: [local: simulator] The 128K recording needs a bank-aware routine-removal check.
- hand-rolled: [local: packed marker checks] Each packed-address trial ran independently against all eight unpacked banks.
- scratch: [local: private evidence] The pilot run keeps the input comparison, full trace counters, trainer fixtures and scripted-play logs.

## Stage log

- 2026-11-28. Stage 0 intake confirmed, stage 1 feasibility stopped at the packed-target checks. Approximately 12 minutes, 45 tool calls, zero user rounds.
- 2026-11-28. Stage 2 partial. Packed-start, trainers, dot menu and OverSpec play checked. Independent projectile sprites failed the full-recording overlap check.

- 2026-11-28. Round 3 implemented the packed retail renderer, ahead-of-play figure atlas, recording verifier, repaintable masked poses, border commit and 1.0 test package.
- 2026-11-28. Round 4 traced the busy street, shortened the masked and tile passes, restored the caller clock and checked every sliding 20-update window.

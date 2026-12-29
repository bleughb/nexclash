# Chronos (48K, side-view shooter, XOR figures over a view buffer)

Techniques: patch.tail-restore, patch.preserve-r, patch.restore-speed

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Chronos: hand-in

## Snapshot and start (0b)
48K; the recording's start snapshot is the menu, interrupts off in play. The start-up tail stands in the printer buffer for the start alone and is put back from the alt ROM image.
- Start keys: `5` at frames 20-30 (start), then `SPACE` at 100-110 ("Press a key."). Keys in play: QAOPM.

## Suitability and coverage (stage 0)
Moving figures: yes: the ship, enemies in five picture sets, a capsule, a boss of nine pictures. All are XORed into a 32-byte-wide view buffer, copied to the screen and XORed out again.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: loop 0xD0A6-0xD113, about four frames a pass, no HALT: plots (0xD7BC boss, 0xD416 enemies, 0xDFCA ship, 0xDA89 capsule), copy 0xE56F, the same routines again to take the figures out, colours 0xD8C4.
- observed: ship 0xCC6E (4 pictures 32 x 8), enemies 0xCCEE (28 pictures 16 x 15), capsule 0xCA16 (20 pictures), boss 9 pictures 40 wide from table 0xE8C9. Enemies, capsule and boss at an odd place are shifted 4 dots as they are plotted.
- observed: the ship's plot 0xDFCA reads the buffer under the ship (collision, 0xE912), so the XOR draws stay.
- observed: buffer lines 121-127 are shown through a mask as the ground strip (0xE5D1-0xE5EB), figure dots included.
- observed: a zone's fade (0xE0C5, 0xE119) passes through ink = paper over the view; the game reads its colour cell 0x5802.
- observed: the loop is left at 0xD5C4 (zone's end) and 0xDE52 (game over).
- unknown: anything past the part of the recording read by the model windows (frame 52330).

## Patch plan (STANDARD 4-5)
- Open call 26916 -> 27310 (0x6924 -> 0x6AAE): a fade of the whole screen's colours in the menu code, no figure. Disposition: fallback: the game's own code runs, sprites are off since the loop was left
- Open call 27563 -> 27310 (0x6BAB -> 0x6AAE): the same fade, reached by no search. Disposition: fallback: the game's own code runs, no sprite is on there
- Design asks: outlines, colour differs
- Clean scenery: possible: the copy is made after the figures are taken out of the buffer
- Routine 0xDAC8: figure plotter. Evidence: 0xDB12 LD (HL),A
- Routine 0xDF77: figure plotter. Evidence: 0xDFB2 LD (HL),A
- Routine 0xD7BC: figure plotter. Evidence: 0xD804 LD (HL),A
- Routine 0xE56F: screen copier. Evidence: 0xE57C LDI
- Routine 0xD8C4: attribute writer. Evidence: 0xD8DE LD (HL),A
- Chosen: none: own design: the plotters note (picture, place); the copy's hook takes the figures out with the game's own routines, copies at 28 MHz while the beam is below the view, shows the sprites, and puts the figures back.
- Blitter evaluation: not used: a changed 16 x 16 pattern is 128 bytes, sent by OTIR in about 2,800 T at 28 MHz, at most some 30 a pass while the beam is off the view; the copy stays the game's own LDI run.
- Default 1: met: ship, enemies, capsule and boss are sprites; stars, shots, bars and explosion dots stay the game's own dots
- Default 2: met: scenery, panel and texts stay on the screen
- Default 3: met: the game's figures are all XORed (none hides another); sprites lie in list order: boss, enemies, ship, capsule
- Default 4: met: one fixed colour a kind, fixed at build time; none read from the screen
- Default 5: met: sprites off when the loop is left, when the view's ink is its paper, and for a figure the game does not plot in a pass
- Player colour: chosen ink 7, bright 1: the brief of this build (not the owner), 2026-12-29, "ship bright white"; the original shows the ship in the zone's ink.
- Figure outline: shape: 1 dot up, down, left, right, black, in the patterns; NXC option `No figure outlines` (patterns only).
- Figure colours: by type: ship bright white, enemies green, capsule bright yellow, boss dark white; dots a drawing encloses and the outline black. A sixteen a kind (body, inside, outline); entries 4-15 free for painting.
- Figure plotters: none: 0xD7BC, 0xDAC8 and 0xDF77 draw into the buffer 0xEBE3, which 0xE56F copies to the screen
- See-through effect: no: 0xDB11 XOR (HL) only inverts the scenery under a figure; the sprite is solid inside the drawing, open gaps see-through
- Player figure: frame 1502, 16,48-47,55: the ship, from its place word 0xE901
- Masks: none in the game; the sprite's inside is what the drawing encloses
- Ground strip: the figures' dots in buffer lines 121-127 are kept for the strip (saved and restored round the XOR-outs); sprites are clipped at line 120.
- Copy time: the copy waits for video line 124-235, so scenery and sprites change in the same frame and nothing tears (the original copies at any line).
- Hide: 0xD5C4, 0xDE52, ink = paper at the copy and after 0xD110, a figure not plotted in a pass
- Look moment 1: the ship low over the line, bright white, an enemy ship above it green; the machine, the shots, the stars and the pillar as in the original.
- Look moment 2: the ship low over the line beside the machine: white, whole; the machine in the zone's colour.
- Look moment 3: open space: the ship white, a planet and an enemy ship green, whole; stars and blocks as in the original.
- Look moment 4: the menu after the last life: no sprite stays on it.
- New feature: Ship, enemies, capsule and boss in own colours
- New feature: Outline round each figure, can be switched off
- New feature: Picture changes without tearing
- Memory: none of the game's: entries at 0x386E of the 48K ROM (alt ROM image), code and tables in page 26, patterns in pages 28-31. Slots 0 and 1 are ROM outside a hook.
- Routine lines: none
- Joystick: none: the game's own menu offers its joysticks
- Pace start: 20-30:5; 100-110:SPACE
- Pace keys: M, A, P
- Pace pass: 0xD0A6
- Pace loop: 0x6AC6: 1.0000 worked out over the recording: 14 waits in 167 frames, none with hook work
- Pace: the fast copy wins about 63,000 T a pass; the hook waits 2,260 rounds of 26 T (150 less while the boss is plotted), less the rounds spent waiting for the beam.
- Registers: at every return every register, flag, R and IFF included, is compared with the original's (hooklib.CMP_R), with no exception.
- R: each way out sets R from its value at the hook's start (card patch.preserve-r, asm/lib/hlib_r.asm).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 283, (119, 112): look there); 4 moments, pace 1.00 (simulator; emulator 1.0129); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0129); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## results
- Boot: plain, sprite and no-outline builds pass with and without NEXLOAD.
- Model: the first 3,000 frames identical (661 passes, 151,714 figure dots equal to what the original shows); 13 windows up to frame 52330 identical (342 copies, blank views included).
- Unit cases: all 61 pictures at the view's edges, shifted and not, fade, ways out, a ship the game plots itself; 26 broken builds, all noticed.

## pacing measurement
JNext, snapshots of the recording's passes, plain over sprite build, same passes (1.00 = the original), mean and thirds: yellow zone 1.010 (1.003-1.021), white on blue 1.009 (1.007-1.012), yellow on red 1.004 (1.001-1.006), green 1.013 (1.004-1.020), boss 1.016 (1.011-1.023; with the boss's own shorter wait).
20 consecutive frames (two zones): the sprites change only in frames where the scenery changes.

## Lessons
- [local: Chronos XORs its figures out after the copy] worked: taking them out before the copy with the game's own routines and putting them back keeps registers, memory and the later erase calls as the original's; no call of the game is skipped
- [local: Chronos copies its view with no frame wait] worked: with the copier at 28 MHz, waiting for the beam below the view costs less than the time won, and the sprites change with the picture
- [local: at design check; cost 1 attempt; the Chronos ship plot] failed: hooking the two-byte instruction at 0xDFAD: the next instruction 0xDFAF is the line loop's target; the hook stands at 0xDFAA

## Friction
- reuse: [none: nothing shared was missing]
- retries: [repair: the look check called the calm green a colour the original never shows, although the original shows it bright; cured in the toolkit] B1 stopped once at the look, before any count.
- environment: [none: nothing]
- hand-rolled: [none: nothing]
- scratch: [none: dropped]

## Technique use
- [none: no card was newly tried]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-29 B1: built from the checked design and its independent check; unit cases, planted faults, windows of the recording, JNext pictures and pace.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## dependency investigation
All in memory: the only tape call (0xFDCA) is in code never reached. The one screen-buffer read is the collision sum of the ship plot (0xDFCA), which stays. The game runs no ROM byte that the entries stand on, takes no number from R and writes port 0xFE only.

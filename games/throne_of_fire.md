# Throne Of Fire (48K game, 128K recording; two-view castle fighting game)

Techniques: `patch.pixel-ownership`, `patch.restore-speed`, `patch.preserve-r`, `patch.tail-restore`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Every king and man solid in the colour of its side.

## Snapshot and start (0b)
- Start keys (tested in the simulator on the file to process): 1 (one player), name entry grid (P1 keys on this dump Q up, A down, Z left, X right, C fire; move to OK, C), then the prince screen, C. The recording uses redefined keys (Q, A, I, O, SPACE).
128K; PC 65535 (0xFFFF); IM 2, DI, I = 0xA2; up to 20 bytes below the interrupted SP; border 1. Plain: throne_of_fire.nex: tail at 0x6C57 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (177 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

- Snapshot code: keep the file to process; the 33 bytes the recording start state differs in are in ranges the game itself writes while played (scan --writers over the recording: 0x66E4, 0x6E6A, 0x738D-0x73D6, 0x741D, 0x7782-0x789B, 0x873D, 0x8E9D, 0x937A-0x93D2, 0x973C-0x97A6, 0xA074-0xA170, bank 0 0xDC24): self-modified operands and variables, not a patch
- Recording proof: 129/164 chunks of Throne Of Fire (1987)(Melbourne House)[a].z80 in the recording's start RAM (79%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (two room views in the upper half, each with the player and other characters walking and fighting). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x988F copies the composed buffers to the screen (called from 0x9862, rows from 0xE040, and from 0x9512). Room scenery is composed by 0x7790 / 0x7871 (SP-stream shape drawers, run under 0x7865 / 0x785E) into 0xE140-0xE8BF and 0xE980-0xEBBF; 0x73FE (from 0x73E5) fills the background by PUSH. Characters: the room loop from 0x9C2E calls 0x9D48 (called from 0x9D02, 0x9D24, 0x9BC3, 0x9BD8), which composes into the buffer through the address routine 0x9E20 with self-modified operands (0x9F74..0xA170). 0x9500 is the game step (CALL 0x963F twice with IX 0xDFC0 / 0xDFE0, the two princes; then 0x966A map views; then attribute fill 0x983F, one byte per view). Interrupts mostly off (2146 in 17082 frames), one HALT in 0x966A.
- inferred: 0x9D48 and the code it reaches (0x9D66 table walk, 0x9F89 on) is the figure composer the earlier survey could not locate. IX 0xDFC0 / 0xDFE0 are the two player records. Each view has one attribute colour, so attribute clash is small (survey: 1.3% of frames).
- unknown: Which calls of 0x9D48 draw the player and which the other characters; how scenery drawn in front of a figure is layered; frames per game pass (needs a Pace pass address); whether R (LD A,R at 0x6695, 0x6877, 0x850B) matters to the replay.

## Patch plan (STANDARD 4-5)
- Routine 0x988F: screen copier. Evidence: 0x9891 LDI
- Routine 0x9F89: back buffer writer. Evidence: 0x9F1E LD (HL),A
- Routine 0xA035: back buffer writer. Evidence: 0x9F48 LD (HL),A
- Routine 0x7AA6: back buffer writer. Evidence: 0x7ABD LD (HL),A
- Routine 0x7B39: other. Evidence: 0x7B65 LD (HL),A
- Routine 0x60A0: rectangle filler. Evidence: 0x60AB LDIR
- Open call 40194 -> 40264 (0x9D02 -> 0x9D48): `0x9D00 LD D,7` `0x9D02 CALL 0x9D48`; hooked at the first instruction of 0x9D48, so every caller goes through it. Disposition: entry: `0x9D02 CALL 0x9D48`
- Routine 0x9D48: figure plotter. Evidence: 0x9F1E LD (HL),A
- Chosen: patch.pixel-ownership: the game's own composer 0x9D48 runs, its buffer writes sent to a spare page (the base byte
  of ADD A,$E0 at 0x9E2B is 0x20 for that call, slot 1 holds the page, the call runs from free bytes 0x6C57); buffer and
  screen hold the bare room and each part is a set of ready-made sprites. Its registers and its own stores are the original's. The
  hooks' time is given back by running the composer of a part at 7 MHz when it is owed (state page: a debt byte, 9 + 1.75 a
  sprite in 256 T a screen copy, paid by half a part's measured composing time). patch.restore-speed, patch.preserve-r, patch.tail-restore (SP is in the
  paged top: the start-up tail stands in the printer buffer and is put back).
- Hooks: 0x9D48 a part, 0x7AA9 a picture in front, 0x7255 a view's turn (its list emptied, so a dead view lists nobody),
  0x9862 the screen copy (sprites set behind it; a changed room takes them off before it), 0x602A / 0x671A the prince screen
  (its sprites 64 lines lower than the buffer), 0x60A0 a screen clear, 0x7B39 a death (the view's men composed into the real
  buffer and copied, then the game's dissolve eats them), 0x71AE the ending (the composer writes the real buffer again).
- The front pictures (twelve, from the table at 0x7224 read at 0x7A35: 0xC008-0xC070 and since 1.1 0xC0A8, 0xC0B0) are sprites of their own above the view's men, in the view's one ink (read from its
  attribute) with their black halo.
- The prince list is filled by the build: the start snapshot is past 0x602A and holds the three princes in its buffer.
- Picture numbers 8 and 59 and up make no sprites (the game sets no 8; 59 and up draw nothing).
- Player colour: game ink 4, bright 1: the side table 0x68ED (read at 0x6825 by (IX+9)>>5): others green 4, Karag magenta 3,
  Alorn red 2, Cordrin yellow 6: a prince in play has his own side's ink (the table holds the plain inks: map marks and names are not bright).
  The build shows all four sides in those inks, not bright; black lines stay black. In a room of a man's own colour he reads by
  his black edge and lines, as in the original. NXC option `Bright side colours`: Karag, Alorn and Cordrin bright.
- Figure colours: by type: the game's side table 0x68ED (read at 0x6825 by (IX+9)>>5) gives ink 4 to others, 3 to Karag, 2 to
  Alorn, 6 to Cordrin, and men of all sides share one shape; build: others green, Karag magenta, Alorn red,
  Cordrin yellow, none bright; weapons in hand bright white (the original
  shows bright white too: its map panel). Body, line and outline are palette entries of their own,
  twelve more of each palette are free for painting.
- Figure outline: shape: black, 1 pixel up, down, left and right, where a lit dot has nothing of the picture beside it (the
  game's pictures carry their own black lines elsewhere); NXC option `No figure outlines` (pattern data only).
- Masks: the composer's own mask and tile streams
- Figure plotters: none: 0x9F89 and 0xA035 write the room buffer 0xE000, which 0x988F copies to the screen
- Picture made whole: 0x7B39-0x7B8F, with the control "the dead man not drawn back into the screen": the hook at 0x7B39 composes the view's men into the picture again and copies it to the screen before the dissolve looks for them
- Build's own bytes: 0x6C83-0x6C84: written by 0x3900-0x39FF; read by 0x6C82-0x6C82: the operand of the jump back to the composer's caller, in the build's own call code in free bytes; the hook fills it in at each call
- Build's own bytes: 0x6C86-0x6C87: written by 0x3900-0x39FF; read by 0x6C85-0x6C85: the same for the jump back to the copy's caller; the game never touches these bytes
- Figure buffer: 0xE040-0xE0FF, 8 times 0x100 apart: drawn by 0x72CB-0x72E5, 0x7400-0x7415, 0x77C6-0x7909, 0x7AB9-0x7ABD, 0x83E4-0x83E4, 0x8C4C-0x8C50, 0x9B2E-0x9B2E, 0x9D34-0xA1DF; copied by 0x988F-0x98E2: the view buffer (laid out as the screen, upper part) holds the room without its men, they are sprites
- Figure buffer: 0xE800-0xE89F, 8 times 0x100 apart: drawn by 0x72CB-0x72E5, 0x7400-0x7415, 0x77C6-0x7909, 0x7AB9-0x7ABD, 0x83E4-0x83E4, 0x8C4C-0x8C50, 0x9B2E-0x9B2E, 0x9D34-0xA1DF; copied by 0x988F-0x98E2: the same, lower part (the music keeps its bytes between the rows, 0xE8FE-0xEDFF)
- Drawn over figures: 0x7AA6-0x7AC4: small pictures in front, shown as sprites above the men
- Design asks: see-through, outlines, colour differs, items
- See-through effect: no: a part replaces the scenery by its own mask (0x9F89), open gaps stay see-through, front hides back
- Clean scenery: possible: the buffer without the composer's writes, which is what this build shows
- Player figure: frame 2734, 30,40-70,100: the left view's prince, as the picture after the start keys shows him
- Default 1: met: every person, head and held item is a sprite from a ready-made pattern
- Default 2: met: room, panel and texts stay on the ULA; buffer and screen hold the bare room
- Default 3: met: the game's own order, later parts in front, front pictures above
- Default 4: met: one fixed colour a side, taken from the record that is drawn, never from the screen's cells
- Default 5: met: a person shows from the screen copy that showed him in the original, and no longer: the routine `hide_sprites` in the hooks takes every sprite off that the last copy did not show
- Blitter evaluation: not used: at most 41 sprites of 16 x 16 on show in the windows (43 by the design count), patterns by OUTINB
- Edges: no part is placed past its view (the recording); sprites are clipped to lines 16-103 in play
- Hide: screen clear, changed room, a view's new turn, death, ending
- New feature: Each prince's men in his own colour
- New feature: Weapons in hand in white
- New feature: Figure outlines can be switched off
- New feature: Option: bright side colours
- Joystick: none: the game reads its own keys
- Pace start: 20-30:1; 700-724:X; 760-784:X; 820-844:X; 880-904:X; 940-964:X; 1000-1024:X; 1060-1084:A; 1120-1144:A; 1180-1204:A; 1240-1264:A; 1300-1324:C; 1600-1625:C; 1800-1825:C; 2000-2025:C
- Pace keys: Z
- Pace pass: 0x9862
- Pace loop: 0x967E: 1.0002 worked out over the recording: 1678 waits, 1678 with hook work, 26 end a frame late
- Pace loop: 0x60A9: 0.9992 worked out over the recording: 5 waits, 5 with hook work, 1 end a frame late (few waits: over the whole loop)
- Pace loop: 0x6762: 1.0000 worked out over the recording: 25 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace: emulator, states cut from the recording at frames 2283, 4753, 6332, 11223 (fights and one person a view), plain and build
  from each, passes at 0x9862 with the two persons' records equal throughout (79-99 passes): 1.014, 1.000, 0.996, 1.000 to
  1.002; before the repayment 0.975, 0.969, 0.984, 0.982. A new game draws its second view's room from R, so two builds from
  the start are not the same play.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-30 1 unknown of 1 divergence(s); first: divergence at pass 1, frame 2031 not proven timing or fault: registers R differ at the return of hook 0x671A (at 0x671D): build R=0F, original R=17 (after an interrupt was taken inside a hook call (hook 0x671A): the original gets it as many T after the site, at most at the return); evidence {'byte':
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); h not judged: the gaps of 7 of 10 figure(s), never told from the scenery in the sprite's place and pose (first frame 2326 (build frame 2319) at (27, 86)); 4 moments, pace 1.00 (simulator; emulator 1.0003); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0003); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## ROM the game reads
The hooks stand in the alternate ROM from 0x3903. The game's tune routine reads 0x3901 (0xFFC2) and 0x3902 (0xFFC8) and needs
FF in both, else it runs a delay loop in place of the tune. These are the only reads above 0x2030 in a 48K run of 20,000 frames
with random keys (531 calls). Other readers: 0x8512 (HL = (R AND 0x1F) * 256 + L, 50 bytes: at most 0x2030), 0x8810 / 0x8813
(0x041E, 0x101E), 0xFFFF (the jump's offset wraps to 0x0000-0x0002), 0x8F68 / 0x8F70 (a pointer in a person's record: only
0x0000, 0x0001 seen, its range is not proven). The recording starts on a 128K, whose ROM has no FF at 0x3901: its replay
never reaches 0x3902.

## Look (the same play on both sides)
- Look moment 1: left the cyan hall with two men walking, solid red in the build with the original's black lines; right the red room, two men solid magenta before the two suits of armour, which stay scenery: same poses and places.
- Look moment 2: left a fight: the man at arms solid green, the crowned prince solid red, swords white, in the original's places; right the crowned man on the stairway, solid magenta, caught in another step of the same walk, a few dots off.
- Look moment 3: left the same fight; right the magenta room: green man against the crowned magenta one, the white sword and mace crossed over the doorway as the original's black ones.
- Look moment 4: left the fight, swords crossed between the arches; right the man at the foot of the stairs before the picture, solid magenta, the picture behind him; maps and texts the same.

## Checked (2026-12-29)
- Replay windows 0-4800, 7000-7600, 11000-11600, 15300-17081: at every hook the original and the build from the same state;
  at every screen copy the sprites over the build's screen against the original's screen, dot for dot; two deaths (the view
  is the original's after them) and the ending.
- The game's composer beside the ready-made pictures: every body both ways, every man byte, held items both ways, item places
  0-124; 16 planted faults, each caught (one: the bright side colours without the option).
- The side colours of both builds against the game's own table 0x68ED.
- At every part the composer's first own instruction (0x9D4B) too: all registers, A and R included, as the original's.
- The whole recording once, with the same comparison, on the build before the colour and register repairs (17,082 frames, 4,400 composer calls, 1,776 screen copies, 2 deaths, the
  ending): identical, no figure without its picture. The check that every later change repeats runs over the windows.
- Not proven: rooms and front pictures never entered, a board.
  Item places 125-127 and picture 8 lie outside the game's tables and are not claimed.
- Since 1.1 the sprite patterns are made at start-up (2.4 s) from your own copy: the recipe is written by hand beside
  pictures() in the engine (picture_recipe); the file carries no pictures (nexclash.derived: pictures 0).

## Registers
Round a part's composer the speed is set by NEXTREG 7,n at the way in (n is patched; A is kept) and set back to the caller's on
the way out, A and flags kept. R is the original's at 0x9D4B and at the way out. An interrupt taken inside a hook is the one
exception: the hook puts R back to its own count, so what the interrupt handler added to R is lost (seen at 0x671A).
Every hook's return is compared with the original's in all registers (R included). The composer's buffer is another page, so
where it returns, some registers hold that page's address or bytes. Each is overwritten before anything reads it:
- at 0x9D05: E by 0x9D05 POP DE; H by 0x9D1C LD HL,$E221 (else by the hook's LD HL,($E220) of the next part)
- at 0x9D27: E by 0x9D28 POP DE; H by 0x9D29 POP HL; H' (alternate) by 0x9D77 / 0x9D86 / 0x9D9D / 0x9DB6 / 0x9DCF, the next
  part's stream address after 0x9D4E EXX (from the design's exits step; reads before it are not ruled out by a poke run)
- at 0x7242: H by 0x7242 POP HL; E by 0x7278 LD DE,$001E or 0x9865 LD DE,$4040
- at 0x724E: H by 0x724E POP HL
- at 0x6036, 0x603F, 0x6048: H by 0x6036 LD HL,$4003, 0x603F LD HL,$6002, 0x60A0 LD HL,$5800
At the death the composer also leaves its own stored SP (0x9F9D), which 0x9D4F writes before 0x9F9C reads it.

## Lessons
- [local: at speed; cost 1 run; hook time in busy passes] worked: the composer writes a page no screen shows, so a part composed at 7 MHz gives time back; a debt byte chooses which parts, so passes balance.
- [local: at speed; cost 1 run; a new state page variable] failed: it took the address of a variable set at the file's end and the debt never grew; grep every EQU of the page before adding one.
- [local: at speed; cost 1 run; a speed test on a game whose new game is random] failed: the pair speed test compared different rooms (0.969 before, 1.025 after); states cut from the recording with the records logged at each pass give the same play.
- [repair: the free-range check of hook bytes in the ROM should list every ROM read of a 48K run, not of the recording alone; cost 1 run; hooks in the 48K ROM's FF span] failed: the hooks at 0x3902 lay under the second byte of a 48K check (0xFFC8), so the build played no tune; a 128K recording never gets there, so its whole verify passed.
- [local: at the fix; cost not measured; a ROM reader that the recording does not reach] worked: a 48K free run with random keys, logging every read below 0x4000, gave the two addresses and the other readers' ranges.
- [local: at the B1 precheck; cost 1 run; start keys pressed as a screen appears] failed: a fire press at the frame the prince screen came up was taken by the build and not by the original, which started play 200 frames later; the reach count compared different plays. Presses moved to 1600, 1800, 2000.
- [local: at A0; cost 1 run; the listed file was not the recorded dump] failed: the listed file was the plain Melbourne House .z80; the recording runs 6154 code bytes that differ from it and only 33 from the [a] dump, so the first A0 run dropped the recording (one survey lost, no counted attempt).
- [local: at A0; cost not measured; comparing the recording start state with every dump before A0 names the right one] worked: byte count over the executed ranges picked the [a] dump.

- [local: at B1 hooks; cost not measured; a buffer composer whose registers and time must be the original's] worked: run it and send only its stores to a spare page, by the base byte of its address routine; no timing table, no second decoder for registers.
- [local: at B1 pictures; cost 1 run; a start snapshot taken after a list is composed] failed: the prince screen showed the persons of the snapshot's buffer without sprites until the build filled that list.
- [local: at the pace run; cost 3 runs; emulator key scripts that start before frame 450] failed: a script without the 500 frames of the emulator's own start never reached play and counted no pass.
- [local: at the 1.1 pictures; cost 1 run; hand-written start-up recipe] worked: a recipe written from pictures() needs no dot of our own, where the finder left four pictures unsolved and differed in a fifth.
- [local: at the 1.1 pictures; cost 1 run; scripted start keys] failed: a key pressed while the pictures are being made (2.4 s) is lost; the keys of a look start 200 frames later.
- [repair: list a picture set from the table the drawing code reads, never from the run of data it seems to be, and draw every entry in a check; cost 3 runs; table-indexed pictures] failed: 14 front pictures were listed, the game draws two more (0xC0A8, 0xC0B0), numbered past the picture table: rubbish over rooms of the released 1.0.

## Friction
- reuse: [none: nothing new at survey]
- retries: [local: the B1 precheck stopped once on reach: a start key pressed as the prince screen appeared, so build and original started play 200 frames apart]
- environment: [none: no workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: none kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-29 build: engine, hooks, window verify, unit cases, early pictures in an emulator.
- 2026-12-29 green side shown not bright; hooks' time repaid by the composer at 7 MHz.
- 2026-12-29 pre-check repairs: hooks moved to 0x3903, start keys for the pace runs, figure colours line.
- 2026-12-29 side colours not bright (option for bright); A kept and R exact at 0x9D4B.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

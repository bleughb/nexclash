# Shadow Warriors (128K, Ocean 1990: scrolling beat 'em up, six rounds)

Techniques: patch.hook-times-itself, patch.hardware-mirror

## Next session
Stage: 0.6. "Painted scenery" (off by default, from a picture pack): streets, figures, panel, texts, and since 0.4 the title and a picture behind each text. "Atari ST music" (0.5, off by default). 0.6: with the clash fix the lowest rows no longer follow a frame late, and any lines can be on together. Played by the owner on a real Next (0.5 and 0.6). Released as 1.0, the same build. Next: the points of the hardware checklist one by one.
- Fixed in 0.6: 0.5's menu refused a third option line without a word (found on a real Next): a loader before 26.12.31 lets two be on at once unless the patch has an OPR1 block. Package with `nxc.py make --no-cap`, and press the lines in the menu itself: `--toggle` does not ask the menu.
- Fixed in 0.2.1: 0.1 and 0.2 could not be played past round 1. The hook at a round's load (0xFEB5) lost A, the round's number, so every load unpacked round 1 again.
- Why the checks missed it: the replay runs the original and hands each hook the original's memory, one hook at a time, so a fault never carries on; and at this hook only the memory was compared, not the registers. Nobody had played past round 1.
- Now: behind every hook all registers, flags, the stack and the interrupts' state are compared with the game's own code from the same moment; what differs must be proved dead (both runs go on with the game's code until every register is the same, by the same way, with the same memory). All twelve loads are in it, and 0.2's fault is a planted fault.
- 0.3 leaves the 0.2.1 build's code as it is: the painted build has its own (`painted_hooks` in the profile).

## Snapshot and start (0b)
128K, interrupt mode 2. The build starts where the tape's loader starts the game, 0xFD97 (`python -m nexclash.tapestart TZX -o START --at 0xFD97 --machine 128`). A state taken at the title holds round 1 unpacked: 13,382 bytes that are not on the tape; at 0xFD97 it is 411.
- The recording is of the same release: every patched place holds the same bytes. It begins behind round 1's load.
- Start-up tail: 0xBC00, the tile pool, written by 0xFEC1 before anything reads it. NOT below the stack (0x5B71 and up): 0x5B6A-0x5BBF is the game's paging code, and with the tail there fire on the title does nothing.
- After the start the game stands still until the player walks: the original does the same.

## Clash
The original has no wrong colours, but it has holes: its figures stand on whole character cells. A cell with a colour of its own replaces the scenery's cell, and an edge cell cuts black out of the scenery. So black squares go with every figure: of the cells a figure shares with scenery the original changes scenery dots in 69% (539,964 of 777,834 counted; the proof's parts overlap, so 1,273 of 17,578 updates count twice), this build in none.
- Figure outline: shape: one dot of black round the ink, on the whole graphic, not cell by cell; black that is open to the outside is scenery, black enclosed in a figure stays. "No figure outlines" (off) takes the one dot away. It has no effect on the painted figures, which bring their own outlines.
- Rule: ink = the lit dots of the graphic's own cells; wall = ink and its 8 neighbours; sea = what a 4-connected flood from the graphic's edge reaches outside the wall. The sea is transparent.
- Kept by hand: round 6, the last enemy's flame smoke (0x8182, 0x8186: cells from column 8 on, column 7 from row 3) and the platform on chains (0x8192): their black at the edge is their own.
- Left as they are: tables 0x84C8 (phone box, its wreck, car, smoke, tree trunk) and 0x8CC8 (bench, barrel, wrecks, things to pick up, explosions, pole, sign): the black at their edges is their own shade or shadow, cut to shape already.
- Made while the game runs, at each round's load, from the player's copy: nothing of the game is in the patch or here. The unpacker runs at 14 MHz, the silhouettes at 28 MHz take 27 to 36 frames (33 to 45 without outlines) of at least 78 that this frees, and the rest of the original's time is waited out: a load ends 1 to 3 lines after the original's. Round 1 of the first game is not loaded, its graphics are there from the start, so its silhouettes are made at its first figure: once, 21 to 24 frames, before the first picture of the street (OverSpec; 0.5 and 0.6 alike); from there on the pace is the original's.

## Observations (basis; scope: this recording)
- observed: one loop an update: 0xF906 draws the map into a cell table (0xC470), the plotter (0xF358, all calls from 0xF212) puts the figures in it back to front, 0xF73B copies it to the screen.
- observed: at 0xF3E6, behind the clipping: IX+6/7 place in cells, IX+3 bits 4-6 colour set, bits 0-3 mirrored; IY graphic (width, height, stream); HL stream, B first row, C rows.
- observed: a stream word: bits 0-2 cells to skip, high byte 0 an empty cell, bit 15 the row's last, the rest the cell's picture (0x5CE8-0x7D5F); its attribute at 0x7D62 + number, 0x40 = edge.
- observed: at most 113 sprites (round 5), 56 new patterns and 12 figures an update; 32 sprites on a line.
- observed: the bit-reverse table has one wrong byte, 0xC990 = 0x33 for 0x09. The sprites mirror truly, so up to a few dots of a mirrored figure differ.
- observed: once (frame 88,121) a figure runs past the table's right end and shows at the other side of the next row. The sprites do not.
- observed: three callers of the load: 0xFDE4 (a game's start, always round 1), 0xFF63 (the next round), 0xFF15 (the last enemy, A + 0x80). A continue loads nothing.
- observed: H pauses (0xFE71), polled by 0xD158 once an update and all through the pause.
- observed: still objects (phone box, lamp post, bench, barrel, tree) have figures behind and before them, in 558 updates both at once at one bench: they are sprites too.

## Patch plan (STANDARD 4-5)
- 0xF3E6 plot: the figure becomes sprites of 16x16 in a list, patterns by the stream address of their first cell, 64 new ones an update at most. What does not fit goes to the game's own plotter (never in the recording).
- 0xF7E5 row 5 of the copy: patterns and attributes go out behind the beam, up to 60 lines of it. The original's copy ends 8 lines before the beam comes back to its last row, so until 0.5 the last one or two rows of a scrolling update showed a frame late. Since 0.6 the rows behind row 5 catch up: the hook leaves the machine at 28 MHz and puts its own address into the CALL; each of the eight rows then takes 4 lines and waits for the rest of its 29 (a pace window), and the last one puts speed and CALL back. What row 5 took, a tick of the music and what the figures owe goes off those waits. Every row is now there 32 lines or more before the beam, and the copy ends when the original's does.
- Sending each pattern at its plot, into a slot that is not on show, was built and measured first: attributes and list alone keep row 5 waiting up to 9 lines, and the copy has 8.
- 0xFECA round load: unpack, silhouettes, wait (above); patterns forgotten, palette from the game's table 0xF318. 0xF2DC fade: the sprites fade with the view.
- 0xD1AE keys: Kempston added to the chosen key set; left and right, or up and down, at once = no pad there. 0xFE74: G with H is no pause (G + H opens the cheats).
- Pace: each plot waits for the original's own time, worked out from rows, skips and cells (fit: 6.9 T at worst over 13,121 plots). One plot against the original: median -46 T, from -3,002 to +1,466 (33 states of the replay). The upload in the copy, the rows' calls and the five looks at the pad are a debt that the copy's own rows repay since 0.6 (before: the next update's plots); without the pad's share every update was 670 T late.

## Painted scenery (0.3, pictures behind the texts 0.4)
The pack is made from a folder of paintings (NEXCLASH_PAINTINGS): six streets of 2048 x 192, the figures, the panel with its letters, digits and icons, and `pages`: the title (256 x 192) and seven pictures of 256 x 112, each with a palette of its own. Without the folder only the 0.2.1 builds are made; without `pages` the texts stand on black.
- Memory: pages 16-19 and 24-33 as before, 20-21 the small pictures and the reader's page, 34-95 the street. 95 is the last page of 1 MB, so it runs there; the panel lies in the free ends of the street's last 16 pages.
- Street: Layer 2, 320 x 256, scrolled to the game's own place in the map. Figures: sprites, 16 sets of colours a round. Shown at row 5 of the game's copy, as before: the Copper changes over beside line 79, so street and figures change in the same frame.
- Panel: Layer 2 with its second palette. The Copper's list has three waits: line 63 (the panel's last 16 lines), 79 (the street), 191 (back). The hooks never write the view's registers, only the list. A colour is written only while the Copper stands still: NEXTREG 0x43 is its register, too.
- Texts: every character of the game goes through 0xF948. Rows 0-9 are digits of the panel, drawn into Layer 2 when they change; the others are sprites, one a letter, coloured by the game's attribute (0x42, 0x44, 0x45, 0x46, 0x47) and, for the strings of the title and the ending (0xCA62-0xCAD8), otherwise. The view is dark then: the sprites' colours are lent.
- Pictures behind the texts: which one is told by a text's first letter, its row and character (title S in row 12, authors M 14, GET READY G 15, guardian P 12, demon T 13, for THE DEMON is printed before PREPARE TO MEET, ROUND CLEAR R 15, CONTINUE C 23, GAME OVER G 16, ending Y 12). They fade with the letters.
- The title has the whole screen: no panel, the Copper stands, the game's name is in the picture and not printed, the best score stands small at the upper right once a game was played. Behind its fade the title stays, black: the game's own panel lies below it.
- 2 MB: the eight pictures stay in pages 96 to 135, read with the first round (62 frames, the title is on show meanwhile). 1 MB: one at a time in pages 88 to 95, over the street's last 8 pages: 9 frames before a text, and 17 frames to read the street again before the first picture of play, in the dark. Which one it is, two marks in pages 96 and 135 tell.
- The start: panel and title come before the game's own unpacker. The start state has the attributes of the game's panel (0x5800-0x593F) black and the reader puts them back behind its first job, pack or no pack: the game reads and writes none of them before its first load.
- Lives and energy: drawn behind 0xDBFE from the attributes the game has set (0x58A2, 0x58E2).
- Fade (0xF2DC): both palettes x step / 7; the letters' too.
- The game's own picture goes on underneath, unseen: its time stays, and what it reads there.

## Atari ST music (0.5)
A line of its own, off by default. The ST version's tunes (Matt Furniss; the SNDH archive's Shadow_Warriors.sndh, 15 tunes) on the second AY; the game's own effects stay on the first, its own three tunes are not started. The kept trace of the file is made once and is not here: NEXCLASH_MUSIC names its folder (shadow_warriors_music.py says how). Without it the builds have no such line.
- Which tune where: title 1, GET READY 2, streets 3, 6, 8, 11, 10, 9, last enemies 4, 7, 9, 4, 7, 4, round clear 5, continue 12, game over 13, the end 15; 14 has no place. Told by comparing the sound of three recordings of the ST version with the file's tunes; GET READY and the end are guesses. Round 4 here (the caves) is the ST's fifth, round 5 (the train) its fourth.
- The tunes: no envelope, no sampled drum. Each is cut into what is played once and what goes round, exact to the note; seven streams a part, packed (nexclash/ymtune.py): 18,958 bytes with 24,000 frames.
- Memory: the player in page 23, tunes there and in 24 and 25 (the start-up's ROM pages, free behind it), seven rings of 2K in 21 and 29, which the reader needs only while it works: then nothing plays and the tune begins anew behind it. In the build all of it lies in 29 to 31, and the first load of a round takes it to its places. So it runs with 1 MB, and the line combines with every other: `apart()` proves that its bytes are the same in all builds and no other line's.
- Clock: the game's interrupt, but half of the time the game has the interrupts off when it comes. Two CTC channels count on from the last interrupt that was taken; the plotter's caller (0xF1CA) and the copier's rows look at them. The count is read twice: channel 1 goes round just when an interrupt comes, and a single look lost a frame now and then.
- A page's tune begins 10 frames behind the page's sound: with 1 MB the page's picture is read 7 frames behind it, and that cut the tune off.
- observed: an interrupt between the game's two writes for an effect (0xE11D, 0xE12C) finds sound number 0, the title tune: the original then plays its title tune in the street up to the next effect (once in the recording, frame 17,170). With the line on the title is believed only when two interrupts in a row ask for it.
- In the pause (H) the tune stands, and goes on behind it; so it does under the G+H menu, which knows the first AY only.
- A tick takes about 6 lines. It is a debt that the figures' waits give back, but inside a row's window behind row 5 (0.6) that window's wait has seen it already. Frames for 120 updates in OverSpec from the same moment, with the line and every line off: 723 and 723, 687 and 687, 959 and 959.

## Pacing measurement
- Pace pass: 0xF906
- Pace measured in OverSpec, same keys in both: an update's last plot begins 66 T later than the original's (mean of 59 updates with the same steps); 5.90 frames an update against 5.88 (the game reads R, so the runs part after a while); fire on the title to round 1's first picture 322 frames against 321. The hooks' own work over an update against the original's plots, 14,264 updates of the whole recording: the figures alone pass them by 2,427 T at worst (round 2 alone: 1,914 T to spare in 2,257 updates); with the work in the copy it was 9,587 T until 0.5, and with the rows behind row 5 paying it back since 0.6 at least 34,691 T are to spare.
- Pace of 0.6 in OverSpec, 119 updates from the same moment of the recording, every line off against the clash fix: round 2 from frame 12,000: 717 frames and 716, from 18,000: 681 and 680; round 5 from 58,780: 951 and 951, from 58,820: 931 and 927. With no outlines, the painting or the music: from 716 to 717, 680 to 681, 951, 927 to 935. Late rows, 300 frames a round one after the other: 0.5 had them in 2 to 23 updates of each round (with the music in up to 57 of 57), 0.6 in none.
- Painted scenery, in OverSpec, both from the same moment of the recording with the dice (LD A,R, five places) held still, so that every update is the same. Frames for 120 updates, every line off against Painted scenery: round 2 from frame 12,000: 723 and 722, from 18,000: 687 and 687; round 5 from 58,780: 959 and 959, from 58,820: 939 and 940.

## Dependency investigation
- observed: the game reads R (0xD50C, 0xDE68, 0xEFB5, 0xEFDD, 0xF0DE, 0xFD59 in bank 7): two runs with the same keys part.
- observed: graphics change only behind 0xFEB5 (a round is unpacked).
- The view the game draws goes to its screen as before, without the figures; nothing but its copier (0xF73B) reads the cell table they stood in. Behind every hook all memory, the registers, the flags, the stack and the interrupts' state are those of the game's own code from the same moment, or proved dead by going on with the game's code until both are the same.
- Differs on purpose: the cells of the figures in the table (0xC470) and on the screen.

## Results
- Proved on the recording (91,559 frames, 16,305 updates): the pictures, the memory and the registers behind each hook, moment by moment. That is not the same as playing the build through.
- Run in OverSpec from the Browser, with the fix on and with every line off: rounds 1 to 6 one after the other with their real loads, each last enemy, continue in the street and at the last enemy, game over in round 2, a new game, the ending. After each load the round's graphics in memory are those that the original's loader unpacks. Each round's end was reached by a poke inside the round, so the streets themselves were not walked from end to end.
- Painted scenery (shadow_warriors_painted_check.py): over the recording every picture is compared with one worked out from the paintings, the panel and the texts with what the game's own screen says; each text's picture and its fade dot for dot, too; memory and registers behind each hook as for the other build. The first 3,000 frames also on a Next with 1 MB.
- Atari ST music (shadow_warriors_music_check.py): every frame of every tune and its way round through the player; along the recording each place the line changes, by the recording's clock: the tune is the scene's, in time to a frame, and the game's memory and registers are as without the line.

## Hardware checklist
Played by the owner on a real Next (KS3) on 2026-12-30, versions 0.5 and 0.6: good. The points below were not reported one by one.
Build: the patch from the NexClash menu.
1. Everything untouched in the menu: the plain original, with the black squares round the figures.
2. With the clash fix: no black squares, no flicker; the lowest rows of the street move with the rest while it scrolls (new in 0.6).
3. Painted scenery on, the .nxb beside the patch: street and figures change together; the panel counts; title, GET READY, the last enemies' names, CONTINUE, GAME OVER and the end with their pictures.
4. Atari ST music on: a tune of its own in each round and at each last enemy; the blows are heard over it.
5. All three lines together.
6. G+H in play, each line on and off; the game goes on where it was. H alone pauses.
7. A pad from the title on.
8. The same on a Next with 1 MB. Without the .nxb the line is grey and the game starts as without it.

## Cheats (each run in OverSpec against a run without it)
- Infinite lives: 0xD76A and 0xDA99 = 0xB6. Immunity: 0xDFB4 = 0xC9. Infinite credits: 0xF2BD and 0xFE21 = 0. Published, but for 0xFE21.
- Infinite energy: 0xDA88 = 0xB6, 0xDA8E = 7: the bar stays full (the published pair leaves it at 0).
- Harder: half energy: 0xCB25 = 2, 0xDA97 = 2. Harder: one life: 0xCB26 = 1.

## Lessons
- [kb lesson.negative-control-must-reach-path] failed: the check ran a hook at every place the recording comes to, hooked or not, so a build without the copier's look at the clock passed. It now goes where the patch's own bytes lead; without that look a fifth of the ticks come two at once.
- [local: another version's tunes came in with the shared ymtune, so only the table of scenes and the player are this game's] worked: trace, conversion, exact loops, streams and packing are shared; a game brings its table of scenes and its player.
- [local: at the verify of the tunes; cost not measured; the clock read between the two states of its CTC channel] failed: a CTC channel that goes round just when the interrupt comes was read between its two states: one look lost a frame now and then, and only a model of the CTC with its phase showed it. Read it, its counter, and it again.
- [local: in this game one sound number is both its silence and its title tune] worked: a game's "no sound" and its title tune can be the same number: ask twice before believing it.
- [kb lesson.back-buffer-copy-and-sprite-commit-timing] worked: sprites sent in the middle of a copy that runs just ahead of the beam make its last rows late: let the rest of the copy catch up at 28 MHz, each row in a window of its own time.

## Friction
- reuse: [none: tapestart, snapcode, the RZX replay and the shared libraries were there]
- retries: [local: at the build; cost 2 versions; 0.1 and 0.2 passed the check and could not be played past round 1, because the check compared the memory behind the round's load and not the registers]
- environment: [none: nothing had to be worked round]
- hand-rolled: [local: at the verify; cost 3 checks; the figures, the painted build and the tunes each have a check of their own]
- scratch: [none: probes dropped]

## Technique use
- patch.pace-limiter: used (lib/hlib_pace.asm: each figure waits the original's own time; since 0.5 the music's ticks are part of the debt; since 0.6 the copy's rows behind row 5 are windows, too).
- patch.display-atomic-switch: used (painted street and figures change at the same line).

## Lesson use
- lesson.back-buffer-copy-and-sprite-commit-timing: helped (the copy behind the switch at 28 MHz).
- lesson.negative-control-must-reach-path: helped (each planted fault run once by itself: one was not caught).

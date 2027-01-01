# Rod-Land (128K, single-screen platform game with a wand and ladders)

Techniques: `patch.preserve-r`, `patch.restore-speed`, `patch.pace-limiter`, `patch.display-atomic-switch`, `optimise.pattern-cache`

## Next session
Stage: 1.3 (Painted scenery) and 1.4 (Atari ST music) built, not yet played by a person on a Next. Next: a board test.

## Snapshot and start (0b)
128K; PC 36036 (0x8CC4); IM 2, DI, I = 0x88; up to 36 bytes below the interrupted SP; border 0. Plain: start.nex, tail at 0x5B00 (printer buffer, never used by the game).
- Start-state warnings (survey): snapshot may be taken mid bank swap (BANKM says bank 0, 7FFD has bank 3). Handled by: the build starts from the file at the menu, or for tests from the recording's first snapshot; the run reads 0xC000+ by bank.
- Recording proof: 434/437 chunks of Rod-Land (1991)(Storm)(128K).z80 in the recording's start RAM (99%; needs 188): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes: girls, enemies, pickups and large bosses move over platforms and ladders.
- GATE: CHECK - 1 CALL site never reached (0xB492).
- Colour clash: none in the strict sense: the play area is one ink (bright white) on black for girl, enemies, bosses, flowers and platforms; the gain is telling them apart.
- Open call 46226 -> 46468 (0xB492 -> 0xB584): none. Disposition: fallback: the original's own dissolve is drawn, no figure is on show; the patched step (`local.dissolve.next`) goes on in the game's code when no scene end began it (e_step: V_FADE 0); end of the EXTRA screen (0xB3C4), forced at A1: fade 0xB584, no figure on show
- Machine-played calls: 0 (survey/open_calls.json)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: screen writers use SP as a data pointer (PUSH), so no CALL names them: 0xA244, 0xA4C2, 0xA57F, 0xB869, 0xA730. Work buffers at 0x8400-0x853F and 0xB7C0-0xB83F.
- observed: double buffer: the shown screen (7FFD bit 3) flips at the OUTs 0x941F and 0x93EF.
- observed: IM 2, I = 0x88 (table not uniform), up to 36 bytes below the interrupted SP; frame wait.
- observed: banked code: 189 addresses at 0xC000+ run different code in banks 3 and 6; 96 operand bytes of running code are rewritten; R is read once at 0xB152.
- observed: from the listed snapshot (at the menu: 1 one player, 2 two players, 3 select controls) 1 then ENTER reaches play after the intro (tested in the toolkit's model).
- observed at A1: a pass is 0x98DB; plotters 0xA43D, 0xA1CE, 0xACA7, 0xA7C6, 0xA735, 0xB004, bosses 0xB814, 0xB61F; see the patch plan.

## Patch plan (STANDARD 4-5)
- First questions: clash: none in the strict sense, but everything in play is bright white on black; telling it apart is the gain. BASIC: no. Edition: Storm 1991, 128K. In play: yes, all 35 scenes.
- Nearest finished game: hudson_hawk (128K, two screens, sprites that change with the 7FFD flip). Different here: the game puts back the cells under its old figures; four bosses are whole boxes under them.
- Structure (read in code, proved by the replay): two screens, bank 5 and 7. A pass (0x98DB, called at 0xC3D7) waits for the interrupt and changes the screens (0x93AF), puts back cells of the hidden screen from the map 0x8526 (0x9D5C, 0x9DF7, 0x9D37, 0x9CB6, 0x9E1C into the work map 0x8420, drawer 0x8D27), draws the boss if there is one, then the figures in a fixed order (0x99CE to 0x9B40), then moves the records' old places on. Two frames a pass, three when much is drawn.
- The picture is only: cell map 0x8526 (16 x 11 cells of 16 x 16 dots, lines 0-175) with the item list 0x88A6 (16 entries of 4 bytes: place, code, time), and the figure table. The art of a cell is in its drawing code (word at 0x8500 + code); the code of a scene's platform, ladder and flowers is rewritten at the scene start.
- Records (+0 line + 32, +1 x in 2-dot steps, +2 picture): 24 x 24 (0xA43D, table 0x8AFC, data bank 7 or 5, 6 bytes a line: 3 ink, 3 mask): player one 0x97CE, player two 0x97EF, enemies 0x9822, 0x982F, 0x983C, 0x9849, 0x9856 (active byte +3). 16 x 16 (0xA1CE, table 0x8A7A, data bank 3, 2 ink, 2 mask): 0x9863 and nine more, 11 bytes each, to 0x98C6 (active +3). Wand 48 x 8 (0xACA7, table 0x8A01, pairs mask, ink, every second line backwards): 0x97DE, 0x97FF, x byte = min(x >> 2 less 5, 31), cut at both edges. 24 x 24 at whole bytes (0xA7C6, list 0xA7BE by +4): balls 0x9810, 0x9819, swing lines 0x97E6, 0x9807 (active +2). Rising ladder 16 wide (0xA735): 0x97D6, 0x97F7: +0 cell row + 4, +1 byte pair, +2 active, +3 pieces of 8 lines. Blast 104 x 56 (0xB004): 0x98D1 line, 0x98D2 x, 0x98D3 picture 0xD040 or 0xD5F0 in bank 3.
- Bosses: scene 4: six crocodiles 56 x 40 (0xB814, records 0xB7CC + 12 n). Scenes 13, 30, 35: one box (0xB61F: 0xB611 line, x, picture, pairs of lines, width in bytes; its row of LDI from 0xB652 on is written by 0xB6B6 when a boss scene starts, blank before that, so it has no Routine line), pictures by table 0xB5E9 from 0x6900 on. Boxes are copied whole, black included. In scene 30 eight platform cells are drawn over the boss (0xB8CC, places 0xB8F3 / 0xB903).
- Routine 0xA43D: figure plotter. Evidence: 0xA48E LD (HL),A
- Routine 0xA1CE: figure plotter. Evidence: 0xA21E LD (HL),A
- Routine 0xACA7: figure plotter. Evidence: 0xACE2 LD (HL),A
- Routine 0xA7C6: figure plotter. Evidence: 0xA7FB LD (HL),A
- Routine 0xA735: figure plotter. Evidence: 0xA758 LD (HL),A
- Routine 0xB004: figure plotter. Evidence: 0xB049 LD (HL),A
- Routine 0xB814: figure plotter. Evidence: 0xB844 LDI
- Routine 0x8D27: other. Evidence: 0x8DB4 LD (HL),A
- Routine 0xA07F: character printer. Evidence: 0xA080 LD (DE),A
- Routine 0xB168: character printer. Evidence: 0xB18D LD (HL),A
- Routine 0xB392: attribute writer. Evidence: 0xB3A3 LD (HL),A
- Routine 0xB584: other. Evidence: 0xB59D LD (DE),A
- Routine 0xB53E: rectangle filler. Evidence: 0xB55C LD (DE),A
- Chosen: patch.restore-speed (28 MHz in the hooks, the caller's speed back); patch.display-atomic-switch (figures, bosses and screen change after the HALT); patch.preserve-r (0xB152 LD A,R makes the random number 0xB150). Rejected: patch.xor-overlay-keep-ula (nothing is drawn by XOR but the panel's colours). Changed in the build: optimise.pattern-cache is chosen: 1,130 different tiles do not fit in the 128 places.
- Design, a pass (as built): only cells are drawn. 0x99CE jumps to e_list: reads the records in order, sends missing patterns, makes the sprite list, gives back the plots' time and R count, goes on at 0x9B41. 0xB895 (one boss box) sets a window on a ready Layer 2 picture; 0xB74B (six crocodiles) copies the changed boxes into the hidden one of two. 0x98DE jumps to e_show: between the HALT and the OUT that changes screens all changes together. 0x943B drops the list not yet shown.
- Design, the order: ULA cells, Layer 2 bosses, then sprites: the eight front cells of scene 30, ladders, player one, player two, 16 x 16 records, wands, enemies, balls, swing lines, blast: the later one in front.
- Default 1: met: every figure as hardware sprites with 4-bit patterns out of a cache of 128 places (1,130 different tiles); bosses on Layer 2, because they are up to 168 x 114 dots
- Default 2: met: platforms, ladders that stand, flowers, items on their cells (bonus fruit from flowers), doors, panel and all text pages stay on the ULA
- Default 3: met: the original's order (each pass of the recording compared)
- Default 4: met: one fixed colour per kind, see Figure colours
- Default 5: not covered: figures stay exactly as long as the original shows them; at a scene end they dissolve with the picture (see Hide); no sprite on menu, story and bonus pages
- Hide 0xB579: the original keeps its figures +0 frames: the end of the dissolve 0xB584 called at 0xB576: then all sprites and both Layer 2 pictures go. Each of the 17 steps takes the lit dots away where the ROM byte (0x0078 + 256 x step + 32 x line + column) has a 0: the same rule for sprites and boss. 35 scene ends, 595 steps compared: 0 dots differ.
- Replay check: 0xB557-0xB573 zeroes lines 0-175 of the hidden screen before a dissolve; a byte already 0 shows no change (43748, 45339, 46189), so the check takes those lines, only if all are 0.
- Dissolve time: a step takes 206,547 T, so its HALT ends the third frame: 3 frames a step; the hook makes the next step's patterns in that time. The game writes the byte 0xB58E itself (DI in play, NOP on its pages), so the hook stands in the loop's jump back (0xB5E5). The ROM must be in place there: 0x0078 to 0x2777.
- See-through effect: no: the masks blank the body; solid stays, the original look is an NXC option
- Player colour: game ink 7, bright 1: the girl is bright white on black in every scene, but while the game dims the play area. Her own colour stays (0xFF).
- Outline choice: black, 1 pixel: girl, ladders and platforms are the same bright white, and without the line she runs into them. The game's own masks draw nearly all of it.
- Player figure: frame 1279, 101,105-122,126: record 0x97CE, pictures 0 to 24, the one the recorded keys move, wand in hand
- Figure outline: shape: 1 pixel, up / down / left / right only, black; the game's mask dots further out or only diagonal are left out. Every pattern has the margin, so the line is there or not without other code. Not on the ladder, the cells in front of a boss (scenery) or the bosses' boxes
- Mask used: the game's own, holes open as in the original, less the dots the outline rule leaves out
- Figure colours: only colours the original's screen shows (never red or magenta). Player one bright white (her own); player two, letters, sweets, time-out monster bright cyan; sparkle, wand, swing lines, blast, coins bright yellow; balls, bombs, hot stones gold; clouds light grey; points green; drops blue. Crocodiles green, whale blue, elephant grey, last boss gold. Bonus boxes by fruit. Enemies by the source of their pictures (table 0xE640, bank 6; names and colours in nexclash/rod_land_art.py SETS), never alike in a scene
- Pattern values: 0 transparent, 1 the inside, 2 the outline, 3 the body colour of the palette offset, 4 to 15 free for painting, the same in every offset. Paint and outline change the pattern pages and the picture records only: no assembling.
- Attribute squares: none needed: cells are 16 x 16 and sit on the squares
- Items: coins, letters, fruit boxes, points are figures (sprites); fruit from flowers is a cell of the map and stays white
- Paint names from the start: RECOLOUR (player_one, player_two, sparkle, wand, swing, ball, spiked_ball, blast, cloud, fruit_box, coin, letter, points, bomb, stone, drop, small_crocodile, small_whale, small_elephant, crocodile, whale, elephant, last_boss, cat, clam, shark, snake, tube_worm, moth, long_hair, bat, imp, locust, knight, star), COLOURS, colour_identity, scenery_map (cells 0x8526, scene 0x94CF, art by code)
- NXC options: no outline (a paint without the line); Original colours (every figure bright white; only the sprite palette and the boss pictures' bytes differ, so the two go together)
- New feature: Each kind of figure has its own colour
- Dimmed play area: a bonus time turns the bright bit over (0xB392, from 0xC558, back at 0xD882); e_show picks the first or second palettes (NextReg 0x43) by the first cell's bit
- Clean scenery: possible: map and item list alone give the hidden screen without the plots, dot for dot
- Smooth redesign: no, because no scene scrolls. Figures move every second frame by 2 dots or more and could glide later
- Reads its own picture: no: proved: all figures taken out of every picture of the recording, 67,896 frames run on alike (all other memory compared at 345 points)
- Random numbers: 0xB152 LD A,R (0xB14F, several times a pass): the hook must add the R count of the plots left out, else enemies move otherwise. M1s of a plot, call to return, always the same: 24 x 24: 721 / 1681 / 2352 / 1681 for x & 3 = 0 / 1 / 2 / 3; 16 x 16: 461 / 942 / 1262 / 942; whole-byte 24 x 24: 578; crocodile 826; boss 25 + pairs of lines x (4 x width + 12); wand 358, cut 319 / 279 / 231 / 187 (x >> 2 = 32 / 3 / 2 / 35; count the other cut cases in the code); blast 7667 or 7666, 3 when off (its CALL has no test: add on less off); ladder 19 + 84 x pieces.
- Rewritten by the game in its drawing code: every plotter writes place, shift and SP into its own operands (0xA20C to 0xB14D); 0xA1F8, 0xA466, 0xA741, 0x8D3C (hidden screen, at the flip), 0x998F (boss path), 0xB621 and 0xB650-0xB6B2 (the box copier), 0x8DF7 to 0x91C6 (cell art of the scene), 0xB1B4 (text colour). No hook sits on one of them.
- Beam: the HALT is at 0x93B0; the new screen is on 213 T after the interrupt in every pass measured: everything changes in the border. The patterns must be up by then: at most 48 of 128 bytes in one pass, about 36000 T of 113,000 at 28 MHz.
- Blitter evaluation: CPU: 38 bytes of patterns a pass on average, at most 1,536, in blocks of 128; a boss box is a window on a ready Layer 2 picture; crocodiles: only changed boxes, 3,362 bytes a pass on average, 13,440 at most, under the time of the original's six plots, and the rest is waited out: DMA would gain nothing. T per call: figure list 36,131, change of screens 798, dissolve step 64,937
- Pace plan: no clock but this HALT: the hook pays back what it saves. Original time of a plot with memory waits: 24 x 24: 5,393 / 10,065 / 12,839 / 10,100 T for x & 3 = 0 to 3; 16 x 16: 3,155 / 5,632 / 6,977 / 5,678; wand 2,367; whole-byte 24 x 24: 3,977; crocodile 7,304; blast 50,375; ladder about 595 a piece of 8 lines; boss 35.87 x pairs x width + 169 x pairs + 1,051. Pay the sum less the hook's time: 388 of 390 measured passes keep the original's frames, pace 0.9975.
- Interrupts: IM 2, I = 0x88, vector 0x88FF. In play interrupts are off but for the HALT and the vector points at a bare return (0x8CD8); music and effects run twice a pass from bank 6 (0xEA83). On menu and story pages the handler 0x8CC2 plays and pages bank 6 and back: no hook runs there.
- Hook memory (as built): code in the alt ROM image from 0x2800; 48 bytes of state at 0x8000; work page and tables in slots 2 and 3, patterns and pictures in slot 0, only inside a hook, interrupts off. 0x5B00-0x5DBF (start-up tail) and 0x8000-0x817F are never used by the game. 0x5DC0-0x62CF holds pictures 64 to 72: not free.
- Free over the whole recording: 0x5B00-0x5DBF, 0x8000-0x817F, 0x7E60-0x7FFF.
- Next pages: work and tables 2, patterns 20, bosses 18, crocodiles 5, two working Layer 2 pictures 12, dissolve 2, alt ROM 2.
- Draws 0x8DB4-0x9217: cells of the map, stays.
- Draws 0xA21E-0xA429: 16 x 16 figures, sprite.
- Draws 0xA48E-0xA723: 24 x 24 figures, sprite (called from 0xB4DC, 0xB4E7, 0xBC41, 0xBC48 on menu and bonus pages: stays).
- Draws 0xA758-0xA7B7: rising ladder, sprite.
- Draws 0xA7FB-0xA819: balls and swing lines, sprite.
- Draws 0xACE2-0xAFF5: wand, sprite.
- Draws 0xB049-0xB13E: blast, sprite.
- Draws 0xB652-0xB6A8, 0xB844-0xB862: bosses, sprite (shown on Layer 2).
- Draws 0x9704-0x9706: colours of a new scene, stays.
- Draws 0x9E61-0x9F43, 0xA1B0-0xA1BB: colours of the panel, stays.
- Draws 0xA080-0xA0BE: digits of the panel on both screens, stays.
- Draws 0xB18D-0xB1B3: text, stays.
- Draws 0xB3A3-0xB3AF: bright bit of the whole play area turned over (bonus time), stays.
- Draws 0xB3D2-0xB3D7: colours of the EXTRA page, stays.
- Draws 0xB55C: hidden screen cleared at a scene end, erases.
- Draws 0xB59D-0xB5C0: dissolve, erases (see Hide).
- Draws 0xFE63-0xFE78: colour flashes before a boss scene, stays.
- Draws 0xEE26-0xEE4A: picture of the bonus page, stays.
- Draws 0xF14A-0xF686: story pictures, title, menu, clearing of pages, stays.
- Draws 0xF7F5-0xF7FA, 0xFBEA: page of the controls, stays.
- Draws 0xFC36-0xFC3B: colours of the name page, stays.
- Draws 0xBB85-0xBBA8, 0xBCED-0xBD3E: pictures unpacked and turned round at a scene start, buffer only, stays.
- Event first start: title, story pages, then scene 1; figures from the second flip on.
- Event menu: 0xF5AA and controls 0xF7EC; no sprite.
- Event room change: scene end 0xB53E: dissolve with the figures, then the new scene; the last picture made is never shown (35 of 35), its sprites must be dropped at 0x943B.
- Event boss: 0xFE58 flashes the colours of the empty play area; no figure on show.
- Event lost life: 0xC88C: falling pictures 6 to 9 (31 to 34), then wings 10 to 12, all by the same record. Forced 104 times and more.
- Event game over: 0xC4F0: scene end with the dissolve, text page 0xFBEC, name page. Forced.
- Event second game: 0xC370 clears all records. Forced.
- Event second player: record 0x97EF. Forced in all 35 scenes, and alone.
- Event pause: key 2 in play, 0xBDBF, called at 0xC3BA at the head of each pass: sound off, then it waits for the key to go, come and go again. No hook.
- Event time-out: when the scene's time runs out (counter at 0xC41B in bank 0) a monster comes, pictures 63 to 72, by the enemies' records: it has its own name (hurry_monster) and colour.
- Event box: none.
- Event pick-up: the record goes, points figure 48 to 52; EXTRA complete: 0xC504, scene end, then page 0xB3C4 with its own white ball. Forced for player two; player one's is the same code at the other address.
- Event level end: see room change; after scenes 2, 10, 34 and 35 story pages.
- Event ending: story pages 0xF05E on, two pages that wait for ENTER, then scene 1 again: in the recording.
- Replay proof: 30430 pictures, 187242 figures, 0 unexplained dots (67896 frames; 61898 play frames on show compared too; 35 scene ends with 595 dissolve steps, 0 differ); changes C 30395 (screen flips in the border), 390 of them with memory waits: early E 0, late L 0 of 68640 lines; forced: 25667 pictures, 174482 figures, 0 unexplained (all 35 scenes with two players, one, the second alone, 104 lives lost, 4 games over, EXTRA complete, name page, second game)
- Not reached by the recording: pictures 20, 44, 47, 63 to 72; the left-cut wand cases x >> 2 = 0, 1, 4 and right-cut 33, 34, 36 (counted in the simulator for all 38 cases). The swing picture 0xA827 is played: the game changes the third word of 0xA7BE in play.
- Names of the table 0xA7BE: +0 the round ball, +2 the spiked ball, +4 the two pictures of the swing lines beside the girl when the wand holds an enemy.
- Not understood: none.
- Design asks: effects, outlines, colour none
- Controls: 1 one player, 2 two players, 3 controls (each player: joystick, keys, or a second set): kept.
- Pace start: 158-160:3; 274-284:3; 340-342:X; 437-447:1; 500-510:0
- Pace keys: 6, 7, 9, 0
- Look moment 1: the title page builds up from dots, alike in both
- Look moment 2: level 1, three gold monsters whole on flowers and a ladder, the girl bright white at the ladder as in the original
- Look moment 3: level 1, four gold monsters, flowers and ladders whole round them; the girl was just caught (a life less)
- Look moment 4: level 1, three gold monsters close together, front over back, the girl whole on the ladder
- Pace pass: 0x98DB
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: 1 open pixel in 1 figure (frame 1111, (16, 164)); d not judged: no overlap at any moment tells which figure is in front; g, h not judged: cells the notes keep on the ULA, gaps of 3 of 5 figures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator)); B3 waits for the owner's `- Look: YYYY-MM-DD, pass: <their words>` line

## Painted scenery (1.3)
- Files: asm/rod_land_shared.asm (pages, variables), rod_land_paint.asm (alternate ROM: lists, loader, dissolve), rod_land_painted.asm + _boss + _pages (page 87 in slot 0), rod_land_pack.asm (page 86: reads the .nxb), nexclash/rod_land_painted.py (makes the pack: codec in docs/formats/NXB.md). Without PAINTED the hooks are 1.2's, byte for byte.
- Checks: rod_land_painted_check.py (scenes, over the recording); rod_land_pages_check.py and rod_land_lives_check.py (lives, cheats, options) run original and build side by side.
- Layers: scenery, platforms, ladders and panel on Layer 2 (a picture for each screen); flowers and all that moves as sprites of 15 colours; the ULA is off, the game draws there unseen.
- Order: as in the clash fix, flowers first. Past 128 sprites the blast gives way.
- Boss scenes 4, 13, 30, 35: the game leaves the item list of the scene before in memory. Do not draw it.
- Sending patterns gives slot 0 back to the ROM: map page 87 again after it.
- Scene load: the build reads the card in the original's time and waits out the rest of it.
- Pages (docs/sites/rod_land.json `local.page.*`): the painting on Layer 2, over it the game's own screen from its first text line on, its paper see-through (ULANext, ink = bits 0-2), inks 4 to 7 in four shades by the copper. Before a whole page dissolves the letters go into Layer 2's picture; the game's screen, all lit, becomes the dissolve's mask.
- Not in the recording, reached by keys or a value set at the loop's head (0xC3BA): rods, shoes, fight, scores, both redefine pages, EXTRA, life energy, GAME OVER, both names.
- Different on purpose: the bonus page's rising letters leave a trail of outlines, the painted ones none.
- A page's picture is checked whole (CRC-32) before a dot of it is shown in pieces of 2 KB with the music between them. ENTER to the title: 294 frames plain, 493 with the clash fix, 540 painted. Damaged: a page is the game's own, its girls painted; a place is black behind the painted cells; for anything else the clash fix's graphics show.
- The game's text stands in dots 8 to 243 across and down to line 183: the painted backs keep that free.
- The rods, shoes and fight pages come only when port 0xFE answers with bit 6 clear (0xF57C). A Next (emulator) answers so, the toolkit's model does not: check the pages with both.
- Cheats: each is an instruction in the girl's own copy of the code, so it takes two bytes: lives 0xC817 and 0xE49F (DEC A), immunity 0xC886 and 0xE50E (CALL Z).
- Menu in play (G and H): at 0xC4E7, once a pass, right behind the music's look at the keys (0xC4E4), not at 0xBDBF, whose bytes the redefine page writes (0xFAF3, 0xFB00). Its way in: 0x8040, as the dissolve reads the ROM copy from 0x0078 to 0x2777.
- With it on, lines 4 and 5 change nothing.
- Pace in the emulator, 35 scenes, two girls, the same 80 passes: original 6,176 frames, clash fix 6,186, painted 6,191; with music 6,169, 6,177; lowest scene 0.983, with music 0.991. With other chance (0.93 to 0.96 in five) or the simulator's clock: no measure. 1 MB: pages above 95 stay untouched.

## Atari ST music (1.4)
- Files: asm/rod_land_music.asm (ways in: ROM copy 0x3740; player: page 90 at slot 0), rod_land_music.py (tunes, sites), rod_land_music_check.py. Player, tunes: bank 45; rings: pages 20, 21.
- The game's player (start 0xE988, writer 0xF11D) runs on; only its tune's volumes go out as 0, its effects' 2 steps softer; the tunes play 3 louder. An effect then has 0.8 to 1.0 of the tune's level.
- Interrupts stay off: the clock in play is the video line. Calls come from the pass, its HALT, the unpacker, long loops, the dissolve, BOSS CLEAR!'s wait, a hook's looks at the line; the first behind the interrupt's line plays. The interrupt always does.
- What the calls take is made good: the game's player runs at 28 MHz in play (0x98E1, 0x9CB0), a dissolve's row 0x20 at 7 MHz.
- A tune goes on through a block's scenes, lost lives and the loading. Pause, G and H: silent at once, then on from there.
- Tunes: the game's own (title, stories, GAME OVER); the arcade's (scenes 11 to 21, bosses; probably 3, 5 to 10, BOSS CLEAR!, ending); our choice (1, 2, 22 on, EXTRA).

## Lessons
- [local: Rod Land dims its playfield by one attribute byte] worked: the bonus dimming is followed by second sprite and Layer 2 palettes, picked from one attribute byte
- [deferred Open: reconsider when the shared lesson cards are next extended] worked: count the instructions a plotter fetches, call to return, over the recording: here one number for each kind and shift, so the hook can give R back exactly
- [deferred Open: reconsider when the shared lesson cards are next extended] worked: prove a double-buffered game with the model map + figure table = picture; boss traces in the hidden screen look like scenery to a "clean before the plots" test
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: a flip that waits in HALT belongs to the next frame; take the new picture after the HALT, not at the call, or passes of one frame look wrong
- [local: the cut wand comes from this game's own table] worked: forced play with two players found the one rule the recording does not show (the wand cut at the right edge)
- [deferred Open: reconsider when the shared lesson cards are next extended] process: the shared cache was not taken: it knows one tile size and puts its patterns up at once; a list is made a pass ahead: no place still shown is overwritten, and the own cache keeps two lists of places in use
- [local: only this engine keeps two pattern lists in use] failed: an unshown list re-marked shown places and the dissolve uploaded into them; mark the shown list again first
- [local: this engine's tile list is made at build time] worked: leaving mask dots out of the outline empties some tiles; keep a tile wherever an outline could go, one pattern per need
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: a design named a picture as never reached (0xA827), but the game changes the pointer to it in play; only listing every (record place, picture address) pair shows that. Found by the first picture compare in B1
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: a planned hook site (0xB58E) is a byte the game itself rewrites (DI in play, NOP on its pages); check planned sites for writes over the whole recording. Found by B1
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: R counts of a plotter cut at the screen's edge were taken from the cases the recording shows; run the plotter in the simulator for every x case. Found by B1
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: the wand plot's range ended at 0xAF00; its cut variants run to 0xB004 (they write operands 0xAFA5, 0xAFCA before use)
- [deferred Open: reconsider when the shared lesson cards are next extended] worked: original and hook run from one state at each hook, pictures compared at each screen change: a wrong tile, line or R shows at once

- [local: found and mended in this engine] failed: the colours of the game's screen were given back after a page's dissolve but never kept; no picture showed it, because every page writes its own colours. Found by comparing memory at every stop of original and build side by side
- [local: the reference was made anew] failed: a painter's reference (the last page) was taken in the middle of the game's dissolve, and the painting showed other people. Compare every reference with the game's whole picture before painting: dots that differ must be 0
- [local: PIECE in rod_land_pack.asm] failed: a check of 4 KB and its reading took more than a frame and the music lost two steps; 2 KB fit. Count the player's steps against the frames over every wait on the card
- [local: this game's plotters run over the screen's edge into the ROM; Player.hard_rom] failed: a simulator that keeps the original's writes into the ROM changes what the game reads from address 5 later (scene 10 has no first kind of enemy: its pointer is 0). Undo such writes at once
- [local: the flash before a boss is 25 dark and 25 white halves; stops FE5A and FE6A in rod_land_pages_check] failed: the check stopped in the dark half only, where a flash nobody sees looks right; the planted fault showed it, only once all faults ran on the final build
- [local: Player.int_active in rod_land_pages_check] failed: the simulator models LD A,I (P/V = 0 when an interrupt falls into it) by its own frames, not the machine's: a page's IFF came back wrong in the check only. Set its window to 0 and do it where the interrupt is taken
- [local: opace, a probe of this game] failed: pace measured in two runs with other random numbers gave 0.90 for a scene that has 0.98. HALT moves R: set R at every LD A,R (0xB152) from one list, then all figures agree
- [local: this game's pages all come by keys or by one value; rod_land_pages_check] worked: two machines over the game's own code, compared at the same places, need no recording: keys and one value are enough to reach every page
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: a player called from loops with interrupts off told frames by the video line going back; in a loop of HALTs every interrupt comes at the same line, equal reads as "no time has passed", and 100 frames were silent. The interrupt itself always plays
- [deferred Open: reconsider when the shared lesson cards are next extended] failed: the line tells no more than one frame: after a little over one or two frames without a call it reads as none. Place calls so that the longest way between two is under a frame where it can be, and count what is left (here 4 frames at most, while a scene loads)
- [local: mu_drive and mu_row in rod_land_music.asm, this game calls its driver twice a pass] worked: what added music costs is made good by running the game's own driver at 28 MHz and one row of a dissolve at 7 MHz; no wait and no frame more in any scene
- [local: mu_piece and mu_beat of rod_land_music.asm; counted in rod_land_music_check] failed: inserted code let a routine fall through into the next one, and every piece unpacked played a frame of the tune; each frame was the right next one. Only counting the tune's frames in one frame of the picture showed it
- [local: the event lists of this game's recording took all memory of the machine] failed: a measurement over a whole recording kept every event. Count in arrays of fixed size, leave out the loop that waits for the interrupt, and try 1,000 frames first
- [local: the menu's hook is chosen for each patch by hand, outside this repo] failed: a hook on an operand the game rewrites, 0xBDC0 of LD A,0xF7. It held until someone chose their own keys. Before a place is taken: search every bank for stores to each of its bytes, and go through the redefine page for real
- [local: this game's own player on the second AY and the menu from outside this repo] failed: the music looked for G and H at the head of the pass, the menu a little later; in 2 of 80 openings at random moments the keys came between the two and a note hung. The look now stands in the instruction before the menu's; the check measures the time between them

## Friction
- reuse: [none: nothing to reuse yet]
- retries: [local: three rounds on this engine's own verifier and outline] outline corners, then left-out dots keyed by bytes instead of tile number.
- environment: [none: no git, harness or network workaround]
- hand-rolled: [local: a corner counter for this engine's tiles] and picture rows for the bosses, kept out of the repo.
- scratch: [local: throwaway probes] boss starts, colour and tile counts, dropped.

## Open
- Shared lesson cards: counting R per plotter, flips that wait in HALT, picture addresses changed in play, hook sites the game rewrites, music by the video line.

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.preserve-r: used
- optimise.pattern-cache: used, own code (see Lessons): 128 places for 1,130 tiles

## Lesson use
- lesson.128k-screen-bank-double-buffer: used (sprites change with the 7FFD flip)
- lesson.check-patch-sites-for-self-modification: used after the fault (the site 0xB58E moved to 0xB5E5)

## Stage log
- 2026-12-23 stage 0; 2026-12-24 stage A1.
- 2026-12-26 build.
- 2026-12-27: pace and look start as the recording does (controls 6 to 0 first): the old keys never moved the girl. Seen in JNext and OverSpec.

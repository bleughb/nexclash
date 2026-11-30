# TID engine (Oliver Twins, Codemasters): Treasure Island Dizzy, Fantasy World Dizzy, Magicland Dizzy

48K. The engine shared by the three games; per-game files (outputs, references, facts, status,
hardware checklist): games/treasure_island_dizzy.md, games/fantasy_world_dizzy.md,
games/magicland_dizzy.md. Prince of the Yolkfolk (games/prince_of_the_yolkfolk.md) uses a variant
(`tid_mirror`). Builders: generic (nexclash/build.py, identify.py, templates.json; altrom default)
for Fantasy World and Magicland; dedicated nexclash/dizzy_patch.py for Treasure Island (bubble
virtual read; printer only). Signature: signatures.json `tid_engine`.

## Engine and per-game facts
- Player = 39 frames, 24 px wide, <= 21 rows; masked plot; pre-shifts not stored.
  103 unique 16x16 4-bit patterns (all three games).
- Plotter: entry `LD (workspace),A`; inputs A=frame, E=X in 4-px units, L=bottom row+1;
  signature `A1 A8 D9 47 AE 12 70` at plotter+115 (+116 in Dizzy 6: entry followed by PUSH IX); 7 screen writes `LD (HL),B`
  (preceded by `LD (DE),A`); DI inside, may end EI/RET (then entered by JP).
- Eraser: `DI / LD (spsave),SP` (+5 = continue); restores screen from an XOR undo
  buffer: col, height, row-ptr (2 bytes), then 4 bytes per row; 4 screen writes
  `LD (HL),A` after XOR C / XOR B.
- Plot entry block copies X/Y/frame to "old" copies, loads E/L/A, then CALL or JP plotter.
- Room wipe: `LD IX,nn / LD A,136 / LD DE,1` (+4 continue); zero-fills the play area.
- Box routine (inventory/dialogue, overwrites play area): `LD A,(nn) / ADD A,4 / SRL A / LD (nn),A`.
- In-game ISR: DI, pushes, frame counter, `CALL Z,tick` then `CALL sound` <- hide slot.
- Pixel test: `LD C,A / LD B,0 / SRL C / JR C` (+8 AND 240 read, +13 AND 15 read).
- Frame table: word offsets; graphics base = table + 78 (39 entries).
- Title-screen ISR = beeper music, timing-critical: NEVER hook it.
Per game (all verified; full maps in the *_dizzy*.json profiles):
| | Treasure Island | Fantasy World | Magicland |
|---|---|---|---|
| plotter / eraser | 39774 / 40087 | 56705 / 57020 | 39744 / 40059 |
| plot site | CALL at 61578 | JP at 63940 | JP at 40445 |
| undo buffer | 40149 | 57083 | 23552 (sysvars area) |
| frame table | 40249 | 57183 | 24644 |
| wipe / box | 44931 / none | 61865 / 62343 | 37091 / 37690 |
| ISR hide call | 61362 | 63725 | 65380 |
| pixel test | 62333 | 64672 | 41268 |
| logic reads player pixels? | YES (bubbles at 63000 -> virtual read) | no | no |
| printer buffer | free | free | USED (bit-reverse table for mirrored objects) |
| ROM used | - | no | no |
| stack | - | SP 0x5FF2 | SP 0xA2F9, low-water 0xA2BD, code below it |
Colours: Dizzy's sprite palette is index 1 black, index 2 his white, which Dean's set-up (templates.json `setup`,
dizzy_patch.SETUP) writes 0xB6, 5/7 grey; the originals draw him bright white. Since 2026-11-30 the published reworks
write 0xFF (nexclash/dizzy_series.py, NEXCLASH_DIZZY_WHITE=1; Dean's 48K builds unchanged). The 39 frames of all four
games are byte-identical, so Treasure Island's Enhanced Dizzy (Jao Paulo, Spec256) carries whole to Fantasy World,
Magicland and Prince of the Yolkfolk (NEXCLASH_DIZZY_COLOURS); the Yolkfolk are objects on the ULA in every build.
Game quirks: Fantasy World byte 62569=255 enables Kempston (use the keyboard snapshot);
Fantasy World and Dizzy 1 execute `LD R,A`; Magicland's object plotter self-modifies
36775 (NOP/XOR (HL)) and 36772 (JP 36795 = mirrored path via 0x5B00 table).

## Painting sheets (2026-11-30)
The owner: "we should extract the sprite sheets for them all". Code: nexclash/dizzy_sheets.py; each engine (tid128_colour,
fwd128, magicland128, yolk128) has RECOLOUR for its Enhanced rework, so `nexclash.py recolour ENHANCED.nex PAINTED.png`
works. Keys F<frame>R<row>B<byte> (bit = pixel, check = mask << 8 | graphics): the four games hold the same 39 frames in
the same order (frames MD5 12b0ce95), so their sheets are one picture and their maps one map (identity game
'dizzy_series'): one painting recolours all four (tested: the same 84-pixel painting into each build). The Enhanced
colours derive from the private colour source, so no map is committed: default_map_for_nex reads it back from the build
(patterns, table, the palette the set-up loads). Round trip on the published Enhanced builds: byte for byte. The
Yolkfolk stay object images on the ULA (Fantasy World images 32-37, Magicland 35-37 and 247-251, Prince of the Yolkfolk
148, 149, 161, 162, 223, 224, 247 in each game's object table, found by Treasure Island's selector code); their engine
plan is in each game's notes.

## Locating sites
(Moved from PLAYBOOK 2, 2026-11-08.)
If a known engine matches, align its plotter/eraser instruction-by-instruction
against the known game's (normalise 4-5 digit operands to N; where the opcode
text matches, the numbers map old->new). Then locate by pattern:
plot entry (JP/CALL to plotter), eraser (DI / LD (spsave),SP), screen-write
sites (LD (HL),B after LD (DE),A in plotter; LD (HL),A after XOR C/B in
eraser), wipe (LD IX,nn / LD A,136 / LD DE,1), box (LD A,(nn) / ADD A,4 /
SRL A / LD (nn),A), ISR (IM2 vector -> handler; the CALL after the logic-tick
CALL is the hide slot), pixel test (LD C,A / LD B,0 / SRL C / JR C).
Verify every site's original bytes before building.

## Every graphic in colour (2026-11-30)
The owner: "the ask was for more sprites, items etc. so its a real colour enhanced". Treasure Island's Enhanced build
(tid128_colour) already colours every image its renderer draws (items, creatures, scenery, text) on Layer 2 from its
Spec256 source; the other three coloured only Dizzy. nexclash/tid_layer2.py + asm/tid_layer2.asm (one source,
assembled per game: profile tid_layer2.json, sections hooks / ml_hooks / yolk_hooks) give Fantasy World, Magicland and
Prince of the Yolkfolk the same kind of surface in their Enhanced set only (NEXCLASH_DIZZY_OBJECTS=1 with the series'
colour source; rework v14_enhanced, version 1.4). The default builds are untouched (1.3's bytes).
- Renderer (FWD / ML / Yolk addresses): entry 0xBC60 / 0x8E4A / 0x8B8C; whole-byte row 0xBDB4 / 0x8F9E / 0x8CE0 (DEC
  HL / LD A,(count)); half-byte row 0xBE1C / 0x9006 / 0x8D48 (the CALL target at +5 picks XOR / replace, forward /
  mirrored); count 0xBC5B / 0x9B30 / 0x95BF, half flag +1; mirror flag (JP) 0xBDBA / 0x8FA4 / 0x8CE6, XOR op +3.
  Room wipe row 0xF1B2 / 0x90EC / 0x8E2E, box clear row 0xF3A5 / 0x9358 / 0x909A (LD L,(IX+0)). Image table 0xBEF9 /
  0xC20F / 0xAE87 (+0x200 = graphics base). Treasure Island's renderer is another version (0x7A9A, OR mode too).
- Colours: each image matched against Treasure Island's by bitmap: exact, the same picture shifted or mirrored, or a few
  pixels apart; carried pixels take Treasure Island's Spec256 index (ink black = 255, opaque; paper black and Spec256
  255 = 0, see-through), any other pixel 0. Layer 2 above the ULA, index 0 see-through: no colour = the game's own.
  Carried: Fantasy World 59 of 196 images, Magicland 54 of 242, Prince 53 of 218 (fonts, coins, keys, branches, water,
  some items); every Yolkfolk image is left to paint.
- Hooks: each row hook repeats that row on Layer 2 (XOR or replace, mirrored, half-byte offsets) from the expanded
  source (8 bytes a graphics byte, pages 41+; 40 and the page after are zero); wipe and box rows clear. The ULA write is
  the game's own. The renderer runs at 28 MHz (a scope at its entry; the caller's speed back at its RET), which pays
  for the hooks (pace below). Each hook: 28 MHz from its fourth instruction, interrupts off; the interrupt
  latch (NextREG 0xC8) is read in the exit stub just before EI at the caller's speed (an interrupt that starts after
  the read is still asserted at EI); latched -> the game ISR is entered through its IM 2 vector as if it came after the
  displaced instructions; the ISR hide call goes through isr_wrap, which clears the latch (so a latch set at a hook's
  entry is stale: cleared while interrupts are still on). XOR rows of a source with no colour return early
  (granule flags, 32 bytes each, in the code page; recolour rewrites them). Stubs at 0x3000 in alt ROM image 1.
- Proof (tid_layer2.verify, every recording): each row, wipe and box event's hook run against the original's displaced
  instructions (registers, memory, speed, MMU), its Layer 2 pixels against an independent model on a persistent
  canvas, the model's 1-bit image against what the game then writes to the ULA, and every other screen write against
  the canvas (a ULA change under a coloured pixel would be hidden: none in any recording). Unit cases: 4 clocks x 2
  interrupt states, a latched interrupt (serviced / left latched), a stale latch, the LD A,I glitch, the renderer scope
  at 4 clocks against the original renderer. Negatives: source one pixel late, XOR as replace, mirrored forward, clears
  that leave colour, no stale clear, scope not restoring the speed, a latch never serviced.
- Pace, OverSpec headless (updates and interrupts counted by breakpoints that never stop, every frame; the build keyed
  to the control's updates): Prince +0.00 % in 8 runs, all in lockstep to the end; Magicland -0.12 to +1.08 % overall,
  busy to +2.31 %; Fantasy World +0.00 % until its first death box, which draws a frame later (7 frames, not 6), as
  does the redraw after it (17, not 16). Interrupts served as the control's, or up to 4 fewer in a busy span. No
  flicker; 15-minute soaks clean. JNext 1.3.5 (cycles, AY writes; OverSpec counts neither): Prince +0.00 %, Magicland
  -4.17 to +1.16 %, AY equal. Before the latch moved to the exit stub: interrupts lost (Prince AY 688 of 700).
- Known issue: Layer 2 shows the colours the ULA's attributes hide (ink = paper). While a room is drawn the original's
  cells are black and the build's coloured pictures already show: in the first walk of each game, 195 / 200 / 45 of
  12,000 frames (Fantasy World / Magicland / Prince), in spans of under a second, all room changes (measured every 5th
  frame).

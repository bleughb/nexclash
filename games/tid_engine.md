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

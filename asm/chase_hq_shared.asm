; Chase H.Q. painted: the pages of memory and the names that the hooks' page, the drawing code and the pack's reader share.
; nexclash/chase_hq_art.py has the same page numbers and offsets.
PG_READ EQU 16          ; not-address: the pack's reader, slot 7
PG_HOOK EQU 16          ; not-address: once the pack is read: the hooks' page in place of the alternate ROM's, with the noise that is to be played
NZ_BUF  EQU 0xC800      ; not-address: there: to its end, at slot 6 while it is made
NZ_DMA  EQU 0x2800      ; not-address: and at slot 1, where the DMA reads
PG_SPK  EQU 44          ; not-address: Arcade speech's code, slot 7, and the noises instead of PG_HOOK
PG_SAY  EQU 172         ; not-address: the phrases, to 219 at the most
D_AY    EQU 0x80        ; not-address: the numbers of the two doors that are not the loop's
D_NOISE EQU 0x81        ; not-address
D_SAY   EQU 0x82        ; not-address
D_PAUSE EQU 0x83        ; not-address
D_SCR   EQU 0x90        ; not-address: the pages' doors
PG_WORK EQU 17          ; not-address: numbers and lists, slot 0
PG_CODE EQU 18          ; not-address: two: the drawing code, slots 2 and 3
PG_COP  EQU 20          ; not-address: four Copper lists of 2K, slot 7
PG_CELLS EQU 21         ; not-address: the game's own panel, as it was drawn last
PG_SET  EQU 22          ; not-address: ten: Layer 2, one picture of 320 x 256
PG_TAB  EQU 32          ; not-address: the road's tables, slot 4
PG_SIZE EQU 33          ; not-address: the things' sizes, slot 4
PG_LIST EQU 34          ; not-address: two: lists of tiles and ladders, slots 5 and 6
PG_MAP  EQU 36          ; not-address: where a tile's pattern is, slot 7
PG_CLIP EQU 37          ; not-address: patterns cut off by a hill, slot 6
PG_WIDE EQU 58          ; not-address: ten: a third picture for Layer 2: the road's rows, 0 to 229 dots wide
PG_SKY  EQU 68          ; not-address: five times three: the skies
PG_PAL  EQU 38          ; not-address
PG_PANEL EQU 40         ; not-address: two: the panel as painted
PG_LIGHT EQU 39         ; not-address: the roof lights: red off and on, blue off and on, 40 x 48 each
PG_FACE EQU 42          ; not-address: the portraits, 32 x 40 each
PG_NOISE EQU 43         ; not-address: the noises that are always the same, made once at the start
PG_GATE EQU 48          ; not-address: ten: a second picture for Layer 2: the tunnel's mouth, and the road's rows once more
PG_TILE EQU 83          ; not-address: the tiles, 64 a page, to 149
PG_SCR  EQU 45         ; not-address: the pages' code, slot 7
PG_MUSIC EQU 23         ; not-address: the tunes, packed, until the start-up's end
PG_TUNE1 EQU 48         ; not-address: ten: their frames, where there is 1 MB: no painting then,
PG_TUNE2 EQU 162        ; not-address: and where there are 2
PG_PLAY EQU 46          ; not-address: two that nothing here touches, also with 1 MB: the menu in play
PG_LAST EQU 223         ; not-address: the last one of 2 MB
ATTR_AT EQU 0x1800      ; not-address: in the file, behind Arcade speech's code: the title's attributes, that are black in the game's screen with the
                        ; painting on: the loader shows it before anything here runs
PG_LATE EQU 140         ; not-address: the tiles from here on come last from the pack: these eight are the buffer for all else
PG_PIC  EQU 150         ; not-address: four: the page of the game that is there, 256 columns of 128 dots
BAR_X   EQU 64          ; not-address: the bar while the pack is read: columns and rows of Layer 2
BAR_W   EQU 184         ; not-address
BAR_Y   EQU 88          ; not-address
PG_ZIP  EQU 154         ; not-address: to 159: all of them packed
PICPAL  EQU 0x9800      ; not-address: PG_PAL at slot 4: their colours, 128 each
PG_TEXT EQU 160         ; not-address: two: patterns of two letters each, 120 at most
TEXT0   EQU (PG_TEXT - PG_TILE) * 64    ; not-address: the first one's number as a tile
TEXTKEYS EQU 0xFC00     ; not-address: PG_TEXT + 1 at slot 7: which letters
; rows of the picture
R_PANEL EQU 0           ; not-address
R_SKY   EQU 64          ; not-address: 96 rows; the last one lies on the horizon
R_ROAD  EQU 160         ; not-address
R_GRND  EQU 255         ; not-address: ground alone
; ---- PG_TAB at slot 4
T_STEP  EQU 22          ; not-address
T_BASE  EQU 0x8000      ; not-address: 64 steps x 22: how far from the picture's foot each row of posts stands on flat ground, and its 256ths
T_BASEL EQU 0x8580      ; not-address
T_SCALE EQU 0x8B00      ; not-address: how much of a bend shows there, 0.16
T_SCALEL EQU 0x9080     ; not-address
T_RECD  EQU 0x9700      ; not-address: from one of T_RECL's numbers down to the next, half of it
T_CURVE EQU 0x9800      ; not-address: 512 words: where a road goes that turns so far, 16ths of a dot
T_LINE  EQU 0x9C00      ; not-address: half a width -> the row of the road's line in the tunnel's picture
T_EDGE  EQU 0x9D00      ; not-address: half a width -> the row of the left edge's line, the right one's is the next
T_RECL  EQU 0x9E00      ; not-address: 2^31 / (0x8000 + 256 n), the low bytes, the high ones 128 behind
; ---- PG_SIZE at slot 4
S_DIR   EQU 0x8000      ; not-address: 8 bytes a thing: its sizes, its ladder
S_TYPE  EQU 0x8200      ; not-address: 5 stages x 2 sides x 16 types
S_OFFS  EQU 0x82A0      ; not-address: and how far from the road's edge
S_PLACE EQU 0x8340      ; not-address: 5 stages x 64 things: the set of colours
S_CARS  EQU 0x8480      ; not-address: 5 stages x 8 x (picture table in the game, thing)
S_ROOF  EQU 0x8520      ; not-address: 30 x 2: the light on the roof
S_FONT  EQU 0x855C      ; not-address: the letters' tiles
S_INV   EQU 0x9900      ; not-address: 2^18 / (16 n + 512), the low bytes
FADED   EQU 0x9400      ; not-address: PG_PAL at slot 4: the stage's colours as they are now
; ---- the game
G_FRAC  EQU 0xA23F
G_SEG   EQU 0xA240
G_PLACE EQU 0xA26C
G_SKYH  EQU 0xA171
G_TURN  EQU 0xC7E8
G_CARS  EQU 0xA188
G_RING  EQU 0xEE00
G_STAGE EQU 0x8007
G_STEER EQU 0xA250
G_SIDE  EQU 0xA251
G_JUMP  EQU 0xA22A
G_BOUNCE EQU 0xB5AB
G_PITCH EQU 0xB5B0
G_TURBOS EQU 0xA170
G_BURN  EQU 0xA24E
G_FORK  EQU 0xA265
G_FROW  EQU 0xA266
G_TAKEN EQU 0xA249
G_HELI  EQU 0xA224
G_ARROW EQU 0xA227
G_LIGHT EQU 0xA228
G_HUNT  EQU 0xA22E
G_ARM   EQU 0xA22F
G_LATE  EQU 0xA229
G_OVER  EQU 0xA230
G_TEXT  EQU 0xA231
G_LEVEL EQU 0xA232
G_DAMAGE EQU 0xA233
G_ROT   EQU 0xA234
G_TICK  EQU 0xA236
G_DIRT  EQU 0xA23E
G_SLIDE EQU 0xA24D
G_AIR   EQU 0xB064
G_BURST EQU 0xB3DC
G_ARMN  EQU 0xB477
; ---- the things that the engine knows by name, as FIRST in nexclash/chase_hq_art.py
N_PLAYER EQU 1          ; not-address
N_HELI   EQU 2          ; not-address
N_HERE   EQU 3          ; not-address
N_BURST  EQU 4          ; not-address
N_FLAME  EQU 5          ; not-address: two
N_SMOKE  EQU 7          ; not-address
N_DUST   EQU 8          ; not-address
N_SPARK  EQU 9          ; not-address
N_BEACON EQU 10         ; not-address
N_TURBO  EQU 11         ; not-address
N_SHADOW EQU 12         ; not-address
N_TURN   EQU 13         ; not-address
N_ARM    EQU 14         ; not-address
N_BAR    EQU 15         ; not-address
N_SHARD  EQU 16         ; not-address
N_HSHADE EQU 17         ; not-address
N_LETTERS EQU 18         ; not-address
N_OFFICER EQU 19         ; not-address
N_WANTED EQU 20         ; not-address: five
N_LEG    EQU 25         ; not-address: a gantry's leg, on both sides of the road
N_BEAM   EQU 26         ; not-address: 16 dots of what lies across the two
S_CAR    EQU S_DIR + 8 * N_PLAYER + 4 ; not-address: where the player's car stands: its left end, the row below its feet + 32

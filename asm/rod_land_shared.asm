; Rod-Land, "Painted scenery": the names that asm/rod_land_painted.asm (the hooks in the alternate ROM and the page PAINTPG, slot 0) and
; asm/rod_land_pack.asm (the picture pack's reader, slot 7) have in common; nexclash/rod_land_painted.py has the same numbers. All pages are
; 8K pages below 94, for a 1MB Next (bank 47 is the G+H menu's). Until the pack has passed, pages 28 to 70 hold the build's own pictures.
; ---- pages ----
ALTPAGE   EQU 24                ; not-address: the alternate ROM's 0x2000 to 0x3FFF, until the start-up has copied it
TABPG     EQU 27                ; not-address: the tables; the build's own until the pack has passed
PATPG     EQU 28                ; not-address: the sprite patterns, twelve
KITPG     EQU 40                ; not-address: ladder top, ladder, door quarters, three platforms: 16 x 16
PANPG     EQU 41                ; not-address: the panel, 256 x 16; ten digits, five lit letters
COLPG     EQU 42                ; not-address: the colours
LA        EQU 48                ; not-address: Layer 2, 256 x 192: the scene; with a boss, one of two
LB        EQU 54                ; not-address: ... the other one
LM        EQU 60                ; not-address: ... the scene without the boss
BOSSPG    EQU 66                ; not-address: the scene's boss pictures, up to six
PACKBUF   EQU 72                ; not-address: the reader's buffer, eight
SAVEPG    EQU 80                ; not-address: the game's screen while it dissolves
PACKPG    EQU 86                ; not-address: the reader
PAINTPG   EQU 87                ; not-address: this engine's larger code
ROMPG     EQU 88                ; not-address: the painted hooks for ALTPAGE, then the list of the game's bytes they need
ROMAT     EQU 0x0800            ; not-address: where the hooks begin in ALTPAGE
ROMLEN    EQU 0x1400            ; not-address: ... and how much of it is theirs, 0x2800 to 0x3BFF; in ROMPG the list of the game's bytes follows
A_TICK    EQU 0x28B5            ; not-address: hlib_pace_tick there (rod_land_painted.asm asserts it)
A_MUSIC   EQU 0x0010            ; not-address: p_music in PAINTPG (asserted there too)
; ---- the tables' page, slot 3 ----
TP        EQU 0x6000            ; not-address: where slot 3 stands
T_PTR     EQU TP                ; 2 bytes a picture: where its entry is: palette offset * 16, n, n x (x, y, tile and its mirror bits)
T_SCN     EQU TP + 0x0330       ; not-address: 8 bytes a scene: first picture of its two enemy sets, their colours, the flower's kind, the platforms' kind
T_FLO     EQU TP + 0x0480       ; not-address: 6 kinds x 3 phases: a tile
T_MRK     EQU TP + 0x04B0       ; not-address: 6 score marks: a tile
T_LAD     EQU TP + 0x04C0       ; not-address: the magic ladders, 2 x (16 lines, 8 lines): a tile
T_FRO     EQU TP + 0x04C8       ; not-address: a platform cell in front of the boss: a tile
T_BOSS    EQU TP + 0x04D0       ; not-address: 8 bytes a boss picture: page, its place there / 256, width, lines, first column and line from the game's box
ID_BLAST  EQU 399               ; not-address: the blast's two pictures
; ---- the kit's page, the panel's, the colours' ----
K_LADDER  EQU 0x0000            ; not-address
K_DOOR    EQU 0x0200            ; not-address
K_PLAT    EQU 0x0600            ; not-address
N_DIGIT   EQU 0x1000            ; not-address
N_LIT     EQU 0x1280            ; not-address
C_SPR     EQU 0x0200            ; not-address: 16 x 16 colours of two bytes; before them Layer 2's 256
C_ENEMY   EQU 0x0400            ; not-address
C_FLOWER  EQU 0x0580            ; not-address
C_DIM     EQU 0x0800            ; not-address: the same again, dimmed
CLEAR     EQU 255               ; not-address: see-through in the kit and the panel
KEYCOL    EQU 0xE3              ; not-address: Layer 2's see-through colour
O_FLOWER  EQU 4                 ; not-address: sprite palette offsets
O_VIOLET  EQU 6                 ; not-address
O_PINK    EQU 8                 ; not-address
O_MARKS   EQU 11                ; not-address
NSCENES   EQU 35                ; not-address
; ---- what the reader is asked for (D, E) ----
J_START   EQU 255               ; not-address: once, before the game runs
J_SCENE   EQU 0                 ; not-address: scene E into LA, lines 0 to 175; its boss's pictures into BOSSPG
J_PAGE    EQU 1                 ; not-address: page picture E into LA; its own colours into PAGECOL
; ---- the pages' pictures: the numbers of their entries ----
E_TITLE   EQU 0                 ; not-address
E_BACK    EQU 1                 ; not-address: the back of the pages of text, in the scenes' colours
E_RODS    EQU 2                 ; not-address
E_SHOES   EQU 3                 ; not-address
E_FIGHT   EQU 4                 ; not-address
E_FAIRY   EQU 5                 ; not-address
E_KEYS    EQU 6                 ; not-address: the title's, dark under its text
E_STORY   EQU 16                ; not-address: + the game's number of the picture, 0 to 10
PAGECOL   EQU 77                ; not-address: a page of the buffer: the picture's 256 colours of two bytes
C_INK     EQU 232               ; not-address: Layer 2's numbers of the letters' colours: four shades of inks 4 to 7, then inks 1 to 3
; ---- PAINTPG's first bytes: what lasts ----
V_ON      EQU 0x0000            ; not-address: 1: the pack has passed, the painted hooks are in
V_STATE   EQU 0x0001            ; not-address: 0 the game's own pages, 1 between two scenes (the panel alone), 2 a scene is loaded, not on show yet, 3 it is on show,
                                ; 4 a page, 5 a page with the panel
V_BUF     EQU 0x0002            ; not-address: with a boss: 0 LA is on show, 1 LB
V_BOSS    EQU 0x0003            ; not-address: 1 a scene with a boss
V_DREW    EQU 0x0004            ; not-address: 1 the hidden picture is ready for the next change of screens
V_HAVE    EQU 0x0005            ; not-address: the scene whose picture is in LA, 255 none
V_LOST    EQU 0x0006            ; not-address: pieces of the pack that did not come
V_WAITED  EQU 0x0008            ; not-address: 2 bytes: lines the loading took
V_ROWS    EQU 0x000A            ; not-address: a page dissolves: text rows below the part the game takes
V_COV     EQU 0x000B            ; not-address: 1 the game's screen covers the page's picture
V_PCOL    EQU 0x000C            ; not-address: 1 Layer 2 has a page's own colours
V_PNO     EQU 0x000D            ; not-address: 1 the page's picture did not come: the game's own page is on show
V_LEFT    EQU 0x000E            ; not-address: the stream of a page's picture to leave out: 11 the panel's lines, 255 none

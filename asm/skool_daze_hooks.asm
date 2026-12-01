; Skool Daze (Microsphere, 1985, 48K) - characters as hardware sprites. Game addresses here; the hook body is
; asm/skool_hooks.inc (shared with the Skool engine's other profile, Back to Skool). Facts: games/skool_daze.md.

        DEVICE ZXSPECTRUMNEXT

LEFTCOL EQU 0x7F00          ; skool column shown at screen column 0
SCRATCH EQU 0x7F01          ; the composer's 8-byte cell scratch
FIN_ADJ EQU 23              ; R: 43 M1s of the original loop, 16 to the LD A,R, 4 after the LD R,A
FIN_ADJC EQU 31             ; ... the questions' path (the original loop): 8 fewer M1s to its LD A,R
CHAR0   EQU 152             ; page of character 0's buffer (+0x60 state, +0x61 y, +0x62 x)
NCHAR   EQU 21              ; 11 little boys, 4 teachers, Boy Wander, Angelface, Einstein, 2 pellets, Eric
ROW0    EQU 152             ; skool row shown at screen row 0 (rows 152-172 = screen rows 0-20)
TTAB    EQU 173             ; tile id of tile (column c, row r) for state s at page TTAB + 4c + r, byte s
GFXB    EQU 185             ; tile graphics: line n at page G + 2n, mask at G + 2n + 1, byte = tile id
GFXT    EQU 201             ; ... the teachers' set (character pages TEACH0..TEACH1-1)
TEACH0  EQU 163
TEACH1  EQU 167
REFRESH EQU 0x6992          ; dirty-cell refresh
SCROLL_R EQU 0x6000         ; one column, the view moves left (LEFTCOL - 1)
SCROLL_L EQU 0x609B         ; one column, the view moves right (LEFTCOL + 1)
CLIP_Y2 EQU 167             ; play area rows 0-20
R_ADJ   EQU 7
REF_ADJ EQU 10
BLK_ADJ EQU 10              ; the writers' R adjustments (the verifier checks R)
BUB_ADJ EQU 12
UNB_ADJ EQU 12
FCL_ADJ EQU 8
SHL_ADJ EQU 7
FST_ADJ EQU 10
DRT_ADJ EQU 10
MARK    EQU 0x7087          ; marks map cell (D row, E column) for the refresh to redraw
DIRTY   EQU 0x7F0C          ; the refresh's dirty bits: 4 bytes a screen row, bit 0 = the first of 8 columns
BLOCK   EQU 0x7519          ; 8 x 3 attributes from HL to DE, then the cells' pixels (the lines box, the panel)
BUBBLE  EQU 0x734E          ; puts a speech bubble up (attributes, the lip in the map and on screen)
UNBUBBLE EQU 0x7432         ; takes it down
UNB_CALL EQU 0x72D2         ; ... its first CALL
BUBPOS  EQU 0x7F64          ; the bubble's lip: map column, map row (0: no bubble)
FLASHCLR EQU 0xF70A         ; FLASH off on every attribute and the map's (a new game)
SHIELD  EQU 0x6E1F          ; a shield's FLASH toggled: LD (DE),A (the map) / LD (HL),A (the screen) / LD A,B
FLASHSET EQU 0xF76F         ; SET 7,(HL) / RET: the screen attribute of the last shield's FLASH
HOOK_ORG EQU 0x386E
TRANSP  EQU 0xE3            ; global transparency (checked free by the build)
STORE_TAB EQU 25            ; frame table page (bank 12, second half)
STORE_FR EQU 26             ; first frame store page
SLOT3   EQU 11              ; the 48K page at 0x6000-0x7FFF

; the painted school on Layer 2 (asm/skool_layer.inc; data built by nexclash/skool_paint.py)
ROWS    EQU 21              ; play area rows (map rows 152-172)
MAPW    EQU 96              ; map columns
FRAMES  EQU 23672
SLOT4   EQU 4               ; the 48K pages at 0x8000 and 0xA000
SLOT5   EQU 5
REFPAGE EQU 52              ; what the painting depicts: 16 bytes a map cell, pages 52-55
SCHPAGE EQU 56              ; the painting, column-major: pages 56-71
SCHCOLS EQU 6
COLBYTES EQU ROWS * 64
L2PAGE  EQU 72              ; Layer 2: banks 36-38
SPEC    EQU 240             ; Layer 2 indices of the Spectrum's 16 colours
OWNTILE EQU 0xEF            ; map tiles 0xEF (a bubble's lip) to 0xFF (the bubble): the school never uses them
LAYER_ORG EQU 0x2800        ; in the hook page, over ROM bytes the game never runs

        ORG LAYER_ORG
        INCLUDE "skool_layer.inc"

        INCLUDE "skool_hooks.inc"

        SAVEBIN "sd_layer.bin",LAYER_ORG,layer_end-LAYER_ORG
        SAVEBIN "sd_page.bin",HOOK_ORG,page_end-HOOK_ORG
        SAVEBIN "sd_setup.bin",0xD000,setup_end-0xD000

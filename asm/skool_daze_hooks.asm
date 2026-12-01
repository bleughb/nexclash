; Skool Daze (Microsphere, 1985, 48K) - characters as hardware sprites. Game addresses here; the hook body is
; asm/skool_hooks.inc (shared with the Skool engine's other profile, Back to Skool). Facts: games/skool_daze.md.

        DEVICE ZXSPECTRUMNEXT

LEFTCOL EQU 0x7F00          ; skool column shown at screen column 0
SCRATCH EQU 0x7F01          ; the composer's 8-byte cell scratch
FIN_ADJ EQU 26              ; R: 43 M1s of the original loop, 13 to the LD A,R, 4 after the LD R,A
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
HOOK_ORG EQU 0x386E
STORE_TAB EQU 25            ; frame table page (bank 12, second half)
STORE_FR EQU 26             ; first frame store page
SLOT3   EQU 11              ; the 48K page at 0x6000-0x7FFF

        INCLUDE "skool_hooks.inc"

        SAVEBIN "sd_page.bin",HOOK_ORG,page_end-HOOK_ORG
        SAVEBIN "sd_setup.bin",0xD000,setup_end-0xD000

; Laser Squad (Target Games, 1988, 128K): the figures as hardware sprites over the game's own unchanged tiles
; (games/laser_squad.md). Every game address is a SITE_* name (docs/sites/laser_squad.json); hardware values are HW_*.
;
; The game draws its 11 x 11 view as 16 x 16 tiles (the element lookup -> the tile drawer -> four cell copies and one
; attribute). Nothing it draws changes: each figure tile (tile index 100-164 or 180, paper black, no flash) drawn on a
; view cell (odd char row and column 1-21) also gets an opaque 4-bit sprite there (sprite k = 11 x view row + view
; column), its 16 x 16 graphic with ink pixels in the tile's ink and the rest black (the tile's paper). Any other tile
; hides the sprites of the view cells it covers; so does a character print into the view, and the screen clear hides
; every sprite. Hooks are stateless and live in the alt ROM image (the 48K ROM's free 0xFF block; the game keeps
; ROM 1 selected in every 7FFD write); R is left as the original's (the game takes random numbers from R): each hook
; reads R at a fixed point and sets it from that by a constant. The four view redraws run at 28 MHz and then wait on
; the video line until the original's time has passed (pace window), so the new view appears at once.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG  EQU 0x386E             ; not-address: free (0xFF) bytes of the 48K ROM in the alt ROM image
FIG_LO   EQU 100                ; not-address: the first figure tile index
FIG_HI   EQU 164                ; not-address: the last figure tile of the run
FIG_X    EQU 180                ; not-address: one more figure tile (pattern 65)
NCELL    EQU 121                ; not-address: view cells, one sprite each
NLINES   EQU 311                ; not-address: video lines a 128K frame
POLLS    EQU 0xFFFF             ; not-address: line polls before a wait gives up
RED_LINES EQU 1106              ; not-address: a view redraw's pad in video lines: the original takes 251794-253609 T (B1 replay), 1106 lines sit inside it

; R deltas (mod 128): the original's M1s minus the hook's, from the fixed R reading; measured by the verifier
D_TILE   EQU 116                 ; not-address
D_PRT    EQU 122                 ; not-address
D_BIG    EQU 122                 ; not-address
D_CLR    EQU 120                 ; not-address
D_RED    EQU 11                 ; not-address

; RFIX dlt: R = bit 7 of A, (A + d) in bits 6:0; A = the R reading. B lost, flags lost.
        MACRO RFIX dlt
        ld b,a
        add a,dlt
        xor b
        and 0x7F
        xor b
        ld r,a
        ENDM

        ORG ROM_ORG
; ---- tile hook: the tile drawer's LD L,A / LD H,0 (A = tile index) ------------------------------------------------
v_tile: push af
        push bc
        push de
        push hl
        ld a,r
        push af                 ; the R reading
        ld hl,9
        add hl,sp
        ld c,(hl)               ; C = tile index
        ld de,(SITE_LOCAL_VIEW_CELL)   ; E = char row, D = char column
        ld a,c
        cp FIG_X
        jr z,.fx
        sub FIG_LO
        jr c,.hide
        cp FIG_HI-FIG_LO+1
        jr nc,.hide
        jr .fig
.fx:    ld a,FIG_HI-FIG_LO+1    ; pattern 65
.fig:   ld c,a                  ; C = pattern
        ld a,e
        and d
        rrca
        jr nc,.hide             ; not on a view cell (even row or column)
        ld a,e
        cp 22
        jr nc,.hide
        ld a,d
        cp 22
        jr nc,.hide
        ld a,(SITE_LOCAL_TILE_ATTR)
        ld b,a
        and 0xB8
        jr nz,.hide             ; paper not black or flashing: the ULA keeps it
        call cellk              ; A = sprite k
        nextreg 0x34,a
        ld a,d
        add a,a
        add a,a
        add a,a
.neg_x: add a,32                ; x = 8 column + 32
        nextreg 0x35,a
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,32                ; y = 8 row + 32
        nextreg 0x36,a
        ld a,b
        and 0x47                ; ink and bright
        bit 6,a
        jr z,.nb
        xor 0x48                ; bright -> bit 3
.nb:    rlca
        rlca
        rlca
        rlca                    ; palette offset in bits 7:4
        nextreg 0x37,a
        ld a,c
        srl a
.neg_v: or 0xC0                 ; visible, 5-byte form, pattern bits 5:0
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit, pattern bit 6
        nextreg 0x39,a
        jr .out
.hide:  call hide4              ; the cells the tile covers
.out:   pop af
.neg_r: RFIX D_TILE
        pop hl
        pop de
        pop bc
        pop af
        ld l,a
        ld h,0                  ; the displaced loads
        jp SITE_PLOTTER_ENTRY + 3

; cellk: E = char row, D = char column (1-22) -> A = sprite k = 11 view row + view column. F lost.
cellk:  push hl
        ld a,e
        dec a
        srl a
        ld l,a                  ; view row
        add a,a
        add a,a
        add a,a
        add a,l
        add a,l
        add a,l
        ld l,a
        ld a,d
        dec a
        srl a
        add a,l
        pop hl
        ret

; hidecell: E = char row, D = char column: the view cell's sprite off when the cell is in the view (1-22). AF lost.
hidecell:
        ld a,e
        dec a
        cp 22
        ret nc
        ld a,d
        dec a
        cp 22
        ret nc
        call cellk
        nextreg 0x34,a
        xor a
.neg_c: nextreg 0x38,a
        ret

; hide4: the four char cells of a 16 x 16 tile at E (row), D (column). AF lost, D and E kept.
hide4:  call hidecell
        inc d
        call hidecell
        inc e
        call hidecell
        dec d
        call hidecell
        dec e
        ret

; ---- print hook: the 8 x 8 printer's PUSH HL / PUSH DE / PUSH AF ---------------------------------------------------
v_prt:  push hl
        push de
        push af                 ; the displaced pushes, as the original (the printer pops them)
        push bc
        ld a,r
        push af
        ld de,(SITE_LOCAL_VIEW_CELL)
        call hidecell
        pop af
        RFIX D_PRT
        pop bc
        jp SITE_LOCAL_CHAR_PRINT + 3    ; A, F, DE, HL are reloaded or popped by the printer before any use

; ---- big print hook: the 8 x 16 printer's PUSH HL / PUSH DE / PUSH BC ---------------------------------------------
v_big:  push hl
        push de
        push bc                 ; the displaced pushes
        push af
        ld a,r
        ld c,a                  ; C = the R reading (B and C are reloaded by the printer)
        ld de,(SITE_LOCAL_VIEW_CELL)
        call hidecell
        inc e
        call hidecell
        ld a,c
        RFIX D_BIG
        pop af
        jp SITE_LOCAL_BIG_PRINT + 3     ; PUSH AF / LD (..),A next; DE and HL are reloaded before any use

; ---- clear hook: the screen clear's XOR A / LD HL,0x5AFF ------------------------------------------------------------
v_clr:  push af
        push bc
        ld a,r
        push af
        ld b,NCELL
        xor a
hide_sprites:                   ; every view sprite off
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hide_sprites
        pop af
        RFIX D_CLR
        pop bc
        pop af                  ; A = the fill attribute (0 from 0x602C's XOR A, else the caller's)
        ld hl,HW_ATTR_END
        jp SITE_SCREEN_CLEAR + 3

; ---- redraw wrappers: the hooked routine run as a CALL at 28 MHz, then the pad ----------------------------------------
; WIN_IN: entry registers pushed, the caller's speed word, the start line; then the entry registers back (copies) for
; the routine. Stack after it: start line, speed, HL DE BC AF (entry), return.
        MACRO WIN_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call rline
        push hl                 ; the start line
        ld hl,11
        add hl,sp
        ld b,4
.cp:    ld d,(hl)
        dec hl
        ld e,(hl)
        dec hl
        push de
        djnz .cp
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; WIN_OUT: after the routine: its registers pushed, R read, the pad when the caller ran at 3.5 MHz, the speed back, R
; set, its registers moved over the frame, RET.
        MACRO WIN_OUT
        push af
        push bc
        push de
        push hl
        ld a,r
        push af                 ; stack: R, HLx DEx BCx AFx, start line, speed, HL DE BC AF, return
        ld hl,13
        add hl,sp
        ld a,(hl)
        or a
        jr nz,.fast             ; the caller was not at 3.5 MHz: no pad
        dec hl
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)               ; DE = the start line
        ld hl,RED_LINES
        call wait
.fast:  ld hl,13
        add hl,sp
        ld a,(hl)
        nextreg 0x07,a          ; the caller's speed back
        pop af
        RFIX D_RED
        ld hl,7
        add hl,sp
        ld d,h
        ld e,l
        ld hl,12
        add hl,de
        ex de,hl                ; HL = SP + 7 (the top of HLx..AFx), DE = SP + 19 (below the return)
        ld bc,8
        lddr
        ld hl,12
        add hl,sp
        ld sp,hl
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM

; rline: HL = the video line (NR 0x1E / 0x1F, read until the MSB holds still). AF, BC lost.
rline:  ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; wait: DE = the start line, HL = lines to pass: polls the video line until that many have passed since the start (one
; frame's wrap counted between polls), at most POLLS polls. AF, BC, DE, HL lost.
wait:   push hl                 ; target
        ld hl,POLLS
        push hl                 ; polls left
        ld hl,0
        push hl                 ; elapsed
.lp:    push de
        call rline
        pop de
        push hl
        or a
        sbc hl,de
        jr nc,.d
        ld de,NLINES
        add hl,de
.d:     pop de                  ; DE = this reading
        pop bc
        add hl,bc               ; elapsed
        pop bc
        dec bc                  ; polls left
        push bc
        push hl
        ld a,b
        or c
        jr z,.done
        ld b,h
        ld c,l
        ld hl,4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; target
        or a
        sbc hl,bc
        jr z,.done
        jr nc,.lp
.done:  pop hl
        pop hl
        pop hl
        ret

v_red:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_VIEW_REDRAW + 4
.ret:
neg_pad: WIN_OUT

v_row:  WIN_IN
        xor a
        ld (SITE_LOCAL_VIEW_FLAG),a     ; the displaced XOR A / LD (nn),A
        call SITE_LOCAL_ROW_REDRAW + 4
.ret:
        WIN_OUT

v_sc1:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_SCROLL_REDRAW1 + 4
.ret:
        WIN_OUT

v_sc2:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_SCROLL_REDRAW2 + 4
.ret:
        WIN_OUT
rom_end:
regblock:
        ASSERT rom_end + 20 <= 0x3D00

; ---- setup (the loader stub's bank at 0xD000): patterns, sprite palette, every sprite hidden, sprites on -------------
NPAT      EQU 66                ; not-address: figure patterns (tiles 100-164 and 180)
PAT_PAGE  EQU 26                ; not-address: the 8K page holding the patterns (nexclash/laser_squad.py PAT_PAGE)
SETUP_WIN EQU 0xA000            ; not-address: MMU slot 5, where the pattern page is mapped for the upload
        ORG 0xD000              ; not-address: the loader stub's own setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x55,PAT_PAGE
        ld hl,SETUP_WIN
        ld de,NPAT*128
        ld bc,0x5B
.p:     outi
        inc b
        dec de
        ld a,d
        or e
        jr nz,.p
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x4B,0          ; pattern value 0 transparent (the patterns use 1 = ink, 2 = paper only)
        nextreg 0x43,0x20       ; the first sprite palette, auto-increment
        ld hl,pal
        ld c,0
.c:     ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a          ; index 16 offset + 1
        ld a,(hl)
        inc hl
        nextreg 0x41,a          ; the ink
        xor a
        nextreg 0x41,a          ; index + 2: black, the paper
        inc c
        ld a,c
        cp 16
        jr nz,.c
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x15,0x01       ; sprites on, over the screen
        ret
pal:    db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF   ; ULA colours (offset = ink + 8 bright)
setup_end:

        SAVEBIN "laser_squad_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "laser_squad_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

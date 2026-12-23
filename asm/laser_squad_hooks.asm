; Laser Squad (Target Games, 1988, 128K): the figures as hardware sprites over the game's own tiles
; (games/laser_squad.md). Every game address is a SITE_* name (docs/sites/laser_squad.json); hardware values are HW_*.
;
; The game draws its 11 x 11 view as 16 x 16 tiles (the element lookup -> the tile drawer -> four cell copies and one
; attribute). Each of the seven scenarios has its own tiles, so the figure table, the sprite patterns and the first side's
; colour are filled in for the start state's scenario by nexclash/laser_squad.py (Scenario), from the game's own unit
; tables. A figure tile (figtab: the soldiers and droids in every pose, falling and lying) drawn on a view cell (odd char row and
; column 1-21, paper black, no flash) also gets a 4-bit sprite there (sprite k = 11 x view row + view column): its ink in
; one fixed colour, its closed-in paper and a 1-pixel outline black, the rest clear. The first side is dark white
; (PLAYER_ATTR), the other side keeps the colour the game gives it. The same tile on the screen under the sprite, and a
; figure tile drawn anywhere else (the armour screen, the dots of the aiming view), gets the first side's colour too, so
; a figure has one colour in every state; no pixel byte the game draws changes. Any other tile hides the sprites of the
; view cells it covers; so do a character print into the view and a spark of an explosion (the game XORs it over the
; tiles: with the sprite gone it shows over the figure's own tile, which looks the same); the screen clear hides every
; sprite. Hooks are
; stateless and live in the alt ROM image (the 48K ROM's free 0xFF block; the game keeps ROM 1 selected in every 7FFD
; write); R is left as the original's (the game takes random numbers from R): each hook reads R at a fixed point and sets
; it from that by a constant (bit 7 of R stays 0: the game has no LD R,A). The four view redraws wait on the video line
; with the old view still whole (the cursor stays in sight), run at 28 MHz at the end of the original's time and wait out
; the rest (pace window): the new view appears at once and the game goes on when it did.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG  EQU 0x386E             ; not-address: free (0xFF) bytes of the 48K ROM in the alt ROM image
GAME_ATTR EQU 0x46              ; not-address: the attribute the game gives the first side's figures (filled in per scenario)
PLAYER_ATTR EQU 0x07            ; not-address: the one they get here: dark white (filled in: scenario 1 keeps the game's)
NCELL    EQU 121                ; not-address: view cells, one sprite each
NLINES   EQU 311                ; not-address: video lines a 128K frame
POLLS    EQU 0xFFFF             ; not-address: line polls before a wait gives up
PRE_LINES EQU 1115             ; not-address: lines of the pad waited before the fast redraw (it takes about 175 lines)
RED_LINES EQU 1335             ; not-address: a view redraw's pad in video lines: the original's 251794-253609 T are 300400-310300 T
                                ; with the 128K's contended memory (code and screen both in bank 5), 1333 to 1347 lines on average

SPARK_WAIT EQU 78               ; not-address: 16 T each: the drawer's own time with contention, less what the hook takes

; R deltas (mod 128): the original's M1s minus the hook's, from the fixed R reading; measured by the verifier
D_TILE   EQU 115                  ; not-address: tile hook, the drawer goes on by itself
D_TILEP  EQU 112                  ; not-address: tile hook, the drawer called with the first side's colour
D_PRT    EQU 120                  ; not-address: 8 x 8 print outside the view
D_PRTV   EQU 120                  ; not-address: 8 x 8 print into the view's columns
D_BIG    EQU 118                  ; not-address
D_BIGV   EQU 118                  ; not-address
D_CLR    EQU 120                  ; not-address
D_SPARK  EQU 74                  ; not-address
D_RED    EQU 36                  ; not-address

; RFIX dlt: R = A + d in bits 6:0, bit 7 = 0; A = the R reading. A, F lost.
        MACRO RFIX dlt
        add a,dlt
        and 0x7F
        ld r,a
        ENDM

        ORG ROM_ORG
; ---- tile hook: the tile drawer's LD L,A / LD H,0 (A = tile index) ------------------------------------------------
v_tile: push af
        push bc
        push de
        push hl
        ld c,a
        ld a,r
        push af                 ; the R reading
        ld b,0
        ld hl,figtab
        add hl,bc
        ld de,(SITE_LOCAL_VIEW_CELL)   ; E = char row, D = char column
        ld a,(SITE_LOCAL_TILE_ATTR)
        ld b,a
        ld c,(hl)               ; C = pattern, 0x80 a figure's dot (no sprite), 0xFF no figure
        bit 7,c
        jr nz,.hide
        and 0xB8
        jr nz,.hide             ; paper not black or flashing: the screen keeps it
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
.game1: cp GAME_ATTR
        jr nz,.own
.colour: ld a,PLAYER_ATTR
.own:   and 0x47                ; ink and bright
        bit 6,a
        jr z,.nb
        xor 0x48                ; bright -> bit 3
.nb:    swapnib                 ; palette offset in bits 7:4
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
.hide:  ld a,e
        and d
        rrca
        jr nc,.four
        call hidecell           ; on a view cell: it covers that one
        inc c
        jr z,.game              ; no figure
        jr .out
.four:  call hide4              ; the cells the tile covers
        inc c
        jr z,.game              ; no figure
.out:   ld a,b
.game2: cp GAME_ATTR
        jr z,.first
.game:  pop af
.neg_r: RFIX D_TILE
        pop hl
        pop de
        pop bc
        pop af
        ld l,a
        ld h,0                  ; the displaced loads
        jp SITE_PLOTTER_ENTRY + 3
.first:
.screen: ld a,PLAYER_ATTR       ; the first side: the drawer puts its colour on the cells, the variable gets its value back
        ld (SITE_LOCAL_TILE_ATTR),a
        pop af
        RFIX D_TILEP
        pop hl
        pop de
        pop bc
        pop af
        ld l,a
        ld h,0
        call SITE_PLOTTER_ENTRY + 3
.game3: ld a,GAME_ATTR          ; the drawer ends with A = this variable
        ld (SITE_LOCAL_TILE_ATTR),a
        ret

; cellk: E = char row, D = char column (1-22) -> A = sprite k = 11 view row + view column. F lost.
cellk:  push de
        ld a,d
        dec a
        srl a                   ; view column
        dec e
        srl e                   ; view row
        ld d,11
        mul d,e
        add a,e
        pop de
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

; ---- print hook: the 8 x 8 printer's PUSH HL / PUSH DE / PUSH AF (most prints are in the side panel, columns 23-31) -----
v_prt:  push hl
        push de
        push af                 ; the displaced pushes, as the original (the printer pops them)
        ld a,(SITE_LOCAL_VIEW_CELL + 1)
        dec a
        cp 22
        jr c,.view
        ld a,r
        RFIX D_PRT
        jp SITE_LOCAL_CHAR_PRINT + 3    ; A, F, DE, HL are reloaded or popped by the printer before any use
.view:  ld a,r
        push af
        ld de,(SITE_LOCAL_VIEW_CELL)
        call hidecell
        pop af
        RFIX D_PRTV
        jp SITE_LOCAL_CHAR_PRINT + 3

; ---- big print hook: the 8 x 16 printer's PUSH HL / PUSH DE / PUSH BC ---------------------------------------------
v_big:  push hl
        push de
        push bc                 ; the displaced pushes
        push af
        ld a,(SITE_LOCAL_VIEW_CELL + 1)
        dec a
        cp 22
        jr c,.view
        ld a,r
        RFIX D_BIG
        pop af
        jp SITE_LOCAL_BIG_PRINT + 3     ; PUSH AF / LD (..),A next; DE and HL are reloaded before any use
.view:  ld a,r
        push af
        ld de,(SITE_LOCAL_VIEW_CELL)
        call hidecell
        inc e
        call hidecell
        pop af
        RFIX D_BIGV
        pop af
        jp SITE_LOCAL_BIG_PRINT + 3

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

; ---- spark hook: the explosion's 5-pixel cross drawer's LD HL,(x); it draws and clears by XOR in the box of 3 x 3 pixels
; from (local.plot.point: y, x) + 8. The view cells round it lose their sprites and the drawer runs, both at 28 MHz; then
; a fixed wait at the caller's speed: an explosion takes the original's time. A, F, B, DE, HL are loaded by the drawer.
v_spark: push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        pop bc
        push af                 ; the caller's speed
        nextreg 0x07,3
        ld a,r
        push af                 ; the R reading
        ld de,(SITE_LOCAL_PLOT_POINT)     ; E = y, D = x in the view
        ld a,e
        call .char
        ld e,a
        ld a,d
        call .char
        ld d,a
.neg_s: call hide4
        pop af
        RFIX D_SPARK
        ld hl,SITE_LOCAL_PLOT_POINT + 1
        call SITE_LOCAL_SPARK + 3
        ex (sp),hl              ; H = the speed; the drawer's HL kept
        push af
        ld a,h
        nextreg 0x07,a
        ld a,SPARK_WAIT
.w:     dec a
        jr nz,.w
        pop af
        pop hl
        ret
.char:  rrca                    ; pixel in the view -> char row or column
        rrca
        rrca
        and 31
        inc a
        ret

; tile index (0-184: tile 184 ends at 0xFFFF) -> sprite pattern number, 0x80 a figure's mark in the aiming view (its
; colour only), 0xFF any other tile; filled in per scenario
figtab: BLOCK 185,0xFF

; ---- redraw wrappers: the hooked routine run as a CALL at 28 MHz, then the pad ----------------------------------------
; WIN_IN: entry registers pushed, the caller's speed word, the wait before, the line it ended at; then the entry registers back (copies) for
; the routine. Stack after it: start line, speed, HL DE BC AF (entry), return.
        MACRO WIN_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call before
        push hl                 ; the line the wait after counts from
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
        ld hl,RED_LINES-PRE_LINES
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

; before: the wait before the redraw when the caller ran at 3.5 MHz (its speed word lies under the return address), then
; HL = the video line. R as at the call: the polls differ in number. AF, BC, DE lost.
before: ld a,r
        push af
        ld hl,5
        add hl,sp
        ld a,(hl)
        or a
        jr nz,.no
        call rline
        ex de,hl
        ld hl,PRE_LINES
        call wait
.no:    call rline
        pop af
        ld r,a
        ret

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
        jp win_out

v_row:  WIN_IN
        xor a
        ld (SITE_LOCAL_VIEW_FLAG),a     ; the displaced XOR A / LD (nn),A
        call SITE_LOCAL_ROW_REDRAW + 4
        jp win_out

v_sc1:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_SCROLL_REDRAW1 + 4
        jp win_out

v_sc2:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_SCROLL_REDRAW2 + 4
        jp win_out              ; the same count of instructions as the other three (R)

win_out:
neg_pad: WIN_OUT
rom_end:
regblock:
        ASSERT rom_end + 20 <= 0x3D00

; ---- setup (the loader stub's bank at 0xD000): patterns, sprite palette, every sprite hidden, sprites on -------------
PAT_PAGE  EQU 26                ; not-address: the first of two 8K pages with the 128 patterns (nexclash/laser_squad.py PAT_PAGE)
SETUP_WIN EQU 0xA000            ; not-address: MMU slot 5, where the pattern page is mapped for the upload
        ORG 0xD000              ; not-address: the loader stub's own setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PAT_PAGE
.pg:    nextreg 0x55,a
        ld hl,SETUP_WIN
        ld bc,0x5B              ; not-address: B = 0 (256 bytes a turn), the pattern port
        ld e,32
.p:     otir
        dec e
        jr nz,.p
        inc a
        cp PAT_PAGE + 2
        jr nz,.pg
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x4B,0          ; pattern value 0 transparent (1 = ink, 2 = black inside, 3 = outline, 4-15 for paint)
        nextreg 0x43,0x20       ; the first sprite palette, auto-increment
        ld hl,pal
        ld c,16
        nextreg 0x40,0
.c:     xor a
        nextreg 0x41,a          ; value 0: clear
        ld a,(hl)
        inc hl
        nextreg 0x41,a          ; the ink
        xor a
        nextreg 0x41,a          ; black inside
        nextreg 0x41,a          ; the outline
        ld de,paints
        ld b,12
.t:     ld a,(de)
        inc de
        nextreg 0x41,a
        djnz .t
        dec c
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
paints: db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF   ; values 4-15 of every colour, for a painted map
setup_end:

        SAVEBIN "laser_squad_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "laser_squad_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

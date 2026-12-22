; Rebelstar - 1 Player (Firebird, 1986, 48K): the units as hardware sprites over the game's own unchanged tiles
; (games/rebelstar.md). Every game address is a SITE_* name (docs/sites/rebelstar.json); hardware values are HW_*.
;
; The game draws the 11 x 11 view as 16 x 16 tiles (the tile lookup -> the tile drawer -> four char prints). Nothing
; it draws changes: each unit tile (element id 200-254, a graphic of the unit range, paper 0, no flash) also gets an
; opaque 4-bit sprite at its view cell (sprite k = 11 x row + column), its 16 x 16 graphic with ink pixels in the
; tile's ink and the rest in black (the tile's paper). Any other tile at a cell hides that cell's sprite; so does a char
; print into the view from any other caller (menus, unit screens, messages) and the screen clear (every sprite).
; Hooks are stateless and live in the alt ROM image (the 48K ROM's free 0xFF block); R is left as the original's (the
; game takes random numbers from R): each hook reads R at a fixed point and sets it from that by a constant.
; The view redraws run at 28 MHz and then wait on the video line until the original's time has passed (pace window).
; The NXC option "Faster computer turns" (off by default) adds three hooks in its own build only: the pause returns at
; once while the computer-turn flag is set (R advanced as the original's), the computer's turn runs at 28 MHz and the
; beeper sound inside it at 3.5 MHz.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG  EQU 0x386E             ; not-address: free (0xFF) bytes of the 48K ROM in the alt ROM image
G0       EQU SITE_GFX_TABLE     ; the first unit graphic
NPAT     EQU 49                 ; not-address: graphics of the unit range (patterns 0-48)
NCELL    EQU 121                ; not-address: view cells, one sprite each
UNIT_LO  EQU 200                ; not-address: the first unit element id
UNIT_X   EQU 255                ; not-address: element id 255 is no unit
NLINES   EQU 312                ; not-address: video lines a 48K frame
PAUSE_N  EQU 255                ; not-address: the pause's LD B operand
RED_LINES  EQU 1653            ; not-address: the row-order redraw's pad in video lines: with the wrapper's own ~450 T it ends within 14 T of the original's 370,735 T (B2)
RED_LINES2 EQU 1661            ; not-address: the column-order redraw's
POLLS    EQU 0xFFFF             ; not-address: line polls before a wait gives up (no line counter)
TILE_RET EQU SITE_LOCAL_TILE_LOOKUP + 24    ; the tile lookup's return point after its drawer CALL
DR0      EQU SITE_PLOTTER_ENTRY + 17         ; the tile drawer's four char-print return points
DR1      EQU SITE_PLOTTER_ENTRY + 26
DR2      EQU SITE_PLOTTER_ENTRY + 36
DR3      EQU SITE_PLOTTER_ENTRY + 45
        ASSERT (DR0 >> 8) == (DR3 >> 8)

; R deltas (mod 128): the original's M1s minus the hook's, from the fixed R reading; measured by the verifier
D_ID     EQU 116                ; not-address
D_CHR    EQU 124                ; not-address
D_CLR    EQU 120                ; not-address
D_RED    EQU 9                  ; not-address (from the R reading after the routine)
D_PSLOW  EQU 119                ; not-address
D_PFAST  EQU 120                ; not-address
D_AI     EQU 9                  ; not-address
D_SND    EQU 5                  ; not-address

; RFIX dlt: R = bit 7 of A, (A + d) in bits 6:0; A = the R reading. B lost, flags lost.
        MACRO RFIX dlt
        ld b,a
        add a,dlt
        xor b
        and 0x7F
        xor b
        ld r,a
        ENDM

; RFIXD dlt: RFIX with D in place of B (the char hook keeps B and C). D lost, flags lost.
        MACRO RFIXD dlt
        ld d,a
        add a,dlt
        xor d
        and 0x7F
        xor d
        ld r,a
        ENDM


; WIN_TICK (in the unit hook, after its 5 pushes): called by a redraw's tile CALL (return RC1 / RC2 at SP+10, the redraw
; wrapper's return at SP+16), add the lines passed since the wrapper's last reading to its count. A..L lost.
RC1      EQU SITE_LOCAL_VIEW_REDRAW + 38     ; the row-order redraw's return point after its tile-lookup CALL
RC2      EQU SITE_LOCAL_COL_REDRAW + 41    ; the column-order redraw's
        ASSERT (RC1 >> 8) == (RC2 >> 8)
        MACRO WIN_TICK
        ld hl,10
        add hl,sp
        ld a,(hl)
        inc hl
        cp low RC1
        jr z,.t1
        cp low RC2
        jr nz,.tx
.t1:    ld a,(hl)
        cp high RC1
        jr nz,.tx
        ld de,5
        add hl,de               ; HL = SP + 16
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl                  ; DE = the return under the redraw, HL = SP + 18 (passed)
        push hl
        ld hl,v_red.ret
        or a
        sbc hl,de
        jr z,.t2
        ld hl,v_red2.ret
        or a
        sbc hl,de
.t2:    pop hl
        jr nz,.tx
        push hl
        call rline              ; HL = this line
        ex de,hl
        pop hl
        push hl
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = the last line read
        ld (hl),d
        dec hl
        ld (hl),e               ; this reading is the last now
        ex de,hl
        or a
        sbc hl,bc
        jr nc,.t3
        ld bc,NLINES
        add hl,bc
.t3:    ex de,hl                ; DE = lines passed since
        pop hl
        ld a,(hl)
        add a,e
        ld (hl),a
        inc hl
        ld a,(hl)
        adc a,d
        ld (hl),a
.tx:
        ENDM

        ORG ROM_ORG
; ---- unit hook: the tile lookup's LD D,0 / LD E,A (A = element id) -------------------------------------------------
v_id:   push af
        push bc
        push de
        push hl
        ld a,r
        push af                 ; the R reading
        WIN_TICK
        ld hl,9
        add hl,sp
        ld c,(hl)               ; C = id
        ld hl,(SITE_LOCAL_VIEW_CELL)
        ld a,l
        cp 11
        jr nc,.out              ; not a view cell: nothing to do
        ld a,h
        cp 11
        jr nc,.out
        call cellk              ; A = sprite k, D = row, E = column
        nextreg 0x34,a
        ld a,c
        cp UNIT_LO
        jr c,.hide
        cp UNIT_X
        jr z,.hide
        push de
        ld e,a
        ld d,0
        ld hl,(SITE_LOCAL_TILE_TABLE)
        add hl,de
        add hl,de
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)               ; C = attribute
        ex de,hl                ; HL = graphic
        pop de
        ld a,c
        and 0xB8
        jr nz,.hide             ; paper not black or flashing: the ULA keeps it
        ld a,l
        sub low G0
        ld l,a
        ld a,h
        sbc a,high G0
        ld h,a                  ; HL = graphic - G0
        jr c,.hide
        ld a,l
        and 31
        jr nz,.hide
        add hl,hl
        add hl,hl
        add hl,hl               ; H = pattern number
        ld a,h
        cp NPAT
        jr nc,.hide
        ld b,a                  ; B = pattern
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
.neg_x: add a,40                ; x = 16 column + 8 + 32
        nextreg 0x35,a
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        add a,40                ; y = 16 row + 8 + 32
        nextreg 0x36,a
        ld a,c
        and 0x47                ; ink and bright
        bit 6,a
        jr z,.nb
        xor 0x48                ; bright -> bit 3
.nb:    rlca
        rlca
        rlca
        rlca                    ; palette offset in bits 7:4
        nextreg 0x37,a
        ld a,b
        srl a
.neg_v: or 0xC0                 ; visible, 5-byte form, pattern bits 5:0
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit, pattern bit 6
        nextreg 0x39,a
        jr .out
.hide:  xor a
        nextreg 0x38,a
.out:   pop af
.neg_r: RFIX D_ID
        pop hl
        pop de
        pop bc
        pop af
        ld d,0
        ld e,a                  ; the displaced loads
        jp SITE_LOCAL_TILE_LOOKUP + 3

; cellk: H = column, L = row (both < 11) -> A = 11 row + column, D = row, E = column. F lost.
cellk:  ld d,l
        ld e,h
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,l
        add a,l
        add a,l
        add a,h
        ret

; ---- char hook: the char printer's PUSH HL / PUSH DE / PUSH AF ----------------------------------------------------
; The hook keeps no register of its own (B and C are never touched): it reads R, tests the cell, sets R, then runs the
; printer's own next instructions (+3 to +0x16: LD DE,(cell) / LD A,D / LD D,0 / LD HL,row table / ADD HL,DE x2 / LD E,(HL)
; / INC HL / LD D,(HL) / LD L,A / LD H,0 / ADD HL,DE / POP AF), which reload DE, A and HL and take A and F back from the
; pushed copy, and goes on at +0x17: every register there is the original's. A print outside the view (the panel's text,
; most prints) costs the cell test and the R fix only.
v_chr:  push hl
        push de
        push af                 ; the displaced pushes, as the original (the printer pops them)
        ld a,r
        ld e,a                  ; E = the R reading
        ld hl,(SITE_LOCAL_CHAR_CELL)   ; L = char row, H = char column
        ld a,h
        dec a
        cp 22
        jr nc,.out              ; not a view column: nothing to do
        ld a,l
        dec a
        cp 22
        jr nc,.out              ; not a view row
        ld hl,7
        add hl,sp               ; the printer's return, high byte (stack: AF DE HL, return, the caller's return)
        ld a,(hl)
        cp high DR0
        jr nz,.cell
        dec hl
        ld a,(hl)
        cp low DR0
        jr z,.dr
        cp low DR1
        jr z,.dr
        cp low DR2
        jr z,.dr
        cp low DR3
        jr nz,.cell
.dr:    inc hl
        inc hl
        inc hl                  ; the tile drawer's return, high byte
        ld a,(hl)
        cp high TILE_RET
        jr nz,.cell
        dec hl
        ld a,(hl)
        cp low TILE_RET
        jr z,.out               ; a tile of the tile lookup: its hook has shown or hidden the cell
.cell:  ld hl,(SITE_LOCAL_CHAR_CELL)
        ld a,l
        dec a
        srl a
        ld l,a                  ; L = view row
        ld a,h
        dec a
        srl a                   ; A = view column
        ld h,a
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,l
        add a,l
        add a,l
        add a,h                 ; A = sprite k = 11 row + column
        nextreg 0x34,a
        xor a
.neg_c: nextreg 0x38,a          ; that cell's sprite hidden
.out:   ld a,e
        RFIXD D_CHR
        ld de,(SITE_LOCAL_CHAR_CELL)   ; the printer's +3 to +0x16, as the original runs them
        ld a,d
        ld d,0
        ld hl,SITE_LOCAL_CHAR_ROWS
        add hl,de
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld l,a
        ld h,0
        add hl,de
        pop af
        jp SITE_LOCAL_CHAR_PRINT + 0x17

; ---- clear hook: the screen clear's LD HL,0x4000 ------------------------------------------------------------------
v_clr:  push af
        push bc
        ld a,r
        push af
        ld b,NCELL
        xor a
hide_sprites:                   ; every view sprite off (the screen clear that starts each full-screen window)
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hide_sprites
        pop af
        RFIX D_CLR
        pop bc
        pop af
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR + 3

; ---- wrappers: the hooked routine run as a CALL between a set-up and an end ------------------------------------------
; WIN_IN: entry registers pushed, the speed word, the start line, the lines passed (0); then the entry registers back
; (copies) for the routine. Stack after it: passed, last line, speed, HL DE BC AF (entry), return. The redraw takes more
; than a frame even at 28 MHz with the hooks inside it: the unit hook, called by the redraw 121 times, adds the lines
; passed since the last reading (WIN_TICK), so the wait counts every frame.
        MACRO WIN_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call rline
        push hl                 ; the last line read
        ld hl,0
        push hl                 ; the lines passed up to it (the unit hook adds them inside a redraw)
        ld hl,13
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

; WIN_OUT dlt, pd, ln: after the routine: its registers pushed, R read, [the pad: pd = 1, ln lines], the speed back, R set, its registers moved over
; the frame, RET. pd = 1: wait out the original's time when the caller ran at 3.5 MHz.
        MACRO WIN_OUT dlt, pd, ln
        push af
        push bc
        push de
        push hl
        ld a,r
        push af                 ; stack: R, HLx DEx BCx AFx, passed, last line, speed, HL DE BC AF, return
        IF pd
        ld hl,15
        add hl,sp
        ld a,(hl)
        or a
        jr nz,.fast             ; the caller was not at 3.5 MHz: no pad
        dec hl
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)               ; DE = the last line read
        dec hl
        ld b,(hl)
        dec hl
        ld c,(hl)               ; BC = the lines passed up to it
        ld hl,ln
        or a
        sbc hl,bc
        jr c,.fast
        jr z,.fast              ; the original's time already passed
        call wait
.fast:
        ENDIF
        ld hl,15
        add hl,sp
        ld a,(hl)
        nextreg 0x07,a          ; the caller's speed back
        pop af
        RFIX dlt
        ld hl,7
        add hl,sp
        ld d,h
        ld e,l
        ld hl,14
        add hl,de
        ex de,hl                ; HL = SP + 7 (the top of HLx..AFx), DE = SP + 21 (below the return)
        ld bc,8
        lddr
        ld hl,14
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

; wait: DE = the start line, HL = lines to pass (at 3.5 MHz): polls the video line until that many have passed (one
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

; ---- redraw hooks: LD DE,(view origin) of each redraw -----------------------------------------------------------------
v_red:  WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_VIEW_REDRAW + 4
.ret:
neg_pad: WIN_OUT D_RED, 1, RED_LINES

v_red2: WIN_IN
        ld de,(SITE_LOCAL_VIEW_ORIGIN)
        call SITE_LOCAL_COL_REDRAW + 4
.ret:
        WIN_OUT D_RED, 1, RED_LINES2

; ---- the option build's hooks (Faster computer turns) ------------------------------------------------------------------
; pause: PUSH BC / LD B,255
v_pause: push bc
        push af
        ld a,(SITE_LOCAL_TURN_FLAG)
        or a
.neg_f: jr nz,.fast
        ld a,r
        RFIX D_PSLOW
        pop af
        ld b,PAUSE_N
        jp SITE_LOCAL_PAUSE + 3
.fast:  ld a,r
.neg_r: RFIX D_PFAST
        pop af
        pop bc
        ret

; the computer's turn: LD HL,map start, at 28 MHz
v_ai:   WIN_IN
        ld hl,SITE_LOCAL_MAP_START
        call SITE_LOCAL_AI_ENTRY + 3
        WIN_OUT D_AI, 0, 0

; the sound player: CALL the copy, the rest at 3.5 MHz
v_snd:  WIN_IN
        push af
        nextreg 0x07,0          ; speed: inside the hook: the beeper's pitch is a counted delay, timed at 3.5 MHz
        pop af
        call SITE_LOCAL_SOUND_COPY
        call SITE_SOUND_PLAY + 3
        WIN_OUT D_SND, 0, 0
rom_end:
regblock:
        ASSERT rom_end + 20 <= 0x3D00

; ---- setup (the loader stub's bank at 0xD000): patterns, sprite palette, every sprite hidden, sprites on -------------
PAT_PAGE  EQU 26                ; not-address: the 8K page holding the patterns (nexclash/rebelstar.py PAT_PAGE)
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

        SAVEBIN "rebelstar_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "rebelstar_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

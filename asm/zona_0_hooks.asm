; Zona 0 (Topo Soft 1991, 128K): the car, the enemies, the blasts and the orb as hardware sprites over the bare field.
; Engine nexclash/zona_0.py, facts games/zona_0.md; every game address is a SITE_* name (docs/sites/zona_0.json).
; The game draws the field and then each figure into a back buffer; its interrupt routine copies the buffer to the screen. Here the one
; figure drawer notes the picture and its place instead and gives the drawing's time and R back. The copy takes more than a frame and
; runs behind the beam: the frame it starts in still shows the old picture, the next one the new. So the sprites change in the middle
; of the copy, when the beam has left the play area. What they take there comes off the game's own wait before the copy.
; All code and tables: free bytes of the 48K ROM (the build's alternate ROM), so an interrupt inside a hook meets the game's memory as it
; is and R only grows by its fetches; variables: zeros behind the game's map. No hook holds interrupts off.
; R: interrupts off: only the copy uses HLIB_R_IN, inside the game's own DI; the other hooks add to R, which keeps an interrupt's fetches.
        DEVICE ZXSPECTRUMNEXT
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
ROM_TOP EQU 0x3CEC                              ; not-address: their end less the start-up's registers
CODE_ORG EQU SITE_SCRATCH_AREA                  ; the variables
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
PG_PAT  EQU 26                                  ; not-address: 8K page of the patterns (two)
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
MOST    EQU 16                                  ; not-address: notes the list holds (5 enemies, 6 blasts, player, orb = 13)
NPIC    EQU 44                                  ; not-address: the game's picture numbers
READY   EQU NPIC                                ; not-address: our numbers of the two boxes
DONE    EQU NPIC + 1                            ; not-address
LINES   EQU 144                                 ; not-address: the play area
HALF    EQU 72                                  ; not-address: lines of the copy before the sprites change
BOXY    EQU 96                                  ; not-address: the boxes' first line
        INCLUDE "lib/hlib_speed.asm"
HLIB_V_R EQU v_r
; fetches: the original's less the hook's (measured by the verify)
D_DRAW  EQU 0                                   ; not-address: R, all ways through t_draw
D_CUT   EQU 5                                   ; not-address: R, the bottom edge's way
D_TOP   EQU 14                                  ; not-address: R, the top edge's way
D_NONE  EQU 88                                  ; not-address: R, under the play area
D_COPY  EQU 83                                  ; not-address: R, the copy with the tune
D_BEEP  EQU 22                                  ; not-address: R, the copy with the beeper's sounds
D_OFF   EQU 109                                 ; not-address: R
D_BOXR  EQU 55                                  ; not-address: R, READY
D_BOXD  EQU 21                                  ; not-address: R, OK
; the sprites' time taken off the wait, in turns of 21 T
W_FIX   EQU 35                                  ; not-address: turns
W_MAP   EQU 212                                 ; not-address: turns, the trails' map with no trail in it
W_HALF  EQU 1470                                ; not-address: turns the second half saves at 28 MHz
; the light trails: a tilemap over the screen that holds the trails' own dots alone
PG_TRAIL EQU 14                                 ; not-address: bank 7's first page, where the Next can show a tilemap from
MAPS    EQU 0x0000                              ; not-address: two maps of 19 rows, 80 bytes a row
MAP_2   EQU 0x0600                              ; not-address
DEFS    EQU 0x0C00                              ; not-address: tile 2n and 2n+1 = the game's picture n
TRAIL_ORG EQU 0x1880                            ; not-address: behind picture 0x31
TILES   EQU 0x32                                ; not-address: pictures a trail can have
ROWS    EQU 19                                  ; not-address
COLS    EQU 15                                  ; not-address
FIRST   EQU 2                                   ; not-address: cells 0 and 1 are the floor

; =============================== everything, in the alt ROM image ===============================
        ORG ROM_ORG
; ---- the figure drawer: A = picture (bit 7 mirrored), D = line, E = place ------------------------------------------------------
t_draw: ld b,a
        ld a,(v_n)
        cp MOST
        jr nc,dr_full
        push de
        ld e,a
        inc a
        ld (v_n),a
        ld a,e
        add a,a
        add a,e
        ld e,a
        ld d,0
        ld hl,v_notes
        add hl,de
        pop de
        ld (hl),b
        inc hl
neg_note: ld (hl),e
        inc hl
        ld (hl),d
dr_full: ld a,b
        add a,a                                 ; the mirror bit goes
        ld l,a
        ld h,0
        add hl,hl                               ; HL = 4 * picture
        push hl
        ld de,t_rows + 3
        add hl,de
        ld a,(hl)
        and 0x0F                                ; its sprites
        ld hl,v_ns
        add a,(hl)
        ld (hl),a
        pop hl
        ld de,SITE_LOCAL_PICTURES_TABLE
        add hl,de
        ld c,(hl)                               ; C = lines
        inc hl
        ld a,(hl)                               ; bytes wide
        rl b
        adc a,a                                 ; 2 * wide + mirrored
        add a,a
        add a,a
        add a,a                                 ; its class: eight bytes from wide = 2 on
        ld l,a
        ld h,0
        ld de,t_class - 32
        add hl,de                               ; HL = the class
        ld a,(v_n)                              ; D = the line again, from the note
        ld e,a
        add a,a
        add a,e
        ld e,a
        ld d,0
        push hl
        ld hl,v_notes - 1
        add hl,de
        ld d,(hl)
        pop hl
        ld a,d
        add a,c
        jr c,dr_over
        ld a,d
        cp LINES
        jr nc,dr_under
        ld a,LINES
        sub d
        dec a                                   ; lines left less one
        cp c
        jr c,dr_cut
        ld b,c                                  ; all lines
        ld c,D_DRAW
        jr dr_time
dr_cut: inc a
        ld b,a
        ld c,D_CUT
        jr dr_time
dr_over: jr z,dr_above
        ld b,a                                  ; the lines below the top edge
        push hl
        ld de,6
        add hl,de
        ld a,(hl)
        add a,D_TOP
        ld c,a
        pop hl
        jr dr_time
dr_under: ld a,D_NONE
        jr dr_r
dr_above: ld de,7
        add hl,de
        ld a,(hl)
        jr dr_r
; B = lines, C = R of the way, HL = class: T a line, T fixed, R a line, R fixed
dr_time: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        add a,c
        ld c,l
        pop hl
        pop de
.m:     add hl,de
        add a,c
        djnz .m                                 ; HL = T to wait, A = R to add
        bit 7,h
        jr z,.k
        ld hl,0                                 ; a line or two: the hook itself took longer
        sub 2                                   ; not-address: this way's fetches
.k:
        ld de,-30                               ; a turn below: 30 T, 3 fetches
neg_wait:
.w:     sub 3
        add hl,de
        jr c,.w
; R + A, bit 7 kept: an interrupt's fetches stay in R
dr_r:   ld c,a
        ld a,r
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
        ld r,a
        ret

; ---- the wait before the copy (interrupts are off): BC = its turns ------------------------------------------------------------
t_delay: push af
        ld a,r
        ld (v_r),a
        call to_trail                           ; BC = the turns left, HL and DE as the game has them
        pop af
        ret

; the trails' page in slot 0 for a call: only inside the game's own DI (a write to 0x7FFD puts the ROM back)
to_trail:
        nextreg 0x50,PG_TRAIL
        call trail
        nextreg 0x50,0xFF
        ret

; ---- behind each half of the copy: SP is in the game's table of lines -----------------------------------------------------------
t_half: ld (v_sp),sp
        ld sp,(SITE_LOCAL_COPY_SP)
        push hl
        push bc
        push de
        ld a,(v_half)                           ; 3 from the wait on: 2 the first half, 1 the second
        dec a
        ld (v_half),a
        rra
        jr c,hf_end
        HLIB_SPEED_IN_ABC v_speed
neg_show: call show
        HLIB_SPEED_OUT_A v_speed
neg_trail: call to_trail                        ; the trails with them
        pop de
        pop bc
        pop hl
        ld sp,(v_sp)
        ld a,LINES - HALF
        jp SITE_LOCAL_COPY_LOOP
hf_end: call to_trail                           ; what the wait could not give back
        ld a,(SITE_LOCAL_VAR_BEEPER)
        or a
        ld b,D_COPY
        jr z,.r
        ld b,D_BEEP
.r:     ld a,(v_r)
        ld c,a
        add a,b
        xor c
        and 0x7F
        xor c
        ld r,a
        pop de
        pop bc
        pop hl
        ld a,1
        dec a                                   ; A and the flags as the loop leaves them
        jp SITE_LOCAL_COPY_REST

; ---- the noted figures as sprites, in the order the game drew them: later in front ----------------------------------------------
show:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_n)
        or a
        jr z,sh_rest
        ld b,a
        ld hl,v_notes
.n:     push bc
        ld c,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call figure
        pop hl
        pop bc
        djnz .n
sh_rest: ld a,(v_ns)                            ; the places behind them go dark
        ld e,a
        ld a,(v_was)
        sub e
        jr c,sh_x
        jr z,sh_x
        ld b,a
        xor a
        ld c,0x57                               ; not-address: the sprite attribute port
neg_off:
.o:     DUP 4
        out (c),a
        EDUP
        djnz .o
sh_x:   ld a,e
        ld (v_was),a
        xor a
neg_n:  ld (v_n),a
        ld (v_ns),a
neg_on: nextreg 0x15,0x01
        ret

; C = picture (bit 7 mirrored), E = place, D = line -> its sprites from the chosen place on
figure: ld a,d
        add a,31                                ; not-address: 32 lines of border, less the pictures' own margin
        ld (v_y),a
        ld a,c
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        push hl
        ld a,e
        and 0xF8
        ld e,a                                  ; the game's places are eight dots apart
        bit 7,c
        jr nz,.mir
        add a,39                                ; not-address: x = place + 8, less the margin, 32 of border
        ld l,a
        ld a,0
        adc a,a
        ld h,a
        ld a,e
        cp 0xE8                                 ; from here on the buffer's row runs into the next: left edge, a line down
        jr c,.at
        inc h
        ld a,(v_y)
        inc a
        ld (v_y),a
        jr .at
.mir:   ld bc,SITE_LOCAL_PICTURES_TABLE + 1
        add hl,bc
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        add a,e                                 ; eight bits: past the edge it comes in on the left
        add a,33                                ; not-address: x = place + 16 and the width, less a sprite and the margins, 32 of border
        ld l,a
        ld a,0
        adc a,a
        ld h,a
        ld a,8                                  ; mirror x
        jr .pal
.at:    xor a
.pal:   ld (v_mir),a
        ld b,a
        ex (sp),hl                              ; HL = 4 * picture, the x on the stack
        ld de,t_rows
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = its list
        inc hl
        ld a,(hl)
        ld (v_pat),a
        inc hl
        ld a,(hl)
        ld c,a
        and 0xF0
        or b
        ld (v_a2),a
        ld a,c
        and 0x0F
        pop hl                                  ; HL = x
        ret z
        ld b,a
.s:     push hl
        ld a,(v_mir)
        or a
        ld a,(de)
        jr z,.r
        neg
        jr z,.r
        dec h                                   ; HL - A
.r:     add a,l
        ld l,a
        jr nc,.c
        inc h
.c:     inc de
        ld c,0x57                               ; not-address: the sprite attribute port
        out (c),l
        ld a,(de)
        inc de
        add a,a                                 ; bit 7: the pattern of the sprite before once more
        ld l,a
        jr nc,.new
        ld a,(v_pat)
        dec a
        ld (v_pat),a
.new:   srl l
        ld a,(v_y)
        add a,l
        out (c),a
        ld a,h
        and 1
        ld hl,v_a2
        or (hl)
        out (c),a
        ld hl,v_pat
        ld a,(hl)
        inc (hl)
        srl a
        ld l,a
        ld a,0x01
        rra
        rra                                     ; half in bit 6, four bits a dot in bit 7
        ld h,a
        ld a,l
        or 0xC0                                 ; on show, five bytes
        out (c),a
        out (c),h
        pop hl
        djnz .s
        ret

; ---- a box printed over figures: the same box as sprites in front of them --------------------------------------------------------
t_box:  push ix
        call SITE_LOCAL_BOX_PRINT
        pop de
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(v_was)
        out (c),a
        ld a,e
        cp low SITE_LOCAL_TEXT_READY
        ld a,D_BOXR
        ld bc,8 * 256 + READY
        ld de,BOXY * 256 + 88                   ; column 12
        jr z,.b
        ld a,D_BOXD
        ld bc,6 * 256 + DONE
        ld e,96                                 ; column 13
.b:     push af
        ld a,(v_was)
        add a,b
        ld (v_was),a
neg_box: call figure
        pop af
        jp dr_r

; ---- the colour clear: sprites off ------------------------------------------------------------------------------------------------
t_off:  push af
        push bc
neg_hide: nextreg 0x15,0x00
neg_dark: nextreg 0x6B,0x00                     ; and the trails
        xor a
        ld (v_n),a
        ld (v_ns),a
        ld a,D_OFF
        call dr_r
        pop bc
        pop af
        ld hl,SITE_LOCAL_ATTRS
        ret

; ---- tables, stored by the build -------------------------------------------------------------------------------------------------
t_class: ds 8 * 8                               ; by 2 * bytes wide + mirrored: T a line, T fixed, R a line, R fixed, R of the top edge, R over it
t_rows: ds 4 * (NPIC + 2)                       ; by picture: list, first pattern, colours and sprites
t_list: ds 2 * 133                              ; not-address: x, y of each sprite in its picture
rom_end:
        ASSERT rom_end <= ROM_TOP

; =============================== the variables, zeros at the start ===============================
        ORG CODE_ORG
code:
v_n:    db 0                                    ; figures noted since the last copy
v_ns:   db 0                                    ; their sprites
v_was:  db 0                                    ; sprites on show
v_half: db 0
v_r:    ds 3
v_speed: db 0
v_sp:   dw 0
v_y:    db 0
v_a2:   db 0
v_pat:  db 0
v_mir:  db 0
v_notes: ds 3 * MOST                            ; picture, place, line
code_end:
        ASSERT code_end - CODE_ORG <= 132       ; not-address: the zeros there

; =============================== the light trails, in their own page ===============================
; A cell of the game's map: 0, 1 floor; else bits 7-5 the vehicle that laid it (0 the player, 1-5 the rivals; from 0xC0 on the arena),
; bits 4-0 the piece; the table at 0x5B00 gives its picture now. The arena's own low walls stand as vehicle 5, but for the zone with five
; rivals, which has none of them.
        ORG TRAIL_ORG
trail:  ld a,(v_half)
        or a
        jp z,tr_map
        rra
        jp nc,tr_show
        ; the second half is over
        ld a,(v_half)
        dec a
        ld (v_half),a
        ld bc,(tr_debt)
        ld a,b
        or c
        ret z
        HLIB_SPEED_OUT_A tr_speed
        ld hl,W_HALF                            ; less what is owed
        or a
        sbc hl,bc
        ret c
        ret z
        ld b,h
        ld c,l
        ld hl,0
        ld d,h
        ld e,l
        ldir                                    ; the game's own way to wait: this page onto itself
        ret

; ---- the map the next picture shows, into the one not on show ----
tr_map: ld a,3                                  ; not-address: the two halves to come
        ld (v_half),a
        HLIB_SPEED_IN_ABC tr_speed
        push ix
        push iy
        ld a,(SITE_LOCAL_VAR_RIVALS)
        cp 5                                    ; not-address: rivals
        ld ixh,0xA0 - FIRST                     ; not-address: vehicle 5's cells are the arena's
neg_five: jr c,.few
        ld ixh,0xC0 - FIRST                     ; not-address
.few:   ld iy,0
        ld bc,(SITE_LOCAL_VAR_VIEW_Y)
        ld a,c
        and 0xF8
        ld c,a
        ld h,b
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,bc                               ; 72 cells a row, 8 dots
        ld de,(SITE_LOCAL_VAR_VIEW_X)
        ld b,4
        bsrl de,b                               ; 16 dots a cell
        add hl,de
        ld de,SITE_LOCAL_MAP_FIRST
        add hl,de
        ex de,hl
        ld hl,tr_which
        ld a,(hl)
        xor high MAP_2
neg_flip: ld (hl),a
        ld h,a
        ld l,low MAPS
        ld b,high SITE_LOCAL_TILES_NUMBERS
        ld ixl,ROWS
.row:
        DUP COLS
        ld a,(de)
        inc de
        sub FIRST
        cp ixh
        jr nc,$+28
        add a,FIRST
        ld c,a
        ld a,(bc)                               ; the picture it has now
        add a,a
        ld (hl),a
        inc hl
        inc hl
        inc a
        ld (hl),a
        inc hl
        ld a,c
        and 0xE0
        rrca                                    ; the vehicle = the colours
        ld (hl),a
        dec hl
        dec hl
        ld (hl),a
        inc hl
        inc hl
        inc hl
        inc iy
        jr $+9
        xor a                                   ; picture 0: nothing
        ld (hl),a
        inc hl
        inc hl
        ld (hl),a
        inc hl
        inc hl
        EDUP
        add hl,80 - 4 * COLS
        add de,72 - COLS
        dec ixl
        jp nz,.row
        ; what this and the sprites take, off the game's own wait
        ld a,(v_ns)
        ld l,a
        ld h,0
        ld e,a
        ld d,h
        add hl,hl
        add hl,de                               ; three turns a sprite
        push iy
        pop de
        srl d                                   ; one for two pieces of trail
        rr e
        add hl,de
        ld de,W_FIX + W_MAP
        add hl,de
        pop iy
        pop ix
        ex de,hl
        ld hl,0x0160                            ; the game's wait with the tune
        ld a,(SITE_LOCAL_VAR_BEEPER)
        or a
        jr z,.w
        ld hl,1
.w:     or a
        sbc hl,de
        ld b,h
        ld c,l
        ld de,0
        jr c,.owe
        jr nz,.ok
.owe:   ld hl,1
        or a
        sbc hl,bc                               ; owed: the second half pays it
        ld bc,1
        ex de,hl
.ok:    ld (tr_debt),de
        ld a,(tr_speed)
        nextreg 0x07,a
        or a
        jr z,.slow
        ld de,0
        ld (tr_debt),de                         ; a faster machine keeps its own pace
.slow:  ld hl,0
        ld d,h
        ld e,l
        ret

; ---- between the halves: that map on show, moved as the field is ----
tr_show: ld a,(tr_which)
        or 0x80                                 ; not-address: bank 7
neg_map: nextreg 0x6E,a
        ld a,(SITE_LOCAL_VAR_VIEW_X)
        and 8
        add a,24                                ; not-address: 280 or 288 of 320 dots
neg_x:  nextreg 0x30,a
        ld a,(SITE_LOCAL_VAR_VIEW_Y)
        and 4
        add a,224                               ; not-address: the field's first line is line 32
        nextreg 0x31,a
neg_tiles: nextreg 0x6B,0x81                    ; on, over the screen, under the sprites
        ld a,(tr_debt)
        ld hl,tr_debt + 1
        or (hl)
        ret z
        nextreg 0x07,3
        ret
tr_which: db 0                                  ; high byte of the map on show
tr_speed: db 0
tr_debt: dw 0                                   ; turns the second half owes
trail_end:
        ASSERT trail_end <= SLOT1

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00                       ; sprites off until the first copy
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld c,0
.f:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        dec c
        jr nz,.f
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PG_PAT
.pg:    nextreg 0x51,a
        push af
        ld hl,SLOT1
        ld d,64                                 ; not-address: patterns a page
.t:     ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        dec d
        jr nz,.t
        pop af
        inc a
        cp PG_PAT + 2
        jr nz,.pg
        nextreg 0x51,0xFF
        ; the trails' pictures: of the game's own tiles the dots that are wall, not floor
        nextreg 0x6B,0
        nextreg 0x50,PG_TRAIL
        ld hl,0
        ld de,1
        ld bc,TRAIL_ORG - 1
        ld (hl),l
        ldir
        ld ix,walls
        ld hl,SITE_LOCAL_TILES_FIRST + 16 * FIRST
        ld de,DEFS + 64 * FIRST
        ld b,TILES - FIRST
.tile:  push bc
        ld c,0
        call .half
        inc hl
        inc ix
        call .half
        ld bc,15
        add hl,bc
        add ix,bc
        pop bc
        djnz .tile
        nextreg 0x50,0xFF
        nextreg 0x43,0x30                       ; the tilemap's colours: sixteen a vehicle, 1 = the trail
        ld hl,hues
        ld b,6                                  ; not-address: vehicles
        xor a
.hue:   nextreg 0x40,a
        ld c,16                                 ; not-address
.ent:   ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push af
        ld a,d
        nextreg 0x44,a
        ld a,e
        nextreg 0x44,a
        pop af
        dec c
        jr nz,.ent
        add a,16                                ; not-address
        djnz .hue
        nextreg 0x43,0x00
        nextreg 0x4C,0
        nextreg 0x6C,0
        nextreg 0x6F,0x80 + high DEFS
        nextreg 0x2F,1
        nextreg 0x1C,8
        nextreg 0x1B,24                         ; not-address: dots 48-271 of 320, by two; lines 32-175
        nextreg 0x1B,135
        nextreg 0x1B,32
        nextreg 0x1B,32 + LINES - 1
        nextreg 0x1C,2
        nextreg 0x19,16                         ; the play area: columns 2-29, lines 0-143
        nextreg 0x19,239
        nextreg 0x19,0
        nextreg 0x19,LINES - 1
        ret
; eight lines of a half: one bit a dot -> four
.half:  push hl
        push ix
        ld b,8
.line:  push bc
        ld a,(hl)
        and (ix+0)
        ld c,a
        ld b,4
.two:   xor a
        rl c
        rla
        swapnib
        rl c
        adc a,0
        ld (de),a
        inc de
        djnz .two
        inc hl
        inc hl
        inc ix
        inc ix
        pop bc
        djnz .line
        pop ix
        pop hl
        ret
walls:  ds 16 * (TILES - FIRST)                 ; stored by the build: 1 = not the floor's
hues:   ds 2 * 16 * 6                           ; stored by the build, nine bits each
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "zona_rom.bin",t_draw,rom_end-t_draw
        SAVEBIN "zona_area.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "zona_trail.bin",TRAIL_ORG,trail_end-TRAIL_ORG
        SAVEBIN "zona_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

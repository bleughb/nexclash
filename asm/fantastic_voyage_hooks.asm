; Fantastic Voyage (Quicksilva, 1984) - the moving figures as hardware sprites (games/fantastic_voyage.md).
; Every game address is a SITE_* name (docs/sites/fantastic_voyage.json); hardware values are HW_* names.
; The game rubs out and ORs its figures straight on the shown screen, one after the other, and runs as fast as the processor
; goes: its drawing is its clock. It is Jetpac's plotter. The patch:
; - the two stores of the plotter are loads (same time, nothing written); e_still, e_plot and e_rub put them back for what
;   stays on the ULA: fixtures, barriers, the craft being built, the body map;
; - e_move (every figure's turn) and e_carry set the record's sprites from its place and picture, e_puff and e_unpuff
;   those of a dying figure's puff over it, e_erase takes a record's sprites off; e_row and e_done take them off as a new room
;   is printed over them, e_clear as the screen is cleared: a sprite stays as long as the game's picture would;
; - a figure's sprites are never written while the beam is on it: then they wait for the end of its turn (the other hooks wait
;   for the beam);
; - e_make sees each shifted copy the game makes of a graphic: the unshifted picture goes to the sprite memory, once;
; - p_paint writes the class of a colour cell (bits 3-7: the game's collision map) and keeps its ink.
; The set-ups the hooks take the place of run at 28 MHz with them, and a wait makes up the original's time.
; The code, its tables and its variables are one RAM page at slot 1 for the whole run, with the ROM's own bytes where its
; interrupt handler runs (0x386E-0x3C96); the game itself reads and calls no ROM. Nothing of the build is in the game's memory
; but its patched bytes. The game takes random numbers from R: every hook gives R back as the original leaves it.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

CODE    EQU 0x2000      ; not-address: the hook page, at slot 1
LUT     EQU 0x3000      ; not-address: 128 bytes: place in the game's table of graphics -> picture number, 255: none
REC     EQU 0x3100      ; not-address: 22 records x 4: figure's first sprite, its sprites (0: not a sprite), puff's first sprite, 1: can be carried
CPY     EQU 0x3180      ; not-address: 32 shifted copies x 2: first pattern of its group, bit 0 send it / bit 3 mirrored / bit 4 infection
ENT     EQU 0x2800      ; not-address: pictures x 8: place of its first part in TILES (255 none), columns, rows, mirrored (8), graphic's x offset, x to add, y to add, 0
SRC     EQU 0x2B00      ; not-address: graphics copied to RAM x 12: address, Next page, address of its patterns at slot 5, patterns, columns, rows, y to
                        ; add, x to add, x to add mirrored, its first pattern in its group; address 0 ends
TILES   EQU 0x2E00      ; not-address: 128 x its own number, then the parts of the pictures in the file: pattern, 255: empty
VARS    EQU 0x2F00      ; not-address
V_R     EQU VARS        ; not-address: R at the hook's start
V_SPD   EQU VARS+1      ; not-address: the caller's speed
V_DARK  EQU VARS+2      ; not-address: 1: the explorer is black on black
V_INF   EQU VARS+3      ; not-address: 0 or 8: the infection's half of its patterns
V_BAD   EQU VARS+4      ; not-address: graphics the build does not know
V_X     EQU VARS+5      ; not-address: 2 bytes
V_Y     EQU VARS+7      ; not-address
V_A2    EQU VARS+8      ; not-address: palette offset, mirrored
V_COLS  EQU VARS+9      ; not-address
V_LEFT  EQU VARS+10     ; not-address: sprites of the group not yet written
V_PAT   EQU VARS+11     ; not-address: place in TILES, pattern
V_PUFF  EQU VARS+12     ; not-address: 2 bytes: a puff's first sprite, its sprites
V_N     EQU VARS+14     ; not-address: number of the shifted copy
V_FL    EQU VARS+15     ; not-address: its flags
V_SN    EQU VARS+16     ; not-address: 2 bytes: the place in SHY of the next sprite written
V_LATE  EQU VARS+18     ; not-address: 1: the beam was on the figure, its sprites are written after its turn
SHY     EQU 0x2F80      ; not-address: a sprite's y as last written, 0: not shown
FIRSTCOPY EQU 40        ; not-address: number of the first shifted copy's picture
PUFFS   EQU 32          ; not-address: number of the puff's first picture, one a step
NSPR    EQU 102         ; not-address: sprites the hooks use
NCELL   EQU 2           ; not-address: colour of the explorer when he is too hot or cold: red
PUFFN   EQU 4           ; not-address: sprites of a puff
PLAYER  EQU 0x80        ; not-address: palette offset 8: the explorer
WINDOW  EQU 0xA000      ; not-address: slot 5's address
SLOT5   EQU 5           ; not-address: the game's own 8K page there
COPYLEN EQU 51          ; not-address: bytes of a shifted copy
PATPAGE EQU 26          ; not-address: the first two of the pages that hold the patterns
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
LDAHL   EQU 0x7E        ; not-address: LD A,(HL)
LDHLA   EQU 0x77        ; not-address: LD (HL),A
STORE1  EQU SITE_PLOTTER_WRITE+1
STORE2  EQU SITE_LOCAL_RUB_WRITE+1
; the waits: turns of 16 T, so that a hook and its set-ups take the original's time (measured: games/fantastic_voyage.md Pace)
PADMOVE EQU 16          ; not-address
PADONE  EQU 12          ; not-address
PADPUFF EQU 1           ; not-address

; R back: LD R,A with what the original has at the place the hook goes on to. less = M1s read before + M1s that follow LD R,A
; beyond the original's own
        MACRO RBACK less
        ld a,(V_R)
        ld c,a
        sub (less) & 127
        xor c
        and 0x7F
        xor c                   ; bit 7 of R never counts
        ld r,a
        ENDM
        MACRO WAIT turns
        ld a,turns
.w:     dec a
        jr nz,.w
        ENDM

        ORG CODE
; ---- local.mover: JP e_move. IX = record; every other register is set by the set-ups -----------------------------------------
; M1s: 3 up to the LD A,R; after LD R,A: the CALLs of the set-ups and the EXX are the original's; 3 speed out, 1 + 2 a turn, CALL,
; 6 behind the turn less the RET that is the original's own (its rows end with it)
e_move: ld a,r
        ld (V_R),a
        HLIB_SPEED_IN_ABC V_SPD
        call beam
        ld a,0
        adc a,a                 ; 1, or 0 and Z
        ld (V_LATE),a
        call z,figure
.r:     RBACK 3 + 3 + 1 + 2*PADMOVE + 1 + 6
        call SITE_LOCAL_SETUP_NEW
.c1:    exx
.c2:    call SITE_LOCAL_SETUP_OLD
        ld a,(V_SPD)
        nextreg 0x07,a
.p:     WAIT PADMOVE
        call SITE_LOCAL_MOVE_BODY
        push af
        ld a,(V_LATE)
        or a
        jr nz,.late
        pop af
        ret
; R: 2 + 4 up to the LD A,R; 5 behind LD R,A (4 POPs, RET), 6 were taken off before the turn
.late:  ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_SPD
.w:     call beam               ; a small figure's turn is shorter than the beam's way over it
        jr c,.w
        call figure
        ld a,(V_SPD)
        nextreg 0x07,a
        RBACK 6 + 5 - 6
        pop hl
        pop de
        pop bc
        pop af
        ret
; beam: carry: the beam is on the record's lines or will be before its sprites are written: 30 lines up to its bottom line and
; 4 below
beam:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        ret nz                  ; line 256 and up: the border (carry clear)
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        ld a,(ix+2)
        add a,4
        sub l                   ; lines from the beam to the figure's end
.n:     cp 35                   ; carry: 0 to 34
        ret

; ---- CALL set-up -> CALL e_*: 1 CALL more, 1 RET ----------------------------------------------------------------------------
        MACRO SETUP body,setup,pad
        ld a,r
        ld (V_R),a
        push hl
        push de
        push bc
        HLIB_SPEED_IN_ABC V_SPD
.b:     call beam               ; one time in ten: up to 34 lines, until the beam has left the figure
        jr c,.b
        pop bc
        pop de
        push de
        push bc
        call body
        RBACK 3 + 3 + 3 + 1 + 2*pad + 1      ; before; 3 POPs, 3 speed out, the wait, RET
        pop bc
        pop de
        pop hl
        call setup
        ld a,(V_SPD)
        nextreg 0x07,a
        WAIT pad
        ret
        ENDM
e_carry:  SETUP figure, SITE_LOCAL_SETUP_NEW, PADONE
e_erase:  SETUP hide, SITE_LOCAL_SETUP_OLD, PADONE
e_puff:   SETUP puff, SITE_LOCAL_SETUP_AT, PADPUFF
e_unpuff: SETUP puff, SITE_LOCAL_SETUP_GIVEN, PADPUFF

; ---- what stays on the ULA: the stores are stores while it is drawn ---------------------------------------------------------
        MACRO DRAWN routine
        ld a,LDHLA
        ld (STORE1),a
        ld (STORE2),a
        call routine
        push af
        ld a,LDAHL
        ld (STORE1),a
        ld (STORE2),a
        ld a,r
        push bc
        ld c,a
        sub 4 + 6 + 2           ; 4 more before the routine, 6 from it up to the LD A,R, 2 behind LD R,A
        xor c
        and 0x7F
        xor c
        pop bc
        ld r,a
        pop af
        ret
        ENDM
e_still: DRAWN SITE_LOCAL_ROWS
e_plot:  DRAWN SITE_LOCAL_MOVE_BODY
e_rub:   DRAWN SITE_LOCAL_ERASE_ROWS

; ---- a row of cells of a new room (CALL e_row over CALL the address routine): HL = x, y of the row ----------------------------
; R: 3 + 4 before the LD A,R ... as SETUP; the routine changes HL and AF only
e_row:  ld a,r
        ld (V_R),a
        push hl
        push de
        push bc
        ld e,h
        HLIB_SPEED_IN_ABC V_SPD
        ld a,e
        call passed
        ld a,(V_SPD)
        nextreg 0x07,a
        RBACK 3 + 3 + 1
        pop bc
        pop de
        pop hl
        call SITE_LOCAL_PIXEL_ADDRESS
        ret
; ---- the room is printed (CALL e_done over CALL what follows): the sprites left go off ----------------------------------------
e_done: push af
        ld a,r
        ld (V_R),a
        push hl
        push de
        push bc
        HLIB_SPEED_IN_ABC V_SPD
        ld a,255
        call passed
        call scenery
        ld a,(V_SPD)
        nextreg 0x07,a
        RBACK 4 + 4 + 1 - 1
        pop bc
        pop de
        pop hl
        pop af
        jp SITE_LOCAL_ROOM_THINGS
; ---- screen.clear (JP e_clear over LD HL,the screen): the game's own fill in thirds, the sprites of each off behind it --------
; R: the last RBACK makes good for what the hook runs beside the fill itself
        MACRO THIRD page,line,less
        ld b,page
        ld c,0
        call SITE_LOCAL_FILL_LOOP
        ld a,r
        ld (V_R),a
        push hl
        push de
        ld a,line
        call passed
        RBACK less
        pop de
        pop hl
        ENDM
e_clear:ld hl,HW_SCREEN
        THIRD 0x48,56,0         ; not-address: the first third is clear: sprites whose middle is above line 64
        THIRD 0x50,120,0        ; not-address: the second
        THIRD 0x58,255,CLEARM1
        ld bc,HW_ATTR           ; as the game's fill leaves it
        ld a,b
        cp b
        ret
; M1s beside the original's (LD HL, LD B, LD C, the fill, one RET). Up to the last LD A,R: JP, LD HL, 3 x (LD B, LD C, CALL, the
; fill's RET), 3 x its own 2, twice the 2 POPs: 1 + 1 + 12 + 6 + 4 = 24; behind the last LD R,A 2 POPs, LD BC, LD A, CP, RET = 6;
; the original's own 4
CLEARM1 EQU 24 + 6 - 4

; passed: the sprites whose middle line is above A + 8 (their y less than A on the screen) go off. AF, BC, DE, HL lost
passed: add a,32
        jr nc,.n
        ld a,255
.n:     ld e,a
        ld hl,SHY
        ld d,0                  ; D = sprite
.l:     ld a,(hl)
        or a
        jr z,.x
        cp e
        jr nc,.x
        ld (hl),0
        ld a,d
        nextreg 0x34,a
        nextreg 0x38,0
.x:     inc l
        inc d
        ld a,d
        cp NSPR
        jr nz,.l
        ret
; painted scenery can be added here later, by the room number: called when a room has been printed
scenery: ret

; ---- attr.writer's twin: the class of the cell from the record, the cell's own ink. Same time, same number of M1s -----------
p_paint:nop
        ld hl,(SITE_LOCAL_PAINT_PLACE)
        call SITE_LOCAL_CELL_ADDRESS
        ld a,(SITE_LOCAL_PAINT_WIDTH)
        ld b,a
        ld a,(SITE_LOCAL_PAINT_LINES)
        dec a
        rrca
        rrca
        inc a
        rrca
        and 0x1F
        inc a
        ld c,a
        ld d,(ix+3)
        ld e,b
.row:   push hl
.cell:  ld a,(hl)
        xor d
        and 7
        xor d
        ld (hl),a
        jp nz,.on               ; 10 T whichever way: the original tests the address here
.on:    inc l
        ld a,l
        and 0x1F
        jr nz,.in
        ld a,(SITE_LOCAL_CLIP_FLAG)
        and a
        jr nz,.cut
        ld a,l
        sub 0x20
        ld l,a
.in:    djnz .cell
.cut:   pop hl
        push bc
        and a
        ld bc,0x0020
        sbc hl,bc
        pop bc
        ld b,e
        dec c
        jr nz,.row
        ret

; ==== the sprites (28 MHz) ====================================================================================================
; figure: IX = record: its picture as the game finds it (0xD8E9), its colour, its sprites
figure: ld a,(ix+1)
        and 6
        rrca
        ld c,a
        ld a,(ix+0)
        bit 6,a
        jr z,.n
        set 2,c
.n:     dec a
        and 15
        cp 2
        jr nc,.k
        bit 0,(ix+4)
        jr z,.k
        or 8                    ; the small ship
.k:     add a,a
        add a,a
        add a,a
        or c
        ld l,a
        ld h,high LUT
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,ENT
        add hl,de
        call record
        ld a,ixl
        or a
        jr nz,.other
; the explorer: the game's own rule (0xD2ED) for the colour it is about to paint him in
        ld c,PLAYER
        bit 0,(ix+4)
        jr nz,.warm
        ld a,(SITE_ROOM_STATE)
        cp 0x34                 ; not-address: a room number
        jr z,.warm
        ld a,(SITE_LOCAL_WARMTH)
        cp 0x78                 ; not-address: a temperature
        jr nc,.warm
        ld c,NCELL<<4
        cp 0x76                 ; not-address: a temperature
        jr nc,.warm
        ld a,1
        ld (V_DARK),a           ; black on black: the original shows nothing
        jp none
.warm:  xor a
        ld (V_DARK),a
        ld a,c
        jr show
.other: inc e
        inc e
        inc e
        ld a,(de)               ; can it be carried?
        dec e
        dec e
        dec e
        or a
        jr z,.own
        bit 1,(ix+4)
        jr z,.own
        ld a,(V_DARK)           ; carried: the game paints it with him
        or a
        jp nz,none
.own:   call colour
        jp z,none
; show: DE -> first sprite, sprites; HL = picture; A = palette offset * 16
show:   ld (V_A2),a
        ld a,(hl)
        cp 255
        jp z,none
        ld (V_PAT),a
        ld a,(de)
        call select
        inc e
        ld a,(de)
        ld (V_LEFT),a
        inc l
        ld a,(hl)
        ld (V_COLS),a
        inc l
        ld b,(hl)               ; rows
        inc l
        ld a,(V_A2)
        or (hl)
        ld (V_A2),a
        inc l
        ld a,(ix+1)
        add a,(hl)
        and 0xF8
        inc l
        add a,(hl)
        ld e,a
        ld d,0
        rl d
        ld (V_X),de
        inc l
        ld a,(ix+2)
        add a,(hl)
        ld (V_Y),a
        ld a,(V_PAT)
        ld l,a                  ; L = place in TILES
.row:   ld a,(V_COLS)
        ld c,a
        ld de,(V_X)
        ld h,l                  ; mirrored: the row's patterns from right to left
        ld a,(V_A2)
        and 8
        jr z,.col
        ld a,l
        add a,c
        dec a
        ld h,a
.col:   ld a,e
        out (ATTRP),a
        ld a,(V_Y)
        out (ATTRP),a
        push hl
        ld hl,(V_SN)
        ld (hl),a
        inc l
        ld (V_SN),hl
        pop hl
        ld a,(V_A2)
        or d
        out (ATTRP),a
        push hl
        ld l,h
        ld h,high TILES
        ld a,(hl)
        pop hl
        ld (V_PAT),a
        inc a
        jr z,.empty             ; nothing in this part of the picture: A = 0, four bytes make it a sprite not shown
        dec a
        srl a
.neg:   or 0xC0
        out (ATTRP),a
        ld a,(V_PAT)
        and 1
        rrca
        rrca
        or 0x80
.empty: out (ATTRP),a
        ld a,e
        add a,16
        ld e,a
        jr nc,.nc
        inc d
.nc:    ld a,(V_A2)
        and 8
        jr z,.up
        dec h
        dec h
.up:    inc h
        push hl
        ld hl,V_LEFT
        dec (hl)
        pop hl
        dec c
        jr nz,.col
        ld a,(V_COLS)
        add a,l
        ld l,a
        ld a,(V_Y)
        add a,16
        ld (V_Y),a
        djnz .row
        ld a,(V_LEFT)
        or a
        ret z
blank:  ld b,a
        ld hl,(V_SN)
        xor a
.l:     ld (hl),a
        inc l
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .l
        ret
; none: DE -> first sprite, sprites: all of them off
none:   ld a,(de)
        call select
        inc e
        ld a,(de)
        or a
        ret z
        jr blank
; select: A = sprite: the attribute port and SHY start with it. AF, BC lost
select: ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        add a,low SHY
        ld (V_SN),a
        ld a,high SHY
        ld (V_SN+1),a
        ret
; record: DE = REC line of IX. Keeps HL, BC
record: ld a,ixl
        srl a
        ld e,a
        ld d,high REC
        ret
; colour: the record's own colour byte -> A = palette offset * 16; Z: black
colour: ld a,(ix+3)
        and 7
        rlca                    ; keeps Z
        rlca
        rlca
        rlca
        ret
; hide: the record's figure and its puff off (the explorer's puff is record 16: its figure is the explorer's)
hide:   call record
        push de
        call none
        pop de
        inc e
        inc e
        ld a,(de)
        call select
        ld a,PUFFN
        jr blank
; puff: C = 2 * step. The figure's own sprites stay under it
puff:   ld a,c
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,ENT+8*PUFFS
        add hl,de
        call record
        inc e
        inc e
        call colour
        jr nz,.on
        ld a,(de)
        call select
        ld a,PUFFN
        jr blank
.on:    ld c,a
        ld a,(de)
        ld de,V_PUFF+1
        ex de,hl
        ld (hl),PUFFN
        dec l
        ld (hl),a
        ex de,hl
        ld a,c
        jp show

; ==== a shifted copy is made: JP e_make over PUSH HL / EX DE,HL / EXX. HL = graphic, DE = copy ===============================
e_make: push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_SPD
        pop hl
        push hl
        call make
        ld a,(V_SPD)
        nextreg 0x07,a
        RBACK 4 + 4 + 1         ; 4 up to the LD A,R; behind LD R,A 4 POPs, the three displaced, the JP: 3 of them the original's, less its JP
        pop hl
        pop de
        pop bc
        pop af
        push hl
.c1:    ex de,hl
.c2:    exx
        jp SITE_LOCAL_COPY_NEXT

; make: HL = graphic, DE = copy
make:   push hl
        ld hl,-SITE_LOCAL_COPIES
        add hl,de
        ld de,COPYLEN
        ld a,-1
.d:     inc a
        or a
        sbc hl,de
        jr nc,.d
        pop bc                  ; BC = graphic
        cp 32                   ; not-address: copies
        ret nc
        ld (V_N),a
        or a
        jr nz,.nt
        ld a,(V_INF)            ; a new infection: its pictures go to the half not shown (what is left of the last one stays)
        xor 8
        ld (V_INF),a
.nt:    ld hl,SRC
.f:     ld a,(hl)
        inc hl
        cp c
        jr nz,.no
        ld a,(hl)
        cp b
        jr z,.found
.no:    ld a,(hl)
        or a
        jr z,.bad
        ld de,12-1              ; not-address: the rest of the line
        add hl,de
        jr .f
.bad:   ld a,b
        cp 0x40                 ; not-address: a graphic in the ROM: all craft parts are found, the game makes one more from nothing
        jr c,.never
        ld hl,V_BAD
        inc (hl)
.never: ld a,(V_N)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,ENT+8*FIRSTCOPY
        add hl,de
        ld (hl),255             ; no picture
        ret
.found: inc hl
        ld a,(V_N)
        add a,a
        add a,low CPY
        ld e,a
        ld d,high CPY
        ld a,(de)
        ld c,a
        inc e
        ld a,(de)
        ld (V_FL),a
        ld b,a
        bit 4,b
        jr z,.pat
        ld a,(V_INF)
        add a,c
        ld c,a
.pat:   push hl
        ld de,9                 ; not-address: from the page to the last byte of the line
        add hl,de
        ld a,(hl)
        pop hl
        add a,c
        ld c,a
        ld (V_PAT),a
        push hl
        bit 0,b
        jr z,.sent
        ld a,(hl)
        nextreg HW_NR_MMU0+5,a  ; the page of its patterns: neither this code nor an interrupt uses slot 5
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ex de,hl
        ld d,a                  ; D = patterns
        ld a,c
        srl a
        jr nc,.even
        or 0x80
.even:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
.up:    ld bc,0x805B            ; not-address: 128 bytes to the sprite pattern port
        otir
        dec d
        jr nz,.up
        nextreg HW_NR_MMU0+5,SLOT5
.sent:  ld a,(V_N)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,ENT+8*FIRSTCOPY
        add hl,de
        ex de,hl
        pop hl
        ld bc,4
        add hl,bc
        ld a,(V_PAT)
        ld (de),a
        inc e
        ld a,(hl)
        ld (de),a               ; columns
        inc hl
        inc e
        ld a,(hl)
        ld (de),a               ; rows
        inc hl
        inc e
        ld a,(V_FL)
        and 8
        ld (de),a
        ld c,a
        inc e
        xor a
        ld (de),a
        inc e
        ld b,(hl)               ; y to add
        inc hl
        ld a,(V_N)
        and 3
        add a,a                 ; the copy's shift
        bit 3,c
        jr nz,.mir
        add a,(hl)
        jr .x
.mir:   inc hl
        neg
        add a,(hl)
.x:     ld (de),a
        inc e
        ld a,b
        ld (de),a
        ret
rom_end:

; ---- start-up, called once by the stub -----------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp palette_end-palette
        jr nz,.c
        nextreg 0x4B,0
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE+1
        call .page
        nextreg HW_NR_MMU0+5,SLOT5
        nextreg 0x1C,0x02       ; the clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
.page:  nextreg HW_NR_MMU0+5,a
        ld hl,WINDOW
        ld a,32                 ; 8K: 64 patterns
        ld bc,0x005B
.u:     otir
        dec a
        jr nz,.u
        ret
; palette offset = the colour byte's ink, bright; 8 the explorer. RRRGGGBB: 0 clear, 1 the figure, 2 black inside it, 3 its outline,
; 4-15 the Spectrum's for painting
        MACRO INK colour
        db 0,colour,0x00,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        INK 0x00
        INK 0x03                ; bright blue
        INK 0xE0                ; bright red
        INK 0xE7                ; bright magenta
        INK 0x1C                ; bright green
        INK 0x1F                ; bright cyan
        INK 0xFC                ; bright yellow
        INK 0xFF                ; bright white
player: INK 0xB6                ; the explorer: dark white
palette_end:
setup_end:

        SAVEBIN "fv_page.bin",CODE,rom_end-CODE
        SAVEBIN "fv_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

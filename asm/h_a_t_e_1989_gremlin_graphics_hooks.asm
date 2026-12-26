; H.A.T.E. (Gremlin, 1989, 48K) - every vehicle, enemy, cell, shot and explosion a hardware sprite in one fixed colour
; (games/h_a_t_e_1989_gremlin_graphics.md). Game addresses are SITE_* names (docs/sites/), hardware values HW_*.
;
; The game makes its picture in a sheared ring: ground, shadows, then the figures from a list, back to front; it copies the
; ring to the screen and puts the ground under the figures back. The hooks:
;   h_fig    where the game notes a figure for its list: it is noted here for the sprites, and then the game notes it too
;            and saves the ground under it, as it does
;   h_draw   where the game draws a figure of that list: one with a picture this build knows is not drawn, so the game's
;            picture holds ground and shadows only; putting the saved ground back then changes nothing
;   h_copy   the game's copy of the ring to the screen: the patterns of the noted figures go to the half of the pattern memory
;            that is not on show; then, in one border, the sprites and a fast copy of the ring; then the rest of the
;            original's time (its copy, and drawing each figure) is waited out
;   h_let    a letter of a text (menu, GAME OVER, PAUSE) on the standing picture: the figures' dots in its place go
; The page stays at slot 1. Slot 3 is borrowed inside a hook and put back. The game runs with interrupts off from its menu on,
; and the hooks never turn them on. They run at 28 MHz; the caller's speed is put back. The game never reads R.

        DEVICE ZXSPECTRUMNEXT
PATTP   EQU 0x005B              ; not-address: sprite patterns
ATTRP   EQU 0x0057              ; not-address: sprite attributes
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG3     EQU 11                  ; not-address: the game's own page at slot 3
DIRPG   EQU 25                  ; not-address: Next pages: place in the game's pictures -> picture and columns cut off
WINPG   EQU 26                  ; not-address: the window: what the sprites may cover
PATPG   EQU 27                  ; not-address: patterns with letters in them
W       EQU 0x6000              ; not-address: the MMU slot 3 window
WMASK   EQU W                   ; 64 bytes for each 4 lines, a byte for each 8 dots: 0xFF open, 0 closed (from -32, -32 on)
WBLK    EQU W + 0x1000          ; the same places: a sprite that starts there: 0 all open, 1 to cut, 2 nothing to see
PICS    EQU SITE_LOCAL_PICTURES
PICEND  EQU 0x8000 - PICS       ; not-address: the pictures' length
MAXF    EQU 63                  ; not-address: figures in a picture (at most 22 seen)
MAXP    EQU 64                  ; not-address: patterns in a half
SHOTROW EQU 2                   ; not-address: the palette row of his shots; the enemies' stand FOES pictures further on
FOES    EQU 4                   ; not-address
PALETTE EQU W + 0x1000          ; in DIRPG: 16 rows of 16 colours, a row for each kind of figure: dot 1 body, 2 the drawing's lines,
                                ; 3 the outline, 4-15 free for painting. Data: no hook writes a colour
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
OPS     EQU 0x3000              ; not-address: tables of the build in this page: the copy's runs
PTAB    EQU 0x3500              ; not-address: picture -> its pieces
KROW    EQU 0x3580              ; not-address: picture -> palette row
BORDER  EQU 192                 ; not-address: the first line below the display
LATE50  EQU 46                  ; not-address: lines of the border in which the copy may start, 50 Hz
LATE60  EQU 4                   ; not-address: the same, 60 Hz

HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN

        ORG ORGP
page:
HLIB_V_PACE: ds 26,0
v_spd:  db 0                    ; the caller's speed
v_nf:   db 0                    ; figures noted
v_np:   db 0                    ; patterns of the picture being made
v_show: db 0                    ; sprites on show
v_half: db 0                    ; half of the pattern memory on show: 0 or 32
v_late: db 0                    ; lines of the border in which the copy may start
v_due:  dw 0                    ; the time the noted figures took the original, 1/16 lines
v_sp:   dw 0
v_x:    dw 0
v_y:    db 0
v_row:  db 0
v_n:    db 0
v_lx:   dw 0
v_ly:   db 0
v_dx:   db 0
v_dy:   db 0
v_polls: dw 0
v_nm:   ds 8,0
regs:   ds 20,0                 ; the start-up tail's register block
; what drawing a figure took the original (less what h_fig and h_draw take), 1/16 lines: 21, 17, 13 rows, 1 to 4 columns
v_time: dw T211,T212,T213,T214
        dw T171,T172,T173,T173
        dw T131,T132,T132,T132
        IFNDEF OWN
OWN     EQU 41                  ; the own time of the two hooks
        ENDIF
T211    EQU 86 - OWN
T212    EQU 162 - OWN
T213    EQU 237 - OWN
T214    EQU 313 - OWN
T171    EQU 74 - OWN
T172    EQU 136 - OWN
T173    EQU 198 - OWN
T131    EQU 62 - OWN
T132    EQU 111 - OWN
        IFNDEF TCOPY
TCOPY   EQU 7210                ; the original's copy (102,703 to 103,653 T with memory waits: 7370) less 10 lines: JNext measured a pass 0.9 % too long
        ENDIF
v_list: ds 4 * (MAXF + 1),0     ; the noted figures: picture, column + 4, line + 32, an enemy's record
v_pl:   ds 8 * MAXP,0           ; the patterns of the picture on show: x, y, attribute 2, cut, page, address, its copy is made
v_at:   ds 5 * MAXP,0           ; the sprites' attributes
v_buf:  ds 128,0

        INCLUDE "lib/hlib_speed.asm"

        MACRO UPLOAD            ; 128 bytes from HL to the pattern port
        ld bc,PATTP
        ld a,8
.u:
        DUP 16
        outinb
        EDUP
        dec a
        jr nz,.u
        ENDM

; ---- a figure for the game's list. In: IX record, D = column + 4 (4 to 35, after the cut at the left), E = the ring's half +
; its lowest line, A = rows (21, 17, 13), B = columns drawn, HL = picture, moved on by the columns cut at the left.
; Every register goes back as it came, and the game's own code notes the figure.
h_fig:  push af                 ; the game's own first instruction
        HLIB_SPEED_IN v_spd
        push hl
        push bc
        push de
        ld c,a                  ; rows
        ld de,-PICS
        add hl,de
        jp nc,.bad
        ld de,-PICEND
        ex de,hl
        add hl,de
        ex de,hl                ; carry: beyond the pictures; HL = the place in them
        jp c,.bad
        srl h
        rr l
        set 6,h
        set 5,h                 ; the slot 3 window
        nextreg 0x53,DIRPG
        ld l,(hl)
        nextreg 0x53,PG3
        ld a,l
        inc a
        jp z,.bad               ; a picture this build does not know: the game draws it itself (h_draw)
        ld h,c                  ; rows
        pop de                  ; D column + 4, E half + line
        pop bc                  ; B columns
        push bc
        push de
        ld c,h
        ld a,(v_nf)
        cp MAXF
        jr nc,.full
        push hl                 ; L = cut (bits 7, 6), picture
        push bc                 ; B columns, C rows
        ld a,l
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        sub b
        ld h,a                  ; the uncut figure's column + 4
        ld a,(SITE_LOCAL_RING_HALF)
        and 0x80
        ld b,a
        ld a,e
        sub b
        ld e,a                  ; its lowest line, counted up
        ld a,276 - 256
        sub c                   ; line + 32 of its top = 276 - rows - 4 (column + 4) - lowest line
        sub d
        sub d
        sub d
        sub d                   ; 115 to 247
        ld b,a
        ld a,e
        cp 0xE0
        ld a,b
        jr nc,.low
        sub e
        jr c,.off               ; above the display
        jr .in
.low:   sub e                   ; its foot below the ring's
        jr nc,.off              ; below the display
.in:    ld c,a                  ; line + 32
        ld a,(v_nf)
        inc a
        ld (v_nf),a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld b,h
        ld a,l
        and 0x3F
        ld hl,v_list - 4
        add hl,de
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld a,ixh
        cp high SITE_LOCAL_RECORDS_OTHER
        ld (hl),1
        jr nz,.rec
        ld a,ixl
        cp low SITE_LOCAL_RECORDS_OTHER
        jr nc,.rec
        ld (hl),0               ; one of the player's records
.rec:
.off:   pop bc
        pop hl
.full:  ld a,21                 ; its time
        sub c                   ; 0, 4, 8
        add a,b
        add a,a
        ld e,a
        ld d,0
        ld hl,v_time - 2
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_due)
        add hl,de
        ld (v_due),hl
.bad:   pop de                  ; (.bad comes here with the three still on the stack)
        pop bc
        pop hl
        HLIB_SPEED_OUT v_spd
        pop af
        push af
        ld a,(SITE_LOCAL_RING_COLUMN)
        jp SITE_LOCAL_FIGURE_NOTE + 4

; ---- the game draws a figure of its list. In: A = columns, BC = picture, A' = type, DE = place in the ring, HL = the list.
; A picture this build knows: on to the next figure. Another: the game draws it.
h_draw: push af
        ld a,b
        cp high SITE_LOCAL_PICTURES_END
        jr nc,.game
        ld hl,-PICS
        add hl,bc
        jr nc,.game
        srl h
        rr l
        set 6,h
        set 5,h                 ; the slot 3 window
        nextreg 0x53,DIRPG
        ld a,(hl)
        nextreg 0x53,PG3
        inc a
        jr z,.game
        pop af
.neg_draw:
        jp SITE_PLOTTER_ENTRY + 6
.game:  pop af
        ld h,b
        ld l,c
        ld c,a
        jp SITE_LOCAL_FIGURE_DRAW + 3

; ---- the ring to the screen
h_copy: ld (SITE_LOCAL_SAVED_SP),sp
        push ix
        HLIB_SPEED_IN_ABC v_spd
        ld a,(v_late)
        or a
        call z,first
        call hlib_pace_open
        ld a,(v_half)
.neg_half:
        xor 32
        ld (v_half),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a               ; patterns from the start of the other half
        xor a
        ld (v_np),a
        ld a,(v_nf)
        or a
        jr z,.nofig
        ld b,a
        ld hl,v_list
.f:     push bc
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call figure
        pop hl
        pop bc
        djnz .f
.nofig:
.neg_wait:
        ld hl,0
        ld (v_polls),hl
.w:     call hlib_pace_tick     ; to the border: in its first lines, so that the copy ends before the first line shown
        ld hl,(v_polls)
        dec hl
        ld (v_polls),hl
        ld a,h
        or l
        jr z,.go                ; no line counter
        ld hl,(HLIB_V_PACE)
        ld de,-BORDER
        add hl,de
        jr nc,.w
        ld a,h
        or a
        jr nz,.w
        ld a,(v_late)
        cp l
        jr c,.w
.go:
; the sprites
        xor a
        ld bc,HW_PORT_SPRITE_SLOT
@beam_go: out (c),a
        ld bc,ATTRP
        ld hl,v_at
        ld a,(v_np)
        or a
        jr z,.none
.a:
        DUP 5
        outinb
        EDUP
        dec a
        jr nz,.a
.none:  ld a,(v_np)
        ld d,a
        ld a,(v_show)
.neg_hide:
        sub d
        jr c,.nohide
        jr z,.nohide
        ld e,0
.h:
        DUP 4
        out (c),e
        EDUP
        dec a
        jr nz,.h
.nohide:
        ld a,d
        ld (v_show),a
; the ring: OPS = for each column: 2 x column + 1, first line, groups; a group: runs, dots a run (8 or 4 lines), their
; screen addresses; 0 ends it
        ld (v_sp),sp
        ld de,OPS
.col:   ld a,(de)
        or a
        jr z,.copied
        inc de
        dec a
        ld hl,SITE_LOCAL_RING_COLUMN
        add a,(hl)
        and 0x3F
        or 0x80
        ld b,a
        inc hl
        ASSERT SITE_LOCAL_RING_HALF == SITE_LOCAL_RING_COLUMN + 1
        ld a,(de)
        inc de
        or (hl)
        ld l,a
        ld h,b
        ld sp,hl
.grp:   ld a,(de)
        inc de
        or a
        jr z,.col
        ld ixl,a
        rlca
        jr c,.g4
.r8:    ld a,(de)
        ld l,a
        inc de
        ld a,(de)
        ld h,a
        inc de
        DUP 4
        pop bc
        ld (hl),c
        dec h
        ld (hl),b
        dec h
        EDUP
        dec ixl
        jr nz,.r8
        jr .grp
.g4:    and 0xFE                ; A was turned: bits 7-1 the runs
        rrca
        ld ixl,a
.r4:    ld a,(de)
        ld l,a
        inc de
        ld a,(de)
        ld h,a
        inc de
        DUP 2
        pop bc
        ld (hl),c
        dec h
        ld (hl),b
        dec h
        EDUP
        dec ixl
        jr nz,.r4
        jr .grp
.copied:
@beam_done: ld sp,(v_sp)
        ld hl,(v_due)
        ld de,TCOPY
        add hl,de
        ld de,0
        ld (v_due),de
        xor a
        ld (v_nf),a
        ld a,(v_spd)
.neg_pace:
        call hlib_pace_wait
        pop ix
        HLIB_SPEED_OUT_A v_spd
        jp SITE_COPIER_EXIT

; the first copy: 50 or 60 pictures a second
first:  ld bc,0x243B            ; not-address: the NextREG ports
        ld a,5
        out (c),a
        inc b
        in a,(c)
        ld hl,312
        ld d,LATE50
        and 4
        jr z,.f50
        ld hl,262
        ld d,LATE60
.f50:   ld (HLIB_V_PACE + 6),hl
        ld a,d
        ld (v_late),a
        ret

; A = picture, C = column + 4, B = line + 32, D = 1: a record that is not the player's -> its pieces: patterns sent, noted
figure: ld l,a
        ld h,high KROW
        set 7,l
        ld a,(hl)               ; palette row
        cp SHOTROW
        jr nz,.own
        dec d
        jr nz,.own
        ld a,l
.neg_foe:
        add a,FOES              ; the enemies' shots have pictures of their own
        ld l,a
.own:   ld a,(hl)
        swapnib
        ld (v_row),a
        ld a,b
        ld (v_y),a
        ld a,l
        and 0x7F
        add a,a
        ld l,a
        ld h,high PTAB
        ld e,(hl)
        inc l
        ld d,(hl)               ; the pieces: how many; x, y, page, address of each
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        dec hl
        ld (v_x),hl             ; x + 32 of the outline's corner
        ex de,hl
        ld b,(hl)
        inc hl
.p:     push bc
        call piece
        pop bc
        djnz .p
        ret

; HL = a piece: x, y from the outline's corner, page, address -> HL behind it
piece:  ld a,(v_np)
        cp MAXP
        jp nc,.skip5
        ld de,(v_x)
        ld a,(hl)
        inc hl
        add de,a                ; x + 32
        ld a,(v_y)
        dec a
        add a,(hl)              ; y + 32
        inc hl
        jp c,.skip3
        push hl
        ld l,a
        ld (v_ly),a
        srl l
        srl l                   ; 4 lines a row
        ld h,64
        push de
        ld d,l
        ld e,h
        mul d,e
        ex de,hl
        pop de
        push de
        ld a,e
        srl d
        rra
        srl a
        srl a                   ; column
        add hl,a
        ld de,WBLK
        add hl,de
        nextreg 0x53,WINPG
        ld a,(hl)
        pop de                  ; x
        pop hl
        cp 2
        jp z,.skip3
        push hl
        ld c,a                  ; to be cut?
        ld a,(v_np)
        inc a
        ld (v_np),a
        dec a
        push de
        ld e,a
        ld d,8
        mul d,e
        ld ix,v_pl
        add ix,de
        pop de
        ld (ix+0),e
        ld a,(v_ly)
        ld (ix+1),a
        ld a,(v_row)
        or d
        ld (ix+2),a
        ld (ix+3),c
        ld a,(hl)
        inc hl
        ld (ix+4),a
        ld a,(hl)
        inc hl
        ld (ix+5),a
        ld a,(hl)
        ld (ix+6),a
        ld (ix+7),0
        ld a,c                  ; the pattern
.neg_cut:
        or a
        jr z,.whole
        call make
        ld hl,v_buf
        jr .send
.whole: ld a,(ix+4)
        nextreg 0x53,a
        ld l,(ix+5)
        ld h,(ix+6)
.send:  UPLOAD
        nextreg 0x53,PG3
        ld a,(v_np)             ; the sprite
        dec a
        ld c,a
        ld e,a
        ld d,5
        mul d,e
        ld hl,v_at
        add hl,de
        ld a,(ix+0)
        ld (hl),a
        inc hl
        ld a,(ix+1)
        ld (hl),a
        inc hl
        ld a,(ix+2)
        ld (hl),a
        inc hl
        ld a,(v_half)
        srl c
        ld b,0
        rr b                    ; bit 7: an odd pattern
        add a,c
        or 0xC0
        ld (hl),a
        inc hl
        ld a,b
        rrca
        or 0x80                 ; 4 bits a dot; N6
        ld (hl),a
        pop hl
        jr .next
.skip5: inc hl
        inc hl
.skip3: nextreg 0x53,PG3
.next:  inc hl
        inc hl
        inc hl
        ret

; IX = a piece on show -> v_buf: its pattern, without the dots in closed places when it is to be cut. IX kept. Slot 3 lost.
make:   ld a,(ix+4)
        nextreg 0x53,a
        ld l,(ix+5)
        ld h,(ix+6)
        ld de,v_buf
        ld bc,128
        ldir
        ld a,(ix+3)
        or a
        ret z
        nextreg 0x53,WINPG
        ld hl,v_buf
        ld c,0                  ; row
.row:   ld a,(ix+1)
        add a,c
        ld b,a
        and 3
        jr z,.new
        ld a,c
        or a
        jr nz,.have
.new:   push hl                 ; the open places of these 4 lines: 3 columns of 8 dots, moved to the piece's edge
        push bc
        ld a,b
        rrca
        rrca
        and 0x3F
        ld d,a
        ld e,64
        mul d,e
        ld hl,WMASK
        add hl,de
        ld a,(ix+2)
        rra
        ld a,(ix+0)
        rra
        srl a
        srl a
        add hl,a
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        ex de,hl
        ld c,a
        ld a,(ix+0)
        and 7
        jr z,.sh0
        ld b,a
.sh:    sla c
        adc hl,hl
        djnz .sh
.sh0:   ld de,v_nm
        ld b,8
.nib:   xor a
        add hl,hl
        jr nc,.n1
        ld a,0xF0
.n1:    add hl,hl
        jr nc,.n2
        or 0x0F
.n2:    ld (de),a
        inc de
        djnz .nib
        pop bc
        pop hl
.have:  ld de,v_nm
        ld b,8
.and:   ld a,(de)
        and (hl)
        ld (hl),a
        inc hl
        inc de
        djnz .and
        inc c
        ld a,c
        cp 16
        jr nz,.row
        ret

; ---- a letter goes to the screen at (letter.place): it stands in front of the figures
h_let:  push af                 ; A and F go back as they came
        ld de,(SITE_LOCAL_LETTER_PLACE)
        ld a,(v_show)
        or a
.neg_let:
        jp z,.out
        HLIB_SPEED_IN v_spd
        push hl
        push bc
        push de
        push ix
        ld a,e
        and 31
        add a,4
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_lx),hl            ; x + 32
        ld a,e
        rrca
        rrca
        and 0x38
        ld e,a
        ld a,d
        and 0x18
        rlca
        rlca
        rlca
        or e
        add a,32
        ld (v_ly),a
        ld ix,v_pl
        ld a,(v_show)
        ld b,a
        xor a
.p:     ld (v_n),a
        push bc
        ld a,(v_ly)
        sub (ix+1)
        ld (v_dy),a
        add a,7
        cp 23
        jr nc,.no
        ld hl,(v_lx)
        ld a,(ix+2)
        and 1
        ld d,a
        ld e,(ix+0)
        or a
        sbc hl,de
        ld a,l
        ld (v_dx),a
        ld de,7
        add hl,de
        ld a,h
        or a
        jr nz,.no
        ld a,l
        cp 23
        jr nc,.no
        call blank
.no:    pop bc
        ld de,8
        add ix,de
        ld a,(v_n)
        inc a
        djnz .p
        nextreg 0x53,PG3
        pop ix
        pop de
        pop bc
        pop hl
        HLIB_SPEED_OUT v_spd
.out:   pop af
        jp SITE_LOCAL_LETTER_BODY

; piece IX, number v_n: the 8 x 8 dots at v_dx, v_dy of it go, on show too
blank:  ld a,(ix+7)
        or a
        jr nz,.have
        ld (ix+7),1
        call make
        nextreg 0x53,PATPG
        call .at
        ex de,hl
        ld hl,v_buf
        ld bc,128
        ldir
.have:  nextreg 0x53,PATPG
        ld c,0                  ; line of the letter
.y:     ld a,(v_dy)
        add a,c
        cp 16
        jr nc,.ny
        add a,a
        add a,a
        add a,a
        push af
        call .at
        pop af
        add hl,a                ; the line in the pattern
        ld b,8
        ld a,(v_dx)
        ld e,a
.x:     ld a,e
        cp 16
        jr nc,.nx
        push hl
        srl a
        ld d,0xF0
        jr nc,.ev
        ld d,0x0F
.ev:    add hl,a
        ld a,d
        cpl
        and (hl)
        ld (hl),a
        pop hl
.nx:    inc e
        djnz .x
.ny:    inc c
        ld a,c
        cp 8
        jr nz,.y
        ld a,(v_n)              ; to its place in the half on show
        srl a
        ld d,0
        rr d
        ld hl,v_half
        add a,(hl)
        or d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        call .at
        UPLOAD
        ret
.at:    ld a,(v_n)              ; HL = the piece's copy
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or high W
        ld h,a
        ret

        INCLUDE "lib/hlib_pace.asm"
code_end:
        ASSERT code_end <= OPS
        ASSERT high (PTAB + 127) == high PTAB
        ASSERT low SITE_LOCAL_PICTURES_END == 0

; ---- start-up
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x55,DIRPG
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,SETUP_WINDOW + PALETTE - W
        ld b,0
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x43,0
        nextreg 0x4B,0          ; 4-bit dot 0 see-through
        nextreg 0x34,0
        ld b,128
.h:     nextreg 0x78,0          ; every sprite off
        djnz .h
        nextreg 0x1C,2          ; the sprites' window: the display
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA, not over the border; a later sprite is in front
        ret
setup_end:

        SAVEBIN "hate_page.bin",ORGP,code_end-ORGP
        SAVEBIN "hate_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

; SWIV (128K) - every moving figure and every shot as hardware sprites (games/swiv.md).
; The game draws all figures through one plotter into a buffer (a ring of 32-byte lines in bank 2), puts the shots in by XOR,
; copies 192 lines of 24 bytes to the screen, takes the shots out and puts the ground back. Nothing in a pass waits: its length
; is the work it does.
; The patch:
; - the plotter's hook looks the picture up by area and address. A figure is noted (place, image) and not drawn; a piece of a
;   base (gate, door, wall) and any picture the table does not know is drawn by the game as before, and what it covers is
;   taken out of the figures noted before it;
; - the shots' routine draws nothing;
; - the copy's hook sends the noted figures' patterns to the half of the pattern memory that is not on show, waits for the
;   beam to leave the picture, writes the sprites and copies the picture at 28 MHz ahead of the beam: figures and ground
;   change together;
; - the time of all that was left out is added up as the game would have spent it and waited out behind the copy; R leaves
;   each hook as the original leaves it.
; Painting: the patterns (4 bits a dot, 1 dot of margin round every figure) and the palettes are data in the .nex: 1 line,
; 2 and 4-6 insides, 3 outline, the rest free. At run time only the ground's colour is written, into entry 2 (inside) of
; the palettes whose byte in GROUND2 is 1 or 2.
; Memory: entries at SITE_LOCAL_FREE_STUB and behind the start-up tail (bank 5, unused by the game); this code in page 24 at
; slot 0 and its tables in page 25 at slot 1 while a hook runs (the game reads no ROM there); page 26 figures cut by a piece,
; 27 the shots' patterns, 28-33 the figures' patterns, 40-47 the four tape blocks.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PG_CODE EQU 24
PG_TAB  EQU 25
PG_CUT  EQU 26
PG_FIX  EQU 27
PG_TAPE EQU 40          ; blocks of areas 1-2 (banks 4, 6), of areas 3-4 (banks 4, 6), two pages each
LINES   EQU 311         ; not-address: lines a frame, 128K timing
HALF    EQU 55          ; patterns in each half
NFIX    EQU 18          ; fixed patterns from 2 * HALF on: own shot, enemies' shot, 16 homing directions
MAXFIG  EQU 32          ; figures noted in a pass
MAXSPR  EQU 127
WIN2    EQU 0x4000      ; not-address: slot 2, a pattern page inside the hooks
WIN3    EQU 0x6000      ; not-address: slot 3, the page of cut figures
; tables page (slot 1), made by the engine
INDEX   EQU 0x2000      ; not-address: bank 0 and areas 1-4: 64 words each, by the picture's page -> its pictures: low byte,
                        ; image, x, y of the image in it, rows; a low byte of 0xFF ends a list
COST    EQU 0x2280      ; not-address: 4 widths x 16 bytes, masked, then the same for OR: see plot
GROUND2 EQU 0x2310      ; not-address: 16 palettes: 1 or 2 = entry 2 takes the ground's colour under player 1 or 2
PAPERS  EQU 0x2320      ; not-address: 16 colours of two bytes: paper + 8 x bright
IMAGES  EQU 0x2340      ; not-address: words -> an image: pieces, palette << 4, then x, y, page, address of each piece
; code page
ATTR    EQU 0x1400      ; not-address: the sprites of the picture being made, 5 bytes each
LIST    EQU 0x1700      ; not-address: the figures noted, 8 bytes each
CUTREC  EQU 0x1800      ; not-address: images of cut figures

        INCLUDE "lib/hlib_speed.asm"

; ============================================================ entries, bank 5 (written by the setup: the loader uses 0x5C00)
        ORG SITE_LOCAL_FREE_STUB
stub1:
V_A:    db 0
V_R:    db 0
V_RES:  db 0
V_SPD:  db 0

s_in:   HLIB_SPEED_IN V_SPD
        nextreg 0x50,PG_CODE
        nextreg 0x51,PG_TAB
        ret
s_out:  nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        HLIB_SPEED_OUT_A V_SPD
        ret

; the plotter. Registers after it are dead at every caller (games/swiv.md).
h_plot: di
        ld (V_A),a
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        call s_in
        call plot
        call s_out
        ld a,(V_RES)
        or a
        jr z,.game
        pop hl
        pop de
        pop bc
        ld a,(V_A)
        and 0x38
        rrca
        rrca
        rrca
        ld bc,HW_PORT_PAGING_7FFD
        out (c),a
        ld (SITE_LOCAL_VAR_PAGE),a
        ld a,(V_R)
        ld r,a
        ei
        ret
.game:  pop hl
        pop de
        pop bc
        ld a,(V_R)
        ld r,a
        ld a,(V_A)
        push af
        push bc
        and 7
        ei
        jp SITE_PLOTTER_ENTRY + 4

; the shots: read by the copy's hook from the game's lists
h_shot: di
        ld a,r
        ld (V_R),a
        call s_in
        call shots
        call s_out
        ld a,(V_R)
        ld r,a
        ei
        ret

; the copy
h_copy: ld a,r
        ld (V_R),a
        di
        ld (SITE_LOCAL_VAR_SP),sp
        call s_in
        call commit
        call s_out
        ld a,(V_R)
        ld r,a
        ei
        jp SITE_LOCAL_COPY_DONE

; the tape loader: the two blocks of the area wanted from Next memory
h_tape: di
        call s_in
        call tape
        call s_out
        ld bc,HW_PORT_PAGING_7FFD
        ld a,1
        ld (SITE_LOCAL_VAR_PAGE),a
        out (c),a
        ei
        ret
stub1_end:
        ASSERT stub1_end <= 0x5D0A      ; not-address: the game's menu code starts there

; ============================================================ entries, bank 5, in the printer buffer behind the tail
        ORG SITE_LOCAL_FREE_TAIL + 0x70
stub2:
; the fade: rows go black one after the other; the sprites' window ends at the last one
h_fade: ld b,7
        halt
        push hl
        push af
        ld l,a
        ld a,(SITE_LOCAL_VAR_FADE_WAY)
        cp 6
        ld a,l
        jr nz,.up
        ld h,191                ; downwards: rows above A are black
        bit 7,a
        jr z,.d
        xor a
.d:     cp 24
        jr nc,.off
        add a,a
        add a,a
        add a,a
        ld l,a
        jr .set
.up:    add a,7                 ; upwards: rows from A + 7 on are black
        jr z,.off
        jp m,.off
        cp 24
        jr c,.u
        ld a,24
.u:     add a,a
        add a,a
        add a,a
        dec a
        ld h,a
        ld l,0
.set:   nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,191
        ld a,l
        nextreg 0x19,a
        ld a,h
        nextreg 0x19,a
        jr .r
.off:   nextreg 0x15,0
.r:     pop af
        pop hl
        jp SITE_LOCAL_FADE_STEP + 3

; game over: column pairs go black from the sides inwards; L: the right one's place
h_go:   ld a,l
        and 31
        cp 13
        jr nc,.w
        nextreg 0x15,0
        jr .r
.w:     push hl
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,192
        sub l
        nextreg 0x1C,2
        nextreg 0x19,a
        dec l
        ld a,l
        nextreg 0x19,a
        nextreg 0x19,0
        nextreg 0x19,191
        pop hl
.r:     ld a,d
        cpl
        ld d,a
        jp SITE_LOCAL_GAMEOVER_COLUMN + 3

h_cls:  nextreg 0x15,0
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR + 3
stub2_end:
        ASSERT stub2_end <= SITE_LOCAL_FREE_TAIL + 0x100

; ============================================================ code page, slot 0
        ORG 0
        dw 0
V_LAST: dw 0            ; the line at the last look at the beam
V_ACC:  dw 0            ; lines the hooks have used since the last copy ended (its debt carried in)
V_OWE:  dw 0            ; the original's time of what was left out, units of 4 T
V_BUD:  dw 0            ; lines the original would have taken to the end of the copy
V_RR:   db 0            ; R of the ground not put back, added at the shots' second call
V_PH:   db 0            ; 1 after the shots' first call, 2 after the copy
V_N:    db 0            ; figures noted
V_LP:   dw LIST
V_CUTP: dw WIN3         ; free place in the page of cut figures (slot 3)
V_CUTR: dw CUTREC       ; and for its images
V_HALF: db 0            ; first pattern of the half being made
V_OLD:  db 0            ; sprites on show
V_DROP: db 0            ; figures and pieces left out (no room): the verifier reads it
V_BC:   dw 0
V_DE:   dw 0
V_HL:   dw 0
V_AA:   db 0
V_OR:   db 0
V_H:    db 0            ; rows drawn
V_CL:   db 0            ; R of a cut: 13 at the foot, 30 + 2 a row at the top
V_NS:   db 0            ; sprites made
V_AP:   dw ATTR
V_PAT:  db 0            ; patterns made in this half
V_RW:   db 0
V_PAL:  db 0
V_G:    db 0xFF,0xFF    ; the ground's colour on show under the first player and the second
V_G1:   db 0            ; and in the picture being made
V_G2:   db 0
V_SP:   dw 0
V_WHO:  db 0
V_RX:   dw 0
V_RY:   dw 0
V_PP:   dw 0

; beam: HL = the raster line. A, BC lost
beam:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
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
        and 1
        cp h
        jr nz,beam
        ret

; tick: the lines since the last look added to V_ACC -> HL = V_ACC. A, BC, DE lost
tick:   call beam
        ld de,(V_LAST)
        ld (V_LAST),hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,LINES
        add hl,de
.p:     ld de,(V_ACC)
        add hl,de
        ld (V_ACC),hl
        ret

; radd: A = instruction fetches the hook owes (modulo 128) -> V_R moved on by it, bit 7 kept
radd:   ld e,a
        ld a,(V_R)
        ld d,a
        add a,e
        and 0x7F
        bit 7,d
        jr z,.z
        or 0x80
.z:     ld (V_R),a
        ret

; ------------------------------------------------------------ the plotter
plot:   ld (V_BC),bc
        ld (V_DE),de
        ld (V_HL),hl
        call beam
        ld (V_LAST),hl
        ld a,(V_A)
        ld (V_AA),a
        ld a,(SITE_LOCAL_VAR_OR_ONLY)
        ld (V_OR),a
        ld hl,(V_HL)
        ld bc,(V_BC)
        xor a
        ld (V_CL),a
        ld a,l                  ; the rows the original draws: for its time and R
        cp b
        jr nc,.nofoot
        inc a                   ; cut at the foot: L + 1 rows
        ld (V_H),a
        ld a,13
        ld (V_CL),a
        jr .in
.nofoot:
        cp 0xC0
        jr c,.whole
        sub b
        cp 0xBF
        jp nc,p_game            ; out of view: the original leaves at once
        ld a,l                  ; cut at the top
        sub 0xBF
        ld c,a
        add a,a
        add a,30
        ld (V_CL),a
        ld a,b
        sub c
        ld (V_H),a
        jr .in
.whole: ld a,b
        ld (V_H),a
; the picture's image
.in:    ld a,(V_AA)
        and 7
        jr z,.b0
        cp 3
        jp nz,piece
        ld a,(SITE_LOCAL_VAR_AREA)
        and 7
.b0:    rrca                    ; 128 bytes an area
        ld h,a
        and 0x80
        ld l,a
        ld a,h
        and 0x7F
        add a,INDEX >> 8
        ld h,a
        ld de,(V_DE)
        ld a,d
        and 0x3F
        add a,a
        add a,l
        ld l,a
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or h
        jp z,piece
        ld bc,5
.f:     ld a,(hl)
        cp e
        jr z,.have
        inc a
        jp z,piece
        add hl,bc
        jr .f
.have:  ld a,(V_HL)             ; cut at the foot: the original writes the rows left into the enemy's record
        ld bc,(V_BC)
        cp b
        jr nc,.nw
        inc a
        ld c,a
        ld a,(V_AA)             ; with the picture's bank paged in: some callers' records lie there
        and 7
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a          ; (the way out pages the bank to leave)
        ld (ix-5),c
.nw:
neg_note:
        ld a,(V_N)
        cp MAXFIG
        jr c,.room
        ld hl,V_DROP
        inc (hl)
        jp .pay
.room:  inc a
        ld (V_N),a
        inc hl
        push hl
        ld a,(hl)               ; image -> its record
        ld l,a
        ld h,IMAGES >> 9
        add hl,hl
        ld de,IMAGES & 0x1FF
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld iy,(V_LP)
        ld (iy+4),e
        ld (iy+5),d
        pop hl
        inc hl
        ld a,(V_HL + 1)         ; x = 8 x column + the image's x (signed)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld a,(hl)
        inc hl
        push hl
        call addsa
        ld (iy+0),e
        ld (iy+1),d
        pop hl
        ld a,(V_HL)             ; y = 223 - L + the image's y (signed)
        ld e,a
        ld a,223
        sub e
        ld e,a
        sbc a,a
        ld d,a
        ld a,(hl)
        inc hl
        push hl
        push af
        call addsa
        ld (iy+2),e
        ld (iy+6),d
        pop af
        ld d,a                  ; the image's y in the picture
        pop hl
        ld a,(V_BC + 1)
        ld e,a
        cp (hl)                 ; fewer rows asked for than the picture has: it is coming out of something
        ld a,255
        jr nc,.all
        ld a,e
        sub d
.all:   ld (iy+3),a
        ld de,8
        add iy,de
        ld (V_LP),iy

; the original's time and R: COST + 16 x (width - 1), 64 further on for OR: +0 T (2), +2 T a row, +3 R, +4 R a row; of the
; ground put back: +5 T, +6 T a row, +7 R, +8 R a row. T in units of 4
.pay:   ld a,(V_BC)
        dec a
        swapnib
        ld ix,COST
        ld ixl,a
        ld a,(V_OR)
        or a
        ld a,COST & 0xFF
        jr z,.m
        add a,64
.m:     add a,ixl
        ld ixl,a
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,(V_H)
        ld c,a
        ld d,a
        ld e,(ix+2)
        mul d,e
        add hl,de
        ld a,(V_AA)
        add a,a
        jr nc,.nr
        ld a,(ix+5)             ; bit 7: the ground is put back afterwards
        add hl,a
        ld d,c
        ld e,(ix+6)
        mul d,e
        add hl,de
        ld d,c
        ld e,(ix+8)
        mul d,e
        ld a,(V_RR)
        add a,(ix+7)
        add a,e
        ld (V_RR),a
        push hl
        push bc
        call ring
        pop bc
        pop hl
        ld b,13
        jr .r
.nr:    ld b,0
.r:     ld de,(V_OWE)
        add hl,de
        jr nc,.o
        ld hl,0xFFFF
.o:     ld (V_OWE),hl
        ld d,c
        ld e,(ix+4)
        mul d,e
        ld a,(V_CL)
        add a,e
        add a,b
        add a,(ix+3)
        sub 7                   ; this hook's own
        call radd
        ld a,1
        ld (V_RES),a
        jp tick
; the game does it itself
p_game: ld a,0x80 - 8
        call radd
        xor a
        ld (V_RES),a
        jp tick

; ring: the original takes more instructions for the rows whose clean picture lies at the end of the ring of lines: 4 for each
; of the last two rows of 32 bytes, 11 for the first behind it. Added to V_RR
ring:   ld hl,(SITE_LOCAL_VAR_VIEW)
        ld de,0x8004            ; not-address: less the ring's start, 4 columns on
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl               ; H = the view's row in the ring
        ld a,(V_HL)
        cp 192
        jr c,.l
        ld a,191
.l:     sub h
        jr nc,.ok
        cp 255
        ret nz
.ok:    ld l,a                  ; rows from the picture's first to the ring's last but one
        ld a,(V_H)
        ld h,a
        ld de,V_RR
        ld b,3
.n:     ld a,l
        dec a
        cp h
        jr nc,.no
        ld c,4
        ld a,b
        dec a
        jr nz,.a
        ld c,11
.a:     ld a,(de)
        add a,c
        ld (de),a
.no:    inc l
        djnz .n
        ret

; addsa: DE = DE + A (signed). A lost
addsa:  push bc
        ld c,a
        add a,a
        sbc a,a
        ld b,a
        ex de,hl
        add hl,bc
        ex de,hl
        pop bc
        ret
; ------------------------------------------------------------ a piece of a base (or a picture without an image): the game
; draws it, in front of the figures noted before it: their dots under it go
piece:
neg_piece:
        ld a,(V_N)
        or a
        jr z,p_game
        ld b,a
        ld a,(V_AA)             ; the piece's own bank
        and 7
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld iy,LIST
.l:     push bc
        call cut
        pop bc
        ld de,8
        add iy,de
        djnz .l
        nextreg 0x52,10
        nextreg 0x53,11
        jr p_game

; over: a piece of an image at HL (x, y first) against the base's piece: carry if they touch; V_RX, V_RY: its place in it.
; A, DE lost
over:   push hl
        push bc
        ld a,(hl)
        inc hl
        ld b,(hl)
        ld l,(iy+0)
        ld h,(iy+1)
        add hl,a
        ex de,hl
        ld a,(V_HL + 1)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ex de,hl
        or a
        sbc hl,de
        ld (V_RX),hl
        ld de,15
        add hl,de
        jr nc,.x                ; from -15 on: carry or a small number
        jr .x1
.x:     bit 7,h
        jr nz,.no
.x1:    ld a,h
        or a
        jr nz,.no
        ld a,(V_BC)
        add a,a
        add a,a
        add a,a
        add a,15
        ld e,a
        ld a,l
        cp e
        jr nc,.no
        ld l,(iy+2)
        ld h,(iy+6)
        ld a,b
        add hl,a
        ex de,hl
        ld a,(V_HL)
        ld l,a
        ld a,223
        sub l
        ld l,a
        sbc a,a
        ld h,a
        ex de,hl
        or a
        sbc hl,de
        ld (V_RY),hl
        ld de,15
        add hl,de
        ld a,h
        or a
        jr nz,.no
        ld a,(V_BC + 1)
        add a,15
        ld e,a
        ld a,l
        cp e
        jr nc,.no
        pop bc
        pop hl
        scf
        ret
.no:    pop bc
        pop hl
        or a
        ret

; cut: the figure at IY against the piece
cut:    ld l,(iy+4)
        ld h,(iy+5)
        ld b,(hl)
        inc hl
        inc hl
.t:     call over
        jr c,.some
        ld a,5
        add hl,a
        djnz .t
        ret
.some:  ld a,(iy+5)
        cp INDEX >> 8
        jr c,.mine
        call own                ; its first cut: an image of its own
        ret c
.mine:          nextreg 0x53,PG_CUT
        ld l,(iy+4)
        ld h,(iy+5)
        ld b,(hl)
        inc hl
        inc hl
.c:     call over
        call c,clear
        ld a,5
        add hl,a
        djnz .c
        ret

; own: a copy of the image and its patterns. Carry: no room
own:    ld l,(iy+4)
        ld h,(iy+5)
        ld a,(V_CUTP + 1)       ; 6 pieces at most: 3 pages of 256
        cp (WIN3 >> 8) + 0x1D
        jr nc,.none
        nextreg 0x53,PG_CUT
        ld de,(V_CUTR)
        ld (iy+4),e
        ld (iy+5),d
        ld b,(hl)
        ldi
        inc bc
        ldi
        inc bc
.p:     ldi                     ; x, y
        inc bc
        ldi
        inc bc
        ld a,(hl)
        inc hl
        nextreg 0x52,a
        ld a,PG_CUT
        ld (de),a
        inc de
        ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,a
        ld l,c
        ld a,(V_CUTP)
        ld (de),a
        inc de
        ld a,(V_CUTP + 1)
        sub 0x20                ; at slot 2 when it is sent
        ld (de),a
        inc de
        push de
        push bc
        ld de,(V_CUTP)
        ld bc,128
        ldir
        ld (V_CUTP),de
        pop bc
        pop de
        pop hl
        djnz .p
        ld (V_CUTR),de
        or a
        ret
.none:  ld hl,V_DROP
        inc (hl)
        scf
        ret

; clear: the image's piece at HL: its dots under the base's piece
clear:  push hl
        push bc
        inc hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        add a,0x20
        ld d,a                  ; its pattern, at slot 3
        ld c,0                  ; row
.row:   ld a,(V_RY)
        add a,c
        ld b,a                  ; the row in the base's piece
        ld a,(V_BC + 1)
        ld h,a
        ld a,b
        cp h
        jr nc,.skip
        push de
        ld e,b
        ld a,(V_BC)
        add a,a
        ld d,a
        mul d,e
        ld hl,(V_DE)
        add hl,de
        ld (V_PP),hl
        pop de
        ld b,0                  ; dots, two at a time
.col:   ld a,(V_RX)
        add a,b
        ld l,a
        ld a,(V_BC)
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,l
        cp h
        jr nc,.next
        and 0x38
        rrca
        rrca
        ld h,l
        ld l,a                  ; byte pair
        push bc
        ld b,h
        ld a,l
        ld hl,(V_PP)
        add hl,a
        ld a,(V_OR)
        or a
        ld a,(hl)
        jr z,.m
        ld a,0xFF
.m:     cpl
        inc hl
        or (hl)                 ; what it covers
        ld l,a
        ld a,b
        and 6
        jr z,.sh
        ld b,a
.s:     sla l
        djnz .s
.sh:    ld b,0xFF
        bit 7,l
        jr z,.l
        ld b,0x0F
.l:     bit 6,l
        jr z,.w
        ld a,b
        and 0xF0
        ld b,a
.w:     ld a,(de)
        and b
        ld (de),a
        pop bc
.next:  inc de
        inc b
        inc b
        ld a,b
        cp 16
        jr nz,.col
        jr .n
.skip:  ld a,8
        add de,a
.n:     inc c
        ld a,c
        cp 16
        jr nz,.row
        pop bc
        pop hl
        ret

; ------------------------------------------------------------ the shots' routine: time and R
shots:  call beam
        ld (V_LAST),hl
        ld hl,V_PH
        ld a,(hl)
        cp 2
        jr z,.second
        ld (hl),1
        ld c,R_SHOT
        jr .c
.second:
        ld (hl),0
        ld a,(V_RR)             ; and what the ground not put back would have taken
        add a,R_SHOT
        ld c,a
        xor a
        ld (V_RR),a
.c:     ld de,(V_OWE)
        ld ix,SITE_LOCAL_SHOTS_OWN_COUNT
        ld hl,SITE_LOCAL_SHOTS_OWN
        ld iy,shotcost
        call .list
        ld ix,SITE_LOCAL_SHOTS_ENEMY_COUNT
        ld hl,SITE_LOCAL_SHOTS_ENEMY
        ld iy,shotcost + 4
        call .list
        ld ix,SITE_LOCAL_SHOTS_HOMING_COUNT
        ld hl,SITE_LOCAL_SHOTS_HOMING
        ld iy,shotcost + 8
        call .list
        ld (V_OWE),de
        ld a,c
        call radd
        jp tick
.list:  ld a,(ix+0)
        or a
        ret z
        ld b,a
        ld a,c
        add a,(iy+0)
        ld c,a
.n:     ld a,(hl)
        inc hl
        inc hl
        inc hl
        inc hl
        inc a
        jr z,.free
        ld a,c
        add a,(iy+1)
        ld c,a
        push hl
        ld l,(iy+2)
        ld h,(iy+3)
        add hl,de
        ex de,hl
        pop hl
        djnz .n
        ret
.free:  ld a,c
        add a,6
        ld c,a
        ld a,16
        add de,a
        jr .n
R_SHOT  EQU 9 - 6               ; the routine alone, less this hook's way in and out
shotcost:
        db 5,61                 ; R of a list, of a shot, time of a shot in units of 4 T
        dw 124
        db 5,92
        dw 190
        db 4,154 & 127
        dw 310

; ------------------------------------------------------------ the copy
commit: call beam
        ld (V_LAST),hl
        ld a,(V_HALF)           ; patterns from here on
        srl a
        jr nc,.even
        or 0x80
.even:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        xor a
        ld (V_NS),a
        ld (V_PAT),a
        ld hl,ATTR
        ld (V_AP),hl
        ld a,(V_N)
        or a
neg_figs:
        jr z,.shots
        ld b,a
        ld iy,LIST
.fig:   push bc
        call figure
        pop bc
        ld de,8
        add iy,de
        djnz .fig
        nextreg 0x52,10
.shots: ld a,(V_PH)
        dec a
neg_shots:
        call z,shotspr
        ld a,(SITE_LOCAL_VAR_PLAYER)
        call ground
        ld (V_G1),a
        ld a,(SITE_LOCAL_VAR_JEEP)
        call ground
        ld (V_G2),a
; the lines the original would have taken: V_OWE / 57, as x 1150 / 65536, and its own copy
        ld hl,(V_OWE)
        ld d,l
        ld e,0x7E
        mul d,e
        ld c,d
        ld b,0
        ld d,h
        ld e,0x7E
        mul d,e
        push hl
        ex de,hl
        add hl,bc
        pop de
        push de
        ld d,e
        ld e,4
        mul d,e
        add hl,de
        ld a,h
        pop de
        ld e,4
        mul d,e
        add de,a
        ld hl,T_COPY
        add hl,de
        ld (V_BUD),hl
; when: the last time the beam is out of the picture that still lets the copy end before the original's
.look:  call tick
        call neg_beam
        jr nc,.look
        ld de,LINES + 70
        ld hl,(V_ACC)
        add hl,de
        ld de,(V_BUD)
        or a
        sbc hl,de
        jr nc,.go               ; no time for another frame
.miss:  call tick               ; let this one pass
        call neg_beam
        jr c,.miss
        jr .look
.go:    ld hl,V_G
        ld a,(V_G1)
        cp (hl)
        ld (hl),a
        ld l,1
        call nz,papers
        ld hl,V_G + 1
        ld a,(V_G2)
        cp (hl)
        ld (hl),a
        ld l,2
        call nz,papers
neg_commit:
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,0x57               ; not-address: the sprite attribute port
        ld hl,ATTR
        ld a,(V_NS)
        ld e,a
        or a
        jr z,.hide
.at:    outi
        outi
        outi
        outi
        outi
        dec e
        jr nz,.at
.hide:  ld a,(V_NS)
        ld b,a
        ld a,(V_OLD)
        sub b
        jr c,.none
        jr z,.none
        ld e,a
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,.h
.none:  ld a,(V_NS)
        ld (V_OLD),a
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,1
        ld (V_SP),sp            ; the picture
        ld hl,(SITE_LOCAL_VAR_VIEW)
        ld sp,SITE_LOCAL_TABLE_LINES
        ld a,192
.line:  ld bc,8                 ; 24 of a line's 32 bytes are on show
        add hl,bc
        pop de
        DUP 24
        ldi
        EDUP
        dec a
        jp nz,.line
        ld sp,(V_SP)
        ld a,(V_HALF)           ; the other half next
        xor HALF
        ld (V_HALF),a
        xor a
        ld (V_N),a
        ld hl,LIST
        ld (V_LP),hl
        ld hl,WIN3
        ld (V_CUTP),hl
        ld hl,CUTREC
        ld (V_CUTR),hl
        ld hl,V_PH
        ld a,(hl)
        or a
        jr z,.ph
        ld (hl),2
.ph:
neg_r:  ld a,R_COPY
        call radd
neg_pay:
.pay:   call tick               ; the time that is left
        ld de,(V_BUD)
        or a
        sbc hl,de
        jr c,.pay
        ld (V_ACC),hl
        ld hl,0
        ld (V_OWE),hl
        ret
neg_beam:
        ld hl,(V_LAST)          ; carry: the beam is in the border below the picture
        ld de,-192
        add hl,de
        ret nc
        ld de,-(300 - 192)
        add hl,de
        ccf
        ret
T_COPY  EQU 434
R_COPY  EQU (10182 - 2) & 127

; ground: A = a figure's line from the foot -> A = the paper there (paper + 8 x bright) from the game's own list of strips,
; 24 colours each
ground: ld c,a
        ld hl,(SITE_LOCAL_VAR_COLOUR_LIST)
        ld a,(SITE_LOCAL_VAR_COLOUR_ROW)
        or a
        jr z,.new
        ld b,a                  ; a new one on its way down: lines that have it
        ld a,192
        sub b
        and 0xF8
        ld b,a
        ld a,191 + 12
        sub c
        cp b
        jr c,.new
        dec hl
        dec hl
        dec hl
        dec hl
.new:   dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)
        ld a,d
        or e
        jr nz,.s
        ld a,(SITE_LOCAL_VAR_AREA)      ; none yet: the area's first
        dec a
        and 3
        swapnib
        add a,a
        ld de,SITE_LOCAL_COLOUR_AREAS
        add de,a
.s:     ld hl,12
        add hl,de
        ld a,(hl)
        rrca
        rrca
        rrca
        and 15
        ret

; papers: A = the ground's paper -> the reserved palette entries whose byte in GROUND2 is L (1 or 2: whose)
papers: ld h,a
        ld a,l
        ld (V_WHO),a
        ld a,h
        add a,a
        ld de,PAPERS
        add de,a
        ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        ld b,a
        ld a,(V_WHO)
        ld d,a
        nextreg 0x43,0x20
        ld hl,GROUND2
        ld e,2
        call .row
        nextreg 0x43,0
        ret
.row:   ld a,(hl)
        inc hl
        cp d
        jr nz,.n
        ld a,e
        nextreg 0x40,a
        ld a,c
        nextreg 0x44,a
        ld a,b
        nextreg 0x44,a
.n:     ld a,e
        add a,16
        ld e,a
        jr nc,.row
        ret

; ---- a figure's pieces of 16 x 16
figure: ld l,(iy+4)
        ld h,(iy+5)
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (V_PAL),a
.p:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        nextreg 0x52,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld a,(iy+3)             ; the rows of it on show
        sub b
        jr c,.skip
        jr z,.skip
        ld (V_RW),a
        ld a,(V_PAT)
        cp HALF
        jr nc,.drop
        ld a,(V_NS)
        cp MAXSPR
        jr nc,.drop
        push bc
        ex de,hl
        ld c,0x5B               ; not-address: the pattern port
        ld a,(V_RW)
        cp 16
        jr c,.part
        call send
.sent:  pop bc
        call sprite
.skip:  pop hl
        pop bc
        djnz .p
        ret
.drop:  ld hl,V_DROP
        inc (hl)
        jr .skip
.part:  ld e,a
        ld d,a
.r:     DUP 8
        outi
        EDUP
        dec e
        jr nz,.r
        ld a,16
        sub d
        ld e,a
        xor a
.z:     DUP 8
        out (0x5B),a
        EDUP
        dec e
        jr nz,.z
        jr .sent

send:   DUP 128
        outi
        EDUP
        ret

; sprite: C, B = the piece's x and y in the image -> its five bytes; the next pattern
sprite: ld hl,(V_AP)
        ld a,(iy+0)
        add a,c
        ld (hl),a
        inc hl
        ld a,(iy+1)
        adc a,0
        and 1
        ld c,a                  ; x bit 8
        ld a,(iy+2)
        add a,b
        ld (hl),a
        inc hl
        ld a,(iy+6)
        adc a,0
        and 1
        or 0x80
        ld b,a                  ; y bit 8, 4-bit pattern
        ld a,(V_PAL)
        or c
        ld (hl),a
        inc hl
        ld a,(V_HALF)
        ld c,a
        ld a,(V_PAT)
        add a,c
        srl a
        jr nc,.ev
        set 6,b
.ev:    or 0xC0
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld (V_AP),hl
        ld hl,V_PAT
        inc (hl)
        ld hl,V_NS
        inc (hl)
        ret

; ---- the shots of the game's three lists: fixed patterns, all in the shots' palette
shotspr:
        ld ix,SITE_LOCAL_SHOTS_OWN_COUNT
        ld hl,SITE_LOCAL_SHOTS_OWN
        ld de,(2 * HALF) << 8 | PAL_SHOT
        call .list
        ld ix,SITE_LOCAL_SHOTS_ENEMY_COUNT
        ld hl,SITE_LOCAL_SHOTS_ENEMY
        inc d
        call .list
        ld ix,SITE_LOCAL_SHOTS_HOMING_COUNT
        ld hl,SITE_LOCAL_SHOTS_HOMING
        inc d
.list:  ld a,(ix+0)
        or a
        ret z
        ld b,a
.n:     ld a,(hl)
        inc hl
        inc a
        jr nz,.s
        inc hl
        inc hl
        inc hl
        jr .n
.s:     dec a
        push bc
        ld c,a
        ld a,(V_NS)
        cp MAXSPR
        jr nc,.full
        inc a
        ld (V_NS),a
        ld iy,(V_AP)
        ld a,c                  ; x in steps of 2 dots; the pattern has a margin of one dot
        ld c,0
        add a,a
        rl c
        sub 1
        jr nc,.x
        ld a,c                  ; a borrow from bit 8 (x = 0: off the left)
        xor 1
        ld c,a
        ld a,255
.x:     ld (iy+0),a
        ld a,e
        or c
        ld (iy+2),a
        ld a,(hl)               ; line
        add a,31
        ld (iy+1),a
        inc hl
        ld b,(hl)               ; direction
        ld a,d
        cp 2 * HALF + 2
        jr c,.fix
        ld a,b
        and 15
        add a,d
.fix:   srl a
        ld c,0x80
        jr nc,.ev
        ld c,0xC0
.ev:    or 0xC0
        ld (iy+3),a
        ld (iy+4),c
        ld bc,5
        add iy,bc
        ld (V_AP),iy
        inc hl
        jr .z
.full:  inc hl
        inc hl
.z:     inc hl
        pop bc
        djnz .n
        ret
PAL_SHOT EQU 0x40

; ------------------------------------------------------------ the tape's blocks from Next memory
tape:   ld a,(SITE_LOCAL_VAR_AREA)
        cp 3
        ld a,PG_TAPE
        jr c,.p
        add a,4
.p:     ld de,0x0408            ; four pages; bank 4 is pages 8 and 9
.c:     nextreg 0x51,a
        inc a
        push af
        ld a,e
        nextreg 0x56,a
        inc e
        ld a,e
        cp 10                   ; then bank 6: 12 and 13
        jr nz,.s
        ld e,12
.s:     push de
        ld hl,0x2000            ; not-address: slot 1 of the memory map
        ld de,0xC000            ; not-address: slot 6 of the memory map
        ld bc,0x2000            ; not-address: size of a page
        ldir
        pop de
        pop af
        dec d
        jr nz,.c
        nextreg 0x57,13         ; what the loader does with the end of the second block
        ld hl,0xFDB0            ; not-address: in bank 6 at 0x3DB0
        ld de,SITE_LOCAL_TAPE_NAME_A
        ld bc,200
        ldir
        ld hl,0xFE78            ; not-address: in bank 6 at 0x3E78
        ld de,SITE_LOCAL_TAPE_NAME_B
        ld bc,180
        ldir
        ld hl,0xFF2C            ; not-address: in bank 6 at 0x3F2C
        ld de,SITE_LOCAL_TAPE_NAME_C
        ld bc,45
        ldir
        ret
page_end:
        ASSERT page_end <= ATTR

; ============================================================ setup, run once from the loader's stub
        ORG SETUP_ORG
setup:  ld hl,stub1_img
        ld de,SITE_LOCAL_FREE_STUB
        ld bc,stub1_end - stub1
        ldir
        nextreg 0x57,PG_FIX     ; the shots' patterns
        ld a,HALF               ; pattern 2 x HALF, always an even one
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,0xE000            ; not-address: slot 7 of the memory map
        ld d,NFIX
.f:     ld bc,128 << 8 | 0x5B
        otir
        dec d
        jr nz,.f
        nextreg 0x57,21         ; the stub's own page
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,palette
        ld b,0
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0
        nextreg 0x4B,0          ; dot 0 is see-through
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128
.h:     out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .h
        nextreg 0x15,0
        ret
stub1_img:                      ; the entries, then the palette: put here by the engine
        ds stub1_end - stub1
palette: ds 512
setup_end:

        SAVEBIN "swiv_stub1.bin",stub1,stub1_end - stub1
        SAVEBIN "swiv_stub2.bin",stub2,stub2_end - stub2
        SAVEBIN "swiv_page.bin",0,page_end
        SAVEBIN "swiv_setup.bin",setup,setup_end - setup

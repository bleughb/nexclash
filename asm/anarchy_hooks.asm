; Anarchy (Hewson / Rack It 1987, 48K game on a 128K): tank, machines, boxes and shots as hardware sprites in their own colours.
; Engine nexclash/anarchy.py, facts games/anarchy.md, places docs/sites/anarchy.json (SITE_* names).
;
; The game works in its interrupt handler, two frames a pass: in the first frame it draws ten records of figures into spare cells,
; in the second it puts those cells on the screen right after the interrupt. The build leaves the cells out:
;   h_begin   the pass over the records begins: nothing is waiting any more
;   h_latch   a figure's place and picture; its four patterns go into the half of its slots that is not on show. The time and R of
;             the cells the original draws are given back: cells it would have had to make first cost more, so v_stamp knows them
;   h_show    the made cells go to the screen: the waiting figures are shown with them (before the first line of the picture)
;   h_first   a new room stands behind the closed curtain: the same without an interrupt
;   h_settle  made cells nobody stands in go back to the room: one may be a block again, so the figures are cut again
;   h_recut   the colours have changed: a figure is cut where the ink is the paper, and at blocks and the panel, as the original's is
;   h_off     another part of the room comes in, or the page is cleared: no figures
;
; Memory: this page is always in slot 1 (RAM; the game never reads or runs 0x2000-0x3FFF). Slot 0 holds the pictures only while
; interrupts are off. Hooks that run with interrupts on work figure by figure and keep clear of the interrupt's line, so that none is lost.
; Speed: work at 28 MHz, the original's time is waited out at the caller's speed; what a hook took too much the next one waits less.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_ART  EQU 26                  ; not-address: the pictures, 256 bytes each: 18 lines of 9 bytes
FIGS    EQU 10                  ; records, sprites a record: 4
RECORD  EQU 15                  ; not-address: bytes of a record
ATTR    EQU 0x58                ; not-address: high byte of the colour cells
GUARD   EQU 222                 ; not-address: from this line to 249 no figure is begun: the interrupt comes at 248
BLOCK   EQU 0x0C                ; not-address: cell codes from here to PANEL stand in front
PANEL   EQU 0x2A                ; not-address: codes above it are made cells
MARKS   EQU 0xE700              ; not-address: the made cells' list, 16 bytes a code; byte 4: a figure stands in it
; an entry: shown half then waiting half, 8 bytes each
ON      EQU 0
PIC     EQU 1
XLO     EQU 2
YLO     EQU 4
SIG     EQU 6
NEXT    EQU 8
; T at 3.5 MHz the hooks take of their own. What h_show takes is less than the original's copies of the figures' cells
COST_BEGIN EQU 370
COST_LATCH EQU 1500
COST_CELL  EQU 26
COST_MAKE  EQU 1150            ; patterns copied
COST_CUT   EQU 2800            ; patterns cut (measured: 3,780 T a latch in the middle case, 1,500 of them the latch's)

        ORG ORGP
code:
; ---- the pass over the records begins (interrupts off) ----
h_begin: push af
        push bc
        push de
        push hl
        ld a,r
        ld (v_r),a
        HLIB_SPEED_IN_ABC v_speed
        ld hl,figs+NEXT+ON
        ld de,16
        ld b,FIGS
        xor a
.p:     ld (hl),a
        add hl,de
        djnz .p
        call newpass
        inc a
        ld (v_new),a
        ld hl,(v_sweep)         ; stamps too old to mean anything go, so that a number can come again
        ld de,(v_pass)          ; E = this pass, D = the one before
        ld b,6
.s:     ld a,(hl)
        cp e
        jr z,.k
        cp d
        jr z,.k
        ld (hl),0
.k:     inc hl
        djnz .s
        ld a,h
        cp (stamps + 768) >> 8
        jr nz,.w
        ld hl,stamps
.w:     ld (v_sweep),hl
        ld hl,COST_BEGIN
        call owe
        HLIB_SPEED_OUT_A v_speed
        ld a,(v_r)
        ld l,a
        and 0x80
        ld h,a
        ld a,l
.neg_b: sub 12                  ; what stands before the read and behind the write, less the original's
        and 0x7F
        or h
        ld r,a
        pop hl
        pop de
        pop bc
        pop af
        ld iy,SITE_LOCAL_RECORDS
        jp SITE_LOCAL_COMPOSE_BEGIN+4

; the next pass number, 1-255; the one before beside it. A = 0 at the end
newpass: ld a,(v_pass)
        ld (v_pass+1),a
        inc a
        jr nz,.n
        inc a
.n:     ld (v_pass),a
        xor a
        ret

; HL more T to make good
owe:    ld de,(v_debt)
        add hl,de
        bit 7,h
        jr nz,.s
        bit 6,h                 ; never more than 16,383
        jr z,.s
        ld hl,0x3FFF            ; not-address: as above
.s:     ld (v_debt),hl
        ret

; ---- a figure: IY = its record, B = first column shown, C = how many (interrupts off, SP in the game's table) ----
; A, F, BC, DE, HL and the second BC, DE, HL are free here and behind it; the second AF is not
h_latch: pop de                 ; E = rows of cells
        ld sp,(SITE_LOCAL_FIGURE_SP)
        ld a,r
        ld (v_r),a
        ld a,e
        ld (v_rows),a
        ld (v_cols),bc          ; C columns, B first
        HLIB_SPEED_IN_SP
        push ix
        call times
        call place
        ld (ix+ON),1
        call cuts
        ld (ix+SIG),l
        ld (ix+SIG+1),h
        call choose
        pop ix
        ld de,COST_LATCH
        ld hl,(v_cutcost)
        add hl,de
        call owe                ; HL = all that is owed
        ex de,hl
        ld hl,(v_t)
        or a
        sbc hl,de
        jr nc,.wait
        ex de,hl                ; more than the original took: the next hook's
        xor a
        sub e
        ld l,a
        ld a,0
        sbc a,d
        ld h,a
        cp 0x20                 ; not-address: 8,192 T: never more than that
        jr c,.d
        ld hl,0x1FFF            ; not-address: as above
.d:     ld (v_debt),hl
        ld hl,0
        jr .go
.wait:  ld a,l
        and 31
        cpl
        inc a                   ; what the loop cannot wait stays as a little too much waited
        ld e,a
        ld d,0xFF
        or a
        jr nz,.r
        ld d,a
.r:     ld (v_debt),de
        ld b,5                  ; rounds of 32 T
.s:     srl h
        rr l
        djnz .s
.go:    HLIB_SPEED_OUT_SP
        ld a,h
        or l
        jr z,.out
.neg_time:
.loop:  dec hl                  ; 6 4 4 4 4 10
        nop
        nop
        ld a,h
        or l
        jp nz,.loop
.out:   ld a,(v_r)
        ld l,a
        and 0x80
        ld h,a
        ld a,(v_rsum)
.neg_r: add a,l
        and 0x7F
        or h
        ld r,a
        ret

; the original's T and R from here on, by the kind of every cell: v_t, v_rsum
times:  ld a,(iy+6)             ; row
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(v_cols+1)
        ld e,a
        ld d,0
        add hl,de
        ld a,h
        and 3                   ; the map is 768 cells
        ld h,a
        push hl
        exx
        pop hl
        ld bc,180 + 20          ; T: up to the first column, and the way out
        ld de,R0                ; E = R
        exx
        ld de,32
        ld a,(v_cols)
        ld c,a
.col:   push hl
        ld a,(v_rows)
        ld b,a
.cell:  push hl
        ld a,h
        add a,SITE_LOCAL_MAP >> 8
        ld h,a
        ld a,(hl)
        pop hl
        cp PANEL
        jr nc,.made
        cp BLOCK
        push hl
        ld hl,38 + 67 + 29
        ld a,5 + 6 + 4
        jr nc,.sum
        pop hl
        push hl
        call stampat
        ld a,(v_pass)
        cp (hl)
        jr z,.made2             ; another figure of this pass has made it
        ld a,(v_pass+1)
        cp (hl)
        jr z,.made2             ; it is still there from the last one
        ld a,(v_pass)
.neg_stamp: ld (hl),a
        ld hl,38 + 363 + 458 + 29
        ld a,5 + 46 + 77 + 4
        jr .sum
; a cell the build has made (a burst's): the original's mark that a figure stands in it, or the copy frees it under the figure
.made:  jr z,.nomark            ; the panel's code has no list entry
        push hl
        ld l,a
        and 0x0F
        add a,MARKS >> 8
        ld h,a
        ld a,l
        and 0xF0
        or 4
        ld l,a
.neg_mark:
        ld (hl),0xFF
        pop hl
.nomark: push hl
        call stampat
.made2: ld a,(v_pass)
        ld (hl),a
        ld hl,26 + 458 + 29
        ld a,3 + 77 + 4
.sum:   push hl
        exx
        pop hl
        add hl,bc
        ld b,h
        ld c,l
        add a,e
        ld e,a
        ld hl,(v_debt)          ; its share of this hook's own work
        push de
        ld de,COST_CELL
        add hl,de
        ld (v_debt),hl
        pop de
        exx
        pop hl
        add hl,de
        ld a,h
        and 3
        ld h,a
        djnz .cell
        pop hl
        inc hl
        exx
        ld hl,24 + 32
        add hl,bc
        ld b,h
        ld c,l
        ld a,3 + 5
        add a,e
        ld e,a
        exx
        dec c
        jp nz,.col
        exx
        ld (v_t),bc
        ld a,e
        ld (v_rsum),a
        exx
        ret
R0      EQU 28 + 2 + 121        ; not-address: the way in and out; the last number: what LD A,R above and the end add themselves

; HL = cell 0-767 -> HL = its stamp (A lost)
stampat: ld a,h
        add a,stamps >> 8
        ld h,a
        ret

; IY = the record -> IX = the waiting half of its entry, filled
place:  push iy
        pop hl
        ld de,-SITE_LOCAL_RECORDS
        add hl,de
        ld a,l                  ; 0, 15, ... 135 -> 0-9
        ld b,0xFF
.n:     inc b
        sub RECORD
        jr nc,.n
        ld a,b
        ld (v_fig),a
        call entry
        ld de,NEXT
        add ix,de
        ld a,(iy+9)             ; the picture: the record's list, by the way it looks, then the frame
        and 0x0E
        ld l,(iy+0)
        ld h,(iy+1)
        add a,l
        ld l,a
        jr nc,.h
        inc h
.h:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        ld a,(iy+2)
        or a
        jr z,.f0
.f:     add hl,bc
        dec a
        jr nz,.f
.f0:    ex de,hl                ; DE = its address
        ld hl,picks
        ld b,NPIC
.q:     ld a,(hl)
        inc hl
        cp e
        jr nz,.qn
        ld a,(hl)
        cp d
        jr z,.is
.qn:    inc hl
        djnz .q
.is:    ld a,NPIC               ; not in the table: number NPIC, an empty picture
        sub b
        ld (ix+PIC),a
        ld a,(SITE_LOCAL_SCROLL)
        add a,a
        ld e,a
        ld a,(iy+4)
        sub e
        ld e,(iy+3)
        call dots
.neg_x: dec hl                  ; the pictures have a dot of room on every side
        ld (ix+XLO),l
        ld (ix+XLO+1),h
        ld a,(iy+6)
        ld e,(iy+5)
        call dots
        dec hl
        ld (ix+YLO),l
        ld (ix+YLO+1),h
        ret

; A = cells (signed), E = its eighths in the top bits -> HL = dots
dots:   ld l,a
        rla
        sbc a,a
        ld h,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        add hl,hl
        add hl,hl
        add hl,hl
        or l
        ld l,a
        ret

; A = figure -> IX = its entry
entry:  add a,a
        add a,a
        add a,a
        add a,a
        ld ixl,a
        ld ixh,figs >> 8
        ret

; the half of its patterns figure v_fig shows: v_half = 0 or 40
shownhalf: ld a,(v_fig)
        ld e,a
        ld d,0
        ld hl,halves
        add hl,de
        ld a,(hl)
        ld (v_half),a
        ret

; IX = half of an entry with its cuts: v_half = the half that holds its patterns; they are made only if neither half has them
choose: call key
        call shownhalf
        call has
        ret z
        ld a,(v_half)
.neg_half: xor FIGS * 4
        ld (v_half),a
        call has
        ret z
make:   push hl                 ; into the half v_half
        ld de,v_key
        ex de,hl
        ld bc,4
        ldir
        pop hl
        ld l,(ix+SIG)
        ld h,(ix+SIG+1)
        jp upload

; IX = half of an entry -> v_key: what its patterns depend on
key:    ld a,(ix+PIC)
        ld (v_key),a
        ld l,(ix+SIG)
        ld h,(ix+SIG+1)
        ld (v_key+1),hl
        ld a,h
        or l
        jr z,.k                 ; not cut: its place does not matter
        ld a,(ix+XLO)
        and 7
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(ix+YLO)
        and 7
        or l
.k:     ld (v_key+3),a
        ret

; Z: the half v_half of figure v_fig holds v_key. HL = its key
has:    ld hl,0                 ; not yet cut or made: what this hook has written
        ld (v_cutcost),hl
        ld a,(v_fig)
        add a,a
        add a,a
        ld l,a
        ld a,(v_half)
        add a,l
        ld l,a
        ld h,keys >> 8
        push hl
        ld de,v_key
        ld b,4
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc hl
        inc de
        djnz .c
.no:    pop hl
        ret

; IX = half of an entry -> HL = 16 bits, 4 rows of 4 cells from the top left, set where the figure is behind something
cuts:   ld l,(ix+XLO)
        ld h,(ix+XLO+1)
        call cells
        ld c,a
        ld l,(ix+YLO)
        ld h,(ix+YLO+1)
        call cells
        ld b,a                  ; B = row, C = column of the first cell
        exx
        ld hl,0
        exx
        ld e,4
.row:   ld a,b
        cp 24
        jr nc,.norow
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push bc
        ld d,4
.cell:  ld a,c
        cp 32
        jr nc,.open
        push hl
        or l
        ld l,a
        ld a,h
        add a,SITE_LOCAL_MAP >> 8
        ld h,a
        ld a,(hl)
        cp BLOCK
        jr c,.floor
        cp PANEL + 1
.neg_block: jr c,.cut
.floor: ld a,h
        add a,ATTR - (SITE_LOCAL_MAP >> 8)
        ld h,a
        ld a,(hl)
        rrca
        rrca
        rrca
        xor (hl)
        and 7
.neg_ink: jr nz,.pop
.cut:   pop hl
        scf
        jr .put
.pop:   pop hl
.open:  or a
.put:   exx
        adc hl,hl
        exx
        inc c
        dec d
        jr nz,.cell
        pop bc
.nextrow: inc b
        dec e
        jr nz,.row
        exx
        push hl
        exx
        pop hl
        ld a,(ix+XLO)           ; 18 dots: the fourth cell only from the seventh dot
        and 7
        cp 7
        jr z,.c4
        ld a,l
        and 0xEE
        ld l,a
        ld a,h
        and 0xEE
        ld h,a
.c4:    ld a,(ix+YLO)
        and 7
        cp 7
        ret z
        ld a,l
        and 0xF0
        ld l,a
        ret
.norow: exx
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        exx
        jr .nextrow

cells:  sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld a,l
        ret

; IX = half of an entry, HL = its cuts, v_fig, v_half: the four patterns
upload: ld a,(v_fig)
        add a,a
        add a,a
        ld e,a
        ld a,(v_half)
        add a,e
        srl a                   ; two patterns a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        nextreg 0x50,PG_ART
        ld a,h
        or l
        jr nz,.cut
        ld bc,COST_MAKE
        ld (v_cutcost),bc
        ld h,(ix+PIC)
        ld l,a
        ld de,1                 ; rows of nine bytes
        jp put
.cut:   push hl
        ld h,(ix+PIC)
        ld l,0
        ld de,buffer
        ld a,18                 ; lines
.copy:  REPT 9
        ldi
        ENDR
        ex de,hl
        ld bc,7
        add hl,bc
        ex de,hl
        dec a
        jp nz,.copy
        ld hl,COST_CUT
        ld (v_cutcost),hl
        ld a,(ix+YLO)           ; the first cell: up to seven lines above, up to seven dots to the left
        and 7
        swapnib
        neg
        ld l,a
        ld h,buffer >> 8
        or a
        jr z,.top
        dec h
.top:   ld a,l
        add a,buffer & 0xFF
        ld l,a
        jr nc,.nc
        inc h
.nc:    ld a,(ix+XLO)
        and 7
        ld (v_side),a
        inc a
        srl a                   ; bytes to the left, a half one counted whole
        ld e,a
        ld d,0
        or a
        sbc hl,de               ; there the lines before end, which are empty
        pop de                  ; the cuts
        ld c,4
.row:   push hl
        ld b,4
.cell:  sla e
        rl d
        call c,clear
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .cell
        pop hl
        ld a,l
        add a,128
        ld l,a
        jr nc,.nh
        inc h
.nh:    dec c
        jr nz,.row
        ld hl,buffer
        ld de,8                 ; rows of sixteen
        ; fall into put

; HL = lines of dots, DE = from the ninth byte of a line to the next: four patterns of 16 lines, 8 bytes each
put:    ld bc,0x005B            ; not-address: the patterns' port
        push hl
        REPT 16
        REPT 8
        outinb
        ENDR
        add hl,de
        ENDR
        ex (sp),hl
        ld a,l
        add a,8
        ld l,a
        push de
        ld a,e
        add a,7
        ld e,a
        xor a
        REPT 16
        outinb
        REPT 7
        out (0x5B),a            ; not-address: the patterns' port
        ENDR
        add hl,de
        ENDR
        pop de
        pop hl                  ; line 16
        push hl
        REPT 2
        REPT 8
        outinb
        ENDR
        add hl,de
        ENDR
        call zeros
        pop hl
        ld a,l
        add a,8
        ld l,a
        ld a,e
        add a,7
        ld e,a
        ld bc,0x005B            ; not-address: the patterns' port
        xor a
        REPT 2
        outinb
        REPT 7
        out (0x5B),a            ; not-address: the patterns' port
        ENDR
        add hl,de
        ENDR
        call zeros
        nextreg 0x50,0xFF
        ret
zeros:  ld b,14                 ; lines
        xor a
.z:     REPT 8
        out (0x5B),a            ; not-address: the patterns' port
        ENDR
        djnz .z
        ret

; HL = the first byte of a cell in the buffer, 16 bytes a line: 8 dots of 8 lines go. HL, BC, DE stay
clear:  push hl
        push bc
        push de
        ld b,8
        ld a,(v_side)
        rrca
        jr c,.odd
        ld de,13
        xor a
.e:     ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        add hl,de
        djnz .e
        jr .ret
.odd:   ld de,12                ; it begins in the middle of a byte
.o:     ld a,(hl)
        and 0xF0
        ld (hl),a
        xor a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld a,(hl)
        and 0x0F
        ld (hl),a
        add hl,de
        djnz .o
.ret:   pop de
        pop bc
        pop hl
        ret

; ---- the made cells go to the screen, right after the interrupt (interrupts off) ----
h_show: call show
        jp SITE_LOCAL_BLIT
; ---- the first picture of a new room, behind the closed curtain ----
h_first: call show
        jp SITE_LOCAL_OPEN
; ---- made cells nobody stands in go back to the room, right behind the copy: a burst out cell may be a block again, and the
; outline of a figure beside it, which the original never had in that cell, must go behind it ----
h_settle: ld a,(SITE_LOCAL_MADE_COUNT)
        and a
        jp z,SITE_LOCAL_SETTLE  ; no burst: the usual case, 27 T more than the original
        ld (v_made),a
        call SITE_LOCAL_SETTLE
        push af
        push hl
        ld a,(v_made)
        ld hl,SITE_LOCAL_MADE_COUNT
        cp (hl)
        pop hl
        jr z,.none              ; nothing was freed (the build's only made cells are bursts)
        pop af
.neg_settle:
        jp recut
.none:  pop af
        ret

show:   push af
        push bc
        push de
        push hl
        push ix
        exx
        push bc
        push de
        push hl
        exx
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        ld a,(v_new)
        or a
        jr nz,.new
        call newpass            ; nothing was made: the cells of the last pass are free now
        jr .out
.new:   xor a
.f:     ld (v_fig),a
        call entry
        ld a,(ix+NEXT+ON)
        or a
        jr nz,.on
        ld a,(ix+ON)
        or a
        call nz,hide
        jr .next
.on:    ld de,NEXT
        add ix,de
        call cuts               ; the colours may have changed since
        ld a,l
        cp (ix+SIG)
        jr nz,.other
        ld a,h
        cp (ix+SIG+1)
        jr z,.same
.other: ld (ix+SIG),l
        ld (ix+SIG+1),h
.same:  call choose
        push ix
        pop hl
        ld (ix+ON),0
        ld d,h
        ld a,l
        sub NEXT
        ld e,a
        push de
        ld bc,NEXT
        ldir
        pop ix
        ld (ix+ON),1
        ld a,(v_fig)
        ld e,a
        ld d,0
        ld hl,halves
        add hl,de
        ld a,(v_half)
        ld (hl),a
        call attrs
.next:  ld a,(v_fig)
        inc a
        cp FIGS
        jr nz,.f
        xor a
        ld (v_new),a
.out:   HLIB_SPEED_OUT_SP
        pop af
        jp po,.di
        ei
.di:    exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; IX = the entry of figure v_fig: its four sprites
attrs:  ld a,(v_fig)
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld e,a
        ld a,(v_half)
        add a,e
        srl a
        or 0xC0                 ; shown, with the fifth byte
        ld (v_pat),a
        ld a,(v_fig)            ; record 0 is the player, whatever picture the game takes for him: with two ways held at once it
        or a                    ; reads past his list and gets a hunter's
.neg_me: jr z,.kind             ; his palette row is 0
        ld hl,kinds
        ld a,(ix+PIC)
        add a,l
        ld l,a
        ld a,(hl)
.kind:  ld (v_kind),a
        ld l,(ix+YLO)
        ld h,(ix+YLO+1)
.neg_y: ld de,32                ; not-address: the border
        add hl,de
        call twospr
        ld de,16
        add hl,de
twospr: push hl
        ex de,hl                ; DE = y
        ld l,(ix+XLO)
        ld h,(ix+XLO+1)
        ld bc,32
        add hl,bc
        xor a                   ; the left one: an even pattern
        call one
        ld bc,16
        add hl,bc
        ld a,0x40               ; the right one: the odd half of the slot
        call one
        ld hl,v_pat
        inc (hl)
        pop hl
        ret
one:    ld (v_odd),a
        ld a,l
        out (0x57),a            ; not-address: the attributes' port
        ld a,e
        out (0x57),a            ; not-address: as above
        ld a,h
        and 1
        ld c,a
        ld a,(v_kind)
        or c
        out (0x57),a            ; not-address: as above
        ld a,(v_pat)
        out (0x57),a            ; not-address: as above
        ld a,d
        and 1
        ld c,a
        ld a,(v_odd)
        or c
        or 0x80
        out (0x57),a            ; not-address: as above
        ret

; IX = the entry of figure v_fig: none
hide:   ld (ix+ON),0
        ld a,(v_fig)
        add a,a
        add a,a
        ld b,4
.h:     nextreg 0x34,a
.neg_hide: nextreg 0x38,0
        inc a
        djnz .h
        ret

; ---- no figures ----
h_wipe: call sprites_off
        jp SITE_LOCAL_BLIT
h_clear: call sprites_off
        ld hl,HW_ATTR
        jp SITE_LOCAL_PAGE_CLEAR+3

sprites_off:    push af
        push bc
        push de
        push hl
        push ix
        HLIB_IFF_DI
        push af
        xor a
.f:     ld (v_fig),a
        call entry
        ld (ix+NEXT+ON),0
        call hide
        ld a,(v_fig)
        inc a
        cp FIGS
        jr nz,.f
        xor a
        ld (v_new),a
.neg_off:
        call newpass
        call newpass            ; every made cell is free
        pop af
        jp po,.di
        ei
.di:    pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the colours have changed: before or behind the game's own routine ----
h_column: call recut
        jp SITE_LOCAL_COLUMN
h_colour: call SITE_LOCAL_COLUMNFULL
        jp recut
h_open: call SITE_LOCAL_ROW_OPEN
        jp recut
h_close: call SITE_LOCAL_ROW_CLOSE
        jp recut
h_end:  call recut
        jp SITE_LOCAL_PANEL
h_flash: call recut
        jp SITE_LOCAL_FLASH_NEXT

recut:  push af
        push bc
        push de
        push hl
        push ix
        exx
        push bc
        push de
        push hl
        exx
        ld b,FIGS
        ld ix,figs
.neg_recut:
.f:     ld a,(ix+ON)
        or a
        call nz,again
        ld de,16
        add ix,de
        djnz .f
        exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; figure FIGS - B, on show: patterns again if other cells are cut now. A pattern on show is written over: a dot is as before or as wanted
again:  push bc
        HLIB_IFF_DI
        push af
        jp po,.go
.wait:  ei                      ; interrupts stay on until it is clear that none is near: one that is goes first
        call line
        ld a,h
        or a
        jr nz,.far
        ld a,l
.neg_guard: sub GUARD
        cp 250 - GUARD
        jr c,.wait
.far:   di
.go:    HLIB_SPEED_IN_SP
        ld a,(ix+ON)            ; the handler may have taken it away
        or a
        jr z,.done
        ld a,ixl
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (v_fig),a
        call cuts
        ld a,l
        cp (ix+SIG)
        jr nz,.other
        ld a,h
        cp (ix+SIG+1)
        ld bc,110               ; T to look
        jr z,.cost
.other: ld (ix+SIG),l
        ld (ix+SIG+1),h
        call key
        call shownhalf
        call has
        call nz,make
        ld hl,(v_cutcost)
        ld bc,200               ; T to look
        add hl,bc
        ld b,h
        ld c,l
.cost:  ld h,b
        ld l,c
        call owe
.done:  HLIB_SPEED_OUT_SP
        pop af
        pop bc
        ret po
        ei
        ret

; HL = the video line
line:   ld bc,HW_PORT_NEXT_REG_SELECT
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
        ret

v_speed: db 0
v_new:  db 0
v_made: db 0
v_pass: db 2, 1                 ; this pass, the one before
v_sweep: dw stamps
v_debt: dw 0
v_t:    dw 0
v_r:    db 0
v_rsum: db 0
v_cols: dw 0
v_rows: db 0
v_fig:  db 0
v_half: db 0
v_pat:  db 0
v_odd:  db 0
v_kind: db 0
v_side: db 0
v_cutcost: dw 0
v_key:  ds 4
halves: ds FIGS
NPIC    EQU 26
picks:  ds 2 * NPIC             ; the build stores the pictures' addresses
        ALIGN 32
kinds:  ds NPIC + 1             ; and their palette rows (the last: none), in one 32
        ALIGN 256
        ds 128                  ; what is cut above the picture lands here
buffer: ds 18 * 16              ; a picture of 18 x 18 dots, cut
        ds 14 * 16              ; and below it
        ALIGN 256
figs:   ds 16 * FIGS
        ALIGN 256
keys:   REPT 2 * FIGS           ; what each half's patterns were made of: picture, cuts, dots inside a cell
        db 0xFF,0,0,0
        ENDR
        ALIGN 256
stamps: ds 768                  ; the pass that last made a cell
colours: ds 512                 ; the sprites' palette: 16 rows of 16, 2 bytes a colour
regs:   ds 64                   ; the start-up registers
code_end:
; places the broken builds of the tests write to
go      EQU h_latch.go
neg_r   EQU h_latch.neg_r
neg_time EQU h_latch.neg_time
neg_stamp EQU times.neg_stamp
neg_x   EQU place.neg_x
neg_half EQU choose.neg_half
neg_block EQU cuts.neg_block
neg_ink EQU cuts.neg_ink
neg_y   EQU attrs.neg_y
neg_me  EQU attrs.neg_me
neg_hide EQU hide.neg_hide
neg_recut EQU recut.neg_recut
neg_b   EQU h_begin.neg_b
neg_off EQU sprites_off.neg_off
neg_mark EQU times.neg_mark
neg_settle EQU h_settle.neg_settle
neg_guard EQU again.neg_guard
        ASSERT code_end <= ORGP + 0x2000

; =============================== start-up, run once by the loader's stub ===============================
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x55,PG_HOOK
        nextreg 0x4B,0          ; colour 0 is clear
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,SETUP_WINDOW + colours - ORGP
        ld de,512
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        dec de
        ld a,d
        or e
        jr nz,.c
        nextreg 0x43,0x00
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x1C,2
        nextreg 0x19,0          ; sprites inside the picture only: nothing over the border
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the screen; a later record's figure over an earlier one's
        ret
setup_end:

        SAVEBIN "anarchy_code.bin",ORGP,code_end-ORGP
        SAVEBIN "anarchy_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

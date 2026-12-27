; Hydrofool (Faster Than Light 1987, 128K): the diver, his air, the creatures and the things as hardware sprites over the game's
; own clean rooms. Engine nexclash/hydrofool.py, facts games/hydrofool.md, sites docs/sites/hydrofool.json.
; The game composes its view in a buffer: rooms and figures by one plotter (0x8128), then the changed rectangle is copied to the
; screen. The plotter's inner loop (0x825D) goes through h_plot: a figure is kept beside the buffer as two bit planes (0 empty,
; 1 body, 2 inside, 3 outline) at its place on the byte grid, cut by all that the game plots over it afterwards; everything else
; is plotted as before. The copy (0x9CC2) goes through h_copy: the planes become sprite patterns, the rectangle is copied, and
; half way through it the new sprites take the old ones' place.
; Time: both hooks work at 28 MHz and then wait until the time of the original's loop has gone by (lib/hlib_pace.asm). An interrupt
; that falls into a hook runs at the game's own speed and is left out of the count (h_irq).
; Stubs: alt ROM image 1 (STUBS), the same bytes in the hooks' page, which they put into slot 1 for as long as a hook runs; the
; planes' page is in slot 0 then. The game runs in IM 2 when it plots or copies and its handler touches neither slot.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks
PG_PLANE EQU 27                                 ; not-address: 8K page of the figures' planes
STUBS   EQU 0x2100                              ; not-address: the hooks' place in alt ROM image 1
WORK    EQU 0x33E0                              ; not-address: 34 rows of 16: solid dots (0-7), ink (8-15) of the figure in hand
PAT     EQU 0x3800                              ; not-address: four pairs of pages: four dots of both planes -> two pattern bytes
KTAB    EQU 0x3700                              ; not-address: per picture: kind + 1, bit 7 = a ball; 0 = stays on the ULA
KPAT    EQU 0x3780                              ; not-address: per kind: high byte of its pair of pages
FIGS    EQU 0x37A0                              ; not-address: per figure 8 bytes: row, column, bytes, rows, kind, on the grid
FROW    EQU 0
FCOL    EQU 1
FWIDE   EQU 2
FROWS   EQU 3
FKIND   EQU 4
FGRID   EQU 5
NFIG    EQU 10                                  ; not-address: figures at most
HALF    EQU 64                                  ; not-address: sprites on show at most: a set; the other set is made meanwhile
BYTECON EQU 2                                   ; not-address: T a byte of the copy waits for the ULA
LOWCON  EQU 2                                   ; not-address: T a byte of a shifted picture waits for the ULA: ink and mask
T_PLOT  EQU 40                                  ; not-address: 1/16 lines: this hook's way in and out, taken off
T_COPY  EQU 40                                  ; not-address: the same of the copy

HLIB_PACE_NL EQU 311                            ; not-address: lines of a 128K frame
        DEFINE HLIB_PACE_CAP 960
HLIB_V_PACE EQU v_pace
        INCLUDE "lib/hlib_speed.asm"

        ; No interrupt is ever held off. The game's own writes port 7FFD, which puts the ROM back into slots 0 and 1: so h_irq takes it
        ; from before the hooks' page comes in until after it is gone. It tells by the stack whether the hook is on its way in or out
        ; (the game's stack: only the pages are put back) or at work (its own: the clock and the speed too).
        MACRO HOOKIN
        push hl
        ld hl,h_irq
        ld (SITE_LOCAL_VAR_VECTOR),hl
        pop hl
        nextreg 0x51,PG_HOOK
        ENDM
        MACRO HOOKOUT
        push hl
        ld hl,SITE_LOCAL_ROUTINE_INTERRUPT
        ld (SITE_LOCAL_VAR_VECTOR),hl
        pop hl
        nextreg 0x51,0xFF
        ENDM
        ; 28 MHz, the clock on, own stack, the planes' page. A, BC, DE, HL lost
        MACRO ENTER
        ld a,r
        ld (v_r),a
        ld (v_sp),sp
        HLIB_SPEED_IN_ABC v_speed
        call hlib_pace_open
        ld sp,HSTACK
        nextreg 0x50,PG_PLANE
        ENDM
        ; HL = the original's time in 1/16 lines: the wait, then all as it was but the registers
        MACRO LEAVE
        ld a,(v_speed)
        call hlib_pace_wait
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_A v_speed
        ENDM

; =============================== stubs: in the alt ROM and, the same bytes, in the hooks' page ===============================
        ORG STUBS
e_plot: HOOKIN
        jp h_plot
e_copy: HOOKIN
        jp h_copy
e_dark: push ix
        HOOKIN
        push af
        push bc
        push de
        push hl
        jp h_dark
e_lit:  HOOKIN
        push af
        push bc
        push de
        push hl
        jp h_lit
x_plot: HOOKOUT
        jp SITE_LOCAL_PLOT_END
x_copy: HOOKOUT
        jp SITE_LOCAL_COPY_END
x_dark: pop hl
        pop de
        pop bc
        pop af
        HOOKOUT
        ld a,(SITE_LOCAL_VAR_INK)
        jp SITE_LOCAL_ROOM_DARK + 5
x_lit:  pop hl
        pop de
        pop bc
        pop af
        HOOKOUT
        pop ix
        ret
; An interrupt inside a hook: the game's handler on the game's stack and at its speed, its time off the hook's clock. It lies here
; because the handler's page switch brings the ROM back: the same bytes lie there
h_irq:  push af
        push hl
        ld hl,0
        add hl,sp
        ld a,h
        cp SITE_LOCAL_VAR_SCREEN >> 8
        jr nc,.edge
        push bc
        push de
        call hlib_pace_hold
        HLIB_SPEED_OUT_A v_speed
        ld (v_isp),sp
        ld sp,(v_sp)
        call SITE_LOCAL_ROUTINE_INTERRUPT
        di
        nextreg 0x51,PG_HOOK
!neg_irq: nextreg 0x50,PG_PLANE
        ld sp,(v_isp)
        nextreg 0x07,3
        call hlib_pace_resume
        pop de
        pop bc
        pop hl
        pop af
        ei
        ret
.edge:  pop hl
        pop af
        call SITE_LOCAL_ROUTINE_INTERRUPT
        di
!neg_edge: nextreg 0x51,PG_HOOK
        ei
        ret
stubs_end:

; =============================== the hooks' page ===============================
; 0x825D: LD (0x826F),A and the plotter's loop: HL = place in the buffer, DE = mask (1 = solid), IX = ink, B bytes, C rows
h_plot: ld (SITE_LOCAL_VAR_STEP),a
        ld (v_to),hl
        ld (v_mask),de
        ld (v_ink),ix
        ld (v_rows),bc                          ; v_rows, v_wide
        ENTER
        ld a,(SITE_LOCAL_VAR_MODE)
        cp 1
        jr nz,.room
        call fresh
        ld a,(SITE_LOCAL_VAR_PICTURE)
        ld l,a
        ld h,KTAB >> 8
        ld a,(hl)
        or a
        jr z,.room
        ld (v_kind),a
!neg_fig: call figure
        jr .time
.room:  call plot
        ld a,(v_figs)
        or a
        jr z,.time
        call cut
.time:  ; the loop's own time: rows x (50 + 79 x bytes) T
        ld a,(v_wide)
        add a,a
        ld l,a
        ld h,0
        ld de,ptimes
        ld a,(v_ink + 1)
        rla
        jr c,.free
        ld de,ltimes                            ; the shifted copy lies in the screen's bank: its bytes wait for the picture too
.free:  call times
        ld de,T_PLOT
        or a
        sbc hl,de
        jr nc,.ok
        ld hl,0
.ok:    LEAVE
        ; R as the loop leaves it: rows x (6 + 11 x bytes) + 2, less the 5 fetches still to come
        ld de,(v_rows)                          ; E = rows, D = bytes
        ld a,d
        add a,a
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,d
        add a,6
        ld d,a
        mul d,e
        ld a,e
!neg_r: add a,2 - 26
        call rnext
        ld r,a
        jp x_plot

; A = fetches -> A = the R the hook found, that many on
rnext:  ld b,a
        ld a,(v_r)
        ld c,a
        add a,b
        and 0x7F
        ld b,a
        ld a,c
        and 0x80
        or b
        ret

; DE = table, HL = 2 x bytes; v_rows -> HL = rows x its entry / 16. AF, BC, DE lost
times:  add hl,de
        ld e,(hl)
        inc hl
        ld b,(hl)
        ld a,(v_rows)
        ld d,a
        ld c,a
        mul d,e
        ld l,e
        ld h,d
        DUP 4
        srl h
        rr l
        EDUP
        ld d,b
        ld e,c
        mul d,e
        ex de,hl
        DUP 4
        add hl,hl
        EDUP
        add hl,de
        ret
ptimes:
.n = 0
        DUP 17
        dw (50 + 79 * .n) * 256 / 228            ; not-address: T in 1/256 lines
.n = .n + 1
        EDUP
ltimes:
.n = 0
        DUP 17
        dw (50 + (79 + LOWCON) * .n) * 256 / 228         ; not-address: T in 1/256 lines
.n = .n + 1
        EDUP

; the game's own loop
plot:   ld hl,(v_to)
        ld de,(v_mask)
        ld ix,(v_ink)
        ld bc,(v_rows)
        ld a,32
        sub b
        ld (.step+1),a
.row:   push bc
.b:     ld a,(de)
        cpl
        and (hl)
        or (ix+0)
        ld (hl),a
        inc de
        inc hl
        inc ix
        djnz .b
.step:  ld c,0
        add hl,bc
        pop bc
        dec c
        jr nz,.row
        ret

; the game's list of what it keeps under the moving objects starts anew with every pass: with its first entry, the figures do
; too. AF, BC, DE, HL lost
fresh:  ld hl,(SITE_LOCAL_VAR_KEPT + 2)         ; the first entry: place, bytes, rows, their copy; then the next place or 0
        ld d,l
        ld e,h
        mul d,e
        ld hl,SITE_LOCAL_VAR_KEPT + 4
        add hl,de
        ld a,(hl)
        inc hl
        or (hl)
        ret nz
!neg_fresh: xor a
        ld (v_figs),a
        ret


; -> HL = the entry of figure A, IY not used. AF lost
entry:  add a,a
        add a,a
        add a,a
        add a,FIGS & 255
        ld l,a
        ld h,FIGS >> 8
        ret

; A = figure -> D = high byte of its block (three pages each). AF lost
block:  ld d,a
        add a,a
        add a,d
        inc a                                   ; the first page is free: an interrupt of the ROM's lands in it (h_rst)
        ld d,a
        ret

; Before play the ROM takes the interrupts (mode 1), at 0x0038, where the planes' page lies: it holds a jump to here
; (on the game's stack: the card's system ROM comes in at 0x0038 with a RAM of its own over slot 1)
h_rst:  nextreg 0x50,0xFF
        ld (v_isp),sp
        ld sp,(v_sp)
        dec sp                                  ; on its way out the hook is on that stack already, its return address there
        dec sp
        call 0x0038                             ; not-address: the ROM's own interrupt routine
        di
        ld sp,(v_isp)
        nextreg 0x50,PG_PLANE
        ei
        ret

; v_to -> B = row, C = column. AF, DE, HL lost
place:  ld hl,(v_to)
        ld de,SITE_LOCAL_VAR_VIEW
        or a
        sbc hl,de
        ld a,l
        and 31
        ld c,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ret

; a figure: its two planes. Solid = mask or ink; body = ink; the rim of the solid part (up, down, left, right) and the empty dots
; beside a lit one are its outline, what else is solid its inside
figure: ld a,(v_figs)
        cp NFIG
        ret nc
        push af
        inc a
        ld (v_figs),a
        call place
        pop af
        push af
        call entry
        ld (hl),b
        inc l
        ld (hl),c
        inc l
        ld bc,(v_rows)
        ld (hl),b
        inc l
        ld (hl),c
        inc l
        ld a,(v_kind)
        and 0x7F
        dec a
        ld (hl),a
        inc l
        ld a,(SITE_LOCAL_VAR_ACROSS)
        and 7
        ld (hl),a                               ; 0: on the byte grid, its lit dots may touch the sides
        pop af
        call block
        ld e,16 + 1                             ; not-address: column 1 of row 0 (a row above is kept free)
        ld (v_out),de
        ; the work rows: zeros around, solid and ink side by side
        ld hl,WORK
        call zero16
        ld l,(WORK + 16) & 255
        ld (hl),0
        set 3,l
        ld (hl),0
        res 3,l
        ld de,(v_mask)
        ld ix,(v_ink)
        ld a,(v_rows)
        ld c,a
.wrow:  inc l
        ld a,(v_wide)
        ld b,a
.w:     ld a,(de)
        or (ix+0)
        ld (hl),a
        ld a,l
        add a,8
        ld l,a
        ld a,(ix+0)
        ld (hl),a
        ld a,l
        sub 7                                   ; not-address: back to the solid dots, a byte on
        ld l,a
        inc de
        inc ix
        djnz .w
        ld (hl),0
        ld a,l
        add a,8
        ld l,a
        ld (hl),0
        or 15
        ld l,a
        inc hl
        ld (hl),0
        set 3,l
        ld (hl),0
        res 3,l
        dec c
        jr nz,.wrow
        call zero16
        ld a,(v_kind)
        rla
!neg_ball: call c,fill
        ; the planes
        ld ix,WORK + 16 + 1
        ld hl,(v_out)
        ld a,(v_rows)
        ld (v_cnt),a
.row:   push hl
        dec l
        xor a
        ld (hl),a
        set 3,l
        ld (hl),a
        res 3,l
        inc l
        ld a,(v_wide)
        ld b,a
.byte:  ld a,(ix+7)                             ; a lit dot left, right, above or below
        rra
        ld a,(ix+8)
        rra
        ld c,a
        ld a,(ix+9)
        rla
        ld a,(ix+8)
        rla
        or c
        or (ix-8)
        or (ix+24)
        ld e,a
        ld a,(ix+0)
        ld d,a                                  ; D = solid
        or e
        jr z,.none
        ld a,d
        cpl
        and e
        ld e,a                                  ; E = empty dots beside a lit one: outline
        ld a,(ix+8)
        cpl
        and d
        ld (.gap+1),a                           ; solid, not lit
        jr z,.norim
        ld a,(ix-1)
        rra
        ld a,d
        rra
        ld c,a
        ld a,(ix+1)
        rla
        ld a,d
        rla
        and c
        and (ix-16)
!neg_rim: and (ix+16)
        cpl
.gap:   and 0
        ld c,a                                  ; the rim: outline
        or e
        or (ix+8)
        ld (hl),a                               ; plane 0: body and outline
        ld a,(.gap+1)
        jr .p1
.norim: ld a,(ix+8)
        or e
        ld (hl),a
        xor a
.p1:    or e
        set 3,l
        ld (hl),a                               ; plane 1: inside and outline
        res 3,l
.next:  inc l
        inc ix
        djnz .byte
        xor a                                   ; two empty bytes behind it, in both planes
        ld (hl),a
        inc l
        ld (hl),a
        set 3,l
        ld (hl),a
        dec l
        ld (hl),a
        pop hl
        ld de,16                                ; not-address: a row of both planes
        add hl,de
        ld a,(v_wide)
        neg
        add a,16                                ; not-address: a work row
        ld e,a
        add ix,de
        ld a,(v_cnt)
        dec a
        ld (v_cnt),a
        jp nz,.row
        ret
.none:  ld (hl),a
        set 3,l
        ld (hl),a
        res 3,l
        jr .next

; 16 zeros at HL (a work row); HL as it was. AF, BC lost
zero16: ld b,16
        push hl
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        pop hl
        ret

; a ball has no solid part of its own: its rows are solid from their first lit dot to their last. In the work rows
fill:   ld hl,WORK + 16 + 1
        ld a,(v_rows)
        ld c,a
.row:   ld a,(v_wide)
        ld b,a
        ld d,0                                  ; from the left: all behind the first lit dot
.r:     ld a,d
        or a
        jr nz,.r1
        or (hl)
        jr z,.r2
        ld d,0xFF
        ld e,a
        srl a
        or e
        ld e,a
        srl a
        srl a
        or e
        ld e,a
        swapnib
        and 15
        or e
        jr .r2
.r1:    ld a,0xFF
.r2:    ld (hl),a
        inc l
        djnz .r
        ld a,(v_wide)
        ld b,a
        ld d,0                                  ; from the right, the ink again
.l:     dec l
        set 3,l
        ld a,(hl)
        res 3,l
        bit 0,d
        jr nz,.l3
        or a
        jr z,.l2
        ld d,0xFF
        ld e,a
        add a,a
        or e
        ld e,a
        add a,a
        add a,a
        or e
        ld e,a
        swapnib
        and 0xF0
        or e
.l2:    and (hl)
        ld (hl),a
.l3:    djnz .l
        ld a,l
        add a,16
        ld l,a
        jr nc,.nc
        inc h
.nc:    dec c
        jr nz,.row
        ret

; something of the room is plotted (v_to, v_mask, v_ink, v_rows): every figure loses the dots it covers. In mode 0 only within
; the box of the object in hand: what falls beside it the game puts back (0x8107)
cut:    call place
        ld (v_col),bc                           ; v_col, v_row
        ld a,(v_wide)
        add a,c
        ld (v_right),a                          ; the column behind it
        xor a
        ld (v_skip),a
        ld a,(SITE_LOCAL_VAR_MODE)
        or a
        jr nz,.all
        ld a,(SITE_LOCAL_VAR_BOXLEFT)
        rrca
        rrca
        rrca
        and 31
        sub c
        jr c,.left
        ld (v_skip),a
        add a,c
        ld (v_col),a
.left:  ld a,(SITE_LOCAL_VAR_BOXRIGHT)
        rrca
        rrca
        rrca
        and 31
        inc a
        ld hl,v_right
        cp (hl)
        jr nc,.all
        ld (hl),a
.all:   ld a,(v_figs)
        ld (v_cnt),a
.fig:   ld a,(v_cnt)
        dec a
        ret m
        ld (v_cnt),a
        call entry
        ; columns: from the greater of the two lefts to the smaller of the two rights
        ld b,(hl)                               ; B = its row
        inc l
        ld c,(hl)                               ; C = its column
        inc l
        ld a,(hl)
        add a,c
        ld d,a                                  ; D = the column behind it
        inc l
        ld a,(v_right)
        cp d
        jr nc,.r
        ld d,a
.r:     ld a,(v_col)
        cp c
        jr nc,.l
        ld a,c
.l:     ld e,a                                  ; E = first column
        ld a,d
        sub e
        jr c,.fig
        jr z,.fig
        ld (c_wide+1),a
        ; rows
        ld a,(hl)
        add a,b
        ld d,a                                  ; D = the row behind it
        ld hl,v_rows
        ld a,(v_row)
        add a,(hl)
        cp d
        jr nc,.b
        ld d,a
.b:     ld a,(v_row)
        cp b
        jr nc,.t
        ld a,b
.t:     ld l,a                                  ; L = first row
        ld a,d
        sub l
        jr c,.fig
        jr z,.fig
        ld (c_rows+1),a
        ; the figure's place: block + 16 x (row - its row + 1) + column - its column + 1
        push hl
        push de
        ld a,l
        sub b
        inc a
        ld l,a
        ld h,0
        DUP 4
        add hl,hl
        EDUP
        ld a,e
        sub c
        inc a
        add a,l
        ld l,a
        ld a,(v_cnt)
        call block
        ld a,h
        add a,d
        ld h,a
        ld (c_to+1),hl
        pop de
        pop hl
        ; the source's place: bytes x (row - its row) + column - its column + what the box left out
        ld a,(v_row)
        ld h,a
        ld a,l
        sub h
        ld h,a
        ld a,(v_col)
        ld l,a
        ld a,e
        sub l
        ld l,a
        ld a,(v_skip)
        add a,l
        ld c,a
        ld a,(v_wide)
        ld e,a
        ld d,h
        mul d,e
        ld a,c
        add de,a
        ld ix,(v_ink)
        add ix,de
        ld hl,(v_mask)
        add hl,de
        ex de,hl                                ; DE = mask, IX = ink
        ld a,(c_wide+1)
        ld c,a
        ld a,(v_wide)
        sub c
        ld (c_step+1),a
c_to:   ld hl,0
c_rows: ld c,0
c_wide: ld b,0
        push hl
c_byte: ld a,(de)
        or (ix+0)
        jr z,.next
        cpl
        push bc
        ld c,a
!neg_cut: and (hl)
        ld (hl),a
        set 3,l
        ld a,(hl)
        and c
        ld (hl),a
        res 3,l
        pop bc
.next:  inc l
        inc de
        inc ix
        djnz c_byte
        pop hl
        ld a,16
        add hl,a
c_step: ld a,0
        add de,a
        push bc
        ld c,a
        ld b,0
        add ix,bc
        pop bc
        dec c
        jr nz,c_wide
        jp cut.fig

; 0x9CC2: the rectangle of the view to the screen: A = rows of cells, HL = buffer, DE = screen; its width is in the operand
; 0x100 - bytes
h_copy: ld (v_to),hl
        ld (v_scr),de
        push af
        pop hl
        ld (r_af),hl
        ld (r_ix),ix
        ld (v_rows),a
        ENTER
        ld a,(SITE_LOCAL_VAR_STRIDE)
        neg
        ld (v_wide),a
        ld b,a
        ld a,32
        sub b
        ld (r_skip+1),a
        add a,a
        add a,ldis & 255
        ld (r_ldi+1),a
        ld a,ldis >> 8
        adc a,0
        ld (r_ldi+2),a
        ld hl,(SITE_LOCAL_VAR_KEPT)             ; nothing kept: no moving object is in the buffer
        ld a,h
        or l
        jr nz,.some
!neg_empty: ld (v_figs),a
.some:  call make
        ld a,(v_rows)
        srl a
!neg_half: call nz,rows
!neg_flip: call flip
        ld a,(v_rows)
        inc a
        srl a
        call rows
        ld a,(v_wide)
        add a,a
        ld l,a
        ld h,0
        ld de,ctimes
        call times
        ld de,T_COPY
        or a
        sbc hl,de
        jr nc,.ok
        ld hl,0
.ok:    LEAVE
        ; R as the loops leave it: rows x (81 + 16 x bytes), less the fetches still to come
        ld a,(v_wide)
        swapnib
        and 0x70
        add a,81
        ld d,a
        ld a,(v_rows)
        ld e,a
        mul d,e
        ld a,e
!neg_rc: add a,91
        call rnext
        ld r,a
        ld hl,(v_to)
        ld de,(v_scr)
        ld ix,(r_ix)
        ld bc,0xF820                            ; not-address: a row of cells back in the screen's layout, as the loop leaves it
        ld a,(r_af)
        rra
        ld a,1
        dec a
        jp x_copy
ctimes:
.n = 0
        DUP 33
        dw (639 + 8 * (16 + BYTECON) * .n) * 256 / 228        ; not-address: T in 1/256 lines
.n = .n + 1
        EDUP

; A rows of cells of the buffer (v_to) to the screen (v_scr)
rows:   or a
        ret z
        ld (v_cnt),a
        ld hl,(v_to)
        ld ix,(v_scr)
.row:   ld a,8
.line:  ld d,ixh
        ld e,ixl
r_ldi:  jp ldis
r_back:
r_skip: ld bc,0
        add hl,bc
        inc ixh
        dec a
        jp nz,rows.line
        ld a,ixl
        add a,32
        ld ixl,a
        jr c,.third
        ld a,ixh
        sub 8
        ld ixh,a
.third: ld a,(v_cnt)
        dec a
        ld (v_cnt),a
        jr nz,rows.row
        ld (v_to),hl
        ld (v_scr),ix
        ret
ldis:
        DUP 32
        ldi
        EDUP
        jp r_back

; the figures' planes into the patterns of the set that is not on show; their sprites placed, still off
make:   ld a,(v_set)
        xor HALF
        ld (v_next),a
        ld (v_spr),a
        xor a
        ld (v_cnt),a
.fig:   ld a,(v_cnt)
        ld hl,v_figs
        cp (hl)
        ret nc
        call entry
        ld de,v_frow
        ld bc,6
        ldir
        ld a,(v_kind2)
        add a,KPAT & 255
        ld l,a
        ld h,KPAT >> 8
        ld a,(hl)
        ld (t_tab+1),a
        ld a,(v_cnt)
        call block
        ; the row above: an outline over the lit dots of the first row still seen; the row below likewise
        ld e,0
        ld h,d
        ld l,16
        call margin
        ld (v_top),a
        ld a,(v_fh)
        ld l,a
        ld h,0
        DUP 4
        add hl,hl
        EDUP
        ld a,h
        add a,d
        ld h,a                                  ; HL = the last row
        push de
        push hl
        ld de,16
        add hl,de
        ex de,hl
        pop hl
        call margin
        ld (v_bottom),a
        pop de
        xor a
        ld (v_left),a
        ld (v_rightlit),a
        ld a,(v_grid)
        or a
!neg_sides: call z,sides
        ; the rows and columns that hold something
        ld a,(v_top)
        cp 1
        ld a,0
        adc a,0                                 ; 0: with the row above, 1: without
        ld (v_r0),a
        ld b,a
        ld a,(v_bottom)
        cp 1
        ld a,(v_fh)
        inc a
        jr nc,.bl
        dec a
.bl:    sub b
        inc a
        ld c,a                                  ; C = rows
        ; empty rows at the top are left out
        ld h,d
        ld a,b
        swapnib
        inc a
        ld l,a
.trim:  push hl
        ld a,(v_fw)
        ld b,a
        xor a
.t1:    or (hl)
        set 3,l
        or (hl)
        res 3,l
        inc l
        djnz .t1
        or a
        pop hl
        jr nz,.full
        ld a,16
        add hl,a
        ld a,(v_r0)
        inc a
        ld (v_r0),a
        dec c
        jr nz,.trim
        jp .nextfig                             ; all of it is covered
.full:  dec l
        ld a,(v_left)
        cp 1
        ld a,0
        adc a,0
        ld b,a                                  ; the first column of the block
        add a,l
        ld l,a
        ld (v_at),hl
        ld a,c
        ld (v_left_rows),a
        ld a,(v_rightlit)
        cp 1
        ld a,(v_fw)
        inc a
        jr nc,.br
        dec a
.br:    sub b
        inc a
        ld (v_cols),a
        ; where that is on the screen
        ld a,(v_fcol)
        add a,b
        dec a
        ld l,a
        rlca
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32                                ; not-address: the sprites' border
        add hl,de
        ld (v_x),hl
        ld a,(v_r0)
        ld b,a
        ld a,(v_frow)
        add a,b
        add a,31                                ; not-address: the sprites' border, less the row above
        ld (v_y),a
.trow:  ld hl,(v_at)
        ld de,(v_x)
        ld a,(v_cols)
.tcol:  push af
        push hl
        push de
        ld (v_sx),de
        call tile
        pop de
        ld a,16
        add de,a
        pop hl
        inc l
        inc l
        pop af
        sub 2
        jr z,.tdone
        jr nc,.tcol
.tdone: ld hl,(v_at)
        inc h
        ld (v_at),hl
        ld a,(v_y)
        add a,16
        ld (v_y),a
        ld a,(v_left_rows)
        sub 16
        ld (v_left_rows),a
        jr z,.nextfig
        jr nc,.trow
.nextfig:
        ld hl,v_cnt
        inc (hl)
        jp .fig

; HL = column 0 of a row, DE = of the row beside it: outline there wherever a body dot is still seen. -> A = 0: none. BC, HL lost
margin: push de
        xor a
        ld (.any+1),a
        ld a,(v_fw)
        ld b,a
        xor a
        ld (de),a
        set 3,e
        ld (de),a
        res 3,e
.b:     inc l
        inc e
        set 3,l
        ld a,(hl)
        res 3,l
        cpl
        and (hl)
        ld (de),a
        set 3,e
        ld (de),a
        res 3,e
        ld c,a
.any:   ld a,0
        or c
        ld (.any+1),a
        djnz .b
        inc e
        xor a
        ld (de),a
        set 3,e
        ld (de),a
        res 3,e
        inc e
        ld (de),a
        set 3,e
        ld (de),a
        pop de
        ld a,(.any+1)
        ret

; D = block of a figure on the byte grid: outline beside the lit dots at its sides
sides:  ld h,d
        ld l,16
        ld a,(v_fh)
        ld b,a
.row:   push bc
        push hl
        inc l
        call body
        rlca
        and 1
        ld c,a
        ld a,(v_left)
        or c
        ld (v_left),a
        dec l
        ld (hl),c
        set 3,l
        ld (hl),c
        res 3,l
        ld a,(v_fw)
        add a,l
        ld l,a
        call body
        rrca
        and 0x80
        ld c,a
        ld a,(v_rightlit)
        or c
        ld (v_rightlit),a
        inc l
        ld (hl),c
        set 3,l
        ld (hl),c
        pop hl
        ld a,16
        add hl,a
        pop bc
        djnz .row
        ret
body:   set 3,l
        ld a,(hl)
        res 3,l
        cpl
        and (hl)
        ret

        MACRO CELL                              ; B = plane 0, C = plane 1 of eight dots -> four pattern bytes
        ld a,b
        or c
        jr z,.zero
        or ixh
        ld ixh,a
        ld a,c
        swapnib
        xor b
        and 15
        xor b
        ld e,a
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        dec d
        ld a,b
        swapnib
        xor c
        and 0xF0
        xor c
        ld e,a
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        dec d
        jr .done
.zero:  out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
.done:
        ENDM

; the 16 x 16 dots at HL (at most v_left_rows rows) into the pattern of the next sprite; nothing in them: no sprite
tile:   ld a,(v_spr)
        ld b,a
        ld a,(v_next)
        add a,HALF
        cp b
        ret z                                   ; the set is full
        ld a,b
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_left_rows)
        cp 16
        jr c,.few
        ld a,16
.few:   ld ixl,a
        ld (t_rows+1),a
        ld ixh,0
t_tab:  ld d,PAT >> 8
t_row:  ld b,(hl)
        set 3,l
        ld c,(hl)
        res 3,l
        inc l
t_left: CELL
        ld b,(hl)
        set 3,l
        ld c,(hl)
        res 3,l
        dec l
t_right: CELL
        ld a,16
        add hl,a
        dec ixl
        jp nz,t_row
        ld a,ixh
        or a
        ret z
t_rows: ld a,0
        neg
        add a,16
        jr z,.full
        add a,a
        ld b,a
        xor a
.pad:   out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        djnz .pad
.full:  ld a,(v_spr)
        nextreg 0x34,a
        ld b,a
        srl a
        or 0x40                                 ; not yet on show
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld hl,(v_sx)
        ld a,l
        nextreg 0x35,a
        ld a,(v_kind2)
        swapnib
        or h
        nextreg 0x37,a
        ld a,(v_y)
!neg_y: nextreg 0x36,a
        ld a,b
        inc a
        ld (v_spr),a
        ret

; the new set on, the old one off
flip:   ld a,(v_set)
        ld b,a
        ld a,(v_end)
        ld c,a
        push bc
        ld a,(v_next)
        ld (v_set),a
        ld a,(v_spr)
        ld (v_end),a
        ld a,(v_dark)
        or a
!neg_dark: call z,on
        pop bc
sprites_off: ld a,b
        cp c
        ret z
        nextreg 0x34,a
!neg_off: nextreg 0x38,0
        inc b
        jr sprites_off
on:     ld a,(v_end)
        ld c,a
        ld a,(v_set)
.n:     cp c
        ret z
        nextreg 0x34,a
        ld b,a
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,b
        inc a
        jr .n

; 0x69BB: the colours of the view are about to be written: ink 0 = the view goes dark, the figures with it
h_dark: ENTER
        ld a,(SITE_LOCAL_VAR_INK)
        and 7
        jr nz,.lit
        inc a
        ld (v_dark),a
        ld a,(v_set)
        ld b,a
        ld a,(v_end)
        ld c,a
!neg_darkoff: call sprites_off
.lit:   ld hl,0                                 ; nothing of the game's is left out here: what this took is made up for later
        LEAVE
!neg_rd: ld a,102
        call rnext
        ld r,a
        jp x_dark

; 0x6A2F: they are written: other than ink 0 = the figures are there again
h_lit:  ENTER
        ld a,(SITE_LOCAL_VAR_INK)
        and 7
        jr z,.no
        xor a
        ld (v_dark),a
!neg_lit: call on
.no:    ld hl,0
        LEAVE
!neg_rl: ld a,103
        call rnext
        ld r,a
        jp x_lit

        INCLUDE "lib/hlib_pace.asm"

v_pace: ds 26
v_sp:   dw 0
v_isp:  dw 0
v_speed: db 0
v_r:    db 0
v_to:   dw 0
v_mask: dw 0
v_ink:  dw 0
v_scr:  dw 0
v_rows: db 0                                    ; v_rows and v_wide are written as a word
v_wide: db 0
v_out:  dw 0
v_col:  db 0                                    ; v_col and v_row are written as a word
v_row:  db 0
v_right: db 0
v_skip: db 0
v_kind: db 0
v_cnt:  db 0
v_figs: db 0
v_set:  db 0
v_end:  db 0
v_next: db 0
v_spr:  db 0
v_dark: db 0
v_frow: db 0                                    ; the figure in hand, as in FIGS
v_fcol: db 0
v_fw:   db 0
v_fh:   db 0
v_kind2: db 0
v_grid: db 0
v_top:  db 0
v_bottom: db 0
v_left: db 0
v_rightlit: db 0
v_r0:   db 0
v_left_rows: db 0
v_cols: db 0
v_at:   dw 0
v_x:    dw 0
v_sx:   dw 0
v_y:    db 0
r_af:   dw 0
r_ix:   dw 0
code_end:
        ASSERT code_end <= HSTACK - 256
HSTACK  EQU WORK

        ORG 0xD000                              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x55,PG_HOOK                    ; the palette lies in the hooks' page
        nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x4B,0
        nextreg 0x40,0
        ld hl,PAL - 0x2000 + 0xA000             ; not-address: that page in slot 5
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5                          ; not-address: the game's own page
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01
        ret
setup_end:
PAL     EQU 0x3600                              ; not-address: 256 palette bytes, 16 a kind, in the hooks' page

        SAVEBIN "hydrofool_stub.bin",STUBS,stubs_end-STUBS
        SAVEBIN "hydrofool_code.bin",STUBS,code_end-STUBS
        SAVEBIN "hydrofool_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

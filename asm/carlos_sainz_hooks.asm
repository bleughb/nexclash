; Carlos Sainz: Campeonato del Mundo de Rallies (Zigurat, 1990, 48K): the road view drawn again every frame.
;
; The game draws a whole new view (road tiles, shadow, car, objects) into a back buffer once a pass of its drive loop
; and copies it to the screen: one view every 5 to 14 frames, the road jumping up to 36 pixels. There is no colour clash
; (one ink on black), so no sprites: every pass keeps the original's time, its work runs at 28 MHz, and the time won
; shows views in between, one a frame, from the last view to the new one, a pixel at a time. Display only: the
; game's steps, controls and clock are the original's, and the last view of each pass is the original's.
;   h_isr    the interrupt: the game's handler at the game's speed, then the engine: the view drawn a frame ago to the
;            screen, off the beam, and the next one drawn (13 x 9 tiles, the figures through pre-shifted pictures)
;   h_road   the drive loop's road call: timed (its T are known: the 28 MHz factor of this machine), figures forgotten
;   h_plot   the figure plotter's entry: number, turn and place noted
;   h_commit the drive loop's copy call: the new view's state handed to the interrupt, then a wait for the original's time
;   h_wait   the loop's two waits for a key (the pause, after the last pass): their time taken out of the clock, so that
;            the keys are read again as long after them as in the original
;   h_box, h_end1, h_end2   a message box, the end of a stage: the last view shown whole, the engine off
; Code page 24 at slot 1 while a hook runs (veneers in the ROM's free bytes, the same bytes in the page). Inside the
; interrupt, interrupts off, slots 4-7 hold the engine's pages and get the game's back.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
ROM_PAGE EQU 25
COL_PAGE EQU 26                 ; 26, 27: the tile columns' code, slots 6 and 7
BUF_PAGE EQU 28                 ; the view buffer and the three view states, slot 5 (slot 0 while h_commit fills one)
GFX_PAGE EQU 40                 ; 40-55: the figure pictures, page = GFX_PAGE + 8 * turned + pixel shift, slot 4 (made by setup)
GFX_WIN EQU 0x8000              ; not-address: the slot 4 window
BUF     EQU 0xA000              ; not-address: the slot 5 window
COLS    EQU 0xC000              ; not-address: the window of slots 6 and 7
SHOWN   EQU HW_SCREEN + 0x39    ; the end (+ 1) of the window's first row: pixel row 8, column 25
ROWB    EQU 32                  ; bytes a buffer row
BROWS   EQU 144                 ; not-address: buffer rows (9 tiles)
BCOLS   EQU 26                  ; buffer bytes used a row (13 tiles)
VIEW_H  EQU 128                 ; not-address: rows shown
MAPW    EQU 24
NPIC    EQU 25                  ; figure pictures
MAXF    EQU 14                  ; figures a pass: shadow, car, 12 objects
LAG     EQU 4                   ; frames a pass's last view comes after the original's time: room to work out the next pass
FLINES  EQU 312                 ; not-address: lines a frame
BEAM_LO EQU 70                  ; lines after the interrupt: a copy started here or later would meet the beam in the window ...
BEAM_HI EQU 131                 ; ... until here
; the original's time, in lines of 224 T at 3.5 MHz, half of the contention counted (games/carlos_sainz.md "Pacing measurement")
ROAD0   EQU 819                 ; not-address: the road drawer, camera x even
ROAD1   EQU 1475                ; not-address: camera x odd
COPYL   EQU 295                 ; not-address: the copy
OVER_P  EQU 2                   ; lines counted too many a noted figure, a pass (the hooks' own work)
OVER_C  EQU 4
WAITED  EQU 0x400               ; not-address: lines at 28 MHz no pass takes (the longest about 550)
ENOUGH  EQU 0x3000              ; not-address: lines of time given: more than any pass can cost, or its wait would never end
FACT_LO EQU 5 * 32              ; the 28 MHz factor, x 32: between 5 and 9
FACT_HI EQU 9 * 32
CAP     EQU 400                 ; not-address: lines of lateness a pass may win back
HLIB_V_R EQU v_r
D_ROAD  EQU 102                   ; R: original M1s minus the hook's (hooklib.r_delta), measured by the verify
D_ROAD2 EQU 0
D_PLOT  EQU 115
D_OBJ   EQU 113
D_COMMIT EQU 121
D_FIRST EQU 116
D_BOX   EQU 114
D_WAIT  EQU 114
D_ON    EQU 115
D_ISR   EQU 117

; a view state (BUF_PAGE, 512 bytes): a map window, then its fields; the pointers point at the fields
S_MAP   EQU 0x180               ; below the fields
S_CX    EQU 0                   ; camera, world pixels
S_CY    EQU 2
S_OX    EQU 4                   ; the map window's corner, world pixels
S_OY    EQU 6
S_END   EQU 8                   ; the frame this view is due
S_N     EQU 10                  ; figures
S_FIG   EQU 16                  ; MAXF x (key, picture * 2 + turned, x, y: world pixels)
FIGSZ   EQU 6
STATE0  EQU BUF + 0x1200 + S_MAP
STATESZ EQU 0x200
ITEMSZ  EQU 8                   ; a display item: picture * 2 + turned, 1 relative to the view / 0 world, x, y, way x, way y

        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_speed.asm"

; HL = the video line; AF, BC lost
line:   ld bc,HW_PORT_NEXT_REG_SELECT
.p:     ld a,0x1E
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
        dec b
        cp h
        jr nz,.p
        ret

; HL = HL - DE in 0 .. FLINES - 1 (two video lines); AF lost
since:  or a
        sbc hl,de
        ret nc
        add hl,FLINES
        ret

; HL = the main clock: video lines the game's own code has had so far. Interrupts off. AF, BC, DE lost
mclk:   call line
        ld de,(v_mline)
        call since
        ld de,(v_mbase)
        add hl,de
        ret

; ---------------------------------------------------------------- the interrupt
; from h_isr: AF pushed, A = R, CODE_PAGE at slot 1
isr:    ld (vi_r),a
        ld (vi_sp),sp
        ld sp,vi_stack
        push bc
        push de
        push hl
        ld a,(v_active)
        or a
        jr nz,.on
        ld a,r
        ld (vi_r1),a
        call SITE_LOCAL_HANDLER
        di
        ld a,r
        ld (vi_r2),a
        jp .out
.on:    call line
        push hl
        ld de,(vi_l0)
        call since              ; lines since the last interrupt, or since the engine came on inside this frame:
        ld a,h                  ; the interrupt comes at the same line, so a few lines are a whole frame
        or a
        jr nz,.part
        ld a,l
        cp 16
        jr nc,.part
        ld hl,FLINES
.part:  ld (v_gone),hl
        pop hl
        ld (vi_l0),hl
        ld de,(v_mline)
        call since
        ld de,(v_mbase)
        add hl,de
        ld (v_mbase),hl
        ld a,(v_spd)
        nextreg 0x07,a
        ld a,r
        ld (vi_r1),a
        call SITE_LOCAL_HANDLER
        di
        ld a,r
        ld (vi_r2),a
        nextreg 0x07,3
        call line
        ld de,(vi_l0)
        call since
        ld (v_rel),hl
        ld a,(v_budget + 1)
        cp high ENOUGH          ; a pause: enough
        jr nc,.sat
.add:   ex de,hl                ; this frame's lines less the handler's: 15 parts in 16 of them, because the original
        ld hl,(v_gone)          ; misses the interrupts that come while it plots an object
        or a
        sbc hl,de
        ld a,e
        swapnib
        and 15
        ld e,a
        ld a,d
        swapnib
        or e
        add hl,a
        ld de,(v_budget)
        add hl,de
        ld (v_budget),hl
        jr .bud
.sat:   bit 7,a
        jr nz,.add
.bud:   push ix
        push iy
        exx
        push bc
        push de
        push hl
        call engine
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
        call line
        ld (v_mline),hl
.out:   ld a,(vi_r1)            ; R as the original's: its own path is one JP and the handler
        ld b,a
        ld a,(vi_r2)
        sub b
        ld b,a
        ld a,(v_rsum)           ; what a waiting hook owes R for this interrupt
        add a,b
        sub 3
        ld (v_rsum),a
        ld a,(vi_r)
        ld c,a
        add a,b
        add a,D_ISR
        and 0x7F
        ld b,a
        ld a,c
        and 0x80
        or b
        ld (vi_r),a
        pop hl
        pop de
        pop bc
        ld a,(v_in)
        or a
        ld a,(vi_r)
        ld sp,(vi_sp)
        jp nz,ven_isr_hook
        jp ven_isr_game

; ---------------------------------------------------------------- the engine, once a frame at 28 MHz
engine: ld hl,v_frame
        inc (hl)
        nextreg 0x55,BUF_PAGE
        ld a,(v_ready)
        or a
        jr z,.shown
        ld hl,(v_rel)
        ld a,(v_ctime)
        call fits
        jp nc,.idle             ; the handler (a long sound) left no time: the next frame shows it
        call off_beam
        call at
        push hl
        call copy
        call at
        pop de
        ld a,(v_ctime)
        call took
        ld (v_ctime),a
        xor a
        ld (v_ready),a
.shown: ; which view next: v_k of v_m steps from view A to view B
        ld a,(v_k)
        ld b,a
        ld a,(v_m)
        cp b
        jr z,.last
        inc b
        ld a,b
        ld (v_k),a
        jr .draw
.last:  ld a,(v_dirty)
        or a
        jr nz,.draw
        ld a,(v_pend)
        or a
        jr z,.idle
        call segment
.draw:  ld a,1
        ld (v_dirty),a
        ld a,(v_jump)           ; no way between: the old view stays until the new one is due
        or a
        jr z,.time
        ld a,(v_k)
        ld b,a
        ld a,(v_m)
        cp b
        jr nz,.idle
.time:  call at
        push hl
        ld a,(v_vtime)
        call fits
        pop de
        jr nc,.idle             ; the next frame will do it
        push de
        call view
        call at
        pop de
        ld a,(v_vtime)
        call took
        ld (v_vtime),a
        ld a,1
        ld (v_ready),a
        xor a
        ld (v_dirty),a
.idle:  nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        ret

; HL = lines since the interrupt
at:     call line
        ld de,(vi_l0)
        jp since
; carry: A lines of work begun at line HL end before the next interrupt
fits:   add hl,a
        ld de,FLINES - 8
        or a
        sbc hl,de
        ret
; work ran from line DE to HL, A = what it was thought to take: A = what to reckon with now (the longest, slowly forgotten)
took:   or a
        sbc hl,de
        dec a
        cp l
        ret nc
        ld a,l
        ret

; a copy that the beam would overtake waits until it runs behind the beam
off_beam:
        ld hl,(v_rel)
        ld a,h
        or a
        ret nz
        ld a,l
        cp BEAM_LO
        ret c
.w:     call line
        ld de,(vi_l0)
        call since
        ld a,h
        or a
        ret nz
        ld a,l
        cp BEAM_HI
        jr c,.w
        ret

; ---------------------------------------------------------------- the buffer to the screen, shifted 0 to 7 pixels left
copy:   ld a,(v_shift)
        ld b,a
        ld ix,(v_src)
        ld de,24 - ROWB
        add ix,de
        ld (vi_sp2),sp
        exx
        ld hl,SHOWN
        ld de,ROWB
        ld b,VIEW_H
.row:   ld sp,hl
        pixeldn
        add ix,de
        exx
        ld a,ixh
        ld h,a
        ld a,ixl
        ld l,a
        ld e,(hl)
        dec l
        DUP 12
        ld d,(hl)
        ld c,d
        bsla de,b
        ld a,d
        dec l
        ld d,(hl)
        ld e,c
        ld c,d
        bsla de,b
        ld e,d
        ld d,a
        push de
        ld e,c
        dec l
        EDUP
        exx
        dec b
        jp nz,.row
        exx
        ld sp,(vi_sp2)
        ret

; ---------------------------------------------------------------- a new segment: A = the view shown, B = the next
segment:
        ld hl,(v_a)
        ld de,(v_b)
        ld bc,(v_n)
        ld (v_a),de
        ld (v_b),bc
        ld (v_n),hl
        xor a
        ld (v_pend),a
        ld (v_jump),a
        ld ix,(v_b)
        ld a,(v_frame)
        ld b,a
        ld a,(ix + S_END)
        sub b
        jr z,.one
        jp m,.one
        cp 41
        jr c,.m
        ld a,40
        jr .m
.one:   ld a,1
.m:     ld (v_m),a
        ld e,a
        ld d,0
        ld a,1
        ld (v_k),a
        ld hl,0xFFFF
        call div16
        ld (v_step),hl          ; the fraction's step
        ld iy,(v_a)             ; the camera's way
        ld l,(ix + S_CX)
        ld h,(ix + S_CX + 1)
        ld e,(iy + S_CX)
        ld d,(iy + S_CX + 1)
        call way_of
        ld (v_dcx),a
        jr c,.jump
        ld l,(ix + S_CY)
        ld h,(ix + S_CY + 1)
        ld e,(iy + S_CY)
        ld d,(iy + S_CY + 1)
        call way_of
        ld (v_dcy),a
        jr nc,.figs
.jump:  ld a,1
        ld (v_jump),a
        xor a
        ld (v_dcx),a
        ld (v_dcy),a
.figs:  ; the figures of view A and of view B, each with its place at A and its way to B
        ld hl,(v_a)
        ld (v_self),hl
        ld hl,(v_b)
        ld (v_other),hl
        xor a
        ld (v_isb),a
        ld de,items_a
        call items
        ld (v_na),a
        ld hl,(v_b)
        ld (v_self),hl
        ld hl,(v_a)
        ld (v_other),hl
        ld a,1
        ld (v_isb),a
        ld de,items_b
        call items
        ld (v_nb),a
        ret

; HL - DE, a way of -64 .. 63 pixels: in A, carry off; else carry on
way_of: or a
        sbc hl,de
        ld de,64
        add hl,de
        ld a,h
        or a
        scf
        ret nz
        ld a,l
        cp 128
        ccf
        ret c
        sub 64
        or a
        ret

; HL / DE -> HL; AF, BC, DE lost
div16:  ld b,d
        ld c,e
        ex de,hl                ; DE = the dividend, shifted out; the quotient comes in
        ld hl,0
        ld a,16
.d:     ex de,hl
        add hl,hl
        ex de,hl
        adc hl,hl
        sbc hl,bc               ; (carry off: HL stayed below 2 * BC < 65536)
        jr nc,.one
        add hl,bc
        jr .next
.one:   inc e
.next:  dec a
        jr nz,.d
        ex de,hl
        ret

; the figures of v_self as display items at DE; A = how many
items:  ld (v_out),de
        ld ix,(v_self)
        ld a,(ix + S_N)
        ld (v_cnt),a
        or a
        ret z
        xor a
        ld (v_i),a
.next:  ld hl,(v_self)
        call fig_at
        push hl
        pop ix                  ; IX = this figure
        ld iy,(v_other)
        ld a,(iy + S_N)
        ld b,a
        ld a,(v_i)
        cp 2
        jr nc,.key
        cp b
        jr nc,.none             ; (the shadow and the car: 0 and 1 of both lists)
        ld hl,(v_other)
        call fig_at
        jr .pair
.key:   ld a,b                  ; an object: the same record in the other list
        sub 2
        jr z,.none
        jr c,.none
        ld b,a
        push bc
        ld a,2
        ld hl,(v_other)
        call fig_num
        pop bc
        ld de,FIGSZ
        ld a,(ix + 0)
.find:  cp (hl)
        jr z,.pair
        add hl,de
        djnz .find
        jr .none
.pair:  push hl
        pop iy                  ; IY = its partner
        ld l,(ix + 2)
        ld h,(ix + 3)
        ld e,(iy + 2)
        ld d,(iy + 3)
        ld c,S_CX
        call place
        jr c,.none
        ld (v_px),hl
        ld (v_dx),a
        ld l,(ix + 4)
        ld h,(ix + 5)
        ld e,(iy + 4)
        ld d,(iy + 5)
        ld c,S_CY
        call place
        jr c,.none
        ld (v_py),hl
        ld (v_dy),a
        jr .put
.none:  ; alone, or it jumped: its own place, no way
        ld l,(ix + 2)
        ld h,(ix + 3)
        ld de,(v_self)
        ld c,S_CX
        call coord
        ld (v_px),hl
        ld l,(ix + 4)
        ld h,(ix + 5)
        ld de,(v_self)
        ld c,S_CY
        call coord
        ld (v_py),hl
        ld hl,0
        ld (v_dx),hl
.put:   ld de,(v_out)
        ld a,(ix + 1)
        ld (de),a
        inc de
        ld a,(v_i)
        cp 2
        ld a,0
        rla                     ; 1: relative to the view
        ld (de),a
        inc de
        ld hl,v_px
        ld bc,6
        ldir
        ld (v_out),de
        ld hl,v_i
        inc (hl)
        ld a,(v_cnt)
        cp (hl)
        jp nz,.next
        ret

; HL = this figure's coordinate, DE = its partner's, C = the camera field: HL = the place at A, A = the way, or carry
place:  ld a,(v_isb)
        or a
        jr z,.ab
        ex de,hl
.ab:    push de                 ; HL at A, DE at B
        ld de,(v_a)
        call coord
        ex (sp),hl
        ld de,(v_b)
        call coord
        pop de
        push de
        call way_of
        pop hl
        ret
; HL -= the camera's coordinate C of the state DE, for the shadow and the car (they move with the view); C kept
coord:  ld a,(v_i)
        cp 2
        ret nc
        push hl
        ld l,c
        ld h,0
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        or a
        sbc hl,de
        ret

; HL = figure v_i (fig_num: A) of the state HL; AF, BC lost
fig_at: ld a,(v_i)
fig_num:
        add a,a
        ld c,a
        add a,a
        add a,c                 ; x 6
        add a,S_FIG
        ld c,a
        ld b,0
        add hl,bc
        ret

; ---------------------------------------------------------------- a view: v_k of v_m steps from A to B
; A = a signed way: HL = the part of it at this step; AF, DE lost
way:    ld l,a
        ld a,(v_full)
        or a
        ld a,l
        jr z,.part
        add a,a
        sbc a,a
        ld h,a
        ret
.part:  ld h,0
        or a
        jp m,.neg
        call .mul
        ld l,a
        ret
.neg:   neg
        call .mul
        neg
        ld l,a
        ret z
        dec h
        ret
.mul:   ld d,a                  ; A = A * fraction / 256, to the nearest; H kept
        ld a,(v_frac)
        ld e,a
        mul d,e
        ld a,e
        add a,0x80
        ld a,d
        adc a,0
        ret

view:   ld a,(v_k)
        ld b,a
        ld a,(v_m)
        sub b
        sub 1
.neg_full:
        sbc a,a
        ld (v_full),a           ; 0xFF: the whole way, view B itself
        ld hl,(v_step)          ; the fraction = k * step
        ld d,b
        ld e,l
        mul d,e
        ld a,d
        ld d,b
        ld e,h
        mul d,e
        add a,e
        ld (v_frac),a
        ld ix,(v_b)             ; the camera: B's own at the last step, else a part of the way from A's
        ld a,(v_full)
        or a
        ld a,0
        jr nz,.whole
        ld ix,(v_a)
        ld a,(v_dcx)
.whole: push af
        call way
        ld e,(ix + S_CX)
        ld d,(ix + S_CX + 1)
        add hl,de
        ld (v_x),hl
        pop af
        jr nz,.whole2
        ld a,(v_dcy)
.whole2:
        call way
        ld e,(ix + S_CY)
        ld d,(ix + S_CY + 1)
        add hl,de
        ld (v_y),hl
        ld ix,(v_b)             ; the map window that holds it: B's, else A's, else B's edge
        call inside
        jr nc,.sec
        ld ix,(v_a)
        call inside
        jr nc,.sec
        ld ix,(v_b)
        call edge
        call inside
.sec:   ld a,l                  ; HL = x, DE = y in the window
        and 15
        ld (v_fx),a
        ld b,a
        and 7
        ld (v_shift),a
        ld a,e
        and 15
        ld (v_fy),a
        ld c,a
        push de
        push hl
        ld d,c                  ; the copy starts at row fy, byte fx / 8 of the buffer
        ld e,ROWB
        mul d,e
        ld hl,BUF
        add hl,de
        bit 3,b
        jr z,.even
        inc hl
.even:  ld (v_src),hl
        ld hl,(v_x)             ; the buffer's corner, world pixels: the figures are placed from it
        ld e,b
        ld d,0
        or a
        sbc hl,de
        ld (v_ax),hl
        ld hl,(v_y)
        ld e,c
        or a
        sbc hl,de
        ld (v_ay),hl
        pop hl
        pop de
        ld a,e                  ; the first tile: map + y / 16 * 24 + x / 16
        swapnib
        and 15
        ld d,a
        ld e,MAPW
        mul d,e
        ld a,l
        swapnib
        and 15
        add de,a
        push ix
        pop hl
        add hl,de
        ld de,S_MAP
        or a
        sbc hl,de
        ld b,h
        ld c,l
        nextreg 0x56,COL_PAGE
        nextreg 0x57,COL_PAGE + 1
        ld (vi_sp2),sp
        jp COLS
cols_ret:
        ld sp,(vi_sp2)
        ld a,(v_k)              ; the figures in the game's order: A's poses in the first half of the way, then B's
        add a,a
        ld b,a
        ld a,(v_m)
        cp b
        jr z,.b
        jr c,.b
        ld a,(v_na)
        ld iy,items_a
        jr .list
.b:     ld a,(v_nb)
        ld iy,items_b
.list:  or a
        ret z
.fig:   push af
        push iy
        call figure
        pop iy
        ld de,ITEMSZ
        add iy,de
        pop af
        dec a
        jr nz,.fig
        ret

; IX = a state: HL, DE = the view's place in its map window; carry when it is outside
inside: ld hl,(v_y)
        ld e,(ix + S_OY)
        ld d,(ix + S_OY + 1)
        or a
        sbc hl,de
        ld a,h
        or a
        scf
        ret nz
        ld a,l
        cp 128
        ccf
        ret c
        push hl
        ld hl,(v_x)
        ld e,(ix + S_OX)
        ld d,(ix + S_OX + 1)
        or a
        sbc hl,de
        pop de
        ld a,h
        or a
        scf
        ret nz
        ld a,l
        cp 192
        ccf
        ret
; the view moved to the nearest place inside the map window of IX (a corner crossed both ways in one step)
edge:   ld hl,(v_x)
        ld e,(ix + S_OX)
        ld d,(ix + S_OX + 1)
        ld c,191
        call .fit
        ld (v_x),hl
        ld hl,(v_y)
        ld e,(ix + S_OY)
        ld d,(ix + S_OY + 1)
        ld c,127
        call .fit
        ld (v_y),hl
        ret
.fit:   or a
        sbc hl,de
        bit 7,h
        jr nz,.low
        ld a,h
        or a
        jr nz,.high
        ld a,c
        cp l
        jr c,.high
        add hl,de
        ret
.high:  ld l,c
        ld h,0
        add hl,de
        ret
.low:   ex de,hl
        ret

; ---------------------------------------------------------------- one figure (IY = its item) into the buffer
figure: ld a,(iy + 6)
        call way
        ld e,(iy + 2)
        ld d,(iy + 3)
        add hl,de
        ld a,(v_fx)
        ld de,(v_ax)
        call corner
        ld (f_x),hl
        ld a,(iy + 7)
        call way
        ld e,(iy + 4)
        ld d,(iy + 5)
        add hl,de
        ld a,(v_fy)
        ld de,(v_ay)
        call corner
        ld (f_y),hl
        ld a,(iy + 0)           ; the picture: its place in the picture pages, rows, bytes a row
        and 0xFE
        add a,a
        ld hl,v_meta
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld a,b
        ld (f_w),a
        ld hl,(f_y)
        ld a,h
        or a
        jr z,.down
        inc a                   ; above the buffer: rows left out
        ret nz
        ld a,l
        neg
        ret z
        cp c
        ret nc
        ld l,a
        ld a,c
        sub l
        ld c,a                  ; rows left
        ld h,l
        push de
        ld d,l
        ld e,b
        mul d,e
        ex de,hl
        add hl,hl
        pop de
        add hl,de
        ex de,hl
        ld l,0
        jr .rows
.down:  ld a,l
        cp BROWS
        ret nc
        ld a,BROWS
        sub l
        cp c
        jr nc,.rows
        ld c,a
.rows:  ld a,l
        ld (f_line),a
        ld a,c
        ld (f_rows),a
        ld (f_src),de
        ld hl,(f_x)             ; the columns: the byte, the pictures of this pixel shift
        ld a,l
        and 7
        bit 0,(iy + 0)
        jr z,.t
        add a,8
.t:     add a,GFX_PAGE
        nextreg 0x54,a
        ld a,h
        or a
        jr z,.right
        inc a
        ret nz
        ld a,l                  ; left of the buffer: bytes left out
        rrca
        rrca
        rrca
        or 0xE0
        neg
        cp b
        ret nc
        ld l,a
        ld a,b
        sub l
        ld c,a                  ; bytes a row
        ld a,l
        add a,a
        ld hl,(f_src)
        add hl,a
        ld (f_src),hl
        ld l,0
        jr .cols
.right: ld a,l
        rrca
        rrca
        rrca
        and 31
        ld l,a
        ld a,BCOLS
        sub l
        ret z
        ret c
        cp b
        jr c,.cut
        ld a,b
.cut:   ld c,a
.cols:  ; L = the first byte, C = bytes a row
        ld a,(f_line)
        ld d,a
        ld e,ROWB
        mul d,e
        ld a,l
        ld hl,BUF
        add hl,de
        add hl,a
        ld a,b
        sub c
        add a,a
        ld (f_skip),a
        ld iy,plot_row
        jr z,.whole
        ld iy,plot_skip
.whole: ld a,c                  ; the entry of the unrolled row: 6 bytes a picture byte
        add a,a
        ld b,a
        add a,a
        add a,b
        ld b,a
        ld de,plot_end
        ld a,e
        sub b
        ld ixl,a
        ld a,d
        sbc a,0
        ld ixh,a
        ld a,ROWB
        sub c
        ld b,a
        ld a,(f_rows)
        ld c,a
        ld (vi_sp2),sp
        ld de,(f_src)
        ex de,hl
        ld sp,hl
        ex de,hl
        jp (ix)
plot_skip:
        ld (f_hl),hl
        ld hl,(f_skip)
        add hl,sp
        ld sp,hl
        ld hl,(f_hl)
plot_row:
        jp (ix)
plot_units:
        DUP 9
        pop de
        ld a,(hl)
        and e
        or d
        ld (hl),a
        inc l
        EDUP
plot_end:
        ld a,b
        add hl,a
        dec c
        jr z,.done
        jp (iy)
.done:  ld sp,(vi_sp2)
        ret

; HL = a place; relative to the view: + A (the view's place in the buffer), world: - DE (the buffer's corner)
corner: bit 0,(iy + 1)
        jr z,.w
        add hl,a
        ret
.w:     or a
        sbc hl,de
        ret

; ---------------------------------------------------------------- the drive loop's road call
road_in:
        HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        xor a
        ld (v_ncap),a
        ld a,(v_active)
        or a
        jr z,.out
        call mclk
        ld (v_m0),hl
        ld hl,(SITE_LOCAL_VAR_WINDOW_KEY)
        ld (v_key),hl
.out:   ld a,D_ROAD
        jr road_end
road_out:
        HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        ld a,(v_active)
        or a
        jr z,.out
        call mclk
        ld de,(v_m0)
        or a
        sbc hl,de
        ld (v_road),hl
        ld hl,(SITE_LOCAL_VAR_WINDOW_KEY)
        ld de,(v_key)
        or a
        sbc hl,de
        ld a,h
        or l
        ld (v_reload),a
.out:   ld a,D_ROAD2
road_end:
        call hlib_r_set
.back:
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(vh_sp)
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- a figure is about to be plotted
plot_in:
        HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        xor a
        ld (v_rsum),a
        inc a
        ld (v_in),a
        ei
        push bc
        push de
        push hl
        ld a,(v_ncap)
        cp 2
        sbc a,a
        inc a
        ld (v_isobj),a          ; the shadow and the car first, then the objects (drawn with interrupts off)
        ld a,(v_ncap)
        cp MAXF
        jr nc,.out
        ld b,a
        add a,a
        ld c,a
        add a,a
        add a,c
        ld de,v_cap
        add de,a                ; DE = its place in the list
        ld a,b
        cp 2
        jr c,.car
        ld a,ixl                ; an object: its record names it
        ld (de),a
        ld a,(ix + 8)
        jr .pic
.car:   ld (de),a
        ld a,(SITE_LOCAL_VAR_CAR_PICTURE)
.pic:   cp NPIC
        jr nc,.out
        inc de
        add a,a
        ld b,a
        ld hl,SITE_LOCAL_VAR_SPRITE_TABLE
        add hl,a
        ld a,(hl)
        and 1
        or b
        ld (de),a
        inc de
        push de
        ld hl,(SITE_LOCAL_VAR_PLOT_X)
        ld de,(SITE_LOCAL_VAR_WINDOW_X)
        add hl,de
        add hl,hl
        add hl,hl
        pop de
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        push hl
        ld hl,(SITE_LOCAL_VAR_PLOT_Y)
        ld de,(SITE_LOCAL_VAR_WINDOW_Y)
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,v_ncap
        inc (hl)
.out:   di
        xor a
        ld (v_in),a
        ld a,(v_isobj)
        or a
        ld a,D_PLOT
        jr z,.r
        ld a,D_OBJ
.r:     call hlib_r_set
        ld a,(v_rsum)
        call hlib_r_add
        ld a,(v_isobj)
        or a
        pop hl
        pop de
        pop bc
        jr nz,.obj
        pop af
        ld sp,(vh_sp)
        HLIB_R_OUT
        jp ven_car
.obj:   pop af
        ld sp,(vh_sp)
        HLIB_R_OUT
        jp ven_obj

; ---------------------------------------------------------------- the drive loop's copy call
commit: HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,(v_active)
        or a
        jp z,first
        call mclk
        xor a
        ld (v_rsum),a
        inc a
        ld (v_in),a
        ei                      ; (a frame's interrupt would be lost in a long stretch without)
        call cost
        ld (v_cost),hl
.pend:  ld a,(v_pend)           ; the last view handed over is not begun yet
        or a
        jr nz,.pend
        call fill
        di
        ld hl,(v_cost)          ; the frame the original's time is up in
        ld de,(v_budget)
        or a
        sbc hl,de
        ld a,(v_frame)
        add a,LAG
        ld de,FLINES - 4
.due:   bit 7,h
        jr nz,.set
        inc a
        or a
        sbc hl,de
        jr .due
.set:   ld ix,(v_n)
        ld de,-BUF
        add ix,de
        nextreg 0x50,BUF_PAGE
        ld (ix + S_END),a
        nextreg 0x50,255
        ld a,1
        ld (v_pend),a
        ei
.wait:  call given              ; until the original's time is up
        ld de,(v_cost)
        or a
        sbc hl,de
        bit 7,h
.neg_wait: jr nz,.wait
        di
        ld hl,(v_budget)        ; (below zero: the pass ends inside a frame whose lines are not booked yet)
        or a
        sbc hl,de
        ex de,hl
        bit 7,d
        jr nz,.cap
        ex de,hl
        ld de,CAP
        or a
        sbc hl,de
        jr nc,.cap              ; far behind: not all of it is won back
        add hl,de
        ex de,hl
.cap:   ld (v_budget),de
        xor a
        ld (v_in),a
        call mclk
        ld (v_mstart),hl
        ld a,1
        ld (v_reload),a         ; until this pass draws its road, all of it is priced alike
.neg_r: ld a,D_COMMIT
        call hlib_r_set
        ld a,(v_rsum)
        call hlib_r_add
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld hl,-VIEW_H * 24      ; the registers as the copy leaves them
        add hl,bc
        push hl
        ld hl,(SITE_LOCAL_VAR_ROW_TABLE)
        inc h
        push hl
        pop ix
        ld e,(ix - 2)
        ld d,(ix - 1)
        ld hl,25
        add hl,de
        ex de,hl
        ld hl,(SITE_LOCAL_VAR_BUFFER_START)
        ld bc,VIEW_H * 27
        add hl,bc
        pop bc
        pop af
        ld a,0
        jr c,.cy
        ld sp,(vh_sp)
        dec sp
        dec sp
        push hl
        ld hl,0x0042            ; A = 0; Z, N
        jr .af
.cy:    ld sp,(vh_sp)
        dec sp
        dec sp
        push hl
        ld hl,0x0043
.af:    ex (sp),hl
        pop af
        inc sp
        inc sp
        HLIB_R_OUT
        jp ven_done

; the game's own copy is done: the engine on
on:     HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        ld a,(v_on)
        or a
        jr z,.out
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        ld hl,0
        ld (v_mbase),hl
        call line
        ld (v_mline),hl
        ld (vi_l0),hl           ; (the budget counts from here)
        call afresh
        ld a,1
        ld (v_active),a
        nextreg 0x07,3
.out:   ld a,D_ON
        jp road_end

; the first pass of a stage: the game's own copy at the game's own speed (then `on`)
first:  ld a,(v_on)
        or a
        jr z,.game              ; the option: the original look
        call fill
        ld hl,(v_b)
        ld de,(v_n)
        ld (v_b),de
        ld (v_n),hl
        ld a,1
        ld (v_k),a
        ld (v_m),a
        xor a
        ld (v_pend),a
        ld (v_dirty),a
        ld (v_ready),a
        ld (v_jump),a
.game:  ld a,D_FIRST
        call hlib_r_set
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(vh_sp)
        HLIB_R_OUT
        jp ven_copy

; HL = the lines given so far, this frame's until now with them; interrupts on (read again when one came). AF, BC, DE lost
given:  ld a,(v_frame)
        push af
        call at
        ld de,(v_budget)
        add hl,de
        pop de
        ld a,(v_frame)
        cp d
        jr nz,given
        ret

; from here on this pass costs its time again: the time before (a wait for a key) is out of the clock. Interrupts off.
; The next key reading then comes as long after this one as in the original. AF, BC, DE, HL lost
afresh: call mclk
        ld (v_mstart),hl
        call at                 ; the lines of this frame that are gone are not this pass's
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
        ld (v_budget),hl
        ld a,1
        ld (v_reload),a         ; (the road is not drawn yet in what is counted now)
        ret

; the game waited for a key inside the drive loop (the pause, after the last pass)
resume: HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        ld a,(v_active)
        or a
        call nz,afresh
        ld a,D_WAIT
        jp road_end

; HL = the main clock now: HL = what this pass cost the original, in lines
cost:   ld de,(v_mstart)
        or a
        sbc hl,de               ; the pass's lines at 28 MHz
        ld a,h
        cp high WAITED
        jr c,.work
.waited:                        ; more: it waited for a key (a pause), its time is up already
        ld hl,COPYL
        ret
.work:
        ld a,(v_reload)
        or a
        ld de,0
        jr nz,.all              ; a new map window was fetched: no clean time for the road
        ld de,(v_road)
        or a
        sbc hl,de
        jr c,.waited            ; less than the road alone: a pause so long that the clock went round
        push hl
        ld hl,ROAD0 * 32        ; the factor = the road's known time / the time it took here, x 32
        ld a,(SITE_LOCAL_VAR_CAMERA_X)
        and 1
        push af
        jr z,.e
        ld hl,ROAD1 * 32
.e:     ld a,d
        or e
        jr nz,.nz
        inc e
.nz:    call div16
        ld de,FACT_LO           ; (a missed interrupt gives a false time)
        or a
        sbc hl,de
        jr nc,.lo
        ld hl,0
.lo:    ld de,FACT_HI - FACT_LO
        or a
        sbc hl,de
        jr c,.hi
        ld hl,0
.hi:    ld de,FACT_HI
        add hl,de
        ld de,(v_factor)        ; one part in four of the new one
        push hl
        ld h,d
        ld l,e
        add hl,hl
        add hl,de
        pop de
        add hl,de
        srl h
        rr l
        srl h
        rr l
        ld (v_factor),hl
        pop af
        ld de,ROAD0
        jr z,.e2
        ld de,ROAD1
.e2:    pop hl
.all:   push de
        ex de,hl
        ld bc,(v_factor)
        call mul5
        pop de
        add hl,de
        ld de,COPYL - OVER_C
        add hl,de
        ld a,(v_ncap)
        ld e,a
        ld d,OVER_P
        mul d,e
        or a
        sbc hl,de
        ret

; HL = DE * BC / 32 (DE < 1024, BC < 1024)
mul5:   push de
        ld d,b
        mul d,e                 ; low * high
        ld h,e
        ld l,0
        pop de
        push de
        ld e,c
        mul d,e                 ; high * low
        ld a,e
        add a,h
        ld h,a
        ld a,d
        adc a,0
        ld (v_top),a
        pop de
        push de
        ld e,b
        mul d,e                 ; high * high
        ld a,(v_top)
        add a,e
        ld (v_top),a
        pop de
        ld d,c
        mul d,e                 ; low * low
        add hl,de
        ld a,(v_top)
        adc a,0
        ld b,5
.s:     srl a
        rr h
        rr l
        djnz .s
        ret

; the view of this pass into the free state: map window, camera, figures
fill:   nextreg 0x50,BUF_PAGE
        ld hl,(v_n)
        ld de,-BUF - S_MAP
        add hl,de
        ex de,hl
        ld hl,SITE_LOCAL_VAR_TILE_MAP
        ld bc,MAPW * 16
        ldir                    ; DE = the fields
        ld hl,(SITE_LOCAL_VAR_CAMERA_X)
        call .pix
        ld hl,(SITE_LOCAL_VAR_CAMERA_Y)
        call .put
        ld hl,(SITE_LOCAL_VAR_WINDOW_X)
        call .pix
        ld hl,(SITE_LOCAL_VAR_WINDOW_Y)
        call .put
        inc de
        inc de
        ld a,(v_ncap)
        ld (de),a
        ld hl,S_FIG - S_N
        add hl,de
        ex de,hl
        ld hl,v_cap
        ld bc,MAXF * FIGSZ
        ldir
        nextreg 0x50,255
        ret
.pix:   add hl,hl
        add hl,hl
.put:   ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ex de,hl
        ret

; ---------------------------------------------------------------- the engine off, the last view whole
stop:   HLIB_R_IN
        ld (vh_sp),sp
        ld sp,vh_stack
        push af
        push bc
        push de
        push hl
        ld a,(v_active)
        or a
        jp z,.out
        call mclk               ; what the original took to come here from its last key reading
        call cost
        ld de,-COPYL
        add hl,de
        ld (v_cost),hl
        ld a,(v_m)              ; no more steps: the next view itself, or this one's end
        ld (v_k),a
        xor a
        ld (v_jump),a
        ld a,(v_pend)
        xor 1
        ld (v_dirty),a
        jr nz,.go
        push ix
        ld ix,(v_n)
        ld de,-BUF
        add ix,de
        nextreg 0x50,BUF_PAGE
        ld a,(v_frame)
        ld (ix + S_END),a       ; due now
        nextreg 0x50,255
        pop ix
.go:    xor a
        ld (v_rsum),a
        ld a,1
        ld (v_in),a
        ld a,(v_frame)
        ld b,a
        ei
.w:     ld a,(v_frame)
        cp b
        jr z,.w
        ld hl,v_pend
        ld a,(v_dirty)
        or (hl)
        ld hl,v_ready
        or (hl)
        jr nz,.w
.time:  call given
        ld de,(v_cost)
        or a
        sbc hl,de
        bit 7,h
        jr nz,.time
        di
        xor a
        ld (v_in),a
        ld (v_active),a
        ld a,(v_spd)
        nextreg 0x07,a
        ld a,D_BOX
        call hlib_r_set
        ld a,(v_rsum)
        call hlib_r_add
        jp road_end.back
.out:   ld a,D_BOX
        jp road_end

; ---------------------------------------------------------------- setup: the figure pictures at every pixel shift
; Every picture both ways round and moved 0 to 7 pixels right, a mask byte and a picture byte in turn, one byte a row
; wider than the game's: made from the game's own memory at the start (slots 2 and 3 hold its pages 0 and 1).
make:   HLIB_SPEED_IN_ABC v_spd
        nextreg 0x52,0
        nextreg 0x53,1
        ld iy,v_meta
        ld de,GFX_WIN
        xor a
        ld (v_i),a
.pic:   ld (f_src),de           ; DE = where the picture's rows go
        ld a,(v_i)
        add a,a
        ld hl,SITE_LOCAL_VAR_SPRITE_TABLE - GFX_WIN
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        and 1
        ld (v_isb),a            ; which way round the game holds it now
        res 0,l
        res 7,h
        ld c,(hl)               ; rows
        inc hl
        ld a,(hl)
        inc hl
        srl a
        ld (f_w),a              ; picture bytes a row
        ld (iy + 0),e
        ld (iy + 1),d
        ld (iy + 2),c
        inc a
        ld (iy + 3),a
        ld de,4
        add iy,de
.row:   push bc
        ld de,g_p0
        call .load
        ld de,g_m0
        call .load
        push hl
        ld hl,g_p0
        ld de,g_p1
        call .turn
        ld hl,g_m0
        ld de,g_m1
        call .turn
        ld a,(v_isb)
        ld b,0                  ; as held: pages of this side
        or a
        jr z,.s1
        ld b,8
.s1:    ld ix,g_p0
        call .shifts
        ld a,(v_isb)
        ld b,8
        or a
        jr z,.s2
        ld b,0
.s2:    ld ix,g_p1
        call .shifts
        ld a,(f_w)
        inc a
        add a,a
        ld hl,(f_src)
        add hl,a
        ld (f_src),hl
        pop hl
        pop bc
        dec c
        jr nz,.row
        ld de,(f_src)
        ld hl,v_i
        inc (hl)
        ld a,(hl)
        cp NPIC
        jp nz,.pic
        nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        HLIB_SPEED_OUT_A v_spd
        ret
; a row's bytes from HL to DE + 1; the byte after them = the byte before them
.load:  ld a,(de)
        push af
        inc de
        ld a,(f_w)
        ld c,a
        ld b,0
        ldir
        pop af
        ld (de),a
        ret
; the row at HL (with its two edge bytes) turned round to DE
.turn:  ld a,(f_w)
        inc a
        add hl,a                ; its last byte (the edge)
        inc a
        ld b,a
.t:     ld a,(hl)
        mirror a
        ld (de),a
        inc de
        dec hl
        djnz .t
        ret
; the row at IX (masks G_MASK further on), 8 shifts, to pages GFX_PAGE + B ..
.shifts:
        ld a,b
        add a,GFX_PAGE
        ld (g_page),a
        ld b,0
.s:     ld a,(g_page)
        add a,b
        nextreg 0x54,a
        push ix
        ld hl,(f_src)
        ld a,(f_w)
        inc a
        ld c,a
.b:     ld d,(ix + G_MASK)
        ld e,(ix + G_MASK + 1)
        bsrl de,b
        ld (hl),e
        inc hl
        ld d,(ix + 0)
        ld e,(ix + 1)
        bsrl de,b
        ld (hl),e
        inc hl
        inc ix
        dec c
        jr nz,.b
        pop ix
        inc b
        bit 3,b
        jr z,.s
        ret
code_end:
        ASSERT code_end <= 0x3000
        ASSERT WAITED / 32 * FACT_HI + ROAD1 + COPYL < ENOUGH

; ---------------------------------------------------------------- variables
        ORG 0x3000
v_r:    ds 3,0
v_active: db 0                  ; 1: the engine shows the road window
v_on:   db 1                    ; the option byte: 1 a new view every frame (default), 0 the original look
v_in:   db 0                    ; 1: a hook waits with interrupts on (CODE_PAGE stays at slot 1)
v_spd:  db 0                    ; the speed the game was running at
v_frame: db 0                   ; frames since the engine was on
v_ready: db 0                   ; a view is drawn, not yet on the screen
v_dirty: db 0                   ; the view due is not drawn yet
v_pend: db 0                    ; state N holds a new pass's view
v_jump: db 0                    ; the way from A to B is no way (a restart)
v_k:    db 1                    ; step K of M from view A to view B
v_m:    db 1
v_step: dw 0
v_frac: db 0
v_full: db 0
v_a:    dw STATE0
v_b:    dw STATE0 + STATESZ
v_n:    dw STATE0 + 2 * STATESZ
v_dcx:  db 0
v_dcy:  db 0
v_na:   db 0
v_nb:   db 0
v_x:    dw 0                    ; the view, world pixels
v_y:    dw 0
v_ax:   dw 0                    ; the buffer's corner
v_ay:   dw 0
v_fx:   db 0
v_fy:   db 0
v_src:  dw BUF
v_shift: db 0
v_ctime: db 95                  ; lines the copy takes, and a view: measured
v_vtime: db 95
v_rel:  dw 0                    ; lines the game's handler took this frame
v_budget: dw 0                  ; lines of the original's time given so far, less the passes done
v_cost: dw 0
v_mbase: dw 0                   ; the main clock (mclk)
v_mline: dw 0
v_mstart: dw 0
v_m0:   dw 0
v_road: dw 1
v_key:  dw 0
v_reload: db 0
v_factor: dw 7 * 32             ; 28 MHz over 3.5 MHz, x 32: measured at every pass
v_top:  db 0
v_self: dw 0
v_other: dw 0
v_isb:  db 0
v_i:    db 0
v_cnt:  db 0
v_out:  dw 0
v_px:   dw 0                    ; (an item's layout)
v_py:   dw 0
v_dx:   db 0
v_dy:   db 0
f_x:    dw 0
f_y:    dw 0
f_w:    db 0
f_line: db 0
f_rows: db 0
f_src:  dw 0
f_skip: dw 0
f_hl:   dw 0
g_page: db 0
vi_r:   db 0
v_rsum: db 0                    ; R steps of the interrupts since a hook began to wait
vi_r1:  db 0
vi_r2:  db 0
vi_l0:  dw 0
v_gone: dw 0
vi_sp:  dw 0
vi_sp2: dw 0
vh_sp:  dw 0
v_ncap: db 0
v_isobj: db 0
v_cap:  ds MAXF * FIGSZ,0
v_meta: ds NPIC * 4,0
items_a: ds MAXF * ITEMSZ,0
items_b: ds MAXF * ITEMSZ,0
; rows for make: an edge byte, up to 8 bytes, an edge byte
g_p0:   ds 11,0
g_m0:   ds 11,0xFF
g_p1:   ds 11,0
g_m1:   ds 11,0
G_MASK  EQU g_m0 - g_p0
        ASSERT g_m1 - g_p1 == G_MASK
        ds 96,0
vh_stack:
        ds 160,0
vi_stack:
vars_end:
        ASSERT vars_end <= 0x386E

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
h_isr:  push af
        ld a,r
        nextreg 0x51,CODE_PAGE
        jp isr
ven_isr_game:
        nextreg 0x51,255
ven_isr_hook:
        ld r,a
        pop af
        ei
        ret
h_road: di
        nextreg 0x51,CODE_PAGE
        call road_in
        nextreg 0x51,255
        ei
        call SITE_LOCAL_ROAD
        di
        nextreg 0x51,CODE_PAGE
        call road_out
        nextreg 0x51,255
        ei
        ret
h_plot: di
        nextreg 0x51,CODE_PAGE
        jp plot_in
ven_car:
        nextreg 0x51,255
        ei
        jp SITE_LOCAL_PLOTTER
ven_obj:                        ; a frame's interrupt would be lost in the game's DI: on for the plotter, off again after it
        nextreg 0x51,255
        ei
        call SITE_LOCAL_PLOTTER
        di
        ret
h_commit:
        di
        nextreg 0x51,CODE_PAGE
        jp commit
ven_done:
        nextreg 0x51,255
        ei
        ret
ven_copy:
        nextreg 0x51,255
        ei
        call SITE_LOCAL_COPY
        di
        nextreg 0x51,CODE_PAGE
        call on
        nextreg 0x51,255
        ei
        ret
h_wait: call SITE_LOCAL_KEY_WAIT        ; the drive loop waits for a key
        di
        nextreg 0x51,CODE_PAGE
        call resume
        nextreg 0x51,255
        ei
        ret
h_box:  di
        nextreg 0x51,CODE_PAGE
        call stop
        nextreg 0x51,255
        ei
        ld ix,SITE_LOCAL_VAR_BOX_RECORD
        jp SITE_LOCAL_BOX_ENTRY + 4
h_end1: di
        nextreg 0x51,CODE_PAGE
        call stop
        nextreg 0x51,255
        ei
        ld (SITE_LOCAL_VAR_TRAINING),a
        ret
h_end2: di
        nextreg 0x51,CODE_PAGE
        call stop
        nextreg 0x51,255
        ei
        ld a,(SITE_LOCAL_VAR_ABANDONED)
        ret
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3A00
        ORG 0x3FFF
        db 0
page_end:

; ---- the tile columns (COL_PAGE): 13 columns of 9 tiles, BC = the first tile's place in the map window. A tile's 16 words
; are popped from its picture and stored at fixed buffer places (26 T a word). Interrupts are off: SP is in the pictures.
        ORG COLS
cols:
COL     = 0
        DUP 13
LINE    = 0
        DUP 9
        ld a,(bc)
        ld d,a
        ld e,32
        mul d,e
        add de,SITE_LOCAL_VAR_TILES
        ex de,hl
        ld sp,hl
        add bc,MAPW
        DUP 16
        pop hl
        ld (BUF + LINE * ROWB + COL),hl
LINE    = LINE + 1
        EDUP
        EDUP
        add bc,1 - 9 * MAPW
COL     = COL + 2
        EDUP
        jp cols_ret
cols_end:

; ---- setup (stub bank, 0xD000): the figure pictures
        ORG 0x8000              ; not-address: where it is assembled (the columns' code covers its real place)
setup_at:
        DISP 0xD000             ; not-address: the loader stub's own setup origin
setup:  nextreg 0x51,CODE_PAGE
        call make
        nextreg 0x51,255
        ret
        ENT
setup_end:

        SAVEBIN "carlos_page.bin",page,page_end-page
        SAVEBIN "carlos_ven.bin",ven,ven_end-ven
        SAVEBIN "carlos_cols.bin",cols,cols_end-cols
        SAVEBIN "carlos_setup.bin",setup_at,setup_end-setup_at

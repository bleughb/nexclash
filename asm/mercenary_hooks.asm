; Mercenary: Escape from Targ (Novagen, 1987, 48K): the wireframe lines on a Layer 2 overlay over the game's own view.
;
; The game draws every line of its 208 x 112 view into a 1-bit back buffer with one of eight quadrant routines and
; copies the buffer to the screen, flipped, once a pass. All of that runs as before (the ULA keeps the horizon, its own
; lines, the timing and the R reads). Four hooks add the overlay:
;   h_qN   each quadrant routine's entry (its 3-byte LD A,(end)): the same pixels the routine is about to step through
;          (start, count, slope, carries and stops) plotted into the back Layer 2 buffer in the line colour, the line
;          noted; then the displaced load and on into the game's routine
;   h_copy the copy's LD HL,buffer (one instruction, after its LD A,14): the game's own copy at 28 MHz and the Layer 2
;          buffers swapped (NR 0x12), both while the video beam cannot show half of either (beam, below), and Layer 2
;          shown (hidden while the lift moves); a pace window pads to the copy's original time less the hooks' time
;          outside it (the debt)
;   h_clr  the view clear's LD (mode),A (after its LD A,2): the back buffer's noted lines plotted again in the transparent colour (a
;          full clear when the note list overflowed), then the displaced instructions; Layer 2 hidden when the crash's
;          effect count ends here (the game then fills the view)
;   h_main the main loop's CALL of its first routine: Layer 2 hidden while the lift moves
; The code page (CODE_PAGE) sits at slot 1 while a hook runs; the Layer 2 pages are mapped at slot 0 (the game runs
; in IM 2 from RAM and never calls the ROM) only while a line is plotted. Hooks give the caller's speed back and leave
; R as the original (the game takes random numbers from R).
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
ROM_PAGE EQU 25
L2_BANK0 EQU 16                 ; buffer 0: banks 16-18 (pages 32-37)
L2_BANK1 EQU 19                 ; buffer 1: banks 19-21 (pages 38-43)
TRANS   EQU 0xE3                ; Layer 2's transparent colour (NR 0x14 at its default)
VIEW_X  EQU 24                  ; not-address: the view's left pixel column on the screen
VIEW_Y  EQU 16                  ; not-address: the view's top pixel row
VIEW_W  EQU 208                 ; not-address: view width (26 bytes)
VIEW_H  EQU 112                 ; not-address: view rows
NREC    EQU 300                 ; lines a buffer's note list holds
RECSZ   EQU 5                   ; quadrant, x, y, count, slope
MODE_DOT EQU 0x05               ; the draw mode byte: dotted (DEC B), solid writes 0x10 (DJNZ)
COL_DOT EQU 0x6D                ; outdoors, dotted lines: grey (RRRGGGBB 011 011 01)
COL_SOLID EQU 0xB6              ; outdoors, solid lines: dark white, the panel's (the view never shows bright white)
HLIB_V_R EQU v_r
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 312
DELTA_LINE EQU 114              ; R: original M1s minus the hook's (hooklib.r_delta), measured by the verify
DELTA_COPY EQU 75
DELTA_CLR EQU 116
DELTA_MAIN EQU 117
COPY_T16 EQU 3843               ; the copy's original time from its LD HL (55,109 T) less the hook's own time outside the wait (about 1,300 T, centred between 6.5 x and 8 x), 1/16 lines at 3.5 MHz (measured by window_cases)
BEAM_TOP EQU 13                 ; the last video line (+ 1) a change of view may start on above the view (its first row is line 16)
BEAM_CHASE EQU 102              ; from this video line on, a copy at 28 MHz stays behind the beam to the view's last row (line 127)
DEBT_IN EQU 8                   ; 1/16 lines a hook spends at 3.5 MHz before its debt window opens (entry, exit)

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---------------------------------------------------------------- the eight entries: A = the quadrant
line1:  ld a,1
        jr line
line2:  ld a,2
        jr line
line3:  ld a,3
        jr line
line4:  ld a,4
        jr line
line5:  ld a,5
        jr line
line6:  ld a,6
        jr line
line7:  ld a,7
        jr line
line8:  ld a,8
        jr line
; E = x, L = y, E' = the slope, (end x) / (end y) the stop: the game's routine is about to draw from here
line:   HLIB_R_IN
        ld (v_sp),sp
        ld sp,v_stack
        HLIB_SPEED_IN v_spd
        push af
        push bc
        push de
        push hl
        push ix
        ld (v_pq),a
        ld a,e
        ld (v_px),a
        ld a,l
        ld (v_py),a
        exx
        ld a,e
        exx
        ld (v_ps),a
        call hlib_debt_open
.neg_on: ld a,(v_on)
        or a
        jr z,.out
        ld a,(v_pq)             ; the count: the major axis from the start to the stop, + 1
        cp 1
        jr z,.yup
        cp 3
        jr z,.yup
        cp 6
        jr z,.ydn
        cp 7
        jr z,.ydn
        cp 4
        jr z,.xdn
        cp 5
        jr z,.xdn
        ld a,(SITE_LOCAL_VAR_END_X)     ; 2, 8: x up
        ld hl,v_px
        sub (hl)
        jr .cnt
.xdn:   ld a,(SITE_LOCAL_VAR_END_X)
        ld b,a
        ld a,(v_px)
        sub b
        jr .cnt
.yup:   ld a,(SITE_LOCAL_VAR_END_Y)
        ld hl,v_py
        sub (hl)
        jr .cnt
.ydn:   ld a,(SITE_LOCAL_VAR_END_Y)
        ld b,a
        ld a,(v_py)
        sub b
.cnt:   inc a
        ld (v_pn),a
        call note
        call colour
        ld c,a
        call plot
        nextreg 0x50,255
.out:   ld a,DEBT_IN
        call hlib_debt_close
        ld a,DELTA_LINE
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
.neg_spd: HLIB_SPEED_OUT v_spd
        ld sp,(v_sp)
        HLIB_R_OUT
        ret

; the line colour -> A: underground the room's PAPER (a dark room stays dark), outdoors grey dotted / dark white solid
colour: ld a,(SITE_LOCAL_VAR_UNDERGROUND)
        or a
        jr z,.out
        ld a,(SITE_LOCAL_VAR_ROOM_COLOUR)
        rrca
        rrca
        rrca
        and 0x0F                ; bright, paper
        ld e,a
        ld d,0
        ld hl,spec
        add hl,de
        ld a,(hl)
        ret
.out:   ld a,(SITE_LOCAL_VAR_DRAW_MODE)
        cp MODE_DOT
.neg_col: ld a,COL_DOT
        ret z
        ld a,COL_SOLID
        ret

; note the line (v_pq .. v_ps) in the back buffer's list; a full list marks the buffer for a full clear
note:   ld a,(v_back)
        or a
        ld hl,v_n0
        ld de,list0
        jr z,.l
        ld hl,v_n1
        ld de,list1
.l:     ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = lines noted
        ld a,b
        cp high NREC
        jr c,.room
        jr nz,.full
        ld a,c
        cp low NREC
        jr c,.room
.full:  ld a,(v_back)
        or a
        ld hl,v_ovf0
        jr z,.f
        ld hl,v_ovf1
.f:     ld (hl),1
        ret
.room:  inc bc
        ld (hl),b
        dec hl
        ld (hl),c
        dec bc
        ld h,b
        ld l,c
        add hl,hl
        add hl,hl
        add hl,bc               ; 5n
        add hl,de
        ex de,hl
        ld hl,v_pq
        ld bc,RECSZ
        ldir
        ret

; plot the line v_pq (quadrant), v_px, v_py, v_pn (count), v_ps (slope) in colour C into the back buffer.
; The caller puts NR 0x50 back.
plot:   ld a,(v_px)
        cp VIEW_W
        ret nc
        ld a,(v_py)
        cp VIEW_H
        ret nc
        add a,VIEW_Y
        ld ixl,a                ; the screen row
        rlca
        rlca
        rlca
        and 7                   ; 32 rows an 8K page
        ld b,a
        ld a,(v_bpage)
        add a,b
        ld ixh,a
        nextreg 0x50,a
        ld a,ixl
        and 31
        ld h,a
        ld a,(v_px)
        add a,VIEW_X
        ld l,a
        ld a,(v_pn)
        ld b,a
        ld a,(v_ps)
        ld e,a
        ld d,0x80               ; the fraction starts at a half, as the game's
        ld a,(v_pq)
        dec a
        jp z,q1
        dec a
        jp z,q2
        dec a
        jp z,q3
        dec a
        jp z,q4
        dec a
        jp z,q5
        dec a
        jp z,q6
        dec a
        jp z,q7
        jp q8

; the steps, as the game's routines take them: the fraction += slope; its carry steps the minor axis, which stops
; the line where the game's does (x 0 / 207, row 0 / 111 of the view); the major axis steps every pixel
        MACRO ROW_DOWN           ; screen row + 1: H within the page, the next page after 32 rows
        inc h
        bit 5,h
        jr z,$+12
        ld h,0
        ld a,ixh
        inc a
        ld ixh,a
        nextreg 0x50,a
        ENDM
        MACRO ROW_UP             ; screen row - 1
        dec h
        bit 7,h
        jr z,$+12
        ld h,31
        ld a,ixh
        dec a
        ld ixh,a
        nextreg 0x50,a
        ENDM
        MACRO MIN_XL             ; minor x - 1: the game stops left of x 0
        ld a,l
        cp VIEW_X
        ret z
        dec l
        ENDM
        MACRO MIN_XR             ; minor x + 1: the game stops right of x 207
        ld a,l
        cp VIEW_X + VIEW_W - 1
        ret z
        inc l
        ENDM
        MACRO MIN_YD             ; minor y + 1: the game stops below row 111
        ld a,ixl
        cp VIEW_Y + VIEW_H - 1
        ret nc
        inc ixl
        ROW_DOWN
        ENDM
        MACRO MIN_YU             ; minor y - 1: the game stops above row 0
        ld a,ixl
        cp VIEW_Y + 1
        ret c
        dec ixl
        ROW_UP
        ENDM
        MACRO MAJ_YD             ; major y + 1: no stop in the game; never past the buffer's last row
        ld a,ixl
        cp 191
        ret nc
        inc ixl
        ROW_DOWN
        ENDM
        MACRO MAJ_YU             ; major y - 1: never above the buffer's first row
        ld a,ixl
        or a
        ret z
        dec ixl
        ROW_UP
        ENDM
        MACRO FRAC
        ld a,d
        add a,e
        ld d,a
        ENDM

q1:     ld (hl),c               ; y + 1, x - 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_XL
.j:     MAJ_YD
        jr q1
q2:     ld (hl),c               ; x + 1, y + 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_YD
.j:     inc l
        jr q2
q3:     ld (hl),c               ; y + 1, x + 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_XR
.j:     MAJ_YD
        jr q3
q4:     ld (hl),c               ; x - 1, y + 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_YD
.j:     dec l
        jr q4
q5:     ld (hl),c               ; x - 1, y - 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_YU
.j:     dec l
        jr q5
q6:     ld (hl),c               ; y - 1, x - 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_XL
.j:     MAJ_YU
        jr q6
q7:     ld (hl),c               ; y - 1, x + 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_XR
.j:     MAJ_YU
        jr q7
q8:     ld (hl),c               ; x + 1, y - 1
        dec b
        ret z
        FRAC
        jr nc,.j
        MIN_YU
.j:     inc l
        jr q8

; ---------------------------------------------------------------- the copy: the game's own, and the swap
; The view is shown on two layers: the ULA's lines (the copy, 31 to 38 lines of the beam at 28 MHz) under the Layer 2 lines
; (one register write). A frame must show both old or both new, so the beam's place decides the order:
;   line 128 up to BEAM_TOP - 1 (outside the view): the swap, then the copy, which starts above the beam and is faster
;   BEAM_CHASE to 127: the copy, which stays behind the beam (this frame still shows the old view), then the swap
;                      once the beam has left the view
;   BEAM_TOP to BEAM_CHASE - 1: wait for BEAM_CHASE (inside the pace window, so the pad takes it off again)
copy:   HLIB_R_IN
        HLIB_SPEED_IN v_spdc
        push af
        push bc
        push de
        push hl
        call hlib_pace_open
        call beam
        ld (v_late),a
        or a
        call z,swap
        pop hl
        pop de
        pop bc
        pop af
        ld hl,.back
        push hl                 ; the copy's RET comes back here
        ld hl,SITE_LOCAL_BUFFER_TOP
        jp SITE_LOCAL_COPY + 5
.back:  push af
        push bc
        push de
        push hl
        ld a,(v_late)
        or a
        jr z,.neg_pace
        call off_view
        call swap
.neg_pace: ld a,(v_fast)
        or a
        jr nz,.nowait
        HLIB_SPEED_OUT_A v_spdc
        ld hl,COPY_T16
        ld a,(v_spdc)
        call hlib_pace_wait
.nowait: ld a,DELTA_COPY
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_spdc
        HLIB_R_OUT
        jp ven_ret

; beam: waits until a copy and its swap can go unseen -> A = 0 swap first, 1 copy first. off_view: waits until the beam is
; outside the view. A wait gives up after 65536 polls (no line counter). AF, BC, DE, HL lost.
beam:   ld de,0
.p:     call hlib_line          ; HL = the video line, 0 = the screen's first pixel row; DE kept
        ld a,h
        or a
        jr nz,.first
        ld a,l
        cp BEAM_TOP
        jr c,.first
        cp VIEW_Y + VIEW_H
        jr nc,.first
        cp BEAM_CHASE
        jr nc,.late
        dec de
        ld a,d
        or e
        jr nz,.p
.first: xor a
        ret
.late:  ld a,1
        ret
off_view:
        ld de,0
.p:     call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp BEAM_TOP
        ret c
        cp VIEW_Y + VIEW_H
        ret nc
        dec de
        ld a,d
        or e
        jr nz,.p
        ret

; the buffer drawn becomes the one shown; Layer 2 on unless the option is off or the lift moves
swap:   ld a,(v_back)
        xor 1
        ld (v_back),a
        ld b,L2_BANK0
        ld c,L2_BANK1 * 2
        jr nz,.b1
        ld b,L2_BANK1
        ld c,L2_BANK0 * 2
.b1:    ld a,b
.neg_swap: nextreg 0x12,a       ; the buffer just drawn is shown
        ld a,c
        ld (v_bpage),a          ; the other is drawn next
        ld a,(v_on)
        or a
        jr z,.hide
        ld a,(SITE_LOCAL_VAR_LIFT)
        or a
        jr nz,.hide
        ld a,2
        jr .vis
.hide:  xor a
.vis:   ld (v_vis),a
        ld bc,HW_PORT_LAYER2
        out (c),a
        ret

; ---------------------------------------------------------------- the clear: the back buffer's lines in transparent
clr:    HLIB_R_IN
        ld (v_sp),sp
        ld sp,v_stack
        HLIB_SPEED_IN v_spd
        push af
        push bc
        push de
        push hl
        push ix
        call hlib_debt_open
        ld a,(SITE_LOCAL_VAR_UNDERGROUND)
        or a
        jr nz,.on
        ld a,(SITE_LOCAL_VAR_EFFECT)
        dec a
        call z,hide             ; the count's last pass: the game's fill of the view comes next, nothing may lie over it
.on:    call wipe
        nextreg 0x50,255
        ld a,DEBT_IN
        call hlib_debt_close
        ld a,DELTA_CLR
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_spd
        ld sp,(v_sp)
        HLIB_R_OUT
        ret

wipe:   ld a,(v_back)
        or a
        ld hl,v_n0
        ld de,list0
        ld ix,v_ovf0
        jr z,.l
        ld hl,v_n1
        ld de,list1
        ld ix,v_ovf1
.l:     ld c,(hl)
        inc hl
        ld b,(hl)
        xor a
        ld (hl),a
        dec hl
        ld (hl),a               ; the list is empty again
        ld a,(ix+0)
        ld (ix+0),0
        or a
        jr nz,full
.neg_wipe: ld a,b
        or c
        ret z
.r:     push bc
        ex de,hl
        ld de,v_pq
        ld bc,RECSZ
        ldir
        push hl
        ld c,TRANS
        call plot
        pop de
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,.r
        ret

; every view row of the back buffer transparent (the note list overflowed)
full:   ld a,(v_bpage)
        ld b,4                  ; screen rows 0-127
.p:     nextreg 0x50,a
        push af
        push bc
        ld hl,0
        ld de,1
        ld bc,0x1FFF
        ld (hl),TRANS
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        ret

; hide: Layer 2 off, once the beam is outside the view. AF, BC, DE, HL lost.
hide:   ld a,(v_vis)
        or a
        ret z                   ; hidden already
        call off_view
        xor a
        ld (v_vis),a
        ld bc,HW_PORT_LAYER2
        out (c),a
        ret

; ---------------------------------------------------------------- the main loop: hide while the lift moves
main:   HLIB_R_IN
        push af
        push bc
        ld a,(SITE_LOCAL_VAR_LIFT)
        or a
        jr z,.out
        push de
        push hl
        call hide
        pop hl
        pop de
.out:   ld a,DELTA_MAIN
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        ret

; the Spectrum colours (bright << 3 | colour) as Layer 2 RRRGGGBB; bright magenta is 0xE7, not the transparent 0xE3
spec:   db 0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6
        db 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF
code_end:
        ASSERT code_end <= 0x2E00

        ORG 0x2E00
v_r:    ds 3,0
v_pace: ds 26,0
v_spd:  db 0                    ; the line / clear hooks' latched speed
v_spdc: db 0                    ; the copy hook's latched speed
v_sp:   dw 0                    ; the game's SP while a hook runs on its own stack
v_on:   db 1                    ; the option byte: 1 coloured lines (default), 0 the original look (no Layer 2)
v_fast: db 0                    ; the option byte: 1 no pace window (full speed), 0 the original pace (default)
v_back: db 1                    ; the buffer being drawn (0 / 1); the other is shown
v_bpage: db L2_BANK1 * 2        ; its first 8K page
v_n0:   dw 0                    ; lines noted in buffer 0 / 1
v_n1:   dw 0
v_ovf0: db 0                    ; 1: buffer 0 / 1 needs a full clear
v_ovf1: db 0
v_pq:   db 0                    ; the line being plotted: quadrant, x, y, count, slope (a note's layout)
v_px:   db 0
v_py:   db 0
v_pn:   db 0
v_ps:   db 0
v_late: db 0                    ; this copy: 1 the swap waits for the beam to leave the view, 0 swapped before the copy
v_vis:  db 0                    ; the last value given to port 0x123B (2 shown, 0 hidden)
vars_end:
        ASSERT vars_end <= 0x2F00
        ORG 0x3000
v_stack:                        ; the hooks' own stack grows down from here (0x2F00-0x2FFF)
list0:  ds NREC * RECSZ,0
list0_end:
        ASSERT list0_end <= 0x386E
        ORG 0x3A00
list1:  ds NREC * RECSZ,0
list1_end:
        ASSERT list1_end <= page + 0x1FFF          ; inside the 8K code page (its last byte is the page end marker)
        ORG 0x3FFF
        db 0
page_end:

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
        MACRO VEN body, endv, site
        nextreg 0x51,CODE_PAGE
        call body
        nextreg 0x51,255
        ld a,(endv)
        jp site + 3
        ENDM
h_q1:   VEN line1, SITE_LOCAL_VAR_END_Y, SITE_LOCAL_LINE_Q1
h_q2:   VEN line2, SITE_LOCAL_VAR_END_X, SITE_LOCAL_LINE_Q2
h_q3:   VEN line3, SITE_LOCAL_VAR_END_Y, SITE_LOCAL_LINE_Q3
h_q4:   VEN line4, SITE_LOCAL_VAR_END_X, SITE_LOCAL_LINE_Q4
h_q5:   VEN line5, SITE_LOCAL_VAR_END_X, SITE_LOCAL_LINE_Q5
h_q6:   VEN line6, SITE_LOCAL_VAR_END_Y, SITE_LOCAL_LINE_Q6
h_q7:   VEN line7, SITE_LOCAL_VAR_END_Y, SITE_LOCAL_LINE_Q7
h_q8:   VEN line8, SITE_LOCAL_VAR_END_X, SITE_LOCAL_LINE_Q8
; the copy's LD HL,buffer (after its LD A,14) -> JP h_copy: the body runs the game's copy and comes back through ven_ret
h_copy: nextreg 0x51,CODE_PAGE
        jp copy
ven_ret: nextreg 0x51,255
        ret
; the clear's LD (nn),A (after its LD A,2) -> JP h_clr: the body, then the displaced instruction and on
h_clr:  nextreg 0x51,CODE_PAGE
        call clr
        nextreg 0x51,255
        ld (SITE_LOCAL_VAR_CLEAR_MODE),a
        jp SITE_LOCAL_CLEAR + 5
; the main loop's CALL first -> CALL h_main: the body, then the displaced call's routine
h_main: nextreg 0x51,CODE_PAGE
        call main
        nextreg 0x51,255
        jp SITE_LOCAL_MAIN_FIRST
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3A00

; ---- setup (stub bank, 0xD000): both Layer 2 buffers transparent, the clip window over the view, Layer 2 hidden
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window the Layer 2 pages are mapped into
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  ld a,L2_BANK0 * 2
        call .buf
        ld a,L2_BANK1 * 2
        call .buf
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,L2_BANK0   ; buffer 0 shown, buffer 1 drawn first
        nextreg 0x14,TRANS
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip index to x1
        nextreg 0x18,VIEW_X
        nextreg 0x18,VIEW_X + VIEW_W - 1
        nextreg 0x18,VIEW_Y
        nextreg 0x18,VIEW_Y + VIEW_H - 1
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a               ; hidden until the first copy of play
        ret
.buf:   ld b,4                  ; the four pages of screen rows 0-127
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),TRANS
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        ret
setup_end:

        SAVEBIN "mercenary_page.bin",page,page_end-page
        SAVEBIN "mercenary_ven.bin",ven,ven_end-ven
        SAVEBIN "mercenary_setup.bin",setup,setup_end-setup

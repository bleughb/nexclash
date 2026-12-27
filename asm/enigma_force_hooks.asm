; Enigma Force (Beyond 1985, 128K): people, blasts and beams in their own colours on Layer 2, drawn in the game's own order.
; Engine nexclash/enigma_force.py, facts games/enigma_force.md, places docs/sites/enigma_force.json (SITE_* names).
;
; The game makes its view (28 x 8 cells) in a buffer: the room, then people and shots from far to near. The interrupt handler
; copies the buffer to the screen. The hooks draw people, blasts and beams on a hidden Layer 2 picture instead, in the same
; order; the buffer keeps the room alone. Right after the copy the hidden picture is shown.
;   h_pass, h_end  a pass begins (the list of people, the ending): the hidden picture is emptied
;   h_fig          the plotter: a ready coloured picture, turned round by copying it backwards
;   h_down, h_level  the two loops of a beam
;   h_show         the copy is done: the pictures change places (in the interrupt handler, at the game's speed)
;   h_ink, h_clr   the view gets ink = paper, or is cleared: the figures go with it
;   h_rnd          the random numbers are the game's own bytes: they get the original ones for the patched places
;   h_int          an interrupt that falls into a hook runs at the game's speed, with the ROM in slot 0
;
; Memory: this page is always in slot 1 (RAM; the game never reads or runs 0x2000-0x3FFF). Slot 0 holds a page of pictures or
; of Layer 2 only while the fast part runs. Pictures are copied from slot 0 with Layer 2's write-only mapping over it, so
; nothing of this page may be written while the mapping is on. Interrupts stay on all the time.
; Speed: all drawing stands between b_in and b_out at 28 MHz; the rest of the original's time is waited out at the caller's
; speed in loops of 26 T (v_debt, in such loops). R is not kept: the game never reads it.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_L2   EQU 32                  ; not-address: 32-33 picture A, 34-35 picture B, 36-37 always empty
SCR_A   EQU 184                 ; not-address: Layer 2 scroll: picture A in the view (lines 8-71)
SCR_B   EQU 56                  ; not-address: picture B
SCR_NO  EQU 120                 ; not-address: the empty lines
LEFT    EQU 16                  ; the view's first column on the screen
LINES   EQU 64
NKIND   EQU 10
K_ENEMY EQU 5                   ; kinds: 0-3 heroes, 4 Zoff, 5-8 enemies white, yellow, magenta, green, 9 shots
K_SHOT  EQU 9
UNIT    EQU 26                  ; T of a round of the waiting loop
MAXDEBT EQU 0x400               ; rounds that later hooks make good for at most
; the hooks' own time: parts at the caller's speed, taken off the original's at once
SLOW_FIG  EQU 620
SLOW_BEAM EQU 440
; ... and the fixed fast parts, in rounds
FAST_FIG  EQU 2
FAST_BEAM EQU 4
FAST_PASS EQU 83
; what a pass costs besides: the copy's hook, the interrupts' look where they are (4 to 5), and a little to be on the early side
SLOW_PASS EQU 31
; a random number through its hook: the next picture's hooks make it good
SLOW_RND  EQU 30

        ORG ORGP
v_span: DUP 2                   ; a picture's lines: first column drawn (64 bytes), last column drawn (64 bytes)
        ds 64,255
        ds 64,0
        EDUP
v_last: ds 128,K_ENEMY + 1      ; the last kind of each record (by its address's low bits): a dying enemy keeps his colour
        ALIGN 256
t_tab:  dw SITE_LOCAL_FIGURES_RED    : db 0,20
        dw SITE_LOCAL_FIGURES_CYAN   : db 1,20
        dw SITE_LOCAL_FIGURES_GREEN  : db 2,4
        dw SITE_LOCAL_FIGURES_YELLOW : db 3,20
        dw SITE_LOCAL_FIGURES_ZOFF   : db 4,20
        dw SITE_LOCAL_FIGURES_ENEMIES : db K_ENEMY,20
        dw SITE_LOCAL_FIGURES_BLASTS : db K_SHOT,11
sizes:  db 26,34, 18,34, 18,18  ; a picture with its margin: columns, lines
; the original's time for a picture, in rounds: size, turned round, x & 7
        MACRO OWE base,late,turn,step
.t = 0
        DUP 2
.x = 0
        DUP 8
        IF .x < 4
        dw (base + .t * turn + step * .x - SLOW_FIG) / UNIT
        ELSE
        dw (base + late + .t * turn + step * (8 - .x) - SLOW_FIG) / UNIT
        ENDIF
.x = .x + 1
        EDUP
.t = .t + 1
        EDUP
        ENDM
owe:    OWE 13923,284,4960,1920
        OWE 10370,-264,4256,1408
        OWE 5423,-136,2128,704
; the shifts the plotter writes into its own code: address, value, address, value by x & 7
        MACRO SHIFTS la,lb,ra,rb,big,small
.x = 0
        DUP 8
        IF .x < 4
        dw la : db (3 - .x) * big : dw lb : db (3 - .x) * small
        ELSE
        dw ra : db (.x - 4) * big : dw rb : db (.x - 4) * small
        ENDIF
.x = .x + 1
        EDUP
        ENDM
shifts: SHIFTS SITE_LOCAL_SMC_WIDE_LEFT_A,SITE_LOCAL_SMC_WIDE_LEFT_B,SITE_LOCAL_SMC_WIDE_RIGHT_A,SITE_LOCAL_SMC_WIDE_RIGHT_B,8,7
        SHIFTS SITE_LOCAL_SMC_SLIM_LEFT_A,SITE_LOCAL_SMC_SLIM_LEFT_B,SITE_LOCAL_SMC_SLIM_RIGHT_A,SITE_LOCAL_SMC_SLIM_RIGHT_B,6,5
        ASSERT high t_tab == high sizes
dirs:   ds NKIND * 80,0         ; per kind and picture: page (0: none), address, size (the build writes them)
        ALIGN 256
pal:    ds 256,0xE3             ; not-address: Layer 2 colours by entry (the build writes them)
white:  db 0xB6                 ; not-address: dark white, the steered hero's colour when v_white is set
heroes: db 0,0,0,0              ; the palette entries of the four heroes' bodies (the build writes them)
v_white: db 0                   ; an option: 1: the hero you steer is dark white
v_debt: dw 0
v_spd:  db 0                    ; the caller's speed
v_sl0:  db 0xFF                 ; what slot 0 holds in the fast part
v_shown: db 0                   ; the picture on show: 0 A, 1 B
v_hid:  db 1                    ; the picture being drawn
v_ready: db 0                   ; 1: it waits for the copy
v_gone: db 0                    ; 1: the view was cleared, 2: its ink is its paper: no figures
v_hl:   dw 0
v_bc:   dw 0
v_de:   dw 0
v_page: db 0
v_src:  dw 0
v_size: db 0
v_owe:  dw 0
v_x:    db 0
v_y:    db 0
v_w:    db 0
v_h:    db 0
v_n:    db 0
regs:   ds 20,0                 ; the start-up tail's register block
tailkeep: ds 128,0              ; the game's bytes under the start-up tail (the build writes them)

        INCLUDE "lib/hlib_speed.asm"

; ---------------------------------------------------------------- the interrupt handler's entry
h_first:                        ; the first interrupt: the bytes under the start-up tail come back
        push af
        push bc
        push de
        push hl
        ld hl,tailkeep
        ld de,SITE_START_TAIL
        ld bc,128
        ldir
        ld hl,h_int
        ld (SITE_LOCAL_INTERRUPT_ENTRY + 1),hl        ; not-address: the operand of the JP
        pop hl
        pop de
        pop bc
        pop af
h_int:  push af
        push hl
        ld hl,5
        add hl,sp
        ld a,(hl)               ; high byte of the interrupted address
        sub high f_lo
        cp high f_hi - high f_lo
        jr c,.fast
        pop hl
        push bc
        push de
        jp SITE_LOCAL_INTERRUPT_REST
.fast:  nextreg 0x50,0xFF
        ld a,(v_spd)
.neg_int: nextreg 0x07,a
        pop hl
        pop af
        call .run
        push af
        ld a,(v_sl0)
        nextreg 0x50,a
        pop af
        jp b_in
.run:   push af
        push bc
        push de
        jp SITE_LOCAL_INTERRUPT_REST

; ---------------------------------------------------------------- the copy is done (inside the interrupt handler)
h_show: ld sp,(SITE_LOCAL_VAR_STACK)
        ld hl,v_ready
        ld a,(hl)
        ld (hl),0
        inc l
.neg_gone: ld (hl),0             ; v_gone: the copy brings the view back
        or a
        call nz,change
        call show
        ld hl,SITE_LOCAL_VAR_FLAGS
        jp SITE_LOCAL_COPY_FLAGS
        ASSERT v_gone == v_ready + 1
        ASSERT high v_gone == high v_ready
change: ld a,(v_hid)
.neg_flip: ld (v_shown),a
        ld a,(v_white)
        or a
        ret z
        push bc                 ; the option: bodies of the four heroes, the steered one dark white
        ld a,(SITE_LOCAL_VAR_STEERED)
        ld c,a
        ld b,0
.h:     ld hl,heroes
        ld a,b
        add hl,a
        ld a,(hl)
        nextreg 0x40,a
        ld l,a
        ld h,high pal
        ld a,b
        cp c
        ld a,(hl)
        jr nz,.own
        ld a,(white)
.own:   nextreg 0x41,a
        inc b
        bit 2,b
        jr z,.h
        pop bc
        ret
; the picture v_shown, or none. A, F lost
show:   ld a,(v_gone)
        or a
        ld a,SCR_NO
        jr nz,.s
        ld a,(v_shown)
        rrca                    ; 0 or 128
        add a,SCR_A
.s:     nextreg 0x17,a
        ret
        ASSERT ((SCR_A + 128) & 255) == SCR_B

; ---------------------------------------------------------------- the view's ink and its clearing
; the 8 cell rows get the colour E: figures are gone while ink = paper. A and C are used behind it
h_ink:  push af
        push bc
        ld a,e
        rrca
        rrca
        rrca
        xor e
        and 7
        ld a,(v_gone)
        jr nz,.seen
        or a
        jr nz,.on
.neg_ink: ld a,2
        jr .on
.seen:  cp 2
        jr nz,.on
        xor a
.on:    ld (v_gone),a
        call show
        pop bc
        pop af
        ld hl,HW_ATTR + 34      ; not-address: row 1, column 2
        jp SITE_LOCAL_VIEW_INK_ROW
h_clr:  ld a,1
        ld (v_gone),a
        call show
        ld hl,HW_SCREEN + 34    ; not-address: line 8, column 2
        jp SITE_LOCAL_VIEW_CLEAR_REST

; ---------------------------------------------------------------- a random number: the byte at HL, the original's
h_rnd:  ld a,(hl)
        push af
        push bc
        push de
        ex de,hl
        ld hl,(v_debt)
        ld bc,0x10000 - SLOW_RND
        add hl,bc
        ld (v_debt),hl
        ld hl,rtab
        ld b,NSITE
.l:     ld a,e                  ; DE - the place: 0-2 is one of its patched bytes
        sub (hl)
        inc hl
        ld c,a
        ld a,d
        sbc a,(hl)
        inc hl
        jr nz,.n
        ld a,c
        cp 3
        jr c,.hit
.n:     inc hl
        inc hl
        inc hl
        djnz .l
        pop de
        pop bc
        pop af
        pop hl
        ret
.hit:   add hl,a
        ld c,(hl)
        pop de
        ld hl,3
        add hl,sp
.neg_rnd: ld (hl),c              ; the A kept on the stack
        pop bc
        pop af
        pop hl
        ret
NSITE   EQU 8
rtab:   ds NSITE * 5,0          ; address, three original bytes (the build writes them)

; ---------------------------------------------------------------- the entries: what is kept, then the fast part
h_pass: ld (SITE_LOCAL_VAR_DEPTH),a
        ld hl,SITE_LOCAL_PASS_LOOP
        push hl
        ld hl,f_clear
        jp go
h_end:  ld hl,.on
        push hl
        ld hl,f_clear
        jp go
.on:    ld b,4
        ld de,SITE_LOCAL_ENDING_LIST
        jp SITE_LOCAL_ENDING_REST
h_fig:  ld (v_hl),hl
        ld hl,f_fig
        jp go
h_down: ld (v_hl),hl
        ld hl,.on
        push hl
        ld hl,f_down
        jp gobeam
.on:    ld hl,(v_hl)
        ld bc,(v_bc)
        ld de,32
        jp SITE_LOCAL_BEAM_DOWN_END
h_level:
        ld (v_de),de
        ld hl,.on
        push hl
        ld hl,f_level
        jp gobeam
.on:    ld de,(v_de)
        ld bc,(v_bc)
        jp SITE_LOCAL_BEAM_UP_END
gobeam: ld (v_bc),bc
go:     push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        jp b_in

; the end of every fast part: the caller's speed is back, now the rest of the original's time
wait:   ld hl,(v_debt)
        ld a,h
        or a
        ret m                   ; the hook was longer than the original: later ones make good for it
        or l
        ret z
.neg_wait:
.w:     dec hl
        ld a,h
        or l
        jr nz,.w                ; 26 T a round
        ld (v_debt),hl
        ret
; a figure that has no ready picture: the original's plotter draws it into the buffer
old_fig: ld a,(SITE_LOCAL_VAR_PICTURE)
        jp SITE_LOCAL_PLOT_REST

        ALIGN 256
        ds 252,0
; =============================== 28 MHz from here ... ===============================
b_in:   nextreg 0x07,3
        ASSERT low $ == 0
f_lo:   ret                     ; to the hook's part, or back into it from an interrupt

; ---- the hidden picture is emptied: line by line from its first drawn column to its last
f_clear:
        ld a,(v_shown)
        xor 1
        ld (v_hid),a
        add a,a
        add a,PG_L2
        ld (v_page),a
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,1
        ld (v_ready),a
        ld de,0                 ; dots written
        exx
        push hl
        push de
        push bc
        exx
        ld a,(v_hid)
        rrca
        ld l,a
        ld h,high v_span
.l:     ld c,(hl)               ; first column
        ld (hl),255
        set 6,l
        ld a,(hl)
        ld (hl),0
        res 6,l
        cp c
        jr c,.n                 ; nothing in this line
        sub c
        inc a                   ; dots: 1-255, or 0 for a line of 256
        ld b,a
        jr nz,.c
        inc d
.c:     add de,a
        ld a,l
        and 31
        exx
        ld h,a
        exx
        ld a,c
        exx
        ld l,a
        exx
        ld a,b
        exx
        ld bc,filled            ; into the run of 256, 2 bytes a dot, from its end
        ld e,a
        ld d,0
        or a
        jr nz,.p
        inc d
.p:     ex de,hl
        add hl,hl
        ld a,c
        sub l
        ld c,a
        ld a,b
        sbc a,h
        ld b,a
        ex de,hl
        ld de,.back
        push de
        push bc
        xor a
        ret                     ; into the run
.back:  exx
.n:     inc l
        ld a,l
        and 63
        jr z,.done
        cp 32
        jr nz,.l
        ld a,(v_page)
        inc a
        ld (v_sl0),a
        nextreg 0x50,a
        jr .l
.done:  exx
        pop bc
        pop de
        pop hl
        exx
        nextreg 0x50,0xFF
        ld a,0xFF
        ld (v_sl0),a
        ld b,4                  ; 11 T a dot at 28 MHz: 1/19 round = 1/16 - 1/128
        bsrl de,b
        ld h,d
        ld l,e
        ld b,3
        bsrl de,b
        or a
        sbc hl,de
        ld de,FAST_PASS
        add hl,de
        ld de,0x10000 - SLOW_PASS
        call charge
        jp b_out
        DUP 256
        ld (hl),a
        inc l
        EDUP
filled: ret

; ---- DE rounds of the original against HL rounds of the hook at 28 MHz
charge: push de                 ; a board whose memory waits at 28 MHz takes a quarter longer
        ld d,h
        ld e,l
        srl d
        rr e
        srl d
        rr e
        add hl,de
        pop de
        ld a,(v_spd)
        or a
        jr z,.z
.s:     add hl,hl
        dec a
        jr nz,.s
.z:     ex de,hl
        or a
        sbc hl,de
        ld de,(v_debt)
        add hl,de
        bit 7,h
        jr z,.k
        ld a,h
        cp high (0x10000 - MAXDEBT)
        jr nc,.k
        ld hl,0x10000 - MAXDEBT
.k:     ld (v_debt),hl
        ret

; ---- a person or a blast
f_old:  pop ix
        ld hl,old_fig
        push hl
        jp b_out
f_fig:  push ix
        ld de,(SITE_LOCAL_VAR_TABLE)
        ld hl,t_tab
        ld b,7
.f:     ld a,(hl)
        cp e
        jr nz,.n
        inc l
        ld a,(hl)
        dec l
        cp d
        jr z,.hit
.n:     ld a,l
        add a,4
        ld l,a
        djnz .f
        jr f_old
.hit:   inc l
        inc l
        ld b,(hl)               ; kind
        inc l
        ld a,(SITE_LOCAL_VAR_PICTURE)
        and 0x7F
        cp (hl)
        jr nc,f_old
        ld c,a
        ld a,b
        cp K_ENEMY
        call z,enemy
        ld d,a
        ld e,80
        mul d,e
        ld hl,dirs
        add hl,de
        ld a,c
        add a,a
        add a,a
        add hl,a
        ld a,(hl)
        or a
        jr z,f_old
        ld (v_page),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_src),de
        ld a,(hl)
        ld (v_size),a
        ld hl,(SITE_LOCAL_VAR_PLACE)
        ld de,0x10000 - SITE_LOCAL_BUFFER
        add hl,de
        ld a,h
        cp 8
        jr nc,f_old
        ld a,l
        and 31
        ld c,a                  ; column of the buffer
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h                  ; line
; what the original's plotter leaves in memory
        ld a,(SITE_LOCAL_VAR_SHIFT)
        and 7
        ld e,a
        ld d,6
        mul d,e
        ld hl,shifts
        ld a,(v_size)
        or a
        jr z,.wide
        ld hl,shifts + 48
.wide:  add hl,de
        DUP 2
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        EDUP
        ld a,(v_size)
        cp 2
        ld a,4
        jr nz,.tall
        ld a,2
.tall:  ld hl,(SITE_LOCAL_VAR_PLACE)
.neg_place: add a,h
        ld h,a
        ld (SITE_LOCAL_VAR_PLACE),hl
; its time
        ld a,(SITE_LOCAL_VAR_SHIFT)
        and 7
        ld e,a
        ld a,(SITE_LOCAL_VAR_PICTURE)
        and 0x80
        rlca
        rlca
        rlca
        rlca                    ; 8 when turned round
        or e
        ld e,a
        ld a,(v_size)
        swapnib
        or e
        add a,a
        ld hl,owe
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_owe),de
; where: columns
        ld a,c
        cp 30
        jp nc,.none             ; right of the view
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(SITE_LOCAL_VAR_SHIFT)
        and 7
        add a,e
        add a,LEFT - 1
        ld (v_x),a
        ld e,a
        ld a,(v_size)
        add a,a
        add a,low sizes
        ld l,a
        ld h,high sizes
        ld a,(hl)
        ld (v_w),a
        ld d,a                  ; D = its columns
        inc l
        ld h,(hl)               ; H = its lines
        ld a,e
        add a,d
        ld l,d                  ; L = columns drawn
        jr nc,.in
        neg
        add a,d
        ld l,a
.in:    ld a,l
        ld (v_n),a
; ... lines, and the first dot
        ld ix,(v_src)
        ld a,b
        dec a
        jp p,.top
        ld e,d                  ; the margin above the view is left out
        ld d,0
        add ix,de
        dec h
        xor a
.top:   ld (v_y),a
        ld b,a
        add a,h
        cp LINES + 1
        jr c,.low
        ld a,LINES
        sub b
        ld h,a
.low:   ld a,h
        ld (v_h),a
; the run of LDIX or LDDX and the way to the next line
        ld a,(v_n)
        ld c,a
        ld b,0
        ld a,(SITE_LOCAL_VAR_PICTURE)
        rlca
        jr c,.turned
        ld hl,.run_ltr
        ld a,(v_w)
        sub c
        jr .set
.turned: ld a,(v_w)
        dec a
        ld e,a
        ld d,0
        add ix,de
        ld hl,.run_rtl
        ld a,(v_w)
        add a,c
.set:   ld (.blit_skip + 2),a
        ld (.blit_skip2 + 2),a
        or a
        sbc hl,bc
        sbc hl,bc
        ld a,(SITE_LOCAL_VAR_PICTURE)
        rlca
        jr c,.rtl
        ld (.blit_run + 1),hl
        jr .spans
.rtl:   ld (.blit_run2 + 1),hl
; the lines' first and last columns
.spans: ld a,(v_hid)
        rrca
        ld hl,v_y
        or (hl)
        ld l,a
        ld h,high v_span
        ld a,(v_x)
        ld c,a
        ld (.blit_x + 1),a
        ld (.blit_x2 + 1),a
        ld a,(v_n)
        dec a
        add a,c
        ld d,a
        ld a,(v_h)
        ld b,a
.sp:    ld a,c
        cp (hl)
        jr nc,.s1
.neg_span: ld (hl),a
.s1:    set 6,l
        ld a,d
        cp (hl)
        jr c,.s2
        ld (hl),a
.s2:    res 6,l
        inc l
        djnz .sp
; its time against the original's: lines x (columns x 5/4 + 11) / 16
        ld a,(v_n)
        ld e,a
        srl a
        srl a
        add a,e
        add a,11
        ld e,a
        ld a,(v_h)
        ld d,a
        mul d,e
        ld b,4
        bsrl de,b
        ld hl,FAST_FIG
        add hl,de
        ld de,(v_owe)
        call charge
; the picture: from slot 0 to Layer 2 through its write-only mapping (A = 0: the transparent entry)
        push ix
        pop hl                  ; its first dot
        ld a,(v_h)
        ld ixh,a
        ld a,(v_y)
        ld ixl,a
        ld a,(v_page)
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,(v_hid)
        rrca
        rrca
        or 3                    ; writes, on show, the 16K of the hidden picture
        ld bc,HW_PORT_LAYER2
        out (c),a
        ld a,(SITE_LOCAL_VAR_PICTURE)
        rlca
        ld a,0
        jr c,.blit_rtl
.blit_ltr:
.blit_x: ld e,0
        ld d,ixl
        inc ixl
.blit_run: jp .run_ltr
        DUP 26
        ldix
        EDUP
.run_ltr:
.blit_skip: add hl,0x0000
        dec ixh
        jp nz,.blit_ltr
        jr .blit_end
.blit_rtl:
.blit_x2: ld e,0
        ld d,ixl
        inc ixl
.blit_run2: jp .run_rtl
        DUP 26
        lddx
        EDUP
.run_rtl:
.blit_skip2: add hl,0x0000
        dec ixh
        jp nz,.blit_rtl
.blit_end:
        ld a,2
        ld bc,HW_PORT_LAYER2
        out (c),a
        nextreg 0x50,0xFF
        ld a,0xFF
        ld (v_sl0),a
        pop ix
        jp b_out
.none:  ld hl,FAST_FIG          ; nothing of it is in the view: only its time
        ld de,(v_owe)
        call charge
        pop ix
        jp b_out

; an enemy's kind by his number (record + 0), 63: dying, as before. HL, DE lost
enemy:  ld hl,(v_hl)
        add hl,-25              ; not-address: behind the record's 25 bytes
        ld a,(hl)
        and 63
        ld d,a
        ld a,l
        and 127
        ld hl,v_last
        add hl,a
        ld a,d
        cp 63
        jr nz,.k
.neg_die: ld a,(hl)
        ret
.k:     cp 7
        ld e,K_ENEMY
        jr c,.s
        inc e
        cp 15
        jr c,.s
        inc e
        rrca
        jr nc,.s
        inc e
.s:     ld a,e
        ld (hl),a
        ret

; ---- a beam: dots in pairs
; HL = a place in the buffer, C = two neighbouring dots -> D = line, E = column on Layer 2; carry: something else
beampos: ld a,h
        sub high SITE_LOCAL_BUFFER
        cp 8
        ccf
        ret c
        ld h,a
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        add a,LEFT
        ld e,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,h
; which pair of dots, and which of its two are lit: a store each, or nothing
        ld b,4
.pair:  ld a,c
        and 0xC0
        jr nz,.found
        rlc c
        rlc c
        inc e
        inc e
        djnz .pair
.no:    scf
        ret
.found: ld b,a
        cp c
        jr nz,.no
        xor a
        bit 7,b
        jr z,.l
        ld a,0x71               ; not-address: LD (HL),C
.l:     ld (f_down.left),a
        ld (f_level.left),a
        xor a
        bit 6,b
        jr z,.r
.neg_beam: ld a,0x71            ; not-address: LD (HL),C
.r:     ld (f_down.right),a
        ld (f_level.right),a
        or a
        ret
; D = line -> the page of it in slot 0, H = its line there. A lost
        MACRO BEAMLINE
        ld a,d
        rlca
        rlca
        rlca
        and 7
        ld hl,v_page
        add a,(hl)
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,d
        and 31
        ld h,a
        ENDM
; D = line -> HL = its first column in v_span. A lost
        MACRO SPANAT
        ld a,(v_hid)
        rrca
        or d
        ld l,a
        ld h,high v_span
        ENDM
beampage:
        ld a,(v_hid)
        add a,a
        add a,PG_L2
        ld (v_page),a
beamcol: ld c,0                 ; the entry of a shot's body (the build writes it)
        ld a,(v_bc + 1)
        ld b,a
        ret
beamend: nextreg 0x50,0xFF
        ld a,0xFF
        ld (v_sl0),a
        ret

f_down: ld hl,(v_hl)
        ld bc,(v_bc)
        call beampos
        jp c,.old
        ld a,(.right)
        or a
        jp z,.old               ; a left dot alone: the original steps back at another time (it never comes)
        call beampage
.p:     ld a,d
        cp LINES
        jr nc,.skip
        BEAMLINE
        ld l,e
.left:  ld (hl),c
        inc l
.right: ld (hl),c
        SPANAT
        ld a,e
        cp (hl)
        jr nc,.s1
        ld (hl),a
.s1:    set 6,l
        inc a
        cp (hl)
        jr c,.skip
        ld (hl),a
.skip:  dec e
        dec e
        ld a,e
        cp LEFT - 2
        jr nz,.in
        ld a,d                  ; over the left edge: the buffer's address goes on 8 lines lower, one up
        dec a
        xor d
        and 7
        xor d
        ld d,a
.in:    inc d
        djnz .p
        call beamend
; the registers as the loop leaves them
        ld hl,(v_hl)
        ld bc,(v_bc)
        push bc
        ld de,32
.r:     rlc c
        rlc c
        jr nc,.q
        dec l
.q:     add hl,de
        djnz .r
        ld (v_hl),hl
        ld (v_bc),bc
        pop de                  ; D = its pieces
        ld e,43
        ld a,d
        ld l,a
        srl a
        srl a
        add a,l                 ; the hook: 5/4 round a piece
.time:  add a,FAST_BEAM
        ld h,0
        ld l,a
        mul d,e
        ld b,4
        bsrl de,b
        add de,0x10000 - SLOW_BEAM / UNIT
        call charge
        jp b_out
.old:   pop hl
        ld hl,s_down
        push hl
        jp b_out
f_level: ld hl,(v_de)
        ld bc,(v_bc)
        call beampos
        jp c,.old
        ld a,(.left)
        or a
        jp z,.old               ; a right dot alone: as above
        call beampage
        SPANAT
        ld a,b                  ; B pairs: up to column E + 2 B - 1
        add a,a
        jr c,.full
        dec a
        add a,e
        jr c,.full
        ld c,a
        ld a,e
        jr .set
.full:  ld c,255
        xor a
.set:   cp (hl)
        jr nc,.s1
        ld (hl),a
.s1:    set 6,l
        ld a,c
        cp (hl)
        jr c,.s2
        ld (hl),a
.s2:    ld a,(beamcol + 1)
        ld c,a
        BEAMLINE
        ld l,e
.p:
.left:  ld (hl),c
        inc l
.right: ld (hl),c
        inc l
        ld a,l
        cp LEFT
        jr z,.over
.on:    djnz .p
        call beamend
        ld de,(v_de)
        ld bc,(v_bc)
        push bc
.r:     rrc c
        rrc c
        jr nc,.q
        inc e
.q:     djnz .r
        ld (v_de),de
        ld (v_bc),bc
        pop de
        ld e,36
        ld a,d
        srl a                   ; half a round a piece
        jp f_down.time
.over:  ld a,d                  ; over the right edge: on at the left, one line lower
        inc a
        xor d
        and 7
        xor d
        ld d,a
        SPANAT
        ld (hl),0
        set 6,l
        ld (hl),255
        BEAMLINE
        ld l,LEFT
        jr .on
.old:   pop hl
        ld hl,s_level
        push hl
        jp b_out

        ALIGN 256
        ds 250,0
b_out:  ld a,(v_spd)
.neg_speed: nextreg 0x07,a
; =============================== ... to here ========================================
        ASSERT low $ == 0
f_hi:   jp wait
; a beam of other dots than pairs: the original's step, one at a time, into the buffer
s_down: ld hl,(v_hl)
        ld bc,(v_bc)
        ld de,32
        ld a,(hl)
        or c
        ld (hl),a
        jp SITE_LOCAL_BEAM_DOWN_LOOP + 3        ; not-address: behind the hook
s_level: ld de,(v_de)
        ld bc,(v_bc)
        ld a,(de)
        or c
        ld (de),a
        jp SITE_LOCAL_BEAM_UP_LOOP + 3          ; not-address: behind the hook
code_end:
        ASSERT code_end <= 0x4000       ; not-address: the end of slot 1

; ---- start-up, called once by the loader stub ------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,6
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on: it stays so
        nextreg 0x40,0
        nextreg 0x55,PG_HOOK
        ld hl,SETUP_WINDOW + pal - ORGP
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,SCR_A
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,LEFT
        nextreg 0x18,239
        nextreg 0x18,8
        nextreg 0x18,71
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
        ret
setup_end:

        SAVEBIN "enigma_code.bin",ORGP,code_end-ORGP
        SAVEBIN "enigma_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

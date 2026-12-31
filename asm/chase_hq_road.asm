; ---- the road: the Copper's list, from its end to its beginning, for the lines from 191 up
; What a line needs is set at the end of the line before it. So that the scroll's high bit is written only where it changes, a line's WAIT is left to
; the line above it, which knows its own high bit: R_MSB and R_BAND say what the line below begins with. The list is pushed: SP is its place, so the
; loops call nothing.
        MACRO MOVE reg_, val_
        ld hl,(val_) << 8 | (reg_)
        push hl
        ENDM
        MACRO SCROLL_                           ; HL = a scroll * 64 -> its low byte, C, and its high bit, B
        ld b,T_SCRL >> 8
        ld c,h
        ld a,(bc)
        ld c,a
        and 1
        ld b,a
        res 0,c
        ld a,l
        rlca
        rlca
        and 3
        or c
        ld c,a
        ENDM
EOL     EQU 0xC0                                ; not-address: WAIT for dot 268 of a line, its first byte
VIEW_X1 EQU 40 / 2                              ; not-address: the view: dots 8 to 247
VIEW_X2 EQU 279 / 2                             ; not-address
WIDE_X1 EQU 32 / 2                              ; not-address: the panel: 0 to 255
WIDE_X2 EQU 287 / 2                             ; not-address
; The two registers of a change in the middle of a line, scroll and row, may be taken over a dot apart. So the picture's columns are chosen such
; that the state between them shows road as well: the new row with the old scroll where the left edge's line ends, the old row with the new scroll
; where the right one's begins. The change comes 3 to 10 dots inside the road, so that column is 290 to 297, left of the middle
; lane's line. All three columns lie near 300, where no scroll in view needs its high bit (C0, LEFT_EDGE, RIGHT_EDGE in the art).
MIDDLE  EQU 300 - 32                            ; not-address: the scroll + the road's middle
R_EDGE  EQU 300 - 32                            ; not-address: the right edge's line: its scroll + the edge's dot
L_EDGE  EQU 287 - 32                            ; not-address: the left one's

; HL = a difference in dots, B = the lines it goes over -> HL = 64 times it / B. AF, DE lost
step64: ld a,b
        dec a
        jr nz,.d
        ld a,h                                  ; one line
        ld h,l
        ld l,0
        sra a
        rr h
        rr l
        sra a
        rr h
        rr l
        ret
.d:     bit 7,h
        jr z,.pos
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        call .pos
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        ret
.pos:   push bc
        ld a,b
        cp 128
        jr c,.n
        ld a,127
.n:     ld c,a
        ld b,T_RECL >> 8
        ld a,(bc)
        ex af,af'                               ; the reciprocal's low byte
        set 7,c
        ld a,(bc)
        ld b,a                                  ; its high byte
        ex af,af'
        ld c,a
        ld d,l
        ld e,c
        mul d,e
        push de                                 ; low * low: its high byte
        ld d,l
        ld e,b
        mul d,e
        ex (sp),hl
        ld l,h
        ld h,0
        add hl,de
        pop de                                  ; the difference
        push de
        ld e,c
        mul d,e
        add hl,de
        pop de
        ld a,d
        srl h
        rr l
        srl h
        rr l
        ld d,a
        ld e,b
        mul d,e
        ld a,e                                  ; high * high * 64
        rrca
        rrca
        ld e,a
        and 0x3F
        ld d,a
        ld a,e
        and 0xC0
        ld e,a
        add hl,de
        pop bc
        ret

; the slot's edges, near and far, kept where the numbers below hold them -> R_XL, R_XR, R_XL1, R_XR1; what is missing of its lanes and how it looks ->
; R_CUT, R_LOOK. A road of two lanes, or a tunnel's of three without lines, is a narrower one with all of its lanes. Carry: a fork, two roads
fit:    ld a,(r_i)
        add a,a
        add a,w_r & 255                         ; not-address
        ld l,a
        ld h,w_r >> 8
        call pick
        ld (r_xr),de
        call pick
        ld (r_xr1),de
        ld a,l
        add a,w_l - w_r - 4
        ld l,a
        call pick
        ld (r_xl),de
        call pick
        ld (r_xl1),de
        ld a,(r_i)
        ld c,a
        ld a,(v_p + 1)
        add a,c
        rrca
        and 1
        ld b,a                                  ; the band
        ld hl,0
        ld (r_cut),hl
        ld (r_cut + 2),hl
        ld a,(r_type)
        bit 6,a
        jp z,.lanes
        cp 0xE0
        jr nc,.fork
        bit 7,a
        jr nz,.plain4
        bit 2,a                                 ; three lanes: outside still, or in the tunnel
        ld a,2
        jr z,.t
        ld a,4
.t:     or b
        ld (r_look),a
        ld hl,(r_xl)
        ld de,(r_xr)
        call .three
        ld (r_xr),de
        ld hl,(r_xl1)
        ld de,(r_xr1)
        call .three
        ld (r_xr1),de
        or a
        ret
.plain4: ld a,4
        or b
        ld (r_look),a
        ret
.fork:  ld a,6
        or b
        ld (r_look),a
        ld a,(s1_fork)
        or a
        scf
        ret nz
        ld a,(s_side)                           ; the other road is there no longer
        or a
        jr z,.lost_r
.lost_l: ld hl,(r_xl)
        ld de,(r_xr)
        call .mid
        ld (r_xl),hl
        ld hl,(r_xl1)
        ld de,(r_xr1)
        call .mid
        ld (r_xl1),hl
        or a
        ret
.lost_r: ld hl,(r_xl)
        ld de,(r_xr)
        call .mid
        ld (r_xr),hl
        ld hl,(r_xl1)
        ld de,(r_xr1)
        call .mid
        ld (r_xr1),hl
        or a
        ret
.lanes: ld a,b
        ld (r_look),a
        ld a,c
        add a,a
        add a,a
        add a,v_cut & 255                       ; not-address
        ld l,a
        ld h,v_cut >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or h
        jr nz,.right
        ld a,d
        or e
        ret z
        cp 16
        jr nz,.own
        ld a,e
        cp d
        jr nz,.own
        ld a,6                                  ; two lanes, on the right
        or b
        ld (r_look),a
        jr .lost_l
.right: cp 16
        jr nz,.own
        ld a,l
        cp h
        jr nz,.own
        ld a,d
        or e
        jr nz,.own
        ld a,6                                  ; two on the left
        or b
        ld (r_look),a
        jr .lost_r
.own:   ld (r_cut),de
        ld (r_cut + 2),hl
        or a
        ret
.mid:   add hl,de                               ; the middle between HL and DE
        sra h
        rr l
        ret
.three: push de                                 ; DE less a quarter of DE - HL
        call .mid
        pop de
        add hl,de                               ; halfway from there to DE again
        sra h
        rr l
        ex de,hl
        ret
pick:   ld e,(hl)                               ; a word of a list, within -400 to 700
        inc l
        ld d,(hl)
        inc l
        push hl
        ld hl,400
        add hl,de
        bit 7,h
        jr z,.k1
        ld de,-400
        pop hl
        ret
.k1:    ld bc,-1100
        add hl,bc
        bit 7,h
        pop hl
        ret nz
        ld de,700
        ret

; all of it in the tunnel, the road is seen as far as a bend lets it be, as the game has it (C0E1): up to where one of its edges is about to turn back, from the
; slot 4 on, or to the slot 9. The edges are the left one and the third lane's end, and what is off the picture to the left counts as far to the right: the game
; compares without a sign. There the opening stands as at the tunnel's end, with nothing but black behind it. A = the slot's kind -> 0 there
bend:   ld c,a
        ld a,(g_in)
        or a
        ld a,c
        ret z
        ld a,(r_i)
        cp 9
        jr nc,.yes
        cp 4
        jr c,.no
        push bc
        add a,a
        add a,w_r & 255                         ; not-address
        call .at
        sub w_l - w_r - 2                       ; the slot behind it
        push bc
        push de
        call .at
        pop hl
        or a
        sbc hl,de                               ; C: the right one goes to the right
        pop de
        jr c,.y
        ld h,b
        ld l,c
        sbc hl,de                               ; C: the left one to the left
        jr c,.y
        pop bc
.no:    ld a,c
        ret
.y:     pop bc
.yes:   xor a
        ret
.at:    ld l,a                                  ; -> BC: the left edge there, DE: the third lane's end. A goes on by W_L - W_R
        ld h,w_r >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        add a,w_l - w_r
        ld l,a
        ld c,(hl)
        inc l
        ld b,(hl)
        ld h,b
        ld l,c
        jp fit.three

; the tunnel's mouth and its end stand where a slot begins that is inside, or outside again. A = the slot's kind, R_I the slot
gate:   and 0xC4
        cp 0x40
        ld c,1
        jr z,.in
        dec c                                   ; C = 1: inside
.in:    ld a,(r_i)
        or a
        ld hl,g_mode
        jr nz,.on
        ld (hl),c
        ret
.on:    ld a,(hl)
        cp c
        ret z
        cp 2
        ret nc                                  ; one of them at a time
        or a
        ld a,2
        jr z,.m
        inc a
.m:     ld (hl),a
        ; the opening: from the left edge to the third lane's end and as far beyond as the kerb and a step; so high as the game has it
        ld a,(r_i)
        ld (g_row0),a
        ld hl,T_BASE
        ld b,a
        ld a,(v_frac)
        rrca
        rrca
        ld d,a
        ld e,32
        mul d,e
        add hl,de
        ld a,b
        add hl,a
        ld a,(hl)
        ld c,a                                  ; how large things are there
        add a,16
        sub b
        ld b,a                                  ; its height
        ld a,(r_i)
        add a,w_h & 255                         ; not-address
        ld l,a
        ld h,w_h >> 8
        ld a,(hl)
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        ld a,96
        sub b
        ld e,a
        sbc a,a
        ld d,a
        add hl,de
        bit 7,h
        jr z,.y
        ld hl,0
.y:     ld a,l
        ld (g_top),a
        ld a,c
        rrca
        rrca
        rrca
        and 0x1F
        inc a
        ld c,a
        ld b,0                                  ; the margin
        push bc
        ld a,(r_i)
        add a,a
        add a,w_r & 255                         ; not-address
        ld l,a
        ld h,w_r >> 8
        call pick
        push de
        ld a,l
        add a,w_l - w_r - 2
        ld l,a
        call pick
        ex de,hl
        pop de
        pop bc
        push hl
        or a
        sbc hl,bc
        ld (g_x1),hl
        pop hl
        push bc
        call fit.three
        ex de,hl
        pop bc
        add hl,bc
        dec hl
        ld (g_x2),hl
        ld a,(g_mode)
        cp 3
        ret z
        ; the mouth: the rock's two halves and the Copper's waits. The rows' column 216 is the left half's first one within the opening, 358 the
        ; right one's last: no scroll of the two needs its high bit
        ld a,c
        ld hl,.sizes
        cp 6                                    ; not-address: things above 40 of 96
        jr nc,.sz
        ld hl,.sizes + 4
        cp 4
        jr nc,.sz
        ld hl,.sizes + 8
.sz:    ld a,(g_top)
        ld b,a
        ld a,(hl)                               ; the row of the opening's first line
        inc hl
        sub b
        sub 32
        ld (g_row),a
        ld a,b
        sub (hl)                                ; so many rows of rock above it
        inc hl
        jr nc,.e
        xor a
.e:     cp 64
        jr nc,.e1
        ld a,64
.e1:    ld (g_end),a
        ld a,(hl)                               ; and so many below, before they begin again
        inc hl
        ld c,(hl)
        add a,b
        jr nc,.r0
        ld a,255
.r0:    ld b,a                                  ; the line where that is
        ld (g_lim),a
        ld a,c
        ld (g_wrap),a
        xor a
        ld (g_next),a
.r1:    ld a,iyl
        cp b
        jr c,.r2
        ld a,b
        ld (g_next),a
        add a,c
        jr c,.r3
        ld b,a
        ld a,(g_row)
        sub c
        ld (g_row),a
        jr .r1
.r3:    ld a,(g_row)
        sub c
        ld (g_row),a
.r2:    ; the waits: 0 where that half is not in view
        ld hl,(g_x1)
        call .dot
        ld c,a                                  ; the opening's left end, 0 to 255
        ld a,184
        sub c
        jr nc,.s1
        xor a
.s1:    ld (g_sl),a
        ld a,c
        add a,7
        jr c,.s2
        and 0xF8
        cp 248
        jr c,.s3
.s2:    ld a,240
.s3:    cp 9
        jr nc,.s4
        xor a
.s4:    ld (g_w1),a                             ; (a dot; a WAIT's first byte below)
        ld hl,(g_x2)
        call .dot
        ld b,a
        cp 72
        ld a,255
        jr c,.s5
        ld a,327 & 255                          ; 327 - X2
        sub b
.s5:    ld (g_sr),a
        ld a,b
        cp 248
        jr c,.s6
        xor a
.s6:    and 0xF8
        ld hl,g_w1
        cp (hl)
        jr z,.s7                                ; too narrow for the road
        jr nc,.s8
        or a
        jr z,.s8
.s7:    ld a,(hl)
        add a,8
.s8:    ld (g_w2),a
        ; between the two halves where there is no road
        ld a,b
        add a,c
        rra
        and 0xF8
        call .wait
        ld (g_wm),a
        ld a,(g_w1)
        call .wait
        ld (g_w1),a
        ld a,(g_w2)
        call .wait
        ld (g_w2),a
        ret
.wait:  cp 8
        ld l,a
        ld a,0
        ret c                                   ; the right one alone
        ld a,l
        rrca
        rrca
        or 0x80
        ret
.sizes: db 30,30,66,22, 111,15,33,11, 149,5,11,5   ; not-address: as in nexclash/chase_hq_art.py, GATES
.dot:   bit 7,h                                 ; HL as a dot of the screen
        jr z,.d1
        xor a
        ret
.d1:    ld a,h
        or a
        ld a,l
        ret z
        ld a,255
        ret

; HL = what twice the middle moves by over B lines -> HL = the scroll's step in 64ths
slide:  call step64
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        sra h
        rr l
        ret

; an edge's place, in dots * 32, and its step: HL = where the slot begins, DE = where it ends, B lines -> HL, DE
edge32: push hl
        ex de,hl
        or a
        sbc hl,de
        call step64
        sra h
        rr l
        ex de,hl
        pop hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ret

; HL + the road's width there (DE) * A / 32. BC kept
lanes:  or a
        ret z
        push bc
        ld b,d
        ld d,a
        ld c,a
        mul d,e
        ld a,b
        ld b,e
        ld e,d
        ld d,0
        or a
        jr z,.w
        ld a,e                                  ; 256 more
        add a,c
        ld e,a
.w:     ld a,b                                  ; DE:A = 256ths; * 8 = 32nds
        add a,a
        rl e
        rl d
        add a,a
        rl e
        rl d
        add a,a
        rl e
        rl d
        add hl,de
        pop bc
        ret

road:   call cuts
        nextreg 0x57,PG_COP
        ld a,(v_pack)
        add a,a
        add a,a
        add a,a
        add a,0xE8                              ; not-address: slot 7
        ld h,a
        ld l,0                                  ; the list's end; its last word says stop
        ld (r_sp),hl
        ld (r_end),hl
        ld de,-0x800 + 2 * 24                   ; what it may not grow past
        add hl,de
        ld (r_low),hl
        ld (r_save),sp
        ld sp,(r_sp)
        ld hl,0xFFFF
        push hl
        MOVE 0x12,PG_SET / 2
        MOVE 0x18,WIDE_X2                       ; the panel of the next picture
        MOVE 0x18,WIDE_X1
        MOVE 0x1C,1
        MOVE 0x70,0x10
        MOVE 0x17,(R_PANEL - 32) & 255
        MOVE 0x16,0
        MOVE 0x71,0
        ld (r_sp),sp
        ld sp,(r_save)
        ld a,96
        ld (r_prev),a
        xor a
        ld (r_i),a
        ld (r_msb),a
        ld (r_band),a
        ld (g_mode),a
        ld (g_drawn),a
        dec a
        ld (g_row0),a
        ld iyl,191
        ld a,(v_ring)                           ; all of the road inside?
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        ld b,21
.in:    ld a,(hl)
        and 0xC4
        cp 0x40
        jr nz,.in1
        inc l
        djnz .in
.in1:   ld a,b
        sub 1
        sbc a,a
        ld (g_in),a
.slot:  ld a,(r_i)
        cp 21
        jp nc,.top
        and 3
        call z,poll
        ld a,(r_i)
        ld e,a
        ld a,(v_ring)
        add a,e
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        ld a,(hl)
        ld (r_type),a
        ld a,(g_mode)
        ld (.was),a
        ld a,(hl)
        call bend
        call gate
        ld a,(g_mode)
        cp 0
.was    EQU $ - 1
        jr z,.gated
        ld b,a
        ld a,iyl
        cp 191
        jr z,.gated                             ; (there are no lines below)
        ld (r_save),sp
        ld sp,(r_sp)
        ld a,b
        cp 3
        jr nz,.rock
        MOVE 0x18,VIEW_X2                       ; the tunnel's end: from here up nothing but its opening is seen. The clip of the lines below
        MOVE 0x18,VIEW_X1
        MOVE 0x1C,1
        jr .shown
.rock:  MOVE 0x12,PG_SET / 2                    ; its mouth: from here up the other picture
.shown: ld (r_sp),sp
        ld sp,(r_save)
.gated: ld a,(r_i)
        add a,v_m & 255                         ; not-address
        ld l,a
        ld h,v_m >> 8
        ld c,(hl)
        bit 7,c
        jr z,.vis
        ld a,c
        cp -32
        jp p,.vis
        ld c,-32                                ; the view's top
.vis:   ld a,(r_prev)
        sub c
        jp z,.next                              ; behind a hill
        ld b,a
        ld (r_n),a
        ld a,c
        ld (r_prev),a
        ld a,(g_mode)
        cp 2
        ld a,b
        jr c,.open
        ld a,(g_top)                            ; beyond the tunnel's mouth, or its end, only what the opening shows
        ld c,a
        ld a,iyl
        inc a
        sub c
        jp z,.top
        jp c,.top
        cp b
        jr c,.open
        ld a,b
.open:  ld (r_cnt),a
        call fit
        ld a,(r_look)
        jr c,.fork
        ld hl,r_band
        ld c,a
        ld a,(hl)
        ld (hl),c
        cp c
        jr z,.same
        or 0x10                                 ; the line below begins with its own
        ld h,a
        ld l,0x70
        ld (r_save),sp
        ld sp,(r_sp)
        push hl
        ld (r_sp),sp
        ld sp,(r_save)
        jr .same
.fork:  call forks
        jp .next
.same:  ; the middle's scroll, MIDDLE - the middle, in 64ths; half the width in 256ths
        ld hl,(r_xl)
        ld de,(r_xr)
        push hl
        add hl,de
        call .scr
        ld (r_sc),hl
        ld hl,(r_xl1)
        ld de,(r_xr1)
        add hl,de
        pop de
        push de
        or a
        sbc hl,de
        ld de,(r_xr)
        or a
        sbc hl,de                               ; twice what the middle moves
        ld a,(r_n)
        ld b,a
        call slide
        ld (r_dsc),hl
        ld hl,(r_xr)
        pop de
        or a
        sbc hl,de
        ld (r_w0),hl
        ex de,hl
        ld hl,(r_xr1)
        ld bc,(r_xl1)
        or a
        sbc hl,bc
        ld (r_w1),hl
        or a
        sbc hl,de
        ld bc,(r_n - 1)                         ; B = the lines
        push de
        call step64
        add hl,hl
        ld (r_dw),hl
        pop de
        ld h,e                                  ; 128 times the width, kept below 304
        ld l,0
        srl d
        rr h
        rr l
        ld (r_w),hl
        ld a,(g_mode)
        cp 2
        jp z,.mouth
        ; which edges need lines of their own: lanes missing, or the picture's next copy in view
        call .flags
        ld a,(r_flags)
        or a
        jr z,.plain
        ld a,(r_cnt)                            ; is there room for that? 24 bytes a line, 8 for each line above
        ld e,a
        ld d,16
        mul d,e
        ld a,(r_prev)
        add a,40
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,de
        ld de,(r_low)
        add hl,de
        ex de,hl
        ld hl,(r_sp)
        or a
        sbc hl,de
        jp nc,.general
.plain: ; ---- lines that one row of the picture shows whole
        ld a,(r_cnt)
        ld iyh,a
        ld a,(r_msb)
        ld ixl,a
        ld hl,(r_w)
        ld de,(r_dw)
        exx
        ld hl,(r_sc)
        ld de,(r_dsc)
        ld b,T_SCRL >> 8
        ld (r_save),sp
        ld sp,(r_sp)
.s:     add hl,de
        ld c,h
        ld a,(bc)                               ; the scroll's low byte / 4 * 4, + its high bit
        ld c,a
        and 1
        cp ixl
        jr nz,.sm
.sb:    res 0,c
        exx
        add hl,de
        ld c,EOL
        ld b,iyl
        push bc
        ld b,T_LINE >> 8
        ld c,h
        ld a,(bc)
        sub iyl
        sub 32
        ld b,a
        ld c,0x17
        push bc
        exx
        ld a,l
        rlca
        rlca
        and 3
        or c
        exx
        ld b,a
        ld c,0x16
        push bc
        exx
        dec iyl
        dec iyh
        jr nz,.s
        ld (r_sp),sp
        ld sp,(r_save)
        ld a,ixl
        ld (r_msb),a
.next:  ld hl,r_i
        inc (hl)
        jp .slot
.sm:    ld iyh,iyh                              ; the line below starts with the other half of the picture
        exx
        ld b,ixl
        ld c,0x71
        push bc
        exx
        ld ixl,a
        jp .sb

        ; ---- lines in the tunnel's mouth: the rock's left half, the road, its right half
.mouth: ld a,(r_cnt)
        ld iyh,a
        ld (g_drawn),a
        ld hl,(r_w)
        ld de,(r_dw)
        exx
        ld hl,(r_sc)
        ld de,(r_dsc)
        ld b,T_SCRL >> 8
        ld (r_save),sp
        ld sp,(r_sp)
.o:     add hl,de
        ld c,h
        ld a,(bc)
        ld c,a
        and 1
        ld ixh,a                                ; the road's high bit; the rock's is always 0
        res 0,c
        exx
        add hl,de
        ld a,(g_w2)
        or a
        ld b,0
        jr nz,.o2
        ld b,ixh
.o2:    ld a,(r_msb)
        cp b
        jr z,.o3
        ld b,a
        ld c,0x71
        push bc
.o3:    ld b,iyl
        ld c,EOL
        push bc
        ld a,(g_next)
        dec a
        cp iyl
        jr c,.o4                                ; none, or still below it
        inc a
        jr z,.o4
        ld c,a
        ld a,(g_wrap)
        ld b,a
        ld a,(g_row)
        add a,b
        ld (g_row),a
        ld a,(g_lim)
        cp c
        ld a,0
        jr z,.o9
        ld a,c
        sub b
.o9:    ld (g_next),a
.o4:    ld a,(g_w2)
        or a
        jr z,.o5
        ld a,(g_row)
        ld b,a
        ld c,0x17
        push bc
        ld a,(g_sr)
        ld b,a
        ld c,0x16
        push bc
        ld a,ixh
        or a
        jr z,.o6
        ld bc,0x0071
        push bc
.o6:    ld a,(g_w2)
        ld c,a
        ld b,iyl
        push bc
.o5:    ld b,T_LINE >> 8
        ld c,h
        ld a,(bc)
        sub iyl
        sub 32
        ld b,a
        ld c,0x17
        push bc
        exx
        ld a,l
        rlca
        rlca
        and 3
        or c
        exx
        ld b,a
        ld c,0x16
        push bc
        ld a,(g_w1)
        or a
        jr z,.o7
        ld a,ixh
        or a
        jr z,.o8
        ld bc,0x0171
        push bc
.o8:    ld a,(g_w1)
        ld c,a
        ld b,iyl
        push bc
        ld a,(g_row)
        ld b,a
        ld c,0x17
        push bc
        ld a,(g_sl)
        ld b,a
        ld c,0x16
        push bc
        ld ixh,0
.o7:    ld a,ixh
        ld (r_msb),a
        exx
        dec iyl
        dec iyh
        jp nz,.o
        ld (r_sp),sp
        ld sp,(r_save)
        jp .next

; HL = twice the middle -> (MIDDLE - the middle) * 64
.scr:   ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; * 32
        ex de,hl
        ld hl,MIDDLE * 64
        or a
        sbc hl,de
        ret

; R_FLAGS: bit 0 the left edge has lines of its own, bit 1 the right one; their places and steps
.flags: ld hl,r_cut
        ld a,(hl)
        inc l
        or (hl)
        ld c,0
        jr z,.f1
        set 0,c
.f1:    inc l
        ld a,(hl)
        inc l
        or (hl)
        jr z,.f2
        set 1,c
.f2:    ld a,c
        ld (r_flags),a
        ld de,(r_w0)                            ; is the next copy near? |scroll| + half the width + 14 < 200, near and far
        ld hl,(r_sc)
        call .copy
        ld de,(r_w1)
        push de
        ld hl,(r_xl1)
        ld de,(r_xr1)
        add hl,de
        call .scr
        pop de
        call .copy
        ld a,(r_flags)
        or a
        ret z
        ld hl,r_cut
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        push de
        push bc
        ld a,c                                  ; the left edge, near and far
        ld hl,(r_xl)
        ld de,(r_w0)
        call lanes
        pop af
        push hl
        ld hl,(r_xl1)
        ld de,(r_w1)
        call lanes
        ex de,hl
        pop hl
        ld bc,(r_n - 1)
        call edge32
        ld (r_el),hl
        ld (r_del),de
        pop bc
        push bc
        ld a,c                                  ; the right one: 32 - what is missing, from the left
        ld hl,(r_xr)
        ld de,(r_w0)
        call .less
        pop af
        push hl
        ld hl,(r_xr1)
        ld de,(r_w1)
        call .less
        ex de,hl
        pop hl
        ld bc,(r_n - 1)
        call edge32
        ld (r_er),hl
        ld (r_der),de
        ret
.less:  push hl                                 ; HL - DE * A / 32
        ld hl,0
        call lanes
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ret
.copy:  ld bc,-(MIDDLE - 128) * 64              ; HL = the scroll * 64, DE = the width: marks the side on which the next copy shows
        add hl,bc
        srl d
        rr e
        ld a,186
        sub e
        ld e,a                                  ; as far as the scroll may go
        ld a,h
        bit 7,h
        jr nz,.cn
        add hl,hl
        jr c,.cr
        add hl,hl
        jr c,.cr
        ld a,h
        cp e
        ret c
.cr:    ld hl,r_flags                           ; the middle is far to the left: the right edge
        set 1,(hl)
        ret
.cn:    xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        add hl,hl
        jr c,.cl
        add hl,hl
        jr c,.cl
        ld a,h
        cp e
        ret c
.cl:    ld hl,r_flags
        set 0,(hl)
        ret

; ---- lines with an edge of their own: up to three rows of the picture, one after the other
        MACRO WAIT_AT                           ; A = the dot, a multiple of 8, 8 at the least
        rrca
        rrca
        or 0x80
        ld l,a
        ld a,iyl
        ld h,a
        push hl
        ENDM
        MACRO ROW_                              ; A = the picture's row
        sub iyl
        sub 32
        ld h,a
        ld l,0x17
        push hl
        ENDM
.general:
        ld a,(r_cnt)
        ld iyh,a
        ld (r_save),sp
        ld sp,(r_sp)
.g:     ld hl,(r_w)
        ld de,(r_dw)
        add hl,de
        ld (r_w),hl
        ld c,h                                  ; half the width
        ld b,T_EDGE >> 8
        ld a,(bc)
        ld (.ledge),a
        inc a
        ld (.redge),a
        dec b
        ld a,(bc)
        ld (.line),a
        ld hl,(r_sc)
        ld de,(r_dsc)
        add hl,de
        ld (r_sc),hl
        ld b,T_SCRL >> 8
        ld c,h
        ld a,(bc)
        ld c,a
        and 1
        ld ixh,a                                ; the middle's row: the scroll's high bit
        res 0,c
        ld a,l
        rlca
        rlca
        and 3
        or c
        ld (.low),a
        ; the right edge
        ld de,(r_der)
        ld hl,(r_er)
        add hl,de
        ld (r_er),hl
        ld c,0                                  ; C: where the right edge's line begins, 0: it is not in view
        ld a,(r_flags)
        bit 1,a
        jr z,.gl
        bit 7,h
        jp nz,.ground
        ld a,h
        cp 0x1F                                 ; not-address: dot 248
        jr nc,.gl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        cp R_EDGE - 255                         ; at the view's left end
        jp c,.ground
        ld a,R_EDGE & 255
        sub h
        ld (.rlow),a
        ld a,h
        sub 3
        and 0xF8
        ld c,a
        cp 9
        jr nc,.gl
        ld c,8                                  ; from the line's beginning
.gl:    ld de,(r_del)
        ld hl,(r_el)
        add hl,de
        ld (r_el),hl
        ld b,0                                  ; B: where the left edge's line ends
        ld a,(r_flags)
        rrca
        jr nc,.have
        bit 7,h
        jr nz,.have
        ld a,h
        cp 0x20                                 ; not-address: dot 256
        jp nc,.ground
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        cp 7
        jr c,.have
        ld a,L_EDGE & 255
        sub h
        ld (.llow),a
        ld a,h
        add a,10
        jr c,.lall
        and 0xF8
        cp 248
        jr c,.lset
.lall:  ld a,248
.lset:  ld b,a
.have:  ; the last piece's high bit: what the line below finds
        ld a,ixh
        inc c
        dec c
        jr nz,.zero
        ld a,b
        cp 248
        ld a,ixh
        jr c,.bit
.zero:  xor a
.bit:   ld l,a
        ld a,(r_msb)
        cp l
        jr z,.wait
        ld h,a
        ld l,0x71
        push hl
.wait:  ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld a,b
        cp 248
        jr nc,.left                             ; the left edge's line all along
        ld a,c
        or a
        jr z,.mid
        cp b
        jr nc,.r1
        ld a,b
.r1:    ld d,a                                  ; D: where the right edge's line begins
        ld a,0
.redge  EQU $ - 1
        ROW_
        ld a,d
        cp 9
        jr c,.r2                                ; all along: its high bit is dealt with above
        cp b
        jr z,.r2                                ; the left edge's comes before it, with no high bit either
        ld a,ixh
        or a
        jr z,.r2
        ld hl,0x0071
        push hl
.r2:    ld h,0
.rlow   EQU $ - 1
        ld l,0x16
        push hl
        ld a,d
        cp 9
        jr c,.only
        WAIT_AT
        ld a,d
        cp b
        jr z,.left
.mid:   ld h,0
.low    EQU $ - 1
        ld l,0x16
        push hl
        ld a,b
        or a
        jr z,.m1
        ld a,ixh
        or a
        jr z,.m1
        ld hl,0x0171
        push hl
.m1:    ld a,0
.line   EQU $ - 1
        ROW_
        ld a,b
        or a
        jr z,.begun                             ; the line begins with the middle's
        WAIT_AT
.left:  ld a,0
.ledge  EQU $ - 1
        ROW_
        ld h,0
.llow   EQU $ - 1
        ld l,0x16
        push hl
.only:  xor a
        ld ixh,a
.begun: ld a,ixh
        ld (r_msb),a
.gnext: dec iyl
        dec iyh
        jp nz,.g
        ld (r_sp),sp
        ld sp,(r_save)
        jp .next
.ground: ld a,(r_flags)                         ; the other edge goes on as well
        bit 0,a
        jr z,.g1
        ld hl,(r_el)
        ld de,(r_del)
        add hl,de
        ld (r_el),hl
.g1:    ld a,(r_msb)
        or a
        jr z,.g2
        ld h,a
        ld l,0x71
        push hl
.g2:    ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld a,R_GRND
        ROW_
        ld hl,0x0016
        push hl
        xor a
        ld (r_msb),a
        jp .gnext

.top:   ; ---- above the last line of the road: the rock, the sky, or nothing
        ld a,iyl
        ld (r_hor),a
        ld a,(g_mode)
        cp 2
        call z,rocks
        ld (r_save),sp
        ld sp,(r_sp)
        ld a,(r_msb)
        ld h,a
        ld l,0x71
        push hl
        ld a,(r_band)
        or 0x10
        ld h,a
        ld l,0x70
        push hl
        ld a,(g_drawn)
        or a
        jr z,.t0
        MOVE 0x12,PG_GATE / 2
.t0:    ld a,(g_mode)
        dec a
        jp z,.black
        cp 2
        jr z,.hole
        ld a,iyl                                ; the last line above the road
        cp 64
        jr c,.nosky
        ld ix,.nosky
        jp .sky
.nosky: MOVE 0x18,VIEW_X2
        MOVE 0x18,VIEW_X1
        MOVE 0x1C,1
.last:  ld hl,63 << 8 | EOL
        push hl
        MOVE 0x18,WIDE_X2
        MOVE 0x18,WIDE_X1
        MOVE 0x1C,1
        MOVE 0x70,0x10
        MOVE 0x17,(R_PANEL - 32) & 255
        MOVE 0x16,0
        MOVE 0x71,0
        MOVE 0x12,PG_SET / 2
        ld (r_sp),sp
        ld sp,(r_save)
        ret
        ; in the tunnel nothing is seen above the road
.black: ld a,iyl
        cp 64
        jr c,.nosky
        MOVE 0x18,VIEW_X2
        MOVE 0x18,VIEW_X1
        MOVE 0x1C,1
        ld a,iyl
        ld h,a
        ld l,EOL
        push hl
.shut:  MOVE 0x18,0                             ; from 255 to 0: nothing
        MOVE 0x18,255
        MOVE 0x1C,1
        jr .last
        ; at its end the opening alone, by the clip
.hole:  ld a,iyl
        inc a
        ld hl,g_top
        cp (hl)
        jr c,.black                             ; a hill hides it
        ld a,(hl)
        cp 64
        jr nc,.h1
        ld a,64
        ld (hl),a
.h1:    ld b,a
        ld (g_shut),a
        ld a,(g_in)
        or a
        ld a,iyl
        jr nz,.h7                               ; a bend: black above the road
        cp b
        jr c,.h2                                ; the road fills it
        ld ix,.h2
        jp .sky
.h7:    inc a
        ld (g_shut),a
.h2:    ld hl,(g_x2)
        ld a,h
        or a
        ld a,l
        jr z,.h3
        bit 7,h
        ld a,247
        jr z,.h3
        ld a,8
.h3:    cp 248
        jr c,.h4
        ld a,247
.h4:    add a,32
        rra
        ld h,a
        ld l,0x18
        push hl
        ld hl,(g_x1)
        ld a,h
        or a
        ld a,l
        jr z,.h5
        bit 7,h
        ld a,247
        jr z,.h5
        ld a,8
.h5:    cp 8
        jr nc,.h6
        ld a,8
.h6:    add a,32
        rra
        ld h,a
        ld l,0x18
        push hl
        MOVE 0x1C,1
        ld a,(g_shut)
        cp 65
        jp c,.last
        dec a
        ld h,a
        ld l,EOL
        push hl
        jp .shut
        ; the sky's last row stands on the horizon, or as deep below it as the game has it
.sky:   ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld de,(v_skyh)                          ; the skyline's row from the view's foot
        ld a,(r_hor)
        cpl
        sub 64                                  ; 191 - R_HOR
        ld l,a
        ld h,0                                  ; as many rows has the road
        or a
        sbc hl,de
        add hl,de
        jr c,.sk1
        ex de,hl
.sk1:   ld a,l                                  ; the lesser one: the picture's last row, line 191 - A
        cp 32
        jr nc,.sk3
        ld a,32                                 ; the picture has no more above
.sk3:   add a,R_SKY + 95 - 191 - 32
        ld h,a
        ld l,0x17
        push hl
        ld hl,(v_scroll)
        ld de,320
        or a
.sk2:   sbc hl,de
        jr nc,.sk2
        add hl,de
        ld a,h
        ld h,l
        ld l,0x16
        push hl
        ld h,a
        ld l,0x71
        push hl
        MOVE 0x70,0x10
        jp (ix)

; the rock beside and above the tunnel's mouth where there is no road: its two halves
rocks:  ld a,(g_end)
        ld b,a
        ld a,iyl
        inc a
        sub b
        ret c
        ret z
        ld c,a                                  ; so many lines
        ld (g_drawn),a
        ld (r_save),sp
        ld sp,(r_sp)
        ld a,(r_band)                           ; its colours
        ld b,a
        and 0xFE
        cp 2
        jr z,.b
        ld a,b
        or 0x10
        ld h,a
        ld l,0x70
        push hl
        ld a,2
        ld (r_band),a
.b:     ld a,(r_msb)
        or a
        jr z,.l
        ld h,a
        ld l,0x71
        push hl
        xor a
        ld (r_msb),a
.l:     ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld a,(g_next)
        dec a
        cp iyl
        jr c,.r                                 ; none, or still below it
        inc a
        jr z,.r
        ld e,a
        ld a,(g_wrap)
        ld b,a
        ld a,(g_row)
        add a,b
        ld (g_row),a
        ld a,(g_lim)
        cp e
        ld a,0
        jr z,.n
        ld a,e
        sub b
.n:     ld (g_next),a
.r:     ld a,(g_wm)
        or a
        jr z,.right
        cp 0x80 | 248 >> 2
        jr nc,.left
        ld e,a
        ld a,(g_sr)
        ld h,a
        ld l,0x16
        push hl
        ld a,iyl
        ld h,a
        ld l,e
        push hl
.left:  ld a,(g_sl)
        jr .one
.right: ld a,(g_sr)
.one:   ld e,a
        ld a,(g_row)
        ld h,a
        ld l,0x17
        push hl
        ld h,e
        ld l,0x16
        push hl
        dec iyl
        dec c
        jr nz,.l
        ld (r_sp),sp
        ld sp,(r_save)
        ret

; ---- a slot where the road is two: each has half of the four lanes; the left one bends as the game's lists say, the right one the other way. While
; there is no gap between them they are one
forks:  ld a,(s_side)
        or a
        ld h,w_r >> 8
        jr z,.f0
        ld h,w_or >> 8
.f0:    call .edges                             ; the left one: its middle, twice: (3 l + r) / 2
        ld hl,(r_xl)
        ld de,(r_xr)
        call .left2
        push hl
        call road.scr
        ld (r_sc),hl
        ld hl,(r_xl1)
        ld de,(r_xr1)
        call .left2
        pop de
        or a
        sbc hl,de
        ld a,(r_n)
        ld b,a
        call slide
        ld (r_dsc),hl
        ld a,(s_side)
        or a
        ld h,w_or >> 8
        jr z,.f1
        ld h,w_r >> 8
.f1:    call .edges                             ; the right one: (l + 3 r) / 2
        ld de,(r_xl)
        ld hl,(r_xr)
        call .right2
        push hl
        call road.scr
        ld (r_sc2),hl
        ld de,(r_xl1)
        ld hl,(r_xr1)
        call .right2
        pop de
        or a
        sbc hl,de
        ld a,(r_n)
        ld b,a
        call slide
        ld (r_dsc2),hl
        ld a,(r_i)                              ; how wide all of it is
        add a,a
        add a,w_r & 255                         ; not-address
        ld l,a
        ld h,w_r >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)
        add a,w_l - w_r
        ld l,a
        ld a,e
        sub (hl)
        inc l
        ld e,a
        ld a,d
        sbc a,(hl)
        inc l
        ld d,a                                  ; near
        ld a,c
        sub (hl)
        inc l
        ld c,a
        ld a,b
        sbc a,(hl)
        ld h,a
        ld l,c                                  ; far
        push de
        or a
        sbc hl,de
        ld a,(r_n)
        ld b,a
        call step64
        add hl,hl
        ld (r_dw),hl
        pop de
        ld h,e
        ld l,0
        srl d
        rr h
        rr l
        ld (r_w),hl
        ld a,(r_cnt)
        ld iyh,a
        ld (r_save),sp
        ld sp,(r_sp)
.l:     ld hl,(r_w)
        ld de,(r_dw)
        add hl,de
        ld (r_w),hl
        ld a,h
        ld ixl,a                                ; how wide one of them is
        ld hl,(r_sc)
        ld de,(r_dsc)
        add hl,de
        ld (r_sc),hl
        ex de,hl
        ld hl,(r_sc2)
        ld bc,(r_dsc2)
        add hl,bc
        ld (r_sc2),hl
        ld b,h
        ld c,l
        ld h,d
        ld l,e
        or a
        sbc hl,bc                               ; 64 times what is between their middles
        ld a,0
        bit 7,h
        jr nz,.one4
        add hl,hl
        jr c,.two
        add hl,hl
        jr c,.two
        ld a,h
        sub ixl
        jr nc,.gap
        xor a
.gap:   cp 8
        jr nc,.two
.one4:  srl a                                   ; one road still
        add a,ixl
        ld (.half),a
        sra d
        rr e
        sra b
        rr c
        ex de,hl
        add hl,bc
        ld a,(r_look)
        and 1
        jp .single
.two:   sra d
        rr e
        sra b
        rr c
        ex de,hl
        add hl,bc
        ex de,hl
        ld hl,MIDDLE * 64
        or a
        sbc hl,de                               ; 64 times the place halfway between them
        bit 7,h
        jp nz,.right
        add hl,hl
        ld a,h
        cp 124
        jp nc,.left
        add a,a
        and 0xF8
        cp 16
        jp c,.right
        ld ixh,a
        ld hl,(r_sc2)
        SCROLL_
        ld d,b
        ld e,c
        ld a,(r_msb)
        cp d
        jr z,.t1
        ld h,a
        ld l,0x71
        push hl
.t1:    ld a,(r_look)
        ld hl,r_band
        ld c,(hl)
        cp c
        jr z,.t2
        ld (hl),a
        ld a,c
        or 0x10
        ld h,a
        ld l,0x70
        push hl
.t2:    ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld hl,(r_sc)
        SCROLL_
        ld a,b
        cp d
        jr z,.t6
        ; low byte and high bit are written half a dot apart, and what stands between them could be road: a third scroll first, that shows the
        ; fields with either high bit: the columns 172 and 108, 128 from the road's middle, or those next to them
        ld h,e
        ld l,0x16
        push hl
        ld h,d
        ld l,0x71
        push hl
        ld a,140
        sub ixh
        jr nc,.t5
        cp -32
        jr c,.t4
        xor a
        jr .t5
.t4:    cp -64
        jr c,.t7
        ld a,255
        jr .t5
.t7:    add a,64
.t5:    ld h,a
        ld l,0x16
        push hl
        jr .t3
.t6:    ld h,e
        ld l,0x16
        push hl
.t3:    ld a,ixh
        rrca
        rrca
        or 0x80
        ld l,a
        ld a,iyl
        ld h,a
        push hl
        ld a,ixl
        srl a
        ld l,a
        ld h,T_LINE >> 8
        ld a,(hl)
        sub iyl
        sub 32
        ld h,a
        ld l,0x17
        push hl
        ld h,c
        ld l,0x16
        push hl
        ld a,b
        ld (r_msb),a
        jp .n
.right: ld hl,(r_sc2)                           ; the right one alone, or the end of the left one's fields where that is not in view
        ld de,MIDDLE * 64
        ex de,hl
        or a
        sbc hl,de
        bit 7,h
        jr z,.r1
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        add hl,hl
        jp c,.ground
        add hl,hl
        jp c,.ground
        ld a,ixl
        srl a
        add a,14
        cp h
        jp c,.ground
.r1:    ex de,hl
        jr .half2
.left:  ld hl,(r_sc)
        ld de,MIDDLE * 64
        ex de,hl
        or a
        sbc hl,de
        ld bc,-0x4000                           ; not-address: dot 256
        add hl,bc
        jr nc,.l1
        add hl,hl
        jp c,.ground
        add hl,hl
        jp c,.ground
        ld a,ixl
        srl a
        add a,14
        cp h
        jp c,.ground
.l1:    ex de,hl
.half2: ld a,ixl
        srl a
        ld (.half),a
        ld a,(r_look)
.single: ld ixh,a                               ; HL = the scroll, A = the look
        xor a
        ld (.at),a
        ld a,(.half)
        cp 90
        call nc,.wide
        SCROLL_
        ld a,0
.half   EQU $ - 1
        ld l,a
        ld h,T_LINE >> 8
        ld e,(hl)
.put:   ld a,(r_msb)
        cp b
        jr z,.p1
        ld h,a
        ld l,0x71
        push hl
        ld a,b
        ld (r_msb),a
.p1:    ld a,ixh
        ld hl,r_band
        ld d,(hl)
        cp d
        jr z,.p2
        ld (hl),a
        ld a,d
        or 0x10
        ld h,a
        ld l,0x70
        push hl
.p2:    ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld a,0                                  ; another row from this dot on
.at     EQU $ - 1
        or a
        jr z,.p3
        ld d,a
        jp m,.p4                                ; (that is: to the right of it nothing but fields)
        ld a,R_GRND
        jr .p5
.p4:    ld a,e
        ld e,R_GRND
.p5:    sub iyl
        sub 32
        ld h,a
        ld l,0x17
        push hl
        ld a,d
        add a,a
        or 0x80
        ld l,a
        ld a,iyl
        ld h,a
        push hl
        xor a
        ld (.at),a
.p3:    ld a,e
        sub iyl
        sub 32
        ld h,a
        ld l,0x17
        push hl
        ld h,c
        ld l,0x16
        push hl
.n:     dec iyl
        dec iyh
        jp nz,.l
        ld (r_sp),sp
        ld sp,(r_save)
        ret
; one road as wide as the picture: does the picture's next copy show? A = half its width, HL = the scroll, kept -> .AT
.wide:  push hl
        ld c,a
        ld de,-(MIDDLE - 128) * 64
        add hl,de
        ld a,h
        rla
        sbc a,a
        add hl,hl
        rla
        add hl,hl
        rla
        ld d,a
        ld e,h                                  ; DE = 128 - the middle
        ld a,186
        sub c
        ld b,a                                  ; as far as it may go
        bit 7,d
        jr nz,.wl
        ld a,d
        or a
        jr nz,.wr
        ld a,e
        cp b
        jr c,.w0
.wr:    ld a,140                                ; the right edge, 5 to 12 dots on: nothing but fields from there
        add a,c
        ld l,a
        ld h,0
        rl h
        or a
        sbc hl,de
        ld a,1
        bit 7,h
        jr nz,.wx
        ld a,l
        rrca
        rrca
        rrca
        and 31
        jr nz,.w1
        inc a
.w1:    cp 31
        jr nc,.w0
.wx:    ld (.at),a
.w0:    pop hl
        ret
.wl:    ld a,e                                  ; 128 + the way to the right: the left edge, 5 to 12 dots before it
        neg
        cp b
        jr c,.w0
        add a,123
        jr c,.wm
        sub c
        jr c,.w0
        jr .wn
.wm:    sub c
        jr nc,.wn1
.wn:    rrca
        rrca
        rrca
        and 31
        jr z,.w0
        cp 31
        jr c,.wo
.wn1:   ld a,31
.wo:    or 0x80
        jr .wx
.ground: ld bc,0
        ld e,R_GRND
        ld a,(r_look)
        ld ixh,a
        jp .put
.edges: ld a,(r_i)                              ; H = the lists' page
        add a,a
        ld l,a
        ld a,h
        cp w_or >> 8
        ld a,l
        jr z,.e0
        add a,w_r & 255                         ; not-address
.e0:    ld l,a
        push hl
        call pick
        ld (r_xr),de
        call pick
        ld (r_xr1),de
        pop hl
        ld a,l
        add a,w_l - w_r
        ld l,a
        call pick
        ld (r_xl),de
        call pick
        ld (r_xl1),de
        ret
.left2: call .c2
        ld de,200                               ; not farther out than it needs to be: 200 / 2 left of the screen
        add hl,de
        bit 7,h
        jr z,.lk
        ld hl,0
.lk:    or a
        sbc hl,de
        ret
.right2: call .c2
        ld de,710
        or a
        sbc hl,de
        bit 7,h
        jr nz,.rk
        ld hl,0
.rk:    add hl,de
        ret
.c2:    ld b,h                                  ; (3 HL + DE) / 2
        ld c,l
        add hl,hl
        add hl,bc
        add hl,de
        sra h
        rr l
        ret

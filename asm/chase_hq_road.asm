; ---- the road: the Copper's list, from its end to its beginning, for the lines from 191 up
; What a line needs is set at the end of the line before it. So that the scroll's high bit is written only where it changes, a line's WAIT is left to
; the line above it, which knows its own high bit: R_MSB and R_BAND say what the line below begins with. The list is pushed: SP is its place, so the
; loops call nothing.
        MACRO MOVE reg_, val_
        ld hl,(val_) << 8 | (reg_)
        push hl
        ENDM
        MACRO SCROLL_                           ; DE = a left edge's dot -> the scroll that puts column LEFT there: its low byte, C, and its high bit, B. AF, HL, DE lost
        ld hl,SC_LEFT
        or a
        sbc hl,de
        ld de,320
        bit 7,h
        jr z,.sn
.sa:    add hl,de
        bit 7,h
        jr nz,.sa
        jr .sd
.sn:    or a
        sbc hl,de
        jr nc,.sn
        add hl,de
.sd:    ld b,h
        ld c,l
        ENDM
        MACRO STEP_ place                       ; a place -> DE, 32nds of a dot, and it goes on by a line. AF, HL lost
        ld a,(place + 3)
        ld hl,place
        add a,(hl)
        ld (hl),a
        ld hl,(place + 4)
        ld de,(place + 1)
        adc hl,de
        ld (place + 1),hl
        ENDM
        MACRO DOT_                              ; DE, 32nds -> dots. B lost
        ld b,5
        bsra de,b
        ENDM
        MACRO PIC_                              ; DE = a road's width -> A = its row. That may be in the other picture than those of the lines below. HL, DE lost
        ld a,d
        or a
        jr nz,.big
        ld a,e
        cp W_FIRST
        jr nc,.big
        ld a,(r_pic)
        cp PG_WIDE / 2
        jr z,.n1
        ld h,a
        ld l,0x12
        push hl
        ld a,PG_WIDE / 2
        ld (r_pic),a
.n1:    ld a,e
        jr .in
.big:   ld a,(r_pic)
        cp PG_SET / 2
        jr z,.b1
        ld h,a
        ld l,0x12
        push hl
        ld a,PG_SET / 2
        ld (r_pic),a
.b1:    ld a,e
        sub W_ROW
.in:
        ENDM
EOL     EQU 0xC0                                ; not-address: WAIT for dot 268 of a line, its first byte
VIEW_X1 EQU 40 / 2                              ; not-address: the view: dots 8 to 247
VIEW_X2 EQU 279 / 2                             ; not-address
WIDE_X1 EQU 32 / 2                              ; not-address: the panel: 0 to 255
WIDE_X2 EQU 287 / 2                             ; not-address
; Every row has the road's left end at column LEFT, and there is a row for every width: so both of a line's edges are right to the dot, and each moves on
; its own. The widths to 229 are in the picture PG_WIDE, the others in the first one.
; The two registers of a change in the middle of a line, scroll and row, may be taken over a dot apart. So the picture's columns are chosen such
; that the state between them shows road as well: the new row with the old scroll where the left edge's line ends, the old row with the new scroll
; where the right one's begins. The change comes 3 to 10 dots inside the road, so that column is 290 to 297, left of the first lane's line in
; every road that is so wide.
LEFT    EQU 287                                 ; not-address: LEFT_EDGE in the art; the right edge's line has the road's end at 300
SC_LEFT EQU LEFT - 32                           ; not-address: the scroll + the left edge's dot
R_EDGE  EQU 300 - 32                            ; not-address: the right edge's line: its scroll + the edge's dot
L_EDGE  EQU SC_LEFT                             ; not-address: the left one's
W_FIRST EQU 230                                 ; not-address: the first picture's narrowest road,
W_ROW   EQU 70                                  ; not-address: and that less its row

; how a slot's numbers go from line to line: R_K, R_D0. R_I is the slot, IYL its first line, R_CNT how many it has
grade:  ld a,(r_i)
        add a,a
        add a,f_y & 255                         ; not-address
        ld l,a
        ld h,f_y >> 8
        ld e,(hl)
        inc l
        ld d,(hl)                               ; its near end
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)                               ; its far one
        ld a,iyl
        sub 96
        ld l,a
        ld a,d
        sub l
        ld h,a
        ld l,e
        ld (r_d0),hl                            ; the near end behind the first line: 0 to 1, and more where a hill hides the slot's beginning
        ex de,hl
        or a
        sbc hl,bc                               ; its rows
        ld a,h
        or l
        jr nz,.n0
        inc l
.n0:    ld b,0
        ld a,h
        or a
        jr nz,.n
        ld h,l
        ld l,a
        ld b,8
.n:     bit 7,h
        jr nz,.n1
        add hl,hl
        inc b
        jr .n
.n1:    ld a,b
        ld (r_nn),a
        ld c,l                                  ; 2^31 / that: the table's, less a part of the way to its next one
        ld l,h
        res 7,l
        ld h,T_RECL >> 8
        ld e,(hl)
        set 7,l
        ld d,(hl)
        res 7,l
        ld h,T_RECD >> 8
        ld l,(hl)
        ld h,c
        ex de,hl
        mul d,e
        sla e                                   ; half the way * C / 128
        rl d
        ld e,d
        ld d,0
        rl d
        or a
        sbc hl,de
        ld a,(r_cnt)
        dec a
        ld a,(r_nn)
        jr z,.one
        neg                                     ; so much a line, for a chan's 16ths: * 2^24 / its rows
        add a,7
        ld b,a
        ex de,hl
        bsrl de,b
        ld (r_k),de
        ret
.one:   ld b,a                                  ; one line: how much of its way is gone there, 0.16
        ld de,(r_d0)
        bsla de,b
        call mul16
        add hl,hl
        rl e
        rl d
        jr nc,.t
        ld de,0xFFFF
.t:     ld (r_k),de
        ret

; HL = a place where the slot begins, DE = where it ends, 16ths of a dot -> the three bytes at IX: that place at the first line, in 32nds of a
; dot (R_SH = 1) or 128ths (3) and their 256ths, half a dot more: it is rounded by cutting it off. The three behind them: its step
chan:   ld (.x0),hl
        ex de,hl
        or a
        sbc hl,de
        ld a,h
        ld (.sign),a
        rla
        jr nc,.p
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
.p:     ld a,h
        ld bc,(r_k)
        or a
        jr nz,.far
        ld h,b                                  ; * 8 bits: that is the most of them
        ld d,l
        ld e,b
        mul d,e
        ld h,l
        ld l,c
        ex de,hl
        mul d,e
        ld a,d
        add hl,a
        ld d,0
        ld a,h
        ld h,l
        ld l,e
        ld e,a
        jr .p1
.far:   ld d,b
        ld e,c
        call mul16
.p1:    ld a,(r_cnt)                            ; DE:HL
        dec a
        jp z,.one
        ld a,(r_sh)
        dec a
        jr z,.s1
        add hl,hl
        rl e
        rl d
        add hl,hl
        rl e
        rl d
.s1:    add hl,hl
        rl e
        rl d
        ld (ix+3),h                             ; DE:H = the step
        ld b,d
        ld c,e
        ld a,(r_d0)                             ; R_D0 of it; its last byte does not matter
        ld d,a
        mul d,e
        inc b
        djnz .steep
        ld a,e
        ld e,d
        ld d,b
.off:   ld (ix+0),a                             ; DE:A
        ld a,(r_d0 + 1)
        or a
        call nz,.whole
        ld hl,0
.x0     EQU $ - 2
        ld a,(r_sh)
        dec a
        jr z,.x1
        add hl,hl
        add hl,hl
        ld a,48
.x1:    add hl,hl
        add a,16
        add hl,a
        ld a,0
.sign   EQU $ - 1
        rla
        jr c,.neg
        add hl,de
        ld (ix+1),l
        ld (ix+2),h
        ld (ix+4),c
        ld (ix+5),b
        ret
.neg:   xor a
        sub (ix+0)
        ld (ix+0),a
        sbc hl,de
        ld (ix+1),l
        ld (ix+2),h
        xor a
        sub (ix+3)
        ld (ix+3),a
        ld a,0
        sbc a,c
        ld (ix+4),a
        ld a,0
        sbc a,b
        ld (ix+5),a
        ret
.steep: push de
        ld d,b
        ld a,(r_d0)
        ld e,a
        mul d,e
        pop hl
        ld a,h
        add de,a
        ld a,l
        jr .off
.whole: push bc                                 ; a hill hides A lines more of its beginning
.w1:    ex af,af'
        ld a,(ix+0)
        add a,(ix+3)
        ld (ix+0),a
        ex de,hl
        adc hl,bc
        ex de,hl
        ex af,af'
        dec a
        jr nz,.w1
        pop bc
        ret
.one:   ld hl,(.x0)
        ld a,(.sign)
        rla
        jr c,.o1
        add hl,de
        jr .o2
.o1:    or a
        sbc hl,de
.o2:    ld a,(r_sh)
        dec a
        jr z,.o3
        add hl,hl
        add hl,hl
        ld a,48
.o3:    add hl,hl
        add a,16
        add hl,a
        ld (ix+1),l
        ld (ix+2),h
        ret

; both edges of a slot's road -> C_L, C_R. A = R_SH: 1 or 3
edges:  ld (r_sh),a
        call grade
        ld ix,c_l
        ld hl,(r_xl)
        ld de,(r_xl1)
        call chan
        ld ix,c_r
        ld hl,(r_xr)
        ld de,(r_xr1)
        jp chan

; the slot's edges, near and far, in 16ths of a dot -> R_XL, R_XR, R_XL1, R_XR1; what is missing of its lanes and how it looks ->
; R_CUT, R_LOOK. A road of two lanes, or a tunnel's of three without lines, is a narrower one with all of its lanes. Carry: a fork, two roads
fit:    ld a,(r_i)
        add a,a
        add a,f_r & 255                         ; not-address
        call reach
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
; A = the slot's place in F_R or F_OR -> R_XR, R_XR1, R_XL, R_XL1, R_W0, R_W1: 16ths of a dot
reach:  ld l,a
        ld h,f_r >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        ld (r_xr),de
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (r_xr1),hl
        push hl
        ld a,(r_i)
        add a,a
        add a,f_w & 255                         ; not-address
        ld l,a
        ld h,f_w >> 8
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (r_w0),bc
        ld (r_w1),hl
        ex (sp),hl
        pop de
        or a
        sbc hl,de
        ld (r_xl1),hl
        ld hl,(r_xr)
        or a
        sbc hl,bc
        ld (r_xl),hl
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
        ld b,a
        add a,w_base & 255                      ; not-address
        ld l,a
        ld h,w_base >> 8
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

; HL + the road's width there (DE) * A / 32. BC kept
lanes:  or a
        ret z
        push bc
        ld c,e
        ld e,a
        mul d,e                                 ; the high byte's part: * 8 at the end
        ld b,e
        ld d,a
        ld e,c
        mul d,e
        ld a,d
        add a,b
        ld d,a
        ld b,5
        bsrl de,b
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
        ld a,PG_SET / 2
        ld (r_pic),a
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
.rock:  ld a,(r_pic)                            ; its mouth: from here up the other picture
        ld h,a
        ld l,0x12
        push hl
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
.same:  ld a,(g_mode)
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
        ld a,3
        call edges
        ld hl,(c_l)
        ld a,l
        ld (.fl),a
        ld hl,(c_r)
        ld a,l
        ld (.fr),a
        ld a,(c_l + 3)
        ld (.sl),a
        ld a,(c_r + 3)
        ld (.sr),a
        ld a,(r_cnt)
        ld iyh,a
        ld a,(r_msb)
        ld ixl,a
        call .which
        ld hl,(c_r + 1)
        ld de,(c_r + 4)
        exx
        ld hl,(c_l + 1)
        ld de,(c_l + 4)
        ld (r_save),sp
        ld sp,(r_sp)
.s:     ld a,l
        add a,a
        ld a,h
        adc a,a                                 ; the left edge's dot, and its bit 8
        cpl                                     ; SC_LEFT - that: the scroll
        ld ixh,a
        ld b,0
        jr c,.far
.s1:    ld c,a
        ld a,b
        cp ixl
        jr nz,.sm
.sb:    exx
        ld a,l
        add a,a
        ld a,h
        adc a,a                                 ; the right one's
        scf
        adc a,ixh                               ; so wide, its low byte
        ld b,a
        sub 0
.k1     EQU $ - 1
        cp 0
.k2     EQU $ - 1
        jr c,.leave
.s2:    ld a,b
        sub 0
.k3     EQU $ - 1
        sub iyl
        ld c,EOL
        ld b,iyl
        push bc
        ld b,a
        ld c,0x17
        push bc
        ld a,0
.fr     EQU $ - 1
        add a,0
.sr     EQU $ - 1
        ld (.fr),a
        adc hl,de
        exx
        ld b,c
        ld c,0x16
        push bc
        ld a,0
.fl     EQU $ - 1
        add a,0
.sl     EQU $ - 1
        ld (.fl),a
        adc hl,de
        dec iyl
        dec iyh
        jp nz,.s
        ld (r_sp),sp
        ld sp,(r_save)
        ld a,ixl
        ld (r_msb),a
.next:  ld hl,r_i
        inc (hl)
        jp .slot
.sm:    ld a,b                                  ; the line below starts with the other half of the picture
        ld b,ixl
        ld ixl,a
        ld a,c
        ld c,0x71
        push bc
        ld c,a
        jp .sb
.far:   cp 64                                   ; left of the view: 256 to 319
        inc b
        jr c,.s1
        dec b
        cp 144
        jr nc,.far1
        sub 64                                  ; farther: from 320 on it begins again
        jr .s1
.far1:  add a,64                                ; right of it: less than 0
        rl b
        jr .s1
.leave: ld a,b                                  ; this row is in the other picture
        ld (.lost),a
        ld a,(r_pic)
        ld b,a
        ld c,0x12
        push bc
        xor (PG_SET / 2) ^ (PG_WIDE / 2)
        ld (r_pic),a
        call .which
        ld b,0
.lost   EQU $ - 1
        jr .s2
.which: ld a,(r_pic)                            ; which widths are in the picture that is on, and where
        cp PG_WIDE / 2
        ld a,W_FIRST
        jr z,.w1
        ld a,297 - 256
.w1:    ld (.k1),a
        ld a,256 - W_FIRST
        jr z,.w2
        ld a,W_FIRST - 41
.w2:    ld (.k2),a
        ld a,32
        jr z,.w3
        ld a,W_ROW + 32
.w3:    ld (.k3),a
        ret

        ; ---- lines in the tunnel's mouth: the rock's left half, the road, its right half
.mouth: ld a,3
        call edges
        ld a,(c_l)
        ld (.mfl),a
        ld a,(c_l + 3)
        ld (.msl),a
        ld a,(c_r)
        ld (.mfr),a
        ld a,(c_r + 3)
        ld (.msr),a
        ld a,(r_cnt)
        ld iyh,a
        ld (g_drawn),a
        ld hl,(c_r + 1)
        ld de,(c_r + 4)
        exx
        ld hl,(c_l + 1)
        ld de,(c_l + 4)
        ld (r_save),sp
        ld sp,(r_sp)
.o:     ld a,l
        add a,a
        ld a,h
        adc a,a
        cpl
        ld (.mwide),a
        ld b,0
        jr nc,.mo1
        cp 64
        inc b
        jr c,.mo1
        dec b
        cp 144
        jr nc,.mo0
        sub 64
        jr .mo1
.mo0:   add a,64
        rl b
.mo1:   ld c,a                                  ; the road's scroll,
        ld a,b
        ld ixh,a                                ; its high bit; the rock's is always 0
        ld a,0
.mfl    EQU $ - 1
        add a,0
.msl    EQU $ - 1
        ld (.mfl),a
        adc hl,de
        exx
        ld a,l
        add a,a
        ld a,h
        adc a,a
        scf
        adc a,0
.mwide  EQU $ - 1
        srl a
        ld (.mhalf),a
        ld a,0
.mfr    EQU $ - 1
        add a,0
.msr    EQU $ - 1
        ld (.mfr),a
        adc hl,de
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
        ld c,0
.mhalf  EQU $ - 1
        ld a,(bc)
        sub iyl
        sub 32
        ld b,a
        ld c,0x17
        push bc
        exx
        ld a,c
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
        ld hl,(r_xl)                            ; is the next copy near? How far the middle is from the view's + half the width + 14 < 200, near and far
        ld de,(r_xr)
        call .copy
        ld hl,(r_xl1)
        ld de,(r_xr1)
.copy:  push hl                                 ; marks the side on which the next copy shows
        add hl,de
        ex (sp),hl
        ex de,hl
        or a
        sbc hl,de                               ; the width
        pop de                                  ; twice the middle
        push hl
        ld hl,-256 * 16
        add hl,de
        ld a,h
        or a
        jp p,.c1
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        ld a,0x80
.c1:    pop de
        add hl,de
        ld de,-(186 * 32 + 1)
        add hl,de
        ret nc
        ld hl,r_flags
        rla
        jr c,.c2
        set 0,(hl)                              ; the middle is far to the right: the left edge
        ret
.c2:    set 1,(hl)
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
        ld a,1
        call edges
        ld a,(r_flags)
        rrca
        jr nc,.nol
        ld a,(r_cut)                            ; the left edge, near and far
        ld hl,(r_xl)
        ld de,(r_w0)
        call lanes
        push hl
        ld a,(r_cut + 1)
        ld hl,(r_xl1)
        ld de,(r_w1)
        call lanes
        ex de,hl
        pop hl
        ld ix,c_el
        call chan
.nol:   ld a,(r_flags)
        bit 1,a
        jr z,.nor
        ld a,(r_cut + 2)                        ; the right one
        ld hl,(r_xr)
        ld de,(r_w0)
        call .less
        push hl
        ld a,(r_cut + 3)
        ld hl,(r_xr1)
        ld de,(r_w1)
        call .less
        ex de,hl
        pop hl
        ld ix,c_er
        call chan
.nor:
        ld a,(r_cnt)
        ld iyh,a
        ld (r_save),sp
        ld sp,(r_sp)
        jr .g
.less:  push hl                                 ; HL - DE * A / 32
        ld hl,0
        call lanes
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ret
.g:     STEP_ c_l
        DOT_
        ld (f_a),de
        STEP_ c_r
        DOT_
        ld hl,(f_a)
        ex de,hl
        or a
        sbc hl,de
        ex de,hl                                ; so wide
        ld a,d
        rra
        ld a,e
        rra
        ld c,a
        ld b,T_EDGE >> 8
        ld a,(bc)
        ld (.ledge),a
        inc a
        ld (.redge),a
        PIC_
        ld (.line),a
        ld de,(f_a)
        SCROLL_
        ld a,b
        ld ixh,a                                ; the middle's row: the scroll's high bit
        ld a,c
        ld (.low),a
        ; the right edge
        ld c,0                                  ; C: where the right edge's line begins, 0: it is not in view
        ld a,(r_flags)
        bit 1,a
        jr z,.gl
        STEP_ c_er
        ex de,hl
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
.gl:    ld b,0                                  ; B: where the left edge's line ends
        ld a,(r_flags)
        rrca
        jr nc,.have
        STEP_ c_el
        ex de,hl
        bit 7,h
        jr nz,.have
        ld a,h
        cp 0x20                                 ; not-address: dot 256
        jp nc,.g1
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
        STEP_ c_el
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
        ld a,PG_GATE / 2
        jr nz,.t0
        ld a,(r_pic)
.t0:    ld h,a
        ld l,0x12
        push hl
        ld a,(g_mode)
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
        ld a,f_r & 255                          ; not-address
        jr z,.f0
        ld a,f_or & 255                         ; not-address
.f0:    call .at_i                              ; the left one: its left edge
        call reach
        ld a,1
        ld (r_sh),a
        call grade
        ld ix,c_l
        ld hl,(r_xl)
        ld de,(r_xl1)
        call chan
        ld a,(s_side)
        or a
        ld a,f_or & 255                         ; not-address
        jr z,.f1
        ld a,f_r & 255                          ; not-address
.f1:    call .at_i                              ; the right one: its right edge
        call reach
        ld ix,c_r
        ld hl,(r_xr)
        ld de,(r_xr1)
        call chan
        ld hl,(r_w1)                            ; how wide one of them is
        srl h
        rr l
        ex de,hl
        ld hl,(r_w0)
        srl h
        rr l
        ld ix,c_el
        call chan
        ld a,(r_cnt)
        ld iyh,a
        ld (r_save),sp
        ld sp,(r_sp)
.l:     STEP_ c_el
        DOT_
        ld a,e
        ld ixl,a
        STEP_ c_l
        DOT_
        ld (f_a),de
        STEP_ c_r
        DOT_
        ld h,0
        ld a,ixl
        ld l,a
        ex de,hl
        or a
        sbc hl,de
        ld (f_b),hl                             ; the right one's left edge
        ld bc,(f_a)
        or a
        sbc hl,bc
        or a
        sbc hl,de                               ; what is between them
        bit 7,h
        jr nz,.one
        ld a,h
        or a
        jr nz,.two
        ld a,l
        cp 8
        jr nc,.two
.one:   ld hl,(f_b)                             ; one road still
        add hl,de
        ld de,(f_a)
        or a
        sbc hl,de
        ld a,(r_look)
        and 1
        jp .single
.two:   ld hl,(f_a)                             ; the place halfway between them
        add hl,de
        ld de,(f_b)
        add hl,de
        sra h
        rr l
        bit 7,h
        jp nz,.right
        ld a,h
        or a
        jp nz,.left
        ld a,l
        cp 248
        jp nc,.left
        and 0xF8
        cp 16
        jp c,.right
        ld (.x),a
        ld a,ixl
        ld e,a
        ld d,0
        PIC_
        ld (.row),a
        ld de,(f_b)
        SCROLL_
        ld (f_b),bc
        ld de,(f_a)
        SCROLL_
        ld de,(f_b)                             ; BC the left one's, DE the right one's
        ld a,(r_msb)
        cp d
        jr z,.t1
        ld h,a
        ld l,0x71
        push hl
.t1:    ld a,b
        ld (r_msb),a
        ld a,(r_look)
        ld l,a
        ld a,(r_band)
        cp l
        jr z,.t2
        ld h,a
        ld a,l
        ld (r_band),a
        ld a,h
        or 0x10
        ld h,a
        ld l,0x70
        push hl
.t2:    ld a,iyl
        ld h,a
        ld l,EOL
        push hl
        ld a,b
        cp d
        jr z,.t6
        ; low byte and high bit are written half a dot apart, and what stands between them could be road: a third scroll first, that shows
        ; fields with either high bit: the columns 196 and 132, or those next to them; a road half as wide as the widest leaves 54 to 274
        ld h,e
        ld l,0x16
        push hl
        ld h,d
        ld l,0x71
        push hl
        ld a,(.x)
        ld l,a
        ld a,164
        sub l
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
.t3:    ld a,0
.x      EQU $ - 1
        rrca
        rrca
        or 0x80
        ld l,a
        ld a,iyl
        ld h,a
        push hl
        ld a,0
.row    EQU $ - 1
        sub iyl
        sub 32
        ld h,a
        ld l,0x17
        push hl
        ld h,c
        ld l,0x16
        push hl
        jp .n
.right: ld de,(f_b)                             ; the right one alone,
        jr .half2
.left:  ld de,(f_a)                             ; the left one
.half2: ld a,ixl
        ld l,a
        ld h,0
        push hl                                 ; is anything of it in view? 14 dots more on either side
        add hl,de
        ld bc,14
        add hl,bc
        bit 7,h
        jp nz,.no
        ld hl,-270
        add hl,de
        bit 7,h
        jp z,.no
        pop hl
        ld a,(r_look)
.single: ld (.look),a                           ; DE = its left edge, HL = its width, A = the look
        ld (.w),hl
        xor a
        ld (.at),a
        ld a,h                                  ; half of it
        rra
        ld a,l
        rra
        cp 90
        call nc,.wide
        SCROLL_
        ld de,0
.w      EQU $ - 2
        PIC_
        ld e,a
.put:   ld a,(r_msb)
        cp b
        jr z,.p1
        ld h,a
        ld l,0x71
        push hl
        ld a,b
        ld (r_msb),a
.p1:    ld a,0
.look   EQU $ - 1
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
; one road as wide as the picture: does the picture's next copy show? A = half its width, DE = its left edge, kept -> .AT
.wide:  push de
        ld c,a
        ld l,a
        ld h,0
        add hl,de
        ex de,hl
        ld hl,128
        or a
        sbc hl,de
        ex de,hl                                ; DE = 128 - the middle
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
.w0:    pop de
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
.no:    pop hl                                  ; nothing but fields
        ld bc,0
        ld e,R_GRND
        ld a,(r_look)
        ld (.look),a
        xor a
        ld (.at),a
        jp .put
.at_i:  ld c,a
        ld a,(r_i)
        add a,a
        add a,c
        ret

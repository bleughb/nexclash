; ---- the road: the Copper's list, from its end to its beginning, for the lines from 191 up
; What a line needs is set at the end of the line before it. So that the scroll's high bit is written only where it changes, a line's WAIT is left to
; the line above it, which knows its own high bit: R_MSB and R_BAND say what the line below begins with. The list is pushed: SP is its place, so the
; loops call nothing.
        MACRO MOVE reg_, val_
        ld hl,(val_) << 8 | (reg_)
        push hl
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

; the slot's edges at its far end -> R_XL1, R_XR1, kept where the numbers below hold them. A = the slot
ends:   add a,a
        add a,v_r & 255                         ; not-address
        ld l,a
        ld h,v_r >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        push hl
        call .keep
        ld (r_xr1),de
        pop hl
        ld a,l
        add a,v_l - v_r - 1
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)
        call .keep
        ld (r_xl1),de
        ret
.keep:  ld hl,400                               ; DE within -400 to 700
        add hl,de
        bit 7,h
        jr z,.k1
        ld de,-400
        ret
.k1:    ld bc,-1100
        add hl,bc
        bit 7,h
        ret nz
        ld de,700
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
        MOVE 0x18,WIDE_X2                       ; the panel of the next picture
        MOVE 0x18,WIDE_X1
        MOVE 0x1C,1
        MOVE 0x70,0x10
        MOVE 0x17,(R_PANEL - 32) & 255
        MOVE 0x16,0
        MOVE 0x71,0
        ld (r_sp),sp
        ld sp,(r_save)
        ld hl,(v_x)                             ; the road at the view's foot
        ld (r_xr),hl
        ld bc,-295
        add hl,bc
        ld (r_xl),hl
        ld a,96
        ld (r_prev),a
        xor a
        ld (r_i),a
        ld (r_msb),a
        ld (r_band),a
        ld iyl,191
.slot:  ld a,(r_i)
        cp 21
        jp nc,.top
        and 3
        call z,poll
        ld a,(r_i)
        call ends
        ld a,(r_i)
        ld e,a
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
        ; its colours: 0 light, 1 dark, 4 more without lanes
        ld a,(v_p + 1)
        add a,e
        rrca
        and 1
        ld c,a
        ld a,(v_ring)
        add a,e
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        bit 6,(hl)
        jr z,.lan
        set 2,c
.lan:   ld hl,r_band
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
        call step64
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        sra h
        rr l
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
        ; which edges need lines of their own: lanes missing, or the picture's next copy in view
        call .flags
        ld a,(r_flags)
        or a
        jr z,.plain
        ld a,(r_n)                              ; is there room for that? 24 bytes a line, 8 for each line above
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
        ld a,(r_n)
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
.next:  ld hl,(r_xl1)
        ld (r_xl),hl
        ld hl,(r_xr1)
        ld (r_xr),hl
        ld hl,r_i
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
.flags: ld a,(r_i)
        add a,a
        add a,a
        add a,v_cut & 255                       ; not-address
        ld l,a
        ld h,v_cut >> 8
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
        ld a,(r_i)
        add a,a
        add a,a
        add a,v_cut & 255                       ; not-address
        ld l,a
        ld h,v_cut >> 8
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
        ld a,(r_n)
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

.top:   ; ---- the sky, above the last line of the road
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
        ld a,iyl                                ; the last line above the road
        cp 64
        jr c,.nosky
        ld h,a
        ld l,EOL
        push hl
        ; the sky's last row stands on the horizon, or as deep below it as the game has it
        ld de,(v_skyh)                          ; the skyline's row from the view's foot
        ld a,191
        sub iyl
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
.nosky: MOVE 0x18,VIEW_X2
        MOVE 0x18,VIEW_X1
        MOVE 0x1C,1
        ld hl,63 << 8 | EOL
        push hl
        MOVE 0x18,WIDE_X2
        MOVE 0x18,WIDE_X1
        MOVE 0x1C,1
        MOVE 0x70,0x10
        MOVE 0x17,(R_PANEL - 32) & 255
        MOVE 0x16,0
        MOVE 0x71,0
        ld (r_sp),sp
        ld sp,(r_save)
        ret

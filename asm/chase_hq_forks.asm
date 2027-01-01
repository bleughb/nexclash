; Chase H.Q. painted: the road's slots at a fork, in the pages' page (PG_SCR), at slot 6 while the road is made: there is no room for them with the rest.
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

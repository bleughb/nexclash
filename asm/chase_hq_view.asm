; Chase H.Q. painted: a view of the play, drawn from two states of the game and a time between them. Pages PG_CODE, slots 2 and 3; the work page
; at slot 0, the hooks' page at slot 1, slots 4 to 7 this code's.
;
; The road. Layer 2 holds two pictures of 320 x 256: the panel, the sky and the widest roads in one, the others in the other. There is a line of road for
; every width from 1 to 296 dots, seen straight on, its left end always in the same column, and each kerb's edge alone. The Copper shows them: for every
; line of the view it chooses the row (how wide the road is there) and the scroll (where its left edge is), and at the bands' ends the palette offset.
; Nothing of the road is ever drawn, and nothing has to be drawn twice. Where a line of the road ends otherwise than its picture does, or the picture's next
; copy would come into view 320 dots on, the Copper changes both once more in the middle of the line, to the row that has this edge alone.
; Where the edges are is reckoned in 16ths of a dot and more, and each is rounded once, at the very end: numbers rounded on the way make lines tremble.

; HL = a, DE = b -> HL = a + (b - a) * V_F / 256. AF, BC, DE lost
lerp:   ld a,(v_full)
        or a
        jr z,.l
        ex de,hl
        ret
.l:     ex de,hl
        or a
        sbc hl,de                               ; HL = b - a, DE = a
        ex de,hl
        bit 7,d
        jr nz,.neg
        call .mul
        add hl,bc
        ret
.neg:   xor a
        sub e
        ld e,a
        sbc a,a
        sub d
        ld d,a
        call .mul
        or a
        sbc hl,bc
        ret
.mul:   ld a,(v_f)                              ; BC = DE * A / 256
        ld b,e
        ld e,a
        ld c,a
        mul d,e                                 ; the high byte's part
        push de
        ld d,b
        ld e,c
        mul d,e
        ld c,d
        ld b,0
        pop de
        ex de,hl
        add hl,bc
        ld b,h
        ld c,l
        ex de,hl
        ret

; ---- a view for the frame V_AT, V_F and V_FULL say where between the states
build:
        nextreg 0x54,PG_TAB
        ; where the camera is
        ld hl,(s0_p)
        ld de,(s1_p)
        call lerp
        ld (v_p),hl
        ld a,l
        and 0xFC
        ld (v_frac),a
        ld a,(s0_p + 1)
        ld b,a
        ld a,h
        sub b
        ld (v_ring),a                           ; the first row's place in the lists
        ld hl,(s1_x)                            ; in 16ths of a dot
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld hl,(s0_x)
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        call lerp
        ld (v_xf),hl
        ld hl,(s0_skyh)
        ld de,(s1_skyh)
        call lerp
        ld (v_skyh),hl
        ld hl,(s0_turn)
        ld de,(s1_turn)
        call lerp
        ld (v_turn),hl
        ld a,96                                 ; the view's foot, before the first row
        ld (w_h),a
        ld (w_m),a
        call heights
        call poll
        call sides
        call sky
        call poll
        call road
        call poll
        call things
        jp send

; ---- the 21 rows of posts, all in fractions of a dot: a row or an edge that is rounded here trembles in every line up to the next one. F_Y: how far below
; row 96 each stands, F_W: how wide the road is there; W_BASE: how large things are. V_H, V_M: the same as whole rows, and the least of them so far: what a
; hill hides. On flat ground a row lies at H, the road is 3 H + 7 wide, and a hill moves the row by H * the slopes so far / 64
heights: ld a,(v_frac)
        rrca
        rrca                                    ; the step, 0 to 63
        ld d,a
        ld e,T_STEP
        mul d,e
        ld hl,T_BASE + 1
        add hl,de
        push hl
        pop ix
        ld hl,T_BASEL + 1
        add hl,de
        push hl
        pop iy
        ld hl,96 << 8                           ; the view's foot
        ld (f_y),hl
        ld hl,295 * 16
        ld (f_w),hl
        ld a,96
        ld (w_base),a
        ld hl,f_y + 2
        ld (.fy),hl
        ld hl,f_w + 2
        ld (.fw),hl
        ld hl,w_base + 1
        ld (.wb),hl
        ld a,(v_ring)
        add a,w_slope & 255                     ; not-address
        ld e,a
        ld d,w_slope >> 8
        ; HL = - the first slope * the part of its segment gone by; every row adds its own
        ld a,(v_frac)
        ld c,a
        ld a,(de)
        push de
        call smul                               ; HL = A signed * C
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        pop de
        exx
        ld hl,v_h
        ld de,v_m
        ld c,96
        exx
.row:   ld a,(de)
        inc e
        add a,h
        ld h,a
        push hl
        push de
        ld b,(ix+0)
        ld c,(iy+0)                             ; BC = H
        inc ix
        inc iy
        push hl
        ld a,c                                  ; things' size, rounded
        rla
        ld a,b
        adc a,0
        ld hl,0
.wb     EQU $ - 2
        ld (hl),a
        inc hl
        ld (.wb),hl
        ld h,b                                  ; 3 H + 7 in 16ths
        ld l,c
        add hl,hl
        ld de,7 * 256 + 8
        add hl,de
        add hl,bc                               ; 17 bits
        rr h
        rr l
        ex de,hl
        ld a,3
        push bc
        ld b,a
        bsrl de,b
        pop bc
        ld hl,0
.fw     EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.fw),hl
        pop hl
        ld a,h
        or l
        jr z,.level
        bit 7,h
        jr nz,.down
        call hpart
        add hl,bc
        ld a,h
        cp 0x7E
        jr c,.have
        ld hl,0x7E00
        jr .have
.down:  xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        call hpart
        ld d,b
        ld e,c
        ex de,hl
        or a
        sbc hl,de                               ; no less than 0 - 0x7F00
        ld a,h
        cp -40
        jr nc,.have
        cp 0x80
        jr c,.have
        ld hl,-40 * 256
        jr .have
.level: ld h,b
        ld l,c
.have:  ex de,hl
        ld hl,0
.fy     EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.fy),hl
        ld a,e                                  ; rounded: where things stand
        rla
        ld a,d
        adc a,0
        ex af,af'
        ld a,e                                  ; and up: the last line of the road before it
        add a,255
        ld a,d
        adc a,0
        pop de
        pop hl
        exx
        ld b,a
        ex af,af'
        ld (hl),a
        inc l
        ld a,c                                  ; the least of them so far
        xor 0x80
        ld c,a
        ld a,b
        xor 0x80
        cp c
        jr c,.less
        ld a,c
.less:  xor 0x80
        ld c,a
        ld (de),a
        inc e
        ld a,(.left)
        dec a
        ld (.left),a
        exx
        jp nz,.row
        ld a,21
        ld (.left),a
        ; the road ends, and the sky begins, 20 segments away, and not at the last row of posts: that comes nearer and jumps back with each segment, and the
        ; whole sky would go up and down with it
        ld hl,(f_y + 42)
        ld de,(f_y + 40)
        or a
        sbc hl,de
        push de
        push af
        jp p,.far
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
.far:   ld a,(v_frac)
        ld d,l
        ld e,a
        mul d,e
        ld l,d
        ld d,h
        ld e,a
        mul d,e
        ld a,l
        add de,a                                ; its part of the way
        pop af
        pop hl
        jp m,.up
        add hl,de
        jr .end
.up:    or a
        sbc hl,de
.end:   ld a,l
        add a,255
        ld a,h
        adc a,0
        xor 0x80
        ld hl,v_m + 19
        ld c,a
        ld a,(hl)
        xor 0x80
        cp c
        jr c,.crest                             ; a hill hides that place
        ld a,c
.crest: xor 0x80
        inc l
        ld (hl),a
        ret
.left:  db 21

; HL = BC * HL / 64, both 8.8 and without a sign: 0x7F00 at the most. DE lost
hpart:  ld d,h
        ld e,b
        mul d,e
        ld a,d
        cp 0x20
        jr nc,.big
        push hl
        ex de,hl
        add hl,hl
        add hl,hl
        ex (sp),hl
        ld d,l
        ld e,b
        mul d,e
        ld l,c
        ex de,hl
        mul d,e
        xor a
        add hl,de
        adc a,a
        add hl,hl
        adc a,a
        add hl,hl
        adc a,a
        ld l,h
        ld h,a
        pop de
        add hl,de
        bit 7,h
        ret z
.big:   ld hl,0x7F00
        ret

; HL = A (signed) * C. DE lost
smul:   ld e,c
        or a
        jp m,.n
        ld d,a
        mul d,e
        ex de,hl
        ret
.n:     neg
        ld d,a
        mul d,e
        ld hl,0
        or a
        sbc hl,de
        ret

; ---- the road's edges at the 22 rows. F_R: the right one in 16ths of a dot, the left one is F_W beside it; W_R, W_L: both as whole dots. Where it forks,
; the other road's: F_OR, W_OR, W_OL
sides:  ld hl,(v_xf)
        ld de,w_r
        ld bc,w_l
        exx
        ld hl,f_r
        exx
        ld a,(s_side)                           ; the lists have the left road's bends
        call .one
        ld a,(s1_fork)
        or a
        ret z
        ld hl,(v_p)                             ; they part by 8 dots a segment
        ld de,(s_fork)
        or a
        sbc hl,de
        bit 7,h
        jr z,.on
        ld hl,0
.on:    srl h                                   ; 8.8 segments * 8 * 16
        rr l
        ex de,hl
        ld hl,(v_xf)
        ld a,(s_side)
        or a
        jr z,.o0
        sbc hl,de                               ; the other one is the left one
        jr .o1
.o0:    add hl,de
.o1:    xor 1
        exx
        ld hl,f_or
        exx
        ld de,w_or
        ld bc,w_ol
.one:   ; HL = the right edge at the foot, DE, BC = the lists for right and left, HL' = that in fractions, A = 1: a fork's right road
        ld (.r),de
        ld (.l),bc
        ld (.x),hl
        or a
        ld hl,0
        jr z,.o2
        ld hl,0x44ED                            ; NEG
.o2:    ld (.turn),hl
        ld (.turn0),hl
        exx
        ld (.f),hl
        exx
        ld hl,f_t
        ld a,(.f)
        cp f_r & 255                            ; not-address
        jr z,.o3
        ld hl,f_ot
.o3:    ld (.t),hl
        ld hl,f_w
        ld (.w),hl
        ld a,(v_frac)
        rrca
        rrca
        ld d,a
        ld e,T_STEP
        mul d,e
        ld hl,T_SCALE
        add hl,de
        push hl
        ld bc,T_SCALEL - T_SCALE
        add hl,bc
        push hl
        pop iy
        pop ix                                  ; how much of a bend shows, 0.16
        ld a,(v_ring)
        add a,w_curve & 255                     ; not-address
        ld e,a
        ld d,w_curve >> 8
        ld (.list),de
        add a,w_type - w_curve
        ld l,a
        ld h,d
        ld a,(v_frac)
        ld c,a
        ld a,(hl)
        cp 0xE0
        ld a,(de)
        jr c,.t0
.turn0: nop
        nop
.t0:    call smul
        ex de,hl
        ld hl,0x8000
        or a
        sbc hl,de
        ld (.angle),hl
        ld a,21
        ld (.n),a
        ld hl,0
.x      EQU $ - 2
        call .put
.row:   push hl                                 ; HL = the edge
        ld hl,0
.list   EQU $ - 2
        ld c,(hl)
        ld a,l
        add a,w_type - w_curve
        inc hl
        ld (.list),hl
        ld l,a
        ld a,(hl)
        cp 0xE0
        ld a,c
        jr c,.t1
.turn:  nop
        nop
.t1:    ld hl,0
.angle  EQU $ - 2
        add a,h
        ld h,a
        ld (.angle),hl
        add hl,hl                               ; the angle / 128 is the word's number, the rest of it, twice, the way to the next one
        ld c,l
        ld a,h
        ld h,T_CURVE >> 10
        rl h
        add a,a
        ld l,a
        rl h
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        sub e                                   ; (less than 16 dots)
        ld l,c
        ld h,a
        ex de,hl
        mul d,e
        ld e,d
        ld d,0
        add hl,de                               ; where the road would go there
        ex de,hl
        ld hl,(.t)
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.t),hl
        ex de,hl
        pop de
        push de
        or a
        sbc hl,de
        ld a,h
        ld (.neg),a
        jp p,.up
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
.up:    ld d,(ix+0)
        ld e,(iy+0)
        inc ix
        inc iy
        call mul16                              ; DE:HL
        add hl,hl
        ld hl,0
        adc hl,de                               ; rounded
        ex de,hl
        pop hl
        ld a,0
.neg    EQU $ - 1
        rla
        jr c,.sub
        add hl,de
        jr .xx
.sub:   sbc hl,de
        inc hl                                  ; (the carry was set)
.xx:    call .put
        ld a,0
.n      EQU $ - 1
        dec a
        ld (.n),a
        jr nz,.row
        ret
.put:   push hl
        ex de,hl
        ld hl,0
.f      EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.f),hl
        ld hl,0
.w      EQU $ - 2
        ld c,(hl)
        inc l
        ld b,(hl)
        inc hl
        ld (.w),hl
        ld hl,8
        add hl,de
        push hl
        or a
        sbc hl,bc
        ex de,hl
        ld b,4
        bsra de,b
        ld hl,0
.l      EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.l),hl
        pop de
        bsra de,b
        ld hl,0
.r      EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.r),hl
        pop hl
        ret

.t:     dw 0

; HL * DE -> DE:HL, without signs. AF, BC lost
mul16:  ld b,l
        ld c,e
        ld e,l
        ld l,d
        push hl
        ld l,c
        mul d,e
        ex de,hl
        mul d,e
        xor a
        add hl,de
        adc a,a
        ld e,c
        ld d,b
        mul d,e
        ld b,a
        ld c,h
        ld a,d
        add a,l
        ld h,a
        ld l,e
        pop de
        mul d,e
        ex de,hl
        adc hl,bc
        ex de,hl
        ret

; ---- what of its four lanes the road has at each piece: how much is missing left and right, near and far, in eighths of a lane
cuts:   ld a,(v_ring)
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        ld de,v_cut
        ld b,21
.p:     ld a,(hl)
        inc l
        ld c,a
        and 3
        jr nz,.some
        ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
        inc e
        djnz .p
        ret
.some:  exx
        dec a
        add a,a
        add a,a
        add a,a
        ld b,a                                  ; B = left
        exx
        ld a,c
        exx
        ld c,a                                  ; C = the kind
        bit 6,c
        jr nz,.one
        ld a,8
        bit 7,c
        jr nz,.three
        ld a,16
.three: sub b
        jr nc,.r
        xor a
.r:     ld h,b                                  ; H, L = left near, far; D, E = right near, far
        ld l,b
        ld d,a
        ld e,a
        ld a,c
        and 12
        jr z,.put
        bit 5,c
        jr z,.left
        ld a,8                                  ; the right edge moves by a lane
        bit 7,c
        jr z,.w
        xor a
.w:     ld d,a                                  ; the wide one
        add a,8
        ld e,a
        bit 4,c
        jr nz,.half                             ; wide, then narrow
        ld a,d
        ld d,e
        ld e,a
        jr .half
.left:  ld a,h                                  ; the left edge: its own place, and a lane further out
        sub 8
        bit 4,c
        jr z,.l0
        ld l,a
        jr .lh
.l0:    ld h,a
.lh:    ld a,h
        add a,l
        srl a
        bit 2,c
        jr z,.l2
        ld l,a
        jr .put
.l2:    ld h,a
        jr .put
.one:   ld b,0                                  ; the tunnel has three lanes, a fork is two roads in the place of one
        xor a
        bit 7,c
        jr nz,.r
        ld a,8
        jr .r
.half:  ld a,d
        add a,e
        srl a
        bit 2,c
        jr z,.h2
        ld e,a
        jr .put
.h2:    ld d,a
.put:   ld a,h
        exx
        ld (de),a
        inc e
        exx
        ld a,l
        exx
        ld (de),a
        inc e
        exx
        ld a,d
        exx
        ld (de),a
        inc e
        exx
        ld a,e
        exx
        ld (de),a
        inc e
        dec b
        jp nz,.p
        ret

; ---- the sky: its columns that come into view. The picture is 256 wide, the ring in Layer 2 is 320
sky:    ld hl,(v_turn)                          ; within 1280, that both go into
.a:     bit 7,h
        jr z,.b
        ld bc,1280
        add hl,bc
        jr .a
.b:     ld bc,1280
        or a
        sbc hl,bc
        jr nc,.b
        add hl,bc
        ld (v_scroll),hl
        ; V_SKYLO: the first column there is, of 320. Wanted: 40 to 279 behind the scroll
        ld bc,40
        add hl,bc
        ld de,(sky_lo)
        or a
        sbc hl,de                               ; how far to the right of it, within 1280
        call mod1280
        ld a,h
        or a
        jr nz,.far
        ld a,l
        cp 81
        ret c                                   ; all there
        ; up to 255 to the right: columns come at the right end
.right: sub 80
        ld b,a
.rr:    push bc
        ld hl,(sky_lo)                          ; the column that leaves on the left becomes the one 320 on
        push hl
        inc hl
        call mod1280
        ld (sky_lo),hl
        pop hl
        ld bc,320
        add hl,bc
        call mod1280
        call column
        pop bc
        djnz .rr
        ret
.far:   ld bc,-1280                             ; to the left: -1 to -255 less than nothing
        add hl,bc
        ld a,h
        inc a
        jr nz,.all
        ld a,l
        neg
        ld b,a
        cp 200
        jr nc,.all
.ll:    push bc
        ld hl,(sky_lo)
        dec hl
        call mod1280
        ld (sky_lo),hl
        call column
        pop bc
        djnz .ll
        ret
.all:   ld hl,(v_scroll)
sky_all: call mod1280                           ; HL = the first column: all 320
        ld (sky_lo),hl
        ld bc,320
.c:     push bc
        push hl
        call column
        call poll
        pop hl
        inc hl
        call mod1280
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,.c
        ret
mod1280: bit 7,h
        jr z,.p
        ld bc,1280
        add hl,bc
        ret
.p:     ld bc,1280
        or a
        sbc hl,bc
        ret nc
        add hl,bc
        ret
column: ld a,(v_sky)                            ; HL = the column, 0 to 1279: 96 bytes of it. Slots 5 and 6
        ld c,a
        add a,2
        nextreg 0x55,a
        push hl
        ld a,l                                  ; 32 bytes a column
        ld h,0xA0 >> 5                          ; not-address: slot 5
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex (sp),hl
        push hl
        ld de,320
        or a
.m:     sbc hl,de
        jr nc,.m
        add hl,de
        ld a,l
        and 31
        or 0xC0                                 ; not-address: slot 6
        ld d,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        bit 0,h
        jr z,.h
        add a,8
.h:     add a,PG_SET
        nextreg 0x56,a
        ld e,R_SKY
        pop hl
        ld b,l
        ex (sp),hl
        ld a,c
        rl b                                    ; the half
        adc a,0
        ld c,a
        push bc
        ld bc,32
        ldir
        pop bc
        ld a,c
        nextreg 0x55,a
        pop hl
        ld a,l
        and 0x7F
        rrca
        rrca
        ld h,a
        and 0xC0
        ld l,a
        ld a,h
        and 0x1F
        or 0xA0                                 ; not-address: slot 5
        ld h,a
        ld bc,64
        ldir
        ret


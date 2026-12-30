; Chase H.Q. painted: a view of the play, drawn from two states of the game and a time between them. Pages PG_CODE, slots 2 and 3; the work page
; at slot 0, the hooks' page at slot 1, slots 4 to 7 this code's.
;
; The road. Layer 2 holds one picture of 320 x 256 for the whole of the play: the panel, the sky, and the road seen straight on in 114 widths, a line
; each, with the edges of 6 kerbs alone. The Copper shows them: for every line of the view it chooses the row (how wide the road is there) and the
; scroll (where its middle is), and at the bands' ends the palette offset. Nothing of the road is ever drawn, and nothing has to be drawn twice.
; Where a line of the road ends otherwise than its picture does, or the picture's next copy would come into view 320 dots on, the Copper changes
; both once more in the middle of the line, to the row that has this edge alone.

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
        ld hl,(s0_x)
        ld de,(s1_x)
        call lerp
        ld (v_x),hl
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

; ---- the 21 rows of posts: H (how far below row 96 each stands), M (the least of them so far: what a hill hides)
heights: ld a,(v_frac)
        rrca
        rrca                                    ; the step, 0 to 63
        ld l,a
        ld h,32
        ex de,hl
        mul d,e
        ld hl,T_BASE + 1
        add hl,de
        ld (.base),hl
        ld a,(v_ring)
        add a,w_slope & 255                     ; not-address
        ld e,a
        ld d,w_slope >> 8
        ; C = - the first slope * the part of its segment gone by, in 1/256; every row adds its own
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
        ld bc,21 * 256 + 96
        exx
        ld ix,0
.base   EQU $ - 2
.row:   ld a,(de)
        inc e
        add a,h
        ld h,a                                  ; C
        push hl
        push de
        bit 7,h
        jr nz,.down
        ld e,(ix+0)
        ld c,e
        ld d,h
        mul d,e
        ex de,hl
        ld d,e                                  ; the low byte of C
        ld e,c
        mul d,e
        ld a,l
        add a,d
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        add hl,hl
        add hl,hl
        ld a,h                                  ; base * C / 64
        or a
        jp p,.up1
        ld a,127
.up1:   add a,c
        jp pe,.top
        jp .have
.top:   ld a,127
        jp .have
.down:  xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        ld e,(ix+0)
        ld c,e
        ld d,h
        mul d,e
        ex de,hl
        ld d,e
        ld e,c
        mul d,e
        ld a,l
        add a,d
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        add hl,hl
        add hl,hl
        ld a,h
        neg                                     ; -128 at the least: base * C / 64 is below 192, and base above 9
        jp m,.neg1
        jr z,.neg1
        ld a,-128
.neg1:  add a,c
.have:  pop de
        pop hl
        inc ix
        exx
        ld (hl),a
        inc l
        sub c                                   ; C is 96 at the most, -40 at the least: below 0 without an overflow, or above with one
        jp pe,.lower
        jp p,.hid
        jr .less
.lower: jp m,.hid
.less:  add a,c
        bit 7,a
        jr z,.in
        cp -40
        jp p,.in
        ld a,-40
.in:    ld c,a
.hid:   ld a,c
        ld (de),a
        inc e
        djnz .more
        exx
        ret
.more:  exx
        jp .row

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

; ---- the road's edges at the 22 rows: V_R, V_L, a word each; where it forks, the other road's: W_OR, W_OL
sides:  ld hl,(v_x)
        ld de,w_r
        ld bc,w_l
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
.on:    ld b,5
        ex de,hl
        bsrl de,b
        ld hl,(v_x)
        ld a,(s_side)
        or a
        jr z,.o0
        sbc hl,de                               ; the other one is the left one
        jr .o1
.o0:    add hl,de
.o1:    xor 1
        ld de,w_or
        ld bc,w_ol
.one:   ; HL = the right edge at the foot, DE, BC = the lists for right and left, A = 1: a fork's right road
        ld (.r),de
        ld (.l),bc
        ld (.x),hl
        or a
        ld hl,0
        jr z,.o2
        ld hl,0x44ED                            ; NEG
.o2:    ld (.turn),hl
        ld (.turn0),hl
        ld a,(v_frac)
        rrca
        rrca
        ld l,a
        ld h,32
        ex de,hl
        mul d,e
        ld hl,T_SCALE
        add hl,de
        push hl
        ld bc,T_WIDE - T_SCALE
        add hl,bc
        push hl
        pop iy                                  ; the width's part
        pop ix                                  ; the bend's part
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
        ld de,0
.x      EQU $ - 2
        ld hl,(.r)
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.r),hl
        ld hl,-295
        add hl,de
        ld (.left),hl
        ld b,h
        ld c,l
        ld hl,(.l)
        ld (hl),c
        inc l
        ld (hl),b
        inc hl
        ld (.l),hl
        ld b,22
.row:   push bc                                 ; DE = x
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
        add hl,hl                               ; the angle / 128, twice, is the word's place
        ld a,h
        ld h,T_CURVE >> 10
        rl h
        add a,a
        ld l,a
        rl h
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                  ; where the road would go there
        or a
        sbc hl,de
        ld c,(ix+0)
        inc ix
        push de
        bit 7,h
        jr nz,.neg
        call .part
        pop hl
        jr .xx
.neg:   xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        call .part
        xor a
        sub e
        ld e,a
        sbc a,a
        sub d
        ld d,a
        pop hl
.xx:    add hl,de                               ; HL = x, DE = the step
        ld b,d
        ld c,e
        ex de,hl
        ld hl,0
.r      EQU $ - 2
        ld (hl),e
        inc l
        ld (hl),d
        inc hl
        ld (.r),hl
        ld hl,0
.left   EQU $ - 2
        add hl,bc
        ld c,(iy+0)
        ld b,0
        inc iy
        add hl,bc
        ld (.left),hl
        ld b,h
        ld c,l
        ld hl,0
.l      EQU $ - 2
        ld (hl),c
        inc l
        ld (hl),b
        inc hl
        ld (.l),hl
        pop bc
        djnz .row
        ret
.part:  ld a,l                                  ; DE = HL * C / 1024, rounded
        ld d,h
        ld e,c
        mul d,e
        ld h,d
        ld l,e
        ld d,a
        ld e,c
        mul d,e
        ld a,l
        add a,d
        ld l,a
        jr nc,.c
        inc h
.c:     inc hl
        inc hl
        srl h
        rr l
        srl h
        rr l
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


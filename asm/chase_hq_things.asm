; ---- what stands on the road, from the nearest on: sprite 0 is on top, and where there are more than 128 it is the farthest that go.
; The player's car is always the nearest. A row of posts at a segment stands behind every car nearer than it and before every farther one.
t_begin: ld a,(v_pack)
        ld d,a
        ld e,K_SIZE >> 8
        mul d,e
        ld a,e
        add a,packets >> 8
        ld h,a
        ld l,0
        ld (d_attr),hl
        ld bc,K_LOAD
        add hl,bc
        ld (d_load),hl
        ld a,128
        ld (d_left),a
        xor a
        ld (d_loads),a
        ld (d_clips),a
        ld (d_full),a
        ld hl,d_stamp
        inc (hl)
        jr nz,.st
        ld (hl),128                             ; the numbers begin again, from their middle
        ld hl,p_stamp
        ld b,l                                  ; 128
.st0:   ld a,(hl)
        sub 128
        jr nc,.st1
        xor a
.st1:   ld (hl),a
        inc l
        djnz .st0
.st:    ld a,(q_count)                          ; the views still to be seen, the one that is seen
        add a,2
        ld (d_safe),a
        ld a,1
        ld (d_soon),a
        call order
        ; ---- the player's car
        nextreg 0x54,PG_SIZE
        nextreg 0x55,PG_LIST
        nextreg 0x56,PG_LIST + 1
        nextreg 0x57,PG_MAP
        ld a,255
        ld (d_crest),a
        xor a
        ld (d_right),a
        call window
        ret
things: call t_begin
        ; the turbos left, on top of everything
        ld a,191 + 32
        ld (d_feet),a
        ld a,(v_none)
        and 2
        jr nz,.car0
        ld a,(s1_turbo)
        and 3
        jr z,.car0
        ld b,a
        ld hl,8
.tu:    push bc
        push hl
        ld (d_x),hl
        ld a,(s_wheel)
        ld b,N_TURBO
        call draw.size
        pop hl
        pop bc
        ld a,16
        add hl,a
        djnz .tu
.car0:  ld a,(s0_up)                            ; how high the player's car is
        ld l,a
        ld h,0
        ld a,(s1_up)
        ld e,a
        ld d,h
        call lerp
        ld a,l
        ld (v_up),a
        call fx_top
        ld a,(v_none)
        rrca
        jp c,.rows
        ld a,(v_low)                            ; in the air: its shadow stays on the road
        ld b,a
        ld a,(v_up)
        sub b
        sub 4
        ld (d_air),a
        ld hl,(S_CAR)
        ld a,h
        ld h,0
        ld (d_x),hl
        ld hl,v_up
        sub (hl)
        ld (d_feet),a
        ld c,a
        ld a,(d_air)
        or a
        jp m,.car1
        ld a,c
        sub 3                                   ; (the one in the picture goes)
        ld (d_crest),a
.car1:  ld a,(s1_look)
        ld c,a
        and 0x80
        or N_PLAYER
        ld b,a
        ld a,c
        and 15
.me:    call draw.size
        call fx_under
        ld a,(d_air)
        or a
        jp m,.rows
        ld hl,(S_CAR)
        ld a,(v_low)
        ld b,a
        ld a,h
        sub b
        ld (d_feet),a
        ld a,(s1_look)
        ld c,a
        and 0x80
        or N_SHADOW
        ld b,a
        ld a,c
        and 15
.sh:    sub 5
        jr nc,.sh
        cp -2                                   ; turned less than half: as straight on
        ld a,0
        jr nc,.sh1
        inc a
.sh1:   ld h,0
.shade: call at
.rows:  ; ---- the rows
        ld hl,d_order
        ld (d_cars),hl
        xor a
        ld (d_i),a
.row:   ld a,(d_full)
        or a
        jp nz,.out
        ld a,(d_i)
        ld hl,g_row0
        cp (hl)
        call z,.hole                            ; what is beyond the tunnel's mouth, or its end, shows in the opening alone
        ld hl,(d_cars)                          ; cars nearer than this row
.car:   ld a,(hl)                               ; the row they are behind, + 1
        ld b,a
        ld a,(d_i)
        cp b
        jr c,.posts
        push hl
        call car
        pop hl
        inc hl
        inc hl
        inc hl
        inc hl
        ld (d_cars),hl
        jr .car
.posts: ld a,(d_i)
        cp 20
        jr nc,.out
        ld hl,g_row0                            ; at a bend in the tunnel the game's lamps of that row still stand in front of the wall
        cp (hl)
        jr nz,.p
        ld a,(g_in)
        or a
        jr z,.p
        call window
        call posts
        call .hole
        jr .p1
.p:     call posts
.p1:    ld hl,d_i
        inc (hl)
        ld a,(hl)
        and 3
        call z,poll
        jp .row
.out:   ; the sprites left over are switched off
        call poll
        ld a,(d_left)
        ld b,a
        ld a,128
        sub b
        ld c,a
        ld a,(d_worst)
        cp c
        jr nc,.w
        ld a,c
        ld (d_worst),a
.w:     ld a,b
        or a
        jr z,.done
        ld hl,(d_attr)
        ld de,5
        inc hl
        inc hl
        inc hl
.off:   ld (hl),0x40                            ; not seen, and it has its fifth byte like the others
        add hl,de
        djnz .off
.done:  ld a,(v_pack)
        ld d,a
        ld e,K_SIZE >> 8
        mul d,e
        ld a,e
        add a,(packets + K_LOADS) >> 8
        ld h,a
        ld l,(packets + K_LOADS) & 255          ; not-address
        ld a,(d_loads)
        ld (hl),a
        ret

.hole:  ld hl,(g_x1)                            ; tiles that are in it by more than half
        ld de,32 - 8
        add hl,de
        ld de,25
        or a
        sbc hl,de
        bit 7,h
        jr z,.h0
        ld hl,0
.h0:    add hl,de
        ld (d_lo),hl
        ex de,hl
        ld hl,(g_x2)
        ld bc,32 - 7 - 280
        add hl,bc
        bit 7,h
        jr nz,.h1
        ld hl,0
.h1:    ld bc,280
        add hl,bc
        or a
        sbc hl,de
        jr nc,.h2
        ld hl,0
.h2:    ld (d_span),hl
        ld a,(g_top)
        add a,40
        ret c
        cp 97
        ret c
        ld (d_ty),a
        ret

window: ld hl,25                                ; tiles are drawn where they come into view
        ld (d_lo),hl
        ld hl,280 - 25
        ld (d_span),hl
        ld a,97
        ld (d_ty),a
        ret

; ---- the row's posts, right and left, and what lies on the road there
posts:  ld a,(d_i)
        ld c,a
        ld a,(v_ring)
        add a,c
        ld b,a                                  ; the place in the lists
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        ld a,(hl)
        cp 0xE0                                 ; not-address: where the road forks they stand between the two
        sbc a,a
        inc a
        ld (d_fork),a
        push bc
        ld a,b
        add a,w_right & 255                     ; not-address
        ld l,a
        ld h,w_right >> 8
        ld a,(hl)
        or a
        ld e,0
        call nz,.post
        pop bc
        push bc
        ld a,b
        add a,w_left & 255                      ; not-address
        ld l,a
        ld h,w_left >> 8
        ld a,(hl)
        or a
        ld e,16
        call nz,.post
        pop bc
        ld a,b
        add a,w_obst & 255                      ; not-address
        ld l,a
        ld h,w_obst >> 8
        ld a,(hl)
        or a
        ret z
        ld (d_type),a
        ld a,(d_fork)
        or a
        ret nz
        ld a,b
        add a,w_across & 255                    ; not-address
        ld l,a
        ld a,(hl)
        push af
        ld hl,f_r
        call stand
        pop af                                  ; its place between the edges
        call between
        ld a,(d_type)
        ld b,a
        ld a,(d_index)
        jp draw.size
.post:  ; A = type, E = 0 right, 16 left
        and 15
        add a,e
        ld c,a
        ld a,e
        ld (d_right),a                          ; not 0: D_X is the picture's right end
        ld a,(v_stage)
        ld d,a
        ld e,32
        mul d,e
        ld a,e
        add a,c
        ld l,a
        ld h,S_TYPE >> 8
        ld a,(hl)
        or a
        ret z
        ld (d_type),a
        ld a,l
        add a,S_OFFS & 255                      ; not-address: from stage 4 on they are in the next 256
        ld l,a
        jr nc,.o4
        inc h
.o4:    ld b,(hl)                               ; how far from the edge at full size
        push bc
        ld a,(d_fork)
        or a
        ld hl,f_r
        jr z,.p1
        ld a,(s_side)                           ; the left post at the left road's end in the middle, the right one at the right road's: which of the lists?
        ld b,a
        ld a,c
        swapnib
        xor b
        rrca                                    ; carry: the road that is taken
        jr c,.p1
        ld hl,f_or
        ld a,(s1_fork)
        or a
        jr nz,.p1
        pop bc                                  ; the other road is there no longer
        ret
.p1:    call stand
        pop bc
        ld a,b                                  ; the offset, outwards, 16ths of a dot: * Z_N / 256
        bit 7,a
        jr z,.op
        neg
.op:    ld de,(z_n)
        ld h,a
        ld l,d
        ld d,h
        mul d,e
        ld a,d
        ld d,h
        ld e,l
        mul d,e
        add de,a
        bit 7,b
        jr z,.o
        ld hl,0
        or a
        sbc hl,de
        ex de,hl
.o:     push de
        ld hl,(z_n)                             ; the road's width there
        ld a,7 * 16
        add hl,a
        push hl
        ld a,(d_i)                              ; the offset less what the road has lost of its lanes there, on this side
        add a,a
        add a,a
        add a,(v_cut + 3) & 255                 ; not-address
        bit 4,c
        jr z,.e
        sub 2
.e:     ex de,hl
        ld l,a
        ld h,v_cut >> 8
        ld a,(hl)
        ld hl,0
        call lanes
        ex de,hl
        pop bc                                  ; BC = the width
        pop hl
        or a
        sbc hl,de
        ex de,hl
        ld hl,(z_x)
        ld a,(d_fork)
        or a
        jr nz,.fork
        ld a,(d_right)
        or a
        jr z,.right
        sbc hl,bc
        sbc hl,de
        ld a,7 * 16                             ; the game's stand so much nearer on this side (55 of them measured, at every distance)
        add hl,a
        jr .put
.fork:  srl b                                   ; halfway between its edges
        rr c
        sbc hl,bc                               ; (no carry, or half a 16th)
        ld a,(d_right)
        or a
        jr z,.right
        sbc hl,de
        jr .put
.right: add hl,de
.put:   call dots
        ld a,(d_type)
        ld b,a
        cp N_LEG
        ld a,(d_index)
        jp nz,draw.size
        ; a gantry: the right leg comes first; with the left one what lies across them, the leg's size, as many pieces as it takes, behind both
        call draw.size
        ld hl,d_gaterow
        ld a,(d_right)
        or a
        ld a,(d_i)
        jr nz,.across
        ld (hl),a
        ld hl,(d_x)
        ld de,32 + 256 + 16                     ; not-address: farther to the right nothing of it is seen
        or a
        sbc hl,de
        jr c,.g1
        ld hl,0
.g1:    add hl,de
        ld (d_gate),hl
        ret
.across: cp (hl)
        ld (hl),255                             ; not-address
        ret nz                                  ; it has no right leg
        ld hl,(d_x)
        ld a,(d_w)
        add hl,a
.g2:    bit 7,h                                 ; nor to the left of the view
        jr nz,.g3
        ld a,h
        or a
        jr nz,.piece
        ld a,l
        cp 17
        jr nc,.piece
.g3:    ld a,16
        add hl,a
        jr .g2
.piece: ld (d_beam),hl
        ld de,(d_gate)
        or a
        sbc hl,de
        ret nc
        ld a,(d_full)
        or a
        ret nz
        ld a,l                                  ; the last one ends at the leg
        cp -16 & 255                            ; not-address
        jr c,.g4
        inc h
        jr nz,.g4
        ld hl,-16
        jr .g5
.g4:    ld hl,(d_beam)
        or a
        sbc hl,de
.g5:    add hl,de
        ld de,-32
        add hl,de
        ld (d_x),hl
        xor a
        ld (d_right),a
        nextreg 0x54,PG_SIZE
        ld a,(d_index)
        ld b,N_BEAM
        call draw.size
        ld hl,(d_beam)
        ld a,16
        add hl,a
        jr .piece
; the row D_I + 1's numbers -> Z_, then TIE. HL = the road's list: F_R or F_OR
stand:  ld (d_road),hl
        ld a,(d_i)
        inc a
        add a,a
        ld e,a
        add a,l
        ld l,a
        ld c,(hl)
        inc l
        ld b,(hl)
        ld (z_x),bc
        ld a,e
        add a,f_w & 255                         ; not-address
        ld l,a
        ld h,f_w >> 8
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        add hl,-7 * 16
        ld (z_n),hl
        ld a,e
        add a,f_y & 255                         ; not-address
        ld l,a
        ld h,f_y >> 8
        ld c,(hl)
        inc l
        ld b,(hl)
        ld (z_y),bc
        ld a,(d_i)
        add a,v_h & 255                         ; not-address
        ld l,a
        ld h,v_h >> 8
        ld e,(hl)
        add a,v_m - v_h
        ld l,a
        ld a,(hl)
        call crest
        ld a,(d_i)
        ld hl,w_base + 1
        add hl,a
        ld b,(hl)
        jp tie

; A = the highest row before a thing: that hides what is lower; E = its own -> D_CREST
crest:  add a,128
        ld d,a
        ld a,e
        add a,128
        ld e,a
        ld a,d
        cp e
        jr c,.f1
        ld a,255                                ; it stands in view
.f1:    ld (d_crest),a
        ret

; HL = 16ths of a dot -> D_X. AF, B, DE, HL lost
dots:   ld a,8
        add hl,a
        ex de,hl
        ld b,4
        bsra de,b
        ld (d_x),de
        ret

; A = a place between the road's edges at Z_N, 256ths from the left one: the left end of the thing D_TYPE, of the size D_INDEX -> D_X
between: ld hl,(z_n)
        ld bc,7 * 16
        add hl,bc
        neg
        jr z,.l
        ld e,h
        ld d,a
        ld h,a
        mul d,e
        ld a,d
        ld d,h
        ld h,a                                  ; (H < 19: that is 0 to 18)
        ld a,e
        ld e,l
        mul d,e
        ld l,d
        add hl,a
.l:     ex de,hl
        ld hl,(z_x)
        or a
        sbc hl,de
        push hl
        ld a,(d_i)                              ; is it left of where the road goes from there?
        add a,a
        add a,f_t & 255                         ; not-address
        ld l,a
        ld h,f_t >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        pop hl
        push hl
        or a
        sbc hl,de
        bit 7,h
        pop hl
        jr z,dots
        push hl                                 ; then its right end is where it should be, whatever the size
        ld hl,(z_own)
        dec hl
        ld c,(hl)
        ld hl,(z_n)
        ld d,c
        ld e,l
        mul d,e
        ld a,d
        ld d,c
        ld e,h
        mul d,e
        add de,a
        push de
        ld a,(d_type)
        and 0x7F
        ld l,a
        ld h,S_DIR >> 11
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,(d_index)
        add a,a
        add a,a
        add hl,a
        ld d,(hl)                               ; the picture's
        ld e,16
        mul d,e
        pop hl
        or a
        sbc hl,de
        jr c,.g
        ld a,(d_index)                          ; the largest picture, and nearer than it is made for: it grows no more, so its left end is the one
        or a
        jr nz,.g
        ld h,a
        ld l,a
.g:     pop de
        add hl,de
        jp dots

; ---- a thing's size and the row it stands on belong together. Its sizes are steps, and if its feet went on between them, its top would go back a little with
; every view and jump up with each size, and that is seen as a trembling. So it stands on the row that its size is right for, or a part of the way there. A
; thing that reaches above the horizon needs all of it, a car, which is below it, a third: then its top never goes back while it comes nearer. Sideways it goes
; on as it does: from the edge that is the nearer one to the point it comes from, its width only ever grows the way that it goes.
; D_TYPE, B = its row's size, Z_N, Z_Y -> D_INDEX, Z_B, D_FEET. AF, BC, DE, HL lost
tie:    ld a,(d_type)
        and 0x7F
        ld l,a
        ld h,S_DIR >> 11
        add hl,hl
        add hl,hl
        add hl,hl
        inc l
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)                               ; its ladder
        inc l
        ld a,b
        cp 97
        jr c,.l
        ld a,96
.l:     add de,a
        ld a,(de)
        ld (d_index),a
        ld c,a
        ld e,(hl)
        inc l
        ld d,(hl)                               ; the rows that its sizes are for: 48 times, a word, and rounded
        inc l
        ld b,(hl)                               ; the last of them
        inc l
        ld a,(hl)
        ld (.s),a
        ex de,hl
        ld (z_own),hl
        ld a,c
        add hl,a
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (z_b),a
        ld hl,(z_n)
        ex de,hl
        or a
        sbc hl,de                               ; so much more than the row's
        ld (.diff),hl
        ld a,h
        ld (.sign),a
        rla
        ld a,c
        jr c,.less
        cp b                                    ; the smallest: farther than it is made for
        jr nz,.d
        ld hl,(z_y)
        jp .feet
.less:  or a                                    ; the largest: nearer
        ld hl,(z_y)
        jp z,.feet
        ld hl,(.diff)
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
.d:
        ld a,h
        cp 2
        jr c,.d1
        ld hl,0x01FF                            ; not-address
.d1:    ld a,0
.s      EQU $ - 1
        inc a
        jr z,.all
        dec a                                   ; * A / 256
        ld d,a
        ld e,l
        ld l,a
        mul d,e
        ld a,d
        ld e,h
        ld h,0
        dec e
        jr z,.d2
        ld l,h
.d2:    add hl,a
.all:   ld b,h                                  ; BC = the way there: 9 bits
        ld c,l
        ld de,(z_n)
        ld hl,-512
        add hl,de
        jr c,.i1
        ld hl,0
.i1:    ld a,l                                  ; / 16
        and 0xF0
        or h
        swapnib
        ld l,a
        cp 32                                   ; carry: one more bit of the table's
        ld h,S_INV >> 8
        ld h,(hl)
        ld a,0
        ld d,h
        ld e,c
        jr nc,.i2
        ld a,c
.i2:    mul d,e
        add a,d
        jr c,.i3
        bit 0,b
        jr z,.i4
        add a,h
        jr nc,.i4
.i3:    ld a,255
.i4:    ld d,a
        ld hl,(z_y)                             ; DE of its row, 2^18 is all
        push hl
        ld a,h
        ld (.vs),a
        rla
        jr nc,.v
        xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
.v:     call mul16
        ld b,2
        bsrl de,b
        ld a,0
.vs     EQU $ - 1
        xor 0
.sign   EQU $ - 1
        rla
        pop hl
        jr c,.n
        add hl,de
        jr .feet
.n:     sbc hl,de                               ; (and 1 / 256 of a dot)
.feet:  ld a,l
        rla
        ld a,h
        adc a,128
        ld (d_feet),a
        ret
.diff:  dw 0

; ---- a car: HL = its entry in D_ORDER: row + 1, the part of the way to the next row, which car
car:    inc hl
        ld c,(hl)                               ; C = 256ths from the row before to its own row
        inc hl
        ld a,(hl)                               ; the car's record in S1
        inc hl
        ld e,(hl)
        ld (d_xr),a
        ld a,e
        ld (d_type),a
        cp N_HELI
        jp z,fx_heli
        ld a,(d_i)                              ; none where the road is two
        ld hl,v_ring
        add a,(hl)
        add a,w_type & 255                      ; not-address
        ld l,a
        ld h,w_type >> 8
        ld a,(hl)
        cp 0xE0
        ret nc
        ld hl,f_r
        ld (d_road),hl
        call .stand
        ld a,(d_i)
        add a,a
        jr .size
.stand: ld a,(d_i)                              ; the road's height there, and what hides it
        add a,a
        add a,f_y & 255                         ; not-address
        ld l,a
        ld h,f_y >> 8
        call .edge
        ld (z_y),de
        ld a,e                                  ; its row, rounded, and what hides that
        rla
        ld a,d
        adc a,0
        ld e,a
        add a,128
        ld (d_feet),a
        ld a,(d_i)
        add a,w_m & 255                         ; not-address
        ld l,a
        ld h,w_m >> 8
        ld a,(hl)
        jp crest
.size:  push af
        add a,f_w & 255                         ; not-address
        ld l,a
        ld h,f_w >> 8
        call .edge
        ex de,hl
        add hl,-7 * 16
        ld (z_n),hl
        pop af
        add a,f_r & 255                         ; not-address
        ld l,a
        ld h,f_r >> 8
        call .edge
        ld (z_x),de
        ld a,(d_i)
        ld hl,w_base
        add hl,a
        ld a,(hl)
        inc l
        ld b,(hl)
        call .umid
        ld b,a
        call tie
        ld a,(d_xr)                             ; its place, between the states
        sub s1_cars & 255                       ; not-address
        rrca
        rrca
        add a,s1_place & 255                    ; not-address
        ld l,a
        ld h,s1_place >> 8
        ld a,(hl)
        call between
        xor a
        ld (d_right),a
        ld a,(d_xr)
        sub s1_cars & 255                       ; not-address
        rrca
        rrca
        ld c,a
        add a,v_hop & 255                       ; not-address
        ld l,a
        ld h,v_hop >> 8
        ld a,(d_feet)
        sub (hl)
        ld (d_feet),a
        ld a,(d_index)
        push af
        ld a,(z_b)
        ld b,a
        ld a,c
        ld hl,f_target
        cp (hl)
        call z,fx_target
        ld a,(d_type)
        ld b,a
        pop af
        jp draw.size
.edge:  ld e,(hl)                               ; DE = a word between two of a list, C 256ths on
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or a
        sbc hl,de
        push de
        ld b,h
        ld d,l
        bit 7,h
        jr z,.e1
        xor a
        sub l
        ld d,a
        sbc a,a
        sub h
        ld h,a
.e1:    ld e,c
        mul d,e
        ld a,d
        ld d,h
        ld e,c
        mul d,e
        add a,e
        ld e,a
        ld a,d
        adc a,0
        ld d,a
        pop hl
        bit 7,b
        jr nz,.e2
        add hl,de
        ex de,hl
        ret
.e2:    or a
        sbc hl,de
        ex de,hl
        ret
.umid:  ld d,a                                  ; A = A + (B - A) * C / 256. HL, C kept
        ld a,b
        sub d
        ld b,d
        jr c,.m1
        ld d,a
        ld e,c
        mul d,e
        ld a,b
        add a,d
        ret
.m1:    neg
        ld d,a
        ld e,c
        mul d,e
        ld a,b
        sub d
        ret

; ---- the cars in view, the nearest first -> D_ORDER; their places between the states go into S1's bytes behind the thing
order:  ld hl,d_order
        ld (d_list),hl
        ld (hl),255
        ld b,0
.car:   push bc
        ld a,b
        add a,a
        add a,a
        add a,s1_cars & 255                     ; not-address
        ld l,a
        ld h,s1_cars >> 8
        ld (d_xr),a
        ld e,(hl)
        inc l
        ld d,(hl)                               ; where it is
        inc l
        ld c,(hl)                               ; its place across
        inc l
        ld a,(hl)
        ld (d_type),a
        or a
        jp z,.no
        ld a,l
        sub s1_cars - s0_cars
        ld l,a
        ld b,(hl)
        xor a
        ld (d_same),a
        ld a,(d_type)
        xor b
        and 0x7F                                ; the other side of the same picture is the same thing
        jr nz,.new                              ; it was not there before
        dec l
        ld b,(hl)                               ; and where across
        dec l
        ld a,(hl)
        dec l
        ld l,(hl)
        ld h,a
        push hl
        or a
        sbc hl,de
        ld a,h
        pop hl
        inc a
        cp 8                                    ; more than 7 segments: another one
        jr nc,.new
        push bc
        call lerp
        pop bc
        ex de,hl
        ld h,0
        ld l,b
        ld b,0
        push de
        ld d,b
        ld e,c
        call lerp
        pop de
        ld c,l
        ld a,1
        ld (d_same),a
.new:   ld a,(d_xr)
        ld l,a
        ld h,s1_place >> 8
        sub s1_cars & 255                       ; not-address
        rrca
        rrca
        add a,s1_place & 255                    ; not-address
        ld l,a
        ld (hl),c
        push de
        sub s1_place - s1_hop                   ; its height
        ld l,a
        ld e,(hl)
        ld a,(d_same)
        or a
        jr z,.hop
        push hl
        ld a,l
        sub s1_hop - s0_hop
        ld l,a
        ld l,(hl)
        ld h,0
        ld d,h
        call lerp
        ld e,l
        pop hl
.hop:   ld a,l
        add a,v_hop - s1_hop
        ld l,a
        ld (hl),e
        pop de
        ex de,hl
        ld de,(v_p)
        or a
        sbc hl,de                               ; how far before the camera. The segments' numbers begin again at 0 after 255: only the difference counts
        ld a,h
        cp 20
        jr nc,.no
        ld a,(v_p)
        ld e,a
        ld d,0
        add hl,de                               ; from the row before the first one
        call .insert
.no:    pop bc
        inc b
        ld a,b
        cp 6
        jp nz,.car
        ld a,(s1_heli)
        or a
        ret z
        ld (d_xr),a
        ld a,N_HELI
        ld (d_type),a
        ld a,(v_p)
        ld l,a
        ld h,3                                  ; so many segments before the camera
.insert: ld a,h
        or a
        jr nz,.i1
        ; before the first row: the way there begins at the view's foot
        ld a,(v_p)
        ld d,a
        ld a,l
        sub d
        ld h,a
        ld a,d
        neg
        ld d,a                                  ; L = H * 256 / D
        ld l,0
        ld b,8
.dv:    add hl,hl
        ld a,h
        jr c,.dv1
        cp d
        jr c,.dv2
.dv1:   sub d
        ld h,a
        inc l
.dv2:   djnz .dv
        ld h,0
.i1:    ex de,hl                                ; D = the row it is before, E = the part
        ld hl,d_order
.i2:    ld a,(hl)
        cp d
        jr c,.i3
        jr nz,.here
        inc hl
        ld a,(hl)
        dec hl
        cp e
        jr nc,.here
.i3:    inc hl
        inc hl
        inc hl
        inc hl
        jr .i2
.here:  push de                                 ; the rest moves up
        ex de,hl
        ld hl,(d_list)
        push hl
        or a
        sbc hl,de
        ld b,h
        ld c,l
        inc bc
        pop hl
        push de
        ld d,h
        ld e,l
        inc de
        inc de
        inc de
        inc de
        ld (d_list),de
        lddr
        pop hl
        pop de
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld a,(d_xr)
        ld (hl),a
        inc hl
        ld a,(d_type)
        ld (hl),a
        ret

; ---- a picture of a thing: A = thing + 128 mirrored, B = the size of its row. D_X, D_RIGHT, D_FEET, D_CREST
draw:   ld c,a
        and 0x7F
        ld l,a
        ld h,S_DIR >> 11
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(hl)
        inc l
        ld d,(hl)                               ; its sizes
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; its ladder
        ld a,b
        cp 97
        jr c,.l
        ld a,96
.l:     add hl,a
        ld a,(hl)
        jr .rec
.size:  ld c,b                                  ; B = thing + 128 mirrored, A = which picture
        push af
        ld a,c
        and 0x7F
        ld l,a
        ld h,S_DIR >> 11
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(hl)
        inc l
        ld d,(hl)
        pop af
.rec:   ld (d_index),a
        add a,a
        add a,a
        ex de,hl
        add hl,a
        ld a,(hl)
        ld (d_w),a
        add a,15
        and 0xF0
        swapnib
        ld (d_cols),a
        ld b,a
        inc hl
        ld a,(hl)
        add a,15
        and 0xF0
        swapnib
        ld (d_rows),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (d_list),de
        ; its colours
        ld a,(v_stage)
        rrca
        rrca
        ld l,a
        and 0x3F
        add a,S_PLACE >> 8
        ld h,a
        ld a,l
        and 0xC0
        add a,S_PLACE & 255                     ; not-address
        ld l,a
        jr nc,.p1
        inc h
.p1:    ld a,c
        and 0x3F
        add hl,a
        ld a,(hl)
        bit 7,c
        jr z,.p2
        or 8
.p2:    ld (d_pal),a
        ; the left end's place for sprites, 32 more than the screen's
        ld hl,(d_x)
        ld de,32
        add hl,de
        ld a,(d_right)
        or a
        jr z,.x1
        ld a,(d_w)
        ld e,a
        or a
        sbc hl,de
.x1:    bit 7,c
        jr z,.x2
        ld a,(d_w)                              ; mirrored: from the right end
        sub 16
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld a,(d_w)
        cp 16
        jr c,.x3
        ld d,0
.x3:    add hl,de
.x2:    ld (d_x),hl
        ld a,(d_feet)
        ld (d_y),a
.row:   ld a,(d_y)
        sub 16
        ld (d_y),a
        cp 224                                  ; below the view
        jr nc,.skip
        ld c,a
        add a,16
        ld b,a
        ld a,(d_ty)
        dec a
        cp b
        ret nc                                  ; above it, as all the rows that follow
        ld a,(d_crest)
        cp c
        jr c,.skip                              ; behind the hill
        jr z,.skip
        cp b
        ld a,0
        jr nc,.whole
        ld a,(d_crest)
        sub c                                   ; so many rows of it show
.whole: ld (d_part),a
        ld hl,(d_x)
        ld a,(d_cols)
        ld b,a
.col:   push bc
        push hl
        ld hl,(d_list)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (d_list),hl
        pop hl
        ld a,d
        or e
        jr z,.next                              ; nothing in it
        push hl
        ld bc,(d_lo)
        or a
        sbc hl,bc
        ld bc,(d_span)
        or a
        sbc hl,bc
        pop hl
        jr nc,.next
        push hl
        call tile
        pop hl
        jr c,.full
.next:  ld a,(d_pal)
        and 8
        jr nz,.back
        ld a,16
        add hl,a
        pop bc
        djnz .col
        jr .rown
.back:  ld bc,-16
        add hl,bc
        pop bc
        djnz .col
.rown:  ld hl,d_rows
        dec (hl)
        jr nz,.row
        ret
.full:  pop bc
        ld a,1
        ld (d_full),a
        ld hl,(d_drops)
        inc hl
        ld (d_drops),hl
        ret
.skip:  ld a,(d_cols)
        add a,a
        ld hl,(d_list)
        add hl,a
        ld (d_list),hl
        jr .rown

; DE = a tile, HL = its place: its pattern gets a slot if it has none, and a sprite shows it. C set: no room
tile:   push hl
        ld a,(d_part)
        or a
        jp nz,.cut
        ld hl,0xE000                            ; not-address: PG_MAP at slot 7
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr nz,.have
        push hl
        call slot
        pop hl
        jr c,.none
        ld (hl),a                               ; the tile is there now
        ld c,a
        push bc
        ld a,c
        add a,a
        ld l,a
        ld h,p_owner >> 8
        ld (hl),e
        inc l
        ld (hl),d
        ld a,e                                  ; and has to be loaded: its page, its place in it
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        add a,a
        add a,a
        or b
        add a,PG_TILE
        ld b,a
        ld a,e
        and 0x3F
        rrca
        ld d,a
        ld e,0
        jr nc,.ld
        ld e,0x80
.ld:    res 7,d
        ld a,d
        or 0x80                                 ; not-address: slot 4 when it is loaded
        ld d,a
        call load
        nextreg 0x54,PG_SIZE
        pop bc
        ld a,c
.have:  ld c,a
        ld l,a
        set 7,l
        ld h,p_stamp >> 8
        ld a,(d_stamp)
        ld (hl),a
.show:  ld hl,d_left
        ld a,(hl)
        or a
        jr z,.none
        dec (hl)
        pop de                                  ; its place
        ld hl,(d_attr)
        ld (hl),e
        inc hl
        ld a,(d_y)
        ld (hl),a
        inc hl
        ld a,(d_pal)
        or d
        ld (hl),a
        inc hl
        ld a,c
        srl a
        ld b,0x80
        jr nc,.n
        ld b,0xC0
.n:     or 0xC0
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld (d_attr),hl
        or a
        ret
.none:  pop hl
        scf
        ret
.cut:   ; a hill hides its lower rows: a pattern of its own
        ld a,(d_clips)
        cp 16
        jp nc,.nocut
        inc a
        ld (d_clips),a
        push de
        call slot
        pop de
        jr c,.none
        ld c,a
        push bc
        add a,a                                 ; it is nobody's
        ld l,a
        ld h,p_owner >> 8
        xor a
        ld (hl),a
        inc l
        ld (hl),a
        ld l,c
        set 7,l
        ld h,p_stamp >> 8
        ld a,(d_stamp)
        ld (hl),a
        ld a,e
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        add a,a
        add a,a
        or b
        add a,PG_TILE
        nextreg 0x57,a
        nextreg 0x54,PG_CLIP
        ld a,e
        and 0x3F
        rrca
        ld h,a
        ld l,0
        jr nc,.c1
        ld l,0x80
.c1:    ld a,h
        and 0x1F
        or 0xE0                                 ; not-address: slot 7
        ld h,a
        ld a,(v_pack)                           ; 2K a packet
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(d_clips)
        dec a
        rrca
        ld d,a
        ld e,0
        jr nc,.c2
        ld e,0x80
.c2:    ld a,d
        and 7
        or b
        or 0x80                                 ; not-address: slot 4
        ld d,a
        push de
        ld a,(d_part)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,0
        ldir
        ld b,a
        ld a,128
        sub b
        ld b,a
        xor a
.c3:    ld (de),a
        inc de
        djnz .c3
        nextreg 0x57,PG_MAP
        nextreg 0x54,PG_SIZE
        pop de
        pop bc
        ld b,PG_CLIP
        push bc
        call load
        nextreg 0x54,PG_SIZE
        pop bc
        jp .show
.nocut: pop hl
        or a
        ret

; a slot for a pattern: one that no view still to be seen uses, or else one that this view does not -> A, C set: none. DE kept.
; D_NOW: 1: nobody sees it, it can be loaded at once. D_SOON: 1: there may be more of these
slot:   push de
        ld a,(d_safe)
        ld e,a
        ld a,(d_stamp)
        ld d,a
        ld a,(d_soon)
        ld (d_now),a
        ld a,(d_next)
        add a,128
        ld l,a
        ld h,p_stamp >> 8
.a:     ld b,128
.s:     inc l
        set 7,l
        ld a,d
        sub (hl)                                ; so many views ago
        cp e
        jr nc,.good
        djnz .s
        xor a                                   ; none: an older one, but that has to wait until its last view has gone
        ld (d_now),a
        ld (d_soon),a                           ; the view's next one need not ask again
        dec e
        ld a,e
        ld (d_safe),a
        jr nz,.a
        inc a
        ld (d_safe),a
        pop de
        scf
        ret
.good:  pop de
        ld a,l
        and 0x7F
        ld (d_next),a
        ld c,a
        ld a,c
        add a,a
        ld l,a
        ld h,p_owner >> 8
        push de
        ld e,(hl)
        inc l
        ld d,(hl)
        ld hl,0xE000                            ; not-address: the tile that was there is there no longer
        add hl,de
        ld (hl),0xFF
        pop de
        ld a,c
        or a
        ret
; C = the slot, B the page, DE the address of a pattern to load. Slot 4 is lost
load:   ld a,(d_now)
        or a
        jr z,.wait
        ld a,b
        nextreg 0x54,a
        ld a,c
        rrca
        ld bc,0x303B
        out (c),a
        ex de,hl
        ld bc,0x005B
        call outs                               ; 128 bytes
        jp outs
.wait:  ld hl,(d_load)
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (d_load),hl
        ld hl,d_loads
        inc (hl)
        ld hl,(c_wait)
        inc hl
        ld (c_wait),hl
        ret
; 64 bytes from HL to port BC
outs:   DUP 64
        db 0xED,0x90                            ; not-address: OUTINB
        EDUP
        ret

; ---- the packet's header: the Copper's list. The scheduler gives it its frame
send:   ld a,(v_pack)
        ld d,a
        ld e,K_SIZE >> 8
        mul d,e
        ld a,e
        add a,(packets + K_LIST) >> 8
        ld h,a
        ld l,(packets + K_LIST) & 255           ; not-address
        ld de,(r_sp)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        push hl
        ld hl,(r_end)
        or a
        sbc hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        ret

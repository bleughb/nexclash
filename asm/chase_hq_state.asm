NEAR    EQU 24                                  ; not-address: so near before the camera at the least: 256ths of a segment
; ---- the numbers of an update, read where the game has them: S1; the update before becomes S0
d_state: ld hl,FAST_ALL - COPY
        call cap
        call mus_game
        ld a,(g_paint)
        or a
        jp z,pass                               ; the game's own picture: it comes when the original's would
.paint: call rest
        call game_slots
        ld a,(s_reset)
        or a
        jr nz,.new
        ; how many segments the lists move up
        ld a,(s0_p + 1)
        ld b,a
        ld a,(s1_p + 1)
        sub b
        jr z,.moved
        cp 13
        jr nc,.new
        ld l,a
        ld h,w_curve >> 8
        ld de,w_curve
        ld bc,W_LISTS
        ldir
.moved: ld hl,s1_p
        ld de,s0_p
        ld bc,S_LEN
        ldir
        ld hl,s1_hop
        ld de,s0_hop
        ld bc,6
        ldir
        call fx_same
        ld hl,(t_when)
        ld (t_when0),hl
        ld a,(s1_p + 1)                         ; the way since
        ld b,a
        ld a,(G_SEG)
        sub b
        cp 4
        jr nc,.new
        call read
        jr .on
.new:   call read0
        ld hl,s1_p
        ld de,s0_p
        ld bc,S_LEN
        ldir
        ld hl,s1_hop
        ld de,s0_hop
        ld bc,6
        ldir
        call fx_same
.on:    ld a,(G_STAGE)
        ld hl,s_stage
        cp (hl)
        jr nz,.stage
        ld a,(s_reset)
        or a
        jr z,.old
.stage: ld a,(G_STAGE)
        cp 6
        jr c,.st
        ld a,1
.st:    call stage
        ld a,1
        ld (z_all),a
        call game_slots
.old:   ld a,(f_fade)
        ld hl,s_fade
        cp (hl)
        call nz,fade_make
        call game_slots
        call due                                ; when the original will show this
        ld hl,COPY / 16
        add hl,de
        ld (t_when),hl
        call plan
        xor a
        ld (s_reset),a
        inc a
        ld (s_want),a
        jp game_slots

read0:  ld hl,0                                 ; no state before: the lists begin here
        ld (s1_turn),hl
        ld a,(G_TURN)
        ld (s_turn),a
        ld a,(G_SEG)
        ld (s0_p + 1),a
        ; and on
read:   ld hl,(G_FRAC)
        ld (s1_p),hl
        ld hl,(G_PLACE)
        ld (s1_x),hl
        ld hl,(G_SKYH)
        ld (s1_skyh),hl
        ; the sky turns in 20 steps of 4 dots, round and round
        ld a,(s_turn)
        ld b,a
        ld a,(G_TURN)
        ld (s_turn),a
        sub b
        jr nc,.t0
        add a,20
.t0:    cp 10
        jr c,.t1
        sub 20
.t1:    add a,a
        add a,a
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld hl,(s1_turn)
        add hl,de
        ld (s1_turn),hl
        ; the lists: 32 segments from here
        ld a,(s0_p + 1)
        ld b,a
        ld a,(G_SEG)
        ld l,a
        sub b
        ld c,a                                  ; their place
        ld h,G_RING >> 8
        ld de,w_curve
        ld b,5
.l:     push bc
        push de
        ld a,e
        add a,c
        ld e,a
        ld b,32
.l1:    ld a,(hl)
        inc l
        ld (de),a
        inc e
        djnz .l1
        pop de
        ld a,e
        add a,48
        ld e,a
        pop bc
        djnz .l
        ; a fork: two roads from the segment behind the row that the game has for it on, each with a bend of its own; which one is taken shows there
        push bc
        ld a,(G_FORK)
        or a
        ld (s1_fork),a
        jr z,.nofork
        ld a,(G_TAKEN)
        ld (s_side),a
        ld a,(G_FROW)
        or a
        jr z,.nofork
        ld b,a
        ld a,(G_SEG)
        add a,b
        ld c,a
        add a,0x40                              ; not-address: the kinds of its segments
        ld l,a
        ld h,G_RING >> 8
        bit 2,(hl)
        jr z,.f
        inc c
.f:     ld b,c
        ld c,0
        ld (s_fork),bc
.nofork: pop bc
        ; what lies on the road
        ld hl,w_obst
        ld de,w_obst + 1
        push bc
        ld bc,95
        ld (hl),0
        ldir
        pop bc
        ld a,(0xA9DF)
        or a
        jr z,.cars
        ld a,c
        add a,(w_obst + 19) & 255               ; not-address
        ld e,a
        ld d,w_obst >> 8
        nextreg 0x54,10                         ; the game's 0x5D0C, that lies under this code
        ld hl,(0x9D0C)                          ; not-address: slot 4
        ld (s_stone),hl
        ld hl,(0x9D0E)                          ; not-address
        ld (s_speck),hl
        nextreg 0x54,4
        ld hl,0xED28
        ld b,20
.o:     ld a,(hl)
        inc hl
        or a
        jr z,.o1
        push hl
        ld hl,(s_stone)
        dec a
        jr z,.o2
        ld hl,(s_speck)
.o2:    call thing
        pop hl
        ld (de),a
        ld a,(hl)
        set 0,h
        push de
        ld c,a
        ld a,e
        add a,48
        ld e,a
        ld a,c
        ld (de),a
        pop de
.o1:    inc hl
        inc hl
        inc hl
        dec e
        djnz .o
.cars:  ; the cars, each by its place on the road
        ld ix,G_CARS
        ld de,s1_cars
        ld b,6
.c:     push bc
        ld a,(ix+0)
        rlca
        jr nc,.none
        ld a,(ix+1)
        cp 20
        jr nc,.none
        ld a,(ix+15)                            ; the car they are after counts its way in two bytes
        inc a
        jr nz,.see
        or (ix+17)
        jr nz,.none
.see:   ld a,(ix+1)
        ld hl,(s1_p)
        add a,h
        ld h,a
        xor a
        sub (ix+4)
        ld l,a
        jr z,.c1
        dec h
.c1:    ld a,(ix+1)                             ; in the first row the game shows a car wherever it is: beside the player's, too
        dec a
        jr nz,.c3
        push de
        ld de,(s1_p)
        push hl
        or a
        sbc hl,de
        ld bc,-NEAR
        add hl,bc
        bit 7,h
        pop hl
        jr z,.c4
        ld hl,NEAR
        add hl,de
.c4:    pop de
.c3:    ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        inc e
        ld a,(ix+5)
        ld (de),a
        inc e
        ld l,(ix+9)
        ld h,(ix+10)
        call thing
        bit 0,(ix+19)
        jr z,.c2
        set 7,a
.c2:    ld (de),a
        inc e
        jr .cn
.none:  xor a
        inc e
        inc e
        inc e
        ld (de),a
        inc e
.cn:    pop bc
        push bc
        push de
        ld a,6
        sub b
        add a,s1_hop & 255                      ; not-address
        ld e,a
        ld d,s1_hop >> 8
        ld a,(ix+16)
        ld (de),a
        pop de
        ld bc,20
        add ix,bc
        pop bc
        dec b
        jp nz,.c
        ld a,(G_TURBOS)                         ; the turbos, and their wheels, that turn while one burns
        ld (s1_turbo),a
        ld a,(G_BURN)
        or a
        ld a,0
        jr z,.wh
        ld a,(s_wheel)
        inc a
        cp 3
        jr c,.wh
        xor a
.wh:    ld (s_wheel),a
        ; the player's car
        ld a,(G_JUMP)
        ld b,a
        ld a,(G_BOUNCE)
        add a,b
        ld (s1_up),a
        ld a,(G_STEER)                          ; 0 to 2, and to which side: the picture turns by one step an update
        cp 2
        jr c,.a1
        ld a,2
.a1:    add a,a
        ld b,a
        ld a,(G_SIDE)
        and 1
        ld a,b
        jr nz,.a2
        neg
.a2:    ld b,a                                  ; -4 to 4
        ld a,(s_angle)
        cp b
        jr z,.a4
        sub b
        jp p,.a3
        ld a,(s_angle)
        inc a
        jr .a4
.a3:    ld a,(s_angle)
        dec a
.a4:    ld (s_angle),a
        ld c,0
        or a
        jp p,.a5
        ld c,0x80
        neg
.a5:    ld b,a
        ld a,4
        sub b
        or c
        ld c,a                                  ; the picture's column
        ld a,(0xA23E)
        dec a
        ld a,0
        jr nz,.b1
        ld a,(0xA236)
        and 1
        jr z,.b1
        ld a,3
.b1:    ld b,a
        ld a,(G_PITCH)
        add a,b
        cp 9
        jr c,.b2
        sub 9
.b2:    ld b,5                                  ; 0, 3, 6: the second, third, first row of pictures
        cp 3
        jr c,.b3
        ld b,10
        cp 6
        jr c,.b3
        ld b,0
.b3:    ld a,c
        add a,b
        ld (s1_look),a
        jp fx_read

; HL = a table of pictures in the game -> A = the thing, 0: none. BC, DE, IX kept
thing:  push bc
        push de
        ex de,hl
        ld a,(G_STAGE)
        nextreg 0x54,PG_SIZE
        dec a
        ld l,a
        ld h,32
        push de
        ex de,hl
        mul d,e
        ld hl,S_CARS
        add hl,de
        pop de
        ld b,8
.t:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        inc hl
        ld a,(hl)
        jr .end
.n:     inc hl
        inc hl
        inc hl
        djnz .t
        xor a
.end:   nextreg 0x54,4
        pop de
        pop bc
        ret

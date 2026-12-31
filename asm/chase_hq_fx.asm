; ---- what the game shows besides the road and the cars: the light on the roof and the hand that puts it there, smoke, bursts, bits that fly, the wanted
; car's flames and its arrow, the damage, the turning's arrow, texts, the faces at an arrest, the helicopter, the fields' pattern at a stage's two ends

; ---- read with the state: the game's memory lies at slots 4 to 7
fx_read: ld a,(G_JUMP)
        ld (s1_low),a
        ld b,0                                  ; which way the wheel is turned: 0 straight on, 1 left, 2 right
        ld a,(G_STEER)
        cp 2
        jr c,.t
        inc b
        ld a,(G_SIDE)
        and 1
        jr z,.t
        inc b
.t:     ld a,(G_TICK)
        ld (f_tick),a
        ld a,(G_ROT)
        ld (f_rot),a
        ld a,(G_LIGHT)
        or a
        jr z,.l
        ld a,(f_tick)
        and 1
        inc a
.l:     ld (f_light),a                          ; 1 dark, 2 it shines
        ld a,(G_ARM)
        or a
        jr z,.a
        dec a
        jr nz,.a1
        ld a,(G_ARMN)
        and 7
        inc a
        jr .a
.a1:    ld a,b
        cp 1
        ld a,8
        jr c,.a
        inc a
.a:     ld (f_arm),a
        ld a,(G_BURST)
        and 3
        jr z,.b
        ld c,a
        add a,a
        add a,c
        sub 2
        add a,b
.b:     ld (f_burst),a                          ; 1 to 9
        ld a,(G_AIR)                            ; no smoke from wheels that are in the air
        or a
        ld a,0
        jr nz,.s
        ld a,(G_SLIDE)
        or a
        ld a,(f_rot)
        jr nz,.s1
        ld hl,(G_SLIDE + 1)
        ld a,h
        or l
        jr nz,.s0
        ld a,(G_DIRT)
        cp 2
        ld a,0
        jr nz,.s
.s0:    ld a,(f_tick)
.s1:    and 3
        inc a
.s:     ld (f_smoke),a
        ld a,(G_HUNT)
        or a
        jr z,.g
        ld a,(G_OVER)
        cp 3
        ld a,0
        jr nc,.g
        ld a,(G_DAMAGE)
        inc a
        cp 22
        jr c,.g
        ld a,22
.g:     ld (f_bar),a
        ld a,(0x8FA4)
        or a
        ld a,0
        jr nz,.w
        ld a,(G_ARROW)
.w:     ld (f_arrow),a
        ld a,(G_HELI)
        ld (s1_heli),a
        ld hl,(0xAA95)
        ld (s1_hx),hl
        ld a,(0xAA5B)
        ld (s1_hh),a
        ; the wanted car
        ld a,(G_LEVEL)
        ld (f_level),a
        ld ix,G_CARS
        ld de,20
        ld bc,0x0600
.c:     bit 7,(ix+0)
        jr z,.c1
        ld a,(ix+15)
        inc a
        jr nz,.c1
        ld a,(ix+1)
        ld (f_row),a
        ld a,c
        jr .c2
.c1:    add ix,de
        inc c
        djnz .c
        ld a,255
.c2:    ld (f_target),a
        ld a,(0xCE19)
        ld (f_dust),a
        ld a,(0xCE0C)
        ld (f_dust + 1),a
        ld a,(0xCE26)
        ld (f_dust + 2),a
        ; bits that fly: three ways of nine steps
        ld a,255
        ld (s1_bits),a
        ld (s1_bits + 3),a
        ld (s1_bits + 6),a
        ld a,(f_bits)                           ; the step before; at 0 there was none
        ld c,a
        ld a,(0xB54A)
        ld (f_bits),a
        inc c
        dec c
        jr z,.d9
        cp 9
        jr c,.d
        ld a,c                                  ; others have begun since these were drawn
        dec a
.d:     add a,a
        inc a
        ld c,a
        ld hl,(0xB55C)
        ld de,s1_bits
        ld b,3
.d1:    push bc
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(hl)
        and 3
        ld (de),a
        inc e
        ld b,0
        add hl,bc
        inc hl
        ld a,(hl)                               ; x
        ld (de),a
        inc e
        dec hl
        ld a,(hl)                               ; the row
        ld (de),a
        inc e
        pop hl
        inc hl
        inc hl
        pop bc
        djnz .d1
.d9:    ; how dense the pattern is that lies on the view: it is painted as darkness
        ld a,(G_TEXT)
        ld hl,f_text
        ld b,(hl)
        ld (hl),a
        ld c,0                                  ; (3: the texts go, the view stays as light as it is)
        cp 4
        jr z,.p
        ld a,b                                  ; (the last time it has a 0 there)
        cp 4
        jr nz,.p9
.p:     ld hl,(0x8DBB)
        ld b,8
.p1:    ld a,(hl)
        inc hl
.p2:    or a
        jr z,.p3
        add a,a
        jr nc,.p2
        inc c
        jr .p2
.p3:    djnz .p1
.p9:    ld a,c
        add a,4
        rrca
        rrca
        rrca
        and 15
        ld (f_fade),a
        ; ---- the texts: their letters, two in a pattern
        ld a,(t_used)
        cp 120 - NTEXT
        call nc,text_new                        ; the patterns begin again, before they can run out
        xor a
        ld (t_n),a
        ld de,w_text
        ld a,(g_door)                           ; the drive on the title: the line that comes and goes there
        cp 19
        jr nz,.list
        ld a,(0x824C)
        rlca
        jr nc,.list
        ld hl,0x8296 - 1                        ; (a list's lines have a count before them)
        ld a,(0x8001)
        or a
        jr z,.demo
        ld hl,0x8285 - 1
.demo:  ld b,1
        ld a,4
        call .put
.list:  ld a,(f_text)
        dec a
        cp 2
        ret nc
        ld a,(0x8E46)
        dec a
        ret z
        cp 8
        ret nc
        ld b,a
        ld hl,(0x8E43)
        ld a,4
        bit 7,h
        jr nz,.put
        ld a,10                                 ; below 0x8000: under this code
        bit 5,h
        jr z,.x0
        inc a
.x0:    set 7,h
        res 6,h
        res 5,h
        ; B lines from HL on, with page A at slot 4
.put:   ld (t_page),a
        nextreg 0x54,a
.x:     ld a,(hl)
        or a
        jr z,.x9
        push bc
        inc hl
        ld a,(hl)                               ; 2 one row of letters, 3 twice as high
        cp 3
        ld a,0
        jr nz,.x2
        ld a,41
.x2:    ld (t_font),a
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld c,a
        and 31
        rlca
        rlca
        rlca
        ld (t_x),a
        ld a,c
        rrca
        and 0x70
        ld c,a
        ld a,(hl)
        and 15
        add a,c
        add a,96
        ld (t_y),a
        inc hl
        inc hl
        inc hl
        ld a,255
        ld (t_left),a
.y:     ld a,(hl)
        inc hl
        ld c,a
        and 127
        call .glyph
        jr nc,.gap
        ld b,a
        ld a,(t_font)
        add a,b
        ld b,a
        ld a,(t_left)
        inc a
        jr z,.first
        dec a
        call text_pair
        jr .y1
.first: ld a,b
        ld (t_left),a
        jr .y1
.gap:   call text_one
.y1:    ld a,(t_x)
        add a,8
        ld (t_x),a
        bit 7,c
        jr z,.y
        call text_one
        pop bc
        djnz .x
.x9:    nextreg 0x54,4
        ret
.glyph: sub 'A'                                 ; a letter -> its number, C set
        cp 26
        jr nc,.i1
        add a,15
        scf
        ret
.i1:    add a,'A' - '0'
        cp 10
        jr nc,.i2
        add a,5
        scf
        ret
.i2:    add a,'0'
        ld b,0
        cp '!'
        jr z,.i3
        inc b
        cp '('
        jr z,.i3
        inc b
        cp ')'
        jr z,.i3
        inc b
        cp ','
        jr z,.i3
        inc b
        cp '.'
        jr z,.i3
        or a
        ret
.i3:    ld a,b
        scf
        ret

; the letter that has none beside it, if there is one
text_one: ld a,(t_left)
        cp 255
        ret z
        ld b,255
; letters A and B (255: none), 8 dots left of T_X -> 4 bytes at DE. HL, C and the page at slot 4 kept, slots 5 to 7 are the game's again
text_pair: push hl
        push bc
        push de
        ld c,a
        ld a,255
        ld (t_left),a
        ld a,(t_n)
        cp NTEXT
        jp nc,.end
        inc a
        ld (t_n),a
        nextreg 0x57,PG_TEXT + 1                ; which pairs there are: three tables of 256
        ld d,c
        ld e,37
        mul d,e
        ld a,e
        add a,b
        ld l,a
.s:     ld h,TEXTKEYS >> 8
        ld a,(hl)
        cp 255
        jr z,.new
        cp c
        jr nz,.n
        inc h
        ld a,(hl)
        inc h
        cp b
        ld a,(hl)
        jr z,.have
.n:     inc l
        jr .s
.new:   ld (hl),c
        inc h
        ld (hl),b
        inc h
        ld a,(t_used)
        ld (hl),a
        inc a
        ld (t_used),a
        dec a
        push af
        call .make
        pop af
.have:  pop de                                  ; A = its number
        ld c,a
        ld a,(t_x)
        sub 8
        ld (de),a
        inc de
        ld a,(t_y)
        ld (de),a
        inc de
        ld a,c
        or TEXT0 & 255                          ; not-address
        ld (de),a
        inc de
        ld a,TEXT0 >> 8
        ld (de),a
        inc de
        push de
.end:   nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        pop de
        pop bc
        pop hl
        ret
.make:  call .at                                ; the pattern A of C and B
        push hl
        ld a,c
        call .letter
        pop de
        push de
        push bc
        ld bc,128
        ldir
        pop bc
        pop de
        ld a,b
        inc a
        ret z
        dec a
        call .letter
        ld a,16
.row:   push af
        DUP 4
        inc de
        EDUP
        ld b,4
.b:     push bc
        ld c,(hl)                               ; of two dots the one that is no outline
        inc hl
        ld a,(de)
        ld b,a
        ld a,c
        and 0xF0
        ld ixl,a
        ld a,b
        and 0xF0
        cp ixl
        jr nc,.h
        ld a,ixl
.h:     ld ixl,a
        ld a,c
        and 15
        ld c,a
        ld a,b
        and 15
        cp c
        jr nc,.l
        ld a,c
.l:     or ixl
        ld (de),a
        inc de
        pop bc
        djnz .b
        DUP 4
        inc hl
        EDUP
        pop af
        dec a
        jr nz,.row
        ret
.at:    ld l,a                                  ; number A -> its page at slot 7, HL = its place
        rlca
        rlca
        and 1
        add a,PG_TEXT
        nextreg 0x57,a
        ld a,l
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or 0xE0                                 ; not-address
        ld h,a
        ret
.letter: push bc                                ; letter A -> HL = its pattern, at slots 5 and 6
        push de
        nextreg 0x55,PG_SIZE
        ld hl,(S_FONT + 0x2000)                 ; the first one's number
        add hl,a
        ld a,l
        ld b,2
        rlca
        rlca
        and 3
        ld c,a
        ld a,h
        add a,a
        add a,a
        or c
        add a,PG_TILE
        nextreg 0x56,a
        ld a,l
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or 0xC0                                 ; not-address
        ld h,a
        pop de
        pop bc
        ret
; no pairs yet. Slots 5 to 7 come back as the game's
text_new: nextreg 0x57,PG_TEXT + 1
        ld hl,TEXTKEYS
        ld de,TEXTKEYS + 1
        ld bc,255
        ld (hl),c
        ldir
        nextreg 0x57,PG_MAP
        ld hl,0xE000 + TEXT0                    ; not-address: and no pattern shows one
        ld b,128
.m:     ld (hl),255
        inc l
        djnz .m
        nextreg 0x57,1
        xor a
        ld (t_used),a
        ret

; S1's become S0's
fx_same: ld hl,s1_low
        ld de,s0_low
        ld bc,FX_LEN
        ldir
        ret

; ---- the colours, darker by F_FADE eighths but the panel's -> PG_PAL's second half
fade_make: ld a,(f_fade)
        ld (s_fade),a
        nextreg 0x54,PG_PAL
        ld b,a
        ld a,8
        sub b
        ld e,a
        ld hl,w_fade
        ld bc,0x0804
.t:     ld a,c
        rrca
        rrca
        rrca
        and 31
        ld (hl),a
        inc hl
        ld a,c
        add a,e
        ld c,a
        djnz .t
        ld a,(v_stage)
        add a,a
        add a,a
        or 0x80                                 ; not-address: slot 4
        ld h,a
        ld l,0
        ld de,FADED
.c:     ld a,d
        cp FADED >> 8
        jr nz,.f
        bit 7,e
        jr z,.f
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        ld (de),a
        jr .n
.f:     ld b,w_fade >> 8
        ld a,(hl)
        rlca
        rlca
        rlca
        and 7
        add a,w_fade & 255                      ; not-address
        ld c,a
        ld a,(bc)
        rrca
        rrca
        rrca
        ld ixl,a
        ld a,(hl)
        rrca
        rrca
        and 7
        add a,w_fade & 255                      ; not-address
        ld c,a
        ld a,(bc)
        rlca
        rlca
        or ixl
        ld ixl,a
        ld a,(hl)
        inc hl
        and 3
        ld c,a
        ld a,(hl)
        rrca                                    ; its last bit
        ld a,c
        rla
        add a,w_fade & 255                      ; not-address
        ld c,a
        ld a,(bc)
        rrca
        jr nc,.f1
        and 3
        or ixl
        ld (de),a
        inc de
        ld a,1
        jr .f2
.f1:    and 3
        or ixl
        ld (de),a
        inc de
        xor a
.f2:    ld (de),a
.n:     inc hl
        inc de
        ld a,d
        cp (FADED >> 8) + 4
        jr nz,.c
        ld a,1
        ld (s_dirty),a
        ret
; and from there to the palettes. Slot 4 is lost
fade_put: xor a
        ld (s_dirty),a
        nextreg 0x54,PG_PAL
        ld bc,0x243B
        ld a,0x44
        out (c),a
        inc b
        ld hl,FADED
        nextreg 0x43,0x10                       ; Layer 2's
        call .set
        nextreg 0x43,0x20                       ; the sprites'
        call .set
        nextreg 0x43,0
        ret
.set:   nextreg 0x40,0
        ld a,8
.s:     call outs
        dec a
        jr nz,.s
        ret

; ---- before the player's car is drawn, the first is on top: what lies over it. Slots 4 to 7 as THINGS has them
fx_top: ld a,(s0_low)
        ld l,a
        ld h,0
        ld a,(s1_low)
        ld e,a
        ld d,h
        call lerp
        ld a,l
        ld (v_low),a
        ; ---- texts
        ld a,(t_n)
        or a
        jr z,.faces
        ld b,a
        ld a,N_LETTERS
        call colours
        xor a
        ld (d_part),a
        ld hl,w_text
.tx:    push bc
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (d_y),a
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld l,e
        ld h,0
        ld de,32 - 1                            ; its outline
        add hl,de
        ld d,b
        ld e,c
        call tile
        pop hl
        pop bc
        djnz .tx
.faces: ld a,(f_text)
        dec a
        jr nz,.bar
        ld a,64 + 80 + 32
        ld (d_feet),a
        ld a,(v_stage)
        add a,N_WANTED
        ld b,a
        ld hl,40
        xor a
        call at
        ld b,N_OFFICER
        ld hl,160
        ld a,1
        call at
        ld b,N_OFFICER
        ld hl,200
        xor a
        call at
.bar:   ld a,(f_bar)
        sub 1
        jr c,.arrow
        ld b,a
        ld a,64 + 89 + 32
        ld (d_feet),a
        ld a,b
        ld b,N_BAR
        ld hl,16 - 1
        call at
.arrow: ld a,(f_arrow)
        or a
        jr z,.smoke
        dec a
        ld hl,0x78                              ; to the left: from 113 of the view
        ld b,N_TURN
        jr z,.ar1
        ld l,0x71                               ; to the right: from 105
        ld b,N_TURN + 128
.ar1:   ld a,64 + 0x31 + 32
        ld (d_feet),a
        xor a
        call at
.smoke: ld a,(f_smoke)
        or a
        jr z,.roof
        ld a,(v_low)
        ld b,a
        ld a,64 + 0x77 + 32
        sub b
        ld (d_feet),a
        ld a,(f_smoke)
        dec a
        push af
        ld b,N_SMOKE
        ld hl,136
        call at
        pop af
        ld b,N_SMOKE + 128
        ld hl,112
        ld c,1
        call at.right
        ; ---- the light on the roof, where this picture of the car has it
.roof:  ld a,(s1_look)
        ld c,a
        and 15
        bit 7,c
        jr z,.r1
        add a,15
.r1:    add a,a
        ld hl,S_ROOF
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(S_CAR)
        ld a,l
        add a,e
        ld (x_x),a
        ld a,(v_up)
        add a,d
        ld d,a
        ld a,h
        sub d
        ld (x_feet),a
        ld a,(f_light)
        or a
        ret z
        dec a
        jr z,.li1
        ld a,(x_feet)
        add a,4
        ld (d_feet),a
        ld a,(x_x)
        sub 4
        ld l,a
        ld h,0
        ld b,N_SPARK
        xor a
        call at
.li1:   ld a,(x_feet)
        ld (d_feet),a
        ld a,(x_x)
        ld l,a
        ld h,0
        ld b,N_BEACON
        xor a
        jp at

; ---- after it: what it hides
fx_under:
        ld a,(f_arm)
        or a
        jr z,.burst
        dec a
        add a,a                                 ; the hand's picture and where; the light in it, 8 dots on and so much lower, 128: none
        ld hl,arms
        add hl,a
        ld a,(hl)
        inc hl
        push hl
        ld c,a
        and 3
        ld b,a
        ld a,c
        and 0xF8                                ; its place, in steps of 8
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld a,(x_x)
        ld l,a
        ld h,0
        add hl,de
        ld a,(x_feet)
        add a,7
        ld (d_feet),a
        ld a,b
        ld b,N_ARM
        bit 2,c
        jr z,.un
        ld b,N_ARM + 128                        ; at the arrest: out of the other window
.un:    call at
        pop hl
        ld a,(hl)
        cp 128
        jr z,.burst
        ld b,a
        ld a,(x_feet)
        add a,b
        ld (d_feet),a
        ld a,(x_x)
        add a,8
        ld l,a
        ld h,0
        ld b,N_BEACON
        xor a
        call at
        ; ---- a burst where the car has hit something
.burst: ld a,(f_burst)
        or a
        jr z,.bits
        dec a
        add a,a
        ld hl,bursts
        add hl,a
        ld a,(hl)
        inc hl
        ld l,(hl)
        ld h,0
        ld b,a
        ld a,(v_up)
        ld c,a
        ld a,b
        sub c
        ld (d_feet),a
        ld a,(f_rot)
        rrca
        and 0x80
        or N_BURST
        ld b,a
        xor a
        call at
.bits:  ld ix,s0_bits
        ld b,3
.bi:    push bc
        ld a,(ix+FX_LEN)
        inc a
        jr z,.bi9
        ld e,(ix+FX_LEN + 1)
        ld d,0
        ld h,d
        ld l,(ix+1)
        ld a,(ix+0)                             ; it was there before?
        inc a
        jr nz,.bi1
        ld l,e
.bi1:   call lerp
        push hl
        ld e,(ix+FX_LEN + 2)
        ld d,0
        ld h,d
        ld l,(ix+2)
        ld a,(ix+0)
        inc a
        jr nz,.bi2
        ld l,e
.bi2:   call lerp
        ld a,l
        add a,97
        pop hl
        jr c,.bi9
        ld (d_feet),a
        ld a,(ix+FX_LEN)
        ld b,N_SHARD
        push ix
        call at
        pop ix
.bi9:   ld bc,3
        add ix,bc
        pop bc
        djnz .bi
        ret
; picture A of thing B (+ 128 mirrored) with its left end at HL, in full view. IX is lost
at:     ld c,0
.right: ld (d_x),hl
        ld l,a
        ld a,c
        ld (d_right),a
        ld a,255
        ld (d_crest),a
        ld a,l
        call draw.size
        xor a
        ld (d_right),a
        ret
; thing A: its set of colours, for tiles drawn by themselves
colours: ld e,a
        ld a,(v_stage)
        ld d,64
        ld l,e
        ld e,a
        mul d,e
        ld a,l
        ld hl,S_PLACE
        add hl,de
        add hl,a
        ld a,(hl)
        ld (d_pal),a
        ret

; ---- before the car they are after is drawn: its arrow, flames, dust. B = its size, D_X, D_FEET, D_CREST; all kept
fx_target: push bc
        ld a,b
        ld (x_b),a
        ld d,a
        ld e,27
        mul d,e
        ld b,5
        bsrl de,b
        ld a,e
        ld (x_k),a                              ; 64 at full size
        ld hl,(d_x)
        ld (x_x),hl
        ld a,(d_feet)
        ld (x_feet),a
        ld a,(d_crest)
        ld (x_crest),a
        ld a,(d_type)
        ld b,a
        ld a,(x_b)
        ld c,a
        ld a,b
        ld b,c
        call measure
        ld a,e
        ld (x_w),a
        ld a,(f_level)
        cp 5
        jr nc,.flames
        ld a,(f_row)                            ; not from afar
        dec a
        cp 8
        jr nc,.flames
        ld a,-36
        call scaled
        ld hl,x_feet
        add a,(hl)
        ld (d_feet),a
        ld a,48
        call scaled
        ld hl,(x_x)
        add hl,a
        ld b,N_HERE
        xor a
        call at
.flames: ld a,(f_level)
        cp 4
        jr c,.dust
        sub 4
        ld hl,fires
        add hl,a
        ld d,(hl)
        ld a,(x_b)
        ld e,a
        mul d,e
        ld b,d                                  ; so large
        ld a,(f_tick)
        and 1
        add a,N_FLAME
        push af
        push bc
        call measure
        ld a,(x_w)
        sub e
        sra a
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld hl,(x_x)
        add hl,de
        ld (d_x),hl
        ld a,-18
        call scaled
        ld hl,x_feet
        add a,(hl)
        ld (d_feet),a
        ld a,(x_crest)
        ld (d_crest),a
        pop bc
        pop af
        call draw
        jr .end
.dust:  or a
        jr z,.end
        ld b,a
        ld hl,f_dust
        ld de,puffs
.d:     push bc
        ld c,(hl)                               ; how far it has risen
        inc hl
        push hl
        ld a,(de)
        inc de
        push af
        ld a,(de)
        inc de
        push de
        call scaled
        ld hl,x_feet
        add a,(hl)
        sub c
        ld (d_feet),a
        pop de
        pop af
        push de
        call scaled
        ld hl,(x_x)
        add hl,a
        ld (d_x),hl
        ld a,(x_crest)
        ld (d_crest),a
        ld a,(x_b)                              ; and shrunk: by eighths
        ld d,a
        ld a,8
        sub c
        and 7
        ld e,a
        mul d,e
        ld b,3
        bsrl de,b
        ld b,e
        ld a,N_DUST
        call draw
        pop de
        pop hl
        pop bc
        djnz .d
.end:   ld hl,(x_x)
        ld (d_x),hl
        ld a,(x_feet)
        ld (d_feet),a
        ld a,(x_crest)
        ld (d_crest),a
        xor a
        ld (d_right),a
        pop bc
        ret
; A dots at full size, with their sign -> A, BC, DE kept but for D, E
scaled: push bc
        ld b,a
        or a
        jp p,.p
        neg
.p:     ld d,a
        ld a,(x_k)
        ld e,a
        mul d,e
        add de,de
        add de,de
        ld a,d
        bit 7,b
        pop bc
        ret z
        neg
        ret
; A = thing, B = the size of its row -> E its width, D its height
measure: and 0x7F
        ld l,a
        ld h,S_DIR >> 11
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,b
        cp 97
        jr c,.l
        ld a,96
.l:     add hl,a
        ld a,(hl)
        add a,a
        add a,a
        ex de,hl
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ret

; ---- the helicopter and its shadow, three segments ahead: C = the part of the way to the next row
fx_heli: call car.stand
        ld a,(s1_hx)
        ld e,a
        ld a,(s1_hx + 1)
        ld d,a
        ld hl,(s0_hx)
        ld a,(s0_heli)
        or a
        jr nz,.h1
        ld h,d
        ld l,e
.h1:    call lerp
        push hl
        ld de,-8
        add hl,de
        ld (d_x),hl
        xor a
        ld (d_right),a
        ld hl,(s1_hh)
        ld h,0
        ld a,(s0_heli)
        or a
        jr z,.h2
        ex de,hl
        ld a,(s0_hh)
        ld l,a
        ld h,0
        call lerp
.h2:    ld a,224
        sub l
        ld e,a
        pop hl
        push de
        ld de,-16
        add hl,de
        push hl
        ld a,(f_rot)
        and 1
        ld b,N_HSHADE
        call draw.size
        pop hl
        pop de
        ld a,e
        ld (d_feet),a
        ld a,(f_rot)
        and 1
        ld b,N_HELI
        jp at

bursts: db 218 - 20,0x80, 218 - 16,0x88, 218 - 18,0x78          ; not-address: the row below, the left end
        db 218 - 20,0x60, 218 - 18,0x68, 218 - 16,0x58
        db 218 - 20,0x70, 218 - 18,0x78, 218 - 18,0x68
arms:   db 0,2, 0,2, 1,-1, 1,-1, 8 + 2,128, 1,128, 0,128, 256 - 24 + 4 + 1,128, 256 - 24 + 4 + 1,128     ; not-address
fires:  db 150,205,255
puffs:  db 16,-12, 0,0, 32,-8

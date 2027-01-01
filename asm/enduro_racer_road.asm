; Enduro Racer: the road of an update, from the game's list, one distance a row, into 80 records (INCLUDEd by enduro_racer_painted.asm, and by
; enduro_racer_move.asm with MOVE).
; A record: +0 bit 0 the dark band, bit 6 no road here, bit 7 (this routine's own) not known yet; +1 how wide the kerbs are; +R_L where the left kerb
; begins, +R_R the right one, signed words.
; With MOVE two pictures' records lie in one another, 12 bytes for both, and +0 is how far the road has come there, twice (its bit 3 the band), +1 the
; width, 0x80 no road, 0 not known yet
    IFDEF MOVE
R_L     EQU 4
R_R     EQU 8
R_NO    EQU 1                                   ; the byte and, from bit 6 on, the bit that says there is no road
        MACRO ROADS_HL
        ld hl,(r_base)
        ENDM
        MACRO ROADS_IY
        ld iy,(r_base)
        ENDM
        MACRO BAND                              ; A how far it has come -> +0
        add a,a
        ENDM
        MACRO UNKNOWN off                       ; NZ: not known yet. A lost
        ld a,(iy+1+off)
        sub 1
        sbc a,a
        ENDM
    ELSE
R_L     EQU 2
R_R     EQU 4
R_NO    EQU 0
        MACRO ROADS_HL
        ld hl,roads
        ENDM
        MACRO ROADS_IY
        ld iy,roads
        ENDM
        MACRO BAND
        rrca
        rrca
        and 1
        ENDM
        MACRO UNKNOWN off
        bit 7,(iy+0+off)
        ENDM
    ENDIF
road:
    IFDEF MOVE
        ld hl,(r_base)                          ; not known yet
        inc hl
        ld de,ROAD
        ld b,80
.c:     ld (hl),0
    ELSE
        ld hl,roads                             ; not known yet
        ld de,ROAD
        ld b,80
.c:     ld (hl),0x80
    ENDIF
        add hl,de
        djnz .c
        xor a
        ld (r_got),a
        ld a,(SITE_LOCAL_ROAD_SCROLL)
        cpl
        ld (r_ph),a
        ld a,(SITE_LOCAL_ROAD_FIRST)
        cp 80
        jp nc,.ends
        ld (r_n),a
        ld ix,SITE_LOCAL_ROAD_LIST
        ld d,a
        ld e,ROAD
        mul d,e
        ROADS_HL
        add hl,de
        push hl
        pop iy
.dist:  ld a,(r_n)
        cp 80
        jp nc,.ends
        ld a,(ix+0)
        ld (r_d),a
        cp 0xFF
        jp z,.ends
        ld b,1                                  ; so many rows of it
.run:   ld a,(ix+1)
        inc ix
        ld hl,r_d
        cp (hl)
        jr nz,.len
        inc b
        ld a,b
        cp 80
        jr c,.run
.len:   ld a,b
        ld (r_l),a
        ld a,(hl)
        cp 0xFE
        jp z,.none
        call middle
        jp c,.none
        ld (r_c),hl
        ld a,(r_got)                            ; the first and the last distance, for what is above and below
        or a
        ld a,(r_d)
        jr nz,.dl
        ld (r_d1),a
        ld (r_got),a                            ; not 0: a distance is 1 or more where a road is first seen
.dl:    ld (r_dl),a
        call half
        push hl
        ld bc,(r_c)
        add hl,bc
        ld (r_r),hl
        pop de
        ld h,b
        ld l,c
        or a
        sbc hl,de
        ld (r_lx),hl
        ld a,(r_d)                              ; the kerb by the scale, the band by how far the player has come
        ld l,a
        ld h,high SITE_LOCAL_ROAD_SCALE
        ld a,(hl)
        srl a
        cp 0x70
        jr c,.w
        ld a,0x70
.w:     rrca
        rrca
        rrca
        and 0x0F
        inc a
        ld (r_k),a
        ld a,(r_d)
        ld hl,r_ph
        add a,(hl)
        cpl
        BAND
        ld (r_b),a
        ld hl,0
        ld (r_sl),hl
        ld (r_sr),hl
        ld a,(r_l)
        dec a
        jr z,.rows
        ld a,(ix+0)                             ; to the next distance's place, a row at a time
        cp 0xFF
        jr nz,.d2
        xor a
.d2:    ld (r_d2),a
        call middle
        jr c,.rows
        push hl
        ld a,(r_d2)
        call half
        ex de,hl
        pop hl
        push hl
        or a
        sbc hl,de
        ld bc,(r_lx)
        or a
        sbc hl,bc
        push de
        call step
        ld (r_sl),hl
        pop de
        pop hl
        add hl,de
        ld bc,(r_r)
        or a
        sbc hl,bc
        call step
        ld (r_sr),hl
.rows:  xor a
        ld (r_fl),a
        ld (r_fr),a
        ld a,(r_l)
        ld b,a
.row:   ld a,(r_b)
        ld (iy+0),a
        ld a,(r_k)
        ld (iy+1),a
        ld hl,(r_lx)
        ld (iy+R_L),l
        ld (iy+R_L+1),h
        ex de,hl
        ld hl,(r_sl)
        ld a,(r_fl)
        add a,l
        ld (r_fl),a                             ; the carry stays through all of this
        ld l,h
        ld h,0
        bit 7,l
        jr z,.p1
        dec h
.p1:    adc hl,de
        ld (r_lx),hl
        ld hl,(r_r)
        ld (iy+R_R),l
        ld (iy+R_R+1),h
        ex de,hl
        ld hl,(r_sr)
        ld a,(r_fr)
        add a,l
        ld (r_fr),a                             ; the carry stays through all of this
        ld l,h
        ld h,0
        bit 7,l
        jr z,.p2
        dec h
.p2:    adc hl,de
        ld (r_r),hl
        ld de,ROAD
        add iy,de
        ld a,(r_n)
        inc a
        ld (r_n),a
        cp 80
        jr nc,.ends
        djnz .row
        jp .dist
.none:  ld a,(r_l)                              ; rows with no road
        ld b,a
        ld de,ROAD
.nr:    add iy,de
        ld a,(r_n)
        inc a
        ld (r_n),a
        djnz .nr
        jp .dist
.ends:
; the rows the list leaves out. Between two: the nearer one's place. Above the first: as the road goes on, to nothing at the horizon, or only
; the ground when the first is near (a hill's top). Below the last: as the road comes on
        ROADS_IY                                ; the first
        ld b,80
        ld de,ROAD
.f:     UNKNOWN 0
        jr z,.first
        add iy,de
        djnz .f
        ROADS_IY                                ; none at all: ground
        ld b,80
.g:     ld (iy+R_NO),0x40 + R_NO * 0x40
        ld (iy+R_L),128
        ld (iy+R_L+1),0
        add iy,de
        djnz .g
        ret
.first: ld a,80
        sub b
        ld (r_n),a                              ; its row
        call above
        ; between: from the bottom up
    IFDEF MOVE
        ROADS_IY
        ld de,79 * ROAD
        add iy,de
    ELSE
        ld iy,roads + 79 * ROAD
    ENDIF
        ld b,80
        ld c,0                                  ; rows below the last
.b:     UNKNOWN 0
        jr z,.last
        inc c
        ld de,-ROAD
        add iy,de
        djnz .b
.last:  ld a,c
        ld (r_l),a
        push iy
        jr .n
.m:     UNKNOWN 0
        jr z,.n
        push iy
        pop hl
        ld d,h
        ld e,l
        add hl,ROAD
        push bc
    IFDEF MOVE                                  ; three words, the other picture's in between
        ld bc,2
        ldir
        add hl,2
        add de,2
        ld c,2
        ldir
        add hl,2
        add de,2
        ld c,2
        ldir
    ELSE
        ld bc,6
        ldir
    ENDIF
        pop bc
.n:     ld de,-ROAD
        add iy,de
        djnz .m
        pop iy
; below the last (IY): what the four rows before it did, a fourth of it a row
below:  ld a,(r_l)
        or a
        ret z
        ld ixl,a
        ld l,(iy+R_L)                             ; not four rows of road: straight down
        ld h,(iy+R_L+1)
        cp 76
        jr nc,.str
        bit 6 + R_NO,(iy+R_NO - 4 * ROAD)
        jr z,.four
.str:   ld (r_lx),hl
        ld l,(iy+R_R)
        ld h,(iy+R_R+1)
        ld (r_r),hl
        ld hl,0
        ld (r_sl),hl
        ld (r_sr),hl
        jr .on
.four:  ld c,(iy+R_L - 4 * ROAD)
        ld b,(iy+R_L+1 - 4 * ROAD)
        ld (r_lx),hl
        or a
        sbc hl,bc
        ld (r_sl),hl
        ld l,(iy+R_R)
        ld h,(iy+R_R+1)
        ld c,(iy+R_R - 4 * ROAD)
        ld b,(iy+R_R+1 - 4 * ROAD)
        ld (r_r),hl
        or a
        sbc hl,bc
        ld (r_sr),hl
.on:    ld hl,(r_lx)                            ; in fourths
        add hl,hl
        add hl,hl
        ld (r_lx),hl
        ld hl,(r_r)
        add hl,hl
        add hl,hl
        ld (r_r),hl
        ld a,(iy+1)
        ld (r_k),a
        ld a,(r_dl)                             ; the bands go on, 16 rows each
    IFDEF MOVE                                  ; every fourth row a distance nearer. In full: on the way between two pictures all its bits count
        ld (r_d),a
        xor a
        ld (r_l),a
.r:     ld de,ROAD
        add iy,de
        ld hl,r_l
        ld a,(hl)
        inc (hl)
        and 3
        ld hl,r_d
        jr nz,.as
        dec (hl)
.as:    ld a,(hl)
    ELSE
        add a,a
        add a,a
        ld (r_d),a
.r:     ld de,ROAD
        add iy,de
        ld a,(r_d)
        dec a
        ld (r_d),a
        sra a
        sra a
    ENDIF
        ld hl,r_ph
        add a,(hl)
        cpl
        BAND
        ld (iy+0),a
        ld a,(r_k)
        ld (iy+1),a
        ld hl,(r_lx)
        ld de,(r_sl)
        add hl,de
        ld (r_lx),hl
        sra h
        rr l
        sra h
        rr l
        ld (iy+R_L),l
        ld (iy+R_L+1),h
        ld hl,(r_r)
        ld de,(r_sr)
        add hl,de
        ld (r_r),hl
        sra h
        rr l
        sra h
        rr l
        ld (iy+R_R),l
        ld (iy+R_R+1),h
        dec ixl
        jr nz,.r
        ret
; above the first row (IY, r_n): its left kerb moves as between it and the next, and the road is five dots narrower a row
above:  ld a,(r_n)
        or a
        ret z
        ld b,a
        ld l,(iy+R_L)
        ld h,(iy+R_L+1)
        ld (r_lx),hl
        ex de,hl
        ld l,(iy+R_R)
        ld h,(iy+R_R+1)
        or a
        sbc hl,de
        ld (r_c),hl                             ; how wide
        ld a,(r_d1)
        cp 100
        jr nc,.far
        ld de,(r_lx)                            ; a hill's top: the ground behind it
        srl h
        rr l
        add hl,de
        ex de,hl
.g:     push bc
        ld bc,-ROAD
        add iy,bc
        pop bc
        ld a,b
        rrca
        rrca
        and 1
    IFDEF MOVE
        ld (iy+R_NO),0x80
    ELSE
        or 0x40
    ENDIF
        ld (iy+0),a
        ld (iy+R_L),e
        ld (iy+R_L+1),d
        djnz .g
        ret
.far:   ld hl,0                                 ; twice how far the middle moves a row
        UNKNOWN ROAD
        jr nz,.mid                              ; the row behind it is a gap
        ld l,(iy+R_L + ROAD)
        ld h,(iy+R_L+1 + ROAD)
        ld e,(iy+R_R + ROAD)
        ld d,(iy+R_R+1 + ROAD)
        add hl,de
        ld de,(r_lx)
        or a
        sbc hl,de
        ld e,(iy+R_R)
        ld d,(iy+R_R+1)
        or a
        sbc hl,de
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
.mid:   ld (r_sl),hl
        ld hl,(r_lx)                            ; twice the middle
        ld e,(iy+R_R)
        ld d,(iy+R_R+1)
        add hl,de
        ld (r_lx),hl
        ld a,(iy+0)
        ld (r_b),a
.u:     ld de,-ROAD
        add iy,de
        ld a,(r_b)
        ld (iy+0),a
        ld (iy+1),1
        ld hl,(r_c)
        add hl,-5
        bit 7,h
        jr z,.p
        ld hl,0
.p:     ld (r_c),hl
        ex de,hl
        ld hl,(r_lx)
        push bc
        ld bc,(r_sl)
        add hl,bc
        pop bc
        ld (r_lx),hl
        push hl
        or a
        sbc hl,de
        sra h
        rr l
        ld (iy+R_L),l
        ld (iy+R_L+1),h
        pop hl
        add hl,de
        sra h
        rr l
        ld (iy+R_R),l
        ld (iy+R_R+1),h
        djnz .u
        ret

; middle: the road's middle at distance A -> HL, signed. Carry: no road is seen there. AF, BC, DE lost
middle: ld e,a
        ld h,high SITE_LOCAL_ROAD_CURVE
        ld a,e
        or low SITE_LOCAL_ROAD_CURVE
        ld l,a
        ld a,(hl)
        cp 0xFF
        scf
        ret z
        ld l,a
        ld h,0
        ld a,(SITE_LOCAL_ROAD_OFFSET + 1)
        ld c,a
        ld b,0
        ld a,(SITE_LOCAL_ROAD_OFFSET)
        cp 0xC6
        jr nz,.sub
        add hl,bc
        jr .v
.sub:   or a
        sbc hl,bc
.v:     ld a,h                                  ; 384 and more: the other side
        or a
        jr z,.pos
        jp m,.pos
        ld a,l
        cp 0x80
        jr c,.pos
        dec h
        dec h
.pos:   ld a,h
        rlca
        and 1
        ld b,a                                  ; 1: to the left
        jr z,.abs
        ld a,l
        neg
        ld l,a
        ld a,0
        sbc a,h
        ld h,a
.abs:   ld a,(SITE_LOCAL_ROAD_SIDE)
        cp 0x28
        jr nz,.s
        ld a,b
        xor 1
        ld b,a
.s:     push bc
        ld d,high SITE_LOCAL_ROAD_SCALE
        ld a,(de)
        ld c,a                                  ; |v| * scale * 4 / 256
        ld d,l
        ld e,a
        mul d,e
        ld b,h
        ld h,d
        ld l,e
        ld a,b
        or a
        jr z,.lo
        ld d,b
        ld e,c
        mul d,e
        ld a,e
        add a,h
        ld h,a
.lo:    xor a                                   ; HL * 4, its upper two bytes
        add hl,hl
        rla
        add hl,hl
        rla
        ld l,h
        ld h,a
        pop bc
        ex de,hl
        ld hl,128
        ld a,b
        or a
        jr nz,.min
        add hl,de
        or a
        ret
.min:   or a
        sbc hl,de
        or a
        ret
; half: half of the road at distance A -> HL
half:   or low SITE_LOCAL_ROAD_HALF
        ld l,a
        ld h,high SITE_LOCAL_ROAD_HALF
        ld l,(hl)
        ld h,0
        ret
; step: HL / r_l in 256ths of a dot, rounded to the lower -> HL. AF, BC, DE lost
step:   bit 7,h
        push af
        jr z,.p
        ld a,l
        neg
        ld l,a
        ld a,0
        sbc a,h
        ld h,a
.p:     ld a,(r_l)                              ; HL:0 / C, 24 bits by 8
        ld c,a
        xor a
        ld e,a                                  ; the answer's low byte comes in here
        ld b,24
.l:     sla e
        adc hl,hl
        rla
        jr c,.s
        cp c
        jr c,.n
.s:     sub c
        inc e
.n:     djnz .l
        ld h,l                                  ; HL E: the answer's upper byte is 0 (a dot's 256ths fit in 16 bits)
        ld l,e
        pop af
        ret z
        ld a,h
        cpl
        ld h,a
        ld a,l
        cpl
        ld l,a
        ret


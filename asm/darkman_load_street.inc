load_street:
        ; Replaces CALL $BF0C. The six named banks still pass Ocean's CRC.
        nextreg 7,2
        call $bf0c
        push af
        ld a,r
        push bc
        push de
        push hl
        push ix
        push iy
        nextreg $50,26
        ld ($450),a
        ld ($452),sp
        nextreg $50,126
        call $0000             ; expand the photo strips from Ocean's BN1
        nextreg $56,8
        nextreg $57,9
        ld hl,photo_sites
        ld b,7
.photo: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        push bc
        ldi
        ldi
        pop bc
        djnz .photo
        nextreg $56,124         ; warehouse setup, before the first bank exchange
        nextreg $57,125
        ld sp,$ff00
        call $d000
        nextreg $54,12          ; street pointer tables before Ocean's exchange
        nextreg $56,20
        nextreg $57,21
        ld sp,$ff00
        call $d000
        nextreg $54,4
        nextreg $56,12          ; BN3 will exchange into $8600
        ld hl,$2600
        ld ($c0ec),hl           ; operand of CALL $9025
        nextreg $57,13
        ld a,$c3
        ld ($eccd),a
        ld hl,street_fade
        ld ($ecce),hl
        nextreg $56,14
        nextreg $57,15
        ld a,$c3
        ld hl,tape_warehouse_enter
        ld ($8608),a           ; warehouse image now resident, after the photo CALL
        ld ($8609),hl
        nextreg $50,26
        ld sp,($452)
        ld b,14
.full:  ld de,0
.long:  dec de
        ld a,e
        or d
        jp nz,.long
        djnz .full
        ld de,41580
.tail:  dec de
        ld a,e
        or d
        jp nz,.tail
        nextreg 7,0
        pop iy
        pop ix
        pop hl
        pop de
        ld a,($450)
        ld b,a
        ; JP, NEXTREG, CALL instead of CALL (+3), PUSH AF and LD A,R (+3).
        ; POP BC, POP AF, NEXTREG and JP follow LD R,A (+5).
        sub 11
        xor b
        and 127
        xor b
        ld r,a
        pop bc
        pop af
        nextreg $50,255
        jp $bf67
street_fade:
        ; This path reaches Ocean's first fade HALT 132 T later, replacing
        ; 33 native HALT fetches. E=5, N=6, original LD A,(nn)=1.
        push af
        push bc
        ld a,r
        ld b,a
        add a,23
        xor b
        and 127
        xor b
        inc bc
        ld r,a
        pop bc
        pop af
        nextreg $15,0
        ld a,($9029)
        jp $b2d0
tape_warehouse_enter:
        ; Replace CALL $5D26, then continue at $860B.
        push af
        push bc
        push de
        push hl
        nextreg $50,122
        ld a,1
        nextreg 7,3
        call $1002             ; hlib_dma_init in the warehouse work page
        nextreg 7,0
        ld hl,warehouse_sites
.install:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.installed
        ld a,$c3
        ld (de),a
        inc de
        ldi
        ldi
        jr .install
.installed:
        ld hl,warehouse_leave
        ld ($9f36),hl
        ld ($9bf2),hl
        nextreg $50,255
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $43,$20
        nextreg $40,2
        nextreg $44,$fc
        nextreg $44,0
        nextreg $15,1
        pop hl
        pop de
        pop bc
        pop af
        call $5d26
        jp $860b
warehouse_leave:
        ; Shared paging code must be native again on the next level or title.
        push af
        push hl
        nextreg $15,0
        ld hl,$79ed
        ld ($8307),hl
        ld a,$c1
        ld ($8309),a
        pop hl
        pop af
        jp $5d26
warehouse_sites:
        ; Values filled from the assembled warehouse profile by the builder.
        defs 7*4+2,0
photo_sites:
        defs 7*5,0

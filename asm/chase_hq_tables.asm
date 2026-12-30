; ---- the road's tables, made of the game's own at 0xE500 to 0xE80F when play begins: 64 steps in a segment instead of 8. PG_TAB at slot 4;
; slot 7 the game's. T_LINE to T_SCRL are in the page from the start
tables: nextreg 0x54,PG_TAB
        ld hl,0xE600
        ld de,T_BASE
        call .steps
        ld hl,0xE6B0
        ld de,T_SCALE
        call .steps
        ld hl,0xE760
        ld de,T_WIDE
        call .steps
        ; the bends: three steps between each two of the 128 words, the last one has no next
        ld hl,0xE500
        ld de,T_CURVE
        ld b,127
.c:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or a
        sbc hl,bc                               ; the way to the next
        push hl
        pop ix                                  ; IX = one part
        ld hl,0
        ld a,4
.c1:    push hl
        sra h
        rr l
        sra h
        rr l
        add hl,bc
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ex de,hl
        pop hl
        push bc
        push ix
        pop bc
        add hl,bc
        pop bc
        dec a
        jr nz,.c1
        pop hl
        pop bc
        djnz .c
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        ld a,4
.c2:    ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        dec a
        jr nz,.c2
        ret
; HL = 8 rows of 22 bytes, DE = 64 of 32
.steps: ld b,8
.s0:    push bc
        ld a,b
        dec a
        ld (.last),a
        xor a
.s1:    push af                                 ; A = the step between two rows, 0 to 7
        ld c,a
        push hl
        push de
        ld b,22
.s2:    push bc
        ld a,0                                  ; the row after the last one is the first, a segment on: its entry before this one
.last   EQU $ - 1
        or a
        push hl
        ld a,22
        jr nz,.s3
        ld bc,-7 * 22 - 1
        add hl,bc
        xor a
.s3:    add hl,a
        ld b,(hl)
        pop hl
        ld a,(.last)
        or a
        jr nz,.s4
        ld a,22                                 ; the very first has none before it
        exx
        pop bc
        push bc
        cp b
        exx
        jr nz,.s4
        ld b,(hl)
.s4:    ld a,b
        sub (hl)
        ld b,a                                  ; the difference, with its sign in the carry
        exx
        pop bc
        push bc
        ld a,c
        exx
        jr c,.dn
        push de
        ld d,a
        ld e,b
        mul d,e
        ld a,e
        add a,4
        ld e,a
        jr nc,.u1
        inc d
.u1:    srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        ld a,e
        pop de
        add a,(hl)
        jr .put
.dn:    push de
        ld d,a
        ld a,b
        neg
        ld e,a
        mul d,e                                 ; (4 - x) / 8 downwards
        ld a,e
        add a,3
        ld e,a
        jr nc,.d1
        inc d
.d1:    srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        ld a,(hl)
        sub e
        pop de
.put:   ld (de),a
        inc hl
        inc de
        pop bc
        dec b
        jp nz,.s2
        pop hl
        ld bc,32
        add hl,bc
        ex de,hl
        pop hl
        pop af
        inc a
        cp 8
        jp nz,.s1
        ld bc,22
        add hl,bc
        pop bc
        dec b
        jp nz,.s0
        ret

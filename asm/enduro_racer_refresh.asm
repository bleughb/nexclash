; Enduro Racer, the panel: every digit the game has on its own screen looked up in its two fonts, and into the panel (INCLUDEd by enduro_racer_painted.asm,
; for "Enhanced movement" by enduro_racer_move.asm, behind the label of the routine)
        ld hl,fields
.f:     ld a,(hl)                               ; its place in a third of the screen, cell row and column; 0 the end
        or a
        ret z
        ld e,a
        inc hl
        ld d,(hl)                               ; how many, bit 7 in ice, bit 6 large
        inc hl
        push hl
.c:     push de
        ld l,e
        bit 6,d
        jr nz,.large
        ld h,0x41                               ; not-address: line 1
        ld a,(hl)
        ld h,0x43                               ; not-address: line 3
        xor (hl)
        ld hl,thinof + 9
        call .find
        jr c,.next
        jr nz,.t
        bit 7,d
        jr z,.t
        add a,ICE
.t:     call .to
        call cell
        jr .next
.large: inc l
        ld h,0x47                               ; not-address: line 7, its right half
        ld a,(hl)
        add hl,31
        ld h,0x40                               ; not-address: line 8, its left half
        xor (hl)
        ld hl,largeof + 9
        call .find
        jr c,.next
        jr nz,.b
        add a,a
        add a,a
        add a,BIG
.b:     call .to
        call h_big.two
        inc b
        call h_big.two
.next:  pop de
        inc e
        bit 6,d
        jr z,.n
        inc e
.n:     dec d
        ld a,d
        and 0x0F
        jr nz,.c
        pop hl
        jr .f
; A in the table that ends at HL: Z, A the digit; NZ, A 0xFF: nothing there; carry: not a digit
.find:  ld bc,10
        cpdr
        jr nz,.un
        ld a,c
        cp a
        ret
.un:    cp 1
        ccf
        ret c
        dec a
        ret
.to:    ld b,a                                  ; the place E -> C its column, B its row
        ld a,e
        and 31
        ld c,a
        ld a,e
        swapnib
        rrca
        and 7
        ld e,a
        ld a,b
        ld b,e
        ret
fields: db 0x25,7,0x39,0x87,0x79,3,0x67,0x41,0x6D,0x42,0                        ; best score, score, speed, stage, time
thinof: db 0x5E,0x40,0x3B,0x30,0x90,0x01,0x41,0x78,0x81,0xFB
largeof: db 0x81,0x16,0x63,0x0B,0xA4,0x7B,0x67,0x62,0x61,0x7D

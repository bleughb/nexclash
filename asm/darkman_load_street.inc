load_street:
        ; One-shot JP at $BF67 after all six native bank reads and CRCs.
        nextreg 7,2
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
        ld a,$cd
        ld hl,tape_warehouse_enter
        ld ($9bfd),a           ; first warehouse flip, after the native clear and title
        ld ($9bfe),hl
        nextreg $50,26
        ; Restore XOR A / OUT ($FE),A before returning to their original tick.
        ld hl,$d3af
        ld ($bf67),hl
        ld a,$fe
        ld ($bf69),a
        ld sp,($452)
        ; Atlas preparation plus this delay uses the 112 whole 128K frames
        ; saved in the four uncontended CRCs. No raster sampling is needed.
        ld b,3
.full:  ld de,0
.long:  dec de
        ld a,e
        or d
        jp nz,.long
        djnz .full
        ld de,33034
.tail:  dec de
        ld a,e
        or d
        jp nz,.tail
        ld a,0
        jp $+3
        jp $+3
        nextreg 7,0
        pop iy
        pop ix
        pop hl
        pop de
        ld a,($450)
        ld b,a
        ; JP, NEXTREG, PUSH AF and LD A,R consumed six extra fetches.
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
        ; The original CALL has already pushed $9C00. Do the installation
        ; in the first flip's HALT window, using a private uncontended stack.
        nextreg $50,122
        ld ($450),sp
        ld sp,$1ff0
        push af
        ld a,r
        ld ($452),a
        nextreg 7,2
        push bc
        push de
        push hl
        ld hl,warehouse_sites
.install:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.installed
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ldi
        ldi
        jr .install
.installed:
        xor a
        ld hl,$300             ; uploaded pattern keys
        ld de,$301
        ld bc,127
        ld (hl),a
        ldir
        ld hl,$500             ; pending and retained actor descriptions
        ld de,$501
        ld bc,$23f
        ld (hl),a
        ldir
        ld ($454),a
        ld hl,warehouse_dma
        ld bc,17*256+$6b
        otir
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        ; A transparent 4-bit anchor at (160,128) controls each page.
        ld bc,$303b
        ld a,63
        out (c),a
        ld bc,$005b
        xor a
.blank: out (c),a
        djnz .blank
        DUP 2,i
        nextreg $34,64*i
        nextreg $35,160
        nextreg $36,128
        nextreg $37,0
        nextreg $38,$7f
        nextreg $39,$80
        EDUP
        nextreg $43,$20
        nextreg $40,2
        nextreg $44,$fc
        nextreg $44,0
        nextreg $15,1
        IFDEF WAREHOUSE_ROWS
        call install_dispatch
        ld hl,entry
        ld ($86b1),hl
        ld a,0
        ld a,0
        pop hl
        pop de
        ELSE
        pop hl
        pop de
        DUP 6
        nop
        EDUP
        ENDIF
        ld a,($452)
        ld b,a
        IFDEF WAREHOUSE_ROWS
        add a,(66176 / 32 - 15) & 127
        ELSE
        add a,(63808 / 32 - 15) & 127
        ENDIF
        xor b
        and 127
        xor b
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        ld sp,($450)
        nextreg $50,255
        jp $b928
warehouse_dma:
        db $83,$c3,$7d,0,$60,0,1,$54,2,$68,2,$ad,$5b,0,$82,$cf,$83
warehouse_sites:
        ; Values filled from the assembled warehouse profile by the builder.
        defs 12*5+2,0
photo_sites:
        defs 7*5,0

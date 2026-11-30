        ORG $3b00
crc_header:  nextreg 7,2
        ld a,l
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        pop iy
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld ($0003),de          ; next_data in the memory reader
        ld l,a
        ld h,HIGH crc_targets
        ld e,(hl)
        inc l
        ld d,(hl)
        ld ($ba5a),de
        ; Including the gateway JP, match the 109 T of the original header path.
        ld b,8
.delay: djnz .delay
        inc bc
        nextreg 7,0
        jp $2053
; Each call still executes Ocean's complete CRC routine. With 128K timing,
; its code, stack and the TITLE, BN0, BN1 and BN3 buffers are uncontended.
; Run those payload CRCs at 14 MHz. The fixed delays make the savings exactly
; 16, 29, 39 and 28 video frames respectively (70,908 game T per frame).
; Other data, including every contended read, stays at Ocean's speed and phase.
        MACRO fast_crc name, turns, extra
name:
        nextreg 7,2
        call $bb43
        push af
        ld a,r
        push bc
        ld b,a
        push de
        ld de,turns
.loop:  dec de
        ld a,d
        or e
        jp nz,.loop
        extra
        pop de
        ld a,b
        sub 9                  ; six extra fetches before capture, three after LD R,A
        xor b
        and 127
        xor b
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        ret
        ENDM
        MACRO pad_title
        ld a,0
        ENDM
        fast_crc title,9623,pad_title
        MACRO pad_bn0
        inc de
        inc de
        ld a,0
        ENDM
        fast_crc bn0,1981,pad_bn0
        MACRO pad_bn1
        inc de
        ld a,0
        ENDM
        fast_crc bn1,10100,pad_bn1
        MACRO pad_bn3
        inc de
        inc de
        ld a,0
        ENDM
        fast_crc bn3,11499,pad_bn3
; L at the matched directory entry points two bytes into each six-byte record.
; The remaining payloads call Ocean at 3.5 MHz, including all of side two.
        ALIGN 256
crc_targets:
        dw 0,title
        defs 4
        dw $bb43
        defs 4
        dw bn0
        defs 4
        dw bn1
        defs 4
        dw bn3
        DUP 9
        defs 4
        dw $bb43
        EDUP

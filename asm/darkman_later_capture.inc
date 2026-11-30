        ORG $3500
worker:
        MACRO painter name, size, graphic, save_source, resume, delay_ops, adjust
name:
        ; Only reached after Ocean's nonzero Y test. HL and DE are about
        ; to be replaced. The caller's stack remains in contended screen RAM.
        ld sp,$3ef0
        push af
        ld a,r
        ld ($3ed0),a
        ld hl,(cursor)
        ld a,(ix+0)
        ld (hl),a
        inc l
        ld a,(ix+1)
        ld (hl),a
        inc l
        ld a,(ix+2)
        ld (hl),a
        inc l
        IF size == 4
        ld a,4
        ELSE
        ld a,($8e30)
        ENDIF
        ld (hl),a
        inc l
        ld (cursor),hl
        delay_ops
        ld a,($3ed0)
        rlca
        add a,2*adjust & 255
        rrca
        ld r,a
        pop af
        ld l,a
        ld h,0
        ld de,($8e19)
        add hl,hl
        add hl,de
        ld sp,hl
        ld l,(ix+2)
        ld h,0
        ld de,graphic
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (save_source),de
        IF size == 4
        ld a,4
        ELSE
        ld a,($8e30)
        ENDIF
        ex af,af'
        nextreg 7,0
        jp resume
        ENDM
        ; Four INC L instructions keep the write within one page and save
        ; eight T-states. The pads also repay the parity-specific native setup.
        MACRO le_pad
        DUP 3
        nop
        EDUP
        ENDM
        MACRO lo_pad
        DUP 5
        ld a,(cursor)
        EDUP
        ld a,0
        nop
        ENDM
        MACRO small_pad
        DUP 4
        ld a,(cursor)
        EDUP
        DUP 3
        nop
        EDUP
        ENDM
        painter cap_le,10,$85d8,$8e3c,$8e32,le_pad,-15
        painter cap_lo,10,$85d8,$8f0e,$8f04,lo_pad,-14
        painter cap_se,4,$832a,$9118,$910e,small_pad,-14
        painter cap_so,4,$832a,$91ab,$91a1,small_pad,-14
cursor  EQU $3eb0
actors  EQU $2e00

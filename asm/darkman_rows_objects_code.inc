; Alternate-ROM object dispatch for warehouse screen 7. The type-6 refill
; shows screen 5. Repay the complete original comparison path on each core.
; The old/new suffix refers to Next cores 3.02.05/3.03.03.
        ORG $3dd0
dispatch_start:
old_start:
old_low:
        or a
        jr z,old_zero
        cp 6
        jp nz,old_otherlow
old_refill:
        rewind_m1 18
        ld b,b
        ld b,b
        ld a,6
        cp 6
        nextreg $34,64
        nextreg $38,$7f
        nextreg $34,0
        nextreg $38,$ff
old_refill_normal:
        nextreg 7,0
        push bc
        call $a1b2
        call $9510
        pop bc
        ld a,2
        call $5cc0
        ld a,$16
        ld (ix+2),a
        jp $90e7
old_zero:
        rewind_m1 17
        inc de
        dec de
        inc de
        dec de
        DUP 4
        ld b,b
        EDUP
        xor a
        cp 0
        ld a,(ix+3)
old_zero_normal:
        nextreg 7,0
        jp $90b0
old_high:
        cp 20
        jr nz,old_otherhigh
old_twenty:
        push af
        rewind_m1 21
        ld a,0
        DUP 10
        ex (sp),hl
        EDUP
        inc de
        dec de
        inc de
        dec de
        pop af
old_twenty_normal:
        nextreg 7,0
        jp $90d5
old_otherlow:
        cp 20
old_lo:
        push af
        rewind_m1 19
        DUP 10
        ex (sp),hl
        EDUP
        inc de
        dec de
        pop af
old_lo_normal:
        nextreg 7,0
        jp $90e7
old_otherhigh:
old_hi:
        push af
        rewind_m1 23
        DUP 14
        ex (sp),hl
        EDUP
        inc de
        dec de
        ld b,b
        ld b,b
        pop af
old_hi_normal:
        nextreg 7,0
        jp $90e7
new_start:
new_low:
        or a
        jr z,new_zero
        cp 6
        jp nz,new_otherlow
new_refill:
        rewind_m1 23
        ld a,0
        ld a,0
        ex (sp),hl
        ex (sp),hl
        ld b,b
        ld b,b
        ld a,6
        cp 6
        nextreg $34,64
        nextreg $38,$7f
        nextreg $34,0
        nextreg $38,$ff
new_refill_normal:
        nextreg 7,0
        push bc
        call $a1b2
        call $9510
        pop bc
        ld a,2
        call $5cc0
        ld a,$16
        ld (ix+2),a
        jp $90e7
new_zero:
        rewind_m1 18
        ld a,0
        ld a,0
        ex (sp),hl
        ex (sp),hl
        inc de
        dec de
        ld b,b
        ld b,b
        xor a
        cp 0
        ld a,(ix+3)
new_zero_normal:
        nextreg 7,0
        jp $90b0
new_high:
        cp 20
        jr nz,new_otherhigh
new_twenty:
        push af
        rewind_m1 26
        ld a,0
        DUP 14
        ex (sp),hl
        EDUP
        inc de
        dec de
        inc de
        dec de
        nop
        pop af
new_twenty_normal:
        nextreg 7,0
        jp $90d5
new_otherlow:
        cp 20
new_lo:
        push af
        rewind_m1 26
        ld a,0
        ld a,0
        DUP 12
        ex (sp),hl
        EDUP
        inc de
        dec de
        ld b,b
        ld b,b
        pop af
new_lo_normal:
        nextreg 7,0
        jp $90e7
new_otherhigh:
new_hi:
        push af
        rewind_m1 29
        ld a,0
        ld a,0
        DUP 18
        ex (sp),hl
        EDUP
        inc de
        dec de
        ld b,b
        ld b,b
        pop af
new_hi_normal:
        nextreg 7,0
        jp $90e7
dispatch_end:

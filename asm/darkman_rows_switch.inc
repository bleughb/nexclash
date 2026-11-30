; Briefly accelerate the damage and HUD prefixes. Recover the original
; live refresh count and register results around Ocean's native paging call.
        ORG $3d00
        MACRO recover adjustment
        ld a,r
        ld h,a
        sub adjustment
        xor h
        and 127
        xor h
        ld r,a
        ENDM
        MACRO hit name, adjust, pad
name:
        nextreg 7,3
        recover adjust
        ld a,($a179)
        rrca
        rrca
        and 63
        ld hl,$5084
        add a,l
        ld l,a
        nextreg $34,64
        nextreg $38,$7f
        nextreg $34,0
        nextreg $38,$ff
        pad
        jp $a17f
        ENDM
        MACRO empty
        ENDM
        MACRO hit_new
        DUP 16
        nop
        EDUP
        ENDM
        hit hit302,12,empty
        hit hit303,28,hit_new
        MACRO hud name, adjust, pad, old_core
name:
        call $a060
        nextreg 7,3
        ; H belongs to the caller. A comparison at the native character draw
        ; includes HL, so use the otherwise consumed D for the live R.
        IF old_core
        ld a,r
        rlca
        sub 2*adjust
        rrca
        ld r,a
        inc de
        ld a,0
        ELSE
        ld a,r
        ld d,a
        sub adjust
        xor d
        and 127
        xor d
        ld r,a
        ENDIF
        nextreg $38,$7f
        nextreg $34,64
        nextreg $38,$ff
        ld de,$5092
        IF old_core
        ld a,0
        ELSE
        xor a
        ENDIF
        and a
        pad
        jp $9ffd
        ENDM
        MACRO hud_new
        DUP 14
        nop
        EDUP
        ENDM
        hud hud302,13,empty,1
        hud hud303,25,hud_new,0

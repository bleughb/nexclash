        MACRO enter_draw
        nextreg $50,work_page
        ld (saved_sp),sp
        ld sp,$1ff0
        push af
        ld a,r
        ld (refresh),a
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
        ENDM
        MACRO leave_draw adjustment
        pop hl
        pop de
        ld a,(refresh)
        ld b,a
        sub adjustment-2
        xor b
        and $7f
        xor b
        ld c,a
        HLIB_SPEED_OUT_A speed
        ld a,c
        ld r,a
        pop bc
        pop af
        ld sp,(saved_sp)
        nextreg $50,255
        ENDM


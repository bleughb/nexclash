    MACRO pause_chord miss
    ld a,$bf
    in a,($fe)
    bit 4,a
    jr nz,miss
    ld a,$fd
    in a,($fe)
    bit 4,a
    jr nz,miss
    ENDM

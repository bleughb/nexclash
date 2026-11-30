; Eight pixels in MSB-first order. HL = eight saved/source texels, DE = eight
; live texels, B = image, C = mask, IXH = owner*2. A nonzero texel selects
; an owner and its ink/paper colour in the engine's palette lookup. Zero is
; scenery. Both pointers advance eight. IXL becomes nonzero on a change.
; For a scenery writer set B and IXH to zero. For an OR producer use the
; live row as its source and set both B and C to the original source ink.
        MACRO OWN_PIXEL
        rlc c
        jr nc,1f
        rlc b
        ld a,ixh
        adc a,0
        jr 2f
1:
        rlc b
        ld a,(hl)
2:
        ex de,hl
        cp (hl)
        jr z,3f
        ld (hl),a
        ld ixl,1
3:   inc hl
        inc de
        ex de,hl
        ENDM

owner_byte:
        DUP 8
        OWN_PIXEL
        EDUP
        ret

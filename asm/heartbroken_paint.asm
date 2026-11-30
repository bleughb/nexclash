; Heartbroken has 24x24 masked figures stored in the same nine-character
; order as the instruction gallery. The gallery prints its upper left four
; cells in BRIGHT 1 and the other five in BRIGHT 0 ($A332..$A405).
; Each row below is that 16-pixel highlight shifted like the game's image.
gallery_bands:
        DUP 8, shift
        db $ff >> shift,$ff,($ff << (8-shift)) & $ff,0
        EDUP
colour_mode: db 0
paint_tile: db 0
; BC still contains the eight image and coverage bits after owner_byte.
; DE is eight samples past the destination in the tile's identity plane.
paint_row:
        ld a,e
        sub 8
        srl a
        ld e,a
        ld a,(ypos)
        and $70
        ld d,a
        ld a,(xpos)
        srl a
        or d
        ld (paint_tile),a
        ld d,a
        and 1
        rrca
        or e
        ld e,a
        ld a,d
        rlca
        rlca
        and 1
        add a,40
        nextreg $54,a
        add a,2
        nextreg $55,a
        ld a,d
        and 63
        srl a
        or $80
        ld d,a                  ; DE = four live packed bytes
        ld h,d
        ld l,e
        ld a,(colour_mode)
        or a
        jr z,.saved
        dec a
        jr nz,paint_flat             ; scenery uses its own destination
        ld hl,zeroes
        jr paint_flat
.saved: set 5,h                 ; same offset in the saved packed plane
        IFDEF HB_TIMING
        ld a,c
        or a
        jr nz,.mask
        ; Reuse the four packed saved colour bytes along with the saved IDs.
        ld b,0
        DUP 4
        ld a,(de)
        xor (hl)
        or b
        ld b,a
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        EDUP
        ld a,b
        or a
        ret z
        jp paint_dirty
.mask:
        ENDIF
        ld a,(rows_left)
        cp 9
        jr c,paint_flat
        push hl
        push de
        ld a,(cols_left)
        neg
        add a,4
        ld e,a
        ld d,0
band:   ld hl,gallery_bands
        add hl,de
        ld a,(hl)
        pop de
        pop hl
        jr paint_shades
paint_flat:  xor a
paint_shades:
        ; Assemble four pairs at once using bit masks. In a masked figure
        ; bits 0..2 encode lit white. Bit 3 encodes bright ink or black lines.
        ; A printer's colour comes from its own PO-ATTR. Its paper is clear.
        push hl                 ; packed source
        push de                 ; packed destination
        ld d,a                  ; eight highlight bits
        ld a,(colour_mode)
        or a
        jr nz,paint_print
        ld a,b
        and c
        ld e,a                  ; lit and covered
        ld a,d
        cpl
        and b
        cpl
        and c
        ld d,a                  ; covered and (paper or bright)
        ld a,$77
        jr paint_tables
paint_print: dec a
        ld a,0
        jr nz,paint_clear
        ld e,b
        ld c,$ff                ; no inherited nibbles in a ROM figure glyph
ink_low: ld a,7
        ld d,a
        rlca
        rlca
        rlca
        rlca
        or d
        jr paint_glyph
paint_clear:
        ld e,0
paint_glyph:
        ld d,0
paint_tables:
        ld (pair_ink),a
        push de
        ld a,c
        cpl
        call expanded
        ld de,keep_bits
        call four_masks
        pop de
        push de
        ld a,e
        call expanded
        ld de,lit_bits
        call four_masks
        pop de
        ld a,d
        call expanded
        ld de,high_bits
        call four_masks
        pop de
        pop hl
        ld a,(pair_ink)
        ld c,a
        xor a
        ld (changed),a
        DUP 4, idx
        ld a,(keep_bits+idx)
        and (hl)
        ld b,a
        ld a,(lit_bits+idx)
        and c
        or b
        ld b,a
        ld a,(high_bits+idx)
        and $88
        or b
        ex de,hl
        cp (hl)
        jr z,1f
        ld (hl),a
        ld a,1
        ld (changed),a
1:      ex de,hl
        inc hl
        inc de
        EDUP
        ld a,(changed)
        or a
        ret z
paint_dirty:
        ld a,(paint_tile)
        ld e,a
        ld d,0
        ld hl,dirty
        add hl,de
        ld (hl),1
        ret
keep_bits: ds 4
lit_bits: ds 4
high_bits: ds 4
four_masks:
        DUP 4
        ldi
        EDUP
        ret
pair_ink: db 0
changed: db 0
expanded:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,high expansion
        ld h,a
        ret
        ALIGN 256
expansion:
        DUP 256, bits
        DUP 4, idx
        db ((0-((bits >> (7-2*idx)) & 1)) & $f0) | ((0-((bits >> (6-2*idx)) & 1)) & 15)
        EDUP
        EDUP

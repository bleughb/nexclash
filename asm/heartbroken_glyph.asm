; A normal ROM figure glyph overwrites one aligned 8x8 cell, including
; the clear paper through its holes. The whole cell occupies one tile.
; Keep both live pages mapped throughout the eight original source rows.
aligned_figure:
        call row_address
        ex de,hl
        ld a,(ypos)
        and $70
        ld d,a
        ld a,(xpos)
        srl a
        or d
        ld (paint_tile),a
        call cache_address
        ld a,l
        srl a
        or e
        ld e,a
        ld a,(ink_low+1)
        ld c,a
        swapnib
        or c
        ld (colour_1+1),a
        ld (colour_2+1),a
        ld (colour_3+1),a
        ld (colour_4+1),a
        ld a,(actor)
        inc a                     ; set bit with this glyph's owner
        ld c,a
        ld ix,glyph
        ld a,8
.row:   push af
        ld b,(ix+0)
        inc ix
        DUP 8
        rlc b
        sbc a,a
        and c
        ld (hl),a
        inc l
        EDUP
        ld a,l
        add a,8
        ld l,a
        push hl
        ld h,high pair_masks
        ld a,b
        swapnib
        and 15
        add a,a
        add a,low pair_masks
        ld l,a
        ld a,(hl)
colour_1: and 0
        ld (de),a
        inc e
        inc l
        ld a,(hl)
colour_2: and 0
        ld (de),a
        inc e
        ld a,b
        and 15
        add a,a
        add a,low pair_masks
        ld l,a
        ld a,(hl)
colour_3: and 0
        ld (de),a
        inc e
        inc l
        ld a,(hl)
colour_4: and 0
        ld (de),a
        inc e
        ld a,e
        add a,4
        ld e,a
        pop hl
        pop af
        dec a
        jr nz,.row_again
        ld a,(paint_tile)
        jp publish_tile
.row_again: jp aligned_figure.row

pair_masks:
        DUP 16, nibble
        db ((0-((nibble >> 3) & 1)) & $f0) | ((0-((nibble >> 2) & 1)) & $0f)
        db ((0-((nibble >> 1) & 1)) & $f0) | ((0-(nibble & 1)) & $0f)
        EDUP
        ASSERT high pair_masks == high (pair_masks+31)

; The figure CALL includes the ROM printer's cursor and dispatch work.
; Borrow that time for the owner write and give its caller the same clock.
print_speed: db 0
enter_print:
        push bc
        HLIB_SPEED_IN_SP
        pop af
        ld (print_speed),a
        pop bc
        ret

; The outer figure print already runs at turbo. A second line-debt
; measurement inside its glyph consumes the time freed by that dispatch.
glyph_debt_open:
        ld a,(print_id)
        or a
        ret nz
        jp hlib_debt_open
glyph_debt_close:
        ld a,(print_id)
        or a
        ret nz
        ld a,22
        jp hlib_debt_close

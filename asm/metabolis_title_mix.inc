; Fixed instruction path for each title publication. Rows of silhouette
; bits outside the artwork are zero. Shift both lower figures onto the
; upper one's 16-pixel span and sample the native screen at shared bits.
    ORG $8000
title_mix:
    nextreg $55,39
    ld hl,mask_figures+$2000
    ld de,tm_figures
    ld bc,18
    ldir
    ld ix,tm_figures+6
    ld iy,tm_figures
    call tm_touch
    ld (tm_needs),a
    ld ix,tm_figures+12
    call tm_touch
    ld c,a
    ld iy,tm_figures+6
    call tm_touch
    or c
    ld (tm_needs+1),a
    ld ix,tm_figures
    ld de,tm_bits0
    call tm_shape
    ld ix,tm_figures+6
    ld de,tm_bits1
    call tm_shape
    ld ix,tm_figures+12
    ld de,tm_bits2
    call tm_shape
    nextreg $55,5
    ld hl,$5800
    ld de,tm_attrs
    ld bc,768
    ldir
    ld ix,tm_figures+6
    ld hl,tm_bits1
    ld (tm_upper+1),hl
    ld iy,tm_figures
    ld hl,tm_bits0
    call tm_align
    ld (tm_lower0+1),hl
    ld (tm_shift0+1),de
    ld hl,tm_blank
    ld (tm_lower1+1),hl
    ld hl,0
    ld (tm_shift1+1),hl
    ld a,1
    call tm_render
    ld ix,tm_figures+12
    ld hl,tm_bits2
    ld (tm_upper+1),hl
    ld iy,tm_figures
    ld hl,tm_bits0
    call tm_align
    ld (tm_lower0+1),hl
    ld (tm_shift0+1),de
    ld iy,tm_figures+6
    ld hl,tm_bits1
    call tm_align
    ld (tm_lower1+1),hl
    ld (tm_shift1+1),de
    ld a,2
    call tm_render
    nextreg $55,5
    ret

; Packed pattern page and address uniquely identify a source graphic.
; The atlas has 64 32-byte silhouettes per original 8K pattern page.
tm_touch:
    ld a,(ix+0)
    sub (iy+0)
    add a,15
    cp 31
    sbc a,a
    ld d,a
    ld a,(ix+1)
    sub (iy+1)
    add a,15
    cp 31
    sbc a,a
    and d
    ld d,a
    ld a,(ix+2)
    neg
    sbc a,a
    and d
    ld d,a
    ld a,(iy+2)
    neg
    sbc a,a
    and d
    ret
tm_shape:
    push de
    ld l,(ix+3)
    ld h,(ix+4)
    srl h
    rr l
    srl h
    rr l
    ld a,h
    and 7
    ld h,a
    ld e,(ix+2)
    ld d,high tm_shape_pages
    ld a,(de)
    or h
    ld h,a
    ; Page zero is the hidden sentinel. Map it onto the zero atlas.
    ld a,(ix+2)
    neg
    sbc a,a
    and 1
    add a,92
    nextreg $55,a
    pop de
    ld bc,32
    ldir
    ret

; Relative Y chooses a row in a zero-padded strip. Left/right shifts
; saturate at 16 bits. Separate signed tables also clip screen-edge pairs.
tm_align:
    push hl
    ld a,(ix+0)
    sub (iy+0)
    ld l,a
    ld a,high tm_positive
    adc a,0
    ld h,a
    ld d,(hl)
    inc h
    inc h
    ld e,(hl)
    ld a,(ix+1)
    sub (iy+1)
    ld l,a
    ld a,high tm_rows
    adc a,0
    ld h,a
    ld c,(hl)
    ld b,0
    pop hl
    add hl,bc
    ld bc,-32
    add hl,bc
    ret

tm_render:
    ld (tm_slot),a
    ld hl,tm_needs-1
    add hl,a
    bit 0,(hl)
    jr nz,.mix
    nextreg $34,a
    srl a
    or $c0
    ld e,a
    ld a,(ix+2)
    neg
    sbc a,a
    and e
    nextreg $38,a
    ret
.mix:
    jr $+2
    jr $+2
    jr $+2
    jr $+2
    ld d,0
    ld d,0
    ld d,0
    ld l,(ix+3)
    ld h,(ix+4)
    add hl,hl
    ld a,h
    and $20
    rlca
    rlca
    rlca
    ld e,a
    ld a,(ix+2)
    sub 32
    add a,a
    add a,50
    add a,e
    ld e,a
    ld a,(ix+2)
    neg
    sbc a,a
    ld b,a
    ld a,e
    xor 92
    and b
    xor 92
    nextreg $55,a
    ld a,h
    and 31
    or $a0
    ld h,a
    ld de,tm_output
    ld bc,256
    ldir
    ld a,(ix+5)
    dec a
    ld (tm_offset_ink+1),a
    ld (tm_offset_paper+1),a
    ld a,(ix+0)
    rrca
    rrca
    rrca
    and 31
    ld (tm_attr_x+1),a
    ld (tm_pix_x+1),a
    ld a,(ix+0)
    and 7
    ld (tm_native_x+1),a
    ld a,(ix+1)
    ld (tm_y+1),a
    ld a,16
    ld (tm_count),a
    ld hl,tm_output
    ld (tm_dst+1),hl
tm_row:
tm_y:
    ld a,0
    ld l,a
    inc a
    ld (tm_y+1),a
    ld h,high tm_attr_row_l
    ld a,(hl)
tm_attr_x:
    or 0
    ld e,a
    inc h
    ld d,(hl)
    inc h
    ld a,(hl)
tm_pix_x:
    or 0
    ld c,a
    inc h
    ld b,(hl)
    ld hl,tm_native
    ld a,3
    ld (tm_groups),a
tm_group:
    push hl
    ld a,(de)
    ld l,a
    ld h,high tm_ink
    ld a,(hl)
tm_offset_ink:
    sub 0
    ld (tm_ink_byte+1),a
    inc h
    ld a,(hl)
tm_offset_paper:
    sub 0
    ld (tm_paper_byte+1),a
    ld a,(bc)
    push bc
    push de
    ld b,a
tm_ink_byte:
    ld a,0
tm_paper_byte:
    ld e,0
    xor e
    ld d,a
    ld hl,(tm_native_ptr)       ; start (or continue) the row
    DUP 8
    rlc b
    sbc a,a
    and d
    xor e
    ld (hl),a
    inc l
    EDUP
    ld (tm_native_ptr),hl
    pop de
    pop bc
    pop hl
    inc bc
    inc de
    ld a,(tm_groups)
    dec a
    ld (tm_groups),a
    jp nz,tm_group
    ld hl,tm_native
    ld (tm_native_ptr),hl
tm_lower0:
    ld hl,0
    ld d,(hl)
    inc hl
    ld e,(hl)
    inc hl
    ld (tm_lower0+1),hl
tm_shift0:
    ld bc,0
    bsla de,b
    ld b,c
    bsrl de,b
    push de
tm_lower1:
    ld hl,0
    ld d,(hl)
    inc hl
    ld e,(hl)
    inc hl
    ld (tm_lower1+1),hl
tm_shift1:
    ld bc,0
    bsla de,b
    ld b,c
    bsrl de,b
    pop bc
tm_upper:
    ld hl,0
    ld a,b
    or d
    and (hl)
    ld b,a
    inc hl
    ld a,c
    or e
    and (hl)
    ld c,a
    inc hl
    ld (tm_upper+1),hl
tm_native_x:
    ld e,0
    ld d,high tm_native
tm_dst:
    ld hl,tm_output
    DUP 16
    ld a,(de)
    xor (hl)
    ld iyl,a
    sla c
    rl b
    sbc a,a
    and iyl
    xor (hl)
    ld (hl),a
    inc l
    inc e
    EDUP
    ld (tm_dst+1),hl
    ld a,(tm_count)
    dec a
    ld (tm_count),a
    jp nz,tm_row
    ld a,(tm_slot)
    nextreg $34,a
    dec a
    neg
    sbc a,a
    and 48
    add a,15
    ld e,a
    ld bc,$303b
    out (c),a
    ld hl,tm_output
    ld bc,$005b
    otir
    ld a,(ix+2)
    neg
    sbc a,a
    and $80
    or e
    nextreg $38,a
    ret
tm_native_ptr: dw tm_native
tm_count: db 0
tm_groups: db 0
tm_slot: db 0
tm_needs: dw 0
tm_figures: ds 18,0
tm_blank: ds 32,0
    ds 32,0
tm_bits0: ds 96,0
tm_bits1: ds 96,0
tm_bits2: ds 64,0
    ALIGN 256
tm_native: ds 256,0
tm_output: ds 256,0
; Guard the 3x3 paint window and reads past the paper edge.
    ds 256,0
tm_attrs: ds 1024,0
tm_attr_row_l:
    DUP 256,i
    db (i & $38)*4
    EDUP
tm_attr_row_h:
    DUP 256,i
    db high tm_attrs + (i >> 6)
    EDUP
tm_bitmap_l:
    DUP 256,i
    db (i & $38)*4
    EDUP
tm_bitmap_h:
    DUP 256,i
    db $40 | (i & 7) | ((i >> 3) & $18)
    EDUP
tm_ink:
    DUP 256,i
    IF i & $40
    db $e8 | (i & 7)
    ELSE
    db ((i & 7) << 4) | 1
    ENDIF
    EDUP
tm_paper:
    DUP 256,i
    IF i & $40
    db $f8 | ((i >> 3) & 7)
    ELSE
    db (((i >> 3) & 7) << 4) | 1
    ENDIF
    EDUP
tm_shape_pages:
    DUP 256,i
    IF i == 36
    db $ba
    ELSEIF i >= 32 && i < 36
    db $a0 + 8*(i-32)
    ELSE
    db $a0
    ENDIF
    EDUP
tm_positive:
    DUP 256,i
    db (i <? 16)
    EDUP
    ds 256,0
    ds 256,0
    DUP 256,i
    db ((256-i) <? 16)
    EDUP
tm_rows:
    DUP 256,i
    db 32+2*(i <? 16)
    EDUP
    DUP 256,i
    db 32-2*((256-i) <? 16)
    EDUP
    ASSERT $ <= $a000

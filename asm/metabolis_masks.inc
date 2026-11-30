; The base art is a cached 4bpp silhouette. At an intersection, sample the
; native XOR result where both silhouettes are opaque. Embed that colour
; in the upper figure and leave its other pixels and outline alone.
    ORG $8000
mask_start:
; desc: x, top-y, source page (0 = hidden), source address, normal ink.
mask_descriptor:
    ld ix,mask_figures
    or a
    ret z
    ld ix,mask_figures+6
    dec a
    ret z
    ld ix,mask_figures+12
    ret
mask_hide:
    push ix
    call mask_descriptor
    ld (ix+2),0
    pop ix
    ret
; D=slot E=ink A=page, HL=packed art in slot 4, BC=game coordinates.
mask_remember:
    push ix
    push af
    ld a,d
    call mask_descriptor
    pop af
    ld (ix+2),a
    set 5,h
    ld (ix+3),l
    ld (ix+4),h
    ld (ix+0),c
    ld a,176
    sub b
    ld (ix+1),a
    ld a,e
    and 7
    swapnib
    inc a
    ld (ix+5),a
    pop ix
    ret

; The native player painter follows E722. Its non-bright intersecting
; cells will contain ink 7 by the next HALT.
mask_game:
    ld a,$b8
    ld (mask_attr_page+1),a
    xor a
    ld (mask_previous),a
    call mask_resolve
    jp mask_compose_effects
mask_title:
    push af
    ld a,$58
    ld (mask_attr_page+1),a
    ld hl,$0201
    ld (mask_patterns+1),hl
    pop af
mask_resolve:
    exx
    push de
    exx
    ld (mask_white),a
    ld ix,mask_figures+6
    ld iy,mask_figures
    ld a,1
    call mask_prepare
    call mask_pair
    call mask_publish
    ld ix,mask_figures+12
    ld iy,mask_figures
    ld a,2
    call mask_prepare
    call mask_pair
    ld iy,mask_figures+6
    call mask_pair
    call mask_publish
    exx
    pop de
    exx
    ret

mask_prepare:
    ld (mask_slot),a
    xor a
    ld (mask_mixed),a
    ret

; L and H return offsets within the upper and lower rectangles.
mask_distance:
    ld hl,0
    jr c,.minus
    ld h,a
    jr .count
.minus:
    neg
    ld l,a
.count:
    cp 16
    ret nc
    neg
    add a,16
    scf
    ret

mask_pair:
    ld a,(ix+2)
    or a
    ret z
    ld a,(iy+2)
    or a
    ret z
    ld a,(ix+0)
    sub (iy+0)
    call mask_distance
    ret nc
    ld (mask_width),a
    ld (mask_dx),hl
    ld a,(ix+1)
    sub (iy+1)
    call mask_distance
    ret nc
    ld (mask_height),a
    ld (mask_dy),hl
    ld a,(mask_mixed)
    or a
    jr nz,.lower
    inc a
    ld (mask_mixed),a
    ld a,(ix+5)
    dec a
    ld (mask_ink_offset+1),a
    ld (mask_paper_offset+1),a
    ld d,high mask_output
    call mask_unpack
.lower:
    push ix
    push iy
    pop ix
    ld d,high mask_lower
    call mask_unpack
    pop ix
    ld hl,(mask_dy)
    ld a,l
    add a,(ix+1)
    ld (mask_y),a
    ld a,l
    swapnib
    ld de,(mask_dx)
    or e
    ld (mask_u),a
    ld a,h
    swapnib
    or d
    ld (mask_l),a
    ld a,e
    add a,(ix+0)
    ld (mask_x),a
    ld a,(mask_attr_page+1)
    cp $b8
    jr nz,.row
    nextreg $55,27
.row:
    ld a,(mask_y)
    ld l,a
    ld h,high mask_row_low
    ld e,(hl)
    inc h
    ld d,(hl)
    inc h
    ld b,(hl)
    ld a,(mask_attr_page+1)
    or b
    ld b,a
    ld a,(mask_x)
    rrca
    rrca
    rrca
    and 31
    or e
    ld e,a
    ld c,a
    ld a,(mask_width)
    ld (mask_left),a
    ld a,(mask_x)
    and 7
    ld (mask_skip),a
    ld a,(mask_x)
    ld (mask_cell_x),a
    ld a,(mask_u)
    ld l,a
    ld h,high mask_output
    ld a,(mask_l)
    push de
    exx
    ld e,a
    ld d,high mask_lower
    exx
    pop de
.group:
    push bc
    push de
    push hl
    ld a,(bc)
    ld l,a
    ld h,high mask_papers
    ld a,(hl)
mask_paper_offset:
    sub 0
    ld (mask_paper_pixel+1),a
    dec h
    ld a,(hl)
    ld h,a
    ld a,(mask_white)
    or a
    jr z,mask_have_ink
    bit 6,l
    jr nz,mask_have_ink
    ld a,(mask_figures)
    and $f8
    ld l,a
    ld a,(mask_cell_x)
    sub l
    cp 24
    jr nc,mask_have_ink
    ld a,(mask_y)
    ld l,a
    ld a,(mask_figures+1)
    add a,15
    and $f8
    add a,7
    sub l
    cp 24
    jr nc,mask_have_ink
    ld h,$71
mask_have_ink:
    ld a,h
mask_ink_offset:
    sub 0
    ld (mask_ink_pixel+1),a
    ld a,(de)
    ld b,a
    ld a,(mask_skip)
    ld c,a
    or a
    jr z,mask_aligned
mask_shift:
    sla b
    dec a
    jr nz,mask_shift
mask_aligned:
    ld a,8
    sub c
    ld c,a
    ld a,(mask_left)
    cp c
    jr nc,mask_group_count
    ld c,a
mask_group_count:
    sub c
    ld (mask_left),a
    xor a
    ld (mask_skip),a
    ld a,(mask_cell_x)
    add a,c
    ld (mask_cell_x),a
    pop hl
    ; Put the lower pointer in DE for the complete group.
    exx
    push de
    exx
    pop de
mask_pixel_loop:
    ld a,(de)
    or a
    jr z,mask_advance
    ld a,(hl)
    or a
    jr z,mask_advance
    bit 7,b
mask_ink_pixel:
    ld a,0
    jr nz,mask_store
mask_paper_pixel:
    ld a,0
mask_store:
    ld (hl),a
mask_advance:
    sla b
    inc l
    inc e
    dec c
    jr nz,mask_pixel_loop
    push de
    exx
    pop de
    exx
    pop de
    pop bc
    inc de
    inc bc
    ld a,(mask_left)
    or a
    jp nz,mask_pair.group
    ld a,(mask_u)
    add a,16
    ld (mask_u),a
    ld a,(mask_l)
    add a,16
    ld (mask_l),a
    ld hl,mask_y
    inc (hl)
    ld hl,mask_height
    dec (hl)
    jp nz,mask_pair.row
    nextreg $55,5
    ret
; The row table contributes the low two address bits of the attribute page.
mask_attr_page: db 0,$58
mask_skip: db 0
mask_cell_x: db 0

mask_unpack:
    ld a,(ix+2)
    cp 45
    jr nz,.actor
    nextreg $55,45
    ld h,(ix+4)
    ld l,0
    jr .copy
.actor:
    ld l,(ix+3)
    ld h,(ix+4)
    add hl,hl
    ld a,(ix+2)
    sub 32
    add a,a
    add a,50
    bit 5,h
    jr z,.page
    inc a
.page:
    nextreg $55,a
    ld a,h
    and 31
    or $a0
    ld h,a
.copy:
    ld e,0
    ld bc,256
    DUP 256
    ldi
    EDUP
    nextreg $55,5
    ret

mask_publish:
    ld a,(mask_slot)
    nextreg $34,a
    ld a,(ix+2)
    or a
    ret z
    ld a,(mask_mixed)
    or a
    jp z,.original
    ld a,(mask_slot)
    dec a
    ld a,15
    jr z,$+4
    ld a,63
    ld bc,$303b
    out (c),a
    ld bc,$005b
    ld hl,mask_output
    DUP 256
    outi
    EDUP
    ld a,(ix+5)
    dec a
    ld e,a
    ld a,(ix+0)
    add a,32
    ld a,0
    adc a,e
    nextreg $37,a
    ld a,(mask_slot)
    dec a
    ld a,15
    jr z,$+4
    ld a,63
    or $80
    nextreg $38,a
    ret
.original:
    ld a,(ix+5)
    dec a
    ld e,a
    ld a,(ix+0)
    add a,32
    ld a,0
    adc a,e
    nextreg $37,a
    ld a,(mask_slot)
    ld hl,mask_patterns
    add hl,a
    ld a,(hl)
    srl a
    push af
    or $c0
    nextreg $38,a
    pop af
    ld a,$80
    jr nc,.half
    or $40
.half:
    nextreg $39,a
    ret

; Re-render only a live or just-separated pair on a painter return.
mask_needed:
    ld ix,mask_figures+6
    ld iy,mask_figures
    call mask_boxes
    jr c,.yes
    ld ix,mask_figures+12
    call mask_boxes
    jr c,.yes
    ld iy,mask_figures+6
    call mask_boxes
    jr c,.yes
    call mask_effect_boxes
    jr c,.yes
    ld a,(mask_previous)
    ld hl,mask_previous
    ret
.yes:
    ld a,1
    ld (mask_previous),a
    ret
mask_boxes:
    ld a,(ix+2)
    or a
    ret z
    ld a,(iy+2)
    or a
    ret z
    ld a,(ix+0)
    sub (iy+0)
    call mask_distance
    ret nc
    ld a,(ix+1)
    sub (iy+1)
    jp mask_distance
mask_reset:
    push hl
    push de
    push bc
    ld hl,mask_effects
    ld de,mask_effects+1
    ld bc,mask_cache_end-mask_effects-1
    ld (hl),0
    ldir
    pop bc
    pop de
    pop hl
    xor a
    ld (mask_figures+2),a
    ld (mask_figures+8),a
    ld (mask_figures+14),a
    ld (mask_previous),a
    ret
mask_previous: db 0
mask_patterns: ds 3,0
; Each effect owns the pattern previously emitted by render_tile. Keep
; the hardware priority and recompose it over every lower silhouette.
mask_effect_boxes:
    ld hl,mask_active
.loop:
    ld a,(hl)
    or a
    ret z
    push hl
    call mask_select_effect
    ld iy,mask_figures
    call mask_boxes
    jr c,.hit
    ld iy,mask_figures+6
    call mask_boxes
    jr c,.hit
    ld iy,mask_figures+12
    call mask_boxes
.hit:
    pop hl
    ret c
    inc hl
    jr .loop
mask_select_effect:
    sub 3
    ld l,a
    ld h,0
    add hl,hl
    ld d,h
    ld e,l
    add hl,hl
    add hl,de
    ld de,mask_effects
    add hl,de
    push hl
    pop ix
    ret

mask_compose_effects:
    exx
    push de
    exx
    ld hl,mask_active
.loop:
    ld a,(hl)
    or a
    jr z,.done
    push hl
    call mask_prepare
    call mask_select_effect_from_slot
    ld iy,mask_figures
    call mask_pair
    ld iy,mask_figures+6
    call mask_pair
    ld iy,mask_figures+12
    call mask_pair
    ld hl,mask_active
.lower:
    ld a,(mask_slot)
    cp (hl)
    jr z,.publish
    push hl
    push ix
    ld a,(hl)
    call mask_select_effect
    push ix
    pop iy
    pop ix
    call mask_pair
    pop hl
    inc hl
    jr .lower
.publish:
    ld a,(mask_slot)
    ld hl,mask_was_mixed-3
    add hl,a
    ld b,(hl)
    ld a,(mask_mixed)
    ld (hl),a
    or a
    jr nz,.upload
    or b
    jr z,.next
    ld d,high mask_output
    call mask_unpack
.upload:
    ld a,(mask_slot)
    cp 5
    jr nc,.canvas
    add a,53
    jr .select
.canvas:
    cp 29
    jr nc,.direct
    add a,27
    jr .select
.direct:
    add a,29
.select:
    ld bc,$303b
    out (c),a
    ld hl,mask_output
    ld bc,$005b
    otir
.next:
    pop hl
    inc hl
    jr .loop
.done:
    exx
    pop de
    exx
    ret
mask_select_effect_from_slot:
    ld a,(mask_slot)
    jp mask_select_effect
mask_effects: ds 31*6,0
mask_was_mixed: ds 31,0
mask_active: ds 32,0
mask_cache_end:
mask_bits: db 128,64,32,16,8,4,2,1
mask_figures: ds 18,0
mask_white: db 0
mask_slot: db 0
mask_mixed: db 0
mask_dx: dw 0
mask_dy: dw 0
mask_width: db 0
mask_height: db 0
mask_x: db 0
mask_y: db 0
mask_u: db 0
mask_l: db 0
mask_left: db 0
    ALIGN 256
mask_row_low:
    DUP 256,i
    db (i & $38)*4
    EDUP
mask_row_high:
    DUP 256,i
    db $40 | (i & 7) | ((i >> 3) & $18)
    EDUP
mask_attr_high:
    DUP 256,i
    db (i >> 6) & 3
    EDUP
mask_inks:
    DUP 256,i
    IF i & $40
    db $e8 | (i & 7)
    ELSE
    db ((i & 7) << 4) | 1
    ENDIF
    EDUP
mask_papers:
    DUP 256,i
    IF i & $40
    db $f8 | ((i >> 3) & 7)
    ELSE
    db (((i >> 3) & 7) << 4) | 1
    ENDIF
    EDUP
mask_lower: ds 256,0
mask_output: ds 256,0
    ASSERT $ <= $a000

; Both frame waits have just stored the player's new logical position.
; Keep the original HALT, game stack, and interrupt return address.
publish_walk:
    ld ($ff7c),hl
    ld ($ff78),bc
    ld (frame_sp),sp
    ld sp,frame_stack
    call frame_save
    ld sp,(frame_sp)
    jp publish_walk_return
publish_lift:
    ld ($ff78),bc
    ld d,5
    ld (frame_sp),sp
    ld sp,frame_stack
    call frame_save
    ld sp,(frame_sp)
    ld a,($ff7e)
    jp publish_lift_return
frame_save:
    push af
    push bc
    push de
    push hl
    push ix
    push iy
    HLIB_SPEED_IN frame_speed
    call mask_frame
    HLIB_SPEED_OUT frame_speed
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ret
mask_frame:
    call mask_needed
    ld (last_overlap),a
    or a
    jp nz,mask_game
    ld a,(mask_active)
    or a
    ret z
    ld a,$b8
    ld (mask_attr_page+1),a
    xor a
    ld (mask_white),a
    jp mask_compose_effects
frame_speed: db 0
frame_sp: dw 0
    ds 256,0
frame_stack:
    ASSERT $ <= $a000

; Classify only the animated bodies here. Direct and accumulated effects
; keep their ordinary plot/paint boundary and their original caller stack.
inspect_plot:
    ld (late_bc),bc
    ld (late_de),de
    ld (late_hl),hl
    ld hl,(game_sp)
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (late_return),de
    ld hl,actor_returns
.loop:
    ld a,(hl)
    inc hl
    or a
    jr z,.finish
    cp d
    jr nz,.skip
    ld a,(hl)
    cp e
    jr z,.actor
.skip:
    inc hl
    jr .loop
.actor:
    xor a
    ld (scene_pending),a
    ld (rows_left),a
    ld a,d
    cp $df
    jr z,.mark
    ld a,(last_overlap)
    or a
    jr z,.mark
    ld a,14
    ld (rows_left),a
.mark:
    ld a,1
.finish:
    ld (late_actor),a
    ld de,(late_de)
    ld hl,(late_hl)
    ret
actor_returns:
    db $d3,$d5,$d6,$f3,$e7,$22,$d4,$d1,$f2,$50,$df,$e9,$da,$fa,$dc,$58,0
last_overlap: db 0

; Page 38 runs in slot 4 with the private stack in slot 1. The two XOR
; lanes share an X coordinate on the vertical mechanisms (D1E2, F19F).
; The parity at home distinguishes successive excursions through the same height.
    ORG $8000
effect_start:
    jp effect_platform
    jp effect_reset

effect_reset:
    xor a
    ld (home_parity),a
    ld (actor_one+2),a
    ld (actor_two+2),a
    ld (pair_active),a
    nextreg $34,3
    nextreg $38,0
    nextreg $34,4
    nextreg $38,0
    ret

effect_platform:
    ; Each level adds one pair of partial-height XOR lanes. On descent
    ; that pair cancels. Only the one-row change at home survives a cycle.
    ld a,40
    ld de,$c496
    or a
    sbc hl,de
    jr z,.source
    ld a,42
.source:
    ld d,a
    ld a,($fff1)
    ld (effect_x),a
    ld a,($fff3)
    ld e,a
    and 15
    ld b,a
    ld a,($fff2)
    add a,b
    ld (render_y),a
    bit 7,e
    jr z,.descending
    ld a,b
    or a
    jr nz,.index
    ; D1C0 suppresses both lanes on the top turn. FF F2 still moved.
    ld a,(render_y)
    add a,16
    ld (render_y),a
    ld a,15
    jr .index
.descending:
    ld a,b
    or a
    jr nz,.lower
    ld a,(home_parity)
    xor 1
    ld (home_parity),a
    xor a
    jr .index
.lower:
    dec a
.index:
    add a,a                     ; 512 bytes per shape in an 8K page
    or $a0
    ld h,a
    ld l,0
    ld a,(home_parity)
    add a,d
    ; Copy the shape to private RAM. Slot 5 then exposes logical colours.
    nextreg $55,a
    ld de,shape
    ld bc,272                  ; last fifteen rows are permanently empty
    ldir
    nextreg $55,27
    ld ix,shape
    ld a,3
    ld (effect_slot),a
    call render_tile
    ld a,4
    ld (effect_slot),a
    jp render_tile

; Emit transparent exterior, black enclosed paper, and the game's ink or
; paper where the XOR lane touched the ULA, including a solid scenery row.
render_tile:
    ld hl,pattern_buffer
    ld (write_ptr),hl
    xor a
    ld (nonempty),a
    ld a,(render_y)
    ld (tile_y),a
    ld b,16
.row:
    push bc
    ld a,(render_y)
    ld b,a
    dec a
    ld (render_y),a
    ld a,(effect_x)
    ld c,a
    call $cf76                    ; native bitmap address in DE
    ld (pixel_ptr),de
    call $cf9a                    ; native attribute address in HL
    ld a,h
    add a,$60
    ld h,a                        ; page 27 at B800
    ld (colour_ptr),hl
    ld a,16
    ld (pixels_left),a
    ld a,(effect_x)
    and 7
    ld (bit_offset),a
.half:
    ld hl,(colour_ptr)
    call cell_colours
    inc hl
    ld (colour_ptr),hl
    ld hl,(pixel_ptr)
    ld b,(hl)
    inc hl
    ld (pixel_ptr),hl
    ld a,(bit_offset)
    ld c,a
    or a
    jr z,.aligned
.skip_bits:
    sla b
    dec a
    jr nz,.skip_bits
    ld (bit_offset),a
.aligned:
    ld a,8
    sub c
    ld e,a
    ld a,(pixels_left)
    cp e
    jr nc,.full
    ld e,a
.full:
    sub e
    ld (pixels_left),a
    ld hl,(write_ptr)
.pixel:
    sla b
    ld a,(ix+0)
    inc ix
    dec a
    jr z,.ink
    inc a
    jr z,.store
    ld a,$e0
    jr .solid
.ink:
    ld a,(ink_colour)
    jr c,.solid
    ld a,(paper_colour)
.solid:
    ld (nonempty),a
.store:
    ld (hl),a
    inc hl
    dec e
    jr nz,.pixel
    ld (write_ptr),hl
    ld a,(pixels_left)
    or a
    jp nz,.half
    pop bc
    dec b
    jp nz,.row
    ld a,(effect_slot)
    nextreg $34,a
    ld a,(nonempty)
    or a
    jr nz,.show
    nextreg $38,0
    ld a,(effect_slot)
    jp effect_forget
.show:
    call effect_cache
    ld a,(effect_slot)
    call pattern_id
    ld bc,$303b
    out (c),a
    ld hl,pattern_buffer
    ld bc,$005b
    otir
    ld a,(effect_x)
    add a,32
    nextreg $35,a
    ld a,0
    adc a,0
    nextreg $37,a
    ld a,(tile_y)
    ld b,a
    ld a,223
    sub b
    nextreg $36,a
    ld a,(effect_slot)
    call pattern_id
    or $80
    nextreg $38,a
    ret

cell_colours:
    ld a,(hl)
    ld b,a
    and $40
    rrca
    rrca
    rrca
    or $e0
    ld d,a
    ld a,b
    and 7
    or d
    ld (ink_colour),a
    ld a,b
    rrca
    rrca
    rrca
    and 7
    or d
    or $10
    ld (paper_colour),a
    ld a,(effect_slot)
    cp 5
    ret c
    cp 29
    ret nc
    ; Each occupied canvas tile has four independent ink/paper pairs.
    ; Its game colours can change without another XOR call.
    push hl
    push bc
    push de
    call bind_cell
    pop de
    pop bc
    pop hl
    ret
pattern_id:
    cp 5
    jr nc,.scene
    add a,53
    ret
.scene:
    cp 29
    jr c,.tile
    add a,29
    ret
.tile:
    add a,27
    ret

effect_palette_init:
    ld a,(palette_ready)
    or a
    ret nz
    inc a
    ld (palette_ready),a
    ; Copy the running ULA's ink and paper tables. System ROMs may have
    ; different bright paper entries. Use the current palette as the source.
    ld hl,effect_palette
    ld d,0
.copy:
    nextreg $43,0
    ld a,d
    nextreg $40,a
    ld bc,$243b
    ld a,$41
    out (c),a
    inc b
    in a,(c)
    ld (hl),a
    inc hl
    inc d
    ld a,d
    cp 32
    jr nz,.copy
    nextreg $43,$20
    nextreg $40,$e0
    ld hl,effect_palette
    ld b,32
.colour:
    ld a,(hl)
    nextreg $41,a
    inc hl
    djnz .colour
    ret
effect_palette: ds 32,0
palette_ready: db 0
home_parity: db 0
effect_x: db 0
render_y: db 0
tile_y: db 0
effect_slot: db 0
write_ptr: dw 0
pixel_ptr: dw 0
colour_ptr: dw 0
nonempty: db 0
ink_colour: db 0
paper_colour: db 0
shape: ds 512,0
pattern_buffer: ds 256,0
    ASSERT $ < $a000

; Miscellaneous objects use the same paired XOR plotter as the player.
; Accumulate both lanes in screen coordinates. A draw at an existing
; coordinate can erase it even when the "old" lane is outside the paper.
route_effect:
    ld a,(scene_pending)
    cp 33
    jr nz,.classified
    push hl
    inc hl
    inc hl
    ld a,(hl)
    inc hl
    cp $b6
    ld a,(hl)
    pop hl
    jr nz,.item
    cp $c4
    jp z,scene_plot              ; D73F places the horizontal platform
.item:
    ld a,33
.classified:
    cp 29
    jp c,scene_plot
    cp 34
    jr nz,.direct
    ld a,33                     ; the second native XOR removes the room item
    jr .hide
.direct:
    ld (direct_slot),a
    ld c,(hl)
    inc hl
    ld b,(hl)
    inc hl
    ld (direct_xy),bc
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (direct_ptr),de
    ld a,b
    cp 192
    ld a,(direct_slot)
    jr nc,.hide
    cp 33
    jp z,draw_direct            ; D73F has no following painter
    ld a,1
    ld (direct_paint),a
    ld hl,finish_publish
    ld (finish_scene_paint+1),hl
    ret
.hide:
    nextreg $34,a
    nextreg $38,0
    call effect_forget
    nextreg $55,5
    ret

draw_direct:
    call effect_palette_init
    ld a,(direct_slot)
    ld (effect_slot),a
    cp 29
    ld de,$ba2f-32*40
    jr z,.graphic
    cp 32
    ld de,$ca8f-32*44
    jr z,.graphic
    ld de,$b0aa
.graphic:
    ld hl,(direct_ptr)
    or a
    sbc hl,de
    ret c
    ld a,l
    and 31
    ret nz
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,46
    bit 5,h
    jr z,.page
    inc a
.page:
    res 5,h
    set 7,h
    set 5,h
    nextreg $55,a
    ld de,shape
    ld bc,256
    ldir
    ld bc,(direct_xy)
    ld a,c
    ld (effect_x),a
    ld a,b
    add a,15
    ld (render_y),a
    nextreg $55,27
    ld ix,shape
    call render_tile
    nextreg $55,5
    ret

direct_slot: db 0
direct_ptr: dw 0
direct_xy: dw 0
pixels_left: db 0
bit_offset: db 0

scene_reset:
    ld hl,normalize_colour_pointer
    ld (finish_scene_paint+1),hl
    xor a
    ld (direct_paint),a
    ld a,29
.direct:
    nextreg $34,a
    nextreg $38,0
    inc a
    cp 34
    jr nz,.direct
    ld a,(scene_started)
    or a
    ret z
    ld hl,tile_slots
    ld de,tile_slots+1
    ld bc,192+192+24-1
    xor a
    ld (hl),a
    ldir
    nextreg $55,44
    ld hl,$a000
    ld de,$a001
    ld bc,6143
    ld (hl),a
    ldir
    nextreg $55,5
    ld a,5
.hide:
    nextreg $34,a
    nextreg $38,0
    inc a
    cp 29
    jr nz,.hide
    xor a
    ld (scene_started),a
    ld (has_scene),a
    ret

scene_plot:
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld (new_xy),de
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld hl,($fffc)
    push de
    ld de,old_shape
    ld bc,32
    ldir
    pop hl
    ld de,new_shape
    ld bc,32
    ldir
    call effect_palette_init
    ld a,1
    ld (scene_started),a
    ld (has_scene),a
    nextreg $55,44
    ld bc,($fffa)
    ld hl,old_shape
    call scene_lane
    ld bc,(new_xy)
    ld hl,new_shape
    call scene_lane
    call publish_scene
    xor a
    ld (direct_paint),a
    ld hl,finish_publish
    ld (finish_scene_paint+1),hl
    nextreg $55,5
    ret

scene_lane:
    ld a,b
    cp 192
    ret nc
    ld a,($cfea)
    srl a
    ld (line_count),a
    ; Mark all tiles whose ink or enclosed paper might change.
    ld a,191
    sub b
    ld e,a
    and $f0
    ld d,a
    ld a,c
    swapnib
    and 15
    or d
    push hl
    ld hl,tile_dirty
    add hl,a
    ld (hl),1
    ld a,c
    and 15
    jr z,.next_band
    ld a,c
    cp 240
    jr nc,.next_band
    inc hl
    ld (hl),1
    dec hl
.next_band:
    ld a,e
    and 15
    inc a
    ld d,a
    ld a,(line_count)
    cp d
    jr c,.marked
    jr z,.marked
    ld a,e
    cp 16
    jr c,.marked
    ld de,16
    or a
    sbc hl,de
    ld (hl),1
    ld a,c
    and 15
    jr z,.marked
    ld a,c
    cp 240
    jr nc,.marked
    inc hl
    ld (hl),1
.marked:
    pop hl
.row:
    push bc
    call $cf76
    ld a,d
    add a,$60
    ld d,a
    push de
    ld a,c
    and 7
    ld b,(hl)
    inc hl
    ld c,(hl)
    inc hl
    ld e,0
    jr z,.shifted
.shift:
    srl b
    rr c
    rr e
    dec a
    jr nz,.shift
.shifted:
    ld a,e
    pop de
    ex de,hl
    push af
    ld a,(hl)
    xor b
    ld (hl),a
    inc hl
    ld a,(hl)
    xor c
    ld (hl),a
    inc hl
    pop af
    xor (hl)
    ld (hl),a
    ex de,hl
    pop bc
    inc b
    ld a,b
    cp 192
    ret nc
    ld a,(line_count)
    dec a
    ld (line_count),a
    jr nz,.row
    ret

; Expand active tiles into byte grids on page 45. The active tiles form a
; sparse 4-connected image. Exterior paper propagates across tile edges.
publish_scene:
    xor a
    ld (tile_id),a
.scan:
    ld a,(tile_id)
    ld hl,tile_dirty
    add hl,a
    ld a,(hl)
    or a
    call nz,read_tile
    ld a,(tile_id)
    inc a
    ld (tile_id),a
    cp 192
    jr nz,.scan
    call fill_exterior
    ld b,24
    ld hl,slot_tiles
.show:
    ld a,(hl)
    or a
    jr z,.next
    push bc
    push hl
    dec a
    ld (tile_id),a
    ld a,24
    sub b
    ld (slot_index),a
    call display_scene_tile
    pop hl
    pop bc
.next:
    inc hl
    djnz .show
    ret

read_tile:
    xor a
    ld (hl),a
    ld a,(tile_id)
    and $f0
    ld b,a
    ld a,191
    sub b
    ld b,a
    ld a,(tile_id)
    swapnib
    and $f0
    ld c,a
    ld hl,tile_bits
    ld a,16
    ld (line_count),a
    xor a
    ld (nonempty),a
.row:
    call $cf76
    ld a,d
    add a,$60
    ld d,a
    ld a,(de)
    ld (hl),a
    inc hl
    inc de
    ld a,(de)
    ld (hl),a
    dec hl
    or (hl)
    inc hl
    inc hl
    ld e,a
    ld a,(nonempty)
    or e
    ld (nonempty),a
    dec b
    ld a,(line_count)
    dec a
    ld (line_count),a
    jr nz,.row
    ld a,(tile_id)
    ld hl,tile_slots
    add hl,a
    ld a,(nonempty)
    or a
    jr nz,.occupied
    ld a,(hl)
    or a
    ret z
    ld (hl),0
    dec a
    ld hl,slot_tiles
    add hl,a
    ld (hl),0
    add a,5
    nextreg $34,a
    nextreg $38,0
    call effect_forget
    nextreg $55,44
    ret
.occupied:
    ld a,(hl)
    or a
    jr nz,.have_slot
    ld de,slot_tiles
    ld b,24
.free:
    ld a,(de)
    or a
    jr z,.claim
    inc de
    djnz .free
    ret
.claim:
    ld a,(tile_id)
    inc a
    ld (de),a
    ld a,25
    sub b
    ld (hl),a
.have_slot:
    dec a
    ld (slot_index),a
    ; The packed 32-byte copy lets the flood start fresh when two tiles
    ; join, or when an erased wall connects their interior to the exterior.
    ld h,0
    ld l,a
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,slot_bits
    add hl,de
    ex de,hl
    ld hl,tile_bits
    ld bc,32
    ldir
    ret

; Build each tile's horizontal and vertical neighbours. Missing tiles
; are exterior. The bit masks use bit 7 for the leftmost paper pixel.
fill_exterior:
    ld hl,slot_outside
    ld de,slot_outside+1
    ld bc,24*32-1
    ld (hl),0
    ldir
.pass:
    xor a
    ld (changed),a
    ld (slot_index),a
.slot:
    ld a,(slot_index)
    ld hl,slot_tiles
    add hl,a
    ld a,(hl)
    or a
    call nz,spread_tile
    ld a,(slot_index)
    inc a
    ld (slot_index),a
    cp 24
    jr nz,.slot
    ld a,(changed)
    or a
    jr nz,.pass
    ret

; Resolve a tile ID to the first word of its exterior mask, or an
; all-exterior sentinel. A is 255 for the edge of the paper.
outside_address:
    cp 192
    jr nc,.outside
    ld hl,tile_slots
    add hl,a
    ld a,(hl)
    or a
    jr z,.outside
    dec a
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,slot_outside
    add hl,de
    ret
.outside:
    ld hl,outside_border
    ret

spread_tile:
    dec a
    ld (tile_id),a
    call outside_address
    ld (spread_ptr),hl
    ld de,slot_bits-slot_outside
    add hl,de
    ld (bits_ptr),hl
    ld a,(tile_id)
    sub 16
    call outside_address
    ld de,30
    add hl,de
    ld (above_ptr),hl
    ld a,(tile_id)
    add a,16
    call outside_address
    ld (below_ptr),hl
    ld a,(tile_id)
    and 15
    ld a,(tile_id)
    jr nz,.left
    ld a,0
.left:
    dec a
    call outside_address
    inc hl
    ld (left_ptr),hl
    ld a,(tile_id)
    inc a
    ld d,a
    and 15
    ld a,d
    jr nz,.right
    ld a,255
.right:
    call outside_address
    ld (right_ptr),hl
    ld a,16
    ld (spread_rows),a
.row:
    ld hl,(spread_ptr)
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld hl,(above_ptr)
    ld a,(hl)
    or e
    ld e,a
    inc hl
    ld a,(hl)
    or d
    ld d,a
    ld hl,(spread_ptr)
    ld (above_ptr),hl
    inc hl
    inc hl
    ld a,(spread_rows)
    cp 1
    jr nz,.below
    ld hl,(below_ptr)
.below:
    ld a,(hl)
    or e
    ld e,a
    inc hl
    ld a,(hl)
    or d
    ld d,a
    ld hl,(left_ptr)
    bit 0,(hl)
    jr z,.left_done
    set 7,e
.left_done:
    inc hl
    inc hl
    ld (left_ptr),hl
    ld hl,(right_ptr)
    bit 7,(hl)
    jr z,.right_done
    set 0,d
.right_done:
    inc hl
    inc hl
    ld (right_ptr),hl
    ld hl,(bits_ptr)
    ld a,(hl)
    cpl
    ld b,a                      ; left empty pixels
    and e
    ld e,a
    inc hl
    ld a,(hl)
    cpl
    ld c,a                      ; right empty pixels
    and d
    ld d,a
    inc hl
    ld (bits_ptr),hl
.expand:
    push de
    ld h,e
    ld l,d
    srl h
    rr l
    sla d
    rl e
    pop ix
    ld a,ixh
    or l
    or d
    and c
    ld d,a
    ld a,ixl
    or h
    or e
    and b
    ld e,a
    cp ixl
    jr nz,.expand
    ld a,d
    cp ixh
    jr nz,.expand
    ld hl,(spread_ptr)
    ld a,(hl)
    xor e
    ld (hl),e
    inc hl
    ld b,a
    ld a,(hl)
    xor d
    ld (hl),d
    inc hl
    ld (spread_ptr),hl
    or b
    jr z,.unchanged
    ld (changed),a
.unchanged:
    ld a,(spread_rows)
    dec a
    ld (spread_rows),a
    jp nz,.row
    ret

display_scene_tile:
    ld a,(slot_index)
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,slot_bits
    add hl,de
    push hl
    ld de,slot_outside-slot_bits
    add hl,de
    ex de,hl
    pop hl
    ld ix,shape
    ld b,32
.byte:
    ld c,(hl)
    inc hl
    ld a,(de)
    inc de
    push bc
    ld b,8
.pixel:
    rlca
    jr c,.empty
    ld (ix+0),2
    bit 7,c
    jr z,.shift
    ld (ix+0),1
    jr .shift
.empty:
    ld (ix+0),0
.shift:
    sla c
    inc ix
    djnz .pixel
    pop bc
    djnz .byte
    ld a,(tile_id)
    and $f0
    ld b,a
    ld a,191
    sub b
    ld (render_y),a
    ld a,(tile_id)
    swapnib
    and $f0
    ld (effect_x),a
    ld a,(slot_index)
    add a,5
    ld (effect_slot),a
    ld ix,shape
    nextreg $55,27
    call render_tile
    nextreg $55,44
    ret

scene_started: db 0
new_xy: dw 0
line_count: db 0
tile_id: db 0
slot_index: db 0
changed: db 0
spread_rows: db 0
spread_ptr: dw 0
bits_ptr: dw 0
above_ptr: dw 0
below_ptr: dw 0
left_ptr: dw 0
right_ptr: dw 0
old_shape: ds 32,0
new_shape: ds 32,0
tile_bits: ds 32,0
tile_slots: ds 192,0
tile_dirty: ds 192,0
slot_tiles: ds 24,0
slot_bits: ds 24*32,0
slot_outside: ds 24*32,0
outside_border: ds 32,$ff
; A colour entry for each of the four cells belonging to a hardware tile.
; Codes 1 and 2 of player/actor palettes and E0..FF stay reserved.
bind_cell:
    ld a,(effect_slot)
    sub 5
    add a,a
    add a,a
    ld d,a
    ld a,l
    and $20
    rrca
    rrca
    rrca
    rrca
    or d
    ld d,a
    ld a,l
    and 1
    or d
    ld e,a
    ld d,0
    ld hl,cell_inks
    add hl,de
    ld a,(ink_colour)
    and 15
    ld c,a
    ld a,(hl)
    ld (ink_colour),a
    call set_cell_colour
    ld hl,cell_papers
    add hl,de
    ld a,(paper_colour)
    and 31
    ld c,a
    ld a,(hl)
    ld (paper_colour),a
set_cell_colour:
    nextreg $40,a
    ld hl,effect_palette
    ld a,c
    add hl,a
    ld a,(hl)
    nextreg $41,a
    ret
direct_paint: db 0

finish_effect_paint:
    ld a,(direct_paint)
    or a
    jp nz,draw_direct
    ; B was advanced by 24 over the three attribute rows. Refresh their
    ; palette entries from the completed logical paint.
    ld a,b
    sub 24
    ld b,a
    nextreg $55,27
    ld e,3
.row:
    push de
    push bc
    call $cf9a
    ld b,3
    call refresh_cells
    pop bc
    ld a,b
    add a,8
    ld b,a
    pop de
    dec e
    jr nz,.row
    nextreg $55,5
    ret

update_hud_row:
    ; HL is one beyond the eleven colour stores on this row.
    ld de,11
    or a
    sbc hl,de
    ld b,11
refresh_cells:
    ld a,h
    sub $58
    cp 3
    ret nc
    ; tile = (attribute row / 2)*16 + column/2
    ld a,h
    sub $58
    rrca
    rrca
    ld d,a
    ld a,l
    and $c0
    rrca
    rrca
    or d
    ld d,a
    ld a,l
    and 31
    srl a
    or d
    push hl
    ld hl,tile_slots
    add hl,a
    ld a,(hl)
    pop hl
    or a
    jr z,.next
    add a,4
    ld (effect_slot),a
    push bc
    push hl
    ld a,h
    add a,$60
    ld h,a
    call cell_colours
    pop hl
    pop bc
.next:
    inc hl
    djnz refresh_cells
    ret

    ASSERT $ <= $a000

cell_inks:
    db 3,4,5,6,7,8,9,10,11,12,13,14,15,16,19,20
    db 21,22,23,24,25,26,27,28,29,30,31,32,35,36,37,38
    db 39,40,41,42,43,44,45,46,47,48,51,52,53,54,55,56
    db 57,58,59,60,61,62,63,64,67,68,69,70,71,72,73,74
    db 75,76,77,78,79,80,83,84,85,86,87,88,89,90,91,92
    db 93,94,95,96,99,100,101,102,103,104,105,106,107,108,109,110

cell_papers:
    db 111,112,115,116,117,118,119,120,121,122,123,124,125,126,127,128
    db 129,130,131,132,133,134,135,136,137,138,139,140,141,142,143,144
    db 145,146,147,148,149,150,151,152,153,154,155,156,157,158,159,160
    db 161,162,163,164,165,166,167,168,169,170,171,172,173,174,175,176
    db 177,178,179,180,181,182,183,184,185,186,187,188,189,190,191,192
    db 193,194,195,196,197,198,199,200,201,202,203,204,205,206,207,208
    ASSERT $ <= $a000

; Co-located IX graphics use the native XOR rule. Keep the normal patterns
; cached and edit only the two spare 4bpp patterns while the actors overlap.
actor_pair:
    ld ix,actor_one
    dec a
    jr z,.slot
    ld ix,actor_two
.slot:
    ld a,b
    or a
    jr nz,.remember
    ld (ix+2),0
    jr pair_restore
.remember:
    ld bc,(sprite_xy)
    ld (ix+0),c
    ld a,208
    sub b
    ld (ix+1),a
    ld a,(sprite_pattern)
    ld (ix+5),a
    ld hl,sprite_cache
    add hl,a
    ld a,(hl)
    dec a
    and 127
    ld c,a
    ld a,(sprite_page)
    bit 6,c
    jr z,.bank
    inc a
.bank:
    ld (ix+2),a
    ld a,c
    and 63
    rrca
    ld c,a
    and 128
    ld (ix+3),a
    ld a,c
    and 31
    or $a0
    ld (ix+4),a
    ld a,(actor_one+2)
    or a
    jr z,pair_restore
    ld a,(actor_two+2)
    or a
    jr z,pair_restore
    ld bc,(actor_one)
    ld de,(actor_two)
    ld a,c
    sub e
    call pair_distance
    jr nc,pair_restore
    ld (pair_ax),hl
    ld (pair_width),a
    ld a,b
    sub d
    call pair_distance
    jr nc,pair_restore
    ld (pair_ay),hl
    ld (pair_height),a
    jp pair_mix
pair_restore:
    ld a,(pair_active)
    or a
    ret z
    xor a
    ld (pair_active),a
    ld ix,actor_one
    ld a,1
    call pair_show_original
    ld ix,actor_two
    ld a,2
pair_show_original:
    nextreg $34,a
    ld a,(ix+2)
    or a
    ret z
    ld a,(ix+5)
pair_pattern:
    srl a
    push af
    or $c0
    nextreg $38,a
    pop af
    ld a,$80
    jr nc,.low
    or $40
.low:
    nextreg $39,a
    ret

; Entry is a signed subtraction with carry indicating which coordinate
; came first. Return each pattern's offset and the intersection length.
pair_distance:
    ld hl,0
    jr c,.negative
    ld h,a
    jr .check
.negative:
    neg
    ld l,a
.check:
    cp 16
    ret nc
    neg
    add a,16
    scf
    ret

pair_mix:
    ld a,1
    ld (pair_active),a
    ld ix,actor_one
    ld de,pair_buf_one
    call pair_copy
    ld ix,actor_two
    ld de,pair_buf_two
    call pair_copy
    nextreg $55,5
    ld hl,(pair_ax)
    ld de,(pair_ay)
    ld a,e
    rlca
    rlca
    rlca
    srl l
    ld c,1
    jr c,.left
    ld c,16
.left:
    or l
    ld l,a
    ld a,d
    rlca
    rlca
    rlca
    srl h
    ld b,1
    jr c,.right
    ld b,16
.right:
    or h
    ld e,a
    ld d,high pair_buf_two
    ld h,high pair_buf_one
    ld a,(pair_height)
.row:
    push af
    push hl
    push de
    push bc
    ld a,(pair_width)
    ld (pair_remaining),a
    ld a,b
    cp c
    jr nz,.single
    cp 16
    jr z,.aligned
    ld a,(de)
    and (hl)
    and 1
    call nz,pair_remove
    inc hl
    inc de
    ld a,(pair_remaining)
    dec a
    ld (pair_remaining),a
.aligned:
    ld a,(pair_remaining)
    srl a
    push af
    jr z,.tail
    ld b,a
.byte:
    ld a,(de)
    and (hl)
    and $11
    call nz,pair_remove
    inc de
    inc hl
    djnz .byte
.tail:
    pop af
    jr nc,.next_row
    ld a,(de)
    and (hl)
    and 16
    call nz,pair_remove
    jr .next_row
.single:
    ld a,(de)
    and b
    jr z,.advance
    ld a,(hl)
    and c
    jr z,.advance
    ld a,(de)
    xor b
    ld (de),a
    ld a,(hl)
    xor c
    ld (hl),a
.advance:
    ld a,c
    xor $11
    ld c,a
    cp 16
    jr nz,.no_left
    inc hl
.no_left:
    ld a,b
    xor $11
    ld b,a
    cp 16
    jr nz,.no_right
    inc de
.no_right:
    ld a,(pair_remaining)
    dec a
    ld (pair_remaining),a
    jr nz,.single
.next_row:
    pop bc
    pop de
    pop hl
    ld a,8
    add hl,a
    ex de,hl
    add hl,a
    ex de,hl
    pop af
    dec a
    jp nz,.row
    ld hl,pair_buf_one
    ld a,63
    call pair_upload
    ld hl,pair_buf_two
    ld a,$bf
    call pair_upload
    nextreg $34,1
    ld a,126
    call pair_pattern
    nextreg $34,2
    ld a,127
    jp pair_pattern

pair_remove:
    push bc
    ld b,a
    xor (hl)
    ld (hl),a
    ld a,(de)
    xor b
    ld (de),a
    pop bc
    ret
pair_copy:
    ld a,(ix+2)
    nextreg $55,a
    ld l,(ix+3)
    ld h,(ix+4)
    ld bc,128
    ldir
    ret
pair_upload:
    ld bc,$303b
    out (c),a
    ld bc,$805b
    otir
    ret
pair_remaining: db 0
actor_one: ds 6,0
actor_two: ds 6,0
pair_active: db 0
pair_width: db 0
pair_height: db 0
pair_ax: dw 0
pair_ay: dw 0
    ALIGN 256
pair_buf_one: ds 256,0
pair_buf_two: ds 256,0
    ASSERT $ <= $a000

; An unmodified 8bpp copy of each live effect in page 45. Hardware
; patterns can then be recoloured repeatedly without accumulating old XORs.
effect_cache:
    ld a,(effect_slot)
    sub 3
    add a,$a0
    ld d,a
    ld e,0
    nextreg $55,45
    ld hl,pattern_buffer
    ld bc,256
    ldir
    ld a,(effect_slot)
    call effect_descriptor
    ld a,(effect_x)
    ld (hl),a
    inc hl
    ld a,(tile_y)
    ld b,a
    ld a,191
    sub b
    ld (hl),a
    inc hl
    ld a,(hl)
    ld (hl),45
    or a
    jr nz,.listed
    ld a,(effect_slot)
    ld de,mask_active+$2000
.find:
    ld b,a
    ld a,(de)
    or a
    jr z,.insert
    cp b
    jr nc,.insert
    inc de
    ld a,b
    jr .find
.insert:
    ld a,b
.shift:
    ld c,a
    ld a,(de)
    ld b,a
    ld a,c
    ld (de),a
    ld a,b
    inc de
    or a
    jr nz,.shift
    ld (de),a
.listed:
    inc hl
    ld (hl),0
    inc hl
    ld a,(effect_slot)
    sub 3
    add a,$a0
    ld (hl),a
    inc hl
    ld (hl),1
    nextreg $55,27
    ret

effect_descriptor:
    nextreg $55,39
    sub 3
    ld l,a
    ld h,0
    add hl,hl
    ld d,h
    ld e,l
    add hl,hl
    add hl,de
    ld de,mask_effects+$2000
    add hl,de
    ret
effect_forget:
    push af
    call effect_descriptor
    inc hl
    inc hl
    ld (hl),0
    pop af
    ld b,a
    ld hl,mask_active+$2000
.search:
    ld a,(hl)
    or a
    jr z,.done
    cp b
    inc hl
    jr nz,.search
    ld d,h
    ld e,l
    dec de
.remove:
    ld a,(hl)
    ldi
    or a
    jr nz,.remove
.done:
    nextreg $55,27
    ret
    ASSERT $ <= $a000

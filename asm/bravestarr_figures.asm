; The packed installer enables this renderer only in a build with its figure atlas.
; Slot 1 is our code/stack, slot 2 the four-pixel strip keys. Slot 0 selects atlas pages.
; Game RAM, including the logical display, is restored before its copy or its interrupt.
    INCLUDE "lib/hlib_speed.asm"
strip_work equ 56
parity_work equ 58
HLIB_V_PACE equ pace_state
HLIB_PACE_NL equ 311
HLIB_V_DB equ db_state
HLIB_DB_HALF equ 32
HLIB_DB_SPR0 equ 0
install_figures:
    ld hl,full_gate_source
    ld de,gate
    ld bc,full_gate_end-full_gate_source
    ldir
    ld hl,gate
    ld ($ca0b),hl
    ld ($cf00),hl
    ld ($c99f),hl
    ld hl,gate+hide_dialog-full_gate_source
    ld a,$c3
    ld ($e147),a
    ld ($e148),hl
    ld ($c806),a
    ld hl,gate+hide_score-full_gate_source
    ld ($c807),hl
    ld ($cd43),a
    ld hl,gate+hide_pause-full_gate_source
    ld ($cd44),hl
    ld hl,gate+hide_map-full_gate_source
    ld ($e915),hl            ; original CALL enters the map selection cursor
    nextreg $40,1
    ld hl,figure_palette
    ld b,15
.pal:
    ld a,(hl)
    nextreg $41,a
    inc hl
    djnz .pal
    nextreg $15,1
    nextreg 7,0
    pop ix
    ret
figure_palette: db $00,$02,$a0,$a2,$14,$16,$b4,$b6,$03,$e0,$e3,$1c,$1f,$fc,$ff
full_gate_source:
    di
    nextreg $51,21
    jp present_figures
full_gate_ei:
    nextreg $51,$ff
    ei
    ret
full_gate_di:
    nextreg $51,$ff
    nop                      ; same refresh count as the EI return
    ret
hide_dialog:
    nextreg $15,0
    ld hl,$4800
    jp $e14a
hide_score:
    nextreg $15,0
    ld hl,$4800
    jp $c809
hide_pause:
    nextreg $15,0
    ld hl,$cd74
    jp $cd46
hide_map:
    nextreg $15,0
    jp $eaf8
full_gate_end:

present_figures:
    ld (full_sp+1),sp
    ld sp,$3ff0
    push af
    ld a,r
    ld (entry_refresh+1),a
    xor a
    ld (irq_fetches),a
    push bc
    push de
    push hl
    push ix
    push iy
    ld hl,(full_sp+1)
    ld a,(hl)                ; distinct return addresses CA0D, CF02, C9A1
    ld (copy_caller),a
    ld a,i                  ; I as a value (saved, restored later): not an IFF read
    ld (original_i+1),a
    HLIB_SPEED_IN_ABC caller_speed
    ld a,$3e
    ld i,a
    ld a,(copy_caller)
    cp $a1                   ; reset's copy runs inside a DI region
    jr z,present_figures_no_irq
    ei
present_figures_no_irq:
    call hlib_pace_open
    call native_copy_budget
    ld (copy_budget+1),hl
    call compose_figures
    ld a,$ff
    call map_source
    ld a,10
    call map_work
    ld a,11
    call map_upper
    ; Leave room for the whole native bitmap copy and attribute burst.
    ; An update started in the playfield can show the old sprites on new scenery.
    call wait_for_copy
    ; Use the same game instructions for every logical bitmap and attribute write.
    ; Restore the incoming register sets before the original copy, including EXX.
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    call $f7d8
    push af
    push bc
    push de
    push hl
    ld hl,attributes
    ld a,(tile_count)
    call hlib_commit
    nextreg $15,1
    call hlib_pace_tick
copy_budget:
    ld hl,0                  ; sixteenths of a scanline before caller-speed scaling
    ld a,(caller_speed)
    call hlib_pace_wait
    di
original_i:
    ld a,0
    ld i,a
    ; The native LDI loop left these two words below its return address.
    ld hl,(full_sp+1)
    dec hl
    ld (hl),1
    dec hl
    ld (hl),1
    dec hl
    ld (hl),$57
    dec hl
    ld (hl),$a0
    ld a,(copy_caller)
    cp $a1
    ld hl,gate+full_gate_ei-full_gate_source
    jr nz,.jump
    ld hl,gate+full_gate_di-full_gate_source
.jump:
    ld (return_jump+1),hl
    HLIB_SPEED_OUT_A caller_speed
entry_refresh:
    ld a,0
    ld b,a
    ld a,(irq_fetches)
    add a,b
    add a,75                 ; fixed native M1 count, less wrapper entry/exit fetches
    and $7f
    bit 7,b
    jr z,.refresh
    or $80
.refresh:
    pop hl
    pop de
    pop bc
    ld r,a
    pop af
full_sp:
    ld sp,0
return_jump:
    jp 0

; The native copy takes 77,119 uncontended T states. At the stock clock its
; contended RAM accesses depend on how late the sound ISR returned from HALT.
; A quiet copy opens on raster 252. Later starts cost up to 23 extra lines.
native_copy_budget:
    ld a,(caller_speed)
    or a
    ld hl,77119*16/228
    ret nz
    ld a,(copy_caller)
    cp $0d
    ld hl,364*16
    ret nz                   ; only the play copy follows the frame HALT
    ld hl,(pace_state)       ; entry beam as sampled by hlib_pace_open
    ld de,252
    or a
    sbc hl,de
    jr nc,.elapsed
    ld de,HLIB_PACE_NL
    add hl,de
.elapsed:
    ld a,h
    or a
    jr nz,.quiet             ; just before the quiet entry line
    ld a,l
    cp 53
    jr c,.scale
    ld a,53
.scale:
    ld d,a
    ld e,7                   ; measured contention in sixteenths per late line
    mul d,e
    ld hl,364*16
    add hl,de
    ret
.quiet:
    ld hl,364*16
    ret

; A native sound interrupt can take several milliseconds. Allow room for it
; when starting before the frame IRQ, and for the copy itself after the IRQ.
; Tick in the wait so an upload followed by a border wait never loses a wrap.
wait_for_copy:
    ld ix,0
.poll:
    call hlib_pace_tick
    ld hl,(pace_state)
    ld a,h
    or a
    ret nz                   ; raster 256..310, after the frame IRQ
    ld a,l
    cp 4
    ret c
    cp 251
    ret nc
    sub 176
    cp 45                    ; raster 176..220, including the longest sound ISR
    ret c
    dec ix
    ld a,ixh
    or ixl
    jr nz,.poll
    ret                      ; same bounded fallback for a missing raster clock

; Each page flag has one bit per 32 bytes of the packed work image. Clear
; only the strips touched last time. The stack returns to private RAM before
; interrupts resume. Even a completely occupied page holds DI for one burst.
clear_work:
    ld (clear_sp+1),sp
    ld h,$40
    ld de,0
.page:
    ld b,high dirty_pages
    ld c,h
    ld a,(bc)
    or a
    jp z,clear_next_page
    ld l,a
    xor a
    ld (bc),a
    ld b,l
    di
    DUP 7, chunk
    bit chunk,b
    jr z,1f
    ld l,(chunk+1)*32
    ld sp,hl
    DUP 16
    push de
    EDUP
1:
    EDUP
    inc h                    ; the last chunk ends at the next page boundary
    bit 7,b
    jr z,clear_sp
    ld l,0
    ld sp,hl
    DUP 16
    push de
    EDUP
clear_sp:
    ld sp,0
    ld a,(copy_caller)
    cp $a1
    jr z,clear_page_check
    ei
    jr clear_page_check
clear_next_page:
    inc h
clear_page_check:
    bit 7,h
    jp z,clear_work.page
    ret

; HL is the first packed byte of a row, at most sixteen bytes wide. The
; lookup marks both end chunks. Only an end beyond $ff touches the next page.
; AF and C are scratch. Keep the caller's row pointer.
mark_strip:
    push hl
    ld c,h
    ld a,l
    cp 241
    ld h,high dirty_masks
    ld a,(hl)
    ld h,high dirty_pages
    ld l,c
    jr c,.mark
    inc l
    set 0,(hl)
    dec l
.mark:
    or (hl)
    ld (hl),a
    pop hl
    ret

compose_figures:
    xor a
    ld hl,active_tiles
    ld de,active_tiles+1
    ld bc,111
    ld (hl),a
    ldir
    ld a,strip_work
    call map_work
    inc a
    call map_upper
    call clear_work
    ld a,(copy_caller)
    cp $0d
    jp nz,.ending
    ld ix,$cb79
    bit 7,(ix)
    jr z,.scroll_actor
    ld hl,$9500
    ld a,(ix+1)
    or a
    jr z,.pick_frame
    ld l,$20
.pick_frame:
    ld a,(ix+5)
    or a
    jr z,.pick
    set 4,l
.pick:
    call small_figure
.scroll_actor:
    ld a,($f2b7)
    cp 7
    jr z,.shots
    ld ix,$f074
    bit 7,(ix)
    jr z,.shots
    ld a,(ix+4)
    cp 4
    call wide_figure
.shots:
    call xor_figures
    ld ix,$d941
    ld b,4
.actor:
    push bc
    bit 7,(ix)
    jr z,.skip_actor
    ld a,(ix+4)
    cp 5
    call wide_figure
.skip_actor:
    ld de,32
    add ix,de
    pop bc
    djnz .actor
.ending:
    ld a,(copy_caller)
    cp $a1
    jr z,.player
    ld ix,$a3a0
    ld b,8
.effect:
    push bc
    bit 7,(ix)
    jr z,.skip_effect
    ld a,(ix+11)
    and 3
    swapnib
    add a,$80
    ld l,a
    ld h,$c7
    call small_figure
.skip_effect:
    ld de,12
    add ix,de
    pop bc
    djnz .effect
.player:
    ld ix,$f2a8
    ld a,(ix+4)
    cp 5
    call wide_figure
    call hlib_pace_tick
    jp send_tiles

wide_figure:
    ld a,0
    jr c,.phase
    ld a,4
.phase:
    ld l,(ix+2)
    and 4
    ld e,a
    ld a,l
    and 3
    or e
    ld l,(ix+10)
    ld h,(ix+11)
    ld c,a
    ld a,16
    jr draw_shape
small_figure:
    ld a,(ix+2)
    and 3
    ld c,a
    ld a,8
draw_shape:
    ld (draw_width),a
    ld a,32
    call map_source
    ld b,l
    ld l,h
    ld h,0
    add hl,hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld a,b
    rrca
    rrca
    and 63
    add de,a
    ld a,(de)
    or a
    ret z
    ld e,32
    ld d,a
    mul d,e
    ld hl,$1000
    add hl,de
    ld a,c
    add a,a
    add a,a
    add hl,a
    ld a,(hl)
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld b,(hl)
    push af
    push bc
    push de
    ld a,parity_work
    call map_source
    ld l,(ix+8)
    ld h,(ix+9)
    ld de,$1000-$b600
    add hl,de
    ld a,(draw_width)
    rrca
    rrca
    ld c,a                    ; native bytes wide
    push hl
    push bc
    call mark_row
    pop bc
    pop hl
    ld a,b
    cp 17
    jr c,.last_row
    push bc
    push hl
    ld de,16*36
    add hl,de
    call mark_row
    pop hl
    pop bc
.last_row:
    ld d,b
    dec d
    ld e,36
    mul d,e
    add hl,de
    call mark_row
    pop de
    pop bc
    pop af
    call map_source
    push de
    ld l,(ix+8)
    ld h,(ix+9)
    ld de,-$b600
    add hl,de
    add hl,hl
    add hl,hl
    ld de,$4000
    add hl,de
    ex de,hl
    pop hl
    ; DE reads packed atlas pixels. HL points into the composed sprite image.
    ; A zero nibble preserves its destination nibble using erase_keys[C].
    ex de,hl
    ld iyl,b
    ld b,erase_keys/256
    ld a,(draw_width)
    cp 8
    ld a,low draw_eight
    jr z,.width
    ld a,low draw_sixteen
.width:
    ld (row_jump+1),a
draw_shape_row:
    ld a,h
    cp $40
    jp c,draw_shape_skip
    cp $80
    ret nc
    call mark_strip
row_jump:
    jp draw_sixteen
    ALIGN 256
draw_sixteen:
    DUP 2, block
    IF block == 1
draw_eight:
    ENDIF
    DUP 8
    ld a,(de)
    inc de
    or a
    jr z,1f
    ld c,a
    ld a,(bc)
    and (hl)
    or c
    ld (hl),a
1:  inc hl
    EDUP
    EDUP
    ASSERT high draw_eight == high draw_sixteen
    ld a,(draw_width)
    neg
    add a,144
    add hl,a
    dec iyl
    jp nz,draw_shape_row
    ret
draw_shape_skip:
    ld a,(draw_width)
    add de,a
    ld a,144
    add hl,a
    dec iyl
    jp nz,draw_shape_row
    ret

map_source:
    ld (irq_source+3),a
    nextreg $50,a
    ret
map_upper:
    ld (irq_upper+3),a
    nextreg $53,a
    ret
map_work:
    ld (irq_work+3),a
    nextreg $52,a
    ret

xor_figures:
    ld a,parity_work
    call map_work
    ld iy,touched
    ld ix,$eeee
    ld b,16
.shot:
    push bc
    bit 7,(ix)
    jr z,.advance
    ld l,(ix+7)
    ld h,(ix+8)
    ld e,(ix+4)
    ld d,(ix+5)
    ld c,1
    call add_xor
.advance:
    ld de,9
    add ix,de
    pop bc
    djnz .shot
    ld a,($ef9f)
    or a
    jr z,.fold
    ld hl,($efa2)
    ld de,($efa0)
    ld c,2
    call add_xor
.fold:
    ld (iy),0
    ld (iy+1),0
    ld a,strip_work
    call map_work
    ld a,parity_work
    call map_source
    ld iy,touched
.fold_byte:
    ld l,(iy)
    ld h,(iy+1)
    ld a,h
    or l
    ret z
    inc iy
    inc iy
    res 6,h                   ; matching parity byte now in slot zero
    set 4,h
    call mark_cell
    res 4,h
    ld b,(hl)
    ld (hl),0
    ld a,b
    or a
    jr z,.fold_byte
    push hl
    ld de,$b600
    add hl,de
    ld a,(hl)
    and b
    ld c,a
    pop hl
    add hl,hl
    add hl,hl
    set 6,h
    push bc
    call mark_strip
    pop bc
    ; Odd XOR bits remove the earlier owner. A surviving native ink bit
    ; becomes black. A surviving hole exposes the original ULA paper.
    DUP 4
    ld a,(hl)
    sla b
    jr nc,1f
    and $0f
1:  sla c
    jr nc,2f
    or $10
2:  sla b
    jr nc,3f
    and $f0
3:  sla c
    jr nc,4f
    or 1
4:  ld (hl),a
    inc hl
    EDUP
    jp .fold_byte

add_xor:
    push hl
    ld hl,$4000-$b600
    add hl,de
    ex de,hl
    pop hl
    ld b,8
.row:
    push bc
    push de
.byte:
    ld a,d
    cp $40
    jr c,.next
    cp $50
    jr nc,.next
    ld a,(hl)
    or a
    jr z,.next
    ex de,hl
    xor (hl)
    ld (hl),a
    ld (iy),l
    ld (iy+1),h
    inc iy
    inc iy
    ex de,hl
.next:
    inc hl
    inc de
    dec c
    jr nz,.byte
    pop de
    ld a,36
    add de,a
    pop bc
    djnz .row
    ret

mark_row:
    ld b,c
.loop:
    call mark_cell
    inc hl
    djnz .loop
    ret
mark_cell:
    ld a,h
    and $f0
    cp $10
    ret nz
    ld a,(hl)
    cp 112
    ret nc
    push hl
    ld l,a
    ld h,active_tiles/256
    ld (hl),1
    pop hl
    ret

send_tiles:
    xor a
    ld (tile_count),a
    ld hl,attributes
    ld (attr_ptr+1),hl
    ld ix,active_tiles
    ld iy,$4010              ; four hidden native byte columns on the left
    ld b,7
    ld de,$6020               ; sprite coordinate Y, X (border offset included)
.band:
    push bc
    push de
    ld b,16
.tile:
    push bc
    push de
    ld a,(ix)
    inc ix
    or a
    jp z,.empty
    push iy
    pop hl
    ld bc,137
    xor a
    ld d,16
.test_row:
    DUP 7
    or (hl)
    inc hl
    EDUP
    or (hl)
    jr nz,.occupied
    add hl,bc
    dec d
    jr nz,.test_row
    jr .empty
.occupied:
    pop de                    ; recover this tile's screen coordinates
    push de
    call emit_tile
.empty:
    ld bc,8
    add iy,bc
    pop de
    ld a,e
    add a,16
    ld e,a
    pop bc
    djnz .tile_jump
    pop de
    ld a,d
    add a,16
    ld d,a
    ld bc,2176
    add iy,bc
    pop bc
    dec b
    jp nz,.band
    ret
.tile_jump:
    jp .tile

emit_tile:
    ld a,(tile_count)
    cp 64
    ret nc
    push de
    ; Hardware's 4bpp pattern number is (attribute 3 low six bits) * 2 + N6.
    ld c,a
    ld a,(db_state)
    add a,a
    add a,c
    rrca                     ; bit 7 selects the second 4bpp half
    ld bc,$303b
    out (c),a
    push iy
    pop hl
    ld de,136
    ld c,$5b
    DUP 16
    DUP 8
    outi
    EDUP
    add hl,de
    EDUP
    pop de
attr_ptr:
    ld hl,attributes
    ld (hl),e
    inc hl
    ld (hl),d
    inc hl
    ld a,e
    cp 32                      ; x wrapped for the two rightmost columns
    ld a,0
    adc a,0
    ld (hl),a
    inc hl
    ld a,(tile_count)
    ld c,a
    inc a
    ld (tile_count),a
    ld a,(db_state)
    add a,a
    add a,c
    rrca
    ld c,a
    and 63
    or $c0
    ld (hl),a
    inc hl
    ld a,c
    and $80
    rrca
    or $80
    ld (hl),a
    inc hl
    ld (attr_ptr+1),hl
    ret
    INCLUDE "lib/hlib_pace.asm"
    INCLUDE "lib/hlib_commit.asm"
    ALIGN 256
active_tiles: ds 256
erase_keys:
    DUP 256
    db (15 & ((($-erase_keys) & 15) == 0)) | (240 & ((($-erase_keys) & 240) == 0))
    EDUP
dirty_masks:
    DUP 256, offset
    db (1 << (offset / 32)) | (1 << (((offset+15) & 255) / 32))
    EDUP
dirty_pages: ds $81          ; indexed by work address high byte $40..$7f, plus guard
pace_state: ds 26
db_state: db 0,0
draw_width: db 0
caller_speed: db 0
irq_fetches: db 0
copy_caller: db 0
tile_count: db 0
attributes: ds 64*5
touched: ds 2*(16*8+2*8+1)
    ASSERT $ < $3d3d
    ORG $3d3d
figure_irq:
    push af
    push bc
    push de
    push hl
    call hlib_pace_hold
    nextreg $50,$ff
    nextreg $52,10
    nextreg $53,11
    HLIB_SPEED_OUT_A caller_speed
    ld a,r
    ld (irq_start+1),a
    call $8181
    di
    ld a,r
irq_start:
    sub 0
    sub 4
    ld hl,irq_fetches
    add a,(hl)
    ld (hl),a
    ; Only the native ISR runs on the caller's clock. Resume the 28 MHz hook.
    nextreg 7,3
    call hlib_pace_resume
irq_source:
    nextreg $50,$ff
irq_work:
    nextreg $52,10
irq_upper:
    nextreg $53,11
    pop hl
    pop de
    pop bc
    pop af
    ei
    reti
    ORG $3e00
    ds 257,$3d

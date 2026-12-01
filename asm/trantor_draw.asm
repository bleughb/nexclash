; Work page 30 in slot 4. Slot 0 is borrowed only inside a gate. The IM2
; survey found no slot-0 accesses. The original buffers remain in slot 3.
; Pages 32..37 cover byte addresses $6000..$77ff at eight samples per byte.
; The larger object's private $caa0 save aliases $7600 in the label plane.
mark_row:
        ld a,h
        sub $64
        cp 16
        ret nc
        and 14
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,l
        and 31
        srl a
        or e
        ld e,a
        ld d,0
        push hl
        ld hl,dirty
        add hl,de
        ld (hl),1
        pop hl
        ret

map_row:
        ld a,h
        cp $ca
        jr c,.plane
        ld de,$caa0-$7600
        or a
        sbc hl,de
.plane: ld a,h
        sub $60
        srl a
        srl a
        add a,32
        nextreg $50,a
        ld (mapped),a
        ld a,h
        and 3
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ret

large_begin:
        ld a,(ix+16)             ; low byte of the saved object IX
        call object_number
        ld (mask_owner),a
        ld e,a
        ld d,0
        ld hl,owner_colours+1
        add hl,de
        push hl
        ld l,(ix+16)
        ld h,(ix+17)
        ld de,10
        add hl,de
        ld l,(hl)
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,$eef7+4           ; fifth byte of the original five-byte frame record
        add hl,de
        ld l,(hl)
        ld h,high ink_table
        ld a,(hl)
        pop hl
        ld (hl),a
        ret
large_end:
        ld a,2
        ld (mask_owner),a
        ret
object_number:
        sub $b8
        ld e,a
        ld d,0
        ld hl,object_numbers
        add hl,de
        ld a,(hl)
        ret

        MACRO POSE_BYTE offset,table,reverse
        ld c,(ix+offset)
        IF reverse
        ld b,$60
        ld a,(bc)
        ld c,a
        ENDIF
        ld b,table
        ld a,(bc)
        cpl
        or c
        call nz,paint_pose_byte
        IF reverse
        dec hl
        ELSE
        inc hl
        ENDIF
        ENDM

pose_bytes EQU $9b00
paint_right:
        ld de,paint_right_row
        jr paint_pose
paint_left:
        ld de,paint_left_row
paint_pose:
        call tick_if_open
        ld (.row+1),de
        call stage_pose
        push hl
        call paint_from_atlas
        pop hl
        ret c
        ld b,64
.loop:  push bc
        push hl
.row:   call paint_right_row
        pop hl
        ld de,32
        add hl,de
        ld de,5
        add ix,de
        pop bc
        djnz .loop
        ret
paint_right_row:
        POSE_BYTE 0,$ae,0
        POSE_BYTE 1,$ae,0
        POSE_BYTE 2,$af,0
        POSE_BYTE 3,$af,0
        POSE_BYTE 4,$af,0
        ret
paint_left_row:
        POSE_BYTE 0,$af,1
        POSE_BYTE 1,$af,1
        POSE_BYTE 2,$af,1
        POSE_BYTE 3,$ae,1
        POSE_BYTE 4,$ae,1
        ret
paint_pose_byte:
        push hl
        push ix
        ld b,c
        ld c,a
        ld a,(mask_owner)
        call write_mask
        pop ix
        pop hl
        ret

shield_byte:
        push de
        call mark_row
        call map_row
        pop de
        ld a,e
        sub 2
        add hl,a
        ld (hl),17
        ret
wipe_byte:
        ld a,d
        cpl
        ld c,a
        ld b,0
        xor a
write_mask:
        ld ixh,a
        ld a,c
        or a
        ret z
        call mark_row
        call map_row
        ; Slot 0 now points at the live samples. Uncovered bits already
        ; hold the right owner. No save surface or change flag is needed.
        ld d,ixh
        DUP 8
        rlc b
        ld a,d
        adc a,0
        rlc c
        jr nc,1f
        ld (hl),a
1:      inc hl
        EDUP
        ret

paint_object:
        call tick_if_open
        ; $ff01 holds the game's fully shifted object. Each row of this
        ; native XOR rectangle visits a different set of bitmap bytes.
        push hl
        ld a,(ix+2)
        call object_number
        ld (xor_owner),a
        ld e,a
        ld d,0
        ld hl,owner_colours+1
        add hl,de
        ld a,($ec62)
        ld e,a
        ld d,high ink_table
        ld a,(de)
        ld (hl),a
        ld l,(ix+2)
        ld h,(ix+3)
        ld de,11
        add hl,de
        ld a,(hl)
        inc a
        ld (.width+1),a
        inc hl
        ld c,(hl)
        pop hl
        ld de,$ff01
.width: ld b,0
        push hl
.byte:  ld a,(de)
        or a
        jr z,.skip
        push bc
        push de
        push hl
        call toggle
        pop hl
        pop de
        pop bc
.skip:  inc de
        inc hl
        djnz .byte
        pop hl
        push de
        ld de,32
        add hl,de
        pop de
        dec c
        jr nz,.width
        ret

toggle_particle:
        ; The native mask address is $f302 + x%8. One bit changes.
        ld b,a
        xor (hl)
        and b
        ld c,a
        ld a,(ix+1)
        cp 128
        jr nc,.outside
        ; A byte per pixel, one 8K page per 32 rows. The native walker
        ; has already checked this entry's enable bit.
        ld h,a
        ld l,(ix+0)
        and $70
        ld e,a
        ld a,l
        swapnib
        and 15
        or e
        ld e,a
        ld d,0
        push hl
        ld hl,dirty
        add hl,de
        ld (hl),1
        pop hl
        ld a,h
        and $1f
        ld e,a
        ld a,h
        xor e
        rlca
        rlca
        rlca
        add a,33
        ld h,e
        nextreg $50,a
        ld d,a
        jr .toggle
.outside:
        push de
        call mark_row
        call map_row
        pop de
        ld a,e
        sub 2
        add hl,a
        ld a,(mapped)
        ld d,a
.toggle:ld e,(hl)
        ld a,e
        and $fe
        ld b,a
        ld a,d
        add a,42
        nextreg $50,a
        ld a,b
        cp 14
        jr z,.undo
        ld (hl),e
        ld a,c
        neg
        ld a,14
        adc a,0
        jr .write
.undo:  ld a,(hl)
.write: ld e,a
        ld a,d
        nextreg $50,a
        ld (hl),e
        ret
toggle: ld b,a
        xor (hl)
        ld c,a
        call mark_row
        call map_row
        ld a,(xor_owner)
        ; The underlay uses six pages per painter. Access both pages
        ; together for the whole byte, including partially covered rows.
        ld ixl,a
        ld e,a
        add a,a
        add a,e
        ld e,a
        ld a,(mapped)
        add a,e
        jp xor_pair
restore_rows:
        ; HL=save, DE=bitmap. The packed save advances five, bitmap 32.
        ld bc,0
        ld (src_skip),bc
        ld bc,27
        ld (dst_skip),bc
        jr transfer
transfer_rows:
        ld bc,27
        ld (src_skip),bc
        ld bc,0
        ld (dst_skip),bc
transfer:
        call tick_if_open
        ld (copy_src),hl
        ld (copy_dst),de
        ld b,64
.row:   push bc
        ; Five adjacent bitmap bytes have forty owner samples. Map them
        ; once on ordinary rows. A row straddling an 8K window uses the
        ; individual byte path, so no access falls through into slot 1.
        ld hl,(copy_src)
        call crosses_page
        jr c,.split
        ld hl,(copy_dst)
        call crosses_page
        jr c,.split
        call mark_row
        inc hl
        inc hl
        call mark_row
        inc hl
        inc hl
        call mark_row
        inc hl
        push hl
        ; Map the source into slot 5 and the destination into slot 0.
        ; Work executes in slot 4. IM2 uses neither temporary mapping.
        ld hl,(copy_src)
        push hl
        call map_row
        ld a,(mapped)
        nextreg $55,a
        set 7,h
        set 5,h
        push hl
        ld hl,(copy_dst)
        call map_row
        ex de,hl
        pop hl
        call forty_samples
        nextreg $55,5
        pop hl
        ld de,5
        add hl,de
        ld (copy_src),hl
        pop hl
        ld (copy_dst),hl
        jr .advance
.split: ld b,5
.byte:  push bc
        ld hl,(copy_src)
        inc hl
        ld (copy_src),hl
        dec hl
        call map_row
        ld de,samples
        ld bc,8
        ldir
        ld hl,(copy_dst)
        inc hl
        ld (copy_dst),hl
        dec hl
        call mark_row
        call map_row
        ex de,hl
        ld hl,samples
        ld bc,8
        ldir
        pop bc
        djnz .byte
.advance:
        ld hl,(copy_src)
        ld de,(src_skip)
        add hl,de
        ld (copy_src),hl
        ld hl,(copy_dst)
        ld de,(dst_skip)
        add hl,de
        ld (copy_dst),hl
        pop bc
        dec b
        jp nz,.row
        ret

; Carry if the last four bytes would be in the following owner page.
crosses_page:
        ld a,h
        and 3
        cp 3
        ccf
        ret nc
        ld a,$fb
        cp l
        ret
forty_samples:
        DUP 40
        ldi
        EDUP
        ret

scene_attrs:
        ld hl,$6100
        ld de,scenery_attrs
        ld bc,512
        ldir
        ld a,1
        ld (use_scenery),a
        ret

copy_screen_cpu:
        nextreg $50,14
        ld hl,$4000
        ld de,0
        ld bc,6912
        ldir
restore_attrs:
        ld a,(use_scenery)
        or a
        jr z,.screen
        ld hl,scenery_attrs
        ld de,$1900
        ld bc,512
        ldir
        xor a
        ld (use_scenery),a
.screen:ld a,(border_mode)
        or a
        jr nz,enable_panel_split
        nextreg $69,$40
        ret

; The Copper changes the ULA screen in the right border. Rows 0..63
; always read the game bitmap AND attributes, including mid-frame stores.
; The five instructions repeat from line zero. Start with bank 5 selected.
enable_panel_split:
        ld a,(panel_split)
        or a
        ret nz
        inc a
        ld (panel_split),a
        nextreg $62,0
        nextreg $61,0
        ld hl,panel_program
        ld b,panel_end-panel_program
.load:  ld a,(hl)
        nextreg $63,a
        inc hl
        djnz .load
        nextreg $62,$c0
        ret
panel_program:
        db $d0,63, $69,$40       ; after row 63 select the finished playfield
        db $d0,191,$69,0        ; after row 191 return to the live panel
        db $ff,$ff
panel_end:
panel_split: db 0

show_owners:
        call tick_if_open
        ld a,(border_mode)
        or a
        call z,copy_screen_cpu
        xor a
        ld (tile_id),a
        ld (send_count),a
        ld hl,$6400
.tile:  ld (owner_base),hl
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,dirty
        add hl,de
        ld a,(hl)
        or a
        jr z,.next
        ld (hl),0
        call atlas_lookup
        call nc,pack_owners
.next:  ld hl,(owner_base)
        inc hl
        inc hl
        ld a,(tile_id)
        inc a
        cp 128
        jp z,publish_border
        ld (tile_id),a
        and 7
        call z,tick_if_open
        ld a,(tile_id)
        and 15
        jr nz,.tile
        ld de,480
        add hl,de
        jr .tile

pack_owners:
        ; A grid tile lies wholly inside one 8K ownership page. Each row
        ; begins 256 samples after the last. Its colours change at row 8.
        ld hl,owner_colours
        ld de,right_colours
        ld bc,18
        ldir
        ld hl,(owner_base)
        ld a,l
        and 31
        ld e,a
        ld a,h
        sub $64
        ld d,32
        push hl
        ld l,e
        ld h,0
        ld e,a
        mul d,e
        add hl,de
        ld de,$6100
        add hl,de
        ld (attr_ptr),hl
        pop hl
        call map_row
        ld de,packed
        ld ixh,0
        call pack_half
        call pack_half
        ld a,ixh
        ld (used),a
        ld a,(border_mode)
        or a
        jp nz,stage_tile
        ld a,ixh
        or a
        jp nz,publish
        ld a,(tile_id)
        nextreg $34,a
        nextreg $38,0
        ret

right_colours EQU $9900
pack_half:
        push hl
        push de
        ld hl,(attr_ptr)
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld b,high ink_table
        ld hl,owner_colours+15
        ld d,a
        ld a,(bc)
        ld (hl),a
        inc b
        ld a,(bc)
        dec hl
        ld (hl),a
        ld c,d
        ld a,(bc)
        ld (right_colours+14),a
        dec b
        ld a,(bc)
        ld (right_colours+15),a
        ld hl,(attr_ptr)
        ld de,32
        add hl,de
        ld (attr_ptr),hl
        pop de
        pop hl
        ld a,8
.row:   push af
        push hl
        ld b,high owner_colours
        DUP 2, half
        IF half
        ld b,high right_colours
        ENDIF
        xor a
        DUP 8
        or (hl)
        inc l
        EDUP
        or a
        jr nz,1f
        DUP 4
        ld (de),a
        inc de
        EDUP
        jp 2f
1:      ld a,l
        sub 8
        ld l,a
        DUP 4
        ld c,(hl)
        inc l
        ld a,(bc)
        swapnib
        ld ixl,a
        ld c,(hl)
        inc l
        ld a,(bc)
        or ixl
        ld (de),a
        inc de
        or ixh
        ld ixh,a
        EDUP
2:
        EDUP
        pop hl
        inc h
        pop af
        dec a
        jp nz,.row
        ret

finish_screen:
        ld hl,shown_kind
        ld de,shown_kind+1
        xor a
        ld (hl),a
        ld bc,127
        ldir
        ld a,(border_mode)
        or a
        call nz,wait_border
        nextreg $62,0
        xor a
        ld (panel_split),a
        nextreg $69,0
        call hide_all
        ld a,32
.page:  nextreg $50,a
        ld hl,0
        ld (hl),0
        ld de,1
        ld bc,8191
        ldir
        inc a
        cp 38
        jr nz,.page
        ret

mapped: db 0
xor_owner: db 0
mask_owner: db 2
copy_src: dw 0
copy_dst: dw 0
src_skip: dw 0
dst_skip: dw 0
samples: ds 40
use_scenery: db 0
owner_base: dw 0
attr_ptr: dw 0
used: db 0
dirty: ds 128
scenery_attrs EQU $9000          ; border renderer, disjoint in use from particle trial
        ALIGN 256
owner_colours:
        db 0,0,1,15,1,15,1,15,1,15,1,15,1,15,1,15,1,15
outer_state: dw 0

border_mode: db 0               ; 1=inactive shadow, 2=legacy CPU copy, 0=immediate trial
pending: ds 128
cache_address:
        ld a,(tile_id)
        rlca
        rlca
        and 1
        add a,38
        nextreg $50,a
        ld a,(tile_id)
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ret
stage_tile:
        ld a,(used)
        or a
        jp z,stage_hide
        call cache_address
        push hl
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,shown_kind
        add hl,de
        ld a,(hl)
        ld (hl),2
        pop hl
        cp 2
        jr nz,.write
        push hl
        ld de,packed
        ld b,128
.compare:
        ld a,(de)
        cp (hl)
        jr nz,.changed
        inc hl
        inc de
        djnz .compare
        pop hl
        ret
.changed:
        pop hl
.write: ex de,hl
        ld hl,packed
        ld bc,128
        ldir
        ld a,2
        jp stage_send

stage_hide:
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,shown_kind
        add hl,de
        ld a,(hl)
        ld (hl),0
        or a
        ret z
        ld a,1
        jp atlas_mark

; Line 257 is in the vertical border. Compare both parts of the raster.
; The loop leaves interrupts enabled when the original caller enabled them.
wait_border:
        ld bc,$243b
.wait:  ld a,$1f
        out (c),a
        inc b
        in a,(c)
        dec b
        cp 1
        jr nz,.wait
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        jr z,.wait
        ret

publish_border:
        ld a,(border_mode)
        or a
        ret z
        cp 2
        jr nz,.flip
        call wait_border
        call copy_screen_cpu
        jr .upload
.flip:  call tick_if_open
        call wait_hidden
        call tick_if_open
        call prepare_shadow
        call enable_panel_split
.upload:ld hl,pending
        ld b,128
.scan:  ld a,(hl)
        or a
        jr z,.next
        ld c,a
        ld (hl),0
        ld a,128
        sub b
        ld (tile_id),a
        dec c
        jr nz,.send
        nextreg $34,a
        nextreg $38,0
        jr .next
.send:  push hl
        push bc
        dec c
        jr nz,.atlas
        call cache_address
        jr .publish
.atlas: ld a,(tile_id)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,atlas_pending
        add hl,de
        ld a,(hl)
        nextreg $50,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
.publish:
        call publish_from
        pop bc
        pop hl
.next:  inc hl
        djnz .scan
        ret
publish_end:

; A player tile may contain an enemy, shield, particle, or wipe. Select
; the prepared window only when the live ownership plane matches exactly.
atlas_lookup:
        ld a,(border_mode)
        or a
        ret z
        ld hl,(owner_base)
        call map_row
        ld (atlas_live),hl
        ; Empty dirty tiles include restored rectangles and transparent pose margins.
        ld b,16
.blank: push hl
        xor a
        DUP 16
        or (hl)
        inc l
        EDUP
        pop hl
        or a
        jr nz,.paint
        inc h
        djnz .blank
        call stage_hide
        scf
        ret
.paint: ld a,($fba8)
        cp 18
        jp nc,atlas_miss
        add a,a
        add a,a
        add a,88
        ld c,a
        ld a,($fb4c)
        or a
        jr z,.face
        inc c
        inc c
.face:  ld hl,($fb80)
        ld a,l
        and 31
        ld b,a
        ld hl,(owner_base)
        ld a,l
        and 31
        sub b
        inc a
        cp 6
        jp nc,atlas_miss
        cp 3
        jr c,.half
        sub 3
        inc c
.half:  ld b,10
        ld d,b
        ld e,a
        mul d,e
        ld a,e
        ld (atlas_strip+1),a
        ld a,c
        ld (atlas_page),a
        ld de,($fb80)
        or a
        sbc hl,de
        ld de,528
        add hl,de
        ld a,h
        cp 10
        jp nc,atlas_miss
        add hl,hl
        add hl,hl
        add hl,hl
        ld l,h
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (atlas_pixel_offset),hl
        add hl,hl
        ld de,(atlas_strip)
        add hl,de
        ex de,hl
        ld hl,(atlas_live)
        ld a,(mapped)
        ld c,a
        ld a,(atlas_page)
        call atlas_compare
        jr nz,atlas_miss
        ld a,(tile_id)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,atlas_pending
        add hl,de
        ld bc,(atlas_strip)
        push hl
        ld hl,(atlas_pixel_offset)
        add hl,bc
        ld bc,$600
        add hl,bc
        ex de,hl                  ; DE = packed pattern address
        pop hl
        ld a,(atlas_page)
        cp (hl)
        ld (hl),a
        inc hl
        jr nz,.changed
        ld a,(hl)
        cp e
        jr nz,.changed
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr nz,.changed
        push hl
        ld a,(tile_id)
        ld l,a
        ld h,high shown_kind
        ld a,(hl)
        pop hl
        cp 3
        scf
        ret z
.changed:
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,(tile_id)
        ld l,a
        ld h,high shown_kind
        ld (hl),3
        ld a,3
stage_send:
        ld hl,send_count
        inc (hl)
atlas_mark:
        ld hl,pending
        ld e,a
        ld a,(tile_id)
        add a,l
        ld l,a
        jr nc,.store
        inc h
.store: ld (hl),e
        scf
        ret
atlas_miss:
        or a
        ret
atlas_end:
shown_kind EQU $9800
atlas_live: dw 0
atlas_page: db 0
atlas_strip: dw 0
atlas_pixel_offset: dw 0
atlas_pending EQU $a000-384     ; unused upper end of work page, border modes only

; The Copper returns to bank 5 after the last playfield pixel. Fill bank 7
; while it is inactive; LDI groups let the native beeper interrupt each byte.
prepare_shadow:
        nextreg $50,14
        ld hl,$4800
        ld de,$0800
        ld a,128
        call copy_groups
        ld hl,$5900
        ld a,(use_scenery)
        or a
        jr z,.attrs
        xor a
        ld (use_scenery),a
        ld hl,scenery_attrs
.attrs: ld de,$1900
        ld a,16
copy_groups:
        DUP 32
        ldi
        EDUP
        dec a
        jr nz,copy_groups
        ret
prepare_end:

; The Copper selects the complete surface in the right border of row 63.
; Issue the sprite-port writes while the playfield is hidden. Reserve two
; scanlines per upload, plus the normal interrupt's beeper and slot scan.
send_count: db 0
wait_hidden:
        ld a,(send_count)
        cp 38
        jr c,.calculate
        ld a,37
.calculate:
        add a,a
        ld e,a
        ld a,78
        sub e
        ld e,a                    ; latest offset from row 192
        ld bc,$243b
.poll:  ld a,$1e
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        ld h,a
        ld a,$1f
        out (c),a
        inc b
        in a,(c)
        dec b
        ld l,a
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        cp h
        jr nz,.poll
        or a
        ld a,l
        jr nz,.high
        sub 192
        jr c,.poll
        jr .check
.high:  add a,64
.check: cp e
        jr nc,.poll
        ret

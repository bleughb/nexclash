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

paint_right:
        POSE_BYTE 19,$ae,0
        POSE_BYTE 18,$ae,0
        POSE_BYTE 17,$af,0
        POSE_BYTE 16,$af,0
        POSE_BYTE 15,$af,0
        ret
paint_left:
        POSE_BYTE 19,$af,1
        POSE_BYTE 18,$af,1
        POSE_BYTE 17,$af,1
        POSE_BYTE 16,$ae,1
        POSE_BYTE 15,$ae,1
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
        ld c,a
        ld b,a
        ld a,16
        jr write_mask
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

toggle_object:
        or a
        ret z
        push hl
        push af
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
        pop af
        pop hl
        jr toggle
toggle_particle:
        push af
        ld a,14
        ld (xor_owner),a
        pop af
toggle: ld b,a
        xor (hl)
        ld c,a
        call mark_row
        call map_row
        ld a,(xor_owner)
        ; Six 8K pages for each object's underlying pixels.
        ld e,a
        add a,a
        add a,e
        ld e,a
        ld a,(mapped)
        add a,e
        ld (under_page),a
        ld d,8
.bit:   rlc c
        rlc b
        jr nc,.next
        ld e,(hl)
        ld a,e
        and $fe
        ld (prev_owner),a
        ld a,(xor_owner)
        ld ixl,a
        ld a,(prev_owner)
        cp ixl
        ld a,(under_page)
        nextreg $50,a
        jr z,.undo
        ld (hl),e
        ld a,c
        and 1
        or ixl
        ld e,a
        jr .write
.undo:  ld e,(hl)
.write: ld a,(mapped)
        nextreg $50,a
        ld (hl),e
.next:  inc hl
        dec d
        jr nz,.bit
        ret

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
        ld hl,(copy_src)
        push hl
        call map_row
        ld de,samples
        call forty_samples
        ld hl,(copy_dst)
        call map_row
        ex de,hl
        ld hl,samples
        call forty_samples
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
        ld a,(border_mode)
        or a
        call z,copy_screen_cpu
        xor a
        ld (tile_id),a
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
        call pack_owners
.next:  ld hl,(owner_base)
        inc hl
        inc hl
        ld a,(tile_id)
        inc a
        cp 128
        jp z,publish_border
        ld (tile_id),a
        and 15
        jr nz,.tile
        ld de,480
        add hl,de
        jr .tile

pack_owners:
        xor a
        ld (used),a
        ld de,packed
        ld hl,(owner_base)
        ld b,16
.row:   push bc
        push hl
        push de
        ; hl = bitmap byte. h-$64 is the attribute row.
        ld a,l
        and 31
        ld c,a
        ld a,h
        sub $64
        ld h,0
        ld l,a
        DUP 5
        add hl,hl
        EDUP
        ld b,0
        add hl,bc
        ld bc,$6100
        add hl,bc
        ld (attr_ptr),hl
        pop de
        pop hl
        push hl
        call owner_col_byte
        inc hl
        call owner_col_byte
        pop hl
        ld bc,32
        add hl,bc
        pop bc
        djnz .row
        ld a,(border_mode)
        or a
        jp nz,stage_tile
        ld a,(used)
        or a
        jp nz,publish
        ld a,(tile_id)
        nextreg $34,a
        nextreg $38,0
        ret

owner_col_byte:
        push hl
        push de
        ld hl,(attr_ptr)
        ld a,(hl)
        inc hl
        ld (attr_ptr),hl
        ld l,a
        ld h,high ink_table
        ld a,(hl)
        ld (owner_colours+15),a
        inc h
        ld a,(hl)
        ld (owner_colours+14),a
        pop de
        pop hl
        push hl
        push de
        call map_row
        pop de
        DUP 4
        ld c,(hl)
        inc hl
        ld b,high owner_colours
        ld a,(bc)
        swapnib
        ld ixh,a
        ld c,(hl)
        inc hl
        ld a,(bc)
        or ixh
        ld (de),a
        inc de
        ld c,a
        ld a,(used)
        or c
        ld (used),a
        EDUP
        pop hl
        ret

finish_screen:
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
under_page: db 0
prev_owner: db 0
xor_owner: db 0
mask_owner: db 2
copy_src: dw 0
copy_dst: dw 0
src_skip: dw 0
dst_skip: dw 0
samples: ds 40
object_numbers:
        db 4
        ds 13
        db 6
        ds 13
        db 8
        ds 13
        db 10
        ds 13
        db 12
use_scenery: db 0
owner_base: dw 0
attr_ptr: dw 0
used: db 0
dirty: ds 128
scenery_attrs: ds 512
        ALIGN 256
owner_colours:
        db 0,0,1,15,1,15,1,15,1,15,1,15,1,15,1,15,1,15
outer_state: dw 0

border_mode: db 0               ; 1=ordinary DMA, 2=CPU screen copy, 0=immediate trial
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
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,pending
        add hl,de
        ld (hl),1
        ld a,(used)
        or a
        ret z
        inc (hl)
        call cache_address
        ex de,hl
        ld hl,packed
        ld bc,128
        ldir
        ret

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
        jr nz,.dma
        call wait_border
        call copy_screen_cpu
        jr .upload
.dma:   nextreg $50,14
        ld hl,screen_dma
        ld bc,(dma_end-screen_dma)*256+$6b
        otir
        call wait_border
        ld a,$87
        out ($6b),a
        call restore_attrs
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
        call cache_address
        call publish_from
        pop bc
        pop hl
.next:  inc hl
        djnz .scan
        ret
screen_dma:
        db $83,$c3,$7d
        dw $4000,6912
        db $54,2,$50,2,$ad
        dw 0
        db $82,$cf
dma_end:

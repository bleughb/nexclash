; Heartbroken 48K. The game keeps the logical bitmap and attributes. The
; diagnostic uses the game's empty-tile ink/paper for non-scenery samples.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $386e
; 48K game: slot 6 = page 0, slots 4/5 = pages 4/5. The IM 1 wrapper preserves the paging.
        MACRO ENTER_WORK
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        nextreg $56,30
        ENDM
        MACRO EXIT_WORK
        nextreg $54,4
        nextreg $55,5
        nextreg $56,0
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

plot_start:
        ENTER_WORK
        pop af
        ld (game_speed),a
        call pace_begin
        nextreg $56,0
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,plot_end
        push hl
        ld hl,$5b00
        jp $e703

plot_end:
        push af
        push bc
        push de
        push hl
        nextreg $56,30
        IFDEF HB_PRESENT
        xor a                   ; every game store in this masked call is complete
        ld (locked),a
        inc a
        ld (refresh),a
        ENDIF
        ld a,(game_speed)
        nextreg 7,a
        ld hl,(pace_target)
        call hlib_pace_wait
        IFDEF HB_PRESENT
        xor a
        ld (plot_active),a
        ENDIF
        nextreg $56,0
        pop hl
        pop de
        pop bc
        pop af
        ret

; Keep the original 48K keyboard/FRAMES handler at game speed even while
; the foreground borrows turbo. No page switches inside the interrupt.
irq:
        push af
        push bc
        ld bc,$243b
        IFDEF HB_PRESENT
        in a,(c)
        push af                 ; resume an interrupted NextReg read at its own index
        ENDIF
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        IFDEF HB_PRESENT
        nextreg 7,3
        call irq_present
        ENDIF
        nextreg 7,0
        push hl
        ld hl,($5c78)
        inc hl
        ld ($5c78),hl
        ld a,h
        or l
        jr nz,.keys
        inc (iy+$40)
.keys:  push de
        call $02bf
        pop de
        pop hl
        pop af
        nextreg 7,a
        IFDEF HB_PRESENT
        pop af
        ld bc,$243b
        out (c),a
        ENDIF
        pop bc
        pop af
        ei
        ret

masked_gate:
        ENTER_WORK
        ld hl,18                ; 12 saved + exit trampoline + parent at original SP+4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        IFDEF HB_PRESENT
        ld a,1
        ld (locked),a
        ENDIF
        call masked
        EXIT_WORK
        ld ix,$5b00             ; displaced LD IX,nn
        jp $e750

save_gate:
        ENTER_WORK
        call save_map
        EXIT_WORK
        ld hl,$4000
        jp $e783
restore_gate:
        ENTER_WORK
        IFDEF HB_PRESENT
        ld a,1
        ld (locked),a
        ENDIF
        call restore_map
        EXIT_WORK
        ld hl,$9500
        IFDEF HB_PRESENT
        call $e790
        jp unlock
        ELSE
        jp $e790
        ENDIF

; Called at a game CALL, once for the whole character/string. Preserve A
; (the character) and the registers expected at the original print entry.
        MACRO PRINT_GATE name, ownerbase, original
name:   push af
        nextreg $56,30
        IF ownerbase == 4
        ld a,4
        ELSE
        ld a,($e5de)
        add a,ownerbase
        ENDIF
        add a,a
        ld (print_id),a
        nextreg $56,0
        pop af
        call original
        push af
        nextreg $56,30
        xor a
        ld (print_id),a
        nextreg $56,0
        pop af
        ret
        ENDM
        PRINT_GATE anim_gate,64,$fa59
        PRINT_GATE pickup_gate,96,$fa59
        PRINT_GATE bolt_gate,4,$f073

; PO-CHAR before LD A,8 / AND A. Its inner loop branches to $0BB7.
; Each aligned character occupies one tile. Most scenery prints touch
; a tile with no owned samples and can go straight to the original ROM.
char_gate:
        ld a,h
        cp $50
        jr nc,.resume
        nextreg $56,30
        ld a,(print_id)
        or a
        jr nz,.work
        push hl
        push bc
        ld a,h
        and 8
        rlca
        rlca
        rlca
        ld b,a
        ld a,l
        and $c0
        rrca
        rrca
        or b
        ld b,a
        ld a,l
        and 31
        srl a
        or b
        ld c,a
        ld b,0
        ld hl,active_tiles
        add hl,bc
        ld a,(hl)
        pop bc
        pop hl
        or a
        jr nz,.work
        nextreg $56,0
        jr .resume
.work:  ENTER_WORK
        IFDEF HB_PRESENT
        ld a,1
        ld (locked),a
        ENDIF
        IFDEF HB_PRESENT
        push bc
        push de
        push hl
        call hlib_debt_open
        pop hl
        pop de
        pop bc
        ENDIF
        call print_glyph
        IFDEF HB_PRESENT
        ld a,22                  ; work entry/exit at the caller's clock
        call hlib_debt_close
        ENDIF
        EXIT_WORK
.resume:
        ld a,8
        and a
        jp $0bab

        IFDEF HB_PRESENT
; The ROM finishes its attribute store (if any) before unwinding PO-CHAR.
char_end:
        push af
        nextreg $56,30
        push hl
        ld hl,print_count
        inc (hl)
        jr nz,.counted
        inc hl
        inc (hl)
.counted:
        pop hl
        xor a
        ld (locked),a
        inc a
        ld (refresh),a
        nextreg $56,0
        pop af
        pop hl
        pop bc
        dec c
        jp $0bd1
unlock: push af
        nextreg $56,30
        xor a
        ld (locked),a
        inc a
        ld (refresh),a
        nextreg $56,0
        pop af
        ret

; Title strip, direct attribute fills, and room attribute copy can
; span interrupts. Refresh every frame until the next producer completes.
refresh_strip:
        call direct_refresh
        ld de,$5be0
        jp $e6ab
refresh_title_clear:
        call direct_refresh
        ld hl,2
        jp $95f9
refresh_room_clear:
        call direct_refresh
        ld hl,2
        jp $de1a
refresh_attrs:
        call direct_refresh
        ld hl,$eb75
        jp $ff26
direct_refresh:
        push af
        nextreg $56,30
        ld a,2
        ld (refresh),a
        nextreg $56,0
        pop af
        ret

irq_present:
        push hl
        push de
        ld bc,$243b
        ld a,$56
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg $56,30
        ld a,(locked)
        or a
        jr nz,.out
        dec b
        ld a,$55
        out (c),a
        inc b
        in a,(c)
        push af
        call present
        pop af
        nextreg $55,a
.out:   pop af
        nextreg $56,a
        pop de
        pop hl
        ret
        ENDIF
rom_end:
        ASSERT rom_end+20 < $3d00
        IFNDEF HB_PRESENT
        SAVEBIN "hb_rom.bin",$386e,rom_end-$386e
        ENDIF

; Page 30 holds code and temporary state. Pages 32..35 hold the top 128
; scanlines as 128 contiguous 16x16 tiles. Pages 36..39 are the game save.
        ORG $c000
masked: ld de,$c685
        or a
        sbc hl,de
        ld a,2                  ; player
        jr z,.id
        add hl,de
        ld de,$b675
        or a
        sbc hl,de
        jr nz,.fixed
        ld a,($e5de)
        add a,32
        add a,a
        jr .id
.fixed: add hl,de
        ld de,$ba70
        or a
        sbc hl,de
        ld a,66
        jr z,.id
        add hl,de
        ld de,$e2e3
        or a
        sbc hl,de
        ld a,4                  ; rescue
        jr z,.id
        ld a,6                  ; explosion or zero-coverage eraser
.id:    ld (actor),a
        IFDEF HB_PRESENT
        xor a
        ld (colour_mode),a      ; masked: holes take saved paint
        ld a,($e72e)
        and 7
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,gallery_bands
        add hl,de
        ld (band+1),hl
        ENDIF
        ld hl,$5b00
        ld (imageptr),hl
        ld a,($e75e)
        ld (mask_offset+1),a
        ld a,($e72e)
        rrca
        rrca
        rrca
        and 31
        ld (first_x),a
        ld a,($e72f)
        neg
        add a,175
        ld (ypos),a
        ld a,($e752)
        ld (rows_left),a
.row:   ld a,(first_x)
        ld (xpos),a
        ld a,($e759)
        ld (cols_left),a
.col:   ld hl,(imageptr)
        ld b,(hl)
        inc hl
        ld (imageptr),hl
        dec hl
mask_offset: ld de,96
        add hl,de
        ld c,(hl)
        call row_address
        ld h,d
        ld l,e
        set 5,h                 ; same offset in source slot 5
        call write_row
        ld hl,xpos
        inc (hl)
        ld hl,cols_left
        dec (hl)
        jr nz,.col_loop
        ld hl,ypos
        inc (hl)
        ld hl,rows_left
        dec (hl)
        jp nz,masked.row
        jp publish
.col_loop: jp masked.col

; Returns DE at the row's live texels and maps its saved partner. Keeps BC.
row_address:
        ld a,(ypos)
        rlca
        rlca
        rlca
        and 3
        add a,32
        nextreg $54,a
        add a,4
        nextreg $55,a
        ld a,(xpos)
        srl a
        ld d,a
        ld a,(ypos)
        and $10
        or d
        or $80
        ld d,a
        ld a,(ypos)
        rlca
        rlca
        rlca
        rlca
        and $f0
        ld e,a
        ld a,(xpos)
        and 1
        rlca
        rlca
        rlca
        or e
        ld e,a
        ret

write_row:
        ld a,(actor)
        ld ixh,a
        ld ixl,0
        call owner_byte
        IFDEF HB_PRESENT
        ; IDs are retained even for identical colours. Packed colours have
        ; their own saved copy, since the same figure can have several inks.
        jp paint_row
        ELSE
        ld a,ixl
        or a
        ret z
        ; DE has advanced past the eight samples. Pack just this row
        ; into its 4bpp upload cache. Slot 5 can now leave the save plane.
        ex de,hl
        ld de,-8
        add hl,de
        push hl
        ld a,(ypos)
        and $70
        ld d,a
        ld a,(xpos)
        srl a
        or d
        ld e,a
        ld d,0
        ld hl,dirty
        add hl,de
        ld (hl),1
        ld a,e
        pop hl
        call cache_address
        ; DE = packed tile base; HL = native samples within the tile.
        ld a,l
        srl a
        or e
        ld e,a
        DUP 4
        call pack_pair
        EDUP
        ret

        ENDIF

; A=tile. Select its packed page and return its base in DE. Keep HL.
cache_address:
        ld e,a
        rlca
        rlca
        and 1
        add a,40
        nextreg $55,a
        ld a,e
        and 63
        srl a
        or $a0
        ld d,a
        ld e,0
        ; The tile number and its live page high byte have the same parity.
        bit 0,h
        ret z
        ld e,128
        ret
pack_pair:
        ld a,(hl)
        inc hl
        or a
        jr z,.left
        and 1
        inc a
        rlca
        rlca
        rlca
        rlca
.left:  ld c,a
        ld a,(hl)
        inc hl
        or a
        jr z,.right
        and 1
        inc a
.right: or c
        ld (de),a
        inc de
        ret

        INCLUDE "lib/hlib_pixel_ownership.asm"

; Copy glyph before slot 4 changes, including the case where a sprite
; graphic is in slot 4. Source glyphs are outside slot 6 on both recordings.
print_glyph:
        push hl
        ld hl,12
        add hl,sp
        ld c,(hl)
        inc hl
        ld b,(hl)
        pop hl
        ld a,(print_id)
        ld (actor),a
        IFDEF HB_PRESENT
        push bc
        push de
        push hl
        or a
        ld a,2                  ; scenery: holes use the old live colour
        jr z,.mode
        ; Read the original attribute through an alias. PO-ATTR applies
        ; ATTR-T and MASK-T after the glyph rows are written.
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $b8
        ld h,a
        nextreg $55,10
        ld de,($5c8f)
        ld a,(hl)
        xor e
        and d
        xor e
        ld e,a
        and $40
        rrca
        rrca
        rrca
        ld d,a
        ld a,e
        and 7
        or d
        jr nz,.ink
        ld a,8
.ink:   ld (ink_low+1),a
        ld a,1                  ; figure glyph: holes are transparent
.mode:  ld (colour_mode),a
        pop hl
        pop de
        pop bc
        ENDIF
        ld a,b
        ld (keep),a
        ld a,c
        ld (inverse),a
        ld a,l
        and 31
        ld (xpos),a
        ld a,h
        and 7
        ld b,a
        ld a,l
        rrca
        rrca
        and $38
        or b
        ld b,a
        ld a,h
        and $18
        rlca
        rlca
        rlca
        or b
        ld (ypos),a
        ex de,hl
        ld de,glyph
        ld bc,8
        ldir
        ld hl,glyph
        ld (imageptr),hl
        ld a,8
        ld (rows_left),a
.loop:  call row_address
        ld hl,(imageptr)
        ld a,(inverse)
        xor (hl)
        ld b,a
        inc hl
        ld (imageptr),hl
        ld a,(actor)
        or a
        jr z,.scenery
        ld c,b
        ld hl,zeroes
        jr .write
.scenery:
        ld a,(keep)
        cpl
        or b
        ld c,a
        ld b,0
        ld h,d
        ld l,e
.write: call write_row
        ld hl,ypos
        inc (hl)
        ld hl,rows_left
        dec (hl)
        jr nz,.loop
        jp publish

save_map:
        xor a
        jr transfer_map
restore_map:
        ld a,1
transfer_map:
        ld (restoring),a
        xor a
.loop:  ld (tile_id),a
        ld e,a
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld b,(hl)
        ld hl,saved_tiles
        add hl,de
        ld a,(hl)
        or b
        jr z,.next
        ld a,(restoring)
        or a
        jr nz,.load
        ld (hl),b
.load:  ld a,(tile_id)
        rlca
        rlca
        rlca
        and 3
        add a,32
        nextreg $54,a
        add a,4
        nextreg $55,a
        ld a,(tile_id)
        and 31
        or $80
        ld h,a
        ld l,0
        ld d,h
        set 5,d
        ld e,l
        ld a,(restoring)
        or a
        jr z,.copy
        ex de,hl
.copy:  ld bc,256
        ldir
        IFDEF HB_PRESENT
        ; Copy the packed colours in the same direction as the identity plane.
        ld a,(tile_id)
        ld h,a
        call cache_address
        ld a,(tile_id)
        rlca
        rlca
        and 1
        add a,42
        nextreg $54,a
        ld h,d
        ld l,e
        res 5,h
        ld a,(restoring)
        or a
        jr nz,.copy_colour
        ex de,hl
.copy_colour:
        ld bc,128
        ldir
        ENDIF
        ld a,(restoring)
        or a
        jr z,.next
        IFNDEF HB_PRESENT
        ld a,(tile_id)
        and 31
        or $80
        ld h,a
        ld l,0
        ld a,(tile_id)
        call cache_address
        ld b,128
.pack:  call pack_pair
        djnz .pack
        ENDIF
        ld a,(tile_id)
        call publish_tile
.next:  ld a,(tile_id)
        inc a
        cp 128
        jr nz,.loop
        ret

; A tile's 16x16 owner samples become a shared 4bpp hardware pattern.
; All 128 positions have a fixed slot. Empty tiles must hide the slot.
publish:
        ld hl,dirty
        ld b,128
.scan:  ld a,(hl)
        or a
        jr z,.next
        ld (hl),0
        push bc
        push hl
        ld a,128
        sub b
        call publish_tile
        pop hl
        pop bc
.next:  inc hl
        djnz .scan
        ret

publish_tile:
        ld (tile_id),a
        ld h,a                   ; low bit gives the packed half
        call cache_address
        ex de,hl
        ld (upload_addr),hl
        ld b,128
        xor a
.used:  or (hl)
        jr nz,.visible
        inc hl
        djnz .used
.visible:
        ld c,a
        ld a,(tile_id)
        IFNDEF HB_PRESENT
        nextreg $34,a
        ENDIF
        ld e,a
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld (hl),c
        IFDEF HB_PRESENT
        ld hl,pending
        add hl,de
        ld (hl),1
        ret

show_tile:
        ld (tile_id),a
        ld h,a
        call cache_address
        ld (upload_addr),de
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld c,(hl)
        nextreg $34,a
        ENDIF
        ld a,c
        or a
        jr nz,.upload
        nextreg $38,0
        ret
.upload:
        ld a,(tile_id)
        ; OUT 303B selects the 256-byte pattern; bit 7 selects its upper half.
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(upload_addr)
        ld bc,$805b
        otir
        ld a,(tile_id)
        nextreg $34,a
        and 15
        rlca
        rlca
        rlca
        rlca
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,(tile_id)
        and $70
        add a,32
        nextreg $36,a
        ld a,(tile_id)
        srl a
        or $c0
        nextreg $38,a
        ld a,(tile_id)
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ret
pace_begin:
        IFDEF HB_PRESENT
        ld a,1
        ld (plot_active),a
        ; IRQ writes only its cumulative counter. The foreground can read
        ; it atomically without disabling a game interrupt.
        ld hl,(irq_total)
        ld de,(irq_accounted)
        ld (irq_accounted),hl
        or a
        sbc hl,de
        call hlib_debt_add
        ld hl,(print_count)
        ld de,0
        ld (print_count),de
        ; Measured fast PO-CHAR gate, epilogue and dirty flag, 32/16 lines.
        ld a,h
        or a
        jr nz,.cap
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        jr .repay
.cap:   ld hl,$2000
.repay: call hlib_debt_add
        ENDIF
        ; Targets in 1/16 of a 228-T video line (standard NEX timing).
        ; Both draw shapes include the original shifted-image preparation.
        ld a,($e72e)
        and 7
        add a,a
        ld e,a
        ld d,0
        ld a,($e759)
        cp 2
        ld hl,pace_small
        jr z,.found
        ld hl,pace_large
.found: add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (pace_target),de
        jp hlib_pace_open

pace_large:
        dw 2743, 3243, 3745, 4246, 4747, 5248, 5750, 6251
pace_small:
        dw 910, 995, 1081, 1167, 1252, 1338, 1424, 1510
game_speed: db 0
pace_target: dw 0
HLIB_V_PACE: ds 26
HLIB_PACE_NL EQU 311
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"

actor: db 0
print_id: db 0
keep: db 0
inverse: db 0
xpos: db 0
first_x: db 0
ypos: db 0
rows_left: db 0
cols_left: db 0
imageptr: dw 0
tile_id: db 0
zeroes: ds 8
glyph: ds 8
active_tiles: ds 128
dirty: ds 128
saved_tiles: ds 128
restoring: db 0
upload_addr: dw 0
        IFDEF HB_PRESENT
        INCLUDE "heartbroken_paint.asm"
locked: db 0
refresh: db 2
plot_active: db 0
irq_start: dw 0
irq_total: dw 0
irq_accounted: dw 0
print_count: dw 0
pending: ds 128
; Heartbroken uses its normal logical screen at $4000. The ULA shows bank 7.
; During IM 1 no foreground store can run. Gate on a border line and copy
; the complete logical screen before publishing the pending hardware tiles.
present:
        ld a,(refresh)
        or a
        ret z
        call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp 192
        ret c
present_commit:
        ld (irq_start),hl
        ld a,(refresh)
        dec a
        jr nz,.copy
        ld (refresh),a
.copy:  nextreg $55,14
        ld hl,screen_dma
        ld bc,(screen_dma_end-screen_dma)*256+$6b
        otir
        ld hl,pending
        ld b,128
.scan:  ld a,(hl)
        or a
        jr z,.next
        ld (hl),0
        push hl
        push bc
        ld a,128
        sub b
        call show_tile
        pop bc
        pop hl
.next:  inc hl
        djnz .scan
        nextreg $69,$40         ; the 48K startup tail resets 7FFD after setup
present_done:
        ld a,(plot_active)
        or a
        ret nz                   ; the raster wait already includes this copy
        call hlib_line
        ld de,(irq_start)
        or a
        sbc hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(irq_total)
        add hl,de
        ld (irq_total),hl
        ret
screen_dma:
        db $83,$c3,$7d
        dw $4000,6912
        db $14,$10,$ad
        dw $a000
        db $82,$cf,$87
screen_dma_end:
        ENDIF
work_end:
        ASSERT work_end <= $d000
        IFNDEF HB_PRESENT
        SAVEBIN "hb_work.bin",$c000,work_end-$c000
        ENDIF

        ORG $d000
setup:
        IFDEF HB_PRESENT
        ; Prime the display before selecting the second ULA screen.
        nextreg $55,14
        ld hl,$4000
        ld de,$a000
        ld bc,6912
        ldir
        nextreg $55,5
        nextreg $69,$40
        ENDIF
        nextreg $43,$20
        IFDEF HB_PRESENT
        nextreg $40,0
        ld hl,ula_inks
        ld b,16
.palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .palette
        ELSE
        nextreg $40,1
        nextreg $41,0
        nextreg $40,2
        nextreg $41,$ff
        ENDIF
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        ret
        IFDEF HB_PRESENT
ula_inks: db 0,$02,$a0,$a2,$14,$16,$b4,$b6,0,$03,$e0,$e7,$1c,$1f,$fc,$ff
        ENDIF
setup_end:
        IFNDEF HB_PRESENT
        SAVEBIN "hb_setup.bin",setup,setup_end-setup
        ENDIF

; Kosmos 48K diagnostic. Adapted from the Heartbroken owner renderer.
; The logical ULA stays in bank 5. Bank 7 and the sprite tiles are presented together.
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
        xor a                   ; every game store in this masked call is complete
        ld (locked),a
        inc a
        ld (refresh),a
        ld a,(game_speed)
        nextreg 7,a
        ld hl,(pace_target)
        call hlib_pace_wait
        xor a
        ld (plot_active),a
        nextreg $56,0
        pop hl
        pop de
        pop bc
        pop af
        ret

; Service the 48K keyboard and FRAMES on IM 1. Preserve the interrupted speed.
irq:
        push af
        push bc
        ld bc,$243b
        in a,(c)
        push af                 ; resume an interrupted NextReg read at its own index
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 7,3
        call irq_present
        nextreg 7,0             ; speed: inside the hook: diagnostic keyboard scan at Sinclair speed, saved caller restored at exit
.keys_fast:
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
        pop af
        ld bc,$243b
        out (c),a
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
        ld a,1
        ld (locked),a
        call masked
        EXIT_WORK
        ld ix,$5b00             ; displaced LD IX,nn
        jp $e750

save_gate:
        ENTER_WORK
        call save_map
        EXIT_WORK
        ld hl,$4800
        jp $e783
restore_gate:
        ENTER_WORK
        ld a,1
        ld (locked),a
        call restore_map
        EXIT_WORK
        ld hl,$9e00
        call $e790
        jp unlock

; Called at a game CALL, once for the whole character/string. Preserve A
; (the character) and the registers expected at the original print entry.
        MACRO PRINT_GATE name, ownerbase, original
name:   push af
        nextreg $56,30
        IF ownerbase == 4
        ld a,4
        ELSE
        ld a,($e36a)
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
        PRINT_GATE pickup_gate,96,$fa59
        PRINT_GATE bolt_gate,4,$fa59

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
        ld a,1
        ld (locked),a
        push bc
        push de
        push hl
        call hlib_debt_open
        pop hl
        pop de
        pop bc
        call print_glyph
        ld a,22                  ; work entry/exit at the caller's clock
        call hlib_debt_close
        EXIT_WORK
.resume:
        ld a,8
        and a
        jp $0bab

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
kosmos_strip: call direct_refresh
        ld de,$5be0
        jp $e85e
kosmos_flash: call direct_refresh
        ld hl,$4000
        jp $e7f0
kosmos_attrs: call direct_refresh
        ld hl,$e43c
        jp $e8a1
kosmos_fill: call direct_refresh
        ld hl,$e410
        jp $bd50
rom_end:
        ASSERT rom_end+20 < $3d00

; Page 30 holds code and temporary state. Pages 32..35 hold the top 128
; scanlines as 128 contiguous 16x16 tiles. Pages 36..39 are the game save.
        ORG $c000
masked: ld de,$ad53
        or a
        sbc hl,de
        ld a,2
        jr z,.id
        ld a,($e36a)
        and 31
        add a,8
        add a,a
.id:    ld (actor),a
        xor a
        ld (colour_mode),a      ; masked: holes take saved paint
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
        ; IDs are retained even for identical colours. Packed colours have
        ; their own saved copy, since the same figure can have several inks.
        jp paint_row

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
        ld a,64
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
        ld a,(restoring)
        or a
        jr z,.next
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
        ld e,a
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld (hl),c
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
        ; Round 2 estimated 32/16 lines per character. Timing trials also measure
        ; the individual gaps, since this estimate can make a later update early.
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
        ; Targets in sixteenths of a video line for this build.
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
        ld a,$ff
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
locked: db 0
refresh: db 2
plot_active: db 0
irq_start: dw 0
irq_total: dw 0
irq_accounted: dw 0
print_count: dw 0
pending: ds 128
; Kosmos uses its normal logical screen at $4000. The ULA shows bank 7.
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
work_end:
        ASSERT work_end <= $d000

        ORG $d000
setup:
        ; Prime the display before selecting the second ULA screen.
        nextreg $55,14
        ld hl,$4000
        ld de,$a000
        ld bc,6912
        ldir
        nextreg $55,5
        nextreg $69,$40
        nextreg $43,$20
        nextreg $40,0
        ld hl,ula_inks
        ld b,16
.palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .palette
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        ret
ula_inks: db 0,$02,$a0,$a2,$14,$16,$b4,$b6,0,$03,$e0,$e7,$1c,$1f,$fc,$ff
setup_end:

        SAVEBIN "kosmos_rom.bin",$386e,rom_end-$386e
        SAVEBIN "kosmos_work.bin",$c000,work_end-$c000
        SAVEBIN "kosmos_setup.bin",setup,setup_end-setup

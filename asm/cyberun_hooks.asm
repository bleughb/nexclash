; Cyberun feasibility publisher. HL points to a validated packet in a private
; page outside slot 5. Game code uses the cell compositor at live_update.
; Uploads: count, then [pattern half (0..127), atlas page, byte offset / 128].
; Bindings: count, then [slot, x, y, palette/flags, visible/pattern, 4bpp half].
; This packet harness takes prevalidated slots and pattern halves.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ; Add a signed correction modulo 128, preserving R bit 7.
        ; Rotating puts the saved high bit in bit zero of an even subtraction.
        MACRO RESTORE_R excess
        rlca
        sub (2 * (excess)) & 255
        rrca
        ld r,a
        ENDM
        ORG $386e
publish:
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        push af                 ; selected NextReg on entry
        ld a,$55
        out (c),a
        inc b
        in a,(c)
        push af                 ; save caller's atlas window
        HLIB_SPEED_IN_SP
        ld a,(hl)
        inc hl
        or a
        jr z,.bindings
        ld e,a
.upload:
        ld a,(hl)
        inc hl
        rrca
        ld bc,$303b
        out (c),a
        ld a,(hl)
        inc hl
        nextreg $55,a
        ld a,(hl)
        inc hl
        push hl
        srl a
        ld h,a
        ld a,0
        rra
        ld l,a
        ld a,h
        or $a0
        ld h,a
        ld bc,$805b
.stream:
        DUP 8
        outi
        EDUP
        jp nz,.stream
        pop hl
        dec e
        jr nz,.upload
.bindings:
        ld a,(hl)
        inc hl
        or a
        jr z,.exit
        ld e,a
.bind:
        ld a,(hl)
        inc hl
        ld bc,$303b
        out (c),a
        ld bc,$0557
        otir
        dec e
        jr nz,.bind
.exit:
        HLIB_SPEED_OUT_SP
        pop af
        nextreg $55,a
        pop af
        ld bc,$243b
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
        ret
; Isolated DI rectangle window. Page 30 holds the prepared packet at $8000
; and its original measured duration in 1/16 lines at target. Slot 4 is page
; 4 during the native 48K draw. The native AD1B empty guard remains at the original clock.
; The runtime planner and live target calculation are still missing.
target          EQU $9fd0
entry_clock     EQU $9fd2
entry_select    EQU $9fd3
HLIB_V_PACE     EQU $9fe0
HLIB_PACE_NL    EQU 312
        DEFINE HLIB_PACE_LEAN
paced_rectangle:
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        nextreg $54,30
        ld (entry_select),a
        HLIB_SPEED_IN_SP
        pop af
        ld (entry_clock),a
        call hlib_pace_open
        nextreg $54,4
        pop hl
        pop de
        pop bc
        pop af
        call $a303
        push af
        push bc
        push de
        push hl
        nextreg $54,30
        ld hl,$8000
        call publish
        ld hl,(target)
        ld a,(entry_clock)
        call hlib_pace_wait
        ld a,(entry_select)
        ld bc,$243b
        out (c),a
        ld a,(entry_clock)
        nextreg $54,4
        nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        ret
        INCLUDE "lib/hlib_pace.asm"

; Game-fed geometry diagnostic. Each plot enters this wrapper only after
; its native empty guard where one exists. The low window contains a copy
; of the game's ROM with short plot and terrain RST handlers. Slot 1 exposes the mask.
        MACRO ENTER_PLOT entry_label, plot_routine
entry_label:  nextreg $50,36
        call plot_routine
        nextreg $50,$ff
        ret
        ENDM
        ENTER_PLOT rect_entry, rect_kernel
        ENTER_PLOT direct_entry, direct_kernel
        ENTER_PLOT strip_entry, strip_kernel
        ENTER_PLOT erase_strip_entry, erase_strip_kernel

live_update:
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $53,31
        nextreg $54,30
        call hlib_debt_open
        ; Bind the last draw after its own paint and before publication.
        call finish_strokes
        call live_frame
        ld a,37
        call hlib_debt_close
        nextreg $50,$ff
        nextreg $55,5
        nextreg $54,4
        nextreg $53,11
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 5
        pop af
        jp $c374                 ; displaced CALL at $f46c
; The death animation has its own C374 update loop. Once it finishes,
; the menus and end messages draw directly to the native display.
native_message:
        push af
        nextreg $15,0
        nextreg $69,0
        ld a,r
        RESTORE_R 10
        pop af
        ld de,$f4dd
        ret
native_ending:
        push af
        nextreg $15,0
        nextreg $69,0
        ld a,r
        RESTORE_R 9
        pop af
        jp $9f2c

; The full playfield clears at $9F2C and $DCF3 both overwrite
; x=8..231 and y=24..183. Retire that rectangle before the next draw.
clear_plain:
        ld hl,$b708
        jr clear_field
clear_stripes:
        ld hl,$57c1
        nop                     ; same number of fetches as JR above
clear_field:
        nextreg $53,31
        call clear_mask_field
        nextreg $53,11
        ret
scenery_strip:
        nextreg $53,31
        call retire_strip
        nextreg $53,11
        jp $db78

; C991 supplies width B, height C, ink A, start HL and end of the
; three-byte paint descriptor in DE. Its tail uses no ROM reads.
paint_entry:
        nextreg $53,31
        jp paint_core
leave_aux:
        nextreg $53,11
        ret

        MACRO MOTION_ENTRY name, native, close_hook
name:   nextreg $53,31
        call motion_open
        nextreg $53,11
        call native
        nextreg $53,31
        call close_hook
        nextreg $53,11
        ret
        ENDM
        MOTION_ENTRY collide, $9056, motion_close
        MOTION_ENTRY ship_collide, $ba21, ship_close
landscape:
        nextreg $53,31
        call motion_open
        nextreg $53,11
        jp $d0bd
landscape_end:
        nextreg $53,31
        call landscape_close
        nextreg $53,11
        ld a,($ce41)
        jp $d84b
; This terrain plot uses SP as an art pointer. Lend the observer a
; private stack before its first push and restore the native pointer.
terrain_entry:
        nextreg $53,31
        jp terrain_replay
terrain_resume:
        nextreg $53,11
        ld b,a
        ld a,($ce49)
        jp $e251

; The random mixer at F24F samples arbitrary live game bytes, including
; instructions replaced by this probe. Keep its LD B,(HL) input original.
; Each selected page has a 256-byte XOR table. Unpatched bytes have a zero delta.
random_sample:
        ld b,(hl)
        push af
        ld a,r
        push af
        push de
        ld e,h
        ld d,$80
        nextreg $54,37
        ld a,(de)
        or a
        jr z,.done
        ld d,a
        ld e,l
        ld a,(de)
        xor b
        ld b,a
.done:  nextreg $54,4
        pop de
        pop af
        RESTORE_R 6
        pop af
        ld a,($5c37)
        jp $f253
pickup_clear:
        nextreg $53,31
        jp pickup_rows
terrain_column:
        nextreg $53,31
        jp retire_column
        ASSERT $ <= $3d00
        SAVEBIN "cyberun_rom.bin",publish,$-publish

; Cell compositor. Entry under DI at 28 MHz with code in a private slot 3
; and private state page 30 in slot 4. The caller owns slots 4/5 and sets
; the incoming clock back after return. init is called before enabling sprites.
; $8000..97ff is the surviving mask in Spectrum bitmap order. A producer
; sets dirty[tile] on any geometry or colour change. Pages 32..34 carry
; the per-pixel pens (128 packed bytes per tile). Page 35 is the staged ULA.
        ORG $6000
mask_base       EQU $8000
dirty           EQU $9800
slot_for_tile   EQU $9900        ; $ff for an unbound tile
free_slots      EQU $9a00
slot_select     EQU $9b00        ; last committed pattern port selector
attributes      EQU $9c00
free_count      EQU $9d40
cell_error      EQU $9d41
scene_dirty     EQU $9d42
tile_number     EQU $9d44
pattern_select  EQU $9d45
pending_slots   EQU $9a40        ; indexed by slot, immediately after free list
displayed_y     EQU $9b40        ; sprite Y, zero when hidden
live_mode       EQU $9d46
tile_cells      EQU $9f00        ; figure cells of each sprite-free tile

cells_init:
        ld hl,slot_for_tile
        ld (hl),$ff
        ld de,slot_for_tile+1
        ld bc,191
        ldir
        ld a,1
        ld (dirty+192),a        ; stops the dirty scan
        ld (pending_slots+64),a ; stops the pending scan
        ld hl,free_slots
        ld b,64
.free:  ld (hl),l
        inc l
        djnz .free
        ld a,64
        ld (free_count),a
        ld hl,attributes
        ld b,64
.attr:  ld (hl),0
        inc hl
        ld (hl),0
        inc hl
        ld (hl),0
        inc hl
        ld (hl),$40
        inc hl
        ld (hl),$80
        inc hl
        djnz .attr
        ld bc,$303b
        xor a
        out (c),a
        ; The Next can power up with any of its 128 slots enabled.
        call cells_attributes
        jp cells_attributes

; HL points to the top left mask byte for tile A (bit 7 at left).
cell_address:
        ld l,a
        and $c0
        rrca
        rrca
        rrca
        or high mask_base
        ld h,a
        ld a,l
        and $30
        rlca
        rlca
        ld e,a
        ld a,l
        and 15
        add a,a
        or e
        ld l,a
        ret

; Two 8-row bands. Within a band each row is 256 bytes after the last.
cell_occupied:
        call cell_address
        xor a
        ld b,2
.band:  push hl
        DUP 8
        or (hl)
        inc l
        or (hl)
        dec l
        inc h
        EDUP
        pop hl
        or a
        ret nz
        ld e,a
        ld a,l
        add a,32
        ld l,a
        ld a,e
        djnz .band
        or a
        ret

; Live mode: is the occupied tile's picture already right on the ULA with the
; game's own attributes? Page 40 in slot 0 (clean attributes at $0000, pen
; tables at $0800 ink and $0900 paper/flash), page 45 in slot 5 (cell pens).
; L = tile. A = 0 empty, 1 needs a sprite, $80 sprite-free (B = figure cells).
tile_check:
        ld a,l
        call cell_address
        ld b,0
        call cell_check
        jr c,.sprite
        jr z,.cell1
        set 0,b
.cell1: inc l
        call cell_check
        jr c,.sprite
        jr z,.cell2
        set 1,b
.cell2: ld a,l
        add a,31
        ld l,a
        call cell_check
        jr c,.sprite
        jr z,.cell3
        set 2,b
.cell3: inc l
        call cell_check
        jr c,.sprite
        jr z,.done
        set 3,b
.done:  ld a,b
        or a
        ret z
        ld a,$80
        ret
.sprite:ld a,1
        ret

; An unchanged sprite-free tile (dirty byte $80): the mask and pens are as
; at its last check. Check its figure cells again against the bitmap and
; both attributes, which can change without marking the tile.
tile_recheck:
        ld h,high tile_cells
        ld b,(hl)
        ld a,l
        call cell_address
        bit 0,b
        jr z,.c1
        call cell_check.figure
        jr c,tile_check.sprite
.c1:    inc l
        bit 1,b
        jr z,.c2
        call cell_check.figure
        jr c,tile_check.sprite
.c2:    ld a,l
        add a,31
        ld l,a
        bit 2,b
        jr z,.c3
        call cell_check.figure
        jr c,tile_check.sprite
.c3:    inc l
        bit 3,b
        jr z,.free
        call cell_check.figure
        jr c,tile_check.sprite
.free:  ld a,$80
        ret

; HL = mask row 0 of one cell (kept), B kept. Z, NC: no figure bits.
; NZ, NC: every pixel renders the same with the native attribute as with
; the sprite over the clean attribute. C: the cell needs its sprite.
cell_check:
        push hl
        xor a
        DUP 8
        or (hl)
        inc h
        EDUP
        pop hl
        or a                    ; INC H left its own flags
        ret z
.figure:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        ld h,a
        ld e,(hl)               ; clean attribute
        or $58
        ld h,a
        ld c,(hl)               ; native attribute
        xor $f8
        ld h,a
        ld d,(hl)               ; bound cell pen, 0 = native ink, bit 7 mixed
        ld h,$09
        ld l,c
        ld a,(hl)               ; native paper pen, bit 7 FLASH
        or a
        jp m,.fail
        ld l,e
        cp (hl)
        jr nz,.fail
        dec h
        ld a,(hl)               ; clean ink pen
        ld l,c
        ld c,(hl)               ; native ink pen
        ld e,a
        ld a,d
        or a
        jr z,.native_pen
        cp c
        jr nz,.fail
.native_pen:
        pop hl
        push hl
        ld d,h
        res 7,d
        set 6,d
        ld a,e
        cp c
        ld e,l
        jr z,.same_ink
        ; Different scenery ink: only figure ink may be lit, all of it.
        DUP 8
        ld a,(de)
        xor (hl)
        jr nz,.fail
        inc h
        inc d
        EDUP
        pop hl
        or 1
        ret
.fail:  pop hl
        scf
        ret
.same_ink:
        ; Scenery ink renders alike. No owned bit may be unlit.
        DUP 8
        ld a,(de)
        cpl
        and (hl)
        jr nz,.fail
        inc h
        inc d
        EDUP
        pop hl
        or 1
        ret

; First count demand without changing any committed binding. On overflow
; preserve both pictures and all dirty flags for a subsequent smaller update.
; A dirty byte is 1 for a changed tile and $80 for a sprite-free tile, which
; is checked again at every publication.
cells_present:
        xor a
        ld (cell_error),a
        ld (to_emit),a
        ld (to_retire),a
        ld (to_visit),a
        ld (to_native),a
        ld a,(free_count)
        neg
        add a,64
        ld (projected),a
        ld a,(live_mode)
        or a
        jr z,.pages
        nextreg $50,40
        nextreg $55,45
.pages: ld hl,dirty
.scan:
        DUP 8
        ld a,(hl)
        or a
        jr nz,.found
        inc l
        EDUP
        jp .scan
.found: ld a,l
        cp 192
        jp z,.counted
        ld (scan_tile),a
        ld a,(live_mode)
        or a
        jr z,.plain
        bit 7,(hl)
        jr z,.changed
        call tile_recheck
        jr .classified
.changed:
        call tile_check
        jr .classified
.plain: ld a,l
        call cell_occupied
        ld a,0
        jr z,.classified
        inc a
.classified:
        ld c,a
        ld a,(to_visit)
        ld e,a
        inc a
        ld (to_visit),a
        ld d,high visit_tiles
        ld a,(scan_tile)
        ld (de),a
        inc d
        ld a,c
        and $80
        ld (de),a
        jr z,.bindings
        ld a,(to_native)
        ld e,a
        inc a
        ld (to_native),a
        ld d,high native_tiles
        ld a,(scan_tile)
        ld (de),a
        inc d
        ld a,b
        ld (de),a
        ld d,high tile_cells
        ld a,(scan_tile)
        ld e,a
        ld a,b
        ld (de),a
.bindings:
        ld a,(scan_tile)
        ld l,a
        ld h,high slot_for_tile
        dec c
        jr nz,.empty
        ld a,(hl)
        inc a
        jr nz,.emitting
        ld a,(projected)
        inc a
        ld (projected),a
.emitting:
        ld a,(to_emit)
        ld e,a
        inc a
        ld (to_emit),a
        ld d,high emit_list
        ld a,l
        ld (de),a
        jr .next
.empty: ld a,(hl)
        inc a
        jr z,.next               ; unbound: nothing to retire
        ld a,(projected)
        dec a
        ld (projected),a
        ld a,(to_retire)
        ld e,a
        inc a
        ld (to_retire),a
        set 6,e
        ld d,high retire_list
        ld a,l
        ld (de),a
.next:  ld h,high dirty
        inc l
        jp .scan
.counted:
        ld a,(projected)
        cp 65
        jr c,.fit
        ld (cell_error),a
        ret
.fit:   ld a,(to_visit)
        or a
        jr z,.visited
        ld b,a
        ld de,visit_tiles
        ld h,high dirty
.visit: ld a,(de)
        ld l,a
        inc d
        ld a,(de)
        ld (hl),a
        dec d
        inc e
        djnz .visit
.visited:
        ld a,(to_retire)
        ld b,a
        ld de,retire_list
        or a
        jr z,.emit
.retire:ld a,(de)
        inc e
        push bc
        push de
        ld l,a
        ld h,high slot_for_tile
        ld c,(hl)
        ld (hl),$ff
        ld a,(free_count)
        ld l,a
        inc a
        ld (free_count),a
        ld h,high free_slots
        ld (hl),c
        ld a,c
        call changed_slot
        call attr_address
        inc hl
        inc hl
        inc hl
        ld (hl),$40
        pop de
        pop bc
        djnz .retire
.emit:  ld a,(to_emit)
        ld b,a
        ld de,emit_list
        or a
        jr z,.prepared
.emit_one:
        ld a,(de)
        inc e
        ld l,a
        ld (tile_number),a
        push bc
        push de
        call emit_cell
.skip:  pop de
        pop bc
        djnz .emit_one
.prepared:
        ld a,(to_emit)
        ld hl,to_retire
        or (hl)
        ld hl,scene_dirty
        or (hl)
        ret z
        ; Reconcile the ULA first. Commit slots next to the actual screen
        ; transfer so a field edge cannot intervene during reconciliation.
        ld a,(live_mode)
        or a
        jr z,.screen
        call stage_scenery
        nextreg $54,30
.screen:
        call commit_slots
        ld a,(scene_dirty)
        or a
        jr nz,.transfer_scene
        ld a,(deferred)
        or a
        ret z
.transfer_scene:
        xor a
        ld (scene_dirty),a
        ld (copied_bands),a
        ; Each 2K copy advances at least 23 scanlines. A slot has two
        ; possible occupied rows. The third band also covers the longer
        ; conservative guard around frame wrap on 320-line timing.
        call copy_if_deferred
        call copy_final_bands
        ld a,(copied_bands)
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(live_mode)
        ld (live_bank_copy),a
        or a
        ld a,$80
        jr z,.source
        ld a,$40
.source:add a,d
        ld (bitmap_dma+4),a
        ld a,$a0
        add a,d
        ld (bitmap_dma+13),a
        ld a,24
        sub d
        ld (bitmap_dma+6),a
        nextreg $54,35
        nextreg $55,14
        ld hl,bitmap_dma
        call screen_transfer
.attributes:
        ld hl,attr_dma
        ld a,(live_bank_copy)
        or a
        jr z,.attrs
        nextreg $54,40
        ld hl,clean_dma
        ld a,(to_native)
        or a
        jr z,.attrs
        ; Sprite-free figure cells show the game's own attribute. Compose
        ; the whole row set in page 40, then copy it out in one transfer.
        ld hl,compose_dma
        call screen_transfer
        call patch_native
        ld hl,display_dma
.attrs: call screen_transfer
        nextreg $54,30
        nextreg $69,$40
        nextreg $15,1
        ret

copy_final_bands:
        ld a,(deferred)
        or a
        ret z
        call copy_band
        ld a,(deferred)
        or a
        ret z
        call copy_band
        ; All 6144 bytes are in the shadow bank. Skip the bitmap DMA
        ; (a zero DMA length means 65536) and finish the attribute job.
        pop de
        ld a,(live_mode)
        ld (live_bank_copy),a
        nextreg $54,35
        nextreg $55,14
        jp cells_present.attributes

copy_if_deferred:
        ld a,(deferred)
        or a
        ret z
copy_band:
        ld a,(copied_bands)
        inc a
        ld (copied_bands),a
        dec a
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(live_mode)
        or a
        ld a,$80
        jr z,.source
        ld a,$40
.source:add a,d
        ld h,a
        ld a,$a0
        add a,d
        ld d,a
        ld l,0
        ld e,l
        ld bc,2048
        nextreg $54,35
        nextreg $55,14
        ldir
        nextreg $54,30
        jp commit_slots

changed_slot:
        push hl
        ld h,high pending_slots
        ld l,a
        set 6,l
        ld (hl),1
        pop hl
        ret

commit_slots:
        xor a
        ld (deferred),a
        ld hl,pending_slots
.slot:
        DUP 8
        ld a,(hl)
        or a
        jr nz,.found
        inc l
        EDUP
        jp .slot
.found: bit 7,l
        ret nz
        push hl
        ld a,l
        and 63
        push af
        call attr_address
        push hl
        call hlib_line
        ; At 28 MHz the five port writes finish within one video line.
        ; Protect the following two lines as well (sprite fetch ahead).
        ld a,h
        or a
        ld a,l
        jr z,.paper
        ; Guard the last four lines before PAL or NTSC frame wrap.
        ; HLIB_PACE_NL is the PAL timing used by this 48K game.
        cp 4
        jr c,.outside
        cp 8
        jr c,.wrap
        cp 52
.outside:
        ld a,220
        jr c,.paper
.wrap: xor a
.paper: add a,34
        ld e,a
        pop hl
        pop af
        ld c,a
        or $40
        ld d,high displayed_y
        push hl
        ld l,a
        ld h,d
        ld a,(hl)
        or a
        jr z,.old_clear
        ld a,e
        sub (hl)
        cp 18
.old_clear:
        pop hl
        jr c,.later
        inc hl
        ld a,e
        sub (hl)
        cp 18
        dec hl
        jr c,.later
        ld a,c
        ld bc,$303b
        out (c),a
        or $40
        ld e,a
        inc hl
        ld a,(hl)
        inc hl
        inc hl
        bit 7,(hl)
        jr nz,.visible
        xor a
.visible:
        ld (de),a
        dec hl
        dec hl
        dec hl
        ld bc,$0557
        otir
        pop hl
        ld (hl),0
        jr .next
.later: pop hl
        ld a,1
        ld (deferred),a
.next:  inc l
        jp .slot
deferred: db 0
copied_bands: db 0
live_bank_copy: db 0

screen_transfer:
        ld bc,(bitmap_dma-staged_dma)*256+$6b
        otir
        ret
        ; Ordinary continuous DMA, port A increment -> port B increment.
        MACRO SCREEN_JOB source_addr, count_bytes, target_addr
        db $83,$c3,$7d
        dw source_addr,count_bytes
        db $54,2,$50,2,$ad
        dw target_addr
        db $82,$cf,$87
        ENDM
staged_dma: SCREEN_JOB $8000,6912,$a000
bitmap_dma: SCREEN_JOB $4000,6144,$a000
attr_dma:   SCREEN_JOB $9800,768,$b800
clean_dma:  SCREEN_JOB $8000,768,$b800
compose_dma: SCREEN_JOB $8000,768,$9800
display_dma: SCREEN_JOB $9800,768,$b800

; Page 40 in slot 4: copy each listed figure cell's native attribute from
; $5800 into the composed rows at $9800.
patch_native:
        ld a,(to_native)
        ld b,a
        ld de,native_tiles
.tile:  ld a,(de)
        ld c,a
        and $30
        rlca
        rlca
        ld l,a
        ld a,c
        and 15
        add a,a
        or l
        ld l,a
        ld a,c
        rlca
        rlca
        and 3
        or $58
        ld h,a
        inc d
        ld a,(de)
        dec d
        ld c,a
        rr c
        call c,.copy
        inc l
        rr c
        call c,.copy
        ld a,l
        add a,31
        ld l,a
        rr c
        call c,.copy
        inc l
        rr c
        call c,.copy
        inc e
        djnz .tile
        ret
.copy:  ld a,(hl)
        res 6,h
        set 7,h
        ld (hl),a
        res 7,h
        set 6,h
        ret

cells_attributes:
        ld hl,attributes
        ld bc,$0057
        otir
        ld b,64
        otir
        ret

attr_address:
        ld l,a
        ld h,0
        ld e,a
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,attributes
        add hl,de
        ret

emit_cell:
        ld h,high slot_for_tile
        ld a,(hl)
        cp $ff
        jr nz,.bound
        ld a,(free_count)
        dec a
        ld (free_count),a
        ld e,a
        ld d,high free_slots
        ld a,(de)
        ld (hl),a
.bound: call changed_slot
        ld l,a
        ld h,high slot_select
        ld a,(hl)
        and $80
        xor $80
        or l
        ld (hl),a
        ld (pattern_select),a
        ld bc,$303b
        out (c),a
        ld a,l
        call attr_address
        ld a,(tile_number)
        and 15
        swapnib
        add a,32
        ld (hl),a
        inc hl
        ld e,0
        rl e
        ld a,(tile_number)
        and $f0
        add a,32
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld a,(pattern_select)
        ld e,a
        and 63
        or $c0
        ld (hl),a
        inc hl
        ld a,e
        rrca
        and $40
        or $80
        ld (hl),a
        ld a,($9d46)
        or a
        jp nz,emit_live
        ; Select tile's 128-byte packed pen plane.
        ld a,(tile_number)
        rlca
        rlca
        and 3
        add a,32
        nextreg $55,a
        ld a,(tile_number)
        and 63
        rrca
        ld h,a
        and $80
        ld l,a
        ld a,h
        and 31
        or $a0
        ld h,a
        push hl
        ld a,(tile_number)
        call cell_address
        push hl
        pop ix
        pop hl
        ld bc,$005b
        call .band
        ld de,32
        add ix,de
.band:  push ix
        ld a,8
.row:   push af
        DUP 2, col
        ld e,(ix+col)
        ld d,high pair_mask
        DUP 4
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        inc d
        EDUP
        EDUP
        inc ixh
        pop af
        dec a
        jr nz,.row
        pop ix
        ret


; Set up the live palette once. Native bitmap bits behind opaque sprite
; ink can be copied verbatim to the display bank.
live_frame:
        ld a,($9d46)
        or a
        jr nz,.ready
        call cells_init
        ld a,1
        ld ($9d46),a
        ld hl,$9800
        ld (hl),a
        ld de,$9801
        ld bc,191
        ldir
        nextreg $4b,0
        nextreg $15,1
        ; Indices 1..8 are normal black..white. Bright black shares 1.
        nextreg $43,$20
        nextreg $40,1
        ld hl,pen_rgb
        ld b,15
.palette:
        ld a,(hl)
        nextreg $44,a
        inc hl
        ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .palette
.ready: ld a,1
        ld (scene_dirty),a
        jp cells_present

; Apply the surviving mask to the bound per-pixel ink. Page 38 supplies
; the original cell ink for pixels with no earlier observed paint.
emit_live:
        ld a,(tile_number)
        call cell_address
        push hl
        pop iy
        ld a,h
        and $18
        rrca
        rrca
        rrca
        ld b,a
        add a,42
        ld (tile_pen_page),a
        push hl
        add hl,hl
        add hl,hl
        ld a,h
        and 31
        ld h,a
        push hl
        pop ix
        pop hl
        ld a,b
        add a,$58
        ld h,a
        push hl
        nextreg $55,45
        call .colours
        ld a,b
        ld (tile_inks),a
        ld a,c
        ld (tile_inks+1),a
        ld a,l
        add a,32
        ld l,a
        call .colours
        ld a,b
        ld (tile_inks+2),a
        ld a,c
        ld (tile_inks+3),a
        pop hl
        ; Each band (two cells) takes the table path unless one of its
        ; cells holds pixels of two pens.
        ld bc,(tile_inks)
        call .band_any
        ld de,32
        add iy,de
        ld de,128
        add ix,de
        ld bc,(tile_inks+2)
.band_any:
        ld a,b
        or c
        jp p,.uniform_band
        ld a,(tile_pen_page)
        nextreg $50,a
        nextreg $55,38
        call .default
        MACRO MIXED_BYTE col
        ld a,(iy+col)
        or a
        jr nz,.partial
        DUP 4
        out ($5b),a
        EDUP
        jr .byte_done
.partial: ld l,a
        ld h,high pair_mask
        IF col
        ld d,c
        ELSE
        ld d,b
        ENDIF
        DUP 4, pair_index
        ld e,(ix+4*col+pair_index)
        ld a,(de)
        and (hl)
        out ($5b),a
        inc h
        EDUP
.byte_done:
        ENDM
.band:
        push ix
        push iy
        DUP 8
        MIXED_BYTE 0
        MIXED_BYTE 1
        inc iyh
        ld de,1024
        add ix,de
        EDUP
        pop iy
        pop ix
        ret
.uniform_band:
        nextreg $50,46
        nextreg $55,47
        call .tables
.fast_band:
        push iy
        DUP 8
        DUP 2, col
        ld e,(iy+col)
        IF col
        ld d,c
        ELSE
        ld d,b
        ENDIF
        DUP 4
        ld a,(de)
        out ($5b),a
        inc d
        EDUP
        EDUP
        inc iyh
        EDUP
        pop iy
        ret
.tables:
        ld a,c
        call .table
        ld c,a
        ld a,b
        call .table
        ld b,c
        ld c,a
        ret
.table: add a,a
        add a,a
        cp 32
        ret c
        add a,$80
        ret
.default:
        ld a,c
        and $0f
        or $a0
        ld c,b
        ld b,a
        ld a,c
        and $0f
        or $a0
        ld c,a
        ret
.colours:
        call .ink
        ld b,a
        inc l
        call .ink
        ld c,a
        dec l
        ret
.ink:   ld a,h
        xor $f8
        ld h,a
        ld a,(hl)
        ld d,a
        ld a,h
        xor $f8
        ld h,a
        ld a,d
        or a
        ret nz
        ld a,(hl)
        and 7
        jr z,.normal
        bit 6,(hl)
        jr z,.normal
        add a,7
.normal:inc a
        ret
tile_pen_page: db 0
tile_inks: ds 4
pen_rgb:
        db $00,0,$02,1,$a0,0,$a2,1,$14,0,$16,1,$b4,0,$b6,1
        db $03,1,$e0,0,$e7,1,$1c,0,$1f,1,$fc,0,$ff,1

; Preserve the latest scenery under a figure's attribute rectangle.
; Keep clean scenery and expected native attributes in separate page 40
; arrays. Reconcile later direct native paints before publishing the ULA.
paint_core:
        push af
        ld a,r
        push af
        push bc
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,40
        pop af
        ld ($1ffe),a
        pop af
        ld ($1fff),a
        pop bc
        pop af
        ld ($1ffd),a
        pop af
        call record_paint
        push af
        ld a,($1ffd)
        RESTORE_R 10
        pop af
        call .native
        push af
        ld a,r
        push af
        push bc
        ld a,($1fff)
        ld bc,$243b
        out (c),a
        ld a,($1ffe)
        nextreg $50,$ff
        nextreg 7,a
        pop bc
        pop af
        RESTORE_R 8
        pop af
        jp leave_aux
.native:
        push de
        ld d,a
        ld e,b
        jp $c99f

; Price a native movement/collision window at its caller's clock.
; Render publication has already charged its elapsed raster lines to debt.
motion_open:
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        ld (motion_select),a
        HLIB_SPEED_IN_SP
        pop af
        ld (motion_clock),a
        nextreg $54,30
        ld hl,30
        call hlib_debt_add
        call hlib_pace_open
        ld bc,$1b3b
        ld a,(ctc_started)
        or a
        jr nz,.counting
        ld a,$27                ; no IRQ, auto-start, 256 master ticks per step
        out (c),a
        xor a                   ; 256 steps per counter revolution
        out (c),a
        inc a
        ld (ctc_started),a
.counting:
        in a,(c)
        ld (ctc_at_entry),a
        xor a
        ld (terrain_plots),a
        ld (terrain_strips),a
        nextreg $54,4
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 11
        pop af
        ret
landscape_close:
        push af
        ld a,r
        rlca
        sub 2
        rrca
        push af
        ld a,2                  ; terrain
        jr motion_saved_r
ship_close:
        push af
        ld a,r
        push af
        ld a,1                  ; ship collision
        jr motion_saved_r
motion_close:
        push af
        ld a,r
        push af
        xor a                   ; actor collision
motion_saved_r:
        push hl
        push de
        push bc
        nextreg $54,30
        push af
        ld bc,$1b3b
        in c,(c)
        ld a,(ctc_at_entry)
        sub c
        ld (ctc_elapsed),a
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE+2)
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(HLIB_V_PACE+2)
        or a
        sbc hl,de               ; nearest elapsed count from PAL raster
        ld a,(ctc_elapsed)
        sub l
        ld e,a
        rlca
        sbc a,a
        ld d,a
        ld a,e
        xor d
        cp 25                   ; missing CTC: retain the raster estimate
        jr nc,.sample
        add hl,de
.sample:
        pop af
        ld c,61                 ; actor, 15.25 sixteenths per CTC step
        or a
        jr z,.actor
        dec a
        jr z,.ship
        ld c,62                 ; terrain includes the extra plot observers
        call .price
        ld a,(terrain_plots)
        ld e,a
        ld d,167
        mul d,e
        or a
        sbc hl,de
        jr c,.zero
        ld a,(terrain_strips)
        ld e,a
        ld d,192
        mul d,e
        or a
        sbc hl,de
        jr c,.zero
        ld de,46
        jr .offset
.actor: call .price
        ld de,20
        jr .offset
.ship:  ld c,78
        call .price
        ld de,102
.offset:or a
        sbc hl,de
        jr nc,.wait
.zero:  ld hl,0
.wait:
        ld a,(motion_clock)
        call hlib_pace_wait
        ld a,(motion_select)
        ld bc,$243b
        out (c),a
        ld a,(motion_clock)
        nextreg $54,4
        nextreg 7,a
        pop bc
        pop de
        pop hl
        pop af
        RESTORE_R 11
        pop af
        ret
; HL = elapsed CTC steps, C = four times the sixteenth-line rate.
.price: ld d,h
        ld e,c
        mul d,e
        ld b,d
        ld a,e
        ld d,c
        ld e,l
        mul d,e
        add a,d
        ld h,a
        ld a,b
        adc a,0
        ld l,e
        DUP 2
        srl a
        rr h
        rr l
        EDUP
        or a
        ret z
        ld hl,$ffff
        ret
motion_select: db 0
motion_clock: db 0
ctc_started: db 0
ctc_at_entry: db 0
ctc_elapsed: db 0
terrain_plots: db 0
terrain_strips: db 0

record_paint:
        push af
        push bc
        push de
        push hl
        ld ($1ffc),a
        ld a,b
        ld ($1ffb),a
        ld a,d
        cp $af
        jr nz,.ship
        ld a,e
        cp $04
        jr z,.figure
.ship:  ld a,d
        cp $f2
        jr nz,.strip
        ld a,e
        cp $02
        jr z,.figure
.strip: ld a,d
        cp $b6
        jr nz,.scene
        ld a,e
        cp $28
        jr z,.figure
.scene: xor a
        jr .begin
.figure:ld a,1
.begin: ld ($1ffa),a
.row:   push hl
        ld a,($1ffb)
        ld b,a
.pixel: ld a,h
        sub $58
        cp 3
        jr nc,.next
        or 4
        ld d,a
        ld e,l
        ld a,($1ffa)
        or a
        jr z,.scenery
        ; The game is about to write a figure attribute. Any native
        ; difference since our last observation belongs to the scenery.
        ld a,(de)
        cp (hl)
        jr z,.last
        ld a,(hl)
        jr .save
.scenery:
        ld a,($1ffc)
.save:  res 2,d
        ld (de),a
        set 2,d
.last:  ld a,($1ffc)
        ld (de),a
.next:  inc hl
        djnz .pixel
        pop hl
        ld de,-32
        add hl,de
        dec c
        jr nz,.row
        pop hl
        pop de
        pop bc
        pop af
        ret

finish_strokes:
        nextreg $50,36
        nextreg $51,30
        call bind_strokes
        nextreg $54,30
        nextreg $51,$ff
        ret
        ; A matching byte costs a not-taken JR. A difference leaves the
        ; loop for its own fixup and comes back to the next byte.
        MACRO STAGE_STEP fix_label, back_label
        ld a,(de)
        cp (hl)
        jr nz,fix_label
back_label:
        inc e
        inc l
        ENDM
        MACRO STAGE_FIX fix_label, back_label
fix_label:
        call stage_native
        jr back_label
        ENDM
stage_scenery:
        ; Page 40 holds clean attributes at $0000 and expected native
        ; attributes at $0400. C991 maintains both on observed paints.
        ; Reconcile direct native writes once, then DMA the clean bank.
        nextreg $50,40
        ld hl,$5800
        ld de,$0400
        ld c,3
stage_page:
        ld b,32
stage_loop:
        STAGE_STEP stage_f0,stage_b0
        STAGE_STEP stage_f1,stage_b1
        STAGE_STEP stage_f2,stage_b2
        STAGE_STEP stage_f3,stage_b3
        STAGE_STEP stage_f4,stage_b4
        STAGE_STEP stage_f5,stage_b5
        STAGE_STEP stage_f6,stage_b6
        STAGE_STEP stage_f7,stage_b7
        djnz stage_loop
        inc d
        inc h
        dec c
        jr nz,stage_page
        ret
        STAGE_FIX stage_f0,stage_b0
        STAGE_FIX stage_f1,stage_b1
        STAGE_FIX stage_f2,stage_b2
        STAGE_FIX stage_f3,stage_b3
        STAGE_FIX stage_f4,stage_b4
        STAGE_FIX stage_f5,stage_b5
        STAGE_FIX stage_f6,stage_b6
        STAGE_FIX stage_f7,stage_b7
stage_native:
        ld a,(hl)
        ld (de),a
        res 2,d
        ld (de),a
        set 2,d
        ret

terrain_replay:
        ld (.native_sp+1),sp
        ld sp,terrain_stack_top
        push af
        ld a,r
        push af
        ld a,(terrain_plots)
        inc a
        ld (terrain_plots),a
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,36
        nextreg $51,30
        DUP 5, branch
        IF branch==0
        ld a,($e25a)
        ld (terrain_copy+$e25a-$e249),a
        ELSEIF branch==1
        ld a,($e25e)
        ld (terrain_copy+$e25e-$e249),a
        ELSEIF branch==2
        ld a,($e262)
        ld (terrain_copy+$e262-$e249),a
        ELSEIF branch==3
        ld a,($e2a5)
        ld (terrain_copy+$e2a5-$e249),a
        ELSE
        ld a,($e2aa)
        ld (terrain_copy+$e2aa-$e249),a
        ENDIF
        EDUP
        ld a,(terrain_stack_top-1)
        ld b,a
        call terrain_copy+$e256-$e249
        nextreg $51,$ff
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 16
        pop af
.native_sp:
        ld sp,0
        jp terrain_resume
terrain_copy:
        ds $e2bd-$e249
        ds 64
terrain_stack_top:

; The pickup at AA7C clears four adjacent bytes for every row of the
; collected object's image. It calls A1C3 to step upward in ULA order.
pickup_rows:
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,30
        ld a,($5c20)
        ld b,a
        inc l
.row:   push hl
        res 6,h
        DUP 3
        call retire_strip.clear
        inc l
        EDUP
        call retire_strip.clear
        pop hl
        call $a1c3
        djnz .row
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 12
        pop af
        ld a,($5c20)
        jp leave_aux

retire_column:
        ld ($ce44),a
        push af
        ld a,r
        push af
        ld (column_count),bc
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,30
        ld bc,(column_count)
.row:   push hl
        res 6,h
        call retire_strip.clear
        dec h
        call retire_strip.clear
        pop hl
        dec h
        call $a1c3
        djnz .row
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 12
        pop af
        jp leave_aux
column_count: dw 0
clear_mask_field:
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,30
        ld hl,$17c1
        ld c,160
.row:   push hl
        ld b,28
.byte:  ld (hl),0
        inc l
        djnz .byte
        pop hl
        call $a1c3              ; step a Spectrum row upwards
        dec c
        jr nz,.row
        ld hl,$1800
        ld de,$1801
        ld bc,191
        ld (hl),1
        ldir
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
        RESTORE_R 13
        pop af
        ret

; A scenery strip writes two native rows at DB70/DB72. Map the mask
; once for the strip. Test ownership before retiring either 8-pixel byte.
retire_strip:
        push af
        ld a,r
        push af
        ld a,(terrain_strips)
        inc a
        ld (terrain_strips),a
        push bc
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $50,30
        ; Work out how many native M1 fetches the original loop would use.
        ; Its clipped path has four fewer instructions per column.
        pop af
        ld ($1d4a),a
        pop af
        ld ($1d4b),a
        pop bc
        ld b,c
        push bc
        push hl
        ld c,0
.column:
        ld a,l
        and $1f
        dec a
        cp $1c
        jr nc,.clipped
        ld (hl),d
        dec h
        ld (hl),e
        push hl
        res 6,h
        call .clear
        inc h
        call .clear
        pop hl
        inc h
        ld a,4
        add a,c
        ld c,a
.clipped:
        inc l
        ld a,7
        add a,c
        ld c,a
        djnz .column
        pop hl
        ld a,c
        ld ($1d4c),a
        pop bc
        ld b,0
        push bc
        ld a,($1d4b)
        ld bc,$243b
        out (c),a
        ld a,($1d4a)

        nextreg 7,a
        pop bc
        pop af
        rlca
        push hl
        ld hl,$1d4c
        add a,(hl)
        add a,(hl)
        pop hl
        nextreg $50,$ff
        sub 34
        rrca
        ld r,a
        pop af
        push hl
        ld a,c
        dec a
        add a,l
        and $1f
        dec a
        cp $1c
        pop hl
        ret
.clear:
        ld a,(hl)
        or a
        ret z
        ld (hl),0
        push hl
        ld a,h
        and $18
        rlca
        rlca
        rlca
        ld h,a
        ld a,l
        and $c0
        rrca
        rrca
        or h
        ld h,a
        ld a,l
        and 31
        rrca
        and 15
        or h
        ld l,a
        ld h,$18
        ld (hl),1
        pop hl
        ret

to_emit: db 0
to_retire: db 0
to_visit: db 0
to_native: db 0
scan_tile: db 0
projected: db 0
        ALIGN 256
emit_list: ds 192
        ALIGN 256
        ds 64
retire_list: ds 64
        ALIGN 256
pair_mask:
        DUP 4, pair_index
        DUP 256, bits
        db ((bits >> (7-2*pair_index)) & 1)*$f0 + ((bits >> (6-2*pair_index)) & 1)*$0f
        EDUP
        EDUP
; Per publication: each visited tile and its next dirty byte, and each
; sprite-free tile and its figure cells (bit 0 top left .. bit 3 bottom right).
        ASSERT (low $) == 0
visit_tiles: ds 256
visit_values: ds 256
native_tiles: ds 256
native_cells: ds 256
        ASSERT $ <= $8000
        SAVEBIN "cyberun_cells.bin",cells_init,$-cells_init

; Overlay active only inside the four native drawing routines. $2000 is the
; mask bitmap, $3e00 the scratch mask and $3800 the dirty tile directory.
        ORG $1000
        MACRO START_PLOT entry_label, plot_routine, plot_kind
entry_label: push af
        ld a,r
        push af
        push bc
        IF plot_kind == 3
        ld a,b
        ld (strip_width),a
        ENDIF
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        push de
        push hl
        IF plot_kind == 2
        ld hl,($5c1c)
        ld (direct_heights),hl
        ENDIF
        IF plot_kind == 4
        exx
        ld a,b
        ld (strip_width),a
        exx
        ENDIF
        nextreg $54,30
        ld a,(HLIB_V_PACE+10)
        ld (rect_nested),a
        or a
        jr nz,.opened
        ld hl,26
        call hlib_debt_add
        call hlib_pace_open
.opened:
        nextreg $54,4
        nextreg $51,30
        call bind_strokes
        IF plot_kind == 1
        ld a,($a302)
        ld (fade_active),a
        or a
        jr z,.no_fade
        ld hl,$0d00
        ld de,$0d01
        ld bc,255
        ld (hl),0
        ldir
.no_fade:
        ENDIF
        pop hl
        pop de
        ; Restore the incoming AF/BC before lending the game its registers.
        pop af
        ld ($3d47),a
        pop af
        ld ($3d48),a
        pop bc
        pop af
        RESTORE_R 8
        pop af
        call plot_routine
        push af
        ld a,r
        push af
        push bc
        ld a,(rect_nested)
        or a
        jr nz,.already_priced
        push hl
        push de
        IF plot_kind == 1
        call rect_duration
        ELSEIF plot_kind == 2
        call direct_duration
        ELSE
        ld a,($a1d8)
        ld d,13
        IF plot_kind == 4
        ld a,($a1d7)
        ld d,14
        ENDIF
        ld c,a
        ld a,(strip_width)
        or a
        ld hl,2
        jr z,.target
        ld e,a
        mul d,e
        ld a,e
        add a,37
        ld d,a
        ld e,c
        mul d,e
        ex de,hl
        srl h
        rr l
        srl h
        rr l
.target:
        ENDIF
        ld a,($3d47)
        nextreg $51,$ff
        nextreg $54,30
        call hlib_pace_wait
        nextreg $54,4
        nextreg $51,30
        pop de
        pop hl
.already_priced:
        ld a,($3d48)
        ld bc,$243b
        out (c),a
        ld a,($3d47)
        nextreg $51,$ff
        nextreg 7,a
        pop bc
        pop af
        RESTORE_R 8
        pop af
        ret
        ENDM
        START_PLOT rect_kernel, $a303, 1
        START_PLOT direct_kernel, $a59f, 2
        START_PLOT strip_kernel, $b336, 3
        START_PLOT erase_strip_kernel, $b356, 4

direct_heights: dw 0
strip_width: db 0
direct_duration:
        ld h,$0e                ; native row costs at the IX/IY dispatch entries
        ld a,iyl
        ld l,a
        ld d,(hl)
        ld a,(direct_heights)
        ld e,a
        mul d,e
        push de
        ld a,ixl
        ld l,a
        ld d,(hl)
        ld a,(direct_heights+1)
        ld e,a
        mul d,e
        pop hl
        add hl,de
        ld de,76
        ld a,(direct_heights)
        or a
        jr z,.entry
        ld a,(direct_heights+1)
        or a
        jr z,.entry
        ld e,34
.entry: add hl,de
        srl h
        rr l
        srl h
        rr l
        ret
rect_nested: db 0
; Price the displaced rectangle in quarter-sixteenths of a PAL line.
; Two copy widths come from the DJNZ offsets installed by the game.
; The erase, draw and fade rows have different native instruction runs.
rect_duration:
        ld hl,382               ; entry, geometry and row-loop setup
        ld a,($a2fa)
        or a
        jr nz,.clipped
        ld a,($a415)
        ld b,a
        ld a,($a553)
        add a,b
        neg
        add a,34                ; 2*(load width + store width)
        srl a
        ld d,5                  ; LDI including ULA contention
        ld e,a
        mul d,e
        jr .row
.clipped:
        ld a,($a3cb)
        ld b,a
        ld a,($a520)
        add a,b
        neg
        add a,30
        srl a
        ld d,5
        ld e,a
        mul d,e
        ld a,e
        add a,10
        ld e,a
.row:   ld a,e
        add a,35
        ld d,a
        ld a,($ce37)
        dec a
        ld e,a
        mul d,e
        add hl,de
        ld a,($a1d7)
        or a
        jr z,.draw
        ld de,62
        add hl,de
        push hl
        push iy
        pop hl
        ld de,$a6e1
        or a
        sbc hl,de
        ld d,10
        jr c,.old
        ld d,23
.old:   ld a,($a2f8)
        ld e,a
        mul d,e
        ld a,e
        add a,14
        ld d,a
        ld a,($a1d7)
        ld e,a
        mul d,e
        pop hl
        add hl,de
.draw:  ld a,($a1d8)
        or a
        jr z,.scale
        ld de,62
        add hl,de
        push hl
        push ix
        pop hl
        ld de,$a75c
        or a
        sbc hl,de
        ld c,0
        ld d,8
        jr c,.new
        inc c
        ld d,20
.new:   ld a,($a2f9)
        ld e,a
        mul d,e
        ld a,e
        add a,17
        ld b,a
        ld a,($a302)
        or a
        jr z,.height
        ld a,($a2f9)
        add a,c
        ld e,a
        ld d,12
        mul d,e
        ld a,e
        add a,11
        add a,b
        ld b,a
.height:ld a,($a1d8)
        ld d,a
        ld e,b
        mul d,e
        pop hl
        add hl,de
        ld a,($a1d7)
        or a
        jr z,.scale
        ld a,($a1d3+1)
        ld d,a
        ld a,($a1d5+1)
        sub d
        jr nc,.gap
        neg
.gap:   ld d,13
        ld e,a
        mul d,e
        add hl,de
.scale: srl h
        rr l
        srl h
        rr l
        ret

; Recover the 16x16 tile from the native Spectrum row address. Only mark
; changes in the visible bitmap. The $1f00 table is filled at build time.
mark_tile:
        push hl
        ld a,h
        and $18
        rlca
        rlca
        rlca
        ld h,$1f
        or (hl)
        ld l,a
        ld h,$38
        ld (hl),1
        pop hl
        ld a,r
        RESTORE_R 17
        ret

        MACRO MASK_OP entry_label, operation, is_scratch, is_draw
entry_label:  push af
        IF is_scratch
        ld h,$1e
        push af
        operation (hl)
        ld (hl),a
        pop af
        ld h,$3e
        ELSE
        push hl
        res 6,h
        set 5,h
        ENDIF
        IF !is_scratch && is_draw
        ; A can claim pixels whose geometry was already set by another figure.
        push af
        call queue_direct
        pop af
        ENDIF
        operation (hl)
        IF !is_scratch
        cp (hl)
        jr z,.same
        ENDIF
        ld (hl),a
        IF !is_scratch
        call mark_tile
        ENDIF
.same:
        IF is_scratch
        ld h,$f8
        ELSE
        pop hl
        ENDIF
        ld a,r
        IF is_scratch
        RESTORE_R 17
        ELSE
        IF is_draw
        RESTORE_R 20
        ELSE
        RESTORE_R 17
        ENDIF
        ENDIF
        pop af
        operation (hl)
        ld (hl),a
        ret
        ENDM
        MASK_OP scratch_and, and, 1, 0
        MASK_OP scratch_or, or, 1, 1
        MASK_OP direct_and, and, 0, 0
        MASK_OP direct_or, or, 0, 1

; The native fade AND clears even a previously lit background. Carry
; only the cleared bits that belonged to this draw's raw source.
fade_and:
        push af
        ld a,r
        ld (fade_refresh),a
        pop af
        push af
        cpl
        ld h,$1e
        and (hl)
        ld h,$0d
        ld (hl),a
        pop af
        push af
        ld h,$1e
        and (hl)
        ld (hl),a
        pop af
        push af
        ld h,$3e
        and (hl)
        ld h,$0d
        or (hl)
        ld h,$3e
        ld (hl),a
        ld h,$f8
        ld a,(fade_refresh)
        RESTORE_R 8
        pop af
        and (hl)
        ld (hl),a
        ret
fade_refresh: db 0
fade_active: db 0

; Leave each self-modifying native LDI row intact. At its end the
; saved ULA pointer and the advanced pointer give the exact width, even
; when the left or right edge was clipped. Mirror just this row in page 30.
        MACRO MASK_ROW entry_label, loading, is_clipped, resume
entry_label:
        ld a,r
        ld ($3d49),a
        IF loading
        ld a,l
        pop hl
        sub l
        push hl
        ELSE
        ld a,e
        pop de
        sub e
        push de
        ENDIF
        push bc
        push de
        push hl
        ld b,a
        jr z,.done
        IF loading
        ld a,e
        sub b
        IF is_clipped
        ld c,a
        ld a,($a3dc)
        neg
        add a,c
        ENDIF
        ld e,a
        ld d,$3e
        ELSE
        ld a,l
        sub b
        IF is_clipped
        ld c,a
        ld a,($a531)
        neg
        add a,c
        ENDIF
        ld l,a
        ld h,$3e
        ex de,hl
        nextreg $54,48
        ENDIF
        res 6,h
        set 5,h
        IF !loading
        ld a,(fade_active)
        or a
        call nz,collect_paper_row
        ENDIF
.copy:
        IF loading
        ld a,(hl)
        ld (de),a
        ld d,$1e
        xor a
        ld (de),a
        ld d,$3e
        ELSE
        ld d,$1e
        ld a,(de)
        ld d,$3e
        or a
        call nz,collect_byte
        ld a,(de)
        cp (hl)
        jr z,.same
        ld (hl),a
        push hl
        ld a,h
        and $18
        rlca
        rlca
        rlca
        ld h,$1f
        or (hl)
        ld l,a
        ld h,$38
        ld (hl),1
        pop hl
.same:
        ENDIF
        inc hl
        inc de
        djnz .copy
        IF !loading
        nextreg $54,4
        ENDIF
.done:
        pop hl
        pop de
        pop bc
        ld a,($3d49)
        RESTORE_R 4
        IF loading
        pop hl
        dec h
        ld a,h
        ELSE
        pop de
        dec d
        ld a,d
        ENDIF
        jp resume
        ENDM
        MASK_ROW mask_load_clipped, 1, 1, $a3e2
        MASK_ROW mask_load, 1, 0, $a42a
        MASK_ROW mask_store_clipped, 0, 1, $a537
        MASK_ROW mask_store, 0, 0, $a568
; Each plot lends page 36 a list of newly drawn bits. At the next
; plot or publication, the previous figure has had its native attribute
; paint. Bind those bits before another figure can repaint the same cell.
terrain_retire:
        push af
        push hl
        res 6,h
        set 5,h
        ld a,(hl)
        or a
        jr z,.done
        ld (hl),0
        call mark_tile
.done:  pop hl
        pop af
        ret
queue_direct:
        push af
        ld a,r
        ld ($3d50),a
        pop af
        or a
        jr z,.empty
        nextreg $54,48
        call collect_byte
        nextreg $54,4
.empty: ld a,($3d50)
        RESTORE_R 4
        ret

; Page 48 carries one pending mask byte per ULA byte and one list
; entry per touched 8x8 screen cell. A plot ORs all its contributions
; to each byte. Binding reads the final native attribute once per cell.
; HL is the mask address in slot 1, A is nonzero. Keep BC/DE/HL.
collect_paper_row:
        push bc
        push de
        push hl
        ld d,$0d
        nextreg $54,49
.loop:  ld a,(de)
        or a
        call nz,collect_paper
        inc e
        inc hl
        djnz .loop
        nextreg $54,48
        pop hl
        pop de
        pop bc
        ret
        MACRO COLLECT_BYTE entry_label, end_ptr
entry_label:
        push hl
        res 5,h
        set 7,h
        or (hl)
        ld (hl),a
        ld a,h
        and $18
        rrca
        rrca
        rrca
        or $98
        ld h,a
        ld a,(hl)
        or a
        jr nz,.seen
        inc (hl)
        push de
        ld de,(end_ptr)
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld (end_ptr),de
        pop de
.seen:  pop hl
        ret
        ENDM
        COLLECT_BYTE collect_byte, cell_tail
        COLLECT_BYTE collect_paper, paper_tail
cell_list EQU $0100
paper_list EQU $0700
cell_tail: dw cell_list
paper_tail: dw paper_list
bind_end: dw 0
bind_strokes:
        ld hl,(cell_tail)
        ld de,cell_list
        or a
        sbc hl,de
        jr z,.paper
        ld hl,(cell_tail)
        ld (bind_end),hl
        ld (cell_tail),de
        ld a,$1d
        ld (.pen_table+1),a
        nextreg $54,48
        nextreg $55,45
        call .event
.paper: ld hl,(paper_tail)
        ld de,paper_list
        or a
        sbc hl,de
        jr z,.done
        ld hl,(paper_tail)
        ld (bind_end),hl
        ld (paper_tail),de
        ld a,$0f
        ld (.pen_table+1),a
        nextreg $54,49
        nextreg $55,45
        call .event
.done:  nextreg $55,5
        nextreg $54,4
        ret
.event: ld a,(de)
        ld l,a
        inc de
        ld a,(de)
        ld h,a
        inc de
        push de
        ld (hl),0
        xor $c0
        ld h,a
        ld a,(hl)
        ld e,a
.pen_table: ld d,$1d
        ld a,(de)               ; normalized native ink, including bright black
        ld b,a
        ld a,h
        xor $f8
        ld h,a
        ld a,(hl)               ; page 45, base pen and mixed flag
        cp b
        jr z,.uniform
        or a
        jr nz,.check_overlap
        ld (hl),b
        call .dirty
.uniform:
        call .row_address
        xor a
        DUP 7
        ld (hl),a
        inc h
        EDUP
        ld (hl),a
        jp .next
.check_overlap:
        ; A different pen needs per-pixel history only if some visible
        ; bits of the previous owner survive this painter in the cell.
        push hl
        call .row_address
        ld d,h
        ld e,l
        res 7,d
        set 5,d
        DUP 8, row
        ld a,(hl)
        cpl
        ex de,hl
        and (hl)
        ex de,hl
        jp nz,.overlap
        IF row != 7
        inc h
        inc d
        ENDIF
        EDUP
        pop hl
        bit 7,(hl)
        call nz,.clear_pairs
        ld (hl),b
        call .dirty
        jp .uniform
.overlap:
        pop hl
        set 7,(hl)
        call .dirty
        call .row_address
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,42
        nextreg $51,a
        add hl,hl
        add hl,hl
        ld a,h
        and 31
        or $20
        ld h,a
        ex de,hl
        pop hl
        ld a,b
        swapnib
        ld c,a
        MACRO MIX_ROW row
        ld a,(hl)
        or a
        jr z,.skip_row
        ld (hl),0
        push hl
        ex de,hl
        ld d,a
        DUP 4
        sla d
        jr nc,$+7
        ld a,(hl)
        and $0f
        or c
        ld (hl),a
        sla d
        jr nc,$+7
        ld a,(hl)
        and $f0
        or b
        ld (hl),a
        inc hl
        EDUP
        ld a,l
        sub 4
        ld l,a
        jr nc,$+3
        dec h
        ex de,hl
        pop hl
.skip_row:
        IF row != 7
        inc h
        inc d
        inc d
        inc d
        inc d
        ENDIF
        ENDM
        DUP 8, idx
        MIX_ROW idx
        EDUP
        nextreg $51,30
.next:  pop de
        ld hl,(bind_end)
        or a
        sbc hl,de
        jp nz,.event
        ret
.clear_pairs:
        push hl
        call .row_address
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,42
        nextreg $51,a
        add hl,hl
        add hl,hl
        ld a,h
        and 31
        or $20
        ld h,a
        xor a
        DUP 8, row
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        IF row != 7
        dec l
        dec l
        dec l
        inc h
        inc h
        inc h
        inc h
        ENDIF
        EDUP
        nextreg $51,30
        pop hl
        ret
.row_address:
        ld a,h
        and 3
        rlca
        rlca
        rlca
        or $80
        ld h,a
        ret
.dirty: push hl
        ld a,h
        and 3
        rrca
        rrca
        ld h,$1f
        or (hl)
        ld l,a
        ld h,$38
        ld (hl),1
        pop hl
        ret
        ASSERT $ <= $1d00
        SAVEBIN "cyberun_collector.bin",rect_kernel,$-rect_kernel

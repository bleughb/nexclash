; Cyberun feasibility publisher. HL points to a validated packet in a private
; page outside slot 5. No game site calls this probe until the planner fits.
; Uploads: count, then [pattern half (0..127), atlas page, byte offset / 128].
; Bindings: count, then [slot, x, y, palette/flags, visible/pattern, 4bpp half].
; The caller must stage into unused pattern halves or publish within a border.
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
        DUP 16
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
        xor a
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
cell_changes    EQU $9d43
tile_number     EQU $9d44
pattern_select  EQU $9d45

cells_init:
        ld hl,slot_for_tile
        ld (hl),$ff
        ld de,slot_for_tile+1
        ld bc,191
        ldir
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

; First count demand without changing any committed binding. On overflow
; preserve both pictures and all dirty flags for a subsequent smaller update.
cells_present:
        xor a
        ld (cell_changes),a
        ld (cell_error),a
        ld c,a                   ; projected used count, accumulated by tile
        ld l,a
.count: ld h,high dirty
        ld a,(hl)
        or a
        jr z,.old
        ld a,1
        ld (cell_changes),a
        push hl
        ld a,l
        call cell_occupied
        pop hl
        ld (hl),1                ; dirty, retiring
        jr z,.next
        ld (hl),2                ; dirty, uploading
        jr .used
.old:   ld h,high slot_for_tile
        ld a,(hl)
        inc a
        jr z,.next
.used:  inc c
.next:  inc l
        ld a,l
        cp 192
        jr nz,.count
        ld a,c
        cp 65
        jr c,.fit
        ld (cell_error),a
        ret
.fit:   ld l,0
.retire:
        ld h,high dirty
        ld a,(hl)
        dec a
        jr nz,.keep
        ld (hl),0
        ld h,high slot_for_tile
        ld a,(hl)
        cp $ff
        jr z,.keep
        ld (hl),$ff
        push hl
        ld c,a
        ld a,(free_count)
        ld l,a
        inc a
        ld (free_count),a
        ld h,high free_slots
        ld (hl),c
        ld a,c
        call attr_address
        inc hl
        inc hl
        inc hl
        ld (hl),$40
        pop hl
.keep:  inc l
        ld a,l
        cp 192
        jr nz,.retire
        ld l,0
.emit:  ld h,high dirty
        ld a,(hl)
        or a
        jr z,.skip
        ld (hl),0
        ld a,l
        ld (tile_number),a
        push hl
        call emit_cell
        pop hl
.skip:  inc l
        ld a,l
        cp 192
        jr nz,.emit
        ld a,(scene_dirty)
        ld hl,cell_changes
        or (hl)
        ret z
        ; PAL: allow a 32-line margin for a 6912-byte DMA and 320
        ; attributes. Run from the page staged by the producer. In the
        ; live diagnostic the bitmap can come straight from game RAM:
        ; the game stays inside this DI hook until the burst completes.
.border:
        call beam_line
        ld a,h
        or a
        jr nz,.upper
        ld a,l
        cp 192
        jr c,.border
        jr .commit
.upper: ld a,l
        cp 24                   ; last permitted line 279 of 312
        jr nc,.border
.commit:
        ld a,(scene_dirty)
        or a
        jr z,.sprites
        xor a
        ld (scene_dirty),a
        ld a,($9d46)
        or a
        nextreg $54,35
        nextreg $55,14
        ld hl,staged_dma
        jr z,.transfer
        ld hl,bitmap_dma
        call screen_transfer
        ld hl,attr_dma
.transfer:
        call screen_transfer
        nextreg $54,30
        nextreg $69,$40
        nextreg $15,1
.sprites:
        ld bc,$303b
        xor a
        out (c),a
        jp cells_attributes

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

beam_line:
        ; Same stable high-low-high raster read as the shared pace limiter.
        jp hlib_line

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
.bound: ld l,a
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


; Diagnostic input driver. Sample the original ULA ink for each dirty
; cell. This tests the cheap last-cell-colour policy against the owner trace.
; native bitmap bits behind opaque sprite ink may be copied verbatim.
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
.ready: call stage_scenery
        ld a,1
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
        ld hl,tile_inks
        or b
        or (hl)
        inc hl
        or (hl)
        jp p,.uniform
        ld a,(tile_pen_page)
        nextreg $50,a
        nextreg $55,38
        ld bc,(tile_inks)
        call .default
        call .band
        ld de,32
        add iy,de
        ld de,128
        add ix,de
        ld bc,(tile_inks+2)
        call .default
.band:
        push ix
        push iy
        DUP 8
        DUP 2, col
        ld l,(iy+col)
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
        EDUP
        inc iyh
        ld de,1024
        add ix,de
        EDUP
        pop iy
        pop ix
        ret
.uniform:
        nextreg $50,46
        nextreg $55,47
        ld bc,(tile_inks)
        call .tables
        call .fast_band
        ld de,32
        add iy,de
        ld bc,(tile_inks+2)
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
; The three 768-byte arrays retain scenery, last figure paint and validity.
; A native repaint with a different value supersedes a pending correction.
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
        call hlib_pace_open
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
        ld a,68                 ; terrain: 4.2304 original ticks per turbo tick
        jr motion_saved_r
ship_close:
        push af
        ld a,r
        push af
        ld a,73                 ; ship collision: 4.5613
        jr motion_saved_r
motion_close:
        push af
        ld a,r
        push af
        ld a,107                ; actor collision: 6.7163
motion_saved_r:
        push hl
        push de
        push bc
        nextreg $54,30
        push af
        call hlib_pace_tick
        pop af
        ld hl,(HLIB_V_PACE+2)
        ld d,a
        ld e,h
        mul d,e
        ld b,e
        ld d,a
        ld e,l
        mul d,e
        ld a,b
        add a,d
        ld h,a
        ld l,e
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
motion_select: db 0
motion_clock: db 0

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
        or 8
        ld d,a
        ld e,l
        ld a,($1ffa)
        or a
        jr nz,.own
        ld (de),a
        jr .next
.own:   ld a,(de)
        or a
        ld a,1
        ld (de),a
        res 3,d
        set 2,d
        jr z,.save
        ld a,(de)
        cp (hl)
        jr z,.last
.save:  res 2,d
        ld a,(hl)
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
stage_scenery:
        nextreg $50,40
        nextreg $55,35
        ld hl,$5800
        ld de,$b800
        ld bc,768
        ldir
        ld hl,$0800
        ld de,$b800
        ld c,3
.page:  ld b,0
.byte:  ld a,(hl)
        or a
        jr z,.next
        res 3,h
        set 2,h
        ld a,(de)
        cp (hl)
        res 2,h
        jr nz,.stale
        ld a,(hl)
        ld (de),a
        set 3,h
        jr .next
.stale: set 3,h
        ld (hl),0
.next:  inc hl
        inc de
        djnz .byte
        dec c
        jr nz,.page
        ret

terrain_replay:
        ld (.native_sp+1),sp
        ld sp,terrain_stack_top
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

        ALIGN 256
pair_mask:
        DUP 4, pair_index
        DUP 256, bits
        db ((bits >> (7-2*pair_index)) & 1)*$f0 + ((bits >> (6-2*pair_index)) & 1)*$0f
        EDUP
        EDUP
        ASSERT $ <= $8000
        SAVEBIN "cyberun_cells.bin",cells_init,$-cells_init

; Overlay active only inside the four native drawing routines. $2000 is the
; mask bitmap, $3e00 the scratch mask and $3800 the dirty tile directory.
        ORG $1000
        MACRO START_PLOT entry_label, plot_routine
entry_label: push af
        ld a,r
        push af
        push bc
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $51,30
        push de
        push hl
        call bind_strokes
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
        START_PLOT rect_kernel, $a303
        START_PLOT direct_kernel, $a59f
        START_PLOT strip_kernel, $b336
        START_PLOT erase_strip_kernel, $b356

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
        push hl
        IF is_scratch
        ld h,$1e
        push af
        operation (hl)
        ld (hl),a
        pop af
        ld h,$3e
        ELSE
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
.same:  pop hl
        ld a,r
        IF is_scratch
        RESTORE_R 18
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
        ENDIF
        res 6,h
        set 5,h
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
        call nz,queue_stroke
        ld a,(de)
        cp (hl)
        jr z,.same
        ld (hl),a
        call mark_tile
.same:
        ENDIF
        inc hl
        inc de
        djnz .copy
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
        call nz,queue_stroke
        ld a,($3d50)
        RESTORE_R 4
        ret

queue_stroke:
        push bc
        push de
        push hl
        ld c,a
        ld de,($3d51)
        ld a,d
        or a
        jr nz,.append
        ld de,stroke_list
.append:
        ld a,h
        ld (de),a
        inc de
        ld a,l
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld ($3d51),de
        ld a,d
        cp $1e
        call nc,bind_strokes
        pop hl
        pop de
        pop bc
        ret

bind_strokes:
        ld hl,($3d51)
        ld a,h
        or a
        ret z
        ld de,stroke_list
        nextreg $54,45
        xor a
        ld ($3d52),a
        ; Page the pen plane only on a crossing of a vertical screen third.
        ld ($3d53),a
        push hl
.event: ld a,(de)
        inc de
        ld h,a
        ld a,(de)
        inc de
        ld l,a
        ld a,(de)
        inc de
        push de
        ld c,a
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        ld b,a
        add a,$58
        ld h,a
        ld a,(hl)
        and 7
        jr z,.normal
        bit 6,(hl)
        jr z,.normal
        add a,7
.normal:inc a
        ld h,b
        set 7,h
        cp (hl)
        jr z,.keep
        ld b,a
        ld a,(hl)
        or a
        jr nz,.mixed
        ld (hl),b
        jr .dirty
.keep:  pop hl
        jr .advance
.mixed:
        set 7,(hl)
        pop hl
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,42
        ld d,a
        ld a,($3d53)
        cp d
        jr z,.mapped
        ld a,d
        nextreg $55,a
        ld ($3d53),a
.mapped:
        ld a,b
        swapnib
        ld d,a
        call .packed
        DUP 4
        sla c
        jr nc,$+7
        ld a,(hl)
        and $0f
        or d
        ld (hl),a
        sla c
        jr nc,$+7
        ld a,(hl)
        and $f0
        or b
        ld (hl),a
        inc hl
        EDUP
.dirty: pop hl
        call mark_tile
.advance:
        pop de
        pop hl
        ld a,h
        cp d
        jr nz,.more
        ld a,l
        cp e
        jr z,.done
.more:  push hl
        jp .event
.done:  nextreg $55,5
        nextreg $54,4
        ret
.packed:
        add hl,hl
        add hl,hl
        ld a,h
        and 31
        or $a0
        ld h,a
        ret
        ALIGN 256
stroke_list:
        ASSERT $ <= $1a00
        ASSERT $ < $1f00
        SAVEBIN "cyberun_collector.bin",rect_kernel,$-rect_kernel

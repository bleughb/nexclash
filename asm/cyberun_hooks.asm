; Cyberun feasibility publisher. HL points to a validated packet in a private
; page outside slot 5. No game site calls this probe until the planner fits.
; Uploads: count, then [pattern half (0..127), atlas page, byte offset / 128].
; Bindings: count, then [slot, x, y, palette/flags, visible/pattern, 4bpp half].
; The caller must stage into unused pattern halves or publish within a border.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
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
; of the game's ROM with six short RST handlers. Slot 1 exposes the mask.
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
        push bc
        push de
        push hl
        push ix
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $53,31
        nextreg $54,30
        call live_frame
        nextreg $55,5
        nextreg $54,4
        nextreg $53,11
        HLIB_SPEED_OUT_SP
        pop af
        ld bc,$243b
        out (c),a
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp $c374                 ; displaced CALL at $f46c
; The random mixer at F24F samples arbitrary live game bytes, including
; instructions replaced by this probe. Keep its LD B,(HL) input original.
; Each selected page has a 256-byte XOR table. Unpatched bytes have a zero delta.
random_sample:
        ld b,(hl)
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
        ld a,($5c37)
        jp $f253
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
.ready: nextreg $55,35
        ld hl,$5800
        ld de,$b800
        ld bc,768
        ldir
        ld a,1
        ld (scene_dirty),a
        ld c,0
.cell:  ld h,high dirty
        ld l,c
        ld a,(hl)
        or a
        jr z,.next
        push bc
        ld a,c
        call cell_occupied
        pop bc
        jr z,.next
        push bc
        ld a,c
        rlca
        rlca
        and 3
        add a,32
        nextreg $55,a
        ld a,c
        and 63
        rrca
        ld h,a
        and 128
        ld l,a
        ld a,h
        and 31
        or $a0
        ld h,a
        ex de,hl
        ld l,c
        ld h,0
        ld a,c
        and $f0
        add a,a
        rl h
        add a,a
        rl h
        ld l,a
        ld a,c
        and 15
        add a,a
        or l
        ld l,a
        ld a,h
        add a,$58
        ld h,a
        call .band
        ld bc,32
        add hl,bc
        call .band
        pop bc
.next:  inc c
        ld a,c
        cp 192
        jr nz,.cell
        jp cells_present
.band:  call .ink
        push af
        inc hl
        call .ink
        ld c,a
        dec hl
        pop af
        ld b,8
.row:   DUP 4
        ld (de),a
        inc de
        EDUP
        push af
        ld a,c
        DUP 4
        ld (de),a
        inc de
        EDUP
        pop af
        djnz .row
        ret
.ink:   ld a,(hl)
        and 7
        jr z,.normal
        bit 6,(hl)
        jr z,.normal
        add a,7
.normal:inc a
        ld b,a
        swapnib
        or b
        ret
pen_rgb:
        db $00,0,$02,1,$a0,0,$a2,1,$14,0,$16,1,$b4,0,$b6,1
        db $03,1,$e0,0,$e7,1,$1c,0,$1f,1,$fc,0,$ff,1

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
        push bc
        ld bc,$243b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg $51,30
        ; Restore the incoming AF/BC before lending the game its registers.
        pop af
        ld ($3d47),a
        pop af
        ld ($3d48),a
        pop bc
        pop af
        call plot_routine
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
        ret

        MACRO MASK_OP entry_label, operation, is_scratch
entry_label:  push af
        push hl
        IF is_scratch
        ld h,$3e
        ELSE
        res 6,h
        set 5,h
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
        pop af
        operation (hl)
        ld (hl),a
        ret
        ENDM
        MASK_OP scratch_and, and, 1
        MASK_OP scratch_or, or, 1
        MASK_OP direct_and, and, 0
        MASK_OP direct_or, or, 0

mask_load:
        push af
        push hl
        push de
        res 6,h
        set 5,h
        ld a,(hl)
        ld d,$3e
        ld (de),a
        pop de
        pop hl
        pop af
        ldi
        ret
mask_store:
        push af
        push hl
        ld h,$3e
        ld a,(hl)
        ld h,d
        ld l,e
        res 6,h
        set 5,h
        cp (hl)
        jr z,.same
        ld (hl),a
        call mark_tile
.same:  pop hl
        pop af
        ldi
        ret
        ASSERT $ < $1f00
        SAVEBIN "cyberun_collector.bin",rect_kernel,$-rect_kernel

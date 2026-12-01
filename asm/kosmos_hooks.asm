; Kosmos 48K. The live ULA bitmap stays native. Shot attributes have a
; logical shadow; 4bpp sprites carry ink and opaque black over the ULA.
; Masked figures are bright white (ink 7, bright) with opaque black detail,
; whatever the scenery under them (owner, 2026-11-29).
FIGURE_INK EQU 7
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
        call open_shadow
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
        call flush_queue
        nextreg $69,0
        xor a
        ld (prefix_mode),a
        nextreg $55,5
        ld a,(game_speed)
        ld hl,(pace_target)
        call hlib_pace_wait
        ld a,(game_speed)
        nextreg 7,a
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
        push hl
        push de
        ld bc,$243b
        ld a,$56
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg $56,30
        call irq_work
        pop af
        nextreg $56,a
        pop de
        pop hl
        nextreg 7,0             ; scan the keyboard at the original Sinclair speed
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


masked_store:
        push af
        push bc
        push de
        push hl
        nextreg $56,30
        ld (bitmap_value),a
        ld (bitmap_address),hl
        ld a,1
        ld (display_busy),a
        call timed_fragment
        call fragment_done
        nextreg $55,5
        nextreg $56,0
        pop hl
        pop de
        pop bc
        pop af
        ld (hl),a
        inc hl
        inc ix
        jp $e76e

save_gate:
        ENTER_WORK
        ld a,1
        ld (display_busy),a
        call save_map
        call fragment_done
        EXIT_WORK
        ld hl,$4800
        jp $e783
flash_gate:
        ld hl,flash_screen
        jr transfer_gate
restore_gate:
        ld hl,restore_game
transfer_gate:
        push af
        push bc
        HLIB_SPEED_IN_SP
        nextreg $56,30
        pop af
        ld (transfer_speed),a
        pop bc
        pop af
        call .run
        push af
        ld a,(transfer_speed)
        nextreg 7,a
        nextreg $56,0
        pop af
        ret
.run:   jp (hl)
; Called at a game CALL, once for the whole character/string. Preserve A
; (the character) and the registers expected at the original print entry.
pickup_gate:
        push af
        ld a,($e36a)
        add a,96
        add a,a
        jr print_gate
bolt_gate:
        push af
        ld a,8
        nextreg $55,46
        ld (shot_print),a
        nextreg $55,5
print_gate:
        nextreg $56,30
        ld (print_id),a
        push bc
        HLIB_SPEED_IN_SP
        pop af
        ld (print_speed),a
        pop bc
        nextreg $56,0
        pop af
        call $fa59
        push af
        nextreg $56,30
        xor a
        ld (print_id),a
        nextreg $55,46
        ld (shot_print),a
        nextreg $55,5
        ld a,(print_speed)
        nextreg 7,a
        nextreg $56,0
        pop af
        ret

; PO-CHAR before LD A,8 / AND A. Its inner loop branches to $0BB7.
; Each aligned character occupies one tile. Most scenery prints touch
; a tile with no owned samples and can go straight to the original ROM.
char_gate:
        bit 1,(iy+1)
        jp nz,.resume
        ld a,h
        cp $50
        jp nc,.resume
        nextreg $56,30
        ld a,(print_id)
        or a
        jr nz,.work
        call occupied_glyph_tile
        jr nz,.work
        nextreg $56,0
        jp .resume
.work:  ENTER_WORK
        push bc
        push de
        push hl
        call hlib_debt_open
        pop hl
        pop de
        pop bc
        call print_glyph
        ; Keep all eight row submissions in the same 28 MHz window. The
        ; source can lie in a paged slot, so restore its map between stores.
        pop af
        ld (glyph_speed),a
        nextreg $54,4
        nextreg $55,5
        nextreg $56,0
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ; The normal screen path of PO-CHAR. OUT and the bitmap store complete
        ; together before continuing to the next native glyph byte.
        ld a,8
        and a
        bit 1,(iy+1)
        jr z,.screen
        jp $0bb1
.screen: ex de,hl
.row:   ex af,af'
        ld a,(de)
        and b
        xor (hl)
        xor c
        push af
        push bc
        push de
        push hl
        ld a,(hl)
        xor c                    ; this row's native stencil, source still mapped
        nextreg $56,30
        push ix
        call glyph_row
        pop ix
        call fragment_done
        nextreg $54,4
        nextreg $55,5
        nextreg $56,0
        pop hl
        pop de
        pop bc
        pop af
        ld (de),a
        ex af,af'
        jp c,$0bd3
        inc d
        inc hl
        dec a
        jr nz,.row
        push af
        push bc
        push de
        push hl
        nextreg $56,30
        call flush_queue
        nextreg $55,5
        xor a
        call hlib_debt_close
        ld a,(glyph_speed)
        nextreg 7,a
        nextreg $56,0
        pop hl
        pop de
        pop bc
        pop af
        jp $0bc5
.resume:
        ld a,8
        and a
        jp $0bab


 ; Page 46 stores sparse native attributes wherever a shot changed the ULA.
 ; Low address byte indexes a cell in the middle third of the attribute file.
valid           EQU $a000
logical         EQU $a100
saved_valid     EQU $a200
saved_clean     EQU $a300
saved_native    EQU $a400
next_valid      EQU $a800
next_logical    EQU $a900
display_source  EQU $a500
shot_print      EQU $a700
any_split       EQU $a701
attr_calls      EQU $a702
cells_changed   EQU $a703           ; interrupts left to check tiles (tile_pass)

attr_print:
        ld de,($5c8f)
        ld a,h
        cp $59
        jp nz,$0be8
        nextreg $55,46
        ld h,high valid
        ld a,(shot_print)
        or (hl)
        ld h,$59
        jr nz,.split
        nextreg $55,5
        jp $0be8
.split: push bc
        ld h,high valid
        ld a,(hl)
        ld h,$59
        or a
        jr z,.from_live
        ld h,high logical
.from_live:
        ld b,(hl)                ; old native attribute for the second PO-ATTR
        ld a,(shot_print)
        or a
        jr nz,.native
        ld h,$59                 ; a scenery glyph merges with the scenery ink
        call $0be8
.native: ld a,b
        ld h,high logical
        call $0be9               ; original contrast, INK 9 and PAPER 9 rules
        push af
        ld h,$59
        xor (hl)
        ld h,high valid
        ld (hl),a                ; zero iff both files agree
        jr z,.same
        ld (any_split),a
.same:
        ld h,$59
        pop af
        pop bc
        nextreg $55,5
        ret

attr_read:
        push af
        ld a,h
        cp $59
        jr nz,.ordinary
        nextreg $55,46
        ld a,(attr_calls)
        inc a
        ld (attr_calls),a
        ld h,high valid
        ld a,(hl)
        or a
        ld h,$59
        jr z,.mapped
        ld h,high logical
.mapped: pop af
        ld a,(hl)
        ld h,$59
        nextreg $55,5
        jp $2d28
.ordinary:
        pop af
        ld a,(hl)
        jp $2d28

save_attrs:
        push af
        nextreg $55,46
        ld a,(any_split)
        or a
        nextreg $55,5
        jr nz,.save_both
        pop af
        ld hl,$58c4
        jp $e8ad
.save_both:
        pop af
        ld hl,$58c4
        call $e8ad                ; game save first contains the clean ULA
        ENTER_WORK
        nextreg $55,46
        call remember_attrs
        EXIT_WORK
        ret
restore_attrs:
        push af
        nextreg $55,46
        ld a,2
        ld (cells_changed),a
        ld a,(any_split)
        or a
        nextreg $55,5
        jr nz,.load_both
        pop af
        ld hl,$e43c
        jp $e8a1
.load_both:
        pop af
        ENTER_WORK
        nextreg $55,46
        call prepare_attrs
        EXIT_WORK
        nextreg $55,46
        nextreg $56,30
        ld hl,display_source
        ld de,$58c4
        ld bc,440
        call copy_attrs
        nextreg $56,0
        ld hl,$e5f4               ; native end of the 440-byte source
        nextreg $55,5
        ret
attr_fill_row:
        push hl
        push af
        push bc
        nextreg $55,46
        ld a,2
        ld (cells_changed),a
        ld a,h
        cp $59
        jr nz,.native
        ld h,high valid
        ld b,e
        xor a
.clear: ld (hl),a
        inc l
        djnz .clear
.native: nextreg $55,5
        pop bc
        pop af
        pop hl
        push hl
        ld c,b
        ld b,e
        jp $e42d
attr_reset:
        push af
        push hl
        push bc
        nextreg $55,46
        ld hl,valid
        ld b,0
        xor a
.clear: ld (hl),a
        inc l
        djnz .clear
        ld a,2
        ld (cells_changed),a
        nextreg $55,5
        pop bc
        pop hl
        pop af
        ld a,($5c8d)
        jp $e659
        MACRO STRIP_GATE label, handler
label:  push hl
        ld hl,handler
        jr strip_enter
        ENDM
        STRIP_GATE strip_save,strip_save_work
        STRIP_GATE strip_move,strip_move_work
        STRIP_GATE strip_wrap,strip_wrap_work
        STRIP_GATE strip_fill,strip_fill_work
strip_enter:
        nextreg $56,30
        ex (sp),hl
        ret
strip_back:
        nextreg $54,4
        nextreg $55,5
        nextreg $56,0
        ret
room_paint:
        ; CALL replaced POP DE / EX DE,HL / LD (HL),E. Exchange
        ; the saved return PC around the original stack operand.
        ex (sp),hl
        pop de
        ex (sp),hl
        ld (hl),e
        nextreg $56,30
        jp forget_saved_colour
update_clock:
        push af
        nextreg $56,30
        call reset_plot_debt
        nextreg $56,0
        pop af
        ld hl,15
        jp $a7fa

dot_gate:
        push hl
        push af
        nextreg $56,30
        jp dot_work
dot_back:
        nextreg $56,0
        pop af
        pop hl
        ld (hl),a
        jp $0bdb
rom_end:
        ASSERT rom_end+20 < $3d00

; Page 30 holds hook code and state. Each 16x16 tile uses 128 packed bytes.
; Pages 42/43 retain saved pixels and 44/45 hold the live pixels. Page 46
; holds attribute exceptions; 48/49 retain flash colours and 50/51 hold the atlas.
        ORG $c000
        INCLUDE "lib/hlib_pixel_ownership.asm"

; Select the ink for the following eight rows before the native printer
; paints the attribute. The row hook receives each native glyph byte.
reset_plot_debt:
        xor a
        ld (HLIB_V_PACE+4),a
        ld (HLIB_V_PACE+5),a
        ld (print_count),a
        ld (print_count+1),a
        nextreg $55,46
        ld (attr_calls),a
        nextreg $55,5
        ret

occupied_glyph_tile:
        push hl
        ld hl,print_count
        inc (hl)
        jr nz,.counted
        inc hl
        inc (hl)
.counted:
        pop hl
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
        ret

print_glyph:
        push hl
        ld a,(print_id)
        or a
        ld a,15
        jr z,.shade
        call merged_ink
.shade: add a,a
        add a,a
        add a,a
        add a,a
        ld (glyph_shade+1),a
        pop hl
        call strip_address
        ld (glyph_pointer),hl
        ld (glyph_tile+1),a
        rlca
        rlca
        and 1
        add a,44
        ld (glyph_page+3),a
        ret

merged_ink:
        ; PO-ATTR's merge and contrast switches, using the native attribute.
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        cp $59
        jr nz,.native
        nextreg $55,46
        ld h,high valid
        ld a,(hl)
        or a
        ld h,$59
        jr z,.native
        ld h,high logical
.native:
        ld a,(hl)
        ld de,($5c8f)
        xor e
        and d
        xor e
        bit 6,(iy+$57)
        jr z,.paper
        and $c7
        bit 2,a
        jr nz,.paper
        xor $38
.paper: bit 4,(iy+$57)
        jr z,.ink
        and $f8
        bit 5,a
        jr nz,.ink
        xor 7
.ink:   ld e,a
        and $40
        rrca
        rrca
        rrca
        ld d,a
        ld a,e
        and 7
        or d
        ret nz
        ld a,8
        ret

; A is the ROM glyph XOR its inverse mask; B is the native screen keep
; mask. A marked glyph replaces this row. Scenery retains only bits the
; printer preserved and did not toggle. Four packed pairs fit one ZX byte.
glyph_row:
        ld c,a
        ld a,1
        ld (display_busy),a
glyph_page: nextreg $54,44
        ld de,(glyph_pointer)
        ld a,(print_id)
        or a
        ld a,c
        jr nz,glyph_bits_ready
        cpl
        and b
glyph_bits_ready: ld c,a
        and 15
glyph_shade: or 0
        ld l,a
        ld h,high glyph_right
        push hl
        ld a,c
        swapnib
        xor l
        and 15
        xor l
        ld l,a
        ld b,0
        ld a,(print_id)
        or a
        jr z,.keep
        MACRO STORE_PAIR
        ld a,(de)
        xor (hl)
        or b
        ld b,a
        ld a,(hl)
        ld (de),a
        inc de
        ENDM
        ; Each page supplies a pair of the current nibble, high pair first.
        inc h
        STORE_PAIR
        dec h
        STORE_PAIR
        pop hl
        inc h
        STORE_PAIR
        dec h
        STORE_PAIR
        jr .next
.keep:
        MACRO KEEP_PAIR
        ld a,(de)
        and (hl)
        ld c,a
        ld a,(de)
        xor c
        or b
        ld b,a
        ld a,c
        ld (de),a
        inc de
        ENDM
        inc h
        KEEP_PAIR
        dec h
        KEEP_PAIR
        pop hl
        inc h
        KEEP_PAIR
        dec h
        KEEP_PAIR
.next:  ex de,hl
        ld de,4
        add hl,de
        ld (glyph_pointer),hl
        ld a,b
        or a
        ret z
glyph_tile: ld a,0
        jp mark_fragment
glyph_pointer: dw 0

 ; The two native CALL $22DF sites erase and redraw each travelling star.
 ; The energy bars also use PLOT. They stay on the ULA.
dot_work:
        push ix
        ld ix,0
        add ix,sp
        ld a,(ix+9)
        cp $ce
        jr nz,.erase
        ld a,(ix+8)
        cp $6f                 ; $CE6C + 3: draw point
        jp nz,.done
        jr .point
.erase: cp $cd
        jp nz,.done
        ld a,(ix+8)
        cp $af                 ; $CDAC + 3: erase point
        jp nz,.done
.point: push bc
        push de
        HLIB_SPEED_IN_SP
        ld a,1
        ld (display_busy),a
        ld b,(ix-1)             ; native PLOT keep mask, saved before speed read
        ld l,(ix+4)
        ld h,(ix+5)
        ld a,(ix+9)
        cp $ce
        ld a,0
        jr nz,.colour
        push hl
        push bc
        call merged_ink
        pop bc
        pop hl
.colour:
        push af
        push bc
        call strip_address
        ld (paint_tile),a
        rlca
        rlca
        and 1
        add a,44
        nextreg $54,a
        pop bc
        ld a,b
        cpl
.pair:  add a,a
        jr c,.high
        add a,a
        jr c,.low
        inc hl
        jr .pair
.high:  pop af
        swapnib
        ld b,a
        ld a,(hl)
        and 15
        jr .store
.low:   pop af
        ld b,a
        ld a,(hl)
        and $f0
.store: or b
        ld (hl),a
        ld a,(paint_tile)
        call queue_tile
        call fragment_done
        nextreg $54,4
        nextreg $55,5
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
.done:  pop ix
        jp dot_back

save_map:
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
        ld (hl),b
        or b
        jr z,.next
        ld a,(tile_id)
        call tile_address
        ld h,d
        ld l,e
        res 5,h
        nextreg $54,45
        nextreg $55,43
        ld bc,128
        ldir
.next:  ld a,(tile_id)
        inc a
        cp 128
        jr nz,.loop
        ret

restore_game:
        push af
        call restore_prepare
        pop af
        ld hl,$9e00
        ld de,$4800
        ld bc,2048
        jp restore_native
restore_prepare:
        ; A saved or live figure can cover this byte. All eight ZX
        ; scanline pages use the same character row and column in L.
        push ix
        ld ix,restore_touch
        ld hl,active_tiles+64
        ld de,saved_tiles+64
        ld c,4
.band:  ld b,16
.pair:  ld a,(de)
        or (hl)
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+32),a
        ld (ix+33),a
        inc hl
        inc de
        inc ix
        inc ix
        djnz .pair
        push de
        ld de,32
        add ix,de
        pop de
        dec c
        jr nz,.band
        pop ix
        ret
restore_native:
.loop:  push af
        push hl
        ld l,e
        ld h,high restore_touch
        ld a,(hl)
        or a
        jr z,.unchanged
        push bc
        push de
        ld a,1
        ld (display_busy),a
        ld h,d
        ld l,e
        ld bc,0                 ; no mask bits: copy the saved packed row
        call stream_row
        pop de
        push de
        ld a,e
        and 31
        cp 31
        call z,flush_queue
        call fragment_done
        nextreg $54,4
        nextreg $55,5
        pop de
        pop bc
.unchanged:
        pop hl
        pop af
restore_byte:
        ldi
        jp pe,restore_native.loop
        push af
        push bc
        push de
        push hl
        call flush_queue
        nextreg $55,5
        pop hl
        pop de
        pop bc
        pop af
        ret
transfer_speed: db 0
glyph_speed: db 0
; HL is the original ZX screen address. The two tables map its low
; byte into the packed 16x16 tile in the middle bank of the playfield.
timed_fragment:
        ; The native IX runs from $5B00 through 16 or 96 source bytes.
        ld a,ixl
        or a
        call z,prepare_and_map
dispatch_cut: jp fragment_commands
at_cut:
        ld a,ixl
        or a
        call z,hold_first
        ld a,ixl
cut_index: cp 96
        call z,cross_scan
fragment_commands:
        ld hl,(next_fragment)
        ld a,(hl)
        ld (paint_tile),a
        ld e,a
        ld d,0
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld (next_fragment),hl
        ld a,c
        or a
        jr z,.count
        ld hl,requested_length
        add hl,de
        ld (hl),c
        ld hl,requested_visible
        add hl,de
        ld (hl),b
        ld a,e
        call mark_fragment
.count: call stage_bitmap
dispatch_row: jp regular_commit
scanned_row:
        ld a,ixl
last_change: cp 0
        jr nz,.row
        call commit_clock
        call flush_queue
.row:   ld a,(row_bytes_left)
        dec a
        ld (row_bytes_left),a
        ret nz
        ld a,($e759)
        ld (row_bytes_left),a
        ld hl,(native_row)
        ld de,8
        add hl,de
        ld (native_row),hl
        ; Queue submission of already eligible rows in groups.
        ld a,(row_parity)
        inc a
        and 3
        ld (row_parity),a
        ret nz
        jp flush_queue
hold_first:
        ld a,(native_page)
        or a
        ret z
        ld hl,(first_hold)
        jp hold_after_scan
cross_scan:
        call flush_queue
        ld hl,(top_scan)
        ld de,24
        add hl,de
        jp hold_after_scan
ordinary_clock:
        ld hl,fragment_commands
        ld (dispatch_cut+1),hl
        ld hl,regular_commit
        ld (dispatch_row+1),hl
        nextreg $55,5
        ret
distant_commit:
        ; All figure fetches are clear of this draw interval. Buffer until
        ; the last visible change, then publish before the next top-row scan.
        ld a,(last_change+1)
        cp ixl
        ret nz
        call commit_clock
        jp flush_queue
distant_clock:
        ld hl,fragment_commands
        ld (dispatch_cut+1),hl
        ld hl,distant_commit
        ld (dispatch_row+1),hl
        nextreg $55,5
        ret
regular_commit:
        ld a,ixl
        ld b,a
        ld a,(last_change+1)
        cp b
        jr nz,.more
        call fixed_row
        call flush_queue
        ; The ordinary row end advances the deadline only once.
        ld a,1
        ld (waited),a
.more:  ld a,(row_bytes_left)
        dec a
        ld (row_bytes_left),a
        ret nz
        ld a,($e759)
        ld (row_bytes_left),a
        ld a,(waited)
        or a
        call z,fixed_row
        xor a
        ld (waited),a
        ld a,(row_parity)
        inc a
        and 3
        ld (row_parity),a
        jp z,flush_queue
        ld a,(HLIB_V_PACE+1)
        or a
        ret nz
        ld a,(paint_tile)
        and $70
        ld b,a
        ld a,(HLIB_V_PACE)
        sub b
        add a,10
        cp 28
        ret nc
        jp flush_queue
waited: db 0
row_parity: db 0

commit_clock:
        ld a,(native_page)
        or a
        jp z,wait_for_row
        nextreg $55,a
        nextreg $54,31
        ld a,ixl
        call byte_time
        nextreg $54,4
        ld de,(HLIB_V_PACE+4)
        or a
        sbc hl,de
        ret c
        ; Staging the following row and transferring a tile take time.
        ld de,96
 or a
        sbc hl,de
        ret c
        ld b,4
.scale: srl h
        rr l
        djnz .scale
        jp wait_for_row.elapsed

prepare_and_map:
        call prepare_plot
        nextreg $54,4
        ret
prepare_plot:
        xor a
        ld (row_parity),a
        ld (waited),a
        ld (last_change+1),a
        push hl
        ld hl,saved_tiles+64
        ld b,64
        xor a
.saved: or (hl)
        inc hl
        djnz .saved
        ld hl,compose_fragment
        jr nz,.known
        ld hl,compose_empty
        nextreg $54,52
.known: ld (compose_select+1),hl
        pop hl
        push ix
        ld de,fragments
        ld (next_fragment),de
        ld (write_fragment),de
        ld a,($e75e)
        ld (plot_mask+2),a
        call cell_info
        ld a,($e752)
prepare_row:
        push af
        push hl
        ld a,($e759)
        ld (row_bytes_left),a
        ld b,a
prepare_byte:
        push bc
        push hl
plot_mask: ld c,(ix+96)
        ld b,(ix+0)
compose_select: call compose_fragment
        inc ix
        pop hl
        inc hl
        pop bc
        djnz prepare_byte
        pop hl
        inc h
        ld a,h
        and 7
        jr nz,.advance
        ld a,l
        add a,32
        ld l,a
        jr c,.band
        ld a,h
        sub 8
        ld h,a
.band:  call cell_info
.advance:
        pop af
        dec a
        jr nz,prepare_row
        pop ix
        ret

 ; Page 52 contains two consecutive pair tables per ink. When the saved
 ; plane is empty the whole masked row comes directly from four lookups.
 ; Until the first native store, the drained bitmap journal is scratch.
 ; Four consecutive columns select distinct entries even across a tile boundary.
cell_info:
        push hl
        ld a,h
        and $18
        rlca
        rlca
        rlca
        ld (cell_band+1),a
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        ld a,($e759)
        ld b,a
        nextreg $55,46
.cell:  push hl
        ld a,$80|16|(FIGURE_INK*2) ; the bright pair tables for the figure ink
        ld h,high bitmap_link
        ld (hl),a
        ld h,high row_tile
        ld a,(hl)
cell_band: or 64
        ld e,a
        ld d,0
        push hl
        ld hl,active_tiles
        add hl,de
        ld a,(hl)
        pop hl
        or a
        ld a,e
        jr z,cell_store
        or $80
cell_store:
        ld h,high bitmap_link+1
        ld (hl),a
        pop hl
        inc l
        djnz cell_info.cell
        pop hl
        ret

compose_empty:
        ld a,h
        ld h,high bitmap_link
        ld e,(hl)
        inc h
        ld d,(hl)
        ld h,a
        ld a,e
        ld (empty_colour+1),a
        ld a,d
        ld (empty_tile+1),a
        or c
        ; For an inactive tile and an empty stencil the packed row remains zero.
        bit 7,d
        jr nz,.compose
        ld a,c
        or a
        jr nz,.compose
        ld hl,(write_fragment)
        ld (hl),d
        inc hl
        ld (hl),a
        inc hl
        inc hl
        ld (write_fragment),hl
        ret
.compose:
        ld a,h
        and 7
        rlca
        rlca
        rlca
        ld e,a
        ld h,high row_low
        ld a,(hl)
        or e
        ld e,a
        inc h
        ld d,(hl)
empty_tile: ld a,0
        and 127
        ld hl,(write_fragment)
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        set 5,d
        push de
        rlca
        rlca
        and 1
        add a,44
        nextreg $55,a
        inc hl
        ld (hl),a
        push hl
        inc hl
        ex de,hl
        ld a,c
        or a
        jr nz,empty_ink
        DUP 4
        ld (de),a
        inc de
        EDUP
        jr empty_finish
empty_ink:
        ld a,b
        swapnib
        xor c
        and 15
        xor c
        ld l,a
empty_colour: ld h,$80
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        ; The low nibble lookup needs mask in the high half, art in the low.
        ld a,c
        swapnib
        xor b
        and $f0
        xor b
        ld l,a
        dec h
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
empty_finish:
        pop hl
        pop de
        jp prefix_prepare

compose_fragment:
        ; The masked blitter has no colour argument. Every masked figure
        ; takes the bright figure ink, not the ink of the cell under it.
        ld a,$80|(FIGURE_INK*4)
        ld (atlas_base+1),a
        nextreg $54,51          ; bright inks: eight 1 KiB tables per 8 KiB page
        call packed_address
        push hl
        ld hl,(write_fragment)
        ld a,(paint_tile)
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        inc hl
        ex de,hl
        pop hl
        ld a,c
        or a
        jr nz,.masked
        DUP 4
        ldi
        EDUP
        jr .ready
.masked:
        call compose_masked
.ready: ld hl,(write_fragment)
        ld a,(hl)
        rlca
        rlca
        and 1
        add a,44
        nextreg $55,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        set 5,d
        inc hl
prefix_prepare:
        ld (write_fragment),hl       ; only the first three command bytes survive
        push hl
        inc hl
        ld bc,0
        DUP 4
        ld a,(de)
        xor (hl)
        or c
        ld c,a
        ld a,(hl)
        ld (de),a
        or b
        ld b,a
        inc de
        inc hl
        EDUP
        pop hl
        dec hl                     ; +2 visibility, +1 length (zero for no change)
        ld a,c
        or a
        jr nz,.changed
        dec hl
        ld (hl),a
        ret
.changed:
        ld a,ixl
        ld (last_change+1),a
        dec de
        ld a,e
        and 127
        inc a
        dec hl
        ld (hl),a                   ; bytes eligible for hardware publication
        inc hl
        ld a,b
        or a
        jr nz,.used
        ; Rows already visited contain new texels, later rows still contain
        ; their old texels. Determine visibility at this exact command.
        ld a,e
        and 128
        ld e,a
        ld b,128
.check: ld a,(de)
        or a
        jr nz,.used
        inc de
        djnz .check
.used:  ld (hl),a
        ret

; Restore uses live and saved packed pixels at the native machine address.
stream_row:
        nextreg $54,45           ; the game's restore is always $4800..$4FFF
        call packed_address
        jp copy_saved_row

packed_address:
        ld a,h
        and $18
        rlca
        rlca
        rlca
        ld (tile_band+1),a
        ld a,h
        and 7
        add a,a
        add a,a
        add a,a
        ld d,a
        ld h,high row_low
        ld a,(hl)
        or d
        ld e,a
        inc h
        ld d,(hl)
        inc h
        ld a,(hl)
tile_band: or 64
        ld (paint_tile),a
        rlca
        rlca
        and 1
        add a,42                 ; packed copy from the native save operation
        nextreg $55,a
        ld h,d
        ld l,e
        set 5,h
        ret
copy_saved_row:
        ; Empty stencil: restore the four saved colours.
        ld b,0
        DUP 4
        ld a,(de)
        xor (hl)
        or b
        ld b,a
        ld a,(hl)
        ld (de),a
        inc de
        inc hl
        EDUP
        ld a,b
        or a
        ret z
        ld a,(paint_tile)
        jp mark_fragment
compose_masked:
        push hl
        push de
        ld a,c
        and $f0
        ld d,a
        ld a,b
        swapnib
        and 15
        or d
        call atlas_address
        ld (stream_left+2),hl
        ld a,c
        swapnib
        and $f0
        ld d,a
        ld a,b
        and 15
        or d
        call atlas_address
        ld (stream_right+2),hl
        pop de
        pop hl
        push ix
        ld b,0
stream_left: ld ix,0
        call merge_four
stream_right: ld ix,0
        call merge_four
        pop ix
        ret
queue_tile:
        call mark_fragment
        jp flush_queue
mark_fragment:
        ld e,a
        ld d,0
        ld hl,dirty
        add hl,de
        bit 0,(hl)
        ret nz
        ; Mark the tile before incrementing the count. An interrupt that
        ; lands before the count changes will leave this entry to the producer.
        ; Bits 4-7 keep the tile's hidden cells (tile_cells).
        set 0,(hl)
        ld hl,(queue_end)
        ld (hl),a
        inc hl
        ld (queue_end),hl
        ret
merge_four:
        DUP 2, pix
        ld a,(hl)
        and (ix+pix)
        or (ix+2+pix)
        ld (de),a
        inc hl
        inc de
        EDUP
        ret
fragment_done:
        xor a
        ld (display_busy),a
        ld a,(irq_due)
        or a
        ret z
flush_queue:
        ld a,1
        ld (display_busy),a
        xor a
        ld (irq_due),a
        ld hl,(queue_end)
.loop:  ld de,queue
        or a
        sbc hl,de
        jr z,.done
        add hl,de
        dec hl
        ld (queue_end),hl
        ld a,(hl)
        ld e,a
        ld d,0
        ld hl,dirty
        add hl,de
        res 0,(hl)
        ld (tile_id),a
        call publish_live
        call publish_bitmap
        ld hl,(queue_end)
        jr .loop
.done: xor a
        ld (display_busy),a
        ret
display_busy: db 0
irq_due: db 0
queue_end: dw queue
queue: ds 128

; A=tile. DE points to its packed base in slot 5.
tile_address:
        ld e,a
        and 63
        srl a
        or $a0
        ld d,a
        ld a,e
        and 1
        rrca
        ld e,a
        ret
publish_live:
        ld a,(prefix_mode)
        or a
        jp nz,publish_prefix
publish_full:
        ld a,(tile_id)
        call tile_address
        ld a,(tile_id)
        rlca
        rlca
        and 1
        add a,44
        nextreg $55,a
        ex de,hl
        ld (upload_addr),hl
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,visible_byte
        add hl,de
        ld c,(hl)
        push hl
        ld hl,(upload_addr)
        ld a,l
        or c
        ld l,a
        ld a,(hl)
        or a
        jr nz,.known
        ld hl,(upload_addr)
        ld b,16
        xor a
.scan:  DUP 8
        or (hl)
        jr nz,.found
        inc hl
        EDUP
        djnz .scan
        jr .known
.found: ld c,l
        res 7,c
        ex (sp),hl
        ld (hl),c
        ex (sp),hl
.known: pop hl
.visible:
        ld c,a
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld (hl),c
        ld a,(tile_id)
        nextreg $34,a
        ld a,c
        or a
        jr nz,publish_upload
        nextreg $38,0
publish_off:
        ret
publish_upload:
        ; The original shows nothing in a cell whose ink and paper match
        ; (the frame's sides, the margins, a room being repainted).
        ld a,(tile_id)
        call tile_cells
        jp nz,publish_masked
        ld a,(dma_configured)
        or a
        call z,configure_pattern_dma
        ld a,(tile_id)
        ; OUT 303B selects the 256-byte pattern; bit 7 selects its upper half.
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(upload_addr)
        ld bc,$006b
        ld a,$7d
        out (c),a
        out (c),l
        out (c),h
        ld a,128
        out (c),a
        xor a
        out (c),a
        ld a,$cf
        out (c),a
        ld a,$87
        out (c),a
show_tile:
        ld a,(tile_id)
        nextreg $34,a
        srl a
        or $c0
        nextreg $38,a
publish_on:
        ret
 ; The blitter walks each tile top to bottom and left to right. Earlier
 ; texels can be resent, while later texels stay in the hardware pattern.
publish_prefix:
        ld a,(tile_id)
        call tile_cells
        ld b,a                  ; B: hidden cells now, C: when last sent, E: tile
        ld hl,requested_visible
        add hl,de
        ld a,(hl)
        ld hl,active_tiles
        add hl,de
        ld d,(hl)               ; D: the tile's content before
        ld (hl),a
        or a
        jr z,.hide
        ld a,b
        cp $f0
        jr z,.hide
        or a
        jr nz,.whole            ; some cells hidden: the whole tile without them
        or c
        jr z,.plain
        ld a,d                  ; sent with cells left out: send it whole
        or a
        jr nz,.whole
.plain: ld c,d
        ld d,0
        ld a,c
        or a
        jr nz,.ready
        ; A hidden pattern may contain stale bytes after a scenery erase.
        ; Zero its whole pattern before exposing a partial first upload.
        push de
        nextreg $55,46
        ld hl,clear_pattern
        ld e,128
        call upload_prefix
        pop de
.ready: ld hl,requested_length
        add hl,de
        ld b,(hl)
        ld a,e
        call tile_address
        ex de,hl
        ld a,(tile_id)
        rlca
        rlca
        and 1
        add a,44
        nextreg $55,a
        ld e,b
        call upload_prefix
        ld a,(tile_id)
        nextreg $34,a
        srl a
        or $c0
        nextreg $38,a
        jp publish_on
.whole: jp publish_full           ; the whole tile, its hidden cells left out
.hide:  ld a,(tile_id)
        nextreg $34,a
        nextreg $38,0
        jp publish_off
upload_prefix:
        ld a,(tile_id)
        rrca
        ld bc,$303b
        out (c),a
        ld bc,$006b
        ld a,$7d
        out (c),a
        out (c),l
        out (c),h
        out (c),e
        xor a
        out (c),a
        ld a,$cf
        out (c),a
        ld a,$87
        out (c),a
        ret
prefix_mode: db 0
requested_length: ds 128
requested_visible: ds 128
clear_pattern EQU $bf00
dma_configured: db 0
configure_pattern_dma:
        ld a,1
        ld (dma_configured),a
        ld hl,pattern_dma
        ld bc,(pattern_dma_end-pattern_dma)*256+$6b
        otir
        ret
pattern_dma:
        db $83,$c3,$7d
pattern_dma_source:
        dw 0,128
        db $14,$28,$ad
        dw $005b
        db $82
pattern_dma_end:
 ; Seed a private copy of the displayed screen before the plot's first write.
 ; Only the masked loop displays bank 7. The original store still writes bank 5.
open_shadow:
        ld a,1
        ld (display_busy),a
        nextreg $55,14
        ld hl,screen_dma
        ld bc,(screen_dma_end-screen_dma)*256+$6b
        otir
        call configure_pattern_dma
        ld a,1
        ld (prefix_mode),a
        nextreg $69,$40
        nextreg $55,5
        jp fragment_done
screen_dma:
        db $83,$c3,$7d
        dw $4000,6912
        db $14,$10,$ad
        dw $a000
        db $82,$cf,$87
screen_dma_end:

 ; IXL is the index of this byte in the native plot (0..95). A byte occurs
 ; only once in that plot. Link changed bitmap bytes to their sprite tile.
stage_bitmap:
        ld hl,(bitmap_address)
        ld a,(bitmap_value)
        cp (hl)
        ret z
        ld e,a
        ld a,(paint_tile)
        ld c,a
        ld b,0
        ld hl,dirty
        add hl,bc
        bit 0,(hl)
        jr nz,.pending
        ld hl,(bitmap_address)
        set 7,h
        res 6,h
        set 5,h
        nextreg $55,14
        ld (hl),e
        ret
.pending:
        ld hl,bitmap_head
        add hl,bc
        ld d,(hl)
        ld a,ixl
        inc a
        ld (hl),a
        ld l,a
        ld h,high bitmap_link
        ld (hl),d
        set 7,l
        ld (hl),e
        ld de,(bitmap_address)
        inc h
        ld (hl),d
        res 7,l
        ld (hl),e
        ret

 ; Hardware has taken this tile. Apply exactly its queued bytes to the
 ; displayed copy. Game state, including IRQ-time bank 5 reads, stays native.
publish_bitmap:
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,bitmap_head
        add hl,de
        xor a
        cp (hl)
        ret z
        ld c,(hl)
        ld (hl),a
        nextreg $55,14
.loop:  ld l,c
        ld h,high bitmap_link
        ld c,(hl)
        set 7,l
        ld a,(hl)
        inc h
        ld d,(hl)
        res 7,l
        ld e,(hl)
        set 7,d
        res 6,d
        set 5,d
        ld (de),a
        ld a,c
        or a
        jr nz,.loop
        ret
bitmap_address: dw 0
bitmap_value: db 0
bitmap_head: ds 128
visible_byte: ds 128

pace_begin:
        nextreg $55,46
        ld a,(attr_calls)
        ld d,12                  ; 1/16 lines for the guarded ATTR read
        ld e,a
        mul d,e
        xor a
        ld (attr_calls),a
        nextreg $55,5
        ex de,hl
        call hlib_debt_add
        ld hl,(print_count)
        ld de,0
        ld (print_count),de
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        call hlib_debt_add
        ld a,($e759)
        cp 4
        jr nz,.generic
        ld a,(game_speed)
        or a
        jr nz,.generic
        nextreg $54,31
        call open_native_clock
        nextreg $54,4
        ret
.generic:
        xor a
        ld (native_page),a
        call ordinary_clock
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
        ; Native draw loop: 24 four-byte rows or eight two-byte rows.
        ; Keep deadlines cumulative from entry, including shifted-art setup.
        ex de,hl
        ld a,($e759)
        cp 2
        ld de,25*60+128
        ld a,60
        jr nz,.interval
        ld de,9*36+48
        ld a,36
.interval:
        ld (row_step),a
        or a
        sbc hl,de
        ; Charging external work before this window also locates the first
        ; visible store within the game update.
        ld de,(HLIB_V_PACE+4)
        or a
        sbc hl,de
        jr nc,.start
        ld hl,0
.start: ld (row_target),hl
        jp hlib_pace_open

 ; The original shift and copy loops cross different active display
 ; and border intervals on each call. Index by beam phase and X shift.
hold_after_scan:
        bit 7,h
        ret nz
        ld de,(HLIB_V_PACE+4)
        ld b,4
.debt:  srl d
        rr e
        djnz .debt
        or a
        sbc hl,de
        ret c
        jp wait_for_row.elapsed
first_hold: dw 0
table_start: dw 0
top_scan: dw 0
predicted_origin: dw 0
native_page: db 0
native_row: dw 0
fixed_row:
wait_for_row:
        ld hl,(row_target)
        ld a,(row_step)
        ld e,a
        ld d,0
        add hl,de
        ld (row_target),hl
        ; Read the wrapped raster clock throughout the draw. Retain the
        ; shared limiter's running elapsed count for the remaining rows.
        ld a,(game_speed)
        add a,4
        ld b,a
.scale: srl h
        rr l
        djnz .scale
.elapsed:
        push hl
        call hlib_pace_tick
        pop de
        ld bc,512
.poll:  ld hl,(HLIB_V_PACE+2)
        or a
        sbc hl,de
        ret nc
        push de
        push bc
        call hlib_pace_tick
        pop bc
        pop de
        dec bc
        ld a,b
        or c
        jr nz,.poll
        ret
row_step: db 0
row_target: dw 0
row_bytes_left: db 0
next_fragment: dw fragments
write_fragment: dw fragments
fragments: ds 96*3+5

pace_large:
        dw 2965, 3519, 4074, 4628, 5182, 5736, 6291, 6845
pace_small:
        dw 955, 1042, 1129, 1217, 1303, 1391, 1478, 1566
game_speed: db 0
pace_target: dw 0
HLIB_V_PACE: ds 26
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"

print_speed: db 0
print_id: db 0
keep: db 0
inverse: db 0
tile_id: db 0
zeroes: ds 8
glyph: ds 8
active_tiles: ds 128
dirty: ds 128
saved_tiles: ds 128
upload_addr: dw 0
paint_tile: db 0

; Each atlas entry describes four pixels: two keep masks and two packed
; colours. No figure bytes go into the patch. The game supplies both nibbles.
atlas_address:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
atlas_base: add a,$80
        ld h,a
        ret

        ALIGN 256
restore_touch EQU bitmap_link
row_low:
        DUP 256, x
        db (x & 2)*64 | (x & 32)*2 | (x & 1)*4
        EDUP
row_high:
        DUP 256, x
        db $80 | ((x & $c0) >> 3) | ((x & 31) >> 2)
        EDUP
row_tile:
        DUP 256, x
        db ((x & $c0) >> 2) | ((x & 31) >> 1)
        EDUP
glyph_right:
        DUP 16, shade
        DUP 16, nib
        db ((nib >> 1) & 1)*shade*16 | (nib & 1)*shade
        EDUP
        EDUP
glyph_left:
        DUP 16, shade
        DUP 16, nib
        db ((nib >> 3) & 1)*shade*16 | ((nib >> 2) & 1)*shade
        EDUP
        EDUP
print_count: dw 0
remember_attrs:
        ld hl,valid
        ld de,saved_valid
        ld bc,256
        ldir
        ld hl,$5900
        ld de,saved_clean
        ld bc,256
        ldir
        ld hl,logical
        ld de,saved_native
        ld bc,256
        ldir
        ld hl,valid
        ld de,$e478
.loop:  ld a,(hl)
        or a
        jr z,.next
        inc h
        ld a,(hl)
        ld (de),a
        dec h
.next:  inc de
        inc l
        jr nz,.loop
        ret
prepare_attrs:
        ld hl,$e43c
        ld de,display_source
        ld bc,440
        ldir
        ld hl,saved_valid
        ld de,display_source+60
.loop:  ld a,(hl)
        or a
        jr z,.flag
        ld a,(de)
        ld h,high saved_native
        cp (hl)
        jr nz,.overwritten
        ld h,high next_logical
        ld (hl),a
        ld h,high saved_clean
        ld a,(hl)
        ld (de),a
        ld h,high saved_valid
        ld a,(hl)
        jr .flag
.overwritten:
        xor a
.flag:  ld h,high next_valid
        ld (hl),a
        ld h,high saved_valid
        inc de
        inc l
        jr nz,.loop
        ret
copy_attrs:
.loop:  push af
        ld a,d
        cp $59
        jr nz,.copy
        push hl
        ld l,e
        ld h,high next_valid
        ld a,(hl)
        ld h,high valid
        ld (hl),a
        ld h,high next_logical
        ld a,(hl)
        ld h,high logical
        ld (hl),a
        pop hl
.copy:  pop af
attr_byte:
        ldi
        jp pe,copy_attrs.loop
        ret
; Each of the two native inversions lasts several reads of the raster.
; Save the original packed colours so inverting a yellow glyph twice returns yellow.
flash_screen:
        push de
        ld a,(flash_phase)
        xor 1
        ld (flash_phase),a
        ld hl,$4000
        ld b,24
.block: push bc
        push hl
        call hlib_pace_open
        pop hl
        ld b,0
.byte:  ld a,(hl)
        xor $ff
        push af
        push bc
        push hl
        ld a,h
        cp $50
        jp nc,flash_screen.scenery
        ld a,h
        and 8
        rlca
        rlca
        rlca
        ld d,a
        ld a,h
        and 7
        add a,a
        add a,a
        add a,a
        ld c,a
        ld h,high row_tile
        ld a,(hl)
        or d
        ld (paint_tile),a
        ld e,a
        ld d,0
        push hl
        ld hl,active_tiles
        add hl,de
        ld a,(hl)
        pop hl
        or a
        jp z,flash_screen.scenery
        ld a,1
        ld (display_busy),a
        ld h,high row_low
        ld a,(hl)
        or c
        ld e,a
        inc h
        ld d,(hl)
        ld a,(paint_tile)
        rlca
        rlca
        and 1
        add a,44
        nextreg $54,a
        add a,4
        nextreg $55,a
        ld h,d
        ld l,e
        set 5,h
        ld a,(flash_phase)
        or a
        jr z,.restore
        DUP 4
        ld a,(de)
        ld (hl),a
        push hl
        ld l,a
        ld h,high flash_colours
        ld a,(hl)
        pop hl
        ld (de),a
        inc hl
        inc de
        EDUP
        jr .queue
.restore:
        DUP 4
        ldi
        EDUP
.queue: ld a,(paint_tile)
        call queue_tile
        call fragment_done
.scenery:
        pop hl
        pop bc
        pop af
flash_write:
        ld (hl),a
        inc hl
        djnz .again
        push af
        push hl
        call flush_queue
        ld hl,735                ; 256 iterations at 40 original T per byte
        ld a,(transfer_speed)
        call hlib_pace_wait
        pop hl
        pop af
        pop bc
        djnz .next
        nextreg $54,4
        nextreg $55,5
        pop de
        ret
.again: jp flash_screen.byte
.next:  jp flash_screen.block
flash_phase: db 0
        ALIGN 256
flash_colours:
        DUP 16, left
        DUP 16, right
        db (((left+15)/16)*8 + 7*((1 << left) >> 8 & 1))*16 | (((right+15)/16)*8 + 7*((1 << right) >> 8 & 1))
        EDUP
        EDUP
irq_work:
        ld a,1
        ld (irq_due),a
        ld a,(display_busy)
        or a
        ret nz
        dec b
        ld a,$55
        out (c),a
        inc b
        in a,(c)
        push af
        call tile_pass
        call flush_queue
        pop af
        nextreg $55,a
        ret
; Scroll ownership follows the same source and destination byte as the ULA.
 ; The first scanline can wrap through the game's 32-byte scratch at $5BE0.
        MACRO STRIP_BEGIN kind_value
        push af
        push bc
        HLIB_SPEED_IN_SP
        pop af
        ld (strip_speed),a
        ld a,kind_value
        ld (strip_mode),a
        pop bc
        pop af
        ENDM
strip_save_work:
        STRIP_BEGIN 0
        call strip_block
        pop hl
        push hl
        ld hl,$e861
        ex (sp),hl
        jp strip_finish
strip_move_work:
        STRIP_BEGIN 1
        call strip_block
        pop bc
        push hl
        ld hl,$e881
        ex (sp),hl
        jp strip_finish
strip_wrap_work:
        STRIP_BEGIN 2
        call strip_block
        jp strip_finish
strip_fill_work:
        STRIP_BEGIN 3
.loop:  push af
        push bc
        push de
        push hl
        ex de,hl
        call strip_colour
        pop hl
        pop de
        pop bc
        pop af
strip_fill_byte:
        ld (hl),a
        inc hl
        djnz strip_fill_work.loop
strip_finish:
        push af
        ld a,(strip_speed)
        nextreg 7,a
        pop af
        jp strip_back
strip_block:
.loop:  push af
        push bc
        push de
        push hl
        call strip_colour
        pop hl
        pop de
        pop bc
        pop af
strip_copy_byte:
        ldi
        jp pe,strip_block.loop
        ret
; HL=native address, returns HL=texels in slot 4, A=tile number.
strip_address:
        ld a,h
        and 8
        rlca
        rlca
        rlca
        ld b,a
        ld a,h
        and 7
        add a,a
        add a,a
        add a,a
        ld c,a
        ld h,high row_tile
        ld a,(hl)
        or b
        ld b,a
        ld h,high row_low
        ld a,(hl)
        or c
        inc h
        ld h,(hl)
        ld l,a
        ld a,b
        ret
strip_temp:
        ld a,l
        sub $e0
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld bc,strip_saved
        add hl,bc
        ret
strip_colour:
        ld a,1
        ld (display_busy),a
        ld a,(strip_mode)
        cp 3
        jr z,.zero
        cp 2
        jr z,.temp_source
        call strip_address
        rlca
        rlca
        and 1
        add a,44
        nextreg $54,a
        jr .source
.temp_source:
        call strip_temp
        jr .source
.zero:  ld hl,zeroes
.source:
        push hl
        ex de,hl
        ld a,(strip_mode)
        or a
        jr z,.temp_dest
        call strip_address
        ld (paint_tile),a
        rlca
        rlca
        and 1
        add a,44
        nextreg $55,a
        set 5,h
        jr .copy
.temp_dest:
        call strip_temp
.copy:  ex de,hl
        pop hl
        ld c,0
        DUP 4
        ld a,(de)
        xor (hl)
        or c
        ld c,a
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        EDUP
        ld a,c
        or a
        jr z,.done
        ld a,(strip_mode)
        or a
        jr z,.done
        ld a,(paint_tile)
        call queue_tile
        call flush_queue
.done:  call fragment_done
        nextreg $54,4
        nextreg $55,5
        ret
strip_saved: ds 128
strip_mode: db 0
strip_speed: db 0
forget_saved_colour:
        push af
        push de
        push hl
        ld de,$e478
        or a
        sbc hl,de
        ld a,h
        or a
        jr nz,.done
        nextreg $55,46
        ld h,high saved_valid
        ld (hl),0                ; even a same-valued room write supersedes the save
.done:  pop hl
        pop de
        pop af
        jp strip_back
        ALIGN 256
bitmap_link: ds 512

; The original shows a pixel only in a cell whose ink and paper differ: the
; blue frame's sides, the black margins beyond it and a room being repainted
; hide whatever is drawn there. A tile's sprite leaves such cells out.
; A = tile: A = its hidden cells (bit 4 top left, 5 top right, 6 bottom left,
; 7 bottom right), Z when none; C = the cells stored at its last check;
; DE = tile. The new cells are stored in the tile's dirty byte (bits 4-7).
tile_cells:
        ld e,a
        ld d,0
        ld b,d
        and $30
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 15
        add a,a
        add a,l
        ld l,a
        ld a,e
        rlca
        rlca
        and 1
        or $58
        ld h,a
        call .two
        ld a,l
        add a,31
        ld l,a
        call .two
        ld hl,dirty
        add hl,de
        ld a,(hl)
        and $f0
        ld c,a
        xor (hl)                ; the queued bit
        or b
        ld (hl),a
        ld a,b
        or a
        ret
.two:   call .cell
        inc l
.cell:  ld a,(hl)
        rrca
        rrca
        rrca
        xor (hl)
        and 7
        cp 1                    ; carry: ink and paper match
        rr b
        ret

; At the two interrupts after the game writes attributes (a room repainted),
; outside the masked plot: publish again every tile whose cells changed
; between shown and hidden. Two, in case the first lands inside the fill.
; Runs from irq_work, which restores slot 5.
tile_pass:
        ld a,(prefix_mode)
        or a
        ret nz
        nextreg $55,46
        ld a,(cells_changed)
        or a
        ret z
        dec a
        ld (cells_changed),a
        ld hl,active_tiles
        ld b,128
.next:  ld a,(hl)
        or a
        jr nz,.check
.skip:  inc hl
        djnz .next
        ret
.check: push bc
        push hl
        ld a,128
        sub b
        call tile_cells
        xor c
        ld a,e
        call nz,mark_fragment
        pop hl
        pop bc
        jr .skip

publish_masked:
        cp $f0
        jp z,publish_prefix.hide
        ld hl,(upload_addr)
        ld e,128
        call upload_masked
        jp z,publish_prefix.hide
        jp show_tile

; Send the tile at HL (slot 5) to its pattern, its hidden cells A left
; transparent. NZ when a shown cell holds a pixel.
upload_masked:
        ld (masked_cells),a
        ld a,(tile_id)
        rrca
        ld bc,$303b
        out (c),a
        ld d,e                  ; D: bytes still to send
        ld e,0                  ; E: the shown bytes ORed
        ld a,(masked_cells)
        call .half
        ld a,(masked_cells)
        rrca
        rrca
        call .half
        ld a,e
        or a
        ret
.half:  ld b,8
.row:   push bc
        push af
        call .four
        pop af
        push af
        rrca
        call .four
        pop af
        pop bc
        djnz .row
        ret
.four:  and $10
        ld a,$ff
        jr z,.keep
        xor a
.keep:  ld c,a
        ld b,4
.byte:  ld a,(hl)
        and c
        inc hl
        inc d
        dec d
        jr z,.held
        out ($5b),a
        dec d
.held:  or e
        ld e,a
        djnz .byte
        ret
masked_cells: db 0
work_end:
        ASSERT work_end <= $e000

        SAVEBIN "kosmos_work.bin",$c000,work_end-$c000

        ORG $8000
        ; Each key is four stencil bits and four ink bits. The first two
        ; bytes preserve uncovered nibbles. The next two paint black or ink.
        MACRO ATLAS_PAIR shift, shade
        db (((key >> (shift+4)) & 1)*(8+((shade)-8)*((key >> shift) & 1)))*16 | (((key >> (shift+3)) & 1)*(8+((shade)-8)*((key >> (shift-1)) & 1)))
        ENDM
        DUP 16, colour
        DUP 256, key
        DUP 2, halfidx
        db (((key >> (7-halfidx*2)) & 1) ^ 1)*$f0 | (((key >> (6-halfidx*2)) & 1) ^ 1)*$0f
        EDUP
        IF colour == 0
        ATLAS_PAIR 3,8
        ATLAS_PAIR 1,8
        ELSE
        ATLAS_PAIR 3,colour
        ATLAS_PAIR 1,colour
        ENDIF
        EDUP
        EDUP
        SAVEBIN "kosmos_atlas.bin",$8000,$4000

        ORG $8000
open_native_clock:
        call hlib_pace_open
        ld hl,(HLIB_V_PACE+4)
        ld b,4
.div:   srl h
        rr l
        djnz .div
        ld de,3
        add hl,de
        ex de,hl
        ld hl,(HLIB_V_PACE)
        or a
        sbc hl,de
        ld de,312
.wrap:  bit 7,h
        jr z,.index
        add hl,de
        jr .wrap
.index:
        ld (predicted_origin),hl
        ; Address a 64-byte timing record for this two-line interval.
        inc hl
        ld de,312
        or a
        sbc hl,de
        jr nc,.rounded
        add hl,de
.rounded:
        ld a,($e72e)
        and 7
        add a,a
        add a,h
        add a,54
        push af
        ld a,l
        and $fe
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        pop af
        ld (native_page),a
        nextreg $55,a
        set 7,h
        set 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (native_row),hl
        ld (table_start),hl
        push hl
        ex de,hl
        ld de,84
        or a
        sbc hl,de
        ld (pace_target),hl
        ld hl,(pace_target)
        ld de,25*60+128
        or a
        sbc hl,de
        ld de,(HLIB_V_PACE+4)
        or a
        sbc hl,de
        jr nc,.regular
        ld hl,0
.regular:
        ld (row_target),hl
        ld a,60
        ld (row_step),a
        pop hl
        ; First scan of the top row relative to the entry clock, signed.
        ld a,175
        ld de,($e72e)
        sub d
        ld l,a
        ld h,0
        ld de,(predicted_origin)
        or a
        sbc hl,de
        ld (top_scan),hl
        ; Choose the first top-row scan AFTER the original first byte.
        ; The next one may be two physical frame boundaries away.
        ex de,hl
        ld hl,(table_start)
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0
        add hl,de
        or a
        sbc hl,bc
        pop hl
        jp p,.interval
        ld de,312
        add hl,de
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0
        add hl,de
        or a
        sbc hl,bc
        pop hl
        jp p,.interval
        ld de,312
        add hl,de
.interval:
        ld (top_scan),hl
        ; Lower bound on the first byte that lands after this scan.
        ; The first byte is already before the chosen scan. For the
        ; remaining 95 bytes the native routine advances by at most 98
        ; lines, while the beam advances 23 figure rows. If the top-row
        ; deadline is further away, no byte can cross it.
        ld de,(table_start)
        ex de,hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        or a
        sbc hl,bc
        ld de,1728
        or a
        sbc hl,de
        jr c,.search_start
        ld de,2752
        or a
        sbc hl,de
        jp c,distant_clock
.search_start:
        ld bc,96                ; B=low, C=high (exclusive upper sentinel)
.search:
        ld a,b
        cp c
        jr nc,.found
        add a,c
        rra
        push bc
        push af
        call after_fetch
        jr c,.early
        pop af
        pop bc
        ld c,a
        jr .search
.early: pop af
        pop bc
        inc a
        ld b,a
        jr .search
.found: ld a,b
        ld (cut_index+1),a
        ld hl,at_cut
        ld (dispatch_cut+1),hl
        ld hl,scanned_row
        ld (dispatch_row+1),hl
        ; The first group's last missed fetch is in the preceding field.
        ; A plot which spans a complete field can still have that fetch
        ; ahead of the current beam; hold the first group through it.
        ld hl,(top_scan)
        ld de,312
        or a
        sbc hl,de
        ld a,b
        or a
        jr z,.set_hold
        dec a
        srl a
        srl a
        inc a
        ld e,a
        ld d,0
        add hl,de
.set_hold: ld (first_hold),hl
.ready: nextreg $55,5
        ret
after_fetch:
        push af
        call byte_time
        ex de,hl
        pop af
        ld c,a
        ; Evaluate at the byte's screen X. Raster polling gives a whole
        ; line, so use the centre of its quantisation interval.
        ld a,($e72e)
        and $f8
        ld b,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        add a,b
        srl a
        srl a
        srl a
        srl a
        ld b,a
        srl a
        ; 1/16 of a 448-pixel line, with the paper's 12-pixel offset.
        or a
        ld l,a
        ld h,0
        ld a,c
        srl a
        srl a
        ld c,a
        ld b,0
        push hl
        ld hl,(top_scan)
        add hl,bc
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        pop bc
        add hl,bc
        ld bc,-7
        add hl,bc
        ex de,hl
        or a
        sbc hl,de
        ret
 ; A is the native byte index. Return the measured elapsed time in HL.
byte_time:
        ld c,a
        and 3
        ld b,a
        ld a,c
        srl a
        srl a
        ld c,a
        ld e,a
        ld d,59
        mul d,e
        ld hl,(table_start)
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        add hl,de
        ex de,hl
        pop hl
        inc l
        ld a,c
        add a,a
        add a,l
        ld l,a
        ld a,(hl)
        inc l
        ld c,(hl)
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,de
        ld a,c
        add a,b
        ld e,a
        ld d,0
        push hl
        ld hl,column_times
        add hl,de
        ld e,(hl)
        pop hl
        add hl,de
        ret
column_times:
        db 0,11,22,34,0,11,23,34,0,12,23,34,0,12,23,35
        db 0,11,22,32,0,10,21,31,0,11,21,32,0,10,20,31
        db 0,11,21,31,0,10,20,30,0,11,23,33,0,11,22,33
        db 0,12,23,33,0,12,22,32,0,11,95,105,0,84,95,105
        db 0,85,95,105,0,10,20,105,0,10,21,105,0,11,21,106
        db 0,10,95,105,0,11,95,106,0,85,95,106,0,10,21,33
        db 0,11,21,105,0,10,21,32,0,12,24,35,0,11,23,35
        db 0,10,22,34,0,11,21,33,0,12,22,34,0,12,24,34
        db 0,10,22,33,0,13,24,35,0,10,20,32,0,10,20,33
        db 0,84,94,105,0,10,23,34,0,10,22,32,0,12,22,33
        db 0,10,94,105
clock_end:
        SAVEBIN "kosmos_clock.bin",$8000,clock_end-$8000

        ORG $d000
setup:
        ; Display the game's live screen while the producer publishes its sprites.
        nextreg $69,0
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
.hide:  ld e,a
        nextreg $34,a
        nextreg $38,0
        and 15
        swapnib
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,e
        and $70
        add a,32
        nextreg $36,a
        ld a,e
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ld a,e
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        ret
ula_inks: db 0,$02,$a0,$a2,$14,$16,$b4,$b6,0,$03,$e0,$e7,$1c,$1f,$fc,$ff
setup_end:

        SAVEBIN "kosmos_rom.bin",$386e,rom_end-$386e
        SAVEBIN "kosmos_setup.bin",setup,setup_end-setup

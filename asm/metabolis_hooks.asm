; Metabolis private attribute-shadow diagnostic. Slot 1 normally reads the alt ROM.
; Each gateway is identical in the ROM and RAM images, so the NEXTREG can page
; its own slot. Save SP before the first CALL. Run displaced game-stack opcodes
; only after restoring SP and paging the ROM back in.
    DEVICE ZXSPECTRUMNEXT
    INCLUDE "lib/hlib_speed.asm"
; The remaining cells use the real fill, at the incoming CPU clock.
; These prefixes cover the measured setup cost on the 48K PAL raster.
ROOM_PREFIX EQU 108
TITLE_PREFIX EQU 80
WHEEL_PREFIX EQU 32
    ORG $386e
start:
    MACRO gateway routine
    nextreg $51,26
    ld (game_sp),sp
    ld sp,HSTK
    call speed_in
    call routine
    call speed_out
    ld sp,(game_sp)
    nextreg $51,$ff
    ENDM
hud_clear:
    gateway work_hud_clear
    ret
gfx_de:
    gateway work_gfx_de
    jp $cff6
gfx_ad:
    gateway work_gfx_ad
    jp $d033
bright_x:
    push bc
    ld a,c
    nextreg $51,26
    jp collision_x
bright_y:
    push bc
    ld a,b
    nextreg $51,26
    jp collision_y
bright_return:
    res 7,h
    set 6,h
    nextreg $54,4
bright_done:
    nextreg $51,$ff
    pop bc
    ret
; Room drawing itself and the first placement attempts run at their native
; PCs and speed. Successful title placement is followed by a full redraw.
; Commit at its consumer, before foreground drawing, text, or the next room.
tile:
    nextreg $51,26
    jp commit_before_draw
draw_resume:
    nextreg $51,$ff
    ld a,$c3
    ld ($fffb),a
    jp $d6e0
tile_text:
    nextreg $51,26
    jp commit_before_text
text_resume:
    nextreg $51,$ff
    jp $e150
tile_sequence:
    nextreg $51,26
    jp commit_before_sequence
sequence_resume:
    nextreg $51,$ff
    pop hl
    pop bc
    djnz .more
    jp $de0d
.more:
    jp $de01
random_xor:
    gateway work_random_xor
    jp $d1a2
platform:
    gateway work_platform
    jp $d1f9
place:
    ld a,h
    sub $58
    cp 3
    jr nc,.other
    nextreg $54,27
    set 7,h
    res 6,h
    ld a,(hl)
    res 7,h
    set 6,h
    nextreg $54,4
    cp 7
    jp $d4f8
.other:
    gateway work_place
    jp $d4f8
random_direction:
    gateway work_random_direction
    jp $d524
heart:
    gateway work_heart
    jp $d5de
cycle_down:
    gateway work_cycle_row
    jp $da01
flash:
    nextreg $51,26
    jp enter_flash
flash_resume:
    nextreg $51,$ff
    jp $dd36
final_fill:
    gateway work_final_fill
    jp $dd6f
start_fill:
    gateway work_start_fill
    ld hl,$5800+ROOM_PREFIX
    ld bc,768-ROOM_PREFIX
    jp $e010
; The normal transition writes all 640 colours, then rotates each of
; their low three bits 256 times. ULA RAM is the game's live colour file
; during these two loops. Both arrays agree again at the original RET.
wheel_fill:
    gateway work_wheel_fill
    ld hl,$5800+WHEEL_PREFIX
    ld bc,640-WHEEL_PREFIX
    ld d,0
    jp $e0a1
; E002 can enter the wheel without the initial fill. Its two colour
; files can be different, so rotate them separately in this case.
cycle_up:
    ld d,0
.sweep:
    ld bc,640
    ld hl,$5800
    gateway work_cycle_up
    dec d
    jr nz,.sweep
    ret
hud_copy:
    gateway work_hud_copy
    ret
text:
    gateway work_text
    pop de
    ld a,c
    jp $e187
row_de:
    gateway work_row_de
    jp $e312
row_ad:
    gateway work_row_ad
    jp $e348
paint:
    nextreg $51,26
    jp work_paint_address
finish_paint:
    nextreg $51,26
    jp normalize_paint
finish_paint_return:
    nextreg $54,4
    nextreg $51,$ff
    ret
title_fill:
    gateway work_title_fill
    ld hl,$5800+TITLE_PREFIX
    ld bc,640-TITLE_PREFIX
    jp $e890
wipe_hl:
    gateway work_wipe_hl
    jp $e8ae
hud_left:
    gateway work_hud_left
    jp $eb8d
hud_right:
    gateway work_hud_right
    jp $eb95
random_rise:
    gateway work_random_rise
    jp $f16d
end_colour:
    nextreg $51,26
    jp select_end_colour
end_colour_resume:
    nextreg $51,$ff
    jp $f219

; The paired plotters process a whole figure before returning. Keep their
; original stack operations and self-modified branches at the original PCs.
; Open the clock window after E290's possible tail jump to CFBB.
    MACRO clock_begin procedure
    nextreg $51,26
    ld (game_sp),sp
    ld sp,HSTK
    call procedure
    ld sp,(game_sp)
    nextreg $51,$ff
    ENDM

    MACRO clock_end latch
    nextreg $51,26
    ld (game_sp),sp
    ld sp,HSTK
    HLIB_SPEED_OUT latch
    ld sp,(game_sp)
    nextreg $51,$ff
    ENDM

    MACRO plot_begin resume
    clock_begin enter_plot
    exx
    ld hl,($fffc)
    jp resume
    ENDM

    MACRO plot_end resume
    clock_end plot_speed
    pop bc
    pop hl
    pop de
    jp resume
    ENDM

figure_begin:
    plot_begin $cfbf
overlap_begin:
    plot_begin $e2b5
figure_end:
overlap_end:
    nextreg $51,26
    ld (game_sp),sp
    ld sp,HSTK
    call after_effect_plot
    ld sp,(game_sp)
    nextreg $51,$ff
    pop bc
    pop hl
    pop de
    ret
; Each wipe pass masks 6,144 bytes. Its original PUSH/POP DE still executes
; on the game's stack, at the incoming clock throughout the mask passes.
; The first four passes end here, before the mask reaches its own code.
pass_gate:
    pop bc
    dec b
    ld a,d
    cp $dd
    jr z,.self
    xor a
    jp $e01d
.self:
    nextreg $51,26
    jp native_self_pass
; Both maps carry this gateway. The final nine passes use pristine ROM.
finish_native_return:
    nextreg $51,$ff
    ret
title_pass:
    gateway work_title_view
    ld hl,0
    jp $f20f                    ; NEXTREG $51,A / JP $e89b in game RAM
entry_clock EQU row_clock_cf
row_clock_cf:
    nextreg $51,26
    jp timed_cf
row_clock_e2:
    nextreg $51,26
    jp timed_e2
row_return_cf:
    nextreg $51,$ff
    jp $d01d
row_return_e2:
    nextreg $51,$ff
    jp $e339
row_more_cf:
    nextreg $51,$ff
    inc hl
    inc hl
    inc b
    jp $d020
row_more_e2:
    nextreg $51,$ff
    inc hl
    inc hl
    inc b
    jp $e33c
; A snapshot already in the mask loop has missed work_start_fill.
; The original E021 and E032 remain intact in that case. Its E024
; fetch must see the game's original bytes, including code and ROM.
wipe_de:
    nextreg $51,26
    jp resumed_mask
resumed_mask_done:
    nextreg $51,$ff
    push de
    ld d,a
    jp $e027
title_paint:
    jp $d79a
start_native_boot:
    nextreg $51,30
    jp boot_setup
finish_first_player:
    nextreg $51,$ff
    jp $d6f3
begin_room:
    nextreg $51,26
    jp begin_room_work
begin_room_resume:
    nextreg $51,$ff
    ld hl,$6042
    ld de,8
    ld b,a
    jp $d149
rising_done:
    nextreg $51,26
    jp rising_begin
rising_resume:
    nextreg $51,$ff
    jp $f1a7
publish_walk_return:
    nextreg $54,4
    jp $d3bc
publish_lift_return:
    nextreg $54,4
    jp $daf4
finish:
    ASSERT finish+20 < $3d00
    SAVEBIN "metabolis_rom.bin",start,finish-start

    ORG $2100
private_start:
game_sp: dw 0
caller_speed: db 0
plot_speed: db 0
wipe_speed: db 0
    ; Space for nested subroutine calls and the game's interrupt handler.
    ds 123,0
HSTK:
; Keep the original shift code and game stack. Ordinary graphics sources
; can use native loads after setup and the first shifted row. ROM, shadow,
; wraparound and mutable-code sources use the two-byte guarded reader.
enter_plot:
    HLIB_SPEED_IN plot_speed
    call prepare_plot
    push af
    push hl
    ld a,h
    call ordinary_source
    jr nc,.virtual
    ld a,($fffd)
    call ordinary_source
    jr nc,.virtual
    ld hl,$2356
    ld ($cff3),hl
    ld ($e30f),hl
    ld a,$5e
    ld ($cff5),a
    ld ($e311),a
    ld hl,$237e
    ld ($d030),hl
    ld ($e345),hl
    ld a,$56
    ld ($d032),a
    ld ($e347),a
    pop hl
    pop af
    push af
    push bc
    push hl
    ld hl,row_clock_cf
    ld ($d01e),hl
    ld hl,row_clock_e2
    ld ($e33a),hl
    ld a,$c3
    ld ($d01d),a
    ld ($e339),a
    call choose_plot_rows
    nop
    nop
    call set_plot_exit
    pop hl
    pop bc
    pop af
    ret
.virtual:
    ld hl,$2323
    ld ($d01d),hl
    ld ($e339),hl
    ld a,4
    ld ($d01f),a
    ld ($e33b),a
    ld hl,$cf76
    ld ($cfe7),hl
    ld ($e2dd),hl
    ld hl,figure_end
    ld ($d02d),hl
    ld hl,overlap_end
    ld ($e304),hl
    ld a,$c3
    ld ($d02c),a
    ld ($e303),a
    ld hl,gfx_de
    ld ($cff4),hl
    ld hl,gfx_ad
    ld ($d031),hl
    ld hl,row_de
    ld ($e310),hl
    ld hl,row_ad
    ld ($e346),hl
    ld a,$c3
    ld ($cff3),a
    ld ($d030),a
    ld ($e30f),a
    ld ($e345),a
    pop hl
    pop af
    ret
ordinary_source:
    cp $1f
    ret c
    cp $5b
    jr c,.unsafe
    cp $ca                 ; exclusive, includes 128-byte headroom to CB99
    ret
.unsafe:
    or a
    ret
enter_wipe:
    HLIB_SPEED_IN wipe_speed
    ret
speed_in:
    HLIB_SPEED_IN caller_speed
    ret
speed_out:
    HLIB_SPEED_OUT caller_speed
    ret
    MACRO shadow_hl
    nextreg $54,27
    set 7,h
    res 6,h
    ENDM
    MACRO game_hl
    res 7,h
    set 6,h
    nextreg $54,4
    ENDM

; Reads in the plotter and wipes may use ANY address, including ROM.
; Preserve flags for LD r,(HL). The effective address selects the data source.
FIRST_HOOK_PAGE = $cb          ; CB99 is the lowest patched game address
read_hl:
    push de
    push af
    ld a,h
    cp $58
    jr c,.lower
    cp $5b
    jr nc,.upper
    shadow_hl
    ld e,(hl)
    game_hl
    jr .done
.lower:
    cp $20
    jr c,.plain
    cp $40
    jr nc,.plain
    ; Slot 1 holds our code and stack. Page 28 has the original ROM bytes.
    push hl
    res 5,h
    set 7,h
    nextreg $54,28
    ld e,(hl)
    nextreg $54,4
    pop hl
    jr .done
.upper:
    cp FIRST_HOOK_PAGE
    jr c,.plain
.lookup:
    ; Recover displaced game code bytes from the sparse lookup.
    ; Page directory at $8000, masks at $8100+, saved original bytes at $9B00.
    push hl
    ld l,h
    ld h,$80
    nextreg $54,27
    ld a,(hl)
    pop hl
    or a
    jr z,.unmap
    push hl
    ld h,a
    ld a,(hl)
    or a
    jr z,.miss
    ld l,a
    ld h,$9b
    ld e,(hl)
    pop hl
    nextreg $54,4
    jr .done
.miss:
    pop hl
.unmap:
    nextreg $54,4
.plain:
    ld e,(hl)
.done:
    pop af
    ld a,e
    pop de
    ret

; A foreground store changes only the shadow. write_both also updates the ULA.
write_both:
    ld (hl),a
write_shadow:
    push af
    ld a,h
    cp $58
    jr c,.other
    cp $5b
    jr nc,.other
    pop af
    shadow_hl
    ld (hl),a
    game_hl
    ret
.other:
    pop af
    ld (hl),a
    ret

; The two register layouts of the generic graphics-word fetch.
work_gfx_de:
    push af
    call read_hl
    ld d,a
    inc hl
    call read_hl
    ld e,a
    pop af
    ret
work_gfx_ad:
    call read_hl
    inc hl
    push af
    call read_hl
    ld d,a
    pop af
    ret

; CF9A and the four direction-specific callers have already produced HL
; and DE. The game reads two or three cells. Only translate an entire
; in-bounds run. Its native ADD HL,DE has the same carry, half-carry and
; undocumented flag bits at the $9800 alias, including the final step.
collision_x:
    and 7
    ld b,2
    jr z,.counted
    inc b
.counted:
    ld a,h
    sub $58
    cp 3
    jr nc,collision_slow
    cp 2
    jr nz,collision_native
    ld a,l
    cp $fe
    jr c,collision_native
    jr collision_slow
collision_y:
    and 7
    ld b,2
    jr z,.counted
    inc b
.counted:
    ld a,h
    sub $58
    cp 3
    jr nc,collision_slow
    or a
    jr nz,collision_native
    ld a,l
    cp $40
    jr c,collision_slow
collision_native:
    nextreg $54,27
    res 6,h
    set 7,h
    jp $d0ba
collision_slow:
    ld (game_sp),sp
    ld sp,HSTK
    call speed_in
.cell:
    call read_hl
    and $40
    jr nz,.done
    add hl,de
    djnz .cell
.done:
    call speed_out
    ld sp,(game_sp)
    jp bright_done
work_place:
    call read_hl
    cp 7
    ret

; Each row tests bright on the shadow, exactly as the original figure painter.
work_paint:
    call read_hl
    bit 6,a
    ret nz
    and $f8
    or d
    call write_shadow
    ret
work_platform:
    jp paint_platform

    MACRO banked_call routine, continuation
    ld (game_sp),sp
    ld sp,HSTK
    call speed_in
    call routine
    call speed_out
    ld sp,(game_sp)
    jp continuation
    ENDM
commit_before_draw:
    banked_call work_tile, draw_resume
commit_before_text:
    banked_call work_before_text, text_resume
commit_before_sequence:
    banked_call work_tile, sequence_resume
enter_flash:
    banked_call work_flash, flash_resume
enter_end_colour:
    banked_call work_end_colour, end_colour_resume
work_before_text:
    push af
    ld a,d
    cp $e1
    jr nz,.commit
    ld a,e
    cp $8c
    jr nz,.commit
    push hl
    ; E78A has just completed a whole room. Every E18C caption cell
    ; and random-placement read is in those 640 freshly written cells.
    ld hl,$fe7e
    ld ($d4f5),hl
    ld a,7
    ld ($d4f7),a
    ld hl,$d112
    ld ($e184),hl
    ld a,$79
    ld ($e186),a
    pop hl
    pop af
    ret
.commit:
    pop af
work_tile:
    push af
    push bc
    push de
    push hl
    ld a,$c3
    ld ($d4f5),a
    ld hl,place
    ld ($d4f6),hl
    ld ($e184),a
    ld hl,text
    ld ($e185),hl
    ; Each of the five strips draws at least 128 tiles. The earlier strips
    ; each draw at most 255 for the release's room data. Their union ends
    ; at the final strip's live pointer, including any spill into the HUD.
    ld de,$5800
    ld hl,($fff8)
    ; A strip may overrun the attribute file into ordinary RAM. Its
    ; native writes there already happened. Only mirror through $5AFF.
    ld a,h
    cp $5b
    jr c,.bounded
    ld hl,$5b00
.bounded:
    or a
    sbc hl,de
    jr c,.done
    ld b,h
    ld c,l
    ld a,b
    or c
    jr z,.done
    ld h,d
    ld l,e
    set 7,d
    res 6,d
    nextreg $54,27
    ldir
    nextreg $54,4
.done:
    pop hl
    pop de
    pop bc
    pop af
    ret
work_text:
    ex de,hl
    call write_both
    ex de,hl
    ret
; The wipe can read the game stack. Its original PUSH DE runs in the gateway
; after this fetch and after restoring the game stack pointer.
; One byte per source high byte, generated from actual patched ranges.
; If this pass cannot see substituted data, leave the native loop and
; interrupt clock intact for all 6144 iterations.
; E890 has filled the top 640 colours in both arrays. Compare the HUD
; before exposing the native mask loop. If the two HUDs differ, use the
; guarded row for this wipe. Otherwise every source in $0000-$9fff can
; be read at its real address with pristine high ROM mapped.
work_title_view:
    ; E779 tests placement immediately after D142 wiped the room. The
    ; ULA itself holds the real cells until D6D8 redraws it a second time.
    ; The alternate title branch reaches the same commit before its text.
    ld hl,$fe7e
    ld ($d4f5),hl
    ld a,7
    ld ($d4f7),a
    push de
    push bc
    push hl
    push af
    nextreg $54,27
    ld hl,$5a80
    ld de,$9a80
    ld b,128
.check:
    ld a,(de)
    cp (hl)
    jr nz,.different
    inc de
    inc hl
    djnz .check
    ld hl,$a61a                 ; LD A,(DE) / AND (HL)
    ld ($e8a7),hl
    ld a,$12
    ld ($e8a9),a
    ld b,28
    jr .done
.different:
    ld a,$c3
    ld ($e8a7),a
    ld hl,wipe_hl
    ld ($e8a8),hl
    ld b,$ff
.done:
    nextreg $54,4
    pop af
    ld a,b
    pop hl
    pop bc
    pop de
    ret
work_wipe_hl:
.loop:
    ld a,(de)
    and (hl)
    push af
    ld a,h
    cp $5b
    jr c,.lookup
    cp FIRST_HOOK_PAGE
    jr nc,.lookup
    pop af
    jr .done
.lookup:
    pop af
    push bc
    ld a,(de)
    ld b,a
    call read_hl
    and b
    pop bc
.done:
    ld (de),a
    inc hl
    inc de
    djnz .loop
    ret

    MACRO fill_cell colour
    push af
    ld a,colour
    call write_both
    pop af
    inc hl
    ret
    ENDM
work_title_fill:
    call sprite_clear
    push af
    ld hl,title_pass
    ld ($e899),hl
    ld a,$c3
    ld ($e898),a
    ld hl,$083e
    ld ($e89b),hl
    push de
    nextreg $54,27
    ld hl,$9800
    ld de,$9801
    ld bc,639
    ld (hl),$47
    ldir
    ld hl,$9800
    ld de,$5800
    ld bc,TITLE_PREFIX
    ldir
    nextreg $54,4
    pop de
    pop af
    ret
; E00A always fills all 768 cells before the next game-side read.
; Prepare the shadow once, then let the original fill run at E010 with
; native contention, branches, and stack. No per-cell gateway.
; Suspend all checked sites before the mask consumes executable RAM.
suspend_game_sites:
    ld hl,$2900
    jr copy_site_bytes
restore_game_sites:
    push hl
    push de
    push bc
    push af
    ld hl,$3100
    call copy_site_bytes
    pop af
    pop bc
    pop de
    pop hl
    ret
copy_site_bytes:
    ld b,(hl)
    inc hl
.loop:
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld a,(hl)
    ld (de),a
    inc hl
    djnz .loop
    ret
work_start_fill:
    push af
    push de
    call clear_and_suspend
    ld hl,pass_gate
    ld ($e033),hl
    ld a,$c3
    ld ($e032),a
    nextreg $54,27
    ld hl,$9800
    ld de,$9801
    ld (hl),$47
    ld bc,767
    ldir
    ld hl,$9800
    ld de,$5800
    ld bc,ROOM_PREFIX
    ldir
    pop de
    nextreg $54,4
    pop af
    ret
work_wheel_fill:
    call sprite_clear
    push af
    push bc
    push de
    nextreg $54,27
    ld hl,.inks
    ld de,$9800
    ld bc,8
    ldir
    ld hl,$9800
    ld bc,632
    ldir
    ld hl,$9800
    ld de,$5800
    ld bc,WHEEL_PREFIX
    ldir
    nextreg $54,4
    pop de
    pop bc
    pop af
    ret
.inks:
    db 0,1,2,3,4,5,6,7

; Pure scenery effects operate independently on each file, shadow pass last.
    MACRO cycle_ink direction
    ld a,(hl)
    direction a
    and 7
    ld e,a
    ld a,(hl)
    and $f8
    or e
    ld (hl),a
    ENDM
work_cycle_down:
    cycle_ink dec
    shadow_hl
    cycle_ink dec
    game_hl
    ret
; One clock switch for the complete colour rotation. The display and the
; shadow each retain their own top five bits. BC bounds the original pass.
work_cycle_up:
    ; At 3.5 MHz the original inner loop takes 79 T (74 on the last cell).
    ; The dual-colour body at 28 MHz takes 198 T per cell. Spread the
    ; difference across the sweep, scaling it to the caller's clock.
    ld a,(caller_speed)
    or a
    ld a,27
    jr z,.set_delay
    ld a,(caller_speed)
    dec a
    ld a,7
    jr z,.set_delay
    ld a,1
.set_delay:
    ld (.count+1),a
.loop:
    cycle_ink inc
    shadow_hl
    cycle_ink inc
    game_hl
    inc hl
    dec bc
    ; LD A,n / DEC A / JR NZ costs 16*n+2 turbo T-states.
.count:
    ld a,27
.wait:
    dec a
    jr nz,.wait
    ld a,b
    or c
    jr nz,.loop
    ret

; D5D5 sets B=5. Preserve the caller's saved outer B on the real stack.
; The game takes AF from the last logical colour, even when ULA ink differs.
work_heart:
    push hl
    push bc
.ula:
    ld a,(hl)
    xor $42
    ld (hl),a
    inc hl
    djnz .ula
    pop bc
    pop hl
    shadow_hl
.shadow:
    ld a,(hl)
    xor $42
    ld (hl),a
    inc hl
    djnz .shadow
    game_hl
    ret
; DD2A / DD2B wait twice before each 640-cell flash. Both colour files
; rotate from their own previous bytes. Return before the original DJNZ.
work_flash:
.loop:
    ld a,(hl)
    xor $55
    ld (hl),a
    shadow_hl
    ld a,(hl)
    xor $55
    ld (hl),a
    game_hl
    inc hl
    dec de
    ld a,d
    or e
    jr nz,.loop
    jp frame_flash

; Known fixed HUD destinations. The original source of the LDIR is in slot 5.
work_hud_copy:
    push hl
    push de
    push bc
    ldir
    pop bc
    pop de
    pop hl
    nextreg $54,27
    set 7,d
    res 6,d
    ldir
    res 7,d
    set 6,d
    nextreg $54,4
    ret

    MACRO hud_fill
.loop:
    ld (hl),d
    shadow_hl
    ld (hl),d
    game_hl
    inc hl
    djnz .loop
    ret
    ENDM
work_hud_left:
    hud_fill
work_hud_right:
    hud_fill

    MACRO hud_zero
    ld (hl),0
    shadow_hl
    ld (hl),0
    game_hl
    ENDM
work_hud_clear:
    ld hl,$5aa0
    hud_zero
    ld de,32
    add hl,de
    hud_zero
    dec hl
    hud_zero
    add hl,de
    hud_zero
    ret
; F205 waits for an interrupt before the sweep. Restore slot 4 before
; every source read: the scrolling window at DE crosses $8000.
work_end_colour:
.loop:
    ld a,(de)
    and $47
    or 4
    ld (hl),a
    shadow_hl
    ld (hl),a
    game_hl
    inc hl
    inc de
    dec bc
    ld a,b
    or c
    jr nz,.loop
    ret
; A frame counter can index any 48K memory, even when a recording does not
; happen to sample $5800-$5aff. Use the same virtual read for those callers.
work_random_xor:
    push bc
    ld b,a
    call read_hl
    xor b
    pop bc
    cp 10
    ret
work_random_direction:
    call read_hl
    and 3
    ret
work_random_rise:
    call read_hl
    cp 10
    ret
; E290's interleaved row plotter has the same two graphics-word fetches as CFBB.
work_row_de:
    push af
    call read_hl
    ld d,a
    inc hl
    call read_hl
    ld e,a
    pop af
    ret
work_row_ad:
    call read_hl
    inc hl
    push af
    call read_hl
    ld d,a
    pop af
    ret
work_final_fill:
    fill_cell 7
; CF9A returns zero or $5800..$5AFF. BIT and INC leave carry
; intact for a bright last cell. Keep the generic single-cell path
; for rows overlapping the end of the 768-byte attribute file.
; The fifth pass reads its own E032 loop. Restore those bytes first
; and execute the same instructions on page 26.
native_self_pass:
    ld a,$c1
    ld ($e032),a
    ld hl,$e810
    ld ($e033),hl
    xor a
    push bc
    ld hl,$4000
    ld bc,$1800
.row:
    ld a,(de)
    push de
    ld d,a
    ld a,(hl)
    and d
    pop de
    ld (hl),a
    inc hl
    dec bc
    inc de
    ld a,b
    or c
    jr nz,.row
    pop bc
    djnz .install
.install:
    ld (game_sp),sp
    ld sp,HSTK
    push af
    push hl
    push de
    push bc
    ld hl,late_gates
    ld de,$e035
    ld bc,14
    ldir
    pop bc
    pop de
    pop hl
    pop af
    ld sp,(game_sp)
    jp $e03c
late_gates:
    nextreg $51,26
    jp restore_after_wipe
    nextreg $51,28
    jp $e01d
restore_after_wipe:
    ld (game_sp),sp
    ld sp,HSTK
    call speed_in
    push af
    push hl
    push de
    push bc
    ld hl,late_bytes
    ld de,$e035
    ld bc,14
    ldir
    call restore_game_sites
    pop bc
    pop de
    pop hl
    pop af
    call speed_out
    ld sp,(game_sp)
    jp finish_native_return
late_bytes:
    db $c9,$e5,$c5,$11,0,$3c,$6f,$26,0,$29,$29,$29,$19,$cd
work_cycle_row:
    jp rotate_hud_row
rotate_hud_colours:
    push hl
    push bc
.ula:
    cycle_ink dec
    inc hl
    djnz .ula
    pop bc
    pop hl
    shadow_hl
.shadow:
    cycle_ink dec
    inc hl
    djnz .shadow
    game_hl
    ret
; Switch back after the selected number of completed rows. The original INC/INC/INC
; sequence is restored before execution resumes at the original PC.
rows_left: db 0
    MACRO timed_row location,again,continuation
    ld (game_sp),sp
    ld sp,HSTK
    push af
    ld a,(rows_left)
    dec a
    ld (rows_left),a
    jr nz,.keep_fast
    push hl
    ld hl,$2323
    ld (location),hl
    ld a,4
    ld (location+2),a
    pop hl
    ld a,24                     ; 48.25 baseline T-states at 28 MHz
.delay:
    dec a
    jr nz,.delay
    HLIB_SPEED_OUT plot_speed
    pop af
    ld sp,(game_sp)
    jp again
.keep_fast:
    pop af
    ld sp,(game_sp)
    jp continuation
    ENDM
timed_cf:
    timed_row $d01d,row_return_cf,row_more_cf
timed_e2:
    timed_row $e339,row_return_e2,row_more_e2

; Original CALL at E351 still leaves E354 on the game stack. Return
; the aliased colour address to the game's original three LD/BIT rows.
work_paint_address:
    push bc
    ld l,b
    ld h,$2d
    ld b,(hl)
    inc h
    ld a,(hl)
    inc h
    ld l,c
    or (hl)
    ld l,a
    ld h,b
    pop bc
    bit 7,h
    jr z,.off
    nextreg $54,27
    bit 1,h
    jr z,.in
    inc a
    jr z,.edge
    inc a
    jr z,.edge
.in:
    ld a,l
    rrca
    rlca
    ret
.off:
    ld hl,0
    ld a,191
    sub b
    ret
.edge:
    ; One or two cells may extend into ordinary RAM at $5B00.
    ; Use the original address and separate foreground stores there.
    nextreg $54,4
    res 7,h
    set 6,h
    inc sp
    inc sp
    ld (game_sp),sp
    ld sp,HSTK
    ld a,l
    rrca
    rlca
    ld b,3
.cell:
    call work_paint
    inc hl
    djnz .cell
    ld sp,(game_sp)
    jp $e363
normalize_paint:
    jp finish_scene_paint
normalize_colour_pointer:
    ld (paint_bc),bc
    ld c,l
    ld l,h
    ld h,$30
    ld h,(hl)
    ld l,c
    ld bc,(paint_bc)
    jp finish_paint_return
paint_bc: dw 0
resumed_mask:
    ld (game_sp),sp
    ld sp,HSTK
    call speed_in
    ex de,hl
    call read_hl
    ex de,hl
    call speed_out
    ld sp,(game_sp)
    jp resumed_mask_done
private_end:
    ASSERT private_end <= $2900
    SAVEBIN "metabolis_work.bin",private_start,private_end-private_start

    ORG $3400
attract_work:

enable_native_game:
    ld (game_sp),sp
    ld sp,HSTK
    push af
    push bc
    push de
    push hl
    call speed_in
    nextreg $55,30
    jp install_hook_rom
after_rom_install:
    nextreg $54,39
    call mask_reset
    nextreg $54,4
    nextreg $55,5
    call sprite_setup
    ld hl,boot_exit_original
    ld de,$d6f3
    ld bc,7
    ldir
    ld hl,$ec80
    ld de,$ec81
    ld bc,boot_loop_length-1
    ld (hl),0
    ldir
    call restore_game_sites
    nextreg $54,27
    ld hl,$5800
    ld de,$9800
    ld bc,768
    ldir
    nextreg $54,4
    pop hl
    pop de
    pop bc
    push bc
    push de
    push hl
    call first_player_sprite
    call speed_out
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(game_sp)
    jp finish_first_player
boot_exit_original: db $22,$7a,$ff,$dd,$21,$8c,$ff
; F205 has just waited for the interrupt. Let its real 768-cell sweep
; consume the same bus cycles before the game samples the keyboard and
; reinitializes IM 2. Its scrolling source never aliases the display.
select_end_colour:
    ld a,b
    cp 3
    jp nz,enter_end_colour
    ld a,c
    or l
    jp nz,enter_end_colour
    ld a,h
    cp $58
    jp nz,enter_end_colour
    ld a,d
    cp $60
    jp c,enter_end_colour
    cp $a0
    jp nc,enter_end_colour
.native:
    ld a,(de)
    and $47
    or 4
    ld (hl),a
    inc hl
    inc de
    dec bc
    ld a,b
    or c
    jr nz,.native
    banked_call mirror_end_colour,end_colour_resume
mirror_end_colour:
    push af
    push bc
    push de
    push hl
    ld hl,$5800
    ld de,$9800
    ld bc,768
    nextreg $54,27
    ldir
    nextreg $54,4
    pop hl
    pop de
    pop bc
    pop af
    ret
; A cache miss uploads 128 bytes at 28 MHz. Keep two additional row
; iterations at turbo only when that transfer actually ran.
choose_plot_rows:
    ld a,(rows_left)
    inc a
    ld (rows_left),a
    ret
clear_and_suspend:
    call sprite_clear
    jp suspend_game_sites
; Overlay the player's current graphic and the two IX actor records. Keep
; their XOR operations in the bitmap for the game's graphics and mask reads.
; D6F3 follows the first native player plot. HL already includes its phase.
first_player_sprite:
    push af
    push bc
    push de
    push hl
    ld (sprite_graphic),hl
    ld (sprite_xy),bc
    ld de,$0700
    jp sprite_plot.player
sprite_plot:
    push af
    xor a
    ld (rows_left),a
    ld (scene_pending),a
    ld (mask_after_plot),a
    push bc
    push de
    push hl
    ld (sprite_graphic),hl
    ld (sprite_xy),bc
    ld hl,(game_sp)
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ld a,h
    cp $d3
    jr nz,.room
    ld a,l
    cp $d5
    jp z,.player
.room:
    ld a,h
    cp $d6
    jr nz,.title
    ld a,l
    cp $f3
    jp z,.player
.title:
    ld a,h
    cp $e7
    jr nz,.actor
    ld a,l
    cp $22
    jp z,.player
.actor:
    ld a,h
    cp $d4
    jr nz,.spawn
    ld a,l
    cp $d1
    jp nz,.done
    ld a,(ix+9)
    ld (sprite_colour),a
    ld hl,$9e2a
    ld a,32
    jr .actor_slot
.spawn:
    cp $f2
    jp nz,.effect
    ld a,l
    cp $50
    jp nz,.done
    ld a,7
    ld (sprite_colour),a
    ld hl,$ceea
    ld a,36
.actor_slot:
    push af
    ld a,ixl
    cp $8c
    ld a,1
    jr z,.got_slot
    inc a
.got_slot:
    ld (sprite_slot),a
    pop af
    jr .source
.effect:
    ld a,h
    cp $df
    jr nz,.moving
    ld a,l
    cp $e9
    jr nz,.misc
    xor a
    ld (sprite_slot),a
    ld a,7
    ld (sprite_colour),a
    ld hl,$c4d7
    ld a,48
    jp .source
.moving:
    ld a,h
    cp $da
    jr nz,.erase
    ld a,l
    cp $fa
    jp z,.player
.erase:
    ld a,h
    cp $dc
    jr nz,.vertical_test
    ld a,l
    cp $58
    jr nz,.misc
    ld a,ixl
    cp $8c
    ld a,1
    jr z,.erase_actor
    inc a
.erase_actor:
    ld (sprite_slot),a
    jp .hide
.vertical_test:
    cp $d1
    jr nz,.rising
    ld a,l
    cp $e5
    jp z,.done
.rising:
    ld a,h
    cp $f1
    jr nz,.misc
    ld a,l
    cp $a2
    jp z,.done
.misc:
    call classify_effect
    ld (scene_pending),a
    jp .done
.player:
    xor a
    ld (sprite_slot),a
    ld a,7
    ld (sprite_colour),a
    ld hl,$bb76
    ld a,34
.source:
    ld (sprite_page),a
    ld (sprite_base),hl
    ld a,b
    cp 192
    jp nc,.hide
.visible:
    ; D is the displacement into seven RRA instructions. The other
    ; displacement skips up to three ADD HL,32 instructions.
    ld a,7
    sub d
    ld b,a
    ld a,e
    dec a
    inc b
    jr .shift_test
.shift:
    rrca
.shift_test:
    djnz .shift
    cpl
    and 3
    rrca
    rrca
    rrca
    ld e,a
    ld d,0
    ld hl,(sprite_graphic)
    add hl,de
    ld de,(sprite_base)
    or a
    sbc hl,de
    jp c,.hide
    ld a,l
    and 31
    jp nz,.hide
    ld a,h
    cp 16
    jp nc,.hide
    ; Each live slot owns its hardware patterns. A different actor cannot
    ; evict the pattern currently on screen. The player uses 32 half-patterns
    ; and each IX actor uses 16, including its four spawn phases.
    ld (mask_source_offset),hl
    push hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld c,h
    ld a,(sprite_slot)
    or a
    ld a,c
    jr nz,.actor_pattern
    and 31
    cp 30
    jr c,.lookup
    sub 2
    jr .lookup
.actor_pattern:
    and 15
    or 32
    ld b,a
    ld a,(sprite_slot)
    dec a
    jr z,.first_actor
    set 4,b
.first_actor:
    ld a,b
.lookup:
    ld (sprite_pattern),a
    ld e,a
    ld d,0
    ld hl,sprite_cache
    add hl,de
    ld a,(sprite_page)
    cp 36
    ld a,c
    jr c,.tag
    or 128
.tag:
    inc a
    cp (hl)
    jr z,.cached
    ld (hl),a
    ld a,2
    ld (rows_left),a
    pop hl
    add hl,hl
    add hl,hl
    ld a,(sprite_page)
    bit 5,h
    jr z,.page
    inc a
.page:
    res 5,h
    set 7,h
    nextreg $54,a
    ld a,(sprite_pattern)
    rrca
    ld bc,$303b
    out (c),a
    ld bc,$805b
    otir
    nextreg $54,4
    jr .position
.cached:
    pop hl
.position:
    ld a,(sprite_slot)
    nextreg $34,a
    ld bc,(sprite_xy)
    ld a,c
    add a,32
    nextreg $35,a
    ld a,0
    adc a,0
    ld e,a
    ld a,208
    sub b
    nextreg $36,a
    ld a,(sprite_colour)
    and 7
    rlca
    rlca
    rlca
    rlca
    or e
    nextreg $37,a
    ld a,(sprite_pattern)
    srl a
    or $c0
    nextreg $38,a
    ld a,(sprite_pattern)
    rrca
    rrca
    and $40
    or $80
    nextreg $39,a
    call record_mask
    jr .done
.hide:
    call record_mask.hide
.done:
    pop hl
    pop de
    pop bc
    pop af
    ret
mask_source_offset: dw 0
sprite_graphic: dw 0
sprite_pattern: db 0
sprite_cache: ds 128,0
sprite_xy: dw 0
sprite_base: dw 0
sprite_slot: db 0
sprite_colour: db 0
sprite_page: db 0

paint_platform:
    call write_shadow
    inc hl
    call write_shadow
    push af
    push hl
    ld a,($fff3)
    cp $90
    ld a,($fff2)
    jr nz,.visible
    ld a,195
.visible:
    ld hl,$c496
    call vertical_effect
    pop hl
    pop af
    ret

rising_begin:
    banked_call work_rising_done,rising_resume
work_rising_done:
    push af
    push hl
    ld a,b
    ld hl,$c476
    call vertical_effect
    pop hl
    pop af
    ld a,32
    ld ($cfea),a
    ret
vertical_effect:
    push bc
    push de
    push ix
    nextreg $54,38
    nextreg $55,27
    push hl
    call effect_palette_init
    pop hl
    call effect_platform
    nextreg $55,5
    nextreg $54,4
    pop ix
    pop de
    pop bc
    ret

clear_effects:
    push af
    ld a,$6d
    ld ($ecf4),a
    nextreg $54,39
    call mask_reset
    push hl
    push de
    push bc
    nextreg $54,38
    call effect_reset
    call scene_reset
    nextreg $54,4
    pop bc
    pop de
    pop hl
    pop af
    ret

sprite_clear:
    call clear_effects
    nextreg $34,0
    nextreg $38,0
    nextreg $34,1
    nextreg $38,0
    nextreg $34,2
    nextreg $38,0
    ret

sprite_setup:
    nextreg $43,$20
    ld hl,sprite_palette
    ld b,8
    ld d,1
.palette:
    ld a,d
    nextreg $40,a
    ld a,(hl)
    nextreg $41,a
    nextreg $41,0
    inc hl
    ld a,d
    add a,16
    ld d,a
    djnz .palette
    nextreg $4b,0
    nextreg $1c,2
    nextreg $19,0
    nextreg $19,255
    nextreg $19,0
    nextreg $19,191
    xor a
.hide:
    nextreg $34,a
    nextreg $38,0
    inc a
    cp 128
    jr nz,.hide
    nextreg $15,1
    ret
sprite_palette: db $00,$02,$a0,$a2,$14,$16,$b4,$b6
    ASSERT $ < $386e
    SAVEBIN "metabolis_attract.bin",attract_work,$-attract_work

; Mid-game continuations skip the native title handoff. The NEX stub
; calls this entry while its own stack and the setup bank are active.
    ORG $d000
snapshot_setup:
    nextreg $51,26
    call sprite_setup
    nextreg $51,$ff
    ret
    SAVEBIN "metabolis_setup.bin",snapshot_setup,$-snapshot_setup

; Read the game's completed coordinate and selected phase from its native plot.
; The two HALT instructions must fetch on the same CPU cycle modulo four.
; At 28 MHz a memory access also costs a master tick on the Next. The short
; fixed delays below preserve the HALT phase on both tested bus models.
    ORG $2d00
title_entry:
    ld (title_sp),sp
    ld sp,$3d00
    push af
    push bc
    push de
    push hl
    nextreg $07,3
    ld hl,title_halt_original
    ld de,$e72e
    ld bc,7
    ldir
    ld hl,title_fill_prefix
    ld de,$e893
    ld bc,15
    ldir
    pop hl
    pop de
    pop bc
    push bc
    push de
    push hl
    ld bc,($ff78)
    ld hl,($ff7a)
    ld de,$bb76
    or a
    sbc hl,de
    ld a,7
    ld (title_colour),a
    xor a
    ld (title_slot),a
    ld a,34
    call title_blit
    call title_resolve_player
    ; Keep the native HALT fetch phase on the PAL and Next clocks.
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld de,0
    ld de,0
    ld de,0
    ld de,0
    ld de,0
    nextreg $07,0
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(title_sp)
    jp $ec80

; Publish just before the native player HALT, after the game's IX updates.
title_actors:
    ld (title_sp),sp
    ld sp,$3d00
    push af
    push bc
    push de
    push hl
    push ix
    nextreg $07,3
    ld a,(title_ready)
    or a
    jr nz,.actors
    call sprite_setup
    ld a,1
    ld (title_ready),a
    ld d,0
    ld d,0
    DUP 3
    ld de,0
    EDUP
.actors:
    ld ix,$ff8c
    ld a,1
    call title_actor
    ld ix,$ff9a
    ld a,2
    call title_actor
    ld hl,title_halt_hook
    ld de,$e72e
    ld bc,7
    ldir
    call title_resolve_actors
    ; Keep the native HALT fetch phase on the PAL and Next clocks.
    jr $+2
    jr $+2
    jr $+2
    jr $+2
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    nop
    nop
    nextreg $07,0
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(title_sp)
    ld a,($ff7e)
    ld e,a
    ld d,6
    ld hl,$bbf6
    jp $ec87
title_actor:
    ld (title_slot),a
    nextreg $34,a
    ld a,(ix+13)
    or a
    jr z,.hide
    ld b,(ix+0)
    ld c,(ix+1)
    ld a,b
    cp 192
    jr nc,.hide
    ld h,(ix+5)
    ld l,(ix+4)
    ld de,$ceea
    or a
    sbc hl,de
    jr c,.regular
    ld a,7
    ld (title_colour),a
    ld a,36
    jr $+2
    jr $+2
    DUP 5
    ld d,0
    EDUP
    DUP 4
    ld de,0
    EDUP
    jr title_blit
.regular:
    ld de,$ceea-$9e2a
    add hl,de
    ld a,(ix+9)
    ld (title_colour),a
    ld a,32
    DUP 4
    jr $+2
    EDUP
    DUP 3
    ld d,0
    EDUP
    DUP 6
    nop
    EDUP
    jr title_blit
.hide:
    nextreg $38,0
    ld a,(title_slot)
    nextreg $54,39
    call mask_hide
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld d,0
    ld de,0
    ld de,0
    nextreg $54,4
    ret
title_blit:
    push bc
    add hl,hl
    add hl,hl
    ld d,a
    ld a,h
    and 32
    rlca
    rlca
    rlca
    add a,d
    res 5,h
    set 7,h
    push af
    push hl
    nextreg $54,39
    ld a,(title_colour)
    ld e,a
    ld a,(title_slot)
    ld d,a
    pop hl
    pop af
    push af
    push hl
    call mask_remember
    pop hl
    pop af
    nextreg $54,a
    ld a,(title_slot)
    rrca
    ld bc,$303b
    out (c),a
    ld bc,$805b
    otir
    nextreg $54,4
    ld a,(title_slot)
    nextreg $34,a
    pop bc
    ld a,c
    add a,32
    nextreg $35,a
    ld a,0
    adc a,0
    ld e,a
    ld a,(title_colour)
    and 7
    rlca
    rlca
    rlca
    rlca
    or e
    nextreg $37,a
    ld a,208
    sub b
    nextreg $36,a
    ld a,(title_slot)
    srl a
    or $c0
    nextreg $38,a
    ld a,(title_slot)
    rrca
    rrca
    and $40
    or $80
    nextreg $39,a
    ret
title_resolve_player:
title_resolve_actors:
    xor a
title_resolve:
    push ix
    push iy
    nextreg $54,91
    call title_mix
    nextreg $54,4
    pop iy
    pop ix
    ret

title_halt_original: db $76,$cd,$fe,$d3,$3a,$04,$5c
title_halt_hook:
    nextreg $51,30
    jp title_entry
title_colour: db 0
title_slot: db 0
title_ready: db 0
title_sp: dw 0
title_fill_prefix:
    nextreg $51,30
    inc bc
    ld (hl),$47
    inc hl
    ld bc,0
    inc bc
    jp title_fill_entry
title_init_original: db $0b,$78,$b1,$20,$f8,$21,0,0,$3e,8,$f5,$01,0,$bf,$c5
title_fill_entry:
    DUP 15,i
    ld (hl),$47
    inc hl
    ld a,{b title_init_original+i}
    ld ($e893+i),a
    inc bc
    EDUP
    ld (hl),$47
    inc hl
    nextreg $34,0
    inc bc
    ld (hl),$47
    inc hl
    nextreg $38,0
    inc bc
    ld (hl),$47
    inc hl
    nextreg $34,1
    inc bc
    ld (hl),$47
    inc hl
    nextreg $38,0
    inc bc
    ld (hl),$47
    inc hl
    nextreg $34,2
    inc bc
    ld (hl),$47
    inc hl
    nextreg $38,0
    inc bc
    ld (hl),$47
    inc hl
    ld bc,0
    inc bc
    jp $eca0
title_fill_tail:
    ld (hl),$47
    inc hl
    nextreg $51,$ff
    dec bc
    ld (hl),$47
    inc hl
    inc bc
    ld bc,640-26
    jp $e890
title_tail_end:
    SAVEBIN "metabolis_title.bin",title_entry,$-title_entry

; Checked cold-start gateways. Paired original and replacement bytes of
; equal length follow each address/count. A zero address ends the table.
    ORG $1000
native_gates:
    dw $e715
    db 7
title_actors_site_original:
    db $3a,$7e,$ff,$5f,$16,$06,$21
    nextreg $51,30
    jp title_actors
    dw $ec87
    db 7
title_actors_back_original:
    ds 7,0
    nextreg $51,$ff
    jp $e71e
    dw $e722
    db 7
title_player_site_original:
    db $22,$7a,$ff,$7b,$32,$7e,$ff
    db $22,$7a,$ff,$7b,$32,$7e,$ff
    dw $ec80
    db 7
title_player_back_original:
    ds 7,0
    nextreg $51,$ff
    jp $e72e
    dw $e893
    db 15
title_fill_site_original:
    db $0b,$78,$b1,$20,$f8,$21,$00,$00,$3e,$08,$f5,$01,$00,$bf,$c5
    db $0b,$78,$b1,$20,$f8,$21,$00,$00,$3e,$08,$f5,$01,$00,$bf,$c5
    dw $eca0
    db 18
title_fill_tail_original:
    ds 18,0
    DUP title_tail_end-title_fill_tail,i
    db {b title_fill_tail+i}
    EDUP
    dw 0
    SAVEBIN "metabolis_gates.bin",native_gates,$-native_gates

; Page 30 restores the NEX tail, then owns the first five room-mask passes.
; The original stack, ROM and display remain game-visible throughout the title.
    ORG $2100
boot_setup:
boot_map_slot EQU $+2
    nextreg $50,31
boot_stack EQU $+1
    ld sp,$1f00
    push af
    push bc
    push de
    push hl
    ld hl,boot_screen
    ld de,$4000
    ld bc,64
    ldir
boot_jump EQU $+1
    jp $0100
boot_screen: ds 64

; Store copies of these instruction sequences on page 30. The assembler
; reads their bytes below to emit the timed stores at the original addresses.
boot_fill_original:
    dec bc
    ld a,b
    or c
    db $20,$f8                  ; JR NZ,E010
    ld de,$7d00
    ld b,14
    push bc
    ld hl,$4000
    db $01                     ; first byte of LD BC,$1800
boot_fill_length EQU $-boot_fill_original

    MACRO mask_pixel
    ld a,(de)
    push de
    ld d,a
    ld a,(hl)
    and d
    pop de
    ld (hl),a
    ENDM
boot_exit_gate:
    nextreg $51,26
    jp enable_native_game
boot_exit_length EQU $-boot_exit_gate
boot_loop_gate:
    mask_pixel
    inc hl
    inc de
    nextreg $51,$ff
    dec bc
    mask_pixel
    inc hl
    inc de
    ld bc,6144-boot_install_count-4
    inc bc
    jp $e024
boot_loop_length EQU $-boot_loop_gate
boot_install_count EQU boot_loop_length+boot_exit_length

; E010 has already written one cell. The patched prefix replaces its
; remaining 26 T with NEXTREG and INC BC, then spends the second cell's
; 26 T on LD BC, INC BC and JP. Neither contended store moves.
boot_prefix:
    nextreg $51,30
    inc bc
    ld (hl),$47
    inc hl
    ld bc,0
    inc bc
    jp boot_fill
    ASSERT $-boot_prefix == boot_fill_length

boot_fill:
    DUP boot_fill_length, idx
    ld (hl),$47
    inc hl
    ld a,{b boot_fill_original+idx}
    ld ($e013+idx),a
    inc bc
    EDUP
    ; Spend the original 26 T between attribute cells on the title gates.
    DUP 3, slot
    ld (hl),$47
    inc hl
    nextreg $34,slot
    inc bc
    ld (hl),$47
    inc hl
    nextreg $38,0
    inc bc
    EDUP
    MACRO restore_title_bytes addr, fromLabel, count
    DUP count, offset
    ld (hl),$47
    inc hl
    ld a,{b fromLabel+offset}
    ld (addr+offset),a
    inc bc
    EDUP
    ENDM
    restore_title_bytes $e715, title_actors_site_original, 7
    restore_title_bytes $ec87, title_actors_back_original, 7
    restore_title_bytes $e722, title_player_site_original, 7
    restore_title_bytes $ec80, title_player_back_original, 7
    restore_title_bytes $e893, title_fill_site_original, 15
    restore_title_bytes $eca0, title_fill_tail_original, 18
    ld (hl),$47
    inc hl
    ld bc,768-2-boot_fill_length-1-67
    ld a,b
    or c
    nop
    nop
.fill:
    ld (hl),$47
    inc hl
    dec bc
    ld a,b
    or c
    jr nz,.fill
    ld de,$7d00
    ld b,14

; Each taken DJNZ enters another copy of the same pass. Its opcode,
; clocks and stack accesses are identical to the original backward DJNZ.
    MACRO native_pass
    push bc
    ld hl,$4000
    ld bc,$1800
1:
    mask_pixel
    inc hl
    dec bc
    inc de
    ld a,b
    or c
    jr nz,1B
    pop bc
    djnz $+2
    ENDM
boot_passes:
    DUP 5
    native_pass
    EDUP

; DE crossed D6F3 and EC80 in the fifth pass. Neither address is read
; again before this wipe returns. Each unrolled cell spends the 38 T
; between its bitmap write and the next mask fetch installing one byte.
    push bc
    ld hl,$4000
    ld bc,$1800
    MACRO install_mask_byte address, value
    mask_pixel
    inc hl
    inc de
    ld a,value
    ld (address),a
    inc bc
    ENDM
boot_unrolled:
    DUP boot_exit_length, idx
    install_mask_byte $d6f3+idx,{b boot_exit_gate+idx}
    EDUP
    DUP boot_loop_length, idx
    install_mask_byte $ec80+idx,{b boot_loop_gate+idx}
    EDUP
    mask_pixel
    inc hl
    inc de
    ld bc,6144-boot_install_count-2
    inc bc
    jp $ec80

; The IM2 ISR can interrupt this copy. Both PC and SP live in slot 5
; while the alternate ROM is writable. The original register save is on
; the private page-26 stack and is accessible again on return.
    DISP $a000+($-$2000)
install_hook_rom:
    ld sp,$bf00
    nextreg $54,24
    ld hl,$8000+start-$2000
    ld de,start
    ld bc,finish+20-start
    nextreg $51,$ff
    nextreg $8c,$c0
    ldir
    nextreg $8c,$80
    nextreg $51,26
    nextreg $54,4
    ld sp,HSTK-8
    jp after_rom_install
    ENT
    ASSERT $ < start_native_boot
    SAVEBIN "metabolis_boot.bin",boot_setup,$-boot_setup

; The host maps page 31 over the slot containing the suspended PC.
; The last NEXTREG in that slot exposes the real instruction at that PC.
    ORG $0100
boot_resume:
    nextreg $51,$ff
    nextreg $54,28
    ld hl,$8000+start-$2000
    ld de,start
    ld bc,finish+20-start
    nextreg $8c,$c0
    ldir
    nextreg $8c,$80
    nextreg $54,4
    pop hl
    pop de
    pop bc
boot_refresh EQU $+1
    ld a,0
    ld r,a
    pop af
boot_game_sp EQU $+1
    ld sp,0
boot_last_jump EQU $+1
    jp 0
    SAVEBIN "metabolis_resume.bin",boot_resume,$-boot_resume

    INCLUDE "metabolis_effects.inc"
    SAVEBIN "metabolis_effects.bin",effect_start,$-effect_start

    ORG $3e00
scene_work:
; Values 29..33 identify a single game object with a complete new image.
; All other draw sites use the paired XOR canvas.
classify_effect:
    ld de,direct_sites
.search:
    ld a,(de)
    or a
    ret z
    cp h
    inc de
    jr nz,.skip
    ld a,(de)
    cp l
    jr z,.found
.skip:
    inc de
    inc de
    ld a,(de)
    cp 1
    jr nz,.search
    ret
.found:
    inc de
    ld a,(de)
    ret
direct_sites:
    db $c6,$c0,29,$dc,0,30,$dc,$93,30,$d9,$8d,31,$d9,$de,31
    db $c9,$dc,32,$d7,$3f,33,$d8,$4d,34,1
scene_pending: db 0

set_plot_exit:
    ld a,(late_actor)
    or a
    jr nz,.effect
    ld a,(scene_pending)
    or a
    jr nz,.effect
    ld hl,$e1c1
    ld ($d02c),hl
    ld ($e303),hl
    ld a,$d1
    ld ($d02e),a
    ld ($e305),a
    ret
.effect:
    ld hl,figure_end
    ld ($d02d),hl
    ld ($e304),hl
    ld a,$c3
    ld ($d02c),a
    ld ($e303),a
    ret

begin_room_work:
    banked_call sprite_clear,begin_room_resume

mask_after_plot: db 0
after_effect_plot:
    push af
    ld a,(late_actor)
    or a
    call nz,publish_late_actor
    ld a,(scene_pending)
    or a
    jr z,.finish
    nextreg $07,3
    push bc
    push de
    push hl
    push ix
    nextreg $54,38
    ld hl,(game_sp)
    call route_effect
    nextreg $54,4
    pop ix
    pop hl
    pop de
    pop bc
.finish:
    pop af
    HLIB_SPEED_OUT plot_speed
    ret

finish_scene_paint:
    jp normalize_colour_pointer
finish_publish:
    ld (game_sp),sp
    ld sp,HSTK
    push af
    push bc
    push de
    push hl
    push ix
    call speed_in
    nextreg $54,38
    call finish_effect_paint
    nextreg $54,4
    call speed_out
    ld hl,normalize_colour_pointer
    ld (finish_scene_paint+1),hl
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(game_sp)
    jp normalize_colour_pointer
rotate_hud_row:
    call rotate_hud_colours
    push af
    ld a,(has_scene)
    or a
    jr z,.done
    push hl
    push de
    push bc
    nextreg $54,38
    nextreg $55,27
    call update_hud_row
    nextreg $55,5
    nextreg $54,4
    pop bc
    pop de
    pop hl
.done:
    pop af
    ret
has_scene: db 0
record_mask:
    push ix
    nextreg $54,39
    ld hl,(mask_source_offset)
    add hl,hl
    add hl,hl
    ld a,(sprite_page)
    bit 5,h
    jr z,.page_ok
    inc a
.page_ok:
    res 5,h
    set 7,h
    ld bc,(sprite_xy)
    ld de,(sprite_slot)         ; E=slot, D=colour
    push de
    ld d,e
    ld e,0
    push af
    ld a,(sprite_colour)
    ld e,a
    pop af
    call mask_remember
    pop de
    ld hl,mask_patterns
    ld d,0
    add hl,de
    ld a,(sprite_pattern)
    ld (hl),a
    jr .resolve
.hide:
    ld a,(sprite_slot)
    nextreg $34,a
    nextreg $38,0
    push ix
    nextreg $54,39
    call mask_hide
.resolve:
    push iy
    call mask_needed
    pop iy
    nextreg $54,4
    pop ix
    or a
    ret z
    ld a,(sprite_page)
    cp 48
    ret z                         ; the death animation has no gameplay HALT publisher
    ; Recover display time in the same plot. Both E290 lanes together
    ; execute 32 native row steps, and CFBB uses the same total here.
    ld a,14
    ld (rows_left),a
    ret

frame_flash:
    push af
    push bc
    push de
    push hl
    push ix
    push iy
    nextreg $54,39
    call mask_frame
    nextreg $54,4
    pop iy
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ret

prepare_plot:
    push af
    nextreg $54,39
    call inspect_plot
    nextreg $54,4
    ld a,(late_actor)
    or a
    jr nz,.late
    pop af
    jp sprite_plot
.late:
    pop af
    ret
publish_late_actor:
    nextreg $07,3
    push bc
    push de
    push hl
    ld hl,(game_sp)
    push hl
    ld hl,late_return
    ld (game_sp),hl
    ld bc,(late_bc)
    ld de,(late_de)
    ld hl,(late_hl)
    call sprite_plot
    ld a,$b2
    ld ($ecf4),a
    pop hl
    ld (game_sp),hl
    pop hl
    pop de
    pop bc
    xor a
    ld (late_actor),a
    ret
late_return: dw 0
late_bc: dw 0
late_de: dw 0
late_hl: dw 0
late_actor: db 0

    SAVEBIN "metabolis_scene.bin",scene_work,$-scene_work

    INCLUDE "metabolis_masks.inc"
    SAVEBIN "metabolis_masks.bin",mask_start,$-mask_start

    INCLUDE "metabolis_irq.inc"
    SAVEBIN "metabolis_irq.bin",irq_page,$-irq_page

    INCLUDE "metabolis_title_mix.inc"
    SAVEBIN "metabolis_title_mix.bin",title_mix,$-title_mix

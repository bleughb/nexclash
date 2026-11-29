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
figure_end:
    plot_end $d02f
overlap_begin:
    plot_begin $e2b5
overlap_end:
    plot_end $e306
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
    nextreg $51,26
    jp mark_last
ordinary_title_paint:
    nextreg $51,$ff
    jp $d79a
prepare_wait:
    nextreg $51,26
    jp prepare_last
ordinary_title_wait:
    nextreg $51,$ff
    jp $e72e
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
    ld a,1
    ld (rows_left),a
    ld hl,$e1c1
    ld ($d02c),hl
    ld ($e303),hl
    ld a,$d1
    ld ($d02e),a
    ld ($e305),a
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
    ; Page directory at $8000, masks at $8100+, saved original bytes at $9700.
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
    ld h,$97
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
    call write_shadow
    inc hl
    call write_shadow
    ret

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
    xor a
    ld (native_title_enabled),a
    push de
    call suspend_game_sites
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
    ret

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
; Switch back on the first completed row. The original INC/INC/INC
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

; The last attract iteration is followed by a wipe that consumes the old
; interrupt stack. Do its two-figure update at the original PCs and clock.
; CF9A's immediate selects $7800 on physical page 11 for normal contention.
; The visible ULA keeps scenery ink throughout. The fill restores the borrowed bytes.
    ORG $3400
attract_work:
native_title_enabled: db 1
mark_last:
    ld (game_sp),sp
    ld sp,HSTK
    push af
    push hl
    ld hl,(game_sp)
    inc hl
    inc hl
    inc hl
    ld a,(hl)
    dec a
    jr nz,.done
    ld a,$c3
    ld ($e72e),a
    ld hl,prepare_wait
    ld ($e72f),hl
.done:
    pop hl
    pop af
    ld sp,(game_sp)
    jp ordinary_title_paint

prepare_last:
    ld (game_sp),sp
    ld sp,HSTK
    push af
    push bc
    push de
    push hl
    push ix
    call speed_in
    ld hl,$cd76
    ld ($e72e),hl
    ld hl,$d3fe
    ld ($e730),hl
    ld a,(caller_speed)
    or a
    jp nz,.fallback
    ld a,(native_title_enabled)
    or a
    jp z,.fallback
    ; The native title path assumes the original stack is outside the
    ; borrowed graphics area. Other snapshots use the virtual painter.
    ld hl,(game_sp)
    ld a,h
    cp $60
    jp nz,.fallback
    ld a,l
    cp $36
    jp c,.fallback
    cp $49
    jp nc,.fallback
    ; The final update either moves an active figure or changes its
    ; direction. Other states can spawn and consult arbitrary graphics.
    ld ix,$ff8c
    call .safe_actor
    jp nc,.fallback
    ld ix,$ff9a
    call .safe_actor
    jp nc,.fallback
    ; Preserve the actual native random fetch, including its time. When its
    ; source changes under the temporary mapping the checked path is used.
    ld a,($ff94)
    dec a
    jr z,.index
    ld a,($ffa2)
    dec a
    jr nz,.checked_index
.index:
    ld hl,($5c78)
    inc hl
    ld a,h
    cp $20
    jr c,.checked_index
    cp $40
    jr nc,.ram_source
    ; Page 30 contains register scratch from $27F8 and fill code at $2800.
    cp $27
    jr c,.checked_index
    jp .fallback
.ram_source:
    cp $58
    jr c,.checked_index
    cp $5b
    jp c,.fallback
    cp $78
    jr c,.checked_index
    cp $7b
    jp c,.fallback
    cp $cb
    jp nc,.fallback
.checked_index:
    ; A different HUD needs the ordinary virtual wipe. Top 640 cells are
    ; filled before the first mask, so only the remaining 128 must agree.
    nextreg $54,27
    ld hl,$5a80
    ld de,$9a80
    ld b,128
.check_hud:
    ld a,(de)
    cp (hl)
    jp nz,.hud_fallback
    inc hl
    inc de
    djnz .check_hud
    nextreg $54,29
    ld hl,$7800
    ld de,$9800
    ld bc,640
    ldir
    nextreg $55,27
    ld hl,$b800
    ld de,$7800
    ld bc,640
    ldir
    ; The final update reads and paints the contended copy. Prepare the next
    ; wipe's shadow here. A key exit commits the copied colours instead.
    ld hl,$b800
    ld de,$b801
    ld bc,639
    ld (hl),$47
    ldir
    nextreg $55,5
    nextreg $54,4
    call suspend_game_sites
    ; These operands live in previously byte-checked routines.
    ld a,$78
    ld ($cfab),a
    ld a,$c3
    ld ($e88a),a
    ld hl,exact_title_fill
    ld ($e88b),hl
    ld hl,wait_gate
    ld de,$dd2c
    ld bc,7
    ldir
    ld hl,key_gate
    ld de,$f20c
    ld bc,7
    ldir
    ld a,$c3
    ld ($e751),a
    ld hl,$f20c
    ld ($e752),hl
    ; Spend one baseline T before the four-T HALT fetches.
    nop
    nop
    call speed_out
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(game_sp)
    jp $dd2c
.hud_fallback:
    nextreg $54,4
.fallback:
    call speed_out
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ld sp,(game_sp)
    jp ordinary_title_wait
.safe_actor:
    ld a,(ix+13)
    cp 4
    jr c,.no
    ; The two graphics streams can be shifted by up to four frames.
    ; They must remain in unchanged game RAM throughout the draw.
    ld a,(ix+3)
    call .gfx
    jr nc,.no
    ld a,(ix+5)
    call .gfx
    jr nc,.no
    ; An actor inside the screen can move at most three pixels per axis.
    ; The draw/erase and every CF9A row then stay in the visible playfield.
    ld a,(ix+0)
    sub 32
    cp 136
    jr nc,.no
    ld a,(ix+1)
    sub 4
    cp 234
    jr nc,.no
    ld a,(ix+6)
    add a,3
    cp 7
    jr nc,.no
    ld a,(ix+7)
    add a,3
    cp 7
    jr nc,.no
    ld a,(ix+0)
    add a,(ix+6)
    sub 32
    cp 136
    jr nc,.no
    ld a,(ix+1)
    add a,(ix+7)
    sub 4
    cp 234
    ret
.gfx:
    sub $80
    cp $48
    ret
.no:
    or a
    ret

recover_key:
    ld (game_sp),sp
    ld sp,HSTK
    push de
    push hl
    call speed_in
    nextreg $54,27
    ld hl,$7800
    ld de,$9800
    ld bc,640
    ldir
    nextreg $54,29
    ld hl,$9800
    ld de,$7800
    ld bc,640
    ldir
    nextreg $54,4
    call restore_after_title
    call speed_out
    pop hl
    pop de
    ld sp,(game_sp)
    pop bc
    ld a,1
    or a
    jp finish_native_return

restore_after_title:
    call restore_game_sites
    ld a,$58
    ld ($cfab),a
restore_title_operands:
    ld a,$c9
    ld ($e8b9),a
    ld hl,0
    ld ($e8ba),hl
    ld hl,$3ec1
    ld ($e751),hl
    ld a,1
    ld ($e753),a
    ret
key_gate:
    nextreg $51,26
    jp recover_key
wait_gate:
    nextreg $51,30
    jp $e72e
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
    ASSERT $ < $386e
    SAVEBIN "metabolis_attract.bin",attract_work,$-attract_work

    ORG $27f8
saved_fill_bc: dw 0
saved_fill_de: dw 0
saved_fill_hl: dw 0

    ORG $2800
exact_title_fill:
    ld hl,$5800
    MACRO literal_cell
    ld (hl),$47
    inc hl
    ENDM
    MACRO burst_cell
    literal_cell
    nextreg 7,a
    ENDM
    ; A native cell uses 26 T after INC HL. Enter turbo in 17 T and
    ; use the equivalent 72 fast T to restore data and return to 3.5 MHz.
    literal_cell
    nextreg $54,29
    inc bc
    literal_cell
    ld a,3
    ld a,3
    jr .save
.save:
    burst_cell
    exx
    ld (saved_fill_bc),bc
    ld (saved_fill_de),de
    exx
    nop
    nextreg 7,0
    burst_cell
    exx
    ld (saved_fill_hl),hl
    ld hl,$9800
    ld de,$7800
    exx
    nop
    nop
    nextreg 7,0
    literal_cell
    ld b,40
    ld a,3
    jr .copy
.repeat:
    nextreg 7,0
.copy:
    ; Nine visible cells restore sixteen borrowed bytes. The two single
    ; copies leave time to close the counted loop without touching the stack.
    DUP 7
    burst_cell
    exx
    ldi
    ldi
    exx
    jr $+2
    nextreg 7,0
    EDUP
    burst_cell
    exx
    ldi
    exx
    DUP 7
    nop
    EDUP
    nextreg 7,0
    burst_cell
    exx
    ldi
    exx
    ld a,3
    ld a,3
    dec b
    jp nz,.repeat
    nextreg 7,0
    burst_cell
    exx
    ld bc,(saved_fill_bc)
    ld de,(saved_fill_de)
    exx
    nop
    nextreg 7,0
    burst_cell
    exx
    ld hl,(saved_fill_hl)
    exx
    DUP 7
    nop
    EDUP
    nextreg 7,0
    literal_cell
    nextreg $54,4
    inc bc
fill_patch_rows:
    ASSERT $ < $3800
    SAVEBIN "metabolis_title.bin",exact_title_fill,$-exact_title_fill

    ; Relocated after the generated site restorations on page 30. The host
    ; subtracts one visible cell per site byte and relocates the sole JP.
    ORG 0
title_tail:
    literal_cell
title_count EQU $+1
    ld bc,640-368-3-1            ; copy prefix, setup, final pair, INC BC
    inc bc
    jp title_repeat
title_repeat:
    literal_cell
    dec bc
    ld a,b
    or c
    jr nz,title_repeat
    ret nz                       ; five T after the untaken final JR
    literal_cell
    xor a
    ld a,8
    ld bc,0
    ret nz
    ld (hl),$47
    ld hl,0
    nop
    jp $e899                     ; NEXTREG $51,28, then the native mask
    SAVEBIN "metabolis_title_tail.bin",title_tail,$-title_tail

; Metabolis private attribute-shadow diagnostic. Slot 1 normally reads the alt ROM.
; Each gateway is identical in the ROM and RAM images, so the NEXTREG can page
; its own slot. Save SP before the first CALL. Run displaced game-stack opcodes
; only after restoring SP and paging the ROM back in.
    DEVICE ZXSPECTRUMNEXT
    INCLUDE "lib/hlib_speed.asm"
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
bright:
    gateway work_bright
    jp $d0bd
tile:
    gateway work_tile
    jp $d118
random_xor:
    gateway work_random_xor
    jp $d1a2
platform:
    gateway work_platform
    jp $d1f9
place:
    gateway work_place
    jp $d4f8
random_direction:
    gateway work_random_direction
    jp $d524
heart:
    gateway work_heart
    jp $d5db
cycle_down:
    gateway work_cycle_down
    jp $d9fe
flash:
    gateway work_flash
    jp $dd30
final_fill:
    gateway work_final_fill
    jp $dd6f
start_fill:
    gateway work_start_fill
    jp $e013
wipe_de:
    gateway work_wipe_de
    push de
    ld d,a
    jp $e027
wheel_fill:
    gateway work_wheel_fill
    jp $e0a4
cycle_up:
    gateway work_cycle_up
    jp $e0c5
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
    gateway work_paint
    jp $e360
title_fill:
    gateway work_title_fill
    dec bc
    ld a,b
    or c
    jp $e896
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
    gateway work_end_colour
    jp $f214

; The paired plotters process a whole figure before returning. Keep their
; original stack operations and self-modified branches at the original PCs.
; Open the clock window after E290's possible tail jump to CFBB.
    MACRO clock_begin latch
    nextreg $51,26
    ld (game_sp),sp
    ld sp,HSTK
    HLIB_SPEED_IN latch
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
    clock_begin plot_speed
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
; on the game's stack. The 14 passes each hand back the incoming clock.
wipe_begin:
    clock_begin wipe_speed
    ld bc,6144
    jp $e024
wipe_end:
    clock_end wipe_speed
    pop bc
    djnz .again
    jp $e035
.again:
    jp $e01d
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
    cp $cc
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

work_bright:
    call read_hl
    and $40
    ret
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

work_tile:
    push af
    ld a,e
    call write_both
    pop af
    inc hl
    ld ($fff8),hl
    ret
work_text:
    ex de,hl
    call write_both
    ex de,hl
    ret
; The wipe can read the game stack. Its original PUSH DE runs in the gateway
; after this fetch and after restoring the game stack pointer.
work_wipe_de:
    ld a,(de)
    push af
    ld a,d
    cp $5b
    jr c,.lookup
    cp $cc
    jr nc,.lookup
    pop af
    jr .done
.lookup:
    pop af
    ex de,hl
    call read_hl
    ex de,hl
.done:
    ret
work_wipe_hl:
.loop:
    ld a,(de)
    and (hl)
    push af
    ld a,h
    cp $5b
    jr c,.lookup
    cp $cc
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
    fill_cell $47
work_start_fill:
    fill_cell $47
work_wheel_fill:
    ld (hl),d
    ld a,d
    call write_shadow
    inc hl
    ret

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

    MACRO xor_cell mask
    ld a,(hl)
    xor mask
    ld (hl),a
    shadow_hl
    ld a,(hl)
    xor mask
    ld (hl),a
    game_hl
    ret
    ENDM
work_heart:
    xor_cell $42
work_flash:
    xor_cell $55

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
work_end_colour:
    call write_both
    inc hl
    inc de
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
private_end:
    ASSERT private_end < start
    SAVEBIN "metabolis_work.bin",private_start,private_end-private_start

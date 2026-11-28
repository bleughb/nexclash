; Included by trantor_hooks. All entry gates execute in the alternate ROM.
; At work entry IX addresses the saved speed, IX, HL, DE, BC and AF on the
; game stack. The caller-supplied word following CALL identifies the work.
native:
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        nextreg $54,30
        ld ix,0
        add ix,sp
        ld l,(ix+12)
        ld h,(ix+13)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (ix+12),l
        ld (ix+13),h
        ld hl,.done
        push hl
        push de
        ld l,(ix+4)
        ld h,(ix+5)
        ld e,(ix+6)
        ld d,(ix+7)
        ld c,(ix+8)
        ld b,(ix+9)
        ld a,(ix+11)
        ret
.done:  nextreg $50,$ff
        nextreg $54,4
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

        MACRO NATIVE fn
        call native
        dw fn
        ENDM

        MACRO DIRECT_GATE label,offset
label:  push af
        ld a,(ix+offset)
        NATIVE masked_byte
        pop af
        or (ix+offset)
        ret
        ENDM
        DIRECT_GATE direct0,0
        DIRECT_GATE direct1,1
        DIRECT_GATE direct2,2
        DIRECT_GATE direct3,3
        DIRECT_GATE direct4,4

mirror_gate:
        push af
        ld a,c
        NATIVE masked_byte
        pop af
        and (hl)
        or c
        ld (hl),a
        ret

large_right:
        NATIVE large_begin
        call $d24a
        NATIVE large_end
        ret
large_left:
        NATIVE large_begin
        call $d2a7
        NATIVE large_end
        ret

object_gate:
        ld a,(de)
        NATIVE toggle_object
        xor (hl)
        ld (hl),a
        ret

dot_gate:
        ld a,(de)
        NATIVE toggle_particle
        xor (hl)
        ld (hl),a
        ret

shield_gate:
        NATIVE shield_byte
        or (hl)
        ld (hl),a
        inc hl
        ret

wipe_gate:
        NATIVE wipe_byte
        ld a,(hl)
        and d
        ld (hl),a
        ret

player_save:
        ld hl,($fb80)
        ld de,$7401
save_gate:
        NATIVE transfer_rows
        jp $d306
player_restore:
        ld hl,$7401
        ld de,($fb80)
restore_gate:
        NATIVE restore_rows
        jp $d328

scene_gate:
        NATIVE scene_attrs
        ld hl,$5b00
        jp $ea39
copy_gate:
        call $d53a
        NATIVE show_owners
        ret

; The exit of the final wipe is also the exit for the native playfield.
end_hide:
        NATIVE finish_screen
        ld hl,$4800
        jp $d5b9

full_title_exit:
        NATIVE finish_screen
        xor a
        ld ($db01),a
        jp $e640
full_death_exit:
        NATIVE finish_screen
        jp $e33a

; Alternative timing trial. Run the displaced composer at turbo too. IM2
; enters at the game's clock and resumes the exact interrupted clock/NextReg.
fast_scene:
        call fast_start
        jp scene_gate
fast_done:
        call fast_end
        ld a,($fb6b)
        jp $eaee
fast_dots:
        call fast_start
        jp $dde8
fast_undots:
        call $dde8
        jp fast_end
fast_wipe:
        call fast_start
        call $d5da
        jp fast_end

fast_start:
        push af
        push bc
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg $54,30
        ld (game_clock),a
        nextreg $54,4
        nextreg 7,3
        pop bc
        pop af
        ret

fast_end:
        push af
        nextreg $54,30
        ld a,(game_clock)
        nextreg $54,4
        nextreg 7,a
        pop af
        ret

irq_gate:
        di
        push af
        push bc
        ld bc,$243b
        in a,(c)
        push af                  ; NextReg selected by the interrupted instruction
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        dec b
        ld a,$54
        out (c),a
        inc b
        in a,(c)
        ld c,a
        nextreg $54,30
        ld a,(game_clock)
        nextreg 7,a
        ld a,c
        nextreg $54,a
        jp $dd2c

irq_exit:
        pop ix
        pop af
        nextreg 7,a
        pop af
        ld bc,$243b
        out (c),a
        pop bc
        pop af
        ei
        ret

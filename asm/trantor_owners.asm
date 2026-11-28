; Included by trantor_hooks. All entry gates execute in the alternate ROM.
; At work entry IX addresses the saved speed, IX, HL, DE, BC and AF on the
; game stack. The caller-supplied word following CALL identifies the work.
; A turbo window redirects the JP at the live IM 2 vector. The small
; RAM thunk restores the game's clock before calling its original handler.
; Game code outside the window takes its interrupts directly. Nested work
; inherits the outer vector. I and the indexed NextReg selection stay live.
irq_thunk EQU $fe20
irq_speed EQU irq_thunk+3
irq_call EQU irq_thunk+5
        MACRO TURBO_IN
        push hl
        ld hl,($feff)
        ld a,h
        cp high irq_thunk
        jr nz,1f
        ld a,l
        cp low irq_thunk
        jr nz,1f
        ld de,$0300              ; nested: already at turbo
        jr 2f
1:      ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld d,a
        ld e,1
        ld (irq_speed),a
        ld (irq_call),hl
        ld hl,irq_thunk
        ld ($feff),hl
        nextreg 7,3
2:      pop hl
        ENDM
        MACRO TURBO_OUT
        ld a,e
        or a
        jr z,3f
        push hl
        ld hl,(irq_call)
        ld a,i
        di
        jp po,1f
        ld ($feff),hl
        ld a,d
        ei
        nextreg 7,a
        jr 2f
1:      ld ($feff),hl
        ld a,d
        nextreg 7,a
2:      pop hl
3:
        ENDM

native:
        push af
        push bc
        push de
        push hl
        push ix
        TURBO_IN
        push de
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
        pop de
        TURBO_OUT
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

; At the row entry the five pose bytes can live in any game bank, including
; slot 4. Fetch them before paging in the owner code. Each word on the
; stack holds two adjacent bytes with the first in its high half.
        MACRO POSE_ROW label,worker,reverse
label:  push bc
        ld b,(ix+0)
        ld c,(ix+1)
        push bc
        ld b,(ix+2)
        ld c,(ix+3)
        push bc
        ld b,(ix+4)
        push bc
        NATIVE worker
        pop bc
        pop bc
        pop bc
        pop bc
        push bc
        push hl
        IF reverse
        ld e,(ix+0)
        jp $d2ae
        ELSE
        ld c,(ix+0)
        jp $d251
        ENDIF
        ENDM
        POSE_ROW right_row,paint_right,0
        POSE_ROW left_row,paint_left,1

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
        push de
        TURBO_IN
        nextreg $54,30
        ld (outer_state),de
        nextreg $54,4
        pop de
        pop bc
        pop af
        ret

fast_end:
        push af
        push de
        nextreg $54,30
        ld de,(outer_state)
        nextreg $54,4
        TURBO_OUT
        pop de
        pop af
        ret

        ; While the ship or an overlapping effect changes the logical bitmap,
        ; the opaque ULA has priority. Once its tiles are ready, switch the
        ; sprites and black Layer 2 background above the ULA in one write.
intro_ship:
        nextreg $15,$11
        call .original
        jp intro_show
.original:
        ld de,($7348)
        jp $6d69
intro_flame:
        nextreg $15,$11
        call .original
        jp intro_show
.original:
        ld hl,($734a)
        jp $6dae
intro_erase:
        nextreg $15,$11
        nextreg $54,40
        call ship_erase_native
        nextreg $54,4
        jp intro_show
intro_xor:
        nextreg $15,$11
        call .original
        jp intro_show
.original:
        push hl
        push af
        ld hl,$7396
        jp $703b

intro_show:
        push af
        push bc
        push hl
        push de
        TURBO_IN
        push de
        nextreg $54,40
        call ship_tiles
        nextreg $54,4
        pop de
        TURBO_OUT
        pop de
        pop hl
        pop bc
        pop af
        nextreg $15,1
        ret

intro_retire:
        nextreg $15,$11
        nextreg $69,0
        push af
        nextreg $54,30
        call hide_all
        nextreg $54,4
        pop af
        nextreg $15,1
        ld hl,$5000
        jp $6bc7

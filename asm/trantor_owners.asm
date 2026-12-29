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
        HLIB_IFF_DI             ; read twice (card patch.iff-safe-read); was LD A,I / DI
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
        nextreg $51,24
        ld ($3100),sp
        ld sp,$3000
        push af
        push bc
        push de
        push hl
        push ix
        TURBO_IN
        push de
        nextreg $54,30
        jp native_private
.done:  nextreg $50,$ff
        nextreg $54,4
        pop de
        TURBO_OUT
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,($3100)
        nextreg $51,$ff
        ret

        MACRO NATIVE fn
        call native
        dw fn
        ENDM

; Read the complete pose through the original game mapping, including
; poses crossing $9fff. The work page is accessible at $0000 and $8000.
stage_pose:
        push hl
        ld l,(ix+2)
        ld h,(ix+3)
        nextreg $50,30
        nextreg $54,4
        ld de,pose_bytes-$8000
        ld bc,320
        ldir
        nextreg $54,30
        pop hl
        ld ix,pose_bytes
        ret
right_row:
        ld ix,($fb82)
        call track_right
        jp $d24a
left_row:
        ld ix,($fb82)
        call track_left
        jp $d2a7
track_right:
        NATIVE paint_right
        ret
track_left:
        NATIVE paint_left
        ret

large_right:
        NATIVE large_begin
        call track_right
        call $d24a
        NATIVE large_end
        ret
large_left:
        NATIVE large_begin
        call track_left
        call $d2a7
        NATIVE large_end
        ret

object_gate:
        NATIVE paint_object
        ld de,$ff01
        ret

dot_gate:
        ld a,(de)
        ; The native list walker only uses game RAM outside slots 0 and 4.
        ; Keep its loop registers and current clock across this single dot.
        push af
        push bc
        push de
        push hl
        nextreg $54,30
        call toggle_particle
        nextreg $54,4
        nextreg $50,$ff
        pop hl
        pop de
        pop bc
        pop af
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
        NATIVE pace_open
        jp scene_gate
fast_done:
        NATIVE pace_finish
        call fast_end
        ld a,($fb6b)
        jp $eaee
 ; A scroll shifts 4,608 bytes. Its native copy also gives a long
; compositor time to repay its debt before the next player update.
scroll_left:
        ld hl,$73ff
        jr scroll_begin
scroll_right:
        ld hl,$6401
scroll_begin:
        call fast_start
        NATIVE scroll_open
        ret
scroll_end:
        NATIVE pace_finish
        call fast_end
        ld a,($fb5c)
        ret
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
        jr intro_show
.original:
        ld de,($7348)
        jp $6d69
intro_flame:
        nextreg $15,$11
        call .original
        jr intro_show
.original:
        ld hl,($734a)
        jp $6dae
intro_erase:
        nextreg $15,$11
        nextreg $54,40
        call ship_erase_native
        nextreg $54,4
        jr intro_show
intro_xor:
        nextreg $15,$11
        call .original
        jr intro_show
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

; Compare a candidate atlas tile with all live ownership tags. Slot 4 is
; safe across IM 2. Restore the work mapping before returning to its code.
atlas_compare:
        nextreg $50,a
        ld a,c
        nextreg $54,a
        set 7,h
        ld b,16
.row:   push hl
        DUP 16
        ld a,(de)
        cp (hl)
        jr nz,.miss
        inc de
        inc l
        EDUP
        pop hl
        inc h
        djnz .row
        xor a
        nextreg $54,30
        ret
.miss:  pop hl
        nextreg $54,30
        ret


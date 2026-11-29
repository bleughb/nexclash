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
        ASSERT $ <= $3d00
        SAVEBIN "cyberun_rom.bin",publish,$-publish

; Test harness for hlib_long.asm, run by nexclash/hooklib.py: a routine of more than 3 seconds (the original at 3.5 MHz)
; displaced at 28 MHz and held to its time, the frames counted by the interrupt wrapper or (HLIB_LONG_TICK) by ticks
        DEVICE ZXSPECTRUMNEXT
HLIB_V_LONG EQU 0x9000          ; not-address: test RAM
HLIB_LONG_NL EQU 312            ; not-address: 48K lines
V_TF    EQU 0x9020              ; not-address: the target, frames
V_TL    EQU 0x9022              ; not-address: the target, lines
V_SPEED EQU 0x9024              ; not-address: the incoming speed
V_NOW   EQU 0x9025              ; not-address: the speed the hook runs at now (the wrapper gives it back)
PASSES  EQU 64                  ; not-address: passes of the routine
        ORG 0x8000              ; not-address: the test's place
start:
        INCLUDE "hlib_long.asm"
o_long: call routine
        ret
h_long: call hlib_long_open
        ld a,3
        ld (V_NOW),a
        nextreg 7,3
        call routine
        ld a,(V_SPEED)
        ld (V_NOW),a
        nextreg 7,a
        ld de,(V_TF)
        ld hl,(V_TL)
        call hlib_long_wait
        ret
routine:
        ld d,PASSES
.p:     ld bc,0x400             ; not-address: a count
.i:
        DUP 8
        ex (sp),hl
        EDUP
        dec bc
        ld a,b
        or c
        jr nz,.i
        IFDEF HLIB_LONG_TICK
        push de
        call hlib_long_tick     ; harmless in the original's run: its time is measured with it
        pop de
        ENDIF
        dec d
        jr nz,.p
        ret
        IFNDEF HLIB_LONG_TICK
isr:    push af
        push bc
        push hl
        call hlib_long_irq
        ld a,(V_SPEED)          ; the game's handler at the game's own speed: 3,330 T
        nextreg 7,a
        ld b,0                  ; not-address: a count
.b:     djnz .b
        call hlib_long_irq_end
        ld a,(V_NOW)
        nextreg 7,a
        pop hl
        pop bc
        pop af
        ei
        ret
        ENDIF
        SAVEBIN "long.bin",start,$-start

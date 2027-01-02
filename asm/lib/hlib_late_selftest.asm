; Test harness for hlib_late.asm, run by nexclash/hooklib.py: a hook that holds interrupts off for B * 256 turns of a loop and takes
; the frame interrupt it held off at its exit. The interrupt routine is at 0x7000, made by the test (IM 2: the vector at 0x6FFF).
        DEVICE ZXSPECTRUMNEXT
HLIB_V_LATE EQU 0x9000          ; not-address: 2 bytes of test RAM
    IFDEF IM1
HLIB_LATE_ISR EQU 0x7000        ; not-address: the test's routine
    ENDIF
    IFDEF RATE
        DEFINE HLIB_V_LINES 0x9002      ; not-address: 2 bytes of test RAM
    ENDIF
        ORG 0x8000              ; not-address: the test's place
start:
        INCLUDE "hlib_late.asm"
hook:   di
        call hlib_late_mark
        push af
        push bc
        ld c,0
.w:     dec c
        jr nz,.w
        djnz .w
        pop bc
        call hlib_late_due
        jr c,.late
        pop af
        ei
        ret
.late:  pop af
    IFDEF NO_TAKE
        ei
        ret
    ENDIF
        jp hlib_late_take
        SAVEBIN "late.bin",start,$-start

; Test harness for hlib_r.asm with interrupts on (hlib_r_isr), run by nexclash/hooklib.py: one hook that uses every part, with an
; interrupt put at each of its instructions. The interrupt routine is at 0x7000, made by the test.
        DEVICE ZXSPECTRUMNEXT
HLIB_V_R EQU 0x9000             ; not-address: 4 bytes of test RAM
        IFNDEF NO_ISR
        DEFINE HLIB_R_ISR 0x7000
        ENDIF
        ORG 0x8000              ; not-address: the test's place
start:
        INCLUDE "hlib_r.asm"
hook:   HLIB_R_IN
        push af
        ds 6,0
        ld a,0x75               ; not-address: a count that carries over bit 6 and 7
        call hlib_r_set
        ds 6,0
        ld a,9                  ; not-address: a count
        call hlib_r_add
        ds 6,0
        pop af
        HLIB_R_OUT
        ret
        SAVEBIN "r.bin",start,$-start

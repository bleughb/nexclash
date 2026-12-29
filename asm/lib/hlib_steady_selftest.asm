; Test harness for asm/lib/hlib_steady.asm, assembled and run on a simulator by nexclash/steady.py selfcheck. Not a game.
        DEVICE ZXSPECTRUMNEXT

HLIB_V_PACE EQU 0xC040          ; 26
HLIB_PACE_NL EQU 312            ; 48K timing in the tests
HLIB_V_STEADY EQU 0xC060        ; 9
HLIB_STEADY_LINES EQU 700

        ORG 0x8000
        INCLUDE "hlib_iff.asm"          ; macros only
        INCLUDE "hlib_pace.asm"
    IFNDEF NEG_WINDOWS_WAIT
        INCLUDE "hlib_steady.asm"
        DW hlib_steady_stop             ; assembled only when used
    ENDIF
code_end:
        SAVEBIN "hlib_steady.bin",0x8000,code_end-0x8000

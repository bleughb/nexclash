; Test harness for ymplay.asm, run by nexclash/ymtune.py selfcheck(): the library as a game has it, in the page at slot 0. YP_TUNES lies behind it: the test
; puts the records and the packed streams there. Its rings are test RAM at slots 2 and 3.
        DEVICE ZXSPECTRUMNEXT
    IFDEF YP_1K
YP_RING EQU 0x40                ; not-address: a high byte
    ELSE
YP_RINGA EQU 0x20               ; not-address: two pages of the test's own
YP_RINGB EQU 0x21               ; not-address
    ENDIF
        ORG 0x0100              ; not-address: the test's place
start:
        INCLUDE "ymplay.asm"
YP_TUNES:
        SAVEBIN "ymplay_selftest.bin",start,$-start

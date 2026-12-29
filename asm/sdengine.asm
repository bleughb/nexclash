; SD save for a game with an engine of its own: the module page of asm/sdsave.asm with a doorway round its tape SAVE and LOAD
; (nexclash/sdengine.py). The two jumps at the page's start (mod_sa, mod_ld) and the two back to the alternate ROM lead through here:
; - the build's sprites are off while the card is at work, and as they were afterwards (NextReg 0x15 bit 0);
; - BC comes back as the ROM's tape routines leave it: a game may use it next (an OUT (C),A meant for 0x7FFD that a tape sent
;   elsewhere must not start to page a bank).
; The game's stack may lie in slot 7, where this page is now: no push here. The CPU speed stays the caller's.
        INCLUDE "sdsave.asm"
        ORG mod_end
se_start:
se_spr: db 0
se_bc:  dw 0

se_sa:  ld (se_bc),bc           ; from sa_stub, in place of sd_sa: A and BC free, H, L, DE, IX the call's
        ld bc,sd_sa
        jr se_hide
se_ld:  ld (se_bc),bc           ; from ld_stub, in place of sd_ld: C = LOAD / VERIFY
        ld bc,sd_ld
se_hide:
        ld (se_go + 1),bc
        ld bc,0x243B
        ld a,0x15
        out (c),a
        inc b
        in a,(c)
        ld (se_spr),a
        and 0xFE
        out (c),a
        ld bc,(se_bc)
se_go:  jp 0

se_sab: ld a,(se_spr)           ; to sa_back: HL = the result and the game's page, SP the game's
        nextreg 0x15,a
        ld bc,0x000E            ; what SA-BYTES leaves
        jp sa_back
se_ldb: ld a,(se_spr)
        nextreg 0x15,a
        ld bc,0xB001            ; what LD-BYTES leaves
        jp ld_back
se_end:
        ASSERT se_end <= V_SP
        SAVEBIN "sdengine_code.bin", se_start, se_end - se_start

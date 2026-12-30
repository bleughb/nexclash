; Shared hook library: save and restore the caller's CPU speed (card patch.restore-speed).
; Include it BEFORE its first use (macros only, no code); else "Unrecognized instruction: HLIB_SPEED_IN".
; NEW engines only (Dean's rule, 2026-11-04): existing engines keep their own copies until a rework.
; Unit tests and negative control: nexclash/hooklib.py (selftest.py --tools).
;
; NextREG $07 read (core zxnext.vhd 5902; JNext 1.1.104 the same): bits 5:4 = the actual speed,
; bits 1:0 = the programmed one. The latch keeps bits 1:0, the speed the caller (the stub, the game,
; the F8 key or a speed option) last wrote, and the exit writes exactly that back - never a fixed 0.
; Port 0x243B is left selecting register 7: a Spectrum game never uses 0x243B / 0x253B, and NEXTREG
; never changes the selection (docs/NEXT_REGISTERS.md). A hook whose game does use them saves 0x243B.
; Each macro takes the latch byte's address: a hook that can run inside another hook (an ISR hook)
; uses its own latch, or the inner exit restores the outer's 28 MHz into the outer's latch.
; No DI / EI, no IX / IY / alternate registers. Usable with interrupts on.

; HLIB_SPEED_IN latch: latch the incoming speed, then 28 MHz. Keeps every register and flag;
; 4 bytes of stack below SP. 97 T at the incoming clock before the NEXTREG, 40 T after it.
        MACRO HLIB_SPEED_IN latch
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (latch),a
        nextreg 0x07,3
        pop bc
        pop af
        ENDM

; HLIB_SPEED_IN_ABC latch: the same without the stack; A, F, B, C are lost.
        MACRO HLIB_SPEED_IN_ABC latch
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (latch),a
        nextreg 0x07,3
        ENDM

; HLIB_SPEED_OUT latch: back to the latched speed. Keeps every register and flag; 2 bytes of stack.
        MACRO HLIB_SPEED_OUT latch
        push af
        ld a,(latch)
        nextreg 0x07,a
        pop af
        ENDM

; HLIB_SPEED_OUT_A latch: the same without the stack; A is lost, the flags are kept.
        MACRO HLIB_SPEED_OUT_A latch
        ld a,(latch)
        nextreg 0x07,a
        ENDM

; Stack forms, for hooks with no RAM of their own (hooks in the alt ROM image, which most new engines
; use): the caller's speed is kept on the stack instead of in a latch. Use them as a pair, stack
; balanced between them:
;       push af / push bc               ; the hook saves A, F, B, C first (the IN form loses them)
;       HLIB_SPEED_IN_SP                ; one word pushed: the caller's speed in A
;       ...the hook's work...           ; leaves the stack as it found it
;       HLIB_SPEED_OUT_SP               ; that word popped, the speed written back
;       pop bc / pop af
; Never write a constant to NextReg 7 on a hook's way out: a speed the player chose (F8) is lost.
; HLIB_SPEED_IN_SP: A, F, B, C lost; 2 bytes of stack kept until HLIB_SPEED_OUT_SP.
        MACRO HLIB_SPEED_IN_SP
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
        ENDM

; HLIB_SPEED_OUT_SP: the word HLIB_SPEED_IN_SP pushed taken back; A and F lost (the hook's own POP AF
; restores them).
        MACRO HLIB_SPEED_OUT_SP
        pop af
        nextreg 0x07,a
        ENDM

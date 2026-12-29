; Shared hook library: "no slowdown in busy scenes" (an NXC option, OFF by default; nexclash/steady.py; card
; patch.steady-busy-scenes). Added to an engine that already keeps the original's time with hlib_pace.asm.
;
; The default build waits after each piece of drawing until the original's time for it has passed: the original's
; speed, its slowdown too. With this file those waits are not made but written down (the bank); at the loop's end the
; pass gets the bank's time back, but never beyond the usual pass:
;     the original's pass = time so far + bank - debt;   wait until min(the original's pass, HLIB_STEADY_LINES)
; A pass the original does within HLIB_STEADY_LINES keeps its time; a longer one ends as soon as its work is done,
; but no sooner than HLIB_STEADY_LINES. No pass is ever shorter than the usual one or longer than the original's.
; The game's code, its random numbers and R are not touched: only where the time is spent changes.
;
; Turn it on, all under IFDEF HLIB_STEADY (without the define not one byte differs):
;   HLIB_V_STEADY EQU <9 bytes of hook RAM, zero at start>
;       +0 1 = a pass is open, +1 line and +3 held total at the last reading, +5 lines of the pass, +7 bank (1/16 lines)
;   HLIB_STEADY_LINES EQU <the usual pass, whole lines: python -m nexclash.steady target>
;   HLIB_STEADY_MAX EQU <a pass longer than this is none: a menu, a new room> (optional; default 4 x HLIB_STEADY_LINES)
;   INCLUDE "lib/hlib_steady.asm" after hlib_pace.asm. It writes a jump over the first bytes of hlib_pace_wait and
;       hlib_debt_open, so every window of the engine (hlib_pace_waitk too) is banked with no other change.
;   HL = the hook's unmeasured part (1/16 lines), CALL hlib_steady_pass once a pass, at one place all passes reach,
;       at the loop's end. Interrupts on at the site: at the caller's speed (HLIB_SPEED_OUT first), as hlib_pace_wait.
;   CALL hlib_steady_stop where the loop is left (a new room, the menu): the bank is waited out, and windows wait as
;       in the default build until the next hlib_steady_pass. Without it a pass over HLIB_STEADY_MAX ends the same way,
;       its bank lost.
; Needs a window or debt hook at least every frame of a pass (the line counter wraps: a frame without one is not seen, and
; the pass comes out a frame too long: add a debt hook in the gap). Not with HLIB_PACE_V1, nor a loop that waits for
; the interrupt itself (HALT): there the interrupt sets the usual speed. INCLUDE it before the SAVEBIN that holds
; hlib_pace.asm: it writes into that file's code.
; AF, BC, DE, HL lost; IX, IY and the alternate set kept. Unit tests: nexclash/steady.py.

    IFDEF HLIB_PACE_V1
        ASSERT 0                ; hlib_steady needs the current pace library
    ENDIF
        ASSERT HLIB_STEADY_LINES < 4000
HLIB_STEADY_WIN EQU 11          ; 1/16 lines: a wait ends on a line's start, half a line early on average, and the
                                ; sums after a banked window's last reading take 3
    IFNDEF HLIB_STEADY_MAX
HLIB_STEADY_MAX EQU 4 * HLIB_STEADY_LINES
    ENDIF

; the pass's lines brought up to now; a pass past HLIB_STEADY_MAX is closed, its bank lost
hlib_steady_tick:
        ld a,(HLIB_V_STEADY)
        or a
        ret z
        ld de,(HLIB_V_STEADY + 1)
        ld bc,(HLIB_V_STEADY + 3)
        call hlib_since_c
        ld de,(HLIB_V_PACE + 22)
        ld (HLIB_V_STEADY + 1),de
        ld de,(HLIB_V_PACE + 24)
        ld (HLIB_V_STEADY + 3),de
        ld de,(HLIB_V_STEADY + 5)
        add hl,de
        ld (HLIB_V_STEADY + 5),hl
        ld de,HLIB_STEADY_MAX
        or a
        sbc hl,de
        ret c
        xor a
        ld (HLIB_V_STEADY),a
        ret

; in place of hlib_debt_open: the window opens first, so the tick is in the debt
hlib_steady_debt:
        call hlib_now
        ld (HLIB_V_PACE + 8),hl
        ld (HLIB_V_PACE + 20),de
        jr hlib_steady_tick

; in place of hlib_pace_wait: HL = target, A = incoming speed. The time left goes to the bank.
hlib_steady_wait:
        push hl
        push af
        call hlib_steady_tick
        pop bc                  ; B = the speed
        pop hl
        ld a,(HLIB_V_STEADY)
        or a
        ld a,(HLIB_V_PACE + 10)
        jp z,hlib_pace_wait + 4 ; no pass open: the wait itself
        or a
        ret z                   ; no window open
        xor a
        ld (HLIB_V_PACE + 10),a
        inc b
        jr .sc
.sh:    srl h
        rr l
.sc:    djnz .sh                ; target at the incoming clock
        push hl
        call hlib_pace_tick
        call hlib_pace_wait.x16 ; the window's lines so far
        ex de,hl
        pop hl
        or a
        sbc hl,de
        jr c,.late
        ld de,HLIB_STEADY_WIN
        or a
        sbc hl,de
        ret c
        ld de,(HLIB_V_STEADY + 7)
        add hl,de
        jr nc,.w
        ld hl,0xFFFF
.w:     ld (HLIB_V_STEADY + 7),hl
        ret
.late:  ex de,hl                ; over its target: debt, as in the default build
        ld hl,0
        or a
        sbc hl,de
        jp hlib_debt_add

; HL = the bank less the debt, both taken (0 when the debt is larger: what is left of it stays)
hlib_steady_net:
        ld hl,(HLIB_V_STEADY + 7)
        ld de,(HLIB_V_PACE + 4)
        or a
        sbc hl,de
        ld de,0
        ld (HLIB_V_STEADY + 7),de
        jr nc,.w
        ex de,hl                ; HL = 0, DE = -(debt left)
        push hl
        or a
        sbc hl,de
        ex de,hl
        pop hl
.w:     ld (HLIB_V_PACE + 4),de
        ret

    IFUSED hlib_steady_stop
; the loop is left: wait the whole bank out, then no pass until hlib_steady_pass
hlib_steady_stop:
        ld a,(HLIB_V_STEADY)
        or a
        ret z
        call hlib_pace_open
        call hlib_steady_net
        xor a
        ld (HLIB_V_STEADY),a
        jr hlib_steady_pay
    ENDIF

; the end of a pass and the start of the next. HL = the hook's unmeasured part (1/16 lines)
hlib_steady_pass:
        push hl
        call hlib_pace_open     ; this hook's own time is in the window its wait closes
        pop hl
        call hlib_debt_add
        call hlib_steady_tick
        ld a,(HLIB_V_STEADY)
        or a
        ld hl,0
        jr z,.pay               ; the first pass: nothing to wait for
        call hlib_steady_net
        ex de,hl
        ld hl,HLIB_STEADY_LINES
        ld bc,(HLIB_V_STEADY + 5)
        or a
        sbc hl,bc               ; the lines up to the usual pass
        jr nc,.room
        ld hl,0
.room:  call hlib_pace_wait.x16
        or a
        sbc hl,de
        jr nc,.all              ; the original's pass is no longer than the usual one: all of it
        add hl,de
        ex de,hl
.all:   ex de,hl
.pay:   call hlib_steady_pay
        ld hl,(HLIB_V_PACE)     ; the next pass starts at the wait's last reading
        ld (HLIB_V_STEADY + 1),hl
        ld hl,(HLIB_V_PACE + 18)
        ld (HLIB_V_STEADY + 3),hl
        ld hl,0
        ld (HLIB_V_STEADY + 5),hl
        ld (HLIB_V_STEADY + 7),hl
        ld a,1
        ld (HLIB_V_STEADY),a
        ret

hlib_steady_pay:
        ld b,0                  ; real time: scaled when it was banked
        ld a,(HLIB_V_PACE + 10)
        jp hlib_pace_wait + 4

hlib_steady_end:
        ORG hlib_pace_wait
        jp hlib_steady_wait
        nop
        ORG hlib_debt_open
        jp hlib_steady_debt
        ORG hlib_steady_end

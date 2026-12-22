; The Sentinel (Firebird, 1987, 48K) - the smoothness route: the view renderer at 28 MHz, the pan steps held to their
; original time, the interrupt routine at the game's own speed. Nothing is drawn by the hooks: every pixel is the
; game's own. Facts: games/the_sentinel.md; sites: docs/sites/the_sentinel.json.
;
; Three hooks, code and state in RAM page 24 at slot 1 (0x2000-0x3FFF: a copy of the 48K ROM's upper half, the hooks in
; its 0xFF span from 0x386E, the state at its end; the game never writes there):
; - e_view (local.view.entry: LD HL,0x656E -> JP e_view): the renderer (painter, projection, span fills; onto the
;   screen or into the pan buffer) runs from its second instruction at 28 MHz and returns to the hook, which puts the
;   caller's speed back. No hold: a view appears sooner, drawn the same way, back to front.
; - e_step (local.pan.step.call: CALL 0xB3C6 -> CALL e_step): the click 0x8D03 at the caller's speed, then the step
;   body (0xB3C9) at 28 MHz inside a pace window (hlib_pace) held to the original body's time for the step's mode
;   (the pan loop ticks the game clock once a step: lesson.game-clock-ticked-by-draw-loop). The option byte v_fast
;   (NXC option "Fast turns", off) skips the hold. A step that ends with (local.pan.steps) negative returned at once in
;   the original (RET M) and is not held.
; - isr_w (the operand of local.irq.install: the JP at 0xFFF4 that the IM 2 vector reaches): the game's interrupt
;   routine runs at the game's speed (the one a 28 MHz hook latched, else the speed in force): its keys, game clock and
;   beeper sound keep their timing; its time is left out of the pace window (hold / resume). It ends selecting
;   NextREG 7 (lesson.nextreg-select-shared-state: an interrupted HLIB speed read reads register 7 again).
; R (patch.preserve-r: the dissolve 0xB9F3 and the random routines read it) is put back at every return to game code:
; each hook reads R at its entry and after each game routine it calls, and sets it before each call and before its
; return so that the game code sees the original's count.

        DEVICE ZXSPECTRUMNEXT

HLIB_V_PACE  EQU 0x3CC0         ; not-address: 26 bytes of pace state at the end of the hook page's span (zero at start)
HLIB_PACE_NL EQU 312            ; not-address: video lines a frame, 48K timing
V_R     EQU 0x3CE0              ; not-address: R read by the main-line hooks
V_HS    EQU 0x3CE1              ; not-address: the caller's speed a 28 MHz hook latched; 0xFF when none runs
V_MODE  EQU 0x3CE2              ; not-address: the mode of the step in work
V_IR    EQU 0x3CE3              ; not-address: R read by the interrupt wrapper

        ORG 0x386E
; ---- local.view.entry: JP e_view. The renderer from SITE_LOCAL_VIEW_ENTRY + 3 with HL = 0x656E, at 28 MHz.
; M1s from the JP's fetch: R read at Q + 4 (Q = R before the fetch at the site); the renderer starts at Q + 1 as in the
; original (4 M1s from the LD R,A: POP BC, POP AF, LD HL, CALL); back in the hook R = the original's at the caller's
; next instruction, read at + 3, and the caller sees it (3 M1s from the LD R,A: POP BC, POP AF, RET).
e_view: push af
        ld a,r
        ld (V_R),a
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_HS),a
        nextreg HW_NR_TURBO,3
        ld a,(V_R)
        ld b,a
neg_rv: sub 7                   ; not-address: R fix-up, 4 read + 4 to the renderer - 1
        xor b
        and 0x7F
        xor b                   ; bit 7 kept
        ld r,a
        pop bc
        pop af
        ld hl,SITE_LOCAL_VIEW_LIST      ; the covered LD HL,0x656E
        call SITE_LOCAL_VIEW_ENTRY + 3
        push af
        ld a,r
        ld (V_R),a
        ld a,(V_HS)
neg_vsp:
        nextreg HW_NR_TURBO,a
        ld a,0xFF
        ld (V_HS),a
        push bc
        ld a,(V_R)
        ld b,a
        sub 6                   ; not-address: R fix-up, 3 read + 3 to the caller
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret

; ---- local.pan.step.call: CALL e_step. The click at the caller's speed, the body at 28 MHz in a pace window.
; R: read at Q + 4 (Q before the CALL's fetch); the click starts at Q + 2 as in the original (3 M1s from the LD R,A:
; POP BC, POP AF, CALL); the body at its R + 0 (3 M1s: POP BC, POP AF, CALL, after the read at + 3); the caller at its
; R + 0 (3 M1s: POP BC, POP AF, RET).
e_step: push af
        ld a,r
        ld (V_R),a
        push bc
        ld a,(V_R)
        ld b,a
        sub 5                   ; not-address: R fix-up, 4 read + 3 to the click - 2
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        call SITE_LOCAL_CLICK
        push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        ld a,(SITE_LOCAL_PAN_MODE)
        ld (V_MODE),a
        call hlib_pace_open
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_HS),a
        nextreg HW_NR_TURBO,3
        pop hl
        pop de
        ld a,(V_R)
        ld b,a
        sub 6                   ; not-address: R fix-up, 3 read + 3 to the body
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        call SITE_LOCAL_PAN_STEP + 3
        push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        ld a,(V_HS)
        nextreg HW_NR_TURBO,a   ; the wait runs at the caller's speed (the ISR at its own clock meanwhile)
        ld a,(v_fast)
        or a
        jr nz,es_nw             ; "Fast turns": no hold
        ld a,(SITE_LOCAL_PAN_STEPS)
        or a
        jp m,es_nw              ; the last step: the original returned at once
        ld a,(V_MODE)
        cp 4
        jr nc,es_nw             ; no pan mode: the original's short path
        cp 2
        jr c,es_n
        ld a,(SITE_LOCAL_PAN_STEPS)
        cp 7                    ; not-address: up / down at 7 steps left compose new rows (0xB599, longer)
        ld a,(V_MODE)
        jr nz,es_n
        add a,2                 ; the long up / down targets
es_n:   add a,a
        ld l,a
        ld h,0
        ld de,es_t
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(V_HS)
neg_hold:
        call hlib_pace_wait
        jr es_x
es_nw:  xor a
        ld (HLIB_V_PACE + 10),a ; the window closed with no wait
es_x:   ld a,0xFF
        ld (V_HS),a
        pop hl
        pop de
        ld a,(V_R)
        ld b,a
        sub 6                   ; not-address: R fix-up, 3 read + 3 to the caller
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret
; the step body's original time by mode, 1/16 lines at 3.5 MHz (T / 14; the recording's steps, ISR and click left
; out: 0 left 106,836 T, 1 right 107,322, 2 up 95,527, 3 down 95,541; up / down when 7 steps are left (new rows):
; 186,777 and 224,194; games/the_sentinel.md)
es_t:   dw 7631, 7666, 6823, 6824, 13341, 16014
v_fast: db 0                    ; NXC option "Fast turns": 1 = pan steps not held

; ---- isr_w: the IM 2 jump's target (operand of local.irq.install). Interrupts off. The game's routine at the game's
; speed, its time held out of the pace window. R: read at J + 3 (J = R after the JP's fetch at 0xFFF4); the routine
; starts at J (1 M1 from the LD R,A: CALL); back here at the original's R after its RET, read at + 3; the interrupted
; code sees it (5 M1s from the LD R,A: POP HL, POP BC, POP AF, EI, RET).
isr_w:  push af
        ld a,r
        ld (V_IR),a
        push bc
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        push af                 ; the speed in force (stack: a nested interrupt keeps its own)
        nextreg HW_NR_TURBO,3   ; the wrapper's own work at 28 MHz
        call hlib_pace_hold
        ld a,(V_HS)
        cp 4
        jr c,iw_s               ; a 28 MHz hook runs: the game's speed is the one it latched
        pop af
        push af                 ; else the speed in force is the game's
iw_s:
neg_isp:
        nextreg HW_NR_TURBO,a
        ld a,(V_IR)
        ld b,a
        sub 4                   ; not-address: R fix-up, 3 read + 1 to the routine
        xor b
        and 0x7F
        xor b
        ld r,a
        call SITE_IRQ_HANDLER
        di
        ld a,r
        ld (V_IR),a
        nextreg HW_NR_TURBO,3
        call hlib_pace_resume
        pop af
        nextreg HW_NR_TURBO,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a               ; NextREG 7 selected again
        ld a,(V_IR)
        ld b,a
        sub 8                   ; not-address: R fix-up, 3 read (DI too) + 5 to the interrupted code
        xor b
        and 0x7F
        xor b
        ld r,a
        pop hl
        pop bc
        pop af
        ei
        ret

        INCLUDE "lib/hlib_pace.asm"
hooks_end:

        SAVEBIN "ts_rom.bin",e_view,hooks_end-e_view

; The Sentinel (Firebird, 1987, 48K) - the smoothness route: the view renderer at 28 MHz, the time it saves waited out
; before the player's next go, the pan steps held to their original time and drawn clear of the beam, the interrupt
; routine at the game's own speed. Nothing is drawn by the hooks: every pixel is the game's own. Facts:
; games/the_sentinel.md; sites: docs/sites/the_sentinel.json.
;
; Five hooks, code and state in RAM page 24 at slot 1 (0x2000-0x3FFF: a copy of the 48K ROM's upper half, the hooks in
; its 0xFF span from 0x386E, the state at its end; the game never writes there):
; - e_view (local.view.entry: LD HL,0x656E -> JP e_view): the renderer (painter, projection, span fills; onto the
;   screen or into the pan buffer) runs from its second instruction at 28 MHz and returns to the hook. The hook measures
;   the time it took, works out the original's (V_CAL: this machine's own ratio, measured once) and keeps the
;   difference in V_DEBT. Title landscapes (called from 0x84C5) owe nothing.
; - e_main (local.main.call: CALL 0x8309 -> CALL e_main; local.main.jump: JP 0x8309 -> JP e_main; no other way leads
;   there): just before the main loop's start, the first point after a turn or a new view where the game takes keys: waits
;   V_DEBT out, the game in the state it draws in, its clock running as it did in the drawing, then goes to 0x8309. A
;   letter key (U, H, B, R ...) that is down as it begins or goes down in it ends it: the rest stays owed, and isr_w tells
;   the loop when the keys were seen up before (the original's has by then: a key it finds down at its start does nothing for U while held). So a
;   view appears sooner, and a turn, a look up or down, an object made or a robot changed takes the original's time.
;   The option byte v_quick (NXC option "Quick turning", off) owes nothing: no wait.
; - e_step (local.pan.step.call: CALL 0xB3C6 -> CALL e_step): the click 0x8D03 at the caller's speed, then the step
;   body (0xB3C9) at 28 MHz, started while the beam is below the view (no step is shown half moved), held to the
;   original body's time for the step's mode (the pan loop ticks the game clock once a step:
;   lesson.game-clock-ticked-by-draw-loop). The option byte v_fast (NXC option "Fast slide", off) skips the hold. A step
;   that ends with (local.pan.steps) negative returned at once in the original (RET M) and is not held.
; - e_fill (local.colour.fill: LD (0xB956),A -> JP e_fill): the game hides a new full view under one colour while it is
;   drawn and shows it by filling the colour cells: the fill starts when the beam is below the picture, so no frame shows
;   half of each. The wait is taken off V_DEBT.
; - isr_w (the operand of local.irq.install: the JP at 0xFFF4 that the IM 2 vector reaches): the game's interrupt
;   routine runs at the game's speed (the one a 28 MHz hook latched, else the speed in force): its keys, game clock and
;   beeper sound keep their timing; its time is left out of the hooks' clock (V_ACC, V_SEG). It ends
;   selecting NextREG 7 (lesson.nextreg-select-shared-state).
; The time keeping is the hooks' own (after hlib_pace): a view lasts up to 340 frames, the library's window 13.
; R (patch.preserve-r: the dissolve 0xB9F3 and the random routines read it) is put back at every return to game code:
; each hook reads R at its entry and after each game routine it calls, and sets it before each call and before its
; return so that the game code sees the original's count. An interrupt taken inside a hook (the waits) adds its own
; fetches to the hook's copy (isr_w), as it added them to R in the original.

        DEVICE ZXSPECTRUMNEXT

NLINES  EQU 312                 ; not-address: video lines a frame, 48K timing
V_ACC   EQU 0x3CC0              ; not-address: the main-line clock: lines up to the last interrupt, its routine's left out
V_SEG   EQU 0x3CC2              ; not-address: the line at the last interrupt's end
V_FR    EQU 0x3CC4              ; not-address: interrupts counted (8 bits)
V_LAST  EQU 0x3CC5              ; not-address: the clock at the last reading
V_CNT   EQU 0x3CC8              ; not-address: lines still to wait (24 bits, negative = past)
V_DEBT  EQU 0x3CCB              ; not-address: lines the views since the last main-loop start still owe (24 bits, signed)
V_CAL   EQU 0x3CCE              ; not-address: lines CAL_L lines of the original take at 28 MHz here (0 = not measured)
V_PL    EQU 0x3CD0              ; not-address: polls left (an emulator with no line counter never hangs)
V_LIM   EQU 0x3CD2              ; not-address: the last line a step may start at (255 = any below the view)
CAL_L   EQU 2048                ; not-address: calib's time in the original, lines
OVH     EQU 6                   ; not-address: lines of a view hook's own time outside the measured span
V_UP    EQU 0x3CD3              ; not-address: this wait: bit 0 = the letter keys were up, bit 1 = one is down; 3 also: no key at its end
V_R     EQU 0x3CE0              ; not-address: R read by the main-line hooks
V_HS    EQU 0x3CE1              ; not-address: the caller's speed a 28 MHz hook latched; 0xFF when none runs
V_IR0   EQU 0x3CE2              ; not-address: R at the interrupt wrapper's entry
V_IR    EQU 0x3CE3              ; not-address: R read by the interrupt wrapper

        ORG 0x386E
; ---- local.view.entry: JP e_view. The renderer from SITE_LOCAL_VIEW_ENTRY + 3 with HL = 0x656E, at 28 MHz.
; M1s from the JP's fetch: R read at Q + 4 (Q = R before the fetch at the site); the renderer starts at Q + 1 as in the
; original (4 M1s from the LD R,A: POP BC, POP AF, LD HL, CALL); back in the hook R = the original's at the caller's
; next instruction, read at + 3, and the caller sees it (3 M1s from the LD R,A: POP BC, POP AF, RET).
e_view: push af
        call getr
        push bc
        push de
        call fast
        ld hl,(V_CAL)
        ld a,h
        or l
        call z,calib
        call open
        pop de
neg_rv: ld b,9                 ; not-address: R fix-up, 4 read + 4 to the renderer - 1, + 2: getr's CALL, setr's RET
        call setr
        pop bc
        pop af
        ld hl,SITE_LOCAL_VIEW_LIST      ; the covered LD HL,0x656E
        call SITE_LOCAL_VIEW_ENTRY + 3
        push af
        call getr
        push bc
        push de
        push hl
        call now
        ld de,(V_LAST)
        or a
        sbc hl,de
        ex de,hl                ; DE = the lines the view took here
        push de
        ld bc,(V_CAL)
        ld hl,0
        ld a,27                 ; not-address: 16 bits of DE + log2 CAL_L
ev_d:   sla e                   ; V_CNT = DE x CAL_L / V_CAL: the original's lines
        rl d
        adc hl,hl
        sbc hl,bc
        jr nc,ev_s
        add hl,bc
ev_s:   ccf
        push hl
        ld hl,V_CNT
        rl (hl)
        inc hl
        rl (hl)
        inc hl
        rl (hl)
        pop hl
        dec a
        jr nz,ev_d
        call scale
        pop de
        ld hl,OVH
        add hl,de
        ex de,hl
        ld hl,9                 ; not-address: the caller's return address, high byte
        add hl,sp
        ld a,(hl)
        cp SITE_LOCAL_TITLE_VIEW >> 8
        jr z,ev_0
        ld a,(v_quick)
        or a
        jr nz,ev_0
        ld hl,(V_CNT)
        sbc hl,de               ; less what it took
        ex de,hl
        ld a,(V_CNT + 2)
        sbc a,0
        jr c,ev_x
        ld hl,(V_DEBT)
        add hl,de
        ld (V_DEBT),hl
        ld hl,V_DEBT + 2
        adc a,(hl)
        ld (hl),a
        jr ev_x
ev_0:   xor a
        ld h,a
        ld l,a
        ld (V_DEBT),hl
        ld (V_DEBT + 2),a
ev_x:   pop hl
        pop de
        ld a,(V_HS)
neg_vsp:
        nextreg HW_NR_TURBO,a
        jp hk_x

; ---- local.pan.step.call: CALL e_step. The click at the caller's speed, the body at 28 MHz, the rest waited out.
; R: read at Q + 4 (Q before the CALL's fetch); the click starts at Q + 2 as in the original (3 M1s from the LD R,A:
; POP BC, POP AF, CALL); the body at its R + 0 (3 M1s: POP BC, POP AF, CALL, after the read at + 3); the caller at its
; R + 0 (3 M1s: POP BC, POP AF, RET).
e_step: push af
        call getr
        push bc
        ld b,7                 ; not-address: R fix-up, 4 read + 3 to the click - 2, + 2: getr's CALL, setr's RET
        call setr
        pop bc
        pop af
        call SITE_LOCAL_CLICK
        push af
        call getr
        push bc
        push de
        push hl
        call open
        call fast
        ld hl,0
        ld a,(SITE_LOCAL_PAN_STEPS)
        dec a
        jp m,es_t0              ; the last step: the original returned at once
        ld c,a
        ld a,(SITE_LOCAL_PAN_MODE)
        cp 4
        jr nc,es_t0             ; no pan mode: the original's short path
        ld b,255                ; not-address: any line below the view
        cp 2
        jr c,es_n
        ld e,a
        ld a,c
        cp 7                    ; not-address: up / down at 7 steps left compose new rows (0xB599, longer)
        ld a,e
        jr nz,es_n
        add a,2                 ; the long up / down targets
        ld b,215                ; not-address: a long body must start early to be done when the beam comes
es_n:   add a,a
        ld e,a
        ld d,0
        ld hl,es_t
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        ld a,b
        ld (V_LIM),a
        ld a,(V_HS)
        cp 2                    ; a caller at 14 or 28 MHz has no time for the beam
neg_beam:
        call c,beam
        pop hl
es_t0:  ld a,(v_fast)
        or a
        jr z,es_h
        ld hl,0                 ; "Fast slide": no hold
es_h:   ld (V_CNT),hl
        xor a
        ld (V_CNT + 2),a
        call scale
        call tick               ; the beam wait counts
        pop hl
        pop de
        ld b,8                 ; not-address: R fix-up, 3 read + 3 to the body, + 2: getr's CALL, setr's RET
        call setr
        pop bc
        pop af
        call SITE_LOCAL_PAN_STEP + 3
        push af
        call getr
        push bc
        push de
        push hl
        ld a,(V_HS)
        nextreg HW_NR_TURBO,a   ; the wait runs at the caller's speed (the ISR at its own clock meanwhile)
neg_hold:
        call wait
        pop hl
        pop de
; the shared end of e_view and e_step: R for the caller, 3 read + 3 to it (POP BC, POP AF, RET)
hk_x:   ld a,0xFF
        ld (V_HS),a
        ld b,8                 ; not-address: R fix-up, + 2: getr's CALL, setr's RET
        call setr
        pop bc
        pop af
        ret
; the step body's time on a 48K by mode in lines (T / 224), with the ULA's share of its memory accesses (a step copies
; the screen; a plain T count leaves that out): 0 left 125,800 T, 1 right 126,300, 2 up and 3 down 107,550; up / down when
; 7 steps are left (new rows): 199,000 and 236,500; ISR and click left out; games/the_sentinel.md
es_t:   dw 562, 564, 480, 480, 888, 1056
v_fast: db 0                    ; NXC option "Fast slide": 1 = pan steps not held
v_quick: db 0                   ; NXC option "Quick turning": 1 = no wait for the time a view saved

; ---- local.main.call: CALL e_main, local.main.jump: JP e_main (their address patched only). R: read at Q + 5 (Q before the
; site's fetch); the main loop starts at Q + 1 (4 M1s from the LD R,A: RET, POP BC, POP AF, JP).
e_main: push af
        call getr
        push bc
        push de
        push hl
        ld hl,(V_DEBT)
        ld a,(V_DEBT + 2)
        ld (V_CNT),hl
        ld (V_CNT + 2),a
        or h
        or l
        jr z,em_x
        xor a
        ld h,a
        ld l,a
        ld (V_DEBT),hl
        ld (V_DEBT + 2),a
        ld (V_UP),a
        call open
neg_main:
        call em_w
        ld a,(V_UP)
        and 2                   ; not-address: as said
        jr nz,em_go
        xor a                   ; all eight half rows: no key down now is what the interrupt routine finds at its next go;
        in a,(HW_PORT_ULA)      ; a key pressed before that go must not be an old one
        or 0xE0                 ; not-address: bits 0-4 are the keys
        inc a
        jr nz,em_x
        ld a,3                  ; not-address: as said
        ld (V_UP),a
        jr em_x
em_go:  ld hl,(V_CNT)           ; a key pressed anew: the rest is owed on
        ld (V_DEBT),hl
        ld a,(V_CNT + 2)
        ld (V_DEBT + 2),a
em_x:   pop hl
        pop de
        ld b,8                  ; not-address: R fix-up, 5 read + 4 to the main loop - 1
        call setr
        pop bc
        pop af
        jp SITE_LOCAL_MAIN_ENTRY
; the wait, the letter keys watched
em_w:   ld hl,0
        ld (V_PL),hl
em_l:   call tick
        ld a,0x19               ; not-address: the five half rows of letters, ENTER, SPACE and the shifts
        in a,(HW_PORT_ULA)
        or 0xE0                 ; not-address: bits 0-4 are the keys
        inc a
        jr nz,em_d
        inc a
        ld (V_UP),a
        jr em_n
em_d:   ld hl,V_UP              ; down: pressed anew, or in the drawing before the wait: the original's loop finds it now, too
        set 1,(hl)              ; not-address: a flag
        ret
em_n:   ld a,(V_CNT + 2)
        rlca
        ret c
        ld hl,(V_CNT)
        or h
        or l
        ret z
        call poll
        jr nz,em_l
        ret

; ---- local.colour.fill: JP e_fill (the covered LD (0xB956),A runs here). First of all: the
; interrupt routine reads it, in the wait too. R: read at Q + 5; the game goes on at SITE_LOCAL_COLOUR_FILL + 3 with
; Q + 1 (3 M1s from the LD R,A: POP BC, POP AF, JP).
e_fill: ld (SITE_LOCAL_COLOUR_SCHEME),a
        push af
        call getr
        push bc
        push de
        push hl
        ld hl,(V_DEBT)
        ld a,(V_DEBT + 2)
        ld (V_CNT),hl
        ld (V_CNT + 2),a
        call open
        ld a,215                ; not-address: the fill takes 85 lines, an interrupt up to 32
        ld (V_LIM),a
neg_fill:
        call beam
        call tick
        ld hl,(V_CNT)
        ld a,(V_CNT + 2)
        ld (V_DEBT),hl
        ld (V_DEBT + 2),a
        pop hl
        pop de
        ld b,9                 ; not-address: R fix-up, 5 read + 3 to the game - 1, + 2: getr's CALL, setr's RET
        call setr
        pop bc
        pop af
        jp SITE_LOCAL_COLOUR_FILL + 3

; ---- isr_w: the IM 2 jump's target (operand of local.irq.install). Interrupts off. The game's routine at the game's
; speed, its time held out of every measured time. R: read at J + 3 (J = R after the JP's fetch at 0xFFF4); the routine
; starts at J (1 M1 from the LD R,A: CALL); back here at the original's R after its RET, read at + 3; the interrupted
; code sees it (5 M1s from the LD R,A: POP HL, POP BC, POP AF, EI, RET).
isr_w:  push af
        ld a,r
        ld (V_IR),a
        ld (V_IR0),a
        push bc
        push hl
        call speed
        push af                 ; the speed in force (stack: a nested interrupt keeps its own)
        nextreg HW_NR_TURBO,3   ; the wrapper's own work at 28 MHz
        push de
        call line
        call clock
        ld (V_ACC),hl
        pop de
        ld hl,V_FR
        inc (hl)
        ld a,(V_UP)
        cp 3                    ; not-address: the wait before this main loop saw the keys up
        jr nz,iw_u
        ld a,(SITE_LOCAL_MAIN_STATE)
        rlca
        jr c,iw_u               ; not in the loop yet
        ld a,0x40               ; not-address: the game's own mark for it (0x8231), which the loop's start took away
        ld (SITE_LOCAL_KEY_SEEN),a
        ld (V_UP),a             ; once
iw_u:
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
        call line
        ld (V_SEG),hl
        pop af
        nextreg HW_NR_TURBO,a
        call speed              ; NextREG 7 selected again
        ld hl,7                 ; not-address: the interrupted address on the stack
        add hl,sp
        ld b,(hl)
        dec hl
        ld c,(hl)
        ld a,b
        cp e_view >> 8
        jr c,iw_g
        cp (hooks_end >> 8) + 1
        jr nc,iw_g
        push hl                 ; a hook was interrupted: it will put R back from its copy, so what the interrupt adds to
        ld hl,sr_l              ; R goes to the copy
        or a
        sbc hl,bc
        jr c,iw_v
        ld a,h
        or a
        jr nz,iw_v
        ld a,l
        cp sr_l - setr
        jr nc,iw_v
        pop hl                  ; inside setr, the copy already in A: setr starts again
        push hl
        ld (hl),setr & 255
        inc hl
        ld (hl),setr >> 8
iw_v:   pop hl
        dec hl                  ; the interrupted A
        ld a,c
        cp gr_s & 255
        jr nz,iw_c
        ld a,b
        cp gr_s >> 8
        jr z,iw_a               ; inside getr: the copy is still in A
iw_c:   ld hl,V_R
iw_a:   ld a,(V_IR0)
        ld b,a
        ld a,(V_IR)             ; exit - entry + 3 (accepting it, the vector's JR, the JP)
        sub b
        add a,3
        add a,(hl)
        xor (hl)
        and 0x7F
        xor (hl)                ; bit 7 kept
neg_ir: ld (hl),a
iw_g:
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

; ---- subroutines ----
; getr: V_R = R. setr: R = V_R - B, bit 7 kept; AF, C lost. The interrupt wrapper knows both (gr_s, sr_l): an interrupt
; in them loses no count.
getr:   ld a,r
gr_s:   ld (V_R),a
        ret
setr:   ld a,(V_R)
        ld c,a
        sub b
        xor c
        and 0x7F
        xor c
sr_l:   ld r,a
        ret
; speed: A = the CPU speed 0-3, NextREG 7 selected. BC lost.
speed:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ret
; fast: the caller's speed latched, then 28 MHz. AF, BC lost.
fast:   call speed
        ld (V_HS),a
        nextreg HW_NR_TURBO,3
        ret
; line: HL = the video line (0 = the first ULA pixel row), read until the MSB holds still. AF, BC lost.
line:   ld bc,HW_PORT_NEXT_REG_SELECT
ln_r:   call ln_h
        ld h,a
        ld a,0x1F               ; not-address: NextREG 0x1F, the line's low byte
        out (c),a
        inc b
        in l,(c)
        dec b
        call ln_h
        cp h
        jr nz,ln_r
        ret
ln_h:   ld a,0x1E               ; not-address: NextREG 0x1E, its bit 8
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        ret
; clock: HL = the main-line clock at line HL (under a frame after the last interrupt's end). AF, DE lost.
clock:  ld de,(V_SEG)
        or a
        sbc hl,de
        jr nc,ck_p
        ld de,NLINES
        add hl,de
ck_p:   ld de,(V_ACC)
        add hl,de
        ret
; now: HL = the main-line clock: lines so far, the interrupt routine's left out (16 bits); read again when an interrupt
; came between (it moves the clock's base and selects another NextREG). No interrupt line is assumed: 248, 256 on HDMI,
; 224 at 60 Hz. AF, BC, DE lost.
now:    ld a,(V_FR)
        push af
        call line
        call clock
        pop bc
        ld a,(V_FR)
        cp b
        jr nz,now
        ret
; open: a measured time starts now. AF, BC, DE, HL lost.
open:   call now
        ld (V_LAST),hl
        ret
; tick: V_CNT less the lines since open / the last tick.
tick:   call now
        ld de,(V_LAST)
        ld (V_LAST),hl
        or a
        sbc hl,de
        ex de,hl
        ld hl,(V_CNT)
        or a
        sbc hl,de
        ld (V_CNT),hl
        ret nc
        ld hl,V_CNT + 2
        dec (hl)
        ret
; wait: until V_CNT lines have passed since open / the last tick.
wait:   ld hl,0
        ld (V_PL),hl
wa_l:   call tick
        ld a,(V_CNT + 2)
        rlca
        ret c
        ld hl,(V_CNT)
        or h
        or l
        ret z
        call poll
        jr nz,wa_l
        ret
; poll: Z after 65,536 calls
poll:   ld hl,(V_PL)
        dec hl
        ld (V_PL),hl
        ld a,h
        or l
        ret
; beam: until the beam is below the view, at line V_LIM at the latest (a step writes its rows top down, three times as
; fast as the beam: it is never overtaken)
beam:   ld hl,0
        ld (V_PL),hl
be_l:   ld a,(V_FR)
        ld e,a
        call line
        ld a,(V_FR)
        cp e
        jr nz,be_l
        ld a,(V_LIM)
        cp 255
        jr z,be_a
        ld a,h
        or a
        jr nz,be_n
        ld a,(V_LIM)
        cp l
        jr c,be_n
be_a:   ld a,h
        or a
        ret nz
        ld a,l
        cp 192
        ret nc
be_n:   call poll
        jr nz,be_l
        ret
; scale: V_CNT >> the latched speed (a caller at 7 MHz had the original at 7 MHz). AF, BC, HL lost.
scale:  ld a,(V_HS)
        or a
        ret z
        ld b,a
sc_l:   ld hl,V_CNT + 2
        srl (hl)
        dec hl
        rr (hl)
        dec hl
        rr (hl)
        djnz sc_l
        ret
; calib: V_CAL = the lines that code with the renderer's own share of memory reads (13 in 56 T; the renderer 0.22 to
; 0.24 a T in every view) takes at 28 MHz where the original's takes CAL_L: memory wait states differ by machine.
calib:  ld hl,0
        ld (V_CNT),hl
        call open
        call ca_h
        call ca_h
        ld de,(V_CNT)
        ld hl,0
        or a
        sbc hl,de               ; HL = the lines, under 512
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        ld l,h
        ld h,0
        ex de,hl
        or a
        sbc hl,de               ; less 3/128: a 48K's renderer takes 2.0 to 2.7 % more than its T count, the ULA's
        ld (V_CAL),hl           ; share of its memory accesses again (its tables lie below 0x8000)
        ret
ca_h:   ld bc,4096              ; not-address: x 56 T = 1,024 lines
        ld hl,e_view
        ld de,0
ca_l:   ld a,(hl)
        ld a,(hl)
        ld a,(hl)
        add hl,de
        dec bc
        ld a,b
        or c
        jp nz,ca_l
        jp tick
hooks_end:

        SAVEBIN "ts_rom.bin",e_view,hooks_end-e_view

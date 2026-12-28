; Shared hook library: a pace window that lasts seconds (card patch.pace-limiter). hlib_pace counts lines in 16 bits and
; holds at most 4,095 of them (13 frames) as a target: this one counts whole frames and a place in the frame, so a hook
; holds a routine of up to 65,535 frames. After the Sentinel's own clock. One window; no debt. Unit tests and negative
; controls: nexclash/hooklib.py. A new file: nothing released includes it.
;
;   CALL hlib_long_open        at the window's start
;   ... the displaced routine at any speed
;   DE = whole frames, HL = the lines left (under a frame) of the original's time at 3.5 MHz, without its interrupt
;   routine (hooklib.long_target), A = the latched incoming speed 0-3, CALL hlib_long_wait
;
; Who counts the frames, one of two:
;   interrupts ON from the open to the end of the wait (default): the engine's interrupt wrapper (interrupts off) CALLs
;     hlib_long_irq first and hlib_long_irq_end last; every interrupt counts a frame, the handler's time is left out.
;     Both: AF, BC, HL lost, DE kept. A stretch with interrupts off long enough to lose one loses the frame.
;   DEFINE HLIB_LONG_TICK (interrupts off, or no wrapper): the code itself CALLs hlib_long_tick less than a frame apart
;     (the routine's own loop, hooked); the wait ticks by itself. A routine that cannot be reached that often cannot be
;     measured with interrupts off. AF, BC, DE, HL lost.
; A wait gives up after 65,536 polls without progress (no line counter, or no interrupt), so it never hangs the game.
;
; The engine defines, before the INCLUDE:
;   HLIB_V_LONG EQU <26 bytes of hook RAM, zero at start>
;       +0 frames, +2 line at the last interrupt (TICK: at the last tick), +4 lines the handler took (TICK: place in
;       the frame), +6 lines a frame (0 = HLIB_LONG_NL), +8 / +10 / +12 the window's start, +16 polls left, +18 / +20
;       the target, +22 progress at the last poll, +24 reads left on the interrupt's own line
;   HLIB_LONG_NL EQU <lines a frame: 312 48K, 311 128K / +3>

; HL = the video line, read until the MSB holds still and the register selection is still ours. AF, BC lost, DE kept.
hlib_long_line:
        ld bc,0x243B
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        in a,(c)                ; the selection reads back: an interrupt routine that changed it
        cp 0x1F
        jr nz,.r
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; DE = lines a frame. AF lost.
hlib_long_nl:
        ld de,(HLIB_V_LONG + 6)
        ld a,d
        or e
        ret nz
        ld de,HLIB_LONG_NL
        ret

; HL = (HL - DE) mod a frame, both lines. AF, DE lost.
hlib_long_sub:
        or a
        sbc hl,de
        ret nc
        call hlib_long_nl
        add hl,de
        ret

        IFDEF HLIB_LONG_TICK
hlib_long_tick:
        call hlib_long_line
        ld de,(HLIB_V_LONG + 2)
        ld (HLIB_V_LONG + 2),hl
        call hlib_long_sub
        ld de,(HLIB_V_LONG + 4)
        add hl,de               ; the place in the frame, under two frames
        call hlib_long_nl
        or a
        sbc hl,de
        jr c,.same
        ld (HLIB_V_LONG + 4),hl
        ld hl,(HLIB_V_LONG)
        inc hl
        ld (HLIB_V_LONG),hl
        ret
.same:  add hl,de
        ld (HLIB_V_LONG + 4),hl
        ret

; now: HL = frames, DE = the place in the frame, BC = the handler's lines (none here)
hlib_long_now:
        call hlib_long_tick
        ld hl,(HLIB_V_LONG)
        ld de,(HLIB_V_LONG + 4)
        ld bc,0
        ret
        ELSE
hlib_long_irq:
        ld hl,(HLIB_V_LONG)
        inc hl
        ld (HLIB_V_LONG),hl
        call hlib_long_line
        ld (HLIB_V_LONG + 2),hl
        ret

hlib_long_irq_end:
        push de
        call hlib_long_line
        ld de,(HLIB_V_LONG + 2)
        call hlib_long_sub
        ld de,(HLIB_V_LONG + 4)
        add hl,de
        ld (HLIB_V_LONG + 4),hl
        pop de
        ret

; now: HL = frames, DE = lines since the last interrupt, BC = the handler's lines so far; read again when an interrupt
; came between, and while the beam is on the line the last one came on (there the next may not be counted yet)
hlib_long_now:
.r:     ld hl,(HLIB_V_LONG)
        push hl
        call hlib_long_line
        ld de,(HLIB_V_LONG + 2)
        or a
        sbc hl,de
        add hl,de               ; HL = the line again
        ld a,h
        cp d
        jr nz,.off
        ld a,l
        cp e
        jr nz,.off
        ld hl,(HLIB_V_LONG + 24)
        dec hl
        ld (HLIB_V_LONG + 24),hl
        ld a,h
        or l
        jr z,.stuck             ; a line counter that stands still
        pop hl
        jr .r
.stuck: ld h,d
        ld l,e
.off:   call hlib_long_sub
        ex de,hl
        ld bc,(HLIB_V_LONG + 4)
        pop hl
        ld a,(HLIB_V_LONG)
        cp l
        jr nz,.r
        ret
        ENDIF

; hlib_long_open: the window starts now. AF, BC, DE, HL lost.
hlib_long_open:
        call hlib_long_now
        ld (HLIB_V_LONG + 8),hl
        ld (HLIB_V_LONG + 10),de
        ld (HLIB_V_LONG + 12),bc
        ret

; hlib_long_wait: DE = frames, HL = lines of the original's time, A = its speed. AF, BC, DE, HL lost.
hlib_long_wait:
        or a
        jr z,.go
        ld b,a
.half:  srl d                   ; the target at the incoming clock: an odd frame goes to the lines
        rr e
        jr nc,.even
        push de
        call hlib_long_nl
        add hl,de
        pop de
.even:  srl h
        rr l
        djnz .half
.go:    ld (HLIB_V_LONG + 18),de
        ld (HLIB_V_LONG + 20),hl
        ld hl,0
        ld (HLIB_V_LONG + 16),hl
.lp:    call hlib_long_now
        push hl
        ex de,hl
        ld de,(HLIB_V_LONG + 10)
        or a
        sbc hl,de               ; the place, less the start's
        push hl
        ld h,b
        ld l,c
        ld bc,(HLIB_V_LONG + 12)
        or a
        sbc hl,bc               ; the handler's lines since the start
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ex de,hl                ; DE = lines, maybe under 0
        pop hl
        ld bc,(HLIB_V_LONG + 8)
        or a
        sbc hl,bc               ; frames since the start
        ex de,hl                ; HL = lines, DE = frames
.borrow:
        bit 7,h
        jr z,.cmp
        push de
        call hlib_long_nl
        add hl,de
        pop de
        dec de
        jr .borrow
.cmp:   bit 7,d
        jr nz,.more
        push hl
        ld hl,(HLIB_V_LONG + 18)
        ex de,hl
        or a
        sbc hl,de               ; frames - target
        pop hl
        jr c,.more
        ret nz
        ld de,(HLIB_V_LONG + 20)
        or a
        sbc hl,de
        ret nc
.more:
        IFDEF HLIB_LONG_TICK
        ld hl,(HLIB_V_LONG + 4)
        ELSE
        ld hl,(HLIB_V_LONG)
        ENDIF
        ld de,(HLIB_V_LONG + 22)
        ld (HLIB_V_LONG + 22),hl
        or a
        sbc hl,de
        jr z,.still
        ld hl,0
        ld (HLIB_V_LONG + 16),hl
        jr .lp
.still: ld hl,(HLIB_V_LONG + 16)
        dec hl
        ld (HLIB_V_LONG + 16),hl
        ld a,h
        or l
        jr nz,.lp
        ret

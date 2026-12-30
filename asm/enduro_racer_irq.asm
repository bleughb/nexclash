; Enduro Racer: around the game's interrupt routine. INCLUDEd by enduro_racer_hooks.asm and enduro_racer_painted.asm.
; ---- the interrupt routine, on its own stack with every register kept: out of a hook's 28 MHz, and its time out of the hook's
h_isr_in:
        ld a,(v_busy)
        or a
        jr nz,.busy
        ld hl,(HLIB_V_PACE + 4)                 ; what these two calls take goes to the debt, which the next show repays;
        ld a,h                                  ; not without end, where nothing is shown for long
        cp 4
        jr nc,.go
        ld de,ISR_COST
        add hl,de
        ld (HLIB_V_PACE + 4),hl
        jr .go
.busy:
        ld bc,0x243B
        in a,(c)
        ld (i_sel),a
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (i_speed),a
        ld a,(v_speed)
        nextreg 0x07,a
        call hlib_pace_hold
.go:    ld a,(v_busy)
        ld (i_busy),a
        ld hl,(SITE_LOCAL_VAR_IRQ_STACK)        ; the instruction this stands in for
        ret
h_isr_out:
        ld a,(i_busy)
        or a
        jr z,.go
        call hlib_pace_resume
        ld a,(i_speed)
        nextreg 0x07,a
        ld bc,0x243B
        ld a,(i_sel)
        out (c),a
.go:    pop hl
        pop iy                                  ; the instructions this stands in for
        pop ix
        jp (hl)

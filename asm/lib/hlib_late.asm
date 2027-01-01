; Shared hook library: the frame interrupt that came while a hook held interrupts off is taken once, at the hook's exit
; (card patch.isr-deferral; after Nether Earth's hooks, asm/nether_earth_hooks.asm neg_late / neg_rep). NEW work only.
; Unit tests and negative control: nexclash/hooklib.py (selftest.py --tools).
;
; The /INT pulse is 32 T at 3.5 MHz. A hook with interrupts off when it comes loses it, and a game that counts its interrupts
; (a clock, a tune, a wait) runs behind (lesson.di-in-a-hook-loses-interrupts). Where the hook cannot keep them on, it notes
; the beam's line when it turns them off and looks again before it turns them on: did the interrupt's line pass in between?
; Then it enters the game's routine exactly as the CPU would at the caller's next instruction, at the caller's speed, with the
; caller's ROM and pages and stack (the return address on top, interrupts off; the routine ends EI / RET).
;
; The engine defines, before the INCLUDE:
;   HLIB_V_LATE     EQU <2 bytes of hook RAM>
;   HLIB_LATE_ISR   (optional) EQU <the routine> for an IM 1 game (0x0038); without it IM 2: the word at I * 256 + 0xFF
;   HLIB_LATE_LINE  (optional) the frame interrupt's line as NR 0x1E / 0x1F count it, 248; HLIB_LATE_LINES the lines, 312
;   HLIB_V_LINES    (optional) DEFINE <2 bytes of hook RAM>: the picture rate is asked at every look (NR 0x05 bit 2; a player can change it in play):
;                   at 60 Hz the interrupt comes at line 224 of 264. Without it a game at 60 Hz loses interrupts. It holds the frame's lines
;
; USE, in a hook whose caller has interrupts on (HLIB_IFF_DI, hlib_iff.asm, says so; off: nothing to take, plain exit):
;         di ...
;         call hlib_late_mark         ; after the DI
;         ...                         ; the work: under one frame of time
;         call hlib_late_due          ; CF: the interrupt's line came
;         jr c,.late
;         <restore speed, pages, registers>
;         ei
;         ret
; .late:  <restore speed, pages, registers: every register as the caller gets it, (SP) = the return address>
;         jp hlib_late_take           ; interrupts still off
;
; One interrupt at most: the work between mark and due must be shorter than a frame. An interrupt that is still being held
; (within the first 32 T of its line) when the hook turns interrupts on is taken a second time: end the window elsewhere
; where that matters. R: the routine's fetches count as in the original (hlib_r.asm: take it after HLIB_R_OUT).
; Any speed. 6 bytes of stack in mark and due, 4 in take. No IX / IY / alternate registers.

    IFNDEF HLIB_LATE_LINE
HLIB_LATE_LINE EQU 248
    ENDIF
    IFNDEF HLIB_LATE_LINES
HLIB_LATE_LINES EQU 312
    ENDIF

; hlib_late_mark: note the lines left to the interrupt. Keeps every register and flag.
hlib_late_mark:
        push af
        push hl
        call hlib_late_left
        ld (HLIB_V_LATE),hl
        pop hl
        pop af
        ret

; hlib_late_due: CF set when the interrupt's line came since the mark (the lines left went up). AF lost, the rest kept.
hlib_late_due:
        push hl
        push de
        call hlib_late_left
        ld de,(HLIB_V_LATE)
        ex de,hl
        or a
        sbc hl,de               ; mark - now: borrow = the interrupt's line passed
        pop de
        pop hl
        ret

; HL = lines from the beam's line to the interrupt's, less one (0 to LINES-1). AF lost, BC and DE kept.
hlib_late_left:
        push bc
        push de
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
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h                   ; the MSB held still over the LSB's read
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ex de,hl
    IFDEF HLIB_V_LINES
        ld a,5
        out (c),a
        inc b
        in a,(c)
        and 4                   ; 60 Hz
        ld hl,HLIB_LATE_LINE - 1
        ld bc,HLIB_LATE_LINES
        jr z,.hz
        ld hl,224 - 1
        ld bc,264
.hz:    ld (HLIB_V_LINES),bc
        sbc hl,de               ; (no carry: AND)
        jr nc,.p
        add hl,bc
    ELSE
        ld hl,HLIB_LATE_LINE - 1
        or a
        sbc hl,de
        jr nc,.p
        ld de,HLIB_LATE_LINES
        add hl,de
    ENDIF
.p:     pop de
        pop bc
        ret

; hlib_late_take: JP here with interrupts off and (SP) = where the hook returns: the game's routine runs as if the interrupt had
; come there. Every register and flag reaches it as they are.
hlib_late_take:
        push hl                 ; its place becomes the routine's address
    IFDEF HLIB_LATE_ISR
        ld hl,HLIB_LATE_ISR
    ELSE
        push af
        ld a,i                  ; IFF once: I is read as the vector page, not for IFF
        ld h,a
        ld l,0xFF
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop af
    ENDIF
        ex (sp),hl
        ret

; Shared hook library: leave R as the original code would (card patch.preserve-r). After Nightshade's
; hooks (pilot runs/nightshade, asm/nightshade_hooks.asm mkT). NEW engines only (Dean's rule).
; Unit tests and negative control: nexclash/hooklib.py (selftest.py --tools).
;
; Games that take random numbers from R (Atic Atac: 9 reads) meet other enemies when a hook changes
; the instruction count. R counts M1 cycles (bits 6:0; bit 7 only changes by LD R,A), so:
;   O = M1s the original runs from the site to the return point (mod 128; hooklib.r_span measures it),
;   E = M1s the hook runs from the site through HLIB_R_IN (the macro itself: 3),
;   N = M1s the hook runs after the LD R,A of HLIB_R_OUT up to the return point (the macro: 1),
;   delta = O - E - N (hooklib.r_delta); HLIB_R_IN, then A = delta, CALL hlib_r_set; for a run-time O
;   (a loop of B steps: Nightshade's colour box) add the variable part with CALL hlib_r_add.
; The verifier compares R (register index 15; hooklib.CMP_R) after every hook; hooklib.r_check says
; how many to add when it differs.
;
; The engine defines, before the INCLUDE:
;   HLIB_V_R  EQU <3 bytes of hook RAM>   +0 R at entry, +1 R to set, +2 A saved at the exit
; One hook level: a hook that can run inside another keeps its own copy (or saves HLIB_V_R).
;
; INTERRUPTS: between HLIB_R_IN and HLIB_R_OUT they must be off, or the game's interrupt routine must be called through
; hlib_r_isr: the pair sets R from what it read at the start, so the fetches of a routine that ran in between are lost
; (lesson.r-fixup-keeps-interrupt-counts). With interrupts on, define before the INCLUDE
;   DEFINE HLIB_R_ISR <the game's interrupt routine: it ends with RET, RETI or EI and one of them>
; HLIB_V_R is then 4 bytes, and the build sends every interrupt that can come between the two to hlib_r_isr (its own 0x0038 or
; vector while the hook page is mapped, or a flag the hooks set). One from elsewhere may go there too: R is right after it as well.
; Without HLIB_R_ISR every byte of this file is as it was.

; HLIB_R_IN: HLIB_V_R+0 = R. Keeps every register and flag; 2 bytes of stack. 3 M1 (push af, ld a,r).
        MACRO HLIB_R_IN
        push af
        ld a,r
        ld (HLIB_V_R),a
        pop af
        ENDM

; HLIB_R_OUT: R = HLIB_V_R+1. Keeps every register and flag; no stack. 1 M1 after the LD R,A.
        MACRO HLIB_R_OUT
        ld (HLIB_V_R + 2),a
        ld a,(HLIB_V_R + 1)
        ld r,a
        ld a,(HLIB_V_R + 2)
        ENDM

        IFNDEF HLIB_R_ISR
; hlib_r_set: A = delta (mod 128) -> HLIB_V_R+1 = bit 7 of the entry R, (entry R + A) in bits 6:0.
; AF lost; BC, DE, HL kept. Runs at any speed (R counts instructions, not time).
hlib_r_set:
        push bc
        ld c,a
        ld a,(HLIB_V_R)
        jr hlib_r_add.c

; hlib_r_add: A = more M1s -> HLIB_V_R+1 advanced by A in bits 6:0, bit 7 kept. AF lost.
hlib_r_add:
        push bc
        ld c,a
        ld a,(HLIB_V_R + 1)
.c:     ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (HLIB_V_R + 1),a
        pop bc
        ret
        ELSE
; The same two, made to start again at their first load (.l) when an interrupt came before their store: C stays the count.
hlib_r_set:
        push bc
        ld c,a
.l:     ld a,(HLIB_V_R)
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
.w:     ld (HLIB_V_R + 1),a
        pop bc
        ret
hlib_r_add:
        push bc
        ld c,a
.l:     ld a,(HLIB_V_R + 1)
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
.w:     ld (HLIB_V_R + 1),a
        pop bc
        ret

; hlib_r_isr: jump here for an interrupt while the hook page is mapped. Calls the game's routine; what the original's R gets from it
; (its fetches and the interrupt's own one) goes into HLIB_V_R +0 and +1 and into R. An interrupt that fell between a load and the
; store that uses it goes back to the load: in hlib_r_set and hlib_r_add, the LD A,R of any HLIB_R_IN, the LD A,(HLIB_V_R + 1) of
; any HLIB_R_OUT (known by their bytes). Keeps what the routine keeps; 12 bytes of stack below the interrupt's address besides
; the routine's own.
hlib_r_isr:
        push af
        ld a,r
        ld (HLIB_V_R + 3),a
        pop af
        call HLIB_R_ISR
        di                      ; the routine's EI: not again in here
        push af
        push bc
        push de
        push hl
        ld a,r
        ld hl,HLIB_V_R + 3
        ld b,(hl)
        sub b
        sub 9                   ; not-address: fetches: LD (nn),A, POP, CALL; DI, four PUSH, LD A,R 2 = 10, less the interrupt's own
        ld e,a                  ; E = what the original's R gets
        sub 4 + 3               ; not-address: fetches: the interrupt's own, PUSH, LD A,R before the reading; POP, EI, RET at the end
        ld c,a
        call .put
        ld c,e
        ld hl,HLIB_V_R
        call .put
        inc hl
        call .put
        ld hl,8                 ; not-address: over HL, DE, BC, AF: the return address
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = where the hook goes on
        ex de,hl
        ld bc,hlib_r_set.l
        call .in
        jr c,.to
        ld bc,hlib_r_add.l
        call .in
        jr c,.to
        ld b,h
        ld c,l
        ld a,(hl)
        cp 0xED                 ; not-address: LD R,A?
        jr z,.out
        cp 0x32                 ; not-address: LD (nn),A?
        jr nz,.ok
        inc hl
        ld a,(hl)
        cp low HLIB_V_R
        jr nz,.ok
        inc hl
        ld a,(hl)
        cp high HLIB_V_R
        jr nz,.ok
        dec bc
        ld a,(bc)
        cp 0x5F                 ; not-address: of an LD A,R?
        jr nz,.ok
        dec bc
        ld a,(bc)
        cp 0xED                 ; not-address: of an LD A,R?
        jr nz,.ok
        ld hl,HLIB_V_R + 3
        ld a,(hl)
        ld c,-2                 ; not-address: it runs a second time
        ld b,a
        call .put
        ex de,hl                ; the address again: it was HL
        ld hl,8                 ; not-address: as above
        add hl,sp
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        dec bc
        dec bc
        jr .to
.out:   inc hl
        ld a,(hl)
        cp 0x4F                 ; not-address: LD R,A
        jr nz,.ok
        dec bc
        dec bc
        dec bc
.to:    ex de,hl                ; HL = the return address's high byte on the stack
        ld (hl),b
        dec hl
        ld (hl),c
.ok:    pop hl
        pop de
        pop bc
        ld a,(HLIB_V_R + 3)
        ld r,a
        pop af
        ei
        ret
.put:   ld a,(hl)               ; (HL) = (HL) + C, bit 7 kept
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
        ld (hl),a
        ret
.in:    push hl                 ; C: HL is behind the load at BC, up to the store
        and a
        sbc hl,bc
        ld a,h
        or a
        ld a,l
        pop hl
        jr nz,.no
        sub 3                   ; not-address: the load's length
        cp hlib_r_set.w - hlib_r_set.l - 2
        ret
.no:    and a
        ret
        ENDIF

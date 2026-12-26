; Fist II: what the shared smooth scrolling (lib/glide.asm) needs from this game, and the library. Included by
; fist_ii_the_legend_continues_hooks.asm. The view scrolls one pixel a frame between the game's own steps of 8 (one step in 7 or 8 frames).
; Interrupts are off nearly always here, so only the Copper can keep the time. Nothing the game reads changes: the column that leaves is
; kept in column 0 or 31, which the game neither shows nor reads. State: page PG_ENG in slot 0 (at a step: CR_PG1 first).
        DEFINE GL_LAYER2
GL_STATE EQU 34                                 ; to 58
GL_CBUF EQU 0x1000                              ; not-address: state page offset
GL_RXL  EQU 0x1800                              ; not-address: state page offset
GL_N    EQU E_N
GL_NSHOW EQU E_NSHOW
GL_PEND EQU E_PEND
GL_NPEND EQU E_NPEND
GL_MARK EQU MARK
GL_BANDT EQU 23
GL_BANDB EQU 183
GL_NMIN EQU 8                                   ; not-address: a glide's frames; 9-11 if the last step took so long
GL_EDGE EQU 9                                   ; one column in hand, and the window's own edge
GL_HERO_MAX EQU 12
GL_HERO_SWING EQU 2
GL_LINE EQU line
GL_AGAIN EQU build.lays
SM_T    EQU 60                                  ; not-address: turns of 26 T the frames after the first cost

; the middle of the body + that of the head
        MACRO GL_HERO_AT
        ld a,(STATE)
        or a
        ret z
        ld a,(STATE + 8)
        or a
        ret z
        ld hl,(STATE + 2)
        ld de,(STATE + 10)
        add hl,de
        call .m
        ld a,(STATE)
        call .m
        scf
        ret
.m:     dec a                                   ; + half the width of picture A
        add a,a
        ld e,a
        ld d,high PICS
        ld a,(de)
        ld b,a
        inc e
        ld a,(de)
        ld d,a
        ld e,b
        inc de
        ld a,(de)
        sra a
        ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
        ret
        ENDM

; HL = a figure in STATE: body, head and his shadow are the player's
        MACRO GL_IS_HERO
        ld a,l
        cp STATE + 32                           ; his shadow
        jr z,gl_whose.p
        cp STATE + 16                           ; body, head
        jr nc,gl_whose.w
        ENDM

        MACRO GL_GOES
        xor a
        ld (E_WHOLE),a
        ENDM

        MACRO GL_SHOWN                          ; the outline's colour goes with the list
        ld a,(E_GPND)
        ld (E_GSHW),a
        ENDM
        MACRO GL_WAITS
        ld a,(E_GND)
        ld (E_GPND),a
        ENDM

        MACRO GL_PAY
        ld b,SM_T
        call book
        ENDM
        MACRO GL_COST
        ld a,(E_N)                              ; what the list cost, as in the released build
        ld b,a
        add a,a
        add a,a
        add a,b
        ld b,a
        call book
        ld a,(E_UPC)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,a
        sub b
        ld b,a
        call book
        ld b,COM_T
        call book
        xor a
        ld (E_UPC),a
        ENDM

; C = 8 (the picture goes left) or -8; the ring's map column gives Layer 2's place
        MACRO GL_STEP_IN
        ld a,(CR_COL)
        dec a
        add a,a
        add a,a
        add a,a
        push af
        push bc
        bit 7,c                                 ; the column that leaves goes to column 0 (the picture goes left) or 31
        jr nz,.r
        GL_KEEP 3,CR_ROWS,1,dec l,inc l
        jr .k
.r:     GL_KEEP 3,CR_ROWS,30,inc l,dec l
.k:     nextreg 0x50,PG_ENG
        pop bc
        pop af
        ENDM
        MACRO GL_STEP_OUT
        nextreg 0x50,CR_PG1
        ENDM

        INCLUDE "lib/glide.asm"

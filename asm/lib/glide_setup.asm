; The macros of glide.asm: include it before the first use, the game's hooks make the list with them too.
        MACRO COP v?                            ; a word of the Copper's list, into the buffer
        ld (ix+0),v?
        inc ix
        ENDM
        MACRO COPA
        ld (ix+0),a
        inc ix
        ENDM

; At the start: black where the ULA is cut, its window (pixels, lines) as the sprites', no scroll
        MACRO GL_SETUP left?, right?, top?, bottom?
        nextreg 0x4A,0
        nextreg 0x1C,4
        nextreg 0x1A,left?
        nextreg 0x1A,right?
        nextreg 0x1A,top?
        nextreg 0x1A,bottom?
        nextreg 0x26,0
        ENDM

; In GL_STEP_IN: the column that leaves the view, col?, goes one column on, out of it, rows? rows from row? on, colours too. The game must neither show nor read them.
; on?: to the column outside (dec l / inc l), back?: the other way. AF, BC, HL lost
        MACRO GL_KEEP row?, rows?, col?, on?, back?
        ld hl,0x4000 + (((row?) & 24) << 8) + (((row?) & 7) << 5) + col?      ; not-address: the ULA's screen
        ld b,rows?
.c:     ld c,8
.l:     ld a,(hl)
        on?
        ld (hl),a
        back?
        inc h
        dec c
        jr nz,.l
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        jr nc,.t
        ld a,h
        add a,8
        ld h,a
.t:     djnz .c
        ld hl,0x5800 + 32 * (row?) + col?         ; not-address: its colours
        ld b,rows?
.a:     ld a,(hl)
        on?
        ld (hl),a
        back?
        add hl,32
        djnz .a
        ENDM

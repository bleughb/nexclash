; The Dizzy games on the TID engine (Fantasy World, Magicland, Prince of the Yolkfolk; 128K releases) - a window over Dizzy
; takes away exactly the bytes it writes, the rest of him stays. Used by nexclash/tid_box.py (which says how it is proved);
; one copy of the code per game, at that game's free place in alt ROM image 1.
;
; The game draws a window as whole bytes stored over the screen, all in characters from the window's corner (b0 = x in 4
; pixel units, b1 = y; a = b0 / 2, odd = b0 & 1, w = bytes a row, n = rows of the inside, T = b1 + 16):
;   rope lines     columns a .. a+3+odd+w,                          rows T-8 .. T-1 and T+n .. T+n+7
;   rope columns   columns a+1 .. a+1+odd and a+2+w .. a+2+w+odd,   rows T-16 .. T+n+15
;   the inside     columns a+2 .. a+1+w,                            rows T .. T+n-1
; Rows are places in the game's row table, through which its plotter draws Dizzy too: in a world drawn upside down (Fantasy
; World) both are mirrored together, so nothing here depends on it.
;
; note  (from the plot head, interrupts off, fast)  keeps the plot's frame, x and y: Dizzy as he stands now.
; box   (the inside clear's entry)  marks in a 32 x 16 bit map which of his pattern bytes (2 pixels each) the window covers;
;       a second window adds to the map (NEXTREG 0x7F bit 1: the map belongs to the standing plot; every plot and erase writes
;       the register whole). Copies of his four patterns without the marked bytes go to the four pattern places no frame uses,
;       and the four sprites show those. The next plot writes the frame's own pattern numbers again. The copies are made from
;       the pattern bank while the game runs, so a painted bank needs nothing else.
; Runs at 28 MHz with interrupts off for about 1.2 ms; it first lets an interrupt pass that would fall into that time.
; State in RAM page 24 (the copy source of the alt ROM image, unused in play), at slot 0. Every register and the speed as they came.

        DEVICE ZXSPECTRUMNEXT

TABLE   EQU 0x391D              ; not-address: alt ROM image: the frame table of the plot hook, 4 x (NR 0x38, NR 0x39) a frame
T_PLOT  EQU 0x386E              ; not-address: alt ROM image: the plot hook
STATEP  EQU 24                  ; RAM page 24
PATP    EQU 22                  ; the pattern bank's two pages (bank 11)
FREEP   EQU 62                  ; the free pattern places: 62 and 63, two halves each (124-127 of the 128)

        MACRO RDNR reg          ; A = the register, BC = 0x243B again
        ld a, reg
        out (c), a
        inc b
        in a, (c)
        dec b
        ENDM

        ; BVAR b0's address (b1 follows), BROWS / BBYTES the clear's row and byte counts, BCONT the clear after its first LD
        MACRO BOXCODE ORGA, BVAR, BROWS, BBYTES, BCONT
        ORG ORGA
start:
note:   push af
        nextreg 0x50, STATEP
        ld (frame - 0x2000), a
        ld a, e
        ld (xpos - 0x2000), a
        ld a, l
        ld (ypos - 0x2000), a
        nextreg 0x50, 0xFF
        pop af
        jp T_PLOT

box:    push hl
        push de
        push bc
        ld a, i                 ; P/V = interrupts on
        jp pe, .on              ; off, or one was taken at the end of that very read: read again (lib/hlib_iff.asm)
        ld a, i
.on:    push af
        ld bc, 0x243B
        jp po, .late            ; off: nothing to let pass
.wait:  RDNR 0x1E               ; the 128K interrupt comes at line 248: from line 224 on wait it out (interrupts stay on;
        rrca                    ; one between the select and the read only ends the wait after it has passed)
        jr c, .late
        RDNR 0x1F
        cp 0xE0
        jr c, .late
        cp 0xF9
        jr c, .wait
.late:  di
        RDNR 0x07
        and 3
        ld d, a
        RDNR 0x7F
        ld e, a
        push de                 ; the speed, the plot's flag
        nextreg 0x07, 3
        RDNR 0x15
        rrca
        jp nc, .done            ; the sprites are off: they stay off
        ld a, e
        and a
        jp z, .hide             ; Dizzy is erased: off
        nextreg 0x50, STATEP
        bit 1, e
        jr nz, .geom            ; the map of an earlier window over this same Dizzy
        ld hl, map - 0x2000
        ld b, 64
.clr:   ld (hl), 0
        inc hl
        djnz .clr

        ; the column masks: bit 15 .. 0 = his 16 pattern bytes left to right; D = the byte's x less the window's (2 pixel units)
.geom:  ld a, (BVAR)
        ld b, a
        and 1
        inc a
        add a, a
        add a, a
        ld e, a                 ; E = 4 (1 + odd): the rope column's width
        ld a, (BBYTES)
        add a, a
        add a, a
        add a, 8
        ld c, a                 ; C = 8 + 4w: the right rope column
        ld a, b
        and 0xFE
        add a, a
        ld b, a
        ld a, (xpos - 0x2000)
        add a, a
        sub b
        ld d, a
        ld b, 16
.col:   ld a, d
        sub 4
        cp e
        jr c, .rope
        ld a, d
        sub c
        cp e
.rope:  ld hl, (mside - 0x2000)
        adc hl, hl
        ld (mside - 0x2000), hl
        ld a, c
        sub 8
        ld l, a
        ld a, d
        sub 8
        cp l
        ld hl, (minner - 0x2000)
        adc hl, hl
        ld (minner - 0x2000), hl
        ld a, c
        add a, e
        add a, 4
        ld l, a
        ld a, d
        cp l
        ld hl, (mline - 0x2000)
        adc hl, hl
        ld (mline - 0x2000), hl
        inc d
        djnz .col
        ld hl, (minner - 0x2000)
        ld a, (mside - 0x2000)
        or l
        ld l, a
        ld a, (mside - 0x2000 + 1)
        or h
        ld h, a
        ld (minner - 0x2000), hl

        ; his 32 rows: D = the row less the window's first (T - 16)
        ld a, (BVAR + 1)
        ld b, a
        ld a, (ypos - 0x2000)
        sub 32
        sub b
        ld d, a
        ld a, (BROWS)
        ld c, a
        ld e, 0
        ld hl, map - 0x2000
        ld b, 32
.row:   ld ix, mside - 0x2000
        ld a, d
edge:   cp 8
        jr c, .mark
        ld ix, mline - 0x2000
        cp 16
        jr c, .mark
        ld ix, minner - 0x2000
        sub 16
        cp c
        jr c, .mark
        sub c
        ld ix, mline - 0x2000
        cp 8
        jr c, .mark
        ld ix, mside - 0x2000
        cp 16
        jr c, .mark
        inc hl
        inc hl
        jr .rowx
.mark:  ld a, (ix + 0)
        or e
        or (ix + 1)
        ld e, a
        ld a, (ix + 0)
        or (hl)
        ld (hl), a
        inc hl
        ld a, (ix + 1)
        or (hl)
        ld (hl), a
        inc hl
.rowx:  inc d
        djnz .row
        ld a, e
        and a
        jp z, .done             ; the window is clear of him

        ld bc, 0x303B
        ld a, FREEP
        out (c), a
        ld de, map - 0x2000 + 1 ; top left, top right, bottom right, bottom left, as the table names them
        ld a, 0
        call quad
        ld de, map - 0x2000
        ld a, 2
        call quad
        ld de, map - 0x2000 + 32
        ld a, 4
        call quad
        ld de, map - 0x2000 + 33
        ld a, 6
        call quad
        nextreg 0x50, STATEP
        xor a
        call entry
        DUP 4, N
        nextreg 0x34, N
        ld a, (hl)
        and 0xC0
        or FREEP + N / 2
        nextreg 0x38, a
        inc hl
        ld a, (hl)
        and 0xBF
        IF N & 1
        or 0x40
        ENDIF
        nextreg 0x39, a
        inc hl
        EDUP
        pop de
        ld a, e
        or 2
        nextreg 0x7F, a
        push de
        jr .done
.hide:  nextreg 0x15, 0
.done:  nextreg 0x50, 0xFF
        pop de
        ld a, d
        nextreg 0x07, a
        pop af
        jp po, .off
        ei
.off:   pop bc
        pop de
        pop hl
        ld a, (BVAR)
        jp BCONT

entry:  ld b, a                 ; HL = the frame's table entry + A (page 24 at slot 0)
        ld a, (frame - 0x2000)
        ld l, a
        ld h, 0
        add hl, hl
        add hl, hl
        add hl, hl
        ld a, b
        ld bc, TABLE
        add hl, bc
        ld c, a
        ld b, 0
        add hl, bc
        ret

quad:   nextreg 0x50, STATEP    ; A = the quadrant's table offset, DE = its first map byte: 16 rows to the pattern port
        call entry
        ld a, (hl)
        ld b, a
        inc hl
        ld l, (hl)              ; bit 6: the second half of the place
        rrca
        rrca
        rrca
        rrca
        rrca
        and 1
        add a, PATP
        ld ixl, a               ; the pattern's page
        ld a, b
        and 0x1F
        ld h, a                 ; its place in the page
        ld a, l
        add a, a
        and 0x80
        ld l, a
        ld bc, 0x105B
.qrow:  nextreg 0x50, STATEP
        ld a, (de)
        inc de
        inc de
        push de
        ld d, a
        ld a, ixl
        nextreg 0x50, a
        DUP 8
        sla d
        sbc a, a
        cpl
        and (hl)
        inc hl
        out (c), a
        EDUP
        pop de
        djnz .qrow
        ret

frame:  db 0
xpos:   db 0
ypos:   db 0
mside:  dw 0
minner: dw 0
mline:  dw 0
map:    ds 64
finish:
        ENDM

        MODULE fwd
        BOXCODE 0x2000, 0xF3CA, 0xF3A4, 0xF3B0, 0xF38A
        ENDMODULE
        SAVEBIN "dizzy_box_fwd.bin", fwd.start, fwd.finish - fwd.start
        MODULE ml
        BOXCODE 0x2000, 0x9B3D, 0x9357, 0x9363, 0x933D
        ENDMODULE
        SAVEBIN "dizzy_box_ml.bin", ml.start, ml.finish - ml.start
        MODULE yolk
        BOXCODE 0x2200, 0x95CC, 0x9099, 0x90A5, 0x907F
        ENDMODULE
        SAVEBIN "dizzy_box_yolk.bin", yolk.start, yolk.finish - yolk.start

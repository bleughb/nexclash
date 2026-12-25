; Shared hook library: 1-bit graphics to sprite patterns through a table (card optimise.pattern-cache). After Sir
; Lancelot's and Antiriad's 1.1 loops. NEW engines, or a rework. Unit tests, speed limits and negative control:
; nexclash/hooklib.py.
;
; Building a pattern pixel by pixel costs 90 to 190 T a pattern byte at 28 MHz. A table of ready pattern bytes sent by
; OUTI costs 20 to 45. Use hlib_pc_upload where the image is fixed (made once, sent when it changes); use this where the
; hook must read the game's own graphics each time.
;
; Two tables, built once per colour pair by the routines below:
;   nibble table: 32 bytes inside one 256-byte page (ALIGN 32): 4 pixels -> 2 bytes of a 4-bit pattern
;   byte table:   1024 bytes, 1024-aligned:                     8 pixels -> 4 bytes of a 4-bit pattern
; The macros: DE = the source byte, C = 0x5B, the pattern slot selected through 0x303B. A, F, H, L lost; B counts down
; 4 (OUTI), so B = 128 on entry ends a 16 x 16 4-bit pattern with Z set. DE kept: INC DE keeps Z too.

        MACRO HLIB_DRAW_NIB table       ; 144 T a source byte (a pattern byte, loop included: 40)
        ld a,(de)
        and 0xF0
        rrca
        rrca
        rrca
        add a,low table
        ld l,a
        ld h,high table
        outi
        outi
        ld a,(de)
        and 15
        add a,a
        add a,low table
        ld l,a
        ld h,high table
        outi
        outi
        ENDM

        MACRO HLIB_DRAW_BYTE table      ; 104 T a source byte (a pattern byte, loop included: 30)
        ld a,(de)
        ld l,a
        ld h,table / 1024               ; HL * 4 = table + 4 * byte
        add hl,hl
        add hl,hl
        outi
        outi
        outi
        outi
        ENDM

; hlib_draw16: HL = 32 source bytes (16 rows of 2), A = the pattern select value for 0x303B (slot, bit 7 = the second
; half) -> one 16 x 16 4-bit pattern. AF, BC, DE, HL lost. Before the INCLUDE: HLIB_DRAW_TAB EQU <the table>, and
; DEFINE HLIB_DRAW_BYTES when it is the byte table.
hlib_draw16:
        ld bc,0x303B
        out (c),a
        ex de,hl
        ld bc,128 * 256 + 0x5B
.l:
    IFDEF HLIB_DRAW_BYTES
        ASSERT (HLIB_DRAW_TAB & 1023) == 0
        HLIB_DRAW_BYTE HLIB_DRAW_TAB
    ELSE
        ASSERT (HLIB_DRAW_TAB & 255) <= 224
        HLIB_DRAW_NIB HLIB_DRAW_TAB
    ENDIF
        inc de                          ; keeps the last OUTI's Z
        jp nz,.l
        ret

; hlib_draw_table: HL = the table, D = the colour index of a set pixel, E = of a clear one (the transparent index for a
; figure, NextReg 0x4B's low 4 bits). AF, BC, HL lost, DE kept. Set-up code, or when the colours change.
hlib_draw_table:
    IFDEF HLIB_DRAW_BYTES
        ld b,0
.e:     ld a,b
        push bc
        ld b,4
    ELSE
        ld b,0
.e:     ld a,b
        push bc
        swapnib
        ld b,2
    ENDIF
        ld c,a
.p:     ld a,e                          ; the left pixel in the high half
        rl c
        jr nc,.h
        ld a,d
.h:     swapnib
        and 0xF0
        push bc
        ld b,a
        ld a,e
        rl c
        jr nc,.o
        ld a,d
.o:     and 15
        or b
        pop bc
        rl c
        ld (hl),a
        inc hl
        djnz .p
        pop bc
        inc b
    IFDEF HLIB_DRAW_BYTES
        jr nz,.e
    ELSE
        bit 4,b
        jr z,.e
    ENDIF
        ret

; hlib_slot_free: HL = the owner table, E = the mark of a free slot, BC = its length -> Z set and HL = the first free
; slot's entry, or NZ (none). 21 T an entry against about 40 for a counted loop. Pass the highest slot used + 1 as BC,
; not 128: most games use a few of them. AF, BC lost.
hlib_slot_free:
        ld a,e
        cpir
        ret nz
        dec hl
        cp a
        ret

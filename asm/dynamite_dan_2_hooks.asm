; Dynamite Dan II (Mirrorsoft, 1986, 48K) - Dan as overlay hardware sprites (games/dynamite_dan_2.md).
; Dan's plot (inline in 30957) writes his 3 x 4 cell block as background XOR graphic (31857), ORs it into bright cells
; (31906, the pixel collision test) and leaves him out of cells whose ink is black on a coloured paper (31848: pipes and
; pillars stand in front of him) and below the clip row (23550). Cells of attribute 0 get 69 (31835); any other ink
; shows him in that cell's colour: the clash. The ULA is left exactly as the original draws it (the game reads his
; pixels and attributes back); sprites cover his ink pixels in bright cyan, cell by cell as the game shows him.
; Interrupts are off in play (DI; only the ROM BEEPER's EI / RET window takes one, never inside a hook).
;
; Sites (original bytes checked by nexclash/dynamite_dan_2.py):
;   31796 (0x7C34) 01 A0 66  LD BC,26272   plot entry: HL = H row, L column, DE = graphic (3 x 32 bytes)  -> JP e_dan
;   31883 (0x7C8B) C3 5B 7D  JP 32091      plot exit: the ring of 69 cells cleared (32091-32132)        -> JP e_ring
;   27904 (0x6D00) 21 D9 5B  LD HL,23513   room set-up (the play area redrawn)                          -> JP e_room
;   32232 (0x7DE8) 11 A0 66  LD DE,26272   Dan's background put back (bomb blast, airship)               -> JP e_bg
;   27798 (0x6C96) 21 00 00  LD HL,0       game over / quit: the fade to the title (7 passes)           -> JP e_rst
; Sprites: two sets of four 4-bit 16 x 16 sprites (set s = sprites 4s..4s+3, pattern slots 2s, 2s+1): TL, TR (column 2
; and 8 clear pixels), BL, BR. e_dan uploads the new image into the set not shown and shows it; e_ring hides the old
; set after the ULA plot, so old and new are covered from the plot's entry to its exit (patch.display-atomic-switch).
; Code in alt ROM image 1 at 0x386E (patch.whole-altrom-image); tables, the masked image and two variables in the
; stub bank's upper page (21), mapped at 0x0000 only inside e_dan and e_ring.
; Pace: e_dan converts at 28 MHz; e_ring runs the ring at 28 MHz (it repays e_dan's time) and pads the rest (PAD).
; R as the original's at every exit (card patch.preserve-r; the game takes random numbers from R at 29473).
; Every hook leaves the caller's speed (card patch.restore-speed).

        DEVICE ZXSPECTRUMNEXT

HPAGE   EQU 21          ; stub bank 10, upper page: the hook page (z80tonex hook_page_data)
T0      EQU 0x0000      ; T0..T3: source byte -> 4-bit pattern bytes 0..3 (built by the engine)
MIMG    EQU 0x0400      ; the masked image: 3 columns x 32 bytes
CUR     EQU 0x0480      ; the set shown last (0 / 1)
SPD2    EQU 0x0481      ; e_ring's latched speed
POS     EQU 0x0482      ; 2 bytes: L column, H row
SRC     EQU 0x0484      ; 2 bytes
DST     EQU 0x0486      ; 2 bytes
CC      EQU 0x0488      ; column 0..2
RR      EQU 0x0489      ; cell row 0..3
CLIP    EQU 23550       ; the game's last drawn row
DAN_POS EQU 23529       ; L column, H row
RING    EQU 27170       ; the game's "attribute = D -> 0" cell routine

        IFNDEF PAD
PAD     EQU 0           ; e_ring's pad: PAD x DJNZ at 28 MHz
        ENDIF
; Enhanced colours (DEFINE ENHANCED, asm/dynamite_dan_2_enhanced.asm): the same entry points; the hook page adds
NS      EQU 0x048A      ; the number of composed states (the build's)
OLD7    EQU 0x048B      ; MMU slot 7 at entry
PLN     EQU 0x048C      ; 2 bytes: the window's pen plane (at 0xE000)
HT      EQU 0x0800      ; window sums: HT + 32 (9 c + k) + 2 s = s1, s2 of state s, copy c, row offset k (0-8)
PT      EQU 0x0D00      ; planes: PT + 16 s + 4 c = page, address (lo, hi) at 0xE000
; R: read at entry, set to entry + D before the exit (bits 6:0; measured on the verifier, hooklib.r_check)
D_SITE  EQU 0x7F & -6   ; e_dan, e_room, e_bg, e_rst: entry read after JP + PUSH AF + LD A,R; POP AF, the displaced
                        ; instruction and JP after LD R,A
; e_ring reads R after the ring: M1s of its prologue up to the ring (P) and from the ring's end through LD A,R (Q);
; R = read - 1 - P - Q, then POP AF and RET as the original's RET (hooklib.r_check confirms on the verifier)
        IF PAD
RING_P  EQU 48 + 1 + PAD
        ELSE
RING_P  EQU 48
        ENDIF
RING_Q  EQU 10
D_RING  EQU 0x7F & -(1 + RING_P + RING_Q)
        INCLUDE "lib/hlib_speed.asm"

; RSET delta: A = R read -> R = A + delta in bits 6:0, bit 7 kept. A and flags lost.
        MACRO RSET delta
        push bc
        ld b,a
        add a,delta
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        pop bc
        ld r,a
        ENDM

; EMIT: A = 8 source pixels -> 4 pattern bytes (two pixels each, 1 = ink) through the tables. HL lost.
        MACRO EMIT
        ld l,a
        ld h,T0 >> 8
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        ENDM

        ORG 0x386E
; ---- 31796: Dan's plot entry ------------------------------------------------------------------------------
e_dan:  push af
        ld a,r
        push af                 ; R at entry
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP        ; the caller's speed on the stack, 28 MHz
        nextreg 0x50,HPAGE
        ld (POS),hl
        ld (SRC),de
        ld hl,MIMG
        ld (DST),hl
        ld a,(CUR)
        xor 1
        ld (CUR),a              ; the set this plot shows
; the masked image: each cell's 8 bytes, or 0 where the game leaves Dan out
        xor a
        ld (CC),a
dn_col:   xor a
        ld (RR),a
dn_row:   ld a,(POS+1)
        ld hl,RR
        add a,(hl)
        ld b,a                  ; the cell's row (mod 256, as the plot's INC H)
        ld a,(CLIP)
        cp b
        jr c,dn_hid               ; below the clip row: not drawn
        ld a,b
        rrca
        rrca
        rrca
        ld l,a
        and 0x03
        or 0x58
        ld h,a
        ld a,l
        and 0xE0
        ld l,a
        ld a,(POS)
        ld c,a
        ld a,(CC)
        add a,c
        add a,l
        ld l,a                  ; HL = the cell's attribute
        ld a,(hl)
        or a
        jr z,dn_vis               ; 0: the plot paints 69
        and 0x47
neg_vis:
        jr z,dn_hid               ; black ink, no BRIGHT: Dan behind the cell
dn_vis:   ld hl,(SRC)
        ld de,(DST)
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ld (SRC),hl
        ld (DST),de
        jr dn_next
dn_hid:   ld hl,(SRC)
        ld de,8
        add hl,de
        ld (SRC),hl
        ld hl,(DST)
        xor a
        ld b,8
dn_z:     ld (hl),a
        inc l
        djnz dn_z
        ld (DST),hl
dn_next:  ld hl,RR
        inc (hl)
        ld a,(hl)
        cp 4
        jr nz,dn_row
        ld hl,CC
        inc (hl)
        ld a,(hl)
        cp 3
        jr nz,dn_col
; the patterns: set s -> slots 2s (TL, TR) and 2s + 1 (BL, BR), each 16 rows of 8 bytes
        ld a,(CUR)
        add a,a
        ld bc,0x303B
        out (c),a
        IFDEF ENHANCED
        jp ex_pat               ; the painted pose, or back to dn_emit (same length as LD DE,MIMG)
        ELSE
        ld de,MIMG
        ENDIF
dn_emit:
        call two                ; TL: columns 0, 1, rows 0-15
        ld e,(MIMG+64) & 255
        call one                ; TR: column 2, rows 0-15
        ld e,(MIMG+16) & 255
        call two                ; BL: rows 16-31
        ld e,(MIMG+80) & 255
        call one                ; BR
dn_attr:
; the attributes: X = 8 L + 32, Y = 8 H + 32 (9 bits each; a row of 255 is one cell above the screen)
        ld a,(CUR)
        add a,a
        add a,a
        ld bc,0x303B
        out (c),a               ; sprite 4s: the attribute index
        ld a,(POS)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,32
        add hl,de
        ex de,hl                ; DE = X
        ld a,(POS+1)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
neg_y:  ld bc,32
        add hl,bc
        ld a,h
        and 1
        ld h,a                  ; HL = Y
        ld a,(CUR)
        add a,a                 ; slot 2s
        ld c,a
        ld b,0                  ; N6 of TL
        call attr
        ld b,0x40               ; TR: X + 16, the slot's second half
        push de
        push hl
        ld hl,16
        add hl,de
        ex de,hl
        pop hl
        call attr
        pop de
        inc c                   ; BL: slot 2s + 1, Y + 16
        ld b,0
        push hl
        ld a,16
        add a,l
        ld l,a
        ld a,0
        adc a,h
        and 1
        ld h,a
        call attr
        ld b,0x40               ; BR
        ld a,16
        add a,e
        ld e,a
        ld a,0
        adc a,d
        ld d,a
        call attr
        pop hl
neg_page:
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af                  ; A = R at entry
        RSET D_SITE
        pop af
        ld bc,26272
        jp 31799

; DE -> 16 rows of two cells (columns E's and E's + 32)
two:    ld b,16
.r:     ld a,(de)
        EMIT
        set 5,e
        ld a,(de)
        EMIT
        res 5,e
        inc e
        djnz .r
        ret
; DE -> 16 rows of one cell and 8 clear pixels
one:    ld b,16
.r:     ld a,(de)
        EMIT
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        inc e
        djnz .r
        ret
; one sprite's 5 attribute bytes: DE = X, HL = Y, C = pattern slot, B = N6 (0 / 0x40); palette 0, 4-bit
attr:   ld a,e
        out (0x57),a
        ld a,l
        out (0x57),a
        ld a,d
        and 1
        out (0x57),a
        ld a,c
        or 0xC0
        out (0x57),a
        ld a,h
        or b
        or 0x80
        out (0x57),a
        ret

; ---- 31883: the plot's exit; the old set off, then the ring at 28 MHz ----------------------------------------
e_ring: push af
        push bc
        nextreg 0x50,HPAGE
        HLIB_SPEED_IN_ABC SPD2
        ld a,(CUR)
        xor 1
        add a,a
        add a,a
        ld b,4
rg_h:     nextreg 0x34,a
neg_old:
        nextreg 0x38,0
        inc a
        djnz rg_h
        IF PAD
        ld b,PAD
.p:     djnz .p
        ENDIF
        nextreg 0x50,0xFF
        pop bc
        pop af
        ld hl,(DAN_POS)         ; 32091-32130, as the original
        ld d,69
        dec h
        ld b,3
.r1:    call RING
        inc l
        djnz .r1
        inc h
        ld b,4
.r2:    call RING
        inc h
        djnz .r2
        dec l
        ld b,3
.r3:    call RING
        dec l
        djnz .r3
        dec h
        ld b,4
.r4:    call RING
        dec h
        djnz .r4
        push af
        nextreg 0x50,HPAGE
        ld a,(SPD2)
        nextreg 0x50,0xFF
neg_spd:
        nextreg 0x07,a          ; the caller's speed back
        ld a,r
        RSET D_RING
        pop af
        ret                     ; as 32132

; ---- room set-up, background put back, game over: every Dan sprite off ----------------------------------------
e_room: push af
        ld a,r
        push af
neg_room:
        call hideall
        pop af
        RSET D_SITE
        pop af
        ld hl,23513
        jp 27907
e_bg:   push af
        ld a,r
        push af
neg_bg: call hideall
        pop af
        RSET D_SITE
        pop af
        ld de,26272
        jp 32235
e_rst:  push af
        ld a,r
        push af
neg_rst:
        call hideall
        pop af
        RSET D_SITE
        pop af
        ld hl,0
        jp 27801

hideall:
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 8
        jr nz,.h
        ret

        IFDEF ENHANCED
; ---- Enhanced colours: Dan's painted pose (games/dynamite_dan_2.md "Version 1.1") ---------------------------------
; The window (the 96 bytes the plot drew from, in copy c of the composed buffer 0x6500, row offset k) is found by its
; Fletcher sum among the composer's states for that c and k. Found: each nonzero byte of the masked image takes its
; four pattern bytes from the pose's pen plane (mapped at 0xE000 for the upload, MMU slot 7 put back after); a byte
; the plot left out stays clear. Not found: the 1.0 upload (bright cyan).
ex_pat: push ix
        ld hl,(SRC)
        ld de,-96
        add hl,de               ; HL = the window
        push hl
        ld bc,0                 ; C = s1, B = s2 (mod 256)
        ld e,12
.h:     REPT 8
        ld a,(hl)
        add a,c
        ld c,a
        add a,b
        ld b,a
        inc hl
        ENDR
        dec e
        jr nz,.h
        pop hl
        push bc
        ld de,0x10000-0x6500
        add hl,de
        jp nc,ex_miss1          ; below the buffer
        ld de,104
        ld ixl,0
.c:     and a
        sbc hl,de
        jr c,.k
        inc ixl
        ld a,ixl
        cp 4
        jr c,.c
        jp ex_miss1             ; past the fourth copy
.k:     add hl,de               ; HL = k, IXL = c
        ld a,h
        or a
        jp nz,ex_miss1
        ld a,l
        cp 9
        jp nc,ex_miss1          ; the window would reach the next copy
        ld ixh,a                ; k
        ld a,ixl
        add a,a
        add a,a
        add a,a
        add a,ixl
        add a,ixh
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,HT
        add hl,de               ; HL = HT + 32 (9 c + k)
        pop bc
        ld a,(NS)
        ld e,a
        ld d,0
.s:     ld a,(hl)
        inc l
        cp c
        jr nz,.n
        ld a,(hl)
        cp b
        jr z,.f
.n:     inc l
        inc d
        dec e
        jr nz,.s
        jp ex_miss
.f:     ld a,d
        add a,a
        add a,a
        add a,ixl
        add a,a
        add a,a
        ld l,a
        ld h,PT >> 8            ; HL = PT + 16 s + 4 c
        ld e,(hl)               ; the plane's page
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,ixh
        add a,a
        add a,a
        add hl,a                ; + 4 k
        ld (PLN),hl
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (OLD7),a
        ld a,e
neg_pl: nextreg 0x57,a
        exx
        push bc
        push de
        push hl
        exx
        ld de,MIMG
        ld hl,(PLN)
        call etwo               ; TL
        ld e,(MIMG+64) & 255
        ld hl,(PLN)
        inc h
        call eone               ; TR
        ld e,(MIMG+16) & 255
        ld hl,(PLN)
        ld a,64
        add hl,a
        call etwo               ; BL
        ld e,(MIMG+80) & 255
        ld hl,(PLN)
        inc h
        ld a,64
        add hl,a
        call eone               ; BR
        exx
        pop hl
        pop de
        pop bc
        exx
        ld a,(OLD7)
neg_mmu:
        nextreg 0x57,a
        pop ix
        jp dn_attr
ex_miss1:
        pop bc
ex_miss:
        pop ix
        ld de,MIMG
        jp dn_emit

; 16 rows of masked-image columns E and E + 32; HL = column E's pens (4 bytes a source byte, the next column + 128)
etwo:   push hl
        push de
        exx
        pop de
        ld a,e
        add a,32
        ld e,a
        pop hl
        ld a,128
        add hl,a
        ld c,0x5B
        exx
        ld c,0x5B
        ld ixl,16
.r:     ld a,(de)
        or a
        jr z,.z0
        outi
        outi
        outi
        outi
        jr .c1
.z0:    out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ld a,4
        add hl,a
.c1:    inc e
        exx
        ld a,(de)
        or a
        jr z,.z1
        outi
        outi
        outi
        outi
        jr .c2
.z1:    out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ld a,4
        add hl,a
.c2:    inc e
        exx
        dec ixl
        jr nz,.r
        ret
; 16 rows of column E and 8 clear pixels; HL = its pens
eone:   ld c,0x5B
        ld ixl,16
.r:     ld a,(de)
        or a
        jr z,.z
        outi
        outi
        outi
        outi
        xor a
        jr .n
.z:     out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ld a,4
        add hl,a
        xor a
.n:     out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        inc e
        dec ixl
        jr nz,.r
        ret
        ENDIF
rom_end:
        ASSERT rom_end <= 0x3D00


; ---- start-up, called once by the stub (bank 10, 0xD000) ------------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1
        IFDEF ENHANCED
pal:    REPT 15                 ; pens 1-15 (1 = bright cyan, then the painting's colours): the build's values
        nextreg 0x41,0
        ENDR
        ELSE
        nextreg 0x41,0x1F       ; index 1 = bright cyan (the owner's colour for Dan)
        ENDIF
        nextreg 0x4B,0          ; 4-bit pixel 0 = transparent
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, over the ULA, not over the border
        ret
setup_end:

        IFNDEF ENHANCED
        SAVEBIN "dd2_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dd2_setup.bin",0xD000,setup_end-0xD000
        ENDIF

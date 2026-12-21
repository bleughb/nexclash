; Hudson Hawk (Ocean 1991, 128K) - the plot core's figures (Hawk, guards, dogs, items) as hardware sprites over the
; game's own double-buffered screen. Engine nexclash/hudson_hawk.py, facts games/hudson_hawk.md, sites
; docs/sites/hudson_hawk.json (every game address below is a SITE_* name).
;
; Each pass the game flips the shown screen (7FFD bit 3), copies the clean play-area buffer into the screen not on
; show and masks every figure into it with one plot core: the core pre-shifts the figure into a (mask, graphic) pair
; buffer, pages bank 7 and stores (screen AND mask) OR graphic, or the same mirrored through a byte-reverse table.
;   e_plot   (core, after the pair buffer is built): the pair buffer becomes 16 x 16 4-bit patterns in the half of
;            the sprites no one sees, each sprite placed at the figure's screen place but not shown; pixel 1 = ink
;            (graphic bit), 2 + paper = solid inside the mask, 0 = outside (transparent); the palette offset is ink +
;            8 * bright of the hidden screen's cell at the figure's middle; the mirror path sets X mirror.
;   e_commit (the screen flip): the sprites made since the last flip are shown, the half shown before is hidden.
; The two screen stores become LD A,(DE) (same length, same 7 T, a read of the same byte; A is reloaded before use).
; No state page: the hooks keep 16 bytes in game RAM no code touches (local.hook.state) and talk to the sprite
; hardware through ports, so interrupts stay on (the game's IM 2 handler pages 7FFD, which maps the ROM over slots
; 0 and 1: the hooks live in alt ROM image 1 and never map a RAM page there). Hooks run at 28 MHz and give the
; caller's speed back; R is handed back as the original leaves it (the game reads R at 0xA1D0).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STV       EQU SITE_LOCAL_HOOK_STATE             ; 16 bytes of hook RAM (zero at start, written by the build)
HLIB_V_R  EQU STV + 0                           ; 3 bytes: R at entry, R to set, A saved
V_N       EQU STV + 3                           ; sprites made since the last flip
V_HALF    EQU STV + 4                           ; first sprite / pattern number of the half no one sees (0 or 64)
V_OLD     EQU STV + 5                           ; sprites the last flip showed (in the other half)
V_BAD     EQU STV + 6                           ; tiles dropped (no room in the half; the verifier fails on it)
V_A2      EQU STV + 7                           ; this figure's sprite attribute 2 (palette offset, X mirror)
V_PAP     EQU STV + 8                           ; this figure's solid pixel value (2 + paper)
V_W       EQU STV + 9                           ; pair bytes a row (width + 1)
V_X       EQU STV + 10                          ; the figure's byte column (E / 8)
V_TX      EQU STV + 11                          ; tile column
V_TY      EQU STV + 12                          ; tile row
V_MIR     EQU STV + 13                          ; 1 = mirror path
V_Y       EQU STV + 14                          ; the figure's top row (signed, play-area rows 0-127)
V_C       EQU STV + 15                          ; rows
HALF      EQU 64                                ; not-address: sprites a half
DELTA_P   EQU 122                               ; not-address: R correction e_plot (O 2, E 4, N 4)
DELTA_C   EQU 122                               ; not-address: R correction e_commit (O 1, E 4, N 3)
DELTA_H   EQU 123                               ; not-address: R correction e_hide (O 2, E 4, N 3)

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- plot core, pair buffer built and bank 7 paged: make the figure's sprites (not shown yet) -------------------------
; Stack at entry: the core's AF (carry = mirror), DE (D = top row, signed; E = x pixel), the caller's return.
e_plot: HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP                        ; stack: speed, HL, DE, BC, AF, core AF, core DE
        ld hl,10
        add hl,sp
        ld a,(hl)                               ; the core's F
        and 1
        ld (V_MIR),a
        inc hl
        inc hl
        ld a,(hl)                               ; E: x pixel
        rrca
        rrca
        rrca
        and 31
        ld (V_X),a
        inc hl
        ld a,(hl)                               ; D: top row
        ld (V_Y),a
        ld a,(SITE_LOCAL_PLOT_PAIRS)
        inc a
        ld (V_W),a                              ; pairs a row
        ld a,(SITE_LOCAL_PLOT_PAIRS + 1)
        ld (V_C),a
        call fcol
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    ld a,(V_N)
        cp HALF
        jr c,.room
        ld hl,V_BAD
        inc (hl)
        jr .next
.room:  call tile
.next:  ld a,(V_W)
        inc a
        srl a                                   ; tiles across = (pairs + 1) / 2
        ld b,a
        ld a,(V_TX)
        inc a
        ld (V_TX),a
        cp b
        jr c,.tx
        ld a,(V_C)
        add a,15
        rra                                     ; carry from the ADD: rows up to 255
        srl a
        srl a
        srl a                                   ; tiles down = (rows + 15) / 16
        ld b,a
        ld a,(V_TY)
        inc a
        ld (V_TY),a
        cp b
        jr c,.ty
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_P
        call hlib_r_set
        pop af
        HLIB_R_OUT
        pop af                                  ; the displaced POP AF / LD HL,pairs
        ld hl,SITE_LOCAL_PLOT_PAIRS
        jp SITE_LOCAL_PLOT_READY + 4

; fcol: V_A2 = (ink + 8 * bright) << 4 (+ X mirror), V_PAP = 2 + paper, from the hidden screen's cell at the figure's
; middle: row (top + rows / 2) clamped to 0-127, column (x / 8 +- pairs / 2) clamped to 4-27. AF, BC, DE, HL lost.
fcol:   ld a,(V_C)
        srl a
        ld b,a
        ld a,(V_Y)
        ld c,a
        add a,b                                 ; signed top + rows / 2 (rows / 2 < 128)
        jp pe,.ov                               ; overflow: below row 127
        bit 7,a
        jr z,.row
        xor a                                   ; above the play area: row 0
        jr .row
.ov:    ld a,127
.row:   and 0x78                                ; cell row * 8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl                               ; cell row * 32
        ld a,(V_W)
        srl a
        ld b,a
        ld a,(V_MIR)
        or a
        ld a,(V_X)
        jr z,.r
        sub b
        jr nc,.c
        xor a
        jr .c
.r:     add a,b
.c:     cp 4
        jr nc,.c1
        ld a,4
.c1:    cp 28
        jr c,.c2
        ld a,27
.c2:    add a,l
        ld l,a
        ld a,(SITE_LOCAL_SCREEN_SHOWN)
        and 1
        ld a,HW_ATTR >> 8
        jr nz,.b5
        or 0x80                                 ; not-address: bank 7's screen at 0xC000 (paged by the core)
.b5:    add a,h
        ld h,a
        ld a,(hl)                               ; the cell's attribute
        ld c,a
        and 0x47                                ; bright, ink
        bit 6,a
        jr z,.nb
        xor 0x48                                ; bright -> + 8
.nb:    add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_MIR)
        or a
        ld a,b
        jr z,.nm
        or 8                                    ; X mirror
.nm:    ld (V_A2),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        add a,2
        ld (V_PAP),a
        ret

; tile: one 16 x 16 4-bit pattern from pairs (2 * V_TX, +1) of rows 16 * V_TY .. +15, into pattern / sprite V_HALF +
; V_N, its attributes set with the sprite not shown. AF, BC, DE, HL lost.
tile:   ld a,(V_HALF)
        ld b,a
        ld a,(V_N)
        add a,b
        ld hl,V_N
        inc (hl)
        srl a
        jr nc,.p0
        or 0x80                                 ; odd: the 4-bit pattern's upper 128 bytes of the slot
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_PAP)
        ld c,a
        swapnib
        or c
        ld c,a                                  ; C = the solid value in both nibbles
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a                                  ; D = the tile's first figure row
        ld a,(V_C)
        sub d
        cp 17
        jr c,.rv
        ld a,16
.rv:    ld b,a                                  ; B = rows of the figure in this tile (1-16)
        push bc
        ld a,(V_W)
        ld e,a
        mul d,e                                 ; DE = first row * pairs a row
        ld a,(V_TX)
        add a,a
        add de,a
        ex de,hl
        add hl,hl
        ld de,SITE_LOCAL_PLOT_PAIRS + 2
        add hl,de                               ; HL = the tile's first pair
        ld a,(V_TX)
        add a,a
        ld e,a
        ld a,(V_W)
        sub e
        cp 2
        jr c,.one                               ; one pair left in the row: the right half transparent
.two:   push hl
        call emit
        call emit
        pop hl
        ld a,(V_W)
        add a,a
        add hl,a                                ; next row of pairs
        djnz .two
        jr .rows
.one:   push hl
        call emit
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        pop hl
        ld a,(V_W)
        add a,a
        add hl,a
        djnz .one
.rows:  pop bc
        ld a,16
        sub b
        jr z,.done
        ld b,a                                  ; rows past the figure: transparent
        xor a
.blank: out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        djnz .blank
.done:
        ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        dec a
        add a,e
        nextreg 0x34,a                          ; the sprite whose attributes follow
        ; x = column * 8 + 32: column = x + 2 * tile column (normal), x - 1 - 2 * tile column (mirror)
        ld a,(V_TX)
        add a,a
        ld b,a
        ld a,(V_MIR)
        or a
        ld a,(V_X)
        jr z,.an
        sub b
        dec a
        jr .ax
.an:    add a,b
.ax:    ld l,a
        rla
        sbc a,a
        ld h,a                                  ; HL = signed column
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld b,a
        ld a,(V_A2)
        or b
        ld d,a                                  ; attribute 2 waits for Y
        ; y = top + 16 * tile row + 32 (signed top)
        ld a,(V_Y)
        ld l,a
        rla
        sbc a,a
        ld h,a
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        ld c,a
        ld b,0
        add hl,bc
        ld a,l
        nextreg 0x36,a
        ld a,d
        nextreg 0x37,a
        ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        dec a
        add a,e                                 ; sprite / pattern number again
        ld e,a
        srl a
        or 0x40                                 ; 5-byte form, not shown
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca                                    ; N6 in bit 6
        or 0x80                                 ; 4-bit pattern
        ld e,a
        ld a,h
        and 1
        or e
        nextreg 0x39,a
        ret

; emit: the pair at HL (AND mask, graphic) -> four pattern bytes (8 pixels) through the nibble tables; HL += 2.
; C = solid value in both nibbles. AF, DE lost.
emit:   ld a,(hl)                               ; mask: upper nibble
        and 0xF0
        ld e,a
        inc hl
        ld a,(hl)                               ; graphic: upper nibble
        swapnib
        and 0x0F
        or e
        ld e,a
        call .two
        ld a,(hl)                               ; graphic: lower nibble
        and 0x0F
        ld e,a
        dec hl
        ld a,(hl)                               ; mask: lower nibble
        swapnib
        and 0xF0
        or e
        ld e,a
        inc hl
        inc hl
.two:   ld d,t_sol0 >> 8
        ld a,(de)                               ; solid pixels of the first two
        and c
        inc d
        ex de,hl
        or (hl)                                 ; ink pixels
        ex de,hl
        out (0x5B),a
        inc d
        ld a,(de)
        and c
        inc d
        ex de,hl
        or (hl)
        ex de,hl
        out (0x5B),a
        ret

; ---- the screen flip: show this pass's sprites, hide the last pass's --------------------------------------------------
e_commit:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        or a
        jr z,.nn
        ld b,a
.sh:    ld a,e
        nextreg 0x34,a
        srl a
        or 0xC0                                 ; shown, 5-byte form
        nextreg 0x38,a
        inc e
        djnz .sh
.nn:    ld a,(V_HALF)
        xor HALF
        ld e,a                                  ; the half shown so far
        ld a,(V_OLD)
        or a
        jr z,.no
        ld b,a
.hd:    ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz .hd
.no:    ld a,(V_N)
        ld (V_OLD),a
        xor a
        ld (V_N),a
        ld a,(V_HALF)
        xor HALF
        ld (V_HALF),a
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_C
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ld a,(SITE_LOCAL_SCREEN_SHOWN)          ; the displaced LD A,(shown)
        jp SITE_LOCAL_FLIP_ENTRY + 3
; nibble tables, index = mask nibble * 16 + graphic nibble: two pattern bytes (4 pixels) a nibble pair;
; ink = 1 where the graphic bit is set, solid = 0xF where inside the mask (mask bit 0) and no graphic bit.
        ALIGN 256
t_sol0:
        DB 0xFF,0xFF,0xFF,0xFF,0xF0,0xF0,0xF0,0xF0,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0xFF,0xFF,0xFF,0xFF,0xF0,0xF0,0xF0,0xF0,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0xFF,0xFF,0xFF,0xFF,0xF0,0xF0,0xF0,0xF0,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0xFF,0xFF,0xFF,0xFF,0xF0,0xF0,0xF0,0xF0,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0xF0,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00,0x0F,0x0F,0x0F,0x0F,0x00,0x00,0x00,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
t_ink0:
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
        DB 0x00,0x00,0x00,0x00,0x01,0x01,0x01,0x01,0x10,0x10,0x10,0x10,0x11,0x11,0x11,0x11
t_sol1:
        DB 0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00
        DB 0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00
        DB 0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00
        DB 0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00
        DB 0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00
        DB 0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00
        DB 0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
        DB 0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00,0xFF,0xF0,0x0F,0x00
        DB 0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00,0xF0,0xF0,0x00,0x00
        DB 0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00
        DB 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
t_ink1:
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
        DB 0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11,0x00,0x01,0x10,0x11
; ---- a wipe starts (room change, death): hide the shown sprites, drop the ones not shown yet ------------------------
; The wipe copies the shown screen to the hidden one and wipes them row by row with no flip; the next flip shows a
; screen the figures were wiped from, so nothing made before the wipe is shown again.
e_hide:
hide_sprites:                                   ; every shown sprite off at a wipe
        HLIB_R_IN
        push af
        push bc
        push de
        HLIB_SPEED_IN_SP
        ld a,(V_HALF)
        xor HALF
        ld e,a                                  ; the half on show
        ld a,(V_OLD)
        or a
        jr z,.no
        ld b,a
.hd:    ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz .hd
.no:    xor a
        ld (V_OLD),a
        ld (V_N),a
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        ld a,DELTA_H
        call hlib_r_set
        pop af
        push hl
        ld hl,SITE_LOCAL_WIPE_ENTRY + 5         ; the CALL's return: the wipe goes on there
        ex (sp),hl
        HLIB_R_OUT
        ld a,7                                  ; the displaced LD A,7 / CALL bank.select
        jp SITE_LOCAL_BANK_SELECT
rom_end:

; ---- set-up (the loader stub calls it once) ---------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16                                 ; offset p = ink + 8 * bright
.k:     ld e,0
.n:     ld a,e
        or a
        jr z,.z                                 ; 0: transparent
        cp 1
        jr nz,.pp
        ld a,(hl)                               ; 1: the ink
        jr .w
.pp:    cp 10
        jr nc,.z
        push hl                                 ; 2 + p: paper p, the offset's bright
        ld a,16
        sub d
        and 8
        add a,e
        sub 2
        add a,colours & 0xFF
        ld l,a
        adc a,colours >> 8
        sub l
        ld h,a
        ld a,(hl)
        pop hl
        jr .w
.z:     xor a
.w:     nextreg 0x41,a
        inc e
        ld a,e
        cp 16
        jr nz,.n
        inc hl
        dec d
        jr nz,.k
        nextreg 0x4B,0                          ; transparent index 0
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,32                         ; the play area: columns 4-27, rows 0-127
        nextreg 0x19,223
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "hudsonhawk_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "hudsonhawk_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

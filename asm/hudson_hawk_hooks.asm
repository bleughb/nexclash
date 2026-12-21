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
;            8 * bright of the figure type's one fixed colour (fcol: Hawk dark white with black lines, the item and
;            each object set one colour chosen from the whole recording; never the screen cell it stands in, owner
;            2026-12-22); the mirror path sets X mirror.
;   e_commit (the screen flip): the sprites made since the last flip are shown, the half shown before is hidden.
; The two screen stores become LD A,(DE) (same length, same 7 T, a read of the same byte; A is reloaded before use).
; No state page: the hooks keep 24 bytes in game RAM no code touches (local.hook.state) and talk to the sprite
; hardware through ports, so interrupts stay on (the game's IM 2 handler pages 7FFD, which maps the ROM over slots
; 0 and 1: the hooks live in alt ROM image 1 and never map a RAM page there). Hooks run at 28 MHz and give the
; caller's speed back; R is handed back as the original leaves it (the game reads R at 0xA1D0).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STV       EQU SITE_LOCAL_HOOK_STATE             ; 24 bytes of hook RAM (zero at start, written by the build)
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
V_R       EQU STV + 16                          ; figure row of this tile row
V_K       EQU STV + 17                          ; pair index in the row
V_I       EQU STV + 18                          ; tile rows left
V_MM      EQU STV + 19                          ; this pair's AND mask (holes closed)
V_II      EQU STV + 20                          ; this pair's inside bits (~mask | graphic)
V_HM      EQU STV + 21                          ; one-pixel holes found so far
V_V0      EQU STV + 22                          ; 1: the tile's left pair is in columns 4-27
V_V1      EQU STV + 23                          ; 1: the tile's right pair is in the figure and columns 4-27
FIG_HERO  EQU 0x38                            ; not-address: Hawk: paper 7 not bright (dark white body), ink 0 (black lines); owner 2026-12-22
FIG_ITEM  EQU 0x38                            ; not-address: the item (the clock, 0xA3C8): its most common cell colour over the recording
REC_SET   EQU 5                               ; not-address: an object record's set byte (the plotter's graphic = set * 8 + frame)
HALF      EQU 64                                ; not-address: sprites a half
DELTA_P   EQU 122                               ; not-address: R correction e_plot (O 2, E 4, N 4)
DELTA_C   EQU 122                               ; not-address: R correction e_commit (O 1, E 4, N 3)
DELTA_H   EQU 123                               ; not-address: R correction e_hide (O 2, E 4, N 3)
DELTA_K   EQU 122                               ; not-address: R correction e_skip (O the loop's, added at run time; E 4, N 2)
K_MIR     EQU STV + 10                          ; e_skip scratch (the plot's own scratch is free by then): 1 = mirror loop
K_B       EQU STV + 11                          ; pairs a row
K_C       EQU STV + 12                          ; rows (0 = 256)
K_DE      EQU STV + 13                          ; 2 bytes: the first row's screen byte
K_HL      EQU STV + 15                          ; 2 bytes: the pairs, then the byte past them
K_RM      EQU STV + 17                          ; M1s a row
K_J       EQU STV + 18                          ; the row's last pair in columns 4-27 (0xFF: none)
K_LDE     EQU STV + 19                          ; 2 bytes: the last row's screen byte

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
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the core's caller's return (fcol: the figure type)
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

; fcol: V_A2 = (ink + 8 * bright) << 4 (+ X mirror), V_PAP = 2 + paper, from the figure type's one fixed colour (owner
; 2026-12-22: a sprite stays one colour; the core writes no attributes, so no figure has colours of its own). DE = the
; core's caller's return; the word before it is the CALL's target: the object plotter -> the record's set byte (record
; + 5, 0-63) indexes figcol; the item plotter or the core itself (the item's 24-copy loop) -> FIG_ITEM; any other
; caller (the hero plotter) -> FIG_HERO. AF, BC, DE, HL lost.
fcol:   ex de,hl
        dec hl
        ld a,(hl)
        dec hl
        ld l,(hl)
        ld h,a                                  ; HL = the CALL's target
        ld de,SITE_LOCAL_PLOTTER_OBJECTS
        or a
        sbc hl,de
        jr z,.obj
        add hl,de
        ld de,SITE_LOCAL_PLOTTER_ITEM
        or a
        sbc hl,de
        jr z,.item
        add hl,de
        ld de,SITE_PLOTTER_ENTRY
        or a
        sbc hl,de
        ld a,FIG_HERO
        jr nz,.attr
.item:  ld a,FIG_ITEM
        jr .attr
.obj:   ld a,(SITE_LOCAL_OBJECT_CURRENT)
        add a,REC_SET
        ld l,a
        ld h,SITE_LOCAL_OBJECT_RECORDS >> 8
        ld a,(hl)                               ; the record's set byte
        and 63                                  ; not-address: the sets the object plotter indexes (set * 8 + frame, 9 bits)
        add a,figcol & 0xFF
        ld l,a
        adc a,figcol >> 8
        sub l
        ld h,a
        ld a,(hl)                               ; the set's colour
.attr:  res 7,a                                 ; the colour as a Spectrum attribute (no flash)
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
        ld a,(V_TX)
        add a,a
        ld b,a
        call colok
        ld (V_V0),a
        inc b
        ld a,(V_W)
        dec a
        cp b
        ld a,0
        jr c,.v1                                ; no right pair in the figure
        call colok
.v1:    ld (V_V1),a
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_R),a
        ld d,a
        ld a,(V_TX)
        add a,a
        ld b,a
        call addr                               ; HL = the tile's first pair
        ld a,(V_PAP)
        ld c,a
        swapnib
        or c
        ld c,a                                  ; C = the solid value in both nibbles (kept to the end)
        ld b,16
.row:   push bc
        push hl
        call rowok
        jr c,.rz                                ; past the figure or outside rows 0-127: transparent
        ld a,(V_TX)
        add a,a
        ld (V_K),a
        ld a,(V_V0)
        or a
        jr z,.l0
        call emitx
        jr .r1
.l0:    call zero4
        inc hl
        inc hl
.r1:    ld a,(V_K)
        inc a
        ld (V_K),a
        ld a,(V_V1)
        or a
        jr z,.l1
        call emitx
        jr .rn
.l1:    call zero4
        jr .rn
.rz:    call zero4
        call zero4
.rn:    pop hl
        ld a,(V_W)
        add a,a
        add hl,a                                ; next row of pairs
        ld a,(V_R)
        inc a
        ld (V_R),a
        pop bc
        djnz .row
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

; colok: A = 1 if pair B's screen column (x + B, mirror x - B) is in the core's columns 4-27, else 0. F lost.
colok:  ld a,(V_MIR)
        or a
        ld a,(V_X)
        jr z,.n
        sub b
        jr c,.no
        jr .c
.n:     add a,b
.c:     cp 4
        jr c,.no
        cp 28
        jr nc,.no
        ld a,1
        ret
.no:    xor a
        ret

; rowok: carry = row V_R is past the figure or its screen row (top + V_R) is outside 0-127. AF, B, DE lost.
rowok:  ld a,(V_R)
        ld e,a
        ld a,(V_C)
        dec a
        cp e
        ret c
        ld a,(V_Y)
        ld d,a
        rla
        sbc a,a
        ld b,a                                  ; top's high byte
        ld a,d
        add a,e
        ld d,a
        ld a,b
        adc a,0
        or a
        scf
        ret nz
        ld a,d
        cp 128
        ccf
        ret

zero4:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; emitx: the pair at HL (AND mask, graphic) of row V_R, index V_K -> four pattern bytes; HL += 2. A one-pixel hole of
; the mask (a mask pixel with no graphic bit whose four neighbours are inside the figure) is made solid.
; C = solid value in both nibbles (kept). AF, B, DE lost.
emitx:  ld a,(hl)
        ld b,a                                  ; B = M
        inc hl
        ld a,(hl)                               ; G
        or a
        jr nz,.mix
        ld a,b
        inc a
        jr nz,.mix
        inc hl                                  ; M 0xFF, G 0: all outside
        jp zero4
.mix:   ld a,(hl)
        cpl
        and b                                   ; outside pixels: M & ~G
        jr z,.ok
        ld e,a
        ld a,b
        cpl
        or (hl)                                 ; I = ~M | G
        ld d,a
        srl a
        or 0x80
        and e
        ld e,a
        ld a,d
        add a,a
        or 1
        and e                                   ; with inside pixels left and right (the byte's ends assumed inside)
        call nz,holes
.ok:    call emitm
        inc hl
        ret

; holes: A = candidate bits, B = M, HL -> G (row V_R, index V_K) -> B = M with the true one-pixel holes cleared.
; AF, DE lost; HL, C kept.
holes:  ld (V_HM),a
        ld a,b
        ld (V_MM),a
        cpl
        or (hl)
        ld (V_II),a
        ld a,(V_R)
        or a
        ret z                                   ; the top row: no hole
        ld e,a
        ld a,(V_C)
        dec a
        cp e
        ret z                                   ; the bottom row: no hole
        push hl
        ld a,(V_W)
        add a,a
        ld e,a
        ld d,0
        or a
        sbc hl,de                               ; the graphic above
        dec hl
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        call .and                               ; the row above inside
        jr z,.out
        ld a,(V_W)
        add a,a
        add a,a
        add hl,a                                ; the graphic below
        dec hl
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        call .and                               ; the row below inside
        jr z,.out
        ld a,(V_R)
        ld d,a
        ld a,(V_K)
        dec a
        ld b,a
        call geti                               ; the pair to the left: its last pixel
        rrca
        and 0x80
        ld e,a
        ld a,(V_II)
        srl a
        or e
        call .and
        ld a,(V_R)
        ld d,a
        ld a,(V_K)
        inc a
        ld b,a
        call geti                               ; the pair to the right: its first pixel
        rlca
        and 1
        ld e,a
        ld a,(V_II)
        add a,a
        or e
        call .and
        cpl
        ld e,a
        ld a,(V_MM)
        and e
        ld b,a                                  ; the holes solid
        pop hl
        ret
.out:   ld a,(V_MM)
        ld b,a                                  ; no hole: the mask as it is
        pop hl
        ret
.and:   ld e,a
        ld a,(V_HM)
        and e
        ld (V_HM),a
        ret

; addr: HL = the pair (row D, index B) in the pair buffer. AF, DE lost.
addr:   ld a,(V_W)
        ld e,a
        mul d,e
        ld a,b
        add de,a
        ex de,hl
        add hl,hl
        ld de,SITE_LOCAL_PLOT_PAIRS + 2
        add hl,de
        ret

; geti: A = inside bits (~mask | graphic) of the pair (row D, index B), 0 outside the figure. DE, HL lost.
geti:   ld a,(V_C)
        dec a
        cp d
        jr c,.o
        ld a,(V_W)
        dec a
        cp b
        jr c,.o
        call addr
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        ret
.o:     xor a
        ret

; emitm: B = AND mask, (HL) = graphic -> four pattern bytes (8 pixels) through the nibble tables.
; C = solid value in both nibbles. AF, DE lost.
emitm:  ld a,b
        and 0xF0
        ld e,a
        ld a,(hl)                               ; graphic: upper nibble
        swapnib
        and 0x0F
        or e
        ld e,a
        call .two
        ld a,(hl)                               ; graphic: lower nibble
        and 0x0F
        ld e,a
        ld a,b
        swapnib
        and 0xF0
        or e
        ld e,a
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

; ---- the core's store loop, its stores now reads: skipped, the state it leaves set at once -------------------------
; e_skip at the normal loop (JP over PUSH DE / PUSH BC / LD A,E), e_skipm at the mirror loop (the same three bytes).
; In: B = pairs a row, C = rows (0 = 256), DE = the first row's screen byte, HL = the pairs. Out, as the loop leaves
; them at its RET: HL past the pairs, B kept, C 0, the last row step run here (DE, A, F as the loop's), the last
; row's DE and BC (pairs, 1) in the two stack words the loop pushed, (mirror) E' = reversed mask AND screen byte and
; L' = graphic of the last pair it masked; R advanced by the loop's M1 count. The loop's time pays for the plot hook,
; and a pad at the caller's speed (rows x the row's M1s / 64 turns of 34 T, about half of what the plot hook saves on
; average) keeps the game near the original's pace instead of running fast.
e_skip: HLIB_R_IN
        ld a,0
        jr e_sk
e_skipm:
        HLIB_R_IN
        ld a,1
e_sk:   ld (K_MIR),a
        ld a,b
        ld (K_B),a
        ld a,c
        ld (K_C),a
        ld (K_DE),de
        ld (K_HL),hl
        HLIB_SPEED_IN_SP                        ; A, BC lost
        ; one row's M1s: 10, and each pair's: below column 4 8, from column 28 10, in 4-27 15 (mirror 29)
        ld a,(K_MIR)
        or a
        ld c,15
        jr z,.cw
        ld c,29
.cw:    ld d,10
        ld e,0xFF                               ; the last pair in the window: none yet
        ld a,(K_DE)
        ld h,a                                  ; the pair's screen column byte (E)
        ld l,0                                  ; pair index
        ld a,(K_B)
        ld b,a
.pr:    ld a,h
        and 31
        cp 4
        jr c,.lo
        cp 28
        jr nc,.hi
        ld e,l
        ld a,c
        jr .ad
.lo:    ld a,8
        jr .ad
.hi:    ld a,10
.ad:    add a,d
        ld d,a
        inc l
        ld a,(K_MIR)
        or a
        jr nz,.dm
        inc h
        jr .pn
.dm:    dec h
.pn:    djnz .pr
        ld a,d
        ld (K_RM),a
        ld a,e
        ld (K_J),a
        ; the rows: their M1s (mod 256) in B, the row step as the loop's (+4 at a cell row, +3 more inside a third)
        ld de,(K_DE)
        ld a,(K_C)
        ld c,a
        ld b,0
.rw:    ld (K_LDE),de
        ld a,(K_RM)
        add a,b
        ld b,a
        inc d
        ld a,d
        and 7
        jr nz,.rn
        ld a,b
        add a,4
        ld b,a
        ld a,e
        add a,32
        ld e,a
        jr c,.rn
        ld a,b
        add a,3
        ld b,a
        ld a,d
        sub 8
        ld d,a
.rn:    dec c
        jr nz,.rw
        ld a,DELTA_K
        call hlib_r_set
        ld a,b
        call hlib_r_add
        ; the pad: rows x M1s a row / 64 (rows 0 = 256)
        ld a,(K_RM)
        ld d,a
        ld e,0
        ld a,(K_C)
        or a
        jr z,.p0
        ld e,a
        mul d,e
.p0:    ld b,6
.p6:    srl d
        rr e
        djnz .p6
        ld (K_DE),de                            ; the pad's turns (the first row's DE is no longer read)
        ; past the pairs: + 2 * pairs * rows (rows 0 = 256)
        ld a,(K_B)
        ld d,a
        ld e,0
        ld a,(K_C)
        or a
        jr z,.m0
        ld e,a
        mul d,e
.m0:    ex de,hl
        add hl,hl
        ld de,(K_HL)
        add hl,de
        ld (K_HL),hl
        ld a,(K_MIR)
        or a
        jr z,.nm
        ld a,(K_J)
        inc a
        jr z,.nm                                ; no pair in the window: E' and L' as they were
        dec a
        ld c,a                                  ; the pair index j
        ld a,(K_B)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        sbc hl,de                               ; the last row's first pair
        ld a,c
        add hl,a
        add hl,a                                ; its pair j
        ld e,(hl)                               ; the AND mask
        inc hl
        ld b,(hl)                               ; the graphic
        ld hl,(K_LDE)
        ld a,l
        sub c
        ld l,a                                  ; the mirror loop's column goes down
        ld c,(hl)                               ; the screen byte
        ld a,e
        exx
        ld l,a
        ld a,(hl)                               ; the mask reversed (H' = the reverse table's page, as the core set it)
        exx
        and c
        exx
        ld e,a
        exx
        ld a,b
        exx
        ld l,a
        exx
.nm:    HLIB_SPEED_OUT_SP
        ld hl,(K_DE)
        ld a,h
        or l
        jr z,.pz
.pd:    dec hl                                  ; 34 T a turn at 3.5 MHz
        ld a,h
        or l
        nop
        nop
        jr nz,.pd
.pz:    ld hl,0                                 ; the two stack words the last row pushed: DE, then BC (pairs, 1)
        add hl,sp
        ld de,(K_LDE)
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        dec hl
        ld a,(K_B)
        ld (hl),a
        dec hl
        ld (hl),1
        ld a,(K_MIR)
        or a
        jr nz,.xm
        ld a,(K_B)
        ld b,a
        ld c,1
        ld hl,(K_HL)
        ld de,(K_LDE)
        inc d                                   ; the loop's last row step, run here for its DE, A and flags
        ld a,d
        and 7
        jr nz,.s1
        ld a,e
        add a,32
        ld e,a
        jr c,.s1
        ld a,d
        sub 8
        ld d,a
.s1:    dec c
        HLIB_R_OUT
        jp SITE_LOCAL_PLOT_DONE
.xm:    ld a,(K_B)
        ld b,a
        ld c,1
        ld hl,(K_HL)
        ld de,(K_LDE)
        inc d                                   ; the same step for the mirror loop
        ld a,d
        and 7
        jr nz,.s2
        ld a,e
        add a,32
        ld e,a
        jr c,.s2
        ld a,d
        sub 8
        ld d,a
.s2:    dec c
        HLIB_R_OUT
        jp SITE_LOCAL_PLOT_DONE_MIRROR

; figcol: each object set's one colour (a Spectrum attribute: paper = the solid body, ink = the graphic's lines, bright),
; chosen once from the whole recording (99,414 frames): sets that follow each other in one object record are one figure
; and share the colour of their most common cell; sets the recording never plots take 0x38 (the most common overall).
; Change a colour here after a board test (the engine's FIG_OBJ must say the same; verify compares them).
figcol:
        DB 0x38,0x28,0x28,0x28,0x28,0x28,0x38,0x38   ; not-address: sets 0-7
        DB 0x38,0x38,0x28,0x30,0x28,0x28,0x38,0x38   ; not-address: sets 8-15
        DB 0x38,0x28,0x38,0x28,0x30,0x30,0x30,0x30   ; not-address: sets 16-23
        DB 0x30,0x30,0x30,0x30,0x30,0x30,0x38,0x30   ; not-address: sets 24-31
        DB 0x38,0x30,0x28,0x28,0x28,0x28,0x28,0x28   ; not-address: sets 32-39
        DB 0x78,0x78,0x38,0x30,0x30,0x30,0x30,0x30   ; not-address: sets 40-47
        DB 0x78,0x78,0x38,0x38,0x78,0x38,0x78,0x78   ; not-address: sets 48-55
        DB 0x68,0x68,0x38,0x38,0x38,0x38,0x38,0x38   ; not-address: sets 56-63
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

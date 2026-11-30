; Impossamole (Core Design / Gremlin, 1990, 128K): moving figures as hardware sprites.
;
; The game composes figures into 8x8 glyphs (games/impossamole.md "Design"): each actor's cells copy a
; scenery tile or an earlier glyph, then one of four masked kernels writes the actor; two publishers copy
; glyphs and tiles to the screen. This engine:
;  - publishers: a glyph cell is published as its scenery tile (two 5-byte site changes, no hook code), so
;    the ULA only ever shows scenery;
;  - h_pass / h_kern (during the composition, 3.5 MHz, a few hundred T): the actor, its glyph pointer and
;    graphic, the kernel and its mirror operand. The game's pace depends on where its interrupts fall in
;    the kernels' DI windows, so the composition keeps its own timing;
;  - build (after the composition, before the frame wait, 28 MHz, interrupts on): each actor's cell
;    rectangle again from its record, each glyph's scenery tile and the earlier glyph it was copied from;
;    the owned and ink bits from the graphic, mirror and shift as the kernels apply them; every final glyph
;    cell in the window to a 16x16 tile; each pixel from the chain glyph -> earlier glyph: owned ink = the
;    glyph's ink and bright, owned paper = the scenery tile's paper and bright; 4-bit patterns into the
;    half no sprite shows;
;  - commit (after the wait): the tiles' attributes in one burst, the rest hidden, the halves swapped;
;  - h_load: the level comes from Next pages, the tape prompts and the tape wait are skipped.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

; ------------------------------------------------------------------ game addresses
G_ACTORS EQU $BEB4
G_E47A  EQU $E47A
G_WAIT  EQU $FF21
G_PUB   EQU $C561
G_LOADED EQU $D64B
G_REQ   EQU $FE1E               ; the level asked for (0-4)
G_MAP   EQU $5B00               ; scenery map, 44 x 32 tile numbers
G_DMAP  EQU $6080               ; display map: 0 clean, 1 dirty, else a glyph
G_GATTR EQU $6B00               ; glyph attributes
G_TATTR EQU $7400               ; scenery tile attributes
G_FG    EQU $7500               ; scenery tile flags: bit 7 = in front of figures

; ------------------------------------------------------------------ the work page (page 25)
W_PAGE  EQU 25
W4      EQU $8000               ; at slot 4: hooks, phase A of the build, commit
W2      EQU $4000               ; at slot 2: phase B (the graphics are in slots 4 and 5)
O_LI    EQU $0000               ; per glyph byte (glyph * 8 + row) * 2: owned bits, then ink bits
O_BASE  EQU $1000               ; per glyph: the earlier glyph it was copied from (0 = a scenery tile)
O_PAP   EQU $1100               ; per glyph: the scenery tile's paper and bright, both nibbles
O_ROW   EQU $1200               ; per glyph: map row ($FF: not composed, or behind the foreground)
O_COL   EQU $1300               ; per glyph: map column
O_TILE  EQU $1400               ; per glyph: its scenery tile
O_ACT   EQU $1500               ; 8 actor records of 16 bytes (A_...)
O_VAR   EQU $1580
O_R44   EQU $15A0               ; row * 44, 32 words (filled by the builder)
O_SCR   EQU $15E0               ; scratch: owned row bytes at +0..+4, ink at +8..+12
O_T22   EQU $15F0               ; ty * 22, 12 bytes (filled by the builder)
O_GRID  EQU $1600               ; 22 x 12 tile grid: list index + 1, 0 = empty
O_Q     EQU $1780               ; the current tile's four cells, 8 bytes each (Q_...)
O_LIST  EQU $1800               ; 64 tiles of 8 bytes: tx, ty, glyph TL, TR, BL, BR
O_T0    EQU $1A00               ; 4 tables: mask byte -> two 4-bit pixels (pixels 0-1, 2-3, 4-5, 6-7)
O_INKB  EQU $1E00               ; attribute -> ink index in both nibbles (black = 8)
O_PAPB  EQU $1F00               ; attribute -> paper index in both nibbles

A_IX    EQU 0
A_IY    EQU 2
A_GFX   EQU 4
A_KERN  EQU 6
A_MIRR  EQU 7                   ; the kernel's JR operand: 0 = mirrored
A_SHIFT EQU 8
A_G0    EQU 9
A_COLS  EQU 10
A_ROWS  EQU 11
A_ROW0  EQU 12
A_COL0  EQU 13

Q_KIND  EQU 0                   ; 0 empty, 1 one owner level, 2 more
Q_KP    EQU 1                   ; ink ^ paper
Q_P     EQU 2                   ; paper
Q_V     EQU 3
Q_LI    EQU 4                   ; 2 bytes: the glyph's LI address

V_NACT  EQU 0
V_NTILE EQU 1
V_HALF  EQU 2                   ; the half the shown sprites use
V_BHALF EQU 3                   ; the half the last build filled
V_SHOWN EQU 4
V_OVER  EQU 5                   ; tiles dropped (more than 64), saturating
V_CMIN  EQU 6
V_CMAX  EQU 7
V_GFX   EQU 8
V_CELL  EQU 10
V_STR   EQU 12
V_K     EQU 13
V_U     EQU 14
V_HB    EQU 15
V_REM   EQU 16
V_NC    EQU 17
V_MIR   EQU 18
V_SH    EQU 19
V_ROW   EQU 20
V_COL   EQU 21
V_G     EQU 22
V_I     EQU 23
V_J     EQU 24
V_KP    EQU 25
V_SP    EQU 26                  ; 2 bytes
O_BSTK  EQU $1800               ; boot_resume's stack top ($17A0-$17FF free)
TAIL    EQU $5D88               ; the converter's start-up tail (nexclash/impossamole.py TAIL_ADDR)
TAIL_N  EQU 80

MAXT    EQU 64

; Keep the caller's speed on the stack (A, F, B, C lost; the word stays until SPEED_OUT_KEEP).
        MACRO SPEED_IN
        HLIB_SPEED_IN_SP
        ENDM
; Back to the caller's speed with every register and flag kept: the stack word is dropped.
        MACRO SPEED_OUT_KEEP
        push hl
        push af
        ld hl,5
        add hl,sp
        ld a,(hl)
        nextreg 0x07,a
        pop af
        pop hl
        inc sp
        inc sp
        ENDM
; HL += A (A lost)
        MACRO ADD_HL_A
        add a,l
        ld l,a
        jr nc,1F
        inc h
1:
        ENDM

        ORG $2000

; h_pass (sites $C044, $C060: LD IX,$BEB4): a new composition pass. 3.5 MHz.
h_pass:
        ld ix,G_ACTORS
        push af
        nextreg $54,W_PAGE
        xor a
        ld (W4+O_VAR+V_NACT),a
        nextreg $54,4
        pop af
        ret

; h_kern0-3 (sites $C20D, $C27E, $C34C, $C3F2: CALL $E47A): the actor being drawn, its glyph pointer
; (IY), graphic (HL after $E47A), kernel and mirror operand. 3.5 MHz, every register kept.
h_kern0:
        call G_E47A
        push af
        xor a
        jr h_kern
h_kern1:
        call G_E47A
        push af
        ld a,1
        jr h_kern
h_kern2:
        call G_E47A
        push af
        ld a,2
        jr h_kern
h_kern3:
        call G_E47A
        push af
        ld a,3
h_kern:
        push bc
        push de
        push hl
        ld c,a
        ex de,hl                ; DE = graphic
        nextreg $54,W_PAGE
        ld a,(W4+O_VAR+V_NACT)
        cp 8
        jr nc,.out
        inc a
        ld (W4+O_VAR+V_NACT),a
        dec a
        add a,a
        add a,a
        add a,a
        add a,a
        add a,O_ACT & 255
        ld l,a
        ld h,high(W4+O_ACT)
        ld a,ixl
        ld (hl),a
        inc l
        ld a,ixh
        ld (hl),a
        inc l
        ld a,iyl
        ld (hl),a
        inc l
        ld a,iyh
        ld (hl),a
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld (hl),c
        inc l
        ex de,hl                ; DE = the record's mirror byte
        ld a,c
        add a,a
        add a,mirror_ops & 255
        ld l,a
        ld h,high(mirror_ops)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(hl)
        inc hl
        or (hl)                 ; 0: the kernel's mirror code runs
        ld (de),a
.out:   nextreg $54,4
        pop hl
        pop de
        pop bc
        pop af
        ret

        ALIGN 8
mirror_ops:
        DW $C21D,$C28E,$C35F,$C405

; ------------------------------------------------------------------ frame wait, commit, publishers

; h_sync (site $CCCE, CALL $FF21): build and show, then the game's own wait. Nothing runs after the
; wait: the game's pace depends on where its interrupts fall from there on.
h_sync:
        push af
        push bc
        push de
        push hl
        SPEED_IN
        ld de,4*256+35          ; columns 4-35
        call build
        ld a,4
        call commit
        SPEED_OUT_KEEP
        pop hl
        pop de
        pop bc
        pop af
        jp G_WAIT

; h_syncs (site $CDC3): the first scroll step. Build every column the three windows show (6-43).
h_syncs:
        push af
        push bc
        push de
        push hl
        SPEED_IN
        ld de,6*256+43
        call build
        ld a,6
        call commit
        SPEED_OUT_KEEP
        pop hl
        pop de
        pop bc
        pop af
        jp G_WAIT

; h_sync10, h_sync12 (sites $CDD5, $CDE7): the next scroll windows, the same patterns.
h_sync10:
        push af
        ld a,10
        jr recommit
h_sync12:
        push af
        ld a,12
recommit:
        push bc
        push de
        push hl
        push af
        SPEED_IN
        pop bc                  ; (the speed word)
        pop af
        push bc
        call commit
        SPEED_OUT_KEEP
        pop hl
        pop de
        pop bc
        pop af
        jp G_WAIT

; h_pub2 (site $CE1A, CALL $C561): after a scroll there is no wait before this publish.
h_pub2:
        SPEED_IN
        ld de,4*256+35
        call build
        ld a,4
        call commit
        SPEED_OUT_KEEP
        jp G_PUB

; h_cls (site $C869, LD HL,$4000): the screen is cleared: no sprites.
h_cls:
        nextreg $15,0
        ld hl,$4000
        ret

; h_pause (site $CD65, LD HL,$1700): the PAUSED line covers screen row 23: clip the sprites above it.
h_pause:
        nextreg $1C,2
        nextreg $19,0
        nextreg $19,255
        nextreg $19,0
        nextreg $19,183
        ld hl,$1700
        ret

; h_resume (site $CD90, LD HL,$6528): the full clip window again.
h_resume:
        nextreg $1C,2
        nextreg $19,0
        nextreg $19,255
        nextreg $19,0
        nextreg $19,191
        ld hl,$6528
        ret

; commit: A = the window's first map column. Attributes of the built tiles inside the window, the rest
; hidden; the sprite layer on. AF, BC, DE, HL lost.
commit:
        nextreg $54,W_PAGE
        ld e,a                  ; E = window
        ld bc,$303B
        xor a
        out (c),a
        ld a,(W4+O_VAR+V_BHALF)
        ld (W4+O_VAR+V_HALF),a
        rrca
        rrca                    ; 0 or 64: the first 4-bit pattern
        ld d,a
        ld hl,W4+O_LIST
        ld a,(W4+O_VAR+V_NTILE)
        ld b,a
        ld c,0                  ; C = sprites written
        or a
        jr z,.hide
.t:     push bc
        ld a,(hl)               ; tx
        add a,a
        sub e                   ; screen column
        jr c,.skip
        cp 32
        jr nc,.skip
        add a,a
        add a,a
        add a,a
        add a,32
        out ($57),a             ; x low
        ld a,0
        adc a,a
        ld c,a                  ; X8
        inc hl
        ld a,(hl)               ; ty
        dec hl
        add a,a
        add a,a
        add a,a
        add a,a
        add a,40
        out ($57),a             ; y
        ld a,c
        out ($57),a             ; X8, palette offset 0
        ld a,d
        rra
        and $3F
        or $C0
        out ($57),a             ; visible, five bytes, pattern N5-N0
        ld a,d
        and 1
        rrca
        rrca
        or $80
        out ($57),a             ; 4-bit pattern, N6
        pop bc
        inc c
        push bc
.skip:  pop bc
        inc d
        ld a,l
        add a,8
        ld l,a
        jr nc,.n
        inc h
.n:     djnz .t
.hide:  ld a,(W4+O_VAR+V_SHOWN)
        sub c
        jr z,.done
        jr c,.done
        ld b,a
        xor a
.h:     out ($57),a
        out ($57),a
        out ($57),a
        out ($57),a
        djnz .h
.done:  ld a,c
        ld (W4+O_VAR+V_SHOWN),a
        nextreg $15,1
        nextreg $54,4
        ret

; ------------------------------------------------------------------ the build

; build: D = first map column, E = last. AF, BC, DE, HL lost; IX, IY kept. Interrupts as the caller has
; them: the work page sits only in slots 2 and 4, which the game's interrupt routine never touches.
build:
        IFDEF EXP_NOBUILD
        ret
        ENDIF
        push iy
        nextreg $54,W_PAGE
        ld a,d
        ld (W4+O_VAR+V_CMIN),a
        ld a,e
        ld (W4+O_VAR+V_CMAX),a
        call clear_grid
        call rects
        call cells
        nextreg $54,4
        nextreg $52,W_PAGE
        call planes
        call patterns
        nextreg $52,10
        nextreg $54,W_PAGE
        call scenery
        nextreg $54,4
        pop iy
        ret

; clear_grid (slot 4): the grid entries the last build used.
clear_grid:
        ld a,(W4+O_VAR+V_NTILE)
        or a
        ret z
        ld b,a
        ld hl,W4+O_LIST
.c:     push hl
        ld e,(hl)               ; tx
        inc hl
        ld a,(hl)               ; ty
        add a,O_T22 & 255
        ld l,a
        ld h,high(W4+O_T22)
        ld l,(hl)               ; ty * 22
        ld h,0
        ld d,h
        add hl,de
        ld a,h
        add a,high(W4+O_GRID)
        ld h,a
        ld (hl),0
        pop hl
        ld de,8
        add hl,de
        djnz .c
        xor a
        ld (W4+O_VAR+V_NTILE),a
        ret

; rects (slot 4): every recorded actor's rectangle and its glyphs' cells.
rects:
        ld a,(W4+O_VAR+V_NACT)
        or a
        ret z
        ld b,a
        ld iy,W4+O_ACT
.a:     push bc
        call rect
        ld de,16
        add iy,de
        pop bc
        djnz .a
        ret

; rect: IY = the record. The rectangle as $C0C3 computes it from the actor (X at +0, Y at +2, flags at +5).
rect:
        ld l,(iy+A_IX)
        ld h,(iy+A_IX+1)
        ld c,(hl)               ; X low
        inc hl
        ld b,(hl)               ; X high
        inc hl
        ld d,(hl)               ; Y
        inc hl
        inc hl
        inc hl
        ld e,(hl)               ; flags
        ld a,c
        and 7
        ld (iy+A_SHIFT),a
        ld a,c                  ; column = X / 8
        srl b
        rra
        srl b
        rra
        srl b
        rra
        ld (iy+A_COL0),a
        ld a,d
        rrca
        rrca
        rrca
        and $1F
        ld (iy+A_ROW0),a
        ld a,2                  ; columns: 2 narrow, 3 wide, +1 shifted
        bit 1,e
        jr z,.c1
        inc a
.c1:    bit 0,(iy+A_KERN)
        jr z,.c2
        inc a
.c2:    ld (iy+A_COLS),a
        ld a,d
        and 7
        ld c,a                  ; C = Y & 7
        ld b,2                  ; rows: narrow 2 (+1 when Y & 7), wide 3 (+1 when Y & 7 >= 4)
        bit 1,e
        jr nz,.w
        or a
        jr z,.r1
        inc b
        jr .r1
.w:     inc b
        cp 4
        jr c,.r1
        inc b
.r1:    ld (iy+A_ROWS),b
        ld l,(iy+A_IY)          ; g0 = (IY - $6600 - (Y & 7)) / 8
        ld h,(iy+A_IY+1)
        ld b,0
        or a
        sbc hl,bc
        ld de,-$6600
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld (iy+A_G0),l
        ; the cells, column by column as the game numbers them
        ld a,l
        ld (W4+O_VAR+V_G),a
        ld a,(iy+A_COL0)
        ld (W4+O_VAR+V_COL),a
        ld a,(iy+A_COLS)
        ld (W4+O_VAR+V_J),a
.col:   ld a,(iy+A_ROW0)
        ld (W4+O_VAR+V_ROW),a
        ld a,(iy+A_ROWS)
        ld (W4+O_VAR+V_I),a
.cell:  call rect_cell
        ld hl,W4+O_VAR+V_G
        inc (hl)
        ld hl,W4+O_VAR+V_ROW
        inc (hl)
        ld hl,W4+O_VAR+V_I
        dec (hl)
        jr nz,.cell
        ld hl,W4+O_VAR+V_COL
        inc (hl)
        ld hl,W4+O_VAR+V_J
        dec (hl)
        jr nz,.col
        ret

; rect_cell: glyph V_G at map cell (V_ROW, V_COL) of the record IY.
rect_cell:
        ld a,(W4+O_VAR+V_ROW)
        cp 32
        jp nc,.off
        ld e,a
        add a,a
        add a,O_R44 & 255
        ld l,a
        ld h,high(W4+O_R44)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; row * 44
        ld a,(W4+O_VAR+V_COL)
        cp 44
        jp nc,.off
        ld d,a
        ADD_HL_A
        ld bc,G_MAP
        add hl,bc
        ld a,(hl)               ; scenery tile
        ld b,a
        ld l,a
        ld h,high(G_FG)
        bit 7,(hl)
        jp nz,.off
        ld h,high(G_TATTR)
        ld l,(hl)
        ld h,high(W4+O_PAPB)
        ld c,(hl)               ; paper byte
        ld a,(W4+O_VAR+V_G)
        ld l,a
        ld h,high(W4+O_TILE)
        ld (hl),b
        ld h,high(W4+O_PAP)
        ld (hl),c
        ld h,high(W4+O_ROW)
        ld (hl),e
        ld h,high(W4+O_COL)
        ld (hl),d
        ; base: the glyph of the latest earlier record whose rectangle holds this cell
        ld c,0
        push iy
        pop hl                  ; HL = this record
        ld a,l
        sub O_ACT & 255
        jr z,.none
        rrca
        rrca
        rrca
        rrca
        ld b,a                  ; earlier records
        ld hl,W4+O_ACT
.e:     push hl
        ld a,l
        add a,A_ROW0
        ld l,a
        ld a,e
        sub (hl)                ; row - row0
        jr c,.no
        dec l                   ; A_ROWS
        cp (hl)
        jr nc,.no
        push af                 ; row offset
        inc l
        inc l                   ; A_COL0
        ld a,d
        sub (hl)
        jr c,.no2
        dec l
        dec l
        dec l                   ; A_COLS
        cp (hl)
        jr nc,.no2
        inc l                   ; A_ROWS
        push bc
        ld b,a
        xor a
        inc b
        jr .mt
.ml:    add a,(hl)
.mt:    djnz .ml
        pop bc
        ld c,a                  ; column offset * rows
        pop af                  ; row offset
        add a,c
        dec l
        dec l                   ; A_G0
        add a,(hl)
        ld c,a                  ; C = that glyph
        jr .no
.no2:   pop af
.no:    pop hl
        ld a,l
        add a,16
        ld l,a
        djnz .e
.none:  ld a,(W4+O_VAR+V_G)
        ld l,a
        ld h,high(W4+O_BASE)
        ld (hl),c
        ret
.off:   ld a,(W4+O_VAR+V_G)
        ld l,a
        ld h,high(W4+O_ROW)
        ld (hl),$FF
        ret

; final (slot 4): E = glyph v. Z when v is the final entry of its map cell, the cell in the rows 5-27 and
; the columns V_CMIN-V_CMAX; then D = row - 5, C = column. B, HL lost.
final:
        ld h,high(W4+O_ROW)
        ld l,e
        ld a,(hl)
        sub 5
        jr c,.no
        cp 23
        jr nc,.no
        ld d,a                  ; D = row - 5
        ld h,high(W4+O_COL)
        ld c,(hl)               ; C = column
        ld a,(W4+O_VAR+V_CMIN)
        ld b,a
        ld a,c
        cp b
        jr c,.no
        ld a,(W4+O_VAR+V_CMAX)
        cp c
        jr c,.no
        ld a,d                  ; the display map at row * 44 + column holds v?
        add a,5
        add a,a
        add a,O_R44 & 255
        ld l,a
        ld h,high(W4+O_R44)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,c
        ADD_HL_A
        ld a,l
        add a,G_DMAP & 255
        ld l,a
        ld a,h
        adc a,high(G_DMAP)
        ld h,a
        ld a,(hl)
        cp e
        ret
.no:    or 1                    ; NZ
        ret

; scenery (slot 4): every final glyph cell in the window gets its scenery tile's pixels and attribute,
; so the game's own publishers copy scenery to the ULA. The glyph's colour was used by the build.
scenery:
        ld a,(W4+O_VAR+V_NACT)
        or a
        ret z
        ld b,a
        ld iy,W4+O_ACT
.a:     push bc
        ld b,(iy+A_ROWS)
        xor a
.m:     add a,(iy+A_COLS)
        djnz .m
        ld b,a
        ld e,(iy+A_G0)
.v:     push bc
        push de
        call final
        jr nz,.n
        ld h,high(W4+O_TILE)
        ld l,e
        ld a,(hl)               ; tile
        ld l,a
        ld h,high(G_TATTR)
        ld c,(hl)
        ld h,high(G_GATTR)
        ld l,e
        ld (hl),c               ; the glyph's attribute = the tile's
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,$6C00
        add hl,bc               ; the tile's pixels
        push hl
        ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,$6600
        add hl,bc
        ex de,hl                ; DE = the glyph's pixels
        pop hl
        DUP 8
        ldi
        EDUP
.n:     pop de
        pop bc
        inc e
        djnz .v
        ld de,16
        add iy,de
        pop bc
        djnz .a
        ret

; cells (slot 4): every recorded glyph that is the final entry of its map cell, in the rows 5-27 and the
; columns V_CMIN-V_CMAX, goes into its 16x16 tile.
cells:
        ld a,(W4+O_VAR+V_NACT)
        or a
        ret z
        ld b,a
        ld iy,W4+O_ACT
.a:     push bc
        ld b,(iy+A_ROWS)
        xor a
.m:     add a,(iy+A_COLS)
        djnz .m
        ld b,a                  ; B = cells
        ld e,(iy+A_G0)
.v:     push bc
        push de
        call cell
        pop de
        pop bc
        inc e
        djnz .v
        ld de,16
        add iy,de
        pop bc
        djnz .a
        ret

; cell: E = glyph v. B, C, D, HL lost.
cell:
        call final
        ret nz
        ld a,d                  ; grid index ty * 22 + tx
        srl a
        ld b,a                  ; B = ty
        add a,O_T22 & 255
        ld l,a
        ld h,high(W4+O_T22)
        ld l,(hl)
        ld h,0
        ld a,c
        srl a                   ; tx
        ld (W4+O_VAR+V_K),a
        ADD_HL_A
        ld a,h
        add a,high(W4+O_GRID)
        ld h,a
        ld a,(hl)
        or a
        jr nz,.have
        ld a,(W4+O_VAR+V_NTILE)
        cp MAXT
        jr c,.room
        ld hl,W4+O_VAR+V_OVER
        inc (hl)
        ret nz
        dec (hl)
        ret
.room:  inc a
        ld (W4+O_VAR+V_NTILE),a
        ld (hl),a               ; the grid holds list index + 1
        push af
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high(W4+O_LIST)
        ld h,a
        ld a,(W4+O_VAR+V_K)
        ld (hl),a               ; tx
        inc hl
        ld (hl),b               ; ty
        inc hl
        xor a
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        pop af
.have:  dec a                   ; A = list index + 1
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,d
        and 1
        add a,a
        add a,2
        bit 0,c
        jr z,.q
        inc a
.q:     add a,l
        ld l,a
        ld a,h
        add a,high(W4+O_LIST)
        ld h,a
        ld (hl),e
        ret

; planes (slot 2): the owned and ink bits of every recorded actor.
planes:
        ld a,(W2+O_VAR+V_NACT)
        or a
        ret z
        ld b,a
        ld iy,W2+O_ACT
.a:     push bc
        call actor_planes
        ld de,16
        add iy,de
        pop bc
        djnz .a
        ret

; actor_planes: IY = the record. Each graphic row, mirrored and shifted as its kernel does, to the LI
; bytes of the glyphs: column j of row k at (IY_game - $6600 + k + j * rows * 8) * 2.
actor_planes:
        ld b,(iy+A_ROWS)        ; clear the actor's glyphs (rows the kernel misses stay empty)
        xor a
.m:     add a,(iy+A_COLS)
        djnz .m
        ld b,a
        ld l,(iy+A_G0)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,W2+O_LI
        add hl,de
        xor a
.cl:    DUP 16
        ld (hl),a
        inc hl
        EDUP
        djnz .cl
        ld (W2+O_SCR+0),a       ; the spill bytes stay zero
        ld (W2+O_SCR+4),a
        ld (W2+O_SCR+8),a
        ld (W2+O_SCR+12),a
        ld (W2+O_SCR+1),a       ; (a narrow graphic has no third column)
        ld (W2+O_SCR+9),a
        ld a,(iy+A_ROWS)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (W2+O_VAR+V_STR),a   ; next column, in LI bytes
        ld l,(iy+A_IY)
        ld h,(iy+A_IY+1)
        ld de,-$6600
        add hl,de
        add hl,hl
        ld de,W2+O_LI
        add hl,de
        ld (W2+O_VAR+V_CELL),hl
        ld a,(iy+A_MIRR)
        ld (W2+O_VAR+V_MIR),a
        ld a,(iy+A_SHIFT)
        ld (W2+O_VAR+V_SH),a
        ld a,(iy+A_KERN)
        ld c,a
        srl a
        add a,2                 ; data columns: 2 narrow, 3 wide
        ld b,a
        bit 0,c
        jr z,.nc
        inc a                   ; one more when shifted
.nc:    ld (W2+O_VAR+V_NC),a
        ld l,(iy+A_GFX)
        ld h,(iy+A_GFX+1)
        ld a,b
        cp 3
        ld b,16
        jr c,.narrow
        ld b,21
.wide:  push bc
        ld e,(hl)               ; d0 = m2
        inc hl
        ld d,(hl)               ; d1 = m1
        inc hl
        ld c,(hl)               ; d2 = m0
        inc hl
        ld b,(hl)               ; d3 = i0
        inc hl
        ld a,c
        cpl
        or b
        ld (W2+O_SCR+3),a       ; owned 0
        ld a,b
        ld (W2+O_SCR+11),a      ; ink 0
        ld b,(hl)               ; d4 = i2
        inc hl
        ld c,(hl)               ; d5 = i1
        inc hl
        ld (W2+O_VAR+V_GFX),hl
        ld a,d
        cpl
        or c
        ld (W2+O_SCR+2),a       ; owned 1
        ld a,c
        ld (W2+O_SCR+10),a
        ld a,e
        cpl
        or b
        ld (W2+O_SCR+1),a       ; owned 2
        ld a,b
        ld (W2+O_SCR+9),a
        ld a,(W2+O_VAR+V_MIR)
        or a
        call z,mirror3
        call put_row
        ld hl,(W2+O_VAR+V_GFX)
        pop bc
        djnz .wide
        ret
.narrow:
        push bc
        ld e,(hl)               ; d0 = m1
        inc hl
        ld d,(hl)               ; d1 = m0
        inc hl
        ld c,(hl)               ; d2 = i1
        inc hl
        ld b,(hl)               ; d3 = i0
        inc hl
        ld (W2+O_VAR+V_GFX),hl
        ld a,d
        cpl
        or b
        ld (W2+O_SCR+3),a       ; owned 0
        ld a,b
        ld (W2+O_SCR+11),a
        ld a,e
        cpl
        or c
        ld (W2+O_SCR+2),a       ; owned 1
        ld a,c
        ld (W2+O_SCR+10),a
        ld a,(W2+O_VAR+V_MIR)
        or a
        call z,mirror2
        call put_row
        ld hl,(W2+O_VAR+V_GFX)
        pop bc
        djnz .narrow
        ret

; put_row: the row's columns from SCR (owned: +3 column 0, +2, +1, +0; ink at +8) shifted right by
; V_SH, to the LI bytes from V_CELL; V_CELL moves to the next row.
put_row:
        ld a,(W2+O_VAR+V_SH)
        ld b,a
        ld a,(W2+O_VAR+V_STR)
        ld c,a
        ld hl,(W2+O_VAR+V_CELL)
        push hl
        ld a,(W2+O_VAR+V_NC)
        ld (W2+O_VAR+V_K),a
        push iy
        ld iy,W2+O_SCR+3        ; (never IX with interrupts on: the music player reads the interrupted IX)
.c:     ld e,(iy+0)
        ld d,(iy+1)
        bsrl de,b
        ld (hl),e               ; owned
        inc l
        ld e,(iy+8)
        ld d,(iy+9)
        bsrl de,b
        ld (hl),e               ; ink
        dec l
        dec iy
        ld a,l
        add a,c
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,(W2+O_VAR+V_K)
        dec a
        ld (W2+O_VAR+V_K),a
        jr nz,.c
        pop iy
        pop hl
        inc hl
        inc hl
        ld (W2+O_VAR+V_CELL),hl
        ret

; mirror3 / mirror2: the row's columns reversed in order and in bit order (owned and ink).
mirror3:
        ld hl,W2+O_SCR+1
        call .tri
        ld hl,W2+O_SCR+9
.tri:   ld a,(hl)
        mirror a
        ld c,a
        inc hl
        ld a,(hl)
        mirror a
        ld (hl),a
        inc hl
        ld a,(hl)
        mirror a
        ld (hl),c
        dec hl
        dec hl
        ld (hl),a
        ret
mirror2:
        ld hl,W2+O_SCR+2
        call .pair
        ld hl,W2+O_SCR+10
.pair:  ld a,(hl)
        mirror a
        ld c,a
        inc hl
        ld a,(hl)
        mirror a
        ld (hl),c
        dec hl
        ld (hl),a
        ret

; patterns (slot 2): the tiles into the half no sprite shows, 16 rows of 8 bytes each.
patterns:
        ld a,(W2+O_VAR+V_NTILE)
        or a
        ret z
        ld b,a
        ld a,(W2+O_VAR+V_HALF)
        xor 1
        ld (W2+O_VAR+V_BHALF),a
        rrca
        rrca
        rrca                    ; 0 or 32: the first 256-byte slot
        and $3F
        push bc
        ld bc,$303B
        out (c),a
        pop bc
        ld hl,W2+O_LIST+2
.t:     push bc
        push hl
        call quads
        ld c,0                  ; C = row in the tile
.y:     ld a,c                  ; rows 0-7: cells 0 and 1, rows 8-15: cells 2 and 3
        and 8
        add a,a
        add a,O_Q & 255
        ld l,a
        ld h,high(W2+O_Q)
        push hl
        call qrow
        pop hl
        ld a,l
        add a,8
        ld l,a
        call qrow
        inc c
        ld a,c
        cp 16
        jr c,.y
        pop hl
        ld de,8
        add hl,de
        pop bc
        djnz .t
        ret

; quads: HL = a tile's four glyphs. Per cell in Q: kind, ink ^ paper, paper, glyph, LI address.
quads:  ld de,W2+O_Q
        ld b,4
.q:     ld a,(hl)
        inc hl
        push hl
        push bc
        or a
        jr z,.e
        ld c,a                  ; C = glyph
        ld h,high(W2+O_BASE)
        ld l,c
        ld a,(hl)
        or a
        ld a,1
        jr z,.s
        inc a
.s:     ld (de),a               ; kind
        inc e
        ld h,high(G_GATTR)
        ld l,c
        ld l,(hl)
        ld h,high(W2+O_INKB)
        ld b,(hl)               ; ink byte
        ld h,high(W2+O_PAP)
        ld l,c
        ld a,(hl)               ; paper byte
        xor b
        ld (de),a               ; ink ^ paper
        inc e
        ld a,(hl)
        ld (de),a               ; paper
        inc e
        ld a,c
        ld (de),a               ; glyph
        inc e
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high(W2+O_LI)
        ld h,a
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        inc e
        inc e
        inc e
        jr .n
.e:     ld (de),a
        ld a,e
        add a,8
        ld e,a
.n:     pop bc
        pop hl
        djnz .q
        ret

; qrow: HL = a cell in Q, C = row in the tile. Four bytes of 4-bit pixels to port $5B. BC kept.
qrow:   push bc
        ld a,(hl)
        or a
        jr z,.empty
        dec a
        jr nz,.multi
        inc l
        ld d,(hl)               ; ink ^ paper
        inc l
        ld e,(hl)               ; paper
        inc l
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                  ; the glyph's LI (16-aligned)
        ld a,c
        and 7
        add a,a
        or l
        ld l,a
        ld b,(hl)               ; owned
        inc l
        ld c,(hl)               ; ink
        ld h,high(W2+O_T0)
        DUP 4
        ld l,c
        ld a,(hl)
        and d
        xor e                   ; ink pixels: ink, others paper
        ld l,b
        and (hl)                ; owned pixels only
        out ($5B),a
        inc h
        EDUP
        pop bc
        ret
.empty: out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        pop bc
        ret
.multi: inc l
        inc l
        ld a,(hl)
        ld (W2+O_VAR+V_HB),a    ; paper
        inc l
        ld a,(hl)
        ld (W2+O_VAR+V_U),a     ; the glyph, then its earlier glyphs
        ld a,c
        and 7
        add a,a
        ld (W2+O_VAR+V_K),a     ; row * 2
        xor a
        ld (W2+O_SCR+4),a
        ld (W2+O_SCR+5),a
        ld (W2+O_SCR+6),a
        ld (W2+O_SCR+7),a
        dec a
        ld (W2+O_VAR+V_REM),a
.lv:    ld a,(W2+O_VAR+V_U)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high(W2+O_LI)
        ld h,a
        ld a,(W2+O_VAR+V_K)
        or l
        ld l,a
        ld a,(W2+O_VAR+V_REM)
        and (hl)
        jr z,.nx
        ld b,a                  ; owned at this level
        cpl
        ld c,a
        ld a,(W2+O_VAR+V_REM)
        and c
        ld (W2+O_VAR+V_REM),a
        inc l
        ld a,(hl)
        and b
        ld c,a                  ; ink at this level
        ld a,(W2+O_VAR+V_U)
        ld l,a
        ld h,high(G_GATTR)
        ld l,(hl)
        ld h,high(W2+O_INKB)
        ld a,(hl)
        ld hl,W2+O_VAR+V_HB
        xor (hl)
        ld d,a                  ; ink ^ paper
        ld e,(hl)               ; paper
        ld h,high(W2+O_T0)
        DUP 4,p
        ld l,c
        ld a,(hl)
        and d
        xor e
        ld l,b
        and (hl)
        push hl
        ld hl,W2+O_SCR+4+p
        or (hl)
        ld (hl),a
        pop hl
        inc h
        EDUP
.nx:    ld a,(W2+O_VAR+V_REM)
        or a
        jr z,.out
        ld a,(W2+O_VAR+V_U)
        ld l,a
        ld h,high(W2+O_BASE)
        ld a,(hl)
        or a
        jr z,.out
        ld (W2+O_VAR+V_U),a
        jp .lv
.out:   ld hl,W2+O_SCR+4
        ld bc,$045B
        otir
        pop bc
        ret

; ------------------------------------------------------------------ the level loader

; h_load (site $D638, CALL $C869 / the START TAPE message / CALL $C9AC): copy the level asked for from
; pages 32 + 4n... to $6C00-$BDDE and go on as after a good load.
h_load:
        di
        push af
        push bc
        SPEED_IN
        ld a,(G_REQ)
        add a,a
        add a,a
        add a,32
        ld de,$6C00
        nextreg $50,a
        ld hl,0
        ld bc,8192
        ldir
        inc a
        nextreg $50,a
        ld hl,0
        ld bc,8192
        ldir
        inc a
        nextreg $50,a
        ld hl,0
        ld bc,$51DF-16384
        ldir
        nextreg $50,$FF
        SPEED_OUT_KEEP
        pop bc
        pop af
        ld ix,$6C00+$51DF       ; as the tape loader leaves it
        ei
        jp G_LOADED

; boot_resume: the start-up tail jumps here with every register restored. The snapshot's bytes under the
; tail go back (the game uses that memory as its scenery map), then the game's own entry. Its stack sits in
; the work page; interrupts are off while it runs and on again as the tape entry had them.
boot_resume:
        di
        nextreg $54,W_PAGE
        ld (W4+O_VAR+V_SP),sp
        ld sp,W4+O_BSTK
        push af
        push bc
        push de
        push hl
        ld hl,tail_bytes
        ld de,TAIL
        ld bc,TAIL_N
        ldir
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(W4+O_VAR+V_SP)
        nextreg $54,4
        ei
        jp $CC25
tail_bytes:                     ; filled by the builder from the start snapshot
        DS TAIL_N

        ASSERT $ < $3D00
hooks_end:
        SAVEBIN "im_hooks.bin",$2000,$-$2000

        ORG $3E00
regblock:
        DS 20
        ORG $3E40
rom_end:

; ------------------------------------------------------------------ setup (stub bank, $D000)
        ORG $D000
setup:  nextreg $43,%00100000   ; sprite palette 0, auto-increment
        nextreg $40,0
        ld hl,palette
        ld b,32
.p:     ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .p
        nextreg $4B,0           ; 4-bit index 0 transparent
        nextreg $15,0
        ld b,128
        xor a
.h:     nextreg $34,a
        nextreg $38,0
        inc a
        djnz .h
        ret
palette:                        ; 9-bit: index 0 unused, 1-7 normal inks, 8 black, 9-15 bright inks
        DB 0,0
        DB %00000010,1, %10100000,0, %10100010,1, %00010100,0, %00010110,1, %10110100,0, %10110110,1
        DB 0,0
        DB %00000011,1, %11100000,0, %11100011,1, %00011100,0, %00011111,1, %11111100,0, %11111111,1
        SAVEBIN "im_setup.bin",setup,$-setup

; Spindizzy (Electric Dreams, 48K) - the craft, the moving enemies and the jewels as hardware sprites (games/spindizzy.md).
; Every game address is a SITE_* name (docs/sites/spindizzy.json); hardware values are HW_* names.
; The game keeps the room as a map of cells of 16 x 8 pixels, four tile layers a cell, and cuts a moving thing into pieces, one
; a cell, in a list of 8-byte nodes sorted by cell and depth. The compositor builds each touched cell (tiles and pieces in depth
; order, each through its mask) and copies the cells to the screen. The build lets the game's own compositor cut the sprites:
; - the game's own cell buffer is left to the game, figures and all; beside it the hooks keep clean cells, built from the
;   same tiles and pieces without the figures, and h_copy sends those to the screen;
; - h_piece (before the piece writer): a piece of a figure goes into the figure's canvas, not into the clean cell; whatever the
;   piece covers is taken out of the other figures already in this cell. Any other piece (a lift, the flash) goes into the clean
;   cell and cuts the figures that are behind it;
; - h_tile (round the tile layer): the layer is written as before and what it covers is taken out of the figures in this cell;
; - h_cell (start of a cell): no figure is in the cell yet;
; - s_comp (round the whole compositor): it runs at 28 MHz with the hook pages in; h_ready waits out the original's time before the
;   finished cells are copied, then the canvases go to patterns no sprite shows and the sprites change figure by figure while the
;   beam is not on their lines;
; - s_hide: the whole screen is cleared: sprites off;
; - s_row: a room is painted over the old one from the top: the old figures are cut to the rows still to come, off after the last;
; - s_char: a character printed over the room (a box, a prompt) is cut out of the figures.
; The entries are in free RAM, the work in the state page at slot 0 and the ready pictures at slot 1 while a hook runs. The
; game's IM 2 handler only returns (DI / EI / RET in RAM), so the hooks run with interrupts off and nothing is lost; the caller's
; interrupt state is given back.

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; not-address: z80tonex.STUB_PAGE_HI, at slot 0 inside a hook
PICPG   EQU 24          ; not-address: 8K page 24 (bank 12): the ready pictures, at slot 1 inside the compositor
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
WIN     EQU 0x2000      ; not-address: slot 1

NENT    EQU 8           ; not-address: figures at once
ESIZE   EQU 16
ROWS    EQU 18          ; not-address: canvas lines: the figure's 16 and an outline line above and below
CROW    EQU 16          ; not-address: bytes a canvas line: 32 pixels of 4 bits
CSIZE   EQU ROWS * CROW

; state page: variables
VR      EQU 0x0100      ; not-address: R at a hook's entry
SPD     EQU 0x0101      ; not-address: the caller's speed
OPEN    EQU 0x0102      ; not-address: figures in the cell being built
CPY     EQU 0x0103      ; not-address: that cell's first line
CCOL    EQU 0x0104      ; not-address: its column (0-15)
TILE    EQU 0x0105
CELLS   EQU 0x0106      ; not-address: cells built in this call
NSHOWN  EQU 0x0107      ; not-address: figures shown
CREDIT  EQU 0x0108      ; not-address: word: the original's time of this call, 1/16 lines
P_KIND  EQU 0x010A      ; not-address: the piece in hand: kind, picture, first line (sprite y), column (8 pixels) + 4, 1: 8 pixels into its cell
P_LOW   EQU 0x0114      ; not-address: the picture address's low byte, put right
P_PIC   EQU 0x010B
P_Y     EQU 0x010C
P_COL   EQU 0x010D
P_OFF   EQU 0x010E
P_CR    EQU 0x010F      ; not-address: canvas line of the cell's first line (signed)
P_BX    EQU 0x0110      ; not-address: canvas byte of the cell's first pixel
DEOUT   EQU 0x0118      ; not-address: word: DE as the compositor leaves it
NCOPY   EQU 0x0113      ; not-address: cells to copy to the screen
HLIB_V_PACE EQU 0x0120  ; not-address: 26 bytes
ABUF    EQU 0x0140      ; not-address: 20 bytes: attributes of one figure
COV     EQU 0x0160      ; not-address: 16 bytes: the pixels a layer or a piece covers in the cell
PTAB    EQU 0x0180      ; not-address: words: picture number -> its place at slot 1 (made by the build)
ENT     EQU 0x0200      ; not-address: NENT entries
EXPAND  EQU 0x0400      ; not-address: 4 x 256: cover byte -> the four canvas bytes' AND masks (made by the build)
CLEAN   EQU 0x1500      ; not-address: 32 cells of 16 bytes: the game's cell buffer without the figures
CANVAS  EQU 0x1700      ; not-address: NENT canvases
; an entry
E_USED  EQU 0
E_SHOWN EQU 1
E_KIND  EQU 2
E_Y     EQU 3           ; sprite y of canvas line 0
E_COL   EQU 4           ; column (8 pixels) + 4
E_PIC   EQU 5
E_OPEN  EQU 6           ; in the cell being built
E_OLDY  EQU 7           ; sprite y as shown
E_SET   EQU 8           ; pattern set shown: 0 or 2
E_CAN   EQU 9           ; word: its canvas
E_BX    EQU 11
E_CR    EQU 12
E_OFF   EQU 13          ; 1: the figure starts 8 pixels into its cell
E_SLOT  EQU 14          ; its first pattern slot

; the original's time in 1/16 lines (14 T), fitted over 1,282 calls of the recording (error under 0.5 %)
T_CALL  EQU 13
T_CELL  EQU 287         ; not-address: a cell, its copy to the screen included
T_SKIP  EQU 170         ; not-address: a cell that is not part of the room
T_LAYER EQU 114
T_RIGHT EQU 30
T_PIECE EQU 32
T_COPY  EQU 13          ; a cell's copy at 28 MHz
T_FIG   EQU 130         ; a figure's upload and switch at 28 MHz

        MACRO R_IN
        ld a,r
        ld (VR),a
        ENDM
; R as the original has it at the same point: R at the hook's entry + d, bit 7 kept. A, B lost
        MACRO R_OUT d
        ld a,(VR)
        ld b,a
        add a,d
        xor b
        and 0x7F
        xor b
        ld r,a
        ENDM

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

        ORG 0xB180      ; not-address: the entries' place: 128 zero bytes the game never touches (notes)
s_comp: HLIB_IFF_DI
        push af
        ld a,r
        nextreg HW_NR_MMU0,STATE
        nextreg HW_NR_MMU0+1,PICPG
        jp p_comp
s_out:  nextreg HW_NR_MMU0+1,ROMPG
        nextreg HW_NR_MMU0,ROMPG
        ld r,a
        pop af                  ; the caller's interrupt state
        HLIB_IFF_EI
        pop bc
        pop af
        ret
; ---- the screen is cleared: LD HL,screen ----
s_hide: ld hl,p_hide
        call go
        nop
        ld hl,HW_SCREEN
        ret
; ---- a row of cells is painted, C = rows left with it ----
s_row:  push hl
        ld hl,p_row
        call go
        pop hl
        dec c
        jp nz,SITE_LOCAL_ROOM_ROW
        ret
; ---- a character ----
s_char: ld (s_ch),a
        rst 16
        ld hl,p_char
        call go
        nop
        pop bc
        pop de
        pop hl
        ret
s_ch:   DB 0
; HL = a routine in the state page: run at 28 MHz with the page in, interrupts off; the caller's speed and interrupt state given
; back, R moved on by DELTA. HL lost
go:     push af
        push bc
        push de
        HLIB_IFF_DI
        push af
        ld a,r
        push af
        nextreg HW_NR_MMU0,STATE
        call p_go
        nextreg HW_NR_MMU0,ROMPG
        pop af
        ld l,a
        add a,DELTA
        xor l
        and 0x7F
        xor l
        ld r,a
        pop af
        HLIB_IFF_EI
        pop de
        pop bc
        pop af
        ret
DELTA   EQU -22         ; not-address: opcode fetches, original less hook
ram_end:

; ---- the state page's code -------------------------------------------------------------------------------------------------
        ORG 0x0800
; the compositor
p_comp: ld (VR),a
        push bc                 ; C comes through the compositor unchanged, DE when the list is empty
        push de
        HLIB_SPEED_IN_ABC SPD
        xor a
        ld (CELLS),a
        ld (OPEN),a
        ld hl,(CREDIT)
        ld de,T_CALL
        add hl,de
        ld (CREDIT),hl
        call hlib_pace_open
        R_OUT D_IN
        pop de
        pop bc
        ld hl,SITE_BUFFER_BASE
        call SITE_LOCAL_COMPOSE_BODY
        push af
        ld (DEOUT),de
        ld a,r
        ld (VR),a
        ld a,(CELLS)
        or a
        jr z,.none              ; an empty list: nothing was drawn, all stays
        push bc
        push de
        push hl
        push ix
        push iy
        call commit
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
.none:  pop af
        pop de                  ; the caller's interrupt state, under what the compositor left in AF and BC
        push af
        push bc
        push de
        ld de,(DEOUT)
        ld a,(SPD)
        nextreg 0x07,a
        ld a,(VR)
        ld b,a
        add a,D_END
        xor b
        and 0x7F
        xor b
        jp s_out
D_IN    EQU -11         ; not-address: opcode fetches
D_END   EQU -11

; all cells are built: wait until the original would be here, but for what the copy and the sprites still take
h_ready:
        R_IN
        push bc
        push ix
        ld a,(SITE_LOCAL_CELL_COUNT)
        ld (NCOPY),a
        ld e,a
        ld d,T_COPY
        mul d,e
        push de
        call used
        ld e,a
        ld d,T_FIG
        mul d,e
        pop hl
        add hl,de
        ex de,hl                ; DE = the time still to come
        ld hl,(CREDIT)
        or a
        sbc hl,de
        jr nc,.ok
        add hl,de
        ex de,hl                ; less than that: no wait
        ld hl,0
.ok:    ld (CREDIT),de          ; counts for the next call, whose debt it is
        ld a,(SPD)
        call hlib_pace_wait
        call hlib_debt_open
        pop ix
        R_OUT D_READY
        pop bc
        ld hl,SITE_BUFFER_BASE
        ret
D_READY EQU -5           ; not-address: opcode fetches

; A = figures drawn in this call
used:   ld ix,ENT
        ld de,ESIZE
        ld bc,NENT * 256
.l:     ld a,(ix+E_USED)
        add a,c
        ld c,a
        add ix,de
        djnz .l
        ld a,c
        ret

; HL = more of the original's time. DE lost
credit: ld de,(CREDIT)
        add hl,de
        ld (CREDIT),hl
        ret

; a cell starts, IY = its first node
h_cell: R_IN
        ld a,(OPEN)
        or a
        call nz,shut
        ld l,(iy+1)
        ld h,(iy+2)
        ld a,(hl)
        cp 0xFE                 ; not-address: not a cell of the room
        push hl
        ld hl,T_CELL
        jr nz,.c
        ld hl,T_SKIP
.c:     call credit
        pop hl
        ld a,h
        sub SITE_MAP_CELLS >> 8
        ld e,a
        ld a,l
        add a,a
        rl e
        ld a,e
        add a,a
        add a,a
        add a,a
        ld (CPY),a
        ld a,l
        rrca
        rrca
        rrca
        and 15
        ld (CCOL),a
        ld hl,CELLS
        inc (hl)
        push bc
        push ix
        call clean
        ld b,8
        ld hl,0
.z:     ld (ix+0),l
        ld (ix+1),l
        inc ixl
        inc ixl
        djnz .z
        pop ix
        pop bc
        R_OUT D_CELL
        jp SITE_LOCAL_CELL_CLEAR
D_CELL  EQU -3           ; not-address: opcode fetches
; IX = the clean cell beside the game's cell in hand. BC lost
clean:  ld ix,(SITE_LOCAL_BUFFER_AT)
        ld bc,CLEAN - SITE_BUFFER_BASE
        add ix,bc
        ret

; a cell to the screen, HL = screen address: the clean one
h_copy: R_IN
        ld de,(SITE_LOCAL_BUFFER_AT)
        add de,CLEAN - SITE_BUFFER_BASE
        R_OUT D_COPY
        jp SITE_LOCAL_COPIER_BODY
D_COPY  EQU -1          ; not-address: opcode fetches

shut:   xor a
        ld (OPEN),a
        ld b,NENT
        ld hl,ENT + E_OPEN
        ld de,ESIZE
.l:     ld (hl),a
        add hl,de
        djnz .l
        ret

; a tile layer: A = its byte
h_tile: ld (TILE),a
        call SITE_LOCAL_TILE_LAYER
        R_IN
        push bc
        push hl
        ld a,(TILE)
        inc a
        jp z,.x                 ; no layer
        ld hl,T_LAYER
        call credit
        ld a,(TILE)
        cp 0xA8                 ; not-address: below it the two low bits draw edge lines
        jr nc,.nr
        bit 1,a
        jr z,.nr
        ld hl,T_RIGHT
        call credit
.nr:    push ix                 ; (an edge line leaves the cell's address in IX)
        ld a,iyl                ; the writer left IY 16 on, inside a page: back to the mask
        sub 16
        ld e,a
        ld d,iyh
        ld a,(TILE)
        ld l,a
        ld h,0
        cp 0xA8                 ; not-address: as the layer routine finds its picture
        jr c,.pic
        and 3
        jr z,.pic
        ld b,a
        ld a,l
        push de
        ld de,0x98              ; not-address: an offset
        cp 0xC8                 ; not-address: a tile number
        jr nc,.far
        ld e,0x58
.far:   add hl,de
        ld de,32
        jr .in
.more:  add hl,de
.in:    djnz .more
        pop de
.pic:   ld a,l
        and 0xFC
        ld l,a
        add hl,hl
        add hl,hl
        add hl,SITE_LOCAL_GFX_TILES
        call clean
        ld bc,COV
.cov:   ld a,(de)               ; the clean cell gets the layer, COV what it covers
        and (ix+0)
        or (hl)
        ld (ix+0),a
        inc ixl
        ld a,(de)
        cpl
        or (hl)
        ld (bc),a
        inc e
        inc l
        inc c
        ld a,c
        and 15
        jr nz,.cov
        ld a,ixl                ; back to the cell (its 16 bytes may end the page)
        sub 16
        ld ixl,a
        ld a,(TILE)
        cp 0xA8                 ; not-address: as above
        jr nc,.cut
        ld b,a
        rrca
        jr nc,.nt
        ld hl,0xFFFF            ; not-address: the top line drawn
        ld (COV),hl
        ld (ix+0),h
        ld (ix+1),h
.nt:    bit 1,b
        jr z,.cut
        ld hl,COV+1
        ld b,8
.rt:    set 0,(hl)              ; the right pixel of all lines drawn
        set 0,(ix+1)
        inc l
        inc l
        inc ixl
        inc ixl
        djnz .rt
.cut:   pop ix
        ld a,(OPEN)
        or a
        call nz,cutall
.x:     pop hl
        R_OUT D_TILE
        pop bc
        ret
D_TILE  EQU -6           ; not-address: opcode fetches

; the pixels of COV out of every figure in this cell
cutall: push ix
        ld ix,ENT
        ld b,NENT
.l:     ld a,(ix+E_OPEN)
        or a
        push bc
        call nz,cut
        pop bc
        ld de,ESIZE
        add ix,de
        djnz .l
        pop ix
        ret
cut:    push iy
        ld l,(ix+E_CAN)
        ld h,(ix+E_CAN+1)
        ld de,COV
        ld a,(ix+E_CR)
        or a
        jp p,.down
        ld c,a                  ; the cell starts above the canvas: skip its first lines
        neg
        add a,a
        add a,e
        ld e,a
        ld a,c
        add a,8
        jr .n
.down:  ld c,a
        swapnib                 ; x 16: lines 0-15 in one byte, 16 and 17 by the carry of the page
        ld b,a
        and 0xF0
        add a,l
        ld l,a
        ld a,b
        adc a,0
        and 0x0F
        add a,h
        ld h,a
        ld a,ROWS
        sub c
        cp 9
        jr c,.n
        ld a,8
.n:     ld iyl,a
        ld a,(ix+E_BX)
        ld c,a
        rlca
        sbc a,a
        ld b,a                  ; signed
        add hl,bc
.row:   call .byte
        call .byte
        add hl,8
        dec iyl
        jr nz,.row
        pop iy
        ret
.byte:  ld a,(de)
        inc e
        or a
        jr z,.skip
        ld c,a
        ld b,EXPAND >> 8
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc hl
        inc b
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc hl
        inc b
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc hl
        inc b
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc hl
        ret
.skip:  add hl,4
        ret

; a piece, IY = its node (in place of the piece writer)
h_piece:
        R_IN
        push hl
        push bc
        ld a,(iy+7)
        or a
        jp z,.game              ; an erasing node
        add a,a                 ; 10 x lines + T_PIECE
        ld c,a
        add a,a
        add a,a
        add a,c
        add a,T_PIECE
        ld l,a
        ld h,0
        call credit
        ld a,(iy+5)
        cp SITE_LOCAL_GFX_JEWEL >> 8
        jr z,.jewel
        sub SITE_GFX_TABLE >> 8
        cp 12                   ; not-address: pages of the three forms
        jp nc,.other
        ld c,a
        and 0x0C
        ld e,a
        add a,SITE_GFX_TABLE >> 8
        ld h,a
        ld l,1
        ld a,(hl)               ; the block's second byte tells its form: 0xC0, 0x80 or 0
        rlca
        rlca
        xor 3
        cp 3
        jr nz,.form
        dec a
.form:  add a,a
        add a,a
        add a,a
        ld b,a                  ; form x 8
        ld a,c
        and 2
        add a,a
        add a,b
        ld b,a                  ; + 4 for the second page
        ld a,(iy+4)             ; an odd address: the picture is read from one byte before, 8 pixels to the right
        ld c,a
        and 1
        ld (P_OFF),a
        add a,c
        ld (P_LOW),a
        rlca
        rlca
        and 3
        ld c,a
        add a,b
        ld (P_PIC),a
        ld a,e
        or a
        jr z,.kind
        ld a,1
        jr .kind
.jewel: ld a,(iy+4)
        ld (P_LOW),a
        rlca
        rlca
        and 3
        add a,24                ; not-address: pictures: three forms of eight, then the jewels
        ld (P_PIC),a
        xor a
        ld (P_OFF),a
        ld a,2
.kind:  ld (P_KIND),a
        ld a,(P_LOW)
        rrca
        ld c,a
        and 1                   ; 1: the right half
        ld b,a
        ld a,(CCOL)
        sub b
        add a,2
        add a,a
        ld hl,P_OFF
        add a,(hl)
        ld (P_COL),a
        ld a,b                  ; 8 bytes a cell, 4 for the 8 pixels; the canvas begins 2 pixels left of the figure
        add a,a
        sub (hl)
        add a,a
        add a,a
        inc a
        ld (P_BX),a             ; -3, 1, 5 or 9: what lies outside the 16 bytes meets empty ones, or an outline that rim sets
        ld a,c
        rrca
        and 15                  ; picture line of the piece's first line
        ld b,a
        ld a,(iy+6)
        srl a                   ; line in the cell
        ld c,a
        ld a,b
        sub c
        inc a
        ld (P_CR),a
        ld b,a
        ld a,(CPY)
        sub b
        add a,32
        ld (P_Y),a
        ld a,(OPEN)
        or a
        call nz,behind          ; it covers the figures drawn before it
        push ix
        call find
        jr c,.full
        call paste
        pop ix
        jr .game                ; the game's own cell gets it as before
.full:  pop ix                  ; no canvas left: drawn as the game draws it
        jr .clean
.other: ld a,(OPEN)
        or a
        call nz,behind
.clean: push ix                 ; a piece that is no figure's: into the clean cell too
        call clean
        ld e,(iy+6)
        ld d,0
        add ix,de
        ld l,(iy+4)
        ld h,(iy+5)
        ld c,(iy+7)
.ml:    ld b,2
.mb:    inc h
        ld a,(hl)
        dec h
        and (ix+0)
        or (hl)
        ld (ix+0),a
        inc l
        inc ix
        djnz .mb
        inc l
        inc l
        dec c
        jr nz,.ml
        pop ix
.game:  R_OUT D_GAME
        pop bc
        pop hl
        jp SITE_PLOTTER_ENTRY
D_GAME  EQU -5           ; not-address: opcode fetches

; what the piece of node IY covers, out of the figures already in this cell
behind: ld hl,COV
        ld b,16
        xor a
.z:     ld (hl),a
        inc l
        djnz .z
        ld a,(iy+6)
        add a,COV & 0xFF
        ld c,a
        ld b,COV >> 8
        ld l,(iy+4)
        ld h,(iy+5)
        ld d,(iy+7)
.l:     call .b
        call .b
        inc l
        inc l
        dec d
        jr nz,.l
        jp cutall
.b:     inc h
        ld a,(hl)
        cpl
        dec h
        or (hl)
        ld (bc),a
        inc l
        inc c
        ret

; IX = the entry of the figure in hand; carry: none left. A new one gets an empty canvas
find:   ld de,ESIZE
        ld ix,ENT
        ld b,NENT
.same:  ld a,(ix+E_USED)        ; begun in this call: the same picture at the same place
        or a
        jr z,.ns
        ld a,(P_Y)
        cp (ix+E_Y)
        jr nz,.ns
        ld a,(P_COL)
        cp (ix+E_COL)
        jr nz,.ns
        ld a,(P_PIC)
        cp (ix+E_PIC)
        ret z
.ns:    add ix,de
        djnz .same
        ld ix,ENT
        ld b,NENT
.near:  ld a,(ix+E_USED)        ; one like it shown near by since the last call
        or a
        jr nz,.nn
        ld a,(ix+E_SHOWN)
        or a
        jr z,.nn
        ld a,(P_KIND)
        cp (ix+E_KIND)
        jr nz,.nn
        ld a,(P_COL)
        sub (ix+E_COL)
        add a,2
        cp 5
        jr nc,.nn
        ld a,(P_Y)
        sub (ix+E_OLDY)
        add a,16
        cp 33
        jr c,.new
.nn:    add ix,de
        djnz .near
        ld ix,ENT
        ld b,NENT
.free:  ld a,(ix+E_USED)
        or (ix+E_SHOWN)
        jr z,.new
        add ix,de
        djnz .free
        ld ix,ENT
        ld b,NENT
.any:   ld a,(ix+E_USED)
        or a
        jr z,.new
        add ix,de
        djnz .any
        scf
        ret
.new:   ld (ix+E_USED),1
        ld a,(P_KIND)
        ld (ix+E_KIND),a
        ld a,(P_Y)
        ld (ix+E_Y),a
        ld a,(P_COL)
        ld (ix+E_COL),a
        ld a,(P_PIC)
        ld (ix+E_PIC),a
        ld a,(P_OFF)
        ld (ix+E_OFF),a
        ld l,(ix+E_CAN)
        ld h,(ix+E_CAN+1)
        ld d,h
        ld e,l
        inc de
        ld (hl),0
        ld bc,CSIZE-1
        ldir
        or a
        ret

; the part of the picture that lies in this cell into the canvas of entry IX
paste:  ld a,(P_CR)
        ld (ix+E_CR),a
        ld a,(P_BX)
        ld (ix+E_BX),a
        ld a,(ix+E_OPEN)
        or a
        jr nz,.op
        ld (ix+E_OPEN),1
        ld hl,OPEN
        inc (hl)
.op:    call picture            ; HL = the picture
        ld a,(P_CR)
        or a
        jp p,.down
        add a,8                 ; lines
        ld c,0
        jr .n
.down:  ld c,a
        ld a,ROWS
        sub c
        cp 9
        jr c,.n
        ld a,8
.n:     push af
        ld e,c                  ; line x 16 + the byte
        ld d,CROW
        mul d,e
        ld a,(P_BX)
        add a,3
        add de,a
        add de,-3
        add hl,de
        ex de,hl
        ld c,(ix+E_CAN)
        ld b,(ix+E_CAN+1)
        add hl,bc
        ex de,hl                ; HL = picture, DE = canvas
        pop af
.row:   DUP 8
        ldi
        EDUP
        add hl,8
        add de,8
        dec a
        jr nz,.row
        ret
; HL = picture of entry IX. A, DE lost
picture:
        ld a,(ix+E_PIC)
        add a,a
        ld l,a
        ld h,0
        add hl,PTAB
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret

; ---- every canvas to the screen -----------------------------------------------------------------------------------------
commit: ld ix,ENT
        ld b,NENT
.up:    push bc
        ld a,(ix+E_USED)
        or a
        jr z,.nu
        ld a,(SITE_LOCAL_NODE_FREE)
        or a
        call z,fill
        call rim
        call upload
.nu:    ld de,ESIZE
        add ix,de
        pop bc
        djnz .up
        ld ix,ENT
        ld bc,NENT * 256
.sw:    push bc
        ld a,(ix+E_USED)
        or a
        jr nz,.go
        ld a,(ix+E_SHOWN)
        or a
        jr z,.next
        call touched            ; not drawn in this call: it stands on the screen until one of its cells is built anew
        jr nc,.next
.go:    call switch
.next:  ld (ix+E_USED),0
        ld (ix+E_OPEN),0
        pop bc
        ld a,(ix+E_SHOWN)
        add a,c
        ld c,a
        ld de,ESIZE
        add ix,de
        djnz .sw
        ld a,c
        ld (NSHOWN),a
        xor a
        ld (OPEN),a
        ld a,T_OUT
        jp hlib_debt_close
T_OUT   EQU 14          ; not-address: 1/16 lines: the entry's and the way out's own instructions

; The game's list holds 30 nodes; when it is full the last pieces are dropped, and the cells they were for keep the picture they
; have. The cells of the figure of entry IX that were not built in this call: its picture whole
fill:   ld a,(ix+E_OFF)
        add a,a
        add a,a
        neg
        inc a
        ld (P_BX),a
        ld a,(ix+E_COL)
        sub 4
        sub (ix+E_OFF)          ; its first cell's column on the screen (8 pixels)
        call .col
        ld a,(P_BX)
        add a,8
        ld (P_BX),a
        ld a,(ix+E_COL)
        sub 2
        sub (ix+E_OFF)
.col:   cp 32
        ret nc                  ; outside the room
        ld c,a
        ld a,(ix+E_Y)           ; line + 31
        inc a
        and 7
        neg
        inc a
        ld (P_CR),a             ; the canvas line of the first cell's first line
.cell:  ld a,(P_CR)
        add a,(ix+E_Y)
        sub 32                  ; the cell's first line on the screen
        cp 192
        jr nc,.next
        push bc
        call missing
        pop bc
        push bc
        call z,paste
        pop bc
.next:  ld a,(P_CR)
        add a,8
        ld (P_CR),a
        cp ROWS-1
        jr c,.cell
        ret
; A = a cell's first line, C = its column (8 pixels). Z: a cell of the room that was not built in this call
missing:
        ld e,a
        and 0x38
        add a,a
        add a,a
        or c
        ld l,a                  ; its screen address, as the list has it
        ld a,e
        and 0xC0
        rrca
        rrca
        rrca
        or HW_SCREEN >> 8
        ld h,a
        ex de,hl
        ld hl,SITE_LOCAL_CELL_LIST
        ld a,(NCOPY)
        or a
        jr z,.map
        ld b,a
.l:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.built
.n:     inc hl
        djnz .l
.map:   ld a,d                  ; row x 128 + column x 8
        and 0x18
        ld h,a                  ; row 0, 8 or 16
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or h
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,c
        add a,a
        add a,a
        add a,l
        ld l,a
        add hl,SITE_MAP_CELLS
        ld a,(hl)
        cp 0xFE                 ; not-address: not a cell of the room
        jr z,.built
        xor a
        ret
.built: or 1
        ret

; carry: a cell built in this call lies under the figure of entry IX
touched:
        ld a,(NCOPY)
        or a
        ret z
        ld b,a
        ld a,(ix+E_COL)
        sub 4
        ld c,a                  ; its first column (8 pixels)
        ld a,(ix+E_OLDY)
        sub 31
        ld e,a                  ; its first line
        ld a,4
        sub (ix+E_OFF)
        ld d,a                  ; its columns
        ld hl,SITE_LOCAL_CELL_LIST
.l:     push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        and 31
        sub c                   ; the cell's column in the figure: -1 up to its last
        inc a
        dec a
        jp m,.neg
        cp d
        jr c,.y
        jr .no
.neg:   inc a
        jr nz,.no
.y:     ld a,l                  ; the cell's first line
        and 0xE0
        rrca
        rrca
        ld l,a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        add a,l
        sub e
        add a,7
        cp 16+7
        jr nc,.no
        pop hl
        ret                     ; carry
.no:    pop hl
        inc hl
        inc hl
        djnz .l
        or a
        ret

; the outline's pixels in cells no piece touches: shown beside a visible pixel of the figure's own edge
rim:    ld a,(ix+E_Y)
        inc a
        and 7
        jr nz,.side             ; the figure's first line is no cell's first line
        call picture
        ld e,(ix+E_CAN)
        ld d,(ix+E_CAN+1)
        push hl
        push de
        ld bc,CROW
        call .line              ; canvas line 0 beside line 1
        pop de
        pop hl
        add hl,(ROWS-1) * CROW
        add de,(ROWS-1) * CROW
        ld bc,-CROW
        call .line              ; line 17 beside line 16
.side:  call picture
        add hl,CROW
        ld e,(ix+E_CAN)
        ld d,(ix+E_CAN+1)
        add de,CROW
        ld b,ROWS-2
        bit 0,(ix+E_OFF)
        jr nz,.right
.l:     inc de                  ; the figure starts with its cell: the outline to the left of its first pixel
        ld a,(de)
        dec de
        and 0xF0
        jr z,.l0
        ld a,(hl)
.l0:    ld (de),a
        add hl,CROW
        add de,CROW
        djnz .l
        ret
.right: add hl,13               ; its last pixel ends the cell: the outline to the right of it
        add de,12
.r:     ld a,(de)
        inc de
        and 0x0F
        jr z,.r0
        ld a,(hl)
.r0:    ld (de),a
        add hl,CROW
        add de,CROW-1
        djnz .r
        ret
; HL = picture line, DE = the same canvas line, BC = the way to the line beside it
.line:  ld iyl,CROW
.b:     push hl
        ld h,d
        ld l,e
        add hl,bc
        ld a,(hl)
        pop hl
        push bc
        ld c,0
        ld b,a
        and 0xF0
        jr z,.lo
        ld c,0xF0
.lo:    ld a,b
        and 0x0F
        jr z,.m
        ld a,0x0F
.m:     or c
        and (hl)
        ld (de),a
        pop bc
        inc hl
        inc de
        dec iyl
        jr nz,.b
        ret

; the canvas of entry IX to the pattern set no sprite shows, which is the one to show from now on
upload: ld a,(ix+E_SET)
        xor 2
        ld (ix+E_SET),a
        add a,(ix+E_SLOT)
        push af
        ld l,(ix+E_CAN)
        ld h,(ix+E_CAN+1)
        push hl
        call .strip
        pop hl
        add hl,8
        pop af
        inc a
.strip: ld bc,0x303B            ; not-address: the sprite slot port
        out (c),a
        ld c,0x5B               ; the pattern port
        ld e,ROWS
.l:     DUP 8
        outi
        EDUP
        add hl,8
        dec e
        jr nz,.l
        ret

; the four sprites of entry IX as it is now (E_USED 0: off), while the beam is not on their lines
switch: ld b,0xC0               ; attribute 3: shown, five bytes
        ld a,(ix+E_USED)
        or a
        jr nz,.on
        ld b,0x40               ; off: as it stands, not shown
        ld a,(ix+E_OLDY)
        ld (ix+E_Y),a
.on:    ld a,b
        ld (.shown+1),a
        ld a,(ix+E_COL)         ; x = 8 x column, less 2
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        dec hl
        dec hl
        ld a,(ix+E_KIND)
        add a,kinds & 0xFF
        ld e,a
        ld d,kinds >> 8
        ld a,(de)
        ld c,a                  ; palette offset
        ld a,(ix+E_SLOT)
        add a,(ix+E_SET)
.shown: or 0xC0
        ld b,a
        ld de,ABUF
        call .pair
        add hl,16
        inc b
        call .pair
        ld a,(ix+E_OLDY)
        ld l,a
        ld a,(ix+E_SHOWN)
        or a
        ld a,(ix+E_Y)
        jr nz,.old
        ld l,a
.old:   cp l                    ; the lines of both places: A = the lower, L = the higher number
        jr c,.lo
        ld h,a
        ld a,l
        ld l,h
.lo:    sub 35                  ; three lines before the first
        jr nc,.lo1
        xor a
.lo1:   ld h,a
        ld a,l
        sub 32-ROWS-1
        ld l,a
        ld de,0
.beam:  push hl                 ; H = first line, L = last line
        push de
        call hlib_line
        ld a,h
        ld b,l
        pop de
        pop hl
        or a
        jr z,.top
        ld a,h                  ; line 256 and up: only a figure at the top, just before the frame's end
        or a
        jr nz,.go
        ld a,b
        cp 308-256
        jr c,.go
        jr .wait
.top:   ld a,b
        cp h
        jr c,.go
        cp l
        jr nc,.go
.wait:  dec de
        ld a,d
        or e
        jr nz,.beam             ; no line counter: give up
.go:    ld a,(ix+E_SLOT)        ; four sprites a figure, four pattern slots a figure
        ld bc,0x303B            ; not-address: the sprite slot port
        out (c),a
        ld hl,ABUF
        ld bc,20 * 256 + 0x57   ; the attribute port
        otir
        ld a,(ix+E_USED)
        ld (ix+E_SHOWN),a
        ld a,(ix+E_Y)
        ld (ix+E_OLDY),a
        ret
; two sprites, one below the other: HL = x, B = 0xC0 + slot, C = palette offset, DE = buffer
.pair:  ld a,(ix+E_Y)
        push af
        call .one
        ld a,0x40               ; the slot's second half
        ld (.half+1),a
        pop af
        add a,16
        call .one
        xor a
        ld (.half+1),a
        ret
.one:   push af
        ld a,l
        ld (de),a
        inc de
        pop af
        ld (de),a
        inc de
        ld a,h
        and 1
        or c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
.half:  ld a,0
        or 0x80                 ; a 4-bit pattern
        ld (de),a
        inc de
        ret

; HL = a routine of go: run at 28 MHz, the caller's speed given back
p_go:   HLIB_SPEED_IN_SP
        call .hl
        HLIB_SPEED_OUT_SP
        ret
.hl:    jp (hl)

; ---- sprites off --------------------------------------------------------------------------------------------------------
p_hide: ld a,(NSHOWN)
        or a
        ret z
sprites_off:
        ld a,NENT * 4 - 1
.s:     nextreg 0x34,a
        nextreg 0x38,0x40       ; not shown
        dec a
        jp p,.s
        ld hl,ENT + E_USED
        ld de,ESIZE - 1
        ld b,NENT
.e:     ld (hl),0
        inc hl
        ld (hl),0
        add hl,de
        djnz .e
        xor a
        ld (NSHOWN),a
; the whole window
window: nextreg 0x1C,2          ; sprite clip index reset
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        nextreg 0x19,191
        ret
; the room's painter: C = rows left, the one just painted included (go has it on the stack)
p_row:  ld a,(NSHOWN)
        or a
        ret z
        ld hl,12
        add hl,sp
        ld c,(hl)
        dec c
        jr z,sprites_off
        inc c
        ld a,25
        sub c
        add a,a
        add a,a
        add a,a
        jr window

; a character was printed: its cell out of the figures
p_char: ld a,(NSHOWN)
        or a
        ret z
        ld a,(s_ch)
        cp 32
        ret c
        ld a,(HW_SYSVARS + 0x3C)     ; not-address: TV_FLAG
        rrca
        ret c                   ; the lower screen
        ld hl,(HW_SYSVARS + 0x84)    ; not-address: DF_CC
        dec hl                  ; the cell just printed
        ld a,l
        and 31
        ld (P_COL),a
        ld a,l
        and 0xE0
        ld l,a
        ld a,h
        and 0x18
        ld h,a                  ; line: third x 64 + row x 8
        ld a,l
        rrca
        rrca
        ld l,a
        ld a,h
        add a,a
        add a,a
        add a,a
        add a,l
        add a,32
        ld (P_Y),a
        push ix
        push iy
        ld ix,ENT
        ld b,NENT
.e:     push bc
        ld a,(ix+E_SHOWN)
        or a
        call nz,.fig
        ld de,ESIZE
        add ix,de
        pop bc
        djnz .e
        pop iy
        pop ix
        ret
.fig:   ld a,(P_Y)
        sub (ix+E_OLDY)
        ld b,a                  ; canvas line of the character's first
        add a,7
        cp ROWS + 7
        ret nc
        ld a,(P_COL)            ; canvas byte of its first pixel: 4 x (column - column of the figure) + 1
        add a,a
        add a,a
        ld c,a
        ld a,(ix+E_COL)
        sub 4
        add a,a
        add a,a
        neg
        add a,c
        inc a
        ld c,a
        add a,3
        cp CROW + 3
        ret nc
        ld d,8
.row:   ld a,b
        cp ROWS
        jr nc,.nr
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+E_CAN)
        add a,l
        ld l,a
        ld a,(ix+E_CAN+1)
        adc a,h
        ld h,a
        ld e,4
        push bc
.byte:  ld a,c
        cp CROW
        jr nc,.nb
        push hl
        add hl,a
        ld (hl),0
        pop hl
.nb:    inc c
        dec e
        jr nz,.byte
        pop bc
.nr:    inc b
        dec d
        jr nz,.row
        call upload
        ld (ix+E_USED),1
        call switch
        ld (ix+E_USED),0
        ret

kinds:  DB 7 << 4, 2 << 4, 3 << 4       ; the colour of craft, enemy, jewel (made by the build), ink + 8 x bright

HLIB_PACE_NL EQU 312    ; not-address: lines a frame
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- start-up: palette, sprites off, sprite layer on --------------------------------------------------------------------
        ORG 0xD000      ; not-address: the loader stub's setup origin, outside the game's memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     nextreg 0x41,0          ; index 0: transparent
        ld a,(hl)
        nextreg 0x41,a          ; index 1: the figure's one colour (palette offset = ink + 8 x bright)
        inc hl
        nextreg 0x41,0          ; index 2: black inside the figure
        nextreg 0x41,0          ; index 3: the outline, black
        push hl
        ld hl,paints
        ld b,12
.p:     ld a,(hl)               ; indexes 4-15: the paint colours, the same in every row
        nextreg 0x41,a
        inc hl
        djnz .p
        pop hl
        dec d
        jr nz,.k
        nextreg 0x4B,0          ; transparent index 0
        ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        ld h,NENT * 4           ; the patterns the figures use, empty: lines 18-31 stay so
        ld bc,0x005B            ; not-address: the pattern port
.pat:   out (c),a
        djnz .pat
        dec h
        jr nz,.pat
        ld bc,0x303B            ; not-address: the sprite slot port; every sprite off, the second of each pair on its slot's second half
        out (c),a
        ld d,64
.hd:    ld hl,off
        ld bc,10 * 256 + 0x57   ; the attribute port
        otir
        dec d
        jr nz,.hd
        nextreg 0x1C,2          ; sprite clip index reset
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA
        ret
off:    DB 0,0,0,0x40,0x80, 0,0,0,0x40,0xC0
; RRRGGGBB of ink + 8 x bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
; the paint colours of indexes 4-15: red, green, cyan, yellow, white, then bright blue to bright white
paints: DB 0xA0,0x14,0x16,0xB4,0xB6,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "spindizzy_ram.bin",0xB180,ram_end-0xB180       ; not-address: the entries, as above
        SAVEBIN "spindizzy_page.bin",0x0800,page_end-0x0800
        SAVEBIN "spindizzy_setup.bin",0xD000,setup_end-0xD000   ; not-address: the setup origin, as above

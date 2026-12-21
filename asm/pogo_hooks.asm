; Pogo (Ocean, 1984, 48K) - every figure a hardware sprite over the game's own XOR pixels
; (patch.xor-overlay-keep-ula). Facts: games/pogo.md; sites: docs/sites/pogo.json.
;
; One routine draws every moving figure: plotter.entry XORs the graphic DE (B rows of C bytes) at byte column H >> 3,
; line L. Moves are XOR delta images (one graphic = the old pose XOR the new one), so a figure is the XOR sum of the
; graphics drawn for it, never one graphic: each figure keeps its own XOR layer. A draw joins the layer of its class
; (the caller's return address: player, enemy, object, list) whose content box it touches, else starts a new layer.
; A layer is a window of WC x WR bytes (screen bytes, rows), placed at (column - 1, line - 9) when it starts and
; moved (content kept, what falls out counted) when a draw does not fit. An empty layer ends its figure.
; Each figure: 4 sprites of 16 x 16 (4-bit), a 32 x 32 square 4 pixels left of its first content column and one
; line above its first content row; ink pixels in the ink of the colour cell under the content's middle (palette
; offset ink + 8 x BRIGHT), a 1-pixel outline from the shape in that cell's paper (pattern index 8 + paper; option
; byte v_outl, the shared NXC option `No figure outlines` clears it). Sprites in layer order (a later layer in
; front). Each layer has two pattern sets used in turn, so a shown sprite's pattern is never rewritten.
; The hook does the layer work first, then runs the plotter's own rows (pl_go, a copy whose row loop stays in it).
; The level start (screen.clear) hides every sprite and empties every layer. State: Next page SPAGE at slot 6
; while a hook runs (the ROM's IM 1 handler never touches slot 6; a graphic the game keeps in slot 6 is read with
; the game's page put back for each byte). All hooks: alt ROM image 1, the stack only, 28 MHz inside, the
; caller's speed back on the way out.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half, built empty)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
NLIVE   EQU 8                   ; not-address: figures (layers) at most
WC      EQU 5                   ; not-address: window bytes a row
WR      EQU 40                  ; not-address: window rows
WSIZE   EQU 200                 ; not-address: WC x WR
MAXB    EQU 40                  ; not-address: rows of a draw the layers take (more: counted, not taken)
CROWS   EQU 30                  ; not-address: content rows a 32 x 32 square shows
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
SATP    EQU 0x57                ; not-address: the sprite attribute upload port
; the state page as seen at slot 6 (not-address: offsets in our own page)
ST      EQU 6*0x2000            ; not-address: slot 6's first byte
V_N     EQU ST+0                ; not-address: layers in the order list
V_PG    EQU ST+1                ; not-address: the game's page of slot 6
V_OVF   EQU ST+2                ; not-address: draws with no free layer (a count)
V_BIG   EQU ST+3                ; not-address: layers wider or taller than a square (a count)
V_LOST  EQU ST+4                ; not-address: layer bytes lost by a window move (a count)
V_HI    EQU ST+5                ; not-address: sprites shown by the last paint
V_K     EQU ST+6                ; not-address: the layer in work
V_CLS   EQU ST+7                ; not-address: the draw's class
V_COL   EQU ST+8                ; not-address: the draw's byte column
V_Y     EQU ST+9                ; not-address: the draw's first line
V_B     EQU ST+10               ; not-address: the draw's rows
V_RMIN  EQU ST+11               ; not-address: content box in the window: rows and columns
V_RMAX  EQU ST+12               ; not-address
V_CMIN  EQU ST+13               ; not-address
V_CMAX  EQU ST+14               ; not-address
V_ODD   EQU ST+15               ; not-address: draws the layers do not take (C not 3, rows 0 or over MAXB, column 30 up)
V_CS    EQU ST+16               ; not-address: the square's first window column
V_NR    EQU ST+17               ; not-address: the square's content rows
V_DC    EQU ST+18               ; not-address: the draw's column in the window
V_DR    EQU ST+19               ; not-address: the draw's row in the window
V_PAP   EQU ST+20               ; not-address: the paper of the layer's colour cell
V_WB    EQU ST+21               ; not-address: 2 bytes: a window's address (the window move)
V_T     EQU ST+23               ; not-address: a byte in the window move
ORDER   EQU ST+0x20             ; not-address: NLIVE layer numbers, first = back
REC     EQU ST+0x30             ; not-address: NLIVE x 16 (fields R_*)
GBUF    EQU ST+0xB0             ; not-address: the draw's graphic, MAXB x 3
WIN     EQU ST+0x200            ; not-address: NLIVE x WSIZE windows
TMPW    EQU ST+0x840            ; not-address: a window being moved
IMG     EQU ST+0x920            ; not-address: 32 rows x 4: the square's pixels (a clear row before and after)
MSK     EQU ST+0x9B0            ; not-address: 32 rows x 4: the pixels and their ring
PCODE   EQU ST+0xC00            ; not-address: the page's code
R_USED  EQU 0                   ; not-address: record fields
R_CLS   EQU 1                   ; not-address
R_C0    EQU 2                   ; not-address: the window's first screen column (wraps: 255 = -1)
R_Y0    EQU 3                   ; not-address: the window's first line (wraps)
R_BX0   EQU 4                   ; not-address: content box, screen columns and lines
R_BY0   EQU 5                   ; not-address
R_BX1   EQU 6                   ; not-address
R_BY1   EQU 7                   ; not-address
R_PAL   EQU 8                   ; not-address: palette offset (ink + 8 x BRIGHT)
R_SET   EQU 9                   ; not-address: pattern set shown (0 / 1)
R_XL    EQU 10                  ; not-address: sprite X of the square (border included), bit 8 in R_XH
R_XH    EQU 11                  ; not-address
R_SY    EQU 12                  ; not-address: sprite Y of the square

        ORG 0x386E
; ---- plotter.entry: PUSH DE / CALL local.screen.addr -> JP e_pl / NOP -------------------------------------------
; stack after save: +0 slot page, +2 speed, +4 IY, +6 IX, +8 BC', +10 DE', +12 HL', +14 DE, +16 BC, +18 AF, +20 HL,
; +22 the plotter's return address
e_pl:   call save
        ld ix,0
        add ix,sp
        call work
        call rest
pl_go:  push de                 ; the plotter's own rows (a copy: its row loop comes back here, not to the hook)
        call SITE_LOCAL_SCREEN_ADDR
        ex de,hl
        ex (sp),hl
        push bc
pl_r:   ld a,(de)
        xor (hl)
        ld (de),a
        inc de
        inc hl
        dec c
        jr nz,pl_r
        ex de,hl
        pop bc
        pop hl
        inc l
        djnz pl_go
        ret

; ---- screen.clear: LD HL,screen -> JP e_clr ----------------------------------------------------------------------
e_clr:  call save
neg_clr:
        call clr
        call rest
        ld hl,HW_SCREEN         ; the displaced LD HL,screen
        jp SITE_LOCAL_SCREEN_CLEAR_BODY

; save: every register, the caller's speed, then 28 MHz and the state page at slot 6. Flags kept until the push.
save:   ex (sp),hl
        push af
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
        HLIB_SPEED_IN_SP
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        jp (hl)
; rest: the game's page and the caller's speed back, every register as save found it.
rest:   pop hl
        pop af
        nextreg SSLOT,a
neg_spd:
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret

; rdimg: B rows of 3 bytes from DE (game memory) to GBUF -> Z when every byte is 0. Runs here: slot 6 may be paged.
rdimg:  ld hl,GBUF
        ld a,b
        add a,a
        add a,b
        ld b,a
        ld c,0
rd_l:   ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_s
        ld a,(de)
rd_w:   ld (hl),a
        or c
        ld c,a
        inc hl
        inc de
        djnz rd_l
        ld a,c
        or a
        ret
rd_s:   ld a,(V_PG)             ; the graphic lies in slot 6: the game's page back for this byte
        nextreg SSLOT,a
        ld a,(de)
        nextreg SSLOT,SPAGE
        jr rd_w

; the plotter's callers by return address: 1 player, 2 enemies, 3 the object, 4 the list (anything else: 0)
ctab:   dw SITE_LOCAL_RET_PLAYER_WALK
        db 1
        dw SITE_LOCAL_RET_PLAYER_WALK_END
        db 1
        dw SITE_LOCAL_RET_PLAYER_POSE_OFF
        db 1
        dw SITE_LOCAL_RET_PLAYER_POSE_ON
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND_TOP1
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND_TOP2
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND_TOP3
        db 1
        dw SITE_LOCAL_RET_PLAYER_START
        db 1
        dw SITE_LOCAL_RET_ENEMY_OFF
        db 2
        dw SITE_LOCAL_RET_ENEMY_ON
        db 2
        dw SITE_LOCAL_RET_OBJECT_OFF
        db 3
        dw SITE_LOCAL_RET_OBJECT_ON
        db 3
        dw SITE_LOCAL_RET_OBJECT_END_A
        db 3
        dw SITE_LOCAL_RET_OBJECT_END_B
        db 3
        dw SITE_LOCAL_RET_LIST_OFF
        db 4
        dw SITE_LOCAL_RET_LIST_ON
        db 4
        dw 0

v_outl: db 0xFF                 ; the outline option: 0xFF on (default), 0 = `No figure outlines`
rom_end:

; ---- the state page's own code (Next page SPAGE, seen at slot 6 while a hook runs; built into the page) ---------
        ORG PCODE
; work: the draw at the hook's entry (IX = save's frame) joins its figure's layer; that figure's sprites rebuilt.
work:   ld a,(ix+16)            ; C: bytes a row
        cp 3
        jp nz,wk_odd
        ld a,(ix+17)            ; B: rows
        or a
        jp z,wk_odd
        cp MAXB+1
        jp nc,wk_odd
        ld (V_B),a
        ld c,a
        ld a,(ix+20)            ; L: the first line
        ld (V_Y),a
        add a,c
        jp c,wk_odd
        ld a,(ix+21)            ; H: x pixel
        rrca
        rrca
        rrca
        and 31
        cp 30
        jp nc,wk_odd
        ld (V_COL),a
        ld l,(ix+22)
        ld h,(ix+23)
        call cls
        ld (V_CLS),a
        ld e,(ix+14)
        ld d,(ix+15)
        ld a,(V_B)
        ld b,a
        call rdimg
        ret z                   ; an empty graphic changes no pixel
        call find
        jr nc,wk_f
        ld hl,V_OVF
        inc (hl)
        ret
wk_f:   call fit
        call wptr               ; HL = the window
        ld a,(V_DR)
        ld e,a
        ld d,0
        ld b,d
        ld c,e
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,bc               ; dr x 5
        ld a,(V_DC)
        ld c,a
        add hl,bc
        add hl,de
        ld de,GBUF
        ld a,(V_B)
        ld b,a
        ld a,(V_Y)
        ld c,a
wk_x:   ld a,c
        cp 192                  ; a row below the screen (the original's store lands in the colours): not a pixel
        jr nc,wk_s
        ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        jr wk_n
wk_s:   inc de
        inc de
        inc de
        inc hl
        inc hl
        inc hl
wk_n:   inc hl
        inc hl
        inc c
        djnz wk_x
        call scan
        jr nz,wk_b
        ld (iy+R_USED),0        ; the layer is empty: the figure is gone
        call remove
        jp paint
wk_b:   call box
        call colour
        call image
        call build
        jp paint
wk_odd: ld hl,V_ODD
        inc (hl)
        ret

; cls: HL = return address -> A = class (0: not in the table).
cls:    ld de,ctab
cl_l:   ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        ld b,a
        inc de
        or c
        ret z
        ld a,c
        cp l
        jr nz,cl_n
        ld a,b
        cp h
        jr nz,cl_n
        ld a,(de)
        ret
cl_n:   inc de
        jr cl_l

; recp: A = layer -> IY its record. A kept.
recp:   push de
        push af
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld iy,REC
        add iy,de
        pop af
        pop de
        ret

; wptr: HL = window of layer V_K.
wptr:   push de
        push bc
        ld hl,WIN
        ld de,WSIZE
        ld a,(V_K)
        or a
        jr z,wp_e
        ld b,a
wp_l:   add hl,de
        djnz wp_l
wp_e:   pop bc
        pop de
        ret

; find: the layer of the draw's class whose content box touches the draw (first in order), else a new one.
; -> IY, V_K; carry: no free layer.
find:   ld a,(V_N)
        or a
        jr z,fd_new
        ld b,a
        ld hl,ORDER
fd_l:   ld a,(hl)
        call recp
        ld a,(V_CLS)
        cp (iy+R_CLS)
neg_find:
        jr nz,fd_n
        ld a,(V_COL)
        add a,2
        cp (iy+R_BX0)
        jr c,fd_n               ; the draw ends left of the box
        ld a,(iy+R_BX1)
        ld c,a
        ld a,(V_COL)
        cp c
        jr z,fd_1
        jr nc,fd_n              ; the draw starts right of the box
fd_1:   ld a,(V_Y)
        ld c,a
        ld a,(V_B)
        dec a
        add a,c
        cp (iy+R_BY0)
        jr c,fd_n               ; the draw ends above the box
        ld a,(iy+R_BY1)
        cp c
        jr c,fd_n               ; the box ends above the draw
        ld a,(hl)
        ld (V_K),a
        or a                    ; found: carry clear
        ret
fd_n:   inc hl
        djnz fd_l
fd_new: ld iy,REC
        ld b,NLIVE
        ld c,0
fd_f:   ld a,(iy+R_USED)
        or a
        jr z,fd_g
        ld de,16
        add iy,de
        inc c
        djnz fd_f
        scf
        ret
fd_g:   ld a,c
        ld (V_K),a
        ld (iy+R_USED),1
        ld a,(V_CLS)
        ld (iy+R_CLS),a
        ld a,(V_COL)
        dec a
        ld (iy+R_C0),a
        ld a,(V_Y)
        sub 9
        ld (iy+R_Y0),a
        ld (iy+R_SET),0
        ld a,(V_N)
        ld e,a
        ld d,0
        ld hl,ORDER
        add hl,de
        ld (hl),c
        inc a
        ld (V_N),a
        or a
        ret

; fit: the draw's place in the window (V_DC, V_DR); a draw that does not fit moves the window first.
fit:    ld a,(V_COL)
        sub (iy+R_C0)
        cp WC-2
        jr nc,ft_m
        ld (V_DC),a
        ld a,(V_Y)
        sub (iy+R_Y0)
        ld (V_DR),a
        ld c,a
        ld a,(V_B)
        add a,c
        jr c,ft_m
        cp WR+1
        ret c
ft_m:   call wptr               ; move: the old window to TMPW, the window cleared
        push hl
        ld de,TMPW
        ld bc,WSIZE
        ldir
        pop hl
        push hl
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,WSIZE-1
        ldir
        ld a,(V_COL)            ; the new window
        dec a
        ld e,a
        ld a,(iy+R_C0)
        sub e
        ld (V_DC),a             ; columns the content moves right
        ld (iy+R_C0),e
        ld a,(V_Y)
        sub 9
        ld e,a
        ld a,(iy+R_Y0)
        sub e
        ld (V_DR),a             ; rows the content moves down
        ld (iy+R_Y0),e
        pop de                  ; DE = the window
        ld (V_WB),de
        ld hl,TMPW
        ld b,0                  ; b = old row
ft_r:   ld c,0                  ; c = old column
ft_c:   ld a,(hl)
        or a
        jr z,ft_n
        ld (V_T),a
        ld a,(V_DR)
        add a,b
        cp WR
        jr nc,ft_l
        push hl
        push bc
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de               ; new row x 5
        ld a,(V_DC)
        add a,c
        cp WC
        jr nc,ft_x
        ld e,a
        ld d,0
        add hl,de
        ld de,(V_WB)
        add hl,de
        ld a,(V_T)
        ld (hl),a
        pop bc
        pop hl
        jr ft_n
ft_x:   pop bc
        pop hl
ft_l:   push hl
        ld hl,V_LOST
        inc (hl)
        pop hl
ft_n:   inc hl
        inc c
        ld a,c
        cp WC
        jr nz,ft_c
        inc b
        ld a,b
        cp WR
        jr nz,ft_r
        ld a,(V_COL)            ; the draw in the new window
        sub (iy+R_C0)
        ld (V_DC),a
        ld a,(V_Y)
        sub (iy+R_Y0)
        ld (V_DR),a
        ret

; scan: the window's content box (V_RMIN..V_RMAX, V_CMIN..V_CMAX) -> NZ when the layer holds a pixel.
scan:   call wptr
        ld a,0xFF
        ld (V_RMIN),a
        ld (V_CMIN),a
        xor a
        ld (V_RMAX),a
        ld (V_CMAX),a
        ld b,0
sc_r:   ld c,0
sc_c:   ld a,(hl)
        or a
        jr z,sc_n
        ld a,(V_RMIN)
        cp 0xFF
        jr nz,sc_1
        ld a,b
        ld (V_RMIN),a
sc_1:   ld a,b
        ld (V_RMAX),a
        ld a,(V_CMIN)
        cp c
        jr c,sc_2
        ld a,c
        ld (V_CMIN),a
sc_2:   ld a,(V_CMAX)
        cp c
        jr nc,sc_n
        ld a,c
        ld (V_CMAX),a
sc_n:   inc hl
        inc c
        ld a,c
        cp WC
        jr nz,sc_c
        inc b
        ld a,b
        cp WR
        jr nz,sc_r
        ld a,(V_RMIN)
        inc a                   ; 0xFF (none) -> Z
        ret

; box: the content box in screen columns and lines; the square's first column (V_CS) and rows (V_NR); its place.
box:    ld a,(iy+R_C0)
        ld c,a
        ld a,(V_CMIN)
        add a,c
        ld (iy+R_BX0),a
        ld a,(V_CMAX)
        add a,c
        ld (iy+R_BX1),a
        ld a,(iy+R_Y0)
        ld c,a
        ld a,(V_RMIN)
        add a,c
        ld (iy+R_BY0),a
        ld a,(V_RMAX)
        add a,c
        ld (iy+R_BY1),a
        ld a,(V_CMIN)
        cp WC-2
        jr c,bx_1
        ld a,WC-3
bx_1:   ld (V_CS),a
        ld c,a
        ld a,(V_CMAX)
        sub c
        cp 3
        jr c,bx_2
        ld hl,V_BIG
        inc (hl)
bx_2:   ld a,(V_RMIN)
        ld c,a
        ld a,(V_RMAX)
        sub c
        inc a
        cp CROWS+1
        jr c,bx_3
        ld hl,V_BIG
        inc (hl)
        ld a,CROWS
bx_3:   ld (V_NR),a
        ld a,(V_CS)             ; sprite X = (column) x 8 - 4 + 32
        add a,(iy+R_C0)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,28
        add hl,de
        ld (iy+R_XL),l
        ld a,h
        and 1
        ld (iy+R_XH),a
        ld a,(iy+R_Y0)          ; sprite Y = first content line - 1 + 32
        ld c,a
        ld a,(V_RMIN)
        add a,c
        add a,31
        ld (iy+R_SY),a
        ret

; colour: the colour cell under the content's middle -> R_PAL (ink + 8 x BRIGHT); C = paper.
colour: ld a,(iy+R_BX0)
        add a,(iy+R_BX1)
        rra
        and 31
        ld e,a
        ld a,(iy+R_BY1)
        sub (iy+R_BY0)
        srl a
        add a,(iy+R_BY0)
        jr c,co_c
        cp 192
        jr c,co_o
co_c:   ld a,191
co_o:   and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld d,0
        add hl,de
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        ld c,a
neg_ink:
        and 7
        bit 6,c
        jr z,co_b
        or 8
co_b:   ld (iy+R_PAL),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        ld (V_PAP),a
        ret

; image: the square's pixels: IMG row 1 + k = window row V_RMIN + k, columns V_CS .. + 2, 4 pixels in.
image:  ld hl,IMG-4
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,34*4-1
        ldir
        call wptr
        ld a,(V_RMIN)
        ld e,a
        ld d,0
        ld b,d
        ld c,e
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,bc
        add hl,de
        ld a,(V_CS)
        ld c,a
        ld b,0
        add hl,bc               ; HL = the first content byte
        ld de,IMG+4
        ld a,(V_NR)
        ld b,a
im_l:   push bc
        ld a,(hl)               ; c0 c1 c2 -> c0 >> 4, c0 << 4 | c1 >> 4, c1 << 4 | c2 >> 4, c2 << 4
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld h,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld (de),a
        inc de
        ld a,h
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or h
        ld (de),a
        inc de
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,b
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or h
        ld (de),a
        inc de
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        ld (de),a
        inc de
        pop hl
        inc hl
        inc hl                  ; the next window row (5 bytes on)
        pop bc
        djnz im_l
        ret

; build: MSK = the 3 x 3 grow of IMG; the 4 patterns of the layer's next set uploaded; the set swapped.
build:  ld ix,IMG
        ld hl,MSK
        ld b,32
bd_m:   push bc
        ld a,(ix-4)
        or (ix+0)
        or (ix+4)
        ld d,a
        ld a,(ix-3)
        or (ix+1)
        or (ix+5)
        ld e,a
        ld a,(ix-2)
        or (ix+2)
        or (ix+6)
        ld b,a
        ld a,(ix-1)
        or (ix+3)
        or (ix+7)
        ld c,a                  ; v = D E B C (32 pixels)
        ld a,d                  ; m0 = d | d << 1 | e >> 7 | d >> 1
        add a,a
        or d
        bit 7,e
        jr z,bm_0
        or 1
bm_0:   push bc
        ld b,a
        ld a,d
        srl a
        or b
        pop bc
        ld (hl),a
        inc hl
        ld a,e                  ; m1 = e | e << 1 | b >> 7 | e >> 1 | d << 7
        add a,a
        or e
        bit 7,b
        jr z,bm_1
        or 1
bm_1:   bit 0,d
        jr z,bm_2
        or 0x80
bm_2:   push bc
        ld b,a
        ld a,e
        srl a
        or b
        pop bc
        ld (hl),a
        inc hl
        ld a,b                  ; m2 = b | b << 1 | c >> 7 | b >> 1 | e << 7
        add a,a
        or b
        bit 7,c
        jr z,bm_3
        or 1
bm_3:   bit 0,e
        jr z,bm_4
        or 0x80
bm_4:   push de
        ld d,a
        ld a,b
        srl a
        or d
        pop de
        ld (hl),a
        inc hl
        ld a,c                  ; m3 = c | c << 1 | c >> 1 | b << 7
        add a,a
        or c
        bit 0,b
        jr z,bm_5
        or 0x80
bm_5:   push de
        ld d,a
        ld a,c
        srl a
        or d
        pop de
        ld (hl),a
        inc hl
        ld de,4
        add ix,de
        pop bc
        dec b
        jp nz,bd_m
        ld hl,0                 ; the outline nibble: 8 + paper, none with the option off
        ld a,(v_outl)
        or a
        jr z,bd_o
        ld a,(V_PAP)
        or 8
        ld l,a
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
bd_o:   ld a,(iy+R_SET)         ; the set not shown: (layer x 2 + set) x 4 patterns = 8-bit slot x 2
        xor 1
        ld (iy+R_SET),a
        ld c,a
        ld a,(V_K)
        add a,a
        add a,c
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld ix,IMG
        ld de,MSK
        call q_l
        ld ix,IMG
        ld de,MSK
        call q_r
        push ix
        push de
        call q_l
        pop de
        pop ix
        jp q_r

; q_l / q_r: 16 rows of the square's left / right half (bytes 0-1 / 2-3) from IX (pixels) and DE (ring).
q_l:    ld b,16
ql_l:   push bc
        ld c,(ix+0)
        ld a,(de)
        call emit8
        inc de
        ld c,(ix+1)
        ld a,(de)
        call emit8
        inc de
        inc de
        inc de
        ld bc,4
        add ix,bc
        pop bc
        djnz ql_l
        ret
q_r:    ld b,16
qr_l:   push bc
        inc de
        inc de
        ld c,(ix+2)
        ld a,(de)
        call emit8
        inc de
        ld c,(ix+3)
        ld a,(de)
        call emit8
        inc de
        ld bc,4
        add ix,bc
        pop bc
        djnz qr_l
        ret

; emit8: C = 8 figure pixels, A = 8 ring pixels -> 4 pattern bytes (H = outline nibble high, L = low). DE kept.
emit8:  push de
        ld e,a
        or c
        jr nz,e8_g
        out (PATP),a            ; 8 clear pixels
        out (PATP),a
        out (PATP),a
        out (PATP),a
        pop de
        ret
e8_g:   ld b,4
e8_l:   sla c
        jr nc,e8_a
        sla e
neg_pix:
        ld a,0x10
        jr e8_b
e8_a:   sla e
        ld a,0
        jr nc,e8_b
        ld a,h
e8_b:   sla c
        jr nc,e8_c
        sla e
        inc a
        jr e8_d
e8_c:   sla e
        jr nc,e8_d
        or l
e8_d:   out (PATP),a
        djnz e8_l
        pop de
        ret

; remove: layer V_K out of the order list.
remove: ld hl,ORDER
        ld a,(V_N)
        or a
        ret z
        ld b,a
rm_l:   ld a,(V_K)
        cp (hl)
        jr z,rm_f
        inc hl
        djnz rm_l
        ret
rm_f:   dec b
        jr z,rm_e
        ld d,h
        ld e,l
        inc hl
        ld c,b
        ld b,0
        ldir
rm_e:   ld hl,V_N
        dec (hl)
        ret

; clr: every layer emptied, every sprite hidden.
clr:    ld hl,WIN
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,NLIVE*WSIZE-1
        ldir
        ld hl,REC
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,NLIVE*16-1
        ldir
        xor a
        ld (V_N),a
        ; falls into paint

; paint: the order list on sprites 4p .. 4p+3 (a later layer in front), streamed through the attribute port; the
; sprites shown before after them hidden.
paint:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
        or a
        jr z,pt_h
        ld b,a
        ld hl,ORDER
pt_l:   push bc
        push hl
        ld a,(hl)
        call recp
        call pent
        pop hl
        pop bc
        inc hl
        djnz pt_l
pt_h:   ld a,(V_N)
        add a,a
        add a,a
        ld c,a                  ; 4n: the first sprite no layer uses
        ld a,(V_HI)
        sub c
        jr z,pt_e
        jr c,pt_e
        ld b,a
        ld a,c
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        xor a
pt_hl:  out (SATP),a            ; 4 bytes, attribute 3 = 0: hidden
        out (SATP),a
        out (SATP),a
        out (SATP),a
        djnz pt_hl
pt_e:   ld a,c
        ld (V_HI),a
        ret

; pent: layer IY on the next 4 sprites of the stream: 2 x 2 blocks of 16 x 16 at its square.
pent:   ld a,(hl)               ; HL: the layer's entry in the order list
        add a,a
        add a,(iy+R_SET)
        add a,a
        add a,a
        ld d,a                  ; the shown set's first 4-bit pattern
        ld a,(iy+R_PAL)
        add a,a
        add a,a
        add a,a
        add a,a
        or (iy+R_XH)
        ld h,a                  ; attribute 2: palette offset, X bit 8
        ld l,(iy+R_XL)
        ld b,(iy+R_SY)
        push hl
        call spr
        call x16
        call spr
        pop hl
        ld a,b
        add a,16
        ld b,a
        call spr
        call x16
spr:    ld a,l                  ; one sprite: X, Y, attribute 2, visible + 5th byte + pattern, 4-bit + N6
        out (SATP),a
        ld a,b
        out (SATP),a
        ld a,h
        out (SATP),a
        ld a,d
        srl a
        or 0xC0
        out (SATP),a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        out (SATP),a
        inc d
        ret
x16:    ld a,l
        add a,16
        ld l,a
        ret nc
        inc h
        ret

page_end:
        SAVEBIN "pogo_page.bin",PCODE,page_end-PCODE   ; saved here: the setup below shares addresses with this code

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld d,0                  ; palette offset d: ink d & 7, BRIGHT d >> 3
st_o:   xor a
        nextreg 0x41,a          ; index 0: clear
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 1: the ink
        ld b,6
st_z:   xor a
        nextreg 0x41,a
        djnz st_z
        ld e,0
st_p:   ld a,e
        call col
        nextreg 0x41,a          ; index 8 + paper: the outline
        inc e
        ld a,e
        cp 8
        jr nz,st_p
        inc d
        ld a,d
        cp 16
        jr nz,st_o
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
col:    push hl                 ; A = Spectrum colour 0-7, D bit 3 = BRIGHT -> A = the Next colour
        ld hl,colours
        bit 3,d
        jr z,cl_b
        ld hl,colours+8
cl_b:   add a,l
        ld l,a
        jr nc,cl_k
        inc h
cl_k:   ld a,(hl)
        pop hl
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "pogo_rom.bin",e_pl,rom_end-e_pl
        SAVEBIN "pogo_setup.bin",setup,setup_end-setup

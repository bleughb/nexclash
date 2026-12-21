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
; offset ink + 8 x BRIGHT), a 1-pixel outline from the shape and the fill inside it, each 4 pixels in the paper of the
; 8 x 8 colour cell under them (pattern index 8 + paper; option byte v_outl, the shared NXC option `No figure outlines`
; clears it). Sprites in layer order (a later layer in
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
IMG     EQU ST+0x928            ; not-address: the square, a row every 8 bytes (pixels p0..p3 at +0,2,4,6, the ring
                                ; pixels outside them at +1,3,5,7); rows -1 .. 32
V_TGT   EQU ST+24               ; not-address: 2 bytes: the pace window's target (1/16 lines)
V_NZ    EQU ST+26               ; not-address: square rows that can hold a pixel (content rows + 2)
V_LO    EQU ST+27               ; not-address: scan: the first and last window rows to read
V_HIR   EQU ST+28               ; not-address
V_RB    EQU ST+29               ; not-address: R before the plotter's rows
V_QL    EQU ST+30               ; not-address: the line of the square's row 0 (wraps)
V_QC    EQU ST+31               ; not-address: the cell column of the square's first 4 pixels (wraps)
V_QL2   EQU ST+0x1F0            ; not-address: q_h: the line of the next row
V_QE    EQU ST+0x1F2            ; not-address: q_h: pixel rows left
V_QP    EQU ST+0x1F3            ; not-address: 2 bytes: q_h: the next segment's outline bytes (in MB)
V_SL    EQU ST+0x1F5            ; not-address: the 256-byte pattern slot of the set's first pattern
V_E0    EQU ST+0x1F6            ; not-address: content rows of patterns 0, 1 and of patterns 2, 3
V_E1    EQU ST+0x1F7            ; not-address
MB      EQU ST+0x130            ; not-address: outline bytes, 8 a cell row (band 0 .. 4 from row 0's), cell columns
                                ; V_QC + 0 .. 4 at +0 .. 4
QCOL    EQU ST+0x158            ; not-address: those 5 cell columns, clamped to 0 .. 31
CLRF    EQU ST+0x160            ; not-address: 64 bytes, one a 128-byte pattern (slot x 2 + N6): its bottom rows known
                                ; clear (0 at start: none known)
V_W     EQU ST+0x1E4            ; not-address: fill: 4 bytes, this row's figure and ring
; pace window (card patch.pace-limiter): the hook and the plotter's own rows run at 28 MHz inside a window opened at
; e_pl and waited out to the original plotter's time for the call (rows x (223 + 49 x bytes) + 5 T at 3.5 MHz, from
; its instructions), less the build's own time outside the window
HLIB_V_PACE EQU ST+0x1C0        ; not-address: 26 bytes of the pace library's state (zero at start)
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
T_OUT   EQU 256                 ; not-address: T at 3.5 MHz outside the window (the site's JP, save up to 28 MHz, rest
                                ; from the caller's speed on) less half a line (the window starts anywhere in its line)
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

; R kept (the game reads R): R_ENTRY at each hook's entry pushes the caller's AF and the R read there (both under
; save's frame); the hook advances that R by the original's M1s (r_fix); R_EXIT sets R from it, then the caller's AF.
; The R_* constants: the original's M1s from the site to the resume point less the hook's own before the LD A,R and
; after the LD R,A (mod 128), each set from the verifier's "add N" message.
        MACRO R_ENTRY
        push af
        ld a,r
        push af
        ENDM
        MACRO R_EXIT
        pop af
        ld r,a
        pop af
        ENDM
R_PL    EQU 83                  ; not-address: R deltas (mod 128)
R_CLR   EQU 122                  ; not-address
R_OFF   EQU 123                  ; not-address
R_OFFDE EQU 122                  ; not-address

        ORG 0x386E
; ---- plotter.entry: PUSH DE / CALL local.screen.addr -> JP e_pl / NOP -------------------------------------------
; stack after save: +0 slot page, +2 speed, +4 IY, +6 IX, +8 BC', +10 DE', +12 HL', +14 DE, +16 BC, +18 AF, +20 HL,
; +22 R at entry (+23; R_ENTRY), +24 the caller's AF (the plotter's exit AF on the way out), +26 the plotter's return
; R: the game reads it (LD A,R), so every hook leaves R as its original would: the R at entry, plus the plotter's own
; rows (pl_go runs the original's instructions, so its M1s are counted by reading R either side), plus a constant.
e_pl:   R_ENTRY
        call save
        call hlib_pace_open     ; the window: the hook's work and the plotter's rows, waited out to the original's time
        ld ix,0
        add ix,sp
        call work
        ld ix,0
        add ix,sp
        call target
        ld (V_TGT),hl
        ld a,r                  ; R before the rows
        ld (V_RB),a
        ld a,(V_PG)             ; the game's slot 6 back for the rows (a graphic may lie there)
        nextreg SSLOT,a
        ld e,(ix+14)
        ld d,(ix+15)
        ld c,(ix+16)
        ld b,(ix+17)
        ld l,(ix+20)
        ld h,(ix+21)
        call pl_go              ; the plotter's own rows at 28 MHz; its exit registers go back into save's frame
        ld (ix+14),e
        ld (ix+15),d
        ld (ix+16),c
        ld (ix+17),b
        ld (ix+20),l
        ld (ix+21),h
        push af
        pop hl
        ld (ix+24),l            ; the plotter's exit AF, put back by R_EXIT
        ld (ix+25),h
        nextreg SSLOT,SPAGE
        ld a,r                  ; the rows' M1s (mod 128), the original's own count
        ld hl,V_RB
        sub (hl)
        add a,R_PL
        call r_fix
        ld hl,(V_TGT)
        ld a,(ix+3)             ; the caller's speed (save's speed word)
neg_wait:
        call hlib_pace_wait
        call rest
        pop af                  ; R_EXIT
neg_r:  ld r,a
        pop af
        ret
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
e_clr:  R_ENTRY
        call save
        ld a,R_CLR
        call r_fix0
neg_clr:
        call clr
        call rest
        R_EXIT
        ld hl,HW_SCREEN         ; the displaced LD HL,screen
        jp SITE_LOCAL_SCREEN_CLEAR_BODY

; ---- menu screens: CALL CL-LINE -> CALL sprites_off; LD DE,screen -> CALL sprites_off_de ---------------------------
; the screen is cleared and a new one copied in without the plotter: every layer emptied, every sprite hidden (the
; standing default: no sprite while a menu is up), then the displaced instruction.
sprites_off:
        R_ENTRY
        call save
        ld a,R_OFF
        call r_fix0
neg_off:
        call clr
        call rest
        R_EXIT
        jp SITE_LOCAL_ROM_CL_LINE
sprites_off_de:
        R_ENTRY
        call save
        ld a,R_OFFDE
        call r_fix0
        call clr
        call rest
        R_EXIT
        ld de,HW_SCREEN
        ret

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
rdimg:  ld a,b
        add a,a
        add a,b
        ld c,a
        ld b,0
        ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_0               ; the first byte in slot 6
        ld h,d
        ld l,e
        add hl,bc
        jr c,rd_0
        dec hl
        ld a,h
        and 0xE0
        cp 0xC0
        jr z,rd_0               ; the last byte in slot 6
        ex de,hl                ; none in slot 6: one block copy, then the bytes ORed
        ld de,GBUF
        push bc
        ldir
        pop bc
        ld b,c
        ld hl,GBUF
        xor a
rd_f:   or (hl)
        inc hl
        djnz rd_f
        or a
        ret
rd_0:   ld b,c
        ld hl,GBUF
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
ctab:   dw SITE_LOCAL_RET_PLAYER_DELTA
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAST
        db 1
        dw SITE_LOCAL_RET_PLAYER_POSE_OFF
        db 1
        dw SITE_LOCAL_RET_PLAYER_POSE_ON
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND_POSE
        db 1
        dw SITE_LOCAL_RET_PLAYER_CLIP1
        db 1
        dw SITE_LOCAL_RET_PLAYER_CLIP2
        db 1
        dw SITE_LOCAL_RET_PLAYER_CLIP3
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

; (qd and masks live in the alt ROM block: the state page's code is full)
; qd: pattern A (0 - 3) of the set: its slot selected (V_SL + A >> 1, N6 = A & 1), E content rows from BC (outline
; bytes from HL in MB, the first row's line in V_QL2), then clear rows only down to what CLRF knows clear; CLRF set.
qd:     ld (V_QP),hl
        rrca                    ; bit 0 -> bit 7 (N6), bit 1 -> bit 0
        ld d,a
        and 1
        ld hl,V_SL
        add a,(hl)
        ld l,a                  ; the 256-byte slot
        ld a,d
        and 0x80
        or l
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        rlca                    ; slot x 2 + N6: the pattern's CLRF entry
        add a,CLRF & 0xFF
        ld l,a
        ld h,CLRF >> 8
neg_skip:
        ld a,16                 ; clear rows = 16 - known clear - content rows (none below 0)
        sub (hl)
        sub e
        jr nc,qd_1
        xor a
qd_1:   ld d,a
        ld a,16
        sub e
        ld (hl),a               ; now rows E up are clear
        jp q_h

; masks: MB from the colour cells of the bands rows 0 .. V_NZ - 1 lie in (lines from V_QL, wrapping: 192 - 223 read
; as 191, 224 up as 0) and the cell columns V_QC + 0 .. 4 (0xE0 up read as 0, 32 up as 31): each the outline byte of
; its cell, the pattern index of its paper in both nibbles (TOB; 0 with the option off).
masks:  ld a,(V_QC)
        ld hl,QCOL
        ld b,5
mk_c:   ld c,a
        cp 0xE0
        jr c,mk_1
        xor a
mk_1:   cp 32
        jr c,mk_2
        ld a,31
mk_2:   ld (hl),a
        inc hl
        ld a,c
        inc a
        djnz mk_c
        ld a,(v_outl)           ; the option off: every outline byte 0
        or a
        jr nz,mk_o
        ld hl,MB
        ld b,40
mk_z:   ld (hl),a
        inc hl
        djnz mk_z
        ret
mk_o:   ld a,(V_QL)             ; bands: ((V_QL & 7) + V_NZ - 1) >> 3 + 1
        and 7
        ld c,a
        ld a,(V_NZ)
        dec a
        add a,c
        rrca
        rrca
        rrca
        and 0x1F
        inc a
        ld b,a
        ld a,(V_QL)
        and 0xF8
        ld (V_T),a              ; the band's first line (wraps)
        ld ix,MB
        ld d,TOB >> 8
mk_b:   ld a,(V_T)
        cp 0xE0
        jr c,mk_3
        xor a
mk_3:   cp 192
        jr c,mk_4
        ld a,191
mk_4:   and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,HW_ATTR >> 8
        ld h,a
        ld c,l                  ; L is a multiple of 32: a column ORs in
        ld a,(QCOL+0)
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (ix+0),a
        ld a,(QCOL+1)
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (ix+1),a
        ld a,(QCOL+2)
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (ix+2),a
        ld a,(QCOL+3)
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (ix+3),a
        ld a,(QCOL+4)
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (ix+4),a
        ld a,(V_T)
        add a,8
        ld (V_T),a
        push de
        ld de,8
        add ix,de
        pop de
        djnz mk_b
        ret

; TOB[attribute] = the pattern index of its paper in both nibbles: BRIGHT papers 1 - 6 index 2 - 7 (the palette's
; BRIGHT colours), the others 8 + paper (bright black is black; bright white, which no Pogo screen shows, as white)
        ALIGN 256
TOB:
x = 0
        DUP 256
p = (x >> 3) & 7
        IF (x & 0x40) && p >= 1 && p <= 6
        db (p + 1) * 0x11
        ELSE
        db (8 + p) * 0x11
        ENDIF
x = x + 1
        EDUP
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
        ld l,(ix+26)            ; the plotter's return address
        ld h,(ix+27)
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
        ld a,(V_Y)              ; rows below line 191 (the original's store lands in the colours) are not pixels
        ld c,a
        ld a,192
        sub c
        jr nc,wk_1
        xor a
wk_1:   ld c,a
        ld a,(V_B)
        cp c
        jr c,wk_2
        ld a,c
wk_2:   or a
        jr z,wk_3
        ld b,a
wk_x:   ld a,(de)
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
        inc hl
        inc hl
        djnz wk_x
wk_3:
        call scan
        jr nz,wk_b
        ld (iy+R_USED),0        ; the layer is empty: the figure is gone
        call remove
        jp paint
wk_b:
neg_front:
        call front              ; the latest draw in front: its layer to the end of the order list
        call box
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
        cp 1                    ; the player: one layer, wherever his draws fall (two of his layers stacked would each
        jr z,fd_ok              ; hold a part that only XORs to him together: look item d)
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
fd_ok:  ld a,(hl)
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
        ld a,(V_Y)              ; no old box: scan reads the draw's rows only
        ld (iy+R_BY0),a
        ld (iy+R_BY1),a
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

; scan: the window's content box (V_RMIN..V_RMAX, V_CMIN..V_CMAX) -> NZ when the layer holds a pixel. Only the rows
; of the old box and of the draw can hold one: those are read (V_LO..V_HIR), rows from each end, columns from each end.
scan:   ld a,(iy+R_BY0)
        sub (iy+R_Y0)
        cp WR
        jr c,sn_a
        xor a                   ; the old box's top fell out of the window (its bytes were lost)
sn_a:   ld c,a
        ld a,(V_DR)
        cp c
        jr c,sn_1
        ld a,c
sn_1:   ld (V_LO),a
        ld a,(iy+R_BY1)
        sub (iy+R_Y0)
        cp WR
        jr c,sn_b
        ld a,WR-1
sn_b:   ld c,a
        ld a,(V_DR)
        ld b,a
        ld a,(V_B)
        add a,b
        dec a                   ; the draw's last row
        cp c
        jr nc,sn_2
        ld a,c
sn_2:   ld (V_HIR),a
        ld a,(V_LO)
        ld c,a
        call rowp
sc_t:   call rowor
        jr nz,sc_tf
        ld a,(V_HIR)
        cp c
        ret z                   ; no row holds a pixel: Z
        inc c
        ld de,WC
        add hl,de
        jr sc_t
sc_tf:  ld a,c
        ld (V_RMIN),a
        ld (V_WB),hl            ; the first content row
        ld a,(V_HIR)
        ld c,a
        call rowp
sc_b:   call rowor
        jr nz,sc_bf
        dec c
        ld de,-WC
        add hl,de
        jr sc_b
sc_bf:  ld a,c
        ld (V_RMAX),a
        ld a,(V_RMIN)
        ld b,a
        ld a,c
        sub b
        inc a
        ld b,a                  ; content rows
        ld hl,(V_WB)
        ld c,0
sc_c0:  push hl
        push bc
        call colnz
        pop bc
        pop hl
        jr nz,sc_cf
        inc c
        inc hl
        jr sc_c0
sc_cf:  ld a,c
        ld (V_CMIN),a
        ld hl,(V_WB)
        ld de,WC-1
        add hl,de
        ld c,WC-1
sc_c1:  push hl
        push bc
        call colnz
        pop bc
        pop hl
        jr nz,sc_cg
        dec c
        dec hl
        jr sc_c1
sc_cg:  ld a,c
        ld (V_CMAX),a
        or 1                    ; NZ
        ret

; rowp: HL = window row A of layer V_K. DE lost.
rowp:   ld e,a
        ld d,0
        ld l,a
        ld h,d
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        call wptr
        add hl,de
        ret

; rowor: A = the OR of the 5 bytes at HL (Z: none set). HL kept.
rowor:  push hl
        ld a,(hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        pop hl
        ret

; colnz: NZ when a byte of the column at HL (B rows, a row every WC bytes) is set.
colnz:  ld de,WC
cz_l:   ld a,(hl)
        or a
        ret nz
        add hl,de
        djnz cz_l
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

; colour: the colour cell under the content's middle -> R_PAL (its ink; the player: his own ink byte, which 0xA92A writes
; into his cells only after the plot); V_PAP = that cell's paper. BRIGHT is not used (look item f: the bright inks of the
; cube faces' cells are colours the original does not show at those moments).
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
        ld a,(iy+R_CLS)
        dec a
        ld a,c
        jr nz,co_i
        ld a,(SITE_LOCAL_PLAYER_INK)
co_i:
neg_ink:
        and 7
        ld b,a                  ; an ink the same as the paper (no BRIGHT to part them) would hide the figure: black
        ld a,c
        rrca
        rrca
        rrca
        and 7
        cp b
        ld a,b
        jr nz,co_b
        xor a
co_b:   ld (iy+R_PAL),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        ld (V_PAP),a
        ret

; image: the square's pixels: IMG row 1 + k = window row V_RMIN + k, columns V_CS .. + 2, 4 pixels in (a nibble
; shift). Rows -1, 0, NR + 1 and NR + 2 cleared; V_NZ = NR + 2 rows (0 .. NR + 1) can hold a pixel or its ring.
image:  ld hl,IMG-8
        xor a
        ld b,16
im_c:   ld (hl),a
        inc hl
        djnz im_c
        ld a,(V_RMIN)
        call rowp
        ld a,(V_CS)
        ld e,a
        ld d,0
        add hl,de               ; HL = the first content byte
        ld de,IMG+8
        ld a,(V_NR)
        ld b,a
        add a,2
        ld (V_NZ),a
im_l:   push bc
        ld a,(hl)               ; c0 c1 c2 -> c0 >> 4, c0 << 4 | c1 >> 4, c1 << 4 | c2 >> 4, c2 << 4 (at +0, 2, 4, 6)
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
        inc de
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        ld (de),a
        inc de
        inc de
        pop hl
        inc hl
        inc hl                  ; the next window row (5 bytes on)
        pop bc
        djnz im_l
        ex de,hl                ; rows NR + 1 and NR + 2 cleared
        xor a
        ld b,16
im_e:   ld (hl),a
        inc hl
        djnz im_e
        ret

; build: the ring of rows 0 .. V_NZ - 1 (the 3 x 3 grow of the pixels, less the pixels) at the odd bytes; the 4
; patterns of the layer's next set uploaded from the tables; the set swapped.
build:  ld ix,IMG
        ld a,(V_NZ)
        ld b,a
bd_m:   push bc
        ld a,(ix-8)
        or (ix+0)
        or (ix+8)
        ld d,a
        ld a,(ix-6)
        or (ix+2)
        or (ix+10)
        ld e,a
        ld a,(ix-4)
        or (ix+4)
        or (ix+12)
        ld b,a
        ld a,(ix-2)
        or (ix+6)
        or (ix+14)
        ld c,a                  ; v = D E B C (32 pixels, three rows ORed)
        ld h,TG                 ; m = TG[v] (v | v << 1 | v >> 1) and the neighbour bytes' edge pixels;
        ld l,d                  ; the ring = m XOR the pixels (m holds them)
        ld a,(hl)
        bit 7,e
        jr z,bm_0
        or 1
bm_0:   xor (ix+0)
        ld (ix+1),a
        ld l,e
        ld a,(hl)
        bit 7,b
        jr z,bm_1
        or 1
bm_1:   bit 0,d
        jr z,bm_2
        or 0x80
bm_2:   xor (ix+2)
        ld (ix+3),a
        ld l,b
        ld a,(hl)
        bit 7,c
        jr z,bm_3
        or 1
bm_3:   bit 0,e
        jr z,bm_4
        or 0x80
bm_4:   xor (ix+4)
        ld (ix+5),a
        ld l,c
        ld a,(hl)
        bit 0,b
        jr z,bm_5
        or 0x80
bm_5:   xor (ix+6)
        ld (ix+7),a
        ld de,8
        add ix,de
        pop bc
        dec b
        jp nz,bd_m
        call fill
        ld a,(iy+R_SET)         ; the set not shown: (layer x 2 + set) x 2 = its first 256-byte pattern slot
        xor 1
        ld (iy+R_SET),a
        ld c,a
        ld a,(V_K)
        add a,a
        add a,c
        add a,a
        ld (V_SL),a
        ld a,(V_RMIN)           ; V_QL = the line of square row 0 (one above the first content row), wraps
        add a,(iy+R_Y0)
        dec a
        ld (V_QL),a
        ld a,(V_CS)             ; V_QC = the cell column of the square's first 4 pixels (first content column - 1)
        add a,(iy+R_C0)
        dec a
        ld (V_QC),a
        call masks
        ld a,(V_NZ)             ; content rows: patterns 0, 1 (rows 0 - 15) and 2, 3 (rows 16 - 31)
        cp 17
        jr c,bd_1
        ld a,16
bd_1:   ld (V_E0),a
        ld a,(V_NZ)
        sub 16
        jr nc,bd_2
        xor a
bd_2:   ld (V_E1),a
        push iy
        ld a,(V_E0)
        ld e,a
        ld a,(V_QL)
        ld (V_QL2),a
        xor a
        ld bc,IMG
        ld hl,MB
        call qd
        ld a,(V_E0)
        ld e,a
        ld a,(V_QL)
        ld (V_QL2),a
        ld a,1
        ld bc,IMG+4
        ld hl,MB+2
        call qd
        ld a,(V_E1)
        ld e,a
        ld a,(V_QL)
        add a,16
        ld (V_QL2),a
        ld a,2
        ld bc,IMG+16*8
        ld hl,MB+16
        call qd
        ld a,(V_E1)
        ld e,a
        ld a,(V_QL)
        add a,16
        ld (V_QL2),a
        ld a,3
        ld bc,IMG+16*8+4
        ld hl,MB+18
        call qd
        pop iy
        ret

; fill: solid inside the figure (look item c): every pixel of rows 0 .. V_NZ - 1 between the figure's (pixels and
; ring) leftmost and rightmost in its row AND between its top and bottom in its column joins the ring (the outline colour,
; paper). A hole the figure encloses lies in both spans. Pass 1 (down, BCDE): TMPW row = the OR of the rows above and
; itself; pass 2 (up, B'C'D'E' the OR from below, H' the row count): ring |= row span & ~wall & below & above.
; AF, BC, DE, HL, IX and the alternate BC, DE, HL lost (save keeps the caller's).
fill:   ld a,(V_NZ)
        exx
        ld b,a
        exx
        ld hl,IMG
        ld ix,TMPW
        ld bc,0
        ld d,b
        ld e,b
fl_d:
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or b
        ld b,a
        ld (ix+0),a
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or c
        ld c,a
        ld (ix+1),a
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or d
        ld d,a
        ld (ix+2),a
        ld a,(hl)
        inc l
        or (hl)
        inc hl
        or e
        ld e,a
        ld (ix+3),a
        ld a,ixl
        add a,4
        ld ixl,a
        exx
        dec b
        exx
        jr nz,fl_d
        exx
        ld bc,0
        ld d,b
        ld e,b
        ld a,(V_NZ)
        ld h,a
        exx
fl_u:   ld bc,-8                ; HL, IX: this row and its pass-1 entry
        add hl,bc
        ld a,ixl
        sub 4
        ld ixl,a
        push hl
        ld a,(hl)
        inc l
        or (hl)
        ld b,a
        ld (V_W+0),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld c,a
        ld (V_W+1),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld d,a
        ld (V_W+2),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld e,a
        ld (V_W+3),a
        ld a,b
        exx
        or b
        ld b,a
        exx
        ld a,c
        exx
        or c
        ld c,a
        exx
        ld a,d
        exx
        or d
        ld d,a
        exx
        ld a,e
        exx
        or e
        ld e,a
        exx
        ld a,b
        or c
        or d
        or e
        jp z,fl_n               ; an empty row: nothing to fill
        ld a,b                  ; from the left: 0 before the first wall byte, from its first pixel on, then all; less
        or a                    ; the wall (smr(w) XOR w, ~w)
        jr z,fl_l1
        call smr
        xor b
        ld b,a
        jr fl_lc
fl_l1:  ld a,c
        or a
        jr z,fl_l2
        call smr
        xor c
        ld c,a
        jr fl_ld
fl_l2:  ld a,d
        or a
        jr z,fl_l3
        call smr
        xor d
        ld d,a
        jr fl_le
fl_l3:  ld a,e                  ; not 0: the row is not empty
        call smr
        xor e
        ld e,a
        jr fl_r
fl_lc:  ld a,c
        cpl
        ld c,a
fl_ld:  ld a,d
        cpl
        ld d,a
fl_le:  ld a,e
        cpl
        ld e,a
fl_r:                           ; from the right: 0 after the last wall byte, AND (w | -w) at it
        ld a,(V_W+3)
        or a
        jr z,fl_r2
        exx
        ld l,a
        neg
        or l
        exx
        and e
        ld e,a
        jr fl_f
fl_r2:  ld e,a
        ld a,(V_W+2)
        or a
        jr z,fl_r1
        exx
        ld l,a
        neg
        or l
        exx
        and d
        ld d,a
        jr fl_f
fl_r1:  ld d,a
        ld a,(V_W+1)
        or a
        jr z,fl_r0
        exx
        ld l,a
        neg
        or l
        exx
        and c
        ld c,a
        jr fl_f
fl_r0:  ld c,a
        ld a,(V_W)
        exx
        ld l,a
        neg
        or l
        exx
        and b
        ld b,a
fl_f:                           ; HL = this row + 7 (ring byte 3)
        ld a,e
        exx
        and e
        exx
        and (ix+3)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,d
        exx
        and d
        exx
        and (ix+2)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,c
        exx
        and c
        exx
        and (ix+1)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,b
        exx
        and b
        exx
        and (ix+0)
        or (hl)
        ld (hl),a
fl_n:   pop hl
        exx
        dec h
        exx
        jp nz,fl_u
        ret
; smr: A -> A | A >> 1 | ... | A >> 7 (from the left pixel to the right). L' lost.
smr:    exx
        ld l,a
        srl a
        or l
        ld l,a
        srl a
        srl a
        or l
        ld l,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or l
        exx
        ret

; q_h: 16 rows of one 16-pixel pattern: E rows from BC (a row every 8 bytes), then D clear rows. V_QL2 = the line of
; the first row (wraps), V_QP = its band's outline bytes in MB for this pattern's 3 cell columns. Each 8 pixels, (BC) the
; figure, (BC + 1) the ring outside it -> 4 pattern bytes TFk[figure] | TRk[ring] AND the outline byte of the 8 x 8
; colour cell under each 4 pixels (look item c: the surround in the paper under it, per cell): the pattern's pixel
; groups 0 / 1 2 / 3 lie in its cell columns 0 / 1 / 2; rows run in segments that stay in one cell row (IXL, IXH, IYL =
; the three cells' outline bytes, IYH = the segment's rows). AF, BC, DE, HL, IX, IY lost.
q_h:    push de
        ld a,e
        ld (V_QE),a
        or a
        jp z,qh_z
qh_s:   ld a,(V_QL2)            ; a segment: up to the end of this line's cell row, at most the rows left
        and 7
        sub 8
        neg
        ld hl,V_QE
        cp (hl)
        jr c,qh_1
        ld a,(hl)
qh_1:   ld iyh,a
        ld e,a
        ld a,(hl)
        sub e
        ld (hl),a
        ld a,(V_QL2)
        add a,e
        ld (V_QL2),a
        ld hl,(V_QP)
        ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        ld a,(hl)
        ld iyl,a
        ld de,6
        add hl,de
        ld (V_QP),hl
qh_l:
        ld a,(bc)
        ld l,a
        inc bc
        ld a,(bc)
        ld e,a
        inc bc
        or l
        jr z,qz1
        ld h,TF
        ld d,TR
        ld a,(de)
        and ixl
neg_pix:
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        and ixl
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
neg_cell:
        and ixh
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        and ixh
        or (hl)
        out (PATP),a
        jr qe1
qz1:    out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
qe1:
        ld a,(bc)
        ld l,a
        inc bc
        ld a,(bc)
        ld e,a
        inc bc
        or l
        jr z,qz2
        ld h,TF
        ld d,TR
        ld a,(de)
        and ixh
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        and ixh
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        and iyl
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        and iyl
        or (hl)
        out (PATP),a
        jr qe2
qz2:    out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
qe2:
        inc bc
        inc bc
        inc bc
        inc bc
        dec iyh
        jp nz,qh_l
        ld a,(V_QE)
        or a
        jp nz,qh_s
qh_z:   pop de
        ld a,d
        or a
        ret z
        ld b,a
        xor a
qh_c:   out (PATP),a            ; a clear row: 8 bytes
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        djnz qh_c
        ret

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

; r_fix0: r_fix with IX = save's frame (the hook's SP at the call). r_fix: A = M1s -> the frame's R at entry (+23)
; advanced by A in bits 6:0, bit 7 kept (R_EXIT sets it). AF, BC lost.
r_fix0: ld ix,2
        add ix,sp
r_fix:  ld c,a
        ld a,(ix+23)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (ix+23),a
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

; paint: the order list on sprites 4p .. 4p+3 (a later layer in front; the player's layers after the others, so in
; front of them: look item d), streamed through the attribute port; the
; sprites shown before after them hidden.
paint:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
        or a
        jr z,pt_h
        ld e,0                  ; two passes over the order list: the other figures, then the player's (in front)
pt_p:   ld a,(V_N)
        ld b,a
        ld hl,ORDER
pt_l:   push bc
        push hl
        push de
        ld a,(hl)
        call recp
        ld a,(iy+R_CLS)
        dec a
        ld a,e
        jr z,pt_1               ; the player: pass 1
        xor 1                   ; the others: pass 0
pt_1:   or a
        call nz,pent
        pop de
        pop hl
        pop bc
        inc hl
        djnz pt_l
        inc e
        ld a,e
        cp 2
        jr c,pt_p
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

; front: layer V_K to the end of the order list (in front).
front:  call remove
        ld a,(V_N)
        ld e,a
        ld d,0
        ld hl,ORDER
        add hl,de
        ld a,(V_K)
        ld (hl),a
        ld hl,V_N
        inc (hl)
        ret

; target: HL = the original plotter's time for the call at IX's frame (B rows of C bytes: rows x (223 + 49 x C) + 5 T
; at 3.5 MHz, C 0 = 256, B 0 = 256), less T_OUT, in 1/16 lines ((T + 7) / 14 = T x 16 / 224 rounded); capped.
target: ld c,(ix+16)
        ld b,0
        ld a,c
        or a
        jr nz,tg_1
        inc b
tg_1:   ld h,b
        ld l,c
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        add hl,hl
        add hl,bc
        add hl,de               ; 49 x C
        ld de,223
        add hl,de
        ex de,hl                ; DE = a row's T
        ld b,(ix+17)
        ld hl,5
tg_l:   add hl,de
        jr c,tg_x
        djnz tg_l
        jr tg_t
tg_x:   ld hl,0xFFFF
tg_t:   ld de,T_OUT
        or a
        sbc hl,de
        jr nc,tg_d
        ld hl,0
tg_d:   ld de,7
        add hl,de
        jr nc,tg_e
        ld hl,0xFFFF
tg_e:   ld c,14
        xor a
        ld b,16
tg_v:   add hl,hl
        rla
        cp c
        jr c,tg_w
        sub c
        inc l
tg_w:   djnz tg_v
        ret

        INCLUDE "lib/hlib_pace.asm"

; pattern tables (page-aligned): TF0..3[x] = the figure nibbles (1) of pixel pair k of byte x, TR0..3[x] = 0xF
; nibbles of the same pairs (ANDed with the outline byte)
        ALIGN 256
tabs:
k = 0
        DUP 4
x = 0
        DUP 256
        db (((x >> (7 - 2 * k)) & 1) << 4) | ((x >> (6 - 2 * k)) & 1)
x = x + 1
        EDUP
k = k + 1
        EDUP
k = 0
        DUP 4
x = 0
        DUP 256
        db (((x >> (7 - 2 * k)) & 1) * 0xF0) | (((x >> (6 - 2 * k)) & 1) * 0x0F)
x = x + 1
        EDUP
k = k + 1
        EDUP
x = 0
        DUP 256
        db (x | (x << 1) | (x >> 1)) & 0xFF
x = x + 1
        EDUP
TF      EQU tabs >> 8           ; not-address: the first figure table's page byte
TR      EQU TF + 4              ; not-address: the first ring table's page byte
TG      EQU TF + 8              ; not-address: the grow table's page byte: TG[v] = v | v << 1 | v >> 1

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
        ld hl,colours+9         ; indices 2 - 7: the BRIGHT colours 1 - 6 (BRIGHT papers under the outline)
        ld b,6
st_z:   ld a,(hl)
        inc hl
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

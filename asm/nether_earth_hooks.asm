; Nether Earth (Argus Press, 48K) - the map view's figures as hardware sprites (games/nether_earth.md).
; Every game address is a SITE_* name (docs/sites/nether_earth.json).
; The game clears a 20 x 160 byte buffer, plots every map cell through one plotter (mask, graphic byte pairs,
; bottom row first) and copies the buffer to the screen window at 0x4021. The patch:
; - e_fig (the four figure callers of the plotter: view origin, marked cell, robot part, shot): the plot's position
;   is worked out as the plotter does, the figure becomes 16 x 16 sprites (4-bit: ink where graphic = 1, paper where
;   mask = 0 and graphic = 0, see-through elsewhere) in the hidden half, then the plotter runs with its store turned
;   into LD A,(DE) (same timing, same registers): the buffer keeps the scenery only;
; - colour (standing answer 4): the colour cells the figure's visible bytes land in on the screen at that moment, black
;   cells (ink = paper = black) left out, the most common one (counted in figure bytes, first seen wins a tie, at most
;   3 kinds); palette offset = bright * 8 + ink (entry 1 the ink), pattern value 2 + paper (the paper);
;   no extra stack: the count reuses the sub-sprite locals and stays inline (the game's shot table ends 0xFFA8);
; - e_commit (the JP to the copier at the end of the redraw): the copy, then the new half shown, the old half hidden,
;   the sprite layer on;
; - e_cls (the JP over the whole-screen clear's first bytes): the sprite layer off (menus and other screens cover the
;   map window; the next map copy turns it on again).
; State: NextReg 0x7F (user register): bits 6-0 sprites made in the hidden half, bit 7 which half is hidden.
; Hooks are stateless code in the alt ROM image from 0x3800 and run with interrupts off: the game's IM 2 handler
; decrements C, C' and B' (music counters), so no interrupt may land inside a hook.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
NR_USER EQU 0x7F        ; not-address: NextReg user register 0
FRAME   EQU 24          ; not-address: locals on the stack (IX frame)
P_SPR   EQU 0x5B        ; not-address: sprite pattern port (low byte)
P_ATT   EQU 0x57        ; not-address: sprite attribute port (low byte)
LD_A_DE EQU 0x1A        ; not-address: opcode LD A,(DE)
LD_DE_A EQU 0x12        ; not-address: opcode LD (DE),A
INT_LINE EQU 248        ; not-address: the frame interrupt's video line (NR 0x1E / 0x1F numbering, 48K timing)
NLINES  EQU 312         ; not-address: video lines a 48K frame
ROM_LO  EQU 0x3800      ; not-address: the hooks' start in the alt ROM image (0x3800-0x386D: the 48K ROM's last
                        ; calculator bytes, which the game never runs or reads - the ROM path check)
SCR_PAGE EQU 25         ; not-address: the scratch page (bank 12's second half, zero at load), at MMU slot 2 inside
                        ; the hooks only: the group's cell map, its state and the code that draws them
SCR     EQU 0x4000      ; not-address: the scratch page's address at slot 2
G_MAP   EQU SCR         ; 192: cell map (cell row * 16 + column -> cell number, 0 none); state in its tail
G_OPEN  EQU SCR+0xC0    ; a group is open
G_PAL   EQU SCR+0xC1    ; its colour (as L_PAL)
G_OX    EQU SCR+0xC2    ; its grid: x and y of a cell edge, mod 16
G_OY    EQU SCR+0xC3
G_NC    EQU SCR+0xC4    ; cells in it
G_NN    EQU SCR+0xC5    ; g_close: the user register
G_K     EQU SCR+0xC6    ; g_close: cells left
G_MMU   EQU SCR+0xC7    ; slot 2's page outside the hooks
G_MMU5  EQU SCR+0xC8    ; slot 5's page outside the hooks
G_CI    EQU SCR+0xCA    ; 2: g_close: the close list's next entry
G_CP    EQU SCR+0xCC    ; 2: g_close: the next cell's pixels
G_CXY   EQU SCR+0x100   ; MAXC: close list (each cell's map index, in cell order)
CELL_PAGE EQU 26        ; not-address: the cell page (bank 13's first half), at MMU slot 5 inside g_add / g_close only
                        ; (0xA000-0xBFFF is game code there: the hooks never run or read it; figure graphics end 0x9172)
G_CELLS EQU 0xA000      ; MAXC x 128: the cells' 4-bit pixels ; not-address: MMU slot 5's window, where the hooks map the cell page
MAXC    EQU 64          ; not-address: cells a group may hold (a whole half: a group never needs more)
PAGE_CODE EQU SCR+0x1C00 ; not-address: the page's code (to the page's end)
GUARD   EQU 44          ; not-address: lines the 28 MHz copy may take (61727 T / 8 / 224 = 34) + the commit + margin

; locals (IX + n)
L_X     EQU 0           ; 2: screen x of the figure's left edge (signed)
L_Y     EQU 2           ; 2: screen y of its top row (signed); in g_add the y of the row being drawn
L_DAT   EQU 4           ; 2: graphic data (bottom row first); in g_add the row being drawn
L_W     EQU 6           ; width in bytes
L_H     EQU 7           ; height in rows
L_CNT   EQU 8           ; g_add: bytes of a row inside the window
L_CX0   EQU 9           ; g_add: the first of them: cell column * 16 + x in the cell
L_J2    EQU 10          ; g_add: its offset in a data row
L_OYT   EQU 11          ; g_add: the top row's y mod 16
L_PAL   EQU 12          ; bits 7-4 palette offset (bright * 8 + ink of the chosen colour), bits 2-0 its paper
L_RC    EQU 13          ; g_add: rows left
L_RYO   EQU 15          ; g_add: the row's offset in its cell (row in the cell * 8)
L_CYR   EQU 16          ; g_add: the row's cell row * 16 (the cell map's row)
L_PBL   EQU 17          ; g_add: the paper pixels' pattern value, low nibble (0: see-through, no outlines)
L_PBH   EQU 18          ; g_add: the same, high nibble
; the colour count runs before the sub-sprites and the half are read, in their bytes (the stack has no room to spare:
; the game keeps its shot table just below its stack)
L_SYB   EQU 8           ; colour count: screen y of the row
L_ROWS  EQU 9           ; colour count: rows left
L_SC0   EQU 10          ; colour count: screen column of the figure's first byte (signed)
L_T0    EQU 13          ; colour count: 3 x (attribute, count), 13-18; attribute 0xFF = free
S_E     EQU FRAME + 10  ; the caller's E, D, A (saved)
S_D     EQU FRAME + 11
S_A     EQU FRAME + 13

        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_LO
; ---- CALL plotter -> CALL e_fig (the four figure callers) ----
e_fig:  push af                 ; the speed and IFF word, filled at the end
        push bc                 ; (the frame's layout: S_E, S_D, S_A)
fig:    push af
        push de
        push hl
        push ix
        push bc
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        ld ix,-FRAME
        add ix,sp
        ld sp,ix
        call lined              ; interrupts off from here: the lines to the frame interrupt's line
        ld (ix+FRAME+14),l      ; kept in the second word (the caller's BC twice) for the exit
        ld (ix+FRAME+15),h
neg_fig:
        call fig_make
        ld a,(ix+FRAME+1)       ; the latched speed
        ld (ix+FRAME+17),a
        ld a,(ix+FRAME+2)       ; the IFF flags (P/V)
        ld (ix+FRAME+16),a
        ld hl,FRAME+4
        add hl,sp
        ld sp,hl
        pop bc
        pop ix
        pop hl
        pop de
        pop af
        push af
neg_store:
        ld a,LD_A_DE
        ld (SITE_PLOTTER_WRITE),a
        pop af
        call SITE_PLOTTER_ENTRY ; the plot (store off) at 28 MHz, interrupts still off
        push af
        ld a,LD_DE_A
        ld (SITE_PLOTTER_WRITE),a
        pop af
        ; a frame interrupt that came while interrupts were off is taken now (the game counts its passes in interrupts)
        ex (sp),hl              ; HL = the lines to the interrupt's line at the entry
        push af
        push bc
        push hl
        call lined
        pop bc
        scf
        sbc hl,bc               ; NC: more lines to it now than at the entry - the interrupt's line came in the window
        sbc a,a                 ; A = 0 it came, 0xFF not
        pop bc
        ld hl,4
        add hl,sp               ; HL -> the speed and IFF word's flags (P/V: the caller's IFF)
        bit 2,(hl)
        jr z,.k                 ; the caller's interrupts off: none to take
        inc a
        jr z,.k
        ld a,(hl)
        and 0xFA
        inc a                   ; P/V off (no EI), CF on: take it
        ld (hl),a
        jr .x
.k:     res 0,(hl)              ; CF off
.x:     pop af
        pop hl
        ex (sp),hl              ; HL = the speed and IFF word
        push af
        ld a,h
        nextreg 0x07,a          ; the caller's speed
        push hl
        pop af
neg_rep:
        jr c,.rep
        jp po,.di
        ei
.di:    pop af
        pop hl
        ret
.rep:   ld a,i                  ; IFF once: interrupts are off here (DI hook) and I is read as the vector page, not for IFF; through the game's IM 2 vector, interrupts off, the return address on the stack: as
        ld h,a                  ; if it came at the caller's next instruction (the handler ends EI / RET)
        ld l,0xFF
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop af
        ex (sp),hl
        ret

; HL = lines from the video line now to the frame interrupt's line, less one (INT_LINE - 1 - line, mod NLINES: 0-311);
; the MSB read again until it holds still. A, F, B, C lost
lined:  ld a,0x1E
        call rdreg
        ld h,a
        ld a,0x1F
        call rdreg
        ld l,a
        ld a,0x1E
        call rdreg
        xor h
        and 1
        jr nz,lined
        ld a,h
        and 1
        ld h,a
        push de
        ex de,hl
        ld hl,INT_LINE-1
        or a
        sbc hl,de
        jr nc,.p
        ld de,NLINES
        add hl,de
.p:     pop de
        ret

; ---- JP copier -> JP e_commit: the copy, then the hidden half shown and the shown half hidden ----
; The game's copier (20 x 160 bytes of LDI, about 61700 T) runs at 28 MHz with the caller's interrupts (pace: it pays
; for the figure hooks), except when the frame interrupt is due within its 28 MHz time (near_int): then at the caller's
; speed, as the original, so the game's IM 2 handler (beeper music) never runs at 28 MHz. The copier sets A, F, B, C,
; D, E, H, L itself; IX, IY are kept.
e_commit:
        HLIB_SPEED_IN_SP        ; the caller's speed word pushed, 28 MHz
neg_fast:
        call near_int           ; CF: the interrupt is near
        jr nc,.go
        pop af
        push af
        nextreg 0x07,a          ; the copy at the caller's speed
.go:    call SITE_COPIER_ENTRY
        push af
        push bc
        push hl
        HLIB_IFF_DI
        push af
        nextreg 0x07,3
        call lined              ; interrupts off from here, as in the figure hook
        push hl
neg_flush:
        call g_flush            ; the open group's cells become sprites
neg_commit:
        call commit
        call lined
        pop bc
        scf
        sbc hl,bc               ; NC: the interrupt's line came in the window
        sbc a,a
        ld b,a                  ; B = 0 it came, 0xFF not
        ld hl,9
        add hl,sp
        ld a,(hl)               ; the caller's speed (the word under the saved registers)
        nextreg 0x07,a
        pop af
        jp po,neg_late.di       ; the caller's interrupts off: none to take
neg_late:
        inc b
        jr nz,.late             ; (B was 0)
        ei
.di:    pop hl
        pop bc
        pop af
        inc sp
        inc sp
        ret
.late:  pop hl                  ; taken now, as at the figure hook's exit
        pop bc
        pop af
        ex (sp),hl
        push af
        jp neg_rep.rep

; CF set when the frame interrupt (video line INT_LINE) is due within GUARD lines; A, F, B, C, D, E, H, L lost
near_int:
        ld a,0x1E
        call rdreg              ; line MSB: 256 and on are past the interrupt (NC)
        or a
        ret nz
        ld a,0x1F
        call rdreg              ; line LSB
        sub INT_LINE-GUARD
        cp GUARD
        ret

; A = NextReg A's value; B, C lost
rdreg:  ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        ret

; ---- JP over the screen clear's XOR A / OUT (254),A -> JP e_cls: the sprite layer off, then the clear ----
e_cls:
neg_cls:
        nextreg 0x15,0x40       ; sprites off (S over L over U kept), no register or flag changed
        xor a
        out (0xFE),a
        jp SITE_LOCAL_SCREEN_CLS + 3

commit: ld a,NR_USER
        call rdreg
        ld c,a
        and 0x7F
        ld h,a                  ; H = sprites made
        ld a,c
        and 0x80
        rrca
        ld l,a                  ; L = first sprite of the half made (0 / 64)
        ld c,l
        ld b,64
.s:     ld a,c
        nextreg 0x34,a
        ld a,64
        sub b
        cp h
        ld a,c
        jr nc,.hid
        srl a
        or 0xC0                 ; visible, 5 attribute bytes, pattern N5-N0
        jr .w
.hid:   srl a
        or 0x40
.w:     nextreg 0x38,a
        inc c
        djnz .s
        ld a,l
        xor 64
        ld c,a
        ld b,64
.o:     ld a,c
        nextreg 0x34,a
        xor a
        nextreg 0x38,a
        inc c
        djnz .o
        ld a,l
        xor 64
        rlca                    ; the half just hidden takes the next plots; count 0
        nextreg NR_USER,a
neg_dep:
        nextreg 0x15,0x41       ; sprites on (a screen clear turned them off), sprite 127 on top: later plots in front
        ret

; ---- one figure: its sprites in the hidden half (IX = the frame) ----
fig_make:
        ld e,(ix+S_E)
        ld d,(ix+S_D)
        rlc e
        ld a,e
        add a,d
        sub 24
        ld c,a                  ; C = byte column * 2 + half (as the plotter's L)
        rlc e
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,100
        sub e
        ld hl,SITE_LOCAL_PLOT_HEIGHT + 4
        sub (hl)
        ld b,a                  ; B = bottom row (as the plotter's H)
        ld a,(ix+S_A)
        and 63
        sra c
        adc a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,SITE_GFX_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(de)
        ld (ix+L_H),a
        inc de
        ld a,(de)
        ld (ix+L_W),a
        inc de
        ld (ix+L_DAT),e
        ld (ix+L_DAT+1),d
        ld a,c
        sub 20
        ret p                   ; the plotter's CP 20 / RET P
        ld a,b
        cp 226
        ret nc                  ; the plotter's CP 226 / RET NC
        ld l,c
        ld a,c
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,8
        add hl,de
        ld (ix+L_X),l
        ld (ix+L_X+1),h
        ld l,b
        ld h,0
        ld de,9
        add hl,de
        ld e,(ix+L_H)
        ld d,0
        or a
        sbc hl,de
        ld (ix+L_Y),l
        ld (ix+L_Y+1),h
        call colour
        call g_in
        call g_add
        jp g_out

; the scratch page in at MMU slot 2 (0x4000-0x5FFF: the screen; the ULA reads bank 5 itself, the hooks never) and
; the cell page at slot 5; g_out puts the game's pages back
g_in:   ld a,0x52
        call rdreg
        nextreg 0x52,SCR_PAGE
        ld (G_MMU),a
        ld a,0x55
        call rdreg
        nextreg 0x55,CELL_PAGE
        ld (G_MMU5),a
        ret
g_out:  ld a,(G_MMU5)
        nextreg 0x55,a
        ld a,(G_MMU)
        nextreg 0x52,a
        ret

; the figure's colour: count the screen colour cells under its visible bytes (window only, black cells left out)
colour: ld a,0xFF
        ld (ix+L_T0),a
        ld (ix+L_T0+2),a
        ld (ix+L_T0+4),a
        xor a
        ld (ix+L_T0+1),a
        ld (ix+L_T0+3),a
        ld (ix+L_T0+5),a
        ld l,(ix+L_X)
        ld h,(ix+L_X+1)
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld (ix+L_SC0),l         ; screen column of byte 0
        ld a,(ix+L_Y)
        add a,(ix+L_H)
        dec a
        ld (ix+L_SYB),a         ; screen y of the bottom row (the data's first)
        ld a,(ix+L_H)
        ld (ix+L_ROWS),a
        ld l,(ix+L_DAT)
        ld h,(ix+L_DAT+1)
.row:   ld a,(ix+L_SYB)
        sub 8
        cp 160
        jr nc,.skip             ; the row is outside the window
        push hl
        ld a,(ix+L_SYB)
        and 0xF8
        ld e,a
        ld d,0x16               ; 0x5800 / 4
        ex de,hl
        add hl,hl
        add hl,hl               ; HL = the attribute row
        ld a,(ix+L_SC0)
        ld c,a
        ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
        ex de,hl                ; DE = the attribute of byte 0
        pop hl
        push hl                 ; HL = the data row
        ld b,(ix+L_W)
.col:   ld a,c
        dec a
        cp 20
        jr nc,.nc               ; the byte is outside the window
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        dec hl
        jr z,.nc                ; nothing of the figure shows in this byte
        ld a,(de)
        and 0x3F
        jr z,.nc                ; a black cell (ink = paper = 0) shows nothing of it
        ld a,(de)
        and 0x7F
        cp (ix+L_T0)
        jr z,.h0
        cp (ix+L_T0+2)
        jr z,.h1
        cp (ix+L_T0+4)
        jr z,.h2
        bit 7,(ix+L_T0)
        jr nz,.n0
        bit 7,(ix+L_T0+2)
        jr nz,.n1
        bit 7,(ix+L_T0+4)
        jr z,.nc                ; a fourth kind: left out
        ld (ix+L_T0+4),a
.h2:    inc (ix+L_T0+5)
        jr .nc
.n1:    ld (ix+L_T0+2),a
.h1:    inc (ix+L_T0+3)
        jr .nc
.n0:    ld (ix+L_T0),a
.h0:    inc (ix+L_T0+1)
.nc:    inc hl
        inc hl
        inc de
        inc c
        djnz .col
        pop hl
.skip:  ld a,(ix+L_W)
        add a,a
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        dec (ix+L_SYB)
        dec (ix+L_ROWS)
        jp nz,.row
        ld de,0                 ; E = the colour (none: black), D = its count
        ld a,(ix+L_T0+1)
        cp d
        jr c,.p1
        jr z,.p1
        ld d,a
        ld e,(ix+L_T0)
.p1:    ld a,(ix+L_T0+3)
        cp d
        jr c,.p2
        jr z,.p2
        ld d,a
        ld e,(ix+L_T0+2)
.p2:    ld a,(ix+L_T0+5)
        cp d
        jr c,neg_col
        jr z,neg_col
        ld e,(ix+L_T0+4)
neg_col:
        ld a,e
        and 0x7F
        ld e,a
        and 7
        ld d,a
        ld a,e
        and 0x40
        rrca
        rrca
        rrca
        or d
        rlca
        rlca
        rlca
        rlca
        ld d,a                  ; palette offset << 4: bright * 8 + ink
        ld a,e
        rrca
        rrca
        rrca
        and 7
        or d
        ld (ix+L_PAL),a         ; + the paper in bits 2-0
        ret

; the commit's close of the open group: the scratch page mapped around g_close; A, F, B, C, H, L lost, D, E kept
g_flush:
        push de
        call g_in
        call g_close
        call g_out
        pop de
        ret

rom_end:

; ---- the scratch page's code (Next page SCR_PAGE at MMU slot 2, mapped inside the hooks only) ----
        ORG PAGE_CODE
; ---- the group: consecutive figures of one colour drawn into one grid of 16 x 16 cells (scratch page, slot 2) ----
; A cell holds 4-bit pixels (0 see-through); a later figure's pixels go over the earlier ones, so a robot's stacked
; parts share cells instead of taking 4 sprites each. Only bytes with a pixel showing, inside the map window, get a
; cell. g_close makes each cell a sprite of the hidden half (in cell order: cells of one grid never overlap).

; this figure into the open group's cells (IX = the frame, the scratch page at slot 2)
g_add:  ld a,(ix+L_PAL)
        and 7
.neg_ol: add a,2                 ; (the build without outlines: XOR A / NOP, the surround left see-through)
        ld (ix+L_PBL),a         ; the paper pixels' pattern value (low nibble)
        rlca
        rlca
        rlca
        rlca
        ld (ix+L_PBH),a         ; the same in the high nibble
        ld l,(ix+L_X)
        ld h,(ix+L_X+1)
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l                    ; L = the figure's screen byte column (signed; the window's are 1-20)
        ld a,l
        dec a
        bit 7,a
        jr z,.j0
        neg                     ; left of the window: its first 1 - column bytes left out
        cp (ix+L_W)
        ret nc
        jr .j1
.j0:    xor a
.j1:    ld b,a                  ; B = the first byte inside
        add a,a
        ld (ix+L_J2),a          ; its offset in a data row
        ld a,b
        add a,l                 ; its screen column
        add a,a
        add a,a
        add a,a
        add a,16
        ld (ix+L_CX0),a         ; its screen x + 16 (the grid's x offset taken off below)
        ld a,(ix+L_X)
        rrca
        rrca
        rrca
        and 0x1F                ; (the column's low bits: the right edge needs only them)
        ld c,a
        ld a,21
        sub c                   ; 21 - column: bytes before the window's right edge (column <= 20)
        jr c,.w
        cp (ix+L_W)
        jr c,.w2
.w:     ld a,(ix+L_W)
.w2:    sub b
        ret z
        ret c
        ld (ix+L_CNT),a         ; bytes inside the window, a row
        ld a,(ix+L_Y)
        and 15
        ld (ix+L_OYT),a         ; the top row's y mod 16 (a new group's grid)
        ld l,(ix+L_Y)
        ld h,(ix+L_Y+1)
        ld e,(ix+L_H)
        ld d,0
        add hl,de
        dec hl                  ; the bottom row's y (data row 0)
        ld (ix+L_Y),l
        ld (ix+L_Y+1),h
        ld (ix+L_RC),e
        ld a,(G_OPEN)
        or a
        jr z,.pk
        ld a,(G_PAL)
        cp (ix+L_PAL)
.neg_grp:
        jr z,.go                ; the same colour: into the open group (later pixels over earlier, one grid)
.pk:    call g_vis
        ret z                   ; nothing of it shows in the window: the open group stays open
        call g_close            ; another colour: the open group's cells become sprites first
        ld a,1
        ld (G_OPEN),a
        ld a,(ix+L_PAL)
        ld (G_PAL),a
        ld a,(ix+L_X)
        and 15
        ld (G_OX),a             ; the grid: 16 x 16 cells aligned to the group's first figure
        ld a,(ix+L_OYT)
        ld (G_OY),a
.go:    ld a,(ix+L_CX0)
        ld hl,G_OX
        sub (hl)
        ld (ix+L_CX0),a         ; the first byte's cell column * 16 + x in the cell
.row:   ld a,(ix+L_Y+1)
        or a
        jr nz,.nr
        ld a,(ix+L_Y)
        cp 8
        jr c,.nr
        cp 168
        jr nc,.nr               ; the row outside the window
        ld hl,G_OY
        sub (hl)
        add a,16                ; 9-183: cell row * 16 + row in the cell
        ld c,a
        and 15
        add a,a
        add a,a
        add a,a
        ld (ix+L_RYO),a
        ld a,c
        and 0xF0
        ld (ix+L_CYR),a
        ld l,(ix+L_DAT)
        ld h,(ix+L_DAT+1)
        ld e,(ix+L_J2)
        ld d,0
        add hl,de
        ld b,(ix+L_CNT)
        ld c,(ix+L_CX0)
.byte:  ld d,(hl)               ; mask
        inc hl
        ld e,(hl)               ; graphic
        inc hl
        ld a,d
        inc a
        or e
        jr z,.nx                ; mask FF, graphic 0: nothing shows
        push hl
        push bc
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 15
        or (ix+L_CYR)
        ld l,a
        ld h,G_MAP >> 8         ; HL -> the cell map's entry
        ld a,(hl)
        or a
        call z,g_new            ; no cell there yet
        or a
        jr z,.nb                ; no cell free: left out
        dec a
        ld h,a
        xor a
        srl h
        rra
        ld l,a
        ld a,h
        add a,G_CELLS >> 8
        ld h,a                  ; the cell: G_CELLS + (k - 1) * 128
        ld a,c
        and 8
        rrca
        or (ix+L_RYO)
        or l
        ld l,a                  ; + row * 8 + (x in the cell) / 2
        call gpix
.nb:    pop bc
        pop hl
.nx:    ld a,c
        add a,8
        ld c,a
        djnz .byte
.nr:    ld l,(ix+L_DAT)
        ld h,(ix+L_DAT+1)
        ld e,(ix+L_W)
        ld d,0
        add hl,de
        add hl,de
        ld (ix+L_DAT),l
        ld (ix+L_DAT+1),h       ; the next data row (the row above)
        ld a,(ix+L_Y)
        sub 1
        ld (ix+L_Y),a
        jr nc,$+5
        dec (ix+L_Y+1)
        dec (ix+L_RC)
        jp nz,.row
        ret

; -> NZ when any byte of the figure inside the window shows (L_Y the bottom row's y, L_RC rows)
g_vis:  ld l,(ix+L_DAT)
        ld h,(ix+L_DAT+1)
        ld e,(ix+L_Y)
        ld d,(ix+L_Y+1)
        ld c,(ix+L_RC)
.r:     ld a,d
        or a
        jr nz,.n
        ld a,e
        cp 8
        jr c,.n
        cp 168
        jr nc,.n                ; the row outside the window
        push hl
        ld a,(ix+L_J2)
        add a,l
        ld l,a
        jr nc,$+3
        inc h
        ld b,(ix+L_CNT)
.b:     ld a,(hl)
        inc hl
        inc a
        or (hl)
        inc hl
        jr nz,.y                ; mask not FF or graphic not 0: it shows
        djnz .b
        pop hl
.n:     ld a,(ix+L_W)
        add a,a
        add a,l
        ld l,a
        jr nc,$+3
        inc h
        dec de
        dec c
        jr nz,.r
        xor a
        ret
.y:     pop hl
        ret

; a new cell for the map entry at HL (cell numbers from 1): cleared, listed for g_close; -> A = its number, 0 if none
; is free. B, C, D, E, H, L kept
g_new:  ld a,(G_NC)
        cp MAXC
        jr nc,.full
        inc a
        ld (G_NC),a
        ld (hl),a
        push hl
        push bc
        ld c,l
        ld b,a
        dec a
        ld l,a
        ld h,G_CXY >> 8
        ld (hl),c               ; the close list: the cell's map index
        ld a,b
        dec a
        ld h,a
        xor a
        srl h
        rra
        ld l,a
        ld a,h
        add a,G_CELLS >> 8
        ld h,a
        ld b,32
        xor a
.z:     ld (hl),a               ; (a cell never crosses a 256-byte page)
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        djnz .z
        pop bc
        pop hl
        ld a,(hl)
        ret
.full:  xor a
        ret

; one byte column (D = mask, E = graphic, 8 pixels) -> 4 pattern bytes into the cell at HL, over what is there
gpix:
.neg_st: ld a,d                  ; (the negative: XOR A - mask 0, the see-through pixels drawn in paper)
        ld d,a
        or a
        jr nz,.gen              ; a see-through pixel in the byte: each pixel over the cell's
        ld b,(ix+L_PBL)
        ld a,b
        or a
        jr z,.gen               ; (no outlines: the paper pixels see-through)
        ld c,(ix+L_PBH)
        REPT 4
        ld a,c                  ; paper (high pixel)
        sla e
        jr nc,1F
        ld a,0x10               ; ink (high pixel)
1:      sla e
        jr c,2F
        or b                    ; paper (low pixel)
        jr 3F
2:      inc a                   ; ink (low pixel)
3:      ld (hl),a
        inc l
        ENDR
        ret
.gen:   REPT 4
        xor a
        sla e
        jr c,1F
        sla d
        jr c,2F
        ld a,(ix+L_PBH)         ; paper (high pixel)
        jr 2F
1:      sla d
        ld a,0x10               ; ink (high pixel)
2:      sla e
        jr c,3F
        sla d
        jr c,4F
        or (ix+L_PBL)           ; paper (low pixel)
        jr 4F
3:      sla d
        inc a                   ; ink (low pixel)
4:      call gput
        ENDR
        ret

; A = two new pixels (0 = see-through) over the cell byte at HL; HL moves 1 on; B, C lost
gput:   ld c,a
        and 0xF0
        jr nz,.h
.neg_keep:
        ld a,(hl)               ; the high pixel see-through: the earlier one stays
        and 0xF0
.h:     ld b,a
        ld a,c
        and 0x0F
        jr nz,.l
        ld a,(hl)
        and 0x0F
.l:     or b
        ld (hl),a
        inc l
        ret

; the open group's cells -> sprites of the hidden half (hidden until the commit); the group closed (scratch at slot 2)
g_close:
        ld a,(G_OPEN)
        or a
        ret z
        xor a
        ld (G_OPEN),a
        ld a,NR_USER
        call rdreg
        ld (G_NN),a             ; bit 7 the hidden half, bits 6-0 sprites made in it
        ld a,(G_NC)
        or a
        jp z,.end
        ld (G_K),a
        xor a
        ld (G_NC),a
        ld hl,G_CXY
        ld (G_CI),hl
        ld hl,G_CELLS
        ld (G_CP),hl
.c:     ld hl,(G_CI)
        ld a,(hl)
        inc hl
        ld (G_CI),hl
        ld l,a
        ld h,G_MAP >> 8
        ld (hl),0               ; the map entry free again
        ld e,a                  ; E = cell row * 16 + cell column
        ld a,(G_NN)
        and 0x7F
        cp 64
        jr nc,.nx               ; the half is full: left out
        ld c,a
        ld a,(G_NN)
        and 0x80
        rrca
        add a,c
        ld d,a                  ; D = the sprite (= its 4-bit pattern)
        rrca                    ; pattern N5-N0, N6 in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(G_CP)
        ld bc,128 << 8 | P_SPR
        otir                    ; the cell's 128 pattern bytes
        ld a,d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        and 15
        rlca
        rlca
        rlca
        rlca
        ld hl,G_OX
        add a,(hl)
        add a,16
        out (P_ATT),a           ; sprite x = screen x + 32
        ld a,e
        and 0xF0
        ld hl,G_OY
        add a,(hl)
        add a,16
        out (P_ATT),a
        ld a,(G_PAL)
        and 0xF0
        out (P_ATT),a
        ld a,d
        srl a
        or 0x40                 ; hidden until the commit, 5 bytes
        out (P_ATT),a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit pattern, N6
        out (P_ATT),a
        ld hl,G_NN
        inc (hl)
.nx:    ld hl,(G_CP)
        ld bc,128
        add hl,bc
        ld (G_CP),hl
        ld hl,G_K
        dec (hl)
        jr nz,.c
.end:   ld a,(G_NN)
        nextreg NR_USER,a
        ret

page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld d,0                  ; 16 blocks: block b = bright * 8 + ink
.blk:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a          ; entry 16 b + 1: the ink
        ld a,d
        and 8
        ld e,a                  ; bright: 0 or 8
        ld a,d
        call zx
        nextreg 0x41,a
        ld b,8
        ld c,e
.pp:    ld a,c                  ; entries 16 b + 2 + p: paper p, same bright
        call zx
        nextreg 0x41,a
        inc c
        djnz .pp
        inc d
        ld a,d
        cp 16
        jr nz,.blk
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; sprite clip index reset
        nextreg 0x19,8          ; the map window: x 8-167, y 8-167
        nextreg 0x19,167
        nextreg 0x19,8
        nextreg 0x19,167
        nextreg NR_USER,0
        nextreg 0x15,0x41       ; sprites on, sprite 127 on top (later plot on top), S over L over U
        ret
zx:     ld hl,zxcol             ; Spectrum colour A (bright * 8 + colour) -> RRRGGGBB
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ret
zxcol:  db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "ne_rom.bin",ROM_LO,rom_end-ROM_LO
        SAVEBIN "ne_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
        SAVEBIN "ne_page.bin",PAGE_CODE,page_end-PAGE_CODE

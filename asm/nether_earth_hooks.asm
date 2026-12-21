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
GUARD   EQU 44          ; not-address: lines the 28 MHz copy may take (61727 T / 8 / 224 = 34) + the commit + margin

; locals (IX + n)
L_X     EQU 0           ; 2: screen x of the figure's left edge (signed)
L_Y     EQU 2           ; 2: screen y of its top row (signed)
L_DAT   EQU 4           ; 2: graphic data (bottom row first)
L_W     EQU 6           ; width in bytes
L_H     EQU 7           ; height in rows
L_SX    EQU 8           ; sub-sprite x offset (0, 16)
L_SY    EQU 9           ; sub-sprite y offset
L_N     EQU 10          ; sprites made in the hidden half
L_HALF  EQU 11          ; 0 or 64: the hidden half's first sprite
L_PAL   EQU 12          ; bits 7-4 palette offset (bright * 8 + ink of the chosen colour), bits 2-0 its paper
L_SPX   EQU 13
L_SPY   EQU 14
L_S     EQU 15          ; sprite = 4-bit pattern number
L_VR    EQU 16          ; rows of graphic in this sub-sprite
L_J0    EQU 17          ; first byte column of this sub-sprite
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
.rep:   ld a,i                  ; through the game's IM 2 vector, interrupts off, the return address on the stack: as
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
neg_commit:
        call commit
        ld hl,9
        add hl,sp
        ld a,(hl)               ; the caller's speed (the word under the saved registers)
        nextreg 0x07,a
        pop af
        HLIB_IFF_EI
        pop hl
        pop bc
        pop af
        inc sp
        inc sp
        ret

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
        ld a,NR_USER
        call rdreg
        ld c,a
        and 0x7F
        ld (ix+L_N),a
        ld a,c
        and 0x80
        rrca
        ld (ix+L_HALF),a
        ld (ix+L_SY),0
.ly:    ld (ix+L_SX),0
.lx:    call sub
        ld a,(ix+L_SX)
        add a,16
        ld (ix+L_SX),a
        ld e,a
        ld a,(ix+L_W)
        add a,a
        add a,a
        add a,a
        cp e
        jr z,.ny
        jr nc,.lx
.ny:    ld a,(ix+L_SY)
        add a,16
        ld (ix+L_SY),a
        cp (ix+L_H)
        jr c,.ly
        ld a,(ix+L_HALF)
        rlca
        or (ix+L_N)
        nextreg NR_USER,a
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

; one 16 x 16 sub-sprite at (L_SX, L_SY) of the figure, if any of it is inside the window
sub:    ld l,(ix+L_X)
        ld h,(ix+L_X+1)
        ld e,(ix+L_SX)
        ld d,0
        add hl,de
        ld de,8
        add hl,de               ; screen x + 8: inside when 1..175
        ld a,h
        or a
        ret nz
        ld a,l
        or a
        ret z
        cp 176
        ret nc
        add a,24
        ld (ix+L_SPX),a         ; sprite x = screen x + 32
        ld l,(ix+L_Y)
        ld h,(ix+L_Y+1)
        ld e,(ix+L_SY)
        ld d,0
        add hl,de
        ld de,8
        add hl,de
        ld a,h
        or a
        ret nz
        ld a,l
        or a
        ret z
        cp 176
        ret nc
        add a,24
        ld (ix+L_SPY),a
        ld a,(ix+L_N)
        cp 64
        ret nc                  ; the half is full: left out
        add a,(ix+L_HALF)
        ld (ix+L_S),a
        rrca                    ; pattern N5-N0, N6 in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(ix+L_H)
        sub (ix+L_SY)
        cp 17
        jr c,.vr
        ld a,16
.vr:    ld (ix+L_VR),a
        ld a,(ix+L_SX)
        rrca
        rrca
        rrca
        and 0x1F
        ld (ix+L_J0),a
        ld a,(ix+L_H)
        dec a
        sub (ix+L_SY)
        ld b,a                  ; data row of the sub-sprite's top row
        ld a,(ix+L_W)
        add a,a
        ld e,a
        ld d,0                  ; DE = bytes a row
        ld l,(ix+L_DAT)
        ld h,(ix+L_DAT+1)
        inc b
.m:     dec b
        jr z,.md
        add hl,de
        jr .m
.md:    ld b,16
.r:     ld a,16
        sub b
        cp (ix+L_VR)
        jr nc,.zr
        push bc
        push de
        push hl
        ld a,(ix+L_J0)
        ld c,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        call do_pair
        ld a,(ix+L_J0)
        inc a
        ld c,a
        call do_pair
        pop hl
        pop de
        pop bc
        or a
        sbc hl,de               ; the row above: the data row before
        djnz .r
        jr .att
.zr:    push bc
        xor a
        ld b,8
.zz:    out (P_SPR),a
        djnz .zz
        pop bc
        djnz .r
.att:   ld a,(ix+L_S)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(ix+L_SPX)
        out (P_ATT),a
        ld a,(ix+L_SPY)
        out (P_ATT),a
        ld a,(ix+L_PAL)
        and 0xF0
        out (P_ATT),a
        ld a,(ix+L_S)
        srl a
        or 0x40                 ; hidden until the commit, 5 bytes
        out (P_ATT),a
        ld a,(ix+L_S)
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit pattern, N6
        out (P_ATT),a
        inc (ix+L_N)
        ret

; byte column C of the row at HL (C < width) -> 4 pattern bytes; HL moves 2 on; C = 2 + paper after it
do_pair: ld a,c
        cp (ix+L_W)
        jr nc,.z
        ld a,(ix+L_PAL)
        and 7
.neg_ol: add a,2                 ; (the build without outlines: XOR A / NOP, the surround left see-through)
        ld b,a                  ; B = the paper pixels' pattern value (low nibble)
        rlca
        rlca
        rlca
        rlca
        ld c,a                  ; C = the same in the high nibble
        ld d,(hl)               ; mask
        inc hl
        ld e,(hl)               ; graphic
        inc hl
        ld a,e
        or a
        jr nz,.px
        or d
        jr z,.pap               ; mask 0, graphic 0: all paper
        inc a
        jr nz,.px               ; mask FF, graphic 0: nothing shows
.z:
.neg_st: xor a                   ; nothing of the figure: see-through
.o4:    REPT 4
        out (P_SPR),a
        ENDR
        ret
.pap:   ld a,c
        or b
        jr .o4
.px:    REPT 4
        xor a
        sla e
        jr c,1F
        sla d
        jr c,2F
        ld a,c                  ; paper (high pixel)
        jr 2F
1:      sla d
        ld a,0x10               ; ink (high pixel)
2:      sla e
        jr c,3F
        sla d
        jr c,4F
        or b                    ; paper (low pixel)
        jr 4F
3:      sla d
        inc a                   ; ink (low pixel)
4:      out (P_SPR),a
        ENDR
        ret
rom_end:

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

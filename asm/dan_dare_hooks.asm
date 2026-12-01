; Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - the figures and the wall guns' shots as hardware
; sprites (games/dan_dare.md).
;
; The game draws its three figures (Dan 0xC011, two enemy slots 0xC03B and 0xC065; 42-byte records, the last
; update's copy at IX+21) through one compositor: 0xAF37 (erase only) / 0xAF3A (erase and draw). It erases the old
; shape (0xB03E, AND NOT) and ORs the new one (0xB096) row by row, each byte column skipped where the cell-flag map
; (0x5C00, bit 7) marks the cell as scenery in front: the column masks are the record's IX+15..IX+20, one byte per
; character row from the top line. A few poses then get their ink forced (0xA8D8: green or white, 0xA8F9 stores).
; The wall guns' shots (pool 0x6299, 3 x 4 bytes) are 8 x 8 shapes erased and ORed by 0xAE33.
;
; Here the ten pixel stores of the two passes, the two of the shots and the ink store become LD A,(HL): the same
; length, time and memory cycle (a read instead of a write of the same byte), and A is dead after each of them, so
; the game runs as before with no figure, shot or forced ink reaching the screen. The compositor's two entries and
; the shot routine's one call are wrapped: after the original returns, the figure (or the three shots) is shown as
; sprites from the record the original just used - the shape's pixels exactly where the draw pass ORed them, the
; masked columns left out, each pixel in its colour from the colour table (one 4-bit pattern row per graphics byte,
; built from docs/profiles/dan_dare_colours.json). The screen clears (0xB556 play area, 0xB54C panel) and the
; fade (0x9D37) hide every sprite.
;
; Sites (original bytes checked by nexclash/dan_dare.py):
;   0xAF37 AF 18 02   XOR A / JR 0xAF3C (compositor, erase only)  -> JP e_c0
;   0xAF3A 3E FF 32   LD A,255 / LD (0x6296),A (erase and draw)    -> JP e_c1
;   0x9CEB CD 33 AE   CALL 0xAE33 (the shots, main loop)           -> CALL e_sh
;   0xB556 11 21 00   LD DE,33 (play-area clear)                   -> JP e_clr
;   0xB54C 3E 47 11   LD A,71 / LD DE,193 (panel)                  -> JP e_pnl
;   0x9D37 AF 32 01   XOR A / LD (0xE401),A (fade)                 -> JP e_fad
;   0xB105 DC 0C B1   CALL C,0xB10C (mirror a type's graphics)     -> CALL C,e_mir
;   0xB03E.. 0xB0C8 (ten), 0xAE56, 0xAE87, 0xA8F9: 77 LD (HL),A    -> 7E LD A,(HL)
; R: the game takes random numbers from R (19 LD A,R), so every hook leaves R as the original would (card
; patch.preserve-r): the wrappers set R before they enter the original and again on the way out, with the M1
; counts in the comments. Speed: HLIB_SPEED_IN_SP / OUT_SP (stack form; no RAM in the alt ROM).
; Memory: the hook entries in the 48K ROM's free bytes (alt ROM image 1, 0x386E); the sprite work and its state
; in page STATE, mapped at slot 4 (0x8000) only inside a hook; the colour table in pages CTP.., mapped at slot 0
; one page at a time. The game's interrupt handler never touches slots 0, 1 and 4 (`nexclash.py isr`), so the
; hooks run with interrupts as the game has them.

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; the state page (the stub bank's upper page), at slot 4 inside the hooks
GAME4   EQU 4           ; slot 4's own page (48K: bank 2's lower half)
CTP     EQU 26          ; the colour table's first page (bank 13), at slot 0 inside the figure hook
DRAWF   EQU 0x6296      ; the compositor's draw flag (25238)
SPRTAB  EQU 0xCF00      ; type -> graphics lo, hi - 209, width (bytes), height (lines)
SHOTS   EQU 0x6299      ; the wall guns' shot pool: +0 flags (bit 7 drawn), +1 y, +2 x byte, +3 direction
SPR_SHOT EQU 36         ; sprites 36-38: the shots; patterns 40-43 (4-bit): the four shot shapes
PAT_SHOT EQU 40

        INCLUDE "lib/hlib_speed.asm"

; RSET d: R := (R read here) - d, bit 7 kept. A, F, B lost. The read is the LD A,R's own value (its 2 M1s in).
        MACRO RSET d
        ld a,r
        ld b,a
        sub d
        xor b
        and 0x7F
        xor b
        ld r,a
        ENDM

        ORG 0x386E
; ---- 0xAF37 XOR A / JR 0xAF3C / LD (DRAWF),A: the compositor, erase only ------------------------------------------
; M1s from the site: JP 1, push af 1, push bc 1, LD A,R 2 = R(site) + 5 read. After LD R,A: pop bc, pop af, xor a,
; ld (nn),a, push hl, ld hl,nn, ex (sp),hl, jp = 8; the original reaches 0xAF3F after 3 (xor a, jr, ld (nn),a):
; R set = R(site) + 3 - 8 = read - 10.
e_c0:   push af
        push bc
        RSET 10
        pop bc
        pop af
        xor a
        ld (DRAWF),a
        push hl
        ld hl,post
        ex (sp),hl
        jp 0xAF3F

; ---- 0xAF3A LD A,255 / LD (DRAWF),A: erase and draw (original to 0xAF3F: 2 M1s -> read - 11) -----------------------
e_c1:   push af
        push bc
        RSET 11
        pop bc
        pop af
        ld a,255
        ld (DRAWF),a
        push hl
        ld hl,post
        ex (sp),hl
        jp 0xAF3F

; ---- the compositor's return lands here: show the figure (IX) as the original left it ------------------------------
; R0 = R here = the original's at its return address. push x4, LD A,R: read = R0 + 6; after LD R,A: pop x4, ret = 5
; -> set read - 11.
post:   push af
        push bc
        push de
        push hl
        ld a,r
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x54,STATE
neg_fig:
        call fig
        nextreg 0x50,0xFF
        nextreg 0x54,GAME4
        HLIB_SPEED_OUT_SP
        pop af
back11: ld b,a
        sub 11
        xor b
        and 0x7F
        xor b
        ld r,a
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- 0x9CEB CALL 0xAE33: the shots, then their sprites ------------------------------------------------------------
; CALL 1, push 1, push 1, LD A,R 2: read = R(site) + 5. After LD R,A: pop bc, pop af, push hl, ld hl,nn, ex (sp),hl,
; jp = 6; the original is at 0xAE33 after the CALL's 1: set read - 10.
e_sh:   push af
        push bc
        RSET 10
        pop bc
        pop af
        push hl
        ld hl,postsh
        ex (sp),hl
        jp 0xAE33
postsh: push af
        push bc
        push de
        push hl
        ld a,r
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x54,STATE
neg_sh: call shots
        nextreg 0x54,GAME4
        HLIB_SPEED_OUT_SP
        pop af
        jr back11

; ---- hide every sprite, then the original instruction(s) --------------------------------------------------------------
; JP 1, push 1, push 1, LD A,R 2: read = R(site) + 5; the tail after LD R,A is HIDE_OUT's pops (2) + the emulated
; instructions + jp.
        MACRO HIDE_IN negl
        push af
        push bc
        ld a,r
        push af
        HLIB_SPEED_IN_SP
negl:   call hidall
        HLIB_SPEED_OUT_SP
        pop af
        ENDM

; 0xB556 LD DE,33 (original to 0xB559: 1 M1). After LD R,A: pop bc, pop af, ld de, jp = 4 -> set read + 1 - 4 - 5.
e_clr:  HIDE_IN neg_clr
        ld b,a
        sub 8
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ld de,33
        jp 0xB559

; 0xB54C LD A,71 / LD DE,193 (original to 0xB551: 2). After LD R,A: pop bc, pop af, ld a, ld de, jp = 5 -> read - 8.
e_pnl:  HIDE_IN neg_pnl
        ld b,a
        sub 8
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ld a,71
        ld de,193
        jp 0xB551

; 0x9D37 XOR A / LD (0xE401),A (original to 0x9D3B: 2). After LD R,A: pop bc, pop af, xor a, ld (nn),a, jp = 5.
e_fad:  HIDE_IN neg_fad
        ld b,a
        sub 8
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        xor a
        ld (0xE401),a
        jp 0x9D3B

; ---- 0xB105 CALL C,0xB10C: the game mirrors a type's graphics in place (A = type); its bit in MIRB flips --------
; CALL 1, push x3, LD A,R 2: read = R(site) + 6. After LD R,A: pop x3, jp = 4; the original is at 0xB10C after 1:
; set read - 9. The work between the read and LD R,A (Z80N included) does not count.
e_mir:  push af
        push bc
        push hl
        ld a,r
        push af
        ld hl,7
        add hl,sp
        ld c,(hl)               ; the type: the caller's A
        ld b,0
        nextreg 0x54,STATE
        ld hl,MIRB
        add hl,bc
        ld a,(hl)
        xor 1
neg_mir:
        ld (hl),a
        nextreg 0x54,GAME4
        pop af
        ld b,a
        sub 9
        xor b
        and 0x7F
        xor b
        ld r,a
        pop hl
        pop bc
        pop af
        jp 0xB10C

; every sprite hidden; no state (interrupts may be on). A, F lost.
hidall: xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ret
rom_end:

; ---- the state page, at slot 4 inside the hooks ----------------------------------------------------------------------
        ORG 0x8000
V_SET:  db 0,0,0        ; per figure slot: the set (0 or 1) of six sprites shown
V_K:    db 0            ; this figure's slot
V_N:    db 0            ; the first sprite of the set being built
V_W:    db 0            ; width in bytes
V_H:    db 0            ; height in lines
V_TOP:  db 0            ; top line
V_XB:   db 0            ; x byte
V_ROWB: dw 0            ; colour table bytes per line (4 x width)
V_CT:   dw 0            ; colour table address of the type's first line (slot 0)
V_USED: db 0            ; bit j: sprite j of the new set has lines

; fig: IX = the figure record after the compositor. Its six sprites (2 wide, 3 high, 16 x 16) are built in the set
; not shown, then shown, and the other set hidden. Not drawn (bit 7 of IX+0 clear): both sets hidden.
fig:    ld a,ixh
        cp 0xC0
        ret nz
        ld a,ixl
        ld b,0
        cp 0x11
        jr z,.k
        inc b
        cp 0x3B
        jr z,.k
        inc b
        cp 0x65
        ret nz
.k:     ld a,b
        ld (V_K),a
        bit 7,(ix+0)
        jp z,fig_hide
        ld e,a
        ld d,0
        ld hl,V_SET
        add hl,de
        ld a,(hl)
        xor 1                   ; the new set
        ld c,a
        ld a,b                  ; first sprite = 12 k + 6 set
        add a,a
        add a,b
        add a,a
        add a,a                 ; 12 k
        bit 0,c
        jr z,.s
        add a,6
.s:     ld (V_N),a
        ld a,(ix+3)             ; type
        cp 64
        jp nc,fig_hide
        add a,a
        add a,a
        ld l,a
        ld h,SPRTAB >> 8
        inc l
        inc l
        ld a,(hl)               ; width
        ld (V_W),a
        inc l
        ld b,(hl)               ; height
        ld a,b
        ld (V_H),a
        ld a,(ix+1)             ; top = y + 1 - height
        inc a
        sub b
        ld (V_TOP),a
        ld a,(ix+2)
        ld (V_XB),a
        ld a,(V_W)
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld (V_ROWB),hl
        ld a,(ix+3)             ; the type's colour table block: DIR (DIR2 mirrored) + 3 t = page, address
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,DIR
        ld bc,MIRB
        add a,c
        ld c,a
        ld a,0
        adc a,b
        ld b,a
        ld a,(bc)
        rrca
        jr nc,.d
        ld de,DIR2
.d:     add hl,de
        ld a,(hl)
        add a,CTP
        nextreg 0x50,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (V_CT),de
        xor a
        ld (V_USED),a
        ld c,0                  ; j = sprite in the set: sr = j / 2, sc = j & 1
.j:     call one
        inc c
        ld a,c
        cp 6
        jr nz,.j
        ; show the new set (only sprites with lines), hide the other
        ld a,(V_N)
        ld b,a
        ld a,(V_USED)
        ld e,a
        ld c,6
fg_sh:  ld a,b
        nextreg 0x34,a
        rr e
        jr nc,fg_sh0
        ld a,b
        srl a
        or 0xC0                 ; visible, attribute 4 on, pattern N5-N0
        jr fg_sh1
fg_sh0: xor a
fg_sh1:
neg_show:
        nextreg 0x38,a
        inc b
        dec c
        jr nz,fg_sh
        ld a,(V_N)              ; the other set: N xor 6 within the slot's 12
        ld b,a
        ld a,(V_K)
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,a                 ; 12 k
        ld e,a
        ld a,b
        sub e
        xor 6
        add a,e
        ld b,6
fg_hd:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz fg_hd
        ld a,(V_K)              ; the set shown now
        ld e,a
        ld d,0
        ld hl,V_SET
        add hl,de
        ld a,(hl)
        xor 1
        ld (hl),a
        ret

; fig_hide: both sets of this slot hidden
fig_hide:
        ld a,(V_K)
        ld b,a
        add a,a
        add a,b
        add a,a
        add a,a
        ld b,12
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; one: C = j (0-5). Pattern V_N + j: lines 16 (j / 2) .. + 15, byte columns 2 (j & 1), + 1; then its attributes
; (hidden). V_USED bit j when the sprite has lines and columns. C kept.
one:    push bc
        ld a,c
        srl a                   ; sr
        add a,a
        add a,a
        add a,a
        add a,a                 ; 16 sr = first line
        ld b,a
        ld a,(V_H)
        cp b
        jp z,.none
        jp c,.none
        ld a,c
        and 1
        add a,a                 ; first byte column 2 sc
        ld e,a
        ld a,(V_W)
        cp e
        jp z,.none
        jp c,.none
        ; used
        ld d,1                  ; bit j
        ld a,c
        or a
        jr z,.u1
.u:     sla d
        dec a
        jr nz,.u
.u1:    ld a,(V_USED)
        or d
        ld (V_USED),a
        ; pattern select: 4-bit pattern p = V_N + j -> port 0x303B = p >> 1 | 0x80 when p odd
        ld a,(V_N)
        add a,c
        ld d,a
        srl a
        bit 0,d
        jr z,.ev
        or 0x80
.ev:    push bc
        ld bc,0x303B
        out (c),a
        pop bc
        ; attributes: x = 8 xb + 16 sc + 32, y = top + 16 sr + 32
        push de                 ; D = pattern, E = first column
        ld a,d
        nextreg 0x34,a
        ld a,(V_XB)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,32
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a                  ; x (9 bits)
        ld a,l
        nextreg 0x35,a
        ld a,(V_TOP)
        add a,b
        add a,32
        nextreg 0x36,a          ; y below 256: tops 4-72 measured, + 32 + 32 at most
        ld a,h
        and 1
        nextreg 0x37,a          ; palette offset 0, X8
        ld a,d
        srl a
        or 0x40                 ; not visible yet, attribute 4 on
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca                    ; N6
        or 0x80                 ; 4-bit
        nextreg 0x39,a
        pop de
        ; the 16 lines: line r = B + i
        ld c,16
.ln:    push bc
        push de
        call line
        pop de
        pop bc
        inc b
        dec c
        jr nz,.ln
        pop bc
        ret
.none:  ld a,(V_N)              ; no lines or columns: hidden
        add a,c
        nextreg 0x34,a
        nextreg 0x38,0
        pop bc
        ret

; line: B = line r of the figure, E = first byte column (0 or 2): 8 pattern bytes to port 0x5B.
line:   ld a,(V_H)
        cp b
        jr z,.z8
        jr c,.z8
        ; mask byte: IX + 15 + ((top & 7) + r) >> 3
        ld a,(V_TOP)
        and 7
        add a,b
        rrca
        rrca
        rrca
        and 0x1F
        add a,15
        ld (.mi+2),a            ; (code in RAM: the state page)
.mi:    ld d,(ix+15)
        ; colour table address of line r, column E: V_CT + r x V_ROWB + 4 E
        ld hl,(V_CT)
        push de
        ld de,(V_ROWB)
        ld a,b
        or a
        jr z,.r0
.rm:    add hl,de
        djnz .rm
.r0:    pop de
        ld a,e
        add a,a
        add a,a
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a
        ; the mask bit of column E: bit 7 - E of D
        ld a,e
        or a
        jr z,.m0
        ld b,a
.ms:    sla d
        djnz .ms
.m0:    ld bc,0x025B            ; B = 2 columns, C = port
.col:   ld a,(V_W)
        cp e
        jr z,.zc
        jr c,.zc
        bit 7,d
        jr nz,.zc
        outinb
        outinb
        outinb
        outinb
        jr .nx
.zc:    xor a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        inc hl
        inc hl
        inc hl
        inc hl
.nx:    sla d
        inc e
        djnz .col
        ret
.z8:    ld bc,0x085B
        xor a
.z:     out (c),a
        djnz .z
        ret

; shots: the three wall-gun shots shown where the original has them drawn (bit 7 of +0), shape by direction & 3
shots:  ld hl,SHOTS
        ld e,SPR_SHOT
        ld b,3
.l:     push bc
        ld a,e
        nextreg 0x34,a
        bit 7,(hl)
        jr z,.hid
        push hl
        inc hl
        ld d,(hl)               ; y
        inc hl
        ld a,(hl)               ; x byte
        inc hl
        ld c,(hl)               ; direction
        push de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        pop de
        ld a,l
        nextreg 0x35,a
        ld a,d
        add a,32
        nextreg 0x36,a
        ld a,h
        and 1
        nextreg 0x37,a
        ld a,c
        and 3
        add a,PAT_SHOT          ; 4-bit pattern 40 + d: slot 20 + d / 2, N6 = d & 1
        ld d,a
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        pop hl
        jr .n
.hid:   nextreg 0x38,0
.n:     inc hl
        inc hl
        inc hl
        inc hl
        inc e
        pop bc
        djnz .l
        ret

; the colour table directory, 3 bytes a type (64): page (from CTP), address in slot 0; DIR2 the mirrored blocks.
; Written by the build.
DIR:    ds 192
DIR2:   ds 192
; bit 0 per type: its graphics are mirrored now (the game flips them in place when a figure turns)
MIRB:   ds 64
; the four shot patterns (4-bit, 128 bytes each), uploaded by the setup. Written by the build.
SHOTPAT:
        ds 512
page_end:

; ---- setup (stub bank, 0xD000; the state page is at 0xE000 here) -----------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, written from index 0
        nextreg 0x40,0
        ld hl,PALETTE - 0x8000 + 0xE000
        ld b,16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0          ; 4-bit index 0 transparent
        xor a
.h:     nextreg 0x34,a          ; every sprite hidden (another program may have left some)
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld a,PAT_SHOT >> 1      ; the shot patterns: 4-bit 40-43 = slots 20, 21
        ld bc,0x303B
        out (c),a
        ld hl,SHOTPAT - 0x8000 + 0xE000
        ld bc,0x005B            ; 512 bytes
        otir
        otir
        nextreg 0x1C,2          ; the sprite clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, S over L over U, not over the border, sprite 127 on top
        ret
setup_end:

; the sprite palette (16 colours, 8-bit RRRGGGBB; index 0 transparent), in the state page. Written by the build.
        ORG page_end
PALETTE:
        ds 16
page_end2:

        SAVEBIN "dd_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dd_page.bin",0x8000,page_end2-0x8000
        SAVEBIN "dd_setup.bin",0xD000,setup_end-0xD000

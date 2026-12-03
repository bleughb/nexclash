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
;   0xAA23 FD 21 00 62 LD IY,0x6200 (the figures' bullets)        -> JP e_bul (0xAA26's 62 left, never reached)
;   0xAA8C 36 FF / 0xAAC1 36 00  a bullet's dash drawn / erased   -> 1E FF / 1E 00 LD E,n (one M1 as the original; E
;                     dead: the caller loads DE; 3 T less, no screen access)
;   0xAA99, 0xAADA 77  a bullet's ink set / the room's put back  -> 7E LD A,(HL) (A dead)
;   0xB03E.. 0xB0C8 (ten), 0xAE56, 0xAE87, 0xA8F9: 77 LD (HL),A    -> 7E LD A,(HL)
; R: the game takes random numbers from R (19 LD A,R), so every hook leaves R as the original would (card
; patch.preserve-r): the wrappers set R before they enter the original and again on the way out, with the M1
; counts in the comments. Speed: the compositor's and the shot routine's hooks switch to 28 MHz before they enter the
; original (NR 7's bits kept in V_SPD, put back on the way out): their passes no longer reach the screen, have no port,
; HALT or R in them, so they run the same instructions in an eighth of the time, and the sprite work after them fits in
; what that saves (games/dan_dare.md "Pace"). The bullets' original stays at the game's speed (its hits make a beeper
; sound); its hook switches with HLIB_SPEED_IN_SP / OUT_SP (stack form; no RAM in the alt ROM), as the others do.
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
SPR_SHOT EQU 36         ; sprites 36-38: the shots
PAT_SH  EQU 48          ; the shots' patterns 48-58 (even), one per shot and set
BULLETS EQU 0x6200      ; the figures' bullets: 10 x 10 bytes (+0 active, +1 L row bits, +2 screen H, +3..+6 x trail
                        ; (bit 6 not drawn, bit 7 ended), +7 ink 5 or 7)
SPR_BUL EQU 40          ; sprites 40-69: three dashes a bullet; patterns 44 (ink 5) and 45 (ink 7)
PAT_BUL EQU 44
GRP_SHOT EQU 4         ; sprite palette groups (offset): 0 Dan, 1 Treens, 2 the Mekon, 3 mines, 4 shots, 5 bullets
GRP_BUL EQU 5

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
        ld a,r                  ; read = R(site) + 5
        push af
        ld bc,0x243B            ; the game's speed (NR 7), kept for the way out; the original then runs at 28 MHz:
        ld a,7                  ; the same instructions (no port, HALT or R in it), so the same registers, memory and
        out (c),a               ; R, in an eighth of the time
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        nextreg 0x54,STATE
        ld (V_SPD),a
        nextreg 0x54,GAME4
        pop af
        ld b,a
        sub 10
        xor b
        and 0x7F
        xor b
        ld r,a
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
        ld a,r                  ; read = R(site) + 5
        push af
        ld bc,0x243B            ; the game's speed (NR 7), kept for the way out; the original then runs at 28 MHz:
        ld a,7                  ; the same instructions (no port, HALT or R in it), so the same registers, memory and
        out (c),a               ; R, in an eighth of the time
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        nextreg 0x54,STATE
        ld (V_SPD),a
        nextreg 0x54,GAME4
        pop af
        ld b,a
        sub 11
        xor b
        and 0x7F
        xor b
        ld r,a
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
        nextreg 0x54,STATE      ; (28 MHz since e_c0 / e_c1)
neg_fig:
        call fig
        nextreg 0x50,0xFF
        ld a,(V_SPD)
        nextreg 0x54,GAME4
        nextreg 0x07,a          ; the game's own speed again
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
; The table (12 bytes) is saved first (OLDT, in the state page): a later shot's erase (AND NOT at its old cell) can wipe
; an earlier shot's fresh drawing there (two shots one step apart on one path), so each shot shows its shape less what
; later shots erased at its cell this pass. CALL 1, push 1, push 1, LD A,R 2: read = R(site) + 5; the copy runs between
; the read and LD R,A. After LD R,A: pop bc, pop af, push hl, ld hl,nn, ex (sp),hl, jp = 6; the original is at 0xAE33
; after 1 (the CALL): set read - 10.
e_sh:   push af
        push bc
        ld a,r
        push af
        push de
        push hl
        ld bc,0x243B            ; the game's speed (NR 7), kept for the way out; the original then runs at 28 MHz:
        ld a,7                  ; the same instructions (no port, HALT or R in it), so the same registers, memory and
        out (c),a               ; R, in an eighth of the time
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        nextreg 0x54,STATE
        ld (V_SPD),a
        ld hl,SHOTS
        ld de,OLDT
        ld bc,12
        ldir
        nextreg 0x54,GAME4
        pop hl
        pop de
        pop af
        ld b,a
        sub 10
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        push hl
        ld hl,postsh
        ex (sp),hl
        jp 0xAE33
; the original's RET lands here. push x4, LD A,R: read = R0 + 6; after LD R,A: pop x4, ret = 5: set read - 11.
postsh: push af
        push bc
        push de
        push hl
        ld a,r
        push af
        nextreg 0x54,STATE      ; (28 MHz since e_sh)
neg_sh: call shots
        ld a,(V_SPD)
        nextreg 0x54,GAME4
        nextreg 0x07,a          ; the game's own speed again
        pop af
        jp back11

; ---- 0xAA23 LD IY,0x6200: the figures' bullets, then their dashes as sprites ------------------------------------------
; The entries are saved first (BOLD): after the pass the dash map follows the original's dash writes in its own entry
; order. JP 1, push 1, push 1, LD A,R 2: read = R(site) + 5; the copy runs between the read and LD R,A. After LD R,A:
; pop bc, pop af, ld iy (2), push hl, ld hl,nn, ex (sp),hl, jp = 8; the original is at 0xAA27 after 2: read - 11.
e_bul:  push af
        push bc
        ld a,r                  ; read = R(site) + 5 (JP, push, push, LD A,R)
        push af
        push de
        push hl
        ld bc,0x243B            ; the game's speed (NR 7), kept in V_SPD; the original pass then runs at 28 MHz (no port,
        ld a,7                  ; HALT or R in it but its wall-gun hit sequence, which e_hit puts back at the game's speed)
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        nextreg 0x54,STATE
        ld (V_SPD),a
        ld a,(BULLETS + 0)       ; each entry's +0 (active) as it is before the pass: all the dash map uses of it
        ld (BOLD + 0),a
        ld a,(BULLETS + 10)
        ld (BOLD + 10),a
        ld a,(BULLETS + 20)
        ld (BOLD + 20),a
        ld a,(BULLETS + 30)
        ld (BOLD + 30),a
        ld a,(BULLETS + 40)
        ld (BOLD + 40),a
        ld a,(BULLETS + 50)
        ld (BOLD + 50),a
        ld a,(BULLETS + 60)
        ld (BOLD + 60),a
        ld a,(BULLETS + 70)
        ld (BOLD + 70),a
        ld a,(BULLETS + 80)
        ld (BOLD + 80),a
        ld a,(BULLETS + 90)
        ld (BOLD + 90),a
        nextreg 0x54,GAME4
        pop hl
        pop de
        pop af
        ld b,a
        sub 11
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ld iy,BULLETS
        push hl
        ld hl,postbul
        ex (sp),hl
        jp 0xAA27
postbul:
        push af
        push bc
        push de
        push hl
        ld a,r
        push af
        nextreg 0x54,STATE      ; (28 MHz since e_bul, or the game's speed after a wall-gun hit)
neg_bul:
        call bullets
        ld a,(V_SPD)
        nextreg 0x54,GAME4
        nextreg 0x07,a          ; the game's own speed again
        pop af
        jp back11

; ---- 0xAB1D CALL 0xAC52: a bullet has hit a wall gun; the rest of the pass at the game's own speed ----------------------
; The hit sequence (0xAB1D-0xAB2E) plays the gun's beeper sound (0xBFDC) and turns interrupts off and on (0xAC71), so it
; runs at the speed the game had (V_SPD) as the original. CALL 1, push 1, push 1, LD A,R 2: read = R(site) + 5. After
; LD R,A: pop bc, pop af, jp = 3; the original is at 0xAC52 after 1 (the CALL): set read - 7.
e_hit:  push af
        push bc
        ld a,r
        push af
        nextreg 0x54,STATE
        ld a,(V_SPD)
        nextreg 0x54,GAME4
neg_hit:
        nextreg 0x07,a
        pop af
        ld b,a
        sub 7
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        jp 0xAC52

; ---- hide every sprite, then the original instruction(s) --------------------------------------------------------------
; JP 1, push 1, push 1, LD A,R 2: read = R(site) + 5; the tail after LD R,A is HIDE_OUT's pops (2) + the emulated
; instructions + jp.
        MACRO HIDE_IN negl, what
        push af
        push bc
        ld a,r
        push af
        HLIB_SPEED_IN_SP
negl:   call what
        HLIB_SPEED_OUT_SP
        pop af
        ENDM

; 0xB556 LD DE,33 (original to 0xB559: 1 M1). After LD R,A: pop bc, pop af, ld de, jp = 4 -> set read + 1 - 4 - 5.
e_clr:  HIDE_IN neg_clr, hidclr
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
e_pnl:  HIDE_IN neg_pnl, hidclr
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
e_fad:  HIDE_IN neg_fad, hidall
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

; hidclr: every sprite hidden and the dash map emptied (the play-area clear and the panel wipe the dashes). A, F, B, C
; lost; the state page mapped for the clear only.
hidclr: call hidall
        push hl
        push de
        nextreg 0x54,STATE
        ld hl,DMAP
        ld de,DMAP + 1
        ld bc,767
        ld (hl),0
        ldir
        nextreg 0x54,GAME4
        pop de
        pop hl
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
V_GRP:  db 0            ; this figure's palette group << 4
V_SPD:  db 0            ; the game's speed (NR 7 bits 1-0) while a hooked original runs at 28 MHz
V_ESH:  ds 10           ; per bullet entry: 1 while its dash sprites may be shown (set when active, cleared once hidden)
V_CTR:  dw 0,0,0        ; the colour table row of sprite rows 0, 1, 2 (line 0, 16, 32)
V_RB8:  dw 0            ; V_ROWB - 8 and V_ROWB - 4: from the end of a line's bytes to the next row
V_RB4:  dw 0
V_R:    db 0            ; the next line to send
V_NL:   db 0            ; data lines left
V_E:    db 0            ; this sprite's first byte column (0 or 2)
V_C1Z:  db 0            ; 2 when its second column is past the width (always zeros), else 0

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
        ld l,a                  ; its palette group (offset << 4): GROUP (aligned) + type
        ld h,GROUP >> 8
        ld a,(hl)
        ld (V_GRP),a
        ld a,l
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
        ld hl,(V_ROWB)          ; the rows of sprite rows 0, 1, 2: CT, + 16 rows, + 32 rows
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld (V_CTR),hl
        add hl,de
        ld (V_CTR + 2),hl
        add hl,de
        ld (V_CTR + 4),hl
        ld hl,(V_ROWB)          ; the row strides less the bytes a line sends: 8 (two columns) and 4 (one)
        ld de,-8
        add hl,de
        ld (V_RB8),hl
        ld de,4
        add hl,de
        ld (V_RB4),hl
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
        ld a,(V_GRP)            ; the kind's palette group, X8 (x is under 512: H is 0 or 1)
        or h
        nextreg 0x37,a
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
        ; the 16 lines from figure line r = 16 sr: HL = V_CTR[sr] + 4 E, the type's colour table row by row (V_ROWB
        ; bytes a row, 4 a byte column). n = H - r data lines (at most 16), sent in runs of one character row each:
        ; a run's two columns are each data or zeros (its row's mask byte, bit 7 - column, or past the width); then
        ; 16 - n zero lines.
        ld a,b
        ld (V_R),a
        rrca
        rrca
        rrca                    ; 2 sr
        ld hl,V_CTR
        add a,l
        ld l,a                  ; V_CTR does not cross a 256-byte boundary
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,e
        ld (V_E),a
        add a,a
        add a,a
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a                  ; + 4 E
        ld a,e                  ; the second column past the width: always zeros
        inc a
        ld d,a
        ld a,(V_W)
        cp d
        ld a,0
        jr z,.p1
        jr nc,.p0
.p1:    ld a,2
.p0:    ld (V_C1Z),a
        ld a,(V_H)
        sub b
        cp 16
        jr c,.n
        ld a,16
.n:     ld (V_NL),a             ; data lines
        neg
        add a,16
        push af                 ; zero lines after them
        ld c,0x5B
.run:   ld a,(V_TOP)            ; (top & 7) + r: the character row and the lines left in it
        and 7
        ld b,a
        ld a,(V_R)
        add a,b
        ld b,a
        and 7
        neg
        add a,8
        ld d,a
        ld a,(V_NL)
        cp d
        jr nc,.rl
        ld d,a                  ; D = this run's lines
.rl:    ld a,b
        rrca
        rrca
        rrca
        and 0x1F
        add a,15
        ld (.mi+2),a            ; (code in RAM: the state page)
.mi:    ld a,(ix+15)            ; the row's mask byte
        ld b,a
        ld a,(V_E)
        or a
        jr z,.e0
        sla b
        sla b
.e0:    ld a,(V_C1Z)            ; kind: bit 0 the first column zeros, bit 1 the second
        bit 7,b
        jr z,.k0
        or 1
.k0:    bit 6,b
        jr z,.k1
        or 2
.k1:    ld b,d                  ; B = lines
        ld e,a
        ld a,(V_R)
        add a,d
        ld (V_R),a
        ld a,(V_NL)
        sub d
        ld (V_NL),a
        ld a,e
        or a
        jr z,.dd
        dec a
        jr z,.zd
        dec a
        jr z,.dz
        ld de,(V_ROWB)          ; both zeros
        xor a
.zz:    out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        add hl,de
        djnz .zz
        jr .nr
.dd:    ld de,(V_RB8)           ; both columns' data
.ddl:   outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        add hl,de
        djnz .ddl
        jr .nr
.dz:    ld de,(V_RB4)           ; the first column's data, the second zeros
        xor a
.dzl:   outinb
        outinb
        outinb
        outinb
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        add hl,de
        djnz .dzl
        jr .nr
.zd:    ld de,4                 ; the first column zeros, the second's data
        add hl,de
        ld de,(V_RB4)
        xor a
.zdl:   out (c),a
        out (c),a
        out (c),a
        out (c),a
        outinb
        outinb
        outinb
        outinb
        add hl,de
        djnz .zdl
        ld de,-4
        add hl,de
.nr:    ld a,(V_NL)
        or a
        jp nz,.run
        pop af                  ; the zero lines
        or a
        jr z,.done
        ld b,a
        xor a
.zl:    out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        djnz .zl
.done:  pop bc
        ret
.none:  ld a,(V_N)              ; no lines or columns: hidden
        add a,c
        nextreg 0x34,a
        nextreg 0x38,0
        pop bc
        ret

; shots: the three wall-gun shots shown where the original has them drawn (bit 7 of +0): shape by direction & 3,
; less the rows of every later shot (j > k) that was drawn before this pass at the same cell (its saved flags, y, x)
; and so erased it there with its saved direction's shape. A pattern per shot, double buffered (sets 0 / 1: patterns
; 48 + 2 k and 54 + 2 k, each the first half of a slot of its own), colours from SHOTCT. The table before the pass: OLDT (e_sh).
shots:  ld c,0                  ; k (OLDT: the table before the pass, saved by e_sh)
sh_k:   ld a,c
        add a,SPR_SHOT
        nextreg 0x34,a
        ld a,c
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,SHOTS
        add hl,de               ; HL = the shot's entry now
        bit 7,(hl)
        jp z,sh_hide
        push hl
        ld hl,ER
        ld b,8
        xor a
sh_z:   ld (hl),a
        inc hl
        djnz sh_z
        pop hl
        ld b,c
sh_j:   inc b
        ld a,b
        cp 3
        jr nc,sh_build
        push hl
        push bc
        add a,a
        add a,a
        ld e,a
        ld d,0
        push hl
        ld hl,OLDT
        add hl,de
        ex de,hl                ; DE = the later shot's saved entry
        pop hl
        ld a,(de)
        bit 7,a
        jr z,sh_jn
        inc hl
        inc de
        ld a,(de)
        cp (hl)                 ; the same y
        jr nz,sh_jn
        inc hl
        inc de
        ld a,(de)
        cp (hl)                 ; the same x
        jr nz,sh_jn
        inc de
        ld a,(de)
        call shape              ; HL = its shape's 8 bytes
        ld de,ER
        ld b,8
sh_or:  ld a,(de)
        or (hl)
        ld (de),a
        inc hl
        inc de
        djnz sh_or
sh_jn:  pop bc
        pop hl
        jr sh_j
sh_build:
        push hl
        ld hl,V_SHS             ; the set not shown
        ld e,c
        ld d,0
        add hl,de
        ld a,(hl)
        xor 1
        ld (hl),a
        ld b,a
        add a,a
        add a,b                 ; 3 set
        add a,c                 ; + k
        add a,a
        add a,PAT_SH            ; pattern 48 + 2 (3 set + k): the first half of slot 24 + 3 set + k
        ld (V_SHP),a
        srl a
        push bc
        ld bc,0x303B
        out (c),a
        pop bc
        pop hl
        push hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; direction
        and 3
        add a,a
        add a,a
        add a,a
        add a,a
        add a,a                 ; 32 d
        ld e,a
        ld d,0
        ld hl,SHOTCT
        add hl,de               ; the shape's colour rows
        ld de,ER
        ld b,8
sh_r:   push bc
        ld a,(de)               ; erased bits of this row
        ld c,a
        ld b,4
sh_q:   ld a,(hl)
        rl c
        jr nc,sh_q1
        and 0x0F                ; the left pixel erased
sh_q1:  rl c
        jr nc,sh_q2
        and 0xF0                ; the right pixel erased
sh_q2:  push bc
        ld bc,0x5B
        out (c),a
        pop bc
        inc hl
        djnz sh_q
        xor a
        push bc
        ld bc,0x045B            ; the right half of the row
sh_z4:  out (c),a
        djnz sh_z4
        pop bc
        inc de
        pop bc
        djnz sh_r
        ld b,64                 ; rows 8-15
        push bc
        ld bc,0x5B
        xor a
        pop bc
sh_z64: push bc
        ld bc,0x5B
        out (c),a
        pop bc
        djnz sh_z64
        ld a,c                  ; the shot's sprite again (port 0x303B also selected sprite 24-29)
        add a,SPR_SHOT
        nextreg 0x34,a
        pop hl
        push hl
        inc hl
        ld d,(hl)               ; y
        inc hl
        ld a,(hl)               ; x byte
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        add a,32
        nextreg 0x35,a
        ld a,h
        adc a,0
        and 1
        ld e,a
        ld a,d
        add a,32
        nextreg 0x36,a
        ld a,e
        or GRP_SHOT << 4        ; the shots' palette group, X8
        nextreg 0x37,a
        ld a,(V_SHP)
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,0x80               ; 4-bit, N6 = 0 (the first half)
        nextreg 0x39,a
        pop hl
        jr sh_n
sh_hide:
        nextreg 0x38,0
sh_n:   inc c
        ld a,c
        cp 3
        jp nz,sh_k
        ret

; shape: A = direction -> HL = the shot's 8 graphic bytes (the game's table 0xC235, by direction & 3)
shape:  and 3
        add a,a
        ld l,a
        ld h,0
        ld de,49717
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret

OLDT:   ds 12
BOLD:   ds 100              ; the bullets' entries before the pass: +0 (active) of each, at the entries' stride
ER:     ds 8
V_SHS:  db 0,0,0
V_SHP:  db 0

; bullets: first the dash map (DMAP, a bit per screen byte) follows the pass in the original's entry order: an entry
; active before it drew its new head when +3 is a plain x (bits 7-5 clear) in a cell without the map's bit 7, then
; erased its tail (+6 now = +5 before) when that is a plain or bit-5 x (bits 7-6 clear) without the map's bit 7. A
; later entry's erase can so wipe an earlier entry's fresh dash, as on the original's screen. Then each entry's trail
; +3, +4, +5 shows as 8 x 1 dash sprites where the map has a dash. Ink from +7: 5 cyan, 7 white.
bullets:
        ld hl,BOLD
        ld de,BULLETS
        ld b,10
bm_k:   push bc
        push hl
        push de
        ld a,(hl)               ; active before the pass?
        or a
        jr z,bm_n
        ex de,hl                ; HL = the entry now, DE = before
        push hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; the head now
        and 0xE0
        jr nz,bm_e
        ld a,(hl)
        pop hl
        push hl
        call bm_addr            ; HL = the screen byte of x A on the entry's line; Z when the cell's map bit 7 is clear
        call z,dm_set
bm_e:   pop hl                  ; the entry now
        ld a,l
        add a,6
        ld l,a
        ld a,h
        adc a,0
        ld h,a                  ; +6
        ld a,(hl)
        and 0xC0
        jr nz,bm_n
        ld a,(hl)
        ld bc,-6
        add hl,bc
        call bm_addr
        call z,dm_clr
bm_n:   pop de
        pop hl
        ld bc,10
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        pop bc
        djnz bm_k
        ; the sprites
        ld hl,BULLETS
        ld e,SPR_BUL
        ld b,10
bl_k:   push bc
        push hl                 ; the entry
        ld a,(hl)
        or a
        jp z,bl_free
        ld a,10                 ; this entry may show dash sprites now
        sub b
        add a,V_ESH & 0xFF
        ld l,a
        ld h,V_ESH >> 8
        ld (hl),1
        pop hl
        push hl
        ld d,3                  ; positions +3, +4, +5
        inc hl
        inc hl
        inc hl
bl_j:   ld a,e
        nextreg 0x34,a
        push hl
        push de
        ld a,(hl)
        and 0xC0
        jr nz,bl_hid2           ; never drawn there
        ld a,(hl)
        ld hl,4
        add hl,sp
        ld c,(hl)
        inc hl
        ld h,(hl)
        ld l,c                  ; the entry
        push hl
        call bm_addr            ; HL = the screen byte
        call dm_test
        pop bc                  ; BC = the entry
        jr z,bl_hid2            ; not on the screen (never drawn, or wiped)
        push hl                 ; the screen byte
        ld a,c                  ; the ink: entry + 7
        add a,7
        ld c,a
        ld a,b
        adc a,0
        ld b,a
        ld a,(bc)
        and 2
        rrca
        add a,PAT_BUL
        ld e,a                  ; pattern: 44 ink 5, 45 ink 7
        pop hl
        ld d,h
        ld b,l                  ; D = screen H, B = screen L
        ld a,l
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        add a,32
        nextreg 0x35,a          ; x = 8 x byte + 32
        ld a,h
        adc a,0
        and 1
        ld c,a                  ; X8
        ld a,b                  ; y = (H & 7) | (L >> 2 & 0x38) | (H << 3 & 0xC0), + 32
        rrca
        rrca
        and 0x38
        ld l,a
        ld a,d
        and 7
        or l
        ld l,a
        ld a,d
        rlca
        rlca
        rlca
        and 0xC0
        or l
        add a,32
        nextreg 0x36,a
        ld a,c
        or GRP_BUL << 4         ; the bullets' palette group, X8
        nextreg 0x37,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        pop de
        pop hl
        jr bl_nx
bl_hid2:
        pop de
        pop hl
        nextreg 0x38,0
bl_nx:  inc hl
        inc e
        dec d
        jp nz,bl_j
        jr bl_n
bl_free:
        ld a,10                 ; a free entry: its three sprites hidden, unless none is shown since it was last
        sub b
        add a,V_ESH & 0xFF
        ld l,a
        ld h,V_ESH >> 8
        ld a,(hl)
        or a
        jr z,bl_skip
        ld (hl),0
        ld b,3
bl_h:   ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz bl_h
        jr bl_n
bl_skip:
        ld a,e
        add a,3
        ld e,a
bl_n:   pop hl
        ld bc,10
        add hl,bc
        pop bc
        dec b
        jp nz,bl_k
        ret

; bm_addr: A = an x position (bits 0-4), HL = the entry -> HL = its screen byte (L = +1 | x, H = +2); Z when the cell
; map's bit 7 (scenery in front) is clear. A, F lost; BC, DE kept.
bm_addr:
        and 31
        inc hl
        or (hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        ld a,h
        rrca
        rrca
        rrca
        and 3
        add a,0x5C
        ld h,a
        bit 7,(hl)
        pop hl
        ret

; dm_bit: HL = a screen byte (0x4000-0x57FF) -> HL = its DMAP byte, A = its bit. BC kept.
; dm_set / dm_clr / dm_test: that bit set / cleared / tested (NZ = a dash). A, F lost; HL kept.
dm_bit: push bc
        ld a,l
        and 7
        ld b,a
        ld a,1
        jr z,.s0
.s:     rlca
        djnz .s
.s0:    ld c,a
        ld a,h
        sub 0x40
        ld h,a
        srl h                   ; (offset) >> 3
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,h
        add a,DMAP >> 8
        ld h,a
        ld a,c
        pop bc
        ret
dm_set: push hl
        call dm_bit
        or (hl)
        ld (hl),a
        pop hl
        ret
dm_clr: push hl
        call dm_bit
        cpl
        and (hl)
        ld (hl),a
        pop hl
        ret
dm_test:
        push hl
        call dm_bit
        and (hl)
        pop hl
        ret

; the colour table directory, 3 bytes a type (64): page (from CTP), address in slot 0; DIR2 the mirrored blocks.
; Written by the build.
DIR:    ds 192
DIR2:   ds 192
; bit 0 per type: its graphics are mirrored now (the game flips them in place when a figure turns)
MIRB:   ds 64
; the bullets' two dash patterns (4-bit, 128 bytes each), uploaded by the setup; the shots' colour rows (4 directions x
; 8 rows x 4 pattern bytes). Written by the build.
DASHPAT:
        ds 256
SHOTCT: ds 128
        ALIGN 256
DMAP:   ds 768              ; a bit per screen byte 0x4000-0x57FF: a bullet's dash is there (as on the original's screen)
; per type: its kind's palette group << 4 (Dan, Treens, the Mekon, mines); 256-aligned (DMAP is 3 pages). Written
; by the build.
GROUP:  ds 64
page_end:

; ---- setup (stub bank, 0xD000; the state page is at 0xE000 here) -----------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0 (auto-increment), from index 0: six groups of 16, 9-bit
        nextreg 0x40,0
        ld hl,PALETTE - 0x8000 + 0xE000
        ld b,192                ; 96 entries, two NR 0x44 writes each (RRRGGGBB, then blue's low bit)
.p:     ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .p
        nextreg 0x4B,0          ; 4-bit index 0 transparent
        xor a
.h:     nextreg 0x34,a          ; every sprite hidden (another program may have left some)
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld a,PAT_BUL >> 1       ; the dash patterns: 4-bit 44-45 = slot 22
        ld bc,0x303B
        out (c),a
        ld hl,DASHPAT - 0x8000 + 0xE000
        ld bc,0x005B            ; 256 bytes
        otir
        nextreg 0x1C,2          ; the sprite clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, S over L over U, not over the border, sprite 127 on top
        ret
setup_end:

; the sprite palette: six groups (Dan, Treens, the Mekon, mines, shots, bullets) of 16 9-bit colours, two bytes each
; for NR 0x44 (RRRGGGBB, then blue's low bit); index 0 transparent. In the state page; written by the build.
        ORG page_end
PALETTE:
        ds 192
page_end2:

        SAVEBIN "dd_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dd_page.bin",0x8000,page_end2-0x8000
        SAVEBIN "dd_setup.bin",0xD000,setup_end-0xD000

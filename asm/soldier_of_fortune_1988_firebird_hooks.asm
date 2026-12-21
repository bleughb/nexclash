; Soldier of Fortune (1988, 48K) - figures as hardware sprites OVER the game's own XOR figures
; (card patch.xor-overlay-keep-ula). Every ULA pixel write stays as the original: the plotters XOR onto the screen.
; The plotters' figure-cell colour fills are sent into ROM by their OR operand (engine colour sites, not in this file),
; so the cells keep the scenery's colour and the sprites carry the figure colour. The text printer's cell writes cut
; the figure pixels they overwrite from the sprites (local.text.cell), as the original's text covers the figures.
; The renderer (local.scene.entry) draws the scenery a tile row at a time and runs the figure list between rows; the
; list loop (local.list.next) dispatches one entry at local.list.dispatch (JP (IX) to the entry's plotter) and every
; plotter ends with a JP back to the list loop. So one figure's plot runs from the dispatch to the next list loop
; head, with interrupts off, and the plotter uses SP as a data pointer.
;   dispatch : copy the screen window at DE (WIN_W bytes x WIN_H rows, the low byte wrapping as the plotters' INC E)
;   loop head: XOR the window with that copy = exactly the pixels the plot toggled = the figure's ink; upload it as
;              SPR_W x SPR_H 16 x 16 4-bit patterns and show them in the entry's ink colour
;   scene entry and the clear: hide every figure sprite (the next pass redraws the scenery over the old figures)
; No hook writes the game's stack: each maps its own Next page at slot 4 by NEXTREG (no register, no flag changed),
; keeps the game's SP there and runs on its own stack in that page. Hooks live in alt ROM image 1.
; No game address in this file: SITE_* come from docs/sites/soldier_of_fortune_1988_firebird.json, HW_* from hwaddr.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HKPAGE  EQU 26                  ; not-address: Next page of the hooks' own RAM (bank 13, first half)
LOPAGE  EQU 4                   ; not-address: slot 4's own page in a 48K game (bank 2, first half)
MMU4    EQU HW_NR_MMU0+4
SLOT4   EQU 4*0x2000            ; not-address: where slot 4 starts in the CPU's view
V_SP    EQU SLOT4+0x00          ; not-address: the game's SP while a hook runs (offsets in the hook page)
V_PEND  EQU SLOT4+0x02          ; not-address: 1 = a dispatched figure's window is saved, its sprite not yet shown
V_N     EQU SLOT4+0x03          ; not-address: figures shown since the last scene entry or clear
V_USED  EQU SLOT4+0x04          ; not-address: sprites in use (V_N x SPR_N)
V_DE    EQU SLOT4+0x06          ; not-address: the dispatched figure's screen address
V_OVF   EQU SLOT4+0x08          ; not-address: figures past MAXFIG (counted, left to the ULA)
V_PAL   EQU SLOT4+0x0A          ; not-address: palette offset << 4 of the figure being shown
V_Y     EQU SLOT4+0x0B          ; not-address: the figure's top sprite row, sprite coordinates
V_X     EQU SLOT4+0x0C          ; not-address: the figure's left sprite column, sprite coordinates (9 bits)
V_K     EQU SLOT4+0x0E          ; not-address: the figure's first sprite and pattern number
V_TD    EQU SLOT4+0x10          ; not-address: the text cell's first byte address (text cut)
V_TK    EQU SLOT4+0x12          ; not-address: the figure the text cut is at
V_TC    EQU SLOT4+0x13          ; not-address: 1 = the text cut zeroed a byte of that figure
V_TY    EQU SLOT4+0x14          ; not-address: the text cell's pixel row + 7
V_TX    EQU SLOT4+0x15          ; not-address: the text cell's column
V_TJP   EQU SLOT4+0x16          ; not-address: the text hook's path: t_fast with no figure shown, else t_cut
V_NJP   EQU SLOT4+0x18          ; not-address: the list loop hook's path: n_fast with no plot pending, else n_end
V_HL    EQU SLOT4+0x1A          ; not-address: the caller's HL while the text hook picks its path
V_TP    EQU SLOT4+0x1C          ; not-address: the pattern number the text cut's resend is at
FIGDE   EQU SLOT4+0x20          ; not-address: each shown figure's screen address (2 bytes x MAXFIG)
FIGYX   EQU SLOT4+0x60          ; not-address: each shown figure's pixel row and column (2 bytes x MAXFIG)
TABLE   EQU SLOT4+0x400         ; not-address: a byte -> four 4-bit pattern bytes (ink = index 1), built by the engine
STACK   EQU SLOT4+0xA00         ; not-address: top of the hooks' own stack (0x800-0x9FF)
FIGBUF  EQU SLOT4+0xA00         ; not-address: figure n's window, 256 bytes each: saved at the dispatch, XORed in place
                                ; with the screen at the loop head = its toggled bits, kept while its sprites show
WIN_W   EQU 6                   ; not-address: window width in bytes (plots measured up to 4)
WIN_H   EQU 32                  ; not-address: window height in rows (plots measured up to 24)
SPR_W   EQU 3                   ; not-address: sprites across a window (48 pixels)
SPR_H   EQU 2                   ; not-address: sprites down a window (32 rows)
SPR_N   EQU SPR_W*SPR_H
MAXFIG  EQU 21                  ; not-address: 21 x 6 = 126 sprites and patterns
PATPORT EQU 0x5B                ; not-address: sprite pattern upload port (low byte)
OFFSCR  EQU HIGH HW_ATTR        ; not-address: high byte just past the pixel area

        MACRO ENTER
        nextreg MMU4,HKPAGE
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP        ; the caller's speed kept on the hooks' own stack, then 28 MHz
        ENDM
        MACRO LEAVE
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg MMU4,LOPAGE
        ENDM

        ORG 0x386E
; ---- local.list.dispatch: LD (list_ptr),SP / JP (IX) ----------------------------------------------------------------
e_disp: ld (SITE_LOCAL_VAR_LIST_PTR),sp     ; as the game (SP = the next entry)
        ENTER
        call fig_start
        LEAVE
        jp (ix)

; ---- local.list.next: LD HL,(list_ptr) displaced; every plot ends here, so does the list's first entry --------------
; The path is picked by a vector in the hook page (no test, no flag changed; HL is the displaced load's anyway): with no
; plot pending (most calls) the hook is the displaced load and nothing else, at the game clock.
e_next: nextreg MMU4,HKPAGE
        ld hl,(V_NJP)
        jp (hl)
n_fast: nextreg MMU4,LOPAGE
        ld hl,(SITE_LOCAL_VAR_LIST_PTR)
        jp SITE_LOCAL_LIST_NEXT+3
n_end:  ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        HLIB_SPEED_IN_SP                ; 28 MHz before any work
        push de
        call fig_end
        pop de
        pop af                          ; HLIB_SPEED_OUT_SP written out for the negative control's label
neg_spd: nextreg 0x07,a
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg MMU4,LOPAGE
        ld hl,(SITE_LOCAL_VAR_LIST_PTR)
        jp SITE_LOCAL_LIST_NEXT+3

; ---- local.scene.entry: LD (scene_sp),SP displaced; a new pass redraws the scenery: hide the figures ---------------
e_scene: ld (SITE_LOCAL_VAR_SCENE_SP),sp
        ENTER
neg_scene:
        call hide_used
        LEAVE
        jp SITE_LOCAL_SCENE_ENTRY+4

; ---- local.clear.pixels: LD HL,screen displaced; the whole screen is cleared: hide the figures ----------------------
e_clear: ENTER
neg_clear:
        call hide_used
        LEAVE
        ld hl,HW_SCREEN
        jp SITE_LOCAL_CLEAR_PIXELS+3

; ---- local.text.cell: LD DE,(text_pos) displaced; the printer then writes the 8 rows of one cell over whatever is
; there (LD (DE),A), so in the original any figure pixels in those 8 bytes are gone: cut them from the shown sprites.
; The path is picked by a vector in the hook page, with no test and no flag changed (F is kept: the printer returns the
; carry of its ADD HL,DE): with no figure shown the hook is the displaced load; else 28 MHz before any test.
e_text: nextreg MMU4,HKPAGE
        ld (V_HL),hl
        ld hl,(V_TJP)
        jp (hl)
t_fast: ld hl,(V_HL)
        nextreg MMU4,LOPAGE
        ld de,(SITE_LOCAL_VAR_TEXT_POS)
        jp SITE_LOCAL_TEXT_CELL+4
t_cut:  ld hl,(V_HL)
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
neg_text:
        call text_cut
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg MMU4,LOPAGE
        ld de,(SITE_LOCAL_VAR_TEXT_POS)
        jp SITE_LOCAL_TEXT_CELL+4

; The cell's 8 bytes are (D+r, E), r = 0..7 (the printer's INC D). Zero them in every shown figure's window and upload
; again only the patterns of that figure's sprites that lost a pixel (V_TC: bit k = sprite k).
text_cut:
        ld de,(SITE_LOCAL_VAR_TEXT_POS)
        ld (V_TD),de
        call rowcol                     ; A = pixel row, C = column of DE
        add a,7
        ld (V_TY),a
        ld a,c
        ld (V_TX),a
        xor a
.fig:   ld (V_TK),a
        ld hl,V_N
        cp (hl)
        ret nc
        add a,a                         ; overlap test first: rows y0..y0+31, columns x0..x0+5 (a window that reaches
        add a,LOW FIGYX                 ; past column 31 wraps its low byte: always walked)
        ld l,a
        ld h,HIGH FIGYX
        inc l
        ld a,(hl)
        dec l
        cp 32-WIN_W+1
        jr nc,.walk
        ld b,a
        ld a,(V_TX)
        sub b
        cp WIN_W
        jr nc,.skip
        ld a,(V_TY)
        sub (hl)                        ; (cell row + 7) - y0
        jr c,.skip
        cp 39
        jr nc,.skip
.walk:  ld a,(V_TK)
        add a,a
        add a,LOW FIGDE
        ld l,a
        ld h,HIGH FIGDE
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                          ; HL = the figure's screen address
        ld a,(V_TK)
        add a,HIGH FIGBUF
        ld d,a
        ld e,0                          ; DE = its window
        xor a
        ld (V_TC),a
        ld b,WIN_H
.row:   ld a,(V_TD+1)
        ld c,a
        ld a,h
        sub c
        cp 8
        jr nc,.next                     ; this row's H is not one of the cell's
        ld a,(V_TD)
        ld c,a
        push bc
        push hl
        push de
        ld b,WIN_W
.col:   ld a,l
        cp c
        jr nz,.keep
        ld a,(de)
        or a
        jr z,.keep                      ; no figure pixel in this byte: nothing to cut or send
        xor a
        ld (de),a
        push hl
        ld a,WIN_W
        sub b                           ; the byte's column in the window, 0..5 (no borrow: carry clear)
        rra                             ; its sprite column, 0..2
        ld l,a
        ld a,e
        cp 16*WIN_W                     ; carry = the top row of sprites
        ld a,l
        jr c,.top
        add a,SPR_W
.top:   ld h,a                          ; sprite k = 0..5 -> bit k of V_TC
        inc h
        xor a
        scf
.bit:   rla
        dec h
        jr nz,.bit
        ld hl,V_TC
        or (hl)
        ld (hl),a
        pop hl
.keep:  inc e
        inc l
        djnz .col
        pop de
        pop hl
        pop bc
.next:  ld a,e
        add a,WIN_W
        ld e,a
        call down
        jr c,.done
        djnz .row
.done:  ld a,(V_TC)
        or a
        ld a,(V_TK)
        call nz,upmask
.skip:  ld a,(V_TK)
        inc a
        jp .fig

; DE = a screen address -> A = its pixel row, C = its column (B kept)
rowcol: ld a,e
        and 31
        ld c,a
        ld a,d
        and 0x18
        rlca
        rlca
        rlca
        ld l,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or l
        ld l,a
        ld a,d
        and 7
        or l
        ret

; DE = the figure's screen address. Save the window, or mark nothing pending (off the pixel area, or too many figures).
fig_start:
        ld a,d
        sub HIGH HW_SCREEN
        cp OFFSCR-HIGH HW_SCREEN
        jr nc,.off
        ld a,(V_N)
        cp MAXFIG
        jr nc,.full
        ld (V_DE),de
        ld a,(V_N)
        add a,a
        add a,LOW FIGDE
        ld l,a
        ld h,HIGH FIGDE
        ld (hl),e
        inc l
        ld (hl),d                       ; FIGDE[n] = DE (the text cut walks this window)
        ld a,1
        ld (V_PEND),a
        ld hl,n_end
        ld (V_NJP),hl                   ; the list loop hook ends this plot
        ex de,hl
        ld a,(V_N)
        add a,HIGH FIGBUF
        ld d,a
        ld e,0                          ; DE = FIGBUF + 256 x n
        ld b,WIN_H
.row:   push hl
        ld c,WIN_W
.col:   ld a,(hl)
        ld (de),a
        inc e
        inc l
        dec c
        jr nz,.col
        pop hl
        call down
        jr c,.zero
        djnz .row
        ret
.zero:  dec b                   ; rows past the bottom of the screen: nothing there
        ret z
.z1:    ld c,WIN_W
        xor a
.z2:    ld (de),a
        inc e
        dec c
        jr nz,.z2
        djnz .z1
        ret
.full:  ld hl,(V_OVF)
        inc hl
        ld (V_OVF),hl
.off:   xor a
        ld (V_PEND),a
        ld hl,n_fast
        ld (V_NJP),hl
        ret

; HL = the screen row below (screen address order); carry set when that is past the pixel area.
down:   inc h
        ld a,h
        and 7
        ret nz
        ld a,l
        add a,32
        ld l,a
        jr c,.t
        ld a,h
        sub 8
        ld h,a
        or a
        ret
.t:     ld a,h
        cp OFFSCR
        ccf
        ret

; After a plot: the toggled bits of the window become sprites V_K .. V_K+5 in the entry's ink.
fig_end:
        ld a,(V_PEND)
        or a
        ret z
        xor a
        ld (V_PEND),a
        ld hl,n_fast
        ld (V_NJP),hl
        ld hl,(V_DE)
        ld a,(V_N)
        add a,HIGH FIGBUF
        ld d,a
        ld e,0
        ld b,WIN_H
.row:   push hl
        ld c,WIN_W
.col:   ld a,(de)               ; in place: saved XOR now = the toggled bits (rows past the bottom stay 0)
        xor (hl)
        ld (de),a
        inc e
        inc l
        dec c
        jr nz,.col
        pop hl
        call down
        jr c,.pat
        djnz .row
.pat:   ld a,0x3F                       ; every sprite of the figure
        ld (V_TC),a
        ld a,(V_N)
        call upmask
        jr fig_attrs

; The shown figure's 6 sprites: position and the entry's ink (V_K from upmask).
fig_attrs:
        ld de,(V_DE)                    ; FIGYX[n] = its pixel row and column (the text cut's overlap test)
        call rowcol
        ld b,a
        ld a,(V_N)
        add a,a
        add a,LOW FIGYX
        ld l,a
        ld h,HIGH FIGYX
        ld (hl),b
        inc l
        ld (hl),c
        ld a,(SITE_LOCAL_VAR_FIG_ATTR)  ; palette offset = ink + 8 x BRIGHT
        ld b,a
        and 7
        bit 6,b
        jr z,.nb
        or 8
.nb:    rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        ld de,(V_DE)            ; y = the pixel row of DE, x = its column x 8; both + 32 (sprite coordinates)
        ld a,d
        and 0x18
        rlca
        rlca
        rlca
        ld c,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or c
        ld c,a
        ld a,d
        and 7
        or c
neg_y:  add a,32
        ld (V_Y),a
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_X),hl
        ld a,(V_K)
        ld e,a
        ld a,(V_Y)
        ld d,a
        ld b,SPR_H
.aj:    ld hl,(V_X)
        ld c,SPR_W
.ai:    ld a,e
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,d
        nextreg 0x36,a
        ld a,(V_PAL)
        or h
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
        push bc
        ld bc,16
        add hl,bc
        pop bc
        inc e
        dec c
        jr nz,.ai
        ld a,d
        add a,16
        ld d,a
        djnz .aj
        ld a,(V_N)
        inc a
        ld (V_N),a
        ld a,e
        ld (V_USED),a
        ld hl,t_cut
        ld (V_TJP),hl                   ; a figure is shown: the text hook cuts
        ret

; A = figure n, V_TC = which of its sprites to send (bit k = sprite k: 0x3F after a plot, the cut ones after a text
; cut): those patterns from its window FIGBUF + 256 x n, as patterns 6n + k (V_K = 6n, the figure's first sprite).
upmask: ld b,a
        add a,a
        add a,b
        add a,a
        ld (V_K),a
        ld (V_TP),a                     ; pattern 6n = sprite 0
        ld a,b
        add a,HIGH FIGBUF
        ld d,a
        ld e,0
.k:     ld hl,V_TC
        srl (hl)
        jr nc,.nx
        push de
        ld a,(V_TP)
        srl a                           ; 4-bit pattern p: slot p >> 1, second half when p is odd
        jr nc,.ev
        or 0x80
.ev:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,16
.sr:    push af
        ld a,(de)
        call emit
        inc e
        ld a,(de)
        call emit
        ld a,e
        add a,WIN_W-1
        ld e,a
        pop af
        dec a
        jr nz,.sr
        pop de
.nx:    ld a,(V_TC)
        or a
        ret z
        ld hl,V_TP
        inc (hl)
        ld a,e
        add a,2
        cp WIN_W
        jr nz,.st
        ld a,16*WIN_W                   ; the next row of sprites
.st:    ld e,a
        jr .k

; A = 8 pixels -> four pattern bytes through TABLE
emit:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,HIGH TABLE
        ld h,a
        ld c,PATPORT
        outi
        outi
        outi
        outi
        ret

hide_used:
        ld a,(V_USED)
        or a
        jr z,.done
        ld b,a
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
.done:  xor a
        ld (V_USED),a
        ld (V_N),a
        ld (V_PEND),a
        ld hl,t_fast
        ld (V_TJP),hl
        ld hl,n_fast
        ld (V_NJP),hl
        ret
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0
        ld hl,colours           ; offset n, index 1 = Spectrum colour n (BRIGHT for n >= 8)
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit transparency: index 0
        xor a
.h:     nextreg 0x34,a          ; every sprite hidden
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; sprite clip window = the ULA screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites visible, not over the border, on top
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sf_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sf_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

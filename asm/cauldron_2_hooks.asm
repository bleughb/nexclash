; Cauldron II: The Pumpkin Strikes Back (Palace Software, 1986, 48K) - every figure a hardware sprite OVER the
; game's own XOR pixels (overlay, card patch.xor-overlay-keep-ula); the plotter's attribute XOR moved off the
; screen into a delta that the game's one attribute reader adds back (card patch.attribute-shadow, delta form).
;
; A plot: CALL 0xE047 shifts graphic A (table 0xE996: bytes a row, rows, address; 155 graphics) into a buffer, then
;   0xDF6A (10 callers) XORs the buffer at D = y, E = x / 2 and XORs every attribute cell of the box with the
;   graphic's value at 0xEC06 + A (that XOR is the colour clash), or
;   0xDEE2 (6 callers) does the same through 0xDF5E (E - 12) when (24022) > 1, else its clipped body 0xDEF2
;   (columns off the screen skipped, no attribute XOR).
; Every pixel write stays: the collision code reads the screen (0xD6A2, 0xD753). A plot toggles its key (graphic,
; sprite X, y): a draw shows the sprites at the plot's entry, an erase hides them after the body
; (card patch.display-atomic-switch). The attribute XOR goes into DELTA (one byte a cell) and 0xDFEE, the only
; routine that reads attributes, returns screen XOR delta: what the original screen holds there.
; The room clear 0xD3C5 and the screen clear 0xCF5F run as the original, then forget every figure.
; Patterns: 474 4-bit 16x16 patterns in the figure colours (built by nexclash/cauldron_2.py) in Next pages, uploaded
; in 256-byte pairs into the 64 pattern slots at a graphic's first draw. A graphic stays loaded (a cache); when the
; slots run out, every graphic no figure uses gives its slots back. Figure i (16 entries) owns sprites 6i..6i+5.
; The work page (WP) at MMU slot 5 and a pattern page at slot 4 only inside the hooks: the interrupt routine
; (IM 2, 0xE140) never touches 0x8000-0xBFFF. Hooks in the alt ROM image at 0x386E; the plot hooks run at 28 MHz
; with the caller's speed kept on the stack (card patch.restore-speed); 0xDFEE runs at the caller's speed.

        DEVICE ZXSPECTRUMNEXT

WP      EQU 26                  ; the work page (bank 13)
WB      EQU 0xA000              ; where it is mapped
NR_WP   EQU 0x55
GAME_WP EQU 5                   ; the game's page at slot 5 (48K: bank 2, upper half)
NR_PT   EQU 0x54
GAME_PT EQU 4                   ; the game's page at slot 4 (bank 2, lower half)
PTB     EQU 0x8000

DELTA   EQU WB+0x000            ; 768: attribute 0x5800 + n -> DELTA + n
FREEST  EQU WB+0x300            ; 64: free pattern slots (a stack, NFREE of them)
NFREE   EQU WB+0x340
ERASE   EQU WB+0x341            ; figure whose sprites the plot's end hides (0xFF none)
NOVER   EQU WB+0x342            ; 2: figure table full (the table started again)
VG      EQU WB+0x344            ; the plot: graphic
VX      EQU WB+0x345            ; 2: sprite X of the image's left edge
VY      EQU WB+0x347            ; y
VK      EQU WB+0x348            ; show: cell number
VCC     EQU WB+0x349            ; columns left in the row
VRC     EQU WB+0x34A            ; rows left
VCOLS   EQU WB+0x34B
VSL     EQU WB+0x34C            ; 2: the graphic's slot list
PANEL   EQU WB+0x34E            ; 1: this plot is in the panel (y < 32): no sprite, its attribute XOR on the screen
GDYN    EQU WB+0x400            ; 155 x 4: slot of pair 0, 1, 2 (0xFF: not loaded), figures using it
LIVE    EQU WB+0x700            ; 16 x 8: graphic (0xFF free), X lo, X hi, y, cells
GIDX    EQU WB+0x800            ; 155 x 8: page, offset (x 256), pairs, columns, rows, cells
NLIVE   EQU 16
NGFX    EQU 155

PAINT   EQU 0xEC06              ; the game's attribute XOR value of each graphic

        MACRO SPD_IN            ; A, F, B, C lost; the caller's speed pushed; 28 MHz
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
        ENDM
        MACRO SPD_OUT           ; A, F lost
        pop af
        nextreg 0x07,a
        ENDM

        ORG 0x386E
; ---- 0xDF6A: PUSH AF / PUSH HL / PUSH DE displaced. A graphic, D y, E x / 2 -------------------------------------
e_plot: push af
        push bc
        push de
        push hl
        ld h,a
        SPD_IN
        nextreg NR_WP,WP
        ld a,d                  ; in the panel (y < 32): the game's own drawing, no sprite
        cp 32
        jr nc,e_plot_fig
        ld a,0xFF
        ld (ERASE),a
        ld a,1
        jr e_plot_pnl
e_plot_fig: ld a,e              ; sprite X = (2E mod 256) + 32
        add a,a
        ld c,a
        ld b,0
        add a,32
        ld c,a
        jr nc,e_plot_x
        inc b
e_plot_x:     call plot
        xor a
e_plot_pnl: ld (PANEL),a
        nextreg NR_WP,GAME_WP
        pop af                  ; SPD_OUT, written out for the negative control's label
neg_spo EQU $
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af
        push af
        push hl
        push de
        jp 0xDF6D

; ---- 0xDEF2 (the clipped body): POP AF / PUSH IX displaced -----------------------------------------------------
e_clip: pop af
        push af
        push bc
        push de
        push hl
        ld h,a
        SPD_IN
        nextreg NR_WP,WP
        ld c,e                  ; sprite X = 2 (E - 12) + 32 = 2E + 8
        ld b,0
        sla c
        rl b
        ld a,c
        add a,8
        ld c,a
        jr nc,e_clip_x
        inc b
e_clip_x:     call plot
        nextreg NR_WP,GAME_WP
        SPD_OUT
        pop hl
        pop de
        pop bc
        pop af
        push ix
        jp 0xDEF5

; ---- 0xDF59 (the clipped body's end): POP AF / POP DE / POP IX displaced, its RET follows -----------------------
e_clipx: pop af
        pop de
        pop ix
        push af
        push bc
        push de
        push hl
        SPD_IN
        nextreg NR_WP,WP
neg_ehk EQU $
        call ehide
        nextreg NR_WP,GAME_WP
        SPD_OUT
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- 0xDFA3 (the attribute XOR): LD HL,0xEC06 displaced. A graphic, B rows, C bytes a row, DE the first screen
; byte. 0xDFD6 pops BC, DE, HL, AF: every register here is the caller's to lose. ------------------------------
e_attr: ld l,a
        push bc
        SPD_IN
        pop af                  ; the speed word
        pop bc
        push af
        nextreg NR_WP,WP
        ld h,high PAINT
        ld a,l
        add a,low PAINT
        ld l,a
        jr nc,e_attr_p
        inc h
e_attr_p:     ld a,(hl)
        or a
        jr z,e_attr_done
        ld l,a                  ; L = the value
        ld a,d                  ; DE = the box's first attribute, as 0xDFAD
        rrca
        rrca
        rrca
        and 7
        or 0x58
        ld d,a
        ld a,(PANEL)
        ld h,a                  ; H = a panel figure: its XOR on the screen, as the original
        ld a,b                  ; cell rows = rows / 8, rounded up (0xDFB9)
        srl b
        srl b
        srl b
        and 7
        jr z,e_attr_r
        inc b
e_attr_r: push de
        push bc
        ld b,c
e_attr_c: ld a,h
        or a
        jr nz,e_attr_s
        ld a,d
        cp 0x5B
        jr nc,e_attr_s          ; past the attributes (0x5B00 on): the game's memory, XORed as the original
        push de
neg_dlt EQU $
        add a,high DELTA - 0x58
        ld d,a
        ld a,(de)
        xor l
        ld (de),a
        pop de
        jr e_attr_k
e_attr_s: ld a,(de)
        xor l
        ld (de),a
e_attr_k: inc de
        djnz e_attr_c
        pop bc
        pop de
        ld a,e
        add a,32
        ld e,a
        jr nc,e_attr_m
        inc d
e_attr_m: djnz e_attr_r
e_attr_done:
neg_ehp EQU $
        call ehide
        nextreg NR_WP,GAME_WP
        SPD_OUT
        jp 0xDFD6

; ---- 0xDFEE (the attribute of screen byte HL): LD A,H / SRL A displaced. A = screen XOR delta; D, E and the flags
; as the original's (its last flag write is the OR 0x58). The caller's speed throughout. ---------------------------
e_rd:   ld a,h
        srl a
        srl a
        srl a
        and 7
        or 0x58
        ld d,a
        ld e,l
        push hl
        push af
        ld a,d
        add a,high DELTA - 0x58
        ld h,a
        ld l,e
        nextreg NR_WP,WP
        ld a,(de)
neg_rd EQU $
        xor (hl)
        nextreg NR_WP,GAME_WP
        pop hl                  ; L = the flags
        ld h,a
        push hl
        pop af
        pop hl
        ret

; ---- 0xD3C5 room clear (attributes 0x5880-0x5AFF) and 0xCF5F screen clear: the original runs, then every figure is
; forgotten (the room clear leaves the play area black on black and the room is drawn over it next). The panel's
; figures (lives, collected ingredients, the hags) are no figures here: they stay the game's own drawing.
e_room: ld hl,22656
        call 0xD3C8
        push af
        push bc
        push de
        push hl
        ld hl,DELTA+0x80
        ld bc,0x280
        ld e,0
        jr clear
e_cls:  ld hl,23296
        call 0xCF62
        push af
        push bc
        push de
        push hl
        ld hl,DELTA
        ld bc,0x300
        ld e,0
        jr clear
; ---- 0xD051 (CALL 0xD8B0 in the room fade 0xD040: a room exit marked in the room table; the play area's attributes
; just cleared, its pixels cleared next): every figure forgotten, then the original's call
e_fade: call e_fd
        jp 0xD8B0
e_fd:   push af
        push bc
        push de
        push hl
        ld hl,DELTA+0x80
        ld bc,0x280
        ld e,0
clear:  push de
        push bc
        push hl
        SPD_IN
        pop af
        pop hl
        pop bc
        pop de
        push af
        nextreg NR_WP,WP
        push de
        ld d,h
        ld e,l
        inc de
        ld (hl),0
        dec bc
        ldir
        pop de
        ld c,e
neg_clr EQU $
        call forget
        nextreg NR_WP,GAME_WP
        SPD_OUT
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the figure table -------------------------------------------------------------------------------------------
; plot: H = graphic, BC = sprite X, D = y. Toggles the key: found -> ERASE = that figure (hidden at the plot's end);
; not found -> a new figure, shown now. AF, BC, DE, HL lost.
plot:   ld a,h
        ld (VG),a
        ld (VX),bc
        ld a,d
        ld (VY),a
        ld hl,LIVE
        ld b,NLIVE
plot_f:     push hl
        ld a,(VG)
        cp (hl)
        jr nz,plot_nx
        inc hl
        ld a,(VX)
        cp (hl)
        jr nz,plot_nx
        inc hl
        ld a,(VX+1)
        cp (hl)
        jr nz,plot_nx
        inc hl
        ld a,(VY)
        cp (hl)
        jr nz,plot_nx
        pop hl
        ld a,NLIVE              ; found: an erase
        sub b
neg_era EQU $
        ld (ERASE),a
        ret
plot_nx:    pop hl
        ld de,8
        add hl,de
        djnz plot_f
        ld a,0xFF               ; a draw
        ld (ERASE),a
        ld hl,LIVE
        ld b,NLIVE
        ld de,8
plot_g:     ld a,(hl)
        inc a
        jr z,plot_new
        add hl,de
        djnz plot_g
        ld c,0
        call forget             ; no free entry (never in the recordings): start the table again
        ld hl,(NOVER)
        inc hl
        ld (NOVER),hl
        ld hl,LIVE
        ld b,NLIVE
plot_new:   ld a,NLIVE
        sub b
        push af                 ; figure number
        push hl                 ; its entry
        ld a,(VG)
        ld (hl),a
        inc hl
        ld a,(VX)
        ld (hl),a
        inc hl
        ld a,(VX+1)
        ld (hl),a
        inc hl
        ld a,(VY)
        ld (hl),a
        call gload
        pop hl
        pop af
neg_show EQU $
        jp show

; lent: A = figure -> HL = LIVE + 8 A. gidx / gdyn: A = graphic -> HL = GIDX + 8 A / GDYN + 4 A. A, F lost.
lent:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high LIVE
        ld h,a
        ret
gidx:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high GIDX
        ld h,a
        ret
gdyn:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,high GDYN
        ld h,a
        ret

; gload: graphic (VG) -> its pairs in pattern slots (uploaded if not there), its use count + 1. AF, BC, DE, HL lost.
gload:  ld a,(VG)
        call gdyn
        ld a,(hl)
        inc a
        jr nz,gload_have
        push hl
        ld a,(VG)
        call gidx
        inc hl
        inc hl
        ld a,(NFREE)
        cp (hl)                 ; fewer free slots than pairs: drop the unused graphics first
        call c,flush
        ld a,(VG)
        call gidx
        ld a,(hl)               ; page
        nextreg NR_PT,a
        inc hl
        ld d,(hl)               ; offset (x 256)
        inc hl
        ld e,(hl)               ; pairs
        pop hl
gload_up:    ld a,(NFREE)
        dec a
        ld (NFREE),a
        push hl
        ld hl,FREEST
        add a,l
        ld l,a
        ld a,(hl)               ; a free slot
        pop hl
        ld (hl),a
        inc hl
        ld bc,0x303B
        out (c),a
        push hl
        ld a,d
        add a,high PTB
        ld h,a
        ld l,0
        ld bc,0x005B            ; B = 0: 256 bytes, both halves of the slot
neg_up EQU $
        otir
        pop hl
        inc d
        dec e
        jr nz,gload_up
        nextreg NR_PT,GAME_PT
        ld a,(VG)
        call gdyn
gload_have:  inc hl
        inc hl
        inc hl
        inc (hl)
        ret

; flush: every loaded graphic no figure uses gives its slots back. AF, BC, DE, HL lost.
flush:  ld hl,GDYN
        ld de,GIDX+2            ; its pairs
        ld b,NGFX
flush_g:     ld a,(hl)
        inc a
        jr z,flush_n
        push hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        pop hl
        or a
        jr nz,flush_n
        push bc
        push hl
        ld a,(de)
        ld b,a
flush_s:     ld a,(NFREE)
        ld c,a
        inc a
        ld (NFREE),a
        ld a,(hl)               ; the slot
        ld (hl),0xFF
        inc hl
        push hl
        ld hl,FREEST
        ld l,c
        ld (hl),a
        pop hl
        djnz flush_s
        pop hl
        pop bc
flush_n:     inc hl
        inc hl
        inc hl
        inc hl
        ld a,e
        add a,8
        ld e,a
        jr nc,flush_m
        inc d
flush_m:     djnz flush_g
        ret

; show: A = figure, HL = its entry (graphic, X, y written). Its cells and sprites 6A.. AF, BC, DE, HL lost.
show:   push hl
        ld e,a                  ; sprite = 6 figure
        add a,a
        add a,e
        add a,a
        ld bc,0x303B
        out (c),a
        ld a,(VG)
        call gidx
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        ld (VCOLS),a
        inc hl
        ld a,(hl)
        ld (VRC),a
        inc hl
        ld a,(hl)               ; cells
        pop hl
        inc hl
        inc hl
        inc hl
        inc hl
        ld (hl),a
        ld a,(VG)
        call gdyn
        ld (VSL),hl
        xor a
        ld (VK),a
        ld a,(VY)               ; DE = sprite Y = y + 32
        add a,32
        ld e,a
        ld a,0
        adc a,a
        ld d,a
show_row:   ld a,(VCOLS)
        ld (VCC),a
        ld bc,(VX)
show_col:   ld a,c
        out (0x57),a            ; X
neg_y EQU $
        ld a,e
        out (0x57),a            ; Y
        ld a,b
        and 1
        out (0x57),a            ; X8, palette offset 0, no mirror or rotation
        ld a,(VK)
        srl a
        ld hl,(VSL)
        add a,l
        ld l,a
        ld a,(hl)               ; the pair's slot
        or 0xC0                 ; visible, attribute 4 follows
        out (0x57),a
        ld a,(VK)
        and 1
        rrca
        rrca                    ; N6: the pair's second pattern
        or 0x80                 ; 4-bit
        or d                    ; Y8
        out (0x57),a
        ld a,(VK)
        inc a
        ld (VK),a
        ld a,c
        add a,16
        ld c,a
        jr nc,show_c1
        inc b
show_c1:    ld a,(VCC)
        dec a
        ld (VCC),a
        jr nz,show_col
        ld a,e
        add a,16
        ld e,a
        jr nc,show_r1
        inc d
show_r1:    ld a,(VRC)
        dec a
        ld (VRC),a
        jr nz,show_row
        ret

; ehide: the figure ERASE names (if any): its sprites hidden, its graphic's use count - 1, the entry free.
; AF, BC, DE, HL lost.
ehide:  ld a,(ERASE)
        cp 0xFF
        ret z
        ld e,a
        ld a,0xFF
        ld (ERASE),a
        ld a,e
; fhide: A = figure: the same. AF, BC, DE, HL lost.
fhide:  ld e,a
        call lent
        ld a,e                  ; sprite = 6 figure
        add a,a
        add a,e
        add a,a
        ld bc,0x303B
        out (c),a
        ld a,(hl)               ; graphic
        ld (hl),0xFF
        push af
        inc hl
        inc hl
        inc hl
        inc hl
        ld b,(hl)               ; cells
        xor a
fhide_h:     out (0x57),a
        out (0x57),a
        out (0x57),a
neg_hid EQU $
        out (0x57),a            ; attribute 3 = 0: hidden, 4-byte form (attribute 4 skipped)
        djnz fhide_h
        pop af
        call gdyn
        inc hl
        inc hl
        inc hl
        dec (hl)
        ret

; forget: C = y: every figure at y >= C hidden, its entry free, its graphic's use count - 1. AF, BC, DE, HL lost.
forget: xor a
forget_f: push af
        push bc
        call lent
        ld a,(hl)
        inc a
        jr z,forget_n
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; y
        cp c
        jr c,forget_n
        pop bc
        pop af
        push af
        push bc
        call fhide
forget_n: pop bc
        pop af
        inc a
        cp NLIVE
        jr nz,forget_f
        ld a,0xFF
        ld (ERASE),a
        ret
rom_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; index n = Spectrum colour n (8 = black), 0 transparent
        ld b,16
setup_c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz setup_c
        nextreg 0x4B,0          ; 4-bit sprites: index 0 transparent
        xor a
setup_h:     nextreg 0x34,a          ; every sprite hidden
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,setup_h
        nextreg 0x1C,2          ; sprite clip window = the play area (lines 32-191): the clipped plotter's rows
        nextreg 0x19,0          ; above it go to a dummy buffer (row table 0xE633)
        nextreg 0x19,255
        nextreg 0x19,32
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, under the border, S L U
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "c2_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "c2_setup.bin",0xD000,setup_end-0xD000

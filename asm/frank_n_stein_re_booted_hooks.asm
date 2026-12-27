; Frank N Stein Re-booted (Colin Stewart, 2011, 48K) - every moving figure as hardware sprites (games/frank_n_stein_re_booted.md).
; Every game address is a SITE_* name (docs/sites/frank_n_stein_re_booted.json); hardware values are HW_*.
; One routine moves all figures: it takes a record, XORs the old picture out and the new one in and paints both colour boxes. In
; the build it runs on, but its two pixel stores are compares (same time, nothing written) and its colour boxes go to a shadow that
; only the game's floor and wall tests read. So the platforms and objects keep their own colours, and the game sees what it saw.
; - the hook at the end of the mover fills the hidden half of the figure's sprite patterns and notes its new place;
; - the game's frame interrupt puts every noted figure on show, outside the picture lines; before a long sound (interrupts off for
;   up to 28 frames) the hook at its DI does the same;
; - the smoke of a death (the game prints it twice, on and off) has sprites of its own over the player;
; - a message box printed over the level hides figures: those under it go back to the screen as the original left them;
; - the screen is cleared: all sprites off.
; Code, tables and variables lie in an 8K page of their own at 0x2000-0x3FFF: of the ROM the game uses only the BEEPER at 0x03B5.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

NSLOT   EQU 16          ; places: 0-13 the game's records 1-14, 14 the player, 15 the smoke; a higher sprite is in front
SLOTLEN EQU 32
S_PEND  EQU 0           ; 1: the frame interrupt has to write its sprites
S_HALF  EQU 1           ; the half of its patterns on show
S_PICS  EQU 2           ; 2 x 2: the picture in each half
S_COUNT EQU 6           ; its sprites
S_FIRST EQU 7           ; the first one's number
S_PAT   EQU 8           ; its first pattern (4-bit patterns, 0-127); the second half starts S_COUNT on
S_NEW   EQU 9           ; the half to go on show
S_ATTR  EQU 10          ; 4 x 5 bytes: x, y, attributes 2, 3 and 4
S_ON    EQU 30          ; 1: it has a figure
; a picture's record
R_PAGE  EQU 0           ; page, first pattern in it
R_OFF   EQU 1
R_TILES EQU 2           ; rows * 16 + columns
R_DX    EQU 3           ; signed
R_DY    EQU 4
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
; in the page, filled in by the build
INDEX   EQU 0x2800      ; not-address: a byte for each 8 graphics bytes from the player's first picture: the picture's number
RECS    EQU 0x2B00      ; not-address: 5 bytes a picture
SLOTS   EQU 0x3000      ; not-address
VARS    EQU 0x3200      ; not-address
PALETTE EQU 0x3300      ; not-address: 16 rows of 16 colours: 0 clear, 1 the figure's colour, 2 its inside, 3 the outline, 4-15 for paint
SHADOW  EQU 0x3800      ; not-address: the shadow of the colours at 0x5800
V_LATCH EQU VARS
V_IRQ   EQU VARS + 1
V_X     EQU VARS + 2
V_Y     EQU VARS + 3
V_COL   EQU VARS + 4
V_ROWS  EQU VARS + 5
V_X0    EQU VARS + 6
V_X1    EQU VARS + 7
V_ID    EQU VARS + 8    ; 2
V_LINE  EQU VARS + 10   ; the outline option's byte: 0, or the pages to the patterns without outlines
V_COLS  EQU VARS + 11
V_SEE   EQU VARS + 18   ; the see-through option's byte: 0, or the pages to the patterns without insides
V_N     EQU VARS + 12
V_W     EQU VARS + 13   ; the box: a figure's picture going back to the screen
V_H     EQU VARS + 14
V_S     EQU VARS + 15
V_REC   EQU VARS + 16   ; 2
V_HID   EQU VARS + 19   ; no life left: 1 + the player's first sprite, until the screen is cleared; else 0
V_WRAP  EQU VARS + 20   ; 0xFF: x counts from -8, half out of the picture on the left; else 0
BOX_TOP EQU 64          ; not-address: a message box: 5 rows of cells from row 8, the text and 3 cells on each side
BOX_END EQU 104         ; not-address

        ORG 0x2000      ; not-address: the page's place (slot 1)
; ---- the mover's call: HL = the record --------------------------------------------------------------------------------
; the mover's first steps, in RAM (the record copied, the old colour box), run fast: that pays for the hook
e_move: HLIB_SPEED_IN V_LATCH
        call SITE_PLOTTER_ENTRY         ; keeps BC, HL, IX, IY
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC V_LATCH
        call show
        HLIB_SPEED_OUT_A V_LATCH
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; in the mover, both places copied and the old colour box painted: the game's own speed again
e_slow: HLIB_SPEED_OUT_A V_LATCH
        ld ix,SITE_LOCAL_PLOT_NEW
        jp SITE_LOCAL_PLOT_COPIED_ON

; HL = the record as the mover has it: x, y, picture (2), height, width in bytes, type, height of its colours, colour
show:   push hl
        pop ix
        bit 1,(ix+6)
        jp nz,scenery                   ; a piece of the scene (the monster in the tank): the game draws it, colours too
        ld c,(ix+0)
        ld b,(ix+1)
        ld e,(ix+2)
        ld d,(ix+3)
        ld a,(ix+4)
        or a
        jr z,.gone
        ld a,(ix+5)
        or a
.gone:  push af                         ; Z: nothing to draw, the figure is off
        xor a
        ld (V_WRAP),a
        bit 0,(ix+6)
        jr nz,.any
        ld a,c                          ; its pictures are shifted already: whole columns
        and 0xF8
        ld c,a
        cp 0xF8                         ; the game draws its second column at the left edge
        jr nz,.any
        ld a,0xFF
        ld (V_WRAP),a
.any:   ld a,(ix+8)
        or a
        jr z,.own
        and 7                           ; the level's colour of it: the palette row
.own:   swapnib
        ld (V_COL),a
        call place                      ; -> IX
        jr c,.none
        pop af
        jp z,off
        ld a,(V_HID)
        dec a
        cp (ix+S_FIRST)
        jp z,off                        ; the game draws him black on black
        jp put
.none:  pop af
        ret

; HL = a record -> IX = its place; CY: none of the game's 15
place:  push de
        push bc
        ld ix,SLOTS + 14 * SLOTLEN      ; the player
        ld de,SITE_LOCAL_FIGURES_LOW
        or a
        sbc hl,de
        jr c,.no
        jr z,.found
        ld ix,SLOTS                     ; records 1-7
        ld de,31
        sbc hl,de
        jr z,.found
        ld b,6
.low:   ld de,SLOTLEN
        add ix,de
        ld de,31
        or a
        sbc hl,de
        jr c,.no
        jr z,.found
        djnz .low
        ld ix,SLOTS + 7 * SLOTLEN       ; records 8-14
        ld de,SITE_LOCAL_FIGURES_HIGH - SITE_LOCAL_FIGURES_LOW - 7 * 31
        or a
        sbc hl,de
        jr c,.no
        jr z,.found
        ld b,6
.high:  ld de,SLOTLEN
        add ix,de
        ld de,31
        or a
        sbc hl,de
        jr c,.no
        jr z,.found
        djnz .high
.no:    pop bc
        pop de
        scf
        ret
.found: pop bc
        pop de
        or a
        ret

; IX = a place: its sprites go
off:    ld (ix+S_PEND),0
        push ix
        pop hl
        ld a,S_ATTR + 3
        add hl,a
        ld b,4
        ld a,5
.k:     ld (hl),0
        add hl,a
        djnz .k
        ld a,(ix+S_HALF)
        ld (ix+S_NEW),a
        ld (ix+S_ON),0
        ld (ix+S_PEND),1
        ret

; IX = a place, DE = the picture, C, B = x, y, (V_COL) = the palette row * 16
put:    ld (ix+S_PEND),0                ; the interrupt leaves it alone while it changes
        ld (V_X),bc
        ld h,d
        ld l,e
        ld bc,SITE_LOCAL_GFX_PLAYER
        or a
        sbc hl,bc                       ; its number
        ret c
        push de
        ex de,hl
        ld b,3
        bsrl de,b
        ld hl,INDEX
        add hl,de
        ld a,(hl)
        pop de
        or a
        ret z                           ; not a picture of the table: never (the build's checks)
        ld h,5
        ld l,a
        push de
        ex de,hl
        mul d,e
        ld hl,RECS - 5
        add hl,de
        pop de
        ld (V_ID),de
        push hl                         ; the picture's record
; which half: the one on show if it holds the picture, else the other, filled if it does not
        ld a,(ix+S_HALF)
        ld c,a
        call holds
        jr z,.have
        ld a,c
        xor 1
        ld c,a
        call holds
        jr z,.have
        ld (hl),d
        dec hl
        ld (hl),e
        pop hl
        push hl
        push bc
        call upload
        pop bc
.have:  ld (ix+S_NEW),c
        pop hl
; the sprites' attributes
        ld a,(ix+S_PAT)
        dec c
        jr nz,.first
        add a,(ix+S_COUNT)
.first: ld c,a                          ; C = the pattern
        inc hl
        inc hl
        ld a,(hl)                       ; rows, columns
        ld b,a
        and 15
        ld (V_COLS),a
        ld a,b
        swapnib
        and 15
        ld (V_ROWS),a
        inc hl
        ld a,(V_X)
        ld e,a
        ld a,(V_WRAP)
        ld d,a
        ld a,(hl)                       ; -7 to 23
        inc hl
        add a,32
        add de,a                        ; DE = x on the sprites' screen, 9 bits
        ld a,(V_Y)
        add a,32
        add a,(hl)
        ld b,a                          ; B = y
        push ix
        pop hl
        ld a,S_ATTR
        add hl,a
.row:   ld a,(V_COLS)
        ld (V_N),a
        push de
.col:   ld (hl),e
        inc hl
        ld (hl),b
        inc hl
        ld a,(V_COL)
        or d
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0                         ; on show, a fifth byte follows
        ld (hl),a
        inc hl
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80                         ; 4-bit; the pattern's lowest bit
        ld (hl),a
        inc hl
        inc c
        ld a,16
        add de,a
        ld a,(V_N)
        dec a
        ld (V_N),a
        jr nz,.col
        pop de
        ld a,b
        add a,16
        ld b,a
        ld a,(V_ROWS)
        dec a
        ld (V_ROWS),a
        jr nz,.row
.rest:  ld a,l                          ; the place's other sprites: off
        and SLOTLEN - 1
        cp S_ATTR + 20
        jr z,.done
        ld a,3
        add hl,a
        ld (hl),0
        inc hl
        inc hl
        jr .rest
.done:  ld (ix+S_ON),1
        ld (ix+S_PEND),1
        ret

; C = a half of the place IX, DE = a picture -> Z: it is there; HL = the picture's high byte there
holds:  push ix
        pop hl
        ld a,c
        add a,a
        add a,S_PICS
        add hl,a
        ld a,(hl)
        inc hl
        cp e
        ret nz
        ld a,(hl)
        cp d
        ret

; HL = a picture's record, C = the half of the place IX to fill
upload: ld a,(ix+S_PAT)
        dec c
        jr nz,.first
        add a,(ix+S_COUNT)
.first: rrca                            ; the pattern's number: bits 0-5, bit 7 its lowest
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_SEE)
        ld b,a
        ld a,(V_LINE)
        add a,b
        add a,(hl)
        nextreg 0x50,a                  ; the patterns' page at slot 0
        inc hl
        ld d,(hl)
        ld e,0
        inc hl
        ld a,(hl)
        srl d                           ; DE = 128 * first pattern
        rr e
        ex de,hl
        ld e,a
        and 15
        ld d,a
        ld a,e
        swapnib
        and 15
        ld e,a
        mul d,e
        ld a,e                          ; its patterns
        ld bc,0x8000 + SPORT            ; not-address: B = 128 bytes, C = the port
.k:     otir
        ld b,0x80
        dec a
        jr nz,.k
        nextreg 0x50,0xFF
        ret

; ---- all noted figures on show ----------------------------------------------------------------------------------------
; loses AF, BC, DE, HL
commit: ld hl,SLOTS
        ld c,NSLOT
.next:  ld a,(hl)
        or a
        jr z,.skip
        ld (hl),0
        push hl
        ld a,S_NEW
        add hl,a
        ld d,(hl)
        pop hl
        push hl
        inc hl
        ld (hl),d                       ; the half on show
        ld a,S_COUNT - S_HALF
        add hl,a
        ld b,(hl)
        inc hl
        ld a,(hl)
        nextreg 0x34,a
        inc hl
        inc hl
        inc hl
.k:     ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        nextreg 0x38,a
        ld a,(hl)
        inc hl
        nextreg 0x79,a                  ; and on to the next sprite
        djnz .k
        pop hl
.skip:  ld a,SLOTLEN
        add hl,a
        dec c
        jr nz,.next
        ret

; the game's frame interrupt: the picture has not begun
e_irq:  push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_IRQ
        call commit
        HLIB_SPEED_OUT_A V_IRQ
        pop hl
        pop de
        pop bc
        pop af
        push hl                         ; the CALL the hook replaced, with the game's own return address: the game finds its
        ld hl,SITE_LOCAL_IRQ_ON         ; list of interrupt routines from it
        ex (sp),hl
        jp SITE_LOCAL_IRQ_SAVE

; the DI before a sound
e_beep: di
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_LATCH
        call commit
        HLIB_SPEED_OUT_A V_LATCH
        pop hl
        pop de
        pop bc
        pop af
        ld a,(HW_BORDCR)
        jp SITE_LOCAL_SOUND_ON

; ---- colours the game prints: screen and shadow ------------------------------------------------------------------------
        MACRO BOTH reg
        ld (hl),reg
        push af
        ld a,h
        sub 0x20                        ; 0x5800 -> 0x3800
        ld h,a
        ld (hl),reg
        add a,0x20
        ld h,a
        pop af
        ENDM
e_tile: BOTH d
        inc hl
        push af
        jp SITE_LOCAL_TILE_COLOUR_ON
e_rect: BOTH c
        inc hl
        dec d
        jp SITE_LOCAL_RECTANGLE_ON

; HL = a record of type 2 (IX too): the shadow's cells under it onto the screen
scenery:
        ld c,(ix+0)
        ld b,(ix+1)
        ld a,(ix+5)
        ld (V_COLS),a
        ld a,(ix+7)
; C, B = x, y, (V_COLS) cells wide, A = pixels high
cells:  ld l,a
        ld a,b
        and 7
        jr z,.even
        ld a,8
.even:  add a,l
        add a,7
        rrca
        rrca
        rrca
        and 31
        ret z
        ld (V_ROWS),a
        ld a,(V_COLS)
        or a
        ret z
        ld a,b
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,c
        rrca
        rrca
        rrca
        and 31
        add a,l
        ld l,a
        ld a,h
        add a,high SHADOW
        ld h,a
.row:   push hl
        ld a,(V_COLS)
        ld b,a
.k:     ld c,(hl)
        ld a,h
        add a,0x20
        ld h,a
        ld (hl),c
        sub 0x20
        ld h,a
        inc hl
        djnz .k
        pop hl
        ld a,32
        add hl,a
        ld a,(V_ROWS)
        dec a
        ld (V_ROWS),a
        jr nz,.row
        ret

; ---- the screen is cleared: before its pixels, all sprites off; before its colours, the shadow too -----------------------
e_wipe: push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC V_LATCH
        xor a
        ld (V_HID),a
        ld ix,SLOTS
        ld b,NSLOT
.k:     push bc
        call off
        ld de,SLOTLEN
        add ix,de
        pop bc
        djnz .k
        HLIB_IFF_DI                     ; at once, not at the next frame; the game's interrupts as they were
        push af
        call commit
        pop af
        HLIB_IFF_EI
        HLIB_SPEED_OUT_A V_LATCH
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_FILL

e_wipe2:                                ; stack: back, count, colour, address
        push af
        push bc
        push de
        push hl
        ld hl,12
        add hl,sp
        ld a,(hl)
        HLIB_SPEED_IN V_LATCH
        ld hl,SHADOW
        ld (hl),a
        ld de,SHADOW + 1
        ld bc,HW_ATTR_SIZE - 1
        ldir
        HLIB_SPEED_OUT_A V_LATCH
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_FILL

; ---- the smoke of a death: the game's print call; stack: back, 3, 0, 0, text, y, x --------------------------------------
e_smoke:
        push af
        push bc
        push de
        push hl
        push ix
        ld hl,10 + 8
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)                       ; the text: 6 bytes a picture
        inc hl
        ld b,(hl)
        inc hl
        inc hl
        ld c,(hl)
        HLIB_SPEED_IN V_LATCH
        ex de,hl
        ld de,SITE_LOCAL_SMOKE_TEXTS
        xor a
        ld (V_WRAP),a
        sbc hl,de
        ex de,hl
        ld hl,SITE_LOCAL_GFX_END        ; its pictures' numbers follow the graphics'
.k:     ld a,e
        or a
        jr z,.n
        sub 6
        ld e,a
        ld a,8
        add hl,a
        jr .k
.n:     ex de,hl
        ld a,0x80
        ld (V_COL),a
        ld ix,SLOTS + 15 * SLOTLEN
        call put
        jr e_smoke_out
e_smokeoff:
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN V_LATCH
        ld ix,SLOTS + 15 * SLOTLEN
        call off
e_smoke_out:
        HLIB_SPEED_OUT_A V_LATCH
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_PRINT

; ---- no life left: the game paints the player's start black and then moves him there: that move takes his sprites off -----
e_hide: push af
        ld a,29                         ; 1 + his first sprite
        ld (V_HID),a
        pop af
        jp SITE_LOCAL_RECTANGLE_ENTRY

; ---- a message box: stack: back, text, 0xFF, 0xFF ----------------------------------------------------------------------
e_box:  push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN V_LATCH
        ld hl,12
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld c,-1
.len:   inc c
        ld a,(hl)
        inc hl
        or a
        jr nz,.len
        ld a,26
        sub c
        srl a
        ld (V_X0),a                     ; the box's first column
        add a,c
        add a,6
        ld (V_X1),a                     ; the one behind its last
        ld hl,SITE_LOCAL_FIGURES_LOW
        ld b,8
        call .some
        ld hl,SITE_LOCAL_FIGURES_HIGH
        ld b,7
        call .some
        HLIB_SPEED_OUT_A V_LATCH
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,0xFFDF                    ; not-address: the replaced LD HL,-33 (the C locals)
        jp SITE_LOCAL_BOX_ON
.some:  push bc
        push hl
        call under
        pop hl
        ld bc,31
        add hl,bc
        pop bc
        djnz .some
        ret

; HL = a record: if it is on show and the box will cover a part of it, its picture and colours go to the screen, its sprites off
under:  ld (V_REC),hl
        call place
        ld a,(ix+S_ON)
        or a
        ret z
        push ix
        ld ix,(V_REC)
        ld a,(ix+13)
        ld (V_H),a
        ld a,(ix+14)
        ld (V_W),a
        ld b,(ix+10)
        ld a,b
        cp BOX_END
        jr nc,.out
        add a,(ix+13)
        cp BOX_TOP + 1
        jr c,.out
        ld a,(ix+9)
        ld c,a
        bit 0,(ix+15)
        jr nz,.s
        xor a
.s:     and 7
        ld (V_S),a
        ld a,c
        rrca
        rrca
        rrca
        and 31
        ld d,a                          ; its first column
        ld a,(V_X1)
        dec a
        cp d
        jr c,.out
        ld a,(V_S)
        add a,0xFF                      ; one more column if shifted
        ld a,(V_W)
        adc a,d
        ld e,a                          ; the one behind its last
        ld a,(V_X0)
        cp e
        jr nc,.out
        ld a,e
        sub d
        ld (V_COLS),a
        push bc
        ld l,(ix+11)
        ld h,(ix+12)
        call blit
        pop bc
        ld a,(ix+16)
        call cells
        pop ix
        jp off
.out:   pop ix
        ret

; HL = the picture, C, B = x, y: XOR it onto the screen, column by column as the game does
blit:   ld a,(V_W)
        ld (V_N),a
.col:   push bc
        ld a,(V_H)
        ld (V_ROWS),a
.row:   push bc
        push hl
        ld d,(hl)
        ld e,0
        ld a,(V_S)
        ld b,a
        bsrl de,b
        pop hl
        pop bc
        push bc
        push hl
        push de
        ld d,b
        ld e,c
        pixelad
        pop de
        ld a,(hl)
        xor d
        ld (hl),a
        inc l
        ld a,e
        or a
        jr z,.one
        ld a,(hl)
        xor e
        ld (hl),a
.one:   pop hl
        inc hl
        pop bc
        inc b
        ld a,(V_ROWS)
        dec a
        ld (V_ROWS),a
        jr nz,.row
        pop bc
        ld a,c
        add a,8
        ld c,a
        ld a,(V_N)
        dec a
        ld (V_N),a
        jr nz,.col
        ret
        ASSERT $ <= INDEX
        SAVEBIN "fnsr_page.bin",0x2000,$ - 0x2000

; ---- once, from the loader stub -----------------------------------------------------------------------------------------
        ORG 0xD000      ; not-address: the loader stub's setup origin
setup:  nextreg 0x51,24                 ; the hooks' page
        nextreg 0x43,0x20               ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,PALETTE
        ld b,0
.pal:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .pal
        nextreg 0x4B,0                  ; colour 0 is see-through
        nextreg 0x34,0
        ld b,128
.h:     nextreg 0x78,0
        djnz .h
        nextreg 0x51,0xFF
        nextreg 0x15,0x01               ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
setup_end:
        SAVEBIN "fnsr_setup.bin",setup,setup_end - setup

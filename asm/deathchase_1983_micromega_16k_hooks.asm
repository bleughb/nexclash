; Deathchase (Micromega 1983, 16K) - the two enemy bikes as hardware sprites over the game's own forest.
; Engine nexclash/deathchase_1983_micromega_16k.py, facts games/deathchase_1983_micromega_16k.md,
; sites docs/sites/deathchase_1983_micromega_16k.json (every game address is a SITE_* name).
;
; The forest pass (local.pass.entry) redraws 30 tree columns; per column it calls the bike drawer (plotter.entry) for a
; bike in that column. The drawer ORs the bike's graphic into character row 11 (and stores row 12 for a near bike) and
; paints the cells' ink with the bike's colour: tree pixels in those cells take the bike's ink (the clash).
; The game's shot reads those screen pixels AND the painted ink to tell what it hit (local.shot.test), so the build keeps
; the screen memory exactly as the original: the hooks only add sprites over it.
;   h_bike  (drawer entry)  keeps the column and the two cells' attributes from before the draw on the stack, runs the
;           whole drawer, then h_bpost shows per bike three 16x16 4-bit sprites: the bike's graphic in the colour the
;           original shows (figure sprite), and for each drawn cell the cell's other pixels (the tree) in the cell's ink
;           from before the paint (scenery sprites). The screen keeps every byte; on the display no tree pixel keeps the
;           bike's ink.
;   h_pend  (pass end)      the pass's JP NZ back to its column loop; on the last column it hides the sprites of a bike
;           the pass did not draw (its column outside 1-30, or its size 4 or more), then runs the pass's RET. (A hook at
;           the pass entry with a pushed return address would hold the hook open through the whole pass.)
;   hide_sprites (screen clear) hides the six bike sprites, then the game's clear runs.
; Sprites: bike k (k = bike colour AND 1) uses sprites and pattern slots 3k (figure), 3k+1 (row 11 tree), 3k+2 (row 12
; tree). Palette offset = ink + 8 * bright of the colour shown; sprite palette index 16 * offset + 1 is that ULA colour.
; h_bpost runs at 28 MHz (HLIB_SPEED_IN_SP / OUT_SP: the caller's speed kept on the stack, written back on exit); the
; drawer and the pass keep the caller's speed. Interrupts are never touched; IY and the alternate registers are not used.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG   EQU 0x386E                            ; not-address: free (0xFF) bytes of the 48K ROM in the alt ROM image
P_ATTR    EQU 0x57                              ; not-address: sprite attribute port (low byte)
P_PATT    EQU 0x5B                              ; not-address: sprite pattern port (low byte)
SIZEV     EQU SITE_PLOTTER_ENTRY + 7            ; operand of the drawer's LD A,(size)
GFXS      EQU SITE_PLOTTER_ENTRY + 10           ; operand of the drawer's LD DE,(small graphics)
GFXL      EQU SITE_PLOTTER_ENTRY + 20           ; operand of the drawer's LD DE,(large graphics)
FRAMEV    EQU SITE_PLOTTER_ENTRY + 28           ; operand of the drawer's LD A,(frame)
COLV      EQU SITE_LOCAL_PLOTTER_COLOUR + 3     ; operand of the drawer's LD A,(bike colour)
COL1V     EQU SITE_LOCAL_PASS_BIKES + 1         ; operand of the pass's LD A,(first bike column)
COL2V     EQU SITE_LOCAL_PASS_BIKES + 23        ; operand of the pass's LD A,(second bike column)
SCR1      EQU (HW_SCREEN >> 8) + 8              ; not-address: high byte of the screen's middle third (rows 8-15)
ATT1      EQU (HW_ATTR >> 8) + 1                ; not-address: high byte of the attributes of rows 8-15

        ORG ROM_ORG
h_bike: ld a,c
        add a,0x60                              ; not-address: the drawer's LD A,96 / ADD A,C: row 11's cell
        ld l,a
        ld h,ATT1
        ld e,(hl)                               ; E = row 11's attribute before the draw
        add a,0x20                              ; not-address: the drawer's ADD A,32: row 12's cell
        ld l,a
        ld d,(hl)                               ; D = row 12's attribute before the draw
        push bc                                 ; [column] (a size 4+ drawer returns B and C unchanged)
        push de                                 ; [attributes] [column]
        ld hl,h_bpost
        push hl                                 ; the drawer returns to h_bpost
        ld a,0x60                               ; not-address: the displaced LD A,96
        ld h,SCR1                               ; the displaced LD H,72
        jp SITE_PLOTTER_ENTRY + 4

h_bpost:
        push af
        push bc
        HLIB_SPEED_IN_SP                        ; the caller's speed on the stack, then 28 MHz
        push de
        push hl
        push ix
        ld ix,0
        add ix,sp                               ; (ix+12) attribute row 11, (ix+13) row 12, (ix+14) the column
        ld hl,(SIZEV)
        ld a,(hl)
        cp 2
        jp m,.small
        cp 4
        jp m,.large
        jp .out                                 ; size 4+: the drawer drew nothing
.small: ld c,a
        call frame1
        ld a,c
        add a,a
        add a,c
        add a,b
        add a,a
        add a,a
        add a,a                                 ; 8-bit, as the drawer
        ld e,a
        ld d,0
        ld hl,(GFXS)
        add hl,de
        ld b,0                                  ; row 12 not drawn
        jr .show
.large: add a,0xFE                              ; not-address: the drawer's ADD A,254 (size - 2)
        ld c,a
        call frame1
        ld a,c
        add a,a
        add a,c
        add a,b
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(GFXL)
        add hl,de
        ld a,(ix+14)
        add a,0xA0                              ; not-address: the drawer's row 13 test cell (L + 0x40)
        ld e,a
        ld d,SCR1 + 1                           ; pixel line 1 of that cell
        ld a,(de)
        or a
        ld b,0
        jr nz,.show
        inc b                                   ; row 13 empty: the drawer stored row 12
.show:  push hl                                 ; (ix-1, ix-2) graphics
        push bc                                 ; (ix-3) 1 = row 12 drawn, (ix-4) the figure sprite
        ld hl,(COLV)
        ld a,(hl)
        and 1
        ld c,a
        add a,a
        add a,c
        ld (ix-4),a
        call sel                                ; figure sprite: the graphic, row 12 only when drawn
        ld l,(ix-2)
        ld h,(ix-1)
        ld b,8
.f1:    ld a,(hl)
        call prow
        inc hl
        djnz .f1
        ld b,8
.f2:    xor a
        bit 0,(ix-3)
        jr z,.f3
        ld a,(hl)
.f3:    call prow
        inc hl
        djnz .f2
        call cell11
        ld l,a
        ld h,ATT1
        ld a,(hl)                               ; the colour the original shows now
        push af
        call ycell
        ld d,a
        pop af
        ld e,(ix-4)
        call show
        ld a,(ix-4)                             ; row 11 tree sprite
        inc a
        call sel
        call cell11
        ld e,a
        ld d,SCR1
        ld l,(ix-2)
        ld h,(ix-1)
        call tree
        ld a,(ix+12)                            ; row 11's ink before the paint
        push af
        call ycell
        ld d,a
        pop af
        ld e,(ix-4)
        inc e
        call show
        ld a,(ix-4)                             ; row 12 tree sprite
        add a,2
        bit 0,(ix-3)
        jr nz,.r12
        call hide1
        jr .done
.r12:   call sel
        call cell11
        add a,0x20                              ; not-address: row 12's cell, 8-bit as the drawer
        ld e,a
        ld d,SCR1
        ld l,(ix-2)
        ld h,(ix-1)
        ld bc,8
        add hl,bc
        call tree
        call cell11
        add a,0x20                              ; not-address: row 12's cell
        call ycella
        ld d,a
        ld a,(ix+13)                            ; row 12's ink before the paint
        ld e,(ix-4)
        inc e
        inc e
        call show
.done:  pop bc
        pop hl
.out:   pop ix
        pop hl
        pop de
        HLIB_SPEED_OUT_SP                       ; the caller's speed back
        pop bc
        pop af
        inc sp
        inc sp                                  ; drop the attributes
        inc sp
        inc sp                                  ; drop the column copy (B and C are the drawer's)
        ret

; frame1: B = the bike frame + 1 (the drawer's LD A,(frame) / INC A / LD B,A). Keeps C, DE.
frame1: ld hl,(FRAMEV)
        ld a,(hl)
        inc a
        ld b,a
        ret

; cell11: A = low byte of row 11's cell (column + 0x60, 8-bit).
cell11: ld a,(ix+14)
        add a,0x60                              ; not-address: the drawer's LD A,96 / ADD A,C
        ret

; ycell: A = sprite Y of row 11's cell. ycella: of the cell whose low byte is A (middle third).
ycell:  call cell11
ycella: and 0xE0
        rrca
        rrca
        add a,96                                ; not-address: 8 rows (the middle third) * 8 + the sprite Y of the top edge 32
        ret

; tree: DE -> the cell's pixel line 0, HL -> the graphic's 8 bytes: pattern of the cell's pixels outside the graphic,
; then 8 empty rows.
tree:   ld b,8
.t1:    ld a,(hl)
        cpl
        ex de,hl
        and (hl)
        ex de,hl
        call prow
        inc hl
        inc d
        djnz .t1
        ld b,8
.t2:    xor a
        call prow
        djnz .t2
        ret

; sel: A = sprite (and pattern slot): select it. Keeps every register.
sel:    push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ret

; hide1: A = sprite: hidden (4-byte form, attribute 3 = 0).
hide1:  call sel
        xor a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        ret

; prow: A = 8 pixels -> one 16-pixel pattern row (4-bit: pixel 1 = set, 0 = transparent; columns 8-15 empty).
; Keeps BC, DE, HL.
prow:   push bc
        ld c,a
        ld b,4
.p:     xor a
        sla c
        adc a,a
        add a,a
        add a,a
        add a,a
        add a,a
        sla c
        adc a,0
        out (P_PATT),a
        djnz .p
        xor a
        out (P_PATT),a
        out (P_PATT),a
        out (P_PATT),a
        out (P_PATT),a
        pop bc
        ret

; show: A = the attribute whose ink (and bright) colours the sprite, D = Y, E = sprite; X from the column.
show:   push af
        ld a,e
        call sel
        call cell11
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32                                ; not-address: sprite X of the screen's left edge
        add hl,bc
        ld a,l
        out (P_ATTR),a                          ; X
        ld a,d
        out (P_ATTR),a                          ; Y
        pop af
        ld c,a
        and 7
        bit 6,c
        jr z,.n
        or 8
.n:     rlca
        rlca
        rlca
        rlca
        or h
        out (P_ATTR),a                          ; palette offset = ink + 8 * bright, X8
        ld a,e
        or 0xC0
        out (P_ATTR),a                          ; visible, fifth byte, pattern slot E
        ld a,0x80
        out (P_ATTR),a                          ; 4-bit, first half of the slot
        ret

h_pend: jp nz,SITE_LOCAL_PASS_LOOP           ; the displaced JP NZ: the next column
        push af
        push bc
        push hl
        ld hl,(COL1V)
        ld c,0
        call hideif
        ld hl,(COL2V)
        ld c,3
        call hideif
        pop hl
        pop bc
        pop af
        ret                                     ; the pass's own RET

; hideif: HL -> a bike's column, C = its first sprite: hide its three sprites unless the pass drew it.
hideif: ld a,(hl)
        dec a
        cp 30                                   ; not-address: the pass's columns 1-30
        jr nc,.h
        ld hl,(SIZEV)
        ld a,(hl)
        cp 2
        ret m
        cp 4
        ret m
.h:     ld a,c
        call sel
        xor a
        ld b,12                                 ; not-address: three sprites, 4 bytes each
.z:     out (P_ATTR),a
        djnz .z
        ret

hide_sprites:                                   ; the screen-clear hook: all six bike sprites off, then the clear
        push af
        push bc
        xor a
        call sel
        ld b,24                                 ; not-address: six sprites, 4 bytes each
.z:     out (P_ATTR),a
        djnz .z
        pop bc
        pop af
        ld hl,HW_SCREEN                         ; the displaced LD HL,0x4000
        jp SITE_SCREEN_CLEAR + 3
rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        ld hl,colours
        ld c,1
        ld b,16
.pl:    ld a,c
        nextreg 0x40,a                          ; index 16 * offset + 1
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        ld a,c
        add a,16
        ld c,a
        djnz .pl
        nextreg 0x4B,0                          ; transparent index 0
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,0x4000                            ; not-address: the whole pattern RAM (16K) to 0
.c:     out (P_PATT),a
        dec hl
        ld a,h
        or l
        ld a,0
        jr nz,.c
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; the ULA's 16 colours, RRRGGGBB (offset = ink + 8 * bright)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "dc_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "dc_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

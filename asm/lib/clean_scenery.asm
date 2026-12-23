; Shared hook library: the option "Clean scenery" (nexclash/cleanscenery.py). The colours of
; tile scenery inside its drawn shapes instead of 8 x 8 squares. NEW engines only.
;
; Layer 2 (256 x 192, 8 bits) lies over the ULA and under the sprites. It is see-through but for the pixels whose colour the
; game's sheet changes; the ULA keeps every byte the game draws, so shapes, writing and the panel cannot differ. A sheet entry
; shows only while the game's tile map holds, in its cell, the tile it was made for: a cell the game changes shows the game's
; own drawing. No rule is worked out here and no colour is read from the screen.
;
; The engine defines, before the INCLUDE (in the option's own 8K page, mapped at CS_ORG while a routine runs):
;   CS_ORG    the page's address: bytes 0-15 the variables below (0-2 left to HLIB_V_R), the code after them
;   CS_MMU    the MMU NextReg of the slot Layer 2 is written through, CS_WIN its address, CS_BACK the game's page there. The
;             game's interrupt routine must not use that slot, nor CS_ORG's.
;   CS_L2     Layer 2's first 8K page (32 lines a page; run-time only, not in the .nex)
;   CS_MAP    the game's tile map: one byte a cell, 32 cells a row, row 0 = screen lines 0-7
;   CS_ROOMS  the page's tables (cleanscenery.pack), as many words as there are rooms
; and stores the address of the shape words at CS_SHP (cleanscenery.pack gives it).
; NextRegs 0x43 and 0x69 are written whole: the engine must use the first ULA and sprite palettes, no ULANext and the normal
; screen (not the shadow screen of port 0x7FFD, not a Timex mode) while the option runs; else keep those bits here first.
; The caller has saved the registers and set 28 MHz. AF, BC, DE, HL lost; no IX, IY, alternate registers, DI or EI.
CS_CUR  EQU CS_ORG + 4                          ; the list of the room on show, 0 = none
CS_SHP  EQU CS_ORG + 6                          ; the shape words
CS_MODE EQU CS_ORG + 8                          ; 0xFF: draw, 0: take off
CS_INV  EQU CS_ORG + 9                          ; NextReg 0x43: 4 = the palette for inverted colour cells

; A = the room, its tile map and its screen complete: the last room's pixels off, this room's on, Layer 2 on.
cs_room:
        push af
        xor a
        ld (CS_MODE),a
        call cs_walk
        pop af
        ld l,a
        ld h,0
        add hl,hl
        ld de,CS_ROOMS
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (CS_CUR),de
        ld a,0xFF
        ld (CS_MODE),a
        call cs_walk
        xor a
        ld (CS_INV),a
        nextreg 0x43,a
        nextreg 0x69,0x80
        ret

; Layer 2 off (a room set-up, leaving play): NEXTREG 0x69,0 in the engine's hook. The next cs_room shows it again.

; The game has inverted the colour cells (every ink and paper bit), or put them back.
cs_invert:
        ld a,(CS_INV)
        xor 4
        ld (CS_INV),a
        nextreg 0x43,a
        ret

; HL = the address in the map of a cell the game has just given a tile: its entry off, and on again if it is its tile.
cs_cell:
        ld de,0 - CS_MAP
        add hl,de
        ex de,hl                                ; DE = the cell
        ld hl,(CS_CUR)
        ld a,h
        or l
        ret z
        ld b,(hl)
        inc hl
.l:     ld a,(hl)
        cp e
        jr nz,.n
        inc hl
        ld a,(hl)
        dec hl
        rlca
        xor d
        rrca
        jr nc,.is
.n:     inc hl
        inc hl
        inc hl
        djnz .l
        ret
.is:    push hl
        xor a
        ld (CS_MODE),a
        call cs_one
        pop hl
        ld a,0xFF
        ld (CS_MODE),a
        call cs_one
        nextreg CS_MMU,CS_BACK
        ret

cs_walk:
        ld hl,(CS_CUR)
        ld a,h
        or l
        ret z
        ld b,(hl)
        inc hl
.l:     push bc
        call cs_one
        pop bc
        djnz .l
        nextreg CS_MMU,CS_BACK
        ret

; HL -> an entry (cell low; bit 7 cell bit 8, bits 0-6 shape high; shape low): drawn when the map holds its tile, or taken
; off (CS_MODE). HL -> the next entry. The slot CS_MMU is left on Layer 2.
cs_one: ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld b,a
        res 7,b                                 ; BC = the shape
        rlca
        and 1
        ld d,a                                  ; DE = the cell
        ld hl,(CS_SHP)
        add hl,bc
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                  ; HL = the shape: tile, count, pixels
        ld a,(CS_MODE)
        or a
        jr z,.at
        push hl
        ld hl,CS_MAP
        add hl,de
        ld a,(hl)
        pop hl
        cp (hl)
        jr nz,.no
.at:    inc hl
        ld b,(hl)
        inc hl
        ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld c,a                                  ; C = the cell's x
        ld a,e
        rlca
        rlca
        rlca
        and 7
        bit 0,d
        jr z,.r
        or 8
.r:     ld e,a                                  ; the cell's row
        rrca
        rrca
        and 7
        add a,CS_L2
        nextreg CS_MMU,a
        ld a,e
        and 3
        add a,a
        add a,a
        add a,a
        add a,high CS_WIN
        ld d,a                                  ; D = the high byte of the cell's first line
.p:     ld a,(hl)                               ; row * 8 + x
        inc hl
        push de
        ld e,a
        rrca
        rrca
        rrca
        and 7
        add a,d
        ld d,a
        ld a,e
        and 7
        add a,c
        ld e,a
        ld a,(CS_MODE)
        and (hl)
        ld (de),a
        inc hl
        pop de
        djnz .p
.no:    pop hl
        ret

; ---- start-up, called once by the engine's setup: Layer 2 cleared, its two palettes, its registers; off ------------------
; PALETTES? -> 32 bytes (cleanscenery.palette(), palette(True)); PAGES? = 8K pages used (4 = 128 lines); LINES? on show.
        MACRO CS_SETUP PALETTES?, PAGES?, LINES?
        ld bc,0x243B
        ld a,CS_MMU
        out (c),a
        inc b
        in a,(c)
        push af                                 ; what the slot holds now
        ld a,CS_L2
.cs_c:  nextreg CS_MMU,a
        push af
        ld hl,CS_WIN
        ld de,CS_WIN + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop af
        inc a
        cp CS_L2 + PAGES?
        jr nz,.cs_c
        pop af
        nextreg CS_MMU,a
        nextreg 0x43,0x10                       ; Layer 2's first palette
        ld hl,PALETTES?
        ld b,16
        nextreg 0x40,0
.cs_p:  ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .cs_p
        nextreg 0x43,0x50                       ; and its second
        ld b,16
        nextreg 0x40,0
.cs_q:  ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .cs_q
        nextreg 0x43,0
        nextreg 0x12,CS_L2 / 2
        nextreg 0x70,0                          ; 256 x 192, 8 bits
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x1C,1                          ; Layer 2 clip index reset
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,LINES? - 1
        nextreg 0x69,0
        ENDM

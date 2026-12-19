; Back to Skool's own copy of the Skool family's painted-school layer, as this game was built with it (Skool Daze's
; asm/skool_layer.inc has moved on since; each game keeps its own engine).
; The Skool family's painted school on Layer 2 (shared by Skool Daze and Back to Skool; nexclash/skool_paint.py
; builds the data). Layer 2 (256 x 192, 8-bit, above the ULA, below the sprites, clipped to the play area) holds a
; ring of 32 map columns of the owner's painting: map column m at ring column m AND 31, the X scroll putting LEFTCOL
; at screen column 0. The ULA's play area is hidden under it, so everything the game draws over its school is redrawn
; into Layer 2 by update_cell, from the ULA cell and REF (what the painting depicts: 8 pixel bytes + attribute per
; map cell):
;   equal to REF                  -> the painting
;   same attribute, other pixels  -> the painting, the differing pixels in the cell's ink or paper (blackboard writing)
;   another attribute             -> the game's own drawing in its colours, ink and paper swapped in FLASH's phase
;                                    (speech bubbles, flashing shields)
; Data pages, mapped only while a routine here runs (the IM 1 handler uses slots 0 and 2 only):
;   school store SCHPAGE..: column-major, SCHCOLS columns a page, COLBYTES (= ROWS * 64) bytes a column
;   REF REFPAGE..: 16 bytes a map cell (8 pixel bytes, attribute), cell = row * MAPW + column, 512 cells a page
;   Layer 2 L2PAGE..: 32 lines a page
; Required EQUs: LEFTCOL, ROWS, MAPW, L2PAGE, SCHPAGE, SCHCOLS, COLBYTES, REFPAGE, SPEC, FRAMES, SLOT3, SLOT4,
; SLOT5; the including file defines v_cut (screen columns not yet showing the school). No IX, IY, I, IFF.

; ---- l2_commit: after each commit; every register but IX, IY lost
l2_commit:
        ld a,(v_scen)
        or a
        ret z
        ld a,(v_cut)
        cp 32
        jr c,l2c_on
        nextreg 0x69,0                  ; Layer 2 off while nothing on screen is school
        ld a,0xFF
        ld (v_l2left),a
        ret
l2c_on: add a,a
        add a,a
        add a,a
        nextreg 0x1C,1                  ; Layer 2 clip index reset
        nextreg 0x18,a                  ; x1: the cut columns show the ULA
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,ROWS * 8 - 1
        ld a,(LEFTCOL)
        ld c,a
        ld a,(v_l2left)
        cp c
        jr z,l2c_scroll
        inc a
        cp c
        jr z,l2c_right
        sub 2
        cp c
        jr z,l2c_left
        ld a,c                          ; anywhere else: the whole window
        ld (v_l2left),a
        ld b,32
l2c_all: push bc
        ld a,c
        call l2_column
        pop bc
        inc c
        djnz l2c_all
        jr l2c_scroll
l2c_right:
        ld a,c                          ; the view one column right: the new column is LEFTCOL + 31
        ld (v_l2left),a
        add a,31
        call l2_column
        jr l2c_scroll
l2c_left:
        ld a,c                          ; one column left: the new column is LEFTCOL
        ld (v_l2left),a
        call l2_column
l2c_scroll:
        ld a,(LEFTCOL)
        and 31
        add a,a
        add a,a
        add a,a
        nextreg 0x16,a                  ; X scroll
        nextreg 0x69,0x80               ; Layer 2 on
        ld a,(FRAMES)                   ; FLASH's phase changed: the flashing cells again
        and 16
        ld hl,v_flph
        cp (hl)
        ret z
        ld (hl),a
        ld b,0
l2c_fr: ld c,0
l2c_fc: push bc
        call cell_index
        call bit_of
        ld hl,v_fla
        add hl,de
        and (hl)
        pop bc
        jr z,l2c_fn
        push bc
        call update_cell
        pop bc
l2c_fn: inc c
        ld a,c
        cp 32
        jr nz,l2c_fc
        inc b
        ld a,b
        cp ROWS
        jr nz,l2c_fr
        ret

; ---- update_rect: screen cells from B (row), C (column), D rows by E columns, clipped to the play area
update_rect:
        ld a,(v_scen)
        or a
        ret z
        ld a,(v_cut)
        cp 32
        ret nc
ur_r:   ld a,b
        cp ROWS
        ret nc
        push bc
        push de
ur_c:   ld a,c
        cp 32
        jr nc,ur_cn
        push bc
        push de
        call update_cell
        pop de
        pop bc
ur_cn:  inc c
        dec e
        jr nz,ur_c
        pop de
        pop bc
        inc b
        dec d
        jr nz,ur_r
        ret

; HL = map cell index of screen cell (B row, C column) = B * MAPW + LEFTCOL + C; BC kept (Z80N MUL; MAPW < 256)
cell_index:
        ld a,(LEFTCOL)
        add a,c
        ld l,a
        ld h,0
        ld d,b
        ld e,MAPW
        mul d,e
        add hl,de
        ret

; HL = cell index -> DE = byte (index / 8), A = the bit's mask (0x80 >> (index AND 7)); BC kept (Z80N SETAE)
bit_of: ld e,l
        setae
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ex de,hl
        ret

; ---- l2_column: A = map column (on screen): the painting's column into the ring, then its cells again
l2_column:
        ld (v_mc),a
        call src_page                   ; slot 4 = the column's store page, HL = its first byte
        ld a,(v_mc)
        and 31
        add a,a
        add a,a
        add a,a
        ld e,a                          ; E = x in the ring
        ld b,0                          ; B = line
lc_y:   ld a,b
        and 31
        jr nz,lc_s
        ld a,b
        rlca
        rlca
        rlca
        and 7
        add a,L2PAGE
        nextreg 0x53,a
lc_s:   ld a,b
        and 31
        or 0x60
        ld d,a
        push bc
        ldi                             ; 8 bytes (E stays in its 256-byte row: the ring x is at most 248)
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        pop bc
        ld a,e
        sub 8
        ld e,a
        inc b
        ld a,b
        cp ROWS * 8
        jr nz,lc_y
        call slots_back
        ld b,0                          ; its cells: painted now, then measured against the screen
lc_r:   ld a,(LEFTCOL)
        ld c,a
        ld a,(v_mc)
        sub c
        ld c,a
        push bc
        call cell_index
        call bit_of
        cpl
        ld c,a
        ld hl,v_ovl
        add hl,de
        ld a,(hl)
        and c
        ld (hl),a
        ld hl,v_fla
        add hl,de
        ld a,(hl)
        and c
        ld (hl),a
        pop bc
        push bc
        call update_cell
        pop bc
        inc b
        ld a,b
        cp ROWS
        jr nz,lc_r
        ret

; slot 4 = the store page of map column v_mc; HL = 0x8000 + the column's offset there
src_page:
        ld a,(v_mc)
        ld c,0
sp_d:   cp SCHCOLS
        jr c,sp_q
        sub SCHCOLS
        inc c
        jr sp_d
sp_q:   ld b,a
        ld a,c
        add a,SCHPAGE
        nextreg 0x54,a
        ld hl,0x8000
        ld de,COLBYTES
        inc b
sp_m:   dec b
        ret z
        add hl,de
        jr sp_m

slots_back:
        nextreg 0x53,SLOT3
        nextreg 0x54,SLOT4
        nextreg 0x55,SLOT5
        ret

; slot 3 = the Layer 2 page of cell (v_row, v_mc); DE = its first byte
cell_dst:
        ld a,(v_row)
        srl a
        srl a
        add a,L2PAGE
        nextreg 0x53,a
        ld a,(v_row)
        and 3
        add a,a
        add a,a
        add a,a
        or 0x60
        ld d,a
        ld a,(v_mc)
        and 31
        add a,a
        add a,a
        add a,a
        ld e,a
        ret

; ---- update_cell: screen cell B (row), C (column) into Layer 2 (rules at the top); every register but IX, IY lost
update_cell:
        ld a,b
        ld (v_row),a
        call cell_index
        ld (v_i),hl
        ld a,(LEFTCOL)
        add a,c
        ld (v_mc),a
        ld a,b                          ; the ULA cell: 8 pixel bytes, then the attribute, into v_cell
        and 0x18
        or 0x40
        ld h,a
        ld a,b
        and 7
        rrca
        rrca
        rrca
        or c
        ld l,a
        ld de,v_cell
        ld b,8
uc_u:   ld a,(hl)
        ld (de),a
        inc de
        inc h
        djnz uc_u
        ld a,(v_row)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld a,h
        or 0x58
        ld h,a
        ld a,(hl)
        ld (de),a
        ld hl,(v_i)                     ; REF: page REFPAGE + i / 512, 0xA000 + (i AND 511) * 16
        ld a,h
        srl a
        add a,REFPAGE
        nextreg 0x55,a
        ld a,h
        and 1
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or 0xA0
        ld h,a
        ld (v_ref),hl
        ld de,v_cell
        ld b,8
        ld c,0
uc_c:   ld a,(de)
        cp (hl)
        jr z,uc_c1
        inc c
uc_c1:  inc de
        inc hl
        djnz uc_c
        ld a,(de)
        cp (hl)
        ld a,2
        jr nz,uc_m                      ; another attribute
        dec a
        inc c
        dec c
        jr nz,uc_m                      ; same attribute, other pixels
        xor a                           ; equal
uc_m:   ld (v_mode),a
        ld hl,(v_i)
        call bit_of
        ld (v_bit),a
        ld (v_byte),de
        ld a,(v_mode)
        or a
        jr nz,uc_draw
        ld hl,v_ovl                     ; equal: the painting again, if something else was drawn there
        add hl,de
        ld a,(v_bit)
        and (hl)
        jp z,slots_back
uc_draw:
        ld a,(v_mode)
        cp 2
        jr z,uc_over
        call src_page                   ; the painting's cell: HL = column + row * 64
        ld a,(v_row)
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        call cell_dst
        ld b,8
uc_p:   push bc                         ; a line of the painting (DE kept: in ring column 31 the LDIR carries into D)
        push de
        ld bc,8
        ldir
        pop de
        pop bc
        inc d
        djnz uc_p
        ld a,(v_mode)
        or a
        jr z,uc_bits
uc_over:
        ld a,(v_cell + 8)               ; ink and paper as Layer 2 indices, swapped in FLASH's phase
        ld c,a
        and 0x40
        rrca
        rrca
        rrca                            ; BRIGHT * 8
        ld b,a
        ld a,c
        and 7
        add a,b
        add a,SPEC
        ld (v_ink),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        add a,b
        add a,SPEC
        ld (v_pap),a
        bit 7,c
        jr z,uc_o1
        ld a,(v_flph)
        or a
        jr z,uc_o1
        ld a,(v_ink)
        ld b,a
        ld a,(v_pap)
        ld (v_ink),a
        ld a,b
        ld (v_pap),a
uc_o1:  call cell_dst
        ld hl,v_cell
        ld a,8
        ld (v_n),a
uc_ol:  ld a,(v_mode)               ; C = the pixels to draw: all (another attribute) or those that differ
        cp 2
        ld a,0xFF
        jr z,uc_om
        push hl
        ld hl,(v_ref)
        ld a,(hl)
        inc hl
        ld (v_ref),hl
        pop hl
        xor (hl)
uc_om:  ld c,a
        ld b,(hl)
        push hl
        push de
        ld h,0x80
uc_ob:  ld a,c
        and h
        jr z,uc_on
        ld a,b
        and h
        ld a,(v_pap)
        jr z,uc_ow
        ld a,(v_ink)
uc_ow:  ld (de),a
uc_on:  inc e
        srl h
        jr nz,uc_ob
        pop de
        inc d
        pop hl
        inc hl
        ld a,(v_n)
        dec a
        ld (v_n),a
        jr nz,uc_ol
uc_bits:
        ld de,(v_byte)                  ; the overlay and flash bits
        ld a,(v_bit)
        ld c,a
        ld hl,v_ovl
        add hl,de
        ld a,(v_mode)
        or a
        ld a,(hl)
        jr z,uc_b0
        or c
        jr uc_b1
uc_b0:  ld b,a
        ld a,c
        cpl
        and b
uc_b1:  ld (hl),a
        ld hl,v_fla
        add hl,de
        ld a,c
        cpl
        and (hl)
        ld b,a
        ld a,(v_mode)
        cp 2
        jr nz,uc_b2
        ld a,(v_cell + 8)
        bit 7,a
        jr z,uc_b2
        ld a,b
        or c
        ld b,a
uc_b2:  ld (hl),b
        jp slots_back

; ---- layer state (the page's RAM)
v_scen:  db 1                           ; 1: the painted school shown (0: the game's own, a future menu switch)
v_l2left: db 0xFF                       ; LEFTCOL the ring holds (0xFF: none yet)
v_flph:  db 0
v_row:   db 0
v_mc:    db 0
v_mode:  db 0
v_bit:   db 0
v_n:     db 0
v_ink:   db 0
v_pap:   db 0
v_i:     dw 0
v_byte:  dw 0
v_ref:   dw 0
v_cell:  ds 9
v_ovl:   ds (ROWS * MAPW + 7) / 8       ; map cells drawn other than the painting
v_fla:   ds (ROWS * MAPW + 7) / 8       ; ... and flashing
layer_end:

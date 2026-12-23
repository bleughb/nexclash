; Shared hook library: the option "Clean scenery" for a map that scrolls by whole columns (nexclash/cleanscenery.py
; pack_columns; the still-screen form is lib/clean_scenery.asm). NEW engines only.
;
; Layer 2 (256 x 192, 8 bits) under the sprites, over the ULA, see-through but for the pixels whose colour the sheet changes.
; It is a ring of 32 map columns: map column m at Layer 2 column m AND 31; the X scroll puts the view's left column in place.
; A new column is drawn into the ring while it is still outside the clip window, so it comes in with its colours; the scroll
; register is written with the game's own copy of the screen, inside one blank.
; Each pixel shows only while the ULA pixel under it is the tile's own: a figure the game draws over a changed cell stays
; whole. A cell whose code in the game's screen map is not the entry's tile shows nothing.
;
; The engine defines before the INCLUDE:
;   CR_PG1, CR_PG2  the two table pages; CR_L2 Layer 2's first page (6 pages, run-time only)
;   CR_MMU, CR_WIN, CR_BACK   the slot Layer 2 is written through, its address, the game's page there
;   CR_CODES  the game's map of the screen: 32 tile codes a row, screen row 0 first; CR_COL0 the screen column of the view's
;             left column; CR_COLS its columns; CR_ROW0 the screen row of the sheet's row 0; CR_ROWS its rows
; Slot 0 (ROM, 0x0000-0x1FFF) holds a table page while a routine runs: interrupts off. Tables at 16; bytes 0-15 of page 1
; are the variables below. 28 MHz set by the caller. AF, BC, DE, HL lost.
CR_R    EQU 0                                   ; 0-2: HLIB_V_R
CR_COL  EQU 4                                   ; the map column at the view's left
CR_TAB  EQU 6                                   ; the area's column table, 0 = none
CR_SPD  EQU 8                                   ; the caller's speed
CR_WAITED EQU 9                                 ; lines waited for the blank
CR_DIF  EQU 0                                   ; in page 2: the 8 bytes of bits that are not the tile's
CR_N    EQU 10                                  ; cr_check: columns left; +1 first row, +2 the row after the last

; A = the area, C = the view's left column: Layer 2 filled for the whole view, the scroll set. It stays off or on.
cr_view:
        ld l,a
        ld h,0
        add hl,hl
        ld de,16
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (CR_TAB),hl
        ld a,c
        ld (CR_COL),a
        ld b,CR_COLS
.l:     push bc
        ld a,c
        call cr_column
        pop bc
        inc c
        djnz .l
; the X scroll for CR_COL
cr_scroll:
        ld a,(CR_COL)
        sub CR_COL0
        add a,a
        add a,a
        add a,a
        nextreg 0x16,a
        ret

; A = a map column: its place in the ring cleared, then its entries drawn whole.
cr_column:
        ld (CR_N + 3),a
        and 31
        add a,a
        add a,a
        add a,a
        ld e,a                                  ; E = x in the ring
        ld b,CR_ROW0 / 4 + CR_L2
.pg:    ld a,b                                  ; the pages the view's rows lie in
        nextreg CR_MMU,a
        ld d,high CR_WIN
        ld c,32
        xor a
.ln:    ld h,d
        ld l,e
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc d
        dec c
        jr nz,.ln
        inc b
        ld a,b
        cp (CR_ROW0 + CR_ROWS - 1) / 4 + CR_L2 + 1
        jr nz,.pg
        ld a,(CR_N + 3)
        call cr_list
        jr z,.done
        ld b,(hl)
        inc hl
.e:     push bc
        ld b,(hl)                               ; row
        inc hl
        ld c,(hl)                               ; shape
        inc hl
        push hl
        push de
        call cr_shape
        ld a,9                                  ; past the tile and its 8 bytes
        add hl,a
        ld a,b
        add a,CR_ROW0
        ld c,a
        call cr_draw
        pop de
        pop hl
        nextreg 0x50,CR_PG1
        pop bc
        djnz .e
.done:  nextreg CR_MMU,CR_BACK
        ret

; A = a map column -> HL = its list, Z = none. E kept (D lost).
cr_list:
        ld d,a
        ld hl,(CR_TAB)
        ld a,h
        or l
        ret z
        ld a,d
        cp (hl)                                 ; past the map's last column: none
        jr c,.in
        xor a
        ret
.in:    inc hl
        push de
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        pop de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret

; C = shape -> HL = its record; page 2 is in slot 0 afterwards. B, E kept.
cr_shape:
        nextreg 0x50,CR_PG2
        ld l,c
        ld h,0
        add hl,hl
        ld a,16
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret

; HL -> pixel count and pixels, C = the screen row, E = x in the ring: every pixel, or (cr_drawd) the pixels whose bit in
; CR_DIF is 0, the others cleared.
cr_draw:
        call cr_at
        ld b,(hl)
        inc hl
.p:     ld a,(hl)                               ; line * 8 + x
        inc hl
        push de
        ld c,a
        rrca
        rrca
        rrca
        and 7
        add a,d
        ld d,a
        ld a,c
        and 7
        add a,e
        ld e,a
        ld a,(hl)
        inc hl
        ld (de),a
        pop de
        djnz .p
        ret

cr_drawd:
        call cr_at
        ld b,(hl)
        inc hl
.p:     push bc
        push de
        ld a,(hl)
        inc hl
        push hl
        ld c,a
        rrca
        rrca
        rrca
        and 7
        ld h,high CR_DIF
        ld l,a
        ld b,(hl)                               ; the line's bits that are not the tile's (CR_DIF is at 0)
        pop hl
        add a,d
        ld d,a
        ld a,c
        and 7
        ld c,a
        add a,e
        ld e,a
        ld a,b
        inc c
.r:     rlca
        dec c
        jr nz,.r
        ld a,0
        jr c,.w
        ld a,(hl)
.w:     ld (de),a
        inc hl
        pop de
        pop bc
        djnz .p
        ret

; C = the screen row -> its Layer 2 page in the slot, D = the high byte of its first line. E, HL kept.
cr_at:  ld a,c
        rrca
        rrca
        and 7
        add a,CR_L2
        nextreg CR_MMU,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        add a,high CR_WIN
        ld d,a
        ret

; The changed cells of a rectangle again, against the ULA: A = first screen column, B = columns, C = first screen row,
; D = the screen row after the last. (The view's own cells only.)
cr_check:
        ld e,a                                  ; clip to the view: columns
        ld a,CR_COL0 - 1
        cp e
        jr c,.a
        ld a,e                                  ; starts left of the view
        add a,b
        sub CR_COL0
        ret z
        ret c
        ld b,a
        ld e,CR_COL0
.a:     ld a,e
        add a,b
        cp CR_COL0 + CR_COLS + 1
        jr c,.b
        ld a,CR_COL0 + CR_COLS
        sub e
        ret z
        ret c
        ld b,a
.b:     ld a,b
        ld (CR_N),a
        ld a,c
        ld (CR_N + 1),a
        ld a,d
        ld (CR_N + 2),a
.col:   push de                                 ; E = the screen column
        ld a,(CR_COL)
        add a,e
        sub CR_COL0
        call cr_list
        jr z,.nx
        ld b,(hl)
        inc hl
.e:     push bc
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld a,(CR_N + 1)
        ld d,a
        ld a,b
        add a,CR_ROW0
        cp d
        jr c,.no
        ld a,(CR_N + 2)
        ld d,a
        ld a,b
        add a,CR_ROW0
        cp d
        jr nc,.no
        push de
        call cr_cell
        pop de
        nextreg 0x50,CR_PG1
.no:    pop hl
        pop bc
        djnz .e
.nx:    pop de
        inc e
        ld hl,CR_N
        dec (hl)
        jr nz,.col
        nextreg CR_MMU,CR_BACK
        ret

; B = the sheet's row, C = shape, E = screen column: the entry against the game's code and the ULA's bits. E lost.
cr_cell:
        call cr_shape                           ; HL = the record
        ld a,b
        add a,CR_ROW0
        ld c,a                                  ; C = the screen row
        push hl
        ld l,a
        ld h,0
        ld d,h
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; row * 32 + column
        push hl
        push de
        ld de,CR_CODES
        add hl,de
        ld b,(hl)                               ; the code on the screen
        pop de
        pop hl
        ld a,c                                  ; the ULA cell: 010 and row bits 4-3, then row bits 2-0 and the column
        and 0x18
        or 0x40
        ld h,a                                  ; L is row * 32 + column already
        ex (sp),hl                              ; HL = the record, (SP) = the ULA cell
        push de
        nextreg 0x50,CR_PG1
        ld a,(CR_COL)
        nextreg 0x50,CR_PG2
        add a,e
        sub CR_COL0
        and 31
        add a,a
        add a,a
        add a,a
        pop de
        ld e,a                                  ; E = x in the ring
        ld a,b
        cp (hl)
        inc hl
        ex de,hl                                ; DE = the tile's bytes, L = x
        ld a,l
        pop hl                                  ; HL = the ULA cell
        push af                                 ; Z = the tile is there; x
        push bc
        ld bc,CR_DIF
        jr nz,.wrong
.d:     ld a,(de)
        inc de
        xor (hl)
        inc h
        ld (bc),a
        inc c
        bit 3,c
        jr z,.d
        jr .got
.wrong: ld a,0xFF
        ld (bc),a
        inc de
        inc c
        bit 3,c
        jr z,.wrong
.got:   ld h,high CR_DIF
        ld l,0
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or (hl)
        inc l
        or (hl)
        inc l
        or (hl)
        inc l
        or (hl)
        inc l
        or (hl)
        inc l
        or (hl)
        ex de,hl
        pop bc
        ld d,a
        pop af
        ld e,a
        ld a,d
        or a
        jp z,cr_draw
        jp cr_drawd

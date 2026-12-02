; The Skool family's painted school on Layer 2 (shared by Skool Daze and Back to Skool; nexclash/skool_paint.py
; builds the data). Layer 2 (256 x 192, 8-bit, above the ULA, below the sprites, clipped to the play area) holds a
; ring of 32 map columns of the owner's painting: map column m at ring column m AND 31, the X scroll putting LEFTCOL
; at screen column 0. The ULA's play area lies under it. Each cell of Layer 2 follows the ULA cell under it, measured
; against REF (what the painting depicts: 8 pixel bytes + attribute per map cell) by update_cell:
;   equal to REF                  -> the painting
;   same attribute, other pixels  -> the painting, the differing pixels in the cell's ink or paper (blackboard writing)
;   another attribute, or a map    -> see-through (index 0): the ULA shows the game's own drawing in its own colours,
;   tile >= OWNTILE (a speech        FLASH by the hardware (speech bubbles and their text, the lines box, a flashing
;   bubble's own tiles)              shield): exact and in step, at no cost while it changes
; When cells are measured: every cell of a column the ring takes in (a scroll step, a whole redraw); the cells a
; writer hook names (update_rect, update_at); every cell whose attribute changed (attr_scan, after a writer that may
; change attributes anywhere); rectangles left waiting for the game's next refresh (l2_pend, processed at a commit
; with v_kind = 2: a writer that leaves the redrawing to the refresh). v_attr keeps the attributes as last measured (screen columns, shifted with each scroll step).
; Data pages, mapped only while a routine here runs (the IM 1 handler uses slots 0 and 2 only):
;   school store SCHPAGE..: column-major, SCHCOLS columns a page, COLBYTES (= ROWS * 64) bytes a column
;   REF REFPAGE..: 16 bytes a map cell (8 pixel bytes, attribute without FLASH), cell = row * MAPW + column
;   Layer 2 L2PAGE..: 32 lines a page
; Required EQUs: LEFTCOL, DIRTY (the refresh's dirty bits), ROW0 (the map row at screen row 0), OWNTILE, ROWS, MAPW, L2PAGE, SCHPAGE, SCHCOLS, COLBYTES, REFPAGE, SPEC, SLOT3, SLOT4, SLOT5; the
; including file defines v_cut (screen columns not yet showing the school) and v_kind (2: the commit after the
; refresh). Uses AF, BC, DE, HL only (no IX, IY, I, IFF, alternate registers).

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
        cp 0xFF
        jr z,l2c_whole                  ; nothing drawn yet
        cp c
        jr z,l2c_scroll
        ld b,1                          ; the view one column right: the new column is LEFTCOL + 31
        inc a
        cp c
        jr z,l2c_step
        ld b,2                          ; one column left: the new column is LEFTCOL
        sub 2
        cp c
        jr z,l2c_step
l2c_whole:
        ld a,c                          ; anywhere else: the whole window, its school columns (a cut column is drawn
        ld (v_l2left),a                 ; as the new column of the left step that uncovers it)
        ld a,(v_cut)
        ld b,a
        add a,c
        ld c,a                          ; the first map column shown
        ld a,32
        sub b
        ld b,a                          ; the columns shown
l2c_all: push bc
        ld a,c
        call l2_column
        pop bc
        inc c
        djnz l2c_all
        jr l2c_scroll
l2c_step:
        ld a,c
        ld (v_l2left),a
        ld a,b
        ld (v_shift),a
        call attr_shift
        ld a,(v_shift)
        dec a
        ld a,(v_l2left)
        jr nz,l2c_s1
        add a,31
l2c_s1: call l2_column
l2c_scroll:
        ld a,(LEFTCOL)
        and 31
        add a,a
        add a,a
        add a,a
        nextreg 0x16,a                  ; X scroll
        nextreg 0x69,0x80               ; Layer 2 on
        ld a,(v_kind)
neg_pend: cp 2
        ret nz
        call watch_post
        ld a,(v_npend)                  ; the refresh: the rectangles waiting for it
        or a
        ret z
        ld hl,v_pend
lp_l:   push af
        ld b,(hl)                       ; row
        inc hl
        ld c,(hl)                       ; map column
        inc hl
        ld d,(hl)                       ; rows
        inc hl
        ld e,(hl)                       ; columns
        inc hl
        push hl
        ld a,(LEFTCOL)
        ld h,a
        ld a,c
        sub h
        jr nc,lp_r                      ; the first column on or right of the view's left
        neg                             ; A = columns left of the view
        cp e
        jr nc,lp_n                      ; all of them
        ld h,a
        ld a,e
        sub h
        ld e,a
        xor a
lp_r:   cp 32
        jr nc,lp_n
        ld c,a
        call update_rect
lp_n:   pop hl
        pop af
        dec a
        jr nz,lp_l
        ld (v_npend),a
        ret

; ---- l2_pend: B row, C map column, D rows, E columns: measured at the next refresh's commit (the game redraws them)
l2_pend:
        ld a,(v_npend)
        or a
        jr z,pd_add
        ld hl,v_pend                    ; already waiting: nothing to add
pd_l:   push af
        ld a,(hl)
        cp b
        jr nz,pd_n
        inc hl
        ld a,(hl)
        dec hl
        cp c
        jr nz,pd_n
        inc hl
        inc hl
        ld a,(hl)
        dec hl
        dec hl
        cp d
        jr nz,pd_n
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        dec hl
        dec hl
        dec hl
        cp e
        jr nz,pd_n
        pop af
        ret
pd_n:   inc hl
        inc hl
        inc hl
        inc hl
        pop af
        dec a
        jr nz,pd_l
        ld a,(v_npend)
        cp NPEND
        jr c,pd_add
        ld hl,v_lost                    ; full: counted (never in the recordings)
        inc (hl)
        ret
pd_add: ld hl,v_npend
        inc (hl)
        add a,a
        add a,a
        push de
        ld e,a
        ld d,0
        ld hl,v_pend
        add hl,de
        pop de
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        ret

; ---- the watch list: map cells whose tiles the game changed (chalk written, a board wiped), measured when a refresh
; redraws them (their dirty bit set just before it); an entry leaves the list once measured. Entries: row, map
; column, redrawn flag. Full: the oldest is dropped (counted in v_lost; never in the recordings).
watch_add:                              ; B row, C map column
        ld hl,v_watch
        ld a,(v_nwatch)
        or a
        jr z,wa_new
        ld d,a
wa_l:   ld a,(hl)
        cp b
        jr nz,wa_n
        inc hl
        ld a,(hl)
        dec hl
        cp c
        ret z                           ; already watched
wa_n:   inc hl
        inc hl
        inc hl
        dec d
        jr nz,wa_l
        ld a,(v_nwatch)
        cp NWATCH
        jr c,wa_new
        push bc
        ld hl,v_watch + 3
        ld de,v_watch
        ld bc,(NWATCH - 1) * 3
        ldir
        pop bc
        ld a,NWATCH - 1
        ld (v_nwatch),a
        ld hl,v_lost
        inc (hl)
wa_new: ld a,(v_nwatch)
        ld e,a
        add a,a
        add a,e
        ld e,a
        ld d,0
        ld hl,v_watch
        add hl,de
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),0
        ld hl,v_nwatch
        inc (hl)
        ret

; watch_pre: before the refresh (v_nwatch > 0): each watched cell's flag = its dirty bit (DIRTY: 4 bytes a screen
; row, bit 0 = the first of 8 columns). All registers but AF kept; the caller's speed kept.
watch_pre:
        push bc
        push de
        push hl
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
        ld hl,v_watch
        ld a,(v_nwatch)
        ld b,a
wp_l:   push bc
        ld d,(hl)                       ; row
        inc hl
        ld a,(LEFTCOL)
        ld e,a
        ld a,(hl)                       ; map column
        inc hl
        sub e
        jr c,wp_n
        cp 32
        jr nc,wp_n
        ld c,a                          ; screen column
        push hl
        ld a,d
        add a,a
        add a,a
        ld e,a
        ld a,c
        rrca
        rrca
        rrca
        and 3
        add a,e
        ld e,a
        ld d,0
        ld hl,DIRTY
        add hl,de
        ld a,c
        and 7
        ld b,a
        ld a,(hl)
        inc b
wp_b:   dec b
        jr z,wp_t
        rrca
        jr wp_b
wp_t:   pop hl
        and 1
        ld (hl),a                       ; the flag
wp_n:   inc hl
        pop bc
        djnz wp_l
        pop af
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        ret

; watch_post: at the refresh's commit: the flagged cells measured and dropped from the list, cells off the view dropped
watch_post:
        ld a,(v_nwatch)
        or a
        ret z
        ld b,a
        ld c,0                          ; entries kept
        ld hl,v_watch
        ld de,v_watch
wl_l:   push bc
        ld a,(hl)
        ld (v_wr),a
        inc hl
        ld a,(hl)
        ld (v_wc),a
        inc hl
        ld a,(LEFTCOL)
        ld c,a
        ld a,(v_wc)
        sub c
        jr c,wl_drop                    ; off the view: dropped (a column scrolling in is measured whole)
        cp 32
        jr nc,wl_drop
        ld c,a
        ld a,(hl)
        or a
        jr z,wl_keep
        push hl
        push de
        ld a,(v_wr)
        ld b,a
        call update_cell
        pop de
        pop hl
wl_drop:
        inc hl
        pop bc
        jr wl_n
wl_keep:
        inc hl
        ld a,(v_wr)
        ld (de),a
        inc de
        ld a,(v_wc)
        ld (de),a
        inc de
        xor a
        ld (de),a
        inc de
        pop bc
        inc c
wl_n:   djnz wl_l
        ld a,c
        ld (v_nwatch),a
        ret

; ---- attr_shift: v_attr after a scroll step (v_shift 1: the view moved right, each row's copy one column left; 2:
; one column right); the new column's entries come from l2_column
attr_shift:
        ld hl,v_attr
        ld b,ROWS
as_row: push bc
        push hl
        ld a,(v_shift)
        cp 1
        jr nz,as_l
        ld d,h
        ld e,l
        inc hl
        ld bc,31
        ldir
        jr as_n
as_l:   ld de,31
        add hl,de
        ld d,h
        ld e,l
        dec hl
        ld bc,31
        lddr
as_n:   pop hl
        ld de,32
        add hl,de
        pop bc
        djnz as_row
        ret

; ---- attr_scan: after a writer that may change attributes anywhere: every cell whose attribute differs from v_attr
attr_scan:
        ld a,(v_scen)
        or a
        ret z
        ld a,(v_cut)
        cp 32
        ret nc
        ld hl,0x5800
        ld de,v_attr
        ld bc,ROWS * 32
at_l:   ld a,(de)
        cp (hl)
        jr nz,at_ch
at_n:   inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,at_l
        ret
at_ch:  push hl
        push de
        push bc
        call update_at
        pop bc
        pop de
        pop hl
        jr at_n

; ---- update_at: the cell of attribute address HL (anything but the play area's attributes is left alone)
update_at:
        ld a,(v_scen)
        or a
        ret z
        ld a,(v_cut)
        cp 32
        ret nc
        ld a,h
        sub 0x58
        ret c
        cp 3
        ret nc
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        and 31
        ld c,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or b
        ld b,a                          ; B = row
        cp ROWS
        ret nc
        jp update_cell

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

; HL = map cell index of screen cell (B row, C column) = B * MAPW + LEFTCOL + C; BC kept
cell_index:
        push bc
        ld a,(LEFTCOL)
        add a,c
        ld e,a
        ld d,0
        ld a,b
        ld b,8                          ; HL = row * MAPW (MAPW < 256): shift-and-add over the row's bits
        ld hl,0
ci_l:   add hl,hl
        rlca
        jr nc,ci_n
        push de
        ld de,MAPW
        add hl,de
        pop de
ci_n:   djnz ci_l
        add hl,de
        pop bc
        ret

; HL = cell index -> DE = byte (index / 8), A = the bit's mask (0x80 >> (index AND 7)); BC kept
bit_of: push bc
        ld a,l
        and 7
        ld b,a
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ex de,hl
        ld a,0x80
        inc b
bo_l:   dec b
        jr z,bo_x
        rrca
        jr bo_l
bo_x:   pop bc
        ret

; ---- l2_column: A = map column (on screen): the painting's column into the ring, then its cells measured
l2_column:
        ld (v_mc),a
        call src_page                   ; slot 4 = the column's store page, HL = its first byte
        ld a,(v_mc)
neg_ring: and 31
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
        ld c,8                          ; 8 LDIs: C 8 -> 0, B (the line) kept; E never carries (x <= 255)
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ld a,e
        sub 8
        ld e,a
        inc b
        ld a,b
        cp ROWS * 8
        jr nz,lc_y
        call slots_back
        ld b,0                          ; its cells: the painting now, so measured with the overlay bit clear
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
        ld l,a                          ; the cell's tile in the game's map (row ROW0 + row): a bubble's own tiles
        ld a,(v_row)                    ; are shown as the game draws them, whatever the attribute under them
        add a,ROW0
        ld h,a
        ld a,(hl)
        ld (v_tile),a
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
        ld de,v_attr - 0x5800           ; the attribute as measured
        add hl,de
        ld (hl),a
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
uc_m:   ld b,a
        ld a,(v_tile)
        cp OWNTILE
        ld a,b
        jr c,uc_m2
        ld a,2                          ; a speech bubble's tile (or its lip): see-through
uc_m2:  ld (v_mode),a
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
neg_see: jp z,uc_clear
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
uc_p:   push bc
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
        ld a,(v_cell + 8)               ; same attribute: the differing pixels in ink or paper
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
        call cell_dst
        ld hl,v_cell
        ld a,8
        ld (v_n),a
uc_ol:  push hl
        ld hl,(v_ref)
        ld a,(hl)
        inc hl
        ld (v_ref),hl
        pop hl
        xor (hl)
        ld c,a                          ; C = the pixels that differ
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
        jr uc_bits
uc_clear:
        call cell_dst                   ; another attribute: see-through
        ld c,8
uc_z:   ld b,8
        xor a
uc_zx:  ld (de),a
        inc e
        djnz uc_zx
        ld a,e
        sub 8
        ld e,a
        inc d
        dec c
        jr nz,uc_z
uc_bits:
        ld de,(v_byte)                  ; the overlay bit: set unless the cell shows the painting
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
        jp slots_back

; ---- layer state (the page's RAM)
NPEND   EQU 8
NWATCH  EQU 16
v_scen:  db 1                           ; 1: the painted school shown (0: the game's own, a future menu switch)
v_l2left: db 0xFF                       ; LEFTCOL the ring holds (0xFF: none yet)
v_shift: db 0                           ; the last scroll step: 1 the view moved right, 2 left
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
v_tile:  db 0
v_npend: db 0
v_lost:  db 0                           ; rectangles or watched cells that found their list full
v_nwatch: db 0
v_wr:    db 0
v_wc:    db 0
v_watch: ds NWATCH * 3
v_pend:  ds NPEND * 4                   ; (row, map column, rows, columns) waiting for the next refresh
v_attr:  ds ROWS * 32                   ; the attributes as last measured
v_ovl:   ds (ROWS * MAPW + 7) / 8       ; map cells drawn other than the painting
layer_end:

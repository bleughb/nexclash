; Hysteria Enhanced colours, the optional colour set: the owner's painting
; pixel by pixel. Assembled after hysteria_hooks.asm. The default build never
; contains this code: the Enhanced builder writes it over the per-kind cell
; paths in MMU page 45, into spare work RAM and into a code page of its own,
; and redirects five places.
;
; Each figure has one sprite palette: index 1 black, the base colours at the
; same indices in every palette (a figure of only those has group bit 0 set:
; any palette shows it), then its own. Its strips hold painted pixels, and the
; piece table gives each 8x8 piece's pixel address (bit 0 set: every covered
; pixel transparent). An owned pixel takes the colour of the newest figure that
; covers it. Only the hit shimmer can leave a pixel the native screen sets
; where the figure has none; that pixel is black. A tile whose owners use
; several palettes gets one sprite for each palette.
E_PALETTES EQU $ca00            ; 16 RRRGGGBB entries per palette offset (builder)
e_nlayers EQU $cb00
e_li    EQU $cb01
e_filter EQU $cb02              ; the palette (offset << 4) this layer draws
e_first EQU $cb03               ; nonzero in a tile's first layer
e_done  EQU $cb04               ; a slot was described for this tile
e_screen EQU $cb06
e_mask  EQU $cb08               ; the current cell's mask address
e_shimmer_page EQU $cb0a        ; the hit shimmer's strip page (builder)
e_layer EQU $cb10               ; the tile's palettes, newest figure first
e_sm_mask EQU $cb20
e_sm_raw EQU $cb22
e_sm_piece EQU $cb24
e_pptr  EQU $cb26               ; e_cover: the cell's piece address
e_raw   EQU $cb28
e_newest EQU $cb2a
e_any   EQU $cb2b
e_cellbit EQU $cb2c             ; this cell's bit (1, 2, 4, 8)
e_later EQU $cb2d               ; cells with figures of another palette
e_cellrec EQU $cb2e             ; this cell's owner record
e_firstcov EQU $cb30
; Owner records in the cell code page: per cell the count, a flag and the
; owned rows no listed figure covers, then up to five owners (strip window or
; for a whole owner its piece address, page, group, whole flag, rows).
E_OWN   EQU $3800
E_CELL  EQU 76
E_OWNER EQU 13
E_FIRST EQU 10
E_MAXOWN EQU 5
E_NIBBLES EQU $cc               ; $cc00-$cfff: byte j of an 8-pixel 4-bit mask (builder)
e_hb    EQU $d300               ; running list hash bytes 2 and 3 (byte 1 is k_sig)
e_hc    EQU $d200
SHIMMER_KEY EQU $a5             ; the hit shimmer's record: first source byte XOR this
E_CODE_PAGE EQU 199             ; the cell code, mapped at $2000 by e_compose

        ORG kind_cell
e_code_start:
; A = tile -> A nonzero if a sprite shows it (as make_tile).
e_make_tile:
        ld (tile),a
        ld l,a
        ld h,0
        add hl,hl
        ld de,addresses
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld (e_screen),hl
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        ld a,(de)
        or a
        jr z,.changed
        call e_same_tile
        or a
        jr z,.changed
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        ld a,(de)
        dec a
        ld (group),a
        ld d,high cached_ids
        ld a,(de)
        ld (pattern_id),a
        jp e_describe
.changed:
        ld hl,(e_screen)
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        xor a
        ld (de),a
        ld (group),a
        call e_inspect
        or a
        ret z
        dec a
        jp nz,e_compose
        call e_alloc
        ret z
        call e_cache
        jp e_describe

; HL = the tile's screen address. A = 1 if its kept pattern still shows it: the
; same attributes, ownership, owned ink and figure list (same_tile, with the
; list hash for every colour).
e_same_tile:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,h
        add a,$40
        ld d,a
        ld e,l
        ld c,0
        DUP 4, cell
        ld a,(de)
        cp (hl)
        jp nz,.changed
        or c
        ld c,a
        IF cell == 1
        ld a,31
        add a,l
        ld l,a
        ld e,a
        ELSE
        inc l
        inc e
        ENDIF
        EDUP
        pop hl
        push hl
        ld e,l
        ld a,h
        or $20
        ld d,a
        call compare_mask
        jr nz,.changed
        ld a,c
        and $3f
        jr z,.equal
        ld a,(tile)
        ld l,a
        ld h,high k_head
        ld a,(hl)
        or a
        jr z,.changed
        inc h                   ; k_sig: hash byte 1
        ld a,(hl)
        inc h                   ; k_cached
        cp (hl)
        jr nz,.changed
        ld h,high e_hb
        ld a,(hl)
        ld h,high k_c0
        cp (hl)
        jr nz,.changed
        ld h,high e_hc
        ld a,(hl)
        ld h,high k_c1
        cp (hl)
        jr nz,.changed
        pop hl
        push hl
        ld e,l
        ld a,h
        or $80
        ld d,a
        set 6,h
        call compare_ink
        jr nz,.changed
.equal: pop hl
        ld a,1
        ret
.changed:
        pop hl
        xor a
        ret

; The newest figure's cells (try_atlas). A = 0: nothing to show, 1: its strip
; window as it is (pattern_dma and group set), 2: compose.
e_inspect:
        xor a
        ld (nonempty),a
        ld (single_group),a
        ld (unmatched),a
        ld (strip_page),a
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
        or a
        jr z,.compose
        ld e,a
        ld d,high e_group
        ld a,(de)
        ld (k_cand),a
        ld d,high e_page
        ld a,(de)
        ld (strip_page),a
        nextreg $55,a
        ld d,high e_high
        ld a,(de)
        ld b,a
        ld d,high e_low
        ld a,(de)
        ld e,a
        ld d,b
        ld (strip_start),de
        ld iy,cell_info
        push hl
        call inspect_band
        call lower_cell
        call inspect_band
        pop hl
        ld a,(unmatched)
        or a
        jr nz,.compose
        ; No sprite when every covered pixel is painted transparent.
        ld hl,cell_info
        ld b,4
.cell:  ld a,(hl)
        cp 2
        jr c,.next
        inc hl
        bit 0,(hl)
        dec hl
        jr z,.whole
.next:  inc hl
        inc hl
        inc hl
        djnz .cell
        xor a
        ret
.whole: ld a,(single_group)
        and $f0                 ; bit 0: a figure any palette shows
        ld (group),a
        ld hl,(strip_start)
        add hl,hl
        ld a,h
        add a,$70
        ld h,a
        ld (pattern_dma+3),hl
        ld a,1
        ret
.compose:
        ld a,2
        ret

; One sprite for each palette in the tile.
e_compose:
        nextreg $51,E_CODE_PAGE         ; the cell code, at $2000 until the tile is done
        call e_layers
        xor a
        ld (e_li),a
        ld (e_done),a
        ld (e_later),a
        inc a
        ld (e_first),a
.layer: ld a,(e_li)
        add a,low e_layer
        ld l,a
        ld h,high e_layer
        ld a,(hl)
        ld (e_filter),a
        ld (group),a
        xor a
        ld (nonempty),a
        call e_clear
        ld a,1
        ld (e_cellbit),a
        ld de,pattern
        ld (pattern_dma+3),de
        ld hl,(e_screen)
        ld iy,cell_info
        ld ix,pattern
        call e_band
        call lower_cell
        ld ix,pattern+64
        call e_band
        ld a,(nonempty)
        or a
        jr z,.skip
        call e_alloc
        jr z,.skip
        ld a,(e_nlayers)
        dec a
        call z,e_cache          ; one palette: reuse it while the tile is unchanged
        call e_describe
        ld (e_done),a
.skip:  xor a
        ld (e_first),a
        ld a,(e_li)
        inc a
        ld (e_li),a
        ld hl,e_nlayers
        cp (hl)
        jr c,.layer
        nextreg $51,43                  ; the previous wait's mask, as prepare_frame had it
        ld a,(e_done)
        ret

; The distinct palettes of the tile's figures, newest first. A figure any
; palette shows (group bit 0) adds none; palette 0 (its index 1 is black)
; when no figure is listed.
e_layers:
        xor a
        ld (e_nlayers),a
        ld (e_any),a
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
.entry: or a
        jr z,.done
        ld l,a
        ld h,high e_group
        ld a,(hl)
        and $f0
        ld (e_any),a
        ld c,(hl)
        bit 0,c
        jr nz,.known2
        push hl
        ld hl,e_layer
        ld a,(e_nlayers)
        or a
        jr z,.add
        ld b,a
.find:  ld a,(hl)
        cp c
        jr z,.known
        inc l
        djnz .find
.add:   ld a,(e_nlayers)
        cp 8
        jr nc,.known
        ld (hl),c
        inc a
        ld (e_nlayers),a
.known: pop hl
.known2:ld h,high e_next
        ld a,(hl)
        jr .entry
.done:  ld a,(e_nlayers)
        or a
        ret nz
        ld a,(e_any)
        ld (e_layer),a
        ld a,1
        ld (e_nlayers),a
        ret

; Take a free pattern and copy (pattern_dma+3) into it. Z if none is free.
e_alloc:
        ld a,(free_count)
        or a
        ret z
        dec a
        ld (free_count),a
        ld l,a
        ld h,high free_ids
        ld a,(hl)
        ld (pattern_id),a
        rrca
        ld bc,$303b
        out (c),a
        ld hl,pattern_dma
        ld bc,(pattern_dma_end-pattern_dma)*256+$6b
        otir
        or 1
        ret

; Keep this pattern for the tile, with its figure list hash.
e_cache:
        ld a,(tile)
        ld l,a
        ld h,high cached_ids
        ld a,(pattern_id)
        ld (hl),a
        ld h,high cached_groups
        ld a,(group)
        inc a
        ld (hl),a
        ld h,high k_sig
        ld a,(hl)
        inc h
        ld (hl),a
        ld h,high e_hb
        ld a,(hl)
        ld h,high k_c0
        ld (hl),a
        ld h,high e_hc
        ld a,(hl)
        ld h,high k_c1
        ld (hl),a
        ret

; The slot for pattern_id in palette group (make_tile.describe).
e_describe:
        ld a,(pattern_id)
        ld l,a
        ld h,high used_patterns
        ld (hl),1
        ld a,(slots)
        cp 64
        ret nc
        ld a,(slots)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,attributes
        add hl,de
        ld a,(tile)
        and 15
        swapnib
        add a,32
        ld (hl),a
        inc hl
        ld d,0
        rl d
        ld a,(tile)
        and $f0
        add a,32
        ld (hl),a
        inc hl
        ld a,(group)
        or d
        ld (hl),a
        inc hl
        ld a,(pattern_id)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(pattern_id)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        ld a,(slots)
        inc a
        ld (slots),a
        ld a,1
        ret

; push_candidate, also keeping a 24-bit hash of the tile's figure list in
; k_sig, e_hb and e_hc. C = tile, DE = strip window, (IX+2) = strip page.
; Keeps BC, DE and IX.
e_push:
        ld hl,k_top
        ld a,(hl)
        inc a
        ret z
        ld (hl),a
        push bc
        ld b,a                  ; B = the new entry
        ld l,c
        ld h,high k_head
        ld a,(hl)
        or a
        jr nz,.hash
        ld h,high e_hb          ; the tile's first entry: a new hash
        ld (hl),a
        ld h,high e_hc
        ld (hl),a
.hash:  ld h,high k_sig
        ld a,(hl)
        rlca
        xor e
        add a,(ix+2)
        ld (hl),a
        ld h,high e_hb
        ld a,(hl)
        rlca
        xor d
        ld (hl),a
        ld a,(k_fig)
        add a,(hl)
        ld (hl),a
        ld h,high e_hc
        ld a,(hl)
        rrca
        add a,e
        add a,d
        xor (ix+2)
        ld (hl),a
        ld l,b
        ld h,high e_low
        ld (hl),e
        inc h
        ld (hl),d
        inc h
        ld a,(ix+2)
        ld (hl),a
        inc h
        ld a,(k_fig)
        ld (hl),a
        ld l,c                  ; first in the tile's list
        ld h,high k_head
        ld a,(hl)
        ld (hl),b
        ld l,b
        ld h,high e_next
        ld (hl),a
        or a
        jr nz,.done
        ld hl,k_ntouch          ; remember to clear the tile's list
        ld l,(hl)
        ld h,high k_touched
        ld (hl),c
        ld hl,k_ntouch
        inc (hl)
.done:  pop bc
        ret
e_code_end:
        ASSERT e_code_end <= $e000
        ASSERT e_code_start >= kinds_clear

; Spare work RAM in MMU page 30, mapped by every hook.
        ORG work_end
e_work_start:
; activate_tracking: load the painted palettes, offsets 1-15. With the game's
; COLOUR option on ZX81 every colour is bright white and black stays black.
; A = 0: the figure colours never take the 1.0 ZX81 group.
e_activate:
        ld a,($8ae0)
        ld b,a
        nextreg $56,KINDS_PAGE
        ld hl,E_PALETTES+16
        ld c,16
.offset:
        ld a,c
        inc a
        nextreg $40,a
        inc hl
        ld e,15
.entry: ld a,(hl)
        inc hl
        inc b
        dec b
        jr z,.write
        or a
        jr z,.write
        ld a,$ff
.write: nextreg $41,a
        dec e
        jr nz,.entry
        ld a,c
        add a,16
        ld c,a
        jr nz,.offset
        nextreg $56,0
        xor a
        ret
; figure_ready: the hit shimmer, drawn by the sampled effect, has its own record.
e_source_byte:
        ld a,(solid)
        cp 2
        ld a,(de)
        jr nz,.store
        xor SHIMMER_KEY
.store: ld (source_byte),a
        ret
; bolt_draw: BIT 2,(IY+14) on the game's byte. The hook runs with MMU page 30
; at $6000, where the recording start keeps that byte ($7D76): read it from
; bank 5 through MMU 5. Keeps every register but F.
e_bolt_bit:
        push hl
        push de
        push bc
        push af
        push iy
        pop hl
        ld de,14
        add hl,de
        ld a,h
        and $e0
        cp $60
        jr nz,.direct
        ld a,h                  ; $6000-$7FFF read at $A000-$BFFF
        add a,$40
        ld h,a
        ld bc,$243b
        ld a,$55
        out (c),a
        inc b
        in d,(c)
        nextreg $55,11
        ld e,(hl)
        ld a,d
        nextreg $55,a
        jr .test
.direct:ld e,(hl)
.test:  pop af
        bit 2,e
        pop bc
        pop de
        pop hl
        ret
e_work_end:
        ASSERT e_work_end <= $8000

; The cell code: MMU page E_CODE_PAGE, mapped at $2000 while e_compose runs.
        ORG $2000
e_code2_start:
e_band: call e_cell
        inc l
        ld de,4
        add ix,de
        call e_cell
        dec l
        ret

; HL = mask address of the cell's first row, IX = its place in the pattern,
; IY = its cell_info entry (advanced by three). The layer's pattern starts clear.
e_cell:
        ld a,(strip_page)
        or a
        jp z,.miss
        ld a,(iy+0)
        or a
        jp z,.miss
        cp 1
        jp z,.empty
        cp $d0
        jp z,.black
        bit 0,a
        jr nz,.any
        ld b,a
        ld a,(e_filter)
        cp b
        jp nz,.empty            ; the newest figure's cell, in another layer
        jr .own
.any:   ld a,(e_first)          ; any palette shows it: the first layer
        or a
        jp z,.empty
.own:
        bit 0,(iy+1)
        jp nz,.empty            ; every covered pixel transparent
        ld a,(strip_page)
        nextreg $55,a
        push iy
        inc iy
        call e_paint_whole
        pop iy
        jr .next
.black: ld a,(e_first)
        or a
        jr z,.empty
        call expand_cell        ; black on black stays black
        jr .next
.miss:  call e_kind_cell
.empty:
.next:  inc iy
        inc iy
        inc iy
        ld a,(e_cellbit)
        add a,a
        ld (e_cellbit),a
        ret

; Clear the 128-byte pattern. With interrupts off, two bytes a PUSH.
e_clear:
        ld a,i
        jp pe,.bytes
        ld a,i                  ; off, or an interrupt was accepted at the end of the first read (card patch.iff-safe-read)
        jp pe,.bytes
        ld (.done+1),sp
        ld sp,pattern+128
        ld hl,0
        DUP 64
        push hl
        EDUP
.done:  ld sp,0
        ret
.bytes: ld hl,pattern
        xor a
.byte:  ld (hl),a
        inc l
        jp p,.byte              ; $1a00-$1a7f
        ret

; A cell the newest figure does not explain. Each owned bit takes the newest
; listed figure that covers it; this layer paints the figures of its palette.
; HL = mask address of the cell's first row, IX = its place in the pattern.
; Keeps HL, IX and IY.
e_kind_cell:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,(hl)
        pop hl
        and 63
        jr nz,.colour
        ld a,(e_first)
        or a
        jp nz,expand_cell       ; black on black stays black
        ret
.colour:
        ld a,(e_first)
        or a
        jr nz,.cell
        ld a,(e_later)          ; a later layer: only cells where the first
        ld e,a                  ; layer met a figure of another palette
        ld a,(e_cellbit)
        and e
        ret z
.cell:  push hl
        push iy
        ld (e_mask),hl
        ld a,(e_nlayers)
        dec a
        jr nz,.layers
        call e_direct
        jr .done
.layers:ld a,iyl                ; this cell's owner record
        sub low cell_info
        ld e,a
        ld d,E_CELL / 3
        mul d,e
        ld hl,E_OWN
        add hl,de
        ld (e_cellrec),hl
        ld hl,(e_mask)
        ld a,(e_first)
        or a
        call nz,e_owners
        ld iy,(e_cellrec)
        ld b,(iy+0)
        ld de,E_FIRST
        add iy,de
        inc b
        jr .next
.owner: push bc
        ld a,(iy+3)
        bit 0,a
        jr z,.pal
        ld a,(e_first)          ; any palette shows it: the first layer
        or a
        jr z,.skip
        ld a,(e_filter)
.pal:   ld hl,e_filter
        cp (hl)
        call z,e_paint_owner
.skip:  ld de,E_OWNER
        add iy,de
        pop bc
.next:  djnz .owner
        ld a,(e_first)
        or a
        jr z,.done
        ld iy,(e_cellrec)       ; owned bits no listed figure covers: black
        ld a,(iy+1)
        or a
        jr z,.done
        inc iy
        inc iy
        call e_black
.done:  pop iy
        pop hl
        ret

; Owned rows of the cell at (e_mask) to k_rem. Z if none. Keeps HL.
e_owned:
        push hl
        ld hl,(e_mask)
        ld de,k_rem
        ld c,0
        DUP 8
        ld a,(hl)
        ld (de),a
        or c
        ld c,a
        inc e
        inc h
        EDUP
        ld a,(e_mask)
        and 1
        add a,a
        bit 5,l
        jr z,.upper
        add a,32
.upper: ld (k_offset),a
        pop hl
        ld a,c
        or a
        ret

; One palette in the tile: the newest covering figure owns the cell whole when
; it explains it exactly, else it takes and stores its painted pixels on the
; owned bits it covers; older covering figures add theirs.
e_direct:
        call e_owned
        ret z
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
        ld (e_newest),a
        ld c,1                  ; no covering figure yet
.scan:  or a
        jp z,.strays
        ld (k_entry),a
        push bc
        call e_cover
        pop bc
        jp z,.skip
        ld a,(k_entry)
        ld e,a
        ld d,high e_page
        ld a,(de)
        ld hl,e_shimmer_page
        cp (hl)
        jr z,.shimmer
        dec c
        jr nz,.later
        ld a,(k_entry)          ; was it the newest figure? Its exact test
        ld hl,e_newest          ; has already failed.
        cp (hl)
        jr z,.first
        ld hl,(e_mask)
        ld de,(k_ptr)
        push bc
        call e_exact
        pop bc
        jr nz,.first
        ld iy,e_pptr
        jp e_paint_whole
.first: push bc
        call e_fused
        jr .painted
.later: push bc
        ld de,k_sel
        call e_take
        jr z,.next
        ld de,(k_ptr)
        ld (e_raw),de
        ld iy,k_sel
        call e_paint_rows
        jr .painted
.shimmer:
        dec c                   ; the cell starts clear: adding is storing
        push bc
        ld de,k_sel
        call e_take
        jr z,.next
        ld de,(k_ptr)
        ld (e_raw),de
        ld hl,(e_mask)
        ld iy,k_sel
        call e_paint_shimmer
.painted:
        call e_rem_any
        pop bc
        ret z
        jr .skip
.next:  pop bc
.skip:  ld a,(k_entry)
        ld e,a
        ld d,high e_next
        ld a,(de)
        jp .scan
.strays:ld iy,k_rem             ; owned bits no listed figure covers: black
        jp e_black

; First layer of several: each covering figure, newest first, takes the owned
; bits it covers into its own owner rows. A cell with an owner of a palette
; drawn later is marked in e_later.
e_owners:
        ld de,(e_cellrec)
        xor a
        ld (de),a               ; no owner
        inc de
        ld (de),a               ; no stray bits
        call e_owned
        ret z
        ld a,1
        ld (e_firstcov),a
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
        ld (e_newest),a
.scan:  or a
        jr z,.left
        ld (k_entry),a
        call e_cover
        jr z,.skip
        ld a,(e_firstcov)       ; the newest covering figure: whole when it
        or a                    ; explains the cell exactly (not the tile's
        jr z,.take              ; newest: that test failed already)
        xor a
        ld (e_firstcov),a
        ld a,(k_entry)
        ld e,a
        ld d,high e_page
        ld a,(de)
        ld hl,e_shimmer_page
        cp (hl)
        jr z,.take
        ld a,(k_entry)
        ld hl,e_newest
        cp (hl)
        jr z,.take
        ld hl,(e_mask)
        ld de,(k_ptr)
        call e_exact
        jp z,e_commit_whole
.take:  ld hl,(e_cellrec)
        ld a,(hl)
        cp E_MAXOWN
        jr nc,.left             ; five owners: the rest shows black
        ld e,a
        ld d,E_OWNER
        mul d,e
        add hl,de
        ld de,E_FIRST+5
        add hl,de
        ex de,hl                ; DE = this owner's rows
        call e_take
        jr z,.skip
        call e_commit
        call e_rem_any
        ret z
.skip:  ld a,(k_entry)
        ld e,a
        ld d,high e_next
        ld a,(de)
        jr .scan
.left:  call e_rem_any
        ret z
        ld hl,(e_cellrec)
        inc hl
        ld (hl),1
        inc hl
        ex de,hl
        ld hl,k_rem
        ld bc,8
        ldir
        ret

; The cell's only owner, whole: its piece address (bit 0: all transparent).
e_commit_whole:
        ld hl,(e_cellrec)
        ld (hl),0
        ld a,1
        ld de,(e_pptr)
        jr e_commit.store

; Count k_entry as the cell's next owner: its window, page and group.
e_commit:
        xor a
        ld de,(k_ptr)
.store: push af
        push de
        ld hl,(e_cellrec)
        ld a,(hl)
        inc (hl)
        ld e,a
        ld d,E_OWNER
        mul d,e
        add hl,de
        ld de,E_FIRST
        add hl,de
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(k_entry)
        ld e,a
        ld d,high e_page
        ld a,(de)
        ld (hl),a
        inc hl
        ld d,high e_group
        ld a,(de)
        ld (hl),a
        inc hl
        pop bc
        ld (hl),b               ; whole flag
        bit 0,a
        ret nz                  ; any palette shows it: the first layer
        ld hl,e_filter
        cp (hl)
        ret z
; First layer: a figure another layer draws owns bits of this cell.
e_mark: ld a,(e_cellbit)
        ld hl,e_later
        or (hl)
        ld (hl),a
        ret

; IY = an owner record, IX = the cell: add its pixels. Keeps HL, IX and IY.
e_paint_owner:
        push hl
        push iy
        ld a,(iy+2)
        nextreg $55,a
        bit 0,(iy+4)
        jr z,.rows
        call e_paint_whole
        jr .done
.rows:  ld e,(iy+0)
        ld d,(iy+1)
        ld (e_raw),de
        ld de,5
        add iy,de
        ld hl,e_shimmer_page
        cp (hl)
        jr z,.shimmer
        call e_paint_rows
        jr .done
.shimmer:
        ld hl,(e_mask)
        call e_paint_shimmer
.done:  pop iy
        pop hl
        ret

; The first owner of a direct cell: take the k_rem bits it covers and store
; its painted pixels on them (the cell starts clear). A row it owns whole is a
; plain copy. Keeps HL and IX.
e_fused:
        push hl
        push ix
        ld hl,(k_ptr)
        push hl
        add hl,hl
        ld a,h
        add a,$70
        ld h,a                  ; HL = the owner's painted piece
        push ix
        pop de                  ; DE = the cell in the pattern
        pop ix                  ; IX = its (cover, ink) rows
        DUP 8, r
        ld a,(k_rem+r)
        and (ix+4*r)
        jp z,1F
        ld c,a
        ld a,(k_rem+r)
        xor c
        ld (k_rem+r),a
        ld a,c
        ld (nonempty),a
        cp (ix+4*r)
        jr nz,2F
        ldi
        ldi
        ldi
        ldi
        IF r < 7
        add hl,4
        ld a,e
        add a,4
        ld e,a
        jp 5F
        ELSE
        jp 4F
        ENDIF
2:      ld b,E_NIBBLES
        DUP 4, j
        ld a,(bc)
        and (hl)
        ld (de),a
        IF j < 3
        inc l
        inc e
        inc b
        ENDIF
        EDUP
        IF r < 7
        add hl,5
        ld a,e
        add a,5
        ld e,a
        jp 5F
1:      add hl,8
        ld a,e
        add a,8
        ld e,a
5:
        ELSE
1:
        ENDIF
        EDUP
4:      pop ix
        pop hl
        ret

; IY = eight rows of bits, (e_raw) = the owner's (cover, ink) rows in its
; mapped strip page, IX = the cell: add the owner's painted pixels on those
; bits. A row the owner covers whole needs no mask. Keeps HL, IX and IY.
e_paint_rows:
        push hl
        push ix
        ld hl,(e_raw)
        push hl
        add hl,hl
        ld a,h
        add a,$70
        ld d,a
        ld e,l                  ; DE = the owner's painted piece
        push ix
        pop hl                  ; HL = the cell in the pattern
        pop ix                  ; IX = the owner's rows
        DUP 8, r
        ld a,(iy+r)
        or a
        jp z,1F
        ld (nonempty),a
        cp (ix+4*r)
        jr nz,2F
        DUP 3
        ld a,(de)
        or (hl)
        ld (hl),a
        inc l
        inc e
        EDUP
        ld a,(de)
        or (hl)
        ld (hl),a
        IF r < 7
        jp 3F
        ELSE
        jp 4F
        ENDIF
2:      ld c,a
        ld b,E_NIBBLES
        DUP 4, j
        ld a,(bc)
        ex de,hl
        and (hl)
        ex de,hl
        or (hl)
        ld (hl),a
        IF j < 3
        inc l
        inc e
        inc b
        ENDIF
        EDUP
        IF r < 7
3:      ld a,l
        add a,5
        ld l,a
        add de,5
        jp 5F
1:      ld a,l
        add a,8
        ld l,a
        add de,8
5:
        ELSE
1:
        ENDIF
        EDUP
4:      pop ix
        pop hl
        ret

; A = entry: map its strip page, k_ptr = the cell's (cover, ink) rows, e_pptr
; its piece address. NZ if the figure covers a pixel of this cell.
e_cover:
        ld e,a
        ld d,high e_page
        ld a,(de)
        nextreg $55,a
        ld d,high e_low
        ld a,(de)
        ld c,a
        ld d,high e_high
        ld a,(de)
        ld b,a
        ld a,(k_offset)
        add bc,a
        ld (k_ptr),bc
        set 3,b
        ld a,(bc)
        ld (e_pptr),a
        inc bc
        ld e,a
        ld a,(bc)
        ld (e_pptr+1),a
        or e
        ret

; DE = rows: (DE) = k_rem AND cover, k_rem = k_rem AND NOT cover. NZ if any.
; Keeps HL.
e_take:
        ld bc,(k_ptr)
        push hl
        push de
        ld hl,k_rem
        DUP 8, row
        ld a,(bc)
        and (hl)
        ld (de),a
        xor (hl)
        ld (hl),a
        IF row < 7
        inc l
        inc de
        add bc,4
        ENDIF
        EDUP
        pop hl
        xor a
        DUP 8
        or (hl)
        inc hl
        EDUP
        pop hl
        or a
        ret

e_rem_any:
        push hl
        ld hl,k_rem
        xor a
        DUP 8
        or (hl)
        inc l
        EDUP
        pop hl
        or a
        ret

; The hit shimmer, rows as IY: where the native screen sets a bit
; its own ink leaves clear (the sampled screen), the pixel is black. HL = the
; cell's mask address. Keeps HL, IX and IY.
e_paint_shimmer:
        push hl
        push ix
        push iy
        ld (e_sm_mask),hl
        ld hl,(e_raw)
        ld (e_sm_raw),hl
        add hl,hl
        ld a,h
        add a,$70
        ld h,a
        ld (e_sm_piece),hl
        ld b,8
.row:   push bc
        ld a,(iy+0)
        or a
        jr z,.next
        ld e,a
        ld hl,(e_sm_raw)
        inc hl
        ld a,(hl)
        ld hl,(e_sm_mask)
        set 6,h
        xor (hl)
        and e
        ld d,a                  ; black: the screen set a bit the figure leaves clear
        xor e                   ; painted
        ld l,a
        ld h,E_NIBBLES
        ld bc,(e_sm_piece)
        DUP 4, j
        ld a,(bc)
        and (hl)
        or (ix+j)
        ld (ix+j),a
        IF j < 3
        inc h
        inc bc
        ENDIF
        EDUP
        ld a,(ix+0)
        or (ix+1)
        or (ix+2)
        or (ix+3)
        jr z,.black
        ld (nonempty),a
.black: ld a,d
        or a
        jr z,.next
        ld (nonempty),a
        call e_black_row
.next:  ld hl,(e_sm_mask)
        inc h
        ld (e_sm_mask),hl
        ld hl,(e_sm_raw)
        ld bc,4
        add hl,bc
        ld (e_sm_raw),hl
        ld hl,(e_sm_piece)
        ld bc,8
        add hl,bc
        ld (e_sm_piece),hl
        ld bc,8
        add ix,bc
        inc iy
        pop bc
        dec b
        jp nz,.row
        pop iy
        pop ix
        pop hl
        ret

; D = bits of the IX row to show black (index 1). Uses HL.
e_black_row:
        ld l,d
        ld h,E_NIBBLES
        DUP 4, j
        ld a,(hl)
        and $11
        or (ix+j)
        ld (ix+j),a
        IF j < 3
        inc h
        ENDIF
        EDUP
        ret

; IY = eight rows of bits: black. Keeps HL and IX.
e_black:
        push hl
        push ix
        ld b,8
.row:   ld a,(iy+0)
        or a
        jr z,.next
        ld d,a
        ld (nonempty),a
        call e_black_row
.next:  inc iy
        ld de,8
        add ix,de
        djnz .row
        pop ix
        pop hl
        ret

; DE = the cell's (cover, ink) rows, HL = its mask address. Z if the figure
; explains the cell: ownership is its cover and the owned screen bits its ink.
e_exact:
        push hl
        DUP 8, r
        ld a,(de)
        cp (hl)
        jp nz,.no
        inc de
        ld a,(de)
        ld c,a
        set 6,h
        ld a,(hl)
        res 6,h
        and (hl)
        cp c
        jp nz,.no
        IF r < 7
        inc de
        inc de
        inc de
        inc h
        ENDIF
        EDUP
        pop hl
        xor a
        ret
.no:    pop hl
        ld a,1
        or a
        ret

; IY = a whole owner (its piece address, bit 0: all transparent), its strip
; page mapped, IX = the cell: copy the painted piece. Keeps HL, IX, IY.
e_paint_whole:
        bit 0,(iy+0)
        ret nz
        push hl
        ld l,(iy+0)
        ld h,(iy+1)
        push ix
        pop de
        DUP 8, r
        ldi
        ldi
        ldi
        ldi
        IF r < 7
        add hl,4
        add de,4
        ENDIF
        EDUP
        ld a,1
        ld (nonempty),a
        pop hl
        ret
e_code2_end:
        ASSERT e_code2_end <= $4000
        ASSERT e_code2_end <= E_OWN
        ASSERT E_FIRST + E_MAXOWN * E_OWNER <= E_CELL

; The five redirected instructions: address, length, new bytes.
        ASSERT {b prepare_frame+25} == $cd && {prepare_frame+26} == make_tile
        ASSERT {b activate_tracking+28} == $3a && {activate_tracking+29} == $8ae0
        ASSERT {b figure_ready+4} == $1a && {b figure_ready+5} == $32 && {figure_ready+6} == source_byte
        ASSERT {b figure_ready.row+5} == $cd && {figure_ready.row+6} == push_candidate
        ASSERT {bolt_draw.descriptor-8} == $cbfd && {bolt_draw.descriptor-6} == $560e
        ORG $3000
epatch:
        dw prepare_frame+25
        db 3
        call e_make_tile
        dw activate_tracking+28
        db 3
        call e_activate
        dw figure_ready+4
        db 4
        call e_source_byte
        nop
        dw figure_ready.row+5
        db 3
        call e_push
        dw bolt_draw.descriptor-8
        db 4
        call e_bolt_bit
        nop
epatch_end:

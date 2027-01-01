; Rastan painted (included by rastan_hooks.asm): the scenery and the figures from the picture pack beside the patch, and the pack's reader.
;
; The view of 32 by 16 cells on Layer 2, 256 by 192 with 256 colours, its window cut to the view: two pictures, one drawn while the other is on
; show. A cell is a painted block of 8 by 8 dots by its place in the level, or the backdrop, a picture 512 dots wide that moves one dot a cell,
; as the game's own does; a block with see-through dots (number 0) has the backdrop behind it. What the game puts in by itself, stones and the
; ropes, comes from its own list and records. Nothing of the game's is changed: it still draws its screen, below Layer 2.
;
; A part's data in 8K pages, numbered from 0 (nexclash/rastan_scene.py makes them):
;   0       palettes, the variables below (sc_vars), the table of painted figures
;   1       the map: a word for every 4 by 4 cells, the address of its cells as they are at slots 3 to 5
;   2 to 4  4 by 4 words each, row by row: low the block in its page, high the page + 1, bit 7 it has see-through dots; 0 the backdrop alone
;   then    the figures' patterns, the backdrop's rows, the blocks (64 bytes, column by column; with see-through dots row by row)
W2      EQU HW_SCREEN                           ; slots 2 to 5: the game's own pages 10, 11, 4, 5 come back after each use
W3      EQU W2 + 0x2000
W4      EQU W3 + 0x2000
W5      EQU W4 + 0x2000
READER  EQU 26                                  ; the reader's page, the lower one of bank 13
L2BANK  EQU 43                                  ; Layer 2: five banks, to 47, whose copy of the ROM is only read at the start (rastan_panel.asm says why five);
                                                ; the reader's buffer while nothing is shown. Bank 42 is left for the menu in play
POOL_A  EQU 16                                  ; where a part's pages are on a 1 MB Next: 16 to 23, 27 to 31, 56 to 83: 41
POOL_AN EQU 8
POOL_B  EQU 27
POOL_BN EQU 5
POOL_C  EQU 56                                  ; the blocks come last: they must follow each other
POOL_CN EQU 28
POOL_2M EQU 96                                  ; and on a 2 MB one, from here on
FIGS    EQU 0x500                               ; in page 0: how many pictures; of each its address and where its record is
STONE   EQU SITE_LOCAL_STONE_CELLS

        ORG screens_end                         ; behind the colours by part and the screens, at slot 0 in the hooks
scene_org:
; ---- a part's paintings: called when a part was loaded, its letter known. The title stays on show meanwhile. Everything but IX, IY lost
sc_load:
        xor a
        ld (sc_have),a
        ld a,(opt_scene)
        or a
        jp z,part_colours                       ; the line is off: the pack is not looked at
        ld a,(SITE_LOCAL_VAR_PART)
        sub 'A'
        ld e,a
        push de
        call pn_get
        pop de
        nextreg 0x53,READER
        push de
        call nxb_run
        pop de
        ld a,(pk_held)
        cp e
        jr nz,.no
        ld hl,pk_pages                          ; where its pages are
        ld de,sc_pages
        ld bc,96
        ldir
        ld a,1
        ld (sc_have),a
.no:    call sc_slots
        jp part_colours

; sc_slots: the game's own pages at slots 2 to 5. Nothing lost
sc_slots:
        nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,5
        ret

; sc_show: play begins: the part painted, if the pack had it. Everything but IX, IY lost
sc_show:
        ld a,(sc_have)
        or a
        ret z
        ld a,(sc_pages)
        nextreg 0x52,a
        ld c,0
        call sc_both
        ld de,sc_vars
        ld bc,sc_vars_end - sc_vars
        ldir
        nextreg 0x52,10
        ld hl,sc_pages                          ; the blocks' pages follow each other
        ld a,(sc_blocks)
        add hl,a
        ld a,(hl)
        dec a
        ld (sc_draw.first + 1),a
        call pn_put
        ld a,(pn_there)                         ; its window: the view, or all of the screen
        dec a
        ld hl,0x8F10                            ; not-address: lines 16 to 143
        jr nz,.window
        ld hl,0xBF00                            ; not-address: lines 0 to 191
.window:
        call sc_layer
        call sc_slots
        ld a,192 - 16
        ld (v_l2y),a
        ld a,1
        ld (v_paint),a
        ld (opt_colour),a
        ret

; sc_layer: Layer 2 of 256 by 192 in 256 colours, its first picture, shown from line L to H. AF lost
sc_layer:
        nextreg 0x70,0
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        ld a,l
        nextreg 0x18,a
        ld a,h
        nextreg 0x18,a
        ld a,L2BANK
        ld (v_l2),a
        ret

; sc_cut: the pattern at HL without the dots in the text's cells, for the sprite whose five bytes end at (v_attr) -> HL a copy of it. All else lost
sc_cut: push ix
        ld de,sc_cells
        push de
        ld bc,128
        ldir
        ld ix,(v_attr)
        bit 0,(ix-3)
        jr nz,.end                              ; beyond 255: left of the view or right of it
        ld a,(ix-4)
        ld (.y0 + 1),a
        ld hl,sc_cells
        ld c,0                                  ; C the row
.y:     ld a,c
.y0:    add a,0
        sub S_ROW * 8 + 48
        cp S_ROWS * 8
        jr nc,.yn
        push hl
        ld b,0                                  ; B the dot in the pattern
.x:     ld a,b
        bit 3,(ix-3)
        jr z,.to
        xor 15                                  ; turned
.to:    add a,(ix-5)
        jr c,.xn
        sub S_COL * 8 + 32
        cp S_COLS * 8
        jr nc,.xn
        ld a,0xF0                               ; the dot goes, its neighbour stays
        bit 0,b
        jr nz,.half
        ld a,0x0F
.half:  and (hl)
        ld (hl),a
.xn:    bit 0,b
        jr z,.same
        inc hl
.same:  inc b
        bit 4,b
        jr z,.x
        pop hl
.yn:    ld a,8
        add hl,a
        inc c
        bit 4,c
        jr z,.y
.end:   pop hl
        pop ix
        ret

; sc_colours: the painted part's colours again, Layer 2's and the sprites', each of red, green and blue less C, down to 0. Nothing without a painted part
sc_colours:
        ld a,(v_paint)
        or a
        ret z
        ld a,(sc_pages)
        nextreg 0x52,a
        call sc_both
        nextreg 0x52,10
        ret
; sc_both: the same with the part's page at slot 2. HL comes back behind the two palettes
sc_both:
        ld hl,W2
        ld d,0
        nextreg 0x43,0x10                       ; Layer 2's
        call sc_pal
        nextreg 0x40,0                          ; its colour 0 is the clear one, in the fade too
        nextreg 0x44,0xE3
        nextreg 0x44,1
        ld d,0
        nextreg 0x43,0x20                       ; the sprites'
        call sc_pal
        nextreg 0x43,0
        ret
; sc_pal: the colours from number D to 255 from those at HL, C off each of red, green and blue
sc_pal: ld a,d
        nextreg 0x40,a
        add hl,a
        add hl,a
        neg
        ld b,a                                  ; how many, 2 bytes each
        ld a,c
        or a
        jr nz,.l
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        ret
.l:     ld a,(hl)                               ; RRRGGGBB, then blue's last bit
        and 0xE0
        ld e,a
        ld a,c
        rrca
        rrca
        rrca
        ld d,a                                  ; the step at red's place
        ld a,e
        sub d
        jr nc,.r
        xor a
.r:     ld e,a
        ld a,c
        add a,a
        add a,a
        ld d,a                                  ; and at green's
        ld a,(hl)
        and 0x1C
        sub d
        jr nc,.g
        xor a
.g:     or e
        ld e,a
        ld a,(hl)
        inc hl
        and 3
        add a,a
        or (hl)
        inc hl
        sub c
        jr nc,.b
        xor a
.b:     srl a
        ld d,0
        rl d                                    ; blue's last bit
        or e
        nextreg 0x44,a
        ld a,d
        nextreg 0x44,a
        djnz .l
        ret

; sc_hole: the cells of GAME OVER: the painted plate in the Layer 2 on show, or clear, so that the text behind it is seen; from here on not in the painted
; figures either
sc_hole:
        ld a,(v_paint)
        or a
        ret z
        ld (sc_holes),a                         ; the panel stays as it is: the game does not draw in its own any more
        call sc_page                            ; lines 0 to 31 of the picture
        add a,S_ROW * 8 / 32
        nextreg 0x52,a
        nextreg 0x54,PN_AT + 2 * PN_PLATE
        ld hl,W4 + PN_FREE + PN_PLATE_AT
        ld de,W2 + (S_ROW * 8 & 31) * 256 + S_COL * 8
        ld a,S_ROWS * 8
.y:     push de
        ld bc,S_COLS * 8
        push af
        ld a,(pn_there)
        dec a
        jr nz,.clear
        ldir
        jr .next
.clear: ld b,c
.x:     xor a
        ld (de),a
        inc e
        djnz .x
.next:  pop af
        pop de
        inc d
        dec a
        jr nz,.y
        nextreg 0x54,4
        nextreg 0x52,10
        ret

; ---- a painted figure: g_* is its record. Back to one.own when the pack does not have its picture
sc_one: ld a,(sc_pages)
        nextreg 0x52,a
        ld de,(g_pic)
        ld hl,W2 + FIGS
        ld b,(hl)
        inc hl
.f:     ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,.n
        cp d
        jr z,.is
.n:     inc hl
        inc hl
        djnz .f
        nextreg 0x52,10
        ld a,(g_kind)                           ; no painting: in the kind's one colour, from the palette that has it
        ld hl,sc_own
        add hl,a
        ld a,(hl)
        ld (g_kind),a
        jp one.own
.is:    ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                  ; its record: palette * 16, tiles, then x, y, pattern of each
        ld a,(hl)                               ; or 1, 2 and the addresses of four: its steps, by its place or with its legs
        and 3
        jr z,.one
        ld b,a
        ld a,(g_how)
        djnz .legs
        add a,a
        add a,a
.legs:  rlca
        rlca
        rlca
        and 6
        inc a
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
.one:
        ld a,(g_how)
        and 2
        add a,a
        add a,a
        or (hl)
        ld (.look),a
        inc hl
        ld b,(hl)
        inc hl
.t:     ld a,(v_made)
        cp MAXTILE
        jp nc,.end
        push bc
        ld c,(hl)                               ; x in the picture
        inc hl
        ld a,(g_how)
        and 2
        jr z,.x
        ld a,(g_w)                              ; turned: from the other side
        add a,a
        add a,a
        add a,a
        sub 16
        sub c
        ld c,a
.x:     ld a,(g_col)                            ; signed; 0 is the view's first column
        ld e,a
        rla
        sbc a,a
        ld d,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,c                                  ; signed too: -16 and up
        ld b,0
        cp 0xF0
        jr c,.p
        dec b
.p:     add hl,bc
        ld bc,32
        add hl,bc
        ex de,hl                                ; DE = x on the sprites' screen
        ld a,(g_row)
        add a,6
        add a,a
        add a,a
        add a,a
        add a,(hl)
        inc hl
        ld c,a                                  ; C = y
        push hl
        ld hl,(v_attr)
        ld (hl),e
        inc hl
        ld (hl),c
        inc hl
        ld a,d
        and 1
.look EQU $ + 1
        or 0
        ld (hl),a
        inc hl
        ex de,hl
        ld hl,v_pat
        ld a,(hl)
        inc (hl)
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,a
        and 0x3F
        or 0xC0
        ld (de),a
        inc de
        ld a,c
        rrca
        and 0x40
        or 0x80
        ld (de),a
        inc de
        ld (v_attr),de
        ld hl,v_made
        inc (hl)
        pop hl
        ld e,(hl)                               ; the pattern: 64 a page
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld b,2
        ex de,hl
.sh:    add hl,hl                               ; H the page, L * 32 where in it
        djnz .sh
        ld a,(sc_patterns)
        add a,h
        ld de,sc_pages
        ex de,hl
        add hl,a
        ld a,(hl)
        nextreg 0x53,a
        ld d,32
        mul d,e
        ld hl,W3
        add hl,de
        ld a,(sc_holes)
        or a
        call nz,sc_cut
        ld bc,128 * 256 + 0x5B
.o:     DUP 16
        outi
        EDUP
        jp nz,.o
        pop hl
        pop bc
        dec b
        jp nz,.t
.end:   nextreg 0x52,10
        nextreg 0x53,11
        ret

; the first 8K page of the view v_l2 says
sc_page:
        ld a,(v_l2)
        add a,a
        cp 2 * L2BANK
        ret z
        add a,2                                 ; the panel's third is before it
        ret

; ---- sc_flip: the picture drawn last on show, once the beam is out of the view, lines 16 to 143: neither it nor a sprite is ever seen half changed. The wait is
; in the time the original takes to copy its screen
sc_flip:
        ld de,0                                 ; 65536 looks at the most, for a machine without the counter
.w:     dec de
        ld a,d
        or e
        jp z,pn_on
        call hlib_line
        ld a,h
        or a
        jp nz,pn_on
        ld a,l
        cp 144
        jp nc,pn_on
        cp 10                                   ; far enough above it for all of the change
        jr nc,.w
        jp pn_on

; ---- the view into the Layer 2 that is not on show
sc_draw:
        call sc_view
        ld a,(v_l2)
        xor L2BANK ^ (L2BANK + 2)               ; the other one, 2 banks on
        ld (v_l2),a
        cp L2BANK
        ld a,192 - 16                           ; the view's first line is this picture's first
        jr z,.scroll
        ld a,192 - 16 - 128                     ; behind the panel's third
.scroll:
        ld (v_l2y),a
        call sc_page
        ld (.page + 1),a
        ld hl,(sc_x)
        ld a,h
        and 1
        ld h,a
        ld (sc_bx),hl                           ; the backdrop's dot at the left
        xor a
.row:   ld (sc_r),a
        rrca
        rrca
        and 3
.page:  add a,0
        nextreg 0x52,a
        ld a,(sc_r)
        and 3
        add a,a
        add a,a
        add a,a
        or high W2
        ld (sc_dh),a
        ; the backdrop's rows of these 8 lines: 16 rows a page, two pages
        ld a,(sc_r)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(sc_by)
        add hl,de
        ld a,l
        and 15
        add a,a
        or high W4
        ld (sc_sh),a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; H = row / 16
        ld a,h
        ld hl,sc_back
        add hl,a
        ld a,(hl)
        inc hl
        ld e,(hl)
        ld hl,sc_pages
        add hl,a
        ld a,(hl)
        nextreg 0x54,a
        ld hl,sc_pages
        ld a,e
        add hl,a
        ld a,(hl)
        nextreg 0x55,a
        ; runs of cells that show some of it
        ld a,(sc_r)                             ; their words: 128 bytes a row
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,(sc_sx)
        or l
        ld l,a
        ld de,sc_cells
        add hl,de
        ld (sc_at),hl
        inc l
        ld c,0
.scan:  ld a,(hl)
        or a
        jp z,.start
        jp m,.start
.next:  inc l
        inc l
        inc c
        bit 5,c
        jr z,.scan
        jr .blocks
.start: ld e,c
.more:  inc l
        inc l
        inc c
        bit 5,c
        jr nz,.run
        ld a,(hl)
        or a
        jr z,.more
        jp m,.more
.run:   push hl
        push bc
        call sc_run
        pop bc
        pop hl
        bit 5,c
        jr z,.next
        ; the blocks
.blocks:
        ld a,(sc_dh)
        ld d,a
        ld e,0
        exx
        ld hl,(sc_at)
        ld b,32
.b:     ld e,(hl)
        inc l
        ld a,(hl)
        inc l
        or a
        jp z,.none
        ld c,a
        and 0x7F
.first: add a,0                                 ; the blocks' first 8K page, less 1
        nextreg 0x53,a
        ld d,64
        mul d,e
        ld a,d
        or high W3
        ld d,a
        push de
        bit 7,c
        exx
        pop hl
        jp nz,.see
        DUP 8
        DUP 8
        ldws
        EDUP
        add de,0xF801                           ; not-address: 8 lines up, a dot to the right
        EDUP
.done:  exx
        dec b
        jp nz,.b
        jp .rend
.none:  exx
        ld a,e
        add a,8
        ld e,a
        jp .done
.see:   xor a
        DUP 8
        DUP 8
        ldix
        EDUP
        add de,248
        EDUP
        add de,0xF808                           ; not-address: 8 lines up, a cell to the right
        jp .done
.rend:  exx
        call hlib_pace_tick
        ld a,(sc_r)
        inc a
        cp 16
        jp nz,.row
        call sc_ropes
        nextreg 0x52,10                         ; the game's own pages
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,5
        ret

; sc_run: the backdrop in the columns E to C - 1 of these 8 lines
sc_run: ld a,c
        sub e
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l                                  ; BC = dots, 8 to 256
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,(sc_bx)
        add hl,de
        res 1,h                                 ; the backdrop's dot: 512 a row
        ld a,(sc_dh)
        ld d,a                                  ; DE = where it goes
        push hl
        add hl,bc
        dec hl
        bit 1,h
        jr nz,.two
        pop hl
        jr .go
.two:   inc hl                                  ; over the end: HL - 512 dots are left for the row's start
        res 1,h
        ld a,h
        or l
        jr z,.exact
        push hl
        ld a,c
        sub l
        ld c,a
        ld a,b
        sbc a,h
        ld b,a
        pop ix
        pop hl
        push ix
        push de
        push bc
        call .go
        pop bc
        pop de
        ld a,e
        add a,c
        ld e,a
        pop bc
        ld hl,0
        jr .go
.exact: pop hl
; BC dots from HL in the row to DE, 8 lines
.go:    ld a,(sc_sh)
        or h
        ld h,a
        push hl
        ld hl,sc_ldi + 512
        or a
        sbc hl,bc
        sbc hl,bc
        push hl
        pop ix
        pop hl
        ld a,8
.l:     push hl
        push de
        call .jp
        pop de
        pop hl
        inc d
        inc h
        inc h
        dec a
        jr nz,.l
        ret
.jp:    jp (ix)
sc_ldi: DUP 256
        ldi
        EDUP
        ret

; ---- sc_view: the words of the view's cells, 128 bytes a row in sc_cells, the first row's first cell at 2 * (5B0A)
sc_view:                                        ; the game's variables first: slot 2 is the map's next
        ld hl,(SITE_LOCAL_VAR_RING)
        ld (sc_ring),hl
        ld hl,(SITE_LOCAL_VAR_VIEW_X)
        ld a,h
        ld (sc_mx),a
        ld a,l
        add a,a
        ld (sc_sx),a
        ld a,l                                  ; the view's place in cells
        ld l,h
        ld h,0
        add hl,hl
        add hl,hl
        or l
        ld l,a
        ld (sc_x),hl
        ld hl,(SITE_LOCAL_VAR_VIEW_Y)
        ld a,(sc_castle)                        ; a castle's first 16 rows of blocks are not level
        ld c,a
        ld a,h
        sub c
        ld h,a
        ld (sc_my),a
        ld a,l
        ld (sc_sy),a
        ld l,h
        ld h,0
        add hl,hl
        add hl,hl
        or l
        ld l,a
        ld (sc_by),hl
        ld a,(sc_pages + 1)
        nextreg 0x52,a
        ld a,(sc_pages + 2)
        nextreg 0x53,a
        ld a,(sc_pages + 3)
        nextreg 0x54,a
        ld a,(sc_pages + 4)
        nextreg 0x55,a
        ld de,sc_cells
        xor a
.r:     ld (sc_r),a
        ld hl,sc_sy
        add a,(hl)
        ld c,a
        and 3
        add a,a
        add a,a
        add a,a
        ld (.q + 1),a
        ld a,c
        rrca
        rrca
        and 0x3F
        ld hl,sc_my
        add a,(hl)                              ; its row in the map
        ld h,a
        ld l,0
        ld a,(sc_castle)
        or a
        jr z,.wide
        srl h                                   ; 128 bytes a row
        rr l
        jr .m
.wide:  sla h                                   ; 512
.m:     ld a,(sc_mx)
        add hl,a
        add hl,a
        ld bc,W2
        add hl,bc
        push de
        ld bc,0x09FF
.c:     ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
.q:     or 0
        ld l,a
        DUP 8
        ldi
        EDUP
        pop hl
        inc hl
        djnz .c
        pop de
        ld hl,128
        add hl,de
        ex de,hl
        ld a,(sc_r)
        inc a
        cp 16
        jr nz,.r
        ; the stones the game puts into its list by itself
        ld hl,(sc_ring)
        inc hl
        ld de,sc_cells
        ld a,(sc_sx)
        ld e,a
        ld c,16
.sr:    ld b,32
        push de
.sc:    ld a,(hl)
        cp high STONE
        jr z,.hit
.sn:    inc e
        inc e
        inc hl
        inc hl
        res 2,h                                 ; the list is a ring of 1K
        djnz .sc
        pop de
        ld a,e
        add a,128
        ld e,a
        jr nc,.sd
        inc d
.sd:    dec c
        jr nz,.sr
        ret
.hit:   dec hl
        ld a,(hl)
        inc hl
        sub low STONE
        cp 16 * 9
        jr nc,.sn
        push de
        ld d,a
        ld e,57
        mul d,e
        ld a,d
        and 0x1E                                ; a word for each of the 16
        ex (sp),hl
        push hl
        ld hl,sc_stones
        add hl,a
        ld a,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ld (hl),a
        inc l
        ld (hl),d
        dec l
        ex (sp),hl
        pop de
        jr .sn

; ---- the ropes that swing: 12 pieces of 4 by 4 dots each, where the game has put them
sc_ropes:
        push iy
        ld iy,SITE_LOCAL_ROPE_RECORDS
        ld c,3
.r:     bit 0,(iy-6)
        jr z,.no
        push iy
        ld b,12
.p:     bit 0,(iy+0)
        call nz,.piece
        ld de,9
        add iy,de
        djnz .p
        pop iy
.no:    ld de,0x72
        add iy,de
        dec c
        jr nz,.r
        pop iy
        ret
.piece: push bc
        ld a,(iy+2)                             ; its cell's row in the view
        ld c,a
        rrca
        rrca
        and 3
        ld hl,sc_draw.page + 1
        add a,(hl)
        nextreg 0x52,a
        ld a,c
        and 3
        add a,a
        bit 0,(iy+4)
        jr z,.h
        inc a
.h:     add a,a
        add a,a
        or high W2
        ld d,a
        ld a,(iy+1)
        add a,a
        bit 0,(iy+3)
        jr z,.w
        inc a
.w:     add a,a
        add a,a
        ld e,a
        ld hl,sc_rope
        ld a,4
.l:     ldi
        ldi
        ldi
        ldi
        add de,252
        dec a
        jr nz,.l
        pop bc
        ret

; ---- variables
sc_holes:  db 0                                 ; 1: GAME OVER: its cells stay clear
sc_have:   db 0                                 ; 1: the part in memory has its paintings, at sc_pages
pm_was:    db 0                                 ; the menu's three colours as they are shown
sc_r:      db 0
sc_dh:     db 0
sc_sh:     db 0
sc_sy:     db 0
sc_my:     db 0
sc_sx:     db 0
sc_mx:     db 0
sc_ring:   dw 0
sc_x:      dw 0                                 ; the view's place in cells
sc_by:     dw 0
sc_bx:     dw 0
sc_at:     dw 0
sc_vars:                                        ; from the part's page 0, behind the palettes
sc_castle: db 0                                 ; 0 a field, 16 a castle
sc_patterns: db 0                               ; the first page of the figures' patterns
sc_blocks: db 0                                 ; and of the blocks
           db 0
sc_back:   ds 24                                ; the backdrop: a page for every 16 rows
sc_stones: ds 32                                ; the 16 cells of a stone, words as in the map
sc_rope:   ds 16                                ; a piece of rope, 4 by 4 dots
sc_own:    ds 16                                ; a kind -> the palette that has its one colour, for a picture without a painting
sc_vars_end:
sc_pages:  ds 96                                ; the part's pages -> 8K pages
        INCLUDE "rastan_panel.asm"
        INCLUDE "rastan_pages.asm"
scene_end:
           ASSERT scene_end <= sc_cells
sc_cells   EQU 0x1800                           ; not-address: its place in the hooks' page: 16 rows of 64 words

; ---- the pack's reader, in a page of its own at slot 3
        ORG W3
reader_org:
NXB_MAXE  EQU 248
NXB_BUF   EQU 2 * L2BANK + 6                      ; behind a page's picture, which may be on show: 32K to page 95, no entry is longer
NXB_STACK EQU W3 + 0x2000
        INCLUDE "lib/nxb_reader.asm"
RS_HEAD   EQU 16

; An entry (codec nxc.rastan-pages-zx0@1): how many pages (1 to 6), how many entries the part has, its first page, 0, six u16 lengths (0 behind the
; last), then a ZX0 stream a page; each ends within the buffer page behind the one it starts in. Kind 0 for a 1 MB Next, 2 for a 2 MB one; number
; 16 * part + 0, 1, 2 ...
pk_held:  db 255                                ; the part the pages hold; 255 none
pk_kind:  db 255                                ; 0 or 2; 255: not looked at yet
pk_use:   db 0
pk_want:  db 0
pk_k:     db 0
pk_n:     db 0
pk_page:  db 0
pk_at:    dw 0
pk_lens:  ds 12
pk_pages: ds 96
          db 2 * L2BANK, 2 * L2BANK + 1, 2 * L2BANK + 2, 2 * L2BANK + 3, 2 * L2BANK + 4, 2 * L2BANK + 5  ; 96 to 101: Layer 2's first picture
pg_held:  db 255                                ; the page that was read last; 255: it was not

; nxb_job: E = the part: its pages from the pack, unless they are there; pk_held says what is there. Or E = 128 + 0, 1, 2: a page outside play: its picture into
; Layer 2, its 256 colours stay at NXB_BUF, RS_HEAD; pg_held says if it is there
nxb_job:
        bit 7,e
        jr nz,.page
        ld a,(pk_held)
        cp e
        ret z
        ld a,e
        ld (pk_want),a
        call nxb_avail
        ret c
        ld a,255
        ld (pk_held),a
        call .where
        ld a,(pk_kind)
.kind:  ld (pk_use),a
        xor a
.e:     ld (pk_k),a
        ld a,(pk_want)
        swapnib
        ld hl,pk_k
        or (hl)
        ld c,a
        ld b,0
        ld a,(pk_use)
        ld l,a
        ld h,0
        call nxb_find
        jr nc,.have
        ld hl,pk_k                              ; a pack without the finer set: the other one
        ld a,(pk_use)
        or a
        scf
        ret z
        ld a,(hl)
        or a
        scf
        ret nz
        jr .kind
.have:
        ld hl,RS_HEAD
        call rs_get
        ret c
        nextreg 0x55,NXB_BUF
        ld a,(W5 + 1)
        ld b,a
        ld a,(pk_k)
        inc a
        cp b
        jr nz,.e
        ld a,(pk_want)
        ld (pk_held),a
        ret
.page:  ld a,255
        ld (pg_held),a
        call nxb_avail
        ret c
        push de
        ld a,e
        and 3
        or 16 * PG_PART
        ld c,a
        ld hl,0
        ld b,h
        call nxb_find
        ld hl,RS_HEAD + 512
        call nc,rs_get
        pop de
        ret c
        ld a,e
        ld (pg_held),a
        ret
; once: is there a second megabyte, and where the pages go
.where: ld a,(pk_kind)
        inc a
        ret nz
        nextreg 0x54,POOL_2M + 100
        ld hl,W4
        ld (hl),0x5A
        ld a,(hl)
        ld (hl),0xA5
        cp 0x5A
        ld a,(hl)
        ld de,pk_pages
        jr nz,.one
        cp 0xA5
        jr nz,.one
        ld a,2
        ld (pk_kind),a
        ld a,POOL_2M
        ld b,96
        jr .fill
.one:   xor a
        ld (pk_kind),a
        ld a,POOL_A
        ld b,POOL_AN
        call .fill
        ld a,POOL_B
        ld b,POOL_BN
        call .fill
        ld a,POOL_C
        ld b,POOL_CN
.fill:  ld (de),a
        inc de
        inc a
        djnz .fill
        ret

; the entry that was found, its streams from HL on in it: read, checked, unpacked. Carry: not, and it is marked
rs_get: ld (pk_at),hl
        ld a,(nxb_ent + 9)
        rlca
        jp c,nxb_fail                           ; over 32K
        inc hl
        inc hl
        ex de,hl
        call nxb_load
        ret c
        call rs_check
        jp nc,rs_unpack
        jp nxb_fail

; the entry in the buffer is as the codec has it: no carry
rs_check:
        nextreg 0x55,NXB_BUF
        ld hl,W5
        ld a,(hl)
        ld (pk_n),a
        dec a
        cp 6
        ccf
        ret c
        inc hl
        ld a,(hl)
        dec a
        cp 16
        ccf
        ret c
        inc hl
        ld a,(hl)
        ld (pk_page),a
        cp 97
        ccf
        ret c
        inc hl
        inc hl
        ld de,pk_lens
        ld bc,12
        ldir
        ld hl,(pk_at)
        ld ix,pk_lens
        ld a,(pk_n)
        ld b,a
.v:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        push hl
        ld a,h
        and 0x1F
        ld h,a
        add hl,de
        jr c,.no
        push bc
        ld bc,0x4001                            ; not-address: a byte more than two pages
        or a
        sbc hl,bc
        pop bc
        jr nc,.no
        pop hl
        add hl,de
        ret c
        inc ix
        inc ix
        djnz .v
        ld de,(nxb_ent + 8)
        or a
        sbc hl,de
        scf
        ret nz
        or a
        ret
.no:    pop hl
        scf
        ret

rs_unpack:
        ld ix,pk_lens
.s:     ld a,(pk_page)
        ld hl,pk_pages
        add hl,a
        inc a
        ld (pk_page),a
        ld a,(hl)
        nextreg 0x54,a
        ld hl,(pk_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,NXB_BUF
        nextreg 0x55,a
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or high W5
        ld h,a
        ld de,W4
        call dzx0
        ld hl,(pk_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (pk_at),hl
        inc ix
        inc ix
        ld hl,pk_n
        dec (hl)
        jr nz,.s
        or a
        ret

        INCLUDE "lib/dzx0.inc"
reader_end:
        ASSERT reader_end <= NXB_STACK - 128

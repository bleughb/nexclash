; Enduro Racer: what a paint file adds to the hooks (nexclash/enduro_racer.py dress_figures puts it in; a build with no painting has none of it).
; A colour for the body (the picture's own dots), the inside and the outline of each kind of figure, and the outline itself: the dots above, below,
; left and right of a figure's filled shape. It is worked out in play from the shape the game's plotter gave, before anything nearer cuts it.
;
; The hooks keep a figure as two planes, its filled shape and its picture, and every dot of the picture is in the shape. So a dot of the picture that
; is NOT in the shape is free to mean the outline: it is joined to the picture's plane, and what cuts the figure cuts it too. The table that makes the
; patterns gives those dots entry 3, and the end of play, which puts the pictures into the screen, takes them out first.
;
; This stands behind the hooks' variables, in the part of their page that is empty without it. `links` names the calls it turns over to itself.
; A figure with an outline has a box a byte or a row wider where the outline needs it (f_cols: 1 left, 2 right, 4 above, 8 below).
        INCLUDE "enduro_racer_hooks.asm"

        ORG page_end
paint_org:
p_colours: ds 4 * 6                             ; RRRGGGBB, B: body, inside, outline of the player, riders, vehicles, dust
p_lined: ds 4                                   ; 1: this kind has an outline
p_box:  ds 4                                    ; f_col to f_rows as they came
p_none: ds 16                                   ; the row above the first and below the last: no dots (a figure is 10 bytes wide at most)

; ---- the set-up: the colours, and the outline in the table of the patterns
p_tables:
        call tables
        ld a,(opt_colour)
        or a
        jr z,.off                               ; the original's black figures: no outline either
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld hl,p_colours
        ld a,1
        ld b,4
.k:     nextreg 0x40,a
        push af
        ld c,6
.v:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        dec c
        jr nz,.v
        pop af
        add a,16
        djnz .k
        nextreg 0x43,0
        ld hl,PIX                               ; by picture * 16 + shape
.i:     ld a,l
        swapnib
        ld c,a
        ld a,l
        cpl
        and c
        ld c,a                                  ; bits 3 to 0: a dot of the picture outside the shape, entry 1 so far
        xor a
        bit 3,c
        jr z,.d1
        ld a,0x20
.d1:    bit 2,c
        jr z,.d2
        or 0x02
.d2:    or (hl)
        ld (hl),a
        inc h
        xor a
        bit 1,c
        jr z,.d3
        ld a,0x20
.d3:    bit 0,c
        jr z,.d4
        or 0x02
.d4:    or (hl)
        ld (hl),a
        dec h
        inc l
        jr nz,.i
        ret
.off:   ld hl,p_lined
        ld b,4
.z:     ld (hl),a
        inc hl
        djnz .z
        ret

; lined: NZ when the kind of the figure being drawn has an outline. A, F, HL lost
lined:  ld a,(f_kind)
        ld hl,p_lined
        add hl,a
        ld a,(hl)
        or a
        ret

; ---- a figure's plot
; p_grab1: the filled shape is in the page: the box made to hold its outline, then the shape taken to DE
p_grab1:
        xor a
        ld (f_cols),a
        push de
        call lined
        call nz,fit
        pop de
; take: grab for a box of any width
take:   ld a,(f_w)
        ld (.w + 1),a
        ld a,(f_col)
        ld (.c + 1),a
        ld a,(f_row)
        ld l,a
        ld h,ROWS / 512
        add hl,hl
        ld a,(f_rows)
        ld b,a
.r:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld h,b
.c:     ld a,0
        add a,c                                 ; a row is 32 bytes on a boundary of 32
        ld l,a
.w:     ld bc,0
        ld a,c
        push hl
        ldir
        pop hl
        ld b,a
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        pop hl
        pop bc
        djnz .r
        ret

; fit: a row more above and below, a column more where the shape touches the box's side, one less when the last is empty; all inside the picture
fit:    ld hl,(f_col)
        ld (p_box),hl
        ld hl,(f_row)
        ld (p_box + 2),hl
        ld h,ROWS / 512
        add hl,hl
        ld a,(f_rows)
        ld b,a
        ld de,0
        ld c,d                                  ; all dots of the first column C, the last D, the one before E
.r:     push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(f_col)
        add a,l
        ld l,a
        ld a,(hl)
        or c
        ld c,a
        ld a,(f_w)
        dec a
        add a,l
        ld l,a
        ld a,(hl)
        or d
        ld d,a
        dec l
        ld a,(hl)
        or e
        ld e,a
        pop hl
        inc hl
        inc hl
        djnz .r
        ld hl,f_w                               ; B: f_cols to be
        ld a,d
        or a
        jr nz,.last
        ld a,(hl)
        dec a
        jr z,.left                              ; one column, and that empty
        bit 0,e
        jr nz,.left                             ; the empty column takes the outline
        dec (hl)
        jr .left
.last:  rra
        jr nc,.left
        ld a,(f_col)
        add a,(hl)
        cp 32
        jr nc,.left
        inc (hl)
        set 1,b
.left:  bit 7,c
        jr z,.top
        ld a,(f_col)
        or a
        jr z,.top
        dec a
        ld (f_col),a
        inc (hl)
        set 0,b
.top:   ld hl,f_rows
        ld a,(f_row)
        or a
        jr z,.low
        dec a
        ld (f_row),a
        inc (hl)
        set 2,b
.low:   ld a,(f_row)
        add a,(hl)
        cp 192
        jr nc,.size
        inc (hl)
        set 3,b
.size:  ld a,b
        ld (f_cols),a
        call .mul
        ld hl,(f_ptr)
        add hl,de
        add hl,de
        ld de,STORE_END + 1
        or a
        sbc hl,de
        ret c
        ld hl,(p_box)                           ; the store would be full: the box as it came, the outline as far as it holds it
        ld (f_col),hl
        ld hl,(p_box + 2)
        ld (f_row),hl
        xor a
        ld (f_cols),a
.mul:   ld a,(f_w)
        ld d,a
        ld a,(f_rows)
        ld e,a
        mul d,e
        ld (f_size),de
        ret

; p_grab2: the picture is in the page: taken to DE behind the shape, and the outline joined to it. DE behind it
        MACRO RING_BYTE next                    ; D the byte before, E this one, HL behind this one; next: 1 there is one more in the row
        ld a,d
        rra
        ld a,e
        rra
        ld d,a                                  ; a dot to the right
        IF next
        ld a,(hl)
        inc hl
        ld c,a
        rla
        ELSE
        or a
        ENDIF
        ld a,e
        adc a,a                                 ; to the left
        or d
        exx
        or (hl)                                 ; up and down
        inc hl
        ex de,hl
        or (hl)
        inc hl
        ex de,hl
        exx
        or e
        xor e                                   ; not the shape's own
        or (ix+0)
        ld (ix+0),a
        inc ix
        ENDM
p_grab2:
        call take
        call lined
        ret z
        push de
        push ix
        ld hl,(f_ptr)
        ld bc,(f_size)
        push hl
        add hl,bc
        push hl
        pop ix                                  ; IX the picture
        pop hl                                  ; HL the shape's row
        ld de,p_none                            ; DE the row above it
        ld a,(f_rows)
        ld b,a
.row:   push bc
        push hl
        push de
        ld a,(f_w)
        ld de,p_none
        dec b
        jr z,.low
        ld d,h
        ld e,l
        add de,a
.low:   push de
        exx
        pop de                                  ; DE' below
        pop hl                                  ; HL' above
        exx
        ld b,a
        ld d,0
        ld e,(hl)
        inc hl
        dec b
        jr z,.last
.b:     RING_BYTE 1
        ld d,e
        ld e,c
        djnz .b
.last:  RING_BYTE 0
        pop de                                  ; this row is above the next
        pop bc
        djnz .row
        pop ix
        pop de
        ret

; ---- the end of play: the pictures go into the screen, without their outlines
p_flush:
        ld a,(v_fresh)
        or a
        jp z,flush                              ; not shown yet: it leaves them out
        ld a,(n_fig)
        or a
        jp z,flush
        ld b,a
        ld hl,figs
.f:     push bc
        push hl
        ld de,g_dist
        ld bc,FIG
        ldir
        ld de,(g_ptr)
        ld hl,(g_size)
        ld b,h
        ld c,l
        add hl,de
.b:     ld a,(de)
        inc de
        and (hl)
        ld (hl),a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.b
        pop hl
        ld a,FIG
        add hl,a
        pop bc
        djnz .f
        jp flush

; ---- the show. Too many patterns with every outline whole: the figures drawn first go back to the box the picture needs until there is room
p_sprites:
        ld a,(n_fig)
        or a
        jr z,.go
        ld b,a
        ld c,0
        ld hl,figs
.n:     call tiles
        ld a,c
        add a,e
        ld c,a
        ld a,FIG
        add hl,a
        djnz .n
        ld hl,figs
        ld a,(n_fig)
        ld b,a
.m:     ld a,c
        cp MAXTILE + 1
        jr c,.go
        call tiles
        sub e
        ld c,a
        call narrow
        call tiles
        ld a,c
        add a,e
        ld c,a
        ld a,FIG
        add hl,a
        djnz .m
.go:    jp sprites

; tiles: E = the patterns of the figure at HL in figs. D lost
tiles:  push af
        push hl
        add hl,g_w - g_dist
        ld a,(hl)
        inc a
        srl a
        ld d,a
        inc hl
        inc hl
        ld a,(hl)
        add a,15
        and 0xF0
        swapnib
        ld e,a
        mul d,e
        pop hl
        pop af
        ret

; narrow: the figure at HL in figs without what fit added to its box, its planes moved together. A, DE lost
narrow: push bc
        push hl
        ld de,g_dist
        ld bc,FIG
        ldir
        ld a,(g_cols)
        ld c,a
        and 1
        ld (.c0 + 1),a
        ld hl,g_col
        add a,(hl)
        ld (hl),a
        ld a,c
        rra
        and 1
        ld b,a
        ld a,(.c0 + 1)
        add a,b
        ld (.skip + 2),a                        ; bytes a row less
        ld b,a
        ld a,(g_w)
        ld e,a                                  ; E: a row as it was
        sub b
        ld (g_w),a
        ld (.w + 1),a
        ld a,c
        rra
        rra
        and 1
        ld d,a                                  ; D: rows from the top less
        ld hl,g_row
        add a,(hl)
        ld (hl),a
        ld a,c
        rra
        rra
        rra
        and 1
        add a,d
        ld b,a
        ld a,(g_rows)
        sub b
        ld (g_rows),a
        mul d,e
.c0:    ld a,0
        add de,a
        ld hl,(g_ptr)
        push hl
        add hl,de                               ; the shape's first byte that stays
        ld de,(g_size)
        ex (sp),hl
        ex de,hl
        ex (sp),hl                              ; HL that byte, DE where it goes, the old size on the stack
        push hl
        call .plane
        pop hl
        pop bc
        add hl,bc
        call .plane
        ld a,(g_w)
        ld d,a
        ld a,(g_rows)
        ld e,a
        mul d,e
        ld (g_size),de
        xor a
        ld (g_cols),a
        pop de
        push de
        ld hl,g_dist
        ld bc,FIG
        ldir
        pop hl
        pop bc
        ret
.plane: ld a,(g_rows)
.w:     ld bc,0
        ldir
.skip:  add hl,0
        dec a
        jr nz,.w
        ret
paint_end:
        ASSERT paint_end <= 0x4000              ; not-address: the end of the page in slot 1

; the calls turned over: where, what is called there, what instead
        ORG 0x4000                              ; not-address: the page behind, in slot 2
links:  dw figure.c_grab1, grab, p_grab1
        dw figure.c_grab2, grab, p_grab2
        dw h_show.c_sprites, sprites, p_sprites
        dw away.c_flush, flush, p_flush
        dw setup.c_tables, tables, p_tables
links_end:

        SAVEBIN "enduro_racer_paint.bin", paint_org, paint_end - paint_org
        SAVEBIN "enduro_racer_links.bin", links, links_end - links

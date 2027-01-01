; Shadow Warriors, a page of its own (INCLUDEd by shadow_warriors_hooks.asm): the figures' silhouettes, worked out once a round from the
; round's own graphics. A figure's cells are black round its ink; what of that black can be reached from outside the graphic, no nearer to
; ink than one dot, is not the figure's: MASKS holds it as 1 bits, 8 bytes for each cell of a stream, and the hooks' CELL leaves it out.
;   ink = the 1 bits of a graphic's own cells; wall = ink and every dot next to it (8 ways); sea = all dots that are no wall and are
;   reached from the graphic's edge in steps up, down, left and right. Black that is no sea stays black: the outline, and what is enclosed.
; The game unpacks a round with interrupts off for 100-220 frames. Here it does so at 14 MHz (no memory waits there: its time is known),
; the silhouettes take about 40 frames at 28 MHz, and the rest of the original's time (s_times, in video lines) is waited out.
WALLS   EQU 0x2000                              ; not-address: PG_PAT at slot 1: a row more above and below, each as wide as the graphic
SEAS    EQU 0x3000                              ; not-address: the same shape, bit 4 of the high byte apart
MASKW   EQU 0xA000                              ; not-address: a page of the masks at slot 5
HOME5   EQU 5                                   ; not-address: the game's own page there
SSTACK  EQU 0x2000                              ; not-address: this page's own stack
LINES   EQU 311

        ORG 0x0080                              ; not-address: this page at slot 0
s_sp:   DW 0
s_spd:  DB 0
s_thin: DB 0                                    ; 1: no outlines
s_ring: DB 0                                    ; 1: a painted build: the outlines go into masks of their own
s_left: DW 0                                    ; lines of the original's time still to come
s_last: DW 0
s_graph: DW 0
s_w:    DB 0
s_h:    DB 0
s_rows: DB 0                                    ; dots high
s_str:  DW 0
s_row:  DW 0
s_first: DB 0
s_chg:  DB 0
s_any:  DB 0
; what the original's unpacking takes less what it takes at 14 MHz, in lines: round 1-6, then their second parts
s_times: DW 52803, 48647, 49761, 52966, 53968, 52615, 0, 0 ; not-address: times in lines of the picture
        DW 24146, 25469, 25447, 24148, 25471, 26509, 0, 0 ; not-address: times in lines of the picture
; tables of graphics (4 bytes each: width, height, stream; the first stream begins where the table ends) that hold figures.
; Not here: 84C8 (phone box, car, bushes, tree) and 8CC8 (bench, barrels, signs, explosions): their black is their own shade, smoke or
; shadow, cut to shape by the game's artists; they stay as they are
groups: DW SITE_LOCAL_GRAPHICS_BOSS, SITE_LOCAL_GRAPHICS_FIGHTER, SITE_LOCAL_GRAPHICS_HEAVY, SITE_LOCAL_GRAPHICS_NINJA, SITE_LOCAL_GRAPHICS_NINJA_SECOND, SITE_LOCAL_GRAPHICS_NINJA_THIRD, 0
; cells whose black stays by hand: graphic, its height, first column, first row (all from there on)
hand:   DW SITE_LOCAL_GRAPHIC_FIRE ; round 6, the last enemy breathes fire: the smoke round the flame
        DB 11, 7, 3
        DW SITE_LOCAL_GRAPHIC_FIRE
        DB 11, 8, 0
        DW SITE_LOCAL_GRAPHIC_FIRE_SECOND
        DB 11, 7, 3
        DW SITE_LOCAL_GRAPHIC_FIRE_SECOND
        DB 11, 8, 0
        DW SITE_LOCAL_GRAPHIC_PLATFORM ; round 6, a platform on two chains
        DB 20, 0, 0
        DW 0

; ---- the round's unpacking begins: the clock
mk_open: HLIB_SPEED_IN_ABC s_spd
        IFDEF PAINTED
        ld d,3                                  ; the first time: the panel and the title's picture, before the game's own unpacker
        call mk_job
        ENDIF
        call s_line
        ld (s_last),hl
        nextreg 0x07,2                          ; speed: inside the hook: mk_load sets 28 MHz again and gives the caller's back
        jp x_open
; ---- it has ended: A = the round, + 0x80 its second part
mk_load: nextreg 0x07,3
        bit 7,a
        jr z,.r
        or 8
.r:     and 15
        IFDEF PAINTED
        ld (s_round),a
        ENDIF
        ld hl,s_times
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (s_left),de
        call s_line
        ld (s_last),hl
        ld hl,SITE_LOCAL_TILE_POOL              ; what the packed graphics lay over: the game's next instructions do the same
        ld de,SITE_LOCAL_ROUND_SOURCE
        ld bc,0x00C8                            ; not-address: a length
        ldir
        IFDEF PAINTED
        call pictures
        ELSE
        call shapes
        ENDIF
        ld b,0
.w:     ld de,(s_left)
        ld a,d
        or e
        jr z,.out
        push de
        call s_tick
        pop de
        ld hl,(s_left)
        or a
        sbc hl,de
        jr z,.same
        ld b,0
        jr .w
.same:  djnz .w                                 ; a machine without a line counter: no wait
.out:   HLIB_SPEED_OUT_A s_spd
        jp x_made
        IFDEF PAINTED
; the round's painted pictures, from the pack or in memory already (shadow_warriors_pack.asm, at slot 7). Not there: the silhouettes
s_round: DB 0                                   ; 0-5, + 8 its second part
s_slot7: DB 0
mk_job: ld hl,0                                 ; no time to fill
        ld (s_left),hl
; the reader's job D, E -> E = J_OK
s_run:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (s_slot7),a
        nextreg 0x57,PG_READ
        call PACKRUN
        ld a,(j_ok)
        ld e,a
        ld a,(s_slot7)
        nextreg 0x57,a
        ret
pictures: ld a,(s_round)
        ld e,a
        ld d,0
        call s_run
        ld a,e
        or a
        ret nz
        nextreg 0x54,PG_PNT                     ; the card is gone, or the pack is not good: no painted panel either, no letters
        ld a,(p_pan + 0x8000)                   ; not-address: this page seen through slot 4
        or a
        jr z,.never
        nextreg 0x62,0
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        nextreg 0x15,0
        nextreg 0x43,0
        ld (p_pan + 0x8000),a                   ; not-address: this page seen through slot 4
        ld (p_text + 0x8000),a                  ; not-address: this page seen through slot 4
        ld (p_show + 0x8000),a                  ; not-address: this page seen through slot 4
        ld (p_page + 0x8000),a                  ; not-address: this page seen through slot 4
        ld (p_full + 0x8000),a                  ; not-address: this page seen through slot 4
        call colours
.never: nextreg 0x54,4                          ; not-address: the game's own page there
        jp shapes
        ENDIF
; ---- a start behind a round's load: at the first figure, no time to fill
mk_now: HLIB_SPEED_IN_ABC s_spd
        ld hl,0
        ld (s_left),hl
        call shapes
        HLIB_SPEED_OUT_A s_spd
        jp x_made

; the video line -> HL
s_line: ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret
; the lines since the last look are taken off the time left; to be called more than once a frame. Changes A and F only
s_tick: push bc
        push de
        push hl
        call s_line
        ld de,(s_last)
        ld (s_last),hl
        or a
        sbc hl,de
        jr nc,.n
        ld de,LINES
        add hl,de
.n:     ex de,hl
        ld hl,(s_left)
        or a
        sbc hl,de
        jr nc,.s
        ld hl,0
.s:     ld (s_left),hl
        pop hl
        pop de
        pop bc
        ret

; ---- every mask empty, then every figure of the round
shapes: push ix
        push iy
        nextreg 0x51,PG_PAT
        ld a,PG_MASK
.c:     nextreg 0x55,a
        ld hl,MASKW
        ld de,MASKW + 1
        ld bc,0x1FFF                            ; not-address: a length
        ld (hl),0
        ldir
        call s_tickk
        inc a
        cp PG_RING + 2
        jr nz,.c
        ld hl,groups
.g:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.end
        push hl
        ld hl,2                                 ; the table's length: its first stream less its own place
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or a
        sbc hl,de
        ld a,h
        or a
        jr nz,.skip                             ; no such table in this round
        ld a,l
        or a
        jr z,.skip
        cp 24 * 4 + 1
        jr nc,.skip
        and 3
        jr nz,.skip
        ld a,l
        rrca
        rrca
        ld b,a
.one:   push bc
        push de
        call shape
        call s_tick
        pop de
        pop bc
        ld a,4
        add de,a
        djnz .one
.skip:  pop hl
        jr .g
.end:   nextreg 0x55,HOME5
        nextreg 0x51,0xFF
        pop iy
        pop ix
        ret
s_tickk: push af
        call s_tick
        pop af
        ret

; ---- one graphic, DE = its record
shape:  ld (s_graph),de
        ex de,hl
        ld a,(hl)
        ld (s_w),a
        dec a
        cp MAXW
        ret nc
        inc hl
        ld a,(hl)
        ld (s_h),a
        dec a
        cp 21
        ret nc
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (s_str),de
        ld a,d
        sub BASE
        cp STREAMS
        ret nc
        ld a,(s_h)
        add a,a
        add a,a
        add a,a
        ld (s_rows),a
        call s_tick
        ld hl,WALLS                             ; the ink; the rows above and below it empty
        xor a
        call plain
        ld hl,p_ink
        ld de,WALLS
        call walk
        ld hl,WALLS                             ; WALLS = 1 where neither ink nor a dot next to it is
        ld de,SEAS
        ld a,0xFF
        call grow
        ld hl,SEAS                              ; the sea begins above and below; left and right it comes in with the carry
        xor a
        call plain
        ld hl,SEAS
        ld a,0xFF
        call line
        call flood
        ld a,(s_thin)
        or a
        ld a,PG_MASK
        jr nz,.more                             ; no outlines
        call .out
        ld a,(s_ring)
        or a
        ret z
        ld a,PG_RING
.more:  push af                                 ; the sea takes one dot more, but no ink (P_OUT)
        ld hl,SEAS
        ld de,WALLS
        xor a
        call grow
        pop af
.out:   ld (p_out.pg + 1),a
        call s_tick
        ld hl,(s_graph)                         ; cells kept by hand?
        ld bc,0xFFFF                            ; not-address: the last row and column
        call held
        ld (s_any),a
        ld hl,p_out
        ld de,SEAS
; every cell of the stream that is drawn: HL = what to do with it (HL = its address in the stream, DE = its place in the plane, B = rows
; still to come, C = its column), DE = the plane
walk:   ld (.call + 1),hl
        ld a,(s_w)
        add de,a
        ld (s_row),de
        ld hl,(s_str)
        ld a,(s_h)
        ld b,a
.row:   ld c,0
.cell:  ld a,(hl)
        and 7
        jr z,.at
        add a,c
        ld c,a
        ld a,(s_w)
        dec a
        cp c
        jr nc,.at
        inc hl                                  ; past the row's end: as the game, the next row
        inc hl
        jr .end
.at:    inc hl
        ld a,(hl)
        or a
        jr z,.none
        dec hl
        push hl
        push bc
        ld de,(s_row)
        ld a,c
        add de,a
.call:  call 0
        pop bc
        pop hl
        inc hl
        ld a,(hl)
        inc hl
        inc c
        rlca
        jr c,.end                               ; the row's last cell
        jr .more
.none:  inc hl
        inc c
.more:  ld a,(s_w)
        dec a
        cp c
        jr nc,.cell
.end:   push hl
        ld hl,(s_row)
        ld a,(s_w)
        add a,a
        add a,a
        add a,a                                 ; 17 * 8 = 136
        add hl,a
        ld (s_row),hl
        pop hl
        djnz .row
        ret

; a cell -> HL = its picture, Z = a cell of the edge
pic:    ld a,(hl)
        and 0xF8
        ld c,a
        inc hl
        ld a,(hl)
        and 0x7F
        ld b,a
        push bc
        ld hl,-SITE_LOCAL_CELL_PICTURES
        add hl,bc
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld bc,SITE_LOCAL_CELL_ATTRS
        add hl,bc
        ld a,(hl)
        pop hl
        cp 0x40
        ret
p_ink:  call pic
        ret z
        ld b,8
.l:     ld a,(hl)
        ld (de),a
        inc hl
        ld a,(s_w)
        add de,a
        djnz .l
        ret
; the sea of a cell -> its mask, without the cell's own ink (only the sea of figures without outlines holds any)
p_out:  ld a,(s_any)
        or a
        jr z,.go
        push hl
        push de
        ld a,(s_h)                              ; its row
        sub b
        ld b,a
        ld hl,(s_graph)
        call held
        pop de
        pop hl
        or a
        ret nz
.go:    push de
        push hl
        call pic
        ld a,0
        jr nz,.own
        dec a                                   ; an edge cell has no ink: its 1 bits show the scenery
.own:   ld (.e + 1),a
        ld b,h
        ld c,l
        pop hl
        ld a,h
        sub BASE
        ld h,a
        add hl,hl
        add hl,hl
        ld a,h
        rlca
        rlca
        rlca
        and 1
.pg:    add a,0
        nextreg 0x55,a
        ld a,h
        and 0x1F
        or MASKW >> 8
        ld d,a
        ld e,l                                  ; DE = the mask, BC = the picture
        pop hl                                  ; HL = the sea
        ld ixl,8
.l:     ld a,(bc)
        cpl
.e:     or 0
        and (hl)
        ld (de),a
        inc bc
        inc de
        ld a,(s_w)
        add hl,a
        dec ixl
        jr nz,.l
        ret

; HL = a graphic, B = row, C = column of a cell -> A = 1: its black stays by hand, 0: not
held:   ex de,hl
        ld hl,hand
.n:     inc hl
        ld a,(hl)
        or a
        ret z
        cp d
        jr nz,.no
        dec hl
        ld a,(hl)
        inc hl
        cp e
        jr nz,.no
        inc hl
        ld a,(s_h)
        cp (hl)
        jr nz,.no1
        inc hl
        ld a,c
        cp (hl)
        jr c,.no2
        inc hl
        ld a,b
        cp (hl)
        jr c,.no3
        ld a,1
        ret
.no:    inc hl
.no1:   inc hl
.no2:   inc hl
.no3:   inc hl
        jr .n

; a plane at HL, all of it = A
plain:  ld (hl),a
        ld a,(s_rows)
        add a,2
        ld e,a
        ld a,(s_w)
        ld d,a
        mul d,e
        ld b,d
        ld c,e
        dec bc
        ld d,h
        ld e,l
        inc de
        ldir
        ret
; the rows above and below the graphic in the plane at HL = A
line:   call .one
        ld a,(s_rows)
        ld e,a
        ld a,(s_w)
        ld d,a
        mul d,e
        add hl,de
        ld a,0xFF
.one:   push af                                 ; HL -> behind the row
        ld a,(s_w)
        ld b,a
        pop af
.o:     ld (hl),a
        inc hl
        djnz .o
        ret

; the dots of the plane HL and all next to them, 8 ways, every byte XOR A -> back into the plane HL, by way of the plane DE. A = 0: beyond
; the left and right edge there are dots, too
grow:   ld (.inv + 1),a
        cpl
        and 1
        ld (.in + 1),a
        ld (.in2 + 1),a
        push hl
        push de
        ld a,(s_rows)
        add a,2
        ld iyl,a
.h:     push hl                                 ; along the rows, from HL into DE
        push de
        ld a,(s_w)
        ld b,a
.in:    ld a,0
        rra
.r:     ld a,(hl)
        rra
        ld (de),a
        inc hl
        inc de
        djnz .r
        ld a,(s_w)
        ld b,a
.in2:   ld c,0
.l:     dec hl
        dec de
        rr c
        ld a,(hl)
        rla
        rl c
        or (hl)
        ex de,hl
        or (hl)
        ld (hl),a
        ex de,hl
        djnz .l
        pop de
        pop hl
        ld a,(s_w)
        add hl,a
        add de,a
        dec iyl
        jr nz,.h
        pop hl                                  ; the plane just made: three rows of it -> the row's place in the other
        pop ix
        ld a,(s_w)
        push ix
        pop de
        add de,a
        push de
        pop ix                                  ; IX = where row 0 goes
        ld d,h
        ld e,l
        add de,a
        ld b,d
        ld c,e
        add bc,a
        ld a,(s_rows)
        ld iyl,a
.v:     ld a,(s_w)
        ld iyh,a
.b:     ld a,(bc)
        ex de,hl
        or (hl)
        ex de,hl
        or (hl)
.inv:   xor 0
        ld (ix+0),a
        inc ix
        inc hl
        inc de
        inc bc
        dec iyh
        jr nz,.b
        dec iyl
        jr nz,.v
        ret

; ---- the sea spreads: WALLS holds 1 where it may
flood:  ld a,1
        ld (s_first),a
        call down
        xor a
        ld (s_first),a
.a:     call up
        ret z
        call down
        jr nz,.a
        ret
down:   ld hl,WALLS
        ld a,(s_w)
        add hl,a
        call rows
.r:     ld b,d                                  ; the row above
        ld c,e
        ld a,(s_w)
        neg
        dec b
        add bc,a
        call sea
        ld a,(s_w)
        add hl,a
        call next
        jr nz,.r
        ld a,(s_chg)
        or a
        ret
up:     ld a,(s_rows)
        ld e,a
        ld a,(s_w)
        ld d,a
        mul d,e
        ld hl,WALLS
        add hl,de
        call rows
.r:     ld b,d                                  ; the row below
        ld c,e
        ld a,(s_w)
        add bc,a
        call sea
        ld a,(s_w)
        neg
        dec h
        add hl,a
        call next
        jr nz,.r
        ld a,(s_chg)
        or a
        ret
rows:   xor a
        ld (s_chg),a
        ld a,(s_rows)
        ld iyl,a
        ld d,h
        set 4,d
        ld e,l
        ret
next:   ld d,h                                  ; DE = the sea beside HL; NZ: more rows
        set 4,d
        ld e,l
        dec iyl
        ld a,iyl
        and 15
        call z,s_tick
        ld a,iyl
        or a
        ret
; a row: HL = where it may, DE = where it is, BC = the row it comes from. HL is kept
sea:    push hl
        ld ixl,0
        ld a,(s_w)
        ld ixh,a
.m:     ld a,(bc)
        and (hl)
        ex de,hl
        or (hl)
        cp (hl)
        jr z,.s
        ld (hl),a
        ld ixl,1
.s:     ex de,hl
        inc hl
        inc de
        inc bc
        dec ixh
        jr nz,.m
        ld a,ixl
        or a
        jr z,.old
        ld (s_chg),a
.old:   ld a,(s_first)
        or ixl
        jr z,.x
        ld b,1                                  ; to the left: a run's dots = what free + sea + carry changes. From beyond the edge comes a 1
        ld a,(s_w)
        ld ixh,a
.l:     dec hl
        dec de
        ld a,(de)
        ld c,a
        rr b
        adc a,(hl)
        rl b
        xor (hl)
        and (hl)
        or c
        ld (de),a
        dec ixh
        jr nz,.l
        ld b,1                                  ; to the right: the same in the mirror
        ld a,(s_w)
        ld ixh,a
.g:     ld a,(hl)
        mirror a
        ld c,a
        ld a,(de)
        mirror a
        rr b
        adc a,c
        rl b
        xor c
        and c
        mirror a
        ex de,hl
        or (hl)
        ld (hl),a
        ex de,hl
        inc hl
        inc de
        dec ixh
        jr nz,.g
.x:     pop hl
        ret
shp_end:

; Saboteur II (Durell 1987, 48K): heroine, guards, pumas, bats, flames, what is thrown, glider and motorbike as hardware sprites.
; Engine nexclash/saboteur_ii.py, facts games/saboteur_ii.md; every game address is a SITE_* name (docs/sites/saboteur_ii.json).
; One renderer draws the play area: for each marked cell of 32 x 18 it stacks five maps (scenery, guards 1, guards 2, heroine,
; foreground) into one cell. Here it leaves the three figure maps out, and glider and motorbike are taken out of the foreground map
; while it runs; behind it the figures of the pass go on show as ready-made pictures (pages of the .nex), cut where the foreground or
; a cell that hides figures stands before them. What the figures' cells took in the original is waited out. New room, menu and
; cleared screen: sprites off.
; The game runs with interrupts on: they stay on, the page at slot 0 hands each one to the ROM (isr). So the hooks keep to the
; game's own stack and leave IY and the second register set alone. Entries: free bytes of the 48K ROM (alt ROM image).
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hook, at slot 0
PG_LIB  EQU 28                                  ; not-address: the pictures' tiles, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a tile page stands
COLS    EQU 32                                  ; not-address: cells a map row
ROWS    EQU 18                                  ; not-address: rows of a map
MOST    EQU 64                                  ; not-address: sprites and patterns of a half
SPR_ON  EQU 0x01                                ; not-address: NextReg 0x15: sprites on, in front of the screen
BELOW   EQU 144                                 ; not-address: first line below the play area
LATEST  EQU 300                                 ; not-address: last line at which the change is done before the beam is back
LINES   EQU 312                                 ; not-address: lines of a 48K frame
EXPAND  EQU 0x1800                              ; not-address: 4 x 256: two dots' mask of a line of eight, pair by pair
HLIST   EQU 0x1C00                              ; not-address: 64 x 5 attribute bytes
BUF     EQU 0x1D40                              ; not-address: a tile that is cut
KEEP    EQU 0x1DC0                              ; not-address: five rows of the foreground map while glider or motorbike are out of it
HIDES   EQU 199                                 ; not-address: scenery codes from here on hide every figure (the game's stamps)
SOLID   EQU 228                                 ; not-address: foreground codes from here on are solid
FLAME   EQU 163                                 ; not-address: a flame's codes: 163 nozzle, 164 middle, 165 end
FLAMES  EQU 10                                  ; not-address: cells of a flame
THINGS  EQU 6                                   ; not-address: thrown things and bats at a time
FIRST_THING EQU 210                             ; not-address: their first cell code
THING_CODES EQU 16                              ; not-address
PIC     EQU 9                                   ; not-address: bytes of an entry of t_pics
R_PIC   EQU 0                                   ; a figure's record: its picture's address (high byte 0: none)
R_PLACE EQU 2                                   ; its first cell in the map
R_COL   EQU 4
R_ROW   EQU 5
R_FLAG  EQU 6                                   ; 0 as drawn, 1 turned round
R_MAP   EQU 7                                   ; 0 guards 1, 1 guards 2, 2 heroine
        INCLUDE "lib/hlib_speed.asm"

; =============================== entries, in the alt ROM image ===============================
        ORG ROM_ORG
e_menu:
neg_menu: nextreg 0x15,0x00
v_menu: ld hl,0                                 ; operand: the game's own, stored by the build
        ret
e_clear: nextreg 0x15,0x00
v_clear: ld hl,0
        ret
e_flash:
neg_flash: nextreg 0x15,0x00
v_flash: ld hl,0
        ret
; ---- a new room is drawn whole, the maps of figures are empty
e_room:
neg_hide: nextreg 0x15,0x00
        nextreg 0x50,PG_HOOK
        ld a,1
        ld (v_room),a
; ---- each pass: the scenery, then the figures
e_pass: nextreg 0x50,PG_HOOK
        call h_before
        nextreg 0x50,0xFF
        call SITE_LOCAL_RENDER_ENTRY
        nextreg 0x50,PG_HOOK
        call h_after
        nextreg 0x50,0xFF
        ret
; ---- a guard or puma is stamped into its map: HL = there, DE = picture, A = column, IX = the guard
e_stamp: push af
        push hl
        nextreg 0x50,PG_HOOK
        call h_stamp
        nextreg 0x50,0xFF
        pop hl
        pop af
        jp SITE_LOCAL_STAMP_ENTRY
; ---- a flame begins at HL
e_flame: ld (SITE_LOCAL_FLAME_PLACE),hl
        push af
        push hl
        nextreg 0x50,PG_HOOK
        call h_flame
        nextreg 0x50,0xFF
        pop hl
        pop af
        ret
; ---- the ROM's interrupt routine comes back here
isr_back: nextreg 0x50,PG_HOOK
        jp isr_end
rom_end:

; =============================== the hook's page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:   ds 0x34                                 ; not-address
to_rom: nextreg 0x50,0xFF                       ; the next byte fetched is the ROM's at 0x38
        jp isr
isr:    push af
        push hl
        ld hl,isr_back
        ex (sp),hl
        nextreg 0x51,0xFF
        jp to_rom
isr_end: ld a,(v_slot1)
        nextreg 0x51,a
        pop af
        ret

h_stamp: push bc
        ld bc,SITE_LOCAL_LAYER_GUARD1
        push af
        ld a,(ix+9)
        rlca
        jr nc,.one
        ld bc,SITE_LOCAL_LAYER_GUARD2
        or a
        sbc hl,bc
        ld (r_guard2+R_PLACE),hl
.neg_guard2: ld (r_guard2+R_PIC),de
        ld hl,r_guard2+R_COL
        jr .rest
.one:   or a
        sbc hl,bc
        ld (r_guard1+R_PLACE),hl
.neg_guard1: ld (r_guard1+R_PIC),de
        ld hl,r_guard1+R_COL
.rest:  pop af
        ld (hl),a
        inc hl
        ld a,(ix+9)
        and 0x7F
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        ld (hl),a
        pop bc
        ret

neg_guard2 EQU h_stamp.neg_guard2
neg_guard1 EQU h_stamp.neg_guard1

h_flame: push bc
        ld bc,SITE_LOCAL_LAYER_GUARD1
        or a
        sbc hl,bc
        pop bc
        ld a,(v_flames)
        cp 2
        ret nc
        inc a
        ld (v_flames),a
        dec a
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        jr nz,.two
        ld (v_flame1),hl
        ld (v_flame1+2),a
        ret
.two:   ld (v_flame2),hl
        ld (v_flame2+2),a
        ret

; ---- glider and motorbike stand in the foreground map: out of it while the renderer runs. The rooms that have them are known.
h_before: xor a
        ld (v_front),a
        ld (v_fronts),a
        ld hl,(SITE_LOCAL_ROOM)
        ld ix,front_glider
        ld de,-SITE_LOCAL_ROOM_GLIDER
        add hl,de
        ld a,h
        or l
        jr z,.is
        ld ix,front_bike
        ld de,SITE_LOCAL_ROOM_GLIDER - SITE_LOCAL_ROOM_BIKES
        add hl,de
        ld a,h
        or a
        ret nz
        ld a,l
        cp 8                                    ; not-address: rooms the motorbike goes through
        ret nc
.is:
.neg_front: jr .on
.on:    HLIB_SPEED_IN_ABC v_speed
        ld l,(ix+0)
        ld h,(ix+1)
        ld de,KEEP
        ld bc,5 * COLS
        ldir
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,5 * COLS
.c:     ld a,(hl)
        sub (ix+2)
        cp (ix+3)
        jr nc,.n
        ld (hl),0xFF
        ld c,a
        cp (ix+4)                               ; a code of the motorbike standing without its rider
        jr c,.r
        ld a,(ix+5)
        ld (v_front),a
        jr .p
.r:     ld a,(v_front)
        or a
        jr nz,.p
        inc a
        ld (v_front),a
.p:     push hl                                 ; its place: this cell's less the code's own in the picture
        push de
        ld a,c
        ld e,(ix+6)
        ld d,(ix+7)
        add de,a
        ld a,(de)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (v_fplace),hl
        pop de
        pop hl
        push hl                                 ; the cells drawn this pass took their time in the original
        push de
        ld de,SITE_LOCAL_CELL_FLAGS - SITE_LOCAL_LAYER_FORE
        add hl,de
        ld a,(hl)
        or a
        jr z,.q
        ld hl,v_fronts
        inc (hl)
.q:     pop de
        pop hl
.n:     inc hl
        djnz .c
        ld (v_fix),ix
        HLIB_SPEED_OUT_A v_speed
        ret

neg_front EQU h_before.neg_front

h_after: push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC v_speed
        call rline
        ld (v_last),hl
        ld hl,0
        ld (v_gone),hl
        ld a,(v_fronts)
        ld d,a
        ld e,T_FRONT
        mul d,e
        ld (v_time),de
        call draw
        ld a,(v_front)
        or a
        jr z,.same
        ld ix,(v_fix)                           ; the foreground map as it was
        ld e,(ix+0)
        ld d,(ix+1)
        ld hl,KEEP
        ld bc,5 * COLS
.neg_keep: ldir
.same:  ld a,(v_speed)                          ; eighths of a line -> lines, fewer when the game runs at a higher clock
        add a,3
        ld b,a
        ld hl,(v_time)
.s:     srl h
        rr l
        djnz .s
        ld a,h
        or l
        jr z,.z
        dec hl                                  ; what the hooks before this one took
.z:     ld (v_lines),hl
.beam:  call tick                               ; HL = the line now
        ld de,-BELOW
        add hl,de
        ld de,LATEST - BELOW
        or a
        sbc hl,de
        jr c,.now                               ; below the play area
        call over
        jr c,.beam                              ; there is time left: until the beam is there
.now:   call flip
.rest:  call tick
        call over
.neg_time: jr c,.rest
        xor a                                   ; the next pass stamps its own
        ld (r_guard1+R_PIC+1),a
        ld (r_guard2+R_PIC+1),a
        ld (v_flames),a
        ld (v_room),a
        HLIB_SPEED_OUT_A v_speed
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
neg_time EQU h_after.neg_time
neg_keep EQU h_after.neg_keep

over:   ld hl,(v_gone)                          ; carry: the original's time is not over
        ld de,(v_lines)
        or a
        sbc hl,de
        ret

; ---- the lines since the hook began; HL = the line now (called at least once a frame)
tick:   call rline
        ld de,(v_last)
        ld (v_last),hl
        push hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,LINES
        add hl,de
.p:     ld de,(v_gone)
        add hl,de
        ld (v_gone),hl
        pop hl
        ret

rline:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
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
        and 1
        cp h
        jr nz,rline
        ret

; ---- the pass's figures, back to front, as sprites into the half that is not on show
draw:   ld a,(v_half)
.neg_half: xor MOST
        ld (v_half),a
        ld (v_pat),a
        rrca                                    ; two patterns a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; from here on the patterns follow each other
        ld hl,HLIST
        ld (v_ap),hl
        ld a,MOST
        ld (v_left),a
        xor a
        ld (v_ink),a
        ld a,(v_room)
        or a
        jr nz,.front                            ; she is not in the maps yet
        ld ix,r_guard1
        call figure
.neg_flames: call flames
        ld ix,r_guard2
        call figure
        ld hl,(SITE_LOCAL_PLAYER_PICTURE)
        ld (r_player+R_PIC),hl
        ld hl,(SITE_LOCAL_PLAYER_PLACE)
        ld (r_player+R_PLACE),hl
        ld hl,(SITE_LOCAL_PLAYER_COLUMN)        ; column, row
        ld (r_player+R_COL),hl
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        ld (r_player+R_FLAG),a
        ld a,(SITE_LOCAL_PLAYER_COLOUR)
        and 7
        ld hl,inks
        add hl,a
        ld a,(hl)
.neg_ink: ld (v_ink),a
        ld ix,r_player
.neg_player: call figure
        xor a
        ld (v_ink),a
.neg_things: call things
.front: call front
        ld a,0xFF
        ld (v_slot1),a
        nextreg 0x51,0xFF
        ld hl,(v_ap)                            ; the rest of the 64: not on show
        ld a,(v_left)
        or a
        ret z
.neg_off: ld b,a
        xor a
.o:     ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        djnz .o
        ret
neg_half EQU draw.neg_half
neg_flames EQU draw.neg_flames
neg_ink EQU draw.neg_ink
neg_player EQU draw.neg_player
neg_things EQU draw.neg_things
neg_off EQU draw.neg_off

; IX = a record. The picture is known by its address and the sum of two of its cells (some pictures change in place)
figure: ld e,(ix+R_PIC)
        ld d,(ix+R_PIC+1)
        ld a,d
        or a
        ret z
        ld hl,t_pics
        ld b,PICS
.f:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        push hl
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,d
        ld l,e
        add hl,a
        ld c,(hl)
        pop hl
        ld a,(hl)
        inc hl
        push hl
        ld h,d
        ld l,e
        add hl,a
        ld a,(hl)
        add a,c
        pop hl
        cp (hl)
        jr z,.is
        pop hl
.n:     ld a,PIC - 1
        add hl,a
        djnz .f
        ret                                     ; no picture of the game's
.is:    inc hl
        pop de
        bit 0,(ix+R_FLAG)
neg_turn: jr z,.l
        inc hl
        inc hl
.l:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        ld e,(ix+R_PLACE)
        ld d,(ix+R_PLACE+1)
        ld (v_place),de
        ld a,(ix+R_COL)
        ld (v_col),a
        ld a,(ix+R_ROW)
        ld (v_line0),a
        call count
        ld a,c
        or a
        jp nz,picture
        ret                                     ; wholly outside or hidden

; the figure's cells in its map, for the time they took: IX = record, HL = list
count:  ld a,(hl)
        ld b,a                                  ; rows
        inc hl
        ld a,(hl)
        ld (.cols+1),a
        ld a,(ix+R_MAP)
        add a,a
        ld hl,maps
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,(v_place)
        add hl,de
        ld c,0
        ld a,(v_line0)
        ld d,a
.row:   ld a,d
        cp ROWS
        jr nc,.out
        push hl
.cols:  ld e,0
.x:     ld a,(hl)
        inc a
        jr z,.e
        inc c
.e:     inc hl
        dec e
        jr nz,.x
        pop hl
.out:   ld a,COLS
        add hl,a
        inc d
        djnz .row
        ld a,(ix+R_MAP)                         ; eighths of a line a cell: by map, and more when turned round
        add a,a
        bit 0,(ix+R_FLAG)
        jr z,.t
        inc a
.t:     ld hl,cost
        add hl,a
        ld e,(hl)
        ld d,c
        jp more

; D cells of E eighths of a line
more:   mul d,e
        ld hl,(v_time)
        add hl,de
        ld (v_time),hl
        ret

; ---- flames: up to ten cells from their place, each one the map holds
flames: ld a,(v_flames)
        or a
        ret z
        ld hl,(v_flame1)
        ld a,(v_flame1+2)
        call .one
        ld a,(v_flames)
        dec a
        ret z
        ld hl,(v_flame2)
        ld a,(v_flame2+2)
.one:   ld (v_fflag),a
        ld b,FLAMES
.c:     push bc
        push hl
        ld (v_place),hl
        ld de,SITE_LOCAL_LAYER_GUARD1
        add hl,de
        ld a,(hl)
        sub FLAME
        cp 3
        jr nc,.none
        add a,a
        ld c,a
        ld a,(v_fflag)
        rrca
        ld a,c
        jr nc,.f
        add a,6                                 ; not-address: three lists turned round follow
.f:     ld c,a
        ld a,(SITE_LOCAL_FLASH_COLOUR)          ; red and yellow by turns: a palette row each
        and 4
        ld a,c
        jr z,.r
        add a,12                                ; not-address: the yellow one's lists
.r:     ld hl,t_flame
        call cell
        ld a,(v_fflag)
        rrca
        ld a,0
        rla
        ld hl,cost
        add hl,a
        ld e,(hl)
        ld d,1
        call more
.none:  pop hl
        pop bc
        ld a,(v_fflag)
        rrca
        jr c,.d
        inc hl
        inc hl
.d:     dec hl
        djnz .c
        ret

; ---- thrown things and bats, each one the heroine's map holds
things: ld ix,SITE_LOCAL_THINGS
        ld b,THINGS
.t:     push bc
        ld a,(ix+0)
        or a
        jr z,.none
        xor 1                                   ; the game has turned to its next look already
        ld e,(ix+3)
        ld d,(ix+4)
        ld (v_place),de
        ld hl,SITE_LOCAL_LAYER_PLAYER
        add hl,de
        cp (hl)
        jr nz,.none
        sub FIRST_THING
        cp THING_CODES
        jr nc,.none
        add a,a
        ld c,a
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        rrca
        ld a,c
        jr nc,.f
        add a,2 * THING_CODES
.f:     ld hl,t_thing
        push ix
        call cell
        pop ix
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        and 1
        or 4
        ld hl,cost
        add hl,a
        ld e,(hl)
        ld d,1
        call more
.none:  ld de,7                                 ; not-address: bytes a thing
        add ix,de
        pop bc
        djnz .t
        ret

; HL = table, A = offset in it, v_place = the cell: a picture of one cell
cell:   add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        or h
        ret z
        ld de,(v_place)
        ld a,e
        and COLS - 1
        ld (v_col),a
        ld a,e                                  ; row = place / 32
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,d
        add a,a
        add a,a
        add a,a
        or c
        ld (v_line0),a
        jp picture

; ---- glider or motorbike: in front of all
front:  ld a,(v_front)
        or a
        ret z
        ld ix,(v_fix)
        dec a
        add a,a
        ld l,(ix+8)
        ld h,(ix+9)
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        ld hl,(v_fplace)
        ld de,-SITE_LOCAL_LAYER_FORE
        add hl,de
        ld (v_place),hl
        ld a,(ix+10)
        ld (v_line0),a
        ld a,l                                  ; its row is always the same one: the column is what is left, below 0 too
        sub (ix+11)
        ld (v_col),a

; v_list = rows, columns, palette row, dots of margin at the left, cells under a tile, first tile, tiles; v_place, v_col, v_line0
picture: ld ix,(v_list)
        ld hl,(v_place)
        ld de,-COLS - 1
        add hl,de
        ld (v_cell0),hl
        ld a,(v_line0)
        add a,a
        add a,a
        add a,a
.neg_y: add a,28                                ; not-address: the picture's 32, less 4 of margin
        ld (v_y0),a
        ld a,(v_col)
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,32
        sub (ix+3)
        add hl,a
        ld (v_x0),hl
        ld a,(v_ink)
        or a
        jr nz,.own
        ld a,(ix+2)
.own:   ld (v_row),a
        ld l,(ix+4)
        ld h,(ix+5)
        ld (v_seg),hl
        ld l,(ix+6)
        ld h,(ix+7)
        ld (v_num),hl
        ld b,(ix+8)
        ld de,9
        add ix,de
.t:     push bc
        ld a,(v_left)
        or a
        call nz,tile
        ld hl,(v_num)
        inc hl
        ld (v_num),hl
        pop bc
        inc ix
        djnz .t
        ret
neg_y   EQU picture.neg_y

; (IX) = a tile: row and column in the picture, a nibble each; v_num = its number
tile:   dec a
        ld (v_left),a
        ld hl,(v_ap)
        ld a,(ix+0)
        and 0x0F
        swapnib
        ld de,(v_x0)
        add de,a
        ld (hl),e
        inc hl
        ld a,(ix+0)
        and 0xF0
        ld c,a
        ld a,(v_y0)
        add a,c
        ld (hl),a
        inc hl
        ld a,d
        and 1
        ld d,a
        ld a,(v_row)
        or d
        ld (hl),a
        inc hl
        ld a,(v_pat)
        ld e,a
        inc a
        ld (v_pat),a
        srl e
        ld a,0x80
        jr nc,.even
        ld a,0xC0
.even:  ld d,a
        ld a,e
        or 0xC0
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld (v_ap),hl
        ld de,(v_num)
        ld a,e                                  ; page = number / 64
        rlca
        rlca
        and 3
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        add a,PG_LIB
        ld (v_slot1),a
        nextreg 0x51,a
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l                                    ; x 128
        ld a,h
        add a,SLOT1 >> 8
        ld h,a
        ld (v_src),hl
        ld e,c                                  ; two rows of cells a row of tiles, two cells a tile
        ld d,4
        mul d,e
        ld a,(ix+0)
        and 0x0F
        add a,a
        add de,a
        ld hl,(v_cell0)
        add hl,de
        ld (v_cell),hl
        ld hl,(v_seg)
.s:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(v_cell)
        add hl,de
        push hl
        ld de,SITE_LOCAL_LAYER_BACK
        add hl,de
        ld a,(hl)
        pop hl
        cp HIDES
        ld a,SOLID
.neg_back: jr nc,.solid
        ld de,SITE_LOCAL_LAYER_FORE
        add hl,de
        ld a,(hl)
.solid: pop hl
        cp 0xFF
.neg_fore: call nz,cut
        ld de,6
        add hl,de
        ld a,(hl)                               ; the next one's flag
        inc hl
        or a
        jr nz,.s
        ld hl,(v_src)
        ld bc,0x005B                            ; not-address: the patterns' port
        ld a,4
.u:     REPT 32
        outinb
        ENDR
        dec a
        jr nz,.u
        ret
neg_back EQU tile.neg_back
neg_fore EQU tile.neg_fore

; A = the foreground's code there, HL = lines, first line x 2, place in the tile, first pair, pairs, 8 - pairs: only what the
; foreground lets through stays. HL is kept.
cut:    push hl
        ld (v_code),a
        ld de,v_count
        ld bc,6
        ldir
        ld a,(v_src+1)
        cp BUF >> 8
        jr z,.have
        ld hl,(v_src)
        ld de,BUF
        ld (v_src),de
        ld bc,128
        ldir
.have:  ld a,(v_dest)
        add a,BUF & 255
        ld e,a
        ld d,BUF >> 8
        ld a,(v_code)
        cp SOLID
        jr nc,.all
        ld c,a
        push de
        ld e,a
        ld d,17                                 ; not-address: bytes a cell of the foreground
        mul d,e
        ld hl,SITE_LOCAL_FORE_TILES - 2 * 17     ; not-address: the site is code 2
        add hl,de
        pop de
        ld a,(v_line)
        add hl,a
.l:     ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld l,a                                  ; mask 1 and data 0: the figure shows
        ld a,c
        cpl
        and l
        ld l,a
        ld a,(v_first)
        add a,EXPAND >> 8
        ld h,a
        ld a,(v_pairs)
        ld b,a
.b:     ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc h
        djnz .b
        ld a,(v_step)
        add a,e
        ld e,a
        pop hl
        ld a,(v_count)
        dec a
        ld (v_count),a
        jr nz,.l
        pop hl
        ret
.all:   ld a,(v_pairs)
        ld b,a
        xor a
.a:     ld (de),a
        inc e
        djnz .a
        ld a,(v_step)
        add a,e
        ld e,a
        ld hl,v_count
        dec (hl)
        jr nz,.all
        pop hl
        ret

; ---- this pass's sprites on show, all at once
flip:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,HLIST
        ld bc,0x0057                            ; not-address: the attributes' port
        ld a,MOST / 4
.a:     REPT 20
        outinb
        ENDR
        dec a
        jr nz,.a
        nextreg 0x15,SPR_ON
        ret

; pic, place, column, row, flag, map
r_guard1: db 0,0,0,0,0,0,0,0
r_guard2: db 0,0,0,0,0,0,0,1
r_player: db 0,0,0,0,0,0,0,2
maps:   dw SITE_LOCAL_LAYER_GUARD1,SITE_LOCAL_LAYER_GUARD2,SITE_LOCAL_LAYER_PLAYER
cost:   ds 6                                    ; eighths of a line a cell: each map as drawn, turned round (the build stores them)
inks:   ds 8                                    ; ink -> palette row x 16 of a heroine in it, 0 = her own (the build stores them)
T_FRONT EQU 22                                  ; not-address: eighths of a line a cell of the foreground
v_flame1: db 0,0,0
v_flame2: db 0,0,0
v_flames: db 0
v_room: db 0                                    ; not 0: a new room is drawn whole
v_fflag: db 0
v_front: db 0                                   ; 0 none, 1 glider or motorbike with its rider, 2 motorbike standing
v_fronts: db 0
v_fix:  dw 0
v_fplace: dw 0
v_slot1: db 0xFF
v_speed: db 0
v_last: dw 0
v_gone: dw 0
v_time: dw 0
v_lines: dw 0
v_list: dw 0
v_place: dw 0
v_col:  db 0
v_line0: db 0
v_ink:  db 0
v_src:  dw 0
v_cell0: dw 0
v_cell: dw 0
v_seg:  dw 0
v_num:  dw 0
v_ap:   dw 0
v_x0:   dw 0
v_y0:   db 0
v_row:  db 0
v_half: db MOST
v_pat:  db 0
v_left: db 0
v_code: db 0
v_count: db 0                                   ; six bytes in this order: cut copies them
v_line: db 0
v_dest: db 0
v_first: db 0
v_pairs: db 0
v_step: db 0
; the cells under a tile: map offset, lines, first line x 2, place in the tile, first pair of dots, pairs, 8 - pairs, another one follows
s_figure:                                       ; a figure's tile: 2 cells across; 4 lines, 8 lines, 4 lines down
        dw 0
        db 4,8,0,0,4,4,1
        dw 1
        db 4,8,4,0,4,4,1
        dw COLS
        db 8,0,32,0,4,4,1
        dw COLS + 1
        db 8,0,36,0,4,4,1
        dw 2 * COLS
        db 4,0,96,0,4,4,1
        dw 2 * COLS + 1
        db 4,0,100,0,4,4,0
s_cell:                                         ; one cell's: it stands in the middle
        dw 0
        db 4,8,0,2,2,6,1
        dw 1
        db 4,8,2,0,4,4,1
        dw 2
        db 4,8,6,0,2,6,1
        dw COLS
        db 8,0,32,2,2,6,1
        dw COLS + 1
        db 8,0,34,0,4,4,1
        dw COLS + 2
        db 8,0,38,0,2,6,1
        dw 2 * COLS
        db 4,0,96,2,2,6,1
        dw 2 * COLS + 1
        db 4,0,98,0,4,4,1
        dw 2 * COLS + 2
        db 4,0,102,0,2,6,0
; first row in the map, first code, codes, first code without a rider, its look, places of the codes, lists, row, row's first place
front_glider: dw SITE_LOCAL_LAYER_FORE + 5 * COLS
        db 69,29,29,1                           ; not-address: cell codes
        dw t_glider_at,t_glider
        db 5,5 * COLS
front_bike: dw SITE_LOCAL_LAYER_FORE + 10 * COLS
        db 98,39,32,2                           ; not-address: cell codes
        dw t_bike_at,t_bike
        db 10,(10 * COLS) & 255
; made by the build
t_glider_at: ds 29                              ; not-address: a byte a code: rows x 32 + columns into the picture
t_bike_at: ds 39                                ; not-address
t_glider: dw 0
t_bike: dw 0,0
t_flame: ds 24                                  ; red as drawn (3 codes), turned round, yellow as drawn, turned round
t_thing: ds 4 * THING_CODES                     ; as drawn, turned round
PICS    EQU 39                                  ; not-address: pictures of the three figure maps
t_pics: ds PIC * PICS                           ; address, two cells, their sum, list as drawn, list turned round
lists:
code_end:
        ASSERT KEEP + 5 * COLS <= SLOT1

; =============================== start-up, run once by the loader's stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each row: see-through
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld de,PALBYTES
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        dec de
        ld a,d
        or e
        jr nz,.c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the play area alone: 32 x 18 cells
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,143
        ret
PALBYTES EQU 448                                ; not-address: 14 rows of 16 colours, two bytes each
colours: ds PALBYTES                            ; the build stores them
setup_end:

        SAVEBIN "sab2_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "sab2_code.bin",code,code_end-code
        SAVEBIN "sab2_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

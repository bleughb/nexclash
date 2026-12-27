; Saboteur! (Durell 1985, 48K): the ninja, the guard, the dog and what is thrown as hardware sprites over the game's own scenery.
; Engine nexclash/saboteur.py, facts games/saboteur.md; every game address is a SITE_* name (docs/sites/saboteur.json).
; The game draws its play area with one cell compositor: for each marked cell of 30 x 17 it stacks five cell maps (background, player,
; dog, guard, foreground) into one cell and writes it. Here the three figure layers' JR Z (empty cell) are JR: the compositor draws the
; scenery alone, and behind it the figures of the pass go on show as ready-made pictures (pages of the .nex), cut where the
; foreground stands before them; the time their cells took in the original is waited out. Room change, menu and last page: sprites off.
; The game runs with interrupts off at every one of these places. Hooks: entries in free bytes of the 48K ROM (alt ROM image), the
; rest in a page of its own at slot 0, with its own stack; the game's RAM holds nothing but the changed operands.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hook, at slot 0
PG_LIB  EQU 28                                  ; not-address: the pictures' tiles, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a tile page stands
COLS    EQU 30                                  ; not-address: cells a map row
CELLS   EQU 510                                 ; not-address: cells of a map
MOST    EQU 64                                  ; not-address: sprites and patterns of a half
SPR_ON  EQU 0x01                                ; not-address: NextReg 0x15: sprites on, in front of the screen
BELOW   EQU 144                                 ; not-address: first line below the play area
LATEST  EQU 300                                 ; not-address: last line at which the change is done before the beam is back
LINES   EQU 312                                 ; not-address: lines of a 48K frame
EXPAND  EQU 0x1800                              ; not-address: 4 x 256: two dots' mask of a line of eight, pair by pair
HLIST   EQU 0x1C00                              ; not-address: 64 x 5 attribute bytes
BUF     EQU 0x1D40                              ; not-address: a tile that is cut
FGMAP   EQU 0x1DC0                              ; not-address: the foreground map with the text's cells in it
FGSIDE  EQU 32                                  ; not-address: bytes more on both sides of it
HSTACK  EQU 0x1800                              ; not-address: the hook's stack, down from here
STACKROOM EQU 64                                ; not-address: bytes
RECS    EQU 6                                   ; not-address: figures at a time: player, three thrown things, dog, guard
        INCLUDE "lib/hlib_speed.asm"

; =============================== entries, in the alt ROM image ===============================
        ORG ROM_ORG
; ---- room change: the figure maps are empty
e_empty: push af
        call hide
        pop af
        jp SITE_LOCAL_COMPOSE_ENTRY
e_menu: push af
        call hide
        pop af
v_menu: ld hl,0                                 ; operand: the game's own, stored by the build
        ret
e_won:  push af
        call hide
        pop af
v_won:  ld hl,0                                 ; operand: the game's own
        ret
hide:   nextreg 0x50,PG_HOOK
neg_hide: nextreg 0x15,0x00
        call h_none
        nextreg 0x50,0xFF
        ret
; ---- the player is stamped: his picture and place, before a room's own code changes them
e_stamp: nextreg 0x50,PG_HOOK
        ld hl,(SITE_LOCAL_PLAYER_POSE)
        ld (v_pose),hl
        ld hl,(SITE_LOCAL_PLAYER_POS)
        ld (v_place),hl
        nextreg 0x50,0xFF
        ld hl,SITE_LOCAL_MAP_LAYER2
        ret
; ---- each pass: the scenery, then the figures
e_comp: call SITE_LOCAL_COMPOSE_ENTRY
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        call h_comp
x_comp: ld sp,(v_sp)
        nextreg 0x50,0xFF
        ret
; ---- the end's text stands in the play area
e_text: nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        call h_text
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        jp SITE_LOCAL_WAIT_ENTRY
rom_end:

; =============================== the hook's page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:   ds 0x38                                 ; not-address: the interrupt's place
        ei
        ret
h_none: push hl                                 ; no figure is on show; AF is the caller's to keep
        ld hl,v_recs + 1
        xor a
.n:     ld (hl),a
        inc l
        inc l
        inc l
        inc l
        ld a,l
        cp (v_recs + 1 + 4 * RECS) & 255
        ld a,0
        jr nz,.n
        pop hl
        ret

h_comp: push af
        push bc
        push de
        push hl
        push iy
        push ix
        HLIB_SPEED_IN_ABC v_speed
        call rline
        ld (v_last),hl
        ld hl,0
        ld (v_gone),hl
        call gather
        ld hl,SITE_LOCAL_MAP_FG
        ld (v_fg),hl
        call draw
        ld a,(v_speed)                          ; sixteenths of a line -> lines, fewer when the game runs at a higher clock
        add a,4
        ld b,a
        ld hl,(v_time)
.s:     srl h
        rr l
        djnz .s
        ld (v_lines),hl
.beam:  call tick                               ; HL = the line now
        ld de,-BELOW
        add hl,de
        ld de,LATEST - BELOW
        or a
        sbc hl,de
        jr c,.now                               ; below the play area
        call over
.neg_beam: jr c,.beam                             ; there is time left: until the beam is there
.now:   call flip
.rest:  call tick
        call over
.neg_time: jr c,.rest
        HLIB_SPEED_OUT_A v_speed
        pop ix
        ld a,(v_turned)                         ; the original's mirror leaves its table in IX
        or a
        jr z,.x
.neg_ix: ld ix,SITE_LOCAL_MIRROR_TABLE
.x:     pop iy
        pop hl
        pop de
        pop bc
        pop af
        ret

h_text: push af
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_ABC v_speed
        ld hl,SITE_LOCAL_MAP_FG - FGSIDE
        ld de,FGMAP
        ld bc,CELLS + 2 * FGSIDE
        ldir
        xor a                                   ; cell code 0 of the foreground: all solid
        ld hl,FGMAP + FGSIDE + 2 * COLS + 7     ; the first line: 15 cells from row 2, column 7
        ld b,15
.a:     ld (hl),a
        inc hl
        djnz .a
        ld hl,FGMAP + FGSIDE + 4 * COLS + 5     ; the second: 20 cells from row 4, column 5
        ld b,20
.b:     ld (hl),a
        inc hl
        djnz .b
        ld hl,FGMAP + FGSIDE
.neg_text: ld (v_fg),hl
        call draw
        call flip
        HLIB_SPEED_OUT_A v_speed
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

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

; ---- which figures this pass has: v_recs = (list, place) each, list 0 = none; v_time = the time their cells took
gather: call h_none
        ld hl,0
        ld (v_time),hl
        xor a
        ld (v_turned),a
        ld iy,v_recs
        ld ix,t_player
        ld hl,(v_pose)
        ld de,(v_place)
        ld bc,SITE_LOCAL_MAP_LAYER1
        ld a,(SITE_LOCAL_MIRROR_FLAG1)
        call figure
        ld ix,SITE_LOCAL_THROWN_TABLE
        ld b,3
.t:     push bc
        ld de,4
        add iy,de
.neg_thrown: call thrown
        ld de,7                                 ; not-address: bytes a thing
        add ix,de
        pop bc
        djnz .t
        ld a,(SITE_LOCAL_LAYERS_JUMP)           ; the first pass of a room: the original leaves dog and guard out
        cp SITE_LOCAL_LAYER2_START & 255
.neg_first: ret nz
        ld de,4
        add iy,de
        ld ix,t_dog
        ld hl,(SITE_LOCAL_DOG_POSE)
        ld de,(SITE_LOCAL_DOG_POS)
        ld bc,SITE_LOCAL_MAP_LAYER2
        ld a,(SITE_LOCAL_MIRROR_FLAG2)
        call figure
        ld de,4
        add iy,de
        ld ix,t_guard
        ld hl,(SITE_LOCAL_GUARD_POSE)
        ld de,(SITE_LOCAL_GUARD_POS)
        ld bc,SITE_LOCAL_MAP_LAYER3
        ld a,(SITE_LOCAL_MIRROR_FLAG3)

; HL = its picture's address, DE = place, BC = map, A = mirror flag, IX = the kind's table, IY = record
figure: ld (v_want),hl
        ld (v_pos),de
        ld (v_map),bc
        ld (v_flag),a
.f:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        ret z                                   ; not a picture of the table: the empty one
        ld a,e
        cp l
        jr nz,.n
        ld a,d
        cp h
        jr z,.is
.n:     ld de,6
        add ix,de
        jr .f
.is:    ld l,(ix+2)
        ld h,(ix+3)
        ld a,(v_flag)
        or a
        jr z,.list
        ld l,(ix+4)
        ld h,(ix+5)
.list:  call listed
        ret z
        ld hl,(v_want)                          ; the standing picture has two looks at one address
        jr .n
; HL = the picture's list: on show only when the map holds it (its first cell). Z: on show
listed: push hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld hl,(v_map)
        add hl,de
        ld de,(v_pos)
        add hl,de
        cp (hl)
        pop hl
.neg_there: ret nz
        ld (iy+0),l
.neg_rec: ld (iy+1),h
        ld (iy+2),e
        ld (iy+3),d
        ld hl,(v_time)
        add hl,bc
        ld (v_time),hl
        ld a,(v_flag)
        or a
        jr nz,.y
        inc a
        ld (v_turned),a
.y:     xor a
        ret

; IX = a thrown thing: the player's map holds its cell
thrown: ld a,(ix+0)
        or a
        ret z
        ld e,(ix+1)
        ld d,(ix+2)
        ld (v_pos),de
        ld hl,SITE_LOCAL_MAP_LAYER1
        ld (v_map),hl
        add hl,de
        ld a,(SITE_LOCAL_MIRROR_FLAG1)
        ld (v_flag),a
        ld c,a
        ld a,(hl)
        sub FIRST_THROWN
        cp THROWN
        ret nc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,t_thrown
        add hl,de
        ld a,c
        or a
        jr z,.z
        inc hl
        inc hl
.z:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr listed

; ---- the sprites of the records: list and patterns, into the half that is not on show
draw:   ld a,(v_half)
.neg_half: xor MOST
        ld (v_half),a
        ld (v_pat),a
        rrca                                    ; two patterns a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; from here on the patterns follow each other
        ld iy,HLIST
        ld a,MOST
        ld (v_left),a
        ld hl,v_recs
        ld b,RECS
.r:     push bc
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        push hl
        ld a,b
        or a
        jr z,.none
        push bc
        pop ix
        call picture
        call tick
.none:  pop hl
        pop bc
        djnz .r
        nextreg 0x51,0xFF
.neg_off: ld a,(v_left)                           ; the rest of the 64: not on show
        ld de,5
.o:     ld (iy+3),0
        ld (iy+4),0
        ld (iy+0),0
        ld (iy+1),0
        ld (iy+2),0
        add iy,de
        dec a
        jr nz,.o
        ret

; IX = list, DE = place
picture: ld hl,(v_fg)
        add hl,de
        ld (v_cell0),hl
        ld hl,SITE_LOCAL_MAP_BG
        add hl,de
        ld (v_back0),hl
        ex de,hl
        ld de,-COLS
        ld a,-8
.y:     add a,8
        add hl,de
        jr c,.y
.neg_y: ld (v_y),a
        ld a,l
        add a,COLS
        add a,a
        add a,a
        add a,a
        ld (v_x),a
        ld a,(ix+5)
        ld (v_row),a
        cp 0x10                                 ; not-address: palette rows of guard and dog: 0x10, 0x20
        jr c,.own
        cp 0x30                                 ; not-address: the first thrown thing's
        ccf
.own:   sbc a,a
.neg_back: ld (v_own),a
        ld l,(ix+6)
        ld h,(ix+7)
        ld (v_seg),hl
        ld b,(ix+8)
        ld de,9
        add ix,de
.t:     push bc
        call tile
        pop bc
        ld de,6
        add ix,de
        djnz .t
        ret

; IX = a tile: x and y from the picture's cell, first cell (offset in the map), number; IY = the next sprite
tile:   ld a,(v_x)
        add a,(ix+0)
        ld (iy+0),a
        ld a,(v_row)
        adc a,0
        ld (iy+2),a
        ld a,(v_y)
        add a,(ix+1)
        ld (iy+1),a
        ld a,(v_pat)
        ld e,a
        inc a
        ld (v_pat),a
        srl e
        ld a,0x80
        jr nc,.even
        ld a,0xC0
.even:  ld (iy+4),a
        ld a,e
        or 0xC0
        ld (iy+3),a
        ld de,5
        add iy,de
        ld hl,v_left
        dec (hl)
        ld e,(ix+4)
        ld a,e                                  ; page = number / 64
        rlca
        rlca
        and 3
        ld l,a
        ld a,(ix+5)
        add a,a
        add a,a
        or l
        add a,PG_LIB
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
        ld hl,(v_cell0)
        ld e,(ix+2)
        ld d,(ix+3)
        add hl,de
        ld (v_cell),hl
        ld hl,(v_back0)
        add hl,de
        ld (v_back),hl
        ld hl,(v_seg)
.s:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld a,(v_own)
        or a
        jr z,.front
        ld hl,(v_back)                          ; where the background's code is 0xFF the original leaves layer 1 out
        add hl,de
        ld a,(hl)
        inc a
        jr z,.solid
.front: ld hl,(v_cell)
        add hl,de
        ld a,(hl)
.solid: pop hl
        cp 0xFF
.neg_front: call nz,cut                             ; code 0 of the foreground: all solid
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
.have:  ld a,(v_code)
        ld e,a
        ld d,17                                 ; not-address: bytes a cell of the foreground
        mul d,e
        ld hl,SITE_LOCAL_GFX_FG
        add hl,de
        ld a,(v_line)
        add hl,a
        ld a,(v_dest)
        add a,BUF & 255
        ld e,a
        ld d,BUF >> 8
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

        ALIGN 32
v_recs: ds 4 * RECS                             ; (list, place) x 6
v_sp:   dw 0
v_pose: dw 0
v_place: dw 0
v_speed: db 0
v_turned: db 0
v_last: dw 0
v_gone: dw 0
v_time: dw 0
v_lines: dw 0
v_fg:   dw 0
v_want: dw 0
v_pos:  dw 0
v_map:  dw 0
v_src:  dw 0
v_cell0: dw 0
v_cell: dw 0
v_seg:  dw 0
v_back0: dw 0
v_back: dw 0
v_own:  db 0                                   ; not 0: of layer 1
v_flag: db 0
v_half: db MOST
v_pat:  db 0
v_left: db 0
v_x:    db 0
v_y:    db 0
v_row:  db 0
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
s_thrown:                                       ; a thrown thing's: its cell in the middle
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
FIRST_THROWN EQU 200                            ; not-address: cell code
THROWN  EQU 20                                  ; not-address: codes
; made by the build: tables of (picture's address, list mirrored, list as drawn), 0 behind the last; then the lists
t_player: ds 6 * 14 + 2
t_guard: ds 6 * 15 + 2
t_dog:  ds 6 * 5 + 2
t_thrown: ds 4 * THROWN                         ; (list mirrored, list as drawn)
lists:
code_end:
        ASSERT FGMAP + CELLS + 2 * FGSIDE <= SLOT1
; places the broken builds of the tests write to
neg_beam EQU h_comp.neg_beam
neg_time EQU h_comp.neg_time
neg_ix EQU h_comp.neg_ix
neg_text EQU h_text.neg_text
neg_thrown EQU gather.neg_thrown
neg_first EQU gather.neg_first
neg_there EQU listed.neg_there
neg_rec EQU listed.neg_rec
neg_half EQU draw.neg_half
neg_off EQU draw.neg_off
neg_back EQU picture.neg_back
neg_y EQU picture.neg_y
neg_front EQU tile.neg_front

; =============================== start-up, run once by the loader's stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each row: see-through
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld b,PALBYTES
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,8                          ; the play area alone: 30 x 17 cells from column 1, row 1
        nextreg 0x19,247
        nextreg 0x19,8
        nextreg 0x19,143
        ret
PALBYTES EQU 192                                ; not-address: 6 rows of 16 colours, two bytes each
colours: ds PALBYTES                            ; the build stores them
setup_end:

        SAVEBIN "sab_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "sab_code.bin",code,code_end-code
        SAVEBIN "sab_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

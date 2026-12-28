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
PG_LIST EQU 27                                  ; not-address: the pictures' lists, at slot 1
PG_PLANE EQU 38                                 ; not-address: each tile's dots with one more on every side: body, figure
PLANE   EQU 54                                  ; not-address: bytes a plane: 18 lines of 18 dots
LISTMAX EQU 9 + 6 * 16                          ; not-address: a picture's list at most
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
OWEMOST EQU 3 * LINES                           ; not-address: lines of work that may stand open at most
KFAST   EQU 108                                 ; not-address: sixteenths: the compositor's time at the game's clock over its time at 28 MHz
KQUICK  EQU 132                                 ; not-address: the same where the core reads at 28 MHz without a wait (3.03)
PROBES  EQU 2000                                ; not-address: turns of the start-up's timing loop
QUICK   EQU 103                                 ; not-address: lines: under them the core has no read wait (about 91 without, 115 with)
MANY    EQU 170                                 ; not-address: marked cells from which it runs at the game's clock (at 28 MHz over a frame: lines lost)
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
        push hl
        ld hl,0
        ld (v_debt),hl                          ; a new screen: nothing open
        pop hl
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
e_comp: nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        call h_open
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        call SITE_LOCAL_COMPOSE_ENTRY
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

; before the compositor: 28 MHz (the game's speed where so many cells are marked that it would take over a frame), and the
; video line it starts on
h_open: push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC v_speed
        ld a,(v_kfast)
        or a
        call z,probe                            ; the first pass of all
        ld hl,SITE_LOCAL_MAP_DIRTY
        ld a,(v_kfast)
        ld c,a
        ld a,-MANY                              ; a cell's mark is 0 or 1: carry at the MANYth
        ld b,CELLS / 2
.c:     add a,(hl)
        jr c,.many
        inc hl
        add a,(hl)
        jr c,.many
        inc hl
        djnz .c
        ld a,(v_speed)                          ; a game already at 28 MHz: the line count is its own time
        cp 3
        jr nz,.set
        ld c,16 << 3                            ; (the sum is divided by 8 below, as the game runs)
        jr .set
.many:  ld a,(v_speed)
        nextreg 0x07,a
        ld c,16                                 ; not-address: sixteenths: its own time, times 2 a step of the game's clock
        or a
        jr z,.set
        ld b,a
.d:     sla c
        djnz .d
.set:   ld a,c
        ld (v_k16),a
        call rline
        ld (v_last),hl
        ld hl,0
        ld (v_gone),hl
        pop hl
        pop de
        pop bc
        pop af
        ret

; does the core wait on reads at 28 MHz (3.02) or not (3.03)? A fixed loop, timed by the video line, says so
probe:  call rline
        ld (v_last),hl
        ld de,PROBES
        ld hl,probe
.p:     REPT 8
        ld a,(hl)
        ENDR
        dec de
        ld a,d
        or e
        jr nz,.p
        ld hl,0
        ld (v_gone),hl
        call tick
        ld hl,(v_gone)
        ld de,QUICK
        or a
        sbc hl,de
        ld a,KFAST
        jr nc,.kept
        ld a,KQUICK
.kept:  ld (v_kfast),a
        ret

h_comp: push af
        push bc
        push de
        push hl
        push iy
        push ix
        call tick                               ; the compositor's lines
        ld hl,(v_gone)
        nextreg 0x07,3
        ld (v_comp),hl
        call gather
        ld a,(v_k16)                            ; v_time += compositor's lines x K: its time at the game's clock, in sixteenths
        ld e,a
        ld a,(v_comp)
        ld d,a
        mul d,e
        ld hl,(v_time)
        add hl,de
        ld a,(v_comp + 1)
        ld d,a
        ld a,(v_k16)
        ld e,a
        mul d,e
        ld a,h
        add a,e
        ld h,a
        ld (v_time),hl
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
        ; the hook's own work can be longer than the figures' time (a covered figure is trimmed): what it ran over is taken from
        ; the next passes' waits, with one line a pass for the entry itself
.neg_debt: ld de,(v_debt)
        ld a,8                                  ; the entry and the count of the marks: about 8 lines
        add de,a
        or a
        sbc hl,de
        ld de,0
        jr nc,.paid
        xor a                                   ; not all paid: -HL lines stay open
        sub l
        ld e,a
        sbc a,a
        sub h
        ld d,a
        ld hl,0
.paid:  ld (v_debt),de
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
        ld hl,(v_gone)                          ; how far past the time: open for the next pass
        ld de,(v_lines)
        or a
        sbc hl,de
        jr c,.kept
        ld de,(v_debt)
        add hl,de
        ld de,OWEMOST
        or a
        sbc hl,de
        add hl,de                               ; carry: under the most
        jr c,.low
        ex de,hl
.low:   ld (v_debt),hl
.kept:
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
        nextreg 0x51,PG_LIST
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
picture: nextreg 0x51,PG_LIST                   ; its list stays at hand while the tiles' pages change
        ld (v_at),de
        push de
        push ix
        pop hl
        ld de,v_list
        ld bc,LISTMAX
        ldir
        ld ix,v_list
        pop de
        ld hl,(v_fg)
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
        ld (v_col),a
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
        call covers
        ld de,9
        add ix,de
.t:     push bc
        call tile
        pop bc
        ld de,6
        add ix,de
        djnz .t
        ret

; does anything stand before the picture's own cells (6 x 7, a dog's 4 x 3, a thrown thing's one: no body dot is outside them)?
; v_covers not 0: it may. IX = the list. B is kept.
covers: push bc
        xor a
        ld (v_covers),a
        ld bc,0x0706                            ; not-address: rows, cells
        ld a,(ix+5)
        cp 0x20                                 ; not-address: the dog's palette row
        jr c,.s
        ld bc,0x0304                            ; not-address
        jr z,.s
        ld bc,0x0101                            ; not-address
.s:     ld (v_size),bc
        ld hl,(v_back0)
        ld de,(v_cell0)
.r:     push bc
        push de
        push hl
        ld b,c
.c:     ld a,(de)
        inc a
        jr nz,.yes
        ld a,(v_own)
        or a
        jr z,.n
        ld a,(hl)
        inc a
        jr z,.yes
.n:     inc de
        inc hl
        djnz .c
        pop hl
        ld bc,COLS
        add hl,bc
        pop de
        ex de,hl
        add hl,bc
        ex de,hl
        pop bc
        djnz .r
        pop bc
        ret
.yes:   pop hl
        pop de
        pop bc
        ld a,1
        ld (v_covers),a
        call block
        pop bc
        ret

; what lets through of the picture's own cells: v_cov, a bit a cell that does not (byte = row + 1, bit = column + 2), and the
; block of see-through bits, 8 bytes a line (row + 1) x 8 + line, column + 2. Other bytes of it meet no body dot.
block:  ld hl,v_cov
        ld b,9
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        ld hl,(v_at)
        ld (v_o),hl
        ld hl,v_cov + 1
        ld (v_covp),hl
        ld hl,w_block + 64 + 2
        ld (v_dst),hl
        ld a,(v_size + 1)
        ld b,a
.r:     push bc
        ld a,(v_col)
        ld (v_x1),a
        ld a,(v_size)
        ld b,a
        ld c,0x04                               ; not-address: the bit of column 0
        ld hl,(v_o)
        ld de,(v_dst)
.c:     push hl                                 ; the cell's place in the map
        ld a,(v_x1)
        cp COLS
        jr nc,.free
        inc a
        ld (v_x1),a
        push de
        ld de,-CELLS
        add hl,de
        pop de
        jr c,.free
        pop hl
        push hl
        ld a,(v_own)
        or a
        jr z,.fg
        push de
        ld de,SITE_LOCAL_MAP_BG
        add hl,de
        pop de
        ld a,(hl)
        pop hl
        push hl
        inc a
        ld a,0
        jr z,.got
.fg:    push de
        ld de,(v_fg)
        add hl,de
        pop de
        ld a,(hl)
.got:   cp 0xFF
        jr z,.open
        push de
        ld e,a
        ld hl,(v_covp)
        ld a,(hl)
        or c
        ld (hl),a
        ld d,17                                 ; not-address: bytes a cell of the foreground
        mul d,e
        ld hl,SITE_LOCAL_GFX_FG
        add hl,de
        pop de
        push de
        push bc
        ld b,8
.g:     ld a,(hl)
        inc hl
        ld c,a
        ld a,(hl)
        inc hl
        cpl
        and c
        ld (de),a
        ld a,8
        add de,a
        djnz .g
        pop bc
        pop de
        jr .next
.free:  ld a,0xFF
.open:  ld h,d
        ld l,e
        push de
        ld de,8
        REPT 7
        ld (hl),a
        add hl,de
        ENDR
        ld (hl),a
        pop de
.next:  inc e
        pop hl
        inc hl
        sla c
        djnz .c
        ld hl,(v_o)
        ld a,COLS
        add hl,a
        ld (v_o),hl
        ld hl,(v_dst)
        ld a,64
        add hl,a
        ld (v_dst),hl
        ld hl,v_covp
        inc (hl)
        pop bc
        dec b
        jp nz,.r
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
.neg_trim: call trim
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

; ---- a covered part takes its outline and inside with it: a dot of them beside a covered dot of the figure stays only when it
; touches a body dot that is on show. IX = the tile, cut in the buffer or not. Its planes are 18 lines of 3 bytes (the tile with one
; dot more on every side): at 0 the dots that count when covered (the body's, and those beside an outline dot that touches no body),
; then 12 bits: which of the cells left, first, second and right of its 3 rows hold such dots; at 64 the body's dots.
trim:   ld a,(v_covers)
        or a
        ret z
        ld a,(ix+4)                             ; its planes at hand, in the tiles' slot: as the tile itself is found
        ld e,a
        and 63
        ld d,a
        ld a,e
        ld e,0
        srl d
        rr e                                    ; x 128
        rlca
        rlca
        and 3
        ld c,a
        ld a,(ix+5)
        add a,a
        add a,a
        or c
        add a,PG_PLANE
        ld c,a                                  ; the page
        ld a,c
        nextreg 0x51,a
        ld hl,SLOT1
        add hl,de
        ld (v_planes),hl
        ld a,54
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = cells with body dots
        ld a,d
        or e
        jp z,.out
        ld (v_cells),de
        ld a,(ix+1)                             ; 36 + 16 a tile down
        sub 36
        ld c,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl                               ; 128 a tile down
        ld a,(ix+0)                             ; 32 + 16 a tile across (a thrown thing's: 36)
        sub 32
        rrca
        rrca
        rrca
        and 31
        ld b,a                                  ; 2 a tile across
        add hl,a
        ld de,w_block + 3 * 8                   ; line 3 of the row above the tile's
        add hl,de
        ld (v_line0),hl
        ld a,c                                  ; do any of its cells with body dots cover? (v_cov byte = row + 1)
        rrca
        rrca
        rrca
        and 31
        ld hl,v_cov
        add hl,a
        ld d,0
        ld e,(hl)
        inc hl
        bsrl de,b
        ld a,(v_cells)
        and e
        and 15
        ld c,a
        ld d,0
        ld e,(hl)
        inc hl
        bsrl de,b
        ld a,(v_cells)
        swapnib
        and e
        and 15
        or c
        ld c,a
        ld d,0
        ld e,(hl)
        bsrl de,b
        ld a,(v_cells + 1)
        and e
        and 15
        or c
        jp z,.out                               ; nothing near its body covers
        ; each line of 18: what is covered of the figure (w_hid) and what shows of its body (w_vis)
        exx                                     ; the game's other registers are its own
        push bc
        push de
        push hl
        exx
        ld a,(v_seg)
        sub s_thrown & 255
        ld (v_kind),a                           ; 0: a thrown thing's
        exx
        ld hl,(v_planes)
        ld de,w_hid
        ld c,0                                  ; not 0: something is covered
        exx
        ld hl,(v_line0)                         ; the block's line above the tile's first
        ld c,18
.l:     exx
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or (hl)
        jr nz,.fig
        ld (de),a                               ; no such dot on this line
        set 6,e
        ld (de),a
        inc e
        ld (de),a
        res 6,e
        ld (de),a
        inc e
        ld (de),a
        set 6,e
        ld (de),a
        res 6,e
        inc e
        inc l
        exx
        ld a,8
        add hl,a
        jp .ln
.fig:   dec l
        dec l
        exx
        ld a,(v_kind)
        or a
        jr z,.thrown
        ld a,(hl)                               ; 18 dots from the last of the cell on the left
        rra
        inc hl
        ld a,(hl)
        rra
        ld (v_t + 1),a
        inc hl
        ld a,(hl)
        rra
        ld (v_t),a
        inc hl
        ld a,(hl)
        rra
        inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        jr .t
.thrown: inc hl                                 ; a thrown thing's: from dot 3 of the cell left of it
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld d,b
        inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        ex de,hl
        REPT 3
        add a,a
        adc hl,hl
        ENDR
        ex de,hl
        ld (v_t),de                             ; (high byte the first)
; see-through ixh, ixl, a
.t:     exx
        ld b,a
        inc l
        inc l
        inc e
        inc e
        set 6,l                                 ; the body's plane, 64 bytes on
        set 6,e
        and (hl)
        ld (de),a
        res 6,e
        res 6,l
        ld a,b
        cpl
        and (hl)
        ld (de),a
        or c
        ld c,a
        dec l
        dec e
        ld a,(v_t)
        ld b,a
        set 6,l
        and (hl)
        res 6,l
        set 6,e
        ld (de),a
        res 6,e
        ld a,b
        cpl
        and (hl)
        ld (de),a
        or c
        ld c,a
        dec l
        dec e
        ld a,(v_t + 1)
        ld b,a
        set 6,l
        and (hl)
        res 6,l
        set 6,e
        ld (de),a
        res 6,e
        ld a,b
        cpl
        and (hl)
        ld (de),a
        or c
        ld c,a
        inc e
        inc e
        inc e
        inc l
        inc l
        inc l
        exx
.ln:    dec c
        jp nz,.l
        call .page                              ; the tile's page back at slot 1
        exx
        ld a,c
        pop hl
        pop de
        pop bc
        exx
        or a
        ret z                                   ; no body dot of the tile is covered
        ld a,(v_src+1)
        cp BUF >> 8
        jr z,.have
        ld hl,(v_src)
        ld de,BUF
        ld (v_src),de
        ld bc,128
        ldir
.have:  xor a
.y:     ld (v_r),a
        ld e,a
        add a,a
        add a,e
        add a,w_hid & 255
        ld l,a
        ld h,WORK >> 8
        call spread
        jr z,.yn
        ld (v_k),de                             ; beside what is covered: e = left, d = middle, c = right
        ld a,c
        ld (v_k + 2),a
        ld a,(v_r)
        ld e,a
        add a,a
        add a,e
        add a,w_vis & 255
        ld l,a
        ld h,WORK >> 8
        call spread
        ld hl,v_k                               ; ... and not beside a body dot on show
        ld a,e
        cpl
        and (hl)
        ld b,a
        inc hl
        ld a,d
        cpl
        and (hl)
        ld d,a
        inc hl
        ld a,c
        cpl
        and (hl)
        add a,a                                 ; dots 0..15 of the 18 -> b, c
        ld a,d
        rla
        ld c,a
        ld a,b
        rla
        ld b,a
        ld a,(v_r)
        add a,a
        add a,a
        add a,a
        add a,BUF & 255
        ld e,a
        ld d,BUF >> 8
        ld a,b
        call clear
        ld a,e
        add a,4
        ld e,a
        ld a,c
        call clear
.yn:    ld a,(v_r)
        inc a
        cp 16
        jp c,.y
        ret
.out:                                           ; (nothing to trim: the tile's page back)
.page:  ld a,(ix+4)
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
        ret

; HL = three lines of three bytes -> e, d, c = all of them together and one dot to each side. Z: nothing
spread: ld a,(hl)
        inc l
        ld d,(hl)
        inc l
        ld c,(hl)
        inc l
        REPT 2
        or (hl)
        inc l
        ld e,a
        ld a,d
        or (hl)
        inc l
        ld d,a
        ld a,c
        or (hl)
        inc l
        ld c,a
        ld a,e
        ENDR
        ld e,a
        or d
        or c
        ret z
        ld b,e                                  ; to the right
        ld h,d
        ld l,c
        srl b
        rr h
        rr l
        ld a,b
        or e
        ld b,a
        ld a,h
        or d
        ld h,a
        ld a,l
        or c
        ld l,a
        sla c                                   ; to the left
        rl d
        rl e
        ld a,l
        or c
        ld c,a
        ld a,h
        or d
        ld d,a
        ld a,b
        or e
        ld e,a
        or 1                                    ; NZ
        ret

; A = the dots that go of eight (bit 7 the left one), DE = their four bytes in the buffer; DE kept
clear:  or a
        ret z
        cpl
        ld l,a
        ld h,EXPAND >> 8
        push de
        REPT 4
        ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc h
        ENDR
        pop de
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
v_at:   dw 0                                    ; the picture's place in the maps
v_col:  db 0                                    ; and its column
v_r:    db 0
v_kind: db 0
v_covers: db 0
v_cells: dw 0
v_size: dw 0                                    ; the picture's cells across, down
v_line0: dw 0
v_o:    dw 0
v_covp: dw 0
v_dst:  dw 0
v_x1:   db 0
v_t:    dw 0
v_k:    ds 3
v_planes: dw 0
v_bp:   dw 0
v_list: ds LISTMAX
        ALIGN 256
WORK:
v_cov:  ds 128
w_hid:  ds 64                                   ; 18 lines x 3 bytes
w_vis:  ds 64                                   ; ... 64 further on (bit 6)
w_block: ds 72 * 8 + 8                          ; see-through bits: (row + 1) x 8 + line, column + 2
v_sp:   dw 0
v_pose: dw 0
v_place: dw 0
v_speed: db 0
v_turned: db 0
v_last: dw 0
v_gone: dw 0
v_time: dw 0
v_comp: dw 0                                    ; lines the compositor took
v_k16:  db 0                                    ; what one of them is at the game's clock, sixteenths
v_kfast: db 0                                   ; ... at 28 MHz on this machine: set at the first pass
v_debt: dw 0                                    ; lines of work not yet taken from a wait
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
neg_debt EQU h_comp.neg_debt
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
neg_trim EQU tile.neg_trim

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

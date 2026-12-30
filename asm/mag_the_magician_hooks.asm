; Mag the Magician (Radastan, 2017, 48K) - the player and the creatures as hardware sprites that glide (games/mag_the_magician.md).
; Every game address is a SITE_* name (docs/sites/mag_the_magician.json), hardware values are HW_*.
; The game draws every figure as an opaque tile of 16 x 16 dots, 8 dots further once in 4 frames. Here:
; - e_ply, e_one, e_two (over CALL tile.draw): the figure's tile is not drawn; its sprite gets the new place and picture. The game
;   has put the scenery back itself before it draws a figure, so the screen holds the bare room.
; - e_tile (the same CALL where a room is drawn): a sprite whose cells are drawn over goes; a creature's first picture is a tile of
;   the room: an empty tile is drawn and its sprite comes.
; - e_isr (ROM 0x0038): once a frame, above the picture, every sprite goes on towards its place, 2 dots, and is written.
; - e_fade: the screen fades through the inks: the sprites' colours too.
; The stubs live in alt ROM image 1, the work in a page of its own, mapped into slot 6 inside a hook only. Interrupts stay on.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HPAGE   EQU 25          ; not-address: Next page of the hooks' code and variables
GAMEP6  EQU 0           ; not-address: the game's own page in slot 6
PATPAGE EQU 26          ; not-address: Next page of the patterns, 128 bytes each
NPIC    EQU 10          ; pictures: the player's four, three creatures of two each
NPAT    EQU NPIC*4
STEP    EQU 2           ; dots a frame: a step of 8 dots takes the game 4 frames
TILE    EQU 36          ; bytes of a tile
NENT    EQU 3           ; the player, the room's two creatures: the higher in front, as the game draws them
; a record, 16 bytes
E_ON    EQU 0           ; on show
E_X     EQU 1           ; where the sprite is, dots
E_Y     EQU 2
E_GX    EQU 3           ; where it goes
E_GY    EQU 4
E_PAT   EQU 5           ; its first pattern
E_PAL   EQU 6           ; palette offset << 4
E_DIRTY EQU 7           ; to be written
E_SPR   EQU 8           ; its first hardware sprite
; the time a tile takes the game, given back at 3.5 MHz: turns of 13 T
W_FIG   EQU 65          ; a figure not drawn
W_TILE  EQU 47          ; a tile drawn at 28 MHz, less this frame's share of the interrupt

        ORG 0x386E
; R goes back as the original leaves it: read at the start, then plus a hook's own constant (K_*, modulo 128; the verify compares it).
K_TILE  EQU 37                  ; not-address: modulo 128
K_FADE  EQU 117                  ; not-address: the same
K_ISR   EQU 112                  ; not-address: the same

; ---- once a frame: JP from ROM 0x0038 over PUSH AF / PUSH HL / LD HL,(FRAMES) -----------------------------------------------
; It may come inside another hook: the page in slot 6 and the selected register go back as they were.
e_isr:  push af
        push hl
        push bc
        push de
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld a,r
        push af
        ld a,0x56               ; not-address: a register's number
        out (c),a
        inc b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x56,HPAGE
        call p_isr
        HLIB_SPEED_OUT_SP
        pop af
        nextreg 0x56,a
        pop af
        ld l,a
        add a,K_ISR
        xor l
        and 0x7F
        xor l
        ld r,a
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        pop de
        pop bc
        ld hl,(HW_FRAMES)
        jp 0x003D

; ---- CALL over CALL tile.draw: on the stack the return, row, column, the picture's address; every register is the routine's to
; change, and goes back as it leaves it ---------------------------------------------------------------------------------------
e_ply:  ld e,0
        jr hook
e_one:  ld e,1
        jr hook
e_two:  ld e,2
        jr hook
e_tile: ld e,3
        jr hook                 ; as many fetches as the others
hook:   ld a,r
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x56,HPAGE
        ld hl,6
        add hl,sp
        call p_work             ; -> E = turns to wait, Z: nothing to draw, else BC = row, HL = the tile, D = column
        nextreg 0x56,GAMEP6
        jr z,.none
        push de
        ld e,d
        ld d,0
        push hl
        push de
        push bc
        call SITE_LOCAL_TILE_DRAW
        pop bc
        pop bc
        pop bc
        pop de
.none:  HLIB_SPEED_OUT_SP
        ld b,e
.w:     djnz .w
; the registers as tile.draw leaves them: DE behind the last colour cell, HL behind the tile, BC = 0x00EB, AF from its last LDI
        ld hl,4
        add hl,sp
        ld b,(hl)               ; row
        ld a,b
        rrca
        rrca
        rrca
        ld d,a
        and 0xE0
        inc hl
        inc hl
        or (hl)
        ld e,a
        ld a,d
        and 3
        or high HW_ATTR
        ld d,a
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld h,(hl)
        ld l,c
        pop af
        ld c,a
        ld a,b
        and 7
        cp 7                    ; the lower half in the next third: three instructions more
        ld a,K_TILE
        jr nz,.r
        add a,3
.r:     add a,c
        xor c
        and 0x7F
        xor c
        ld r,a
        ld bc,TILE - 1
        add hl,bc
        ex de,hl
        ld bc,32                ; not-address: a row of colour cells
        add hl,bc
        ex de,hl
        ld a,d
        inc de
        inc de
        push de
        push de
        ex de,hl
        ld hl,0
        add hl,sp
        ex de,hl
        ld bc,0x00EC            ; not-address: what is left of its counter, and one
        or a
        ldi                     ; the last colour, onto the stack: for the flags
        inc sp
        inc sp
        pop de
        ret

; ---- CALL over LD HL,ATTR: the next of the fade's 16 steps begins, B = steps left; every register kept ----------------------
e_fade: push af
        push bc
        push de
        ld e,b
        ld a,r
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x56,HPAGE
        call p_fade
        nextreg 0x56,GAMEP6
        HLIB_SPEED_OUT_SP
        pop af
        ld l,a
        add a,K_FADE
        xor l
        and 0x7F
        xor l
        ld r,a
        pop de
        pop bc
        pop af
        ld hl,HW_ATTR
        ret
rom_end:

; ==== the hooks' page, slot 6 =============================================================================================
        ORG 0xC000              ; not-address: the hooks' own page, slot 6
page:
v_ent:
        DUP NENT
        ds E_SPR
        db 4 * (($ - v_ent) / 16)
        ds 7
        EDUP
v_busy: db 0                    ; a hook is at the records: the interrupt lets them be
v_glide: db 1                   ; 0: whole steps, as in the original (an option of the build)
v_level: db 0                   ; the fade's step the sprites' colours stand at
        ASSERT low v_ent == 0

; ---- once a frame -----------------------------------------------------------------------------------------------------------
p_isr:  ld a,(v_busy)
        or a
        ret nz
        ld hl,(v_ent + E_ON)
        ld a,(v_ent + 16 + E_ON)
        or l
        ld l,a
        ld a,(v_ent + 32 + E_ON)
        or l
        ret z
        push ix
        ld ix,v_ent
.e:     ld a,(ix+E_ON)
        or a
        jr z,.n
        ld a,(ix+E_X)
        ld l,(ix+E_GX)
        call toward
        ld (ix+E_X),a
        ld a,(ix+E_Y)
        ld l,(ix+E_GY)
        call toward
        ld (ix+E_Y),a
        ld a,(ix+E_DIRTY)
        or a
        call nz,show
.n:     ld de,16
        add ix,de
        ld a,ixl
        cp low (v_ent + NENT*16)
        jr nz,.e
        pop ix
        ret
; A = the place, L = the goal -> A = STEP nearer
toward: cp l
        ret z
        ld (ix+E_DIRTY),a       ; never 0: the room begins at 32, 48
        jr c,.up
        sub STEP
        ret
.up:    add a,STEP
        ret

; the record's four sprites: the picture stands 8 dots right and down in a box of 32 x 32
show:   ld (ix+E_DIRTY),0
        ld d,(ix+E_PAT)
        ld b,(ix+E_SPR)
        ld a,(ix+E_Y)
        add a,32 - 8
        ld l,a
        call .two
        ld a,l
        add a,16
        ld l,a
.two:   ld a,(ix+E_X)
        add a,32 - 8
        call .one
        ld a,(ix+E_X)
        add a,32 + 8
.one:   ld h,a
        ld a,b
        nextreg 0x34,a
        ld a,h
        nextreg 0x35,a
        ld a,l
        nextreg 0x36,a
        ld a,(ix+E_PAL)
        nextreg 0x37,a
        ld a,d
        rrca
        and 0x80
        rrca
        or 0x80                 ; 4 bits a dot, the odd half of the slot
        nextreg 0x39,a
        ld a,d
        srl a
        or 0xC0
        nextreg 0x38,a
        inc d
        inc b
        ret

; its sprites go, at once
hide:   ld a,1
        ld (v_busy),a
        xor a
        ld (ix+E_ON),a
        ld a,(ix+E_SPR)
        ld b,4
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        xor a
        ld (v_busy),a
        ret

; ---- a tile is asked for: E = who (0 player, 1, 2 the creatures, 3 a room's tile), HL = the place of row, column, address on the stack
p_work: push ix
        ld d,(hl)               ; row
        inc hl
        inc hl
        ld c,(hl)               ; column
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,e
        cp 3
        jr z,tile
        call picture
        call place
        pop ix
        ld e,W_FIG
        xor a
        ret
; HL = the picture's address -> B = its number
picture:
        push de
        push hl
        ld de,SITE_LOCAL_TILES
        ld b,0
        or a
        sbc hl,de
        jr c,.p                 ; the player's four lie before the tiles
        pop hl
        push hl
        ld de,SITE_LOCAL_TILES + 58*TILE
        ld b,4
        or a
        sbc hl,de
        jr .c
.p:     pop hl
        push hl
        ld de,SITE_LOCAL_PLAYER_PICTURES
        or a
        sbc hl,de
.c:     ld a,l
.l:     sub TILE
        jr c,.d
        inc b
        jr .l
.d:     pop hl
        pop de
        ret

; a room's tile, D row, C column, HL = the tile
tile:   ld ix,v_ent
.e:     ld a,(ix+E_ON)
        or a
        jr z,.n
        ld a,(ix+E_GY)
        rrca
        rrca
        rrca
        sub d
        inc a
        cp 3
        jr nc,.n
        ld a,(ix+E_GX)
        rrca
        rrca
        rrca
        sub c
        inc a
        cp 3
        call c,hide
.n:     ld a,ixl
        add a,16
        ld ixl,a
        cp low (v_ent + NENT*16)
        jr nz,.e
        push hl
        push de
        ld de,SITE_LOCAL_TILES + 58*TILE
        or a
        sbc hl,de
        jr c,.no
        ld de,6*TILE
        sbc hl,de
        jr nc,.no
        pop de
        ld a,(SITE_LOCAL_VAR_ONE_WAY)
        or a
        jr z,.two
        ld hl,(SITE_LOCAL_VAR_ONE_ROW)          ; row, column behind it
        ld a,l
        cp d
        jr nz,.two
        ld a,h
        cp c
        ld e,1
        jr z,.is
.two:   ld a,(SITE_LOCAL_VAR_TWO_WAY)
        or a
        jr z,.none
        ld hl,(SITE_LOCAL_VAR_TWO_ROW)
        ld a,l
        cp d
        jr nz,.none
        ld a,h
        cp c
        ld e,2
        jr nz,.none
.is:    ld a,e                                  ; the last room's creature may still stand where nothing is drawn over it yet
        swapnib
        ld ixl,a
        ld (ix+E_ON),0
        pop hl
        call picture
        call place
        ld hl,SITE_LOCAL_TILES                  ; the empty tile
        jr .out
.no:    pop de
.none:  pop hl
.out:   pop ix
        ld b,0
        ld a,c
        ld c,d
        ld d,a
        ld e,W_TILE
        or 1                                    ; NZ: draw
        ret

; ---- a new place: E = the record, D = row, C = column, B = the picture's number; C, D kept --------------------------------------
place:  ld a,1
        ld (v_busy),a
        ld a,e
        swapnib
        ld ixh,high v_ent
        ld ixl,a
        push de
        push bc
        ld a,b
        add a,a
        add a,a
        ld (ix+E_PAT),a
        ld a,b
        srl a
        dec a                                   ; 0, 1: the player; 2, 3, 4: a creature each
        jp p,.k
        xor a
.k:     swapnib
        ld (ix+E_PAL),a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a                                  ; D = line, E = dot
        ld a,(ix+E_ON)
        or a
        jr z,.jump
        ld a,(v_glide)
        or a
        jr z,.jump
        ld a,e
        sub (ix+E_GX)
        add a,8
        cp 17
        jr nc,.jump                             ; more than a cell away: not a step
        ld a,d
        sub (ix+E_GY)
        add a,8
        cp 17
        jr nc,.jump
        ld a,(ix+E_GX)                          ; the step before is done
        ld (ix+E_X),a
        ld a,(ix+E_GY)
        ld (ix+E_Y),a
        jr .go
.jump:  ld (ix+E_X),e
        ld (ix+E_Y),d
.go:    ld (ix+E_GX),e
        ld (ix+E_GY),d
        ld (ix+E_DIRTY),1
        ld a,(ix+E_ON)
        or a
        jr nz,.on
        ld a,(v_level)
        or a
        ld b,0
        call nz,colours
        ld (ix+E_ON),1
        call show                               ; new: on show at once
.on:    pop bc
        pop de
        xor a
        ld (v_busy),a
        ret

; ---- the fade: E = steps left, 16 .. 1 ---------------------------------------------------------------------------------------
p_fade: ld a,17
        sub e
        cp 8
        jr z,.off                               ; every ink is black by now
        ret nc
        ld b,a
        jr colours
.off:   push ix
        ld ix,v_ent
        call hide
        ld ix,v_ent + 16                        ; not-address: the next record
        call hide
        ld ix,v_ent + 32                        ; not-address: the last
        call hide
        pop ix
        ret
; the sprites' colours at step B, 0 = whole
colours:
        ld a,b
        ld (v_level),a
        ld d,b
        ld e,64
        mul d,e
        ld hl,t_colours
        add hl,de
        ld b,0
.c:     ld a,b
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc b
        bit 6,b
        jr z,.c
        ret
t_colours:                                      ; 8 steps x 4 kinds x 16 colours, filled in by the build
        ds 8*64
page_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x57,PATPAGE
        ld hl,0xE000            ; not-address: memory slot 7
        ld d,NPAT
.s:     ld bc,128*256 + 0x5B    ; not-address: the sprite pattern port, 128 bytes
        otir
        dec d
        jr nz,.s
        nextreg 0x57,21         ; not-address: the stub's own page
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        bit 6,d
        jr z,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the room, 160 x 128
        nextreg 0x19,48
        nextreg 0x19,207
        nextreg 0x19,32
        nextreg 0x19,159
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
palette: ds 64                  ; filled in by the build: the first 64 of t_colours
setup_end:

        SAVEBIN "mag_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "mag_page.bin",0xC000,page_end-0xC000   ; not-address: the hooks' page
        SAVEBIN "mag_setup.bin",0xD000,setup_end-0xD000 ; not-address: the stub's setup origin

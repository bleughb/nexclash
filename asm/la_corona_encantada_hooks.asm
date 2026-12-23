; La Corona Encantada (Karoshi / Relevo, 48K) - the figures and the coin as hardware sprites (games/la_corona_encantada.md).
; Every game address is a SITE_* name (docs/sites/la_corona_encantada.json); hardware values are HW_* names.
; The game draws up to four masked figures into a back buffer, copies their boxes to the screen and takes them out again.
; The patch:
; - a line of the draw (24 bytes) works out its last byte only and stores nothing: the same length, registers, flags and R, 35 T
;   less. The draw runs on (it is a third of the pass: without it the pass would fall towards one frame and the game would run
;   at twice its speed), but the buffer keeps the scenery only. The time saved pays for the hooks: in the scenes that play by
;   themselves a pass stands on the edge of one frame;
; - e_show (the four CALLs of the box copier): the sprites from the figure list, then the copy (it moves scenery only now).
;   A figure the beam is on is left for after the copy (p_late): no figure is torn;
; - the picture copier is done here in four parts (e_figs, e_room, e_hide): each figure and the coin leave halfway through the
;   copy of their third of the screen, as the original's copy wipes them, not before; a new coin comes the same way. In a
;   talking scene (e_figs) that goes on the figures move there and never go off; its new creatures come after the copy;
; - e_build (the CALL of the room builder): the builder, then the coin's cells emptied in the buffer;
; - e_coin (the code that draws the coin's two halves): in a room the drawing goes to the ROM (same time, same
;   registers, nothing written) and the coin's sprite takes the picture; elsewhere (menu, story) the original draws.
; All patterns are made by the build. The player and the coin go up at start-up; the pictures of a room's creatures go up
; when their type changes, from pages mapped at slot 5. The larger part of the hooks (p_*) runs in a page of its own at slot 5
; as well: the interrupt handler (IM 2, in RAM) runs on meanwhile, uses nothing in slot 5 and its port 0x7FFD write leaves
; that slot alone. No DI anywhere: no frame interrupt is lost.
; Every hook gives R back as the original would leave it (the game never reads R; the toolkit compares it). No variable
; here is 0 while the game runs: these bytes are 0 in the original, and a 0 would pass for the game's own.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PAGES   EQU 24          ; not-address: first 8K page of the patterns: the player and the coin, then 4 creature types a page
CODE    EQU 28          ; not-address: the 8K page of the hooks' larger part
SLOT5   EQU 5           ; not-address: the game's own 8K page at slot 5
NPLAYER EQU 10          ; not-address: player pictures
COINPAT EQU 40          ; not-address: first 4-bit pattern of the coin
CREPAT  EQU 64          ; not-address: first 4-bit pattern of the creatures, 16 a creature
NTYPES  EQU 12          ; not-address: creature types
COINPAL EQU 0xD0        ; not-address: palette offset 13
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
WINDOW  EQU 0xA000      ; not-address: slot 5's address
NOROOM  EQU 0x80        ; not-address: v_room: no room of the game on the screen
INROOM  EQU 0x81        ; not-address: a room, its figures come with the next pass
INSCENE EQU 0x83        ; not-address: a room of a talking scene, shown with its figures
COINBIT EQU 4           ; not-address: v_late: bits 0-3 the figures, 4 the coin; bit 7 always set
QUARTER EQU 0x400       ; not-address: half a third of the screen
THIRD   EQU 0x800       ; not-address
CELLS   EQU 0x200       ; not-address: the play area's colour cells
K_SHOW  EQU 86          ; not-address: what R gains in each hook (enter below); measured, checked by the verifier
K_LATE  EQU 84          ; not-address: the same
K_UP    EQU 0           ; not-address: the same
K_LOW   EQU 23          ; not-address: the same
K_END   EQU 85          ; not-address: the same
K_PART  EQU 77          ; not-address: the same
K_BUILD EQU 84          ; not-address: the same
K_COIN  EQU 77          ; not-address: the same
TOBUF   EQU 0xA0        ; not-address: high byte from a screen address to the back buffer

        INCLUDE "lib/hlib_speed.asm"

        ORG SITE_LOCAL_HOOK_AREA
; Every hook is CALL enter / DB K / DW next / its work / JP far or leave: it goes on at `next` with everything as it was.
; ---- CALL box copier -> CALL e_show ----
e_show: call enter
        db K_SHOW
        dw SITE_LOCAL_COPIER_BOXES
        ld hl,p_show
neg_show:
        call page
        jr z,leave
        ld hl,12                ; the beam was on a figure: by way of late, not straight to the copier
        add hl,sp
        ld de,late
        ld (hl),e
        inc hl
        ld (hl),d
        jr leave
late:   call SITE_LOCAL_COPIER_BOXES
        call enter
        db K_LATE
        dw done
        ld hl,p_late
; far: HL = a routine of the page: run it there, then leave the hook
far:    call page
; leave: R, the registers and the caller's speed back, on at `next`
leave:  pop af
        ld r,a
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
done:   ret
page:   nextreg HW_NR_MMU0+5,CODE
        call .go
        nextreg HW_NR_MMU0+5,SLOT5
        ret
.go:    jp (hl)
; enter: called with a byte and a word after the CALL: what R must gain from here to leave's LD R,A (M1 cycles, modulo
; 128: the original's count over the hook less the hook's own outside the two; the verifier measures it), and where to go
; after leave. 28 MHz comes first: the slow part runs in contended memory. On the stack: next, AF, BC, the caller's speed,
; DE, HL, R.
enter:  push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        ld hl,10
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the byte after the CALL
        ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        dec hl
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        ld (hl),a
        inc de
        ld a,r
        ld b,a
        add a,c
        xor b
        and 0x7F                ; bit 7 stays as it was
        xor b
        push af
        push de
        ret
; ---- the picture copier, from its three kinds of caller: a room with its figures (CALL e_figs), a room before its figures
; (CALL e_room), any other picture (its entry: JP e_hide). A is loaded again by the copier. ----
e_figs: ld a,INSCENE
        nop
        jr pic
e_room: ld a,INROOM
        nop
        jr pic
e_hide: ld a,NOROOM
        jr pic
pic:    ld (v_room),a
        ld a,(SITE_LOCAL_PICTURE_PART)
        cp 1
        jr z,pc_part
        ld hl,SITE_LOCAL_BACK_BUFFER
        ld de,HW_SCREEN
        call quart
        call enter
        db K_UP
        dw pc_low
        ld hl,p_up
neg_up:
        jp far
pc_low: call quart
        call quart
        call enter
        db K_LOW
        dw pc_last
        ld hl,p_low
        jp far
pc_last:
        call quart
        ld hl,SITE_LOCAL_CELL_BUFFER
        ld de,HW_ATTR
        ld bc,CELLS
        push af
        ld a,(v_room)
        and 2
        jr nz,pc_scene
        pop af
        jp SITE_LOCAL_COPY_RETURN
pc_scene:
        pop af
        call SITE_LOCAL_COPY_RETURN
        call enter
        db K_END
        dw done
        ld hl,p_end
        jp far
pc_part:
        ld hl,SITE_LOCAL_BACK_BUFFER+THIRD      ; the middle third only
        ld de,HW_SCREEN+THIRD
        call quart
        call enter
        db K_PART
        dw quart
        ld hl,p_low
        jp far
quart:  ld bc,QUARTER
        jp SITE_LOCAL_COPY_RETURN               ; the game's own LDIR / RET
; ---- CALL room builder -> CALL e_build ----
e_build:
        call SITE_LOCAL_BUILDER
        call enter
        db K_BUILD
        dw done
        ld hl,p_build
        jp far
; ---- the coin's two halves (CALL tile plotter, twice, and RET) -> JP e_coin: the sprite takes the picture, the plotter runs
; as called, but in a room its rows go to 0x00xx-0x07xx: the ROM. Both ways the same M1 cycles. ----
e_coin: call enter
        db K_COIN
        dw .plots
        ld hl,p_turn
        jp far
.plots: call plot
        ld hl,(SITE_LOCAL_COIN_POINTER)
        ld bc,16                ; not-address: the lower half
        add hl,bc
        ld e,(ix+3)
        ld d,(ix+4)
plot:   ld a,(v_room)
        rrca
neg_away:
        jr c,.r
        nop
        jp SITE_LOCAL_TILE_PLOTTER
.r:     ld d,0                  ; (DE is dead after it)
        jp SITE_LOCAL_TILE_PLOTTER
; upload: the 16 patterns of creature type C (bit 7 set) for creature E, from their page; called from the page of the hooks.
; Its sprites are off.
upload: push de
        push hl
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,CREPAT/2
        ld e,a
        ld a,c
        rrca
        rrca
        and 3
        add a,PAGES+1
        nextreg HW_NR_MMU0+5,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        add a,WINDOW>>8
        ld h,a
        ld l,0
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),e
        ld bc,PATP
        ld a,8
neg_upload:
.u:     otir
        dec a
        jr nz,.u
        nextreg HW_NR_MMU0+5,CODE
        pop hl
        pop de
        ret
v_room: db NOROOM               ; written by the code here only, the page's variables by the page's only
area_end:

; ---- the page at slot 5 ----
        ORG WINDOW
v_types: db 0xFF,0xFF,0xFF      ; the creature types whose patterns are up, bit 7 set
v_late: db 0x80                 ; what the beam was on: to be placed after the copy
v_y:    db 0xFF,0xFF,0xFF,0xFF,0xFF     ; the coin and the four figures: the line each sprite group stands on (bit 0 set), 0xFF: off
v_new:  db 0                    ; 1: a talking scene with other creatures than before
; p_show: the sprites of the figure list, the room's creature pictures first when they changed. Z: none waits for the beam
p_show: call types
        ld hl,v_late
        ld a,(hl)
        and 0x80+(1<<COINBIT)
        ld (hl),a
        and 0x7F
        call nz,p_late.coin
        call line
p_place:
        ld b,4
        ld hl,SITE_FIGURE_TABLE
        ld de,v_y+1
sh_f:   ld a,c
        inc a
        jr z,sh_on              ; the beam is in the border
        ld a,(hl)               ; where it goes, 255: none
        call beam
        jr c,sh_wait
        ld a,(de)               ; where it stands
        call beam
neg_beam:
        jr c,sh_wait
sh_on:  call place
sh_n:   add hl,16
        inc de
        djnz sh_f
        ld a,(v_late)
        add a,a
        ret
sh_wait:
        push hl
        push bc
        ld a,4
        sub b
        ld b,a
        inc b
        ld a,0x80
.b:     rlca
        djnz .b                 ; bit B-1
        ld hl,v_late
        or (hl)
        ld (hl),a
        pop bc
        pop hl
        jr sh_n
; p_late: what p_show or the coin left because the beam was on it
p_late: ld a,(v_late)
        ld c,a
        ld a,0x80
        ld (v_late),a
        bit COINBIT,c
        push bc
        call nz,coinsp
        pop bc
        ld b,4
        ld hl,SITE_FIGURE_TABLE
        ld de,v_y+1
.f:     rr c
        call c,place
        add hl,16
        inc de
        djnz .f
        ret
.coin:  ld a,(v_late)
        and 0xFF-(1<<COINBIT)
        ld (v_late),a
        jp coinsp
; line: C = the video line, 255: 255 or more, the border
line:   ld bc,HW_PORT_NEXT_REG_SELECT   ; NR 0x1E / 0x1F
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        jr c,.border
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld c,a
        ret
.border:
        ld c,255
        ret
; beam: A = the line a sprite group stands on (255: none), C = the video line: carry = the beam is on it or just above
beam:   cp 0xFF
        ret z                   ; (carry clear)
        sub c
        neg
        add a,6                 ; from 6 lines above to 26 below its top line (24 lines, the outline)
        cp 33
        ret
; place: HL = a figure's list record, DE = its v_y, B = 4 less its number: its four sprites. HL, DE, BC kept
place:  push bc
        push de
        push hl
        push de
        ld a,20
        sub b
        sub b
        sub b
        sub b
        push bc
        call slot
        pop bc
        ld e,(hl)               ; y, 255: none
        inc hl
        ld d,(hl)               ; x
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,e
        inc a
        jr z,.none
        push de
        call pat
        pop de
        jr c,.none
        call four
        pop hl
        ld a,e
        or 1
        ld (hl),a
        jr .out
.none:  call four_off
        pop hl
        ld (hl),0xFF
.out:   pop hl
        pop de
        pop bc
        ret
; p_up: the first half of the upper third is copied: what stands there goes, a new room's coin comes. A scene that goes on
; with the same creatures: its figures and coin take their new places and none goes off
p_up:   xor a
        ld (v_new),a
        ld a,(v_room)
        bit 1,a
        jr z,.room
        call sametypes
        jr z,.scene
        ld a,1
        ld (v_new),a
.room:  ld c,0
        call hide_sprites
        jr newcoin
.scene: ld hl,v_late
        set COINBIT,(hl)
        jp p_show
; p_low: the same for the lower third; what is left goes
p_low:  ld a,(v_room)
        bit 1,a
        jr z,.room
        ld a,(v_new)
        or a
        jp z,p_late
.room:  ld c,1
neg_low:
        call hide_sprites
        jr newcoin
; p_end: after the copy: a scene's new creatures
p_end:  ld a,(v_new)
        or a
        ret z
        call types
        ld c,255
        jp p_place
; sametypes: Z = the patterns of all three creatures of the room are up
sametypes:
        ld de,v_types
        ld hl,SITE_LOCAL_TYPE_POINTERS
        ld b,3
.t:     ld a,(hl)
        sub SITE_LOCAL_TYPE_TABLE&255
        srl a
        or 0x80
        ld c,a
        ld a,(de)
        cp c
        ret nz
        inc hl
        inc hl
        inc de
        djnz .t
        ret
; newcoin: a new room's coin, when the old one is off and its third is copied (C = 0: upper, 1: both)
newcoin:
        ld a,(v_room)
        rrca
        ret nc
        ld a,(v_y)
        inc a
        ret nz
        call coin
neg_room:
        ret nz
        ld a,h                  ; HL = the high byte of the second half's address in the record
        ld a,(hl)
        and 0x18                ; the third of the second half
        ld b,a
        ld a,c
        or a
        jp nz,coinsp
        ld a,b
        or a
        ret nz
        jp coinsp
; hide_sprites: C = 0: the groups that stand in the upper third; 1: all
hide_sprites:
        ld hl,v_y
        ld b,5
hi_g:   ld a,(hl)
        inc a
        jr z,hi_n
        ld a,c
        or a
        jr nz,hi_o
        ld a,(hl)
        add a,7
        cp 64
        jr nc,hi_n
hi_o:   ld (hl),0xFF
        ld a,5
        sub b
        add a,a
        add a,a
        push bc
        call slot
neg_hide:
        call four_off
        pop bc
hi_n:   inc hl
        djnz hi_g
        ret
; p_build: the coin's cells emptied in the buffer
p_build:
        call coin
        ret nz
        call blank              ; HL = the record's second address
        dec hl
        dec hl
; blank: one half of the coin (two cells): HL = the high byte of its screen address in the record
blank:  ld d,(hl)
        dec hl
        ld e,(hl)
        ld a,d
        add a,TOBUF
        ld d,a
        ld b,8
        xor a
neg_blank:
.r:     ld (de),a
        inc e
        ld (de),a
        dec e
        inc d
        djnz .r
        inc hl
        ret
; coin: Z = the room has a coin; HL = the high byte of its second screen address
coin:   ld hl,(SITE_LOCAL_ROOM_RECORD)
        ld a,(hl)
        dec a
        ret nz
        inc hl
        inc hl
        ld a,(hl)
        cp 1                    ; no address (0): NZ
        jr c,.no
        inc hl
        inc hl
        xor a
        ret
.no:    or 1
        ret
; p_turn: the coin's next picture; with the beam on it, with the next pass
p_turn: ld a,(v_room)
        rrca
neg_coin:
        ret nc
        call line
        inc c
        jr z,coinsp
        dec c
        ld a,(v_y)
        call beam
        jr nc,coinsp
        ld hl,v_late
        set COINBIT,(hl)
        ret
; coinsp: the coin's four sprites with the picture the game shows
coinsp: xor a
        call slot
        call coin
        jr z,.on
        ld a,0xFF
        ld (v_y),a
        jp four_off
.on:    ld hl,(SITE_LOCAL_ROOM_RECORD)
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        and 0x18
        rlca
        rlca
        rlca
        ld d,a                  ; y: the third
        ld a,e
        rrca
        rrca
        and 0x38
        or d
        ld h,a                  ; and the row
        inc a
        ld (v_y),a
        ld a,e
        and 31
        rlca
        rlca
        rlca
        ld d,a                  ; x
        ld e,h
        push de
        ld hl,(SITE_LOCAL_COIN_POINTER)
        ld de,-SITE_LOCAL_COIN_PICTURES
        add hl,de
        ld de,-48               ; not-address: one coin picture and one scenery tile
        ld a,COINPAT-4
.p:     add a,4
        add hl,de
        jr c,.p
        pop de
        ld c,COINPAL
        jr four
; pat: HL = a figure's graphic -> A = its first 4-bit pattern, C = its palette offset; carry: no graphic we know
pat:    ld de,-SITE_LOCAL_CREATURE_PICTURES
        add hl,de
        jr nc,.pl
        ld a,h
        cp 3
        ccf
        ret c
        swapnib                 ; 16 patterns a creature, 4 a picture
        add a,CREPAT
        ld c,a
        ld a,l
        rlca
        rlca
        and 3
        add a,a
        add a,a
        add a,c
        ld e,a
        ld a,h
        ld hl,v_types
        add hl,a
        ld a,(hl)
        inc a
        swapnib
        and 0xF0
        ld c,a
        ld a,e
        or a
        ret
.pl:    add hl,SITE_LOCAL_CREATURE_PICTURES-SITE_LOCAL_PLAYER_PICTURES
        ld de,-96               ; not-address: bytes of a player picture
        ld bc,0
.d:     ld a,h
        or l
        ld a,b
        ret z                   ; (carry clear)
        add a,4
        ld b,a
        cp NPLAYER*4
        ccf
        ret c
        add hl,de
        jr c,.d
        scf
        ret
; four: D = x, E = y, A = first pattern, C = palette offset: 2 x 2 sprites, one pixel up and left (the outline). E kept
four:   or a
        rra
        or 0xC0
        ld b,a                  ; attribute 3 of the first two (the first pattern is a multiple of 4)
        ld a,e
        add a,31
        ld e,a                  ; y
        ld a,d
        add a,31
        ld d,a                  ; x of the left two
        ld a,0
        adc a,c
        ld h,a                  ; attribute 2 of the left two: x bit 8
        ld a,d
        add a,16
        ld c,a                  ; x of the right two
        ld a,h
        adc a,0                 ; past 255 now, or before already (never both: x + 47 is under 512)
        ld l,a
        ld a,d
        out (ATTRP),a
        ld a,e
        out (ATTRP),a
        ld a,h
        out (ATTRP),a
        ld a,b
        out (ATTRP),a
        ld a,0x80
        out (ATTRP),a
        ld a,c
        out (ATTRP),a
        ld a,e
        out (ATTRP),a
        ld a,l
        out (ATTRP),a
        ld a,b
        out (ATTRP),a
        ld a,0xC0
        out (ATTRP),a
        ld a,e
        add a,16
        ld e,a
        inc b
        ld a,d
        out (ATTRP),a
        ld a,e
        out (ATTRP),a
        ld a,h
        out (ATTRP),a
        ld a,b
        out (ATTRP),a
        ld a,0x80
        out (ATTRP),a
        ld a,c
        out (ATTRP),a
        ld a,e
        out (ATTRP),a
        ld a,l
        out (ATTRP),a
        ld a,b
        out (ATTRP),a
        ld a,0xC0
        out (ATTRP),a
        ld a,e
        sub 47
        ld e,a
        ret
four_off:
        ld b,4
.o:     xor a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .o
        ret
; slot: A = the next sprite and pattern slot
slot:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret
; types: the room's three creature types; a changed one's sprites go off and its 16 patterns go up
types:  ld de,0
ty_k:   ld hl,SITE_LOCAL_TYPE_POINTERS
        add hl,de
        add hl,de
        ld a,(hl)
        sub SITE_LOCAL_TYPE_TABLE&255
        srl a
        ld hl,v_types
        add hl,de
        or 0x80                 ; never 0
        cp (hl)
        jr z,ty_n
        cp NTYPES+0x80
        jr nc,ty_n
        ld (hl),a
        ld c,a
        push bc
        ld hl,v_y+2
        add hl,de
        ld (hl),0xFF
        ld a,e
        add a,a
        add a,a
        add a,8
        call slot
        call four_off
        pop bc
        call upload
ty_n:   inc e
        ld a,e
        cp 3
        jr nz,ty_k
        ret
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; 16 entries a figure: 1 the ink, 2 the black inside it, 3 the outline, 4-15 for paint
        ld b,14*16              ; not-address: palette entries
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        xor a
        out (c),a
        nextreg HW_NR_MMU0+5,PAGES
        ld hl,WINDOW
        ld bc,PATP
        ld a,32                 ; 8K: 64 4-bit patterns
.u:     otir
        dec a
        jr nz,.u
        nextreg HW_NR_MMU0+5,SLOT5
        nextreg 0x1C,2          ; the sprite clip window from its first value
        nextreg 0x19,0
        nextreg 0x19,255
neg_clip:
        nextreg 0x19,16         ; the draw leaves out screen lines 0-15; the buffer ends at line 127
        nextreg 0x19,127
        nextreg 0x15,0x01       ; sprites on, over the ULA, a higher number in front
        ret
colours: ds 14*16               ; RRRGGGBB: the engine's palette() (COLOURS)
setup_end:

        SAVEBIN "corona_area.bin",SITE_LOCAL_HOOK_AREA,area_end-SITE_LOCAL_HOOK_AREA
        SAVEBIN "corona_page.bin",WINDOW,page_end-WINDOW
        SAVEBIN "corona_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

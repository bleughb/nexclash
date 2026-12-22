; La Corona Encantada (Karoshi / Relevo, 48K) - the figures and the coin as hardware sprites (games/la_corona_encantada.md).
; Every game address is a SITE_* name (docs/sites/la_corona_encantada.json); hardware values are HW_* names.
; The game draws up to four masked figures into a back buffer, copies their boxes to the screen and takes them out again.
; The patch:
; - the draw's three stores LD (IY+n),A become LD A,(IY+n), one byte each, the same time, R and flags (A is loaded again
;   before it is used): the draw runs on (it is a third of the pass: without it the pass would fall towards
;   one frame and the game would run at twice its speed), but the buffer keeps the scenery only;
; - e_show (the four CALLs of the box copier): the sprites from the figure list, then the copy. The copy moves scenery only
;   now, so the sprites need not wait for it: they change together, in the bottom border, where the copy starts;
; - e_hide (entry of the whole-picture copy): every sprite off, then the copy;
; - e_figs / e_room (the two CALLs of that copy that show a room): the copy, then the coin, and (e_figs) the figures;
; - e_build (the CALL of the room builder): the builder, then the coin's cells emptied in the buffer;
; - e_coin1 / e_coin2 (the CALLs that draw the coin's two halves): in a room the drawing goes to the ROM (same time, same
;   registers, nothing written) and the coin's sprite takes the picture; elsewhere (menu, story) the original draws.
; All patterns are made by the build. The player and the coin go up at start-up; the pictures of a room's creatures go up
; when their type changes, from pages mapped at slot 5: the interrupt handler (IM 2, in RAM) runs on meanwhile, uses
; nothing in slot 5 and its port 0x7FFD write leaves that slot alone. No DI anywhere: no frame interrupt is lost.
; Every hook gives R back as the original would leave it (the game never reads R; the toolkit compares it). No variable
; here is 0 while the game runs: these bytes are 0 in the original, and a 0 would pass for the game's own.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PAGES   EQU 24          ; not-address: first 8K page of the patterns: the player and the coin, then 4 creature types a page
SLOT5   EQU 5           ; not-address: the game's own 8K page at slot 5
NPLAYER EQU 10          ; not-address: player pictures
COINPAT EQU 40          ; not-address: first 4-bit pattern of the coin
CREPAT  EQU 64          ; not-address: first 4-bit pattern of the creatures, 16 a creature
NTYPES  EQU 12          ; not-address: creature types
COINPAL EQU 0xD0        ; not-address: palette offset 13
SPRITES EQU 20          ; not-address: sprites used: coin 0-3, figures 4-19 (a later figure in front)
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
WINDOW  EQU 0xA000      ; not-address: slot 5's address
NOROOM  EQU 0x80        ; not-address: v_room: no room of the game on the screen; + 1: a room
INROOM  EQU 0x81        ; not-address: the same with a room
K_SHOW  EQU 114         ; not-address: what R gains in each hook (enter below); measured, checked by the verifier
K_PICT  EQU 115         ; not-address: the same
K_HIDE  EQU 113         ; not-address: the same
K_BUILD EQU 115         ; not-address: the same
K_COIN1 EQU 109         ; not-address: the same
K_COIN2 EQU 110         ; not-address: the same
TOBUF   EQU 0xA0        ; not-address: high byte from a screen address to the back buffer

        INCLUDE "lib/hlib_speed.asm"

        ORG SITE_LOCAL_HOOK_AREA
; ---- CALL box copier -> CALL e_show ----
e_show: call show
        jp SITE_LOCAL_COPIER_BOXES
show:   call enter
        db K_SHOW
neg_show:
        call figs
        jr leave
; ---- CALL picture copier, a room with its figures -> CALL e_figs ----
e_figs: call SITE_LOCAL_COPIER_PICTURE
        call enter
        db K_PICT
        call room
neg_figs:
        call figs
        jr leave
; ---- CALL picture copier, a room before its figures -> CALL e_room ----
e_room: call SITE_LOCAL_COPIER_PICTURE
        call enter
        db K_PICT
neg_room:
        call room
        jr leave
; ---- entry of the picture copier -> JP e_hide ----
e_hide: call hide_sprites
        ld a,(SITE_LOCAL_PICTURE_PART)
        jp SITE_LOCAL_COPIER_PICTURE+3
hide_sprites:
        call enter
        db K_HIDE
        ld a,NOROOM
        ld (v_room),a
        xor a
        call slot
        ld e,SPRITES
neg_hide:
.h:     call off
        dec e
        jr nz,.h
        jr leave
; ---- CALL room builder -> CALL e_build ----
e_build:
        call SITE_LOCAL_BUILDER
        call enter
        db K_BUILD
        call coin
        jr nz,leave
        call blank              ; HL = the record's second address
        dec hl
        dec hl
        call blank
; leave: the caller's speed, R and registers back
leave:  HLIB_SPEED_OUT_SP
        pop af
        ld r,a
        pop af
        pop bc
        pop de
        pop hl
        ret
; enter: called with a byte after the CALL: what R must gain from here to leave's LD R,A (M1 cycles, modulo 128: the
; original's count over the hook less the hook's own outside the two; the verifier measures it). HL, DE, BC, AF, that R
; and the caller's speed onto the stack, 28 MHz, then on behind the byte.
enter:  ex (sp),hl
        push de
        push bc
        push af
        ld a,r
        ld b,a
        add a,(hl)
        xor b
        and 0x7F                ; bit 7 stays as it was
        xor b
        push af
        inc hl
        HLIB_SPEED_IN_SP
        push hl
        ret
; ---- CALL tile plotter for the coin's first half -> CALL e_coin1; second half -> e_coin2 ----
e_coin1:
        call turn
        jr plot
e_coin2:
        call same
; the plotter as called; in a room its rows go to 0x00xx-0x07xx: the ROM. Both ways the same M1 cycles.
plot:   ld a,(v_room)
        rrca
neg_away:
        jr c,.r
        nop
        jp SITE_LOCAL_TILE_PLOTTER
.r:     ld d,0                  ; (DE is loaded again before the game reads it)
        jp SITE_LOCAL_TILE_PLOTTER
turn:   call enter
        db K_COIN1
        ld a,(v_room)
        rrca
neg_coin:
        call c,coinsp
        jr leave
same:   call enter
        db K_COIN2
        jr leave

; blank: one half of the coin (two cells) emptied in the buffer: HL = the high byte of its screen address in the record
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
; room: a room is on the screen; its coin
room:   ld a,INROOM
        ld (v_room),a
; coinsp: the coin's four sprites with the picture the game shows
coinsp: xor a
        call slot
        call coin
        jp nz,four_off
        ld hl,(SITE_LOCAL_ROOM_RECORD)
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
; figs: the sprites of the figure list, the room's creature pictures first when they changed
figs:   call types
        ld a,4
        call slot
        ld hl,SITE_FIGURE_TABLE
        ld b,4
.f:     push bc
        push hl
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
        jr .n
.none:  call four_off
.n:     pop hl
        add hl,16
        pop bc
        djnz .f
        ret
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
; four: D = x, E = y, A = first pattern, C = palette offset: 2 x 2 sprites, one pixel up and left (the outline)
four:   or 0x80                 ; never 0; the bit falls into attribute 3's own bit 6 below
        ld (v_pat),a
        ld b,0
.t:     bit 0,b
        ld a,31
        jr z,.x
        ld a,47
.x:     ld l,d
        ld h,0
        add hl,a
        ld a,l
        out (ATTRP),a
        ld a,b
        and 2
        add a,a
        add a,a
        add a,a
        add a,31
        add a,e
        out (ATTRP),a
        ld a,c
        or h
        out (ATTRP),a
        ld a,(v_pat)
        add a,b
        srl a
        ld l,a
        sbc a,a
        and 0x40
        or 0x80
        ld h,a
        ld a,l
        or 0xC0
        out (ATTRP),a
        ld a,h
        out (ATTRP),a
        inc b
        bit 2,b
        jr z,.t
        ret
four_off:
        ld b,4
.o:     call off
        djnz .o
        ret
off:    xor a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        ret
; slot: A = the next sprite and pattern slot
slot:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret
; types: the room's three creature types; a changed one's 16 patterns go up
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
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,CREPAT/2
        push bc
        call slot
        pop bc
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
        ld bc,PATP
        ld a,8
neg_upload:
.u:     otir
        dec a
        jr nz,.u
        nextreg HW_NR_MMU0+5,SLOT5
ty_n:   inc e
        ld a,e
        cp 3
        jr nz,ty_k
        ret
v_types: db 0xFF,0xFF,0xFF      ; the creature types whose patterns are up, bit 7 set
v_room: db NOROOM
v_pat:  db 0x80                 ; the first pattern of the figure being placed, bit 7 set
area_end:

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
        SAVEBIN "corona_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

; Alter Ego (RetroSouls 2011, 128K) - the walker, his alter ego, the skulls and the items as hardware sprites
; (games/alter_ego.md). Every game address is a SITE_* name (docs/sites/alter_ego.json); hardware values are HW_* names.
; A pass of the game: HALT, the buffer copied to the screen, the old figures erased in the buffer, HALT, the figures drawn
; into the buffer. The figures' graphics are empty in the build, so the plotters keep their time and draw nothing. The patch:
; - e_take (the draw list's last CALL): the figures' places from the game's own variables into FULL (the sprite attributes
;   the next copy goes with) and, for the 12 that move, HALF (half way from the places before);
; - e_show (the CALL of the copy): the items and HALF, then the copy: sprites and scenery change in the same frame;
; - e_full (the CALL after the second HALT): FULL: a step of 2 pixels a pass becomes 1 pixel a frame;
; - hide_sprites (the CALL of the empty copy after a room and before the title): every sprite off;
; - e_clear (the CALL of the room builder): FULL and HALF emptied: a new room's first copy shows no figure, as in the original.
; The hooks run with interrupts as the game has them (the stack has little room: they go no deeper than the game's own plotters), use no index
; register the interrupt needs (IY) and write no page register. Patterns and palette go up once, at start-up.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PATDATA EQU 0xE000      ; not-address: the hook page at start-up: the patterns
NPAT    EQU 33          ; not-address: 4-bit patterns
NITEM   EQU 16          ; not-address: sprites 0-15, the items
NMOVE   EQU 12          ; not-address: sprites 16-27: alter ego, player, 5 big skulls, 5 small skulls
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
P_LEFT  EQU 0           ; not-address: first pattern of each figure
P_LADDER EQU 4          ; not-address
P_RIGHT EQU 8           ; not-address
P_BIG   EQU 12          ; not-address
P_SMALL EQU 20          ; not-address
P_ITEM  EQU 24          ; not-address
P_EGO   EQU 32          ; not-address
C_WALK  EQU 0x00        ; not-address: palette offsets
C_EGO   EQU 0x10        ; not-address
C_BIG   EQU 0x20        ; not-address
C_SMALL EQU 0x30        ; not-address
C_ITEM  EQU 0x40        ; not-address: and 0x50 for kind 1
XOFF    EQU 47          ; not-address: 32 + the view's 16 - 1 (the outline)
YTALL   EQU 99          ; not-address: 32 + the view's 64 + 3 (the pictures' empty first rows)
YLOW    EQU 95          ; not-address: 32 + 64 - 1
YITEM   EQU YLOW+8      ; not-address: an item is drawn 8 lines below its record's y
VIS     EQU 0x80        ; not-address: bit 7 of a pattern number: shown

FULL    EQU SITE_START_TAIL             ; 28 x 5 attribute bytes
MOVERS  EQU FULL + 5*NITEM
HALF    EQU FULL + 5*(NITEM+NMOVE)      ; 12 x 5
TABLES  EQU 5*(NITEM+2*NMOVE)

        INCLUDE "lib/hlib_speed.asm"

        ORG SITE_LOCAL_HOOK_AREA
; ---- CALL copier -> CALL e_show ----
e_show: ld hl,FULL
        xor a
        ld e,5*NITEM
        call send
neg_half:
        ld hl,HALF
        call movers
        jp SITE_COPIER_ENTRY
; ---- CALL stars' erase -> CALL e_full ----
e_full:
neg_full:
        ld hl,MOVERS
        call movers
        jp SITE_LOCAL_STARS_ERASE
movers: ld a,NITEM
        ld e,5*NMOVE
; send: E bytes from HL to the attributes of sprite A on. AF, BC, E, HL lost
send:   ld d,a
        HLIB_SPEED_IN_ABC v_spd
        ld a,d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,ATTRP
        ld b,e
neg_show:
        otir
        HLIB_SPEED_OUT_A v_spd
        ret
; ---- CALL copier, the empty buffer -> CALL hide_sprites ----
hide_sprites: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,ATTRP
        ld b,4*(NITEM+NMOVE)
neg_hide:
.h:     out (c),a
        djnz .h
        jp SITE_COPIER_ENTRY
; ---- CALL room builder -> CALL e_clear ----
e_clear:
        ld hl,FULL
        ld de,FULL+1
        ld bc,TABLES-1
        ld (hl),0
neg_clear:
        ldir
        jp SITE_LOCAL_BUFFER_CLEAR
; ---- CALL stars' draw -> CALL e_take ----
e_take: ld a,c
        ld (v_c+1),a
        HLIB_SPEED_IN_ABC v_spd
        ld de,FULL
        ld ix,SITE_LOCAL_ITEM_TABLE
        ld b,NITEM
.i:     push bc
        ld a,(ix+7)             ; kind 0 or 1
        rrca
        rrca
        rrca
        rrca
        add a,C_ITEM
        ld b,a
        rrca
        rrca
        and 4                   ; the kind's patterns
        add a,P_ITEM
        ld c,a
        ld a,(ix+6)
        call item
        call put
        ld bc,8
        add ix,bc
        pop bc
        djnz .i
; the alter ego
        ld hl,(SITE_LOCAL_PLAYER_X)     ; L = x, H = y
        ld a,(SITE_LOCAL_EGO_MIRROR)
        dec a
        jr z,.up
        ld a,224
        sub l
        ld l,a
        jr .m
.up:    ld a,96
        sub h
        ld h,a
.m:     ld a,(SITE_LOCAL_EGO_BLINK)
neg_blink:
        cp 1
        ld bc,C_EGO*256+P_EGO+VIS
        jr nz,.on
        res 7,c
.on:    call tall
; the player: his picture as the game's own choice (0x9CB9)
        ld hl,SITE_LOCAL_PICTURE
        ld a,(SITE_LOCAL_PLAYER_MOVING)
        or a
        jr z,.p0
        ld a,(hl)
.p0:    ld c,a
        ld a,(SITE_LOCAL_PLAYER_STATE)
        dec a
        jr z,.r
        dec a
        jr z,.l
        ld b,P_LADDER+VIS
        dec a                   ; states 3 and 4: 0 and 1 here
        cp 2
        jr c,.s
        ld a,(SITE_LOCAL_PLAYER_LAST)
        dec a
        jr z,.r
.l:     ld b,P_LEFT+VIS
        jr .s
.r:     ld b,P_RIGHT+VIS
.s:     ld a,c
        add a,b
        ld c,a
        ld b,C_WALK
        ld hl,(SITE_LOCAL_PLAYER_X)
        call tall
; the big skulls
        ld ix,SITE_LOCAL_BIG_TABLE
        ld b,5
.b:     push bc
        ld a,(ix+4)             ; kind 1 or 2
        add a,a
        add a,a
        add a,P_BIG-4
        ld bc,C_BIG*256
        call skull
        add a,YTALL
        call move
        pop bc
        djnz .b
; the small skulls follow in memory
        ld b,5
.k:     push bc
        ld a,P_SMALL
        ld bc,C_SMALL*256
        call skull
        add a,YLOW
        call move
        pop bc
        djnz .k
        HLIB_SPEED_OUT_A v_spd
v_c:    ld c,0                  ; the stars' draw hands C on to the pass's caller
        jp SITE_LOCAL_STARS_DRAW

; skull: IX = a record, A = its first pattern -> C = the pattern, L = x, A = y; IX to the next record
skull:  ld hl,SITE_LOCAL_PICTURE
        add a,(hl)
        ld c,a
        ld a,(ix+5)
        inc a
        jr z,.n                 ; 255: none
        set 7,c
.n:     ld l,(ix+1)
        ld a,(ix+0)
        ld (.y+1),a
        push bc
        ld bc,6
        add ix,bc
        pop bc
.y:     ld a,0
        ret
; item: IX = an item, A = its state, C = its first pattern -> C, L = x, A = the sprite's y
item:   inc a
        ld a,(SITE_LOCAL_PICTURE)
        jr z,.n
        or VIS
.n:     add a,c
        ld c,a
        ld l,(ix+1)
        ld a,(ix+0)
        add a,YITEM
        ret
; put: DE = attributes, L = x in the view, A = sprite y, B = palette offset << 4, C = pattern + VIS; DE on by 5
put:    ld h,a
        ld a,l
        add a,XOFF
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld a,0
        adc a,b
        ld (de),a
        inc de
        ld a,c
        srl a                   ; bit 6 = shown
        add a,0x40
        or 0x40                 ; bit 7 = shown, bit 6: a fifth byte follows
        ld (de),a
        inc de
        ld a,c
        rrca
        and 0x80
        rrca
        or 0x80                 ; 4-bit, N6
        ld (de),a
        inc de
        ret
; tall: L = x, H = y: a figure of 16 rows. move: A = the sprite's y. Both: the entry in FULL, and the one 60 bytes on in HALF
tall:   ld a,h
        add a,YTALL
move:   ld (.s+1),a
        push de
        ex de,hl
        ld a,(hl)
        ld (.x+1),a             ; the place before
        inc hl
        ld a,(hl)
        ld (.y+1),a
        dec hl
        ex de,hl
.s:     ld a,0
        call put
        pop hl
        push de
        ld de,HALF-MOVERS
        ex de,hl
        add hl,de
        ex de,hl
        push de
        ldi
        ldi
        ldi
        ldi
        ldi
        pop hl
        ld a,(hl)
.x:     sub 0
        ld b,a
        add a,8
        cp 17
        jr nc,.n                ; more than 8 pixels: a new room, not a step
        inc hl
        ld a,(hl)
.y:     sub 0
        ld c,a
        add a,8
        cp 17
        jr nc,.n
        sra c
        ld a,(hl)
        sub c
        ld (hl),a
        dec hl
        sra b
        ld a,(hl)
        sub b
        ld (hl),a
        inc hl
        inc hl
        cp XOFF                 ; carry: x past 255
        ld a,(hl)
        res 0,a
        adc a,0
        ld (hl),a
.n:     pop de
        ret
v_spd:  db 0
icons:  ds 32                   ; the panel's two pictures: the engine fills them in
area_end:
        ASSERT area_end <= FULL
        ASSERT FULL + TABLES <= SITE_LOCAL_HOOK_AREA + 816      ; not-address: the length of the free area

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; 16 entries a figure: 1 the ink, 2 the black inside it, 3 the outline, 4-15 for paint
        ld b,colours_end-colours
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
        ld hl,PATDATA
        ld de,NPAT*128
.u:     ld a,(hl)
        inc hl
        out (PATP),a
        dec de
        ld a,d
        or e
        jr nz,.u
        nextreg 0x1C,2          ; the sprite clip window from its first value: the game's view
neg_clip:
        nextreg 0x19,16
        nextreg 0x19,239
        nextreg 0x19,64
        nextreg 0x19,175
        nextreg 0x15,0x01       ; sprites on, over the ULA, a higher number in front
        ret
colours: ds 6*16                ; RRRGGGBB: the engine's palette()
colours_end:
setup_end:

        SAVEBIN "alterego_area.bin",SITE_LOCAL_HOOK_AREA,area_end-SITE_LOCAL_HOOK_AREA
        SAVEBIN "alterego_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

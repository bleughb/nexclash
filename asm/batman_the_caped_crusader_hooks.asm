; Batman: The Caped Crusader, A Fete Worse than Death (Ocean 1988, 128K) - the moving figures as hardware sprites over
; the untouched comic panel. Engine nexclash/batman_the_caped_crusader.py, facts games/batman_the_caped_crusader.md, sites
; docs/sites/batman_the_caped_crusader.json (SITE_* names).
;
; Every pass (3 frames) the game copies the whole panel to the screen and then draws, with interrupts off: three figures,
; the door frame, the batarang, up to four small ground figures, up to four items. Hooks:
;   e_src            the graphic of a figure before the game mirrors it into a buffer: noted, the game goes on.
;   e_fig, e_nar     past the game's own cutting at the panel's sides, before the drawing: the figure's sprites are made and
;                    its new picture goes to a hidden half of its pattern slots; the drawing's own time is spent here.
;   e_bat, e_small   the batarang and the ground figures: the same, their pictures are in the sprite memory from the start.
;   e_show           after the items (the pass's last drawing): door frame and items once more as sprites, in front of the
;                    figures as in the game, then every sprite in one burst; the clip window is the panel.
;   e_old            the finished panel is copied over as hatching: the sprites go line by line with the original's figures.
;   e_round, e_next  a round of the fade before every other screen: the sprites lose the cells that turned to one colour.
;   e_fill           all cells to one colour (the fade's end, the end of a game): the rest goes, row by row.
;   e_msg, e_box     the message box: the sprites under it are cut at its edge, and shown so when the box is filled.
; Dark or dazzling rooms (no torch, no shades) hide the figures in the original (ink = paper): their sprites stay off.
; One fixed colour a figure kind (figpal), never read from the screen. The door frame and the items are the game's own scenery
; cells, drawn on the ULA as before: their copies in front take the cells' own colours.
; Hook code and look-up tables: alternative ROM image 1 (the game runs and reads no ROM); the state page STATE is at slot 0 inside a
; hook only. e_src runs with interrupts on: the handler and the stack are in RAM, so the page may be there.
; R: bit 7 is the frame flag and a figure's direction: no hook writes R; its low bits are loaded afresh before any use (0x9D57).
        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_speed.asm"

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
PAGE_ST   EQU 47                                ; not-address: Next page of the patterns sent at start-up
LOW_PAGE  EQU 11                                ; not-address: the page at slot 3 (bank 5's upper half) outside the cutting

; the state page
V_DONE    EQU 0x0010                            ; not-address: state page: 1 = LIST has been shown
V_SMN     EQU 0x0011                            ; not-address: small figures noted in this pass
V_FLAG    EQU 0x0012                            ; not-address: the figure's flags
V_PAIRS   EQU 0x0013                            ; not-address: pairs of lines the game would draw now
V_X       EQU 0x0014                            ; not-address: screen x
V_Y       EQU 0x0015                            ; not-address: screen y
V_DY      EQU 0x0016                            ; not-address: D at the hook
V_GFX     EQU 0x0018                            ; not-address: 2 bytes: the record's graphic
V_SLOT    EQU 0x001A                            ; not-address: figure 0-2
V_UP      EQU 0x001B                            ; not-address: patterns sent
V_BX      EQU 0x001C                            ; not-address: 2 bytes: sprite x of the picture's left side, less 16
V_AT2     EQU 0x001E                            ; not-address: palette offset and mirror bit
V_PAT     EQU 0x001F                            ; not-address: next pattern half
V_CUT     EQU 0x0020                            ; not-address: pattern halves taken for cut sprites
V_I       EQU 0x0021                            ; not-address: entry of LIST
V_CUTS    EQU 0x0022                            ; not-address: 1 = sprites have been cut since the last pass
V_BOXED   EQU 0x0023                            ; not-address: 1 = the message box is up
V_ROWS    EQU 0x0024                            ; not-address: rows sent
V_NEW     EQU 0x0025                            ; not-address: the cut pattern's half
V_FADE    EQU 0x0028                            ; not-address: 1 = cut by the fade's cells
V_TILES   EQU 0x0029                            ; not-address: sprites cut in this round
V_SPEED   EQU 0x002A                            ; not-address: the caller's speed during a round
V_PX      EQU 0x002B                            ; not-address: how far in its first cell the sprite stands, x
V_PY      EQU 0x002C                            ; not-address: ... y
V_CX      EQU 0x002D                            ; not-address: its first cell + 4
V_CY      EQU 0x002E                            ; not-address: its first row + 4
V_ANY     EQU 0x002F                            ; not-address: 1 = a cell of it is covered
V_FREE    EQU 0x0030                            ; not-address: 1 = a cell of it is not
V_LEFT    EQU 0x0032                            ; not-address: 2 bytes: bytes still to copy
V_BYTES   EQU 0x0034                            ; not-address: 2 bytes: the copier's own count
V_FROM    EQU 0x0036                            ; not-address: 2 bytes: buffer address of the next lines
V_LINES   EQU 0x0038                            ; not-address: 2 bytes: ... of their screen addresses
V_TOP     EQU 0x003A                            ; not-address: first line not copied yet
V_SCAN    EQU 0x0040                            ; not-address: sprites looked at in this round
V_ON      EQU 0x003B                            ; not-address: 1 = sprites are on show
V_CLIP    EQU 0x003C                            ; not-address: 3 bytes: the clip window's left, right and last line
CELLS     EQU 0x0060                            ; not-address: 9 bytes: the 3 x 3 cells under a sprite
MASK      EQU 0x0070                            ; not-address: 8 bytes: what is left of a pattern row
ORG_      EQU 0x0700                            ; not-address: 1 byte a sprite: 128 + the pattern half it had before it was cut
V_DOORX   EQU 0x0026                            ; not-address: door frame x
V_DOORY   EQU 0x0027                            ; not-address: door frame y
V_SRC     EQU SITE_FIGURE_TABLE & 0xFF          ; not-address: the graphics before mirroring, at the records' own low addresses
SLOTS     EQU 0x0080                            ; not-address: 3 x 8: picture shown, half in use, LIST place (2), first pattern of each half (2), time off
T_DOOR    EQU 0x00A0                            ; not-address: 16 palette offsets by ink + 8 * bright
T_ID      EQU 0x0100                            ; not-address: a graphic's high byte -> picture number (0: none)
T_LO      EQU 0x0200                            ; not-address: ... -> its low byte
T_SM      EQU 0x0300                            ; not-address: a ground figure graphic's low byte -> picture number
LIST      EQU 0x0400                            ; not-address: the sprites of the pass, 5 attribute bytes each
IMG       EQU 0x0800                            ; not-address: 64 bytes a picture

; LIST places (later = in front) and pattern halves
N_FIG     EQU 12                                ; not-address: sprites a figure
L_DOOR    EQU 36                                ; not-address: 14: the door frame
L_BAT     EQU 50                                ; not-address: 1
L_SM      EQU 51                                ; not-address: 4 x 2
L_IT      EQU 59                                ; not-address: 4
N_LIST    EQU 63                                ; not-address: all
P_STAT    EQU 72                                ; not-address: first pattern half of those sent at start-up
P_DOOR    EQU 72                                ; not-address: 6: four of the top, left post, right post
P_ITEM    EQU 98                                ; not-address: one an item
N_ITEM    EQU 24                                ; not-address: items the game lays on the floor
ID_BAT    EQU 35                                ; not-address: picture numbers 35-38
ROW_ITEM  EQU 0x50                              ; not-address: palette offset of the items, black paper; the next one: red
; times, in units of 26 T of the waiting loop (the drawing's own time less the hook's)
U_WIDE    EQU 13                                ; not-address: a pair of lines, 4 bytes wide
U_NARROW  EQU 10                                ; not-address: a pair of lines, 3 bytes wide
U_UP      EQU 13                                ; not-address: a pattern sent
U_BAT     EQU 7                                 ; not-address: what is left of the batarang's drawing
U_SMALL   EQU 46                                ; not-address: what is left of a ground figure's drawing

U_ROUND   EQU 1096                              ; not-address: a fade round's cells, less their time at 28 MHz
U_SCAN    EQU 27                                ; not-address: a sprite looked at
U_BOX     EQU 1075                              ; not-address: half the box frame's drawing, less the hooks' own time
U_TILE    EQU 40                                ; not-address: a sprite cut

; the message box in cells
BOX_X     EQU 6                                 ; not-address: as above
BOX_W     EQU 20                                ; not-address: as above
BOX_Y     EQU 8                                 ; not-address: as above
BOX_H     EQU 9                                 ; not-address: as above

        ORG ROM_ORG

; ---- 0xA5E3: HL = the graphic, IX = the record (interrupts on; R bit 7 = the direction, read as early as in the game) ----
e_src:  pop de
        ld a,r
        push af
        push de
        nextreg 0x50,STATE
        ld d,0
        ld e,ixl
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        nextreg 0x50,0xFF
        pop de
        pop af
        jp SITE_LOCAL_FIG_SOURCE + 3

; ---- 0xA6BA: E = screen x, D = record y, BC = graphic, AF' = flags; (SP) = which figure ----------------------------------
e_fig:  ld (SITE_LOCAL_SP_SAVE),sp
        ex af,af'
        nextreg 0x50,STATE
        ld (V_FLAG),a
        and 63
        ld (V_PAIRS),a
        ld (V_GFX),bc
        ld a,d
        ld (V_DY),a
        ld a,(SITE_LOCAL_PANEL_X + 1)
        add a,d
        ld d,a
        ld (V_X),de                             ; and V_Y
        pop hl
        push hl
        xor a
        ld b,a
        ld a,l
        cp SITE_LOCAL_RET_SLOT1 & 0xFF
        jr z,.s
        inc b
        cp SITE_LOCAL_RET_SLOT2 & 0xFF
        jr z,.s
        inc b
.s:     ld a,b
        jr fig

; ---- 0xA78C: the climbing pictures (Batman alone): D and BC already cut at the panel's top, AF' = the pairs left ----------
e_nar:  ld (SITE_LOCAL_SP_SAVE),sp
        ex af,af'
        nextreg 0x50,STATE
        and 63
        ld (V_PAIRS),a
        ld a,(SITE_FIGURE_TABLE + 4)
        ld (V_FLAG),a
        ld hl,(SITE_FIGURE_TABLE)
        ld (V_GFX),hl
        ld hl,(SITE_LOCAL_PANEL_X)
        ld a,l
        add a,e
        ld (V_X),a
        ld a,(SITE_FIGURE_TABLE + 3)
        add a,h
        ld (V_Y),a
        xor a

fig:    ld (V_SLOT),a
        push ix
        HLIB_SPEED_IN_SP
        call begin
        xor a
        ld (V_UP),a
        ld a,(V_SLOT)
        add a,a
        add a,a
        add a,a
        add a,SLOTS
        ld ixl,a
        ld ixh,0
        ld hl,(V_GFX)
        ld a,(V_FLAG)
        rlca
        jr nc,.src
        ld a,(V_SLOT)                           ; mirrored: the record names the game's buffer, V_SRC the picture
        ld l,a
        add a,a
        add a,a
        add a,l
        add a,V_SRC
        ld l,a
        ld h,0
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
.src:   ld e,h
        ld d,T_LO >> 8
        ld a,(de)
        cp l
        jp nz,unknown
        dec d
        ld a,(de)
        or a
        jp z,unknown
        ld c,a
        call entry
        ld a,c
        cp (ix+0)
        jr z,.same
        ld (ix+0),a
        ld (ix+7),a                             ; for e_next, which clears +0
        ld a,(ix+1)
        xor 1
        ld (ix+1),a                             ; the half that is not shown
        call first
        ld a,(ix+4)
        jr z,.h
        ld a,(ix+5)
.h:     rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        push hl
        ld d,(hl)
        ld a,d
        ld (V_UP),a
        inc l
        ld a,(hl)
        inc l
        ld e,(hl)
        inc l
        ld h,(hl)
        ld l,e
        nextreg 0x50,a
        ld a,d
        ld c,0x5B
.up:    ld b,128                                ; not-address: a 4-bit pattern
        otir
        dec a
        jr nz,.up
        nextreg 0x50,STATE
        pop hl
.same:  call first
        ld a,(ix+4)
        jr z,.f
        ld a,(ix+5)
.f:     ld (V_PAT),a
        ld e,(ix+2)
        ld d,(ix+3)
        ld a,(V_X)
        call put
        ld a,(V_FLAG)                           ; the drawing's own time
        and 0x40
        ld e,U_WIDE
        jr z,.w
        ld e,U_NARROW
.w:     ld a,(V_PAIRS)
        ld d,a
        mul d,e
        ex de,hl
        ld a,(V_UP)
        ld d,a
        ld e,U_UP
        mul d,e
        or a
        sbc hl,de
        jr c,.no
        ld e,(ix+6)
        ld d,0
        ld a,(V_SLOT)                           ; the first figure also pays for e_show and its door frame
        or a
        jr nz,.nd
        ld a,(SITE_LOCAL_DOOR_FLAG)
        and 0x20
        add a,e
        ld e,a
.nd:    or a
        sbc hl,de
        jr c,.no
        jr nz,.go
.no:    ld hl,1
.go:    HLIB_SPEED_OUT_SP
        pop ix
        nextreg 0x50,0xFF
burn:   dec hl
        ld a,h
        or l
        jr nz,burn
        ret

unknown:                                        ; a picture the build does not have: the game draws it
        HLIB_SPEED_OUT_SP
        pop ix
        ld de,(V_X)
        ld a,(V_DY)
        ld d,a
        ld bc,(V_GFX)
        ld a,(V_FLAG)
        nextreg 0x50,0xFF
        bit 6,a
        ld hl,1
        jr nz,burn                              ; (the climbing pictures are all known)
        ex af,af'
        ld a,(SITE_LOCAL_PANEL_X + 1)
        jp SITE_LOCAL_FIG_WIDE + 3

first:  bit 0,(ix+1)                            ; Z: the first half of the figure's patterns is in use
        ret

entry:  ld e,a                                  ; HL = the entry of picture A
        ld d,64                                 ; not-address: its size
        mul d,e
        ld hl,IMG
        add hl,de
        ret

; ---- a new pass: LIST empty ----------------------------------------------------------------------------------------------
begin:  ld a,(V_DONE)
        or a
        ret z
        xor a
        ld (V_DONE),a
        ld (V_SMN),a
        ld (V_CUTS),a
        ld (V_BOXED),a
clear:  ld hl,LIST + 3
        ld de,5
        ld b,N_LIST
.c:     ld (hl),0x40                            ; not shown, but still 5 bytes: with bit 6 clear the next sprite starts a byte early
        add hl,de
        djnz .c
        ret

; ---- HL = a picture's entry, A = screen x (cut to a byte column), V_Y, V_FLAG bit 7 = mirrored, V_PAT, DE = place in LIST --
put:    and 0xF8
        ld c,a
        ld b,0
        ld a,(hl)
        push af
        ld a,l
        add a,4
        ld l,a
        ld a,(V_FLAG)
        and 0x80
        rrca
        rrca
        rrca
        rrca
        or (hl)
        ld (V_AT2),a
        push hl
        ld hl,16                                ; not-address: 32 - 16, the pieces' x is kept + 16
        add hl,bc
        ld (V_BX),hl
        pop hl
        ld a,(V_FLAG)
        rlca
        ld a,12                                 ; not-address: to the pieces at +16
        jr nc,.p
        ld a,36                                 ; not-address: to the mirrored ones at +40
.p:     add a,l
        ld l,a
        pop bc                                  ; B = pieces
.l:     ld a,(hl)
        inc l
        push hl
        ld hl,(V_BX)
        add hl,a
        ld a,l
        ld (de),a
        inc de
        ld a,h
        and 1
        ld c,a
        pop hl
        ld a,(V_Y)
        add a,(hl)
        inc l
        add a,32
        ld (de),a
        inc de
        ld a,(V_AT2)
        or c
        ld (de),a
        inc de
        call pattern
        djnz .l
        ret

pattern:                                        ; attributes 3 and 4 of pattern half V_PAT, V_PAT + 1
        ld a,(V_PAT)
        srl a
        ld c,a
        ld a,1
        rra
        rra                                     ; bit 7 = 4-bit, bit 6 = the half
        push af
        ld a,c
        or 0xC0
        ld (de),a
        inc de
        pop af
        and 0xC0
        ld (de),a
        inc de
        ld a,(V_PAT)
        inc a
        ld (V_PAT),a
        ret

; ---- 0xA44E: HL = graphic, DE = screen address ---------------------------------------------------------------------------
e_bat:  ld (SITE_LOCAL_SP_SAVE),sp
        ex af,af'
        nextreg 0x50,STATE
        push ix
        ld a,l
        rlca
        rlca
        rlca
        and 7
        add a,ID_BAT - 2
        ld c,a
        ld hl,LIST + 5 * L_BAT
        ld a,U_BAT
        jr stat

; ---- 0xA869: the same for a ground figure --------------------------------------------------------------------------------
e_small:
        ld (SITE_LOCAL_SP_SAVE),sp
        nextreg 0x50,STATE
        push ix
        ld h,T_SM >> 8
        ld c,(hl)
        ld hl,0
        ld a,U_SMALL
stat:   push af
        ld a,c
        ld (V_SLOT),a
        ld (V_GFX),hl
        push de
        HLIB_SPEED_IN_SP
        call begin
        pop hl                                  ; the speed, then DE below it
        pop de
        push hl
        ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld (V_X),a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or c
        ld c,a
        ld a,d
        and 7
        or c
        ld (V_Y),a
        xor a
        ld (V_FLAG),a
        ld de,(V_GFX)
        ld a,d
        or e
        jr nz,.at
        ld a,(V_SMN)                            ; ground figure n: LIST place L_SM + 2 n
        inc a
        ld (V_SMN),a
        dec a
        and 3
        ld d,a
        ld e,10                                 ; not-address: two sprites of 5 bytes
        mul d,e
        ld hl,LIST + 5 * L_SM
        add hl,de
        ex de,hl
.at:    push de
        ld a,(V_SLOT)
        call entry
        pop de
        push hl
        ld a,l
        add a,5
        ld l,a
        ld a,(hl)
        ld (V_PAT),a
        pop hl
        ld a,(V_X)
        call put
        HLIB_SPEED_OUT_SP
        pop af
        ld l,a
        ld h,0
        pop ix
        nextreg 0x50,0xFF
        jp burn

; ---- 0xB58E: the items, then the pass's sprites --------------------------------------------------------------------------
e_show: call SITE_LOCAL_ITEMS
        push af
        push bc
        push de
        push hl
        nextreg 0x50,STATE
        HLIB_SPEED_IN_SP
        call begin
        call dark
        jr nz,.light
        call clear
        jr .items
.light: ld a,(SITE_LOCAL_DOOR_FLAG)
        and 0x20
        call nz,door
.items: ld a,(SITE_LOCAL_DOOR_FLAG)
        or a
        jp p,.lit
        ld a,(SITE_LOCAL_LIGHT)
        or a
        jr z,.noit
.lit:   call items
.noit:  call show
        inc a
        ld (V_DONE),a
        ld hl,(SITE_LOCAL_PANEL_X)              ; the clip window: the panel
        ld de,(SITE_LOCAL_PANEL_X + 2)
        ld a,l
        ld (V_CLIP),a
        add a,e
        dec a
        ld (V_CLIP + 1),a
        ld a,h
        add a,d
        dec a
        ld (V_CLIP + 2),a
        ld a,h
        call clip_top
        HLIB_SPEED_OUT_SP
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_AFTER_COMMIT

dark:   ld a,(SITE_LOCAL_DOOR_FLAG)             ; Z: the game shows this room in one colour (0xA9EF): no figure is seen
        cpl
        and 0x80
        ret nz
        ld a,(SITE_LOCAL_ROOM)
        cp 3
        ld a,(SITE_LOCAL_LIGHT)
        jr nz,.t
        ld a,(SITE_LOCAL_SHADES)
.t:     and 0x80
        ret

items:  ld hl,SITE_LOCAL_FLOOR_LIST
        ld de,LIST + 5 * L_IT
        ld b,4
.i:     ld a,(hl)
        inc l
        cp N_ITEM
        jr nc,.none
        add a,P_ITEM
        ld (V_PAT),a
        push bc
        ld a,(SITE_LOCAL_PANEL_X)
        add a,(hl)
        and 0xF8
        ld c,0
        add a,32
        rl c
        ld (de),a
        inc de
        inc l
        ld a,(SITE_LOCAL_PANEL_X + 1)
        add a,(hl)
        inc l
        add a,32
        ld (de),a
        inc de
        ld a,(SITE_LOCAL_TICK)
        and 2
        ld a,ROW_ITEM
        jr z,.b
        ld a,ROW_ITEM + 0x10
.b:     or c
        ld (de),a
        inc de
        call pattern
        pop bc
        djnz .i
        ret
.none:  inc l
        inc l
        ld a,e
        add a,5
        ld e,a
        jr nc,.n
        inc d
.n:     djnz .i
        ret

door:   ld a,(SITE_LOCAL_PANEL_X)
        ld l,a
        ld a,(SITE_LOCAL_DOOR_X)
        add a,l
        ld (V_DOORX),a
        ld a,(SITE_LOCAL_PANEL_X + 1)
        ld l,a
        ld a,(SITE_LOCAL_FLOOR_Y)
        sub 48                                  ; not-address: a figure's lines
        add a,l
        ld (V_DOORY),a
        ld hl,doortab
        ld de,LIST + 5 * L_DOOR
        ld b,14                                 ; not-address: pieces
.d:     push bc
        ld a,(V_DOORX)
        add a,(hl)
        inc hl
        ld c,a
        ld a,(V_DOORY)
        add a,(hl)
        inc hl
        ld b,a
        ld a,(hl)
        inc hl
        ld (V_PAT),a
        push hl
        ld a,b                                  ; the cell's attribute
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,c
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld a,h
        add a,HW_ATTR >> 8
        ld h,a
        ld a,(hl)
        bit 6,a
        jr z,.dim
        or 8
.dim:   and 15
        add a,T_DOOR
        ld l,a
        ld h,0
        ld h,(hl)                               ; its palette offset
        ld a,c
        ld c,0
        add a,32
        rl c
        ld (de),a
        inc de
        ld a,b
        add a,32
        ld (de),a
        inc de
        ld a,h
        or c
        ld (de),a
        inc de
        call pattern
        pop hl
        pop bc
        djnz .d
        ret
doortab:
        DB 0,0,P_DOOR, 8,0,P_DOOR+1, 16,0,P_DOOR+2, 24,0,P_DOOR+3               ; not-address: dx, dy, pattern
        DB 0,8,P_DOOR+4, 0,16,P_DOOR+4, 0,24,P_DOOR+4, 0,32,P_DOOR+4, 0,40,P_DOOR+4         ; not-address: the left post
        DB 24,8,P_DOOR+5, 24,16,P_DOOR+5, 24,24,P_DOOR+5, 24,32,P_DOOR+5, 24,40,P_DOOR+5    ; not-address: the right post

; ---- every sprite off (keeps all registers) ------------------------------------------------------------------------------
sprites_off:
        push af
        push bc
        push de
        push hl
        nextreg 0x50,STATE
        HLIB_SPEED_IN_SP
        call clear
        xor a
        ld (V_SMN),a
        ld (V_DONE),a
        ld (V_CUTS),a
        ld (V_BOXED),a
        ld (V_ON),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp N_LIST
        jr nz,.h
        HLIB_SPEED_OUT_SP
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop bc
        pop af
        ret

clip_top:                                       ; A = the first line the sprites may still show in; A lost (state page mapped)
        push af
        nextreg 0x1C,2
        ld a,(V_CLIP)
        nextreg 0x19,a
        ld a,(V_CLIP + 1)
        nextreg 0x19,a
        pop af
        nextreg 0x19,a
        ld a,(V_CLIP + 2)
        nextreg 0x19,a
        ret

; ---- 0xAE64: the hatched panel is copied over the old one, eight lines at a time; the sprites go with the lines -----------
e_old:  nextreg 0x50,STATE
        ld a,(V_ON)
        or a
        jr nz,.on
        nextreg 0x50,0xFF
        call SITE_COPIER_ENTRY
        jp SITE_LOCAL_PANEL_COPY + 3
.on:    call fast                               ; all but the copying at 28 MHz: the panel's end keeps its time
        ld hl,(SITE_COPIER_ENTRY + 1)           ; bytes to copy
        ld (V_LEFT),hl
        ld (V_BYTES),hl
        ld hl,SITE_BUFFER_BASE
        ld (V_FROM),hl
        ld hl,SITE_LOCAL_COPIER_LINES
        ld (V_LINES),hl
        ld a,(SITE_LOCAL_PANEL_X + 1)
        ld (V_TOP),a
.band:  ld hl,(V_FROM)
        ld (SITE_COPIER_ENTRY + 8),hl
        ld hl,(V_LINES)
        ld (SITE_COPIER_ENTRY + 11),hl
        ld a,(SITE_LOCAL_PANEL_X + 2)           ; width in pixels = bytes in 8 lines
        ld e,a
        ld d,0
        ld hl,(V_LEFT)
        or a
        sbc hl,de
        jr nc,.full
        add hl,de
        ex de,hl
        ld hl,0
.full:  ld (V_LEFT),hl
        ld (SITE_COPIER_ENTRY + 1),de
        ld hl,(V_FROM)
        add hl,de
        ld (V_FROM),hl
        ld hl,(V_LINES)
        ld a,16                                 ; not-address: 8 lines of 2 bytes
        add hl,a
        ld (V_LINES),hl
        ld hl,(V_LEFT)                          ; the last lines are copied fast: that pays for the rest
        ld a,h
        or l
        jr z,.last
        ld a,(V_SPEED)
        nextreg 0x07,a
.last:  call SITE_COPIER_ENTRY
        nextreg 0x07,3
        ld a,(V_TOP)
        add a,8
        ld (V_TOP),a
        call clip_top
        ld hl,(V_LEFT)
        ld a,h
        or l
        jr nz,.band
        ld hl,(V_BYTES)                         ; the operands as they were
        ld (SITE_COPIER_ENTRY + 1),hl
        ld hl,SITE_BUFFER_BASE
        ld (SITE_COPIER_ENTRY + 8),hl
        ld hl,SITE_LOCAL_COPIER_LINES
        ld (SITE_COPIER_ENTRY + 11),hl
        ld a,(V_SPEED)
        nextreg 0x07,a
        call sprites_off                        ; gives slot 0 back
        jp SITE_LOCAL_PANEL_COPY + 3

; ---- 0x9BF6: all cells to the colour at HL', three rows at a time (0xE597 as the game runs it) ------------------------------
e_fill: nextreg 0x50,STATE
        ld a,(V_ON)
        or a
        jr nz,.on
        nextreg 0x50,0xFF
        ld hl,HW_ATTR
        jp SITE_ATTR_WRITER + 3
.on:    call fast                               ; the filling itself at the game's speed, but for the last rows: they pay for the rest
        exx
        ld a,(hl)
        inc hl
        exx
        ld hl,HW_ATTR
        ld de,HW_ATTR + 1
        ld (hl),a
        ld bc,95                                ; not-address: three rows less the first cell
        xor a
.r:     push af
        cp 168                                  ; not-address: line of the last three rows
        jr z,.last
        ld a,(V_SPEED)
        nextreg 0x07,a
.last:  ldir
        nextreg 0x07,3
        pop af
        add a,24                                ; not-address: lines
        push af
        call clip_top
        pop af
        ld bc,96                                ; not-address: three rows
        cp 192                                  ; not-address: the screen's lines
        jr nz,.r
        ld bc,0
        ld a,(V_SPEED)
        nextreg 0x07,a
        call sprites_off
        exx
        dec hl
        ld a,(hl)
        inc hl
        ret

; ---- 0xAFE9 .. 0xB01A: a round of the fade: at 28 MHz, then the figures lose the cells it took; the round's own time kept ------
e_round:
        nextreg 0x50,STATE
        ld a,(V_ON)
        or a
        call nz,fast
        nextreg 0x50,0xFF
        ld hl,HW_ATTR
        jp SITE_LOCAL_FADE_ROUND + 3

e_next: nextreg 0x50,STATE
        ld a,(V_ON)
        or a
        jr z,.off
        push af
        push de
        push hl
        push ix
        ld a,1
        ld (V_FADE),a
        xor a
        ld (V_TILES),a
        ld (V_SCAN),a
        call cutall
        xor a
        ld (V_FADE),a
        ld (SLOTS),a                            ; the patterns on show are cut: every figure's are sent again
        ld (SLOTS + 8),a
        ld (SLOTS + 16),a
        ld hl,U_ROUND
        call less
        jr c,.done
        ld a,(V_SPEED)
        nextreg 0x07,a
.w:     dec hl
        ld a,h
        or l
        jr nz,.w
.done:  ld a,(V_SPEED)
        nextreg 0x07,a
        pop ix
        pop hl
        pop de
        pop af
.off:   nextreg 0x50,0xFF
        pop bc
        dec b
        jp nz,SITE_LOCAL_FADE_WAIT
        jp SITE_LOCAL_FADE_NEXT + 3

fast:   ld bc,HW_PORT_NEXT_REG_SELECT           ; 28 MHz, the caller's speed in V_SPEED; A, B, C lost
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SPEED),a
        nextreg 0x07,3
        ret

; ---- 0xAEF1: the message box is about to be drawn: the sprites under it are cut into patterns no sprite shows ------------------
e_msg:  push af
        push bc
        push ix
        nextreg 0x50,STATE
        ld a,(V_ON)
        or a
        jr z,.game
        call fast
        xor a
        ld (V_SCAN),a
        ld (V_TILES),a
        inc a
        ld (V_BOXED),a
        call cutall
        ld a,(V_SPEED)
        nextreg 0x07,a
        ld hl,U_BOX                             ; the frame is drawn at twice the game's speed: that pays for the cutting,
        call less                               ; and what is left of it is waited for here
        jr c,.drawn
.w:     dec hl
        ld a,h
        or l
        jr nz,.w
.drawn: ld a,(V_SPEED)
        cp 3
        jr z,.game
        inc a
        nextreg 0x07,a
.game:  pop ix
        pop bc
        pop af
        ld hl,0x0806                            ; not-address: the box's first and last cell, as the displaced instructions
        ld de,0x1019                            ; not-address: as above
        call SITE_LOCAL_BOX_FRAME
        push af
        ld a,(V_ON)
        or a
        jr z,.same
        ld a,(V_SPEED)
        nextreg 0x07,a
.same:  pop af
        nextreg 0x50,0xFF
        jp SITE_LOCAL_MESSAGE + 9

less:   ld a,(V_TILES)                          ; HL less the units of the sprites cut and looked at; carry or HL = 0: none left
        ld e,a
        ld d,U_TILE
        mul d,e
        or a
        sbc hl,de
        ret c
        ld a,(V_SCAN)
        ld e,a
        ld d,U_SCAN
        mul d,e
        or a
        sbc hl,de
        ret c
        ret nz
        scf
        ret

; ---- 0xAF02: the box is filled: now the cut sprites show ----------------------------------------------------------------------
e_box:  call SITE_LOCAL_BOX_FILLER
        push af
        push bc
        push hl
        nextreg 0x50,STATE
        HLIB_SPEED_IN_SP
        call show
        HLIB_SPEED_OUT_SP
        nextreg 0x50,0xFF
        pop hl
        pop bc
        pop af
        jp SITE_LOCAL_BOX_FILL + 3

show:   ld bc,HW_PORT_SPRITE_SLOT               ; LIST to the sprites
        ld a,1
        ld (V_ON),a
        xor a
        out (c),a
        ld hl,LIST
        ld bc,((5 * N_LIST & 0xFF) << 8) | 0x57 ; not-address: 315 bytes: 59, then 256
        otir
        otir
        ret

; ---- every sprite of LIST loses the cells that are covered: by the box (V_BOXED), by the fade (V_FADE) ----------------------
cutall: ld a,(V_CUTS)
        or a
        jr nz,.on
        inc a
        ld (V_CUTS),a
        xor a
        ld (V_CUT),a
        ld hl,ORG_
        ld b,N_LIST
.o:     ld (hl),a
        inc l
        djnz .o
.on:    xor a
        ld (V_I),a
        ld ix,LIST
.e:     bit 7,(ix+3)
        call nz,cutone
        ld de,5
        add ix,de
        ld a,(V_I)
        inc a
        ld (V_I),a
        cp N_LIST
        jr nz,.e
        ret

cutone: ld hl,V_SCAN
        inc (hl)
        ld l,(ix+0)                             ; its first cell, + 4 (sprite units), and how far in it stands
        ld a,(ix+2)
        and 1
        ld h,a
        ld a,l
        and 7
        ld (V_PX),a
        srl h
        rr l
        srl l
        srl l
        ld a,l
        ld (V_CX),a
        ld a,(ix+1)
        ld b,a
        and 7
        ld (V_PY),a
        ld a,b
        rrca
        rrca
        rrca
        and 31
        ld (V_CY),a
        ld hl,CELLS                             ; 3 x 3 cells: 1 = covered
        xor a
        ld (V_ANY),a
        ld (V_FREE),a
        ld b,0                                  ; row
.y:     ld c,0                                  ; column
.x:     call covered
        ld (hl),a
        inc l
        ld d,a
        ld a,c                                  ; a third column or row counts only when the sprite reaches it
        cp 2
        jr nz,.c
        ld a,(V_PX)
        or a
        jr z,.n
.c:     ld a,b
        cp 2
        jr nz,.r
        ld a,(V_PY)
        or a
        jr z,.n
.r:     ld a,d
        or a
        ld a,1
        jr z,.f
        ld (V_ANY),a
        jr .n
.f:     ld (V_FREE),a
.n:     inc c
        ld a,c
        cp 3
        jr nz,.x
        inc b
        ld a,b
        cp 3
        jr nz,.y
        ld a,(V_ANY)
        or a
        ret z
        ld a,(V_FREE)
        or a
        jr nz,.cut
.off:   ld (ix+3),0x40                          ; wholly covered
        jp .attr
.cut:   ld a,(V_I)                              ; which pattern half it may change
        ld l,a
        ld h,ORG_ >> 8
        ld a,(hl)
        or a
        jr nz,.own
        ld a,(V_FADE)
        or a
        jr z,.new
        ld a,(V_I)
        cp 3 * N_FIG
        jr c,.own                               ; a figure's own, in place
.new:   ld a,(V_CUT)                            ; one no sprite shows: a figure's other half
        cp 3 * N_FIG
        jr nc,.off
        push hl
        ld hl,SLOTS + 1
.hs:    sub N_FIG
        jr c,.hf
        ld de,8
        add hl,de
        jr .hs
.hf:    add a,N_FIG
        ld c,a
        bit 0,(hl)
        ld a,l
        jr nz,.h1                               ; half 1 in use: +4, the first pattern of half 0; else +5
        inc a
.h1:    add a,3
        ld l,a
        ld a,(hl)
        add a,c
        ld (V_NEW),a
        ld hl,V_CUT
        inc (hl)
        call half
        pop hl
        or 0x80
        ld (hl),a                               ; the pattern it had
        push hl
        ld a,(V_NEW)
        ld (V_PAT),a
        push ix
        pop de
        inc de
        inc de
        inc de
        call pattern
        pop hl
.own:   call half
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_I)                              ; where the whole pattern's bytes are
        cp 3 * N_FIG
        jr nc,.stat
        ld hl,SLOTS + 7                         ; the picture shown (kept there past the first round)
.fs:    sub N_FIG
        jr c,.ff
        ld de,8
        add hl,de
        jr .fs
.ff:    add a,N_FIG
        ld c,a
        ld a,(hl)
        call entry
        inc l
        ld a,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        jr .have
.stat:  ld a,(hl)
        and 127
        sub P_STAT
        ld c,a
        ld de,0
        ld a,PAGE_ST
.have:  nextreg 0x53,a                          ; at 0x6000: interrupts may come, the game's code and data there are not used now
        ld l,0
        ld h,c
        srl h
        rr l                                    ; 128 bytes a pattern
        add hl,de
        ld a,h
        or 0x60                                 ; not-address: slot 3
        ld h,a
        xor a
        ld (V_ROWS),a
        ld a,(V_PY)
        ld b,a                                  ; line of the cell the row is in
        ld de,CELLS
        push de
        call mask
.row:   ld de,MASK
        DUP 8
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc e
        EDUP
        ld a,(V_ROWS)
        inc a
        cp 16
        jr z,.sent
        ld (V_ROWS),a
        inc b
        ld a,b
        cp 8
        jr nz,.row
        ld b,0
        pop de
        ld a,e
        add a,3
        ld e,a
        push de
        call mask
        jr .row
.sent:  pop de
        nextreg 0x53,LOW_PAGE
        ld hl,V_TILES
        inc (hl)
.attr:  ld a,(V_FADE)                           ; the box: shown with the box itself (e_box)
        or a
        ret z
        ld a,(V_I)
        nextreg 0x34,a
        ld a,(ix+3)
        nextreg 0x38,a
        ld a,(ix+4)
        nextreg 0x39,a
        ret

half:   ld a,(ix+4)                             ; A = the pattern half entry IX shows
        rlca
        rlca                                    ; carry = the half
        ld a,(ix+3)
        rla
        and 127
        ret

mask:   push bc                                 ; DE = a row of three cells -> MASK: 8 pattern bytes, 0 where covered
        push hl
        ld a,(V_PX)
        ld c,a                                  ; pixel in the cell
        ld hl,MASK
        ld b,16
        bit 3,(ix+2)
        jr nz,.back
.p:     call .bit
        rld                                     ; two pixels a byte, the left one high
        bit 0,b
        jr z,.p1
        inc l
.p1:    djnz .p
        pop hl
        pop bc
        ret
.back:  ld hl,MASK + 7                          ; mirrored: from the last byte back, the left pixel low
.q:     call .bit
        rrd
        bit 0,b
        jr z,.q1
        dec l
.q1:    djnz .q
        pop hl
        pop bc
        ret
.bit:   ld a,(de)
        dec a
        and 15                                  ; covered (1): 0; free (0): 15
        inc c
        bit 3,c
        ret z
        ld c,0
        inc e
        ret

covered:                                        ; B, C = row, column of the 3 x 3 -> A = 1: that cell is covered
        push hl
        push bc
        ld a,(V_CX)
        add a,c
        sub 4
        ld c,a                                  ; the screen's cell
        ld a,(V_CY)
        add a,b
        sub 4
        ld b,a
        ld a,(V_BOXED)
        or a
        jr z,.nb
        ld a,c
        sub BOX_X
        cp BOX_W
        jr nc,.nb
        ld a,b
        sub BOX_Y
        cp BOX_H
        jr c,.yes
.nb:    ld a,(V_FADE)
        or a
        jr z,.no
        ld a,c
        cp 32
        jr nc,.no
        ld a,b
        cp 24
        jr nc,.no
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld a,h
        or HW_ATTR >> 8
        ld h,a
        ld a,(SITE_LOCAL_OPERAND_FADE)
        cp (hl)
        jr nz,.no
.yes:   ld a,1
        jr .end
.no:    xor a
.end:   pop bc
        pop hl
        ret
rom_end:

; ---- start-up, once, in the loader stub ----------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin (z80tonex.STUB_ORG + 0x1000)
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 transparent
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,P_STAT / 2                         ; not-address: the patterns that never change
        out (c),a
        nextreg 0x50,PAGE_ST
        ld hl,0
        ld c,0x5B
        ld a,(128 - P_STAT) / 2                 ; not-address: blocks of 256 bytes
.b:     ld b,0
        otir
        dec a
        jr nz,.b
        nextreg 0x50,0xFF
        nextreg 0x15,0x01                       ; sprites on, over the ULA; the higher number in front
        ret
; One fixed colour a figure kind (RRRGGGBB), never read from the screen: index 1 the figure, 2 the paper inside its body, 3 the
; outline. Change after a board test here and in nexclash/batman_the_caped_crusader.py KINDS together (verify compares them).
BODY      EQU 0x00                              ; not-address: black, the paper inside a figure
OUTLINE   EQU 0x00                              ; not-address: black, every figure's outline
        MACRO FIGSET ink
        DB 0, ink, BODY, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        ENDM
; The items' and the door frame's own cell colours: index 1 / 2 the paper of a bright / a normal cell, 4-9 inks 2-7, 10-15 bright 2-7.
        MACRO ITEMSET bright, dim
        DB 0, bright, dim, 0, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF
        ENDM
figpal:
        FIGSET 0xB6                             ; not-address: 0 Batman: dark white (the owner's player colour)
        FIGSET 0xFC                             ; not-address: 1 the man in striped trousers: bright yellow
        FIGSET 0x1F                             ; not-address: 2 the man with the balloon: bright cyan
        FIGSET 0x1C                             ; not-address: 3 the small ground figures: bright green
        FIGSET 0xFF                             ; not-address: 4 the batarang: bright white
        ITEMSET 0x00, 0x00                      ; not-address: 5 items, the cells' black paper
        ITEMSET 0xE0, 0xA0                      ; not-address: 6 items, the game's red paper by turns
        FIGSET 0xFF                             ; not-address: 7 door frame: ink 7 bright
        FIGSET 0xB6                             ; not-address: 8 ink 7
        FIGSET 0x1F                             ; not-address: 9 ink 5 bright
        FIGSET 0x16                             ; not-address: 10 ink 5
        FIGSET 0xFC                             ; not-address: 11 ink 6 bright
        FIGSET 0xB4                             ; not-address: 12 ink 6
        FIGSET 0xE0                             ; not-address: 13 ink 2 bright
        FIGSET 0xA0                             ; not-address: 14 ink 2
        FIGSET 0x1C                             ; not-address: 15 ink 4
setup_end:

        SAVEBIN "btcc_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "btcc_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

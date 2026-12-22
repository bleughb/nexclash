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
;   e_old, e_fade, e_end   the panel turns to hatching, a screen fades, the game ends: every sprite off.
;   e_msg            the message box opens over the panel: the sprites under it are hidden or cut at its edge.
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
SCR_PAGE  EQU 10                                ; not-address: the ULA screen's own page (bank 5), slot 2 outside e_msg's cutting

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
V_CUT     EQU 0x0020                            ; not-address: patterns cut under the message box
V_I       EQU 0x0021                            ; not-address: entry of LIST
V_E0      EQU 0x0022                            ; not-address: screen x of a row's first pixel (sprite units)
V_STEP    EQU 0x0023                            ; not-address: +1, or -1 for a mirrored sprite
V_ROWS    EQU 0x0024                            ; not-address: rows left
V_NEW     EQU 0x0025                            ; not-address: the cut pattern's half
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

; the message box in sprite units (x + 32, y + 32): cells 6-25, rows 8-16
BOX_X     EQU 6 * 8 + 32                        ; not-address: as above
BOX_W     EQU 20 * 8                            ; not-address: as above
BOX_Y     EQU 8 * 8 + 32                        ; not-address: as above
BOX_H     EQU 9 * 8                             ; not-address: as above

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
.noit:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,LIST
        ld bc,((5 * N_LIST & 0xFF) << 8) | 0x57 ; not-address: 315 bytes: 59, then 256
        otir
        otir
        inc a
        ld (V_DONE),a
        nextreg 0x1C,2                          ; the clip window: the panel
        ld hl,(SITE_LOCAL_PANEL_X)
        ld de,(SITE_LOCAL_PANEL_X + 2)
        ld a,l
        nextreg 0x19,a
        add a,e
        dec a
        nextreg 0x19,a
        ld a,h
        nextreg 0x19,a
        add a,d
        dec a
        nextreg 0x19,a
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
        call clear
        xor a
        ld (V_SMN),a
        ld (V_DONE),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp N_LIST
        jr nz,.h
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop bc
        pop af
        ret

e_old:  di                                      ; 0xAE52: the finished panel
        call sprites_off
        ld hl,SITE_BUFFER_BASE
        jp SITE_LOCAL_PANEL_OLD + 4

e_fade: call sprites_off                               ; 0xAFD3: A = the colour the screen fades to
        ei
        ld (SITE_LOCAL_OPERAND_FADE),a
        jp SITE_LOCAL_FADE + 4

e_end:  out (HW_PORT_ULA),a                     ; 0xB5D0: the end of a game
        ld (SITE_LOCAL_SOUND),a
        call sprites_off
        jp SITE_LOCAL_END + 5

; ---- 0xAEF1: the message box is about to open: the sprites under it --------------------------------------------------------
e_msg:  push af
        push bc
        push de
        push hl
        push ix
        nextreg 0x50,STATE
        HLIB_SPEED_IN_SP
        xor a
        ld (V_CUT),a
        ld (V_I),a
        ld ix,LIST
.e:     bit 7,(ix+3)
        jp z,.next
        bit 0,(ix+2)
        jp nz,.next                             ; x 256 and more: right of the box
        ld a,(ix+0)
        cp BOX_X + BOX_W
        jp nc,.next
        cp BOX_X - 15
        jp c,.next
        ld a,(ix+1)
        cp BOX_Y + BOX_H
        jp nc,.next
        cp BOX_Y - 15
        jp c,.next
        cp BOX_Y                                ; wholly under it?
        jr c,.cut
        cp BOX_Y + BOX_H - 15
        jr nc,.cut
        ld a,(ix+0)
        cp BOX_X
        jr c,.cut
        cp BOX_X + BOX_W - 15
        jr nc,.cut
.off:   ld (ix+3),0x40
        ld a,(V_I)
        nextreg 0x34,a
        nextreg 0x38,0
        jp .next
.cut:   ld a,(V_CUT)
        cp 3 * N_FIG
        jr nc,.off
        ld hl,SLOTS + 1                         ; the cut pattern goes to a half no sprite shows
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
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_CUT)
        inc a
        ld (V_CUT),a
        ld a,(V_I)                              ; where the pattern's bytes are
        cp 3 * N_FIG
        jr nc,.stat
        ld hl,SLOTS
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
.stat:  ld a,(ix+4)
        rlca
        rlca                                    ; carry = the half
        ld a,(ix+3)
        rla
        and 127
        sub P_STAT
        ld c,a
        ld de,0
        ld a,PAGE_ST
.have:  nextreg 0x52,a
        ld l,0
        ld h,c
        srl h
        rr l                                    ; 128 bytes a pattern
        add hl,de
        ld a,h
        or HW_SCREEN >> 8
        ld h,a
        ld a,(ix+0)
        ld c,1
        bit 3,(ix+2)
        jr z,.dir
        add a,15
        ld c,-1
.dir:   ld (V_E0),a
        ld a,c
        ld (V_STEP),a
        ld a,16
        ld (V_ROWS),a
        ld d,(ix+1)
.row:   ld a,(V_E0)
        ld e,a
        ld b,8                                  ; not-address: bytes a row
.byte:  ld c,(hl)
        inc hl
        ld a,d
        sub BOX_Y
        cp BOX_H
        jr nc,.all
        ld a,e
        sub BOX_X
        cp BOX_W
        jr nc,.p1
        ld a,c
        and 0x0F
        ld c,a
.p1:    ld a,(V_STEP)
        add a,e
        ld e,a
        sub BOX_X
        cp BOX_W
        jr nc,.p2
        ld a,c
        and 0xF0
        ld c,a
.p2:    ld a,(V_STEP)
        add a,e
        ld e,a
.all:   ld a,c
        out (0x5B),a
        djnz .byte
        inc d
        ld a,(V_ROWS)
        dec a
        ld (V_ROWS),a
        jr nz,.row
        nextreg 0x52,SCR_PAGE
        ld a,(V_I)
        nextreg 0x34,a
        ld a,(V_NEW)
        ld (V_PAT),a
        push ix
        pop de
        inc de
        inc de
        inc de
        call pattern
        ld a,(ix+3)
        nextreg 0x38,a
        ld a,(ix+4)
        nextreg 0x39,a
.next:  ld de,5
        add ix,de
        ld a,(V_I)
        inc a
        ld (V_I),a
        cp N_LIST
        jp nz,.e
        HLIB_SPEED_OUT_SP
        nextreg 0x50,0xFF
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,0x0806                            ; not-address: the box's first cell, as the displaced instruction
        jp SITE_LOCAL_MESSAGE + 3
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

; Under Ground (System 4, 48K) - every figure as hardware sprites (games/underground.md).
; Every game address is a SITE_* name (docs/sites/underground.json); hardware values are HW_* names.
; The game XORs 16 x 16 figures on the screen with two copies of one plotter, most of them from two drawing lists (creatures,
; then player and shot, each behind a HALT), and takes a figure off by drawing it again. Both plotters still run, with their
; stores turned into CP (HL): the same time and the same number of instructions, nothing on the screen. The patch:
; - e_listp / e_listc (the head of a list, HALT included): the whole list is read right after the interrupt, each entry
;   switches a figure (picture, x, y) on or off, and the sprites change above the picture;
; - e_draw / e_drawc (the calls of the plotters outside the lists): the same for one figure, at once, the beam not on it;
;   only a puff or the drop taken off waits for its next draw, which follows, so it does not blink;
; - e_piece: an object laid in the panel is drawn by the game's own plotter: the stores are put back for that one draw;
; - e_wipe: the sprites' clip window closes with the wipe after a death; e_room, e_ending, e_title: every sprite off.
; - e_flash: at a death the game turns every cell of the room bright green: at the death's first sound, right behind it, the
;   sprites change to the second sprite palette (every colour bright green, black stays; row 15 as in the first, for the
;   white puffs that follow). hide_sprites (new room, title, the end of the wipe) switches the first palette back.
; Each figure has five sprites: its shape in black one pixel up, down, left and right (the outline), then the figure.
; Code in the alt ROM image; list, variables and stack in a page of the Next's own at slot 3 while a hook runs, so the game's
; memory stays as the original's. Interrupts stay on: the game's handler (0xEEEE up, ROM routines) needs nothing in slot 3.

        DEVICE ZXSPECTRUMNEXT

ORGROM  EQU 0x386E      ; not-address: the free block of the 48K ROM
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
SWIN    EQU 0xA000      ; not-address: slot 5, the pattern pages' window at the start
PATPAGE EQU 26          ; not-address: bank 13: 128 patterns of 128 bytes, in two pages

; the list: 16 places of 8 bytes (see 'place' below), each with its own five sprites: a later place is in front
SPAGE   EQU 21          ; the page, z80tonex.STUB_PAGE_HI, all zero at the start
GAMEPG  EQU 11          ; the game's own page of slot 3 (bank 5)
STATE   EQU 0x7E00      ; not-address: in that page
LIST    EQU STATE       ; not-address: +0 flags (bit 0 on, bit 1 changed, bit 2: x - 256), +1 x, +2 y, +3 picture, +4 palette row * 16
NPLACE  EQU 16
V_SP    EQU STATE + 0x80        ; not-address: 2: the game's stack
V_SPD   EQU STATE + 0x82        ; not-address: the caller's CPU speed
V_COL   EQU STATE + 0x83        ; not-address: the colour of a figure drawn outside the lists
V_OWE   EQU STATE + 0x85        ; not-address: lines a draw took too long
V_PLOT  EQU STATE + 0x8C        ; not-address: 2: the plotter to run
V_LINE  EQU STATE + 0x8E        ; not-address: 2: the beam's line at a draw's start
T_DRAW  EQU 16                  ; not-address: lines the plotter takes unshifted, less the hook's own way in and out
V_DROP  EQU STATE + 0x84        ; not-address: figures that found no place
HLIB_V_R EQU STATE + 0x88       ; not-address: 3
HSTK    EQU STATE + 0x170       ; not-address: the hooks' stack, down from here

; places
P_OBJ   EQU 0                   ; 2: the room's object
P_CRE   EQU 2                   ; 8: creatures, hunter, drop and what they leave
P_SHOT  EQU 10                  ; 4: shot, puffs, the menu's pointer
P_PLAY  EQU 14                  ; 2: the player
; pictures (numbers in the graphics table)
G_SHOT  EQU 14
G_CRE   EQU 17
G_DROP_END EQU 19               ; 17 and 18: the drop
G_OBJ   EQU 23
G_OBJ_END EQU 33
G_NUM   EQU 104
G_POINT EQU 104
ROW_WHITE EQU 0xF0              ; not-address: palette rows: 1-7 the Spectrum inks, 9-15 bright, 8 black, 0 an object's own colours
ROW_BLACK EQU 0x80              ; not-address
ROW_PLAYER EQU 0x00             ; not-address: row 0, index 1 (no object's quarter is dim blue): white, green in the flash
OP_STORE EQU 0x77               ; LD (HL),A
OP_QUIET EQU 0xBE               ; CP (HL)

; R as the original leaves it (the game takes random numbers from it): deltas mod 128, measured by hooklib.r_check
D_LIST  EQU 103         ; not-address
D_DRAW  EQU 78          ; not-address
D_PIECE EQU 109         ; not-address
D_ROOM  EQU 103         ; not-address
D_CLEAR EQU 103         ; not-address
D_WIPE  EQU 103         ; not-address
FLASH_M1 EQU 5          ; not-address: M1s from e_flash's CALL to its LD A,R, both counted
PAL_ONE EQU 0x20        ; not-address: NR 0x43: the first sprite palette shown
PAL_TWO EQU 0x28        ; not-address: NR 0x43: the second sprite palette shown

        INCLUDE "lib/hlib_speed.asm"

        ORG ORGROM
        INCLUDE "lib/hlib_r.asm"
        MACRO ENTER
        nextreg HW_NR_MMU0 + 3,SPAGE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        call h_enter
        ENDM
        MACRO LEAVE delta
        ld a,delta
        call h_leave
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0 + 3,GAMEPG
        ENDM
h_enter:
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        ret
h_leave:
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        HLIB_R_OUT
        ret

e_listp:
        ld (SITE_LOCAL_PLAYER_LIST_NEXT_PTR),ix
        halt
        ENTER
        call h_list
        LEAVE D_LIST
        jp SITE_LOCAL_PLAYER_LIST_LOOP

e_listc:
        ld (SITE_LOCAL_CREATURE_LIST_NEXT_PTR),ix
        halt
        ENTER
        call h_list
        LEAVE D_LIST
        jp SITE_LOCAL_CREATURE_LIST_LOOP

; a draw outside the lists. The plotter, which stores nothing, runs at 28 MHz too, and the time that wins pays for the hook:
; the caller gets its turn back when the original's plotter would have ended (h_wait)
e_draw: ld de,SITE_PLOTTER_ENTRY
        jr h_direct
e_drawc:
        ld de,SITE_LOCAL_PLOTTER_CREATURE
        nop                     ; as many instructions as e_draw (R)
h_direct:                       ; DE, F and A are the plotter's own from its first instructions on
        nextreg HW_NR_MMU0 + 3,SPAGE
        ld (V_PLOT),de
        ex af,af'
        ld (V_COL),a
        ex af,af'
        ENTER
        call h_line
        ld (V_LINE),hl
        call h_draw
        xor a                   ; R so that the plotter's own count, which varies, comes on top of it
        call hlib_r_set
        HLIB_R_OUT
        ld bc,(HSTK - 4)        ; ENTER's BC and HL
        ld hl,(HSTK - 8)
        ld de,.back
        push de
        ld de,(V_PLOT)
        push de
        ret                     ; into the plotter, then on here
.back:  push af
        push bc
        push de
        push hl
        HLIB_R_IN
        call h_wait
        ld a,D_DRAW
        call h_leave
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0 + 3,GAMEPG
        ret

; the plotter's stores back for one draw (it lands on whole cells of the panel, outside every figure's way)
e_piece:
        nextreg HW_NR_MMU0 + 3,SPAGE
        push af
        ld a,OP_STORE
        call h_store
        pop af
        call SITE_PLOTTER_ENTRY
        HLIB_R_IN
        push af
        ld a,OP_QUIET
        call h_store
        ld a,D_PIECE
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0 + 3,GAMEPG
        ret
h_store:
        ld (SITE_LOCAL_STORE_PLAYER_CELL),a
        ld (SITE_LOCAL_STORE_PLAYER_RIGHT),a
        ld (SITE_LOCAL_STORE_PLAYER_MIDDLE),a
        ld (SITE_LOCAL_STORE_PLAYER_LEFT),a
        ret

e_room: ENTER
        call hide_sprites
        LEAVE D_ROOM
        push hl
        ld hl,SITE_LOCAL_ROOM_CELLS
        jp SITE_LOCAL_ROOM_GOES_ON

e_ending:
        ENTER
        call hide_sprites
        LEAVE D_CLEAR
        ld hl,HW_ATTR
        jp SITE_LOCAL_ENDING_CLEAR + 3

e_title:
        ENTER
        call hide_sprites
        LEAVE D_CLEAR
        ld hl,HW_ATTR
        jp SITE_LOCAL_TITLE_CLEAR + 3

; CALL in place of the death's first sound (the room is green by now). The sound begins DI, ... XOR A: A and F are free
e_flash:
        nextreg 0x43,PAL_TWO
        ld a,r                  ; R as the original's one CALL leaves it (bit 7 of R is never set)
        sub FLASH_M1
        and 0x7F
        ld r,a
        jp SITE_LOCAL_SOUND_ENTRY

e_wipe: ENTER
        ld hl,(V_SP)
        inc hl
        ld a,11                 ; steps done: 1 to 10; as many cells are gone on every side
        sub (hl)
        call h_wipe
        LEAVE D_WIPE
        ld hl,SITE_LOCAL_WIPE_DELAY
        jp SITE_LOCAL_WIPE_STEP + 3

; ---- a drawing list at IX: every entry switched, then the changes shown (right after the interrupt: the beam is below)
h_list: push ix
.l:     ld c,(ix+0)
        ld a,c
        inc a
        jr z,.end
        ld b,(ix+1)
        ld l,(ix+2)
        ld h,(ix+3)
        ld a,(ix+4)
        call h_switch
        ld bc,5
        add ix,bc
        jr .l
.end:   pop ix
neg_list:
        jr h_show

; ---- one figure drawn outside the lists
h_draw: ld bc,(HSTK - 4)        ; ENTER's BC and HL: y, x; the graphic
        ld hl,(HSTK - 8)
        ld a,(V_COL)
        push hl
        push bc
        call h_switch
        pop bc
        pop hl
        push af
        ld a,c                  ; a puff past the right edge: the original's screen address runs on, so the part beyond the
        cp 241                  ; edge shows at the left, a character row lower: a second figure, 256 pixels to the left
        jr c,.whole
        ld a,b
        add a,8
        ld b,a
        ld a,(V_COL)
        call h_switch
        jr z,.whole
        ld a,l
        and 0xF8
        ld l,a
        set 2,(hl)
.whole: pop af
        jr nz,.on
        ld a,d
        sub G_SHOT
        cp G_DROP_END - G_SHOT
        ret c                   ; a puff or the drop taken off: drawn again at once in its next place, both change together
.on:    ld hl,LIST
        ld b,NPLACE
.w:     bit 1,(hl)
        call nz,h_beam
        ld a,l
        add a,8
        ld l,a
        djnz .w
        ; and on into h_show

; ---- every changed place to its five sprites
h_show: ld hl,LIST
        ld c,0                  ; sprite number
.l:     bit 1,(hl)
        jr z,.next
        res 1,(hl)
        ld a,c
        nextreg 0x34,a
        bit 0,(hl)
        jr nz,.on
        ld b,5
.off:   nextreg 0x78,0
        djnz .off
        jr .next
.on:    push bc
        push hl
        ld d,(hl)
        inc l
        ld a,(hl)
        add a,32
        ld e,a
        ld a,0
        adc a,a
        bit 2,d
        jr z,.right
        xor a                   ; the second part: 256 to the left
.right: ld d,a                  ; DE = sprite x
        inc l
        ld a,(hl)
        add a,32
        ld b,a                  ; B = sprite y
        inc l
        ld a,(hl)               ; picture N: attribute 3 = shown, 5 bytes, N >> 1; attribute 4 = 4 bits, N & 1 in bit 6
        inc l
        ld c,(hl)               ; C = palette row
        push bc
        ld l,0x80
        srl a
        jr nc,.even
        ld l,0xC0
.even:  or 0xC0
        ld h,a
.edges: dec b                   ; the build without outlines: the moves are NOPs, the copies lie under the figure
        call h_edge
        inc b
        inc b
        call h_edge
        dec b
        dec de
        call h_edge
        inc de
        inc de
        call h_edge
        dec de
.body:  pop bc
        ld a,d
        or c
        call h_one
        pop hl
        pop bc
.next:  ld a,c
        add a,5
        ld c,a
        ld a,l
        add a,8
        ld l,a
        jp p,.l                 ; NPLACE * 8 is 128
        ret

; one black copy at DE, B: H = attribute 3, L = attribute 4
h_edge: ld a,d
        or ROW_BLACK
h_one:  ld c,a
        ld a,e
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,c
        nextreg 0x37,a
        ld a,l
        nextreg 0x39,a
        ld a,h
        nextreg 0x78,a          ; and the next sprite
        ret

; ---- a figure drawn: BC = y x, HL = its graphic, A = its colour. Drawn there already: off; else on. NZ: on
h_switch:
        ld e,a
        ld a,h
        cp SITE_LOCAL_POINTER_GFX >> 8
        ld d,G_POINT
        jr z,.known
        sub SITE_GFX_TABLE >> 8
        ret c                   ; the empty picture in the printer buffer: nothing to show
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or d
        sub (SITE_GFX_TABLE & 0xFF) >> 5
        cp G_NUM
        jr c,.in
        xor a                   ; no figure of the table
        ret
.in:    ld d,a
.known: ld a,e                  ; the palette row: the ink, bit 7 its brightness
        and 7
        bit 6,e
        jr z,.dark
        or 8
.dark:  or a
        jr nz,.ink
        ld a,8
.ink:   swapnib
        ld e,a
        ld a,d                  ; the place: by the picture
        ld h,LIST >> 8
        cp G_SHOT
        jr nc,.n1
.white:
        ld e,ROW_PLAYER         ; the player: one colour, white; green with the room at a death
        ld l,P_PLAY * 8
        ld a,2
        jr .find
.n1:    ld l,P_SHOT * 8
        cp G_CRE
        jr c,.four
        cp G_POINT
        jr z,.four
        sub G_OBJ
        cp G_OBJ_END - G_OBJ
        jr nc,.cre
        ld e,0                  ; an object: its quarters' colours are in the picture
        ld l,e                  ; P_OBJ * 8 = 0
        ld a,2
        jr .find
.four:  ld a,4
        jr .find
.cre:   ld a,e                  ; bright white takes row 0 (white as well, green in the flash): row 15 stays the white puffs'
        add a,0x10
        jr nz,.c1
        ld e,a
.c1:    ld l,P_CRE * 8
        ld a,8
.find:  push ix
        ld ixl,a                ; places to look at
        ld ixh,a
        push hl
.s:     bit 0,(hl)
        jr z,.no
        inc l
        ld a,(hl)
        cp c
        jr nz,.no1
        inc l
        ld a,(hl)
        cp b
        jr nz,.no2
        inc l
        ld a,(hl)
        cp d
        jr nz,.no3
        dec l
        dec l
        dec l
        ld (hl),2               ; found: off, changed
        pop hl
        pop ix
        xor a
        ret
.no3:   dec l
.no2:   dec l
.no1:   dec l
.no:    ld a,l
        add a,8
        ld l,a
        dec ixl
        jr nz,.s
        pop hl
        ld ixl,ixh
.f:     bit 0,(hl)
        jr z,.free
        ld a,l
        add a,8
        ld l,a
        dec ixl
        jr nz,.f
        pop ix
        ld hl,V_DROP
        inc (hl)
        xor a
        ret
.free:  pop ix
        ld (hl),3
        inc l
        ld (hl),c
        inc l
        ld (hl),b
        inc l
        ld (hl),d
        inc l
        ld (hl),e
        or 1
        ret

; ---- the beam: HL = its line, 0-311. A, B, C lost. Read again when it moved on meanwhile (311 to 0 would read as 55)
h_line: ld bc,HW_PORT_NEXT_REG_SELECT
.again: ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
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
        in a,(c)
        dec b
        cp l
        jr nz,.again
        ret

; ---- wait until the beam is off the place at HL (its lines and a few more). BC, HL kept
h_beam: push bc
        push hl
        inc l
        inc l
        ld a,(hl)
        sub 4
        ld e,a
        ld d,0                  ; 256 looks at the most: no line counter, no wait
.l:     call h_line
        ld a,l
        dec h
        jr nz,.low
        sub 312 - 256           ; not-address: line 256 on: so many lines before line 0
.low:   sub e
        cp 24
        jr nc,.done
        ld b,30
.d:     djnz .d
        dec d
        jr nz,.l
.done:  pop hl
        pop bc
        ret

; ---- wait until the original's plotter would have ended: T_DRAW lines and 19/8 for each pixel of shift after the hook's
; start; lines too many are taken off the next time
h_wait: ld a,(HSTK - 4)         ; x
        and 7
        ld e,a
        ld d,19
        mul d,e
        ld a,e
        rrca
        rrca
        rrca
        and 31
        add a,T_DRAW
        ld hl,V_OWE
        sub (hl)
        jr nc,.some
        xor a
.some:  ld e,a                  ; E = lines to use up
        ld d,0                  ; 256 looks at the most
.l:     call h_line
        ld bc,(V_LINE)
        or a
        sbc hl,bc
        jr nc,.same
        ld bc,312               ; not-address: lines a frame
        add hl,bc
.same:  ld a,l
        sub e
        jr nc,.done
        ld b,30
.d:     djnz .d
        dec d
        jr nz,.l
        xor a
.done:  ld (V_OWE),a
        ret

; ---- the wipe: A = steps done. The window closes with it; the bars meet at step 8 and nothing is left
h_wipe: cp 8
        jr nc,hide_sprites
        add a,a
        add a,a
        add a,a
        ld b,a
        push bc
        call h_show             ; a puff just switched off
        pop bc
neg_wipe:
        nextreg 0x1C,2
        ld a,b
        nextreg 0x19,a
        cpl                     ; 255 - 8 n
        nextreg 0x19,a
        ld a,b
        nextreg 0x19,a
        ld a,127
        sub b
        nextreg 0x19,a
        ret

; ---- nothing on show, the window whole again
hide_sprites:
        ld hl,LIST
        ld b,NPLACE
.l:     ld a,(hl)
        add a,a
        or (hl)                 ; changed, if it was on
        and 2
        ld (hl),a
        ld a,l
        add a,8
        ld l,a
        djnz .l
neg_clear:
        call h_show
neg_unflash:
        nextreg 0x43,PAL_ONE
        ld b,0
        jr neg_wipe

rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x07,3          ; 28 MHz: at 3.5 the patterns alone take five frames
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld d,0                  ; 16 rows: index 1 the row's colour (row 0: the player's white), 2-15 the colours themselves; row 8 all black
.row:   xor a
        nextreg 0x41,a
        ld a,d
        or a
        jr nz,.own
        ld a,15                 ; row 0: the player's white
.own:   ld hl,colours
        add hl,a
        ld a,(hl)
        nextreg 0x41,a
        ld hl,colours + 2
        ld b,14
.k:     ld a,d
        cp 8
        ld a,0
        jr z,.black
        ld a,(hl)
.black: nextreg 0x41,a
        inc hl
        djnz .k
        inc d
        bit 4,d
        jr z,.row
        nextreg 0x43,0x60       ; the second sprite palette, the death flash's
        nextreg 0x40,0
        ld d,0                  ; D = row
.g:     ld e,0                  ; E = index
.gi:    ld a,e
        or a
        jr z,.gb
        cp 8
        jr z,.gb
        ld a,d
        cp 8
        jr z,.gb
        cp 15                   ; row 15, the puffs that follow: as in the first palette
        ld a,(colours + 12)
        jr nz,.gw
        ld a,e
        cp 2
        ld a,(colours + 15)
        jr c,.gw
        ld a,e
        ld hl,colours
        add hl,a
        ld a,(hl)
        jr .gw
.gb:    xor a
.gw:    nextreg 0x41,a
        inc e
        bit 4,e
        jr z,.gi
        inc d
        bit 4,d
        jr z,.g
        nextreg 0x43,PAL_ONE
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE + 1
        call .page
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x1C,2          ; the sprites' clip window: the play area, lines 0-127
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        nextreg 0x07,0          ; speed: start-up: as the stub left it, the game has not started
        ret
.page:  nextreg 0x55,a
        ld hl,SWIN
        ld bc,SPORT             ; B = 0: 256 bytes a turn
        ld a,32
.p:     otir
        dec a
        jr nz,.p
        ret
colours:                        ; RRRGGGBB: 0 not used, then the ULA's own Spectrum colours; 8 = black, 9-15 bright
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "under_rom.bin",ORGROM,rom_end-ORGROM
        SAVEBIN "under_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

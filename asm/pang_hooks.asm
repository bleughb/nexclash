; Pang (Ocean, 1990, 128K) - balls, players, ropes, shots, items and the aeroplane as hardware sprites (games/pang.md).
; Every game address is a SITE_* name (docs/sites/pang.json); hardware values are HW_* names.
; In play the whole game is one interrupt handler. A pass shows the finished screen (page 5 or 7), draws the stage's compiled
; picture into the other one and the figures over it. The patch:
; - the line table the four figure plotters read is DEADTAB: every line is a place in the ROM, where nothing is written. The
;   plotters run in full and in their own time;
; - the rope and the aeroplane stay out of the picture by CP (HL) in place of LD (HL),A;
; - n_ball0-3 and n_fig note each figure drawn. SP is in the picture's bytes there: no stack;
; - e_show, right after the OUT that shows the finished screen, sets the sprites of the figures noted while it was drawn. The
;   ropes are in the compiled picture, one pass later: they are noted here for the next show. The beam is 63 lines above the
;   picture then;
; - e_text: a text printed over the window covers the figures: their patterns are cut there; e_wipe, e_step: the wipe that ends
;   a stage takes the picture off column by column, and the sprites with it; e_off, e_new: screen cleared, new stage;
; - e_plane: the aeroplane between two stages.
; The code sits in the alternate ROM (nothing is kept there: it cannot be written); tables, variables and the hooks' own stack
; are the page STATE, at slot 0 while a hook runs, interrupts off. The game's OUTs to 0x7FFD put the ROM back at slots 0 and 1.
; R is given back as the original has it: the game takes random numbers from it.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG EQU 0x2800      ; not-address: the hooks' place in the ROM copy
DEADPTR EQU 0x38FE      ; not-address: the word the plotters read their line table from
DEADTAB EQU 0x3900      ; not-address: 256 lines, all at DEADLINE
DEADLINE EQU 0x0020     ; not-address: a place in the ROM
STATE   EQU 21          ; not-address: z80tonex.STUB_PAGE_HI, the hooks' page
PATPAGE EQU 40          ; not-address: the patterns' pages, 64 patterns each
SLOT3   EQU 11          ; not-address: the game's page at slot 3
WINDOW  EQU 0x6000      ; not-address: address of slot 3
ATTRP   EQU 0x57        ; not-address: sprite attribute port
PATP    EQU 0x5B        ; not-address: sprite pattern port
; ---- the page STATE ----
NOTES   EQU 0x0000      ; not-address: figures of this pass, 4 bytes: picture (high byte 0: a ball, its size), line, column
ROPES   EQU 0x0100      ; not-address: 4 x: cells, x, y, 0
VARS    EQU 0x0120      ; not-address
V_PTR   EQU VARS        ; not-address: 2 bytes, the next note
V_SP    EQU VARS+2      ; not-address
V_R     EQU VARS+4      ; not-address
V_SPD   EQU VARS+5      ; not-address
V_HL    EQU VARS+6      ; not-address
V_PIC   EQU VARS+8      ; not-address
V_N     EQU VARS+10     ; not-address: sprites written
V_LAST  EQU VARS+11     ; not-address: sprites on show
V_SHOTS EQU VARS+12     ; not-address: 1: the shots are written
V_CUT   EQU VARS+13     ; not-address: 1: a text covers cells
V_CX    EQU VARS+14     ; not-address: its x + 32, its pixels
V_STEP  EQU VARS+16     ; not-address: step of the wipe
V_X     EQU VARS+18     ; not-address: 2 bytes
V_Y     EQU VARS+20     ; not-address
V_A2    EQU VARS+21     ; not-address
V_COLS  EQU VARS+22     ; not-address
V_FLIP  EQU VARS+23     ; not-address
V_T     EQU VARS+24     ; not-address: place in TILES, start of the row
V_FREE  EQU VARS+26     ; not-address
V_XY    EQU VARS+27     ; not-address: 2 bytes
V_FULL  EQU VARS+29     ; not-address: figures that found no sprite or no pattern (never: the verifier reads it)
V_I     EQU VARS+30     ; not-address
STK     EQU 0x0200      ; not-address: the hooks' stack, downwards
SHX     EQU 0x0200      ; not-address: 128 x: the sprites on show: x low
SHY     EQU 0x0280      ; not-address: y
SHA     EQU 0x0300      ; not-address: attribute 2 of each
SHP     EQU 0x0380      ; not-address: pattern in the pages
OWN     EQU 0x0400      ; not-address: pattern of its own in the sprite memory, 255 none
LEAD    EQU 0x0480      ; not-address: 1: the first sprite with this pattern (it is sent once), 2: cut by a text
USED    EQU 0x0500      ; not-address: 128 x: the pattern is on show
BUF     EQU 0x0580      ; not-address: 128 bytes: a pattern cut by a text
PICS    EQU 0x0600      ; not-address: 64 pictures x 8: place in TILES, columns, rows, mirrored (8), x to add, y to add, palette * 16, 0
TILES   EQU 0x0800      ; not-address: patterns of the pictures, 255: empty
; ---- pictures (the engine's PIC_*) ----
P_PLAYER EQU 4          ; not-address: 32 of them
P_TAG   EQU 36          ; not-address: 4
P_ITEM  EQU 40          ; not-address: 16
P_SHOT  EQU 56          ; not-address
P_ROPE2 EQU 57          ; not-address: two cells
P_ROPE1 EQU 58          ; not-address
P_PLANE EQU 59          ; not-address
PLAYERN EQU 144         ; not-address: bytes of a player's picture
SMALLN  EQU 48          ; not-address: bytes of a tag's or an item's picture
TEXTY   EQU 32+64       ; not-address: sprite y of the texts' row 8

; R back: what the original has at the place the hook goes on to. less = M1s of the hook beyond the original's
        MACRO RBACK less
        ld a,(V_R)
        ld c,a
        sub (less) & 127
        xor c
        and 0x7F
        xor c                   ; bit 7 of R never counts
        ld r,a
        ENDM
; the same without the page: A, F, D lost
        MACRO RLESS less
        ld a,r
        ld d,a
        sub less
        xor d
        and 0x7F
        xor d
        ld r,a
        ENDM
; the hook's page, its stack, the registers, 28 MHz
        MACRO ENTER
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,STK
        push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC V_SPD
        ENDM
        MACRO LEAVE less
        ld a,(V_SPD)
        nextreg 0x07,a
        RBACK less
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,255
        ENDM

        ORG ROM_ORG
; ==== notes: no stack =========================================================================================================
        MACRO BALL size,home
        nextreg HW_NR_MMU0,STATE
        ld hl,(V_PTR)
        ld (hl),size
        inc l
        ld (hl),0
        inc l
        ld a,(SITE_LOCAL_BALL_LINE)
        ld (hl),a
        inc l
        ld a,(SITE_LOCAL_BALL_X)
        ld (hl),a
        inc l
        ld (V_PTR),hl
        ld a,(V_SPD)            ; the drawing itself takes its own time (e_ball)
        nextreg 0x07,a
        nextreg HW_NR_MMU0,255
        ld a,r
        ld b,a
        sub R_BALL
        xor b
        and 0x7F
        xor b
        ld r,a
        ld hl,home
        jp home
        ENDM
R_BALL  EQU 20 + 3
; CALL e_ball over CALL the ball plotter: its sums (what is behind the notes: the drawing) run at 28 MHz. That pays for the
; hooks: with two players and ten balls the original's pass is within 1,000 T of the end of its second frame. A ball that blinks
; does not come to its note: the speed is given back here too. In: HL = record; BC, DE, HL are on the caller's stack, AF is free
; before, F after. R must be right inside too: a ball that is hit takes the item it drops from R
e_ball: RLESS R_IN
        HLIB_SPEED_IN_SP
        call SITE_PLOTTER_ENTRY
        pop de
        ld e,7
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),e
        inc b
        out (c),d
        ld e,a
        RLESS R_AFTER
        ld a,e
        ret
R_IN    EQU 14
R_AFTER EQU 13
n_ball0: BALL 0,SITE_LOCAL_BALL_DRAW_N0
n_ball1: BALL 1,SITE_LOCAL_BALL_DRAW_N1
n_ball2: BALL 2,SITE_LOCAL_BALL_DRAW_N2
n_ball3: BALL 3,SITE_LOCAL_BALL_DRAW_N3

; a player, a tag or an item: SP = its picture, E' its line, (figure column) its column, IY the player's record: bit 4 of its low
; byte is set for player 2
n_fig:  nextreg HW_NR_MMU0,STATE
        ld (V_HL),hl
        ld hl,(V_PTR)
        ld (V_PIC),sp
        ld a,(V_PIC)
        ld (hl),a
        inc l
        ld a,(V_PIC+1)
        ld (hl),a
        inc l
        exx
        ld a,e
        exx
        ld (hl),a
        inc l
        ld a,iyl
        and 0x10
        add a,a
        add a,a
        add a,a
        ld (hl),a
        ld a,(SITE_LOCAL_FIGURE_COLUMN)
        or (hl)
        ld (hl),a
        inc l
        ld (V_PTR),hl
        ld hl,V_R
        ld a,r
        ld (hl),a
        sub R_FIG
        xor (hl)
        and 0x7F
        xor (hl)
        ld r,a
        ld hl,(V_HL)
        nextreg HW_NR_MMU0,255
        jp SITE_PLOTTER_WRITE
R_FIG   EQU 36

; ==== the finished screen is shown: JP e_show over LD (nn),HL ==================================================================
e_show: ld (SITE_LOCAL_LINE_TABLE),hl
        ENTER
        call show
        LEAVE R_SHOW
        ret
R_SHOW  EQU 19

show:   ld hl,(V_SP)
        ld a,(hl)
        sub low SITE_LOCAL_WIPE_START
        jr z,.same              ; shown for the wipe: the texts were printed on both screens
        xor a
        ld (V_CUT),a
.same:  xor a
        ld (V_SHOTS),a
        ld (V_STEP),a
        call first
        ld hl,ROPES
.r:     ld a,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        inc l
        push hl
        call rope
        pop hl
        ld a,l
        cp low ROPES+16
        jr nz,.r
        ld hl,NOTES
.n:     ld a,(V_PTR)
        cp l
        jr z,.done
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        push hl
        call figure
        pop hl
        jr .n
.done:  call shots
        call rest
        ld a,(V_CUT)
        or a
        call nz,recut
        ld hl,NOTES
        ld (V_PTR),hl
; the ropes as they stand now are in the picture that is drawn next
        ld de,ROPES
        ld hl,SITE_LOCAL_ROPES
.o:     push hl
        ld a,(hl)
        and 0x3F
        jr z,.none
        dec a
.none:  ld (de),a
        inc e
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld bc,-SITE_MAP_CELLS
        add hl,bc
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        ld (de),a
        inc e
        ld a,h
        add a,a
        add a,a
        add a,a
        ld (de),a
        inc e
        inc e
        pop hl
        ld bc,10                ; not-address: bytes of a rope's record
        add hl,bc
        ld a,e
        cp low ROPES+16
        jr nz,.o
        ret

; first: the next sprite written is number 0
first:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld (V_N),a
        ret
; rest: the sprites of the last picture beyond those written now go off
rest:   ld a,(V_N)
        ld c,a
        ld a,(V_LAST)
        sub c
        jr z,.z
        jr c,.z
        ld b,a
        xor a
.l:     out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .l
.z:     ld a,c
        ld (V_LAST),a
        ret

; rope: A = cells, E = x, D = y of the top one
rope:   or a
        ret z
        cp 2
        jr c,.one
        push af
        push de
        ld a,P_ROPE2
        ld c,0
        call put
        pop de
        pop af
        ld h,a
        ld a,d
        add a,16
        ld d,a
        ld a,h
        sub 2
        jr rope
.one:   ld a,P_ROPE1
        ld c,0
        jp put

; shots of the gun, between the balls and the players, once a picture
shots:  ld a,(V_SHOTS)
        or a
        ret nz
        inc a
        ld (V_SHOTS),a
        ld hl,SITE_LOCAL_SHOTS
        ld b,8
.l:     push bc
        push hl
        bit 7,(hl)
        jr z,.no
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,P_SHOT
        ld c,0
        call put
.no:    pop hl
        ld bc,6                 ; not-address: bytes of a shot's record
        add hl,bc
        pop bc
        djnz .l
        ret

; figure: BC = picture (B = 0: a ball of size C), D = line, E = column (a ball: pixel)
figure: ld a,b
        or a
        jr nz,.pic
        ld a,c
        ld c,0
        jp put
.pic:   push de
        push bc
        cp 0xFC                 ; not-address: a high byte: the items' pictures
        jr nc,.item
        call shots              ; the players and their tags are in front of the shots
        pop hl
        ld a,h
        cp 0x80                 ; not-address: a high byte: the tags lie below, the players above
        jr c,.tag
        ld bc,-SITE_LOCAL_GFX_PLAYERS
        ld de,PLAYERN
        ld a,P_PLAYER-1
        call .find
        pop de
        ld c,0
        bit 7,e
        jr z,.col
        ld c,0x10               ; the second player's palette
        jr .col
.tag:   ld bc,-SITE_LOCAL_GFX_TAGS
        ld de,SMALLN
        ld a,P_TAG-1
        call .find
        jr .own
.item:  pop hl
        ld bc,-SITE_LOCAL_GFX_ITEMS
        ld de,SMALLN
        ld a,P_ITEM-1
        call .find
.own:   pop de
        ld c,0
.col:   ld b,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,b
        jr put
.find:  add hl,bc
.f:     inc a
        or a
        sbc hl,de
        jr nc,.f
        ret

; put: A = picture, E = x, D = y in the window, C = palette * 16 to add
put:    ld (V_XY),de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,PICS
        add hl,de
        ld a,(hl)
        ld (V_T),a
        inc l
        ld a,(hl)
        or a
        ret z
        ld (V_COLS),a
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        ld (V_FLIP),a
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        or (hl)
        or c
        ld (V_A2),a
        ld a,(V_XY)
        add a,e
        ld l,a
        ld a,0
        adc a,a
        ld h,a
        ld (V_X),hl
        ld a,(V_XY+1)
        add a,d
        ld (V_Y),a
.row:   ld a,(V_COLS)
        ld c,a
        ld a,(V_FLIP)
        or a
        ld a,(V_T)
        jr z,.t
        add a,c                 ; mirrored: the row's patterns from right to left
        dec a
.t:     ld ixl,a
        ld hl,(V_X)
.cell:  push bc
        ld c,ixl
        ld b,high TILES
        ld a,(bc)
        cp 255
        jr z,.empty
        ld c,a                  ; the pattern
        ld a,(V_N)
        cp 128
        jr nc,.full
        ld e,a
        inc a
        ld (V_N),a
        ld d,high SHX
        ld a,l
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,(V_Y)
        ld (de),a
        out (ATTRP),a
        inc d
        res 7,e
        ld a,(V_A2)
        or h
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,c
        ld (de),a
        call names
.empty: ld a,(V_FLIP)
        or a
        jr z,.up
        dec ixl
        dec ixl
.up:    inc ixl
        ld bc,16
        add hl,bc
        pop bc
        dec c
        jr nz,.cell
        ld a,(V_COLS)
        ld hl,V_T
        add a,(hl)
        ld (hl),a
        ld hl,V_Y
        ld a,(hl)
        add a,16
        ld (hl),a
        djnz .row
        ret
.full:  ld hl,V_FULL
        inc (hl)
        pop bc
        ret
; names: attributes 3 and 4 of pattern A, shown
names:  ld c,a
        srl a
        or 0xC0
        out (ATTRP),a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        out (ATTRP),a
        ret

; ==== patterns of a sprite's own: cut by a text, or by the wipe =================================================================
; taken: USED = the patterns on show; OWN = none
taken:  ld hl,USED
        ld b,128
        xor a
.c:     ld (hl),a
        inc l
        djnz .c
        ld a,(V_LAST)
        or a
        ret z
        ld b,a
        ld hl,SHP
.u:     ld e,(hl)
        ld d,high USED
        ld a,1
        ld (de),a
        inc l
        djnz .u
        ld a,127
        ld (V_FREE),a
        ld hl,OWN
        ld b,128
.o:     ld (hl),255
        inc l
        djnz .o
        ret
; slot: a pattern that is not on show -> A, 255: none left. The stage's start sends all of them again
slot:   ld hl,V_FREE
        ld d,high USED
.l:     ld a,(hl)
        inc a
        jr z,.none
        dec a
        dec (hl)
        ld e,a
        ld a,(de)
        or a
        jr nz,.l
        ld a,e
        ret
.none:  ld hl,V_FULL
        inc (hl)
        ld a,255
        ret

; crossed: L = sprite: carry: the text's cells touch it. Keeps HL
crossed: ld a,(V_CUT)
        or a
        ret z
        ld h,high SHY
        set 7,l
        ld a,(hl)
        res 7,l
        sub TEXTY-15
        cp 15+8                 ; its lines: 8 of text
        ret nc
        ld h,high SHA
        bit 0,(hl)
        ret nz                  ; x 256 and up: right of every text (carry clear)
        ld h,high SHX
        ld a,(V_CX)
        sub 15
        ld c,a
        ld a,(hl)
        sub c
        jr c,.left
        ld c,a
        ld a,(V_CX+1)
        add a,15
        ld b,a
        ld a,c
        cp b
        ret
.left:  or a
        ret

; source: L = sprite -> HL = its pattern's bytes at slot 3
source: ld h,high SHP
        set 7,l
        ld a,(hl)
        ld c,a
        rlca
        rlca
        and 1
        add a,PATPAGE
        nextreg HW_NR_MMU0+3,a
        ld a,c
        and 0x3F
        rrca
        ld l,0
        jr nc,.e
        ld l,0x80
.e:     and 0x1F
        add a,high WINDOW
        ld h,a
        ret

; cut: L = sprite -> BUF = its pattern without the text's cells
cut:    push hl
        call source
        ld de,BUF
        ld bc,128
        ldir
        nextreg HW_NR_MMU0+3,SLOT3
        pop hl
        ld h,high SHA
        ld c,(hl)               ; bit 3: mirrored
        ld h,high SHX
        ld a,(V_CX)
        sub (hl)
        ld d,a                  ; the text's first column in the sprite (may be below 0)
        set 7,l
        ld h,high SHY
        ld a,TEXTY
        sub (hl)
        ld e,a                  ; its first line
        ld b,8
.y:     ld a,e
        cp 16
        jr nc,.ny
        push bc
        add a,a
        add a,a
        add a,a
        add a,low BUF
        ld l,a
        ld h,high BUF
        ld b,0                  ; pixel of the line
.x:     ld a,b
        bit 3,c
        jr z,.r
        xor 15
.r:     sub d                   ; its place in the text
        push hl
        ld hl,V_CX+1
        cp (hl)
        pop hl
        jr nc,.keep
        ld a,(hl)
        bit 0,b
        jr nz,.low
        and 0x0F
        jr .put
.low:   and 0xF0
.put:   ld (hl),a
.keep:  bit 0,b
        jr z,.n
        inc l
.n:     inc b
        ld a,b
        cp 16
        jr nz,.x
        pop bc
.ny:    inc e
        djnz .y
        ret

; send: L = sprite, its own pattern from HL's bytes: HL = 128 bytes; E = pattern
select: ld a,e
        srl a
        jr nc,.e
        or 0x80
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret
; rename: L = sprite with a pattern of its own: attributes 3 and 4
rename: ld h,high OWN
        ld e,(hl)
        ld a,l
        nextreg 0x34,a
        ld a,e
        cp 255
        jr z,.off
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret
.off:   nextreg 0x38,0
        ret

; ==== a text over the window: CALL e_text over CALL the text routine. BC = characters, DE = screen address =====================
e_text: ENTER
        call text
        LEAVE R_TEXT
        jp SITE_LOCAL_TEXT_PRINT
R_TEXT  EQU 19
text:   ld a,(V_CUT)
        ld hl,V_LAST
        or a
        ret nz                  ; the blinking text and its second screen: cut already
        or (hl)
        ret z
        ld hl,STK-6             ; pushed: AF, BC, DE, HL, IX
        inc l
        ld a,(SITE_LOCAL_FLIP_SIDE)
        xor (hl)                ; D: the text goes to the other screen, not to the one on show
        dec l
        rla
        ret c
        ld a,(hl)               ; E: the column
        and 31
        add a,a
        add a,a
        add a,a
        add a,32
        ld (V_CX),a
        inc l
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)
        ld l,0
.l:     ld a,(bc)
        inc bc
        or a
        jr z,.e
        ld a,l
        add a,8
        ld l,a
        jr .l
.e:     ld a,l
        ld (V_CX+1),a
        ld a,1
        ld (V_CUT),a
recut:  call taken
        ld a,(V_LAST)
        or a
        ret z
        ld l,0
.s:     push hl
        call crossed
        jr nc,.no
        push hl
        call slot
        pop hl
        ld h,high OWN
        ld (hl),a
        cp 255
        jr z,.nm
        push hl
        call cut
        pop hl
        ld e,(hl)
        push hl
        call select
        ld hl,BUF
        ld bc,0x8000+PATP       ; not-address: 128 bytes to a port
        otir
        pop hl
.nm:    call rename
.no:    pop hl
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.s
        ret

; ==== the wipe ================================================================================================================
; CALL e_wipe over CALL the window's colours: the sprites on show get patterns of their own, equal ones once
e_wipe: ENTER
        call wipe
        LEAVE R_WIPE
        jp SITE_LOCAL_WIPE_COLOURS
R_WIPE  EQU 19
wipe:   xor a
        ld (V_STEP),a
        ld a,(V_LAST)
        or a
        ret z
        call taken
        ld l,0
.s:     push hl
        call crossed
        jr nc,.whole
        push hl
        call slot
        pop hl
        ld c,2
        jr .set
.whole: call twin
        ld c,0
        jr z,.set
        push hl
        call slot
        pop hl
        ld c,1
.set:   ld h,high OWN
        ld (hl),a
        ld h,high LEAD
        set 7,l
        ld (hl),c
        pop hl
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.s
        ret
; twin: L = sprite. Z: an earlier one has the same pattern at the same place in a cell, A = its own pattern. Keeps HL
twin:   push hl
        ld h,high SHP
        set 7,l
        ld c,(hl)
        res 7,l
        ld h,high SHA
        ld a,(hl)
        and 8
        ld b,a
        ld h,high SHX
        ld a,(hl)
        and 7
        or b
        ld b,a                  ; B = mirrored, place; C = pattern
        ld a,l
        or a
        jr z,.no
.l:     dec l
        ld h,high SHP
        set 7,l
        ld a,(hl)
        cp c
        jr nz,.on
        ld h,high LEAD
        bit 0,(hl)
        jr z,.on
        res 7,l
        ld h,high SHA
        ld a,(hl)
        and 8
        ld d,a
        ld h,high SHX
        ld a,(hl)
        and 7
        or d
        cp b
        jr z,.yes
.on:    res 7,l
        ld a,l
        or a
        jr nz,.l
.no:    pop hl
        or 1
        ret
.yes:   ld h,high OWN
        ld a,(hl)
        pop hl
        cp a
        ret

; JP e_step over JP NZ,next step: a step has taken one pixel column more off every cell; SP is in the line table
e_step: jr z,.last
        ENTER
        call step
        LEAVE R_STEP
        jp SITE_LOCAL_WIPE_STEP
.last:  ENTER
        call off
        LEAVE R_STEP
        jp SITE_LOCAL_WIPE_EXIT
R_STEP  EQU 20
step:   ld hl,V_STEP
        inc (hl)
        ld a,(V_LAST)
        or a
        ret z
        ld l,0
.s:     push hl
        ld h,high LEAD
        set 7,l
        ld a,(hl)
        res 7,l
        or a
        jr z,.sent
        ld h,high OWN
        ld e,(hl)
        inc e
        jr z,.sent
        dec e
        ld d,a
        push de
        call masks              ; D, E, B, C for the four bytes
        ld (V_XY),de
        ld (V_X),bc
        pop de
        push de
        push hl
        call select
        pop hl
        pop de
        dec d
        jr z,.whole
        call cut
        ld hl,BUF
        jr .go
.whole: call source
.go:    ld de,(V_XY)
        ld bc,(V_X)
        call send
        nextreg HW_NR_MMU0+3,SLOT3
.sent:  pop hl
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.s
        ld a,(V_STEP)
        dec a
        ret nz
        ld l,0                  ; the first step: from now on the sprites show their own patterns
.r:     call rename
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.r
        ret
; send: 128 bytes from HL to the sprite memory, masked by D, E, B, C in turn
send:   ld a,16
        ld (V_I),a
.l:     DUP 2
        ld a,(hl)
        and d
        out (PATP),a
        inc l
        ld a,(hl)
        and e
        out (PATP),a
        inc l
        ld a,(hl)
        and b
        out (PATP),a
        inc l
        ld a,(hl)
        and c
        out (PATP),a
        inc l
        EDUP
        ld a,(V_I)
        dec a
        ld (V_I),a
        jr nz,.l
        ret
; masks: L = sprite: the pixels of its lines that lie on the columns of a cell that are left. Keeps HL
masks:  ld a,(V_STEP)
        ld b,a
        ld a,255
.m:     srl a
        djnz .m
        ld c,a                  ; bit 7: column 0 of a cell
        ld h,high SHX
        ld a,(hl)
        and 7
        ld b,a
        ld a,c
        jr z,.turned
.t:     rlca
        djnz .t
.turned: ld c,a                 ; bit 7: the sprite's first pixel
        ld h,high SHA
        bit 3,(hl)
        jr z,.straight
        ld b,8                  ; mirrored: the pattern's last pixel is the first
.f:     rr c
        rla
        djnz .f
        ld c,a
.straight: call .two
        ld d,a
        call .two
        ld e,a
        call .two
        ld b,a
        push bc
        call .two
        pop bc
        ld c,a
        ret
.two:   xor a                   ; two bits of C -> a byte of two pixels
        rl c
        jr nc,.a
        or 0xF0
.a:     rl c
        ret nc
        or 0x0F
        ret

off:    xor a
        ld (V_LAST),a
        ld (V_CUT),a
hideall: ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        ret

; ==== the screen is cleared: CALL e_off over LD HL,the screen. The game's stack; interrupts may be on ===========================
e_off:  push af
        push bc
        HLIB_SPEED_IN_SP
        call hideall
        HLIB_SPEED_OUT_SP
        ld a,r
        ld b,a
        sub R_OFF
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ld hl,HW_SCREEN
        ret
R_OFF   EQU 25

; ==== a new stage: CALL e_new over CALL its set-up: no notes, all patterns ======================================================
e_new:  ENTER
        call fresh
        LEAVE R_NEW
        jp SITE_LOCAL_STAGE_SETUP
R_NEW   EQU 19
fresh:  call off
        ld de,0x08F7            ; not-address: the game's window, x 8-247
        ld bc,0x0897            ; not-address: y 8-151
        call window
        ld hl,NOTES
        ld (V_PTR),hl
        xor a
        ld (ROPES),a
        ld (ROPES+4),a
        ld (ROPES+8),a
        ld (ROPES+12),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE+1
        call .page
        nextreg HW_NR_MMU0+3,SLOT3
        ret
.page:  nextreg HW_NR_MMU0+3,a
        ld hl,WINDOW
        ld a,32                 ; 8K: 64 patterns
        ld bc,PATP
.u:     otir
        dec a
        jr nz,.u
        ret

; ==== the aeroplane between two stages: JP e_plane over LD (nn),IY. SP is in its picture =========================================
e_plane: ld (SITE_LOCAL_PLANE_KEPT),iy
        ENTER
        call plane
        LEAVE R_PLANE
        jp SITE_LOCAL_PLANE_DRAW
R_PLANE EQU 20
plane:  ld de,0x00FF            ; not-address: the whole screen: it flies over the frame's right side
        ld bc,0x00BF            ; not-address: lines 0-191
        call window
        call first
        ld a,(SITE_LOCAL_PLANE_X)
        and 0xFE
        ld e,a
        ld a,(SITE_LOCAL_PLANE_Y)
        ld d,a
        ld a,P_PLANE
        ld c,0
        call put
        jp rest
; window: the clip window: x D-E, y B-C
window: nextreg 0x1C,0x02
        ld a,d
        nextreg 0x19,a
        ld a,e
        nextreg 0x19,a
        ld a,b
        nextreg 0x19,a
        ld a,c
        nextreg 0x19,a
        ret
rom_end:

; ---- start-up, called once by the loader stub --------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x15,0          ; sprites off while they are set up
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment
        nextreg 0x40,0
        ld hl,palette
        ld b,palette_end-palette
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE+1
        call .page
        nextreg HW_NR_MMU0+3,SLOT3
        nextreg 0x1C,0x02       ; the clip window: the game's window, x 8-247, y 8-151
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,8
        nextreg 0x19,151
        nextreg 0x15,0x01       ; sprites on, over the ULA, the higher number in front
        ret
.page:  nextreg HW_NR_MMU0+3,a
        ld hl,WINDOW
        ld a,32
        ld bc,PATP
.u:     otir
        dec a
        jr nz,.u
        ret
; one fixed colour a figure kind, RRRGGGBB: 0 clear, 1 the lines, 2 the body between them, 3 the outline, 4-15 the Spectrum's
; for painting
        MACRO KIND lines,body
        db 0,lines,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        KIND 0xB6,0x00          ; player 1 and his tag: dark white
        KIND 0x1F,0x00          ; player 2: bright cyan
        KIND 0xFF,0x00          ; balls, smallest first: bright white, black inside
        KIND 0xFF,0x00
        KIND 0xFF,0x00
        KIND 0xFF,0x00
        KIND 0xFF,0x00          ; ropes: bright white
        KIND 0xFF,0x00          ; shots
        KIND 0x1C,0x00          ; items: bright green
        KIND 0xFF,0x00          ; the aeroplane
palette_end:
setup_end:

        SAVEBIN "pang_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "pang_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

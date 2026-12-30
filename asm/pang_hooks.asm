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
; ---- "Painted scenery" (PAINTED; asm/pang_pack.asm reads the picture pack): Layer 2 between the ULA and the sprites ----
L_ON    EQU 0x0A00      ; not-address: 0 no painting, 1 on show, more: flips to go + 1
L_HOLE  EQU 0x0A01      ; not-address: pixels of the text's hole, 0 none
L_HX    EQU 0x0A02      ; not-address: its column
L_M7    EQU 0x0A03      ; not-address: the game's page at slot 7
L_NBAR  EQU 0x0A04      ; not-address: breaking bars of the stage
L_ROW   EQU 0x0A05      ; not-address: 16 x the text's line that is cut out of a sprite
L_PAN   EQU 0x0A06      ; not-address: 1: the painted frame and panel are on Layer 2
L_SEC   EQU 0x0A07      ; not-address: what the painted panel shows: the seconds, the minutes,
L_MIN   EQU 0x0A08      ; not-address
L_PAIR  EQU 0x0A09      ; not-address: the pair of digits the game printed last,
L_WHO   EQU 0x0A0A      ; not-address: who plays,
L_SCORE EQU 0x0A80      ; not-address: both scores, 6 bytes
L_BARS  EQU 0x0A10      ; not-address: 14 x 8: place in the map, what stands there, x, y, cells, 1 standing, 0 whole 1 broken 2 gone
L_SAVE  EQU 0x0B00      ; not-address: the painting under a text, at most TEXTMAX cells
L_STR   EQU 0x0E00      ; not-address: the text's characters
L_MASK  EQU 0x0F00      ; not-address: 8 lines of 16: the dots of the painted letters, their black edge with them
TEXTMAX EQU 12          ; not-address
BLACK   EQU 254         ; not-address: Layer 2's black
L_PAGE  EQU 0x0A0B      ; not-address: 0, or 1 + the painted page on show: title, map, bonus (player 1, 2, both), ending
L_PTR   EQU 0x0A0C      ; not-address: 2 bytes: the characters the game prints on it
L_SAID  EQU 0x0A0E      ; not-address: what the bubble has: the low byte of its place
LSHOW   EQU 48          ; not-address: Layer 2's first page (bank 24), 256 x 192
LCLEAN  EQU 54          ; not-address: 5 pages: the place without bars and ladders
LPANEL  EQU LSHOW+5     ; not-address: the panel, lines 160-191
LGROUND EQU 80          ; not-address: the panel without what changes
LFONT   EQU 68          ; not-address: glyphs of 64 bytes, 255 see-through
F_TEXT  EQU 79          ; not-address: A to Z for the texts over the window
LDIG    EQU 69          ; not-address: two pages of tiles of 64 bytes, digits on their cell's ground:
T_TIME  EQU 0           ; not-address: LDIG: 10 for the minutes, tens, units;
T_ONE   EQU 30          ; not-address: 10 for each cell of player 1's score
T_TWO   EQU 0           ; not-address: LDIG + 1: the same of player 2's;
T_FACES EQU 60          ; not-address: four faces, eight cells without HIT FIRE
SLOT2   EQU 10          ; not-address: the game's page at slot 2
SCREEN2 EQU 0x4000      ; not-address: address of slot 2
PACKPG  EQU 26          ; not-address: the pack reader's page
PACKRUN EQU 0xFFFD      ; not-address: its entry, with the page at slot 7
LPORT   EQU 0x123B      ; not-address: Layer 2's port: bit 1 on
PAL_ALL EQU 0x10        ; not-address: NR 0x43: Layer 2 shows its first palette: everything;
PAL_BARE EQU 0x14       ; not-address: its second: frame and panel round a black window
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
        IFDEF PAINTED
        call p_heal
        call p_panel
        ENDIF
.same:  xor a
        ld (V_SHOTS),a
        ld (V_STEP),a
        IFDEF PAINTED
        call p_show
        ENDIF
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
        IFDEF PAINTED
        xor a
        ld (L_ROW),a
        ENDIF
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
        IFDEF PAINTED
        call p_dot
        jr z,.keep
        ENDIF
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
.ny:
        IFDEF PAINTED
        ld a,(L_ROW)
        add a,16
        ld (L_ROW),a
        ENDIF
        inc e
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
text:
        IFDEF PAINTED
        call p_panel            ; the last second before TIME OVER has no flip any more
        call p_text
        ret c                   ; the blinking text is off: nothing is covered
        ENDIF
        ld a,(V_CUT)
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
wipe:   IFDEF PAINTED
        call p_panel            ; a life is lost: no flip shows its last digits
        ENDIF
        xor a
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
        IFDEF PAINTED
        ld hl,V_STEP
        inc (hl)
        call p_step             ; the last column
        ENDIF
        call off
        LEAVE R_STEP
        jp SITE_LOCAL_WIPE_EXIT
R_STEP  EQU 20
step:   ld hl,V_STEP
        inc (hl)
        IFDEF PAINTED
        call p_step
        ENDIF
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
        IFDEF PAINTED
        ld (L_ON),a
        ld (L_HOLE),a
        nextreg 0x43,PAL_BARE   ; the window is black, as the game leaves it; frame and panel stay
        ENDIF
hideall:
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        ret

; ==== the screen is cleared: CALL e_off over LD HL,the screen. The game's stack; interrupts may be on ===========================
        IFDEF PAINTED
e_off:  ENTER                   ; (interrupts are off: every page ends in its interrupt routine)
        call hideall
        call p_clear
        LEAVE R_PAINT
        ld hl,HW_SCREEN
        ret
        ELSE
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
        ENDIF

; ==== a new stage: CALL e_new over CALL its set-up: no notes, all patterns ======================================================
e_new:  ENTER
        call fresh
        LEAVE R_NEW
        jp SITE_LOCAL_STAGE_SETUP
R_NEW   EQU 19
fresh:  call off
        IFDEF PAINTED
        call p_frame
        ENDIF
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

        IFDEF PAINTED
; ==== Painted scenery: Layer 2 lies over the game's screen; the game goes on drawing underneath ================================
; p_layer: A = 2 on, 0 off. NR 0x69 would do it too, but its other bits are the screen on show and the Timex port
p_layer: ld bc,LPORT
        out (c),a
        ret

; CALL e_paint over LD HL,the interrupt routine: the stage is set up, interrupts are off
e_paint: ENTER
        ld a,(SITE_LOCAL_STAGE_NUMBER)
        ld e,a
        ld d,0
        call p_job
        LEAVE R_PAINT
        ld hl,SITE_IRQ_HANDLER
        ret
R_PAINT EQU 20

; p_job: job D, E of the reader's page (asm/pang_pack.asm)
p_job:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_MMU0+7
        out (c),a
        inc b
        in a,(c)
        ld (L_M7),a
        nextreg HW_NR_MMU0+7,PACKPG
        call PACKRUN
        ld a,(L_M7)
        nextreg HW_NR_MMU0+7,a
        ret

; ==== the pages outside the stages: a whole picture on Layer 2 pages of their own ================================================
; p_clear: the screen is cleared for the next page: the colours in A, pushed first, tell which. Its picture comes from the card and is
; on show before the game has drawn anything. For a stage what is on show goes black: p_frame brings the frame
p_clear: ld a,(STK-1)
        ld e,0
        cp C_TITLE
        jr z,.page
        ld e,5
        cp C_ENDING
        jr z,.page
        cp C_MAP
        jr nz,.stage
        ld a,(SITE_LOCAL_STAGE_NUMBER)
.m:     sub 3
        jr nc,.m
        ld e,1
        add a,3
        jr z,.page              ; the first stage of a place: the map
        ld a,(SITE_LOCAL_PANEL_PLAYERS)
        and 3
        inc a
        ld e,a
.page:  ld d,J_PAGE
        jr p_job
.stage: ld d,J_DARK
        ld a,(L_PAGE)
        or a
        jr nz,p_job
        jp p_layer
C_TITLE EQU 0x45                ; not-address: the colours the game clears the screen with
C_MAP   EQU 0x0E                ; not-address: map or bonus page
C_ENDING EQU 0x33               ; not-address: (the number of the stage behind the last)
J_PAGE  EQU 1                   ; not-address: the reader's jobs: page E
J_DARK  EQU 2                   ; not-address: black
J_BACK  EQU 3                   ; not-address: frame and panel again
J_SAY   EQU 4                   ; not-address: the bubble's three lines
J_MOUTH EQU 5                   ; not-address: a mouth
J_BONUS EQU 6                   ; not-address: the bonus page's two lines
J_RIDE  EQU 7                   ; not-address: the ending moves
J_TELL  EQU 8                   ; not-address: its two lines
J_WIPE  EQU 9                   ; not-address: column E of every cell black
; p_page: job D, if there is a painted page
p_page: ld a,(L_PAGE)
        or a
        jr nz,p_job
        ret
; CALL e_say over LD DE,nn: HL = the bubble's three lines, printed again and again
e_say:  ENTER
        ld a,(L_SAID)
        cp l
        jr z,.same
        ld a,l
        ld (L_SAID),a
        ld (L_PTR),hl
        ld d,J_SAY
        call p_page
.same:  LEAVE R_PAINT
        ld de,SITE_LOCAL_TITLE_SAY_AT
        ret
; CALL e_mouth over LD DE,nn: HL = one of three mouths of 48 bytes
e_mouth: ENTER
        ld a,l
        sub low SITE_LOCAL_TITLE_MOUTHS
        ld e,a
        ld d,J_MOUTH
        call p_page
        LEAVE R_PAINT
        ld de,SITE_LOCAL_TITLE_MOUTH_AT
        ret
; CALL e_bonus over CALL the text routine
e_bonus: ENTER
        ld d,J_BONUS
        call p_page
        LEAVE R_TEXT
        jp SITE_LOCAL_TEXT_PRINT
; JP e_ride over JP
e_ride: ENTER
        ld d,J_RIDE
        call p_page
        LEAVE R_TEXT
        jp SITE_LOCAL_ENDING_CAR
; CALL e_tell over LD DE,nn: BC = the ending's two lines
e_tell: ENTER
        ld hl,(STK-4)           ; BC, pushed
        ld (L_PTR),hl
        ld d,J_TELL
        call p_page
        LEAVE R_PAINT
        ld de,SITE_LOCAL_ENDING_TELL_AT
        ret

; CALL e_over over LD (nn),A: a stage has ended. The flip before the wipe comes later, or not at all: the last digits are drawn now
e_over: ld (SITE_LOCAL_STAGE_TUNE),a
        ENTER
        call p_panel
        LEAVE R_OVER
        ret
R_OVER  EQU 20

; p_show: another picture of the game is on show. The first flip of a stage shows the empty window, the second its first picture
p_show: ld a,(L_ON)
        or a
        ret z
        dec a
        jr z,.bars
        ld (L_ON),a
        dec a
        ret nz
        nextreg 0x43,PAL_ALL
        ret
; a bar that breaks is gone from the map at once, from the picture the game draws next: seen at the flip after the next
.bars:  ld a,(L_NBAR)
        or a
        ret z
        ld b,a
        ld hl,L_BARS
.b:     push bc
        push hl
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(de)
        cp (hl)
        jr z,.next
        ld a,l
        add a,5
        ld l,a
        ld a,(hl)
        cp 2
        jr z,.next
        inc (hl)
        or a
        call nz,p_gone
.next:  pop hl
        ld bc,8
        add hl,bc
        pop bc
        djnz .b
        ret
; p_gone: HL = the last byte of a broken bar's entry: the place comes back in its cells
p_gone: dec l
        ld c,(hl)               ; 1: standing
        dec l
        ld b,(hl)               ; its cells
        dec l
        ld d,(hl)
        dec l
        ld e,(hl)
.c:     push bc
        push de
        call .cell
        pop de
        pop bc
        ld a,c
        or a
        jr nz,.down
        inc e
        djnz .c
        jr .slots
.down:  inc d
        djnz .c
.slots: nextreg HW_NR_MMU0+2,SLOT2
        nextreg HW_NR_MMU0+3,SLOT3
        ret
.cell:  ld a,d                  ; cell E, D of the window: line 8 + 8 x D, column 8 + 8 x E
        inc a
        ld d,a
        rrca
        rrca
        and 7                   ; 32 lines a page
        ld b,a
        add a,LCLEAN
        nextreg HW_NR_MMU0+2,a
        ld a,b
        add a,LSHOW
        nextreg HW_NR_MMU0+3,a
        ld a,e
        inc a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld e,a
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        ld h,a
        or high WINDOW
        ld d,a
        set 6,h                 ; slot 2
        ld bc,0x08FF            ; not-address: 8 lines; C: 64 LDIs do not reach B
.l:     DUP 8
        ldi
        EDUP
        ld a,l
        sub 8
        ld l,a
        ld e,a
        inc h
        inc d
        djnz .l
        ret

; p_text: a text goes onto the screen on show, or its blanks: GET READY blinks. Painted letters go over the painting. Blanks:
; painting and sprites come back whole. Carry: nothing is covered, the hook is done
p_text: ld a,(L_ON)
        dec a
        jr nz,.no
        ld hl,STK-5             ; pushed: AF, BC, DE, HL, IX
        ld a,(SITE_LOCAL_FLIP_SIDE)
        xor (hl)                ; D: the text goes to the other screen, not to the one on show
        rla
        ret c
        dec l
        ld a,(hl)
        and 31
        add a,a
        add a,a
        add a,a
        ld (L_HX),a
        inc l
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        ld hl,L_STR
        ld bc,0                 ; B = characters, C = 1: one is not a blank
.n:     ld a,(de)
        inc de
        or a
        jr z,.e
        ld (hl),a
        inc l
        inc b
        cp 32
        jr z,.n
        ld c,1
        jr .n
.e:     ld a,b
        cp TEXTMAX+1
        jr nc,.no
        dec c
        jr nz,p_blank
        ld a,(L_HOLE)
        or a
        ret nz                  ; its second screen, or it stands there already (carry clear)
        ld a,b
        add a,a
        add a,a
        add a,a
        ld (L_HOLE),a
        jp p_print
.no:    or a
        ret
; the blanks: sprites cut for the text show their patterns again
p_blank: call p_heal
        ld a,(V_CUT)
        or a
        jr z,.d
        xor a
        ld (V_CUT),a
        ld a,(V_LAST)
        or a
        jr z,.d
        ld b,a
        ld l,0
.s:     ld h,high OWN
        ld a,(hl)
        cp 255
        jr z,.k
        ld h,high SHP
        set 7,l
        ld a,(hl)
        res 7,l
        ld h,high OWN
        ld (hl),a
        push bc
        call rename
        pop bc
.k:     inc l
        djnz .s
.d:     scf
        ret
; p_print: the painting under the text is kept, then its letters go over it; L_MASK = their dots. Carry clear
p_print: nextreg HW_NR_MMU0+3,LSHOW+(TEXTY-32)/32
        nextreg HW_NR_MMU0+2,LFONT
        ld de,L_SAVE
        ld h,high WINDOW
.k:     ld a,(L_HX)
        ld l,a
        ld a,(L_HOLE)
        ld c,a
        ld b,0
        ldir
        inc h
        bit 3,h
        jr z,.k
        ld hl,L_MASK
        ld b,128
        xor a
.z:     ld (hl),a
        inc l
        djnz .z
        ld ix,L_STR             ; IXL: the character's number, its byte in a line of the mask
.c:     ld a,(L_HOLE)
        rrca
        rrca
        rrca
        cp ixl
        jr z,.done
        ld a,(ix+0)
        sub 'A'
        cp 26
        jr nc,.next
        add a,F_TEXT
        call p_glyph
        ld a,(L_HX)
        ld e,a
        ld a,ixl
        add a,a
        add a,a
        add a,a
        add a,e
        ld e,a
        ld d,high WINDOW
        ld a,ixl
        ld (V_I),a
        ld b,8
.y:     push bc
        ld b,8
.x:     ld a,(hl)
        inc l
        cp 255                  ; carry: a dot
        jr z,.s
        ld (de),a
.s:     rl c
        inc e
        djnz .x
        ld a,e
        sub 8
        ld e,a
        inc d
        push hl
        ld hl,V_I
        ld a,(hl)
        add a,16
        ld (hl),a
        sub 16
        ld l,a
        ld h,high L_MASK
        ld (hl),c
        pop hl
        pop bc
        djnz .y
.next:  inc ixl
        jr .c
.done:  nextreg HW_NR_MMU0+2,SLOT2
        nextreg HW_NR_MMU0+3,SLOT3
        or a
        ret
; p_glyph: A = a glyph or tile (0-127) -> HL = its 64 bytes at slot 2. A lost
p_glyph: ld h,a
        xor a
        srl h
        rra
        srl h
        rra
        ld l,a
        set 6,h                 ; slot 2
        ret

; p_frame: a new stage: frame and panel are on show from its first moment, the window black until its picture is there
p_frame: ld a,(L_PAGE)
        or a
        jr z,.stage
        ld d,J_BACK             ; Layer 2 is off then
        call p_job
.stage: ld a,(L_PAN)
        or a
        ret z
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x69
        out (c),a
        inc b
        in a,(c)
        rla
        ret c                   ; the stage before is there still
        nextreg HW_NR_MMU0+2,LGROUND
        nextreg HW_NR_MMU0+3,LPANEL
        ld hl,SCREEN2
        ld de,WINDOW
        ld bc,0x2000            ; not-address: a page
        ldir
        nextreg HW_NR_MMU0+2,SLOT2
        nextreg HW_NR_MMU0+3,SLOT3
        ld a,2
        jp p_layer

; p_panel: the numbers the game has printed since the last picture, where they differ from those on show
p_panel: ld a,(SITE_LOCAL_CLOCK+1)
        ld hl,L_SEC
        cp (hl)
        jr z,.who
        ld (hl),a
        ld b,a
        push bc
        and 15
        add a,T_TIME+20
        ld de,WINDOW+17*8
        ld c,LDIG
        call p_tile
        pop bc
        ld a,b
        and 15
        cp 9                    ; the game prints the tens with a 9 only: 0:60 stands there as 0:00
        jr nz,.min
        ld a,b
        swapnib
        and 15
        add a,T_TIME+10
        ld de,WINDOW+16*8
        ld c,LDIG
        call p_tile
.min:   ld a,(SITE_LOCAL_CLOCK)
        cp 10
        jr nc,.who              ; time over: no minutes
        ld hl,L_MIN
        cp (hl)
        jr z,.who
        ld (hl),a
        add a,T_TIME
        ld de,WINDOW+14*8
        ld c,LDIG
        call p_tile
.who:   ld a,(SITE_LOCAL_PANEL_PLAYERS)
        ld hl,L_WHO
        cp (hl)
        call nz,p_join
        ld a,(SITE_LOCAL_PANEL_PAIR)
        ld hl,L_PAIR
        cp (hl)
        ret z
        ld (hl),a
        ld c,a
        ld a,(SITE_LOCAL_PANEL_PLAYERS)
        bit 1,a
        jr nz,.two
        srl c
.two:   ld b,0
        ld hl,SITE_LOCAL_PANEL_SCORES
        add hl,bc
        ld b,(hl)               ; the two digits
        ld hl,L_SCORE
        ld a,c
        add a,l
        ld l,a
        ld a,(hl)
        cp b
        ret z
        ld (hl),b
        xor b
        push af                 ; what has changed
        ld a,c
        ld hl,T_TWO*256+LDIG+1
        ld e,25*8
        sub 3
        jr nc,.k
        add a,3
        ld hl,T_ONE*256+LDIG
        ld e,1*8
.k:     ld d,a
        swapnib
        add a,e
        ld c,a                  ; the first digit's column
        ld e,20
        mul d,e
        ld a,h
        add a,e
        ld h,a
        ld e,c
        ld d,(high WINDOW)+8    ; row 21
        ld c,l
        pop af
        push af
        and 0xF0
        jr z,.low
        push bc
        push de
        push hl
        ld a,b
        swapnib
        and 15
        add a,h
        call p_tile
        pop hl
        pop de
        pop bc
.low:   pop af
        and 15
        ret z
        ld a,b
        and 15
        add a,h
        add a,10
        add de,8
; p_tile: tile A of page C to DE in the panel's page at slot 3
p_tile: call p_glyph
        ld a,c
        nextreg HW_NR_MMU0+2,a
        nextreg HW_NR_MMU0+3,LPANEL
        ld bc,0x08FF            ; not-address: 8 lines; C: 64 LDIs do not reach B
.l:     DUP 8
        ldi
        EDUP
        add de,256-8
        djnz .l
        nextreg HW_NR_MMU0+2,SLOT2
        nextreg HW_NR_MMU0+3,SLOT3
        ret
; p_join: A = who plays now. The second player has joined: HIT FIRE goes, four faces come
p_join: ld b,(hl)
        ld (hl),a
        bit 2,a
        ret z
        bit 2,b
        ret nz
        ld a,T_FACES
        ld de,WINDOW+3*0x800+27*8       ; not-address: row 23
        ld b,4
        call .row
        ld de,WINDOW+2*0x800+24*8       ; not-address: row 22
        ld b,8
.row:   push bc
        push de
        push af
        ld c,LDIG+1
        call p_tile
        pop af
        pop de
        pop bc
        inc a
        add de,8
        djnz .row
        ret
; p_dot: A = a pixel of the text's line L_ROW/16. NZ: the text covers it. Keeps BC, DE, HL
p_dot:  push hl
        ld l,a
        ld a,(L_HOLE)
        or a
        ld a,l
        jr nz,.p
        or 1                    ; no painting: a text covers its cells
        pop hl
        ret
.p:     push bc
        ld b,a
        rrca
        rrca
        rrca
        and 15
        ld l,a
        ld a,(L_ROW)
        add a,l
        ld l,a
        ld h,high L_MASK
        ld a,b
        and 7
        ld b,a
        ld a,0x80
        jr z,.t
.s:     rrca
        djnz .s
.t:     and (hl)
        pop bc
        pop hl
        ret
; p_heal: the text is gone: the painting comes back under it
p_heal: ld a,(L_HOLE)
        or a
        ret z
        nextreg HW_NR_MMU0+3,LSHOW+(TEXTY-32)/32
        ld hl,L_SAVE
        ld d,high WINDOW
        ld a,8
.r:     push af
        ld a,(L_HX)
        ld e,a
        ld a,(L_HOLE)
        ld c,a
        ld b,0
        ldir
        inc d
        pop af
        dec a
        jr nz,.r
        ld (L_HOLE),a
        nextreg HW_NR_MMU0+3,SLOT3
        ret

; p_step: step V_STEP of the wipe has taken a pixel column more off every cell: the same of the painting, down to black
p_step: ld a,(V_STEP)
        add a,7
        and 7
        ld e,a
        ld d,J_WIPE
        ld a,(L_PAGE)
        or a
        jp nz,p_job
        ld a,(L_ON)
        dec a
        ret nz
        ld a,(V_STEP)
        add a,7
        ld c,a                  ; the column in the window's first cell
        ld d,BLACK
        ld a,LSHOW
.p:     nextreg HW_NR_MMU0+3,a
        push af
        ld e,high WINDOW
        ld ix,.x32
        cp LSHOW+4
        jr z,.short             ; lines 128-151
        cp LSHOW
        jr nz,.go
        ld e,(high WINDOW)+8    ; lines 8-31
.short: ld ix,.x24
.go:    ld b,30
        ld l,c
        ld h,e
        jp (ix)
.x32:   DUP 8
        ld (hl),d
        inc h
        EDUP
.x24:   DUP 24
        ld (hl),d
        inc h
        EDUP
        ld a,l
        add a,8
        ld l,a
        ld h,e
        dec b
        jr z,.done
        jp (ix)
.done:  pop af
        inc a
        cp LSHOW+5
        jr nz,.p
        nextreg HW_NR_MMU0+3,SLOT3
        ret
        ENDIF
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
        IFDEF PAINTED
        call p_setup            ; (as long as what it takes the place of: the palette stays where it is)
        nop
        ELSE
        nextreg 0x4B,0
        ENDIF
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
        IFDEF PAINTED
; from the pack, once, before the game runs: the opening picture, on show while the rest is read: frame, panel, the figures (patterns,
; tables of the page STATE, the sprites' palette). The build has the game's own opening picture without its colours, all black: it is not
; to be seen before the painted one; they come back under it, or at once if there is none
p_setup: nextreg 0x4B,0
        ld a,HW_NR_MMU0+7
        call .read
        push af
        nextreg HW_NR_MMU0+7,PACKPG
        nextreg HW_NR_MMU0,STATE
        ld de,J_PAGE*256+6      ; not-address: the opening picture's number
        call PACKRUN
        ld hl,p_colours
        ld de,HW_SCREEN+6144    ; not-address: its colour cells
        ld bc,768               ; not-address: the cells of a screen
        ldir
        ld d,255
        call PACKRUN
        ld a,(L_PAGE)
        or a
        jr z,.e
        ld e,HOLD               ; it stands as long as the game's own did with this start-up
.f:     call .line
        jr nz,.f
.g:     call .line
        jr z,.g
        dec e
        jr nz,.f
.e:     nextreg HW_NR_MMU0,255
        pop af
        nextreg HW_NR_MMU0+7,a
        ret
.line:  ld a,0x1F               ; the beam's line, its low byte: 192 is there once a frame
        call .read
        cp 192                  ; not-address: a line
        ret
.read:  ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        ret
HOLD    EQU 44                  ; not-address: frames
p_colours: ds 768               ; not-address: (the build writes them)
        ENDIF
setup_end:

        SAVEBIN "pang_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "pang_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

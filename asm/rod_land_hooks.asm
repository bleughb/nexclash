; Rod-Land (Storm 1991, 128K) - every figure as a hardware sprite, the four bosses on Layer 2, over the game's own two
; screens. Engine nexclash/rod_land.py, pictures nexclash/rod_land_art.py, facts games/rod_land.md, sites
; docs/sites/rod_land.json (every game address below is a SITE_* name).
;
; A pass of the game waits for the interrupt, shows the screen it drew last, puts back the cells of the other one and draws
; the figures there in a fixed order. The build leaves the cells to the game and takes the figures:
;   e_list  (where the figure calls start) reads the records in the game's order and makes the sprites of the next picture:
;           patterns not in pattern memory go into places no sprite on show uses. It gives back the plots' time and R count.
;   e_boss / e_crocs (scenes 13, 30, 35 / scene 4) set the boss's ready Layer 2 picture and its window, or copy the
;           crocodiles' boxes that changed into the hidden one of two Layer 2 pictures.
;   e_show  (after the HALT, before the OUT that changes the screens) shows both: all in the top border.
;   e_new   (a scene is over) drops the list not yet shown: the original never shows its last picture.
;   e_fade / e_step (the dissolve of a scene end, 17 steps; other pages use the same loop): the figures lose their dots by the game's own ROM bytes, then go.
; With PAINTED defined (asm/rod_land_painted.asm) the same hooks for the painted pictures of the pack beside the patch.
; In play the game keeps interrupts off but for its HALT, so the hooks page what they need in slots 0, 2 and 3 and put the
; game's own pages back. Colours and outlines are data: the pattern pages, the records and the palette (paint: no code changes).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (the dissolve reads ROM up to 0x2777)
STV       EQU SITE_LOCAL_HOOK_STATE             ; 48 bytes of hook RAM (zero at start, written by the build)
HLIB_V_R  EQU STV                               ; 3 bytes
V_SPD     EQU STV + 3                           ; the caller's speed
V_FADE    EQU STV + 4                           ; 1 = the figures dissolve with the picture
V_FSPD    EQU STV + 5                           ; the caller's speed at the dissolve's start
V_RSUM    EQU STV + 6                           ; M1s of the plots left out
V_BAD     EQU STV + 7                           ; sprites dropped (no pattern place or no sprite left: the verifier fails on it)
HLIB_V_PACE EQU STV + 8                         ; 26 bytes
V_SHOWN   EQU STV + 34                          ; sprites on show
V_PEND    EQU STV + 35                          ; 1 = a list waits for the next change of screens
HLIB_PACE_NL EQU 311                            ; not-address: lines a frame, 128K
        DEFINE HLIB_PACE_LEAN
WORK      EQU 26                                ; not-address: the hooks' work page (slot 2)
TAB       EQU 27                                ; not-address: the tables' page (slot 3)
PATPAGE   EQU 28                                ; not-address: the first pattern page (slot 0)
BOSSBANK  EQU 24                                ; not-address: the first 16K bank of the ready boss pictures
CROCPAGE  EQU 66                                ; not-address: the crocodiles' boxes, three a page
L2A       EQU 36                                ; not-address: the two working Layer 2 pictures, 16K banks (run time only)
L2B       EQU 39                                ; not-address: the second one
FADEPAGE  EQU 84                                ; not-address: two pages for the dissolving patterns (run time only)
; the work page
W         EQU 0x4000                            ; not-address: where slot 2 stands
W_TOS     EQU W                                 ; a byte a tile: its pattern place + 128, 0 = not in pattern memory
NTILES    EQU 1280                              ; not-address: tiles at most
W_OWNL    EQU W + 0x600                         ; a byte a pattern place: its tile (low)
W_OWNH    EQU W + 0x680                         ; ... (high), 0xFF = no tile
W_GENS    EQU W + 0x700                         ; ... the list that used it last
W_LISTA   EQU W + 0x800                         ; the two lists: 5 attribute bytes a sprite
W_LISTB   EQU W + 0xC00
L_TILE    EQU 0x280                             ; not-address: ... and from here its tile, 2 bytes a sprite
W_VAR     EQU W + 0x1000
W_PTR     EQU W_VAR                             ; the pattern place to look at next
W_GEN     EQU W_VAR + 1                         ; this list's number, 1-255
W_GSHOW   EQU W_VAR + 2                         ; the number of the list on show
W_N       EQU W_VAR + 3                         ; sprites in the list being made
W_L       EQU W_VAR + 4                         ; high byte of the list being made
W_LS      EQU W_VAR + 5                         ; ... of the list on show
W_X       EQU W_VAR + 6                         ; 2 bytes: a tile's sprite x
W_Y       EQU W_VAR + 8                         ; its sprite y
W_A       EQU W_VAR + 9                         ; its palette offset * 16
W_T       EQU W_VAR + 10                        ; 2 bytes: the time to give back, 1/16 lines
W_CNT     EQU W_VAR + 12
W_L2      EQU W_VAR + 16                        ; Layer 2 of the list being made: kind (0 none, 1 ready picture, 2 working picture), bank,
                                                ; x scroll, y scroll, window x1, x2, y1, y2
W_L2S     EQU W_VAR + 24                        ; ... of the one on show
W_CH      EQU W_VAR + 32                        ; the working picture on show, 0 or 1
W_CS      EQU W_VAR + 34                        ; 2 x 6 crocodiles: picture (0xFF none), line + 32
W_STEP    EQU W_VAR + 60                        ; the dissolve's step
W_ROW     EQU W_VAR + 61
W_RP      EQU W_VAR + 62                        ; 2 bytes
W_NF      EQU W_VAR + 64                        ; sprites in the dissolve
W_PG      EQU W_VAR + 65
W_COL     EQU W_VAR + 66
W_M       EQU W_VAR + 68                        ; 2 bytes
W_CX      EQU W_VAR + 70
W_CY      EQU W_VAR + 71
W_CO      EQU W_VAR + 72                        ; 2 bytes: the hidden working picture's crocodile states
W_CB      EQU W_VAR + 74                        ; its first page
W_CI      EQU W_VAR + 75
W_DIRTY   EQU W_VAR + 76                        ; 1 = the working pictures must be cleared before the crocodiles
W_PAL     EQU W_VAR + 78                        ; painted: palette offset * 16 of an enemy of the scene, else 0
W_MIR     EQU W_VAR + 79                        ; ... a tile's mirror bits
W_BX      EQU W_VAR + 80                        ; ... 2 bytes: a picture's sprite x
W_BY      EQU W_VAR + 82                        ; ... its sprite y
        IFNDEF PAINTED
; the tables' page (filled by the build: rod_land.py tables)
TB        EQU 0x6000                            ; not-address: where slot 3 stands
T_REC     EQU TB                                ; 10 bytes a picture: palette offset * 16, -, four tiles
T_BLAST   EQU TB + 0x1200                       ; two pictures of 28 tiles
T_LADDER  EQU TB + 0x1280                       ; the piece of 16 lines, the piece of 8
T_FRONT   EQU TB + 0x1284                       ; scene 30's platform cell
T_ATTR    EQU TB + 0x1286                       ; palette offsets * 16 of blast, ladder, front
T_SCENE   EQU TB + 0x1300                       ; 4 bytes a scene: the first picture of its two enemy sets
T_BOSS    EQU TB + 0x1400                       ; 4 bytes a boss picture: bank, x, y there, -
T_CROC    EQU TB + 0x1480                       ; a byte a crocodile picture: its place, 0-12
        ELSE
TB        EQU 0x6000                            ; not-address: where slot 3 stands
        ENDIF
ID_16     EQU 324                               ; not-address: rod_land_art ID_16, ID_WAND, ID_BUB
ID_WAND   EQU 389
ID_BUB    EQU 395
LINES     EQU 176                               ; not-address: lines of the play area
        IFNDEF PAINTED
DELTA_L   EQU 83                                ; not-address: R correction e_list
DELTA_B   EQU 20                                ; not-address: R correction e_boss
DELTA_C   EQU 104                               ; not-address: R correction e_crocs
DELTA_S   EQU 122                               ; not-address: R correction e_show
DELTA_N   EQU 122                               ; not-address: R correction e_new
        ELSE
DELTA_L   EQU 83                                ; not-address: R corrections, as below without the paintings
DELTA_B   EQU 20                                ; not-address
DELTA_C   EQU 104                               ; not-address
DELTA_S   EQU 122                               ; not-address
DELTA_N   EQU 122                               ; not-address
DELTA_O   EQU 122                               ; not-address: R correction e_load
        ENDIF

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

        MACRO PAGES_IN
        nextreg 0x52,WORK
        nextreg 0x53,TAB
        ENDM
        MACRO PAGES_OUT
        nextreg 0x50,0xFF
        nextreg 0x52,10
        nextreg 0x53,11
        ENDM

; ---- the figure calls: the list of sprites for the next picture --------------------------------------------------------
e_list: HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        call hlib_pace_open
        IFDEF PAINTED
        call begin
        ELSE
        xor a
        ld (V_RSUM),a
        ld (W_N),a
        ld a,(W_LS)                             ; the other list than the one on show
        xor high (W_LISTA ^ W_LISTB)
        ld (W_L),a
        call keep
        ld hl,W_GEN
        inc (hl)
        jr nz,.g
        inc (hl)
.g:     ld a,(hl)
        inc hl
        cp (hl)
        jr nz,.g2                               ; never the number of the list on show
        dec hl
        inc (hl)
.g2:    ld hl,BASE_T
        ld (W_T),hl
        ENDIF
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        cp 29
        call z,front
        ld ix,SITE_LOCAL_REC_LADDER1
        call ladder
        ld ix,SITE_LOCAL_REC_LADDER2
        call ladder
        ld ix,SITE_LOCAL_REC_PLAYER1
        call fig24
        ld ix,SITE_LOCAL_REC_PLAYER2
        call fig24
        ld ix,SITE_LOCAL_REC_SMALL
        ld b,10
.s:     push bc
        call fig16
        ld bc,11
        add ix,bc
        pop bc
        djnz .s
        ld ix,SITE_LOCAL_REC_WAND1
        call wand
        ld ix,SITE_LOCAL_REC_WAND2
        call wand
        ld ix,SITE_LOCAL_REC_ENEMIES
        ld b,5
.e:     push bc
        call fig24
        ld bc,13
        add ix,bc
        pop bc
        djnz .e
        ld ix,SITE_LOCAL_REC_BALL1
        call ball
        ld ix,SITE_LOCAL_REC_BALL2
        call ball
        ld ix,SITE_LOCAL_REC_SWING1
        call ball
        ld ix,SITE_LOCAL_REC_SWING2
        call ball
        call blast
        ld a,1
        ld (V_PEND),a
        ld hl,(W_T)
        ld a,(V_SPD)
        call hlib_pace_wait
        PAGES_OUT
        ld a,DELTA_L
        call hlib_r_set
        ld a,(V_RSUM)
        call hlib_r_add
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        jp SITE_LOCAL_FIGURES_DONE

BASE_T    EQU 55                                ; not-address: the tests of the 26 records (1/16 lines)

; A time and an R count to give back: HL = 1/16 lines, A = M1s
pay:    ld de,(W_T)
        add hl,de
        ld (W_T),hl
        ld hl,V_RSUM
        add a,(hl)
        ld (hl),a
        ret

; a 24 x 24 figure: IX = its record (line + 32, x / 2, picture, active)
fig24:  ld a,(ix+3)
        or a
        ret z
        ld a,(ix+1)
        and 3
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,t24
        add hl,de
        call .pay
        ld a,(ix+2)
        cp 84
        jr nc,.set
        ld l,a
        ld h,0
        jr .id
        IFNDEF PAINTED
.set:   ld c,a
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,T_SCENE
        add hl,de
        ld a,c
        sub 84
        cp 20
        jr c,.a
        sub 20
        inc hl
        inc hl
.a:     ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        add hl,a
        ELSE
.set:   ld c,a
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,T_SCN
        add hl,de
        add hl,de                               ; 8 bytes a scene
        ld b,2 * 16                             ; not-address: the first set's colours
        ld a,c
        sub 84
        cp 20
        jr c,.a
        sub 20
        inc hl
        inc hl
        ld b,3 * 16                             ; not-address: the second's
.a:     ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        add hl,a
        ld a,(ix+0)
        or a
        ret z
        ld a,b
        ld (W_PAL),a
        call place
        call pic
        xor a
        ld (W_PAL),a
        ret
        ENDIF
.id:    call place
        jp four
.pay:   ld e,(hl)                               ; a row of t24 / t16: time, M1s
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ex de,hl
        jp pay
; x & 3 = 0-3: time in 1/16 lines (measured with the 128K's memory waits), M1s from the call to the return and the call itself
t24:    DW 380, 721 + 3
        DW 708, 1681 + 3
        DW 903, 2352 + 3
        DW 711, 1681 + 3
t16:    DW 223, 461 + 3
        DW 397, 942 + 3
        DW 492, 1262 + 3
        DW 400, 942 + 3

; W_X, W_Y from the record: the sprite place of the tile one dot left of and above the box
place:  push hl
        ld l,(ix+1)
        ld h,0
        add hl,hl
        call place2
        pop hl
        ret
        IFNDEF PAINTED
; HL = the box's first column
place2: add hl,31
        ld (W_X),hl
        ld a,(ix+0)
        dec a
        ld (W_Y),a
        ret

        ELSE
; HL = the box's first column -> W_X, W_Y its sprite place
place2: add hl,32
        ld (W_X),hl
        ld a,(ix+0)
        ld (W_Y),a
        ret

        ENDIF
        IFNDEF PAINTED
; HL = a picture's number: its four tiles, two by two
four:   ld a,(ix+0)
        or a
        ret z
        call record
        call tile
        ld de,16
        call right
        call tile
        ld de,-16
        call right
        ld a,(W_Y)
        add a,16
        ld (W_Y),a
        call tile
        ld de,16
        call right
        jp tile
; HL = a picture's number -> HL = its first tile, W_A set
record: ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        add hl,hl                               ; x RECLEN 10
        ld de,T_REC
        add hl,de
        ld a,(hl)
        ld (W_A),a
        inc hl
        inc hl
        ret
; W_X += DE. HL kept
right:  push hl
        ld hl,(W_X)
        add hl,de
        ld (W_X),hl
        pop hl
        ret

        ELSE
; HL = a picture's number: its sprites, unless its line is 0. pic: whatever its line is
four:   ld a,(ix+0)
        or a
        ret z
pic:    ld de,T_PTR
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(W_PAL)
        ld h,a
        ld a,(de)
        or h
        ld (W_A),a
        inc de
        ld a,(de)
        inc de
        ex de,hl
        or a
        ret z
        ld b,a
        ld de,(W_X)
        ld (W_BX),de
        ld a,(W_Y)
        ld (W_BY),a
.s:     push bc
        ld a,(hl)
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        push hl
        ld hl,(W_BX)
        add hl,de
        ld (W_X),hl
        pop hl
        ld a,(W_BY)
        add a,(hl)
        inc hl
        ld (W_Y),a
        call tile
        pop bc
        djnz .s
        ret

        ENDIF
fig16:  ld a,(ix+3)
        or a
        ret z
        ld a,(ix+1)
        and 3
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,t16
        add hl,de
        call fig24.pay
        ld a,(ix+2)
        ld hl,ID_16
        add hl,a
        call place
        jp four

; the wand, 48 x 8 at whole bytes: x byte = min((x >> 2) - 5, 31)
wand:   ld a,(ix+3)
        or a
        ret z
        ld a,(ix+1)
        rrca
        rrca
        and 0x3F
        cp 38
        jr c,.k
        ld a,37
.k:     ld hl,twand
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld h,0
        ld l,e
        call pay
        ld a,(ix+1)
        rrca
        rrca
        and 0x3F
        sub 5
        cp 32
        jr c,.x
        jp m,.x                                 ; -5 to -1
        ld a,31
.x:     ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        call place2
        IFNDEF PAINTED
        ld a,(ix+2)
        ld hl,ID_WAND
        add hl,a
        call record
        ld b,4
.t:     push bc
        call tile
        ld de,16
        call right
        pop bc
        djnz .t
        ret
        ELSE
        ld a,(ix+2)
        ld hl,ID_WAND
        add hl,a
        jp pic
        ENDIF
; x >> 2 = 0 to 37: the wand plot's time in 1/16 lines, its M1s and its call's (columns off the screen are not drawn)
twand:
        DB 80,18, 101,66, 119,106, 138,26, 152,66, 166,105
        DB 166,105, 166,105, 166,105, 166,105, 166,105, 166,105
        DB 166,105, 166,105, 166,105, 166,105, 166,105, 166,105
        DB 166,105, 166,105, 166,105, 166,105, 166,105, 166,105
        DB 166,105, 166,105, 166,105, 166,105, 166,105, 166,105
        DB 166,105, 166,105, 152,66, 136,30, 116,110, 96,62
        DB 76,14, 76,14

; ball, spiked ball, swing lines: 24 x 24 at whole bytes; active +2, picture's table offset +4
ball:   ld a,(ix+2)
        or a
        ret z
        ld hl,281
        ld a,578 + 3 & 0xFF
        call pay
        ld a,(ix+1)
        and 0xFC
        ld l,a
        ld h,0
        add hl,hl
        call place2
        ld a,(ix+4)
        rrca
        cp 2
        jr c,.b
        ld a,(SITE_LOCAL_DATA_TABLE_BALL + 4)   ; the swing's picture on show: the game changes the table's word
        cp low SITE_LOCAL_DATA_ART_SWING2
        ld a,2
        jr nz,.b
        inc a
.b:     ld hl,ID_BUB
        add hl,a
        jp four

; the blast: 7 x 4 tiles
blast:  ld a,(SITE_LOCAL_REC_BLAST)
        or a
        ret z
        ld ix,SITE_LOCAL_REC_BLAST
        ld hl,3535
        ld a,(ix+2)
        or a
        ld a,7666 - 3 & 0xFF                  ; less the 3 of its early return, which DELTA_L holds: its CALL has no test
        jr z,.p
        inc a
.p:     call pay
        ld a,(ix+1)
        and 0xFC
        ld l,a
        ld h,0
        add hl,hl
        call place2
        IFNDEF PAINTED
        ld a,(T_ATTR)
        ld (W_A),a
        ld hl,T_BLAST
        ld a,(ix+2)
        or a
        jr z,.r
        ld hl,T_BLAST + 56
.r:     ld c,4
.row:   ld b,7
.t:     push bc
        call tile
        ld de,16
        call right
        pop bc
        djnz .t
        ld de,-112
        call right
        ld a,(W_Y)
        add a,16
        ld (W_Y),a
        dec c
        jr nz,.row
        ret
        ELSE
        ld hl,ID_BLAST
        ld a,(ix+2)
        or a
        jr z,.r
        inc hl
.r:     jp pic
        ENDIF

; a rising ladder: cell row + 4, byte pair, active, pieces of 8 lines; one ladder piece from another pattern when one is left
ladder: ld a,(ix+2)
        or a
        ret z
        ld b,(ix+3)
        ld hl,0
        ld de,42
        ld a,22
.p:     add hl,de
        add a,84
        djnz .p
        call pay
        ld l,(ix+1)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,32
        ld (W_X),hl
        ld a,(ix+0)
        add a,a
        add a,a
        add a,a
        ld (W_Y),a
        IFNDEF PAINTED
        ld a,(T_ATTR + 1)
        ld (W_A),a
        ld b,(ix+3)
.l:     ld hl,T_LADDER
        ld a,b
        dec a
        jr nz,.two
        inc hl
        inc hl
        ELSE
        ld hl,T_LAD
        ld b,O_PINK * 16
        ld a,ixl
        cp low SITE_LOCAL_REC_LADDER1
        jr z,.tam
        ld hl,T_LAD + 4
        ld b,O_VIOLET * 16
.tam:   ld (W_BX),hl
        ld a,b
        ld (W_A),a
        ld b,(ix+3)
.l:     ld hl,(W_BX)
        ld a,b
        dec a
        jr nz,.two
        inc hl
        inc hl
        ENDIF
.two:   push bc
        call tile
        pop bc
        ld a,(W_Y)
        add a,16
        ld (W_Y),a
        dec b
        ret z
        djnz .l
        ret

; scene 30: the eight platform cells the game draws in front of the elephant
        IFNDEF PAINTED
front:  ld a,(T_ATTR + 2)
        ELSE
front:  ld a,O_FLOWER * 16
        ENDIF
        ld (W_A),a
        ld de,.xy
        ld b,8
.l:     push bc
        ld a,(de)
        inc de
        ld l,a
        ld h,0
        add hl,hl
        ld (W_X),hl
        ld a,(de)
        inc de
        ld (W_Y),a
        push de
        IFNDEF PAINTED
        ld hl,T_FRONT
        ELSE
        ld hl,T_FRO
        ENDIF
        call tile
        pop de
        pop bc
        djnz .l
        ret
.xy:    DB 16,112, 24,112, 128,112, 136,112     ; sprite x / 2, y
        DB 16,160, 24,160, 128,160, 136,160

; ---- a sprite ---------------------------------------------------------------------------------------------------------------
; HL -> a tile number: a sprite at W_X, W_Y with W_A when it is on the screen. HL -> the next number. AF, BC, DE lost.
tile:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        IFNDEF PAINTED
        ld a,d
        inc a
        ret z                                   ; nothing in it
        ELSE
        ld a,d
        and 0x0C                                ; its mirror bits, where a sprite's attribute 2 has them
        ld (W_MIR),a
        ld a,d
        and 3
        ld d,a
        ENDIF
        ld a,(W_Y)
        cp 17
        ret c
        cp LINES + 32
        ret nc
        push hl
        ld hl,(W_X)
        ld bc,-17
        add hl,bc                               ; 17 to 287 are on the screen
        ld bc,271
        or a
        sbc hl,bc
        jr nc,.no
        ld a,(W_N)
        cp 128
        jr nc,.bad
        push de
        call pattern                            ; A = its pattern place
        pop de
        jr c,.bad
        ld c,a
        ld a,(W_N)
        ld b,a
        inc a
        ld (W_N),a
        push de
        ld e,b
        ld d,5
        mul d,e
        ld a,(W_L)
        add a,d
        ld d,a
        ld hl,(W_X)
        ex de,hl
        ld (hl),e                               ; x
        inc hl
        ld a,(W_Y)
        ld (hl),a                               ; y
        inc hl
        ld a,(W_A)
        or d                                    ; palette offset, x bit 8
        IFDEF PAINTED
        ld de,W_MIR
        ex de,hl
        or (hl)
        ex de,hl
        ENDIF
        ld (hl),a
        inc hl
        ld a,c
        srl a                                   ; carry = N6
        ld c,0x80
        jr nc,.n6
        ld c,0xC0
.n6:    or 0xC0
        ld (hl),a                               ; visible, five bytes, N5-N0
        inc hl
        ld (hl),c                               ; a 4-bit pattern, N6
        pop de
        IFNDEF PAINTED
        ld a,(W_L)                              ; the tile, for the dissolve
        ld h,a
        ld a,b
        add a,a
        ld l,a
        ld a,h
        adc a,high L_TILE
        ld h,a
        ld a,l
        add a,low L_TILE
        ld l,a
        jr nc,.k
        inc h
.k:     ld (hl),e
        inc hl
        ld (hl),d
        ENDIF
.no:    pop hl
        ret
.bad:   ld hl,V_BAD
        inc (hl)
        pop hl
        ret

; DE = a tile -> A = the pattern place that holds it, sent there when none does. Carry = no place free. AF, BC, DE, HL lost.
pattern:
        ld hl,W_TOS
        add hl,de
        ld a,(hl)
        or a
        jr z,.new
        and 0x7F
        ld e,a
        ld d,high W_GENS
        ld a,(W_GEN)
        ld (de),a
        ld a,e                                  ; carry clear
        and a
        ret
.new:   push hl
        push de
        call free
        pop de
        pop hl
        ret c
        ld c,a
        or 0x80
        ld (hl),a                               ; the tile is there
        ld l,c
        ld h,high W_OWNL
        ld (hl),e
        set 7,l
        ld (hl),d                               ; W_OWNH
        ; its bytes
        ld a,e
        and 0x3F
        ld l,a                                  ; tile & 63: address * 128
        ld a,d
        rl e
        rla
        rl e
        rla                                     ; tile >> 6
        add a,PATPAGE
        nextreg 0x50,a
        ld h,l
        ld l,0
        srl h
        rr l
        ld a,c
        call send
        nextreg 0x50,0xFF
        ld a,c
        and a
        ret

; A = a pattern place, HL = 128 bytes: sent. AF, HL lost; BC kept
send:   push bc
        ld bc,HW_PORT_SPRITE_SLOT
        srl a
        jr nc,.e
        or 0x80
.e:     out (c),a
        ld bc,0x805B                             ; not-address: B = 128 bytes, C = the pattern port
.o:     DUP 16
        outi
        EDUP
        jp nz,.o
        pop bc
        ret

; The list on show keeps its places: one made after it and never shown has marked some of them with its own number.
; AF, B, DE, HL lost.
keep:   ld a,(W_GEN)
        ld hl,W_GSHOW
        cp (hl)
        ret z
        ld a,(V_SHOWN)
        or a
        ret z
        ld b,a
        ld a,(W_LS)
        ld h,a
        ld l,3                                  ; each sprite's attribute 3: N5-N0; attribute 4: N6
        ld d,high W_GENS
.l:     ld a,(hl)
        and 0x3F
        add a,a
        ld e,a
        inc hl
        bit 6,(hl)
        jr z,.z
        inc e
.z:     ld a,(W_GSHOW)
        ld (de),a
        add hl,4
        djnz .l
        ret

; -> A = a pattern place no sprite on show and none of this list uses, its old tile forgotten. Carry = none.
free:   ld a,(W_GEN)
        ld b,a
        ld a,(W_GSHOW)
        ld c,a
        ld a,(W_PTR)
        ld l,a
        ld h,high W_GENS
        ld e,128
.l:     ld a,l
        inc a
        and 0x7F
        ld l,a
        ld a,(hl)
        cp b
        jr z,.n
        cp c
        jr nz,.got
.n:     dec e
        jr nz,.l
        scf
        ret
.got:   ld (hl),b
        ld a,l
        ld (W_PTR),a
        ld h,high W_OWNL
        ld e,(hl)
        set 7,l
        ld d,(hl)
        res 7,l
        bit 7,d
        jr nz,.none                             ; 0xFF: no tile there
        ld h,high W_TOS
        ex de,hl
        ld a,h
        add a,high W_TOS
        ld h,a
        ld (hl),0
        ex de,hl
.none:  ld a,l
        and a
        ret

; ---- the change of screens ----------------------------------------------------------------------------------------------
e_show: HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        push de
        push hl
        PAGES_IN
        IFDEF PAINTED
        nextreg 0x50,PAINTPG
        ld a,(V_STATE)
        cp 2
        jr nz,.old
        call begin                              ; a new scene: its flowers, no figure yet
        nextreg 0x50,PAINTPG                    ; sending patterns took slot 0
        call p_first                            ; its picture made ready, the original's time waited for
        ld a,1
        ld (V_PEND),a
.old:
        ENDIF
        call hlib_debt_open
        ld a,(V_PEND)
        or a
        jr z,.none
        xor a
        ld (V_PEND),a
        call commit
        IFNDEF PAINTED
        call layer2
        ENDIF
        jr .on
.none:  call hide
.on:
        IFDEF PAINTED
        call p_show
        ENDIF
        ld a,6                                  ; the hook's part at the caller's speed, 1/16 lines
        call hlib_debt_close
        PAGES_OUT
        ; the game dims its whole play area by turning the bright bit of both screens over (0xB392): the second palettes
        ld a,(0x5800)                           ; not-address: the first cell's colours, bank 5 in slot 2
        and 0x40
        ld a,0x20                               ; the first palettes
        jr nz,.lit
        ld a,0x2C                               ; the second ones for sprites and Layer 2
.lit:   nextreg 0x43,a
        pop hl
        pop de
        ld a,DELTA_S
        call hlib_r_set
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        call SITE_LOCAL_BANK_MUSIC
        jp SITE_LOCAL_PASS_MUSIC

; the list being made goes on show
commit: ld a,(W_L)
        ld (W_LS),a
        ld h,a
        ld a,(W_GEN)
        ld (W_GSHOW),a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld l,a
        ld a,(W_N)
        ld c,0x57
        ld d,a
        or a
        jr z,.off
.s:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.s
.off:   ld a,(W_N)                              ; the sprites left from the last picture
        ld e,a
        ld a,(V_SHOWN)
        sub e
        jr c,.ok
        jr z,.ok
        ld b,a
        xor a
.z:     out (c),a
        out (c),a
        out (c),a
        out (c),a                               ; attribute 3 = 0: not shown, four bytes
        djnz .z
.ok:    ld a,e
        ld (V_SHOWN),a
        ret

; nothing on show
hide:   xor a
        ld (W_N),a
        IFNDEF PAINTED
        ld (W_L2),a
        call commit
; Layer 2 as W_L2 says; it is empty again for the next list
layer2: ld hl,W_L2
        ld de,W_L2S
        ld bc,8
        ldir
        ld hl,W_L2S
        ld a,(hl)
        or a
        jr z,.off
        cp 2
        jr nz,.set
        ld a,(W_CH)                             ; the other working picture
        xor 1
        ld (W_CH),a
.set:   inc hl
        ld a,(hl)
        nextreg 0x12,a
        inc hl
        ld a,(hl)
        nextreg 0x16,a
        inc hl
        ld a,(hl)
        nextreg 0x17,a
        nextreg 0x1C,1
        ld b,4
.w:     inc hl
        ld a,(hl)
        nextreg 0x18,a
        djnz .w
        ld a,2
.off:   ld bc,HW_PORT_LAYER2
        out (c),a
        xor a
        ld (W_L2),a
        ret
        ELSE
        jp commit
        ENDIF

; ---- one boss box on a ready Layer 2 picture ----------------------------------------------------------------------------
e_boss: HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        push ix
        call hlib_pace_open
        ld ix,SITE_LOCAL_REC_BOSS
        ; the time of the copy: pairs of lines x width x 2.5 + pairs x 12 + 74 sixteenths; M1s: pairs x (4 x width + 12)
        ld d,(ix+3)
        ld e,(ix+4)
        mul d,e
        ld h,d
        ld l,e
        add hl,hl
        srl d
        rr e
        add hl,de
        ld d,(ix+3)
        ld e,12
        mul d,e
        add hl,de
        add hl,74
        ld (W_T),hl
        ld a,(ix+4)
        add a,3
        add a,a
        add a,a
        ld e,a
        ld d,(ix+3)
        mul d,e
        ld a,e
        ld (V_RSUM),a
        IFNDEF PAINTED
        ; its lines on the screen
        ld a,(ix+0)
        sub 32
        ld c,a                                  ; the first line (signed: -32 to 223)
        sbc a,a
        ld b,a
        ld l,(ix+3)
        ld h,0
        add hl,hl
        add hl,bc
        dec hl                                  ; the last one
        bit 7,h
        jr nz,.done                             ; all above the screen
        ld de,LINES
        or a
        sbc hl,de
        add hl,de
        jr c,.y2
        ld l,LINES - 1
.y2:    ld a,l
        ld (W_L2 + 7),a
        ld a,c
        bit 7,b
        jr z,.y1
        xor a
.y1:    ld (W_L2 + 6),a
        cp LINES
        jr nc,.done
        ld a,(ix+2)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,T_BOSS
        add hl,de
        ld a,(hl)
        ld (W_L2 + 1),a
        inc hl
        ld a,(ix+1)
        and 0xFC
        add a,a
        ld e,a                                  ; its first column
        ld a,(hl)
        sub e
        ld (W_L2 + 2),a
        ld a,e
        ld (W_L2 + 4),a
        ld a,(ix+4)
        add a,a
        add a,a
        add a,a
        dec a
        add a,e
        ld (W_L2 + 5),a
        inc hl
        ld l,(hl)                               ; its line in the picture less its line on the screen, modulo 192
        ld h,0
        or a
        sbc hl,bc
        jr nc,.sy
        add hl,192
.sy:    ld a,l
        ld (W_L2 + 3),a
        ld a,1
        ld (W_L2),a
        ELSE
        nextreg 0x50,PAINTPG
        call p_boss
        ENDIF
.done:  ld hl,(W_T)
        ld a,(V_SPD)
        call hlib_pace_wait
        pop ix
        PAGES_OUT
        ld a,DELTA_B
        call hlib_r_set
        ld a,(V_RSUM)
        call hlib_r_add
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        ret

; ---- six crocodiles on the hidden working picture ---------------------------------------------------------------------------
e_crocs:
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        call hlib_pace_open
        IFNDEF PAINTED
        ld a,(W_CH)
        xor 1
        ld hl,W_CS
        ld b,L2A
        jr z,.a
        ld hl,W_CS + 12
        ld b,L2B
.a:     ld (W_CO),hl
        ld a,b
        ld (W_L2 + 1),a
        add a,a
        ld (W_CB),a
        ld hl,crocwin
        ld de,W_L2 + 2
        ld bc,6
        ldir
        ld a,2
        ld (W_L2),a
        ; take the changed ones' old boxes away, then draw them
        ld a,1
        call .all
        xor a
        call .all
        ELSE
        exx                                     ; the game counts on them here, not at the other bosses
        push bc
        push de
        push hl
        exx
        nextreg 0x50,PAINTPG
        call p_crocs
        exx
        pop hl
        pop de
        pop bc
        exx
        ENDIF
        ld hl,6 * 514
        ld a,(V_SPD)
        call hlib_pace_wait
        PAGES_OUT
        ld a,DELTA_C
        call hlib_r_set
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        jp SITE_LOCAL_CROCS_DONE
        IFNDEF PAINTED
.all:   ld (W_CI),a
        ld ix,SITE_LOCAL_REC_CROCS
        ld hl,(W_CO)
        ld b,6
.c:     push bc
        push hl
        ld a,(hl)
        cp (ix+2)
        jr nz,.ch
        inc hl
        ld a,(hl)
        cp (ix+0)
        jr z,.same
        dec hl
.ch:    ld a,(ix+1)
        and 0xFC
        add a,a
        ld (W_CX),a
        ld a,(W_CI)
        or a
        jr z,.draw
        ld a,(hl)
        inc a
        call nz,croc_off
        jr .same
.draw:  ld a,(ix+2)
        ld (hl),a
        inc hl
        ld a,(ix+0)
        ld (hl),a
        call croc_on
.same:  pop hl
        inc hl
        inc hl
        ld bc,12
        add ix,bc
        pop bc
        djnz .c
        ret
crocwin: DB 0,0,0,255,0,LINES - 1

; HL -> (picture, line + 32) of an old box: the lines the new one (IX) does not cover, transparent
croc_off:
        inc hl
        ld c,(hl)                               ; line + 32
        ld b,40
.r:     ld a,c
        sub (ix+0)
        cp 40
        jr c,.next                              ; the new box covers it
        call line_at
        jr nc,.next
        push bc
        ld (hl),0xE3
        ld d,h
        ld e,l
        inc de
        ld bc,55
        ldir
        pop bc
.next:  inc c
        djnz .r
        ret
; C = line + 32 -> HL = the place of column W_CX of that line in slot 3, its page there. No carry: not on the screen. BC, DE kept.
line_at: ld a,c
        sub 32
        ccf
        ret nc
        cp LINES
        ret nc
        ld h,a
        and 0xE0
        rlca
        rlca
        rlca
        ld l,a
        ld a,(W_CB)
        add a,l
        nextreg 0x53,a
        ld a,h
        and 0x1F
        or high TB
        ld h,a
        ld a,(W_CX)
        ld l,a
        scf
        ret

; IX = a crocodile: its box drawn
croc_on:
        nextreg 0x53,TAB
        ld a,(ix+2)
        ld hl,T_CROC
        add hl,a
        ld a,(hl)                               ; 0-12: three a page
        ld c,CROCPAGE
.d:     sub 3
        jr c,.p
        inc c
        jr .d
.p:     add a,3
        ld b,a
        ld a,c
        nextreg 0x50,a
        ld hl,0
        ld de,2240
        inc b
        jr .m1
.m:     add hl,de
.m1:    djnz .m
        ld c,(ix+0)
        ld b,40
.r:     push hl
        call line_at
        ex de,hl
        pop hl
        jr nc,.skip
        push bc
        DUP 56
        ldi
        EDUP
        pop bc
        jr .n
.skip:  add hl,56
.n:     inc c
        dec b
        jp nz,.r
        nextreg 0x53,TAB
        nextreg 0x50,0xFF
        ret

; both working pictures transparent where crocodiles come (columns 0-55, 200-255), no box in them
croc_clear:
        xor a
        ld (W_DIRTY),a
        ld a,L2A * 2
        call .one
        ld a,L2B * 2
        call .one
        ld hl,W_CS
        ld b,24
.s:     ld (hl),0xFF
        inc hl
        djnz .s
        nextreg 0x53,TAB
        ret
.one:   ld b,6
.pg:    nextreg 0x53,a
        push af
        push bc
        ld hl,TB
        ld (hl),0xE3
        ld de,TB + 1
        ld bc,0x1FFF
        ldir
        pop bc
        pop af
        inc a
        djnz .pg
        ret

        ENDIF
; ---- a scene is over (or the first one starts) -----------------------------------------------------------------------------
e_new:  HLIB_R_IN
        push af
        push bc
        xor a
        ld (V_PEND),a
        HLIB_SPEED_IN V_SPD
        IFNDEF PAINTED
        push de
        push hl
        PAGES_IN
        xor a
        ld (W_L2),a
        ld a,(W_DIRTY)
        or a
        call nz,croc_clear
        PAGES_OUT
        pop hl
        pop de
        ENDIF
        HLIB_SPEED_OUT V_SPD
        pop bc
        ld a,DELTA_N
        call hlib_r_set
        pop af
        HLIB_R_OUT
        and a
        jr z,.first
        jp SITE_LOCAL_SCENE_NEXT
.first: jp SITE_LOCAL_SCENE_LOAD

        IFNDEF PAINTED
; ---- the dissolve of a scene end ----------------------------------------------------------------------------------------------
; A dot whose ROM bit is 0 becomes transparent: the game takes the same dot out of the screen below, so the paper shows.
STEP_T    EQU 14494                             ; not-address: 206,547 T, a step of the original (1/16 lines)
PREP_T    EQU 12440                             ; not-address: 2.5 frames, then its HALT ends the third one
e_fade: HLIB_SPEED_IN V_FSPD
        PAGES_IN
        xor a
        ld (V_PEND),a
        ld (W_STEP),a
        ld (HLIB_V_PACE + 10),a                 ; no window open
        ld a,1
        ld (V_FADE),a
        call fade_copy
        PAGES_OUT
        call fade_first
e_fade2:
        push af
        push bc
        push de
        push hl
        PAGES_IN
        ld hl,STEP_T
        xor a
        call hlib_pace_wait
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
        call hide
        PAGES_OUT
        xor a
        ld (V_FADE),a
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT V_FSPD
        ret

fade_first:
        ld hl,0x78                              ; not-address: the first ROM byte, as the original's entry
        ld (SITE_LOCAL_DATA_DISSOLVE_ROM),hl
        ld c,17                                 ; its steps
        jp e_step.fig

; the patterns of the sprites on show, a copy a sprite, in the dissolve's own pages; a boss's box in working picture 1
fade_copy:
        ld a,(V_SHOWN)
        ld (W_NF),a
        or a
        jr z,.boss
        ld b,a
        ld c,0                                  ; the sprite
.s:     push bc
        call fade_tile                          ; DE = its tile
        ld a,e
        and 0x3F
        ld l,a
        ld a,d
        rl e
        rla
        rl e
        rla
        add a,PATPAGE
        nextreg 0x50,a
        ld h,l
        ld l,0
        srl h
        rr l
        push hl
        call fade_at                            ; HL = its place in slot 3
        ex de,hl
        pop hl
        ld bc,128
        ldir
        pop bc
        inc c
        djnz .s
        nextreg 0x50,0xFF
.boss:  ld a,(W_L2S)
        dec a
        jr nz,.no
        ld a,(W_L2S + 6)
        ld c,a
.r:     ld a,c                                  ; line C of the window: from the ready picture (slot 0) to the working one (slot 3)
        call .src
        push bc
        ld a,(W_L2S + 4)
        ld b,a
        ld a,(W_L2S + 5)
        sub b
        inc a
        ld c,a
        ld b,0
        ldir
        pop bc
        ld a,(W_L2S + 7)
        cp c
        jr z,.e
        inc c
        jr .r
.e:
        nextreg 0x50,0xFF
        ld a,L2A                                ; working picture 1 takes its place
        nextreg 0x12,a
        nextreg 0x16,0
        nextreg 0x17,0
        ld a,1
        ld (W_DIRTY),a
.no:    nextreg 0x53,TAB
        ret
.src:   call l2_line                            ; the target: line A, the window's first column
        ex de,hl
        ld h,c
        ld a,(W_L2S + 3)                        ; the source: + the scroll
        add a,h
        jr c,.w
        cp 192
        jr c,.nw
.w:     sub 192
.nw:    ld h,a
        and 0xE0
        rlca
        rlca
        rlca
        ld l,a
        ld a,(W_L2S + 1)
        add a,a
        add a,l
        nextreg 0x50,a
        ld a,h
        and 0x1F
        ld h,a
        ld a,(W_L2S + 2)
        add a,e
        ld l,a
        ret
; A = a line -> HL = the window's first column of it in working picture 1, its page in slot 3. AF lost
l2_line: ld h,a
        and 0xE0
        rlca
        rlca
        rlca
        add a,L2A * 2
        nextreg 0x53,a
        ld a,h
        and 0x1F
        or high TB
        ld h,a
        ld a,(W_L2S + 4)
        ld l,a
        ret
; C = a sprite on show -> DE = its tile
fade_tile:
        ld a,(W_LS)
        ld h,a
        ld l,0
        add hl,L_TILE
        ld a,c
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ret
; C = a sprite -> HL = its pattern's place in the dissolve's pages, the page in slot 3
fade_at:
        ld a,c
        rlca
        rlca
        and 1
        add a,FADEPAGE
        nextreg 0x53,a
        ld a,c
        and 0x3F
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or high TB
        ld h,a
        ret

; the next step of any dissolve: the original's own, or with figures on show their dots with it
e_step: ld a,(V_FADE)
        or a
        jp z,SITE_LOCAL_DISSOLVE_STEP
.fig:   push bc
        PAGES_IN
        call fade_dots
        ld hl,0
        ld (HLIB_V_PACE + 4),hl                 ; no debt: the HALT sets the time
        ld hl,PREP_T
        xor a
        call hlib_pace_wait
        ei
        halt
        di
        call hlib_pace_open
        call commit
        call fade_boss
        ld hl,W_STEP
        inc (hl)
        PAGES_OUT
        pop bc
        jp SITE_LOCAL_DISSOLVE_DRAW             ; at 28 MHz until e_fade gives the caller's speed back

; A = a line, W_STEP -> HL = the ROM byte of its column 0
rom_row: ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(W_STEP)
        add a,h
        ld h,a
        add hl,0x78                             ; not-address: the first ROM byte the dissolve reads
        ret

; the sprites on show with this step's dots out, as a new list
fade_dots:
        ld a,(W_LS)
        ld h,a
        xor high (W_LISTA ^ W_LISTB)
        ld (W_L),a
        ld d,a
        ld l,0
        ld e,l
        ld bc,0x400
        ldir
        ld a,(W_NF)
        ld (W_N),a
        call keep
        ld hl,W_GEN
        inc (hl)
        jr nz,.g
        inc (hl)
.g:     ld a,(hl)
        inc hl
        cp (hl)
        jr nz,.g2
        dec hl
        inc (hl)
.g2:    ld a,(W_NF)
        or a
        ret z
        ld b,a
        ld c,0
.s:     push bc
        call .one
        ld a,(HLIB_V_PACE + 10)
        or a
        call nz,hlib_pace_tick
        pop bc
        inc c
        djnz .s
        nextreg 0x53,TAB
        ret
.one:   ld a,(W_L)                              ; its attributes
        ld h,a
        ld l,0
        ld e,c
        ld d,5
        mul d,e
        add hl,de
        ld (W_M),hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        sub 32
        ld (W_ROW),a                            ; its first line on the screen (mod 256)
        ld a,(hl)
        and 1
        ld d,a
        ex de,hl
        add hl,-32                              ; its first column, -31 to 255
        ld a,l
        and 7
        ld (W_COL),a                            ; dots into the ROM byte
        ld b,3
.q:     sra h
        rr l
        djnz .q
        ld (W_CX),hl                            ; the byte column, -4 to 31
        call fade_at
        push hl
        ld b,16
.r:     push bc
        ld a,(W_ROW)
        cp LINES
        jr nc,.nr
        push hl
        call rom_row
        ld de,(W_CX)
        add hl,de
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld c,(hl)
        pop hl
        ld a,(W_COL)
        or a
        jr z,.al
        ld b,a
.sh:    sla c
        rl e
        rl d
        djnz .sh
.al:    ld c,d
        call .four
        ld c,e
        call .four
        jr .rn
.nr:    add hl,8
.rn:    ld a,(W_ROW)
        inc a
        ld (W_ROW),a
        pop bc
        djnz .r
        call free                               ; a pattern place of its own
        pop de                                  ; the copy
        jr nc,.ok
        ld hl,V_BAD
        inc (hl)
        ld hl,(W_M)
        add hl,3
        ld (hl),0
        ret
.ok:    ld c,a
        ld l,a
        ld h,high W_OWNL
        set 7,l
        ld (hl),0xFF                            ; no tile's
        ld hl,(W_M)
        add hl,3
        ld a,c
        srl a
        ld b,0x80
        jr nc,.n6
        ld b,0xC0
.n6:    or 0xC0
        ld (hl),a
        inc hl
        ld (hl),b
        ex de,hl
        ld a,c
        jp send
.four:  ld b,4                                  ; two dots a pattern byte
.px:    ld a,(hl)
        rl c
        jr c,.h1
        and 0x0F
.h1:    rl c
        jr c,.h2
        and 0xF0
.h2:    ld (hl),a
        inc hl
        djnz .px
        ret

; the boss on show loses this step's dots: its box is in working picture 1
fade_boss:
        ld a,(W_L2S)
        dec a
        ret nz
        ld a,(W_L2S + 6)
.r:     ld (W_ROW),a
        call rom_row
        ld a,(W_L2S + 4)
        rrca
        rrca
        rrca
        and 0x1F
        add hl,a
        ex de,hl                                ; the ROM's bytes
        ld a,(W_ROW)
        call l2_line
        ld a,(W_L2S + 4)
        ld c,a
        ld a,(W_L2S + 5)
        sub c
        inc a
        rrca
        rrca
        rrca
        and 0x1F
        ld b,a                                  ; bytes across, 1 to 21
        ld c,0xE3
.b:     ld a,(de)
        inc de
        DUP 8
        rlca
        jr c,$ + 3
        ld (hl),c
        inc l
        EDUP
        djnz .b
        ld a,(W_L2S + 7)
        ld c,a
        ld a,(W_ROW)
        cp c
        inc a
        jr c,.r
        nextreg 0x53,TAB
        ret
        ELSE
        INCLUDE "rod_land_paint.asm"
        ENDIF
        ASSERT $ <= 0x3C80
rom_end:

        IFNDEF PAINTED
; ---- set-up (the loader stub calls it once) ---------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,palette
        ld b,0
.k:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .k
        nextreg 0x43,0x60                       ; second sprite palette: the same colours dimmed
        nextreg 0x40,0
        ld hl,palette
.d:     ld a,(hl)
        inc hl
        call dim
        nextreg 0x41,a
        djnz .d
        nextreg 0x43,0x50                       ; second Layer 2 palette: index = colour, dimmed; the transparent one stays
        nextreg 0x40,0
.l:     ld a,b
        cp 0xE3                                 ; not-address: Layer 2's transparent colour
        call nz,dim
        nextreg 0x41,a
        inc b
        jr nz,.l
        nextreg 0x43,0x20
        nextreg 0x4B,0                          ; transparent index 0
        nextreg 0x14,0xE3                       ; Layer 2's transparent colour
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,LINES - 1
        nextreg 0x15,0x01                       ; sprites on, over Layer 2 over the ULA
        ret
; a colour (RRRGGGBB) as the ULA dims white: 0xFF -> 0xB6
dim:    ld c,a
        srl a
        and 0x49                                ; not-address: the top bit of each part, one place down
        neg
        add a,c
        ret
palette: DS 256                                 ; the build fills it
setup_end:

        SAVEBIN "rodland_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "rodland_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above
        ENDIF

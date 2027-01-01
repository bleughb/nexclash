; Pang: "Painted scenery" from the picture pack beside the patch (docs/formats/NXB.md, nxc.pang-painted-zx0@1; games/pang.md).
; Page 26 (bank 13's lower page), in every build: the shared reader (lib/nxb_reader.asm) and this game's jobs. The builds with
; the line on come here through 0xFFFD, the page at slot 7, the hooks' page STATE at slot 0:
; - D = 255, once, before the game runs: the painted frame and panel onto Layer 2 with the letters and digits for it, and the painted
;   figures: their patterns, the hooks' picture tables, the sprites' palette. The opening picture, if it is on show, stays;
; - D = 1, E = 0 to 6: a page outside the stages from the card: the title, the map, the bonus page for player 1, player 2 and both, the
;   ending, the opening picture (before D = 255): 256 x 192 in pages of its own, with colours of its own in Layer 2's second palette. D = 2 to 9: what moves on it and how it
;   goes (nxb_job);
; - D = 0, E = the stage: what the game has printed in its panel; its place from the card, unless it is the one kept from the time
;   before (a life lost), then the bars and ladders the game has just set up, drawn over a copy of it on Layer 2, and the colours of
;   the time of day.
; What is not there or does not pass its checks is not shown: without its frame and panel no stage is painted but for the figures, a
; stage without its picture has the game's own in the painted frame, a page without its picture is the game's.

        DEVICE NOSLOT64K
        OPT --zxnext

; ---- the hooks' page (asm/pang_hooks.asm has the same names) ----
STATE   EQU 21          ; not-address
PICS    EQU 0x0600      ; not-address: picture and pattern tables, 768 bytes
TABLES  EQU 768         ; not-address
PATPAGE EQU 40          ; not-address: two pages of patterns
L_ON    EQU 0x0A00      ; not-address
L_HOLE  EQU 0x0A01      ; not-address
L_NBAR  EQU 0x0A04      ; not-address
L_BARS  EQU 0x0A10      ; not-address
L_PAN   EQU 0x0A06      ; not-address
L_SEC   EQU 0x0A07      ; not-address
L_MIN   EQU 0x0A08      ; not-address
L_PAIR  EQU 0x0A09      ; not-address
L_WHO   EQU 0x0A0A      ; not-address
L_SCORE EQU 0x0A80      ; not-address
L_PAGE  EQU 0x0A0B      ; not-address
L_PTR   EQU 0x0A0C      ; not-address
L_SAID  EQU 0x0A0E      ; not-address
L_SAVE  EQU 0x0B00      ; not-address: free outside the stages
LSHOW   EQU 48          ; not-address: Layer 2's first page
LPANEL  EQU 53          ; not-address: its last: the panel, lines 160-191
LCLEAN  EQU 54          ; not-address: the place alone, 5 pages
LGROUND EQU 80          ; not-address: the panel without what changes
LFONT   EQU 68          ; not-address: glyphs of 64 bytes, 255 see-through:
G_THIN  EQU 0           ; not-address: 0-9 : - . ! ? A-Z
G_HIGH  EQU 41          ; not-address: the digits of the high score
G_PINK  EQU 51          ; not-address: A-Z: HIT FIRE
G_FACES EQU 77          ; not-address: a face for each player
LDIG    EQU 69          ; not-address: two pages of tiles, a digit on the ground of its cell:
T_TIME  EQU 0           ; not-address: LDIG: 10 for the minutes, tens, units
T_ONE   EQU 30          ; not-address: 10 for each cell of player 1's score
T_TWO   EQU 0           ; not-address: LDIG + 1: the same of player 2's
PAL_ALL EQU 0x10        ; not-address: NR 0x43: Layer 2 shows its first palette
PAL_BARE EQU 0x14       ; not-address: its second, where the numbers of place and bars and the see-through one are black
WAIT    EQU 3           ; not-address: L_ON at a stage's start: Layer 2 comes on with the second flip
; ---- the sprites' palette ----
BALLSET EQU 2           ; not-address: the balls' palette offset
; ---- an entry: a place (kind 0, the stage's number) ----
E_LENS  EQU 400         ; not-address: behind 200 colours: the five streams' lengths
E_DATA  EQU 410         ; not-address: the streams, one for each 32 lines of 256
; ---- frame and panel (kind 1, number 0) ----
P_N     EQU 43          ; not-address: colours 211-253
P_LENS  EQU 86          ; not-address: behind them: the nine streams' lengths
P_DATA  EQU 104         ; not-address: Layer 2's six pages, the glyphs, two pages of tiles
; ---- bars and ladders (kind 2, 0 day, 1 sunset, 2 night) ----
S_N     EQU 11          ; not-address: colours 200-210
S_SIZE  EQU 2*S_N+14*64+128 ; not-address: the colours, 14 tiles of 64, the ladder's piece of 16 x 8 (255: see-through)
S_TILES EQU 2*S_N       ; not-address
S_LADDER EQU 2*S_N+14*64 ; not-address
; ---- the figures (kind 3, number 0) ----
F_BALLS EQU 512         ; not-address: behind 16 palettes of 16 colours: the balls' at three times of the day
F_TABLE EQU 608         ; not-address
F_LENS  EQU 1376        ; not-address: the lengths of the two pages of patterns
F_DATA  EQU 1380        ; not-address
CLEAR   EQU 255         ; not-address: Layer 2's see-through colour number
KEYCOL  EQU 0xE3        ; not-address: and its colour

; ---- a page outside the stages (kind 4, 0 title, 1 map, 2 to 4 bonus: player 1, player 2, both, 5 ending, 6 the opening picture) ----
G_LENS  EQU 512         ; not-address: behind 256 colours: the seven streams' lengths
G_DATA  EQU 526         ; not-address: the streams: the six pages, the page EXTRA
PAGES   EQU 72          ; not-address: where the picture goes
OPEN    EQU LCLEAN      ; not-address: the opening picture: six pages, free until the first stage. It is on show while the title is read
P_OPEN  EQU 6           ; not-address: its number
EXTRA   EQU 78          ; not-address: glyphs of 64 bytes: 0-9 : - . ! ? A-Z, the (c) sign, A-Z again in the title's other colours; and
X_MOUTH EQU 0x1100      ; not-address: the title's three mouths of 24 x 16 (the first glyph behind the 68 is theirs)
X_CAR   EQU 0x1580      ; not-address: the ending's car: 16 colours,
X_PATS  EQU 0x1600      ; not-address: two pictures of 6 patterns of 128 bytes
ECLEAN  EQU 79          ; not-address: the lines of the picture where its text changes, without it
G_LETTER EQU 15         ; not-address: A
G_COPY  EQU 41          ; not-address: the (c) sign
G_TWO   EQU 42          ; not-address: A of the second alphabet
CARPAT  EQU 116         ; not-address: the car's place in the sprite memory, in patterns of 128 bytes (the aeroplane is before it)
CARPAL  EQU 15          ; not-address: its palette offset
CARX    EQU 108+32      ; not-address: its sprites' first column
CARY    EQU 50+32       ; not-address: and line
BORDER  EQU 17          ; not-address: the ULA's colour of the border the game gives map, bonus page and ending
C_HILL  EQU 3           ; not-address: places in the Copper's list: the value of each band's MOVE
C_GROUND EQU 7          ; not-address
C_CLOUD EQU 15          ; not-address

        ORG 0xE000      ; not-address: the page at slot 7
page:
NXB_MAXE  EQU 64
NXB_BUF   EQU 60        ; not-address: pages 60-67
NXB_STACK EQU 0xFFF0    ; not-address: in the reader's own page
        INCLUDE "lib/nxb_reader.asm"

j_have: db 255          ; the stage whose place is in the pages LCLEAN
j_mood: db 255          ; the time of day whose bars are in j_set
j_stage: db 0
j_lens: ds 18
j_at:   dw 0
j_moods: ds 96          ; the balls' colours: day, sunset, night
j_figs: db 0            ; 1: they are there
j_n:    db 0
j_x:    dw 0
j_len:  db 0
j_flag: db 0
j_index: db 0

j_edge: dw 0            ; the border's colour as it was
j_ride: ds 2            ; the ending: passes, columns the clouds have moved
j_page: db 0            ; the page that is read

nxb_job:
        ld a,d
        inc a
        jp z,figures
        dec a
        jr z,stage
        dec a
        jp z,outside
        dec a
        jp z,dark
        dec a
        jp z,back
        dec a
        jp z,say
        dec a
        jp z,mouth
        dec a
        jp z,bonus
        dec a
        jp z,ride
        dec a
        jp z,tell
        jp column

; ==== a stage ================================================================================================================
stage:  ld a,e
        ld (j_stage),a
        xor a
        ld (L_ON),a
        ld (L_HOLE),a
        ld (L_NBAR),a
        ld a,(L_PAN)
        or a
        ret z
        call regs
        call texts
        ld a,(j_stage)
        ld hl,j_have
        cp (hl)
        jr z,.place
        ld (hl),255
        call place
        jr c,bare
        ld a,(j_stage)
        ld (j_have),a
.place: call bars
        jr c,bare
        call colours
        call copy
        call draw
        ld a,WAIT
        ld (L_ON),a
        ret

; no picture for this stage: the window is see-through, the game's own is seen in the painted frame
bare:   ld hl,0x8808            ; not-address: line 8, column 8 at slot 4
        ld a,LSHOW
.p:     nextreg 0x54,a
        ld c,a
.l:     ld l,8
        ld b,240                ; not-address: the window's width
.x:     ld (hl),CLEAR
        inc l
        djnz .x
        inc h
        ld a,h
        cp 0x98                 ; not-address: line 24 of a page
        jr nz,.on
        ld a,c
        cp LSHOW+4
        jr z,.e                 ; line 152
        ld a,h
.on:    cp 0xA0                 ; not-address: behind slot 4
        jr nz,.l
        ld h,0x80               ; not-address: the page at slot 4
        ld a,c
        inc a
        jr .p
.e:     nextreg 0x43,PAL_ALL
        ret

; the stage's place from the card into LCLEAN, its colours into Layer 2's palette. Carry: none
place:  ld a,(j_stage)
        ld c,a
        ld b,0
        ld hl,0
        call nxb_find
        ret c
        ld de,E_DATA+5
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        nextreg 0x56,NXB_BUF+1
        ld hl,0xA000+E_LENS     ; not-address: the page at slot 5
        ld de,j_lens
        ld bc,10
        ldir
        ld hl,E_DATA
        ld ix,j_lens
        ld b,5
        call lengths
        jp c,nxb_fail
        nextreg 0x43,PAL_BARE   ; into the first palette, the second is shown
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: the page at slot 5
        ld b,200
        call pairs
        ld hl,E_DATA
        ld ix,j_lens
        ld a,LCLEAN
        ld b,5
; unpack: B streams from HL within the entry, their lengths at IX, into the pages A, A + 1, ... Carry: one is not a page long
unpack: ld (j_at),hl
.s:     push bc
        push af
        nextreg 0x54,a
        ld hl,(j_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,NXB_BUF
        nextreg 0x55,a          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000            ; not-address: the page at slot 4
        call dzx0
        ld a,d
        xor 0xA0                ; not-address: the end of slot 4
        or e
        jr nz,.bad
        ld hl,(j_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (j_at),hl
        inc ix
        inc ix
        pop af
        inc a
        pop bc
        djnz .s
        or a
        ret
.bad:   pop af
        pop bc
        jp nxb_fail

; lengths: B streams from HL within the entry, their lengths at IX: each 1 or more and within two pages, together the entry
lengths: ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        push hl
        ld a,h
        and 0x1F
        ld h,a
        add hl,de
        jr c,.no
        push bc
        ld bc,0x4001            ; not-address: two pages and one
        or a
        sbc hl,bc
        pop bc
        jr nc,.no
        pop hl
        add hl,de
        ret c
        inc ix
        inc ix
        djnz lengths
        ld de,(nxb_ent+8)
        or a
        sbc hl,de
        ret z
        scf
        ret
.no:    pop hl
        scf
        ret

; pairs: B colours of two bytes from HL into the palette that is chosen
pairs:  ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz pairs
        ret

; the time of day -> A
mood:   ld a,(j_stage)
.l:     sub 3
        jr nc,.l
        add a,3
        ret

; the bars and ladders of the time of day into j_set. Carry: none
bars:   call mood
        ld hl,j_mood
        cp (hl)
        ret z
        ld (hl),255
        ld c,a
        ld b,0
        ld hl,2
        call nxb_find
        ret c
        ld de,S_SIZE
        call nxb_load
        ret c
        ld hl,(nxb_ent+8)
        ld de,S_SIZE
        or a
        sbc hl,de
        jp nz,nxb_fail
        nextreg 0x55,NXB_BUF
        ld hl,0xA000            ; not-address: the page at slot 5
        ld de,j_set
        ld bc,S_SIZE
        ldir
        call mood
        ld (j_mood),a
        or a
        ret

; what this patch shows Layer 2 with: the whole screen
regs:   nextreg 0x12,LSHOW/2
        nextreg 0x70,0          ; 256 x 192, 256 colours
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x14,KEYCOL
        nextreg 0x1C,0x01       ; its clip window
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        ret

; the colours of the time of day
colours: nextreg 0x43,PAL_BARE
        nextreg 0x40,200
        ld hl,j_set
        ld b,S_N
        call pairs
        ld a,(j_figs)
        or a
        ret z
        call mood
        ld d,a
        ld e,32
        mul d,e
        ld hl,j_moods
        add hl,de
        nextreg 0x43,0x24       ; the sprites' first palette, Layer 2 still shows its second
        nextreg 0x40,16*BALLSET
        ld b,16
        jp pairs

; the place onto Layer 2, inside the frame: lines 8-151, columns 8-247
copy:   ld hl,0x8808            ; not-address: line 8, column 8 at slot 4
        ld a,LCLEAN
.p:     nextreg 0x54,a
        push af
        add a,LSHOW-LCLEAN
        nextreg 0x55,a
.l:     ld d,h
        set 5,d                 ; slot 5
        res 6,d
        ld e,8
        ld l,e
        ld bc,240               ; not-address: the window's width
        ldir
        inc h
        ld a,h
        cp 0x98                 ; not-address: line 24 of a page
        jr nz,.on
        pop af
        cp LCLEAN+4
        ret z                   ; line 152
        push af
        ld a,h
.on:    cp 0xA0                 ; not-address: behind slot 4
        jr nz,.l
        ld h,0x80               ; not-address: the page at slot 4
        pop af
        inc a
        jr .p

; ==== the panel ==============================================================================================================
; what the game has printed for this stage. The clean panel gives the ground of every cell
texts:  nextreg 0x54,LPANEL
        nextreg 0x55,LFONT
        nextreg 0x56,LGROUND
        ld hl,SITE_LOCAL_PANEL_PLACE
        ld de,0x8000+1*0x800+9*8        ; not-address: row 21, column 9
        ld c,G_THIN+15
        call line
        ld hl,SITE_LOCAL_PANEL_STAGE
        ld de,0x8000+2*0x800+11*8       ; not-address: a glyph's place at slot 4
        ld c,G_THIN+15
        call line
        ld a,(SITE_LOCAL_PANEL_PLAYERS)
        ld (L_WHO),a
        ld hl,SITE_LOCAL_PANEL_HITFIRE
        bit 2,a
        jr z,.hit
        ld hl,blanks
.hit:   ld de,0x8000+2*0x800+24*8       ; not-address: a glyph's place at slot 4
        ld c,G_PINK
        call line
        ld a,(SITE_LOCAL_LIVES)
        ld de,0x8000+3*0x800+1*8        ; not-address: a glyph's place at slot 4
        ld c,G_FACES
        call faces
        ld a,(SITE_LOCAL_LIVES+1)
        ld de,0x8000+3*0x800+27*8       ; not-address: a glyph's place at slot 4
        ld c,G_FACES+1
        call faces
        ld hl,SITE_LOCAL_PANEL_HIGH
        ld de,0x8000+3*0x800+19*8       ; not-address: a glyph's place at slot 4
        ld b,3
.high:  push bc
        ld a,(hl)
        swapnib
        call .hd
        ld a,(hl)
        inc hl
        call .hd
        pop bc
        djnz .high
; the digits that change in play: tiles, as the hooks draw them
        nextreg 0x55,LDIG
        ld a,(SITE_LOCAL_CLOCK)
        ld (L_MIN),a
        ld de,0x8000+14*8               ; not-address: a glyph's place at slot 4
        ld c,T_TIME
        cp 10
        call c,tile
        ld a,(SITE_LOCAL_CLOCK+1)
        ld (L_SEC),a
        ld e,16*8
        ld c,T_TIME+10
        call two
        ld hl,SITE_LOCAL_PANEL_SCORES
        ld ix,L_SCORE
        ld de,0x8000+1*0x800+1*8        ; not-address: a glyph's place at slot 4
        ld c,T_ONE
        call score
        nextreg 0x55,LDIG+1
        ld e,25*8
        ld c,T_TWO
        call score
        ld a,(SITE_LOCAL_PANEL_PAIR)
        ld (L_PAIR),a
        ret
.hd:    and 15
        add a,G_HIGH
        jr glyph

; score: three bytes from HL, tiles from C on, to DE; IX: what is on show
score:  ld b,3
.l:     push bc
        ld a,(hl)
        inc hl
        ld (ix+0),a
        inc ix
        push hl
        call two
        pop hl
        ld a,c
        pop bc
        ld c,a
        djnz .l
        ret
; two: the two digits of A, tiles from C on and from C + 10 on, to DE; both go on
two:    push af
        swapnib
        and 15
        call tile
        pop af
        and 15
; tile: number A of the ten from C on to DE; C and DE go on
tile:   push hl
        push bc
        push de
        add a,c
        call place64
        call lines
        pop de
        pop bc
        pop hl
        ld a,c
        add a,10
        ld c,a
        add de,8
        ret
; line: the characters from HL, 0 ends, to DE. C = the glyph of A
line:   ld a,(hl)
        inc hl
        or a
        ret z
        cp 'A'
        jr c,.sign
        sub 'A'
        cp 26
        jr nc,.other
        add a,c
        jr .put
.sign:  sub '0'
        cp 11                   ; the digits and the colon
        jr c,.put
        cp '-'-'0'
        ld a,G_THIN+11
        jr z,.put
        dec hl
        ld a,(hl)
        inc hl
        cp '.'
        ld a,G_THIN+12
        jr z,.put
.other: cp 0x7F-'A'             ; not-address: the (c) sign: on a page only
        ld a,G_COPY
        jr z,.put
.none:  ld a,255                ; a blank: the ground
.put:   call glyph
        jr line
; faces: A = lives left with the one in play: at most four, glyph C, the cells beyond them bare, to DE
faces:  ld b,4
.l:     cp 2
        push af
        ld a,255
        jr c,.p
        ld a,c
.p:     push bc
        call glyph
        pop bc
        pop af
        jr c,.n
        dec a
.n:     djnz .l
        ret
; glyph: A (255 none) on the clean ground to DE at slot 4; DE goes on. Keeps BC, HL
glyph:  push hl
        push bc
        push de
        push af
        ld h,d
        ld l,e
        set 6,h                 ; slot 6: the same cell of the clean panel
        push de
        ld a,8
.g:     ld bc,8
        ldir
        add hl,256-8
        add de,256-8
        dec a
        jr nz,.g
        pop de
        pop af
        cp 255
        jr z,.e
        call place64
        ld a,CLEAR
        ld b,8
.y:     push bc
        ld bc,8
        ldirx
        add de,256-8
        pop bc
        djnz .y
.e:     pop de
        pop bc
        pop hl
        add de,8
        ret
; place64: A = a glyph or tile -> HL = its 64 bytes at slot 5
place64: ld h,a
        ld l,64
        ex de,hl
        mul d,e
        ex de,hl
        ld a,h
        or 0xA0                 ; not-address: the page at slot 5
        ld h,a
        ret
; lines: 8 x 8 bytes from HL to DE
lines:  ld a,8
.l:     ld bc,8
        ldir
        add de,256-8
        dec a
        jr nz,.l
        ret
blanks: ds 8,32
        db 0

; the game's own lists: bars, then ladders. A breaking bar is noted for the hooks
draw:   ld hl,SITE_LOCAL_BARS
.b:     ld a,(hl)
        cp 255
        jr z,ladders
        ld e,a
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld (j_x),de
        ld (j_flag),a
        and 31
        jr z,.n
        ld (j_len),a
        ld a,(j_flag)
        bit 6,a
        call nz,note
        xor a
.c:     ld (j_index),a
        call which
        ld h,0
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,j_set+S_TILES
        add hl,de
        ld de,(j_x)
        call cell
        ld hl,j_x
        ld a,(j_flag)
        rla
        jr nc,.across
        inc hl
.across: inc (hl)
        ld a,(j_len)
        ld b,a
        ld a,(j_index)
        inc a
        cp b
        jr c,.c
.n:     pop hl
        jr .b

ladders: ld hl,SITE_LOCAL_LADDERS
.l:     ld a,(hl)
        cp 255
        ret z
        ld e,a
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
.p:     push bc
        push de
        ld hl,j_set+S_LADDER
        call half
        pop de
        push de
        inc e
        ld hl,j_set+S_LADDER+8
        call half
        pop de
        inc d
        pop bc
        djnz .p
        pop hl
        jr .l
half:   ld a,8                  ; what a line of the ladder's piece has beyond the 8 pixels
        jr cell.go

; which: the tile of cell j_index of the bar j_flag, j_len: start, middle, end, single; standing 4 on; breaking 7 on -> A
which:  ld a,(j_len)
        ld b,a
        dec a
        ld c,3
        jr z,.have
        ld a,(j_index)
        ld c,0
        or a
        jr z,.have
        inc a
        cp b
        ld c,2
        jr z,.have
        dec c
.have:  ld a,(j_flag)
        ld b,a
        ld a,c
        bit 7,b
        jr z,.lies
        cp 3
        jr z,.lies              ; one cell has no way it stands
        add a,4
.lies:  bit 6,b
        ret z
        add a,7
        ret

; cell: 8 x 8 pixels from HL to cell E, D of the window, 255 left out. A = bytes to skip after each line
cell:   xor a
.go:    ld (.skip+1),a
        ld a,d
        inc a
        ld d,a
        rrca
        rrca
        and 7
        add a,LSHOW
        nextreg 0x54,a
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        or 0x80                 ; not-address: the page at slot 4
        ld d,a
        ld a,e
        inc a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld c,8
.l:     ld b,8
.d:     ld a,(hl)
        inc hl
        cp CLEAR
        jr z,.no
        ld (de),a
.no:    inc e
        djnz .d
        ld a,e
        sub 8
        ld e,a
        inc d
.skip:  ld a,0                  ; (written above)
        add hl,a
        dec c
        jr nz,.l
        ret

; note: the breaking bar j_x, j_flag, j_len for the hooks: its place in the map, what stands there, x, y, cells, standing, whole
note:   ld a,(L_NBAR)
        cp 14
        ret nc
        ld e,a
        inc a
        ld (L_NBAR),a
        ld d,8
        mul d,e
        ld hl,L_BARS
        add hl,de
        push hl
        ld a,(j_x+1)
        ld e,a
        ld d,32
        mul d,e
        ld a,(j_x)
        add de,a
        ld hl,SITE_MAP_CELLS+33 ; the window's first cell: row 1, column 1
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(de)
        ld (hl),a
        inc l
        ld de,(j_x)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(j_len)
        ld (hl),a
        inc l
        ld a,(j_flag)
        rlca
        and 1
        ld (hl),a
        inc l
        ld (hl),0
        ret

; ==== the pages outside the stages ===========================================================================================
; page E: from the card into PAGES and EXTRA, then on show. If it is not there Layer 2 goes off
outside: ld a,e
        ld (j_page),a
        ld a,(L_PAGE)
        or a
        jr z,.first
        cp P_OPEN+1
        jr z,.next              ; the opening picture is not
        call dark               ; the page before is in the same memory
        call still
        jr .next
.first: nextreg 0x43,0x04       ; the border has its own colour: it is kept
        nextreg 0x40,BORDER
        ld hl,j_edge
        ld a,0x41
        call nxb_nrd
        ld (hl),a
        inc hl
        ld a,0x44
        call nxb_nrd
        and 1
        ld (hl),a
.next:
        ld a,(j_page)
        ld c,a
        ld b,0
        ld hl,4
        call nxb_find
        jr c,.none
        ld de,G_DATA+7
        call nxb_load
        jr c,.none
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+G_LENS     ; not-address: the page at slot 5
        ld de,j_lens
        ld bc,14
        ldir
        ld hl,G_DATA
        ld ix,j_lens
        ld b,7
        call lengths
        jr c,.bad
        ld hl,G_DATA
        ld ix,j_lens
        ld bc,7*256+PAGES
        ld a,(j_page)
        cp P_OPEN
        jr nz,.to
        ld bc,6*256+OPEN        ; it has no parts
.to:    ld a,c
        call unpack
        jr nc,.there
        jr .none
.bad:   call nxb_fail
.none:  jp back
.there: ld a,(j_page)
        or a
        call z,title
        ld a,(j_page)
        cp 5
        call z,ending
.beam:  ld a,0x1F
        call nxb_nrd
        cp 192                  ; not-address: below the picture: picture and colours change unseen
        jr nz,.beam
        call regs
        ld a,(j_page)
        cp P_OPEN
        ld a,PAGES/2
        jr nz,.on
        ld a,OPEN/2
.on:    nextreg 0x12,a
        nextreg 0x55,NXB_BUF
        nextreg 0x43,0x54       ; Layer 2's second palette, which is on show
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: the page at slot 5
        ld b,0
        call pairs
        nextreg 0x43,0x04       ; the ULA's colours
        nextreg 0x40,BORDER
        nextreg 0x44,0
        nextreg 0x44,0
        nextreg 0x43,PAL_BARE
        ld a,(j_page)
        inc a
        ld (L_PAGE),a
        ld ix,j_ride
        xor a
        ld (ix+0),a
        ld (ix+1),a
        ld (L_SAID),a
        ld a,2
; Layer 2 on (2) or off (0)
layer:  ld bc,0x123B            ; not-address: its port
        out (c),a
        ret

; black: everything Layer 2 shows
dark:   nextreg 0x43,0x54
        nextreg 0x40,0
        ld b,0
.k:     nextreg 0x44,0
        nextreg 0x44,0
        djnz .k
        nextreg 0x43,PAL_BARE
        ret
; the Copper off, no band moved
still:  nextreg 0x62,0
        nextreg 0x61,0
        nextreg 0x16,0
        ret
; frame and panel again, Layer 2 off, the border's own colour
back:   xor a
        ld (L_PAGE),a
        call layer
        call still
        nextreg 0x12,LSHOW/2
        call bare_colours
        nextreg 0x43,0x04
        nextreg 0x40,BORDER
        ld hl,j_edge
        ld b,1
        call pairs
        nextreg 0x43,PAL_BARE
        ret

; the title's fixed lines in its second letters, on the plate the painting has for them; the bubble's lines are kept
title:  ld hl,SITE_LOCAL_TITLE_LINE1
        ld de,0x8000+10*256+6*8         ; not-address: line 138, column 48
        call .gold
        ld hl,SITE_LOCAL_TITLE_LINE2
        ld de,0x8000+18*256+12*8        ; not-address: line 146, column 96
        call .gold
        ld a,PAGES+1
        jr keep
.gold:  ld a,PAGES+4
        ld c,G_TWO
; a line that is printed once: its ground is the picture itself
once:   nextreg 0x54,a
        nextreg 0x56,a
        nextreg 0x55,EXTRA
        jp line
; the lines of page A are kept
keep:   nextreg 0x54,a
        nextreg 0x55,ECLEAN
        ld hl,0x8000            ; not-address: the page at slot 4
        ld de,0xA000            ; not-address: the page at slot 5
        ld bc,0x2000            ; not-address: a page
        ldir
        ret

; the bubble: L_PTR: three lines of 19 bytes, in the game's page at slot 6
say:    ld hl,(L_PTR)
        ld de,L_SAVE
        ld bc,3*19
        ldir
        ld hl,L_SAVE
        ld de,0x8000+12*8               ; not-address: line 32, column 96
        ld a,PAGES+1
        ld b,3
        ld c,19
; B lines of C bytes from HL, one below the other, to DE in page A, on the ground that is kept
several: nextreg 0x54,a
        nextreg 0x55,EXTRA
        nextreg 0x56,ECLEAN
.l:     push bc
        push de
        push hl
        ld c,G_LETTER
        call line
        pop hl
        pop de
        pop bc
        ld a,c
        add hl,a
        ld a,d
        add a,8
        ld d,a
        djnz .l
        ret
; the ending's two lines of 29 bytes
tell:   ld hl,(L_PTR)
        ld de,0x8000+16*256+2*8         ; not-address: line 112, column 16
        ld a,PAGES+3
        ld b,2
        ld c,29
        jr several

; the mouth: E = 0, 48 or 96: 24 x 16 at line 56, column 40, on two pages
mouth:  ld d,8
        mul d,e
        ld hl,0xA000+X_MOUTH            ; not-address: the page at slot 5
        add hl,de
        nextreg 0x55,EXTRA
        nextreg 0x54,PAGES+1
        ld de,0x8000+24*256+5*8         ; not-address: the page at slot 4
        call .half
        nextreg 0x54,PAGES+2
        ld de,0x8000+5*8                ; not-address: a glyph's place at slot 4
.half:  ld a,8
.l:     ld bc,24
        ldir
        add de,256-24
        dec a
        jr nz,.l
        ret

; the bonus page's two lines: the first is in the game's page at slot 6
bonus:  ld hl,SITE_LOCAL_BONUS_TIME
        ld de,L_SAVE
        ld bc,20
        ldir
        ld hl,L_SAVE
        ld de,0x8000+8*256+7*8          ; not-address: line 136, column 56
        call .put
        ld hl,SITE_LOCAL_BONUS_NEXT
        ld de,0x8000+24*256+4*8         ; not-address: line 152, column 32
.put:   ld a,PAGES+4
        ld c,G_LETTER
        jp once

; column E of every cell black: the title is wiped
column: ld d,0x80                       ; not-address: the page at slot 4
        ld a,PAGES
.p:     nextreg 0x54,a
        push af
        ld l,e
.x:     ld h,d
        ld b,32
.y:     ld (hl),254                     ; not-address: Layer 2's black
        inc h
        djnz .y
        ld a,l
        add a,8
        ld l,a
        jr nc,.x
        pop af
        inc a
        cp PAGES+6
        jr nz,.p
        ret

; the ending: the car's colours and patterns, the clip window, the Copper: each band of the picture has a place of its own
ending: ld a,PAGES+3
        call keep
        nextreg 0x55,EXTRA
        nextreg 0x43,0x24               ; the sprites' first palette
        nextreg 0x40,16*CARPAL
        ld hl,0xA000+X_CAR              ; not-address: the page at slot 5
        ld b,16
        call pairs
        ld bc,0x303B                    ; not-address: the sprites' slot port
        ld a,CARPAT/2
        out (c),a
        ld hl,0xA000+X_PATS             ; not-address: the page at slot 5
        ld bc,0x005B                    ; not-address: 256 bytes, the pattern port
        ld a,6
.t:     otir
        dec a
        jr nz,.t
        nextreg 0x1C,0x02
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        ld hl,list
        ld b,list_end-list
.c:     ld a,(hl)
        inc hl
        nextreg 0x60,a
        djnz .c
        nextreg 0x62,0xC0               ; from the top of every frame
        ret
; WAIT for the right border of a line, MOVE to Layer 2's X offset. The clouds' value is for the next frame
        MACRO BAND line
        db 0x80+34*2,line,0x16,0
        ENDM
list:   BAND 55
        BAND 71
        BAND 95
        BAND 200
        db 0xFF,0xFF
list_end:
; a pass of the ending: the clouds go a column every second pass, the hills one, the ground two; the car has two pictures
ride:   ld hl,j_ride
        inc (hl)
        ld a,(hl)
        inc hl
        rrca
        jr nc,.c
        inc (hl)
.c:     ld a,(hl)
        nextreg 0x61,C_CLOUD
        nextreg 0x60,a
        dec hl
        ld a,(hl)
        nextreg 0x61,C_HILL
        nextreg 0x60,a
        add a,a
        nextreg 0x61,C_GROUND
        nextreg 0x60,a
        ld c,CARPAT
        and 4
        jr z,.first
        ld c,CARPAT+6
.first: ld e,CARY
        xor a
        ld h,a                          ; the sprite
.r:     ld d,CARX
        ld b,3
.s:     ld a,h
        nextreg 0x34,a
        inc h
        ld a,d
        nextreg 0x35,a
        add a,16
        ld d,a
        ld a,e
        nextreg 0x36,a
        nextreg 0x37,16*CARPAL
        ld a,c
        srl a
        or 0xC0                         ; visible, with a fifth byte
        nextreg 0x38,a
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80                         ; 16 colours; the pattern's lowest bit
        nextreg 0x39,a
        inc c
        djnz .s
        ld a,e
        add a,16
        ld e,a
        ld a,h
        cp 6
        jr nz,.r
        ret

; ==== the start ==============================================================================================================
figures: ld a,(L_PAGE)
        or a
        call z,regs             ; (else the opening picture is on show)
        call panel
        nextreg 0x43,PAL_BARE
        ld hl,3
        ld bc,0
        call nxb_find
        ret c
        ld de,F_DATA+2
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+F_LENS     ; not-address: the page at slot 5
        ld de,j_lens
        ld bc,4
        ldir
        ld hl,F_DATA
        ld ix,j_lens
        ld b,2
        call lengths
        jp c,nxb_fail
        nextreg 0x43,0x24       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: the page at slot 5
        ld b,0
        call pairs
        ld de,j_moods
        ld bc,96
        ldir
        ld de,PICS
        ld bc,TABLES
        ldir
        ld a,1
        ld (j_figs),a
        ld hl,F_DATA
        ld ix,j_lens
        ld a,PATPAGE
        ld b,2
        jp unpack

; frame and panel: Layer 2's six pages, the panel again as the ground of what changes, glyphs and tiles; their colours into both
; palettes, in the second everything of the window is black
panel:  ld hl,1
        ld bc,0
        call nxb_find
        ret c
        ld de,P_DATA+9
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000            ; not-address: the page at slot 5
        ld de,j_pan
        ld bc,P_LENS
        ldir
        ld de,j_lens
        ld bc,18
        ldir
        ld hl,P_DATA
        ld ix,j_lens
        ld b,9
        push ix
        call lengths
        pop ix
        jp c,nxb_fail
        ld hl,P_DATA
        ld a,LSHOW
        ld b,6
        call unpack
        ret c
        ld hl,(j_at)
        ld a,LFONT
        ld b,3
        call unpack
        ret c
        nextreg 0x54,LPANEL
        nextreg 0x55,LGROUND
        ld hl,0x8000            ; not-address: the page at slot 4
        ld de,0xA000            ; not-address: the page at slot 5
        ld bc,0x2000            ; not-address: a page
        ldir
        nextreg 0x43,PAL_BARE
        nextreg 0x40,211
        call panel_colours
        ld a,(L_PAGE)
        or a
        call z,bare_colours     ; (else they come with the first stage: back)
        ld a,1
        ld (L_PAN),a
        ret
bare_colours: call dark
        nextreg 0x43,0x54       ; into the second
        nextreg 0x40,211
        call panel_colours
        nextreg 0x40,CLEAR
        nextreg 0x44,0
        nextreg 0x44,0
        ret
panel_colours: ld hl,j_pan
        ld b,P_N
        call pairs
        nextreg 0x44,0          ; 254: black
        nextreg 0x44,0
        nextreg 0x44,KEYCOL
        nextreg 0x44,1
        ret

        INCLUDE "lib/dzx0.inc"
j_set:  ds S_SIZE
j_pan:  ds P_LENS
page_end:
        ASSERT page_end <= 0xFF80       ; not-address: the reader's stack
        ORG 0xFFFD                      ; not-address: the hooks' way in
        jp nxb_run
        SAVEBIN "pang_pack.bin",page,page_end-page
        SAVEBIN "pang_way.bin",0xFFFD,3         ; not-address: the way in, the page's last bytes

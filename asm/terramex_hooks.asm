; Terramex (Grandslam 1987, 128K) - the plotters' figures (explorer, creatures) and items as hardware sprites over the
; game's own screen. Engine nexclash/terramex.py, facts games/terramex.md, sites docs/sites/terramex.json (every game
; address below is a SITE_* name).
;
; The game ORs each figure (3 x 24 bytes, a mask over the row above, the row and the row below) into a back buffer
; with the plotter 0x9C7E, the items into buffer and screen with 0x9DF8, then copies the dirty boxes to the screen. The
; build turns the plotters' stores into loads (same length and time; card patch.scratch-redirect) and adds three hooks:
;   e_commit (after the copier, the frame's scenery complete on the screen): every figure slot and item slot becomes
;            four 16 x 16 4-bit sprites (26 x 26 used): pixel 1 = the figure's body in its type's one fixed colour,
;            2 = the outline (1 pixel, up / down / left / right neighbours of the body only, one fixed colour),
;            0 = transparent; draw order kept (later on top). No attribute cell is written: the scenery keeps its own.
;   e_draw, e_cell (the room drawer 0x99A4, before the first tile and after each) and e_clear (the menu's clear 0x93AF): the
;            last picture's figures stand until the game draws over them, row by row; then every figure sprite is off
;            and the next commit shows them again. (Clean scenery: e_build in place of the first two.)
; Colours (owner, hardware test 2026-12-22): never read from the screen. The explorer (figure slot 0) PLAYER_COL, dark
; white; every other figure and item graphic its own fixed palette offset from the tables FCOL / ICOL (state page,
; filled by the engine: nexclash/terramex.py FIG_COL / ITEM_COL); the outline OUTLINE (setup). Change them there.
; Paint (docs/COLOURS.md): a graphic a paint file colours has its ready 26 x 26 image in the paint pages (table PPAGE);
; the build routine sends that image (mirrored here when the figure is) in place of the one it makes from the graphic.
; Pattern cache (card optimise.pattern-cache): an image is fixed by (graphic, mirror, figure or item): the graphics
; never changed over the recording. 32 entries of 4 patterns; a miss builds into the entry unused longest, never one
; the last commit or this one shows.
; The interrupt routine writes 7FFD (music in bank 6), which on the Next puts the ROM back in slots 0 and 1, so the
; hooks' state page sits at slot 5 (0xA000-0xBFFF: never touched by the interrupt routine or the music, measured) and
; interrupts stay as the game has them. Code: alt ROM image 1 (slot 1, kept by a 7FFD write). Hooks run at 28 MHz,
; give the caller's speed back and hand R back as the original leaves it (the game reads R at 0x91FB and 0x93A6).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 5 inside a hook
GAME_PG   EQU 5                                 ; not-address: the game's own page at slot 5 (bank 2, upper half)
ST        EQU 0xA000                            ; not-address: slot 5, where the state page is while a hook runs
HLIB_V_R  EQU ST + 0x00                         ; not-address: state: R at entry, R to set, A saved
V_CUR     EQU ST + 0x04                         ; not-address: state: commit counter (cache stamps)
V_OLD     EQU ST + 0x05                         ; not-address: state: sprites shown by the last commit
V_NEW     EQU ST + 0x06                         ; not-address: state: sprites made by this commit so far
V_BAD     EQU ST + 0x07                         ; not-address: state: figures dropped (the verifier fails on it)
V_E       EQU ST + 0x08                         ; not-address: state: this image's cache entry (0-31)
V_G       EQU ST + 0x09                         ; not-address: state: key: graphic number
V_F       EQU ST + 0x0A                         ; not-address: state: key: bit 7 mirrored, bit 0 item
V_COL     EQU ST + 0x0B                         ; not-address: state: palette offset (high nibble)
V_X       EQU ST + 0x0C                         ; not-address: state: x pixel, then y line at V_X + 1
V_FORCE   EQU ST + 0x0F                         ; not-address: state: misses that took an entry on show
V_PL      EQU ST + 0x10                         ; not-address: state: 1 while figure slot 0 (the explorer) is placed
KEYS      EQU ST + 0x100                        ; not-address: state: 32 keys of 2 bytes (graphic, flags)
STAMP     EQU ST + 0x140                        ; not-address: state: V_CUR at each entry's last use
NIB       EQU ST + 0x200                        ; not-address: state: 256 x 2 bytes: (body nibble, outline nibble) -> 4 pixels
FCOL      EQU ST + 0x400                        ; not-address: state: figure graphic -> palette offset (high nibble)
ICOL      EQU ST + 0x500                        ; not-address: state: item graphic -> palette offset (high nibble)
WG        EQU ST + 0x600                        ; not-address: state: columns -1..4 of 64 bytes: body rows 0-31, outline rows 0-31
GI        EQU WG + 64                           ; not-address: state: column 0's body (the image 1 pixel right and down)
WS        EQU WG + 384                          ; not-address: state: the 24 x 24 image, screen column c row r at WS + 24 c + r
H1        EQU ST + 0x800                        ; not-address: state: byte -> its left and right neighbours inside the byte
V1        EQU ST + 0x900                        ; not-address: state: byte -> the pixels it adds to the rows above and below
PPAGE     EQU ST + 0xA00                        ; not-address: state: graphic -> its painted image's page, 0 = not painted;
                                                ; +0x100 / +0x200 its address (low, high); +0x300 the same for items
CPAGE     EQU ST + 0x1000                       ; not-address: state: the same for the five characters' graphics 0-63, 0x100 each:
                                                ; 64 pages, 64 address lows, 64 address highs
CSIG      EQU ST + 0x20                         ; not-address: state: byte CSIG_AT of each character's graphics (all differ)
CSIG_AT   EQU 4                                 ; not-address: its offset in the graphics
NCHAR     EQU 64                                ; not-address: graphics 0-63 are the picked character's
PIMG_W    EQU 13                                ; not-address: a painted image: 26 rows of 13 bytes (26 x 26 pixels, 4-bit)
PLAYER_COL EQU 0x70                             ; not-address: the explorer's body: palette offset 7, dark white (owner)
NENT      EQU 32                                ; not-address: cache entries
MAXSPR    EQU 64                                ; not-address: sprites 0-63 (8 images of 4)
EMPTY     EQU 127                               ; not-address: the figure slots' empty graphic (all zero bytes)
DELTA     EQU 118                                 ; not-address: R correction of e_commit (verifier: hooklib.r_check)
        IFDEF CLEAN_SCENERY
DELTA_L   EQU 100                                 ; not-address: R correction of e_clear
        ELSE
DELTA_L   EQU 106                                 ; not-address: the same, without the Layer 2 clip
DELTA_H   EQU 66                                  ; not-address: R correction of a room drawn (e_draw, 512 x e_cell)
        ENDIF

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- after the copier: the frame's figures and items become sprites ---------------------------------------------------
e_commit:
        nextreg 0x55,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        ld hl,V_CUR
        inc (hl)
        xor a
        ld (V_NEW),a
        ld ix,SITE_FIGURE_TABLE
        ld a,1
        ld (V_PL),a                             ; slot 0 first: the explorer
        ld b,5
.f:     push bc
        ld a,(ix+2)
        cp EMPTY
        jr z,.fn
        ld (V_G),a
        ld a,(ix+3)
        and 0x80
        ld (V_F),a
        ld l,(ix+0)
        ld h,(ix+1)
        call place
.fn:    xor a
        ld (V_PL),a
        ld de,4
        add ix,de
        pop bc
        djnz .f
        ld ix,SITE_LOCAL_ITEM_SLOT0
        call item
        ld ix,SITE_LOCAL_ITEM_SLOT1
        call item
        ld ix,SITE_LOCAL_ITEM_SLOT2
        call item
        ld a,(V_NEW)                            ; the last commit's sprites not reused: off
        ld c,a
        ld a,(V_OLD)
        sub c
        jr c,.hd2
        jr z,.hd2
        ld b,a
        ld a,c
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .hd
.hd2:   ld a,c
        ld (V_OLD),a
        HLIB_SPEED_OUT_SP
        ld a,DELTA
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        ld hl,SITE_FIGURE_TABLE + 0x40    ; the displaced LD HL,new boxes
        jp SITE_LOCAL_COMMIT_BODY

; IX = item slot: x on a cell column, y, graphic (254, 255: none)
item:   ld a,(ix+2)
        cp 254
        ret nc
        ld (V_G),a
        ld a,1
        ld (V_F),a
        ld a,(ix+0)
        and 0xF8
        ld l,a
        ld h,(ix+1)
        ; fall into place

; L = x, H = y, V_G / V_F = the key: four sprites from V_NEW on. IX kept.
place:  ld (V_X),hl
        ld a,(V_NEW)
        cp MAXSPR - 3
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    call lookup
        call nc,build
        ld a,(V_PL)                             ; colour: fixed, never read from the screen
        or a
        ld a,PLAYER_COL
        jr nz,.cs
        ld a,(V_F)
        and 1
        ld h,high FCOL
        jr z,.ct
        ld h,high ICOL
.ct:    ld a,(V_G)
        ld l,a
        ld a,(hl)
.cs:    ld (V_COL),a
        ld c,0                                  ; quarter q: column q and 1, row q >> 1
.q:     ld a,(V_NEW)
        nextreg 0x34,a
        ld a,c
        and 1
        rrca
        rrca
        rrca
        rrca                                    ; 16 * (q and 1)
        add a,31                                ; the image sits 1 pixel right and down in its box
        ld l,a
        ld h,0
        ld a,(V_X)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a                                  ; HL = X = 31 + x + 16 * column
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld b,a                                  ; X8
        ld a,c
        and 2
        add a,a
        add a,a
        add a,a                                 ; 16 * row
        add a,31
        ld hl,V_X + 1
        add a,(hl)                              ; Y = 31 + y + 16 * row (y at most 104)
        nextreg 0x36,a
        ld a,(V_COL)
        or b
        nextreg 0x37,a
        ld a,(V_E)
        add a,a
        ld b,a
        ld a,c
        srl a
        add a,b                                 ; pattern 4 e + q: N5-N0 = 2 e + (q >> 1)
        or 0xC0                                 ; visible, attribute 4 follows
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca                                    ; N6 = q and 1
        or 0x80                                 ; 4-bit pattern
        nextreg 0x39,a
        ld hl,V_NEW
        inc (hl)
        inc c
        ld a,c
        cp 4
        jr nz,.q
        ret

; V_G / V_F -> V_E = the image's entry, carry set when it already holds the image (a hit). A miss takes the entry with
; the oldest stamp of age 2 or more (never shown by the last commit or this one) and writes the key. Stamp = V_CUR.
lookup: ld hl,KEYS
        ld a,(V_G)
        ld d,a
        ld a,(V_F)
        ld e,a
        ld b,NENT
.l:     ld a,(hl)
        cp d
        jr nz,.n
        inc l
        ld a,(hl)
        dec l
        cp e
        jr z,.hit
.n:     inc l
        inc l
        djnz .l
        ld hl,STAMP
        ld bc,NENT << 8                         ; B = entries, C = the best age
        ld de,0                                 ; D = the best entry, E = this entry
.a:     ld a,(V_CUR)
        sub (hl)
        cp c
        jr c,.a2
        jr z,.a2
        ld c,a
        ld d,e
.a2:    inc l
        inc e
        djnz .a
        ld a,c
        cp 2
        jr nc,.fr
        ld hl,V_FORCE
        inc (hl)
.fr:    ld a,d
        ld (V_E),a
        add a,a
        add a,low KEYS
        ld l,a
        ld h,high KEYS
        ld a,(V_G)
        ld (hl),a
        inc l
        ld a,(V_F)
        ld (hl),a
        call stamp
        or a                                    ; carry clear: a miss
        ret
.hit:   ld a,l
        sub low KEYS
        srl a
        ld (V_E),a
        call stamp
        scf
        ret

stamp:  ld a,(V_E)
        add a,low STAMP
        ld l,a
        ld h,high STAMP
        ld a,(V_CUR)
        ld (hl),a
        ret

; A = a graphic byte -> A as the plotter sees it (mirrored through the game's table when V_F bit 7). HL kept.
mir:    push hl
        ld hl,V_F
        bit 7,(hl)
        jr z,.n
        ld h,high SITE_LOCAL_MIRROR_TABLE
        ld l,a
        ld a,(hl)
.n:     pop hl
        ret

; The image of V_G / V_F into entry V_E: the plotter's graphic bytes, mirrored in screen column order when V_F bit 7, put
; 1 pixel right and down into a 32 x 32 body image (columns 0-3 of 64 bytes, rows 0-31); the outline = every pixel not in
; the body whose left, right, upper or lower neighbour is (H1 / V1 tables: never a diagonal, 1 pixel); then 4 patterns:
; (columns 0-1, rows 0-15), (columns 2-3, rows 0-15), (columns 0-1, rows 16-31), (columns 2-3, rows 16-31). IX kept.
build:  push ix
        ld a,(V_F)
        and 1
        ld h,high PPAGE + 3
        jr nz,.pp
        ld h,high PPAGE
        ld a,(V_G)
        cp NCHAR
        jr nc,.pp
        ld hl,CSIG                              ; graphics 0-63: the character the player picked, told by one byte of his
        ld a,(SITE_GFX_TABLE + CSIG_AT)
        ld b,5
.cs:    cp (hl)
        jr z,.cf
        inc l
        djnz .cs
        jr .np
.cf:    ld a,l
        sub low CSIG
        add a,high CPAGE
        ld h,a
        ld a,(V_G)
        ld l,a
        ld a,(hl)
        or a
        jr z,.np
        ld b,a
        ld a,l
        add a,64
        ld l,a
        ld e,(hl)
        add a,64
        ld l,a
        ld d,(hl)
        jp painted.at
.pp:    ld a,(V_G)
        ld l,a
        ld a,(hl)
        or a
        jp nz,painted
.np:    ld a,(V_G)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; 72 * graphic
        ld a,(V_F)
        and 1
        ld de,SITE_GFX_TABLE
        jr z,.g
        ld de,SITE_LOCAL_ITEM_GRAPHICS
.g:     add hl,de
        ld ix,WS
        ld a,(V_F)
        rla
        jr nc,.c0
        ld ix,WS + 48                           ; mirrored: graphic column 0 is screen column 2
.c0:    ld b,3
.col:   push bc
        ld b,24
.row:   ld a,(hl)
        call mir
        ld (ix+0),a
        inc hl
        inc ix
        djnz .row
        ld a,(V_F)
        rla
        jr nc,.nx
        ld de,-48
        add ix,de
.nx:    pop bc
        djnz .col
        ld hl,GI                                ; columns 0-3 cleared (columns -1 and 4 stay zero)
        ld de,GI + 1
        ld bc,255
        ld (hl),0
        ldir
        ld hl,WS
        ld ix,GI + 1                            ; row 1 of column 0
        ld c,3
.sc:    ld b,24
.sr:    ld a,(hl)
        srl a                                   ; 1 pixel right: bit 0 goes to bit 7 of the next column
        jr nc,.sn
        set 7,(ix+64)
.sn:    or (ix+0)
        ld (ix+0),a
        inc hl
        inc ix
        djnz .sr
        ld de,64 - 24
        add ix,de
        dec c
        jr nz,.sc
        ld ix,GI
        ld c,4
.oc:    ld b,27                                 ; rows 0-26: the body is rows 1-24
.or:    ld e,(ix+0)
        ld h,high H1
        ld l,e
        ld d,(hl)                               ; left and right inside the byte
        ld h,high V1
        ld l,(ix-1)
        ld a,(hl)                               ; the row above
        ld l,(ix+1)
        or (hl)                                 ; the row below
        or d
        ld d,a
        ld a,(ix-64)                            ; the column to the left: its bit 0 is our bit 7's left neighbour
        rrca
        and 0x80
        or d
        ld d,a
        ld a,(ix+64)                            ; the column to the right: its bit 7
        rlca
        and 1
        or d
        ld d,a
        ld a,e
        cpl
        and d                                   ; never on the body
        ld (ix+32),a
        inc ix
        djnz .or
        ld de,64 - 27
        add ix,de
        dec c
        jr nz,.oc
        ld a,(V_E)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; pattern 4 e, from its first byte
        ld ix,GI
        call quart
        ld ix,GI + 128
        call quart
        ld ix,GI + 16
        call quart
        ld ix,GI + 144
        call quart
        pop ix
        ret

; IX = the body byte of the quarter's first column and row: 16 rows of 2 columns out (8 pattern bytes a row)
quart:  ld d,16
.l:     ld a,(ix+0)
        ld e,(ix+32)
        call put
        ld a,(ix+64)
        ld e,(ix+96)
        call put
        inc ix
        dec d
        jr nz,.l
        ret

; The painted image of V_G / V_F: A = its page, HL -> that byte of PPAGE (at .at: B, DE). Rows 0-25, bytes 0-12, sent as the 4 patterns
; build makes (bytes 0-7 / 8-12, rows 0-15 / 16-25, the rest 0); mirrored: bytes 12..5 / 4..0 with their nibbles swapped.
painted:
        ld b,a
        inc h
        ld e,(hl)
        inc h
        ld d,(hl)
.at:    push bc                                 ; B = the page, DE = the image
        ld a,(V_E)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_F)
        and 0x80
        ld ixh,a                                ; 0x80 = mirrored
        pop bc
        ld a,b
        nextreg 0x55,a                          ; the paint page over the state page: no state access until STATE is back
        ld c,0x5B
        ld hl,0
        call phalf                              ; rows 0-15
        ld hl,16 * PIMG_W
        call phalf                              ; rows 16-25 and 6 clear ones
        nextreg 0x55,STATE
        pop ix
        ret

; DE = the image, HL = the first row's offset (0: 16 rows, else 10 rows + 6 clear): the left pattern, then the right. DE kept.
phalf:  add hl,de
        push hl
        ld a,ixh
        or a
        jr z,.l
        add hl,12
.l:     ld ixl,8
        call pquart
        pop hl
        ld a,ixh
        or a
        ld a,8
        jr z,.r
        ld a,4
.r:     add hl,a
        ld ixl,5
        ; falls into pquart
; HL = the first byte, IXL = bytes a row (8, or 5 and 3 clear), IXH = mirrored. The rows end at the image's end (row 26).
pquart: ld b,16
.row:   push bc
        push hl                                 ; past the last row: clear
        or a
        sbc hl,de
        ld a,h
        cp high (26 * PIMG_W)
        jr c,.in
        ld a,l
        cp low (26 * PIMG_W)
        jr c,.in
        pop hl
        ld b,8
        call pzero
        jr .nx
.in:    pop hl
        ld b,ixl
        ld a,ixh
        or a
        jr nz,.m
.a:     ld a,(hl)
        out (c),a
        inc hl
        djnz .a
        ld a,PIMG_W
        sub ixl
        jr .e
.m:     ld a,(hl)
        swapnib
        out (c),a
        dec hl
        djnz .m
        ld a,PIMG_W
        add a,ixl
.e:     add hl,a
        ld a,8
        sub ixl
        ld b,a
        call nz,pzero
.nx:    pop bc
        djnz .row
        ret

; B = that many clear pattern bytes out
pzero:  xor a
.z:     out (c),a
        djnz .z
        ret

; A = body byte, E = outline byte -> 4 pattern bytes out (NIB: 2 bytes per (body nibble, outline nibble)). D, E kept.
put:    push de
        ld d,a
        and 0xF0
        ld l,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        or l
        call nib
        ld a,d
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        ld l,a
        ld a,e
        and 15
        or l
        call nib
        pop de
        ret

nib:    ld l,a
        ld h,NIB >> 9
        add hl,hl                               ; NIB + 2 * index
        ld bc,0x025B
        otir
        ret

; ---- the picture goes: the figures (and the option's Layer 2) go with it, as far as the game has drawn over it ----------
; Sprites and Layer 2 from line A on (the lines above are cut off). F kept.
        MACRO FROM_LINE_A
        IFDEF CLEAN_SCENERY
        nextreg 0x1C,3                          ; both clip indexes reset
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,a
        ELSE
        nextreg 0x1C,2
        ENDIF
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        ENDM

        IFNDEF CLEAN_SCENERY                    ; the option's build shows a new room in one frame: e_build
; A room is about to be drawn, tile by tile, from the top left (0x99A4): until a row is reached the last room stands, its
; figures too. AF is free here.
e_draw: ld a,8
        FROM_LINE_A                             ; row 0 is drawn now
        ld hl,0                                 ; the displaced LD HL / LD DE
        ld de,SITE_LOCAL_ROOM_MAP
        jp SITE_LOCAL_ROOM_CELL_LOOP

; A tile is drawn, HL = the next one (0-512). The displaced BIT 1,H / JR Z (RET after the last).
e_cell: ld a,l
        and 31
        jp nz,SITE_LOCAL_ROOM_CELL_LOOP
        bit 1,h
        jr nz,.last
        ld a,l                                  ; the next row, k = HL / 32: lines 0 .. 8 k + 7 off
        rrca
        rrca
        bit 0,h
        jr z,.t
        add a,64
.t:     add a,8
        FROM_LINE_A
        jp SITE_LOCAL_ROOM_CELL_LOOP
.last:  nextreg 0x55,STATE
        HLIB_R_IN
        push bc
        call hide_sprites
        ld a,DELTA_H
        call hlib_r_set
        pop bc
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        xor a                                   ; A and F as the original's loop ends
        bit 1,h
        ret
        ENDIF

; Play is left (game over, quit): the picture stands until the menu clears the screen (0x93AF), 2048 bytes a third. The
; figures of a third go when its clearing starts.
e_clear:
        push af
        ld a,64
        FROM_LINE_A
        pop af
        ld hl,HW_SCREEN                         ; the displaced clear, in two parts
        ld de,HW_SCREEN + 1
        ld bc,0x07FF
        ld (hl),l
        ldir
        nextreg 0x55,STATE
        HLIB_R_IN
        push af
        push hl
        call hide_sprites
        ld hl,KEYS + 1                          ; the images forgotten: the next game may have another character, whose
        ld b,NENT                               ; graphics take the numbers of this one's
.k:     ld (hl),0xFF
        inc l
        inc l
        djnz .k
        ld a,DELTA_L
        call hlib_r_set
        pop hl
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        ld bc,0x1300
        ldir
        jp SITE_LOCAL_MENU_CLEARED

; Every figure sprite (0 .. MAXSPR - 1) off, V_OLD = 0, Layer 2 off, the whole play area open again. AF, BC lost.
hide_sprites:
        HLIB_SPEED_IN_SP
        ld b,MAXSPR
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        xor a
        ld (V_OLD),a
        IFDEF CLEAN_SCENERY
        nextreg 0x69,a                          ; Layer 2 off
        ENDIF
        FROM_LINE_A
        nextreg 0x19,127
        IFDEF CLEAN_SCENERY
        nextreg 0x18,127
        ENDIF
        HLIB_SPEED_OUT_SP
        ret

        IFDEF CLEAN_SCENERY
; ---- option "Clean scenery" (asm/lib/clean_scenery.asm; its page at slot 5, Layer 2 written through slot 3; the
; interrupt routine and the music use neither) ---------------------------------------------------------------------------
        MACRO CS_IN
        nextreg 0x55,CS_PAGE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ENDM
        MACRO CS_OUT delta
        HLIB_SPEED_OUT_SP
        ld a,delta
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        ENDM

; the room build (0x990E CALL 0x99A4; the map 0xF800 is ready, the build takes no register): the new room in one frame.
; Its clean colours are drawn into the Layer 2 buffer not on show. When the beam has shown row 0 of the last room the game's
; own build runs at 28 MHz. It takes 13 lines a row or more, the beam 8, so it stays behind the beam: this frame still shows
; the last room whole, its figures and clean colours too. With the beam below the play area the sprites go and the buffers
; change over (e_cell); the next frame shows the new room whole: its rows are drawn before the beam comes to them. Then the
; time saved is waited out at the caller's speed. The build's registers go back to the game.
e_build:
        nextreg 0x55,CS_PAGE
        HLIB_R_IN
        HLIB_SPEED_IN CS_ORG + 10
        call togo
        push hl
        ld hl,(CS_CUR)                          ; the buffers' lists change places, and their pages
        ld de,(CS_CUR2)
        ld (CS_CUR2),hl
        ld (CS_CUR),de
        ld a,(CS_PG)
        xor CS_L2 ^ CS_L2B
        ld (CS_PG),a
        ld a,(SITE_LOCAL_ROOM_NUMBER)
        call cs_room
        call togo
        pop de                                  ; DE, HL = the lines to the start, at the way in and now
        or a
        sbc hl,de
        jr c,.d
        jr z,.d
        ld hl,311                               ; the first chance was missed: a frame more
        add hl,de
        ex de,hl
.d:     ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; 9 turns of 26 T a line (228 T): 3 % more, for the way in and out
        ex de,hl
        ld hl,BUILD_WAIT
        or a
        sbc hl,de
        ld (CS_ORG + 12),hl
.b:     call togo
        ld a,h
        or l
        jr nz,.b
        nextreg 0x55,GAME_PG
        call SITE_LOCAL_ROOM_DRAW
        nextreg 0x55,CS_PAGE
        push af
        push bc
        HLIB_SPEED_OUT CS_ORG + 10
        ld bc,(CS_ORG + 12)                     ; 26 T a turn
.w:     dec bc
        ld a,b
        or c
        jr nz,.w
        ld a,DELTA_R
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        ret

; A tile of the new room is drawn, HL = the next one. The displaced BIT 1,H / JR Z (RET after the last). At row TURN_ROW the
; beam is below the play area: the figures go and the new clean colours come.
e_cell: bit 1,h
        ret nz
        ld a,l
        cp low (32 * TURN_ROW)
        jp nz,SITE_LOCAL_ROOM_CELL_LOOP
        bit 0,h
        jp z,SITE_LOCAL_ROOM_CELL_LOOP
        nextreg 0x55,STATE
        call hide_sprites
        nextreg 0x55,CS_PAGE
        ld a,(CS_PG)
        srl a
        nextreg 0x12,a                          ; the buffer's 16K bank
        nextreg 0x69,0x80
        nextreg 0x55,GAME_PG
        jp SITE_LOCAL_ROOM_CELL_LOOP

; HL = the lines until the build may start: 0 while the beam is at lines BEAM_LO .. BEAM_LO + BEAM_N - 1. A, F, BC, DE lost.
togo:   call beam
        ex de,hl
        ld hl,BEAM_LO
        or a
        sbc hl,de
        ret nc                                  ; the beam is in row 0 (or just there)
        ld hl,BEAM_LO + BEAM_N - 1
        or a
        sbc hl,de
        ld hl,0
        ret nc
        ld hl,311 + BEAM_LO                     ; the rest of the frame (311 lines), then row 0
        or a
        sbc hl,de
        ret

; HL = the line the beam is on (NextRegs 0x1E, 0x1F; 0 = the first of the play area). A, F, BC lost.
beam:   ld bc,HW_PORT_NEXT_REG_SELECT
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
        in l,(c)
        ret

; a tile changes in play (A = the tile, HL = its place in the map): both of the game's routines
e_tile1:
        push hl                                 ; the displaced PUSH HL / POP DE / LD (HL),A
        pop de
        ld (hl),a
        CS_IN
        call cs_cell
        CS_OUT DELTA_T
        jp SITE_LOCAL_TILE_BUFFER + 3
e_tile2:
        push hl
        pop de
        ld (hl),a
        CS_IN
        call cs_cell
        CS_OUT DELTA_T
        jp SITE_LOCAL_TILE_BOTH + 3

; the play area's colour cells are inverted
e_inv:  CS_IN
        call cs_invert
        CS_OUT DELTA_I
        ld hl,SITE_LOCAL_INVERT_CELLS           ; the displaced LD HL
        jp SITE_LOCAL_INVERT + 3
        ENDIF

rom_end:

        IFDEF CLEAN_SCENERY
CS_PAGE EQU 34                                  ; not-address: the option's 8K page (bank 17, its own bank)
CS_ORG  EQU ST                                  ; not-address: slot 5
CS_MMU  EQU 0x53                                ; not-address: NextReg of slot 3
CS_WIN  EQU 0x6000                              ; not-address: slot 3, where Layer 2 is written through
CS_BACK EQU 11                                  ; not-address: the game's own page at slot 3 (bank 5, upper half)
CS_L2   EQU 36                                  ; not-address: Layer 2's first page (banks 18-20, run-time only)
CS_L2B  EQU 42                                  ; not-address: the second buffer's first page (banks 21-23, run-time only)
CS_CUR2 EQU CS_ORG + 14                         ; not-address: the list of the room in the buffer not on show
CS_MAP  EQU SITE_LOCAL_ROOM_MAP
CS_ROOMS EQU ST + 0x200                         ; not-address: the page's tables (nexclash/cleanscenery.py pack)
BEAM_LO EQU 8                                   ; not-address: the first line after row 0
TURN_ROW EQU 11                                 ; not-address: 11 rows behind the beam: past line 128, before the next frame
BEAM_N  EQU 24                                  ; not-address: lines from it on in which the build may start
BUILD_WAIT EQU 13920                                ; not-address: turns of 26 T: the build's time at 3.5 MHz less what the hook took
DELTA_R EQU 122                                 ; not-address: R correction of e_build
DELTA_T EQU 118                                 ; not-address: R correction of e_tile1 / e_tile2
DELTA_I EQU 118                                 ; not-address: R correction of e_inv
        ORG CS_ORG + 0x10
        INCLUDE "lib/clean_scenery.asm"
        INCLUDE "lib/clean_scenery_setup.asm"
CS_PG   EQU cs_one.r + 6                        ; not-address: the operand of the ADD A,CS_L2 there: the page of the buffer drawn into
        ASSERT {b CS_PG - 1} == 0xC6 && {b CS_PG} == CS_L2
cs_end:
        ASSERT cs_end <= CS_ROOMS
        ENDIF

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
OUTLINE   EQU 0x00                              ; not-address: the outline colour (RRRGGGBB, black; owner: one fixed colour)
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     ld e,0
.n:     ld a,e
        cp 1
        jr z,.b
        cp 2
        ld a,OUTLINE                            ; index 2: the outline
        jr z,.w
        ld a,e
        or a
        jr z,.w                                 ; index 0: transparent
        push hl
        ld hl,paints - 3
        add hl,a
        ld a,(hl)                               ; indexes 3-15: the paint colours, the same in every row
        pop hl
        jr .w
.b:     ld a,(hl)                               ; index 1: the body, palette offset p
.w:     nextreg 0x41,a
        inc e
        ld a,e
        cp 16
        jr nz,.n
        inc hl
        dec d
        jr nz,.k
        nextreg 0x4B,0                          ; transparent index 0
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,0                          ; the play area: the buffer's 128 lines, full width
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01                       ; sprites on, over the ULA, sprite 127 on top
        IFDEF CLEAN_SCENERY
        CS_SETUP cs_pals, 10, 128                ; both buffers
        ENDIF
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours): the body colour of row p
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
; the paint colours of indexes 3-15: red, magenta, green, cyan, yellow, white, then bright blue to bright white
paints: DB 0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
        IFDEF CLEAN_SCENERY
; Layer 2's 16 colours, index 0 see-through (nexclash/cleanscenery.py palette), then the same with ink and paper inverted
cs_pals: DB 0xE3,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
        DB 0xE3,0xB4,0x16,0x14,0xA2,0xA0,0x02,0x00,0xFF,0xFC,0x1F,0x1C,0xE7,0xE0,0x03,0x00
        ENDIF
setup_end:

        SAVEBIN "terramex_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "terramex_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

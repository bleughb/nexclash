; Action Force II (48K): the five figure records as hardware sprites over a scenery-only screen.
;
; The game composes, per record, a 4 x 40-byte window of tiles in a buffer, overlays every record whose box meets the
; window (masked AND/OR, records 4..1, then the foreground pass over flagged cells, then record 0) and copies the
; windows to the screen. The two overlay stores become CP (HL) (sites table plotter.write), so the screen shows the
; scenery only. Hooks:
;   h_com  after the second window copy (local.commit): each active record as four 16x16 4-bit sprites, built from the
;          live image bytes; records 1-4 lose every cell the foreground pass would draw over them (the game's own
;          cell rule), record 0 is never cut; the outline (data 1) is the most common ink of the screen cells under the
;          box, the body (mask 0, data 0: the pixels the original clears) is solid in the paper of its own cell (the
;          owner's look of 2026-12-20, "Solid body"; the standing answer's see-through body is overridden for this game)
;   h_clr  the whole-screen clear, the cut-scene fill and the scene redraw: every sprite hidden
; Code and state: CODE_PAGE at slot 1 while a hook runs (veneers in the 48K ROM's free block, the same bytes in the
; code page). Hooks run at 28 MHz and give the caller's speed back; R is left as the original's instructions leave it
; (the game reads R).
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
NREC    EQU SITE_FIGURE_COUNT
LUT     EQU 0x3000              ; not-address: code page; four 256-byte tables, filled by the engine (nexclash side)
KEYLEN  EQU 22                  ; a build's key besides the image: v_ii, v_y7, v_pp (the colours and the cell grid)
FG_BIT  EQU 6                   ; the flag map's foreground bit (the foreground pass's BIT 6,(HL))
FG_LIMIT EQU 247                ; tile ids from here up are never drawn in front (the pass's CP 247)
FLAGS   EQU SITE_LOCAL_FLAG_MAP
HLIB_V_R EQU v_r
DELTA_COM EQU 116               ; R: original M1s minus the hook's (hooklib.r_delta), measured by the verify
DELTA_CLR EQU 114
DELTA_IN EQU 0                  ; (any constant: DELTA_OUT makes up for both)
DELTA_OUT EQU 108
; The account (v_debt, units of 512 T at 3.5 MHz): what the commit costs is owed, and paid back by running the game's tile
; compose of a record's OLD place (9,200 T a call) at 28 MHz, a call at a time, so an update takes the original's time
OWE_COM EQU 1                   ; a commit
OWE_REC EQU 6                   ; an active record
OWE_PAT EQU 10                  ; its patterns built
PAID    EQU 14                  ; a compose at 28 MHz
OWE_MAX EQU 60                  ; no more than this is carried on

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"

; ---------------------------------------------------------------- commit: the five records out as sprites
com:    HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        push ix
        ld ix,SITE_FIGURE_TABLE
        ld b,0
.rec:   push bc
        ld a,b
        ld (v_rec),a
        neg
        add a,NREC-1
        add a,a
        add a,a
        ld (v_slot),a           ; record r -> sprites 4(4-r)..+3: record 0 on top, as the overlay draws it last
        ld a,(ix+0)
        cp 0xFF
        jr z,.hide
        cp 29
        jr nc,.bad              ; a box past the right edge (never in the recording): counted, hidden
        call cells
        call cached
        ld a,OWE_REC
        jr z,.owe
        call pats
        ld a,OWE_REC+OWE_PAT
.owe:   ld hl,v_debt
        add a,(hl)
        ld (hl),a
        call attrs
        jr .next
.bad:   ld hl,v_bad
        inc (hl)
.hide:  call hide4
.next:  ld de,SITE_FIGURE_SIZE
        add ix,de
        pop bc
        inc b
        ld a,b
        cp NREC
        jr c,.rec
        ld hl,v_debt
        ld a,(hl)
        add a,OWE_COM
        jp m,.low               ; paid ahead
        cp OWE_MAX
        jr c,.low
        ld a,OWE_MAX
.low:   ld (hl),a
        ld a,DELTA_COM
        call hlib_r_set
        pop ix
        pop hl
        pop de
.neg_spd: HLIB_SPEED_OUT_SP
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- the compose of an old place: at 28 MHz while time is owed
pay:    call pay_in
        call SITE_LOCAL_COMPOSE ; (it reads and writes 0x5B00 up only: this page may stay)
        jp pay_out

pay_in: HLIB_R_IN
        push af
        push bc
        ld a,(v_debt)
        sub PAID/2
.neg_pay: jp m,.no              ; less than half a call owed: at the game's own speed
        sub PAID-PAID/2
        ld (v_debt),a
        HLIB_SPEED_IN_ABC v_spd
        ld a,1
        ld (v_fast),a
.no:    ld a,DELTA_IN
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        ret

pay_out: HLIB_R_IN
        push af
        ld a,DELTA_OUT
        call hlib_r_set
        ld a,(v_fast)
        or a
        jr z,.no
        xor a
        ld (v_fast),a
        ld a,(v_spd)
.neg_spd: nextreg 0x07,a
.no:    pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- hide: every sprite off
clr:    HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        call hide_sprites
        ld a,DELTA_CLR
        call hlib_r_set
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        HLIB_R_OUT
        ret

hide_sprites: xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld b,NREC*16            ; 4 sprites a record, 4 bytes each (attribute 3 = 0: the 4-byte form)
.h:     out (0x57),a
        djnz .h
        ret

; hide4: the four sprites of the record in v_slot off
hide4:  ld a,(v_slot)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld b,16
        xor a
.h:     out (0x57),a
        djnz .h
        ret

; cells: IX = record. v_cut[4j+i] = 0 where the window cell (i, j) is drawn over the record (records 1-4: flag bit 6
; and tile id below FG_LIMIT), else 0xFF; v_col = the most common colour (ink + 8 x bright) of the screen cells under
; the box that are not cut (ties: the lowest colour)
; v_pp[4j+i] = the paper nibble pair of the screen cell (i, j) under the box (0 for a row the figure does not meet)
cells:  ld hl,v_cnt
        ld b,16
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        ld a,(ix+1)
        and 7
        add a,31
        rrca
        rrca
        rrca
        and 0x1F
        inc a
        ld (v_rows),a           ; cell rows the figure's 32 pixel rows meet: 4 or 5
        xor a
        ld (v_any),a
        ld e,(ix+2)
        ld d,(ix+3)             ; DE = the window's top-left cell (tile map offset = screen cell)
        push ix
        ld a,(v_rows)
        ld ixh,a                ; rows left
        ld ixl,low v_cut        ; the cell's place in v_cut (and 20 on, in v_pp)
.cell:  ld c,0xFF
        ld a,(v_rec)
        or a
        jr z,.keep
        ld hl,SITE_MAP_CELLS
        add hl,de
        ld a,(hl)
        cp FG_LIMIT
        jr nc,.keep
        ld hl,FLAGS
        add hl,de
.neg_fg: bit FG_BIT,(hl)
        jr z,.keep
        inc c                   ; a cell of the record is cut
        ld a,1
        ld (v_any),a
.keep:  ld a,ixl
        ld l,a
        ld h,high v_cut
        ld (hl),c
        ld hl,HW_ATTR
        add hl,de
        ld b,(hl)
        ld a,b
        rrca
        rrca
        rrca
        and 15                  ; the paper + 8 x bright
.neg_pap: call colnib           ; (a negative control: XOR A, the body left see-through)
        ld h,a
        ld a,ixl
        add a,v_pp-v_cut
        ld l,a
        ld a,h
        ld h,high v_pp
        ld (hl),a
        ld a,c
        or a
        jr z,.skip
        ld a,b
        and 7
        bit 6,b
        jr z,.nb
        or 8
.nb:    ld l,a                  ; (v_cnt starts a page)
        ld h,high v_cnt
        inc (hl)
.skip:  inc de
        inc ixl
        ld a,ixl
        and 3                   ; (v_cut lies on a multiple of 4)
        jr nz,.cell
        ld hl,28
        add hl,de
        ex de,hl
        dec ixh
        jr nz,.cell
        ld a,ixl
        pop ix
        cp low v_cut+20
        jr z,.five
        ld hl,v_pp+16           ; no fifth row: its papers are 0 in the key
        ld b,4
.z5:    ld (hl),0
        inc hl
        djnz .z5
.five:
        ld hl,v_cnt
        ld bc,0x1000            ; B = 16 colours, C = the best count
        ld de,0                 ; D = this colour, E = the best colour
.m:     ld a,(hl)
        cp c
        jr z,.mn
        jr c,.mn
        ld c,a
        ld e,d
.mn:    inc hl
        inc d
        djnz .m
        ld a,e
        ld (v_col),a
.neg_col: ld a,(v_col)
        call colnib
        ld (v_ii),a             ; the outline's nibble pair
        ld a,(ix+1)
        and 7
        ld (v_y7),a
        ret

; colnib: A = a colour (0-7 + 8 x bright) -> A = its 4-bit pixel as a pair (16 x n + n): n = the colour, black is 8
; (palette index 0 is transparent; index 8 is black too)
colnib: and 15
        ld h,a
        and 7
        ld a,h
        jr nz,.c
        ld a,8
.c:     ld h,a
        rlca
        rlca
        rlca
        rlca
        or h
        ret

; cached: NZ when the record's patterns must be built: a cell of it is cut (then it is marked not valid, so the next
; commit builds again), it was not valid, or its key (outline colour, row in the cell grid, the papers under the box) or
; its image's 256 bytes (data and mask) differ from the copy its sprites were built from (images are rewritten in place:
; an address is not a key). The copy is renewed for the build that follows.
cached: ld a,(v_rec)
        ld e,a
        ld d,0
        ld hl,v_valid
        add hl,de
        ld a,(v_any)
        or a
        jr z,.uncut
        ld (hl),0               ; cut: not valid
        or 1
        ret
.uncut: ld c,(hl)
        ld (hl),1
        ld a,e
        rrca
        rrca
        rrca
        ld l,a
        ld h,high v_key         ; HL = v_key + 32 x record
        ld a,c
        or a
        jr z,.renew             ; not valid before: copy, build
        push hl
        ld de,v_kcur
        ld b,KEYLEN
.ck:    ld a,(de)
        cp (hl)
        jr nz,.miss
        inc de
        inc hl
        djnz .ck
        ld a,(v_rec)
        add a,high v_copy
        ld h,a
        ld l,0                  ; HL = v_copy + 256 x record
        ld e,(ix+4)
        ld d,(ix+5)             ; DE = the image (data, then the mask 128 bytes on)
        ld b,0
.ci:    ld a,(de)
        cp (hl)
        jr nz,.miss
        inc de
        inc hl
        djnz .ci
        pop hl
        xor a                   ; Z: the sprites hold this image already
        ret
.miss:  pop hl
.renew: ex de,hl
        ld hl,v_kcur
        ld bc,KEYLEN
        ldir
        ld a,(v_rec)
        add a,high v_copy
        ld d,a
        ld e,0
        ld l,(ix+4)
        ld h,(ix+5)
        ld bc,256
        ldir
        or 1                    ; NZ
        ret

; PIXELS: HL = an image byte -> its 8 pixels as four pattern bytes, two 4-bit pixels each; HL one on. AF, BC, DE lost. The cut byte and
; the colours (C = the paper pair, B = that XOR the outline pair) are written in by pats.
PX_CUT  EQU 9                   ; not-address: places in PIXELS
PX_COL  EQU 14                  ; not-address
        MACRO PIXELS
        ld e,(hl)               ; data: the outline
        set 7,l
        ld a,(hl)
        res 7,l
        cpl
        or e                    ; what the figure covers
        and 0                   ; the cut byte (operand at PX_CUT)
        jr z,.none
        push hl
        ld bc,0                 ; the colours (operand at PX_COL)
        ld h,high LUT
        ld l,a
        ld d,h
        REPT 3
        ld a,(de)
        and b
        xor c
        and (hl)
        out (0x5B),a
        inc d
        inc h
        ENDR
        ld a,(de)
        and b
        xor c
        and (hl)
        out (0x5B),a
        pop hl
        jr .next
.none:  out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
.next:  inc l
        ENDM

; pats: the record's quadrants q = 0..3 (q and 1 = right, q and 2 = lower) as 4-bit patterns v_slot + q, straight from the
; live image (4 bytes x 32 rows at IX+4/5, the mask 128 bytes on). A byte's pixels: the outline's colour where data is 1, the
; cell's paper where the body is (mask 0 and data 0: the pixels the original clears), else 0 (transparent); a cut cell: all 0.
; A quadrant goes in runs of rows that lie in one cell row: a run's cut bytes and papers are written into the two PIXELS below.
pats:   ld l,(ix+4)
        ld h,(ix+5)
        ld (v_ptr),hl
        push ix                 ; IXH and IXL count the rows
        xor a
        ld (v_q),a
.q:     ld hl,v_slot
        add a,(hl)
        srl a
        jr nc,.ev
        or 0x80                 ; the odd 4-bit pattern: the upper 128 bytes of the slot
.ev:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_q)
        ld e,0                  ; E = the byte's place in the image, C = the pixel row in the cell grid (y and 7 + image row)
        ld hl,v_y7
        ld c,(hl)
        bit 1,a
        jr z,.top
        ld e,64                 ; the lower quadrants: image rows 16-31
        push af
        ld a,c
        add a,16
        ld c,a
        pop af
.top:   and 1
        jr z,.left
        inc e
        inc e                   ; the right quadrants: bytes 2 and 3 of a row
.left:  add a,a
        ld b,a                  ; B = the left cell column, 0 or 2
        ld hl,(v_ptr)
        ld a,l
        add a,e
        ld l,a                  ; (an image starts at a page: SET 7,L finds the mask)
        ld ixh,16               ; rows left
.run:   push hl
        ld a,c
        rrca
        and 0x1C                ; 4 x the cell row
        add a,b
        add a,low v_cut
        ld l,a
        ld h,high v_cut
        ld a,(hl)
        ld (.p1+PX_CUT),a
        inc l
        ld a,(hl)
        ld (.p2+PX_CUT),a
        ld a,l
        add a,v_pp-v_cut-1
        ld l,a
        ld e,(hl)               ; the papers
        inc l
        ld d,(hl)
        ld a,(v_ii)
        ld l,a
        ld a,e
        ld (.p1+PX_COL),a
        xor l
        ld (.p1+PX_COL+1),a
        ld a,d
        ld (.p2+PX_COL),a
        xor l
        ld (.p2+PX_COL+1),a
        ld a,c                  ; the run: to the cell's end or the quadrant's
        and 7
        neg
        add a,8
        cp ixh
        jr c,.r1
        ld a,ixh
.r1:    ld ixl,a
        add a,c
        ld c,a
        ld a,ixh
        sub ixl
        ld ixh,a
        pop hl
        push bc
.row:
.p1:    PIXELS
.p2:    PIXELS
        inc l
        inc l
        dec ixl
        jp nz,.row
        pop bc
        ld a,ixh
        or a
        jp nz,.run
        ld hl,v_q
        inc (hl)
        ld a,(hl)
        cp 4
        jp c,.q
        pop ix
        ret

; attrs: the four sprites v_slot.. at the record's place: x = 32 + 8 column + 16 (right), y = 32 + row + 16 (lower)
attrs:  ld a,(v_slot)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        xor a
        ld (v_q),a
.a:     ld a,(ix+0)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
.neg_x: ld de,32
        add hl,de
        ld a,(v_q)
        and 1
        jr z,.x0
        ld de,16
        add hl,de
.x0:    ld a,l
        out (0x57),a            ; attribute 0: x
        ld a,(v_q)
        and 2
        rlca
        rlca
        rlca
        add a,(ix+1)
        add a,32
        out (0x57),a            ; attribute 1: y
        ld a,h
        out (0x57),a            ; attribute 2: palette offset 0 (the pixels hold the colours), x bit 8
        ld a,(v_q)
        ld hl,v_slot
        add a,(hl)
        ld c,a
        srl a
        or 0xC0
        out (0x57),a            ; attribute 3: visible, 5-byte form, pattern slot
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        out (0x57),a            ; attribute 4: 4-bit pattern, its half
        ld hl,v_q
        inc (hl)
        ld a,(hl)
        cp 4
        jr c,.a
        ret
code_end:
        ASSERT code_end <= 0x2800

        ORG 0x2800              ; not-address: code page, the image copies (256 bytes a record: data and mask)
v_copy: ds 256*NREC,0
        ASSERT $ <= LUT
        ORG 0x3600              ; not-address: code page, the key each record's sprites were built with (32 a record)
v_key:  ds 32*NREC,0
        ASSERT $ <= 0x3700
        ORG 0x3700              ; not-address: code page variables
v_cnt:  ds 16,0                 ; colour counts (256-aligned: cells adds the colour to the low byte)
v_cut:  ds 20,0
v_kcur:                         ; the key of this build: v_ii, v_y7, v_pp (KEYLEN bytes)
v_ii:   db 0
v_y7:   db 0
v_pp:   ds 20,0
        ASSERT v_pp+20-v_kcur == KEYLEN
v_r:    ds 3,0
v_rec:  db 0
v_slot: db 0
v_rows: db 0
v_col:  db 0
v_ptr:  dw 0
v_q:    db 0
v_ir:   db 0
v_bad:  db 0
v_any:  db 0
v_debt: db 0                    ; signed: time owed to the game, units of 512 T
v_fast: db 0                    ; 1 = a compose runs at 28 MHz
v_spd:  db 0                    ; the caller's speed meanwhile
v_valid: ds NREC,0              ; per record: 1 = its sprites' patterns are built from v_copy, uncut
vars_end:
        ASSERT vars_end <= 0x3780
        ASSERT high v_cut == high (v_pp+19)
        ASSERT low v_cnt == 0 && (low v_cut & 3) == 0

; ---- veneers: the same bytes in the alt ROM the game sees and in the code page
        ORG 0x386E
ven:
; the commit site's LD IX,table -> JP h_com: the body, then the displaced load and on
h_com:  nextreg 0x51,CODE_PAGE
        call com
        nextreg 0x51,255
        ld ix,SITE_FIGURE_TABLE
        jp SITE_LOCAL_COMMIT+4
; the CALL of the tile compose for a record's old place -> CALL h_old
h_old:  nextreg 0x51,CODE_PAGE
        call pay
        jr v_ret
; every sprite off, for the three below
v_hide: nextreg 0x51,CODE_PAGE
        call clr
v_ret:  nextreg 0x51,255
        ret
; the screen clear's LD DE,nn -> JP h_clr
h_clr:  call v_hide
        ld de,HW_ATTR+0x2FE
        jp SITE_SCREEN_CLEAR+3
; the cut-scene fill's LD (nn),A -> JP h_fill
h_fill: call v_hide
        ld (SITE_LOCAL_VAR_FILL),a
        jp SITE_LOCAL_FILL+3
; the scene redraw's LD HL,screen -> JP h_map
h_map:  call v_hide
        ld hl,HW_SCREEN
        jp SITE_LOCAL_MAP_REDRAW+3
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3C00

; ---- setup (stub bank): the sprite palette (colour k at index k, black also at 8), every sprite hidden, sprites on
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; 4-bit pixel 0 is transparent
        nextreg 0x43,0x20
        ld hl,pal
        ld b,16
        ld c,0
.c:     ld a,c
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        inc c
        djnz .c
        xor a
.hide:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg 0x15,0x01       ; sprites on, in front of the screen
        ret
pal:    db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6     ; the Spectrum's eight colours (RRRGGGBB)
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF     ; and BRIGHT
setup_end:

        SAVEBIN "af2_page.bin",page,code_end-page
        SAVEBIN "af2_ven.bin",ven,ven_end-ven
        SAVEBIN "af2_setup.bin",setup,setup_end-setup

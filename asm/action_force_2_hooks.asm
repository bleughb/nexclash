; Action Force II (48K): the five figure records as hardware sprites over a scenery-only screen.
;
; The game composes, per record, a 4 x 40-byte window of tiles in a buffer, overlays every record whose box meets the
; window (masked AND/OR, records 4..1, then the foreground pass over flagged cells, then record 0) and copies the
; windows to the screen. The two overlay stores become CP (HL) (sites table plotter.write), so the screen shows the
; scenery only. Hooks:
;   h_com  after the second window copy (local.commit): each active record as four 16x16 4-bit sprites, built from the
;          live image bytes; records 1-4 lose every cell the foreground pass would draw over them (the game's own
;          cell rule), record 0 is never cut; the colour is the most common ink of the screen cells under the box
;   h_clr  the whole-screen clear, the cut-scene fill and the scene redraw: every sprite hidden
; Code and state: CODE_PAGE at slot 1 while a hook runs (veneers in the 48K ROM's free block, the same bytes in the
; code page). Hooks run at 28 MHz and give the caller's speed back; R is left as the original's instructions leave it
; (the game reads R).
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
NREC    EQU SITE_FIGURE_COUNT
LUT     EQU 0x3000              ; not-address: code page; four 256-byte tables, filled by the engine (nexclash side)
FG_BIT  EQU 6                   ; the flag map's foreground bit (the foreground pass's BIT 6,(HL))
FG_LIMIT EQU 247                ; tile ids from here up are never drawn in front (the pass's CP 247)
FLAGS   EQU SITE_LOCAL_FLAG_MAP
HLIB_V_R EQU v_r
DELTA_COM EQU 116               ; R: original M1s minus the hook's (hooklib.r_delta), measured by the verify
DELTA_CLR EQU 116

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
        call nz,pats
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

; ---------------------------------------------------------------- hide: every sprite off
clr:    HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        call hideall
        ld a,DELTA_CLR
        call hlib_r_set
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        HLIB_R_OUT
        ret

hideall: xor a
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
        ld hl,v_cut
        ld (v_ptr),hl
        ld e,(ix+2)
        ld d,(ix+3)             ; the window's top-left cell (tile map offset = screen cell)
        ld c,0
.row:   ld b,0
.cell:  push bc
        push de
        ld hl,SITE_MAP_CELLS
        add hl,de
        ld a,(v_rec)
        or a
        jr z,.keep
        ld a,(hl)
        cp FG_LIMIT
        jr nc,.keep
        ld hl,FLAGS
        add hl,de
.neg_fg: bit FG_BIT,(hl)
        jr z,.keep
        ld a,1
        ld (v_any),a            ; a cell of the record is cut
        xor a
        jr .put
.keep:  ld a,0xFF
.put:   ld hl,(v_ptr)
        ld (hl),a
        inc hl
        ld (v_ptr),hl
        or a
        jr z,.skip
        ld a,c
        ld hl,v_rows
        cp (hl)
        jr nc,.skip
        ld hl,HW_ATTR
        add hl,de
        ld a,(hl)
        ld l,a
        and 7
        bit 6,l
        jr z,.nb
        or 8
.nb:    ld hl,v_cnt
        add a,l
        ld l,a
        inc (hl)
.skip:  pop de
        inc de
        pop bc
        inc b
        ld a,b
        cp 4
        jr c,.cell
        ld hl,28
        add hl,de
        ex de,hl
        inc c
        ld a,c
        cp 5
        jr c,.row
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
        ret

; cached: NZ when the record's patterns must be built: its image address is not the one its sprites hold, or a cell
; of it is cut (then the key is 0, so the next commit builds again). The key is set for the build that follows.
cached: ld a,(v_rec)
        add a,a
        ld l,a
        ld h,high v_key
        ld a,low v_key
        add a,l
        ld l,a                  ; HL = the record's key (v_key stays in one 256-byte page)
        ld e,(ix+4)
        ld d,(ix+5)
        ld a,(v_any)
        or a
        jr z,.whole
        ld de,0                 ; cut: never cached
.whole: ld a,(hl)
        cp e
        jr nz,.miss
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr nz,.miss
        ld a,d
        or e
        jr z,.build             ; key 0 (cut): build
        xor a                   ; Z: the sprites hold this image already
        ret
.build: or 1                    ; NZ
        ret
.miss:  ld (hl),e
        inc hl
        ld (hl),d
        or 1                    ; NZ
        ret

; pats: the record's quadrants q = 0..3 (q and 1 = right, q and 2 = lower) as 4-bit patterns v_slot + q, from the live
; image (4 bytes x 32 rows at IX+4/5), each data byte ANDed with its cell's cut byte
pats:   ld l,(ix+4)
        ld h,(ix+5)
        ld (v_img),hl
        ld a,(ix+1)
        and 7
        ld (v_y7),a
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
        and 2
        rlca
        rlca
        rlca
        ld (v_ir),a             ; the first image row of the quadrant
        ld b,16
.r:     push bc
        ld a,(v_ir)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(v_q)
        and 1
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,(v_img)
        add hl,de               ; HL = the data byte of this row and half
        ld a,(v_y7)
        ld c,a
        ld a,(v_ir)
        add a,c
        rrca
        rrca
        rrca
        and 0x1F
        add a,a
        add a,a
        ld c,a
        ld a,(v_q)
        and 1
        add a,a
        add a,c
        ld de,v_cut
        add a,e
        ld e,a                  ; DE = the cut byte of its cell (v_cut stays in one 256-byte page)
        ld a,(de)
.neg_cut: and (hl)
        call nib
        inc hl
        inc de
        ld a,(de)
        and (hl)
        call nib
        ld hl,v_ir
        inc (hl)
        pop bc
        djnz .r
        ld hl,v_q
        inc (hl)
        ld a,(hl)
        cp 4
        jr c,.q
        ret

; nib: A = 8 pixels -> four bytes, two 4-bit pixels each (1 = ink, 0 = transparent), to the pattern port
nib:    push de
        ld e,a
        ld d,high LUT
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        pop de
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
.neg_col: ld a,(v_col)
        rlca
        rlca
        rlca
        rlca
        or h
        out (0x57),a            ; attribute 2: palette offset = colour, x bit 8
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
        ASSERT code_end <= LUT

        ORG 0x3600              ; not-address: code page variables
v_cnt:  ds 16,0                 ; colour counts (256-aligned: cells adds the colour to the low byte)
v_cut:  ds 20,0
v_r:    ds 3,0
v_rec:  db 0
v_slot: db 0
v_rows: db 0
v_col:  db 0
v_ptr:  dw 0
v_img:  dw 0
v_y7:   db 0
v_q:    db 0
v_ir:   db 0
v_bad:  db 0
v_any:  db 0
v_key:  ds 2*NREC,0             ; per record: the image address its sprites' patterns hold (0 = none)
vars_end:
        ASSERT vars_end <= 0x3700

; ---- veneers: the same bytes in the alt ROM the game sees and in the code page
        ORG 0x386E
ven:
; the commit site's LD IX,table -> JP h_com: the body, then the displaced load and on
h_com:  nextreg 0x51,CODE_PAGE
        call com
        nextreg 0x51,255
        ld ix,SITE_FIGURE_TABLE
        jp SITE_LOCAL_COMMIT+4
; the screen clear's LD DE,nn -> JP h_clr
h_clr:  nextreg 0x51,CODE_PAGE
        call clr
        nextreg 0x51,255
        ld de,HW_ATTR+0x2FE
        jp SITE_SCREEN_CLEAR+3
; the cut-scene fill's LD (nn),A -> JP h_fill
h_fill: nextreg 0x51,CODE_PAGE
        call clr
        nextreg 0x51,255
        ld (SITE_LOCAL_VAR_FILL),a
        jp SITE_LOCAL_FILL+3
; the scene redraw's LD HL,screen -> JP h_map
h_map:  nextreg 0x51,CODE_PAGE
        call clr
        nextreg 0x51,255
        ld hl,HW_SCREEN
        jp SITE_LOCAL_MAP_REDRAW+3
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3C00

; ---- setup (stub bank): the sprite palette (colour k at index 16 k + 1), every sprite hidden, sprites on
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; 4-bit pixel 0 is transparent
        nextreg 0x43,0x20
        ld hl,pal
        ld b,16
        ld c,1
.c:     ld a,c
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,c
        add a,16
        ld c,a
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

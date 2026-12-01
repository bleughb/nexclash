; Back to Skool (Microsphere, 1985, 48K) - every object a hardware sprite. Facts: games/back_to_skool.md.
;
; The game composes every 8x8 play-area cell in one routine (0x606C): the map's tile into a scratch (0xE170), then
; each object whose 3 x 4 cell box covers the cell, (scratch OR pixels) AND mask (mirrored through the bit-reverse
; table when the object's graphic has bit 7 set), then the scratch to the screen. The build keeps a copy of the
; scratch as it is before the objects (h_bg) and writes that to the screen instead (e_fin): the ULA keeps the school,
; the scratch and every register stay the original's. Each of the 32 objects (pages OBJ0..OBJ0+31: +0 graphic,
; bit 7 = mirrored, +1 school column, +2 screen row) is four 16 x 16 4-bit sprites, mirrored in hardware.
; Commit points: after the dirty-cell redraw (its four CALL sites), after each column step of the two scrolls, and
; at the new game's scroll-in (every object hidden until the school has come in).
; Hooks run with interrupts on: they never touch IX, IY, I, IFF or the alternate registers; the IM 1 handler uses
; slots 0 and 2 only. The caller's speed is kept on the stack (card patch.restore-speed); R is put back to what the
; original leaves (card patch.preserve-r).

        DEVICE ZXSPECTRUMNEXT

SCROLL  EQU 0x7FFF          ; school column at screen column 0
SCRATCH EQU 0xE170          ; the composer's 8-byte cell scratch
OBJ0    EQU 0xB7            ; page of object 0 (+0 graphic, +1 column, +2 row)
NOBJ    EQU 32
REFRESH EQU 0x62A0          ; dirty-cell redraw
BG_RET  EQU 0x60F9          ; composer, after the background (site 0x60F6: LD H,OBJ0 / POP DE)
STL_LOOP EQU 0x61C4         ; scroll, view moves right: the step loop and its exit
STL_END EQU 0x61E6
STR_LOOP EQU 0x61FA         ; scroll, view moves left
STR_END EQU 0x621C
NEW_RET EQU 0xF6A7          ; new game, after LD (SCROLL),A
CLIP_Y2 EQU 167             ; play area rows 0-20
STORE_TAB EQU 25            ; frame table page: 4 bytes per graphic (frame lo, hi, palette offset << 4, 0)
STORE_FR EQU 26             ; first frame store page (16 frames of 512 bytes a page)
SLOT3   EQU 11              ; the 48K page at 0x6000-0x7FFF
HOOK_ORG EQU 0x386E         ; ROM free space 0x386E-0x3CFF, in the slot-1 RAM page

; R: the value written = the value read + ADJ (bits 6:0, bit 7 kept). Each is (the original's M1s from the site
; to where the hook comes back) - (M1s up to the read) - (M1s after the write); checked by the verifier.
BG_ADJ  EQU -4
FIN_ADJ EQU 34
REF_ADJ EQU -6
STEP_ADJ EQU -6
NEW_ADJ EQU -6
BOX_ADJ EQU -6
BOX_RET EQU 0x6AE7          ; message box, after PUSH DE / LD A,3
BUBBLE  EQU 0x7FF8          ; speech bubble: 0 none, else row * 4 + column / 8 of the speaker's cell group

POOL    EQU 32              ; pattern sets of four 4-bit patterns; an object holds one only while shown
TRANSP  EQU 0xE3            ; global transparency (checked free by the build)

; the painted school on Layer 2 (asm/skool_layer.inc; data built by nexclash/skool_paint.py)
LEFTCOL EQU SCROLL
ROWS    EQU 21              ; play area rows
MAPW    EQU 192             ; map columns
FRAMES  EQU 23672
SLOT4   EQU 4               ; the 48K pages at 0x8000 and 0xA000
SLOT5   EQU 5
REFPAGE EQU 34              ; what the painting depicts: 16 bytes a map cell, pages 34-41
SCHPAGE EQU 42              ; the painting, column-major: pages 42-73
SCHCOLS EQU 6
COLBYTES EQU ROWS * 64
L2PAGE  EQU 74              ; Layer 2: banks 37-39
SPEC    EQU 240             ; Layer 2 indices of the Spectrum's 16 colours
LAYER_ORG EQU 0x3000        ; in the hook page, over ROM bytes the game never runs

        ORG LAYER_ORG
        INCLUDE "skool_layer.inc"

; ---- hook state (RAM: the slot-1 page, after the layer, below the hooks) -----------------------------------------------------------------
v_k:    db 0
v_rb:   db 0
v_rf:   db 0
v_r:    db 0
v_g1:   db 0
v_g2:   db 0
v_head: db 0
v_tail: db 0
v_cut:  db 32               ; the start: no column is school yet
v_dirty: ds ROWS * 4         ; play-area cells drawn since the last commit (bit 0x80 = the byte's first column)
        ALIGN 16
v_bg:   ds 8                ; the cell's background, kept by h_bg (one 256-byte page: e_fin steps L)
v_valid: ds NOBJ            ; 1: the object holds a pattern set (shown)
v_g:    ds NOBJ             ; graphic (bit 7 clear) whose patterns the set holds
v_set:  ds NOBJ             ; the object's set
v_pb:   ds NOBJ             ; palette offset << 4 of the graphic shown
v_free:                     ; ring of the free sets (32 entries)
fn = 0
        DUP POOL
        db fn
fn = fn + 1
        EDUP
regs:   ds 20               ; register block for the start-up tail
page_end:
        ASSERT page_end <= HOOK_ORG

        ORG HOOK_ORG
; ---- composer: the scratch before any object is the cell's background; keep it (v_bg)
h_bg:   ld a,r                  ; A, F, B, L and DE are dead here (LD H / POP DE / LD A, LD B follow); C is the
        ld (v_rb),a             ; composer's when no object covers the cell: kept
        ld hl,SCRATCH
        ld de,v_bg
        ld b,8
hb_l:   ld a,(hl)
        ld (de),a
        inc l
        inc e
        djnz hb_l
        ld a,(v_rb)
        push bc
        ld c,BG_ADJ
        call radj
        pop bc
neg_bg: ld r,a
        ld h,OBJ0
        pop de
        jp BG_RET

; ---- composer's last loop (LD HL,SCRATCH / POP DE / LD B,8 / 8 x (scratch -> screen) / RET) -> JP e_fin: the
; screen gets the background, the scratch keeps the composed cell; A = the scratch's last byte, B = 0, DE = the
; screen address + 0x800, HL = SCRATCH + 8, F as after the last INC D (carry from entry), C and R as the original.
e_fin:  pop de
        push af
        ld a,r
        ld (v_rf),a
        push bc                 ; the cell is dirty for Layer 2: bit 0x80 >> (E AND 7) of byte (D AND 0x18) * 4 + E / 8
        ld a,d
        and 0x18
        add a,a
        add a,a
        ld b,a
        ld a,e
        rrca
        rrca
        rrca
        and 0x1F
        add a,b
        ld c,a
        ld b,0
        ld hl,v_dirty
        add hl,bc
        ld a,e
        and 7
        ld b,a
        ld a,0x80
        inc b
mk_l:   dec b
        jr z,mk_s
        rrca
        jr mk_l
mk_s:   or (hl)
neg_mark:
        ld (hl),a
        pop bc
        ld hl,v_bg
        ld b,8
fin_l:  ld a,(hl)
neg_fin: ld (de),a
        inc l
        inc d
        djnz fin_l
        dec d
        ld a,(v_rf)
        ld h,a
        and 0x80
        ld l,a
        ld a,h
neg_fr: add a,FIN_ADJ
        and 0x7F
        or l
        ld r,a
        pop af
        ld a,(SCRATCH + 7)
        ld hl,SCRATCH + 8
        inc d
        ret

; ---- the dirty-cell redraw: CALL REFRESH at its sites -> CALL e_ref
e_ref:  call REFRESH
        push af
        ld a,r
        push bc
        ld c,REF_ADJ
        call radj
        ld (v_r),a
        call commit_s
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        ret

; ---- a column step of the scrolls: POP BC / DJNZ loop at the step's end -> JP h_stl / h_str
h_stl:  pop bc
        push af
        ld a,r
        push bc
        ld b,1                  ; view moves right: the new right-hand column is school (one fewer cut column)
        call step_c
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        djnz stl_j
        jp STL_END
stl_j:  jp STL_LOOP
h_str:  pop bc
        push af
        ld a,r
        push bc
        ld b,0
        call step_c
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        djnz str_j
        jp STR_END
str_j:  jp STR_LOOP

step_c: ld c,STEP_ADJ
        call radj
        ld (v_r),a
        ld a,b
        or a
        jr z,commit_s
        ld a,(v_cut)
        or a
        jr z,commit_s
        dec a
        ld (v_cut),a
        ; fall through

; ---- commit at 28 MHz, the caller's speed back after (HLIB_SPEED_IN_SP / OUT_SP); keeps BC, DE, HL
commit_s:
        push de
        push hl
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
neg_skip:
        call commit
        pop af
neg_spd: nextreg 0x07,a
        pop bc
        pop hl
        pop de
        ret

; ---- message box: PUSH DE / LD A,3 at its entry -> JP h_box: its 3 x 8 cells (DE = the top left's attribute
; address) are dirty for Layer 2 (drawn now, taken at the next commit)
h_box:  push af
        ld a,r
        push bc
        push de
        push hl
        ld (v_r),a
        ld a,d
        sub 0x58
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or b
        ld b,a                  ; row
        ld a,e
        and 31
        ld c,a                  ; column
        ld de,0x0308
neg_box: call mark_rect
        ld a,(v_r)
        ld c,BOX_ADJ
        call radj
        pop hl
        pop de
        pop bc
        ld r,a
        pop af
        push de
        ld a,3
        jp BOX_RET

; mark cells B (row), C (column), D rows by E columns dirty, inside the play area; every register lost
mark_rect:
mr_r:   ld a,b
        cp ROWS
        ret nc
        push bc
        push de
mr_c:   ld a,c
        cp 32
        jr nc,mr_n
        push bc
        push de
        ld a,b                  ; byte row * 4 + column / 8, bit 0x80 >> (column AND 7)
        add a,a
        add a,a
        ld e,a
        ld a,c
        rrca
        rrca
        rrca
        and 3
        add a,e
        ld e,a
        ld d,0
        ld hl,v_dirty
        add hl,de
        ld a,c
        and 7
        ld b,a
        ld a,0x80
        inc b
mr_s:   dec b
        jr z,mr_o
        rrca
        jr mr_s
mr_o:   or (hl)
        ld (hl),a
        pop de
        pop bc
mr_n:   inc c
        dec e
        jr nz,mr_c
        pop de
        pop bc
        inc b
        dec d
        jr nz,mr_r
        ret

; ---- new game: LD (SCROLL),A before the scroll-in -> JP h_new: the screen is clear, the school comes in from
; the right over 32 steps; no object shows until its column is school
h_new:  ld (SCROLL),a
        push af
        ld a,r
        push bc
        ld c,NEW_ADJ
        call radj
        ld (v_r),a
        ld a,32
        ld (v_cut),a
        call commit_s
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        jp NEW_RET

; A = (A AND 0x80) OR ((A + C) AND 0x7F); B kept
radj:   push bc
        ld b,a
        and 0x80
        push af
        ld a,b
        add a,c
        and 0x7F
        ld b,a
        pop af
        or b
        pop bc
        ret

; ---- commit: every object's sprites from its record and SCROLL. The composer draws, by SCROLL, objects 0..g1-1
; and g2..31 (the girls' school, the playground and the boys' school each have their own set); others are hidden.
commit: ld a,(v_cut)            ; screen columns 0..v_cut-1 are not school yet (the new game's scroll-in)
        cp 32
        jr c,cm_c
        xor a
cm_hall: ld (v_k),a
        call hidek
        ld a,(v_k)
        inc a
        cp NOBJ
        jr nz,cm_hall
        call l2_commit          ; Layer 2 off while no column is school
        ld hl,v_dirty
        ld b,ROWS * 4
cm_dc:  ld (hl),0
        inc hl
        djnz cm_dc
        ret
cm_c:   add a,a
        add a,a
        add a,a
        nextreg 0x1C,2          ; sprite clip window index reset
        nextreg 0x19,a          ; x1
        nextreg 0x19,255        ; x2
        nextreg 0x19,0          ; y1
        nextreg 0x19,CLIP_Y2    ; y2: the play area only
        ld a,(SCROLL)
        ld bc,0x0F07            ; 120 and up: 0-6 and 15-31
        cp 120
        jr nc,cm_g
        ld bc,0x0A03            ; 80-119: 0-2 and 10-31
        cp 80
        jr nc,cm_g
        ld bc,0x0700            ; below 80: 7-31
cm_g:   ld a,c
        ld (v_g1),a
        ld a,b
        ld (v_g2),a
        xor a
cm_k:   ld (v_k),a
        ld hl,v_g1
        cp (hl)
        jr c,cm_in
        inc hl
        cp (hl)
        jr c,cm_hide
cm_in:  add a,OBJ0
        ld h,a
        ld l,1
        ld a,(SCROLL)
        ld e,a
        ld a,(hl)               ; column
        sub e
        add a,2                 ; column - SCROLL + 2: 0..33 for an object the play area can show
        cp 34
        jr nc,cm_hide
        ld c,a
        inc l
        ld a,(hl)               ; row
        add a,3                 ; 0..23
        cp 24
        jr nc,cm_hide
        ld b,a
        ld l,0
        ld a,(hl)               ; graphic, bit 7 = mirrored
        push bc
        push af
        call upload
        pop af
        pop bc
        call place
        jr cm_n
cm_hide: call hidek
cm_n:   ld a,(v_k)
        inc a
        cp NOBJ
        jr nz,cm_k
        call l2_commit          ; the painted school follows the view
        ld a,(BUBBLE)           ; a speech bubble: its rows (two above the speaker's) every commit
        or a
        jr z,l2_dirty
        ld c,a
        and 3
        add a,a
        add a,a
        add a,a
        ld e,a                  ; column
        ld a,c
        rrca
        rrca
        and 0x3F
        sub 2
        jr nc,cm_b1
        xor a
cm_b1:  ld b,a                  ; first row
        ld c,e
        ld de,0x0308
        call mark_rect
        ; fall through: the cells the game drew since the last commit, into Layer 2

; ---- every dirty cell (B row, C column) through update_cell, the bitmap cleared
l2_dirty:
        ld hl,v_dirty
        ld b,0
ld_r:   ld c,0
ld_y:   ld a,(hl)
        or a
        jr z,ld_8
        ld (hl),0
        push hl
ld_b:   add a,a
        jr nc,ld_n
        push af
        push bc
neg_upd: call update_cell
        pop bc
        pop af
ld_n:   inc c
        ld e,a
        ld a,c
        and 7
        ld a,e
        jr nz,ld_b
        pop hl
        jr ld_x
ld_8:   ld a,c
        add a,8
        ld c,a
ld_x:   inc hl
        ld a,c
        cp 32
        jr nz,ld_y
        inc b
        ld a,b
        cp ROWS
        jr nz,ld_r
        ret

; object v_k at column C (0..33 = screen column + 2), row B (0..23 = screen row + 3), graphic A
place:  push af
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl               ; HL = C * 8
        ld a,b
        add a,a
        add a,a
        add a,a
neg_y:  add a,8
        ld b,a                  ; B = Y = row * 8 + 32
        ld a,(v_k)
        ld e,a
        ld d,0
        push hl
        ld hl,v_pb
        add hl,de
        ld c,(hl)               ; C = palette offset << 4
        ld hl,v_set
        add hl,de
        ld a,(hl)
        add a,a
        add a,a
        ld d,a                  ; D = first pattern (set x 4)
        ld a,e
        add a,a
        add a,a
        ld e,a                  ; E = first sprite (4k)
        pop hl
        pop af
        bit 7,a
        jr nz,pl_m
        push de
        ld de,16
        add hl,de               ; X = column * 8 + 32
        pop de
        call spr                ; top left
        inc d
        call spr_r              ; top right
        inc d
        ld a,b
        add a,16
        ld b,a
        call spr                ; bottom left
        inc d
        jr spr_r                ; bottom right
pl_m:   push de                 ; mirrored: the right half's pattern at X - 8, the left half's at X + 8
        ld de,8
        add hl,de
        pop de
        ld a,c
        or 0x08                 ; X mirror
        ld c,a
        inc d
        call spr
        dec d
        call spr_r
        inc d
        inc d
        inc d
        ld a,b
        add a,16
        ld b,a
        call spr
        dec d
spr_r:  push hl                 ; sprite E at X + 16
        push de
        ld de,16
        add hl,de
        pop de
        call spr
        pop hl
        ret

; sprite E (then E + 1), pattern D, at X = HL, Y = B, attribute 2 bits C (palette offset, mirror)
spr:    ld a,e
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,h
        and 1
        or c
        nextreg 0x37,a
        ld a,d
        srl a
        or 0xC0                 ; visible, fifth byte used
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca                    ; N6
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        inc e
        ret

; hide object v_k's four sprites; its pattern set goes back to the pool
hidek:  ld a,(v_k)
        ld e,a
        add a,a
        add a,a
        ld b,4
hd_h:   nextreg 0x34,a
neg_hide:
        nextreg 0x38,0
        inc a
        djnz hd_h
        ld d,0
        ld hl,v_valid
        add hl,de
        ld a,(hl)
        or a
        ret z
        ld (hl),0
        ld hl,v_set
        add hl,de
        ld c,(hl)
        jr release

; set C back to the pool (the ring's tail)
release: ld a,(v_tail)
        ld e,a
        ld d,0
        ld hl,v_free
        add hl,de
        ld (hl),c
        inc a
        and POOL - 1
        ld (v_tail),a
        ret

; A = graphic of object v_k (bit 7 ignored). When the object holds no set yet, or shows another graphic, the frame's
; four patterns are copied from the frame store (built with the patch) into the next free set of the pool and the
; object takes it; its old set goes back to the pool's tail, reused only after its sprites point at the new one
; (no upload into a shown set). The store pages are mapped at slot 3 only for the copy.
upload: and 0x7F
        ld c,a                  ; C = graphic
        ld a,(v_k)
        ld e,a
        ld d,0
        ld hl,v_valid
        add hl,de
        ld b,(hl)               ; B = held a set before
        ld (hl),1
        ld hl,v_g
        add hl,de
        ld a,b
        or a
        jr z,up_go
        ld a,c
        cp (hl)
neg_cache:
        ret z
up_go:  ld (hl),c
        ld hl,v_set
        add hl,de
        ld a,(hl)
        push af                 ; A = old set
        push bc                 ; B = held before, C = graphic
        push hl
        ld a,(v_head)
        ld e,a
        ld hl,v_free
        add hl,de
        ld a,(hl)               ; the next free set
        pop hl
        ld (hl),a
        add a,a                 ; patterns 4s..4s+3 = 256-byte slots 2s, 2s+1
        ld bc,0x303B
        out (c),a
        ld a,e
        inc a
        and POOL - 1
        ld (v_head),a
        pop bc
        push bc
        nextreg 0x53,STORE_TAB
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        or 0x60
        ld h,a                  ; HL = 0x6000 + 4 x graphic
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = frame
        inc hl
        ld c,(hl)               ; palette offset << 4
        push de
        ld a,(v_k)
        ld e,a
        ld d,0
        ld hl,v_pb
        add hl,de
        ld (hl),c
        pop de
        ld a,d                  ; page = STORE_FR + frame / 16
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        or c
        add a,STORE_FR
        nextreg 0x53,a
        ld a,e
        and 15
        add a,a
        or 0x60
        ld h,a
        ld l,0                  ; HL = 0x6000 + 512 x (frame AND 15)
        ld bc,0x005B            ; 256 bytes x 2 to the pattern port
neg_copy:
        otir
        otir
        nextreg 0x53,SLOT3      ; the game's page back
        pop bc
        pop af
        ld c,a
        ld a,b
        or a
        ret z
        jp release
hooks_end:

hooks_page_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x4B,0          ; sprite transparency: index 0
        xor a                   ; every sprite hidden (a previous program may have left some shown)
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment: 256 9-bit entries (two writes each)
        nextreg 0x40,0
        ld hl,palette
        call pal512
        nextreg 0x43,0x10       ; Layer 2 palette 0
        nextreg 0x40,0
        ld hl,l2pal
        call pal512
        nextreg 0x43,0x00
        nextreg 0x14,TRANSP     ; global transparency: a colour the paintings never use
        nextreg 0x12,L2PAGE / 2 ; Layer 2 banks
        nextreg 0x70,0          ; 256 x 192, 8-bit
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x69,0          ; Layer 2 off until the school is on screen
        nextreg 0x1C,2
        nextreg 0x19,255        ; empty clip until the first commit
        nextreg 0x19,0
        nextreg 0x19,0
        nextreg 0x19,CLIP_Y2
        nextreg 0x15,0x01       ; sprites on top, then Layer 2, then the ULA; not over the border
        ret
pal512: ld b,0                  ; 256 entries from HL, 2 bytes each, to NEXTREG 0x44
pl_l:   ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz pl_l
        ret
palette: ds 512                 ; written by the build: sprites, bank b = the painted character b (9-bit pairs)
l2pal:  ds 512                  ; ... Layer 2: 0 see-through, the painting's colours, 240-255 the Spectrum's
setup_end:

        SAVEBIN "bts_layer.bin",LAYER_ORG,page_end-LAYER_ORG
        SAVEBIN "bts_page.bin",HOOK_ORG,hooks_page_end-HOOK_ORG
        SAVEBIN "bts_setup.bin",0xD000,setup_end-0xD000

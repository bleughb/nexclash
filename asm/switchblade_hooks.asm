; Switchblade (Gremlin Graphics, 1991, 48K): the moving figures as hardware sprites OVER the game's own screen.
;
; The game composes each region in a work area (one page a 3-pixel column, one byte a row from local.work.first_row,
; bits 0-2 the pixels, bit 2 leftmost): scenery tiles, the entities, the tiles in front, then blits the region to the
; screen. Every game byte and every screen write stays the original's. Beside the work area this page keeps one owner
; byte for each work-area byte: bits 0-2 the pixels a figure owns, bits 3-6 its colour. An entity column sets the
; pixels its draw makes opaque, a tile column clears the pixels it makes opaque: both found by running the game's own
; routine on two scratch columns, filled 0 and 7 (ink = the 0 run, keep = the 7 run). After each blit the region's owned
; ink goes into a 4-bit figure layer of the screen (16 x 16 cells in sprite pattern layout, pages FB_PAGE..+2), and each
; cell it changed gets a fresh pattern and a sprite (an empty cell gives both back). The fog's screen AND drops the
; pixels it clears; the whole-screen clear hides everything.
; Memory: code and state in CODE_PAGE at slot 1, the figure layer at slot 0, both only inside a hook. The game runs no
; ROM, reads ROM bytes only below 0x2000 outside hooks, and its interrupt handler touches neither slot; interrupts stay
; on. Each body runs at 28 MHz and gives the caller's speed back before the game's own code runs.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
ROM_PAGE EQU 25
FB_PAGE EQU 26                  ; three pages: cell rows 0-3, 4-7, 8-11
NSPR    EQU 128
NCELL   EQU 192                 ; 16 x 12 cells of 16 x 16
OWNP    EQU 0x30                ; owner byte of work page p, row r: (OWNP + p / 4) * 256 + (p & 3) * 64 + r - first row
T0P     EQU 0x34                ; scratch column pages: the 0 run and the 7 run
T7P     EQU 0x35
ROWS_T  EQU 16                  ; a tile column's rows (LD B,2: two groups of 8)
G_FIRSTP EQU SITE_LOCAL_WORK_FIRST_PAGE
G_FIRSTR EQU SITE_LOCAL_WORK_FIRST_ROW
G_HANDLER EQU SITE_LOCAL_TILE_COLUMN+5          ; the tile loop's CALL operand: masked, copy or AND handler
G_RCOUNT EQU SITE_LOCAL_ROW_COUNT+1             ; row routine's LD A,n: n + 2 rows
G_WIDTH EQU SITE_LOCAL_BLIT_BODY+4              ; blit's LD BC operand, high byte: region width in pages
G_BROWS EQU SITE_LOCAL_BLIT_ROWS+1              ; blit's LD A,n: region rows
REC_N   EQU 15                  ; the entity record's page (H) on the stack at a column body's entry: normal column
REC_M   EQU 17                  ; mirrored column

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x2000
page:
; ---------------------------------------------------------------- save / restore every register the bodies touch
save:   ld (v_hl),hl
        ld (v_de),de
        ld (v_bc),bc
        push af
        pop hl
        ld (v_af),hl
        ex af,af'
        push af
        pop hl
        ld (v_af2),hl
        ex af,af'
        ld hl,(v_hl)
        ret
rest:   ld hl,(v_af2)
        push hl
        pop af
        ex af,af'
        ld hl,(v_af)
        push hl
        pop af
        ld hl,(v_hl)
        ld de,(v_de)
        ld bc,(v_bc)
        ret

; HL = owner byte of work page D, row L; carry set when the byte is outside the tracked area
own_at: ld a,d
        sub G_FIRSTP
        cp 16
        ccf
        ret c
        ld h,a
        ld a,l
        sub G_FIRSTR
        cp 64
        ccf
        ret c
        ld l,a
        ld a,h
        rrca
        rrca
        ld h,a
        and 0xC0
        or l
        ld l,a
        ld a,h
        and 0x3F
        add a,OWNP
        ld h,a
        or a
        ret

; fill rows E.. (B rows) of both scratch columns: 0 and 7
tfill:  ld l,e
tfill_f:     ld h,T0P
        ld (hl),0
        inc h
        ld (hl),7
        inc l
        djnz tfill_f
        ret

; owner update over B rows from row E of work page D, scratch runs done. v_col = colour << 3, 0 = clear only
own_upd:
        ld a,e
        ld (v_row),a
own_upd_r:     push bc
        ld a,(v_row)
        ld l,a
        ld h,T0P
        ld c,(hl)               ; ink
        inc h
        ld a,(hl)               ; keep
        cpl
        or c
        and 7
        ld b,a                  ; opaque
        call own_at
        jr c,own_upd_n
        ld a,(v_col)
        or a
        jr z,own_upd_clr
        ld a,b
        or a
        jr z,own_upd_n
        ld a,(hl)
        or b
        and 7
        ld b,a
        ld a,(v_col)
        or b
        ld (hl),a
        jr own_upd_n
own_upd_clr:   ld a,b
        cpl
        and (hl)
        ld c,a
        and 7
        jr nz,own_upd_k
        ld c,a
own_upd_k:     ld (hl),c
own_upd_n:     ld hl,v_row
        inc (hl)
        pop bc
        djnz own_upd_r
        ret

; ---------------------------------------------------------------- entity column (CALL row routine / mirrored)
col_n:  HLIB_SPEED_IN v_speed
        call save
        ld hl,REC_N
        ld de,SITE_LOCAL_ROW_ENTRY
        jr col
col_m:  HLIB_SPEED_IN v_speed
        call save
        ld hl,REC_M
        ld de,SITE_LOCAL_ROW_MIRRORED
col:    ld (v_rout),de
        add hl,sp
        ld h,(hl)
        ld l,SITE_LOCAL_FIGURE_TYPE
        ld l,(hl)
        ld h,HIGH coltab
        ld a,(hl)
        ld (v_col),a
        ld a,(G_RCOUNT)
        add a,2
        ld (v_n),a
        add a,4
        ld (v_n),a
        ld de,(v_de)
        dec e
        dec e
        ld b,a
        call tfill
        ld a,T0P
        call run
        ld a,T7P
        call run
        ld de,(v_de)
        dec e
        dec e
        ld a,(v_n)
        ld b,a
neg_col EQU $
        call own_upd
        call rest
        HLIB_SPEED_OUT v_speed
        ret
; the routine at v_rout on scratch page A, every register as the game gave them
run:    ld (v_pg),a
        call rest
        ld a,(v_pg)
        ld d,a
        ld a,(v_af+1)
        push hl
        ld hl,(v_rout)
        ex (sp),hl
        ret                     ; into the routine; it returns to run's caller
; ---------------------------------------------------------------- tile column (JP over LD B,2 / PUSH DE)
tile:   HLIB_SPEED_IN v_speed
        call save
        ld l,e                  ; any owned byte in the column's rows (and two either side)?
        dec l
        dec l
        ld b,ROWS_T+4
        ld c,0
tile_z:     push hl
        call own_at
        jr c,tile_o
        ld a,(hl)
        or c
        ld c,a
tile_o:     pop hl
        inc l
        djnz tile_z
        ld a,c
        or a
        jr z,tile_done
        xor a
        ld (v_col),a
        ld hl,(G_HANDLER)
        ld (v_rout),hl
        ld de,SITE_LOCAL_TILE_COPY
        or a
        sbc hl,de
        jr nz,tile_runs
        ld de,(v_de)            ; the copy handler overwrites: nothing owned left
        ld l,e
        ld b,ROWS_T
tile_c:     push hl
        call own_at
        jr c,tile_c2
        ld (hl),0
tile_c2:    pop hl
        inc l
        djnz tile_c
        jr tile_done
tile_runs:  ld de,(v_de)
        dec e
        dec e
        ld b,ROWS_T+4
        call tfill
        ld a,2
        ld (v_bc+1),a           ; B = 2 for the handler, as the game passes it
        ld a,T0P
        call run
        ld a,T7P
        call run
        ld de,(v_de)
        dec e
        dec e
        ld b,ROWS_T+4
neg_tile EQU $
        call own_upd
tile_done:  call rest
        HLIB_SPEED_OUT v_speed
        ret

; ---------------------------------------------------------------- blit: region first, publish after the game's blit
blit_pre:
        push af
        push hl
        ld a,d                  ; y from the screen address in DE
        and 7
        ld l,a
        ld a,e
        rrca
        rrca
        and 0x38
        or l
        ld l,a
        ld a,d
        rlca
        rlca
        rlca
        and 0xC0
        or l
        ld (v_y),a
        pop hl
        pop af
        ret

blit_post:
        HLIB_SPEED_IN v_speed
        call save
        ld a,(SITE_LOCAL_SCROLL_X)
        ld (v_x),a
        ld a,(G_WIDTH)
        ld (v_w),a
        ld a,(G_BROWS)
        ld (v_h),a
        ld a,(v_w)
        or a
        jp z,blit_post_end
        ld a,(v_h)
        or a
        jr z,blit_post_end
        ld a,(v_x)              ; x of page 0, bit 2: 8 + 3 x
        ld l,a
        add a,a
        add a,l
neg_x EQU $
        add a,8
        ld (v_px),a
        ld d,G_FIRSTP
        ld a,(v_w)
        ld b,a
blit_post_p:     push bc
        ld e,G_FIRSTR
        ld a,(v_y)
        ld (v_py),a
        ld a,(v_h)
        ld b,a
blit_post_r:     push bc
        push de
        ld a,(de)               ; work byte
        ld c,a
        ld l,e
        call own_at
        ld a,0
        jr c,blit_post_u
        ld a,(hl)
        and c
        and 7
        ld c,a                  ; figure ink
        ld a,(hl)
        rrca
        rrca
        rrca
        and 15
        ld b,a                  ; colour
        ld a,c
blit_post_u:     ld c,a
        or a                    ; no figure ink here: nothing to do unless a cell under it has a sprite
        jr nz,blit_post_draw
        ld a,(v_py)
        cp 192
        jr nc,blit_post_skip
        and 0xF0
        ld d,a
        ld a,(v_px)
        call has_spr
        jr nz,blit_post_draw
        ld a,(v_px)
        add a,2
        call has_spr
        jr z,blit_post_skip
blit_post_draw:
        ld a,(v_px)
        ld e,a
        ld a,(v_py)
        ld d,a
        ld a,c
        call px3
blit_post_skip:
        ld hl,v_py
        inc (hl)
        pop de
        pop bc
        inc e
        djnz blit_post_r
        ld a,(v_px)
        add a,3
        ld (v_px),a
        pop bc
        inc d
        djnz blit_post_p
        call sync
blit_post_end:   call rest
neg_spd EQU $
        HLIB_SPEED_OUT v_speed
        ret

; NZ when the cell at x A, row of cells D (y & 0xF0) has a sprite
has_spr:
        rrca
        rrca
        rrca
        rrca
        and 15
        or d
        ld l,a
        ld h,HIGH cell_spr
        ld a,(hl)
        inc a
        ret

; three pixels at x E, y D: A bits 2, 1, 0 = owned ink (left first), B = colour
px3:    ld c,a
        ld a,b
        ld (v_c),a
        ld b,3
px3_q:     push bc
        xor a
        bit 2,c
        jr z,px3_v
        ld a,(v_c)
px3_v:     call pix
        inc e
        pop bc
        sla c
        djnz px3_q
        ret

; pixel x E, y D (y < 192) := A (0-15); a cell that changes goes on the dirty list. Keeps D, E.
pix:    ld (v_v),a
        ld a,d
        cp 192
        ret nc
        and 0xF0                ; cell = y / 16 * 16 + x / 16
        ld l,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        or l
        ld (v_cell),a
        ld l,a
        ld h,HIGH dirty
        ld a,(v_v)
        or (hl)
        jr nz,pix_go
        ld h,HIGH cell_spr      ; clearing a pixel of a cell with nothing on show: nothing to do
        ld a,(hl)
        inc a
        ret z
pix_go:    ld a,d                  ; page = FB_PAGE + y / 64
        rlca
        rlca
        and 3
        add a,FB_PAGE
        nextreg 0x50,a
        ; offset (y / 16 & 3) x 2048 + (x / 16) x 128 + (y & 15) x 8 + (x & 15) / 2
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15                  ; x / 16
        ld l,a
        ld a,0
        srl l
        rra                     ; L = x/16 / 2, A bit 7 = x/16 & 1
        ld b,a
        ld a,d
        rrca
        and 0x18                ; (y / 16 & 3) * 8
        or l
        ld h,a                  ; H = (y/16&3)*8 + (x/16)/2
        ld a,d
        and 15
        add a,a
        add a,a
        add a,a                 ; (y & 15) * 8
        or b                    ; + 128 for an odd cell
        ld l,a
        ld a,e
        and 15
        rrca
        ld c,a                  ; bit 7 = x odd
        and 7
        or l
        ld l,a
        ld a,(v_v)
        bit 7,c
        jr nz,pix_lo
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld a,(hl)
        and 0x0F
        jr pix_w
pix_lo:    ld c,a
        ld a,(hl)
        and 0xF0
pix_w:     or c
        cp (hl)
        ret z
        ld (hl),a
        ld a,(v_cell)
        ld l,a
        ld h,HIGH dirty
        ld a,(hl)
        or a
        ret nz
        inc (hl)
        ld hl,(v_ndirty)
        ld a,(v_cell)
        ld (hl),a
        inc hl
        ld (v_ndirty),hl
        ret

; every dirty cell: empty -> sprite and pattern back; else a fresh pattern, the sprite moved onto it
sync:   ld hl,(v_ndirty)
        ld de,dlist
        or a
        sbc hl,de
        ret z
        ld b,l
        ld hl,dlist
sync_c:     push bc
        push hl
        ld a,(hl)
        ld (v_cell),a
        ld l,a
        ld h,HIGH dirty
        ld (hl),0
        call cell_addr          ; HL = cell's 128 bytes at slot 0
        push hl
        ld b,128
        xor a
sync_e:     or (hl)
        inc hl
        djnz sync_e
        pop hl
        or a
        jp z,sync_empty
        ld a,(v_npat)           ; a free pattern
        or a
        jp z,sync_full
        dec a
        ld (v_npat),a
        ld e,a
        ld d,HIGH pfree
        ld a,(de)
        ld (v_pat),a
        rrca                    ; slot = pattern / 2, bit 7 = the odd half
        and 0x7F
        ld c,a
        ld a,(v_pat)
        rrca
        and 0x80
        or c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x80 << 8 | 0x5B  ; not-address: 128 bytes to the pattern port
        otir
        ld a,(v_cell)
        ld l,a
        ld h,HIGH cell_spr
        ld a,(hl)
        cp 0xFF
        jr nz,sync_have
        ld a,(v_nspr)
        or a
        jr z,sync_nospr
        dec a
        ld (v_nspr),a
        ld e,a
        ld d,HIGH sfree
        ld a,(de)
        ld (hl),a
sync_have:  nextreg 0x34,a
        ld a,(v_cell)           ; x = (cell & 15) x 16 + 32, y = (cell / 16) x 16 + 32
        and 15
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        nextreg 0x35,a
        ld a,0
        adc a,0
        nextreg 0x37,a
        ld a,(v_cell)
        and 0xF0
        add a,32
        nextreg 0x36,a
        ld a,(v_pat)
        rrca
        and 0x3F
        or 0xC0
        nextreg 0x38,a
        ld a,(v_pat)
        rrca
        rrca
        and 0x40
        or 0x80
        nextreg 0x39,a
        ld h,HIGH cell_pat      ; the old pattern back, the new one kept
        ld a,(v_cell)
        ld l,a
        ld a,(hl)
        ld c,a
        ld a,(v_pat)
        ld (hl),a
        ld a,c
        cp 0xFF
        call nz,pat_back
        jr sync_next
sync_nospr: ld a,(v_pat)
        call pat_back
sync_full:  ld hl,v_lost
        inc (hl)
        jr sync_next
sync_empty: call cell_off
sync_next:  pop hl
        inc hl
        pop bc
        dec b
        jp nz,sync_c
        ld hl,dlist
        ld (v_ndirty),hl
        ret

; cell v_cell: sprite hidden, sprite and pattern back (no-op for a cell with none)
cell_off:
        ld a,(v_cell)
        ld l,a
        ld h,HIGH cell_spr
        ld a,(hl)
        cp 0xFF
        ret z
        ld (hl),0xFF
        nextreg 0x34,a
        nextreg 0x38,0
        push af
        ld a,(v_nspr)
        ld e,a
        inc a
        ld (v_nspr),a
        ld d,HIGH sfree
        pop af
        ld (de),a
        ld h,HIGH cell_pat
        ld a,(hl)
        ld (hl),0xFF
pat_back:
        push hl
        ld hl,v_npat
        ld e,(hl)
        inc (hl)
        ld d,HIGH pfree
        ld (de),a
        pop hl
        ret

; HL = cell v_cell's bytes in the figure layer, its page mapped at slot 0
cell_addr:
        ld a,(v_cell)
        rlca
        rlca
        and 3
        add a,FB_PAGE
        nextreg 0x50,a
        ld a,(v_cell)
        and 0x3F
        ld l,0
        srl a
        rr l
        ld h,a
        ret

; ---------------------------------------------------------------- the whole-screen clear: every sprite off
hide_all:
        HLIB_SPEED_IN v_speed
        call save
        xor a
hide_all_c:     ld (v_cell),a
        ld l,a
        ld h,HIGH cell_spr
        ld a,(hl)
        cp 0xFF
        jr z,hide_all_n
        call cell_addr
        ld b,128
hide_all_z:     ld (hl),0
        inc hl
        djnz hide_all_z
neg_clr EQU $
        call cell_off
hide_all_n:     ld a,(v_cell)
        inc a
        cp NCELL
        jr nz,hide_all_c
        call rest
        HLIB_SPEED_OUT v_speed
        ret

; ---------------------------------------------------------------- the fog: 8 rows of two screen bytes ANDed
fog_pre:
        ld (v_fog),hl
        ret
fog_post:
        HLIB_SPEED_IN v_speed
        call save
        ld a,(v_nspr)           ; nothing on show: nothing to drop
        cp NSPR
        jr z,fog_post_end
        ld hl,(v_fog)
        ld b,8
fog_post_r:     push bc
        push hl
        call scr_drop
        inc l
        call scr_drop
        pop hl
        inc h
        pop bc
        djnz fog_post_r
        call sync
fog_post_end:   call rest
        HLIB_SPEED_OUT v_speed
        ret
; the screen byte at HL: each clear pixel cleared in the figure layer
scr_drop:
        push hl
        ld a,h                  ; y
        and 7
        ld d,a
        ld a,l
        rrca
        rrca
        and 0x38
        or d
        ld d,a
        ld a,h
        rlca
        rlca
        rlca
        and 0xC0
        or d
        ld d,a
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        ld e,a                  ; x of bit 7
        ld c,(hl)
        ld b,8
scr_drop_b:     push bc
        sla c
        jr c,scr_drop_k
        xor a
        call pix
scr_drop_k:     inc e
        pop bc
        sla c
        djnz scr_drop_b
        pop hl
        ret
code_end:
        ASSERT code_end <= 0x2E00

        ORG 0x2E00
cell_spr: ds NCELL,0xFF
        ORG 0x2F00
cell_pat: ds NCELL,0xFF
        ORG 0x3600
v_hl:   dw 0
v_de:   dw 0
v_bc:   dw 0
v_af:   dw 0
v_af2:  dw 0
v_rout: dw 0
v_ndirty: dw dlist
v_fog:  dw 0
v_speed: db 0
v_col:  db 0
v_n:    db 0
v_pg:   db 0
v_row:  db 0
v_x:    db 0
v_y:    db 0
v_w:    db 0
v_h:    db 0
v_px:   db 0
v_py:   db 0
v_c:    db 0
v_v:    db 0
v_cell: db 0
v_pat:  db 0
v_npat: db NSPR
v_nspr: db NSPR
v_lost: db 0
vars_end:
        ASSERT vars_end <= dlist
        ORG 0x3640
dlist:  ds NCELL
        ORG 0x3700
dirty:  ds NCELL,0
        ORG 0x3A00              ; (above the veneers at 0x386E)
pfree:
N = 0
        DUP NSPR
        db N
N = N + 1
        EDUP
        ORG 0x3B00
sfree:
N = 0
        DUP NSPR
        db N
N = N + 1
        EDUP
        ORG 0x3C00
; colour << 3 by entity type (record byte local.figure.type); 0 = not a figure (the title logo)
coltab: ds 256,0
        ORG coltab+0x24
        db 1 << 3               ; the hero: bright cyan
        ORG coltab+0x2B
        db 2 << 3               ; bright magenta
        ORG coltab+0x47
        db 3 << 3               ; bright white
        ORG coltab+0x01
        db 4 << 3, 4 << 3       ; 0x01, 0x02: bright green
        ORG coltab+0x1E
        db 4 << 3
        ORG coltab+0x81
        db 4 << 3, 4 << 3
        ORG 0x3D00
page_end:

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
; 0x8B43 CALL row routine -> CALL h_coln: the body, then the game's routine (returns to the game)
h_coln: nextreg 0x51,CODE_PAGE
        call col_n
        nextreg 0x51,255
        jp SITE_LOCAL_ROW_ENTRY
h_colm: nextreg 0x51,CODE_PAGE
        call col_m
        nextreg 0x51,255
        jp SITE_LOCAL_ROW_MIRRORED
; 0x89EC LD B,2 / PUSH DE
h_tile: nextreg 0x51,CODE_PAGE
        call tile
        nextreg 0x51,255
        ld b,2
        push de
        jp SITE_LOCAL_TILE_COLUMN+3
; 0x8C72 LD H,first page / LD BC,width:row: the game's blit, then the publish
h_blit: nextreg 0x51,CODE_PAGE
        call blit_pre
        nextreg 0x51,255
        call b_orig
        nextreg 0x51,CODE_PAGE
        call blit_post
        nextreg 0x50,255
        nextreg 0x51,255
        ret
b_orig: ld h,G_FIRSTP
        ld bc,(SITE_LOCAL_BLIT_BODY+3)
        jp SITE_LOCAL_BLIT_BODY+5
; 0x8339 PUSH AF / CALL attributes 0
h_clr:  nextreg 0x51,CODE_PAGE
        call hide_all
        nextreg 0x50,255
        nextreg 0x51,255
        push af
        call SITE_LOCAL_CLEAR_ATTR0
        jp SITE_SCREEN_CLEAR+4
; 0x888D LD C,H / LD B,8: the game's ANDs, then the figure layer
h_fog:  ld c,h
        ld b,8
        nextreg 0x51,CODE_PAGE
        call fog_pre
        nextreg 0x51,255
        call SITE_LOCAL_FOG_AND+3
        nextreg 0x51,CODE_PAGE
        call fog_post
        nextreg 0x50,255
        nextreg 0x51,255
        ret
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3A00

; ---- setup (stub bank, 0xD000): sprite palette, transparency, every sprite hidden, sprites on
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; a 4-bit pattern's colour 0 is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,pal
        ld b,16
setup_c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz setup_c
        xor a
setup_h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,setup_h
        nextreg 0x15,0x01       ; sprites on, in front of the screen
        ret
; colour 1 bright cyan (the hero), 2 bright magenta, 3 bright white, 4 bright green
pal:    db 0x00,0x1F,0xE3,0xFF,0x1C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
setup_end:

        SAVEBIN "switchblade_page.bin",page,page_end-page
        SAVEBIN "switchblade_ven.bin",ven,ven_end-ven
        SAVEBIN "switchblade_setup.bin",setup,setup_end-setup

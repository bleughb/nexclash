; Zynaps (Hewson, 48K) - the figures as hardware sprites (games/zynaps.md).
; Every game address is a SITE_* name (docs/sites/zynaps.json).
; The game's row renderer (local.render.entry) races the beam: per character row it pushes 32 attributes from the
; scrolling map, copies the tiles, then draws the row's figure list cell by cell: an empty cell (attribute AND 63 = 0)
; gets the figure colour and 8 pixel bytes, a scenery cell (8 and above) gets the figure ANDed in, 1-7 hides it.
; The patch:
; - the empty-cell stores (local.figure.attr +3, local.figure.stores) become LD A,(HL): same length and time, A is dead;
; - e_render (the main loop's CALL of the renderer): the render, then the same lists walked again with the same depth
;   rule (attributes from the map, cells painted earlier this frame count as painted) and every empty-path cell made a
;   sprite cell: two cells of a strip per 4-bit sprite (16 x 8), ink and paper from the figure colour (index = colour
;   + 8 x bright, black 0; 8 is see-through); images into the back half, then one commit (lib/hlib_commit.asm);
; - e_wipe (the screen wipe's first CALL): every sprite hidden, then the wipe goes on.
; R is kept (the game reads R at local.ld_a_r). Hooks in the alt ROM image at ROM_ORG; the work in the state page.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
R_RENDER EQU 0x5A       ; not-address: R delta of e_render (mod 128), measured by the verifier
R_WIPE  EQU 0x5D        ; not-address: R delta of e_wipe

V_SPD   EQU 0x1F00      ; not-address: state page variables
HLIB_V_R EQU 0x1F01     ; 3
HLIB_V_DB EQU 0x1F04    ; 2
V_DROP  EQU 0x1F06      ; sprites left out (more than a half)
V_N     EQU 0x1F07      ; sprites made this frame
V_CNT   EQU 0x1F08      ; entries left in the row
V_BASE  EQU 0x1F09      ; the row's first attribute low byte
V_PIX   EQU 0x1F0A      ; the row's pixel high byte
V_COL   EQU 0x1F0B      ; the entry's colour
V_CELLS EQU 0x1F0C
V_L     EQU 0x1F0D      ; the current cell's low byte
V_STR   EQU 0x1F0E      ; graphic stride
V_STAMP EQU 0x1F0F      ; the row's stamp (1-255): PST / PPST entries equal to it belong to this row
V_NP    EQU 0x1F10      ; pairs in PLIST
V_PL    EQU 0x1F11      ; the pair's first column
V_GFX   EQU 0x1F12      ; 2
V_NEXT  EQU 0x1F14      ; 2
V_MAPL  EQU 0x1F16      ; the map attribute of column 0, low byte (the row's map end - 31, in its page)
V_MAPH  EQU 0x1F17      ; its page
V_Y     EQU 0x1F18      ; the row's sprite Y
V_ATP   EQU 0x1F19      ; 2: the next sprite's attributes in ATT
PST     EQU 0x1E00      ; 32: = V_STAMP: a sprite cell this row (painted); the column tables are PST + 0x20 k
CCOL    EQU 0x1E20      ; 32: its colour
CPL     EQU 0x1E40      ; 32: its 8 pixel bytes: the figure's graphic, or CELLS + 8 x column once ANDed (low byte)
CPH     EQU 0x1E60      ; 32: (high byte)
PPST    EQU 0x1E80      ; 16: = V_STAMP: the pair is in PLIST
PLIST   EQU 0x1E90      ; 16: the row's pairs (j: columns 2j, 2j + 1), first painted first
CELLS   EQU 0x1800      ; not-address: 32 x 8: the sprite cells' pixel bytes
ATT     EQU 0x1C00      ; not-address: 64 x 5 attribute bytes
HLIB_DB_HALF EQU 32     ; not-address: 256-byte pattern slots in a half (64 4-bit images)
HLIB_DB_SPR0 EQU 0      ; not-address: first sprite number
MAXSPR  EQU 64          ; not-address: sprites a frame
HLIB_V_PACE EQU 0x1F40  ; not-address: 26 bytes (hlib_beam_wait needs hlib_pace.asm)
HLIB_PACE_NL EQU 312    ; not-address: lines a 48K frame

        MACRO ENTER
        push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        ENDM
        MACRO LEAVE
        HLIB_SPEED_OUT_A V_SPD
        nextreg HW_NR_MMU0,ROMPG
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        INCLUDE "lib/hlib_speed.asm"

; ---- the state page ----
        ORG 0
; hlib_r_set / hlib_r_add (lib/hlib_r.asm) and hlib_commit are assembled here, in the state page
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_commit.asm"
        INCLUDE "lib/hlib_pace.asm"

hide_all_sprites:
        xor a
        jp hlib_commit

; make_sprites: walk the 18 row records as the renderer did; AF BC DE HL IX IY lost, the alternate set kept.
; Per row: the strips cell by cell (strip), the painted cells remembered by the row's stamp (PST, no clearing), the
; pairs in first-painted order (PLIST); then each pair streamed into its pattern slot (emit_pair), no image buffer.
make_sprites:
        exx
        push bc
        push de
        push hl
        exx
        xor a
        ld (V_N),a
        ld hl,ATT
        ld (V_ATP),hl
        ld iy,SITE_LOCAL_ROWS
        ld b,18
.row:   push bc
        ld a,(iy+21)
        or a
        jp z,.next
        ld (V_CNT),a
        ld hl,V_STAMP           ; a new stamp for the row
        inc (hl)
        call z,stamp_wrap
        ld a,(iy+0)             ; the map attributes: column c at (iy+0) - 31 + c in the page (the renderer's DEC L)
        sub 31
        ld (V_MAPL),a
        ld a,(iy+1)
        ld (V_MAPH),a
        ld a,(iy+5)             ; Y = 32 + 64 x third + 8 x row + line
        ld (V_PIX),a            ; the row's pixel high byte (ula_pair)
        ld c,a
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,c
        and 7
        add a,b
        add a,32
        ld b,a
        ld a,(iy+2)             ; the row's attribute end - 1: first column = that - 31
        sub 31
        ld (V_BASE),a
        and 0xE0
        rrca
        rrca
        add a,b
        ld (V_Y),a
        xor a
        ld (V_NP),a
        ld l,(iy+22)
        ld h,(iy+23)
.ent:   inc hl                  ; +0 the drawer's address
        inc hl
        ld e,(hl)               ; +2 graphic
        inc hl
        ld d,(hl)
        inc hl
        ld (V_GFX),de
        ld a,(hl)               ; +4 colour
        inc hl
        ld (V_COL),a
        ld a,(hl)               ; +5 cells
        inc hl
        ld (V_CELLS),a
        ld a,(hl)               ; +6 first cell low byte
        inc hl
        ld (V_L),a
        ld a,(hl)               ; +7 stride
        inc hl
        ld (V_STR),a
        ld e,(hl)               ; +8 next entry
        inc hl
        ld d,(hl)
        ld (V_NEXT),de
        call strip
        ld hl,(V_NEXT)
        ld a,(V_CNT)
        dec a
        ld (V_CNT),a
        jr nz,.ent
        call pairs
.next:  ld de,32
        add iy,de
        pop bc
        dec b
        jp nz,.row
        ld hl,ATT
        ld a,(V_N)
        call hlib_commit
        exx
        pop hl
        pop de
        pop bc
        exx
        ret

; stamp_wrap: the stamp went round to 0: every PST / PPST entry cleared, stamp 1. HL = V_STAMP.
stamp_wrap:
        ld (hl),1
        ld hl,PST
        ld b,32
.c:     ld (hl),0
        inc l
        djnz .c
        ld hl,PPST
        ld b,16
.d:     ld (hl),0
        inc l
        djnz .d
        ret

; strip: one entry, cell by cell (the drawer's order and depth rule). The cell's attribute as the drawer sees it: the
; colour of a cell painted earlier this row, else the map's. AND 63 = 0: the cell becomes a sprite cell with this
; graphic and colour (and counts as painted); 1-7 hides the figure; 8 and above: a painted cell gets this graphic
; ANDed into its sprite cell (the drawer's AND path into the first figure's pixels), map scenery keeps the ULA's AND.
; A painted cell keeps a pointer to its 8 bytes (the graphic itself); the AND path first copies them to CELLS.
; The entry's constants are written into the code (stamp, stride, colour). B = cells, C = column (32 and above:
; outside the row), DE = the column's map attribute, IX = the cell's graphic, H = the column tables' page.
strip:  ld a,(V_STAMP)
        ld (.st1 + 1),a
        ld (.st2 + 1),a
        ld (.st3 + 1),a
        ld a,(V_STR)
        ld (.sr + 1),a
        ld a,(V_COL)
        ld (.co + 1),a
        ld a,(V_BASE)
        ld e,a
        ld a,(V_L)
        sub e
        ld c,a
        ld a,(V_MAPL)
        add a,c
        ld e,a
        ld a,(V_MAPH)
        ld d,a
        ld a,(V_CELLS)
        ld b,a
        ld ix,(V_GFX)
        ld h,PST >> 8
.cell:  ld a,c
        cp 32
        jr nc,.skip             ; outside the row: no sprite
        ld l,a                  ; HL = PST(column)
.st1:   ld a,0
        cp (hl)
        jr z,.pnt               ; painted this row: the drawer sees its colour
        ld a,(de)
        and 63
        jr z,.paint
.skip:  ld a,ixl                ; 1-7 hidden; map scenery: the ULA's AND. Next cell's graphic
.sr:    add a,0
        ld ixl,a
        jr nc,.g
        inc ixh
.g:     inc c
        inc e
        djnz .cell
        ret
.paint:                         ; HL = PST(column)
.st2:   ld (hl),0               ; painted now: the next figure sees this colour
        set 5,l
.co:    ld (hl),0               ; CCOL
        res 5,l
        set 6,l
        ld a,ixl
        ld (hl),a               ; CPL
        set 5,l
        ld a,ixh
        ld (hl),a               ; CPH
        ld a,c
        srl a
        or PPST & 0xFF
        ld l,a
.st3:   ld a,0
        cp (hl)
        jr z,.skip
        ld (hl),a               ; the pair into the list
        ld hl,V_NP
        ld a,(hl)
        inc (hl)
        or PLIST & 0xFF
        ld l,a
        ld h,PST >> 8
        ld a,c
        srl a
        ld (hl),a
        jr .skip
.pnt:   set 5,l                 ; CCOL(column)
        ld a,(hl)
        and 63
        jr z,.repaint           ; a colour with AND 63 = 0 reads as empty again
        cp 8
        jr c,.skip              ; 1-7: hidden
        push de                 ; the AND path into the sprite cell
        push bc
        ld a,l
        or 0x60
        ld l,a                  ; CPH
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a                  ; C = 8 x column
        ld a,(hl)
        cp CELLS >> 8
        jr z,.buf
        ld d,a                  ; the graphic's bytes to CELLS first
        res 5,l
        ld e,(hl)
        ld (hl),c               ; CPL = CELLS + 8 x column
        set 5,l
        ld (hl),CELLS >> 8
        ld l,c
        ld h,CELLS >> 8
        ex de,hl
        push bc
        DUP 8
        ldi
        EDUP
        pop bc
.buf:   ld l,c
        ld h,CELLS >> 8
        ld a,(ix+0)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+1)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+2)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+3)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+4)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+5)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+6)
        and (hl)
        ld (hl),a
        inc l
        ld a,(ix+7)
        and (hl)
        ld (hl),a
        inc l
        pop bc
        pop de
        ld h,PST >> 8
        jp .skip
.repaint:
        res 5,l
        jp .paint

; pairs: the row's pairs (PLIST) as 16 x 8 sprites, columns 2j and 2j + 1 in one. IY kept.
pairs:  ld a,(V_NP)
        or a
        ret z
        push iy
        ld b,a
        ld hl,PLIST
.p:     ld a,(hl)
        push hl
        push bc
        call emit_pair
        pop bc
        pop hl
        inc l
        djnz .p
        pop iy
        ret

; colour index of A (0-7) with bright in V_COL bit 6: 0 stays 0. C lost.
cindex: or a
        ret z
        ld c,a
        ld a,(V_COL)
neg_colour:
        and 0x40
        rrca
        rrca
        rrca
        or c
        ret

; colpair: A = colour -> D = PP xor II, E = II (P paper, I ink index in both nibbles). AF, C lost.
; A pattern byte from a pixel byte b: II xor (NTAB(b) and D): paper (bit clear) PP, ink (bit set) II.
colpair:
        ld (V_COL),a
        and 7
        call cindex
        ld e,a
        add a,a
        add a,a
        add a,a
        add a,a
        or e
        ld e,a                  ; E = II
        ld a,(V_COL)
        rrca
        rrca
        rrca
        and 7
        call cindex
        ld d,a
        add a,a
        add a,a
        add a,a
        add a,a
        or d
        xor e
        ld d,a                  ; D = PP xor II
        ret

; colget: A = colour -> D / E as colpair, from the colour cache (CTE / CTD by colour AND 0x7F: flash is not a colour).
; E = 1 (never a nibble pair) marks an entry not yet made. AF, C, HL lost.
colget:
neg_ckey:
        and 0x7F
        ld l,a
        ld h,CTE >> 8
        ld e,(hl)
        ld a,e
        dec a
        jr z,.miss
        inc h
        ld d,(hl)
        ret
.miss:  ld a,l
        push hl
        call colpair
        pop hl
        ld (hl),e
        inc h
        ld (hl),d
        ret

; HALFROW rg, o: the 8 pixels of byte (rg+o) as 4 pattern bytes to port 0x5B (C), colours D / E
        MACRO HALFROW rg, o
        ld l,(rg+o)
        ld h,NTAB >> 8
        ld a,(hl)
        and d
        xor e
        out (c),a
        inc h
        ld a,(hl)
        and d
        xor e
        out (c),a
        inc h
        ld a,(hl)
        and d
        xor e
        out (c),a
        inc h
        ld a,(hl)
        and d
        xor e
        out (c),a
        ENDM
; CLEARROW: 4 see-through pattern bytes (A = 0x88)
        MACRO CLEARROW
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        ENDM

; ula_pair: A = pair j, past the sprite limit: each painted cell of columns 2j, 2j + 1 gets its 8 bytes (the graphic,
; or its CELLS copy once ANDed) and its colour stored on the ULA, the stores the original's drawer makes (0x8624 and
; the empty-cell path). Rare (4 pairs in 75680 frames); the picture is then the original's own.
ula_pair:
        add a,a
        ld c,a
        call ula_cell
        inc c
ula_cell:                       ; C = column
        ld h,PST >> 8
        ld l,c
        ld a,(V_STAMP)
        cp (hl)
        ret nz                  ; not painted this row
        set 5,l
        ld b,(hl)               ; CCOL
        res 5,l
        set 6,l
        ld e,(hl)               ; CPL
        set 5,l
        ld d,(hl)               ; CPH
        ld a,(V_BASE)
        add a,c
        ld l,a
        ld a,(V_PIX)
        ld h,a
        push hl
        DUP 8                   ; (a star the starfield 0x8683 drew here is covered, as a sprite covers it)
        ld a,(de)
        ld (hl),a
        inc de
        inc h
        EDUP
        pop hl
        ld a,h                  ; the attribute: 0x58 + third
        rrca
        rrca
        rrca
        and 3
        or 0x58
        ld h,a
        ld (hl),b
        ret

; emit_pair: A = pair j: the image streamed into the next sprite's pattern slot (back half), attributes at V_ATP.
; IX / IY = the left / right cell's 8 bytes (CPL / CPH).
emit_pair:
        ld (V_PL),a
        ld b,a                  ; B = j
        ld a,(V_N)
neg_max:
        cp MAXSPR
        jr c,ep_ok
        ld hl,V_DROP            ; no sprite left: the pair goes on the ULA as the original stores it
        inc (hl)
        ld a,b
neg_ovf:
        jp ula_pair
ep_ok:  ld c,a                  ; C = n
        ld a,(HLIB_V_DB)        ; the first 256-byte slot of the back half (hlib_db_back)
        add a,a
        add a,c                 ; A = 4-bit image number
        ld d,a
        srl a
        ld e,a                  ; E = 256-byte slot
        ld a,d
        rrca
        and 0x80
        or e
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        push de                 ; D = image, E = slot: for the attributes
        ld a,b
        add a,a
        ld l,a
        ld h,PST >> 8           ; HL = PST(2j)
        ld a,(V_STAMP)
        ld c,a
        ld a,(hl)
        cp c
        jr nz,.ro               ; the left cell not painted: the right one is
        inc l
        ld a,(hl)
        dec l
        cp c
        jr nz,.lo
        set 6,l                 ; both
        ld a,(hl)
        ld ixl,a
        inc l
        ld a,(hl)
        ld iyl,a
        set 5,l
        ld a,(hl)
        ld iyh,a
        dec l
        ld a,(hl)
        ld ixh,a
        ld l,b                  ; CCOL(2j + 1) = 0x20 + 2j + 1
        sla l
        set 5,l
        inc l
        ld a,(hl)
        dec l
        push hl
        call colget             ; the right colours into the other register set
        ld c,0x5B
        exx
        pop hl
        ld a,(hl)
        call colget             ; the left colours in this set
        ld c,0x5B
        call s_both
        exx                     ; the sets as they were (an even number of EXX a pair)
        jr .att
.ro:    inc l                   ; the right only
.lo:    set 6,l                 ; the left only (or the right: L = its column)
        ld a,(hl)
        ld ixl,a
        set 5,l
        ld a,(hl)
        ld ixh,a
        res 6,l                 ; CCOL
        ld a,(hl)
        call colget
        ld c,0x5B
        ld a,(V_PL)
        add a,a
        ld b,a
        ld a,(V_STAMP)          ; left painted? then s_left
        ld l,b
        ld h,PST >> 8
        cp (hl)
        jr nz,.r1
        call s_left
        jr .att
.r1:    call s_right
.att:   pop de
        ld hl,(V_ATP)
        ld a,(V_PL)             ; X = 32 + 16 j
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        ld (hl),a
        inc hl
        ld a,0
        adc a,0
        ld b,a                  ; X bit 8
        ld a,(V_Y)
        ld (hl),a
        inc hl
        ld (hl),b               ; attribute 2: X bit 8
        inc hl
        ld a,e
        or 0xC0                 ; visible, 5-byte form, image bits 5-0 (the 256-byte slot)
        ld (hl),a
        inc hl
        ld a,d
        rrca
        rrca
        and 0x40
        or 0x80                 ; 4-bit image, its half in bit 6
        ld (hl),a
        inc hl
        ld (V_ATP),hl
        ld hl,V_N
        inc (hl)
        ret

; the image, 8 rows of 8 bytes: s_both left (ix+r) in D / E, right (iy+r) in the alternate D / E;
; s_left / s_right: (ix+r) on that side, the other half see-through. C = 0x5B (both sets for s_both). AF, HL lost.
s_both:
ri = 0
        DUP 8
        HALFROW ix, ri
        exx
        HALFROW iy, ri
        exx
ri = ri + 1
        EDUP
        ret
s_left:
ri = 0
        DUP 8
        HALFROW ix, ri
        ld a,0x88
        CLEARROW
ri = ri + 1
        EDUP
        ret
s_right:
ri = 0
        DUP 8
        ld a,0x88
        CLEARROW
        HALFROW ix, ri
ri = ri + 1
        EDUP
        ret

; CTE / CTD: the colour cache (colget), 128 entries used; E = 1: not made yet
        ALIGN 256
CTE:    DS 256,1
CTD:    DS 256,0
; NTAB: 4 pages, page k byte b: the pattern byte k of pixel byte b with 0xF in each nibble whose pixel is paper (bit clear)
NTAB:
tk = 0
        DUP 4
tb = 0
        DUP 256
        db (1 - ((tb >> (7 - 2 * tk)) & 1)) * 0xF0 + (1 - ((tb >> (6 - 2 * tk)) & 1)) * 0x0F
tb = tb + 1
        EDUP
tk = tk + 1
        EDUP
page_end:
        ASSERT page_end <= CELLS

        ORG 0x386E
; ---- CALL render -> CALL e_render: the render, then its figure cells as sprites ----
e_render:
        inc sp                  ; the return address off: the renderer saves SP (self-modified operand), so it
        inc sp                  ; runs with the original's SP; its RET comes back here
        call SITE_LOCAL_RENDER_ENTRY
        ENTER
        HLIB_R_IN
        push ix
        push iy
neg_render:
        call make_sprites
        pop iy
        pop ix
        ld a,R_RENDER
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        jp SITE_LOCAL_RENDER_CALL + 3
; ---- CALL fade (the wipe's first instruction) -> CALL e_wipe: sprites hidden, then the fade ----
e_wipe: ENTER
        HLIB_R_IN
neg_wipe:
        call hide_all_sprites
        ld a,R_WIPE
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        jp SITE_LOCAL_WIPE_FADE
rom_end:


; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld b,16
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0x08       ; 4-bit index 8 see-through (bright black is drawn as 0)
        xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x5B
        ld a,0x88
        ld d,64
.p:     ld b,0
.q:     out (c),a
        djnz .q
        dec d
        jr nz,.p
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, S over L over U
        ret
colours:                        ; RRRGGGBB: the ULA colours, then bright (index 8 is see-through)
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "zyn_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "zyn_page.bin",0,page_end
        SAVEBIN "zyn_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

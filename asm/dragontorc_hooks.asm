; Dragontorc (Hewson, 1985, 48K) - the figures on Layer 2, the scenery on the ULA. Engine nexclash/dragontorc.py,
; facts games/dragontorc.md, sites docs/sites/dragontorc.json (every game address below is a SITE_* name).
;
; One plotter (plotter.entry) draws scenery and figures alike: HL = a slot holding a graphic's address, parts of
; 8-pixel columns ORed into the screen (mode 1) or cleared from it (mode 0). The game never reads the screen but in
; that read-modify-write, and the plot's registers and variables do not depend on what the screen held.
;   h_plot  (CALL sites local.call.*): a slot below local.slots.figures is scenery: the game's plot, as before. A
;           figure's slot: slot 2 is mapped to the figure plane (a 1-bit screen of the figures only, ULA layout, page
;           PLANE_PAGE) and the game's own plot runs there, unchanged, at the caller's speed. Then, at 28 MHz, every
;           byte of the plot's parts is compared with the shown copy (the plane's second 4K): each pixel that changed
;           is written to Layer 2, in the figure's colour (set) or transparent (cleared). So figures cover and erase
;           one another exactly as on the original screen, and the ULA keeps only the scenery.
;   h_clear (screen.clear, the play area cleared on a room change): the plane, its shown copy and Layer 2's play
;           area cleared too.
; The figure cell painter's two stores (local.attr.*) are skipped by plain JPs in the game (no hook code).
; All hooks are in the alt ROM image at ROM_ORG, stateless (the stack only). The game runs with interrupts off;
; the hooks keep the caller's IFF all the same (DI while slot 0 or 2 is remapped).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

L2_PAGE   EQU 32                ; not-address: Next RAM page of Layer 2's first 8K (16K bank 16, NR 0x12)
PLANE_PAGE EQU 38               ; not-address: Next RAM page of the figure plane (4K) and its shown copy (4K)
SLOT2_PAGE EQU 10               ; not-address: slot 2's own page (bank 5's first half)
ROM_PAGE  EQU 0xFF              ; not-address: MMU value for the ROM
TRANSP    EQU 0xE3              ; not-address: Layer 2's transparent colour (NR 0x14 default)
SHOWN_BIT EQU 4                 ; not-address: H bit 4 = the shown copy (plane + 0x1000)
NCOL      EQU 152               ; not-address: entries in coltab (slots local.slots.figures .. + 2 x 152)
DEFCOL    EQU 0xFF              ; not-address: colour of a figure slot past coltab (white)
ROWS_END  EQU 128               ; not-address: the plotter stops at row 128 (thirds 0-1)
ROW_TOP   EQU 16                ; not-address: the play area's first row
COL_FIRST EQU 2                 ; not-address: the first and number of columns the plotter can write
COL_COUNT EQU 28                ; not-address
X_LIMIT   EQU 232               ; not-address: a part at x >= 232 is not drawn (the plotter's own test)
Y_LIMIT   EQU 112               ; not-address: y + dy >= 112 = above the top (the plotter's own test)
CLEAR_ROWS EQU 14               ; not-address: the clear routine's count of character rows (its LD A,14)

        ORG 0x386E

; ---- local.call.* : CALL plotter.entry -> CALL h_plot ---------------------------------------------------------
h_plot: push af
        ld a,l
        sub SITE_LOCAL_SLOTS_FIGURES & 255
        ld a,h
        sbc a,SITE_LOCAL_SLOTS_FIGURES >> 8
neg_all:
        jr nc,hp_fig
        pop af
        jp SITE_PLOTTER_ENTRY           ; scenery: the game's plot on the ULA
hp_fig: pop af
        push hl                         ; [slot]
        push af                         ; [slot][AF in]
        HLIB_IFF_DI
        pop hl                          ; HL = AF in; [slot]
        push af                         ; [slot][IFF]
        push hl                         ; [slot][IFF][AF in]
        ld hl,4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                          ; HL = slot, as the game passed it
        pop af                          ; AF in
neg_map:
        nextreg 0x52,PLANE_PAGE         ; slot 2 = the figure plane
        call SITE_PLOTTER_ENTRY         ; the game's plot into the plane, at the caller's speed
        push af
        push bc
        push de
        push hl                         ; [slot][IFF][AF][BC][DE][HL]
        HLIB_SPEED_IN_SP                ; [...][speed]
        ld hl,12
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                          ; the slot
        call convert
        nextreg 0x50,ROM_PAGE
        nextreg 0x52,SLOT2_PAGE
neg_spd:
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af                          ; the plot's registers; [slot][IFF]
        ex (sp),hl                      ; HL = IFF word; [slot][HL out]
        push af
        push hl
        pop af                          ; P/V = the caller's IFF
        HLIB_IFF_EI
        pop af
        pop hl
        inc sp
        inc sp                          ; the slot dropped
        ret

; convert: HL = the figure's slot; slot 2 = the plane, 28 MHz. Every part's two columns, its rows: changed pixels to
; Layer 2. All registers but SP lost (IX kept).
convert:
        push ix
        push hl
        ld de,-SITE_LOCAL_SLOTS_FIGURES
        add hl,de
        srl h
        rr l
        ld a,h
        or a
        jr nz,cv_def
        ld a,l
        cp NCOL
        jr nc,cv_def
        ld de,coltab
        add hl,de
        ld a,(hl)
        jr cv_col
cv_def: ld a,DEFCOL
cv_col: pop hl
        ld c,a                          ; C = colour
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                          ; HL = the graphic
        ld b,(hl)                       ; parts
        inc hl
        push hl
        pop ix                          ; IX = the first part: dx, dy, rows, the rows' bytes
cv_part:
        push bc
        ld a,(ix+0)
        ld l,a
        rla
        sbc a,a
        ld h,a                          ; HL = dx, signed
        ld de,(SITE_LOCAL_VAR_X)
        add hl,de
        ld a,h
        or a
        jr nz,cv_next                   ; off the area (the plotter's test)
        ld a,l
        cp X_LIMIT
        jr nc,cv_next
        add a,8
        rrca
        rrca
        rrca
        and 31
        ld e,a                          ; E = the part's first column
        ld a,(SITE_LOCAL_VAR_Y)
        add a,(ix+1)
        ld b,(ix+2)                     ; B = rows
        cp Y_LIMIT
        jr c,cv_vis
        add a,b                         ; above the top: the rows below it, if any
        jr nc,cv_next
        jr z,cv_next
        ld b,a
        ld d,ROW_TOP
        jr cv_rows
cv_vis: add a,ROW_TOP
        ld d,a
cv_rows:
        call rows
cv_next:
        ld e,(ix+2)
        ld d,0
        add ix,de
        inc ix
        inc ix
        inc ix
        pop bc
        djnz cv_part
        pop ix
        ret

; rows: D = first row, B = rows, E = column, C = colour. Columns E and E + 1, rows D .. up to 127.
rows:   ld a,d
        cp ROWS_END
        ret nc
        push bc
        push de
        call byte
        inc e
        call byte
        pop de
        pop bc
        inc d
        djnz rows
        ret

; byte: D = row, E = column, C = colour; B, H, L, A lost. A column outside the plotter's reach is skipped.
byte:   ld a,e
        sub COL_FIRST
        cp COL_COUNT
        ret nc
        push de
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a                          ; E = x
        pixelad                         ; HL = the plane byte (slot 2 holds the plane)
        ld a,(hl)
        ld b,a                          ; B = the plane now
        set SHOWN_BIT,h
        xor (hl)                        ; the pixels that changed
        jr z,by_end
neg_shown:
        ld (hl),b                       ; the shown copy follows
        ld h,a                          ; H = changed
        ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,L2_PAGE
        nextreg 0x50,a                  ; slot 0 = Layer 2's 8K holding this row
        ld a,d
        and 31
        ld d,a                          ; DE = the row's first pixel of the byte in slot 0
        ld l,8
by_bit: sla h
        jr nc,by_skip
        ld a,TRANSP
        bit 7,b
        jr z,by_put
neg_col:
        ld a,c
by_put: ld (de),a
by_skip:
        sla b
        inc e
        dec l
        jr nz,by_bit
by_end: pop de
        ret

; ---- screen.clear: JP h_clear (LD A,14 / LD (nn),A done here) -----------------------------------------------------
h_clear:
        push af
        push bc
        push de
        push hl
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x52,PLANE_PAGE
        ld hl,0x4000                    ; not-address: slot 2's window (the plane page)
        ld de,0x4001                    ; not-address: the window plus one (LDIR fill)
        ld bc,0x1FFF                    ; not-address: a page's size - 1
        ld (hl),0
        ldir
        nextreg 0x50,L2_PAGE            ; rows 16-31: the first page's second half
        ld hl,0x1000                    ; not-address: row 16 in slot 0
        ld de,0x1001                    ; not-address
        ld bc,0x0FFF                    ; not-address
        ld (hl),TRANSP
        ldir
        ld a,L2_PAGE+1
cl_pg:  nextreg 0x50,a                  ; rows 32-127: three whole pages
        ld hl,0                         ; not-address: slot 0
        ld de,1                         ; not-address
        ld bc,0x1FFF                    ; not-address
neg_clear:
        ld (hl),TRANSP
        ldir
        inc a
        cp L2_PAGE+4
        jr nz,cl_pg
        nextreg 0x50,ROM_PAGE
        nextreg 0x52,SLOT2_PAGE
        HLIB_SPEED_OUT_SP
        pop af
        HLIB_IFF_EI
        pop hl
        pop de
        pop bc
        pop af
        ld a,CLEAR_ROWS                 ; the displaced LD A,14 / LD (nn),A
        ld (SITE_LOCAL_VAR_COUNT),a
        jp SITE_LOCAL_CLEAR_BODY

; colour per figure slot, (slot - local.slots.figures) / 2: one colour per kind of figure (games/dragontorc.md).
; White by default; the kinds the recording shows are set below (ORG back into the table).
coltab: BLOCK NCOL,DEFCOL
coltab_end:
        ORG coltab+12
        DB 0x1F,0x1F                    ; 97E9 97EB: the projected soul, bright cyan
        ORG coltab+16
        DB 0x1F,0xE7                    ; 97F1: the disc under Maroc, bright cyan; 97F3: the orb, bright magenta
        ORG coltab+40
        DB 0x1C,0x1C                    ; 9821 9823: the question mark, the shield: bright green
        ORG coltab+43
        DB 0x1F,0x1F                    ; 9827 9829: Maroc's bolt, bright cyan
        ORG coltab+62
        DB 0xE0,0xE0,0x1C,0x1C          ; 984D 984F: the fire, bright red; 9851 9853: the goblin, bright green
        ORG coltab+109
        DB 0xFC,0xFC,0xFC,0xFC          ; 98AB-98B1: the sparks, bright yellow
        ORG coltab+146
        DB 0xE7,0xE7,0xE7,0xE7,0xE7,0xE7        ; 98F5-98FF: the servant (archer), bright magenta
        ORG coltab_end
rom_end:

; ---- setup (the stub calls it once): Layer 2 on, above the ULA, sprites off -------------------------------------
        ORG 0xD000                      ; not-address: the stub bank's setup code (stub_extra)
setup:  nextreg 0x12,L2_PAGE/2          ; Layer 2's first 16K bank
        nextreg 0x14,TRANSP             ; global transparency
        nextreg 0x15,0x00               ; S L U priority, sprites off, no low-res
        nextreg 0x16,0                  ; Layer 2 scroll 0
        nextreg 0x17,0
        nextreg 0x18,0                  ; Layer 2 clip window: the whole screen
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x70,0                  ; 256 x 192, 8-bit
        nextreg 0x43,0                  ; first palettes active
        ld bc,0x123B                    ; not-address: Layer 2 port
        ld a,2                          ; not-address: visible, no memory mapping
        out (c),a
        ret
setup_end:

        SAVEBIN "dt_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dt_setup.bin",setup,setup_end-setup

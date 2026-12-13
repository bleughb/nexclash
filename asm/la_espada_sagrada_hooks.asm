; La Espada Sagrada (48K) - every figure of the entity loop as 16 x 16 hardware sprites (tiles) instead of a masked blit
; into the back buffer. Facts: games/la_espada_sagrada.md; sites: docs/sites/la_espada_sagrada.json.
;
; The update walks two record lists and CALLs ONE plotter per figure (SITE_LOCAL_PLOTTER_CALL). The hook there notes the
; figure (x, y, mirror flag, colour, tile list of its image) in a list instead of plotting it (no pixels, no attribute
; paint, no dirty marks); an image the table does not know, a 17th figure or more than NTILEMAX tiles run the game's own
; plotter. The interrupt body commits the finished update (CALL h_commit just before the HUD): the figures' 16 x 16
; tiles become sprites 0.., each tile's 256-byte row (two tiles) is looked up in the pattern cache of the shared hook
; library (hlib_pc_upload: a miss uploads it from the Next page at slot 0, a hit costs nothing); a slot shown by this
; or the previous commit is never overwritten. Window and text calls hide every sprite first.
; The hooks, the lists and the tables live in a RAM page over slot 1 (0x2000-0x3FFF) the game never reads.

        DEVICE ZXSPECTRUMNEXT

NFIG    EQU 16                  ; not-address: figures the list holds
NTILEMAX EQU 28                 ; not-address: tiles (sprites) per commit; 28 + the previous 28 never fill the 64 slots
NIMG    EQU 150                 ; not-address: images in the table
NPAIR   EQU 144                 ; not-address: tile pairs (256-byte rows) of pattern data
PAT_PAGE0 EQU 26                ; not-address: first Next 8K page of the pattern data (bank 13 = pages 26, 27)

V_N     EQU 0x2000              ; not-address: hook RAM in the slot 1 page: figures in the list
V_TILES EQU 0x2001              ; not-address: tiles noted
V_PREV  EQU 0x2002              ; not-address: sprites shown by the last commit
V_SER   EQU 0x2003              ; not-address: commit serial (cache ages)
V_SPR   EQU 0x2004              ; not-address: commit: next sprite number
V_MAP   EQU 0x2005              ; not-address: commit: 1 once a data page is mapped at slot 0
V_LEFT  EQU 0x2006              ; not-address: commit: figures left
V_TLEFT EQU 0x2007              ; not-address: commit: tiles left of this figure
V_OFF   EQU 0x2008              ; not-address: commit: palette offset of this figure
V_MIR   EQU 0x2009              ; not-address: commit: 8 = X mirror
V_X8    EQU 0x200A              ; not-address: commit: sprite X bit 8
V_SX    EQU 0x200B              ; not-address: commit: sprite X low byte
V_SY    EQU 0x200C              ; not-address: commit: sprite Y low byte
V_SLOT  EQU 0x200D              ; not-address: commit: cache slot of the tile
V_HALF  EQU 0x200E              ; not-address: commit: 0/1 tile of the pair
V_PAIR  EQU 0x200F              ; not-address: commit: pair number
V_HL    EQU 0x2010              ; not-address: plot: HL at the call (2)
V_BC    EQU 0x2012              ; not-address: plot: BC at the call (2)
V_DE    EQU 0x2014              ; not-address: plot: DE at the call (2)
V_ALT   EQU 0x2016              ; not-address: plot: BC' at the call (2)
V_LP    EQU 0x2018              ; not-address: commit: list pointer (2)
V_TP    EQU 0x201A              ; not-address: commit: tile pointer (2)
V_XB    EQU 0x201C              ; not-address: commit: sprite X of tile column 0 (2)
V_XD    EQU 0x201E              ; not-address: commit: X step per tile column (2)
V_YB    EQU 0x2020              ; not-address: commit: sprite Y of tile row 0 (2)
V_IMG   EQU 0x2022              ; not-address: plot: image index
V_HALFP EQU 0x2023              ; not-address: commit: pair/half scratch
LIST    EQU 0x2080              ; not-address: NFIG entries of 8: +0 x, +1 y, +2 flag, +3 palette offset, +4/5 tile list, +6 width cells
HLIB_PCACHE EQU 0x2100          ; not-address: the cache keys (128, 256-aligned)
STAMP   EQU 0x2180              ; not-address: per slot: the serial of its last use (64)
PAIROF  EQU 0x21C0              ; not-address: per slot: the pair it holds, 0xFF none (64)
SLOTOF  EQU 0x2200              ; not-address: per pair: its slot, 0xFF none (256)
IMG_LO  EQU 0x2300              ; not-address: image pointer low (NIMG)
IMG_HI  EQU 0x2400              ; not-address: image pointer high
IMG_C   EQU 0x2500              ; not-address: image width in cells
IMG_B   EQU 0x2600              ; not-address: image rows
TLP_LO  EQU 0x2700              ; not-address: tile list address low
TLP_HI  EQU 0x2800              ; not-address: tile list address high
TLISTS  EQU 0x2900              ; not-address: per image: count, then (i, j, pair, half) per tile

        ORG 0x3000

code_start:
; ---- SITE_LOCAL_PLOTTER_CALL: CALL plotter -> CALL h_plot (DE y:x, BC rows:width, HL image, BC' flag:attr) ------------
h_plot: ld (V_HL),hl
        ld (V_BC),bc
        ld (V_DE),de
        exx
        ld (V_ALT),bc
        exx
        ld a,(V_N)
        cp NFIG
        jp nc,p_orig
        ld a,(V_HL)
        ld hl,IMG_LO
        ld bc,NIMG
p_s:    cpir
        jp nz,p_orig
        dec l                   ; HL = the candidate's index in IMG_LO (H = its page)
        ld a,(V_HL+1)
        ld h,high IMG_HI
        cp (hl)
        jr nz,p_nx
        ld a,(V_BC)             ; width
        ld h,high IMG_C
        cp (hl)
        jr nz,p_nx
        ld a,(V_BC+1)           ; rows
        ld h,high IMG_B
        cp (hl)
        jr z,p_found
p_nx:   inc l
        ld a,NIMG
        sub l
        jp z,p_orig
        ld c,a
        ld b,0
        ld h,high IMG_LO
        ld a,(V_HL)
        jr p_s
p_found:
        ld h,high TLP_LO
        ld e,(hl)
        ld h,high TLP_HI
        ld d,(hl)               ; DE = its tile list
        ld a,(de)               ; tiles
        ld hl,V_TILES
        add a,(hl)
neg_cap: cp NTILEMAX + 1
        jp nc,p_orig
        ld (hl),a
        ld a,(V_N)
        add a,a
        add a,a
        add a,a
        add a,LIST & 0xFF
        ld l,a
        ld h,LIST >> 8
        ld a,(V_DE)             ; x
        ld (hl),a
        inc hl
        ld a,(V_DE+1)           ; y
        ld (hl),a
        inc hl
        ld a,(V_ALT+1)          ; flag
        ld (hl),a
        inc hl
        ld a,(V_ALT)            ; attribute: ink + bright -> palette offset, 13 (bright cyan) when none
        ld b,a
        and 7
        ld c,a
        ld a,b
        and 0x40
        rrca
        rrca
        rrca
        or c
        jr z,p_cy
        cp 8
        jr nz,p_col
p_cy:   ld a,13
p_col:  ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(V_BC)
        ld (hl),a
        ld hl,V_N
        inc (hl)
        ret
p_orig: ld hl,(V_HL)
        ld bc,(V_BC)
        ld de,(V_DE)
        jp SITE_PLOTTER_ENTRY

; ---- SITE_LOCAL_COMMIT_CALL: CALL HUD -> CALL h_commit (continues into the HUD) -----------------------------------
h_commit:
        push af
        push bc
        push de
        push hl
        ld hl,V_SER
        inc (hl)
        xor a
        ld (V_SPR),a
        ld (V_MAP),a
        ld a,(V_N)
        or a
        jp z,c_done
        ld (V_LEFT),a
        ld hl,LIST
        ld (V_LP),hl
c_fig:  ld hl,(V_LP)
        ld e,(hl)               ; x (signed half cells)
        inc hl
        ld d,(hl)               ; y (signed rows)
        inc hl
        ld b,(hl)               ; flag
        inc hl
        ld a,(hl)               ; palette offset
        inc hl
        ld (V_OFF),a
        ld a,(hl)
        inc hl
        ld (V_TP),a
        ld a,(hl)
        inc hl
        ld (V_TP+1),a
        ld c,(hl)               ; width cells
        inc hl
        inc hl
        ld (V_LP),hl
        ld a,d                  ; Y of tile row 0 = signed y + 32 (sprite coordinates)
        ld l,a
        ld h,0
        push bc
neg_y:   ld bc,32
        add hl,bc
        pop bc
        cp 160
        jr c,c_y1
        dec h                   ; y >= 160 is negative (y - 256)
c_y1:   ld (V_YB),hl
        ld a,e                  ; X of column 0 = 4 * signed x + 16 + 32
        add a,a
        sbc a,a
        ld h,a
        ld l,e
        add hl,hl
        add hl,hl
neg_x:   ld de,48
        add hl,de
        ld a,b
        or a
        jr z,c_nm
        ld a,c                  ; mirrored: X of column i = X0 + 8 * width - 16 - 16 * i
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,-16
        add hl,de
        ld (V_XD),de
neg_mir:
        ld a,8
        jr c_mx
c_nm:   ld de,16
        ld (V_XD),de
        xor a
c_mx:   ld (V_MIR),a
        ld (V_XB),hl
        ld hl,(V_TP)
        ld a,(hl)
        inc hl
        ld (V_TP),hl
        or a
        jp z,c_fnext
        ld (V_TLEFT),a
c_tile: ld hl,(V_TP)            ; one tile: i, j, pair, half
        ld b,(hl)               ; i
        inc hl
        ld c,(hl)               ; j
        inc hl
        ld a,(hl)
        ld (V_PAIR),a
        inc hl
        ld a,(hl)
        ld (V_HALF),a
        inc hl
        ld (V_TP),hl
        ld hl,(V_XB)
        ld de,(V_XD)
        ld a,b
        or a
        jr z,c_x0
c_xl:   add hl,de
        djnz c_xl
c_x0:   ld a,h                  ; sprite X must be 33..271 (the tile's left edge 1..239)
        or a
        jr z,c_xlo
        dec a
        jp nz,c_skip
        ld a,l
        cp 16
        jp nc,c_skip
        ld a,1
        jr c_xok
c_xlo:  ld a,l
        cp 33
        jp c,c_skip
        xor a
c_xok:  ld (V_X8),a
        ld a,l
        ld (V_SX),a
        ld hl,(V_YB)
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld a,h                  ; sprite Y must be 17..191
        or a
        jp nz,c_skip
        ld a,l
        cp 17
        jp c,c_skip
        cp 192
        jp nc,c_skip
        ld (V_SY),a
        call h_slot             ; A = the pattern slot of the pair, 0xFF none
        cp 0xFF
        jp z,c_skip
        ld c,a
        ld a,(V_SPR)
        nextreg 0x34,a
        ld a,(V_SX)
        nextreg 0x35,a
        ld a,(V_SY)
        nextreg 0x36,a
        ld a,(V_OFF)
        swapnib
        ld b,a
        ld a,(V_MIR)
        or b
        ld b,a
        ld a,(V_X8)
        or b
        nextreg 0x37,a
        ld a,c
        or 0xC0
        nextreg 0x38,a
        ld a,(V_HALF)
        or a
        ld a,0x80
        jr z,c_h0
        ld a,0xC0
c_h0:   nextreg 0x39,a
        ld hl,V_SPR
        inc (hl)
c_skip: ld hl,V_TLEFT
        dec (hl)
        jp nz,c_tile
c_fnext:
        ld hl,V_LEFT
        dec (hl)
        jp nz,c_fig
c_done: ld a,(V_MAP)
        or a
        jr z,c_nomap
        nextreg 0x50,0xFF       ; the ROM back at slot 0
c_nomap:
        ld a,(V_SPR)
        ld e,a
        ld a,(V_PREV)
        ld b,a
        ld a,e
        ld (V_PREV),a
        ld a,b
        sub e
        jr z,c_out
        jr c,c_out
        ld b,a
        ld c,e
c_h1:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz c_h1
c_out:  xor a
        ld (V_N),a
        ld (V_TILES),a
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_HUD_ENTRY

; ---- h_slot: the pattern slot holding pair (V_PAIR), uploading the pair on a miss; A = slot or 0xFF; marks it used ----
h_slot: ld a,(V_PAIR)
        ld l,a
        ld h,high SLOTOF
        ld a,(hl)
        cp 0xFF
        jr nz,s_use
        ld hl,STAMP             ; a miss: the oldest slot not used by this or the last commit (age >= 2)
        ld b,64
neg_age: ld c,1
        ld d,0xFF
        ld a,(V_SER)
        ld e,a
s_l:    ld a,e
        sub (hl)
        cp c
        jr c,s_n
        jr z,s_n
        ld c,a
        ld a,l
        and 63
        ld d,a
s_n:    inc l
        djnz s_l
        ld a,d
        cp 0xFF
        ret z                   ; none free: the tile is not drawn
        ld (V_SLOT),a
        ld l,a
        ld h,high PAIROF
        set 7,l
        set 6,l
        ld a,(hl)               ; the pair it held
        cp 0xFF
        jr z,s_np
        push hl
        ld l,a
        ld h,high SLOTOF
neg_inv: ld (hl),0xFF            ; no longer resident
        pop hl
s_np:   ld a,(V_PAIR)
        ld (hl),a
        ld l,a
        ld h,high SLOTOF
        ld a,(V_SLOT)
        ld (hl),a
        ld a,1
        ld (V_MAP),a
        ld a,(V_PAIR)           ; source: page PAT_PAGE0 + pair / 32 at slot 0, offset (pair mod 32) * 256
        rlca
        rlca
        rlca
        and 7
        add a,PAT_PAGE0
        nextreg 0x50,a
        ld a,(V_PAIR)
        and 31
        ld h,a
        ld l,0
        ld a,(V_PAIR)
        ld d,a                  ; key = 1 | pair << 8 (never 0)
        ld e,1
        ld a,(V_SLOT)
        call hlib_pc_upload
        ld a,(V_SLOT)
s_use:  ld e,a                  ; mark the slot used by this commit
        ld l,a
        set 7,l
        ld h,high STAMP
        ld a,(V_SER)
        ld (hl),a
        ld a,e
        ret

; ---- hide every sprite: the window / text hooks ----------------------------------------------------------------
hide_all:
        ld a,(V_PREV)
        or a
        jr z,h_z
        ld b,a
        ld c,0
h_h:    ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz h_h
h_z:    xor a
        ld (V_PREV),a
        ld (V_N),a
        ld (V_TILES),a
        ret

h_clear:
        push af
        push bc
        call hide_all
        pop bc
        pop af
        jp SITE_LOCAL_WINDOW_CLEAR

h_text: push af
        push bc
        call hide_all
        pop bc
        pop af
        jp SITE_LOCAL_WINDOW_TEXT

        DEFINE HLIB_CPU_ONLY
        DEFINE HLIB_PC_OTIR
        INCLUDE "lib/hlib_pcache.asm"

code_end:
        ASSERT code_end <= 0x3F00
        ASSERT (HLIB_PCACHE & 255) == 0 && STAMP == HLIB_PCACHE + 128 && PAIROF == STAMP + 64 && SLOTOF == PAIROF + 64
        ASSERT NIMG <= 255 && NPAIR <= 255 && LIST + 8 * NFIG <= HLIB_PCACHE

        SAVEBIN "le_page.bin", code_start, code_end - code_start

; ---- the stub's set-up (stub_extra at 0xD000, CALLed once before the game starts) ----
        ORG 0xD000  ; not-address: the setup routine origin, in the loader stub
setup_start:
; palette offset n (ink n & 7, bright n & 8): index 1 = its colour, index 2 = black (the figure's silhouette); sprites
; clipped to the play window (x 16..239, y 0..159), all hidden, visible layer on.
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours
        ld d,0
sp_c:   ld a,d
        swapnib
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        ld a,d
        swapnib
        add a,2
        nextreg 0x40,a
        nextreg 0x41,0
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,sp_c
        nextreg 0x4B,0
        nextreg 0x1C,2          ; reset the sprite clip index, then x1 x2 y1 y2
        nextreg 0x19,16
neg_clip: nextreg 0x19,239
        nextreg 0x19,0
        nextreg 0x19,159
        xor a
sp_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,sp_h
        nextreg 0x15,0x01       ; sprites visible, SLU order
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; normal black .. white
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF      ; bright
setup_end:
        SAVEBIN "le_setup.bin", setup_start, setup_end - setup_start

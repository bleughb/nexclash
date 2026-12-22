; Hudson Hawk (Ocean 1991, 128K) - the plot core's figures (Hawk, guards, dogs, items) as hardware sprites over the
; game's own double-buffered screen. Engine nexclash/hudson_hawk.py, facts games/hudson_hawk.md, sites
; docs/sites/hudson_hawk.json (every game address below is a SITE_* name).
;
; Each pass the game flips the shown screen (7FFD bit 3), copies the clean play-area buffer into the screen not on
; show and masks every figure into it with one plot core: the core pre-shifts the figure into a (mask, graphic) pair
; buffer, pages bank 7 and stores (screen AND mask) OR graphic, or the same mirrored through a byte-reverse table.
;   e_plot   (core, after the pair buffer is built): the figure's ready patterns (16 x 16, 4-bit, built once from the
;            game's graphics: 1 = the black lines, 2 = the body in the figure type's one fixed colour, 3 = the 1-pixel
;            outline, 0 = transparent) go into the half of the sprites no one sees, each sprite placed at the figure's
;            screen place but not shown; the palette offset is the type's colour, never the screen cell it stands in
;            (owner 2026-12-22); the mirror path sets X mirror.
;   e_commit (the screen flip): the sprites made since the last flip are shown, the half shown before is hidden.
; The two screen stores become LD A,(DE) (same length, same 7 T, a read of the same byte; A is reloaded before use).
; No state page: the hooks keep 24 bytes in game RAM no code touches (local.hook.state). Interrupts stay on: the game's
; IM 2 handler pages 7FFD, which maps the ROM over slots 0 and 1, so the hooks live in alt ROM image 1 and the pattern
; page in slot 0 is checked after each copy (tile). Hooks run at 28 MHz and give the
; caller's speed back; R is handed back as the original leaves it (the game reads R at 0xA1D0).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STV       EQU SITE_LOCAL_HOOK_STATE             ; 24 bytes of hook RAM (zero at start, written by the build)
HLIB_V_R  EQU STV + 0                           ; 3 bytes: R at entry, R to set, A saved
V_N       EQU STV + 3                           ; sprites made since the last flip
V_HALF    EQU STV + 4                           ; first sprite / pattern number of the half no one sees (0 or 64)
V_OLD     EQU STV + 5                           ; sprites the last flip showed (in the other half)
V_BAD     EQU STV + 6                           ; tiles dropped (no room in the half; the verifier fails on it)
V_A2      EQU STV + 7                           ; this figure's sprite attribute 2 (palette offset, X mirror)
V_END     EQU STV + 8                           ; 2 bytes: the byte past the figure's graphic
V_PG      EQU STV + 10                          ; its patterns' 8K page
V_SRC     EQU STV + 11                          ; 2 bytes: the pattern's offset in the page
V_X0      EQU STV + 13                          ; 2 bytes: the first tile's sprite x
V_XC      EQU STV + 15                          ; 2 bytes: this tile's
V_YC      EQU STV + 17                          ; 2 bytes: this tile row's sprite y
V_TW      EQU STV + 19                          ; tiles across
V_TX      EQU STV + 20                          ; tiles left in the row
V_TH      EQU STV + 21                          ; tile rows left
V_MIR     EQU STV + 22                          ; 1 = mirror path
NIMG      EQU 192                               ; not-address: image records (unused ones zero)
RECLEN    EQU 9                                 ; not-address: bytes an image record
PATLEN    EQU 128                               ; not-address: bytes a 16 x 16 4-bit pattern
MAGIC     EQU 0x5A                              ; not-address: the first byte of every pattern page
COL_LINE  EQU 0xB6                              ; not-address: the outline's one colour, dark white (Spectrum white, not bright): change it here
HALF      EQU 64                                ; not-address: sprites a half
DELTA_P   EQU 122                               ; not-address: R correction e_plot (O 2, E 4, N 4)
DELTA_C   EQU 122                               ; not-address: R correction e_commit (O 1, E 4, N 3)
DELTA_H   EQU 123                               ; not-address: R correction e_hide (O 2, E 4, N 3)
DELTA_K   EQU 122                               ; not-address: R correction e_skip (O the loop's, added at run time; E 4, N 2)
K_MIR     EQU STV + 10                          ; e_skip scratch (the plot's own scratch is free by then): 1 = mirror loop
K_B       EQU STV + 11                          ; pairs a row
K_C       EQU STV + 12                          ; rows (0 = 256)
K_DE      EQU STV + 13                          ; 2 bytes: the first row's screen byte
K_HL      EQU STV + 15                          ; 2 bytes: the pairs, then the byte past them
K_RM      EQU STV + 17                          ; M1s a row
K_J       EQU STV + 18                          ; the row's last pair in columns 4-27 (0xFF: none)
K_LDE     EQU STV + 19                          ; 2 bytes: the last row's screen byte

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- plot core, pair buffer built and bank 7 paged: make the figure's sprites (not shown yet) -------------------------
; Stack at entry: the core's AF (carry = mirror), DE (D = top row, signed; E = x pixel), the caller's return. HL = the
; byte past the figure's graphic in bank 4 or 6 (the core's own pointer, kept by bank.select): with the rows it names
; the image, and t_rec says where its ready patterns are, how they stand to the figure's box and its one fixed colour.
e_plot: HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP                        ; stack: speed, HL, DE, BC, AF, core AF, core DE
        ld (V_END),hl
        ; the image: its end address's low byte in t_low, then the high byte and the rows in t_rec
        ld a,l
        ld hl,t_low
        ld bc,NIMG
.find:  cpir
        jp nz,.miss
        push hl
        push bc
        ld e,l                                  ; t_low is a page: the index + 1 (NIMG below 256)
        dec e
        ld d,RECLEN
        mul d,e
        ld hl,t_rec
        add hl,de
        ld a,(V_END + 1)
        cp (hl)
        jr nz,.not
        inc hl
        ld a,(SITE_LOCAL_PLOT_PAIRS + 1)
        cp (hl)
        jr z,.got
.not:   pop bc
        pop hl
        ld a,b
        or c
        jp z,.miss
        ld a,(V_END)
        jr .find
.got:   inc hl
        pop bc
        pop bc
        ld a,(hl)
        ld (V_PG),a                             ; the patterns' 8K page
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (V_SRC),de                           ; their offset in it
        ld c,(hl)                               ; the first tile's x to the figure's box (signed)
        inc hl
        ld b,(hl)                               ; ... its y
        inc hl
        ld a,(hl)                               ; tiles down * 16 + tiles across
        inc hl
        ld e,a
        and 15
        ld (V_TW),a
        ld a,e
        swapnib
        and 15
        ld (V_TH),a
        ld a,(hl)
        ld (V_A2),a                             ; the palette offset: the figure's one fixed colour
        ld hl,10
        add hl,sp
        ld a,(hl)                               ; the core's F: carry = mirror
        and 1
        ld (V_MIR),a
        inc hl
        inc hl
        ld e,(hl)                               ; x pixel
        inc hl
        ld a,(hl)                               ; top row (signed)
        ld l,a
        rla
        sbc a,a
        ld h,a
        ld a,b                                  ; + the tile's y (signed) + 32
        rla
        sbc a,a
        ld d,a
        ld a,b
        push de
        ld e,a
        add hl,de
        add hl,32
        ld (V_YC),hl
        pop de
        ld a,c                                  ; BC = the tile's x (signed)
        rla
        sbc a,a
        ld b,a
        ld l,e
        ld h,0                                  ; the x pixel
        ld a,(V_MIR)
        or a
        jr nz,.mx
        add hl,bc                               ; normal: x + dx + 32, tiles to the right
        add hl,32
        jr .sx
.mx:    sbc hl,bc                               ; mirror (carry clear): x - dx - 15 + 32, tiles to the left
        add hl,17
        ld a,(V_A2)
        or 8                                    ; X mirror
        ld (V_A2),a
.sx:    ld (V_X0),hl
.ty:    ld hl,(V_X0)
        ld (V_XC),hl
        ld a,(V_TW)
        ld (V_TX),a
.tx:    ld a,(V_N)
        cp HALF
        jr c,.room
        ld hl,V_BAD
        inc (hl)
        jr .next
.room:  call tile
.next:  ld hl,(V_SRC)
        add hl,PATLEN
        ld (V_SRC),hl
        ld hl,(V_XC)
        ld a,(V_MIR)
        or a
        jr nz,.xl
        add hl,16
        jr .xs
.xl:    add hl,-16
.xs:    ld (V_XC),hl
        ld hl,V_TX
        dec (hl)
        jr nz,.tx
        ld hl,(V_YC)
        add hl,16
        ld (V_YC),hl
        ld hl,V_TH
        dec (hl)
        jr nz,.ty
        nextreg 0x50,0xFF                       ; slot 0 is the ROM's again
.done:  HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_P
        call hlib_r_set
        pop af
        HLIB_R_OUT
        pop af                                  ; the displaced POP AF / LD HL,pairs
        ld hl,SITE_LOCAL_PLOT_PAIRS
        jp SITE_LOCAL_PLOT_READY + 4
.miss:  ld hl,V_BAD                             ; no such image: nothing drawn, the verifier fails on it
        inc (hl)
        jr .done

; tile: the pattern at V_SRC of page V_PG into pattern / sprite V_HALF + V_N, its attributes set with the sprite not
; shown. The page stands in slot 0 while it is copied. The game's IM 2 handler writes 7FFD, which maps the ROM back over
; slot 0: each pattern is sent again when the page's first byte (MAGIC, 0xF3 in the ROM) is gone after the copy, so
; interrupts stay on. AF, BC, DE, HL lost.
tile:   ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        add a,e
        ld e,a                                  ; E = the sprite and pattern number
        ld hl,V_N
        inc (hl)
        srl a
        jr nc,.p0
        or 0x80                                 ; odd: the 4-bit pattern's upper 128 bytes of the slot
.p0:    ld d,a
.again: ld a,(V_PG)
        nextreg 0x50,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),d
        ld hl,(V_SRC)
        ld bc,PATLEN * 256 + 0x5B
        otir
        ld a,(0)                                ; not-address: slot 0's first byte
        cp MAGIC
        jr nz,.again                            ; an interrupt took the page away: this pattern again
        ld a,e
        nextreg 0x34,a                          ; the sprite whose attributes follow
        ld hl,(V_XC)
        ld a,l
        nextreg 0x35,a
        ld a,(V_YC)
        nextreg 0x36,a
        ld a,h
        and 1
        ld b,a
        ld a,(V_A2)
        or b
        nextreg 0x37,a
        ld a,e
        srl a
        or 0x40                                 ; 5-byte form, not shown
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca                                    ; N6 in bit 6
        or 0x80                                 ; 4-bit pattern
        ld b,a
        ld a,(V_YC + 1)
        and 1
        or b
        nextreg 0x39,a
        ret

; ---- the screen flip: show this pass's sprites, hide the last pass's --------------------------------------------------
e_commit:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        or a
        jr z,.nn
        ld b,a
.sh:    ld a,e
        nextreg 0x34,a
        srl a
        or 0xC0                                 ; shown, 5-byte form
        nextreg 0x38,a
        inc e
        djnz .sh
.nn:    ld a,(V_HALF)
        xor HALF
        ld e,a                                  ; the half shown so far
        ld a,(V_OLD)
        or a
        jr z,.no
        ld b,a
.hd:    ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz .hd
.no:    ld a,(V_N)
        ld (V_OLD),a
        xor a
        ld (V_N),a
        ld a,(V_HALF)
        xor HALF
        ld (V_HALF),a
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_C
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ld a,(SITE_LOCAL_SCREEN_SHOWN)          ; the displaced LD A,(shown)
        jp SITE_LOCAL_FLIP_ENTRY + 3
; ---- a wipe starts (room change, death): hide the shown sprites, drop the ones not shown yet ------------------------
; The wipe copies the shown screen to the hidden one and wipes them row by row with no flip; the next flip shows a
; screen the figures were wiped from, so nothing made before the wipe is shown again.
e_hide:
hide_sprites:                                   ; every shown sprite off at a wipe
        HLIB_R_IN
        push af
        push bc
        push de
        HLIB_SPEED_IN_SP
        ld a,(V_HALF)
        xor HALF
        ld e,a                                  ; the half on show
        ld a,(V_OLD)
        or a
        jr z,.no
        ld b,a
.hd:    ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz .hd
.no:    xor a
        ld (V_OLD),a
        ld (V_N),a
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        ld a,DELTA_H
        call hlib_r_set
        pop af
        push hl
        ld hl,SITE_LOCAL_WIPE_ENTRY + 5         ; the CALL's return: the wipe goes on there
        ex (sp),hl
        HLIB_R_OUT
        ld a,7                                  ; the displaced LD A,7 / CALL bank.select
        jp SITE_LOCAL_BANK_SELECT

; ---- the core's store loop, its stores now reads: skipped, the state it leaves set at once -------------------------
; e_skip at the normal loop (JP over PUSH DE / PUSH BC / LD A,E), e_skipm at the mirror loop (the same three bytes).
; In: B = pairs a row, C = rows (0 = 256), DE = the first row's screen byte, HL = the pairs. Out, as the loop leaves
; them at its RET: HL past the pairs, B kept, C 0, the last row step run here (DE, A, F as the loop's), the last
; row's DE and BC (pairs, 1) in the two stack words the loop pushed, (mirror) E' = reversed mask AND screen byte and
; L' = graphic of the last pair it masked; R advanced by the loop's M1 count. The loop's time pays for the plot hook,
; and a pad at the caller's speed (rows x the row's M1s / 8 turns of 34 T, most of what the plot hook saves on
; average) keeps the game near the original's pace instead of running fast.
e_skip: HLIB_R_IN
        ld a,0
        jr e_sk
e_skipm:
        HLIB_R_IN
        ld a,1
e_sk:   ld (K_MIR),a
        ld a,b
        ld (K_B),a
        ld a,c
        ld (K_C),a
        ld (K_DE),de
        ld (K_HL),hl
        HLIB_SPEED_IN_SP                        ; A, BC lost
        ; one row's M1s: 10, and each pair's: below column 4 8, from column 28 10, in 4-27 15 (mirror 29)
        ld a,(K_MIR)
        or a
        ld c,15
        jr z,.cw
        ld c,29
.cw:    ld d,10
        ld e,0xFF                               ; the last pair in the window: none yet
        ld a,(K_DE)
        ld h,a                                  ; the pair's screen column byte (E)
        ld l,0                                  ; pair index
        ld a,(K_B)
        ld b,a
.pr:    ld a,h
        and 31
        cp 4
        jr c,.lo
        cp 28
        jr nc,.hi
        ld e,l
        ld a,c
        jr .ad
.lo:    ld a,8
        jr .ad
.hi:    ld a,10
.ad:    add a,d
        ld d,a
        inc l
        ld a,(K_MIR)
        or a
        jr nz,.dm
        inc h
        jr .pn
.dm:    dec h
.pn:    djnz .pr
        ld a,d
        ld (K_RM),a
        ld a,e
        ld (K_J),a
        ; the rows: their M1s (mod 256) in B, the row step as the loop's (+4 at a cell row, +3 more inside a third)
        ld de,(K_DE)
        ld a,(K_C)
        ld c,a
        ld b,0
.rw:    ld (K_LDE),de
        ld a,(K_RM)
        add a,b
        ld b,a
        inc d
        ld a,d
        and 7
        jr nz,.rn
        ld a,b
        add a,4
        ld b,a
        ld a,e
        add a,32
        ld e,a
        jr c,.rn
        ld a,b
        add a,3
        ld b,a
        ld a,d
        sub 8
        ld d,a
.rn:    dec c
        jr nz,.rw
        ld a,DELTA_K
        call hlib_r_set
        ld a,b
        call hlib_r_add
        ; the pad: rows x M1s a row / 8 (rows 0 = 256)
        ld a,(K_RM)
        ld d,a
        ld e,0
        ld a,(K_C)
        or a
        jr z,.p0
        ld e,a
        mul d,e
.p0:    ld b,3
.p6:    srl d
        rr e
        djnz .p6
        ld (K_DE),de                            ; the pad's turns (the first row's DE is no longer read)
        ; past the pairs: + 2 * pairs * rows (rows 0 = 256)
        ld a,(K_B)
        ld d,a
        ld e,0
        ld a,(K_C)
        or a
        jr z,.m0
        ld e,a
        mul d,e
.m0:    ex de,hl
        add hl,hl
        ld de,(K_HL)
        add hl,de
        ld (K_HL),hl
        ld a,(K_MIR)
        or a
        jr z,.nm
        ld a,(K_J)
        inc a
        jr z,.nm                                ; no pair in the window: E' and L' as they were
        dec a
        ld c,a                                  ; the pair index j
        ld a,(K_B)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        sbc hl,de                               ; the last row's first pair
        ld a,c
        add hl,a
        add hl,a                                ; its pair j
        ld e,(hl)                               ; the AND mask
        inc hl
        ld b,(hl)                               ; the graphic
        ld hl,(K_LDE)
        ld a,l
        sub c
        ld l,a                                  ; the mirror loop's column goes down
        ld c,(hl)                               ; the screen byte
        ld a,e
        exx
        ld l,a
        ld a,(hl)                               ; the mask reversed (H' = the reverse table's page, as the core set it)
        exx
        and c
        exx
        ld e,a
        exx
        ld a,b
        exx
        ld l,a
        exx
.nm:    HLIB_SPEED_OUT_SP
        ld hl,(K_DE)
        ld a,h
        or l
        jr z,.pz
.pd:    dec hl                                  ; 34 T a turn at 3.5 MHz
        ld a,h
        or l
        nop
        nop
        jr nz,.pd
.pz:    ld hl,0                                 ; the two stack words the last row pushed: DE, then BC (pairs, 1)
        add hl,sp
        ld de,(K_LDE)
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        dec hl
        ld a,(K_B)
        ld (hl),a
        dec hl
        ld (hl),1
        ld a,(K_MIR)
        or a
        jr nz,.xm
        ld a,(K_B)
        ld b,a
        ld c,1
        ld hl,(K_HL)
        ld de,(K_LDE)
        inc d                                   ; the loop's last row step, run here for its DE, A and flags
        ld a,d
        and 7
        jr nz,.s1
        ld a,e
        add a,32
        ld e,a
        jr c,.s1
        ld a,d
        sub 8
        ld d,a
.s1:    dec c
        HLIB_R_OUT
        jp SITE_LOCAL_PLOT_DONE
.xm:    ld a,(K_B)
        ld b,a
        ld c,1
        ld hl,(K_HL)
        ld de,(K_LDE)
        inc d                                   ; the same step for the mirror loop
        ld a,d
        and 7
        jr nz,.s2
        ld a,e
        add a,32
        ld e,a
        jr c,.s2
        ld a,d
        sub 8
        ld d,a
.s2:    dec c
        HLIB_R_OUT
        jp SITE_LOCAL_PLOT_DONE_MIRROR

; ---- the images (filled by the build from the game's own graphics, nexclash/hudson_hawk_art.py) --------------------------
; t_low: the low byte of each image's end address (0: none). t_rec: RECLEN bytes an image: end address high, rows, pattern
; page, offset in it (2), the first tile's x and y to the figure's box (signed), tiles down * 16 + across, palette
; offset * 16 (the figure type's one fixed colour; hudson_hawk_art.TYPE_COLOUR sets it).
        ALIGN 256
t_low:  DS NIMG
t_rec:  DS NIMG * RECLEN
rom_end:

; ---- set-up (the loader stub calls it once) ---------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16                                 ; offset p = the body's paper + 8 * bright
.k:     nextreg 0x41,0                          ; 0: transparent
        nextreg 0x41,0                          ; 1: the black lines
        ld a,(hl)
        inc hl
        nextreg 0x41,a                          ; 2: the body
        ld b,13                                 ; 3: the outline; 4-15: the colours a paint may use, in every offset
        ld ix,fixed
.n:     ld a,(ix)
        nextreg 0x41,a
        inc ix
        djnz .n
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
        nextreg 0x19,32                         ; the play area: columns 4-27, rows 0-127
        nextreg 0x19,223
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; RRRGGGBB of palette offset p = paper + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
fixed:   DB COL_LINE,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF,0x02,0xA0,0x14,0x16,0xB4   ; the outline, then bright blue to white, dark blue, red, green, cyan, yellow
setup_end:

        SAVEBIN "hudsonhawk_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "hudsonhawk_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

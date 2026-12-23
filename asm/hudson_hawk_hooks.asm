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
;   e_wipe / e_step1 / e_step2 (room changes and lost lives): the game turns the play area grey and then puts the hidden
;            screen on show stretched from the middle (each row C times, C = 1 to 23 leaving a room, 23 to 1 entering one),
;            its figures in it. The figures on show stay until the rows under them are written over; the hidden screen's
;            come stretched with it, as sprites twice as high with the pattern rows the step's stretch puts there, the
;            middle 64 rows at the step's start, the outer rows when the beam is below the play area.
;   e_drop / e_room (the hidden screen cleared, or built anew for a room): the sprites made for it are dropped.
;   e_quit   (the quit prompt, printed on the shown screen): the figures on show lose the part under its box, as the text
;            writes over them in the original.
; The two screen stores become LD A,(DE) (same length, same 7 T, a read of the same byte; A is reloaded before use).
; The hooks keep 26 bytes in game RAM no code touches (local.hook.state) and a page of their own (WORK), shown in slot 5
; only inside a hook: the game's interrupt handler and its music never touch 0xA000-0xBFFF. Interrupts stay on: the game's
; IM 2 handler pages 7FFD, which maps the ROM over slots 0 and 1, so the hooks live in alt ROM image 1 and the pattern
; page in slot 0 is checked after each copy (tile). Hooks run at 28 MHz and give the
; caller's speed back; R is handed back as the original leaves it (the game reads R at 0xA1D0).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STV       EQU SITE_LOCAL_HOOK_STATE             ; 32 bytes of hook RAM (zero at start, written by the build)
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
V_STV     EQU STV + 24                          ; 1 = W_ST says what is on show (from a wipe's start to the next flip)
V_SPD     EQU STV + 25                          ; the caller's speed while a step's colours are copied at 28 MHz
WORK      EQU 52                                ; not-address: the hooks' own 8K page (bank 26, zeros in the build), in slot 5
WIN5      EQU 0xA000                            ; not-address: where slot 5 stands, the hooks' page in it
W_LIST    EQU WIN5                              ; 8 bytes a sprite, number 0-127: pattern page, offset (2), x (2), y (2), attribute 2
W_ST      EQU WIN5 + 0x400                      ; a byte a sprite: 0 not on show, 1 in the middle rows, 2 in the outer rows; + 0x80 made, not shown yet
W_ROWS    EQU WIN5 + 0x480                      ; the source row + 32 of each pair of the play area's 128 rows at this stretch
W_C       EQU WIN5 + 0x4C0                      ; the step's stretch
W_FIRST   EQU WIN5 + 0x4C1                      ; 1 = no step of this wipe yet
W_LEAVE   EQU WIN5 + 0x4C2                      ; 1 = the wipe goes 1 to 23 (a room is left)
W_NEXT    EQU WIN5 + 0x4C3                      ; the next sprite number for this step
W_LIM     EQU WIN5 + 0x4C4                      ; past the last one it may take
W_GRID    EQU WIN5 + 0x4C5                      ; the 32-row band being made (0-3)
W_LEFT    EQU WIN5 + 0x4C6                      ; figure tiles still to look at
W_REC     EQU WIN5 + 0x4C7                      ; 2 bytes: the tile's record
W_U       EQU WIN5 + 0x4C9                      ; the tile's top row + 32
W_RP      EQU WIN5 + 0x4CA                      ; 2 bytes: the band's W_ROWS
W_SPR     EQU WIN5 + 0x4CC                      ; the sprite being made
W_GRP     EQU WIN5 + 0x4CD                      ; 1 = the middle rows, 2 = the outer ones
W_PART    EQU WIN5 + 0x4CE                      ; 1 = the step's rows are written up to ROWS_1
ROWS_1    EQU 40                                ; not-address: pairs of rows a step writes before the outer rows' sprites (the build sets 0x8AC3)
BOX_X     EQU 88 + 32                           ; not-address: the quit prompt's box, columns 11-20 and rows 6-9 (sprite places)
BOX_Y     EQU 48 + 32                           ; not-address: its top
BOX_W     EQU 80                                ; not-address: its width
BOX_H     EQU 32                                ; not-address: its height
W_STEP    EQU W_GRID                            ; e_quit: 1, or -1 for a mirrored sprite
W_X       EQU W_NEXT                            ; e_quit: the x of a pattern row's first pixel
CMAX      EQU 23                                ; not-address: the stretch a leaving wipe ends with (0x8A8D CP 24)
NIMG      EQU 192                               ; not-address: image records (unused ones zero)
RECLEN    EQU 9                                 ; not-address: bytes an image record
PATLEN    EQU 128                               ; not-address: bytes a 16 x 16 4-bit pattern
MAGIC     EQU 0x5A                              ; not-address: the first byte of every pattern page
COL_LINE  EQU 0xB6                              ; not-address: the outline's one colour, dark white (Spectrum white, not bright): change it here
HALF      EQU 64                                ; not-address: sprites a half
DELTA_P   EQU 122                               ; not-address: R correction e_plot (O 2, E 4, N 4)
DELTA_C   EQU 122                               ; not-address: R correction e_commit (O 1, E 4, N 3)
DELTA_H   EQU 123                               ; not-address: R correction e_wipe (O 2, E 4, N 3)
DELTA_S   EQU 122                               ; not-address: R correction e_step1
DELTA_T   EQU 122                               ; not-address: R correction e_step2 (the step's rows done)
DELTA_F   EQU 128 - 22                          ; not-address: R correction e_colours
DELTA_U   EQU 122                               ; not-address: R correction e_step2 (on with its other rows)
DELTA_D   EQU 122                               ; not-address: R correction e_drop
DELTA_M   EQU 123                               ; not-address: R correction e_room
DELTA_Q   EQU 123                               ; not-address: R correction e_quit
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
        ld d,8                                  ; its record, for a wipe that comes before the next flip
        mul d,e
        ld hl,W_LIST
        add hl,de
        nextreg 0x55,WORK
        ld a,(V_PG)
        ld (hl),a
        inc l
        ld de,(V_SRC)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(V_XC)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(V_YC)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(V_A2)
        ld (hl),a
        nextreg 0x55,5                          ; the game's own page back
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
.nn:
hide_sprites:                                   ; the screen that goes takes its sprites off: with a message or the menu, all of them
        ld a,(V_HALF)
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
        ld (V_STV),a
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
; ---- a wipe starts (a room left or entered) ---------------------------------------------------------------------------
; The game copies the frame round the play area to the shown screen and turns the play area grey: the figures on show stay.
; W_ST is set from their records when the last thing shown was a flip (a wipe that follows a wipe finds it set).
e_wipe: HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x55,WORK
        ld a,1
        ld (W_FIRST),a
        ld hl,V_STV
        cp (hl)
        jr z,.set
        ld (hl),a
        ld hl,W_ST
        ld b,2 * HALF
        xor a
.cl:    ld (hl),a
        inc l
        djnz .cl
        ld a,(V_HALF)
        xor HALF
        ld e,a                                  ; the half on show
        ld a,(V_OLD)
        ld d,0
        call groups
.set:   nextreg 0x55,5
        HLIB_SPEED_OUT_SP
        pop hl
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

; groups: A sprites from number E on: W_ST = D + 1 when the middle of the sprite is in rows 45-90 (those a step has written
; when the beam gets there, so the picture's rows change on the same frame), else D + 2.
groups: or a
        ret z
        ld b,a
.g:     push de
        ld d,8
        mul d,e
        ld hl,W_LIST + 5
        add hl,de
        pop de
        ld a,(hl)                               ; y + 32
        inc l
        ld c,(hl)
        sub 69                                  ; the middle (y + 8) in rows 45-90
        cp 46
        ld a,1
        jr nc,.o
        bit 0,c
        jr z,.i
.o:     inc a
.i:     add a,d
        ld h,high W_ST
        ld l,e
        ld (hl),a
        inc e
        djnz .g
        ret

; ---- a step of the wipe that stretches the hidden screen out: after its HALT, and in its loop of 64 pairs of rows -------
; The build makes the loop's count ROWS_1. When those are written the beam is below the play area: the outer rows' sprites
; change then, on show with the next frame as the picture's own outer rows are, and the loop goes on with the rest.
e_step1:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x55,WORK
        ld hl,6                                 ; not-address: over the speed, HL and DE: the caller's C, the step's stretch
        add hl,sp
        ld a,(hl)
        ld (W_C),a
        call step1
        nextreg 0x55,5
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_S
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ld a,(SITE_LOCAL_SCREEN_SHOWN)          ; the displaced LD A,(shown)
        jp SITE_LOCAL_STRETCH_STEP + 3

e_step2:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x55,WORK
        ld a,(W_PART)
        or a
        jr z,.end
        xor a
        ld (W_PART),a
        call step2
        nextreg 0x55,5
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_U
        call hlib_r_set
        pop af
        ld b,64 - ROWS_1                        ; the loop's other pairs
        HLIB_R_OUT
        jp SITE_LOCAL_STRETCH_ROWS + 2
.end:   nextreg 0x55,5
        pop af                                  ; the caller's speed: e_colours gives it back
        ld (V_SPD),a
        pop hl
        pop de
        pop bc
        ld a,DELTA_T
        call hlib_r_set
        pop af
        HLIB_R_OUT
        pop bc                                  ; the displaced POP BC / PUSH BC / LD A,(shown)
        push bc
        ld a,(SITE_LOCAL_SCREEN_SHOWN)
        jp SITE_LOCAL_STRETCH_COLOURS + 5

; the step's colours, 8 pairs of rows: copied at 28 MHz, which gives back the time of the step's two hooks, so the colours
; are there before the beam as in the original. The displaced DJNZ / POP BC, and the RET after them.
e_colours:
        djnz .more
        push af
        ld a,(V_SPD)
        nextreg 0x07,a
        ld a,r
        add a,DELTA_F                           ; the 2 M1s more of 7 turns, and the 8 of this way out
        and 0x7F
        ld b,a
        ld a,r
        and 0x80
        or b
        ld r,a
        pop af
        pop bc
        ret
.more:  jp SITE_LOCAL_STRETCH_COLOURS_END - 0x2F ; not-address: the loop's head, 0x8B1A

; the step's start: the source rows of its stretch, then the middle rows' sprites
step1:  ld hl,W_PART
        ld (hl),1
        ld hl,W_FIRST
        dec (hl)
        inc (hl)
        jr z,.dir
        dec (hl)
        ld l,low W_LEAVE
        ld (hl),1
        dec a
        jr z,.dir                               ; the first step is 1: the room is left
        ld (hl),0
.dir:   ld a,(W_C)
        dec a
        jr nz,.str
        ld a,(V_HALF)                           ; no stretch: the hidden screen's sprites as they are
        ld e,a
        ld a,(V_N)
        ld d,0x80
        call groups
        jr .show
.str:   inc a
        rra                                     ; carry: an odd stretch
        ld a,(V_HALF)
        ld c,a
        jr c,.odd
        xor HALF                                ; even: the other half's 64
        ld (W_NEXT),a
        jr .lim
.odd:   ld hl,V_N                               ; odd: what this half has free
        add a,(hl)
        ld (W_NEXT),a
        ld a,c
.lim:   add a,HALF
        ld (W_LIM),a
        ; W_ROWS: lines 64 + k and 63 - k show the rows 64 + k / C and 63 - k / C; one row a pair, the inner line's
        ld a,(W_C)
        ld c,a                                  ; C = the stretch, D = what is left of the row
        ld d,a
        ld e,0                                  ; k / C
        ld b,32
        ld hl,W_ROWS + 32
.row:   push hl
        ld a,96
        add a,e
        ld (hl),a
        ld a,l
        cpl                                     ; W_ROWS + 32 + i -> W_ROWS + 31 - i
        and 63
        or low W_ROWS
        ld l,a
        ld a,95
        sub e
        ld (hl),a
        pop hl
        inc l
        dec d
        dec d
        jr z,.nr
        bit 7,d
        jr z,.sr
.nr:    inc e
        ld a,d
        add a,c
        ld d,a
.sr:    djnz .row
        ld a,1
        ld (W_GRP),a
        call band
        ld a,2
        call band
.show:  ld c,1
        jp show

; later in it: the outer rows' sprites; after the last step of a leaving wipe the halves change over
step2:  ld a,(W_C)
        dec a
        jr z,.show
        ld a,2
        ld (W_GRP),a
        xor a
        call band
        ld a,3
        call band
.show:  ld c,2
        call show
        ld a,(W_LEAVE)
        or a
        ld a,(W_C)
        jr z,.in
        cp CMAX
        ret nz
        ld a,(V_HALF)                           ; left: the stretched sprites are the half on show, all 64 of it
        xor HALF
        ld (V_HALF),a
        ld a,HALF
        ld (V_OLD),a
        xor a
        ld (V_N),a
        ret
.in:    dec a
        ret nz
        ld (V_OLD),a                            ; entered: the hidden screen's own sprites are on show, nothing else is
        ret

; show: the sprites made for group C on show, those of the group that were there off. AF, B, DE, HL lost.
show:   ld hl,W_ST
        ld b,2 * HALF
.s:     ld a,(hl)
        or a
        jr z,.n
        cp c
        jr z,.off
        xor 0x80
        cp c
        jr nz,.n
        ld (hl),a
        ld a,l
        nextreg 0x34,a
        srl a
        or 0xC0
        nextreg 0x38,a
        jr .n
.off:   ld (hl),0
        ld a,l
        nextreg 0x34,a
        nextreg 0x38,0
.n:     inc l
        djnz .s
        ret

; band: the sprites of the 32 rows A * 32 on (A 0-3), 16 x 16 at twice the height, one for each figure tile of the hidden
; screen whose rows the stretch puts there. AF, BC, DE, HL lost.
band:   ld (W_GRID),a
        swapnib                                 ; W_ROWS + 16 * A
        or low W_ROWS
        ld l,a
        ld h,high W_ROWS
        ld (W_RP),hl
        ld a,(V_N)
        or a
        ret z
        ld (W_LEFT),a
        ld a,(V_HALF)
        ld e,a
        ld d,8
        mul d,e
        ld hl,W_LIST
        add hl,de
.t:     ld (W_REC),hl
        inc l
        inc l
        inc l
        ld e,(hl)                               ; x + 32: columns 4-27 are 64-255
        inc l
        ld a,(hl)
        or a
        jp nz,.next
        ld a,e
        cp 49
        jp c,.next
        inc l
        ld b,(hl)                               ; y + 32
        inc l
        ld a,(hl)
        or a
        jp nz,.next
        ld a,b
        ld (W_U),a
        ld hl,(W_RP)
        ld c,(hl)                               ; the band's first source row
        ld a,l
        add a,15
        ld l,a
        ld a,(hl)                               ; ... and its last
        cp b
        jp c,.next                              ; the tile starts below it
        ld a,b
        add a,15
        cp c
        jp c,.next                              ; the tile ends above it
        ld hl,W_LIM
        ld a,(W_NEXT)
        cp (hl)
        jp nc,.next                             ; no sprite left
        ld (W_SPR),a
        inc a
        ld (W_NEXT),a
.again: ld a,(W_SPR)
        srl a
        jr nc,.p0
        or 0x80
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(W_REC)
        ld a,(hl)
        nextreg 0x50,a                          ; the figure's patterns
        ld bc,0x005B
        ld de,(W_RP)
.r:     ld a,(W_U)
        ld l,a
        ld a,(de)
        sub l
        cp 16
        jr nc,.none
        push de
        ld d,a
        ld e,8
        mul d,e                                 ; the tile's row
        ld hl,(W_REC)
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        add hl,de
        pop de
        ld b,8                                  ; OTIR: 8 bytes
        otir
        jr .rn
.none:  xor a
        ld b,8
.z:     out (c),a
        djnz .z
.rn:    inc e
        ld a,e
        and 15
        jr nz,.r
        ld a,(0)                                ; not-address: slot 0's first byte
        cp MAGIC
        jr nz,.again                            ; an interrupt took the page away: this pattern again
        ld a,(W_SPR)
        ld e,a
        nextreg 0x34,a
        ld hl,(W_REC)
        inc l
        inc l
        inc l
        ld a,(hl)
        nextreg 0x35,a
        ld a,(W_GRID)
        swapnib
        add a,a
        add a,32
        nextreg 0x36,a
        ld a,l
        add a,4
        ld l,a
        ld a,(hl)
        nextreg 0x37,a
        ld a,e
        srl a
        or 0x40                                 ; 5-byte form, not shown
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x82                                 ; 4-bit pattern, twice as high
        nextreg 0x39,a
        ld h,high W_ST
        ld l,e
        ld a,(W_GRP)
        or 0x80
        ld (hl),a
.next:  ld hl,(W_REC)
        ld de,8                                 ; not-address: a record
        add hl,de
        ld a,(W_LEFT)
        dec a
        ld (W_LEFT),a
        jp nz,.t
        nextreg 0x50,0xFF                       ; slot 0 is the ROM's again
        ret

; ---- the hidden screen is cleared (e_drop), or built anew for a room (e_room): the sprites made for it are dropped -------
e_drop: HLIB_R_IN
        push af
        xor a
        ld (V_N),a
        ld a,DELTA_D
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ld a,(SITE_LOCAL_SCREEN_SHOWN)          ; the displaced LD A,(shown)
        jp SITE_LOCAL_CLEAR_ENTRY + 3

e_room: HLIB_R_IN
        push af
        xor a
        ld (V_N),a
        ld a,DELTA_M
        call hlib_r_set
        pop af
        push hl
        ld hl,SITE_LOCAL_ROOM_COPY + 3          ; the displaced CALL copier.entry
        ex (sp),hl
        HLIB_R_OUT
        jp SITE_COPIER_ENTRY

; ---- the quit prompt: its box is printed over the shown screen, so the sprites on show are sent again without what is
; under it (their patterns with those pixels clear); the next flip shows whole ones ---------------------------------------
e_quit: HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x55,WORK
        ld a,(V_HALF)
        xor HALF
        ld (W_SPR),a                            ; the half on show
        ld a,(V_OLD)
        or a
        jr z,.done
        ld (W_LEFT),a
.t:     call cut
        ld hl,W_SPR
        inc (hl)
        ld hl,W_LEFT
        dec (hl)
        jr nz,.t
        nextreg 0x50,0xFF                       ; slot 0 is the ROM's again
.done:  nextreg 0x55,5
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,DELTA_Q
        call hlib_r_set
        pop af
        push hl
        ld hl,SITE_LOCAL_QUIT_PROMPT + 3        ; the displaced CALL
        ex (sp),hl
        HLIB_R_OUT
        jp SITE_LOCAL_QUIT_TEXT

; cut: sprite W_SPR, when it reaches into the box. AF, BC, DE, HL lost.
cut:    ld a,(W_SPR)
        ld e,a
        ld d,8
        mul d,e
        ld hl,W_LIST + 3
        add hl,de
        ld b,(hl)                               ; x + 32
        inc l
        ld a,(hl)
        inc l
        ld c,(hl)                               ; y + 32
        inc l
        or (hl)
        ret nz                                  ; past 255: not in the box
        inc l
        ld a,b
        sub BOX_X - 15
        cp BOX_W + 15
        ret nc
        ld a,c
        sub BOX_Y - 15
        cp BOX_H + 15
        ret nc
        ld a,c
        ld (W_U),a
        bit 3,(hl)                              ; X mirror: the row's first pixel stands on the right
        ld a,b
        ld b,1
        jr z,.nm
        add a,15
        ld b,-1
.nm:    ld (W_X),a
        ld a,b
        ld (W_STEP),a
        ld a,l
        and 0xF8
        ld l,a
        ld (W_REC),hl
        ld a,(W_SPR)
        nextreg 0x34,a
        nextreg 0x38,0                          ; off while its pattern changes
.again: ld a,(W_SPR)
        srl a
        jr nc,.p0
        or 0x80
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(W_REC)
        ld a,(hl)
        nextreg 0x50,a
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,(W_U)
        ld d,a                                  ; D = the row's y
.r:     ld a,(W_X)
        ld e,a                                  ; E = the pixel's x
        ld b,8
.b:     ld c,(hl)
        inc hl
        ld a,d
        sub BOX_Y
        cp BOX_H
        jr nc,.put
        ld a,e
        sub BOX_X
        cp BOX_W
        jr nc,.k1
        ld a,c
        and 0x0F
        ld c,a
.k1:    ld a,(W_STEP)
        add a,e
        ld e,a
        sub BOX_X
        cp BOX_W
        jr nc,.k2
        ld a,c
        and 0xF0
        ld c,a
.k2:    ld a,(W_STEP)
        add a,e
        ld e,a
.put:   ld a,c
        out (0x5B),a
        djnz .b
        inc d
        ld a,(W_U)
        add a,16
        cp d
        jr nz,.r
        ld a,(0)                                ; not-address: slot 0's first byte
        cp MAGIC
        jr nz,.again                            ; an interrupt took the page away: this pattern again
        ld a,(W_SPR)
        nextreg 0x34,a
        srl a
        or 0xC0                                 ; on show again
        nextreg 0x38,a
        ret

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

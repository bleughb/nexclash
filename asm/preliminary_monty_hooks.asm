; Preliminary Monty (128K) hooks: each figure the masked plotter draws is listed as solid 4-bit sprites on the
; figure's own pixels; the list is committed at the game's double-buffer flip (card patch.display-atomic-switch).
; Design: games/preliminary_monty.md. Sites: docs/sites/preliminary_monty.json (SITE_* / HW_* from asm2profile).
;
; The hooks sit in alt ROM image 1 (the game always pages ROM 1 and never runs ROM code). The state page is
; mapped at slot 4 (0x8000-0x9FFF) while a hook runs: the IM 2 handler pages 7FFD (which gives slots 0-1 back to
; the ROM) but never touches slot 4, so the hooks run with interrupts as the game has them. Figure graphics can
; lie in slot 4: each line is read with the game's page 4 mapped back.
; Pixel rule (the plotter's LD A,(DE) / AND mask / OR graphic): graphic bit 1 = ink, mask bit 0 = paper (the
; cleared pixel, black and opaque on black-paper cells, else left to the ULA), else transparent. Ink: the cell at the middle.

        DEVICE ZXSPECTRUMNEXT
ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 4 inside a hook
GAMEPG    EQU 4                                 ; not-address: the game's 8K page at slot 4 (bank 2, low half)
NR_MMU4   EQU HW_NR_MMU0 + 4 * HW_NR_MMU_STEP
SBASE     EQU 0x8000                            ; not-address: slot 4, where the state page is mapped
HLIB_V_R  EQU SBASE + 0                         ; 3 bytes: R at entry, R to set, A saved
HLIB_V_DB EQU SBASE + 4                         ; 2 bytes: back half's first pattern slot, sprites shown
V_N       EQU SBASE + 6                         ; sprites listed since the last commit
V_BAD     EQU SBASE + 7                         ; sprites dropped (the verifier fails on it)
V_INK     EQU SBASE + 8                         ; the figure's ink (ink + 8 * bright): the sprite's palette offset
V_MT      EQU SBASE + 9                         ; high byte of the paper table: EXPM (black paper, opaque) or EXPZ (none)
V_IDX     EQU SBASE + 10                        ; row table index of the first line (line = index - 32)
V_COL     EQU SBASE + 11                        ; screen column 0-31
V_LINES   EQU SBASE + 12                        ; lines (B)
V_GFX     EQU SBASE + 13                        ; 2 bytes: mask/graphic pairs
V_R       EQU SBASE + 15                        ; sprite row of the figure (16 lines each)
V_C       EQU SBASE + 16                        ; sprite column (0: bytes 0-1, 1: byte 2)
V_LINE    EQU SBASE + 17                        ; figure line of the pattern line
V_K       EQU SBASE + 18                        ; pattern lines left
V_SLOT    EQU SBASE + 19                        ; the sprite's pattern slot
HLIB_V_PACE EQU SBASE + 0x40                    ; 26 bytes (hlib_beam_wait needs hlib_pace.asm)
HLIB_PACE_NL EQU 311                            ; not-address: lines a 128K frame (hlib_pace.asm)
TABLE     EQU SBASE + 0x100                     ; 5 bytes a sprite ($35-$39 order) for hlib_commit
HLIB_DB_HALF EQU 32                             ; not-address: 8-bit pattern slots in a half
HLIB_DB_SPR0 EQU 0                              ; not-address: first sprite number
EXPG_HI   EQU 0x84                              ; not-address: state page tables (high bytes): EXPG graphic byte -> 4 bytes,
EXPM_HI   EQU 0x88                              ; not-address: nibble 1 where a bit is set; EXPM mask byte -> nibble 2 where clear;
EXPZ_HI   EQU 0x8C                              ; not-address: EXPZ zeros (paper left to the ULA). 4-bit: 0 = transparent
DELTA_P   EQU 119                               ; not-address: R correction of e_plot (verifier: hooklib.r_check)
DELTA_F   EQU 118                               ; not-address: R correction of e_flip

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_commit.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- the two plot sites (Monty, enemies): JP here instead of JP plotter.entry --------------------------------------
e_plot: nextreg NR_MMU4,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld (V_GFX),de
        ld a,c
        ld (V_COL),a
        ld a,b
        ld (V_LINES),a
        ld de,SITE_LOCAL_ROW_TABLE
        or a
        sbc hl,de
        srl h
        rr l                                    ; HL = row table index
        ld a,h
        or a
        jr nz,.skip                             ; past the table: no line on the screen
        ld a,l
        ld (V_IDX),a
        HLIB_SPEED_IN_SP                        ; AF, BC lost
        call figure
        HLIB_SPEED_OUT_SP
.skip:  ld a,DELTA_P
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg NR_MMU4,GAMEPG
        jp SITE_PLOTTER_ENTRY

; ---- the flip: JP here instead of LD BC,0x7FFD / OUT (C),A ----------------------------------------------------------
e_flip: ld bc,HW_PORT_PAGING_7FFD
        out (c),a                               ; the game's flip: the new screen is shown
        nextreg NR_MMU4,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,TABLE
        ld a,(V_N)
        call hlib_commit                        ; this frame's sprites shown, last frame's hidden
        xor a
        ld (V_N),a
        HLIB_SPEED_OUT_SP
        ld a,DELTA_F
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg NR_MMU4,GAMEPG
        jp SITE_LOCAL_FLIP_OUT + 5              ; not-address: past the displaced LD BC,nn / OUT (C),A

; ---- one figure: up to 2 x 2 sprites of 16 x 16 ------------------------------------------------------------------------
figure: ld a,(V_LINES)                          ; colour: the cell at the middle line, column + 1
        srl a
        ld e,a
        ld d,0
        ld a,(V_IDX)
        ld l,a
        ld h,d
        add hl,de
        ld de,-32                               ; not-address: the table's 32 lines above the screen
        add hl,de
        jr c,.pos
        ld hl,0
.pos:   ld a,h
        or a
        jr nz,.big
        ld a,l
        cp 192
        jr c,.y
.big:   ld a,191
.y:     and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl                               ; (line / 8) * 32
        ld a,(V_COL)
        inc a
        and 31
        or l
        ld l,a
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        ld c,a
        and 0x40
        rrca
        rrca
        rrca
        ld b,a                                  ; bright: 8 or 0
        ld a,c
        and 7
        ld d,a                                  ; ink
        ld a,c
        rrca
        rrca
        rrca
        and 7
        ld e,a                                  ; paper
        cp d
        jr nz,.diff
        xor 7
        ld d,a                                  ; ink = paper: the opposite ink, so the figure shows
.diff:  ld a,d
        or b
        ld (V_INK),a
        ld a,e
        or a
        ld a,EXPM_HI                            ; black paper: the mask's hole is opaque black (solid figure)
        jr z,.mt
        ld a,EXPZ_HI                            ; other paper: the hole stays see-through, the ULA's own paper shows
.mt:    ld (V_MT),a
        xor a
        ld (V_R),a
.row:   ld a,(V_R)
        add a,a
        add a,a
        add a,a
        add a,a
        ld hl,V_LINES
        cp (hl)
        ret nc
        xor a
        ld (V_C),a
.col:   call sprite
        ld hl,V_C
        inc (hl)
        ld a,(hl)
        cp 2
        jr c,.col
        ld hl,V_R
        inc (hl)
        jr .row

; ---- one 16 x 16 sprite: pattern into the back half, attributes into the table --------------------------------------
sprite: ld a,(V_N)
        cp HLIB_DB_HALF
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    ld b,a
        call hlib_db_back
        add a,b
        ld (V_SLOT),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_R)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_LINE),a
        ld a,16
        ld (V_K),a
.ln:    ld a,(V_LINE)
        ld hl,V_LINES
        cp (hl)
        jr nc,.blank
        ld b,a
        ld a,(V_IDX)
        add a,b
        jr c,.blank
        cp 32                                   ; not-address: first screen line's table index
        jr c,.blank
        cp 224                                  ; not-address: past the last screen line's index
        jr nc,.blank
        ld a,(V_LINE)                           ; source: graphic + 6 * line + 4 * sprite column
        ld l,a
        ld h,0
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld a,(V_C)
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,(V_GFX)
        add hl,de
        ld a,(V_C)
        nextreg NR_MMU4,GAMEPG                  ; the graphics may lie in slot 4: read the line with the game's page
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld e,(hl)
        nextreg NR_MMU4,STATE
        push de
        or a
        push af
        call px4                                ; bytes 0 (or 2) of the line
        pop af
        pop bc
        jr nz,.one
        call px4                                ; byte 1
        jr .nx
.one:   ld bc,0x045B                            ; not-address: 8 transparent pixels to the pattern port
        xor a
.t4:    out (c),a
        djnz .t4
        jr .nx
.blank: ld bc,0x085B                            ; not-address: 16 transparent pixels to the pattern port
        xor a
.t8:    out (c),a
        djnz .t8
.nx:    ld hl,V_LINE
        inc (hl)
        ld hl,V_K
        dec (hl)
        jp nz,.ln
        ld a,(V_N)                              ; table entry 5 * n
        ld l,a
        add a,a
        add a,a
        add a,l
        ld l,a
        ld h,0
        ld de,TABLE
        add hl,de
        ex de,hl
        ld a,(V_COL)                            ; X = 32 + 8 * column + 16 * sprite column
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32                                ; not-address: the sprite border offset
        add hl,bc
        ld a,(V_C)
        or a
        jr z,.x
        ld c,16                                 ; not-address: one sprite's width
        add hl,bc
.x:     ld a,l
        ld (de),a                               ; attribute 0: X low
        inc de
        push hl
        ld a,(V_R)                              ; Y = row table index + 16 * sprite row (index 32 = line 0 = Y 32)
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld a,(V_IDX)
        ld c,a
        ld b,0
        add hl,bc
        ld a,l
        ld (de),a                               ; attribute 1: Y low
        inc de
        ld b,h                                  ; B = Y8
        pop hl
        ld a,(V_INK)
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld a,h
        and 1
        or c
        ld (de),a                               ; attribute 2: palette offset = ink, X8
        inc de
        ld a,(V_SLOT)
        or 0xC0
        ld (de),a                               ; attribute 3: visible, 5-byte form, pattern
        inc de
        ld a,b
        and 1
        or 0x80
        ld (de),a                               ; attribute 4: 4-bit pattern (first half of the slot), Y8
        ld hl,V_N
        inc (hl)
        ret

; px4: B = mask byte, C = graphic byte -> 4 pattern bytes (8 pixels): EXPG[graphic] OR paper table[mask].
; AF, BC, DE, HL lost.
px4:    ld a,c
        rlca
        rlca
        ld l,a
        and 3
        add a,EXPG_HI
        ld h,a
        ld a,l
        and 0xFC
        ld l,a
        ld a,b
        rlca
        rlca
        ld e,a
        and 3
        ld d,a
        ld a,(V_MT)
        add a,d
        ld d,a
        ld a,e
        and 0xFC
        ld e,a
        ld c,0x5B                               ; not-address: the pattern port
        ld a,(de)
        or (hl)
        out (c),a
        inc l
        inc e
        ld a,(de)
        or (hl)
        out (c),a
        inc l
        inc e
        ld a,(de)
        or (hl)
        out (c),a
        inc l
        inc e
        ld a,(de)
        or (hl)
        out (c),a
        ret
rom_end:

; ---- setup: run once by the loader stub ---------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     ld e,0                                  ; bank p (= ink): 1 and 3 the ink, 2 black paper, others black
.n:     xor a
        ld b,a
        ld a,e
        cp 2
        jr z,.w
        and 1
        jr z,.w
        ld b,(hl)
.w:     ld a,b
        nextreg 0x41,a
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
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "preliminarymonty_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "preliminarymonty_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

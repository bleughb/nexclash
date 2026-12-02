; Stormlord (Hewson, 1989, 48K) - every figure of the play area as hardware sprites (games/stormlord.md).
; Each update the game redraws the play area row by row (0x8CDA): for a row it clears the rectangles of the
; objects it drew last time (0xFF4A), draws the row's tiles (0x8D82, SP as the data pointer), then plots the
; objects whose y it has reached through one dispatch, 0x9792 CALL nnnn, whose operand the game loads from
; the table at 0x97A1 by the object's type (IX+3 bits 7-6):
;   type 0 -> 0xDA90  32 x 16, OR, from one of six slots at (0x7F + frame) x 256: a 24 x 16 graphic the game
;                     copied there (0xEFA9) in the orientation it had in RAM, pre-shifted (2-pixel steps)
;   type 1 -> 0xDB68  24 x 16, solid (paper cleared), byte columns, graphic n = frame & 0x3F at 0xC9ED + 48 n,
;                     which the game may hold mirrored in RAM (0x9622 / 0x961B turn a graphic round in place)
;   type 2 -> 0xDBB0  16 x 8, OR, record r = frame & 0x0F at 0xC71D + 64 r, phase = x & 3 (16 bytes each)
; Object entry (IX): flags, x (2-pixel units, 0x40 = column 0), y (screen line + 16), type | frame, colour.
; The table's three words point at the hooks here. A hook makes the object's sprites, then runs the original
; plotter unchanged with D = 0xF0: the game's line table sends lines 0xF0-0xFF to 0x0000, the ROM, so every write
; of the plot is lost and every other effect of it stays (0x8DF8, the clip code it rewrites, B, C, E, A, F). What
; differs at the return to 0x9795 is dead there: D (POP DE at 0x9799), H, L (LD HL,0xFF49 at 0x9795), AF' (read
; only after the next EX AF,AF', whose code loads A and the flags first; games/stormlord.md "AF'"). R: no LD A,R.
; Two looks (V_ENH, set in the build: the NXC's "Enhanced colours" set changes only that byte):
;   default   type 0 / 2: the plotted ink in the object's colour (IX+4), paper see-through (1.0). Type 1: from
;             the atlas, the figure's own shape: ink in its colour, black only where the drawing encloses it,
;             see-through round it (no black box; the shapes are the colour sheet's, games/stormlord.md).
;   Enhanced  every type from the atlas: the painted 4-bit patterns of the source graphic in its orientation,
;             item graphics by their ink, the small records by phase; one palette bank per colour group.
;             Stormlord in another colour than his own (the game's flash) shows his default shape in that
;             colour through palette bank 15.
; The atlas: 768 patterns of 128 bytes in pages 32-43, mapped at slot 2 inside a plot hook for one OTIR each.
; Sprites are double buffered: the hooks of one redraw write slots and 4-bit patterns of one half (0-63 or
; 64-127). Each is shown as the game plots it, and the last redraw's sprites hidden as the game clears their row
; (the two row calls 0x8D1A / 0x8D52 CALL 0xFF4A, before the row's scenery): a figure goes and comes back when
; the original's does, so it changes on the same frame as the scenery under it. A row hook costs a NextReg read
; when the row has nothing to hide (NextReg 0x7F: the next row bound with a sprite to hide); the wrapper of the
; redraw (the three CALL
; 0x8CDA) finishes both and swaps the halves. The full and play-area clears (0x70EA, 0xC705) hide every sprite.
; Pace: the plot hooks run at 28 MHz (the original plotter too) in a pace window that waits for the original
; plotter's time (card patch.pace-limiter); the row and commit hooks' time goes into the debt.
;
; Sites (original bytes checked by nexclash/stormlord.py):
;   0x97A1 90 DA 68 DB B0 DB   the dispatch table            -> e_t0, e_t1, e_t2
;   0x882F CD DA 8C            CALL 0x8CDA (main loop)        -> CALL e_d1
;   0xF0E7 CD DA 8C            CALL 0x8CDA (bonus loop)       -> CALL e_d2
;   0x71AC CD DA 8C            CALL 0x8CDA (title)            -> CALL e_d3
;   0x8D1A CD 4A FF            CALL 0xFF4A (row clear)        -> CALL e_r1 (hides, then JP 0xFF4A)
;   0x8D52 CD 4A FF            CALL 0xFF4A (row clear, edges) -> CALL e_r2
;   0x70EA 21 FF 5A            LD HL,0x5AFF (screen clear)    -> JP e_cls
;   0xC705 21 00 58            LD HL,0x5800 (play area clear) -> JP e_clp
;   0xEFA9 F5 D9 ED 73 F8 8D   the slot copier's entry        -> JP e_fill (records slot = graphic, orientation)
; Code: entries in the 48K ROM's free bytes at 0x386E (alt ROM image 1); the sprite work, the commit and the pace
; library in the state page (the stub bank's upper page 21), mapped at 0x6000 inside the hooks only (the game's
; interrupt handler lives at 0x730C, so only with interrupts off: the plot, row and commit hooks run under the
; game's DI; the slot copier's hook turns them off round it; the clears, which can run with interrupts on, use
; no state).

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; state page, at slot 3 (0x6000) inside the hooks
ULA0    EQU 10          ; bank 5's lower page, slot 2's own
ULA1    EQU 11          ; bank 5's upper page, slot 3's own
ATLAS   EQU 32          ; the atlas's first page (pages 32-43, banks 16-21)
DA90    EQU 0xDA90
DB68    EQU 0xDB68
DBB0    EQU 0xDBB0
RET_PLOT EQU 0x9795     ; the dispatch's return address
GFX1    EQU 0xC9ED
OFFLINE EQU 0xF0        ; a line whose 16 (8) successors the game's table sends to 0x0000

; atlas pattern numbers: large graphic n (0-63) in orientation o, look L (0 default shape, 1 painted), half h:
; ((L x 64 + n) x 2 + o) x 2 + h; item i (0-3) of ink v: 512 + ((i x 8 + v) x 2 + o) x 2 + h; small record r
; phase s: 640 + (16 + r) x 4 + s (painted only)
P_ITEM  EQU 512
P_SMALL EQU 704

; state page (0x6000 inside the hooks)
TAB1    EQU 0x7000      ; 256 x 4: a graphics byte -> 4 pattern bytes, ink 1, paper 0 (transparent)
BANKS   EQU 0x7400      ; 768: an atlas pattern's palette offset << 4 (painted look)
ORI     EQU 0x7700      ; 64 x 2: a byte of graphic n that tells its orientation (offset, native value; FF none)
ITEM    EQU 0x7780      ; 64: graphic n -> item 0-3 (carried items, painted by their ink), FF not an item
COLRGB  EQU 0x77C0      ; 16: Spectrum colour (ink + 8 BRIGHT) -> RRRGGGBB, for the flash bank
YTAB    EQU 0x7800      ; 128: y (the object's D) of each sprite slot
V_SPD   EQU 0x7E00      ; the caller's speed
V_P     EQU 0x7E01      ; the half the hooks write: 0 or 64
V_N     EQU 0x7E02      ; sprites written in it
V_OLDN  EQU 0x7E03      ; sprites the other half holds (the last redraw's)
V_X     EQU 0x7E04      ; 2 bytes: x of the graphic's left edge, sprite coordinates
V_Y     EQU 0x7E06      ; 2 bytes: y of its top row, sprite coordinates
V_PAL   EQU 0x7E08      ; palette offset << 4
V_DROP  EQU 0x7E09      ; objects left out for want of a slot (the verifier reads it)
V_TGT   EQU 0x7E0A      ; 2 bytes: the type-0 plot's pace target
V_ENH   EQU 0x7E0C      ; 0 the default look, 1 Enhanced colours (the build sets it)
V_HIDE  EQU 0x7E0D      ; the last redraw's sprites hidden so far in this redraw
V_SHOW  EQU 0x7E0E      ; this redraw's sprites shown so far
V_D     EQU 0x7E0F      ; the row's bound (the D 0xFF4A returns)
V_PAT   EQU 0x7E10      ; 2 bytes: the atlas pattern of the sprite being made
V_YOBJ  EQU 0x7E12      ; the object's y (D), for YTAB
SLOTSRC EQU 0x7E18      ; 8: slot k (1-6) -> graphic n | orientation << 7 (0: not known)
HLIB_V_PACE EQU 0x7E40  ; 26 bytes, zero at start
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN

; pace targets, 1/16 lines at 3.5 MHz: the original plotter's time (contended), less the hook's 3.5 MHz parts
        IFNDEF TGT0
TGT0    EQU 203         ; 0xDA90 unclipped, 2,837 T
        ENDIF
        IFNDEF TGT0C
TGT0C   EQU 245         ; 0xDA90 clipped at an edge, up to 3,430 T
        ENDIF
        IFNDEF TGT1
TGT1    EQU 123         ; 0xDB68, 1,721 T
        ENDIF
        IFNDEF TGT2
TGT2    EQU 84          ; 0xDBB0, 1,180 T
        ENDIF
D_FAST  EQU 3           ; a row hook's NextReg test (39 T at 3.5 MHz), 1/16 lines: ten a redraw, in the commit's
D_COMMIT EQU 25 + 10 * D_FAST   ; the draw wrapper's 3.5 MHz parts (355 T) and the redraw's ten row tests
D_ROW   EQU 20          ; a row hook's time past its test when it hides, a constant (287 T: its 3.5 MHz parts and
                        ; the work at 28 MHz; reading the video line twice to measure it would cost more than it)
D_PLOT  EQU 26          ; a plot hook's time outside its window, 1/16 lines: the 3.5 MHz entry before the speed
                        ; switch (~171 T) and exit after it (~81 T), and the wait's poll ending half a line late on
                        ; average (~112 T); left out of each target (JNext pace 2026-12-01: busy thirds +2.4%
                        ; without it)

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; SEL7F: port 0x243B back on NextReg 0x7F, where every hook leaves it (the speed library and the pace clock select
; others): the row hooks' test reads it with IN A,(0x3B), A = 0x25. A, B, C lost.
        MACRO SEL7F
        ld bc,0x243B
        ld a,0x7F
        out (c),a
        ENDM

; ENTER: a plot hook's start: state page in, 28 MHz, window open; A, D, E (and IX) as the caller's for the show
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        nextreg 0x53,STATE
        HLIB_SPEED_IN V_SPD
        call hlib_pace_open
        ld hl,2
        add hl,sp
        ld e,(hl)               ; the caller's D and E back (hlib_pace_open keeps neither)
        inc hl
        ld d,(hl)
        ld hl,7
        add hl,sp
        ld a,(hl)               ; and A
        ENDM

; LEAVE plotter, continuation: the original plotter with D off the screen, returning to the continuation
        MACRO LEAVE plotter, cont
        nextreg 0x53,ULA1
        pop hl
        pop de
        pop bc
        pop af
        ex (sp),hl              ; the plotter returns to the continuation (its LD (0x8DF8),SP sees the caller's SP)
        ld hl,cont
        ex (sp),hl
        ld d,OFFLINE
        jp plotter
        ENDM

; BACK target: the continuation: wait for the original's time, the caller's speed back, return to 0x9795 with
; the return address put back where the CALL left it
        MACRO BACK target
        push af
        push bc
        push de
        nextreg 0x53,STATE
        ld hl,target
        ld a,(V_SPD)
        call hlib_pace_wait
        SEL7F
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop de
        pop bc
        pop af
        ld hl,RET_PLOT
        push hl
        ret
        ENDM

        ORG 0x386E
; ---- 0x97A1 table word 0: 0xDA90 -> e_t0 ---------------------------------------------------------------------------
e_t0:   ENTER
neg_t0: call show0
        call rowshow
        LEAVE DA90, c_t0
c_t0:   push af
        push bc
        push de
        nextreg 0x53,STATE
        ld hl,(V_TGT)           ; the target show0 chose
        ld a,(V_SPD)
neg_pace:
        call hlib_pace_wait
        SEL7F
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop de
        pop bc
        pop af
        ld hl,RET_PLOT
        push hl
        ret

; ---- 0x97A3 table word 1: 0xDB68 -> e_t1 ---------------------------------------------------------------------------
e_t1:   ENTER
        call show1
        call rowshow
        LEAVE DB68, c_t1
c_t1:   BACK TGT1 - D_PLOT

; ---- 0x97A5 table word 2: 0xDBB0 -> e_t2 ---------------------------------------------------------------------------
e_t2:   ENTER
        call show2
        call rowshow
        LEAVE DBB0, c_t2
c_t2:   BACK TGT2 - D_PLOT

; ---- wrappers: routine runs with its return address replaced (no extra stack inside it), then work; the resume
; point loads HL first (0x8832, 0xF0EA: LD HL,0x894A; 0x71B3; 0x8D1D, 0x8D55, 0x8D30, 0x8D74: POP HL) ----------
        MACRO WRAP routine, cont, resume, work, negw, dfix
        ex (sp),hl
        ld hl,cont
        ex (sp),hl
        jp routine
cont:   push af
        push bc
        push de
        push ix
        nextreg 0x53,STATE
        ld a,d
        ld (V_D),a              ; (the row clear's bound)
        HLIB_SPEED_IN V_SPD
        call hlib_debt_open
negw:   call work
        ld a,dfix
        call hlib_debt_close
        SEL7F
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop ix
        pop de
        pop bc
        pop af
        ld hl,resume
        push hl
        ret
        ENDM

e_d1:   WRAP 0x8CDA, c_d1, 0x8832, commit, neg_c1, D_COMMIT
e_d2:   WRAP 0x8CDA, c_d2, 0xF0EA, commit, neg_c2, D_COMMIT
e_d3:   WRAP 0x8CDA, c_d3, 0x71AF, commit, neg_c3, D_COMMIT

; ---- the row calls (D = the row's bound): the last redraw's sprites with y <= D hidden, then the game's 0xFF4A ----
; NextReg 0x7F (due) holds the next one's y less 1: a row with none to hide costs the test only (39 T). A and F are
; dead at 0xFF4A's entry: it loads A before reading it, INC D / DEC D keep C and its first C reader is its own
; CP D; on its empty-list path C comes back, and the caller's OR A (0x8D23, 0x8D59) clears it unread.
; If something else selects another NextReg (an NMI menu), the test reads that register until the next hook selects
; 0x7F again: a row may then work for nothing, or leave its hides to the commit at the redraw's end.
        MACRO ROWHK tlab
        ld a,0x25
        in a,(0x3B)             ; port 0x253B: NextReg 0x7F (every hook leaves 0x243B on it)
        cp d
tlab:   jr c,rowwork
        jp 0xFF4A
        ENDM

e_r1:   ROWHK neg_r1
e_r2:   ROWHK neg_r2
rowwork:
        push bc                 ; C: the row loop's column
        push de
        push hl
        nextreg 0x53,STATE
        HLIB_SPEED_IN_ABC V_SPD
        ld a,d
        ld (V_D),a
        call rowhide
        call due
        ld hl,D_ROW
        call hlib_debt_add
        SEL7F
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop hl
        pop de
        pop bc
        jp 0xFF4A

; ---- 0x70EA LD HL,0x5AFF: the screen clear hides every sprite ------------------------------------------------------
e_cls:  push af
        push bc
        HLIB_SPEED_IN_SP
neg_cls:
        call hidall
        SEL7F
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld hl,0x5AFF
        jp 0x70ED

; ---- 0xC705 LD HL,0x5800: the play-area clear too ------------------------------------------------------------------
e_clp:  push af
        push bc
        HLIB_SPEED_IN_SP
neg_clp:
        call hidall
        SEL7F
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld hl,0x5800
        jp 0xC708

; ---- 0xEFA9 PUSH AF / EXX / LD (0x8DF8),SP: the slot copier (A = graphic, H = the slot's page) -------------------
e_fill: push af
        push bc
        push de
        push hl
        HLIB_IFF_DI
        push af                 ; P/V: the caller's IFF
        nextreg 0x53,STATE
neg_fill:
        call fillrec            ; (A and H from the stack)
        nextreg 0x53,ULA1
        pop af
        HLIB_IFF_EI
        pop hl
        pop de
        pop bc
        pop af
        push af                 ; the displaced instructions, at the caller's stack depth
        exx
        ld (0x8DF8),sp
        jp 0xEFAF

; every sprite hidden (no state: interrupts may be on). A lost.
hidall: xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ret
rom_end:

; ---- the state page: sprite work, commit, rows, the slot record, pace library ---------------------------------------
        ORG 0x6000

; slot: A = sprites wanted -> A = first slot, NC; C set when the half is full (the object is left out)
slot:   ld b,a
        ld a,(V_N)
        add a,b
        cp 65
        jr nc,.full
        ld (V_N),a
        sub b
        ld b,a
        ld a,(V_P)
        add a,b
        or a                    ; NC
        ret
.full:  ld hl,V_DROP
        inc (hl)
        scf
        ret

; pal: V_PAL = the object's colour (IX+4): ink + 8 BRIGHT, << 4
pal:    ld a,(ix+4)
        and 0x47
        bit 6,a
        jr z,.d
        xor 0x48                ; bit 6 -> bit 3
.d:     rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        ret

; posy: V_Y = D + 16 (sprite y of the graphic's top row; the game's line table puts y at screen line y - 16)
posy:   ld a,d
        ld (V_YOBJ),a
        add a,16
        ld l,a
        ld a,0
        adc a,0
        ld h,a
        ld (V_Y),hl
        ret

; posx: A = the graphic's first byte column, signed (-3..31) -> V_X = 8 x column + 32
posx:   ld l,a
        ld h,0
        bit 7,a
        jr z,.p
        dec h
.p:     add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_X),hl
        ret

; attrs: sprite A at V_X + C, V_Y, palette V_PAL, pattern A (4-bit), hidden until shown; YTAB[A] = the object's y.
; A kept.
attrs:  nextreg 0x34,a
        ld b,a
        push hl
        ld l,a
        ld h,YTAB >> 8
        ld a,(V_YOBJ)
        ld (hl),a
        ld hl,(V_X)
        ld a,c
        add a,l
        ld l,a
        ld a,0
        adc a,h
        and 1
        ld h,a
        ld a,l
        nextreg 0x35,a
        ld a,(V_Y)
        nextreg 0x36,a
        ld a,(V_PAL)
        or h
        nextreg 0x37,a
        ld a,b
        srl a
        or 0x40                 ; 5th attribute byte, not visible
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca                    ; N6 into bit 6
        or 0x80                 ; 4-bit pattern
        ld h,a
        ld a,(V_Y + 1)
        and 1
        or h
        nextreg 0x39,a
        pop hl
        ld a,b
        ret

; patsel: A = slot -> pattern upload address at 4-bit pattern A. A kept.
patsel: push bc
        ld b,a
        srl a
        bit 0,b
        jr z,.e
        or 0x80
.e:     push bc
        ld bc,0x303B
        out (c),a
        pop bc
        ld a,b
        pop bc
        ret

; CONVB: the graphics byte at DE (DE + 1) -> 4 pattern bytes to port C (0x5B) through the table at tabh << 10. AF, HL lost.
        MACRO CONVB tabh
        ld a,(de)
        inc de
        ld l,a
        ld h,tabh
        add hl,hl
        add hl,hl
        outinb
        outinb
        outinb
        outinb
        ENDM

; the 16 x 16 left half of a 4-byte-wide graphic (type 0): bytes 0-1 of 16 rows
conv0:  ld b,16
.r:     CONVB TAB1 >> 10
        CONVB TAB1 >> 10
        inc de
        inc de
        djnz .r
        ret

; upload: A = slot, HL = atlas pattern -> the pattern's 128 bytes into pattern A (page at slot 2 for the copy).
; V_PAL = the painted bank when V_ENH and HL is a painted pattern (bit 0 of the look: the caller says, D = 1).
; A kept; BC, HL lost.
upload: call patsel
        push af
        push hl
        ld a,h                  ; page = ATLAS + HL >> 6, offset (HL & 63) x 128
        add a,a
        add a,a
        ld b,a
        ld a,l
        rlca
        rlca
        and 3
        or b
        add a,ATLAS
        nextreg 0x52,a
        ld a,l
        and 63
        ld h,a
        ld l,0
        srl h
        rr l                    ; x 128
        ld a,h
        or 0x40
        ld h,a
        ld c,0x5B               ; 128 bytes to port 0x5B, unrolled (16 T a byte at 28 MHz against OTIR's 21: the
        DUP 128                 ; plot windows' room for the row hooks' debt; the port decodes its low byte only)
        outi
        EDUP
        nextreg 0x52,ULA0
        pop hl
        pop af
        ret

; bank: HL = atlas pattern -> V_PAL = its painted palette bank
bank:   push hl
        push de
        ld de,BANKS
        add hl,de
        ld a,(hl)
        ld (V_PAL),a
        pop de
        pop hl
        ret

; two: A = first slot, HL = atlas pattern of the left half: both halves uploaded, attributes at V_X and V_X + 16;
; V_PAL each from its bank when D' (V_LOOK) is 1
two:    push af
        call upload
        ld b,a
        ld a,(V_LOOK)
        or a
        call nz,bank
        ld a,b
        ld c,0
        call attrs
        inc hl
        inc a
        call upload
        ld b,a
        ld a,(V_LOOK)
        or a
        call nz,bank
        ld a,b
        ld c,16
        call attrs
        pop af
        ret
V_LOOK: db 0

; orient: C = graphic n (0-63) -> B = 1 when it lies mirrored in RAM now, else 0 (ORI's byte of it compared)
orient: ld l,c
        ld h,0
        add hl,hl
        ld de,ORI
        add hl,de
        ld b,0
        ld a,(hl)
        cp 0xFF
        ret z                   ; the same both ways round
        ld e,a                  ; offset in the 48 bytes
        inc hl
        ld d,(hl)               ; its native value
        push de
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 16 n
        push hl
        add hl,hl
        pop de
        add hl,de               ; 48 n
        ld de,GFX1
        add hl,de
        pop de
        ld a,e
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a
        ld a,(hl)
        cp d
        ret z
        inc b
        ret

; large: C = graphic n, B = orientation, A = look -> HL = the left half's atlas pattern ((L 64 + n) 2 + o) 2
large:  ld l,a                  ; L
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 64 L
        ld a,c
        add a,l
        ld l,a
        add hl,hl               ; x 2
        ld a,b
        add a,l
        ld l,a
        add hl,hl               ; x 2
        ret

; flash: Enhanced, Stormlord in another colour than his own: palette bank 15, entry 1 = colour (IX+4) -> V_PAL
flash:  ld a,(ix+4)
        and 0x47
        bit 6,a
        jr z,.c
        xor 0x48
.c:     ld l,a
        ld h,COLRGB >> 8
        ld a,COLRGB & 0xFF
        add a,l
        ld l,a
        nextreg 0x43,0x20       ; edit the first sprite palette (the active one)
        nextreg 0x40,0xF1
        ld a,(hl)
        nextreg 0x41,a
        ld a,0xF0
        ld (V_PAL),a
        ret

; show0: A = frame, D = y, E = x (2-pixel units): 2 sprites
show0:  push af
        call posy
        ld a,e                  ; column floor((x - 0x40) / 4), signed (the clip paths draw it so)
        sub 0x40
        sra a
        sra a
        call posx
        call pal
        ld a,e                  ; pace target: a plot clipped at an edge (E < 0x40, E >= 0xB4) takes longer
        ld hl,TGT0C - D_PLOT
        cp 0x40
        jr c,.tg
        cp 0xB4
        jr nc,.tg
        ld hl,TGT0 - D_PLOT
.tg:    ld (V_TGT),hl
        pop af
        ld c,a
        ld a,(V_ENH)
        or a
        jr z,.def
        ld a,c                  ; Enhanced: the slot's source graphic from the copier's record
        and 7
        ld l,a
        ld h,SLOTSRC >> 8
        ld a,SLOTSRC & 0xFF
        add a,l
        ld l,a
        ld a,(hl)
        or a
        jr z,.def               ; not known: the default look
        ld c,a
        and 0x3F
        ld l,a                  ; n
        ld a,c
        rlca
        and 1
        ld b,a                  ; o
        ld c,l
        ld a,e                  ; the pixel x: 2 (x & 3) more than the byte column
        and 3
        add a,a
        ld hl,(V_X)
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a
        ld (V_X),hl
        ld l,c
        ld h,ITEM >> 8
        ld a,ITEM & 0xFF
        add a,l
        ld l,a
        ld a,(hl)
        cp 0xFF
        jr z,.lg
        add a,a                 ; item i: 512 + ((i 8 + v) 2 + o) 2
        add a,a
        add a,a
        ld l,a
        ld a,(ix+4)
        and 7
        or l
        ld l,a
        ld h,0
        add hl,hl
        ld a,b
        add a,l
        ld l,a
        add hl,hl
        ld de,P_ITEM
        add hl,de
        jr .up
.lg:    ld a,1
        call large
.up:    ld a,1
        ld (V_LOOK),a
        push hl
        ld a,2
        call slot
        pop hl
        ret c
        jp two
.def:   ld a,(V_ENH)            ; default: the plotted ink, converted (Enhanced: in the flash bank)
        or a
        call nz,flash
        ld a,c
        add a,0x7F
        ld h,a
        ld a,e
        and 3
        rrca
        rrca
        ld l,a                  ; HL = the graphic
        push hl
        ld a,2
        call slot
        pop de
        ret c
        call patsel
        push af
        ld c,0x5B
        push de
        call conv0              ; left: bytes 0-1
        pop de
        inc de
        inc de
        call conv0              ; right: bytes 2-3
        pop af
        ld c,0
        call attrs
        inc a
        ld c,16
        jp attrs

; colpos: the column of the byte-column plotters ((x - 0x40) & 0x7C) / 4 (no clipping), y, palette
colpos: push af
        call posy
        ld a,e
        sub 0x40
        and 0x7C
        rrca
        rrca
        call posx
        call pal
        pop af
        ret

; show1: A = frame, D = y, E = x: the solid type, graphic n = A & 0x3F, from the atlas: 2 sprites
show1:  call colpos
        and 0x3F
        ld c,a
        call orient
        ld a,(V_ENH)
        or a
        jr z,s1_def
        ld a,c                  ; Enhanced: Stormlord (1-0x18) in another colour than his own: the flash
        cp 0x19
        jr nc,s1_enh
        ld a,(ix+4)
        cp 0x47
        jr z,s1_enh
neg_flash:
        call flash
s1_def: xor a
        jr s1_go
s1_enh: ld a,1
s1_go:  ld (V_LOOK),a
        call large
        push hl
        ld a,2
        call slot
        pop hl
        ret c
        jp two

; show2: A = frame, D = y, E = x: record r = A & 0x0F, 2 bytes x 8 rows at 0xC71D + 64 r + 16 (x & 3): 1 sprite
show2:  call colpos
        ld c,a
        ld a,(V_ENH)
        or a
        jr z,.def
        ld a,c                  ; Enhanced: P_SMALL + 4 r + phase
        and 15
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 3
        or l
        ld l,a
        ld h,0
        ld de,P_SMALL
        add hl,de
        ld a,1
        ld (V_LOOK),a
        push hl
        ld a,1
        call slot
        pop hl
        ret c
        call upload
        ld b,a
        call bank
        ld a,b
        ld c,0
        jp attrs
.def:   ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,e
        and 3
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,0
        add hl,bc
        ld bc,0xC71D
        add hl,bc
        push hl
        ld a,1
        call slot
        pop de
        ret c
        call patsel
        push af
        ld c,0x5B
        ld b,8
.r:     CONVB TAB1 >> 10
        CONVB TAB1 >> 10
        djnz .r
        xor a
        ld b,64                 ; rows 8-15 transparent
.z:     out (c),a
        djnz .z
        pop af
        ld c,0
        jp attrs

; rowhide: the last redraw's sprites whose objects this row's clear has erased (y <= V_D) hidden
rowhide:
        ld a,(V_OLDN)
        ld c,a
        ld a,(V_HIDE)
        ld b,a
        ld a,(V_D)
        ld e,a
rh_l:   ld a,b
        cp c
        jr nc,rh_d
        ld a,(V_P)
        xor 64
        add a,b
        ld l,a
        ld h,YTAB >> 8
        ld a,(hl)
        cp e
        jr z,rh_h
        jr nc,rh_d              ; a lower row's: later
rh_h:   ld a,l
        nextreg 0x34,a
neg_rh: nextreg 0x38,0
        inc b
        jr rh_l
rh_d:   ld a,b
        ld (V_HIDE),a
        ret

; rowshow: this redraw's sprites made so far shown
rowshow:
        ld a,(V_N)
        ld c,a
        ld a,(V_SHOW)
        ld b,a
rs_l:   ld a,b
        cp c
        jr nc,rs_d
        ld a,(V_P)
        add a,b
        nextreg 0x34,a
        srl a
        or 0xC0                 ; visible, 5th attribute byte
neg_show:
        nextreg 0x38,a
        inc b
        jr rs_l
rs_d:   ld a,b
        ld (V_SHOW),a
        ret

; commit: the redraw's end: the rest shown and hidden, the halves swapped, the row hooks' test set
commit: call rowshow
        ld a,0xFF
        ld (V_D),a
        call rowhide
        ld a,(V_N)
        ld (V_OLDN),a
        xor a
        ld (V_N),a
        ld (V_HIDE),a
        ld (V_SHOW),a
        ld a,(V_P)
        xor 64
        ld (V_P),a
                                ; (falls into due)
; due: NextReg 0x7F = the y of the last redraw's next sprite to hide, less 1 (0 for y 0; 0xFF: none left)
due:    ld a,(V_HIDE)
        ld b,a
        ld a,(V_OLDN)
        cp b
        ld a,0xFF
        jr z,.w
        jr c,.w
        ld a,(V_P)
        xor 64
        add a,b
        ld l,a
        ld h,YTAB >> 8
        ld a,(hl)
        or a
        jr z,.w
        dec a
.w:     nextreg 0x7F,a
        ret

; fillrec: the slot copier's arguments on the stack (A at SP + 11, H at SP + 5): SLOTSRC[H - 0x7F] = n | o << 7
fillrec:
        ld hl,11
        add hl,sp
        ld a,(hl)               ; the graphic
        and 0x3F
        ld c,a
        ld hl,5
        add hl,sp
        ld a,(hl)               ; the slot's page
        sub 0x7F
        cp 8
        ret nc
        push af
        call orient
        pop af
        ld l,a
        ld h,SLOTSRC >> 8
        ld a,SLOTSRC & 0xFF
        add a,l
        ld l,a
        ld a,b
        rrca                    ; orientation into bit 7
        or c
        ld (hl),a
        ret

        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- setup (stub bank, 0xD000; the state page is at 0xE000 here) -----------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,paldef            ; the default look's palette, or Enhanced colours' (V_ENH)
        ld a,(V_ENH - 0x6000 + 0xE000)
        or a
        jr z,.p
        ld hl,palenh
.p:     ld b,0
.w:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .w
        nextreg 0x4B,0          ; 4-bit index 0 transparent
        nextreg 0x7F,0xFF       ; the row hooks' test: nothing to hide yet
        ld bc,0x243B
        ld a,0x7F
        out (c),a               ; and the port on it
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; the sprite clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, S over L over U, not over the border, sprite 127 on top
        ret
paldef: ds 256                  ; written by the build (nexclash/stormlord.py palettes)
palenh: ds 256
setup_end:

        SAVEBIN "sl_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sl_page.bin",0x6000,page_end-0x6000
        SAVEBIN "sl_setup.bin",0xD000,setup_end-0xD000

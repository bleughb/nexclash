; Stormlord (Hewson, 1989, 48K) - every figure of the play area as hardware sprites (games/stormlord.md).
; Each update the game redraws the play area row by row (0x8CDA): for a row it clears the rectangles of the
; objects it drew last time (0xFF4A), draws the row's tiles (0x8D82, SP as the data pointer), then plots the
; objects whose y it has reached through one dispatch, 0x9792 CALL nnnn, whose operand the game loads from
; the table at 0x97A1 by the object's type (IX+3 bits 7-6):
;   type 0 -> 0xDA90  32 x 16, OR, pre-shifted graphics at (0x7F + frame) x 256 + shift x 64 (2-pixel steps)
;   type 1 -> 0xDB68  24 x 16, solid (paper cleared), byte columns, graphics at 0xC9ED + (4 frame & 0xFF) x 12
;   type 2 -> 0xDBB0  16 x 8, OR, pre-shifted graphics at 0xC71D + (16 frame & 0xFF) x 4 + shift x 16
; Object entry (IX): flags, x (2-pixel units, 0x40 = column 0), y (screen line + 16), type | frame, colour.
; The table's three words point at the hooks here. A hook makes the object's sprites (the graphic the original
; would plot, from the same bytes, at the same place; ink = the object's own colour IX+4, BRIGHT from it; the
; solid type's paper black and opaque inside its 24 x 16 box), then runs the original plotter unchanged with D
; = 0xF0: the game's line table sends lines 0xF0-0xFF to 0x0000, the ROM, so every write of the plot is lost and
; every other effect of it stays (0x8DF8, the clip code it rewrites, B, C, E, A, F). What differs at the return
; to 0x9795 is dead there: D (POP DE at 0x9799), H, L (LD HL,0xFF49 at 0x9795), AF' (read only after the next
; EX AF,AF', whose code loads A and the flags first; games/stormlord.md "AF'"). R: no LD A,R in the game.
; The ULA keeps the scenery, panel and text; the attribute painter is not touched (it paints the cells the
; game paints, paper black).
; Sprites are double buffered: the hooks of one redraw write slots and 4-bit patterns of one half (0-63 or
; 64-127), hidden; the wrapper of the redraw (the three CALL 0x8CDA) shows them at its end and hides the other
; half. The full and play-area clears (0x70EA, 0xC705) hide every sprite.
; Pace: the plot hooks run at 28 MHz (the original plotter too) in a pace window that waits for the original
; plotter's time (card patch.pace-limiter); the commit's time goes into the debt.
;
; Sites (original bytes checked by nexclash/stormlord.py):
;   0x97A1 90 DA 68 DB B0 DB   the dispatch table            -> e_t0, e_t1, e_t2
;   0x882F CD DA 8C            CALL 0x8CDA (main loop)        -> CALL e_d1
;   0xF0E7 CD DA 8C            CALL 0x8CDA (bonus loop)       -> CALL e_d2
;   0x71AC CD DA 8C            CALL 0x8CDA (title)            -> CALL e_d3
;   0x70EA 21 FF 5A            LD HL,0x5AFF (screen clear)    -> JP e_cls
;   0xC705 21 00 58            LD HL,0x5800 (play area clear) -> JP e_clp
; Code: entries in the 48K ROM's free bytes at 0x386E (alt ROM image 1); the sprite work, the commit and the pace
; library in the state page (the stub bank's upper page 21), mapped at 0x6000 inside the hooks only (the game's
; interrupt handler lives at 0x730C, so only with interrupts off: the plot hooks and the commit; the clears,
; which can run with interrupts on, use no state).

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; state page, at slot 3 (0x6000) inside the hooks
ULA1    EQU 11          ; bank 5's upper page, slot 3's own
DA90    EQU 0xDA90
DB68    EQU 0xDB68
DBB0    EQU 0xDBB0
RET_PLOT EQU 0x9795     ; the dispatch's return address
GFX1    EQU 0xC9ED
GFX2    EQU 0xC71D
OFFLINE EQU 0xF0        ; a line whose 16 (8) successors the game's table sends to 0x0000

; state page (0x6000 inside the hooks)
TAB1    EQU 0x7000      ; 256 x 4: a graphics byte -> 4 pattern bytes, ink 1, paper 0 (transparent)
TAB2    EQU 0x7400      ; the same with paper 2 (black, opaque): the solid type
V_SPD   EQU 0x7E00      ; the caller's speed
V_P     EQU 0x7E01      ; the half the hooks write: 0 or 64
V_N     EQU 0x7E02      ; sprites written in it
V_OLDN  EQU 0x7E03      ; sprites shown in the other half
V_X     EQU 0x7E04      ; 2 bytes: x of the graphic's left edge, sprite coordinates
V_Y     EQU 0x7E06      ; 2 bytes: y of its top row, sprite coordinates
V_PAL   EQU 0x7E08      ; palette offset << 4
V_DROP  EQU 0x7E09      ; objects left out for want of a slot (the verifier reads it)
V_TGT   EQU 0x7E0A      ; 2 bytes: the type-0 plot's pace target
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
D_COMMIT EQU 8          ; the draw wrapper's 3.5 MHz parts, 1/16 lines
D_PLOT  EQU 26          ; a plot hook's time outside its window, 1/16 lines: the 3.5 MHz entry before the speed
                        ; switch (~171 T) and exit after it (~81 T), and the wait's poll ending half a line late on
                        ; average (~112 T); left out of each target (JNext pace 2026-12-01: busy thirds +2.4%
                        ; without it)

        INCLUDE "lib/hlib_speed.asm"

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
        LEAVE DA90, c_t0
c_t0:   push af
        push bc
        push de
        nextreg 0x53,STATE
        ld hl,(V_TGT)           ; the target show0 chose
        ld a,(V_SPD)
neg_pace:
        call hlib_pace_wait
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
        LEAVE DB68, c_t1
c_t1:   BACK TGT1 - D_PLOT

; ---- 0x97A5 table word 2: 0xDBB0 -> e_t2 ---------------------------------------------------------------------------
e_t2:   ENTER
        call show2
        LEAVE DBB0, c_t2
c_t2:   BACK TGT2 - D_PLOT

; ---- the three CALL 0x8CDA: the redraw, then the commit --------------------------------------------------------------
        MACRO DRAW cont, resume, negc
        ex (sp),hl              ; the redraw returns to the commit (no extra stack inside it)
        ld hl,cont
        ex (sp),hl
        jp 0x8CDA
cont:   push af
        push bc
        push de
        push ix
        nextreg 0x53,STATE
        HLIB_SPEED_IN V_SPD
        call hlib_debt_open
negc:   call commit
        ld a,D_COMMIT
        call hlib_debt_close
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop ix
        pop de
        pop bc
        pop af
        ld hl,resume            ; HL is loaded at the resume point (0x8832, 0xF0EA: LD HL,0x894A; 0x71B3)
        push hl
        ret
        ENDM

e_d1:   DRAW c_d1, 0x8832, neg_c1
e_d2:   DRAW c_d2, 0xF0EA, neg_c2
e_d3:   DRAW c_d3, 0x71AF, neg_c3

; ---- 0x70EA LD HL,0x5AFF: the screen clear hides every sprite ------------------------------------------------------
e_cls:  push af
        push bc
        HLIB_SPEED_IN_SP
neg_cls:
        call hidall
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
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld hl,0x5800
        jp 0xC708

; every sprite hidden (no state: interrupts may be on). A lost.
hidall: xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ret
rom_end:

; ---- the state page: sprite work, commit, pace library --------------------------------------------------------------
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

; attrs: sprite A at V_X + C, V_Y, palette V_PAL, pattern A (4-bit), hidden until the commit. A kept.
attrs:  nextreg 0x34,a
        ld b,a
        push hl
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

; show0: A = frame, D = y, E = x (2-pixel units): 2 sprites, the shifted graphic 4 x 16 at (0x7F + A) x 256 + (E & 3) x 64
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

; show1: A = frame, D = y, E = x: the solid type, 3 bytes x 16 rows at 0xC9ED + (4 A & 0xFF) x 12: 2 sprites
show1:  call colpos
        add a,a
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        add hl,hl
        add hl,bc               ; (4 A & 0xFF) x 12, as the plotter
        ld bc,GFX1
        add hl,bc
        push hl
        ld a,2
        call slot
        pop de
        ret c
        call patsel
        push af
        ld c,0x5B
        push de
        ld b,16                 ; left: bytes 0-1
.l:     CONVB TAB2 >> 10
        CONVB TAB2 >> 10
        inc de
        djnz .l
        pop de
        inc de
        inc de
        ld b,16                 ; right: byte 2, then 8 transparent pixels
.r:     CONVB TAB2 >> 10
        inc de
        inc de
        xor a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        djnz .r
        pop af
        ld c,0
        call attrs
        inc a
        ld c,16
        jp attrs

; show2: A = frame, D = y, E = x: 2 bytes x 8 rows at 0xC71D + (16 A & 0xFF) x 4 + (x & 3) x 16: 1 sprite
show2:  call colpos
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
        ld bc,GFX2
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

; commit: show the half the hooks wrote, hide what the other half showed, swap
commit: ld a,(V_N)
        or a
        jr z,cm_hide
        ld b,a
        ld a,(V_P)
cm_s:     nextreg 0x34,a
        ld c,a
        srl a
        or 0xC0                 ; visible, 5th attribute byte
neg_show:
        nextreg 0x38,a
        ld a,c
        inc a
        djnz cm_s
cm_hide:  ld a,(V_OLDN)
        or a
        jr z,cm_flip
        ld b,a
        ld a,(V_P)
        xor 64
cm_h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz cm_h
cm_flip:  ld a,(V_N)
        ld (V_OLDN),a
        xor a
        ld (V_N),a
        ld a,(V_P)
        xor 64
        ld (V_P),a
        ret

        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- setup (stub bank, 0xD000; the state page is at 0xE000 here) -----------------------------------------------------
        ORG 0xD000
setup:  ld hl,TAB1 - 0x6000 + 0xE000      ; the two tables: byte b -> pixels 7..0 as nibbles
        ld de,TAB2 - 0x6000 + 0xE000
        ld c,0
.t:     ld b,4
        ld a,c
.t2:    push bc
        ld c,a
        ld b,0                  ; TAB1 nibble pair
        ld a,0                  ; TAB2 nibble pair
        sla c
        jr c,.i1
        or 0x20
        jr .n1
.i1:    set 4,b
        or 0x10
.n1:    sla c
        jr c,.i2
        or 0x02
        jr .n2
.i2:    set 0,b
        or 0x01
.n2:    ld (de),a
        inc de
        ld (hl),b
        inc hl
        ld a,c
        pop bc
        djnz .t2
        inc c
        jr nz,.t
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n: index 1 = Spectrum colour n (BRIGHT n >= 8), index 2 = black
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        add a,2
        nextreg 0x40,a
        nextreg 0x41,0
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit index 0 transparent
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
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sl_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sl_page.bin",0x6000,page_end-0x6000
        SAVEBIN "sl_setup.bin",0xD000,setup_end-0xD000

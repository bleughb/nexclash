; El Misterio del Nilo (Zigurat, 48K) - every moving figure as hardware sprites (games/el_misterio_del_nilo.md).
; Every game address is a SITE_* name (docs/sites/el_misterio_del_nilo.json).
; The game redraws a dirty window (x0 cells, y0 px, w cells, h px) into a buffer from a tile map, composes each figure of
; a stack of object records into it (mask, graphic byte pairs, column by column), then copies the window to the screen.
; The patch:
; - the composer's store becomes CP (HL) (same timing): the buffer keeps the scenery only;
; - e_fig (the CALL of the per-figure set-up): the set-up runs, then the record (IX: +1 x cells, +2 y px, +5 columns,
;   +6 lines, +7/8 graphic) becomes 16 x 16 sprites (4-bit patterns: ink where graphic = 1, black where mask = 0 and
;   graphic = 0), hidden under foreground tiles when the figure is behind them (window depth variable = 0);
; - e_win (window set-up): every shown figure overlapping the new window is marked dead (it is redrawn or gone);
; - e_commit (the copier's exit): dead figures' sprites hidden, new figures' shown, in one step with the new scenery;
; - e_room (the full-screen room copy): every figure dead and committed.
; Hooks are in the alt ROM image at ROM_ORG; the work is in the state page, mapped at slot 0 (0x0000) inside the hooks.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
T1H     EQU 0x10        ; not-address: high byte of table 1 in the state page
FIGS    EQU 0x1800      ; not-address: 32 figures of 8 bytes: state, x0, y0, x1, y1
SPOWN   EQU 0x1900      ; not-address: 128 sprite owners (figure index + 1, 0 free)
SPATT   EQU 0x1A00      ; not-address: 128 x 5 attribute bytes
PATBUF  EQU 0x1D00      ; not-address: the pattern being made, 128 bytes
V_SPD   EQU 0x1E00      ; not-address: the caller's speed
V_DROP  EQU 0x1E01      ; figures or sprites left out (no room)
V_COLS  EQU 0x1E02
V_LINES EQU 0x1E03
V_XC    EQU 0x1E04
V_Y     EQU 0x1E05
V_SRC   EQU 0x1E06      ; 2
V_PAL   EQU 0x1E08
V_BEHIND EQU 0x1E09
V_OWN   EQU 0x1E0A
V_FIG   EQU 0x1E0B      ; 2: the figure's entry
V_NBX   EQU 0x1E0D
V_NBY   EQU 0x1E0E
V_BX    EQU 0x1E0F
V_BY    EQU 0x1E10
V_L     EQU 0x1E11
V_J     EQU 0x1E12
V_P0    EQU 0x1E13      ; 2
V_P1    EQU 0x1E15      ; 2
V_LN    EQU 0x1E17
V_ROWMAP EQU 0x1E19     ; 2
V_ANY   EQU 0x1E1B
V_SPR   EQU 0x1E1C
V_MAPO  EQU 0x1E1D
V_SEG   EQU 0x1E1E
V_BLK   EQU 0x1E1F
V_FN    EQU 0x1E23      ; figure entries in use lie below this one
V_SP    EQU 0x1E21      ; 2: the stack pointer while PATBUF is cleared
V_TOP   EQU 0x1E20      ; sprites in use lie below this one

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

        ORG 0x386E
; ---- CALL figure.setup -> CALL e_fig: the set-up, then the figure's sprites (IX = the record) ----
; The set-up runs at 28 MHz too, with the ROM mapped as it was: that time pays for the hook's own.
e_fig:  ENTER
        nextreg HW_NR_MMU0,ROMPG
        pop hl
        pop de
        pop bc
        pop af
        call SITE_LOCAL_FIGURE_SETUP
        push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
neg_fig:
        call fig_make
        LEAVE
        ret
; ---- LD (cell),HL -> CALL e_win: the displaced store, then the overlap marking ----
e_win:  ld (SITE_LOCAL_WINDOW_CELL),hl
        ENTER
neg_win:
        call win_mark
        LEAVE
        ret
; ---- JP copier.next -> JP e_commit ----
e_commit:
        ENTER
neg_commit:
        call commit
        LEAVE
        jp SITE_LOCAL_COPIER_NEXT
; ---- CALL room.copy -> CALL e_room ----
e_room: ENTER
neg_room:
        call clear_all
        LEAVE
        jp SITE_LOCAL_ROOM_COPY
rom_end:

; ---- the state page ----
        ORG 0
; fig_make: IX = the record. Keeps nothing.
fig_make:
        ld a,(ix+5)
        or a
        ret z
        ld (V_COLS),a
        ld a,(ix+6)
        or a
        ret z
        ld (V_LINES),a
        ld a,(ix+1)
        ld (V_XC),a
        ld a,(ix+2)
        ld (V_Y),a
        ld l,(ix+7)
        ld h,(ix+8)
        ld (V_SRC),hl
        push ix
        pop hl
        ld a,1 << 4
        ld de,SITE_LOCAL_OBJECTS_TABLE + 13 * 8
        or a
        sbc hl,de
        jr c,.cl
        ld a,2 << 4
        ld de,13 * 3
        or a
        sbc hl,de
        jr c,.cl
        ld a,3 << 4
.cl:    ld (V_PAL),a
        ld a,(SITE_LOCAL_WINDOW_DEPTH)
        ld (V_BEHIND),a
        ld hl,FIGS              ; a free figure entry
        ld de,8
        ld b,32
.f:     ld a,(hl)
        or a
        jr z,.got
        add hl,de
        djnz .f
        ld hl,V_DROP
        inc (hl)
        ret
.got:   ld (V_FIG),hl
        ld a,l
        rrca
        rrca
        rrca
        and 31
        inc a
        ld (V_OWN),a
        ld (hl),3               ; new, not shown yet
        ld c,a
        ld a,(V_FN)
        cp c
        jr nc,.fn
        ld a,c
        ld (V_FN),a
.fn:
        inc hl
        ld a,(V_XC)
        ld (hl),a
        inc hl
        ld a,(V_Y)
        ld (hl),a
        inc hl
        ld a,(V_XC)
        ld b,a
        ld a,(V_COLS)
        add a,b
        ld (hl),a
        inc hl
        ld a,(V_Y)
        ld b,a
        ld a,(V_LINES)
        add a,b
        jr nc,.y1
        ld a,255
.y1:    ld (hl),a
        ld a,(V_COLS)
        inc a
        srl a
        ld (V_NBX),a
        ld a,(V_LINES)
        add a,15
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (V_NBY),a
        xor a
        ld (V_BY),a
.by:    xor a
        ld (V_BX),a
.bx:    call block
        ld a,(V_BX)
        inc a
        ld (V_BX),a
        ld hl,V_NBX
        cp (hl)
        jr c,.bx
        ld a,(V_BY)
        inc a
        ld (V_BY),a
        ld hl,V_NBY
        cp (hl)
        jr c,.by
        ret

; block: the 16 x 16 sprite at (V_BX, V_BY) of the figure
block:  ld (V_SP),sp            ; PATBUF cleared by pushes (the game runs with interrupts off, checked at every hook)
        ld sp,PATBUF + 128
        ld de,0
        DUP 64
        push de
        EDUP
        ld sp,(V_SP)
        xor a
        ld (V_ANY),a
        ld a,(V_BY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_L),a
        ld l,a                  ; column 2bx at line L: SRC + 2 * (2bx * lines + L)
        ld h,0
        ld a,(V_BX)
        add a,a
        ld b,a
        ld a,(V_LINES)
        ld e,a
        ld d,0
        or a
        jr z,.m0
.mul:   ld a,b
        or a
        jr z,.m0
        add hl,de
        dec b
        jr .mul
.m0:    add hl,hl
        ld de,(V_SRC)
        add hl,de
        ld (V_P0),hl
        ld a,(V_LINES)
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        ld (V_P1),hl
        ld a,(V_LINES)          ; the block's lines: 16, or what is left
        ld hl,V_L
        sub (hl)
        cp 17
        jr c,.n16
        ld a,16
.n16:   ld (V_J),a
        push ix
        push iy
        ld ix,(V_P0)
        ld de,PATBUF
        xor a
        ld (V_MAPO),a
        call strip
        ld a,(V_BX)             ; the second column, when the figure has one there
        add a,a
        inc a
        ld hl,V_COLS
        cp (hl)
        jr nc,.one
        ld ix,(V_P1)
        ld de,PATBUF + 4
        ld a,2
        ld (V_MAPO),a
        call strip
.one:   pop iy
        pop ix
.done:  ld a,(V_ANY)
        or a
        ret z                   ; nothing to see in this block: no sprite
        ld hl,SPOWN             ; a free sprite
        ld b,128
.s:     ld a,(hl)
        or a
        jr z,.sg
        inc hl
        djnz .s
        ld hl,V_DROP
        inc (hl)
        ret
.sg:    ld a,(V_OWN)
        ld (hl),a
        ld de,SPOWN
        or a
        sbc hl,de
        ld a,l                  ; sprite index = pattern index
        ld (V_SPR),a
        ld c,a
        ld hl,V_TOP
        cp (hl)
        jr c,.top
        inc a
        ld (hl),a
        ld a,c
.top:
        srl a
        bit 0,c
        jr z,.u
        or 0x80
.u:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,PATBUF
        ld c,0x5B               ; not-address: 128 bytes to port 0x5B
        DUP 128
        outi
        EDUP
        ld a,(V_SPR)            ; the attributes (5 bytes) into SPATT + 5 * sprite
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,SPATT
        add hl,de
        ex de,hl                ; DE = attribute record
        ld a,(V_BX)             ; x = 32 + 8 * (xc + 2bx)
        add a,a
        ld b,a
        ld a,(V_XC)
        add a,b
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld a,l
        ld (de),a               ; A0
        inc de
        ld a,(V_BY)             ; y = 32 + Y + 16 * by
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_Y)
        add a,b
        add a,32
        ld (de),a               ; A1
        inc de
        ld a,(V_PAL)
        or h                    ; palette offset | x bit 8
        ld (de),a               ; A2
        inc de
        ld a,(V_SPR)
        srl a
        or 0xC0                 ; visible, attribute 4 follows
        ld (de),a               ; A3
        inc de
        ld a,(V_SPR)
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit; N6
        ld (de),a               ; A4
        ret

; strip: a column of the block, V_J lines: IX = its (mask, graphic) pairs, DE = its place in PATBUF (8 bytes a line), V_MAPO = 0 / 2:
; its map entry past the block's first. The foreground bit is asked once for each tile the column crosses; a hidden piece stays 0.
strip:  ld a,(V_J)
        ld iyh,a                ; lines left
        ld a,(V_Y)
        ld hl,V_L
        add a,(hl)
        ld (V_LN),a             ; the screen line
.seg:   ld a,(V_LN)
        and 7
        ld b,a
        ld a,8
        sub b                   ; lines to the tile's end
        cp iyh
        jr c,.s1
        ld a,iyh
.s1:    ld iyl,a
        ld (V_SEG),a
        ld a,(V_BEHIND)
        or a
        jr nz,.l
        ld a,(V_LN)             ; the map entry
        rrca
        rrca
        rrca
        and 31
        ld h,a
        ld l,0
        srl h
        rr l
        srl h
        rr l
        ld bc,SITE_LOCAL_TILEMAP_BASE
        add hl,bc
        ld a,(V_XC)
        ld b,a
        ld a,(V_BX)
        add a,a
        add a,b
        add a,a
        ld c,a
        ld b,0
        add hl,bc
        ld a,(V_MAPO)
        ld c,a
        add hl,bc
        bit 7,(hl)
        jr z,.l
        ld a,(V_SEG)            ; behind a foreground tile: past it
        add a,a
        ld c,a
        add ix,bc
        add a,a
        add a,a
        add a,e
        ld e,a
        jr .next
.l:     ld b,(ix+1)
        ld a,(ix+0)
        or b
        cpl
        ld c,a                  ; black bits
        ld l,b                  ; ink bits
        or b
        jr z,.none
        ld a,1
        ld (V_ANY),a
        ld h,T1H
        ld b,h
        DUP 3
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc e
        inc h
        inc b
        EDUP
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        ld a,e
        add a,5
        jr .d
.none:  ld a,e
        add a,8
.d:     ld e,a
        inc ix
        inc ix
        dec iyl
        jr nz,.l
.next:  ld a,(V_SEG)
        ld b,a
        ld hl,V_LN
        add a,(hl)
        ld (hl),a
        ld a,iyh
        sub b
        ld iyh,a
        jp nz,.seg
        ret

; win_mark: every shown figure overlapping the window becomes dead (2)
win_mark:
        ld a,(V_FN)
        or a
        ret z
        ld b,a
        push ix
        ld ix,FIGS
        ld a,(SITE_LOCAL_WINDOW_VARS)
        ld c,a
        ld a,(SITE_LOCAL_WINDOW_VARS + 2)
        add a,c
        ld d,a                  ; D = window x1, C = x0
        ld a,(SITE_LOCAL_WINDOW_VARS + 1)
        ld e,a                  ; E = y0
        ld a,(SITE_LOCAL_WINDOW_VARS + 3)
        add a,e
        jr nc,.h
        ld a,255
.h:     ld h,a                  ; H = window y1
.f:     ld a,(ix+0)
        dec a
        jr nz,.n                ; not shown
        ld a,(ix+1)             ; fig x0 < window x1
        cp d
        jr nc,.n
        ld a,c                  ; window x0 < fig x1
        cp (ix+3)
        jr nc,.n
        ld a,(ix+2)             ; fig y0 < window y1
        cp h
        jr nc,.n
        ld a,e                  ; window y0 < fig y1
        cp (ix+4)
        jr nc,.n
        ld (ix+0),2
.n:     push de
        ld de,8
        add ix,de
        pop de
        djnz .f
        pop ix
        ret

; clear_all: every shown figure dead, then the commit
clear_all:
        ld hl,FIGS
        ld de,8
        ld b,32
.f:     ld a,(hl)
        dec a
        jr nz,.n
        ld (hl),2
.n:     add hl,de
        djnz .f
        ; falls into commit

; commit: dead figures' sprites hidden and freed, new figures' sprites shown
commit: ld hl,SPOWN
        ld bc,0                 ; C = the sprite, B = one past the last still in use
        ld a,(V_TOP)
        or a
        jr z,.figs
.s:     ld a,(hl)
        or a
        jr z,.n
        ld b,c
        inc b
        dec a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,FIGS >> 8
        ld a,(de)               ; figure state
        cp 2
        jr z,.hide
        cp 3
        jr nz,.n
        push hl                 ; show: the five attribute bytes
        ld a,c
        nextreg 0x34,a
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,SPATT
        add hl,de
        ld a,(hl)
        nextreg 0x35,a
        inc hl
        ld a,(hl)
        nextreg 0x36,a
        inc hl
        ld a,(hl)
        nextreg 0x37,a
        inc hl
        ld a,(hl)
        nextreg 0x38,a
        inc hl
        ld a,(hl)
        nextreg 0x39,a
        pop hl
        jr .n
.hide:  ld a,c
        nextreg 0x34,a
        nextreg 0x38,0          ; attribute 3: not visible
        ld (hl),0
.n:     inc hl
        inc c
        ld a,(V_TOP)
        cp c
        jr nz,.s
        ld a,b
        ld (V_TOP),a
.figs:  ld hl,FIGS              ; states: 2 -> free, 3 -> shown
        ld a,(V_FN)
        or a
        ret z
        ld b,a
        ld de,8
        ld c,0                  ; one past the last entry still in use
.t:     ld a,(hl)
        or a
        jr z,.w
        cp 2
        jr nz,.u
        ld (hl),0
        jr .w
.u:     ld (hl),1
        ld a,(V_FN)
        sub b
        inc a
        ld c,a
.w:     add hl,de
        djnz .t
        ld a,c
        ld (V_FN),a
        ret
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; class n: index 16 n + 1 = ink, + 2 = black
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
        xor a
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 4
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, S over L over U
        ret
colours:                        ; RRRGGGBB: 0 -, 1 small figures, 2 explorers, 3 other large figures
        db 0x00,0xFC,0xFF,0xE3
setup_end:

        SAVEBIN "elmn_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "elmn_page.bin",0,page_end
        SAVEBIN "elmn_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

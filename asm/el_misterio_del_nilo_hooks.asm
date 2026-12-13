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
V_PP    EQU 0x1E17      ; 2
V_ROWMAP EQU 0x1E19     ; 2
V_ANY   EQU 0x1E1B
V_SPR   EQU 0x1E1C
V_VIS0  EQU 0x1E1D
V_VIS1  EQU 0x1E1E
V_BLK   EQU 0x1E1F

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
e_fig:  call SITE_LOCAL_FIGURE_SETUP
        ENTER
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
block:  ld hl,PATBUF
        ld de,PATBUF + 1
        ld bc,127
        ld (hl),0
        ldir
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
        ld hl,PATBUF
        ld (V_PP),hl
        xor a
        ld (V_J),a
.line:  ld a,(V_L)
        ld hl,V_LINES
        cp (hl)
        jp nc,.done
        ld a,(V_Y)              ; map row of this line
        ld hl,V_L
        add a,(hl)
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
        ld de,SITE_LOCAL_TILEMAP_BASE
        add hl,de
        ld a,(V_XC)
        ld b,a
        ld a,(V_BX)
        add a,a
        add a,b
        add a,a
        ld e,a
        ld d,0
        add hl,de               ; map entry of column 2bx
        ld c,0xFF               ; visibility of column 2bx and 2bx + 1
        ld a,(V_BEHIND)
        or a
        jr nz,.v0
        bit 7,(hl)
        jr z,.v0
        ld c,0
.v0:    ld a,c
        ld (V_VIS0),a
        ld c,0xFF
        ld a,(V_BEHIND)
        or a
        jr nz,.v1
        inc hl
        inc hl
        bit 7,(hl)
        jr z,.v1
        ld c,0
.v1:    ld a,c
        ld (V_VIS1),a
        ld a,(V_BX)             ; column 0 present
        add a,a
        ld b,a
        ld a,(V_COLS)
        cp b
        jr z,.c1
        jr c,.c1
        ld hl,(V_P0)
        ld a,(V_VIS0)
        ld c,a
        ld de,(V_PP)
        call colb
.c1:    ld a,(V_BX)
        add a,a
        inc a
        ld b,a
        ld a,(V_COLS)
        cp b
        jr z,.c2
        jr c,.c2
        ld hl,(V_P1)
        ld a,(V_VIS1)
        ld c,a
        ld de,(V_PP)
        inc de
        inc de
        inc de
        inc de
        call colb
.c2:    ld hl,(V_P0)
        inc hl
        inc hl
        ld (V_P0),hl
        ld hl,(V_P1)
        inc hl
        inc hl
        ld (V_P1),hl
        ld hl,(V_PP)
        ld de,8
        add hl,de
        ld (V_PP),hl
        ld hl,V_L
        inc (hl)
        ld hl,V_J
        inc (hl)
        ld a,(hl)
        cp 16
        jp c,.line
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
        srl a
        bit 0,c
        jr z,.u
        or 0x80
.u:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,PATBUF
        ld bc,0x805B            ; not-address: 128 bytes to port 0x5B
        otir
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

; colb: HL = the column's (mask, graphic) pair, C = visibility mask (FF / 00), DE = four pattern bytes. Sets V_ANY.
colb:   ld a,(hl)
        inc hl
        ld b,(hl)
        or b
        cpl
        and c
        ld l,a                  ; black bits
        ld a,b
        and c                   ; ink bits
        ld c,l
        ld l,a
        or c
        jr z,.n
        ld a,1
        ld (V_ANY),a
.n:     ld h,T1H
        ld b,T1H
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc de
        inc h
        inc b
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc de
        inc h
        inc b
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc de
        inc h
        inc b
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        ret

; win_mark: every shown figure overlapping the window becomes dead (2)
win_mark:
        push ix
        ld ix,FIGS
        ld b,32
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
        ld c,0
.s:     ld a,(hl)
        or a
        jr z,.n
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
        ld a,c
        cp 128
        jr nz,.s
        ld hl,FIGS              ; states: 2 -> free, 3 -> shown
        ld de,8
        ld b,32
.t:     ld a,(hl)
        cp 2
        jr nz,.u
        ld (hl),0
        jr .w
.u:     cp 3
        jr nz,.w
        ld (hl),1
.w:     add hl,de
        djnz .t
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

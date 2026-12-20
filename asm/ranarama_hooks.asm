; Ranarama (Hewson, 48K) - the moving figures as hardware sprites (games/ranarama.md).
; Every game address is a SITE_* name (docs/sites/ranarama.json); hardware values are HW_* names.
; The game restores its work buffer from a clean copy, plots each figure into it with one plotter (IX = a record of
; 8-pixel strips: x offset, y offset, flags + height, one byte a row; flags bit 7 = clear-under-shape, else OR), then
; copies the window to the screen. The patch:
;   the work buffer stays the game's own (figures in it, read back as the original reads them);
; - e_fig1/2/3 (the three figure CALLs of the plotter): the plotter runs as it is, then the record becomes one or two
;   16 x 16 sprites (4-bit
;   patterns: the colour of the screen cell the figure sits in at that moment: ink where an OR strip sets a pixel,
;   paper where a clear strip clears one; a figure over cells of several colours takes its most common one, black
;   cells left out; palette 1-15 = the Spectrum colours, 8 = black);
; - e_copy (the copier's entry): the copier runs from the clean copy (scenery only) instead of the work buffer, then the frame's sprites are shown and the rest hidden (patterns are
;   double-buffered: 0-63 / 64-127), the sprite clip window set to the game window;
; - e_room (whole-room show) and e_cls (screen clear): every sprite hidden first.
; Hooks are in the alt ROM image at ROM_ORG; the work is in the state page, mapped at slot 0 inside the hooks.
; Interrupts stay as the caller has them: the game's IM 2 handler reads and writes RAM above 0x4000 only.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
WORK    EQU 0x1000      ; not-address: 16 x 32 pixel bytes of the figure being made
SPATT   EQU 0x1400      ; not-address: 64 x 5 attribute bytes of this frame's sprites
V_SPD   EQU 0x1E00      ; the caller's speed
V_CLASS EQU 0x1E01
V_IX    EQU 0x1E02      ; 2: the record
V_IXO   EQU 0x1E04      ; 2: IX as the plotter left it
V_CNT   EQU 0x1E06      ; sprites made this frame
V_PREV  EQU 0x1E07      ; sprites shown now
V_BASE  EQU 0x1E08      ; pattern base of this frame: 0 or 64
V_DROP  EQU 0x1E09      ; figures left out (no room or too large)
V_MINX  EQU 0x1E0A      ; biased (xor 0x80) bounds
V_MINY  EQU 0x1E0B
V_MAXX  EQU 0x1E0C
V_MAXY  EQU 0x1E0D
V_NSPR  EQU 0x1E0E
V_X     EQU 0x1E10      ; 2
V_Y     EQU 0x1E12      ; 2
HLIB_V_R EQU 0x1E14     ; 3: R at entry, R to set, A at the exit
V_WX0   EQU 0x1E18      ; 2: the window in sprite coordinates, x1 / y1 exclusive
V_WX1   EQU 0x1E1A      ; 2
V_WY0   EQU 0x1E1C      ; 2
V_WY1   EQU 0x1E1E      ; 2
V_XA    EQU 0x1E20      ; 2: the figure's box inside the window
V_XB    EQU 0x1E22      ; 2
V_YA    EQU 0x1E24      ; 2
V_YB    EQU 0x1E26      ; 2
V_ATTR  EQU 0x1E28      ; the figure's colour cell (attribute AND 0x7F)
V_NC    EQU 0x1E29
V_NR    EQU 0x1E2A
V_SY    EQU 0x1E2B
COUNTS  EQU 0x1B00      ; not-address: 128 x 2 pixel counts by attribute
CMAP    EQU 0x1D00      ; not-address: work value 0 / 1 ink / 2 paper -> palette index (256-aligned)
D_FIG   EQU 83          ; not-address: R deltas (mod 128), measured by the verifier (hooklib.r_check)
D_COPY  EQU 89          ; not-address
D_COPY2 EQU 96          ; not-address: the copy of another buffer
D_ROOM  EQU 107          ; not-address
D_CLS   EQU 107          ; not-address
MAXSPR  EQU 64          ; not-address: sprites a frame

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
; fig_make: IX = the record. Keeps nothing.
fig_make:
        ld b,(ix+0)
        ld a,b
        or a
        ret z
        ld a,0xFF
        ld (V_MINX),a
        ld (V_MINY),a
        xor a
        ld (V_MAXX),a
        ld (V_MAXY),a
        push ix
        pop hl
        inc hl
.b1:    ld a,(hl)               ; x offset (signed), biased
        xor 0x80
        ld c,a
        ld a,(V_MINX)
        cp c
        jr c,.x1
        ld a,c
        ld (V_MINX),a
.x1:    ld a,c
        add a,8
        ld c,a
        ld a,(V_MAXX)
        cp c
        jr nc,.x2
        ld a,c
        ld (V_MAXX),a
.x2:    inc hl
        ld a,(hl)               ; y offset (signed), biased
        xor 0x80
        ld c,a
        ld a,(V_MINY)
        cp c
        jr c,.y1
        ld a,c
        ld (V_MINY),a
.y1:    inc hl
        ld a,(hl)
        and 63
        ld e,a
        add a,c
        ld c,a
        ld a,(V_MAXY)
        cp c
        jr nc,.y2
        ld a,c
        ld (V_MAXY),a
.y2:    inc hl
        ld d,0
        add hl,de
        djnz .b1
        ld a,(V_MINX)           ; width at most 16, height 1 to 32
        ld c,a
        ld a,(V_MAXX)
        sub c
        cp 17
        jr nc,.drop
        ld a,(V_MINY)
        ld c,a
        ld a,(V_MAXY)
        sub c
        ret z
        cp 33
        jr nc,.drop
        ld c,1
        cp 17
        jr c,.n1
        inc c
.n1:    ld a,c
        ld (V_NSPR),a
        ld a,(V_CNT)
        add a,c
        cp MAXSPR+1
        jr c,.room
.drop:  ld hl,V_DROP
        inc (hl)
        ret
.room:  ld hl,WORK              ; clear the work image
        ld de,WORK+1
        ld bc,511
        ld (hl),0
        ldir
        ld b,(ix+0)             ; pass 2: the strips into the work image
        push ix
        pop de
        inc de
.p:     push bc
        ld a,(de)
        xor 0x80
        ld hl,V_MINX
        sub (hl)
        ld c,a                  ; column 0-8
        inc de
        ld a,(de)
        xor 0x80
        ld hl,V_MINY
        sub (hl)                ; row 0-31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        add a,c
        ld l,a
        ld a,h
        add a,WORK >> 8
        ld h,a
        inc de
        ld a,(de)
        inc de
        ld c,1                  ; OR / store strip: ink
        bit 7,a
        jr z,.v
        inc c                   ; clear strip: black
.v:     and 63
        jr z,.e
        ld b,a
.r:     push bc
        push hl
        ld a,(de)
        inc de
        ld b,8
.bit:   add a,a
        jr nc,.z
        ld (hl),c
.z:     inc hl
        djnz .bit
        pop hl
        ld bc,16
        add hl,bc
        pop bc
        djnz .r
.e:     pop bc
        djnz .p
        ; position: x = 32 + 8 col + figure x + min x; y = 32 + row + signed(figure y + min y)
        ld a,(SITE_LOCAL_WINDOW_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        ld de,(SITE_LOCAL_FIGURE_X)
        add hl,de
        ld a,(V_MINX)
        xor 0x80
        ld e,a
        rlca
        sbc a,a
        ld d,a
        add hl,de
        ld (V_X),hl
        ld a,(V_MINY)
        xor 0x80
        ld c,a
        ld a,(SITE_LOCAL_FIGURE_Y)
        add a,c
        ld e,a                  ; the plotter's rule: above the row limit the row is negative
        ld d,0
        ld a,(SITE_LOCAL_FIGURE_YLIMIT)
        cp e
        jr nc,.yp
        dec d
.yp:
        ld a,(SITE_LOCAL_WINDOW_ROW)
        ld l,a
        ld h,0
        add hl,de
        ld de,32
        add hl,de
        ld (V_Y),hl
.neg_colour:
        call colour
        ld hl,WORK
        ld d,CMAP >> 8
.s:     ld a,(V_CNT)            ; pattern N = base + count
        ld c,a
        ld a,(V_BASE)
        add a,c
        ld c,a
        rrca                    ; 4-bit pattern N: slot N >> 1, bit 7 = N & 1
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld b,128
.k:     ld e,(hl)               ; work values through CMAP: two pixels a byte
        inc hl
        ld a,(de)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,(hl)
        ex de,hl
        or (hl)
        ex de,hl
        inc hl
        out (0x5B),a            ; not-address: the sprite pattern port
        djnz .k
        push hl
        ld a,(V_CNT)            ; attribute bytes at SPATT + 5 count
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,SPATT
        add hl,de
        ld de,(V_X)
        ld (hl),e               ; 0: x
        inc hl
        ld de,(V_Y)
        ld (hl),e               ; 1: y
        inc hl
        ld a,(V_X+1)            ; 2: palette offset 0, x bit 8
        and 1
        ld (hl),a
        inc hl
        ld a,c                  ; 3: visible, attribute 4 follows, pattern N >> 1
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,c                  ; 4: 4-bit, N & 1, y bit 8
        and 1
        rrca
        rrca
        or 0x80
        ld b,a
        ld a,d
        and 1
        or b
        ld (hl),a
        ld hl,(V_Y)             ; the next sprite 16 rows down
        ld de,16
        add hl,de
        ld (V_Y),hl
        ld hl,V_CNT
        inc (hl)
        pop hl
        ld a,(V_NSPR)
        dec a
        ld (V_NSPR),a
        ld d,CMAP >> 8
        jr nz,.s
        ret

; colour: the figure's colour cell -> CMAP+1 (ink) and CMAP+2 (paper) palette indices. The cell is the screen
; attribute under the figure's visible pixels (inside the window); over cells of several colours the one under the
; most pixels (ties: the lower attribute), black cells (ink and paper 0) left out.
colour: ld a,(SITE_LOCAL_WINDOW_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        ld (V_WX0),hl
        ex de,hl
        ld a,(SITE_LOCAL_WINDOW_WIDTH)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld (V_WX1),hl
        ld a,(SITE_LOCAL_WINDOW_ROW)
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        ld (V_WY0),hl
        ld a,(SITE_LOCAL_WINDOW_ROWS)
        ld e,a
        ld d,0
        add hl,de
        ld (V_WY1),hl
        ld hl,(V_X)             ; x: [max(x, wx0), min(x + width, wx1))
        ld de,(V_WX0)
        call max16
        ld (V_XA),hl
        ld a,(V_MINX)
        ld c,a
        ld a,(V_MAXX)
        sub c
        ld e,a
        ld d,0
        ld hl,(V_X)
        add hl,de
        ld de,(V_WX1)
        call min16
        ld (V_XB),hl
        ld de,(V_XA)
        or a
        sbc hl,de
        jp m,.none
        jp z,.none
        ld hl,(V_Y)             ; y: [max(y, wy0), min(y + height, wy1))
        ld de,(V_WY0)
        call max16
        ld (V_YA),hl
        ld a,(V_MINY)
        ld c,a
        ld a,(V_MAXY)
        sub c
        ld e,a
        ld d,0
        ld hl,(V_Y)
        add hl,de
        ld de,(V_WY1)
        call min16
        ld (V_YB),hl
        ld de,(V_YA)
        or a
        sbc hl,de
        jp m,.none
        jp z,.none
        ld a,(V_XA)             ; cells: columns and rows the box covers
        sub 32
        rrca
        rrca
        rrca
        and 31
        ld c,a
        ld a,(V_XB)
        sub 33
        rrca
        rrca
        rrca
        and 31
        sub c
        inc a
        ld (V_NC),a
        ld a,(V_YB)
        sub 33
        and 0xF8
        ld b,a
        ld a,(V_YA)
        sub 32
        and 0xF8
        ld l,a
        ld a,b
        sub l
        rrca
        rrca
        rrca
        inc a
        ld b,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,l
        add a,c
        ld l,a
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        and 0x7F
        ld (V_ATTR),a
        ld e,a
.fr:    push hl                 ; one colour in every cell: that one
        ld a,(V_NC)
        ld c,a
.fc:    ld a,(hl)
        and 0x7F
        cp e
        jr nz,.slow
        inc hl
        dec c
        jr nz,.fc
        pop hl
        ld a,l
        add a,32
        ld l,a
        jr nc,.fn
        inc h
.fn:    djnz .fr
        jp .set
.none:  xor a
        ld (V_ATTR),a
        jp .set
.slow:  pop hl                  ; several: count the visible pixels by cell colour
        ld hl,COUNTS
        ld de,COUNTS+1
        ld bc,255
        ld (hl),0
        ldir
        ld a,(V_YB)
        ld hl,V_YA
        sub (hl)
        ld (V_NR),a
        ld a,(V_XB)
        ld hl,V_XA
        sub (hl)
        ld (V_NC),a
        ld a,(V_YA)
        sub 32
        ld (V_SY),a
        ld a,(V_XA)
        ld hl,V_X
        sub (hl)
        ld c,a                  ; first column in the work image
        ld a,(V_YA)
        ld hl,V_Y
        sub (hl)                ; first row
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        add a,c
        ld l,a
        ld a,h
        adc a,WORK >> 8
        ld h,a
.sr:    push hl
        ld a,(V_SY)
        and 0xF8
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        ld bc,HW_ATTR
        add hl,bc
        ex de,hl                ; DE = the attribute row
        ld a,(V_XA)
        sub 32
        ld c,a                  ; screen x
        ld a,(V_NC)
        ld b,a
.sc:    ld a,(hl)
        or a
        jr z,.sn
        push hl
        push de
        ld a,c
        rrca
        rrca
        rrca
        and 31
        add a,e
        ld e,a
        ld a,(de)
        and 0x7F
        ld l,a
        and 0x3F
        jr z,.sk                ; black cell
        ld a,l
        add a,a
        ld l,a
        ld h,COUNTS >> 8
        inc (hl)
        jr nz,.sk
        inc l
        inc (hl)
.sk:    pop de
        pop hl
.sn:    inc hl
        inc c
        djnz .sc
        pop hl
        ld de,16
        add hl,de
        ld a,(V_SY)
        inc a
        ld (V_SY),a
        ld a,(V_NR)
        dec a
        ld (V_NR),a
        jr nz,.sr
        xor a                   ; the most pixels; ties: the lower attribute; none: 0
        ld (V_ATTR),a
        ld hl,COUNTS
        ld de,0
        ld b,a
.m:     ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        or a
        sbc hl,de
        jr c,.mn
        jr z,.mn
        add hl,de
        ex de,hl
        ld a,b
.neg_mode:
        ld (V_ATTR),a
.mn:    pop hl
        inc hl
        inc b
        bit 7,b
        jr z,.m
.set:   ld a,(V_ATTR)           ; ink: bits 0-2 + bright; paper: bits 3-5 + bright; colour 0 -> index 8
        ld c,a
        and 0x40
        rrca
        rrca
        rrca
        ld b,a
        ld a,c
        and 7
        or b
        call .ix
        ld (CMAP+1),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        or b
        call .ix
        ld (CMAP+2),a
        ret
.ix:    ld e,a
        and 7
        ld a,e
        ret nz
        ld a,8
        ret

; max16 / min16: HL = the larger / smaller of HL and DE, signed
max16:  push hl
        or a
        sbc hl,de
        pop hl
        jp pe,.ov
        ret p
        ex de,hl
        ret
.ov:    ret m
        ex de,hl
        ret
min16:  push hl
        or a
        sbc hl,de
        pop hl
        jp pe,.ov
        ret m
        ex de,hl
        ret
.ov:    ret p
        ex de,hl
        ret

; hide_sprites: every sprite hidden
hide_sprites:
        xor a
        ld (V_CNT),a
        ; falls into commit

; commit: this frame's sprites shown, the rest hidden, the clip window set to the game window
commit: nextreg 0x1C,2          ; sprite clip index reset
        ld a,(SITE_LOCAL_WINDOW_COL)
        add a,a
        add a,a
        add a,a
        nextreg 0x19,a
        ld c,a
        ld a,(SITE_LOCAL_WINDOW_WIDTH)
        add a,a
        add a,a
        add a,a
        add a,c
        jr nc,.x2
        xor a
.x2:    dec a
        nextreg 0x19,a
        ld a,(SITE_LOCAL_WINDOW_ROW)
        nextreg 0x19,a
        ld c,a
        ld a,(SITE_LOCAL_WINDOW_ROWS)
        add a,c
        dec a
        nextreg 0x19,a
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld hl,SPATT
        or a
        jr z,.hd
.w:     ld a,c
        nextreg 0x34,a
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
        inc hl
        inc c
        djnz .w
.hd:    ld a,(V_PREV)
        sub c
        jr c,.d
        jr z,.d
        ld b,a
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0          ; attribute 3: not visible
        inc c
        djnz .h
.d:     ld a,(V_CNT)
        ld (V_PREV),a
        xor a
        ld (V_CNT),a
        ld a,(V_BASE)
        xor MAXSPR
        ld (V_BASE),a
        ret
        INCLUDE "lib/hlib_r.asm"
page_end:

        ORG 0x386E
; ---- CALL plotter -> CALL e_figN: the plotter, then the record's sprites ----
e_fig1: push af
        ld a,1
        jr e_fig
e_fig2: push af
        ld a,2
        jr e_fig
e_fig3: push af
        ld a,3
        jr e_fig
e_fig:  push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        ld (V_CLASS),a
        ld (V_IX),ix
        pop hl
        pop de
        pop bc
        pop af
        call SITE_PLOTTER_ENTRY
        HLIB_R_IN               ; R from here on: the plotter's own count is the original's
        push af
        push bc
        push de
        push hl
        ld (V_IXO),ix
        ld ix,(V_IX)
neg_fig:
        call fig_make
        ld ix,(V_IXO)
        ld a,D_FIG
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        ret
; ---- LD DE,(window screen) -> JP e_copy: the copier, then the frame's sprites shown ----
e_copy: ld de,(SITE_LOCAL_WINDOW_SCREEN)
        push af                 ; HL = the clean copy (same layout as the work buffer); flags kept
        ld hl,(SITE_LOCAL_WINDOW_BUFPTR)
        push de
        ld de,SITE_LOCAL_WORK_BUFFER
        or a
        sbc hl,de
        jr nz,e_copy_other
neg_copy:
        ld de,SITE_LOCAL_CLEAN_COPY
        add hl,de
        pop de
        pop af
        call SITE_COPIER_ENTRY+7
        push af                 ; HL as the original leaves it (the work buffer's end)
        push de
        ld de,SITE_LOCAL_WORK_BUFFER-SITE_LOCAL_CLEAN_COPY
        add hl,de
        pop de
        pop af
        push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
neg_commit:
        call commit
        ld a,D_COPY
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        ret
; another buffer (the clean copy itself, a whole-screen show): the copier as it is, no figure of the work buffer shown
e_copy_other:
        add hl,de
        pop de
        pop af
        call SITE_COPIER_ENTRY+7
        push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        call hide_sprites
        ld a,D_COPY2
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        ret
; ---- LD A,(border) -> JP e_room ----
e_room: push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
neg_room:
        call hide_sprites
        ld a,D_ROOM
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        ld a,(SITE_LOCAL_BORDER_VAR)
        jp SITE_LOCAL_ROOM_SHOW+3
; ---- XOR A / LD HL,screen -> JP e_cls ----
e_cls:  push af
        push bc
        push de
        push hl
        nextreg HW_NR_MMU0,STATE
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        call hide_sprites
        ld a,D_CLS
        call hlib_r_set
        HLIB_R_OUT
        LEAVE
        xor a
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+4
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; indices 1-15: the Spectrum colours (bit 3 bright, 8 = black)
        ld hl,colours
        ld b,15
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x41       ; sprites on, the last made on top, S over L over U
        ret
colours:                        ; RRRGGGBB, indices 1-15: the ULA's own Spectrum colours
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "rana_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "rana_page.bin",0,page_end
        SAVEBIN "rana_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

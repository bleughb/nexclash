; Terra Cresta (Imagine 1986, 128K) - every moving figure as hardware sprites lying on its own pixels.
; Engine nexclash/terra_cresta.py, facts games/terra_cresta.md, sites docs/sites/terra_cresta.json (SITE_* names).
;
; The game copies its view (a ring buffer) to the shown screen once a game frame, draws the enemies into that ring
; buffer (shown by the next copy) and the player's ship, the enemy bullets and the player's shots straight onto the
; shown screen (DI throughout). The screen and the game's memory stay the original's; five hooks
; (card patch.display-atomic-switch):
;   e_plot   (masked plotter 0xA2FE entry): the player's ship and its docked parts (kind 0).
;   e_orp    (OR plotter after its CALL 0xA020): the enemy bullets (kind 1).
;   e_bplot  (ring-buffer plotter 0xA07C entry): the enemies (kind 2); records 0x9200 / 0x9214 are drawn after the
;            view copy, so they wait one commit (CAR -> PEND) to be shown with the copy that shows them.
;   e_shot   (the shot plotter's CALL 0xA788): the player's shots (kind 3).
;   e_commit (JP in place of the frame's last drawing CALL): runs that call, then every record becomes 4-bit sprites
;            in one burst: one fixed colour set a figure kind (palette offset = kind, never read from the screen),
;            pixel 1 = the graphic's lines, 2 = the body (inside the game's own mask: its holes stay see-through),
;            3 = the outline (1 pixel, up / down / left / right only, one colour). Tiles cover the bounding box.
; Colours (change after a board test, both places together; verify compares them): `figpal` (setup) and
; nexclash/terra_cresta.py FIGPAL. Patterns double-buffered by commit parity (4-bit patterns 0-63 / 64-127).
; Hooks run at 28 MHz and give the caller's speed and IFF back; code in alt ROM image 1, state page STATE at slot 0.
; R: not kept (the game sets R with LD R,A at 0x935F after every hook site, before its only R read; games/terra_cresta.md).
        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs there)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
V_N       EQU 0x0004                            ; not-address: state page offset: records since the last commit
V_OLD     EQU 0x0005                            ; not-address: sprites shown by the last commit
V_NEW     EQU 0x0006                            ; not-address: sprites made by this commit so far
V_BAD     EQU 0x0007                            ; not-address: records or tiles dropped (the verifier fails on it)
V_PAR     EQU 0x0008                            ; not-address: pattern set of this commit (0 or 64)
V_OFF     EQU 0x0009                            ; not-address: the figure's palette offset (attribute 2 bits 7-4)
V_TX      EQU 0x000A                            ; not-address: tile column of the figure
V_X       EQU 0x000B                            ; not-address: the figure's left screen x (multiple of 8)
V_TY      EQU 0x000C                            ; not-address: tile row of the figure
V_Y       EQU 0x000D                            ; not-address: 2 bytes: the figure's top line (signed)
V_MINR    EQU 0x000F                            ; not-address: first plane row with a pixel (0xFF: none)
V_MAXR    EQU 0x0010                            ; not-address: last plane row with a pixel
V_N0      EQU 0x0011                            ; not-address: first plane nibble (4 pixels) with a pixel
V_NL      EQU 0x0012                            ; not-address: last plane nibble with a pixel
V_NTX     EQU 0x0013                            ; not-address: tiles across
V_NTY     EQU 0x0014                            ; not-address: tiles down
V_NC      EQU 0x0015                            ; not-address: records in CAR (drawn after the view copy)
V_NP      EQU 0x0016                            ; not-address: records in PEND (shown by this commit first)
V_PN      EQU 0x0017                            ; not-address: the tile's 4-bit pattern number
V_R       EQU 0x0018                            ; not-address: a plane row counter
REC       EQU 0x0020                            ; not-address: records, REC_SIZE bytes each
REC_SIZE  EQU 6                                 ; not-address: kind, x, y, stream (2), spare
NREC      EQU 20                                ; not-address: records a frame (13 seen at most)
CAR       EQU 0x00A0                            ; not-address: late enemy records of this frame
PEND      EQU 0x00C0                            ; not-address: late enemy records of the last frame
NCAR      EQU 4                                 ; not-address: late records a frame (2 in the game)
COLQ      EQU 0x00E0                            ; not-address: 12 bytes: the plane nibbles' OR over all rows
FIG       EQU 0x0100                            ; not-address: 16 rows x 8 bytes: (mask, graphic) x 4 of the figure
SBASE     EQU 0x0200                            ; not-address: shape plane rows -1 .. 18 (6 bytes a row, rows -1 / 18 zero)
SB        EQU SBASE + 6                         ; not-address: shape plane row 0 (the figure's row -1)
GOFF      EQU 0x7A                              ; not-address: graphic plane = shape plane + GOFF (page 2)
HBASE     EQU 0x0300                            ; not-address: the shape dilated left and right, same layout (page 3)
HB        EQU HBASE + 6                         ; not-address: its row 0
TL        EQU 0x00F0                            ; not-address: 6 bytes: a row shifted left
TR        EQU 0x00F8                            ; not-address: 6 bytes: a row shifted right
QB        EQU 0x0380                            ; not-address: 18 rows x 16 bytes: the table index of each 4 pixels
MAXSPR    EQU 64                                ; not-address: sprites a commit (4-bit patterns par + 0-63)
OR_YMAX   EQU 184                               ; not-address: the OR plotter's clip (CP 184 at 0x9FCE)
OR_XMIN   EQU 104                               ; not-address: the OR plotter's clip (CP 104 at 0x9FD3)
VIEW_C1   EQU 14                                ; not-address: the view's first character column (x 112)
VIEW_C2   EQU 29                                ; not-address: the view's last character column (x 239)
VIEW_R2   EQU 22                                ; not-address: the view's last character row (y 183; row 23 is black)
TAB_HI    EQU SITE_LOCAL_PLOT_TYPES >> 8
TYPES_LO  EQU SITE_LOCAL_PLOT_TYPES & 0xFF
SHIFT_LO  EQU SITE_LOCAL_PLOT_SHIFTS & 0xFF
NARROW_LO EQU SITE_LOCAL_PLOT_TYPE2_SHIFTS & 0xFF
BTYP_HI   EQU SITE_LOCAL_BPLOT_TYPES >> 8
BTYP_LO   EQU SITE_LOCAL_BPLOT_TYPES & 0xFF
SHOT_HI   EQU SITE_LOCAL_SHOT_PATTERNS >> 8
SHOT_LO   EQU SITE_LOCAL_SHOT_PATTERNS & 0xFF

        ORG ROM_ORG

; 4 pixels of two planes (index = p1 nibble * 16 + p0 nibble) -> two 4-bit pattern bytes: t4a pixels 0-1, t4b 2-3.
; pixel = p1 * 2 + p0: 1 line (graphic), 2 body (inside the mask), 3 outline. Page-aligned.
IDX = 0
t4a:
        DUP 256
        DB ((((IDX >> 7) & 1) << 1 | ((IDX >> 3) & 1)) << 4) | (((IDX >> 6) & 1) << 1 | ((IDX >> 2) & 1))
IDX = IDX + 1
        EDUP
IDX = 0
t4b:
        DUP 256
        DB ((((IDX >> 5) & 1) << 1 | ((IDX >> 1) & 1)) << 4) | (((IDX >> 4) & 1) << 1 | (IDX & 1))
IDX = IDX + 1
        EDUP
T4A_HI    EQU t4a >> 8

; ---- masked plotter entry (the player's ship and its parts): record the figure -------------------------------------------------------------------------
e_plot: push af
        HLIB_IFF_DI
        push af                                 ; the caller's IFF in P/V
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP                        ; AF, BC lost
        nextreg 0x50,STATE
        ld a,(hl)
        or a
        jp m,.out                               ; bit 7: not drawn
        and 63
        ld b,a                                  ; type
        inc l
        ld e,(hl)                               ; x
        inc l
        ld d,(hl)                               ; y
        cp 2
        ld c,SHIFT_LO
        jr nz,.w
        ld a,e
        sub 4
        ld e,a
        ld c,NARROW_LO
.w:     ld a,b
        add a,a
        add a,TYPES_LO
        ld l,a
        ld h,TAB_HI
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; the type's graphic offset
        push hl
        ld a,e
        and 6
        add a,c
        ld l,a
        ld h,TAB_HI
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; the pre-shift base
        pop bc
        add hl,bc                               ; the stream
        ld b,0
        call add_rec
.out:   nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        ld a,(hl)                               ; the displaced instructions
        or a
        ret m
        jp SITE_LOCAL_PLOT_BODY

; ---- OR plotter after CALL 0xA020 (D = y, E = x): record the figure when it is drawn ---------------------------------
e_orp:  push af
        HLIB_IFF_DI
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x50,STATE
        ld a,d
        and 0xFE
        ld d,a
        cp OR_YMAX
        jr nc,.out
        ld a,e
        cp OR_XMIN
        jr c,.out
        and 6
        add a,a
        add a,a
        add a,a
        ld hl,SITE_LOCAL_ORPLOT_STREAM
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld b,1
        call add_rec
.out:   nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        ld a,d                                  ; the displaced instructions
        and 0xFE
        jp SITE_LOCAL_ORPLOT_AFTER_CALL + 3

; ---- ring-buffer plotter entry (enemies): record the figure if the game draws it --------------------------------------
e_bplot:
        push af
        HLIB_IFF_DI
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x50,STATE
        ld a,(hl)
        or a
        jp m,.out                               ; bit 7: not drawn
        and 63
        ld b,a                                  ; type
        ld c,l                                  ; the record's low byte (records 0x9200 + 20 n)
        inc l
        ld e,(hl)                               ; x
        inc l
        ld d,(hl)                               ; y
        ld a,e
        sub 96
        cp 144
        jr nc,.out                              ; x outside 96-239: the game hides it (0xA0A5)
        ld a,d
        sub 184
        cp 58
        jr c,.out                               ; y 184-241: not drawn (0xA054)
        push bc
        ld a,b
        add a,a
        add a,BTYP_LO
        ld l,a
        ld h,BTYP_HI
        ld c,(hl)
        inc l
        ld b,(hl)                               ; the type's graphic offset (in-page, as 0xA0F3)
        ld a,e
        and 6
        add a,SHIFT_LO
        ld l,a
        ld h,TAB_HI
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; the pre-shift base (0x8C2F + (x AND 6), as 0xA0EA)
        add hl,bc                               ; the stream
        pop bc
        ld a,c
        cp SITE_LOCAL_BPLOT_LATE_END & 0xFF     ; drawn after the view copy: shown by the next commit
        ld b,2
        jr c,.late
        call add_rec
        jr .out
.late:  call add_car
.out:   nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        ld a,(hl)                               ; the displaced instructions
        or a
        ret m
        jp SITE_LOCAL_BPLOT_ENTRY + 3

; ---- the shot plotter's CALL 0xA788 (E = x, D = y): record the shot, then the displaced CALL ----------------------------
e_shot: push af
        HLIB_IFF_DI
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x50,STATE
        ld a,e
        and 7
        add a,SHOT_LO
        ld l,a
        ld h,SHOT_HI                            ; the shot's byte pair (0x8CBE + x AND 7, as 0xA4D5)
        ld b,3
shot_rec:
        call add_rec
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        call SITE_LOCAL_SHOT_SCREEN_ADDR        ; the displaced CALL, from the same SP
        jp SITE_LOCAL_SHOT_CALL + 3

; B = kind, E = x, D = y, HL = stream -> one record (V_BAD on overflow). AF, BC, HL lost.
add_rec:
        ld a,(V_N)
        cp NREC
        jr c,.r
.bad:   ld hl,V_BAD
        inc (hl)
        ret
.r:     push hl
        ld l,a
        inc a
        ld (V_N),a
        ld h,REC
        jr put_rec
add_car:
        ld a,(V_NC)
        cp NCAR
        jr nc,add_rec.bad
        push hl
        ld l,a
        inc a
        ld (V_NC),a
        ld h,CAR
put_rec:
        ld a,l
        add a,a
        ld l,a
        add a,a
        add a,l                                 ; n * 6
        add a,h
        ld l,a
        ld h,0
        ld (hl),b
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        pop bc
        ld (hl),c
        inc l
        ld (hl),b
        ret

; ---- the frame's last drawing call: run it, then show the frame's figures --------------------------------------------
e_commit:
        call SITE_LOCAL_SIDEBAR_ENTRY           ; the displaced CALL, from the same SP (the site is a JP here)
        push af
        HLIB_IFF_DI
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        nextreg 0x50,STATE
        xor a
        ld (V_NEW),a
        ld a,(V_PAR)
        xor 64
        ld (V_PAR),a
        ld a,(V_NP)
        ld ix,PEND
        call figs                               ; the enemies drawn after the last view copy (under everything)
        ld a,(V_N)
        ld ix,REC
        call figs                               ; this frame's figures in the plot order (later in front)
        ld hl,CAR
        ld de,PEND
        ld bc,NCAR * REC_SIZE
        ldir
        ld a,(V_NC)
        ld (V_NP),a
        xor a
        ld (V_NC),a
        ld (V_N),a
        ld a,(V_NEW)
        ld c,a
        ld a,(V_OLD)
        sub c
        jr c,.hd2
        jr z,.hd2
        ld b,a
        ld a,c
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .hd
.hd2:   ld a,c
        ld (V_OLD),a
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        jp SITE_LOCAL_FRAME_COMMIT + 3          ; back to the game's EI (the side bar ran at the original's SP)

; A records at IX -> sprites. IX moves past them.
figs:   or a
        ret z
        ld b,a
.f:     push bc
        call figure
        ld de,REC_SIZE
        add ix,de
        pop bc
        djnz .f
        ret

; IX = record: its rows, its fixed colour set, its planes, its tiles.
figure: call build
        ld a,(ix+0)
        add a,figoff & 0xFF
        ld l,a
        ld h,figoff >> 8
        ld c,(hl)                               ; the kind's palette offset * 16 (one colour set a kind)
        ld a,(V_PAR)
colmix: and 0                                   ; not-address: 0 (negative control "colour changes between moments": 64)
        rrca
        rrca
        xor c
        ld (V_OFF),a
        ld a,(ix+1)
        and 0xF8
        ld (V_X),a
        ld l,(ix+2)
        ld h,0
        ld a,(ix+0)
        cp 2
        jr nz,.y
        ld a,l
        cp 192
        jr c,.y
        dec h                                   ; an enemy entering at the top: y 242-255 is -14 to -1
.y:     ld (V_Y),hl
        call planes
        call bbox
        call nc,tiles
negattr:
        ld a,0                                  ; not-address: 0 (negative control "attribute square behind an item": 1)
        or a
        ret z
        ld a,(ix+2)                             ; the figure's cell takes a colour: never in the real build
        cp 184
        ret nc
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(ix+1)
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld de,HW_ATTR
        add hl,de
        ld (hl),0x47
        ret

; the palette offset * 16 of each kind: 0 the player's ship, 1 enemy bullets, 2 enemies, 3 the player's shots
figoff: DB 0x00,0x10,0x20,0x30

; FIG = the record's 16 rows of (mask, graphic) x 4 (bytes 0-2 of the figure, byte 3 empty); kinds 0 and 2 masked.
build:  ld de,FIG
        ld l,(ix+3)
        ld h,(ix+4)
        ld a,(ix+0)
        cp 1
        jp z,orf
        cp 3
        jp z,shf
        ld b,8
.m:     push bc
        ld bc,16                                ; not-address: LDI count, never reaches 0
        ldi                                     ; even line: bytes 0, 1, 2 in stream order
        ldi
        ldi
        ldi
        ldi
        ldi
        call pad
        ld a,e
        add a,4
        ld e,a
        ldi                                     ; odd line: byte 2, then 1, then 0
        ldi
        ld a,e
        sub 4
        ld e,a
        ldi
        ldi
        ld a,e
        sub 4
        ld e,a
        ldi
        ldi
        inc e
        inc e
        inc e
        inc e
        call pad
        pop bc
        djnz .m
        ret
pad:    ld a,0xFF                               ; byte 3: nothing
        ld (de),a
        inc e
        xor a
        ld (de),a
        inc e
        ret

; the shot: 3 lines of the pair (left, right) at HL, graphic only (mask = not the graphic); the other lines empty
shf:    push hl
        ld h,d
        ld l,e
        ld b,64
.e:     ld (hl),0xFF
        inc l
        ld (hl),0
        inc l
        djnz .e
        pop hl
        ld e,(hl)
        inc l
        ld d,(hl)
        ld hl,FIG
        ld b,3
.r:     ld a,e
        cpl
        ld (hl),a
        inc l
        ld (hl),e
        inc l
        ld a,d
        cpl
        ld (hl),a
        inc l
        ld (hl),d
        ld a,l
        add a,5
        ld l,a
        djnz .r
        ret

; the OR figure: 6 lines of 2 graphic bytes, the mask = outside each line's ink span; the other lines empty
orf:    push hl
        ld h,d
        ld l,e
        ld b,64
.e:     ld (hl),0xFF
        inc l
        ld (hl),0
        inc l
        djnz .e
        pop hl
        ld b,3
.o:     push bc
        ld c,(hl)                               ; even line: byte 0, byte 1
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld h,c
        ld l,b
        call orrow
        pop hl
        ld b,(hl)                               ; odd line: byte 1, byte 0
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld h,c
        ld l,b
        call orrow
        pop hl
        pop bc
        djnz .o
        ret

; H = graphic byte 0, L = byte 1 -> the row at DE (mask, graphic of bytes 0 and 1), DE to the next row. AF, BC, HL lost.
orrow:  push de
        push hl
        ld d,h
        ld e,l
        ld b,15
.a:     ld a,d                                  ; DE |= DE >> 1: filled right of the leftmost ink pixel
        srl a
        ld c,a
        ld a,e
        rra
        or e
        ld e,a
        ld a,c
        or d
        ld d,a
        djnz .a
        ld b,15
.b:     ld a,l                                  ; HL |= HL << 1: filled left of the rightmost ink pixel
        add a,a
        ld c,a
        ld a,h
        rla
        or h
        ld h,a
        ld a,c
        or l
        ld l,a
        djnz .b
        ld a,d
        and h
        cpl
        ld b,a                                  ; mask of byte 0: outside the span
        ld a,e
        and l
        cpl
        ld c,a                                  ; mask of byte 1
        pop hl
        pop de
        ld a,b
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        inc e
        ld a,c
        ld (de),a
        inc e
        ld a,l
        ld (de),a
        ld a,e
        add a,5
        ld e,a
        ret

; FIG -> the planes: shape S (graphic or inside the mask) and graphic G in rows 0-17 of 48 pixels (the figure's
; rows -1 .. 16, its 24 pixels at columns 8-31), H = S dilated left and right, then for every 4 pixels the table
; index QB (p0 = G or O, p1 = S and not G, or O; O = the outline: H, or S above or below, and not S).
planes: ld hl,SBASE
        ld b,12
        call zb                                 ; shape rows -1 and 0
        ld hl,SBASE + 108
        ld b,12
        call zb                                 ; shape rows 17 and 18
        ld hl,SB + GOFF
        ld b,6
        call zb                                 ; graphic row 0
        ld hl,SB + GOFF + 102
        ld b,6
        call zb                                 ; graphic row 17
        ld hl,FIG
        ld de,SB + 6
        ld b,16
.r:     push bc
        ld a,e
        add a,GOFF
        ld c,a
        ld b,d
        xor a
        ld (de),a
        ld (bc),a
        inc e
        inc c
        REPT 3
        ld a,(hl)
        cpl
        inc l
        or (hl)
        ld (de),a                               ; shape: the graphic, or inside the mask (the game's own holes stay out)
        ld a,(hl)
        ld (bc),a
        inc l
        inc e
        inc c
        ENDR
        xor a
        ld (de),a
        ld (bc),a
        inc e
        inc c
        ld (de),a
        ld (bc),a
        inc e
        inc l
        inc l
        pop bc
        djnz .r
        ld hl,SBASE
        ld de,HBASE
        ld bc,120                               ; not-address: 20 rows of 6 bytes
        ldir
hd_n:   ld b,1                                  ; not-address: pixels left and right (negative control "2-px outline": 2)
.p:     push bc
        ld hl,HB
        ld b,18
.row:   push bc
        push hl
        ld de,TL
        ld bc,6                                 ; not-address: a row's bytes
        ldir
        pop hl
        push hl
        ld de,TR
        ld bc,6                                 ; not-address: a row's bytes
        ldir
        ld hl,TL + 5
        or a
        REPT 5
        rl (hl)
        dec l
        ENDR
        rl (hl)
        ld hl,TR
        or a
        REPT 5
        rr (hl)
        inc l
        ENDR
        rr (hl)
        pop hl
        ld de,TL
        REPT 6
        ld a,(de)
        or (hl)
        set 3,e
        ex de,hl
        or (hl)
        ex de,hl
        ld (hl),a
        res 3,e
        inc e
        inc hl
        ENDR
        pop bc
        dec b
        jp nz,.row
        pop bc
        dec b
        jp nz,.p
        push ix
        ld ix,QB
        ld hl,SB
        ld a,18
        ld (V_R),a
pl_o:   ld b,6
pl_k:   ld a,l
        sub 6
        ld e,a
vs_pg:  ld d,SBASE >> 8                         ; not-address: rows above / below from S (negative control "diagonal": H)
        ld a,(de)
        ld c,a
        ld a,e
        add a,12
        ld e,a
        ld a,(de)
        or c
        inc h
        or (hl)
        dec h
        ld c,a
        ld a,(hl)
        cpl
        and c
        ld c,a                                  ; the outline: 1 pixel, up / down / left / right only
        ld a,l
        add a,GOFF
        ld e,a
        ld d,SBASE >> 8
        ld a,(de)
        ld e,a                                  ; the graphic
        or c
        ld d,a                                  ; p0
        ld a,e
        cpl
        and (hl)
        or c
        ld e,a                                  ; p1
        ld a,d
        rrca
        rrca
        rrca
        rrca
        xor e
        and 0x0F
        xor e
        ld (ix+0),a                             ; pixels 0-3: p1 high nibble, p0 high nibble
        ld a,e
        rlca
        rlca
        rlca
        rlca
        xor d
        and 0xF0
        xor d
        ld (ix+1),a                             ; pixels 4-7: p1 low nibble, p0 low nibble
        inc ix
        inc ix
        inc l
        dec b
        jp nz,pl_k
        xor a
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+2),a
        ld (ix+3),a
        ld de,4
        add ix,de
        ld a,(V_R)
        dec a
        ld (V_R),a
        jp nz,pl_o
        pop ix
        ret

zb:     xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        ret

; QB -> the rows (V_MINR, V_MAXR) and nibbles (V_N0, V_NL) that hold a pixel; carry: none.
bbox:   ld hl,COLQ
        ld b,12
        call zb
        ld a,0xFF
        ld (V_MINR),a
        xor a
        ld (V_R),a
        ld hl,QB
.row:   ld c,0
        ld de,COLQ
        ld b,12
.n:     ld a,(hl)
        or c
        ld c,a
        ld a,(de)
        or (hl)
        ld (de),a
        inc hl
        inc e
        djnz .n
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,c
        or a
        jr z,.e
        ld a,(V_R)
        ld (V_MAXR),a
        ld a,(V_MINR)
        inc a
        jr nz,.e
        ld a,(V_R)
        ld (V_MINR),a
.e:     ld a,(V_R)
        inc a
        ld (V_R),a
        cp 18
        jr nz,.row
        ld a,(V_MINR)
        inc a
        scf
        ret z
        ld hl,COLQ
        ld b,0
.f:     ld a,(hl)
        or a
        jr nz,.f1
        inc l
        inc b
        jr .f
.f1:    ld a,b
        ld (V_N0),a
        ld hl,COLQ + 11
        ld b,11
.l:     ld a,(hl)
        or a
        jr nz,.l1
        dec l
        dec b
        jr .l
.l1:    ld a,b
        ld (V_NL),a
        or a
        ret

; the bounding box in 16 x 16 tiles (at most 2 x 2)
tiles:  ld a,(V_NL)
        ld hl,V_N0
        sub (hl)
        rrca
        rrca
        and 63
        inc a
        ld (V_NTX),a
        ld a,(V_MAXR)
        ld hl,V_MINR
        sub (hl)
        rrca
        rrca
        rrca
        rrca
        and 15
        inc a
        ld (V_NTY),a
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    call tile1
        ld a,(V_TX)
        inc a
        ld (V_TX),a
        ld hl,V_NTX
        cp (hl)
        jr nz,.tx
        ld a,(V_TY)
        inc a
        ld (V_TY),a
        ld hl,V_NTY
        cp (hl)
        jr nz,.ty
        ret

; one tile (V_TX, V_TY) -> 4-bit pattern V_PAR + V_NEW, sprite V_NEW at its place, palette offset V_OFF.
tile1:  ld a,(V_NEW)
        cp MAXSPR
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    ld c,a
        ld a,(V_PAR)
        add a,c
        ld (V_PN),a
        rrca                                    ; pattern slot, bit 7 = the 4-bit half
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_MINR)
        add a,c
        ld (V_R),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,QB
        add hl,de
        ld a,(V_TX)
        add a,a
        add a,a
        ld c,a
        ld a,(V_N0)
        add a,c
        ld e,a
        ld d,0
        add hl,de
        ld b,16
.row:   push bc
        ld a,(V_R)
        ld c,a
        ld a,(V_MAXR)
        cp c
        jr c,.zero
        push hl
        REPT 4
        ld e,(hl)
        inc hl
        ld d,T4A_HI
        ld a,(de)
        out (0x5B),a                            ; not-address: the sprite pattern port
        inc d
        ld a,(de)
        out (0x5B),a                            ; not-address: the sprite pattern port
        ENDR
        pop hl
        jr .nx
.zero:  xor a
        REPT 8
        out (0x5B),a                            ; not-address: the sprite pattern port
        ENDR
.nx:    ld de,16
        add hl,de
        ld a,(V_R)
        inc a
        ld (V_R),a
        pop bc
        djnz .row
        ld a,(V_NEW)
        nextreg 0x34,a
        ld a,(V_N0)
        add a,a
        add a,a
        ld c,a
        ld a,(V_TX)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,c
        ld l,a
        ld h,0
        ld a,(V_X)
        ld e,a
        ld d,0
        add hl,de
        ld de,24                                ; not-address: sprite border 32 less the planes' 8-pixel margin
        add hl,de
        ld a,l
        nextreg 0x35,a                          ; X
        ld a,h
        and 1
        ld c,a
        ld a,(V_OFF)
        or c
        nextreg 0x37,a                          ; palette offset, X8
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_MINR)
        add a,c
        add a,31                                ; not-address: sprite border 32 less the planes' 1-row margin
        ld e,a
        ld d,0
        ld hl,(V_Y)
        add hl,de
        ld a,l
        nextreg 0x36,a                          ; Y
        ld a,h
        and 1
        ld e,a
        ld a,(V_PN)
        ld c,a
        srl a
        or 0xC0
        nextreg 0x38,a                          ; visible, attribute 4 on, pattern slot
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        or e
        nextreg 0x39,a                          ; 4-bit, the half, Y8
        ld hl,V_NEW
        inc (hl)
        ret
rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,64
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 transparent
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,VIEW_C1 * 8                ; the view only: x 112-239, y 0-183 (the margins and row 23 are black)
        nextreg 0x19,VIEW_C2 * 8 + 7
        nextreg 0x19,0
        nextreg 0x19,VIEW_R2 * 8 + 7
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; One fixed colour set a figure kind (RRRGGGBB; index 1 lines, 2 body, 3 outline), never read from the screen.
; Change after a board test here and in nexclash/terra_cresta.py FIGPAL together (verify compares them).
BULLET_BODY EQU 0xFC                            ; not-address: bright yellow (the bullets' most common paper)
ENEMY_BODY  EQU 0xFC                            ; not-address: bright yellow (the enemies' most common paper)
SHOT_INK    EQU 0x00                            ; not-address: black (the shots' most common ink)
OUTLINE   EQU 0xB6                              ; not-address: dark white, every figure's outline
figpal: DB 0, 0x00, 0xB6, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0       ; 0 the player's ship: black lines, dark white body
        DB 0, 0x00, BULLET_BODY, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0  ; 1 enemy bullets
        DB 0, 0x00, ENEMY_BODY, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0   ; 2 enemies
        DB 0, SHOT_INK, 0x00, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0     ; 3 the player's shots (lines only)
setup_end:

        SAVEBIN "terracresta_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "terracresta_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

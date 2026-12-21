; Terra Cresta (Imagine 1986, 128K) - the frame's figures as hardware sprites lying on their own pixels.
; Engine nexclash/terra_cresta.py, facts games/terra_cresta.md, sites docs/sites/terra_cresta.json (SITE_* names).
;
; The game copies its view to the shown screen, then draws the figures straight onto it (DI throughout): a masked
; AND/OR plotter (3 bytes x 16 lines, (mask, graphic) pairs popped from a pre-shifted stream) and an OR plotter
; (2 bytes x 6 lines). The screen and the game's memory stay the original's; three hooks (card patch.display-atomic-switch):
;   e_plot   (masked plotter entry): records the figure (type, x, y, stream), then the displaced LD A,(HL) / OR A / RET M.
;   e_orp    (OR plotter after its CALL 0xA020): records the figure when the game draws it, then LD A,D / AND 254.
;   e_commit (JP in place of the frame's last drawing CALL): runs that call, then every record becomes 16 x 16 8-bit
;            sprites at the figure's screen place in one burst: solid inside the mask (graphic pixels in the ink of the
;            screen cell under the figure, the mask's hole in the cell's paper), the OR figure solid over each row's ink span.
; Patterns double-buffered by frame parity (0-31 / 32-63): an upload never touches a pattern on show.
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
V_PAR     EQU 0x0008                            ; not-address: pattern set of this commit (0 or 32)
V_COL     EQU 0x0009                            ; not-address: the figure's colour (RRRGGGBB)
V_TC      EQU 0x000A                            ; not-address: tile column 0 or 1
V_X       EQU 0x000B                            ; not-address: the figure's left screen x (multiple of 8)
V_PAP     EQU 0x000C                            ; not-address: the figure's mask surround colour (the cell's paper)
REC       EQU 0x0020                            ; not-address: records, REC_SIZE bytes each
REC_SIZE  EQU 6                                 ; not-address: kind (0 masked, 1 OR), x, y, stream (2), spare
NREC      EQU 16                                ; not-address: records per frame (8 seen at most)
FIG       EQU 0x0100                            ; not-address: 16 rows x 8 bytes: (mask, graphic) x 4 of the figure
OBUF      EQU 0x0180                            ; not-address: 16 rows x 3 bytes: the figure's own pixels (graphic or not mask)
DBUF      EQU 0x01B0                            ; not-address: 16 rows x 3 bytes: own pixels in any row below
ACC       EQU 0x01E0                            ; not-address: 3 bytes: own pixels in any row above (and a work row)
SPAN      EQU 0x01E4                            ; not-address: 3 bytes: the row from its first to its last own pixel
MAXSPR    EQU 32                                ; not-address: sprites a commit (pattern slots par + 0-31)
TRANSP    EQU 0xE3                              ; not-address: the sprite transparency index
OR_YMAX   EQU 184                               ; not-address: the OR plotter's clip (CP 184 at 0x9FCE)
OR_XMIN   EQU 104                               ; not-address: the OR plotter's clip (CP 104 at 0x9FD3)
VIEW_C1   EQU 14                                ; not-address: the view's first character column (x 112)
VIEW_C2   EQU 29                                ; not-address: the view's last character column (x 239)
VIEW_R2   EQU 22                                ; not-address: the view's last character row (y 183; row 23 is black)
TAB_HI    EQU SITE_LOCAL_PLOT_TYPES >> 8
TYPES_LO  EQU SITE_LOCAL_PLOT_TYPES & 0xFF
SHIFT_LO  EQU SITE_LOCAL_PLOT_SHIFTS & 0xFF
NARROW_LO EQU SITE_LOCAL_PLOT_TYPE2_SHIFTS & 0xFF

        ORG ROM_ORG

; ---- masked plotter entry: record the figure -------------------------------------------------------------------------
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

; B = kind, E = x, D = y, HL = stream -> one record (V_BAD on overflow). AF, BC, HL lost.
add_rec:
        ld a,(V_N)
        cp NREC
        jr c,.r
        ld hl,V_BAD
        inc (hl)
        ret
.r:     push hl
        ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        ld l,a
        add a,a
        add a,l                                 ; n * 6
        add a,REC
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
        xor 32
        ld (V_PAR),a
        ld a,(V_N)
        or a
        jr z,.hide
        ld b,a
        ld ix,REC
.fig:   push bc
        call figure
        ld de,REC_SIZE
        add ix,de
        pop bc
        djnz .fig
.hide:  ld a,(V_NEW)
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
        xor a
        ld (V_N),a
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

; IX = record: its colour, its 16 rows, its tiles (masked: 2, OR: 1).
figure: call fcol
        call build
        call encl
        ld a,(ix+1)
        and 0xF8
        ld (V_X),a
        xor a
        ld (V_TC),a
        call tile
        ld a,(ix+0)
        or a
        ret nz
        ld a,1
        ld (V_TC),a
        jp tile

; V_COL = RRRGGGBB of the ink (+ bright), V_PAP of the paper (+ bright), of the screen cell at the figure's middle
; (x + 8, y + 4), held inside the view (columns 14-29, rows 0-22): the black margins never colour a figure.
fcol:   ld a,(ix+2)
        add a,4
        rrca
        rrca
        rrca
        and 31
        cp VIEW_R2 + 1
        jr c,.r
        ld a,VIEW_R2
.r:     ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+1)
        add a,8
        jr nc,.c
        ld a,0xFF
.c:     rrca
        rrca
        rrca
        and 31
        cp VIEW_C1
        jr nc,.c1
        ld a,VIEW_C1
.c1:    cp VIEW_C2 + 1
        jr c,.c2
        ld a,VIEW_C2
.c2:    or l
        ld l,a
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        ld c,a
        and 7
        bit 6,c
        jr z,.nb
        or 8
.nb:    ld e,a
        ld d,0
        ld hl,colours
        add hl,de
        ld a,(hl)
        ld (V_COL),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        bit 6,c
        jr z,.np
        or 8
.np:    ld e,a
        ld hl,colours
        add hl,de
        ld a,(hl)
        ld (V_PAP),a
        ret

; FIG = the record's 16 rows of (mask, graphic) x 4 (bytes 0-2 of the figure, byte 3 empty).
build:  ld de,FIG
        ld l,(ix+3)
        ld h,(ix+4)
        ld a,(ix+0)
        or a
        jp nz,orf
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

; Holes the figure encloses (not its own pixel, but its own pixels to the left, right, above and below: the mask's
; holes inside the shape) get the paper colour (mask bit cleared): the sprite is solid, never see-through inside.
encl:   ld hl,FIG
        ld de,OBUF
        ld b,16
.o:     ld c,3
.ob:    ld a,(hl)
        cpl
        inc l
        or (hl)
        inc l
        ld (de),a
        inc e
        dec c
        jr nz,.ob
        inc l
        inc l
        djnz .o
        xor a
        ld (ACC),a
        ld (ACC+1),a
        ld (ACC+2),a
        ld hl,OBUF+45
        ld de,DBUF+45
        ld b,16
.d:     ld a,(ACC)
        ld (de),a
        or (hl)
        ld (ACC),a
        inc l
        inc e
        ld a,(ACC+1)
        ld (de),a
        or (hl)
        ld (ACC+1),a
        inc l
        inc e
        ld a,(ACC+2)
        ld (de),a
        or (hl)
        ld (ACC+2),a
        ld a,l
        sub 5
        ld l,a
        ld a,e
        sub 5
        ld e,a
        djnz .d
        xor a
        ld (ACC),a
        ld (ACC+1),a
        ld (ACC+2),a
        ld hl,FIG
        ld de,OBUF
        ld b,16
.f:     push bc
        call span
        ld c,ACC & 0xFF
.k:     push hl
        ld h,d
        ld l,c
        ld a,(de)
        cpl
        and (hl)                                ; above
        set 2,l
        and (hl)                                ; left and right
        push af
        ld a,e
        add a,DBUF - OBUF
        ld l,a
        pop af
        and (hl)                                ; below
        pop hl
        cpl
        and (hl)
        ld (hl),a                               ; the mask's bit cleared: paper
        push hl
        ld h,d
        ld l,c
        ld a,(de)
        or (hl)
        ld (hl),a
        pop hl
        inc l
        inc l
        inc e
        inc c
        ld a,c
        cp (ACC & 0xFF) + 3
        jr nz,.k
        inc l
        inc l
        pop bc
        djnz .f
        ret

; the 3 bytes at DE (one row of own pixels) -> SPAN: from the first to the last own pixel. HL, DE kept.
span:   push hl
        push de
        ld h,d
        ld l,SPAN & 0xFF
        ld b,0
.l:     ld a,(de)
        inc b
        dec b
        jr z,.l1
        ld a,0xFF
        jr .l2
.l1:    or a
        jr z,.l2
        call smr
        ld b,1
.l2:    ld (hl),a
        inc l
        inc e
        ld a,l
        cp (SPAN & 0xFF) + 3
        jr nz,.l
        dec e
        dec l
        ld b,0
.r:     ld a,(de)
        inc b
        dec b
        jr z,.r1
        ld a,0xFF
        jr .r2
.r1:    or a
        jr z,.r2
        call sml
        ld b,1
.r2:    and (hl)
        ld (hl),a
        ld a,l
        cp SPAN & 0xFF
        jr z,.re
        dec l
        dec e
        jr .r
.re:    pop de
        pop hl
        ret

smr:    ld c,a                                  ; A |= A >> 1, >> 2, >> 4: set right of its first set bit
        srl a
        or c
        ld c,a
        srl a
        srl a
        or c
        ld c,a
        srl a
        srl a
        srl a
        srl a
        or c
        ret

sml:    ld c,a                                  ; A |= A << 1, << 2, << 4: set left of its last set bit
        sla a
        or c
        ld c,a
        sla a
        sla a
        or c
        ld c,a
        sla a
        sla a
        sla a
        sla a
        or c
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

; one 16 x 16 tile of FIG (column V_TC) -> pattern slot V_PAR + V_NEW, sprite V_NEW at (V_X + 16 * V_TC, y).
tile:   ld a,(V_NEW)
        cp MAXSPR
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    ld c,a
        ld a,(V_PAR)
        add a,c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_TC)
        add a,a
        add a,a
        add a,FIG & 0xFF
        ld l,a
        ld h,FIG >> 8
        ld b,16
.row:   push bc
        ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        call emit8
        ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        call emit8
        ld a,l
        add a,4
        ld l,a
        pop bc
        djnz .row
        ld a,(V_NEW)
        nextreg 0x34,a
        ld a,(V_TC)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld a,(V_X)
        ld l,a
        ld h,d
        add hl,de
        ld de,32                                ; not-address: the sprite space's border offset
        add hl,de
        ld a,l
        nextreg 0x35,a                          ; X
        ld a,h
        and 1
        nextreg 0x37,a                          ; X8, palette offset 0
        ld a,(ix+2)
        add a,32                                ; not-address: the sprite space's border offset
        nextreg 0x36,a                          ; Y
        ld a,0
        adc a,a
        ld e,a                                  ; Y8
        ld a,(V_NEW)
        ld c,a
        ld a,(V_PAR)
        add a,c
        or 0xC0
        nextreg 0x38,a                          ; visible, attribute 4 on, pattern
        ld a,e
        nextreg 0x39,a                          ; 8-bit pattern, Y8
        ld hl,V_NEW
        inc (hl)
        ret

; D = mask byte, E = graphic byte -> 8 pattern bytes: ink V_COL, the paper V_PAP in the mask's hole (the surround the
; original's mask clears), else transparent.
emit8:  ld b,8
.e:     sla e
        jr c,.ink
        sla d
        ld a,TRANSP                             ; mask bit set: transparent
        jr c,.o
        ld a,(V_PAP)
        jr .o
.ink:   sla d
        ld a,(V_COL)
.o:     out (0x5B),a                            ; not-address: the sprite pattern port
        djnz .e
        ret

; RRRGGGBB of ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        xor a
.p:     nextreg 0x41,a                          ; the identity palette: pattern byte = RRRGGGBB
        inc a
        jr nz,.p
        nextreg 0x4B,TRANSP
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
setup_end:

        SAVEBIN "terracresta_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "terracresta_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

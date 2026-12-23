; Terra Cresta (Imagine 1986, 128K) - every moving figure as hardware sprites lying on its own pixels.
; Engine nexclash/terra_cresta.py, facts games/terra_cresta.md, sites docs/sites/terra_cresta.json (SITE_* names).
;
; The game copies its view (a ring buffer) to the shown screen once a game frame, draws the enemies into that ring
; buffer (shown by the next copy) and the player's ship, the enemy bullets and the player's shots straight onto the
; shown screen (DI throughout). The screen and the game's memory stay the original's; nine hooks
; (card patch.display-atomic-switch):
;   e_plot   (masked plotter 0xA2FE entry): the player's ship and its docked parts (kind 0).
;   e_orp    (OR plotter after its CALL 0xA020): the enemy bullets (kind 1).
;   e_bplot  (ring-buffer plotter 0xA07C entry): the enemies (kind 2); records 0x9200 / 0x9214 are drawn after the
;            view copy, so they wait for the next one (CAR), the copy that shows them.
;   e_shot   (the shot plotter's CALL 0xA788): the player's shots (kind 3).
;   e_life, e_ready, e_over (a new life's setup, its `WINGER READY` screen, the game's end): the play loop does not run
;            there: the old figures are hidden, the waiting ship is shown.
;   e_view   (the CALL after the view copy, 0x9333): the enemies become sprites, while the beam is below the view. The ship,
;            the bullets and the shots become sprites at their own plots, so none is later for the beam than its pixels.
;   e_commit (the CALL after the frame's last figure, 0x9342): the sprites the last frame used beyond this one's are hidden.
; A figure is 4-bit sprites in the plot order (later in front): one fixed colour set a figure kind (palette offset = kind,
; never read from the screen), pixel 1 = the graphic's lines, 2 = the body (inside the game's own mask: its holes stay
; see-through), 3 = the outline (1 pixel, up / down / left / right only, one colour). Tiles cover the bounding box.
; Colours (change after a board test, both places together; verify compares them): `figpal` (setup) and
; nexclash/terra_cresta.py FIGPAL.
; Images (card optimise.pattern-cache): an image number names a figure's graphic (kind, type, pre-shift). Its patterns are
; built once, before the first life (prebuild), into Next RAM (pages CPAGE up, 512 bytes an image), and stay in one of 32
; groups of four 4-bit patterns in the sprite memory while in use; a miss copies them in. A group shown by the last or this
; frame is never written. State page tables: META (the image's box), GRPOF (its group), OWNER / USED (a group's image, its
; last frame).
; Hooks run at 28 MHz and give the caller's speed and IFF back; code in alt ROM image 1, state page STATE at slot 0.
; R: not kept (the game sets R with LD R,A at 0x935F after every hook site, before its only R read; games/terra_cresta.md).
        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs there)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
V_N       EQU 0x0004                            ; not-address: state page offset: enemies recorded since the last view copy
V_OLD     EQU 0x0005                            ; not-address: sprites shown by the last commit
V_NEW     EQU 0x0006                            ; not-address: sprites made in this frame so far (0 between frames)
V_BAD     EQU 0x0007                            ; not-address: records or tiles dropped (the verifier fails on it)
V_SEQ     EQU 0x0008                            ; not-address: the frame's number (starts at 1: the engine's page data)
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
V_NC      EQU 0x0015                            ; not-address: records in CAR (drawn after the last view copy: shown first)
V_ALL     EQU 0x0016                            ; not-address: 1: every image is built (prebuild ran)
V_HOLD    EQU 0x0017                            ; not-address: not 0: a screen is being made, figures wait in REC for e_ready
V_R       EQU 0x0018                            ; not-address: a plane row counter
V_RR      EQU 0x0019                            ; not-address: the group to look at first on a miss
V_GRP     EQU 0x001A                            ; not-address: the figure's pattern group (0-31)
V_FN      EQU 0x001C                            ; not-address: 2 bytes: the routine `each` calls
V_IMG     EQU 0x001B                            ; not-address: the image number for the next record
REC       EQU 0x0020                            ; not-address: records, REC_SIZE bytes each
REC_SIZE  EQU 6                                 ; not-address: kind, x, y, stream (2), image number
NREC      EQU 20                                ; not-address: records a frame (13 seen at most)
CAR       EQU 0x00A0                            ; not-address: late enemy records, for the next view copy
V_IMG2    EQU 0x00C6                            ; not-address: make's own image number of a wide figure
PBR       EQU 0x00C0                            ; not-address: one record: of show_now, of prebuild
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
META      EQU 0x0500                            ; not-address: 4 bytes an image: tiles across (0: not built, 0xFF: empty), down, V_N0, V_MINR
GRPOF     EQU 0x0900                            ; not-address: 1 byte an image: its pattern group + 1 (0: not in the sprite memory)
OWNER     EQU 0x0A00                            ; not-address: 1 byte a group: its image (0xFF at start: none)
USED      EQU 0x0A20                            ; not-address: 1 byte a group: the commit that last showed it
NGRP      EQU 32                                ; not-address: pattern groups (four 4-bit patterns each)
CPAGE     EQU 40                                ; not-address: first Next page of the built images (16 a page, 11 pages)
SLOT2     EQU 10                                ; not-address: the game's page at 0x4000 (bank 5: never paged out)
IMG_ENEMY EQU 32                                ; not-address: image numbers: ship type * 4 + shift, enemies from here
IMG_BUL   EQU 160                               ; not-address: bullets (4), then the shots (8)
IMG_SHOT  EQU 164                               ; not-address: the shots' first image number
IMG_HIT   EQU 28                                ; not-address: ship type 0 once the ship is hit: its own images (as type 7)
IMG_WIDE  EQU 8                                 ; not-address: ship type 2, the docked wings, is 4 bytes wide: images 8-11
WIDE2     EQU 16                                ; not-address: its right part (tile column 2) has images 24-27 (a type the game lacks)
NIMG      EQU 172                               ; not-address: images
N_STYPE   EQU 6                                 ; not-address: ship graphic types in the game's table (0x8C23)
N_ETYPE   EQU 28                                ; not-address: enemy graphic types in the game's table (0x8DC5)
MAXSPR    EQU 128                               ; not-address: sprites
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

; Around a play hook: registers kept, 28 MHz as early as can be, the state page in. The play loop runs with interrupts off,
; so the EI (28 MHz still) is for a caller outside it only.
        MACRO PLOT_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        HLIB_IFF_DI
        push af
        push de
        push hl
        nextreg 0x50,STATE
        ENDM
        MACRO PLOT_OUT
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop af
        HLIB_IFF_EI
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ENDM

; ---- masked plotter entry (the player's ship and its parts): record the figure -------------------------------------------------------------------------
e_plot: ld a,(hl)                                ; the displaced instructions
        or a
        ret m                                   ; bit 7: not drawn (four of the five records in most frames)
        PLOT_IN
        ld a,(hl)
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
        cp N_STYPE
        jr nc,.bad
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 6
        rrca
        or l
        ld (V_IMG),a
        ld a,b
        add a,a
        add a,TYPES_LO
        ld l,a
        ld h,TAB_HI
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; the type's graphic offset
        ld a,b
        or a
        jr nz,.k
        ld a,h                                  ; type 0: the game changes its graphic when the ship is hit (0x9553)
        cp SITE_LOCAL_SHIP_GFX >> 8
        jr z,.k
        ld a,(V_IMG)
        add a,IMG_HIT
        ld (V_IMG),a
.k:     push hl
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
        call show_now
        jr .out
.bad:   ld hl,V_BAD
        inc (hl)
.out:   PLOT_OUT
        jp SITE_LOCAL_PLOT_BODY

; ---- OR plotter after CALL 0xA020 (D = y, E = x): record the figure when it is drawn ---------------------------------
e_orp:  PLOT_IN
        ld a,d
        and 0xFE
        ld d,a
        cp OR_YMAX
        jr nc,.out
        ld a,e
        cp OR_XMIN
        jr c,.out
        and 6
        rrca
        add a,IMG_BUL
        ld (V_IMG),a
        ld a,e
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
        call show_now
.out:   PLOT_OUT
        ld a,d                                  ; the displaced instructions
        and 0xFE
        jp SITE_LOCAL_ORPLOT_AFTER_CALL + 3

; ---- ring-buffer plotter entry (enemies): record the figure if the game draws it --------------------------------------
e_bplot:
        ld a,(hl)                               ; the displaced instructions
        or a
        ret m                                   ; bit 7: not drawn
        PLOT_IN
        ld a,(hl)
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
        ld a,b
        cp 32                                   ; not-address: enemy image numbers (types 0-27 in the game)
        jr nc,.bad
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 6
        rrca
        or l
        add a,IMG_ENEMY
        ld (V_IMG),a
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
        cp SITE_LOCAL_BPLOT_LATE_END & 0xFF     ; drawn after the view copy: shown with the next one
        ld b,2
        jr c,.late
        call add_rec
        call nc,prefetch
        jr .out
.bad:   ld hl,V_BAD
        inc (hl)
        jr .out
.late:  call add_car
.out:   PLOT_OUT
        jp SITE_LOCAL_BPLOT_ENTRY + 3

; ---- the shot plotter's CALL 0xA788 (E = x, D = y): record the shot, then the displaced CALL ----------------------------
e_shot: PLOT_IN
        ld a,e
        and 7
        add a,IMG_SHOT
        ld (V_IMG),a
        ld a,e
        and 7
        add a,SHOT_LO
        ld l,a
        ld h,SHOT_HI                            ; the shot's byte pair (0x8CBE + x AND 7, as 0xA4D5)
        ld b,3
shot_rec:
        call show_now
        PLOT_OUT
        call SITE_LOCAL_SHOT_SCREEN_ADDR        ; the displaced CALL, from the same SP
        jp SITE_LOCAL_SHOT_CALL + 3

; B = kind, E = x, D = y, HL = stream -> one record, HL = its last byte (V_BAD and carry on overflow). AF, BC lost.
add_rec:
        ld a,(V_N)
        cp NREC
        jr c,.r
.bad:   ld hl,V_BAD
        inc (hl)
        scf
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
        inc l
        ld a,(V_IMG)
        ld (hl),a
        or a
        ret

; HL = the last byte of the enemy record just made, before the view copy: its image goes into the sprite memory now, while
; the game still waits for the display, not while the beam comes back to the view. AF, BC, DE, HL lost.
prefetch:
        ld e,(hl)
        ld d,GRPOF >> 8
        ld a,(de)
        or a
        jr nz,.on
        push ix
        push iy
        ld a,l
        sub 5
        ld l,a
        push hl
        pop ix
        call miss
        pop iy
        pop ix
.on:    add a,(USED - 1) & 0xFF                 ; its group is in use: no other image takes it before the view copy
        ld l,a
        ld h,USED >> 8
        ld a,(V_SEQ)
        ld (hl),a
        ret

; B = kind, E = x, D = y, HL = stream, V_IMG = image: the figure becomes the frame's next sprites. AF, BC, DE, HL lost.
show_now:
        ld a,(V_HOLD)
        or a
        jp nz,add_rec
        push ix
        push iy
        ld ix,PBR
        ld (ix+0),b
        ld (ix+1),e
        ld (ix+2),d
        ld (ix+3),l
        ld (ix+4),h
        ld a,(V_IMG)
        ld (ix+5),a
        call figure1
        pop iy
        pop ix
        ret

; ---- the view was just copied, the beam is below it: the enemies as sprites; after the last figure: the end of the frame -------
        MACRO SHOW_IN                           ; registers kept, 28 MHz, the state page in
        push af
        HLIB_IFF_DI
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_SP
        nextreg 0x50,STATE
        ENDM
        MACRO SHOW_OUT
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        ENDM

e_view:                                          ; the site CALLs here
        PLOT_IN
        push ix
        push iy
        call enemies
        pop iy
        pop ix
        PLOT_OUT
        jp SITE_LOCAL_ORPLOT_LIST               ; the displaced CALL's routine, returning to the game
e_commit:                                        ; the site CALLs here
        PLOT_IN
        call frame_end
        PLOT_OUT
        jp SITE_LOCAL_SCROLL_ENTRY              ; the displaced CALL's routine, returning to the game

; ---- outside the play loop: no frame commit runs there, so these show or hide the figures ------------------------------
; a new life or game (the site CALLs here; 0x93AF clears and redraws the view): no figure stays on show
e_life: SHOW_IN
        call sprites_off
pre_c:  call prebuild                           ; (negative control "images built while playing": left out)
        SHOW_OUT
        jp SITE_LOCAL_LIFE_SETUP
; the game is over (the site JPs here): as above
e_over: SHOW_IN
        call sprites_off
        SHOW_OUT
        jp SITE_LOCAL_OVER_EXIT
; the `WINGER READY` screen, its ship just drawn on the new view: the ship as a sprite while the game waits
e_ready:
        SHOW_IN
        xor a
        ld (V_HOLD),a
        call enemies                            ; the ship's record, held while the screen was made
        call frame_end
        SHOW_OUT
        ld hl,14                                ; the displaced instruction (the text's place)
        jp SITE_LOCAL_READY_SHOWN + 3

sprites_off:                                      ; every record dropped, every sprite hidden
        xor a
        ld (V_N),a
        ld (V_NC),a
        ld (V_NEW),a
        inc a
        ld (V_HOLD),a
        jp frame_end

; Every image the game can ask for, built once, before the first life: a build takes 8,000 T of the game's frame, and
; what the game draws later in it (the WINGER READY text) must be there before the beam.
prebuild:
        ld hl,V_ALL
        ld a,(hl)
        or a
        ret nz
        inc (hl)
        ld ix,PBR
        ld (ix+5),0
.i:     call source
        jr c,.n
        call meta
        ld a,(hl)
        or a
        call z,make
.n:     inc (ix+5)
        ld a,(ix+5)
        cp NIMG
        jr nz,.i
        ret

; record IX, its image number set -> its kind and stream, from the game's tables; carry: the game has no such image.
source: ld a,(ix+5)
        ld (ix+0),1
        ld hl,SITE_LOCAL_ORPLOT_STREAM
        sub IMG_BUL
        jr c,.fig
        cp IMG_SHOT - IMG_BUL
        jr nc,.shot
        add a,a                                 ; a bullet: 16 bytes a pre-shift
        add a,a
        add a,a
        add a,a
        jr .add
.shot:  ld (ix+0),3
        ld hl,SITE_LOCAL_SHOT_PATTERNS
        sub IMG_SHOT - IMG_BUL
.add:   ld e,a
        ld d,0
        add hl,de
        jr .st
.fig:   ld a,(ix+5)
        and 3
        add a,a
        ld c,a                                  ; x AND 6
        ld a,(ix+5)
        srl a
        srl a                                   ; the type
        cp IMG_ENEMY / 4
        jr nc,.en
        ld (ix+0),0
        ld de,SITE_LOCAL_SHIP_HIT_GFX
        cp IMG_HIT / 4
        jr z,.sh
        ld de,SITE_LOCAL_SHIP_GFX
        or a
        jr z,.sh
        cp N_STYPE
        ccf
        ret c
        ld hl,SITE_LOCAL_PLOT_TYPES
        call .word
        ld a,(ix+5)
        srl a
        srl a
        cp 2
        ld hl,SITE_LOCAL_PLOT_TYPE2_SHIFTS
        jr z,.sh2
        jr .sh
.en:    sub IMG_ENEMY / 4
        cp N_ETYPE
        ccf
        ret c
        ld (ix+0),2
        ld hl,SITE_LOCAL_BPLOT_TYPES
        call .word
.sh:    ld hl,SITE_LOCAL_PLOT_SHIFTS
.sh2:   ld b,0
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        add hl,de                               ; pre-shift base + the type's offset
.st:    ld (ix+3),l
        ld (ix+4),h
        or a
        ret
.word:  add a,a                                 ; DE = word A of the table at HL
        ld e,a
        ld d,0
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ret

; the recorded enemies become the frame's first sprites (under everything else).
enemies:
        ld a,(V_NC)
        ld ix,CAR
        call figs                               ; those drawn after the last view copy
        ld a,(V_N)
        ld ix,REC
        call figs                               ; those drawn before this one
        xor a
        ld (V_NC),a
        ld (V_N),a
        ret

; the sprites the last frame used beyond this one's are hidden; the next frame starts at sprite 0.
frame_end:
        ld hl,V_SEQ
        inc (hl)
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
        xor a
        ld (V_NEW),a
        ret

; A records at IX -> sprites. IX moves past them.
figs:   or a
        ret z
        ld b,a
.f:     push bc
        call figure1
        ld de,REC_SIZE
        add ix,de
        pop bc
        djnz .f
        ret

; IX = record: the figure; a wide one in two parts (its right part is the image WIDE2 further, the same place).
figure1:
        call figure
        ld a,(ix+5)
        sub IMG_WIDE
        cp 4
        ret nc
        add a,IMG_WIDE + WIDE2
        ld (ix+5),a
; IX = record: its pattern group (built and copied in when needed), its fixed colour set, its sprites.
figure: ld h,GRPOF >> 8
        ld l,(ix+5)
        ld a,(hl)
        or a
        call z,miss
        dec a
        ld (V_GRP),a
        add a,USED & 0xFF
        ld l,a
        ld h,USED >> 8
        ld a,(V_SEQ)
        ld (hl),a
        ld a,(ix+0)
        add a,figoff & 0xFF
        ld l,a
        ld h,figoff >> 8
        ld c,(hl)                               ; the kind's palette offset * 16 (one colour set a kind)
        ld a,(V_SEQ)
colmix: and 0                                   ; not-address: 0 (negative control "colour changes between moments": 1)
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
        call meta
        ld a,(hl)
        inc a
        jr z,negattr                            ; an empty image
        dec a
        ld (V_NTX),a
        inc l
        ld a,(hl)
        ld (V_NTY),a
        inc l
        ld a,(hl)
        ld (V_N0),a
        inc l
        ld a,(hl)
        ld (V_MINR),a
        call show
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

; HL = the image's META entry. A lost.
meta:   ld l,(ix+5)
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,META >> 8
        ld h,a
        ret

; the image of record IX into a pattern group no shown figure uses (built first if it never was) -> A = group + 1.
miss:   ld a,(V_SEQ)
        ld b,a
        dec a
        ld c,a
        ld a,(V_RR)
        ld e,a
        ld d,NGRP
.s:     ld a,e
        and NGRP - 1
        ld e,a
        ld l,a
        ld h,OWNER >> 8
        ld a,(hl)
        inc a
        jr z,.got                               ; never held an image (its commit count says nothing)
        ld a,e
        add a,USED & 0xFF
        ld l,a
        ld h,USED >> 8
        ld a,(hl)
        cp b
        jr z,.n
        cp c
        jr nz,.got
.n:     inc e
        dec d
        jr nz,.s
        ld hl,V_BAD                             ; every group on show (the verifier fails on it)
        inc (hl)
        ld a,e
        and NGRP - 1
        ld e,a
.got:   ld a,e
        ld (V_GRP),a
        inc a
        ld (V_RR),a
        ld l,e
        ld h,OWNER >> 8
        ld b,(hl)                               ; the image that leaves the group
        ld a,(ix+5)
        ld (hl),a
        ld h,GRPOF >> 8
        ld l,b
evict:  ld (hl),0
        ld l,a
        ld a,e
        inc a
        ld (hl),a
        call meta
        ld a,(hl)
        or a
        call z,make
        call meta
        ld a,(hl)
        inc a
        jr z,.e                                 ; an empty image: nothing to copy
        dec a
        inc l
        ld b,(hl)
        ld c,a
        xor a
.t:     add a,c
        djnz .t
        add a,a
        add a,a
        ld e,a                                  ; 32-byte blocks: 4 a tile
        call mapimg
        ld a,(V_GRP)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x5B                               ; not-address: the sprite pattern port
.u:     REPT 32
        outinb
        ENDR
        dec e
        jp nz,.u
        nextreg 0x52,SLOT2
.e:     ld a,(V_GRP)
        inc a
        ret

; the image's page at 0x4000, HL = its 512 bytes there. AF lost.
mapimg: ld a,(ix+5)
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        add a,CPAGE
        nextreg 0x52,a
        ld a,(ix+5)
        and 0x0F
        add a,a
        add a,0x40
        ld h,a
        ld l,0
        ret

; build the image of record IX: its planes, its box (META), its tiles (Next RAM). Of a wide one both parts.
make:   call build
        call planes
        call bbox
        jr nc,.b
        call meta                               ; nothing in it
        ld (hl),0xFF
        ret
.b:     ld a,(V_NL)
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
        call iswide
        jr nc,store
        ld a,(ix+5)                             ; wide: tile columns 0 and 1, then the rest as the image WIDE2 further
        ld (V_IMG2),a
        and 0xEF                                ; not-address: WIDE2 off
        ld (ix+5),a
        ld a,(V_NTX)
        push af
        cp 3
        jr c,.w1
        ld a,2
        ld (V_NTX),a
.w1:    call store
        ld a,(ix+5)
        add a,WIDE2
        ld (ix+5),a
        pop af
        sub 2
        jr z,.none
        jr c,.none
        ld (V_NTX),a
        ld a,(V_N0)
        add a,8                                 ; not-address: two tiles of 4 nibbles
        ld (V_N0),a
        call store
        jr .w2
.none:  call meta
        ld (hl),0xFF
.w2:    ld a,(V_IMG2)
        ld (ix+5),a
        ret
; the box V_N0, V_MINR, V_NTX x V_NTY tiles of the planes as image (IX+5).
store:  call meta
        ld a,(V_NTX)
        ld (hl),a
        inc l
        ld a,(V_NTY)
        ld (hl),a
        inc l
        ld a,(V_N0)
        ld (hl),a
        inc l
        ld a,(V_MINR)
        ld (hl),a
        call mapimg
        push hl
        pop iy
        ld hl,tile1
        call each
        nextreg 0x52,SLOT2
        ret

; the figure's sprites: V_NTX x V_NTY tiles from pattern V_GRP * 4 on, left to right, row by row. HL = X, DE = Y,
; C = the 4-bit pattern, IYL = the sprite, IYH = the palette offset.
show:   ld a,(V_GRP)
        add a,a
        add a,a
        ld c,a
        ld a,(V_OFF)
        ld iyh,a
        ld a,(V_NEW)
        ld iyl,a
        ld a,(V_MINR)
        add a,31                                ; not-address: sprite border 32 less the planes' 1-row margin
        ld e,a
        ld d,0
        ld hl,(V_Y)
        add hl,de
        ex de,hl
        ld a,(V_NTY)
.ty:    ld (V_TY),a                             ; rows left
        ld a,(V_N0)
        add a,a
        add a,a
        add a,24                                ; not-address: sprite border 32 less the planes' 8-pixel margin
        ld l,a
        ld h,0
        ld a,(V_X)
        add a,l
        ld l,a
        jr nc,.x
        inc h
.x:     ld a,(V_NTX)
        ld b,a
.tx:    ld a,iyl
        cp MAXSPR
        jr nc,.full
        nextreg 0x34,a
        inc iyl
        ld a,l
        nextreg 0x35,a                          ; X
        ld a,iyh
        or h
        nextreg 0x37,a                          ; palette offset, X8
        ld a,e
        nextreg 0x36,a                          ; Y
        ld a,c
        srl a
        or 0xC0
        nextreg 0x38,a                          ; visible, attribute 4 on, pattern slot
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        bit 0,d
        jr z,.y
        inc a
.y:     nextreg 0x39,a                          ; 4-bit, the half, Y8
        inc c
        ld a,l
        add a,16                                ; not-address: a sprite's width
        ld l,a
        jr nc,.nx
        inc h
.nx:    djnz .tx
        ld a,e
        add a,16                                ; not-address: a sprite's height
        ld e,a
        jr nc,.ny
        inc d
.ny:    ld a,(V_TY)
        dec a
        jr nz,.ty
.end:   ld a,iyl
        ld (V_NEW),a
        ret
.full:  ld hl,V_BAD
        inc (hl)
        jr .end

; each: HL called for every tile (V_TX, V_TY), row by row.
each:   ld (V_FN),hl
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    ld hl,.b
        push hl
        ld hl,(V_FN)
        jp (hl)
.b:     ld a,(V_TX)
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

; the palette offset * 16 of each kind: 0 the player's ship, 1 enemy bullets, 2 enemies, 3 the player's shots
figoff: DB 0x00,0x10,0x20,0x30

; FIG = the record's 16 rows of (mask, graphic) x 4 (bytes 0-2 of the figure, byte 3 empty but in the wide ship type); kinds 0 and 2 masked.
build:  ld de,FIG
        ld l,(ix+3)
        ld h,(ix+4)
        ld a,(ix+0)
        cp 1
        jp z,orf
        cp 3
        jp z,shf
        call iswide
        jr c,wide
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
wide:   ld b,8
.m:     push bc
        ld bc,32                                ; not-address: LDI count, never reaches 0
        REPT 8                                  ; even line: bytes 0, 1, 2, 3 in stream order
        ldi
        ENDR
        ld a,e
        add a,6
        ld e,a
        ldi                                     ; odd line: byte 3, then 2, 1, 0
        ldi
        REPT 3
        ld a,e
        sub 4
        ld e,a
        ldi
        ldi
        ENDR
        ld a,e
        add a,6
        ld e,a
        pop bc
        djnz .m
        ret
; carry: record IX's image is the wide ship type (either part). A lost.
iswide: ld a,(ix+0)
        or a
        ret nz
        ld a,(ix+5)
        and 0xEF                                ; not-address: WIDE2 off
        sub IMG_WIDE
        cp 4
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
; rows -1 .. 16, its 24 pixels at columns 8-31, a wide one's 32 at 8-39), H = S dilated left and right, then for every 4 pixels the table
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
        REPT 4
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
v_outl: and 0xFF                                ; not-address: the outline option: 0 in the `No figure outlines` build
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

; one tile (V_TX, V_TY) of the planes -> 128 bytes at IY (moved on).
tile1:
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
        ld e,(hl)
        inc hl
        ld d,T4A_HI
        ld a,(de)
        ld (iy+0),a
        inc d
        ld a,(de)
        ld (iy+1),a
        ld e,(hl)
        inc hl
        ld d,T4A_HI
        ld a,(de)
        ld (iy+2),a
        inc d
        ld a,(de)
        ld (iy+3),a
        ld e,(hl)
        inc hl
        ld d,T4A_HI
        ld a,(de)
        ld (iy+4),a
        inc d
        ld a,(de)
        ld (iy+5),a
        ld e,(hl)
        inc hl
        ld d,T4A_HI
        ld a,(de)
        ld (iy+6),a
        inc d
        ld a,(de)
        ld (iy+7),a
        pop hl
        jr .nx
.zero:  xor a
        ld (iy+0),a
        ld (iy+1),a
        ld (iy+2),a
        ld (iy+3),a
        ld (iy+4),a
        ld (iy+5),a
        ld (iy+6),a
        ld (iy+7),a
.nx:    ld de,8
        add iy,de
        ld de,16
        add hl,de
        ld a,(V_R)
        inc a
        ld (V_R),a
        pop bc
        djnz .row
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

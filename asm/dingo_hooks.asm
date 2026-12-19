; Dingo (48K): the figures as hardware sprites over the game's own XOR plots (overlay). Engine nexclash/dingo.py, facts
; games/dingo.md, sites docs/sites/dingo.json (every game address below is a SITE_* name).
;
; Six figures: four monsters (records at figure.table), Dingo and Ted. Each plotter XORs the figure's old image and its new
; one straight into the ULA; the game reads no pixel back, and the ULA stays the game's own byte for byte. The 36 attribute
; stores of the figures' colour paint are CP (HL) in the build (the Python engine patches them), so the scenery cells keep
; their colours and the figure colour is the sprite's.
;   plotter entries (JP from the first instruction): the hook writes the figure's place and picture into the shadow table
;     (SHADOW: 6 entries of 8 bytes: plotted flag, X, Y, attribute 2, pattern n, source address of the picture), replays
;     the replaced instruction and jumps back into the plotter.
;   commit (CALL in place of LD A,(loop flag) at the end of one update): every entry plotted since the last commit is
;     written to its sprite, every other one hidden; a picture not yet converted is converted first from the game's own
;     shifted images (shift 0, two bytes a row) into pattern n (4 bit, ink = index 1; pattern palette block = figure type).
;   walk-in plot (Dingo between levels, no update loop): the same entry written at once and committed at once.
;   loop exit: every sprite hidden.
; Hook RAM and code live in scratch.area (bytes the game never touches); 28 MHz inside the commit and the exit, the
; caller's speed and R kept.

        DEVICE ZXSPECTRUMNEXT

ST        EQU SITE_SCRATCH_AREA                 ; 0xA900
SHADOW    EQU ST                                ; 6 entries x 8: +0 plotted, +1 X, +2 Y, +3 attribute 2, +4 pattern n, +5 +6 source
        ASSERT (SHADOW & 255) == 0
CONV      EQU ST + 0x30                         ; 32 bytes: pattern n converted (1) or not (0)
V_R       EQU ST + 0x50                         ; HLIB_V_R: 3 bytes
HLIB_V_R  EQU V_R
NSPR      EQU 6                                 ; not-address: sprites used (monsters 0-3, Dingo 4, Ted 5)
ESIZE     EQU 8                                 ; not-address: bytes of one shadow entry
DINGO_I   EQU 4                                 ; not-address: Dingo's sprite and shadow entry
TED_I     EQU 5                                 ; not-address: Ted's
PAT_DINGO EQU 8                                 ; not-address: patterns 0-7 monsters, 8-23 Dingo, 24-31 Ted
PAT_TED   EQU 24                                ; not-address
V_DIR     EQU SITE_LOCAL_VAR_DINGO              ; Dingo's image bytes: direction, frame; position x, y
V_FRM     EQU SITE_LOCAL_VAR_DINGO + 1
V_DX      EQU SITE_LOCAL_VAR_DINGO + 2
V_DY      EQU SITE_LOCAL_VAR_DINGO + 3
V_TX      EQU SITE_LOCAL_VAR_TED + 1            ; Ted: x, y, image
V_TY      EQU SITE_LOCAL_VAR_TED + 2
V_TI      EQU SITE_LOCAL_VAR_TED + 3

        INCLUDE "lib/hlib_speed.asm"

        MACRO HK_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ENDM

        ORG ST
        DS 0x58                                 ; the shadow table, the converted flags and HLIB_V_R, zero at the start
        INCLUDE "lib/hlib_r.asm"

; ---- monsters: JP from the plotter entry (IX = the record) -----------------------------------------------------------
e_mon:  HK_IN
        push ix
        pop hl
        ld a,l
        sub SITE_FIGURE_TABLE & 255
        ld d,a
        ld e,13                                 ; not-address: (offset x 13) >> 8 = the record's index (records are 21 bytes)
        mul d,e
        ld a,d
        cp SITE_FIGURE_COUNT
neg_mon: jp nc,mon_out
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,SHADOW >> 8                        ; HL = the entry
        ld b,0                                  ; the new picture: bit 0 = (+6), bit 1 = (+5), bit 2 = (+7) is 1, as the plotter adds 384, 768, 1536
        ld a,(ix+6)
        or a
        jr z,.a
        set 0,b
.a:     ld a,(ix+5)
        or a
        jr z,.b
        set 1,b
.b:     ld a,(ix+7)
        cp 1
        jr nz,.c
        set 2,b
.c:     ld c,0                                  ; the old picture the same way from (+9) (+8) (+20)
        ld a,(ix+9)
        or a
        jr z,.d
        set 0,c
.d:     ld a,(ix+8)
        or a
        jr z,.e
        set 1,c
.e:     ld a,(ix+20)
        cp 1
        jr nz,.f
        set 2,c
.f:     ld d,1                                  ; plotted; a monster in state 2 that has not moved is covered by the game's object: not shown
        ld a,(ix+7)
        cp 2
        jr nz,.g
        ld a,b
        cp c
        jr nz,.g
        ld a,(ix+2)
        cp (ix+10)
        jr nz,.g
        ld a,(ix+3)
        cp (ix+11)
        jr nz,.g
        ld d,0
.g:     ld (hl),d
        inc l
        ld a,(ix+2)                             ; x
        add a,32
        ld (hl),a
        ld a,0
        adc a,0                                 ; X bit 8; palette block 0 (monsters)
        ld e,a
        inc l
        ld a,(ix+3)                             ; y
neg_y:  add a,32
        ld (hl),a
        inc l
        ld (hl),e
        inc l
        ld (hl),b                               ; pattern n = the variant
        inc l
        ld d,b
        ld e,192                                ; not-address: half the bytes of a variant (8 shifts x 48 = 384): added twice
        mul d,e
        push hl
        ld hl,SITE_LOCAL_GFX_MONSTER
        add hl,de
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc l
        ld (hl),d
mon_out:
        ld a,R_MON
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld c,(ix+2)                             ; the replaced instruction
        jp SITE_PLOTTER_ENTRY + 3

; ---- Dingo in play: JP from the plotter entry; the first instruction LD BC,(x y) is replayed ------------------------------
e_dingo:
        HK_IN
        ld d,1                                  ; plotted
.sh:    ld b,0xFE                               ; an odd shift draws the even image: the ink starts at an even pixel
        call dingo_set
        ld a,R_DINGO
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld bc,(V_DX)
        jp SITE_LOCAL_PLOTTER_PLAYER + 4

; ---- Dingo's walk-in: JP from the plot of the new position; LD A,(frame) is replayed ----------------------------------------
e_walk: HK_IN
        ld d,1
        ld b,0xFF                               ; this plotter shifts by every pixel
        call dingo_set
        call commit_now
        ld a,1                                  ; shown at once; a plot of the update's own commit (level start) must not hide him
        ld (SHADOW + DINGO_I * ESIZE),a
        ld a,R_WALK
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld a,(V_FRM)
        jp SITE_LOCAL_PLOTTER_WALKIN + 3

; B = the mask of x. Sets Dingo's shadow entry from his variables.
dingo_set:
        ld hl,SHADOW + DINGO_I * ESIZE
        ld (hl),d
        inc l
        ld a,(V_DX)
        and b
        add a,32
        ld (hl),a
        ld a,0
        adc a,0
        or 0x10                                 ; palette block 1 (Dingo)
        ld c,a
        inc l
        ld a,(V_DY)
        add a,32
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        ld a,(V_FRM)
        add a,a
        add a,a
        ld b,a
        ld a,(V_DIR)
        add a,b
        ld b,a                                  ; the variant 0-15
        add a,PAT_DINGO
        ld (hl),a
        inc l
        ld d,b
        ld e,192                                ; not-address: bytes of one Dingo variant (shifts 0, 2, 4, 6 x 48)
        mul d,e
        push hl
        ld hl,SITE_LOCAL_GFX_DINGO
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc l
        ld (hl),d
        ret

; ---- Ted: JP from the plotter entry; LD BC,(x y) is replayed -------------------------------------------------------------
e_ted:  HK_IN
        ld a,(V_TX)                             ; Ted leaving: new place is the dummy (160,0): hide him, branch-free so R stays fixed
        xor 160                                 ; not-address: the dummy x of a figure off the board
        ld b,a
        ld a,(V_TY)
        or b
        add a,255
        ld a,0
        rla
        ld d,a
        ld hl,SHADOW + TED_I * ESIZE
        ld (hl),d
        inc l
        ld a,(V_TX)
        add a,32
        ld (hl),a
        ld a,0
        adc a,0
        or 0x20                                 ; palette block 2 (Ted)
        ld c,a
        inc l
        ld a,(V_TY)
        add a,32
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        ld a,(V_TI)
        ld b,a
        add a,PAT_TED
        ld (hl),a
        inc l
        ld d,b
        ld e,192
        mul d,e
        push hl
        ld hl,SITE_LOCAL_GFX_TED
        add hl,de
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc l
        ld (hl),d
        ld a,R_TED
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld bc,(SITE_LOCAL_VAR_TED + 1)
        jp SITE_LOCAL_PLOTTER_TED + 4

; ---- commit: CALL in place of LD A,(loop flag) ------------------------------------------------------------------------------
e_commit:
        HK_IN
        call commit_now
        ld a,R_COMMIT
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld a,(SITE_LOCAL_VAR_LOOP_FLAG)
        ret

; the shadow table to the sprites at 28 MHz; the stack is kept as found
commit_now:
        push af
        push bc
        push ix
        HLIB_SPEED_IN_SP
        call commit_all
        HLIB_SPEED_OUT_SP
        pop ix
        pop bc
        pop af
        ret

commit_all:
        ld ix,SHADOW
        ld b,NSPR
        ld c,0
.s:     ld a,(ix+0)
        or a
        jr z,.off
        ld (ix+0),0
        ld a,(ix+4)
        ld e,a
        ld d,0
        ld hl,CONV
        add hl,de
        ld a,(hl)
        or a
        call z,convert
        ld a,c
        nextreg 0x34,a
        ld a,(ix+1)
        nextreg 0x35,a
        ld a,(ix+2)
        nextreg 0x36,a
        ld a,(ix+3)
        nextreg 0x37,a
        ld a,(ix+4)
        or 0xC0
        nextreg 0x38,a
        nextreg 0x39,0x80
        jr .n
.off:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
.n:     ld de,ESIZE
        add ix,de
        inc c
        djnz .s
        ret

; HL = the converted flag, E = n, IX = the entry: the picture at its source (16 rows x 3 bytes, shift 0: the first two
; bytes) into pattern n, ink 1 (a 1 bit), 8 bytes a row
convert:
        ld (hl),1
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,e
        out (c),a
        ld l,(ix+5)
        ld h,(ix+6)
        ld d,16
.row:   ld a,(hl)
        call emit8
        inc hl
        ld a,(hl)
        call emit8
        inc hl
        inc hl
        dec d
        jr nz,.row
        pop bc
        ret

; A = 8 pixels -> 4 pattern bytes to the pattern port (bit 7 first; a pair is one byte, left pixel in the high nibble)
emit8:  ld b,4
        ld c,a
.p:     xor a
        rl c
        jr nc,.l
        ld a,0x10
.l:     rl c
        jr nc,.r
        or 1
.r:     out (0x5B),a                            ; not-address: the sprite pattern port
        djnz .p
        ret

; ---- loop exit: CALL in place of the CALL to the exit routine ----------------------------------------------------------
e_exit: HK_IN
        HLIB_SPEED_IN_SP
        ld hl,SHADOW
        ld b,NSPR * ESIZE
        xor a
.f:     ld (hl),a
        inc hl
        djnz .f
        ld b,NSPR
        ld c,0
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
        HLIB_SPEED_OUT_SP
        ld a,R_EXIT
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        jp SITE_LOCAL_LEAVE_TARGET
hooks_end:

R_MON     EQU 122                                 ; not-address: hlib_r_set deltas, set from the verifier's R check
R_DINGO   EQU 122                                 ; not-address
R_WALK    EQU 122                                 ; not-address
R_TED     EQU 122                                 ; not-address
R_COMMIT  EQU 122                                 ; not-address
R_EXIT    EQU 123                                 ; not-address

; ---- start-up, called once by the stub --------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0
        nextreg 0x40,0x01                       ; one colour per figure type: entry 1 of each 16-block
        nextreg 0x41,0xE3                       ; monsters bright magenta
        nextreg 0x40,0x11
        nextreg 0x41,0xFF                       ; Dingo bright white
        nextreg 0x40,0x21
        nextreg 0x41,0x1F                       ; Ted bright cyan
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
setup_end:

        SAVEBIN "dingo_hooks.bin",ST,hooks_end-ST
        SAVEBIN "dingo_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

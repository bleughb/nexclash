; International Karate (48K karate fighting) - the two fighters as hardware sprites over the game's own scenery. Engine nexclash/international_karate.py,
; facts games/international_karate.md, sites docs/sites/international_karate.json (every game address below is a SITE_* name).
;
; One composer per frame builds each fighter alone in a private work area (12 bytes x 48 rows, 1 bit a pixel) and ORs it
; into the back buffer, which the frame routine then copies to the screen. Two stores of the composer are made harmless in
; the game's code (LD (HL),A -> CP (HL): the pixel store and the cell recolour), so the buffer, and the screen, keep the
; clean scenery. The hooks:
;   e_p1, e_p2   (the CALLs that place fighter 1 / 2): HL = the image's top-left byte in the back buffer is kept; then the
;                displaced call into the game's own drawing routine.
;   e_commit     (the CALL after the visible copy): per fighter whose flag is set, the work area is shown as 6 x 3 sprites of
;                16 x 16, 4 bit (an all-zero block hides its sprite); the patterns are rebuilt only when the pose (image
;                pointer, mirror flag) is not the one built last; then the game's own end-of-frame routine.
;   e_hit      (the bonus round's hit test, 0x73D3): the game adds the two screen bytes where the flying thing's top line
;                goes: not 0 = hit. In the original the fighters stand in the screen; here their ink is taken from their work
;                areas, which hold the picture just shown (the test comes right after the frame routine).
;   e_clr0-3     (the four clears of the screen): every sprite hidden, then the displaced LD HL,nn.
; The hooks live in alt ROM image 1 at 0x386E; the state, the bit expansion tables and the keys in scratch.area (RAM the game
; never touches). 28 MHz inside, the caller's speed kept.

        DEVICE ZXSPECTRUMNEXT

ST        EQU SITE_SCRATCH_AREA
V_POS1    EQU ST                                ; fighter 1's buffer address (word), kept at its placement
V_POS2    EQU ST + 2
V_KEY1    EQU ST + 4                            ; the pose built last: image pointer (word), mirror flag
V_KEY2    EQU ST + 7
V_INIT    EQU ST + 10                           ; 0 until the first commit has built the tables
V_FLAGS   EQU ST + 11
V_FLIP    EQU ST + 12
V_KEYP    EQU ST + 13                           ; word: the current fighter's key
V_SPR     EQU ST + 15                           ; first sprite of the current fighter (0 or 18)
V_WORK    EQU ST + 16                           ; word: its work area
V_X       EQU ST + 18                           ; word: sprite X of its top-left block
V_Y       EQU ST + 20
V_CX      EQU ST + 21                           ; word: running X
V_CY      EQU ST + 23
V_BLK     EQU ST + 24
V_ID      EQU ST + 25
NZ        EQU ST + 0x20                         ; 36 bytes: 1 = the sprite's block has ink
PL        EQU (ST + 0xFF) & 0xFF00              ; not-address: four 256-byte tables, one per pattern byte of a source byte
BUFHI     EQU 0x38                              ; not-address: the back buffer lies 0x3800 above the screen
BLOCKS    EQU 18                                ; not-address: 6 x 3 blocks of 16 x 16 in a 12 x 48 byte work area
NSPR      EQU 36                                ; not-address: sprites used (two fighters)
        ASSERT PL >= NZ + NSPR
        ASSERT PL + 0x400 <= ST + 0x4FD

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x386E

; ---- local.fig1.place / local.fig2.place: CALL draw -> CALL e_p1 / e_p2 ---------------------------------------------
e_p1:   ld (V_POS1),hl
        jp SITE_LOCAL_FIG1_DRAW
e_p2:   ld (V_POS2),hl
        jp SITE_LOCAL_FIG2_DRAW

; ---- local.frame.commit: CALL end-of-frame -> CALL e_commit ---------------------------------------------------------
e_commit:
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(V_INIT)
        or a
        call z,hk_init
        ld a,(SITE_LOCAL_VAR_DRAW_FLAGS)
        ld (V_FLAGS),a
        bit 0,a
        jr z,.h1
        ld hl,V_KEY1
        ld (V_KEYP),hl
        ld a,(SITE_LOCAL_VAR_FLIP1)
        ld (V_FLIP),a
        ld hl,(V_POS1)
        ld de,SITE_LOCAL_WORK_FIGHTER1
        ld bc,(SITE_LOCAL_VAR_IMAGE1)
        xor a
        call hk_show
        jr .f2
.h1:    xor a
        ld b,BLOCKS
        call hk_hide_n
.f2:    ld a,(V_FLAGS)
        bit 1,a
        jr z,.h2
        ld hl,V_KEY2
        ld (V_KEYP),hl
        ld a,(SITE_LOCAL_VAR_FLIP2)
        ld (V_FLIP),a
        ld hl,(V_POS2)
        ld de,SITE_LOCAL_WORK_FIGHTER2
        ld bc,(SITE_LOCAL_VAR_IMAGE2)
        ld a,BLOCKS
        call hk_show
        jr .out
.h2:    ld a,BLOCKS
        ld b,BLOCKS
        call hk_hide_n
.out:
neg_spd: HLIB_SPEED_OUT_SP
neg_reg: pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_END_OF_FRAME

; ---- local.bonus.hit: AND A / INC HL / ADD A,(HL) -> CALL e_hit; HL = the thing's cell, its first byte in A ------------
e_hit:  push bc
        push de
        push af
        HLIB_SPEED_IN_SP
        call hk_ink
        or (hl)
        ld d,a
        inc hl
        call hk_ink
        or (hl)
        ld e,a
        HLIB_SPEED_OUT_SP
        pop af
        ld a,d
neg_sum: add a,e                                ; the game's own sum and flags
        pop de
        pop bc
        ret

; the ink the fighters on show have in the screen byte HL -> A; BC lost
hk_ink: push de
        ld a,(V_FLAGS)
        ld c,a
        ld b,0
        bit 0,c
        jr z,.n1
        ld de,(V_POS1)
        call hk_off
        jr c,.n1
        push hl
        ld hl,SITE_LOCAL_WORK_FIGHTER1
        add hl,de
        ld b,(hl)
        pop hl
.n1:
neg_two: bit 1,c
        jr z,.n2
        ld de,(V_POS2)
        call hk_off
        jr c,.n2
        push hl
        ld hl,SITE_LOCAL_WORK_FIGHTER2
        add hl,de
        ld a,(hl)
        or b
        ld b,a
        pop hl
.n2:    ld a,b
        pop de
        ret

; screen byte HL in the work area whose top-left byte is at DE in the back buffer -> DE = its offset; carry: outside. HL, BC kept
hk_off: push bc
        ld a,e
        and 31
        ld c,a
        ld a,l
        and 31
        sub c
        jr c,hk_no
neg_col: cp 12                                  ; not-address: bytes across
        jr nc,hk_no
        ld c,a
        push hl
        call hk_line
        ex de,hl
        ld e,a
        ld a,h
        sub BUFHI
        ld h,a
        call hk_line
        ld b,a
        ld a,e
        pop hl
        sub b
        jr c,hk_no
        cp 48                                   ; not-address: rows
        jr nc,hk_no
        push hl
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        ld e,c
        add hl,de
        ex de,hl
        pop hl
        pop bc
        or a
        ret
hk_no:  pop bc
        scf
        ret

; screen address HL -> A = its line, 0-191; B lost
hk_line: ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,h
        and 7
        or b
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ret

; hide B sprites from the id in A
hk_hide_n:
neg_hide: nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hk_hide_n
        ret

; HL = the fighter's top-left byte in the back buffer, DE = its work area, BC = its image pointer, A = its first sprite;
; V_FLIP and V_KEYP set. The patterns when the pose changed, then the sprite attributes.
hk_show:
        ld (V_SPR),a
        ld (V_WORK),de
        push bc
        ld a,h
        sub BUFHI
        ld b,a
        and 7
        ld c,a
        ld a,b
        and 0x18
        rlca
        rlca
        rlca
        or c
        ld c,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or c
neg_y:  add a,32
        ld (V_Y),a
        ld a,l
        and 0x1F
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
neg_x:  ld de,32
        add hl,de
        ld (V_X),hl
        pop bc
        ld hl,(V_KEYP)
        ld a,(hl)
        cp c
neg_key: jr nz,hs_miss
        inc hl
        ld a,(hl)
        cp b
        jr nz,hs_miss
        inc hl
        ld a,(V_FLIP)
        cp (hl)
        jr z,hs_hit
hs_miss:
        ld hl,(V_KEYP)
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld a,(V_FLIP)
        ld (hl),a
neg_build: call hk_build
hs_hit:
        ; the attributes: 18 blocks, 6 across, 3 down
        ld a,(V_SPR)
        ld d,a
        ld hl,NZ
        ld c,a
        ld b,0
        add hl,bc                               ; HL = the first block's flag
        ld a,(V_Y)
        ld (V_CY),a
        ld bc,(V_X)
        ld (V_CX),bc
        ld e,6                                  ; blocks left in the row
        ld a,BLOCKS
        ld (V_BLK),a
hs_j:   ld a,(hl)
        or a
        jr z,hs_off
        ld a,d
        nextreg 0x34,a
        ld a,(V_CX)
        nextreg 0x35,a
        ld a,(V_CY)
        nextreg 0x36,a
        ld a,(V_CX + 1)
neg_pal: nextreg 0x37,a                         ; attribute 2: palette offset 0, X bit 8
        ld a,d
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a                          ; 4 bit sprite, the half of the pattern
        jr hs_n
hs_off: ld a,d
        nextreg 0x34,a
        nextreg 0x38,0
hs_n:   inc hl
        inc d
        ld bc,(V_CX)
        ld a,c
        add a,16
        ld c,a
        jr nc,.x
        inc b
.x:     ld (V_CX),bc
        dec e
        jr nz,hs_c
        ld e,6
        ld bc,(V_X)
        ld (V_CX),bc
        ld a,(V_CY)
        add a,16
        ld (V_CY),a
hs_c:   ld a,(V_BLK)
        dec a
        ld (V_BLK),a
        jr nz,hs_j
        ret

; the 18 blocks of the work area V_WORK: for each, the flag NZ (ink in it) and, when it has ink, the pattern of sprite
; V_SPR + block (16 rows of 2 source bytes, stride 12)
hk_build:
        ld hl,(V_WORK)
        ld a,(V_SPR)
        ld d,a
        ld e,6
        ld b,BLOCKS
.n:     push bc
        push de
        push hl
        call hk_block
        pop hl
        pop de
        pop bc
        inc hl
        inc hl
        inc d
        dec e
        jr nz,.s
        ld e,6
        push de
        ld de,180                               ; not-address: 16 rows of 12 bytes, less the 6 blocks' 12
        add hl,de
        pop de
.s:     djnz .n
        ret

; HL = the block's first byte, D = its sprite: the flag, and the pattern when the block has ink
hk_block:
        ld a,d
        ld (V_ID),a
        push hl
        ld b,16
        xor a
        ld de,11
.e:     or (hl)
        inc hl
        or (hl)
        add hl,de
        djnz .e
        pop hl
        ld c,a
        ld a,(V_ID)
        push hl
        ld hl,NZ
        ld e,a
        ld d,0
        add hl,de
        ld a,c
        or a
        jr z,.z
        ld a,1
.z:     ld (hl),a
        pop hl
        ld a,c
        or a
        ret z
        ld a,(V_ID)                             ; the pattern port: pattern id >> 1, bit 7 = the odd half
        srl a
        ld b,a
        ld a,0
        rra
        or b
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld b,16
.r:     ld a,(hl)
        inc hl
        call hk_nib
        ld a,(hl)
        call hk_nib
        ld de,11
        add hl,de
        djnz .r
        ret

; A = 8 pixels -> 4 pattern bytes through the tables (a 1 bit is index 1, black); A, D, E lost
hk_nib:
        ld e,a
        ld d,PL >> 8
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        inc d
        ld a,(de)
        out (0x5B),a
        inc d
neg_ink: ld a,(de)
        out (0x5B),a
        ret

; the tables: for a source byte v, plane k holds the pattern byte of pixel pair k (bit 7/6 first)
hk_init:
        ld e,0
.v:     ld d,PL >> 8
        ld a,e
        ld c,4
.k:     rlca
        rlca
        ld b,a
        and 2
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,b
        and 1
        or h
        ld (de),a
        inc d
        ld a,b
        dec c
        jr nz,.k
        inc e
        jr nz,.v
        ld a,1
        ld (V_INIT),a
        ret

; ---- the four clears: LD HL,nn displaced --------------------------------------------------------------------------
e_clr0: call hk_hideall
        ld hl,HW_SCREEN
        ret
e_clr1: call hk_hideall
        ld hl,HW_ATTR + 0x2FE                  ; not-address: the last attribute byte but one
        ret
e_clr2: call hk_hideall
        ld hl,HW_SCREEN
        ret
e_clr3: call hk_hideall
        ld hl,HW_SCREEN
        ret

hk_hideall:
        push af
        push bc
        HLIB_SPEED_IN_SP
        xor a
        ld b,NSPR
neg_clr: call hk_hide_n
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,1                          ; offset 0, index 1 = black (the game's own figure ink)
        nextreg 0x41,0x00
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

        SAVEBIN "ik_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "ik_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

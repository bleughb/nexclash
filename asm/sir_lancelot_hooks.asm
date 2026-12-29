; Sir Lancelot (Melbourne House, 1984, 48K) - hardware sprites OVER the game's XOR figures (overlay).
; Every figure that moves is drawn by one mover (the site local.mover.entry): it paints the figure's attribute cells,
; then XORs the OLD and the NEW 16 x 16 image into the screen in one pass, and commits the new position to the
; figure's record (IX). Lancelot, the guards and creatures, and the lives row (one mover call a life, the loop
; counter B on the stack) all go through it. Every pixel write and the attribute painting stay the game's: its
; collision test reads the figure pixels and its ladder and wall tests read the painted cells.
; The hook after the XOR pass (local.mover.commit) puts the figure on a hardware sprite over its pixels, in its own
; colour (the attribute colour just painted). Sprite 0 Lancelot, 1-4 the guards, 5-14 the lives row. The room clear
; (screen.clear) hides every sprite; the next plots show the ones in the new room.
; All hooks live in alt ROM image 1 (no RAM but the stack), 28 MHz inside, the caller's speed kept on the stack.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

NSPR    EQU 15          ; not-address: sprites used (Lancelot, four guards, ten lives)
LIVES_MAX EQU 10        ; not-address: the lives row draws at most ten
LIVES_ID EQU 5          ; not-address: first sprite of the lives row
GUARD_STRIDE EQU 7      ; not-address: bytes in a guard's record
GUARD_N EQU 4           ; not-address: guard records

        ORG 0x386E
; ---- local.mover.commit: SET 0,(IY+10) displaced --------------------------------------------------------------
e_mv:   push af                 ; the caller's speed is kept here until the collision test is done
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,ixh
        cp SITE_LOCAL_REC_PLAYER >> 8
        jr nz,mv_end
        ld a,ixl
        cp SITE_LOCAL_REC_PLAYER & 255
        jr nz,mv_n1
        ld c,0
        jr mv_show
mv_n1:  cp SITE_LOCAL_REC_LIVES & 255
        jr z,mv_life
        sub SITE_LOCAL_REC_GUARDS & 255
        jr c,mv_end
        ld c,1                  ; guard n (0..3) -> sprite n + 1
mv_g:   sub GUARD_STRIDE
        jr c,mv_gd
        inc c
        jr mv_g
mv_gd:  ld a,c
        cp GUARD_N + 1
        jr nc,mv_end
        jr mv_show
mv_life:
        ld a,(SITE_LOCAL_VAR_LIVES)
        cp LIVES_MAX
        jr c,mv_l1
        ld a,LIVES_MAX
mv_l1:  ld hl,17
        add hl,sp               ; the loop counter B the lives row pushed: our 12 bytes + return 2 + AF 2 + C 1
        ld b,(hl)
neg_life:
        sub b                   ; the life's number from 0 = lives - remaining
        jr c,mv_end
        cp LIVES_MAX
        jr nc,mv_end
        add a,LIVES_ID
        ld c,a
mv_show:
        ld hl,2
        add hl,sp               ; the game's HL (image) and DE (screen address) as the hook was entered
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ex de,hl                ; HL image, DE screen
        ld a,c
neg_skip:
        call show
mv_end: pop af                  ; the caller's speed
        ld hl,8
        add hl,sp
        ld (hl),a
        pop hl
        pop de
        pop bc
        pop af
        set 0,(iy+10)
        call SITE_LOCAL_MOVER_COMMIT + 4        ; the game's collision test, at 28 MHz: its time pays for the sprite upload
        push af
        push hl
        ld hl,4
        add hl,sp
        ld a,(hl)
neg_spd:
        nextreg 0x07,a
        ld h,40                 ; the test paid more than the upload took: 640 T at the game's speed keep the original's pace
.w:     dec h
        jr nz,.w
        pop hl
        pop af
        inc sp
        inc sp
        ret

; ---- screen.clear: LD HL,nn displaced -------------------------------------------------------------------------
e_cl:   push af
        push bc
        HLIB_SPEED_IN_SP
neg_room:
        call hidall
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
neg_disp:
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR + 3

; A = sprite id, HL = the 32 image bytes (16 rows of 2), DE = the screen address of the image's top left. The sprite
; shows the image's ink there, in the colour just painted (ink, BRIGHT from the attribute).
show:   push de
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a               ; the id's pattern slot
        push af                 ; the id
        ex de,hl                ; DE = the image
        ld bc,128 * 256 + 0x5B  ; 128 pattern bytes, counted by OUTI
pix4:                           ; an image byte: 8 pixels -> 4 pattern bytes, a nibble (4 pixels) a table row of 2
neg_pix:
        ld a,(de)
        and 0xF0
        rrca
        rrca
        rrca
        add a,PIXTAB & 255
        ld l,a
        ld h,PIXTAB >> 8
        outi
        outi
        ld a,(de)
        and 15
        add a,a
        add a,PIXTAB & 255
        ld l,a
        ld h,PIXTAB >> 8
        outi
        outi
        inc de                  ; keeps the Z flag of the last OUTI
        jp nz,pix4
        pop af
        ld c,a
        ld a,(SITE_LOCAL_VAR_COLOUR)
        ld d,a
        and 7
        ld e,a
        ld a,d
        and 0x40
        rrca
        rrca
        rrca
        or e
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a                  ; palette offset << 4
        pop hl                  ; the screen address
        ld a,c
        nextreg 0x34,a
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a                 ; the column's x
        add a,32
        nextreg 0x35,a
        ld a,0
        adc a,0
        or d
        nextreg 0x37,a
        ld a,h
        and 0x18
        rlca
        rlca
        rlca
        ld e,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or e
        ld e,a
        ld a,h
        and 7
        or e                    ; the pixel row
neg_y:  add a,32
        nextreg 0x36,a
        ld a,c
        or 0xC0
        nextreg 0x38,a
        ld a,0x80
        nextreg 0x39,a
        ret

hidall: xor a
        ld b,NSPR
.h:     call hide
        inc a
        djnz .h
        ret

hide:   nextreg 0x34,a
        push af
        xor a
        nextreg 0x38,a
        pop af
        ret

        ALIGN 32
PIXTAB: db 0x00,0x00, 0x00,0x01, 0x00,0x10, 0x00,0x11, 0x01,0x00, 0x01,0x01, 0x01,0x10, 0x01,0x11
        db 0x10,0x00, 0x10,0x01, 0x10,0x10, 0x10,0x11, 0x11,0x00, 0x11,0x01, 0x11,0x10, 0x11,0x11
; ---- attribute shadow (round 2): the colour map the game's logic reads lives at 0xD800-0xDAFF (visible map | 0x8000).
; The routine at 0x60B1 builds every cell address the readers and the figure painter use; its last two instructions
; (OR 0x58 / LD D,A) are replaced by e_base, which keeps A and the flags as the game left them and sets bit 7 of D,
; so the readers and the painter see only the shadow. The scenery writers below store to the shadow and to the visible
; map. DE/HL hold the shadow (DE) or visible (HL) address as the game's code leaves them; SET/RES 7 flip between.
; ---- local.attr.base: OR 0x58 / LD D,A displaced; RET: the cell address now points into the shadow --------------------
e_base: or 0x58
        ld d,a
neg_b:
        set 7,d
        ret

; ---- local.attr.wipe: LD (HL),A / ADD HL,DE / DJNZ, rows of cells set to 0 ----------------------------------------
e_wipe:
wipe_l:     ld (hl),a
        set 7,h
        ld (hl),a
neg_w:
        res 7,h
        add hl,de
        djnz wipe_l
        jp SITE_LOCAL_ATTR_WIPE + 4

; ---- local.attr.feature: the two cells of a room feature, value 0x46 ---------------------------------------------
e_feat:
feat_l:     ld (hl),a
        set 7,h
        ld (hl),a
        res 7,h
        inc l
        ld (hl),a
        set 7,h
        ld (hl),a
        res 7,h
        add hl,de
        djnz feat_l
        jp SITE_LOCAL_ATTR_FEATURE + 6

; ---- local.attr.clear: LD BC,02FF / LD (HL),7 / LDIR / RET, the map filled with white ------------------------------
e_clr:  ld bc,SITE_LOCAL_ATTR_COUNT-1
        ld (hl),7
        ldir
neg_c:
        push de
        push hl
        ld hl,SITE_LOCAL_ATTR_SHADOW
        ld de,SITE_LOCAL_ATTR_SHADOW+1
        ld bc,SITE_LOCAL_ATTR_COUNT-1
        ld (hl),7
        ldir
        pop hl
        pop de
        ret

; ---- local.attr.marker: DE = shadow cell; LD (DE),A / INC E / LD (DE),A / RET ---------------------------------------
e_mark: ld (de),a
        res 7,d
        ld (de),a
        set 7,d
        inc e
        ld (de),a
        res 7,d
neg_m:
        ld (de),a
        set 7,d
        ret

; ---- local.attr.cycle: DE = shadow cell; LD (DE),A / BIT 1,(IY+10) -----------------------------------------------
e_cyc:  ld (de),a
        res 7,d
neg_y2:
        ld (de),a
        set 7,d
        bit 1,(iy+10)
        jp SITE_LOCAL_ATTR_CYCLE + 5

; ---- local.attr.tile: DE = shadow cell; LD (DE),A / POP DE / RET -------------------------------------------------
e_tile: ld (de),a
neg_t:
        res 7,d
        ld (de),a
        pop de
        ret

; ---- local.attr.blast (never reached in the recording): DE = shadow cell, two cells of 0x57 -----------------------
e_blast:
        ld (de),a
        res 7,d
        ld (de),a
        set 7,d
        inc de
        ld (de),a
        res 7,d
        ld (de),a
        set 7,d
        jp SITE_LOCAL_ATTR_BLAST + 3
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT            ; the NSPR pattern slots zero
        xor a
        out (c),a
        ld d,NSPR
.p:     ld b,0
.q:     out (0x5B),a
        djnz .q
        dec d
        jr nz,.p
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; offset n, index 1 = Spectrum colour n (BRIGHT n >= 8)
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
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
neg_s:
        ld hl,HW_ATTR           ; the shadow starts as a copy of the visible map
        ld de,SITE_LOCAL_ATTR_SHADOW
        ld bc,SITE_LOCAL_ATTR_COUNT
        ldir
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sl_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sl_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

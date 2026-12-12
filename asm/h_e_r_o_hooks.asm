; H.E.R.O. (Activision, 1984, 48K) - the moving figures as hardware sprites OVER the game's XOR figures (overlay).
; Every figure is a 16-pixel-wide image (2 bytes a row) XORed onto the screen by one plotter (SITE_PLOTTER_ENTRY: A rows,
; B pixel shift, HL screen address, DE image) from 22 CALL sites, or by the hero plotter (SITE_LOCAL_PLOT_HERO, one CALL,
; both images from the hero's variables). Every pixel write stays the original's (the game reads the screen: the laser and
; the walls). The CALL operands are patched to the hooks below; a hook shows or hides the figure's sprites, then goes on
; into the game's own plotter with every register as the CALL left it, so the stack's top is still the caller's return.
;   h_plot : the return address (the stack) names the CALL site in a table the build writes at tab (5 bytes a site: return
;            address, action, slot, palette): 0 hide a slot, 1 show a slot, 2 show a creature (the slot from its record, the
;            colour from its record's colour byte), 3 hide a creature.
;   h_hero : shows slot 0 from the hero's new image (24 rows).
;   h_gate : the wall-gated plotter (the hero walking in and out) draws only into cells without bit 7: the hero stays as
;            the game draws it, its sprites are hidden.
;   e_cls, e_play : a bitmap clear: hide every sprite, then the clear.
; A slot is two sprites (rows 0-15, rows 16-31) with pattern slots equal to their ids (2 x slot, 2 x slot + 1). The ink is
; palette index 1 of the slot's palette offset (offset n = Spectrum colour n, 8 and up bright).
; All hooks live in alt ROM image 1, hold no state but the stack, run at 28 MHz and give the caller's speed back.

        DEVICE ZXSPECTRUMNEXT

TAB_N   EQU 22                  ; not-address: the plotter's CALL sites in the table (the build asserts it)
NSPR    EQU 16                  ; not-address: sprites used: 8 slots of two
ENT_STRIDE EQU 16               ; not-address: a creature record's size
ENT_COL EQU 9                   ; not-address: the colour byte's offset in a creature record
ENT_N   EQU 4                   ; not-address: creature records
HERO_ROWS EQU 24                ; not-address: the hero image's rows
HERO_PAL EQU 5                  ; not-address: the hero's palette offset: cyan, as the game paints its cells
HERO_NEW_SHIFT EQU 2            ; not-address: offset of the shift in the hero's new-image variables
HERO_NEW_IMAGE EQU 8            ; not-address: offset of the image pointer in the hero's new-image variables
; the hook's work block on the stack: a 10-byte block of its own, then the saved registers
W_ID    EQU 0                   ; not-address: first sprite id
W_PAL   EQU 1                   ; not-address: palette offset
W_ROWS  EQU 2                   ; not-address: rows
W_SHIFT EQU 3                   ; not-address: pixel shift
W_HL    EQU 4                   ; not-address: screen address
W_DE    EQU 6                   ; not-address: image address
W_X     EQU 8                   ; not-address: x
W_Y     EQU 9                   ; not-address: y
S_IX    EQU 12                  ; not-address: the caller's IX (after the speed word at 10)
S_HL    EQU 14                  ; not-address: the caller's HL
S_DE    EQU 16                  ; not-address: the caller's DE
S_BC    EQU 18                  ; not-address: the caller's BC
S_AF    EQU 20                  ; not-address: the caller's AF
S_RET   EQU 22                  ; not-address: the caller's return address

        INCLUDE "lib/hlib_speed.asm"

        MACRO HK_IN                     ; registers, the caller's speed, then 28 MHz; IX = the work block
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        push af
        push af
        push af
        push af
        push af
        ld ix,0
        add ix,sp
        ENDM
        MACRO HK_OUT                    ; ends with the caller's registers back and the speed restored
        pop af
        pop af
        pop af
        pop af
        pop af
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        ORG 0x386E                      ; not-address: the free span of the 48K ROM: the alt ROM image's hook base
; ---- every CALL of the one-image plotter ------------------------------------------------------------------------
h_plot: HK_IN
        ld e,(ix+S_RET)
        ld d,(ix+S_RET+1)
        ld hl,tab
        ld b,(hl)
        inc hl
.s:     ld a,(hl)
        cp e
        jr nz,.nx
        inc hl
        ld a,(hl)
        cp d
        jr z,.ok
        dec hl
.nx:    inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .s
        jr pl_end                       ; a CALL site the table does not know: nothing shown
.ok:    inc hl
        ld a,(hl)                       ; action
        inc hl
        ld c,(hl)                       ; slot
        inc hl
        ld b,(hl)                       ; palette
        cp 2
        jr c,pl_fix
        jr z,pl_ent
        ; 3: hide a creature
        call entslot
        jr c,pl_end
        call hide2
        jr pl_end
pl_ent: call entslot                    ; 2: show a creature: C = slot, HL = its colour byte
        jr c,pl_end
        ld a,(hl)
        ld b,a
        and 7
        ld d,a
        ld a,b
        and 0x40                        ; BRIGHT
        rrca
        rrca
        rrca
        or d
        ld b,a
        jr pl_show
pl_fix: or a                            ; 0: hide a slot, 1: show a slot
        jr nz,pl_show
neg_hide:
        call hide2
        jr pl_end
pl_show:
        ld (ix+W_PAL),b
        ld a,c
        add a,a
        ld (ix+W_ID),a
        ld a,(ix+S_AF+1)
        ld (ix+W_ROWS),a
        ld a,(ix+S_BC+1)
        ld (ix+W_SHIFT),a
        ld a,(ix+S_HL)
        ld (ix+W_HL),a
        ld a,(ix+S_HL+1)
        ld (ix+W_HL+1),a
        ld a,(ix+S_DE)
        ld (ix+W_DE),a
        ld a,(ix+S_DE+1)
        ld (ix+W_DE+1),a
        call show
pl_end: HK_OUT
        jp SITE_PLOTTER_ENTRY

; the creature record at the caller's IX: carry set when it is none of the table's records. Out: C = slot (1-4), HL = its
; colour byte
entslot:
        ld l,(ix+S_IX)
        ld h,(ix+S_IX+1)
        ld de,SITE_LOCAL_ENTITY_TABLE
        or a
        sbc hl,de
        ld a,h
        or a
        jr nz,.bad
        ld a,l
        and ENT_STRIDE-1
        jr nz,.bad
        ld a,l
        cp ENT_STRIDE*ENT_N
        jr nc,.bad
        rrca
        rrca
        rrca
        rrca
        inc a
        ld c,a
        ld l,(ix+S_IX)
        ld h,(ix+S_IX+1)
        ld de,ENT_COL
        add hl,de
        or a
        ret
.bad:   scf
        ret

; ---- the hero plotter's CALL -------------------------------------------------------------------------------------
h_hero: HK_IN
        ld hl,(SITE_LOCAL_HERO_NEW_SCREEN)
        ld (ix+W_HL),l
        ld (ix+W_HL+1),h
        ld a,(SITE_LOCAL_HERO_NEW_SCREEN+HERO_NEW_SHIFT)
        ld (ix+W_SHIFT),a
        ld hl,(SITE_LOCAL_HERO_NEW_SCREEN+HERO_NEW_IMAGE)
        ld (ix+W_DE),l
        ld (ix+W_DE+1),h
        ld (ix+W_ID),0
        ld (ix+W_PAL),HERO_PAL
        ld (ix+W_ROWS),HERO_ROWS
        call show
        HK_OUT
        jp SITE_LOCAL_PLOT_HERO

; ---- the wall-gated plotter's CALLs: the hero is the game's, its sprites go ----------------------------------------
h_gate: HK_IN
        ld c,0
        call hide2
        HK_OUT
        jp SITE_LOCAL_PLOT_GATED

; ---- a bitmap clear: the figures go with it ---------------------------------------------------------------------------
e_cls:  HK_IN
neg_cls:
        call hidall
        HK_OUT
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+3
e_play: HK_IN
neg_play:
        call hidall
        HK_OUT
        ld hl,HW_SCREEN
        jp SITE_LOCAL_CLEAR_PLAY+3

; ---- sprites -------------------------------------------------------------------------------------------------------
; show the work block's figure: the image from W_DE, rows W_ROWS, at the screen address W_HL and shift W_SHIFT
show:   ld l,(ix+W_HL)
        ld h,(ix+W_HL+1)
        ld a,l                          ; x = (column) * 8 + shift
        and 31
        add a,a
        add a,a
        add a,a
        add a,(ix+W_SHIFT)
        ld (ix+W_X),a
        ld a,h                          ; y = ((H & 0x18) << 3) | ((L & 0xE0) >> 2) | (H & 7)
        and 0x18
        rlca
        rlca
        rlca
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,h
        and 7
        or b
        ld (ix+W_Y),a
        ld a,(ix+W_ROWS)                ; first sprite: rows 0-15
        ld d,a
        cp 17
        jr c,show_r1
        ld d,16
show_r1: ld l,(ix+W_DE)
        ld h,(ix+W_DE+1)
        ld a,(ix+W_ID)
        call upl
        ld (ix+W_DE),l
        ld (ix+W_DE+1),h
        ld a,(ix+W_ID)
        ld c,(ix+W_Y)
        call spr
        ld a,(ix+W_ROWS)                ; second sprite: rows 16-31
        sub 16
        jr c,show_h2
        jr z,show_h2
        ld d,a
        cp 17
        jr c,show_r2
        ld d,16
show_r2: ld l,(ix+W_DE)
        ld h,(ix+W_DE+1)
        ld a,(ix+W_ID)
        inc a
        call upl
        ld a,(ix+W_Y)
        add a,16
neg_y:  ld c,a
        ld a,(ix+W_ID)
        inc a
        jr spr
show_h2: ld a,(ix+W_ID)
        inc a
        jr hide

; sprite A at (W_X, C), palette W_PAL, visible. Pattern slot = id.
spr:    ld d,a
        nextreg 0x34,a
        ld a,(ix+W_X)
        add a,32
        nextreg 0x35,a
        ld a,0
        adc a,0
        ld b,a
        ld a,(ix+W_PAL)
        add a,a
        add a,a
        add a,a
        add a,a
        or b
        nextreg 0x37,a
        ld a,c
        add a,32
        nextreg 0x36,a
        ld a,d
        or 0xC0
        nextreg 0x38,a
        ld a,0x80
        nextreg 0x39,a
        ret

; A = pattern slot, D = rows (0-16) from the image at HL, the rest of the 16 rows blank. HL moves on past the rows.
upl:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,d
        or a
        jr z,.blank
        ld b,a
.r:     ld e,(hl)
        call pix4
        inc hl
        ld e,(hl)
        call pix4
        inc hl
        djnz .r
.blank: ld a,16
        sub d
        ret z
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
.z:     out (0x5B),a
        djnz .z
        ret

; E = 8 pixels -> 4 pattern bytes (value 1 = ink)
pix4:   call pix2
        call pix2
        call pix2
pix2:   xor a
        sla e
        jr nc,pix_a
neg_pix:
        ld a,0x10
pix_a:  sla e
        jr nc,pix_b
        inc a
pix_b:  out (0x5B),a
        ret

hide:   nextreg 0x34,a
        nextreg 0x38,0
        ret
; C = slot: both sprites
hide2:  ld a,c
        add a,a
        call hide
        inc a
        jr hide
hidall: xor a
        ld b,NSPR
.h:     call hide
        inc a
        djnz .h
        ret

tab:    ds 1+5*TAB_N
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG HW_SCREEN+0x9000            ; not-address: size, mask or offset
setup:  ld bc,HW_PORT_SPRITE_SLOT       ; the NSPR pattern slots zero
        xor a
        out (c),a
        ld d,NSPR
.p:     ld b,0
.q:     out (0x5B),a
        djnz .q
        dec d
        jr nz,.p
        nextreg 0x43,0x20               ; sprite palette 0, auto-increment off
        ld hl,colours                   ; offset n, index 1 = Spectrum colour n (BRIGHT n >= 8)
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
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "hero_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "hero_setup.bin",HW_SCREEN+0x9000,setup_end-(HW_SCREEN+0x9000); not-address: size, mask or offset

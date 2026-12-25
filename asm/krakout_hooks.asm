; Krakout (Gremlin Graphics, 1987, 48K): the moving figures as hardware sprites OVER the game's own screen.
;
; The game ORs each figure (16 x 16, two bytes a row) into a back buffer, copies the dirty cells to the screen and
; restores them from the tile graphics. Nothing the game does changes. Three hooks:
;   h_fig  the composer's entry (the CALL of its address helper): notes the figure, from its record, as a sprite
;          attribute set in a table (position, image number, colour), then does the displaced jump
;   h_com  the frame routine's CALL of the tile restore: after the copier has put the figures on the screen, the
;          noted sprites are written (the 5-byte form, 4-bit patterns) and the ones shown last time hidden
;   h_clr  the whole-screen clear: every sprite hidden
; The 16 x 16 images of the game's graphics table are 4-bit patterns in pattern memory from the start (setup), one
; colour a nibble value. Hooks run at 28 MHz and give the caller's speed back; R is set as the original's
; instructions leave it (the game takes random numbers from R). Code and state: CODE_PAGE at slot 1 while a hook runs.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
ROM_PAGE EQU 25
PAT_PAGE EQU 26                 ; two pages of 128-byte patterns (one 16K bank)
NSKIP   EQU 6                   ; images 0-5 lie in the system variables (keyboard state, FRAMES ...): not static, no sprite
NFREE   EQU 96                  ; flags of the restore's scan done at 28 MHz (three rows; figures start at the fourth)
NFIG    EQU 16                  ; figures a frame the table holds
NIMG    EQU 96                  ; images in the graphics table, 32 bytes each
HLIB_V_R EQU v_r
DELTA_FIG EQU 17                ; R: original M1s minus the hook's (hooklib.r_delta), measured by the verify
DELTA_COM EQU 117
DELTA_CLR EQU 116

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
; ---------------------------------------------------------------- figure: IX = the record, SP+2 = the caller's return
; It runs the game's own address helper too, at 28 MHz (that time pays for the hook's way in and out). The helper sets A, F, B, C and L:
; nothing of them is kept.
fig:    ld a,r
        ld (v_r),a
        HLIB_SPEED_IN_ABC v_spd
        push de
        push hl
        ld a,(v_n)
        cp NFIG
        jr c,.room
        ld hl,v_ovf
        inc (hl)
        jr .out
.room:  ld a,(ix+6)
        and 0x1F
        jr nz,.bad              ; not on the 32-byte grid of the table
        ld a,(ix+7)
        sub high SITE_GFX_TABLE
        jr c,.bad
        cp 16
        jr nc,.bad
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(ix+6)
        rlca
        rlca
        rlca
        or d                    ; the image number
        cp NSKIP
        jr c,.out               ; its bytes are system variables the ROM changes: the ULA keeps that figure
        cp NIMG
        jr nc,.bad
        ld e,a
        ld a,(ix+0)
.neg_x: add a,32                ; sprite x: screen x + 32
        ld c,a
        sbc a,a
        and 1                   ; its ninth bit
        ld b,a
        ld a,(v_n)
        ld h,0
        ld l,a
        push de
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de               ; 5n
        ld de,figs
        add hl,de
        pop de                  ; E = image number
        ld (hl),c               ; attribute 0: x
        inc hl
        ld a,(ix+1)
        add a,32                ; sprite y: screen y + 32
        ld (hl),a
        inc hl
        ld (hl),b               ; attribute 2: x bit 8
        inc hl
        ld a,e
.neg_img: srl a
        or 0xC0
        ld (hl),a               ; attribute 3: visible, 5-byte form, pattern 5:0
        inc hl
        ld a,e
        and 1
        rrca
        rrca                    ; pattern bit 6 in bit 6
        or 0x80                 ; attribute 4: 4-bit sprite
        ld (hl),a
        ld hl,v_n
        inc (hl)
        jr .out
.bad:   ld hl,v_bad
        inc (hl)
.out:   ld a,DELTA_FIG
        call hlib_r_set
        pop hl
        pop de
        call SITE_LOCAL_FIGURE_ADDRESS
        ld (v_a),a
        ld a,(v_r+1)
        ld r,a
        ld a,(v_spd)
.neg_spd: nextreg 0x07,a
        ld a,(v_a)
        ret

; ---------------------------------------------------------------- commit: write the noted sprites, hide the others
; Then the first NFREE flags of the restore's own scan, at 28 MHz (the rows no figure reaches: the time the hooks take is paid back
; here). The restore goes on from the last clear flag. It sets A, F and HL itself: nothing of them is kept.
com:    ld a,r
        ld (v_r),a
        push bc
        HLIB_SPEED_IN_ABC v_spd
        push de
        call put
        ld hl,(SITE_LOCAL_RESTORE_ENTRY+1) ; the scan's start, from the restore's own LD HL
        ld b,NFREE
        xor a
.scan:  inc hl
        or (hl)
        jr nz,.hit
        djnz .scan
        jr .n
.hit:   dec hl                  ; a flag is set here: the restore's to find
.n:     ld a,NFREE
        sub b
        ld b,a
        add a,a
        add a,b                 ; the scan's three instructions a flag, for R
        add a,DELTA_COM
        call hlib_r_set
        pop de
        pop bc
        ld a,(v_r+1)
        ld r,a
        ld a,(v_spd)
        nextreg 0x07,a
        xor a
        ret

; ---------------------------------------------------------------- clear: every sprite hidden
clr:    HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        xor a
        ld (v_n),a
        call put
        ld a,DELTA_CLR
        call hlib_r_set
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        HLIB_R_OUT
        ret

; the sprite table out: v_n attribute sets from sprite 0, sprites v_n.. up to the last frame's count hidden; v_n = 0
put:    ld a,(v_n)
        ld e,a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,e
        or a
        jr z,.hide
        ld d,a
        add a,a
        add a,a
        add a,d                 ; 5 bytes each
        ld b,a
        ld c,0x57
        ld hl,figs
        otir
.hide:  ld a,(v_prev)
        sub e
        jr z,.done
        jr c,.done
        ld d,a
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,e
        out (c),a
        ld c,0x57
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.h
.done:  ld a,e
        ld (v_prev),a
        xor a
        ld (v_n),a
        ret
code_end:
        ASSERT code_end <= 0x2E00

        ORG 0x3600
v_r:    ds 3,0
v_n:    db 0                    ; sprites noted this frame
v_prev: db 0                    ; sprites written at the last commit
v_ovf:  db 0                    ; figures past the table (counted, never in a good run)
v_bad:  db 0                    ; figures whose graphic is not in the table (counted)
v_spd:  db 0                    ; the caller's speed
v_a:    db 0                    ; the address helper's A
vars_end:
        ORG 0x3640
figs:   ds 5 * NFIG,0
figs_end:
        ASSERT figs_end <= 0x3800
        ORG 0x3D00
page_end:

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
; the composer's CALL of its address helper -> CALL h_fig: the body, which runs the helper itself
h_fig:  nextreg 0x51,CODE_PAGE
        call fig
        nextreg 0x51,255
        ret
; the frame routine's CALL of the tile restore -> CALL h_com: the body, then the restore from where the body's scan stopped
h_com:  nextreg 0x51,CODE_PAGE
        call com
        nextreg 0x51,255
        jp SITE_LOCAL_RESTORE_ENTRY+4
; the screen clear's LD HL,screen -> JP h_clr: the body, then the displaced load and on
h_clr:  nextreg 0x51,CODE_PAGE
        call clr
        nextreg 0x51,255
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+3
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3A00

; ---- setup (stub bank, 0xD000): the patterns, the sprite palette, every sprite hidden, sprites on
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window the pattern pages are mapped into
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x55,PAT_PAGE
        ld hl,SETUP_WINDOW
        ld d,32                 ; 8192 bytes
        call .pat
        nextreg 0x55,PAT_PAGE+1
        ld hl,SETUP_WINDOW
        ld d,NIMG*128/256-32    ; the rest
        call .pat
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x4B,0          ; colour 0 of a 4-bit pattern is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,pal
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        xor a
.hide:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg 0x15,0x01       ; sprites on, in front of the screen
        ret
.pat:   ld bc,0x5B
        otir
        dec d
        jr nz,.pat
        ret
pal:    ds 16,0                 ; the engine's colour choices (RRRGGGBB)
setup_end:

        SAVEBIN "krakout_page.bin",page,page_end-page
        SAVEBIN "krakout_ven.bin",ven,ven_end-ven
        SAVEBIN "krakout_setup.bin",setup,setup_end-setup

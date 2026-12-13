; Druid (Firebird, 48K) - hardware sprites OVER the game's own figures (overlay).
; The game keeps drawing, erasing and copying every figure on the ULA exactly as before. These hooks stage each figure at its
; plotter and put 4 sprites of 16 x 16 (4-bit, one colour a figure type) on it when the update's copy loops are done:
;   h_fig    SITE_LOCAL_FIGURE_DRAW: slot (SITE_LOCAL_VAR_SLOT), x, y and the graphic address (DE) go into the slot's record
;   h_shot   SITE_LOCAL_MISSILE_DRAW: the spell shot (record 7): screen address HL, x shift from C, graphic from the shot index
;   h_commit SITE_LOCAL_UPDATE_COMMIT: every staged record becomes sprites, every other record's sprites are hidden, the
;            records are cleared; patterns are converted from the game's 1-bit graphics into the record's own 4 (shot: 1)
;            pattern slots when its graphic address (or the shot's shift) differs from the one last uploaded
;   h_clear, h_copier, h_menu: hide every sprite and clear the records (screen clear, room redraw, spell window)
; Sprite id = pattern number = 4 * record + part (part 0 cols 0-15 rows 0-15, 1 cols 16-23 rows 0-15, 2 cols 0-15 rows 16-20,
; 3 cols 16-23 rows 16-20); the shot uses id and pattern 28. 4-bit pattern P is pattern slot P / 2, second half when P is odd.
; Record (16 bytes): +0 valid, +1/+2 sprite x (9 bits, ULA x + 32), +3 sprite y (ULA y + 32), +4/+5 graphic address,
; +6 shot shift, +8/+9 graphic address last uploaded, +10 shift last uploaded. Scratch SCR after the 8 records.
; Hooks live in alt ROM image 1 (0x386E); the commit runs at 28 MHz (the caller's speed kept on the stack), the staging and
; hide hooks at the caller's speed.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

RECLEN  EQU 16                  ; not-address: bytes of one record
NREC    EQU 8                   ; not-address: records: figure slots 0-6 and the shot
NSPR    EQU 32                  ; not-address: sprite ids hidden by a clear (4 a record)
R_VALID EQU 0
R_XL    EQU 1
R_XH    EQU 2
R_Y     EQU 3
R_GL    EQU 4
R_GH    EQU 5
R_SH    EQU 6
R_LGL   EQU 8
R_LGH   EQU 9
R_LSH   EQU 10
STATE   EQU SITE_LOCAL_VAR_STATE
SCR     EQU STATE + RECLEN * NREC
SCR_XL  EQU SCR                 ; word: sprite x of the record being shown
SCR_XH  EQU SCR + 1
SCR_Y   EQU SCR + 2
SCR_PAL EQU SCR + 3             ; palette offset << 4
SCR_R   EQU SCR + 4             ; record number
SCR_SH  EQU SCR + 5             ; shot shift

        ORG 0x386E
; ---- SITE_LOCAL_FIGURE_DRAW: LD HL,(buffer address) / LD B,21 displaced -> JP h_fig ------------------------------
h_fig:  push af
        push bc
        ld a,(SITE_LOCAL_VAR_SLOT)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,0
        ld hl,STATE
        add hl,bc
        ld (hl),1
        inc hl
        ld a,(SITE_LOCAL_VAR_X)
.neg_x:
        add a,24                ; sprite x = x - 8 + 32
        ld (hl),a
        inc hl
        ld a,0
        adc a,0
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_VAR_Y)
.neg_y:
        add a,75                ; sprite y = y + 43 + 32
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        pop bc
        pop af
        ld hl,(SITE_LOCAL_VAR_BUFFER_ADDR)
        ld b,21
        jp SITE_LOCAL_FIGURE_DRAW+5

; ---- SITE_LOCAL_MISSILE_DRAW: LD A,H / ADD A,24 / LD H,A displaced -> JP h_shot ------------------------------------
; HL = screen address of the shot's top row byte, C = x (bits 2-1 = shift pairs), graphic index in SITE_LOCAL_VAR_SHOT_IDX.
h_shot: push af
        push bc
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        add a,32
        ld (STATE + RECLEN * 7 + R_XL),a
        ld a,0
        adc a,0
        ld (STATE + RECLEN * 7 + R_XH),a
        ld a,l
        and 0xE0
        rrca
        rrca
        ld b,a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        or b
        ld b,a
        ld a,h
        and 7
        or b
        add a,32
        ld (STATE + RECLEN * 7 + R_Y),a
        ld a,(SITE_LOCAL_VAR_SHOT_IDX)
        and 3
        rrca
        rrca
        ld (STATE + RECLEN * 7 + R_GL),a
        ld a,(SITE_LOCAL_VAR_SHOT_IDX)
        srl a
        srl a
        add a,high SITE_GFX_TABLE
        ld (STATE + RECLEN * 7 + R_GH),a
        ld a,c
        and 6
        ld (STATE + RECLEN * 7 + R_SH),a
        ld a,1
        ld (STATE + RECLEN * 7 + R_VALID),a
        pop bc
        pop af
        ld a,h
        add a,24
        ld h,a
        jp SITE_LOCAL_MISSILE_DRAW+4

; ---- SITE_LOCAL_UPDATE_COMMIT: LD A,(HW_CHARS) displaced -> JP h_commit ------------------------------------------
h_commit:
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        ld hl,STATE
        ld d,0
.r:     ld a,(hl)
        or a
        jr z,.h
.neg_clr:
        ld (hl),0               ; the record is consumed
        ld a,d
        push de
        push hl
        call show_rec
        pop hl
        pop de
        jr .n
.h:     ld a,d
.neg_hide:
        call hide_rec
.n:     ld bc,RECLEN
        add hl,bc
        inc d
        ld a,d
        cp NREC
        jr nz,.r
        pop hl
        pop de
.neg_spd:
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld a,(HW_CHARS)
        jp SITE_LOCAL_UPDATE_COMMIT+3

; ---- the hide-all sites ------------------------------------------------------------------------------------------
h_clear:
        call hide_all
        ld a,0
        out (HW_PORT_ULA),a
        jp SITE_SCREEN_CLEAR+4

h_copier:
        call hide_all
        ld a,(SITE_LOCAL_VAR_COPIER_IN)
        ld b,a
        jp SITE_COPIER_ENTRY+4

h_menu: call hide_all
        ld hl,HW_ATTR + 256
        ld (hl),0
        jp SITE_LOCAL_MENU_DRAW+5

; every register and flag kept: the records cleared (also the uploaded-graphic memory: the next show uploads again), every
; sprite id 0-31 hidden
hide_all:
        push af
        push bc
        push de
        push hl
        ld hl,STATE
        ld de,STATE + 1
        ld bc,RECLEN * NREC - 1
        ld (hl),0
.neg_all:
        ldir
        xor a
        ld b,NSPR
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        pop hl
        pop de
        pop bc
        pop af
        ret

; A = record number: its 4 sprites hidden; A, B lost
hide_rec:
        add a,a
        add a,a
        ld b,4
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        ret

; HL -> a staged record, A = its number: uploads the patterns when needed, writes its sprites. Every register lost.
show_rec:
        ld (SCR_R),a
        push hl
        inc hl
        ld a,(hl)
        ld (SCR_XL),a
        inc hl
        ld a,(hl)
        ld (SCR_XH),a
        inc hl
        ld a,(hl)
        ld (SCR_Y),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (SCR_SH),a
        ld a,e                  ; graphic index = (D - high gfx) * 4 + E / 64
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        sub high SITE_GFX_TABLE
        add a,a
        add a,a
        or b
        ld hl,paltab
.p:     ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        inc b
        dec b
        jr z,.f
        cp b
        jr nc,.p
.f:     ld a,c
        swapnib
        ld (SCR_PAL),a
        pop hl
        push hl
        ld bc,R_LGL
        add hl,bc
        ld a,(SCR_R)
        cp 7
        jr z,.shot
        ld a,(hl)
.neg_cache:
        cp e
        jr nz,.upf
        inc hl
        ld a,(hl)
        cp d
        jr z,.draw
        dec hl
.upf:   ld (hl),e
        inc hl
        ld (hl),d
        ex de,hl
        ld a,(SCR_R)
        call upl_fig
        jr .draw
.shot:  ld a,(hl)
        cp e
        jr nz,.ups
        inc hl
        ld a,(hl)
        cp d
        jr nz,.ups
        inc hl
        ld a,(SCR_SH)
        cp (hl)
        jr z,.draw
.ups:   pop hl
        push hl
        ld bc,R_LGL
        add hl,bc
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(SCR_SH)
        ld (hl),a
        ex de,hl
        call upl_shot
.draw:  ld a,(SCR_R)
        add a,a
        add a,a
        ld b,a                  ; B = sprite id = pattern number
.sp:    ld a,b
        nextreg 0x34,a
        ld hl,(SCR_XL)
        bit 0,b
        jr z,.nx
        ld de,16
        add hl,de
.nx:    ld a,l
        nextreg 0x35,a
        ld a,(SCR_Y)
        bit 1,b
        jr z,.ny
        add a,16
.ny:    nextreg 0x36,a
        ld a,h
        and 1
        ld c,a
        ld a,(SCR_PAL)
.neg_pal:
        or c
        nextreg 0x37,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,b
        srl a
        or 0xC0
        nextreg 0x38,a
        inc b
        ld a,(SCR_R)
        cp 7
        jr z,.e
        ld a,b
        and 3
        jr nz,.sp
.e:     pop hl
        ret

; HL = graphic (21 rows of 3 bytes), A = record 0-6: its 4 patterns; HL, A, B, C, D, E lost
upl_fig:
        add a,a
        ld d,a                  ; pattern slot of parts 0 and 1
        call psel
        push hl
        ld b,16
        call rows2
        pop hl
        ld a,d
        or 0x80
        call psel
        push hl
        inc hl
        inc hl
        ld b,16
        call rows1
        pop hl
        ld a,d
        inc a
        call psel
        ld bc,48
        push hl
        add hl,bc
        ld b,5
        call rows2
        ld b,88
        call zfill
        pop hl
        ld a,d
        inc a
        or 0x80
        call psel
        ld bc,50
        add hl,bc
        ld b,5
        call rows1
        ld b,88
        jp zfill

; HL = graphic, A = shift (0-6): the shot's pattern 28: 8 rows of the first byte shifted right into two bytes, 8 empty rows
upl_shot:
        ld d,a
        ld a,14
        call psel
        ld a,8
.r:     push af
        ld a,(hl)
        ld b,a
        ld c,0
        ld a,d
        or a
        jr z,.n
.s:     srl b
        rr c
        dec a
        jr nz,.s
.n:     ld a,b
        call b4
        ld a,c
        call b4
        inc hl
        inc hl
        inc hl
        pop af
        dec a
        jr nz,.r
        ld b,64
        jp zfill

; A -> pattern upload select (port 0x303B: pattern slot, bit 7 = second half)
psel:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; B rows of 2 graphic bytes (3 bytes a row in the graphic) -> 8 pattern bytes a row
rows2:  ld a,(hl)
        call b4
        inc hl
        ld a,(hl)
        call b4
        inc hl
        inc hl
        djnz rows2
        ret

; B rows of 1 graphic byte -> 4 pattern bytes and 4 empty ones a row
rows1:  ld a,(hl)
        call b4
        xor a
        out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        inc hl
        inc hl
        inc hl
        djnz rows1
        ret

; B empty pattern bytes
zfill:  xor a
.l:     out (0x5B),a            ; not-address: the sprite pattern port
        djnz .l
        ret

; A = 8 pixels -> 4 pattern bytes (value 1 = ink, leftmost pixel = high nibble); HL kept, A and E lost
b4:     push hl
        ld e,a
        swapnib
        and 0x0F
        add a,a
        ld l,a
        ld h,high nibtab
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        ld a,e
        and 0x0F
        add a,a
        ld l,a
.neg_nib:
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop hl
        ret

; (first index not below, palette offset) pairs; the last pair (0) takes the rest. Graphic index: 0-15 Druid, 16-21 shots
; (water, fire, electricity: a guess), 32-39 hooded, 40 beetle, 48 skeleton, 56 snake, 64 bat, 72 eye, 80 slime, 88 demon,
; 96-106 flames and debris, everything else grey.
paltab: db 16,1, 18,11, 20,12, 22,13, 32,14, 40,2, 48,3, 56,4, 64,5, 72,6, 80,7, 88,8, 96,9, 107,10, 0,14

        ALIGN 256
; nibble (leftmost pixel = bit 3) -> two pattern bytes (leftmost pixel = high nibble of a byte)
nibtab: db 0x00,0x00, 0x00,0x01, 0x00,0x10, 0x00,0x11
        db 0x01,0x00, 0x01,0x01, 0x01,0x10, 0x01,0x11
        db 0x10,0x00, 0x10,0x01, 0x10,0x10, 0x10,0x11
        db 0x11,0x00, 0x11,0x01, 0x11,0x10, 0x11,0x11
rom_end:

; ---- start-up, called once by the stub -------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n, index 1 = RGB332 colour n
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
        nextreg 0x1C,2          ; reset the sprite clip index
        nextreg 0x19,0          ; clip: x 0-255, y 64-191 = the play area (the HUD is never covered)
        nextreg 0x19,255
        nextreg 0x19,64
        nextreg 0x19,191
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
; 0 unused, 1 Druid bright yellow, 2 hooded bright magenta, 3 beetle bright red, 4 skeleton white, 5 snake orange,
; 6 bat violet, 7 eye bright cyan, 8 slime pink, 9 demon dark red, 10 flames orange-yellow, 11 shot 16-17 blue-cyan,
; 12 shot 18-19 orange-red, 13 shot 20-21 pale cyan, 14 anything else grey, 15 unused
colours:
        db 0x00,0xFC,0xE3,0xE0,0xFF,0xF0,0x8B,0x1F
        db 0xF3,0xA0,0xF8,0x0F,0xF4,0xDF,0x92,0xB6
setup_end:

        SAVEBIN "dr_rom.bin",0x386E,rom_end-0x386E      ; not-address: the alt ROM image's free area
        SAVEBIN "dr_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

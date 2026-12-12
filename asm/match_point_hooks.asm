; Match Point (Sinclair, 48K) - hardware sprites OVER the game's own figures (overlay).
; One masked plotter (SITE_PLOTTER_ENTRY) draws every figure from an IX record: +2 x, +3 y; the caller has set the new
; graphic pointer (SITE_LOCAL_VAR_GFX: rows, width, data; 1 bit a pixel), the shift flag (x - 8), the second part flag
; and pointer, and the erase-only flag. The plotter erases the old image and ORs the new one. Every pixel write stays
; (the game never reads figure pixels back); this hook, at the plotter's entry, shows the new image as 16 x 16 sprite
; tiles from the record's slots, or hides them when the call is erase-only:
;   part 1 at the byte column (x - 8 if shifted) / 8, row y; part 2 (when flagged) at column x / 8, row y + rows of part 1.
; The screen build (the call that copies the background to the screen) hides every slot first.
; Records: players 6 slots (4 + 2), ball 1, shadow 1, judges 2 each; one colour a record (design: one a figure type).
; All hooks live in alt ROM image 1 (0x386E), stateless (the stack only), 28 MHz inside, the caller's speed kept on the stack.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

NREC    EQU 6
RECLEN  EQU 9                   ; not-address: bytes of one table entry
NSLOT   EQU 18                  ; not-address: sprite slots used

FR_X    EQU 0                   ; the frame the hook keeps on the stack, addressed by IX (IX itself saved)
FR_Y    EQU 1
FR_ROWS EQU 2
FR_W    EQU 3
FR_BASE EQU 4
FR_NX   EQU 5
FR_NY   EQU 6
FR_PAL  EQU 7
FR_TY   EQU 8
FR_TX   EQU 9
FR_SLOT EQU 10
FR_TROW EQU 11
FR_TCOL EQU 12
FR_G    EQU 13                  ; word: the tile row's first graphic byte
FR_ENT  EQU 15                  ; word: the record's table entry
FR_RX   EQU 17
FR_RY   EQU 18
FRAME   EQU 20

        ORG 0x386E
; ---- SITE_PLOTTER_ENTRY: LD E,(IX+4) displaced -> JP h_plot ------------------------------------------------
h_plot: push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        push ix
        push ix
        pop hl                  ; HL = the record
        ld de,rectab
        ld b,NREC
.f:     ld a,(de)
        cp l
        jr nz,.n
        inc de
        ld a,(de)
        dec de
        cp h
        jr z,.hit
.n:     ld a,e
        add a,RECLEN
        ld e,a
        jr nc,.m
        inc d
.m:     djnz .f
        jp leave                ; not a figure record: the plotter as the game has it
.hit:   ld c,(ix+2)
        ld b,(ix+3)
        ld hl,-FRAME
        add hl,sp
        ld sp,hl
        ld ix,0
        add ix,sp
        ld (ix+FR_ENT),e
        ld (ix+FR_ENT+1),d
        ld (ix+FR_RX),c
        ld (ix+FR_RY),b
        ld hl,8
        add hl,de
        ld a,(hl)
        ld (ix+FR_PAL),a
        ld a,(SITE_LOCAL_VAR_HIDE)
        or a
neg_hide:
        jr nz,pl_hide
        ld a,(SITE_LOCAL_VAR_SHIFT_ADJ)
        or a
        ld a,c
        jr z,pl_nx
        sub 8
pl_nx:    and 0xF8
        ld (ix+FR_X),a
        ld (ix+FR_Y),b
        ld hl,(SITE_LOCAL_VAR_GFX)
        ld e,(ix+FR_ENT)
        ld d,(ix+FR_ENT+1)
        inc de
        inc de
        call do_part
        ld e,(ix+FR_ENT)
        ld d,(ix+FR_ENT+1)
        ld hl,5
        add hl,de
        ex de,hl                ; DE -> the part 2 fields
        ld a,(SITE_LOCAL_VAR_PART2)
        or a
        jr z,pl_p2off
        ld hl,(SITE_LOCAL_VAR_GFX)
        ld a,(hl)               ; rows of part 1
        add a,(ix+FR_RY)
        ld (ix+FR_Y),a
        ld a,(ix+FR_RX)
        and 0xF8
        ld (ix+FR_X),a
        ld hl,(SITE_LOCAL_VAR_GFX2)
neg_p2:
        call do_part
        jr pl_out
pl_p2off: call hide_part
        jr pl_out
pl_hide:  ld e,(ix+FR_ENT)
        ld d,(ix+FR_ENT+1)
        inc de
        inc de
        call hide_part          ; leaves DE at the part 2 fields
        call hide_part
pl_out:   ld hl,FRAME
        add hl,sp
        ld sp,hl
leave:  pop ix
        pop hl
        pop de
neg_spd:
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
neg_disp:
        ld e,(ix+4)             ; the displaced instruction
        jp SITE_PLOTTER_ENTRY+3

; ---- SITE_LOCAL_SCREEN_BUILD_CALL: CALL SITE_LOCAL_SCREEN_BUILD -> CALL h_build -------------------------------
h_build:
        push af
        push bc
        HLIB_SPEED_IN_SP
        xor a
        ld b,NSLOT
neg_build:
        call hide_n
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp SITE_LOCAL_SCREEN_BUILD

; A = first slot, B = count (0 allowed): hidden
hide_n: inc b
        jr .e
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
.e:     djnz .l
        ret

hide_a: nextreg 0x34,a
        nextreg 0x38,0
        ret

; DE -> base, nx, ny of a part: all its slots hidden; DE left three further on
hide_part:
        ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        inc de
        ld b,a
        ld a,(de)
        inc de
        push de
        ld e,a
        ld d,b
        mul d,e
        ld b,e
        ld a,c
        call hide_n
        pop de
        ret

; HL -> a graphic (rows, width, data), DE -> base, nx, ny; (IX+FR_X), (IX+FR_Y) the part's top left. Every tile
; of the part's slots shown or hidden.
do_part:
        ld a,(de)
        ld (ix+FR_BASE),a
        ld (ix+FR_SLOT),a
        inc de
        ld a,(de)
        ld (ix+FR_NX),a
        inc de
        ld a,(de)
        ld (ix+FR_NY),a
        ld a,(ix+FR_NX)
        or a
        ret z
        ld a,(ix+FR_NY)
        or a
        ret z
        ld a,(hl)
        ld (ix+FR_ROWS),a
        inc hl
        ld a,(hl)
        ld (ix+FR_W),a
        inc hl
        ld (ix+FR_G),l
        ld (ix+FR_G+1),h
        ld (ix+FR_TY),0
.ty:    ld (ix+FR_TX),0
.tx:    ld a,(ix+FR_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(ix+FR_ROWS)
        sub b
        jr c,.h
        jr z,.h
        cp 17
        jr c,.r1
        ld a,16
.r1:    ld (ix+FR_TROW),a
        ld a,(ix+FR_TX)
        add a,a
        ld b,a
        ld a,(ix+FR_W)
        sub b
        jr c,.h
        jr z,.h
        cp 3
        jr c,.c1
        ld a,2
.c1:    ld (ix+FR_TCOL),a
        call tile_show
        jr .nt
.h:     ld a,(ix+FR_SLOT)
        call hide_a
.nt:    inc (ix+FR_SLOT)
        inc (ix+FR_TX)
        ld a,(ix+FR_TX)
        cp (ix+FR_NX)
        jr nz,.tx
        ld l,(ix+FR_W)          ; the next tile row: 16 rows of graphic on
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(ix+FR_G)
        ld d,(ix+FR_G+1)
        add hl,de
        ld (ix+FR_G),l
        ld (ix+FR_G+1),h
        inc (ix+FR_TY)
        ld a,(ix+FR_TY)
        cp (ix+FR_NY)
        jr nz,.ty
        ret

; The tile of slot FR_SLOT: its pattern (128 bytes) from the graphic, then its attributes.
tile_show:
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(ix+FR_SLOT)
        out (c),a
        ld l,(ix+FR_G)
        ld h,(ix+FR_G+1)
        ld a,(ix+FR_TX)
        add a,a
        add a,l
        ld l,a
        jr nc,.a
        inc h
.a:     ld b,(ix+FR_TROW)
.r:     push bc
        ld a,(hl)
        call b4
        ld a,(ix+FR_TCOL)
        cp 2
        jr nz,.z
        inc hl
        ld a,(hl)
        dec hl
        call b4
        jr .w
.z:     xor a
        call b4z
.w:     ld e,(ix+FR_W)
        ld d,0
        add hl,de
        pop bc
        djnz .r
        ld a,16
        sub (ix+FR_TROW)
        jr z,.s
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
.t:     out (0x5B),a            ; not-address: the sprite pattern port
        djnz .t
.s:     ld a,(ix+FR_SLOT)
        nextreg 0x34,a
        ld l,(ix+FR_X)
        ld h,0
        ld a,(ix+FR_TX)
        rlca
        rlca
        rlca
        rlca
        ld e,a
        ld d,0
        add hl,de
neg_x:
        ld de,32                ; the sprite plane is 32 pixels left of and above the screen
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        or (ix+FR_PAL)
        nextreg 0x37,a
        ld l,(ix+FR_Y)
        ld h,0
        ld a,(ix+FR_TY)
        rlca
        rlca
        rlca
        rlca
        ld e,a
        ld d,0
        add hl,de
neg_y:
        ld de,32
        add hl,de
        ld a,l
        nextreg 0x36,a
        ld a,h
        and 1
        or 0x80
        nextreg 0x39,a
        ld a,(ix+FR_SLOT)
        or 0xC0
        nextreg 0x38,a
        ret

; A = 8 pixels -> 4 pattern bytes (value 1 = ink); HL kept
b4:     push hl
        ld e,a
        rrca
        rrca
        rrca
        rrca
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
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop hl
        ret
b4z:    out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        out (0x5B),a            ; not-address: the sprite pattern port
        ret

; one entry per record: record address, then (base slot, tiles across, tiles down) of part 1 and of part 2, palette << 4
rectab: dw SITE_LOCAL_RECORD_PLAYER_NEAR
        db 0, 2, 2, 4, 2, 1, 0xF0
        dw SITE_LOCAL_RECORD_PLAYER_FAR
        db 6, 2, 2, 10, 2, 1, 0xF0
        dw SITE_LOCAL_RECORD_SHADOW
        db 12, 1, 1, 0, 0, 0, 0x70
        dw SITE_LOCAL_RECORD_BALL
        db 13, 1, 1, 0, 0, 0, 0xE0
        dw SITE_LOCAL_RECORD_JUDGE_A
        db 14, 2, 1, 0, 0, 0, 0xD0
        dw SITE_LOCAL_RECORD_JUDGE_B
        db 16, 2, 1, 0, 0, 0, 0xD0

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
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "mp_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "mp_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

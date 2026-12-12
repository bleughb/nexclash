; Galaxians clone (48K) - hardware sprites OVER the game's XOR figures (overlay). Engine nexclash/galaxians.py,
; facts games/galaxians.md, sites docs/sites/galaxians.json (every game address below is a SITE_* name).
;
; The figure table holds 62 records of 6 bytes (y, x, shape, colour attribute, ...). One XOR plotter draws and erases
; every figure: HL = the image's rows, B bytes wide, C rows, called from the figure routine (local.figure.plot) and,
; for the erase with the hit test, from the object loop (local.object.erase). The record being plotted is the word at
; local.figure.pointer. A figure is drawn when its (y, x, shape) differs from the key the hook last stored for its
; record, and erased when it equals it (the plotter XORs: a second plot of the same image takes it away). Every pixel
; write stays the original's (the game reads the screen for its hit test), so the sprite only covers the ink.
;   e_a, e_b  (the CALLs of the two plotters): sprite i (the record's index) shows the image, 16 x 16, 4 bit, in the
;             colour of the record's attribute byte; a figure taller than 16 rows (the ship) has a second sprite
;             64 + i, 16 rows lower, on the other half of the pattern. An image 3 bytes wide is cut to the 16 pixels
;             that hold its ink (shift s, 0-8). Then the game's own plotter runs, with the registers it was given.
;   e_clr     (screen.clear): every sprite hidden, every key forgotten, then the displaced LD HL,screen.
;   e_msg     (the Game over message over the play area): the same, then the text printer.
; The hooks live in alt ROM image 1 at 0x386E; the keys, the nibble table and the variables in scratch.area (RAM the
; game never touches). 28 MHz inside, the caller's speed and R kept.

        DEVICE ZXSPECTRUMNEXT

ST        EQU SITE_SCRATCH_AREA                 ; 62 keys of 4 bytes: y, x, shape, shown (0 = nothing shown); zero at the start
        ASSERT (ST & 255) == 0
V_R       EQU ST + 0x100                        ; HLIB_V_R: 3 bytes
V_IMG     EQU ST + 0x104                         ; the image's next byte
V_C       EQU ST + 0x106                         ; rows (C), and the next byte, bytes wide (B)
V_B       EQU ST + 0x107
V_S       EQU ST + 0x108                         ; the 3-byte image's shift
V_N       EQU ST + 0x109                         ; rows left to convert
V_PAD     EQU ST + 0x10A                         ; blank rows to add
V_I       EQU ST + 0x10B                        ; the record's index
V_INIT    EQU ST + 0x10C                        ; 0 until the first plot has built the nibble table
NIBOFF    EQU 0x400                             ; not-address: offset of the nibble table (256 x 4 bytes) in scratch.area
NIB       EQU ST + NIBOFF
NREC      EQU 62                                ; not-address: records in the figure table
KEYLEN    EQU 4 * NREC                          ; not-address: bytes of keys
HLIB_V_R  EQU V_R

        INCLUDE "lib/hlib_speed.asm"
        ORG 0x386E
        INCLUDE "lib/hlib_r.asm"

R_PLOT    EQU 114                                ; not-address: hlib_r_set deltas, set from the verifier's R check
R_CLEAR   EQU 119                                ; not-address
R_MSG     EQU 120                                ; not-address

; ---- local.figure.plot / local.object.erase: CALL plotter -> CALL e_a / e_b ------------------------------------
e_a:    call hk_plot
        jp SITE_PLOTTER_ENTRY
e_b:    call hk_plot
        jp SITE_LOCAL_COLLISION_PLOTTER

hk_plot:
        ld (V_IMG),hl
        ld (V_C),bc
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_SP
        ld hl,(SITE_LOCAL_FIGURE_POINTER)
        ld de,-SITE_FIGURE_TABLE
        add hl,de
        srl h
        rr l                                    ; L = 3 x the record's index (a record is 6 bytes)
        ld a,h
        or a
        jr nz,hp_out
        ld a,l
        cp 3 * NREC                             ; not-address: 3 x records
        jr nc,hp_out
        ld d,a
        ld e,171
        mul d,e                                 ; D = 2 x index
        ld a,(V_INIT)
        or a
        call z,hk_init
        ld a,d
        srl a
        ld (V_I),a
        add a,a
        add a,a
        ld l,a
        ld h,SITE_SCRATCH_AREA >> 8             ; HL = the record's key (4 x index)
        ld de,(SITE_LOCAL_FIGURE_POINTER)       ; DE = the record
        ld a,l
        or 3
        ld c,l
        ld l,a
        ld a,(hl)                               ; shown?
        ld l,c
        or a
        jr z,hp_new
        ld a,(de)
        xor (hl)
        ld b,a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        or b
        ld b,a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        or b
        dec de
        dec de
        dec hl
        dec hl
        jr z,hp_erase
hp_new:
neg_key:
        ld a,(de)                               ; a new image: the key stored, the sprite shown
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        ld (hl),a
        inc hl
        ld (hl),1
neg_skip:
        call hk_show
        jr hp_out
hp_erase:
        inc hl
        inc hl
        inc hl
        ld (hl),0                               ; the image taken away: the sprites hidden
        ld a,(V_I)
neg_hide:
        call hk_hide2
hp_out: ld a,R_PLOT
        call hlib_r_set
        pop af
neg_spd: nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af
neg_r:  HLIB_R_OUT
        ret

; show: sprite V_I = the image V_IMG (V_B bytes wide, V_C rows) at the record's place, in its colour
hk_show:
        xor a
        ld (V_S),a
        ld a,(V_B)
        cp 3
        call z,hk_shift
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(V_I)
        out (c),a                               ; pattern i, the first half
        ld a,(V_C)
        cp 17
        jr c,.f
        ld a,16
.f:     call hk_emit16
        ld a,(V_C)
        sub 16
        jr c,.one
        jr z,.one
        push af                                 ; rows past the 16th: the second half
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(V_I)
        or 0x80
        out (c),a
        pop af
        call hk_emit16
.one:   ld hl,(SITE_LOCAL_FIGURE_POINTER)
        ld e,(hl)                               ; y
        inc hl
        ld a,(hl)                               ; x
        inc hl
        inc hl
        ld d,(hl)                               ; the colour attribute
        and 0xF8
        ld c,a
        ld a,(V_S)
        add a,32
        add a,c
        ld c,a                                  ; X, low byte
        ld a,0
        adc a,0
        ld b,a                                  ; X, bit 8
        ld a,d
        and 0x40
        rrca
        rrca
        rrca
        ld h,a
        ld a,d
        and 7
        or h                                    ; palette offset: ink + 8 x BRIGHT
        swapnib
        or b
        ld b,a                                  ; attribute 2
        ld a,e
neg_y:  add a,32
        ld e,a                                  ; Y
        ld a,(V_I)
        nextreg 0x34,a
        ld a,c
        nextreg 0x35,a
        ld a,e
        nextreg 0x36,a
        ld a,b
        nextreg 0x37,a
        ld a,(V_I)
        or 0xC0
        nextreg 0x38,a
        nextreg 0x39,0x80
        ld a,(V_C)
        cp 17
        jr nc,.ext
        ld a,(V_I)
        jp hk_hide_ext
.ext:   ld a,(V_I)
        add a,64
        nextreg 0x34,a
        ld a,c
        nextreg 0x35,a
        ld a,e
        add a,16
        nextreg 0x36,a
        ld a,b
        nextreg 0x37,a
        ld a,(V_I)
        or 0xC0
        nextreg 0x38,a
        nextreg 0x39,0xC0                       ; 4 bit, the second half of the pattern
        ret

; hide sprites A and 64 + A (A kept)
hk_hide2:
        nextreg 0x34,a
        nextreg 0x38,0
hk_hide_ext:
        push af
        add a,64
        nextreg 0x34,a
        nextreg 0x38,0
        pop af
        ret

; the shift of an image 3 bytes wide: 8 when its first column is blank, 0 when its last is, else the first ink
; column rounded down to a pixel pair (the ink spans at most 15 pixels, so 16 hold it)
hk_shift:
        ld hl,(V_IMG)
        ld a,(V_C)
        ld b,a
        ld c,0
        ld d,0
.l:     ld a,(hl)
        or c
        ld c,a
        inc hl
        inc hl
        ld a,(hl)
        or d
        ld d,a
        inc hl
        djnz .l
        ld a,c
        or a
        jr nz,.n
        ld a,8
        jr .s
.n:     ld a,d
        or a
        jr nz,.b
        xor a
        jr .s
.b:     ld a,c
        ld b,0
.z:     add a,a
        jr c,.d
        inc b
        jr .z
.d:     ld a,b
        and 0xFE
.s:     ld (V_S),a
        ret

; A = rows (0-16) to convert from V_IMG, then blank rows up to 16: 8 bytes each into the open pattern
hk_emit16:
        ld c,a
        ld (V_N),a
        ld a,16
        sub c
        ld (V_PAD),a
        ld a,c
        or a
        jr z,.p
.r:     call hk_row
        ld hl,V_N
        dec (hl)
        jr nz,.r
.p:     ld a,(V_PAD)
        or a
        ret z
        ld b,8
        xor a
.z:     out (0x5B),a
        djnz .z
        ld hl,V_PAD
        dec (hl)
        jr .p

; one image row: 16 pixels, 8 pattern bytes
hk_row:
        ld hl,(V_IMG)
        ld a,(V_B)
        cp 2
        jr z,.b2
        jr nc,.b3
        ld a,(hl)
        inc hl
        ld (V_IMG),hl
        call hk_nib
        xor a
        jp hk_nib
.b2:    ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld (V_IMG),hl
        call hk_nib
        ld a,e
        jp hk_nib
.b3:    ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld (V_IMG),hl
        ld h,d
        ld l,a
        ld a,(V_S)
        or a
        jr z,.o
        ld d,a
.sh:    sla e
        adc hl,hl
        dec d
        jr nz,.sh
.o:     ld a,h
        ld e,l
        call hk_nib
        ld a,e
        jp hk_nib

; A = 8 pixels -> 4 pattern bytes (a 1 bit is the ink, index 1)
hk_nib:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,NIB >> 8
        ld h,a
        ld bc,0x045B                            ; not-address: B = 4 bytes, C = the sprite pattern port
neg_ink: otir
        ret

; every sprite hidden, every key forgotten
hk_hideall:
        ld hl,ST
        ld b,KEYLEN
        xor a
.f:     ld (hl),a
        inc hl
        djnz .f
.h:     call hk_hide2
        inc a
        cp NREC
        jr nz,.h
        ret

; the nibble table: pixel pair -> pattern byte, 4 per source byte (built at the first plot: no game RAM is written
; before the game starts)
hk_init:
        push de
        ld hl,NIB
        ld e,0
.v:     ld a,e
        ld c,4
.m:     rlca
        rlca
        ld d,a
        and 2
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,d
        and 1
        or b
        ld (hl),a
        inc hl
        ld a,d
        dec c
        jr nz,.m
        inc e
        jr nz,.v
        ld a,1
        ld (V_INIT),a
        pop de
        ret

; ---- screen.clear: LD HL,screen displaced ---------------------------------------------------------------------
e_clr:  push af
        push bc
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_SP
neg_clr: call hk_hideall
        ld a,R_CLEAR
        call hlib_r_set
        pop af
        nextreg 0x07,a
        pop hl
        pop bc
        pop af
        HLIB_R_OUT
        ld hl,HW_SCREEN
        ret

; ---- local.message.game_over: CALL printer -> CALL e_msg --------------------------------------------------------
e_msg:  push af
        push bc
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_SP
neg_msg: call hk_hideall
        ld a,R_MSG
        call hlib_r_set
        pop af
        nextreg 0x07,a
        pop hl
        pop bc
        pop af
        HLIB_R_OUT
        jp SITE_LOCAL_TEXT_PRINTER
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT               ; the 62 pattern slots zero
        xor a
        out (c),a
        ld d,NREC
.p:     ld b,0
.q:     out (0x5B),a
        djnz .q
        dec d
        jr nz,.p
        nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        ld hl,colours                           ; offset n, index 1 = Spectrum colour n (BRIGHT n >= 8)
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

        SAVEBIN "galaxians_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "galaxians_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

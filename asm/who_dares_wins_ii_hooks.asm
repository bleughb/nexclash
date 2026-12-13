; Who Dares Wins II (Alpha-Omega, 48K) - the moving figures as hardware sprites, with no colour clash.
; The game draws its figures in two ways: the OR plotter (plotter.entry: the soldiers, vehicles and other objects,
; ORed into the pixels, then the ink of the cells under them painted) and a 2 x 2 pixel XOR dot (the shots). It never
; reads the screen for its own logic (collisions use its map and its object table), so the hooks REPLACE both
; routines: the figure goes on sprites, the ULA keeps the scenery with its own colours. The erase (tile redraw) the
; game does before each redraw is left as it is. An object's sprites are 4 of its own: slot n (IX - slot.first) uses
; sprites 4n..4n+3 (2 columns x 2 rows of 16 x 16), the player's draw uses 72..75. The pattern of each is made from
; the game's own image on every draw (no cache, no RAM). Hooks live in alt ROM image 1, 28 MHz inside.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

NSLOT   EQU 18          ; not-address: object slots
PLAYER_BASE EQU 72      ; not-address: first sprite of the player's four
NSPR    EQU 76          ; not-address: sprites used
DRAW_RET EQU 0xC5F1     ; not-address: return address of the dot's draw call (the slot dispatcher)

        ORG 0x386E
; ---- plotter.entry (JP) ----------------------------------------------------------------------------------------
h_plot: push af
        push bc
        HLIB_SPEED_IN_SP
        ld hl,-10
        add hl,sp
        ld sp,hl
        push hl
        pop iy                  ; frame: 0 k, 1 palette<<4, 2-3 x, 4 y, 5 first sprite, 6-7 image, 8 rows, 9 width
        ld c,(iy+12)            ; the caller's C: the ink class
        ld b,(iy+15)            ; the caller's A: figure number, bit 7 = no ink
        ld a,c
        bit 7,b
        jr z,.ci
        ld a,3
.ci:    and 3
        swapnib
        ld (iy+1),a
        ld (iy+0),0
        ld a,b
        and 0x7F
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,SITE_FIGURE_TABLE
        add hl,bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld (iy+6),c
        ld (iy+7),b
        ld a,(hl)
        ld (iy+8),a
        inc hl
        ld a,(hl)
        ld (iy+9),a
        ld l,d
        ld h,0
        add hl,hl
        ld bc,32
        add hl,bc
        ld (iy+2),l
        ld (iy+3),h
        ld a,e
        add a,32
        ld (iy+4),a
        call slot_base
        ld (iy+5),a
.k:     ld a,(iy+0)
        ld b,a
        srl a
        ld d,a                  ; D = row chunk r
        ld a,b
        and 1
        add a,a
        ld c,a                  ; C = 2 * column chunk
        ld a,(iy+9)
        cp c
        jr c,.hid
        jr z,.hid               ; the image is no wider than that column
        ld a,d
        swapnib
        ld b,a                  ; B = 16 r
        ld a,(iy+8)
        cp b
        jr c,.hid
        jr z,.hid               ; no rows there
        sub b
        cp 16
        jr c,.rl
        ld a,16
.rl:    ld d,a                  ; D = rows in this chunk
        ld l,(iy+6)
        ld h,(iy+7)
        ld a,b
        or a
        jr z,.nor
        ld a,(iy+9)
        swapnib                 ; 16 * width
        add hl,a
.nor:   ld a,c
        add hl,a                ; + 2 column
        ld a,(iy+9)
        sub c
        ld c,1
        cp 2
        jr c,.av1
        ld c,3                  ; both bytes of the column are in the image
.av1:   ld e,(iy+9)             ; row stride
        ld a,(iy+5)
        add a,(iy+0)
        call upload
        ld a,(iy+0)
        ld b,a
        and 1
        swapnib
        ld l,(iy+2)
        ld h,(iy+3)
        add hl,a                ; x + 16 column
        ld a,b
        and 2
        add a,a
        add a,a
        add a,a
        add a,(iy+4)
        ld e,a                  ; y + 16 row
        ld c,(iy+1)
        ld a,(iy+5)
        add a,b
        call setspr
        jr .next
.hid:   ld a,(iy+5)
        add a,(iy+0)
        call hide
.next:  inc (iy+0)
        ld a,(iy+0)
        cp 4
        jp nz,.k
        ld hl,10
        add hl,sp
        ld sp,hl
        HLIB_SPEED_OUT_SP
neg_ps: pop bc
        pop af
        ret

; ---- local.plot.dot (JP): the 2 x 2 XOR dot. The dispatcher's return address says draw; any other, erase ------------
h_dot:  push af
        push bc
        HLIB_SPEED_IN_SP
        ld hl,6
        add hl,sp
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = the return address
        ld a,ixh
        cp 0xC0
        jr nz,dt_end
        ld a,ixl
        sub SITE_LOCAL_SLOT_FIRST & 255
        cp NSLOT
        jr nc,dt_end
        add a,a
        add a,a
        ld h,a                  ; H = the slot's first sprite
        ld a,b
        cp DRAW_RET >> 8
        jr nz,dt_off
        ld a,c
        cp DRAW_RET & 255
        jr nz,dt_off
        push hl                 ; the first sprite, in H
        ld a,h
        ld b,3
neg_dh: inc a
.o:     call hide
        inc a
        djnz .o                 ; the slot's other three sprites off
        pop hl
        ld a,h
        push af
        call dotpat
        ld l,d
        ld h,0
        add hl,hl
        ld bc,32
        add hl,bc               ; x = 2 D + 32
        ld a,e
        and 0xFE
        add a,32
        ld e,a                  ; y = (E & 0xFE) + 32
        ld c,0                  ; palette 0
        pop af
        call setspr
        jr dt_end
dt_off: ld a,h
        call hide
dt_end: HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

; ---- local.erase.only (JP): the object is removed, the erase follows ------------------------------------------
h_erase: push af
        push bc
        HLIB_SPEED_IN_SP
        call hideslot
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp SITE_LOCAL_ERASE_ENTRY

; ---- local.slot.dead: LD (IX+0),255 displaced -------------------------------------------------------------------
h_dead: push af
        push bc
        HLIB_SPEED_IN_SP
        call hideslot
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld (ix+0),255
        jp SITE_LOCAL_SLOT_DEAD + 4

; ---- the hide-all hooks: each runs its displaced instruction ----------------------------------------------------
h_clr:  call hall
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR + 3
h_scr:  call hall
neg_dsp: ld hl,(SITE_LOCAL_MAP_POS)
        jp SITE_LOCAL_MAP_SCROLL + 3
h_rst:  call hall
        ld ix,SITE_LOCAL_SLOT_FIRST
        jp SITE_LOCAL_SLOTS_RESET + 4
h_msg:  call hall
        ld hl,HW_SCREEN
        jp SITE_LOCAL_MESSAGE_ENTRY + 3

hall:   push af
        push bc
        HLIB_SPEED_IN_SP
        xor a
        ld b,NSPR
neg_hall: call hide
        inc a
        djnz neg_hall
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

; the slot's four sprites off (IX = the object); A, B lost
hideslot:
        ld a,ixh
        cp 0xC0
        ret nz
        ld a,ixl
        sub SITE_LOCAL_SLOT_FIRST & 255
        cp NSLOT
        ret nc
        add a,a
        add a,a
        ld b,4
.h:     call hide
        inc a
        djnz .h
        ret

; A = the first sprite of the group of the object in IX: the slot's, or the player's
slot_base:
        ld a,ixh
        cp 0xC0
        jr nz,.pl
        ld a,ixl
        sub SITE_LOCAL_SLOT_FIRST & 255
        cp NSLOT
        jr nc,.pl
        add a,a
        add a,a
        ret
.pl:    ld a,PLAYER_BASE
        ret

; A = sprite: off. Keeps A
hide:   nextreg 0x34,a
        push af
        xor a
        nextreg 0x38,a
        pop af
        ret

; A = sprite, HL = x + 32 (9 bit), E = y + 32, C = palette offset << 4: on, pattern = the sprite's own. Keeps nothing
setspr: nextreg 0x34,a
        ld b,a
        ld a,l
        nextreg 0x35,a
        ld a,e
        nextreg 0x36,a
        ld a,h
        and 1
        or c
        nextreg 0x37,a
        ld a,b
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret

; A = sprite: select its pattern (a 4-bit pattern, 128 bytes: slot p/2, half p&1). Keeps DE, HL
patsel: ld b,a
        and 1
        rrca
        ld c,a
        ld a,b
        srl a
        or c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; A = sprite: its pattern = the 2 x 2 dot at the top left. Keeps DE
dotpat: call patsel
        ld b,2
.r:     ld a,0x11
        out (0x5B),a
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        djnz .r
        ld b,112
        xor a
.z:     out (0x5B),a
        djnz .z
        ret

; A = sprite, HL = source of the chunk's first row, D = rows in it (0-16), E = row stride, C bit 0 / 1 = byte 0 / 1 of
; the column is in the image. The pattern gets the chunk's pixels, 4 bits a pixel (1 = the sprite's colour).
upload: push de
        push hl
        push bc
        call patsel
        pop bc
        pop hl
        pop de
        ld b,16
.row:   ld a,d
        or a
        jr z,.blank
        dec d
        push hl
        ld a,0
        bit 0,c
        jr z,.n0
        ld a,(hl)
.n0:    call px8
        ld a,0
        bit 1,c
        jr z,.n1
        inc hl
        ld a,(hl)
.n1:    call px8
        pop hl
        ld a,l
        add a,e
        ld l,a
        jr nc,.nx
        inc h
.nx:    djnz .row
        ret
.blank: xor a
        call px8
        xor a
        call px8
        djnz .row
        ret

; A = 8 image pixels -> 4 pattern bytes. Keeps everything but A
px8:    push bc
        push de
        ld c,a
        and 0xF0
        rrca
        rrca
        rrca
        add a,PIXTAB & 255
        ld e,a
        ld d,PIXTAB >> 8
neg_px: ld a,(de)
        out (0x5B),a
        inc e
        ld a,(de)
        out (0x5B),a
        ld a,c
        and 15
        add a,a
        add a,PIXTAB & 255
        ld e,a
        ld a,(de)
        out (0x5B),a
        inc e
        ld a,(de)
        out (0x5B),a
        pop de
        pop bc
        ret

        ALIGN 32
PIXTAB: db 0x00,0x00, 0x00,0x01, 0x00,0x10, 0x00,0x11, 0x01,0x00, 0x01,0x01, 0x01,0x10, 0x01,0x11
        db 0x10,0x00, 0x10,0x01, 0x10,0x10, 0x10,0x11, 0x11,0x00, 0x11,0x01, 0x11,0x10, 0x11,0x11
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT           ; the 64 pattern slots (all 128 4-bit patterns) zero
        xor a
        out (c),a
        ld d,64
.p:     ld b,0
.q:     out (0x5B),a
        djnz .q
        dec d
        jr nz,.p
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n (0-3), index 1 = its colour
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
        cp 4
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
        db 0xFF,0x1F,0xE0,0xFF  ; white, cyan, red, white (bright)
setup_end:

        SAVEBIN "wdw_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "wdw_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

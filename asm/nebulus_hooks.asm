; Nebulus (Hewson, 48K) - the moving figures as hardware sprites over the game's own screen (overlay).
; Every frame the game redraws the whole tower (local.tower.redraw), then plots the objects (plotter.entry, IX = slot)
; and Pogo (local.pogo.entry) straight to the screen with a masked plot (AND mask / OR ink) that walks the image with
; SP. Nothing the game does changes: the ULA keeps its own figure pixels. Two hooks sit on the instruction pair
; LD (sp.save),SP / DI just before each stack plot (HL = image words, DE = screen address) and put a sprite exactly
; over the figure's ink, from the same image words; the tower redraw hides them all (the frame is rebuilt after
; HALT, lesson.incremental-draw-engines). Sprites in the game's draw order (NR 0x15 = 1: the higher number on top): the
; slot of depth class c 4*(3-c), the last slot 16, Pogo 20-23 (drawn last, in front); each figure up to 2 x 2 chunks of 16 x 16, 4-bit patterns made on every plot. Hooks live in alt ROM image 1,
; 28 MHz inside, interrupts off (as the game's own DI).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

NSLOT   EQU 5           ; not-address: object slots
CLASS   EQU 36          ; not-address: IX+36, the slot's depth class (0x9013 draws 3 first)
LAST_GROUP EQU 16       ; not-address: the last slot's first sprite (drawn by 0x902B after the classes)
POGO_GROUP EQU 20       ; not-address: Pogo's first sprite (drawn last)
NSPR    EQU 24          ; not-address: sprites used (Pogo 4 + 5 slots x 4)
POGO_ROWS EQU 20        ; not-address: Pogo's rows (10 row pairs, LD B,10)
FRAME   EQU 11          ; not-address: the hooks' frame on the stack

; frame (IY): 0 chunk k, 1 palette<<4, 2-3 x+32, 4 y+32, 5 first sprite, 6-7 first ink byte, 8 rows, 9 ink width,
; 10 row stride (Pogo's ink is in screen bytes 1-2 in both forms: x + 8); above it: +11 speed, +13 IY, +15 HL, +17 DE, +19 C, +20 B, +22 R at entry, +23 F, +24 A (the caller's)
R_DELTA EQU 0x7A        ; not-address: -6 mod 128. The game reads R (LD A,R at 0xA4AF, random numbers): every hook
                        ; leaves R as its original would. Read R = R(site) + 7 for the plots (JP, 3 M1s, PUSH AF,
                        ; LD A,R), + 4 for the tower (JP, PUSH AF, LD A,R); the original ends at R(site) + 3 (objects, Pogo: LD (nn),SP 2, DI 1) or + 2
                        ; (tower: LD A,n / LD (nn),A) and the M1s after LD R,A are 2 / 4 (POP AF, [2 displaced], JP)

; R back as the original leaves it: A = the R read at entry (stack), keeps BC. Then 2 M1s of LD R,A.
        MACRO R_SET
        pop af
        push bc
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        add a,R_DELTA
        and 0x7F
        or c
        pop bc
        ld r,a
        ENDM

        ORG 0x386E
; ---- local.object.stack_plot (JP, 5 bytes) -------------------------------------------------------------------------
h_obj:  ld (SITE_LOCAL_SP_SAVE),sp
        di
        push af
        ld a,r
        push af                 ; R at entry
        push bc
        push de
        push hl
        push iy
        HLIB_SPEED_IN_SP
        ld iy,-FRAME
        add iy,sp
        ld sp,iy
        ld a,ixh
        cp SITE_LOCAL_SLOT_FIRST >> 8
        jr nz,ob_end
        ld a,ixl
        sub SITE_LOCAL_SLOT_FIRST & 255
        cp NSLOT
        jr nc,ob_end
        cp NSLOT-1
        ld a,LAST_GROUP
        jr z,.g
        ld a,(ix+CLASS)
        cp 4
        jr nc,ob_end            ; no class 0-3: the game never draws it (0x9013)
        ld b,a
        ld a,3
        sub b
        add a,a
        add a,a                 ; 4 * (3 - class)
.g:     ld (iy+5),a
        add a,a
        add a,a
        ld (iy+1),a             ; palette offset = group / 4 (<< 4): each figure its own colour
        ld a,(iy+19)            ; C: width in bytes
        ld (iy+9),a
        add a,a
        ld (iy+10),a            ; a word (mask, ink) a byte
        ld a,(iy+20)            ; B: row pairs
        add a,a
        ld (iy+8),a
        ld l,(iy+15)
        ld h,(iy+16)
        inc hl                  ; the ink byte of the first word
        ld (iy+6),l
        ld (iy+7),h
        ld e,(iy+17)
        ld d,(iy+18)
        xor a
        call place
        call paint
        call figure
ob_end: ld iy,FRAME
        add iy,sp
        ld sp,iy
        HLIB_SPEED_OUT_SP
neg_ob: pop iy
        pop hl
        pop de
        pop bc
        R_SET
        pop af
        jp SITE_LOCAL_OBJECT_STACK_PLOT + 5

; ---- local.pogo.stack_plot (JP, 5 bytes) ---------------------------------------------------------------------------
h_pogo: ld (SITE_LOCAL_SP_SAVE),sp
        di
        push af
        ld a,r
        push af                 ; R at entry
        push bc
        push de
        push hl
        push iy
        HLIB_SPEED_IN_SP
        ld iy,-FRAME
        add iy,sp
        ld sp,iy
neg_pd: ld (iy+5),POGO_GROUP    ; Pogo: sprites 20-23
        ld (iy+1),POGO_GROUP*4  ; palette offset = group / 4 (<< 4)
        ld (iy+8),POGO_ROWS
        ld (iy+9),2
        ld l,(iy+15)
        ld h,(iy+16)
        ld e,(iy+17)
        ld d,(iy+18)
        bit 2,(iy+19)
        jr nz,.sh
        inc hl                  ; plain form: words (mask, ink), 2 a row, from byte 1 (INC L first)
        ld (iy+10),4
        ld a,8
        jr pg_go
.sh:    inc hl                  ; shifted form: 3 words a row, ink = low byte of the 2nd and 3rd, one byte to the right
        inc hl
        ld (iy+10),6
neg_pg: ld a,8
pg_go:  ld (iy+6),l
        ld (iy+7),h
        call place
        call paint
        call figure
        ld iy,FRAME
        add iy,sp
        ld sp,iy
        HLIB_SPEED_OUT_SP
        pop iy
        pop hl
        pop de
        pop bc
        R_SET
        pop af
        jp SITE_LOCAL_POGO_STACK_PLOT + 5

; ---- local.tower.redraw (JP, 5 bytes): every figure sprite off, then the displaced LD A,20 / LD (nn),A ------------
h_tower: push af
        ld a,r
        push af                 ; R at entry
        push bc
        HLIB_SPEED_IN_SP
        xor a
        ld b,NSPR
neg_hall: call hide
        inc a
        djnz neg_hall
        HLIB_SPEED_OUT_SP
        pop bc
        R_SET
        pop af
        ld a,20
        ld (SITE_LOCAL_TOWER_REDRAW - 1),a   ; the displaced LD (nn),A: its operand is the byte before the site
        jp SITE_LOCAL_TOWER_REDRAW + 5

; ---- local.wait.sprites_off (CALL, 3 bytes): the wait-for-frames-or-key routine shows a screen without a tower redraw
; (messages, tower done, bonus): every figure sprite off, then on at the CALL's own target with its return address kept.
; R: read at R(site) + 4 (CALL, PUSH AF, LD A,R); the original reaches the target at R(site) + 1; 3 M1s after LD R,A.
sprites_off:
        push af
        ld a,r
        push af                 ; R at entry
        push bc
        HLIB_SPEED_IN_SP
        xor a
        ld b,NSPR
neg_wo: call hide
        inc a
        djnz neg_wo
        HLIB_SPEED_OUT_SP
        pop bc
        R_SET
        pop af
        nop                     ; the third M1 the R delta counts
        jp SITE_LOCAL_WAIT_KEYS

; D,E = screen address, A = x offset (pixels): frame x (+32) and y (+32)
place:  ld c,a
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,c
        add a,32
        add hl,a
        ld (iy+2),l
        ld (iy+3),h
        ld a,e
        rrca
        rrca
        and 0x38
        ld c,a
        ld a,d
        and 7
        or c
        ld c,a
        ld a,d
        rlca
        rlca
        rlca
        and 0xC0
        or c
        add a,32
        ld (iy+4),a
        ret

; the figure's colour = what the original shows it in now: the colour of the cell it is in (figures write no attribute).
; The first of the box's corner cells (top-left, top-right, bottom-left, bottom-right) with an ink other than black, else
; the top-left's; written to palette entry offset * 16 + 1 (the sprite palette is selected for writes at setup).
paint:  ld a,(iy+4)
        sub 32
        ld d,a                  ; top y
        add a,(iy+8)
        dec a
        cp 192
        jr c,.p1
        ld a,191
.p1:    ld e,a                  ; bottom y
        ld l,(iy+2)
        ld h,(iy+3)
        ld bc,-32
        add hl,bc
        ld a,h
        or a
        ld a,31
        jr nz,.p2
        ld a,l
        rrca
        rrca
        rrca
        and 31
.p2:    ld c,a                  ; left column
        add a,(iy+9)
        dec a
        cp 32
        jr c,.p3
        ld a,31
.p3:    ld b,a                  ; right column
        ld a,d
        call cell
        ld (iy+0),a             ; top-left: the fallback (slot 0 is free until figure)
        ld l,a
        and 7
        jr nz,.got
        push bc
        ld c,b
        ld a,d
        call cell
        pop bc
        ld l,a
        and 7
        jr nz,.got
        ld a,e
        call cell
        ld l,a
        and 7
        jr nz,.got
        ld c,b
        ld a,e
        call cell
        ld l,a
        and 7
        jr nz,.got
        ld l,(iy+0)
.got:   ld a,l
        and 0x40
        rrca
        rrca
        rrca                    ; bright -> bit 3
        ld h,a
        ld a,l
        and 7
        or h
        ld hl,COLTAB
        add hl,a
        ld a,(iy+1)
        inc a
        nextreg 0x40,a
        ld a,(hl)
neg_cl: nextreg 0x41,a
        ret

; A = y (0-191), C = column -> A = the attribute of that cell. Keeps BC, DE
cell:   and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld a,h
        add a,HW_ATTR >> 8
        ld h,a
        ld a,(hl)
        ret

; the figure in the frame -> its four chunk sprites (shown or hidden)
figure: ld (iy+0),0
.k:     ld a,(iy+0)
        ld b,a
        srl a
        ld d,a                  ; D = row chunk
        ld a,b
        and 1
        add a,a
        ld c,a                  ; C = first ink byte of the chunk's column
        ld a,(iy+9)
        cp c
        jr c,.hid
        jr z,.hid               ; the figure is no wider than that
        ld a,d
        swapnib
        ld b,a                  ; B = 16 * row chunk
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
        ld a,(iy+10)
        swapnib
        add hl,a                ; + 16 rows
.nor:   ld a,c
        add a,a
        add hl,a                ; + a word per byte
        ld a,(iy+9)
        sub c
        ld c,1
        cp 2
        jr c,.av1
        ld c,3                  ; both bytes of the column are in the figure
.av1:   ld e,(iy+10)
        ld a,(iy+5)
        add a,(iy+0)
        call upload
        ld a,(iy+0)
        ld b,a
        and 1
        swapnib
        ld l,(iy+2)
        ld h,(iy+3)
        add hl,a                ; x + 16 column chunk
        ld a,b
        and 2
        add a,a
        add a,a
        add a,a
        add a,(iy+4)
        ld e,a                  ; y + 16 row chunk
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

; A = sprite, HL = the chunk's first ink byte, D = rows in it (0-16), E = row stride, C bit 0 / 1 = byte 0 / 1 of the
; column is in the figure (byte 1's ink is the next word's, HL + 2). 4 bits a pixel, 1 = the sprite's colour.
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
COLTAB: db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; the Spectrum colours (ink, bright) in the Next's RRRGGGBB
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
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
        ld hl,colours           ; offset n (0-1), index 1 = its colour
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
        cp 2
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
        db 0x1F,0x1F            ; Pogo, objects: bright cyan, the colour the original shows them in most (B2 probe
                                ; tools/probes/nebulus_colours.py over the whole recording: they take the tower cell's colour)
setup_end:

        SAVEBIN "nebulus_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "nebulus_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

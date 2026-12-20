; Nebulus (Hewson, 48K) - the moving figures as hardware sprites over the game's own screen (overlay).
; Every frame the game redraws the whole tower (local.tower.redraw), then plots the objects (plotter.entry, IX = slot)
; and Pogo (local.pogo.entry) straight to the screen with a masked plot (AND mask / OR ink) that walks the image with
; SP. Nothing the game does changes: the ULA keeps its own figure pixels. Two hooks sit on the instruction pair
; LD (sp.save),SP / DI just before each stack plot (HL = image words, DE = screen address) and put a sprite exactly
; over the figure, from the same image words: solid inside the game's own mask (ink pixels in the cell's ink, the mask
; pixels without ink in the cell's paper: the paper-colour surround the original clears round each figure, the outline,
; ON by default), transparent outside the mask; the tower redraw hides them all (the frame is rebuilt after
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
FRAME   EQU 13          ; not-address: the hooks' frame on the stack

; frame (IY): 0 chunk k, 1 palette<<4, 2-3 x+32, 4 y+32, 5 first sprite, 6-7 the image's first row, 8 rows, 9 width in
; screen bytes, 10 row stride, 11-12 the byte table (UNI / SHF: per screen byte its mask and ink offsets in a row; Pogo's
; plain form covers screen bytes 1-2 (x + 8), its shifted form bytes 0-3: the mask reaches bytes 0 and 3, the ink 1-2);
; above it: +13 speed, +15 IY, +17 HL, +19 DE, +21 C, +22 B, +24 R at entry, +25 F, +26 A (the caller's)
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
        ld a,(iy+21)            ; C: width in bytes
        ld (iy+9),a
        add a,a
        ld (iy+10),a            ; a word (mask, ink) a byte
        ld a,(iy+22)            ; B: row pairs
        add a,a
        ld (iy+8),a
        ld l,(iy+17)
        ld h,(iy+18)
        ld (iy+6),l
        ld (iy+7),h
        ld (iy+11),UNI & 255
        ld (iy+12),UNI >> 8
        ld e,(iy+19)
        ld d,(iy+20)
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
        ld l,(iy+17)
        ld h,(iy+18)
        ld (iy+6),l
        ld (iy+7),h
        ld e,(iy+19)
        ld d,(iy+20)
        bit 2,(iy+21)
        jr nz,.sh
        ld (iy+9),2             ; plain form: words (mask, ink), 2 a row, screen bytes 1-2 (INC L first)
        ld (iy+10),4
        ld (iy+11),UNI & 255
        ld (iy+12),UNI >> 8
        ld a,8
        jr pg_go
.sh:    ld (iy+9),4             ; shifted form: 3 words a row over screen bytes 0-3 (0xB6BC): masks lo1 hi1 hi2 hi3,
        ld (iy+10),6            ; ink lo2 lo3 in bytes 1-2
        ld (iy+11),SHF & 255
        ld (iy+12),SHF >> 8
neg_pg: ld a,0
pg_go:  call place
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

; the figure's colours = what the original shows it in now: the colours of the cell it is in (figures write no attribute).
; The first of the box's corner cells (top-left, top-right, bottom-left, bottom-right) with an ink other than black, else
; the top-left's; its ink to palette entry offset * 16 + 1, its paper (the mask surround) to + 2 (the sprite palette is
; selected for writes at setup).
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
        ld a,(iy+1)
        inc a
        nextreg 0x40,a
        ld a,l
        and 7
        or h
        call colour
neg_cl: nextreg 0x41,a
        ld a,(iy+1)
        add a,2
        nextreg 0x40,a
        ld a,l
        rrca
        rrca
        rrca
        and 7
        or h
        call colour
neg_pp: nextreg 0x41,a
        ret

; A = Spectrum colour 0-15 -> A = its Next colour. Keeps everything else
colour: push hl
        ld hl,COLTAB
        add hl,a
        ld a,(hl)
        pop hl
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
        ld c,a                  ; C = the chunk column's first screen byte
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
.nor:   ld e,(iy+10)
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

; A = sprite, HL = the chunk's first image row, D = rows in it (0-16), E = row stride, C = the column's first screen
; byte (0 or 2). 4 bits a pixel: 1 = ink (the cell's ink), 2 = mask without ink (the cell's paper), 0 = transparent.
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
        push de
        ld a,c
        call getb
        call px8
        ld a,c
        inc a
        call getb
        call px8
        pop de
        ld a,l
        add a,e
        ld l,a
        jr nc,.nx
        inc h
.nx:    djnz .row
        ret
.blank: push de
        ld de,0
        call px8
        call px8
        pop de
        djnz .row
        ret

; A = screen byte j of the figure (0-3), HL = the image row -> D = its 8 ink pixels, E = its 8 paper pixels (inside the
; mask, no ink). A byte outside the figure: both 0. Keeps BC, HL
getb:   cp (iy+9)
        jr nc,gb_none
        push bc
        push hl
        ld e,(iy+11)
        ld d,(iy+12)
        add de,a
        ld a,(de)               ; the mask's offset in the row
        add hl,a
        ld c,(hl)
        pop hl
        push hl
        inc de
        inc de
        inc de
        inc de
        ld a,(de)               ; the ink's offset (0xFF: none in this byte)
        ld d,0
        inc a
        jr z,.ni
        dec a
        add hl,a
        ld d,(hl)
.ni:
neg_ol: ld a,c
        or d
        cpl
        ld e,a                  ; paper = mask clear and no ink
        pop hl
        pop bc
        ret
gb_none: ld de,0
        ret

; D = 8 ink pixels, E = 8 paper pixels -> 4 pattern bytes, 2 pixels each: (paper, ink) bits of the left pixel in bits
; 5-4, of the right in 1-0 (ink 1, paper 2). Keeps everything but A
px8:    ld a,d
        or e
        jr z,px_0               ; no pixel: 4 transparent bytes (most bytes of a narrow figure's second column)
        push bc
        push de
        ld b,4
px_l:   xor a
        sla e
        rla
        sla d
        rla
        rla
        rla
        sla e
        rla
        sla d
        rla
neg_px: out (0x5B),a
        djnz px_l
        pop de
        pop bc
        ret
px_0:   out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

UNI:    db 0,2,4,6, 1,3,5,7                     ; words (mask, ink) a screen byte: mask offsets, ink offsets
SHF:    db 0,1,3,5, 0xFF,2,4,0xFF               ; Pogo shifted (0xB6BC): byte 0 mask only, 1-2 mask + ink, 3 mask only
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
        db 0x1F,0x1F            ; Pogo, objects: bright cyan at start, the colour the original shows them in most (a B2
                                ; probe over the whole recording, not kept: the paint routine sets each plot from its cell)
setup_end:

        SAVEBIN "nebulus_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "nebulus_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

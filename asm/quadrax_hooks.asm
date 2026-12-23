; Quadrax (Ultrasoft, 1994, 48K) - the two explorers as hardware sprites (games/quadrax.md). Every game address is a SITE_*
; name (docs/sites/quadrax.json), hardware values are HW_*.
; Once a pass the game builds both explorers' pictures, waits (EI / HALT / DI), rubs the old pictures out and ORs the new
; ones in. The eight stores of that rubbing out and drawing are compares in the build: same time, nothing written. The
; hook takes the instruction between the two and puts both explorers in place from the game's own records: interrupts are
; off, the frame interrupt is under 10,000 T back and the beam has not reached the picture.
; - an explorer the game blanks (it blinks when it is chosen) is hidden for the same passes;
; - the level's end and the way back to the menu: the pictures go onto the screen as the original left them, sprites off;
; - a new level: sprites off before the screen is cleared.
; The hooks live in alt ROM image 1 with no RAM of their own (stateless), 28 MHz inside, and give back every register, the
; flags and R. The game's interrupt vector is read at ROM 0x3AFF / 0x3B00: both must stay 0xFF.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

PICPAGE EQU 25          ; not-address: Next pages 25-27 hold the pictures
PICSIZE EQU 144         ; not-address: a picture: 16 rows of 8 bytes, then 2 rows
INPAGE  EQU 56          ; not-address: pictures a page
PICWIN  EQU 0xA000      ; not-address: memory slot 5, the pictures' window
GAMEP5  EQU 5           ; not-address: the game's own page in slot 5
DX      EQU 28          ; not-address: sprite border 32, less the 4 clear columns left of the picture
DY      EQU 31          ; not-address: sprite border 32, less the outline's row
PAL1    EQU 0x00        ; explorer 1: palette offset 0
PAL2    EQU 0x10        ; not-address: explorer 2: palette offset 1
R_X     EQU 0
R_Y     EQU 1
R_FRAME EQU 2           ; bit 7: the direction the pictures have in the file

        ORG 0x386E
; R as the original leaves it: A = the R read at the hook's start, off the stack; delta mod 128. Keeps BC
        MACRO R_BACK delta
        pop af
        push bc
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        add a,delta
        and 0x7F
        or c
        pop bc
        ld r,a
        ENDM

; ---- local.figures.show (JP, over LD IX,nn). R is read 4 M1s after the site (JP, PUSH AF, LD A,R), 4 follow LD R,A (POP AF,
; LD IX, JP), the original is 2 on ----------------------------------------------------------------------------------
e_fig:
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(SITE_LOCAL_BLANK_TWO)
        ld de,(SITE_LOCAL_SET_TWO)
        ld hl,SITE_LOCAL_EXPLORER_TWO
        ld bc,PAL2*256+0        ; hardware sprites 0 and 1, pattern slot 0: behind
        call show
        ld a,(SITE_LOCAL_BLANK_ONE)
        ld de,(SITE_LOCAL_SET_ONE)
neg_e1: ld hl,SITE_LOCAL_EXPLORER_ONE
        ld bc,PAL1*256+2        ; hardware sprites 2 and 3, pattern slot 2: in front
        call show
        nextreg 0x55,GAMEP5
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
neg_r:  R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld ix,SITE_LOCAL_DRAWN
        jp SITE_LOCAL_FIGURES_SHOW + 4

; one explorer. A = the game's own patch byte (0, or the one that blanks the picture), DE = address of the picture set in
; use, HL = record, B = palette offset << 4, C = first hardware sprite and pattern slot. Loses A, F, B, C, D, E, H, L
show:   or a
neg_bl: jr nz,off2
        push bc
        push hl
        ld hl,sets
.s:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,found
.n:     inc hl
        inc hl
        ld a,l
        cp low sets_end
        jr nz,.s
        pop hl                  ; a set the build does not know: no sprite
        pop bc
off2:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
        ret
found:  inc hl
        ld c,(hl)               ; C = the set's first picture
        pop hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)               ; B = frame and direction
        push de
        ld a,b
        and 0x7F
        add a,c
        ld c,PICPAGE
.p:     cp INPAGE
        jr c,.q
        sub INPAGE
        inc c
        jr .p
.q:     ld e,a
        ld d,PICSIZE
        mul d,e
        ld hl,PICWIN
        add hl,de               ; HL = the picture
        ld a,c
        nextreg 0x55,a
        pop de
        ld a,b
        cpl
        and 0x80
        rrca
        rrca
        rrca
        rrca                    ; bit 3: mirrored left to right
        pop bc
        or b
        ld b,a                  ; B = attribute 2
        ld a,e
        add a,DX
        ld e,a
        jr nc,.x
        inc b
.x:     ld a,d
        add a,DY
        ld d,a
        push bc
        ld a,c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,PICSIZE*256+0x5B  ; not-address: the sprite pattern port, 144 bytes
        otir
        pop bc
        ld h,0x80               ; not-address: 4-bit, first half of the slot
        ld l,c                  ; L = pattern slot
        call .part
        ld a,d
        add a,16
        ld d,a
        inc c
        ld h,0xC0               ; not-address: 4-bit, second half of the slot
.part:  ld a,c
        nextreg 0x34,a
        ld a,e
        nextreg 0x35,a
        ld a,d
        nextreg 0x36,a
        ld a,b
        nextreg 0x37,a
        ld a,l
        or 0xC0
        nextreg 0x38,a
        ld a,h
        nextreg 0x39,a
        ret

; address of each picture set (its direction byte), number of its first picture
sets:   dw SITE_LOCAL_SET_WALK
        db 0
        dw SITE_LOCAL_SET_PUSH
        db 8
        dw SITE_LOCAL_SET_LEVER
        db 16
        dw SITE_LOCAL_SET_CLIMB
        db 33
        dw SITE_LOCAL_SET_DOOR
        db 49
        dw SITE_LOCAL_SET_SPIKE
        db 63
        dw SITE_LOCAL_SET_LIFT
        db 71
        dw SITE_LOCAL_SET_LOWER
        db 85
        dw SITE_LOCAL_SET_TELEPORT
        db 98
sets_end:

; ---- local.level.clear (JP, 3 bytes): the screen is cleared for a level: sprites off, the displaced instruction ----
; R is read 4 M1s after the site (JP, PUSH AF, LD A,R), 3 follow LD R,A (POP AF, LD HL, JP), the original is 1 on
e_new:  push af
        ld a,r
        push af
        push bc
        HLIB_SPEED_IN_SP
neg_nw: ld c,0
        call off2
        ld c,2
        call off2
        HLIB_SPEED_OUT_SP
        pop bc
        R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld hl,HW_SCREEN
        jp SITE_LOCAL_LEVEL_CLEAR + 3

; ---- local.level.done (JP: POP AF / XOR A / RET) and local.quit (JP: POP AF / POP AF / LD A,4 / RET) ----------------
e_done: call leave
        pop af
        xor a
        ret
e_quit: call leave
        pop af
        pop af
        ld a,4
        ret

; both explorers' pictures onto the screen where the game last drew them (it keeps address and picture), sprites off.
; R: read 5 M1s after the site (JP, CALL, PUSH AF, LD A,R), 2 follow LD R,A before the caller's next, one of them for
; the JP and CALL: the original has none of the seven
leave:  push af
        ld a,r
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
neg_lv: ld de,SITE_LOCAL_DRAWN
        call paint
        call paint              ; the second record follows the first
        ld c,0
        call off2
        ld c,2
        call off2
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        R_BACK 0x79             ; not-address: -7 mod 128
        pop af
        ret

; DE = screen address (2 bytes), then 16 rows of 2 bytes: ORed in. DE = the byte after them
paint:  ld a,(de)
        ld l,a
        inc de
        ld a,(de)
        ld h,a
        inc de
        ld b,16
.r:     ld a,(de)
        or (hl)
        ld (hl),a
        inc de
        inc l
        ld a,(de)
        or (hl)
        ld (hl),a
        inc de
        dec l
        pixeldn
        djnz .r
        ret
rom_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld bc,0x005B            ; not-address: the sprite pattern port, 256 bytes a turn
        ld d,4                  ; pattern slots 0-3 empty
.z:     out (c),a
        djnz .z
        dec d
        jr nz,.z
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 32
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; 2 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 the outline's, 3-15 the Spectrum's for painting
        MACRO TYPE body
        db 0,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        TYPE 0xB6               ; explorer 1: dark white
        TYPE 0x1F               ; explorer 2: bright cyan
setup_end:

        SAVEBIN "qdx_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "qdx_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

; Zombie Calavera Prologue (Ubhres Productions, 2010, 48K) - the moving figures as hardware sprites.
; Every figure is a sprite of the game's own sprite library: one entry moves it (local.sprite.move), one draws every
; changed cell (local.redraw). The build blanks the figures' graphics in the game's memory, so the library does all its
; own work in its own time and stores scenery only. After each redraw in play a hook reads each library sprite's own record
; (row, column, pixel offsets, first cell's graphic pointer) and puts four hardware sprites (18 x 18: the 16 x 16 figure
; and its 1-pixel outline) exactly where the library drew it; a small shot takes one. The explosion keeps its graphics
; and stays the library's: its sprites go off. The game has no frame sync (DI throughout): before a figure's sprites
; change the hook lets the beam pass their lines (bounded), so no figure is torn. Hooks live in alt ROM image 1 with no
; RAM of their own, 28 MHz inside, and give back every register, the flags and R.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROWS_ON EQU 20          ; not-address: rows of the library's play window; a figure is parked at rows 20-253
COLS_ON EQU 32          ; not-address: columns of the screen
OFFS    EQU 31          ; not-address: sprite border 32, less the outline's one pixel
SHOT    EQU 16          ; not-address: the shot's frame number (one hardware sprite)
NONE    EQU 0xFF        ; not-address: no sprite for that graphic (the explosion)
NSPR    EQU 20          ; not-address: hardware sprites used
; a library sprite's record
S_ROW   EQU 0
S_COL   EQU 1
S_X     EQU 4
S_Y     EQU 5
S_CELL  EQU 6           ; high byte first
C_GFX   EQU 7           ; in the cell: its graphic pointer, low byte first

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

; ---- local.loop.shown, local.room.shown, local.text.shown (CALL, 3 bytes): the LD HL,nn right after a redraw call.
; The displaced load, then every figure's sprites. Every register, the flags and R as the original: R is read 6 M1s
; after the site (CALL, LD HL, JR, PUSH AF, LD A,R), the original is 1 on, 2 follow LD R,A (POP AF, RET): 1 - 2 - 6 ----
e_loop: ld hl,8                 ; not-address: the displaced operand
        jr e_go
e_room: ld hl,5                 ; not-address: the displaced operand
        jr e_go
e_text: ld hl,1                 ; not-address: the displaced operand
        jr e_go
e_go:   push af
        ld a,r
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_SP
        call scenery
        ld iy,0x007F            ; not-address: IYl a bit a slot still to set, IYh rounds left (0: 256)
.round: ld hl,slots
.next:  ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = where the game keeps this sprite's record address
        inc hl
        ld a,d
        or a
        jr z,.end
        ld c,(hl)               ; C = first hardware sprite, B = how many
        inc hl
        ld b,(hl)
        inc hl
        ld a,iyl
        rrca                    ; this slot's bit: to carry and to bit 7
        ld iyl,a
        jr nc,.next
        push hl
        ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix
        call figure
        pop hl
        jr c,.next              ; the beam is on it: the next round
        ld a,iyl
        and 0x7F
        ld iyl,a
        jr .next
.end:   ld a,iyl
        rrca                    ; the eighth turn: the bits are back in place
        ld iyl,a
        and 0x7F
        jr z,.done
        dec iyh
        jr nz,.round
.done:
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
neg_r:  R_BACK 0x79             ; not-address: -7 mod 128
        pop af
        ret

; painted scenery can be added here later: called after every redraw
scenery: ret

; ---- local.wipe and local.picture (JP, 3 bytes): the screen is wiped or filled with a picture without the library:
; every figure off, then the displaced instruction ------------------------------------------------------------------
e_wipe: call all_off
        ld de,HW_ATTR
        jp SITE_LOCAL_WIPE + 3
e_picture: call all_off
        ld de,SITE_LOCAL_PACKED_ADDRESS
        jp SITE_LOCAL_PICTURE + 3

; R: read 5 M1s after the site (JP, CALL, PUSH AF, LD A,R), the original is 1 on, 4 follow LD R,A (POP AF, RET, LD DE, JP)
all_off: push af
        ld a,r
        push af
        push bc
        HLIB_SPEED_IN_SP
        ld bc,NSPR*256
neg_ao: call off
        HLIB_SPEED_OUT_SP
        pop bc
        R_BACK 0x78             ; not-address: -8 mod 128
        pop af
        ret

; B sprites from C on: not shown
off:    ld a,c
        nextreg 0x34,a
        xor a
        nextreg 0x38,a
        inc c
        djnz off
        ret

; IX = library sprite, C = first hardware sprite, B = how many (4, or 1 for a shot). Carry: not set, the beam is on it
figure: ld a,(ix+S_ROW)
        add a,2                 ; rows and columns 254 and 255 are -2 and -1: a figure coming in over the edge
        cp ROWS_ON+2
        jr nc,off
        ld a,(ix+S_COL)
        add a,2
        cp COLS_ON+2
        jr nc,off
        ld h,(ix+S_CELL)
        ld l,(ix+S_CELL+1)
        ld de,C_GFX
        add hl,de
        ld a,(ix+S_Y)
        add a,a                 ; the library moved the pointer up two bytes a pixel row
        add a,(hl)
        ld e,a                  ; E = the frame's low address byte: its high nibble names the block, bit 0 clear the second frame
        swapnib
        and 15
        ld hl,blocks
        add hl,a
        ld a,(hl)
        cp NONE
        jr z,off
        ld d,a
        bit 0,e
        jr nz,.f1
        inc d                   ; D = frame 0-16
.f1:    ld a,16                 ; not-address: the second half of the table
        add hl,a
        push bc
        ld b,(hl)               ; B = palette offset << 4 (the figure type)
        ld a,(ix+S_ROW)
        add a,a
        add a,a
        add a,a
        add a,(ix+S_Y)
        add a,OFFS
        ld e,a                  ; E = y
        push bc
        call beam
        pop bc
        jr nc,.set
        pop bc
        ret                     ; carry set: later
.set:
        ld a,(ix+S_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+S_X)
        add a,OFFS
        add hl,a                ; HL = x (9 bits)
        ld a,h
        and 1
        or b
        ld h,a                  ; H = attribute 2
        pop bc
        ld a,d
        add a,a
        or 0xC0
        ld d,a                  ; D = attribute 3 of the first two parts (pattern slot = 2 * frame)
        ld a,0x80
        call part               ; top left
        dec b
        ret z
        ld a,l
        add a,16
        ld l,a
        jr nc,.r
        inc h
.r:     ld a,0xC0
        call part               ; top right
        inc d
        ld a,e
        add a,16
        ld e,a
        ld a,0xC0
        call part2              ; bottom right
        ld a,l
        sub 16
        ld l,a
        jr nc,.l
        dec h
.l:     ld a,0x80               ; bottom left

; one 4-bit sprite: C = number (then + 1), L = x, H = attribute 2, E = y, D = attribute 3, A = attribute 4
part:
part2:  push af
        ld a,c
        nextreg 0x34,a
        inc c
        ld a,l
        nextreg 0x35,a
        ld a,e
        nextreg 0x36,a
        ld a,h
        nextreg 0x37,a
        ld a,d
        nextreg 0x38,a
        pop af
        nextreg 0x39,a
        or a                    ; carry clear: done
        ret

; E = sprite y (+32) -> carry: the beam is on the figure's lines (4 above to 19 below its top). In the last round never
; (a machine with no line counter goes on). Keeps DE, IX, IY; loses A, BC, HL
beam:   ld a,iyh
        dec a
        jr z,.last              ; the last of 256 rounds
        ld a,e
        sub 36
        ld h,a                  ; H = first line to keep clear of
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in l,(c)                ; bit 0: line 256 and up
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        bit 0,l
        jr z,.low
        cp 4                    ; the picture may have begun between the two reads (311 / 0): look again
        ret c
        sub 56                  ; not-address: 312 lines: 256-311 count as -56 to -1, the lines before the picture's first
.low:   sub h
        cp 24
        ret
.last:  or a
        ret

; record address place, first hardware sprite, how many. The higher number is in front: enemies (and the platform),
; shots, the player
slots:  dw SITE_LOCAL_ENEMY_SPRITES
        db 0,4
        dw SITE_LOCAL_ENEMY_SPRITES + 2
        db 4,4
        dw SITE_LOCAL_ENEMY_SPRITES + 4
        db 8,4
        dw SITE_LOCAL_SHOT_SPRITES
        db 12,1
        dw SITE_LOCAL_SHOT_SPRITES + 2
        db 13,1
        dw SITE_LOCAL_SHOT_SPRITES + 4
        db 14,1
neg_pl: dw SITE_LOCAL_PLAYER_SPRITE
        db 16,4
        dw 0

; by the high nibble of the graphic's low address byte: first frame number, then palette offset << 4
blocks: db 10,NONE,14,0,SHOT,4,NONE,8,NONE,12,NONE,NONE,2,NONE,6,NONE
        db 0x20,0,0x40,0,0x50,0,0,0x10,0,0x30,0,0,0,0,0,0
rom_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
PATPAGE EQU 26          ; not-address: Next pages 26-27 hold the 65 patterns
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
        nextreg 0x53,PATPAGE    ; slot 3 for a moment
        ld hl,0x6000            ; not-address: memory slot 3, setup only
        ld a,32
        call up
        nextreg 0x53,PATPAGE+1
        ld hl,0x6000            ; not-address: memory slot 3, setup only
        ld a,1
        call up
        nextreg 0x53,11         ; the game's own page back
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
        cp 96
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the library's own (columns 1-30, rows 0-19)
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,0
neg_cw: nextreg 0x19,159
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; A times 256 pattern bytes from HL
up:     ld bc,0x005B            ; not-address: the sprite pattern port, 256 bytes
.b:     otir
        dec a
        jr nz,.b
        ret
; 6 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 the outline's, 3-15 the Spectrum's for painting.
; Entry 1 is black, as the original draws every figure; the builder writes the type's colour there for the coloured look
        MACRO TYPE
        db 0,0x00,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        TYPE                    ; zombie (the player)
        TYPE                    ; skeleton
        TYPE                    ; spider
        TYPE                    ; bat
        TYPE                    ; platform
        TYPE                    ; bullet
setup_end:

        SAVEBIN "zcp_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "zcp_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

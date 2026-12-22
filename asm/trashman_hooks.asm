; Trashman (New Generation, 48K) - the dustman, the dog and the vehicles (parked cars too) as hardware sprites
; (games/trashman.md). Every game address is a SITE_* name (docs/sites/trashman.json); hardware values are HW_* names.
; - the people's plotter runs as before with its store off (NOP), so its registers and the record's flag shifts stay the
;   game's own; s_person first makes the person's four patterns from ready images (made by the build from the game's data);
; - the vehicles stay in the street's tile map as the game puts them; the build puts the bare ground into their tiles' pixel
;   bytes (black road, the pavement's pattern under a cyclist), so every redraw of those cells shows the street;
; - s_frame (in place of the CALL that redraws the vehicles, right after the frame wait and the people): all the sprites
;   from the records, in one go, before the beam reaches the street;
; - s_hide / s_left: a street flip and leaving play turn every sprite off; s_flash: the accident's flash.
; The stubs are in free RAM, the work in the state page, mapped at slot 0 inside a hook. Interrupts stay as the game has
; them: its IM 2 handler is in RAM and touches one RAM byte.

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; not-address: z80tonex.STUB_PAGE_HI, at slot 0 inside a hook
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
VPAGE   EQU 24          ; not-address: 8K pages 24-25: the vehicles' patterns (bank 12)
PPAGE   EQU 26          ; not-address: 8K pages 26-28: the people's images, 512 bytes each (banks 13, 14)
WIN     EQU 0x2000      ; not-address: slot 1, where the images are mapped
NVPAT   EQU 108         ; not-address: vehicle patterns (18 pictures x 6)

; state page (made by the build): 0x0100 the people's blocks, 0x0120 variables, 0x0200 vehicle blocks, 0x0300 pictures
P_DUST  EQU 0x0100      ; not-address: +0 data address, +2 columns and hidden-cell flags, +3 half (0 / 4), +4 drawn, +5 first
P_DOG EQU 0x0108      ; not-address:    pattern, +6 colour, +7 shown by the last frame hook
V_BAD   EQU 0x0120      ; not-address: pictures or blocks not in the tables (left out)
V_COL   EQU 0x0121
V_PAT   EQU 0x0122
V_X     EQU 0x0123
VTAB    EQU 0x0200      ; not-address: 8 bytes each: block address, first pattern, colour << 4, y offset, two pictures?
PTAB    EQU 0x0300      ; not-address: 5 bytes each: data address, columns, rows, image; address 0 ends it
BUF     EQU 0x0600      ; not-address: 512 bytes: an image with its hidden cells cleared

        INCLUDE "lib/hlib_speed.asm"

        ORG 0x5C00      ; not-address: the stubs' place in free RAM, below the start-up tail's end (the build checks it)
; Every hook leaves R as the original would (the game seeds its random numbers from R): go reads it 7 opcode fetches after
; the patched CALL's own and writes it back 5 before the way out; the stubs are padded to the same count.
DELTA   EQU -11         ; not-address: opcode fetches, original less hook

; ---- CALL plotter (IX = a person's record): the patterns, then the plotter (its store is a NOP) ----
s_person:
        push hl
        ld hl,p_person
        call go
        pop hl
        nop
        jp SITE_PLOTTER_ENTRY
; ---- CALL vehicles' redraw: every sprite of this frame, then the redraw (bare ground, the game's own colours) ----
s_frame:
        push hl
        ld hl,p_frame
        call go
        pop hl
        nop
        jp SITE_LOCAL_VEHICLES_DRAW
; ---- street flip: CALL the first map copy ----
s_hide:
        push hl
        ld hl,hide_sprites
        call go
        pop hl
        nop
        jp SITE_LOCAL_FLIP_CALLEE
; ---- leaving play: LD A,(play flags) ----
s_left:
        push hl
        ld hl,hide_sprites
        call go
        pop hl
        ld a,(SITE_LOCAL_PLAY_FLAGS)
        ret
; ---- the accident's flash: CALL the dustman's redraw, shown at once ----
s_flash:
        call SITE_LOCAL_DUSTMAN_DRAW
        push hl
        ld hl,p_flash
        call go
        pop hl
        ret
; HL = a routine in the state page: run at 28 MHz with the page in, the caller's speed and R given back. HL lost.
go:     push af
        ld a,r
        push af
        push bc
        push de
        HLIB_SPEED_IN_SP
        nextreg HW_NR_MMU0,STATE
        call .hl
        nextreg HW_NR_MMU0,ROMPG
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        pop af
        ld l,a
        add a,DELTA
        xor l
        and 0x7F                ; bit 7 of R stays
        xor l
        ld r,a
        pop af
        ret
.hl:    jp (hl)
ram_end:

; ---- the state page's code ------------------------------------------------------------------------------------------
        ORG 0x0800
; the person of record IX: marks him drawn; when his picture or hidden cells changed, four patterns in the unshown half
p_person:
        push iy
        ld iy,P_DUST
        ld a,ixl
        cp SITE_LOCAL_DUSTMAN_RECORD & 0xFF
        jr z,.who
        ld iy,P_DOG
.who:   ld (iy+4),1
        ld b,(ix+11)            ; columns
        ld a,(ix+23)            ; bit 7: the last cell of column 0 is behind a hedge, bit 6: of column 1
        and 0xC0
        dec b
        jr nz,.two
        and 0x80
.two:   inc b
        or b
        ld c,a
        ld l,(ix+14)
        ld h,(ix+15)
        ld a,l
        cp (iy+0)
        jr nz,.new
        ld a,h
        cp (iy+1)
        jr nz,.new
        ld a,c
        cp (iy+2)
        jr z,.same
.new:   ld (iy+0),l
        ld (iy+1),h
        ld (iy+2),c
        ld de,PTAB
.find:  ld a,(de)
        cp l
        inc de
        ld a,(de)
        jr nz,.no
        cp h
        jr nz,.no
        inc de
        ld a,(de)
        dec de
        cp b
        jr z,.got
.no:    or a
        jr z,.miss
        inc de
        inc de
        inc de
        inc de
        jr .find
.miss:  ld hl,V_BAD
        inc (hl)
        ld (iy+4),0
        ld (iy+1),0
.same:  pop iy
        ret
.got:   inc de
        inc de
        ld a,(de)
        ld b,a                  ; rows
        inc de
        ld a,(de)               ; image: 16 a page
        ld d,a
        swapnib
        and 15
        add a,PPAGE
        nextreg HW_NR_MMU0+1,a
        ld a,d
        and 15
        add a,a
        add a,WIN / 256
        ld h,a
        ld l,0
        ld a,c
        and 0xC0
        jr z,.up
        push bc
        ld de,BUF
        ld bc,512
        ldir
        pop bc
        ld a,c
        and 3
        dec a
        jr nz,.cols
        call clear0             ; one column: its outline reaches the right half
        call clear1
        jr .cl
.cols:  bit 7,c
        call nz,clear0
        bit 6,c
        call nz,clear1
.cl:    ld hl,BUF
.up:    ld a,(iy+3)             ; the half no sprite shows
        xor 4
        ld (iy+3),a
        add a,(iy+5)
        call slot
        ld bc,0x005B            ; not-address: port 0x5B, 256 bytes
        otir
        otir
        nextreg HW_NR_MMU0+1,ROMPG
        pop iy
        ret
; clear the last cell (B = 2 or 3 rows) of the image's left / right half in BUF: from line 8 * B - 7 down
clear0: ld hl,BUF
        jr clr
clear1: ld hl,BUF+128
clr:    push bc
        ld a,b
        cp 3
        jr z,.three
        ld de,72                ; line 9 of the upper pattern
        add hl,de
        ld b,56
        call .z
        ld de,128
        add hl,de               ; the lower pattern
        ld b,128
        call .z
        pop bc
        ret
.three: inc h                   ; the lower pattern from line 1
        ld a,8
        add a,l
        ld l,a
        ld b,120
        call .z
        pop bc
        ret
.z:     ld (hl),0
        inc hl
        djnz .z
        ret
; A = 4-bit pattern number: selected for the upload port
slot:   rrca                    ; bit 0 -> bit 7: the half of the 256-byte pattern
        ld bc,0x303B            ; not-address: the sprite slot port
        out (c),a
        ret

; the dog stays as he was during the accident's flash (only the dustman is drawn again)
p_flash:
        ld a,(P_DOG+7)
        ld (P_DOG+4),a
; every sprite from the records: moving vehicles 0-41, parked cars 42-89, dog 90-93, dustman 94-97 (later in front)
p_frame:
        push ix
        push iy
        ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        ld ix,SITE_LOCAL_VEHICLES_RECORD
        ld b,15                 ; seven moving records, then the eight parked cars, 13 bytes each
.veh:   push bc
        call vehicle
        ld bc,13
        add ix,bc
        pop bc
        djnz .veh
        ld ix,SITE_LOCAL_DOG_RECORD
        ld iy,P_DOG
        call person
        ld ix,SITE_LOCAL_DUSTMAN_RECORD
        ld iy,P_DUST
        call person
        pop iy
        pop ix
        ret

; six sprites of the vehicle record IX (off: all six hidden)
vehicle:
        ld a,(ix+0)
        cp (ix+11)
        jr nc,.off
        ld hl,VTAB
.f:     ld a,(hl)
        inc l
        or (hl)
        jr z,.miss
        ld a,(ix+10)
        cp (hl)
        jr nz,.n
        dec l
        ld a,(ix+9)
        cp (hl)
        jr z,.hit
        inc l
.n:     ld a,7
        add a,l
        ld l,a
        jr .f
.miss:  ld hl,V_BAD
        inc (hl)
.off:   ld b,6
        jp hide
.hit:   inc l
        inc l
        ld a,(hl)               ; first pattern
        inc l
        ld c,(hl)               ; colour << 4
        inc l
        ld b,(hl)               ; y offset of the image
        inc l
        bit 0,(hl)              ; a cyclist: the second picture on odd pixel offsets
        jr z,.one
        bit 0,(ix+7)
        jr z,.one
        add a,6
.one:   ld (V_PAT),a
        ld a,c
        ld (V_COL),a
        ld a,(ix+5)
        and 31
        add a,a
        add a,a
        add a,a
        add a,31                ; sprite x = 32 + 8 * column - 1 (at most 199)
        ld (V_X),a
        ld a,21
        sub (ix+0)
        ld l,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,b
        add hl,a                ; + the image's first line
        add hl,32
        ld a,(ix+7)
        and 7
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld b,3
.row:   push bc
        ld a,(V_X)
        call one
        ld a,(V_X)
        add a,16
        call one
        ld de,16
        add hl,de
        pop bc
        djnz .row
        ret
; one sprite: x = A (below 256), y = HL (hidden when H is not 0), pattern (V_PAT)++, colour (V_COL)
one:    ld c,0x57               ; not-address: the sprite attribute port
        out (c),a
        out (c),l
        ld a,(V_COL)
        out (c),a
        ld a,(V_PAT)
        ld e,a
        inc a
        ld (V_PAT),a
; attribute bytes 3 and 4 of pattern E: hidden when H is not 0. AF, D lost
att34:  ld a,e
        rrca
        and 0x3F
        or 0xC0
        inc h
        dec h
        jr z,.s
        and 0x7F
.s:     out (c),a
        ld a,e
        rrca
        rrca
        and 0x40                ; the pattern's half
        or 0x80                 ; 4-bit
        out (c),a
        ret
; B sprites off
hide:   ld a,b
        add a,a
        add a,a
        ld b,a                  ; four zero bytes each (byte 3 without its bit 6: the port takes no fifth)
        ld c,0x57               ; not-address: the sprite attribute port
        xor a
.z:     out (c),a
        djnz .z
        ret

; four sprites of a person: record IX, block IY
person: ld a,(iy+4)
        ld (iy+4),0
        ld (iy+7),a
        ld b,4
        or a
        jr z,hide
        ld a,(ix+18)            ; the ink the game gives him: 7, his own colour; anything else, the accident's flash
        cp 7
        jr nz,.flash
        ld a,(iy+6)
        jr .col
.flash: ld e,a
        and 7
        bit 6,e
        jr z,.col
        or 8
.col:   swapnib
        ld (V_COL),a
        ld a,(iy+3)
        add a,(iy+5)
        ld (V_PAT),a
        ld a,(ix+8)
        and 31
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        add hl,24               ; sprite x = 32 + 8 * column - 8
        ld a,(ix+8)
        and 0xE0
        rrca
        rrca
        ld b,a
        ld a,(ix+9)             ; the third of the screen
        and 0x18
        add a,a
        add a,a
        add a,a
        add a,b
        add a,31                ; sprite y = 32 + line - 1 (at most 215)
        ld b,a
        call .pair
        ld a,b
        add a,16
        ld b,a
.pair:  push hl
        call .spr
        add hl,16
        call .spr
        pop hl
        ret
.spr:   ld c,0x57               ; not-address: the sprite attribute port
        out (c),l
        out (c),b
        ld a,(V_COL)
        or h
        out (c),a
        ld a,(V_PAT)
        ld e,a
        inc a
        ld (V_PAT),a
        push hl
        ld h,0
        call att34
        pop hl
        ret

; every sprite off, nobody drawn
hide_sprites: ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        ld (P_DUST+4),a
        ld (P_DUST+7),a
        ld (P_DOG+4),a
        ld (P_DOG+7),a
        ld b,49                 ; 98 sprites in two runs (hide counts bytes in B)
        call hide
        ld b,49
        jp hide
page_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside the game's memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     nextreg 0x41,0          ; index 0: transparent
        ld a,(hl)
        nextreg 0x41,a          ; index 1: the figure's one colour (palette offset = ink + 8 * bright)
        inc hl
        nextreg 0x41,0          ; index 2: black inside the figure
        nextreg 0x41,0          ; index 3: the outline, black
        push hl
        ld hl,paints
        ld b,12
.p:     ld a,(hl)               ; indexes 4-15: the paint colours, the same in every row
        nextreg 0x41,a
        inc hl
        djnz .p
        pop hl
        dec d
        jr nz,.k
        nextreg 0x4B,0          ; transparent index 0
        ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        nextreg HW_NR_MMU0+1,VPAGE
        ld a,32                 ; the first page: 32 x 256 bytes
        call .up
        nextreg HW_NR_MMU0+1,VPAGE + 1
        ld a,NVPAT / 2 - 32
        call .up
        nextreg HW_NR_MMU0+1,ROMPG
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2          ; sprite clip index reset
        nextreg 0x19,0          ; the street: rows 2-21, full width
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,175
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
.up:    ld hl,WIN
        ld bc,0x005B            ; not-address: the pattern port; A x 256 bytes from slot 1
.b:     otir
        dec a
        jr nz,.b
        ret
; RRRGGGBB of ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
; the paint colours of indexes 4-15: red, green, cyan, yellow, white, then bright blue to bright white
paints: DB 0xA0,0x14,0x16,0xB4,0xB6,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "trashman_ram.bin",0x5C00,ram_end-0x5C00   ; not-address: the stubs, as above
        SAVEBIN "trashman_page.bin",0x0800,page_end-0x0800
        SAVEBIN "trashman_setup.bin",0xD000,setup_end-0xD000   ; not-address: the setup origin, as above

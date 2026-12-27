; Impossaball (Hewson 1987, 48K) - the ball, the objects and the ladders as hardware sprites (games/impossaball.md).
; Every game address is a SITE_* name (docs/sites/impossaball.json); hardware values are HW_* names.
; Each pass the game draws floor, ladders, objects and ball from back to front into a buffer (two shades, the colours are the
; room's bands), waits for the interrupt and copies the buffer to the screen. The patch:
; - e_start (head of a pass): a new list;
; - e_object, e_ball, e_ladder (in front of the three plotters): the figure is not drawn but noted: its sprites go to the list in the
;   game's own order, a later one in front, its patterns to the sprite memory when they are not there; then the hook waits
;   until the time the plotter would have taken is over, so the pass keeps its frames;
; - e_commit (between the two halves of the copy, when the beam is above the picture): the whole list at once;
; - e_open (a level begins: its first picture lies in a black window, then the game writes the colours cell by cell for 30 frames): the
;   sprites are there from that first picture on, behind a black Layer 2 whose cells become see-through with the game's own;
; - e_hide (the window emptied: level's end, title): no sprite.
; Patterns: made by the build from the game's own graphics, unshifted (body in the figure's colour, lines black, the surround cut
; to one pixel); an object at the ceiling is the same picture upside down (the sprite's mirror bit). 128 hardware patterns are a
; ring: a picture not used in the last two passes makes room.
; Entries in the alt ROM image, the work in a page of its own at slot 0; interrupts are off at every site but e_hide, which needs no page.

        DEVICE ZXSPECTRUMNEXT

ORGROM  EQU 0x386E      ; not-address: the free block of the 48K ROM
PG      EQU 25          ; not-address: the hooks' page (slot 0)
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
APORT   EQU 0x57        ; not-address: the sprite attribute port (low byte)
WIN     EQU 0x2000      ; not-address: slot 1, where a page of patterns is mapped
; in the page (tables made by the build)
SEVEN   EQU 0x0800      ; not-address: 256 bytes: a record's address, low byte, to its number
IMGS    EQU 0x0900      ; not-address: 16 bytes a picture
OWNER   EQU 0x1000      ; not-address: 128 bytes: the picture in each hardware pattern, 0xFF none
LIST    EQU 0x1100      ; not-address: 5 bytes a sprite
VARS    EQU 0x1400      ; not-address
RTAB    EQU 0x1500      ; not-address: what R gains in each picture's plotter: 8 bytes a picture, by shift
; a picture
I_PAGE  EQU 0           ; its patterns: page, first pattern in it
I_OFF   EQU 1
I_SIZE  EQU 2           ; rows * 16 + columns of sprites
I_DX    EQU 3           ; from the graphic's left edge, plus 32
I_YF    EQU 4           ; sprite y of the first row, on the floor and at the ceiling (there the first row is the last)
I_YC    EQU 5
I_BF    EQU 6           ; low byte of its line's address in the buffer, floor and ceiling
I_BC    EQU 7
I_COL   EQU 8           ; colour * 16
I_THR   EQU 9           ; from this shift on the second time holds
I_T1    EQU 10          ; 2: the plotter's time, 1/16 lines
I_T2    EQU 12          ; 2
I_SLOT  EQU 14          ; first hardware pattern, 0xFF none
I_USED  EQU 15          ; the pass that used it last
; picture numbers
N_ALT   EQU 16          ; the second pictures of records 48-63 follow at 64
N_BALL  EQU 80          ; 18 sizes
N_LADDER EQU 98         ; back and front
G_ALT   EQU 0x10        ; not-address: graphics with a second picture every other pass
G_ALT_END EQU 0x1B      ; not-address
MAXSPR  EQU 128

HLIB_V_PACE EQU VARS            ; 26 bytes
HLIB_V_R EQU VARS + 0x38        ; 3
V_SIZE  EQU VARS + 0x3C         ; the ball's size, twice
V_RN    EQU VARS + 0x3B         ; what R would gain in the plotter
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
V_SPD   EQU VARS + 0x20
V_CELLS EQU VARS + 0x3E         ; 2: cells of the curtain still closed
V_OPEN  EQU VARS + 0x40         ; the curtain's value that is see-through in this level: 1 or 0, in turn
V_PTR   EQU VARS + 0x22         ; 2: the list's end
V_CNT   EQU VARS + 0x24         ; sprites in it
V_SHOWN EQU VARS + 0x25         ; sprites on show
V_NOW   EQU VARS + 0x26         ; the pass's number, 1-255
V_LAST  EQU VARS + 0x27         ; the one before
V_RING  EQU VARS + 0x28         ; next hardware pattern to fill
V_LOST  EQU VARS + 0x29         ; sprites or patterns that found no room
V_SH    EQU VARS + 0x2A         ; shift
V_Y     EQU VARS + 0x2B
V_FLIP  EQU VARS + 0x2C         ; 4: mirrored top to bottom
V_X     EQU VARS + 0x2E         ; 2
V_TGT   EQU VARS + 0x30         ; 2
V_NUM   EQU VARS + 0x32
V_ADR   EQU VARS + 0x34         ; 2: an object's address in the buffer
V_ROW   EQU VARS + 0x36         ; y of the row of sprites being noted
V_STEP  EQU VARS + 0x33         ; from one row of sprites to the next: 16 or -16
; the original's times: what a hook spends outside its window, 1/16 lines, is taken off by the build (I_T1, I_T2)
; the curtain: Layer 2 over the sprites, 0 and 1 in the window's cells, 2 outside. Two palettes: black and see-through change places,
; so a curtain that has opened is the closed one of the next level
L2PG    EQU 30          ; not-address: its first page
NCELLS  EQU 540         ; 18 rows of 30
T_COMMIT EQU 14         ; not-address: the commit's own way in and out

; R as the original leaves it (the game takes noise from it): deltas mod 128, measured by the verifier
D_START EQU 115           ; not-address
D_LEFT  EQU 116           ; not-address
D_COMMIT EQU 113          ; not-address
D_HIDE  EQU 119           ; not-address
D_OPEN  EQU 112           ; not-address

        INCLUDE "lib/hlib_speed.asm"

; ---- entries, in the alt ROM ----
        ORG ORGROM
        MACRO PAGE_IN
        nextreg HW_NR_MMU0,PG
        ENDM
        MACRO PAGE_OUT
        nextreg HW_NR_MMU0,ROMPG
        ENDM

e_start:
        ld hl,SITE_LOCAL_ALTERNATE
        PAGE_IN
        jp p_start
x_start:
        PAGE_OUT
        jp SITE_LOCAL_PASS_ON

e_object:
        PAGE_IN
        jp p_object

e_ball: PAGE_IN
        jp p_ball

e_ladder:
        PAGE_IN
        jp p_ladder

x_ret:  PAGE_OUT
        ret

e_commit:
        PAGE_IN
        jp p_commit
x_commit:
        PAGE_OUT
        ld de,SITE_LOCAL_LOWER_BUFFER
        jp SITE_LOCAL_COPY_ON

e_open: PAGE_IN
        jp p_open
x_open: PAGE_OUT
        ld (hl),a                       ; the game's own three instructions
        inc l
        bit 0,b
        jp SITE_LOCAL_OPEN_ON

hide_sprites:
e_hide: push af                         ; B is loaded anew by the game at 0x8D52 (not-address)
        nextreg 0x34,0
        ld b,MAXSPR
.l:     nextreg 0x78,0
        djnz .l
        ld a,r                          ; R on by the 384 instructions more (bits 0-6; bit 7 is kept)
        ld h,a
        add a,D_HIDE
        xor h
        and 0x7F
        xor h
        ld r,a
        pop af
        ld a,0
        ld hl,SITE_LOCAL_WINDOW_COLOURS
        jp SITE_LOCAL_HIDE_ON
rom_end:

; ---- the work, in its page at slot 0 ----
        ORG 0
page_start:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- a pass begins: an empty list, the pass's number
p_start:
        push af
        HLIB_R_IN
        push hl
        ld hl,LIST
        ld (V_PTR),hl
        xor a
        ld (V_CNT),a
        ld a,(V_NOW)
        ld (V_LAST),a
        inc a
        jr nz,.n
        inc a
.n:     ld (V_NOW),a
        ld a,D_START
        call hlib_r_set
        pop hl
        pop af
        HLIB_R_OUT
        jp x_start

; ---- an object: IX its record, B the shift, on the stack its address in the buffer; the callers load all registers anew
p_object:
        HLIB_R_IN
    ld a,b
        ld (V_SH),a
        pop hl
        ld (V_ADR),hl
        push ix
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        ld a,ixl
        ld l,a
        ld h,SEVEN >> 8
        ld c,(hl)                       ; its number
        ld a,(ix + 6)
        cp G_ALT
        jr c,.one
        cp G_ALT_END
        jr nc,.one
        ld a,(SITE_LOCAL_ALTERNATE)
        or a
        jr z,.one
        ld a,c
        add a,N_ALT
        ld c,a
.one:   call h_record
        ld a,(V_SH)                     ; the plotter's time by the shift
        cp (ix + I_THR)
        ld l,(ix + I_T1)
        ld h,(ix + I_T1 + 1)
        jr c,.t
        ld l,(ix + I_T2)
        ld h,(ix + I_T2 + 1)
.t:     ld (V_TGT),hl
        call h_gain
        ld a,(SITE_LOCAL_CEILING)
        or a
        ld a,(ix + I_YF)
        ld b,(ix + I_BF)
        ld de,0x1000                    ; step 16, not mirrored
        jr z,.floor
        ld a,(ix + I_YC)
        ld b,(ix + I_BC)
        ld hl,V_RN                      ; upwards the plotter runs one instruction more
        inc (hl)
.up:    ld de,0xF004                    ; not-address: step -16, mirrored
.floor: ld (V_Y),a
        ld a,d
        ld (V_STEP),a
        ld a,e
        ld (V_FLIP),a
        ld a,(V_ADR)
        sub b                           ; the column, -2 to 30
        call h_place
        jp h_end

; ---- the ball: the other A twice its size, HL' its address in the buffer: always in the same column
p_ball: ld (V_SIZE),a
        HLIB_R_IN
    push ix
        exx
        push hl
        exx
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        xor a
        ld (V_SH),a
        ld a,(V_SIZE)
        srl a
        add a,N_BALL
        ld c,a
        call h_record
        ld l,(ix + I_T1)
        ld h,(ix + I_T1 + 1)
        ld (V_TGT),hl
        call h_gain
        ld hl,V_RN                      ; this hook begins one instruction later than the others
        dec (hl)
        pop hl
        ld de,SITE_LOCAL_BUFFER + 14    ; not-address: line 0 of its column
        or a
        sbc hl,de
        ld de,33                        ; not-address: bytes a line
        xor a
.l:     sbc hl,de
        jr c,.y
        inc a
        jr .l
.y:     add a,(ix + I_YF)
        ld (V_Y),a
        ld a,16
        ld (V_STEP),a
        xor a
        ld (V_FLIP),a
        ld (V_SH),a
        ld a,15                         ; not-address: its column
        call h_place
h_end:  ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait
        ld a,(V_RN)
        add a,D_LEFT
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop ix
        HLIB_R_OUT
        jp x_ret

; ---- a ladder: HL its address in the buffer, B the shift; eight pieces one below the other
p_ladder:
        HLIB_R_IN
    ld a,b
        ld (V_SH),a
        push ix
        push hl
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        ld a,(SITE_LOCAL_LADDER_NEARER)
        or a
        ld c,N_LADDER
        ld b,4                          ; the far one: eight pieces of 8 lines
        jr z,.far
        inc c
        ld b,8
.far:   push bc
        call h_record
        ld a,(V_SH)                     ; it is shifted bit by bit before it is drawn
        ld d,a
        ld e,(ix + I_THR)
        mul d,e
        ld l,(ix + I_T1)
        ld h,(ix + I_T1 + 1)
        add hl,de
        ld (V_TGT),hl
        call h_gain
        ld a,(ix + I_YF)
        ld (V_Y),a
        ld a,16
        ld (V_STEP),a
        xor a
        ld (V_FLIP),a
        pop bc
        pop hl
        ld a,l
        sub (ix + I_BF)
.p:     push af
        push bc
        call h_place
        pop bc
        ld a,(V_Y)
        add a,16
        ld (V_Y),a
        pop af
        djnz .p
        jp h_end

; ---- V_RN = what R gains in the plotter for this picture and shift. A, DE, HL lost
h_gain: ld a,(V_NUM)
        ld d,a
        ld e,8
        mul d,e
        ld a,(V_SH)
        add de,a
        ld hl,RTAB
        add hl,de
        ld a,(hl)
        ld (V_RN),a
        ret

; ---- IX = the record of picture C; its patterns in the sprite memory. All registers lost
h_record:
        ld a,c
        ld (V_NUM),a
        ld d,a
        ld e,16
        mul d,e
        ld hl,IMGS
        add hl,de
        push hl
        pop ix
        ld a,(V_NOW)
        ld (ix + I_USED),a
        ld a,(ix + I_SLOT)
        inc a
        ret nz
; a run of free patterns in the ring: none of them used in this pass or the one on show
        ld a,(ix + I_SIZE)
        ld d,a
        and 15
        ld e,a
        ld a,d
        swapnib
        and 15
        ld d,a
        mul d,e                         ; E = how many
        ld a,(V_RING)
        ld d,a                          ; D = the first
        ld c,0                          ; tries
.try:   inc c
        jr z,.none
        ld a,d
        add a,e
        jp m,.wrap
        cp 129
        jr c,.fit
.wrap:  cp 128
        jr z,.fit
        ld d,0
.fit:   ld l,d
        ld h,OWNER >> 8
        ld b,e
.look:  ld a,(hl)
        inc a
        jr z,.free
        dec a
        push hl
        push de
        ld d,a
        ld e,16
        mul d,e
        ld hl,IMGS + I_USED
        add hl,de
        pop de
        ld a,(V_NOW)
        cp (hl)
        jr z,.busy
        ld a,(V_LAST)
        cp (hl)
        jr z,.busy
        pop hl
.free:  inc l
        djnz .look
        jr .take
.busy:  pop hl
        ld d,l
        inc d
        jp p,.try
        ld d,0
        jr .try
.none:  ld hl,V_LOST
        inc (hl)
        ret
; taken: the pictures that were there are there no more
.take:  ld a,d
        ld (ix + I_SLOT),a
        add a,e
        and 127
        ld (V_RING),a
        ld l,d
        ld b,e
.own:   ld a,(hl)
        inc a
        jr z,.new
        dec a
        push hl
        push de
        ld d,a
        ld e,16
        mul d,e
        ld hl,IMGS + I_SLOT
        add hl,de
        ld (hl),0xFF
        pop de
        pop hl
.new:   ld a,(V_NUM)
        ld (hl),a
        inc l
        djnz .own
; and filled
        ld a,d
        srl a
        jr nc,.even
        or 0x80
.even:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(ix + I_PAGE)
        nextreg HW_NR_MMU0 + 1,a
        ld a,e
        ld d,(ix + I_OFF)
        ld e,128
        mul d,e
        ld hl,WIN
        add hl,de
        ld c,SPORT
.send:  ld b,128
        otir
        dec a
        jr nz,.send
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; ---- the sprites of the picture at IX into the list: A its column (signed), V_SH, V_Y, V_STEP, V_FLIP
h_place:
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_SH)
        add a,(ix + I_DX)
        add hl,a
        ld (V_X),hl
        ld a,(ix + I_SLOT)
        cp 0xFF
        ret z
        ld c,a                          ; C = hardware pattern
        ld a,(ix + I_SIZE)
        ld b,a                          ; B = rows, columns
        ld a,(V_Y)
        ld (V_ROW),a
        ld de,(V_PTR)
.row:   push bc
        ld a,b
        and 15
        ld b,a
        ld hl,(V_X)
.tile:  ld a,(V_CNT)
        cp MAXSPR
        jr nc,.full
        inc a
        ld (V_CNT),a
        ld a,l
        ld (de),a
        inc de
        ld a,(V_ROW)
        ld (de),a
        inc de
        ld a,(V_FLIP)
        or h
        or (ix + I_COL)
        ld (de),a
        inc de
        ld a,c
        srl a
        or 0xC0                         ; shown, 5 bytes
        ld (de),a
        inc de
        ld a,0x80                       ; 4 bits
        bit 0,c
        jr z,.half
        or 0x40
.half:  ld (de),a
        inc de
        inc c
        add hl,16
        djnz .tile
        ld a,c
        pop bc
        ld c,a
        ld hl,V_ROW
        ld a,(V_STEP)
        add a,(hl)
        ld (hl),a
        ld a,b
        sub 16
        ld b,a
        cp 16
        jr nc,.row
        ld (V_PTR),de
        ret
.full:  pop bc
        ld hl,V_LOST
        inc (hl)
        ld (V_PTR),de
        ret

; ---- the list to the sprites, the beam above the picture. HL, IX, IY kept
p_commit:
        push af
        push bc
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_debt_open
        ld a,(SITE_LOCAL_FIRST_PASS)
        or a
        call nz,h_close
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,LIST
        ld a,(V_CNT)
        or a
.sent:  jr z,.rest
        ld d,a
        ld c,APORT
.s:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.s
.rest:  ld a,(V_CNT)
        ld e,a
        ld hl,V_SHOWN
        ld a,(hl)
        ld (hl),e
        sub e
        jr z,.done
.more:  jr c,.done
        ld b,a
        ld a,e
        nextreg 0x34,a
.h:     nextreg 0x78,0
        djnz .h
.done:  ld a,T_COMMIT
        call hlib_debt_close
        ld a,D_COMMIT
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop bc
        pop af
        HLIB_R_OUT
        jp x_commit

; ---- a level's first picture comes: the curtain shut in front of it
h_close:
        ld hl,NCELLS
        ld (V_CELLS),hl
        ld a,(V_OPEN)
        xor 1
        ld (V_OPEN),a                   ; what was see-through is black now
        ld a,0x20                       ; Layer 2 palette 0: 0 black, 1 see-through
        jr nz,.p
        ld a,0x24                       ; palette 1: the other way round
.p:     nextreg 0x43,a
        nextreg 0x15,0x05               ; Layer 2, sprites, ULA
        nextreg 0x69,0x80
        ret

; ---- a cell of the window gets its colour: HL its address, A the colour; B, DE, IX kept
p_open: push af
        push bc
        push de
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        ld a,h
        and 3
        add a,a
        ld c,l
        rl c
        adc a,L2PG                      ; four rows of cells a page
        nextreg HW_NR_MMU0 + 1,a
        ld a,l
        and 0x60
        rrca
        rrca
        add a,WIN >> 8
        ld d,a
        ld a,l
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,d
        ld e,a
        ld a,(V_OPEN)
        ld b,8
.l:     DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        ld l,e
        inc h
        djnz .l
        nextreg HW_NR_MMU0 + 1,ROMPG
        ld hl,(V_CELLS)
        dec hl
        ld (V_CELLS),hl
        ld a,h
        or l
        jr nz,.more
        nextreg 0x69,0                  ; all open: the layer is off, the sprites in front again
        nextreg 0x15,0x01
.more:  ld a,D_OPEN
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        jp x_open
page_end:
        ASSERT page_end <= SEVEN

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld d,0                  ; 16 rows: index 1 the row's colour, 2-15 the colours themselves
.row:   xor a
        nextreg 0x41,a
        ld a,d
        ld hl,colours
        add hl,a
        ld a,(hl)
        nextreg 0x41,a
        ld hl,colours + 2
        ld b,14
.k:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .k
        inc d
        bit 4,d
        jr z,.row
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        nextreg 0x14,0xE3       ; see-through colour of the layers
        nextreg 0x43,0x10       ; the curtain's palettes: Layer 2, first and second
        nextreg 0x40,0
        nextreg 0x41,0x00
        nextreg 0x41,0xE3
        nextreg 0x41,0xE3
        nextreg 0x43,0x50
        nextreg 0x40,0
        nextreg 0x41,0xE3
        nextreg 0x41,0x00
        nextreg 0x41,0xE3
        nextreg 0x43,0x20
        nextreg 0x12,L2PG / 2   ; its bank; 256 x 192, not scrolled, off
        nextreg 0x70,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x69,0
        nextreg 0x34,0
        ld b,128
.h:     nextreg 0x78,0
        djnz .h
        nextreg 0x1C,2          ; the sprites' window: the game's own, columns 1 to 30, lines 16 to 143
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,16
        nextreg 0x19,143
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
colours:                        ; RRRGGGBB: 0 not used, then the ULA's own Spectrum colours; 8 = black, 9-15 bright
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "imp_rom.bin",ORGROM,rom_end-ORGROM
        SAVEBIN "imp_page.bin",0,page_end-page_start
        SAVEBIN "imp_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

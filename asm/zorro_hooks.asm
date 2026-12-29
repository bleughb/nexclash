; Zorro (Datasoft / U.S. Gold, 1986, 48K) - all figures and things as hardware sprites (games/zorro.md).
; Every game address is a SITE_* name (docs/sites/zorro.json); hardware values are HW_* names.
; BASIC calls the machine code once a pass, interrupts off; 13 records go to the screen in boxes: a box is taken from the screen,
; what lies under the figures is put back in it, the figures are drawn into it, it is copied to the screen. The patch:
; - e_box shows the box BEFORE the figures are drawn into it: the screen holds the scenery alone. The game then draws into the box
;   as ever, so that all its own memory stays as it was;
; - e_show, in place of the copy: the sprites of all 13 records from the half of the record that says what is shown;
; - a figure's cells keep the scenery's ink (LD A,(DE) in place of LD (DE),A);
; - e_row: a new room is drawn row by row over the old figures: the sprites' window begins below the rows done;
; - e_text: the end page's two lines cover what stands there; e_cls: BASIC clears the screen for its question.
; The entries sit in the blank stretch of the ROM copy, the rest and all variables in the page STATE, at slot 0 while a hook runs
; with interrupts off. R is given back as the original has it.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

ROM_ORG EQU 0x386E      ; not-address: the ROM's blank stretch
STATE   EQU 21          ; not-address: z80tonex.STUB_PAGE_HI, the hooks' page
ATTRP   EQU 0x57        ; not-address: sprite attribute port
PATP    EQU 0x5B        ; not-address: sprite pattern port
PATPAGE EQU 40          ; not-address: the patterns' pages, 64 patterns each
SLOT3   EQU 11          ; not-address: the game's page at slot 3
SLOT2   EQU 10          ; not-address: the game's page at slot 2
WINDOW  EQU 0x4000      ; not-address: slot 2: a pattern page while a pattern is cut (the stack lies in slot 3)
STATEV  EQU 0x1800      ; not-address: the variables' place in the page STATE
CLS_ALL EQU 0x0DAF      ; not-address: the 48K ROM's CL-ALL
RECN    EQU 10          ; not-address: bytes of a record
; ---- the page STATE ----
PICS    EQU 0x1000      ; not-address: 110 pictures x 8: place in TILES, columns, rows, mirrored (8), x, y to add, kind, 0
TILES   EQU 0x1400      ; not-address: patterns of the pictures, 255: empty
FIRSTFREE EQU 0x14FF    ; not-address: the first pattern no picture uses
BUF     EQU 0x1500      ; not-address: 128 bytes: a pattern cut by a text
SHX     EQU 0x1600      ; not-address: 128 x: the sprites on show: x low
SHY     EQU 0x1680      ; not-address: y
SHA     EQU 0x1700      ; not-address: attribute 2
SHP     EQU 0x1780      ; not-address: pattern
VARS    EQU STATEV
S_AF    EQU VARS        ; not-address: the registers the copy leaves
S_BC    EQU VARS+2      ; not-address
S_DE    EQU VARS+4      ; not-address
S_HL    EQU VARS+6      ; not-address
S_IY    EQU VARS+8      ; not-address
V_R     EQU VARS+10     ; not-address
V_SPD   EQU VARS+11     ; not-address
V_N     EQU VARS+12     ; not-address: sprites written
V_LAST  EQU VARS+13     ; not-address: sprites on show
V_X     EQU VARS+14     ; not-address: 2 bytes
V_Y     EQU VARS+16     ; not-address
V_A2    EQU VARS+17     ; not-address
V_COLS  EQU VARS+18     ; not-address
V_FLIP  EQU VARS+19     ; not-address
V_T     EQU VARS+20     ; not-address
V_FREE  EQU VARS+21     ; not-address
V_RX    EQU VARS+22     ; not-address: the text's rectangle: x, pixels across, y, pixels down
V_RW    EQU VARS+23     ; not-address
V_RY    EQU VARS+24     ; not-address
V_RH    EQU VARS+25     ; not-address
V_FULL  EQU VARS+26     ; not-address: figures without a sprite or a pattern (never: the verifier reads it)

        MACRO RLESS less
        ld a,r
        ld c,a
        sub less
        xor c
        and 0x7F
        xor c
        ld r,a
        ENDM
        MACRO RBACK less
        ld a,(V_R)
        ld c,a
        sub (less) & 127
        xor c
        and 0x7F
        xor c                   ; bit 7 of R never counts
        ld r,a
        ENDM

        ORG ROM_ORG
; ---- JP e_box over LD IX,the last record: the box holds the bare scenery ------------------------------------------------------
e_box:  call .copy
        nextreg HW_NR_MMU0,STATE
        ld (S_HL),hl
        ld (S_DE),de
        ld (S_BC),bc
        ld (S_IY),iy
        push af
        pop hl
        ld (S_AF),hl
        nextreg HW_NR_MMU0,255
        ld ix,SITE_FIGURE_TABLE+12*RECN
        jp SITE_LOCAL_BOX_DRAW+4
.copy:  ld a,(SITE_LOCAL_BOX_FIRST)
        jp SITE_COPIER_ENTRY    ; its last JP is a RET now
; ---- JP e_show over the copy: the figures are drawn into the box -------------------------------------------------------------
e_show: nextreg HW_NR_MMU0,STATE
        ld a,r
        ld (V_R),a
        call show
        RBACK R_SHOW
        ld iy,(S_IY)
        ld de,(S_DE)
        ld hl,(S_AF)
        push hl
        pop af
        ld bc,(S_BC)
        ld hl,(S_HL)
        nextreg HW_NR_MMU0,255
        jp SITE_LOCAL_BOX_NEXT
R_SHOW  EQU 36
; ---- CALL e_row over INC E / LD D,0: E = the row just drawn -------------------------------------------------------------------
e_row:  inc e
        ld d,0
        push af
        ld a,r
        nextreg HW_NR_MMU0,STATE
        ld (V_R),a
        push bc
        push de
        push hl
        push ix
        call row
        pop ix
        pop hl
        pop de
        RBACK R_ROW
        pop bc
        nextreg HW_NR_MMU0,255
        pop af
        ret
R_ROW   EQU 9
; ---- CALL e_text over CALL print: HL = the two lines --------------------------------------------------------------------------
e_text: push af
        push bc
        push de
        push hl
        push ix
        ld a,r
        nextreg HW_NR_MMU0,STATE
        ld (V_R),a
        call text
        RBACK R_TEXT
        nextreg HW_NR_MMU0,255
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_PRINT
R_TEXT  EQU 17
; ---- in the ROM copy's CLS (CALL e_cls over CALL CL-ALL): BASIC, interrupts on: no page -----------------------------------------
e_cls:  push af
        push bc
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        ld a,r
        ld c,a
        sub R_CLS
        xor c
        and 0x7F
        xor c
        ld r,a
        pop bc
        pop af
        jp CLS_ALL
R_CLS   EQU 20
rom_end:

; ==== the page STATE ===========================================================================================================
        ORG 0x0000
show:   HLIB_SPEED_IN_ABC V_SPD
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld (V_N),a
        ld ix,SITE_FIGURE_TABLE+12*RECN
        ld b,13
.r:     push bc
        ld a,(ix+3)             ; the line where it is shown
        cp 0xC0                 ; not-address: 192 and over: not there
        call c,figure
        ld bc,-RECN
        add ix,bc
        pop bc
        djnz .r
        ld a,(V_N)              ; the sprites of the last picture beyond those written now go off
        ld c,a
        ld a,(V_LAST)
        sub c
        jr z,.z
        jr c,.z
        ld b,a
        xor a
.l:     out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .l
.z:     ld a,c
        ld (V_LAST),a
        ld a,(FIRSTFREE)
        ld (V_FREE),a
        ld a,(V_SPD)
        nextreg 0x07,a
        ret

; figure: IX = record
figure: ld d,a                  ; D = y
        ld a,(ix+2)
        srl a                   ; carry: half a cell more: the second picture
        rl e
        sub 0x20                ; not-address: its first column, below 0 left of the screen
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld (V_X),hl
        ld a,(ix+5)
        ld l,a
        ld a,e
        rra
        ld a,l
        adc a,a                 ; picture * 2 + half
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high PICS
        ld h,a
        ld a,(hl)
        ld (V_T),a
        inc l
        ld a,(hl)
        or a
        jp z,.none
        ld (V_COLS),a
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        ld (V_FLIP),a
        inc l
        ld e,(hl)               ; x to add
        inc l
        ld a,(hl)
        add a,d
        ld (V_Y),a
        inc l
        ld a,(hl)               ; kind: 0 hero, 1 guard, 2 sword, 3 thing, 4 a picture with paper
        cp 4
        ld d,0x60               ; the palette offsets * 16
        jr z,.pal
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a
        jr z,.hero
        cp 0x20
        jr c,.pal
        jr nz,.thing
        ld a,ixl                ; a sword is its owner's: record 1 the hero's, record 3 the guard's
        sub low (SITE_FIGURE_TABLE+RECN)
        jr z,.hero
        ld d,0x10
        jr .pal
.hero:  ld d,0                  ; black, but blue where the game gives his record blue ink: in the caves
        ld a,(ix+9)
        and 7
        dec a
        jr nz,.pal
        ld d,0x70
        jr .pal
.thing: ld a,(ix+9)             ; a thing has the ink of its record
        and 7
        ld d,0x20
        jr z,.pal
        ld d,0x50
        dec a
        jr z,.pal               ; blue
        ld d,0x30
        cp 2
        jr z,.pal               ; magenta
        ld d,0x40               ; yellow
.pal:   ld a,(V_FLIP)
        or d
        ld (V_A2),a
        ld hl,(V_X)
        ld d,0
        add hl,de
        ld a,h
        and 1
        ld h,a
        ld (V_X),hl
        push ix
.row:   ld a,(V_COLS)
        ld c,a
        ld a,(V_FLIP)
        or a
        ld a,(V_T)
        jr z,.t
        add a,c                 ; mirrored: the row's patterns from right to left
        dec a
.t:     ld ixl,a
        ld hl,(V_X)
.cell:  push bc
        ld c,ixl
        ld b,high TILES
        ld a,(bc)
        cp 255
        jr z,.empty
        ld c,a                  ; the pattern
        ld a,(V_N)
        cp 128
        jr nc,.full
        ld e,a
        inc a
        ld (V_N),a
        ld d,high SHX
        ld a,l
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,(V_Y)
        ld (de),a
        out (ATTRP),a
        inc d
        res 7,e
        ld a,(V_A2)
        or h
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,c
        ld (de),a
        srl a
        or 0xC0
        out (ATTRP),a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        out (ATTRP),a
.empty: ld a,(V_FLIP)
        or a
        jr z,.up
        dec ixl
        dec ixl
.up:    inc ixl
        ld bc,16
        add hl,bc
        pop bc
        dec c
        jr nz,.cell
        ld a,(V_COLS)
        ld hl,V_T
        add a,(hl)
        ld (hl),a
        ld hl,V_Y
        ld a,(hl)
        add a,16
        ld (hl),a
        djnz .row
        pop ix
        ret
.full:  pop bc
        pop ix
.none:  ld hl,V_FULL
        inc (hl)
        ret

; row: E = rows of the new room that are drawn (the panel's two among them)
row:    HLIB_SPEED_IN_ABC V_SPD
        ld a,e
        cp 24                   ; not-address: rows
        jr z,.last
        add a,a
        add a,a
        add a,a
        call top
        jr .out
.last:  ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        xor a
        ld (V_LAST),a
        ld a,16
        call top
.out:   ld a,(V_SPD)
        nextreg 0x07,a
        ret
; top: the sprites' window begins at line A
top:    nextreg 0x1C,0x02
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        nextreg 0x19,191
        ret
; the end page over the lady's window: the pair stands over the heart, and there the original's figures have turned its cells black
HEART   EQU 0x5886      ; not-address: the colours of row 4, columns 6 to 9
HROOM   EQU 7           ; not-address: the room
heart:  ld a,(SITE_ROOM_STATE)
        cp HROOM
        ret nz
        ld ix,SITE_FIGURE_TABLE
        ld b,13
.r:     push bc
        ld a,(ix+3)
        cp 40                   ; not-address: the line under row 4
        call c,.one
        ld bc,RECN
        add ix,bc
        pop bc
        djnz .r
        ret
.one:   ld e,a                  ; its first line; the picture's width and height
        ld l,(ix+5)
        ld h,0
        add hl,hl
        bit 0,(ix+2)
        jr z,.even
        inc l
.even:  add hl,hl
        add hl,hl
        ld bc,SITE_GFX_TABLE
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(hl)               ; bytes across
        inc hl
        ld a,(hl)
        add a,e
        cp 33                   ; not-address: row 4 begins at line 32
        ret c
        ld a,(ix+2)
        srl a
        sub 32+6                ; not-address: half cells to the left of the screen, the heart's first column
        ld e,a
.c:     ld a,e
        cp 4
        jr nc,.n
        ld hl,HEART
        add a,l
        ld l,a
        ld a,(hl)
        and 0xF8
        ld d,a
        ld a,(ix+9)
        and 7
        or d
        ld (hl),a
.n:     inc e
        djnz .c
        ret
; text: HL = length, then 0x16, row, column and characters, twice
text:   HLIB_SPEED_IN_ABC V_SPD
        ld b,(hl)
        inc hl
.l:     ld a,(hl)
        inc hl
        dec b
        cp 0x16                 ; not-address: AT
        jr z,.at
.next:  ld a,b
        or a
        jr nz,.l
        call heart
        ld a,(V_SPD)
        nextreg 0x07,a
        ret
.at:    ld a,(hl)               ; row
        inc hl
        add a,a
        add a,a
        add a,a
        ld (V_RY),a
        ld a,(hl)               ; column
        inc hl
        add a,a
        add a,a
        add a,a
        ld (V_RX),a
        dec b
        dec b
        push hl
        push bc
        ld c,0
.w:     ld a,b
        or a
        jr z,.e
        ld a,(hl)
        cp 0x16
        jr z,.e
        inc hl
        dec b
        ld a,c
        add a,8
        ld c,a
        jr .w
.e:     ld a,c
        ld (V_RW),a
        ld a,8
        ld (V_RH),a
        call clear
        pop bc
        pop hl
        jr .next

clear:  ld a,(V_LAST)
        or a
        ret z
        ld l,0
.s:     push hl
        call crossed
        call c,cut
        pop hl
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.s
        ret
; crossed: L = sprite: carry: the rectangle touches it. Keeps HL
crossed: ld h,high SHA
        bit 0,(hl)
        ret nz                  ; x 256 and up (carry clear)
        ld h,high SHY
        set 7,l
        ld a,(V_RY)
        ld c,a
        ld a,(hl)
        res 7,l
        sub 32
        sub c                   ; its first line in the rectangle
        ld c,a
        ld a,(V_RH)
        call .in
        ret nc
        ld h,high SHX
        ld a,(V_RX)
        ld c,a
        ld a,(hl)
        sub 32
        sub c
        ld c,a
        ld a,(V_RW)
; carry: C in 0 to A-1, or -15 to -1
.in:    ld b,a
        ld a,c
        cp b
        ret c
        cp -15
        ccf
        ret
; cut: L = sprite: it gets a pattern of its own without what lies in the rectangle
cut:    ld h,high SHP
        set 7,l
        ld a,(hl)
        ld c,a
        push hl
        call place
        ld de,BUF
        ld bc,128
        ldir
        nextreg HW_NR_MMU0+2,SLOT2
        pop hl
        push hl
        ld h,high SHY
        ld a,(V_RY)
        add a,32
        sub (hl)
        ld e,a                  ; the rectangle's first line in the sprite (may be below 0)
        res 7,l
        ld h,high SHX
        ld a,(V_RX)
        add a,32
        sub (hl)
        ld d,a                  ; its first column
        ld h,high SHA
        ld c,(hl)               ; bit 3: mirrored
        ld hl,BUF
        ld b,0                  ; line
.y:     ld a,b
        sub e
        push hl
        ld hl,V_RH
        cp (hl)
        pop hl
        jr c,.line
        ld a,8
        add a,l
        ld l,a
        jr .ny
.line:  push bc
        ld b,0                  ; pixel of the line
.x:     ld a,b
        bit 3,c
        jr z,.r
        xor 15
.r:     sub d
        push hl
        ld hl,V_RW
        cp (hl)
        pop hl
        jr nc,.keep
        ld a,(hl)
        bit 0,b
        jr nz,.low
        and 0x0F
        jr .put
.low:   and 0xF0
.put:   ld (hl),a
.keep:  bit 0,b
        jr z,.n
        inc l
.n:     inc b
        ld a,b
        cp 16
        jr nz,.x
        pop bc
.ny:    inc b
        ld a,b
        cp 16
        jr nz,.y
; a pattern for it: its own from the other line's cut, or a free one. Its bytes go to the pages too, for the next cut
        pop hl
        push hl
        ld h,high SHP
        set 7,l
        ld a,(FIRSTFREE)
        dec a
        cp (hl)
        ld a,(hl)
        jr c,.own
        ld a,(V_FREE)
        cp 128
        jr c,.free
        pop hl                  ; none left: the sprite goes off
        ld a,l
        and 127
        nextreg 0x34,a
        nextreg 0x38,0
        ld hl,V_FULL
        inc (hl)
        ret
.free:  ld (hl),a
        inc a
        ld (V_FREE),a
        dec a
.own:   push af
        ld c,a
        call place
        ex de,hl
        ld hl,BUF
        ld bc,128
        ldir
        nextreg HW_NR_MMU0+2,SLOT2
        pop af
        ld e,a
        srl a
        jr nc,.h
        or 0x80
.h:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,BUF
        ld bc,0x8000+PATP       ; not-address: 128 bytes to a port
        otir
        pop hl
        ld a,l
        and 127
        nextreg 0x34,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret
; place: A = C = pattern -> HL = its bytes, its page at slot 2
place:  rlca
        rlca
        and 1
        add a,PATPAGE
        nextreg HW_NR_MMU0+2,a
        ld a,c
        and 0x3F
        rrca
        ld l,0
        jr nc,.e
        ld l,0x80
.e:     and 0x1F
        add a,high WINDOW
        ld h,a
        ret
state_end:

; ---- start-up, called once by the loader stub --------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x15,0          ; sprites off while they are set up
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment
        nextreg 0x40,0
        ld hl,palette
        ld b,palette_end-palette
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE+1
        call .page
        nextreg HW_NR_MMU0+3,SLOT3
        nextreg 0x1C,0x02       ; the clip window: under the panel's two rows
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA, the higher number in front
        ret
.page:  nextreg HW_NR_MMU0+3,a
        ld hl,0x6000            ; not-address: address of slot 3
        ld a,32                 ; 8K: 64 patterns
        ld bc,PATP
.u:     otir
        dec a
        jr nz,.u
        ret
; one fixed colour a figure kind, RRRGGGBB: 0 clear, 1 the lines, 2 the body between them, 3 the outline, 4-15 the Spectrum's
; for painting
        MACRO KIND lines,body,edge
        db 0,lines,body,edge,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        KIND 0x00,0x00,0xB6          ; the hero and his sword: black, the outline as the light walls
        KIND 0xA0,0x00,0x00          ; the guard and his sword: dark red
        KIND 0x00,0x00,0xB6          ; things with the game's ink 0: black
        KIND 0xA2,0x00,0x00          ; ink 3: dark magenta
        KIND 0xB4,0x00,0x00          ; ink 6: dark yellow
        KIND 0x03,0x00,0x00          ; ink 1: bright blue
        KIND 0x00,0xB6,0xB6          ; the poster: black on dark white
        KIND 0x03,0x00,0x00          ; the hero and his sword in the caves: bright blue
palette_end:
setup_end:

        SAVEBIN "zorro_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "zorro_state.bin",0,state_end
        SAVEBIN "zorro_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

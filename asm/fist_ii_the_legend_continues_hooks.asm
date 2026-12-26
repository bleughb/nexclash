; Fist II - The Legend Continues (Melbourne House 1986, 128K): every moving picture as hardware sprites. Engine
; nexclash/fist_ii_the_legend_continues.py, facts games/fist_ii_the_legend_continues.md, sites docs/sites/ (game addresses are SITE_* names).
;
; 1. The game draws every figure with one call into a picture buffer, then copies the changed rectangle to the screen. h_pic notes the
;    figure and sends the drawing into the ROM: writes are lost; registers, R and time stay the original's (card patch.scratch-redirect).
; 2. At the game's own copy the noted figures become a sprite list, which the COPPER writes in one burst below the view (or at once when
;    the beam is there already): nothing waits for the beam, and interrupts, off 97 % of the time in this game, are not needed. New
;    patterns go only into slots neither the list on show nor the one waiting uses; the list's last move is a number in NextReg 0x7F,
;    by which the next one knows whether it was shown (card patch.display-atomic-switch).
; 3. Cells whose ink and paper are one colour hide a figure in the original: solid Layer 2 cells with the palette's priority bit, on a
;    ring of 32 map columns that scrolls with the game's copy. The option Clean scenery is data on the same ring (pages PG_OPT1/2).
; 4. The time account (debt): hooks book their cost in turns of 26 T; the scenery composer runs at 28 MHz and pays them back, and waits
;    out the rest of its own time at the game's speed.
; 5. The outline has the main colour of the background where the player stands (`ground`): a table by place and map column, made with the
;    build from the game's own maps, never a cell of the screen. It changes with a sprite list, below the view.
        DEVICE ZXSPECTRUMNEXT
ROM_ORG EQU 0x2800                              ; not-address: the alt ROM image's hook origin
HLIB_V_R EQU 0
PG_ENG  EQU 32                                  ; not-address: 8K page: state, slot tables, the pictures' records
PG_HID  EQU 33                                  ; not-address: 8K page: the hiding cells of every map column
CR_PG1  EQU 34                                  ; not-address: the option's two pages, empty in the default build
CR_PG2  EQU 35                                  ; not-address: the same
CR_L2   EQU 36                                  ; not-address: Layer 2, six 8K pages, run-time only
PG_PAT  EQU 42                                  ; not-address: the patterns, eight 8K pages of 64
CR_MMU  EQU 0x53                                ; not-address: slot 3's NextReg
CR_WIN  EQU 0x6000                              ; not-address: slot 3's address
CR_BACK EQU 11                                  ; not-address: the game's own page there
CS_L2   EQU CR_L2
CS_MMU  EQU CR_MMU
CS_WIN  EQU CR_WIN
; R of each hook as the original leaves it (hooklib.r_check), and the waits, both set from measurements
D_PIC   EQU 118
D_RECT  EQU 119
D_FULL  EQU 118
D_COL   EQU 85
D_DARK  EQU 118
D_PREP  EQU 119
D_STEP  EQU 84
D_END   EQU 118
D_ROW   EQU 101
COL_W   EQU 195                                 ; not-address: turns of 46 T after a fast column of cells
WAIT_R  EQU 3788                                ; not-address: turns of 26 T that end a scroll step
WAIT_L  EQU WAIT_R
PREP_T  EQU 125                                 ; not-address: turns of 26 T a new column of the layer costs
PIC_T   EQU 20                                  ; not-address: the same, a noted figure
COM_T   EQU 171                                 ; not-address: the same, a sprite list (and 5 a sprite, 15 a pattern); 100 of it: the wait states of 28 MHz
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/clean_scenery_setup.asm"
        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"
E_R     EQU 0                                   ; 0-2 HLIB_V_R
E_GEN   EQU 4                                   ; the number of the last list, 1-127
E_PEND  EQU 5                                   ; the list the Copper has not acknowledged yet, 0 = none
E_NPEND EQU 6                                   ; sprites in it
E_NSHOW EQU 7                                   ; sprites on show
E_ROT   EQU 8                                   ; where the search for a free slot goes on
E_N     EQU 9                                   ; sprites so far
E_X     EQU 10
E_Y     EQU 12
E_FL    EQU 14
E_PAL   EQU 15                                  ; palette offset << 4
E_W     EQU 16
E_H     EQU 17
E_LAY   EQU 18
E_LOST  EQU 19                                  ; sprites left out: no slot free (must stay 0)
E_UP    EQU 20                                  ; patterns loaded (for the measurement)
E_WHOLE EQU 23                                  ; 1: the list also opens the sprite window
E_UPC   EQU 21                                  ; patterns loaded for this list
E_LATE  EQU 22                                  ; lists replaced before the Copper showed them
E_DEBT  EQU 24                                  ; the time account, turns of 26 T (word)
E_SPD   EQU 26                                  ; the caller's speed, in h_row and h_col
E_RSV   EQU 27                                  ; R, in h_row
E_DARK  EQU 28                                  ; 1: the view is black (game over, the end) until a place is painted
E_GND   EQU 29                                  ; the outline's colour for this part of the place (the page holds the first)
E_GSHW  EQU 30                                  ; the one on show
E_GPND  EQU 31                                  ; the one in the list that waits
E_AREA  EQU 32                                  ; the place on the screen
E_NEW   EQU 33                                  ; 1: a new place, the colour holds at once, dead zone or not
STATE   EQU 0x40                                ; 12 figures of 8 bytes: picture, flags, X (word), Y, noted, layer, palette
NEWF    EQU 0xA0
MARK    EQU 0x100                               ; a slot: bit 0 on show, bit 1 in the list that waits
SPATL   EQU 0x180
SPATH   EQU 0x200
PATS    EQU 0x300                               ; not-address: state page offset; a pattern's slot, 0xFF = none (two pages)
PICS    EQU 0x800                               ; the pictures (build time): words, then records
GROUND  EQU 0x1200                              ; page PG_HID: a word a place -> its columns: their number, a byte each (0-15, bit 7: near a border)
GPAL    EQU 0x1F00                              ; page PG_HID: the outline's colour of each of the 16
OUTL    EQU 3                                   ; the outline's entry in each figure's palette: the only one written while the game runs
COPL    EQU 184                                 ; the Copper's line: the first below the view
COPE    EQU 304                                 ; from COPL to here the list may run at once

        MACRO E_IN
        nextreg 0x50,PG_ENG
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ENDM
        MACRO E_OUT delta
        HLIB_SPEED_OUT_SP
        ld a,delta
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ENDM

; B779 CALL BC18 (HL = the picture, DE = the buffer, B = x, C = y): the word above the return address is the game's place in its object
; table, just after this object's word.
h_pic:  E_IN
        ld hl,12
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)                               ; DE = the object
        call index
        ld c,a                                  ; its number
        add a,a
        add a,a
        add a,a
        add a,NEWF
        ld l,a
        ld h,0
        inc de
        ld a,(de)
        ld (hl),a                               ; picture
        dec de
        inc l
        ld a,(de)
        and 0x81
        ld (hl),a                               ; flags
        inc de
        inc de
        inc l
        push hl
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)                               ; Y
        ex af,af'
        ld a,l
        add a,18
        ld l,a
        ld a,(hl)                               ; layer (an object lies inside one 256-byte page)
        ex de,hl
        add hl,hl
        ld de,-128
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e                               ; X in sprite pixels
        inc l
        ld (hl),d
        inc l
        ex af,af'
        sub 48
        ld (hl),a
        inc l
        ld (hl),1
        inc l
        ex af,af'
        ld (hl),a
        inc l
        ld a,c
        cp 2
        jr c,.pl                                ; the player
        cp 4
        jr nc,.ot
        ld a,(SITE_LOCAL_KIND)                  ; the opponent's kind, 0-4
        and 7
        inc a
        jr .pl1
.pl:    xor a
.pl1:   swapnib
        ld (hl),a
        jr .out
.ot:    cp 6
        ld a,0x60                               ; ground shadows
        jr c,.pl2
        ld a,0x70                               ; stars, animals
.pl2:   ld (hl),a
.out:   ld b,PIC_T
        call book
        E_OUT D_PIC
        ld de,0
        jp SITE_PLOTTER_ENTRY

; DE = object -> A = 0-10 (0xFF00 + 23 n), 11 (0x7960)
index:  ld a,d
        inc a
        ld a,11
        ret nz
        ld a,e
        ld b,0xFF
.l:     inc b
        sub 23
        jr nc,.l
        ld a,b
        ret

; the copies: B6AE, C315, C5CB (CALL BE4F), C31A, C5D0 (CALL BDEF)
h_rect: E_IN
        ld a,(SITE_LOCAL_SCROLL_FLAG)           ; 1: inside a scroll step, the screen comes later
        or a
        call z,commit
        E_OUT D_RECT
        jp SITE_COPIER_ENTRY
h_rects: E_IN
        call commits
        E_OUT D_RECT
        jp SITE_COPIER_ENTRY
h_low:  E_IN
        call commits
        E_OUT D_RECT
        jp SITE_LOCAL_COPY_LOW

; inside a scroll step, after its HALT: the step's own wait takes the time, not the account
commits: ld hl,(E_DEBT)
        push hl
        call commit
        pop hl
        ld (E_DEBT),hl
        ret

; The noted figures become the figures on show; one whose object has ended goes. AF, BC, DE, HL, AF' lost.
commit:
        ld a,(E_DARK)                           ; the game draws its restart unseen, black on black
        or a
        ret nz
        ld hl,NEWF + 5
        ld c,0                                  ; C: anything new
        ld b,12
.g:     ld a,(hl)
        or a
        jr z,.old
        ld (hl),0
        ld c,1
        push hl
        push bc
        ld a,l
        sub 5
        ld l,a
        sub NEWF - STATE
        ld e,a
        ld d,h
        ld bc,8
        ldir
        pop bc
        pop hl
        jr .nx
.old:   push hl
        ld a,l
        sub NEWF - STATE + 5
        ld l,a
        ld a,(hl)
        or a
        jr z,.nx1
        ex de,hl
        ld a,12
        sub b
        call adr                                ; HL = the object
        ld a,(hl)
        and 2
        jr z,.nx1
        inc hl
        ld a,(hl)
        or a
        jr nz,.nx1
        ld (de),a                               ; ended, and its place is being copied now
        ld c,1
.nx1:   pop hl
.nx:    ld a,l
        add a,8
        ld l,a
        djnz .g
        ld a,c
        or a
        ret z
        call ground
; the list
build:  ld bc,HW_PORT_NEXT_REG_SELECT           ; not while the Copper is at work (line COPL and the next)
.b:     ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rra
        dec b
        jr c,.go
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        dec b
        sub COPL
        cp 2
        jr c,.b
.go:    nextreg 0x62,0                          ; Copper stopped
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        ld hl,E_PEND
        ld d,(hl)
        ld e,1                                  ; E: which marks stay
        ld b,128
        ld hl,MARK
        inc d
        dec d
        jr z,.keep                              ; none waited
        cp d
        jr nz,.late
.fired: ld a,(hl)                               ; it is on show now
        rrca
        and 1
        ld (hl),a
        inc l
        djnz .fired
        ld a,(E_NPEND)
        ld (E_NSHOW),a
        ld a,(E_GPND)
        ld (E_GSHW),a
        jr .mk
.late:  ld a,(E_LATE)
        inc a
        ld (E_LATE),a
        ld a,(E_NPEND)                          ; never shown: its sprites may not stay behind either
.keep:  ld a,(hl)
        and e
        ld (hl),a
        inc l
        djnz .keep
.mk:    xor a
        ld (E_N),a
        nextreg 0x61,a
        nextreg 0x62,a
        nextreg 0x63,0x80                       ; WAIT line COPL
        nextreg 0x63,COPL
        nextreg 0x63,0x34                       ; sprite 0
        nextreg 0x63,a
        ld (E_LAY),a
.lay:   ld de,order
.f:     ld a,(de)
        inc de
        or a
        jr z,.nl
        ld l,a
        ld h,0
        ld a,(hl)                               ; picture
        or a
        jr z,.f
        ld c,a
        ld a,l
        add a,6
        ld l,a
        ld a,(E_LAY)
        cp (hl)
        jr nz,.f
        inc l
        ld a,(hl)
        ld (E_PAL),a
        ld a,l
        sub 6
        ld l,a
        ld a,(hl)
        ld (E_FL),a
        inc l
        ld a,(hl)
        ld (E_X),a
        inc l
        ld a,(hl)
        ld (E_X + 1),a
        inc l
        ld a,(hl)
        ld (E_Y),a
        push de
        call figure
        pop de
        jr .f
.nl:    ld a,(E_LAY)
        inc a
        ld (E_LAY),a
        cp 3
        jr nz,.lay
        ld a,(E_N)                              ; the sprites of before that are not used now
        ld c,a
        ld a,(E_NSHOW)
        sub c
        jr c,.end
        jr z,.end
        ld b,a
.h:     nextreg 0x63,0x78
        nextreg 0x63,0
        djnz .h
.end:   ld a,(E_GEN)
        inc a
        and 0x7F
        jr nz,.g1
        inc a
.g1:    ld (E_GEN),a
        ld (E_PEND),a
        ld a,(E_WHOLE)
        or a
        jr z,.nw
        xor a
        ld (E_WHOLE),a
        push bc
        ld hl,whole
        ld b,10
.wl:    ld a,(hl)
        inc hl
        nextreg 0x63,a
        djnz .wl
        pop bc
.nw:    ld a,(E_GND)                            ; another colour of the outline: with this list (a list that was replaced never counts)
        ld (E_GPND),a
        ld hl,E_GSHW
        cp (hl)
        jr z,.gs
        ld d,a
        ld e,OUTL
        ld b,8
.gl:    nextreg 0x63,0x40
        ld a,e
        nextreg 0x63,a
        add a,16
        ld e,a
        nextreg 0x63,0x41
        ld a,d
        nextreg 0x63,a
        djnz .gl
.gs:    ld a,(E_GEN)
        nextreg 0x63,0x7F                       ; the acknowledgement
        nextreg 0x63,a
        nextreg 0x63,0xFF                       ; HALT
        nextreg 0x63,0xFF
        ld a,c
        ld (E_NPEND),a
        ld b,a                                  ; what this list cost: 71 turns, 5 a sprite, 15 a pattern
        add a,a
        add a,a
        add a,b
        ld b,a
        call book
        ld a,(E_UPC)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,a
        sub b
        ld b,a
        call book
        ld b,COM_T
        call book
        xor a
        ld (E_UPC),a
        ld bc,HW_PORT_NEXT_REG_SELECT           ; the beam below the view already (a scroll step's copy is): at once
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rra
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        jr c,.hi
        cp COPL
        jr nc,.now
        jr .arm
.hi:    cp COPE - 256
        jr nc,.arm
.now:   nextreg 0x61,0
        nextreg 0x62,0
        nextreg 0x63,0                          ; no wait
        nextreg 0x63,0
.arm:   nextreg 0x62,0x40                       ; once from the start
        ret

; The outline's colour: by the place and the map column under the player's middle, from the table. Near a border the colour stays as it is
; (no change to and fro). Page PG_ENG in slot 0. AF, BC, DE, HL lost
ground: ld a,(STATE)
        or a
        ret z                                   ; no player
        ld a,(SITE_ROOM_STATE)
        ld hl,E_AREA
        cp (hl)
        ret nz                                  ; the last step before a new place: the old one is still on the screen
        ld hl,(STATE + 2)
        ld de,-16                               ; 32 of the sprite's origin, 16 to his middle
        add hl,de
        ld b,5
.x:     add hl,hl
        djnz .x
        ld c,h                                  ; the screen column (0 = -1)
        dec c
        ld a,(SITE_LOCAL_VIEW_LEFT)
        add a,c
        bit 7,c
        jr z,.p
        jr c,.p
        xor a                                   ; left of the map
.p:     ld c,a
        ld a,(SITE_ROOM_STATE)
        nextreg 0x50,PG_HID
        add a,a
        ld l,a
        ld h,high GROUND
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,c
        cp (hl)
        jr c,.in
        ld a,(hl)
        dec a
.in:    inc hl
        add hl,a
        ld c,(hl)
        ld a,c
        and 15
        ld l,a
        ld h,high GPAL
        ld b,(hl)
        nextreg 0x50,PG_ENG
        ld hl,E_NEW
        ld a,(hl)
        or a
        jr nz,.set
        bit 7,c
        ret nz
.set:   ld (hl),0
        ld a,b
        ld (E_GND),a
        ret

; A = 0-11 -> HL = the object's address; BC, DE kept
adr:    ld hl,SITE_LOCAL_OBJECT_EXTRA
        cp 11
        ret z
        push bc
        ld b,a
        ld a,-23
        inc b
.l:     add a,23
        djnz .l
        ld l,a
        ld h,0xFF
        pop bc
        ret
whole:  DB 0x1C,2,0x19,8,0x19,247,0x19,24,0x19,183
order:  DB STATE,STATE+8,STATE+16,STATE+24,STATE+32,STATE+40,STATE+48,STATE+56,STATE+88,STATE+64,STATE+72,STATE+80,0

; C = picture, E_X, E_Y, E_FL, E_PAL -> its sprites into the list
figure: ld a,c
        dec a
        add a,a
        ld l,a
        ld h,high PICS
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld b,(hl)                               ; cells
        inc hl
        ld a,(hl)
        ld (E_W),a                              ; width - 16, height - 16 (for the mirrored ones)
        inc hl
        ld a,(hl)
        ld (E_H),a
        inc hl
        inc b
        dec b
        ret z
.c:     push bc
        ld c,(hl)                               ; dx
        inc hl
        ld b,(hl)                               ; dy
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; pattern
        inc hl
        push hl
        ld a,(E_FL)
        rrca
        jr nc,.nm
        ld a,(E_W)
        sub c
        ld c,a
.nm:    ld a,(E_FL)
        rla
        jr nc,.nv
        ld a,(E_H)
        sub b
        ld b,a
.nv:    ld a,(E_Y)
        add a,b
        ld b,a                                  ; screen line + 32
        sub 40                                  ; 24 + 32 - 16
        cp 176
        jr nc,.skip
        ld a,c                                  ; X + dx, signed
        ld l,a
        rla
        sbc a,a
        ld h,a
        push de
        ld de,(E_X)
        add hl,de
        ld de,24                                ; 8 + 32 - 16
        or a
        sbc hl,de
        pop de
        ld a,h
        or a
        jr nz,.skip
        ld a,l                                  ; 0-255: at least one pixel in the view
        add a,24
        ld c,a
        ld a,0
        adc a,a
        push af                                 ; X bit 8
        push bc
        call slot                               ; A = its slot, NC = none free
        pop bc
        jr nc,.none
        ld e,a
        ld a,(E_N)
        cp 127
        jr nc,.none
        inc a
        ld (E_N),a
        nextreg 0x63,0x35
        ld a,c
        nextreg 0x63,a
        nextreg 0x63,0x36
        ld a,b
        nextreg 0x63,a
        ld a,(E_FL)                             ; mirror bits: 3 X, 2 Y
        ld d,a
        and 1
        add a,a
        rl d
        adc a,0
        add a,a
        add a,a
        ld d,a
        ld a,(E_PAL)
        or d
        ld d,a
        pop af
        or d
        nextreg 0x63,0x37
        nextreg 0x63,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x63,0x38
        nextreg 0x63,a
        ld a,e
        rrca
        rrca
        and 0x40
        or 0x80                                 ; 4 bits a pixel, the slot's lowest bit
        nextreg 0x63,0x79
        nextreg 0x63,a
.skip:  pop hl
        pop bc
        dec b
        jp nz,.c
        ret
.none:  pop af
        ld a,(E_LOST)
        inc a
        ld (E_LOST),a
        jr .skip

; DE = pattern -> A = its slot (CY), loaded if it was not there; NC = all taken
slot:   ld hl,PATS
        add hl,de
        ld a,(hl)
        inc a
        jr z,.load
        dec a
        ld l,a
        ld h,high MARK
        set 1,(hl)
        scf
        ret
.load:  push hl
        ld a,(E_ROT)
        ld l,a
        ld h,high MARK
        ld b,128
.s:     res 7,l
        ld a,(hl)
        or a
        jr z,.free
        inc l
        djnz .s
        pop hl
        or a
        ret
.free:  ld (hl),2
        ld c,l                                  ; C = the slot
        ld a,l
        inc a
        ld (E_ROT),a
        ld a,c
        add a,low SPATL
        ld l,a
        ld h,high SPATL
        ld b,(hl)
        ld (hl),e                               ; the slot's new pattern; B = the old one's low byte
        ld l,c
        ld h,high SPATH
        ld a,(hl)
        ld (hl),d
        cp 0xFF
        jr z,.was                               ; the slot was empty
        push hl
        ld l,b
        ld h,high PATS
        add a,h
        ld h,a
        ld (hl),0xFF
        pop hl
.was:   pop hl
        ld (hl),c
        push bc
        ld a,(E_UP)
        inc a
        ld (E_UP),a
        ld a,(E_UPC)
        inc a
        ld (E_UPC),a
        ld a,c
        rrca                                    ; slot >> 1, its lowest bit to bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e                                  ; page = pattern / 64, place = pattern % 64 * 128
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        add a,a
        add a,a
        or b
        add a,PG_PAT
        nextreg 0x53,a
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        set 6,h
        set 5,h
        ld bc,0x805B                            ; not-address: 128 bytes to the pattern port
        otir
        nextreg 0x53,11
        pop bc
        ld a,c
        scf
        ret
; The scrolling layer: Layer 2 as a ring of 32 map columns under the sprites (lib/clean_scenery_ring.asm). Two things live on it: the
; cells that hide figures in the original (ink and paper of one colour), as solid colours with the palette's priority bit, so over
; the sprites; and, with the option, the colours of Clean scenery (page CR_PG1/2 empty without it).
CR_CODES EQU SITE_MAP_CELLS
CR_COL0 EQU 1
CR_COLS EQU 30
CR_ROW0 EQU 3
CR_ROWS EQU 20
LEFT    EQU SITE_LOCAL_VIEW_LEFT
AREA    EQU SITE_ROOM_STATE
V_AREA  EQU 5                                   ; page CR_PG1: the area on show
V_HC    EQU 14                                  ; the map column being drawn
V_RX    EQU 15                                  ; the ring's column hide draws in
        INCLUDE "lib/clean_scenery_ring.asm"
        MACRO H_IN
        nextreg 0x50,CR_PG1
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ENDM
        MACRO H_OUT delta
        HLIB_SPEED_OUT_SP
        ld a,delta
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ENDM

; 69D5 CALL B130: a new place. The original paints 30 columns from left to right over the old picture (h_col): the old figures and the
; old layer go column by column with it. Then the new ring, and all figures off.
e_full: call SITE_SCREEN_CLEAR
        H_IN
        ld a,(LEFT)
        ld (V_HC),a
        ld c,a
        ld a,(AREA)
        ld (V_AREA),a
        call cr_view                            ; the option's colours (none without it), the scroll
        ld b,CR_COLS
.h:     push bc
        ld a,(V_HC)
        ld c,a
        inc a
        ld (V_HC),a
        ld a,c
        ld (V_RX),a
        ld a,(V_AREA)
        call hide
        pop bc
        djnz .h
        nextreg 0x50,PG_ENG
        call sprites_off
        xor a
        ld (E_DARK),a
        inc a
        ld (E_NEW),a
        ld a,(AREA)
        ld (E_AREA),a
        nextreg 0x50,CR_PG1
        nextreg 0x1C,1                          ; Layer 2 is whole again
        nextreg 0x18,8
        nextreg 0x18,247
        nextreg 0x18,24
        nextreg 0x18,183
        nextreg 0x69,0x80
        H_OUT D_FULL
        ret

; B19B CALL C33C: a column of the new place is painted (0xC376: its screen column): figures and layer are cut up to its right edge.
h_col:  E_IN
        ld a,(SITE_LOCAL_COLUMN_X)
        inc a
        add a,a
        add a,a
        add a,a                                 ; its right edge + 1 (256: all)
        ld b,a
        jr nz,.w
        dec b
.w:     nextreg 0x1C,1
        ld a,b
        nextreg 0x18,a
        nextreg 0x18,247
        nextreg 0x18,24
        nextreg 0x18,183
        nextreg 0x1C,2
        nextreg 0x19,a
        nextreg 0x19,247
        nextreg 0x19,24
        nextreg 0x19,183
        pop af                                  ; the caller's speed, on top of the stack
        push af
        ld (E_SPD),a
        E_OUT D_COL
        jp colfast

; A534 LD HL,5860: all colours of the view to black: figures and layer go with them.
h_dark: E_IN
        nextreg 0x69,0
        call sprites_off
        ld a,1
        ld (E_DARK),a
        E_OUT D_DARK
        ld hl,0x5860                            ; not-address: the original instruction, colour row 3 of the view
        ret

; page PG_ENG: no figure on show from the Copper's next line on; the sprite window whole again with it
sprites_off:
        ld hl,STATE
        ld de,8
        ld b,12
        xor a
.l:     ld (hl),a
        add hl,de
        djnz .l
        ld hl,NEWF + 5
        ld b,12
.n:     ld (hl),0
        add hl,de
        djnz .n
        ld a,1
        ld (E_WHOLE),a
        jp build

; A = the area, C = a map column: the hiding runs of that column into the ring's column V_RX. Page CR_PG1 in slot 0 on return.
hide:   ld b,a
        ld a,(V_RX)
        and 31
        add a,a
        add a,a
        add a,a
        push af                                 ; x in the ring
        ld a,b
        nextreg 0x50,PG_HID
        add a,a
        ld l,a
        ld h,0
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or h
        jr z,.no
        ld a,c
        cp (hl)
        jr nc,.no
        inc hl
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jr z,.no
        pop af
        ld c,a
        ld b,(hl)
        inc hl
.run:   push bc
        ld a,(hl)                               ; screen row
        inc hl
        ld b,(hl)                               ; rows
        inc hl
        ld e,(hl)                               ; colour
        inc hl
        push hl
        ld d,a
.row:   push bc
        ld a,d
        rrca
        rrca
        and 7
        add a,CR_L2
        nextreg CR_MMU,a
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        add a,high CR_WIN
        ld h,a
        ld l,c
        ld a,e
        ld b,8
.ln:    ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        ld l,c
        inc h
        djnz .ln
        inc d
        pop bc
        djnz .row
        pop hl
        pop bc
        djnz .run
        nextreg CR_MMU,CR_BACK
.none:  nextreg 0x50,CR_PG1
        ret
.no:    pop af
        jr .none

; C201 / C23D: the new column of a scroll step, drawn while it is outside the window
        MACRO PREP plus, on, back
        H_IN
        ld a,(LEFT)
        add a,plus
        ld (V_HC),a
        ld (V_RX),a
        ld c,a
        ld hl,AREA                              ; the game's last step before a new place counts in the new place's columns:
        ld a,(V_AREA)                           ; the old ring goes one column on, the new place's column comes in
        cp (hl)
        ld a,c
        jr z,.same
        ld a,(CR_COL)
        add a,on
        ld (V_RX),a
        or 0xE0                                 ; no map is so wide: the column is cleared, no entry drawn
.same:  call cr_column
        ld a,(V_HC)
        ld c,a
        ld a,(AREA)
        call hide
        ld b,PREP_T
        nextreg 0x50,PG_ENG
        call book
        nextreg 0x50,CR_PG1
        H_OUT D_PREP
        jp back
        ENDM
e_prepr: PREP CR_COLS - 1,CR_COLS,SITE_LOCAL_STEP_RIGHT_BODY
e_prepl: PREP 0,-1,SITE_LOCAL_STEP_LEFT_BODY

; C2C3 / C575 (after the game's HALT): in the blank, the scroll with the game's own copy; the copy at 28 MHz
        MACRO STEP halt, on, back
        nextreg 0x50,CR_PG1
        HLIB_R_IN
        HLIB_SPEED_IN CR_SPD
        push hl
        push de
        xor a
        ld (CR_WAITED),a
        ld a,(halt)
        cp 0x76
        call nz,blank
        ld hl,AREA
        ld a,(V_AREA)
        cp (hl)
        ld a,(LEFT)
        jr z,.same
        ld a,(CR_COL)                           ; the last step before a new place (PREP)
        add a,on
.same:  ld (CR_COL),a
        call cr_scroll
        ld a,D_STEP
        call hlib_r_set
        pop de
        pop hl
        ld bc,0
        HLIB_R_OUT
        nextreg 0x50,0xFF
        jp back
        ENDM
e_stepr: STEP SITE_LOCAL_STEP_RIGHT_HALT,1,SITE_LOCAL_STEP_RIGHT_COPY
e_stepl: STEP SITE_LOCAL_STEP_LEFT_HALT,-1,SITE_LOCAL_STEP_LEFT_COPY

blank:  call line
        ld e,a
        ld a,d
        or a
        jr nz,.w
        ld a,e
        cp 184
        jr c,.w
        cp 251
        ret c
.w:     ld hl,184
        or a
        sbc hl,de
        jr nc,.p
        ld de,311
        add hl,de
.p:     ld a,l
        ld (CR_WAITED),a
.l:     call line
        ld e,a
        ld a,d
        or a
        jr nz,.l
        ld a,e
        cp 184
        jr c,.l
        cp 251
        jr nc,.l
        ret
line:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld d,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ret

; C31D / C5D3: the step is on the screen; the time won is waited out
        MACRO STEPEND wait, back
        nextreg 0x50,CR_PG1
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_OUT CR_SPD
        ld a,(CR_WAITED)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        ld hl,wait
        or a
        sbc hl,de
        jr c,.nw
.w:     dec hl
        ld a,h
        or l
        jr nz,.w
.nw:    ld a,D_END
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ld a,0
        ld b,0x32
        jp back
        ENDM
e_endr: STEPEND WAIT_R,SITE_LOCAL_STEP_RIGHT_GO
e_endl: STEPEND WAIT_L,SITE_LOCAL_STEP_LEFT_GO
; The time account: what the hooks cost, in turns of 26 T at 3.5 MHz, paid back by the scenery composer (0xB8FD, a row of cells), which
; runs at 28 MHz and waits out what is left of its own time. Its variables are in the
; state page: this code lies in the alternate ROM, where a write is lost.
; B8E0 CALL B8FD
h_row:  push hl
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x50,PG_ENG
        ld (E_SPD),a
        nextreg 0x50,0xFF
        nextreg 0x07,3
        pop bc
        pop hl
        call SITE_LOCAL_COMPOSE_CELLS
        nextreg 0x50,PG_ENG
        ld a,r
        ld (E_RSV),a
        ld a,(SITE_LOCAL_CELLS_WIDE)
        cp 31
        jr c,.w
        ld a,30
.w:     add a,a
        ld hl,rowt
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the row's time left, HL = the debt
        ld hl,(E_DEBT)
        or a
        sbc hl,de
        jr nc,.all                              ; all of it goes into the account
        ex de,hl                                ; the rest is waited out: -HL turns
        ld hl,0
        ld (E_DEBT),hl
        or a                                    ; (a carry here made one turn into 65,536)
        sbc hl,de
        ld a,(E_SPD)
        nextreg 0x07,a
.l:     dec hl
        ld a,h
        or l
        jr nz,.l
        jr .r
.all:   ld (E_DEBT),hl
        ld a,(E_SPD)
        nextreg 0x07,a
.r:     ld a,(E_RSV)
        ld l,a
        add a,D_ROW
        xor l
        and 0x7F
        xor l
        ld r,a
        nextreg 0x50,0xFF
        ret
; B = turns: into the account. Page PG_ENG in slot 0. AF, HL lost
book:   ld hl,(E_DEBT)
        ld a,l
        add a,b
        ld l,a
        jr nc,.n
        inc h
.n:     ld (E_DEBT),hl
        ret
rowt:                                           ; a row of 0-30 cells: turns of 26 T that 28 MHz leaves over
        DW 1,16,36,55,75,94,114,133,153,172,192,211,230,250,269,289,308,328,347,367,386,406,425,445,464,484,503,523,542,562,581
; B19B's column of cells (0xC33C) at 28 MHz, the time beyond h_col's own waited out. A, B as the caller set them
colfast: nextreg 0x07,3
        call SITE_LOCAL_COLUMN_CELLS
        push af
        nextreg 0x50,PG_ENG
        ld a,(E_SPD)
        nextreg 0x50,0xFF
        nextreg 0x07,a
        push bc
        ld b,COL_W
.l:     push hl
        pop hl
        nop
        nop
        nop
        djnz .l
        pop bc
        pop af
        ret
rom_end:
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  CS_SETUP pals, 6, 184
        nextreg 0x1C,1
        nextreg 0x18,8
        nextreg 0x18,247
        nextreg 0x18,24
        nextreg 0x18,183
        nextreg 0x43,0x10
        nextreg 0x40,16                         ; the cells over the sprites: black, bright blue, white, yellow, with the priority bit
        ld hl,hpal
        ld b,8
.hp:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .hp
        nextreg 0x62,0
        nextreg 0x7F,0
        nextreg 0x15,0x01                       ; sprites on, over Layer 2 over the ULA; inside the picture only
        nextreg 0x4B,0                          ; colour 0 of a pattern is see-through
        nextreg 0x1C,2
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,24
        nextreg 0x19,183
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld hl,spal
        ld b,8
        ld c,1
.p:     ld a,c
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        push hl                                 ; entries 4-15 of each figure: free for painting
        push bc
        ld hl,ppal
        ld b,12
.pp:    ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .pp
        pop bc
        pop hl
        ld a,c
        add a,16
        ld c,a
        djnz .p
        nextreg 0x43,0xA0                       ; palette writes go to the sprites from here on (the outline, by the Copper), one entry each
        ret
hpal:   DB 0x00,0x80, 0x03,0x81, 0xFF,0x81, 0xFC,0x80
pals:   DB 0xE3,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
        DB 0xE3,0xB4,0x16,0x14,0xA2,0xA0,0x02,0x00,0xFF,0xFC,0x1F,0x1C,0xE7,0xE0,0x03,0x00
; black line, body, outline: player, the last opponent, kinds 1-4, shadows, stars and animals
ppal:   DB 0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0xE7,0x1C,0x1F,0xFC
spal:   DB 0,0xB6,0xB6, 0,0xFF,0xB6, 0,0xFC,0xB6, 0,0x1F,0xB6, 0,0xE0,0xB6, 0,0x03,0xB6, 0,0,0, 0,0xFF,0xB6
setup_end:
        SAVEBIN "fist2_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "fist2_setup.bin",0xD000,setup_end-0xD000; not-address: the loader stub's setup origin

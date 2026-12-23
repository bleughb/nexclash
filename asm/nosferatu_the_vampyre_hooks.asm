; Nosferatu the Vampyre (Piranha 1986) - people, beasts and things as hardware sprites over the game's own rooms.
; Engine nexclash/nosferatu_the_vampyre.py, facts games/nosferatu_the_vampyre.md, sites docs/sites/nosferatu_the_vampyre.json
; (SITE_* names; card patch.scenery-edge-masks).
;
; The game draws a box of the room again for everything that moves: floor and walls, then all nodes (pictures) back to
; front into a buffer, then the box to the screen. The build empties the pictures of people, beasts and things in the
; game's memory, so the screen always holds the room without them, in the game's own time. Hooks:
;   e_box    the finished box's CALL of the copier: the copier runs at 28 MHz; every figure whose node touches the box is made
;            anew: its picture (ready 16 x 16 patterns, both ways round) less what the scenery nodes AFTER it in the game's
;            drawing order cover (their masks, ready in four shifts). The order of the sprites is the order of the nodes. The
;            rest of the copier's own time is waited for on the video line; time over is kept as a debt.
;   e_irq    the frame interrupt: the new sprites are switched all together, above the picture. If it comes inside a hook the
;            game's handler (a tune on the beeper) runs at the game's speed and its time does not count for the hook.
;   e_black  the room's colours are about to turn black: all figures forgotten. While the next room is built each strip's
;            time makes one figure.
;   e_colour the room's colours, row by row from the top: figures on when ink and paper differ (a dark room without a lamp shows
;            none), else off, at the moment the writing gets past the beam, so that a figure is seen with its cells and never
;            without; e_row the rows below the first 15 the same. Not past it in this picture: when the beam is out of it.
;   e_wipe   a text page clears the screen: the sprites go row by row with it (the clip window).
;   e_icon   the thing in a hand on the panel: its picture is put back for the drawing.
; One fixed colour a figure kind (figpal), never read from the screen.
; Code: alternative ROM image 1 (the game reads only the font of the ROM and runs none of it); no variable there. The state page
; STATE is at slot 0 inside a hook only, the pages of patterns and masks at slot 6: the interrupt handler uses neither.
; R (the game's random numbers) is handed back as the original leaves it.
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
GAME6     EQU 0                                 ; not-address: the game's page at slot 6
MARK      EQU 0x5A                              ; not-address: byte 0 of the state page (the ROM has 0xF3)

; the state page
V_SP7     EQU 0x0010                            ; not-address: the caller's speed
V_CUR     EQU 0x0011                            ; not-address: the speed the interrupt goes back to
V_BC      EQU 0x0012                            ; not-address: 2 bytes: BC at the entry
V_R       EQU 0x0014                            ; not-address: R at the entry
V_RADD    EQU 0x0015                            ; not-address: what interrupts and the copier added to R
V_RI      EQU 0x0016                            ; not-address: R as an interrupt inside a hook begins
V_BUSY    EQU 0x0017                            ; not-address: 1 = the sprite table is being written
V_PEND    EQU 0x0018                            ; not-address: 1 = the table waits for the beam
V_DONE    EQU 0x0019                            ; not-address: 1 = shown since the last box: patterns to give back
V_ON      EQU 0x001A                            ; not-address: 1 = the room is lit
V_BLD     EQU 0x001B                            ; not-address: 1 = a room is being built
V_QUOTA   EQU 0x001C                            ; not-address: figures a strip may make
V_GEN     EQU 0x001D                            ; not-address: the walk's number
V_K       EQU 0x001E                            ; not-address: figures met in this walk
V_CHG     EQU 0x001F                            ; not-address: 1 = the table must be written
V_LI      EQU 0x0020                            ; not-address: the list being walked, 0-3
V_N       EQU 0x0021                            ; not-address: sprites in the table
V_SHOWN   EQU 0x0022                            ; not-address: sprites on show
V_NEXT    EQU 0x0023                            ; not-address: where to look for a free pattern first
V_NN      EQU 0x0024                            ; not-address: entries of NEWL
V_NO      EQU 0x0025                            ; not-address: entries of OLDL
V_BAD     EQU 0x0026                            ; not-address: figures or tiles there was no room for (the verifier fails on it)
V_ORD     EQU 0x0027                            ; not-address: low byte of the last walk's order
V_ROW     EQU 0x0028                            ; not-address: the figure's palette row << 4
V_NODE    EQU 0x0029                            ; not-address: 2 bytes: the figure's node
V_NX      EQU 0x002B                            ; not-address: 4 bytes: its x, width, bottom line, height
V_XU      EQU 0x002F                            ; not-address: x of its tiles + 0x60 (2-pixel steps)
V_YT      EQU 0x0030                            ; not-address: top line of its tiles + 40
V_YB      EQU 0x0031                            ; not-address: bottom line of its tiles, counted up, + 64
V_ROWS    EQU 0x0032                            ; not-address: lines of its tiles
V_COLS    EQU 0x0033                            ; not-address: bytes across (2, 4, 6)
V_COV     EQU 0x0034                            ; not-address: 1 = COVER holds something
V_LI2     EQU 0x0035                            ; not-address: the list being walked for covers
V_LAST    EQU 0x0036                            ; not-address: 2 bytes: the last video line read
V_EL      EQU 0x0038                            ; not-address: 2 bytes: lines gone since the hook's start
V_DEBT    EQU 0x003A                            ; not-address: 2 bytes: 1/256 lines still owed
V_NL      EQU 0x003C                            ; not-address: 2 bytes: video lines a frame (made by the engine)
V_TMP     EQU 0x003E                            ; not-address: 8 bytes
V_TILES   EQU 0x0046                            ; not-address: tiles left
V_TB      EQU 0x0047                            ; not-address: 2 bytes: tile byte pointer
V_SRC     EQU 0x0049                            ; not-address: 2 bytes: pattern source
V_PAT     EQU 0x004B                            ; not-address: pattern number
V_ATP     EQU 0x004C                            ; not-address: 2 bytes: attribute pointer in the record
V_A       EQU 0x004E                            ; not-address: e_icon: the picture number
V_RET     EQU 0x0052                            ; not-address: 2 bytes: e_icon's return address
V_PASS    EQU 0x0054                            ; not-address: 0 = which nodes cover the figure, 1 = their masks
V_SIG     EQU 0x0056                            ; not-address: 2 bytes: the sum over them
V_FRONT   EQU 0x0058                            ; not-address: 1 = the sprites' switch waits for the colours to pass the beam
V_AHEAD   EQU 0x005A                            ; not-address: see passed
V_ROWN    EQU 0x0059                            ; not-address: rows of cells that have their colour
V_IRQS    EQU 0x0050                            ; not-address: interrupts taken inside hooks
V_SEEN    EQU 0x0055                            ; not-address: V_IRQS as a reading of the line began
V_SEL     EQU 0x0051                            ; not-address: the Next register an interrupted hook had selected
COST      EQU 0x0060                            ; not-address: 6 words by width / 4: 1/256 video lines a line of the copier; COST+12: its base
LISTS     EQU 0x0070                            ; not-address: 4 words: the list heads
ROWM      EQU 0x0078                            ; not-address: 8 bytes: a line's clip mask
CLASS     EQU 0x0100                            ; not-address: picture -> 0 scenery, else palette row << 4 | 1
MBW       EQU 0x0180                            ; not-address: picture -> bytes a line of its masks
PWU       EQU 0x0200                            ; not-address: ... width in 2-pixel steps
PHH       EQU 0x0280                            ; not-address: ... lines
MPG       EQU 0x0300                            ; not-address: ... page of its masks, +0x80 mirrored
MLO       EQU 0x0400                            ; not-address: ... address, low byte, +0x80 mirrored
MHI       EQU 0x0500                            ; not-address: ... high byte, +0x80 mirrored
SIZL      EQU 0x0600                            ; not-address: ... bytes a shift, low
SIZH      EQU 0x0680                            ; not-address: ... high
PST       EQU 0x0700                            ; not-address: pattern -> 0 free, 1 new, 2 on show, 3 on show for the last time
MASKT     EQU 0x0780                            ; not-address: 16 x 2: covered pixels of a nibble -> pattern bytes that stay
TAB       EQU 0x0800                            ; not-address: 128 x 5: the sprites' attributes
NEWL      EQU 0x0A80                            ; not-address: 128: patterns sent since the last show
OLDL      EQU 0x0B00                            ; not-address: 128: patterns to give back after the next show
ORD0      EQU 0x0B80                            ; not-address: 32 + 32: records in drawing order, the last walk's and this one's
COVER     EQU 0x0C00                            ; not-address: 48 lines of 8 bytes: what hides the figure
REC       EQU 0x0E00                            ; not-address: 32 records of 64 bytes
NREC      EQU 32                                ; not-address: records
FT        EQU 0x1600                            ; not-address: 16 bytes a figure picture and way: see figure_table()
FIG0      EQU 0x1A                              ; not-address: the first figure picture
ICONPG    EQU 40                                ; not-address: page of the things' own bytes (e_icon)
WIN       EQU 0xC000                            ; not-address: the data window, MMU slot 6
; record
R_NODE    EQU 0                                 ; not-address: 2 bytes: node, 0 = free
R_GEN     EQU 2                                 ; not-address: walk that met it last
R_N       EQU 3                                 ; not-address: sprites
R_X       EQU 4                                 ; not-address: its place when it was made
R_Y       EQU 5                                 ; not-address: ... and its bottom line
R_PIC     EQU 6                                 ; not-address: the picture it shows
R_SIG     EQU 46                                ; not-address: 2 bytes: a sum over the scenery in front of it
ROW_DARK  EQU 22                                ; not-address: cells of a row at 28 MHz, going dark ...
ROW_LIT   EQU 15                                ; not-address: ... and coming on
AHEAD_1   EQU 3                                 ; not-address: rows the sprites go before the dark
AHEAD_2   EQU 2                                 ; not-address: ... in the triangle
WIPE_1    EQU 420                               ; not-address: bytes of a wipe at 28 MHz, the first third ...
WIPE_2    EQU 180                               ; not-address: ... and the others
R_ATT     EQU 8                                 ; not-address: their attributes, 5 bytes each
R_PAT     EQU 40                                ; not-address: their patterns
NOTVIEW   EQU 0xA1                              ; not-address: x of a node that is not in view
; the game's nodes
N_PIC     EQU 4                                 ; not-address: picture, bit 7 mirrored
N_X       EQU 5                                 ; not-address: x, width, bottom line, height

; R deltas (mod 128), measured by the verifier
D_BOX     EQU 111                                 ; not-address
D_IRQ     EQU 122                                 ; not-address
D_IRQC    EQU 122                                 ; not-address
D_IRQS    EQU 115                               ; not-address: ... less what this stub itself fetched
D_IRQI    EQU 1                                 ; not-address
D_BLACK   EQU 118                                 ; not-address
D_COL     EQU 47                                  ; not-address
D_PAGE    EQU 112                                 ; not-address
D_ICON    EQU 92                                  ; not-address
D_ROW     EQU 114                                 ; not-address
D_ICON2   EQU 0                                 ; not-address

; ENTER: the state page in, R, the caller's speed noted, 28 MHz. AF, BC lost (BC in V_BC).
        MACRO ENTER
        nextreg 0x50,STATE
        ld (V_BC),bc
        ld a,r
        ld (V_R),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SP7),a
        ld a,3
        ld (V_CUR),a
        nextreg 0x07,3                          ; speed: inside the hook: LEAVE writes V_SP7 back
        ENDM
; LEAVE: the caller's speed and the ROM back. A lost, flags kept.
        MACRO LEAVE
        ld a,(V_SP7)
        ld (V_CUR),a
        nextreg 0x07,a
        ENDM

; RBACK dlt: A = the R to hand back: R at the entry, what interrupts and the copier added, dlt. AF, HL lost.
        MACRO RBACK dlt
        ld hl,V_RADD
        ld a,(V_R)
        add a,(hl)
        add a,dlt
        and 0x7F
        ld (hl),0
        ENDM

        ORG ROM_ORG
; ---- the box's copy: C = x, B = line, as the copier wants them ------------------------------------------------------
e_box:  ENTER
        call rline
        ld (V_LAST),hl
        ld hl,0
        ld (V_EL),hl
        ld bc,(V_BC)
        ld a,r
        push af
        call SITE_COPIER_ENTRY
        ex (sp),hl                              ; H = R before
        push af
        ld a,r
        sub h
        ld h,a
        ld a,(V_RADD)
        add a,h
        ld (V_RADD),a
        pop af
        pop hl
        push hl
        push af
        push bc
        push de
        push ix
        push iy
        ld a,1
        ld (V_BUSY),a
        call update
        xor a
        ld (V_BUSY),a
        call tickm
        call pad
        pop iy
        pop ix
        pop de
        pop bc
box_back:                                       ; from here to box_out an interrupt's count is no longer added to R (a few in 1,800)
        RBACK D_BOX
        ld h,a
        LEAVE
        ld a,h
        ld r,a
        nextreg 0x50,0xFF
box_out:
        pop af
        pop hl
        ret

; rline: HL = the video line (read until the high bit holds still). AF, BC lost.
rline:  ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; tick: V_EL += video lines since V_LAST; HL = the line. AF, BC, DE lost. For the interrupt.
tick:   call rline
        push hl
        ld de,(V_LAST)
        or a
        sbc hl,de
        jr nc,.p
        ld de,(V_NL)
        add hl,de
.p:     ld de,(V_EL)
        add hl,de
        pop de                                  ; DE = the line
        ld (V_EL),hl
        ex de,hl
        ld (V_LAST),hl
        ret

; tickm: tick for the main line, where interrupts are on (every box is drawn with an EI at its end): an interrupt either comes
; before the reading and counts for itself, or after both numbers are written. Off for about 70 T at 28 MHz, shorter than the
; interrupt's own signal: none is lost.
tickm:  ld a,(V_IRQS)
        ld (V_SEEN),a
        call rline
        push hl
        ld de,(V_LAST)
        or a
        sbc hl,de
        jr nc,.p
        ld de,(V_NL)
        add hl,de
.p:     ld de,(V_EL)
        add hl,de
        pop de
        ld a,(V_SEEN)
        ld b,a
        di
        ld a,(V_IRQS)
        cp b
        jr nz,.again
        ld (V_EL),hl
        ld (V_LAST),de
        ei
        ret
.again: ei
        jr tickm

; pad: wait until the copier's own time at the game's speed has passed (V_EL lines are gone); the sprites are shown when the
; beam is below the picture meanwhile. Not when the caller ran faster than 3.5 MHz.
pad:    ld a,(V_SP7)
        or a
        ret nz
        ld a,(SITE_LOCAL_AREA + 2)               ; width in 2-pixel steps: 4, 8 .. 20
        rrca
        and 0x0E
        ld l,a
        ld h,0
        ld de,COST
        add hl,de
        ld e,(hl)
        inc l
        ld d,(hl)                               ; DE = 1/256 lines a line
        ld a,(SITE_LOCAL_AREA + 3)
        ld b,a                                  ; lines
        ld c,e
        ld e,a                                  ; D x lines, 256ths carried from E x lines
        mul d,e
        ld h,e
        ld l,0                                  ; HL = high part << 8
        ld d,b
        ld e,c
        mul d,e
        add hl,de
        ld de,(COST + 12)
        add hl,de
        ld de,(V_DEBT)
        or a
        sbc hl,de                               ; what is left to spend
        jr nc,.ok
        ex de,hl                                ; the debt is more than this copy: the rest stays owed
        ld hl,0
        or a
        sbc hl,de
        ld de,(V_EL)
        ld a,h
        add a,e
        jr c,.cap
        ld h,a
        cp 100                                  ; not-address: the most that is owed, lines
        jr c,.st
.cap:   ld hl,100 * 256
.st:    ld (V_DEBT),hl
        ret
.ok:    ld (V_TMP),hl                           ; lines << 8 to spend
.lp:    ld de,(V_EL)
        ld a,d
        or a
        jr nz,.over
        ld hl,(V_TMP)
        ld a,h
        cp e
        jr c,.over
        ld a,(V_PEND)
        or a
        call nz,try_show
        call tickm
        jr .lp
.over:  ld d,e                                  ; lines gone << 8
        ld e,0
        ld hl,(V_TMP)
        ex de,hl
        or a
        sbc hl,de
        jr nc,.st2
        ld hl,0
.st2:   ld (V_DEBT),hl
        ret

; try_show: the new sprites shown now if the beam is between the picture's end and the interrupt. AF, BC, DE, HL lost.
try_show:
        ld hl,(V_LAST)
        ld a,h
        or a
        ret nz
        ld a,l
        cp 193
        ret c
        cp 240
        ret nc
; show: the sprite table to the sprites, the rest of the last ones off, all on or off as the room is lit. AF, BC, DE, HL lost.
show:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        ld (V_PEND),a
        ld (V_FRONT),a
        out (c),a
        inc a
        ld (V_DONE),a
        ld hl,TAB
        ld a,(V_N)
        ld e,a
        or a
        jr z,.nb
        ld d,a
        ld c,0x57
.b:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.b
.nb:    ld a,(V_SHOWN)
        ld d,a
        ld a,e
        ld (V_SHOWN),a
.h:     cp d
        jr nc,.end
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jr .h
.end:   ld a,(V_ON)
        nextreg 0x15,a
        ret

; ---- the frame interrupt --------------------------------------------------------------------------------------------
e_irq:  push af
        push bc
        ld a,(0)
        cp MARK
        jr z,.in
        ld a,r
        nextreg 0x50,STATE
        ld c,a
        ld a,(V_PEND)
        or a
        jr nz,.show
        nextreg 0x50,0xFF
        ld a,c
        pop bc
        push bc
        add a,D_IRQ
        and 0x7F
        ld r,a
        jp SITE_IRQ_HANDLER + 3
.show:  ld a,c
        push af
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3                          ; speed: inside the hook: given back below
        call show
        pop af
        nextreg 0x07,a
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop af
        pop bc
        push bc
        add a,D_IRQC
        and 0x7F
        ld r,a
        jp SITE_IRQ_HANDLER + 3
.in:    ld a,r                                  ; inside a hook
        ld (V_RI),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        ld (V_SEL),a
        push de
        push hl
        call tick
        ld hl,V_IRQS
        inc (hl)
        ld a,(V_BUSY)
        cpl
        ld b,a
        ld a,(V_PEND)
        and b
        call nz,show
        ld a,(V_SP7)
        nextreg 0x07,a
        pop hl
        pop de
        ld bc,.back
        push bc                                 ; the handler's RET comes here
        push af                                 ; the two words the handler takes back
        push bc
        ld a,r
        ld (V_TMP + 7),a
        jp SITE_IRQ_HANDLER + 3
.back:  ld a,r                                  ; interrupts are on again
        push hl
        push de
        ld hl,V_TMP + 7
        sub (hl)
        ld hl,V_RADD
        add a,(hl)
        add a,D_IRQI
        ld (hl),a
        ld a,(V_CUR)
        nextreg 0x07,a
        call rline
        ld (V_LAST),hl                          ; the handler's lines are not the hook's, but this stub's two are
        ld hl,(V_EL)
        inc hl
        inc hl
        ld (V_EL),hl
        ld a,(V_SEL)
        out (c),a                               ; BC = the select port (rline)
        pop de
        pop hl
        ld a,(V_RI)
        add a,D_IRQS
        and 0x7F
        ld r,a
        pop bc
        pop af
        ret

; ---- a room's colours will turn black: every figure forgotten --------------------------------------------------------------
e_black:
        ENTER
        push hl
        push de
        call forget
        ld a,2
        ld (V_BLD),a
        RBACK D_BLACK
        pop de
        pop hl
        ld bc,(V_BC)
        push af
        LEAVE
        pop af
        ld r,a
        nextreg 0x50,0xFF
        ld a,0                                  ; as the original has it before the CALL
        jp SITE_LOCAL_COLOURS

; forget: no record, no pattern in use, an empty table. AF, BC, DE, HL lost.
forget: ld hl,REC
        ld de,64
        ld b,NREC
        xor a
.r:     ld (hl),a
        inc l
        ld (hl),a
        dec l
        add hl,de
        djnz .r
        ld hl,PST
        ld b,128
.p:     ld (hl),a
        inc l
        djnz .p
        ld hl,ORD0
        ld b,64
        dec a
.o:     ld (hl),a
        inc l
        djnz .o
        inc a
        ld (V_NN),a
        ld (V_NO),a
        ld (V_N),a
        ld (V_DEBT),a
        ld (V_DEBT + 1),a
        ld (V_DONE),a
        ld (V_PEND),a                           ; the last ones stay on show till the colours are gone (e_colour)
        ret

; ---- a text page clears the screen: LDIR over the picture and the colours, OUT (0xFE),A ---------------------------------
; HL = 0x4000 (a zero is there), DE = HL + 1, BC = 0x1AFF. The same LDIR in pieces: three times the first seven lines of eight
; cell rows at once, then the last line row by row: that empties a row of cells, and the sprites are clipped below it.
e_wipe: push af
        ENTER
        ld a,1
        ld (V_BUSY),a
        ld bc,WIPE_1                            ; a few bytes at 28 MHz pay for the clip window's 24 changes
        ldir
        call slow
        ld bc,0x06FF - WIPE_1                   ; not-address: 7 x 256 bytes, the first one is there
        xor a
.third: ld (V_TMP),a
        ldir
        ld a,(V_TMP)
.row:   add a,8                                 ; this row of cells goes next: the sprites are cut below it
        nextreg 0x1C,0x02
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        ld bc,32
        ldir
        ld (V_TMP),a
        and 0x3F
        ld a,(V_TMP)
        jr nz,.row
        cp 192
        jr nc,.all
        ld a,3
        ld (V_CUR),a
        nextreg 0x07,3                          ; speed: inside the hook: slow gives the caller's back
        ld bc,WIPE_2
        ldir
        call slow
        ld a,(V_TMP)
        ld bc,0x0700 - WIPE_2                   ; not-address: 7 x 256 bytes
        jr .third
.all:   nextreg 0x15,0x00
        nextreg 0x1C,0x02
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        ld bc,HW_ATTR_SIZE
        ldir
        push hl
        push de
        ld a,3
        ld (V_CUR),a
        nextreg 0x07,3                          ; speed: inside the hook: LEAVE writes V_SP7 back
        call forget
        xor a
        ld (V_BLD),a
        ld (V_ON),a
        call show
        xor a
        ld (V_DONE),a
        ld (V_BUSY),a
        RBACK D_PAGE
        ld (V_TMP),a
        pop de
        pop hl
        LEAVE
        ld a,(V_TMP)
        ld r,a
        nextreg 0x50,0xFF
        pop af
        ld bc,0
        out (0xFE),a
        ret

; ---- a room's colour A written: LD (HL),A / LDIR over 15 rows -------------------------------------------------------------
e_colour:
        push af
        push bc
        push de
        push hl
        ld l,a
        ENTER
        ld a,(V_BLD)
        cp 2
        jr nz,.nblk
        dec a                                   ; the black of e_black: the strips come next
        ld (V_BLD),a
        jr .set
.nblk:  or a
        jr z,.set
        push hl
        push ix
        push iy
        ld a,1
        ld (V_BUSY),a
        ld a,NREC                               ; the room is built: the figures the strips did not get to
        ld (V_QUOTA),a
        call update.all
        xor a
        ld (V_BLD),a
        call emit
        xor a
        ld (V_BUSY),a
        pop iy
        pop ix
        pop hl
.set:   ld a,l
        rrca
        rrca
        rrca
        xor l
        and 7
        jr z,.is
        ld a,1
.is:    ld l,a                                  ; 1 = ink and paper differ: light
        ld a,(V_ON)
        cp l
        jr z,.go                                ; as it was
        or a
        jr nz,.wait
        push hl
        call show                               ; the sprites are off: their table goes in unseen, no beam to wait for
        pop hl
.wait:  ld a,l
        ld (V_ON),a
        ld a,AHEAD_1
        ld (V_AHEAD),a
        ld a,1
        ld (V_FRONT),a                          ; the switch waits for the writing to pass the beam ...
        ld (V_PEND),a                           ; ... or for the picture's end
.go:    pop hl
        pop de
        pop bc
        pop af
        ld (hl),a
        push af
        call slow
        xor a
        ld bc,31                                ; the first cell is there
.row:   ld (V_ROWN),a
        ld a,(V_FRONT)
        or a
        jr z,.plain
        ld a,3
        ld (V_CUR),a
        nextreg 0x07,3                          ; speed: inside the hook: slow gives the caller's back
        call passed
        ld a,(V_ON)                             ; a part of the row at 28 MHz pays for the look at the beam: a little too much
        or a                                    ; going dark, a little too little coming on
        ld a,c
        ld c,ROW_DARK
        jr z,.fast
        ld c,ROW_LIT
.fast:  sub c
        ldir
        ld c,a
        call slow
.plain: ldir
        ld bc,32
        ld a,(V_ROWN)
        inc a
        cp 15                                   ; not-address: rows
        jr nz,.row
        ld bc,0
        push hl
        RBACK D_COL
        ld (V_TMP),a
        LEAVE
        ld a,(V_TMP)
        pop hl
        ld r,a
        nextreg 0x50,0xFF
        pop af
        ret

; slow: the caller's speed for a while inside a hook. AF lost.
slow:   ld a,(V_SP7)
        ld (V_CUR),a
        nextreg 0x07,a
        ret

; passed: V_ROWN rows have their colour: is the beam above their end, or out of the picture? Then the sprites are switched as the
; room is lit. Going dark they go V_AHEAD rows before: the row under the beam is the next one written. At 28 MHz. AF lost.
passed: push bc
        push hl
        ld a,(V_ON)
        or a
        ld a,(V_ROWN)
        ld l,a
        jr nz,.on
        ld a,(V_AHEAD)
        add a,l
        ld l,a
.on:    ld a,l
        or a
        jr z,.no                                ; coming on: not before the first row is there
        push hl
        call rline
        ld a,h
        or a
        ld a,l
        pop hl
        jr nz,.yes
        cp 192
        jr nc,.yes
        rrca
        rrca
        rrca
        and 0x1F
        cp l
        jr nc,.no
.yes:   ld a,(V_ON)
        nextreg 0x15,a
        xor a
        ld (V_FRONT),a
.no:    pop hl
        pop bc
        ret

; ---- a row of the floor's triangle gets the same colour next (rows 15 to 21): LD A,(IX+0) ---------------------------------
e_row:  push af
        push bc
        push hl
        ENTER
        ld a,(V_FRONT)
        or a
        jr z,.no
        ld a,h                                  ; the row's number from its cell address: (HL - 0x5800) / 32
        sub HW_ATTR >> 8
        ld h,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,h
        add a,a
        add a,a
        add a,a
        or l
        ld (V_ROWN),a
        ld a,AHEAD_2
        ld (V_AHEAD),a
        call passed
.no:    RBACK D_ROW
        ld h,a
        LEAVE
        ld a,h
        pop hl
        pop bc
        ld r,a
        nextreg 0x50,0xFF
        pop af
        ld a,(ix + 0)
        ret

; ---- the thing in a hand on the panel: A = its picture ------------------------------------------------------------------
e_icon: push af
        push bc
        push de
        push hl
        ENTER
        pop hl
        pop de
        pop bc
        pop af
        ld (V_A),a
        push af
        push bc
        push de
        push hl
        call icon
        RBACK D_ICON
        ld (V_TMP),a
        pop hl
        pop de
        LEAVE
        ld a,(V_TMP)
        ld r,a
        pop bc
        pop af
        ex (sp),hl                              ; the plotter keeps SP in its own code: the return address waits here,
        ld (V_RET),hl                           ; so that SP is the original's
        pop hl
        nextreg 0x50,0xFF
        call SITE_PLOTTER_ENTRY
        push hl                                 ; the place of the return address
        push af
        push bc
        push de
        push hl
        ENTER
        call unicon
        ld hl,8                                 ; not-address: over the four words
        add hl,sp
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
        RBACK D_ICON2
        ld h,a
        LEAVE
        ld a,h
        ld r,a
        nextreg 0x50,0xFF
        pop hl
        pop de
        pop bc
        pop af
        ret

; iconat: V_A -> HL = the picture's address in the game, BC = its bytes; NZ when it is a thing's (empty in the game)
iconat: ld a,(V_A)
        and 0x7F
        ld l,a
        ld h,CLASS >> 8
        ld a,(hl)
        or a
        ret z
        ld h,SITE_LOCAL_PICTURE_LOW >> 8
        ld e,(hl)
        set 7,l
        ld d,(hl)                               ; not-address: 0xB380 table
        inc h
        ld a,(hl)                               ; 0xB480: bytes a line, bit 7 the way it lies
        ld (V_TMP),a
        res 7,l
        ld l,(hl)                               ; 0xB400: lines
        ld h,a
        res 7,h
        ex de,hl
        mul d,e
        ld b,d
        ld c,e
        or 1
        ret

icon:   call iconat
        ret z
        push hl
        push bc
        ld a,(V_A)                              ; ICONPG: 2 words a picture: its bytes lying plain / mirrored
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        ld a,h
        and 1
        ld h,a
        ld a,(V_TMP)
        rlca
        and 1
        add a,a
        or l
        ld l,a
        set 7,h
        set 6,h                                 ; WIN
        nextreg 0x56,ICONPG
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld de,COVER
        push bc
        ldir
        pop bc
        nextreg 0x56,GAME6
        pop bc
        pop de
        ld hl,COVER
        ldir
        ret

unicon: call iconat
        ret z
.z:     ld (hl),0
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.z
        ret

; ---- the figures ----------------------------------------------------------------------------------------------------------
; update: after a box was drawn. While a room is built: one more figure.
update: ld a,(V_BLD)
        or a
        jr z,.go
        ld a,(V_SHOWN)                          ; the first strip: the old room's figures are gone from sight, now for good
        or a
        call nz,show
.go:    ld a,(V_DONE)
        or a
        call nz,recycle
        ld a,1
        ld (V_QUOTA),a
.all:   xor a
        ld (V_K),a
        ld (V_CHG),a
        ld hl,V_GEN
        inc (hl)
        ld (V_LI),a
.list:  add a,a
        add a,LISTS & 0xFF
        ld l,a
        ld h,LISTS >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        ex de,hl
        ld b,CLASS >> 8
.link:  ld e,(hl)
        inc hl
        ld d,(hl)
.node:  ld a,d
        or a
        jr z,.next
        ld hl,N_PIC
        add hl,de
        ld a,(hl)
        and 0x7F
        ld c,a
        ld a,(bc)
        or a
        ex de,hl
        jr z,.link
        push hl
        ex de,hl
        call figure
        pop hl
        ld b,CLASS >> 8
        jr .link
.next:  ld a,(V_LI)
        inc a
        ld (V_LI),a
        cp 4
        jr nz,.list
        ; records not met: their node is gone or out of view
        ld ix,REC
        ld b,NREC
        ld a,(V_GEN)
        ld c,a
.sw:    ld a,(ix + R_NODE + 1)
        or a
        jr z,.sn
        ld a,(ix + R_GEN)
        cp c
        jr z,.sn
        push bc
        call drop
        pop bc
        ld (ix + R_NODE + 1),0
        ld a,1
        ld (V_CHG),a
.sn:    ld de,64
        add ix,de
        djnz .sw
        ; the order's end marked, the two orders exchanged
        ld a,(V_ORD)
        xor 0x20
        ld l,a
        ld (V_ORD),a
        ld h,ORD0 >> 8
        ld a,(V_K)
        cp 32
        jr nc,.full
        add a,l
        ld l,a
        ld (hl),0xFF
.full:  ld a,(V_BLD)
        or a
        ret nz
        ld a,(V_CHG)
        or a
        ret z
; emit: the attribute table from the records in drawing order; it waits for the beam. All registers but IX, IY lost.
emit:   ld a,(V_K)
        ld b,a
        ld c,0                                  ; sprites
        ld de,TAB
        or a
        jr z,.end
        ld a,(V_ORD)
        ld l,a
        ld h,ORD0 >> 8
.f:     ld a,(hl)
        push hl
        push bc
        ld h,a
        ld l,0
        srl h
        rr l
        srl h
        rr l
        ld a,h
        add a,REC >> 8
        ld h,a
        inc l
        inc l
        inc l
        ld a,(hl)                               ; R_N
        or a
        jr z,.none
        ld b,a
        add a,c
        cp 128
        jr c,.fits
        ld hl,V_BAD
        inc (hl)
        jr .none
.fits:  ld c,a
        ld a,b
        add a,a
        add a,a
        add a,b
        ld b,0
        push bc
        ld c,a
        ld a,l
        add a,R_ATT - R_N
        ld l,a
        ldir
        pop bc
.none:  ld a,c
        pop bc
        ld c,a
        pop hl
        inc l
        djnz .f
.end:   ld a,c
        ld (V_N),a
        ld a,1
        ld (V_PEND),a
        ret

; recycle: after a show: the patterns shown for the last time are free, the new ones on show.
recycle:
        xor a
        ld (V_DONE),a
        ld a,(V_NO)
        or a
        jr z,.n
        ld b,a
        ld hl,OLDL
        ld d,PST >> 8
.o:     ld e,(hl)
        inc l
        ld a,(de)
        cp 3
        jr nz,.k
        xor a
        ld (de),a
.k:     djnz .o
.n:     ld a,(V_NN)
        or a
        jr z,.e
        ld b,a
        ld hl,NEWL
        ld d,PST >> 8
.w:     ld e,(hl)
        inc l
        ld a,(de)
        dec a
        jr nz,.q
        ld a,2
        ld (de),a
.q:     djnz .w
.e:     xor a
        ld (V_NO),a
        ld (V_NN),a
        ret

; drop: the record's (IX) patterns given back. AF, BC, DE, HL lost.
drop:   ld a,(ix + R_N)
        or a
        ret z
        ld b,a
        ld (ix + R_N),0
        push ix
        pop hl
        ld a,l
        add a,R_PAT
        ld l,a
        ld d,PST >> 8
.p:     ld e,(hl)
        inc l
        ld a,(de)
        dec a
        jr z,.new                               ; never shown: free at once
        ld a,3
        ld (de),a
        push hl
        ld hl,V_NO
        ld a,(hl)
        cp 127
        jr nc,.many
        inc (hl)
        ld l,a
        ld h,OLDL >> 8
        ld (hl),e
.many:  pop hl
        djnz .p
        ret
.new:   ld (de),a
        djnz .p
        ret

; figure: HL = a figure node's picture field, A = its class. All registers lost.
figure: ld (V_ROW),a
        inc hl
        ld de,V_NX
        ldi
        ldi
        ldi
        ldi
        ld de,-9
        add hl,de
        ld (V_NODE),hl
        ld a,(V_NX)
        cp NOTVIEW
        ret z
        ld a,(SITE_LOCAL_DRIVEN)                ; the driven person has a colour of his own
        cp l
        jr nz,.nd
        ld a,(SITE_LOCAL_DRIVEN + 1)
        cp h
        jr nz,.nd
        xor a
        ld (V_ROW),a
.nd:    ex de,hl                                ; DE = node
        ld a,(V_K)
        ld hl,V_ORD
        add a,(hl)
        ld l,a
        ld h,ORD0 >> 8
        ld a,(hl)
        cp NREC
        jr nc,.seek
        call recat
        jr z,.have
        ld hl,V_CHG                             ; the order is another one
        ld (hl),1
.seek:  xor a
.s:     push af
        call recat
        jr z,.found
        pop af
        inc a
        cp NREC
        jr nz,.s
        ; no record: made when the game draws it
        ld a,(V_BLD)
        or a
        jr z,.play
        ld hl,V_QUOTA
        ld a,(hl)
        or a
        ret z
        dec (hl)
        jr .new
.play:  call touch
        ret nc
.new:   ld ix,REC
        ld b,NREC
        ld de,64
.f:     ld a,(ix + R_NODE + 1)
        or a
        jr z,.free
        add ix,de
        djnz .f
        ld hl,V_BAD
        inc (hl)
        ret
.free:  ld hl,(V_NODE)
        ld (ix + R_NODE),l
        ld (ix + R_NODE + 1),h
        ld (ix + R_N),0
        ld (ix + R_PIC),0x7F                    ; not-address: no picture yet
        jr .make
.found: pop af
        ld a,1                                  ; it was at another place in the order
        ld (V_CHG),a
.have:  ld a,(V_BLD)
        or a
        jr nz,.seen
        call touch
        jr c,.make
        ld hl,(V_NX)                            ; not in the box. Has it gone out of a place that is? (a bat over the top edge)
        ld a,(ix + R_X)
        cp l
        jr nz,.gone
        ld a,(V_NX + 2)
        cp (ix + R_Y)
        jr z,.seen
.gone:  ld a,(ix + R_X)
        ld (V_NX),a
        ld a,(ix + R_Y)
        ld (V_NX + 2),a
        call touch
        jr nc,.seen
        call drop
        ld (ix + R_PIC),0x7F                    ; not-address: it shows no picture
        ld a,1
        ld (V_CHG),a
        jr .seen
.make:  call make
.seen:  ld a,(V_ROW)                            ; the player has gone over to another person: the colours follow
        xor (ix + R_ATT + 2)
        and 0xF0
        jr z,.hue
        ld a,(ix + R_N)
        or a
        jr z,.hue
        ld b,a
        push ix
        pop hl
        ld a,l
        add a,R_ATT + 2
        ld l,a
        ld a,(V_ROW)
        and 0xF0
        ld c,a
.dye:   ld a,(hl)
        and 0x0F
        or c
        ld (hl),a
        ld a,l
        add a,5
        ld l,a
        djnz .dye
        ld a,1
        ld (V_CHG),a
.hue:   ld a,(V_GEN)
        ld (ix + R_GEN),a
        ld a,(V_K)
        cp 32
        jr nc,.lost
        ld hl,V_ORD
        add a,(hl)
        xor 0x20
        ld l,a
        ld h,ORD0 >> 8
        push ix                                 ; the record's number: (IX - REC) / 64
        pop de
        ld a,d
        sub REC >> 8
        ld d,a
        ld a,e
        rlca
        rlca
        and 3
        ld e,a
        ld a,d
        add a,a
        add a,a
        or e
        ld (hl),a
        ld hl,V_K
        inc (hl)
        ret
.lost:  ld hl,V_BAD
        inc (hl)
        ret

; recat: A = record number, DE = node -> IX = the record, Z when it is this node's. AF, HL lost.
recat:  ld h,a
        ld l,0
        srl h
        rr l
        srl h
        rr l
        ld a,h
        add a,REC >> 8
        ld h,a
        ld a,(hl)
        cp e
        ret nz
        inc l
        ld a,(hl)
        cp d
        ret nz
        dec l
        push hl
        pop ix
        xor a
        ret

; touch: carry when the game draws this node in the box (its own test, 0xA0A0). AF, HL lost.
touch:  ld hl,SITE_LOCAL_AREA
        ld a,(V_NX)
        sub (hl)
        jp m,.xl
        inc l
        inc l
        cp (hl)                                 ; carry: left edge inside
        ret nc
        jr .y
.xl:    ld l,a
        ld a,(V_NX + 1)
        dec a
        add a,l
        ret nc
.y:     ld hl,SITE_LOCAL_AREA + 1
        ld a,(V_NX + 2)
        sub (hl)
        jp m,.yl
        inc l
        inc l
        cp (hl)
        ret
.yl:    ld l,a
        ld a,(V_NX + 3)
        dec a
        add a,l
        ret

; make: the figure's sprites into its record (IX). Same picture, place and scenery in front as when they were made: they stay.
; All other registers lost.
make:   ld hl,(V_NODE)
        ld de,N_PIC
        add hl,de
        ld a,(hl)
        ld c,a                                  ; picture
        and 0x7F
        ld e,a
        ld d,PHH >> 8
        set 7,e
        ld a,(de)
        ld b,a                                  ; lines
        ld a,c
        and 0x7F
        sub FIG0
        ld l,a
        ld h,0
        add hl,hl
        ld a,c
        rlca
        and 1
        or l
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,FT
        add hl,de
        ld a,(hl)                               ; tiles
        ld (V_TILES),a
        inc l
        ld a,(hl)
        ld (V_TMP + 2),a                        ; page
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        ld (V_SRC),de
        inc l
        ld a,(V_NX)
        add a,(hl)
        add a,0x60
        ld (V_XU),a
        inc l
        ld a,(V_NX + 2)                         ; bottom line, signed from 224
        ld e,a
        ld d,0
        cp 224
        jr c,.pos
        dec d
.pos:   ld a,b
        push hl
        ld l,a
        ld h,0
        add hl,de
        ex de,hl
        ld hl,232
        or a
        sbc hl,de                               ; top line + 40
        ex de,hl
        pop hl
        ld a,d
        or a
        jp nz,.away                             ; far above the picture
        ld a,(hl)
        inc l
        add a,e
        ld (V_YT),a
        ld d,a
        ld a,(hl)
        inc l
        ld (V_ROWS),a
        ld e,a
        ld a,40
        sub d
        sub e
        ld (V_YB),a
        ld a,(hl)
        inc l
        ld (V_COLS),a
        ld (V_TB),hl
        xor a
        ld (V_COV),a
        ld (V_PASS),a
        ld h,a
        ld l,a
        ld (V_SIG),hl
        ; what is drawn after the figure: first only which nodes, then their masks
.again: ld a,(V_LI)
        ld (V_LI2),a
        ld hl,(V_NODE)
        ld b,CLASS >> 8
.link:  ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or a
        jr z,.next
        ld hl,N_PIC
        add hl,de
        ld a,(hl)
        and 0x7F
        ld c,a
        ld a,(bc)
        or a
        ex de,hl
        jr nz,.link                             ; a figure: the sprites' order does it
        ; DE = picture field, HL = node
        inc de
        ld a,(V_XU)
        ld b,a
        ld a,(de)
        add a,0x60
        sub b                                   ; dx in 2-pixel steps
        jr c,.left
        ld b,a
        ld a,(V_COLS)
        add a,a
        add a,a
        dec a
        cp b
        jr c,.no                                ; right of the tiles
        ld a,b
        jr .xok
.left:  ld b,a
        neg
        push hl
        ld l,c
        ld h,PWU >> 8
        cp (hl)
        pop hl
        jr nc,.no
        ld a,b
.xok:   push hl
        ld hl,V_PASS
        bit 0,(hl)
        jr z,.sum
        call cover
        pop hl
        jr .no
.sum:   ld hl,(V_SIG)                           ; picture, x, width and bottom line into 16 bits
        dec de
        ld b,4
.sm:    add hl,hl
        jr nc,.s1
        inc l
.s1:    add hl,hl
        jr nc,.s2
        inc l
.s2:    add hl,hl
        jr nc,.s3
        inc l
.s3:    ld a,(de)
        inc de
        add hl,a
        djnz .sm
        ld (V_SIG),hl
        pop hl
.no:    ld b,CLASS >> 8
        jr .link
.next:  ld a,(V_LI2)
        cp 3
        jr z,.tiles
        or 1
        inc a                                   ; 0, 1 -> 2; 2 -> 4
        cp 4
        jr nz,.l2
        dec a
.l2:    ld (V_LI2),a
        add a,a
        add a,LISTS & 0xFF
        ld l,a
        ld h,LISTS >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        ex de,hl
        ld b,CLASS >> 8
        jp .link

.tiles: ld a,(V_PASS)
        or a
        jr nz,.draw
        ld a,(V_LI)
        cp 2
        jr c,.new                               ; behind a wall: the cut follows the box
        ld hl,(V_NODE)
        ld de,N_PIC
        add hl,de
        ld a,(hl)
        cp (ix + R_PIC)
        jr nz,.new
        ld a,(V_NX)
        cp (ix + R_X)
        jr nz,.new
        ld a,(V_NX + 2)
        cp (ix + R_Y)
        jr nz,.new
        ld hl,(V_SIG)
        ld a,l
        cp (ix + R_SIG)
        jr nz,.new
        ld a,h
        cp (ix + R_SIG + 1)
        ret z                                   ; nothing about it has changed
.new:   call .noted
        ld a,(V_LI)
        cp 2
        call c,clip
        ld a,1
        ld (V_PASS),a
        jp .again
.away:  ld hl,0
        ld (V_SIG),hl
.noted: call drop                               ; the old ones go, the record says what the new ones show
        ld hl,(V_NODE)
        ld de,N_PIC
        add hl,de
        ld a,(hl)
        ld (ix + R_PIC),a
        ld a,(V_NX)
        ld (ix + R_X),a
        ld a,(V_NX + 2)
        ld (ix + R_Y),a
        ld hl,(V_SIG)
        ld (ix + R_SIG),l
        ld (ix + R_SIG + 1),h
        ld a,1
        ld (V_CHG),a
        ret
.draw:  ld a,(V_TILES)
        or a
        ret z
        ld a,(V_TMP + 2)
        nextreg 0x56,a
        push ix
        pop hl
        ld a,l
        add a,R_ATT
        ld l,a
        ld (V_ATP),hl
.tile:  ld hl,(V_TB)
        ld a,(hl)                               ; row << 4 | column
        inc l
        ld (V_TB),hl
        ld c,a
        ld a,(V_COV)
        or a
        jr z,.whole
        ; the tile's place in COVER: row x 128 + column x 2
        ld a,c
        and 0xF0
        ld h,a
        ld l,0
        srl h
        srl h
        srl h
        srl h
        srl h
        rr l
        ld a,c
        and 3
        add a,a
        add a,l
        ld l,a
        ld a,h
        add a,COVER >> 8
        ld h,a
        push hl
        ld de,7
        ld b,16
.all:   ld a,(hl)
        inc a
        jr nz,.part
        inc l
        ld a,(hl)
        inc a
        jr nz,.part
        add hl,de
        djnz .all
        pop hl                                  ; hidden whole: no sprite
        jp .skip
.part:  call alloc
        pop de
        jr nz,.skip
        push bc
        call send_cut
        pop bc
        jr .att
.whole: call alloc
        jr nz,.skip
        push bc
        call send_whole
        pop bc
.att:   ; attributes: C = row << 4 | column
        ld hl,(V_ATP)
        ld a,(V_XU)
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        ld a,c
        and 3
        swapnib
        add hl,a                                ; + 16 x column
        ld a,-160 & 0xFF
        add a,l
        ld l,a
        ld a,0xFF
        adc a,h
        ld h,a                                  ; x + 32
        ex de,hl
        ld (hl),e
        inc l
        ld a,c
        and 0xF0
        ld b,a
        ld a,(V_YT)
        sub 8
        ld e,0
        jr nc,.yp
        dec e
.yp:    add a,b
        jr nc,.yq
        inc e
.yq:    ld (hl),a                               ; y + 32
        inc l
        ld a,(V_ROW)
        and 0xF0
        ld b,a
        ld a,d
        and 1
        or b
        ld (hl),a
        inc l
        ld a,(V_PAT)
        ld c,a
        srl a
        or 0xC0
        ld (hl),a
        inc l
        ld a,c
        and 1
        rrca
        rrca
        ld c,a
        ld a,e
        and 1
        or c
        or 0x80
        ld (hl),a
        inc l
        ld (V_ATP),hl
        push ix                                 ; the pattern noted
        pop hl
        ld a,l
        add a,R_PAT
        add a,(ix + R_N)
        ld l,a
        ld a,(V_PAT)
        ld (hl),a
        inc (ix + R_N)
.skip:  ld hl,(V_SRC)
        ld de,128
        add hl,de
        ld (V_SRC),hl
        ld hl,V_TILES
        dec (hl)
        jp nz,.tile
        nextreg 0x56,GAME6
        ret

; alloc: V_PAT = a free pattern, marked new; NZ when there is none. AF, DE, HL lost (B kept, C kept).
alloc:  push bc
        ld a,(V_NEXT)
        ld l,a
        ld h,PST >> 8
        ld b,128
.s:     ld a,(hl)
        or a
        jr z,.got
        inc l
        res 7,l
        djnz .s
        ld hl,V_BAD
        inc (hl)
        or 1
        pop bc
        ret
.got:   ld (hl),1
        ld a,l
        ld (V_PAT),a
        ld e,a
        inc a
        and 0x7F
        ld (V_NEXT),a
        ld hl,V_NN
        ld a,(hl)
        cp 127
        jr nc,.many
        inc (hl)
        add a,NEWL & 0xFF
        ld l,a
        ld h,NEWL >> 8
        ld (hl),e
.many:  xor a
        pop bc
        ret

; slot: the sprite pattern port at V_PAT, HL = V_SRC. AF, BC lost; C = the pattern port.
slot:   ld a,(V_PAT)
        srl a
        jr nc,.lo
        or 0x80
.lo:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x5B
        ld hl,(V_SRC)
        ret

send_whole:
        call slot
        DUP 128
        outi
        EDUP
        ret

; send_cut: DE = the tile's place in COVER: the pattern without the covered pixels. All registers lost.
send_cut:
        call slot
        ex de,hl                                ; HL = cover, DE = pattern
        ld b,16
.row:   push bc
        ld a,(hl)
        inc l
        or (hl)
        jr nz,.cut
        dec l
        ex de,hl
        DUP 8
        outi
        EDUP
        ex de,hl
        jr .nrow
.cut:   dec l
        ld a,(hl)
        push hl
        ex de,hl
        ld b,a
        call half
        ex de,hl
        pop hl
        inc l
        ld a,(hl)
        dec l
        push hl
        ex de,hl
        ld b,a
        call half
        ex de,hl
        pop hl
.nrow:  ld a,l
        add a,8
        ld l,a
        jr nc,.nc
        inc h
.nc:    pop bc
        djnz .row
        ret
; half: B = 8 covered-pixel bits, HL = 4 pattern bytes -> the port C. AF, DE, HL lost.
half:   ld a,b
        swapnib
        and 0x0F
        add a,a
        or MASKT & 0xFF
        ld e,a
        ld d,MASKT >> 8
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        inc e
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        ld a,b
        and 0x0F
        add a,a
        or MASKT & 0xFF
        ld e,a
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        inc e
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        ret

; clear: COVER emptied once a figure, when something is about to go in. AF, B, HL lost.
clear:  ld a,(V_COV)
        or a
        ret nz
        inc a
        ld (V_COV),a
        ld a,(V_ROWS)
        ld b,a
        ld hl,COVER
        xor a
.r:     ld (hl),a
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
        inc l
        inc hl
        djnz .r
        ret

; cover: a scenery node over the figure's tiles, across already compared: A = dx in 2-pixel steps (signed), C = its picture,
; DE = its x field. Its solid pixels go into COVER. All registers but IX lost.
cover:  ld (V_TMP + 3),a
        dec de
        ld a,(de)
        ld (V_TMP + 6),a
        inc de
        ld l,c
        ld h,PHH >> 8
        set 7,l
        ld b,(hl)                               ; B = its lines
        inc de
        inc de
        ld a,(de)                               ; bottom line
        add a,64
        ld hl,V_YB
        sub (hl)                                ; d = its bottom above the tiles' bottom
        ld e,a
        jr c,.below
        ld a,(V_ROWS)
        sub e
        ret z
        ret c
        ld h,b
        jr .v                                   ; its lines down to its bottom
.below: ld a,e
        neg
        cp b
        ret nc
        ld a,b
        add a,e                                 ; lines above the tiles' bottom
        ld h,a
        ld a,(V_ROWS)
        sub e
        ; A = tiles' lines - d = the line under its bottom; its top there = A - lines; H = lines to draw
.v:     sub b                                   ; its top line in the tiles, signed
        ld l,0
        jp p,.top
        neg
        ld l,a                                  ; lines of it above the tiles
        ld a,h
        sub l
        ret z
        ret c
        ld h,a
        xor a
.top:   ld e,a                                  ; E = first line in COVER, L = lines left out, H = lines
        ld a,h
        or a
        ret z
        push hl
        push de
        call clear
        pop de
        ; destination: COVER + 8 E + column
        ld d,8
        mul d,e
        ld hl,COVER
        add hl,de
        ex de,hl                                ; DE = destination line
        ld b,0
        ld hl,MBW
        add hl,bc                               ; C = picture
        ld b,(hl)                               ; B = bytes a line of the mask
        ld a,(V_TMP + 3)
        sra a
        sra a
        jp m,.cut
        add a,e
        ld e,a
        ld a,(V_TMP + 3)
        srl a
        srl a
        ld l,a
        ld a,(V_COLS)
        sub l                                   ; room to the right
        ld l,0                                  ; first byte of its line
        jr .n
.cut:   neg
        ld l,a
        ld a,b
        sub l
        jp z,.nothing
        jp c,.nothing
        ld h,a
        ld a,(V_COLS)
        cp h
        jr c,.ns
        ld a,h
        jr .ns
.n:     cp b
        jr c,.ns
        ld a,b
.ns:    ld (V_TMP + 4),a                        ; bytes a line to do
        ld a,l
        ld (V_TMP + 5),a
        ; source: page, address + shift x size + lines left out x bytes + first byte
        ld a,(V_TMP + 6)                        ; the node's own picture number, bit 7 the way round
        ld l,a
        ld h,MPG >> 8
        ld a,(hl)
        nextreg 0x56,a
        inc h
        ld a,(hl)
        inc h
        ld h,(hl)
        ld l,a                                  ; HL = address of shift 0
        push de
        ld a,(V_TMP + 3)
        and 3
        jr z,.s0
        push bc
        ld b,a
        ld a,c
        ld e,a
        ld d,SIZL >> 8
        ld a,(de)
        ld c,a
        set 7,e
        ld a,(de)
        ld d,a
        ld e,c
.sh:    add hl,de
        djnz .sh
        pop bc
.s0:    pop de
        ex (sp),hl                              ; HL = lines, lines left out
        ld a,h
        ld (V_TMP + 1),a
        ld a,l
        push de
        ld d,a
        ld e,b
        mul d,e
        ld a,(V_TMP + 5)
        add de,a
        pop hl                                  ; destination
        ex (sp),hl                              ; source
        add hl,de
        pop de                                  ; destination
        push ix
        push iy
        ld a,(V_TMP + 4)
        ld c,a
        ld a,b
        sub c
        ld c,a
        ld b,0                                  ; BC = to its next line
        ld a,(V_TMP + 4)
        neg
        add a,6
        push de
        ld d,a
        ld e,5
        mul d,e
        ld iy,.or
        add iy,de
        pop de
        ld a,(V_TMP + 1)
        ld ixl,a
        ld a,(V_COLS)
        ex de,hl                                ; HL = COVER, DE = mask
        ld a,l
        and 7
        ld ixh,a
.line:  jp (iy)
.or:    DUP 6
        ld a,(de)
        or (hl)
        ld (hl),a
        inc de
        inc l
        EDUP
        ex de,hl
        add hl,bc
        ex de,hl
        dec l
        ld a,l
        and 0xF8
        or ixh
        add a,8
        ld l,a
        jr nc,.same
        inc h
.same:  dec ixl
        jp nz,.line
        pop iy
        pop ix
        nextreg 0x56,GAME6
        ret
.nothing:
        pop hl
        ret

; clip: a figure of the rooms behind the walls is drawn only left (list 0) or right (list 1) of x 128, or as far as the box
; reaches past it: the rest counts as covered. All registers but IX lost.
clip:   ld a,(V_BLD)
        or a
        ld a,(V_LI)
        ld c,a
        ld de,64 * 256 + 64                     ; D = first step not drawn (list 0), E = first drawn (list 1)
        jr nz,.b
        ld hl,SITE_LOCAL_AREA
        ld a,(hl)
        cp e
        jr nc,.b                                ; right of x 128: only list 1 is drawn, and all of it is there
        ld b,a
        inc l
        inc l
        add a,(hl)
        cp d
        jr c,.b                                 ; left of it
        ld d,a
        ld e,b
.b:     ld a,c
        or a
        ld a,d
        jr z,.l
        ld a,e
.l:     add a,0x60
        ld hl,V_XU
        sub (hl)                                ; steps from the tiles' left edge
        jr nc,.in
        xor a
        jr .go
.in:    cp 24
        jr c,.go
        ld a,24
.go:    add a,a
        ld b,a                                  ; B = pixels left of the limit
        ld hl,ROWM
        ld d,6
.m:     ld a,b
        cp 8
        jr c,.pt
        sub 8
        ld b,a
        xor a
        jr .put
.pt:    push bc
        ld a,0xFF
        inc b
        jr .t
.sr:    srl a
.t:     djnz .sr
        pop bc
        ld b,0
.put:   bit 0,c
        jr z,.as
        cpl
.as:    ld (hl),a
        inc l
        dec d
        jr nz,.m
        ld hl,ROWM                              ; anything covered?
        xor a
        ld b,6
.any:   or (hl)
        inc l
        djnz .any
        or a
        ret z
        call clear
        ld a,(V_ROWS)
        ld c,a
        ld de,COVER
.row:   ld hl,ROWM
        ld b,6
.c:     ld a,(hl)
        ld (de),a
        inc l
        inc e
        djnz .c
        inc e
        inc de
        dec c
        jr nz,.row
        ret
rom_end:
        ASSERT rom_end <= 0x3D00                ; not-address: the font

; ---- start-up, once, in the loader stub ----------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin (z80tonex.STUB_ORG + 0x1000)
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 transparent
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x15,0x00                       ; sprites off until the first room
        ret
; One fixed colour a figure kind (RRRGGGBB), never read from the screen: index 1 the lit pixels, 2 the picture's own black (its
; outline, hair, folds), 3 the outline where the picture has none, 4 the all-black
; key's pixels. Change after a board test here and in
; nexclash/nosferatu_the_vampyre.py KINDS together (verify compares them).
BLACK     EQU 0x00                              ; not-address
        MACRO FIGSET ink
        DB 0, ink, BLACK, BLACK, ink, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        ENDM
figpal:
        FIGSET 0xB6                             ; not-address: 0 the person the player drives: dark white
        FIGSET 0x1C                             ; not-address: 1 other men: bright green
        FIGSET 0xE3                             ; not-address: 2 other women: bright magenta
        FIGSET 0xE0                             ; not-address: 3 Nosferatu: bright red
        FIGSET 0xE0                             ; not-address: 4 dog: bright red
        FIGSET 0x1F                             ; not-address: 5 rat: bright cyan
        FIGSET 0x1F                             ; not-address: 6 bat: bright cyan
        FIGSET 0xE3                             ; not-address: 7 spider: bright magenta
        FIGSET 0xFC                             ; not-address: 8 things: bright yellow
        DS 7 * 16,0
setup_end:

        SAVEBIN "nosferatu_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "nosferatu_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

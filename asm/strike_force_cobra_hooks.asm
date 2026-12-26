; Strike Force Cobra (Piranha, 1986, 48K) - soldiers, robots, guns and loose things in colour on Layer 2, cell by cell in
; step with the game's own copy (games/strike_force_cobra.md). Game addresses are SITE_* names
; (docs/sites/strike_force_cobra.json), hardware values HW_*.
;
; The game composes each dirty rectangle in a 1-bit buffer: clear it, draw every object that touches it from back to
; front with one plotter, copy it to the screen. A second buffer of 8-bit pixels (the canvas) follows every step:
;   e_clear  the rectangle clear: the same rectangle of the canvas to "transparent"
;   e_plot   the plotter, after its clip: the graphic's Layer 2 picture into the canvas; what stays on the ULA (walls,
;            doors, effects) has a picture of transparent pixels, so whatever stands in front hides the figure
;   e_wall   the wall tiles, which go into the buffer without the plotter: transparent over their column
;   e_copy   the copy: h_row follows each pixel row of it with the same row of the canvas, so the ULA and Layer 2 change
;            together on every line of the picture
;   e_melt   the end of a game: the original shifts the screen's pixels out of their cells; Layer 2 melts with it
; Nothing the game does changes: its buffer, screen, attributes and registers (R included) stay the original's. The game's
; own routines run at 28 MHz inside a hook, which then waits until the original's time has passed (debt carried on).
; Interrupts are off at every site (the game plays with DI). A hook keeps PG at slot 0 until it has ended: the game's
; routine returns into it (V_RET holds the true return address).

        DEVICE ZXSPECTRUMNEXT
PG      EQU 26                  ; not-address: Next page of this code, its variables and the directory (slot 0)
L2PG    EQU 32                  ; not-address: first page of the Layer 2 screen (banks 16-18)
CVPG    EQU 38                  ; not-address: first page of the canvas (banks 19-21)
PG3     EQU 11                  ; not-address: the 48K game's own page at slot 3
ROMPG   EQU 0xFF                ; not-address: slots 0 and 1 show the ROM
TRANS   EQU 0xE3                ; not-address: Layer 2's transparent colour
DIR     EQU 0x1000              ; not-address: the directory in PG: 256 graphics, 8 bytes each
VARS    EQU 0x1800              ; not-address: in PG, the variables
STACK   EQU 0x1F80              ; not-address: in PG, the stack

HLIB_V_PACE EQU VARS            ; 26 bytes
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
V_SP    EQU VARS+32
V_R     EQU VARS+34             ; R as the hook began
V_RO    EQU VARS+35             ; R to leave with
V_CLK   EQU VARS+36             ; the game's speed
V_KIND  EQU VARS+37
V_RET   EQU VARS+38             ; the true return address
V_TGT   EQU VARS+40             ; the window's target, 1/16 lines
; what a hook adds to R less than the original (found and checked by the verify), and the time in 1/16 lines
; that an original routine takes besides its rows, less what a hook spends outside its window
RK_BACK EQU 0
RK_CLEAR EQU 107
RK_COPY EQU 107
RK_ROW  EQU 124
RK_PLOT EQU 109
RK_WALL EQU 120
RK_MELT EQU 121
C_CLEAR EQU 24
C_COPY  EQU 46
C_PLOT  EQU -26
C_WALL  EQU 37
C_MELT  EQU 605                 ; eight rows of the screen, 16 * 66 T each
V_CONT  EQU VARS+42             ; the machine slows video memory down: 0 not known, 1 no, 2 yes
V_ANY   EQU VARS+43             ; a figure was drawn since the last clear
V_S     EQU VARS+44             ; the rectangle: first screen row
V_ROWS  EQU VARS+45
V_B0    EQU VARS+46             ; its first byte
V_B1    EQU VARS+47             ; its last byte
V_W     EQU VARS+48             ; pairs of bytes the game works on
V_ROW   EQU VARS+49             ; the screen row at hand
V_LEFT  EQU VARS+50             ; the copy: first pixel column
V_ALT   EQU VARS+52             ; 6 bytes: the game's other registers during the copy
V_DE    EQU VARS+62
V_C0    EQU VARS+61             ; the clear: first byte
V_RS    EQU VARS+59             ; the copy's ring: first column, columns
V_RN    EQU VARS+60
V_RR    EQU VARS+58             ; R as a row hook began
V_BC    EQU STACK-4             ; the game's registers as the hook began
V_AF    EQU STACK-2
STACKB  EQU 0x1FF0              ; not-address: in PG: the row hook's stack
LINES   EQU 0x02                ; not-address: colours under it are outlines (0 a soldier's, 1 the others'), told from every pixel in a figure
CVROW   EQU 0x20                ; not-address: slot 1: high byte of a canvas row
L2ROW   EQU 0x60                ; not-address: slot 3: high byte of a Layer 2 row

        INCLUDE "lib/hlib_speed.asm"

; ---- entries, in the alt ROM image (always there) ------------------------------------------------------------------
        ORG 0x386E
        MACRO ENTRY kind
        push af
        ld a,r
        nextreg 0x50,PG
        ld (V_R),a
        ld a,kind
        jp enter
        ENDM
e_plot:  ENTRY 0
e_clear: ENTRY 1
e_copy:  ENTRY 2
e_wall:  ENTRY 3
e_melt:  ENTRY 4
; the way out: R set, AF on the game's stack, then its return address
r_out:  nextreg 0x50,ROMPG
        pop af
        ret
rom_end:

; ---- the page -------------------------------------------------------------------------------------------------------
        ORG 0x0000              ; not-address: slot 0
page:
        ds 0x40,0               ; not-address: no RST and no interrupt comes here (DI)
; A = kind; AF and nothing else on the game's stack
enter:  ld (V_KIND),a
        pop af
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_CLK
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        call hlib_pace_open
        ld a,(V_KIND)
        or a
        jp z,plot
        dec a
        jp z,clear
        dec a
        jp z,copy
        dec a
        jp z,wall
        jp melt

; put the trap in the place of the return address
trap:   ld hl,(V_SP)
        ld e,(hl)
        ld (hl),low back
        inc hl
        ld d,(hl)
        ld (hl),high back
        ld (V_RET),de
        ret

; the registers saved at the entry: the ones a hook does not touch, then the rest; AF stays on this stack
        MACRO REGS_ALT
        exx
        pop hl
        pop de
        pop bc
        exx
        ex af,af'
        pop af
        ex af,af'
        pop iy
        pop ix
        ENDM
        MACRO REGS_BACK
        REGS_ALT
        pop hl
        pop de
        pop bc
        ENDM
; V_RO = the R the hook began with + A, bit 7 kept. A, B, C lost
set_r:  ld c,a
        ld a,(V_R)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (V_RO),a
        ret
; go on in the game with every register back: site-specific R, then the displaced instructions
        MACRO GO_ON delta
        ld a,delta
        call set_r
        REGS_BACK
        ld a,(V_RO)
        ld r,a
        pop af
        ld sp,(V_SP)
        ENDM

; the game's routine has returned into the hook: wait, then return to the game
back:   ld (V_SP),sp
        ld sp,STACK
        push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        ld a,RK_BACK
        call set_r
        ld a,(V_KIND)
        cp 2
        jr nz,.t
        call lastrow
        exx
        ld hl,(V_ALT)
        ld de,(V_ALT+2)
        ld bc,(V_ALT+4)
        exx
.t:     nextreg 0x51,ROMPG
        nextreg 0x53,PG3
        ld hl,(V_TGT)
        ld a,(V_CLK)
        call hlib_pace_wait
        ld hl,(V_SP)            ; the true return address back in its place
        dec hl
        dec hl
        ld (V_SP),hl
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
; from here with HL, DE, BC, AF on this stack, V_SP = the game's stack, its top the address to go to
leave:  ld a,(V_CLK)
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        push af
        ld a,(V_RO)
        ld r,a
        jp r_out


; ---- the rectangle A of the game's list -> V_S, V_ROWS, V_B0, V_B1, V_W --------------------------------------------
; The game's rows count upwards from the bottom of the screen; it works on rows y1 down to y0
; (its counter is two more: the loops start with the DJNZ).
rect:   ld a,(V_AF+1)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(SITE_LOCAL_RECTS)
        add hl,de
        call .col
        ld (V_B0),a
        ld b,a
        ld c,(hl)               ; y0
        inc hl
        inc hl
        call .col
        ld (V_B1),a
        sub b
        srl a
        inc a
        ld (V_W),a
        ld a,(hl)               ; y1
        ld b,a
        sub c
        inc a
        ld (V_ROWS),a
        ld a,191                ; not-address: the bottom screen row
        sub b
        ld (V_S),a
        ret
.col:   ld a,(hl)
        inc hl
        inc hl
        rrca
        rrca
        rrca
        and 31
        ret

; V_TGT = V_ROWS * table[V_W] / 4 + DE (1/16 lines); HL = a table of a row's time in 1/64 lines by
; pairs of bytes (1-16), with contention, then without
target: ld a,(V_CONT)
        cp 2
        ld a,(V_W)
        jr z,.c
        add a,16
.c:     add hl,a
        ld a,(hl)
        push de
        ld e,a
        ld a,(V_ROWS)
        ld d,a
        mul d,e
        ld b,2
        bsrl de,b
        pop hl
        add hl,de
        ld (V_TGT),hl
        ret

; the same with the Layer 2 page of the row at slot 3
bothrow: call canrow
        ld a,(V_ROW)
        swapnib
        rrca
        and 7
        add a,L2PG
        nextreg 0x53,a
        ret
; canvas page of row A at slot 1, V_ROW = A; H = its high byte there. A lost
canrow: ld (V_ROW),a
        ld h,a
        swapnib
        rrca
        and 7
        add a,CVPG
        nextreg 0x51,a
        ld a,h
        and 31
        or CVROW
        ld h,a
        ret

; an outline pixel at HL (canvas, slot 1; Layer 2 at slot 3) goes: back comes what Layer 2 shows there, a pixel of another
; figure under it perhaps, or nothing. DE kept, A lost, no stack
        MACRO UNLINE
        ld (V_DE),de
        ld a,h
        add a,L2ROW-CVROW
        ld d,a
        ld e,l
        ld a,(de)
        cp LINES
        jr nc,.u
        ld a,TRANS
.u:     ld (hl),a
        ld de,(V_DE)
        ENDM

; ---- the clear: the canvas rectangle transparent, and what is left of an outline in the ring of one pixel round it
; (the game's rectangles hug the ink; the outline lies one pixel further out)
clear:  ld a,(V_CONT)
        or a
        call z,probe
        xor a
        ld (V_ANY),a
        call rect
        ld hl,tc_clear
        ld de,C_CLEAR
        call target
        call canvas
        call trap
        GO_ON RK_CLEAR
        push hl                 ; the displaced CALL, with the game's own return address
        ld hl,SITE_LOCAL_CLEAR + 3
        ex (sp),hl
        jp SITE_LOCAL_RECT_GET
; the ring's top row
canvas: ld a,(V_B0)             ; the game clears whole pairs of bytes ending at the last one: with an odd number of bytes one
        ld c,a                  ; more to the left (at the screen's edge it would be the row below: left out)
        ld a,(V_B1)
        sub c
        rra
        ld a,c
        jr c,cv_c
        or a
        jr z,cv_c
        dec a
cv_c:   ld (V_C0),a
        ld a,(V_S)
        or a
        jr z,cv_t
        dec a
        call ringrow
cv_t:   ld a,(V_S)
        ld b,a
        ld a,(V_ROWS)
        add a,b
        jr c,cv_cl
        cp 192                  ; not-address: screen rows
        jr c,cv_in
cv_cl:  ld a,192                ; not-address: never more than the screen
cv_in:  push af                 ; the first row under the rectangle
        sub b
        ld c,a                  ; C = rows
        ld a,(V_C0)
        add a,a
        add a,a
        add a,a
        ld d,0x30               ; not-address: JR NC
        jr nz,cv_la
        ld d,0x18               ; not-address: JR: no column left of it
cv_la:  dec a
        ld (cv_left+1),a
        ld a,d
        ld (cv_lj),a
        ld a,(V_C0)
        ld e,a
        ld a,(V_B1)
        sub e
        inc a
        ld e,a                  ; E = bytes a row = 4 pushes each
        add a,a
        add a,a
        neg                     ; 4 to 128 pushes
        ld hl,pushes+128        ; not-address: the end of the chain
        ld d,0xFF
        ld e,a
        add hl,de
        push hl
        pop ix
        ld a,(V_B1)
        inc a
        add a,a
        add a,a
        add a,a
        ld (cv_end+1),a           ; 0: 256
        ld a,0x24               ; not-address: INC H
        ld b,0x18               ; not-address: JR
        jr z,cv_e
        xor a
        ld b,0x30               ; not-address: JR NC
cv_e:   ld (cv_inch),a
        ld a,b
        ld (cv_rj),a
        ld (cv_sp+1),sp
        ld a,(V_S)
        call bothrow
        ld b,h
        ld de,TRANS*257
cv_row: ld h,b
cv_end: ld l,0
cv_inch:nop
        ld sp,hl
        jp (ix)
cdone:  ld a,(hl)
        cp LINES
cv_rj:  jr nc,cv_ra
        UNLINE
cv_ra:  ld h,b
cv_left:ld l,0
        ld a,(hl)
        cp LINES
cv_lj:  jr nc,cv_lb
        UNLINE
cv_lb:  inc b
        bit 6,b
        jr nz,cv_page
cv_n:   dec c
        jp nz,cv_row
cv_sp:  ld sp,0
        pop af                  ; the ring's bottom row
        cp 192                  ; not-address: screen rows
        ret nc
        jp ringrow
cv_page:ld b,CVROW
        ld a,(V_ROW)
        add a,32
        ld (V_ROW),a
        swapnib
        rrca
        and 7
        add a,CVPG
        nextreg 0x51,a
        add a,L2PG-CVPG
        nextreg 0x53,a
        jr cv_n
pushes: DUP 128
        push de
        EDUP
        jp cdone

; row A: outline pixels from one column left of the rectangle to one right of it
ringrow: call bothrow
        ld a,(V_C0)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(V_B1)
        inc a
        add a,a
        add a,a
        add a,a                 ; 0: 256
        jr z,.r
        inc a
.r:     ld b,a                  ; the column after the last
        ld a,l
        or a
        jr z,.l
        dec l
.l:     ld a,b
        sub l
        ld b,a
rr_p:   ld a,(hl)
        cp LINES
        jr nc,rr_n
        UNLINE
rr_n:   inc l
        djnz rr_p
        ret

; the pixel at HL (canvas), DE (Layer 2). A lost
        MACRO RINGPIX
        ld a,(hl)
        cp LINES
        jr c,.w
        ld a,(de)
        cp LINES
        jr nc,.x                ; mostly: no outline on either
        ld a,(hl)               ; an outline goes: a figure's own pixel under it, or nothing
        jr .v
.w:     ld a,(de)
        cp TRANS
        jr nz,.x
        ld a,(hl)
.v:     ld (de),a
.x:
        ENDM

; ---- the copy: the game's own loop, each of its rows followed by the same row of Layer 2 ----------------------------
copy:   call rect
        ld hl,tc_copy
        ld de,C_COPY
        call target
        exx
        ld (V_ALT),hl
        ld (V_ALT+2),de
        ld (V_ALT+4),bc
        exx
        ld a,(V_R)
        and 0x80
        ld (hr_b7+1),a
        ld a,(V_B0)
        add a,a
        add a,a
        add a,a
        ld (V_LEFT),a
        ld l,a
        ld h,0
        or a                    ; the ring's left column: none at the screen's edge
        ld b,a
        call jump
        ld (l2_nl),a
        ld a,b
        or a
        jr z,.f
        dec a
.f:     ld (V_RS),a
        ld a,(V_W)              ; 16 columns a pair, up to the screen's edge
        ld d,a
        ld e,16
        mul d,e
        add hl,de
        ld a,h
        or a
        jr z,.e
        ld hl,256               ; not-address: columns
.e:     ld a,l
        or a
        call jump
        ld (l2_nr),a
        push hl
        ld a,h
        or a
        jr nz,.g
        inc l
.g:     ld a,(V_RS)
        ld e,a
        ld a,l
        sub e
        ld (V_RN),a             ; the ring's columns, 0 = 256
        pop hl
        ld a,(V_LEFT)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        add hl,hl               ; an LDI is two bytes
        ex de,hl
        ld hl,ldis+512          ; not-address: 256 LDIs
        or a
        sbc hl,de
        ld (l2_go+1),hl
        ld a,(V_S)
        or a
        call nz,ringabove
        ld a,(V_S)
        call setrow
        call trap
        GO_ON RK_COPY
        push hl
        ld hl,SITE_LOCAL_COPY + 3
        ex (sp),hl
        jp SITE_LOCAL_RECT_GET
; Z -> A = the opcode JR Z, NZ -> JR NZ: at l2_nl and l2_nr, where Z is never set
jump:   ld a,0x28               ; not-address: JR Z
        ret z
        ld a,0x20               ; not-address: JR NZ
        ret

; the ring: the rows above and below the rectangle and the columns beside it. The game does not copy there, and what the
; canvas holds outside a rectangle is no whole picture: only outline pixels come and go there, a figure's stay
ringabove: dec a
ringat: call setrow             ; row A
        ld a,(l2_h+1)
        ld h,a
        add a,L2ROW-CVROW
        ld d,a
        ld a,(V_RS)
        ld l,a
        ld e,a
        ld a,(V_RN)
        ld b,a
rp_p:   RINGPIX
        inc l
        inc e
        djnz rp_p
        ret
; the pages and addresses of row A, for l2row
setrow: ld (V_ROW),a
        ld h,a
        swapnib
        rrca
        and 7
        add a,CVPG
        nextreg 0x51,a
        add a,L2PG-CVPG
        nextreg 0x53,a
        ld a,h
        and 31
        or CVROW
        ld (l2_h+1),a
        ret

; row V_ROW from the canvas to the screen, V_ROW on. AF, BC, DE, HL lost
l2row:  ld a,(V_ROW)
        cp 192                  ; not-address: screen rows
        ret nc
l2_h:   ld h,0
        ld a,h
        add a,L2ROW-CVROW
        ld d,a
        ld a,(V_LEFT)
        ld l,a
        ld e,a
l2_go:  jp ldis
ldis:   DUP 256
        ldi
        EDUP
        ld a,1
        or a
l2_nr:  jr nz,.r                ; or JR Z: no column right of it
        jr .nr
.r:     RINGPIX
.nr:    ld a,(l2_h+1)
        ld h,a
        add a,L2ROW-CVROW
        ld d,a
        ld a,(V_LEFT)
        dec a
        ld l,a
        ld e,a
        ld a,1
        or a
l2_nl:  jr nz,.l                ; or JR Z: no column left of it
        jr .nl
.l:     RINGPIX
.nl:    ld a,(V_ROW)
        inc a
        ld (V_ROW),a
        ld b,a
        and 31
        jr z,l2_pg
        or CVROW
        ld (l2_h+1),a
        ret
l2_pg:    push bc
        call hlib_pace_tick     ; a whole screen takes over a frame
        pop bc
        ld a,b
        cp 192                  ; not-address: screen rows
        ret nc
        jp setrow

; local.rowend (JP, over LD SP,IX / INC H): reached with PG at slot 0 only. SP is in the game's buffer
h_row:  ld a,r
        ld (V_RR),a
        ld sp,STACKB
        exx
        call l2row
        exx
        ld a,(V_RR)
        add a,RK_ROW
        and 0x7F
hr_b7:  or 0                    ; bit 7 of R, put here by the copy hook
        ld r,a
        ld sp,ix
        inc h
        jp SITE_LOCAL_ROWEND + 3

; the ring's bottom row
lastrow: ld a,(V_ROW)
        cp 192                  ; not-address: screen rows
        ret nc
        jp ringat

; ---- the plotter ---------------------------------------------------------------------------------------------------
plot:   ld a,(SITE_LOCAL_GRAPHIC)
        ld l,a
        ld h,0
        ld a,(SITE_LOCAL_TABLE)      ; which of the two tables
        cp low SITE_LOCAL_SOLDIERS
        jr z,.t
        set 7,l
.t:     add hl,hl
        add hl,hl
        add hl,hl
        ld de,DIR
        add hl,de
        push hl
        pop ix
; the time: rows * the graphic's time a row
        ld a,(SITE_LOCAL_X)
        and 6
        ld e,(ix+6)
        jr z,.u
        ld e,(ix+7)             ; between two bytes
.u:     ld a,(SITE_LOCAL_Y)
        sub 191                 ; not-address: rows above the picture
        jr nc,.v
        xor a
.v:     ld b,a
        ld a,(V_BC+1)
        sub b
        ld d,a
        mul d,e                 ; 1/64 lines
        ld b,2
        bsrl de,b
        ld h,d
        ld l,e
        ld a,(V_CONT)
        cp 2
        jr nz,.nc
        bsrl de,b               ; the plotter runs in video memory: * 79/64
        add hl,de
        ld b,4
        bsrl de,b
        or a
        sbc hl,de
.nc:    ld de,C_PLOT
        add hl,de
        bit 7,h
        jr z,.pos
        ld hl,0
.pos:   ld (V_TGT),hl
; the picture
        ld a,(SITE_LOCAL_MIRROR)
        rla
        ld a,(ix+0)
        ld l,(ix+1)
        ld h,(ix+2)
        jr nc,.o
        ld a,(ix+3)
        ld l,(ix+4)
        ld h,(ix+5)
.o:     or a
        jp z,.go                ; a graphic the build does not know: nothing
        nextreg 0x53,a
        ld a,(hl)
        ld ixl,a                ; rows
        inc hl
        ld a,(hl)               ; 1: a figure, 0: what stays on the ULA
        inc hl
        ld c,(hl)               ; the figure's colour
        inc hl
        or a
        jr nz,.fig
        ld a,(V_ANY)
        or a
        jp z,.go                ; nothing to hide
        jr .d
.fig:   ld (V_ANY),a
.d:     ld a,c
        ld (.own+1),a
        ld a,(SITE_LOCAL_X)
        and 0xFE
        dec a
        ld ixh,a                ; column 0 of the picture: one left of the graphic
        inc a
        ld a,0x18               ; not-address: JR
        jr nz,.ne
        ld a,0x20               ; not-address: JR NZ, never taken behind XOR A
.ne:    ld (.edge),a
        ld a,(SITE_LOCAL_Y)
        ld b,a
        ld a,190                ; not-address: the picture's first row is one above the graphic's
        sub b
        jr nc,.in
        neg
        ld b,a                  ; rows above the screen
.sk:    push bc
.skr:   ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,0
        add hl,bc
        rla
        jr nc,.skr
        pop bc
        dec ixl
        jp z,.go
        djnz .sk
        xor a
.in:    ex de,hl
        call canrow
        ex de,hl                ; D = the canvas row
.rec:   ld a,(hl)               ; bit 7: the row's last run, bit 6: not over the figure's own colour, 0-5: column
        inc hl
        ld iyl,a
        ld c,(hl)               ; pixels
        inc hl
        and 0x3F
        add a,ixh
        ld e,a
        xor a
.edge:  jr .fit
        inc e                   ; column 255 here is the one left of the screen
        jr z,.cut
        dec e
        jr .fit
.cut:   or c
        jr z,.next
        inc hl
        dec c
.fit:   ld a,c
        or a
        jr z,.next
        add a,e
        jr c,.over
.ok:    ld b,0
        ld a,iyl
        add a,a
        jp m,.cond
        ldir
.next:  ld a,iyl
        rla
        jr nc,.rec
        inc d
        bit 6,d
        jr nz,.page
.rowd:  dec ixl
        jr nz,.rec
.go:    nextreg 0x53,PG3
        nextreg 0x51,ROMPG
        call trap
        GO_ON RK_PLOT
        ex af,af'
        ld a,(SITE_LOCAL_TOP)
        jp SITE_LOCAL_PLOTTER + 4
.over:  ld b,a                  ; A = pixels beyond the screen's right edge: left out (the game's own bytes there go
        ld a,c                  ; round to the left edge of the next row, in the original too)
        sub b
        ld c,a
        push bc
        ld b,0
        ldir
        dec d                   ; the address has gone into the next row
        pop bc
        ld c,b
        ld b,0
        add hl,bc
        jr .next
.cond:  ld a,(de)
.own:   cp 0
        jr z,.same
        ld a,(hl)
        ld (de),a
.same:  inc hl
        inc e
        dec c
        jr nz,.cond
        jr .next
.page:  ld a,(V_ROW)
        add a,32
        cp 192                  ; not-address: screen rows
        jr nc,.go
        ex de,hl
        and 0xE0
        call canrow
        ex de,hl
        jr .rowd

; ---- the wall tiles: 16 columns of whole tiles, from row SITE_LOCAL_Y down -----------------------------------------
wall:   ld a,(V_ANY)
        or a
        jr z,.go
        ld a,(SITE_LOCAL_TILES)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(SITE_LOCAL_X)
        and 0xF8
        ld e,a
        ld a,(SITE_LOCAL_Y)
        ld b,a
        ld a,191                ; not-address: the bottom screen row
        sub b
        jr c,.go
        call canrow
        ld d,TRANS
.row:   ld l,e
        DUP 15
        ld (hl),d
        inc l
        EDUP
        ld (hl),d
        dec c
        jr z,.go
        inc h
        bit 6,h
        jr z,.row
        ld a,(V_ROW)
        add a,32
        and 0xE0
        cp 192                  ; not-address: screen rows
        jr nc,.go
        call canrow
        jr .row
.go:    nextreg 0x51,ROMPG
        ld hl,(V_SP)            ; CALL local.attr.address, done by the way out
        dec hl
        ld (hl),high (SITE_LOCAL_WALL_ADDRESS + 3)
        dec hl
        ld (hl),low (SITE_LOCAL_WALL_ADDRESS + 3)
        dec hl
        ld (hl),high SITE_LOCAL_ATTR_ADDRESS
        dec hl
        ld (hl),low SITE_LOCAL_ATTR_ADDRESS
        ld (V_SP),hl
        ld hl,C_WALL            ; what the hook spends outside its window goes to the debt
        call hlib_debt_add
        ld hl,0
        ld a,RK_WALL
; the end of a hook that has done its work: HL = the time it stands for, A = R's part
quit:   push hl
        call set_r
        pop hl
        ld a,(V_CLK)
        call hlib_pace_wait
        ld sp,STACK-20          ; not-address: the registers saved at the entry
        REGS_ALT
        jp leave

; ---- the end of a game: one round of the melt ----------------------------------------------------------------------
; Eight rounds. In each the original shifts every byte of the screen's pixels, the even ones right, the odd ones left.
melt:   xor a
.row:   ld (V_ROW),a            ; rows in the order of memory
        ld b,a
        and 7
        jr nz,.w
        ld a,b
        or a
        call nz,.pace
.w:     ld a,(V_ROW)
        ld b,a
        and 0x38
        rrca
        rrca
        rrca
        ld c,a                  ; C = the line in the character
        ld a,b
        and 7
        add a,a
        add a,a
        add a,a
        or c
        ld c,a
        ld a,b
        and 0xC0
        or c                    ; A = the screen row
        ld e,a
        ld a,b                  ; HL = 0x4000 + 32 * count
        ld d,a
        ld l,e
        push hl
        ld e,32
        mul d,e
        ld hl,HW_SCREEN
        add hl,de
        ld b,16
.b:     srl (hl)
        inc l
        sla (hl)
        inc hl
        djnz .b
        pop hl
        ld a,l
        and 31
        or CVROW
        ld h,a
        ld a,l
        swapnib
        rrca
        and 7
        add a,L2PG
        nextreg 0x51,a
        ld l,0
        ld a,TRANS
        ld b,32
.s:     DUP 7
        cp (hl)
        jr nz,.shift
        inc l
        EDUP
        cp (hl)
        jr nz,.shift
        inc l
        djnz .s
.next:  ld a,(V_ROW)
        inc a
        cp 192                  ; not-address: screen rows
        jr nz,.row
        call .pace
        nextreg 0x51,ROMPG
        ld hl,(V_SP)
        dec hl
        ld (hl),high (SITE_LOCAL_MELT + 17)
        dec hl
        ld (hl),low (SITE_LOCAL_MELT + 17)
        ld (V_SP),hl
        ld hl,0x0044            ; not-address: AF, BC, HL as the original's loop leaves them
        ld (V_AF),hl
        ld l,h
        ld (V_BC),hl
        ld hl,HW_ATTR
        ld (STACK-8),hl
        ld hl,0
        ld a,RK_MELT
        jp quit
.shift: ld l,0
        ld ixl,16
.c:     ld a,l
        add a,7
        ld e,a
        ld d,h
        dec a
        ld l,a
        ld bc,7
        lddr                    ; the even byte's cell: right; DE = its first pixel
        ex de,hl
        ld (hl),TRANS
        ld a,l
        add a,8
        ld e,a
        ld d,h
        ld l,a
        inc l
        ld bc,7
        ldir                    ; the odd one's: left; DE = its last pixel
        ex de,hl
        ld (hl),TRANS
        inc l
        dec ixl
        jr nz,.c
        jp .next
.pace:  ld hl,C_MELT
        ld a,(V_CLK)
        call hlib_pace_wait
        jp hlib_pace_open

; ---- does this machine slow video memory down? 256 bytes copied onto themselves in the picture's lines at the game's
; speed: 24 lines without contention, over 30 with it. Once, before the first picture ------------------------------
probe:  ld bc,0
.w:     push bc
        call hlib_line
        pop bc
        inc bc
        bit 6,b
        ret nz                  ; no line counter
        ld a,h
        or a
        jr nz,.w
        ld a,l
        cp 100
        jr nc,.w
        push hl
        nextreg 0x07,0          ; speed: inside the hook: the copy is timed at 3.5 MHz
        ld hl,HW_ATTR
        ld d,h
        ld e,l
        ld bc,256
        ldir
        nextreg 0x07,3
        call hlib_line
        pop de
        or a
        sbc hl,de
        ld a,l
        cp 28
        ld a,1
        jr c,.s
        inc a
.s:     ld (V_CONT),a
        jp hlib_pace_open

        INCLUDE "lib/hlib_pace.asm"

; a row's time in 1/64 lines of 224 T (3.5 T), for 1-16 pairs of bytes: measured on the original's own routines
        MACRO ROWTIMES base,pair
.n = 1
        DUP 16
        db (base + .n * pair) / 350     ; not-address: hundredths of a T state
.n = .n + 1
        EDUP
        ENDM
tc_clear EQU $-1
        ROWTIMES 4019,1089
        ROWTIMES 4018,1089
tc_copy EQU $-1
        ROWTIMES 8035,3403
        ROWTIMES 7974,3163
code_end:
        ASSERT code_end <= DIR

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,L2PG
        ld b,12                 ; the screen and the canvas
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),TRANS
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        xor a
.c:     nextreg 0x41,a
        inc a
        jr nz,.c
        ld hl,colours           ; the entries kept for the lines and the soldiers: each its own
        ld b,5                  ; not-address: entries
.k:     ld a,(hl)
        nextreg 0x40,a
        inc hl
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .k
        nextreg 0x43,0
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,L2PG/2
        nextreg 0x14,TRANS
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the whole screen
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
        ret
; five near blacks: 0 and 1 the outlines of the soldiers and of the others, 4 black in a figure, 0x20 a soldier's body, 0x24 his inside
colours: db 0x00,0xB6, 0x01,0x00, 0x04,0x00, 0x20,0x00, 0x24,0xB6     ; not-address: entry, colour
setup_end:

        SAVEBIN "sfc_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sfc_page.bin",page,code_end-page
        SAVEBIN "sfc_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

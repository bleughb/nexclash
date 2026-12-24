; Video Pool (Oxford Computer Publishing 1985, 48K) - the seven balls and the aim cross as hardware sprites over the untouched table.
; Engine nexclash/video_pool.py, facts games/video_pool.md, sites docs/sites/video_pool.json (SITE_* names).
;
; The game draws a ball with XOR (0x9548: ball in A, place in 0x95D8 / 0x95D9): once to show it, once more at the same place to take it
; away. The stores of that drawer are NOPs in the build: it runs on with its own registers, R and time, the screen keeps the table.
; Hooks:
;   e_draw           a ball drawn: an entry (ball, x, y) in a list is switched on or off, as the XOR did, and its sprites with it.
;   e_lift           the first half of a move: the entry is lifted, its sprites stay until the second half sets them down elsewhere.
;   e_move           the same at the moving balls; one just potted (bit 5 of its flags) gets no second half: it goes at once.
;   A ball in the panel (above line 40) is the game's own picture: its six stores are back while such a ball is drawn, no sprite is made.
;   e_xdraw, e_xlift the same for the aim cross (0x9371), ball number 7; its lines are drawn by a routine the gauge and the panel use too,
;                    so its three stores are NOPs only while the cross is drawn.
;   e_row            a line of cells of the table is cleared: the balls in it go. e_ca, e_cb, e_cc: the whole screen is cleared, here in the
;                    game's place, a third at a time, and the figures of each third go when half its lines are black.
;   e_int            the interrupt begins: what could not be shown under the beam is shown now, and a lifted figure never set down goes.
; A ball's sprites are written while the beam is on none of the lines they leave or come to: at once, or at the next interrupt; a routine
; that runs outside the interrupt (its handler cut to EI / RET) waits those few lines instead.
; Hook code and data: 0x6000 on, free in the whole recording. R: every hook leaves it as the original would.
        DEVICE ZXSPECTRUMNEXT

        DEFINE HLIB_IFF_FIXED_R
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

N_ENT     EQU 17                                ; not-address: 16 balls and the cross
PANEL_END EQU 40                                ; not-address: a ball that starts above this line stands in the panel
CROSS     EQU 7                                 ; not-address: the cross's number
PAT_RIGHT EQU 8                                 ; not-address: pattern halves: a ball's outline right of its 16 columns
PAT_FOOT  EQU 9                                 ; not-address: ... and under its 16 lines

K_DRAW    EQU 95                                 ; not-address: refresh count
K_LIFT    EQU 95                                 ; not-address: refresh count
K_MOVE    EQU 92                                 ; not-address: refresh count
K_GONE    EQU 92                                 ; not-address: refresh count
K_PAN     EQU 94                                 ; not-address: refresh count: a ball in the panel, from each of the four ways in
K_PANL    EQU 95                                 ; not-address: refresh count
K_PANM    EQU 92                                 ; not-address: refresh count
K_PANG    EQU 92                                 ; not-address: refresh count
K_PEND    EQU 95                                 ; not-address: refresh count
W_DRAW    EQU 224                               ; not-address: rounds of a waiting loop: a draw takes the original's time
W_CROSS   EQU 230                               ; not-address: ... the cross
K_DONE    EQU 108                                 ; not-address: refresh count
K_XDRAW   EQU 100                                 ; not-address: refresh count
K_XLIFT   EQU 101                                 ; not-address: refresh count
K_XEND    EQU 105                                 ; not-address: refresh count
K_ROW     EQU 88                                 ; not-address: refresh count
K_WIPE    EQU 85                                 ; not-address: refresh count
K_CLR     EQU 89                                 ; not-address: refresh count
K_LATE    EQU 125                                 ; not-address: refresh count
K_INT     EQU 114                                 ; not-address: refresh count

; interrupts off (the state found on the stack), 28 MHz. The stack: HL, DE, BC, A = I and the state in F, AF.
        MACRO ENTER
        push af
        ld (V_BALL),a
        HLIB_IFF_DI
        push af
        push bc
        push af
        pop bc
        ld a,c                                  ; P/V: interrupts were on: a routine outside the interrupt, it may wait for the beam
        rrca
        rrca
        and 1
        ld (V_WAIT),a
        ld (V_IFF),a
        ld a,r
        ld (V_R0),a
        push de
        push hl
        HLIB_SPEED_IN_ABC V_SPD
        ENDM

; the caller's speed in A; no variable of a finished hook is left at zero, the value the game's empty memory has here
        MACRO PARK reg
        ld a,(V_SPD)
        ld reg,a
        ld a,1
        ld (V_SPD),a
        ld (V_R0),a
        ld (V_WAIT),a
        ld (V_IFF),a
        ld (V_NUM),a
        ld (V_BALL),a
        ld a,reg
        ENDM

        MACRO LEAVE k, fast
        ld a,(V_IFF)                            ; one EI more below
        neg
        add a,k
        ld h,a
        ld a,(V_R0)
        ld l,a
        add a,h
        and 0x7F
        ld h,a
        ld a,l
        and 0x80
        or h
        ld r,a
        IF fast == 0
        PARK h
        nextreg 0x07,a
        ENDIF
        pop hl
        pop de
        pop bc
        pop af
        HLIB_IFF_EI
        pop af
        ENDM

        ORG SITE_LOCAL_HOOKS

; one draw: in the panel the game's own drawing, else entry and sprites (lift = 1: the first half of a move)
        MACRO ROUTE lift, k, kp
        push af
        ld a,(SITE_LOCAL_BALL_X + 1)
        cp PANEL_END
        jr nc,.t
        pop af
        ENTER
        ld a,0xAE                               ; XOR (HL)
        ld h,0x77                               ; not-address: LD (HL),A
        call stores
        LEAVE kp, 1
        jp panel
.t:     pop af
        ENTER
        ld a,lift
        call ball
        LEAVE k, 1
        ENDM

        MACRO WAITED k
        ld b,W_DRAW
.w:     ex (sp),hl                              ; 51 T at 28 MHz a round
        ex (sp),hl
        djnz .w
        PARK b
        nextreg 0x07,a
        ld a,r
        ld b,a
        add a,(k - 3 * W_DRAW) & 0x7F
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret
        ENDM

e_lift: ROUTE 1, K_LIFT, K_PANL
        jp drawn

e_move: bit 5,(ix + 13)                         ; not-address: the ball's flags: bit 5 potted
        jp nz,e_gone
        ROUTE 1, K_MOVE, K_PANM
        jp drawn
e_gone: ROUTE 0, K_GONE, K_PANG
        jp drawn

e_draw: ROUTE 0, K_DRAW, K_PAN
drawn:  ld d,0                                  ; the silent drawer at 28 MHz, then the rest of the time it took
        ld b,d
        call SITE_PLOTTER_ENTRY + 3
        push af
        push bc
        WAITED K_DONE

panel:  ld d,0                                  ; the drawer with its stores
        ld b,d
        call SITE_PLOTTER_ENTRY + 3
        push af
        push bc
        push hl
        xor a
        ld h,a
        call stores
        pop hl
        WAITED K_PEND

; the drawer's three XOR (HL) = A and three LD (HL),A = H: both 0 = silent
stores: ld (SITE_PLOTTER_WRITE + 2),a
        ld (SITE_PLOTTER_WRITE + 7),a
        ld (SITE_PLOTTER_WRITE + 12),a
        ld a,h
        ld (SITE_PLOTTER_WRITE + 3),a
        ld (SITE_PLOTTER_WRITE + 8),a
        ld (SITE_PLOTTER_WRITE + 13),a
        ret

        MACRO CROSSED lift, k
        ENTER
        ld de,(SITE_LOCAL_CROSS_X)
        ld b,CROSS
        ld a,lift
        call switch
        xor a                                   ; the line drawer's three stores: NOP
        ld (SITE_LOCAL_LINE_FIRST + 2),a
        ld (SITE_LOCAL_LINE_NEXT + 3),a
        ld (SITE_LOCAL_LINE_LAST + 2),a
        LEAVE k, 1
        ld de,(SITE_LOCAL_CROSS_X)
        call SITE_LOCAL_AIM_CROSS + 4
        push af
        ld a,0x77                               ; LD (HL),A
        ld (SITE_LOCAL_LINE_FIRST + 2),a
        ld (SITE_LOCAL_LINE_NEXT + 3),a
        ld (SITE_LOCAL_LINE_LAST + 2),a
        push bc
        ld b,W_CROSS
.w:     ex (sp),hl                              ; 51 T at 28 MHz a round
        ex (sp),hl
        djnz .w
        PARK b
        nextreg 0x07,a
        ld a,r
        ld b,a
        add a,(K_XEND - 3 * W_CROSS) & 0x7F
        xor b
        and 0x7F
        xor b
        pop bc
        ld r,a
        pop af
        ret
        ENDM
e_xdraw: CROSSED 0, K_XDRAW
e_xlift: CROSSED 1, K_XLIFT

; ---- clears -----------------------------------------------------------------------------------------------------------------------------
        MACRO GO from, to, k
        ENTER
        ld de,from * 256 + to
        call hide_sprites
        LEAVE k, 0
        ENDM

e_row:  ENTER                                   ; H = the line of the cells just cleared
        ld d,0
        ld e,h
        inc e
        call hide_sprites
        LEAVE K_ROW, 0
        ld a,8                                  ; not-address: as the game has it
        add a,h
        ret

wipe:   ld hl,HW_SCREEN
        ld de,HW_SCREEN + 1
        ld bc,0x03FF                            ; not-address: half a third of the screen
        ld (hl),0
        ldir
        GO 0, 56, K_CLR                         ; not-address: figures more than half in the first third
        ld bc,0x0800                            ; not-address: a third of the screen
        ldir
        GO 56, 120, K_CLR                       ; not-address: ... in the second
        ld bc,0x0800                            ; not-address: a third of the screen
        ldir
        GO 120, 192, K_WIPE                     ; not-address: ... in the last
        ld bc,0x0400                            ; not-address: the last half
        ldir
        ret
e_ca:   call wipe
        jp SITE_SCREEN_CLEAR + 13
e_cb:   call wipe
        jp SITE_LOCAL_CLEAR_END + 13
e_cc:   call wipe
        jp SITE_LOCAL_CLEAR_INTRO + 13

; ---- the interrupt: DI / PUSH AF / PUSH BC ------------------------------------------------------------------------------------------------
e_int:  di
        push af
        push bc
        ld a,(V_LATE)
        dec a
        call nz,late
        ld a,(V_LIFT)                           ; no second half came: it goes
        inc a
        call nz,late
        ld a,r
        ld b,a
        add a,K_INT
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        push af
        push bc
        jp SITE_IRQ_HANDLER + 3

late:   ld a,r                                  ; what R was, back at the end
        push af
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,1
        ld (V_LATE),a
        xor a
        ld (V_WAIT),a
        call settle
        ld hl,ENT + 3
        ld b,N_ENT
.l:     bit 0,(hl)
        jr z,.n
        push bc
        push hl
        ld a,N_ENT
        sub b
        call show
        pop hl
        pop bc
.n:     ld a,l
        add a,4
        ld l,a
        djnz .l
        ld a,1
        ld (V_WAIT),a
        ld (V_NUM),a
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop af
        ld b,a
        add a,K_LATE
        xor b
        and 0x7F
        xor b
        ld r,a
        ret

; ---- A = 1: first half of a move. The ball's number is A of the caller, its place the game's own variables --------------------------------------
ball:   ld c,a
        ld de,(SITE_LOCAL_BALL_X)
        ld a,(V_BALL)
        ld b,a
        ld a,c
; ---- B = number, E = x, D = y, A = lift: the entry goes on or off --------------------------------------------------------------------------------
switch: ld c,a
        ld a,b
        or 0xC0                                 ; not-address: on, and never zero
        ld b,a
        inc e                                   ; x + 1: never zero
        ld hl,ENT
        ld a,N_ENT
.s:     push af
        ld a,(hl)
        cp b
        jr nz,.no
        inc l
        ld a,(hl)
        inc l
        cp e
        jr nz,.no2
        ld a,(hl)
        cp d
        jr nz,.no2
        dec l
        dec l
        jr .is
.no2:   dec l
        dec l
.no:    ld a,l
        add a,4
        ld l,a
        pop af
        dec a
        jr nz,.s
; not on: a new entry, or the lifted one set down
        ld a,(V_LIFT)
        cp 0xFF
        jr z,.new
        push af
        add a,a
        add a,a
        add a,ENT & 0xFF
        ld l,a
        ld h,ENT >> 8
        ld a,(hl)
        or 0x80
        cp b
        jr z,.down
        pop af
        call settle                             ; another ball: the lifted one is gone
.new:   ld hl,ENT + 4 * (N_ENT - 1)
        ld a,b
        cp 0xC0 + CROSS
        ld a,N_ENT - 1
        jr z,.put
        ld hl,ENT
        xor a
.fr:    bit 7,(hl)
        jr z,.put
        inc l
        inc l
        inc l
        inc l
        inc a
        cp N_ENT - 1
        jr nz,.fr
        ld hl,V_LOST
        inc (hl)
        ret
.down:  ld a,0xFF
        ld (V_LIFT),a
        pop af
.put:   ld (hl),b
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        jr show
; on: off, or lifted
.is:    pop af
        neg
        add a,N_ENT                             ; its number
        res 7,(hl)
        push af
        push bc
        call settle
        pop bc
        pop af
        bit 0,c
        jr z,show
        ld (V_LIFT),a
        ret

; ---- a lifted ball that was not set down is gone -----------------------------------------------------------------------------------------------------
settle: ld a,(V_LIFT)
        cp 0xFF
        ret z
        push bc
        push de
        call show
        pop de
        pop bc
        ld a,0xFF
        ld (V_LIFT),a
        ret

; ---- entry A to its sprites, if the beam is on none of their lines ---------------------------------------------------------------------------------------
show:   ld (V_NUM),a
        add a,a
        add a,a
        add a,ENT & 0xFF
        ld l,a
        ld h,ENT >> 8
        push hl                                 ; HL = entry, DE = what is on show
        ld de,HWT - ENT
        add hl,de
        ex de,hl
        pop hl
.w:     ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        jr nz,.go
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld c,a
        push hl
        call near
        ex de,hl
        call nc,near
        ex de,hl
        pop hl
        jr nc,.go
        ld a,(V_WAIT)
        or a
        jr nz,.w
        inc l
        inc l
        inc l
        ld (hl),3                               ; not now: at the next interrupt
        ld a,2
        ld (V_LATE),a
        ret
.go:    push hl
        ldi
        ldi
        ldi
        ld (hl),2
        pop hl
        ld a,(V_NUM)
        ld c,a
        add a,a
        add a,c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        ld b,(hl)
        inc l
        ld e,(hl)
        dec e
        inc l
        ld d,(hl)
        bit 7,b
        jr z,.off
        ld a,b
        and 7
        cp CROSS
        jr z,.cross
        ld l,a
        ld a,e
        add a,31                                ; not-address: 32 - 1: the outline's column
        call .place
        ld a,e
        add a,47                                ; not-address: 32 + 15: the outline's other column
        ld l,PAT_RIGHT
        call .place
        ld a,d
        add a,16
        ld d,a
        ld a,e
        add a,31                                ; not-address: as above
        ld l,PAT_FOOT
; A = sprite x (carry: 256 more), D = the ball's y, B = its number, L = pattern half
.place: push de
        out (c),a
        ld a,0
        rla
        ld h,a
        ld a,d
        add a,31                                ; not-address: as above
        out (c),a
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        or h
        out (c),a
        ld a,l
        srl a
        ld h,a
        ld a,0x80
        jr nc,.h
        ld a,0xC0
.h:     push af
        ld a,h
        or 0xC0
        out (c),a
        pop af
        out (c),a
        pop de
        ret
.cross: ld l,a
        ld a,d
        sub 6                                   ; not-address: the pattern's centre, 7, less the 1 of a ball
        ld d,a
        ld a,e
        add a,25                                ; not-address: 32 - 7
        call .place
        call .none
        jr .none
.off:   call .none
        call .none
.none:  xor a
        out (c),a
        out (c),a
        out (c),a
        ld a,0x40                               ; hidden, still 5 bytes
        out (c),a
        xor a
        out (c),a
        ret

; carry: line C is one of those of the entry at HL, if it is on (y - 3 .. y + 17). HL kept
near:   bit 7,(hl)
        ret z                                   ; (BIT leaves the carry: it is clear here, see show)
        push hl
        inc l
        inc l
        ld a,(hl)
        pop hl
        sub 3
        jr nc,.p
        xor a
.p:     ld b,a
        ld a,c
        sub b
        ccf
        ret nc                                  ; above it
        cp 21                                   ; not-address: 16 lines, the outline and what is drawn ahead
        ret

; ---- entries with D <= y < E go ----------------------------------------------------------------------------------------------------------------------------------
hide_sprites:   ld a,1
        ld (V_WAIT),a
        ld hl,ENT
        ld b,N_ENT
.l:     bit 7,(hl)
        jr z,.n
        inc l
        inc l
        ld a,(hl)
        dec l
        dec l
        cp d
        jr c,.n
        cp e
        jr nc,.n
        res 7,(hl)
        push bc
        push de
        push hl
        ld a,N_ENT
        sub b
        call show
        pop hl
        pop de
        pop bc
.n:     inc l
        inc l
        inc l
        inc l
        djnz .l
        jp settle

; (none of these starts as a run of zeros: a comparison with the original tells them from the game's empty memory)
V_SPD:  DB 1
V_R0:   DB 1
V_LATE: DB 1                                    ; 2 = an entry waits for the interrupt
V_WAIT: DB 1
V_IFF:  DB 1
V_LIFT: DB 0xFF                                 ; number of the lifted entry
V_NUM:  DB 1
V_LOST: DB 1                                    ; 1 + draws with no place in the list: never in the recording
V_BALL: DB 1
        DB 0xA5                                 ; not-address: a mark behind them, never zero
        ALIGN 256
ENT:                                            ; on (bit 7) and number, x, y, waits (bit 0)
        DUP N_ENT
        DB 0x40, 1, 1, 2
        EDUP
        ALIGN 128
HWT:                                            ; the same, as the sprites show it
        DUP N_ENT
        DB 0x40, 1, 1, 1
        EDUP
hooks_end:

; ---- start-up, from the loader's stub -------------------------------------------------------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,pats
        ld c,0x5B
        ld a,5                                  ; not-address: 10 halves of 128 bytes
.b:     ld b,0
        otir
        dec a
        jr nz,.b
        nextreg 0x1C,2                          ; sprites clipped at the picture
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, in front of the ULA; the higher number in front
        ret
; Palette rows, one a figure: index 1 its one fixed colour, 3 the outline. The engine's KINDS hold the same (verify compares them).
OUTLINE   EQU 0x00                              ; not-address: black
        MACRO FIGSET ink
        DB 0, ink, 0, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        ENDM
figpal: FIGSET 0xB6                             ; not-address: 0 the cue ball: dark white (the owner's player colour)
        FIGSET 0x02                             ; not-address: 1 blue
        FIGSET 0xA0                             ; not-address: 2 red
        FIGSET 0x02                             ; not-address: 3 blue
        FIGSET 0xA0                             ; not-address: 4 red
        FIGSET 0x02                             ; not-address: 5 blue
        FIGSET 0xA0                             ; not-address: 6 red
        FIGSET 0x1C                             ; not-address: 7 the aim cross: the bright green it has on the cushions
        DUP 8
        FIGSET 0xB6                             ; not-address: 8-15 not used
        EDUP
pats:                                           ; 10 x 128 bytes from the engine

setup_end:
        SAVEBIN "vpool_hooks.bin",SITE_LOCAL_HOOKS,hooks_end-SITE_LOCAL_HOOKS
        SAVEBIN "vpool_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

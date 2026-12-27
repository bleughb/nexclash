; Bounty Bob Strikes Back! (U.S. Gold, 1985, 48K): the hooks. Facts: games/bounty_bob_strikes_back.md; the game's places:
; docs/sites/bounty_bob_strikes_back.json (SITE_...). The game's own draw bodies run on, but the ones that draw figures
; store the scenery's bytes back (CP in place of XOR / OR: the same time, R and registers), so the screen holds the
; scenery alone; the figures are ready-made patterns, all in sprite memory from the start.
; local.xor.body draws and erases with the same call: a picture at its place comes in when it is not there, and goes when
; it is. Pictures with no entry in PICT (digits, floor flash, prizes, arrows) take the game's own body unchanged.
; The game's stack has 19 free bytes below its lowest SP: a hook pushes AF, BC (and one word for a moment) on it, then
; runs on its own stack in the state page (at slot 6 while it runs). R is put back: the game draws its chances from it.

        DEVICE ZXSPECTRUMNEXT

SPAGE   EQU 25                  ; not-address: Next page of the state and its code
LIB     EQU 26                  ; not-address: Next page of the patterns (two pages)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
PSLOT   EQU 0x57                ; not-address: NextReg of MMU slot 7
NLIVE   EQU 40                  ; not-address: places in the list (two sprites each: 2i, 2i + 1)
CAGESPR EQU 100                 ; not-address: the hoist cage's sprites
CANSPR  EQU 104                 ; not-address: the cannon's sprites
BOBSPR  EQU 124                 ; not-address: Bob's sprites, in front of all
CROP    EQU 124                 ; not-address: the four patterns of a cut Bob
CROP2   EQU 120                 ; not-address: and four more: written while the first four are on show, and the other way
CANNON  EQU 115                 ; not-address: the cannon's graphic number
CAGE    EQU 63                  ; not-address: the cage's
ST      EQU 6*0x2000            ; not-address: slot 6's first byte
LIBAT   EQU 7*0x2000            ; not-address: slot 7's first byte
V_PG    EQU ST+0                ; not-address: the game's page of slot 6
V_SPD   EQU ST+1                ; not-address: the caller's speed
V_RB    EQU ST+2                ; not-address: R as the entry read it
V_RS    EQU ST+3                ; not-address: R for the exit to set
V_SP    EQU ST+4                ; not-address: the game's SP (AF, BC pushed)
V_X     EQU ST+6                ; not-address: sprite x of the figure
V_Y     EQU ST+8                ; not-address: sprite y of the figure
V_S     EQU ST+9                ; not-address: the picture's shift
V_P     EQU ST+10               ; not-address: the pattern in work
V_OVF   EQU ST+11               ; not-address: figures with no place in the list (a count)
V_TGT   EQU ST+12               ; not-address: the window's target, 1/16 lines
V_RET   EQU ST+14               ; not-address: the XOR body's caller
V_RISE  EQU ST+16               ; not-address: character rows a new level has still to rise (its figures stand so much lower)
V_P7    EQU ST+17               ; not-address: the game's page of slot 7
V_LO    EQU ST+18               ; not-address: cut Bob: his first pattern line kept
V_HI    EQU ST+19               ; not-address: cut Bob: the line after his last
V_BOB   EQU ST+20               ; not-address: the XORed Bob: on, address 2, graphic, shift, first line, lines
V_CAGE  EQU ST+27               ; not-address: the cage: on, address 2, shift
V_CAN   EQU ST+31               ; not-address: the cannon: the same
V_BPEND EQU ST+35               ; not-address: Bob wiped and still on show: the pass marks seen since, plus 1
V_LAST  EQU ST+36               ; not-address: end of the bytes a screen clear empties (from V_BOB)
V_CROP  EQU ST+36               ; not-address: the cut Bob's patterns in use
KP      EQU ST+0x40             ; not-address: 40: a listed figure wiped and still on show: the pass marks seen since, plus 1
KIXL    EQU ST+0x68             ; not-address: 40: the game's IX at its draw (the figure's record): low
KIXH    EQU ST+0x90             ; not-address: 40: high
KROW    EQU ST+0xB8             ; not-address: 40: its palette row
IXG     EQU STK-6               ; not-address: the game's IX on the hooks' stack (ENTER's third push)
KL      EQU ST+0x100            ; not-address: the list: address low; + 0x40 high (0: free), + 0x80 graphic, + 0xC0 shift
SHH     EQU ST+0x200            ; not-address: 128: the fifth byte of each sprite on show (0: off)
SHY     EQU ST+0x280            ; not-address: 128: its y, low byte
HLIB_V_PACE EQU ST+0x300        ; not-address: 26 bytes of the pace library's state (zero at start)
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
T_FIX   EQU 160                 ; not-address: T at 3.5 MHz the window leaves out
UNMEAS  EQU 9                   ; not-address: a debt hook's 3.5 MHz entry and exit, 1/16 lines
STK     EQU ST+0x3F0            ; not-address: the hooks' own stack (grows down from here)
PICT    EQU ST+0x400            ; not-address: 256 x 8: kind (1 list, 2 cage, 3 cannon, 4 Bob), first pattern, palette row x 16, 0, sprites
                                ;   across, down, address of the shift byte in the graphic's record
PCODE   EQU ST+0xC00            ; not-address: the page's code

; R: the entry reads R at a fixed count of fetches from the site, the exit sets it: the original's at the resume point.
D_ALL   EQU (0-46-9)&0x7F       ; not-address: R delta of every hook
D_PASS  EQU (0-46-8)&0x7F       ; not-address: the pass hook: no JP back, the CALL's routine is jumped to
D_XOR   EQU (0-46-10)&0x7F      ; not-address: the same where one more jump chooses the body
D_BACK  EQU (0-34-9)&0x7F       ; not-address: R delta of xr_back
D_BLD   EQU 0x7F-4              ; not-address: R delta of e_build

; The hooks stand below every ROM byte the game can read: a figure above the screen's top has its plot address in the ROM,
; 0x3800-0x3FFF (the game's own screen address sum), where it must find Sinclair's bytes (0xFF, then the characters).
        ORG 0x2800              ; not-address: the alt ROM image's hook origin (module ROM_ORG)
; ENTER: AF, BC on the game's stack (and one word for a moment), the caller's speed read, 28 MHz, the state page at
; slot 6, the game's SP kept, the hooks' own stack, every other register saved there, R read.
        MACRO ENTER
        push af
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)                ; NextReg 7: bits 1:0 the caller's programmed speed (card patch.restore-speed)
        nextreg 7,3
        and 3
        push af
        dec b
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        pop af
        ld (V_SPD),a
        dec b
        ld a,7
        out (c),a               ; NextReg 7 selected again, as every hook leaves it
        ld (V_SP),sp
        ld sp,STK
        push hl
        push de
        push ix
        push iy
        exx
        push hl
        push de
        push bc
        exx
        ld a,r
        ld (V_RB),a
        ENDM
; LEAVE: every register back, the game's SP and page, R as rset left it, the caller's speed last.
        MACRO LEAVE delta
        ld a,delta
        call rset
        exx
        pop bc
        pop de
        pop hl
        exx
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(V_SPD)
        ld b,a
        ld a,(V_PG)
        ld c,a
        ld a,(V_RS)
        ld sp,(V_SP)
        ld r,a
        ld a,c
        nextreg SSLOT,a
        ld a,b
        nextreg 7,a
        pop bc
        pop af
        ENDM

; ---- local.xor.body: LD DE,(at) -> JP e_xor / NOP. A pace window opens at the entry; the caller's return slot gets xr_back
; and the body runs at 28 MHz; xr_back waits the window out to the original body's time and gives the speed back last.
; AF is dead at the body: the carry in its saved copy says which body runs (set: the one that leaves the screen alone).
e_xor:  ENTER
        call hlib_pace_open
        call xor_main
        call xpre
        ld a,D_XOR
        call rset
        exx
        pop bc
        pop de
        pop hl
        exx
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(V_PG)
        ld c,a
        ld a,(V_SPD)
        ld a,(V_RS)
        ld sp,(V_SP)
neg_r:  ld r,a
        ld a,c
        nextreg SSLOT,a
        ld a,3                  ; not-address: 28 MHz for the body
        nextreg 7,a
        pop bc
        pop af
        jr c,xbare
        ld de,(SITE_LOCAL_PLOT_AT)
        jp SITE_LOCAL_XOR_BODY+4
; the game's XOR body (0x8CD9-0x8D07) with CP (HL) for XOR (HL): what it reads it stores again
xbare:  ld de,(SITE_LOCAL_PLOT_AT)
        jp xb_go
xb_go:  ld hl,(SITE_LOCAL_PLOT_DATA)
        ld a,(SITE_LOCAL_PLOT_ROWS)
        ld c,a
xb_r:   ld a,(SITE_LOCAL_PLOT_WIDTH)
        ld b,a
        push de
xb_b:   ld a,(de)
neg_bare:
        cp (hl)
        ld (de),a
        inc hl
        inc de
        djnz xb_b
        pop de
        inc d
        ld a,d
        and 7
        jp nz,xb_n
        ld a,e
        add a,32                ; not-address: a character row on
        ld e,a
        jp c,xb_n
        ld a,d
        sub 8
        ld d,a
xb_n:   dec c
        jp nz,xb_r
        ret

; xr_back: the body's RET (28 MHz, SP one word above the caller's slot): slot back, window waited out, R as the
; original's at its return (D_BACK), the caller's speed back last, RET to the caller.
xr_back:
        dec sp
        dec sp
        push af
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        dec b
        ld a,7
        out (c),a
        ld (V_SP),sp
        ld sp,STK
        push hl
        push de
        push ix
        push iy
        exx
        push hl
        push de
        push bc
        exx
        ld a,r
        ld (V_RB),a
        call xr_main
        ld a,D_BACK
        call rset
        exx
        pop bc
        pop de
        pop hl
        exx
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(V_SPD)
        ld b,a
        ld a,(V_PG)
        ld c,a
        ld a,(V_RS)
        ld sp,(V_SP)
        ld r,a
        ld a,c
        nextreg SSLOT,a
        ld a,b
neg_spd:
        nextreg 7,a
        pop bc
        pop af
        ret

; ---- local.pass: CALL the main loop's first routine -> CALL e_pass: once a pass, what was wiped a whole pass ago and not drawn
; again leaves the screen (a figure wiped and drawn again keeps its sprite until the draw moves it: no flicker).
e_pass: ENTER
        call pass_w
        LEAVE D_PASS
        jp SITE_LOCAL_FIRST_ROUTINE

; ---- local.bob.body: LD IY,(back) -> JP e_bob / NOP; its own store leaves the scenery (local.bob.composite) ---------------
e_bob:  ENTER
        call bob_w
        LEAVE D_ALL
        ld iy,(SITE_LOCAL_PLOT_BACK)
        jp SITE_LOCAL_BOB_BODY+4

; ---- local.bob.putback: LD HL,(save) -> JP e_put; local.bob.dying: LD IX,(mask) -> JP e_die / NOP -------------------------
e_put:  ENTER
        call hide_w
        LEAVE D_ALL
        ld hl,(SITE_LOCAL_PLOT_SAVE)
        jp SITE_LOCAL_BOB_PUTBACK+3
e_die:  ENTER
        call drop_w
        LEAVE D_ALL
        ld ix,(SITE_LOCAL_PLOT_MASK)
        jp SITE_LOCAL_BOB_DYING+4

; ---- screen.clear: LD HL,screen -> JP e_clr; local.screen.scroll: LD A,8 / LD (lines),A -> JP e_scr / NOP / NOP -----------
e_clr:  ENTER
        call clr_w
        LEAVE D_ALL
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+3
e_scr:  ENTER
        call scr_w
        LEAVE D_ALL
        ld a,8
        ld (SITE_LOCAL_SCROLL_LINES),a
        jp SITE_LOCAL_SCREEN_SCROLL+5

; ---- local.build.draw.call: the level build's CALL plotter.entry -> CALL e_build. The build draws the cannon once by
; overwrite before the game XORs it about: it comes in as a sprite and the draw body is a RET for this call.
e_build:
        ld a,r
        ld d,a
        add a,D_BLD
        xor d
        and 0x7F
        xor d
        ld r,a
        ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        cp CANNON
        jp nz,SITE_PLOTTER_ENTRY
        ld hl,(SITE_LOCAL_PLOT_DISPATCH+1)
        push hl
        ld hl,SITE_LOCAL_PLOT_DISPATCH+3
        ld (SITE_LOCAL_PLOT_DISPATCH+1),hl
        call SITE_PLOTTER_ENTRY
        pop hl
        ld (SITE_LOCAL_PLOT_DISPATCH+1),hl
        ENTER
        call can_w
        LEAVE D_ALL
        ret
rom_end:

; ---- the state page's code ----------------------------------------------------------------------------------------------
        ORG PCODE
rset:   ld c,a
        ld a,(V_RB)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (V_RS),a
        ret

; pict: IX = the graphic's PICT entry, A = its kind, Z: none
pict:   ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,PICT
        add hl,de
        push hl
        pop ix
        ld a,(ix+0)
        or a
        ret

; place: V_X, V_Y, V_S from the plot's address and the graphic's own shift byte (margin: 1 dot left and above)
place:  ld l,(ix+6)
        ld h,(ix+7)
        ld a,(hl)
        and 7
        ld (V_S),a
        ld de,(SITE_LOCAL_PLOT_AT)
        ld c,a
        ld a,e
        and 31                  ; not-address: the byte column
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,0
        add hl,bc
        ld bc,31                ; not-address: sprite coordinates begin 32 dots outside the screen; less the margin
        add hl,bc
        ld (V_X),hl
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,d
        and 7
        or b
        add a,31                ; not-address: the same for y; a figure one line above the screen wraps to 30
neg_y:  ld (V_Y),a
        ret

xor_main:
        call pict
neg_none:
        jr z,xm_own
        ld hl,(V_SP)
        ld de,5
        add hl,de
        ld a,(hl)
        cp 0xC0                 ; not-address: callers up there: the high-score screen's machine, left as the original
        jr nc,xm_own
        call place
        call xor_go
        jr c,xm_own             ; no place left in the list: the game's own body draws, and erases, this one
        ld hl,(V_SP)
        inc hl
        inc hl
        set 0,(hl)
        ret
xm_own: ld hl,(V_SP)
        inc hl
        inc hl
        res 0,(hl)
        ret

xor_go: ld a,(ix+0)
        dec a
        jr z,x_list
        ld hl,V_CAGE
        ld c,CAGESPR
        dec a
        jr z,single
        ld hl,V_CAN
        ld c,CANSPR
        dec a
        jr z,single
        jp x_bob

; single: one figure of its kind (HL its state, C its first sprite): the same place again: wiped, it stays on show; else
; on there. State: 0 off, 1 on, 2 up: wiped, and the pass marks seen since.
single: ld a,(hl)
        dec a
        jr nz,sg_on
        push hl
        inc hl
        ld de,(SITE_LOCAL_PLOT_AT)
        ld a,(hl)
        cp e
        jr nz,sg_mv
        inc hl
        ld a,(hl)
        cp d
        jr nz,sg_mv
        inc hl
        ld a,(V_S)
        cp (hl)
        jr nz,sg_mv
        pop hl
        ld (hl),2
        or a
        ret
sg_mv:  pop hl
sg_on:  ld (hl),1
        inc hl
        ld de,(SITE_LOCAL_PLOT_AT)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(V_S)
        ld (hl),a
        ld a,c
        jp show

; x_list: mutants and lifts. A draw at the place of a listed figure wipes it (it stays on show); any other draw takes over the
; sprites of a wiped figure with the same record (IX) and palette row, else a free place. Carry: no place left.
x_list: ld hl,KL
        ld bc,NLIVE
xl_s:   ld a,(SITE_LOCAL_PLOT_AT)
        cpir
        jr nz,xl_add
        push hl
        dec l
        call xl_cmp
        ld a,l
        pop hl
neg_find:
        jp z,xl_off
        ld a,b
        or c
        jr nz,xl_s
xl_add: ld de,(IXG)
        ld c,(ix+2)
        ld hl,KP
        ld b,NLIVE
xa_s:   ld a,(hl)
        or a
        jr z,xa_n
        push hl
        ld a,l
        add a,KIXL-KP
        ld l,a
        ld a,(hl)
        cp e
        jr nz,xa_no
        ld a,l
        add a,NLIVE
        ld l,a
        ld a,(hl)
        cp d
        jr nz,xa_no
        ld a,l
        add a,NLIVE
        ld l,a
        ld a,(hl)
        cp c
        jr nz,xa_no
        pop hl
        ld a,l
        sub low KP
        jr xa_use
xa_no:  pop hl
xa_n:   inc l
        djnz xa_s
        xor a                   ; none: a free place
        ld hl,KL+0x40
        ld bc,NLIVE
        cpir
        jr nz,xa_old
        dec l
        ld a,l
        and 0x3F
        jr xa_use
xa_old: ld hl,KP                ; none free: any wiped figure's
        ld b,NLIVE
xa_o:   ld a,(hl)
        or a
        jr nz,xa_ev
        inc l
        djnz xa_o
        ld hl,V_OVF
        inc (hl)
        scf
        ret
xa_ev:  ld a,l
        sub low KP
xa_use: ld c,a                  ; C = the place
        ld l,a
        ld h,high KL
        ld de,(SITE_LOCAL_PLOT_AT)
        ld (hl),e
        set 6,l
        ld (hl),d
        res 6,l
        set 7,l
        ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        ld (hl),a
        set 6,l
        ld a,(V_S)
        ld (hl),a
        ld h,high KP
        ld a,c
        add a,low KP
        ld l,a
        ld (hl),0
        add a,KIXL-KP
        ld l,a
        ld de,(IXG)
        ld (hl),e
        add a,NLIVE
        ld l,a
        ld (hl),d
        add a,NLIVE
        ld l,a
        ld a,(ix+2)
        ld (hl),a
        ld a,c
        add a,a
        push af
        call show
        pop af                  ; a picture of one sprite in the place of one of two: the second off
        inc a
        ld c,a
        ld a,(ix+4)
        dec a
        jr nz,xa_e
        ld a,(ix+5)
        dec a
        jr nz,xa_e
        ld a,c
        ld b,1
        jp hide
xa_e:   or a
        ret
xl_off: and 0x3F                ; A = the entry's low byte: wiped, on show until drawn again or a pass has gone
        ld e,a
        add a,low KP
        ld l,a
        ld h,high KP
        ld (hl),1
neg_old:
        jr xw_e
        ld a,e
        jp xl_drop
xw_e:   or a
        ret
; xl_cmp: Z: entry HL (L = its place) is on screen (not wiped) and holds the plot's high byte, graphic and shift
xl_cmp: ld a,l
        add a,low KP
        ld e,a
        ld d,high KP
        ld a,(de)
        or a
        ret nz
        set 6,l
        ld a,(SITE_LOCAL_PLOT_AT+1)
        cp (hl)
        ret nz
        res 6,l
        set 7,l
        ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        cp (hl)
        ret nz
        set 6,l
        ld a,(V_S)
        cp (hl)
        ret
; xl_drop: place A free, its two sprites off. Carry clear.
xl_drop:
        ld c,a
        ld l,a
        ld h,high KL
        set 6,l
        ld (hl),0
        add a,low KP
        ld l,a
        ld h,high KP
        ld (hl),0
        ld a,c
        add a,a
        ld b,2
        jp hide

; pass_main: once a pass. A listed figure or Bob goes at the second mark after its wipe, so one wiped late in a pass and drawn
; early in the next keeps its sprite; the cage and the cannon the same.
pass_main:
        ld hl,KP
        ld b,NLIVE
pm_l:   ld a,(hl)
        or a
        jr z,pm_n
        inc a
        ld (hl),a
neg_stay:
        cp 3
        jr c,pm_n
        push hl
        push bc
        ld a,l
        sub low KP
        call xl_drop
        pop bc
        pop hl
pm_n:   inc l
        djnz pm_l
        ld hl,V_CAGE
        ld de,PICT+8*CAGE
        ld c,CAGESPR
        call pm_one
        ld hl,V_CAN
        ld de,PICT+8*CANNON
        ld c,CANSPR
        call pm_one
        ld hl,V_BPEND
        ld a,(hl)
        or a
        ret z
        inc a
        ld (hl),a
        cp 3
        ret c
        ld (hl),0
        ld a,BOBSPR
        ld b,4
        jp hide
pm_one: ld a,(hl)
        cp 2
        ret c
        inc a
        ld (hl),a
        cp 4
        ret c
        ld (hl),0
        push de
        pop ix
        ld a,c
        jp hidef

; x_bob: Bob XORed whole or cut (he sinks into a pipe, rises from the cannon). His lines from the data pointer.
x_bob:  ld l,(ix+6)
        ld h,(ix+7)
        inc hl
        ex de,hl
        ld hl,(SITE_LOCAL_PLOT_DATA)
        or a
        sbc hl,de
        srl l
        srl l                   ; L = the first line drawn (four bytes a line)
        ld b,l
        ld a,(SITE_LOCAL_PLOT_ROWS)
        ld c,a
        ld de,(SITE_LOCAL_PLOT_AT)
        ld hl,V_BOB
        ld a,(hl)
        or a
        jr z,xb_on
        inc hl
        ld a,(hl)
        cp e
        jr nz,xb_on
        inc hl
        ld a,(hl)
        cp d
        jr nz,xb_on
        inc hl
        ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        cp (hl)
        jr nz,xb_on
        inc hl
        ld a,(V_S)
        cp (hl)
        jr nz,xb_on
        inc hl
        ld a,(hl)
        cp b
        jr nz,xb_on
        inc hl
        ld a,(hl)
        cp c
        jr nz,xb_on
bobhide:                        ; wiped: he stays on show until drawn again, or a pass has gone
neg_bob:
        xor a
        ld (V_BOB),a
        ld a,(V_BPEND)
        or a
        ret nz
        inc a
        ld (V_BPEND),a
        ret
bobdrop:                        ; off at once (he turns into the teleport's or the death's dots)
        xor a
        ld (V_BOB),a
        ld (V_BPEND),a
        ld a,BOBSPR
        ld b,4
        jp hide
; bobshow: Bob's picture IX on, the sprites of a wider one before it off
bobshow:
        ld a,BOBSPR
        call show
        xor a
        ld (V_BPEND),a
        ld b,(ix+5)
bs_n:   add a,(ix+4)
        djnz bs_n
        cp 4
        ret nc                  ; (carry clear: A is 4 or more)
        ld c,a
        ld a,4
        sub c
        ld b,a
        ld a,c
        add a,BOBSPR
        jp hide
xb_on:  ld hl,V_BOB
        ld (hl),1
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(SITE_LOCAL_PLOT_GRAPHIC)
        ld (hl),a
        inc hl
        ld a,(V_S)
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        ld a,(V_Y)
        sub b                   ; the plot's address is that of the first line drawn
        ld (V_Y),a
        ld a,b
        or a
        jr nz,cut
        ld a,c
        cp 24                   ; not-address: all his lines
        jp z,bobshow
; cut: his four patterns again with the lines outside [B, B + C) empty
cut:    ld a,b
        inc a                   ; the margin's line
        ld (V_LO),a
        add a,c
        ld (V_HI),a
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,PSLOT
        out (c),a
        inc b
        in a,(c)
        ld (V_P7),a
        nextreg PSLOT,LIB
        ld l,0
        ld h,(ix+1)             ; the first pattern x 128
        srl h
        rr l
        ld a,h
        or high LIBAT
        ld h,a
        ld a,(V_CROP)           ; the four patterns not on show
        cp CROP
        ld a,CROP
        jr nz,ct_p
        ld a,CROP2
ct_p:   ld (V_CROP),a
        rrca                    ; the port takes the 8-bit pattern's number: half
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x5B               ; not-address: the pattern port
        ld e,0                  ; E = the line, D = tiles done
        ld d,e
ct_l:   ld a,(V_LO)
        dec a
        cp e
        jr nc,ct_z              ; line < V_LO
        ld a,(V_HI)
        dec a
        cp e
        jr c,ct_z               ; line >= V_HI
        ld b,8
        otir
        jr ct_n
ct_z:   ld a,8
        add hl,a
        ld b,a
        xor a
ct_o:   out (c),a
        djnz ct_o
ct_n:   inc e
        ld a,e
        and 15                  ; not-address: lines a pattern
        jr nz,ct_l
        inc d
        bit 0,d
        jr z,ct_d
        ld a,e                  ; the tile beside it: the same lines
        sub 16
        ld e,a
ct_d:   ld a,d
        cp 4
        jr nz,ct_l
        ld a,(V_P7)
        nextreg PSLOT,a
        pop bc
        ld a,(ix+1)
        push af
        ld a,(V_CROP)
        ld (ix+1),a
        call bobshow
        pop af
        ld (ix+1),a
        or a
        ret

; show: the figure IX at V_X, V_Y from sprite A on. Carry clear.
show:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        add a,low SHY
        ld iyl,a
        ld iyh,high SHY
        ld a,(ix+1)
        ld (V_P),a
        ld a,(V_RISE)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_Y)
        add hl,a
        ex de,hl                ; DE = y
        ld c,(ix+5)
sh_r:   ld hl,(V_X)
        ld b,(ix+4)
sh_c:   ld a,l
        out (0x57),a            ; not-address: the sprite port
        ld a,e
        out (0x57),a
        ld (iy+0),a
        ld a,h
        or (ix+2)
        out (0x57),a
        ld a,(V_P)
        srl a
neg_show:
        or 0xC0                 ; on, five bytes
        out (0x57),a
        ld a,(V_P)
        rrca
        rrca
        and 0x40
        or 0x80                 ; 4-bit pattern, its half
        or d
        out (0x57),a
        ld (iy-128),a
        inc iyl
        ld a,(V_P)
        inc a
        ld (V_P),a
        ld a,16
        add hl,a
        djnz sh_c
        ex de,hl
        ld a,16
        add hl,a
        ex de,hl
        dec c
        jr nz,sh_r
        or a
        ret

; hidef: the figure IX off, from sprite A on; hide: B sprites. Carry clear.
hidef:  ld c,a
        ld a,(ix+4)
        dec (ix+5)
        jr z,hf_1
        ld b,(ix+5)
hf_a:   add a,(ix+4)
        djnz hf_a
hf_1:   inc (ix+5)
        ld b,a
        ld a,c
hide:   push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld l,a
        ld h,high SHH
hd_l:   xor a
        ld (hl),a
        inc l
        out (0x57),a            ; not-address: the sprite port
        out (0x57),a
        out (0x57),a
neg_hide:
        out (0x57),a
        djnz hd_l
        or a
        ret

bob_main:
        call pict
        cp 4
        ret nz
        call place
        xor a
        ld (V_BOB),a
        jp bobshow

can_main:
        call pict
        call place
        xor a
        ld (V_CAN),a
        ld hl,V_CAN
        ld c,CANSPR
neg_can:
        jp single

forget: ld hl,KL+0x40           ; no figure listed any more
        ld b,NLIVE
        xor a
fg_l:   ld (hl),a
        inc l
        djnz fg_l
        ld hl,KP
        ld b,NLIVE
fg_p:   ld (hl),a
        inc l
        djnz fg_p
        ld hl,V_BOB
        ld b,V_LAST-V_BOB
fg_v:   ld (hl),a
        inc hl
        djnz fg_v
        ret
clr_main:
        call forget
        ld hl,(V_SP)            ; the level build's own clear: everything until the scrolls is out of sight
        ld de,4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = the build's own caller: only one of them scrolls the level in
        ld hl,SITE_LOCAL_BUILD_CLEAR_CALL+3
        or a
        sbc hl,de
        jr nz,cl_0
        ld hl,SITE_LOCAL_LEVEL_RISE_CALL+3
        sbc hl,bc
        ld a,24                 ; not-address: character rows
neg_att:
        jr z,cl_r
cl_0:   xor a
cl_r:   ld (V_RISE),a
neg_clr:
        xor a
        ld b,128                ; not-address: every sprite
        jp hide
; a new level is built in black, then rises into view a character row a call: its figures rise with it
scr_main:
        ld hl,V_RISE
        ld a,(hl)
        or a
        ret z
        dec (hl)
        ld hl,SHH
sc_l:   ld a,(hl)
        or a
        jr z,sc_n
        ld a,l
        nextreg 0x34,a
        ld e,(hl)
        set 7,l
        ld a,(hl)
neg_scr:
        sub 8
        ld (hl),a
        nextreg 0x36,a
        res 7,l
        jr nc,sc_n
        res 0,e
        ld (hl),e
        ld a,e
        nextreg 0x39,a
sc_n:   inc l
        bit 7,l
        jr z,sc_l
        ret

xpre:   call xtarget
        ld hl,(V_SP)
        ld de,4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (V_RET),de
        ld de,xr_back
        ld (hl),d
        dec hl
        ld (hl),e
sel7:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected again (the pace library reads the line)
        ret

; xr_main: the caller back in its slot; the window waited out to V_TGT.
xr_main:
        ld hl,(V_SP)
        ld de,4
        add hl,de
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait
        jr sel7

; xtarget: V_TGT = the XOR body's T at 3.5 MHz for this plot (rows x (46 x w + 68) + 63, + 40 a row that ends a
; character row, 25 one that ends a third: 0x8CD9-0x8D07), less T_FIX, in 1/16 lines (T / 14).
xtarget:
        ld a,(SITE_LOCAL_PLOT_WIDTH)
        ld b,a
        ld hl,68
        ld de,46
xt_w:   add hl,de
        djnz xt_w
        ex de,hl                ; DE = a row's T
        ld ix,63-T_FIX
        ld hl,(SITE_LOCAL_PLOT_AT)
        ld a,(SITE_LOCAL_PLOT_ROWS)
        ld b,a
xt_r:   add ix,de
        inc h
        ld a,h
        and 7
        jr nz,xt_n
        ld a,l
        add a,32
        ld l,a
        push de
        ld de,25
        jr c,xt_c
        ld e,40
        ld a,h
        sub 8
        ld h,a
xt_c:   add ix,de
        pop de
xt_n:   djnz xt_r
        push ix
        pop hl
        xor a                   ; HL / 14
        ld b,16
xt_d:   add hl,hl
        rla
        cp 14
        jr c,xt_q
        sub 14
        inc l
xt_q:   djnz xt_d
        ld (V_TGT),hl
        ret

; debt windows round the other hooks (their time is repaid by the next XOR window)
bob_w:  call hlib_debt_open
        call bob_main
dw_e:   ld a,UNMEAS
        call hlib_debt_close
        jp sel7
hide_w: call hlib_debt_open
        call bobhide
        jr dw_e
drop_w: call hlib_debt_open
        call bobdrop
        jr dw_e
pass_w: call hlib_debt_open
        call pass_main
        jr dw_e
clr_w:  call hlib_debt_open
        call clr_main
        jr dw_e
scr_w:  call hlib_debt_open
        call scr_main
        jr dw_e
can_w:  call can_main
        jp sel7

        INCLUDE "lib/hlib_pace.asm"

page_end:
        SAVEBIN "bb_page.bin",PCODE,page_end-PCODE

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        nextreg 0x4B,0          ; entry 0 of each row: see-through
        ld hl,colours
        ld b,160                ; not-address: five rows of 16 colours, two bytes each
st_c:   ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz st_c
        nextreg 0x43,0
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,PSLOT
        out (c),a
        inc b
        in e,(c)
        ld a,LIB
        call st_p
        ld a,LIB+1
        call st_p
        ld a,e
        nextreg PSLOT,a
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected, as every hook leaves it
        ret
st_p:   nextreg PSLOT,a
        ld hl,LIBAT
        ld c,0x5B               ; not-address: the pattern port
        ld d,32                 ; not-address: 32 x 256 bytes
        ld b,0
st_o:   otir
        dec d
        jr nz,st_o
        ret
colours:
        ds 160                  ; not-address: the build stores them
setup_end:

        SAVEBIN "bb_rom.bin",e_xor,rom_end-e_xor
        SAVEBIN "bb_setup.bin",setup,setup_end-setup

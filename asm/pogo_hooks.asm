; Pogo (Ocean, 1984, 48K) - every figure a hardware sprite over the game's own XOR pixels
; (patch.xor-overlay-keep-ula). Facts: games/pogo.md; sites: docs/sites/pogo.json.
;
; One routine draws every moving figure: plotter.entry XORs the graphic DE (B rows of C bytes) at byte column H >> 3,
; line L. Moves are XOR delta images (one graphic = the old pose XOR the new one), so a figure is the XOR sum of the
; graphics drawn for it, never one graphic: each figure keeps its own XOR layer. A draw joins the layer of its own
; figure: the class (the caller's return address: player, enemy, object, list) and, for the enemies and the list, the
; game's own record of it (its address is on the stack at each call: work); no such layer: a new one. A box test in
; place of the record mixed two enemies that touched, and their sprites stayed behind (owner's hardware test).
; A layer is a window of WC x WR bytes (screen bytes, rows), placed at (column - 1, line - 9) when it starts and
; moved (content kept, what falls out counted) when a draw does not fit. An empty layer ends its figure.
; Each figure: 4 sprites of 16 x 16 (4-bit), a 32 x 32 square 4 pixels left of its first content column and one
; line above its first content row. The default is the game's own see-through look with an outline: the sprites hold only
; the 1-pixel outline (index 2, OUTLINE: up, down, left and right neighbours only), and inside it the game's XOR figure and
; its cells' colours show on the ULA (vis: where two figures meet, the one behind goes without its outline). Three option bytes, each on alone or with the others: v_nol no outline; v_sol solid
; figures: body pixels (index 1) in the class's one fixed colour (ccol; never read from the screen), and a ball (class 2)
; solid: the pixels inside its rim in the outline colour; v_mag solid figures too, the player in this ink. Sprites
; in layer order (a later layer in front). Each layer has two pattern sets used in turn, so a shown sprite's pattern is
; never rewritten.
; The hook does the layer work first, then runs the plotter's own rows (pl_go, a copy whose row loop stays in it).
; The level start (screen.clear) hides every sprite and empties every layer. State: Next page SPAGE at slot 6
; while a hook runs (the ROM's IM 1 handler never touches slot 6; a graphic the game keeps in slot 6 is read with
; the game's page put back for each byte). All hooks: alt ROM image 1, the stack only, 28 MHz inside, the
; caller's speed back on the way out.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half, built empty)
BPAGE   EQU 26                  ; not-address: Next page of the speech bubble's code (bank 13's lower half)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
NLIVE   EQU 8                   ; not-address: figures (layers) at most
WC      EQU 5                   ; not-address: window bytes a row
WR      EQU 40                  ; not-address: window rows
WSIZE   EQU 200                 ; not-address: WC x WR
MAXB    EQU 40                  ; not-address: rows of a draw the layers take (more: counted, not taken)
CROWS   EQU 30                  ; not-address: content rows a 32 x 32 square shows
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
SATP    EQU 0x57                ; not-address: the sprite attribute upload port
; the state page as seen at slot 6 (not-address: offsets in our own page)
ST      EQU 6*0x2000            ; not-address: slot 6's first byte
V_N     EQU ST+0                ; not-address: layers in the order list
V_PG    EQU ST+1                ; not-address: the game's page of slot 6
V_OVF   EQU ST+2                ; not-address: draws with no free layer (a count)
V_BIG   EQU ST+3                ; not-address: layers wider or taller than a square (a count)
V_LOST  EQU ST+4                ; not-address: layer bytes lost by a window move (a count)
V_HI    EQU ST+5                ; not-address: sprites shown by the last paint
V_K     EQU ST+6                ; not-address: the layer in work
V_CLS   EQU ST+7                ; not-address: the draw's class
V_OFF   EQU ST+0x1F8            ; not-address: not 0: the first of a move's two draws, the second follows at once
V_COL   EQU ST+8                ; not-address: the draw's byte column
V_Y     EQU ST+9                ; not-address: the draw's first line
V_B     EQU ST+10               ; not-address: the draw's rows
V_RMIN  EQU ST+11               ; not-address: content box in the window: rows and columns
V_RMAX  EQU ST+12               ; not-address
V_CMIN  EQU ST+13               ; not-address
V_CMAX  EQU ST+14               ; not-address
V_ODD   EQU ST+15               ; not-address: draws the layers do not take (C not 3, rows 0 or over MAXB, column 30 up)
V_CS    EQU ST+16               ; not-address: the square's first window column
V_NR    EQU ST+17               ; not-address: the square's content rows
V_DC    EQU ST+18               ; not-address: the draw's column in the window
V_DR    EQU ST+19               ; not-address: the draw's row in the window
V_KEY   EQU ST+20               ; not-address: the draw's figure: its record's low byte (0: the class has one)
V_WB    EQU ST+21               ; not-address: 2 bytes: a window's address (the window move)
V_T     EQU ST+23               ; not-address: a byte in the window move
ORDER   EQU ST+0x20             ; not-address: NLIVE layer numbers, first = back
REC     EQU ST+0x30             ; not-address: NLIVE x 16 (fields R_*)
GBUF    EQU ST+0xB0             ; not-address: the draw's graphic, MAXB x 3
WIN     EQU ST+0x32C            ; not-address: NLIVE x WSIZE windows (0x200-0x32B stay clear: the game's patched JP at
                                ; 0xC326 lies at that place of slot 6, and a check that reads it sees one value there)
TMPW    EQU ST+0x96C            ; not-address: a window being moved
IMG     EQU ST+0xA48            ; not-address: the square, a row every 8 bytes (pixels p0..p3 at +0,2,4,6, the ring
                                ; pixels outside them at +1,3,5,7); rows -1 .. 32
V_RD    EQU ST+24               ; not-address: not 0: this draw's rows ran before its sprites
V_X     EQU ST+0xA34            ; not-address: 8 bytes: the plotter's exit DE, BC, HL, AF
V_NZ    EQU ST+26               ; not-address: square rows that can hold a pixel (content rows + 2)
V_LO    EQU ST+27               ; not-address: scan: the first and last window rows to read
V_HIR   EQU ST+28               ; not-address
V_RB    EQU ST+29               ; not-address: the plotter's rows' M1s
V_BUB   EQU ST+30               ; not-address: not 0: the speech bubble is up
V_SL    EQU ST+0x1F5            ; not-address: the 256-byte pattern slot of the set's first pattern
V_E0    EQU ST+0x1F6            ; not-address: content rows of patterns 0, 1 and of patterns 2, 3
V_E1    EQU ST+0x1F7            ; not-address
CLRF    EQU ST+0x160            ; not-address: 64 bytes, one a 128-byte pattern (slot x 2 + N6): its bottom rows known
                                ; clear (0 at start: none known)
V_W     EQU ST+0x1E4            ; not-address: fill: 4 bytes, this row's figure and ring
; pace window (card patch.pace-limiter): the hook and the plotter's own rows run at 28 MHz inside a window opened at
; e_pl and waited out to the original plotter's time for the call (rows x (223 + 49 x bytes) + 5 T at 3.5 MHz, from
; its instructions), less the build's own time outside the window
HLIB_V_PACE EQU ST+0x1C0        ; not-address: 26 bytes of the pace library's state (zero at start)
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
        DEFINE HLIB_PACE_CAP 1664 ; not-address: the debt cap, a third of a frame (104 lines x 16): the most owed before the next
                                ; delay repaid it was a fifth of a frame (20000 frames, solid figures too)
T_OUT   EQU 606                 ; not-address: T at 3.5 MHz a call spends where the window does not see it (the site's JP and
                                ; the save before the opening, the wait's end after its last line reading, rest from the
                                ; caller's speed on), measured with the video line running on from call to call; at 256
                                ; every call lost some 360 T that no later window repaid
PCODE   EQU ST+0xC00            ; not-address: the page's code
R_USED  EQU 0                   ; not-address: record fields
R_CLS   EQU 1                   ; not-address
R_C0    EQU 2                   ; not-address: the window's first screen column (wraps: 255 = -1)
R_Y0    EQU 3                   ; not-address: the window's first line (wraps)
R_BX0   EQU 4                   ; not-address: content box, screen columns and lines
R_BY0   EQU 5                   ; not-address
R_BX1   EQU 6                   ; not-address
R_BY1   EQU 7                   ; not-address
R_PAL   EQU 8                   ; not-address: palette offset: the class's fixed colour (ink + 8 x BRIGHT)
R_SET   EQU 9                   ; not-address: pattern set shown (0 / 1)
R_XL    EQU 10                  ; not-address: sprite X of the square (border included), bit 8 in R_XH
R_XH    EQU 11                  ; not-address
R_SY    EQU 12                  ; not-address: sprite Y of the square
R_KEY   EQU 13                  ; not-address: the figure's record (V_KEY)
OUTLINE EQU 0x00                ; not-address: the outline's colour (RRRGGGBB, black; one for every figure)

; R kept (the game reads R): R_ENTRY at each hook's entry pushes the caller's AF and the R read there (both under
; save's frame); the hook advances that R by the original's M1s (r_fix); R_EXIT sets R from it, then the caller's AF.
; The R_* constants: the original's M1s from the site to the resume point less the hook's own before the LD A,R and
; after the LD R,A (mod 128), each set from the verifier's "add N" message.
        MACRO R_ENTRY
        push af
        ld a,r
        push af
        ENDM
        MACRO CLEARED           ; the registers and flags the game's clearing loop ends with
        ld hl,HW_SCREEN+HW_SCREEN_SIZE
        ld c,0
        ld a,h
        cp h
        ENDM
        MACRO R_EXIT
        pop af
        ld r,a
        pop af
        ENDM
R_PL    EQU 92                  ; not-address: R deltas (mod 128)
R_CLR   EQU 88                  ; not-address
R_OFF   EQU 122                  ; not-address
R_OFFDE EQU 120                  ; not-address
R_LIFE  EQU 89                  ; not-address
R_DLY   EQU 123                 ; not-address
DLY_K   EQU 21                  ; not-address: the delay hook's own time in steps of the delay (26 T at 3.5 MHz)
R_END   EQU 123                  ; not-address
R_BUB   EQU 38                  ; not-address
BUB_T   EQU 737                 ; not-address: 1/16 lines: the time of the bubble's store, which the hook leaves out
R_OVER  EQU 122                 ; not-address
R_OFF0  EQU 124                 ; not-address
R_CUBE  EQU 5                   ; not-address
CUBE_LO EQU 0x82                ; not-address: the low byte of the goal cube's first cell (row 4, column 2)
BSPR    EQU 50                  ; not-address: the bubble's first sprite (after the layers' 4 x NLIVE and the figures taken off Pogo)
BSLOT   EQU 32                  ; not-address: the first 256-byte pattern slot of the bubble's page (after the layers' sets)

        ORG 0x386E
; ---- plotter.entry: PUSH DE / CALL local.screen.addr -> JP e_pl / NOP -------------------------------------------
; stack after save: +0 slot page, +2 speed, +4 IY, +6 IX, +8 BC', +10 DE', +12 HL', +14 DE, +16 BC, +18 AF, +20 HL,
; +22 R at entry (+23; R_ENTRY), +24 the caller's AF (the plotter's exit AF on the way out), +26 the plotter's return
; R: the game reads it (LD A,R), so every hook leaves R as its original would: the R at entry, plus the plotter's own
; rows (pl_go runs the original's instructions, so its M1s are counted by reading R either side), plus a constant.
;
; When the plotter's rows run. A move is two draws, the old pose off and the new one on (V_OFF: this draw is the first).
; Between them the original shows nothing for 20 to 36 lines of the beam: a figure blinks. Here the first draw's rows
; run last, when the window's time is up, and in the default (the bodies are the game's own pixels) the second
; draw's run first, before its sprites are made: about 6 lines. With solid figures the sprites cover the bodies, so
; there the second draw's rows come after its sprites, as at every other draw.
e_pl:   R_ENTRY
        call save
        call hlib_pace_open     ; the window: the hook's work and the plotter's rows, waited out to the original's time
        ld ix,0
        add ix,sp
        ld hl,v_mag
        ld a,(v_sol)
        or (hl)
        ld a,(V_OFF)            ; the draw before this one
        jr z,pl_1
        xor a
pl_1:   ld (V_RD),a             ; not 0: the rows first
        or a
neg_first:
        call nz,rows
        ld ix,0
        add ix,sp
        call work
        ld ix,0
        add ix,sp
        call target
        ld a,(V_RD)
        or a
        jr nz,pl_w              ; drawn already
        ld a,(V_OFF)
        or a
        jr z,pl_2
        ld d,h                  ; the first of two draws: the window less the rows' time (1/8 at 28 MHz), then the rows
        ld e,l
        ld b,3
pl_3:   srl d
        rr e
        djnz pl_3
        or a
        sbc hl,de
        ld a,(ix+3)
        call hlib_pace_wait
        call rows
        jr pl_x
pl_2:   push hl
        call rows
        pop hl
pl_w:   ld a,(ix+3)             ; the caller's speed (save's speed word)
neg_wait:
        call hlib_pace_wait
pl_x:   ld hl,V_X               ; the plotter's exit registers into save's frame: DE, BC, HL; AF for R_EXIT
        ld a,(hl)
        ld (ix+14),a
        inc hl
        ld a,(hl)
        ld (ix+15),a
        inc hl
        ld a,(hl)
        ld (ix+16),a
        inc hl
        ld a,(hl)
        ld (ix+17),a
        inc hl
        ld a,(hl)
        ld (ix+20),a
        inc hl
        ld a,(hl)
        ld (ix+21),a
        inc hl
        ld a,(hl)
        ld (ix+24),a
        inc hl
        ld a,(hl)
        ld (ix+25),a
        ld a,(V_RB)             ; the rows' M1s (mod 128), the original's own count
        add a,R_PL
        call r_fix
        call rest
        pop af                  ; R_EXIT
neg_r:  ld r,a
        pop af
        ret

; rows: the plotter's own rows at 28 MHz with the registers in save's frame (IX); its exit registers to V_X, its M1s to
; V_RB. IX, IY kept.
rows:   ld a,r                  ; R before the rows
        ld (V_RB),a
        ld a,(V_PG)             ; the game's slot 6 back for the rows (a graphic may lie there)
        nextreg SSLOT,a
        ld e,(ix+14)
        ld d,(ix+15)
        ld c,(ix+16)
        ld b,(ix+17)
        ld l,(ix+20)
        ld h,(ix+21)
        call pl_go
        nextreg SSLOT,SPAGE
        ld (V_X+4),hl
        ld (V_X+0),de
        ld (V_X+2),bc
        push af
        pop hl
        ld (V_X+6),hl
        ld hl,V_RB
        ld a,r
        sub (hl)
        ld (hl),a
        ret
pl_go:  push de                 ; the plotter's own rows (a copy: its row loop comes back here, not to the hook)
        call SITE_LOCAL_SCREEN_ADDR
        ex de,hl
        ex (sp),hl
        push bc
pl_r:   ld a,(de)
        xor (hl)
        ld (de),a
        inc de
        inc hl
        dec c
        jr nz,pl_r
        ex de,hl
        pop bc
        pop hl
        inc l
        djnz pl_go
        ret

; ---- the game's own screen clears ---------------------------------------------------------------------------------
; Both are LD HL,start / LD C,0 / LD A,88 / LD (HL),C / INC HL / CP H / JR NZ: the picture stays until the loop gets to
; it. So the hook runs the loop itself, at the caller's speed, and a figure's sprites go when
; the screen third that holds its lowest line is clear: not at the loop's start (owner's rule: no figure goes before the
; original takes it off). The game goes on after its loop, with the loop's registers.
; screen.clear (the level start): LD HL,screen -> JP e_clr
e_clr:  R_ENTRY
        call save
        call thirds
        ld a,(V_RB)             ; the loop's own M1s, with those of the interrupts taken in it
        add a,R_CLR
        call r_fix0
        call rest
        R_EXIT
        CLEARED
        jp SITE_LOCAL_SCREEN_CLEAR_DONE

; a life lost: LD HL,0 -> JP sprites_off_hl. The loop starts in the ROM (no store lands there): seven frames in which
; the old picture stands, read here in place of written (the same time), then the screen.
sprites_off_hl:
        R_ENTRY
        call save
        call slow
        ld hl,0
        ld a,HW_SCREEN >> 8
lf_l:   ld c,(hl)
        inc hl
        cp h
        jr nz,lf_l
        nextreg 0x07,3
        call thirds
        ld a,(V_RB)
        add a,R_LIFE
        call r_fix0
        call rest
        R_EXIT
        CLEARED
        jp SITE_LOCAL_LIFE_CLEAR_DONE

; slow: the caller's speed back (save's frame at SP + 2). A, IX lost.
slow:   ld ix,2
        add ix,sp
        ld a,(ix+3)
        nextreg 0x07,a
        ret

; thirds: the screen's pixels cleared as the game's loop does it; the figures go third by third.
thirds: ld ix,2
        add ix,sp
        ld d,(ix+3)             ; the caller's speed
        ld hl,HW_SCREEN
        ld c,0
        ld e,64
        xor a
        ld (V_RB),a
td_l:   ld a,(V_RB)
        ld b,a
        ld a,r
        sub b
        ld b,a                  ; R here less the count so far
        ld a,d
        nextreg 0x07,a
        ld a,h
        add a,8
td_c:   ld (hl),c
        inc hl
        cp h
        jr nz,td_c
        nextreg 0x07,3
        ld a,r
        sub b
        ld (V_RB),a
        push de
        push hl
        push bc
        ld a,e
neg_clr:
        call hide
        pop bc
        pop hl
        pop de
        ld a,e
        add a,64
        ld e,a
        jr nz,td_l              ; lines 64, 128, 192; then every layer
neg_life:
        jp clr

; hide: the figures whose lowest line is above line A go: their layers out of the order list, the others painted.
hide:   ld (V_T),a
        push iy                 ; the game's, for the interrupts taken in the loops
        ld iy,REC
        ld bc,NLIVE*256
hd_l:   ld a,(iy+R_USED)
        or a
        jr z,hd_n
        ld a,(V_T)
        dec a
        cp (iy+R_BY1)
        jr c,hd_n
        ld (iy+R_USED),0
        push bc
        ld a,c
        ld (V_K),a
        call remove
        pop bc
hd_n:   ld de,16
        add iy,de
        inc c
        djnz hd_l
        ld a,(V_BUB)
        or a
        ld a,(V_T)
        ld hl,bubhid
        call nz,bubv            ; the bubble and the figures taken off Pogo, by the same rule
        call paint
        pop iy
        ret

; ---- a list entry's end: JP local.list.next -> JP e_end -----------------------------------------------------------
; a list figure was taken off and will not be drawn again in this step: its sprites (work leaves them up between the
; two draws of a move) go now.
e_end:  R_ENTRY
        call save
        ld a,R_END
        call r_fix0
neg_end:
        call paint
        xor a
        ld (V_OFF),a
        call rest
        R_EXIT
        jp SITE_LOCAL_LIST_NEXT

; ---- the game's own delay (one for each empty place of the figure walk): DEC HL / LD A,H / OR L -> JP e_dly ----------
; HL steps of 26 T, nothing else in it. The debt of the plotter windows is repaid here: the delay is shorter by the debt
; (hlib_debt_repay), never by more, and by the hook's own time. The remaining steps run at the caller's speed, so the
; registers at the end are the loop's own; R is advanced by the steps left out.
e_dly:  R_ENTRY
        call save
        ld ix,0
        add ix,sp
        ld l,(ix+20)            ; HL: the steps to run
        ld h,(ix+21)
        ld de,DLY_K
        or a
        sbc hl,de
        ld a,0
        jr c,dl_r
        jr z,dl_r               ; too short to hold the hook: as it is
        push hl                 ; the steps left once the hook's time is paid
        ld a,h
        or a
        jr z,dl_1
        ld l,255                ; at most 255 steps repay at once
dl_1:   ld h,0
        dec l                   ; the last step always runs
        ld d,h
        ld e,l
        srl e
        srl e
        srl e
        add hl,hl
        sbc hl,de
        srl e
        srl e
        or a
        sbc hl,de               ; x (2 - 1/8 - 1/32): the steps' time in 1/16 lines (13/7), never above it
neg_dly:
        call dl_repay           ; HL = 1/16 lines to skip
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        add hl,hl
        ld a,l                  ; x 10 (the skip is under 474, so x 138 fits)
        push hl
        ld h,e
        ld l,0
        srl d
        rr h
        rr l                    ; x 128
        pop de
        add hl,de
        ld e,h                  ; x 138 / 256 = 7/13: the steps to skip
        ld d,0
        pop hl
        or a
        sbc hl,de               ; the steps to run
        ld (ix+20),l
        ld (ix+21),h
        ld a,e
        add a,DLY_K
        add a,a
        add a,a                 ; four M1s a step left out
dl_r:   add a,R_DLY
        call r_fix
        call rest
        R_EXIT
dl_l:   dec hl
        ld a,h
        or l
        jr nz,dl_l
        ret
; ---- the goal cube: LD (HL),B / DEC L / DEC L / LD (HL),B -> JP e_cube -------------------------------------------------
; The game paints the cube again 12 times a second. It gives the lid's two lower cells (0x58A4, 0x58A2) the front's colour with
; black ink, and the lid's ink some 300 T later: with the beam between the two, black marks for a frame. Here both cells get the
; second value at once, so a repaint changes nothing on show. The time comes back by going on past the address reckoning of
; the painter (0x6DB0 to 0x6DB4), whose result is known. DE, AF: the painter loads them before it reads them.
e_cube: ld a,b
        and 0xF8
        ld bc,SITE_LOCAL_CUBE_INK
        ld d,a
neg_cube:
        ld a,(bc)
        or d                    ; the front's paper and BRIGHT, the lid's ink
        ld (hl),a
        dec l
        dec l
        ld (hl),a
        ld a,r
        ld d,a
        add a,R_CUBE
        xor d
        and 0x7F
        xor d                   ; R's bit 7 kept
        ld r,a
        ld l,CUBE_LO
        jp SITE_LOCAL_CUBE_PAINT
; ---- menu screens: CALL CL-LINE -> CALL sprites_off; LD DE,screen -> CALL sprites_off_de ---------------------------
; the screen is cleared and a new one copied in without the plotter: the ROM's clear first, the old picture's figures with
; it, then every layer emptied and every sprite hidden (the standing default: no sprite while a menu is up).
; ---- the speech bubble of a lost life: LD DE,the picture -> JP e_bub --------------------------------------------------
; The game stores 24 rows of 5 bytes over the scenery at H = x, L = y (a box cut out of it, Pogo's nose with it) and gives
; 5 x 4 cells red ink, scenery and figures round the bubble too. Here nothing is stored and no cell is inked: six sprites in
; front of every figure are the bubble, its pixels red, its holes (the signs) black, and the picture round it stays whole.
; The hook goes on after the store; its time is the store's (BUB_T), what is over goes to the plotter windows' debt, repaid by
; the next delay. The bubble goes with the screen under it (hide, clr). tidy: the figures on Pogo.
e_bub:  R_ENTRY
        call save
neg_bub:
        call bubble
        call rest
        R_EXIT
        push hl                 ; as the game has it there
        jp SITE_LOCAL_BUBBLE_STORED
; inb: the routine HL of the bubble's page. A, IX to it and back.
inb:    nextreg SSLOT,BPAGE
        call inb_j
        nextreg SSLOT,SPAGE
        ret
inb_j:  jp (hl)
; the last life: GAME OVER is printed over the picture, over the bubble too where that hangs so low: LD DE,the words -> JP
; e_over. The bubble's sprites lose the words' cells.
e_over: R_ENTRY
        call save
        ld hl,bubcut
neg_over:
        call inb
        ld a,R_OVER
        call r_fix0
        call rest
        R_EXIT
        ld de,SITE_LOCAL_GAME_OVER_WORDS
        jp SITE_LOCAL_GAME_OVER+3

; With a speech bubble up (the menu after GAME OVER) the screen is first cleared here, pixel line by pixel line as the ROM does
; it, at the caller's speed (bubwipe): the ROM's loop has no place to take the bubble off, which stood over the black screen for a
; frame. The ROM's own clear then finds it clear, and runs at 28 MHz.
sprites_off:
        R_ENTRY
        call save
        ld hl,bubwipe
        call inb
        ld a,R_OFF0
        call r_fix0
        call rest
        R_EXIT
        call SITE_LOCAL_ROM_CL_LINE
        R_ENTRY
        call save
        ld hl,bubspd
        call inb
        ld a,R_OFF
off_t:  call r_fix0
neg_off:
        call clr
        call rest
        R_EXIT
        ret
sprites_off_de:
        call off_d
        ld de,HW_SCREEN
        ret
off_d:  R_ENTRY
        call save
        ld a,R_OFFDE
        jr off_t
; save: every register, the caller's speed, then 28 MHz and the state page at slot 6. Flags kept until the push.
save:   ex (sp),hl
        push af
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
        HLIB_SPEED_IN_SP
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        jp (hl)
; rest: the game's page and the caller's speed back, every register as save found it.
rest:   pop hl
        pop af
        nextreg SSLOT,a
neg_spd:
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret

; rdimg: B rows of 3 bytes from DE (game memory) to GBUF -> Z when every byte is 0. Runs here: slot 6 may be paged.
rdimg:  ld a,b
        add a,a
        add a,b
        ld c,a
        ld b,0
        ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_0               ; the first byte in slot 6
        ld h,d
        ld l,e
        add hl,bc
        jr c,rd_0
        dec hl
        ld a,h
        and 0xE0
        cp 0xC0
        jr z,rd_0               ; the last byte in slot 6
        ex de,hl                ; none in slot 6: one block copy, then the bytes ORed
        ld de,GBUF
        push bc
        ldir
        pop bc
        ld b,c
        ld hl,GBUF
        xor a
rd_f:   or (hl)
        inc hl
        djnz rd_f
        or a
        ret
rd_0:   ld b,c
        ld hl,GBUF
        ld c,0
rd_l:   ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_s
        ld a,(de)
rd_w:   ld (hl),a
        or c
        ld c,a
        inc hl
        inc de
        djnz rd_l
        ld a,c
        or a
        ret
rd_s:   ld a,(V_PG)             ; the graphic lies in slot 6: the game's page back for this byte
        nextreg SSLOT,a
        ld a,(de)
        nextreg SSLOT,SPAGE
        jr rd_w

; the plotter's callers by return address: 1 player, 2 enemies, 3 the object, 4 the list (anything else: 0); + 0x80: this
; draw is the first of a move's two, the next one a few instructions on; + 0x40: when its caller was called from
; local.ride.first (Pogo on a disc: his pose at the new place, then off at the old one)
ctab:   dw SITE_LOCAL_RET_PLAYER_DELTA
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAST
        db 1
        dw SITE_LOCAL_RET_PLAYER_POSE_OFF
        db 1+0x80
        dw SITE_LOCAL_RET_PLAYER_POSE_ON
        db 1
        dw SITE_LOCAL_RET_PLAYER_LAND_POSE
        db 1+0x40
        dw SITE_LOCAL_RET_PLAYER_CLIP1
        db 1
        dw SITE_LOCAL_RET_PLAYER_CLIP2
        db 1
        dw SITE_LOCAL_RET_PLAYER_CLIP3
        db 1
        dw SITE_LOCAL_RET_PLAYER_START
        db 1
        dw SITE_LOCAL_RET_ENEMY_OFF
        db 2+0x80
        dw SITE_LOCAL_RET_ENEMY_ON
        db 2
        dw SITE_LOCAL_RET_OBJECT_OFF
        db 3+0x80
        dw SITE_LOCAL_RET_OBJECT_ON
        db 3
        dw SITE_LOCAL_RET_OBJECT_END_A
        db 3
        dw SITE_LOCAL_RET_OBJECT_END_B
        db 3
        dw SITE_LOCAL_RET_LIST_OFF
        db 4+0x80
        dw SITE_LOCAL_RET_LIST_ON
        db 4
        dw 0

; qd: pattern A (0 - 3) of the set: its slot selected (V_SL + A >> 1, N6 = A & 1), E content rows from BC, then clear
; rows only down to what CLRF knows clear; CLRF set.
qd:     rrca                    ; bit 0 -> bit 7 (N6), bit 1 -> bit 0
        ld d,a
        and 1
        ld hl,V_SL
        add a,(hl)
        ld l,a                  ; the 256-byte slot
        ld a,d
        and 0x80
        or l
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        rlca                    ; slot x 2 + N6: the pattern's CLRF entry
        add a,CLRF & 0xFF
        ld l,a
        ld h,CLRF >> 8
neg_skip:
        ld a,16                 ; clear rows = 16 - known clear - content rows (none below 0)
        sub (hl)
        sub e
        jr nc,qd_1
        xor a
qd_1:   ld d,a
        ld a,16
        sub e
        ld (hl),a               ; now rows E up are clear
        jp q_h

; the colour of each class's solid figures (palette offset: ink + 8 x BRIGHT), never read from the screen. nexclash/pogo.py
; CLASS_COL holds the same table; a paint file replaces it.
ccol:   db 7                    ; class 0: a caller not in the table
        db 7                    ; 1 the player: dark white
        db 7                    ; 2 the balls
        db 2                    ; 3 the object: the snake
        db 2                    ; 4 the list: the creatures
v_sol:  db 0                    ; 1: `Solid figures`
v_nol:  db 0                    ; 1: `No figure outlines`
v_mag:  db 0                    ; the player's own ink in the game: `Solid, Pogo magenta` (solid figures, he in this ink)
rom_end:

; ---- the state page's own code (Next page SPAGE, seen at slot 6 while a hook runs; built into the page) ---------
        ORG PCODE
; work: the draw at the hook's entry (IX = save's frame) joins its figure's layer; that figure's sprites rebuilt.
work:   ld a,(ix+16)            ; C: bytes a row
        cp 3
        jp nz,wk_odd
        ld a,(ix+17)            ; B: rows
        or a
        jp z,wk_odd
        cp MAXB+1
        jp nc,wk_odd
        ld (V_B),a
        ld c,a
        ld a,(ix+20)            ; L: the first line
        ld (V_Y),a
        add a,c
        jp c,wk_odd
        ld a,(ix+21)            ; H: x pixel
        rrca
        rrca
        rrca
        and 31
        cp 30
        jp nc,wk_odd
        ld (V_COL),a
        ld l,(ix+26)            ; the plotter's return address
        ld h,(ix+27)
        call cls
        ld c,a
        and 0x3F
        ld (V_CLS),a
        ld a,c
        and 0xC0
        jp p,wk_v               ; 0x40 or 0x80 in the table
        jr wk_u
wk_v:   jr z,wk_u
        ld a,(ix+28)            ; the ride's pose: the first draw when its caller is called from local.ride.first
        sub SITE_LOCAL_RIDE_FIRST & 0xFF
        jr nz,wk_w
        ld a,(ix+29)
        sub SITE_LOCAL_RIDE_FIRST >> 8
wk_w:   sub 1                   ; carry: the first
        sbc a,a
wk_u:   ld (V_OFF),a
        ld a,(V_CLS)
        ld b,0                  ; the figure: an enemy's or a list entry's record, whose address + 1 the caller has
        cp 2                    ; pushed (three words up the stack from the return address; four when a list entry is
        jr z,wk_k               ; put on)
        cp 4
        jr nz,wk_o
        ld a,(ix+26)
        cp SITE_LOCAL_RET_LIST_ON & 0xFF
        jr nz,wk_k
        ld b,(ix+34)
        jr wk_o
wk_k:   ld b,(ix+32)
wk_o:   ld a,b
        ld (V_KEY),a
        ld e,(ix+14)
        ld d,(ix+15)
        ld a,(V_B)
        ld b,a
        call rdimg
        jp z,paint              ; an empty graphic changes no pixel (paint: the pose before it may be off)
        call find
        jr nc,wk_f
        ld hl,V_OVF
        inc (hl)
        jp paint
wk_f:   call fit
        call wptr               ; HL = the window
        ld a,(V_DR)
        ld e,a
        ld d,0
        ld b,d
        ld c,e
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,bc               ; dr x 5
        ld a,(V_DC)
        ld c,a
        add hl,bc
        add hl,de
        ld de,GBUF
        ld a,(V_Y)              ; rows below line 191 (the original's store lands in the colours) are not pixels
        ld c,a
        ld a,192
        sub c
        jr nc,wk_1
        xor a
wk_1:   ld c,a
        ld a,(V_B)
        cp c
        jr c,wk_2
        ld a,c
wk_2:   or a
        jr z,wk_3
        ld b,a
wk_x:   ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        ld a,(de)
        xor (hl)
        ld (hl),a
        inc de
        inc hl
        inc hl
        inc hl
        djnz wk_x
wk_3:
        call scan
        jr nz,wk_b
        ld (iy+R_USED),0        ; the layer is empty: the figure is gone
        call remove
        ld a,(V_OFF)            ; between a move's two draws the old sprites stay up: no gap for the beam to catch
neg_gap:
        or a
        ret nz
        jp paint
wk_b:
neg_front:
        call front              ; the latest draw in front: its layer to the end of the order list
        call box
        ld a,(V_OFF)            ; the first of two draws with pixels left (old and new pose mixed): never shown
        or a
        ret nz
        call colour
        call image
        call build
        jp paint
wk_odd: ld hl,V_ODD
        inc (hl)
        jp paint

; cls: HL = return address -> A = class (0: not in the table).
cls:    ld de,ctab
cl_l:   ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        ld b,a
        inc de
        or c
        ret z
        ld a,c
        cp l
        jr nz,cl_n
        ld a,b
        cp h
        jr nz,cl_n
        ld a,(de)
        ret
cl_n:   inc de
        jr cl_l

; recp: A = layer -> IY its record. A kept.
recp:   push de
        push af
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld iy,REC
        add iy,de
        pop af
        pop de
        ret

; wptr: HL = window of layer V_K.
wptr:   push de
        push bc
        ld hl,WIN
        ld de,WSIZE
        ld a,(V_K)
        or a
        jr z,wp_e
        ld b,a
wp_l:   add hl,de
        djnz wp_l
wp_e:   pop bc
        pop de
        ret

; find: the draw's figure's layer (its class and its record), else a new one. -> IY, V_K; carry: no free layer.
find:   ld a,(V_N)
        or a
        jr z,fd_new
        ld b,a
        ld hl,ORDER
fd_l:   ld a,(hl)
        call recp
        ld a,(V_CLS)
        cp (iy+R_CLS)
neg_find:
        jr nz,fd_n
        ld a,(V_KEY)
        cp (iy+R_KEY)
neg_key:
        jr nz,fd_n
        ld a,(hl)
        ld (V_K),a
        or a                    ; found: carry clear
        ret
fd_n:   inc hl
        djnz fd_l
fd_new: ld iy,REC
        ld b,NLIVE
        ld c,0
fd_f:   ld a,(iy+R_USED)
        or a
        jr z,fd_g
        ld de,16
        add iy,de
        inc c
        djnz fd_f
        scf
        ret
fd_g:   ld a,c
        ld (V_K),a
        ld (iy+R_USED),1
        ld a,(V_CLS)
        ld (iy+R_CLS),a
        ld a,(V_KEY)
        ld (iy+R_KEY),a
        ld a,(V_COL)
        dec a
        ld (iy+R_C0),a
        ld a,(V_Y)
        sub 9
        ld (iy+R_Y0),a
        ld a,(V_Y)              ; no old box: scan reads the draw's rows only
        ld (iy+R_BY0),a
        ld (iy+R_BY1),a
        ld a,(V_N)
        ld e,a
        ld d,0
        ld hl,ORDER
        add hl,de
        ld (hl),c
        inc a
        ld (V_N),a
        or a
        ret

; fit: the draw's place in the window (V_DC, V_DR); a draw that does not fit moves the window first.
fit:    ld a,(V_COL)
        sub (iy+R_C0)
        cp WC-2
        jr nc,ft_m
        ld (V_DC),a
        ld a,(V_Y)
        sub (iy+R_Y0)
        ld (V_DR),a
        ld c,a
        ld a,(V_B)
        add a,c
        jr c,ft_m
        cp WR+1
        ret c
ft_m:   call wptr               ; move: the old window to TMPW, the window cleared
        push hl
        ld de,TMPW
        ld bc,WSIZE
        ldir
        pop hl
        push hl
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,WSIZE-1
        ldir
        ld a,(V_COL)            ; the new window
        dec a
        ld e,a
        ld a,(iy+R_C0)
        sub e
        ld (V_DC),a             ; columns the content moves right
        ld (iy+R_C0),e
        ld a,(V_Y)
        sub 9
        ld e,a
        ld a,(iy+R_Y0)
        sub e
        ld (V_DR),a             ; rows the content moves down
        ld (iy+R_Y0),e
        pop de                  ; DE = the window
        ld (V_WB),de
        ld hl,TMPW
        ld b,0                  ; b = old row
ft_r:   ld c,0                  ; c = old column
ft_c:   ld a,(hl)
        or a
        jr z,ft_n
        ld (V_T),a
        ld a,(V_DR)
        add a,b
        cp WR
        jr nc,ft_l
        push hl
        push bc
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de               ; new row x 5
        ld a,(V_DC)
        add a,c
        cp WC
        jr nc,ft_x
        ld e,a
        ld d,0
        add hl,de
        ld de,(V_WB)
        add hl,de
        ld a,(V_T)
        ld (hl),a
        pop bc
        pop hl
        jr ft_n
ft_x:   pop bc
        pop hl
ft_l:   push hl
        ld hl,V_LOST
        inc (hl)
        pop hl
ft_n:   inc hl
        inc c
        ld a,c
        cp WC
        jr nz,ft_c
        inc b
        ld a,b
        cp WR
        jr nz,ft_r
        ld a,(V_COL)            ; the draw in the new window
        sub (iy+R_C0)
        ld (V_DC),a
        ld a,(V_Y)
        sub (iy+R_Y0)
        ld (V_DR),a
        ret

; scan: the window's content box (V_RMIN..V_RMAX, V_CMIN..V_CMAX) -> NZ when the layer holds a pixel. Only the rows
; of the old box and of the draw can hold one: those are read (V_LO..V_HIR), rows from each end, columns from each end.
scan:   ld a,(iy+R_BY0)
        sub (iy+R_Y0)
        cp WR
        jr c,sn_a
        xor a                   ; the old box's top fell out of the window (its bytes were lost)
sn_a:   ld c,a
        ld a,(V_DR)
        cp c
        jr c,sn_1
        ld a,c
sn_1:   ld (V_LO),a
        ld a,(iy+R_BY1)
        sub (iy+R_Y0)
        cp WR
        jr c,sn_b
        ld a,WR-1
sn_b:   ld c,a
        ld a,(V_DR)
        ld b,a
        ld a,(V_B)
        add a,b
        dec a                   ; the draw's last row
        cp c
        jr nc,sn_2
        ld a,c
sn_2:   ld (V_HIR),a
        ld a,(V_LO)
        ld c,a
        call rowp
sc_t:   call rowor
        jr nz,sc_tf
        ld a,(V_HIR)
        cp c
        ret z                   ; no row holds a pixel: Z
        inc c
        ld de,WC
        add hl,de
        jr sc_t
sc_tf:  ld a,c
        ld (V_RMIN),a
        ld (V_WB),hl            ; the first content row
        ld a,(V_HIR)
        ld c,a
        call rowp
sc_b:   call rowor
        jr nz,sc_bf
        dec c
        ld de,-WC
        add hl,de
        jr sc_b
sc_bf:  ld a,c
        ld (V_RMAX),a
        ld a,(V_RMIN)
        ld b,a
        ld a,c
        sub b
        inc a
        ld b,a                  ; content rows
        ld hl,(V_WB)
        ld c,0
sc_c0:  push hl
        push bc
        call colnz
        pop bc
        pop hl
        jr nz,sc_cf
        inc c
        inc hl
        jr sc_c0
sc_cf:  ld a,c
        ld (V_CMIN),a
        ld hl,(V_WB)
        ld de,WC-1
        add hl,de
        ld c,WC-1
sc_c1:  push hl
        push bc
        call colnz
        pop bc
        pop hl
        jr nz,sc_cg
        dec c
        dec hl
        jr sc_c1
sc_cg:  ld a,c
        ld (V_CMAX),a
        or 1                    ; NZ
        ret

; rowp: HL = window row A of layer V_K. DE lost.
rowp:   ld e,a
        ld d,0
        ld l,a
        ld h,d
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        call wptr
        add hl,de
        ret

; rowor: A = the OR of the 5 bytes at HL (Z: none set). HL kept.
rowor:  push hl
        ld a,(hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        pop hl
        ret

; colnz: NZ when a byte of the column at HL (B rows, a row every WC bytes) is set.
colnz:  ld de,WC
cz_l:   ld a,(hl)
        or a
        ret nz
        add hl,de
        djnz cz_l
        ret

; box: the content box in screen columns and lines; the square's first column (V_CS) and rows (V_NR); its place.
box:    ld a,(iy+R_C0)
        ld c,a
        ld a,(V_CMIN)
        add a,c
        ld (iy+R_BX0),a
        ld a,(V_CMAX)
        add a,c
        ld (iy+R_BX1),a
        ld a,(iy+R_Y0)
        ld c,a
        ld a,(V_RMIN)
        add a,c
        ld (iy+R_BY0),a
        ld a,(V_RMAX)
        add a,c
        ld (iy+R_BY1),a
        ld a,(V_CMIN)
        cp WC-2
        jr c,bx_1
        ld a,WC-3
bx_1:   ld (V_CS),a
        ld c,a
        ld a,(V_CMAX)
        sub c
        cp 3
        jr c,bx_2
        ld hl,V_BIG
        inc (hl)
bx_2:   ld a,(V_RMIN)
        ld c,a
        ld a,(V_RMAX)
        sub c
        inc a
        cp CROWS+1
        jr c,bx_3
        ld hl,V_BIG
        inc (hl)
        ld a,CROWS
bx_3:   ld (V_NR),a
        ld a,(V_CS)             ; sprite X = (column) x 8 - 4 + 32
        add a,(iy+R_C0)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,28
        add hl,de
        ld (iy+R_XL),l
        ld a,h
        and 1
        ld (iy+R_XH),a
        ld a,(iy+R_Y0)          ; sprite Y = first content line - 1 + 32
        ld c,a
        ld a,(V_RMIN)
        add a,c
        add a,31
        ld (iy+R_SY),a
        ret

; colour: the class's fixed colour -> R_PAL. HL, DE, A lost.
; The player in v_mag's ink where that is set.
colour: ld e,(iy+R_CLS)
        ld d,0
        ld hl,v_mag
        ld a,(hl)
        or a
        jr z,co_t
        ld a,e
        dec a
        jr z,neg_ink            ; the player: HL = v_mag
co_t:   ld hl,ccol
        add hl,de
neg_ink:
        ld a,(hl)
        ld (iy+R_PAL),a
        ret

; image: the square's pixels: IMG row 1 + k = window row V_RMIN + k, columns V_CS .. + 2, 4 pixels in (a nibble
; shift). Rows -1, 0, NR + 1 and NR + 2 cleared; V_NZ = NR + 2 rows (0 .. NR + 1) can hold a pixel or its ring.
image:  ld hl,IMG-8
        xor a
        ld b,16
im_c:   ld (hl),a
        inc hl
        djnz im_c
        ld a,(V_RMIN)
        call rowp
        ld a,(V_CS)
        ld e,a
        ld d,0
        add hl,de               ; HL = the first content byte
        ld de,IMG+8
        ld a,(V_NR)
        ld b,a
        add a,2
        ld (V_NZ),a
im_l:   push bc
        ld a,(hl)               ; c0 c1 c2 -> c0 >> 4, c0 << 4 | c1 >> 4, c1 << 4 | c2 >> 4, c2 << 4 (at +0, 2, 4, 6)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld h,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld (de),a
        inc de
        inc de
        ld a,h
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or h
        ld (de),a
        inc de
        inc de
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,b
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or h
        ld (de),a
        inc de
        inc de
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        ld (de),a
        inc de
        inc de
        pop hl
        inc hl
        inc hl                  ; the next window row (5 bytes on)
        pop bc
        djnz im_l
        ex de,hl                ; rows NR + 1 and NR + 2 cleared
        xor a
        ld b,16
im_e:   ld (hl),a
        inc hl
        djnz im_e
        ret

; build: the ring of rows 0 .. V_NZ - 1 (the pixels' upper, lower, left and right neighbours, less the pixels) at the
; odd bytes; the 4 patterns of the layer's next set uploaded from the tables; the set swapped.
build:  ld ix,IMG
        ld a,(V_NZ)
        ld b,a
        ld h,TG                 ; TG[v] = v | v << 1 | v >> 1, and the neighbour bytes' edge pixels
bd_m:   ld l,(ix+0)
        ld a,(hl)
        bit 7,(ix+2)
        jr z,bm_0
        or 1
bm_0:   or (ix-8)
neg_ring:
        or (ix+8)
        xor l
        ld (ix+1),a
        ld l,(ix+2)
        ld a,(hl)
        bit 7,(ix+4)
        jr z,bm_1
        or 1
bm_1:   bit 0,(ix+0)
        jr z,bm_2
        or 0x80
bm_2:   or (ix-6)
        or (ix+10)
        xor l
        ld (ix+3),a
        ld l,(ix+4)
        ld a,(hl)
        bit 7,(ix+6)
        jr z,bm_3
        or 1
bm_3:   bit 0,(ix+2)
        jr z,bm_4
        or 0x80
bm_4:   or (ix-4)
        or (ix+12)
        xor l
        ld (ix+5),a
        ld l,(ix+6)
        ld a,(hl)
        bit 0,(ix+4)
        jr z,bm_5
        or 0x80
bm_5:   or (ix-2)
        or (ix+14)
        xor l
        ld (ix+7),a
        ld de,8
        add ix,de
        djnz bd_m
        ld a,(v_nol)
        or a
        ld hl,IMG+1             ; no outline: the ring taken out
        call nz,bd_z
        ld hl,v_mag
        ld a,(v_sol)
        or (hl)
        jr nz,bd_f
        ld hl,IMG               ; the default: the figure's pixels taken out, so the game's own show inside the outline
        call bd_z
        jr bd_s
bd_f:   ld a,(v_nol)
        or a
        jr nz,bd_s
        ld a,(iy+R_CLS)         ; solid figures: a ball solid inside its rim
        cp 2
neg_fill:
        call z,fill
bd_s:
        ld a,(iy+R_SET)         ; the set not shown: (layer x 2 + set) x 2 = its first 256-byte pattern slot
        xor 1
        ld (iy+R_SET),a
        ld c,a
        ld a,(V_K)
        add a,a
        add a,c
        add a,a
        ld (V_SL),a
        ld a,(V_NZ)             ; content rows: patterns 0, 1 (rows 0 - 15) and 2, 3 (rows 16 - 31)
        cp 17
        jr c,bd_1
        ld a,16
bd_1:   ld (V_E0),a
        ld a,(V_NZ)
        sub 16
        jr nc,bd_2
        xor a
bd_2:   ld (V_E1),a
        push iy
        ld a,(V_E0)
        ld e,a
        xor a
        ld bc,IMG
        call qd
        ld a,(V_E0)
        ld e,a
        ld a,1
        ld bc,IMG+4
        call qd
        ld a,(V_E1)
        ld e,a
        ld a,2
        ld bc,IMG+16*8
        call qd
        ld a,(V_E1)
        ld e,a
        ld a,3
        ld bc,IMG+16*8+4
        call qd
        pop iy
        ret

; bd_z: every second byte from HL in rows 0 .. V_NZ - 1 of the square cleared (IMG: the pixels, IMG + 1: the ring).
bd_z:   ld a,(V_NZ)
        add a,a
        add a,a
        ld b,a
        ld de,2
bz_l:   ld (hl),d
        add hl,de
        djnz bz_l
        ret

; fill: a ball solid inside its rim: every pixel of rows 0 .. V_NZ - 1 between the figure's (pixels and ring) leftmost
; and rightmost in its row AND between its top and bottom in its column joins the ring (the outline colour): for a ball,
; the pixels its rim encloses. Pass 1 (down, BCDE): TMPW row = the OR of the rows above and
; itself; pass 2 (up, B'C'D'E' the OR from below, H' the row count): ring |= row span & ~wall & below & above.
; AF, BC, DE, HL, IX and the alternate BC, DE, HL lost (save keeps the caller's).
fill:   ld a,(V_NZ)
        exx
        ld b,a
        exx
        ld hl,IMG
        ld ix,TMPW
        ld bc,0
        ld d,b
        ld e,b
fl_d:
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or b
        ld b,a
        ld (ix+0),a
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or c
        ld c,a
        ld (ix+1),a
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or d
        ld d,a
        ld (ix+2),a
        ld a,(hl)
        inc l
        or (hl)
        inc hl
        or e
        ld e,a
        ld (ix+3),a
        ld a,ixl
        add a,4
        ld ixl,a
        exx
        dec b
        exx
        jr nz,fl_d
        exx
        ld bc,0
        ld d,b
        ld e,b
        ld a,(V_NZ)
        ld h,a
        exx
fl_u:   ld bc,-8                ; HL, IX: this row and its pass-1 entry
        add hl,bc
        ld a,ixl
        sub 4
        ld ixl,a
        push hl
        ld a,(hl)
        inc l
        or (hl)
        ld b,a
        ld (V_W+0),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld c,a
        ld (V_W+1),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld d,a
        ld (V_W+2),a
        inc l
        ld a,(hl)
        inc l
        or (hl)
        ld e,a
        ld (V_W+3),a
        ld a,b
        exx
        or b
        ld b,a
        exx
        ld a,c
        exx
        or c
        ld c,a
        exx
        ld a,d
        exx
        or d
        ld d,a
        exx
        ld a,e
        exx
        or e
        ld e,a
        exx
        ld a,b
        or c
        or d
        or e
        jp z,fl_n               ; an empty row: nothing to fill
        ld a,b                  ; from the left: 0 before the first wall byte, from its first pixel on, then all; less
        or a                    ; the wall (smr(w) XOR w, ~w)
        jr z,fl_l1
        call smr
        xor b
        ld b,a
        jr fl_lc
fl_l1:  ld a,c
        or a
        jr z,fl_l2
        call smr
        xor c
        ld c,a
        jr fl_ld
fl_l2:  ld a,d
        or a
        jr z,fl_l3
        call smr
        xor d
        ld d,a
        jr fl_le
fl_l3:  ld a,e                  ; not 0: the row is not empty
        call smr
        xor e
        ld e,a
        jr fl_r
fl_lc:  ld a,c
        cpl
        ld c,a
fl_ld:  ld a,d
        cpl
        ld d,a
fl_le:  ld a,e
        cpl
        ld e,a
fl_r:                           ; from the right: 0 after the last wall byte, AND (w | -w) at it
        ld a,(V_W+3)
        or a
        jr z,fl_r2
        exx
        ld l,a
        neg
        or l
        exx
        and e
        ld e,a
        jr fl_f
fl_r2:  ld e,a
        ld a,(V_W+2)
        or a
        jr z,fl_r1
        exx
        ld l,a
        neg
        or l
        exx
        and d
        ld d,a
        jr fl_f
fl_r1:  ld d,a
        ld a,(V_W+1)
        or a
        jr z,fl_r0
        exx
        ld l,a
        neg
        or l
        exx
        and c
        ld c,a
        jr fl_f
fl_r0:  ld c,a
        ld a,(V_W)
        exx
        ld l,a
        neg
        or l
        exx
        and b
        ld b,a
fl_f:                           ; HL = this row + 7 (ring byte 3)
        ld a,e
        exx
        and e
        exx
        and (ix+3)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,d
        exx
        and d
        exx
        and (ix+2)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,c
        exx
        and c
        exx
        and (ix+1)
        or (hl)
        ld (hl),a
        dec l
        dec l
        ld a,b
        exx
        and b
        exx
        and (ix+0)
        or (hl)
        ld (hl),a
fl_n:   pop hl
        exx
        dec h
        exx
        jp nz,fl_u
        ret
; smr: A -> A | A >> 1 | ... | A >> 7 (from the left pixel to the right). L' lost.
smr:    exx
        ld l,a
        srl a
        or l
        ld l,a
        srl a
        srl a
        or l
        ld l,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or l
        exx
        ret

; q_h: 16 rows of one 16-pixel pattern: E rows from BC (a row every 8 bytes), then D clear rows. Each 8 pixels, (BC) the
; figure, (BC + 1) its outline and fill -> 4 pattern bytes TFk[figure] | TRk[ring]. AF, BC, DE, HL, IYH lost.
q_h:    push de
        ld a,e
        or a
        jp z,qh_z
        ld iyh,a
qh_l:
        DUP 2
        ld a,(bc)
        ld l,a
        inc bc
        ld a,(bc)
        ld e,a
        inc bc
        or l
        jr z,1F
        ld h,TF
        ld d,TR
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        jr 2F
1:      out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
2:
        EDUP
        inc bc
        inc bc
        inc bc
        inc bc
        dec iyh
        jp nz,qh_l
qh_z:   pop de
        ld a,d
        or a
        ret z
        ld b,a
        xor a
qh_c:   out (PATP),a            ; a clear row: 8 bytes
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        djnz qh_c
        ret

remove: ld hl,ORDER
        ld a,(V_N)
        or a
        ret z
        ld b,a
rm_l:   ld a,(V_K)
        cp (hl)
        jr z,rm_f
        inc hl
        djnz rm_l
        ret
rm_f:   dec b
        jr z,rm_e
        ld d,h
        ld e,l
        inc hl
        ld c,b
        ld b,0
        ldir
rm_e:   ld hl,V_N
        dec (hl)
        ret

; r_fix0: r_fix with IX = save's frame (the hook's SP at the call). r_fix: A = M1s -> the frame's R at entry (+23)
; advanced by A in bits 6:0, bit 7 kept (R_EXIT sets it). AF, BC lost.
r_fix0: ld ix,2
        add ix,sp
r_fix:  ld c,a
        ld a,(ix+23)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (ix+23),a
        ret

; dl_repay: the library's hlib_debt_repay (HLIB_PACE_LEAN leaves it out): HL = the delay's time -> HL = the part of it to
; skip, the debt less that.
dl_repay:
        ex de,hl
        ld hl,(HLIB_V_PACE + 4)
        or a
        sbc hl,de
        jr c,dr_all             ; less debt than the delay: skip the debt
        ld (HLIB_V_PACE + 4),hl
        ex de,hl
        ret
dr_all: ld hl,(HLIB_V_PACE + 4)
        ld de,0
        ld (HLIB_V_PACE + 4),de
        ret


; bubble: the speech bubble shown (e_bub; IX = save's frame), its time to the debt.
bubble: ld ix,2
        add ix,sp
        call hlib_pace_open
        push ix
        ld hl,bub
        call inb
        pop ix
        ld (V_BUB),a
        ld hl,BUB_T
        ld a,(ix+3)
        call hlib_pace_wait
        ld a,R_BUB
        jp r_fix
; bubh: the bubble's sprites hidden. AF, HL lost.
bubh:   ld hl,bubgo
bubv:   call inb
        ld (V_BUB),a
        ret

; clr: every layer emptied, every sprite hidden.
clr:
neg_bubh:
        call bubh
        ld hl,WIN
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,NLIVE*WSIZE-1
        ldir
        ld hl,REC
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        ld bc,NLIVE*16-1
        ldir
        xor a
        ld (V_N),a
        ; falls into paint

; paint: the order list on sprites 4p .. 4p+3 (a later layer in front; the player's layers after the others, so in
; front of them: look item d), streamed through the attribute port; the
; sprites shown before after them hidden.
paint:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
        or a
        jr z,pt_h
        ld e,0                  ; two passes over the order list: the other figures, then the player's (in front)
pt_p:   ld a,(V_N)
        ld b,a
        ld hl,ORDER
pt_l:   push bc
        push hl
        push de
        ld a,(hl)
        call recp
        ld a,(iy+R_CLS)
        dec a
        ld a,e
        jr z,pt_1               ; the player: pass 1
        xor 1                   ; the others: pass 0
pt_1:   or a
        call nz,pent
        pop de
        pop hl
        pop bc
        inc hl
        djnz pt_l
        inc e
        ld a,e
        cp 2
        jr c,pt_p
pt_h:   ld a,(V_N)
        add a,a
        add a,a
        ld c,a                  ; 4n: the first sprite no layer uses
        ld a,(V_HI)
        sub c
        jr z,pt_e
        jr c,pt_e
        ld b,a
        ld a,c
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        xor a
pt_hl:  out (SATP),a            ; 4 bytes, attribute 3 = 0: hidden
        out (SATP),a
        out (SATP),a
        out (SATP),a
        djnz pt_hl
pt_e:   ld a,c
        ld (V_HI),a
        ret

; vis: A = attribute 3's flags for layer IY (HL: its entry in the order list): 0xC0 shown, 0x40 hidden. In the default a
; figure is an outline round the game's own pixels, so the outline of a figure behind would cut lines through the
; body of one in front of it: a layer whose content box meets a box in front of it goes without its outline until they part.
vis:    ld a,(iy+R_CLS)
        dec a
        ld a,0xC0
        ret z                   ; the player: nothing is in front of him
        ld c,l
        ld hl,v_mag
        ld a,(v_sol)
        or (hl)
        ld a,0xC0
        ret nz                  ; solid figures hide what is behind them
        ld a,(V_N)
        ld b,a
        ld hl,ORDER
vs_l:   ld a,(hl)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,REC & 0xFF        ; the records lie in one page
        ld ixl,a
        ld ixh,REC >> 8
        ld a,l
        cp c
        jr z,vs_n               ; the layer itself
        jr nc,vs_t              ; a later layer: in front
        ld a,(ix+R_CLS)
        dec a
        jr nz,vs_n              ; an earlier one: only the player's is in front
vs_t:   ld a,(ix+R_BX1)
        cp (iy+R_BX0)
        jr c,vs_n
        ld a,(iy+R_BX1)
        cp (ix+R_BX0)
        jr c,vs_n
        ld a,(ix+R_BY1)
        cp (iy+R_BY0)
        jr c,vs_n
        ld a,(iy+R_BY1)
        cp (ix+R_BY0)
        jr c,vs_n
neg_vis:
        ld a,0x40
        ret
vs_n:   inc l
        djnz vs_l
        ld a,0xC0
        ret

; pent: layer IY on the next 4 sprites of the stream: 2 x 2 blocks of 16 x 16 at its square.
pent:   push hl
        call vis
        pop hl
        ld c,a
        ld a,(hl)               ; HL: the layer's entry in the order list
        add a,a
        add a,(iy+R_SET)
        add a,a
        add a,a
        ld d,a                  ; the shown set's first 4-bit pattern
        ld a,(iy+R_PAL)
        add a,a
        add a,a
        add a,a
        add a,a
        or (iy+R_XH)
        ld h,a                  ; attribute 2: palette offset, X bit 8
        ld l,(iy+R_XL)
        ld b,(iy+R_SY)
        push hl
        call spr
        call x16
        call spr
        pop hl
        ld a,b
        add a,16
        ld b,a
        call spr
        call x16
spr:    ld a,l                  ; one sprite: X, Y, attribute 2, visible + 5th byte + pattern, 4-bit + N6
        out (SATP),a
        ld a,b
        out (SATP),a
        ld a,h
        out (SATP),a
        ld a,d
        srl a
        or c
        out (SATP),a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        out (SATP),a
        inc d
        ret
x16:    ld a,l
        add a,16
        ld l,a
        ret nc
        inc h
        ret

; front: layer V_K to the end of the order list (in front).
front:  call remove
        ld a,(V_N)
        ld e,a
        ld d,0
        ld hl,ORDER
        add hl,de
        ld a,(V_K)
        ld (hl),a
        ld hl,V_N
        inc (hl)
        ret

; target: HL = the original plotter's time for the call at IX's frame (B rows of C bytes: rows x (223 + 49 x C) + 5 T
; at 3.5 MHz, C 0 = 256, B 0 = 256), less T_OUT, in 1/16 lines ((T + 7) / 14 = T x 16 / 224 rounded); capped.
target: ld c,(ix+16)
        ld b,0
        ld a,c
        or a
        jr nz,tg_1
        inc b
tg_1:   ld h,b
        ld l,c
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        add hl,hl
        add hl,bc
        add hl,de               ; 49 x C
        ld de,223
        add hl,de
        ex de,hl                ; DE = a row's T
        ld b,(ix+17)
        ld hl,5
tg_l:   add hl,de
        jr c,tg_x
        djnz tg_l
        jr tg_t
tg_x:   ld hl,0xFFFF
tg_t:   ld de,T_OUT
        or a
        sbc hl,de
        jr nc,tg_d
        ld hl,0
tg_d:   ld de,7
        add hl,de
        jr nc,tg_e
        ld hl,0xFFFF
tg_e:   ld c,14
        xor a
        ld b,16
tg_v:   add hl,hl
        rla
        cp c
        jr c,tg_w
        sub c
        inc l
tg_w:   djnz tg_v
        ret

        INCLUDE "lib/hlib_pace.asm"

; pattern tables (page-aligned): TF0..3[x] = the figure nibbles (1) of pixel pair k of byte x, TR0..3[x] = the outline
; nibbles (2) of the same pairs
        ALIGN 256
tabs:
k = 0
        DUP 4
x = 0
        DUP 256
        db (((x >> (7 - 2 * k)) & 1) << 4) | ((x >> (6 - 2 * k)) & 1)
x = x + 1
        EDUP
k = k + 1
        EDUP
k = 0
        DUP 4
x = 0
        DUP 256
        db (((x >> (7 - 2 * k)) & 1) * 0x20) | (((x >> (6 - 2 * k)) & 1) * 0x02)
x = x + 1
        EDUP
k = k + 1
        EDUP
x = 0
        DUP 256
        db (x | (x << 1) | (x >> 1)) & 0xFF
x = x + 1
        EDUP
TF      EQU tabs >> 8           ; not-address: the first figure table's page byte
TR      EQU TF + 4              ; not-address: the first ring table's page byte
TG      EQU TF + 8              ; not-address: the grow table's page byte: TG[v] = v | v << 1 | v >> 1

page_end:
        SAVEBIN "pogo_page.bin",PCODE,page_end-PCODE   ; saved here: the setup below shares addresses with this code

; ---- the bubble's page (Next page BPAGE, seen at slot 6 while e_bub, e_over and hide call it) ------------------
; It shows pictures of its own, 48 x 32 pixels each, on six sprites and three pattern slots: picture 0 the speech bubble,
; 1 to NGH the figures taken off Pogo (tidy). A picture is two planes of 32 rows x 6 bytes, a row clear above and below: its
; colour (index 1) and its black (index 2). The state page is read at slot 3 (S3).
NGH     EQU 3                   ; not-address: figures taken off Pogo at most
CW      EQU 6                   ; not-address: bytes a row of a plane
PLN     EQU 204                 ; not-address: a plane: 34 rows x CW
S3      EQU 3*0x2000            ; not-address: slot 3's first byte: the state page's place while tidy runs
SSLOT3  EQU 0x53                ; not-address: NextReg of MMU slot 3
GSPR    EQU 32                  ; not-address: the sprites of the pictures 1 to NGH, behind the bubble
BRED    EQU 2                   ; not-address: the palette offset: red, the ink the game gives the bubble's cells
WORDY   EQU 11*8                ; not-address: GAME OVER's line and columns (its AT 11,11 and 9 letters)
WORDC   EQU 11                  ; not-address
        ORG ST
; bub: the bubble for the registers in save's frame (IX), then Pogo's picture put in order. -> A: not 0, a picture is up.
bub:    ld a,(ix+20)            ; L: its first line
        ld (B_OBJ+1),a
        add a,24
        ld (B_OBJ),a
        ld a,(ix+21)            ; H: x, in whole columns
        rrca
        rrca
        rrca
        and 31
        ld (B_OBJ+2),a
        ld a,BRED*16
        ld (B_OBJ+3),a
        ld hl,SITE_LOCAL_BUBBLE_PICTURE
        ld de,OBM+CW
        ld a,24
bu_d:   ld bc,5                 ; its pixels, 5 bytes a row
        ldir
        inc de
        dec a
        jr nz,bu_d
        ld hl,bubtab
        ld de,OBM+PLN+CW+1
        ld a,24
bu_e:   ld bc,3                 ; its holes: byte columns 1 - 3
        ldir
        inc de
        inc de
        inc de
        dec a
        jr nz,bu_e
        ld (B_G),a
        ld (P_ON),a
        ld (P_Y1),a
        call putp               ; picture 0, A = 0
        call s3in
neg_tidy:
        call tidy               ; the pictures 1 to B_G
neg_beam:
        call beam
        xor a
bu_s:   push af
        call puta
        pop af
        inc a
        ld hl,B_G
        cp (hl)
        jr c,bu_s
        jr z,bu_s
        ld a,(hl)
bu_o:   or a                    ; the figures off the screen, then his cells
        jr z,bu_c
        push af
        call off
        pop af
        dec a
        jr nz,bu_o
bu_c:   ld a,(P_ON)
        or a
        call nz,cells
        call s3out
        ld a,1
        ret
; beam: waits until the video line is below every picture and Pogo, and far enough from the next frame's first line, so that no frame
; shows a part of the change. A line counter that stands still: given up.
beam:   ld a,(P_Y1)
        ld c,a
        ld ix,B_OBJ
        ld a,(B_G)
        inc a
        ld b,a
be_m:   ld a,(ix+0)
        cp c
        jr c,be_n
        ld c,a
be_n:   inc ix
        inc ix
        inc ix
        inc ix
        djnz be_m
        ld d,c                  ; D: the lowest line
        ld hl,0x0C00            ; not-address: tries, more than a frame of them
be_l:   dec hl
        ld a,h
        or l
        ret z
        call bmrd
        ld a,0x1F
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in e,(c)
        ld a,(B_T)              ; E: the line, bits 7:0; bit 8 the same on both sides of it
        push af
        call bmrd
        pop bc
        cp b
        jr nz,be_l
        or a
        jr nz,be_l
        ld a,e
        cp 240                  ; the change takes up to 60 lines, the frame has 312
        jr nc,be_l
        ld a,d
        cp e
        jr nc,be_l
        ret
bmrd:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld (B_T),a
        ret

; objr: A = picture -> IX its record, HL its first plane's row 0. A kept, DE lost.
objr:   ld ix,B_OBJ
        ld hl,OBM+CW
        ld de,2*PLN
        push af
        or a
        jr z,oj_e
oj_l:   add hl,de
        inc ix
        inc ix
        inc ix
        inc ix
        dec a
        jr nz,oj_l
oj_e:   pop af
        ret
; sprn: A = picture -> A its first sprite. DE lost.
sprn:   ld d,a
        ld e,BSPR
        or a
        jr z,sr_e
        ld e,GSPR-6
sr_l:   ld a,e
        add a,6
        ld e,a
        dec d
        jr nz,sr_l
sr_e:   ld a,e
        ret

; put: picture A made and shown. putp: its six patterns, from the state page's tables (seen at slot 3 meanwhile). puta: its
; sprites shown.
put:    call putp
        ld a,(B_N)
        jp puta
putp:   ld (B_N),a
        call s3in
        ld a,(B_N)
        call objr
        push ix
        ld de,PLN/2             ; IX between the two planes: one at - PLN/2, the other at + PLN/2
        add hl,de
        push hl
        pop ix
        ld e,a
        add a,a
        add a,e
        add a,BSLOT
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,2
pu_h:   ld b,3
pu_s:   push bc
        ld b,16
pu_r:
k = 0
        DUP 2                   ; 8 pixels: 4 pattern bytes TFk[colour] | TRk[black]
        ld l,(ix-PLN/2+k)
        ld e,(ix+PLN/2+k)
        ld a,l
        or e
        jr z,1F
        ld h,(TF << 8) - ST + S3 >> 8
        ld d,(TR << 8) - ST + S3 >> 8
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        inc h
        inc d
        ld a,(de)
        or (hl)
        out (PATP),a
        jr 2F
1:      out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
2:
k = k + 1
        EDUP
        ld de,CW
        add ix,de
        djnz pu_r
        ld de,2-16*CW           ; the next sprite's two bytes
        add ix,de
        pop bc
        djnz pu_s
        ld de,16*CW-CW
        add ix,de
        dec c
        jr nz,pu_h
        pop ix
        call s3out
        ret
puta:   ld (B_N),a
        call objr
        ld a,(B_N)
        call sprn
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(B_N)
        ld d,a
        add a,a
        add a,d
        add a,BSLOT
        add a,a
        ld d,a                  ; its first 4-bit pattern
        ld a,(ix+1)
        add a,32
        ld b,a
        call bubrow
        ld a,b
        add a,16
        ld b,a
bubrow: ld a,(ix+2)             ; three sprites side by side: line B, patterns D, D + 1, D + 2
        add a,4                 ; X = 32 + 8 x column (column 255: -1)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or (ix+3)
        ld h,a
        ld e,3
br_l:   ld a,l
        out (SATP),a
        ld a,b
        out (SATP),a
        ld a,h
        out (SATP),a
        ld a,d
        srl a
        or 0xC0
        out (SATP),a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        out (SATP),a
        inc d
        ld a,l
        add a,16
        ld l,a
        jr nc,br_n
        inc h
br_n:   dec e
        jr nz,br_l
        ret
; s3in: the state page at slot 3, the page that was there on the stack; s3out: that page back. AF, BC, DE lost.
s3in:   pop de
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT3
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg SSLOT3,SPAGE
        push de
        ret
s3out:  pop de
        pop af
        nextreg SSLOT3,a
        push de
        ret

; bubcut: the pictures again, without the cells GAME OVER is printed in.
bubcut: xor a
bc_l:   push af
        call objr
        ld a,(ix+0)
        or a
        jr z,bc_n
        ld b,0                  ; row B, byte C of the picture
bc_r:   ld c,0
bc_c:   ld a,(ix+1)
        add a,b
        sub WORDY
        cp 8
        jr nc,bc_k
        ld a,(ix+2)
        add a,c
        sub WORDC
        cp 9
        jr nc,bc_k
        ld (hl),0
        push hl
        ld de,PLN
        add hl,de
        ld (hl),0
        pop hl
bc_k:   inc hl
        inc c
        ld a,c
        cp CW
        jr nz,bc_c
        inc b
        ld a,b
        cp 32
        jr nz,bc_r
        pop af
        push af
        call put
bc_n:   pop af
        inc a
        cp NGH+1
        jr nz,bc_l
        ret
; bubhid: the pictures whose last line is above line A hidden. -> A: 0 when none is left.
bubhid: ld c,a
        ld ix,B_OBJ
        ld de,0                 ; D: the picture, E: what is left
bh_l:   ld a,(ix+0)
        or a
        jr z,bh_n
        dec a
        cp c
        jr c,bh_h
        ld e,1
        jr bh_n
bh_h:   ld (ix+0),0
        push de
        ld a,d
        call sprn
        ld b,6*4
        call bubnil
        pop de
bh_n:   inc ix
        inc ix
        inc ix
        inc ix
        inc d
        ld a,d
        cp NGH+1
        jr nz,bh_l
        ld a,e
        ret
; bubnil: B / 4 sprites from A up hidden. A = 0, B lost.
bubnil: push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        xor a
bn_l:   out (SATP),a
        djnz bn_l
        ret
; bubgo: every picture's sprites hidden; A = 0.
bubgo:  push bc
        ld a,GSPR
        ld b,(NGH+1)*6*4
        call bubnil
        ld (B_OBJ),a
        ld (B_OBJ+4),a
        ld (B_OBJ+8),a
        ld (B_OBJ+12),a
        pop bc
        ret

; ---- Pogo's picture while the bubble is up --------------------------------------------------------------------------
; A life ends with a figure on Pogo, and the game stands still like that for two seconds: their pixels mixed (XOR), his cells
; in the snake's red. tidy, for the default look (solid figures cover it themselves): every other figure that shares a cell
; with him comes off the screen and is shown by a picture behind him: its own pixels in its type's one colour, with the
; outline, nothing of it inside his shape (his pixels, their outline and what they enclose). What stays on the screen is
; Pogo over the scenery, see-through as he always is, and his cells get his own ink back.
tidy:   ld hl,v_mag
        ld a,(v_sol)
        or (hl)
        ret nz
        ld a,(V_N-ST+S3)
        or a
        ret z
        ld b,a
        ld hl,ORDER-ST+S3
tg_p:   ld a,(hl)
        call recx
        ld a,(ix+R_CLS)
        dec a
        jr z,tg_f
        inc hl
        djnz tg_p
        ret                     ; no Pogo on the screen
tg_f:   ld a,1
        ld (P_ON),a
        ld a,(ix+R_BX0)
        ld (P_X0),a
        ld a,(ix+R_BX1)
        ld (P_X1),a
        ld a,(ix+R_BY0)
        ld (P_Y0),a
        ld a,(ix+R_BY1)
        ld (P_Y1),a
        ld a,(hl)
        ld de,P_PIX+CW
        call load
        ld hl,P_PIX+CW
        ld de,P_ALL+CW
        call grow
        call span
        ld a,(V_N-ST+S3)
        ld b,a
        ld hl,ORDER-ST+S3
tg_g:   push bc
        push hl
        ld a,(hl)
        ld (B_K),a
        call recx
        ld a,(ix+R_CLS)
        dec a
        jr z,tg_n
        call meet
        jr c,tg_n
        ld a,(B_G)
        cp NGH
        jr nc,tg_n
        inc a
        ld (B_G),a
        call ghost
tg_n:   pop hl
        pop bc
        inc hl
        djnz tg_g
        ret
; recx: A = layer -> IX its record at slot 3. A lost.
recx:   add a,a
        add a,a
        add a,a
        add a,a
        add a,REC & 0xFF        ; the records lie in one page
        ld ixl,a
        ld ixh,(REC-ST+S3) >> 8
        ret
; meet: carry: the figure IX shares no cell with Pogo.
meet:   ld a,(P_X0)
        ld c,a
        ld a,(ix+R_BX1)
        cp c
        ret c
        ld a,(P_X1)
        cp (ix+R_BX0)
        ret c
        ld a,(P_Y0)
        and 0xF8
        ld c,a
        ld a,(ix+R_BY1)
        or 7
        cp c
        ret c
        ld a,(ix+R_BY0)
        and 0xF8
        ld c,a
        ld a,(P_Y1)
        or 7
        cp c
        ret
; load: layer A (IX its record) into the plane at DE (its row 0): the figure's first line at row 1, its first column at byte 1.
load:   push af
        push de
        ld hl,-CW
        add hl,de
        ld d,h
        ld e,l
        ld (hl),0
        inc de
        ld bc,PLN-1
        ldir
        pop de
        pop af
        ld hl,WIN-ST+S3
        ld bc,WSIZE
        or a
        jr z,lo_1
lo_w:   add hl,bc
        dec a
        jr nz,lo_w
lo_1:   ld a,(ix+R_BY0)
        sub (ix+R_Y0)
        ld c,a
        add hl,bc
        add hl,bc
        add hl,bc
        add hl,bc
        add hl,bc
        ld a,(ix+R_BX0)
        sub (ix+R_C0)
        ld c,a
        add hl,bc
        ld b,a
        ld a,WC
        sub b
        cp 3
        jr c,lo_2
        ld a,3
lo_2:   ld (B_W),a
        push hl
        ld hl,CW+1
        add hl,de
        ex de,hl
        pop hl
        ld a,(ix+R_BY1)
        sub (ix+R_BY0)
        inc a
        cp CROWS+1
        jr c,lo_3
        ld a,CROWS
lo_3:   ld c,a
        add a,2
        ld b,a
        add a,a
        add a,b
        add a,a
        ld (B_CN),a
        ld a,c
lo_r:   push af
        push hl
        push de
        ld a,(B_W)
        ld c,a
        ld b,0
        ldir
        pop de
        ld hl,CW
        add hl,de
        ex de,hl
        pop hl
        ld bc,WC
        add hl,bc
        pop af
        dec a
        jr nz,lo_r
        ret
; grow: the plane at DE (row 0) = the plane at HL and its upper, lower, left and right neighbours, B_CN bytes. IX lost.
grow:   push hl
        pop ix
        ld a,(B_CN)
        ld b,a
gw_l:   ld a,(ix+0)
        ld c,a
        add a,a
        or c
        srl c
        or c
        ld c,a
        ld a,(ix-1)
        rrca
        and 0x80
        or c
        ld c,a
        ld a,(ix+1)
        rlca
        and 1
        or c
        or (ix-CW)
        or (ix+CW)
        ld (de),a
        inc de
        inc ix
        djnz gw_l
        ret
; span: P_ALL and all it encloses: between its first and last pixel in the row and in the column.
span:   ld hl,P_ALL+CW
        ld ix,T_DN+CW
        ld a,(B_CN)
        ld (P_CN),a
        ld b,a
sq_d:   ld a,(hl)
        or (ix-CW)
        ld (ix+0),a
        inc hl
        inc ix
        djnz sq_d
        ld ix,T_UP+CW           ; from its last byte up; the row below it clear
        ld a,(P_CN)
        ld c,a
        ld b,0
        add ix,bc
        ld b,CW
sq_z:   ld (ix+0),0
        inc ix
        djnz sq_z
        ld de,-CW-1
        add ix,de
        ld b,c
sq_u:   dec hl
        ld a,(hl)
        or (ix+CW)
        ld (ix+0),a
        dec ix
        djnz sq_u
        ld ix,T_DN+CW
        ld a,(P_CN)
        ld c,a
        ld a,CW                 ; rows = bytes / CW
        ld b,0
sq_q:   inc b
        cp c
        jr nc,sq_r
        add a,CW
        jr sq_q
sq_r:   push bc
        ld bc,CW*256            ; C: a pixel seen
sq_l:   ld a,c
        or a
        ld a,0xFF
        jr nz,sq_1
        ld a,(hl)
        or a
        jr z,sq_1
        ld c,a
        ld d,a                  ; its first pixel and all to the right
        srl a
        or d
        ld d,a
        srl a
        srl a
        or d
        ld d,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        or d
sq_1:   and (ix+0)
        ld (ix+0),a
        inc hl
        inc ix
        djnz sq_l
        push hl
        push ix
        ld bc,CW*256
sq_m:   dec hl
        dec ix
        ld a,c
        or a
        ld a,0xFF
        jr nz,sq_2
        ld a,(hl)
        or a
        jr z,sq_2
        ld c,a
        ld d,a                  ; its last pixel and all to the left
        add a,a
        or d
        ld d,a
        add a,a
        add a,a
        or d
        ld d,a
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        or d
sq_2:   and (ix+0)
        ld (ix+0),a
        djnz sq_m
        pop ix
        pop hl
        pop bc
        djnz sq_r
        ld hl,P_ALL+CW
        ld de,T_DN+CW
        ld ix,T_UP+CW
        ld a,(P_CN)
        ld b,a
sq_a:   ld a,(de)
        and (ix+0)
        ld (hl),a
        inc hl
        inc de
        inc ix
        djnz sq_a
        ret
; ghost: layer B_K (IX its record) becomes picture B_G, not shown yet.
ghost:  push ix
        ld a,(B_G)
        call objr
        ld (B_PL),hl
        push ix
        pop hl
        pop ix                  ; HL = the picture's record, IX = the layer's
        ld a,(ix+R_BY1)
        inc a
        ld (hl),a
        inc hl
        ld a,(ix+R_BY0)
        dec a
        ld (hl),a
        inc hl
        ld a,(ix+R_BX0)
        dec a
        ld (hl),a
        inc hl
        ld a,(ix+R_PAL)
        rlca
        rlca
        rlca
        rlca
        ld (hl),a
        ld a,(P_X0)
        sub (ix+R_BX0)
        ld (B_DC),a
        ld a,(P_Y0)
        sub (ix+R_BY0)
        ld (B_DR),a
        push ix
        ld de,(B_PL)
        ld a,(B_K)
        call load
        ld hl,(B_PL)
        ld de,PLN
        add hl,de
        ex de,hl
        ld hl,(B_PL)
        push de
        call grow
        pop de
        ld hl,(B_PL)
        ld a,(v_nol)
        or a
        ld c,0
        jr nz,gh_o
        dec c
gh_o:   push hl                 ; the rows below: clear
        push de
        ld a,(B_CN)
        ld b,a
gh_c:   inc de
        djnz gh_c
        ld b,a
        ld a,32*CW
        sub b
        jr z,gh_e
        ld b,a
        xor a
gh_d:   ld (de),a
        inc de
        djnz gh_d
gh_e:   pop de
        pop hl
        ld a,(B_CN)
        ld b,a
gh_r:   ld a,(hl)               ; the outline alone, or nothing (`No figure outlines`)
        cpl
        and c
        ex de,hl
        and (hl)
        ld (hl),a
        ex de,hl
        inc hl
        inc de
        djnz gh_r
neg_front2:
        call cut
        pop ix
        ld a,(B_G)
        ld e,a
        ld d,0
        ld hl,B_KS-1
        add hl,de
        ld a,(B_K)
        ld (hl),a
        push de
        call gsav
        ld a,(B_K)
        call load               ; whole, for off
        pop de
        ld a,e
        jp putp
; gsav: A = picture (E too), D = 0 -> DE = row 0 of its figure's own plane (GSAV). A, HL lost.
gsav:   ld a,e
        ld hl,GSAV+CW-PLN
        ld de,PLN
gs_l:   add hl,de
        dec a
        jr nz,gs_l
        ex de,hl
        ret
; off: the figure of picture A off the screen (the game's own XOR once more).
off:    ld e,a
        ld d,0
        ld hl,B_KS-1
        add hl,de
        ld a,(hl)
        call recx
neg_mix:
        call gsav
        ex de,hl
        ld b,0
gu_r:   ld c,0
gu_c:   ld a,(hl)
        inc hl
        or a
        jr z,gu_n
        ld (B_T),a
        ld a,(ix+R_BY0)
        dec a
        add a,b
        cp 192
        jr nc,gu_n
        ld d,a
        ld a,(ix+R_BX0)
        dec a
        add a,c
        cp 32
        jr nc,gu_n
        ld e,a
        push hl
        call scr
        ld a,(B_T)
        xor (hl)
        ld (hl),a
        pop hl
gu_n:   inc c
        ld a,c
        cp CW
        jr nz,gu_c
        inc b
        ld a,b
        cp 32
        jr nz,gu_r
        ret
; scr: HL = the screen byte of line D, column E.
scr:    ld a,d
        and 0xC0
        rrca
        rrca
        rrca
        ld h,a
        ld a,d
        and 7
        or h
        or HW_SCREEN >> 8
        ld h,a
        ld a,d
        and 0x38
        add a,a
        add a,a
        or e
        ld l,a
        ret
; cut: P_ALL out of both planes of B_PL (B_DR, B_DC: from the one's rows and bytes to the other's).
cut:    ld hl,P_ALL+CW
        ld a,(P_CN)
        ld c,a
        ld b,0
        add hl,bc
        ld (B_W),hl             ; its end
        sbc hl,bc
ct_r:   ld c,0
ct_c:   ld a,(hl)
        inc hl
        cpl
        ld (B_T),a
        inc a
        jr z,ct_n
        ld a,(B_DR)
        add a,b
        cp 32
        jr nc,ct_n
        ld e,a
        ld a,(B_DC)
        add a,c
        cp CW
        jr nc,ct_n
        ld d,a
        ld a,e
        add a,a
        add a,e
        add a,a
        add a,d
        ld e,a
        ld d,0
        push hl
        ld hl,(B_PL)
        add hl,de
        ld a,(B_T)
        and (hl)
        ld (hl),a
        ld de,PLN
        add hl,de
        ld a,(B_T)
        and (hl)
        ld (hl),a
        pop hl
ct_n:   inc c
        ld a,c
        cp CW
        jr nz,ct_c
        inc b
        ld de,(B_W)
        ld a,l
        cp e
        jr nz,ct_r
        ret
; cells: Pogo's cells the snake or a creature left in its red. Without scenery pixels in the cell: Pogo's own ink. With them (the
; edge of the cube he stands on, which keeps the cube's ink): the ink of the other side of the cube.
cells:  ld a,(P_Y0)
        and 0xF8
        ld (B_CY),a
ce_r:   ld a,(P_X0)
ce_c:   ld (B_CX),a
        call cell
        ld a,(P_X1)
        ld c,a
        ld a,(B_CX)
        inc a
        cp c
        jr c,ce_c
        jr z,ce_c
        ld a,(P_Y1)
        ld c,a
        ld a,(B_CY)
        add a,8
        ld (B_CY),a
        cp c
        jr c,ce_r
        jr z,ce_r
        ret
cell:   ld a,(B_CY)
        cp 192
        ret nc
        ld l,a
        ld h,(HW_SCREEN+HW_SCREEN_SIZE) >> 10
        add hl,hl
        add hl,hl
        ld a,(B_CX)
        cp 32
        ret nc
        or l
        ld l,a                  ; HL = the cell's colours
        ld a,(hl)
        and 7
        cp BRED
        ret nz
        push hl
        ld bc,0x0800            ; not-address: eight lines; C: scenery pixels
        ld a,(B_CY)
        ld d,a
        xor a
        ld (B_T),a              ; Pogo's pixels
cl_l2:  push de
        ld a,(P_Y0)
        ld e,a
        ld a,d
        inc a
        sub e                   ; his row of this line
        ld l,0
        cp 32
        jr nc,cl_0
        ld l,a
        add a,a
        add a,l
        add a,a
        ld l,a
        ld a,(P_X0)
        ld e,a
        ld a,(B_CX)
        inc a
        sub e
        add a,l
        ld l,a
        ld h,0
        ld de,P_PIX+CW
        add hl,de
        ld l,(hl)
cl_0:   ld a,(B_T)
        or l
        ld (B_T),a
        pop de
        push de
        push hl
        ld a,(B_CX)
        ld e,a
        call scr
        ld a,(hl)
        pop hl
        xor l
        or c
        ld c,a
        pop de
        inc d
        djnz cl_l2
        pop hl
        ld a,c
        or a
        jr nz,cl_m
        ld a,(B_T)
        or a
        ret z
        ld a,(SITE_LOCAL_PLAYER_INK)
        and 7
        ld e,a
        ld a,(hl)
        and 0xF8
        or e
neg_ink2:
        ld (hl),a
        ret
cl_m:   ld a,(P_X1)
        ld c,a
        ld a,(P_X0)
        add a,c
        ld c,a
        ld a,(B_CX)
        add a,a
        ld b,a
        ld a,c
        sub b                   ; from this column to the one on the other side
        ld e,a
        rlca
        sbc a,a
        ld d,a
        push hl
        add hl,de
        ld a,(hl)
        pop hl
        ld e,a
        xor (hl)
        and 0xF8
        ret nz                  ; no pair: another paper
        ld a,e
        and 7
        cp BRED
        ret z
        ld (hl),e
        ret
B_OBJ:  ds (NGH+1)*4            ; a picture's record: the line below it (0: not shown), its first line, its first column, palette offset x 16
B_ON    EQU B_OBJ               ; not-address: the line below the bubble on show, 0: none
B_SPD:  db 0                    ; not 0: the caller's speed + 1 while the ROM's clear runs at 28 MHz
B_PL:   dw 0                    ; the picture's first plane
B_CN:   db 0                    ; load: bytes of the plane in use: (content rows + 2) x CW
B_G:    db 0                    ; figures taken off Pogo so far
B_K:    db 0                    ; the layer in work
B_KS:   ds NGH                  ; the pictures' layers
B_W:    dw 0
B_N:    db 0                    ; put: the picture
P_CN:   db 0                    ; bytes of his planes in use
B_T:    db 0
B_DC:   db 0
B_DR:   db 0
B_CX:   db 0                    ; the cell in work: column, first line
B_CY:   db 0
P_ON:   db 0                    ; not 0: Pogo is on the screen
P_X0:   db 0                    ; Pogo's box
P_X1:   db 0
P_Y0:   db 0
P_Y1:   db 0

; bubwipe: the screen's pixels cleared in the ROM's order (CL-LINE: line 0 of every character row, then line 1, ...) at the caller's
; speed, when a bubble is up and every line is to go; its sprites go after five of the eight passes, when most of the picture under
; them is gone. The caller's speed is 28 MHz from here to bubspd.
bubwipe:
        ld a,(B_ON)
        or a
        ret z
        ld ix,4                 ; save's frame
        add ix,sp
        ld a,(ix+17)            ; B: the lines to clear
        cp 24
        ret nz
        ld a,(ix+3)
        ld (ix+3),3
        inc a
        ld (B_SPD),a
        dec a
        nextreg 0x07,a
        ld hl,HW_SCREEN
        ld c,8
bw_l:   push bc
        push hl
        ld a,3
bw_t:   ld d,h
        ld e,l
        inc de
        ld (hl),0
        ld bc,255
        ldir
        ld de,0x0701            ; not-address: to the next screen third
        add hl,de
        dec a
        jr nz,bw_t
        pop hl
        inc h
        pop bc
        ld a,c
        cp 4
neg_wipe:
        call z,bubgo
        dec c
        jr nz,bw_l
        nextreg 0x07,3
        ret
; bubspd: the caller's own speed back into save's frame, after the ROM's clear at 28 MHz.
bubspd: ld hl,B_SPD
        ld a,(hl)
        or a
        ret z
        ld (hl),0
        dec a
        ld ix,4
        add ix,sp
        ld (ix+3),a
        ret
; the holes of the picture (its signs), a row: byte columns 1, 2, 3
bubtab:
        db 0x00,0x00,0x00
        db 0x00,0x00,0x00
        db 0x00,0x00,0x00
        db 0x00,0x00,0x0C
        db 0x00,0x00,0x1E
        db 0x07,0x38,0x1E
        db 0x07,0x38,0x1E
        db 0x07,0x38,0x1E
        db 0x3F,0xFF,0x1E
        db 0x3F,0xFF,0x1E
        db 0x3F,0xFF,0x1E
        db 0x07,0x38,0x1E
        db 0x07,0x38,0x1E
        db 0x3F,0xFF,0x1E
        db 0x3F,0xFF,0x1E
        db 0x3F,0xFF,0x0C
        db 0x07,0x38,0x0C
        db 0x07,0x38,0x00
        db 0x07,0x38,0x0C
        db 0x00,0x00,0x1E
        db 0x00,0x00,0x1E
        db 0x00,0x00,0x0C
        db 0x00,0x00,0x00
        db 0x00,0x00,0x00
bub_end:
; not in the image (the page starts clear): the planes
P_PIX   EQU bub_end             ; not-address: Pogo's pixels
P_ALL   EQU P_PIX+PLN           ; not-address: his shape: pixels, outline, all they enclose
T_DN    EQU P_ALL+PLN           ; not-address: work
T_UP    EQU T_DN+PLN            ; not-address: work
OBM     EQU T_UP+PLN            ; not-address: the pictures, two planes each
GSAV    EQU OBM+(NGH+1)*2*PLN   ; not-address: the figures taken off Pogo, a plane each
        ASSERT GSAV+NGH*PLN <= ST+0x2000
        SAVEBIN "pogo_bub.bin",bub,bub_end-bub

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld d,0                  ; palette offset d: ink d & 7, BRIGHT d >> 3
st_o:   xor a
        nextreg 0x41,a          ; index 0: clear
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 1: the ink
        ld e,14                 ; index 2 the outline, 3 - 15 unused: the same
st_p:   nextreg 0x41,OUTLINE
        dec e
        jr nz,st_p
        inc d
        ld a,d
        cp 16
        jr nz,st_o
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
col:    push hl                 ; A = Spectrum colour 0-7, D bit 3 = BRIGHT -> A = the Next colour
        ld hl,colours
        bit 3,d
        jr z,cl_b
        ld hl,colours+8
cl_b:   add a,l
        ld l,a
        jr nc,cl_k
        inc h
cl_k:   ld a,(hl)
        pop hl
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "pogo_rom.bin",e_pl,rom_end-e_pl
        SAVEBIN "pogo_setup.bin",setup,setup_end-setup

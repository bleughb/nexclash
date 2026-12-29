; Where Time Stood Still (Denton Designs / Ocean, 1988, 128K): every figure as hardware sprites.
;
; The game shows two screens by turns. Each update it copies its scenery buffer to the hidden screen, plots the
; figures straight onto that screen with two masked plotters (16 and 24 pixels wide, a mask buffer deciding a
; pixel at a time what scenery is in front), draws any panel over them, and flips at the next frame.
;
; Here the game's own plotter still draws every figure, twice, on the figure's own box of the hidden screen:
;   A on the box as it is          the game's plot: its registers, its variables and R are the original's;
;   B on the box complemented      together with A it tells ink from cut-out from untouched, pixel by pixel:
;                                  where the box was 0, A's 1 is ink and B's 0 a cut-out; where it was 1, the
;                                  other way round.
; The box is then put back as it was before A, so the screen holds scenery alone, and the ink and the cut-out
; become 4-bit sprites (ink 1, cut-out 0, the rest transparent 3) in the hidden screen's own set of patterns and
; attributes. The flip's hook shows that set. A routine that draws over the figures later in the update (the
; panels, the single-pixel plots) first puts ink and cut-out back into the screen, in plot order, which is byte
; for byte what the game's plots would have left; the figures of that update are then on the ULA.
;
; Pace (card patch.pace-limiter): pass A runs at 28 MHz inside a window that then lasts K times as long; the
; hook's other work is nested in it and goes to the debt.
;
; Memory: code in the alt ROM (the game keeps ROM 0 paged and every 7FFD write puts the ROM back in slots 0-1);
; state in page DATA_PAGE at 0x4000 (slot 2) while a hook runs: neither the plotters nor the interrupt handler
; touch 0x4000-0x5FFF. No DI: the handler writes the AY, never 7FFD.
;
; The in-game menu (asm/pause, docs/PAUSE-MENU.md): G and H held together in play. The flip's hook reads the two
; half-rows inside its debt window, so a miss costs the game no time and no R. On a hit, interrupts off, the menu
; page goes into slot 3 (the shared runtime keeps slots 2 and 6 for itself; the handler, which uses slot 3, cannot
; run), bank 3's first half into slot 7 (the three trainers' bytes live there), the runtime runs on the menu page's
; own stack, and everything goes back before interrupts are on again. The pause is nobody's debt. Its two pictures
; are not in this source: the engine writes them into the menu page at HOME_ART and OPTIONS_ART.
; The build with the original graphics has one site, the flip's CALL: h_stock reads the keys and goes on to the
; game's "page the hidden screen" with every register and R as the game's own CALL leaves them.
        DEVICE ZXSPECTRUMNEXT
DATA_PAGE EQU 26
GAME_PAGE EQU 10                ; bank 5's first half: the game's own page in slot 2
GAME_PAGE3 EQU 11               ; bank 5's second half: the game's own page in slot 3
MENU_PAGE EQU 27                ; the menu's code, pictures and stack: at 0x6000 (slot 3) while the menu is up
BACKUP_PAGE EQU 25              ; the runtime's copy of the screen (slot 6 while the menu is up)
BANK3_LO EQU 6                  ; bank 3's first half: at 0xE000 (slot 7) while the menu is up
MENU_KEY_MASK EQU 0x1F          ; 1 back, 2 options, 3 4 5 the trainers
MENU_ORG EQU HW_SCREEN+0x2000   ; slot 3, where the menu page is mapped while the menu is up
HOME_ART EQU MENU_ORG+0x1000    ; the menu's two pictures, packed as runtime.inc's draw reads them
OPTIONS_ART EQU MENU_ORG+0x1600
M_STACK EQU MENU_ORG+0x1FF0
T_STRENGTH EQU SITE_LOCAL_TRAINER_STRENGTH      ; bank 3: DEC (HL) of four of a member's stats -> NOP
T_FOOD  EQU SITE_LOCAL_TRAINER_FOOD             ; bank 3: the operand of SUB 12 on a member's food -> 0
T_AMMO  EQU SITE_LOCAL_TRAINER_AMMO             ; bank 3: the operand of SUB 2 on a member's ammunition -> 0
T_WIN   EQU 0x2000              ; a bank 3 address (slot 6) + this = its place in slot 7 while the menu is up
R_STOCK EQU 0x80-6              ; the original-graphics hook: M1 cycles counted, then checked by the verifier
MAXFIG  EQU 16                  ; figures kept for a burn in one update
SETMAX  EQU 64                  ; sprites (and 4-bit patterns) in a screen's set
FIGMAX  EQU 6                   ; sprites one figure can take: 2 across, 3 down
ROWMAX  EQU 48
LISTLEN EQU SETMAX*5
R_IN    EQU 0x80-42             ; R corrections: M1 cycles counted, then checked by the verifier
R_EXIT  EQU 0x80-14
R_PLAIN EQU 0x80-41
R_QUICK EQU 0x80-20
R_FLIP  EQU 0x80-17
R_BURN  EQU 0x80-22
R_OVER  EQU 0x80-20
; A plot's original time for a unit of its 28 MHz time, x 16, for each plotter: the mean over play. The machine decides
; it: core 3.03 reads memory at 28 MHz without a wait (8 x, and more: the original's screen bytes are contended);
; a core or an emulator with the wait gives 6.5 to 7 x. kcal looks which it is, at the first plot.
K16_FAST EQU 139                ; no wait
K24_FAST EQU 128
K16_WAIT EQU 111                ; a wait on every read
K24_WAIT EQU 104
KCAL_N  EQU 3                   ; kcal's loop: 3 x 256 x 48 T = 36,864 T at 28 MHz: 20 lines, 25 with the wait
KCAL_WAIT EQU 23                ; lines from which the machine has the wait
D_IN    EQU 0                   ; hook time the line counter does not see, 1/16 lines
D_NEST  EQU 118                 ; the window reads a line too many (x K) and the wait and the exit run past it: measured
D_PLAIN EQU 0
D_FLIP  EQU 0
D_BURN  EQU 0
HLIB_PACE_NL EQU 311
        DEFINE HLIB_PACE_CAP 1600         ; 100 lines: a flip's and a burn's time is paid back, a long panel's is not
P_SPR   EQU 0x57                ; sprite attribute port (low byte)
P_PAT   EQU 0x5B                ; sprite pattern port (low byte)

V       EQU HW_SCREEN           ; the data page's base while it is mapped
v_sp    EQU V+0                 ; word: the game's SP at the hook's entry
v_psp   EQU V+2                 ; word: the hook's SP while a pass runs
v_ret   EQU V+4                 ; word: the caller's return address, off the game's stack while passes run
v_r     EQU V+6                 ; R at the entry
v_rx    EQU V+7                 ; R when pass A returned
v_speed EQU V+8
v_w     EQU V+9                 ; bytes a row: 3 or 4
v_rows  EQU V+10
v_page  EQU V+11                ; the 7FFD value that pages the hidden screen
v_start EQU V+12                ; word: the box's top left (0xC000 window)
v_set   EQU V+14                ; the set being built: 0 = bank 5's screen, 1 = bank 7's
v_ula   EQU V+15                ; not 0: this update's figures are on the ULA
v_nfig  EQU V+16
v_nspr  EQU V+17                ; 2 bytes: sprites in each set
v_shown EQU V+19                ; sprites on show
v_fptr  EQU V+20                ; word: next free byte of the figure store
v_ink   EQU V+22
v_x     EQU V+23                ; word: sprite x of the box's left edge
v_y     EQU V+25                ; sprite y of its top
v_in    EQU V+26                ; AF, BC, DE, HL at the entry
v_out   EQU V+34                ; AF, BC, DE, HL, AF', BC', DE', HL' after pass A
v_pre   EQU V+50                ; the plotters' 16 variables before the passes
v_post  EQU V+66                ; and after pass A
v_cur   EQU V+82                ; word: this figure's record
v_n     EQU V+84                ; word: rows * bytes a row
v_trow  EQU V+86                ; word: the ink of the tile row's first line
v_tx    EQU V+88
v_ty    EQU V+89
v_left  EQU V+90                ; lines from this tile row down
v_blank EQU V+91
v_any   EQU V+92
v_pid   EQU V+95
v_cnt   EQU V+96
v_vis   EQU V+97
v_i     EQU V+98
v_target EQU V+93               ; word: the window's target, 1/16 lines
v_rb    EQU V+99                ; R when the last pass returned
v_bank  EQU V+100               ; the bank at 0xC000 when a burn began
v_trig  EQU V+103               ; not 0: something drew over the figures in this update
v_vb    EQU V+101               ; bytes of the line this tile has: 1 or 2
v_lc    EQU V+102               ; lines to go
v_k16   EQU V+104               ; the pace constants of this machine (kcal); 0 = not looked yet
v_k24   EQU V+105
v_pat   EQU V+0x80              ; the pattern being built: 128 bytes
v_pace  EQU V+0x100             ; hlib_pace's 26 bytes (the stack stays above them)
stack_top EQU V+0x200
v_list  EQU V+0x200             ; two sets of SETMAX sprites, 5 bytes each
v_save  EQU V+0x480             ; the box as it was (ROWMAX * 4 bytes); after the solve: its cut-out
v_ra    EQU v_save+0x100        ; the box after pass A, one page above; after the solve: its ink
v_figs  EQU V+0x640             ; figure store: start (2), rows, bytes a row, ink bytes, cut-out bytes
FIGS_END EQU V+0x2000
FIG_SIZE EQU 4+2*ROWMAX*4

HLIB_V_PACE EQU v_pace
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "pause/shortcut.inc"

        MACRO DOWN_DE           ; DE one pixel row down, on a screen at any base
        inc d
        ld a,d
        and 7
        jr nz,.d
        ld a,e
        add a,32
        ld e,a
        jr c,.d
        ld a,d
        sub 8
        ld d,a
.d:
        ENDM
        MACRO SET_R corr        ; R = (A + corr) in bits 6-0, bit 7 as A's. A, C, F lost
        ld c,a
        add a,corr
        xor c
        and 0x7F
        xor c
        ld r,a
        ENDM

        ORG 0x2000
rom_start:
        INCLUDE "lib/hlib_pace.asm"

; ---------------------------------------------------------------- the two plotters' second entries
h_p16:  nextreg HW_NR_MMU0+2,DATA_PAGE
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,(v_ula)
        or a
        jr nz,quick16           ; this update's figures stay on the ULA: the game's own plot, at its own speed
        HLIB_SPEED_IN v_speed
        ld a,3
        jr plot
h_p24:  nextreg HW_NR_MMU0+2,DATA_PAGE
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,(v_ula)
        or a
        jr nz,quick24
        HLIB_SPEED_IN v_speed
        ld a,4
        jr plot                 ; as many M1 cycles as the other entry
quick16:
        push bc
        ld a,r
        SET_R R_QUICK
        pop bc
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        and 7
        cp 4
        jp SITE_LOCAL_PLOT16_BODY
quick24:
        push bc
        ld a,r
        SET_R R_QUICK
        pop bc
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        and 7
        cp 4
        jp SITE_LOCAL_PLOT24_BODY
plot:   ld (v_w),a
        ld a,r
        ld (v_r),a
        ld (v_in+2),bc
        ld (v_in+4),de
        ld (v_in+6),hl
        pop hl
        ld (v_in),hl
        call hlib_debt_open
        ld a,(v_k16)
        or a
        call z,kcal
        ld hl,(v_sp)            ; the caller's return address: off the game's stack while the passes run
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_ret),de
        ld hl,SITE_LOCAL_PLOT_VARS
        ld de,v_pre
        ld bc,16
        ldir
        ld hl,(SITE_LOCAL_PLOT_SCREEN)
        ld (v_start),hl
        ld a,(v_w)
        cp 3
        ld a,(SITE_LOCAL_PLOT16_ROWS+1)
        jr z,.r
        ld a,(SITE_LOCAL_PLOT24_ROWS+1)
.r:     ld (v_rows),a
        call hidden
        ; is there room to keep this figure as a sprite?
        ld a,(v_rows)
        or a
        jp z,full
        cp ROWMAX+1
        jp nc,full
        ld a,(v_nfig)
        cp MAXFIG
        jp nc,full
        ld hl,v_nspr
        ld a,(v_set)
        add hl,a
        ld a,(hl)
        cp SETMAX-FIGMAX+1
        jp nc,full
        ld hl,(v_fptr)
        ld de,FIG_SIZE
        add hl,de
        ld de,FIGS_END+1
        or a
        sbc hl,de
        jp nc,full
        ; ---- pass A: the game's plot, on the box as it is
        call w_save
        ld a,D_IN
        call hlib_debt_close
        call hlib_pace_open     ; the window: the game's plot at 28 MHz, K times as long at its own speed
        ld a,1
        call pass
        ld (v_out+2),bc
        push af
        ld a,(v_rb)
        ld (v_rx),a
        pop af
        ld (v_out+4),de
        ld (v_out+6),hl
        push af
        pop hl
        ld (v_out),hl
        exx
        ex af,af'
        ld (v_out+10),bc
        ld (v_out+12),de
        ld (v_out+14),hl
        push af
        pop hl
        ld (v_out+8),hl
        call hlib_pace_tick     ; the window's lines so far are pass A's: K times that is its target
        ld hl,v_k16
        ld a,(v_w)              ; 3 bytes a row: the 16-pixel plotter
        cp 3
        jr z,.k
        inc hl
.k:     ld a,(hl)
        ld hl,(HLIB_V_PACE+2)
        call hlib_mul8
        ld (v_target),hl
        call hlib_nest_open     ; what follows is the hook's own work
        ld hl,SITE_LOCAL_PLOT_VARS
        ld de,v_post
        ld bc,16
        ldir
        ; ---- pass B: on the box complemented
        call w_flip
        call pass_pre
        call w_solve            ; ink at v_ra, cut-out at v_save, the box as it was before A
        ld hl,v_post
        ld de,SITE_LOCAL_PLOT_VARS
        ld bc,16
        ldir
        ; ---- the record: where, how big, ink, cut-out
        ld hl,(v_fptr)
        ld (v_cur),hl
        ld de,(v_start)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(v_rows)
        ld (hl),a
        inc hl
        ld d,a
        ld a,(v_w)
        ld (hl),a
        inc hl
        ld e,a
        mul d,e
        ld (v_n),de
        ex de,hl                ; DE = the ink's place
        ld hl,v_ra
        ld bc,(v_n)
        ldir
        ld hl,v_save
        ld bc,(v_n)
        ldir
        ld (v_fptr),de
        ld hl,v_nfig
        inc (hl)
        call sprites
        ; ---- out: registers, R and the stack as pass A left them
        ld hl,(v_sp)
        ld de,(v_ret)
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,D_NEST
        call hlib_nest_close
        ld hl,(v_target)
        ld a,(v_speed)
        call hlib_pace_wait
        ld bc,(v_out+10)
        ld de,(v_out+12)
        ld hl,(v_out+8)
        push hl
        pop af
        ld hl,(v_out+14)
        exx
        ex af,af'
        ld hl,(v_out)
        push hl
        HLIB_SPEED_OUT_A v_speed
!neg_rx: ld a,(v_rx)
        SET_R R_EXIT
        ld bc,(v_out+2)
        ld de,(v_out+4)
        ld hl,(v_out+6)
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        ret

; full: no room to keep this figure as a sprite. Plot order must hold, so the figures kept so far go back to the
; screen first, and this one and the rest of the update are the game's own plots. burn_now walks each kept figure with
; v_w, so this plot's own width is kept round it (plain picks the plotter by it).
full:   ld a,(v_w)
        push af
        call burn_now
        pop af
        ld (v_w),a
; plain: the game's own plot and nothing else (a figure that stays on the ULA)
plain:  ld a,D_PLAIN
        call hlib_debt_close
        HLIB_SPEED_OUT v_speed
        ld hl,(v_in)
        push hl
        ld a,(v_w)
        cp 3
        jr nz,.p24
        ld a,(v_r)
        SET_R R_PLAIN
        ld bc,(v_in+2)
        ld de,(v_in+4)
        ld hl,(v_in+6)
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        and 7
        cp 4
        jp SITE_LOCAL_PLOT16_BODY
.p24:   ld a,(v_r)
        SET_R R_PLAIN
        ld bc,(v_in+2)
        ld de,(v_in+4)
        ld hl,(v_in+6)
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        and 7
        cp 4
        jp SITE_LOCAL_PLOT24_BODY

; hidden: v_page = the 7FFD value that pages the hidden screen, v_set = its set
hidden: ld a,(SITE_LOCAL_PAGING)
        and 0xF8
        or 5
        ld c,0
        bit 3,a
        jr nz,.b
        or 7
        inc c
.b:     ld (v_page),a
        ld a,c
        ld (v_set),a
        ret

; kcal: does this machine wait on a memory read at 28 MHz? A loop of known length against the video line, twice: an
; interrupt can lengthen one of them, never both, so the shorter counts. Inside the debt window: its 40 lines are paid
; back. v_k16, v_k24 = this machine's constants.
kcal:   call .run
        push de
        call .run
        pop hl
        ld a,l
        cp e
        jr c,.m
        ld a,e
.m:     cp KCAL_WAIT
        ld hl,K24_FAST*256+K16_FAST
        jr c,.s
        ld hl,K24_WAIT*256+K16_WAIT
.s:     ld (v_k16),hl
        ret
.run:   call hlib_line          ; -> DE = lines the loop took
        push hl
        ld de,KCAL_N            ; D = 0: 256 turns, E = 3 times
.l:     nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        dec d
        jr nz,.l
        dec e
        jr nz,.l
        call hlib_line
        pop de
        or a
        sbc hl,de
        jr nc,.p
        ld de,HLIB_PACE_NL
        add hl,de
.p:     ex de,hl
        ret

; pass: the game's plotter once from the entry's registers, on the game's stack; back on the hook's stack with
; the plotter's registers. A not 0: R as the game's (pass A). pass_pre: the plotters' variables first.
pass_pre:
        ld hl,v_pre
        ld de,SITE_LOCAL_PLOT_VARS
        ld bc,16
        ldir
        xor a
pass:   ld (v_psp),sp
        ld hl,(v_sp)
        ld de,pass_back
        ld (hl),e
        inc hl
        ld (hl),d
        or a
        jr z,.go
        ld a,(v_r)
        SET_R R_IN
.go:    ld bc,(v_in+2)
        ld de,(v_in+4)
        ld hl,(v_in+6)
        ld sp,(v_sp)
        ld a,(v_w)
        cp 3
        jr nz,.p24
        ld a,(v_in+1)
        and 7
        cp 4
        jp SITE_LOCAL_PLOT16_BODY
.p24:   ld a,(v_in+1)
        and 7
        cp 4
        jp SITE_LOCAL_PLOT24_BODY
pass_back:
        push af
        ld a,r
        ld (v_rb),a
        pop af
        ld sp,(v_psp)
        ret

; ---- walks over the box at v_start (v_rows x v_w), the plotters' way: INC E across, a pixel row down
page:   ld a,(v_page)
        ld bc,HW_PORT_PAGING_7FFD
        out (c),a
        ret
; w_save: the box -> v_save
w_save: call page
        ld de,(v_start)
        ld hl,v_save
        ld a,(v_rows)
        ld c,a
.row:   push de
        ld a,(v_w)
        ld b,a
.b:     ld a,(de)
        ld (hl),a
        inc hl
        inc e
        djnz .b
        pop de
        DOWN_DE
        dec c
        jr nz,.row
        ret
        MACRO FLIP_BYTE
        ld a,(de)
        inc h
        ld (hl),a
        dec h
        ld a,(hl)
        cpl
        ld (de),a
        inc hl
        inc e
        ENDM
        MACRO SOLVE_BYTE
        ld a,(de)               ; B's
        ld b,a
        inc h
        xor (hl)                ; A's
        dec h
        and (hl)                ; before
        ld c,a
        ld a,(hl)
        ld (de),a               ; the box as it was
        ld a,b
        xor c
        ld (hl),a               ; the cut-out (0 = cut out)
        inc h
        ld a,(hl)
        xor c
        ld (hl),a               ; the ink
        dec h
        inc hl
        inc e
        ENDM
        MACRO WALK body         ; DE = the box, HL = v_save, v_lc rows; a row's bytes unrolled
        ld a,(v_w)
        cp 3
        jr nz,.w4
.r3:    push de
        DUP 3
        body
        EDUP
        pop de
        DOWN_DE
        ld a,(v_lc)
        dec a
        ld (v_lc),a
        jr nz,.r3
        ret
.w4:
.r4:    push de
        DUP 4
        body
        EDUP
        pop de
        DOWN_DE
        ld a,(v_lc)
        dec a
        ld (v_lc),a
        jr nz,.r4
        ret
        ENDM
; w_flip: the box (pass A's) -> v_ra; the box = NOT v_save
w_flip: call page
        ld de,(v_start)
        ld hl,v_save
        ld a,(v_rows)
        ld (v_lc),a
        WALK FLIP_BYTE
; w_solve: x = (A's XOR B's) AND before; ink = A's XOR x -> v_ra; cut-out = B's XOR x -> v_save; the box = before
w_solve:
        call page
        ld de,(v_start)
        ld hl,v_save
        ld a,(v_rows)
        ld (v_lc),a
        WALK SOLVE_BYTE
; w_and / w_or: the box AND (HL) / OR (HL); HL moves on
w_and:  call page
        ld de,(v_start)
        ld a,(v_rows)
        ld c,a
.row:   push de
        ld a,(v_w)
        ld b,a
.b:     ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc e
        djnz .b
        pop de
        DOWN_DE
        dec c
        jr nz,.row
        ret
w_or:   call page
        ld de,(v_start)
        ld a,(v_rows)
        ld c,a
.row:   push de
        ld a,(v_w)
        ld b,a
.b:     ld a,(de)
        or (hl)
        ld (de),a
        inc hl
        inc e
        djnz .b
        pop de
        DOWN_DE
        dec c
        jr nz,.row
        ret

; sprites: the record at v_cur as 16 x 16 sprites of the set being built
sprites:
        ld hl,(v_start)
        ; the ink: the attribute of the box's first cell (the hidden screen's bank is paged: the walks left it)
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or 0xD8
        ld d,a
        ld e,l
        ld a,(de)
        ld c,a
        and 7
        bit 6,c
        jr z,.i
        or 8
.i:     ld (v_ink),a
        ld a,l
        and 31
        ld e,a
        ld d,8
        mul d,e
        ld a,32
        add de,a
        ld (v_x),de
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or c
        ld c,a
        ld a,h
        and 7
        or c
        add a,32
        ld (v_y),a
        ld hl,v_save            ; the cut-out; the ink is one page above it
        ld (v_trow),hl
        xor a
        ld (v_ty),a
        ld a,(v_rows)
        ld (v_left),a
.trow:  xor a
        ld (v_tx),a
.tile:  call pattern
        call nz,emit
        ld a,(v_tx)
        inc a
        ld (v_tx),a
        cp 2
        jr c,.tile
        ld a,(v_left)
        sub 16
        ret z
        ret c
        ld (v_left),a
        ld hl,(v_trow)
        ld a,(v_w)
        add a,a
        add a,a
        add a,a
        add a,a
        add hl,a
        ld (v_trow),hl
        ld hl,v_ty
        inc (hl)
        jr .trow

; pattern: v_pat = the tile (v_tx, tile row at v_trow, v_left lines left). Z when nothing shows in it.
pattern:
        ld hl,(v_trow)
        ld a,(v_tx)
        add a,a
        add hl,a
        ld de,v_pat
        ld a,(v_left)
        cp 16
        jr c,.h
        ld a,16
.h:     ld (v_lc),a
        ld b,a
        ld a,16
        sub b
        ld (v_blank),a
        ld a,(v_tx)             ; bytes of a line in this tile: 2, or what the width leaves
        or a
        ld a,2
        jr z,.vb
        ld a,(v_w)
        sub 2
.vb:    ld (v_vb),a
        xor a
        ld (v_any),a
.line:  push hl
        call .byte
        ld a,(v_vb)
        dec a
        jr z,.one
        call .byte
        jr .next
.one:   ld a,0x33
        DUP 4
        ld (de),a
        inc de
        EDUP
.next:  pop hl
        ld a,(v_w)
        add hl,a
        ld a,(v_lc)
        dec a
        ld (v_lc),a
        jr nz,.line
        ld a,(v_blank)
        or a
        jr z,.end
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,0x33
.bl:    ld (de),a
        inc de
        djnz .bl
.end:   ld a,(v_any)
        or a
        ret
.byte:  ld c,(hl)               ; the cut-out's byte (0 = cut out)
        inc h
        ld a,(hl)               ; the ink's
        dec h
        inc hl
        push hl
        ld l,a
        ld a,c
        inc a
        or l
        jr z,.clear             ; no ink, nothing cut out
        ld b,HIGH t_three
        ld h,HIGH t_two
!neg_ink:
        DUP 3
        ld a,(bc)               ; 3 where not cut out, less 2 where ink: ink 1, cut-out 0, the rest 3
        sub (hl)
        ld (de),a
        inc de
        inc b
        inc h
        EDUP
        ld a,(bc)
        sub (hl)
        ld (de),a
        inc de
        ld a,1
        ld (v_any),a
        pop hl
        ret
.clear: ld a,0x33
        DUP 4
        ld (de),a
        inc de
        EDUP
        pop hl
        ret

; emit: v_pat to the set's next pattern, and its attributes to the set's list
emit:   ld hl,v_nspr
        ld a,(v_set)
        add hl,a
        ld c,(hl)               ; its place in the set
        inc (hl)
        ld a,(v_set)
        rrca
        rrca
        and 0x40
        or c
        ld (v_pid),a
        srl a                   ; pattern slot, bit 7 = the slot's second half
        jr nc,.e
        or 0x80
.e:     push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,v_pat
        ld b,128
        ld c,P_PAT
        otir
        pop bc
        ld hl,v_list
        ld a,(v_set)
        or a
        jr z,.l
        ld de,LISTLEN
        add hl,de
.l:     ld d,c
        ld e,5
        mul d,e
        add hl,de
        ld a,(v_tx)             ; x = v_x + 16 * tx
        add a,a
        add a,a
        add a,a
        add a,a
        ld de,(v_x)
        add de,a
        ld (hl),e
        inc hl
        ld a,(v_ty)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(v_y)
        add a,c
        ld (hl),a
        inc hl
        ld a,(v_ink)
        add a,a
        add a,a
        add a,a
        add a,a
        or d                    ; x bit 8
        ld (hl),a
        inc hl
        ld a,(v_pid)
        srl a
        or 0xC0                 ; visible, a fifth byte follows
        ld (hl),a
        inc hl
        ld a,(v_pid)
        rrca
        rrca
        and 0x40
        or 0x80                 ; 4-bit pattern, its half
        ld (hl),a
        ret

; ---------------------------------------------------------------- the flip: the shown screen's set on show
h_flip: nextreg HW_NR_MMU0+2,DATA_PAGE
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_debt_open
        pause_chord .nomenu     ; G and H: the in-game menu
!neg_pz: call pz_sprites
.nomenu:
        ld a,(SITE_LOCAL_PAGING)
        and 8
        jr z,.s
        ld a,1
.s:     ld (v_vis),a
        ld hl,v_nspr
        add hl,a
        ld a,(hl)
        ld (v_cnt),a
        ld hl,v_list
        ld a,(v_vis)
        or a
        jr z,.l
        ld de,LISTLEN
        add hl,de
.l:     xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_cnt)
        or a
        jr z,.hide
        ld d,a
.w:     ld b,5
        ld c,P_SPR
!neg_show: otir
        dec d
        jr nz,.w
.hide:  ld a,(v_shown)
        ld hl,v_cnt
        sub (hl)
        jr c,.n
        jr z,.n
        ld d,a
        ld c,P_SPR
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.h
.n:     ld a,(v_cnt)
        ld (v_shown),a
        ld a,(v_vis)            ; the other set starts again
        xor 1
        ld hl,v_nspr
        add hl,a
        ld (hl),0
        xor a
        ld (v_nfig),a
        ld hl,v_trig            ; a panel is up: the next update's figures stay on the ULA from the start,
        ld a,(hl)               ; and nothing has to be put back
        ld (hl),0
        ld (v_ula),a
        ld hl,v_figs
        ld (v_fptr),hl
        ld a,D_FLIP
        call hlib_debt_close
        HLIB_SPEED_OUT v_speed
!neg_rf: ld a,(v_r)
        SET_R R_FLIP
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
!neg_ix: nextreg HW_NR_MMU0+2,GAME_PAGE  ; the interrupt-safety control puts LD IX,0 here (4 bytes)
        jp SITE_LOCAL_PAGE_HIDDEN

; ---------------------------------------------------------------- a routine that draws over the figures
; (two sites, a CALL and a JP to the game's "page the hidden screen": the panels' and the single-pixel plots')
h_over: nextreg HW_NR_MMU0+2,DATA_PAGE
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,(v_ula)
        or a
        jr nz,.on               ; the figures are on the ULA already: note that it drew, nothing else
!neg_burn: call burn
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        jp SITE_LOCAL_PAGE_HIDDEN
.on:    push bc
        ld (v_trig),a
        ld a,r
        SET_R R_OVER
        pop bc
        pop af
        ld sp,(v_sp)
        nextreg HW_NR_MMU0+2,GAME_PAGE
        jp SITE_LOCAL_PAGE_HIDDEN

; burn: this update's figures back into the hidden screen, in plot order, and off the sprites. Keeps BC, DE, HL.
burn:   ld a,r
        ld (v_r),a
        ld a,1
        ld (v_trig),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_debt_open
        call burn_now
        ld a,D_BURN
        call hlib_debt_close
        HLIB_SPEED_OUT v_speed
        ld a,(v_r)
        SET_R R_BURN
        pop hl
        pop de
        pop bc
        ret
; burn_now: the work alone. The bank at 0xC000 is the game's again after it. AF, BC, DE, HL lost.
burn_now:
        ld a,(v_ula)
        or a
        ret nz
        inc a
        ld (v_ula),a
        call hidden
        ld a,(v_nfig)
        or a
        jr z,.off
        ld (v_i),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_MMU0+6
        out (c),a
        inc b
        in a,(c)                ; the page in slot 6: twice its bank
        srl a
        ld (v_bank),a
        dec b
        ld a,HW_NR_TURBO
        out (c),a               ; the selection as the speed macros leave it
        ld hl,v_figs
.f:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_start),de
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld a,d
        ld (v_rows),a
        ld a,e
        ld (v_w),a
        mul d,e
        ld (v_n),de
        push hl                 ; the ink
        add hl,de               ; the cut-out
        call w_and
        ex (sp),hl              ; the next record; HL = the ink
        call w_or
        pop hl
        ld a,(v_i)
        dec a
        ld (v_i),a
        jr nz,.f
        ld a,(SITE_LOCAL_PAGING)
        and 0xF8
        ld hl,v_bank
        or (hl)
        ld bc,HW_PORT_PAGING_7FFD
        out (c),a               ; the bank the game had at 0xC000
.off:   ld hl,v_nspr
        ld a,(v_set)
        add hl,a
        ld (hl),0
        xor a
        ld (v_nfig),a
        ret

; ---------------------------------------------------------------- the in-game menu, from a hook
; pz_sprites: from the flip's hook (its registers saved, its stack, 28 MHz): the menu, then the debt window opened
; again, so the pause is nobody's debt.
pz_sprites:
        call pz_enter
        jp hlib_debt_open
; pz_enter: interrupts off; the menu page in slot 3 with its own stack; the menu; slot 3 back; interrupts as they were.
; AF, BC, DE, HL lost; the alternate set, IX and IY kept (the runtime does not use them).
pz_enter:
        HLIB_IFF_DI             ; P/V = the game's IFF (read twice when it reads off: card patch.iff-safe-read), then DI
        push af
        nextreg HW_NR_MMU0+3,MENU_PAGE
        ld (m_sp),sp
        ld sp,M_STACK
        call pz_menu
        ld sp,(m_sp)
        nextreg HW_NR_MMU0+3,GAME_PAGE3
        pop af
        HLIB_IFF_EI
        ret

; ---------------------------------------------------------------- the flip's CALL, in the build with the original graphics
; R is read first and set from that, so it leaves as the game's CALL would, menu or not. Four bytes under the
; return address are written (dead stack once it returns).
h_stock:
        push af
        ld a,r
        push bc
        ld b,a
        pause_chord .nokey
        push bc
        push de
        push hl
!neg_stock: call pz_enter
        pop hl
        pop de
        pop bc
.nokey: ld a,b
!neg_rs: SET_R R_STOCK
        pop bc
        pop af
        jp SITE_LOCAL_PAGE_HIDDEN

; a byte's 8 pixels as 4 pattern bytes, one table for each pair of pixels: t_three 3 where the bit is set, t_two 2
        ALIGN 256
t_three:
        DUP 4, k
        DUP 256, i
        db (((i>>(7-2*k))&1)<<4|((i>>(6-2*k))&1))*3
        EDUP
        EDUP
t_two:
        DUP 4, k
        DUP 256, i
        db (((i>>(7-2*k))&1)<<4|((i>>(6-2*k))&1))*2
        EDUP
        EDUP
rom_end:

; ---------------------------------------------------------------- the menu page: at MENU_ORG (slot 3) while the menu is up
        ORG MENU_ORG
menu_page:
; pz_menu: the NextReg selection, slot 7's page and the byte the runtime borrows (controller_page) kept; bank 3's
; first half in slot 7 for the trainers.
pz_menu:
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld a,HW_NR_MMU0+7
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg HW_NR_MMU0+7,BANK3_LO
        ld hl,controller_page
        ld a,(hl)
        push af
        ld (hl),0
        call menu
        pop af
        ld (controller_page),a
        pop af
        nextreg HW_NR_MMU0+7,a
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        ret

        MACRO pause_sound       ; the music is the interrupt handler's, which cannot run: the three volumes off
        call pz_quiet
        ENDM
        MACRO resume_sound
        call pz_loud
        ENDM
        MACRO draw_settings
        call pz_show
        ENDM
        MACRO handle_settings
        call pz_keys
        ENDM
pz_quiet:
        ld hl,m_ay
        ld d,8
.v:     ld bc,HW_PORT_AY_REG
        out (c),d
        in a,(c)
        ld (hl),a
        inc hl
        ld b,HIGH HW_PORT_AY_DATA
        xor a
        out (c),a
        inc d
        ld a,d
        cp 11
        jr nz,.v
        ret
pz_loud:
        ld hl,m_ay
        ld d,8
.v:     ld bc,HW_PORT_AY_REG
        out (c),d
        ld a,(hl)
        inc hl
        ld b,HIGH HW_PORT_AY_DATA
        out (c),a
        inc d
        ld a,d
        cp 11
        jr nz,.v
        ret

; pz_show: each trainer's ON / OFF (ON: its byte is the POKE's 0)
pz_show:
        ld hl,T_STRENGTH+T_WIN
        ld de,HW_ATTR+32*7+25
        call .one
        ld hl,T_FOOD+T_WIN
        ld de,HW_ATTR+32*10+25
        call .one
        ld hl,T_AMMO+T_WIN
        ld de,HW_ATTR+32*13+25
.one:   ld a,(hl)
        or a
        ld a,1
        jp z,state
        xor a
        jp state

; pz_keys: 3, 4 or 5 switches its trainer: the POKE's 0, or the game's own byte back
pz_keys:
        ld a,0xF7
        in a,(0xFE)
        ld hl,T_STRENGTH+T_WIN
        ld c,0x35
        bit 2,a
        jr z,.flip
        ld hl,T_FOOD+T_WIN
        ld c,12
        bit 3,a
        jr z,.flip
        ld hl,T_AMMO+T_WIN
        ld c,2
        bit 4,a
        ret nz
.flip:  ld a,(hl)
        or a
        ld (hl),0
        jr nz,.done
        ld (hl),c
.done:  call pz_show
        jp release

home_art EQU HOME_ART
options_art EQU OPTIONS_ART
; the shared menu's colours, as the other games with it have them (RGB333 pairs)
menu_palette: db 0x00,0x00, 0x00,0x01, 0x24,0x01, 0x45,0x01, 0x69,0x00, 0xFA,0x00, 0x2F,0x01, 0xFF,0x01
m_sp:   dw 0
m_ay:   ds 3
        INCLUDE "pause/runtime.inc"
menu_page_end:
        ASSERT menu_page_end <= HOME_ART

; ---------------------------------------------------------------- once, before the game starts (the stub)
        ORG HW_BANK_SIZE*3 + 0x1000     ; the stub's own bank at its top 16K, 0x1000 in: where the converter puts this
setup:  xor a                   ; every sprite hidden
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, over the ULA
        nextreg 0x4B,0xE3       ; a 4-bit pattern's transparent index is 3
        nextreg 0x43,0x20       ; sprite palette 0
        nextreg 0x40,0
        ld hl,.colours
        ld b,16
.g:     nextreg 0x41,0          ; 0: the cut-out, black
        ld a,(hl)
        inc hl
        nextreg 0x41,a          ; 1: the cell's ink
        ld c,14
.f:     nextreg 0x41,0xE3
        dec c
        jr nz,.f
        djnz .g
        ret
.colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "wt_rom.bin",rom_start,rom_end-rom_start
        SAVEBIN "wt_setup.bin",setup,setup_end-setup
        SAVEBIN "wt_menu.bin",menu_page,menu_page_end-menu_page

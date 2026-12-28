; International Match Day (Ocean 1986, 128K) - every player, the keeper, the ball and its shadow as hardware sprites;
; pitch, lines, goals, crowd, clock, score and menus stay on the ULA. Engine nexclash/international_match_day.py,
; facts games/international_match_day.md, sites docs/sites/international_match_day.json (every game address below is
; a SITE_* name).
;
; The game draws each figure by XOR straight to the screen, old and new image in one pass (the draw dispatch
; local.xor.dispatch, unrolled loops local.xor.loops), and repaints the colour cells under it (local.cell.paint).
; The build turns those stores into NOPs (same registers, same memory, only the screen is left alone) and:
;   e_pl     (CALL of the XOR draw): the record's picture (IX+3; with bit 0 of IX+0 raised arms IX+16 over its legs) as
;            up to four ready-made 4-bit tiles of the picture library (pages LIBPAGE up, one copy a team), uploaded into
;            a free pattern set only when the picture changed; the sprites' attribute bytes kept in the figure's entry.
;   e_ball   (CALL of the ball draw): ball and shadow, patterns 124-127 uploaded once.
;   e_commit (the match loop after every draw): sprites written in depth order, shadow first, then figures and
;            ball by bottom row (lower = nearer = in front; the ball by its shadow); the rest hidden.
;   e_exit   (the match loop's exit): every sprite hidden.
; Colours: a palette row for each (team, strip ink, socks ink) in use, written when it first appears: entry 1 strip, 2 inside,
; 3 outline, 4 socks; 5-15 are never written afterwards with anything but the team's own table (free for painting).
; Hook RAM is Next page STPAGE mapped at MMU3 (0x6000-0x7FFF) while a hook runs (a library page there while a tile goes
; out), interrupts on: the IM 2 handlers (the menus' and the match's, by the JP at 0xFFF4) page only slot 6/7 through
; 7FFD (ROM 1 both times) and never read or write 0x6000-0x7FFF, and the hooks read game data only at 0x8000 and up.
; Hooks run at 28 MHz and give the caller's speed back; R is handed back as the original leaves it (the game reads R at
; local.r.read). An interrupt inside a hook is taken through hlib_r_isr, which counts the handler's fetches: I points at
; the hooks' own vector table (in the alt ROM image) from IM_IN to IM_OUT, so an interrupt outside a hook window costs
; nothing; while a library page is at MMU3 a second table leads to irq_lib, which maps the hook RAM page round it.
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2300                            ; not-address: alt ROM image hook origin (ROM 0x22CB-0x3CFF never read)
MMU3      EQU 0x53                              ; not-address: NextReg MMU slot 3
STPAGE    EQU 26                                ; not-address: the hook RAM page (bank 13, first half)
GAMEPAGE  EQU 11                                ; not-address: bank 5's second page, MMU3's page in a 128K game
ST        EQU 0x6000                            ; not-address: MMU3's window, where STPAGE shows while a hook runs
HLIB_V_R  EQU ST + 0                            ; 4 bytes: R at entry, R to set, A saved, R in the interrupt
V_SPD     EQU ST + 32                           ; the caller's speed
V_RING    EQU ST + 4                            ; next pattern set to try (0 .. NSETS-1)
V_ROW     EQU ST + 5                            ; attribute 2: the palette row in bits 7:4
V_KIND    EQU ST + 6                            ; 0 / 1: the figure's team (its copy of the library)
V_STRIP   EQU ST + 7                            ; strip ink
V_SOCK    EQU ST + 8                            ; socks ink
V_NEW     EQU ST + 9                            ; the picture changed: upload its tiles
V_PN      EQU ST + 10                           ; next 4-bit pattern number
V_CNT     EQU ST + 11                           ; sprites of the figure so far
V_AP      EQU ST + 12                           ; 2 bytes: next attribute byte in the entry
V_E       EQU ST + 14                           ; 2 bytes: the figure's entry
V_X       EQU ST + 16                           ; 2 bytes: sprite X of the picture's column -1
V_N       EQU ST + 18                           ; entries in the depth order
V_USED    EQU ST + 19                           ; sprites the last commit wrote
V_BUP     EQU ST + 20                           ; ball and shadow patterns are up
V_K       EQU ST + 21                           ; this figure's number
V_BAD     EQU ST + 22                           ; no free pattern set, or a picture the library does not hold (the verifier fails on it)
V_YB      EQU ST + 23                           ; bottom row on screen
V_Y       EQU ST + 24                           ; sprite Y of the bottom row
V_WAS     EQU ST + 25                           ; the figure's E_VIS before this draw
V_BI      EQU ST + 26                           ; the ball image's shift (2:0) and shadow (5:4)
V_PR      EQU ST + 27                           ; next palette row to take
V_TOFF    EQU ST + 28                           ; 2 bytes: tiles in one team's library (the build stores it)
V_TBALL   EQU ST + 30                           ; 2 bytes: the ball's first tile (the build stores it)
OKEY      EQU ST + 0xC0                         ; the depth order's keys
ORDER     EQU OKEY + 32                         ; the depth order's entries (same page as OKEY)
PTGT      EQU ST + 0x140                        ; 2 x 2 bytes: the ball's pace targets (shadow not shown, shown)
EDGEADD   EQU ST + 0x144                        ; 4 bytes by mode, added to a draw's target when local.draw.edge is 1
TTAB      EQU ST + 0x1200                       ; 7 x 2 x 256 bytes: the draw's pace targets, 1/4 lines (to 0x1FFF)
V_TGT     EQU ST + 0x1C0                        ; 2 bytes: the pace window's target (1/16 lines at 3.5 MHz)
HLIB_V_PACE EQU ST + 0x1D0                      ; 26 bytes: the shared pace library's state, zero at start
HLIB_PACE_NL EQU 311                            ; not-address: lines a frame, 128K timing
KIDX      EQU ST + 0x200                        ; low byte of a record's offset -> its number, 0xFF none
BIDX      EQU ST + 0x300                        ; not-address: ball image's offset -> V_BI
ROWK      EQU ST + 0x380                        ; NROWS keys of the palette rows: team, strip x 4, socks x 32; 0xFF free
ULA8      EQU ST + 0x390                        ; ink -> its bright colour
CONTR     EQU ULA8 + 8                          ; strip ink -> the colour of inside and outline
KBASE     EQU ST + 0x3A0                        ; 2 x 11 bytes: each team's entries 5-15
FIG       EQU ST + 0x400                        ; NENT entries of ENT bytes
DESC      EQU ST + 0x800                        ; pictures of DLEN bytes: tiles, first tile (2), 0, 4 x (dx + 1, rows above the bottom)
E_VIS     EQU 0                                 ; not-address: entry fields: sprites shown (0 = hidden)
E_SET     EQU 1                                 ; not-address: pattern set
E_KEY     EQU 2                                 ; not-address: bottom row
E_SHOWN   EQU 3                                 ; not-address: the set the last commit showed (0xFF none)
E_KIND    EQU 4                                 ; not-address: what the set holds: team, picture (+5), arms + 1 (+6)
E_ATTR    EQU 8                                 ; not-address: 4 x 5 attribute bytes
ENT       EQU 32                                ; not-address
NFIG      EQU 17                                ; not-address: figure records (16 + the keeper's second half)
BALL_E    EQU 17                                ; not-address: the ball's entry
SHAD_E    EQU 18                                ; not-address: the shadow's entry
NSETS     EQU 31                                ; not-address: pattern sets of 4 (patterns 0-123)
NROWS     EQU 12                                ; not-address: palette rows of the figures (14 the shadow, 15 the ball)
NPIC      EQU 116                               ; not-address: whole pictures
NLEGS     EQU 72                                ; not-address: pictures whose legs go under raised arms
NARMS     EQU 18                                ; not-address: raised arms
LIBPAGE   EQU 28                                ; not-address: the picture library's first page (bank 14)
V_LIBPG   EQU ST + 33                           ; the library page at MMU3 (irq_lib maps it back)
GAME_I    EQU 0xC3                              ; not-address: I as the game runs
HOOK_I    EQU 0x30                              ; not-address: I inside a hook window: the table in the alt ROM image
ISR_AT    EQU 0x2F2F                            ; not-address: hlib_r_isr: the table's bytes, both halves 0x2F
LIB_I     EQU 0x32                              ; not-address: I while a library page is at MMU3
ILIB_AT   EQU 0x2E2E                            ; not-address: irq_lib: that table's bytes, both halves 0x2E
SPR_ON    EQU 0x01                              ; not-address: NR 0x15 sprites visible, S L U, not over the border
DELTA_P   EQU 109                               ; not-address: R correction e_pl before the XOR draw
DELTA_S   EQU 110                               ; not-address: R correction e_scene
DELTA_P2  EQU 109                               ; not-address: R correction e_pl after the XOR draw
DELTA_B1  EQU 109                               ; not-address: R correction e_ball before the ball draw
DELTA_B   EQU 109                               ; not-address: R correction e_ball after the ball draw
DELTA_C   EQU 109                               ; not-address: R correction e_commit (O 1, E 11, N 9)
DELTA_X   EQU 110                               ; not-address: R correction e_exit (O 2, E 11, N 9)

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

        DEFINE HLIB_R_ISR SITE_LOCAL_ISR_VECTOR ; the game's own way in: JR, JP to the handler now set (it ends EI / RET)

; I to the hooks' vector table and back; every register and flag kept. 5 M1 each. The hook RAM page is mapped.
        MACRO IM_IN
        push af
        ld a,HOOK_I
        ld i,a
        pop af
        ENDM
        MACRO IM_OUT
        push af
        ld a,GAME_I
        ld i,a
        pop af
        ENDM

; ---- R through an interrupt: the shared pair, hlib_r_isr at ISR_AT; then the vector tables (any bus byte) --------------
; An interrupt while a library page is at MMU3: the hook RAM page back for the counts, then the library page again.
; (R itself does not matter here: the hook's last LD R,A sets it from the counts.)
        ORG ILIB_AT
irq_lib: push af
        nextreg MMU3,STPAGE
        pop af
        call hlib_r_isr                         ; returns with EI
        di
        push af
        ld a,(V_LIBPG)
        nextreg MMU3,a
        pop af
        ei
        ret
        ASSERT $ <= ISR_AT - 32
        ORG ISR_AT - 32                         ; not-address: hlib_r_set and hlib_r_add are 16 bytes each
        INCLUDE "lib/hlib_r.asm"
        ASSERT hlib_r_isr == ISR_AT
        ASSERT $ <= HOOK_I * 0x100
        ORG HOOK_I * 0x100
        DS 257,low ISR_AT
        ORG LIB_I * 0x100
        DS 257,low ILIB_AT
rom_end:

        ORG ROM_ORG
        INCLUDE "lib/hlib_pace.asm"

; ---- the XOR draw of one figure (IX = its record): its new image as the figure's patterns --------------------------
; A pace window (card patch.pace-limiter) from the entry to the return: the figure's patterns (an unchanged image:
; none) and the game's XOR draw (its stores NOPed: registers and memory only) both at 28 MHz, then a wait to the
; original draw's time for this draw's class (pace_target; TTAB, made at build time from the game's own routine),
; polled at 28 MHz (at 3.5 MHz the window's own cost was about 1,200 T a call). Two R windows: R is set before the XOR
; draw and after it.
e_pl:   nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        call hlib_pace_open
        call figure
        call pace_target                        ; V_TGT: the original's time of this draw
        ld a,DELTA_P
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        call SITE_LOCAL_XOR_DISPATCH            ; the game's draw, stores NOPed, at 28 MHz
        nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait                     ; at 28 MHz: the poll costs an eighth
        HLIB_SPEED_OUT V_SPD
        ld a,DELTA_P2
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- the original's time of the draw about to run (IX = its record) -> V_TGT. AF, BC, DE, HL lost --------------------
; TTAB[(dispatch 1-6 or 7 = 5 with the narrower new image, clear bit, mode, rows, column, row in character)]; the draw's inputs, read before the game's draw
; changes them. mode = 2 x old image painted (IX+25 bit 7) + new one paints; rows: new place's pixel row against the
; old one's (same, one lower, one higher, further); column: another one (in mode 2 the old image is painted one column
; to the left, so "same" means new = old - 1).
pace_target:
        ld de,(SITE_LOCAL_DRAW_NEW)
        ld hl,(SITE_LOCAL_DRAW_OLD)
        ld a,(SITE_LOCAL_DRAW_PAINT)
        rlca
        and 1
        bit 7,(ix+25)
        jr z,.s
        or 2
.s:     ld c,a                                  ; C = mode
        ld a,e
        and 31
        ld b,a
        ld a,c
        cp 2
        jr nz,.x
        inc b
.x:     ld a,l
        and 31
        cp b
        ld b,0
        jr z,.y
        ld b,8
.y:     ld a,d
        and 7
        or b
        ld b,a
        ld a,c
        rrca
        rrca
        or b
        ld c,a                                  ; C = mode x 64 + column x 8 + row in character
        call ybot                               ; A = the new row
        ex de,hl                                ; DE = old place
        ld h,a
        call ybot
        ld b,a
        ld a,h
        sub b                                   ; rows: new - old
        jr z,.dy
        ld b,16
        cp 1
        jr z,.a
        ld b,32
        cp 255
        jr z,.a
        ld b,48
.a:     ld a,c
        or b
        ld c,a
.dy:    ld a,(SITE_LOCAL_DRAW_KEY)              ; dispatch (old + new columns), held to 1-6
        or a
        jr nz,.k1
        inc a
.k1:    cp 7
        jr c,.k2
        ld a,6
.k2:    cp 5
        jr nz,.k3
        ld b,a
        ld a,(ix+2)                             ; new columns: 2 of the 5 = the narrower new image
        cp 3
        ld a,b
        jr nc,.k3
        ld a,7
.k3:    dec a
        add a,a
        ld b,a
        ld a,(SITE_LOCAL_DRAW_ROWS)
        rlca
        and 1
        add a,b
        add a,high TTAB
        ld h,a
        ld l,c
        ld l,(hl)
        ld a,(SITE_LOCAL_DRAW_EDGE)
        dec a
        jr nz,.t
        ld a,c
        rlca
        rlca
        and 3
        add a,low EDGEADD
        ld e,a
        ld d,high EDGEADD
        ld a,(de)
        add a,l
        ld l,a
.t:     ld h,0
        add hl,hl
        add hl,hl                               ; 1/4 lines -> 1/16 lines
        ld (V_TGT),hl
        ret

; ---- ball and shadow: the game's draw, then their patterns -----------------------------------------------------------
; A pace window too: the game's ball draw (stores NOPed) and the patterns at 28 MHz, then a wait to its time.
e_ball: nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        call hlib_pace_open
        ld hl,(SITE_LOCAL_SHADOW_SCREEN)
        ld a,h
        sub 0x20                                ; not-address: 0x2000 = the shadow not shown
        jr z,.k
        ld a,2
.k:     add a,low PTGT
        ld l,a
        ld h,high PTGT
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (V_TGT),hl
        ld a,DELTA_B1
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        call SITE_LOCAL_BALL_DRAW
        nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call ball
        ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait
        HLIB_SPEED_OUT V_SPD
        ld a,DELTA_B
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- the match loop after its draws: show the sprites in depth order, then the LD A,(flag) it replaces ---------------
e_commit:
        nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        call hlib_debt_open
        call commit
        ld a,7                                  ; not-address: the 3.5 MHz entry and exit, 1/16 lines
        call hlib_debt_close
        HLIB_SPEED_OUT V_SPD
        ld a,DELTA_C
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ld a,(SITE_LOCAL_MATCH_FLAG)
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- the match loop's exit: hide every sprite, then the DI / LD A,0 it replaces -------------------------------------
e_exit: nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        call hideall
        HLIB_SPEED_OUT V_SPD
        ld a,DELTA_X
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        di
        ld a,0
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- a full-screen scene from the match (goal, half time): sprites off until the next commit, then XOR A / OUT (254),A
e_scene:
        nextreg MMU3,STPAGE
        IM_IN
        HLIB_R_IN
        push af
        ld a,DELTA_S
        call hlib_r_set
        pop af
        nextreg 0x15,0                          ; sprites off (the entries stay: the next commit shows them again)
        xor a
        out (254),a
        HLIB_R_OUT
        IM_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- entry A -> HL (FIG + 32 A) ------------------------------------------------------------------------------------
entry:  rrca
        rrca
        rrca
        ld h,a
        and 0xE0
        ld l,a
        ld a,h
        and 0x1F
        add a,high FIG
        ld h,a
        ret

; ---- DE = screen address -> A = its pixel row (0-191) ---------------------------------------------------------------
ybot:   ld a,d
        and 7
        ld b,a
        ld a,e
        rrca
        rrca
        and 0x38
        or b
        ld b,a
        ld a,d
        rlca
        rlca
        rlca
        and 0xC0
        or b
        ret

; ---- one figure: entry k by the record's place in the table; hidden when no column is on screen ------------------------
figure: push ix
        pop hl
        ld de,SITE_FIGURE_TABLE
        or a
        sbc hl,de
        ret c                                   ; not a figure record: no sprite
        ld h,high KIDX
        ld a,(hl)
        inc a
        ret z
        dec a
        ld (V_K),a
        call entry
        ld (V_E),hl
        ld a,(hl)
        ld (V_WAS),a
        ld a,(ix+2)                             ; columns on screen
        or a
        jp z,.hide
        ld a,(ix+7)
        add a,40                                ; not-address: the view's first row: the picture's bottom row
        jp c,.hide
        cp 220                                  ; not-address: wholly below the screen
        jp nc,.hide
        ld (V_YB),a
        add a,32
        ld (V_Y),a
        ld l,(ix+5)
        ld h,(ix+6)
        ld de,(SITE_LOCAL_SCROLL)
        or a
        sbc hl,de
        res 0,l                                 ; the game shifts by 0, 2, 4, 6
        ld de,32 - 8 - 1                        ; not-address: sprite X of screen column 0, the game's - 8, the margin
        add hl,de
        ld (V_X),hl
; the team: records 0-7, 8-15; the keeper's second half goes with the team whose strip it wears
        ld b,0
        ld a,(V_K)
        cp 8
        jr c,.tk
        inc b
        cp 16
        jr c,.tk
        ld a,(SITE_FIGURE_TABLE + 14)
        xor (ix+14)
        and 7
        jr nz,.tk
        dec b
.tk:    ld a,b
        ld (V_KIND),a
        ld a,(ix+14)
        and 7
        ld (V_STRIP),a
        add a,a
        add a,a
        or b
        ld c,a
        ld a,(ix+15)
        and 7
        ld (V_SOCK),a
        rrca
        rrca
        rrca
        or c
        call row
        swapnib
        ld (V_ROW),a
; the picture: BC = number, raised arms + 1 (0 none)
        ld a,(ix+3)
        cp NPIC
        jp nc,.bad
        ld b,a
        ld c,0
        bit 0,(ix+0)
        jr z,.one
        cp NLEGS
        jr nc,.bad
        ld a,(ix+16)
        cp NARMS
        jr nc,.bad
        inc a
        ld c,a
.one:   ld hl,(V_E)
        ld a,l
        add a,E_KIND
        ld l,a
        ld a,(V_WAS)
        or a
        jr z,.new
        ld a,(V_KIND)
        cp (hl)
        jr nz,.new
        inc l
        ld a,b
        cp (hl)
        jr nz,.new
        inc l
        ld a,c
        cp (hl)
        ld a,0
        jr z,.go                                ; its set holds the picture
.new:   ld hl,(V_E)
        ld a,l
        add a,E_KIND
        ld l,a
        ld a,(V_KIND)
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld (hl),c
        push bc
        call alloc
        add a,a
        ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        out (c),a                               ; set s: 4-bit patterns 4s .. = 256-byte slot 2s
        pop bc
        ld a,1
.go:    ld (V_NEW),a
        ld hl,(V_E)
        inc l
        ld a,(hl)                               ; E_SET
        add a,a
        add a,a
        ld (V_PN),a
        ld a,l
        add a,E_ATTR - E_SET
        ld l,a
        ld (V_AP),hl
        xor a
        ld (V_CNT),a
        ld a,c
        or a
        jr z,.whole
        push bc
        add a,NPIC + NLEGS - 1
        call emit
        pop bc
        ld a,b
        add a,NPIC
        ld b,a
.whole: ld a,b
        call emit
        ld hl,(V_E)
        ld a,(V_CNT)
        ld (hl),a                               ; E_VIS
        inc l
        inc l
        ld a,(V_YB)
        ld (hl),a                               ; E_KEY
        ret
.bad:   ld hl,V_BAD
        inc (hl)
        ld hl,(V_E)
.hide:  ld (hl),0
        ret

; ---- palette key A -> its row A; a new one is written: 0, strip, inside, outline, socks, the team's 11 others ----------
row:    ld hl,ROWK
        ld b,NROWS
.f:     cp (hl)
        jr z,.got
        inc l
        djnz .f
        ld c,a
        ld hl,V_PR
        ld a,(hl)
        ld e,a
        inc a
        cp NROWS
        jr c,.w
        xor a
.w:     ld (hl),a
        ld a,e
        add a,low ROWK
        ld l,a
        ld h,high ROWK
        ld (hl),c
        nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        ld a,e
        swapnib
        nextreg 0x40,a
        nextreg 0x41,0
        ld a,(V_STRIP)
        add a,low ULA8
        ld l,a
        ld h,high ULA8
        ld a,(hl)
        nextreg 0x41,a                          ; 1 strip
        ld a,l
        add a,8
        ld l,a
        ld a,(hl)
        nextreg 0x41,a                          ; 2 inside
        nextreg 0x41,a                          ; 3 outline
        ld a,(V_SOCK)
        add a,low ULA8
        ld l,a
        ld a,(hl)
        nextreg 0x41,a                          ; 4 socks
        ld hl,KBASE
        ld a,(V_KIND)
        or a
        jr z,.k
        ld hl,KBASE + 11
.k:     ld b,11                                 ; not-address: entries 5-15
.c:     ld a,(hl)
        nextreg 0x41,a
        inc l
        djnz .c
        ld a,e
        ret
.got:   ld a,NROWS
        sub b
        ret

; ---- picture A: its sprites' attribute bytes at V_AP; a new picture's tiles to the pattern port ------------------------
emit:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de                               ; 12 a picture
        ld de,DESC
        add hl,de
        ld a,(hl)
        or a
        ret z                                   ; an empty half
        ld b,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        push de
        push bc
        ld de,(V_AP)
.t:     push hl
        ld a,(hl)
        ld hl,(V_X)
        add hl,a
        ld a,l
        ld (de),a                               ; X
        inc e
        inc e
        ld a,(V_ROW)
        bit 0,h
        jr z,.x
        inc a
.x:     ld (de),a                               ; palette row, X8
        dec e
        pop hl
        inc hl
        ld a,(V_Y)
        sub (hl)
        ld (de),a                               ; Y
        inc hl
        inc e
        inc e
        ld a,(V_PN)
        ld c,a
        inc a
        ld (V_PN),a
        ld a,c
        call pat5
        djnz .t
        ld (V_AP),de
        pop bc
        pop hl                                  ; the first tile
        ld a,(V_CNT)
        add a,b
        ld (V_CNT),a
        ld a,(V_NEW)
        or a
        ret z
        ld a,(V_KIND)
        or a
        jr z,upl
        ld de,(V_TOFF)
        add hl,de
        ; fall into upl

; B tiles from number HL to the pattern port (its index is set)
upl:    push bc
        push hl
        ld a,l
        and 63
        ld d,a
        ld e,0
        srl d
        rr e                                    ; its place in the page
        add hl,hl
        add hl,hl
        ld a,h
        add a,LIBPAGE
        di                                      ; a few T: the page and I change together (the interrupt's pulse outlasts it)
        ld (V_LIBPG),a
        nextreg MMU3,a
        ld a,LIB_I
        ld i,a
        ei
        ld a,d
        add a,high ST
        ld h,a
        ld l,e
        ld c,0x5B                               ; not-address: the pattern port
        .128 outi
        di
        nextreg MMU3,STPAGE
        ld a,HOOK_I
        ld i,a
        ei
        pop hl
        inc hl
        pop bc
        dec b
        jp nz,upl
        ret

; 4-bit pattern number A -> attribute bytes 3 and 4 at DE
pat5:   srl a
        push af
        or 0xC0                                 ; visible, 5th byte follows
        ld (de),a
        inc e
        pop af
        ld a,0x80                               ; 4-bit pattern, anchor, Y8 = 0
        jr nc,.n
        or 0x40                                 ; N6
.n:     ld (de),a
        inc e
        ret

; ---- a free pattern set for the entry V_E (not one a shown entry holds or the last commit showed) -> A, E_SET ----------
alloc:  ld b,NSETS
.try:   ld hl,V_RING
        ld a,(hl)
        ld c,a
        inc a
        cp NSETS
        jr c,.w
        xor a
.w:     ld (hl),a
        push bc
        ld hl,FIG
        ld b,NFIG
        ld de,ENT - E_SHOWN
.chk:   ld a,(hl)
        inc l
        or a
        jr z,.ns
        ld a,(hl)
        cp c
        jr z,.busy
.ns:    inc l
        inc l
        ld a,(hl)
        cp c
        jr z,.busy
        add hl,de
        djnz .chk
        pop bc
        jr .take
.busy:  pop bc
        djnz .try
        ld hl,V_BAD
        inc (hl)
.take:  ld hl,(V_E)
        inc l
        ld (hl),c
        ld a,c
        ret

; ---- ball (5 rows) and shadow (1 row) --------------------------------------------------------------------------------
ball:   ld hl,V_BUP
        ld a,(hl)
        or a
        jr nz,.up
        inc (hl)
        ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        ld a,62                                 ; not-address: 4-bit pattern 124
        out (c),a
        ld hl,(V_TBALL)
        ld b,4
        call upl
.up:    ld de,(SITE_LOCAL_BALL_SCREEN)
        ld hl,(SITE_LOCAL_BALL_GFX)
        ld bc,5 * 256 + BALL_E                  ; not-address: ball rows
        call small
        ld de,(SITE_LOCAL_SHADOW_SCREEN)
        ld hl,(SITE_LOCAL_SHADOW_GFX)
        ld bc,256 + SHAD_E                      ; not-address: one row
        ; fall into small

; DE = screen address (bottom row, right byte), HL = the image's last byte, B = rows, C = entry
small:  push de
        ld de,SITE_LOCAL_BALL_IMAGE
        or a
        sbc hl,de
        ld h,high BIDX
        ld a,(hl)
        ld (V_BI),a
        pop de
        ld a,c
        call entry
        ld a,d
        sub high 0x4000                         ; not-address: screen pixel rows 0x40-0x57
        cp 0x18
        jr c,.on
        ld (hl),0                               ; off screen (0x2000: the game's "not drawn")
        ret
.on:    push hl
        push bc
        call ybot
        ld (V_YB),a
        ld a,e
        and 31
        dec a                                   ; the left byte's column (signed)
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_BI)
        and 7
        add hl,a
        ld de,32 - 1                            ; not-address: sprite X of screen column 0, less the margin
        add hl,de
        ex de,hl
        pop bc
        pop hl
        ld (hl),1                               ; E_VIS
        inc l
        inc l
        ld a,(V_YB)
        ld (hl),a                               ; E_KEY
        ld a,l
        add a,E_ATTR - E_KEY
        ld l,a
        ld (hl),e
        inc l
        ld a,(V_YB)
        add a,32
        sub b                                   ; the margin's row above the image
        ld (hl),a
        inc l
        ld a,d
        and 1
        ld b,a
        ld a,c
        cp SHAD_E
        ld a,124                                ; not-address: the ball's pattern
        jr nz,.b
        ld a,(V_BI)
        swapnib
        and 3
        add a,125                               ; not-address: the shadows' patterns
        ld c,0xE0
        jr .p
.b:     ld c,0xF0
.p:     ex de,hl
        ld h,a
        ld a,b
        or c
        ld (de),a
        inc e
        ld a,h
        jp pat5

; ---- commit: depth order, attributes, the rest hidden ----------------------------------------------------------------
commit: ld a,(FIG + ENT * SHAD_E)
        or a
        jr z,.ks
        ld a,(FIG + ENT * SHAD_E + E_KEY)
        ld (FIG + ENT * BALL_E + E_KEY),a       ; the ball's depth is its shadow's
.ks:    xor a
        ld (V_N),a
        ld hl,FIG + E_SHOWN
        ld b,NFIG
        ld de,ENT
.cs:    ld (hl),0xFF
        add hl,de
        djnz .cs
        ld c,0
        ld hl,FIG
.each:  ld a,(hl)
        or a
        jr z,.nx
        push hl
        inc l
        inc l
        ld b,(hl)
        call insert
        pop hl
.nx:    ld de,ENT
        add hl,de
        inc c
        ld a,c
        cp BALL_E + 1
        jr c,.each
        ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        xor a
        out (c),a
        ld d,0                                  ; sprites written
        ld hl,FIG + ENT * SHAD_E
        ld a,(hl)
        or a
        call nz,put
        ld a,(V_N)
        or a
        jr z,.hide
        ld b,a
        ld hl,ORDER
.o:     push bc
        push hl
        ld a,(hl)
        call entry
        call put
        pop hl
        pop bc
        inc l
        djnz .o
.hide:  ld a,(V_USED)
        ld e,a
        ld a,d
        ld (V_USED),a
.h:     ld a,d
        cp e
        jr nc,.done
        xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        inc d
        jr .h
.done:  nextreg 0x15,SPR_ON
        ret

; entry HL: its sprites' attribute bytes to the port, E_SHOWN; D counts
put:    ld b,(hl)
        ld a,d
        add a,b
        ld d,a
        inc l
        ld e,(hl)
        inc l
        inc l
        ld (hl),e                               ; E_SHOWN
        ld a,l
        add a,E_ATTR - E_SHOWN
        ld l,a
        ld a,b
.q:     ld c,0x57                               ; not-address: the attribute port
        .5 outi
        dec a
        jr nz,.q
        ret

; C = entry, B = its key: into the depth order (stable: equal keys keep entry order)
insert: ld a,(V_N)
        ld e,a
        add a,low OKEY
        ld l,a
        ld h,high OKEY
.j:     ld a,e
        or a
        jr z,.put
        dec hl
        ld a,(hl)
        cp b
        jr z,.back
        jr c,.back
        inc hl
        ld (hl),a
        ld a,l
        add a,31
        ld l,a
        ld a,(hl)
        inc hl
        ld (hl),a
        ld a,l
        sub 33
        ld l,a
        dec e
        jr .j
.back:  inc hl
.put:   ld (hl),b
        ld a,l
        add a,32
        ld l,a
        ld (hl),c
        ld hl,V_N
        inc (hl)
        ret

; ---- every sprite hidden, every entry cleared --------------------------------------------------------------------------
hideall:
        nextreg 0x15,0
        ld hl,FIG
        ld de,ENT - E_SHOWN
        ld b,SHAD_E + 1
.l:     ld (hl),0
        inc l
        inc l
        inc l
        ld (hl),0xFF
        add hl,de
        djnz .l
        ld hl,ROWK                              ; every palette row free: the next match may wear other colours
        ld b,NROWS
.r:     ld (hl),0xFF
        inc l
        djnz .r
        xor a
        ld (V_PR),a
        ret
        ASSERT $ <= ILIB_AT

; ---- the loader stub's setup: the shadow's and the ball's palette rows, transparency, sprites off ------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,14 * 16                    ; not-address: palette rows 14, 15
        ld hl,colours
        ld b,32
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; transparent pixel value 0
        nextreg 0x15,0                          ; sprites off until the first commit
        ret
colours: DB 0x00,0x00,0x00,0x00,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF,0x92,0x02,0x88,0xFA
        DB 0x00,0xFF,0x00,0x00,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF,0x92,0x02,0x88,0xFA
setup_end:

        SAVEBIN "imd_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "imd_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

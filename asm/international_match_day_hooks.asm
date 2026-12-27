; International Match Day (Ocean 1986, 128K) - every player, the keeper, the ball and its shadow as hardware sprites;
; pitch, lines, goals, crowd, clock, score and menus stay on the ULA. Engine nexclash/international_match_day.py,
; facts games/international_match_day.md, sites docs/sites/international_match_day.json (every game address below is
; a SITE_* name).
;
; The game draws each figure by XOR straight to the screen, old and new image in one pass (the draw dispatch
; local.xor.dispatch, unrolled loops local.xor.loops), and repaints the colour cells under it (local.cell.paint).
; The build turns those stores into NOPs (same registers, same memory, only the screen is left alone) and:
;   e_pl     (CALL of the XOR draw): the record's new image (its buffer, rows, screen place) becomes 2 x 2 16 x 16
;            4-bit patterns in a free pattern set; pixel = 1 + ink (strip colour above the bottom 8 rows, socks
;            colour there), FILLN inside the figure's row span (solid), 0 outside (transparent).
;   e_ball   (CALL of the ball draw): ball (5 rows) and shadow (1 row) as one pattern each, double buffered.
;   e_commit (the match loop after every draw): sprites written in depth order, shadow first, then figures and
;            ball by bottom row (lower = nearer = in front; the ball by its shadow); the rest hidden.
;   e_exit   (the match loop's exit): every sprite hidden.
; Hook RAM is Next page STPAGE mapped at MMU3 (0x6000-0x7FFF) while a hook runs, interrupts on: the IM 2 handler
; pages only slot 6/7 through 7FFD (ROM 1 both times) and never reads or writes 0x6000-0x7FFF, and the hooks read
; game data only at 0x8000 and up. Hooks run at 28 MHz and give the caller's speed back; R is handed back as the
; original leaves it (the game reads R at local.r.read).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2300                            ; not-address: alt ROM image hook origin (ROM 0x22CB-0x3CFF never read)
MMU3      EQU 0x53                              ; not-address: NextReg MMU slot 3
STPAGE    EQU 26                                ; not-address: the hook RAM page (bank 13, first half)
GAMEPAGE  EQU 11                                ; not-address: bank 5's second page, MMU3's page in a 128K game
ST        EQU 0x6000                            ; not-address: MMU3's window, where STPAGE shows while a hook runs
HLIB_V_R  EQU ST + 0                            ; 3 bytes: R at entry, R to set, A saved
V_SPD     EQU ST + 3                            ; the caller's speed
V_RING    EQU ST + 4                            ; next pattern set to try (0 .. NSETS-1)
V_P       EQU ST + 5                            ; 2 bytes: the image's last byte (bottom row, right byte)
V_ROWS    EQU ST + 7                            ; image rows
V_INKS    EQU ST + 8                            ; pixel value above SOCKROW (1 + strip ink)
V_INKK    EQU ST + 9                            ; pixel value from SOCKROW down (1 + socks ink)
V_CR      EQU ST + 10                           ; canvas row being decoded
V_B0      EQU ST + 11                           ; 3 bytes: the row's image bytes, left to right
V_S0      EQU ST + 14                           ; 3 bytes: the row's span (solid inside the figure)
V_K       EQU ST + 17                           ; this entry
V_N       EQU ST + 18                           ; entries in the depth order
V_USED    EQU ST + 19                           ; sprites the last commit wrote
V_BALLN   EQU ST + 20                           ; 0 / 2: the ball's pattern pair
V_BAD     EQU ST + 22                           ; no free pattern set (the verifier fails on it)
V_YB      EQU ST + 23                           ; bottom row on screen
V_SX      EQU ST + 24                           ; 2 bytes: sprite X (9 bits)
V_SY      EQU ST + 26                           ; sprite Y
V_SN      EQU ST + 27                           ; 4-bit pattern number
V_SPAL    EQU ST + 28                           ; attribute 2's palette offset bits
V_SET     EQU ST + 29                           ; pattern set
V_TP      EQU ST + 31                           ; nibble table page of the row being decoded
V_RBP     EQU ST + 0xBE                         ; 2 bytes: next right-tile row record (RB)
V_TGT     EQU ST + 0x1C0                        ; 2 bytes: the pace window's target (1/16 lines at 3.5 MHz)
HLIB_V_PACE EQU ST + 0x1D0                      ; 26 bytes: the shared pace library's state, zero at start
HLIB_PACE_NL EQU 311                            ; not-address: lines a frame, 128K timing
PTGT      EQU ST + 0x140                        ; 2 x 9 x 2 + 2 x 2 bytes: pace targets (draw by dispatch x clear bit, ball by shadow)
V_HLIN    EQU ST + 0x1C2                        ; 2 bytes: HL at the draw (the new image's last byte)
V_WAS     EQU ST + 0x1C4                        ; the figure's E_VIS before this draw
CPTR      EQU ST + 0x100                        ; NFIG x 2 bytes: each figure's image cache (rows, inks, image: 88 bytes)
RB        EQU ST + 0x400                        ; 16 rows x 3 bytes: right tile (image byte, span, table page)
NIBT      EQU ST + 0x800                        ; nibble tables: ink i (0-7) at NIBT + 0x200 i (pixels 0-1), + 0x100 (2-3)
SOLB      EQU NIBT + 0x1000                       ; solid nibble tables (image or span = the colour): the ball (BALLINK)
SOLS      EQU ST + 0x1A00                       ; ... and the shadow (SHADINK)
FIG       EQU ST + 0x20                         ; NENT entries of ENT bytes
OKEY      EQU ST + 0xC0                         ; the depth order's keys
ORDER     EQU OKEY + 32                         ; the depth order's entries (same page as OKEY)
TSMR      EQU ST + 0x200                        ; x | x>>1 | ... (from the leftmost set pixel to the right)
TSML      EQU TSMR + 256                        ; x | x<<1 | ... (from the left to the rightmost set pixel)
E_VIS     EQU 0                                 ; not-address: entry fields
E_XL      EQU 1                                 ; not-address
E_XH      EQU 2                                 ; not-address
E_Y       EQU 3                                 ; not-address
E_SET     EQU 4                                 ; not-address
E_PAL     EQU 5                                 ; not-address
E_KEY     EQU 6                                 ; not-address
E_SHOWN   EQU 7                                 ; not-address: the set the last commit showed (0xFF none)
ENT       EQU 8                                 ; not-address
NFIG      EQU 17                                ; not-address: figure records (16 + the spare)
BALL_E    EQU 17                                ; not-address: the ball's entry
SHAD_E    EQU 18                                ; not-address: the shadow's entry
REC       EQU 27                                ; not-address: bytes a figure record
NSETS     EQU 31                                ; not-address: pattern sets of 4 (patterns 0-123)
BALLPAT   EQU 124                               ; not-address: ball 124 / 126, shadow 125 / 127
FILLN     EQU 9                                 ; not-address: palette index of the solid fill (the pitch green)
SOCKROW   EQU 24                                ; not-address: canvas rows 24-31 take the socks colour
BALLINK   EQU 8                                 ; not-address: 1 + white
SHADINK   EQU 1                                 ; not-address: 1 + black
SPR_ON    EQU 0x01                              ; not-address: NR 0x15 sprites visible, S L U, not over the border
DELTA_P   EQU 119                               ; not-address: R correction e_pl before the XOR draw
DELTA_S   EQU 120                               ; not-address: R correction e_scene
DELTA_P2  EQU 119                               ; not-address: R correction e_pl after the XOR draw
DELTA_B1  EQU 119                               ; not-address: R correction e_ball before the ball draw
DELTA_B   EQU 119                               ; not-address: R correction e_ball after the ball draw
DELTA_C   EQU 119                               ; not-address: R correction e_commit (O 1, E 6, N 4)
DELTA_X   EQU 120                               ; not-address: R correction e_exit (O 2, E 6, N 4)

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- the XOR draw of one figure (IX = its record): its new image as the figure's patterns --------------------------
; A pace window (card patch.pace-limiter) from the entry to the return: the figure's patterns (an unchanged image:
; none) and the game's XOR draw (its stores NOPed: registers and memory only) both at 28 MHz, then a wait to the
; original draw's time (PTGT: the mean over the recording by dispatch and clear bit), polled at 28 MHz (at 3.5 MHz
; the window's own cost was about 1,200 T a call). Two R windows: R is set before the XOR draw and after it.
e_pl:   nextreg MMU3,STPAGE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld (V_HLIN),hl
        HLIB_SPEED_IN V_SPD
        call hlib_pace_open
        call figure
        ld a,(SITE_LOCAL_DRAW_KEY)              ; dispatch 0-8 (old + new columns)
        cp 9
        jr c,.k
        ld a,8
.k:     add a,a
        ld l,a
        ld a,(SITE_LOCAL_DRAW_ROWS)
        rlca
        and 1
        add a,l
        add a,a
        add a,low PTGT
        ld l,a
        ld h,high PTGT
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (V_TGT),hl
        ld a,DELTA_P
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg MMU3,GAMEPAGE
        call SITE_LOCAL_XOR_DISPATCH            ; the game's draw, stores NOPed, at 28 MHz
        nextreg MMU3,STPAGE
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
        nextreg MMU3,GAMEPAGE
        ret

; ---- ball and shadow: the game's draw, then their patterns -----------------------------------------------------------
; A pace window too: the game's ball draw (stores NOPed) and the patterns at 28 MHz, then a wait to its time.
e_ball: nextreg MMU3,STPAGE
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
.k:     add a,low PTGT + 36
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
        nextreg MMU3,GAMEPAGE
        call SITE_LOCAL_BALL_DRAW
        nextreg MMU3,STPAGE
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
        nextreg MMU3,GAMEPAGE
        ret

; ---- the match loop after its draws: show the sprites in depth order, then the LD A,(flag) it replaces ---------------
e_commit:
        nextreg MMU3,STPAGE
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
        nextreg MMU3,GAMEPAGE
        ret

; ---- the match loop's exit: hide every sprite, then the DI / LD A,0 it replaces -------------------------------------
e_exit: nextreg MMU3,STPAGE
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
        nextreg MMU3,GAMEPAGE
        ret

; ---- a full-screen scene from the match (goal, half time): sprites off until the next commit, then XOR A / OUT (254),A
e_scene:
        nextreg MMU3,STPAGE
        HLIB_R_IN
        push af
        ld a,DELTA_S
        call hlib_r_set
        pop af
        nextreg 0x15,0                          ; sprites off (the entries stay: the next commit shows them again)
        xor a
        out (254),a
        HLIB_R_OUT
        nextreg MMU3,GAMEPAGE
        ret

; ---- entry A -> HL (FIG + 8 A; the table stays inside one 256-byte page) ---------------------------------------------
entry:  add a,a
        add a,a
        add a,a
        add a,low FIG
        ld l,a
        ld h,high FIG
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

; ---- one figure: entry k = (IX - table) / 27; hidden when no column is on screen -------------------------------------
figure: push ix
        pop hl
        ld de,SITE_FIGURE_TABLE
        or a
        sbc hl,de
        ret c                                   ; not a figure record: no sprite
        ld b,0
.k:     ld a,h
        or a
        jr nz,.sub
        ld a,l
        cp REC
        jr c,.got
.sub:   ld de,REC
        or a
        sbc hl,de
        inc b
        ld a,b
        cp NFIG
        ret nc
        jr .k
.got:   or a
        ret nz                                  ; not at a record's start
        ld a,b
        ld (V_K),a
        call entry
        ld a,(ix+2)                             ; columns on screen
        or a
        jr nz,.vis
        ld (hl),a                               ; E_VIS = 0
        ret
.vis:   ld c,a
        push hl
        ld e,(ix+8)
        ld d,(ix+9)                             ; new screen address: bottom row, right byte
        call ybot
        ld (V_YB),a
        ld a,e
        and 31
        ld b,a                                  ; its column
        ld a,c
        cp 3
        jr nc,.full
        ld a,b
        cp 16
        jr nc,.full
        ld a,b                                  ; cut at the left edge: the right byte is on screen
        sub 2
        jr .col
.full:  ld a,c                                  ; whole, or cut at the right edge: the left byte is on screen
        dec a
        neg
        add a,b
.col:   ld l,a                                  ; A = the image's left column (signed)
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32                                ; not-address: sprite X of screen column 0
        add hl,de
        ex de,hl
        pop hl
        push hl
        ld a,(hl)
        ld (V_WAS),a
        ld (hl),1                               ; E_VIS
        inc hl
        ld (hl),e                               ; E_XL
        inc hl
        ld (hl),d                               ; E_XH
        inc hl
        ld a,(V_YB)
        inc a                                   ; 32 + bottom row - 31: the top tile's Y
        ld (hl),a                               ; E_Y
        inc hl
        inc hl
        ld (hl),0                               ; E_PAL
        inc hl
        ld a,(V_YB)
        ld (hl),a                               ; E_KEY
        ld a,(SITE_LOCAL_DRAW_ROWS)
        and 127
        cp 33
        jr c,.r
        ld a,32
.r:     ld (V_ROWS),a
        ld hl,(V_HLIN)
        bit 6,(ix+0)                            ; the bottom-edge path: the image the draw gets in HL (a rebuilt copy)
        jr nz,.b
        bit 5,(ix+0)                            ; the buffer just built: bit 5 clear = +20, set = +22
        jr nz,.b2
        ld l,(ix+20)
        ld h,(ix+21)
        jr .b
.b2:    ld l,(ix+22)
        ld h,(ix+23)
.b:     ld a,(V_ROWS)                           ; the top row's left byte: last byte - 3 rows + 1
        ld e,a
        add a,a
        add a,e
        dec a
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (V_P),hl
        ld a,(ix+14)
        and 7
        add a,a
        add a,high NIBT
        ld (V_INKS),a                           ; strip colour's table page
        ld a,(ix+15)
        and 7
        add a,a
        add a,high NIBT
        ld (V_INKK),a                           ; socks colour's table page
; The image cache: the same rows, colours and image bytes as this figure's last upload, and the figure shown since
; (a hidden figure's set may be another's now) -> its set already holds the patterns: nothing to upload.
        call cache
        jr nz,.up
        pop hl
        ret
.up:    pop hl
        call alloc
        add a,a                                 ; set s: 4-bit patterns 4s .. 4s+3 = 256-byte slots 2s, 2s+1
        ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        out (c),a
        xor a
        call fhalf
        ld a,16
        ; fall into fhalf

; ---- canvas rows A .. A+15 streamed to the pattern port: the left tile (pixels 0-15) row by row, the right tile
; (16-23, the rest clear) from RB after them. Nibbles from the ink's table (NIBT): index = 4 image bits, 4 span bits.
        MACRO NIB4                              ; C = image byte, E = its span, D = table page: 4 bytes out
        ld a,e
        swapnib
        and 0x0F
        ld l,a
        ld a,c
        and 0xF0
        or l
        ld l,a
        ld h,d
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        ld a,c
        swapnib
        and 0xF0
        ld l,a
        ld a,e
        and 0x0F
        or l
        ld l,a
        ld h,d
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        ENDM
fhalf:  ld hl,RB
        ld (V_RBP),hl
        ld b,16
.r:     push bc
        push af
        call frow
        pop af
        pop bc
        inc a
        djnz .r
        ld hl,RB
        ld b,16
.t:     ld c,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        push hl
        NIB4
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        pop hl
        djnz .t
        ret

; canvas row A (0 top - 31 bottom; the image rows sit at the bottom, read top first from V_P)
frow:   ld c,a
        ld a,32
        sub c
        ld b,a
        ld a,(V_ROWS)
        cp b
        jr nc,.img                              ; rows >= 32 - row: an image row
        xor a
        ld b,8
.z:     out (0x5B),a
        djnz .z
        ld hl,(V_RBP)
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),high NIBT
        inc l
        ld (V_RBP),hl
        ret
.img:   ld a,c
        cp SOCKROW
        ld a,(V_INKS)
        jr c,.st
        ld a,(V_INKK)
.st:    ld (V_TP),a
        ld hl,(V_P)
        ld de,V_B0
        ldi
        ldi
        ldi
        ld (V_P),hl
        ld h,high TSMR                          ; span: from the leftmost set pixel to the right ...
        ld a,(V_B0)
        ld l,a
        ld a,(hl)
        ld (V_S0),a
        ld a,l
        or a
        jr nz,.r1
        ld a,(V_B0 + 1)
        ld l,a
        ld a,(hl)
        ld (V_S0 + 1),a
        ld a,l
        or a
        jr nz,.r2
        ld a,(V_B0 + 2)
        ld l,a
        ld a,(hl)
        ld (V_S0 + 2),a
        jr .l
.r1:    ld a,0xFF
        ld (V_S0 + 1),a
.r2:    ld a,0xFF
        ld (V_S0 + 2),a
.l:     ld h,high TSML                          ; ... and from the rightmost set pixel to the left
        ld a,(V_B0 + 2)
        ld l,a
        ld a,(V_S0 + 2)
        and (hl)
        ld (V_S0 + 2),a
        ld a,l
        or a
        jr nz,.o
        ld a,(V_B0 + 1)
        ld l,a
        ld a,(V_S0 + 1)
        and (hl)
        ld (V_S0 + 1),a
        ld a,l
        or a
        jr nz,.o
        ld a,(V_B0)
        ld l,a
        ld a,(V_S0)
        and (hl)
        ld (V_S0),a
.o:     ld a,(V_TP)
        ld d,a
        ld a,(V_B0)
        ld c,a
        ld a,(V_S0)
        ld e,a
        NIB4
        ld a,(V_B0 + 1)
        ld c,a
        ld a,(V_S0 + 1)
        ld e,a
        NIB4
        ld hl,(V_RBP)
        ld a,(V_B0 + 2)
        ld (hl),a
        inc l
        ld a,(V_S0 + 2)
        ld (hl),a
        inc l
        ld (hl),d
        inc l
        ld (V_RBP),hl
        ret

; ---- V_B0..2 -> V_S0..2: pixels from the leftmost to the rightmost set pixel of the row ------------------------------
span3:  ld h,high TSMR
        ld c,0
        ld a,(V_B0)
        call .sr
        ld (V_S0),a
        ld a,(V_B0 + 1)
        call .sr
        ld (V_S0 + 1),a
        ld a,(V_B0 + 2)
        call .sr
        ld (V_S0 + 2),a
        ld h,high TSML
        ld c,0
        ld a,(V_B0 + 2)
        call .sl
        ld b,a
        ld a,(V_S0 + 2)
        and b
        ld (V_S0 + 2),a
        ld a,(V_B0 + 1)
        call .sl
        ld b,a
        ld a,(V_S0 + 1)
        and b
        ld (V_S0 + 1),a
        ld a,(V_B0)
        call .sl
        ld b,a
        ld a,(V_S0)
        and b
        ld (V_S0),a
        ret
.sr:
.sl:    ld l,a                                  ; A = table[A] OR seen; seen = 0xFF once a byte had a pixel
        ld a,(hl)
        or c
        inc l
        dec l
        ret z
        ld c,0xFF
        ret

; Z = the cache holds this image; NZ = not (the cache now holds it, or is marked empty for over 28 rows)
cache:  ld a,(V_K)
        add a,a
        add a,low CPTR
        ld l,a
        ld h,high CPTR
        ld e,(hl)
        inc l
        ld d,(hl)                               ; DE = the figure's cache
        push de
        ld a,(V_ROWS)
        dec a
        cp 28
        jr nc,.ms                               ; 0 or over 28 rows: never cached
        ld a,(V_WAS)
        or a
        jr z,.ms
        ld a,(V_ROWS)
        ld b,a
        ld a,(de)
        cp b
        jr nz,.ms
        inc de
        ld a,(V_INKS)
        ld c,a
        ld a,(de)
        cp c
        jr nz,.ms
        inc de
        ld a,(V_INKK)
        ld c,a
        ld a,(de)
        cp c
        jr nz,.ms
        inc de
        ld a,b
        add a,a
        add a,b
        ld b,a                                  ; 3 bytes a row
        ld hl,(V_P)
.cm:    ld a,(de)
        cp (hl)
        jr nz,.ms
        inc de
        inc hl
        djnz .cm
        pop de
        ret                                     ; Z
.ms:    pop de
        ld a,(V_ROWS)
        dec a
        cp 28
        jr nc,.inv
        inc a
        ld (de),a
        inc de
        ld c,a
        ld a,(V_INKS)
        ld (de),a
        inc de
        ld a,(V_INKK)
        ld (de),a
        inc de
        ld a,c
        add a,a
        add a,c
        ld c,a
        ld b,0
        ld hl,(V_P)
        ldir
        or 1                                    ; NZ
        ret
.inv:   ld a,0xFF
        ld (de),a
        or a                                    ; NZ (A = 0xFF)
        ret

; ---- a free pattern set for entry HL (not the one any entry holds or the last commit showed) -> A, E_SET ------------
alloc:  push hl
        ld b,NSETS
.try:   ld a,(V_RING)
        ld c,a
        inc a
        cp NSETS
        jr c,.w
        xor a
.w:     ld (V_RING),a
        push bc
        ld hl,FIG
        ld b,NFIG
.chk:   ld a,(hl)
        or a
        jr z,.ns
        push hl
        ld de,E_SET
        add hl,de
        ld a,(hl)
        pop hl
        cp c
        jr z,.busy
.ns:    push hl
        ld de,E_SHOWN
        add hl,de
        ld a,(hl)
        pop hl
        cp c
        jr z,.busy
        ld de,ENT
        add hl,de
        djnz .chk
        pop bc
        ld a,c
        jr .take
.busy:  pop bc
        djnz .try
        ld hl,V_BAD
        inc (hl)
        ld a,c
.take:  pop hl
        push hl
        ld de,E_SET
        add hl,de
        ld (hl),a
        pop hl
        ret

; ---- ball (5 rows) and shadow (1 row): 2 bytes a row, one pattern each ---------------------------------------------
ball:   ld a,(V_BALLN)
        xor 2
        ld (V_BALLN),a
        ld de,(SITE_LOCAL_BALL_SCREEN)
        ld hl,(SITE_LOCAL_BALL_GFX)
        ld b,5                                  ; not-address: ball rows
        ld a,high SOLB
        ld c,BALL_E
        call small
        ld de,(SITE_LOCAL_SHADOW_SCREEN)
        ld hl,(SITE_LOCAL_SHADOW_GFX)
        ld b,1
        ld a,high SOLS
        ld c,SHAD_E
        ; fall into small

; DE = screen address (bottom row, right byte), HL = the image's last byte, B = rows, A = colour, C = entry
small:  ld (V_INKS),a
        ld (V_INKK),a
        ld a,b
        ld (V_ROWS),a
        ld (V_P),hl
        ld a,c
        call entry
        ld a,d
        sub high 0x4000                         ; not-address: screen pixel rows 0x40-0x57
        cp 0x18
        jr c,.on
        ld (hl),0                               ; off screen (0x2000: the game's "not drawn")
        ret
.on:    push hl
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
        ld de,32                                ; not-address: sprite X of screen column 0
        add hl,de
        ex de,hl
        pop hl
        push hl
        ld (hl),1
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(V_ROWS)
        ld b,a
        ld a,(V_YB)
        add a,33
        sub b                                   ; 32 + bottom row - (rows - 1)
        ld (hl),a
        inc hl
        ld a,c
        sub BALL_E
        ld b,a
        ld a,(V_BALLN)
        add a,b
        add a,BALLPAT
        ld (hl),a                               ; E_SET = the pattern
        inc hl
        ld (hl),0
        inc hl
        ld b,a
        ld a,(V_YB)
        ld (hl),a                               ; E_KEY
        pop hl
        ld a,b
        srl a                                   ; 256-byte slot, N6 to bit 7
        jr nc,.p
        or 0x80
.p:     ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        out (c),a
        xor a
.row:   push af
        call srow
        pop af
        inc a
        cp 16
        jr c,.row
        ret

; pattern row A of a small image: rows 0 .. rows-1 hold the image, top first
srow:   ld c,a
        ld a,(V_ROWS)
        dec a
        sub c                                   ; r: from the bottom
        jr nc,.img
        ld b,8
        xor a
.z:     out (0x5B),a
        djnz .z
        ret
.img:   add a,a
        inc a                                   ; 2 r + 1: back to the row's left byte
        ld e,a
        ld d,0
        ld hl,(V_P)
        or a
        sbc hl,de
        ld de,V_B0
        ldi
        ldi
        xor a
        ld (de),a                               ; a clear third byte: the span tables need no 2-byte form
        call span3
        ld a,(V_INKS)                           ; the solid table's page
        ld d,a
        ld a,(V_B0)
        ld c,a
        ld a,(V_S0)
        ld e,a
        NIB4
        ld a,(V_B0 + 1)
        ld c,a
        ld a,(V_S0 + 1)
        ld e,a
        NIB4
        ret

; ---- commit: depth order, attributes, the rest hidden ----------------------------------------------------------------
commit: ld a,SHAD_E
        call entry
        ld a,(hl)
        or a
        jr z,.ks
        ld de,E_KEY
        add hl,de
        ld b,(hl)
        ld a,BALL_E
        call entry
        ld de,E_KEY
        add hl,de
        ld (hl),b                               ; the ball's depth is its shadow's
.ks:    xor a
        ld (V_N),a
        ld hl,FIG + E_SHOWN
        ld b,NFIG
        ld de,ENT
.cs:    ld (hl),0xFF
        add hl,de
        djnz .cs
        ld c,0
.each:  ld a,c
        call entry
        ld a,(hl)
        or a
        jr z,.nx
        ld de,E_KEY
        add hl,de
        ld b,(hl)
        call insert
.nx:    inc c
        ld a,c
        cp BALL_E + 1
        jr c,.each
        ld bc,0x303B                            ; not-address: sprite slot / pattern select port
        xor a
        out (c),a
        ld d,0                                  ; sprites written
        ld a,SHAD_E
        call entry
        ld a,(hl)
        or a
        call nz,one
        ld a,(V_N)
        or a
        jr z,.hide
        ld b,a
        ld hl,ORDER
.o:     push bc
        push hl
        ld a,(hl)
        cp BALL_E
        push af
        call entry
        pop af
        jr nz,.f
        call one
        jr .on
.f:     call four
.on:    pop hl
        pop bc
        inc hl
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

; HL = entry -> V_SX, V_SY, V_SET, V_SPAL
fields: inc hl
        ld a,(hl)
        ld (V_SX),a
        inc hl
        ld a,(hl)
        ld (V_SX + 1),a
        inc hl
        ld a,(hl)
        ld (V_SY),a
        inc hl
        ld a,(hl)
        ld (V_SET),a
        inc hl
        ld a,(hl)
        ld (V_SPAL),a
        inc hl
        inc hl
        ret                                     ; HL at E_SHOWN

; a ball / shadow entry: one sprite
one:    call fields
        ld a,(V_SET)
        ld (V_SN),a
        jr spr

; a figure entry: four sprites (left / right, top / bottom)
four:   call fields
        ld a,(V_SET)
        ld (hl),a                               ; E_SHOWN
        add a,a
        add a,a
        ld (V_SN),a
        call spr
        call right
        call spr
        ld hl,(V_SX)
        ld bc,-16                               ; not-address: back to the left tile
        add hl,bc
        ld (V_SX),hl
        ld a,(V_SY)
        add a,16
        ld (V_SY),a
        ld hl,V_SN
        inc (hl)
        call spr
        call right
        ; fall into spr

; one 4-bit sprite from V_SX, V_SY, V_SN, V_SPAL; D counts
spr:    ld a,(V_SX)
        out (0x57),a
        ld a,(V_SY)
        out (0x57),a
        ld a,(V_SX + 1)
        and 1
        ld b,a
        ld a,(V_SPAL)
        or b
        out (0x57),a
        ld a,(V_SN)
        ld b,a
        srl a
        or 0xC0                                 ; visible, 5th byte follows
        out (0x57),a
        ld a,b
        and 1
        rrca
        rrca                                    ; N6 to bit 6
        or 0x80                                 ; 4-bit pattern, anchor, Y8 = 0
        out (0x57),a
        inc d
        ret

right:  ld hl,(V_SX)
        ld bc,16                                ; not-address: one tile to the right
        add hl,bc
        ld (V_SX),hl
        ld hl,V_SN
        inc (hl)
        ret

; ---- every sprite hidden, every entry cleared --------------------------------------------------------------------------
hideall:
        nextreg 0x15,0
        ld hl,FIG
        ld b,SHAD_E + 1
.l:     ld (hl),0
        push hl
        ld de,E_SHOWN
        add hl,de
        ld (hl),0xFF
        pop hl
        ld de,ENT
        add hl,de
        djnz .l
        ret
rom_end:

; ---- the loader stub's setup: sprite palette, transparency, sprites off ----------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld b,16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; transparent pixel value 0
        nextreg 0x15,0                          ; sprites off until the first commit
        ret
colours: DB 0x00,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF,0x1C,0x00,0x00,0x00,0x00,0x00,0x00
setup_end:

        SAVEBIN "imd_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "imd_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

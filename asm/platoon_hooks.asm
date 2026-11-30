; Platoon (Ocean 1988, 128K): every masked figure draw becomes 4-bit hardware sprites; scenery,
; HUD and text stay on the ULA.
;
; The game restores the scenery cells of a back buffer (threaded rows at 0xE5CE-0xFCEB: screen
; address, 32 bytes, return address), draws its figures into it with masks, waits for the
; interrupt and copies the buffer to the screen with interrupts off (games/platoon.md).
;
; Draws: the game's OWN routine runs four times: on the game's buffer at the caller's speed (the
; original draw and time, so the screen stays the original's), then at 28 MHz with MMU slot 7
; (0xE000-0xFFFF, where the buffer is) mapped to each of three colour planes P0-P2 (buffer area
; 0xFF). A pixel's three plane bits are its state: 7 transparent, 0 black, 1, 2, 4, 5, 6 the
; section's figure colours (each has a 0 in P0 or P1, so two planes show a touched pixel).
; Each figure kind has one colour (owner, 2026-11-29; nexclash/platoon.py KINDS): a plane whose
; bit is set in the draw's colour gets the routine as it is ((old & mask) | image), a plane whose
; bit is clear gets it with the image OR switched off (old & mask: the image never falls on a set
; mask bit in Platoon's graphics). So image pixels take the draw's colour, mask holes go black and
; later draws cover earlier ones per pixel, as in the original. The 28 MHz runs go to the pace debt.
; An interrupt during a run arrives through the plane's vector at 0xFDFD: isr_w maps the game
; page back and runs the game's handler on the game stack, then maps the plane again. The inputs
; are kept apart (V_SAVE) and copied back before each run: an interrupt while SP is inside the
; saved inputs (between runs) pushes over them.
;
; Copy: the hook builds the sprites from the planes (one 16x16 tile per touched screen square,
; each pixel's state through one table to a palette index), waits for the bottom
; border, copies the threaded rows to the screen at 28 MHz, shows the new sprites, and waits
; until the original copy would have ended (pace window). Interrupts stay off throughout, as in
; the original copy. Sprites go off when no copy has come for IDLE_MAX frames (menus, panels).
;
; Sites (original bytes checked by nexclash/platoon.py; overlays 1 and 2 are patched in the banks
; they are stored in, so the game's own exchange brings the hooks in with the code):
;   0x82F9 F5 F5 3A  jungle figures              -> JP h_82f9
;   0x7BF9 DD 7E 00  jungle shots                -> JP h_7bf9
;   0x812A F3 ED 73  jungle copy                 -> JP h_c0
;   0x8BA6 F5 21 23  overlay 1 figures           -> JP h_8ba6
;   0x8A7C F3 ED 73  overlay 1 copy              -> JP h_c1
;   0x84ED CD F2 84  overlay 2 figures           -> JP h_84ed
;   0x8659 CD 5E 86  overlay 2 mirrored figures  -> JP h_8659
;   0x7A6A CD 6F 7A  overlay 2 small figures     -> JP h_7a6a
;   0x88E4 ED 73 3D  overlay 2 copy              -> JP h_c2
;   0x856C 21 47 58  jungle squad panel          -> JP h_panel
;   0x851F 06 09 0E  overlay 1 opaque column     -> JP h_851f
;   0x6876 F4 82 68  interrupt handler           -> JP isr_h

        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_PACE_LEAN
HLIB_V_PACE  EQU 0xFE40         ; 26 bytes, game bank 0 (IM 2 table bytes 0xFE0A-0xFEFE: never read, the bus byte is 0xFF)
HLIB_PACE_NL EQU 311            ; 128K timing, 50 Hz
        INCLUDE "lib/hlib_speed.asm"

P0PG    EQU 32                  ; colour planes P0-P2 (Next 8K pages)
P1PG    EQU 33
P2PG    EQU 35
TPG     EQU 40                  ; state tables, one page per overlay: three plane nibbles -> four 4-bit pixels (nexclash/platoon.py)
HPG     EQU 34                  ; hook work page, MMU slot 0 inside the copy hook only
GPG7    EQU 1                   ; the game's page at slot 7 (bank 0 upper half)
GPG6    EQU 0                   ; the game's page at slot 6 (bank 0 lower half)
IDLE_MAX EQU 8                  ; frames without a copy before the sprites go off
MAXT    EQU 64                  ; tiles a picture (one pattern half)
K_RUN2  EQU 15                  ; runs 2-4 debt: run 1 lines x 15 / 2 (28 MHz is about 6.5x the original)
A_HOOK  EQU 18                  ; a draw hook's fixed extra time, 1/16 lines (calibrated on the JNext pace run)
A_ISRW  EQU 8                   ; isr_w's extra time, 1/16 lines
LATE    EQU 330                 ; window lines after which the picture is shown at once (no border wait)
GAP     EQU 6                   ; interrupts between two draws with no copy between: a new draw cycle

; ---- game bank 0, 0xFE60-0xFE7F (slot 7 = game page; 0xFE00-0xFE09 is the start's key wait) ----
V_GSP   EQU 0xFE60              ; game SP at a draw hook's entry (the saved inputs)
V_CUR   EQU 0xFE62              ; plane page at slot 7 during a run, else 0
V_HALF  EQU 0xFE63              ; pattern half being shown
V_NSPR  EQU 0xFE64              ; sprites shown
V_IDLE  EQU 0xFE65              ; frames since the last copy
V_SPD   EQU 0xFE66              ; draw hook speed latch
V_L0    EQU 0xFE67              ; line before run 1 (2 bytes)
V_COL   EQU 0xFE69              ; draw hook: the draw's colour state (1-6)
V_RUN   EQU 0xFE6A              ; draw hook: planes this pass runs (bits)
V_MODE  EQU 0xFE6B              ; draw hook: overlay 1's 0x8C1F (00 or OR C) while switched
V_FRM   EQU 0xFE6C              ; interrupts taken (isr_h), wrapping
V_DRAWF EQU 0xFE6D              ; V_FRM at the last draw or copy
V_PEND  EQU 0xFE6E              ; a draw since the last copy
V_FCNT  EQU 0xFEA0              ; newcyc: pushes per plane (2 bytes, game page)
V_FST   EQU 0xFEA2              ; newcyc: buffer area start (2 bytes)
V_BUF   EQU 0xFE70              ; copy: buffer start
V_END   EQU 0xFE72              ; copy: the original's exit (LD SP,nn / EI ...)
V_CSP   EQU 0xFE74              ; copy: game SP
V_ROWS  EQU 0xFE76              ; copy: rows in the buffer
V_SPC   EQU 0xFE78              ; copy speed latch
V_LAST  EQU 0xFE79              ; section of the last copy (planes emptied when it changes)
V_IH    EQU 0xFE7A              ; isr_w: HL
V_MAGIC EQU 0xFE7E              ; 0xA55A once the state above is zeroed
V_SAVE  EQU 0xFE88              ; draw hook: the inputs (12 bytes: AF', IX, HL, DE, BC, AF), game page
V_OAF   EQU 0xFE94              ; draw hook: run 1's AF, BC, DE, HL, IX, AF' (the hook's results)
V_OBC   EQU 0xFE96
V_ODE   EQU 0xFE98
V_OHL   EQU 0xFE9A
V_OIX   EQU 0xFE9C
V_OAF2  EQU 0xFE9E
; ---- planes P0-P2, same address in all ----
V_ZSP   EQU 0xFE80              ; isr_w: SP inside the plane
V_ZHL   EQU 0xFE82              ; draw hook: HL across the map
; ---- colour data (alt ROM page, written by nexclash/platoon.py): states 1-6 ----
T0      EQU 0x3E00              ; jungle graphic id -> state (direct draws)
T1      EQU 0x3E40              ; overlay 1 id -> state
T2      EQU 0x3E80              ; overlay 2 id -> state
C_SQUAD EQU 0x3EC0              ; jungle pose drawn for the squad (0x724D)
C_PATROL EQU 0x3EC1             ; jungle pose drawn for the opponent (0x82D3), 0x5F9C = 0
C_VILL  EQU 0x3EC2              ; the same, 0x5F9C = 1 (villager)
C_SHOT  EQU 0x3EC3              ; jungle rounds (0x7BF9)
C_ROUND EQU 0x3EC4              ; overlay 2 small figure 0x8D97
C_GREN  EQU 0x3EC5              ; overlay 2 small figures 0x8D89, 0x8D7C, 0x8D6D
C_NONE  EQU 0x3EC6              ; an id or pointer not on the owner's sheet (never seen)
; ---- page HPG at slot 0 (copy hook) ----
ROWADDR EQU 0x1000              ; 192 x 2: buffer address of each screen pixel row (0 = none)
ATTROW  EQU 0x1180              ; 24 x 2: buffer address of each cell row's attributes
DIRTY   EQU 0x1200              ; 12 x 16 tiles: 1 = touched
SPRL    EQU 0x1300              ; MAXT x 5 sprite attribute bytes
PATBUF  EQU 0x1500              ; 128 bytes: one pattern
V_NEWH  EQU 0x1600              ; half being built
V_TILE  EQU 0x1601              ; tile index (row * 16 + column)
V_NT    EQU 0x1602              ; tiles built
V_ROW   EQU 0x1603              ; pixel row inside the tile
V_SPS   EQU 0x1604              ; SP while the scan pops the planes
V_WBUF  EQU 0x1606              ; buffer start the row tables were walked for
V_WROWS EQU 0x1608              ; rows counted by that walk
V_SL    EQU 0x160E              ; next sprite list entry
V_TPG   EQU 0x1610              ; the section's state table page
V_RP    EQU 0x1612              ; onetile: ROWADDR entry of the row being built
V_COFF  EQU 0x1614              ; onetile: P0 offset of the tile's byte 1
HSTK    EQU 0x1FF0              ; copy hook stack

        ORG 0x2000

; ---- trampolines: the displaced instructions, then the original ----
t_82f9: push af
        push af
        ld a,(0x5F99)
        jp 0x82FE
t_8ba6: push af
        ld hl,0x8323
        jp 0x8BAA

; ---- one draw hook: the routine at tramp at the caller's speed, then on the colour planes ----
        MACRO POPIN
        ex af,af'
        pop af
        ex af,af'
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM
; One plane run (plane k of the draw, page pg) when bit k of V_RUN is set: the inputs copied back
; from V_SAVE with SP below them, then the routine with slot 7 on the plane.
        MACRO RUNPLANE tramp, k, pg, back
        ld a,(V_RUN)
        bit k,a
        jr z,back
        ld sp,(V_GSP)
        ld hl,V_SAVE
        ld de,(V_GSP)
        ld bc,12
        ldir
        ld a,pg
        ld (V_CUR),a
        POPIN
        nextreg 0x57,pg
        ld (V_ZHL),hl
        ld hl,back
        push hl
        ld hl,(V_ZHL)
        jp tramp
back:   nextreg 0x57,GPG7
        ENDM
; One draw hook: run 1 at the caller's speed on the game's buffer (the original's draw and time,
; with the entry registers), then the colour runs at 28 MHz (their time goes to the debt): pass 1
; the planes whose bit is set in the draw's colour (colr: A = state), pass 2 the others with the
; routine's image OR switched off (patch / unpat).
        MACRO DRAWHOOK tramp, colr, patch, unpat, b0, b1, b2, pass
        push af
        push bc
        push hl
        call hlib_line          ; keeps DE
        ld (V_L0),hl
        pop hl
        pop bc
        pop af
        push af
        push bc
        push de
        push hl
        push ix
        ex af,af'
        push af
        ex af,af'
        ld (V_GSP),sp
        call tramp              ; run 1 pushes below the saved inputs
        HLIB_SPEED_IN V_SPD     ; 28 MHz, every register kept (SP = V_GSP)
        ld (V_OHL),hl           ; run 1's results, returned at the end
        push af
        pop hl
        ld (V_OAF),hl
        ld (V_OBC),bc
        ld (V_ODE),de
        ld (V_OIX),ix
        ex af,af'
        push af
        pop hl
        ld (V_OAF2),hl
        ex af,af'
        call run1_done          ; debt for the colour runs from run 1's lines
        call newcyc
        ld hl,(V_GSP)
        ld de,V_SAVE
        ld bc,12
        ldir
        call colr
        ld (V_COL),a
        ld (V_RUN),a
pass:   RUNPLANE tramp, 0, P0PG, b0
        RUNPLANE tramp, 1, P1PG, b1
        RUNPLANE tramp, 2, P2PG, b2
        ld sp,(V_GSP)
        ld a,(V_COL)
        ld hl,V_RUN
        cp (hl)
        jr nz,1F
        call patch
        ld a,(V_COL)
        xor 7
        ld (V_RUN),a
        jp pass
1:      call unpat
        xor a
        ld (V_CUR),a
        ld hl,(V_GSP)
        ld de,12
        add hl,de
        ld sp,hl                ; the entry SP: the caller's return address on top
        ld ix,(V_OIX)
        ld hl,(V_OAF2)
        push hl
        pop af
        ex af,af'
        ld bc,(V_OBC)
        ld de,(V_ODE)
        ld hl,(V_OAF)
        push hl
        pop af
        ld hl,(V_OHL)
        HLIB_SPEED_OUT V_SPD
        ENDM

h_82f9: DRAWHOOK t_82f9, col_82f9, pat0, unp0, h_82f9_0, h_82f9_1, h_82f9_2, h_82f9_p
        ret
h_8ba6: DRAWHOOK t_8ba6, col_8ba6, pat1, unp1, h_8ba6_0, h_8ba6_1, h_8ba6_2, h_8ba6_p
        ret
h_84ed: DRAWHOOK 0x84F2, col_ov2, pat2, unp2, h_84ed_0, h_84ed_1, h_84ed_2, h_84ed_p
        ei
        ret
h_8659: DRAWHOOK 0x865E, col_ov2, pat2, unp2, h_8659_0, h_8659_1, h_8659_2, h_8659_p
        ei
        ret
h_7a6a: DRAWHOOK 0x7A6F, col_7a6a, pat2, unp2, h_7a6a_0, h_7a6a_1, h_7a6a_2, h_7a6a_p
        ei
        ret
; jungle shots: the cell test that ends a shot stays the original's; the draw loop is the hook's
h_7bf9: ld a,(ix+0)
        cp 0xCB
        jr c,.d
        cp 0xDC
        jr nc,.d
        ld ix,0x5F90
        jp 0x7CC7
.d:     DRAWHOOK 0x7C0B, col_shot, pat0, unp0, h_7bf9_0, h_7bf9_1, h_7bf9_2, h_7bf9_p
        ret

; ---- each draw's colour state (A), from its inputs in V_SAVE (AF', IX, HL, DE, BC, AF) ----
; Jungle 0x82F9: A = graphic id. A pose list (return 0x82F4) takes its caller's kind: the squad
; soldier (0x724D) or the opponent (0x82D3: villager when 0x5F9C is set, else patrol or sniper);
; the legs they share follow. Direct draws (tripwire, TNT, blasts, sniper hatch) by id.
col_82f9:
        ld hl,(V_GSP)
        ld de,12
        add hl,de               ; the entry SP
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,e
        cp 0xF4
        jr nz,.tab
        ld a,d
        cp 0x82
        jr nz,.tab
        ld de,5
        add hl,de               ; entry SP + 6: the pose list's caller
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,0x724D
        or a
        sbc hl,de
        ld a,(C_SQUAD)
        ret z
        ld hl,0x82D3
        or a
        sbc hl,de
        jr nz,.tab
        ld a,(0x5F9C)
        or a
        ld a,(C_PATROL)
        ret z
        ld a,(C_VILL)
        ret
.tab:   ld a,(V_SAVE + 11)
        ld hl,T0
        cp 0x3F
        jr c,col_t
        ld a,(C_NONE)
        ret
col_t:  add a,l
        ld l,a
        ld a,(hl)
        ret
col_8ba6:
        ld a,(V_SAVE + 11)
        ld hl,T1
        cp 0x26
        jr c,col_t
        ld a,(C_NONE)
        ret
col_ov2:
        ld a,(V_SAVE + 11)
        ld hl,T2
        cp 0x39
        jr c,col_t
        ld a,(C_NONE)
        ret
col_shot:
        ld a,(C_SHOT)
        ret
; overlay 2 small figures: HL = the graphic's mask
col_7a6a:
        ld de,(V_SAVE + 4)
        ld hl,0x8D97
        or a
        sbc hl,de
        ld a,(C_ROUND)
        ret z
        ld a,(C_GREN)
        ld hl,0x8D89
        or a
        sbc hl,de
        ret z
        ld hl,0x8D7C
        or a
        sbc hl,de
        ret z
        ld hl,0x8D6D
        or a
        sbc hl,de
        ret z
        ld a,(C_NONE)
        ret

; ---- the image OR off (pass 2) and back on: (address, original, switched) ----
pat0:   ld hl,PT0
        jr patch
unp0:   ld hl,PT0
        jr unpatch
pat2:   ld hl,PT2
        jr patch
unp2:   ld hl,PT2
unpatch:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld a,(hl)
        inc hl
        inc hl
        ld (de),a
        jr unpatch
patch:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        jr patch
; overlay 1: 0x8C1F is 00 (masked) or OR C (the bunker: old | image). Masked: OR (HL) off. OR C:
; old, OR (HL), XOR (HL) = old AND NOT image.
pat1:   ld a,(0x8C1F)
        ld (V_MODE),a
        cp 0xB1
        jr z,.or
        xor a
        ld (0x8C1D),a
        ret
.or:    xor a
        ld (0x8C1B),a
        ld a,0xAE
        ld (0x8C1E),a
        ld a,0x23
        ld (0x8C1F),a
        ret
unp1:   ld a,(V_MODE)
        cp 0xB1
        jr z,.or
        ld a,0xB6
        ld (0x8C1D),a
        ret
.or:    ld a,0xA6
        ld (0x8C1B),a
        ld a,0x23
        ld (0x8C1E),a
        ld a,0xB1
        ld (0x8C1F),a
        ret
PT0:    DW 0x83F9
        DB 0xB6, 0x00           ; jungle figure: OR (HL)
        DW 0x8512
        DB 0xB1, 0x79           ; jungle mirrored figure: OR C -> LD A,C
        DW 0x7C2E
        DB 0xB6, 0x00           ; jungle round, both bytes
        DW 0x7C35
        DB 0xB6, 0x00
        DW 0
PT2:    DW 0x860F
        DB 0xB0, 0x00           ; overlay 2 figure: OR B / C / D / E (alternate set)
        DW 0x8616
        DB 0xB1, 0x00
        DW 0x861D
        DB 0xB2, 0x00
        DW 0x8624
        DB 0xB3, 0x00
        DW 0x8788
        DB 0xB6, 0x00           ; overlay 2 mirrored figure: OR (HL)
        DW 0x8794
        DB 0xB6, 0x00
        DW 0x87A0
        DB 0xB6, 0x00
        DW 0x87AC
        DB 0xB6, 0x00
        DW 0x7B14
        DB 0xB0, 0x00           ; overlay 2 small figure: OR B / C
        DW 0x7B1B
        DB 0xB1, 0x00
        DW 0

; newcyc: a draw GAP or more interrupts after the previous one, with no copy between, starts a new draw
; cycle: the game left the earlier draws unshown (a hit or a message pause) and rebuilds its buffer, so
; the planes go back to transparent. Game page mapped, 28 MHz, SP below the saved inputs. All registers
; but IY lost.
newcyc: ld hl,V_PEND
        ld a,(hl)
        ld (hl),1
        or a
        ld a,(V_FRM)
        ld hl,V_DRAWF
        ld b,(hl)
        ld (hl),a
        ret z                   ; no draw since the last copy: the planes are empty
        sub b
        cp GAP
        ret c
nc_go:  ld a,(0x704B)           ; the buffer area starts where the section's graphics end
        add a,a
        ld e,a
        ld d,0
        ld hl,GEND
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = buffer area start
        ld (V_FST),de
        ld hl,0xFD00
        or a
        sbc hl,de
        srl h
        rr l
        dec hl                  ; pushes: the lowest word is written without PUSH (an interrupt there pushes below SP)
        ld (V_FCNT),hl
        ld a,P0PG
        call .fill
        ld a,P1PG
        call .fill
        ld a,P2PG
        call .fill
        xor a
        ld (V_CUR),a
        ret
.fill:  ld ix,0                 ; A = plane page. IX = SP (the return address, game page)
        add ix,sp
        ld (V_CUR),a
        ld bc,(V_FCNT)
        ld de,(V_FST)
        ld hl,0xFFFF
        nextreg 0x57,a          ; plane mapped: no stack use but the fill (an interrupt goes through isr_w)
        ld sp,0xFD00
.f8:    ld a,b
        or a
        jr nz,.d8
        ld a,c
        cp 8
        jr c,.f1
.d8:    push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        ld a,c
        sub 8
        ld c,a
        jr nc,.f8
        dec b
        jr .f8
.f1:    or a
        jr z,.f0
.f2:    push hl
        dec c
        jr nz,.f2
.f0:    ex de,hl
        ld (hl),e
        inc hl
        ld (hl),e               ; the lowest word: E = 0xFF
        ld sp,ix
        nextreg 0x57,GPG7
        ret
GEND:   DW 0xE624, 0xE634, 0xE5CE       ; buffer area start (graphics end) of overlays 0, 1, 2

; run1_done: game page mapped, 28 MHz. Debt += run 1 lines x K_RUN2 / 2 + A_HOOK. AF, BC, DE, HL lost.
run1_done:
        call hlib_line
        ld de,(V_L0)
        or a
        sbc hl,de
        jr nc,.p
        ld de,HLIB_PACE_NL
        add hl,de
.p:     ld a,h
        or a
        jr z,.s
        ld hl,255               ; a run past an interrupt: cap
.s:     ld a,l
        ld h,0
        ld e,a
        ld d,0
        ld b,K_RUN2 - 1
.m:     add hl,de
        djnz .m
        srl h
        rr l
        ld de,A_HOOK
        add hl,de
        jp hlib_debt_add

; ---- interrupt during a run (vector of planes Z and F): the game's handler on the game page ----
isr_w:  ld (V_ZSP),sp           ; in the plane
        nextreg 0x57,GPG7
        ld (V_IH),hl
        ld hl,(V_GSP)
        ld sp,hl                ; under the saved inputs
        ld hl,.back
        push hl
        ld hl,(0xFDFE)          ; the game's current handler
        push hl
        ld hl,(V_IH)
        ret                     ; into the handler; its RETI comes to .back with interrupts on
.back:  di
        push af                 ; game page: decide, restore AF, then map the plane
        ld a,(V_CUR)
        cp P0PG
        jr z,.p0
        cp P1PG
        jr z,.p1
        pop af
        nextreg 0x57,P2PG
        jr .t
.p0:    pop af
        nextreg 0x57,P0PG
        jr .t
.p1:    pop af
        nextreg 0x57,P1PG
.t:     ld sp,(V_ZSP)
        ei
        ret

; ---- bunker: a nine-row opaque column (0x8523 LDI loop) drawn after the figures covers them ----
; The original loop, then the same nine bytes leave the figure planes (transparent, 0xFF in all three).
h_851f: ld b,9
        ld c,0xFF
        push de
.l:     ldi
        ld a,0x23
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        djnz .l
        ex (sp),hl              ; HL = first destination; the loop's HL saved
        push af
        push bc
        push de
        ld (V_GSP),sp           ; an interrupt while a plane is mapped runs the handler under this
        ld c,0xFF
        ld a,P0PG
        call .pl
        ld a,P1PG
        call .pl
        ld a,P2PG
        call .pl
        pop de
        pop bc
        pop af
        pop hl
        jp 0x852E
.pl:    ld (V_CUR),a
        push hl
        ld de,36
        ld b,9
        nextreg 0x57,a          ; no stack use until the game page is back
.c:     ld (hl),c
        add hl,de
        djnz .c
        nextreg 0x57,GPG7
        pop hl
        xor a
        ld (V_CUR),a
        ret

; ---- the squad panel covers the playfield: sprites off until the next copy ----
h_panel:
        nextreg 0x15,0x00
        ld hl,0x5847
        jp 0x856F

; ---- interrupt handler hook: count frames since the last copy, sprites off when idle ----
isr_h:  push af
        push hl
        ld hl,V_FRM
        inc (hl)
        ld hl,V_IDLE
        ld a,(hl)
        cp IDLE_MAX
        jr nc,.off
        inc (hl)
        jr .on
.off:   nextreg 0x15,0x00
.on:    pop hl
        pop af
        call p,0x6882
        jp 0x6879

; ---- copy hooks (interrupts off) ----
h_c0:   di
        ld (0x8184),sp
        ld hl,0xE624
        ld de,0x8183
        jr copyhook
h_c1:   di
        ld (0x8AD4),sp
        ld de,0x8AD3
        jr copyhook
h_c2:   ld (0x893D),sp
        ld hl,0xE5CE
        ld de,0x893C
copyhook:
        push af
        push bc
        push ix
        push iy
        push hl                 ; the game fills its IM 2 table (0xFE00-0xFF00) at start, over the hook
        push de                 ; state: zero it once, marked by V_MAGIC
        ld hl,(V_MAGIC)
        ld de,0xA55A
        or a
        sbc hl,de
        jr z,.ready
        ld hl,HLIB_V_PACE
        ld de,HLIB_V_PACE + 1
        ld bc,V_MAGIC - HLIB_V_PACE - 1
        ld (hl),0
        ldir
        ld hl,0xA55A
        ld (V_MAGIC),hl
        ld a,0xFF               ; a new game (the game refilled the table): the planes may hold another
        ld (V_LAST),a           ; section's graphics, so the next copy is a section start
.ready: pop de
        pop hl
        xor a
        ld (V_PEND),a           ; a new draw cycle starts after the copy
        ld a,(V_FRM)
        ld (V_DRAWF),a
        ld (V_BUF),hl
        ld (V_END),de
        ld (V_CSP),sp
        call hlib_pace_open
        HLIB_SPEED_IN_ABC V_SPC
        nextreg 0x50,HPG
        ld sp,HSTK
        nextreg 0x54,P0PG       ; planes at 0x8000, 0xA000, 0xC000 (buffer address - 0x6000 / 0x4000 / 0x2000)
        nextreg 0x55,P1PG
        nextreg 0x56,P2PG
        call newsec             ; a section change: the planes hold the last section's figures
cp_m:   call walk
        call hlib_pace_tick
        call tiles
        call stale
        call hlib_pace_tick
cp_t:   call bottom
cp_b:   call publish            ; sprites first: the copy then stays ahead of the beam
        call ulacopy
cp_p:   call hlib_pace_tick
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,GPG6
        nextreg 0x50,0xFF
        ld sp,(V_CSP)
        xor a
        ld (V_IDLE),a
        ld hl,(V_ROWS)          ; the original: 92,170 T for 162 rows in JNext = rows x 40 (1/16 lines)
        add hl,hl
        add hl,hl
        add hl,hl               ; x8
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl               ; x32
        add hl,de               ; x40
        ld a,(V_SPC)
        call hlib_pace_wait
        ld a,(V_SPC)
        nextreg 0x07,a
        pop iy
        pop ix
        pop bc
        pop af
        ld hl,(V_END)
        jp (hl)

; walk: the threaded rows from V_BUF -> ROWADDR, ATTROW, V_ROWS (kept while the buffer is the same).
walk:   ld hl,(V_BUF)
        ld de,(V_WBUF)
        or a
        sbc hl,de
        jr nz,.new
        ld hl,(V_WROWS)
        ld (V_ROWS),hl
        ret
.new:   ld hl,ROWADDR
        ld de,ROWADDR + 1
        ld bc,192 * 2 + 24 * 2 - 1
        ld (hl),0
        ldir
        ld ix,(V_BUF)
        ld bc,0
.row:   inc bc
        ld l,(ix+0)
        ld h,(ix+1)             ; screen address
        ld a,h
        cp 0x58
        jr nc,.att
        ld a,l                  ; y = (H & 7) | ((L >> 2) & 0x38) | ((H << 3) & 0xC0)
        rrca
        rrca
        and 0x38
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        rlca
        rlca
        rlca
        and 0xC0
        or e
        ld l,a
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        jr .put
.att:   ld a,l                  ; cell row = (address - 0x5800) / 32
        and 0xE0
        ld e,a
        ld a,h
        and 3
        or e
        rlca
        rlca
        rlca
        and 0x1F
        ld l,a
        ld h,0
        add hl,hl
        ld de,ATTROW
        add hl,de
.put:   push ix
        pop de
        inc de
        inc de                  ; the 32 data bytes
        ld (hl),e
        inc hl
        ld (hl),d
        ld l,(ix+34)
        ld h,(ix+35)
        ld de,36
        add ix,de
        ld de,(V_END)
        or a
        sbc hl,de
        jr nz,.row
        ld (V_ROWS),bc
        ld (V_WROWS),bc
        ld hl,(V_BUF)
        ld (V_WBUF),hl
        ret

; tiles: mark touched 16x16 squares, build their patterns into the hidden half, reset the planes.
; Planes: P0 at buffer address - 0x6000 (high byte 0x85-0x9C), P1 and P2 the same with bit 5 / bit 6
; of the high byte set. A pixel is touched when any plane bit is 0. Interrupts are off: the row test
; pops the planes with SP.
tiles:  ld a,(0x704B)            ; the section's state table
        add a,TPG
        ld (V_TPG),a
        ld hl,DIRTY
        ld de,DIRTY + 1
        ld bc,191
        ld (hl),0
        ldir
        ld (V_SPS),sp
        ld ix,ROWADDR
        ld b,0                  ; y
.y:     ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        or l
        jp z,.ny
        ld de,0x10000 - 0x6000
        add hl,de               ; P0 row
        ld sp,hl
        ld a,0xFF
        DUP 16
        pop de
        and d
        and e
        EDUP
        set 5,h                 ; P1 row (every touched pixel has a 0 in P0 or P1)
        ld sp,hl
        DUP 16
        pop de
        and d
        and e
        EDUP
        res 5,h
        inc a
        jp z,.ny
.det:   ld a,b
        and 0xF0
        ld e,a
        ld d,DIRTY >> 8         ; DIRTY + row * 16
        ld c,16
.x:     ld a,(hl)               ; P0, two bytes
        inc hl
        and (hl)
        set 5,h                 ; P1
        and (hl)
        dec hl
        and (hl)
        inc hl
        res 5,h
        inc a
        jr z,.nm
        ld a,1
        ld (de),a
.nm:    inc hl
        inc e
        dec c
        jr nz,.x
.ny:    inc ix
        inc ix
        inc b
        ld a,b
        cp 192
        jp nz,.y
cp_s:   ld sp,(V_SPS)
        ; build the marked tiles
        ld hl,SPRL
        ld (V_SL),hl
        ld iy,0                 ; IYL = tiles built
        ld a,(V_HALF)
        xor 1
        ld (V_NEWH),a
        ld hl,DIRTY
.t:     ld a,(hl)
        or a
        jr z,.nt
        ld a,iyl
        cp MAXT
        jr nc,.nt
        push hl
        ld a,l
        ld (V_TILE),a
        call onetile
        pop hl
        inc iyl
.nt:    inc l
        ld a,l
        cp 192
        jr nz,.t
        ld a,iyl
        ld (V_NT),a
        ret

; onetile: pattern of tile V_TILE, uploaded; sprite entry at IX (+5); planes reset. The pattern is
; written backwards with PUSH (interrupts are off), from row 15 to row 0, right to left. Four pixels
; look up the state table at slot 3 by their three plane nibbles: 0x6000 + P2 * 256 + P1 * 16 + P0,
; two bytes at that address and + 0x1000 (left pair first).
onetile:
        ld (V_SPS),sp
        ld sp,PATBUF + 128
        ld a,(V_TPG)
        nextreg 0x53,a
        ld a,15
        ld (V_ROW),a
        ld a,(V_TILE)           ; ROWADDR entry of the tile's row 15, then one entry back a row
        and 0xF0
        add a,15
        ld l,a
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        ld (V_RP),hl
        ld a,(V_TILE)           ; P0 offset of byte 1: column * 2 + 1 - 0x6000
        and 15
        add a,a
        inc a
        ld l,a
        ld h,0
        ld de,0x10000 - 0x6000
        add hl,de
        ld (V_COFF),hl
.r:     ld hl,(V_RP)
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        dec hl
        ld (V_RP),hl
        ld a,d
        or e
        jr nz,.have
        ld h,a                  ; no row: eight transparent bytes
        ld l,a
        push hl
        push hl
        push hl
        push hl
        jp .next
.have:  ld hl,(V_COFF)
        add hl,de               ; P0 of byte 1
        ld e,(hl)
        ld (hl),0xFF
        set 5,h
        ld d,(hl)               ; P1 of byte 1
        ld (hl),0xFF
        res 5,h
        set 6,h
        ld c,(hl)               ; P2 of byte 1
        ld (hl),0xFF
        dec hl
        ld b,(hl)               ; P2 of byte 0
        ld (hl),0xFF
        res 6,h
        set 5,h
        ld a,(hl)               ; P1 of byte 0
        ld (hl),0xFF
        ld ixh,a
        res 5,h
        ld a,(hl)               ; P0 of byte 0
        ld (hl),0xFF
        ld ixl,a
        ld a,e                  ; byte 1 untouched: four transparent bytes
        and d
        and c
        inc a
        jr nz,.b1
        ld h,a
        ld l,a
        push hl
        push hl
        jp .b0
.b1:    ; byte 1: E = P0, D = P1, C = P2. Low nibbles (pixels 12-15), then high (8-11)
        ld a,c
        and 0x0F
        or 0x60
        ld h,a
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 0x0F
        or l
        ld l,a
        ld a,(hl)
        set 4,h
        ld h,(hl)
        ld l,a
        push hl
        ld a,c
        swapnib
        and 0x0F
        or 0x60
        ld h,a
        ld a,d
        and 0xF0
        ld l,a
        ld a,e
        swapnib
        and 0x0F
        or l
        ld l,a
        ld a,(hl)
        set 4,h
        ld h,(hl)
        ld l,a
        push hl
.b0:    ld a,ixl                ; byte 0: IXL = P0, IXH = P1, B = P2; untouched: four transparent bytes
        and ixh
        and b
        inc a
        jr nz,.b0f
        ld h,a
        ld l,a
        push hl
        push hl
        jp .next
.b0f:
        ld a,b
        and 0x0F
        or 0x60
        ld h,a
        ld a,ixh
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,ixl
        and 0x0F
        or l
        ld l,a
        ld a,(hl)
        set 4,h
        ld h,(hl)
        ld l,a
        push hl
        ld a,b
        swapnib
        and 0x0F
        or 0x60
        ld h,a
        ld a,ixh
        and 0xF0
        ld l,a
        ld a,ixl
        swapnib
        and 0x0F
        or l
        ld l,a
        ld a,(hl)
        set 4,h
        ld h,(hl)
        ld l,a
        push hl
.next:  ld a,(V_ROW)
        sub 1
        ld (V_ROW),a
        jp nc,.r
        ld sp,(V_SPS)
        nextreg 0x53,11         ; game page back at slot 3
        ; pattern number p = half * 64 + tile slot
        ld a,(V_NEWH)
        rrca
        rrca
        add a,iyl
        ld e,a                  ; p
        srl a                   ; 256-byte slot, carry = second 128 bytes
        jr nc,.lo
        or 0x80
.lo:    ld bc,0x303B
        out (c),a
        ld hl,PATBUF
        ld c,0x5B
        DUP 128
        outi
        EDUP
        ld ix,(V_SL)
        ld a,(V_TILE)           ; X = 32 + column * 16, Y = 32 + row * 16
        and 15
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        ld (ix+0),a
        ld a,0
        adc a,a
        ld (ix+2),a
        ld a,(V_TILE)
        and 0xF0
        add a,32
        ld (ix+1),a
        ld a,e
        srl a
        or 0xC0                 ; visible, 5-byte form, N5-N0
        ld (ix+3),a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit pattern, N6 in bit 6
        ld (ix+4),a
        ld de,5
        add ix,de
        ld (V_SL),ix
        ret

; stale: a copy whose buffer starts after the section's graphics end (the bunker's 0xEC88 rows 40-143)
; leaves rows out; the game restores figures drawn there before the next copy that shows them, so their
; plane bytes go back to transparent now (every 36-byte record from GEND to the buffer start: the 32
; data bytes cleared in all three planes when P0 or P1 holds a pixel). Interrupts are off: pops scan.
stale:  ld a,(0x704B)
        add a,a
        ld e,a
        ld d,0
        ld hl,GEND
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = graphics end
        ld hl,(V_BUF)
        or a
        sbc hl,de
        ret z
        ret c
        ld b,h
        ld c,l
        push de
        call div36              ; DE lost
        pop de
        ld a,c
        ld (V_ROW),a            ; records
        ld hl,0x10000 - 0x6000 + 2
        add hl,de               ; P0 of the first record's data
        ld (V_SPS),sp
.r:     ld sp,hl
        ld a,0xFF
        DUP 16
        pop de
        and d
        and e
        EDUP
        set 5,h
        ld sp,hl
        DUP 16
        pop de
        and d
        and e
        EDUP
        res 5,h
        inc a
        jr z,.n
        ld sp,(V_SPS)
        push hl
        ld d,h                  ; P0
        ld e,l
        inc de
        ld (hl),0xFF
        ld bc,31
        ldir
        pop hl
        push hl
        set 5,h                 ; P1
        ld d,h
        ld e,l
        inc de
        ld (hl),0xFF
        ld bc,31
        ldir
        pop hl
        push hl
        set 6,h                 ; P2
        ld d,h
        ld e,l
        inc de
        ld (hl),0xFF
        ld bc,31
        ldir
        pop hl
.n:     ld de,36
        add hl,de
        ld a,(V_ROW)
        dec a
        ld (V_ROW),a
        jp nz,.r
        ld sp,(V_SPS)
        ret

; newsec: on the first copy of a section, the planes back to transparent (its pictures start from the
; ULA) and the section's graphics at 0xE000 up to its buffer area (GEND) copied into them: the draw
; routines read them through slot 7 (overlay 1's water ambush, overlay 2's figures, the jungle's
; opponents and sniper). They do not change within a section (games/platoon.md).
newsec: ld a,(0x704B)
        ld hl,V_LAST
        cp (hl)
        ret z
        ld (hl),a
        add a,a
        ld e,a
        ld d,0
        ld hl,GEND
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,0xE000
        or a
        sbc hl,de
        ld (V_FST),hl           ; graphics length (GEND - 0xE000); game page scratch
        ld a,0x80
        call .one
        ld a,0xA0
        call .one
        ld a,0xC0
.one:   ld d,a                  ; plane at A * 256: the graphics, then the buffer area to 0xFCFF
        ld e,0
        push de
        ld hl,0xE000
        ld bc,(V_FST)
        ldir                    ; DE = the buffer area start in the plane
        ld h,d
        ld l,e
        inc de
        ld (hl),0xFF
        pop bc
        ld a,b
        add a,0x1C
        ld b,a
        ld c,0xFF               ; BC = the plane's 0xFCFF
        push hl
        ld h,b
        ld l,c
        pop bc
        or a
        sbc hl,bc               ; bytes after the first
        ld b,h
        ld c,l
        ld h,d
        ld l,e
        dec hl
        ldir
        ret

; bottom: in the paper, wait for the bottom border while the window is young (under LATE lines);
; in the border or the top blank, or late, show at once (ulacopy runs ahead of the beam). Interrupts off.
bottom: call hlib_pace_tick       ; readings under a frame apart (the window spans a wrap)
        call hlib_line
        ld a,h
        or a
        ret nz                  ; 256-310
        ld a,l
        cp 192
        ret nc
        ld hl,(HLIB_V_PACE + 2)
        ld de,LATE
        or a
        sbc hl,de
        ret nc
        jr bottom

; ulacopy: the threaded rows to the screen, as the original copy writes them, from the row the beam is
; on (wrapping to the top), so the copy stays ahead of the beam when it is shown late.
ulacopy:
        call hlib_line
        ld a,h
        or a
        jr nz,.top
        ld a,l
        cp 192
        jr nc,.top
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jr z,.top
        dec de
        dec de                  ; that row's record
        ex de,hl
        ld de,(V_BUF)
        push hl
        or a
        sbc hl,de               ; bytes before it
        ld b,h
        ld c,l
        call div36              ; BC = records before it
        pop hl
        push bc                 ; the records after the wrap
        push hl
        ld hl,(V_ROWS)
        or a
        sbc hl,bc
        ld b,h
        ld c,l
        pop hl
        call .copy              ; from the beam's row to the end
        pop bc
        ld a,b
        or c
        ret z
        ld hl,(V_BUF)
        jr .copy
.top:   ld hl,(V_BUF)
        ld bc,(V_ROWS)
.copy:
.r:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        DUP 32
        ldi
        EDUP
        inc hl
        inc hl
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,.r
        ret

; div36: BC = BC / 36 (a whole number of 36-byte records). AF, DE lost.
div36:  push hl
        ld h,b
        ld l,c
        ld bc,0
        ld de,36
.d:     or a
        sbc hl,de
        jr c,.e
        inc bc
        jr .d
.e:     pop hl
        ret

; publish: the new sprites, the old ones hidden, the pattern half flipped, sprites on.
publish:
        xor a
        ld bc,0x303B
        out (c),a
        ld a,(V_NT)
        or a
        jr z,.hide
        ld e,a
        ld hl,SPRL
        ld bc,0x0557
.s:     ld b,5
        otir
        dec e
        jr nz,.s
.hide:  ld a,(V_NSPR)
        ld e,a
        ld a,(V_NT)
        ld d,a
        sub e
        jr nc,.done
        neg
        ld e,a                  ; old sprites to hide
        ld c,0x57
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,.h
.done:  ld a,(V_NT)
        ld (V_NSPR),a
        ld a,(V_NEWH)
        ld (V_HALF),a
        nextreg 0x15,0x01
        ret

        INCLUDE "lib/hlib_pace.asm"

rom_end:
        ASSERT rom_end <= 0x3CE0
REGS    EQU 0x3CE0              ; the stub's 20-byte register block (no code)

; ---- colour data at 0x3E00-0x3EC6 (T0 ... C_NONE above), written by nexclash/platoon.py ----

; ---- setup (stub page, called once before the game starts) ----
        ORG 0xD000
setup:  nextreg 0x4B,0x00       ; sprite transparency: index 0
        nextreg 0x43,0x20       ; edit sprite palette 0
        ld hl,pal
        nextreg 0x40,0x00
        ld b,16
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0x00
        xor a                   ; hide all 128 sprites
        ld bc,0x303B
        out (c),a
        ld c,0x57
        ld e,128
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,.h
        nextreg 0x19,0          ; sprite clip window: the whole ULA area
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x00       ; sprites off until the first copy, sprites over Layer 2 over ULA
        ret
; 9-bit palette (RRRGGGBB, then B0): 0 unused, 1 black, 2-8 normal blue..white, 9-15 bright
pal:    DB 0xE3,0x01, 0x00,0x00
        DB 0x02,0x01, 0xA0,0x00, 0xA2,0x01, 0x14,0x00, 0x16,0x01, 0xB4,0x00, 0xB6,0x01
        DB 0x03,0x01, 0xE0,0x00, 0xE7,0x01, 0x1C,0x00, 0x1F,0x01, 0xFC,0x00, 0xFF,0x01
setup_end:

        SAVEBIN "pl_rom.bin",0x2000,rom_end-0x2000
        SAVEBIN "pl_setup.bin",0xD000,setup_end-0xD000

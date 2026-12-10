; Platoon (Ocean 1988, 128K) 1.1: every masked figure draw becomes 4-bit hardware sprites whose
; pixels take their own colours from the owner's painted sheets; scenery, HUD and text stay on the ULA.
;
; The game restores the scenery cells of a back buffer (threaded rows at 0xE5CE-0xFCEB: screen
; address, 32 bytes, return address), draws its figures into it with masks, waits for the
; interrupt and copies the buffer to the screen with interrupts off (games/platoon.md).
;
; Draws: the game's OWN routine runs six times: on the game's buffer at the caller's speed (the
; original draw and time, so the screen stays the original's), then at 28 MHz with MMU slot 7
; (0xE000-0xFFFF, where the buffer is) mapped to each of five colour planes P0-P4 (buffer area
; 0xFF). A pixel's five plane bits are its state: 31 transparent, 0-14 the section's colours with
; sprite palette offset 2 x section, 16-30 less 19, 23 and 27 those with offset 2 x section + 1.
; For plane k the routine reads its graphics from copies whose image bytes hold bit k of each
; opaque pixel's state (nexclash/platoon.py colour_data): the jungle's graphics relocated to slot 0
; (the routine's base operands at 0x833F / 0x8453 point there during the runs), overlay 1 and 2's
; at slots 6 (and 5), and the shots, overlay 2's small figures and its graphic 0x12 (read three
; bytes a row with two stored) through pointers moved into slot 0. Masks are the game's, so the
; silhouette, the holes, the cell clipping and the draw order are the original's; every opaque
; pixel takes the colour the sheet gives its graphics bit. The bunker's OR draw runs masked on
; copies whose mask is NOT image. The 28 MHz runs go to the pace debt.
; An interrupt during a run arrives through the plane's vector at 0xFDFD: isr_w maps the game's
; pages back and runs the game's handler on a stack of its own, then maps the plane again. The
; mappings change with interrupts off (an interrupt through the game's own vector there would run
; the handler on a remapped slot).
;
; Copy: the hook builds the sprites from the planes (one 16x16 tile per touched screen square, each
; four pixels' plane nibbles through two tables to their colour nibbles, the fifth plane choosing
; the palette half: a tile with both halves becomes two sprites), waits for the bottom border,
; copies the threaded rows to the screen at 28 MHz, shows the new sprites, and waits until the
; original copy would have ended (pace window). Interrupts stay off throughout, as in the original
; copy. Sprites go off when no copy has come for IDLE_MAX frames (menus, panels).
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
        INCLUDE "lib/hlib_iff.asm"      ; macros only

P0PG    EQU 32                  ; planes: colour P0-P4 (pages 32-36), opacity PO (37: 0 where a figure is)
NPL     EQU 6
HPG     EQU 38                  ; hook work page, MMU slot 0 inside the copy hook only
RELPG   EQU 46                  ; jungle graphics relocated to slot 0: RELPG + variant x 6 + plane (squad, patrol, villager)
OV1PG   EQU 64                  ; overlay 1 at slot 6: OV1PG + variant x 6 + plane (masked, the bunker's OR draw)
OV25PG  EQU 76                  ; overlay 2 at slot 5: + plane
OV26PG  EQU 82                  ; overlay 2 at slot 6: + plane
IMGPG   EQU 88                  ; slot-7 graphics a plane: page IMGPG + plane / 2, + 0x1000 x (plane & 1); overlay 1 at +0, 2 at +0x800
GPG7    EQU 1                   ; the game's page at slot 7 (bank 0 upper half)
GPG6    EQU 0                   ; the game's page at slot 6 (bank 0 lower half)
GPG5    EQU 5                   ; the game's page at slot 5 (bank 2 upper half)
IDLE_MAX EQU 8                  ; frames without a copy before the sprites go off
MAXP    EQU 64                  ; patterns a picture (one pattern half)
K_RUN2  EQU 30                  ; plane runs' debt: run 1 lines x 30 / 2 (1/16 lines; six runs at 28 MHz)
A_HOOK  EQU 30                  ; a draw hook's fixed extra time, 1/16 lines
LATE    EQU 330                 ; window lines after which the picture is shown at once (no border wait)
GAP     EQU 6                   ; interrupts between two draws with no copy between: a new draw cycle
RELSHOT EQU 0x1900              ; slot 0 (RELPG pages): the jungle shots (0x879E-0x881D)
RELSML  EQU 0x1A00              ; overlay 2's small figures (0x8D65-0x8D9A)
FAKE12  EQU 0x1A80              ; overlay 2 graphic 0x12: a descriptor for its copies (image 0x1A90, mask 0x1AC0)

; ---- game bank 0, IM 2 table bytes 0xFE40-0xFEA5 (slot 7 = game page; only 0xFEFF / 0xFF00 are read, the
; bus byte is 0xFF; 0xFE00-0xFE09 is the start's key wait). The alt ROM the hooks run from is read-only. ----
V_GSP   EQU 0xFE60              ; game SP at a draw hook's entry (the saved inputs above it)
V_SL7   EQU 0xFE62              ; page at slot 7 (isr_w maps it back)
V_HALF  EQU 0xFE63              ; pattern half being shown
V_NSPR  EQU 0xFE64              ; sprites shown
V_IDLE  EQU 0xFE65              ; frames since the last copy
V_SPD   EQU 0xFE66              ; draw hook speed latch
V_L0    EQU 0xFE67              ; line before run 1 (2 bytes)
V_PL    EQU 0xFE69              ; plane of the run (0-4)
V_MAP   EQU 0xFE6A              ; 1: slots 0 / 5 / 6 follow V_PG0 / 5 / 6 + V_PL (inside a plane run)
V_IFF   EQU 0xFE6B              ; interrupts were on after run 1
V_FRM   EQU 0xFE6C              ; interrupts taken (isr_h), wrapping
V_DRAWF EQU 0xFE6D              ; V_FRM at the last draw or copy
V_PEND  EQU 0xFE6E              ; a draw since the last copy
V_PG0   EQU 0xFE6F              ; the draw's slot 0 page for plane 0 (0: the game's)
V_BUF   EQU 0xFE70              ; copy: buffer start
V_END   EQU 0xFE72              ; copy: the original's exit (LD SP,nn / EI ...)
V_CSP   EQU 0xFE74              ; copy: game SP
V_ROWS  EQU 0xFE76              ; copy: rows in the buffer
V_SPC   EQU 0xFE78              ; copy speed latch
V_LAST  EQU 0xFE79              ; section of the last copy (planes emptied when it changes)
V_IH    EQU 0xFE7A              ; isr_w: HL
V_PG5   EQU 0xFE7C              ; the draw's slot 5 / 6 page for plane 0 (0: the game's)
V_PG6   EQU 0xFE7D
V_MAGIC EQU 0xFE7E              ; 0xA55A once the state above is zeroed
V_UNP   EQU 0xFE84              ; the draw's undo routine (2 bytes)
V_K1    EQU 0xFE86              ; a pointer the draw moved (2 bytes), put back by its undo
V_SAVE  EQU 0xFE88              ; draw hook: the inputs (12 bytes: AF', IX, HL, DE, BC, AF), game page
V_OAF   EQU 0xFE94              ; draw hook: run 1's AF, BC, DE, HL, IX, AF' (the hook's results)
V_OBC   EQU 0xFE96
V_ODE   EQU 0xFE98
V_OHL   EQU 0xFE9A
V_OIX   EQU 0xFE9C
V_OAF2  EQU 0xFE9E
V_FCNT  EQU 0xFEA0              ; newcyc: pushes per plane (2 bytes, game page)
V_FST   EQU 0xFEA2              ; newcyc: buffer area start (2 bytes)
V_K2    EQU 0xFEA4              ; (2 bytes)
V_H1    EQU 0xFEA6              ; the section uses palette half 1 (0: plane 4 is skipped); newsec sets it
HALF1   EQU 0x1F00              ; page IMGPG: the three sections' half-1 flags (nexclash/platoon.py)
V_TRAMP EQU 0xFE5C              ; the draw's routine (2 bytes); V_SAVE, V_TRAMP and V_IFF are carried into every plane
PSTK    EQU 0xFFF0              ; a plane run's stack in the plane page (the routine's own: any address)
V_COLR  EQU 0xFE30              ; the draw's page routine (2 bytes); 0xFE0A-0xFE3F: IM 2 table bytes never read
V_RET   EQU 0xFE32              ; runk / planes5: the way back (2 bytes)
V_RSP   EQU 0xFE34              ; runk: SP at its entry (2 bytes)
V_ISP   EQU 0xFE5A              ; isr_w: SP for the game's handler, ISTK under the hook's SP (2 bytes)
ISTK    EQU 16
; ---- planes P0-P4, same address in all ----
V_ZSP   EQU 0xFE80              ; isr_w: SP inside the plane
V_ZHL   EQU 0xFE82              ; RUNPLANE: HL across the jump
; ---- page HPG at slot 0 (copy hook) ----
T01     EQU 0x0000              ; 2 x 256: four pixels' P0 / P1 nibbles (P1 high) -> their bits 0-1, left pair first
T23     EQU 0x0200              ; 2 x 256: P2 / P3 nibbles (P3 high) -> bits 2-3
SPRD    EQU 0x0400              ; 4 x 256: a P4 byte -> four pattern bytes, nibble F where its bit is 1
P4ROW   EQU 0x0800              ; 32: the tile's P4 bytes, row x 2 + byte
ROWADDR EQU 0x1000              ; 192 x 2: buffer address of each screen pixel row (0 = none)
ATTROW  EQU 0x1180              ; 24 x 2: buffer address of each cell row's attributes
DIRTY   EQU 0x1200              ; 12 x 16 tiles: 1 = touched
SPRL    EQU 0x1300              ; MAXP x 5 sprite attribute bytes
PATBUF  EQU 0x1500              ; 128 bytes: the tile's pattern
PATA    EQU 0x1580              ; 128 bytes: palette half 0 of a tile with both
PATB    EQU 0x1600              ; 128 bytes: palette half 1
V_NEWH  EQU 0x1700              ; half being built
V_TILE  EQU 0x1701              ; tile index (row * 16 + column)
V_NT    EQU 0x1702              ; patterns built
V_ROW   EQU 0x1703              ; pixel row inside the tile
V_SPS   EQU 0x1704              ; SP while the scan pops the planes
V_WBUF  EQU 0x1706              ; buffer start the row tables were walked for
V_WROWS EQU 0x1708              ; rows counted by that walk
V_SL    EQU 0x170A              ; next sprite list entry
V_RP    EQU 0x170C              ; onetile: ROWADDR entry of the row being built
V_COFF  EQU 0x170E              ; onetile: P0 offset of the tile's byte 0 (column x 2 - 0xA000)
V_ACC0  EQU 0x1710              ; onetile: AND of the P4 bytes (a 0: palette half 0 used)
V_ACC1  EQU 0x1711              ; onetile: OR of P4 AND an opaque P0-P3 (a 1: half 1 used)
V_PHL   EQU 0x1712              ; onetile: plane pointer across the tables
V_LOST  EQU 0x1714              ; patterns left out of a picture (MAXP), counted
V_OVL   EQU 0x1718              ; the section (0x704B, read before the planes cover slot 3)
V_GLEN  EQU 0x171A              ; newsec: graphics length (GEND - 0xE000, 2 bytes)
V_H1C   EQU 0x171C              ; copy hook: V_H1
V_BST   EQU 0x171E              ; newsec: the buffer area start (2 bytes)
V_IMG   EQU 0x171D              ; the section whose slot-7 graphics the planes hold (0xFF: none; the build sets 0xFF)
V_NP    EQU 0x1715              ; patterns built for the picture
V_POFF  EQU 0x1716              ; upload: palette offset (bits 7-4)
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

; ---- one draw hook: the routine at tramp at the caller's speed, then on the five colour planes ----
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
; One draw hook: run 1 at the caller's speed on the game's buffer (the original's draw and time,
; with the entry registers), then the five plane runs at 28 MHz (their time goes to the debt) on
; the pages and pointers colr sets up (V_UNP undoes them). Interrupts are off between the runs:
; a slot is remapped only then (runk opens them for the routine).
        MACRO DRAWHOOK tramp, colr, pass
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
        ld hl,tramp
        ld (V_TRAMP),hl
        ld hl,colr
        ld (V_COLR),hl
        call drawrest
pass:   call planes5
        ENDM

h_82f9: DRAWHOOK t_82f9, col_82f9, h_82f9_p
        ret
h_8ba6: DRAWHOOK t_8ba6, col_8ba6, h_8ba6_p
        ret
h_84ed: DRAWHOOK 0x84F2, col_ov2, h_84ed_p
        ei
        ret
h_8659: DRAWHOOK 0x865E, col_ov2, h_8659_p
        ei
        ret
h_7a6a: DRAWHOOK 0x7A6F, col_7a6a, h_7a6a_p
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
.d:     DRAWHOOK 0x7C0B, col_shot, h_7bf9_p
        ret

; drawrest: after run 1 (game page, 28 MHz, SP = V_GSP - 2): the handler stack, the interrupt state,
; the debt, a new draw cycle, the inputs kept, the draw's pages (colr), its block in every plane page.
; Interrupts as run 1 left them: every slot switch below is either at slot 7 (an interrupt then comes
; through the plane's vector, isr_w) or a window of a few NEXTREGs with interrupts off (under the
; 256 T at 28 MHz the /INT pulse lasts: no interrupt is lost).
drawrest:
        ld hl,-ISTK
        add hl,sp
        ld (V_ISP),hl
        ld a,i                  ; P/V = IFF2
        jp pe,2F                ; on: no second read (card patch.iff-safe-read)
        ld a,i                  ; off, or an interrupt was accepted at the end of the first read
2:      ld a,0
        jp po,1F
        inc a
1:      ld (V_IFF),a
        call run1_done          ; debt for the plane runs from run 1's lines
        call newcyc
        ld hl,(V_GSP)
        ld de,V_SAVE
        ld bc,12
        ldir
        ld hl,toplanes
        push hl
        ld hl,(V_COLR)
        jp (hl)
; toplanes: the draw's inputs, routine and interrupt state (V_SAVE, V_TRAMP, V_IFF) into every plane
; page, carried in registers while the plane is at slot 7. The caller's IY and BC' DE' HL' kept.
toplanes:
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ld a,P0PG
.p:     ld hl,(V_SAVE)
        ld de,(V_SAVE + 2)
        ld bc,(V_SAVE + 4)
        ld ix,(V_SAVE + 6)
        ld iy,(V_SAVE + 8)
        exx
        ld hl,(V_SAVE + 10)
        ld de,(V_TRAMP)
        ld bc,(V_IFF)
        exx
        ld (V_SL7),a
        nextreg 0x57,a          ; the plane (no stack use until the game page is back)
        ld (V_SAVE),hl
        ld (V_SAVE + 2),de
        ld (V_SAVE + 4),bc
        ld (V_SAVE + 6),ix
        ld (V_SAVE + 8),iy
        exx
        ld (V_SAVE + 10),hl
        ld (V_TRAMP),de
        ld (V_IFF),bc
        exx
        nextreg 0x57,GPG7
        ex af,af'
        ld a,GPG7
        ld (V_SL7),a
        ex af,af'
        inc a
        cp P0PG + NPL
        jr nz,.p
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        ret
; planes5: the six plane runs, the patches undone, the caller's registers back
planes5:
        xor a
.k:     cp 4
        jr nz,.r
        ld hl,V_H1              ; one palette half: P4 stays 0xFF
        bit 0,(hl)
        jr z,.n
.r:     push af
        call runk
        pop af
.n:     inc a
        cp NPL
        jr nz,.k
        call unprep
        pop hl                  ; planes5's return address: the hook's exit
        ld (V_RET),hl
        ld hl,(V_GSP)
        ld de,12
        add hl,de
        ld sp,hl                ; the entry SP: the caller's return address on top
        ld hl,(V_RET)
        push hl                 ; returned to below (the caller's return stays above)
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
        ret
; runk: plane run A (0-5). Slots 0 / 5 / 6 and 7 switched together with interrupts off (a few
; NEXTREGs), then interrupts back as they were; the plane page's copy of the draw's inputs on its own
; stack (PSTK) with the routine and the way back above them; the inputs popped, RET into the routine.
; rk_back: the game's pages back the same way.
runk:   ld (V_PL),a
        pop hl
        ld (V_RET),hl
        ld (V_RSP),sp
        ld c,a
        ld a,(V_PG0)
        or a
        ld b,0xFF
        jr z,1F
        add a,c
        ld b,a                  ; slot 0
1:      ld a,(V_PG5)
        or a
        ld d,GPG5
        jr z,2F
        add a,c
        ld d,a                  ; slot 5
2:      ld a,(V_PG6)
        or a
        ld e,GPG6
        jr z,3F
        add a,c
        ld e,a                  ; slot 6
3:      ld a,c
        add a,P0PG
        ld c,a                  ; slot 7: the plane
        ld (V_SL7),a
        ld a,1
        ld (V_MAP),a
        di
        ld a,b
        nextreg 0x50,a
        ld a,d
        nextreg 0x55,a
        ld a,e
        nextreg 0x56,a
        ld a,c
        nextreg 0x57,a
        ld a,(V_IFF)            ; the plane's copy
        or a
        jr z,4F
        ei                      ; from here an interrupt comes through the plane's vector (isr_w)
4:      ld sp,PSTK - 16
        ld hl,V_SAVE
        ld de,PSTK - 16
        ld bc,12
        ldir
        ld hl,(V_TRAMP)
        ld (PSTK - 4),hl
        ld hl,rk_back
        ld (PSTK - 2),hl
        POPIN
        ret
rk_back:
        di
        nextreg 0x57,GPG7
        nextreg 0x50,0xFF
        nextreg 0x55,GPG5
        nextreg 0x56,GPG6
        xor a
        ld (V_MAP),a
        ld a,GPG7
        ld (V_SL7),a
        ld sp,(V_RSP)
        ld a,(V_IFF)
        or a
        jr z,1F
        ei
1:      ld hl,(V_RET)
        jp (hl)

; ---- each draw's pages and pointers, from its inputs in V_SAVE (AF', IX, HL, DE, BC, AF) ----
; Interrupts off. V_PG0 / 5 / 6 = the plane 0 page of slot 0 / 5 / 6 (0: the game's), V_UNP the undo.
; Jungle 0x82F9: A = graphic id. A pose list (return 0x82F4) takes its caller's kind: the squad
; soldier (0x724D) or the opponent (0x82D3: villager when 0x5F9C is set, else patrol or sniper);
; the legs they share follow. Direct draws (tripwire, TNT, blasts, sniper hatch) have graphics of
; their own, the same in every variant. The graphics are read from slot 0: base operands to 0.
col_82f9:
        ld hl,(V_GSP)
        ld de,12
        add hl,de               ; the entry SP
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,e
        cp 0xF4
        jr nz,.sq
        ld a,d
        cp 0x82
        jr nz,.sq
        ld de,5
        add hl,de               ; entry SP + 6: the pose list's caller
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,0x82D3
        or a
        sbc hl,de
        jr nz,.sq
        ld a,(0x5F9C)
        or a
        ld a,RELPG + NPL
        jr z,.v
        ld a,RELPG + 2 * NPL
        jr .v
.sq:    ld a,RELPG
.v:     ld (V_PG0),a
        xor a
        ld (V_PG5),a
        ld (V_PG6),a
        ld hl,0
        ld (0x833F),hl
        ld (0x8453),hl
        ld hl,unp_82f9
        ld (V_UNP),hl
        ret
unp_82f9:
        ld hl,0xCD52
        ld (0x833F),hl
        ld (0x8453),hl
        ret
; jungle shots: DE = the graphic, moved into slot 0
col_shot:
        ld hl,(V_SAVE + 6)
        ld de,RELSHOT - 0x879E
        add hl,de
        ld (V_SAVE + 6),hl
        ld hl,unp_none
        ld (V_UNP),hl
        jp col_s0
; overlay 1: the masked pages, or in the bunker's OR mode (0x8C1F = OR C) the pages whose mask is
; NOT image, run masked (0x8C1F = 00)
col_8ba6:
        xor a
        ld (V_PG5),a
        ld a,(V_SAVE + 11)      ; graphic 0x22 runs over the id table: its copy and descriptor in slot 0
        cp 0x22
        ld a,0
        jr nz,2F
        ld a,RELPG
2:      ld (V_PG0),a
        ld a,(0x8C1F)
        cp 0xB1
        ld a,OV1PG
        ld hl,unp_none
        jr nz,1F
        xor a
        ld (0x8C1F),a
        ld a,OV1PG + NPL
        ld hl,unp_8ba6
1:      ld (V_PG6),a
        ld (V_UNP),hl
        ret
unp_8ba6:
        ld a,0xB1
        ld (0x8C1F),a
unp_none:
        ret
; overlay 2: slots 5 and 6; graphic 0x12 through its descriptor moved into slot 0
col_ov2:
        xor a
        ld (V_PG0),a
        ld a,OV25PG
        ld (V_PG5),a
        ld a,OV26PG
        ld (V_PG6),a
        ld hl,unp_none
        ld (V_UNP),hl
        ld a,(V_SAVE + 11)
        cp 0x12
        ret nz
        ld a,RELPG
        ld (V_PG0),a
        ld hl,(0x5E24)
        ld (V_K1),hl
        ld hl,FAKE12
        ld (0x5E24),hl
        ld hl,unp_12
        ld (V_UNP),hl
        ret
unp_12: ld hl,(V_K1)
        ld (0x5E24),hl
        ret
; overlay 2 small figures: the graphic pointers the caller wrote into 0x7AA3 / 0x7AA7, moved into slot 0
col_7a6a:
        ld de,RELSML - 0x8D65
        ld hl,(0x7AA3)
        ld (V_K1),hl
        add hl,de
        ld (0x7AA3),hl
        ld hl,(0x7AA7)
        ld (V_K2),hl
        add hl,de
        ld (0x7AA7),hl
        ld hl,unp_7a6a
        ld (V_UNP),hl
col_s0: ld a,RELPG
        ld (V_PG0),a
        xor a
        ld (V_PG5),a
        ld (V_PG6),a
        ret
unp_7a6a:
        ld hl,(V_K1)
        ld (0x7AA3),hl
        ld hl,(V_K2)
        ld (0x7AA7),hl
        ret
unprep: ld hl,(V_UNP)
        jp (hl)

; mapk: slots 0 / 5 / 6 for plane V_PL of the draw when V_MAP is set. AF, C lost.
mapk:   ld a,(V_MAP)
        or a
        ret z
        ld a,(V_PL)
        ld c,a
        ld a,(V_PG0)
        or a
        jr z,1F
        add a,c
        nextreg 0x50,a
1:      ld a,(V_PG5)
        or a
        jr z,2F
        add a,c
        nextreg 0x55,a
2:      ld a,(V_PG6)
        or a
        ret z
        add a,c
        nextreg 0x56,a
        ret
; unmap: slots 0 / 5 / 6 back to the game's
unmap:  nextreg 0x50,0xFF
        nextreg 0x55,GPG5
        nextreg 0x56,GPG6
        ret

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
.p:     push af
        call .fill
        pop af
        inc a
        cp P0PG + NPL
        jr nz,.p
        ret
.fill:  ld ix,0                 ; A = plane page. IX = SP (the return address, game page)
        add ix,sp
        ld bc,(V_FCNT)
        ld de,(V_FST)
        ld hl,0xFFFF
        ld (V_SL7),a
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
        ld a,GPG7
        ld (V_SL7),a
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

; ---- interrupt during a run (the planes' vector): the game's handler on the game's pages ----
isr_w:  ld (V_ZSP),sp           ; in the plane
        nextreg 0x57,GPG7
        ld (V_IH),hl
        nextreg 0x50,0xFF
        nextreg 0x55,GPG5
        nextreg 0x56,GPG6
        ld sp,(V_ISP)           ; under the saved inputs and the hook's frames
        ld hl,.back
        push hl
        ld hl,(0xFDFE)          ; the game's current handler
        push hl
        ld hl,(V_IH)
        ret                     ; into the handler; its RETI comes to .back with interrupts on
.back:  di
        push af
        push bc
        call mapk               ; the run's slots 0 / 5 / 6 (V_MAP clear: none)
        pop bc
        ld a,(V_SL7)
        cp P0PG
        jr z,.p0
        cp P0PG + 1
        jr z,.p1
        cp P0PG + 2
        jr z,.p2
        cp P0PG + 3
        jr z,.p3
        cp P0PG + 4
        jr z,.p4
        pop af
        nextreg 0x57,P0PG + 5
        jr .t
.p4:    pop af
        nextreg 0x57,P0PG + 4
        jr .t
.p0:    pop af
        nextreg 0x57,P0PG
        jr .t
.p1:    pop af
        nextreg 0x57,P0PG + 1
        jr .t
.p2:    pop af
        nextreg 0x57,P0PG + 2
        jr .t
.p3:    pop af
        nextreg 0x57,P0PG + 3
.t:     ld sp,(V_ZSP)
        ei
        ret

; ---- bunker: a nine-row opaque column (0x8523 LDI loop) drawn after the figures covers them ----
; The original loop, then the same nine bytes leave the figure planes (transparent, 0xFF in all six).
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
        push hl
        ld hl,-ISTK
        add hl,sp
        ld (V_ISP),hl
        pop hl
        ld c,0xFF
        ld a,P0PG
.n:     call .pl
        inc a
        cp P0PG + 6
        jr nz,.n
        pop de
        pop bc
        pop af
        pop hl
        jp 0x852E
.pl:    ld (V_SL7),a            ; A kept
        push hl
        ld de,36
        ld b,9
        nextreg 0x57,a          ; no stack use until the game page is back (an interrupt goes through isr_w)
.c:     ld (hl),c
        add hl,de
        djnz .c
        nextreg 0x57,GPG7
        pop hl
        push af
        ld a,GPG7
        ld (V_SL7),a
        pop af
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
        ld a,(0x704B)
        ld (V_OVL),a
        call walk
        nextreg 0x52,P0PG       ; planes at 0x4000-0xDFFF (buffer address - 0xA000 + plane x 0x2000)
        nextreg 0x53,P0PG + 1
        nextreg 0x54,P0PG + 2
        nextreg 0x55,P0PG + 3
        nextreg 0x56,P0PG + 4
        call newsec             ; a section change: the planes hold the last section's figures
cp_m:   call hlib_pace_tick
        call tiles
        call hlib_pace_tick
cp_t:   call bottom
        nextreg 0x52,10         ; the screen back for the copy
cp_b:   call publish            ; sprites first: the copy then stays ahead of the beam
        call ulacopy
cp_p:   call hlib_pace_tick
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,GPG5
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
; Planes P0-P4 at buffer address - 0xA000 + plane x 0x2000 (P0 high byte 0x45-0x5C, P4 = P0 | 0x80),
; the opacity plane PO at slot 7 for the scan, the build and stale (its address is the buffer's).
; A pixel is touched when PO has a 0. Interrupts are off: the row test pops the plane with SP.
tiles:  ld a,(V_HALF)
        xor 1
        ld (V_NEWH),a
        ld a,(V_H1)
        ld (V_H1C),a
        nextreg 0x57,P0PG + 5   ; PO
cp_o:   ld hl,DIRTY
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
        ld sp,hl
        ld a,0xFF
        DUP 16
        pop de
        and d
        and e
        EDUP
        inc a
        jp z,.ny
.det:   ld a,b
        and 0xF0
        ld e,a
        ld d,DIRTY >> 8         ; DIRTY + row * 16
        ld c,16
.x:     ld a,(hl)
        inc hl
        and (hl)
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
        xor a
        ld (V_NP),a
        ld hl,DIRTY
.t:     ld a,(hl)
        or a
        jr z,.nt
        push hl
        ld a,l
        ld (V_TILE),a
        call onetile
        pop hl
.nt:    inc l
        ld a,l
        cp 192
        jr nz,.t
        ld a,(V_NP)
        ld (V_NT),a
        call stale
        nextreg 0x57,GPG7
        ret

; onetile: pattern of tile V_TILE into PATBUF, then one sprite (one palette half) or two (both);
; planes reset. The pattern is written backwards with PUSH (interrupts are off), from row 15 to row 0,
; right to left. Four pixels take their colour nibbles from T01 (P0 / P1 nibbles) OR T23 (P2 / P3);
; P4 is kept a row in P4ROW for the halves.
        MACRO TWO tab0, tab1
        ld h,tab0 >> 8
        ld a,(hl)
        ld ixl,a
        inc h
        ld a,(hl)
        ld ixh,a
        ENDM
; GROUP: four pixels (one nibble of each plane byte), E = P0, D = P1, C = P2, B = P3 (hi: their high
; nibbles), pushed as two pattern bytes.
        MACRO GROUPHI
        ld a,e
        swapnib
        and 0x0F
        ld l,a
        ld a,d
        and 0xF0
        or l
        ld l,a
        TWO T01, T01 + 0x100
        ld a,c
        swapnib
        and 0x0F
        ld l,a
        ld a,b
        and 0xF0
        or l
        ld l,a
        ld h,T23 >> 8
        ld a,(hl)
        or ixl
        inc h
        ld h,(hl)
        ld l,a
        ld a,h
        or ixh
        ld h,a
        push hl
        ENDM
        MACRO GROUPLO
        ld a,e
        and 0x0F
        ld l,a
        ld a,d
        swapnib
        and 0xF0
        or l
        ld l,a
        TWO T01, T01 + 0x100
        ld a,c
        and 0x0F
        ld l,a
        ld a,b
        swapnib
        and 0xF0
        or l
        ld l,a
        ld h,T23 >> 8
        ld a,(hl)
        or ixl
        inc h
        ld h,(hl)
        ld l,a
        ld a,h
        or ixh
        ld h,a
        push hl
        ENDM
; BYTE slot: the byte at the P0 address in HL (8 pixels) -> 4 pattern bytes pushed; P4 into P4ROW + slot
; (IY = P4ROW + row x 2); every plane byte reset to 0xFF. HL kept. PO = P0 | 0xA000, P4 = P0 | 0x8000.
        MACRO BYTE slot
        set 7,h
        set 5,h
        ld a,(hl)               ; PO
        inc a
        jr nz,1F
        res 5,h                 ; untouched: every plane 0xFF, four transparent bytes
        res 7,h
        dec a
        ld (iy+slot),a
        ld b,a
        ld c,a
        push bc
        push bc
        jp 2F
1:      dec a
        cpl
        ld c,a                  ; opaque pixels
        ld (hl),0xFF
        res 5,h
        ld a,(hl)               ; P4
        ld (hl),0xFF
        ld (iy+slot),a
        ld b,a
        and c
        ld c,a                  ; opaque with P4 set: palette half 1
        ld a,(V_ACC1)
        or c
        ld (V_ACC1),a
        ld a,(V_ACC0)
        and b
        ld (V_ACC0),a
        res 7,h
        ld e,(hl)               ; P0
        ld (hl),0xFF
        set 5,h
        ld d,(hl)               ; P1
        ld (hl),0xFF
        ld a,h
        add a,0x20
        ld h,a
        ld c,(hl)               ; P2
        ld (hl),0xFF
        add a,0x20
        ld h,a
        ld b,(hl)               ; P3
        ld (hl),0xFF
        sub 0x60
        ld h,a                  ; P0 again
        ld (V_PHL),hl
        GROUPLO
        GROUPHI
        ld hl,(V_PHL)
2:
        ENDM
; BYTE0: BYTE for a section with one palette half (P4 is never drawn: no P4, no halves).
        MACRO BYTE0
        set 7,h
        set 5,h
        ld a,(hl)               ; PO
        inc a
        jr nz,1F
        res 5,h                 ; untouched: four transparent bytes
        res 7,h
        dec a
        ld b,a
        ld c,a
        push bc
        push bc
        jp 2F
1:      ld (hl),0xFF
        res 5,h
        res 7,h
        ld e,(hl)               ; P0
        ld (hl),0xFF
        set 5,h
        ld d,(hl)               ; P1
        ld (hl),0xFF
        ld a,h
        add a,0x20
        ld h,a
        ld c,(hl)               ; P2
        ld (hl),0xFF
        add a,0x20
        ld h,a
        ld b,(hl)               ; P3
        ld (hl),0xFF
        sub 0x60
        ld h,a                  ; P0 again
        ld (V_PHL),hl
        GROUPLO
        GROUPHI
        ld hl,(V_PHL)
2:
        ENDM
onetile:
        ld (V_SPS),sp
        ld sp,PATBUF + 128
        ld a,0xFF
        ld (V_ACC0),a
        xor a
        ld (V_ACC1),a
        ld iy,P4ROW + 30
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
        ld a,(V_TILE)           ; P0 offset of byte 0: column * 2 - 0xA000
        and 15
        add a,a
        ld l,a
        ld h,0
        ld de,0x10000 - 0xA000
        add hl,de
        ld (V_COFF),hl
        ld a,(V_H1C)
        or a
        jp z,.r0                ; one palette half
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
        dec a                   ; no row: eight transparent bytes
        ld (iy+0),a
        ld (iy+1),a
        ld h,a
        ld l,a
        push hl
        push hl
        push hl
        push hl
        jp .next
.have:  ld hl,(V_COFF)
        add hl,de               ; P0 of byte 0
        inc hl
        BYTE 1                  ; byte 1 (pixels 8-15) first: the pattern is pushed right to left
        dec hl
        BYTE 0
.next:  ld de,0x10000 - 2
        add iy,de
        ld a,(V_ROW)
        sub 1
        ld (V_ROW),a
        jp nc,.r
        ld sp,(V_SPS)
        ld a,(V_ACC1)
        or a
        jr z,.h1                ; no pixel in half 0
        ld a,(V_ACC0)
        inc a
        jr z,.h0                ; none in half 1 (no P4 bit is 0)
        ld de,PATA              ; both halves: PATA = the half-1 pixels (P4 0) transparent, PATB = the half-0 ones
        ld c,0xFF
        call mkhalf
        ld de,PATB
        ld c,0
        call mkhalf
        ld hl,PATA
        xor a
        call upload
        ld hl,PATB
        ld a,1
        jp upload
.h0:    ld hl,PATBUF
        xor a
        jp upload
.h1:    ld hl,PATBUF
        ld a,1
        jp upload
.r0:     ld hl,(V_RP)
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        dec hl
        ld (V_RP),hl
        ld a,d
        or e
        jr nz,.have0
        dec a                   ; no row: eight transparent bytes
        ld (iy+0),a
        ld (iy+1),a
        ld h,a
        ld l,a
        push hl
        push hl
        push hl
        push hl
        jp .next0
.have0:  ld hl,(V_COFF)
        add hl,de               ; P0 of byte 0
        inc hl
        BYTE0                   ; byte 1 (pixels 8-15) first: the pattern is pushed right to left
        dec hl
        BYTE0
.next0:  ld de,0x10000 - 2
        add iy,de
        ld a,(V_ROW)
        sub 1
        ld (V_ROW),a
        jp nc,.r0
        ld sp,(V_SPS)
        ld hl,PATBUF
        xor a
        jp upload
; mkhalf: DE = the half's pattern, C = 0xFF (half 0: the P4-0 pixels transparent) or 0 (half 1: the P4-1 ones)
mkhalf: ld ix,P4ROW
        ld hl,PATBUF
        ld a,32
.s:     push af
        ld a,(ix+0)
        inc ix
        xor c
        jr z,.cp                ; no pixel of this byte made transparent: the pattern's four bytes
        inc a
        jr z,.ff                ; all of them: four transparent bytes
        dec a
        push bc
        ld c,a
        ld b,SPRD >> 8
        DUP 4
        ld a,(bc)
        or (hl)
        ld (de),a
        inc b
        inc hl
        inc de
        EDUP
        pop bc
        jr .n
.cp:    ldi
        ldi
        ldi
        ldi
        inc bc
        inc bc
        inc bc
        inc bc
        jr .n
.ff:    dec a
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        inc hl
        inc hl
        inc hl
        inc hl
.n:     pop af
        dec a
        jr nz,.s
        ret
; upload: the 128-byte pattern at HL as the next pattern of the hidden half, A = palette half; a
; sprite entry for the tile. Left out past MAXP (counted).
upload: ld c,a
        ld a,(V_NP)
        cp MAXP
        jr c,.ok
        ld a,(V_LOST)
        inc a
        ld (V_LOST),a
        ret
.ok:    ld a,(V_OVL)
        add a,a
        add a,c
        swapnib                 ; palette offset in bits 7-4
        ld (V_POFF),a
        ld a,(V_NP)
        ld e,a
        ld a,(V_NEWH)           ; pattern number p = half * 64 + slot
        rrca
        rrca
        add a,e
        ld e,a                  ; p
        srl a                   ; 256-byte slot, carry = second 128 bytes
        jr nc,.lo
        or 0x80
.lo:    ld bc,0x303B
        out (c),a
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
        ld a,(V_POFF)
        adc a,0                 ; X8, palette offset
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
        ld hl,V_NP
        inc (hl)
        ret

; stale: a copy whose buffer starts after the section's graphics end (the bunker's 0xEC88 rows 40-143)
; leaves rows out; the game restores figures drawn there before the next copy that shows them, so their
; plane bytes go back to transparent now (every 36-byte record from GEND to the buffer start: the 32
; data bytes cleared in all six planes when PO holds a pixel). PO at slot 7; interrupts off: pops scan.
stale:  ld a,(V_OVL)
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
        ex de,hl
        inc hl
        inc hl                  ; PO of the first record's data
        ld (V_SPS),sp
.r:     ld sp,hl
        ld a,0xFF
        DUP 16
        pop de
        and d
        and e
        EDUP
        inc a
        jr z,.n
        ld sp,(V_SPS)
        push hl
        ld bc,0x10000 - 0xA000
        add hl,bc               ; P0
        ld b,5
.c:     push bc
        push hl
        ld d,h
        ld e,l
        inc de
        ld (hl),0xFF
        ld bc,31
        ldir
        pop hl
        ld a,h
        add a,0x20
        ld h,a
        pop bc
        djnz .c
        pop hl                  ; PO
        push hl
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

; BLKCLR n: the n bytes under SP (the PO scan's pointer) to 0xFF in all six planes, on the hook's stack.
        MACRO BLKCLR n
        ld hl,0x10000 - n
        add hl,sp               ; the block in PO
        ld (V_RP),sp
        ld sp,(V_SPS)           ; the hook's own stack while the planes are written
        push bc
        ld c,n
        ld b,6
1:      push hl
        push bc
        ld b,c
2:      ld (hl),0xFF
        inc hl
        djnz 2B
        pop bc
        pop hl
        ld a,h                  ; PO -> P0 (- 0xA000), then the next plane (+ 0x2000)
        cp 0xE0
        jr c,3F
        sub 0xA0
        jr 4F
3:      add a,0x20
4:      ld h,a
        djnz 1B
        pop bc
        ld sp,(V_RP)
        ENDM
; newsec: on the first copy of a section the planes go back to transparent (its pictures start from the
; ULA: the draws since the last copy are dropped, as the original drops them) and get the section's slot-7
; graphics (0xE000 up to its buffer area, GEND: the routines read them through slot 7) when another
; section's are there: overlay 1's water ambush and overlay 2's figures, their image bytes holding each
; plane's bit (page IMGPG, through slot 6); the jungle's come from slot 0 and its buffer area runs over
; overlay 1's. The buffer area is cleared where PO shows a figure byte (every other byte is already 0xFF:
; each copy resets what it shows). Planes at slots 2-6, PO at slot 7; slot 6 is P4 again before any write (an
; IMG page left there took the clear and gave the tiles a wrong plane 4); slot 7 put back.
newsec: ld a,(V_LAST)
        ld b,a
        ld a,(V_OVL)
        cp b
        ret z
        ld (V_LAST),a
        nextreg 0x56,IMGPG      ; the section's half-1 flag
        ld hl,0xC000 + HALF1
        add a,l
        ld l,a
        ld a,(hl)
        ld (V_H1),a
        nextreg 0x56,P0PG + 4   ; P4 back at slot 6 (the clear and the tiles read it there)
        ld a,(V_OVL)
        add a,a
        ld e,a
        ld d,0
        ld hl,GEND
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (V_BST),hl           ; buffer area start
        ld de,0xE000
        or a
        sbc hl,de
        ld (V_GLEN),hl          ; graphics length (GEND - 0xE000)
        ld a,(V_OVL)
        or a
        jr nz,.img
        ld a,0xFF
        ld (V_IMG),a
        jr .clr
.img:   ld hl,V_IMG
        cp (hl)
        jr z,.clr
        ld (hl),a
        ld b,0                  ; plane
.pl:    ld a,b
        add a,P0PG
        nextreg 0x57,a
        ld a,b
        srl a
        add a,IMGPG
        nextreg 0x56,a
        ld a,b
        and 1
        rlca
        rlca
        rlca
        rlca
        or 0xC0
        ld h,a
        ld l,0
        ld a,(V_OVL)
        cp 2
        jr nz,.s1
        set 3,h
.s1:    ld de,0xE000
        push bc
        ld bc,(V_GLEN)
.c16:   ld a,b                  ; 16 bytes at a time while 16 are left
        or a
        jr nz,.d16
        ld a,c
        cp 16
        jr c,.c1
.d16:   DUP 16
        ldi
        EDUP
        jp pe,.c16
        jr .cd
.c1:    or a
        jr z,.cd
        ld b,0
        ldir
.cd:    pop bc
        inc b
        ld a,b
        cp NPL
        jr nz,.pl
        nextreg 0x56,P0PG + 4
.clr:   nextreg 0x57,P0PG + 5   ; PO: 16 bytes at a time from the buffer area's start, a block with a figure
        ld (V_SPS),sp           ; byte cleared in all six planes
        ld hl,0xFD00
        ld de,(V_BST)
        or a
        sbc hl,de
        ld b,h
        ld c,l                  ; bytes (even)
        ex de,hl
        ld sp,hl
.g:     ld a,b
        or a
        jr nz,.g16
        ld a,c
        cp 16
        jr c,.g1
.g16:   ld a,0xFF
        DUP 8
        pop de
        and d
        and e
        EDUP
        inc a
        jr z,.gn
        BLKCLR 16
.gn:    ld a,c
        sub 16
        ld c,a
        jr nc,.g
        dec b
        jr .g
.g1:    or a
        jr z,.gd
.g2:    pop de
        ld a,d
        and e
        inc a
        jr z,.g3
        BLKCLR 2
.g3:    dec c
        dec c
        jr nz,.g2
.gd:    ld sp,(V_SPS)
        nextreg 0x57,GPG7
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

; ---- setup (stub page, called once before the game starts) ----
; The sprite palette follows setup_end: 96 entries (three sections x two halves x 16), 9-bit pairs,
; written by nexclash/platoon.py from the colour maps.
        ORG 0xD000
setup:  nextreg 0x4B,0x0F       ; sprite transparency: nibble 15
        nextreg 0x43,0x20       ; edit sprite palette 0
        ld hl,setup_end
        nextreg 0x40,0x00
        ld b,96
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
setup_end:

        SAVEBIN "pl_rom.bin",0x2000,rom_end-0x2000
        SAVEBIN "pl_setup.bin",0xD000,setup_end-0xD000

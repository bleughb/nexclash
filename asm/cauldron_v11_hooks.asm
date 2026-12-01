; Cauldron v1.1 (rework of Dean Woodyatt's cauldron_hooks.asm, Jon Attree 2026-11-05: the type 0 colour
; rule in `ink`, the speed pass, and round 2: an erase's hide deferred to a later draw's commit, one beam-timed
; burst, and the plot hook's pace limiter - see nexclash/cauldron_v11.py). Cauldron (Palace Software, 1985, 48K) - hardware sprites over the figures (games/cauldron.md
; "Build design"). Overlay: the game's XOR plotter (0x6357) and every other screen writer still
; write the ULA exactly as the original; every LIVE image (one XOR plot drew it, its key's next
; plot erases it) gets 2 x 2 4-bit sprites on its pixels, in front. A key is (graphic, x, y, rows,
; width). Another writer that touches a live image's rectangle drops its sprite at that moment and
; taints the key (no sprite again until a clear holds the whole key: the residue the original
; leaves stays ULA-only, Dean 2026-10-26 Q6); a clear that holds the whole key forgets it.
;
; Patch sites (original bytes checked by the engine):
;   RAM 0x6357  5E 23 56  LD E,(HL) / INC HL / LD D,(HL) (plotter entry, HL = descriptor) -> JP e_plot
;   RAM 0xB2A0  21 00 48  LD HL,0x4800 (clear rows 64-191)                      -> JP e_clr
;   RAM 0xB366  6F 26 00  LD L,A / LD H,0 (8 x 8 tile at (45972))                -> JP e_tile
;   RAM 0xDED2  21 00 50  LD HL,0x5000 (bottom third: one byte left)            -> JP e_scl
;   RAM 0xDEEA  21 FF 57  LD HL,0x57FF (bottom third: one byte right)           -> JP e_scr
;   ROM 0x0B9B  3A 91 5C  LD A,(P-FLAG) in PR-ALL (HL = the cell)               -> JP e_char
;   ROM 0x0E44  C5 CD 9B  PUSH BC / CALL CL-ADDR (CL-LINE: B lines from bottom)  -> JP e_cll
;   ROM 0x0E00  CD 9B 0E  CALL CL-ADDR (CL-SCROLL; PO-SCR calls 0x0E00 too)      -> JP e_csc
; The ROM sites are bytes of the alt ROM image (patch.altrom0); the code is in alt ROM image 1 at
; 0x386E- (free FF in the 48K ROM), + the start-up register block, below 0x3D00.
; Tables and the code that uses them (0xC700-): Next page 26 mapped at slot 6 (0xC000) only while
; they are used; no game data is read then (the descriptor is copied through the stack first; graphics are read with MMU6 = page 0).
; Interrupts are left as the game has them: the ROM IM 1 handler touches slots 0 and 2 only and
; needs IY, which no hook changes. 28 MHz inside the hooks, 3.5 MHz while the original body runs.
; Sprites: slot s (0-27) = sprites 4s..4s+3 and 4-bit patterns 4s..4s+3 (top-left, top-right,
; bottom-left, bottom-right 16 x 16 of the unshifted image at pixel x); higher number on top.

        DEVICE ZXSPECTRUMNEXT

BODY    EQU 0x635A              ; the plotter after the replaced instructions; RET 0x63DA
PG      EQU 26                  ; table page (bank 13), at slot 6 inside a hook
NSLOT   EQU 14                  ; 9 sprites / 9 patterns a slot (3 x 3 of 16 x 16: image + outline up to 34 x 34)
NTAB    EQU 128
P27     EQU 27                  ; page 27 at slot 4 (0x8000-) inside hooks: attribute shadow, canvases, code
GPG4    EQU 4                   ; the game's page at slot 4
SH      EQU 0x8000              ; 768: the attribute file the ORIGINAL holds (the ULA keeps the scenery's)
USAVE   EQU 0x8300              ; 192 pairs: (ULA, shadow) attribute at the last bottom-third save
CB      EQU 0x8490              ; 1: CL-LINE's B at the hook
UNC     EQU 0x8491              ; sprite grid columns / rows of the slot being shown
UNR     EQU 0x8492
UG      EQU 0x8493              ; upload: graphic (2), width, rows, ink, slot, pattern base, row, col,
UWW     EQU 0x8495              ;   bytes per line pair, line
URR     EQU 0x8496
UIN     EQU 0x8497
USL     EQU 0x8498
UPN     EQU 0x8499
UTR     EQU 0x849A
UTC     EQU 0x849B
UNB     EQU 0x849C
UL      EQU 0x849D
UOF     EQU 0x849E              ; colour map (games/cauldron.md "Colour map"): 1 = this image has an override,
UOS     EQU 0x849F              ;   its colour stream's bytes per canvas line, the stream (in the colour page
UOV     EQU 0x84A0              ;   mapped at slot 6 while the patterns are written)
CANI    EQU 0x8500              ; 36 x 5: ink bits, canvas line L at CANI + 5 (L + 1), pixel x at bit x + 1
CANO    EQU 0x8600              ; 36 x 5: outline bits (4-neighbours of ink, not ink)
TT      EQU 0x8700              ; 16: (ink 2 bits, outline 2 bits) -> pattern byte (2 pixels)
KEEP    EQU 0x8800              ; 256 (page27(), data): v -> the nibbles of a pattern byte v leaves at the default
XLT     EQU 0x8900              ; 256 (v1.1 speed pass): a cached pattern byte (ink nibbles 0xF) -> the ink's byte
XLTINK   EQU 0x84A2              ; 1: the ink XL holds (0: none yet)
LAT_PL  EQU 0x84A3              ; v1.1 speed latches (page 27): the plot hook, CL-LINE post, CL-SCROLL, the
LAT_CL  EQU 0x84A4              ;   attribute hooks (save, restore, box, room fill, scrolls)
LAT_CS  EQU 0x84A5
LAT_K   EQU 0x84A6
LAT_T   EQU 0xC030              ; v1.1 (page 26): dotouch
UCI     EQU 0x84A7              ; v1.1: the cached image's stored ink (its index entry)
XLTFROM EQU 0x84A8              ; v1.1: the stored ink XLT maps from
LIM_L0  EQU 0x84A9              ; v1.1 (2): the line at the pace window's start
HLIB_V_PACE EQU 0x84B0          ; round 2 (14): the hook library's pace limiter state (asm/lib/hlib_pace.asm)
HLIB_PACE_NL EQU 312            ;   48K timing
PTGT    EQU 0x84C0              ; round 2 (2): the plot's original time (1/16 lines at 3.5 MHz), from popen
CIX     EQU 36                  ; v1.1 image cache: page 36 = the index (count, 7-byte entries: graphic, width,
                                ;   rows, page, address) + data; pages 37-43 data (cauldron_v11.image_cache)
CPG     EQU 28                  ; colour pages 28-35: page 28 starts with the index (count, 7-byte entries)
BUF     EQU 51700               ; the game's bottom-third attribute buffer (0xC9DB / 0xC9E7)
ATTR_T  EQU 23695
MASK_T  EQU 23696
P_FLAG  EQU 23697
TILEAT  EQU 45972               ; the tile writer's screen address (word)

V_N     EQU 0xC000              ; entries in use
V_OVF   EQU 0xC001              ; 1: overflow (new keys not recorded, no sprites) until a full clear
V_NFREE EQU 0xC002              ; free sprite slots
FREE    EQU 0xC003              ; 28 bytes: free slot stack (top = FREE + V_NFREE - 1)
DESC    EQU 0xC020              ; 8: graphic lo, hi, x, y, rows, width, attr type, attr value
RECT    EQU 0xC028              ; 4: y0, y1 (pixel rows), c0, c1 (byte columns)
KIND    EQU 0xC02C              ; touch: 0 taint, 1 clear
WRAP    EQU 0xC02D              ; 1: the plot reaches past column 31 (whole-screen rectangle), 2: too big; no sprite
USLOT   EQU 0xC02E              ; slot to upload + show
UINK    EQU 0xC02F              ; ink nibble (1-15)
TAB     EQU 0xC100              ; NTAB x 12: key (6), state, y0, y1, c0, c1, 0
; v1.1 round 2 (the one-frame vanish): an erase no longer hides its sprite at the erase's end. The slot goes to a
; pending list and stays shown over the erased ULA figure until the commit at a later draw: the pending sprites
; that draw replaces are hidden and its own sprite shown in one burst, timed to the beam off all their rows.
V_NP    EQU 0xC040              ; pending hides
V_NC    EQU 0xC041              ; of them marked for the next commit
PEND    EQU 0xC042              ; NSLOT x 6: slot, y0, y1, c0, c1, flag (0 new, 1 seen a draw elsewhere, 2 commit)
PRECT   EQU 0xC096              ; 4: the erased entry's rectangle (copied before its entry is removed)
V_BWN   EQU 0xC09A              ; 2: beam-wait polls left
CSL     EQU 0xC09C              ; the slot the commit shows (>= NSLOT: none)
; state: 0-27 live with that sprite slot, 0xFE live with no sprite, 0xFF tainted

        ORG 0x386E
; ---- plotter entry (0x6357): HL = descriptor --------------------------------------------------
e_plot: nextreg 0x54,P27        ; v1.1: 28 MHz from the first instruction (the speed pass)
        call spin_pl
        push hl                 ; placeholder: the slot to hide at the exit (low byte)
        push af
        push bc
        push de
        push hl
        push ix
        ld e,(hl)               ; the descriptor through the stack (it may sit at 0xC000-0xDFFF)
        inc hl
        ld d,(hl)
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        nextreg 0x56,PG
        pop de
        ld (DESC+6),de
        pop de
        ld (DESC+4),de
        pop de
        ld (DESC+2),de
        pop de
        ld (DESC),de
        call popen              ; round 2: the pace window opens (page 27; the original's time from DESC)
        call p_ent              ; A = slot to hide at the exit, C = slot to show now (0xFF: none)
        ld hl,10                ; IX, HL, DE, BC, AF pushed: + 10 = the placeholder
        add hl,sp
        ld (hl),a
        ld a,c
        cp NSLOT
        jr nc,.nou
        ld a,(RECT)
        add a,32
        ld b,a                  ; Y
        push bc                 ; B = Y, C = slot
        ld a,(DESC+2)
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        push hl                 ; X
        ld hl,(DESC)            ; graphic
        ld a,(DESC+5)
        ld e,a                  ; width
        ld a,(UINK)
        ld d,a
        ld a,(DESC+4)
        ld b,a                  ; rows
        nextreg 0x56,0
        call upload             ; page 27: canvas + patterns (UNC, UNR)
        pop hl
        pop bc
        nextreg 0x56,PG
.nou:   call commit             ; round 2: the pending hides this draw replaces + its own sprite, one burst
        nextreg 0x56,0
.go:    pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld e,(hl)               ; the replaced instructions
        inc hl
        ld d,(hl)
        call spout_pl           ; v1.1: the incoming speed (Dean: 3.5 MHz) for the plotter body
        call body2              ; the plotter body, attributes painted into the shadow; RET comes back here
        ex (sp),hl              ; L = the slot to hide; the game's HL on the stack
        push af
        ld a,l
        cp NSLOT
        call c,hide_w
        call pwait              ; round 2: the pace limiter (hlib_pace_wait, page 27)
        nextreg 0x54,GPG4
        pop af
        pop hl
        ret

hide_w: call spin_pl            ; v1.1: an erase's hide at 28 MHz, then the caller's speed
        call hide_s
        jp spout_pl

; ---- the other screen writers: B = y0, C = y1, D = c0, E = c1, A = kind ------------------------
e_char: push af                 ; ROM PR-ALL 0x0B9B: HL = the cell (screen or printer buffer)
        ld a,h
        cp 0x40
        jr c,.x
        cp 0x58
        jr nc,.x
        nextreg 0x56,PG         ; v1.1: 28 MHz from here (the speed pass), the caller's speed back after
        call spin_t
        push bc
        push de
        push hl
        push ix
        call cellr
        xor a
        call dotch2
        pop ix
        pop hl
        pop de
        pop bc
        call spout_t
        nextreg 0x56,0
.x:     pop af
        ld a,(P_FLAG)
        jp 0x0B9E

e_tile: push af                 ; 0xB366: the tile writer, cell at (45972)
        push bc
        push de
        push hl
        push ix
        ld hl,(TILEAT)
        ld a,h
        cp 0x40
        jr c,.x
        cp 0x58
        jr nc,.x
        call cellr
        xor a
        call dotouch
.x:     pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld l,a
        ld h,0
        jp 0xB369

e_clr:  push af                 ; 0xB2A0: rows 64-191 cleared
        push bc
        push de
        push hl
        push ix
        ld bc,64*256+191
        ld de,31
        ld a,1
        call dotouch
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,0x4800
        jp 0xB2A3

e_scl:  push af                 ; 0xDED2: rows 128-191, bytes 0-30 <- 1-31
        push bc
        push de
        push hl
        push ix
        ld bc,128*256+191
        ld de,30
        xor a
        call dotall
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,0x5000
        jp 0xDED5

e_scr:  push af                 ; 0xDEEA: rows 128-191, bytes 1-31 <- 0-30
        push bc
        push de
        push hl
        push ix
        ld bc,128*256+191
        ld de,1*256+31
        xor a
        call dotall
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,0x57FF
        jp 0xDEED

e_cll:  push af                 ; ROM CL-LINE 0x0E44: B lines from the bottom cleared
        push bc
        push de
        push hl
        push ix
        nextreg 0x54,P27
        ld a,b
        ld (CB),a
        nextreg 0x54,GPG4
        or a
        jr z,.all
        cp 25
        jr nc,.all
        ld c,a
        ld a,24
        sub c
        add a,a
        add a,a
        add a,a
        ld b,a
        ld c,191
        ld de,31
        ld a,1
        jr .t
.all:   nextreg 0x54,P27        ; B 0 or > 24 (garbage): the ULA takes the shadow first
        call u_from_s
        nextreg 0x54,GPG4
        ld bc,191
        ld de,31
        xor a
.t:     call dotouch
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        call .run               ; CL-LINE runs; its RET comes back here
        push af
        push bc
        push de
        push hl
        nextreg 0x54,P27
        call spin_cl
        call cll_post           ; the cleared rows into the shadow
        call spout_cl
        nextreg 0x54,GPG4
        pop hl
        pop de
        pop bc
        pop af
        ret
.run:   push bc
        call 0x0E9B
        jp 0x0E48

e_csc:  push af                 ; ROM CL-SCROLL 0x0E00: the screen moves up a line (never in the RZX)
        push bc
        push de
        push hl
        push ix
        ld bc,191
        ld de,31
        xor a
        call dotouch
        nextreg 0x54,P27        ; the ULA takes the shadow (the scroll moves the original's attributes)
        call spin_cs
        call u_from_s
        call spout_cs
        nextreg 0x54,GPG4
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        call .run               ; CL-SCROLL, then CL-LINE (e_cll), returns here
        push af
        push bc
        push de
        push hl
        nextreg 0x54,P27
        call spin_cs
        call s_from_u
        call spout_cs
        nextreg 0x54,GPG4
        pop hl
        pop de
        pop bc
        pop af
        ret
.run:   call 0x0E9B
        jp 0x0E03

; ---- attribute shadow: the ULA keeps the scenery's colours (Dean 2026-10-27 Q8) ----------------
e_peek: push af                 ; 0x61D8 LD L,(HL) (runtime PEEK / ATTR): attributes from the shadow
        ld a,h
        cp 0x58
        jr c,.n
        cp 0x5B
        jr nc,.n
        nextreg 0x54,P27
        add a,0x28
        ld h,a
        ld l,(hl)
        sub 0x28
        ld h,a                  ; H as the original's (LD H,0 at 0x61D5 follows)
        nextreg 0x54,GPG4
        pop af
        jp 0x61D5
.n:     pop af
        ld l,(hl)
        jp 0x61D5

e_poa:  ld a,h                  ; ROM PO-ATTR 0x0BE4 (HL = attribute): on the ULA, then on the shadow
        cp 0x58
        jr c,poa_r
        cp 0x5B
        jr nc,poa_r
        push hl
        call poa_r              ; the ULA cell from its own old value
        pop hl
        nextreg 0x54,P27
        push hl
        ld a,h
        add a,0x28
        ld h,a
        call poa_r              ; the shadow last: A, DE, F as the original's
        pop hl
        nextreg 0x54,GPG4
        ret
poa_r:  ld de,(ATTR_T)
        jp 0x0BE8

e_tatt: ld a,h                  ; 0xB33E: a room tile's attribute, (DE) = H | 0x40, ULA and shadow
        set 6,a
        ld (de),a
        push af
        ld a,d
        cp 0x58
        jr c,.x
        cp 0x5B
        jr nc,.x
        push de
        add a,0x28
        ld d,a
        nextreg 0x54,P27
        ld a,h
        set 6,a
        ld (de),a
        nextreg 0x54,GPG4
        pop de
.x:     pop af
        jp 0xB342

e_tard: push hl                 ; 0xB361 LD A,(DE): a room cell's attribute, from the shadow
        push af
        ld a,d
        cp 0x58
        jr c,.n
        cp 0x5B
        jr nc,.n
        push de
        add a,0x28
        ld d,a
        nextreg 0x54,P27
        ld a,(de)
        nextreg 0x54,GPG4
        pop de
        jr .w
.n:     ld a,(de)
.w:     ld h,a
        pop af
        ld a,h
        pop hl
        ld (TILEAT),hl
        jp 0xB365

e_save:  nextreg 0x54,P27                ; 0xC9DB: bottom-third attributes -> BUF (the shadow's; ULA + shadow kept)
        call spin_k
        call save27
        call spout_k19          ; v1.1: no sooner than the original's 19 lines (pace limiter; JNext's mean)
        nextreg 0x54,GPG4
        jp 0xC9E6

e_rest:  nextreg 0x54,P27                ; 0xC9E7: BUF -> bottom third (shadow = BUF; ULA = its saved colours)
        call spin_k
        call rest27
        call spout_k24          ; v1.1: no sooner than the original's 24 lines (pace limiter; JNext's mean)
        nextreg 0x54,GPG4
        jp 0xC9F2

e_box:  nextreg 0x54,P27                ; 0xCE74: 6 x 5 attribute box from 52820, on the ULA and the shadow
        call spin_k
        call box27
        call spout_k7          ; v1.1: no sooner than the original's 7 lines (pace limiter)
        nextreg 0x54,GPG4
        jp 0xCE8D

e_rfil:  nextreg 0x54,P27                ; 0xB2AC: rows 4-23 filled with (23297), on the ULA and the shadow
        call spin_k
        call rfil27
        call spout_k
        nextreg 0x54,GPG4
        jp 0xB2BB

e_sal:  nextreg 0x54,P27                ; 0xDF04: bottom-third attributes one cell left, ULA and shadow
        call spin_k
        call sal27
        call spout_k53          ; v1.1: no sooner than the original's 53 lines (pace limiter; JNext's mean)
        nextreg 0x54,GPG4
        jp 0xDF16

e_sar:  nextreg 0x54,P27                ; 0xDF17: one cell right
        call spin_k
        call sar27
        call spout_k53          ; v1.1: no sooner than the original's 53 lines (pace limiter; JNext's mean)
        nextreg 0x54,GPG4
        jp 0xDF29

; HL screen address -> B = y0, C = y1, D = E = column; not the top line of a cell: whole screen
cellr:  ld a,h
        and 7
        jr nz,.all
        ld a,l
        and 31
        ld d,a
        ld e,a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        add a,7
        ld c,a
        ret
.all:   ld bc,191
        ld de,31
        ret

dotouch:
        nextreg 0x56,PG
        call spin_t             ; v1.1 (page 26): the incoming speed latched, 28 MHz
        call dotch2
dotout: call spout_t
        nextreg 0x56,0
        ret
dotall: nextreg 0x56,PG         ; the screen scrolls: dotouch, then every pending sprite hidden (the original shows no
        call spin_t             ; figure through the scroll; a pending one stayed up until the next draw, after the new
        call dotch2             ; screen was in: Jon's KS3 play test 2026-11-26)
        call pall
        jr dotout
dotch2: ld (KIND),a             ; (page 26 at slot 6, any speed)
        ld a,b
        ld (RECT),a
        ld a,c
        ld (RECT+1),a
        ld a,d
        ld (RECT+2),a
        ld a,e
        ld (RECT+3),a
        jp touch

; ---- sprites ------------------------------------------------------------------------------------
hide_s: push bc                 ; A = slot: its 9 sprites hidden (A, F changed)
        ld c,a
        add a,a
        add a,a
        add a,a
        add a,c                 ; 9 s
        ld b,9
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        pop bc
        ret

; show: C = slot, HL = X (image x + 32), B = Y (image y0 + 32); UNC x UNR sprites of the grid at
; (X - 1 + 16 col, Y - 1 + 16 row) shown, the slot's other sprites hidden. Page 27 mapped.
show:   ld a,c
        call hide_s
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,c
        ld c,a                  ; sprite / pattern 9 s
        dec hl
        dec b
        ld a,(UNR)
        ld e,a
.r:     push hl
        push bc
        ld a,(UNC)
        ld d,a
.c:     call sh1
        inc c
        push de
        ld de,16
        add hl,de
        pop de
        dec d
        jr nz,.c
        pop bc
        pop hl
        ld a,c
        add a,3
        ld c,a
        ld a,b
        add a,16
        ld b,a
        dec e
        jr nz,.r
        ret

sh1:    ld a,c                  ; sprite C at (HL, B), pattern C (4-bit)
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,h
        and 1
        nextreg 0x37,a
        ld a,c
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret

rom_end:
        ASSERT rom_end + 20 <= 0x3D00

; ---- page 26 code (runs at 0xC700- while page 26 is at slot 6: no game data read) --------------
        ORG 0xC700
; p_ent: the plot whose descriptor is at DESC. -> A = slot to hide at the exit, C = slot to show
; now (0xFF: none); a shown slot has USLOT, UINK, RECT set.
p_ent:  ld a,(DESC+3)           ; y
        cp 176
        jp nc,.bad
        ld b,a
        ld a,(DESC+4)           ; rows
        or a
        jp z,.bad
        ld c,a
        ld a,b
        inc a
        cp c
        jp c,.bad               ; y + 1 < rows: PIXEL-ADD fails part way
        ld a,(DESC+5)
        or a
        jp z,.bad
        ld a,175
        sub b
        ld (RECT),a             ; y0 = 175 - y
        add a,c
        dec a
        ld (RECT+1),a           ; y1
        ld a,(DESC+2)
        ld d,a
        rrca
        rrca
        rrca
        and 31
        ld (RECT+2),a           ; c0
        ld e,a
        ld a,(DESC+5)
        add a,e
        dec a
        ld e,a
        ld a,d
        and 7
        ld a,e
        jr z,.al
        inc a
.al:    ld (RECT+3),a           ; c1 = c0 + w - 1 (+ 1 shifted)
        cp 32
        jr c,.fit
        xor a
        ld (RECT),a             ; past column 31: the whole screen, no sprite
        ld (RECT+2),a
        ld a,191
        ld (RECT+1),a
        ld a,31
        ld (RECT+3),a
        ld a,1
        jr .nw
.fit:   ld a,(DESC+5)           ; wider than 32 px or taller than 32 rows: no sprite (2 x 2 only)
        cp 5
        ld a,2
        jr nc,.nw
        ld a,(DESC+4)
        cp 33
        ld a,2
        jr nc,.nw
        xor a
.nw:    ld (WRAP),a
        call find
        jr nz,.new
        push hl
        ld de,6
        add hl,de
        ld a,(hl)               ; state
        inc hl
        ld de,PRECT             ; round 2: its rectangle, for the pending list
        ldi
        ldi
        ldi
        ldi
        pop hl
        cp 0xFF
        jp z,.none              ; tainted: stays tainted
        push af
        call remove
        pop af
        cp NSLOT
        jp nc,.none             ; live with no sprite
        jr .defer               ; round 2: the hide waits for the commit (two NOPs: the old hide at the erase's end)
        call free_s
        ld c,0xFF
        ret                     ; A = the slot to hide at the exit
.defer: call padd
        jp .none
.new:   call pmark              ; round 2: a draw commits the pending hides it replaces
        ld a,(V_OVF)
        or a
        jp nz,.none
        ld a,(V_N)
        cp NTAB
        jr c,.ins
        ld a,1
        ld (V_OVF),a
        jr .none
.ins:   call entry              ; HL = TAB + 12 N
        inc a
        ld (V_N),a
        ex de,hl
        ld hl,DESC
        ld bc,6
        ldir
        ex de,hl                ; HL = the state byte
        ld a,(WRAP)
        or a
        jr nz,.ns
        ld a,(V_NFREE)
        or a
        jr nz,.hv
        ld a,(V_NP)             ; round 2: no free slot - every pending sprite hidden now (beam-timed), then one
        or a
        jr z,.ns
        push hl
        call pflush
        pop hl
        ld a,(V_NFREE)
.hv:    dec a
        ld (V_NFREE),a
        push hl
        ld e,a
        ld d,0
        ld hl,FREE
        add hl,de
        ld a,(hl)
        pop hl
        jr .st
.ns:    ld a,0xFE
.st:    ld (hl),a
        inc hl
        ex de,hl
        ld hl,RECT
        ld bc,4
        ldir
        xor a
        ld (de),a
        ld a,(WRAP)             ; (RECT is the whole screen for a wrapped key)
        or a
        jr nz,.none
        call entry
        ld de,-12+6
        add hl,de               ; the new entry's state (entry gives TAB + 12 N, N already + 1)
        ld a,(hl)
        cp NSLOT
        jr nc,.none
        ld (USLOT),a
        call ink
        ld a,(USLOT)
        ld c,a
        ld a,0xFF
        ret
.bad:   call taint_all
        ld a,1
        ld (V_OVF),a
.none:  ld a,0xFF
        ld c,a
        ret

entry:  ld a,(V_N)              ; -> HL = TAB + 12 V_N, A = V_N
        push af
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld de,TAB
        add hl,de
        pop af
        ret

find:   ld a,(V_N)              ; key at DESC -> Z, HL = its entry / NZ
        or a
        jr z,.no
        ld b,a
        ld hl,TAB
.lp:    push hl
        ld de,DESC
        ld c,6
.cm:    ld a,(de)
        cp (hl)
        jr nz,.ne
        inc de
        inc hl
        dec c
        jr nz,.cm
        pop hl
        ret
.ne:    pop hl
        ld de,12
        add hl,de
        djnz .lp
.no:    or 1
        ret

remove: push hl                 ; HL = entry: the last entry moves into it
        ld a,(V_N)
        dec a
        ld (V_N),a
        call entry              ; HL = the last
        pop de
        ld a,l
        cp e
        jr nz,.cp
        ld a,h
        cp d
        ret z
.cp:    ld bc,12
        ldir
        ret

free_s: push hl                 ; A = slot -> the free stack (A kept)
        push de
        ld hl,V_NFREE
        ld e,(hl)
        inc (hl)
        ld d,0
        ld hl,FREE
        add hl,de
        ld (hl),a
        pop de
        pop hl
        ret

ink:    ld a,(RECT)             ; colour of the image's first cell after the plotter's first paint
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(RECT+2)
        add a,l
        ld l,a
        ld a,h
        add a,high SH
        ld h,a
        ld c,(hl)               ; the cell's attribute now (the shadow = the original's, page 27 at slot 4)
        ld a,(DESC+6)
        cp 2
        jr z,.t2
        or a
        jr nz,.t1
        ld a,(DESC+7)           ; type 0: the image's own value, never the scenery cell's ink (v1.1: the
        jr .got                 ;   bats took the trees' / rocks' ink); 6 bytes kept so page 26 stays laid out
        nop
        nop
        nop
        nop
        nop
        nop
.t1:    ld a,(DESC+7)           ; other types: old = the value -> ATTR-T
        cp c
        jr nz,.kp
        ld a,(ATTR_T)
        jr .got
.kp:    ld a,c
        jr .got
.t2:    ld de,(ATTR_T)          ; type 2: ROM PO-ATTR (0x0BE4)
        ld a,c
        xor e
        and d
        xor e
        ld hl,P_FLAG
        bit 6,(hl)
        jr z,.p4
        and 0xC7
        bit 2,a
        jr nz,.p4
        xor 0x38
.p4:    bit 4,(hl)
        jr z,.got
        and 0xF8
        bit 5,a
        jr nz,.got
        xor 7
.got:   ld c,a
        and 7
        jr z,.bk
        bit 6,c
        jr z,.pr
        or 8
        jr .pr
.bk:    ld a,8                  ; black (bright or not): palette 8 (0 is transparent)
.pr:    ld (UINK),a             ; the ink nibble
        ret

; touch: RECT, KIND. Every entry whose rectangle meets RECT: its sprite hidden and freed; a clear
; holding it whole forgets it (the last entry moves in), otherwise it is tainted. A clear of the
; whole screen ends the overflow.
touch:  ld ix,TAB
        ld a,(V_N)
        ld b,a
.lp:    ld a,b
        or a
        jr z,.done
        ld hl,RECT
        ld a,(ix+8)
        cp (hl)
        jr c,.next              ; e.y1 < y0
        inc hl
        ld a,(hl)
        cp (ix+7)
        jr c,.next              ; y1 < e.y0
        inc hl
        ld a,(ix+10)
        cp (hl)
        jr c,.next              ; e.c1 < c0
        inc hl
        ld a,(hl)
        cp (ix+9)
        jr c,.next              ; c1 < e.c0
        ld a,(ix+6)
        cp NSLOT
        jr nc,.ns
        call hide_s
        ld a,(ix+6)
        call free_s
.ns:    ld a,(KIND)
        or a
        jr z,.tn
        ld hl,RECT
        ld a,(ix+7)
        cp (hl)
        jr c,.tn                ; e.y0 < y0
        inc hl
        ld a,(hl)
        cp (ix+8)
        jr c,.tn                ; y1 < e.y1
        inc hl
        ld a,(ix+9)
        cp (hl)
        jr c,.tn                ; e.c0 < c0
        inc hl
        ld a,(hl)
        cp (ix+10)
        jr c,.tn                ; c1 < e.c1
        push bc
        push ix
        pop hl
        call remove
        pop bc
        dec b
        jr .lp
.tn:    ld (ix+6),0xFF
.next:  ld de,12
        add ix,de
        dec b
        jr .lp
.done:  call ptouch              ; round 2: pending sprites under the writer hidden too
        ld a,(KIND)
        or a
        ret z
        ld hl,RECT
        ld a,(hl)
        or a
        ret nz
        inc hl
        ld a,(hl)
        cp 191
        ret nz
        inc hl
        ld a,(hl)
        or a
        ret nz
        inc hl
        ld a,(hl)
        cp 31
        ret nz
        xor a
        ld (V_OVF),a
        ret

taint_all:
        ld ix,TAB
        ld a,(V_N)
        ld b,a
.lp:    ld a,b
        or a
        jp z,pall               ; round 2: and every pending sprite hidden
        ld a,(ix+6)
        cp NSLOT
        jr nc,.t
        call hide_s
        ld a,(ix+6)
        call free_s
.t:     ld (ix+6),0xFF
        ld de,12
        add ix,de
        dec b
        jr .lp

; ---- v1.1 round 2: pending hides and the commit (page 26 at slot 6, page 27 at slot 4) ---------------------
; padd: A = the erased key's slot -> the end of the pending list, rectangle PRECT, flag 0
padd:   ld c,a
        ld a,(V_NP)
        ld b,a
        inc a
        ld (V_NP),a
        ld a,b
        add a,a
        add a,b
        add a,a                 ; 6 n
        ld e,a
        ld d,0
        ld hl,PEND
        add hl,de
        ld (hl),c
        inc hl
        ex de,hl
        ld hl,PRECT
        ld bc,4
        ldir
        xor a
        ld (de),a
        ret

; pmark: at a draw (RECT = its rectangle): a pending entry meeting RECT, or one that has seen a draw elsewhere
; already, -> 2 (hidden at this draw's commit); every other -> 1. V_NC = the 2s.
pmark:  ld a,(V_NP)
        or a
        ret z
        ld b,a
        ld c,0
        ld ix,PEND
.lp:    ld a,(ix+5)
        or a
        jr nz,.cm               ; it saw a draw before: now
        call pmeet
        jr c,.sn
.cm:    ld (ix+5),2
        inc c
        jr .nx
.sn:    ld (ix+5),1
.nx:    ld de,6
        add ix,de
        djnz .lp
        ld a,c
        ld (V_NC),a
        ret

; pmeet: IX = a pending entry -> CF clear when its rectangle meets RECT (AF, HL lost)
pmeet:  ld hl,RECT
        ld a,(ix+2)
        cp (hl)
        ret c                   ; e.y1 < y0
        inc hl
        ld a,(hl)
        cp (ix+1)
        ret c                   ; y1 < e.y0
        inc hl
        ld a,(ix+4)
        cp (hl)
        ret c                   ; e.c1 < c0
        inc hl
        ld a,(hl)
        cp (ix+3)
        ret                     ; CF: c1 < e.c0

; pflush: every pending sprite hidden now, beam-timed (a draw that finds no free slot)
pflush: ld a,(V_NP)
        or a
        ret z
        call pset2
        ld c,0xFF
        jp commit

; pall: every pending sprite hidden now (taint_all: no beam wait, the writer's own moment)
pall:   ld a,(V_NP)
        or a
        ret z
        call pset2
        call phide
        jp pfree

pset2:  ld b,a
        ld (V_NC),a
        ld ix,PEND
        ld de,6
.lp:    ld (ix+5),2
        add ix,de
        djnz .lp
        ret

; ptouch: the pending sprites whose rectangle meets RECT (a screen writer) hidden now and freed
ptouch: ld a,(V_NP)
        or a
        ret z
        ld b,a
        ld c,0
        ld ix,PEND
.lp:    call pmeet
        jr c,.nx
        ld (ix+5),2
        inc c
.nx:    ld de,6
        add ix,de
        djnz .lp
        ld a,c
        or a
        ret z
        ld (V_NC),a
        call phide
        jp pfree

; commit: C = the slot to show (>= NSLOT: none; HL = X, B = Y as `show` takes them). The pending sprites marked
; 2 are hidden and the new one shown in one burst, once the beam is off the rows of every one of them; then
; the hidden slots go to the free stack in pending order.
commit: ld a,c
        ld (CSL),a
        ld a,(V_NC)
        or a
        jr nz,.go
        ld a,c
        cp NSLOT
        ret nc                  ; nothing changes
.go:    push bc
        push hl
        call bwait
        call phide
        pop hl
        pop bc
        ld a,c
        cp NSLOT
        call c,show
        jp pfree

; phide: the slots marked 2 hidden
phide:  ld a,(V_NP)
        or a
        ret z
        ld b,a
        ld ix,PEND
        ld de,6
.lp:    ld a,(ix+5)
        cp 2
        jr nz,.nx
        ld a,(ix+0)
        call hide_s
.nx:    add ix,de
        djnz .lp
        ret

; pfree: the slots marked 2 to the free stack (pending order), their entries out of the list (order kept)
pfree:  ld a,(V_NC)
        or a
        ret z
        ld a,(V_NP)
        or a
        ret z
        ld b,a
        ld hl,PEND
        ld de,PEND
        ld c,0                  ; entries kept
.lp:    push bc
        push hl
        ld bc,5
        add hl,bc
        ld a,(hl)
        pop hl
        cp 2
        jr nz,.kp
        ld a,(hl)
        call free_s
        ld bc,6
        add hl,bc
        pop bc
        jr .nx
.kp:    ld bc,6
        ldir
        pop bc
        inc c
.nx:    djnz .lp
        ld a,c
        ld (V_NP),a
        xor a
        ld (V_NC),a
        ret

; bwait: wait while the beam (NR 0x1E / 0x1F, line 0 = the first pixel row) is on the rows of the image CSL
; shows (RECT) or of a pending sprite marked 2, with 6 lines above and 2 below (the burst: under 3 lines in JNext,
; an interrupt in it included; the sprite grid starts a line above the image, the outline a line below) - at most
; 65536 polls
bwait:  ld hl,0
        ld (V_BWN),hl
.lp:    ld hl,(V_BWN)
        dec hl
        ld (V_BWN),hl
        ld a,h
        or l
        ret z                   ; no line counter: no wait
        call lim_line           ; HL = the line (page 27)
        ld a,h
        or a
        ret nz                  ; lines 256-311: below every image
        ld e,l
        ld a,(CSL)
        cp NSLOT
        jr nc,.pd
        ld a,(RECT)
        ld d,a
        ld a,(RECT+1)
        call inb
        jr c,.lp
.pd:    ld a,(V_NP)
        or a
        ret z
        ld b,a
        ld ix,PEND
.pl:    ld a,(ix+5)
        cp 2
        jr nz,.pn
        ld d,(ix+1)
        ld a,(ix+2)
        call inb
        jr c,.lp
.pn:    push de
        ld de,6
        add ix,de
        pop de
        djnz .pl
        ret

; inb: E = the line, D = y0, A = y1 -> CF set when the line is in [y0 - 6, y1 + 2]
inb:    add a,2
        cp e
        jr c,.out               ; y1 + 2 < line
        ld a,d
        sub 6
        jr c,.in                ; y0 < 6
        cp e
        jr z,.in
        jr c,.in                ; y0 - 4 <= line
.out:   or a
        ret
.in:    scf
        ret

; v1.1: dotouch's speed latch (page 26 at slot 6)
spin_t:
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (LAT_T),a
        nextreg 0x07,3
        pop bc
        pop af
        ret
spout_t:
        push af
        ld a,(LAT_T)
        nextreg 0x07,a
        pop af
        ret
p26_end:
        ASSERT p26_end <= 0xE000



; ---- page 27 code (0x8A00-, runs while page 27 is at slot 4; graphics are game memory 0xA5D2-) -----
        ORG 0x8A00
; upload: C = slot, HL = graphic, E = width (bytes), B = rows, D = ink nibble. The image's ink bits
; at canvas pixel (x + 1, line + 1), the outline = the 4-neighbours of ink that are not ink, the
; slot's UNC x UNR patterns (9 s + 3 row + col) written: ink pixels the ink, outline 8 (black).
upload: ld (UG),hl
        ld a,e
        ld (UWW),a
        ld a,b
        ld (URR),a
        ld a,d
        ld (UIN),a
        ld a,c
        ld (USL),a
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,17
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (UNC),a              ; (8 w + 2 + 15) / 16
        ld a,b
        add a,17
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (UNR),a              ; (rows + 2 + 15) / 16
        call cfind              ; v1.1: the image's patterns prepared at build time (no colour map)?
        jp z,ufast
        ld hl,CANI
        ld de,CANI+1
        ld bc,511
        ld (hl),0
        ldir
        ld hl,(UG)
        ld de,CANI+10           ; image row 0 = canvas line 1
        ld a,(URR)
        ld c,a
.row:   push de
        ld a,(UWW)
        ld b,a
        or a                    ; CF = 0: pixel x lands at bit x + 1
.byt:   ld a,(hl)
        rra
        ld (de),a
        inc hl
        inc de
        djnz .byt
        ld a,0
        rra
        ld (de),a
        pop de
        ld a,e
        add a,5
        ld e,a
        jr nc,.r1
        inc d
.r1:    dec c
        jr nz,.row
        ld a,(URR)              ; outline over canvas lines 0 .. rows + 1 (5 bytes each, flat)
        add a,2
        ld b,a
        add a,a
        add a,a
        add a,b
        ld b,a
        ld ix,CANI+5
        ld hl,CANO+5
.ol:    ld a,(ix-5)
        or (ix+5)
        ld c,a
        ld a,(ix-1)
        rrca
        and 0x80
        ld d,a
        ld a,(ix+0)
        srl a
        or d
        or c
        ld c,a
        ld a,(ix+1)
        rlca
        and 1
        ld d,a
        ld a,(ix+0)
        add a,a
        or d
        or c
        ld c,a
        ld a,(ix+0)
        cpl
        and c
        ld (hl),a
        inc ix
        inc hl
        djnz .ol
        call ovfind             ; colour map: transparent pixels out of both planes, UOF / UOV / UOS
        ld hl,TT                ; (ink hi, ink lo, outline hi, outline lo) -> 2 pixels
        ld c,0
.tt:    ld a,c
        and 8
        ld a,(UIN)
        jr nz,.h
        ld a,c
        and 2
        ld a,8
        jr nz,.h
        xor a
.h:     rlca
        rlca
        rlca
        rlca
        ld d,a
        ld a,c
        and 4
        ld a,(UIN)
        jr nz,.lo
        ld a,c
        and 1
        ld a,8
        jr nz,.lo
        xor a
.lo:    or d
        ld (hl),a
        inc hl
        inc c
        ld a,c
        cp 16
        jr nz,.tt
        ld a,(USL)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,b
        ld (UPN),a              ; 9 s
        xor a
        ld (UTR),a
.tr:    xor a
        ld (UTC),a
.tc:    ld a,(UTR)
        ld b,a
        add a,a
        add a,b
        ld b,a
        ld a,(UTC)
        add a,b
        ld b,a
        ld a,(UPN)
        add a,b                 ; pattern n
        rrca                    ; 4-bit pattern n: index n >> 1, bit 7 = n & 1
        ld bc,0x303B
        out (c),a
        ld a,(UTC)
        add a,a
        ld b,a
        ld a,5
        sub b
        cp 3
        jr c,.nb
        ld a,2
.nb:    ld (UNB),a              ; canvas bytes in this column: min(2, 5 - 2 col)
        ld a,(UTR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (UL),a
        ld b,16
.ln:    push bc
        ld a,(URR)
        inc a
        ld c,a
        ld a,(UL)
        cp c
        jr z,.in
        jr nc,.zl               ; past canvas line rows + 1: empty
.in:    ld a,(UOF)
        or a
        jr z,.in2
        ld a,(UL)               ; IX = the colour stream at line L, tile column UTC (8 bytes a column)
        ld d,a
        ld a,(UOS)
        ld e,a
        mul d,e
        ld hl,(UOV)
        add hl,de
        ld a,(UTC)
        add a,a
        add a,a
        add a,a
        add hl,a
        push hl
        pop ix
.in2:   ld a,(UL)
        inc a
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de               ; 5 (L + 1)
        ld a,(UTC)
        add a,a
        add a,l
        ld l,a
        ld de,CANI
        add hl,de
        ld a,(UNB)
        ld b,a
        ld a,(UOF)
        or a
        jp nz,.bpo
.bp:    ld c,(hl)               ; ink byte
        inc h
        ld e,(hl)               ; outline byte (CANO = CANI + 0x100)
        dec h
        inc hl
        ld d,4
.px:    xor a
        rl c
        rla
        rl c
        rla
        rl e
        rla
        rl e
        rla
        push hl
        ld l,a
        ld h,high TT
        ld a,(hl)
        pop hl
        out (0x5B),a
        dec d
        jr nz,.px
        djnz .bp
.bpx:   ld a,(UNB)
        ld b,a
        ld a,2
        sub b
        jr z,.lnx
        add a,a
        add a,a
        ld b,a
        xor a
.zp:    out (0x5B),a
        djnz .zp
        jr .lnx
.zl:    xor a
        ld b,8
.zz:    out (0x5B),a
        djnz .zz
.lnx:   ld a,(UL)
        inc a
        ld (UL),a
        pop bc
        dec b
        jp nz,.ln
        ld a,(UTC)
        inc a
        ld (UTC),a
        ld b,a
        ld a,(UNC)
        cp b
        jp nz,.tc
        ld a,(UTR)
        inc a
        ld (UTR),a
        ld b,a
        ld a,(UNR)
        cp b
        jp nz,.tr
        ld a,(UOF)
        or a
        ret z
        nextreg 0x56,0          ; the colour page out of slot 6
        ret
; the pattern bytes of an image with an override: v = the stream byte, byte = (TT AND KEEP[v]) OR v
.bpo:   ld c,(hl)
        inc h
        ld e,(hl)
        dec h
        inc hl
        ld d,4
.pxo:   xor a
        rl c
        rla
        rl c
        rla
        rl e
        rla
        rl e
        rla
        push hl
        ld l,a
        ld h,high TT
        ld a,(hl)
        ld l,(ix+0)
        ld h,high KEEP
        and (hl)
        or l
        inc ix
        pop hl
        out (0x5B),a
        dec d
        jr nz,.pxo
        djnz .bpo
        jp .bpx

; ovfind: the image (UG, UWW, URR) in the colour index (page 28 at slot 6). Found: its page stays at
; slot 6, its transparent mask (5 bytes a canvas line, lines 0 .. rows + 1) clears those pixels in
; CANI and CANO, UOV = its colour stream (UOS bytes a line = 4 min(2 UNC, 5)), UOF = 1. Else slot 6
; back to the game's page 0, UOF = 0. Uses A, B, C, DE, HL, IX.
ovfind: xor a
        ld (UOF),a
        nextreg 0x56,CPG
        ld a,(0xC000)
        or a
        jr z,.no
        ld b,a
        ld ix,0xC001
        ld de,(UG)
.s:     ld a,(ix+0)
        cp e
        jr nz,.nx
        ld a,(ix+1)
        cp d
        jr nz,.nx
        ld a,(UWW)
        cp (ix+2)
        jr nz,.nx
        ld a,(URR)
        cp (ix+3)
        jr z,.hit
.nx:    push de
        ld de,7
        add ix,de
        pop de
        djnz .s
.no:    nextreg 0x56,0
        ret
.hit:   ld e,(ix+5)
        ld d,(ix+6)
        ld a,(ix+4)
        nextreg 0x56,a
        ld a,(URR)
        add a,2
        ld b,a
        add a,a
        add a,a
        add a,b
        ld b,a                  ; 5 (rows + 2)
        ld hl,CANI+5
.t:     ld a,(de)
        cpl
        ld c,a
        and (hl)
        ld (hl),a
        inc h                   ; CANO = CANI + 0x100
        ld a,c
        and (hl)
        ld (hl),a
        dec h
        inc hl
        inc de
        djnz .t
        ld (UOV),de
        ld a,(UNC)
        add a,a
        cp 5
        jr c,.k
        ld a,5
.k:     add a,a
        add a,a
        ld (UOS),a
        ld a,1
        ld (UOF),a
        ret

; body2: the plotter body (0x635A-0x63DA) with every attribute access on the shadow (OR 0x80 for
; OR 0x58; type 2 PO-ATTR through poa_r on the shadow cell). Entered as the original at 0x635A.
body2:  inc hl
        push de
        pop ix
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
.l1:    push af
        push bc
        push hl
        call 0x22AA             ; PIXEL-ADD
        ld c,a
        ex de,hl
        pop hl
        ld b,(hl)
        ld a,c
        or a
        jr z,.s1
        inc b
.s1:    inc hl
        ex de,hl
        push hl
.l2:    push hl
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or high SH
        ld h,a
        ld a,(de)
        inc de
        cp 2
        jr nz,.t01
        push de
        call poa_r
        pop de
        jr .nx
.t01:   or a
        jr nz,.t1
        ld a,(23693)
        cp (hl)
        jr nz,.nx
        ld a,(de)
        jr .wr
.t1:    ld a,(de)
        cp (hl)
        jr nz,.nx
        ld a,(23693)
.wr:    ld (hl),a
.nx:    pop hl
        inc hl
        dec de
        djnz .l2
        dec de
        ex de,hl
        ld b,(hl)
        ex (sp),hl
        ld a,c
        or a
        jr z,.al
.sh:    ex de,hl
        ld l,(ix+0)
        ld h,0
        ld a,8
        sub c
.sl:    add hl,hl
        dec a
        jr nz,.sl
        ex de,hl
        ld a,(hl)
        xor d
        ld (hl),a
        inc hl
        ld a,(hl)
        xor e
        ld (hl),a
        inc ix
        djnz .sh
        jr .en
.al:    ld a,(ix+0)
        xor (hl)
        ld (hl),a
        inc hl
        inc ix
        djnz .al
.en:    pop hl
        pop bc
        dec b
        pop af
        dec a
        jr nz,.l1
        ret

cll_post:                       ; after CL-LINE: its rows (or, B 0 / > 24, everything) into the shadow
        ld a,(CB)
        or a
        jr z,s_from_u
        cp 25
        jr nc,s_from_u
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l                  ; 32 B
        ld hl,0x5B00
        and a
        sbc hl,bc
        push hl
        ld de,SH-0x5800
        add hl,de
        ex de,hl
        pop hl
        ldir
        ret
s_from_u:
        ld hl,0x5800
        ld de,SH
        ld bc,768
        ldir
        ret
u_from_s:
        ld hl,SH
        ld de,0x5800
        ld bc,768
        ldir
        ret

save27: push af                 ; (ULA, shadow) pairs saved; BUF = the shadow (as the original)
        push ix
        ld hl,0x5A00
        ld de,SH+0x200
        ld ix,USAVE
        ld b,192
.l:     ld a,(hl)
        ld (ix+0),a
        ld a,(de)
        ld (ix+1),a
        inc hl
        inc de
        inc ix
        inc ix
        djnz .l
        pop ix
        pop af
        ld hl,SH+0x200
        ld de,BUF
        ld bc,192
        ldir                    ; flags as the original's LDIR (same bytes, same A)
        ld hl,0x5AC0
        ret

rest27: push af                 ; ULA: the colour it had at the save where BUF still holds that save's value
        push ix
        ld hl,BUF
        ld de,0x5A00
        ld ix,USAVE
        ld b,192
.l:     ld a,(hl)
        cp (ix+1)
        jr nz,.w
        ld a,(ix+0)
.w:     ld (de),a
        inc hl
        inc de
        inc ix
        inc ix
        djnz .l
        pop ix
        pop af
        ld hl,BUF
        ld de,SH+0x200
        ld bc,192
        ldir                    ; shadow = BUF; registers and flags as the original's
        ld de,0x5AC0
        ret

box27:  ld hl,0x58E6
        call .b
        ld hl,SH+0xE6
        call .b
        ld hl,0x5986
        ret
.b:     ld de,52820
        ld c,5
.r:     ld b,6
.c:     ld a,(de)
        ld (hl),a
        inc hl
        inc de
        djnz .c
        push de
        ld de,26
        add hl,de
        pop de
        dec c
        jr nz,.r
        ret

rfil27: ld a,(23297)
        ld hl,0x5880
        ld de,0x5881
        ld (hl),a
        ld bc,639
        ldir
        ld a,(23297)
        ld hl,SH+0x80
        ld de,SH+0x81
        ld (hl),a
        ld bc,639
        ldir
        ld hl,0x5AFF
        ld de,0x5B00
        ret

sal27:  ld hl,0x5A00
        call .s
        ld hl,SH+0x200
        call .s
        ld hl,0x5B00
        ret
.s:     ld c,8
.r:     ld b,31
.m:     inc hl
        ld e,(hl)
        dec hl
        ld (hl),e
        inc hl
        djnz .m
        inc hl
        dec c
        jr nz,.r
        ret

sar27:  ld hl,0x5AFF
        call .s
        ld hl,SH+0x2FF
        call .s
        ld hl,0x59FF
        ret
.s:     ld c,8
.r:     ld b,31
.m:     dec hl
        ld e,(hl)
        inc hl
        ld (hl),e
        dec hl
        djnz .m
        dec hl
        dec c
        jr nz,.r
        ret
; ---- v1.1 speed pass: the image cache --------------------------------------------------------------
; cfind: (UG, UWW, URR) in the cache index (page CIX at slot 6) when no colour map is in the build (the
; colour index, page CPG, empty). Z: found, HL = its pattern bytes (their page at slot 6). NZ: slot 6 back to
; the game's page 0. Uses A, B, DE, HL, IX.
cfind:  nextreg 0x56,CPG
        ld a,(0xC000)
        or a
        jr nz,.miss             ; a colour map: the canvas path (its overrides)
        nextreg 0x56,CIX
        ld a,(0xC000)
        or a
        jr z,.miss
        ld b,a
        ld ix,0xC001
        ld de,(UG)
.s:     ld a,(ix+0)
        cp e
        jr nz,.nx
        ld a,(ix+1)
        cp d
        jr nz,.nx
        ld a,(UWW)
        cp (ix+2)
        jr nz,.nx
        ld a,(URR)
        cp (ix+3)
        jr z,.hit
.nx:    push de
        ld de,8
        add ix,de
        pop de
        djnz .s
.miss:  nextreg 0x56,0
        or 1
        ret
.hit:   ld a,(ix+7)
        ld (UCI),a
        ld a,(ix+4)
        ld l,(ix+5)
        ld h,(ix+6)
        nextreg 0x56,a
        xor a
        ret

; ufast: the slot's UNC x UNR patterns from the cache (HL): as stored when the draw's ink is the stored one
; (OUTINB, 18 cycles a byte), else each byte through XLT (the stored ink's nibbles -> UIN).
ufast:  ld a,(UIN)
        ld b,a
        ld a,(UCI)
        cp b
        jp z,ufst
        ld c,a
        ld a,(XLTFROM)
        cp c
        jr nz,.nb
        ld a,(XLTINK)
        cp b
        call nz,xlbuild
        jr .go
.nb:    call xlbuild
.go:    ld a,(USL)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,b
        ld (UPN),a              ; 9 s
        ex de,hl
        xor a
        ld (UTR),a
.r:     xor a
        ld (UTC),a
.c:     ld a,(UTR)
        ld b,a
        add a,a
        add a,b
        ld b,a
        ld a,(UTC)
        add a,b
        ld b,a
        ld a,(UPN)
        add a,b
        rrca
        ld bc,0x303B
        out (c),a
        ld h,high XLT
        ld b,128
.b:     ld a,(de)
        inc de
        ld l,a
        ld a,(hl)
        out (0x5B),a
        djnz .b
        ld a,(UTC)
        inc a
        ld (UTC),a
        ld b,a
        ld a,(UNC)
        cp b
        jr nz,.c
        ld a,(UTR)
        inc a
        ld (UTR),a
        ld b,a
        ld a,(UNR)
        cp b
        jr nz,.r
        nextreg 0x56,0
        ret

; xlbuild: XLT from the stored ink C to the ink B: each nibble C -> B, the others as they are. Keeps HL.
xlbuild:
        ld a,b
        ld (XLTINK),a
        ld a,c
        ld (XLTFROM),a
        push hl
        ld hl,XLT
.x:     ld a,l
        rrca
        rrca
        rrca
        rrca
        and 15
        cp c
        jr nz,.h
        ld a,b
.h:     rlca
        rlca
        rlca
        rlca
        ld d,a
        ld a,l
        and 15
        cp c
        jr nz,.l
        ld a,b
.l:     or d
        ld (hl),a
        inc l
        jr nz,.x
        pop hl
        ret

; ufst: the stored bytes sent as they are (HL = the cache), 8 OUTINB a loop.
ufst:   ld a,(USL)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,b
        ld (UPN),a
        xor a
        ld (UTR),a
.r:     xor a
        ld (UTC),a
.c:     ld a,(UTR)
        ld b,a
        add a,a
        add a,b
        ld b,a
        ld a,(UTC)
        add a,b
        ld b,a
        ld a,(UPN)
        add a,b
        rrca
        ld bc,0x303B
        out (c),a
        ld bc,0x005B
        ld d,16
.f:     outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        dec d
        jr nz,.f
        ld a,(UTC)
        inc a
        ld (UTC),a
        ld b,a
        ld a,(UNC)
        cp b
        jr nz,.c
        ld a,(UTR)
        inc a
        ld (UTR),a
        ld b,a
        ld a,(UNR)
        cp b
        jr nz,.r
        nextreg 0x56,0
        ret

; ---- v1.1: the caller's speed kept (card patch.restore-speed); one latch a hook (they never nest) ------
spin_pl:
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (LAT_PL),a
        nextreg 0x07,3
        pop bc
        pop af
        ret
spout_pl:
        push af
        ld a,(LAT_PL)
        nextreg 0x07,a
        pop af
        ret
spin_cl:
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (LAT_CL),a
        nextreg 0x07,3
        pop bc
        pop af
        ret
spout_cl:
        push af
        ld a,(LAT_CL)
        nextreg 0x07,a
        pop af
        ret
spin_cs:
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (LAT_CS),a
        nextreg 0x07,3
        pop bc
        pop af
        ret
spout_cs:
        push af
        ld a,(LAT_CS)
        nextreg 0x07,a
        pop af
        ret
spin_k:
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (LAT_K),a
        nextreg 0x07,3
        push hl
        call lim_line           ; the pace window opens (the attribute hooks' limiter)
        ld (LIM_L0),hl
        pop hl
        pop bc
        pop af
        ret

; ---- v1.1 pace limiter (card patch.pace-limiter): an attribute hook that does at 28 MHz what the original did
; at 3.5 MHz (a fixed-cost copy or scroll, now done on the ULA and the shadow) waits until the original's time
; has passed since spin_k: its mean duration on the unpatched game in JNext (lines, interrupts in), >> the
; incoming speed. spout_kN: N lines.
spout_k19:
        push af
        ld a,19
        jr spoutw
spout_k24:
        push af
        ld a,24
        jr spoutw
spout_k7:
        push af
        ld a,7
        jr spoutw
spout_k53:
        push af
        ld a,53
spoutw: push bc
        push de
        push hl
        ld e,a
        ld a,(LAT_K)
        or a
        jr z,.s
        ld b,a
.sh:    srl e
        djnz .sh
.s:     ld bc,0                 ; poll limit: never hangs without a line counter
        push bc
.w:     pop bc
        dec bc
        ld a,b
        or c
        jr z,.d0
        push bc
        call lim_line
        ld bc,(LIM_L0)
        or a
        sbc hl,bc
        jr nc,.p
        ld bc,312               ; one frame wrap (48K timing)
        add hl,bc
.p:     ld a,h
        or a
        jr nz,.d
        ld a,l
        cp e
        jr c,.w
.d:     pop bc
.d0:    pop hl
        pop de
        pop bc
        ld a,(LAT_K)
        nextreg 0x07,a
        pop af
        ret

; lim_line: HL = the video line (NR 0x1E / 0x1F), read until the MSB holds still. A, B, C lost.
lim_line:
        ld bc,0x243B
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
spout_k:
        push af
        ld a,(LAT_K)
        nextreg 0x07,a
        pop af
        ret

; ---- v1.1 round 2: the plot hook's pace limiter (card patch.pace-limiter, the hook library) -------------
; popen (page 26 at slot 6: DESC): the window opens at the hook's entry; PTGT = the unpatched plot's time in JNext,
; rows x PT[width, shifted, type 2] (1/16 lines a row; pilot runs/dean_cauldron work/r2/pfit2.py, ptable.py)
popen:  ld a,(DESC+5)
        dec a
        cp 8
        jr c,.w
        ld a,7                  ; (no plot in the recording is wider than 4)
.w:     ld e,a
        ld a,(DESC+2)
        and 7
        jr z,.u
        ld a,8
.u:     add a,e
        ld e,a
        ld a,(DESC+6)
        cp 2
        ld a,e
        jr nz,.t
        add a,16
.t:     ld e,a
        ld d,0
        ld hl,PT
        add hl,de
        ld e,(hl)
        ld a,(DESC+4)
        ld d,a
        mul d,e
        ld (PTGT),de
        jp hlib_pace_open

; pwait: at the hook's exit, at the caller's speed (interrupts as the game has them): the window lasts the
; original's time; time over it carries to the next windows (the library's debt). AF, IX, IY kept by the caller.
pwait:  push bc
        push de
        push hl
        ld hl,(PTGT)
        ld a,(LAT_PL)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        ret

PT:     ; 1/16 lines a row: index (width - 1) + 8 shifted + 16 type 2 (ptable.py 0.95: the fit x 0.95, the pace
        ; trials centred: quiet -0.45 %, busy / sound +0.5 to +0.7 %)
        defb 29,56,83,110,137,165,192,219
        defb 73,109,145,181,218,254,255,255
        defb 58,85,112,139,167,194,221,248
        defb 102,138,174,211,247,255,255,255

        DEFINE HLIB_PACE_V1                ; the first pace library, as this engine was verified with

        INCLUDE "lib/hlib_pace.asm"

p27_end:
        ASSERT p27_end <= 0xA000

; ---- the ROM-site jumps (copied into the alt ROM image below 0x2000 by the stub) ----------------
        ORG 0x3000
j_char: jp e_char
j_cll:  jp e_cll
j_csc:  jp e_csc
j_poa:  jp e_poa
j_end:

; ---- setup (stub bank, 0xD000): sprite palette, sprites hidden (4-bit attr 4 set), sprites on ----
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,pal
        ld b,16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0          ; nibble 0 transparent
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        ld c,a
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,c
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
pal:    defb 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

; ---- Loading screen stub (nexclash-patch build/all2/add_screen.py STUB, bank 22, as the published Cauldron 1.1 to
; 1.3; the same code as asm/commando_hooks.asm ldscr, bank numbers for bank 22) ----
; cauldron_v11.loading_nex() makes bank 22 (pages 44, 45; entry bank, PC 0xC000): ld_head at 0xC000, zero to 0xC200,
; the game's own bank 5 screen bytes (6912), zero to 0xFFD0, ld_tail. On entry .nexload has left slots 2-5 = 10,11,4,5,
; slots 6-7 = this bank, DI, SP = 0xDFFE and 0xC000 pushed just below SP. No byte outside this bank differs when it
; leaves; its last instruction puts page 5 back, so the next fetch is 0xC000 (bank 10) with no trampoline in RAM.
        MODULE ldscr
SCREEN  EQU 0x4000
SCRLEN  EQU 6912
REGS    EQU 0xFE00          ; register stack, page 45; below it the stub's call stack
SEL     EQU 0xFE02          ; port 0x243B as found
TIMEOUT EQU 250             ; frames: 5 s at 50 Hz
CAP     EQU 250             ; most frames to wait for a held key to go
CLEAR   EQU 3               ; frames with no key before leaving
LINE    EQU 192             ; first line below the picture
PICTURE EQU 0xC200          ; the game's own screen bytes (cauldron_v11.loading_nex)

        ORG 0xC000
start:  di
        ld      sp,REGS
        push    af
        push    bc
        push    de
        push    hl
        push    ix
        push    iy
        ld      bc,0x243B
        in      a,(c)
        ld      (SEL),a
; A key counts only after the keyboard has been seen clear, so one held at the start doesn't.
        ld      hl,TIMEOUT
        ld      d,0             ; 1 = armed
show:   push    de
        call    frame           ; E = keys seen in that frame
        ld      a,e
        pop     de
        or      a
        jr      nz,.key
        ld      d,1
        jr      .tick
.key:   bit     0,d
        jr      nz,leave
.tick:  dec     hl
        ld      a,h
        or      l
        jr      nz,show
; Leave only after the keyboard has been clear for a few frames, so the game doesn't see the key.
leave:  ld      hl,CAP
        ld      d,0
.wait:  push    de
        call    frame
        ld      a,e
        pop     de
        or      a
        jr      z,.clr
        ld      d,0
        jr      .tick
.clr:   inc     d
        ld      a,d
        cp      CLEAR
        jr      nc,.go
.tick:  dec     hl
        ld      a,h
        or      l
        jr      nz,.wait
.go:    call    frame
        ld      hl,PICTURE
        ld      de,SCREEN
        ld      bc,SCRLEN
        ldir
        ld      bc,0x243B
        ld      a,(SEL)
        out     (c),a
        nextreg 0x55,45
        jp      final

; One frame, to just past line LINE, with interrupts off. Returns E = keyboard bits seen meanwhile.
frame:  ld      e,0
.a:     call    poll
        cp      LINE
        jr      nz,.a
.b:     call    poll
        cp      LINE
        jr      z,.b
        ret
poll:   ld      bc,0x243B
        ld      a,0x1F
        out     (c),a
        inc     b
        in      d,(c)
        xor     a
        in      a,(0xfe)
        cpl
        and     0x1f
        or      e
        ld      e,a
        ld      a,d
        ret
head_end:
        ASSERT  head_end <= PICTURE

        ORG 0xFFD0
        DISP    0xBFD0
; Runs from page 45 at slot 5. The entry bank's top bytes get what the loader's stack left there.
final:  nextreg 0x56,20
        nextreg 0x57,21
        ld      hl,0xC000
        ld      (0xDFFC),hl
        ld      sp,REGS-0x4000-12
        pop     iy
        pop     ix
        ld      hl,(0xBFFF)     ; MEMPTR = 0xC000, as the loader's RET left it
        pop     hl
        pop     de
        pop     bc
        pop     af
        ld      sp,0xDFFE
        ds      0xBFFC-$
        nextreg 0x55,5          ; falls through to 0xC000, the entry bank
        ASSERT  $ == 0xC000
        ENT
        ENDMODULE

        SAVEBIN "cau_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "cau_jmp.bin",0x3000,j_end-0x3000
        SAVEBIN "cau_p26.bin",0xC700,p26_end-0xC700
        SAVEBIN "cau_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "cau_p27.bin",0x8A00,p27_end-0x8A00
        SAVEBIN "cau_ldhead.bin",0xC000,ldscr.head_end-0xC000
        SAVEBIN "cau_ldtail.bin",0xFFD0,0x30

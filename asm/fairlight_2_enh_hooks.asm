; Fairlight II - A Trail of Darkness (The Edge, 1986; 128K release) - engine 'fairlight_2', ENHANCED COLOURS build: the
; moving characters as 8-bit hardware sprites in the series' painted colours (~/nxc-intake/fairlight_series, out/F2).
; This file is fairlight_2_hooks.asm (the sprite build, unchanged and verified on its own) with the colour work added:
; - a colour table (CT_PAGE, 24 pages): 8 colours for each picture byte the composer can read, by address: region 0 =
;   0x8000-0x9FFF (bank 2), region 1 / 2 = 0xE000-0xFFFF with bank 0 / bank 1 at 0xC000; page CT_PAGE + region * 8 +
;   (address >> 10 & 7), offset (address & 0x3FF) * 8; colour 0 = none (the pixel shows 1 paper / 2 ink as before);
; - h_mirror (0x7C82): the game mirrors a graphic set in place (C' passes of (IX+3) rows of C bytes from HL, each byte
;   bit-reversed and the row end for end): each picture row's 8 x C colours are reversed with it;
; - crow (h_row, after the owner bits): each written pixel an animate object owns gets its colour in the colour plane
;   (SC_PAGE, 6 pages, cell-major: page SC_PAGE + cell row / 2, (cell row & 1) * 4096 + cell column * 256 + line * 16 +
;   x): the composer shifts the image right by s (its RRCAs: 7 - (0x8F1A)), so the row's pixel x comes from the row's
;   source pixel x - s (the row's source bytes copied to CB with 8 zeros either side);
; - pat8 (the commit): each cell's 8-bit pattern: an owned pixel its colour (or 1 / 2 by the screen bit), else 0.
; The colour code runs in slot 1 (the alt ROM image's 0x2300-0x385F: the game runs or reads ROM only at 0013, 007C,
; 03B6-03F7 and 22B0-22CA) and maps the table and plane pages at slot 0, which nothing else uses while a hook runs:
; the IM 2 handler never reads below 0x4000 (probes/enh/rom_readers.py, both recordings: only 0x6597's PIXEL-ADD and
; 0x8354's one read of 0x0013, neither in the handler). Slot 0 is back to the ROM (255) before every return.
;
; The original header follows (the sprite build).
; Fairlight II - A Trail of Darkness (The Edge, 1986; 128K release) - engine 'fairlight_2': the moving characters as
; hardware sprites. Design: games/fairlight_2.md "## Design" (owner, 2026-12-08: as Fairlight 1's hardware-sprite
; rework: hardware sprites, the scenery as drawn; a colour pass later). The same author's engine as Fairlight 1
; (asm/fairlight_hooks.asm), relocated, so the same plan: every hook entry in the alt ROM image (0x386E-0x3CFF), the
; sprite code in its low half (0x0400-0x1FFF: probes/rom_use.py: the game runs or reads ROM only at 0013, 007C,
; 03B6-03F7 (BEEPER, from the script's beep) and 22B0-22CA). Data: an 8K page (DATA_PAGE) at slot 4 (0x8000) while a
; hook runs, interrupts left on: the IM 2 handler never touches 0x8000-0x9FFF (probes/isr_mem.py). Slot 4 holds this
; game's engine and records: a hook reads what it needs there before it maps the page. The handler runs one hook of
; ours, h_pg6 (the frame tick), which maps the data page itself: it puts page 4 back only when V_MAPPED is 0. State:
; the animate flag in NextReg $7F (1 = the object that owns the region being drawn has a behaviour: its record's
; byte 14 is not 0), set where its region pass starts (every composer run follows one).
;
; The game draws every object with one masked composer (bank 2, 0x8E1E, from the region pass): per screen row, per
; byte,  screen = (screen AND d8) OR (image combined with the background buffer (screen + 0x6100) under d9 / da / db)
; with the per-byte masks in the tables 0xB900 (d8: keep the screen), 0xBA00 (d9: background), 0xBB00 / 0xBC00 (fixed
; pixels, when the row's JR at 0x8F36 is 0). Unlike Fairlight 1 it clips to the play window: on the left (the JR at
; 0x8F48 is 0) the row's first (0x7BC3) - 1 bytes are not written and the screen address does not move for them; on
; the right (the JR at 0x8F66 is 0) the row has no last byte and its index runs on (0x7BC2) - 1 bytes. A pixel the
; composer wrote and that is not background is the object's ("owned"). h_row runs at each row's end (0x8FA1): in the
; owner plane (screen-shaped, a bit a pixel) the written pixels become 1 where owned by an animate object and 0
; otherwise, and the row's 16 x 16 cells are marked. Once an update (0x8A4E, the object loop's start) h_commit looks
; at each marked cell: one with owner bits gets a sprite from the pool whose 4-bit pattern is 2 where the screen pixel
; is ink, 1 where paper (owned pixels only, 0 transparent elsewhere); one with none gives its sprite back. Sprite
; palette entries 1 and 2 follow the play window's attribute (one a room: 0x5990). The screen stays the original's.
; The room build (0x6A2F, the window copy) and the picture screens (0xBF54) hide every sprite and clear the plane.
; Sites (original bytes checked by nexclash/fairlight_2.py):
;   0x8FA1 POP HL / INC C / INC H      -> CALL h_row    (the owner plane; returns with those three done)
;   0x8A98 LD DE,0x7BD4 (the region pass, HL = the record that owns it) -> JP h_pass (animate flag: its byte 14)
;   0x6A2F LD (IY+0x7E),B (a window block copy: the room build) -> JP h_clear (every sprite hidden)
;   0x8A4E LD HL,0x9D90 (the object loop, once an update) -> JP h_commit (the marked cells as sprites; G and H: the
;          in-game menu; the pace; 28 MHz); in the plain build JP h_pace (the pace and 28 MHz only)
; Paging sites (both builds): the game pages with OUT (FD),A at A = 0x10, 0x11, 0x13, 0x14, ports 0x10FD..0x14FD,
; which a Next decodes as 1FFD first; h_pg* write the same value to port 0x7FFD itself (as Fairlight 1):
;   0xBF02 LD A,0x13 / OUT (FD),A (the IM 2 handler)         -> JP h_pg6 (also the frame tick)
;   0xBF09 LD A,(0xBFFF) / OUT (FD),A (the IM 2 handler)     -> JP h_pg7
;   0xBF26 LD A,0x13 / OUT (FD),A (bank 3 for its calls)     -> JP h_pg3
;   0xBF54 LD A,0x14 / LD (0xBFFF),A / OUT (FD),A (bank 4's pictures) -> JP h_pg4 (every sprite hidden too)
;   0xBF65 LD (0xBFFF),A / OUT (FD),A (bank back)            -> JP h_pg5
;   0xBF9B OUT (FD),A / LD IX,0x4000 (the tape loader)       -> JP h_pg8
; Speed sites (both builds): the update locked to PACE_K frames at 28 MHz (h_commit); the script at 3.5 MHz:
;   0x70CB POP IX / LD IY,0xC000 (a machine call returns to the script) -> JP h_slow
;   0x67C8 CALL 0x03B6 (the script's beep: the ROM's BEEPER)  -> CALL h_snd
; Every hook keeps all registers, flags, IFF, R (RLEAVE: the game reads R, 0x7E9D), the MMU and the CPU speed (h_commit,
; h_slow and h_snd set it on purpose).
; The in-game menu (asm/pause, docs/PAUSE-MENU.md): G and H held together, read at the update (h_commit). On a hit,
; interrupts off, the menu page into slot 4 with its own stack, the shared runtime runs (it keeps slots 2 and 6 for
; itself and hides the sprites while it is up), and everything goes back before interrupts are on again. Options:
; three trainers, each byte flipped between the game's and the trainer's; two of them are in slot 4 (bank 2's first
; half), reached through slot 7 while they are read or written.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "pause/shortcut.inc"

DATA_PAGE EQU 38            ; 8K page (bank 19, lower half), at slot 4 while a hook runs: the layout below
CT_PAGE   EQU 40            ; the colour table: 24 pages (banks 20-31)
SC_PAGE   EQU 64            ; the colour plane: 6 pages (banks 32-34)
PAL_FIRST EQU 3             ; the painted colours' first sprite palette entry (0 transparent, 1 paper, 2 ink)
JR_SHIFT  EQU 0x8F1A        ; the composer's RRCA skip: s = 7 - (JR_SHIFT)
MIRROR    EQU 0x7C82        ; the in-place mirror's entry (its facing test, then the rows from 0x7C8E)
CB        EQU 0x9C00        ; the row's source colours: 8 zeros, 8 x W, 8 zeros (W <= 32: 272 bytes)
CW_MAX    EQU 32            ; the most source bytes a row may have for colour (more: no colour for the row)
CB2       EQU 0x9D20        ; cmirror's row of colours (8 x C <= 256)
PACE_K    EQU 2             ; frames an update: the quiet rooms' pace (recording: 2 frames the most common)
ROOM_ATTR EQU 0x5990        ; the play window's attribute (one a room: probes/winattr.py)
TAB       EQU 0xB9          ; the composer's d8 table's page (d9, da, db follow)
ROW_N     EQU 0x7BE3        ; bytes per row before the last one (IY+0x73)
LCLIP     EQU 0x7BC3        ; the left clip: bytes not written + 1
RCLIP     EQU 0x7BC2        ; the right clip: bytes skipped + 1
JR_DA     EQU 0x8F37        ; 0: the da / db pass is on for the row bytes (0x0D off)
JR_LCLIP  EQU 0x8F49        ; 0: the left clip is on (8 off)
JR_LAST   EQU 0x8F67        ; 0x0B: the row has its last byte; 0: the right clip's skip loop
JR_DAL    EQU 0x8F84        ; 0: the da / db pass is on for the last byte
; the data page at 0x8000 (nexclash/fairlight_2.py data_page() fills it; keep the two in step)
OWN       EQU 0x8000        ; the owner plane, screen-shaped (6,144 bytes: OWN + screen offset)
DIRTY     EQU 0x9800        ; NCELLS flags: a cell (row * 16 + column) to look at after the update
CELLSPR   EQU 0x98C0        ; NCELLS: the cell's sprite, 0xFF none
FREE      EQU 0x9980        ; NSPR: the free sprites, V_NFREE of them
TICK      EQU 0x99C0        ; frames since the last update (h_pg6), saturating at 255
V_MAPPED  EQU 0x99C1        ; 1 while a main-line hook has this page at slot 4
V_NFREE   EQU 0x99C2
V_NPEND   EQU 0x99C3
V_ATTR    EQU 0x99C4        ; the room attribute the sprite palette was last set from (0xFF: none yet)
C_IDX     EQU 0x99C5
C_HALF    EQU 0x99C6
R_DA      EQU 0x99C8        ; h_row's copies of the composer's switches (R_DA, R_DAL; R_LAST, R_LCLIP: words)
R_DAL     EQU 0x99C9
R_LAST    EQU 0x99CA
R_LCLIP   EQU 0x99CB
R_C       EQU 0x99CC        ; the index after the row (the entry C)
R_N       EQU 0x99CD        ; n (0 = 256)
R_K       EQU 0x99CE        ; left-clipped bytes still to pass
R_K0      EQU 0x99CF        ; k at the row's start
R_R       EQU 0x99D0        ; r: the right clip's skipped bytes
R_S       EQU 0x99D1        ; the row's first index
R_DL      EQU 0x99D2        ; the last byte's keep mask
R_SH      EQU 0x99D3        ; s: the composer's shift
R_IX      EQU 0x99D4        ; (word) the composer's IX at the row's end
R_M6      EQU 0x99D6        ; NR $56 (the page at 0xC000) when the colour work began
R_W       EQU 0x99D7        ; W = n + r: the row's source bytes
R_J       EQU 0x99D8        ; crow: bytes still to colour
R_IDX     EQU 0x99D9        ; crow: the byte's table index
R_CBP     EQU 0x99DA        ; (word) crow: the byte's colour source, CB + 8 + 8j - s
R_SRC     EQU 0x99DC        ; (word) the source byte being looked up
M_C       EQU 0x99DE        ; cmirror: bytes a row
M_ROWS    EQU 0x99DF        ; cmirror: rows a pass
M_PASS    EQU 0x99E0        ; cmirror: passes still to go
M_ROW     EQU 0x99E1        ; cmirror: rows still to go in the pass
M_HL      EQU 0x99E2        ; (word) cmirror: the row's first byte
R_PG      EQU 0x99E4        ; crow: the first source byte's page
R_CT      EQU 0x99E5        ; (word) crow: its colours at slot 0
PEND      EQU 0x9A00        ; NPEND x (cell, new sprite or 0xFF, old sprite or 0xFF)
CBUF      EQU 0x9B00        ; a cell: 16 lines of owner, owner, screen, screen
NSPR      EQU 64            ; sprites in the pool
NCELLS    EQU 192           ; 16 x 12 cells of 16 x 16
NPEND     EQU 80            ; cell changes one commit can note (more: the rest keep their sprites until the next)
; the in-game menu
MENU_PAGE EQU 39            ; 8K page (bank 19, upper half): the menu's code, pictures and stack, at slot 4 while it is up
BACKUP_PAGE EQU 36          ; the runtime's copy of the screen (slot 6 while the menu is up)
MENU_ORG  EQU 0x8000
HOME_ART  EQU 0x9000        ; the menu's two pictures, packed as runtime.inc's draw reads them (the engine writes them)
OPTIONS_ART EQU 0x9800
M_STACK   EQU 0x9FF0
MENU_KEY_MASK EQU 0x1F      ; 1 back, 2 options, 3 4 5 the trainers
T_ENERGY  EQU 0x7CEA        ; SUB E -> NOP: a hit takes no energy (bank 5)
T_WEIGHT  EQU 0x807B        ; CP (IY+0x13) / JR C -> JR: never too heavy (bank 2: through slot 7)
T_DOORS   EQU 0x835B        ; CP (IX+0x13) / JR Z -> JR: every locked door opens (bank 2: through slot 7)

; RENTRY: the first thing a hook does (after the site's CALL / JP): A, F and R saved, two words.
        MACRO RENTRY
        push af
        ld a,r
        push af
        ENDM
; RLEAVE k: R put back so that the target instruction is fetched with the original's R (bit 7 kept), A and F
; restored. k = o - m - 6: o = the original's M1 cycles from the site to the target, m = the hook's M1 cycles
; after RLEAVE up to the target (RENTRY's ld a,r reads R0 + 4, R0 the site's fetch; ld r,a then pop bc / pop af).
        MACRO RLEAVE k
        pop af
        push bc
        ld b,a
        add a,k & 255
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ENDM

; ================================================================================== the alt ROM's low half: the work
        ORG 0x0400
lo_start:

; dmap / dunmap: the data page at slot 4 with V_MAPPED 1 / V_MAPPED 0 with page 4 back, each pair with interrupts
; off for its few instructions and IFF back as it came (LD A,I read twice: on a Z80 that accepts an interrupt at the
; end of LD A,I, P/V reads 0 with interrupts on; the interrupt is then taken before the second read). AF lost.
dmap:   ld a,i
        jp pe,.on
        ld a,i
.on:    push af
        di
        nextreg 0x54,DATA_PAGE
        ld a,1
        ld (V_MAPPED),a
        pop af
        ret po
        ei
        ret
dunmap: ld a,i
        jp pe,.on
        ld a,i
.on:    push af
        di
        xor a
        ld (V_MAPPED),a
        nextreg 0x54,4
        pop af
        ret po
        ei
        ret

; row: one composer row's owners, the data page mapped and R_DA .. R_LCLIP set. IX = the row's first screen byte
; (the screen address does not move for left-clipped bytes, so the first written byte is there), C = the entry C, D =
; the last byte's keep mask (d8 OR the right edge's mask). The row's bytes have indices s .. s + n - 1 from its first
; index s = C - n - r (r: the right clip's skipped bytes when there is no last byte); the first k of them (the left
; clip) are not written; the last byte, when there is one, has index s + n. Every register lost but IX, IY.
row:    ld a,c
        ld (R_C),a
        ld a,d
        ld (R_DL),a
        exx
        ld d,a                          ; D' = the last byte's keep mask
        exx
        ld bc,0x243B                    ; the animate flag (NR $7F)
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        and 1
        neg                             ; 0xFF when animate
        exx
        ld c,a                          ; C' = the animate mask
        exx
        ld a,(ROW_N)
        ld (R_N),a
        ld a,(R_LCLIP)                  ; k: the bytes the left clip leaves unwritten
        or a
        ld a,0
        jr nz,.k
        ld a,(LCLIP)
        dec a                           ; (LCLIP) - 1
        ld b,a
        ld a,(R_N)
        dec a                           ; n - 1 (n = 256: 255)
        cp b
        ld a,b
        jr nc,.k                        ; k < n
        ld a,(R_N)                      ; every byte unwritten
.k:     ld (R_K),a
        ld (R_K0),a
        ld a,(R_LAST)                   ; r: the bytes the right clip skips (no last byte)
        or a
        ld b,0
        jr nz,.r
        ld a,(RCLIP)
        dec a
        ld b,a
.r:     ld a,b
        ld (R_R),a
        ld a,(R_C)
        sub b
        ld hl,R_N
        sub (hl)
        ld c,a                          ; C = the row's first index
        ld (R_S),a
        ld a,(R_DA)
        sub 1
        sbc a,a
        exx
        ld e,a                          ; E' = 0xFF when the da / db pass is on
        ld a,(R_N)
        ld b,a                          ; B' = n (0 = 256, as the game's DJNZ)
        exx
        ld a,ixh
        add a,0x40
        ld d,a
        ld e,ixl                        ; DE = the first written byte's owner byte (OWN + the screen offset)
.byte:  ld a,(R_K)
        or a
        jr z,.w
        dec a                           ; left-clipped: not written, the address does not move
        ld (R_K),a
        jr .nx
.w:     ld b,TAB
        ld a,(bc)                       ; d8
        call obyte
        inc e
.nx:    inc c
        exx
        dec b
        exx
        jr nz,.byte
        ld a,(R_LAST)
        or a
        jr z,.done                      ; no last byte
        ld a,(R_DAL)                    ; the last byte's own da / db switch
        sub 1
        sbc a,a
        exx
        ld e,a
        ld a,d                          ; its keep mask
        exx
        call obyte                      ; index C = the first index + n
        inc e
.done:  ld a,ixl
        cp e
        ret z                           ; nothing written (every byte left-clipped, no last byte)
        jp mark

; obyte: one composer byte into the owner plane. A = d8, C = its table index, DE = its owner byte; C' = 0xFF when the
; object is animate (else 0), E' = 0xFF when the da / db pass is on. A, B, H, L lost.
obyte:  cpl
        ld l,a                          ; L = the written bits (not d8)
        or a
        ret z
        ld b,TAB+1
        ld a,(bc)
        ld h,a                          ; H = d9 (background)
        inc b
        ld a,(bc)
        and h                           ; da AND d9: fixed pixels, owned when the pass is on
        exx
        and e
        exx
        ld b,a
        ld a,h
        cpl
        or b
        and l                           ; owned = written AND (not d9 OR (d9 AND da AND pass))
        exx
        and c                           ; an animate object's
        exx
        ld h,a
        ld a,l
        cpl
        ld b,a                          ; the kept bits
        ld a,(de)
        and b
        or h
        ld (de),a
        ret

; mark: the cells a row touched. IX = the row's first written screen byte, E = the low byte after its last owner byte
; (the composer steps with INC L, and so does the owner byte: the low byte wraps within its page). A row that runs past
; column 31 goes on at column 0 of the next character row (or of the page's first one): its first cells to the end of
; their cell row, then the last byte's cell row from column 0. A, B, C, D, E, H, L lost.
mark:   ld a,ixh
        and 0x18
        rrca
        ld c,a                          ; C = the third x 4
        ld a,ixl
        rlca
        rlca
        and 3
        or c
        rlca
        rlca
        rlca
        rlca
        ld d,a                          ; D = the first byte's cell row x 16
        ld a,ixl
        and 31
        srl a
        or d
        ld l,a                          ; L = the first cell
        ld a,e
        dec a
        ld e,a                          ; E = the last byte's low byte
        rlca
        rlca
        and 3
        or c
        rlca
        rlca
        rlca
        rlca
        ld c,a                          ; C = the last byte's cell row x 16
        ld a,e
        and 31
        srl a
        or c
        ld e,a                          ; E = the last cell
        ld h,HIGH DIRTY
        ld a,c
        cp d
        jr nz,.two                      ; another cell row
        ld a,e
        sub l
        jr c,.two                       ; the same cell row, wrapped to its left
        inc a
        ld b,a
.m:     ld (hl),1
        inc l
        djnz .m
        ret
.two:   ld a,d
        or 15
        sub l
        inc a
        ld b,a
.m1:    ld (hl),1
        inc l
        djnz .m1
        ld l,c                          ; the last byte's cell row, column 0
        ld a,e
        sub c
        inc a
        ld b,a
.neg_wrap:
.m2:    ld (hl),1
        inc l
        djnz .m2
        ret

; scan: every marked cell looked at (cell), its flag cleared; then commit. Every register lost but IX, IY.
scan:   xor a
        ld (V_NPEND),a
        ld hl,DIRTY
        ld d,0                          ; the cell row
.r:     ld e,0
.c:     ld a,(hl)
        or a
        jr z,.n
        ld (hl),0
        push hl
        push de
        call cell
        pop de
        pop hl
.n:     inc hl
        inc e
        ld a,e
        cp 16
        jr nz,.c
        inc d
        ld a,d
        cp 12
        jr nz,.r
        jp commit

; cell: D = cell row (0-11), E = cell column (0-15). The cell's 16 lines of owners and screen bytes are read into
; CBUF. With an owner bit: a pattern is made in a sprite from the pool (in the cell's own when the pool is empty)
; and (cell, new, old) is noted. With none: (cell, none, old) when the cell had a sprite.
cell:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        add a,e
        ld (C_IDX),a
        ld a,d
        and 0x0C
        add a,a
        or 0x80                         ; H: the owner plane's third (OWN = 0x8000)
        ld h,a
        ld a,d
        and 3
        rrca
        rrca
        ld l,a
        ld a,e
        add a,a
        or l
        ld l,a                          ; the cell's first line in the plane
        ld ix,CBUF
        ld c,0                          ; every owner byte ORed
        ld a,2
.half:  ld (C_HALF),a
        ld b,8
.row:   ld a,(hl)
        ld (ix+0),a
        or c
        ld c,a
        inc l
        ld a,(hl)
        ld (ix+1),a
        or c
        ld c,a
        res 7,h
        set 6,h                         ; the screen itself (0x4000 + the same offset)
        ld a,(hl)
        ld (ix+3),a
        dec l
        ld a,(hl)
        ld (ix+2),a
        res 6,h
        set 7,h
        inc h
        ld de,4
        add ix,de
        djnz .row
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        jr nc,.k
        ld a,h
        add a,8
        ld h,a
.k:     ld a,(C_HALF)
        dec a
        jr nz,.half
        ld a,(C_IDX)
        ld e,a
        ld d,0
        ld hl,CELLSPR
        add hl,de
        ld b,(hl)                       ; B = the cell's sprite now, or 0xFF
        ld a,(V_NPEND)
        cp NPEND
.neg_full:
        ret nc                          ; no room to note a change: the cell keeps its sprite (a unit case)
        ld a,c
        or a
        jr nz,.own
        ld a,b
        cp 0xFF
        ret z
        ld c,0xFF                       ; no figure pixel left here
        jr .note
.own:   ld a,(V_NFREE)
        or a
        jr nz,.pool
        ld a,b                          ; the pool is empty: the cell's own sprite again, or none (the screen shows it)
        cp 0xFF
        ret z
        ld c,b
        ld b,0xFF
        jr .make
.pool:  dec a
        ld (V_NFREE),a
        ld e,a
        ld d,0
        ld hl,FREE
        add hl,de
        ld c,(hl)                       ; C = the new sprite
.make:  push bc
        ld a,c
        call pat8
        pop bc
.note:  ld a,(V_NPEND)
        ld e,a
        inc a
        ld (V_NPEND),a
        ld d,0
        ld hl,PEND
        add hl,de
        add hl,de
        add hl,de
        ld a,(C_IDX)
        ld (hl),a
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        ret

; commit: the noted cells' sprites, all attribute writes together
commit: ld a,(V_NPEND)
        or a
        ret z
        ld b,a
        ld hl,PEND
.s:     ld e,(hl)                       ; the cell
        inc hl
        ld a,(hl)                       ; its new sprite, or none
        inc hl
        inc hl
        push hl
        push bc
        ld d,0
        ld hl,CELLSPR
        add hl,de
        ld (hl),a
        cp 0xFF
        call nz,show
        pop bc
        pop hl
        djnz .s
        ld a,(V_NPEND)
        ld b,a
        ld hl,PEND
.h:     inc hl
        inc hl
        ld a,(hl)                       ; the sprite it had
        inc hl
        cp 0xFF
        jr z,.n
.neg_free:
        nextreg 0x34,a
        nextreg 0x38,0
        push hl
        push bc
        ld e,a
        ld a,(V_NFREE)
        ld c,a
        ld b,0
        inc a
        ld (V_NFREE),a
        ld hl,FREE
        add hl,bc
        ld (hl),e
        pop bc
        pop hl
.n:     djnz .h
        ret

; show: A = the sprite, E = the cell: its five attribute bytes
show:   ld d,a
        ld bc,0x303B
        out (c),a
        ld c,0x57
        ld a,e
        and 15
        ld h,a                          ; cell column
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        out (c),a                       ; x, low 8 bits
        ld a,e
        and 0xF0
        add a,32
        out (c),a                       ; y
        ld a,h
        cp 14
        ld a,0
        jr c,.x8
        inc a                           ; x is 256 or more
.x8:    out (c),a
        ld a,d
        or 0xC0                         ; shown, a fifth byte follows, pattern = the sprite
.neg_show:
        out (c),a
        xor a                           ; an 8-bit pattern
        out (c),a
        ret

; hide_all: every sprite of the pool hidden and given back, the owner plane and the marks cleared. Data page mapped.
hide_all:
        xor a
.h:
.neg_hide:
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp NSPR
        jr nz,.h
        ld hl,CELLSPR
        ld b,NCELLS
.c:     ld (hl),0xFF
        inc hl
        djnz .c
        ld hl,FREE
        xor a
.f:     ld (hl),a
        inc hl
        inc a
        cp NSPR
        jr nz,.f
        ld (V_NFREE),a
        ld hl,OWN                       ; the plane and the marks (OWN .. DIRTY + NCELLS)
        ld de,OWN + 1
        ld bc,DIRTY + NCELLS - OWN - 1
        ld (hl),0
        ldir
        ret

; palette: sprite palette entries 1 (paper) and 2 (ink) from the room's attribute, when it changed. Data page mapped.
palette:
        ld a,(ROOM_ATTR)
        ld hl,V_ATTR
        cp (hl)
        ret z
        ld (hl),a
        ld b,a
        nextreg 0x43,0x20               ; the sprites' first palette, auto-increment
        nextreg 0x40,1
        rrca
        rrca
        rrca
        and 7
        call rgb
        nextreg 0x41,a                  ; 1: paper
        ld a,b
        and 7
        call rgb
        nextreg 0x41,a                  ; 2: ink
        nextreg 0x43,0x00
        ret
; A = colour 0-7, B = the attribute (bit 6 BRIGHT) -> A = its RGB332. H, L, D, E lost.
rgb:    bit 6,b
        jr z,.n
        add a,8
.n:     ld e,a
        ld d,0
        ld hl,rgbtab
        add hl,de
        ld a,(hl)
        ret
rgbtab: db 0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6
        db 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF

; pace: wait until PACE_K interrupts have been counted since the last update (h_pg6's TICK), then zero the count.
; HALTs between checks, at most 8; interrupts off: no wait. Its slot 4 reads hold interrupts off (V_MAPPED stays 0:
; no hook is under it). AF, B lost.
pace:   ld a,i                          ; P/V = IFF2, read twice (the LD A,I quirk: dmap)
        jp pe,.on
        ld a,i
.on:    push af
        jp po,.go                       ; interrupts off at the site: no wait
        ld b,8                          ; at most 8 frames
.w:     di
        nextreg 0x54,DATA_PAGE
        ld a,(TICK)
        nextreg 0x54,4
        ei
        cp PACE_K
        jr nc,.go
.neg_halt:
        halt                            ; to the next interrupt (h_pg6 counts it)
        djnz .w
.go:    di
        nextreg 0x54,DATA_PAGE
.neg_zero:
        xor a
        ld (TICK),a
        nextreg 0x54,4
        pop af
        ret po                          ; IFF back as it came
        ei
        ret

lo_end:
        ASSERT lo_end <= 0x2000
        SAVEBIN "fairlight2_lo.bin", lo_start, lo_end - lo_start

; ================================================================================== slot 1's colour code (0x2300 up)
; Runs in slot 1 and maps the colour table / plane pages at slot 0 (nothing else reads slot 0 while a hook runs);
; slot 0 is back to the ROM (255) before each routine returns.
        ORG 0x2300
mid_start:

; tpage: HL = a source address -> A = its colour table page (0: none), DE = its first colour's address at slot 0
; ((HL & 0x3FF) * 8). 0x8000-0x9FFF: region 0; 0xE000-0xFFFF: region 1 with bank 0 at 0xC000 (R_M6 = page 0), 2 with
; bank 1 (page 2); elsewhere none. BC, HL kept.
tpage:  ld a,h
        cp 0x80
        jr c,.none
        cp 0xA0
        jr c,.r0
        cp 0xE0
        jr c,.none
        ld a,(R_M6)
        or a
        ld d,CT_PAGE + 8
        jr z,.reg
        cp 2
        ld d,CT_PAGE + 16
        jr z,.reg
.none:  xor a
        ret
.r0:    ld d,CT_PAGE
.reg:   ld a,h
        rrca
        rrca
        and 7
        add a,d
        push af
        ld a,h
        and 3
        ld d,a
        ld e,l
        sla e
        rl d
        sla e
        rl d
        sla e
        rl d
        pop af
        ret

; zero8: 8 zeros from HL, HL after them. A, B lost.
zero8:  xor a
        ld b,8
.z:     ld (hl),a
        inc hl
        djnz .z
        ret

; m6: R_M6 = NR $56 (the page at 0xC000). A, B, C lost.
m6:     ld bc,0x243B
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (R_M6),a
        ret

; crow: after row, the colours of the pixels it gave an animate object, into the colour plane. Data page at slot 4;
; IX = the row's first written screen byte; R_IX, R_SH, and row's R_N, R_K0, R_R, R_S, R_LAST, R_DL. The row's W = n +
; r source bytes are R_IX - W on; written byte j (k <= j < n; the last byte j = n) has index R_S + j and its pixel p
; the colour of source pixel 8j + p - s (CB + 8 + 8j + p - s: CB's first 8 bytes are always 0, 8 zeros follow the
; colours). Every register lost but IY (h_row puts IX back).
crow:   ld bc,0x243B
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        rrca
        ret nc                          ; a still object: no owner bits, no colours
        ld a,(R_N)
        or a
        ret z                           ; n = 256: no colour (a unit case)
        ld hl,R_R
        add a,(hl)
        ret c
        cp CW_MAX + 1
        ret nc                          ; W > CW_MAX: no colour (a unit case)
        ld (R_W),a
        call m6
        ld hl,(R_IX)
        ld a,(R_W)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (R_SRC),hl                   ; the row's first source byte
        call tpage                      ; its page (HL kept)
        or a
        jr z,.each
        ld (R_PG),a
        ld (R_CT),de                    ; its colours at slot 0
        ld a,(R_W)
        dec a
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        call tpage                      ; the last source byte's
        ld hl,R_PG
        cp (hl)
        jr nz,.each                     ; another page (or none): a byte at a time
        nextreg 0x50,a
        ld hl,(R_CT)
        ld de,CB + 8
        ld a,(R_W)
        ld c,a
        ld b,0
        sla c
        rl b
        sla c
        rl b
        sla c
        rl b                            ; 8W
        ldir
        ex de,hl
        jr .tail
.each:  ld hl,CB + 8
        ld a,(R_W)
        ld b,a
.src:   push bc
        push hl
        ld hl,(R_SRC)
        call tpage
        inc hl
        ld (R_SRC),hl
        pop hl
        or a
        jr z,.nz
        nextreg 0x50,a
        ex de,hl
        ld bc,8
        ldir
        ex de,hl
        jr .nx
.nz:    call zero8
.nx:    pop bc
        djnz .src
.tail:  call zero8                      ; 8 zeros after the colours
        ld a,(R_K0)
        ld b,a                          ; k
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,CB + 8
        add hl,de
        ld a,(R_SH)
        ld e,a
        ld d,0
        or a
        sbc hl,de                       ; HL = CB + 8 + 8k - s: the first written byte's colours
        ld a,(R_S)
        add a,b
        ld c,a                          ; C = its index
        ld a,(R_N)
        sub b
        ld b,a                          ; B = n - k written row bytes
        ld a,ixh
        add a,0x40
        ld d,a
        ld e,ixl                        ; DE = the first written byte's owner byte
        call paddr                      ; IX = its colours in the plane, the plane's page at slot 0
        ld a,b
        or a
        jr z,.last
.byte:  push bc
        ld b,TAB
        ld a,(bc)                       ; d8: the kept pixels
        call cput
        call pnext
        pop bc
        inc c
        djnz .byte
.last:  ld a,(R_LAST)
        or a
        jr z,.done
        ld a,(R_DL)                     ; the last byte's keep mask
        call cput
.done:  nextreg 0x50,255
        ret

; cput: A = a written byte's keep mask, DE = its owner byte (row has just set the written pixels' owner bits), HL = its
; 8 colours, IX = theirs in the plane (mapped): the owned pixels' colours there; HL += 8. DE, IX kept; A, B, C lost.
cput:   cpl
        ex de,hl
        and (hl)
        ex de,hl
        jr z,.none
        push de
        ld e,ixl
        ld d,ixh
        inc a
        jr nz,.part
.neg_col:
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        pop de
        ret
.part:  dec a
        ld c,a
        ld b,8
.px:    sla c
        jr nc,.n
        ld a,(hl)
        ld (de),a
.n:     inc hl
        inc e
        djnz .px
        pop de
        ret
.none:  ld bc,8
        add hl,bc
        ret

; paddr: DE = an owner byte (OWN + screen offset) -> IX = its 8 pixels' colours in the plane (slot 0), the plane's
; page mapped: page SC_PAGE + the third * 2 + y5, address (y4 * 16 + column / 2) * 256 + (y3 * 8 + y2 y1 y0) * 16 +
; (column & 1) * 8. A lost.
paddr:  ld a,d
        and 0x18
        rrca
        rrca
        bit 7,e
        jr z,.p
        inc a
.p:     add a,SC_PAGE
        nextreg 0x50,a
        ld a,d
        and 7
        swapnib
        bit 5,e
        jr z,.l1
        or 0x80
.l1:    bit 0,e
        jr z,.l2
        or 0x08
.l2:    ld ixl,a
        ld a,e
        and 31
        srl a
        bit 6,e
        jr z,.h1
        or 0x10
.h1:    ld ixh,a
        ret

; pnext: DE and IX to the next written byte (the composer's INC L: E only); past column 31 the next character row
; (paddr again). A lost.
pnext:  inc e
        ld a,e
        and 31
        jr z,paddr
        rrca
        jr nc,.even
        ld a,ixl                        ; odd column: the cell's right byte
        add a,8
        ld ixl,a
        ret
.even:  ld a,ixl                        ; even: the next cell's left byte
        sub 8
        ld ixl,a
        inc ixh
        ret

; pat8: A = the sprite: its 8-bit pattern from CBUF's owners and the cell's colours (C_IDX): an owned pixel its colour
; (0, no colour: transparent, the screen's own pixel shows, as the sprite build's 1 / 2 would), others 0. IX lost.
pat8:   ld bc,0x303B
        out (c),a
        ld a,(C_IDX)
        ld e,a
        rlca
        rlca
        rlca
        and 7                           ; the cell row / 2
        add a,SC_PAGE
        nextreg 0x50,a
        ld a,e
        and 0x1F
        ld h,a
        ld l,0                          ; HL = the cell's 256 colours (slot 0)
        ld ix,CBUF
        ld c,0x5B
        ld e,16
.line:  ld d,(ix+0)
        call .eight
        ld d,(ix+1)
        call .eight
        ld a,ixl
        add a,4
        ld ixl,a
        dec e
        jr nz,.line
        nextreg 0x50,255
        ret
; D = 8 pixels' owner bits, HL = their colours, C = the pattern port: 8 pattern bytes; HL += 8. A, B lost.
.eight: ld a,d
        inc a
        jr z,.all
        dec a
        jr z,.none
        ld b,8
.px:    xor a
        sla d
        jr nc,.o
.neg_pc:
        ld a,(hl)
.o:     out (c),a
        inc l
        djnz .px
        ret
.all:   ld b,8
        otir
        ret
.none:  out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        ld a,l
        add a,8
        ld l,a
        ret

; cmirror: HL = the graphic set, C = bytes a row, D = rows a pass (0 = 256), E = passes (0 = 256); data page at slot
; 4: each row's 8 x C colours reversed, as the game reverses its bytes. The passes alternate picture and mask (a
; graphic is its picture rows then its mask rows) and a mask byte has no colours: only the even passes are done (the
; verifier mirrors every pass and compares the whole table). Every register lost but IX, IY.
cmirror:
        ld a,c
        or a
        ret z                           ; C = 0 (the game's 256): no colour (a unit case)
        cp CW_MAX + 1
        ret nc
        ld (M_C),a
        ld a,d
        ld (M_ROWS),a
        ld a,e
        ld (M_PASS),a
        ld (M_HL),hl
        call m6
.pass:  ld a,(M_ROWS)
        ld (M_ROW),a
.row:   call crev
        ld hl,M_ROW
        dec (hl)
        jr nz,.row
        ld hl,M_PASS
        dec (hl)
        jr z,.done
        ld a,(M_ROWS)                   ; the mask pass: passed over
        ld b,a
.skip:  ld hl,(M_HL)
        ld a,(M_C)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld (M_HL),hl
        djnz .skip
        ld hl,M_PASS
        dec (hl)
        jr nz,.pass
.done:  nextreg 0x50,255
        ret

; crev: the row of M_C bytes at M_HL: its colours end for end; M_HL to the next row. In place when the row's first and
; last bytes have the same page; else through CB, a byte at a time. A, B, C, D, E, H, L lost.
crev:   ld hl,(M_HL)
        ld (R_SRC),hl
        ld a,(M_C)
        ld c,a
        ld b,0
        add hl,bc
        ld (M_HL),hl
        dec hl
        call tpage                      ; the row's last byte
        or a
        jr z,.slow
        ld b,a
        push de
        ld hl,(R_SRC)
        call tpage                      ; its first
        pop hl
        cp b
        jr nz,.slow
        nextreg 0x50,a
        ld bc,7
        add hl,bc                       ; HL = the row's last colour, DE = its first
        ld a,(M_C)
        add a,a
        add a,a
        ld b,a                          ; 4C pairs
.sw:    ld a,(de)
        ld c,(hl)
        ld (hl),a
        ld a,c
.neg_mirror:
        ld (de),a
        inc de
        dec hl
        djnz .sw
        ret
.slow:  ld a,(M_C)
        ld b,a
        ld hl,CB2
.c1:    push bc
        push hl
        ld hl,(R_SRC)
        call tpage
        inc hl
        ld (R_SRC),hl
        pop hl
        or a
        jr z,.z1
        nextreg 0x50,a
        ex de,hl
        ld bc,8
        ldir
        ex de,hl
        jr .n1
.z1:    call zero8
.n1:    pop bc
        djnz .c1
        dec hl
        ld (R_CBP),hl                   ; CB's last colour
        ld hl,(M_HL)
        ld a,(M_C)
        ld c,a
        ld b,0
        or a
        sbc hl,bc
        ld (R_SRC),hl                   ; the row's first byte again
        ld b,a
.c2:    push bc
        ld hl,(R_SRC)
        call tpage
        inc hl
        ld (R_SRC),hl
        ld hl,(R_CBP)
        or a
        jr z,.s2
        nextreg 0x50,a
        ld b,8
.w2:    ld a,(hl)
        ld (de),a
        dec hl
        inc de
        djnz .w2
        jr .n2
.s2:    ld bc,-8
        add hl,bc
.n2:    ld (R_CBP),hl
        pop bc
        djnz .c2
        ret

mid_end:
        ASSERT mid_end <= 0x3860
        SAVEBIN "fairlight2_mid.bin", mid_start, mid_end - mid_start

; ================================================================================== the alt ROM's spare area: the hooks
        ORG 0x386E
rom_start:

; ------------------------------------------------------------------------------------------- the row's owners
; In: SP -> 0x8FA4, row start; C = the index after the row, D = the last byte's keep mask.
h_row:  RENTRY
        push bc
        push de
        push hl
        push ix
        exx
        push bc
        push de
        push hl
        exx
        HLIB_SPEED_IN_SP                ; one word on the stack until HLIB_SPEED_OUT_SP
        ld a,(JR_DA)                    ; the composer's switches, in slot 4: read before the data page goes there
        ld l,a
        ld a,(JR_DAL)
        ld h,a
        push hl
        ld a,(JR_LAST)
        ld l,a
        ld a,(JR_LCLIP)
        ld h,a
        push hl
        ld a,(JR_SHIFT)                 ; the shift's JR, in slot 4 too
        push af
        call dmap
        pop af
        ld b,a
        ld a,7
        sub b
        ld (R_SH),a                     ; s = 7 - the JR's offset
        pop hl
        ld (R_LAST),hl                  ; R_LAST, R_LCLIP
        pop hl
        ld (R_DA),hl                    ; R_DA, R_DAL
        ld hl,8                         ; the composer's IX (pushed 5th): the source after the row
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (R_IX),hl
        ld hl,22                        ; the row start: 9 words saved, the speed word, 0x8FA4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix                          ; IX = the row's first screen byte
        ld hl,13                        ; the entry D (DE at 12), then C (BC at 14)
        add hl,sp
        ld d,(hl)
        inc hl
        ld c,(hl)
        call row
        call crow                       ; the colours of the pixels it owned
        call dunmap
        HLIB_SPEED_OUT_SP
        exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        pop hl
        pop de
        pop bc
        RLEAVE -8                       ; o = 3 (POP HL / INC C / INC H), m = 5 (below)
        pop hl                          ; 0x8FA4
        ex (sp),hl                      ; HL = the row start, 0x8FA4 the return
        inc c
        inc h                           ; the flags of the original INC H (carry kept from entry)
        ret

; ------------------------------------------------------------------------------------------- once an update
; 0x8A4E LD HL,0x9D90 (the object loop's start): 28 MHz; the marked cells as sprites; G and H: the in-game menu; the
; wait to PACE_K frames an update.
h_commit:
        RENTRY
        nextreg 0x07,3                  ; 28 MHz (the update and this; h_slow and h_snd set 3.5 MHz)
        push bc
        push de
        push hl
        push ix
        call dmap
        call scan
        call palette
        call dunmap
        pause_chord .k                  ; G and H: the in-game menu
.neg_pz: call pz_enter
.k:     call pace
        pop ix
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2 (R is set from RENTRY's: the menu cannot change it)
        ld hl,0x9D90
        jp 0x8A51

; The plain build's hook at the same site: 28 MHz and the pace only (no sprites, no menu).
h_pace: RENTRY
        nextreg 0x07,3
        push bc
        call pace
        pop bc
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2
        ld hl,0x9D90
        jp 0x8A51

; pz_enter: interrupts off; the menu page in slot 4 with its own stack; the menu; page 4 back; interrupts as they
; were. AF, BC, DE, HL lost (the caller keeps them); the rest kept by pz_menu.
pz_enter:
        HLIB_IFF_DI                     ; P/V = the game's IFF (read twice when it reads off), then DI
        push af
        nextreg 0x54,MENU_PAGE
        ld (m_sp),sp
        ld sp,M_STACK
        call pz_menu
        ld sp,(m_sp)
        nextreg 0x54,4
        pop af
        HLIB_IFF_EI
        ret

; ------------------------------------------------------------------------------------------- room build, pictures
; 0x6A2F LD (IY+0x7E),B: a window block copy (the room build's copy of the back buffer to the screen, every one in
; the recordings): every sprite hidden, the plane cleared.
h_clear:
        RENTRY
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call dmap
        call hide_all
        call dunmap
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 2 (LD (IY+d),B), m = 3
        ld (iy+0x7E),b
        jp 0x6A32

; ------------------------------------------------------------------------------------------- the animate flag
; 0x8A98 LD DE,0x7BD4: the region pass (callers 0x8304, 0x80B3, 0x858F with HL = the record whose region is redrawn:
; its first 12 bytes become the region, the objects overlapping it are merged in, then 0x8B19 sends it to the
; composer). Animate: the owner's byte 14 (its behaviour and state) is not 0.
h_pass: RENTRY
        push hl
        ld de,14
        add hl,de
        ld a,(hl)
        pop hl
        or a
        jr z,.z
        ld a,1
.z:     nextreg 0x7F,a
        RLEAVE -7                       ; o = 1 (LD DE,nn), m = 2
        ld de,0x7BD4
        jp 0x8A9B

; ------------------------------------------------------------------------------------------- the mirror
; 0x7C82 LD A,(IX+14) (the in-place mirror's entry; IX = the object's record, in slot 4; E bit 5 = the facing wanted):
; the game mirrors when (IX+14) bit 5, flipped when E bit 5 is 0, is 0 (0x7C85-0x7C8D); then from 0x7C8E HL = the
; graphic set, C = bytes a row, C' = passes, (IX+3) = rows a pass. The colour table is mirrored the same way first.
; (The site cannot be 0x7C8E: the pass loop jumps back to 0x7C8F.)
h_mirror:
        RENTRY
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(ix+14)                    ; the facing test, as the game's (records in slot 4: before dmap)
        bit 5,e
        jr nz,.t
        xor 0x20
.t:     bit 5,a
        jr nz,.no                       ; the game returns: nothing turns
        ld hl,6
        add hl,sp
        ld c,(hl)                       ; C: bytes a row (the entry BC, under the speed word, HL and DE: the speed
        exx                             ; macro takes BC)
        ld a,c                          ; C': passes (0 = 256, as the game's loop)
        exx
        ld e,a
        ld d,(ix+3)                     ; rows a pass
        ld hl,2
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                          ; HL: the graphic set (the entry HL)
        call dmap
        call cmirror
        call dunmap
.no:    HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 2 (LD A,(IX+d)), m = 3
        ld a,(ix+14)
        jp MIRROR + 3

; ------------------------------------------------------------------------------------------- paging
; PGOUT: A to port 0x7FFD; A, BC and the flags kept. 5 M1 cycles.
        MACRO PGOUT
        push bc
        ld bc,0x7FFD
        out (c),a
        pop bc
        ENDM
; Each hook does the site's work (the LDs and PGOUT, w M1s) before RENTRY, so RENTRY reads R0 + 4 + w:
; k = o - m - 6 - w (o: the original's instructions to the target, m: the hook's after RLEAVE).
; The handler's first paging write, and the frame tick: TICK in the data page, which stays at slot 4 when the
; interrupted hook had it there (V_MAPPED), else page 4 goes back.
h_pg6:  ld a,0x13
        PGOUT
        RENTRY
        nextreg 0x54,DATA_PAGE
        ld a,(TICK)
        inc a
        jr z,.sat                       ; saturates at 255
        ld (TICK),a
.sat:   ld a,(V_MAPPED)
        or a
        jr nz,.keep
        nextreg 0x54,4
.keep:  RLEAVE -11                      ; o = 2, m = 1, w = 6
        jp 0xBF06
h_pg7:  ld a,(0xBFFF)
        PGOUT
        RENTRY
        RLEAVE -11                      ; o = 2, m = 1, w = 6
        jp 0xBF0E
h_pg3:  ld a,0x13
        PGOUT
        RENTRY
        RLEAVE -11                      ; o = 2, m = 1, w = 6
        jp 0xBF2A
; bank 4's picture routines (0xBF43 / 0xBF47 / 0xBF4B; the end of part 1's in the recording): every sprite hidden
h_pg4:  ld a,0x14
        ld (0xBFFF),a
        PGOUT
        RENTRY
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call dmap
        call hide_all
        call dunmap
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        RLEAVE -11                      ; o = 3, m = 1, w = 7
        jp 0xBF5B
h_pg5:  ld (0xBFFF),a
        PGOUT
        RENTRY
        RLEAVE -11                      ; o = 2, m = 1, w = 6
        jp 0xBF6A
h_pg8:  PGOUT
        RENTRY
        RLEAVE -11                      ; o = 3 (OUT, LD IX,nn), m = 3, w = 5
        ld ix,0x4000
        jp 0xBFA1

; ------------------------------------------------------------------------------------------- speed
; 0x70CB POP IX / LD IY,0xC000: a machine call (the in-room loop 0x7BF2 among them) returns to the script: 3.5 MHz,
; the script's own pace (its room builds, messages and pictures as the original).
h_slow: RENTRY
        nextreg 0x07,0
        RLEAVE -7                       ; o = 4 (POP IX, LD IY,nn), m = 5
        pop ix
        ld iy,0xC000
        jp 0x70D1
; 0x67C8 CALL 0x03B6: the script's beep (the ROM's BEEPER, timed by its own loops): 3.5 MHz. The rest of the
; update, if one is under way, runs at 3.5 MHz too; the next h_commit sets 28 MHz again.
h_snd:  RENTRY
        nextreg 0x07,0
        RLEAVE -6                       ; o = 1 (CALL), m = 1
        jp 0x03B6

rom_code_end:
        ASSERT rom_code_end <= 0x3CEC   ; + the converter's 20-byte register block, below 0x3D00
rom_end EQU 0x3D00
        SAVEBIN "fairlight2_rom.bin", rom_start, rom_code_end - rom_start

; ================================================================================== the menu page (MENU_PAGE at slot 4)
        ORG MENU_ORG
menu_start:
; pz_menu: IX, IY, the alternate set, the NextReg selection and the byte the runtime borrows (controller_page: the
; game's IM 2 table here, unused with interrupts off) kept; the menu.
pz_menu:
        push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        ld bc,0x243B
        in a,(c)
        push af
        ld hl,controller_page
        ld a,(hl)
        push af
        ld (hl),0
        call menu
        pop af
        ld (controller_page),a
        pop af
        ld bc,0x243B
        out (c),a
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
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
.v:     ld bc,0xFFFD
        out (c),d
        in a,(c)
        ld (hl),a
        inc hl
        ld b,0xBF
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
.v:     ld bc,0xFFFD
        out (c),d
        ld a,(hl)
        inc hl
        ld b,0xBF
        out (c),a
        inc d
        ld a,d
        cp 11
        jr nz,.v
        ret

; t_on / t_off: the trainers' bytes reachable: page 4 (bank 2's first half, under the menu page at slot 4) at slot 7
; while they are read or written, slot 7's page put back after. t_addr: IX's trainer's address as reached then (HL).
t_on:   ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (m_s7),a
        nextreg 0x57,4
        ret
t_off:  ld a,(m_s7)
        nextreg 0x57,a
        ret
t_addr: ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        and 0xE0
        cp 0x80
        ret nz                          ; not in slot 4: as it is
        ld a,h
        add a,0x60                      ; 0x8000-0x9FFF -> 0xE000-0xFFFF
        ld h,a
        ret

; pz_show: each trainer's ON / OFF on its Options row (8, 11, 14; column 25): ON when its byte is the trainer's
pz_show:
        call t_on
        ld ix,trainers
        ld de,0x5800+32*8+25
.n:     ld a,(ix+0)
        or (ix+1)
        jp z,t_off
        call t_addr
        ld a,(hl)                       ; the game's byte now
        cp (ix+2)
        ld a,1
        jr z,.on
        xor a
.on:    push de
        call state
        pop de
        ld hl,32*3
        add hl,de
        ex de,hl
        ld bc,4
        add ix,bc
        jr .n

; pz_keys: 3, 4 or 5 switches its trainer between the trainer's byte and the game's own
pz_keys:
        ld a,0xF7
        in a,(0xFE)
        ld ix,trainers
        bit 2,a                         ; 3
        jr z,.flip
        ld ix,trainers+4
        bit 3,a                         ; 4
        jr z,.flip
        ld ix,trainers+8
        bit 4,a                         ; 5
        ret nz
.flip:  call t_on
        call t_addr
        ld a,(hl)
        cp (ix+2)
        ld a,(ix+2)                     ; off: the trainer's
        jr nz,.set
        ld a,(ix+3)                     ; on: the game's own back
.set:   ld (hl),a
        call t_off
        call pz_show
        jp release

; address, the trainer's value, the game's value; 0 ends
trainers:
        dw T_ENERGY
        db 0x00,0x93
        dw T_WEIGHT
        db 0x18,0x38
        dw T_DOORS
        db 0x18,0x28
        dw 0

home_art EQU HOME_ART
options_art EQU OPTIONS_ART
; the shared menu's colours, as the other games with it have them (RGB333 pairs)
menu_palette: db 0x00,0x00, 0x00,0x01, 0x24,0x01, 0x45,0x01, 0x69,0x00, 0xFA,0x00, 0x2F,0x01, 0xFF,0x01
m_sp:   dw 0
m_ay:   ds 3
m_s7:   db 0
        INCLUDE "pause/runtime.inc"
menu_end:
        ASSERT menu_end <= HOME_ART
        SAVEBIN "fairlight2_menu.bin", menu_start, menu_end - menu_start

; ------------------------------------------------------------------------------------------- setup
; Called once by the converter's stub (setup_call), slot 7 = its page 21: sprites shown over the ULA (NR $15 = 1:
; sprites, Layer 2, ULA; not over the border), 4-bit transparency index 0, every sprite hidden, the flag 0.
        ORG 0xD000
setup:  nextreg 0x15,0x01
        nextreg 0x4B,0x00
        nextreg 0x7F,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20               ; the painted palette: sprite palette 0, entries PAL_FIRST up (pal9, after this
        nextreg 0x40,PAL_FIRST          ; code: a count, then the Next's two bytes for each colour)
        ld hl,pal9
        ld b,(hl)
        inc hl
        ld a,b
        or a
        jr z,.e
.pl:    ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .pl
.e:     nextreg 0x43,0x00
        ret
setup_end:
pal9:
        SAVEBIN "fairlight2_setup.bin", setup, setup_end - setup

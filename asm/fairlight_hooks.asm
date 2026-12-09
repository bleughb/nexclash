; Fairlight (The Edge, 1985; 128K release) - engine 'fairlight': the moving characters as hardware sprites.
; Design: games/fairlight.md "## Hardware-sprite rework" (owner, 2026-12-08: hardware sprites, the scenery as drawn;
; a colour pass later). Every hook entry lives in the alt ROM image (0x386E-0x3CFF), the sprite code in the alt ROM's
; low half (0x0300-0x1FFF; probes/rom_use.py: the game runs or reads ROM only at 000C, 0013, 028E-02B2, 22B0-22CA and
; font rows in 3D00-3F15). Data: an 8K page (DATA_PAGE) at slot 4 (0x8000) while a hook runs, interrupts left on: the
; IM 2 handler never touches 0x8000-0x9FFF (probes/isr_mem.py) and a 7FFD write leaves MMU4 alone. The handler runs
; one hook of ours, h_pg6 (the frame tick), which maps the data page itself: it puts page 4 back only when V_MAPPED is 0
; (a main-line hook sets V_MAPPED just after mapping the page and clears it just before unmapping, each with
; interrupts off). State: the animate flag in NextReg $7F (1 = the object that owns the region being drawn has a
; behaviour: its record's byte 16 is not 0), set where its region pass starts and cleared by the HUD's calls.
;
; The game draws every object with one masked composer (bank 0, 0xE3E4 / 0xE3F3): per screen row, per byte,
;   screen = (screen AND d8) OR (image combined with the background buffer 0xC000 under d9 / da / db)
; with the per-byte masks in the tables 0xD800 (d8: keep the screen), 0xD900 (d9: background), 0xDA00 / 0xDB00
; (fixed pixels, when the row's JR at 0xE486 is 0). A pixel the composer wrote and that is not background is the
; object's ("owned"). h_row runs at each row's end (0xE4DA): in the owner plane (screen-shaped, a bit a pixel) the
; written pixels become 1 where owned by an animate object and 0 otherwise, and the row's 16 x 16 cells are marked.
; After the update (0xFF29) h_commit looks at each marked cell: one with owner bits gets a sprite from the pool whose
; 4-bit pattern is 2 where the screen pixel is ink, 1 where paper (owned pixels only, 0 transparent elsewhere); one
; with none gives its sprite back. New patterns go into sprites not on show, then the attribute writes come in one
; run. Sprite palette entries 1 and 2 follow the room's attribute (0xFF8E). The screen stays the original's: the
; sprites show the same pixels in front of it (the look as released until the colour pass). The room clear (0xE5BA)
; and the title copy (0x7C3B) hide every sprite and clear the plane.
; Sites (original bytes checked by nexclash/fairlight.py):
;   0xE4DA POP HL / INC C / INC H    -> CALL h_row    (the owner plane; returns with those three done)
;   0xE5BA LD HL,0x5B00              -> JP h_clear    (every sprite hidden, then the original clear)
;   0xECBD LD DE,0xFFE4 (a region pass, HL = the record that owns it) -> JP h_pass (animate flag: its byte 16)
;   0xECA0 CALL 0xE3E4 (HUD item)    -> CALL h_hud    (flag 0)
;   0xEC3F CALL 0xE3F3 (HUD text)    -> CALL h_hud3   (flag 0)
;   0xEC72 JP 0xE3F3 (HUD icons)     -> JP h_hud3     (flag 0)
;   0x7C3B LD HL,0xC000 (title copy) -> JP h_title    (every sprite hidden, then the original copy)
;   0xFF29 LD HL,0xBC90 (after the update) -> JP h_commit (the marked cells as sprites; G and H: the in-game menu)
; Paging sites (both builds; the plain build has only these and the pace sites): the game pages with OUT (FD),A at
; A = 0x10, 0x11, 0x13, 0x14, ports 0x10FD..0x14FD, which a Next decodes as 1FFD first; h_pg* write the same value to
; port 0x7FFD itself (games/fairlight.md "Facts"):
;   0x7C18 / 0x7C21 / 0x7C2F LD (0xB733),A / OUT (FD),A  -> JP h_pg1 / h_pg2 / h_pg3
;   0x7C46 / 0x7C4D LD A,0x13 / 0x10 / OUT (FD),A           -> JP h_pg4 / h_pg5
;   0xB709 LD A,0x13 / OUT (FD),A (the IM 2 handler)      -> JP h_pg6 (also the frame tick)
;   0xB710 LD A,(0xB733) / OUT (FD),A (the IM 2 handler)  -> JP h_pg7
; Pace sites (both builds; slowdown removed, owner 2026-11-30):
;   0xFF26 CALL 0xE038 (one update)  -> JP h_pace (wait for TICK >= PACE_K, zero it, 28 MHz, run 0xE038 -> 0xFF29)
;   0xC049 LD HL,0xC01D (beeper)     -> JP h_snd  (3.5 MHz for the beeper engine's timed loops)
; Every hook keeps all registers, flags, IFF, R (RLEAVE), the MMU and the CPU speed (h_pace and h_snd set it on
; purpose: 28 MHz for the update, 3.5 MHz for sound).
; The in-game menu (asm/pause, docs/PAUSE-MENU.md): G and H held together, read at the update's end (h_commit). On a
; hit, interrupts off (the handler, whose 7FFD write would map the ROM back, cannot run), the menu page goes into
; slot 4 with its own stack, the shared runtime runs (it keeps slots 2 and 6 for itself and hides the sprites while
; it is up), and everything goes back before interrupts are on again. Options: three trainers (the 48K archive POKEs at
; their routines' places in this release, bank 0, at 0xE000-0xFFFF: slot 7 while the menu is up), each byte flipped
; between the game's and the POKE's. The engine writes the menu's two pictures into the menu page at HOME_ART and OPTIONS_ART.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "pause/shortcut.inc"

DATA_PAGE EQU 38            ; 8K page (bank 19, lower half), at slot 4 while a hook runs: the layout below
PACE_K    EQU 2             ; frames an update: the quiet rooms' walking pace (recording: 2 frames)
ROOM_ATTR EQU 0xFF8E        ; the room's one attribute (0xF0CC fills 0x5800-0x5AFF with it)
ROW_N     EQU 0xFFF3        ; bytes per row before the last one (IY+0x73)
JR_DA     EQU 0xE487        ; 0: the da / db pass is on for the row bytes
JR_LAST   EQU 0xE4AD        ; 0: the row has its last (edge) byte
JR_DAL    EQU 0xE4BD        ; 0: the da / db pass is on for the last byte
; the data page at 0x8000 (nexclash/fairlight.py data_page() fills it; keep the two in step)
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
PEND      EQU 0x9A00        ; NPEND x (cell, new sprite or 0xFF, old sprite or 0xFF)
CBUF      EQU 0x9B00        ; a cell: 16 lines of owner, owner, screen, screen
NSPR      EQU 64            ; sprites in the pool (peak 37 cells in the recording)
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
T_LIVES   EQU 0xF196        ; LD (0xFF95),HL -> (0x0095): LIFE never stored (48K POKE 61893,0)
T_WEIGHT  EQU 0xF51E        ; CP 8 / JR C -> JR: never too heavy             (48K POKE 62797,24)
T_DOORS   EQU 0xF7C7        ; CP (IX+19) / JR Z -> JR: every door opens      (48K POKE 63478,24)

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
        ORG 0x0300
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

; obyte: one composer byte into the owner plane. A = d8, C = its table index, DE = its owner byte; C' = 0xFF when the
; object is animate (else 0), E' = 0xFF when the da / db pass is on. A, B, H, L lost.
obyte:  cpl
        ld l,a                          ; L = the written bits (not d8)
        or a
        ret z
        ld b,0xD9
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

; mark: the cells a row touched. IX = the row's first screen byte, E = the low byte after its last owner byte (the
; composer steps with INC L, and so does the owner byte: the low byte wraps within its page). A row that runs past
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
        call pattern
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

; pattern: A = the sprite. CBUF's 16 lines as its 4-bit pattern: 0 transparent, 1 the figure's paper, 2 its ink.
pattern:
        ld e,a
        srl a
        bit 0,e
        jr z,.p0
        or 0x80                         ; the second half of the 256 bytes
.p0:    ld bc,0x303B
        out (c),a
        ld ix,CBUF
        ld e,16
.line:  ld d,(ix+0)                     ; owners
        ld a,(ix+2)
.neg_ink:
        and d
        call .eight
        ld d,(ix+1)
        ld a,(ix+3)
        and d
        call .eight
        ld bc,4
        add ix,bc
        dec e
        jr nz,.line
        ret
; D = owner bits, A = owned ink bits: four bytes of two pixels (left in the high nibble) to the pattern port, each
; pixel the owner bit plus the ink bit (0, 1 or 2). No table and no self-modified code: this runs in the alt ROM.
.eight: ld l,a
        ld c,0x5B
        ld b,4
.q:     xor a
        sla d
        adc a,a                         ; the owner bit
        sla l
        adc a,0                         ; plus the ink bit
        rlca
        rlca
        rlca
        rlca
        ld h,a                          ; the left pixel
        xor a
        sla d
        adc a,a
        sla l
        adc a,0
        or h
        out (c),a
        djnz .q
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
        srl a
        or 0xC0                         ; shown, a fifth byte follows
.neg_show:
        out (c),a
        ld a,d
        rrca
        rrca
        and 0x40
        or 0x80                         ; a 4-bit pattern, and which half of its 256 bytes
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

lo_end:
        ASSERT lo_end <= 0x2000
        SAVEBIN "fairlight_lo.bin", lo_start, lo_end - lo_start

; ================================================================================== the alt ROM's spare area: the hooks
        ORG 0x386E
rom_start:

; ------------------------------------------------------------------------------------------- the row's owners
; In: SP -> 0xE4DD, row start; C = the index of the last byte (bytes start+k, k < n = (ROW_N), use index
; C - n + k; the last byte, at HL with index C, only when (JR_LAST) = 0, its keep mask in D).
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
        ld a,d                          ; the last byte's keep mask (d8 OR the row-end mask), entry D
        exx
        ld d,a                          ; D' = last keep mask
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
        ld a,(JR_DA)
        sub 1
        sbc a,a
        ld e,a                          ; E' = 0xFF when the da / db pass is on
        ld a,(ROW_N)
        ld b,a                          ; B' = n (0 = 256, as the game's DJNZ)
        exx
        HLIB_SPEED_IN_SP                ; one word on the stack until HLIB_SPEED_OUT_SP
        ld hl,22                        ; the row start: 9 words saved, the speed word, 0xE4DD
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix                          ; IX = the row's first screen byte
        call dmap
        ld a,ixh
        add a,0x40
        ld d,a
        ld e,ixl                        ; DE = its owner byte (OWN + the screen offset)
        exx
        ld a,b
        exx
        neg
        ld hl,14                        ; the entry C: speed, HL', DE', BC', IX, HL, DE, then BC
        add hl,sp
        add a,(hl)                      ; entry C - n
        ld c,a
.row:   ld b,0xD8
        ld a,(bc)                       ; d8
        call obyte
        inc c
        inc e
        exx
        dec b
        exx
        jr nz,.row
        ld a,(JR_LAST)
        or a
        jr nz,.done
        ld a,(JR_DAL)                   ; the last byte's own da / db switch
        sub 1
        sbc a,a
        exx
        ld e,a
        ld a,d                          ; its keep mask
        exx
        call obyte
        inc e
.done:  call mark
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
        pop hl                          ; 0xE4DD
        ex (sp),hl                      ; HL = the row start, 0xE4DD the return
        inc c
        inc h                           ; the flags of the original INC H (carry kept from entry)
        ret

; ------------------------------------------------------------------------------------------- after the update
; 0xFF29 LD HL,0xBC90 (the main loop, just after its CALL 0xE038 returns): the marked cells as sprites.
h_commit:
        RENTRY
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
.k:     pop ix
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2 (R is set from RENTRY's: the menu cannot change it)
        ld hl,0xBC90
        jp 0xFF2C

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

; ------------------------------------------------------------------------------------------- room clear, title
; 0xE5BA LD HL,0x5B00 (the start of the full clear): every sprite hidden, the plane cleared, then the original clear.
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
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2
        ld hl,0x5B00
        jp 0xE5BD

; 0x7C3B LD HL,0xC000 (bank 5): the title picture's copy from bank 4 to the screen (0x7C39, from 0xF065).
h_title:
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
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2
        ld hl,0xC000
        jp 0x7C3E

; ------------------------------------------------------------------------------------------- composer modes
; 0xECBD LD DE,0xFFE4: a region pass starts (callers 0xF556, 0xF77E, 0xF9E4, 0xFE0E with HL = the record whose region
; is redrawn: its first 12 bytes become the region; every object overlapping it is merged in, then 0xED44 sends the
; region to the composer). Animate: the owner's byte 16 (the behaviour) is not 0.
h_pass: RENTRY
        push hl
        ld de,16
        add hl,de
        ld a,(hl)
        pop hl
        or a
        jr z,.z
        ld a,1
.z:     nextreg 0x7F,a
        RLEAVE -7                       ; o = 1 (LD DE,nn), m = 2
        ld de,0xFFE4
        jp 0xECC0

h_hud:  RENTRY
        nextreg 0x7F,0
        RLEAVE -6                       ; o = 1 (CALL), m = 1
        jp 0xE3E4

h_hud3: RENTRY
        nextreg 0x7F,0
        RLEAVE -6                       ; o = 1 (CALL / JP), m = 1
        jp 0xE3F3

; ------------------------------------------------------------------------------------------- paging
; PGOUT: A to port 0x7FFD; A, BC and the flags kept. 5 M1 cycles.
        MACRO PGOUT
        push bc
        ld bc,0x7FFD
        out (c),a
        pop bc
        ENDM
; Each hook does the site's work (6 M1s: the LD and PGOUT) before RENTRY, so RENTRY reads R0 + 10:
; k = o - m - 6 - 6 = 2 - 1 - 12 = -11 (o: the original's LD and OUT, m: the JP back).
h_pg1:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C1D
h_pg2:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C26
h_pg3:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C34
h_pg4:  ld a,0x13
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C4A
h_pg5:  ld a,0x10
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C51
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
.keep:  RLEAVE -11
        jp 0xB70D
h_pg7:  ld a,(0xB733)
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0xB715


; ------------------------------------------------------------------------------------------- pace
; The game has no frame lock: one update (0xFF26 CALL 0xE038, once a pass of the main loop) takes 1 to 20+ frames
; by what moves; every figure moves 2 units an update. h_pace waits until PACE_K interrupts have been counted since
; the last update (h_pg6's TICK), zeroes the count and runs the update at 28 MHz: every room at the quiet rooms'
; pace. Interrupts off at the site (none seen): no wait. It HALTs between checks; at most 8. Its slot 4 reads hold
; interrupts off (V_MAPPED stays 0: no hook is under it).
h_pace: RENTRY
        push bc
        ld a,i                          ; P/V = IFF2, read twice (the LD A,I quirk: dmap)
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
        halt                            ; to the next interrupt (h_pg6 counts it)
        djnz .w
.go:    di
        nextreg 0x54,DATA_PAGE
        xor a
        ld (TICK),a
        nextreg 0x54,4
        pop af
        jp po,.off                      ; IFF back as it came
        ei
.off:   nextreg 0x07,3                  ; 28 MHz until the next speed change (h_snd)
        pop bc
        RLEAVE -9                       ; o = 1 (CALL), m = 4
        push hl
        ld hl,0xFF29                    ; the CALL's return address
        ex (sp),hl
        jp 0xE038

; The beeper sound engine (0xC049, bank 0; also the title's) plays at 3.5 MHz, its own clock: pitch and length as
; the original. The rest of that update runs at 3.5 MHz too; the next h_pace sets 28 MHz again.
h_snd:  RENTRY
        nextreg 0x07,0
        RLEAVE -7                       ; o = 1 (LD HL), m = 2
        ld hl,0xC01D
        jp 0xC04C

rom_code_end:
        ASSERT rom_code_end <= 0x3CEC   ; + the converter's 20-byte register block, below 0x3D00
rom_end EQU 0x3D00
        SAVEBIN "fairlight_rom.bin", rom_start, rom_code_end - rom_start

; ================================================================================== the menu page (MENU_PAGE at slot 4)
        ORG MENU_ORG
menu_start:
; pz_menu: IX, IY, the alternate set, the NextReg selection and the byte the runtime borrows (controller_page, the
; game's own data here) kept; the menu.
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

; pz_show: each trainer's ON / OFF on its Options row (8, 11, 14; column 25): ON when its byte is the POKE's
pz_show:
        ld ix,trainers
        ld de,0x5800+32*8+25
.n:     ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        or l
        ret z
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

; pz_keys: 3, 4 or 5 switches its trainer between the POKE's byte and the game's own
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
.flip:  ld l,(ix+0)
        ld h,(ix+1)
        ld a,(hl)
        cp (ix+2)
        ld a,(ix+2)                     ; off: the POKE's
        jr nz,.set
        ld a,(ix+3)                     ; on: the game's own back
.set:   ld (hl),a
        call pz_show
        jp release

; address, the POKE's value, the game's value; 0 ends
trainers:
        dw T_LIVES
        db 0x00,0xFF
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
        INCLUDE "pause/runtime.inc"
menu_end:
        ASSERT menu_end <= HOME_ART
        SAVEBIN "fairlight_menu.bin", menu_start, menu_end - menu_start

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
        ret
setup_end:
        SAVEBIN "fairlight_setup.bin", setup, setup_end - setup

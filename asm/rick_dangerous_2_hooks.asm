; Rick Dangerous 2 (Micro Style / Core Design 1990), the 128K run - every figure becomes 4-bit hardware sprites in a
; colour of its own; scenery, HUD and text stay on the ULA; the five level blocks are served from memory, with no tape
; messages. Facts and design: games/rick_dangerous_2.md. The renderer is Rick Dangerous's (asm/rick_dangerous_hooks.asm
; on that game's branch), moved to other addresses; this file is that engine's port.
;
; The game composes an update in character cells. 0x85FA walks the objects (0x9BB4, Rick 0x9BAB, 0x9BBD, four 23-byte
; records from 0x7C20, six 24-byte records from 0x7B8F; 0x7329 each). A figure gets a fresh block of 3 or 4 columns x
; 3 or 4 rows of composite cells (8 bytes at 0x5DF0 + 8 x index; the counter 0x77B0 restarts at 2 each update, cells
; numbered down each column): each is a copy of the cell's tile or of the composite already there, and the dirty map
; 0x6600 + cell takes the index (0x6700-0x69FF is the screen; tile map = dirty + 0x500). A cell whose tile is
; foreground (0xA800 + tile, bit 7) gets a junk index and keeps its tile: the figure is behind it. The masked draw
; (aligned 0x7495, shifted 0x76A7) then ANDs the mask and ORs the graphics into the block through IY. The graphics
; (0xC26D + 128 n, in the level block) start with the first row and the row count, then 6 bytes a row. The copier
; 0x76D4 puts every screen cell of rows 1-23 whose dirty value is 2 or more on the screen and marks it 1; a 1 is
; restored from its tile next time. Row 0 is the HUD: never copied.
;
; Method:
; - the seven stores of the masked draw, LD (IY+d),A (0x77), become loads of the same address (0x7E: the same
;   T-states and memory contention): the composites keep the scenery, so the ULA never shows a figure;
; - at the draw's entry, after its DI (0x7443 aligned, 0x75DD shifted; the displaced LD (nn),SP replayed), the hook
;   records the figure: which of its cells the copier will show (dirty == the cell's index), its colour (the figure
;   kind's: a table by level and graphics slot) and its 32 x 32 4-bit pattern set, built from the game's graphics and
;   mask with the cells not shown cleared, uploaded into the half of pattern RAM not on show (skipped when that half
;   already holds the same image); the first figure of an update (index 2) drops the records of the last;
; - the main loop's wait for its two interrupts (0x7D8B CALL 0x7A53) becomes CALL e_wt: the commit runs in the wait,
;   in the bottom border before the interrupt that ends it, and shows the figures recorded since the last copy
;   (object i = sprites 4i..4i+3: later objects on top), hides the rest and drops the records; the copier after the
;   wait (0x7D8E) runs unhooked, so the time from the interrupt to the walk's interrupts-off draws is the original's
;   and the same frame interrupts are lost (the music's pace); the copier's other callers (CALL e_cq) commit first;
; - a room change scrolls in three passes of 0x77B1, each showing the dirty map from DE (2, 6, then 8 rows on, up or
;   down): the hook there shows the recorded figures moved with their composites (cell states derived again for that
;   window), records kept;
; - the screen clear 0x7A61 (menus, the tape and level text, the ending) and the GAME OVER box (0x7E2C) hide every
;   figure;
; - the level loader's CALL (0x7CD8 CALL 0x840C: START TAPE, the load, STOP TAPE AND PRESS FIRE) becomes CALL e_lv:
;   every figure hidden, the screen cleared as 0x840C does first, the wanted level's 21,760 bytes copied to 0xA800
;   from the pages the build holds (LVPAGE on), straight back.
; Memory: code in alt ROM images 0 and 1 from 0x2800 (tables 0x2000-0x27FF and the colour table, written by
; rick_dangerous_2.py; the game never reads the ROM); state, stack and the pattern buffer in Next page HP at MMU slot 2
; while a hook runs (the screen's page; the interrupt handler never touches slot 2; slots 3-7 stay the game's: the
; graphics are at 0xC26D-0xE3ED); the level server maps the level pages at slot 0 (interrupts off), image the cache
; and table pages (interrupts on: redone when an interrupt's 7FFD write put the ROM back). The draw hooks run under the game's
; own DI; the others save IFF and disable interrupts, and the copier and room-pass hooks turn them back on (when the
; caller had them on) for their derive, build and upload.

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; state page, MMU slot 2 while a hook runs (the interrupt handler never touches slot 2)
GP2     EQU 10                  ; the game's page at slot 2 (bank 5 low: the screen)
LVPAGE  EQU 32                  ; the level blocks, packed: level k at (k - 1) x 21,760 from page 32 (bank 16)
OVPAGE  EQU 46                  ; 6 pages (banks 23-25): the painting's override tables (the Enhanced set; empty by default)
CPAGE   EQU 52                  ; 9 pages: the image cache, entry e = slot * 2 + mirror at CPAGE + e / 16, (e AND 15) x 512
NENT    EQU 136                 ; cache entries: 68 graphics slots x 2 mirrors
NOBJ    EQU 13
NSLOT   EQU 68                  ; graphics slots 0xC26D + 128 n, n < 68
DEFBANK EQU 15                  ; the palette bank of a figure the colour table does not name

TGH     EQU 0x20                ; 0x2000-0x23FF: graphics byte -> pattern byte j (nibble 2 per set bit), table j at 0x2000 + 256j
                                ; 0x2400-0x27FF: mask byte -> pattern byte j (nibble 1 per clear bit), table j at 0x2400 + 256j

; ---- state page at 0x4000 (MMU slot 2 while a hook runs; zero at start) ----
V_SP    EQU 0x4000              ; (2) the game's SP while a hook runs
V_SPD   EQU 0x4002              ; the caller's CPU speed (hlib_speed latch)
V_HALF  EQU 0x4003              ; pattern half the records upload into (0 / 1)
V_I     EQU 0x4004              ; record: object index
V_X     EQU 0x4005
V_Y     EQU 0x4006              ; (2) 9-bit y (screen row + 64)
V_G     EQU 0x4008              ; (2) graphics address
V_MIR   EQU 0x400A              ; 1 = mirrored
V_COLS  EQU 0x400B              ; 3 aligned, 4 shifted
V_ROWS  EQU 0x400C              ; 3, or 4 when y AND 4
V_IDX   EQU 0x400D              ; composite index of the block's first cell
V_ALLOC EQU 0x400E              ; (2) bit column * 4 + row = the cell got a composite
V_LEV   EQU 0x4010              ; the level block in memory (0xC20C) at the draw (V_X .. here: the record's inputs)
EXTSZ   EQU 12
V_QIX   EQU 0x4012              ; (2) record: the queued draw's object (the game's IX at the draw)
V_QIY   EQU 0x4014              ; (2) record: its first composite byte (the game's IY)
V_QN    EQU 0x4016              ; draws queued (QBUF)
V_QBK   EQU 0x401C              ; (2) record: the queued draw's copy of its block's dirty values
V_ENT   EQU 0x4011              ; image: the cache entry (graphics slot x 2 + mirror)
V_DMA   EQU 0x4017              ; 1 = uploads by DMA (the set-up: legacy interrupts, core 3.0 or later); 0 = OTIR
V_CLEV  EQU 0x403E              ; the level block the cache holds (0: none)
CFLAG   EQU 0x5000              ; NENT: 1 = the cache entry holds its image for level V_CLEV
DMAPK   EQU 0x5100              ; the DMA program (memory -> port 0x5B, 424 bytes); the set-up writes it, an upload its source
V_PX    EQU 0x5200              ; paint: the entry's first pixel (column x 8)
V_NIB   EQU 0x5201              ; paint: the pixel's colour
V_PEN   EQU 0x5202              ; paint: the kind's pen (the Enhanced set's body colour)
V_IC    EQU 0x5203              ; image, paint: the handler's frame counter (0x7A60) when the slot 0 work began
PLIST   EQU 0x5400              ; paint: the flag, the list's page, then the slot's list (a count, 5 bytes an entry)
V_FY0   EQU 0x4018              ; clip: first and last figure row and column
V_FY1   EQU 0x4019
V_FX0   EQU 0x401A
V_FX1   EQU 0x401B
V_HDR0  EQU 0x401E              ; build: the graphics' first row
V_HDRN  EQU 0x401F              ; build: its row count
V_RB    EQU 0x4020              ; 6: the row's graphics / mask bytes
V_DROP  EQU 0x4028              ; diagnostic: records that were not an object
V_SLOT  EQU 0x4029              ; commit: pattern slot of object 0 in the half shown
V_OI    EQU 0x402A              ; commit: object index
V_SB    EQU 0x402B              ; commit: palette bank << 4
V_A3    EQU 0x402C              ; commit: attribute 3 of the upper sprites
V_DROPR EQU 0x402D              ; commit: 1 = drop the records after (0x76D4)
V_W0    EQU 0x402E              ; (2) window: the dirty address shown at screen row 0
V_W1    EQU 0x4030              ; (2) .. at row 1 (the first the copiers show)
V_W24   EQU 0x4032              ; (2) .. at row 24 (the end)
V_BASE  EQU 0x4035              ; (2) dirty-map address of the block's first cell
V_CUR   EQU 0x4037              ; running cell index
V_CLIP  EQU 0x4038              ; 1 = a cell is clipped
V_RSH   EQU 0x4039              ; window: rows the picture shows the dirty map moved by (signed; 0 but in a room pass)
V_MASK  EQU 0x403A              ; (2) the current cell's bit
V_SHOWN EQU 0x403C              ; the half the last commit showed
V_ANY   EQU 0x403D              ; 1 = the last commit showed a figure
V_KEY   EQU 0x4040              ; 8: this figure's image key
OBJ     EQU 0x4100              ; NOBJ x 16: +0 flags (bit 0 recorded, bit 1 shown), +1 X lo, +2 X8, +3 Y lo, +4 Y8,
                                ; +5 palette bank, +6 (2) check cell, +8 its index, +9 1 = its sprites visible,
                                ; +10 the pattern half of its image, +11 1 = kept (not derived) at this commit,
                                ; +12 1 = derived, its sprites not written yet
KEYS    EQU 0x4200              ; 26 x 8: half h, object i at KEYS + (h*13+i)*8: the 8-byte key of its slots
QBUF    EQU 0x4C00              ; QMAX x 32: the draws queued since the last flush: IX, IY, columns, IX+1 .. IX+6, (0xC20C),
                                ; the block's dirty values at the draw (16: row r, column c at +4r+c)
QMAX    EQU 32
BUF     EQU 0x4400              ; 512: patterns P0 (rows 0-15, x 0-15), P1 (x 16-31), P2 (rows 16-31), P3
HSTK    EQU 0x4700              ; hook stack top (0x0600-0x06FF)
CELLV   EQU 0x4700              ; 16: cell k*4+r: 0 unused, 1 shown, 2 clipped (no composite, or row 0), 3 off the screen
KM      EQU 0x4720              ; 4 x 12: per cell row, the keep-masks of its 24 pixels (pattern bytes)
CRF     EQU 0x4750              ; 4: per cell row, 0 no cell shown, 1 all shown, 2 some
V_CR    EQU 0x4754              ; build: the row's cell row
PREV    EQU 0x4900              ; NOBJ x 16: each object's last derive: inputs (V_X .. V_LEV), V_RSH, the flags, 1 = valid
LASTKEY EQU 0x4A00              ; NOBJ x 8: the key of that derive's image (when shown)
EXT     EQU 0x4800              ; NOBJ x 16: the record's inputs (V_X .. V_LEV, EXTSZ bytes), for a room pass

        INCLUDE "lib/hlib_speed.asm"     ; macros only
        INCLUDE "lib/hlib_iff.asm"       ; macros only

        ORG 0x2800
rom_start:

; ---- the masked draw's entry: record the figure, the displaced LD (nn),SP, back ----
        MACRO DRAWHOOK spv, ncol, back
        push af                 ; on the game's stack (below its SP: dead; the draw borrows SP after)
        ld a,0x25
        in a,(0x3B)             ; NR 7 (every hook and the set-up leave 0x243B on it)
        nextreg 0x07,3          ; 28 MHz first: what the hook adds to the game's time is kept small (the draws'
        nextreg 0x52,HP         ; interrupts-off windows decide which frame interrupts the game loses, as the original)
        and 3
        ld (V_SPD),a            ; the caller's speed (hlib_speed's latch)
        ld (V_SP),sp
        ld sp,HSTK
        push bc
        push de
        push hl
        ld hl,(V_SP)
        inc hl
        inc hl
        ld (spv),hl             ; the displaced LD (nn),SP: the SP the draw had
        ei                      ; the queueing can be interrupted: the game's DI guards the SP borrowing after the hook,
        ld a,ncol               ; and the draw ends with EI whatever came before (the handler never touches slot 2)
        call enq                ; the record itself runs at the next flush, out of the walk's time
        di
        pop hl
        pop de
        pop bc
        ld sp,(V_SP)
        ld a,(V_SPD)
        nextreg 0x52,GP2
        nextreg 0x07,a
        pop af
        jp back
        ENDM

e_al:   DRAWHOOK 0x74B3, 3, 0x7447
e_sh:   DRAWHOOK 0x76D0, 4, 0x75E1

; ---- hook frame for the copier, the room pass, the clear: IFF saved, interrupts off, state page, 28 MHz ----
        MACRO ENTER
        push af                 ; on the game's stack (below its SP: dead)
        HLIB_IFF_DI
        push af                 ; P/V = the caller's IFF
        nextreg 0x52,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        ENDM
        MACRO LEAVE
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x52,GP2
        pop af
        HLIB_IFF_EI
        pop af
        ENDM

; ---- the copier's callers but the main loop's (CALL e_cq in place of CALL 0x76D4: the room scrolls, the title, the
; deaths): commit (records dropped), then the copier. The main loop's copier (0x7D8E) runs unhooked: its commit is in
; the wait before it (e_wl) ----
e_cq:   ENTER
        call iffon              ; the derive and the sprite writes run with the caller's interrupts
        call cpbody
        di
        LEAVE
        jp 0x76D4

; ---- the main loop's wait (0x7D8B CALL e_wt in place of CALL 0x7A53, C = 2 interrupts) ----
; The commit moves into the wait, to the bottom border before the interrupt that ends it, so the copier after the wait
; runs unhooked and the update's time up to the walk is the original's: the walk's interrupts-off draws then swallow the
; same frame interrupts as the original's (the AY music's pace on busy screens; the game counts the same interrupts).
; e_wt points the loop's LD A,(0x7A60) at e_wl; e_wl gives the loop its LD back after the commit, so the loop's last
; turns and its exit are the game's own.
e_wt:   push hl                 ; every register and flag kept
        ld hl,e_wl
        ld (0x7A55),hl
        ld hl,0x7A54
        ld (hl),0xC3            ; JP e_wl
        pop hl
        jp 0x7A53

; e_wl: one turn of the armed loop. Interrupts stay on (the loop's EI): a DI here could swallow the one it waits for.
; Back at 0x7A57 with A and F as the game's LD leaves them (A the count, F the last CP C's).
e_wl:   push af                 ; F as the loop's last CP C left it (its LD keeps the flags)
        ld a,(0x7A60)           ; the displaced LD A,(0x7A60): the count
        inc a
        cp c
        jr c,.no                ; two or more still to come
        nextreg 0x52,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        ld a,(0x7A60)
        cp c
        jr nc,.now              ; none to come (the update ran late): now
        call line
        ld a,h
        or a
        jr nz,.out              ; 256-310: the top border, after the last interrupt: not yet
        ld a,l
        cp 192
        jr c,.out               ; the paper: not yet
        cp 247
        jr nc,.out              ; 247: the interrupt is a line away (the next turn finds it counted)
.now:   call cpbody
        ld a,0x3A               ; the loop's own LD A,(0x7A60) back
        ld (0x7A54),a
        ld hl,0x7A60
        ld (0x7A55),hl
        or a                    ; NC: committed
        jr .lv
.out:   scf                     ; C: not yet
.lv:    pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x52,GP2
        jr c,.ny
        ld a,(0x7A60)           ; the loop is the game's again: A as its LD leaves it
        jr .af
.ny:    ld a,c
        dec a                   ; C - 1: CP C carries, the loop turns back here
        jr .af
.no:    dec a                   ; the count (C - 2 or less): the loop turns back here
.af:    push hl                 ; A into the AF saved at entry, then that F back
        ld hl,3
        add hl,sp
        ld (hl),a
        pop hl
        pop af
        jp 0x7A57

; line: HL = the raster line (NR 0x1E / 0x1F: 0 = the first paper row, the frame interrupt at 248); 0x243B back on
; NR 7. A, BC lost.
line:   ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,7
        out (c),a
        ret

; ---- the main loop after the walk (0x7D82 LD A,(0x7A76)): every recorded figure derived (cells, colour, its image into
; the half its sprites do not show) before the game waits for its interrupts, which absorbs the time; the commit after the
; wait then has only the sprite writes left, so the game's own interrupts-off windows that follow keep their place (it
; paces itself by counting interrupts); then the displaced LD A,(0x7A76), back ----
e_pr:   ENTER
        call iffon
        call prbody
        di
        LEAVE
        ld a,(0x7A76)
        jp 0x7D85

prbody: call flushq             ; the draws queued since the last flush recorded first
        xor a
        call window
        xor a
.dl:    ld (V_I),a
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high OBJ
        bit 0,(hl)
        jr z,.dn                ; not recorded
        call dobj
.dn:    ld a,(V_I)
        inc a
        cp NOBJ
        jr nz,.dl
        ret

; ---- a room pass 0x77B1 (DE = the dirty address it shows at screen row 1): the figures moved with their composites,
; records kept; then the displaced EXX / LD DE,0x4020, back ----
e_rd:   ENTER
        call iffon
        call rdbody
        di
        LEAVE
        exx
        ld de,0x4020
        jp 0x77B5

; iffon: interrupts back on when the caller had them on (ENTER's P/V word on the game's stack at (V_SP)). The game's
; interrupt handler never touches MMU slot 2 (the state page) nor the sprite ports; its 7FFD writes keep ROM 1, so
; slot 1 (this code) stays. HL lost.
iffon:  ld hl,(V_SP)
        bit 2,(hl)
        ret z
        ei
        ret

; ---- the screen clear 0x7A61: every figure hidden, the records dropped; then the displaced LD HL,0x4000, back ----
e_cl:   ENTER
        call clsbody
        LEAVE
        ld hl,0x4000
        jp 0x7A64

; ---- 0x7CD8 CALL e_lv in place of CALL 0x840C (START TAPE, the level load, STOP TAPE AND PRESS FIRE): every figure
; hidden, the screen cleared as 0x840C's 0x7A61 does, the level (0x7EF1) copied to 0xA800 from the build's pages,
; then straight back to 0x7CDB ----
e_lv:   ENTER
        call clsbody
        pop hl
        pop de
        pop bc
        ld sp,(V_SP)            ; the game's stack (below its SP: dead): slot 0 takes the level pages now
        nextreg 0x52,GP2        ; the screen back for the clear
        push bc
        push de
        push hl
        ld hl,0x4000            ; 0x7A61: pixels 0, attributes 0x47
        ld de,0x4001
        ld (hl),0
        ld bc,6144
        ldir
        ld (hl),0x47
        ld bc,767
        ldir
        ld a,(0x7EF1)
        dec a
        cp 5
        jr nc,.none             ; not a level the tape holds: nothing served
        ld b,a                  ; HL = n = (level - 1) x 0x55: the first 256-byte chunk
        ld hl,0
        ld de,0x55
        inc b
        jr .m2
.m1:    add hl,de
.m2:    djnz .m1
        ld de,0xA800
        ld b,0x55
.ch:    push bc
        push hl
        ld a,l
        and 0x1F
        ld c,a                  ; the chunk's place in its page (x 256)
        add hl,hl
        add hl,hl
        add hl,hl               ; H = n >> 5: its page
        ld a,h
        add a,LVPAGE
        nextreg 0x50,a
        ld h,c
        ld l,0
        ld bc,256
        ldir
        pop hl
        inc hl
        pop bc
        djnz .ch
.none:  nextreg 0x50,0xFF
        nextreg 0x52,HP
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        nextreg 0x52,GP2
        pop af
        HLIB_IFF_EI
        pop af
        ret

; ---- the GAME OVER box over the play area (0x7E2C CALL 0x8985, the dirty-map clear before the box): every figure hidden
; first (default 5: sprites off while a message window is up; the original leaves the last figures frozen around the
; box); then on to 0x8985, which returns to 0x7E2F ----
e_go:   ENTER
        call clsbody
        LEAVE
        jp 0x8985

; cpbody: every recorded figure derived (cells, colour, image) for the copier's picture, then the commit (records
; dropped). In play the copier runs right after the interrupt the game waited for: the build has the frame.
cpbody: call flushq             ; the draws queued since the last flush recorded first
        xor a
        call window
        xor a
.dl:    ld (V_I),a
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high OBJ
        bit 0,(hl)
        jr z,.dn                ; not recorded
        call dobj
.dn:    ld a,(V_I)
        inc a
        cp NOBJ
        jr nz,.dl
        ld a,1
        jp commit

clsbody: call flushq             ; the draws queued since the last flush recorded first
        ld hl,OBJ
        ld b,NOBJ
.c:     ld (hl),0
        ld a,l
        add a,16
        ld l,a
        djnz .c
        ld a,1
        jp commit

; ---- rdbody: DE = the dirty address the pass shows at screen row 1; shift = (DE - 0x6720) / 32 rows ----
rdbody: push de
        call flushq             ; the draws queued since the last flush recorded first
        pop de
        ex de,hl
        ld de,0x10000-0x6720
        add hl,de
        ld b,5
.s:     sra h
        rr l
        djnz .s
        ld a,l
        call window
        xor a
.sl:    ld (V_I),a
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high OBJ
        bit 0,(hl)
        jr z,.sn                ; not recorded
        call dobj
.sn:    ld a,(V_I)
        inc a
        cp NOBJ
        jr nz,.sl
        xor a
        jp commit               ; shown, records kept

; dobj: recorded object V_I: its inputs back; unless they and the window equal its last derive's (a still figure:
; its place, colour, check cell and sprites stay as they are, +11 = 1), derived into the half its sprites do not show
; (+10 = that half after); the derive's inputs, window and result kept for next time
dobj:   call extent
        ld de,V_X
        ld bc,EXTSZ
        ldir
        call same
        push af                 ; Z: unchanged
        ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a                  ; E = 16 i
        pop af
        ld a,e
        jr nz,.d
        or 13                   ; unchanged: the last derive's flags back, sprites kept
        ld l,a
        ld h,high PREV
        ld a,(hl)
        ld l,e
        ld h,high OBJ
        ld (hl),a
        ld a,l
        or 12
        ld l,a
        ld a,(hl)               ; +12 pending: derived before this commit, not shown yet
        dec l
        xor 1
        ld (hl),a               ; +11: kept (sprites as they are) unless pending
        ret
.d:     ld a,e
        or 10
        ld l,a
        ld h,high OBJ
        ld a,(hl)
        xor 1
        ld (V_HALF),a           ; build into the half not on show
        push de
        call derive
        pop de
        ld a,e
        or 10
        ld l,a
        ld h,high OBJ
        ld a,(V_HALF)
        ld (hl),a               ; +10: its image's half
        inc l
        ld (hl),0               ; +11: derived
        inc l
        ld (hl),1               ; +12: pending until a commit writes its sprites
        ld d,high PREV          ; PREV + 16 i: V_X .. V_LEV, V_RSH, the flags, 1 (valid)
        ld hl,V_X
        ld bc,EXTSZ
        ldir
        ld a,(V_RSH)
        ld (de),a
        inc e
        ld a,e
        and 0xF0
        ld l,a
        ld h,high OBJ
        ld a,(hl)
        ld (de),a
        inc e
        ld a,1
        ld (de),a
        ld a,(hl)
        cp 3
        ret nz
        ld a,(V_I)              ; shown: LASTKEY + 8 i = its key
        add a,a
        add a,a
        add a,a
        add a,low LASTKEY
        ld e,a
        ld d,high LASTKEY
        ld hl,V_KEY
        ld bc,8
        ldir
        ret

; same: Z when object V_I's last derive is valid, its inputs and window equal V_X .. V_LEV and V_RSH, and (shown then)
; its sprites are still visible and the half they show holds that key. A, BC, DE, HL lost.
same:   ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high PREV
        push hl
        or 14
        ld l,a
        ld a,(hl)
        pop hl
        or a
        jr z,.no                ; never derived
        ld de,V_X
        ld b,EXTSZ
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc de
        inc l
        djnz .c
        ld a,(V_RSH)
        cp (hl)
        jr nz,.no
        inc l
        ld a,(hl)
        cp 3
        jr nz,.yes              ; not shown then: nothing on show to keep
        ld a,l
        and 0xF0
        ld l,a
        ld h,high OBJ
        push hl
        or 9
        ld l,a
        ld a,(hl)               ; +9 visible
        inc l
        ld c,(hl)               ; +10 its half
        pop hl
        or a
        jr z,.no
        ld a,(V_HALF)
        push af
        ld a,c
        ld (V_HALF),a
        call slotkey            ; HL = the key slot of (its half, object)
        pop af
        ld (V_HALF),a
        ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,low LASTKEY
        ld e,a
        ld d,high LASTKEY
        ld b,8
.k:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc e
        inc l
        djnz .k
.yes:   xor a
        ret
.no:    or 1
        ret

; window: A = rows the picture shows the dirty map moved by (signed) -> V_RSH, V_W0, V_W1, V_W24
window: ld (V_RSH),a
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x6700
        add hl,de
        ld (V_W0),hl
        ld de,32
        add hl,de
        ld (V_W1),hl
        ld de,0x2E0
        add hl,de
        ld (V_W24),hl
        ret

; cstate: HL = a cell's dirty address -> A = 1 shown, 2 clipped (row 0), 3 off the screen. HL, BC, DE kept.
cstate: push de
        ld de,(V_W0)
        or a
        sbc hl,de
        add hl,de
        jr c,.c3
        ld de,(V_W24)
        or a
        sbc hl,de
        add hl,de
        jr nc,.c3
        ld de,(V_W1)
        or a
        sbc hl,de
        add hl,de
        pop de
        ld a,2
        ret c
        dec a
        ret
.c3:    pop de
        ld a,3
        ret

; objidx: IX -> A = object index (walk order), CF clear; CF set = not an object record
objidx: ld hl,(V_QIX)
        ld a,h
        cp 0x9B
        jr nz,.lists
        ld a,l
        cp 0xB4
        ld a,0
        ret z
        ld a,l
        cp 0xAB
        ld a,1
        ret z
        ld a,l
        cp 0xBD
        ld a,2
        ret z
        scf
        ret
.lists: ld de,0x10000-0x7C20
        add hl,de
        jr nc,.l2
        ld c,3                  ; 0x7C20 + 23 k, k < 4: 3 + k
        ld e,23
        ld b,4
        jr .div
.l2:    ld de,0x7C20-0x7B8F
        add hl,de
        jr nc,.bad
        ld c,7                  ; 0x7B8F + 24 k, k < 6: 7 + k
        ld e,24
        ld b,6
.div:   ld a,h
        or a
        jr nz,.bad
        ld a,l
        ld d,0
.dl:    cp e
        jr c,.dq
        sub e
        inc d
        jr .dl
.dq:    or a
        jr nz,.bad              ; not a record start
        ld a,d
        cp b
        jr nc,.bad
        add a,c
        ret
.bad:   scf
        ret

; ---- record: A = columns; IX = the object, IY = its block's first composite byte + (y AND 7) ----
; enq: queue a draw (A = 3 aligned, 4 shifted; IX the object, IY its first composite byte) for the next flush; a full
; queue is flushed first. A, F, BC, DE, HL lost.
enq:    ld c,a
        ld a,(V_QN)
        cp QMAX
        jr c,.room
        push bc
        call flushq
        pop bc
        xor a
.room:  ld l,a
        inc a
        ld (V_QN),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,QBUF
        add hl,de
        ex de,hl                ; DE = the entry
        push ix
        pop hl
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        push hl
        push iy
        pop hl
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        pop hl
        inc hl
        ldi                     ; IX+1 .. IX+6
        ldi
        ldi
        ldi
        ldi
        ldi
        ld a,(0xC20C)
        ld (de),a
        inc de
        ; the block's dirty values now: a later figure can give its cells new indices before the flush
        ld a,(ix+2)
        and 0xF8
        ld l,a
        ld a,(ix+3)
        and 1
        ld h,a
        add hl,hl
        add hl,hl               ; (y AND 0x1F8) x 4
        ld a,(ix+1)
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld bc,0x6600
        add hl,bc               ; the first cell's dirty address (as setbase)
        ldi
        ldi
        ldi
        ldi
        ld bc,28
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        ld bc,28
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        ld bc,28
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        ret

; flushq: every queued draw recorded, in the game's order. A, F, BC, DE, HL lost.
flushq: ld a,(V_QN)
        or a
        ret z
        ld b,a
        ld hl,QBUF
.f:     push bc
        push hl
        call record
        pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .f
        xor a
        ld (V_QN),a
        ret

; record: one queued draw (HL = its entry): the object, its cells that got a composite, the record's inputs kept
record: push hl
        ld de,12
        add hl,de
        ld (V_QBK),hl
        pop hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (V_QIX),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (V_QIY),de
        ld a,(hl)
        inc hl
        ld (V_COLS),a
        push hl
        call objidx
        pop hl
        jr nc,.ok
        ld hl,V_DROP
        inc (hl)
        ret
.ok:    ld (V_I),a
        ld a,(hl)               ; IX+1
        inc hl
        ld (V_X),a
        ld e,(hl)               ; IX+2, IX+3
        inc hl
        ld d,(hl)
        inc hl
        ld (V_Y),de
        ld a,(hl)               ; IX+4, IX+5
        inc hl
        ld (V_G),a
        ld a,(hl)
        inc hl
        ld (V_G+1),a
        ld a,(hl)               ; IX+6
        inc hl
        rlca
        and 1
        ld (V_MIR),a
        ld a,(hl)               ; (0xC20C) at the draw
        ld (V_LEV),a
        ld a,e
        and 4
        ld a,3
        jr z,.r3
        inc a
.r3:    ld (V_ROWS),a
        ; first index = (IY - (y AND 7) - 0x5DF0) / 8
        ld hl,(V_QIY)
        ld a,(V_Y)
        and 7
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld de,0x10000-0x5DF0
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,l
        ld (V_IDX),a
        ld (V_CUR),a
        cp 2
        jr nz,.same             ; the first figure of an update: the last update's records go, images to the half not
        ld hl,OBJ               ; on show
        ld b,NOBJ
.drop:  ld (hl),0
        ld a,l
        add a,16
        ld l,a
        djnz .drop
.same:  xor a
        call window
        call setbase
        ld hl,(V_QBK)           ; the block's dirty values as the draw saw them
        ; the cells that got a composite (dirty entry = the cell's index), column by column as the game numbers them
        ld de,0
        call mask1
        ld c,0                  ; column
.kl:    push hl
        ld b,0                  ; row
.rl:    ld a,(V_CUR)
        cp (hl)
        jr nz,.na
        ld a,(V_MASK)           ; bit column * 4 + row of DE
        or e
        ld e,a
        ld a,(V_MASK+1)
        or d
        ld d,a
.na:    ld a,(V_CUR)
        inc a
        ld (V_CUR),a
        call masknext
        push de
        ld de,4                 ; the next row of the copy
        add hl,de
        pop de
        inc b
        ld a,(V_ROWS)
        cp b
        jr nz,.rl
        call maskcol
        pop hl
        inc hl
        inc c
        ld a,(V_COLS)
        cp c
        jr nz,.kl
        ld (V_ALLOC),de
        ; the record's inputs, kept: the commit (or a room pass) derives the cells, colour and image from them, so the
        ; draw's own interrupts-off window grows by the record only
        call extent
        ld de,V_X
        ex de,hl
        ld bc,EXTSZ
        ldir
        ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high OBJ
        ld (hl),1               ; recorded, not derived
        ret

; mask1 / masknext / maskcol: V_MASK = the bit of cell column * 4 + row, in the game's cell order. Registers kept
; but F (masknext / maskcol keep A too).
mask1:  push hl
        ld hl,1
        ld (V_MASK),hl
        pop hl
        ret
masknext: push hl
        ld hl,(V_MASK)
        add hl,hl
        ld (V_MASK),hl
        pop hl
        ret
maskcol: push af                ; a column of 3 rows skips bit 3
        ld a,(V_ROWS)
        cp 4
        call nz,masknext
        pop af
        ret

; extent: HL = the object's EXT entry (V_I)
extent: ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high EXT
        ret

; setbase: V_BASE = HL = dirty address of the first cell = 0x6600 + (y AND 0x1F8) * 4 + x / 8
setbase: ld hl,(V_Y)
        ld a,l
        and 0xF8
        ld l,a
        ld a,h
        and 1
        ld h,a
        add hl,hl
        add hl,hl
        ld a,(V_X)
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld de,0x6600
        add hl,de
        ld (V_BASE),hl
        ret

; derive: from the record's inputs (V_X .. V_LEV, V_I) and the window (V_W0 .. V_W24, V_RSH): the cell states, the
; object's entry (colour, check cell, place), the image
derive: call setbase
        call mask1
        xor a
        ld (V_CLIP),a
        ld de,CELLV
        ld b,16
.z:     ld (de),a
        inc e
        djnz .z
        ld c,0                  ; column
.kl:    push hl
        ld b,0                  ; row
.rl:    ld a,(V_ALLOC)          ; this cell's composite bit
        ld e,a
        ld a,(V_MASK)
        and e
        ld e,a
        ld a,(V_ALLOC+1)
        ld d,a
        ld a,(V_MASK+1)
        and d
        or e
        jr z,.hid               ; no composite (a foreground tile): clipped
        call cstate
        ld e,a
        cp 1
        jr z,.st
        ld a,1                  ; row 0 (2) or off the screen (3): not shown, the image clears it too
        ld (V_CLIP),a
        jr .st
.hid:   ld e,2                  ; not shown: clipped
        ld a,1
        ld (V_CLIP),a
.st:    ld a,c
        add a,a
        add a,a
        add a,b
        push hl
        ld l,a
        ld h,high CELLV
        ld (hl),e
        pop hl
        call masknext
        ld de,32
        add hl,de
        inc b
        ld a,(V_ROWS)
        cp b
        jr nz,.rl
        call maskcol
        pop hl
        inc hl
        inc c
        ld a,(V_COLS)
        cp c
        jr nz,.kl
        ; the object's entry
        ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high OBJ
        ld (hl),1               ; recorded, not shown (yet)
        push hl
        call colour             ; A = palette bank, HL = check cell, C = its index; CF = nothing shown
        pop de
        ret c
        ex de,hl                ; HL = entry, DE = check cell
        inc l
        inc l
        inc l
        inc l
        inc l
        ld (hl),a               ; +5 bank
        inc l
        ld (hl),e               ; +6 check cell
        inc l
        ld (hl),d
        inc l
        ld (hl),c               ; +8 its index
        ld a,l
        and 0xF0
        ld l,a
        ld (hl),3               ; recorded and shown
        inc l
        ld a,(V_X)              ; X = x + 32
        add a,32
        ld (hl),a
        inc l
        ld a,0
        adc a,a
        ld (hl),a               ; X8
        inc l
        push hl
        ld hl,(V_Y)             ; Y = y - 32 - 8 x the window's shift (9 bits)
        ld de,0x10000-32
        add hl,de
        ld a,(V_RSH)
        ld e,a
        rla
        sbc a,a
        ld d,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        or a
        sbc hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc l
        ld a,d
        and 1
        ld (hl),a
        ; the image: key, then build + upload unless the build half's slots hold it
        call key
        call slotkey            ; HL = the key slot of (build half, object)
        ld de,V_KEY
        ld b,8
        push hl
.kc:    ld a,(de)
        cp (hl)
        jr nz,.miss
        inc e
        inc l
        djnz .kc
        pop hl
        ret                     ; hit
.miss:  pop hl
        ld de,V_KEY
        ex de,hl
        ld bc,8
        ldir                    ; the slot's new key
        jp image

; key: V_KEY = graphics (2), mirror | 0x80 when clipped, then (x AND 7) | (y AND 7) << 3 and the 16-bit mask of
; the cells on the screen not shown (zero when nothing is clipped), the level, 0
key:    ld hl,(V_G)
        ld (V_KEY),hl
        ld a,(V_LEV)
        ld (V_KEY+6),a
        xor a
        ld (V_KEY+7),a
        ld a,(V_CLIP)
        or a
        ld a,(V_MIR)
        jr z,.nc
        or 0x80
        ld (V_KEY+2),a
        ld a,(V_Y)
        and 7
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_X)
        and 7
        or b
        ld (V_KEY+3),a
        ld hl,CELLV+15
        ld de,0
        ld b,16
.m:     sla e
        rl d
        ld a,(hl)
        cp 2
        jr c,.m1                ; 0 unused, 1 shown
        inc e
.m1:    dec l
        djnz .m
        ld (V_KEY+4),de
        ret
.nc:    ld (V_KEY+2),a
        xor a
        ld (V_KEY+3),a
        ld (V_KEY+4),a
        ld (V_KEY+5),a
        ret

; slotkey: HL = KEYS + (build half * 13 + object) * 8. A lost.
slotkey: ld a,(V_HALF)
        or a
        jr z,.h0
        ld a,NOBJ
.h0:    ld hl,V_I
        add a,(hl)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high KEYS
        ret

; colour: the check cell (the shown cell holding the figure's centre, else the first shown cell) -> HL = its dirty
; address, C = its index; A = the palette bank (the colour table, by level and graphics slot); CF set = no cell shown
colour: ld a,(V_X)
        and 7
        add a,12
        rrca
        rrca
        rrca
        and 31
        ld c,a                  ; column of the centre
        ld a,(V_Y)
        and 7
        add a,10
        rrca
        rrca
        rrca
        and 31
        ld b,a                  ; row of the centre
        ld a,c
        add a,a
        add a,a
        add a,b
        ld l,a
        ld h,high CELLV
        ld a,(hl)
        cp 1
        jr z,.got
        ld l,low CELLV
        ld c,0
.sc:    ld b,0
.sr:    ld a,(hl)
        cp 1
        jr z,.got
        inc l
        inc b
        ld a,b
        cp 4
        jr nz,.sr
        inc c
        ld a,c
        cp 4
        jr nz,.sc
        scf
        ret
.got:   ld a,l
        and 15
        ld b,a
        and 3
        ld e,a                  ; row
        ld a,b
        rrca
        rrca
        and 3
        ld c,a                  ; column
        ; index = first + column * rows + row
        ld a,(V_ROWS)
        ld d,a
        xor a
        ld b,c
        inc b
        jr .m2
.m1:    add a,d
.m2:    djnz .m1
        ld b,a
        ld a,(V_IDX)
        add a,b
        add a,e
        push af                 ; the index
        ; dirty address = base + row * 32 + column
        ld a,e
        rrca
        rrca
        rrca
        and 0xE0
        add a,c
        ld e,a
        ld d,0
        ld hl,(V_BASE)
        add hl,de
        push hl
        call bank
        pop hl
        pop bc                  ; B = the index
        ld c,b
        or a                    ; CF clear
        ret

; bank: A = the palette bank of the figure: coltab[(level - 1) * NSLOT + (graphics - 0xC26D) / 128], DEFBANK when the
; level or the graphics are not in the table. HL, DE lost.
bank:   ld a,(V_LEV)
        dec a
        cp 5
        jr nc,.def
        ld hl,(V_G)
        ld de,0x10000-0xC26D
        add hl,de
        jr nc,.def              ; below 0xC26D
        add hl,hl               ; H = (graphics - 0xC26D) / 128
        jr c,.def
        ld a,h
        cp NSLOT
        jr nc,.def
        ld e,a
        ld d,0
        ld a,(V_LEV)
        dec a
        ld hl,coltab
        ld bc,NSLOT
        inc a
        jr .lm2
.lm1:   add hl,bc
.lm2:   dec a
        jr nz,.lm1
        add hl,de
        ld a,(hl)
        ret
.def:   ld a,DEFBANK
        ret

; build: BUF rows 0-20, x 0-23 from the graphics: its first row and row count, then 6 bytes a row; the other rows
; cleared (x 24-31 and rows 21-31 stay zero)
build:  ld a,(V_CLIP)
        or a
        call nz,kmask
        ld hl,(V_G)
        ld a,(hl)
        ld (V_HDR0),a
        inc hl
        ld a,(hl)
        ld (V_HDRN),a
        ld c,0                  ; row
.row:   push bc
        call rowptr             ; DE = BUF row C
        ld a,(V_CLIP)
        or a
        jr z,.vis               ; every cell shown
        ld a,(V_Y)              ; this row's cell row: (row + (y AND 7)) / 8
        and 7
        add a,c
        rrca
        rrca
        rrca
        and 3
        ld (V_CR),a
        add a,low CRF
        ld l,a
        ld h,high CRF
        ld a,(hl)
        or a
        jp z,.blank             ; no cell of that row shown: nothing to build
.vis:   ld a,(V_HDR0)
        ld b,a
        ld a,c
        sub b                   ; row - first row
        jp c,.blank
        ld b,a
        ld a,(V_HDRN)
        dec a
        cp b
        jp c,.blank             ; past the last row
        ld a,b                  ; this row's 6 bytes: graphics + 2 + 6 x (row - first row) (rows not built are skipped)
        add a,a
        add a,b
        add a,a
        add a,2
        ld l,a
        ld h,0
        ld bc,(V_G)
        add hl,bc
        push de
        ld de,V_RB
        ld bc,6
        ldir
        pop de
        ld a,(V_MIR)
        or a
        jr nz,.mir
        ; stored: x 0-7 = byte 2 (mask 3), x 8-15 = byte 1 (mask 5), x 16-23 = byte 0 (mask 4)
        ld a,(V_RB+2)
        ld b,a
        ld a,(V_RB+3)
        ld c,a
        call pair4
        ld a,(V_RB+1)
        ld b,a
        ld a,(V_RB+5)
        ld c,a
        call pair4
        ld a,e
        add a,0x80-8
        ld e,a
        ld a,(V_RB+0)
        ld b,a
        ld a,(V_RB+4)
        ld c,a
        call pair4
        jr .msk
.mir:   ; mirrored: x 0-7 = byte 0 reversed (mask 4), x 8-15 = byte 1 (mask 5), x 16-23 = byte 2 (mask 3)
        ld a,(V_RB+0)
        mirror a
        ld b,a
        ld a,(V_RB+4)
        mirror a
        ld c,a
        call pair4
        ld a,(V_RB+1)
        mirror a
        ld b,a
        ld a,(V_RB+5)
        mirror a
        ld c,a
        call pair4
        ld a,e
        add a,0x80-8
        ld e,a
        ld a,(V_RB+2)
        mirror a
        ld b,a
        ld a,(V_RB+3)
        mirror a
        ld c,a
        call pair4
        jr .msk
.blank: xor a
        ld b,8
.b1:    ld (de),a
        inc e
        djnz .b1
        ld a,e
        add a,0x80-8
        ld e,a
        xor a
        ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
.next:  pop bc
        inc c
        ld a,c
        cp 21
        jp nz,.row
        ret
.msk:   ld a,(V_CLIP)           ; a row of a cell row with some cells shown: AND its keep-mask
        or a
        jr z,.next
        ld a,(V_CR)
        ld e,a
        add a,low CRF
        ld l,a
        ld h,high CRF
        ld a,(hl)
        cp 2
        jr nz,.next
        ld a,e
        add a,a
        add a,e
        add a,a
        add a,a                 ; 12 x cell row
        add a,low KM
        ld l,a
        ld h,high KM
        pop bc
        push bc
        call rowptr
        ld b,8
.m8:    ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        djnz .m8
        ld a,e
        add a,0x80-8
        ld e,a
        ld b,4
.m4:    ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        djnz .m4
        jr .next

; kmask: per cell row r (0-3): CRF + r = 0 no column shown, 1 every column shown, 2 some; KM + 12 r: the pattern-byte
; keep-masks of that row's 24 pixels (0xFF both kept, 0xF0 / 0x0F one, 0x00 none)
kmask:  ld b,0                  ; cell row
.r:     ld a,b
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,a                 ; 12 r
        add a,low KM
        ld l,a
        ld h,high KM
        push hl                 ; the row's keep-mask
        ld e,12
.f:     ld (hl),0xFF
        inc l
        dec e
        jr nz,.f
        ld c,0                  ; column
        ld e,0                  ; columns shown
.k:     ld a,c
        add a,a
        add a,a
        add a,b
        ld l,a
        ld h,high CELLV
        ld a,(hl)
        cp 1
        jr nz,.cut
        inc e
        jr .nk
.cut:   pop hl
        push hl
        call kspan
.nk:    inc c
        ld a,(V_COLS)
        cp c
        jr nz,.k
        pop hl
        ld a,e
        or a
        jr z,.st                ; 0: none shown
        ld a,(V_COLS)
        cp e
        ld a,1
        jr z,.st                ; 1: all shown
        inc a                   ; 2: some
.st:    ld e,a
        ld a,b
        add a,low CRF
        ld l,a
        ld h,high CRF
        ld (hl),e
        inc b
        ld a,b
        cp 4
        jr nz,.r
        ret

; kspan: HL = a row's keep-mask, C = column: its 8 pixels, 8 C - (x AND 7) on, cleared within 0-23. BC, DE kept.
kspan:  push bc
        push de
        ld a,(V_X)
        and 7
        ld d,a
        ld a,c
        add a,a
        add a,a
        add a,a
        sub d                   ; first pixel (a negative one reads 249-255: outside, as 24 and on)
        ld b,8
.p:     cp 24
        jr nc,.n
        ld e,a
        push hl
        srl a
        add a,l
        ld l,a
        bit 0,e
        ld a,0x0F               ; an even pixel: its high nibble goes
        jr z,.e
        ld a,0xF0
.e:     and (hl)
        ld (hl),a
        pop hl
        ld a,e
.n:     inc a
        djnz .p
        pop de
        pop bc
        ret

; rowptr: C = row (0-20) -> DE = BUF + (row >= 16) * 0x100 + (row AND 15) * 8. A lost.
rowptr: ld a,c
        ld d,high BUF
        cp 16
        jr c,.lo
        inc d
.lo:    and 15
        add a,a
        add a,a
        add a,a
        ld e,a
        ret

; pair4: B = graphics byte, C = mask byte -> 4 pattern bytes at DE (E advances 4). HL, A lost.
pair4:  ld h,TGH
        ld l,b
        ld a,(hl)
        set 2,h
        ld l,c
        or (hl)
        ld (de),a
        inc e
        ld h,TGH+1
        ld l,b
        ld a,(hl)
        set 2,h
        ld l,c
        or (hl)
        ld (de),a
        inc e
        ld h,TGH+2
        ld l,b
        ld a,(hl)
        set 2,h
        ld l,c
        or (hl)
        ld (de),a
        inc e
        ld h,TGH+3
        ld l,b
        ld a,(hl)
        set 2,h
        ld l,c
        or (hl)
        ld (de),a
        inc e
        ret

; image: the figure's image into the build half's pattern slots of object V_I. A level slot's image is built once a
; level into its cache entry (whole, in the Enhanced set with the painting's colours); then the entry is uploaded as it
; is (nothing clipped) or copied and masked as the cells show (clipped). Other graphics are built as before.
; Interrupts stay on. The handler's 7FFD writes put the ROM back in MMU slot 0 (the Next resets slots 0 and 1 at every
; unlocked 7FFD write), so each piece of slot 0 work (paint's table reads, the copy into the cache, the upload from it)
; is done again whenever the handler's frame counter (0x7A60) moved during it.
        MACRO ICHK              ; Z: no interrupt since V_IC was taken. A, B lost
        ld a,(V_IC)
        ld b,a
        ld a,(0x7A60)
        cp b
        ENDM

image:  call slotno
        jp c,.raw
        add a,a
        ld b,a
        ld a,(V_MIR)
        or b
        ld (V_ENT),a
        ld a,(V_LEV)
        ld hl,V_CLEV
        cp (hl)
        jr z,.lev
        ld (hl),a               ; another level: every entry stale
        ld hl,CFLAG
        ld b,NENT
.cl:    ld (hl),0
        inc l
        djnz .cl
.lev:   ld a,(V_ENT)
        ld l,a
        ld h,high CFLAG
        ld a,(hl)
        or a
        jr nz,.hit
        ld a,(V_CLIP)           ; a miss: the whole image into BUF, its colours, kept
        push af
        xor a
        ld (V_CLIP),a
        call build
        pop af
        ld (V_CLIP),a
        call paint
.miss:  ld a,(0x7A60)
        ld (V_IC),a
        call centry
        ex de,hl
        ld hl,BUF
        ld bc,424
        ldir
        ICHK
        jr nz,.miss             ; an interrupt came: copied again
        ld a,(V_ENT)
        ld l,a
        ld h,high CFLAG
        ld (hl),1
        jr .clip
.hit:   ld a,(0x7A60)
        ld (V_IC),a
        call centry
        ld a,(V_CLIP)
        or a
        jr nz,.hc
        call uploadhl           ; nothing clipped: straight from the cache
        ICHK
        jr nz,.hit
        nextreg 0x50,0xFF
        ret
.hc:    ld de,BUF
        ld bc,424
        ldir
        ICHK
        jr nz,.hit
.clip:  nextreg 0x50,0xFF
        ld a,(V_CLIP)
        or a
        call nz,clipbuf
        ld hl,BUF
        jp uploadhl
.raw:   call build
        ld hl,BUF
        jp uploadhl

; slotno: A = the figure's graphics slot (0-67); CF set when its graphics are not a slot's start or the level is not
; 1-5 (then built as before). HL, DE lost.
slotno: ld a,(V_LEV)
        dec a
        cp 5
        ccf
        ret c
        ld hl,(V_G)
        ld de,0x10000-0xC26D
        add hl,de
        ccf
        ret c                   ; below 0xC26D
        add hl,hl
        ret c
        ld a,l
        or a
        scf
        ret nz                  ; not a slot's start
        ld a,h
        cp NSLOT
        ccf
        ret

; centry: MMU slot 0 = the cache page of entry V_ENT; HL = its 512 bytes (0x0000-0x1FFF). A lost. The game never
; touches 0x0000-0x1FFF; the handler's 7FFD writes put the ROM back there (image does the work again then).
centry: ld a,(V_ENT)
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,CPAGE
        nextreg 0x50,a
        ld a,(V_ENT)
        and 15
        add a,a
        ld h,a
        ld l,0
        ret

; clipbuf: BUF (a whole image) masked as its cells show, as build clips: the rows of a cell row with no cell shown
; cleared, those of one with some ANDed with its keep-mask
clipbuf: call kmask
        ld c,0                  ; row
.r:     ld a,(V_Y)
        and 7
        add a,c
        rrca
        rrca
        rrca
        and 3
        ld b,a                  ; its cell row
        add a,low CRF
        ld l,a
        ld h,high CRF
        ld a,(hl)
        cp 1
        jr z,.n                 ; every cell shown: kept
        push af
        call rowptr             ; DE = BUF row C
        pop af
        or a
        jr nz,.km
        ld b,8                  ; no cell shown: cleared
.z8:    ld (de),a
        inc e
        djnz .z8
        ld a,e
        add a,0x80-8
        ld e,a
        xor a
        ld b,4
.z4:    ld (de),a
        inc e
        djnz .z4
        jr .n
.km:    ld a,b                  ; some shown: ANDed with the row's keep-mask
        add a,a
        add a,b
        add a,a
        add a,a                 ; 12 x cell row
        add a,low KM
        ld l,a
        ld h,high KM
        ld b,8
.m8:    ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        djnz .m8
        ld a,e
        add a,0x80-8
        ld e,a
        ld b,4
.m4:    ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        djnz .m4
.n:     inc c
        ld a,c
        cp 21
        jr nz,.r
        ret

; paint: the Enhanced set's colours on BUF (a whole image just built). Its tables (OVPAGE: flag, the pen of each bank,
; an index by level and slot, the painted pixels) are empty in the default build: nothing done. Each body pixel
; (nibble 2 or 3) takes the figure kind's pen; then each painted pixel of (level, slot) its colour, mirrored with the
; image. What it needs from the tables (MMU slot 0) is copied to PLIST first, again when an interrupt came in between
; (the handler's 7FFD write puts the ROM in slot 0); the colours are applied from there. A, BC, DE, HL lost; MMU slot 0
; left on the ROM.
paint:  ld a,(0x7A60)
        ld (V_IC),a
        nextreg 0x50,OVPAGE
        ld a,(0)
        ld (PLIST),a            ; 1: the Enhanced set
        or a
        jr z,.got
        call bank
        inc a
        ld l,a
        ld h,0
        ld a,(hl)               ; the bank's pen
        ld (V_PEN),a
        ld a,(V_LEV)            ; the index entry: 32 + 3 x ((level - 1) x 68 + slot)
        dec a
        ld d,a
        ld e,NSLOT
        mul d,e
        ld a,(V_ENT)
        srl a
        add de,a
        ld h,d
        ld l,e
        add hl,hl
        add hl,de
        ld de,32
        add hl,de
        ld a,(hl)
        ld (PLIST+1),a          ; the list's page (0xFF: nothing painted)
        cp 0xFF
        jr z,.got
        add a,OVPAGE
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        nextreg 0x50,a          ; the list's page
        ex de,hl
        ld a,(hl)               ; entries: row x 4 + column, then 8 pixels' colours (4 bytes, high nibble first)
        inc hl
        ld (PLIST+2),a
        or a
        jr z,.got
        ld d,a
        ld e,5
        mul d,e
        ld b,d
        ld c,e
        ld de,PLIST+3
        ldir
.got:   ICHK
        jr nz,paint             ; an interrupt came: read again
        nextreg 0x50,0xFF
        ld a,(PLIST)
        or a
        ret z                   ; the default build
        ld a,(V_PEN)
        ld l,a
        rlca
        rlca
        rlca
        rlca
        ld h,a                  ; H = pen x 16, L = pen
        ld c,0
.row:   call rowptr
        ld b,12
.byte:  ld a,(de)
        and 0xE0
        cp 0x20
        jr nz,.hn               ; the high nibble is not 2 or 3
        ld a,(de)
        and 0x0F
        or h
        ld (de),a
.hn:    ld a,(de)
        and 0x0E
        cp 0x02
        jr nz,.ln
        ld a,(de)
        and 0xF0
        or l
        ld (de),a
.ln:    inc e
        ld a,b
        cp 5
        jr nz,.bn
        ld a,e
        add a,0x80-8            ; after the 8 bytes of P0 / P2: the 4 of P1 / P3
        ld e,a
.bn:    djnz .byte
        inc c
        ld a,c
        cp 21
        jr nz,.row
        ld a,(PLIST+1)
        cp 0xFF
        ret z                   ; nothing painted
        ld hl,PLIST+2
        ld b,(hl)
        inc hl
        inc b
        dec b
        ret z
.ent:   push bc
        ld a,(hl)
        inc hl
        ld c,a
        srl c
        srl c                   ; C = row
        and 3
        add a,a
        add a,a
        add a,a
        ld (V_PX),a             ; the column's first pixel
        call rowptr             ; DE = BUF row C
        ld b,0                  ; pixel
.px:    ld a,b
        srl a
        push hl
        add hl,a
        ld a,(hl)
        pop hl
        bit 0,b
        jr nz,.lo
        rrca
        rrca
        rrca
        rrca
.lo:    and 15
        jr z,.nx                ; not painted
        ld (V_NIB),a
        ld a,(V_PX)
        add a,b                 ; x
        ld c,a
        ld a,(V_MIR)
        or a
        ld a,c
        jr z,.nm
        neg
        add a,23                ; mirrored: 23 - x
.nm:    push de
        ld c,a
        srl a
        cp 8
        jr c,.p0
        add a,0x78              ; x 16-23: P1 / P3
.p0:    add a,e
        ld e,a
        ld a,(V_NIB)
        bit 0,c
        jr nz,.odd
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld a,(de)
        and 0x0F
        or c
        jr .wr
.odd:   ld c,a
        ld a,(de)
        and 0xF0
        or c
.wr:    ld (de),a
        pop de
.nx:    inc b
        ld a,b
        cp 8
        jr nz,.px
        inc hl
        inc hl
        inc hl
        inc hl
        pop bc
        djnz .ent
        ret

; uploadhl: HL = an image (P0, P1, then P2 and P3's first 40 bytes: 424 bytes) -> the build half's pattern slots of
; object V_I: by DMA, except within lines 246-255 (the frame interrupt at 248: the DMA holds the bus for longer than
; the interrupt's pulse lasts), or by OTIR, which an interrupt can stop. A, BC lost.
uploadhl: ld a,(V_HALF)
        or a
        jr z,.h0
        ld a,NOBJ
.h0:    push hl
        ld hl,V_I
        add a,(hl)
        add a,a
        ld bc,0x303B
        out (c),a
        ld a,(V_DMA)
        or a
        jr z,.cpu
        call line
        ld a,h
        or a
        jr nz,.dma
        ld a,l
        cp 246
        jr nc,.cpu
.dma:   pop hl
        ld (DMAPK+3),hl
        push hl
        ld hl,DMAPK
        ld bc,15*256+0x6B
        otir
        pop hl
        ret
.cpu:   pop hl
        push hl
        ld bc,0x005B
        otir                    ; P0, P1
        ld b,168
        otir                    ; P2, P3's first 40 bytes
        pop hl
        ret

; commit: show the recorded figures from the build half; hide the rest. A = 1 (0x76D4): then drop the records.
commit: ld (V_DROPR),a
        ld hl,OBJ               ; nothing to show and nothing on show (the title calls the copier every frame): no
        ld b,NOBJ               ; sprite writes, only the records dropped
.any:   ld a,(hl)
        cp 3
        jr z,.go
        ld a,l
        add a,16
        ld l,a
        djnz .any
        ld a,(V_ANY)
        or a
        jr nz,.go
        ld a,(V_DROPR)
        or a
        ret z
        ld hl,OBJ
        ld b,NOBJ
.clr:   ld (hl),0
        ld a,l
        add a,16
        ld l,a
        djnz .clr
        ret
.go:    xor a
        ld (V_ANY),a
        xor a
        ld (V_OI),a
        ld bc,0x303B
        out (c),a               ; sprite 0 (the pattern slot it also selects is not written here)
        ld c,0x57
        ld hl,OBJ
.ol:    ld a,(V_DROPR)
        or a
        ld a,(hl)
        jr z,.keep
        ld (hl),0               ; the recorded flags cleared
.keep:  cp 3
        jp nz,.hide
        push hl
        ld a,l
        or 6
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(de)               ; the check cell's dirty value now: its index or a later one, and 2 or more
        cp (hl)
        jp c,.h1
        cp 2
        jp c,.h1
        pop hl
        push hl
        ld a,l
        or 9
        ld e,a
        ld d,h
        ld a,(de)               ; +9 visible
        or a
        jr z,.wr
        inc e
        inc e
        ld a,(de)               ; +11 kept: a still figure, its sprites as they are
        or a
        jp nz,.shown
.wr:    ld a,l
        or 10
        ld e,a
        ld a,(de)               ; +10: the half of its image
        or a
        jr z,.s0
        ld a,NOBJ*2
.s0:    ld (V_SLOT),a
        call sel                ; this object's first sprite
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)               ; DE = X
        inc l
        push de
        ld e,(hl)
        inc l
        ld d,(hl)               ; DE = Y
        inc l
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_SB),a
        ld a,(V_OI)
        add a,a
        ld b,a
        ld a,(V_SLOT)
        add a,b
        or 0xC0
        ld (V_A3),a
        pop hl                  ; HL = X
        ld b,a
        ld a,0x80
        call spr                ; upper left: slot a, first half
        push hl
        ld a,16
        add a,l
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        ld a,(V_A3)
        ld b,a
        ld a,0xC0
        call spr                ; upper right: slot a, second half
        pop hl
        ld a,16
        add a,e
        ld e,a
        ld a,d
        adc a,0
        ld d,a
        ld a,(V_A3)
        inc a
        ld b,a
        ld a,0x80
        call spr                ; lower left: slot a + 1, first half
        ld a,16
        add a,l
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        ld a,(V_A3)
        inc a
        ld b,a
        ld a,0xC0
        call spr                ; lower right: slot a + 1, second half
.shown: ld a,1
        ld (V_ANY),a
        pop hl
        push hl
        ld a,l
        or 9
        ld l,a
        ld (hl),1               ; +9: visible
        inc l
        inc l
        inc l
        ld (hl),0               ; +12: not pending
        pop hl
        jp .nx
.h1:    pop hl
.hide:  push hl                 ; hidden: written only when it was visible
        ld a,l
        or 12
        ld l,a
        ld (hl),0               ; +12: not pending
        ld a,l
        and 0xF0
        or 9
        ld l,a
        ld a,(hl)
        ld (hl),0
        pop hl
        or a
        jr z,.nx
        call sel
        ld b,4
.hl:    xor a
        out (c),a
        out (c),a
        out (c),a
        ld a,0x40
        out (c),a
        xor a
        out (c),a
        djnz .hl
.nx:    ld a,l
        add a,16
        ld l,a
        ld a,(V_OI)
        inc a
        ld (V_OI),a
        cp NOBJ
        jp nz,.ol
        ret

; sel: select object V_OI's first sprite (4 V_OI) for the attribute port; C = 0x57 after. A, B lost.
sel:    ld a,(V_OI)
        add a,a
        add a,a
        ld bc,0x303B
        out (c),a
        ld c,0x57
        ret

; spr: one 4-bit anchor sprite. HL = X, DE = Y (9 bits each), B = attribute 3, A = attribute 4 without Y8,
; C = 0x57. A lost.
spr:    push af
        out (c),l
        out (c),e
        ld a,(V_SB)
        or h
        out (c),a
        out (c),b
        pop af
        or d
        out (c),a
        ret

; the colour table: 5 levels x NSLOT graphics slots -> palette bank (written by rick_dangerous_2.py)
coltab: ds 5*NSLOT

rom_end:
        ASSERT rom_end <= 0x3D00
        SAVEBIN "r2_rom.bin", rom_start, rom_end - rom_start

; ---- set-up, run by the stub at 0xD000 (its bank at 0xC000): palette, patterns cleared, all sprites hidden ----
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,pal
        ld b,0
.pb:    ld a,(hl)               ; 16 banks x 16 (the default: transparent, the black line, the bank's colour twice;
        inc hl                  ; the Enhanced set: the painting's 16 in every bank)
        nextreg 0x41,a
        djnz .pb
        nextreg 0x4B,0          ; 4-bit index 0 transparent
        nextreg 0x1C,2          ; sprite clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        ld bc,0x303B
        xor a
        out (c),a
        ld c,0x5B
        ld d,64
.cp:    ld b,0
.cpb:   out (c),a
        djnz .cpb
        dec d
        jr nz,.cp
        ld bc,0x303B
        out (c),a
        ld c,0x57
        ld d,128
.cs:    out (c),a
        out (c),a
        out (c),a
        ld e,0x40
        out (c),e
        out (c),a
        dec d
        jr nz,.cs
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        nextreg 0x52,HP         ; the hook state: uploads by DMA or OTIR, the DMA program
        ld bc,0x243B
        ld a,0xC0
        out (c),a
        inc b
        in a,(c)
        and 1
        jr nz,.cpu              ; hardware IM2 mode: OTIR (a DMA could wait under DI)
        dec b
        ld a,1
        out (c),a
        inc b
        in a,(c)                ; NR 1: the core's version, major x 16 + minor
        cp 0xFF
        jr z,.cpu
        cp 0x30
        jr c,.cpu               ; before core 3.0: OTIR
        ld a,1
        jr .dm
.cpu:   xor a
.dm:    ld (V_DMA),a
        ld hl,dmapk
        ld de,DMAPK
        ld bc,dmapk_end-dmapk
        ldir
        nextreg 0x52,GP2
        ld bc,0x243B            ; 0x243B on NR 7: the draw hooks read the caller's speed from 0x253B alone
        ld a,7
        out (c),a
        ret
dmapk:  db 0x83,0xC3,0x7D       ; disable, reset, WR0: A -> B, A's address and the length follow
        dw 0                    ; the source (each upload writes it)
        dw 424
        db 0x14,0x28,0xAD       ; A memory, incrementing; B I/O, fixed; continuous, B's address follows
        dw 0x005B
        db 0x82,0xCF,0x87       ; stop at the end, load, enable
dmapk_end:
pal:    ds 256                  ; 16 banks x 16 RRRGGGBB colours, written by rick_dangerous_2.py
setup_end:
        SAVEBIN "r2_setup.bin", setup, setup_end - setup

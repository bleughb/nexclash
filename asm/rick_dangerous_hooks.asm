; Rick Dangerous (Firebird / Core Design 1989), the 128K run - every figure becomes 4-bit hardware sprites;
; scenery, HUD and text stay on the ULA. Facts and design: games/rick_dangerous.md.
;
; The game composes an update in character cells. 0xA749 walks the twelve 30-byte object records from 0xEAA7
; (0xA2F6 each). A figure gets a fresh block of 3 or 4 columns x 3 or 4 rows of composite cells (8 bytes at
; 0x5CF0 + 8 x index; the counter 0xA746 restarts at 2 each update, cells numbered down each column): each is a
; copy of the cell's tile or of the composite already there, and the dirty map 0x6C00 + cell takes the index. A
; cell whose tile is foreground (0x5C00 + tile AND 0x78) gets a junk index and keeps its tile: the figure is
; behind it. The masked draw (aligned 0xA472, shifted 0xA6AD) then ANDs the mask and ORs the graphics into the
; block through IY. After the next interrupt the copier 0xA267 (0xA83E with attributes, at a room change) puts
; every cell whose dirty value is 2 or more on the screen and marks it 1; a 1 is restored from its tile next time.
;
; Method:
; - the seven stores of the masked draw, LD (IY+d),A (0x77), become loads of the same address (0x7E: the same
;   T-states and memory contention): the composites keep the scenery, so the ULA never shows a figure;
; - at the draw's entry, after its DI (0xA427 aligned, 0xA5EA shifted; the displaced LD (nn),SP replayed), the
;   hook records the figure: which of its cells the copier will show (dirty == the cell's index), its colour (its
;   kind's: a table by graphics address) and its 32 x 32 4-bit pattern set, built from the game's graphics and
;   mask (the Enhanced set: the painting's colours) with the cells not shown cleared, uploaded into the half of
;   pattern RAM not on show (skipped when that half already holds the same image);
;   the first figure of an update (index 2) drops the records of the last;
; - at the copier's entry (0xA267, 0xA83E; the displaced LD A,0xFF / LD (0x6F00),A replayed) the commit shows the
;   figures recorded since the last 0xA267 copy (object i = sprites 4i..4i+3: later objects on top) and hides the
;   rest. 0xA267 marks the composites 1, so its commit then drops the records and flips the build half; 0xA83E keeps
;   them (a room scroll redraws the screen two or three times from the same composites);
; - a room scroll moves every composite of the dirty map 4 rows up (0xAE80) or down (0xAEA4): the hook there moves
;   the recorded figures 32 pixels the same way (a figure wholly above the screen is hidden);
; - the screen clear 0xAB0D (the menu, a level's text screen) and the game over box (0xE385) hide every figure.
; Memory: code in alt ROM images 0 and 1 from 0x2800 (tables 0x2000-0x27FF, written by rick_dangerous.py; the
; game never reads the ROM); state, stack and the pattern buffer in Next page HP at MMU slot 6 while a hook runs.
; Interrupts are off in every hook: the draw hooks run under the game's own DI, the commit saves IFF and
; disables them. The game's slot 6 is page 0 whenever a hook runs (its 7FFD writes all end in bank 0).

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; state page, MMU slot 6 while a hook runs
OVPAGE  EQU 28                  ; 2 pages (bank 14): the painting's override tables (the Enhanced set; empty by default)
IMGPAGE EQU 30                  ; 7 pages (banks 15-18): the Enhanced images of the 54 graphics slots, both mirrors
NIMG    EQU 54                  ; (entry 2 x kind + mirror, 512 bytes each, 16 a page; empty by default)
NKIND   EQU 56                  ; the kind table: 54 graphics slots from 0x8401 (126 bytes apart), 0x6A80, 0x7080
V_KIX   EQU 0xC0F0              ; kind: the figure's entry in the kind table (0xFF: none)
V_PX    EQU 0xC0F1              ; paint: the entry's first pixel (column x 8)
V_NIB   EQU 0xC0F2              ; paint: the pixel's colour
V_PEN   EQU 0xC0F3              ; paint: the kind's pen (the Enhanced set's body colour)
GP6     EQU 0                   ; the game's page at slot 6 (bank 0 low)
NOBJ    EQU 12

TGH     EQU 0x20                ; 0x2000-0x23FF: graphics byte -> pattern byte j (nibble 2 per set bit), table j at 0x2000 + 256j
                                ; 0x2400-0x27FF: mask byte -> pattern byte j (nibble 1 per clear bit), table j at 0x2400 + 256j

; ---- state page at 0xC000 (zero at start) ----
V_SP    EQU 0xC000              ; (2) the game's SP while a hook runs
V_SPD   EQU 0xC002              ; the caller's CPU speed (hlib_speed latch)
V_HALF  EQU 0xC003              ; pattern half the records upload into (0 / 1); flipped by the 0xA267 commit
V_I     EQU 0xC004              ; record: object index
V_X     EQU 0xC005
V_Y     EQU 0xC006              ; (2) 9-bit y (screen row + 64)
V_G     EQU 0xC008              ; (2) graphics address
V_MIR   EQU 0xC00A              ; 1 = mirrored
V_COLS  EQU 0xC00B              ; 3 aligned, 4 shifted
V_ROWS  EQU 0xC00C              ; 3, or 4 when y AND 4
V_IDX   EQU 0xC00D              ; composite index of the block's first cell
V_ALLOC EQU 0xC00E              ; (2) bit column * 4 + row = the cell got a composite (V_X .. here: the record's inputs)
EXTSZ   EQU 11
V_BASE  EQU 0xC035              ; (2) dirty-map address of the block's first cell
V_CUR   EQU 0xC037              ; running cell index
V_CLIP  EQU 0xC038              ; 1 = a cell is clipped
V_KEY   EQU 0xC012              ; 6: this figure's image key
V_FY0   EQU 0xC018              ; clip: first and last figure row and column
V_FY1   EQU 0xC019
V_FX0   EQU 0xC01A
V_FX1   EQU 0xC01B
V_RB    EQU 0xC020              ; 6: the row's graphics / mask bytes
V_DROP  EQU 0xC028              ; diagnostic: records that were not an object
V_SLOT  EQU 0xC029              ; commit: pattern slot of object 0 in the half shown
V_OI    EQU 0xC02A              ; commit: object index
V_SB    EQU 0xC02B              ; commit: palette bank << 4
V_A3    EQU 0xC02C              ; commit: attribute 3 of the upper sprites
V_DROPR EQU 0xC02D              ; commit: 1 = drop the records after (0xA267)
V_DC    EQU 0xC02E              ; (2) shift: dirty-map change
V_DY    EQU 0xC030              ; (2) shift: y change
V_SHIFT EQU 0xC034              ; derive: 1 = after a shift
V_MASK  EQU 0xC03A              ; (2) the current cell's bit
V_SHOWN EQU 0xC03C              ; the half the last commit showed
OBJ     EQU 0xC100              ; NOBJ x 16: +0 flags (bit 0 recorded, bit 1 shown), +1 X lo, +2 X8, +3 Y lo, +4 Y8,
                                ; +5 palette bank, +6 (2) check cell, +8 its index
KEYS    EQU 0xC200              ; 24 x 8: half h, object i at KEYS + (h*12+i)*8: the 6-byte key of its slots
CELLV   EQU 0xC700              ; 16: cell k*4+r: 0 unused, 1 shown, 2 clipped (no composite, or a HUD cell the copier
                                ; keeps), 3 a composite off the screen
EXT     EQU 0xC800              ; NOBJ x 16: the record's inputs (V_X .. V_ALLOC, EXTSZ bytes), for a scroll's shift
BUF     EQU 0xC400              ; 512: patterns P0 (rows 0-15, x 0-15), P1 (x 16-31), P2 (rows 16-31), P3
HSTK    EQU 0xC700              ; hook stack top (0xC600-0xC6FF)

        INCLUDE "lib/hlib_speed.asm"     ; macros only
        INCLUDE "lib/hlib_iff.asm"       ; macros only

        ORG 0x2800
rom_start:

; ---- the masked draw's entry: record the figure, the displaced LD (nn),SP, back ----
        MACRO DRAWHOOK spv, ncol, back
        ld (spv),sp
        nextreg 0x56,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push af
        push bc
        push de
        push hl
        ld a,ncol
        call record
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x56,GP6
        jp back
        ENDM

e_al:   DRAWHOOK 0xA490, 3, 0xA42B
e_sh:   DRAWHOOK 0xA6D6, 4, 0xA5EE

; ---- the copier's entry: commit, then the displaced LD A,0xFF / LD (0x6F00),A, back ----
        MACRO COPYHOOK back, drop
        push af                 ; on the game's stack (below its SP: dead)
        HLIB_IFF_DI
        push af                 ; P/V = the caller's IFF
        nextreg 0x56,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        ld a,drop
        call commit
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x56,GP6
        pop af
        HLIB_IFF_EI
        pop af
        ld a,0xFF
        ld (0x6F00),a
        jp back
        ENDM

e_cp:   COPYHOOK 0xA26C, 1
e_rd:   COPYHOOK 0xA843, 0

; ---- a room scroll's dirty-map shift: move the records, then the displaced LD A,0xFF / LD (nn),A, back ----
        MACRO SHIFTHOOK dy, cell, mark, back
        push af
        HLIB_IFF_DI
        push af
        nextreg 0x56,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        ld bc,dy
        ld de,cell
        call shift
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x56,GP6
        pop af
        HLIB_IFF_EI
        pop af
        ld a,0xFF
        ld (mark),a
        jp back
        ENDM

e_su:   SHIFTHOOK 0x10000-32, 0x10000-128, 0x7000, 0xAE85
e_sd:   SHIFTHOOK 32, 128, 0x6AFF, 0xAEA9

; ---- the screen clear 0xAB0D (the menu, a level's text screen): every figure hidden, the records dropped; then the
; displaced LD HL,0x4000, back ----
e_cl:   push af
        HLIB_IFF_DI
        push af
        nextreg 0x56,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        call clsbody
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x56,GP6
        pop af
        HLIB_IFF_EI
        pop af
        ld hl,0x4000
        jp 0xAB10

; ---- the game over box over the play area (0xE385 CALL 0xAA97, its first line): every figure hidden first (default 5:
; sprites off while a message window is up); then on to the printer, which returns to 0xE388 ----
e_go:   push af
        HLIB_IFF_DI
        push af
        nextreg 0x56,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_SPEED_IN V_SPD
        push bc
        push de
        push hl
        call gobody
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_SPD
        ld sp,(V_SP)
        nextreg 0x56,GP6
        pop af
        HLIB_IFF_EI
        pop af
        jp 0xAA97

gobody: jp clsbody

clsbody: ld hl,OBJ
        ld b,NOBJ
.c:     ld (hl),0
        ld a,l
        add a,16
        ld l,a
        djnz .c
        ld a,1
        jp commit

; ---- record: A = columns; IX = the object, IY = its block's first composite byte + (y AND 7) ----
record: ld (V_COLS),a
        push ix
        pop hl
        ld de,0x10000-0xEAA7
        add hl,de               ; 30 x object index
        ld c,0
.div:   ld a,l
        sub 30
        ld e,a
        ld a,h
        sbc a,0
        jr c,.dq
        ld h,a
        ld l,e
        inc c
        jr .div
.dq:    ld a,l
        or a
        jr nz,.bad              ; not a record start
        ld a,c
        cp NOBJ
        jr c,.ok
.bad:   ld hl,V_DROP
        inc (hl)
        ret
.ok:    ld (V_I),a
        ld a,(ix+1)
        ld (V_X),a
        ld l,(ix+2)
        ld h,(ix+3)
        ld (V_Y),hl
        ld e,(ix+4)
        ld d,(ix+5)
        ld (V_G),de
        ld a,(ix+6)
        and 1
        ld (V_MIR),a
        ld a,l
        and 4
        ld a,3
        jr z,.r3
        inc a
.r3:    ld (V_ROWS),a
        ; first index = (IY - (y AND 7) - 0x5CF0) / 8
        push iy
        pop hl
        ld a,(V_Y)
        and 7
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld de,0x10000-0x5CF0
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
        jr nz,.same             ; the first figure of an update: the last update's records go
        ld hl,OBJ
        ld b,NOBJ
.drop:  ld (hl),0
        ld a,l
        add a,16
        ld l,a
        djnz .drop
.same:
        call setbase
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
        ld de,32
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
        ; the record's inputs, kept for a room scroll's shift
        call extent
        ld de,V_X
        ex de,hl
        ld bc,EXTSZ
        ldir
        xor a
        jp derive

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

; setbase: V_BASE = HL = dirty address of the first cell = 0x6B00 + (y AND 0x1F8) * 4 + x / 8
setbase: ld hl,(V_Y)
        ld a,l
        and 0xF8
        ld l,a
        add hl,hl
        add hl,hl
        ld a,(V_X)
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld de,0x6B00
        add hl,de
        ld (V_BASE),hl
        ret

; derive: from the record's inputs (V_X .. V_ALLOC, V_I): the cell states, the object's entry, the image. A = 0 at a
; draw (colour and check cell from this state); A = 1 after a room scroll's shift (colour kept, check cell moved by
; V_DC; the screen's attributes are not redrawn yet).
derive: ld (V_SHIFT),a
        call setbase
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
        ld a,h
        sub 0x6C
        cp 3
        ld e,3
        jr nc,.st               ; a composite off the screen (the screen edge clips it; a scroll can bring it in)
        ld e,1
        ld a,h                  ; row 1: the copier's 0xA8C9 keeps the HUD cells (dirty entries zeroed)
        cp 0x6C
        jr nz,.st
        ld a,l
        sub 0x21
        cp 30
        jr nc,.st
        call hudcell
        jr nc,.st               ; shown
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
        ld a,(V_SHIFT)
        or a
        jr z,.new               ; a draw
        ld a,(hl)
        cp 3
        jr z,.sh                ; shown before the shift: kept
.new:   ld (hl),1               ; recorded, not shown (yet)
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
        jr .xy
.sh:    push hl                 ; after a shift: still a shown cell? then move the check cell
        call colour
        pop hl
        jr nc,.sh1
        ld (hl),1               ; nothing on the screen any more: not shown
        ret
.sh1:   ld a,l
        or 6
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)
        ex de,hl
        ld bc,(V_DC)
        add hl,bc
        ex de,hl
        ld (hl),d
        dec l
        ld (hl),e
.xy:    ld a,l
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
        ld de,(V_Y)             ; Y = y - 32 (9 bits)
        ex de,hl
        ld bc,0x10000-32
        add hl,bc
        ex de,hl
        ld (hl),e
        inc l
        ld a,d
        and 1
        ld (hl),a
        ; the image: key, then build + upload unless the build half's slots hold it
        call key
        call slotkey            ; HL = the key slot of (build half, object)
        ld de,V_KEY
        ld a,(V_G+1)
        cp 0x80
        jr c,.mut               ; graphics below 0x8000 can change (0x6A80): always built
        ld b,6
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
        ld bc,6
        ldir                    ; the slot's new key
        jr .bld
.mut:   ld b,6
        xor a
.mz:    ld (hl),a               ; key 0: never matches
        inc l
        djnz .mz
.bld:   call paint              ; the image: built (the Enhanced set: its painted image, or built and painted)
        ld a,(V_CLIP)
        or a
        call nz,clip
        jp upload

; hudcell: A = dirty address - 0x6C21 (0-29) -> CF set when the copier's 0xA8C9 zeroes that entry: the score
; (columns 1-6) and as many icons as there are bullets (0xA980, from column 9), dynamite (0xA971, from column 17)
; and lives (0xA962, from column 25), six at most each. E kept.
hudcell: cp 6
        ret c
        push bc
        ld c,a
        ld b,8
        ld a,(0xA980)
        call .one
        jr c,.y
        ld b,16
        ld a,(0xA971)
        call .one
        jr c,.y
        ld b,24
        ld a,(0xA962)
        call .one
.y:     pop bc
        ret
.one:   push de
        cp 7
        jr c,.c6
        ld a,6
.c6:    add a,b
        ld d,a                  ; the end of the icons
        ld a,c
        cp b
        jr c,.no
        cp d
        pop de
        ret
.no:    pop de
        or a
        ret

; key: V_KEY = graphics (2), mirror | 0x80 when clipped, then (x AND 7) | (y AND 7) << 3 and the 16-bit mask of
; the cells on the screen not shown (zero when nothing is clipped)
key:    ld hl,(V_G)
        ld (V_KEY),hl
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
        jr nz,.m1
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

; slotkey: HL = KEYS + (build half * 12 + object) * 8. A lost.
slotkey: ld a,(V_HALF)
        or a
        jr z,.h0
        ld a,NOBJ
.h0:    ld hl,V_I
        add a,(hl)
        add a,a
        add a,a
        add a,a
        add a,low KEYS
        ld l,a
        ld a,high KEYS
        adc a,0
        ld h,a
        ret

; colour: the check cell (the shown cell holding the figure's centre, else the first shown cell) -> HL = its dirty
; address, C = its index; A = the figure kind's palette bank (kind); CF set = no cell shown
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
        call kind               ; A = the figure kind's palette bank
        pop hl
        pop bc                  ; B = the index
        ld c,b
        or a                    ; CF clear
        ret

; kind: A = the palette bank of the figure's kind (V_G in the kind table: kindtab, written by rick_dangerous.py from
; docs/profiles/rick_dangerous_kinds.json), the fallback bank 15 for graphics it does not name; V_KIX = the entry
; (0xFF: none). BC, DE, HL lost.
kind:   ld de,(V_G)
        ld hl,kindtab
        ld b,NKIND
        ld c,0
.k:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n1
        ld a,(hl)
        cp d
        jr z,.hit
.n1:    inc hl
        inc hl
        inc c
        djnz .k
        ld a,0xFF
        ld (V_KIX),a
        ld a,15
        ret
.hit:   ld a,c
        ld (V_KIX),a
        inc hl
        ld a,(hl)
        ret

; build: BUF rows 0-20, x 0-23 from the graphics (the rest of BUF stays zero)
build:  ld hl,(V_G)
        ld de,BUF
        ld a,21
.row:   push af
        push de
        ld de,V_RB
        ld bc,6
        ldir
        push hl
        ld a,(V_MIR)
        or a
        jr nz,.mir
        ; stored: x 0-7 = byte 2 (mask 3), x 8-15 = byte 1 (mask 5), x 16-23 = byte 0 (mask 4)
        pop hl
        pop de
        push hl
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
        jr .next
.mir:   ; mirrored: x 0-7 = byte 0 reversed (mask 4), x 8-15 = byte 1 (mask 5), x 16-23 = byte 2 (mask 3)
        pop hl
        pop de
        push hl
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
.next:  ld a,e                  ; DE = this row's P + 0x84: the next row's start
        sub 0x84-8
        ld e,a
        pop hl
        pop af
        cp 6                    ; row 15 done: rows 16-20 in P2 / P3
        jr nz,.n16
        ld de,BUF+0x100
.n16:   dec a
        jr nz,.row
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

; clip: clear in BUF the pixels of every cell on the screen the copier will not show
clip:   ld c,0                  ; cell k * 4 + r
.cl:    ld l,c
        ld h,high CELLV
        ld a,(hl)
        cp 2
        jr nz,.nx
        ; rows: 8r - (y AND 7) .. +7, within 0-20
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_Y)
        and 7
        neg
        add a,b                 ; first row (signed)
        call span
        cp 21
        jr c,.y1
        ld a,20
.y1:    ld (V_FY1),a
        ld a,e
        ld (V_FY0),a
        cp 21
        jr nc,.nx
        ; columns: 8k - (x AND 7) .. +7, within 0-23
        ld a,c
        and 0x0C
        add a,a
        ld b,a
        ld a,(V_X)
        and 7
        neg
        add a,b
        call span
        cp 24
        jr c,.x1
        ld a,23
.x1:    ld (V_FX1),a
        ld a,e
        ld (V_FX0),a
        cp 24
        jr nc,.nx
        push bc
        call clrect
        pop bc
.nx:    inc c
        ld a,c
        cp 16
        jr nz,.cl
        ret

; span: A = first of 8 (signed, -7..31) -> E = max(0, A), A = A + 7 (A + 7 < 0 never happens: -7 + 7 = 0)
span:   ld e,a
        add a,7
        bit 7,e
        ret z
        ld e,0
        ret

; clrect: clear rows V_FY0..V_FY1, columns V_FX0..V_FX1 of BUF
clrect: ld a,(V_FY0)
.ry:    push af
        ; row base: BUF + (row >= 16) * 0x100 + (row AND 15) * 8
        ld h,high BUF
        cp 16
        jr c,.lo
        inc h
.lo:    and 15
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(V_FX0)
        ld b,a
.rx:    ld a,b
        push hl
        cp 16
        jr c,.l16
        set 7,l
.l16:   and 15
        srl a
        add a,l
        ld l,a
        bit 0,b
        ld a,(hl)
        jr nz,.odd
        and 0x0F
        jr .wr
.odd:   and 0xF0
.wr:    ld (hl),a
        pop hl
        ld a,(V_FX1)
        cp b
        jr z,.rxe
        inc b
        jr .rx
.rxe:   pop af
        ld b,a
        ld a,(V_FY1)
        cp b
        ret z
        ld a,b
        inc a
        jr .ry

; upload: BUF -> the two 256-byte pattern slots of (build half, object); rows 21-31 are always zero and not sent
upload: ld a,(V_HALF)
        or a
        jr z,.h0
        ld a,NOBJ
.h0:    ld hl,V_I
        add a,(hl)
        add a,a
        ld bc,0x303B
        out (c),a
        ld hl,BUF
        ld bc,0x005B
        otir                    ; P0, P1
        ld b,40
        otir                    ; P2 rows 0-4 (rows 5-15 of P2 and P3 stay zero: the set-up cleared them, no image has them)
        inc a
        or 0x80                 ; P3: the second slot's second half
        ld bc,0x303B
        out (c),a
        ld hl,BUF+0x180
        ld bc,0x285B
        otir
        ret

; commit: show the recorded figures from the build half; hide the rest. A = 1 (0xA267): then drop the records
; and flip the build half.
commit: ld (V_DROPR),a
        ld a,(V_HALF)
        ld (V_SHOWN),a          ; the half this copy shows
        or a
        jr z,.h0
        ld a,NOBJ*2
.h0:    ld (V_SLOT),a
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
        pop hl
        jp .nx
.h1:    pop hl
.hide:  ld b,4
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
        ld a,(V_DROPR)
        or a
        ret z
        ld a,(V_HALF)
        xor 1
        ld (V_HALF),a
        ret

; shift: BC = the y change, DE = the dirty-map change: every figure recorded moves with the composites;
; its cell states are derived again (a cell carried into the HUD row or onto the screen), the image rebuilt if they
; changed; one with no cell left on the screen is hidden
shift:  ld (V_DC),de
        ld (V_DY),bc
        ld a,(V_SHOWN)          ; the sprites on show keep their slots until the next copy: the moved figures'
        xor 1                   ; images go to the half not on show, which that copy then shows
        ld (V_HALF),a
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
        call extent             ; the record's inputs back, y moved
        ld de,V_X
        ld bc,EXTSZ
        ldir
        ld hl,(V_Y)
        ld bc,(V_DY)
        add hl,bc
        ld (V_Y),hl
        call extent
        ex de,hl
        ld hl,V_X
        ld bc,EXTSZ
        ldir
        ld a,1
        call derive
.sn:    ld a,(V_I)
        inc a
        cp NOBJ
        jr nz,.sl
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

; paint: the figure's whole image into BUF (before clipping). The default build (the OVPAGE flag 0): built. The
; Enhanced set: a graphics slot's image is copied in from IMGPAGE (painted by rick_dangerous.py as below); graphics in
; RAM are built, then painted: each body pixel (nibble 2 or 3) takes the kind's pen (OVPAGE: the pen of each bank),
; then each painted pixel of its kind entry (OVPAGE's index and lists) its colour, mirrored with the image. Interrupts
; are off in every hook here, so MMU slot 0 may hold a table page. A, BC, DE, HL lost.
paint:  nextreg 0x50,OVPAGE
        ld a,(0)
        or a
        jr nz,.enh
        nextreg 0x50,0xFF
        jp build                ; the default build
.enh:   call kind               ; A = bank, V_KIX = the kind entry
        ld b,a
        ld a,(V_KIX)
        cp NIMG
        jr nc,.raw              ; graphics in RAM, or no kind: built, then painted
        add a,a
        ld c,a
        ld a,(V_MIR)
        or c                    ; the entry: 2 x kind + mirror
        ld c,a
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,IMGPAGE
        nextreg 0x50,a
        ld a,c
        and 15
        add a,a
        ld h,a
        ld l,0                  ; HL = its 512 bytes at MMU slot 0
        ld de,BUF
        ld bc,512
        ldir
        jp .out
.raw:   push bc
        call build
        pop af                  ; the bank
        inc a
        ld l,a
        ld h,0
        ld a,(hl)               ; the bank's pen
        ld (V_PEN),a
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
        ld a,(V_KIX)            ; the index entry: 32 + 3 x kind
        cp 0xFF
        jp z,.out
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,32
        add hl,de
        ld a,(hl)
        cp 0xFF
        jp z,.out               ; nothing painted
        add a,OVPAGE
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        nextreg 0x50,a          ; the list's page
        ex de,hl
        ld b,(hl)               ; entries: row x 4 + column, then 8 pixels' colours (4 bytes, high nibble first)
        inc hl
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
        ld (V_PX),a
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
.out:   nextreg 0x50,0xFF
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

; the kind table: NKIND x (graphics address, palette bank), written by rick_dangerous.py
kindtab: ds 3*NKIND

rom_end:
        ASSERT rom_end <= 0x3D00
        SAVEBIN "rd_rom.bin", rom_start, rom_end - rom_start

; ---- set-up, run by the stub at 0xD000 (its bank at 0xC000): palette, patterns cleared, all sprites hidden ----
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,pal
        ld b,0
.pb:    ld a,(hl)               ; 16 banks x 16 (the default: transparent, the black line, the kind's colour twice;
        inc hl                  ; the Enhanced set: the painting's palette of each bank's group)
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
        ret
pal:    ds 256                  ; 16 banks x 16 RRRGGGBB colours, written by rick_dangerous.py
setup_end:
        SAVEBIN "rd_setup.bin", setup, setup_end - setup

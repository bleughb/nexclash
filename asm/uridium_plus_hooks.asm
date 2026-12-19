; Uridium Plus (48K, a variant of Hewson's Uridium with its code moved) - every moving figure as hardware sprites
; (games/uridium_plus.md). Same design as the plain game's engine, written against this dump's own named sites
; (docs/sites/uridium_plus.json): no game address stands in this file, every one is a SITE_* name.
; The game redraws its 26 x 16 cell playfield every update from a display list (96 bytes a row, SITE_LOCAL_DISPLAYLIST_BASE)
; with run-time built code; the list's cells point at 8-byte tiles. Figures are composed into dynamic tiles
; (SITE_LOCAL_DYNAMIC_TILES up) by two composers: the masked one ((scenery AND m) XOR d per line, the pairs d, m popped
; from the graphic) and its mirror twin (m and d through the game's bit-reversal table), which also put the dynamic
; tile's address in the cell. The Manta's shots are display-list entries that write three screen bytes (0x00, 0x7E, 0x00)
; after their cell is drawn.
; The patch:
; - the composers' AND/XOR become NOP NOP (masked) and CP (HL) CP (HL) (mirror, same 7 T): the dynamic tile then holds
;   the scenery alone, everything else the composers do stays (the cell pointer, the tile pointer, their operands);
; - the hook at each composer call (object call site, Manta set-up site) makes the figure's 4-bit patterns from the
;   pairs the composer is about to pop (ink where m = 0 and d = 1 or where d = 1, black where m = 0 and d = 0,
;   see-through where m = 1 and d = 0) in the pattern set of this render, queues its sprites, then runs the
;   composer at 28 MHz with its return address replaced: the continuation waits for the original's time
;   (card patch.pace-limiter) and returns where the game's CALL would;
; - the shot entries' three stores become CP (HL) (same 7 T); the commit queues a sprite for every shot the
;   display list it shows holds (the row-end slot, chains of shot nodes);
; - the copier's step into row 8 (the beam is outside the playfield from 51,968 T to 93,184 T after the update's
;   interrupt and the step comes at 71,400 to 73,600 T) writes the queued sprites' attributes, hides the rest and starts
;   the next render's queue in the other pattern set: the figures change in the same frame as the scenery;
; - the screen clear (every text screen) turns the sprite layer off; the next commit turns it on.
; All hooks but the clear run inside the game's update, interrupts off; the clear's site is after its DI.
; Code: entries in the 48K ROM's free bytes at 0x386E (alt ROM image 1); the figure work, the commit and the pace
; library in the state page (page 21), mapped at slot 3 inside the hooks only; the setup runs once from the stub.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
SCREEN_CLEAR_RESUME EQU SITE_SCREEN_CLEAR + 3
STATE   EQU 21          ; state page, at slot 3 (0x6000) inside the hooks
ULA1    EQU 11          ; bank 5's upper page, slot 3's own
REVH    EQU SITE_LOCAL_REVERSAL_TABLE >> 8      ; the game's bit-reversal table's page
SPX0    EQU 32 + 3 * 8  ; sprite x of the playfield's column 0 (screen column 3)
SPY0    EQU 32 + 5 * 8  ; sprite y of its row 0 (screen row 5)
DLROW0  EQU SITE_LOCAL_DISPLAYLIST_BASE + 2    ; display list row 0's first cell pointer
DLSLOT  EQU SITE_LOCAL_DISPLAYLIST_BASE + 0x54  ; row 0's row-end slot (a routine word, shot chains hang off it)
ROW8H   EQU (SITE_LOCAL_DISPLAYLIST_BASE + 8 * 96) >> 8   ; high byte of row 8's start
SHOTPAT EQU 127         ; the shot's 4-bit pattern (made by the setup)
PAL_SHOT EQU 6 << 4

; state page (SLOT3 inside the hooks)
SLOT3   EQU 0x6000      ; not-address: Next MMU slot 3, where the state page is mapped (hook memory, not game memory)
T1      EQU SLOT3 + 0x1000      ; 4 x 256: byte v -> pattern byte k (pixels 2k, 2k + 1): 1 where v's bit is set
T2      EQU SLOT3 + 0x1400      ; 4 x 256: the same with 2
KIND    EQU SLOT3 + 0x1800      ; not-address: offset in the state page. 256: a descriptor's low byte -> palette offset << 4
PEND    EQU SLOT3 + 0x1900      ; queued sprites: 5 attribute bytes each, at most 64
V_SPD   EQU SLOT3 + 0x1E00      ; the caller's speed
V_N     EQU SLOT3 + 0x1E01      ; sprites queued by this render
V_OLDN  EQU SLOT3 + 0x1E02      ; sprites the last commit showed
V_SET   EQU SLOT3 + 0x1E03      ; this render's pattern set: 0 or 32
V_NF    EQU SLOT3 + 0x1E04      ; figures made by this render
V_DROP  EQU SLOT3 + 0x1E05      ; figures and shots left out (no room): the verifier reads it
V_SVSP  EQU SLOT3 + 0x1E06      ; 2: the copier's SP while the commit runs
V_COLS  EQU SLOT3 + 0x1E08      ; columns of the figure being made
V_LINES EQU SLOT3 + 0x1E09      ; its lines (rows x 8)
V_RV    EQU SLOT3 + 0x1E0A      ; the column being sent goes through the reversal table
V_REV   EQU SLOT3 + 0x1E0B      ; bit k: column k reversed
V_SRC   EQU SLOT3 + 0x1E0C      ; 3 x 2: column sources
V_X     EQU SLOT3 + 0x1E12      ; 2: sprite x of the figure's left edge
V_Y     EQU SLOT3 + 0x1E14      ; 2: sprite y of its top line
V_PAL   EQU SLOT3 + 0x1E16      ; palette offset << 4
V_PAT   EQU SLOT3 + 0x1E17      ; its first pattern
V_TGT   EQU SLOT3 + 0x1E18      ; 2: the composer window's target
V_ZL    EQU SLOT3 + 0x1E1A      ; see-through lines after the figure's in a pattern
V_TMP   EQU SLOT3 + 0x1E1B
V_P0    EQU SLOT3 + 0x1E1C      ; 2: column 0's next pair
V_P1    EQU SLOT3 + 0x1E1E      ; 2: column 1's next pair
HLIB_V_PACE EQU SLOT3 + 0x1E40  ; 26 bytes, zero at start
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
STK     EQU SLOT3 + 0x1FF0      ; the commit's stack (the copier's SP is the display list)

; pace targets, 1/16 lines at 3.5 MHz (224 T a line): the original's time from the site to the return
; (A03E -> A041: 1,464 / 2,789 / 4,114 T for 1 / 2 / 3 columns; 9DE6 -> A0B6: 3,440 T), less the hook's parts
; at 3.5 MHz before its speed switch and after its exit (D_WIN)
D_WIN   EQU 20
        IFNDEF TGT1
TGT1    EQU 104 - D_WIN
        ENDIF
        IFNDEF TGT2
TGT2    EQU 199 - D_WIN
        ENDIF
        IFNDEF TGT3
TGT3    EQU 294 - D_WIN
        ENDIF
        IFNDEF TGTM
TGTM    EQU 246 - D_WIN
        ENDIF
D_COMMIT EQU 15 * 3 + 16 ; the fifteen row tests (about 45 T each) and the commit's 3.5 MHz parts

        INCLUDE "lib/hlib_speed.asm"

; ENTER: a composer hook's start: registers saved, state page in, 28 MHz, the window open
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        nextreg 0x53,STATE
        HLIB_SPEED_IN V_SPD
        call hlib_pace_open
        ENDM

; LEAVE cont: registers back, the composer's return address replaced by the continuation
        MACRO LEAVE cont
        nextreg 0x53,ULA1
        pop hl
        pop de
        pop bc
        pop af
        ex (sp),hl
        ld hl,cont
        ex (sp),hl
        ENDM

; BACK ret: the continuation: wait for the original's time, the caller's speed back, return to ret with the
; return address put back where the CALL left it. H, L: dead at A041 and A0B6 (games/uridium.md).
        MACRO BACK retaddr
        push af
        push bc
        push de
        nextreg 0x53,STATE
        ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        pop de
        pop bc
        pop af
        ld hl,retaddr
        push hl
        ret
        ENDM

        ORG 0x386E
; ---- 0xA03E CALL 0x9D63: an object (A rows, B columns, C first column, DE its row's cell pointers, HL graphic) --
e_obj:  ENTER
neg_obj:
        call fig_obj            ; (the caller's registers from the stack)
        LEAVE c_obj
        jp SITE_LOCAL_OBJECT_COMPOSER
c_obj:  BACK SITE_LOCAL_OBJECT_CALL + 3

; ---- 0x9DE6 LD (0x9D7F),A: the Manta (as above, after the composer's set-up; IX = 0xFF50) -------------------------
e_man:  ENTER
neg_man:
        call fig_man
        LEAVE c_man
        ld (SITE_LOCAL_COMPOSER_ROWS + 1),a     ; the displaced instruction
        jp SITE_LOCAL_MANTA_SETUP + 3
c_man:  BACK SITE_LOCAL_MANTA_CALL + 7

; ---- 0x9719 EXX / ADD HL,BC / LD SP,HL: the copier's row step; at the step into row 8 the commit -----------------
; SP is the display list: no stack here. A and F are dead (0x971D POP HL / LD A,H, no flag read before 0x9756's
; DEC E); the main set's B, C, H, L and IX, IY are reloaded at 0x971D / 0x971F.
e_row:  exx
        add hl,bc
        ld sp,hl
        ld a,l
        or a
        jp nz,SITE_LOCAL_COPIER_ROW_STEP + 3
        ld a,h
neg_row:
        cp ROW8H                ; HL' = row 8's start
        jp nz,SITE_LOCAL_COPIER_ROW_STEP + 3
        exx                     ; the main set: B, C, H, L dead
        nextreg 0x53,STATE
        HLIB_SPEED_IN_ABC V_SPD
        ld (V_SVSP),sp
        ld sp,STK
        push de                 ; the main set's D (0x7E) and E (the row count)
        exx
        push bc                 ; the alternate set (the copier's)
        push de
        push hl
        call commit
        pop hl
        pop de
        pop bc
        exx
        pop de
        exx
        ld sp,(V_SVSP)
        HLIB_SPEED_OUT_A V_SPD
        nextreg 0x53,ULA1
        jp SITE_LOCAL_COPIER_ROW_STEP + 3

; ---- 0x8FAA LD HL,0x5800: the screen clear (after its HALT and DI): sprites off -------------------------------
e_cls:
neg_cls:
        nextreg 0x15,0x00
        ld hl,HW_ATTR
        jp SCREEN_CLEAR_RESUME
rom_end:

; ---- the state page: figure work, shots, commit, pace library ------------------------------------------------
        ORG SLOT3

; args: the caller's A, B, C, D, E, H, L from the ENTER pushes (above the return into the hook) -> registers
        MACRO ARGS
        ld hl,2
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE: the caller's HL (the graphic)
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; the caller's DE (the row's cell pointers)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC
        inc hl
        inc hl
        ld a,(hl)               ; A (rows)
        pop hl
        ENDM

; place: A = rows, B = columns, C = first column, DE = row's cell pointers, HL = graphic -> V_LINES, V_COLS,
; V_X, V_Y, V_SRC (sequential columns of rows x 16 bytes, as the composer pops them). Keeps nothing.
place:  push hl
        add a,a
        add a,a
        add a,a
        ld (V_LINES),a
        add a,a                 ; bytes a column: rows x 16
        ld (V_TMP),a
        ld a,b
        ld (V_COLS),a
        ld a,c                  ; x = SPX0 + 8 C
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld bc,SPX0
        add hl,bc
        ld (V_X),hl
        ex de,hl                ; row = (DE - DLROW0) / 96
        ld bc,DLROW0
        or a
        sbc hl,bc
        ld a,0
.r:     ld bc,96
        or a
        sbc hl,bc
        jr c,.y
        add a,8
        jr .r
.y:     ld l,a                  ; y = SPY0 + 8 row
        ld h,0
        ld bc,SPY0
        add hl,bc
        ld (V_Y),hl
        pop hl
        ld (V_SRC),hl
        ld a,(V_TMP)
        ld e,a
        ld d,0
        add hl,de
        ld (V_SRC + 2),hl
        add hl,de
        ld (V_SRC + 4),hl
        ret

; kind: IX = the object -> V_PAL from its descriptor's low byte
kind:   ld l,(ix+0)
        ld h,KIND >> 8
        ld a,(hl)
        ld (V_PAL),a
        ret

; fig_obj: the object composer's figure (the caller's registers from the stack)
fig_obj:
        ARGS
        push af
        call place
        pop af
        xor a
        ld (V_REV),a
        call kind
        ld a,(V_COLS)           ; the window's target by columns
        ld hl,TGT1
        dec a
        jr z,.t
        ld hl,TGT2
        dec a
        jr z,.t
        ld hl,TGT3
.t:     ld (V_TGT),hl
        jp figure

; fig_man: the Manta: column 0 plain from the graphic, column 1 reversed from graphic + 48; flipped (IX+3 bit 7):
; column 0 from graphic + 48, column 1 reversed from the graphic (the composer's own choice at 0x9DF9)
fig_man:
        ARGS
        call place
        ld hl,(V_SRC)
        ld bc,48
        add hl,bc
        ex de,hl                ; DE = graphic + 48
        ld hl,(V_SRC)
        bit 7,(ix+3)
        jr z,.n
        ex de,hl
.n:     ld (V_SRC),hl
        ld (V_SRC + 2),de
        ld a,2
        ld (V_REV),a
        call kind
        ld hl,TGTM
        ld (V_TGT),hl
        jp figure

; figure: the patterns of the figure (V_COLS, V_LINES, V_SRC, V_REV) in this render's set, its sprites queued
figure: ld a,(V_NF)
        cp 8
        jr c,.ok
        ld hl,V_DROP
        inc (hl)
        ret
.ok:    push ix                 ; IX and the alternate set (DE' = the dynamic-tile pointer the object draw loaded) kept
        exx
        push bc
        push de
        push hl
        exx
        call figpat
        exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        jp figspr
figpat: ld a,(V_NF)
        ld b,a
        inc a
        ld (V_NF),a
        ld a,b
        add a,a
        add a,a
        ld b,a
        ld a,(V_SET)
        add a,b
        ld (V_PAT),a
        call patsel             ; A: pattern 4 f, columns 0 and 1, lines 0-15
        xor a
        call cols01
        ld a,(V_COLS)
        cp 3
        jr c,.c
        ld a,(V_PAT)            ; B: column 2, lines 0-15
        inc a
        call patsel
        xor a
        call col2
.c:     ld a,(V_LINES)
        cp 17
        ret c
        ld a,(V_PAT)            ; C: columns 0 and 1, lines 16-31
        add a,2
        call patsel
        ld a,16
        call cols01
        ld a,(V_COLS)
        cp 3
        ret c
        ld a,(V_PAT)            ; D: column 2, lines 16-31
        add a,3
        call patsel
        ld a,16
        jp col2
figspr: ld hl,(V_X)             ; the sprites
        ld de,(V_Y)
        ld a,(V_PAT)
        call queue
        ld a,(V_COLS)
        cp 3
        jr c,.r
        ld hl,(V_X)
        ld bc,16
        add hl,bc
        ld de,(V_Y)
        ld a,(V_PAT)
        inc a
        call queue
.r:     ld a,(V_LINES)
        cp 17
        ret c
        ld hl,(V_Y)
        ld bc,16
        add hl,bc
        ex de,hl
        ld hl,(V_X)
        ld a,(V_PAT)
        add a,2
        call queue
        ld a,(V_COLS)
        cp 3
        ret c
        ld hl,(V_Y)
        ld bc,16
        add hl,bc
        ex de,hl
        ld hl,(V_X)
        ld bc,16
        add hl,bc
        ld a,(V_PAT)
        add a,3
        jp queue

; patsel: A = 4-bit pattern -> pattern upload address there. A, B, C lost.
patsel: ld b,a
        srl a
        bit 0,b
        jr z,.e
        or 0x80
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; lines: A = first line (0 or 16) -> B = lines of the figure in this pattern (0-16), V_ZL = see-through lines
; after them, DE = byte offset of the first line (2 a line). A, C lost.
lines:  ld c,a
        add a,a
        ld e,a
        ld d,0
        ld a,(V_LINES)
        sub c
        jr nc,.k
        xor a
.k:     cp 17
        jr c,.m
        ld a,16
.m:     ld b,a
        ld a,16
        sub b
        ld (V_ZL),a
        ret

; cols01: A = first line: 16 lines of columns 0 and 1 (8 pattern bytes a line); column 0 through the main set's
; DE, column 1 through the alternate set's (V_REV bit 1: column 1 reversed); IXL counts the lines
cols01: call lines
        ld hl,(V_SRC + 2)
        add hl,de
        push hl
        ld hl,(V_SRC)
        add hl,de
        ex de,hl                ; DE: column 0's first pair
        exx
        pop de                  ; DE': column 1's
        exx
        ld a,b
        or a
        jr z,.z
        ld ixl,a
        ld a,(V_COLS)
        cp 2
        jr c,.one
        ld a,(V_REV)
        and 2
        jr nz,.rv
.pp:    call cp_plain
        exx
        call cp_plain
        exx
        dec ixl
        jr nz,.pp
        jr .z
.rv:    call cp_plain
        exx
        call cp_rev
        exx
        dec ixl
        jr nz,.rv
        jr .z
.one:   call cp_plain
        call zero4
        dec ixl
        jr nz,.one
.z:     ld a,(V_ZL)
        add a,a
        jr zeros

; col2: A = first line: 16 lines of column 2 (4 bytes) and 4 see-through bytes
col2:   call lines
        ld hl,(V_SRC + 4)
        add hl,de
        ex de,hl
        ld a,b
        or a
        jr z,.z
        ld ixl,a
.l:     call cp_plain           ; (column 2 is never reversed)
        call zero4
        dec ixl
        jr nz,.l
.z:     ld a,(V_ZL)
        add a,a
        ; fall into zeros

; zeros: A = groups of 4 see-through bytes. A, B lost.
zeros:  or a
        ret z
        ld b,a
        xor a
.l:     out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        djnz .l
        ret

zero4:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; cp_plain: the pair at DE (d, m) -> 4 pattern bytes: 1 where d, 2 where neither m nor d, 0 where m only (a pair
; that is all see-through: four zero bytes at once); DE += 2. Returns with Z (see the callers). A, B, C, H, L lost.
cp_plain:
        ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        jr cp_go
; cp_rev: the same through the game's bit-reversal table (the Manta's second column)
cp_rev: ld a,(de)
        inc de
        ld l,a
        ld h,REVH
        ld c,(hl)
        ld a,(de)
        inc de
        ld l,a
        ld b,(hl)
cp_go:  ld a,b
        inc a
        or c
        jr z,.t                 ; m = 0xFF, d = 0: see-through
        ld a,b
        or c
        cpl
        ld b,a                  ; B: black pixels, C: ink pixels
        ld l,c
        ld h,T1 >> 8
        ld a,(hl)
        ld l,b
        ld h,T2 >> 8
        or (hl)
        out (0x5B),a
        ld l,c
        ld h,(T1 >> 8) + 1
        ld a,(hl)
        ld l,b
        ld h,(T2 >> 8) + 1
        or (hl)
        out (0x5B),a
        ld l,c
        ld h,(T1 >> 8) + 2
        ld a,(hl)
        ld l,b
        ld h,(T2 >> 8) + 2
        or (hl)
        out (0x5B),a
        ld l,c
        ld h,(T1 >> 8) + 3
        ld a,(hl)
        ld l,b
        ld h,(T2 >> 8) + 3
        or (hl)
        out (0x5B),a
        xor a                   ; Z: the callers' CALL NZ after their CALL Z runs no second converter
        ret
.t:     out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        xor a
        ret

; queue: HL = sprite x, DE = sprite y, A = 4-bit pattern, V_PAL -> 5 attribute bytes queued (visible)
queue:  push af
        ld a,(V_N)
        cp 64
        jr c,.ok
        pop af
        ld hl,V_DROP
        inc (hl)
        ret
.ok:    push hl
        ld c,a
        inc a
        ld (V_N),a
        ld l,c                  ; PEND + 5 n
        ld h,0
        ld b,h
        add hl,hl
        add hl,hl
        add hl,bc
        ld bc,PEND
        add hl,bc
        pop bc                  ; BC = x
        ld (hl),c               ; attr 0: x
        inc hl
        ld (hl),e               ; attr 1: y
        inc hl
        ld a,(V_PAL)
        or b                    ; attr 2: palette offset, x bit 8 (B is 0 or 1)
        ld (hl),a
        inc hl
        pop af
        ld c,a
        srl a
        or 0xC0                 ; attr 3: visible, attr 4 follows, pattern N5-N0
        ld (hl),a
        inc hl
        ld a,c
        and 1
        rrca
        rrca                    ; N6 into bit 6
        or 0x80                 ; 4-bit pattern
        or d                    ; y bit 8
        ld (hl),a
        ret

; shots: every shot node the display list holds (row-end slot 0xD754 + 96 r, chains of 0x970F) queued
shots:  ld ix,DLSLOT
        ld b,16
.r:     push bc
        push ix
        pop hl
.c:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,e
        cp SITE_LOCAL_SHOT_ENTRY & 255
        jr nz,.x
        ld a,d
        cp SITE_LOCAL_SHOT_ENTRY >> 8
        jr nz,.x
        ld e,(hl)               ; the node
        inc hl
        ld d,(hl)
        ex de,hl
        ld e,(hl)               ; its first line's screen address
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call shot
        pop hl
        inc hl                  ; past the other two addresses: the next routine word
        inc hl
        inc hl
        inc hl
        jr .c
.x:     ld bc,96
        add ix,bc
        pop bc
        djnz .r
        ret

; shot: DE = the screen address of a shot's first line -> its sprite queued
shot:   ld a,e                  ; x = 32 + 8 (E & 31)
        and 31
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld bc,32
        add hl,bc
        ld a,d                  ; y = 32 + screen line
        and 0x18
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,d
        and 7
        or c
        ld c,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or c
        add a,32
        ld e,a
        ld a,0
        adc a,0
        ld d,a
        ld a,PAL_SHOT
        ld (V_PAL),a
        ld a,SHOTPAT
        jp queue

; commit (private stack, interrupts off): the queued sprites shown, the rest hidden, the layer on
commit: call hlib_debt_open
        push ix
neg_shots:
        call shots
        pop ix
        ld bc,HW_PORT_SPRITE_SLOT            ; sprite 0's attributes: the queue, 5 bytes each, in one run
        xor a
        out (c),a
neg_commit:
        ld a,(V_N)
        or a
        jr z,.h
        ld l,a                  ; HL = 5 n (at most 64 sprites: 320 bytes)
        ld h,0
        ld e,a
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld d,h
        ld b,l
        ld hl,PEND
        ld c,0x57
        ld a,b
        or a
        jr z,.x
        otir
.x:     ld a,d
        or a
        jr z,.h
        ld b,0                  ; (256 more)
        otir
.h:     ld a,(V_N)
        ld c,a                  ; C: the first sprite to hide
        ld a,(V_OLDN)
        ld b,a
.k:     ld a,c
        cp b
        jr nc,.d
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        jr .k
.d:     ld a,(V_N)
        ld (V_OLDN),a
        xor a                   ; the next render: nothing queued, the other pattern set
        ld (V_N),a
        ld (V_NF),a
        ld a,(V_SET)
        xor 32
        ld (V_SET),a
        nextreg 0x15,0x01
        ld a,D_COMMIT
        jp hlib_debt_close

        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; offset n: index 1 = the kind's colour, 2 = black
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        xor a
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 8
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        ld a,SHOTPAT            ; the shot: 8 x 3, black, black / 6 ink / black, black
        srl a
        or 0x80
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,shotpat
        ld b,128
.p:     ld a,(hl)
        out (0x5B),a
        inc hl
        djnz .p
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, S over L over U, not over the border, sprite 127 on top
        ret
colours:                        ; RRRGGGBB: 0 -, 1 Manta, 2 wave fighters, 3 X fighters, 4 small objects,
        db 0x00,0xFF,0xE3,0xE4,0xF4,0xFC,0xFF,0xFF     ; 5 explosions, 6 shots, 7 others
shotpat:
        db 0x22,0x22,0x22,0x22,0,0,0,0
        db 0x21,0x11,0x11,0x12,0,0,0,0
        db 0x22,0x22,0x22,0x22,0,0,0,0
        ds 128 - 24
setup_end:

        SAVEBIN "urp_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "urp_page.bin",SLOT3,page_end-SLOT3
        SAVEBIN "urp_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

; Fred (Indescomp 1983, 48K) - figures as hardware sprites over the game's own cell-map repaint.
; Facts, decisions and limits: games/fred.md. Module: nexclash/fred.py.
;
; The game stamps every figure into the cell map (0x6409), repaints the whole window from the map (0x6391, 22 rows,
; 8.4 frames) and takes the stamps out again (0x64F1). The hooks keep a log of the stamps that are in the map, take
; the sprite figures out of the map for the time of the repaint only, and show them as sprites instead:
;   0x764D start      -> t_start: once; the ROM back at slot 1 (below)
;   0x6409 stamp      -> t_stamp: log the stamp (where, size, first word, save pointer, the cells under it)
;   0x64F1 un-stamp   -> t_unst:  the newest log entry goes (anything else: the log is dropped, all back to the ULA)
;   0x6460 map build, 0x7AE3 map clear -> t_build / t_clear: the log is dropped
;   0x6391 repaint    -> t_comp:  newest first, keep what the map holds and put back what was under each stamp; oldest
;                                 first, a stamp that is no sprite figure goes back in; sprites for the others into the
;                                 sprite bank not on show; row 0's sprites switched
;   0x63DB row end    -> t_row:   the next row's sprites switched (a figure's sprites when the repaint reaches its
;                                 middle row; the figure they replace, or one that has gone, in the same pass)
;                        t_end:   after the last row every stamp is put back: the game's RAM is the original's again
; The game reads the whole ROM as random data. On the Next slots 0-1 would show NextZXOS's ROM3 (other bytes, and an
; IM 1 handler that calls 0x386E), so alt ROM image 1 is Sinclair's ROM whole, with no hook byte in it (z80tonex's
; whole-image fill, altrom 0x2000-0x2000). The start-up tail needs RAM at slot 1 for its register block (page 27 =
; a copy of the ROM's upper half + the 20 bytes); the game's first instruction (0x764D) is hooked once and the way out
; of that hook puts the ROM back at slot 1 for good. Trampolines in 0xB82E-0xBAFF (never loaded, never used), the hook
; page (Next page 21) at slot 1 only while a hook runs (Sinclair's IM 1 handler stays below 0x2000 and uses slots 0,
; 2, 6, 7), the pattern pages at slot 3 only during an upload. Interrupts stay as the game has them: no DI / EI, IY
; and I untouched.
; 28 MHz inside, the caller's speed back on the way out (card patch.restore-speed); R left as the original leaves it
; (card patch.preserve-r).

        DEVICE ZXSPECTRUMNEXT

HOOKPG  EQU 21                  ; the stub bank's upper page (hook_page_data)
PATPG0  EQU 24                  ; three pattern pages: 64 patterns of 128 bytes each
GAMEPG3 EQU 11                  ; the game's page at slot 3 (bank 5, upper half)

MAP     EQU 0xECC0              ; cell map, 32 words a row
WINP    EQU 0x638F              ; the window's first cell
S_SAVE  EQU 0x6436              ; stamp: save buffer
S_FIRST EQU 0x643A              ;        first cell word (ink << 13 | tile)
S_MAP   EQU 0x643C              ;        first map cell
S_ROWS  EQU 0x6411              ;        rows (operand)
S_COLS  EQU 0x6413              ;        columns (operand)
U_MAP   EQU 0x643E              ; un-stamp: first map cell
U_SAVE  EQU 0x6440              ;           save buffer
GAMEOVER EQU 0x7C02             ; the repaint called from here keeps every figure on the ULA

LOGMAX  EQU 40
FIGMAX  EQU 32
VARS    EQU 0x2800
LOGN    EQU VARS+0              ; stamps in the log
LOGTOP  EQU VARS+1              ; 2: next free log byte
CUR     EQU VARS+3              ; sprite bank on show: 0 = sprites 0-63, 1 = 64-127
MODE    EQU VARS+4              ; 1 = this repaint keeps every figure on the ULA
NSPR    EQU VARS+7              ; sprites built for the bank not on show
NSREC   EQU VARS+8
NHREC   EQU VARS+9
XDIR    EQU VARS+10
FX      EQU VARS+11             ; the figure being built: sprite x, y of its top left
FY      EQU VARS+12
FINK    EQU VARS+13             ; ink << 4 (palette offset)
FTRIG   EQU VARS+14             ; the row pass that switches it
FFRM    EQU VARS+15             ; 2: its four pattern numbers
FIGN    EQU VARS+17             ; 2: figures in list 0 and list 1
FSPR0   EQU VARS+19
CK      EQU VARS+20
MPID    EQU VARS+21
MP7     EQU VARS+22
MQ      EQU VARS+23
SHOWH   EQU VARS+0x20           ; 22 list heads: show records by row pass
HIDEH   EQU VARS+0x40           ; 22: hide records
LOGIDX  EQU VARS+0x60           ; LOGMAX words: the entries
FIGS    EQU VARS+0x100          ; 2 lists x FIGMAX x (save pointer, first sprite, sprites, row)
KEYS    EQU 0x2B00              ; 128: the pattern number each pattern slot holds (0xFF none)
SREC    EQU 0x2C00              ; 64 x 8: next, sprite, x, y, attribute 2, 3, 4
HREC    EQU 0x2E00              ; 64 x 2: next, sprite
T2F     EQU 0x3000              ; 602: first tile - 160 -> frame (0xFF: no sprite frame starts there)
FRM     EQU 0x3280              ; frames x 6: columns, rows, four pattern numbers (0xFF none)
LOGBASE EQU 0x3440
LOGEND  EQU 0x4000
; a log entry: +0 map cell, +2 rows, +3 columns, +4 first word, +6 save pointer, +8 kind (0 ULA, 1 sprites, 2 neither),
;              +9 bytes of cells, +10 the cells under it, then the cells it left

D_HOOK  EQU 102                 ; R: original M1s - hook M1s, mod 128 (hooklib.r_delta; the verifier compares R)
D_END   EQU 103

        INCLUDE "lib/hlib_speed.asm"

        MACRO TRAMP hook
        HLIB_SPEED_IN V_SPD
        HLIB_R_IN
        nextreg 0x51,HOOKPG
        call hook
        nextreg 0x51,0xFF
        HLIB_R_OUT
        HLIB_SPEED_OUT V_SPD
        ENDM

; ---------------------------------------------------------------- the hook page (slot 1 while a hook runs)
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"

h_reset: push af
        push hl
        call log_clear
        ld a,D_HOOK
        call hlib_r_set
        pop hl
        pop af
        ret

log_clear: xor a
        ld (LOGN),a
        ld hl,LOGBASE
        ld (LOGTOP),hl
        ret

; A = entry number -> IX = the entry. AF, HL lost.
ent_ix: ld l,a
        ld h,0
        add hl,hl
        add hl,LOGIDX
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix
        ret

; IX = entry -> DE = the cells under it / the cells it left. AF lost.
ent_und: push ix
        pop de
        ld a,10
        add de,a
        ret
ent_new: call ent_und
        ld a,(ix+9)
        add de,a
        ret

; IX = entry, DE = buffer: xf_get map cells -> buffer, xf_put buffer -> map cells. AF, BC, DE, HL lost.
xf_get: xor a
        jr xf
xf_put: ld a,1
xf:     ld (XDIR),a
        ld l,(ix+0)
        ld h,(ix+1)
        ld c,(ix+2)
.r:     ld b,(ix+3)
.c:     ld a,(XDIR)
        or a
        jr nz,.p
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        ld (de),a
        jr .n
.p:     ld a,(de)
        ld (hl),a
        inc hl
        inc de
        ld a,(de)
        ld (hl),a
.n:     inc hl
        inc de
        djnz .c
        ld a,(ix+3)             ; next map row: 64 bytes less the cells done
        add a,a
        neg
        add a,64
        add hl,a
        dec c
        jr nz,.r
        ret

; ---- 0x6409: the stamp about to run goes into the log
h_stamp: push af
        push bc
        push de
        push hl
        push ix
        ld a,(LOGN)
        cp LOGMAX
        jr nc,.x
        ld a,(S_ROWS)
        ld c,a
        or a
        jr z,.x
        ld a,(S_COLS)
        ld b,a
        or a
        jr z,.x
        ld d,b
        ld e,c
        mul d,e                 ; cells
        ld a,d
        or a
        jr nz,.x
        ld a,e
        cp 21
        jr nc,.x                ; more than 20 cells: not logged (stays on the ULA)
        add a,a
        ld e,a                  ; bytes of cells
        ld hl,(LOGTOP)
        push hl
        pop ix
        add a,a
        add a,10
        add hl,a
        ld a,h
        cp high LOGEND
        jr nc,.x                ; no room: not logged
        ld (LOGTOP),hl
        ld (ix+9),e
        ld (ix+2),c
        ld (ix+3),b
        ld hl,(S_MAP)
        ld (ix+0),l
        ld (ix+1),h
        ld hl,(S_FIRST)
        ld (ix+4),l
        ld (ix+5),h
        ld hl,(S_SAVE)
        ld (ix+6),l
        ld (ix+7),h
        ld (ix+8),0
        ld a,(LOGN)
        ld l,a
        inc a
        ld (LOGN),a
        ld h,0
        add hl,hl
        add hl,LOGIDX
        push ix
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        call ent_und
        call xf_get
.x:     ld a,D_HOOK
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- 0x64F1: the un-stamp about to run takes the newest entry with it
h_unst: push af
        push bc
        push de
        push hl
        push ix
        ld a,(LOGN)
        or a
        jr z,.x
        dec a
        call ent_ix
        ld hl,(U_MAP)
        ld a,(ix+0)
        cp l
        jr nz,.bad
        ld a,(ix+1)
        cp h
        jr nz,.bad
        ld hl,(U_SAVE)
        ld a,(ix+6)
        cp l
        jr nz,.bad
        ld a,(ix+7)
        cp h
        jr nz,.bad
        ld hl,LOGN
        dec (hl)
        push ix
        pop hl
        ld (LOGTOP),hl
        jr .x
.bad:   call log_clear          ; not the newest stamp: nothing is a sprite until the map is built again
.x:     ld a,D_HOOK
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; A = 0 / 1 -> HL = that figure list, A = figures in it. BC, DE kept.
curlist: ld a,(CUR)
        jr lst
newlist: ld a,(CUR)
        xor 1
lst:    ld hl,FIGS
        or a
        jr z,.z
        ld hl,FIGS+5*FIGMAX
.z:     push hl
        ld hl,FIGN
        add hl,a
        ld a,(hl)
        pop hl
        ret

; ---- 0x6391: the repaint starts
h_comp: push af
        push bc
        push de
        push hl
        push ix
        ld hl,12
        add hl,sp               ; the repaint's caller
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,GAMEOVER
        or a
        sbc hl,de
        ld a,0
        jr nz,.m
!neg_over: inc a
.m:     ld (MODE),a
        ld hl,SHOWH
        ld b,22
        ld a,0xFF
.c1:    ld (hl),a
        inc hl
        djnz .c1
        ld hl,HIDEH
        ld b,22
.c2:    ld (hl),a
        inc hl
        djnz .c2
        xor a
        ld (NSPR),a
        ld (NSREC),a
        ld (NHREC),a
        ld a,(CUR)
        xor 1
        ld hl,FIGN
        add hl,a
        ld (hl),0
        ld a,(MODE)
        or a
        jr nz,.hide
        ld a,(LOGN)
        or a
        jr z,.hide
        ld b,a
.rv:    push bc                 ; newest first: keep what the map holds, put back what was under
        ld a,b
        dec a
        call ent_ix
        call ent_new
        call xf_get
        call ent_und
        call xf_put
        pop bc
        djnz .rv
        xor a
.fw:    push af                 ; oldest first: sprites, or back into the map
        ld (CK),a
        call ent_ix
        call classify
        ld a,(ix+8)
        or a
        jr nz,.nx
        call ent_new
        call xf_put
.nx:    pop af
        inc a
        ld hl,LOGN
        cp (hl)
        jr c,.fw
.hide:  call hides
        xor a
        call run_row
        ld a,D_HOOK
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- 0x63DB: a row is done, C rows to go
h_row:  push af
        push bc
        push de
        push hl
        ld a,22
        sub c
!neg_row:
        call run_row
        ld a,D_HOOK
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the last row is done: every stamp back into the map, the new sprite bank is the one on show
h_end:  push af
        push bc
        push de
        push hl
        push ix
        ld a,(MODE)
        or a
        jr nz,.f
        ld a,(LOGN)
        or a
        jr z,.f
        xor a
.l:     push af
        call ent_ix
        call ent_new
!neg_back:
        call xf_put
        pop af
        inc a
        ld hl,LOGN
        cp (hl)
        jr c,.l
.f:     ld a,(CUR)
        xor 1
        ld (CUR),a
        ld a,D_END
!neg_r:  call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; IX = entry CK -> its kind at +8; a sprite figure gets its sprites, show records and list entry.
classify:
        ld (ix+8),2
        ld a,(ix+6)             ; a later stamp with the same save pointer (not 0) replaces this one
        or (ix+7)
        jr z,.ns
        ld a,(CK)
.sj:    inc a
        ld hl,LOGN
        cp (hl)
        jr nc,.ns
        push af
        ld l,a
        ld h,0
        add hl,hl
        add hl,LOGIDX
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        add hl,6
        ld a,(hl)
        cp (ix+6)
        jr nz,.sn
        inc hl
        ld a,(hl)
        cp (ix+7)
        jr nz,.sn
        pop af
        ret
.sn:    pop af
        jr .sj
.ns:    ld (ix+8),0             ; on the ULA unless it starts a sprite frame of its own size
        ld l,(ix+4)
        ld a,(ix+5)
        and 0x1F
        ld h,a
        ld de,-160
        add hl,de
        ret nc
        push hl
        ld de,-602
        add hl,de
        pop hl
        ret c
        add hl,T2F
        ld a,(hl)
        cp 0xFF
        ret z
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        add hl,hl
        add hl,FRM
        ld a,(hl)
        cp (ix+3)
        ret nz
        inc hl
        ld a,(hl)
        cp (ix+2)
        ret nz
        inc hl
        ld (FFRM),hl
        ld l,(ix+0)             ; cells from the window's first cell: column -4..27, row from the rest
        ld h,(ix+1)
        ld de,(WINP)
        or a
        sbc hl,de
        sra h
        rr l
        ld de,4
        add hl,de
        ld a,l
        and 31
        sub 4
        ld b,a                  ; column
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,h
        rlca
        rlca
        rlca
        and 0xF8
        or l
        ld c,a                  ; row
        ld a,b
        add a,4
        cp 28
        jp nc,.out
        add a,(ix+3)
        cp 5
        jp c,.out
        ld a,c
        add a,8
        cp 30
        jp nc,.out
        add a,(ix+2)
        cp 9
        jp c,.out
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,40
        ld (FX),a
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,40
        ld (FY),a
        ld a,(ix+2)             ; the row pass: its middle row, inside the window
        srl a
!neg_trig:
        add a,c
        bit 7,a
        jr z,.t1
        xor a
.t1:    cp 22
        jr c,.t2
        ld a,21
.t2:    ld (FTRIG),a
        ld a,(ix+5)
        and 0xE0
        rrca
!neg_ink:
        ld (FINK),a
        ld hl,(FFRM)            ; sprites it needs
        ld b,4
        ld c,0
.cq:    ld a,(hl)
        inc hl
        inc a
        jr z,.cz
        inc c
.cz:    djnz .cq
        ld a,(NSPR)
        add a,c
        cp 65
        ret nc                  ; no sprites left: it stays on the ULA
        call newlist
        cp FIGMAX
        ret nc
        ld (ix+8),1
        ld a,(NSPR)
        ld (FSPR0),a
        ld hl,(FFRM)
        ld c,0
.q:     ld a,(hl)
        inc hl
        cp 0xFF
        jr z,.qn
        push hl
        push bc
        call mkspr
        pop bc
        pop hl
.qn:    inc c
        ld a,c
        cp 4
        jr nz,.q
        call newlist            ; the list entry: save pointer, first sprite, sprites, row pass
        ld e,a
        add a,a
        add a,a
        add a,e
        add hl,a
        ld a,(ix+6)
        ld (hl),a
        inc hl
        ld a,(ix+7)
        ld (hl),a
        inc hl
        ld a,(CUR)
        xor 1
        rrca
        rrca
        ld e,a
        ld a,(FSPR0)
        add a,e
        ld (hl),a
        inc hl
        ld a,(FSPR0)
        ld e,a
        ld a,(NSPR)
        sub e
        ld (hl),a
        inc hl
        ld a,(FTRIG)
        ld (hl),a
        ld a,(CUR)
        xor 1
        ld hl,FIGN
        add hl,a
        inc (hl)
        ret
.out:   ld (ix+8),2             ; outside the window: nothing to show, nothing on the ULA
        ret

; A = pattern number, C = quarter (0 top left, 1 top right, 2 bottom left, 3 bottom right): one sprite of the figure
mkspr:  ld (MPID),a
        ld a,c
        ld (MQ),a
        ld a,(CUR)
        xor 1
        rrca
        rrca
        ld hl,NSPR
        add a,(hl)
        ld (MP7),a              ; sprite number = its pattern slot (bank x 64 + n)
        inc (hl)
        ld l,a
        ld h,high KEYS
        ld a,(MPID)
        cp (hl)
        jr z,.have
        ld (hl),a
        rlca
        rlca
        and 3
        add a,PATPG0
        nextreg 0x53,a          ; the pattern's page at slot 3
        ld a,(MPID)
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,0x60
        ld h,a
        ld a,(MP7)
        rrca
        ld bc,0x303B
        out (c),a
        ld bc,0x805B
        otir
        nextreg 0x53,GAMEPG3
.have:  ld a,(NSREC)
        ld e,a
        inc a
        ld (NSREC),a
        ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,SREC
        push hl
        ld a,(FTRIG)
        ld hl,SHOWH
        add hl,a
        ld a,(hl)
        ld (hl),e
        pop hl
        ld (hl),a
        inc hl
        ld a,(MP7)
        ld (hl),a
        inc hl
        ld a,(MQ)
        and 1
        rrca
        rrca
        rrca
        rrca
        ld d,a
        ld a,(FX)
        add a,d
        ld (hl),a
        inc hl
        ld a,(MQ)
        and 2
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(FY)
        add a,d
        ld (hl),a
        inc hl
        ld a,(FINK)
        ld (hl),a
        inc hl
        ld a,(MP7)
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,(MP7)
        and 1
        rrca
        rrca
        or 0x80
        ld (hl),a
        ret

; DE = save pointer -> A = the row pass of the new figure with it, carry clear; carry set: none. BC, DE kept.
find:   push bc
        call newlist
        or a
        jr z,.no
        ld b,a
.l:     ld a,(hl)
        cp e
        jr nz,.n
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr nz,.n
        add hl,4
        ld a,(hl)
        pop bc
        or a
        ret
.n:     add hl,5
        djnz .l
.no:    pop bc
        scf
        ret

; hide records for the bank on show: with the figure that replaces it, else at its own old row pass
hides:  call curlist
        or a
        ret z
        ld b,a
.f:     push bc
        push hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)               ; first sprite
        inc hl
        ld b,(hl)               ; sprites
        inc hl
        ld a,(hl)               ; its own old row pass
        ld (MQ),a
        call find
        jr nc,.r
        ld a,(MQ)
.r:     ld d,a                  ; row pass
        ld a,b
        or a
        jr z,.fn
.s:     push bc
        ld a,(NHREC)
        ld e,a
        inc a
        ld (NHREC),a
        ld a,d
        ld hl,HIDEH
        add hl,a
        ld a,(hl)
        ld (hl),e
        ld l,e
        ld h,0
        add hl,hl
        add hl,HREC
        ld (hl),a
        inc hl
        ld (hl),c
        pop bc
        inc c
        djnz .s
.fn:    pop hl
        pop bc
        add hl,5
        djnz .f
        ret

; A = row pass: its show records, then its hide records
run_row: push af
        ld hl,SHOWH
        add hl,a
        ld e,(hl)
.s:     ld a,e
        cp 0xFF
        jr z,.h0
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,SREC
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        inc hl
        ld a,(hl)
        dec hl
        nextreg 0x39,a
        ld a,(hl)
        nextreg 0x38,a          ; visible last
        jr .s
.h0:    pop af
        ld hl,HIDEH
        add hl,a
        ld e,(hl)
.h:     ld a,e
        cp 0xFF
        ret z
        ld l,a
        ld h,0
        add hl,hl
        add hl,HREC
        ld e,(hl)
        inc hl
        ld a,(hl)
        nextreg 0x34,a
!neg_hide:
        nextreg 0x38,0
        jr .h
page_end:
        ASSERT page_end <= VARS

; ---------------------------------------------------------------- trampolines (game RAM, always mapped)
        ORG 0xB82E
tramp:
t_stamp: TRAMP h_stamp
        ld hl,(S_SAVE)
        jp 0x640C
t_unst: TRAMP h_unst
        ld hl,(U_MAP)
        jp 0x64F4
t_comp: TRAMP h_comp
        ld hl,(WINP)
        jp 0x6394
t_row:  dec c
        jr z,t_end
        TRAMP h_row
        jp 0x6399
t_end:  TRAMP h_end
!neg_spd: ret
t_build: TRAMP h_reset
        ld de,(0x6649)
        jp 0x6464
t_clear: TRAMP h_reset
        ld hl,MAP
        jp 0x7AE6
V_SPD:  db 0
HLIB_V_R: db 0,0,0
; the game's first instruction, run once: the tail left the register block's RAM page at slot 1, the hook's way out
; (NEXTREG 0x51,0xFF) puts the ROM there; h_reset finds the log empty
t_start: ld sp,0xDEA8
        TRAMP h_reset
        jp 0x7650
tramp_end:
        ASSERT tramp_end <= 0xBB00

; ---------------------------------------------------------------- start-up, called once by the stub
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0: offset n, index 1 = BRIGHT colour n, index 2 = black
        ld hl,colours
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
        nextreg 0x41,0
        inc hl
        inc d
        ld a,d
        cp 8
        jr nz,.c
        nextreg 0x4B,0          ; index 0 transparent
        nextreg 0x1C,0x02       ; sprite clip window = the play window
        nextreg 0x19,8
        nextreg 0x19,199
        nextreg 0x19,8
        nextreg 0x19,183
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, over the ULA, higher numbers in front
        ret
colours: db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "fred_tramp.bin",tramp,tramp_end-tramp
        SAVEBIN "fred_page.bin",page,page_end-page
        SAVEBIN "fred_setup.bin",setup,setup_end-setup

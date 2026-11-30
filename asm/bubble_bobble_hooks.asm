; Bubble Bobble (Firebird 1987, 128K) - the masked figure engine's figures become 4-bit hardware sprites in front of
; the ULA; every ULA write stays the original's. Facts and design: games/bubble_bobble.md.
;
; Path A: the figure engine (42055) runs inside the interrupt handler with interrupts off. For a figure struct at IY it
; erases the old box from the background copy (42081, the old position at IY+2 / IY+3) and draws the masked graphic
; (42496: graphic IY+0/1, x IY+5, y IY+6; aligned 16 px wide when x AND 6 is 0, else the pre-shifted copy at
; +64 / +160 / +256, 24 px wide). The draw stays; the hooks add sprites:
; - e_erase (42081, the displaced LD A,(IY+2)): the figure's two sprites hidden (the original's box is erased there);
; - e_draw (42496, the displaced LD A,(IY+5)): the copy the game draws, as 1 or 2 4-bit patterns from the cache (a
;   miss converts it: data 1 = colour 2, mask 0 + data 0 = 1 black, mask 1 + data 0 = 0 transparent), shown at the
;   draw's position in the kind's palette bank;
; - e_isr (36210, the handler's entry: DI / PUSH AF / PUSH BC displaced): a hide-all request left in NextReg 0x7F by
;   the main-loop hooks e_round (32539, the round change) and e_cls (38891, the screen clear) is carried out there.
;   Those two run with interrupts on and touch no memory: one NEXTREG and a NOP run that keeps R as the original's.
; Rows the original writes into the ROM (y < 16 and y >= 192 through the line table at 0xFD00) are cut by the sprite
; clip window (y 16-191).
; Memory: code in the alt ROM image 1 from 0x2000 (the game never runs ROM code; the font at 0x3D00 stays); state,
; tables and the hook stack in Next page HP at MMU slot 0 while a hook runs (interrupts are off in every hook that maps
; it). Pattern slots 0-39: the cache, one 256-byte slot an entry (N6 = 0 columns 0-15, N6 = 1 columns 16-23).

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; hook page, MMU slot 0 while a hook runs (bank 13 low)
NENT    EQU 40                  ; cache entries = pattern slots 0..NENT-1
SPR_A   EQU 64                  ; path A figure f: sprites SPR_A + 2f, + 2f + 1
NFIG    EQU 22                  ; figures: structs 0xFD80 + 10k (k 0-8), 0xFED8 + 10j (j 0-11), 37456
BUB     EQU 1                   ; palette banks of the players (nexclash/bubble_bobble.py KINDS)
BOB     EQU 2
DEAD    EQU 12                  ; palette bank of the OR plot over an enemy (path D)
FLAG    EQU 0x7F                ; NextReg 0x7F (user register 0): hide-all request from the main loop

; ---- hook page at 0x0000 (built by nexclash/bubble_bobble.py; zero = start state) ----
V_SP    EQU 0x0000              ; (2) the game's SP while a hook runs
V_SPD   EQU 0x0002              ; the caller's CPU speed (hlib_speed latch)
HLIB_V_R EQU 0x0004             ; (3) hlib_r
V_TICK  EQU 0x0007              ; cache clock
V_F     EQU 0x0008              ; current figure
V_KEY   EQU 0x0009              ; (2) current copy address
V_W     EQU 0x000B              ; 2 aligned, 3 shifted
V_PAL   EQU 0x000C              ; palette bank << 4
V_X     EQU 0x000D              ; (2) sprite X (9 bit)
V_Y     EQU 0x000F              ; sprite Y
V_ENT   EQU 0x0010              ; entry chosen
V_MUT   EQU 0x0011              ; 1 = the copy may change (no key kept)
V_CNT   EQU 0x0012              ; (2) diagnostics: misses
V_UNK   EQU 0x0014              ; (2) diagnostics: draws of an unknown struct
PALMAG  EQU 0x0020              ; "BBPAL" + version: recolour finds the page by it
PAL     EQU 0x0100              ; 256: sprite palette 0 (16 banks of 16), copied by the set-up
FIDX    EQU 0x0200              ; 256: (IY - 0xFD80) / 2 -> figure, 0xFF none
FIG     EQU 0x0300              ; NFIG: the entry figure f shows, 0xFF none
CKLO    EQU 0x0340              ; NENT: key low bytes (key 0 = empty)
CKHI    EQU 0x0380              ; NENT: key high bytes
CREF    EQU 0x03C0              ; NENT: figures showing the entry
CAGE    EQU 0x0400              ; NENT: V_TICK at the entry's last use
CKW     EQU 0x0440              ; NENT: the mode (V_W) the entry was converted in
LANDF   EQU 0x0480              ; NFIG: 1 = hide at the next interrupt (a defeated enemy's last OR image)
KHLO    EQU 0x0500              ; 256: kinds by (graphic >> 5) AND 255: the graphic's low byte
KHHI    EQU 0x0600              ; 256: its high byte (0: no kind)
KHB     EQU 0x0A00              ; 256: its palette bank << 4
MUTT    EQU 0x0700              ; mutable copy ranges: (lo lo, lo hi, hi lo, hi hi) ... 0 0 ends
CONV    EQU 0x0800              ; 512: (mask nibble << 4 | data nibble) -> pattern bytes (CONV + i, CONV + 256 + i)
HSTK    EQU 0x1F00              ; hook stack top (0x1E00-0x1EFF)

        INCLUDE "lib/hlib_speed.asm"     ; macros only

        ORG 0x2000
rom_start:
        INCLUDE "lib/hlib_r.asm"

; ---- entry and exit of every hook that maps the page (interrupts off) ----
        MACRO HOOK_IN
        nextreg 0x50,HP
        ld (V_SP),sp
        ld sp,HSTK
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        ENDM

        MACRO HOOK_OUT delta
        HLIB_SPEED_OUT V_SPD
        ld a,delta
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        nextreg 0x50,0xFF
        ENDM

; R: the original runs O M1s from the site to the resume point; the hook runs 9 to the LD A,R of HLIB_R_IN (JP,
; NEXTREG, LD (nn),SP, LD SP,nn, PUSH AF, LD A,R) and N after the LD R,A of HLIB_R_OUT; delta = O - 9 - N (mod 128).

; ---- path A: the draw (42496) ----
e_draw: HOOK_IN
        call draw_fig
        HOOK_OUT 113            ; O 2 (LD A,(IY+5)), N 8
        ld a,(iy+5)
        jp 42499

; ---- path A: the erase (42081) ----
e_erase:
        HOOK_IN
        call fig_of
        call nc,hide_fig
        HOOK_OUT 113            ; O 2 (LD A,(IY+2)), N 8
        ld a,(iy+2)
        jp 42084

; ---- path A': the wide plotter (47591), slots 34-45 ----
e_wide: HOOK_IN
        call wide_fig
        HOOK_OUT 113            ; O 2 (LD IX,0), N 8
        ld ix,0
        jp 47595

; ---- path D: the OR plot over an enemy struct (41583) ----
e_dvar: HOOK_IN
        call dvar_fig
        HOOK_OUT 113            ; O 2 (LD A,(IY+6)), N 8
        ld a,(iy+6)
        jp 41586

; ---- the Baron's removal (37235, interrupts off since 37219): his sprites hidden ----
e_baron:
        HOOK_IN
        ld a,NFIG - 1
        call hide_fig
        HOOK_OUT 113            ; O 2 (LD IY,nn), N 8
        ld iy,37456
        jp 37239

; ---- the handler's entry (36210): a pending hide-all ----
e_isr:  HOOK_IN
        ld bc,0x243B
        ld a,FLAG
        out (c),a
        inc b
        in a,(c)
        or a
        call nz,hide_all
        call landed
        HOOK_OUT 113            ; O 3 (DI, PUSH AF, PUSH BC), N 9
        di
        push af
        push bc
        jp 36213

; ---- main-loop hide requests (interrupts on: no memory, no stack) ----
; The original runs 1 M1 (LD HL,nn); the hook JP 1 + NEXTREG 2 + LD HL,nn 1 + JP 1 = 5, so 124 NOPs bring R
; round (5 + 124 = 129 = 1 mod 128).
e_round:
        nextreg FLAG,1
        ld hl,38403
        DS 124,0
        jp 32542

e_cls:  nextreg FLAG,1
        ld hl,16384
        DS 124,0
        jp 38894

; ---- fig_of: IY -> A = figure (carry clear), or carry set when IY is not a known struct ----
fig_of: push iy
        pop hl
        ld de,37456
        or a
        sbc hl,de
        jr nz,.tab
        ld a,NFIG - 1
        ret                     ; carry clear (SBC gave zero)
.tab:   push iy
        pop hl
        ld de,-0xFD80
        add hl,de
        jr nc,.no               ; IY below 0xFD80
        bit 0,l
        jr nz,.no
        ld a,h
        cp 2
        jr nc,.no               ; 512 or more past 0xFD80
        srl h
        rr l
        ld h,high FIDX
        ld a,(hl)
        cp 0xFF
        ccf                     ; carry set for 0xFF
        ret c
        ret
.no:    ld hl,(V_UNK)
        inc hl
        ld (V_UNK),hl
        scf
        ret

; ---- hide_fig: figure A's sprites hidden, its cache entry released ----
hide_fig:
        ld (V_F),a
        ld l,a
        ld h,high FIG
        ld a,(hl)
        ld (hl),0xFF
        cp 0xFF
        jr z,.spr
        ld l,a
        ld h,high CREF
        ld a,l
        add a,low CREF
        ld l,a
        dec (hl)
.spr:   ld a,(V_F)
        add a,a
        add a,SPR_A
        ld bc,0x303B
        out (c),a
        xor a
        ld b,8                  ; two sprites, attributes 0-3 (attribute 3 = 0: hidden, 4-byte form)
.z:     out (0x57),a
        djnz .z
        ret

; ---- landed: the figures whose last OR image was drawn (a defeated enemy turning into an item) hidden ----
landed: ld hl,LANDF
        ld b,NFIG
.l:     ld a,(hl)
        or a
        jr z,.n
        ld (hl),0
        push hl
        push bc
        ld a,NFIG
        sub b
        call hide_fig
        pop bc
        pop hl
.n:     inc l
        djnz .l
        ret

; ---- hide_all: every path A sprite hidden, the cache emptied, the request cleared ----
hide_all:
        nextreg FLAG,0
        ld bc,0x303B
        ld a,SPR_A
        out (c),a
        xor a
        ld b,NFIG * 2
.s:     out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .s
        ld hl,FIG
        ld b,NFIG
        ld a,0xFF
.f:     ld (hl),a
        inc l
        djnz .f
        ld hl,CKLO
        ld b,0                  ; CKLO, CKHI, CREF: 192 bytes from 0x0340
        xor a
.c:     ld (hl),a
        inc hl
        ld a,l
        cp low (CREF + NENT)
        ld a,0
        jr nz,.c
        ret

; ---- draw_fig: the figure at IY drawn (struct fields as at 42496) -> its sprites ----
draw_fig:
        call fig_of
        ret c
        ld (V_F),a
        ld l,(iy+0)
        ld h,(iy+1)
        call kind_of            ; A = palette bank << 4
        cp BUB << 4
        jr nz,.pal
        ld a,(V_F)
        cp 1
        ld a,BUB << 4
        jr nz,.pal
        ld a,BOB << 4           ; struct 1 (Bob) draws the players' graphics in his own colour
.pal:   ld (V_PAL),a
        ld a,(iy+5)
        and 6
        ld e,0
        ld d,e
        ld b,2
        jr z,.al
        ld b,3
        ld e,64
        cp 2
        jr z,.al
        ld e,160
        cp 4
        jr z,.al
        ld e,0
        inc d                   ; 256
.al:    add hl,de
        ld (V_KEY),hl
        ld a,b
        ld (V_W),a
        ld a,(iy+5)
        and 0xF8
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        ld (V_X),hl
        ld a,(iy+6)
        add a,32
        ld (V_Y),a
; show: figure V_F shows the copy V_KEY (V_W: 2 masked 16, 3 masked 24, 4 data 24 zigzag, 5 data 16) at V_X, V_Y in V_PAL
show:   call entry_get          ; A = entry (pattern slot), uploaded if new
        ld (V_ENT),a
        ; the figure's old entry released, the new one held
        ld a,(V_F)
        ld l,a
        ld h,high FIG
        ld a,(hl)
        cp 0xFF
        jr z,.hold
        add a,low CREF
        ld e,a
        ld d,high CREF
        ex de,hl
        dec (hl)
        ex de,hl
.hold:  ld a,(V_ENT)
        ld (hl),a
        add a,low CREF
        ld l,a
        ld h,high CREF
        inc (hl)
        ; sprites
        ld a,(V_F)
        add a,a
        add a,SPR_A
        ld bc,0x303B
        out (c),a
        ld hl,(V_X)
        ld a,(V_Y)
        ld e,a
        ld a,(V_ENT)
        or 0xC0                 ; visible, 5-byte form
        ld d,a
        ld a,l
        out (0x57),a            ; X
        ld a,e
        out (0x57),a            ; Y
        ld a,(V_PAL)
        or h
        out (0x57),a            ; palette bank, X8
        ld a,d
        out (0x57),a
        ld a,0x80               ; 4-bit, N6 = 0
        out (0x57),a
        ld a,(V_W)
        cp 3
        jr z,.two
        cp 4
        jr z,.two
        xor a                   ; 16 wide: the second sprite hidden
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        ret
.two:   ld bc,16
        add hl,bc
        ld a,l
        out (0x57),a
        ld a,e
        out (0x57),a
        ld a,(V_PAL)
        or h
        out (0x57),a
        ld a,d
        out (0x57),a
        ld a,0xC0               ; 4-bit, N6 = 1
        out (0x57),a
        ret

; ---- wide_fig: the wide plotter's figure at IY: graphic as 47614-47646 choose it, copy = graphic + 48 (x AND 7) ----
wide_fig:
        call fig_of
        ret c
        ld (V_F),a
        ld a,(iy+9)
        cp 1
        jr nz,.w2
        ld hl,51456             ; 0xC900
        ld a,(iy+4)
        cp 230
        jr c,.got
        ld a,(46637)
        or a
        jr nz,.got
.w2:    or a
        ld hl,51072             ; 0xC780
        jr z,.got
        ld hl,54144             ; 0xD380
.got:   call kind_of
        ld (V_PAL),a
        ld a,(iy+5)
        and 7
        ld e,a
        ld d,0
        ex de,hl                ; DE = graphic, HL = shift
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 16 s
        ld b,h
        ld c,l
        add hl,hl               ; 32 s
        add hl,bc               ; 48 s
        add hl,de
        ld (V_KEY),hl
        ld a,4
        jr place

; ---- dvar_fig: the OR plot's figure at IY: graphic IY+0/1, 16 wide at the cell column ----
dvar_fig:
        call fig_of
        ret c
        ld (V_F),a
        ld l,(iy+0)
        ld h,(iy+1)
        ld (V_KEY),hl
        ld a,DEAD << 4
        ld (V_PAL),a
        bit 7,(iy+7)
        jr nz,.on
        ld a,(V_F)              ; the struct is no longer active: its last image, hidden at the next interrupt
        add a,low LANDF
        ld l,a
        ld h,high LANDF
        ld (hl),1
.on:    ld a,5
place:  ld (V_W),a
        ld a,(iy+5)
        and 0xF8
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        ld (V_X),hl
        ld a,(iy+6)
        add a,32
        ld (V_Y),a
        jp show

; ---- kind_of: HL = graphic -> A = palette bank << 4 from the hash tables (index (graphic >> 5) AND 255, the
; graphic checked; bank 0 when not listed). HL, DE kept; B lost.
kind_of:
        push hl
        push de
        ex de,hl
        push de
        ld b,5
        bsrl de,b               ; E = (graphic >> 5) AND 255
        ld l,e
        pop de
        ld h,high KHLO
        ld a,(hl)
        cp e
        jr nz,.none
        ld h,high KHHI
        ld a,(hl)
        cp d
        jr nz,.none
        ld h,high KHB
        ld a,(hl)
        jr .out
.none:  xor a
.out:   pop de
        pop hl
        ret

; ---- entry_get: V_KEY / V_W -> A = the cache entry holding that copy (converted and uploaded on a miss) ----
entry_get:
        ld hl,V_TICK
        inc (hl)
        call is_mutable         ; carry: the copy may change, never a hit
        ld a,0
        rla
        ld (V_MUT),a
        or a
        jr nz,.miss
        ld de,(V_KEY)
        ld hl,CKLO
        ld bc,NENT
.s:     ld a,e
        cpir                    ; Z: a key low byte matched, HL past it
        jr nz,.miss
        dec hl
        push hl
        ld a,l
        add a,CKHI - CKLO
        ld l,a
        ld a,(hl)
        cp d
        jr nz,.nx
        ld a,l
        sub CKHI - CKLO
        ld l,a
        ld h,high CKW           ; CKW has CKLO's low byte
        ld a,(V_W)
        cp (hl)
        jr nz,.nx
        pop hl
        ld a,l
        sub low CKLO
        jr .hit
.nx:    pop hl
        inc hl
        ld a,b
        or c
        jr nz,.s
.miss:  call victim             ; A = entry
        ld (V_ENT),a
        ld hl,(V_CNT)
        inc hl
        ld (V_CNT),hl
        ld a,(V_ENT)
        add a,low CKLO
        ld l,a
        ld h,high CKLO
        ld de,(V_KEY)
        ld a,(V_MUT)
        or a
        jr z,.key
        ld de,0                 ; a mutable copy keeps no key
.key:   ld (hl),e
        ld a,l
        add a,CKHI - CKLO
        ld l,a
        ld (hl),d
        ld a,(V_ENT)
        add a,low CKW
        ld l,a
        ld h,high CKW
        ld a,(V_W)
        ld (hl),a
        ld a,(V_ENT)
        call convert
        ld a,(V_ENT)
        jr .hit
.hit:   push af
        add a,low CAGE
        ld l,a
        ld h,high CAGE
        ld a,(V_TICK)
        ld (hl),a
        pop af
        ret

; ---- is_mutable: carry set when V_KEY lies in a range of MUTT (lo <= key < hi) ----
is_mutable:
        ld de,(V_KEY)
        ld hl,MUTT
.m:     ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,b
        or c
        ret z                   ; end: carry clear (OR)
        push hl
        ld h,d
        ld l,e
        or a
        sbc hl,bc               ; key - lo: carry when below
        pop hl
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        jr c,.m
        push hl
        ld h,d
        ld l,e
        or a
        sbc hl,bc               ; key - hi: carry when below hi
        pop hl
        ret c
        jr .m

; ---- victim: A = the oldest entry no figure shows ----
victim: ld hl,CREF
        ld b,NENT
        ld c,0xFF               ; best entry
        ld d,0                  ; best age
.v:     ld a,(hl)
        or a
        jr nz,.nv
        ld a,l
        add a,CAGE - CREF
        push hl
        ld l,a
        ld h,high CAGE
        ld a,(V_TICK)
        sub (hl)                ; age
        pop hl
        cp d
        jr c,.nv
        ld d,a
        ld a,l
        sub low CREF
        ld c,a
        ld a,d
        or a
        jr z,.nv                ; age 0 only wins when nothing older
.nv:    inc l
        djnz .v
        ld a,c
        cp 0xFF
        ret nz
        xor a                   ; every entry shown (not reachable: NENT > figures)
        ret

; ---- convert: the copy at V_KEY (V_W pairs a row, 16 rows) into pattern slot A ----
convert:
        ld bc,0x303B
        out (c),a               ; pattern index = slot * 256 (N6 = 0)
        ld a,(V_W)
        cp 4
        jp z,convw
        cp 5
        jp z,convd
        ld hl,(V_KEY)
        ld b,16
.r0:    push bc
        call cpair
        call cpair
        ld a,(V_W)
        cp 3
        jr nz,.r1
        inc hl
        inc hl
.r1:    pop bc
        djnz .r0
        ld a,(V_W)
        cp 3
        ret nz
        ld hl,(V_KEY)
        inc hl
        inc hl
        inc hl
        inc hl
        ld b,16
.s0:    push bc
        call cpair
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        inc hl
        inc hl
        inc hl
        inc hl
        pop bc
        djnz .s0
        ret

; convd: 16 rows of 2 data bytes (an OR plot) -> pattern N6 = 0
convd:  ld hl,(V_KEY)
        ld b,32
.d:     ld a,(hl)
        inc hl
        call dbyte
        djnz .d
        ret

; convw: the wide plotter's 48 bytes (rows of 3; even rows left to right, odd rows stored right to left) -> N6 = 0
; columns 0-15, N6 = 1 columns 16-23
convw:  ld hl,(V_KEY)
        ld b,8
.w0:    ld a,(hl)               ; even row: L, M at +0, +1
        call dbyte
        inc hl
        ld a,(hl)
        call dbyte
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; odd row: L at +5, M at +4
        call dbyte
        dec hl
        ld a,(hl)
        call dbyte
        inc hl
        inc hl
        djnz .w0
        ld hl,(V_KEY)
        ld b,8
.w1:    inc hl
        inc hl
        ld a,(hl)               ; even row R at +2
        call dbyte
        call zero4
        inc hl
        ld a,(hl)               ; odd row R at +3
        call dbyte
        call zero4
        inc hl
        inc hl
        inc hl
        djnz .w1
        ret

zero4:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; dbyte: A = 8 data pixels -> 4 pattern bytes (CONV with a full mask: data 1 = 2, else 0). B, HL kept.
dbyte:  push hl
        ld e,a
        swapnib
        and 0x0F
        or 0xF0
        ld l,a
        ld h,high CONV
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        ld a,e
        and 0x0F
        or 0xF0
        ld l,a
        dec h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        pop hl
        ret

; cpair: (HL) mask, (HL+1) data -> 4 pattern bytes (8 pixels); HL += 2. A, B, C, D, E lost.
cpair:   ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push hl
        ld a,d
        and 0xF0
        ld c,a
        ld a,e
        swapnib
        and 0x0F
        or c
        ld l,a
        ld h,high CONV
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        ld a,d
        swapnib
        and 0xF0
        ld c,a
        ld a,e
        and 0x0F
        or c
        ld l,a
        ld h,high CONV
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        pop hl
        ret

rom_end:
        ASSERT rom_end <= 0x3D00
        ASSERT low CKW == low CKLO
        SAVEBIN "bb_rom.bin", rom_start, rom_end - rom_start

; ---- set-up, CALLed by the stub at 3.5 MHz: palette from the hook page, sprites hidden, clip window ----
        ORG 0xD000
setup:  nextreg 0x50,HP
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,PAL
        ld b,0
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x50,0xFF
        nextreg 0x4B,0          ; 4-bit index 0 transparent
        nextreg 0x1C,2          ; sprite clip window: y 16-191 (the rows the original draws)
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,191
        ld bc,0x303B
        xor a
        out (c),a
        ld c,0x57
        ld d,128
.cs:    out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.cs
        nextreg FLAG,0
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
setup_end:
        SAVEBIN "bb_setup.bin", setup, setup_end - setup

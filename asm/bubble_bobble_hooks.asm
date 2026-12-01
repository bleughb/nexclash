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
; it). Pattern slots 0-25: the cache, one 256-byte slot an entry (N6 = 0 columns 0-15, N6 = 1 columns 16-23).
;
; Enhanced colours (V_MODE 1, the owner's painting): a draw looks up its image in the directory (by copy address, draw
; mode, variant and, for copies the game rewrites, its bytes) and a miss copies the painted patterns from the store
; (Next pages from SPAGE, mapped at MMU slot 2 for the copy: the ULA reads bank 5 directly) instead of converting.
;
; Paths B (objects), C (OR figures) and E (32 x 32 items, the boss) run in the main loop with interrupts ON: those
; hooks map nothing, use no stack and write sprite attributes only through NEXTREG 0x34-0x39 / 0x75-0x79 (an index of
; their own: port 0x303B, which the handler's hooks use, is separate). Their images are resident (pattern slots 26-63,
; uploaded by the set-up). Registers they use are the ones the routine sets before it reads them (dead at the site;
; the verify compares them at the routine's return). R is kept as the original's (taken at a fixed point at entry).

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; hook page, MMU slot 0 while a hook runs (bank 13 low)
NENT    EQU 26                  ; cache entries = pattern slots 0..NENT-1
SPR_A   EQU 64                  ; path A figure f: sprites SPR_A + 2f, + 2f + 1
NFIG    EQU 22                  ; figures: structs 0xFD80 + 10k (k 0-8), 0xFED8 + 10j (j 0-11), 37456
BUB     EQU 1                   ; palette banks of the players (nexclash/bubble_bobble.py KINDS)
BOB     EQU 2
DEAD    EQU 12                  ; palette bank of the OR plot over an enemy (path D)
FLAG    EQU 0x7F                ; NextReg 0x7F (user register 0): hide-all request from the main loop
FALLBACK EQU 15                 ; Enhanced: palette bank of a draw with no painted image (1 black, 2 white)
SPAGE   EQU 30                  ; first store page of the Enhanced images (nexclash/bubble_bobble.py STORE)
RPAGE   EQU 28                  ; the resident patterns (slots 26-63) in pages 28 and 29
RES_SLOT EQU 26
N_BT    EQU 28                  ; B table entries
NML     EQU 41                  ; main-loop sprites: B 0-31 (the object's index), C 32-36, E 37-40
CSPR0   EQU 32
ESPR    EQU 37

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
V_MODE  EQU 0x0016              ; 0 one colour a kind, 1 Enhanced colours
V_VAR   EQU 0x0017              ; the draw's variant (A: 1 Bob, else 0; A': the round's selector 32270; D: 0)
V_REC   EQU 0x0018              ; (2) Enhanced: the record found
V_ENH   EQU 0x001A              ; 1 = the entry is filled from the store
V_UNP   EQU 0x001B              ; (2) diagnostics: Enhanced draws with no painted image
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
BUCKET  EQU 0x0B00              ; 256 x 2: Enhanced directory heads by (copy >> 4) AND 255
; records from 0x0D00, 12 bytes: copy (2), mode, variant (0xFF any), store page, store offset / 128, bank << 4,
; check length, check bytes (2), next record (2; 0 ends)
HSTK    EQU 0x1F00              ; hook stack top (0x1E00-0x1EFF)

        INCLUDE "lib/hlib_speed.asm"     ; macros only

        ORG 0x2300              ; 0x2000-0x22FF stay Sinclair's: the tape's loader and menu print colour codes (0x2211-0x2272)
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
; The path A sprites: a request in NextReg 0x7F (e_isr carries it out); the main-loop sprites 0-40 hidden here. The
; original runs 1 M1 (LD HL,nn); the hook: JP 1, NEXTREG 2, LD HL 1, JP 1, NEXTREG 2, 41 x NEXTREG 82, the pad, JP (HL)
; 1, LD HL 1, JP 1 = 92 + ML_PAD = 129 = 1 mod 128.
ML_PAD  EQU 37
e_round:
        nextreg FLAG,1
        ld hl,t_round
        jp hide_ml
e_cls:  nextreg FLAG,1
        ld hl,t_cls
        jp hide_ml
hide_ml:
        nextreg 0x34,0
        REPT NML
        nextreg 0x78,0
        ENDR
        DS ML_PAD,0
        jp (hl)
t_round:
        ld hl,38403
        jp 32542
t_cls:  ld hl,16384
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
        cp 1
        ld a,0
        jr nz,.v0
        inc a                   ; Bob
.v0:    ld (V_VAR),a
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
show:   call enh_pick
        call entry_get          ; A = entry (pattern slot), uploaded if new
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
        ld a,(32270)            ; the round's bubble selector (the letter / element in 0xD380)
        ld (V_VAR),a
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
        xor a
        ld (V_VAR),a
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
        ld a,(V_ENH)
        or a
        ld a,(V_ENT)
        jr z,.cv
        call copyimg
        ld a,(V_ENT)
        jr .hit
.cv:    call convert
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

; ---- enh_pick: Enhanced: the record of V_KEY / V_W / V_VAR -> V_KEY = the record, V_PAL its bank, V_ENH 1; none:
; the fallback bank (the copy converted, counted). One colour a kind: nothing. ----
enh_pick:
        xor a
        ld (V_ENH),a
        ld a,(V_MODE)
        or a
        ret z
        call img_find
        jr c,.none
        ld (V_REC),hl
        ld (V_KEY),hl
        ld de,6
        add hl,de
        ld a,(hl)
        ld (V_PAL),a
        ld a,1
        ld (V_ENH),a
        ret
.none:  ld a,FALLBACK << 4
        ld (V_PAL),a
        ld hl,(V_UNP)
        inc hl
        ld (V_UNP),hl
        ret

; ---- img_find: carry clear and HL = the record of V_KEY / V_W / V_VAR (its check bytes equal to the copy's), or
; carry set ----
img_find:
        ld de,(V_KEY)
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld l,a
        ld a,d
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        or l
        ld l,a
        ld h,0
        add hl,hl
        ld bc,BUCKET
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
.next:  ld a,h
        or l
        scf
        ret z
        push hl
        ld a,(hl)
        cp e
        jr nz,.no
        inc hl
        ld a,(hl)
        cp d
        jr nz,.no
        inc hl
        ld a,(V_W)
        cp (hl)
        jr nz,.no
        inc hl
        ld a,(hl)
        cp 0xFF
        jr z,.chk
        ld a,(V_VAR)
        cp (hl)
        jr nz,.no
.chk:   pop hl
        push hl
        ld bc,7
        add hl,bc
        ld b,(hl)
        ld a,b
        or a
        jr z,.yes
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push de
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.cno
        inc de
        inc hl
        djnz .cmp
        pop de
.yes:   pop hl
        or a
        ret
.cno:   pop de
.no:    pop hl
        ld bc,10
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr .next

; ---- copyimg: the painted patterns of record V_REC into pattern slot A (128 bytes for V_W 2 / 5, else 256) ----
copyimg:
        ld bc,0x303B
        out (c),a
        ld hl,(V_REC)
        ld bc,4
        add hl,bc
        ld a,(hl)               ; store page
        inc hl
        ld e,(hl)               ; offset / 128
        nextreg 0x52,a
        ld l,0
        ld a,e
        srl a
        rr l
        add a,0x40
        ld h,a
        ld a,(V_W)
        ld b,128
        cp 2
        jr z,.n
        cp 5
        jr z,.n
        ld b,0
.n:     ld c,0x5B
        otir
        nextreg 0x52,10
        ret

; ==== main-loop hooks (interrupts on; no stack, no page; NEXTREG only) ====
        MACRO MLR_OUT tmp, rsave, delta
        ld a,rsave
        add a,delta             ; R: O - m - 3 (R taken 3 M1s after the site; m M1s after LD R,A)
        and 0x7F
        ld tmp,a
        ld a,rsave
        and 0x80
        or tmp
        ld r,a
        ENDM

; one 16 x 16 sprite (the one NR 0x34 selects) at the cell of x = xsrc, y = ysrc; B = pattern, D = bank << 4.
; A, F, D lost.
        MACRO ML_SHOW1 xsrc, ysrc
        ld a,xsrc
        and 0xF8
        add a,32
        nextreg 0x35,a
        ld a,d
        adc a,0
        nextreg 0x37,a          ; bank, X8
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        ld d,a                  ; attribute 4: 4-bit, N6
        ld a,ysrc
        and 0xF8
        add a,32
        nextreg 0x36,a
        ld a,d
        adc a,0
        nextreg 0x39,a          ; Y8
        ld a,b
        srl a
        or 0xC0
        nextreg 0x38,a          ; visible, 5-byte form, slot
        ENDM

; ---- path B: an object stored (41670: LD (41740),A after 41666's XOR A / LD (41735),A: one instruction, so a frame
; boundary never falls inside the displaced code). The object loop's frame: (SP) = 34478, (SP+4) = the entry
; 38403 + 2i -> sprite i; the image from BTAB by the power-up's type or the food graphic (35075). A = 0 and F as XOR A
; left them (restored by XOR A at the exit); dead at the site: B, D, E, H, L (41685 sets them before reading). ----
e_bdraw:
        ld a,r
        ld e,a
        ld hl,0
        add hl,sp
        ld a,(hl)
        cp low 34478
        jp nz,b_out
        inc hl
        ld a,(hl)
        cp high 34478
        jp nz,b_out
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        cp 0x96
        jp nz,b_out
        ld a,l
        sub 3
        cp 64
        jp nc,b_out
        rrca                    ; the object's index 0-31
        nextreg 0x34,a
        ld a,(hl)
        and 15
        ld d,a                  ; its type
        ld hl,(35075)
        ld a,h
        cp 0x5E
        jr c,.pu
        jr nz,.food
        ld a,l
        cp 0x40
        jr c,.pu
.food:  ld a,l
        rlca
        rlca
        rlca
        and 7
        ld b,a
        ld a,h
        sub 0x5E
        add a,a
        add a,a
        add a,a
        add a,b
        add a,14                ; 16 + (graphic - 0x5E40) / 32
        jr .idx
.pu:    ld a,d
.idx:   cp N_BT
        jp nc,b_out
        add a,a
        add a,a
        ld l,a
        ld h,high BTAB
        ld a,(35075)
        cp (hl)
        jp nz,b_out
        inc l
        ld a,(35076)
        cp (hl)
        jp nz,b_out
        inc l
        ld b,(hl)               ; pattern
        inc l
        ld d,(hl)               ; bank << 4
        ML_SHOW1 (35080),(35081)
b_out:  MLR_OUT d,e,123          ; O 1, m 3
        xor a
        ld (41740),a
        jp 41673

; ---- path C: an OR figure (41685: LD A,(IY+6)); the STORE call from 41673 is e_bdraw's. Sprite by IY (CSPR), image
; by graphic (CGTAB). Dead: F, B, D, E, H, L. ----
e_cdraw:
        ld a,r
        ld e,a
        ld a,(41735)
        or a
        jp z,c_out              ; STORE mode: path B
        ld hl,CSPR
.s:     ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        inc d
        dec d
        jp z,c_out
        cp iyl
        jr nz,.s
        ld a,d
        cp iyh
        jr nz,.s
        ld a,b
        nextreg 0x34,a
        ld hl,CGTAB
.g:     ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc d
        dec d
        jp z,c_out
        cp (iy+0)
        jr nz,.gn
        ld a,d
        cp (iy+1)
        jr nz,.gn
        ld b,(hl)               ; pattern
        inc hl
        ld d,(hl)               ; bank << 4
        ML_SHOW1 (iy+5),(iy+6)
        jp c_out
.gn:    inc hl
        inc hl
        jr .g
c_out:  MLR_OUT d,e,124          ; O 2, m 3
        ld a,(iy+6)
        jp 41688

; ---- the erase of a 16 x 16 cell figure (41748: LD A,(IY+5)): an object (IY 35075; the object loop's frame, (SP)
; 34478 -> (SP+4), or the collection's, (SP) 34807 -> (SP+6)) or a C figure (CSPR) hidden. Dead: F, B, C, D, E,
; H, L. ----
e_xerase:
        ld a,r
        ld e,a
        ld a,iyh
        cp high 35075
        jr nz,.c
        ld a,iyl
        cp low 35075
        jr nz,.c
        ld hl,0
        add hl,sp
        ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
        cp low 34478
        jr nz,.o2
        ld a,d
        cp high 34478
        jp nz,x_out
        inc hl
        inc hl
        jr .ent
.o2:    cp low 34807
        jp nz,x_out
        ld a,d
        cp high 34807
        jp nz,x_out
        inc hl
        inc hl
        inc hl
        inc hl
.ent:   ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        cp 0x96
        jp nz,x_out
        ld a,l
        sub 3
        cp 64
        jp nc,x_out
        rrca
        jr .hide
.c:     ld hl,CSPR
.s:     ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        inc d
        dec d
        jp z,x_out
        cp iyl
        jr nz,.s
        ld a,d
        cp iyh
        jr nz,.s
        ld a,b
.hide:  nextreg 0x34,a
        xor a
        nextreg 0x38,a          ; attribute 3 = 0: hidden
x_out:  MLR_OUT d,e,124
        ld a,(iy+5)
        jp 41751

; ---- path E: a 32 x 32 blit (43204: LD A,(43065), DE = the source just loaded): the image by source and checksum
; (ETAB), four sprites at row (43065), column (43227). Dead: F, B, C, H, L; DE kept. ----
e_edraw:
        ld a,r
        ld c,a
        ld h,d
        ld l,e
        ld b,128
        xor a
.cs:    add a,(hl)
        rlca
        inc hl
        djnz .cs
        ld b,a                  ; checksum of the 128 source bytes
        ld hl,ETAB
.s:     inc hl
        ld a,(hl)               ; source high (0 ends)
        or a
        jp z,e_out
        cp d
        jp nz,.n
        dec hl
        ld a,(hl)
        inc hl
        cp e
        jp nz,.n
        inc hl
        ld a,(hl)
        cp b
        jp nz,.n2
        inc hl
        ld b,(hl)               ; first pattern of four
        inc hl
        ld h,(hl)               ; bank << 4
        ld a,ESPR
        nextreg 0x34,a
        ld a,(43065)
        add a,a
        add a,a
        add a,a
        add a,32
        ld l,a                  ; Y
        ld a,(43227)
        add a,a
        add a,a
        add a,a
        add a,32
        nextreg 0x35,a
        ld a,h
        adc a,0
        nextreg 0x37,a
        ld a,l
        nextreg 0x36,a
        ld a,0x80
        nextreg 0x39,a
        ld a,b
        srl a
        or 0xC0
        nextreg 0x78,a          ; top left; then the next sprite
        ld a,(43227)
        add a,a
        add a,a
        add a,a
        add a,48
        nextreg 0x35,a
        ld a,h
        adc a,0
        nextreg 0x37,a
        ld a,l
        nextreg 0x36,a
        ld a,0xC0
        nextreg 0x39,a
        ld a,b
        srl a
        or 0xC0
        nextreg 0x78,a          ; top right
        ld a,(43227)
        add a,a
        add a,a
        add a,a
        add a,32
        nextreg 0x35,a
        ld a,h
        adc a,0
        nextreg 0x37,a
        ld a,l
        add a,16
        nextreg 0x36,a
        ld a,0x80
        nextreg 0x39,a
        ld a,b
        srl a
        inc a
        or 0xC0
        nextreg 0x78,a          ; bottom left
        ld a,(43227)
        add a,a
        add a,a
        add a,a
        add a,48
        nextreg 0x35,a
        ld a,h
        adc a,0
        nextreg 0x37,a
        ld a,l
        add a,16
        nextreg 0x36,a
        ld a,0xC0
        nextreg 0x39,a
        ld a,b
        srl a
        inc a
        or 0xC0
        nextreg 0x78,a          ; bottom right
        jp e_out
.n:     inc hl
.n2:    inc hl
        inc hl
        inc hl
        jp .s
e_out:  MLR_OUT b,c,124          ; O 1, m 2
        ld a,(43065)
        jp 43207

; ---- path E removed (43482: LD A,(43065), the 4-row restore of the item or the boss): its sprites hidden. Dead:
; F, B, C, D, E, H, L. ----
e_eerase:
        ld a,r
        ld e,a
        ld a,ESPR
        nextreg 0x34,a
        xor a
        nextreg 0x78,a
        nextreg 0x78,a
        nextreg 0x78,a
        nextreg 0x78,a
        MLR_OUT d,e,124
        ld a,(43065)
        jp 43485

; ---- path E collected (43474: LD (43065),A with A 0, interrupts off since 43445): the giant item's sprites hidden.
; No registers, no flags; R by the pad: JP 1 + 5 NEXTREG 10 + the pad + LD 1 + JP 1 = 129 = 1 mod 128. ----
e_ecoll:
        nextreg 0x34,ESPR
        nextreg 0x78,0
        nextreg 0x78,0
        nextreg 0x78,0
        nextreg 0x78,0
        DS 116,0
        ld (43065),a
        jp 43477

; ---- tables (written by nexclash/bubble_bobble.py) ----
        ALIGN 256
BTAB:   DS N_BT * 4, 0          ; graphic (2), pattern, bank << 4
CSPR:   DS 3 * 6, 0             ; IY (2), sprite; high 0 ends
CGTAB:  DS 4 * 16, 0            ; graphic (2), pattern, bank << 4; high 0 ends
ETAB:   DS 5 * 9, 0             ; source (2), checksum, first pattern, bank << 4; high 0 ends
STAB:   DS 16 * 11, 0           ; the game sites: address (2), n, n original bytes, the 3 bytes of the JP; 0 0 ends

rom_end:
        ASSERT rom_end <= 0x3D00
        ASSERT low CKW == low CKLO
        SAVEBIN "bb_rom.bin", rom_start, rom_end - rom_start

; ==== the feeder page (the tape route, with the clash fix on and off): Next page 8, 128K bank 4 (neither the loader
; nor the game uses it), assembled for MMU slot 0. Entered by trampolines in the loader's and the game's own code:
; - 52596 (stage 1's block routine; in the start): DI / NEXTREG 0x50,8 / JP 0; fp_feed1 leaves through fp_out1 and
;   ROM 0x03F6's EI / RET (the trampoline's bytes are key material for stage 2's decryption: fp_feed1 puts the
;   loader's own bytes back on stage 1's last block, 47);
; - 64144 and 64168, planted through block 44's encrypted bytes into stage 2 (port I/O, CALL 3 / CALL 6): its block
;   routine and its end; fp_end2 writes the installer's trampoline over the game's entry 36035;
; - 36035 (the game's entry after the controls menu): DI / NEXTREG 0x50,8 / JP 9: fp_inst writes the chosen cheats
;   (FP_CHEATS: the .nxc's trainers POKE their flags here) and, when the alt ROM holds this build's hooks (the clash
;   fix on), the game's sites (STAB in the alt ROM, each checked first), puts the game's 8 bytes back and leaves
;   through fp_out2 and ROM 0x0D6A's RET to 36035.
; The tape's blocks: Next pages 40-51 (banks 20-25), a 512-byte slot each (the flag first), at slot 1 for the copy.
FPAGE   EQU 8
TPAGE   EQU 40
        ORG 0x0000
fp_start:
        jp fp_feed1
        jp fp_feed2
        jp fp_end2
        jp fp_inst
FP_K:   DB 0                    ; the next block
FP_STAB: DW 0                   ; STAB (the alt ROM's site table; written by nexclash/bubble_bobble_tape.py)
FP_SIG: DS 4, 0                 ; the alt ROM's first hook bytes in this build (rom_start): the clash fix is on
FP_OLD1: DS 8, 0                ; the loader's bytes at 52596 (the trampoline's place)
FP_OLD2: DS 8, 0                ; the game's bytes at 36035
FP_END: DS 96, 0                ; stage 2's end: n, first block, address (2), n original, n new (0 ends): the trampoline at
                                ; 36035, the controls menu's player 2 heading
FP_CHEATS: DS 96, 0xFF          ; flag (a trainer POKEs 1), address (2), n, n original, n new; 0xFF ends
FP_PLANT: DS 1 + 3 * 64, 0      ; count, then (buffer offset (2), XOR) pairs: block 44's plant
fp_feed1:
        push bc
        push de
        push hl
        ld bc,0x243B            ; DivMMC automap off (NextReg 0x0A bit 4): the clash fix off's plain .nex is started
        ld a,0x0A               ; with NextZXOS's automap on (its stub clears 0x06 bit 4, which current cores leave
        out (c),a               ; to the NMI button), so the controls menu's RST 56 ran NextZXOS's handler, not the
        inc b                   ; ROM's key scan, and no key ever counted (JNext). The fix on's boot does it too
        in a,(c)
        and 0xEF
        out (c),a
        ld a,(65301)
        ld c,a
        ld b,0
        ld hl,265
        add hl,bc
        ld b,h
        ld c,l
        call fp_copy
        cp 44
        call z,fp_plant
        cp 47
        jr nz,.f1
        ld hl,FP_OLD1           ; stage 1's last block: the loader's own bytes back at 52596
        ld de,52596
        ld bc,8
        ldir
.f1:    pop hl
        pop de
        pop bc
        xor a                   ; A 0, F 0x44: as the routine's LD A,D / OR E leaves them
        jp fp_out1
fp_feed2:
        push bc
        push de
        push hl
        ld bc,265
        call fp_copy
        pop hl
        pop de
        pop bc
        ld ix,0xFF09
        xor a
        ret
; fp_copy: BC bytes of block FP_K (after its flag) to 0xFE00; FP_K + 1; A = the block's number
fp_copy:
        ld a,(FP_K)
        ld e,a
        inc a
        ld (FP_K),a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,TPAGE
        nextreg 0x51,a
        ld a,e
        and 15
        add a,a
        add a,0x20
        ld h,a
        ld l,1
        push de
        ld de,0xFE00
        ldir
        pop de
        nextreg 0x51,0xFF
        ld a,e
        ret
fp_plant:
        ld hl,FP_PLANT
        ld b,(hl)
        inc hl
.p:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,0xFE00
        add hl,de
        ex de,hl
        pop hl
        ld a,(de)
        xor (hl)
        ld (de),a
        inc hl
        djnz .p
        ret
; fp_end2: stage 2 done (DI): the game's entry 36035 (its bytes checked) gets the installer's trampoline
fp_end2:
        push af
        push bc
        push de
        push hl
        ld hl,FP_END
.e:     ld a,(hl)               ; n (0 ends), first block, address (2), n original, n new: written where the original
        or a                    ; is, once that many blocks are fed (the loader changes some bytes until its last)
        jr z,.out
        ld b,a
        inc hl
        ld a,(FP_K)
        cp (hl)
        inc hl
        jr c,.skip
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push bc
        push de
        push hl
.s:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc de
        inc hl
        djnz .s
        pop hl
        pop de
        pop bc
        push bc
        ld c,b
        ld b,0
        add hl,bc               ; to the new bytes
        ldir
        pop bc
        jr .e
.no:    pop hl
        pop de
        pop bc
        jr .n2
.skip:  inc hl                  ; past the address
        inc hl
.n2:    ld a,b
        add a,b
        add a,l
        ld l,a
        jr nc,.e
        inc h
        jr .e
.out:   pop hl
        pop de
        pop bc
        pop af
        ret
; fp_inst: at 36035 (interrupts off, slot 0 this page): the chosen cheats and, with the clash fix on, the sites
fp_inst:
        push af
        push bc
        push de
        push hl
        ld hl,FP_CHEATS
.ch:    ld a,(hl)               ; flag (0xFF ends)
        inc hl
        cp 0xFF
        jr z,.sites
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)               ; length
        inc hl
        or a
        jr z,.skip
        push de
        push bc
        push hl
.c2:    ld a,(de)
        cp (hl)
        jr nz,.bad
        inc de
        inc hl
        djnz .c2
        pop hl
        pop bc
        pop de
        push bc
.n1:    inc hl                  ; to the new bytes
        djnz .n1
        pop bc
        ld c,b
        ld b,0
        ldir
        jr .ch
.bad:   pop hl
        pop bc
        pop de
.skip:  ld a,b
        add a,b
        add a,l
        ld l,a
        jr nc,.ch
        inc h
        jr .ch
.sites: ld hl,rom_start         ; the clash fix on: the alt ROM holds this build's hooks
        ld de,FP_SIG
        ld b,4
.g:     ld a,(de)
        cp (hl)
        jr nz,.done
        inc hl
        inc de
        djnz .g
        ld hl,(FP_STAB)
.chk:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        jr z,.ok
        ld b,(hl)               ; old bytes
        inc hl
.c1:    ld a,(de)
        cp (hl)
        jr nz,.done
        inc de
        inc hl
        djnz .c1
        inc hl
        inc hl
        inc hl                  ; past the 3 new bytes
        jr .chk
.ok:    ld hl,(FP_STAB)
.wr:    ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        jr z,.done
        ld b,(hl)
        inc hl
.sk:    inc hl
        djnz .sk
        ld bc,3
        ldir
        jr .wr
.done:  ld hl,FP_OLD2           ; the game's own bytes back at 36035
        ld de,36035
        ld bc,8
        ldir
        pop hl
        pop de
        pop bc
        pop af
        push hl                 ; 36035 as the return address, HL kept
        ld hl,36035
        ex (sp),hl
        jp fp_out2
        DS 0x03F2 - $, 0
fp_out1:
        nextreg 0x50,0xFF       ; the ROM back at slot 0: the next fetch is ROM 0x03F6, BEEPER's EI / RET
        DS 0x0D66 - $, 0
fp_out2:
        nextreg 0x50,0xFF       ; the next fetch is ROM 0x0D6A's RET (TEMPS' end): to 36035. Not 0x04C1: NextZXOS's ROM
                                ; 3 (the clash fix off's) has a NOP there, so it fell into SA-BYTES and saved (JNext)
fp_end:
        ASSERT fp_out1 == 0x03F2
        ASSERT fp_out2 == 0x0D66
        SAVEBIN "bb_feed.bin", fp_start, fp_end - fp_start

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
        ld bc,0x303B            ; the resident patterns (paths B, C, E): slots 26-63 from pages 28, 29
        ld a,RES_SLOT
        out (c),a
        nextreg 0x50,RPAGE
        ld hl,0
        ld d,64 - RES_SLOT
.r:     ld bc,0x005B
        otir
        ld a,h
        cp 0x20
        jr nz,.r1
        nextreg 0x50,RPAGE + 1
        ld h,0
.r1:    dec d
        jr nz,.r
        nextreg 0x50,0xFF
        nextreg FLAG,0
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
setup_end:
        SAVEBIN "bb_setup.bin", setup, setup_end - setup

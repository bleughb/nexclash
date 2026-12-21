; Heartland (Odin, 1986, 48K): the figures as hardware sprites. Facts and design: games/heartland.md.
;
; Every game step composes the play window in a back buffer at 0xC000 (32 bytes a line): each figure is
; saved, then (buffer AND mask) OR graphic, by one of three plotters (0xA7D4, mirrored 0xA88D, small 0xA837);
; a large figure's cells are painted bright white in the attribute copy (0xA790); the foreground pieces go on
; top (0x9FAB); the buffer and the attribute copy go to the screen (0xA56F, 0xA615); the figures are put back.
; The game takes random numbers from a byte at address R * 257, anywhere in memory (0xBBF3), so the build
; keeps every byte of the game's memory and of the screen bitmap as the original has it:
;   e_big / e_mir / e_small  at the three plotters' entries: note what is plotted (buffer address, graphic,
;                            mask), with a copy of the shift buffer when the graphic is in it;
;   e_paint                  at the paint's entry: note each cell and its colour before the paint;
;   e_commit                 at the screen copy: patterns for the noted figures (4 bit: 1 ink, 2 the mask's
;                            cleared border, 0 clear; minus the pixels the foreground pieces own), the game's
;                            own copy at 28 MHz, then every sprite attribute in one run: each sprite lies on
;                            its figure's own pixels in the bitmap;
;   e_acopy                  at the attribute copy: the painted cells get their own colours back for the
;                            game's copy, then the paint again: the screen keeps the room's colours;
;   e_cls                    the whole-screen clear (0x5E5E): every sprite off;
;   e_random                 the random byte: the original's painted colour from the two attribute cells it
;                            can read (0x5959, 0x5A5A); the stubs end below 0x3939, the first ROM byte it can.
; The entries and exits sit in the 48K ROM's unused area (alt ROM); the bodies in a RAM copy of 0x2000-0x3FFF
; mapped at slot 1 inside a hook, the state in a second page at slot 4. The game's interrupt handler (0x60F3,
; IM 2 through a table of 0xF3: sound, the hourglass) saves every register and touches neither slot; it runs
; inside the hooks as it does in the game. Interrupts stay as the game has them.
        DEVICE ZXSPECTRUMNEXT
CODEP   EQU 24                  ; RAM copy of 0x2000-0x3FFF: the ROM's bytes, the stubs, the bodies from 0x2000
WORK    EQU 26                  ; the state page (slot 4 inside a hook; page 4 back at the exit)
COV     EQU 0x8000              ; 4,608 bytes: the pixels the foreground pieces own, as the buffer is laid out
COV_END EQU 0x92                ; high byte after the last coverage byte
FGC     EQU 0x9200              ; the foreground list the coverage was made from: count, then 4 bytes a piece
FGMAX   EQU 15
V_SPEED EQU 0x9240
HLIB_V_R EQU 0x9241             ; 3 bytes
V_N     EQU 0x9244              ; figures noted since the last copy
V_PREV  EQU 0x9245              ; attribute bytes the last copy showed
V_SET   EQU 0x9246              ; pattern set of the last copy: 0 or 64 (4-bit pattern numbers)
V_KIND  EQU 0x9247
V_BUF   EQU 0x9248              ; word
V_STP   EQU 0x924A              ; word: next free stash byte
V_DEST  EQU 0x924C              ; word
V_Q     EQU 0x924E              ; next 4-bit pattern number
V_ATP   EQU 0x9250              ; word: next attribute row
V_ROWS  EQU 0x9252
V_LNS   EQU 0x9253              ; bit 0: this copy shows 144 lines
V_X     EQU 0x9255              ; word
V_Y     EQU 0x9257
Z8      EQU 0x9258              ; 8 zero bytes: the coverage of a line outside the buffer
V_RB    EQU 0x9260              ; R before the game's routine
V_SPAN  EQU 0x9261              ; M1s the game's routine ran
V_PN    EQU 0x9262              ; cells noted before the paint
V_PP    EQU 0x9263              ; word: next paint record
V_VAL   EQU 0x9265
V_VAR   EQU 0x9266              ; the attribute copy's way this step: 1 plain, 2 ink limit, 3 one colour
V_CF    EQU 0x9267              ; 2 bytes: the two readable cells had their paint lifted
SA_B    EQU 0x9269              ; 2 bytes: what the build's screen holds at 0x5959, 0x5A5A
SA_O    EQU 0x926B              ; 2 bytes: what the original's holds
V_LIM   EQU 0x926D              ; the ink limit of the game's copy this step, 0 = none
V_RADD  EQU 0x926E              ; M1s the original's copy ran more than the build's
V_SH    EQU 0x926F              ; a small figure's shift, 0-7
V_FN    EQU 0x9270              ; a small figure's frame number
V_G     EQU 0x9271              ; word: the figure's graphic
V_LINE  EQU 0x9273              ; the figure's palette line
V_IG    EQU 0x9274              ; R counts of the interrupts taken where the hook sets R (bits 6:0, a running sum)
V_IGS   EQU 0x9275              ; V_IG as the last read or set of R saw it
V_I     EQU 0x9276              ; the game's I while a hook runs
V_T0    EQU 0x9277              ; R in the interrupt, before and after the game's routine
V_T1    EQU 0x9278
V_JP    EQU 0x9279              ; 3 bytes: JP to the game's interrupt routine
STASH   EQU 0x9280
STASH_END EQU 0x9840
ENTS    EQU 0x9840              ; 8 figures of 8 bytes: buffer address, graphic, mask, kind
MAXE    EQU 8
ATTRS   EQU 0x9880              ; 48 sprites of 5 bytes
NSPR    EQU 48
PREC    EQU 0x9970              ; 64 cells of 3 bytes: address, colour before the paint
PMAX    EQU 64
PFL     EQU 0x9A30              ; 64 bytes: the cell's paint was lifted
HLIB_V_PACE EQU 0x9A70           ; 26 bytes
HLIB_PACE_NL EQU 312
D_R     EQU 29                  ; the R work at the game's speed (entry and exit, the interrupt's count kept): ~404 T
T_112   EQU 4667-D_R            ; the game's copy of 112 lines: 65,335 T, in 1/16 lines
T_144   EQU 5998-D_R            ; 144 lines: 83,978 T
D_NOTE  EQU 54+D_R              ; a note's own time, added to what the copy's wait gives back
D_PAINT EQU 54+D_R
TA_1    EQU 1293-D_R            ; the game's attribute copy: 18,103 T plain,
TA_2    EQU 3350-D_R            ; about 46,900 T with the ink limit,
TA_3    EQU 873-D_R             ; 12,219 T as one colour
PBUF    EQU 0x9B00              ; 3 blocks of 256: a block = two patterns side by side, 16 lines
TLO     EQU 0x9E00              ; (graphic nibble << 4 | mask nibble) -> the first two pixels
THI     EQU 0x9F00              ;                                       the last two
REV     EQU 0xFE                ; the game's bit-reverse table, high byte
FGLIST  EQU 0xA10B
LINES   EQU 0xAC19              ; bit 0: 144 lines this copy, else 112
KT      EQU 0x2C00              ; code page: a pattern byte with its ink nibbles (1) cleared
MT      EQU 0x2D00              ;            0xF for each ink nibble
LPL     EQU 0x2E00              ;            painted large graphics: count, then 7 bytes each: graphic, line, page and
                                ;            address high byte of its colours, the same for the mirrored figure
SPL     EQU 0x2F00              ;            painted small frames, 3 bytes a frame number: page (0 none), address high
                                ;            byte of shift 0 (one 256-byte block a shift), line
SPLN    EQU 44
EPL     EQU 0x2F90              ;            painted shifted frames (0xE154), 3 bytes a frame: page, page of the
                                ;            mirrored figure (0 none), line; a 768-byte block a shift in each
EPLN    EQU 13
HPL     EQU 0x3000              ;            the shifted frames by their keys: count, then the three keys, shift, frame
ACOPY   EQU 0xD440              ; the attribute copy
CELL0   EQU ACOPY + 0x99        ; -> 0x5959
CELL1   EQU ACOPY + 0x19A       ; -> 0x5A5A
AMODE   EQU 0xBCA5              ; not zero: the plain attribute copy
ACNT    EQU 0xAC17              ; else counts down to the one-colour flash
APHASE  EQU 0xAC18              ; and this gives the ink limit

; ---------------------------------------------------------------- entries and exits: the same bytes in the alt ROM and the page
        ORG 0x386E
rom_start:
        MACRO STUB body
        nextreg 0x51,CODEP
        nextreg 0x54,WORK
        push af
        jp body
        ENDM
e_big:  STUB note0
e_mir:  STUB note1
e_small: STUB note2
e_paint: STUB paint
e_commit: STUB commit
e_acopy: STUB acopy
e_random: STUB random
e_cls:  STUB cls
; R as the original leaves it, the pages back, then the address on the stack.
x_ret:  ld (HLIB_V_R + 2),a
        ld a,(HLIB_V_R + 1)
        ld r,a
        ld a,(HLIB_V_R + 2)
x_out:  nextreg 0x54,4
        nextreg 0x51,255
        ret
; The random byte: the answer in V_VAL, or the byte at HL read once the pages are back.
x_rndv: ld a,(HLIB_V_R + 1)
        ld r,a
        ld a,(V_VAL)
        nextreg 0x54,4
        nextreg 0x51,255
        jp 0xBBFB
x_rndp: ld a,(HLIB_V_R + 1)
        ld r,a
        nextreg 0x54,4
        nextreg 0x51,255
        ld a,(hl)
        jp 0xBBFB
ROM_END:
        ASSERT ROM_END + 20 <= 0x3939   ; the random byte can read 0x3939, 0x3A3A, 0x3B3B, 0x3C3C: they stay the ROM's 0xFF
        SAVEBIN "heartland_rom.bin",0x386E,ROM_END-0x386E

; ---------------------------------------------------------------- the bodies: only in the page
        ORG 0x2000
code_start:
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_r.asm"
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"

; ---------------------------------------------------------------- the game's interrupt inside a hook
; The hooks set R from a value read earlier (patch.preserve-r): an interrupt taken in between would lose the R counts
; of the game's interrupt routine (55-96 M1s), which the original keeps. So while a hook runs (all but the random
; byte's, which runs at the game's speed and reads R itself), I points at the vector below and the interrupt comes to irq: it runs the game's routine as the game's own vector would, leaves R as
; that way does, and, when the hook was in its own code (R not the game's there), adds the routine's count to V_IG. A
; read of R takes off V_IG as it is then, every set of R adds it back: the interrupt's count is kept, nothing twice.
; Live code (R is the game's, the next R event a read) is listed in LIVE: the game's copy, the entries up to their
; read, the code from each LD R,A to the next read or the exit. A set checks V_IG after its LD R,A and sets R again
; if an interrupt's count came in before it.
IRQ_PAGE EQU 0x2A               ; I inside the hooks: the vector at 0x2AFF (the Next's bus holds 0xFF at IM 2)
ACK_R   EQU 1                   ; R counts the interrupt's acknowledge once (the Z80; SkoolKit's simulator)

; At the hook's start (R the game's): I to the hook's vector, then R read with V_IG as it is.
        MACRO R_ENTRY
        ld a,i                  ; I as a value: the game's vector page, put back at the exit (IFF is not read here)
        ld (V_I),a
        ld a,IRQ_PAGE
        ld i,a
        R_READ
        ENDM
; A = R; V_IGS = V_IG just before. 5 M1.
        MACRO R_READ
        ld a,(V_IG)
        ld (V_IGS),a
        ld a,r
        ENDM
; R = HLIB_V_R+1 + V_IG. Then r_chk, jr nz back.
        MACRO R_LOAD
        ld a,(V_IG)
        ld (V_IGS),a
        call r_tgt
        ld r,a
        ENDM

; HLIB_V_R = A (R as read) less V_IGS in bits 6:0, bit 7 kept. AF lost.
r_base: push bc
        ld b,a
        ld a,(V_IGS)
        ld c,a
        ld a,b
        sub c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (HLIB_V_R),a
        pop bc
        ret
; A = HLIB_V_R+1 plus V_IGS in bits 6:0, bit 7 kept. F lost.
r_tgt:  push bc
        ld a,(V_IGS)
        ld c,a
        ld a,(HLIB_V_R + 1)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        pop bc
        ret
; Z: V_IG is still V_IGS. A, F lost; 6 M1 with the CALL's RET.
r_chk:  push hl
        ld hl,V_IG
        ld a,(V_IGS)
        cp (hl)
        pop hl
        ret
.end:
; The way out of a hook (the game's registers ready, AF too): R = HLIB_V_R+1 + V_IG, the game's I, the pages back.
; 12 M1 more after the LD R,A than x_ret.
r_exit: push af
.ld:    R_LOAD
.live:  call r_chk
        jr nz,.ld
        ld a,(V_I)
        ld i,a
        pop af
        jp x_out
.end:


; The three plotters, entered with HL = mask, DE = graphic, HL' = buffer address.
note0:  xor a
        jr note
note1:
.n_mir: ld a,1
        jr note
note2:  ld a,2
        jr note
note:   ld (V_KIND),a
        R_ENTRY
.d0:    call r_base
        HLIB_SPEED_IN V_SPEED
        call noted
        push de
        push hl
        ld hl,D_NOTE
        call hlib_debt_add
        pop hl
        pop de
.n_r:   ld a,R_NOTE
        call hlib_r_set
        push hl
        ld a,(V_KIND)
        add a,a
        add a,exits & 255
        ld l,a
        ld h,exits >> 8
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (V_X),hl             ; the plotter's second instruction, for the RET
        pop hl
        pop af
        push hl
        ld hl,(V_X)
        ex (sp),hl
        HLIB_SPEED_OUT V_SPEED
        ld bc,0
        jp r_exit
        ALIGN 8
exits:  DW 0xA7D7,0xA890,0xA83A
R_NOTE  EQU 91                  ; -17: the hook's own M1s (the verifier compares R); then -8 at the entry, -12 at the exit

; V_KIND = kind, HL = mask, DE = graphic, HL' = buffer address. Keeps BC, DE, HL and the alternate set.
noted:  push bc
        push de
        push hl
        exx
        ld (V_BUF),hl
        exx
        ld a,(V_N)
        cp MAXE
        jr nc,.out
        inc a
        ld (V_N),a
        dec a
        add a,a
        add a,a
        add a,a
        add a,ENTS & 255
        ld c,a
        ld b,ENTS >> 8          ; BC = the figure's entry
        ld a,d
        cp 0xD6
        jr nz,.put              ; the graphic is not the shift buffer: its bytes stay until the copy
        push bc
        ld bc,136
        ld a,(V_KIND)
        cp 2
        jr nz,.l
        ld c,48
.l:     push hl                 ; the mask
        ld hl,(V_STP)
        add hl,bc
        add hl,bc
        ld a,h
        cp STASH_END >> 8
        jr c,.fits
        jr nz,.nofit
        ld a,l
        cp (STASH_END & 255) + 1
        jr c,.fits
.nofit: pop hl
        pop bc
        jr .put
.fits:  ex de,hl                ; HL = graphic
        ld de,(V_STP)
        push de
        push bc
        ldir
        pop bc
        pop af                  ; (the copy's address)
        pop hl                  ; mask
        push af
        push de
        ldir
        ld (V_STP),de
        pop hl                  ; the mask's copy
        pop de                  ; the graphic's copy
        pop bc
.put:   ld a,(V_BUF)
        ld (bc),a
        inc c
        ld a,(V_BUF + 1)
        ld (bc),a
        inc c
        ld a,e
        ld (bc),a
        inc c
        ld a,d
        ld (bc),a
        inc c
        ld a,l
        ld (bc),a
        inc c
        ld a,h
        ld (bc),a
        inc c
        ld a,(ix+9)             ; (a small figure's record: x for the shift, +13 the frame number)
        and 7
        swapnib
        ld l,a
        ld a,(V_KIND)
        or l
        ld (bc),a
        inc c
        ld a,(ix+13)
        ld (bc),a
.out:   pop hl
        pop de
        pop bc
        ret


; The paint of a large figure's cells: HL = buffer address, IX = the figure. Each cell's address and colour are
; noted, the paint itself is the game's.
paint:  R_ENTRY
.d0:    call r_base
        HLIB_SPEED_IN V_SPEED
        push bc
        push de
        push hl
        ld b,3
        ld a,(ix+9)
        and 7
        jr z,.b
        inc b
.b:     ld a,l
        and 31
        ld e,a
        ld a,h
        rrca
        rrca
        rrca
        ld d,a
        and 0xE0
        or e
        ld e,a
        ld a,d
        and 3
        ld d,a
        ld hl,ACOPY + 32
        add hl,de               ; the first cell, as 0xA79C works it out
        ld c,4
        ld de,(V_PP)
.row:   push bc
.cell:  ld a,(V_PN)
        cp PMAX
        jr nc,.full
        inc a
        ld (V_PN),a
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld a,(hl)
        ld (de),a
        inc de
.full:  inc hl
        djnz .cell
        pop bc
        ld a,32
        sub b
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     dec c
        jr nz,.row
        ld (V_PP),de
        ld hl,D_PAINT
        call hlib_debt_add
        pop hl
        pop de
        pop bc
        ld a,R_PAINT
        call hlib_r_set
        pop af
        HLIB_SPEED_OUT V_SPEED
        push hl
        ld hl,0xA795
        ex (sp),hl
        ld b,3
        ld a,(ix+9)
        jp r_exit
R_PAINT EQU 96                  ; 116: -8 at the entry, -12 at the exit

; The screen copy. With figures: their patterns, the game's copy at 28 MHz, the attributes.
commit: R_ENTRY
.d0:    call r_base
        HLIB_SPEED_IN V_SPEED
        push hl
        ld a,(V_N)
        ld hl,V_PREV
        or (hl)
        jr nz,.work
        pop hl                  ; nothing noted, nothing shown: the game's copy as it is
        ld a,R_C0
        call hlib_r_set
        pop af
        HLIB_SPEED_OUT V_SPEED
        push hl
        ld hl,0xA572
        ex (sp),hl
        ld hl,LINES
        jp r_exit
.work:  push bc
        push de
        push ix
        exx
        ex af,af'
        push af
        push bc
        push de
        push hl
        ld a,(LINES)
        ld (V_LNS),a
        call hlib_pace_open
.n_cov: call cover
        call hlib_pace_tick     ; (the window's time is read at least once a frame: a new room's coverage is long)
        call build
        pop hl
        pop de
        pop bc
        pop af
        ex af,af'
        exx
        pop ix
        pop de
        pop bc
        pop hl
        pop af
        ld a,R_CCALL
        call hlib_r_set
.ld:    R_LOAD
.live:  call r_chk              ; an interrupt took its count before the LD R,A: again
        jr nz,.ld
        ld hl,LINES
        call 0xA572             ; the game's copy
        push af
        R_READ
.dead:  call r_base
        pop af
        push af
        push bc
        push de
        push hl
        call show
        HLIB_SPEED_OUT V_SPEED
        ld hl,T_112             ; wait out the rest of the time the game's copy takes at its own speed
        ld a,(V_LNS)
        rra
        jr nc,.t
        ld hl,T_144
.t:     ld a,(V_SPEED)
.n_wait: call hlib_pace_wait
        ld a,R_C1
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        jp r_exit
R_C0    EQU 94                  ; 114 before the interrupt's R was kept: -8 at the entry, -12 at the exit
R_CCALL EQU 112                 ; 0: -8 at the entry, -8 after the LD R,A
R_C1    EQU 95                  ; 109: -2 at the read after the call, -12 at the exit

; The attribute copy. The noted cells that still hold their paint get their colour back for the game's copy.
acopy:  R_ENTRY
.d0:    call r_base
        HLIB_SPEED_IN V_SPEED
        push hl
        ld hl,0
        ld (V_CF),hl
        push bc
        push de
        call hlib_pace_open     ; the game's copy runs at 28 MHz here too; its own time is waited out below
        ; which way the game's copy goes this time
        ld c,1
        ld a,(AMODE)
        or a
        jr nz,.v
        inc c
        ld a,(ACNT)
        dec a
        jr nz,.v
        inc c
.v:     ld a,c
        ld (V_VAR),a
        ; lift the paint, last noted first
        ld a,(V_PN)
        or a
        jr z,.lifted
        ld b,a
        ld c,a
        add a,a
        add a,c
        ld e,a
        ld d,0
        ld hl,PREC
        add hl,de               ; after the last record
        ld a,b
        add a,PFL & 255
        ld e,a
        ld d,PFL >> 8           ; after the last flag
.lift:  dec e
        xor a
        ld (de),a
        dec hl
        ld c,(hl)               ; the colour before
        dec hl
        ld a,(hl)
        dec hl
        push hl
        ld l,(hl)
        ld h,a                  ; the cell
        cp ACOPY >> 8
        jr c,.no
        jr nz,.hi
        ld a,l
        cp ACOPY & 255
        jr c,.no
        jr .in
.hi:    cp (ACOPY + 576) >> 8
        jr c,.in
        jr nz,.no
        ld a,l
        cp (ACOPY + 576) & 255
        jr nc,.no
.in:    ld a,c
        or 0x47
        cp (hl)
        jr nz,.no               ; something else wrote the cell since
.n_lift: ld (hl),c
        ld a,1
        ld (de),a
.no:    pop hl
        djnz .lift
.lifted: pop de
        pop bc
        pop hl
        pop af
        ld a,R_ACALL            ; R as the original has it there: the game's copy can read it (0xA6B0)
        call hlib_r_set
.ld:    R_LOAD
.live:  call r_chk
        jr nz,.ld
        ld a,(AMODE)
        call 0xA618             ; the game's copy
        push af
        R_READ
.dead:  call r_base
        pop af
        push af
        push bc
        push de
        push hl
        ; the ink limit, as 0xA6C6 works it out (its first 448 cells), when the game's copy went that way
        xor a
        ld (V_RADD),a
        ld c,a
        ld a,(V_VAR)
        cp 2
        jr nz,.nl
        ld a,(APHASE)
        bit 3,a
        jr z,.p
        cpl
.p:     and 7
        jr nz,.q
        inc a
.q:     ld c,a
.nl:    ld a,c
        ld (V_LIM),a
        ; the paint again
        ld a,(V_PN)
        or a
        jr z,.painted
        ld b,a
        ld hl,PREC
        ld de,PFL
.again: ld a,(de)
        or a
        jr z,.skip
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(hl)
        or 0x47
.n_again: ld (hl),a
        ld a,h
        cp CELL0 >> 8
        jr nz,.c1
        ld a,l
        cp CELL0 & 255
        jr nz,.c1
        ld a,1
        ld (V_CF),a
.c1:    ld a,h
        cp CELL1 >> 8
        jr nz,.c2
        ld a,l
        cp CELL1 & 255
        jr nz,.c2
        ld a,1
        ld (V_CF + 1),a
.c2:    pop hl
        ; a cell whose own ink is under the limit took the short way through the game's copy; painted it takes the long one
        ld a,(V_LIM)
        or a
        jr z,.skip
        ld c,a
        inc hl
        ld a,(hl)
        dec hl
        cp (ACOPY + 448) >> 8
        jr nc,.skip
        inc hl
        inc hl
        ld a,(hl)
        dec hl
        dec hl
        and 7
        cp c
        jr nc,.skip
        ld a,(V_RADD)
        add a,2
        ld (V_RADD),a
.skip:  inc hl
        inc hl
        inc hl
        inc e
        djnz .again
.painted:
        xor a
        ld (V_PN),a
        ld hl,PREC
        ld (V_PP),hl
        ; the two cells the random byte can read: what the build shows, what the original shows
        ld a,(0x5959)
        ld (SA_B),a
        ld (SA_O),a
        ld c,a
        ld a,(0x5A5A)
        ld (SA_B + 1),a
        ld (SA_O + 1),a
        ld b,a
        ld a,(V_VAR)
        cp 3
        jr z,.sh                ; one colour everywhere: the same in both
        ld e,0x47               ; what the paint makes of a cell: bright white ink, or bright with the limit's ink
        ld a,(V_LIM)
        or a
        jr z,.pl
        or 0x40
        ld e,a
.pl:    ld a,(V_CF + 1)
        or a
        jr z,.s0
        ld a,b
        call .of
        ld (SA_O + 1),a
.s0:    ld a,(V_CF)
        or a
        jr z,.sh
        ld a,c
        call .of
        ld (SA_O),a
        jr .sh
.of:    and 0x78                ; the cell's paper, flash off, with the paint's ink and bright
        or e
        ret
.sh:    HLIB_SPEED_OUT V_SPEED
        ld hl,TA_1              ; wait out the rest of the time the game's copy takes at its own speed, by its way
        ld a,(V_VAR)
        dec a
        jr z,.t
        ld hl,TA_2
        dec a
        jr z,.t
        ld hl,TA_3
.t:     ld a,(V_SPEED)
        call hlib_pace_wait
        ld a,R_A1
        call hlib_r_set
        ld a,(V_RADD)
        call hlib_r_add
        pop hl
        pop de
        pop bc
        pop af
        jp r_exit
R_ACALL EQU 102                 ; -10; then -8 at the entry, -8 after the LD R,A
R_A1    EQU 105                 ; 119: -2 at the read after the call, -12 at the exit

; The whole screen cleared (0x5E5E: the game leaves the play picture): every sprite off. Hooked at its second
; instruction: the random byte can read address 0x5E5E itself.
cls:    R_ENTRY
.d0:    call r_base
        push bc
        ld bc,0x303B
        xor a
        out (c),a
        ld bc,NSPR * 4 * 256 + 0x57
.l:     out (c),a
        djnz .l
        ld (V_PREV),a
        pop bc
        ld a,R_CLS
        call hlib_r_set
        pop af
        push hl
        ld hl,0x5E64
        ex (sp),hl
        ld de,0x4001
        jp r_exit
R_CLS   EQU 94                  ; 114: -8 at the entry, -12 at the exit

; The random byte: A = R XOR the last one, then the byte at address A * 257.
random: ld a,r
        ld l,a
        sub RND_E               ; the value the original's LD A,R reads
        xor l
        and 0x7F
        xor l
        ld h,a
        add a,RND_X             ; R to leave
        xor l
        and 0x7F
        xor l
        ld (HLIB_V_R + 1),a
        ld a,(0xBBF7)           ; the XOR's operand: the game stores the last byte there
        xor h
        ld h,a
        ld l,a
        cp 0x59
        jr z,.c0
        cp 0x5A
        jr nz,.plain
        ld a,(SA_B + 1)
        cp (hl)
        jr nz,.plain            ; written since the attribute copy: the same in both
        ld a,(SA_O + 1)
        jr .val
.c0:    ld a,(SA_B)
        cp (hl)
.n_rnd: jr nz,.plain
        ld a,(SA_O)
        jr .val
.val:   ld (V_VAL),a
        ld a,h
        or a                    ; the flags the XOR left
        inc sp
        inc sp
        jp x_rndv
.plain: ld a,h
        or a
        inc sp
        inc sp
        jp x_rndp
RND_E   EQU 7
RND_X   EQU 126

; The coverage follows the game's foreground list: made again only when the list changes.
cover:  ld hl,FGLIST
        ld a,(hl)
        cp FGMAX + 1
        jr nc,.make             ; too long to keep: every copy
        add a,a
        add a,a
        inc a
        ld b,a
        ld de,FGC
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.make
        inc hl
        inc de
        djnz .cmp
        ret
.make:  ld hl,FGLIST
        ld a,(hl)
        cp FGMAX + 1
        jr c,.keep
        ld a,0xFF
        ld (FGC),a              ; never equal: made again next time
        jr .clr
.keep:  add a,a
        add a,a
        inc a
        ld c,a
        ld b,0
        ld de,FGC
        ldir
.clr:   ld hl,COV
        ld de,COV + 1
        ld bc,COV_END * 256 - COV - 1
        ld (hl),0
        ldir
        ld ix,FGLIST
        ld a,(ix+0)
        or a
        ret z
        ld b,a
        inc ix
.piece: push bc
        ld l,(ix+0)
        ld a,(ix+1)
        sub 0x40
        ld h,a                  ; HL = coverage byte
        ld e,(ix+2)
        ld d,(ix+3)             ; the piece: +1 bytes wide, +2 lines, +3 data, +256 mask
        push de
        exx
        pop hl
        inc h                   ; HL' = mask
        exx
        inc de
        ld a,(de)
        ld b,a
        inc de
        ld a,(de)
        ld c,a
        inc de                  ; DE = data, B = width, C = lines
.line:  push bc
        ld a,h
        cp 0x80
        jr c,.skip
        cp COV_END
        jr nc,.skip
.byte:  exx
        ld a,(hl)
        inc hl
        exx
        cpl
        ex de,hl
        or (hl)
        ex de,hl
        or (hl)
        ld (hl),a
        inc l
        inc de
        djnz .byte
        jr .next
.skip:  exx
        inc hl
        exx
        inc l
        inc de
        djnz .skip
.next:  pop bc
        ld a,l
        sub b
        add a,32
        ld l,a
        jr nc,.nc
        inc h
.nc:    dec c
        jr nz,.line
        ld de,4
        add ix,de
        pop bc
        djnz .piece
        ret

; The noted figures -> patterns in the set not shown, their attributes listed.
build:
        ld a,(V_SET)
        xor 64
        ld (V_SET),a
        ld (V_Q),a
        srl a
        ld bc,0x303B
        out (c),a               ; pattern uploads start at this slot
        ld hl,ATTRS
        ld (V_ATP),hl
        ld de,ATTRS + 1
        ld bc,NSPR * 5 - 1
        ld (hl),0
        ldir
        ld a,(V_N)
        or a
        jr z,.show
        ld b,a
        ld hl,ENTS
.fig:   push bc
        push hl
        call figure
        call hlib_pace_tick
        pop hl
        ld a,l
        add a,8
        ld l,a
        pop bc
        djnz .fig
.show:  ret

; The sprite window is the lines this copy showed; then every attribute in one run.
show:   nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,48
        ld a,(V_LNS)
        rra
.n_win: ld a,48 + 111
        jr nc,.w
        ld a,48 + 143
.w:     nextreg 0x19,a
        ld bc,0x303B            ; sprite 0 for the attribute port (NextReg 0x34 does not move the port's index)
        xor a
.n_sel: out (c),a
        ld hl,ATTRS
        ld bc,(NSPR * 5) * 256 + 0x57
        otir
        ld hl,(V_ATP)
        ld de,0 - ATTRS
        add hl,de
        ld a,l
        ld (V_PREV),a           ; bytes of attributes in use: zero = none shown
        xor a
        ld (V_N),a
        ld hl,STASH
        ld (V_STP),hl
        ret

; HL = the figure's entry.
figure: ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld (V_BUF),de
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld (V_G),bc
        push bc
        pop ix                  ; IX = graphic
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        push af
        and 3
        ld (V_KIND),a
        pop af
        swapnib
        and 7
        ld (V_SH),a
        inc l
        ld a,(hl)
        ld (V_FN),a
        push bc                 ; the mask
        ; position: x = 32 + column * 8, y = 32 + 48 + line
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_X),hl
        ld a,d
        and 0x3F
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or b
.n_y:   add a,80
        ld (V_Y),a
        ld a,d
        sub 0x40
        ld d,a                  ; DE = coverage
        ld a,(V_KIND)
        cp 1
        jr nz,.fwd
        ld a,e
        add a,3
        ld e,a                  ; mirrored: from the fourth byte, backwards, as the plotter
.fwd:   push de
        exx
        pop de
        pop hl                  ; HL' = mask, DE' = coverage
        exx
        ld hl,PBUF
        ld (V_DEST),hl
        ld a,(V_KIND)
        cp 2
        ld a,34
        jr nz,.r
        ld a,16
.r:     ld (V_ROWS),a
.row:   exx
        push de
        ld a,d
        cp 0x80
        jr c,.off
        cp COV_END
        jr c,.on
.off:   ld de,Z8 + 3
.on:    exx
        ld de,(V_DEST)
        ld a,(V_KIND)
        or a
        jr z,.n4
        dec a
        jr z,.m4
        call cell_n
        call cell_n
        ld a,e
        add a,120
        ld e,a
        call cell_n
        ld bc,0x00FF
        call emit
        jr .end
.n4:    call cell_n
        call cell_n
        ld a,e
        add a,120
        ld e,a
        call cell_n
        call cell_n
        jr .end
.m4:    ld a,e
        add a,132
        ld e,a
        call cell_m
        ld a,e
        sub 8
        ld e,a
        call cell_m
        ld a,e
        sub 128
        ld e,a
        call cell_m
        ld a,e
        sub 8
        ld e,a
        call cell_m
.end:   exx
        pop de
        ld a,e
        add a,32
        ld e,a
        jr nc,.nc
        inc d
.nc:    exx
        ld hl,(V_DEST)
        ld a,l
        add a,8
        ld l,a
        jp p,.same
        ld l,0
        inc h
.same:  ld (V_DEST),hl
        ld hl,V_ROWS
        dec (hl)
        jr nz,.row
        call colour
        ; upload and attributes
        ld a,(V_KIND)
        cp 2
        ld a,3
        jr nz,.u
        ld a,1
.u:     ld hl,PBUF
.blk:   push af
        ld bc,0x005B
        otir
        push hl
        ld hl,(V_X)
        call attr
        ld hl,(V_X)
        ld bc,16
        add hl,bc
        call attr
        ld a,(V_Y)
        add a,16
        ld (V_Y),a
        pop hl
        pop af
        dec a
        jr nz,.blk
        ret

; One sprite: HL = x (9 bits), V_Y, the next pattern number.
attr:   ex de,hl
        ld hl,(V_ATP)
        ld (hl),e
        inc hl
        ld a,(V_Y)
        ld (hl),a
        inc hl
        ld a,d
        and 1
        ld d,a
        ld a,(V_LINE)
        swapnib
        or d
        ld (hl),a
        inc hl
        ld a,(V_Q)
        ld e,a
        srl a
.n_q:   or 0xC0
        ld (hl),a
        inc hl
        ld a,e
        rrca
        rrca
        and 0x40
        or 0x80
        ld (hl),a
        inc hl
        ld (V_ATP),hl
        ld a,e
        inc a
        ld (V_Q),a
        ret

; A painted figure: each ink pixel of the patterns just built takes its colour from the figure's colour block, laid out
; as the patterns are (a page at slot 6 for the loop; the interrupt never touches that slot). No block: white, line 0.
colour: xor a
        ld (V_LINE),a
        ld a,(V_KIND)
        cp 2
        jr nz,.large
        ld a,(V_FN)
        cp SPLN
        ret nc
        ld l,a
        add a,a
        add a,l
        ld l,a
        ld h,SPL >> 8
        ld a,(hl)
        or a
        ret z
        ld c,a                  ; page
        inc l
        ld a,(V_SH)
        add a,(hl)
        ld b,a                  ; address high byte
        inc l
        ld a,(hl)
        ld (V_LINE),a
        ld ixl,1
        jp .go
.large: ld de,(V_G)
        ld a,d
        cp 0xE0
        jr nc,.table
        ; a copy of the shift buffer: which frame of 0xE154 and which shift it holds is found from its bytes (two
        ; running sums over the 136), since the record's frame and x can have moved on since the buffer was made
        ex de,hl
        ld bc,136 * 256
        ld e,c
        ld d,c
.sum:   ld a,d                  ; three keys: a sum, a sum of the running sums, a rotate-and-XOR
        rlca
        xor (hl)
        ld d,a
        ld a,(hl)
        add a,c
        ld c,a
        add a,e
        ld e,a
        inc hl
        djnz .sum
        ld hl,HPL
        ld a,(hl)
        or a
        ret z
        ld b,a
        inc hl
.hf:    ld a,(hl)
        cp c
        jr nz,.hn
        inc hl
        ld a,(hl)
        dec hl
        cp e
        jr nz,.hn
        inc hl
        inc hl
        ld a,(hl)
        dec hl
        dec hl
        cp d
        jr z,.hh
.hn:    inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .hf
        ret                     ; not a painted frame: white
.hh:    inc hl
        inc hl
        inc hl
        ld a,(hl)               ; the shift
        ld (V_SH),a
        inc hl
        ld a,(hl)               ; the frame
        ld l,a
        add a,a
        add a,l
        add a,EPL & 255
        ld l,a
        ld h,EPL >> 8
        ld a,(V_KIND)
        or a
        jr z,.en
        inc l                   ; mirrored: its own page
.en:    ld a,(hl)
        or a
        ret z
        ld c,a
        ld a,(V_KIND)
        or a
        jr nz,.el
        inc l
.el:    inc l
        ld a,(hl)
        ld (V_LINE),a
        ld a,(V_SH)
        ld b,a
        add a,a
        add a,b
        add a,0xC0
        ld b,a                  ; one block of 768 a shift
        ld ixl,3
        jr .go
.table:
        ld hl,LPL
        ld a,(hl)
        or a
        ret z
        ld b,a
        inc hl
.find:  ld a,(hl)
        cp e
        jr nz,.nx
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr z,.hit
.nx:    ld a,l
        add a,7
        ld l,a
        djnz .find
        ret
.hit:   inc hl
        inc hl
        ld a,(hl)
        ld (V_LINE),a
        inc hl
        ld a,(V_KIND)
        or a
        jr z,.pg
        inc hl
        inc hl
.pg:    ld c,(hl)
        inc hl
        ld b,(hl)
        ld ixl,3
.go:    ld a,c
        nextreg 0x56,a
        ld c,0                  ; BC = the colours
        ld de,PBUF
.m:     ld a,(de)
        ld l,a
        ld h,MT >> 8
        ld a,(bc)
        and (hl)
        dec h
        or (hl)
        ld (de),a
        inc bc
        inc e
        jr nz,.m
        inc d
        dec ixl
        jr nz,.m
        nextreg 0x56,0
        ret

; One byte of the figure: graphic at IX, mask at HL', coverage at DE'; 4 pattern bytes at DE.
cell_n: ld b,(ix+0)
        inc ix
        exx
        ld a,(de)
        ld c,a
        inc e
        ld a,(hl)
        inc hl
        or c
        ex af,af'
        ld a,c
        cpl
        exx
        and b
        ld b,a
        ex af,af'
        ld c,a
        jr emit
cell_m: ld l,(ix+0)
        inc ix
        ld h,REV
        ld b,(hl)
        exx
        ld a,(de)
        ld c,a
        dec e
        ld a,(hl)
        inc hl
        exx
        ld l,a
        ld a,(hl)
        exx
        or c
        ex af,af'
        ld a,c
        cpl
        exx
        and b
        ld b,a
        ex af,af'
        ld c,a
; B = graphic, C = mask -> 4 bytes at DE (E moves on by 4).
emit:   ld a,c
        swapnib
        xor b
        and 0x0F
        xor b
        ld l,a
        ld h,TLO >> 8
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        ld a,(hl)
        ld (de),a
        inc e
        ld a,b
        swapnib
        xor c
        and 0xF0
        xor c
        ld l,a
        ld h,TLO >> 8
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        ld a,(hl)
        ld (de),a
        inc e
        ret
        ASSERT $ <= IRQ_PAGE * 256 + 255
        ORG IRQ_PAGE * 256 + 255
        DW irq                  ; the IM 2 vector while I = IRQ_PAGE
; The game's interrupt while I = IRQ_PAGE (the vector just above).
irq:    push af                 ; 1
        ld a,r                  ; 2: t0 = R at the interrupt + ACK_R + 3
        ld (V_T0),a
        push hl
        ld a,(V_I)              ; the game's own vector
        ld h,a
        ld l,0xFF
        ld a,(hl)
        ld (V_JP + 1),a
        inc hl
        ld a,(hl)
        ld (V_JP + 2),a
        ld a,0xC3
        ld (V_JP),a
        pop hl
        pop af
        call V_JP               ; the game's routine with the game's registers; its RETI comes back here
        push af
        ld a,r                  ; t1 = t0 + 19 + the game's way (its vector's code to the RETI)
        ld (V_T1),a
        push hl
        push bc
        ld hl,6
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; where the interrupt came
        call irq_live
.n_add: jr c,.out
        ld a,(V_T0)             ; the hook's own code: the count the game's way gives, to V_IG
        ld b,a
        ld a,(V_T1)
        sub b
        add a,(ACK_R - 19) & 0xFF
        ld b,a
        ld a,(V_IG)
        add a,b
        and 0x7F
        ld (V_IG),a
.out:   ld a,(V_T1)             ; R at the RET as the game's way leaves it: t1 - 22, less the 4 M1 after the LD R,A
        ld b,a
        sub 26
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a
        pop bc
        pop hl
        pop af
        ret
; HL = an address the interrupt came from. C: R is the game's there (live). A, F, B, C lost.
irq_live:
        ld a,h
        cp 0x20
        ret c                   ; below the code page
        cp 0x40
        ccf
        ret c                   ; the game's code
        push de
        ld de,LIVE
.l:     ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        or c
        jr z,.dead
        push hl
        or a
        sbc hl,bc
        pop hl
        ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        jr c,.l                 ; before this range
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.l                ; after it
        pop de
        ret
.dead:  pop de
        or a
        ret
LIVE:   DW commit, commit.d0, commit.live, commit.dead, acopy, acopy.d0, acopy.live, acopy.dead
        DW note0, note.d0, paint, paint.d0, cls, cls.d0, r_chk, r_chk.end, r_exit.live, r_exit.end, 0
CODE_END:
        ASSERT CODE_END <= KT
        SAVEBIN "heartland_code.bin",0x2000,CODE_END-0x2000

        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,pal9
        ld b,0
.pl:    ld a,(hl)
        nextreg 0x44,a          ; 9 bits a colour: RRRGGGBB, then the last blue bit
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .pl
        nextreg 0x4B,0          ; index 0 clear
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,48
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, S L U
        ret
; 16 lines of 16: 1 ink (bright white), 2 the mask's border (black); 3-15 a painted line's colours (the build fills them in).
pal9:   DS 512
SETUP_END:
        SAVEBIN "heartland_setup.bin",0xD000,SETUP_END-0xD000

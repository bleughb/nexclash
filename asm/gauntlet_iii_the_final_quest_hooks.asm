; Gauntlet III: The Final Quest (U.S. Gold 1991, 128K): figures in colours of their own on Layer 2, all worlds from memory.
; Engine nexclash/gauntlet_iii_the_final_quest.py, facts games/gauntlet_iii_the_final_quest.md, places docs/sites (SITE_* names).
;
; Every pass runs inside the interrupt routine: the view buffer goes to the screen, the map is drawn into the buffer anew, then the
; figures over it. The hooks leave the figures out of the buffer and put them on a hidden Layer 2 picture, in the game's own order;
; the pictures change places with the next copy.
;   h_fig    the three plotters: a ready coloured picture, clipped as the original does; with the object's "covered" flag its dots
;            stay behind the scenery's own mask
;   h_map    the map is drawn anew: a new picture begins; drawn twice without a copy, at 28 MHz, so that wiping the unseen figures costs nothing
;   h_copy   the pictures change places, the game's copy runs at 28 MHz, the hidden picture is cleared
;   h_char   a character printed over the view takes the figures' dots out of its cell
;   h_turn   the game has turned a hero's picture round in place
;   h_level  a level's pictures and colours
;   h_load   a block of the tape, from the Next's memory
;
; This page stands in slot 1 only while a hook runs (the small pieces x_* and e_* in the game's own dead loader code change it), so the
; game sees the ROM. Layer 2's lines go through slots 5 to 7, pictures and packed blocks through slot 0.
; Speed: the work runs at 28 MHz; the original's time is waited out at the caller's speed in rounds of 26 T, what is over goes to the
; next hook (v_debt). R is not kept: the game never reads it.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_LV   EQU 25                  ; not-address: the levels' and heroes' lists
PG_L2   EQU 26                  ; not-address: 26-29 picture A, 30-33 picture B, 34 spare; the pictures begin at 35
ALLIN   EQU 0xA000              ; not-address: the MMU slot 5 window
CLEAR   EQU 0xE3                ; not-address: the transparent colour
WALK    EQU SITE_LOCAL_WALK      ; the first state of the walkers; they end in the same 256 bytes
SHIFT   EQU 8                   ; the picture lies 8 columns to the right, so that a line's left margin stays in its line
VIEW    EQU 128                 ; lines of the view
MAXBOX  EQU 32                  ; objects of the game
NSLOT   EQU 6                   ; kinds of a level with colours of their own
TABLO   EQU 0x700               ; not-address: a picture's address / 16, the first one
MAXDEBT EQU 0x100               ; rounds that later hooks make good for at most
; the original's time in rounds of 26 T, without the hooks' parts at the caller's speed; a plot's lines in 1/16 rounds
OWE_COPY   EQU 2227
OWE_MAP    EQU 3565
OWE_MAP0   EQU 3516
OWE_PLOT   EQU 0x10000 - 1
OWE_TALL   EQU 84
OWE_TALLC  EQU 145
OWE_SMALL  EQU 62
OWE_SMALLC EQU 107
OWE_TOP    EQU 3                ; the original's own time for cutting a figure off at the top
; the hooks' own time at 28 MHz where memory waits: rounds; lines in 1/32, tested lines in 1/16 rounds
FAST_FIG   EQU 9
FAST_LINE  EQU 87
FAST_LINES EQU 62
FAST_MASK  EQU 26               ; a line whose scenery mask is looked at takes this more
FAST_COVS  EQU 21               ; a small figure behind the scenery, whatever its lines
FAST_TEST  EQU 117
FAST_TESTS EQU 67
FAST_TURNED EQU 4               ; a line drawn turned round takes this more (lines in 1/32)
FAST_COPY  EQU 352
FAST_BOX   EQU 3
FAST_CLR   EQU 60
FAST_CLRS  EQU 44
FAST_MAP   EQU 565
SLOW_MAP   EQU 8
SLOW_TURN  EQU 13


        ORG ORGP
        ALIGN 256
pal:    ds 256,CLEAR            ; Layer 2 colours by entry (the build writes them)
tab:    ds 0x570 * 2,0          ; per picture address / 16: page (0: none; bit 7: it lies turned round), place / 32
; variables
v_spd:  db 0                    ; the caller's speed
v_debt: dw 0
v_mem:  db 1                    ; 1: memory does not wait at 28 MHz (the start-up measures it)
v_new:  db 0                    ; 1: the map has been drawn since the last copy
v_page: db PG_L2 + 4            ; the first page of the hidden picture
v_bc:   dw 0
v_hl:   dw 0
v_h:    db 0                    ; lines of the picture drawn
v_h0:   db 0                    ; lines of the figure as the game asked for it: its time and registers
v_look: dw 0                    ; the picture drawn: the game's own, or a walker's that lost its type
v_w:    db 0                    ; dots of a line, margin included
v_r0:   db 0                    ; the first line shown, margin included
v_n:    db 0                    ; how many
v_y0:   db 0                    ; and where on the screen
v_pg:   db 0
v_src:  dw 0                    ; the picture's place in its page
v_cov:  db 0                    ; lines that were tested dot by dot
v_fast: dw 0
v_shown: dw boxa                ; the boxes of the picture on show
boxes:  dw boxb                 ; of the hidden one
boxa:   ds 1 + 4 * MAXBOX,0     ; how many, then column, line, lines, width of each figure
boxb:   ds 1 + 4 * MAXBOX,0
regs:   ds 20,0                 ; the start-up tail's register block

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/dzx0.inc"

; ---- DE rounds of the original against HL rounds of the hook at 28 MHz where memory waits; the rest is waited out.
; The caller's speed is back afterwards. A, F, B, DE, HL lost
settle: ld a,(v_mem)
        or a
        jr z,.slow
        push de                 ; 0.8 of it: 1 - 1/4 + 1/16 - 1/64
        ex de,hl
        ld h,d
        ld l,e
        ld b,2
        bsrl de,b
        or a
        sbc hl,de
        bsrl de,b
        add hl,de
        bsrl de,b
        or a
        sbc hl,de
        pop de
.slow:  ld a,(v_spd)
        or a
        jr z,.z
.s:     add hl,hl
        dec a
        jr nz,.s
.z:     ex de,hl
        or a
        sbc hl,de
        ld de,(v_debt)
        add hl,de
        bit 7,h
        jr nz,.late
        ld de,0
        ld (v_debt),de
        ld a,h
        or l
        jr z,.out
        ld a,(v_spd)
.neg_speed: nextreg 0x07,a
.neg_wait:
.w:     dec hl
        ld a,h
        or l
        jr nz,.w                ; 26 T a round
        ret
.late:  ld a,h                  ; all of it at 28 MHz: nothing is to spare
        cp high (0x10000 - MAXDEBT)
        jr nc,.keep
        ld hl,0x10000 - MAXDEBT
.keep:  ld (v_debt),hl
.out:   ld a,(v_spd)
.neg_late_speed: nextreg 0x07,a
        ret

; ---- slots 5 to 7 = the picture whose first page is A, from the 32 lines line D is in; D = its place there. A lost
window: push de
        ld e,a
        ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,e
        nextreg 0x55,a
        inc a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        pop de
        ld a,d
        and 31
        or high ALLIN
        ld d,a
        ret
; the game's own pages back. A lost
home:   nextreg 0x55,5
        ld a,(SITE_LOCAL_VAR_BANK)
        and 7
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ret

; ---------------------------------------------------------------- the figures: A = lines, HL = picture, B, C = line, column, IX = object
; E * D / 32 rounds more for v_fast. A, F, B, DE, HL lost
book:   mul d,e
        ld b,5
        bsrl de,b
        ld hl,(v_fast)
        add hl,de
        ld (v_fast),hl
        ret

h_fig:  ld (v_h),a
        add a,b
        jp z,.nothing
        ld (v_bc),bc
        HLIB_SPEED_IN_ABC v_spd
        ld (v_hl),hl
        ld (v_look),hl
        ld a,(v_h)
        ld (v_h0),a
        ld a,(ix+6)
        cp high WALK
.neg_walk: jp z,.walker
.looked: ld a,(v_look + 1)
        sub high (16 * TABLO)
        cp high (16 * 0x570)    ; not-address: the table's length in pictures' addresses / 16
        jp nc,.none             ; no place of a picture
        ld de,(v_look)
        ld b,4
        bsrl de,b
        ld hl,tab - 2 * TABLO
        add hl,de
        add hl,de
        ld a,(hl)
        or a
        jp z,.none
        ld (v_pg),a
        inc hl
        ld d,(hl)
        ld e,32
        mul d,e
        ld (v_src),de
; which lines of it, margin included: B = the first one, D = where it stands, A = how many
        ld a,(v_h)
        ld h,a
        ld a,(v_bc + 1)
        ld b,0
        cp VIEW
        jp z,.none
        jr c,.pos
        neg                     ; it starts above the view
        ld e,a
        ld a,(v_h0)
        dec a
        cp e
        jp c,.none              ; nothing of it is seen
        ld a,e
        cp h
        jp nc,.right
        inc a
        ld b,a
        ld d,0
        jr .y
.pos:   ld d,a
        dec d
        jp p,.y
        ld d,0                  ; line 0: the upper margin is outside
        inc b
.y:     ld a,b
        ld (v_r0),a
        ld a,d
        ld (v_y0),a
        ld a,h
        add a,2
        sub b
        ld e,a
        ld a,VIEW
        sub d
        cp e
        jr c,.cut
        ld a,e
.cut:   ld (v_n),a
        ld a,h
        cp 16
        ld a,26
        jr nz,.w
        ld a,18
.w:     ld (v_w),a
        ld hl,FAST_FIG
        ld (v_fast),hl
        ld a,(v_bc)
        and 0xF8
        cp 0xF0
        jp nc,.right
        add a,SHIFT - 1
        ld c,a                  ; C = its first column in the picture
; remembered for the clearing
        ld hl,(boxes)
        ld a,(hl)
        cp MAXBOX
        jp nc,.none
        inc (hl)
        add a,a
        add a,a
        inc a
        add hl,a
        ld (hl),c
        inc hl
        ld a,(v_y0)
        ld d,a
        ld (hl),a
        inc hl
        ld a,(v_n)
        ld (hl),a
        inc hl
        ld a,(v_w)
        ld (hl),a
        ld e,a
        push de                 ; D = line
        ld a,(v_r0)
        ld d,a
        mul d,e
        ld hl,(v_src)
        add hl,de               ; HL = the first line's place
        pop de
        ld e,c
        ld a,(v_pg)
        and 0x7F
        nextreg 0x50,a
        ld a,(v_page)
        call window
        push ix
        ld a,(v_n)
        ld b,a
        ld a,(ix+9)
        cpl
        and 1
        ld (v_plain),a
        jp z,.behind
.front: ld ixl,b
        xor a
        ld (v_cov),a
        ld a,(v_h)
        cp 16
        jp z,.small
        ld a,(v_pg)
        rlca
.neg_turn: jp c,.turned
        xor a                   ; the transparent entry
.la:    DUP 26
        ldix
        EDUP
        add de,256 - 26
        dec ixl
        jp nz,.la
        jp .drawn
.turned: add hl,25
        xor a
.lb:    DUP 26
        lddx
        EDUP
        add hl,52
        add de,256 - 26
        dec ixl
        jp nz,.lb
        jp .drawn
.small: xor a                   ; the small ones are never turned round
.lc:    DUP 18
        ldix
        EDUP
        add de,256 - 18
        dec ixl
        jp nz,.lc
        jp .drawn
; right of the view: the original draws in columns of the buffer nobody sees. Only its flag, registers and time are kept
.right: ld hl,4                 ; rounds of its own
        ld (v_fast),hl
        ld a,(ix+9)
        res 0,(ix+9)
        cpl
        and 1
        ld (v_plain),a
        jp .timed
; the scenery's mask is made for the lines the game asked for: a walker of another size stands before the scenery
.behind: res 0,(ix+9)
        ld a,(v_h)
        ld c,a
        ld a,(v_h0)
        cp c
.neg_cov: jp nz,.front
        ld ixl,b
        jp .covered
; The game's walkers (their routine at WALK) take their type from a table by a direction that is sometimes left over: a type 13 or 33
; too far on, another monster's or nobody's picture. Then the first picture of their own is shown. A walker's own types go up to + 7
.walker: ld a,(ix+5)
        cp low WALK
        jp c,.looked
        ld a,(ix+13)
        cp 53                   ; the first type of a level
        jp c,.looked
        ld e,a
        add a,7
        cp (ix+0)
        jp nc,.looked
        ld d,5
        mul d,e
        ld hl,SITE_LOCAL_TYPES
        add hl,de
        ld a,(hl)
        and 3
        ld b,16
        jr z,.size
        ld b,32
        dec a
        jr z,.size
        ld b,24
.size:  inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_look),de
        ld a,b
        ld (v_h),a
        jp .looked
; its last line is just above the view, as often: the game's own plotter goes back at once
.nothing: ld a,(v_h)
        cp 24
        jp x_orig
; nothing is known of it, or no line to be seen: the game's own plotter
.none:  ld a,(v_spd)
        nextreg 0x07,a
        ld bc,(v_bc)
        ld hl,(v_hl)
        ld a,(v_h0)
        cp 24
        jp x_orig
.drawn: pop ix
.neg_slots: nextreg 0x50,0xFF
        call home
        ld a,(v_n)
        ld d,a
        ld a,(v_cov)
        ld e,a
        ld a,d
        sub e
        ld d,a                  ; lines that went at once
        ld a,(v_h)
        cp 16
        ld e,FAST_LINE
        jr nz,.t1
        ld e,FAST_LINES
.t1:    call book
        ld a,(v_cov)
        add a,a
        ld d,a
        ld a,(v_h)
        cp 16
        ld e,FAST_TEST
        jr nz,.t2
        ld e,FAST_TESTS
.t2:    call book
        ld a,(v_h)
        cp 16
        jr z,.timed             ; the small ones are never turned round
        ld a,(v_pg)
        rlca
        jr nc,.timed
        ld a,(v_n)
        ld d,a
        ld e,FAST_TURNED
        call book
.timed:
; the last line's end, as the original leaves it in HL', and its time
        ld a,(v_h0)
        ld h,a
        ld a,(v_bc + 1)
        ld l,a
        add a,h
        cp VIEW
        jr c,.b1
        ld a,VIEW
.b1:    ld c,a                  ; the line behind the last one
        bit 7,l
        jr nz,.b2               ; from line 0 on
        sub l
.b2:    ld b,a                  ; B = the original's lines
        ld d,c
        ld e,32
        mul d,e
        ld a,(v_bc)
        rrca
        rrca
        rrca
        and 31
        ld hl,SITE_LOCAL_BUFFER
        add hl,de
        add hl,a
; right of the view its address never leaves the first line's 256 bytes: the game counts the columns in L alone
        ld a,(v_bc)
        cp 0xF0
        jr c,.in
        cp 0xF8
        jr nc,.wrap
        ld a,(v_h0)
        cp 16
        jr z,.in
.wrap:  ld a,c
        sub b
        rrca
        rrca
        rrca
        and 31
        add a,high SITE_LOCAL_BUFFER
        ld h,a
.in:    push hl
        ld hl,v_owes
        ld a,(v_h0)
        cp 16
        jr z,.b3
        inc hl
        inc hl
.b3:    ld a,(v_plain)
        or a
        jr nz,.b4
        inc hl
.b4:    ld e,(hl)
        ld d,b
        mul d,e
        ld b,4
        bsrl de,b
        add de,OWE_PLOT
        ld a,(v_bc + 1)
        rlca
        jr nc,.whole
        add de,OWE_TOP
.whole: ld hl,(v_fast)
        call settle
        pop hl
.neg_end: exx
        jp x_ret

; behind the scenery: 3 bytes of the game's front mask a line; a dot of the margin goes with the next dot of the figure.
; second set: HL = the line's mask, B = bytes of it, C = line (0: the upper margin), D = lines of the figure, E = lines tested
.covered: ld a,(v_h)
        exx
        ld d,a
        ld hl,SITE_LOCAL_FRONT_TALL
        ld b,3
        cp 32
        jr z,.m
        ld hl,SITE_LOCAL_FRONT_MID
        cp 24
        jr z,.m
        ld hl,SITE_LOCAL_FRONT_SMALL
        dec b
.m:     ld a,(v_r0)
        ld c,a
        ld e,0
        or a
        jr z,.m0
        dec a
        add hl,a
        add hl,a
        add hl,a
.m0:    exx
        ld a,(v_h)
        cp 16
        jp z,.cs
        ld a,(v_pg)
        rlca
        jp c,.ct
.cp:    call mask
        jr nz,.cp1
        DUP 26
        ldix
        EDUP
        jr .cp2
.cp1:   call test_plus
.cp2:   add de,256 - 26
        call down
        dec ixl
        jp nz,.cp
        jp .cend
.ct:    add hl,25
.ct0:   call mask
        jr nz,.ct1
        DUP 26
        lddx
        EDUP
        jr .ct2
.ct1:   call test_minus
.ct2:   add hl,52
        add de,256 - 26
        call down
        dec ixl
        jp nz,.ct0
        jp .cend
.cs:    call mask
        jr nz,.cs1
        DUP 18
        ldix
        EDUP
        jr .cs2
.cs1:   call test_small
.cs2:   add de,256 - 18
        call down
        dec ixl
        jp nz,.cs
.cend:  exx
        ld a,e
        exx
        ld (v_cov),a
        ld a,(v_n)
        ld d,a
        ld e,FAST_MASK
        push de
        call book
        ld a,(v_h)
        cp 16
        jr nz,.notsmall
        add hl,FAST_COVS
        ld (v_fast),hl
.notsmall:
        pop de
        pop ix
        res 0,(ix+9)
        push ix
        jp .drawn

; is anything of the scenery in front in this line? NZ, or Z and A = 0
mask:   exx
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or (hl)
        dec l
        dec l
        exx
        ret
; the next line's mask: the same again for the two margins
down:   exx
        ld a,c
        inc c
        or a
        jr z,.k
        cp d
        jr z,.k
        inc l
        inc l
        inc l
.k:     exx
        ret
; one dot, about the same time whether it is hidden (39 T) or not (36 T); A = 0, C keeps the copy's counting away from B
        MACRO DOT test,cond,copy
        test
        jr cond,$ + 6
        inc hl
        inc de
        jr $ + 4
        copy
        ENDM
        MACRO DOTB test,cond,copy
        test
        jr cond,$ + 6
        dec hl
        inc de
        jr $ + 4
        copy
        ENDM
        MACRO TESTED dot,copy,bytes
        exx
        inc e
        ld a,(hl)
        exx
        ld b,a
        ld c,255                ; not-address: a counter that may fall by 9
        xor a
        dot <bit 7,b>,z,copy    ; the left margin
        DUP bytes
        exx
        ld a,(hl)
        inc l
        exx
        ld b,a
        ld c,255                ; not-address: as above
        xor a
        DUP 8
        dot <rlc b>,nc,copy
        EDUP
        EDUP
        dot <bit 0,b>,z,copy    ; the right one
        exx
        DUP bytes
        dec l
        EDUP
        exx
        ret
        ENDM
test_plus: TESTED DOT,ldix,3
test_small: TESTED DOT,ldix,2
test_minus: TESTED DOTB,lddx,3

; ---------------------------------------------------------------- the map is drawn into the buffer anew
h_map:  push hl
        ld a,1
        ld (v_new),a
        ld hl,(boxes)
        ld a,(hl)
        or a
        jr nz,.again
        ld hl,(v_debt)
        add hl,0x10000 - SLOW_MAP
        ld (v_debt),hl
        pop hl
        jp x_map
; drawn a second time with no copy between: figures nobody will see are wiped, for which the original has no time. So the game's own
; map runs at 28 MHz too: 3 parts in 4 of its time are free, far more than 32 figures take
.again: push bc
        push de
        HLIB_SPEED_IN_ABC v_spd
        ld hl,FAST_MAP
        ld (v_fast),hl
        call clear
        pop de
        pop bc
        pop hl
        ld a,(SITE_LOCAL_VAR_FINE_Y)
        call SITE_LOCAL_MAP_REST
        push af
        push bc
        push de
        push hl
        ld de,OWE_MAP
        ld a,(SITE_LOCAL_VAR_FINE_Y)
        and 15
        jr nz,.whole
        ld de,OWE_MAP0          ; no first tile cut in each column
.whole: ld hl,(v_fast)
.neg_late: call settle
        pop hl
        pop de
        pop bc
        pop af
        jp x_ret

; the hidden picture is emptied where its figures stood. All but the index and second registers lost
clear:  ld hl,(boxes)
        ld b,(hl)
        ld (hl),0
        inc hl
.neg_clear: inc b
        jp .next
.box:   push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push hl
        push af
        push bc
        ld a,(v_page)
        call window
        ld c,e
        ex de,hl
        pop de
        pop af
        push de
        ld b,d
        cp 26
        ld a,0
        jp nz,.small
.l:     DUP 26
        ld (hl),a
        inc l
        EDUP
        ld l,c
        inc h
        djnz .l
        ld e,FAST_CLR
        jp .t
.small: DUP 18
        ld (hl),a
        inc l
        EDUP
        ld l,c
        inc h
        djnz .small
        ld e,FAST_CLRS
.t:     pop af
        ld d,a
        call book
        ld hl,(v_fast)
        add hl,FAST_BOX
        ld (v_fast),hl
        pop hl
        pop bc
.next:  dec b
        jp nz,.box
        jp home

; ---------------------------------------------------------------- the copy of the view
h_copy: HLIB_SPEED_IN v_spd
        push hl
        push af
        ld hl,(v_debt)          ; a pass starts at a frame's edge: what the last one owed is gone with it, but for the heroes' turning
        bit 7,h
        jr z,.owes
        ld a,h
        inc a
.neg_owed: jr nz,.gone          ; 256 rounds and more: text over the view, then the map's own
        ld a,l
        cp 0x100 - 2 * SLOW_TURN
        jr nc,.owes
.gone:        ld hl,0x10000 - 2 * SLOW_TURN
        ld (v_debt),hl
.owes:  ld hl,FAST_COPY
        ld (v_fast),hl
        ld a,(v_new)
        or a
.neg_flip: jr z,.same           ; the same view once more: the same figures
        ld hl,(boxes)
        ld de,(v_shown)
        ld (v_shown),hl
        ld (boxes),de
        ld a,(v_page)
        cp PG_L2
        jr z,.a
        nextreg 0x12,PG_L2 / 2 + 2
        ld a,PG_L2
        jr .set
.a:     nextreg 0x12,PG_L2 / 2
        ld a,PG_L2 + 4
.set:   ld (v_page),a
.same:  pop af
        pop hl
        ld iy,SITE_LOCAL_BUFFER + 2
        call SITE_LOCAL_COPY_BOTH
        push af
        push bc
        push de
        push hl
        ld a,(v_new)
        or a
        jr z,.done
        xor a
        ld (v_new),a
        call clear
.done:  ld hl,(v_fast)
        ld de,OWE_COPY
        call settle
        pop hl
        pop de
        pop bc
        pop af
        jp x_ret

; ---------------------------------------------------------------- a character at row B, column C of the view
h_char: ld hl,(v_shown)
        ld a,(hl)
        or a
.neg_char: jr z,.out
        ld a,b
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,c
        inc a
        add a,a
        add a,a
        add a,a
        ld e,a
        HLIB_SPEED_IN_ABC v_spd
        ld a,(v_page)
        xor PG_L2 ^ (PG_L2 + 4)
        call window
        ld b,8
        xor a
        ld c,e
.l:     ld e,c
        DUP 8
        ld (de),a
        inc e
        EDUP
        inc d
        djnz .l
        call home
        ld hl,24
        ld de,0
        call settle
.out:   jp x_char

; ---------------------------------------------------------------- the picture at HL has been turned round by the game
h_turn: push de
        ld a,h
        sub high (16 * TABLO)
        cp high (16 * 0x570)    ; not-address: as above
        jr nc,.out
        ex de,hl
        push bc
        ld b,4
        bsrl de,b
        pop bc
        ld hl,tab - 2 * TABLO
        add hl,de
        add hl,de
        ld a,(hl)
        or a
        jr z,.out
.neg_flag: xor 0x80
        ld (hl),a
.out:   ld hl,(v_debt)
        add hl,0x10000 - SLOW_TURN
        ld (v_debt),hl
        pop de
        jp x_turn

; ---------------------------------------------------------------- a level: its pictures' places, its colours, who the heroes are
h_level: push bc
        push de
        push hl
        call level
        pop hl
        pop de
        pop bc
        jp x_level
level:  HLIB_SPEED_IN_ABC v_spd
        nextreg 0x50,PG_LV
        ld hl,tab + 2 * (0x920 - TABLO)         ; not-address: the first of a level's pictures, / 16
        ld de,tab + 2 * (0x920 - TABLO) + 1     ; not-address: as above
        ld bc,2 * (0xA50 - 0x920) - 1           ; not-address: up to the first hero's
        ld (hl),0
        ldir
        ld a,(SITE_LOCAL_VAR_LEVEL)
        ld c,a
        swapnib
        and 7
        ld d,a
        ld e,5                  ; levels of a world
        mul d,e
        ld a,c
        and 15
        add a,e
        add a,a
        ld hl,0
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,3 * NSLOT
        ld de,slots
.c:     ld a,(de)
        inc de
        nextreg 0x40,a
        ld a,(hl)
        inc hl
.neg_colour: nextreg 0x41,a
        djnz .c
        ld b,(hl)
        inc hl
.p:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,tab
        add hl,de
        ex de,hl
        pop hl
        ldi
        ldi
        inc bc
        inc bc
        djnz .p
; who plays: 8 bytes of a picture that is never turned
        ld de,SITE_LOCAL_HERO_ONE + 0x918       ; not-address: the first picture that is never turned
        ld hl,tab + 2 * (0xA50 - TABLO)         ; not-address: / 16
        call hero
        ld de,SITE_LOCAL_HERO_TWO + 0x918       ; not-address: as above
        ld hl,tab + 2 * (0xB60 - TABLO)         ; not-address: / 16
        call hero
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_A v_spd
        ret
hero:   ld (v_hl),hl
        ld hl,(lv_sigs)
        ld c,0
.h:     push de
        push hl
        ld b,8
.b:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc de
        inc hl
        djnz .b
        pop hl
        pop de
        ld d,c                  ; hero C: 28 entries of 2 bytes
        ld e,56
        mul d,e
        ld hl,(lv_heroes)
        add hl,de
        ld de,(v_hl)
        ld b,28
.e:     ld a,(de)
        and 0x80                ; turned as before
        or (hl)
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        ld (de),a
        inc hl
        dec de
        ld a,b
        cp 9
        ld a,24                 ; 192 bytes further
        jr nc,.s
        ld a,8                  ; 64 bytes
.s:     add de,a
        djnz .e
        ret
.no:    pop hl
        add hl,8
        pop de
        inc c
        bit 3,c
        jr z,.h
        ret

; ---------------------------------------------------------------- a block of the tape: A = the last character of its name
h_load: push af
        HLIB_SPEED_IN_ABC v_spd
        pop af
        sub '1'
        cp 7
        jr c,.i
        sub 'A' - '1' - 7
.i:     ld b,a
        inc b
        ld hl,blocks
.f:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        dec b
        jr z,.found
        ld c,a
        add a,a
        add a,c
        add hl,a
        jr .f
.found: ld b,a
.piece: ld a,(hl)
        nextreg 0x50,a
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        push bc
        call dzx0
        pop bc
        pop hl
        inc hl
        djnz .piece
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_A v_spd
        di
        ret

v_owes: db OWE_SMALL,OWE_SMALLC,OWE_TALL,OWE_TALLC
v_plain: db 1
slots:  ds 3 * NSLOT,0          ; the palette entries of a level's kinds (the build writes them)
lv_sigs: dw 0                   ; places in the page of lists (the build writes them)
lv_heroes: dw 0
blocks: ds 460,0                ; per block: where to, pieces, each piece's page and place (the build writes them)
code_end:
        ASSERT code_end <= HW_SCREEN

; ---- the pieces in the game's memory. They lie in dead loader code of the game's block (the build puts them at store_of_pieces); the
; game's start changes that place with its interrupt table, and so brings them to where they run ----
        ORG 0xD800              ; not-address: assembled here, run at SITE_LOCAL_PIECES
        DISP SITE_LOCAL_PIECES
x_base:
e_16:   ld a,16
        jr e_in
e_24:   ld a,24
        jr e_in
e_32:   ld a,32
e_in:   nextreg 0x51,PG_HOOK
        jp h_fig
x_orig: nextreg 0x51,0xFF
        jr c,.s
        ld de,SITE_LOCAL_FRONT_MID
        jp z,SITE_LOCAL_PLOT_MIDREST
        ld de,SITE_LOCAL_FRONT_TALL
        jp SITE_LOCAL_PLOT_TALLREST
.s:     ld de,SITE_LOCAL_FRONT_SMALL
        jp SITE_LOCAL_PLOT_SMALLREST
e_copy: nextreg 0x51,PG_HOOK
        jp h_copy
x_ret:  nextreg 0x51,0xFF
        ret
e_map:  nextreg 0x51,PG_HOOK
        jp h_map
x_map:  nextreg 0x51,0xFF
        ld a,(SITE_LOCAL_VAR_FINE_Y)
        jp SITE_LOCAL_MAP_REST
e_char: push bc
        push de
        push hl
        bit 4,b
        jp nz,SITE_LOCAL_CHAR_REST              ; the panel
        push af
        HLIB_IFF_DI
        push af
        nextreg 0x51,PG_HOOK
        jp h_char
x_char: nextreg 0x51,0xFF
        pop af
        HLIB_IFF_EI
        pop af
        pop hl                  ; the registers as they came
        pop de
        pop bc
        push bc
        push de
        push hl
        jp SITE_LOCAL_CHAR_REST
e_turn: ld a,h
        or l
        jp z,SITE_LOCAL_TURN_NONE
        push hl
        nextreg 0x51,PG_HOOK
        jp h_turn
x_turn: nextreg 0x51,0xFF
        pop hl
        jp SITE_LOCAL_TURN_REST
e_level:
        HLIB_IFF_DI
        push af
        nextreg 0x51,PG_HOOK
        jp h_level
x_level: nextreg 0x51,0xFF
        pop af
        HLIB_IFF_EI
        ld a,(SITE_LOCAL_VAR_LEVEL)
        jp SITE_LOCAL_LEVEL_REST
e_load: ld a,(SITE_LOCAL_LOAD_NAME)
        nextreg 0x51,PG_HOOK
        call h_load
        nextreg 0x51,0xFF
        ret
x_end:
        ASSERT x_end <= SITE_LOCAL_PIECES + 0x100       ; the bytes the game's start moves
        ENT
; the same in the front end's own loader
f_load: ld a,(SITE_LOCAL_FRONT_LOAD_NAME)
        nextreg 0x51,PG_HOOK
        call h_load
        nextreg 0x51,0xFF
        ret
f_end:

; ---- start-up, called once by the loader stub ------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,9                  ; not the pictures' first page behind them
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on: it stays so
        nextreg 0x40,0
        nextreg 0x55,PG_HOOK
        ld hl,SETUP_WINDOW + pal - ORGP
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
; how fast is memory at 28 MHz? 290,000 T from picture line 0 on: 160 lines, or 190 when it waits
        ld bc,HW_PORT_NEXT_REG_SELECT
.sync:  ld a,0x1E
        call .read
        rrca
        jr c,.sync
        ld a,0x1F
        call .read
        or a
        jr nz,.sync
        ld de,11153
.work:  dec de
        ld a,d
        or e
        jr nz,.work             ; 26 T
        ld a,0x1F
        call .read
        cp 175
        ld a,1
        jr c,.quick
        dec a
.quick: ld (SETUP_WINDOW + v_mem - ORGP),a
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,CLEAR      ; the transparent colour
        nextreg 0x16,SHIFT      ; the picture stands SHIFT columns further left on the screen
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,16
        nextreg 0x18,239
        nextreg 0x18,0
        nextreg 0x18,127
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game has drawn figures
        ret
.read:  out (c),a
        inc b
        in a,(c)
        dec b
        ret
setup_end:

        SAVEBIN "gau3_code.bin",ORGP,code_end-ORGP
        SAVEBIN "gau3_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin
        SAVEBIN "gau3_pieces.bin",0xD800,x_end-x_base  ; not-address: where they are assembled
        SAVEBIN "gau3_front.bin",f_load,f_end-f_load

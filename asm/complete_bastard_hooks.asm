; How to be a Complete Bastard (Virgin 1987, 128K file): people in colours of their own on Layer 2, in the game's own drawing order.
; Engine nexclash/complete_bastard.py, facts games/complete_bastard.md, places docs/sites/complete_bastard.json (SITE_* names).
;
; The game makes both halves of its view (24 x 56 cells of a line, 56 lines each) anew in a buffer every pass: far doorway, people
; and things from far to near, near doorway; then it copies the buffer to the screen. The hooks leave the people out of the buffer
; and put them on a hidden Layer 2 picture, in the same order; what the game draws later in front of them is taken out of them.
; Behind the copy the hidden picture is shown.
;   h_fig, h_mir   the plotter, plain and turned round: a person is a ready coloured picture (turned round: copied backwards);
;                  a thing is drawn by the game's own plotter at 28 MHz, then its solid dots are taken off the people under it
;   h_door         the near doorway: the same with the game's doorway
;   h_settle       both halves are made: the rest of the original's time is waited out
;   h_copy         the copy; the pictures change places; the one now hidden is cleared where its people stood
;   h_wipe, h_wipe2, h_let, h_col   a half is cleared, or its ink is its paper: its people go with it
;   h_reset        the game starts BASIC anew: Layer 2 off, the ROM back
;
; Memory: this page is always in slot 1 (RAM); it holds the ROM's bytes where the game reads the font. Slot 0 (pictures, Layer 2)
; and slots 6 and 7 (Layer 2) are changed only with interrupts off, but for the clearing, which needs neither ROM nor buffer.
; Speed: the work runs at 28 MHz; the original's time is waited out at the caller's speed in loops of 26 T. What other
; hooks cost is booked in v_debt, and the next plots wait less. R is not kept: the game reads it once, before the start state.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_L2   EQU 32                  ; not-address: 32-35 picture A, 36-39 picture B (lines 0-127), 40-41 never shown
PG_ART  EQU 42                  ; not-address: the people, 9 pictures a page
WIN     EQU 0xC000              ; not-address: the MMU slot 6 window
CLEAR   EQU 0xE3                ; not-address: the transparent colour
COLS    EQU 26                  ; a picture with its margin: columns, lines
ROWS    EQU 34
HALF    EQU 56                  ; lines of a half
WIDE    EQU 26                  ; bytes of a buffer row
MAXBOX  EQU 24                  ; people of a picture that are remembered
NTYPE   EQU 17                  ; types 0-16 are people
MAXDEBT EQU 0x800               ; rounds of 26 T that later hooks make good for at most
RESERVE EQU 100                 ; rounds the hooks stay ahead of the original while a view is made: the last ones may need more than their share
SLOW_SETTLE EQU 13
; the original's time from the hooked place to its return, in rounds
OWE_ADRIAN EQU 219
OWE_GUEST  EQU 231
OWE_DOOR   EQU 405
; the hooks' own time in rounds, with the 28 MHz memory of the slower boards
FAST_FIG   EQU 17               ; a person: this and 87/32 a line
FAST_PLOT  EQU 6               ; a thing: this and 5/32 of the original's
FAST_CUT   EQU 8               ; people drawn before it: this, 1 for each, and the cut: 23/32 a byte, 35/32 a byte with dots, 29/32 a line
FAST_DOOR  EQU 70               ; the doorway without a cut
FAST_COPY  EQU 14               ; the change of the pictures ...
FAST_BOX   EQU 4                ; ... and for each person cleared this and 57/32 a line
SLOW_PLOT  EQU 12               ; the parts of a plot hook that run at the caller's speed
SLOW_HIDE  EQU 12               ; the hooks that only hide or show a half
SLOW_COL   EQU 19               ; ... and what a colour takes besides

        ORG ORGP
        ALIGN 256
pal:    ds 256,CLEAR            ; Layer 2 colours by entry (the build writes them)
dirs:   ds NTYPE * 64,0xFF      ; per type, pose and head: page (255: none), number in the page (the build writes them)
groups: ds 48,0                 ; the pose pictures of Adrian, the men, the women (the build writes them)
at:                             ; a picture's place in its page
.n = 0
        DUP 9
        dw .n * COLS * ROWS
.n = .n + 1
        EDUP
        ALIGN 16
papers: ds 16,0                 ; the 16 papers as Layer 2 colours (the build writes them)
follow: ds NTYPE * 4 + 1,0      ; the entries that show the room's paper, 0 ends (the build writes them)
door:   ds 45 * 10,0xFF         ; the doorway: a mask and a turned ink byte for each of 5 bytes a row (the build writes them)
; variables
v_spd:  db 0                    ; the caller's speed
v_debt: dw 0
v_mem:  db 1                    ; 1: memory does not wait at 28 MHz (the start-up measures it)
v_shown: db 0                   ; the picture on show: 0 A, 1 B
v_page: db PG_L2 + 4            ; the first page of the hidden one
v_ink:  db 0,0                  ; upper and lower half: ink = paper
v_wipe: db 0,0                  ; upper and lower half: cleared, until the next copy
v_pap:  db 0,0                  ; the papers of the halves (the build writes them)
v_mixed: db 0                   ; 1: they differ: people stay in the buffer too, and their paper dots are open
v_fcol: db 0                    ; the colour the entries of `follow` have (the build writes it)
v_mir:  db 0
v_hl:   dw 0
v_bc:   dw 0
v_ret:  dw 0
v_x:    db 0
v_x2:   db 0
v_y:    db 0
v_y2:   db 0
v_row:  db 0
v_h:    db 0
v_w:    db 0
v_owe:  dw 0
v_solid: db 0                   ; bytes of the last cut that had dots
v_fast: dw 0
boxes:  dw boxb
boxa:   ds 1 + 3 * MAXBOX,0     ; how many, then x, y, lines of each person on picture A
boxb:   ds 1 + 3 * MAXBOX,0
regs:   ds 20,0                 ; the start-up tail's register block

        INCLUDE "lib/hlib_speed.asm"

; ---------------------------------------------------------------- which halves show their people: Layer 2's window. A, F lost
show:   nextreg 0x1C,1
        nextreg 0x18,32
        nextreg 0x18,223
        push hl
        ld hl,(v_ink)
        ld a,(v_wipe)
        or l
        ld a,8
        jr z,.t
        ld a,64                 ; the lines between the halves are always empty
.t:     nextreg 0x18,a
        ld a,(v_wipe + 1)
        or h
        ld a,127
        jr z,.b
        ld a,71
.b:     nextreg 0x18,a
        ld hl,(v_debt)
        ld a,l
        sub SLOW_HIDE
        ld l,a
        jr nc,.k
        dec h
.k:     ld (v_debt),hl
        pop hl
        ret

; ---------------------------------------------------------------- a half is cleared line by line
h_wipe: push af
        ld a,1
.neg_wipe: ld (v_wipe + 1),a
        call show
        pop af
        ld hl,HW_SCREEN + 0x824 ; not-address: line 72, column 4
        jp SITE_LOCAL_WIPE_LOOP
h_wipe2: push af
        ld a,1
        ld (v_wipe),a
        call show
        pop af
        jp SITE_LOCAL_WIPE_LOOP

; ---------------------------------------------------------------- the big letters: every cell of the upper half gets ink = paper
h_let:  ld b,a
        ld a,1
.neg_let: ld (v_ink),a
        call show
        ld a,(HW_ATTR + 37)     ; not-address: row 1, column 5
        jp SITE_LOCAL_LETTERS_REST

; ---------------------------------------------------------------- the colour of a half, A, at HL
h_col:  push af
        push bc
        push de
        push hl
        ld c,a
        rrca
        rrca
        rrca
        xor c
        and 7
        ld b,0
        jr nz,.s
.neg_ink: ld b,1
.s:     ld a,h
        and 1
        ld e,a
        ld d,0
        ld hl,v_ink
        add hl,de
        ld (hl),b
        dec b
        jr z,.done
        ld a,c
        rrca
        rrca
        rrca
        and 15
        ld hl,v_pap
        add hl,de
        ld (hl),a
        ld hl,(v_pap)
        xor a
        ld (v_mixed),a
        ld a,l
        cp h
        jr nz,.mix
        ld hl,papers
        add a,l
        ld l,a
        ld a,(hl)
        jr .set
.mix:   ld a,1
.neg_mix: ld (v_mixed),a
        ld a,CLEAR
.set:   ld hl,v_fcol
        cp (hl)
        jr z,.done
        ld (hl),a
        HLIB_SPEED_IN v_spd
        ld hl,follow
        ld b,a
.f:     ld a,(hl)
        or a
        jr z,.end
        nextreg 0x40,a
        ld a,b
        nextreg 0x41,a
        inc hl
        jr .f
.end:   HLIB_SPEED_OUT_A v_spd
.done:  call show
        ld hl,(v_debt)
        ld de,0x10000 - SLOW_COL
        add hl,de
        ld (v_debt),hl
        pop hl
        pop de
        pop bc
        pop af
        ld b,7                  ; the game's own loop: its second instruction stood under the hook
.l:     push bc
        ld (hl),a
        ld e,l
        ld d,h
        inc de
        ld bc,23
        ldir
        ld de,9
        add hl,de
        pop bc
        djnz .l
        ret

; ---------------------------------------------------------------- BASIC starts anew
h_reset: di
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        ld hl,.code
        ld de,SITE_LOCAL_FREE_RAM
        push de
        ld bc,.codeend - .code
        ldir
        ret
.code:  nextreg 0x51,0xFF
        jp 0
.codeend:

; ---------------------------------------------------------------- the copy
h_copy: call SITE_LOCAL_COPY_DRAW
        ld hl,0
        ld (v_wipe),hl
        ld a,(v_shown)
.neg_flip: xor 1
        ld (v_shown),a
        jr nz,.b
        nextreg 0x12,PG_L2 / 2
        ld a,PG_L2 + 4
        ld hl,boxb
        jr .set
.b:     nextreg 0x12,PG_L2 / 2 + 2
        ld a,PG_L2
        ld hl,boxa
.set:   ld (v_page),a
        ld (boxes),hl
        call show
        exx                     ; what the game does behind its copy
        ld hl,(SITE_LOCAL_VAR_KEEP_HL)
        exx
        ld iy,(SITE_LOCAL_VAR_KEEP_IY)
        HLIB_SPEED_IN_ABC v_spd
        ei
        ld hl,(boxes)
        ld a,(hl)
        ld (hl),0
        inc hl
        or a
        ld de,FAST_COPY
.neg_clear: jr z,.none
        ld ixl,a
.box:   push de
        ld e,(hl)               ; x
        inc hl
        ld d,(hl)               ; y
        inc hl
        ld b,(hl)               ; lines
        inc hl
        push hl
        push bc
        call window
        ld a,d
        and 63
        or high WIN
        ld h,a
        ld l,e
        xor a
.line:  DUP COLS
        ld (hl),a
        inc l
        EDUP
        ld l,e
        inc h
        djnz .line
        pop af                  ; lines
        ld d,a
        ld e,57
        mul d,e
        ld b,5
        bsrl de,b
        pop hl
        ex (sp),hl
        add hl,de
        ld de,FAST_BOX
        add hl,de
        ex de,hl
        pop hl
        dec ixl
        jr nz,.box
        nextreg 0x56,0
        nextreg 0x57,1
.none:  ex de,hl
        ld de,0
        call charge
        HLIB_SPEED_OUT_A v_spd
        ret
; slots 6 and 7 = the hidden picture's lines of the half line D is in. A lost
window: ld a,(v_page)
        bit 6,d
        jr z,.u
        add a,2
.u:     nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ret

; ---- DE rounds of the original against HL rounds of the hook at 28 MHz on a board whose memory waits. A, F, B, DE, HL lost
charge: ld a,(v_mem)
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
        jr z,.k
        ld a,h
        cp high (0x10000 - MAXDEBT)
        jr nc,.k
        ld hl,0x10000 - MAXDEBT
.k:     ld (v_debt),hl
        ret

; ---------------------------------------------------------------- the end of a plot hook: the rest of the original's time
finish: ld hl,(v_fast)
        ld de,(v_owe)
        call charge
        ld a,(v_spd)
.neg_speed: nextreg 0x07,a
        ld hl,(v_debt)
        ld de,0x10000 - SLOW_PLOT
        add hl,de
        ld (v_debt),hl
        ld de,0x10000 - RESERVE
        add hl,de
        bit 7,h
        jr nz,.out
        ld a,h
        or l
        jr z,.out
.neg_wait:
.w:     dec hl
        ld a,h
        or l
        jr nz,.w                ; 26 T a round
        ld hl,RESERVE
        ld (v_debt),hl
.out:   ld ixl,0
        ld hl,(v_ret)
        ei
        jp (hl)

; ---------------------------------------------------------------- both halves are made: what is left of the original's time
h_settle: ld hl,(v_debt)
        ld de,0x10000 - SLOW_SETTLE
        add hl,de
        ld (v_debt),hl
        bit 7,h
        jr nz,.out
        ld a,h
        or l
        jr z,.out
.neg_settle:
.w:     dec hl
        ld a,h
        or l
        jr nz,.w                ; 26 T a round
        ld (v_debt),hl
.out:   ld (SITE_LOCAL_VAR_KEEP_IY),iy
        jp SITE_LOCAL_WAIT_REST

; ---------------------------------------------------------------- a buffer place BC -> A = row, L = column; carry: outside
rowcol: ld hl,0x10000 - SITE_LOCAL_BUFFER
        add hl,bc
        ccf
        ret c
        ld a,h
        cp high (2 * HALF * WIDE) + 1
        ccf
        ret c
        xor a
.n = 64
        DUP 7
        ld de,0x10000 - WIDE * .n
        add hl,de
        jr c,$ + 6
        sbc hl,de
        jr $ + 4
        add a,.n
.n = .n / 2
        EDUP
        cp 2 * HALF
        ccf
        ret

; ---------------------------------------------------------------- the plotters
h_mir:  ld a,1
        jr h_fig.in
h_fig:  xor a
.in:    di
        ld (v_mir),a
        ld (v_hl),hl
        ld (v_bc),bc
        pop hl
        ld (v_ret),hl
        HLIB_SPEED_IN_ABC v_spd
        ld a,ixl
        ld (v_h),a
        ld a,(SITE_LOCAL_VAR_KIND)
        cp NTYPE
        jp nc,thing
        ld c,a                  ; C = who
        ld hl,(v_hl)
        ld a,(hl)
        dec a
        jp z,thing              ; two bytes wide: no person
        inc hl
        ld de,groups
        ld a,c
        or a
        jr nz,.guest
        ld a,ixl
        cp 32
        jp nz,thing
        ld ixl,0                ; IXL: the head
        jr .look
.guest: ld de,groups + 16
        cp 9
        jr c,.man
        ld de,groups + 32
.man:   ld a,(SITE_LOCAL_VAR_HEAD)
        rrca
        rrca
        rrca
        and 6
        ld ixl,a
.look:  ld b,8
.f:     ld a,(de)
        inc de
        cp l
        jr nz,.n
        ld a,(de)
        cp h
        jr z,.hit
.n:     inc de
        djnz .f
        jp thing
.hit:   ld a,8
        sub b
        add a,a
        add a,a
        add a,a
        add a,ixl
        ld ixl,a
        ld d,c
        ld e,64
        mul d,e
        add de,a
        ld hl,dirs
        add hl,de
        ld a,(hl)
        cp 0xFF
        jp z,thing
        add a,PG_ART
        nextreg 0x50,a
        inc hl
        ld a,(hl)
        add a,a
        ld hl,at
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de                 ; the picture
        ld a,c
        or a
        ld hl,OWE_ADRIAN
        jr z,.owe
        ld hl,OWE_GUEST
.owe:   ld (v_owe),hl
; where: the half, its line, the margin lines that belong to nobody's half
        ld bc,(v_bc)
        call rowcol
        jp c,.back
        ld c,0
        cp HALF
        jr c,.up
        sub HALF
        ld c,64
.up:    cp HALF - 32 + 1
        jp nc,.back             ; over the end of a half: the game's own plotter
        ld d,a
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,15
        ld e,a                  ; E = its first column
        ld a,d
        ld b,ROWS
        cp HALF - 32
        jr nz,.nb
.neg_low: dec b
.nb:    or a
        jr nz,.nt
        dec b
        pop hl
        add hl,COLS
        push hl
        inc a
.nt:    add a,7
        or c
        ld d,a                  ; D = its first line
; remembered for the clearing
        ld hl,(boxes)
        ld a,(hl)
        cp MAXBOX
        jp nc,.back
        inc (hl)
        ld c,a
        add a,a
        add a,c
        inc a
        add hl,a
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        call window
        ld a,d
        and 63
        or high WIN
        ld d,a
        ld a,b
        ld ixl,a
        pop hl
        ld a,(v_mir)
        or a
.neg_turn: jr nz,.turned
        xor a                   ; the transparent entry
.line:  DUP COLS
        ldix
        EDUP
        add de,256 - COLS
        dec ixl
        jr nz,.line
        jr .drawn
.turned: add hl,COLS - 1
        xor a
.line2: DUP COLS
        lddx
        EDUP
        add hl,2 * COLS
        add de,256 - COLS
        dec ixl
        jr nz,.line2
.drawn: nextreg 0x50,0xFF
        nextreg 0x56,0
        nextreg 0x57,1
; its time
        ld hl,(boxes)
        ld a,(hl)
        ld e,a
        add a,a
        add a,e
        add hl,a
        ld d,(hl)               ; its lines
        ld e,87
        mul d,e
        ld b,5
        bsrl de,b
        ld hl,FAST_FIG
        add hl,de
        ld (v_fast),hl
        ld a,(v_mixed)
        or a
        jr nz,.both
; what the plotter leaves in its own code
        ld hl,-2
        add hl,sp
        ld a,(v_mir)
        or a
        jr nz,.m
.neg_sp: ld (SITE_LOCAL_PLOT_PLAIN_STACK + 1),hl         ; not-address: the operand of LD SP
        jp finish
.m:     ld (SITE_LOCAL_PLOT_MIRROR_STACK + 1),hl         ; not-address: as above
        jp finish
.both:  call original
        di
        ld hl,(v_fast)
        ld de,34
        add hl,de
        ld (v_fast),hl
        jp finish
.back:  pop hl
        nextreg 0x50,0xFF
        jp thing

; the game's own plotter, called as the game does
original:
        ld a,(v_h)
        ld ixl,a
        ld hl,(v_hl)
        ld bc,(v_bc)
        ld a,(v_mir)
        or a
        ld a,(hl)
        jr nz,.m
        inc hl
        cp 1
        jp SITE_LOCAL_PLOT_PLAIN_REST
.m:     inc hl
        cp 1
        jp SITE_LOCAL_PLOT_MIRROR_REST

; ---- a thing: drawn by the game, then its solid dots come off the people drawn before it
thing:  ld a,(v_h)
        ld d,a
        ld hl,(v_hl)
        ld a,(hl)
        dec a
        ld a,3
        ld e,107                ; the original: 174 T a line
        ld hl,5
        jr nz,.w
        dec a
        ld e,79                 ; 129 T a line
        ld l,3
.w:     ld (v_w),a
        mul d,e
        ld b,4
        bsrl de,b
        add hl,de
        ld (v_owe),hl
        ld d,h                  ; at 28 MHz: 5/32 of it
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        ld b,5
        bsrl de,b
        ld hl,FAST_PLOT
        add hl,de
        ld (v_fast),hl
        call original
        di
        ld a,(SITE_LOCAL_VAR_KIND)
        cp NTYPE
        jp c,finish
        ld hl,(boxes)
        ld a,(hl)
        or a
        jp z,finish
        ld bc,(v_bc)
        call rowcol
        jp c,finish
        ld (v_row),a
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,16
        ld c,a                  ; its first column
        ld a,(v_w)
        add a,a
        add a,a
        add a,a
        dec a
        add a,c
        ld b,a                  ; its last one
        ld a,(v_mir)
        or a
        ld a,c
        jr z,.x
        ld a,b
.x:     ld (v_x2),a             ; where its first byte begins
        call near
        jp nc,finish
        ld hl,(v_hl)
        inc hl
        ld a,(v_mir)
        or a
        push af
.neg_cut: call z,cut
        pop af
        call nz,cut2
        call book
        jp finish

; is anybody drawn yet in columns C-B and in the v_h lines from row v_row? carry: yes
near:   push bc
        call book0
        pop bc
        ld a,(v_row)
        call line
        ld (v_y),a
        ld a,(v_h)
        ld d,a
        ld a,(v_row)
        add a,d
        dec a
        call line
        ld (v_y2),a
        ld hl,(boxes)
        ld e,(hl)
        inc hl
.b:     ld a,(hl)               ; his first column
        cp b
        jr z,.x1
        jr nc,.no3
.x1:    add a,COLS - 1
        cp c
        jr c,.no3
        inc hl
        ld a,(v_y2)
        cp (hl)
        jr c,.no2
        ld a,(hl)
        inc hl
        add a,(hl)
        dec a
        ld d,a                  ; his last line
        ld a,(v_y)
        cp d
        jr c,.yes
        jr z,.yes
        jr .no1
.no3:   inc hl
.no2:   inc hl
.no1:   inc hl
        dec e
        jr nz,.b
        or a
        ret
.yes:   scf
        ret
; the test's time, and the cut's
book:   ld a,(v_w)
        ld e,a
        ld a,(v_h)
        ld d,a
        mul d,e
        ld d,23
        mul d,e
        ex de,hl
        ld a,(v_solid)
        ld d,a
        ld e,35
        mul d,e
        add hl,de
        ld a,(v_h)
        ld d,a
        ld e,29
        mul d,e
        add hl,de
        ex de,hl
        ld b,5
        bsrl de,b
        jr bookde
book0:  ld hl,(boxes)
        ld a,(hl)
        add a,FAST_CUT
        ld e,a
        ld d,0
bookde: ld hl,(v_fast)
        add hl,de
        ld (v_fast),hl
        ret
; a buffer row -> its line on the screen
line:   cp HALF
        jr c,.u
        add a,8
.u:     add a,8
        ret

; HL = mask and ink bytes, v_w a row: the solid dots of v_h rows from v_row on come off the hidden picture
        MACRO CUTTER step
        push ix
        push iy
        ld iyl,0
        ld a,(v_h)
        ld ixh,a
        ld b,high SITE_LOCAL_TABLE_REVERSE
.row:   ld a,(v_row)
        cp 2 * HALF
        jp nc,.done
        inc a
        ld (v_row),a
        dec a
        call line
        ld d,a
        rlca
        rlca
        rlca
        and 7
        ld e,a
        ld a,(v_page)
        add a,e
        nextreg 0x50,a
        ld a,d
        and 31
        ld d,a
        ld a,(v_x2)
        ld e,a
        ld a,(v_w)
        ld ixl,a
.byte:  inc hl
        ld c,(hl)
        dec hl
        ld a,(bc)
        cpl
        and (hl)                ; 1: the thing lets the picture through
        inc hl
        inc hl
        cp 0xFF
        jr z,.skip
        ex de,hl
        ld c,0
        inc iyl
        DUP 8
        add a,a
        jr c,$ + 3
        ld (hl),c
        step l
        EDUP
        ex de,hl
        dec ixl
        jr nz,.byte
        dec ixh
        jp nz,.row
        jr .done
.skip:  DUP 8
        step e
        EDUP
        dec ixl
        jr nz,.byte
        dec ixh
        jp nz,.row
.done:  nextreg 0x50,0xFF
        ld a,iyl
        ld (v_solid),a
        pop iy
        pop ix
        ret
        ENDM
cut:    CUTTER inc
cut2:   CUTTER dec

; ---------------------------------------------------------------- the near doorway
h_door: di
        ld (v_bc),bc
        pop hl
        ld (v_ret),hl
        HLIB_SPEED_IN_ABC v_spd
        ld bc,(v_bc)
        call SITE_LOCAL_DOOR_DRAW
        di
        ld hl,OWE_DOOR
        ld (v_owe),hl
        ld hl,FAST_DOOR
        ld (v_fast),hl
        ld hl,(boxes)
        ld a,(hl)
        or a
        jp z,finish
        ld bc,(v_bc)
        call rowcol
        jp c,finish
        ld (v_row),a
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,16
        ld (v_x2),a
        ld c,a
        add a,39
        ld b,a
        jr nc,.in
        ld b,255
.in:    ld a,45
        ld (v_h),a
        ld a,5
        ld (v_w),a
        call near
        jp nc,finish
        ld hl,door
.neg_door: call cut
        call book
        jp finish
code_end:
        ASSERT code_end <= 0x386E       ; not-address: the ROM's bytes from here on (key pad routine, font)

; ---- start-up, called once by the loader stub ------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,10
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
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,32
        nextreg 0x18,223
        nextreg 0x18,8
        nextreg 0x18,127
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game has drawn people
        ret
.read:  out (c),a
        inc b
        in a,(c)
        dec b
        ret
setup_end:

        SAVEBIN "cbastard_code.bin",ORGP,code_end-ORGP
        SAVEBIN "cbastard_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

; mousetest.asm - hardware test: the Next's PS/2 mouse as nexclash/mouse.py reads it (docs/MOUSE.md).
; GPL-3.0-or-later, part of nexclash. Build: python tools/hwtests/build.py mousetest
;
; The screen asks for one thing at a time: hands off, right, left, up, down, the three buttons, the wheel. Each ends PASS, FAIL (the ports say
; something else) or SKIP (SPACE: no such button, no mouse). Then a pointer follows the mouse: how it feels. Photograph the last screen.
; Results at RESULTS ($7E00): "NXMS", version, step count, a byte a step (0 not run, 1 pass, 2 fail, 3 skip), then the fastest X and Y step in a
; frame, X and Y and the button port at rest, and the step now asked for ($FF = done).

        DEVICE ZXSPECTRUMNEXT
        OPT --zxnext

RESULTS equ $7E00
STATUS  equ RESULTS+6
NSTEPS  equ 9
FAST    equ STATUS+NSTEPS       ; fastest X, Y
REST    equ FAST+2              ; X, Y, buttons
NOW     equ REST+3
FAR     equ 48                  ; counts that decide a direction

        org $8000
start:  di
        ld sp,$7DE0
        ld hl,$3D00 : ld de,font : ld bc,768 : ldir
        ld hl,$4000 : ld de,$4001 : ld bc,$17FF : ld (hl),l : ldir
        ld hl,$5800 : ld de,$5801 : ld bc,$02FF : ld (hl),$07 : ldir
        ld a,1 : out ($FE),a
        ld hl,$9000 : ld de,$9001 : ld bc,256 : ld (hl),$91 : ldir      ; IM 2: $9191 = EI : RET
        ld hl,$C9FB : ld ($9191),hl
        ld a,$90 : ld i,a : im 2
        ld hl,head : ld de,RESULTS : ld bc,6 : ldir
        ld h,d : ld l,e : inc de : ld bc,NSTEPS+6 : ld (hl),0 : ldir
        ld de,$0000 : ld hl,t_title : call print
        ld de,$0200 : ld hl,t_ports : call print
        ld de,$0300 : ld hl,t_regs : call print
        ld a,$0A : ld de,$0305 : call reg
        ld a,$83 : ld de,$030B : call reg
        ld a,$06 : ld de,$0311 : call reg
        ld a,$01 : ld de,$0319 : call reg
        ld a,$0E : ld de,$031C : call reg
        ei
        halt
        call sample : call sample               ; twice: no step from the first values
        ld a,(mx) : ld (REST),a
        ld a,(my) : ld (REST+1),a
        ld a,(mb) : ld (REST+2),a
        xor a : ld (FAST),a : ld (FAST+1),a
        ld hl,steps
        ld b,0
step:   ld a,b : ld (NOW),a
        push hl
        ld a,b : add a,5 : ld d,a : ld e,1
        inc hl : inc hl : call print            ; its line in the list
        push hl                                 ; the next step
        ld hl,0 : ld (sx),hl : ld (sy),hl
        ld a,100 : ld (left),a                  ; two seconds for "hands off"
.wait:  push bc
        call sample
        pop bc
        pop de : pop hl : push hl : push de
        ld a,(hl) : inc hl : ld c,(hl)          ; kind, argument
        call judge
        or a : jr nz,.got
        ld a,$7F : in a,($FE) : rra : jr c,.wait
        ld a,3
.got:   ld hl,STATUS : ld e,b : ld d,0 : add hl,de : ld (hl),a
        ld hl,t_pass : dec a : jr z,.say
        ld hl,t_fail : dec a : jr z,.say
        ld hl,t_skip
.say:   ld a,b : add a,5 : ld d,a : ld e,26 : call print
.up:    push bc : call sample : pop bc          ; let go of everything before the next one
        ld a,$7F : in a,($FE) : cpl : and 1 : jr nz,.up
        ld a,(mb) : cpl : and 7 : jr nz,.up
        pop hl : pop de
        inc b : ld a,b : cp NSTEPS : jr nz,step
        ld a,$FF : ld (NOW),a
        ld de,$1000 : ld hl,t_done : call print
        ld de,$1200 : ld hl,t_fast : call print
        ld a,(FAST) : ld de,$1210 : call hex
        ld a,(FAST+1) : ld de,$1215 : call hex
        ld hl,$8060 : ld (px),hl : call cross
free:   call sample
        call cross                              ; XOR: off, then on where it is now
        ld a,(dx) : ld hl,px : ld c,248 : call moveby
        ld a,(dy) : neg : ld hl,py : ld c,184 : call moveby
        call cross
        jr free

; A = signed step, (HL) = position, 0..C
moveby: ld b,a : add a,(hl)
        bit 7,b : jr nz,.neg
        jr c,.max
        cp c : jr c,.put
.max:   ld a,c : jr .put
.neg:   jr c,.put
        xor a
.put:   ld (hl),a : ret

; A = kind, C = argument -> A: 0 wait, 1 pass, 2 fail
judge:  or a : jr z,j_rest
        dec a : ld hl,(sx) : jr z,j_dir
        dec a : ld hl,(sy) : jr z,j_dir
        dec a : jr z,j_btn
        ld a,(REST+2) : ld hl,mb : xor (hl) : and $F0 : ret z   ; the wheel
        ld a,1 : ret
j_rest: ld hl,REST : ld a,(mx) : cp (hl) : jr nz,no
        inc hl : ld a,(my) : cp (hl) : jr nz,no
        inc hl : ld a,(mb) : cp (hl) : jr nz,no
        and $0F : cp $0F : jr nz,no             ; bit 3 is 1, three buttons up
        ld hl,left : dec (hl) : ld a,0 : ret nz
yes:    ld a,1 : ret
no:     ld a,2 : ret
j_dir:  bit 7,h : jr nz,.neg
        ld de,-FAR : add hl,de : ld a,0 : ret nc
        ld a,c : or a : jr z,yes : jr no
.neg:   ld de,FAR : add hl,de : ld a,0 : ret c
        ld a,c : or a : jr nz,yes : jr no
j_btn:  ld a,(mb) : cpl : and 7 : ret z
        cp c : jr z,yes : jr no

; a frame, then the ports: mx my mb, the steps dx dy, their sums, the fastest, and the port line of the screen
sample: ei : halt
        ld bc,$FBDF : in a,(c) : ld hl,mx : ld de,dx : call .one
        ld bc,$FFDF : in a,(c) : ld hl,my : ld de,dy : call .one
        ld bc,$FADF : in a,(c) : ld (mb),a
        ld a,(dx) : ld hl,sx : ld de,FAST : call .sum
        ld a,(dy) : ld hl,sy : ld de,FAST+1 : call .sum
        ld a,(mx) : ld de,$0202 : call hex
        ld a,(my) : ld de,$0207 : call hex
        ld a,(mb) : ld de,$0212 : call hex
        ld a,(mb) : ld b,3 : ld hl,$021B
.b:     rrca : push af : push hl : push bc
        ld c,'0' : jr c,.off : inc c
.off:   ld a,c : ex de,hl : call putc
        pop bc : pop hl : pop af
        dec l : dec l : djnz .b
        ret
.one:   ld b,(hl) : ld (hl),a : sub b : ld (de),a : ret
.sum:   push af
        push de : ld e,(hl) : inc hl : ld d,(hl)
        ld c,a : rla : sbc a,a : ld b,a : ld a,c
        ex de,hl : add hl,bc : ex de,hl
        ld (hl),d : dec hl : ld (hl),e
        pop de : pop af
        or a : jp p,.p : neg
.p:     ld b,a : ld a,(de) : cp b : ret nc
        ld a,b : ld (de),a : ret

reg:    ld bc,$243B : out (c),a : inc b : in a,(c)
; A in hex at row D, column E
hex:    push af : rrca : rrca : rrca : rrca : call .n : pop af
.n:     and 15 : add a,'0' : cp '9'+1 : jr c,putc
        add a,7
; A at row D, column E; E moves on
putc:   push hl : push bc : push de
        sub 32 : ld l,a : ld h,0 : add hl,hl : add hl,hl : add hl,hl : ld bc,font : add hl,bc
        ld a,d : and $18 : or $40 : ld b,a
        ld a,d : and 7 : rrca : rrca : rrca : or e : ld e,a : ld d,b
        ld b,8
.r:     ld a,(hl) : ld (de),a : inc hl : inc d : djnz .r
        pop de : inc e
        pop bc : pop hl : ret
print:  ld a,(hl) : inc hl : or a : ret z
        call putc : jr print

; the 8x8 pointer at px, py, XOR
cross:  ld ix,arrow : ld b,8
        ld a,(py) : ld d,a
.row:   push bc
        ld a,d : and $C0 : rrca : rrca : rrca : ld h,a
        ld a,d : and 7 : or h : or $40 : ld h,a
        ld a,d : and $38 : rlca : rlca : ld l,a
        ld a,(px) : rrca : rrca : rrca : and $1F : or l : ld l,a
        ld a,(px) : and 7 : ld b,a : ld a,(ix+0) : ld c,0
        jr z,.nos
.s:     srl a : rr c : djnz .s
.nos:   xor (hl) : ld (hl),a
        ld a,l : and 31 : cp 31 : jr z,.edge
        inc l : ld a,(hl) : xor c : ld (hl),a
.edge:  inc ix : inc d
        pop bc : djnz .row
        ret

head:   db "NXMS",1,NSTEPS
; kind (0 rest, 1 X, 2 Y, 3 button, 4 wheel), argument (0 = the count goes up; the button's bit), the text
steps:  db 0,0,"HANDS OFF THE MOUSE",0
        db 1,0,"MOVE IT RIGHT",0
        db 1,1,"MOVE IT LEFT",0
        db 2,0,"MOVE IT UP (AWAY)",0
        db 2,1,"MOVE IT DOWN",0
        db 3,2,"PRESS THE LEFT BUTTON",0
        db 3,1,"PRESS THE RIGHT BUTTON",0
        db 3,4,"PRESS THE MIDDLE",0
        db 4,0,"TURN THE WHEEL",0
t_title: db "NEXT MOUSE TEST 1    SPACE: SKIP",0
t_ports: db "X    Y    BUTTONS     M L R ",0
t_regs: db "NR0A:   83:   06:   CORE    .",0
t_pass: db "PASS",0
t_fail: db "FAIL",0
t_skip: db "SKIP",0
t_done: db "DONE: PLEASE PHOTOGRAPH THIS",0
t_fast: db "MOST A FRAME: X    Y",0
arrow:  db $80,$C0,$E0,$F0,$F8,$E0,$90,$10
mx:     db 0
my:     db 0
mb:     db 0
dx:     db 0
dy:     db 0
sx:     dw 0
sy:     dw 0
left:   db 0
px:     db 0
py:     db 0
font:   ds 768
        ASSERT $ <= $9000

        SAVENEX OPEN "mousetest.nex", start, $7DE0
        SAVENEX CORE 3,0,0
        SAVENEX CFG 1,0,0,0
        SAVENEX AUTO
        SAVENEX CLOSE

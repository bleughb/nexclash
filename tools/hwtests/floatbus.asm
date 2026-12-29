; floatbus.asm - hardware test: what does the floating bus give on a Next, and at which T-state?
; GPL-3.0-or-later, part of nexclash. Build: python tools/hwtests/build.py floatbus
;
; Runs by itself (about 3 minutes), writes FLOATBUS.TXT (the last screen) and FLOATB1.BIN .. FLOATB6.BIN beside the
; .nex, shows the same text. Read the files on a PC with tools/hwtests/floatbus_read.py. README.md "floatbus".
;
; Method. The interrupt (IM 2, taken out of a HALT, so on the HALT's 4 T grid) starts a capture: a delay of k T,
; then 3328 INs exactly 43 T apart: more than two frames. k = 0 .. 42 gives every T of two frames once. All code from one
; HALT to the next takes a multiple of 4 T, so all captures see the interrupt at the same place of the grid.
; Three more sets (one frame, 512 INs) each move that place by 1 T: the four starts are 4 neighbouring
; numbers and the largest belongs to an interrupt taken at once. k = 0 of the last set is read twice: the check.
; Sample i of delay k is the bus at T = 53 + k + 43 * i after the interrupt (19 the interrupt, 23 + k
; the delay code, the byte taken at 11 T of IN r,(C)), when it was taken at once.
; Code, stack, tables and the INs' ports are outside contended memory; 3.5 MHz.
;
; Timings: as the .nex was started (NextZXOS starts it in +3 timing: port $FF is no bus there), 48K, 128K, and +3 with
; the port its own bus is on ($0FFD); then the timing it was started in again.
;
; Picture while it captures: pixel bytes: line 0 = column, line 1 = $80 + column, others $C0 + column; colours:
; row 0 = $20 + column, others $60 + column. No byte is $FF, and each names its place.

; The ULA's waits (FLOATB5.BIN 48K, FLOATB6.BIN 128K): one access at a chosen T, then 15 INs 25 T apart. The bytes tell the T
; they were taken at, so how long the access waited (floatbus_read.py works it out). A wait would move the next capture
; on the HALT's grid, so each comes after a frame that puts it back: an IN aimed at the first picture byte reads one of
; the four bytes 00 20 01 21, by the grid's place, and the code after it runs 0-3 T longer. Then the access is at T =
; 80 + 24 n + d after the interrupt. The accesses, where and how many: table waits_t.

        DEVICE ZXSPECTRUMNEXT
        OPT --zxnext

FBNEG   equ 0                   ; 1 = the control build: NextReg 8 bit 2 set, so port $FF is no bus (never committed as 1)
IVT     equ $A000               ; 257 x $A1
IHAND   equ $A1A1               ; jp (ix)
ENT     equ $A200               ; the captures: 8 bytes each
DBUF    equ $A800               ; 44 delays of 32 bytes
LUT     equ $AE00               ; the lock's byte -> the low address of its delay
RB      equ $AF00               ; one record: the lock's byte, 15 INs
TXT     equ $B000               ; the text, 0 at its end
STK     equ $BFF0
WIN     equ $C000               ; slot 6: the captures' pages
PG      equ 40                  ; pages 40-61 set 0 (two captures a page), 62-70 sets 1-3 (16 a page)
WPG     equ 71                  ; pages 71-72: the waits' records
CTD     equ $5B80               ; contended, not in the picture
P       equ 43                  ; T between two INs
NCAP    equ 4*P+1
BASET   equ 53
SETLEN  equ $0D00               ; INs in a capture of set 0

nr      MACRO reg
        ld a,reg : call rdreg
        ENDM

        org $8000
start:  di
        ld sp,STK
        ld a,i : ld (launch_i),a
        nextreg $50,$FF : nextreg $51,$FF
        ld hl,$3D00 : ld de,font : ld bc,768 : ldir
        ld hl,regs                      ; NextRegs as the .nex was started
.r:     ld a,(hl) : inc a : jr z,.rd
        dec a : call rdreg : inc hl : ld (hl),a : inc hl : jr .r
.rd:    ld hl,IVT : ld de,IVT+1 : ld bc,256 : ld (hl),IHAND>>8 : ldir
        ld hl,$E9DD : ld (IHAND),hl     ; jp (ix)
        call mkdelay
        nextreg $07,3
        nextreg $22,0                   ; no line interrupt
        nr $08
        and $FB : or FBNEG*4 : nextreg $08,a ; port $FF read = the bus, not the Timex register
        call head
        ld hl,cfgs
.cfg:   ld a,(hl) : inc a : jr z,.end
        push hl : call config : pop hl
        ld de,10 : add hl,de : jr .cfg
.end:   call tim_back
        call save
        ld hl,t_ok : or a : jr z,.s
        ld hl,t_ns
.s:     push af : call puts : call show : pop af
        or a : ld a,4 : jr z,.b
        ld a,2
.b:     out ($FE),a
        jr $

; per capture set: timing (0 as started), port, file digit (0 none), extras flag, name (4) + pad
cfgs:   db 0 : dw $FFFF : db '1',0 : db "RUN ",0
        db 1 : dw $FFFF : db '2',1 : db "48K ",0
        db 1 : dw $28FF : db 0,0   : db "48K ",0
        db 2 : dw $FFFF : db '3',0 : db "128 ",0
        db 2 : dw $28FF : db 0,0   : db "128 ",0
        db 3 : dw $0FFD : db '4',0 : db "+3  ",0
        db $FF

; NextReg, value at the start
regs:   db $00,0,$01,0,$0E,0,$0F,0,$03,0,$05,0,$07,0,$08,0,$11,0,$68,0,$82,0,$83,0,$84,0,$85,0,$C0,0,$C4,0,$FF
launch_i: db $3F
tim:    db 0
fdig:   db 0
extras: db 0
port:   dw 0

; ---------------------------------------------------------------- one capture set
config: ld a,(hl) : ld (tim),a : inc hl
        ld e,(hl) : inc hl : ld d,(hl) : inc hl : ld (port),de
        ld a,(hl) : ld (fdig),a : inc hl
        ld a,(hl) : ld (extras),a : inc hl
        push hl
        ld a,(tim) : or a : jr z,.st
        rlca : rlca : rlca : rlca : or $83 : call tim_set
.st:    call picture
        call capture
        nextreg $07,3
        pop hl : call puts
        ld a,(port+1) : call hex2 : ld a,(port) : call hex2
        call report
        call waits
        call games
        call nl
        ld a,(extras) : or a : call nz,counts
        ld a,(fdig) : or a : call nz,savebin
        jp save                         ; the text so far, before the next change of timing

; A = value for NextReg 3 -> written, some frames waited
tim_set:
        nextreg $03,a
        ld b,12 : jp frames
tim_back:
        ld a,(regs+9) : and $70 : ret z
        or $83 : jr tim_set

; B frames with interrupts on; the interrupt set-up is left on, DI
frames: call irq_on : ld ix,h_ret
.l:     ei : halt : di : djnz .l
        ret
h_ret:  ei : ret
irq_on: ld a,IVT>>8 : ld i,a : im 2 : ret

picture:
        ld hl,$4000
.p:     ld a,l : and 31 : ld c,a
        ld a,h : and $18 : ld b,a : ld a,l : and $E0 : or b : jr nz,.o ; not character row 0
        ld a,h : and 7 : jr z,.w
        dec a : ld a,$80 : jr z,.w
.o:     ld a,$C0
.w:     or c : ld (hl),a : inc hl
        ld a,h : cp $58 : jr nz,.p
        ld b,32 : ld a,$20
.a:     ld (hl),a : inc hl : inc a : djnz .a
.b:     ld a,l : and 31 : or $60 : ld (hl),a : inc hl
        ld a,h : cp $5B : jr nz,.b
        ret

; the delay code: DBUF + 32 * d takes 15 + d T, its JP (IY) included, d = 0 .. 43
mkdelay:
        ld hl,DBUF : ld c,7
.d:     push hl
        ld a,c : and 3 : ld b,0 : jr z,.n
        dec a : jr z,.r1
        dec a : jr z,.r2
        ld (hl),$3E : inc hl : ld (hl),0 : inc hl : ld b,7 : jr .n     ; ld a,0: 7 T
.r1:    ld (hl),$ED : inc hl : ld (hl),$5F : inc hl : ld b,9 : jr .n   ; ld a,r: 9 T
.r2:    ld (hl),$DD : inc hl : ld (hl),$2B : inc hl : ld b,10          ; dec ix: 10 T
.n:     ld a,c : sub b : rrca : rrca : and 63 : ld b,a : jr z,.j
.l:     ld (hl),0 : inc hl : djnz .l
.j:     ld (hl),$FD : inc hl : ld (hl),$E9
        pop hl : ld de,32 : add hl,de
        inc c : ld a,c : cp 7+P+1 : jr nz,.d
        ret

; A = d -> DE = its delay code
dcode:  push hl : ld l,a : ld h,0 : add hl,hl : add hl,hl : add hl,hl : add hl,hl : add hl,hl
        ld de,DBUF : add hl,de : ex de,hl : pop hl : ret

; the list of captures: first delay (2), second (2), page, address (2), end of the address's high byte
mkent:  ld iy,ENT : xor a : ld (.set),a : ld (.no),a
.s:     xor a : ld (.k),a
.k1:    ld a,(.k) : call dcode : ld (iy+0),e : ld (iy+1),d
        ld a,(.k) : ld b,a : ld a,P-1 : sub b
        ld b,a : ld a,(.k) : cp P-1 : ld a,b : jr nz,.d2
        inc a                           ; the last of a set: 1 T more, the next set sits 1 T later on the grid
.d2:    call dcode : ld (iy+2),e : ld (iy+3),d
        ld a,(.set) : or a : jr nz,.sm
        ld a,(.k) : call big : ld b,SETLEN>>8 : jr .put
.sm:    ld a,(.no) : call small : ld a,(.no) : inc a : ld (.no),a : ld b,2
.put:   ld a,(pgno) : ld (iy+4),a : ld (iy+5),l : ld (iy+6),h
        ld a,h : add a,b : ld (iy+7),a
        ld de,8 : add iy,de
        ld a,(.set) : cp 4 : ret z      ; the repeated capture was the last
        ld a,(.k) : inc a : ld (.k),a : cp P : jr nz,.k1
        ld a,(.set) : inc a : ld (.set),a : cp 4 : jr nz,.s
        ; once more the first delay. The grid has moved by 4 T, a whole step, so it equals set 0's
        xor a : ld (.k),a : jr .k1
.set:   db 0
.no:    db 0
.k:     db 0
pgno:   db 0
; A = k -> (pgno), HL = window address of set 0's capture
big:    ld l,0 : ld h,WIN>>8 : srl a : jr nc,.e
        ld h,(WIN>>8)+$10
.e:     add a,PG : ld (pgno),a : ret
; A = number in sets 1-3 -> (pgno), HL
small:  push af : and 15 : add a,a : add a,WIN>>8 : ld h,a : ld l,0
        pop af : rrca : rrca : rrca : rrca : and 15 : add a,PG+22 : ld (pgno),a : ret

capture:
        ld (csp),sp
        call mkent
        nextreg $07,0                   ; 3.5 MHz
        ld b,4 : call frames
        ld hl,ENT : ld (tp),hl
        ld a,NCAP+1 : ld (cnt),a
        ld bc,$243B : ld a,$56 : out (c),a ; the page of slot 6 through port $253B
        jp next

; the chain: 464 T + 43 a sample from interrupt to HALT, a multiple of 4 (samples come in 256s)
samp:   in a,(c) : ld (hl),a : inc hl : ld a,h : cp e : jp nz,samp      ; 12 7 6 4 4 10 = 43
        ld iy,next : ld ix,(ix2) : jp (ix)                              ; 14 20 8
next:   ld hl,(tp)                                                      ; 16
        ld e,(hl) : inc hl : ld d,(hl) : inc hl : ld (ix1),de           ; 26 20
        ld e,(hl) : inc hl : ld d,(hl) : inc hl : ld (ix2),de           ; 26 20
        ld a,(hl) : inc hl : ld bc,$253B : out (c),a                    ; 13 10 12
        ld e,(hl) : inc hl : ld d,(hl) : inc hl                         ; 26
        ld a,(hl) : inc hl : ld (tp),hl                                 ; 13 16
        ex de,hl : ld e,a : ld bc,(port)                                ; 4 4 20
        ld ix,(ix1) : ld iy,samp : ld sp,STK-16                         ; 20 14 10
        ld a,(cnt) : dec a : ld (cnt),a : jp z,.done                    ; 13 4 13 10
        ld a,r                                                          ; 9: makes the sum a multiple of 4
        ei                                                              ; 4
        halt
.done:  ld sp,(csp) : ret
tp:     dw 0
ix1:    dw 0
ix2:    dw 0
cnt:    db 0
csp:    dw 0

; ---------------------------------------------------------------- reading the captures (28 MHz)
; B = k, HL = i -> A = that byte of set 0. BC, DE, HL kept
get0:   push hl : push de : ex de,hl
        ld a,b : call big : nextreg $56,a : add hl,de : ld a,(hl)
        pop de : pop hl : ret
; (setn) = 1-3, B = k, HL = i -> A
get1:   push hl : push de : ex de,hl
        ld a,(setn) : dec a : ld l,b : jr z,.a
.m:     push af : ld a,l : add a,P : ld l,a : pop af : dec a : jr nz,.m
.a:     ld a,l : call small : nextreg $56,a : add hl,de : ld a,(hl)
        pop de : pop hl : ret
setn:   db 0
; the next T: B = k, HL = i
step:   inc b : ld a,b : cp P : ret nz
        ld b,0 : inc hl : ret
; from B, HL on: the first byte that is not $FF -> A, B, HL; carry = none within the capture
find0:  call get0 : cp $FF : jr nz,.f
        call step : ld a,h : cp SETLEN>>8 : jr nz,find0
        scf : ret
.f:     or a : ret
find1:  call get1 : cp $FF : jr nz,.f
        call step : ld a,h : cp 2 : jr nz,find1
        scf : ret
.f:     or a : ret
; B = k, HL = i -> C:DE = k + 43 * i
tnum:   push hl : push bc
        ld d,h : ld e,l
        ld hl,0 : xor a : ld (.h),a
        ld b,P
.a:     add hl,de : jr nc,.n
        ld a,(.h) : inc a : ld (.h),a
.n:     djnz .a
        pop bc : ld e,b : ld d,0 : add hl,de : jr nc,.m
        ld a,(.h) : inc a : ld (.h),a
.m:     ex de,hl : ld a,(.h) : ld c,a : pop hl : ret
.h:     db 0

; " T14336 L224 F69888" and the second line; "no bus" when set 0 holds nothing but $FF
report: ld b,0 : ld hl,0 : call find0 : jr nc,.y
        ld hl,t_none : jp puts
.y:     ld a,b : ld (fk),a : ld (fi),hl
        call tnum : ld (f0),de          ; a first byte is well inside 64K
        ld hl,2000 : or a : sbc hl,de : jr c,.pic
        ld hl,t_same : call puts        ; before the picture: another idle byte than $FF (+3), or no bus
        ld hl,0 : ld b,0 : call get0 : call hex2 : jp nl
.pic:
        ld (fmax),de
        ; sets 1-3: their starts
        ld a,1
.s:     ld (setn),a : ld b,0 : ld hl,0 : call find1 : jr c,.sn
        call tnum
        ld a,(setn) : add a,a : ld l,a : ld h,0 : ld bc,f0 : add hl,bc : ld (hl),e : inc hl : ld (hl),d
        ld hl,(fmax) : or a : sbc hl,de : jr nc,.sn
        ld (fmax),de
.sn:    ld a,(setn) : inc a : cp 4 : jr nz,.s
        ld hl,t_t : call puts
        ld hl,(fmax) : ld de,BASET : add hl,de : ld c,0 : ex de,hl : call dec24
        ; line: the next byte after 150 T
        ld hl,t_l : call puts
        ld a,(fk) : ld b,a : ld hl,(fi) : ld de,3 : ld c,21 : call plus : call find0 : call diff
        ; frame: the next byte after 58,050 T: past the picture's end, before a 60 Hz frame's (59,136 T)
        ld hl,t_f : call puts
        ld a,(fk) : ld b,a : ld hl,(fi) : ld de,1350 : ld c,0 : call plus : call find0 : call diff
        call nl
        ; 8 bytes from the first on
        ld a,(fk) : ld b,a : ld hl,(fi) : ld a,' ' : call putc
        ld c,8
.b:     push bc : call get0 : call hex2 : pop bc : call step : dec c : jr nz,.b
        ld a,' ' : call putc
        ; the four starts, as T below the largest
        ld ix,f0 : ld b,4
.q:     ld hl,(fmax) : ld e,(ix+0) : ld d,(ix+1) : or a : sbc hl,de
        ld a,h : or a : jr nz,.qx
        ld a,l : cp 10 : jr nc,.qx
        add a,'0' : jr .qp
.qx:    ld a,'x'
.qp:    call putc : inc ix : inc ix : djnz .q
        ; the repeated capture = set 0's first 512 bytes of k = 0
        ld a,' ' : call putc
        ld hl,0
.v:     ld a,PG+22+8 : nextreg $56,a : push hl : ld de,WIN+$200 : add hl,de : ld c,(hl) : pop hl
        ld b,0 : call get0 : cp c : ld de,t_no : jr nz,.vx
        inc hl : ld a,h : cp 2 : jr nz,.v
        ld de,t_yes
.vx:    ex de,hl : jp puts
fk:     db 0
fi:     dw 0
f0:     dw 0,0,0,0
fmax:   dw 0
; B, HL + (DE samples, C T) -> B, HL
plus:   add hl,de : ld a,b : add a,c : cp P : jr c,.o
        sub P : inc hl
.o:     ld b,a : ret
; B, HL - the first byte's T -> printed ("-" when find0 ended with carry)
diff:   ld a,'-' : jp c,putc
        call tnum : ld hl,(f0) : ex de,hl : or a : sbc hl,de : ld a,c : sbc a,0 : ld c,a : ex de,hl
        jp dec24

; ---------------------------------------------------------------- the ULA's waits
; stub, page of slot 6, NextReg 8 bit 6, start (0: 16 T before the first picture byte; 1: 8 T before the last line but one's: the
; bytes after an access on the last line would be the border's), steps.
; A stub: 10 T, then the access, then j_smp
waits_t:
        dw s_ldr : db 0,0,0 : dw 272    ; 0 LD A,(HL), bank 5: the first line and into the next
        dw s_ldr : db 0,0,1 : dw 272    ; 1 the same, the last two lines
        dw s_ldw : db 0,0,0 : dw 36     ; 2 LD (HL),A, bank 5
        dw s_inc : db 0,0,0 : dw 36     ; 3 INC (HL), bank 5
        dw s_ife : db 0,0,0 : dw 36     ; 4 IN A,(C), port $BFFE
        dw s_ofe : db 0,0,0 : dw 36     ; 5 OUT (C),A, port $BFFE
        dw s_i4f : db 0,0,0 : dw 36     ; 6 IN A,(C), port $40FF
        dw s_i4e : db 0,0,0 : dw 36     ; 7 IN A,(C), port $40FE
        dw s_run : db 0,0,0 : dw 36     ; 8 NOP : NOP : JP, code in bank 5
        dw s_hi  : db 10,0,0 : dw 36    ; 9 LD A,(HL) at $D000: bank 5
        dw s_hi  : db 14,0,0 : dw 36    ; 10 bank 7
        dw s_hi  : db 2,0,0  : dw 36    ; 11 bank 1
        dw s_hi  : db 8,0,0  : dw 36    ; 12 bank 4
        dw s_hi  : db 0,0,0  : dw 36    ; 13 bank 0
        dw s_ldr : db 0,$40,0 : dw 36   ; 14 LD A,(HL), bank 5, contention switched off
        dw 0
s_ldr:  ld hl,CTD : ld a,(hl) : jp smp
s_ldw:  ld hl,CTD : ld (hl),a : jp smp
s_inc:  ld hl,CTD : inc (hl) : jp smp
s_ife:  ld bc,$BFFE : in a,(c) : jp smp
s_ofe:  ld bc,$BFFE : out (c),a : jp smp
s_i4f:  ld bc,$40FF : in a,(c) : jp smp
s_i4e:  ld bc,$40FE : in a,(c) : jp smp
s_hi:   ld hl,$D000 : ld a,(hl) : jp smp
s_run:  jp CTD+16                       ; there: nop : nop : jp j_smp
j_smp:  jp smp
smp:    ld hl,RB+1 : ld bc,$FFFF        ; 10 10
        DUP 15
        in a,(c) : ld (hl),a : inc hl   ; 12 7 6
        EDUP
        ld sp,(csp) : ret

; the interrupt's code: DE = n, IY = where to; there at T = 70 + 24 n + d
aim:    dec de : ld a,d : or e : jp nz,aim      ; 6 4 4 10
        ld ix,(mdly) : jp (ix)                  ; 20 8, the delay 15 + d
mdly:   dw 0
; the lock: reads the bus, evens the grid out, and starts the measured frame
lkin:   in a,(c) : ld (RB),a : ld l,a : ld h,LUT>>8 : ld l,(hl) : ld h,DBUF>>8
        ld iy,lk2 : jp (hl)
lk2:    ld hl,(m_d) : ld (mdly),hl : ld de,(m_n) : ld iy,(m_stub) : ld ix,aim
        ei : halt
m_d:    dw 0
m_n:    dw 0
m_stub: dw 0
l_d:    dw 0
l_n:    dw 0
; one lock frame and one measured frame -> RB
shot:   ld (csp),sp
        ld hl,(l_d) : ld (mdly),hl : ld de,(l_n) : ld iy,lkin : ld ix,aim : ld bc,$FFFF
        ei : halt
; HL = T - the frame's 80 or 70 -> DE = n, A = d
split:  ld de,0
.l:     ld bc,24 : or a : sbc hl,bc : jr c,.e
        inc de : jr .l
.e:     ld a,l : add a,24 : ret
; the lock's table for a shift C: the byte of grid place p -> 32 * ((C - p) & 3)
mklut:  ld hl,LUT : ld b,0
.z:     ld (hl),0 : inc hl : djnz .z
        ld ix,.by : ld h,LUT>>8 : ld b,4
.p:     ld l,(ix+0) : inc ix : ld a,c : and 3 : rrca : rrca : rrca : ld (hl),a : dec c : djnz .p
        ret
.by:    db $00,$20,$01,$21
s_chk:  in a,(c) : ld (RB+1),a : ld sp,(csp) : ret

; for a capture set with a file of its own in a timing this test set: the lock tried, then every record
waits:  ld a,(tim) : or a : ret z
        ld a,(fdig) : or a : ret z
        ld a,(tim) : cp 3 : ret nc
        ld hl,(f0) : ld de,2000 : or a : sbc hl,de : ret c      ; no bus: nothing to read the T with
        ld hl,(fmax) : ld de,BASET : add hl,de : ld (tfirst),hl
        ld de,-81 : add hl,de : call split : ld (l_n),de : ld (m_n),de : call dcode : ld (l_d),de : ld (m_d),de
        ld hl,s_chk : ld (m_stub),hl
        nextreg $07,0
        ld b,4 : call frames
        xor a
.a:     ld (.sh),a : ld c,a : call mklut
        ld b,6
.t:     push bc : call shot : pop bc : ld a,b : cp 6 : jr z,.tn
        ld a,(RB+1) : or a : jr nz,.no
.tn:    push bc : ld a,b : call wobble : pop bc
        djnz .t
        jr .go
.no:    ld a,(.sh) : inc a : cp 4 : jr nz,.a
        nextreg $07,3
        ld hl,t_nolk : jp puts
.sh:    db 0
.go:    ld hl,CTD+16 : xor a : ld (hl),a : inc hl : ld (hl),a : inc hl
        ld (hl),$C3 : inc hl : ld (hl),j_smp&$FF : inc hl : ld (hl),j_smp>>8
        ld hl,0 : ld (recno),hl
        ld hl,waits_t
.w:     ld e,(hl) : inc hl : ld d,(hl) : inc hl : ld a,d : or e : jp z,.done
        ld (m_stub),de
        ld a,(hl) : ld (.pg),a : inc hl
        ld c,(hl) : inc hl
        ld a,(hl) : ld (.at),a : inc hl
        ld e,(hl) : inc hl : ld d,(hl) : inc hl : ld (.cn),de
        push hl
        nr $08
        and $BF : or c : nextreg $08,a
        ld hl,(tfirst) : ld de,-16-80 : add hl,de
        ld a,(.at) : or a : jr z,.st
        ld de,8+190*224 : add hl,de
        ld a,(tim) : dec a : jr z,.st
        ld de,190*4 : add hl,de
.st:    call split : ld (m_n),de : ld (.d),a
        ld b,3 : call frames
.s:     ld a,(.d) : call dcode : ld (m_d),de
.pg     equ $+3
        nextreg $56,0
        call shot
        call keep
        ld a,(.d) : inc a : cp 24 : jr nz,.d1
        ld hl,(m_n) : inc hl : ld (m_n),hl : xor a
.d1:    ld (.d),a
        ld hl,(.cn) : dec hl : ld (.cn),hl : ld a,h : or l : jr nz,.s
        pop hl : jp .w
.done:  nr $08
        or $40 : ld c,a : ld a,(regs+15) : and $40 : jr nz,.o   ; bit 6 as the .nex was started
        res 6,c
.o:     ld a,c : nextreg $08,a
        nextreg $07,3
        ld a,(tim) : add a,'4' : ld (n_dig),a
        ld hl,n_bin : ld b,$0E : call f_open : ret c
        ld (fh),a
        ld a,WPG : call .f : ld a,WPG+1 : call .f
        ld hl,t_w : call puts
        ld a,(fh) : jp f_close
.f:     nextreg $56,a : ld ix,WIN : ld bc,8192 : ld a,(fh) : jp f_write
.at:    db 0
.d:     db 0
.cn:    dw 0
recno:  dw 0
tfirst: dw 0
; RB -> record (recno), 16 bytes
keep:   ld hl,(recno) : ld a,h : srl a : add a,WPG : nextreg $56,a
        ld a,h : and 1 : ld h,a
        add hl,hl : add hl,hl : add hl,hl : add hl,hl : ld de,WIN : add hl,de : ex de,hl
        ld hl,RB : ld bc,16 : ldir
        ld hl,(recno) : inc hl : ld (recno),hl : ret
; A T-states more or less, so that the lock is tried from every place of the grid
wobble: and 3 : ld l,a : ld h,0 : add hl,hl : add hl,hl : add hl,hl : add hl,hl : add hl,hl
        ld de,DBUF : add hl,de : ld iy,.b : jp (hl)
.b:     ret

; ---------------------------------------------------------------- two games' own waits, 32 frames each
; Terra Cresta's (until a byte under 63; all pixels set, colours $38, so only a colour ends it) and Arkanoid's (until a
; byte that is not $FF; no pixel set): " T32A32" = every one ended before the next interrupt, 0 = the game would hang
games:  ld a,$FF : call .pix
        ld hl,$5800 : ld de,$5801 : ld bc,$2FF : ld (hl),$38 : ldir
        nextreg $07,0
        ld b,4 : call frames
        ld hl,w_terra : call .run : push af
        xor a : call .pix
        ld hl,w_ark : call .run
        nextreg $07,3
        ld c,a : pop af : push bc
        push af : ld a,' ' : call putc : ld a,'T' : call putc : pop af : call dec8
        ld a,'A' : call putc : pop bc : ld a,c : jp dec8
.pix:   ld hl,$4000 : ld de,$4001 : ld bc,$17FF : ld (hl),a : ldir : ret
.run:   ld (.w+1),hl : xor a : ld (.n),a
        ld b,32
.r:     push bc
        ld ix,h_ret : ei : halt : di
        ld ix,.late : ld (.sp2),sp : ei
.w:     call 0
        di : ld a,(.n) : inc a : ld (.n),a
.back:  pop bc : djnz .r
        ld a,(.n) : ret
.late:  ld sp,(.sp2) : jr .back
.sp2:   dw 0
.n:     db 0
w_terra: ld c,$28 : ld b,$3F
.l:     ld a,c : in a,($FF) : cp b : jr nc,.l
        ret
w_ark:  ld bc,$28FF : in a,(c) : inc a : jr z,w_ark
        ret

; ---------------------------------------------------------------- how many of 4096 INs are not $FF
; at the four speeds; with NextReg 8 bit 2 set; with the ULA picture off; with a contended port number
counts: call picture
        ld hl,t_spd : call puts
        xor a
.s:     push af : ld bc,$FFFF : call .one : pop af : inc a : cp 4 : jr nz,.s
        ld hl,t_b2 : call puts
        nr $08
        push af : or 4 : nextreg $08,a : xor a : ld bc,$FFFF : call .one : pop af : nextreg $08,a
        ld hl,t_off : call puts
        nr $68
        push af : or $80 : nextreg $68,a : xor a : ld bc,$FFFF : call .one : pop af : nextreg $68,a
        ld hl,t_40 : call puts
        xor a : ld bc,$40FF : call .one
        jp nl
; A = speed, BC = port -> " n" printed. The INs start at an interrupt
.one:   nextreg $07,a : push bc
        ld b,3 : call frames
        pop bc : ld hl,0 : ld de,4096
.l:     in a,(c) : inc a : jr z,.z
        inc hl
.z:     dec de : ld a,d : or e : jr nz,.l
        nextreg $07,3
        ex de,hl : ld a,' ' : call putc : ld c,0 : jp dec24

; ---------------------------------------------------------------- text
head:   ld hl,t_head : call puts
        ld hl,regs
.l:     ld b,5
.r:     ld a,(hl) : inc a : jr z,nl
        dec a : call hex2 : ld a,'=' : call putc : inc hl : ld a,(hl) : call hex2 : inc hl
        ld a,' ' : call putc : djnz .r
        call nl : jr .l
nl:     ld a,13 : call putc : ld a,10
putc:   push hl : ld hl,(tpos) : ld (hl),a : inc hl : ld (hl),0 : ld (tpos),hl : pop hl : ret
puts:   ld a,(hl) : or a : ret z
        call putc : inc hl : jr puts
hex2:   push af : rrca : rrca : rrca : rrca : call .h : pop af
.h:     and 15 : add a,'0' : cp '9'+1 : jr c,putc
        add a,7 : jr putc
dec8:   ld e,a : ld d,0 : ld c,0
; C:DE in decimal
dec24:  push hl : push bc : push ix
        ld ix,.pw : ld b,6 : ld h,0     ; H = a digit was printed
.d:     ld l,'0'-1
.s:     inc l
        ld a,e : sub (ix+0) : ld e,a : ld a,d : sbc a,(ix+1) : ld d,a : ld a,c : sbc a,(ix+2) : ld c,a
        jr nc,.s
        ld a,e : add a,(ix+0) : ld e,a : ld a,d : adc a,(ix+1) : ld d,a : ld a,c : adc a,(ix+2) : ld c,a
        ld a,l : cp '0' : jr nz,.p
        ld a,h : or a : jr nz,.p
        ld a,b : dec a : jr nz,.k
.p:     ld a,l : ld h,1 : call putc
.k:     inc ix : inc ix : inc ix : djnz .d
        pop ix : pop bc : pop hl : ret
.pw:    db $A0,$86,$01, $10,$27,$00, $E8,$03,$00, $64,$00,$00, $0A,$00,$00, $01,$00,$00
tpos:   dw TXT
t_head: db "NEXCLASH FLOATING BUS TEST 2",13,10,0
t_none: db " no bus: all FF",13,10,0
t_same: db " SEE .BIN. IDLE=",0
t_w:    db " W",0
t_nolk: db " NO LOCK",0
t_t:    db " T",0
t_l:    db " L",0
t_f:    db " F",0
t_yes:  db "OK",0
t_no:   db "NO",0
t_spd:  db "SPEED",0
t_b2:   db 13,10,"TIMEX",0
t_off:  db " OFF",0
t_40:   db " 40FF",0
t_ok:   db "DONE. SAVED: FLOATBUS.TXT, .BIN",13,10,0
t_ns:   db "NOT SAVED: PHOTOGRAPH THIS",13,10,0

; the text on the screen, 32 columns
show:   ld hl,$4000 : ld de,$4001 : ld bc,$17FF : ld (hl),0 : ldir
        ld hl,$5800 : ld de,$5801 : ld bc,$2FF : ld (hl),$47 : ldir
        ld hl,TXT : ld de,$4000
.c:     ld a,(hl) : or a : ret z
        inc hl
        cp 10 : jr z,.c
        cp 13 : jr z,.n
        push hl : push de
        sub 32 : ld l,a : ld h,0 : add hl,hl : add hl,hl : add hl,hl : ld bc,font : add hl,bc
        ld b,8
.g:     ld a,(hl) : ld (de),a : inc hl : inc d : djnz .g
        pop de : pop hl
        ld a,e : and 31 : cp 31 : jr z,.c       ; a full line: its CR moves on
        inc e : jr .c
.n:     ld a,e : and $E0 : add a,32 : ld e,a : jr nc,.c
        ld a,d : add a,8 : ld d,a : cp $58 : jr c,.c
        ret

; ---------------------------------------------------------------- files (esxDOS, as nxsuite/core.asm)
save:   ld hl,n_txt : ld b,$0E : call f_open : jr c,sverr
        ld (fh),a
        ld hl,(tpos) : ld de,TXT : or a : sbc hl,de : ld b,h : ld c,l
        ld a,(fh) : ld ix,TXT : call f_write : jr c,.e
        ld a,(fh) : call f_close : xor a : ret
.e:     ld a,(fh) : call f_close
sverr:  ld a,1 : ret
; FLOATBn.BIN: set 0, capture after capture
savebin:
        ld (n_dig),a
        ld hl,n_bin : ld b,$0E : call f_open : ret c
        ld (fh),a : xor a
.k:     push af : call big : nextreg $56,a
        push hl : pop ix : ld bc,SETLEN : ld a,(fh) : call f_write
        pop bc : jr c,.x
        ld a,b : inc a : cp P : jr nz,.k
.x:     ld a,(fh) : jp f_close
fh:     db 0
n_txt:  db "FLOATBUS.TXT",0
n_bin:  db "FLOATB"
n_dig:  db "1.BIN",0

; L = function, A / B / BC / IX as the call -> A, carry
esx:    push af
        ld a,l : ld (.fn),a
        nextreg $50,$FF : nextreg $51,$FF
        ld a,(launch_i) : ld i,a : im 1
        pop af
        push iy : ld iy,$5C3A
        rst 8
.fn:    db 0
        di
        pop iy : ret
f_open: push hl : pop ix
        ld a,'*' : ld l,$9A : jr esx
f_write: ld l,$9E : jr esx
f_close: ld l,$9B : jr esx

; A = NextReg -> A = its value
rdreg:  push bc : ld bc,$243B : out (c),a : inc b : in a,(c) : pop bc : ret

font:   ds 768
code_end:
        ASSERT code_end < IVT

        SAVENEX OPEN "floatbus.nex", start, STK
        SAVENEX CORE 3,0,0
        SAVENEX CFG 0,0,0,0
        SAVENEX AUTO
        SAVENEX CLOSE

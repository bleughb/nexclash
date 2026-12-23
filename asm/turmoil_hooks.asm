; Turmoil (Bug-Byte, 1984, 48K) - the moving figures as hardware sprites (games/turmoil.md).
; Every game address is a SITE_* name (docs/sites/turmoil.json); hardware values are HW_* names.
; The game stores each figure on the shown screen as an opaque box, with its colour in the cells under it, and prints the
; cells again from the character map before it moves. It runs free: its drawing is its clock. The patch:
; - the eight draws of moving figures (player, Arabs, carried can, falling drop, splash, spilled oil) go to e_plain, e_mirror,
;   e_small, e_smallm: the figure's sprites are set at once, then a copy of the game's own plotter runs in which every store
;   is a read of the same cell: the same time, the same counters, nothing painted. A record or a picture the build does not
;   know is drawn by the game's own plotter as before. The car and the instruction page keep the game's plotters.
; - e_top (top of the main loop): the sprites of every record not drawn since the last pass go off (every living figure is
;   drawn once a pass);
; - e_copy (a new picture goes to the screen): every sprite off;
; - e_end (the level is done, 9 seconds without a pass follow): the sprites of drops and oil the game has erased go off.
; The entries and the plotter copies are in the alt ROM; the sprite code, its tables, variables and stack are in one 8K page
; mapped at slot 5 inside a hook only. The game's interrupt handler (IM 2, in RAM) uses nothing in slot 5, so interrupts
; stay as the game has them. All patterns go up once, at the start.

        DEVICE ZXSPECTRUMNEXT

ROM_ORG EQU 0x3880      ; not-address: alt ROM image 1, in the 48K ROM's unused bytes
WINDOW  EQU 0xA000      ; not-address: slot 5's address
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
HPAGE   EQU 25          ; not-address: the hooks' 8K page
PATPAGE EQU 22          ; not-address: the two 8K pages of patterns
SLOT5   EQU 5           ; not-address: the game's own 8K page at slot 5
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
NREC    EQU 15          ; not-address: figure records
NSPR    EQU 54          ; not-address: sprites used
FIRSTBIG EQU 20         ; not-address: the player's first sprite; those before it are drops and oil
SPLASH  EQU 18              ; not-address: the splash's first sprite
PALCAN  EQU 0x20        ; not-address: palette offset 2: the empty can (3: the filled one)
BIGT    EQU WINDOW+0x500        ; not-address: picture number -> its line in INFO, 255: none
INFO    EQU WINDOW+0x600        ; not-address: a picture: first pattern, columns, height, width of its ink, x of its ink, mirrored, 0, 0
SMALLT  EQU WINDOW+0x730        ; not-address: 8-pixel pictures: address, then as INFO without columns, 0; address 0 ends
PAYBIG  EQU WINDOW+0x800        ; not-address: width - 1, x and 7 -> rows to leave out, wait (2 bytes, in T), fetches left out; mirrored behind it
PAYSML  EQU WINDOW+0xC40        ; not-address: the same for the 8-pixel plotters
BIGN    EQU 128                 ; not-address: lines of a table; the next one: no row left out
SMALLN  EQU 64                  ; not-address: as BIGN
TOPDEBT EQU 1963                ; not-address: T of h_top with no record shown
OFFDEBT EQU 4102                ; not-address: T of sprites_off
WRAPT   EQU 420                 ; not-address: T more of a figure past the edge
HSTACK  EQU WINDOW+0x1800       ; not-address: top of the hooks' own stack

        MACRO HOOK routine
        ld a,r
        nextreg HW_NR_MMU0+5,HPAGE
        call routine
        nextreg HW_NR_MMU0+5,SLOT5
        ld r,a                  ; as the original has it at the instruction it goes on with
        ENDM

        ORG ROM_ORG
; ---- JP / CALL to a plotter -> the same to e_*: IX = the figure's record; every register is loaded again by the callers ----
e_plain:
        ld d,0
        HOOK h_big
        jr c,1F
        jp p_plain
1:      nop
        jp SITE_PLOTTER_ENTRY
e_mirror:
        ld d,8
        HOOK h_big
        jr c,1F
        jp p_mirror
1:      nop
        jp SITE_LOCAL_PLOTTER_MIRROR
e_small:
        ld d,0
        HOOK h_small
        jr c,1F
        jp p_small
1:      jp SITE_LOCAL_PLOTTER_SMALL
e_smallm:
        ld d,8
        HOOK h_small
        jr c,1F
        jp p_smallm
1:      jp SITE_LOCAL_PLOTTER_SMALLM
; ---- LD SP,nn at the top of the main loop -> JP e_top ----
e_top:  ld sp,SITE_LOCAL_STACK_TOP
        push af
        HOOK h_top
        pop af
        jp SITE_LOCAL_MAIN_AFTER
; ---- LD DE,the screen before a new picture is copied -> JP e_copy ----
e_copy: push af
        HOOK sprites_off
        pop af
        ld de,HW_SCREEN
        jp SITE_LOCAL_PICTURE_COPY2
; ---- LD HL,nn where the level is done and the car drives off -> JP e_end ----
e_end:  push af
        HOOK h_end
        pop af
        ld hl,SITE_LOCAL_DRIVE_COUNT
        jp SITE_LOCAL_DRIVE_AFTER

; ---- copy of the game's routine at SITE_LOCAL_PLOTTER_SMALL: every store is a read of the same cell ----
p_small:
c_5:    push bc
        push hl
        ld (iy+50),h
        ex de,hl
        ld b,(hl)
        ex de,hl
        push de
        ld d,b
        call p_addr
        ld a,(iy+66)
        ld (iy+65),a
        inc b
        ld a,9
        sub b
        ld c,a
        add a,(iy+50)
        ld (iy+50),a
        ld a,(hl)
c_1:    rla
        djnz c_1
c_3:    rl d
        dec (iy+65)
        jr z,c_2
        rla
        dec c
        jr nz,c_3
        ld a,(hl)               ; was a store
        ld a,(iy+50)
        add a,8
        ld (iy+50),a
        cp 8
        jr nz,c_4
        pop bc
        pop hl
        push hl
        push bc
        ld h,0
        call p_addr
        ld c,8
        ld a,(hl)
        rla
        jr c_3
c_4:    inc hl
        ld c,8
        ld a,(hl)
        rla
        jr c_3
c_2:    rla
        dec c
        jr nz,c_2
        ld a,(hl)               ; was a store
        pop de
        pop hl
        dec l
        pop bc
        inc de
        djnz c_5
        jp p_cell
; ---- copy of the game's routine at the end of the 8-pixel plotters (one colour cell): every store is a read of the same cell ----
p_cell: ld h,0
        ld a,(ix+4)
        and 248
        ld l,a
        add hl,hl
        add hl,hl
        ld d,88
        ld e,(ix+5)
        srl e
        srl e
        srl e
        add hl,de
p_swap: ld a,(hl)               ; the store after the next instruction, as a read
        ld a,(ix+3)
        ret
; ---- copy of the game's routine at SITE_LOCAL_SCREEN_ADDRESS: L = line, H = x -> HL = address, B = bit ----
p_addr: ld a,h
        and 7
        ld b,a
        srl h
        srl h
        srl h
        ld a,l
        and 7
        add a,HW_SCREEN>>8
        ld c,a
        ld a,l
        and 192
        rra
        rra
        rra
        add a,c
        ld c,a
        ld a,l
        and 56
        rla
        rla
        add a,h
        ld h,c
        ld l,a
        ret
; ---- copy of the game's routine at SITE_PLOTTER_ENTRY: every store is a read of the same cell ----
p_plain:
c_a:    push bc
        push hl
        ld (iy+50),h
        ex de,hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        push de
        ld d,b
        ld e,c
        call p_addr
        ld a,(iy+66)
        ld (iy+65),a
        inc b
        ld a,9
        sub b
        ld c,a
        add a,(iy+50)
        ld (iy+50),a
        ld a,(hl)
c_6:    rla
        djnz c_6
c_8:    rl d
        rl e
        dec (iy+65)
        jr z,c_7
        rla
        dec c
        jr nz,c_8
        ld a,(hl)               ; was a store
        ld a,(iy+50)
        add a,8
        ld (iy+50),a
        cp 8
        jr nz,c_9
        pop bc
        pop hl
        push hl
        push bc
        ld h,0
        call p_addr
        ld c,8
        ld a,(hl)
        rla
        jr c_8
c_9:    inc hl
        ld c,8
        ld a,(hl)
        rla
        jr c_8
c_7:    rla
        dec c
        jr nz,c_7
        ld a,(hl)               ; was a store
        pop de
        pop hl
        dec l
        ld h,(ix+5)
        pop bc
        inc de
        djnz c_a
c_13:   call p_cell
        ld b,a
        and a
        ld de,32
        sbc hl,de
        ld a,(hl)               ; was a store
        sbc hl,de
        ld a,(hl)               ; was a store
        ld a,31
        xor l
        and 31
        or a
        ld a,l
        jr nz,c_b
        sub 32
c_b:    inc a
        ld l,a
        ld b,(hl)               ; was a store
        add hl,de
        ld b,(hl)               ; was a store
        add hl,de
p_colour:
        ld b,(ix+3)             ; was a store; B again as the game leaves it: 12 T and one fetch more (ENTER 6)
        ret
; ---- copy of the game's routine at SITE_LOCAL_PLOTTER_MIRROR: every store is a read of the same cell ----
p_mirror:
c_12:   push bc
        push hl
        ld (iy+50),h
        ex de,hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        push de
        ld d,b
        ld e,c
        ld a,16
        ld b,(iy+66)
        sub b
        ld b,a
        jr z,c_c
c_d:    rr e
        rr d
        djnz c_d
c_c:    call p_addr
        ld a,(iy+66)
        ld (iy+65),a
        inc b
        ld a,9
        sub b
        ld c,a
        add a,(iy+50)
        ld (iy+50),a
        ld a,(hl)
c_e:    rla
        djnz c_e
c_10:   rr e
        rr d
        dec (iy+65)
        jr z,c_f
        rla
        dec c
        jr nz,c_10
        ld a,(hl)               ; was a store
        ld a,(iy+50)
        add a,8
        ld (iy+50),a
        cp 8
        jr nz,c_11
        pop bc
        pop hl
        push hl
        push bc
        ld h,0
        call p_addr
        ld c,8
        ld a,(hl)
        rla
        jr c_10
c_11:   inc hl
        ld c,8
        ld a,(hl)
        rla
        jr c_10
c_f:    rla
        dec c
        jr nz,c_f
        ld a,(hl)               ; was a store
        pop de
        pop hl
        dec l
        ld h,(ix+5)
        pop bc
        inc de
        djnz c_12
        jp c_13
; ---- copy of the game's routine at SITE_LOCAL_PLOTTER_SMALLM: every store is a read of the same cell ----
p_smallm:
c_1a:   push bc
        push hl
        ld (iy+50),h
        ex de,hl
        ld c,(hl)
        ex de,hl
        push de
        ld d,c
        ld a,8
        ld b,(iy+66)
        sub b
        ld b,a
        jr z,c_14
c_15:   rr d
        djnz c_15
c_14:   call p_addr
        ld a,(iy+66)
        ld (iy+65),a
        inc b
        ld a,9
        sub b
        ld c,a
        add a,(iy+50)
        ld (iy+50),a
        ld a,(hl)
c_16:   rla
        djnz c_16
c_18:   rr d
        dec (iy+65)
        jr z,c_17
        rla
        dec c
        jr nz,c_18
        ld a,(hl)               ; was a store
        ld a,(iy+50)
        add a,8
        ld (iy+50),a
        cp 8
        jr nz,c_19
        pop bc
        pop hl
        push hl
        push bc
        ld h,0
        call p_addr
        ld c,8
        ld a,(hl)
        rla
        jr c_18
c_19:   inc hl
        ld c,8
        ld a,(hl)
        rla
        jr c_18
c_17:   rla
        dec c
        jr nz,c_17
        ld a,(hl)               ; was a store
        pop de
        pop hl
        dec l
        ld h,(ix+5)
        pop bc
        inc de
        djnz c_1a
        jp p_cell
rom_end:

; ==== the hooks' page, at slot 5 inside a hook ====
; ENTER m1: the hooks' stack; A = R at the hook's start (after LD A,R): the value LD R,A needs, m1 instructions back.
; The hooks run at the game's own speed: the game's interrupt handler plays its sound with the CPU, and an interrupt inside a
; hook at 28 MHz would play one tick of it eight times too fast
        MACRO ENTER m1
        ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        ld b,a
        sub m1
        xor b
        and 0x7F
        xor b                   ; bit 7 as it was
        ld (v_r),a
        ENDM

        ORG WINDOW
; h_big: a figure up to 16 pixels wide; h_small: 8 pixels. IX = record, D = 8 mirrored, else 0. Carry: not known, not shown
h_big:  ENTER 6
        call find
        jp c,out
        ld h,BIGT>>8
        ld l,(ix+1)
        ld a,(hl)
        cp 255
        jp z,unknown
        ld c,(ix+1)
        ld b,SITE_LOCAL_PICTURE_PAGE>>8
        ld l,a
        ld a,(bc)
        ld (v_pic),a
        inc c
        ld a,(bc)
        ld (v_pic+1),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,INFO
        ld b,(hl)               ; the first pattern
        inc hl
        ld c,(hl)               ; columns
        inc hl
        jr show
h_small:ENTER 5
        call find
        jp c,out
        ld e,0
        ld a,(v_a2)
        and 0xF0
        cp PALCAN
        jr nz,.t
        ld e,(ix+0)             ; the can: the game changes its picture as it fills, 0 to 5: six patterns
        ld a,e
        cp 6
        jp nc,unknown
        ld a,(ix+3)             ; and the game's own two colours
        cp 7
        jr z,.t
        ld hl,v_a2
        set 4,(hl)
.t:     ld hl,SMALLT
.l:     ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        or a
        jp z,unknown
        cp (ix+2)
        jr nz,.n
        ld a,c
        cp (ix+1)
        jr z,.y
.n:     add hl,7
        jr .l
.y:     ld a,(ix+1)
        ld (v_pic),a
        ld a,(ix+2)
        ld (v_pic+1),a
        ld a,(hl)
        add a,e
        ld b,a
        inc hl
        ld c,1
; show: B = first pattern, C = columns, HL -> height, width
show:   ld (v_cols),bc
        ld a,(ix+4)
        sub (hl)
        add a,32
        ld (v_y),a              ; the outline's line above the picture
        inc hl
        ld e,(hl)               ; width of the ink
        inc hl
        push hl
        push de
        inc hl
        inc hl
        ld e,(hl)               ; this picture's own time
        inc hl
        ld d,(hl)
        ld hl,(v_corr)
        add hl,de
        ld (v_corr),hl
        pop de
        pop hl
        ld b,(hl)               ; where it starts in the picture
        ld a,31
        bit 3,d
        jr z,.x
        inc hl
        ld b,(hl)               ; and in the mirrored one
        ld a,e                  ; the ink is at the other end of the mirrored pattern
        add a,17
        dec c
        jr z,.x
        sub 16
.x:     ld l,(ix+5)
        ld h,0
        add hl,a
        ld a,b
        add hl,a
        ld d,a
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(v_spr)
        out (c),a
        call figure
        ld a,d
        add a,(ix+5)
        jr c,sh_wrap
        dec e
        add a,e
neg_wrap:
        jr nc,sh_off
sh_wrap:
        push hl
        ld hl,(v_corr)
        ld bc,WRAPT
        add hl,bc
        ld (v_corr),hl
        pop hl
        dec h                   ; past the right edge: the game goes on at the left one, on the same line
        call figure
        jr sh_ok
sh_off: ld a,(v_cnt)
        srl a
        call hide
sh_ok:  call payback
        or a
out:    pop hl
        pop de
        pop bc                  ; the caller's: the plotters leave C alone
        ld a,(v_r)
        ld sp,(v_sp)
        ret
unknown:
        ld hl,(v_flag)
        ld (hl),0
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(v_spr)
        out (c),a
        ld a,(v_cnt)
        call hide
        scf
        jr out
; payback: the hook's time is taken out of the plotter's copy: rows whose work nothing uses are left out, and a wait makes up
; the rest. What the copy starts with goes into the registers `out` gives back; v_r counts the fetches left out
payback:
        ld hl,(v_pic)
        ld b,(hl)               ; rows
        inc hl
        ld a,(hl)
        ld (iy+66),a
        ld e,a
        inc hl
        ld (HSTACK-4),hl
        ld a,(v_cnt)
        cp 8
        ld a,(v_a2)
        jr nz,.s
        ld hl,PAYBIG
        and 8
        jr z,.t
        ld hl,PAYBIG+(BIGN+1)*4
        jr .t
.s:     ld hl,PAYSML
        and 8
        jr z,.t
        ld hl,PAYSML+(SMALLN+1)*4
.t:     push hl
        ld d,0
        ld a,e
        dec a
        add a,(ix+5)
        jr c,.none              ; past the edge: the rows take another time
        ld a,e
        dec a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(ix+5)
        and 7
        or e
        ld e,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld a,(hl)
        cp b
        jr c,.go
.none:  ld de,BIGN*4
        ld a,(v_cnt)
        cp 8
        jr z,.n
        ld de,SMALLN*4
.n:     pop hl
        push hl
        add hl,de
.go:    pop de
        ld c,(hl)               ; rows left out
        inc hl
        ld a,b
        sub c
        ld (HSTACK-1),a
        ld a,(ix+5)
        ld (HSTACK-5),a
        ld a,(ix+4)
        sub c
        ld (HSTACK-6),a
        ld de,(HSTACK-4)
        ld a,(v_cnt)
        cp 8
        ld a,c
        jr nz,.b
        add a,a
.b:     add de,a
        ld (HSTACK-4),de
        ld e,(hl)               ; the wait
        inc hl
        ld d,(hl)
        inc hl
        ld a,(v_r)
        ld b,a
        add a,(hl)
        xor b
        and 0x7F
        xor b
        ld (v_r),a
        ld hl,(v_debt)          ; what the hooks before this one still owe
        ld bc,(v_corr)          ; and what this one took beyond the table's figure
        add hl,bc
        ex de,hl
        or a
        sbc hl,de
        bit 7,h
        jr nz,.o
        ld de,-23               ; T of one turn
.w:     add hl,de
        jr c,.w
.o:     ex de,hl                ; less than nothing left: owed to the next draw
        ld hl,0
        or a
        sbc hl,de
        ld (v_debt),hl
        ret
; OWE t: t T more to be paid back
        MACRO OWE t
        push hl
        ld hl,(v_debt)
        ld bc,t
        add hl,bc
        ld (v_debt),hl
        pop hl
        ENDM
; h_top: records not drawn since the last call, and drops and oil the game has just taken away: sprites off
h_top:  ENTER 6
        ld hl,recs
        ld e,NREC
ht_l:   ld c,(hl)
        inc hl
        ld b,(hl)               ; the record
        inc hl
        ld d,(hl)               ; its first sprite
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        or a
        jr z,ht_n
        dec (hl)
        jr z,ht_off
        ld a,d
        cp FIRSTBIG
        jr nc,ht_big
        ld a,(bc)               ; a drop or a spill: 0 = none. A caught drop is taken away after its draw
        or a
        jr nz,ht_small
        ld (hl),a
ht_off: ld bc,HW_PORT_SPRITE_SLOT
        out (c),d
        dec hl
        ld a,(hl)
neg_top:
        call hide
        inc hl
        OWE 277
        ld a,d
        cp FIRSTBIG
        jr c,ht_n
        OWE 434
        jr ht_n
ht_small:
        OWE 140
        jr ht_n
ht_big: OWE 110
ht_n:   inc hl
        inc hl
        inc hl
        dec e
        jp nz,ht_l
        ld de,TOPDEBT
owe:    ld hl,(v_debt)
        add hl,de
        ld (v_debt),hl
        jp out
; h_end: the pass ends in the middle of the oil: a drop or splash not drawn in it and oil that is gone (state 0) go off;
; every other figure still stands on the original's screen
h_end:  ENTER 6
        ld hl,recs
        ld e,NREC
he_l:   ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        ld a,d
        cp FIRSTBIG
        jr nc,he_n
        ld a,(hl)
        or a
        jr z,he_n
        dec a
        jr nz,he_s              ; drawn in this pass
        ld a,d
        or a
        jr z,he_off             ; the drop
        cp SPLASH
        jr z,he_off
he_s:   ld a,(bc)
        or a
        jr nz,he_n
he_off: ld (hl),0
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),d
        dec hl
        ld a,(hl)
neg_end:
        call hide
        inc hl
he_n:   inc hl
        inc hl
        inc hl
        dec e
        jr nz,he_l
        jp out
; sprites_off: every sprite off
sprites_off:
        ENTER 6
        ld hl,recs+5
        ld b,NREC
.l:     ld (hl),0
        add hl,8
        djnz .l
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,NSPR
neg_off:
        call hide
        ld de,OFFDEBT
        jp owe
; hide: the next A sprites off (B lost)
hide:   ld b,a
        xor a
.h:     out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .h
        ret
; find: IX = record -> its first sprite, their number and its palette offset; carry: none of ours. Keeps D
find:   ld hl,recs
        ld b,NREC
.l:     ld a,(hl)
        inc hl
        cp ixl
        jr nz,.n
        ld a,(hl)
        cp ixh
        jr z,.y
.n:     add hl,7
        djnz .l
        scf
        ret
.y:     inc hl
        ld a,(hl)
        ld (v_spr),a
        inc hl
        ld a,(hl)
        or d
        ld (v_a2),a
        inc hl
        ld a,(hl)
        ld (v_cnt),a
        inc hl
        ld (hl),2
        ld (v_flag),hl
        inc hl
        ld a,(hl)               ; the time of the search
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_corr),hl
        or a
        ret
; figure: the figure's sprites at HL = x of its first column; keeps HL, E
figure: push de
        push hl
        ld bc,(v_cols)          ; B = pattern, C = columns
        dec c
        jr z,.one
        ld a,(v_a2)
        and 8
        jr z,.two
        inc b                   ; mirrored: the second column comes first
        call col
        add hl,16
        dec b
        jr .last
.two:   call col
        add hl,16
        inc b
.last:  call col
.e:     pop hl
        pop de
        ret
.one:   call col
        ld a,(v_cnt)
        cp 8                    ; a wide record: its second column is not used
        jr c,.e
        ld a,2
        call hide
        jr .e
; col: one column of the figure at x = HL, first pattern B: two sprites, or one for an 8-pixel record. Keeps HL, BC
col:    push bc
        ld a,(v_y)
        ld c,a
        call sprite
        ld a,(v_cnt)
        cp 8
        jr c,.e
        ld a,(v_cols)
        add a,b
        ld b,a
        ld a,c
        add a,16
        ld c,a
        call sprite
.e:     pop bc
        ret
sprite: ld a,l
        out (ATTRP),a
        ld a,c
        out (ATTRP),a
        ld a,(v_a2)
        or h
        out (ATTRP),a
        ld a,b
        srl a
        or 0xC0
neg_show:
        out (ATTRP),a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        out (ATTRP),a
        ret

; a record: address, first sprite, palette offset, sprites, 2 drawn since the last pass / 1 not yet / 0 not shown, T.
; A higher sprite is in front: the drop, the oil and the splash, the player, the can, the Arabs.
        MACRO REC line,addr,first,pal,count
        dw addr
        db first,pal,count,0
        dw line*62              ; T of the search
        ENDM
recs:   REC 0,SITE_LOCAL_RECORD_DROP,0,0x40,2
        REC 1,SITE_LOCAL_RECORD_OIL,2,0x50,2
        REC 2,SITE_LOCAL_RECORD_OIL+9,4,0x50,2
        REC 3,SITE_LOCAL_RECORD_OIL+18,6,0x50,2
        REC 4,SITE_LOCAL_RECORD_OIL+27,8,0x50,2
        REC 5,SITE_LOCAL_RECORD_OIL+36,10,0x50,2
        REC 6,SITE_LOCAL_RECORD_OIL+45,12,0x50,2
        REC 7,SITE_LOCAL_RECORD_OIL+54,14,0x50,2
        REC 8,SITE_LOCAL_RECORD_OIL+63,16,0x50,2
        REC 9,SITE_LOCAL_RECORD_OIL+72,18,0x40,2
        REC 10,SITE_LOCAL_RECORD_PLAYER,20,0x00,8
        REC 11,SITE_LOCAL_RECORD_CAN,28,PALCAN,2
        REC 12,SITE_LOCAL_RECORD_ARABS,30,0x10,8
        REC 13,SITE_LOCAL_RECORD_ARABS+11,38,0x10,8
        REC 14,SITE_LOCAL_RECORD_ARABS+22,46,0x10,8
v_cols: db 0
v_pat:  db 0
v_y:    db 0
v_a2:   db 0
v_spr:  db 0
v_cnt:  db 0
v_flag: dw 0
v_sp:   dw 0
v_pic:  dw 0
v_debt: dw 0
v_corr: dw 0
v_r:    db 0
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
        db SITE_IRQ_HANDLER>>8  ; the byte the game has here: the second one of its interrupt's jump address
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; 16 entries a figure type: 1 the ink, 2 the black inside it, 3 the outline, 4-15 for paint
        ld b,6*16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        xor a
        out (c),a
        ld d,PATPAGE
.p:     ld a,d
        nextreg HW_NR_MMU0+5,a
        ld hl,WINDOW
        ld bc,PATP
        ld a,32                 ; 8K: 64 4-bit patterns
.u:     otir
        dec a
        jr nz,.u
        inc d
        ld a,d
        cp PATPAGE+2
        jr nz,.p
        nextreg HW_NR_MMU0+5,SLOT5
        nextreg 0x1C,2          ; the sprite clip window from its first value: the whole picture
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA, a higher number in front
        ret
colours: ds 6*16                ; RRRGGGBB: the engine's palette() (COLOURS)
setup_end:

        SAVEBIN "turmoil_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "turmoil_page.bin",WINDOW,page_end-WINDOW
        SAVEBIN "turmoil_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

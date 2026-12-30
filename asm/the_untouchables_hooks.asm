; The Untouchables (Ocean 1989, 128K): the figures of its five parts as 4-bit hardware sprites over the game's own copied view.
; Engine nexclash/the_untouchables.py, facts games/the_untouchables.md, addresses docs/sites/the_untouchables.json.
; Where the hooks stand: the game writes port 0x7FFD in the middle of every pass, which puts the ROM back into slots 0 and 1.
; So all code is in the alternate ROM image that is in force then (image 1: bit 4 of every value the game writes is set), and
; nothing here is changed at run time. Each part has a RAM page of its own (its picture list, the sprite list, the work bytes,
; a stack), mapped at slot 2 only while a hook runs, with interrupts off; an interrupt that fell due is taken at the hook's end.
; Time: a hook gives back what the drawer it replaces took (counted: lines, bytes, character and third crossings), measured on
; the beam, less what the hook itself and the sprite list took. IY is never used but for the 0 the drawers leave in its low half.
        DEVICE ZXSPECTRUMNEXT
CODE_ORG EQU 0x2000                             ; not-address: slot 1, the alternate ROM image
PG_PART EQU 48                                  ; not-address: 8K pages of parts 1-5, at slot 2 while a hook runs
PG_PIC  EQU 24                                  ; not-address: the patterns, 64 a page, at slot 3
PG_TAPE EQU 54                                  ; not-address: the five parts of the tape, four pages each, as they lie at 0x8000
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup
FREE    EQU 0x4000                              ; not-address: slot 2, a part's page
WIN     EQU 0x6000                              ; not-address: slot 3, a page of patterns
BIAS    EQU 88                                  ; not-address: line 0 of the view in the biased lines used here
HALFLINE EQU 114                                ; not-address: half of a line's 228 T

; ---- a part's page
v_r     EQU FREE
v_spd   EQU FREE+4
v_sp    EQU FREE+5
v_late  EQU FREE+7
v_iff   EQU FREE+9
v_a     EQU FREE+10
v_owed  EQU FREE+11                             ; T/2 still to give back, signed
v_from  EQU FREE+13                             ; the beam's line at the last look
v_hl    EQU FREE+15
v_de    EQU FREE+17
v_bc    EQU FREE+19
v_base  EQU FREE+21                             ; the picture
v_ptr   EQU FREE+23                             ; its first line that is drawn
v_buf   EQU FREE+25                             ; the buffer address
v_rows  EQU FREE+27
v_n     EQU FREE+28                             ; columns drawn
v_skip  EQU FREE+29                             ; columns left out before them
v_flags EQU FREE+30                             ; bit 3 mirrored, bit 2 upside down (as in the attribute byte)
v_line  EQU FREE+31                             ; the buffer line of the first row
v_col   EQU FREE+32
v_lo    EQU FREE+33                             ; biased: first line shown
v_hi    EQU FREE+34                             ; the line behind the last one
v_top   EQU FREE+35                             ; the first tile's line
v_pal   EQU FREE+36
v_tc    EQU FREE+37
v_tr    EQU FREE+38
v_tile  EQU FREE+39                             ; the tile list
v_t0    EQU FREE+41
v_ty    EQU FREE+42
v_tx    EQU FREE+43
v_rl    EQU FREE+44                             ; the row's lines shown, first and behind the last
v_rh    EQU FREE+45
v_ll    EQU FREE+46                             ; left half: first line, line behind; right half
v_lh    EQU FREE+47
v_hr    EQU FREE+48
v_hh    EQU FREE+49
v_sc    EQU FREE+50
v_pid   EQU FREE+51
v_port  EQU FREE+53                             ; the portrait's first column, 0xFF none
v_side  EQU FREE+54                             ; lines of this tile row under it
v_pass  EQU FREE+55
v_hand  EQU FREE+56
v_count EQU FREE+57                             ; sprites in the list
v_shown EQU FREE+58
v_lp    EQU FREE+59
v_short EQU FREE+61                             ; sprites or patterns that found no room (never, in the whole recording)
v_coef  EQU FREE+62
v_rsum  EQU FREE+64
v_unk   EQU FREE+65                             ; draws of an unlisted picture (left to the game)
v_slotlo EQU FREE+0x100
v_slothi EQU FREE+0x180
v_stamp EQU FREE+0x200
v_cut   EQU FREE+0x280
v_list  EQU FREE+0x300                          ; not-address: a place in the page of variables
v_slotof EQU FREE+0x600                         ; pattern -> slot, 0xFF none
v_stack EQU FREE+0x900
v_ix    EQU FREE+66
v_keep  EQU FREE+70                             ; T/2 not waited for: the bullets drawn behind the men need them (part 1)
v_cr    EQU FREE+69                             ; the lines that may end in a crossing
v_wrap  EQU FREE+68                             ; drawn upwards: the first tile lies more than 255 biased lines down
t_pics  EQU FREE+0x900                          ; +0 pictures, +1 first pattern page, +2 the view's width, +3 the line behind its last one, biased; then 9 bytes each
PICLEN  EQU 9                                   ; address, columns, lines, palette, tile columns, tile rows, tile list

HLIB_V_R EQU v_r
HLIB_V_LATE EQU v_late
        DEFINE HLIB_IFF_FIXED_R
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

        ORG CODE_ORG
; R: interrupts off: every hook turns them off (or finds them off) before HLIB_R_IN and on only after R is set, at its exit
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_late.asm"

; ================= in and out =================
        MACRO IN_ON part                        ; a drawer called with interrupts on (A and F are dead there)
        ld a,i                                  ; the state read twice (lib/hlib_iff.asm), six M1 either way; interrupts off only
        jp po,$+7                               ; behind the speed, so that none falls between here and the look at the beam
        nop
        jp $+5
        ld a,i
        push af
        push bc
        ld bc,0x243B                            ; not-address: NextReg port
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        di
        nextreg 0x52,PG_PART+part-1
        ld (v_spd),a
        HLIB_R_IN
        call hlib_late_mark
        pop bc
        pop af
        ld (v_sp),sp
        ld sp,v_stack
        push af
        call enter_on
        ENDM
        MACRO IN_OFF part                       ; interrupts off, SP is no stack; every register is kept
        nextreg 0x52,PG_PART+part-1
        ld (v_sp),sp
        ld sp,v_stack
        HLIB_R_IN
        call enter_off
        ENDM

enter_on:
        ld (v_hl),hl
        ld (v_de),de
        ld (v_bc),bc
        pop hl
        pop af
        push hl
        ld a,0
        jp po,.off
        inc a
.off:   ld (v_iff),a
        push ix
        pop hl
        ld (v_ix),hl
        jr enter_go.fast
enter_off:
        ld (v_a),a
        ld (v_hl),hl
        ld (v_de),de
        ld (v_bc),bc
        push af
        pop bc
        xor a
        ld (v_iff),a
        push ix
        pop hl
        ld (v_ix),hl
enter_go:
        HLIB_SPEED_IN_ABC v_spd
.fast:  call beam
        ld (v_from),hl
        ld hl,(v_hl)
        ld de,(v_de)
        ret

; the way out: B = R's fixed part, A = the original's R count; registers of the drawer's end are dead (games/the_untouchables.md, "Exits")
leave:                                          ; -> v_r+1 set, speed and IX back; A = interrupts on?
        call hlib_r_set
        nextreg 0x53,11
        ld ix,(v_ix)
        HLIB_SPEED_OUT_A v_spd
        ret
leave_on:                                       ; the same, the speed left to the caller
        call hlib_r_set
        nextreg 0x53,11
        ld ix,(v_ix)
        ret
        MACRO OUT_OFF exit
        call settle
        ld a,(v_rsum)
        add a,-R_OFF & 127
        call leave
        ld a,(v_r+1)
        ld r,a
        ld sp,(v_sp)
        nextreg 0x52,10
        jp exit
        ENDM
        MACRO OUT_ON exit                       ; IYl = 0 and F as the drawer's last DEC IYl leaves them (0xC7B6's caller reads F)
        call settle
        ld a,(v_iff)
        or a
        jr z,.off
        call hlib_late_due
        jr c,.late
        ld a,(v_rsum)
        add a,-R_ON & 127
        call leave_on
        ld a,(v_r+1)
        ld r,a
        ld a,(v_spd)
        ld sp,(v_sp)
        nextreg 0x52,10
        nextreg 0x07,a
        ld iyl,1
        xor a
        dec iyl
        ei
        jp exit
.off:   ld a,(v_rsum)
        add a,-R_ON & 127
        call leave_on
        ld a,(v_r+1)
        ld r,a
        ld a,(v_spd)
        ld sp,(v_sp)
        nextreg 0x52,10
        nextreg 0x07,a
        ld iyl,1
        xor a
        dec iyl
        nop
        jp exit
.late:  ld a,(v_rsum)
        add a,-R_LATE & 127
        call leave_on
        ld a,(v_r+1)
        ld r,a
        ld a,(v_spd)
        ld sp,(v_sp)
        nextreg 0x52,10
        nextreg 0x07,a
        ld hl,exit
        push hl
        ld iyl,1
        xor a
        dec iyl
        jp hlib_late_take
        ENDM
R_OFF   EQU 14                                  ; not-address: M1 cycles from the site in and out again
R_ON    EQU 39                                  ; not-address: the same, interrupts on when called
R_LATE  EQU 52                                  ; not-address: the same, an interrupt taken late

; an unlisted picture is the game's to draw: everything as it came, the three bytes under the JP done here, on behind them
        MACRO GIVE_BACK fetched
        ld hl,v_unk
        inc (hl)
        xor a
        ld (v_rsum),a
        call settle_only
        ld a,-(fetched) & 127
        call leave
        ld hl,(v_hl)
        ld de,(v_de)
        ld bc,(v_bc)
        ld a,(v_iff)
        or a
        ld a,(v_r+1)
        ld r,a
        ld a,(v_a)
        ld sp,(v_sp)
        nextreg 0x52,10
        ENDM
R_BACK  EQU 16                                  ; not-address: M1 cycles of a drawer given back
R_BACKM EQU 52                                  ; not-address: the same, a man of parts 3 to 5
R_BACKI EQU 34                                  ; not-address: the same, facing left
        MACRO GIVE_MAN entry,exit,hook          ; its line loop comes back into the three bytes: they are the game's own while it runs
        GIVE_BACK R_BACKM
        push af
        push hl
        ld hl,0x7DEB                            ; not-address: EX DE,HL / LD A,L
        ld (entry),hl
        ld a,0xC6                               ; not-address: ADD A,n
        ld (entry+2),a
        pop hl
        pop af
        jr z,.off
        ei
        jr .di
.off:   nop
        nop
.di:    call entry
        push af
        push hl
        ld a,0xC3                               ; not-address: JP
        ld (entry),a
        ld hl,hook
        ld (entry+1),hl
        pop hl
        pop af
        jp exit
        ENDM
        MACRO GIVE_MIRROR entry,page
        GIVE_BACK R_BACKI
        jr z,.off
        ei
        jr .di
.off:   nop
        nop
.di:    ex de,hl
        ld b,page
        jp entry+3
        ENDM

; ================= the time =================
beam:                                           ; HL = the beam's line, AF and BC lost
        ld bc,0x243B                            ; not-address: NextReg port
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

passed:                                         ; v_owed less the lines since the last look; DE = v_owed after it; Z = none
        call beam
        ld de,(v_from)
        ld (v_from),hl
        or a
        sbc hl,de
        jr nc,.up
        ld de,311                               ; not-address: lines a frame
        add hl,de
.up:    ld a,h
        or a
        jr z,.few
        ld l,255
.few:   ld a,l
        or a
        ld de,(v_owed)
        ret z
        ld h,l
        ld l,HALFLINE
        ex de,hl
        mul d,e
        or a
        sbc hl,de
        jp po,.fit
        ld hl,-16000                            ; not-address: a floor for T owed the other way
.fit:   ld (v_owed),hl
        ex de,hl
        ld a,1
        or a
        ret

settle_only:                                    ; the hook's own time is owed the other way
        call passed
        ld a,d
        cp 0xE0
        ret nc
        or a
        ret p
        ld de,-8000                             ; not-address: never more than 16,000 T are owed
        ld (v_owed),de
        ret

settle:                                         ; give the drawer's time back: wait line by line until less than one is owed
        call settle_only
.neg_wait:
        ld hl,(v_owed)
        ld de,(v_keep)
        or a
        sbc hl,de
        ex de,hl
        bit 7,d
        ret nz
        ld a,d
        or a
        jr nz,.w
        ld a,e
        cp HALFLINE
        ret c
.w:     ld hl,0x3000                            ; not-address: looks at a beam that stands still, then on
.p:     push hl
        call passed
        pop hl
        jr nz,.neg_wait
        dec hl
        ld a,h
        or l
        jr nz,.p
        ld (v_owed),hl
        ret

; what a drawer took. IX = its record: T a line, T a byte, T fixed (signed), T a character crossing, T a third crossing; the same for R
; (bits 6:0; fixed first). Lines and bytes: v_rows, v_n; first line v_line; flags bit 2 = upwards.
cost_1: ld a,(v_rows)                           ; part 1's drawer steps on behind its last line too
        jr cost.on
cost:   ld a,(v_rows)
        dec a
.on:    ld (v_cr),a
        ld a,(v_flags)
        ld b,a
        ld a,(v_line)
        bit 2,b
        jr z,.down
        cpl
.down:  ld l,a
        and 7
        ld h,a
        ld a,(v_cr)
        add a,h
        rrca
        rrca
        rrca
        and 0x1F
        ld c,a                                  ; C = character crossings
        ld a,l
        and 63                                  ; not-address: lines of a third
        ld h,a
        ld a,(v_cr)
        add a,h
        rlca
        rlca
        and 3
        ld b,a                                  ; B = third crossings
        ld a,(v_rows)
        ld d,a
        ld a,(v_n)
        ld e,a
        mul d,e
        push de                                 ; bytes
        ld d,e                                  ; R of the bytes
        ld e,(ix+7)
        mul d,e
        ld l,e
        ld a,(v_rows)
        ld d,a
        ld e,(ix+6)
        mul d,e
        ld a,l
        add a,e
        ld l,a
        ld d,c
        ld e,(ix+8)
        mul d,e
        ld a,l
        add a,e
        ld l,a
        ld d,b
        ld e,(ix+9)
        mul d,e
        ld a,l
        add a,e
        add a,(ix+5)
        ld (v_rsum),a
        pop de                                  ; T of the bytes: DE * (ix+1), below 65536
        ld a,d
        push af
        ld d,(ix+1)
        mul d,e
        ex de,hl
        pop af
        ld d,a
        ld e,(ix+1)
        mul d,e
        ld a,h
        add a,e
        ld h,a
        ld a,(v_rows)
        ld d,a
        ld e,(ix+0)
        mul d,e
        add hl,de
        ld d,c
        ld e,(ix+3)
        mul d,e
        add hl,de
        ld d,b
        ld e,(ix+4)
        mul d,e
        add hl,de
        ld a,(ix+2)
        ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
owe:                                            ; HL = T: owed, halved
        srl h
        rr l
        ld de,(v_owed)
        or a
        adc hl,de
        jp pe,.big
        ld de,-OVER/2
        ld a,(v_iff)
        or a
        jr z,.off
        ld de,-(OVER+120)/2                     ; not-address: T of the longer way in and out
.off:   add hl,de
        ld (v_owed),hl
        ret
.big:   ld hl,0x7F00                            ; not-address: the most that is ever owed
        ld (v_owed),hl
        ret
OVER    EQU 420                                 ; not-address: T of a hook outside the beam's two looks

;            line byte fixed char third | R fixed, line, byte, char, third
c_rec2: DB   71, 36,   2, 40, 25,           0, 11,  6,  7, 4
c_plain: DB 135, 42, -16, 40, 25,         125, 24,  7,  7, 4
c_mirr: DB  135, 78,   2, 40, 25,           0, 24, 13,  7, 4
c_plain4: DB 135, 42, -16, 25, 0,         125, 24,  7,  4, 0
c_mirr4: DB 135, 78,   2, 25, 0,            0, 24, 13,  4, 0
c_one3: DB   29, 40,  84, 37, 10,          11,  3,  7,  7, 3
c_one4: DB   29, 40,  94, 37, 10,          12,  3,  7,  7, 3
c_onem3: DB  43, 62, 113, 37, 10,          16,  6, 11,  7, 3
c_onem4: DB  43, 62, 117, 37, 10,          17,  6, 11,  7, 3
c_shot1: DB  69,  0,   5, 37, 10,           1, 10,  0,  7, 3
c_two2: DB  108,  0, -15, 40, 25,         125, 18,  0,  7, 4
c_two3: DB  108,  0, -14, 40, 25,         126, 18,  0,  7, 4
c_two5: DB  108,  0, -18, 40, 25,         125, 18,  0,  7, 4

; ================= a figure =================
; v_base, v_ptr, v_buf, v_rows, v_n, v_skip, v_flags filled in. CF: a picture the build does not hold
place:                                          ; v_buf -> v_line, v_col; A = 0 for the screen's order of lines, else 32 bytes a line
        ld hl,(v_buf)
        or a
        jr nz,.line
        ld a,l
        and 31
        ld (v_col),a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,h
        and 7
        or c
        ld c,a
        ld a,l
        rrca
        rrca
        and 0x38
        or c
        ld (v_line),a
        ret
.line:  ld a,l
        and 31
        ld (v_col),a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        ld (v_line),a
        ret

figure:                                         ; B = lines the view has been shifted by (part 4)
        ld a,(v_rows)
        ld c,a
        ld a,(v_n)
        dec a
        jr nz,.real
        dec c
        jr nz,.real
        or a
        ret                                     ; one line of one byte: the game's own "nothing" (NC)
.real:  push bc
        ld hl,(v_base)
        ld ix,t_pics+4
        ld a,(t_pics)
        ld b,a
        ld de,PICLEN
.find:  ld a,(ix+0)
        cp l
        jr nz,.no
        ld a,(ix+1)
        cp h
        jr z,.got
.no:    add ix,de
        djnz .find
        pop bc
        scf
        ret
.got:   ex de,hl                                ; lines of the picture above the first one drawn
        ld hl,(v_ptr)
        or a
        sbc hl,de
        ld a,(ix+2)
        add a,a
        ld e,a
        ld d,0
        ld a,-1
.above: inc a
        or a
        sbc hl,de
        jr nc,.above
        ld c,a                                  ; C = lines left out above
        pop de
        ld a,(v_line)
        sub d
        add a,BIAS
        ld b,a                                  ; B = biased line of the first row
        ld a,(v_flags)
        bit 2,a
        jr nz,.up
        ld a,(v_rows)
        add a,b
        ld d,a                                  ; D = behind the last row
        ld a,b
        sub c
        ld (v_top),a
        ld e,b                                  ; E = first row
        ld c,a
        ld a,(ix+3)
        add a,c
        jr c,.whole                             ; the picture's end lies past every line
        cp d
        jr nz,.first
.whole: ld d,0xFF
.first: ld a,c
        cp e
        jr nz,.rows
        ld e,0
        jr .rows
.up:    ld d,b
        inc d                                   ; drawn upwards: the first row is the lowest
        ld a,(v_rows)
        ld e,a
        ld a,d
        sub e
        ld e,a                                  ; E = the highest row
        xor a
        ld (v_wrap),a
        ld a,b
        add a,c
        ld c,a                                  ; C = the picture's first line, whole
        sbc a,a
        ld b,a
        ld a,c
        sub 15                                  ; a tile's last line above it
        ld (v_top),a
        jr c,.near
        ld a,b
        ld (v_wrap),a
.near:
        ld a,c
        inc a
        cp d
        jr nz,.upper
        ld d,0xFF
.upper: ld a,c
        sub (ix+3)
        inc a
        cp e
        jr nz,.rows
        ld e,0
.rows:  ld a,d                                  ; at the view's own edges the sprites' window cuts
        ld hl,t_pics+3
        cp (hl)
        jr c,.r1
        ld d,0xFF
.r1:    ld a,e
        cp BIAS+1
        jr nc,.r2
        ld e,0
.r2:    ld a,e
        ld (v_lo),a
        ld a,d
        ld (v_hi),a
        ld a,(ix+4)
        ld (v_pal),a
        ld a,(ix+5)
        ld (v_tc),a
        ld a,(ix+6)
        ld (v_tr),a
        ld l,(ix+7)
        ld h,(ix+8)
        ld (v_tile),hl
        ld a,(v_top)
        ld (v_t0),a

.row:   ld a,(v_t0)                             ; ---- a row of tiles
        ld hl,t_pics+3
        cp (hl)
        jp nc,.next
        cp BIAS-15
        jp c,.next
        ld c,a
        ld a,(v_lo)
        sub c
        jr nc,.lo
        xor a
.lo:    ld (v_rl),a
        ld b,a
        ld a,(v_hi)
        sub c
        jp c,.next
        cp 16
        jr c,.hi
        ld a,16
.hi:    ld (v_rh),a
        ld e,a
        ld a,b
        cp e
        jp nc,.next
        ld a,BIAS+56                            ; not-address: the portrait's lines
        sub c
        jr nc,.po
        xor a
.po:    cp 16
        jr c,.p2
        ld a,16
.p2:    ld (v_side),a
        xor a
        ld (v_tx),a
.tile:  ld hl,(v_tile)
        ld a,(v_tx)
        add a,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        inc a
        jp z,.right                             ; nothing drawn in it
        ld (v_pid),de
        ld a,(v_tx)                             ; the tile's left column on the screen
        add a,a
        ld c,a                                  ; C = its first column in the picture
        ld a,(v_flags)
        bit 3,a
        jr nz,.mir
        ld a,(v_skip)
        ld b,a
        ld a,(v_col)
        sub b
        add a,c
        jr .sc
.mir:   ld a,(v_skip)
        ld b,a
        ld a,(v_col)
        add a,b
        ld b,a
        ld a,(v_n)
        add a,b
        sub c
        sub 2
.sc:    ld (v_sc),a
        ld a,c
        call .half
        ld (v_ll),de
        inc c
        ld a,c
        call .half
        ld (v_hr),de
        ld a,(v_port)                           ; ---- under the portrait?
        inc a
        jr z,.free
        ld a,(v_flags)
        and 8
        rrca
        rrca
        rrca
        ld b,a                                  ; mirrored: the pattern's left half stands right
        ld a,(v_sc)
        add a,b
        ld hl,v_ll
        call .under
        ld a,(v_sc)
        inc a
        sub b
        ld hl,v_hr
        call .under
.free:  ld hl,(v_ll)                            ; ---- all of it, some, none
        ld de,(v_hr)
        ld a,l
        or e
        jr nz,.part
        ld a,h
        and d
        cp 16
        jr nz,.part
        ld de,(v_pid)
        call whole
        jr .put
.part:  ld a,l
        cp h
        jr c,.some
        ld a,e
        cp d
        jp nc,.right
.some:  call cut
.put:   jp c,.right                             ; no slot free (counted)
        ld b,a                                  ; B = slot
        ld a,(v_count)
        cp 128
        jr nc,.full
        inc a
        ld (v_count),a
        ld hl,(v_lp)
        ld a,(v_sc)
        add a,4                                 ; the sprites' frame: 32 dots
        ld d,a
        ld e,8
        mul d,e
        ld (hl),e
        inc hl
        ld a,(v_t0)
        sub BIAS-40                             ; not-address: line 0 of the view = sprite line 40
        ld (hl),a
        inc hl
        ld a,(v_flags)
        or d
        ld d,a
        ld a,(v_pal)
        or d
        ld (hl),a
        inc hl
        ld a,b
        srl a
        ld c,0x80                               ; not-address: 4 bits a dot
        jr nc,.even
        ld c,0xC0                               ; not-address: the slot's second half
.even:  or 0xC0                                 ; not-address: shown, five bytes
        ld (hl),a
        inc hl
        ld (hl),c
        inc hl
        ld (v_lp),hl
        jr .right
.full:  ld hl,v_short
        inc (hl)
.right: ld a,(v_tx)
        inc a
        ld (v_tx),a
        ld hl,v_tc
        cp (hl)
        jp c,.tile
.next:  ld a,(v_tc)                             ; ---- the next row of tiles
        add a,a
        ld hl,(v_tile)
        add hl,a
        ld (v_tile),hl
        ld a,(v_flags)
        and 4
        ld a,(v_t0)
        jr nz,.upw
        add a,16
        jr c,.done
        jr .t0
.upw:   sub 16
        jr nc,.t0
        ld hl,v_wrap
        bit 0,(hl)
        jr z,.done
        ld (hl),0
.t0:    ld (v_t0),a
        ld hl,v_tr
        dec (hl)
        jp nz,.row
.done:  or a
        ret

.half:                                          ; A = a column of the picture -> E, D = its lines shown in this tile row
        ld de,(v_rl)
        cp (ix+2)
        ret nc                                  ; past the picture: empty anyhow
        ld de,0
        ld hl,v_skip
        sub (hl)
        ret c
        ld hl,v_n
        cp (hl)
        ret nc
        ld de,(v_rl)
        ret
.under:                                         ; A = a screen column, HL -> its first line, line behind
        push hl
        ld hl,v_port
        sub (hl)
        pop hl
        ret c
        cp 7                                    ; not-address: the portrait's columns
        ret nc
        ld a,(v_side)
        cp (hl)
        ret c
        ld (hl),a
        ret

; ---- patterns: 128 places, each remembers its pattern and the pass that used it last
whole:                                          ; DE = pattern -> A = its place, loaded if need be. CF: none free
        ld hl,v_slotof
        add hl,de
        ld a,(hl)
        inc a
        jr z,.load
        dec a
.mine:  ld hl,v_stamp
        add hl,a
        push af
        ld a,(v_pass)
        ld (hl),a
        pop af
        or a
        ret
.load:  push hl
        push de
        call room
        pop de
        pop hl
        ret c
        ld (hl),a
        ld hl,v_slotlo
        add hl,a
        ld (hl),e
        set 7,l                                 ; v_slothi
        ld (hl),d
        push af
        call source
        call send
        pop af
        jr .mine

room:                                           ; A = a place neither this pass nor the one on show uses. CF: none
        ld b,128
        ld a,(v_pass)
        ld c,a
.l:     ld a,(v_hand)
        inc a
        and 127
        ld (v_hand),a
        ld hl,v_stamp
        add hl,a
        ld a,(hl)
        cp c
        jr z,.used
        inc a
        cp c
        jr z,.used
        ld (hl),c
        ld a,(v_hand)
        ld hl,v_slotlo                          ; the pattern that stood there is gone
        add hl,a
        ld e,(hl)
        set 7,l
        ld d,(hl)
        ld (hl),0xFF
        inc d
        jr z,.bare
        dec d
        ld hl,v_slotof
        add hl,de
        ld (hl),0xFF
.bare:  ld a,(v_hand)
        ld bc,HW_PORT_SPRITE_SLOT
        srl a
        jr nc,.first
        or 0x80                                 ; not-address: the slot's second half
.first: out (c),a
        ld a,(v_hand)
        or a
        ret
.used:  djnz .l
        ld hl,v_short
        inc (hl)
        scf
        ret

source:                                         ; DE = pattern -> HL = its bytes, its page at slot 3
        ld a,e
        rlca
        rlca
        and 3
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        ld l,a
        ld a,(t_pics+1)
        add a,l
        nextreg 0x53,a
        ld a,e
        and 63                                  ; not-address: patterns a page
        ld d,a
        ld e,128
        mul d,e
        ld hl,WIN
        add hl,de
        ret
send:   ld bc,0x005B                            ; not-address: the pattern port
        DUP 128
        outi
        EDUP
        ret

cut:                                            ; part of a pattern: made in v_cut, never kept. -> A, CF as `whole`
        ld de,(v_pid)
        call source
        ld de,v_cut
        ld bc,128
        ldir
        ld a,(v_flags)                          ; upside down: the lines count from below
        bit 2,a
        jr z,.up
        ld hl,(v_ll)
        call .turn
        ld (v_ll),hl
        ld hl,(v_hr)
        call .turn
        ld (v_hr),hl
.up:    ld hl,v_cut
        ld c,0
.line:  ld de,(v_ll)
        call .four
        ld de,(v_hr)
        call .four
        inc c
        bit 4,c
        jr z,.line
        call room
        ret c
        ld (v_pid),a
        ld hl,v_cut
        call send
        ld a,(v_pid)
        or a
        ret
.four:  ld a,c
        cp e
        jr c,.wipe
        cp d
        jr nc,.wipe
        ld a,4
        add hl,a
        ret
.wipe:  xor a
        DUP 4
        ld (hl),a
        inc hl
        EDUP
        ret
.turn:  ld a,16
        sub l
        ld l,a
        ld a,16
        sub h
        ld h,l
        ld l,a
        ret

; ================= the drawers =================
record:                                         ; the picture's address from the record (IX kept in v_ix)
        ld ix,(v_ix)
        ld l,(ix+5)
        ld h,(ix+6)
        ld (v_base),hl
        ret

; part 1 ------------------------------------------------------------------------------------------------------------------
h1_man: IN_OFF 1                                ; the warehouse: one drawer for both ways a man faces
        ld (v_ptr),hl
        ld (v_buf),de
        ld ix,(v_ix)
        ld l,(ix+4)
        ld h,(ix+5)
        ld (v_base),hl
        ld a,(SITE_LOCAL_P1_MAN_ROWS)
        ld (v_rows),a
        ld a,(ix+22)                            ; not-address: bytes of the picture's line
        rrca
        ld (v_n),a
        ld a,(ix+3)
        or a
        jr z,.way
        ld a,8
.way:   ld (v_flags),a
        xor a
        ld (v_skip),a
        call place
        ld b,0
        call figure
        jr c,.game
        ld ix,c_one3
        ld a,(v_n)
        sub 3
        ld c,a
        ld a,(v_flags)
        or a
        jr z,.cost
        inc c
        inc c
        ld a,(v_n)                              ; past the buffer's right side the game steps from third to third eight lines early
        ld b,a
        ld a,(v_col)
        add a,b
        cp 33
        jr c,.cost
        ld hl,v_line
        ld a,(hl)
        add a,8
        ld (hl),a
.cost:  ld b,10
        ld d,c
        ld e,b
        mul d,e
        add ix,de
        call cost_1
        ld hl,SITE_LOCAL_P1_SHOTS               ; a bullet's hook takes longer than its four lines did, and nothing drawn behind
        ld de,5                                 ; it in this pass can give that back: the men leave it over
        ld bc,0x0C00                            ; not-address: records, none counted
.shots: ld a,(hl)
        or a
        jr z,.none
        inc c
.none:  add hl,de
        djnz .shots
        ld d,c
        ld e,200                                ; not-address: T/4 a bullet
        mul d,e
        ex de,hl
        add hl,hl
        add hl,350                              ; not-address: T/2: a pass ends close before a frame does, and one frame late is a frame lost
        ld (v_keep),hl
        OUT_OFF SITE_LOCAL_P1_MAN_EXIT
.game:  GIVE_BACK R_BACK+1
        ld sp,hl
        ex de,hl
        ld a,(SITE_LOCAL_P1_MAN_ROWS)
        ld b,a
        ld c,7                                  ; not-address: the LD BC that stood there
        jp SITE_LOCAL_P1_MAN_ENTRY+5
h1_shot:
        IN_OFF 1
        ld (v_buf),hl
        ld b,4
        ld a,1
        call stackpic
        ld hl,SITE_LOCAL_P1_SHOT_PIC
        ld (v_base),hl
        ld (v_ptr),hl
        xor a
        call place
        ld b,0
        call figure
        ld ix,c_shot1
        call cost_1
        OUT_OFF SITE_LOCAL_P1_SHOT_EXIT

; part 2 ------------------------------------------------------------------------------------------------------------------
h2_man: IN_OFF 2
        ld (v_ptr),hl
        ld (v_buf),de
        call record
        ld a,(SITE_LOCAL_P2_MAN_ROWS)
        ld (v_rows),a
        ld a,(SITE_LOCAL_P2_MAN_WIDE)
        ld (v_n),a
        xor a
        ld (v_skip),a
        ld (v_flags),a
        call place
        call portrait
        ld b,0
        call figure
        jp c,.game
        ld ix,c_rec2
        call cost
        OUT_OFF SITE_LOCAL_P2_MAN_EXIT
.game:  GIVE_BACK R_BACK
        ld sp,hl
        ex de,hl
        ld a,(SITE_LOCAL_P2_MAN_ROWS)
        ld b,a
        jp SITE_LOCAL_P2_MAN_ENTRY+4

portrait:                                       ; the game's own test: is the agent leaning out, and on which side
        ld b,0xFF
        ld a,(SITE_LOCAL_P2_SIDE)
        cp 0xA5
        jr nz,.r
        ld a,(SITE_LOCAL_P2_LEAN)
        or a
        jr nz,.set
        ld b,4
        jr .set
.r:     cp 0xB4
        jr nz,.set
        ld a,(SITE_LOCAL_P2_LEAN)
        cp 0x1C
        jr nz,.set
        ld b,20
.set:   ld a,b
        ld (v_port),a
        ret

stackpic:                                       ; SP was the picture; A = columns, B = lines
        ld (v_n),a
        ld a,b
        ld (v_rows),a
        xor a
        ld (v_skip),a
        ld (v_flags),a
        ld hl,(v_sp)
        ld (v_base),hl
        ld (v_ptr),hl
        ret

h2_flash:
        IN_OFF 2
        ld a,(v_a)
        or a
        jr z,.game                              ; the one byte wide kind: never seen, left to the game
        ld (v_buf),hl
        ld a,(v_bc+1)
        ld b,a
        ld a,2
        call stackpic
        call place
        call portrait
        ld b,0
        call figure
        jp c,.game
        ld ix,c_two2
        call cost
        OUT_OFF SITE_LOCAL_P2_FLASH_EXIT
.game:  GIVE_BACK R_BACK
        or a
        jp z,SITE_LOCAL_P2_FLASH_ONE
        pop de
        jp SITE_LOCAL_P2_FLASH_ENTRY+3
h2_shot:
        IN_OFF 2
        call shot8
        call portrait
        ld b,0
        call figure
        call cost8
        OUT_OFF SITE_LOCAL_P2_SHOT_EXIT
shot8:  ld (v_buf),hl
        ld b,8
shotn:  ld a,1
        call stackpic
        jp place
cost8:  ld hl,284                               ; not-address: T of eight lines of one byte
        ld a,47
costn:  ld (v_rsum),a
        jp owe

h2_agent:                                       ; from behind: 6 x 38; his upper lines are one of five sets the game copies in
        IN_OFF 2
        ld (v_buf),hl
        ld b,38
        ld a,6
        call stackpic
        ld de,SITE_LOCAL_P2_AGENT_BASE
        or a
        sbc hl,de
        jr nz,.own
        ld a,(SITE_LOCAL_P2_AGENT_KIND)
        inc a
        ld l,a                                  ; the list calls the five 1 to 5
        ld h,0
        ld (v_base),hl
        ld (v_ptr),hl
.own:   xor a
        call place
        call portrait
        ld b,0
        call figure
        ld hl,9089                              ; not-address: T of the 38 lines
        ld a,75
        call costn
        OUT_OFF SITE_LOCAL_P2_AGENT_EXIT

; part 3 ------------------------------------------------------------------------------------------------------------------
        MACRO MANARGS argrows,argwide,argskip,argflag,arglin
        call record
        ld a,(argrows)
        ld (v_rows),a
        ld a,(argwide)
        ld (v_n),a
        ld a,(argskip)
        rra
        and 127
        ld (v_skip),a
        ld a,argflag
        ld (v_flags),a
        ld a,arglin
        call place
        ENDM
h3_man: IN_ON 3
        ld (v_ptr),de
        ld (v_buf),hl
        MANARGS SITE_LOCAL_P3_MAN_ROWS,SITE_LOCAL_P3_MAN_WIDE,SITE_LOCAL_P3_MAN_SKIP,0,0
        ld b,0
        call figure
        jp c,.game
        ld ix,c_plain
        call cost
        OUT_ON SITE_LOCAL_P3_MAN_EXIT
.game:  GIVE_MAN SITE_LOCAL_P3_MAN_ENTRY,SITE_LOCAL_P3_MAN_EXIT,h3_man
h3_mirror:
        IN_ON 3
        ld (v_ptr),hl
        ld (v_buf),de
        MANARGS SITE_LOCAL_P3_MIRROR_ROWS,SITE_LOCAL_P3_MIRROR_WIDE,SITE_LOCAL_P3_MIRROR_SKIP,8,0
        ld b,0
        call figure
        jp c,.game
        ld ix,c_mirr
        call cost
        OUT_ON SITE_LOCAL_P3_MIRROR_EXIT
.game:  GIVE_MIRROR SITE_LOCAL_P3_MIRROR_ENTRY,0xA9               ; not-address: the page of its mirror table
h3_flash:
        IN_OFF 3
        ld a,(v_de+1)
        ld l,a
        ld a,(v_a)
        ld h,a
        ld (v_buf),hl
        call two
        ld ix,c_two3
        call cost
        OUT_OFF SITE_LOCAL_P3_FLASH_EXIT
two:    ld a,(v_bc+1)
        ld b,a
        ld a,2
        call stackpic
        call place
        ld b,0
        jp figure
h3_shot:
        IN_OFF 3
        call shot8
        ld b,0
        call figure
        call cost8
        OUT_OFF SITE_LOCAL_P3_SHOT_EXIT

; part 4 ------------------------------------------------------------------------------------------------------------------
upwards:                                        ; A = the step's opcode: 0xD6 = from the lowest line up
        cp 0xD6
        ret nz
        ld a,(v_flags)
        or 4
        ld (v_flags),a
        ret
scroll: ld a,(SITE_LOCAL_P4_SCROLL)
        ld b,a
        ret
h4_man: IN_ON 4
        ld (v_ptr),de
        ld (v_buf),hl
        MANARGS SITE_LOCAL_P4_MAN_ROWS,SITE_LOCAL_P4_MAN_WIDE,SITE_LOCAL_P4_MAN_SKIP,0,1
        ld a,(SITE_LOCAL_P4_MAN_STEP)
        call upwards
        call scroll
        call figure
        jp c,.game
        ld ix,c_plain4
        call cost
        OUT_ON SITE_LOCAL_P4_MAN_EXIT
.game:  GIVE_MAN SITE_LOCAL_P4_MAN_ENTRY,SITE_LOCAL_P4_MAN_EXIT,h4_man
h4_mirror:
        IN_ON 4
        ld (v_ptr),hl
        ld (v_buf),de
        MANARGS SITE_LOCAL_P4_MIRROR_ROWS,SITE_LOCAL_P4_MIRROR_WIDE,SITE_LOCAL_P4_MIRROR_SKIP,8,1
        ld a,(SITE_LOCAL_P4_MIRROR_STEP)
        call upwards
        call scroll
        call figure
        jp c,.game
        ld ix,c_mirr4
        call cost
        OUT_ON SITE_LOCAL_P4_MIRROR_EXIT
.game:  GIVE_MIRROR SITE_LOCAL_P4_MIRROR_ENTRY,0xA2               ; not-address: the page of its mirror table
h4_shot:
        IN_OFF 4
        ld (v_buf),hl
        ld b,4
        ld a,1
        call stackpic
        inc a                                   ; 32 bytes a line
        call place
        call scroll
        call figure
        ld hl,161                               ; not-address: T of its four lines
        ld a,23
        call costn
        OUT_OFF SITE_LOCAL_P4_SHOT_EXIT

; part 5 ------------------------------------------------------------------------------------------------------------------
h5_man: IN_ON 5
        ld (v_ptr),de
        ld (v_buf),hl
        MANARGS SITE_LOCAL_P5_MAN_ROWS,SITE_LOCAL_P5_MAN_WIDE,SITE_LOCAL_P5_MAN_SKIP,0,0
        ld b,0
        call figure
        jp c,.game
        ld ix,c_plain
        call cost
        OUT_ON SITE_LOCAL_P5_MAN_EXIT
.game:  GIVE_MAN SITE_LOCAL_P5_MAN_ENTRY,SITE_LOCAL_P5_MAN_EXIT,h5_man
h5_mirror:
        IN_ON 5
        ld (v_ptr),hl
        ld (v_buf),de
        MANARGS SITE_LOCAL_P5_MIRROR_ROWS,SITE_LOCAL_P5_MIRROR_WIDE,SITE_LOCAL_P5_MIRROR_SKIP,8,0
        ld b,0
        call figure
        jp c,.game
        ld ix,c_mirr
        call cost
        OUT_ON SITE_LOCAL_P5_MIRROR_EXIT
.game:  GIVE_MIRROR SITE_LOCAL_P5_MIRROR_ENTRY,0xAE               ; not-address: the page of its mirror table
h5_flash:
        IN_OFF 5
        ld a,(v_a)
        ld h,a
        ld (v_buf),hl
        call two
        ld ix,c_two5
        call cost
        OUT_OFF SITE_LOCAL_P5_FLASH_EXIT
h5_shot:
        IN_OFF 5
        call shot8
        ld b,0
        call figure
        call cost8
        OUT_OFF SITE_LOCAL_P5_SHOT_EXIT

; ================= the list is shown with the buffer it belongs to =================
; CALLed between the halves of the copy; interrupts off; HL is the operand of the LD HL that stood there; the rest is kept
        MACRO COMMIT part,value
        nextreg 0x52,PG_PART+part-1
        ld (v_sp),sp
        ld sp,v_stack
        HLIB_R_IN
        push af
        push bc
        push de
        call show
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(v_sp)
        ld hl,value
        nextreg 0x52,10
        ret
        ENDM
h1_commit: COMMIT 1,SITE_LOCAL_P2_SCREEN
h2_commit: COMMIT 2,SITE_LOCAL_P2_SCREEN
h3_commit: COMMIT 3,SITE_LOCAL_P3_SCREEN
h4_commit: COMMIT 4,SITE_LOCAL_P2_SCREEN
h5_commit: COMMIT 5,SITE_LOCAL_P3_SCREEN
R_SHOW  EQU 16                                  ; not-address: M1 cycles of the site in and out again

show:   HLIB_SPEED_IN_ABC v_spd
        call beam
        ld (v_from),hl
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,v_list
        ld a,(v_count)
        ld d,a
        or a
        jr z,.none
        ld e,a
        ld c,0x57                               ; not-address: the attribute port
.s:     DUP 5
        outi
        EDUP
        dec e
        jr nz,.s
.none:  ld a,(v_shown)                          ; those of the last list that are left over
        sub d
        jr z,.same
        jr c,.same
        ld b,a
        xor a
.neg_left:
.off:   out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .off
.same:  ld a,d
        ld (v_shown),a
        call fresh
        ld hl,v_pass
        inc (hl)
.neg_bright:
        nextreg 0x43,0x00                       ; not-address: the figures' own colours again, after a fade
        nextreg 0x15,0x01                       ; not-address: sprites on, inside the window (over the border it would not cut)
        ld hl,(v_keep)                          ; what the bullets left over of it is not the next pass's
        ld a,h
        or l
        jr z,.kept
        ld hl,0
        ld (v_keep),hl
        ld a,(v_owed+1)
        rla
        jr c,.kept
        ld (v_owed),hl
.kept:  ld hl,120                               ; not-address: T of the site beyond the beam's looks, the other way
        ld de,(v_owed)
        ex de,hl
        or a
        sbc hl,de
        ld (v_owed),hl
        call settle_only
        ld a,1-R_SHOW & 127
        call hlib_r_set
        HLIB_SPEED_OUT_A v_spd
        ret
fresh:  xor a
        ld (v_count),a
        ld hl,v_list
        ld (v_lp),hl
        ret

; ================= the play area is filled: the figures go =================
; JP from the first bytes of the attribute filler: LD DE,32 / PUSH HL. A clear takes the figures off. A scene's fade (the
; filler called by a part's fade routine, which goes on with EXX / DJNZ) leaves them: the original's figure dots stay in
; the picture while the paper changes, so the sprites take the fill's two colours from the second sprite palette until the
; next list. Its last step (ink = paper) takes them off. The last scene's fade fills the whole screen, from its first cell
h_fill: ld de,32
        push af
        ld a,h
        cp high SITE_LOCAL_FILL_VIEW_A
        jr nz,.no
        ld a,l
.neg_all:
        or a                                    ; the whole screen
        jr z,.yes
        cp low SITE_LOCAL_FILL_VIEW_A
        jr z,.yes
        cp low SITE_LOCAL_FILL_VIEW_B
        jr nz,.no
.yes:   ld a,b                                  ; the whole width
        cp 0x1C
        jr c,.no
        push hl
        push bc
        ld hl,6
        add hl,sp                               ; the caller's return address
        ld c,(hl)
        inc hl
        ld h,(hl)
        ld l,c
        ld a,(hl)
        cp 0xD9                                 ; EXX
        jr nz,.off
        inc hl
        ld a,(hl)
        cp 0x10                                 ; DJNZ
        jr nz,.off
        ld hl,5
        add hl,sp                               ; the filler's A: the attribute
        ld a,(hl)
        call h_fade
        jr nz,.kept
.off:
.neg_fill:
        nextreg 0x15,0x00                       ; not-address: sprites off until the next list
.kept:  pop bc
        pop hl
        ld de,32
.no:    pop af
        jp SITE_LOCAL_FILL_ENTRY+3

; A = the attribute of a fade's step -> Z: ink and paper are one; else the sprites are on the second palette in those two
; colours. Spoils BC, DE, HL
h_fade: ld c,a
        and 7
        ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        cp b
        ret z
        ld a,c
        rrca
        rrca
        rrca
        and 0x0F                                ; paper, with bright
        call .rgb
        ld e,a
        ld a,c
        and 7
        bit 6,c
        jr z,.dim
        or 8
.dim:   call .rgb
        ld d,a
        nextreg 0x43,0x68                       ; not-address: write and show the sprites' second palette
        nextreg 0x40,0x00
        ld b,64                                 ; the four kinds' entries
        ld c,0
.all:   ld a,c
        and 15
        cp 1                                    ; the figure's black dots
        jr z,.ink
        cp 4                                    ; the dark dots inside a body
        jr z,.ink
        ld a,e
        jr .put
.ink:   ld a,d
.put:
.neg_dim:
        nextreg 0x41,a
        inc c
        djnz .all
        nextreg 0x43,0x08                       ; not-address: still shown, no longer written
        or 1
        ret
.rgb:   ld hl,.ula
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ret
.ula:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; the screen's colours as the Next shows them
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

; CALL from part 1's end, in place of LD IX,nn (its fourth byte stays: LD A,H, and A is dead there): the view is blotted out dot by dot
h_wipe:
.neg_wipe:
        nextreg 0x15,0x00                       ; not-address: sprites off
        ld ix,SITE_LOCAL_P1_WIPE_TABLE
        ret

; ================= a part begins =================
h_part: push af
        push bc
        push hl
        nextreg 0x15,0x00                       ; not-address: sprites off
        ld hl,t_parts
.next:  ld a,(hl)                               ; page
        or a
        jr z,.done
        ld c,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,3
        push hl
.sign:  ld a,(de)
        cp (hl)
        jr nz,.not
        inc hl
        inc de
        djnz .sign
        pop de
        ld a,c
        call begin
.site:  ld e,(hl)                               ; the places of this part
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.done
        ld bc,3
.neg_patch:
        ldir
        jr .site
.not:   pop hl
        ld bc,3
        add hl,bc
.skip:  inc hl
        ld a,(hl)
        inc hl
        or a
        jr z,.next
        ld bc,3
        add hl,bc
        jr .skip
.done:  pop hl
        pop bc
        pop af
        ld de,SITE_LOCAL_VIEW_GAME-0x1000       ; not-address: the LD DE that stood there: the part's first bytes go 4K down
        ret

begin:                                          ; A = the part's page: nothing held, nothing shown
        push hl                                 ; interrupts are off: the part sets them up itself
        nextreg 0x52,a
        ld hl,v_r
        ld de,v_r+1
        ld bc,127
        ld (hl),0
        ldir
        ld a,0xFF
        ld (v_port),a
        ld a,2
        ld (v_pass),a
        ld hl,v_slotlo
        ld de,v_slotlo+1
        ld bc,255
        ld (hl),0xFF
        ldir
        ld hl,v_stamp
        ld de,v_stamp+1
        ld bc,127
        ld (hl),0
        ldir
        ld hl,v_slotof
        ld de,v_slotof+1
        ld bc,511                               ; not-address: patterns a part can have
        ld (hl),0xFF
        ldir
        call fresh
        ld a,(t_pics+2)                   ; the part's window: 0 = the frame stands at the sides
        nextreg 0x1C,0x02                       ; not-address: the sprites' window from its first value
        or a
        jr nz,.wide
        nextreg 0x19,16
        nextreg 0x19,239
        jr .rows
.wide:  nextreg 0x19,0
        nextreg 0x19,255
.rows:  nextreg 0x19,8
        ld a,(t_pics+3)
        sub BIAS-7                              ; not-address: line 0 of the view = line 8 of the window
        nextreg 0x19,a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128
.off:   out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .off
        nextreg 0x52,10
        pop hl
        ret                                     ; HL -> behind the three signature bytes

        MACRO SITE at,hook
        DW at
        DB 0xC3
        DW hook
        ENDM
        MACRO SITEC at,hook
        DW at
        DB 0xCD
        DW hook
        ENDM
t_parts:
        DB PG_PART
        DW SITE_LOCAL_P1_SIGN
        DB 0xDD,0x21,0x6F
        SITE SITE_LOCAL_P1_MAN_ENTRY,h1_man
        SITE SITE_LOCAL_P1_SHOT_ENTRY,h1_shot
        SITEC SITE_LOCAL_P1_COMMIT,h1_commit
        SITEC SITE_LOCAL_P1_WIPE,h_wipe
        DW 0
        DB PG_PART+1
        DW SITE_LOCAL_P2_SIGN
        DB 0xCD,0x21,0xB6
        SITE SITE_LOCAL_P2_MAN_ENTRY,h2_man
        SITE SITE_LOCAL_P2_FLASH_ENTRY,h2_flash
        SITE SITE_LOCAL_P2_SHOT_ENTRY,h2_shot
        SITE SITE_LOCAL_P2_AGENT_ENTRY,h2_agent
        SITEC SITE_LOCAL_P2_COMMIT,h2_commit
        DW 0
        DB PG_PART+2
        DW SITE_LOCAL_P3_SIGN
        DB 0xCD,0x9A,0xB1
        SITE SITE_LOCAL_P3_MAN_ENTRY,h3_man
        SITE SITE_LOCAL_P3_MIRROR_ENTRY,h3_mirror
        SITE SITE_LOCAL_P3_FLASH_ENTRY,h3_flash
        SITE SITE_LOCAL_P3_SHOT_ENTRY,h3_shot
        SITEC SITE_LOCAL_P3_COMMIT,h3_commit
        DW 0
        DB PG_PART+3
        DW SITE_LOCAL_P4_SIGN
        DB 0xF3,0x0E,0x30
        SITE SITE_LOCAL_P4_MAN_ENTRY,h4_man
        SITE SITE_LOCAL_P4_MIRROR_ENTRY,h4_mirror
        SITE SITE_LOCAL_P4_SHOT_ENTRY,h4_shot
        SITEC SITE_LOCAL_P4_COMMIT_MAIN,h4_commit
        SITEC SITE_LOCAL_P4_COMMIT_B,h4_commit
        DW 0
        DB PG_PART+4
        DW SITE_LOCAL_P5_SIGN
        DB 0xCD,0x52,0xBA
        SITE SITE_LOCAL_P5_MAN_ENTRY,h5_man
        SITE SITE_LOCAL_P5_MIRROR_ENTRY,h5_mirror
        SITE SITE_LOCAL_P5_FLASH_ENTRY,h5_flash
        SITE SITE_LOCAL_P5_SHOT_ENTRY,h5_shot
        SITEC SITE_LOCAL_P5_COMMIT_MAIN,h5_commit
        SITEC SITE_LOCAL_P5_COMMIT_B,h5_commit
        DW 0
        DB 0

; ================= the tape: a part comes from memory =================
h_head: ld a,(SITE_LOCAL_TAPE_WANT)             ; the two bytes in front of a part name it: always the one asked for
        ld (SITE_LOCAL_TAPE_FOUND),a
        ld (SITE_LOCAL_TAPE_FOUND+1),a
        scf
        ret
h_block:                                        ; the part asked for, to where the loader puts it; interrupts are off, as in the loader
        HLIB_SPEED_IN_SP
        ld a,(SITE_LOCAL_TAPE_WANT)
        sub 0xB1
        add a,a
        add a,a
        add a,PG_TAPE
        nextreg 0x52,a
        inc a
        ld hl,SITE_LOCAL_VIEW_GAME-0x4000       ; not-address: the page as it lies at 0x8000, seen at slot 2
        ld de,SITE_LOCAL_VIEW_GAME
        ld bc,0x1900                            ; not-address: to the page's end
        ldir
        ld h,high FREE
        nextreg 0x52,a
        inc a
        ld b,0x20
        ldir
        ld h,high FREE
        nextreg 0x52,a
        inc a
        ld b,0x20
        ldir
        ld h,high FREE
        nextreg 0x52,a
        ld bc,0x1DE4                            ; not-address: the rest of 30,436 bytes
        ldir
        nextreg 0x52,10
        HLIB_SPEED_OUT_SP
        scf
        ret
code_end:
        ASSERT code_end <= 0x3B00               ; not-address: the start-up's last code, its registers and the ROM's characters

; ================= the loader stub's set-up =================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00                       ; not-address: sprites off
        nextreg 0x4B,0x00                       ; not-address: index 0 see-through
        nextreg 0x43,0x20                       ; not-address: the sprites' first palette
        ld hl,colours
        ld d,0
        ld b,4                                  ; not-address: kinds
.kind:  push bc
        ld a,d
        nextreg 0x40,a
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        ld a,d
        add a,16
        ld d,a
        pop bc
        djnz .kind
        nextreg 0x43,0x00
        nextreg 0x1C,0x02                       ; not-address: part 1 stands loaded in the start state: its window, no sprite shown
        nextreg 0x19,16
        nextreg 0x19,239
        nextreg 0x19,8
        nextreg 0x19,119
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128
.off:   out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .off
        ret
colours: DS 128
setup_end:

        SAVEBIN "the_untouchables_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "the_untouchables_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

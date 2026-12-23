; Contact Sam Cruise (Microsphere, 1986, 48K) - every figure in its own colour on Layer 2, cell by cell in step with the
; game's own composer (games/contact_sam_cruise.md). Game addresses are SITE_* names (docs/sites/contact_sam_cruise.json),
; hardware values HW_*.
;
; The game makes each 8x8 cell of its 32 x 20 window in a scratch column: the map's tile, the figures behind, the scenery
; in front, the figures before it, then the column goes to the screen. The hooks follow every step a second time:
;   h_bg     the tile also into a second, clean column
;   h_obj    each cell of a figure: the game's own painting, and the same cell in colour into an 8 x 8 stage
;   h_front  the scenery in front over both columns; its pixels are taken off the stage
;   h_end    the clean column to the screen, the game's own column to a copy of the screen the original would show, the
;            stage to Layer 2
;   h_sl ..  the view moves: the screen's lines and the Layer 2 scroll in one border, then the new column or row
;   h_blue   the window goes blue: the figures with it
;   h_hopu / h_hopd  knocked out: the picture one row up and down
;   h_shot   a shot over a figure's cell also on Layer 2
;   h_rnd    the random numbers read all memory: they get the original's bytes (the copy of the screen, the ROM's bytes
;            behind this page, the patched places)
; Layer 2 and the copy of the screen are rings of 32 x 24 cells: v_ox / v_oy is the ring cell at the window's top left.
; The page stays at slot 1 (RAM: its variables may be written); 0x3D00-0x3FFF of it is the ROM's (the game's letters).
; Interrupts stay on: the ROM's handler uses slots 0 and 2 (and slot 1, where DivMMC serves it: no stack here); slot 3 is
; borrowed inside a hook and put back.
; The hooks run at 28 MHz and wait out the rest of the original's time; the caller's speed is put back. R is not
; kept: the game never reads it (the survey's exec.game_reads_r, over the whole recording).

        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG3     EQU 11                  ; not-address: the game's own page at slot 3
ROMPG   EQU 25                  ; not-address: Next pages: the ROM's 0x2000-0x3FFF
SHPG    EQU 26                  ; not-address: the copy of the screen
DIRPG   EQU 27                  ; not-address: 27-30: where the coloured cell of a picture's cell is, per set of clothes
L2PG    EQU 32                  ; not-address: 32-37: the Layer 2 screen
W       EQU 0x6000              ; not-address: the MMU slot 3 window
TRANS   EQU 0xE3                ; not-address: Layer 2's transparent colour
NOCOL   EQU 0x55                ; not-address: a colour no figure has
BLACK   EQU 0x00
DWHITE  EQU 0xB6                ; not-address: dark white
WINEND  EQU 160                 ; not-address: the first line below the window
GROWER  EQU 0x36                ; not-address: the man who climbs out of the ground: his cells go by the tile

HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN

        ORG ORGP
page:
v_flags: ds 768,0               ; 1: the ring's cell holds figure pixels
v_clean: ds 8                   ; the cell without figures
        ALIGN 64
v_stage: ds 64,TRANS            ; the cell's figures in colour
HLIB_V_PACE: ds 26,0
HLIB_V_VREAD: ds 4,0
v_ox:   db 0
v_oy:   db 0
v_any:  db 0                    ; the stage holds something
v_spd:  db 0                    ; the caller's speed: in a cell
v_spd2: db 0                    ; ... in a scroll or another long hook
v_pic:  db 0
v_cell: db 0
v_tile: db 0
v_f1:   db 0
v_f2:   db 0
v_de:   dw 0
v_cr:   dw 0                    ; time won in this cell, in loops of 13 T
v_sp:   dw 0
v_a:    db 0
v_b:    db 0
v_dir:  db 0
v_cont: db 0                    ; the machine slows video memory down: 0 not known, 1 no, 2 yes
regs:   ds 20,0                 ; the start-up tail's register block
stk     EQU SITE_LOCAL_STACK_FLOOR      ; the long hooks' stack, below the game's own (never in this page: slot 1 is not there
                                        ; while the interrupt runs through DivMMC's ROM)
        ASSERT low v_clean < 0xF9
        ASSERT high v_stage == high (v_stage + 63)

        INCLUDE "lib/hlib_speed.asm"

; what a hook wins against the code it replaces, in loops of 13 T at 3.5 MHz (measured, see the notes' Results)
        IFNDEF CR_BASE
CR_BASE EQU 20                  ; a cell without figures
CR_OBJ  EQU 14                  ; an object's cell
CR_TURN EQU 39                  ; ... turned round
CR_FRONT0 EQU 28                ; the scenery in front, no figure behind it
CR_FRONT1 EQU 6                 ; ... with one
CR_L2   EQU 17                  ; a write to Layer 2 costs
        ENDIF

        MACRO FAST
        nextreg 0x07,3
        ENDM
        MACRO CALLER latch
        ld a,(latch)
        nextreg 0x07,a
        ENDM
; DE = a screen address -> B = the ring's row, C = its column. A, HL lost
        MACRO RINGPOS
        ld hl,v_ox
        ld a,e
        add a,(hl)
        and 31
        ld c,a
        ld a,e
        and 0xE0
        rlca
        rlca
        rlca
        ld b,a
        ld a,d
        and 0x18
        or b
        inc hl
        add a,(hl)
        cp 24
        jr c,.in
        sub 24
.in:    ld b,a
        ENDM
; B, C = a ring cell -> HL = its flag. A lost
        MACRO FLAGAT
        ld a,b
        rrca
        rrca
        rrca
        ld l,a
        and 0x1F
        add a,high v_flags
        ld h,a
        ld a,l
        and 0xE0
        or c
        ld l,a
        ENDM
; B, C = a ring cell -> slot 3 = its Layer 2 page, DE = its first pixel. A lost
        MACRO L2AT
        ld a,b
        rrca
        rrca
        and 0x3F
        add a,L2PG
        nextreg 0x53,a
        ld a,b
        and 3
        add a,a
        add a,a
        add a,a
        or high W
        ld d,a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld e,a
        ENDM

; ---- CALL local.cell.copy (HL = the tile, a line a page) -> CALL h_bg: the scratch and the clean column. All it changes
; is dead at its two callers.
h_bg:   HLIB_SPEED_IN_ABC v_spd
        ld de,SITE_LOCAL_SCRATCH
n = 0
        DUP 8
        ld a,(hl)
        ld (de),a
        ld (v_clean + n),a
        inc h
        inc d
n = n + 1
        EDUP
        xor a
        ld (v_any),a
        ld h,a
        ld l,a
        ld (v_cr),hl
        CALLER v_spd
        ret

; ---- one cell of an object. In: the object's registers (HL = its page, L = 0); the other set: HL = the place in the
; picture's list (page 0xD7 + cell), E = the tile. The other set is dead when the painter goes on.
h_obj:  FAST
        ld a,(hl)
        ld (v_pic),a
        exx
        ld a,h
        sub high SITE_FIGURE_TABLE
        ld (v_cell),a
        ld a,e
        ld (v_tile),a
        ld d,high SITE_LOCAL_TILES
        ld hl,SITE_LOCAL_SCRATCH
        ld a,(v_pic)
        rlca
        jp c,ob_t
        ex de,hl                ; the game's own painting
        DUP 8
        ld a,(de)
        or (hl)
        inc h
        and (hl)
        ld (de),a
        inc h
        inc d
        EDUP
        ld a,CR_OBJ
        jr ob_c
ob_t:   ld b,high SITE_LOCAL_KEPT_ROW   ; turned round by the table of reversed bytes
        DUP 8
        ld a,(de)
        ld c,a
        ld a,(bc)
        or (hl)
        ld (hl),a
        inc d
        ld a,(de)
        ld c,a
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc d
        inc h
        EDUP
        ld a,CR_TURN
ob_c:   ld hl,(v_cr)
        add hl,a
        ld (v_cr),hl
; the same cell in colour: the list of the clothes worn, 128 pictures of 16 cells
neg_obj:
        ld a,(v_pic)
        and 0x7F
        ld c,a
        cp GROWER
        ld a,(v_cell)
        jr nz,.k
        ld a,(v_tile)
        and 15
.k:     add a,a
        ld l,a
        ld a,(SITE_LOCAL_CLOTHES_WORN)
        and 7
        srl a
        ld h,high W
        jr nc,.lo
        ld h,high W + 0x10
.lo:    add a,DIRPG
        nextreg 0x53,a
        ld a,c                  ; C = picture: HL = W + 0x1000 * (clothes AND 1) + picture * 32 + cell * 2
        rrca
        rrca
        rrca
        ld b,a
        and 0x0F
        or h
        ld h,a
        ld a,b
        and 0xE0
        or l
        ld l,a
        ld e,(hl)               ; number in its page (128 cells a page)
        inc l
        ld a,(hl)               ; the page, 0: nothing to show
        or a
        jp z,ob_x
        nextreg 0x53,a
        ld a,e
        rrca
        rrca
        ld b,a
        and 0x3F
        or high W
        ld h,a
        ld a,b
        and 0xC0
        ld l,a                  ; HL = the 64 pixels
        ld de,v_stage
        ld a,(v_any)            ; the first one fills the stage, clear pixels too; the next only add
        or a
        ld c,TRANS
        jr nz,.a
        inc a
        ld (v_any),a
        ld c,NOCOL
.a:     ld a,(v_pic)
        rlca
        ld a,c
        jp c,ob_m
        DUP 64
        ldix
        EDUP
        jp ob_x
ob_m:
        add hl,7
        DUP 8
        DUP 8
        lddx
        EDUP
        add hl,16
        EDUP
ob_x:   nextreg 0x53,PG3
        CALLER v_spd
        exx
        jp SITE_LOCAL_OBJECT_NEXT

; ---- the scenery in front. BC = 0xC000 + tile, DE = the scratch: two halves of four lines, each line an OR and an AND
; byte, both columns; where it writes, the stage is cleared.
        MACRO FRONTLINE k
        ld a,(de)
        or (hl)
        inc h
        and (hl)
        dec h
        ld (de),a
        inc d
        ld a,(v_clean + k)
        or (hl)
        inc h
        and (hl)
        inc h
        ld (v_clean + k),a
        ENDM
; one line of the stage (DE): off where the scenery's OR byte sets or its AND byte clears. A, B, C lost
        MACRO STAGELINE
        ld c,(hl)
        inc h
        ld a,(hl)
        inc h
        cpl
        or c
        jr z,.none
        ld b,8
        ex de,hl
.bit:   add a,a
        jr nc,.keep
        ld (hl),TRANS
.keep:  inc l
        djnz .bit
        ex de,hl
        jr .next
.none:  ld a,e
        add a,8
        ld e,a
.next:
        ENDM
h_front:
        FAST
        ld h,high 0x8000        ; not-address: the tiles' page as the game's LD H gives it
        ld a,(bc)
        ld (v_f1),a
        ld l,a
        inc b
        ld a,(bc)
        ld (v_f2),a
n = 0
        DUP 4
        FRONTLINE n
n = n + 1
        EDUP
        ld h,high 0x8000        ; not-address: the same
        ld a,(v_f2)
        ld l,a
        DUP 4
        FRONTLINE n
n = n + 1
        EDUP
        ld a,(v_any)
        or a
        ld bc,CR_FRONT0
neg_front:
        jp z,fr_x
        ld de,v_stage
        ld h,high 0x8000        ; not-address: the same
        ld a,(v_f1)
        ld l,a
        DUP 4
        STAGELINE
        EDUP
        ld h,high 0x8000        ; not-address: the same
        ld a,(v_f2)
        ld l,a
        DUP 4
        STAGELINE
        EDUP
        ld bc,CR_FRONT1
fr_x:   ld hl,(v_cr)
        add hl,bc
        ld (v_cr),hl
        CALLER v_spd
        jp SITE_LOCAL_FRONT + 0x2B      ; not-address: past the game's own loop

; ---- the cell is done (DE = its screen address): out come the game's own registers, A = the scratch's last byte, B = 0,
; C = E, D + 8, HL past the scratch
h_end:  FAST
        ld hl,v_clean
        DUP 7
        ld a,(hl)
        ld (de),a
        inc l
        inc d
        EDUP
        ld a,(hl)
        ld (de),a
        ld (v_de),de            ; the screen address + 0x700
        RINGPOS
neg_shadow:
        nextreg 0x53,SHPG       ; the original's own picture: W + row * 256 + line * 32 + column
        ld a,b
        or high W
        ld h,a
        ld l,c
        ld de,SITE_LOCAL_SCRATCH
        DUP 7
        ld a,(de)
        ld (hl),a
        inc d
        ld a,l
        add a,32
        ld l,a
        EDUP
        ld a,(de)
        ld (hl),a
        FLAGAT
        ld a,(v_any)
        or a
        jp nz,en_p
        cp (hl)
        jp z,en_x
        ld (hl),a               ; there was a figure here: gone
        L2AT
        ld a,TRANS
        ex de,hl
        DUP 8
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        add hl,249
        EDUP
        jp en_c
en_p:   ld (hl),1
        L2AT
        ld hl,v_stage
        DUP 7
        DUP 8
        ldi
        EDUP
        add de,248
        EDUP
        DUP 8
        ldi
        EDUP
en_c:   ld hl,(v_cr)
        add hl,-CR_L2
        ld (v_cr),hl
en_x:   nextreg 0x53,PG3
        ld b,1
        ld a,(v_spd)            ; a hook that called at full speed keeps its own time
        cp 3
        jr z,.n
        ld hl,(v_cr)
        add hl,CR_BASE
        ld a,h
        or a
        jr z,.p
        jp m,.n
        ld l,255                ; at most 255 loops
.p:     ld a,l
        or a
        jr z,.n
        ld b,a
.n:     ld de,(v_de)
        ld c,e
        CALLER v_spd
.w:     djnz .w
        ld hl,SITE_LOCAL_ATTR_SCRATCH
        ld a,(SITE_LOCAL_ATTR_SCRATCH - 0x100)   ; not-address: the scratch's last byte
        or a
        inc d
        ret

; ---- a shot: LD (DE),A / JR local.shot.next. A = the clean line with the shot on it; the original's own line and, in a
; figure's cell, Layer 2 get it too. Out: A and F as the original's own line gives them.
h_shot: ld (de),a
        ld (v_sp),sp
        ld sp,stk
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC v_spd2
        RINGPOS
        nextreg 0x53,SHPG
        ld a,d
        and 7
        rrca
        rrca
        rrca
        or c
        ld l,a
        ld a,b
        or high W
        ld h,a
        ld a,(hl)
        or 0x3C                 ; not-address: the shot's own OR and AND bytes
        and 0xBD                ; not-address
        ld (hl),a
        ld (v_a),a
        FLAGAT
        ld a,(hl)
        or a
        jr z,sh_x
        ld a,d
        and 7
        ld h,a
        L2AT
        ld a,d
        or h
        ld d,a
        ex de,hl
        inc l
neg_shot:
        ld (hl),DWHITE
        DUP 4
        inc l
        ld (hl),BLACK
        EDUP
        inc l
        ld (hl),DWHITE
sh_x:   nextreg 0x53,PG3
        CALLER v_spd2
        pop hl
        pop de
        pop bc
        ld a,(v_a)
        ld sp,(v_sp)
        and 0xBD                ; not-address
        jp SITE_LOCAL_SHOT_NEXT

; ---- the random numbers: XOR (HL) / POP HL / RET with the original's byte at HL. A = FRAMES
h_rnd:  ld (v_a),a
        ld (v_sp),sp
        ld sp,stk
        push bc
        push de
        HLIB_SPEED_IN_ABC v_spd2
        ld a,h
        cp 0x20                 ; not-address: the MMU slot 1 window
        jr c,rn_l
        cp high HW_SCREEN
        jr nc,rn_s
        nextreg 0x53,ROMPG
        or high W
        ld h,a
neg_rom: ld a,(hl)
        jr rn_x
rn_s:   cp high HW_ATTR
        jr nc,rn_l
        and 0x18
        cp 0x10
        jr nz,rn_w
        bit 7,l                 ; rows 20-23: the panel, as it is
        jr nz,rn_l
rn_w:   ex de,hl
        RINGPOS
        nextreg 0x53,SHPG
        ld a,d
        and 7
        rrca
        rrca
        rrca
        or c
        ld l,a
        ld a,b
        or high W
        ld h,a
neg_scr: ld a,(hl)
        jr rn_x
rn_l:   call hlib_vread
rn_x:   ld (v_b),a
        nextreg 0x53,PG3
        CALLER v_spd2
        pop de
        pop bc
        ld sp,(v_sp)
        ld a,(v_a)
        ld hl,v_b
        xor (hl)
        pop hl
        ret

; ---- the view moves. A step's first half (the 20 rows moved line by line) in the border: the screen and Layer 2 together;
; the second half (the new column or row, the game's own loop) at 28 MHz before the beam is back; then the rest of the
; original's time. A step's start is where the last one ended, so the steps keep the original's rate.
D_LEFT  EQU 0
D_RIGHT EQU 1
D_UP    EQU 2
D_DOWN  EQU 3
h_sl:   push bc
        ld a,D_LEFT
        jr step
h_sr:   push bc
        ld a,D_RIGHT
        jr step
h_su:   ld a,(SITE_LOCAL_SCROLL_UP_VIEW)        ; the rows' count is set; knocked out, the game has a RET there: the hop
        cp 0xC9                 ; not-address: a RET instruction
        jp z,h_hopu
        ld a,D_UP
        jr step
h_sd:   ld a,(SITE_LOCAL_SCROLL_DOWN_VIEW)
        cp 0xC9                 ; not-address: a RET instruction
        jp z,h_hopd
        ld a,D_DOWN
step:   ld (v_dir),a
        ld (v_sp),sp
        ld sp,stk
        HLIB_SPEED_IN_ABC v_spd2
        ld a,(v_cont)
        or a
        call z,probe
        call hlib_pace_open
        call below
        call move
        ld sp,(v_sp)
        ld a,(v_dir)
        ld hl,SITE_LOCAL_SCROLL_LEFT_VIEW
        dec a
        jp m,.go
        ld hl,SITE_LOCAL_SCROLL_RIGHT_VIEW
        jr z,.go
        ld hl,SITE_LOCAL_SCROLL_UP_VIEW
        dec a
        jr z,.go
        ld hl,SITE_LOCAL_SCROLL_DOWN_VIEW
.go:    jp (hl)

; a cell of the new column or row: CALL local.cell.entry -> CALL h_slc ..: the last one (row or column 0) comes back through
; the hook, for the rest of the step's time; the game's own return address is put back in its place on the stack
        MACRO STEPEND site,count
        ld a,count
        or a
        jp nz,SITE_LOCAL_CELL_ENTRY
        pop de
        ld de,.last
        push de
        jp SITE_LOCAL_CELL_ENTRY
.last:  ld (v_sp),sp
        ld sp,stk
        push af
        push bc
        push de
        call stepwait
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ld hl,site + 3          ; not-address: after the CALL, where HL is popped
        push hl
        ret
        ENDM
h_slc:  STEPEND SITE_LOCAL_SCROLL_LEFT_END,h
h_src:  STEPEND SITE_LOCAL_SCROLL_RIGHT_END,h
h_suc:  STEPEND SITE_LOCAL_SCROLL_UP_END,l
h_sdc:  STEPEND SITE_LOCAL_SCROLL_DOWN_END,l

; wait for the rest of a step (v_dir), then the caller's speed
stepwait:
        ld a,(v_dir)
        add a,a
        ld hl,tsteps
        add hl,a
        ld a,(v_cont)
        cp 2
        jr nz,.n
        add hl,12
.n:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(v_spd2)
        call hlib_pace_wait
        CALLER v_spd2
        ret
; a step's time in 1/16 lines of 224 T: right, left, down, up, the hop's two; without and with the video memory's waits
; (measured on the original at four places of the recording)
        IFNDEF T_LEFT
T_LEFT  EQU 227000
T_RIGHT EQU 229500
T_UP    EQU 295500
T_DOWN  EQU 289600
T_HOP   EQU 132600
C_LEFT  EQU 261400
C_RIGHT EQU 264000
C_UP    EQU 330500
C_DOWN  EQU 325800
C_HOP   EQU 167000
        ENDIF
tsteps: dw T_LEFT / 14,T_RIGHT / 14,T_UP / 14,T_DOWN / 14,T_HOP / 14,T_HOP / 14
        dw C_LEFT / 14,C_RIGHT / 14,C_UP / 14,C_DOWN / 14,C_HOP / 14,C_HOP / 14

; wait until the beam has left the window (its lines 160 to 175), inside an open pace window
below:  ld de,0
.w:     push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.n
        ld a,l
        sub WINEND
        cp 16
        jr c,.ok
.n:     inc de
        ld a,d
        or e
        jr nz,.w                ; no line counter: go on
.ok:    jp hlib_pace_tick

; the 20 rows and the Layer 2 scroll one cell on, direction v_dir
move:   ld a,(v_dir)
        dec a
        jp m,mv_l
        jr z,mv_r
        dec a
        jr z,mv_u
        ld a,(v_oy)
        or a
        jr nz,.d
        ld a,24
.d:     dec a
        call ringy
        jp rowsdown
mv_u:   ld a,(v_oy)
        inc a
        cp 24
        jr nz,.u
        xor a
.u:     call ringy
        jp rowsup
mv_l:   ld a,(v_ox)
        inc a
        call ringx
        jp colsleft
mv_r:   ld a,(v_ox)
        dec a
        call ringx
        jp colsright
ringx:  and 31
        ld (v_ox),a
        add a,a
        add a,a
        add a,a
neg_ring:
        nextreg 0x16,a
        ret
ringy:  ld (v_oy),a
scroly: add a,a
        add a,a
        add a,a
        nextreg 0x17,a
        ret

; the window's bytes one cell to the left (each row's last one stays)
colsleft:
        ld hl,HW_SCREEN + 1
        ld de,HW_SCREEN
        ld a,128                ; the first two thirds: 16 rows of 8 lines without a gap
        call l31
        ld a,8
.t:     push af
        ld a,4
        call l31
        add hl,128
        add de,128
        pop af
        dec a
        jr nz,.t
        ld hl,HW_ATTR + 1
        ld de,HW_ATTR
        ld a,20
l31:    DUP 31
        ldi
        EDUP
        inc hl
        inc de
        dec a
        jp nz,l31
        ret
colsright:
        ld hl,HW_SCREEN + 0xFFE
        ld de,HW_SCREEN + 0xFFF
        ld a,128
        call r31
        ld hl,HW_SCREEN + 0x177E
        ld de,HW_SCREEN + 0x177F
        ld a,8
.t:     push af
        ld a,4
        call r31
        add hl,-128
        add de,-128
        pop af
        dec a
        jr nz,.t
        ld hl,HW_ATTR + 0x27E
        ld de,HW_ATTR + 0x27F
        ld a,20
r31:    DUP 31
        ldd
        EDUP
        dec hl
        dec de
        dec a
        jp nz,r31
        ret
; 19 rows one row up (the last one stays), 19 rows one row down (the first one stays)
rowsup: ld hl,HW_SCREEN + 32
        ld de,HW_SCREEN
        ld a,8
.l:     push af
        push hl
        push de
        ld a,7
        call l32
        ld a,h
        add a,7
        ld h,a
        ld a,1
        call l32
        ld a,d
        add a,7
        ld d,a
        ld a,7
        call l32
        ld a,h
        add a,7
        ld h,a
        ld a,1
        call l32
        ld a,d
        add a,7
        ld d,a
        ld a,3
        call l32
        pop de
        pop hl
        inc h
        inc d
        pop af
        dec a
        jr nz,.l
        ld hl,HW_ATTR + 32
        ld de,HW_ATTR
        ld a,19
l32:    DUP 32
        ldi
        EDUP
        dec a
        jp nz,l32
        ret
rowsdown:
        ld hl,HW_SCREEN + 0x105F
        ld de,HW_SCREEN + 0x107F
        ld a,8
.l:     push af
        push hl
        push de
        ld a,3
        call d32
        ld a,h
        sub 7
        ld h,a
        ld a,1
        call d32
        ld a,d
        sub 7
        ld d,a
        ld a,7
        call d32
        ld a,h
        sub 7
        ld h,a
        ld a,1
        call d32
        ld a,d
        sub 7
        ld d,a
        ld a,7
        call d32
        pop de
        pop hl
        inc h
        inc d
        pop af
        dec a
        jr nz,.l
        ld hl,HW_ATTR + 0x25F
        ld de,HW_ATTR + 0x27F
        ld a,19
d32:    DUP 32
        ldd
        EDUP
        dec a
        jp nz,d32
        ret

; does this machine slow the video memory down? 256 bytes of it copied onto themselves at 3.5 MHz while the beam is in the
; picture: 24 lines without waits, about 30 with them
probe:  ld de,0
.w:     push de
        call hlib_line
        pop de
        inc de
        ld a,d
        or e
        ret z                   ; no line counter
        ld a,h
        or a
        jr nz,.w
        ld a,l
        cp 100
        jr nc,.w
        push hl
        nextreg 0x07,0          ; speed: inside the hook: the copy is timed at 3.5 MHz
        ld hl,HW_ATTR
        ld d,h
        ld e,l
        ld bc,256
        ldir
        nextreg 0x07,3
        call hlib_line
        pop de
        or a
        sbc hl,de
        ld a,l
        cp 28
        ld a,1
        jr c,.s
        inc a
.s:     ld (v_cont),a
        ret

; ---- knocked out: the game calls the rows' loop of the scroll with a RET behind it -> the same rows, Layer 2 with them; the
; last row shows no figure while the picture is up (the ring's next row is not on show)
        MACRO HOPOUT next       ; HL and BC as before the loop's last addition: its registers and flags, B = 0
        ld a,1
        dec a
        add hl,bc
        pop bc
        ld b,0
        ld sp,(v_sp)
        jp next
        ENDM
h_hopu: ld (v_sp),sp
        ld sp,stk
        push bc
        HLIB_SPEED_IN_ABC v_spd2
        ld a,4
        ld (v_dir),a
        ld a,(v_cont)
        or a
        call z,probe
        call hlib_pace_open
        call below
        ld a,(v_oy)
        inc a
        cp 24
        jr nz,.u
        xor a
.u:     call scroly
        ld a,WINEND - 9
        call clip
        call rowsup
        call stepwait
        ld hl,HW_ATTR + 0x260   ; out: what the game's loop leaves, by its last instructions
        ld de,HW_ATTR + 0x260
        ld bc,32                ; not-address: a row
        HOPOUT SITE_LOCAL_SCROLL_UP_VIEW
h_hopd: ld (v_sp),sp
        ld sp,stk
        push bc
        HLIB_SPEED_IN_ABC v_spd2
        ld a,5
        ld (v_dir),a
        call hlib_pace_open
        call below
        ld a,(v_oy)
        call scroly
        ld a,WINEND - 1
        call clip
        call rowsdown
        call stepwait
        ld hl,HW_ATTR
        ld de,HW_ATTR
        ld bc,-32               ; not-address: a row
        HOPOUT SITE_LOCAL_SCROLL_DOWN_VIEW
clip:   nextreg 0x1C,1          ; the window's Layer 2 clip: lines 0 to A
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,a
        ret

; ---- the window goes blue on blue: Layer 2 off, the colours, the figures' cells cleared, Layer 2 on (empty); then the
; rest of the time of the game's loop
h_blue: ld (v_sp),sp
        ld sp,stk
        push af
        push bc
        push de
        HLIB_SPEED_IN_ABC v_spd2
        call hlib_pace_open
        ld de,0
.w:     push de                 ; not while the beam draws the window: half of it blue for a frame
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.b
        ld a,l
        cp WINEND
        jr nc,.b
        inc de
        ld a,d
        or e
        jr nz,.w                ; no line counter: go on
.b:     ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        ld hl,HW_ATTR
        ld de,HW_ATTR + 1
        ld bc,20 * 32 - 1
        ld (hl),9               ; the game's own value: ink 1 on paper 1
        ldir
        ld b,0                  ; the ring's cells: B = row, C = column
bl_r:   ld c,0
bl_c:   FLAGAT
        ld a,(hl)
        or a
neg_blue:
        jp z,bl_n
        ld (hl),0
        L2AT
        ex de,hl
        ld a,TRANS
        DUP 8
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        add hl,249
        EDUP
bl_n:   inc c
        bit 5,c
        jp z,bl_c
        inc b
        ld a,b
        cp 24
        jp nz,bl_r
        nextreg 0x53,PG3
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        ld hl,23200 / 14        ; not-address: 640 rounds of 36 T, 1/16 lines
        ld a,(v_spd2)
        call hlib_pace_wait
        CALLER v_spd2
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ld hl,HW_ATTR - 1
        bit 3,h
        jp SITE_LOCAL_BLUE + 10         ; not-address: after the game's loop

        INCLUDE "lib/hlib_pace.asm"
HLIB_VREAD_TAB EQU vtab
        INCLUDE "lib/hlib_vread.asm"
vtab:   ds 460,0                ; the patched places and their original bytes (the build writes them)
code_end:
        ASSERT code_end <= 0x3D00       ; not-address: the ROM's letters

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,L2PG
        ld b,6
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),TRANS
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        xor a
.c:     nextreg 0x41,a
        inc a
        jr nz,.c
        nextreg 0x43,0
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,L2PG/2
        nextreg 0x14,TRANS
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's window
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,WINEND - 1
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
        ret
setup_end:

        SAVEBIN "csc_page.bin",ORGP,code_end-ORGP
        SAVEBIN "csc_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

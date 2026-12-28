; Magnetron (Firebird 1988): the droids, shots and bursts in colours of their own on Layer 2, in the game's order.
; Engine nexclash/magnetron.py, facts games/magnetron.md, places docs/sites/magnetron.json (SITE_* names).
;
; For every figure that moved the game makes a window of 32 dots by up to 40 lines: the clean room, then every figure of its list
; that reaches into it, back to front, piece by piece; then it copies the window to the screen. h_main, h_play, h_part and h_plate
; stand for the CALLs of its piece plotter: the piece is not drawn but noted, and the time the plotter would have taken is worked
; out. h_show stands for the CALL of the copy: it puts the noted figures on the hidden one of two Layer 2 pictures, waits out the
; rest of the plotter's time, lets the game copy the (figureless) window and shows the hidden picture. h_page, h_room: the game
; wipes or redraws the view: Layer 2 off. h_shell: the record made next is the body the player left behind. h_flash, h_calm: the
; whole view flashes when the player is hit, and stops.
;
; Memory: the code is in the alternate 48K ROM (slot 1). While a hook works with interrupts off: slot 0 the data page, slot 2 the
; pictures, slots 5 to 7 the Layer 2 picture. The plotter has interrupts off too, so the game loses no more of them than it did.
; Time: v_debt = T of the original not yet spent, in units of 8 T.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x3000              ; not-address: in the MMU slot 1 window, behind the ROM bytes that the game's clearing of its room runs over
PG_DATA EQU 25                  ; not-address: Next page of the data (24: the alternate ROM image)
PG_L2   EQU 32                  ; not-address: 32-35 picture A, 36-39 picture B (128 lines each)
PG_ART  EQU 42                  ; not-address: the pictures
ART     EQU 0x4000              ; not-address: the MMU slot 2 window
WIN     EQU 0xA000              ; not-address: the MMU slot 5 window
COLS    EQU 18                  ; a picture with its margin
CUT     EQU 0xFF                ; in a part of the player: clears the figure's own dots under it
LINES   EQU 128                 ; the view
WIDE    EQU 32                  ; a window
MAXN    EQU 40
FIRSTPL EQU 0x8080              ; not-address: the game's table of pictures
ENTRIES EQU 159
PLATES  EQU 160                 ; numbers of the class plates' pictures
; the data page, seen in slot 0
v_debt  EQU 0x100
v_back  EQU 0x102               ; the first page of the hidden picture
v_miss  EQU 0x103               ; pieces drawn by the game for want of a picture
v_on    EQU 0x104               ; Layer 2 is on show
v_dirty EQU 0x105               ; bit 0 picture A, bit 1 picture B: to be wiped whole before use
v_pend  EQU 0x106               ; the last window is on the shown picture only
v_px    EQU 0x107               ; its place and lines
v_py    EQU 0x108
v_pr    EQU 0x109
v_mode  EQU 0x10A
v_id    EQU 0x10B
v_place EQU 0x10C
v_n     EQU 0x10E               ; pieces noted
v_cyan  EQU 0x10F
v_at    EQU 0x110               ; where the next one is noted
v_sp    EQU 0x112
v_sum   EQU 0x114
v_x     EQU 0x116
v_y     EQU 0x117
v_rows  EQU 0x118
v_base  EQU 0x119
v_wide  EQU 0x11B
v_pass  EQU 0x11C               ; the pass in which the left body was listed
v_shell EQU 0x11D               ; its record, 8 bytes
v_flash EQU 0x125
v_inks  EQU 0x128               ; line and inside of the player, of his left body
v_which EQU 0x12E
v_mark  EQU 0x12F
v_fill  EQU 0x130
v_cuts  EQU 0x131
v_mx    EQU 0x132               ; M1 cycles of the column now worked out
v_m     EQU 0x133               ; M1 cycles the plotter takes for the picture, mod 256
v_r     EQU 0x134               ; R as read at the hook's entry
v_may   EQU 0x12C               ; 0: the figures do not flash (a painter's choice)
LIST    EQU 0x140               ; per piece: number, flags, x, line in the window
COST    EQU 0x200               ; per place in the window: T of a line, T of the rest above 696
COSTM   EQU 0x260               ; per place in the window: M1 cycles of a line, and of the rest of a column
PAL     EQU 0x300               ; not-address: a place in the data page
RECS    EQU 0x400               ; per picture: page (0xFF none, 0 empty), place (2), lines, first line, flags alone, number in the left body's colour, 0
F_FIRST EQU 7                   ; flags: the first piece of a player, a further piece of him, a plate
F_PART  EQU 6
F_PLATE EQU 5
F_CUTS  EQU 6                   ; in a picture's flags: it cuts
; the hooks' own time in units of 8 T
OWN_PIECE EQU 55                ; a piece looked up and its time worked out
OWN_COL EQU 44                  ; T at 3.5 MHz of the M1 count of a column, taken off the original's time
OWN_SHOW EQU 167                ; a window: cleared, shown
OWN_SYNC EQU 13                 ; a line taken over from the shown picture
OWN_DRAW EQU 25                 ; a piece drawn ...
OWN_LINE EQU 9                  ; ... and a line of it
OWN_CUT EQU 18                  ; ... and one of a part that cuts
OWN_WIPE EQU 3520
OWN_OFF EQU 60
OWN_FLASH EQU 260

; R: the game takes its random numbers from it (card patch.preserve-r), so each hook returns with the R the replaced code leaves.
; R is read once, behind the hook's DI; R at the end = what was read + these (bit 7 kept). The verify compares R at every return.
R_PIECE EQU -23                 ; plus the plotter's own M1 cycles (v_m)
R_MISS  EQU -22                 ; the plotter runs itself
R_SHOW  EQU -5                  ; before the game's copy, and behind it
R_OFF   EQU -24                 ; h_page and h_room
R_SHELL EQU -6
R_FLASH EQU -8
R_CALM  EQU -5
; A = R as read -> C = R to set: A + k in bits 6:0, bit 7 as read
        MACRO RSET k
        ld c,a
        add a,k
        xor c
        and 0x7F
        xor c
        ld c,a
        ENDM

        ORG ORGP
; ---------------------------------------------------------------- the game's piece plotter is called: HL = where the picture's address stands
h_play: ld a,1 << F_FIRST
        jr piece
h_part: ld a,1 << F_PART
        jr piece
h_plate: ld a,1 << F_PLATE
        jr piece
h_main: xor a
        nop                     ; as many M1 cycles as the other three
piece:  di
        ex af,af'
        call fast
        push af
        ld a,r
        ld (v_r),a
        ex af,af'
        call .do
        jr c,.miss
        ld a,(v_m)
        ld c,a
        ld a,(v_r)
        ld b,a
        add a,c
        add a,R_PIECE
        xor b
.neg_rpiece: and 0x7F
        xor b
        ld c,a
        nextreg 0x50,0xFF
        pop af
.neg_speed: nextreg 0x07,a
        ld a,c
        ld r,a
        ei
        ret
; no picture: the game draws it as it always did
.miss:  ld hl,v_miss
        inc (hl)
        ld a,(v_r)
.neg_rmiss: RSET R_MISS
        ld hl,(v_place)
        nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        ld a,c
        ld r,a
        jp SITE_LOCAL_PLOT_ENTRY
.do:    ld (v_mode),a
        ld (v_place),hl
        bit F_PLATE,a
        jr nz,.plate
        ld de,0x10000 - FIRSTPL
        add hl,de
        ccf
        ret c
        srl h
        rr l
        ret c
        ld a,h
        or a
        scf
        ret nz
        ld a,l
        cp ENTRIES
        ccf
        ret c
        jr .have
.plate: ld hl,(SITE_LOCAL_WALK_PLACE)
        dec hl
        ld a,(hl)
        srl a
        ret c
        cp 32
        ccf
        ret c
        add a,PLATES
.have:  ld (v_id),a
        call record
        ld a,(hl)
        cp 0xFF
        scf
        ret z
        ld a,(v_n)
        cp MAXN
        ccf
        ret c
        push hl
        call owe
        ld de,OWN_PIECE
        call spend
        pop hl
        ld a,(v_mode)
        and 1 << F_PART | 1 << F_PLATE
        jr nz,.known
        call shell              ; a figure's first piece: is it the body left behind?
.known: ld a,(hl)
        or a
        ret z                   ; the empty picture
        add hl,4
        ld b,(hl)               ; B = its first line
        inc hl
        ld a,(v_mode)
        or a
        jr nz,.mode
        ld a,(hl)               ; one of the player's pictures on its own
        ld (v_mode),a
.mode:  inc hl
        ld a,(v_cyan)
        or a
        jr z,.own
        ld a,(hl)
        or a
        jr z,.own
        ld (v_id),a
.own:   ld hl,(SITE_LOCAL_PIECE_X)
        ld de,0x10000 - 9       ; not-address: nine back: the margin
        add hl,de
        ld a,h                  ; in the window at all? -17 to 31
        or a
        jr z,.right
        inc a
        ret nz
        ld a,l
        cp 0x100 - COLS + 1
        ccf
        ret nc
        jr .in
.right: ld a,l
        cp WIDE
        ret nc
.in:    ld c,l
        ld a,(SITE_LOCAL_PIECE_Y)
        add a,b
        ld b,a
        ld hl,(v_at)
        ld a,(v_id)
        ld (hl),a
        inc l
        ld a,(v_mode)
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        ld (hl),b
        inc hl
        ld (v_at),hl
        ld hl,v_n
        inc (hl)
        or a
        ret
; 28 MHz and the data page -> A = the speed there was
fast:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        nextreg 0x50,PG_DATA
        ret
; A = number of a picture -> HL = its row. DE lost
record: ld e,a
        ld d,8
        mul d,e
        ld hl,RECS
        add hl,de
        ret
; is the record now drawn the left body's? -> v_cyan. HL kept
shell:  push hl
        xor a
        ld (v_cyan),a
        ld a,(SITE_LOCAL_WALK_PASSES)
        ld hl,v_pass
        cp (hl)
        jr nz,.no
        ld hl,(SITE_LOCAL_WALK_PLACE)
        ld de,0x10000 - 7       ; not-address: back to the record's first byte
        add hl,de
        ld de,v_shell
        ld b,8
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc hl
        inc de
        djnz .c
        ld a,1
        ld (v_cyan),a
.no:    pop hl
        ret

; ---------------------------------------------------------------- time
; what the plotter takes for the picture at (v_place) -> v_debt
owe:    ld a,9                  ; the plotter's header, its EI and RET
        ld (v_m),a
        ld hl,55
        ld (v_sum),hl
        ld hl,(v_place)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(hl)
        inc hl
.col:   push bc
        ld a,(hl)
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        ld bc,(SITE_LOCAL_PIECE_X)
        ex de,hl
        add hl,bc
        add hl,7
        ex de,hl                ; DE = its place in the window
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        and 63
        add hl,a
        push hl                 ; the next column
        ld a,29                 ; M1 of a column outside the window
        ld (v_mx),a
        ld hl,210
        inc d
        dec d
        jp nz,.add
        ld a,e
        cp 39
        jp nc,.add
        xor a
        ld (v_mx),a
        ld a,b
        and 63
        jp z,.end
        ld d,a                  ; D = its lines
        ld hl,696
        bit 7,b
        jr z,.lit
        ld l,low (696 + 8)
        ld a,1                  ; one M1 more for a picture that clears dots
        ld (v_mx),a
.lit:   ld a,(SITE_LOCAL_PIECE_LINES)
        ld b,a
        ld a,(SITE_LOCAL_PIECE_Y)
        add a,c
        cp b
        jr nc,.top
        add a,d                 ; first line inside
        jr c,.low
        cp b
        jr c,.rows
.low:   sub d                   ; cut at the bottom
        ld c,a
        ld a,b
        sub c
        ld d,a
        dec hl
        dec hl
        dec hl
        ld a,(v_mx)             ; cut at the bottom: two M1 less
.neg_rlow: add a,-2
        ld (v_mx),a
        jr .rows
.top:   add a,d
        jr nc,.none
        jr z,.just
        ld d,a
        ld c,74
        cp b
        jr c,.t2
        ld d,b
        ld c,71
.t2:    ld a,c
        add hl,a
        sub 60                  ; begins above the window: 14 M1 more, 12 when cut at the bottom too
        ld c,a
        ld a,(v_mx)
        add a,c
        ld (v_mx),a
.rows:  ld a,e
        add a,a
        ld bc,COSTM
        add bc,a
        ld a,(bc)
        push de
        ld e,a
        mul d,e
        ld a,(v_mx)
        add a,e
        ld e,a
        inc bc
        ld a,(bc)
        add a,e
        ld (v_mx),a
        pop de
        ld a,e
        add a,a
        ld bc,COST
        add bc,a
        ld a,(bc)
        ld e,a
        mul d,e
        add hl,de
        inc bc
        ld a,(bc)
        add hl,a
        jr .add
.none:  add hl,0x10000 - (696 - 436)    ; not-address: less than a drawn one
        ld a,(v_mx)
        add a,62
        ld (v_mx),a
        jr .add
.just:  add hl,0x10000 - (696 - 446)    ; not-address: less than a drawn one
        ld a,(v_mx)
        add a,63
        ld (v_mx),a
.add:   ld a,(v_m)
        ld c,a
        ld a,(v_mx)
        add a,c
        ld (v_m),a
        ld bc,(v_sum)
        add hl,bc
        add hl,0x10000 - OWN_COL        ; not-address: this column's own time
        ld (v_sum),hl
        pop hl
        pop bc
        dec b
        jp nz,.col
        jr .sum
.end:   ld a,(v_m)
.neg_rend: add a,48
        bit 7,b                 ; a column that clears is told apart before the end is seen: one M1 more
        jr z,.ends
        inc a
.ends:
        ld (v_m),a
        ld hl,340               ; a column without lines ends the picture
        ld bc,(v_sum)
        add hl,bc
        ld (v_sum),hl
        pop hl
        pop bc
.sum:   ld de,(v_sum)
        add de,4
        ld b,3
        bsrl de,b
        ld hl,(v_debt)
        add hl,de
        ld (v_debt),hl
        ret
; DE times 8 T spent. HL lost
spend:  ld hl,(v_debt)
        or a
        sbc hl,de
        ld (v_debt),hl
        ret

; ---------------------------------------------------------------- the window is ready: the game copies it
h_show: di
        ld a,r
        push af
        call fast
        push af
        push ix
        call compose
        pop ix
        ld hl,(v_debt)
        ld a,h
        rla
        jr c,.late
        ld a,l
        and 3
        ld (v_debt),a
        xor a
        ld (v_debt + 1),a
.late:  nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        bit 7,h
        jr nz,.copy
        ld de,0x10000 - 4       ; not-address: four units a round
.neg_wait:
.w:     add hl,de               ; 32 T a round; interrupts stay off as in the plotter
        nop
        ld a,0
        jp c,.w
.copy:  pop af
.neg_rcopy: RSET R_SHOW
        ld a,c
        ld r,a
        ei
.neg_copy: call SITE_LOCAL_COPY_ENTRY
        di
        ld a,r
        push af
        call fast
        push af
        ld a,(v_back)
        ld b,a
        srl a
        nextreg 0x12,a          ; the hidden picture is on show
        ld a,b
.neg_flip: xor PG_L2 ^ (PG_L2 + 4)
        ld (v_back),a
        ld a,1
        ld (v_on),a
        ld (v_pend),a
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        pop af
.neg_rshow: RSET R_SHOW
        ld a,c
        ld r,a
        ei
        ret
compose: ld a,(SITE_LOCAL_WINDOW_CELL)
        add a,a
        add a,a
        add a,a
        ld (v_x),a
        ld a,(SITE_LOCAL_WINDOW_LINE)
        ld (v_y),a
        ld b,a
        ld a,LINES
        sub b
        ld b,a
        ld a,(SITE_LOCAL_PIECE_LINES)
        inc a                   ; a line more: the margin under the figures' feet
        cp b
        jr c,.fits
        ld a,b
.fits:  ld (v_rows),a
        ld de,OWN_SHOW
        call spend
; the hidden picture: wiped if need be, and the last window taken over
        call dirtybit
        ld hl,v_dirty
        and (hl)
        jr z,.clean
        xor (hl)
        ld (hl),a
        call wipe
.clean: ld a,(v_pend)
.neg_sync: or a
        call nz,sync
        call here
        call clear
        ld a,(v_n)
        or a
        jr z,.none
        ld b,a
        ld hl,LIST
.next:  push bc
        push hl
        inc l
        bit F_FIRST,(hl)
        jr z,.body
; a player: the lines round all his pieces first, then the pieces
        dec l
.line:  push hl
        push bc
        ld a,1
        call draw
        pop bc
        pop hl
        add hl,4
        dec b
        jr z,.lined
        inc l
        ld a,(hl)
        dec l
        and 1 << F_PART
        jr nz,.line
.lined: pop hl
        push hl
.body:  pop hl
        push hl
        xor a
        call draw
        pop hl
        add hl,4
        pop bc
        dec b
        jr nz,.next
.none:  xor a
        ld (v_n),a
        ld hl,LIST
        ld (v_at),hl
        ld hl,(v_x)
        ld (v_px),hl
        ld a,(v_rows)
        ld (v_pr),a
; the game's own paging, but for the data page
back:   nextreg 0x52,10
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        ret
; -> A = the hidden picture's bit in v_dirty
dirtybit: ld a,(v_back)
        and 4
        ld a,1
        ret z
        inc a
        ret
; the picture that begins with page A at line (v_y): slots 5 to 7, v_base
here:   ld a,(v_back)
map:    ld c,a
        ld a,(v_y)
        ld b,a
        swapnib
        and 15
        srl a
        add a,c
        nextreg 0x55,a
        inc a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld a,b
        and 31
        or high WIN
        ld h,a
        ld a,(v_x)
        ld l,a
        ld (v_base),hl
        ret
; the window's place there
clear:  ld (v_sp),sp
        ld hl,(v_base)
        ld de,WIDE
        add hl,de
        ld de,0
        ld a,(v_rows)
        ld b,a
.neg_clear:
.r:     ld sp,hl
        DUP WIDE / 2
        push de
        EDUP
        inc h
        djnz .r
        ld sp,(v_sp)
        ret
; the whole hidden picture
wipe:   ld de,OWN_WIPE
        call spend
        ld (v_sp),sp
        ld de,0
        ld a,(v_back)
        ld c,4
.p:     nextreg 0x57,a
        ld sp,0                 ; behind slot 7
        ld b,0
.r:     DUP 16
        push de
        EDUP
        djnz .r
        inc a
        dec c
        jr nz,.p
        ld sp,(v_sp)
        ret
; the last window from the shown picture to the hidden one
sync:   xor a
        ld (v_pend),a
        ld a,(v_pr)
        ld e,a
        ld d,OWN_SYNC
        mul d,e
        call spend
        ld hl,(v_x)
        push hl
        ld hl,(v_px)
        ld (v_x),hl
        call here
        ex de,hl
        ld a,(v_back)
        xor PG_L2 ^ (PG_L2 + 4)
        ld c,a
        ld a,(v_y)
        swapnib
        and 15
        srl a
        add a,c
        ld c,a                  ; the page read from
        nextreg 0x52,a
        ld a,d
        and 31
        or high ART
        ld h,a
        ld l,e
        ld a,(v_pr)
        ld b,a
.r:     push bc
        push de
        push hl
        DUP WIDE
        ldi
        EDUP
        pop hl
        pop de
        pop bc
        inc d
        inc h
        ld a,h
        cp high ART + 32
        jr nz,.same
        ld h,high ART
        inc c
        ld a,c
        nextreg 0x52,a
.same:  djnz .r
        pop hl
        ld (v_x),hl
        ret

; a noted piece at HL; A = 0 the piece, 1 the line round it
draw:   ld (v_which),a
        ld a,(hl)
        inc l
        ld b,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        push de                 ; its place in the window: x E, line D
        push bc
        ld c,a
        call record
        ld a,(hl)
        inc hl
        nextreg 0x52,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)               ; B = its lines
        inc hl
        inc hl
        ld a,(hl)
        and 1 << F_CUTS
        ld (v_cuts),a
        ex de,hl                ; HL = its dots
        ld a,c
        cp PLATES + 32
        ld de,(v_inks)
        jr c,.white
        ld de,(v_inks + 2)
.white: ld a,e
        ld (v_mark),a
        ld a,d
        ld (v_fill),a
        ld a,(v_which)
        or a
        jr z,.dots
        ld e,b
        ld d,COLS
        mul d,e
        add hl,de               ; the line's picture is behind it
.dots:  pop de                  ; its number and flags
        pop de
        bit 7,d
        jr z,.in
        ld a,d                  ; begins above the window
        neg
        cp b
        ret nc
        push de
        ld e,a
        ld d,COLS
        mul d,e
        add hl,de
        pop de
        ld a,d
        add a,b
        ld b,a
        ld d,0
.in:    ld a,(v_rows)
        sub d
        ret c
        ret z
        cp b
        jr nc,.whole
        ld b,a
.whole: ld a,COLS
        bit 7,e
        jr z,.left
        add a,e                 ; begins left of it
        push de
        ld d,a
        ld a,e
        neg
        add hl,a
        ld a,d
        pop de
        ld e,0
        jr .width
.left:  ld a,WIDE
        sub e
        cp COLS
        jr c,.width
        ld a,COLS
.width: ld (v_wide),a
        push hl
        ld hl,(v_base)
        add hl,de
        ex de,hl
        pop hl
        push bc
        push hl
        push de
        ld a,(v_which)
        dec a
        ld d,OWN_LINE
        jr z,.fast
        ld a,(v_cuts)
        or a
        jr z,.fast
        ld d,OWN_CUT
.fast:  ld e,b
        mul d,e
        add de,OWN_DRAW
        call spend
        pop de
        pop hl
        pop bc
        ld ixl,b
        ld a,(v_wide)
        ld ixh,a
        ld a,(v_which)
        or a
        jr nz,.solid
        ld a,(v_cuts)
        or a
        jr nz,.parts
.solid:
.r:     push de
        ld b,0
        ld c,ixh
        xor a
        ldirx
        pop de
        ld a,COLS
        sub ixh
        add hl,a
        inc d
        dec ixl
        jr nz,.r
        ret
.parts: ld a,(v_mark)
        ld c,a
.row:   push de
        ld b,ixh
.p:     ld a,(hl)
        inc hl
        or a
        jr z,.n
        cp CUT
        jr nz,.w
        ld a,(de)
        or a
        jr z,.n
        cp c                    ; the line round him stays
        jr z,.n
        ld a,(v_fill)
.w:     ld (de),a
.n:     inc e
        djnz .p
        pop de
        ld a,COLS
        sub ixh
        add hl,a
        inc d
        dec ixl
        jr nz,.row
        ret

; ---------------------------------------------------------------- the view is wiped or drawn anew: no figures
h_page: call off
        ld hl,0x0040            ; not-address: what stood here: a way from line to line
        ret
h_room: call off
        di
        ld (SITE_LOCAL_ROOM_STACK),sp
        jp SITE_LOCAL_ROOM_GOES
off:    push af
        push bc
        push de
        push hl
        ld a,i                  ; interrupts on or off: read twice, as one that comes in the first read makes it say off
        jp pe,.on
        ld a,i
        jp .sure
.on:    nop                     ; three M1 cycles on either way
        nop
        nop
.sure:  push af
        di
        ld a,r
        push af
        call fast
        push af
        xor a
        ld (v_n),a
        ld hl,LIST
        ld (v_at),hl
        ld a,(v_on)
        or a
        jr z,.was
        ld bc,HW_PORT_LAYER2
        xor a
.neg_off: out (c),a
        ld (v_on),a
        ld (v_pend),a
        ld a,3
        ld (v_dirty),a
        ld de,OWN_OFF
        call spend
        call calm
.was:   nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        pop af
.neg_roff: RSET R_OFF
        pop af
        ld a,c
        ld r,a
        pop hl
        pop de
        pop bc
        jp po,.no
        pop af
        ei
        ret
.no:    pop af
        nop
        ret

; ---------------------------------------------------------------- the body the player left behind is listed next
h_shell: ld (SITE_LOCAL_SHELL_FLAGS),a
        di
        ld a,r
        push af
        call fast
        push af
        ld hl,SITE_LOCAL_RECORD
        ld de,v_shell
        ld bc,7
        ldir
        ld a,0xFF               ; no plate: the game writes this next
        ld (de),a
        ld a,(SITE_LOCAL_WALK_PASSES)
.neg_shell: ld (v_pass),a
        nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        pop af
.neg_rshell: RSET R_SHELL
        ld a,c
        ld r,a
        ei
        ret

; ---------------------------------------------------------------- hit: every cell of the view in the ink of A, the figures too
h_flash: push af
        ld e,a
        di
        ld a,r
        push af
        call fast
        push af
        ld a,(v_may)
.neg_flash: or a
        jr z,.not
        ld a,e
        ld hl,INKS
        bit 6,a
        jr z,.dark
        ld l,low (INKS + 8)
.dark:  and 7
        add a,l
        ld l,a
        ld c,(hl)               ; the ink as a palette colour
        ld a,(v_flash)
        or 0x50                 ; not-address: write the second Layer 2 palette, show the one now on show
        nextreg 0x43,a
        nextreg 0x40,0
        ld hl,PAL
        ld b,0
.e:     ld a,(hl)
        inc hl
        or a
        jr z,.put
        cp 0xE3
        jr z,.put
        ld a,c
.put:   nextreg 0x41,a
        djnz .e
        nextreg 0x43,0x14
        ld a,4
        ld (v_flash),a
        ld de,OWN_FLASH
        call spend
.not:   nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        pop af
.neg_rflash: RSET R_FLASH
        ld a,c
        ld r,a
        ei
        pop af
        jp SITE_LOCAL_VIEW_FILL
h_calm: di
        ld a,r
        push af
        call fast
        push af
        call calm
        nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
        pop af
.neg_rcalm: RSET R_CALM
        ld a,c
        ld r,a
        ei
        jp SITE_LOCAL_ROOM_COLOURS
calm:   xor a
        ld (v_flash),a
.neg_calm: nextreg 0x43,0x10
        ret
        ALIGN 16
INKS:   DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6     ; not-address: RRRGGGBB, dark and bright
        DB 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
code_end:

; ---------------------------------------------------------------- start-up, run by the loader stub
        ORG 0xD000              ; not-address: the stub's setup origin
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        nextreg 0x55,PG_DATA
        ld hl,SETUP_WINDOW + PAL
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,LINES - 1
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA; it is shown with the first window
        ret
setup_end:
        SAVEBIN "magn_code.bin",ORGP,code_end-ORGP
        SAVEBIN "magn_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

; Operation Wolf (Ocean 1988, 128K): soldiers, vehicles, items, blasts and the sight in their own colours on Layer 2, drawn in the
; game's own order. Engine nexclash/operation_wolf.py, facts games/operation_wolf.md, places docs/sites/operation_wolf.json (SITE_*).
;
; Every pass the game copies its buffer to the screen (the view, 23 x 20 cells), draws the landscape into the buffer again, then
; the figures from far to near and the sight. The hooks draw figures and sight on a hidden Layer 2 picture instead; the buffer keeps
; the landscape. While the next pass's copy is at its last rows, behind the beam, the hidden picture is shown.
;   h_pass   the figures begin: the hidden picture's old figures are wiped
;   h_fig    the plotter: a ready coloured picture. The waiting aeroplane is landscape: the game draws it, and it cuts what is behind it
;   h_sight  the sight, then the rest of the original's time is waited out
;   h_row    the end of each row of the copy: after row 15 the pictures change places
;   h_fade, h_clear  the view goes black: the figures go with it
;   h_dis    a line of the dissolving view: the same dots go from the figures
;   h_bank   the game's memory bank, without the port that would take this page away
;
; Memory: this page is always in slot 1 (RAM; the game never reads or runs 0x2000-0x3FFF). Pictures come from slot 0, Layer 2 lies
; in slots 2-6, both only inside a hook. The game has its interrupts off at every such place.
; Time: all drawing runs at 28 MHz. v_debt counts what the original's code would take more, in units of 3 T.
; R: the game makes its random numbers of it, so every hook leaves it as the original's code would (v_r).
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
WIN     EQU 0x4000              ; not-address: Layer 2's window, slots 2-6
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_L2   EQU 32                  ; not-address: 32-37 picture A, 38-43 picture B, 44-49 always empty
COLUMN  EQU 6                   ; the view's first column and line in the buffer
LINE    EQU 32
LINES   EQU 160
WIDE    EQU 23                  ; its columns
UNIT    EQU 3                   ; T of a unit of time
HOLD    EQU 21                  ; T of a round of the waiting loop
NRECT   EQU 20                  ; figures a picture may hold (the game has 16 and the sight)
FLIPROW EQU 6                   ; the copy's row counter at the end of its row 15 of 20
; what the hooks take besides, in units of the original's time (measured)
T_FIG   EQU 130
T_HOLE  EQU 760
T_SIGHT EQU 150
T_PASS  EQU 535

        ORG ORGP
; by the bytes of a row: time and opcode fetches of the original for a round of its loop (two rows; one when 1 byte wide), fetches
; besides, the hook's time for a row drawn and for a row wiped
costs:  ds 8,0
.w = 1
        DUP 9
        IF .w == 1
.lt = 67
.lr = 10
        ELSE
        IF .w == 8
.lt = 607
.lr = 100
        ELSE
        IF .w == 9
.lt = 698
.lr = 116
        ELSE
.lt = 72 * .w + 49
.lr = 12 * .w + 7
        ENDIF
        ENDIF
        ENDIF
        db .lt / UNIT, .lr
        IF .w == 9
        db 5
        ELSE
        db 6
        ENDIF
        db ((8 * .w + 2) * 16 + 44) * 10 / 64 / UNIT + 1
        db ((8 * .w + 2) * 11 / 2 + 38) * 10 / 64 / UNIT + 1
        ds 3,0
.w = .w + 1
        EDUP
        ALIGN 256
pal:    ds 256,0xE3             ; not-address: Layer 2 colours by entry (the build writes them)
dirs:   ds 6 * 128 * 3,0        ; per scene and picture number: page (0: none), address (the build writes them)
sights: ds 3 * 3,0              ; the sight's three pictures, the same way
rects:  ds NRECT * 4 * 2,0      ; what each picture holds: behind its first row's last dot, bytes a row, rows
counts: db 0,0                  ; how many
v_hid:  db 0                    ; the picture being drawn, 0 A, 1 B
v_page: db PG_L2                ; its first page
v_bank: db 0                    ; what slot 6 holds: twice the game's bank
v_spd:  db 0                    ; the caller's speed
v_r:    db 0
v_debt: dw 0
v_sp:   dw 0
v_place: dw 0
v_size: db 0                    ; 4 x bytes a row, and rounds of the original's loop: together
v_loop: db 0
v_w:    db 0
v_rows: db 0
v_art:  db 0
v_src:  dw 0
v_back: dw 0
v_stray: db 0                   ; an option: 1: figures run round the buffer's edge as the original's
v_hole: db 0                    ; not 0: landscape: it goes into the buffer, and hides the figures behind it
regs:   ds 20,0                 ; the start-up tail's register block
        ds 64,0
stack:

; ---------------------------------------------------------------- in and out
; at an entry: AF is free, R is in A. The speed first: everything at 3.5 MHz costs six times as much
        MACRO ENTER
        nextreg 0x07,3
        ld (v_r),a
        ld (v_sp),sp
        ld sp,stack
        push ix
        push bc
        push de
        push hl
        ENDM
; the caller's speed: looked at once a pass
b_in:   push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        nextreg 0x07,3
        pop bc
        ret
; the caller's speed and R come back
        MACRO LEAVE after
        pop hl
        pop de
        pop bc
        pop ix
        ld sp,(v_sp)
        ld a,(v_spd)
        nextreg 0x07,a
        ld a,(v_r)
        ld r,a
        jp after
        ENDM
; R as the original's code would leave it: A fetches on from the hook's place, less 4 for the way in and out. Bit 7 stays
addr:   ld hl,v_r
        add a,(hl)
.neg_r: sub 4
        xor (hl)
        and 0x7F
        xor (hl)
        ld (hl),a
        ret
; HL units more (or fewer) than the original has them. DE lost
owe:    ld de,(v_debt)
        add hl,de
        ld (v_debt),hl
        ret
; HL units of the hook's own time at 28 MHz: more of the caller's when he is faster. A, DE lost
spent:  ld a,(v_spd)
        or a
        jr z,.z
.s:     add hl,hl
        dec a
        jr nz,.s
.z:     ex de,hl
        ld hl,(v_debt)
        or a
        sbc hl,de
        ld (v_debt),hl
        ret
; Layer 2 in slots 2-6, the hidden picture
        MACRO WINDOW
        ld a,(v_page)
        nextreg 0x52,a
        inc a
        nextreg 0x53,a
        inc a
        nextreg 0x54,a
        inc a
        nextreg 0x55,a
        inc a
        nextreg 0x56,a
        ENDM
unmap:  nextreg 0x50,0xFF
        nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,5
        ld a,(v_bank)
.neg_bank: nextreg 0x56,a
        ret

; ---------------------------------------------------------------- the figures begin
h_pass: ld a,r
        ld (v_r),a
        ld (v_sp),sp
        ld sp,stack
        push ix
        push bc
        push de
        push hl
        call b_in
        ld hl,0x10000 - T_PASS
        ld (v_debt),hl
        ld a,(v_hid)
        ld hl,counts
        add hl,a
        ld b,(hl)
.neg_wipe: ld (hl),0
        inc b
        dec b
        jp z,.none
        ld hl,rects
        or a
        jr z,.a
        ld hl,rects + NRECT * 4
.a:     WINDOW
.r:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)               ; bytes a row
        inc hl
        ld b,(hl)               ; rows
        inc hl
        push hl
        push de
        ld a,c                  ; its time
        and 0xF8                ; not-address: a mask: 8 x w, the table's row
        add a,low costs + 4
        ld l,a
        ld h,high costs
        ld e,(hl)
        ld d,b
        mul d,e
        ex de,hl
        call spent
        pop de
        ld a,c
        srl a                   ; pushes a row
        ld l,a
        ld a,low (.end)
        sub l
        ld l,a
        ld h,high (.end)
        jr nc,.h
        dec h
.h:     ld (.jump + 1),hl
        ex de,hl
        ld a,b
        ld (.keep + 1),sp
        ld de,0
.row:   ld sp,hl
.jump:  jp .end
        DUP 37
        push de
        EDUP
.end:   inc h
        dec a
        jp nz,.row
.keep:  ld sp,0x0000
        pop hl
        pop bc
        djnz .r
        call unmap
.none:  xor a
        call addr
        LEAVE pass_on
pass_on: ld c,6
        jp SITE_LOCAL_PASS_BEGIN + 3

; ---------------------------------------------------------------- a figure
h_fig:  ld a,r
        ENTER
        ld h,b
        ld (v_size),hl
        ld (v_place),de
        xor a
        ld (v_hole),a
        ld a,(SITE_LOCAL_VAR_SCENE)
        ld d,a
        ld e,192                ; not-address: half a scene's part of the table
        mul d,e
        ex de,hl
        add hl,hl
        ld de,dirs
        add hl,de
        ld a,(iy + 1)
        and 3
        add a,(iy + 0)
        and 0x7F
        add hl,a
        add hl,a
        add hl,a
        ld a,(hl)
        or a
        jp z,.old               ; no ready picture: the original's
        cp 128
        jr c,.fig
        and 0x7F
        ld (v_hole),a
.fig:   ld (v_art),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_src),de
        ld hl,T_FIG
        xor a                   ; nothing to add
        call time
        call addr
        ld a,(v_hole)
        or a
        call nz,hole
        jr c,.done
        call draw
.done:
.neg_speed:
        LEAVE SITE_LOCAL_PLOT_DONE
.old:   xor a                   ; the original's plotter: R as if there were no hook
        call addr
        pop hl
        pop de
        pop bc
        pop ix
        ld sp,(v_sp)
        ld a,(v_spd)
        nextreg 0x07,a
        ld a,(v_r)
        ld r,a
        ld h,0x9A               ; not-address: the high byte of the plotter's table
        ld c,7
        jp SITE_LOCAL_PLOT_OBJECT + 4

; landscape among the figures (the waiting aeroplane): plotted into the buffer from the game's data, as the original does. -> carry:
; no figure stands behind it, so there is nothing to hide
hole:   ld hl,T_HOLE
        call spent
        ld hl,(v_sp)
        ld de,(v_place)
        ld a,(v_size)
        srl a
        srl a
        ld c,a                  ; bytes a row
        ld a,(v_loop)
        ld b,a
.two:   push bc
        ld b,c
.right: ld a,(de)
        and (hl)
        inc hl
        or (hl)
        inc hl
.neg_hole: ld (de),a
        inc e
        djnz .right
        dec e
        call .down
        ld b,c
.left:  ld a,(de)
        and (hl)
        inc hl
        or (hl)
        inc hl
        ld (de),a
        dec e
        djnz .left
        inc e
        call .down
        pop bc
        djnz .two
        ld a,(v_hid)
        ld hl,counts
        add hl,a
        ld a,(hl)
        cp 1
        ret
.down:  inc d
        ld a,d
        and 7
        ret nz
        ld a,e
        add a,32
        ld e,a
        ret c
        ld a,d
        sub 8
        ld d,a
        ret

; the original's time and fetches for the figure of v_size at v_place -> A = the fetches for addr; the time goes to v_debt, less HL
; units and what the drawing takes. A: added to the fetches (its way in and out)
time:   ld (.fix + 1),a
        call spent
        ld a,(v_size)
        add a,a
        ld hl,costs
        add hl,a
        push hl
        pop ix                  ; its row of the table
        ld a,(v_loop)
        ld d,a
        ld e,(ix + 0)
        mul d,e
        ld hl,12
        add hl,de
        ld a,(v_loop)
        ld d,a
        ld e,(ix + 1)
        mul d,e
        ld a,e
        add a,(ix + 2)
        ld c,a                  ; C = fetches without the steps over a cell's edge
; the steps: line & 7 + rows over 8; the third's edges among them have a carry, seen in the low byte as it stands then
        ld a,(v_loop)
        ld b,a
        ld a,(v_size)
        cp 4
        jr z,.one
        sla b
.one:   ld de,(v_place)
        srl a
        srl a
        dec a                   ; bytes a row - 1
        bit 0,d
        jr nz,.odd
        xor a
        jr .even
.odd:   cp 7
        jr z,.done              ; 8 bytes a row, an odd line: that routine never looks
.even:  add a,e
        rlca
        rlca
        rlca
        and 7
        ld e,a                  ; the cell row by the low byte
        ld a,d
        and 7
        add a,b
        rrca
        rrca
        rrca
        and 0x1F
        jr z,.done
        ld b,a                  ; steps
        add a,e
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a                  ; those with a carry
        ld a,b
        add a,a
        add a,b
        sub e
        ld d,a                  ; 3 x steps - carries
        ld a,c
        sub e
        sub e
        sub e
        add a,b
        add a,b
        add a,b
        add a,b
        add a,b
        add a,b
        add a,b
        ld c,a                  ; 7 fetches a step, 4 with a carry
        ld a,d
        add a,a
        add a,d
        ld d,0
        ld e,a                  ; 9 x steps - 3 x carries, and 3 1/3 x steps more: 37 and 27 T
        add hl,de
        ld a,b
        add a,a
        add a,b
        ld e,a
        add hl,de
.done:  push bc
        call owe
        pop bc
        ld a,c
.fix:   add a,0
        ret

; the picture v_art, v_src of size v_size at v_place, cut to the view
draw:   ld a,(v_size)
        add a,a
        add a,2
        ld (v_w),a              ; with its margin of a dot
        ld c,a
        ld a,(v_loop)
        ld b,a
        ld a,(v_size)
        cp 4
        jr z,.one
        sla b
.one:   ld a,b
        add a,2
        ld (v_rows),a
        ld de,(v_place)
        ld a,(v_stray)
        or a
.neg_stray: jr z,.near
        ld a,(v_size)
        srl a
        srl a
        ld l,a
        ld a,e
        and 31
        add a,l
        cp 33
        jp nc,stray
.near:  ld a,e
        and 31
        cp COLUMN + WIDE
        ret nc                  ; right of the view
        sub COLUMN
        ld h,0
        jr nc,.p
        dec h
.p:     ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
.neg_x: dec hl                  ; HL = first column, -49 to 175
        ld a,e
        rrca
        rrca
        and 0x38                ; not-address: a mask
        ld e,a
        ld a,d
        and 0x18                ; not-address: a mask
        add a,a
        add a,a
        add a,a
        or e
        ld e,a
        ld a,d
        and 7
        or e
        ld b,a
        ld a,(v_rows)
        ld e,a                  ; E = rows
        ld a,b
        sub LINE + 1
        jr nc,.top
        neg                     ; rows above the view
        cp e
        ret nc
        ld d,a
        ld a,e
        sub d
        ld b,a
        ld e,c
        mul d,e
        push hl
        ld hl,(v_src)
        add hl,de
        ld (v_src),hl
        pop hl
        ld e,b
        xor a
.top:   ld d,a                  ; D = line
        cp LINES
        ret nc
        add a,e
        jr c,.cut
        cp LINES + 1
        jr c,.low
.cut:   ld a,LINES
        sub d
        ld e,a
.low:   ld a,e
        ld (v_rows),a
        ld ixl,a
        ld b,d
        ld de,WIN
        add hl,de
        ld a,h
        add a,b
        ld h,a
        push hl                 ; its first dot
        ld a,(v_w)
        add hl,a
        ex de,hl
        call note
        ld a,(v_size)           ; the time of its rows
        add a,a
        ld hl,costs + 3
        add hl,a
        ld e,(hl)
        ld a,(v_rows)
        ld d,a
        mul d,e
        ex de,hl
        call spent
        ld a,(v_w)
        neg
        ld (.next + 2),a        ; 256 - its bytes
        ld a,(v_w)
        ld c,a
        ld b,0
        ld hl,.end
        or a
        sbc hl,bc
        sbc hl,bc
        ld (.row + 1),hl
        ld a,(v_art)
        nextreg 0x50,a
        WINDOW
        pop de
        ld hl,(v_src)
        xor a                   ; the transparent entry
.row:   jp .end
        DUP 74
        ldix
        EDUP
.end:
.next:  add de,0x0000
        dec ixl
        jp nz,.row
        jp unmap
; a rectangle of the hidden picture: DE = behind its first row, v_w bytes, v_rows rows
note:   ld a,(v_hid)
        ld hl,counts
        add hl,a
        ld c,(hl)
        inc (hl)
        ld hl,rects
        or a
        jr z,.a
        ld hl,rects + NRECT * 4
.a:     ld a,c
        add a,a
        add a,a
        add hl,a
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(v_w)
        ld (hl),a
        inc hl
        ld a,(v_rows)
        ld (hl),a
        ret

; ---- the option: a figure over the buffer's last column goes on as the original's plotter walks: along the row in the low byte
; alone, and over a cell's edge by the carry of where it stands. Dots of the game's picture only, byte by byte
stray:  ld a,(v_art)
        nextreg 0x50,a
        WINDOW
        ld hl,(v_src)
        ld a,(v_w)
        add hl,a
        inc hl                  ; the first dot inside the margin
        ld a,(v_size)
        srl a
        srl a
        ld c,a                  ; bytes a row
        ld de,(v_place)
        ld a,(v_rows)
        sub 2
        ld b,a
        ld ixh,0                ; 0: to the right, 1: to the left
.row:   push bc
        push hl
        ld b,c
        ld a,ixh
        or a
        jr z,.byte
        ld a,c                  ; the row's last byte first
        dec a
        add a,a
        add a,a
        add a,a
        add hl,a
.byte:  push de
        push hl
        push bc
        ld a,e
        and 31
        sub COLUMN
        jr c,.no
        cp WIDE
        jr nc,.no
        add a,a
        add a,a
        add a,a
        ld c,a                  ; column on Layer 2
        ld a,d
        sub high SITE_LOCAL_BUFFER
        cp 0x18                 ; not-address: behind the buffer
        jr nc,.no
        and 0x18                ; not-address: a mask
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        rrca
        rrca
        and 0x38                ; not-address: a mask
        or b
        ld b,a
        ld a,d
        and 7
        or b
        sub LINE
        jr c,.no
        cp LINES
        jr nc,.no
        add a,high WIN
        ld d,a
        ld e,c
        ld bc,8
        xor a
        DUP 8
        ldix
        EDUP
.no:    pop bc
        pop hl
        pop de
        ld a,ixh
        or a
        jr nz,.left
        inc e
        ld a,8
        add hl,a
        djnz .byte
        dec e
        jr .down
.left:  dec e
        add hl,-8
        djnz .byte
        inc e
.down:  pop hl
        pop bc
        inc d
        ld a,c
        cp 8
        jr nz,.test
        ld a,ixh                ; 8 bytes a row: every second row only
        or a
        jr z,.nostep
.test:  ld a,d
        and 7
        jr nz,.nostep
        ld a,e
        add a,32
        ld e,a
        jr c,.nostep
        ld a,d
        sub 8
        ld d,a
.nostep:
        ld a,(v_w)
        add hl,a
        ld a,c
        cp 1
        jr z,.same              ; a byte a row: no way back
        ld a,ixh
        xor 1
        ld ixh,a
.same:  dec b
        jp nz,.row
; it may have left dots at any line: the whole view will be wiped, in three strips. They stand for all figures before it
        ld a,(v_hid)
        ld hl,counts
        add hl,a
        ld (hl),0
        ld a,LINES
        ld (v_rows),a
        ld a,74
        ld (v_w),a
        ld de,WIN + 74
        call note
        ld de,WIN + 148
        call note
        ld de,WIN + 222
        call note
        ld hl,3000              ; not-address: units: the walk, about
        call spent
        jp unmap

; ---------------------------------------------------------------- the sight: HL = place, SP = one of its three pictures
h_sight: ld a,r
        ENTER
        ld (v_place),hl
        ld hl,(v_sp)
        ld de,0x10000 - SITE_LOCAL_SIGHT_PICTURES
        add hl,de
        add hl,hl
        add hl,hl               ; 64 bytes a picture
        ld a,h
        ld hl,sights
        add hl,a
        add hl,a
        add hl,a
        ld a,(hl)
        ld (v_art),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_src),de
        ld hl,8 << 8 | 8        ; 2 bytes a row, 8 rounds
        ld (v_size),hl
        ld a,0x100 - 5         ; it has no jump table: 5 fetches and 35 T less
        ld hl,T_SIGHT + 12
        call time
        call addr
        call draw
; the end of the original's time for all of it, at the caller's speed
        ld a,(v_spd)
        nextreg 0x07,a
        ld hl,(v_debt)
        bit 7,h
        jr nz,.go               ; the hooks were longer than the original
        ld de,0x10000 - HOLD / UNIT
.neg_wait:
.w:     add hl,de               ; 21 T a round
        jp c,.w
.go:    LEAVE SITE_LOCAL_SIGHT_DONE

; ---------------------------------------------------------------- the copy: the end of a row
h_row:  exx
        ld a,b
        cp FLIPROW
        jr z,.flip
        djnz .more
        ld a,r                  ; the last row: R as if the hook had not been
        ld c,a
        sub ROWS_R
        xor c
        and 0x7F
        xor c
        ld r,a
        jp SITE_LOCAL_COPY_DONE
.flip:  ld a,(v_hid)            ; the drawn picture on show ...
        ld c,a
        add a,a
        add a,c
        add a,PG_L2 / 2
.neg_flip: nextreg 0x12,a
        ld a,c                  ; ... the other one is next
        xor 1
        ld (v_hid),a
        ld c,a
        add a,a
        add a,c
        add a,a
        add a,PG_L2
        ld (v_page),a
        djnz .more
.more:  jp SITE_LOCAL_COPY_ROW
; opcode fetches: 18 rows of 7 with the jump back, 23 in the changing row, 8 in the last up to its LD A,R; the original has 2 a row, and
; one more passes on the way out
ROWS_R  EQU 18 * 7 + 23 + 8 - (20 * 2 - 1)

; ---------------------------------------------------------------- the view goes black
h_fade: push af                 ; A = the colour on show; 0 comes next: gone. Behind 0 the fading is over
        ld a,r
        ld (v_r),a
        pop af
        push af
        dec a
        call z,hide
        pop af
        dec a
        push af
        push hl
        ld a,0x100 - 1
        call addr
        pop hl
        jr fade2
hide:
.neg_hide: nextreg 0x12,PG_L2 / 2 + 6
        ret
fade2:  ld a,(v_r)
        ld r,a
        pop af
        jp m,.done
        jp SITE_LOCAL_FADE_LOOP
.done:  jp SITE_LOCAL_FADE_DONE
h_clear: push af
        ld a,r
        ld (v_r),a
        call hide
        ld a,0x100 - 2
        call addr
        ld a,(v_r)
        ld r,a
        pop af
        ld hl,HW_SCREEN
        jp SITE_LOCAL_VIEW_CLEAR + 3

; ---------------------------------------------------------------- the game's bank A (bits 0-2), as its OUT would
h_bank: push af
        ld a,r
        ld (v_r),a
        pop af
        push af
        push hl
        and 7
        add a,a
        ld (v_bank),a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        xor a
        call addr
        pop hl
        ld a,(v_r)
        ld r,a
        pop af
        ld bc,HW_PORT_PAGING_7FFD
        jp SITE_LOCAL_BANK_SWITCH + 5

; ---------------------------------------------------------------- the dissolving view, a line: 23 bytes. HL = its place, C = lines left
; (192 of them, the view has the first 160), B' = the round, 7 to 1. A byte keeps the dots of R when R >= 8 x B'; the OUT is its noise
h_dis:  ld a,r
        ld (v_r),a
        ld (v_sp),sp
        ld sp,stack
        call b_in
        exx
        ld a,b
        exx
        add a,a
        add a,a
        add a,a
        ld d,a                  ; 8 x the round
        push ix
        push bc
        push hl
        ld ixh,0                ; no figures at this line
        ld a,192
        sub c
        cp LINES
        jr nc,.panel
        ld ixh,a
        inc ixh                 ; its line, and 1
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,(v_page)           ; the picture on show: the other one
        xor PG_L2 ^ (PG_L2 + 6)
        add a,c
        nextreg 0x50,a
.panel: ld ixl,0                ; the byte's first column on Layer 2
        ld a,(v_r)
        dec a
        and 0x7F
        ld e,a                  ; E = R at the head of the original's loop, 7 bits
        ld b,WIDE
.byte:  ld a,e
        add a,9                 ; fetches up to its LD A,R
        and 0x7F
        ld e,a
        ld a,(v_r)
        and 0x80
        or e                    ; the R it reads
        cp d
        ld c,25                 ; rounds of 16 T up to its 88 or 97 T
        jr c,.keep
        call dots
        and (hl)
        ld (hl),a
        inc e
        inc e
.keep:  inc l
        and 0xF8                ; not-address: a mask
        out (HW_PORT_ULA),a
        ld a,e
        add a,6
        ld e,a
        ld a,ixl
        add a,8
        ld ixl,a
.w:     dec c
        jr nz,.w
        djnz .byte
        nextreg 0x50,0xFF
        ld a,e
        and 0x7F
        dec a
        and 0x7F
        ld e,a
        ld a,(v_r)
        and 0x80
        or e
        ld (v_r),a
        ld a,l
        pop hl
        ld e,l
        ld l,a
        pop bc
        ld b,0
        pop ix
        ld a,(v_spd)
        nextreg 0x07,a
        ld sp,(v_sp)
        ld a,(v_r)
        ld r,a
        jp SITE_LOCAL_DISSOLVE_NEXT
; the 8 dots of Layer 2 over a byte of the screen keep what A's bits keep. C = rounds left to wait
dots:   ld c,a
        ld a,ixh
        or a
        ld a,c
        ld c,27
        ret z
        push hl
        ld c,a
        ld a,ixh
        dec a
        and 31
        ld h,a
        ld a,ixl
        ld l,a
        ld a,c
.neg_dis:
        DUP 8
        rlca
        jr c,$ + 4
        ld (hl),0
        inc l
        EDUP
        pop hl
        ld c,8
        ret
code_end:
        ASSERT code_end <= 0x3FB0       ; not-address: the rows of a figure left of the view begin below slot 2: nothing may stand there

; ---- start-up, called once by the loader stub ------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld bc,18 * 256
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
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        nextreg 0x55,PG_HOOK
        ld hl,SETUP_WINDOW + pal - ORGP
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2 + 6
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,0
        nextreg 0x18,8 * WIDE - 1
        nextreg 0x18,0
        nextreg 0x18,LINES - 1
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
        ret
setup_end:

; ---------------------------------------------------------------------------------------------------------------------
; The ready coloured pictures, made at start-up (startpics.py Recipe.run(): this routine, its list and its output stand in work
; pages of the maker's, nothing of it is there in play). IX = the list, 10 bytes a picture, the last with 0 bytes a row:
;   the game's bytes (pairs mask, ink; every other row runs back), the place, bytes a row, rows, layers to take off, and the
;   palette entries of a lit dot, a dark one inside, the line.
; What engine.parts() does, eight dots at a time: the body is every dot the mask clears or the ink sets; a layer is the body's
; edge without its lit dots, and the dark dots with two such neighbours; the line is what is above, below, left or right of the rest.
; Planes of 16 bytes a row: a row above and below the picture's margin stay empty, and the bytes behind a row are the next one's left.
PL_INK  EQU 0x5000              ; not-address: work page
PLANE   EQU 68 * 16             ; not-address: 64 rows, the margin, one more above and below
PL_BODY EQU PL_INK + PLANE
PL_OFF  EQU PL_BODY + PLANE
CELL    EQU 2 * 16 + 1          ; the first byte of a picture in its plane
        ORG 0x4000
pics:   ld a,(ix+4)
        or a
        ret z
        ld (.wide),a
        ld a,(ix+5)
        ld (.rows),a
        add a,4                 ; the planes are emptied
        ld hl,PL_INK
        call .clear
        ld hl,PL_BODY
        call .clear
        ld hl,PL_OFF
        call .clear
        push ix
        call .load
        pop ix
        ld a,(ix+6)
.more:  or a
        jr z,.done
        push af
        push ix
        call .edge
        call .corner
        pop ix
        pop af
        dec a
        jr .more
.done:  push ix
        call .line
        pop ix
        call .out
        ld de,10
        add ix,de
        jr pics

.clear: ld (.ret + 1),hl        ; A rows from HL on
        pop hl
        ld (.back + 1),hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
.ret:   ld de,0
        add hl,de
        ld (.keep + 1),sp
        ld sp,hl
        ld de,0
        ld b,a
.row:   push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        djnz .row
.keep:  ld sp,0
.back:  jp 0

; the picture's bytes: ink as it is, body = ink or not mask
.load:  ld l,(ix+0)
        ld h,(ix+1)
        ld ix,PL_BODY + CELL
        ld iy,PL_INK + CELL
        ld a,(.rows)
        srl a
        ld e,a
.pair:  ld a,(.wide)
        ld b,a
.there: call .byte
        inc ix
        inc iy
        djnz .there
        ld bc,15
        add ix,bc
        add iy,bc
        ld a,(.wide)
        ld b,a
.again: call .byte
        dec ix
        dec iy
        djnz .again
        ld bc,17
        add ix,bc
        add iy,bc
        dec e
        jr nz,.pair
        ret
.byte:  ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (iy+0),a
        cpl
        and c
        cpl
        ld (ix+0),a
        ret

; OFF = the body's dots with an empty neighbour, but the lit ones
.edge:  call .first
.e1:    ld a,(ix+0)             ; no body, nothing to take off
        or a
        jr z,.e2
        ld d,a
        ld a,(ix-1)
        rrca
        ld a,d
        rra
        ld e,a                  ; the left neighbours
        ld a,(ix+1)
        rlca
        ld a,d
        rla
        and e
        and (ix-16)
        and (ix+16)
        or (hl)
        cpl
        and d
.e2:    ld (iy+0),a
        inc hl
        inc ix
        inc iy
        djnz .e1
        call .next
        jr nz,.e1
        ret

; the body without OFF and without the dark dots that have two of OFF beside them
.corner:
        call .first
.c1:    ld a,(ix+0)
        or a
        jr z,.c2
        ld a,(iy-1)
        rrca
        ld a,(iy+0)
        rra
        ld e,a                  ; left
        ld a,(iy+1)
        rlca
        ld a,(iy+0)
        rla
        ld d,a                  ; right
        and e
        ld c,a                  ; both
        ld a,d
        or e
        ld e,a                  ; one of them
        ld a,(iy-16)
        or (iy+16)
        and e
        or c
        ld e,a
        ld a,(iy-16)
        and (iy+16)
        or e
        ld e,(hl)               ; lit dots stay
        ld d,a
        ld a,e
        cpl
        and d
        or (iy+0)
        cpl
        and (ix+0)
        ld (ix+0),a
.c2:    inc hl
        inc ix
        inc iy
        djnz .c1
        call .next
        jr nz,.c1
        ret

; OFF = the line: empty dots beside the body, on the margin too
.line:  ld ix,PL_BODY + CELL - 17
        ld iy,PL_OFF + CELL - 17
        ld a,(.rows)
        add a,2
        ld c,a
.l0:    ld a,(.wide)
        add a,2
        ld b,a
.l1:    ld a,(ix+0)
        ld d,a
        inc a                   ; all body: no line, and A = 0
        jr z,.l2
        ld a,(ix-1)
        rrca
        ld a,d
        rra
        ld e,a
        ld a,(ix+1)
        rlca
        ld a,d
        rla
        or e
        or (ix-16)
        or (ix+16)
        ld e,a
        ld a,d
        cpl
        and e
.l2:    ld (iy+0),a
        inc ix
        inc iy
        djnz .l1
        ld a,(.wide)
        neg
        add a,14
        ld e,a
        ld d,0
        add ix,de
        add iy,de
        dec c
        jr nz,.l0
        ret

; the walk over a picture's bytes: HL ink, IX body, IY OFF
.first: ld ix,PL_BODY + CELL
        ld iy,PL_OFF + CELL
        ld hl,PL_INK + CELL
        ld a,(.rows)
        ld (.left),a
        ld a,(.wide)
        ld b,a
        ret
.next:  ld a,(.wide)            ; on to the next row; Z behind the last
        ld b,a
        neg
        add a,16
        ld e,a
        ld d,0
        add hl,de
        add ix,de
        add iy,de
        ld a,(.left)
        dec a
        ld (.left),a
        ret

; the dots: a byte each, the margin's own first and last
.out:   ld a,(ix+7)
        ld (.lit + 1),a
        ld a,(ix+8)
        ld (.dark + 1),a
        ld a,(ix+9)
        ld (.ring + 1),a
        ld l,(ix+2)
        ld h,(ix+3)
        push ix
        ld ix,PL_BODY + CELL - 17
        ld iy,PL_OFF + CELL - 17
        ld a,(.rows)
        add a,2
.o1:    push af
        xor a                   ; the last dot of the byte left of the picture: only the line can stand there
        bit 0,(iy+0)
        jr z,.o2
        ld a,(.ring + 1)
.o2:    ld (hl),a
        inc hl
        inc ix
        inc iy
        ld a,(.wide)
.o3:    ld (.left),a
        ld d,(ix+0)
        ld e,(iy+0)
        ld a,d
        or e
        jr nz,.some
        DUP 8
        ld (hl),a
        inc hl
        EDUP
        jr .o4
.some:  push hl
        push ix
        pop hl
        ld bc,-PLANE
        add hl,bc
        ld a,(hl)               ; the ink, which is in the body, and the line, which is not, in one
        pop hl
        or e
        ld e,a
.lit:   ld a,0
.dark:  ld c,0
        ld b,8
.dot:   sla d
        jr nc,.open
        sla e
        jr c,.light
        ld (hl),c
        inc hl
        djnz .dot
        jr .o4
.light: ld (hl),a
        inc hl
        djnz .dot
        jr .o4
.open:  sla e
        jr c,.ring
        ld (hl),0
        inc hl
        djnz .dot
        jr .o4
.ring:  ld (hl),0
        inc hl
        djnz .dot
.o4:    inc ix
        inc iy
        ld a,(.left)
        dec a
        jr nz,.o3
        bit 7,(iy+0)            ; the first dot right of it
        jr z,.o5
        ld a,(.ring + 1)
.o5:    ld (hl),a
        inc hl
        ld a,(.wide)
        neg
        add a,15
        ld e,a
        ld d,0
        add ix,de
        add iy,de
        pop af
        dec a
        jp nz,.o1
        pop ix
        ret

.wide:  defb 0
.rows:  defb 0
.left:  defb 0
pics_end:

        SAVEBIN "wolf_code.bin",ORGP,code_end-ORGP
        SAVEBIN "wolf_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin
        SAVEBIN "wolf_pics.bin",pics,pics_end-pics

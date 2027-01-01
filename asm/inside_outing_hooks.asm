; Inside Outing (The Edge 1988, 48K): figures on Layer 2 over the game's own empty rooms.
; Engine nexclash/inside_outing.py, facts games/inside_outing.md, places docs/sites/inside_outing.json (SITE_* names).
;
; The game paints figures and furniture, back to front, into the buffer of one window (order from its depth sort) and copies that
; to the screen. The build empties the figures' pictures (ink 0, mask 255): the painter runs the same instructions and the rooms
; come out bare. The hooks note which objects were painted, and in what order, and put the window together once more on Layer 2.
;   h_paint   a sorted object is painted: its number is noted
;   h_loose   an object outside the sort (panel): noted too; one that shows a figure's picture gets the true picture for the call
;   h_box     a window goes to the screen: copy at 28 MHz, then the figures of the window on Layer 2
;   h_strip   a strip of a new room (or of the title page): the same, 8 dots wide
;   h_int     an interrupt that falls into the fast part plays its music at the caller's speed with the game's memory in place
;
; Memory: the code stands in the alternate ROM (slot 1; the game reads the ROM's letters above 0x3C00 and stores to ROM addresses,
; which must stay without effect) and once more, with its variables and tables, in a RAM page that is in slot 1 in the fast part
; only. There slot 0 holds a page of Layer 2 (or of the second picture the window is put together in), slot 6 a page of pictures.
; Time and R: R behind the copy is that of the copy itself, which runs; its time at the caller's speed is worked out, what the
; hooks saved is waited out, what they overran is made good by the next windows.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
CODE    EQU 0x2300              ; not-address: behind the variables
PG_HOOK EQU 24                  ; not-address: Next page of this code with its variables
PG_L2   EQU 32                  ; not-address: 32-37, the Layer 2 picture
PG_SH   EQU 40                  ; not-address: 40-45, the second picture
PG_ART  EQU 48                  ; not-address: from 48, the pictures, a byte a dot
PG_TRUE EQU 64                  ; not-address: 64-66, the game's 0x6000-0xBFFF as it was
GAME6   EQU 0                   ; the game's own page in slot 6
L_ITEMS EQU SITE_LOCAL_FREE_LIST        ; objects in the order they were painted
L_N     EQU L_ITEMS + 127       ; how many
WX      EQU SITE_LOCAL_WINDOW   ; x0, x1, rounded x0, rounded x1, y0, y1
HOLE    EQU 255                 ; the entry of furniture before a figure: transparent
SOLID   EQU 254                 ; an entry no picture has: "leave nothing out" for LDIX
MAXL    EQU 28                  ; layers of a window
NEARS   EQU 18                  ; an object looked at for the ring
WIDE    EQU 7000                ; the game's own sort once more, at the least
AGAIN   EQU 1000                ; a window painted once more, at the least
MAXW    EQU 66                  ; dots of a line
; a picture's row in the table
P_CLASS EQU 0                   ; 0 not known, 1 furniture, 16 x kind of a figure
P_W     EQU 1                   ; dots a line and lines, with the margin
P_H     EQU 2
P_M     EQU 3                   ; the margin: 1 round a figure
P_PAGE  EQU 4
P_SRC   EQU 5                   ; its place in slot 6
P_RING  EQU 7                   ; 1: an outline may stand outside the picture's own box
; a layer
R_PAGE  EQU 0
R_SRC   EQU 1
R_STEP  EQU 3
R_X     EQU 5
R_W     EQU 6
R_Y     EQU 7
R_H     EQU 8
R_DIR   EQU 9
R_SIZE  EQU 10
; the hooks' own time in T at 3.5 MHz; at 28 MHz with memory that waits a T counts 1 / 6.4
SLOW    EQU 380                 ; the parts at the caller's speed, with an interrupt's look where it is
SLOW_ITEM EQU 49                ; an object noted
SLOW_LOOSE EQU 165              ; ... more for one outside the sort
FAST_BASE EQU 480
FAST_ITEM EQU 45                ; an object looked at
FAST_LAYER EQU 199              ; ... and drawn
SLOW_ICON EQU 700

        ORG ORGP
v_now:  db 0                    ; the speed an interrupt comes back to
v_spd:  db 0                    ; the caller's
v_sl6:  db GAME6                ; what slot 6 holds
v_sl0:  db 0xFF
v_sp:   dw 0
v_r:    db 0
v_strip: db 0                   ; 1: a strip
v_debt: dw 0                    ; time still to be made good
v_cost: dw 0                    ; the fast part's time
v_want: dw 0                    ; the copy's time
v_base: db 0                    ; first page of the picture drawn on
v_obj:  db 0
v_i:    db 0
v_nl:   db 0                    ; layers
v_rec:  dw 0
v_ring: db 0
v_new:  db 0                    ; the outline's entry of the window's own object now and before
v_old:  db 0
v_left: db 0                    ; 1: the strips go right, the strip before stands on the left
v_ext:  db 0                    ; 1: the strip before left its outline in this one's first column
v_lost: db 0                    ; layers there was no room for (counted by the replay)
v_fix:  db 0                    ; 1: a figure the game painted with two pictures at once (again)
v_all:  db 0                    ; the objects noted
v_in:   db 0                    ; 1: the game's painter runs inside the fast part (again)
v_sp2:  dw 0
w_x0:   db 0                    ; the window put together: screen dots and lines
w_x1:   db 0
w_y0:   db 0
w_y1:   db 0
u_x0:   dw 0                    ; the box of the figures so far: only there furniture takes dots away
u_y0:   dw 0
c_x0:   db 0                    ; the game's window
c_x1:   db 0
c_y0:   db 0
c_y1:   db 0
t_skip: db 0
t_x:    db 0
t_w:    db 0
t_row:  db 0
t_y:    db 0
t_h:    db 0
t_mir:  db 0
t_neg:  db 0
v_n:    db 0
v_dir:  db 0
rec:    ds R_SIZE * (MAXL + 1),0
copyrec: ds R_SIZE,0
        ds 0x2164 - $,0         ; a place where Sinclair's ROM, which the alternate ROM is filled with below CODE, holds 0
which:  db 1                    ; not 0 in the RAM page, 0 in the alternate ROM (no code may write it: the ROM is filled from this page)
        ds 0x2200 - $,0         ; not-address: the page's own stack below
stack:
last:   ds 128,0                ; the outline's entry each object had last
known:  ds 128,0                ; the object is in the list of the figures drawn since the room began; from 128 on: in a window of its own, + 64 turned, + width
        ASSERT $ == CODE

; ================================================================ at the caller's speed, in the alternate ROM
; A less K in its low 7 bits, as R counts
        MACRO LESS k, reg
        ld reg,a
        sub k
        xor reg
        and 0x7F
        xor reg
        ENDM
; R back to what the original has here. K: the fetches before it, 2, and those behind it, less the original's own. A, F, L lost
        MACRO FIXR k
        ld a,r
        LESS k, l
        ld r,a
        ENDM
h_paint:                        ; D, E, H, L are loaded anew behind the call; 6 fetches more than the original has: the copy's hook
        ld hl,L_N               ; takes them off again before anything reads R
        ld e,(hl)
        inc (hl)
        ld d,h
        ld (de),a
.neg_note:
        jp SITE_LOCAL_PAINTER
h_loose: push hl
        push de
        push af
        ld hl,L_N
        ld e,(hl)
        inc (hl)
        ld d,h
        ld (de),a
        add a,low SITE_LOCAL_OBJ_PICTURE
        ld l,a
        ld h,high SITE_LOCAL_OBJ_PICTURE
        ld e,(hl)
        ld d,high classes
        ld a,(de)
        or a
        jr nz,.icon
        FIXR 16 + 2 + 4 - 6     ; 6 too many, as h_paint
        pop af
        pop de
        pop hl
        jp SITE_LOCAL_PAINTER
.icon:  ld a,r
        LESS 16 + 2, l
        push af                 ; R as the original has it at the painter's first instruction
        push bc
        call o_true
        pop bc
        pop af
        LESS 4, l
        ld r,a
        pop af
        pop de
        pop hl
.neg_icon:
        call SITE_LOCAL_PAINTER
        push hl
        push de
        push bc
        push af
        ld a,r
        LESS 4 + 2, l           ; behind the painter's RET
        push af
        call o_blank
        pop af
        LESS 5 - 6, l
        ld r,a
        pop af
        pop bc
        pop de
        pop hl
        ret

; the caller's speed -> A. B, C lost
        MACRO SPEEDOF
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ENDM

h_box:  push af
        ld a,r
        push hl
        push bc
        ld h,a
        ld l,0
        jr both
h_strip: push af
        ld a,r
        push hl
        push bc
        ld h,a
        ld l,1
        jr both
both:   SPEEDOF
        jp f_window
; back from the fast part: A: speed, DE: rounds of 26 T, L: R
o_window: nextreg 0x07,a
        nextreg 0x51,0xFF
.w:     dec de
        ld a,d
        or e
        jr nz,.w
        ld a,l
        ld r,a
        pop de
        pop bc
        pop hl
        pop af
        ret

; the true picture of the object noted last into the game's memory; the empty one again
o_true: SPEEDOF
        ld b,1
        jp f_swap
o_blank:
        SPEEDOF
        ld b,0
        jp f_swap
o_swap: nextreg 0x07,a
        nextreg 0x51,0xFF
        ret

; ---------------------------------------------------------------- an interrupt
h_int:  push af
        ld a,(which)
        or a
        jr nz,.fast
        push bc
        ld a,r                  ; 9 fetches for the original's 3
        LESS 9 - 3, b
        ld r,a
        jp SITE_LOCAL_INTERRUPT_REST
.fast:  ld a,(v_spd)
        nextreg 0x07,a
.neg_int: nextreg 0x56,GAME6
        call .run
        ld a,(v_sl6)
        nextreg 0x56,a
        ld a,(v_now)
        nextreg 0x07,a
        pop af
        ret
.run:   push af
        push bc
        jp SITE_LOCAL_INTERRUPT_REST

; ================================================================ the fast part: slot 1 holds the RAM page
; an icon: B: 1 the true picture, 0 the empty one; the object is the one noted last
f_swap: nextreg 0x51,PG_HOOK
        ld c,a
        ld a,(v_in)
        or a
        ld a,c
        jr nz,.in
        ld (v_spd),a
.in:
        ld a,3
        ld (v_now),a
        nextreg 0x07,a
        ld hl,L_N
        ld l,(hl)
        dec l
        ld a,(hl)
        add a,low SITE_LOCAL_OBJ_PICTURE
        ld l,a
        ld h,high SITE_LOCAL_OBJ_PICTURE
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,SITE_LOCAL_PICTURES
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        add hl,SITE_LOCAL_PICTURES - 2
        ld e,(hl)               ; bytes a line
        inc hl
        ld d,(hl)               ; lines
        inc hl
        mul d,e
        dec b
        jr nz,.blank
        ld b,d                  ; true: 2 x DE bytes
        ld c,e
        sla c
        rl b
        ld d,h
        ld e,l
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,PG_TRUE - 3
        ld (v_sl6),a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xC0
        ld h,a
        ldir
        ld a,GAME6
        ld (v_sl6),a
        nextreg 0x56,a
        jr .end
.blank: ld b,e                  ; at most 255 pairs
.p:     ld (hl),0
        inc hl
        ld (hl),0xFF
        inc hl
        djnz .p
        ld a,(v_in)
        or a
        ret nz
        ld hl,(v_debt)
        add hl,SLOW_ICON
        ld (v_debt),hl
.end:   ld a,(v_in)
        or a
        ret nz
        ld a,(v_spd)
        ld (v_now),a
        jp o_swap

f_window: nextreg 0x51,PG_HOOK
        ld (v_spd),a
        ld a,3
        ld (v_now),a
        nextreg 0x07,a
        ld (v_sp),sp
        ld sp,stack
        push de
        ld a,l
        ld (v_strip),a
        ; ---- the copy itself, with R as the original has it
        ld a,(L_N)              ; 6 for every object noted
        add a,a
        ld e,a
        add a,a
        add a,e
.neg_r: add a,3 + 1
        ld d,a
        ld a,h
        LESS d, e
        ld r,a
        call SITE_LOCAL_COPY
        ld a,r
        LESS 2, e               ; behind its RET
        ld (v_r),a
        push ix                 ; the copy with edge masks leaves its own IX
        push iy
        call wants
        ld hl,FAST_BASE
        ld (v_cost),hl
        ld a,GAME6
        ld (v_sl6),a
        ; ---- the window in screen dots
        ld hl,WX
        ld a,(hl)
        add a,8
        ld (c_x0),a
        ld (w_x0),a
        inc l
        ld a,(hl)
        add a,8
        ld (c_x1),a
        ld (w_x1),a
        ld hl,(WX + 4)
        ld (c_y0),hl
        ld (w_y0),hl
        xor a
        ld (v_ring),a
        ld (v_nl),a
        ld ix,rec
        ld a,(v_strip)
        or a
        jp nz,strip
        ; ---- whose window: may its outline reach out of it?
        ld hl,(v_sp)
        add hl,5                ; the stacked A
        ld a,(hl)
        ld (v_obj),a
        ld l,a
        ld h,high last
        ld a,(hl)
        or a
        jr nz,.had
.neg_old:
        ld a,3                  ; none before: an entry nothing has, or an empty dot would count as its outline's
.had:   ld (v_old),a
        ld a,l
        add a,low SITE_LOCAL_OBJ_PICTURE
        ld e,a
        ld d,high SITE_LOCAL_OBJ_PICTURE
        ld a,(de)
        ld e,a
        ld d,8
        mul d,e
        add de,pics + P_RING
        ld a,(de)
        ld c,a
        add de,P_CLASS - P_RING
        ld a,(de)
        cp 2
        jr c,.none
        or 3                    ; its outline's entry
        jr .has
.none:  ld a,3                  ; an entry nothing has
.has:   ld (v_new),a
        dec c
        jr nz,.plain
        ld (hl),a
.neg_ring:
        jr .ring
.plain: ld a,(hl)               ; it had one before: that is still to be taken away
        ld (hl),0
        or a
        jr z,.go
.ring:  ld a,1
        ld (v_ring),a
        ld hl,w_x0
        dec (hl)
        inc hl
        inc (hl)
        inc hl
        ld a,(hl)
        or a
        jr z,.top
        dec (hl)
.top:   inc hl
        ld a,(hl)
        cp 192                  ; not-address: the last line of the screen + 1
        jr nc,.go
        inc (hl)
.go:    call layers
        ld a,(v_ring)
        or a
        jr nz,.two
        ld a,(v_nl)
        cp 2
        jr nc,.two
        ld b,PG_L2              ; at most one figure, nothing before it: straight to Layer 2
        call base
        jr .end
.two:   ld b,PG_SH
        call base
        call others
        call transfer
        ld a,(v_ring)
        or a
        call nz,ring
.end:   call front
        jp finish

; ---- a strip of a new room
strip:  ld hl,w_x0              ; a dot more on both sides
        dec (hl)
        inc hl
        inc (hl)
        ld hl,(v_sp)
        ld de,14 + 2            ; BC, HL, AF, the hook's return, DE, HL, BC, AF of the strips' routine: its return
        add hl,de
        ld a,(hl)
        cp low SITE_LOCAL_STRIP_BACK
        ld a,0
        jr nz,.d
        inc a
.d:     ld (v_left),a
        or a                    ; a room's first strip: what is beside it is the room before
        ld a,(c_x0)
        jr nz,.r
        ld a,(c_x1)
        add a,8 + 8             ; 248 -> 8
.r:     cp 8
        jr nz,.m
        xor a
        ld (v_ext),a
        ld (v_figs),a           ; and its figures are gone
        ld hl,known
        ld de,known + 1
        ld bc,127
        ld (hl),a
        ldir
.m:
        call layers
        xor a                   ; a new room: every object has just been placed
        ld (v_fix),a
        ld a,(v_ext)
        ld b,a
        ld a,(v_nl)
        or b
        jr nz,.full
        ld hl,(c_x0)            ; nothing here, nothing left over: empty
        ld (w_x0),hl
        ld b,PG_L2
        call base
        jr finish
.full:  ld b,PG_SH
        call base
        call others
        ld a,(v_ext)
        or a
        call nz,keep
        call transfer
        ld a,(v_nl)
        or a
        jr z,.x
        call reach
        ld a,1
.x:     ld (v_ext),a

; ---- slots, time and R
finish: ld a,GAME6
        ld (v_sl6),a
        nextreg 0x56,a
        nextreg 0x50,0xFF
        ld a,(v_fix)
        or a
        call nz,again
        ld hl,(v_cost)
        ld de,(v_debt)
        add hl,de
        add hl,SLOW
        ex de,hl                ; spent
        ld hl,(v_want)
        or a
        sbc hl,de
        jr nc,.rest
        ex de,hl                ; more than there is: the next windows make it good
        or a
        sbc hl,hl
        sbc hl,de
        ld de,20000             ; not-address: T; the most that is carried on
        or a
        sbc hl,de
        jr c,.fits
        ld hl,0
.fits:  add hl,de
        ld (v_debt),hl
        ld de,1
        jr .out
.rest:  ; HL T to wait: rounds of 26 T = HL x 2521 / 65536 (one round at least)
        ld d,l
        ld e,2521 & 255
        mul d,e
        ld a,d
        ld (v_debt),a           ; (used as a scratch byte)
        ld d,h
        ld e,2521 & 255
        mul d,e
        ld c,d
        ld b,0
        ld a,(v_debt)
        add a,e
        jr nc,.c1
        inc bc
.c1:    ld ixl,a
        ld d,l
        ld e,2521 / 256
        mul d,e
        ld a,ixl
        add a,e
        ld a,c
        adc a,d
        ld c,a
        jr nc,.c2
        inc b
.c2:    ld d,h
        ld e,2521 / 256
        mul d,e
        ex de,hl
        add hl,bc
        ex de,hl                ; DE rounds
        ld hl,0
        ld a,d
        or e
        jr nz,.out0
        inc de
.out0:  ld (v_debt),hl
.out:   ld a,(v_r)
        LESS 5, l               ; 4 POPs and RET behind LD R,A
        ld l,a
        pop iy
        pop ix
        ld (v_i),de
        pop de
        ld sp,(v_sp)
        push de                 ; back in place behind the wait
        ld de,(v_i)
        ld a,(v_spd)
        ld (v_now),a
        jp o_window

; ---- the copy's own time at the caller's speed -> v_want
wants:  ld hl,WX
        ld e,(hl)               ; x0
        inc l
        ld d,(hl)               ; x1
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)
        ld a,b                  ; columns of bytes
        sub c
        rrca
        rrca
        rrca
        and 0x1F
        ld iyl,a
        ld a,e
        cp c
        ld hl,252 + 12 + 189 + 45
        jr nz,.mask
        ld hl,252 + 51 + 189 + 45
        ld a,d
        cp b
        jr nz,.mask
        ld hl,252 + 56 + 45
        ld a,84
        jr .line
.mask:  ld a,iyl
        ld b,147
        dec a
        jr z,.one
        ld b,213
        dec a
        jr z,.one
.neg_time:
        ld a,168
.line:  ld b,a                  ; 21 C + 84 or 168
        ld a,iyl
        ld c,a
        add a,a
        add a,a
        add a,c
        add a,a
        add a,a
        add a,c
        add a,b
        ld b,a                  ; up to 252 for 4 columns, more for more
        ld a,0
        adc a,a
        jr .high
.one:   xor a
.high:  ld c,a                  ; C, B: T a line
        ld de,(WX + 4)          ; E: y0, D: y1
        ld a,d
        sub e
        ld iyh,a                ; lines
        push de
        ld d,a
        ld e,b
        mul d,e
        add hl,de
        ld a,c
        or a
        jr z,.b
        ld a,iyh
        add a,h
        ld h,a
.b:     pop de
        ld a,d                  ; rows of cells and thirds the lines go into
        and 0xF8
        ld b,a
        ld a,e
        and 0xF8
        ld c,a
        ld a,b
        sub c
        ld c,a                  ; 8 x rows
        ld b,0
        add hl,bc
        add hl,bc
        add hl,bc
        add hl,bc
        ld a,d
        rlca
        rlca
        and 3
        ld b,a
        ld a,e
        rlca
        rlca
        and 3
        sub b                   ; - thirds
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,a                 ; - 10 x thirds
        jr z,.t
        ld c,a
        ld b,0xFF
        add hl,bc
.t:     ld (v_want),hl
        ret

; ---------------------------------------------------------------- the noted objects -> layers, from far to near
layers: ld a,(L_N)
        or a
        ret z
        ld b,a
        ld (v_all),a
        xor a
        ld (L_N),a
        ld hl,L_ITEMS
.t:     ld a,(hl)
        inc l
        push hl
        push bc
        call thing
        pop bc
        pop hl
        djnz .t
        ld a,(v_all)
        ld d,a
        ld e,SLOW_ITEM + FAST_ITEM
        mul d,e
        jp pay

thing:  ld (v_i),a
        add a,low SITE_LOCAL_OBJ_PICTURE
        ld l,a
        ld h,high SITE_LOCAL_OBJ_PICTURE
        ld e,(hl)
        ld d,8
        mul d,e
        add de,pics
        push de
        pop iy
        ld h,high SITE_LOCAL_OBJ_FLAGS
        ld a,(hl)
        ld c,a
.neg_turn:
        and 2
        ld (t_mir),a
        ld de,SLOW_LOOSE
        bit 4,c
        call z,pay
        ld a,(iy + P_CLASS)
        or a
        ret z
        dec a
        jr nz,.figure
        ld a,(v_nl)
        or a
        ret z                   ; furniture behind every figure
.neg_front:
        jr .go
.figure: bit 4,c
        ret z                   ; a panel's own picture: on the screen
        ld h,high known
        ld a,(hl)
        or a
        call z,meet
        ; ---- is it still as the game placed it? (flags: 1 mirrored then, 7 now; 6: the number's next picture)
        ld a,c
        and 0xC2
        jr z,.same
        cp 0x82
        jr nz,.look
.same:  ld h,high SITE_LOCAL_OBJ_PICTURE
        ld a,(hl)
        ld h,high SITE_LOCAL_OBJ_NUMBER
        cp (hl)
.look:  call nz,placed
.go:    ; ---- columns
        ld h,high SITE_LOCAL_OBJ_SIDE
        ld c,(hl)
        ld a,(t_mir)
        or a
        jr z,.side
        ld a,(iy + P_M)         ; left end = right end less the picture's bytes
        add a,a
        add a,c
        sub (iy + P_W)
        ld c,a
.side:  ld h,high SITE_LOCAL_OBJ_LEFT
        ld a,(hl)
        cp c                    ; the cut left end is never left of the true one: that is below 0 then
        sbc a,a
        ld (t_neg),a
        ld a,c
        add a,8
        sub (iy + P_M)
        ld e,a                  ; first dot on the screen
        ld d,(iy + P_W)
        ld bc,(w_x0)            ; C: first, B: end
        bit 0,(iy + P_CLASS)
        jr z,.wide
        ld bc,(u_x0)
.wide:  ld a,(v_box)
        or a
        call nz,boxed
        call cut
        ret nc
        ld (t_skip),a
        ld a,e
        ld (t_x),a
        ld a,d
        ld (t_w),a
        ; ---- lines
        ld a,(v_i)
        add a,low SITE_LOCAL_OBJ_LINE
        ld l,a
        ld h,high SITE_LOCAL_OBJ_LINE
        ld c,(hl)
        ld h,high SITE_LOCAL_OBJ_TOP
        ld a,(hl)
        cp c
        sbc a,a
        ld b,a
        ld a,c
        sub (iy + P_M)
        ld e,a
        sbc a,a
        or b
        ld (t_neg),a
        ld d,(iy + P_H)
        ld bc,(w_y0)
        bit 0,(iy + P_CLASS)
        jr z,.high
        ld bc,(u_y0)
.high:  call cut
        ret nc
        ld (t_row),a
        ; ---- the layer
        ld a,(v_nl)
        cp MAXL
        jr nc,.lost
        inc a
        ld (v_nl),a
        ld (ix + R_Y),e
        ld (ix + R_H),d
        ld a,(t_x)
        ld (ix + R_X),a
        ld a,(t_w)
        ld (ix + R_W),a
        ld c,a
        ld a,(t_row)            ; its first dot
        ld d,a
        ld e,(iy + P_W)
        mul d,e
        ld l,(iy + P_SRC)
        ld h,(iy + P_SRC + 1)
        add hl,de
        ld a,(t_mir)
        ld (ix + R_DIR),a
        or a
        jr nz,.turned
        ld a,(t_skip)
        add hl,a
        ld a,(iy + P_W)
        sub c
        ld e,a
        ld d,0
        jr .step
.turned: ld a,(t_skip)
        cpl
        add a,(iy + P_W)        ; W - 1 - skip
        add hl,a
        ld a,(iy + P_W)
        add a,c
        ld e,a
        ld d,0
.step:  ld (ix + R_SRC),l
        ld (ix + R_SRC + 1),h
        ld (ix + R_STEP),e
        ld (ix + R_STEP + 1),d
        ld a,(iy + P_PAGE)
        ld b,a
        bit 0,(iy + P_CLASS)
        call z,union
        ld a,(iy + P_CLASS)     ; the hero's pictures on another object: the man, in a page behind
        cp 16
        jr nz,.page
        ld a,(SITE_LOCAL_HERO_NUMBER)
        ld hl,v_i
        cp (hl)
        jr z,.page
        inc b
.page:  ld (ix + R_PAGE),b
        ld de,R_SIZE
        add ix,de
        ret
.lost:  ld hl,v_lost
        inc (hl)
        ret
; a figure drawn for the first time in this room: into the list. L: its place in the arrays. A, D, E, H lost
meet:   inc (hl)
        push hl
        ld hl,v_figs
        ld e,(hl)
        inc (hl)
        ld d,0
        ld hl,figs
        add hl,de
        ld a,(v_i)
        ld (hl),a
        pop hl
        ret
; the box of the figures and this one. A, C, D, E, H, L lost
union:  push bc
        ld a,(ix + R_X)
        ld c,a
        add a,(ix + R_W)
        ld b,a
        ld a,(ix + R_Y)
        ld e,a
        add a,(ix + R_H)
        ld d,a
        ld a,(v_nl)
        dec a
        jr z,.set
        ld hl,u_x0
        ld a,(hl)
        cp c
        jr nc,.a
        ld c,a
.a:     inc hl
        ld a,(hl)
        cp b
        jr c,.b
        ld b,a
.b:     inc hl
        ld a,(hl)
        cp e
        jr nc,.c
        ld e,a
.c:     inc hl
        ld a,(hl)
        cp d
        jr c,.set
        ld d,a
.set:   ld a,(v_strip)          ; a strip keeps the outline of the one before: furniture counts everywhere
        or a
        jr z,.box
        ld bc,(w_x0)
        ld de,(w_y0)
.box:   ld (u_x0),bc
        ld (u_y0),de
        pop bc
        ret

; a piece from E, D long, t_neg not 0: E is below 0; the window C to B - 1
; -> carry: something of it is there: E its first place, D how many, A how many are cut off before
cut:    ld a,(t_neg)
        and e                   ; from 128 on only: 8 are added to the columns
        rla
        jr c,.cut
        ld a,e
        cp c
        jr nc,.in
.cut:   ld a,c
        sub e                   ; cut off before
        cp d
        ret nc
        ld e,a
        ld a,d
        sub e
        ld d,a                  ; left
        ld a,e
        ld e,c
        jr .end
.in:    cp b
        ret nc
        xor a
.end:   push af
        ld a,b
        sub e                   ; room
        cp d
        jr nc,.fits
        ld d,a
.fits:  pop af
        scf
        ret

; ---------------------------------------------------------------- drawing
; the first figure with its empty dots, the rest of the window empty. B: first page
base:   ld a,b
        ld (v_base),a
        ld a,(v_nl)
        or a
        jr nz,.has
        ld bc,(w_x0)            ; C: x0, B: x1
        ld de,(w_y0)            ; E: y0, D: y1
        jp fill
.has:   ld bc,(w_x0)
        ld a,(w_y0)
        ld e,a
        ld a,(rec + R_Y)
        ld d,a
        call fill               ; above
        ld bc,(w_x0)
        ld a,(rec + R_Y)
        ld e,a
        ld a,(rec + R_H)
        add a,e
        ld e,a
        ld a,(w_y1)
        ld d,a
        call fill               ; below
        ld a,(w_x0)
        ld c,a
        ld a,(rec + R_X)
        ld b,a
        call .rows              ; left
        ld a,(rec + R_X)
        ld c,a
        ld a,(rec + R_W)
        add a,c
        ld c,a
        ld a,(w_x1)
        ld b,a
        call .rows              ; right
        ld ix,rec
        ld a,SOLID
        jp draw
.rows:  ld a,(rec + R_Y)
        ld e,a
        ld a,(rec + R_H)
        add a,e
        ld d,a
; empty dots: columns C to B - 1, lines E to D - 1 of v_base
fill:   ld a,b
        sub c
        ret z
        ret c
        ld b,a
        ld a,d
        sub e
        ret z
        ret c
        ld d,a                  ; lines
        push bc
        push de
        ld e,b
        mul d,e                 ; dots x 11 / 6.4
        ld h,d
        ld l,e
        add hl,hl
        srl d
        rr e
        srl d
        rr e
        or a
        sbc hl,de
        add hl,60
        ex de,hl
        call pay
        pop de
        pop bc
        ld a,c
        ld (.x + 1),a
        ld a,MAXW
        sub b
        add a,a
        ld hl,.chain
        add hl,a
        ld (.go + 1),hl
        ld a,e
        rlca
        rlca
        rlca
        and 7
        ld hl,v_base
        add a,(hl)
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,e
        and 0x1F
        ld h,a
        ld l,c
        ld b,d
        xor a
.go:    jp .chain
.chain: DUP MAXW
        ld (hl),a
        inc l
        EDUP
        dec b
        ret z
        inc h
        bit 5,h
        jr nz,.page
.x:     ld l,0
        jp .go
.page:  ld hl,v_sl0
        inc (hl)
        ld a,(hl)
        nextreg 0x50,a
        ld h,0
        xor a
        jr .x

; every layer but the first
others: ld a,(v_nl)
        ld ix,rec
.n:     dec a
        ret z
        ret m
        ld (v_n),a
        ld de,R_SIZE
        add ix,de
        xor a
        call draw
        ld a,(v_n)
        jr .n

; layer IX on v_base; A: the entry that is left out
draw:   ld (v_dir),a
        ld a,(ix + R_W)         ; its time
        ld d,a
        ld e,(ix + R_H)
        mul d,e
        ld h,d
        ld l,e
        add hl,hl
        srl d
        rr e
        add hl,de               ; dots x 16 / 6.4
        ld d,(ix + R_H)
        ld e,11
        mul d,e
        add hl,de
        add hl,FAST_LAYER
        ex de,hl
        call pay
        ld a,(ix + R_PAGE)
        ld (v_sl6),a
        nextreg 0x56,a
        ld a,(ix + R_Y)
        rlca
        rlca
        rlca
        and 7
        ld hl,v_base
        add a,(hl)
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,(ix + R_X)
        ld (draw_i.x + 1),a
        ld (draw_d.x + 1),a
        ld l,(ix + R_STEP)
        ld h,(ix + R_STEP + 1)
        ld (draw_i.s + 2),hl
        ld (draw_d.s + 2),hl
        ld a,MAXW
        sub (ix + R_W)
        add a,a
        ld e,a
        ld d,0
        ld a,(ix + R_Y)
        and 0x1F
        ld b,a
        ld c,(ix + R_X)
        ld a,(ix + R_H)
        ld l,(ix + R_SRC)
        ld h,(ix + R_SRC + 1)
        ld (.src + 1),hl
        bit 1,(ix + R_DIR)
        push ix
        ld ixl,a
        jr nz,.turned
        ld hl,draw_i.chain
        add hl,de
        ld (draw_i.go + 1),hl
        ld hl,draw_i
        jr .on
.turned: ld hl,draw_d.chain
        add hl,de
        ld (draw_d.go + 1),hl
        ld hl,draw_d
.on:    ld (.jump + 1),hl
        ld d,b
        ld e,c
.src:   ld hl,0
        ld a,(v_dir)
.jump:  call draw_i
        pop ix                  ; its low byte was the counter
        ret

draw_i:
.go:    jp .chain
.chain: DUP MAXW
        ldix
        EDUP
.s:     add hl,0                ; to the next line of the picture
        dec ixl
        ret z
        inc d
        bit 5,d
        jr nz,.page
.x:     ld e,0
        jp .go
.page:  ld a,(v_sl0)
        inc a
        ld (v_sl0),a
        nextreg 0x50,a
        ld d,0
        ld a,(v_dir)
        jr .x
; the same for a turned picture: read from its right end
draw_d:
.go:    jp .chain
.chain: DUP MAXW
        lddx
        EDUP
.s:     add hl,0                ; to the next line of the picture
        dec ixl
        ret z
        inc d
        bit 5,d
        jr nz,.page
.x:     ld e,0
        jp .go
.page:  ld a,(v_sl0)
        inc a
        ld (v_sl0),a
        nextreg 0x50,a
        ld d,0
        ld a,(v_dir)
        jr .x

; the game's window from the second picture to Layer 2
transfer: ld a,PG_L2
        ld (v_base),a
        ld ix,copyrec
        ld a,(c_y0)
.b:     ld (ix + R_Y),a
        ld e,a
        or 0x1F
        inc a                   ; end of this page's lines
        ld b,a
        ld a,(c_y1)
        cp b
        jr nc,.whole
        ld b,a
.whole: ld a,b
        sub e
        ret z
        ld (ix + R_H),a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        add a,PG_SH
        ld (ix + R_PAGE),a
        ld a,(c_x0)
        ld (ix + R_X),a
        ld (ix + R_SRC),a
        ld c,a
        ld a,e
        and 0x1F
        or 0xC0
        ld (ix + R_SRC + 1),a
        ld a,(c_x1)
        sub c
        ld (ix + R_W),a
        neg
        ld (ix + R_STEP),a      ; 256 less the dots
        ld (ix + R_STEP + 1),0
        ld (ix + R_DIR),0
        push bc
        ld a,SOLID
        call draw
        ld ix,copyrec
        pop bc
        ld a,(c_y1)
        cp b
        ld a,b
        jr nz,.b
        ret

; ---------------------------------------------------------------- the dot round a window
; HL: the second picture's dot, DE: Layer 2's, for column C, line B
spot:   ld a,b
        rlca
        rlca
        rlca
        and 7
        add a,PG_L2
        ld (v_sl0),a
        nextreg 0x50,a
        add a,PG_SH - PG_L2
        ld (v_sl6),a
        nextreg 0x56,a
        ld a,b
        and 0x1F
        ld d,a
        or 0xC0
        ld h,a
        ld l,c
        ld e,c
        ret

; the outline of the window's own object outside its window: put there where nothing is; where it is no more, what stands behind
        MACRO RINGDOT
        ld a,(de)
        or (hl)
        jr z,.next              ; nothing there, nothing to put
        ld a,(de)
        cp b                    ; the old one
        jr z,.own
        cp c                    ; the new one
        jr z,.own
        inc a
        cp 2
        jr nc,.fig              ; a figure's dot, or an outline the ring put
        ld a,(hl)
        cp c
        jr nz,.next
        and 0xF0                ; the ring's own entry: put where nothing was
        ld (de),a
        jr .next
.fig:   dec a
        and 0x0F
        jr nz,.next             ; a figure
        ld a,(de)               ; the ring put it: of this object's kind, now or before?
        xor b
        and 0xF0
        jr z,.mine
        ld a,(de)
        xor c
        and 0xF0
        jr nz,.next
.mine:  ld a,(hl)
        cp c
        jr z,.next              ; it stays
        inc a
        cp 2
        ld a,(hl)
        jr c,.set               ; nothing, furniture
        xor a                   ; a figure's dot that was never put there: it stays away
.set:   ld (de),a
        jr .next
.own:   ld a,(hl)               ; or what it stood on: a figure behind must not keep a gap
        cp c
        jr z,.put
        inc a
        cp 2
        call nc,ask             ; a figure comes out from under it
        ld a,(hl)
.put:   ld (de),a
.next:
        ENDM
ring:   ld (v_rsp),sp
        ld a,1
        ld (v_ask),a
        ld a,(v_figs)
        ld ixl,a
        ld iy,figs
        call near
        call c,wide
.go:    ld a,(w_x1)
        ld hl,w_x0
        sub (hl)
        ld ixl,a                ; dots of a line
        ld a,(w_y1)
        ld hl,w_y0
        sub (hl)
        ld ixh,a
        ld e,ixl
        add a,e
        ld d,a
        ld e,18                 ; 2 x 57 / 6.4
        mul d,e
        call pay
        ld a,(w_y0)             ; above and below
        ld b,a
        ld a,(c_y0)
        cp b
        call nz,.flat
        ld a,(w_y1)
        ld b,a
        ld a,(c_y1)
        cp b
        jr z,.sides
        dec b
        call .flat
.sides: ld a,(w_x0)
        ld c,a
        call .up
        ld a,(w_x1)
        dec a
        ld c,a
.up:    ld a,(w_y0)
        ld b,a
        call spot
        ld bc,(v_new)           ; C: new, B: old
        ld a,ixh
        push ix
        ld ixl,a
.v:     RINGDOT
        dec ixl
        jr z,.end
        inc h
        inc d
        bit 5,d
        jr z,.v
        call page2
        jr .v
.end:   pop ix
        ret
.flat:  ld a,(w_x0)
        ld c,a
        call spot
        ld bc,(v_new)
        push ix
        call hdots
        pop ix
        ret
; The game's list for the window holds what touches the window, not what only ends where the window begins; the ring round it lies on
; those. A thing right beside a gem, of which the gem's outline had covered a line, stayed without it when the outline went on.
; IXL objects of the list IY: is there one on show that ends where the window begins? -> carry
near:   ld a,ixl
        or a
        ret z
        ld e,a
        ld d,NEARS
        mul d,e
        call pay
        ld bc,(WX)              ; C: x0, B: x1
        ld de,(WX + 4)          ; E: y0, D: y1
        ASSERT low SITE_LOCAL_OBJ_BOTTOM == 0 && SITE_LOCAL_OBJ_RIGHT == SITE_LOCAL_OBJ_BOTTOM - 0x100
        ASSERT SITE_LOCAL_OBJ_TOP == SITE_LOCAL_OBJ_RIGHT + 0x80 && SITE_LOCAL_OBJ_LEFT == SITE_LOCAL_OBJ_TOP - 0x100
        ASSERT low SITE_LOCAL_OBJ_FLAGS == 0x80 && low SITE_LOCAL_OBJ_PICTURE == 0x80
.n:     ld l,(iy + 0)
        inc iy
        ld h,high SITE_LOCAL_OBJ_BOTTOM
        ld a,(hl)
        cp e
        jr z,.look
        dec h
        ld a,(hl)               ; right
        cp c
        jr z,.look
        set 7,l
        ld a,(hl)               ; top
        cp d
        jr z,.look
        dec h
        ld a,(hl)               ; left
        cp b
        jr z,.look
.next:  dec ixl
        jr nz,.n
        or a
        ret
.look:  res 7,l                 ; beside it all along?
        ld h,high SITE_LOCAL_OBJ_BOTTOM
        ld a,(hl)
        cp e
        jr c,.next
        dec h
        ld a,(hl)
        or a
        jr z,.next              ; not on show
        cp c
        jr c,.next
        set 7,l
        ld a,d
        cp (hl)
        jr c,.next
        dec h
        ld a,b
        cp (hl)
        jr c,.next
        scf
        ret

; a figure comes out from under an outline: furniture beside the window may stand before it, and the figure's picture may reach out
; of its box, where no window has painted it. All once more, from the start
ask:    ld a,(v_ask)
        or a
        ret z
        ld sp,(v_rsp)
        call wide
        jp ring.go

; the window's own figure comes first in the list, the one drawn last. One without a ring that only takes another step where it stands
; (as wide, turned the same way, the window no more than its box) keeps its place: what older windows have painted beyond its box
; is still there, and pictures of one width are alike there
front:  ld a,(v_obj)
        ld e,a
        or 0x80
        ld l,a
        ld h,high known
        ld a,(hl)
        or a
        ret z
        ld h,high SITE_LOCAL_OBJ_FLAGS
        ld a,(hl)
        and 2
        rrca
        rrca
        rrca
        or 0x80
        ld b,a                  ; 0x80, 0x40: turned, its width
        ld h,high SITE_LOCAL_OBJ_LEFT
        ld d,(hl)
        res 7,l
        inc h
        ld a,(hl)               ; right
        ld c,a
        sub d
        and 0x3F
        or b
        ld b,a
        set 7,l
        ld h,high known
        ld a,(hl)
        ld (hl),b
        cp b
        jr nz,.new
        ld a,(v_ring)
        or a
        jr nz,.new
        ld b,c
        ld c,d
        ld hl,(WX)
        sbc hl,bc
        jr nz,.new
        ld h,high SITE_LOCAL_OBJ_TOP
        ld l,e
        set 7,l
        ld c,(hl)
        inc h
        res 7,l
        ld b,(hl)               ; bottom
        ld hl,(WX + 4)
        or a
        sbc hl,bc
        ret z
.new:   ld a,e
        or 0x80
        ld l,a
        ld bc,(WX)
        ld h,high spans
        ld (hl),c
        ld l,e
        ld (hl),b
        ld a,e
        ld hl,figs
        ld bc,128
        cpir
        dec hl
        ld a,127
        sub c                   ; its place
        ret z
        ld c,a
        ld a,e
        ld d,h
        ld e,l
        dec hl
        lddr
        ld (de),a
        ret

; for the ring only: another figure's picture, if it is wider than its box, ends where its own last window ended. BC: the window's columns, L: the place in the arrays
boxed:  bit 0,(iy + P_CLASS)
        ret nz
        ld a,(v_i)
        ld h,a
        ld a,(v_obj)
        cp h
        ret z
        ld h,high SITE_LOCAL_OBJ_LEFT
        ld a,(hl)
        res 7,l
        ld h,high SITE_LOCAL_OBJ_RIGHT
        neg
        add a,(hl)
        add a,2
        cp d
        ret z                   ; as wide as the picture
        ld a,(v_i)              ; is its place younger than the last window of this one? Else that window has painted all of it
        or 0x80
        ld l,a
        ld h,high known
        ld a,(hl)
        rla
        ret nc
        push de
        ld de,(v_obj)
        ld a,(v_i)
        ld d,a
        ld hl,figs
.s:     ld a,(hl)
        inc hl
        cp e
        jr z,.older
        cp d
        jr nz,.s
.older: cp d
        pop de
        ret nz
        ld a,(v_i)              ; the columns of its own last window
        ld l,a
        ld h,high spans
        ld a,(t_mir)
        or a
        ld a,(hl)
        jr nz,.turned
        add a,8
        cp b
        ret nc
        ld b,a
        jr .empty
.turned: set 7,l
        ld a,(hl)
        add a,8
        cp c
        ret c
        ld c,a
.empty: ld a,c
        cp b
        ret c
        pop af                  ; nothing of it is in the window
        ret

; the second picture anew for the window and the dot round it, in the order the game's own sort gives for that; the game's bytes
; are put back
note:   ld hl,L_N               ; in the painter's place
        ld e,(hl)
        inc (hl)
        ld d,h
        ld (de),a
        ret
loosely: push hl                ; ... for one outside the sort: the game's loop needs HL
        call note
        pop hl
        ret
wide:   ld hl,(v_fix)           ; and v_all: they belong to the window itself
        push hl
        xor a
        ld (v_ask),a
        ld a,GAME6
        ld (v_sl6),a
        nextreg 0x56,a
        ld de,store
        ld hl,L_ITEMS
        ld bc,128
        ldir
        ld hl,SITE_LOCAL_SORT_LISTS
        ld bc,128
        ldir
        ld hl,SITE_LOCAL_SORT_SCRATCH
        ld bc,18
        ldir
        ld hl,SITE_LOCAL_SORT_COUNTS
        ld bc,64
        ldir
        ld a,(SITE_LOCAL_SORT_FLAG)
        ld (de),a
        ld hl,(w_x0)
        ld a,h
        sub 8
        ld h,a
        ld a,l
        sub 8
        jr nc,.x
        xor a
.x:     ld l,a
        ld (WX),hl
        ld hl,(w_y0)
        ld (WX + 4),hl
        ld hl,note
        ld (SITE_LOCAL_CALL_PAINTER + 1),hl
        ld hl,loosely
        ld (SITE_LOCAL_LOOSE_PAINTER + 1),hl
        call SITE_LOCAL_COMPOSE
        ld hl,h_paint
        ld (SITE_LOCAL_CALL_PAINTER + 1),hl
        ld hl,h_loose
        ld (SITE_LOCAL_LOOSE_PAINTER + 1),hl
        ld hl,store + 128
        ld de,SITE_LOCAL_SORT_LISTS
        ld bc,128
        ldir
        ld de,SITE_LOCAL_SORT_SCRATCH
        ld bc,18
        ldir
        ld de,SITE_LOCAL_SORT_COUNTS
        ld bc,64
        ldir
        ld a,(hl)
        ld (SITE_LOCAL_SORT_FLAG),a
        xor a
        ld (v_nl),a
        ld ix,rec
        inc a
        ld (v_box),a
        call layers
        xor a
        ld (v_box),a
        ld b,PG_SH
        call base
        call others
        ld hl,store
        ld de,L_ITEMS
        ld bc,128
        ldir
        pop hl
        ld (v_fix),hl
        ld de,WIDE
        jp pay
hdots:
.h:     RINGDOT
        inc l
        inc e
        dec ixl
        jr nz,.h
        ret
page2:  ld d,0
        ld h,0xC0
        ld a,(v_sl0)
        inc a
        ld (v_sl0),a
        nextreg 0x50,a
        add a,PG_SH - PG_L2
        ld (v_sl6),a
        nextreg 0x56,a
        ret

; a strip's column next to the strip before: outline dots that one put here stay where nothing else is
keep:   ld a,(v_left)
        or a
        ld a,(c_x0)
        jr nz,.c
        ld a,(c_x1)
        dec a
.c:     call column
.v:     ld a,(hl)
        or a
        jr nz,.n
        ld a,(de)
        ld (hl),a
.n:     dec b
        ret z
        call down
        jr .v
; a line down in both pictures
down:   inc h
        inc d
        bit 5,d
        ret z
        jr page2
; column A of the strip: HL, DE at its top, B lines
column: ld c,a
        ld a,(c_y0)
        ld b,a
        call spot
        ld a,(c_y1)
        ld hl,c_y0
        sub (hl)
        ld b,a
        ld a,(c_y0)
        and 0x1F
        or 0xC0
        ld h,a
        ld l,c
        ld de,1550              ; not-address: T: 192 dots
        push hl
        call pay
        pop hl
        ld a,h
        and 0x1F
        ld d,a
        ld e,c
        ret
; the outline a dot outside the strip: into the strip that comes (over what the old room left), and into the one before
reach:  ld a,(v_left)
        or a
        ld a,(w_x0)
        ld c,a
        ld a,(c_x1)
        jr nz,.c
        ld a,c
.c:     call column             ; ahead
.v:     ld a,(hl)
        and 0x0F
        cp 3
        ld a,(hl)
        jr z,.set
.zero:  xor a
.set:   ld (de),a
        dec b
        jr z,.back
        call down
        jr .v
.back:  ld a,(v_left)
        or a
        ld a,(w_x0)
        jr nz,.b
        ld a,(c_x1)
.b:     call column             ; behind
.w:     ld a,(hl)
        and 0x0F
        cp 3
        jr nz,.n
        ld a,(de)
        inc a
        cp 2
        jr nc,.n
        ld a,(hl)
        ld (de),a
.n:     dec b
        ret z
        call down
        jr .w

; C: flags, L: the object's place in the arrays: turned round since? Another number: does the painter take another width from it?
; The game's descriptor: dots a line at + 2
placed: ld a,c
        rlca
        rlca
        and 3
        ld b,a
        ld a,(t_mir)
        xor b
        cp 2
        jr nc,placed.odd        ; turned round since
        ld h,high SITE_LOCAL_OBJ_NUMBER
        add a,(hl)
        ld h,high SITE_LOCAL_OBJ_PICTURE
        cp (hl)
        ret z
wider:  push hl
        ld a,(v_i)
        call SITE_LOCAL_SHAPE_OF
        inc hl
        inc hl
        ld a,(hl)
        pop hl
        dec a
        and 0xF8
        add a,8 + 2             ; whole bytes and the margin, as in the table
        cp (iy + P_W)
        ret z
placed.odd:
        ld a,1
        ld (v_fix),a
        ret

; The game changes a figure's number or side first and places it (picture, box) when its own window is drawn. A window drawn between
; the two is painted with the columns of the new and the picture of the old: the painter reads beside the emptied picture, and the
; room gets stray dots. Then the window is painted and copied once more by the game's own painter without its figures, in the order
; noted. Still in the fast part, on the game's own stack.
again:  ld (v_sp2),sp
        ld sp,(v_sp)
        exx                     ; the painter's own, left as the first time left them
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        xor a
        ld (v_fix),a
        ld (L_N),a
        inc a
        ld (v_in),a
        ld hl,(WX + 4)          ; the buffer: bytes a line x lines, one more does no harm
        ld a,h
        sub l
        ld d,a
        ld hl,(WX + 2)
        ld a,h
        sub l
        rrca
        rrca
        rrca
        ld e,a
        mul d,e
        ld b,d
        ld c,e
        ld hl,SITE_LOCAL_BUFFER
        ld (hl),0
        ld de,SITE_LOCAL_BUFFER + 1
        ldir
.o:     ld hl,L_N
        ld a,(v_all)
        cp (hl)
        jr z,.done
        ld l,(hl)
        ld a,(hl)
        ld c,a
        add a,low SITE_LOCAL_OBJ_PICTURE
        ld l,a
        ld h,high SITE_LOCAL_OBJ_PICTURE
        ld e,(hl)
        ld d,high classes
        ld a,(de)
        or a
        jr z,.paint
        ld h,high SITE_LOCAL_OBJ_FLAGS
        bit 4,(hl)
        jr nz,.next             ; a figure: Layer 2 has it
        ld a,c
        call h_loose            ; an icon with its true picture; it is noted again at its place
        jr .o
.paint: ld a,c
        call SITE_LOCAL_PAINTER
.next:  ld hl,L_N
        inc (hl)
        jr .o
.done:  call SITE_LOCAL_COPY
        xor a
        ld (L_N),a
        ld (v_in),a
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        ld sp,(v_sp2)
        ld de,AGAIN
        jp pay

; DE T more
pay:    push hl
        ld hl,(v_cost)
        add hl,de
        ld (v_cost),hl
        pop hl
        ret

        ALIGN 256
classes: ds 256,0               ; 1: a figure's picture (read at the caller's speed: in the alternate ROM too)
regs:   ds 20,0                 ; the start-up tail's register block
; ================================================================ tables of the RAM page (the build writes them)
        ALIGN 256
pics:   ds 256 * 8,0
pal:    ds 256,0xE3             ; not-address: Layer 2 colours by entry
v_rsp:  dw 0
v_ask:  db 0                    ; 1: the ring has not been put together by itself
v_box:  db 0                    ; 1: other figures end where their own last windows ended
v_figs: db 0                    ; figures drawn since the room began
figs:   ds 128,0                ; the figures drawn since the room began
store:  ds 128 + 128 + 18 + 64 + 1,0    ; the game's bytes while its sort runs once more
        ALIGN 256
spans:  ds 256,0                ; by object: the end and (from 128 on) the beginning of the last window of its own
code_end:
        ASSERT code_end <= HW_SCREEN

; ================================================================ start-up, called by the loader's stub
        ORG 0xD000              ; not-address: the origin of the stub's setup
SETUP_WINDOW EQU 0xA000         ; not-address: the window of slot 5
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,PG_SH + 6 - PG_L2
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
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes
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
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a dot
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,8
        nextreg 0x18,247
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
; The figures' pictures leave the game's memory here (ink 0, mask 255), after the start-up maker has read them.
; The patch puts the list behind this code: place (2), pairs of bytes (2); a place of 0 ends it.
        ld hl,blanks
.e:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
.f:     xor a
        ld (de),a
        inc de
        dec a
        ld (de),a
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.f
        jr .e
blanks:
setup_end:

        SAVEBIN "insideouting_code.bin",ORGP,code_end-ORGP
        SAVEBIN "insideouting_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

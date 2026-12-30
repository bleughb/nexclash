; Power Drift (Activision 1989, 128K): the rivals, the player's vehicle, the driver's head and the smoke as 4-bit hardware sprites.
; Engine nexclash/power_drift.py, facts games/power_drift.md; every game address is a SITE_* name (docs/sites/power_drift.json).
; The game draws a view of 128 lines into a buffer, far to near, and copies it to the screen. Here the drawers leave the vehicles out and note
; them; whatever is drawn later (road, posts, beams, the gear box) is cut out of the noted vehicles, cell by cell; at the end of the pass the
; sprites are made ready, and the copy arms a Copper list that puts them all up at one line of the next frame, above the view.
; Everything runs in two pages of its own at slots 0 and 1, reached by a stub in 64 bytes of bank 5 the game never uses. The game runs its whole
; pass with interrupts off and writes port 0x7FFD in none of the hooked places, so no handler and no paging can come between.
; R is not kept: the game has no LD A,R.
        DEVICE ZXSPECTRUMNEXT
PG_CODE EQU 24                                  ; not-address: these hooks, slot 0
PG_MASK EQU 25                                  ; not-address: the cut masks, slot 1
PG_RES  EQU 26                                  ; not-address: rivals and smoke, slot 2 while they are read
PG_CAR  EQU 27                                  ; not-address: the player's car
PG_BIKE EQU 28                                  ; not-address: the motorbike
PG_HEAD EQU 29                                  ; not-address: the drivers' heads, six drivers a page
GAME_P2 EQU 10                                  ; not-address: the game's own page in slot 2
CODE_ORG EQU 0x0000                             ; not-address: slot 0
MASKS   EQU 0x2000                              ; not-address: slot 1
MASKEND EQU 0x4000                              ; not-address: its end
STORE   EQU 0x4000                              ; not-address: a size or count: slot 2
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
STUB_ORG EQU SITE_LOCAL_STUB

XB      EQU 8                                   ; columns are counted from 8: a car may begin left of the view
MAXP    EQU 16                                  ; pictures in a pass: at most 11 rivals and 3 of the player's
MAXS    EQU 100                                 ; not-address: sprites
N_RES   EQU 57                                  ; not-address: patterns of rivals (33) and smoke (24)
N_HEAD  EQU 10                                  ; the driver's head: 5 pictures of 2
D_HEAD  EQU 57                                  ; not-address: pattern places: the head
D_OWN   EQU 67                                  ; not-address: the player's vehicle, two sets of 10 in turn
D_CUT   EQU 87                                  ; not-address: cut copies, two sets of 16 in turn
MAXCUT  EQU 16
SHOWLINE EQU 40                                 ; not-address: the video line of the change: above the view (line 64)

; a noted picture
P_X0    EQU 0                                   ; columns + XB
P_X1    EQU 1
P_Y0    EQU 2
P_Y1    EQU 3
P_MASK  EQU 4                                   ; its cut mask, 16 bytes a line, or 0
P_COLS  EQU 6
P_ROWS  EQU 7
P_FIRST EQU 8                                   ; its first pattern in the store
P_KIND  EQU 9                                   ; 0 rival, 1 the player's vehicle, 2 head, 3 smoke
P_ATTR  EQU 10                                  ; colours of the driver, bit 3 turned
P_W     EQU 11
PSZ     EQU 16                                  ; bytes of an entry
        INCLUDE "lib/hlib_speed.asm"

; =============================== the stub, bank 5 ===============================
        ORG STUB_ORG
s_fast: nextreg 0x07,3
        nextreg 0x50,PG_CODE
        nextreg 0x51,PG_MASK
        jp hk_fast
s_slow: nextreg 0x50,PG_CODE                    ; the places that come once a pass: the speed the game runs at is read again
        nextreg 0x51,PG_MASK
        jp hk_slow
s_out:  nextreg 0x50,0xFF
        nextreg 0x51,0xFF
s_spd2: nextreg 0x07,0                          ; speed: inside the hook: hk_slow writes the game's own speed into this operand
        ret
s_text: ld a,0                                  ; vehicles noted in this pass. The menus print too, with interrupts on: no page is changed there
        or a
        jr nz,s_fast
        ld hl,(SITE_LOCAL_TEXT_PLACE)           ; the site's own
        ret
stub_end:
        ASSERT stub_end - STUB_ORG <= 64

; =============================== slot 0 ===============================
        ORG CODE_ORG
hk_slow: ld (gsp),sp
        ld sp,hstack
        push af
        push bc
        HLIB_SPEED_IN_ABC v_speed
        ld (s_spd2+3),a
        jr hk_in
hk_fast: ld (gsp),sp
        ld sp,hstack
        push af
        push bc
hk_in:  push de
        push hl
        push ix
.neg_iy: push iy
        ld hl,(gsp)
        ld l,(hl)                               ; the low byte of the return address: all places differ
        ld h,vec >> 8
        ld e,(hl)
        inc h
        ld d,(hl)
        ex de,hl
        jp (hl)
S_A     EQU hstack - 1                          ; the game's registers
S_B     EQU hstack - 3
S_C     EQU hstack - 4
S_BC    EQU hstack - 4
S_DE    EQU hstack - 6
S_L     EQU hstack - 8
S_H     EQU hstack - 7
S_HL    EQU hstack - 8
S_IXL   EQU hstack - 10
S_AF    EQU hstack - 2
hk_exit: pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(gsp)
        jp s_out

; back into the game at DE, behind which it returns to the hooked place
redirect: ld hl,(gsp)
        dec hl
        dec hl
        ld (gsp),hl
        ld (hl),e
        inc hl
        ld (hl),d
        jr hk_exit

; ---- the view's sky and ground are filled at 28 MHz. How long the original takes depends on the hills: the filler goes down the list of the
; horizon's heights from 0xE781 and leaves IX where it stopped. The time saved goes to the wait, in turns ----
h_fill: call SITE_LOCAL_VIEW_FILL
        ld (S_IXL),ix
        ld (S_HL),hl
        ld (S_DE),de
        ld (S_BC),bc
        push af
        pop hl
        ld (S_AF),hl
        ld a,ixl
        sub SITE_LOCAL_HORIZON & 255
        cp FILL_FLAT
        jr c,.few                               ; the ground begins high: all below is one plain field
        ld de,FILL_LEVEL
        jr z,.add                               ; no hill
        ld b,a
        ld hl,SITE_LOCAL_HORIZON
        ld a,(hl)
.min:   cp (hl)
        jr c,.no
        ld a,(hl)
.no:    inc l
        djnz .min
        cpl
        ld d,a                                  ; 255 less the lowest
.neg_hills: ld e,FILL_DEEP
        mul d,e
        jr .add
.few:   ld d,a
        ld e,FILL_STEP
        mul d,e
        add de,FILL_HIGH
.add:   ld (v_owed),de
        jp hk_exit
FILL_FLAT EQU 21                                ; heights the filler reads where the horizon is level
FILL_LEVEL EQU 991                              ; not-address: turns: what each kind of horizon takes more than the shortest one
FILL_DEEP EQU 9                                 ; not-address: turns: for each line of depth
FILL_HIGH EQU 648                               ; not-address: turns
FILL_STEP EQU 23                                ; not-address: turns: for each height that was read

; ---- a rival begins: IX = its place in the list of the pass, (IX+2) which one it is ----
h_rival: ld a,(ix+2)
        inc a
        ld hl,SITE_LOCAL_DRIVERS
        add hl,a
        ld a,(hl)
        and 15
.neg_who: swapnib
        ld (v_who),a
        ld a,0x23                               ; not-address: the site's own LD A,n
        ld (S_A),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        exx                                     ; the site's own
        ld sp,(gsp)
        jp s_out

; ---- the player's vehicle begins ----
h_own:  ld a,(SITE_LOCAL_DRIVERS)
        and 15
        swapnib
        ld (v_who),a
        ld (v_me),a
        ld a,1
        ld (v_drawn),a
        ld hl,cartab
        ld a,(SITE_LOCAL_OWN_RECORD)            ; lines of its first picture: 21 the car, 40 the motorbike
        cp 21
        jr z,.set
        ld hl,biketab
        cp 40                                   ; not-address: lines
        jr z,.set
        ld hl,notab                             ; the aeroplane, which this release never loads: the game's own drawing
.set:   ld (v_own),hl
        ld de,SITE_LOCAL_OWN_DRAW
        jp redirect

; ---- a drawer: HL picture, DE buffer, B lines; IX = the place's line of `sites`: +0 where it keeps SP, +2 bytes wide (0: cut), +3 turned ----
h_draw: ld hl,(gsp)
        inc hl
        inc hl
        ex de,hl                                ; the SP the drawer had
        ld hl,(ix+0)
        ld (hl),e
        inc hl
        ld (hl),d
        ex de,hl                                ; who called it
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        cp SITE_LOCAL_RIVAL_BACK >> 8
        jr nz,.own
        ld a,e
        cp SITE_LOCAL_RIVAL_BACK & 255
        jr nz,h_scen
        ld hl,rivtab
        ld bc,npart_rival
        jr find
.own:   cp SITE_LOCAL_OWN_HEAD >> 8
        jr nz,h_scen
        ld a,e
        ld hl,(v_own)
        ld bc,npart_own
        cp SITE_LOCAL_OWN_HEAD & 255
        jr z,find
        ld hl,headtab
        ld bc,npart_head
        cp SITE_LOCAL_OWN_SMOKE & 255
        jr z,find
        ld hl,smoketab
        ld bc,npart_smoke
        cp SITE_LOCAL_OWN_BACK & 255
        jr nz,h_scen
        ; which picture: base, bytes a line, sprites across, down, first pattern, bytes wide; a car cut at the left begins inside its line
find:   ld a,c
        ld (n_kind),a
        ld a,(v_n)
        cp MAXP
        jr nc,h_scen
        ld de,(S_HL)
.look:  ld a,(hl)
        inc hl
        ld c,a
        ld b,(hl)
        inc hl
        or b
        jr z,h_scen                             ; not one of ours: the game draws it
        push hl
        ex de,hl
        and a
        sbc hl,bc
        ex de,hl
        pop hl
        jr c,.no
        ld a,d
        or a
        jr nz,.no
        ld a,e
        cp (hl)
        jp c,note
.no:    ex de,hl
        add hl,bc
        ex de,hl
        ld bc,6                                 ; the rest of the line
        add hl,bc
        jr .look

; ---- something else is drawn: its set dots go out of every vehicle noted so far ----
h_scen: ld a,(v_n)
        or a
        jr nz,.neg_scen
        ld hl,(v_owed)
        ld de,(v_miss)
        add hl,de
        ld (v_owed),hl
        jp hk_exit
.neg_scen: ld (w_parts),a
        ld hl,(v_owed)
        ld de,(v_scen)
        add hl,de
        ld (v_owed),hl
        ld hl,(S_HL)
        ld (w_src),hl
        ld de,(S_DE)
        ld a,(S_B)
        ld b,a
        call xy_of_de
        ld (w_x),hl
        ld a,(ix+3)
        ld (w_mir),a
        ld a,(ix+2)
        ld l,0
        or a
        jr nz,.haw
        ld a,(SITE_LOCAL_CLIP_SKIP)
        ld l,a
        ld a,(SITE_LOCAL_CLIP_WIDTH)
.haw:   ld (w_w),a
        ld c,a
        add a,a
        add a,l
        ld (w_stride),a
        ld hl,(w_x)
        ld a,l
        add a,c
        ld (w_x1),a
        ld a,h
        add a,b
        jr nc,.h1
        ld a,255
.h1:    ld (w_y1),a
        ld iy,parts
.part:  call crosses
        jr nc,.next
        call clock_on
        call cut_picture
        call clock_off
.next:  ld de,PSZ
        add iy,de
        ld hl,w_parts
        dec (hl)
        jr nz,.part
        jp hk_exit

; ---- a vehicle's picture is noted and not drawn. HL = the table's line behind the base, E = how far the picture was entered ----
note:   ld a,(v_n)
        ld c,a
        inc a
        ld (v_n),a
        ld (s_text+1),a
        ld a,c
        swapnib
        ld c,a
        ld b,0
        ld iy,parts
        add iy,bc
        ld a,e
        srl a
        ld c,a                                  ; columns left out at the left
        inc hl
        ld a,(hl)
        ld (iy+P_COLS),a
        inc hl
        ld a,(hl)
        ld (iy+P_ROWS),a
        inc hl
        ld a,(hl)
        ld (iy+P_FIRST),a
        inc hl
        ld a,(hl)
        ld (iy+P_W),a
        ld (iy+P_MASK),b
        ld (iy+P_MASK+1),b
        ld a,(n_kind)
        ld (iy+P_KIND),a
        ld a,(ix+3)
        or a
        jr z,.notturned
        ld hl,S_IXL                             ; a turned drawer counts its lines in IXL down to 0
.neg_ixl: ld (hl),0
.notturned: ld b,a
        ld a,(v_who)
        or b
        ld (iy+P_ATTR),a
        ld de,(S_DE)
        call xy_of_de
        ld a,l
.neg_left: sub c
        ld (iy+P_X0),a
        add a,(iy+P_W)
        ld (iy+P_X1),a
        ld a,h
        ld (iy+P_Y0),a
        ld hl,v_ymin
        cp (hl)
        jr nc,.lo
        ld (hl),a
.lo:    ld hl,S_B
        add a,(hl)
        ld (iy+P_Y1),a
        inc hl
        ld hl,v_ymax
        cp (hl)
        jr c,.hi
        ld (hl),a
.hi:    ; the time the drawer would have taken goes to the wait at the end of the pass
        ld a,(ix+4)
        or a
        jr nz,.time
        ld a,(SITE_LOCAL_CLIP_WIDTH)            ; the cut drawer: 22 turns a line and 11 a byte
        ld d,a
        ld e,11
        mul d,e
        ld a,e
        add a,22
.time:  ld e,a
        ld a,(S_B)
        ld d,a
        mul d,e
        ld hl,(v_owed)
        add hl,de
        ld de,(v_call)
        add hl,de
        ld (v_owed),hl
        ld hl,(gsp)                             ; out by the drawer's own way: EXX : RET
        ld (hl),SITE_LOCAL_DRAW_OUT & 255
        inc hl
        ld (hl),SITE_LOCAL_DRAW_OUT >> 8
        jp hk_exit

; DE = place in the buffer -> L = column + XB, H = line
xy_of_de: ld a,e
        and 0x1F                                ; not-address: mask
        add a,XB
        ld l,a
        ld a,e
        and 0xE0                                ; not-address: mask
        rrca
        ld h,a
        ld a,d
        and 0x0F                                ; not-address: mask
        or h
        ld h,a
        ret

; does the rectangle w_* touch picture IY? carry = yes
crosses: ld a,(iy+P_X0)
        ld hl,w_x1
        cp (hl)
        ret nc
        ld a,(w_x)
        cp (iy+P_X1)
        ret nc
        ld a,(iy+P_Y0)
        ld hl,w_y1
        cp (hl)
        ret nc
        ld a,(w_x+1)
        cp (iy+P_Y1)
        ret

; the mask of picture IY, made empty when it is first cut. carry = there is no room (the picture stays whole)
need_mask: ld a,(iy+P_MASK+1)
        or a
        ret nz
        ld a,(iy+P_Y1)
        sub (iy+P_Y0)
        ld d,a
        ld e,16
        mul d,e
        ld hl,(v_free)
        push hl
        add hl,de
        ld a,h
        cp MASKEND >> 8
        jr nc,.none
        ld (v_free),hl
        pop hl
        ld (iy+P_MASK),hl
        ld (dma_dst),hl
        ld (dma_zlen),de
        ld hl,dma_zero
        ld bc,(dma_zerol << 8) | 0x6B           ; not-address: length, the DMA's port
        otir
        and a
        ret
.none:  pop hl
        scf
        ret

; the overlap of w_* with picture IY -> o_x, o_n columns; o_y, o_rows lines; o_dst in the mask (its column 0 is the one left of the picture)
overlap: ld a,(w_x)
        cp (iy+P_X0)
        jr nc,.a
        ld a,(iy+P_X0)
.a:     ld (o_x),a
        ld c,a
        ld a,(w_x1)
        cp (iy+P_X1)
        jr c,.b
        ld a,(iy+P_X1)
.b:     sub c
        ld (o_n),a
        ld a,(w_x+1)
        cp (iy+P_Y0)
        jr nc,.c
        ld a,(iy+P_Y0)
.c:     ld (o_y),a
        ld b,a
        ld a,(w_y1)
        cp (iy+P_Y1)
        jr c,.d
        ld a,(iy+P_Y1)
.d:     sub b
        ld (o_rows),a
        ld a,b
        sub (iy+P_Y0)
        ld d,a
        ld e,16
        mul d,e
        ld a,c
        sub (iy+P_X0)
        inc a
        add de,a
        ld hl,(iy+P_MASK)
        add hl,de
        ld (o_dst),hl
        ret

; a column drawer's dots (ink, or not mask) into picture IY's mask
cut_picture: call need_mask
        ret c
        call overlap
        ld a,(o_y)
        ld hl,w_x+1
        sub (hl)
        ld e,a
        ld a,(w_stride)
        ld d,a
        mul d,e
        ld hl,(w_src)
        add hl,de
        ld a,(o_x)
        ld bc,(w_x)
        sub c
        ld c,a                                  ; columns into the writer
        ld a,(o_rows)
        ld b,a
        ld de,(o_dst)
        ld a,(w_mir)
        or a
        jr nz,.mir
        ld a,c
        add a,a
        add hl,a
.row:   push hl
        push de
        ld a,(o_n)
        ld c,a
.byte:  ld a,(hl)
        cpl
        inc hl
        or (hl)
        inc hl
        ex de,hl
        or (hl)
        ld (hl),a
        inc hl
        ex de,hl
        dec c
        jr nz,.byte
        pop de
        pop hl
        ld a,(w_stride)
        add hl,a
        ld a,16
        add de,a
        djnz .row
        ret
.mir:   ld a,(w_w)                              ; turned: from the line's other end, the bits the other way round
        dec a
        sub c
        add a,a
        add hl,a
.mrow:  push hl
        push de
        ld a,(o_n)
        ld c,a
.mbyte: ld a,(hl)
        cpl
        inc hl
        or (hl)
        dec hl
        dec hl
        dec hl
        mirror a
        ex de,hl
        or (hl)
        ld (hl),a
        inc hl
        ex de,hl
        dec c
        jr nz,.mbyte
        pop de
        pop hl
        ld a,(w_stride)
        add hl,a
        ld a,16
        add de,a
        djnz .mrow
        ret

; ---- one line of the road: B the right edge, C the left one (column pair, edge picture), DE' the line ----
h_road: ld hl,v_roads
        inc (hl)
        ld a,(v_n)
        or a
        jr z,.out
        inc l                                   ; v_roadsn: with vehicles to hold it against
        inc (hl)
        ld b,a
        exx
        ld a,e
        and 0xE0                                ; not-address: mask
        rrca
        ld l,a
        ld a,d
        exx
        ld c,a
        exx
        ld a,l
        exx
        ld l,a
        ld a,c
        and 0x0F                                ; not-address: mask
        or l
        ld c,a                                  ; the line
        ld hl,v_ymax
        cp (hl)
        jr nc,.out
        ld hl,v_ymin
        cp (hl)
        jr c,.out
        ld iy,parts
.part:  ld a,c
        cp (iy+P_Y0)
        jr c,.no
        cp (iy+P_Y1)
        jr nc,.no
        push bc
        call clock_on
        pop bc
        push bc
        ld a,c
.neg_road: call road_cut
        call clock_off
        pop bc
.no:    ld de,PSZ
        add iy,de
        djnz .part
.out:   ld a,(S_B)                              ; the site's own LD A,B : AND 15
        ld b,a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld a,b
        and 0x0F                                ; not-address: mask
        ld sp,(gsp)
        jp s_out

; line A of the road goes over picture IY
road_cut: ld (o_y),a
        call need_mask
        ret c
        ld a,(o_y)
        sub (iy+P_Y0)
        ld d,a
        ld e,16
        mul d,e
        ld hl,(iy+P_MASK)
        add hl,de
        inc hl
        ex de,hl                                ; DE = the mask's line
        ld a,(S_B)
        and 0xF0                                ; not-address: mask
        rrca
        rrca
        rrca
        add a,XB
        ld (r_col),a
        ld a,(S_C)
        and 0xF0                                ; not-address: mask
        rrca
        rrca
        rrca
        add a,XB
        ld (l_col),a
        ld c,(iy+P_X0)
        ld b,(iy+P_W)
.col:   ld hl,r_col
        ld a,c
        sub (hl)
        jr c,.left
        ld l,2
        jr z,.right
        dec a
        jr nz,.next                             ; behind the right edge
        ld l,a
.right: ld a,(S_B)
        and 0x0F                                ; not-address: mask
        add a,a
        add a,a
        add a,l
        add a,64                                ; the right edges lie behind the left ones
        jr .edge
.left:  ld a,(l_col)
        cp (hl)
        jr z,.next                              ; both edges in one pair: only the right one is drawn
        ld l,a
        ld a,c
        sub l
        jr c,.next
        ld l,0
        jr z,.lft
        dec a
        ld a,255
        jr nz,.put                              ; between the edges
        ld l,2
.lft:   ld a,(S_C)
        and 0x0F                                ; not-address: mask
        add a,a
        add a,a
        add a,l
.edge:  ld hl,SITE_LOCAL_ROAD_EDGE
        add hl,a
        ld a,(hl)
        cpl
        inc hl
        or (hl)
.put:   ex de,hl
        or (hl)
        ld (hl),a
        ex de,hl
.next:  inc de
        inc c
        djnz .col
        ret

; ---- how long the work took that differs from pass to pass: video lines (228 T), added up for the wait at the end of the pass ----
video:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1F                               ; not-address: NextReg: the video line's low byte
        out (c),a
        inc b
        in a,(c)
        ret
clock_on: call video
        ld (v_from),a
        ret
clock_off: call video
        ld hl,v_from
        sub (hl)
        cp 201                                  ; not-address: from line 310 to 0 the byte goes on 201 too far
        jr c,.a
        sub 201                                 ; not-address: as above
.a:     ld hl,(v_lines)
        add hl,a
        ld (v_lines),hl
        ret

; ---- the gear box: columns 2 and 3 of lines 96 to 119 ----
h_gear: ld a,(v_n)
        or a
        jr z,.out
        ld (w_parts),a
        ld hl,96 * 256 + XB + 2                 ; not-address: line and column
        ld (w_x),hl
        ld hl,120 * 256 + XB + 4                ; not-address: behind them
        ld (w_x1),hl
        ld hl,0xFFFF                            ; not-address: whole bytes
        ld (fill_h),hl
.neg_gear: call fill_all
.out:   ld a,(SITE_LOCAL_GEAR_VALUE)
        ld (S_A),a
        jp hk_exit

; ---- a letter: 8 dots, 16 lines, whole bytes; the same printer writes beside the view ----
h_text: ld de,(SITE_LOCAL_TEXT_PLACE)
        ld a,d
        cp 0xF0                                 ; not-address: the view's first byte, high half
        jr c,.out
        ld hl,(v_owed)
        add hl,-OWED_TEXT
        ld (v_owed),hl
        ld a,(v_n)
        ld (w_parts),a
        call xy_of_de
        ld (w_x),hl
        inc l
        ld a,h
        add a,16                                ; not-address: lines
        ld h,a
        ld (w_x1),hl
        ld hl,0xFFFF                            ; not-address: whole bytes
        ld (fill_h),hl
.neg_text: call fill_all
.out:   ld hl,(SITE_LOCAL_TEXT_PLACE)
        ld (S_HL),hl
        jp hk_exit

; ---- beams and bridges: DE the first byte, B lines, H and L the end bytes' masks (a clear bit is written), the length in the code ----
h_beam: ld a,(v_n)
        ld d,a
        ld a,(v_beamp)
        ld e,a
        mul d,e
        ld hl,(v_beam)
        and a
        sbc hl,de
        ld de,(v_owed)
        add hl,de
        ld (v_owed),hl
        ld a,(v_n)
        or a
        jr z,.out
        ld (w_parts),a
        ld de,(S_DE)
        call xy_of_de
        ld (w_x),hl
        ld a,(SITE_LOCAL_BEAM_JUMP)
        neg
        add a,62                                ; not-address: its longest jump
        srl a
        inc a
        add a,l
        cp XB + 33
        jr c,.c
        ld a,XB + 32
.c:     ld (w_x1),a
        ld a,(S_B)
        add a,h
        jr nc,.d
        ld a,255
.d:     ld (w_y1),a
        ld a,(S_H)
        cpl
        ld (fill_h),a
        ld a,(S_L)
        cpl
        ld (fill_l),a
.neg_beam: call fill_all
.out:   pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld a,(de)                               ; the site's own
        xor c
        and h
        ld sp,(gsp)
        jp s_out

; the rectangle w_* against every picture: its end columns by fill_h and fill_l, all between whole
fill_all: ld iy,parts
.part:  call crosses
        jr nc,.no
        call clock_on
        call need_mask
        jr c,.full
        call overlap
        ld hl,(o_dst)
        ld a,(o_rows)
        ld b,a
.row:   push hl
        ld a,(o_x)
        ld c,a
        ld a,(o_n)
        ld e,a
.col:   ld d,255
        ld a,(w_x)
        cp c
        jr nz,.nf
        ld a,(fill_h)
        ld d,a
.nf:    ld a,(w_x1)
        dec a
        cp c
        jr nz,.nl
        ld a,(fill_l)
        and d
        ld d,a
.nl:    ld a,d
        or (hl)
        ld (hl),a
        inc hl
        inc c
        dec e
        jr nz,.col
        pop hl
        ld a,16
        add hl,a
        djnz .row
.full:  call clock_off
.no:    ld de,PSZ
        add iy,de
        ld hl,w_parts
        dec (hl)
        jr nz,.part
        ret

; ---- the copy of the view: the list that was made ready is armed; a copy with nothing drawn since keeps the sprites ----
h_copy: ld hl,0x4811                            ; not-address: the site's own
        ld (S_HL),hl
        ld a,(v_drawn)
        or a
        jp z,hk_exit
        ld a,(v_ready)
        or a
        jr nz,.arm
        call prepare                            ; a stage's first view: no pass has ended, none is held for it
        ld hl,0
        ld (v_owed),hl
        xor a
        ld (v_roads),a
        ld (v_roadsn),a
        ld (v_lines),hl
.arm:   nextreg 0x62,0x40                       ; not-address: the list once, from its start
        xor a
        ld (v_drawn),a
        ld (v_ready),a
        jp hk_exit

; ---- the view is drawn and the game's own rules follow: the pass is given the time that is left of the original's drawing, so that they
; begin when they do in the original. Their code lies where the ULA makes the CPU wait, so how long they take depends on when they run.
; The sprites are made ready first. While a text stands in the view its letters are drawn after the rules and still go over the vehicles:
; then that is left to the end of the pass, and what it cost in the last pass is kept back ----
h_logic: ld a,(SITE_LOCAL_LOGIC_FLAG)
        ld (S_A),a
        ld hl,0
        ld (v_turns),hl
        ld a,(SITE_LOCAL_TEXT_PLACES)
        ld hl,SITE_LOCAL_TEXT_TIME
        or (hl)
        jr nz,.late
        call ready
        call left
        jr .hold
.late:  call left
        ld de,(v_prep)
        and a
        sbc hl,de
.hold:  bit 7,h
        jp nz,hk_exit
        ld (v_turns),hl
        ex de,hl
        ld hl,(v_owed)
        and a
        sbc hl,de
        ld (v_owed),hl
        ex de,hl
.neg_logic: call burn
        jp hk_exit

; ---- the end of a pass: the sprites are made ready, then the pass is given the rest of the original's time ----
h_end:  ld a,(SITE_LOCAL_PASS_FLAG)
        ld (S_A),a
        call ready
        call left
        bit 7,h
        jr nz,.done
        ld de,(v_turns)
        ex de,hl
        add hl,de
        ld (v_turns),hl
        ex de,hl
.neg_rest: call burn
.done:  ld hl,0
        ld (v_owed),hl
        ld (v_lines),hl
        xor a
        ld (v_roads),a
        ld (v_roadsn),a
        jp hk_exit

; the sprites, unless they are ready or nothing was drawn; the time is counted and kept for the next pass
ready:  ld a,(v_drawn)
        or a
        ret z
        ld a,(v_ready)
        or a
        ret nz
        ld a,(v_lines)
        ld (v_was_l),a
        call clock_on
        call prepare
        call clock_off
        ld a,(v_lines)
        ld hl,v_was_l
        sub (hl)
        add a,PREP_MORE
        ld d,a
        ld e,OWED_LINE
        mul d,e
        ld (v_prep),de
        ret

; -> HL = turns that are left of the original's time, negative: the hooks took longer
left:   ld a,(v_lines)
        ld d,a
        ld e,OWED_LINE
        mul d,e
        ld hl,(v_owed)
        and a
        sbc hl,de
        ld a,(v_roads)
        ld d,a
        ld a,(v_road)
        ld e,a
        mul d,e
        and a
        sbc hl,de
        ld a,(v_roadsn)
        ld d,a
        ld e,ROAD_MORE
        mul d,e
        and a
        sbc hl,de
        ld de,(v_pass)
        add hl,de
        ret

; HL turns of 26 clocks at 28 MHz; where memory waits a turn takes 31 and there are fewer
burn:   ld a,(v_turn)
        or a
        jr z,.turn
        ld e,a
        ld d,l
        mul d,e
        ld c,d
        ld e,a
        ld d,h
        mul d,e
        ld b,0
        ex de,hl
        add hl,bc
.turn:  ld a,h
        or l
        ret z
.burn:  dec hl
        ld a,h
        or l
        jr nz,.burn
        ret

; ---- the race is over, or the menu begins: no sprite stays ----
h_over: ld de,SITE_LOCAL_RACE_SOUND
        jr off
h_menu: ld de,SITE_LOCAL_MENU_SOUND
off:    nextreg 0x62,0                          ; the Copper stops
.neg_off: ld b,128                               ; not-address: sprites
        xor a
.one:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .one
        xor a
        ld (v_last),a
        ld (v_drawn),a
        ld (v_ready),a
        ld (v_roads),a
        ld (v_roadsn),a
        ld h,a
        ld l,a
        ld (v_owed),hl
        ld (v_lines),hl
        call empty
        jp redirect

empty:  xor a
        ld (v_n),a
        ld (s_text+1),a
        ld (v_ymax),a
        dec a
        ld (v_ymin),a
        ld hl,MASKS
        ld (v_free),hl
        ret

; ---- the noted pictures become patterns and a Copper list ----
prepare: ld a,(v_ready)
        or a
        ret nz
        inc a
        ld (v_ready),a
        nextreg 0x62,0                          ; the last list has long run: its line was in the frame of the last copy
        nextreg 0x61,0
        nextreg 0x63,0x80                       ; WAIT
        nextreg 0x63,SHOWLINE
        xor a
        ld (v_slot),a
        ld (v_cuts),a
        ld a,(v_cutb)
        xor D_CUT ^ (D_CUT + MAXCUT)
        ld (v_cutb),a
        ld a,(v_me)                             ; another driver: a race begins
        ld hl,v_was
        cp (hl)
        call nz,residents
        ld a,(v_n)
        or a
        jr z,.hide
        ld (w_parts),a
        ld iy,parts
.part:  call emit
        call clock_off                          ; a stretch of more than 55 lines could not be told from a shorter one
        call clock_on
        ld de,PSZ
        add iy,de
        ld hl,w_parts
        dec (hl)
        jr nz,.part
.hide:  ld a,(v_slot)
        ld b,a
        ld a,(v_last)
        sub b
        jr c,.done
        jr z,.done
        ld c,a
        ld a,b
.neg_hide:
.h:     nextreg 0x63,0x34                       ; not-address: NextReg: which sprite
        nextreg 0x63,a
        nextreg 0x63,0x38                       ; not-address: NextReg: off
        nextreg 0x63,0
        inc a
        dec c
        jr nz,.h
.done:  ld a,(v_slot)
        ld (v_last),a
        nextreg 0x63,0xFF                       ; not-address: the end
        nextreg 0x63,0xFF                       ; not-address: the end
        nextreg 0x52,GAME_P2
        jp empty

; rivals, smoke and the driver's head into the sprites' memory
residents: ld (hl),a
        call clock_off                          ; the timed loop is counted on its own: together too long for one reading
        call waits
        call clock_on
        nextreg 0x52,PG_RES
        xor a
        ld hl,STORE
        ld bc,N_RES * 128
        call upload
        ld a,(v_me)
        call head_store
        ld a,D_HEAD
        ld bc,N_HEAD * 128
        jp upload

; ---- does this machine wait on a read at 28 MHz? A loop of the wait at the end of a pass is timed; the time is in the pass's own count ----
waits:  call video
        ld e,a
        ld hl,CAL_TURNS
.turn:  dec hl
        ld a,h
        or l
        jr nz,.turn
        call video
        sub e
        cp 201                                  ; not-address: as in clock_off
        jr c,.a
        sub 201                                 ; not-address: as above
.a:     ld hl,(v_lines)
        add hl,a
        ld (v_lines),hl
.neg_wait: cp CAL_LINES
        ld hl,costs
        jr c,.set
        ld hl,costs_wait
.set:   ld de,v_pass
        ld bc,costs_wait - costs
        ldir
        ret

; A = colours of a driver (16 times his number) -> HL = his heads, their page in slot 2
head_store: swapnib
        and 15
        ld h,PG_HEAD
        cp 6
        jr c,.p
        sub 6
        inc h
.p:     ld l,a
        ld a,h
        nextreg 0x52,a
        ld d,l
        ld e,N_HEAD
        mul d,e
        ld d,e
        ld e,128
        mul d,e
        ld hl,STORE
        add hl,de
        ret

; BC bytes from HL to pattern place A
upload: srl a
        jr nc,.even
        or 128                                  ; not-address: the second half
.even:  ld (dma_src),hl
        ld (dma_len),bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,dma_pat
        ld bc,(dma_patl << 8) | 0x6B            ; not-address: length, the DMA's port
        otir
        ret

; ---- picture IY: its sprites into the list ----
emit:   ld a,(iy+P_KIND)
        ld h,D_HEAD
        cp npart_head
        jr z,.head
        ld hl,0
        cp npart_own
        jr nz,.res
        ; the player's vehicle: another picture than last time goes into the set that is not on show
        ld a,(v_own)
        add a,(iy+P_FIRST)
        ld hl,v_pose
        cp (hl)
        jr z,.same
        ld (hl),a
        ld a,(v_ownb)
        xor D_OWN ^ (D_OWN + 10)
        ld (v_ownb),a
        call own_page
        ld d,(iy+P_COLS)
        ld e,(iy+P_ROWS)
        mul d,e
        ld d,e
        ld e,128
        mul d,e
        ld b,d
        ld c,e
        ld d,(iy+P_FIRST)
        ld e,128
        mul d,e
        ld hl,STORE
        add hl,de
        ld a,(v_ownb)
.neg_pose: call upload
.same:  ld a,(v_ownb)
        jr .base
.head:  ld a,h
        jr .add
.res:   ld a,h
.add:   add a,(iy+P_FIRST)
.base:  ld (e_pat),a
        ld a,(iy+P_FIRST)
        ld (e_src),a
        ; x = (column - XB) * 8 + 32, y = line + 64 + 32
        ld d,(iy+P_X0)
        ld e,8
        mul d,e
        add de,32 - 8 * XB
        ld a,(iy+P_ATTR)
        and 8
        jr z,.x
        ld a,(iy+P_W)                           ; turned: its first sprite is the right one
        add a,a
        add a,a
        add a,a
        sub 16
        add de,a
.x:     ld (e_x0),de
        ld a,(iy+P_Y0)
        add a,96                                ; not-address: lines above the view
        ld (e_y),a
        ld (iy+PSZ-1),0                         ; the row
.ry:    ld hl,(e_x0)
        ld (e_x),hl
        ld (iy+PSZ-2),0                         ; the column
.rx:    ld a,(e_pat)
        ld (e_n),a
        ld a,(iy+P_MASK+1)
        or a
.neg_cut: call nz,cut_cell
        ld a,(v_slot)
        cp MAXS
        ret nc
        nextreg 0x63,0x34                       ; not-address: NextReg: which sprite
        nextreg 0x63,a
        inc a
        ld (v_slot),a
        ld hl,(e_x)
        nextreg 0x63,0x35                       ; not-address: NextReg: x
        ld a,l
        nextreg 0x63,a
        nextreg 0x63,0x36                       ; not-address: NextReg: y
        ld a,(e_y)
        nextreg 0x63,a
        nextreg 0x63,0x37                       ; not-address: NextReg: colours, turned, x's ninth bit
        ld a,h
        and 1
        or (iy+P_ATTR)
        nextreg 0x63,a
        ld a,(e_n)
        ld e,a
        srl a
        or 0xC0                                 ; not-address: on, five bytes
        nextreg 0x63,0x38                       ; not-address: NextReg: pattern
        nextreg 0x63,a
        ld a,e
        rrca
        rrca
        and 0x40                                ; not-address: the pattern's half
        or 0x80                                 ; not-address: sixteen colours
        nextreg 0x63,0x39                       ; not-address: NextReg
        nextreg 0x63,a
        ld hl,(e_x)
        ld a,(iy+P_ATTR)
        and 8
        ld de,16
        jr z,.right
        ld de,-16
.right: add hl,de
        ld (e_x),hl
        ld hl,e_pat
        inc (hl)
        ld hl,e_src
        inc (hl)
        inc (iy+PSZ-2)
        ld a,(iy+PSZ-2)
        cp (iy+P_COLS)
        jp nz,.rx
        ld a,(e_y)
        add a,16
        ret c                                   ; below the view
        ld (e_y),a
        inc (iy+PSZ-1)
        ld a,(iy+PSZ-1)
        cp (iy+P_ROWS)
        jp nz,.ry
        ret

own_page: ld a,(v_own)
        cp cartab & 255
        ld a,PG_CAR
        jr z,.p
        ld a,PG_BIKE
.p:     nextreg 0x52,a
        ret

; this sprite of picture IY: does the mask touch it? Then a copy with those dots cleared, e_n = its place
cut_cell: ld a,(iy+P_Y1)
        sub (iy+P_Y0)
        ld b,a
        ld a,(iy+PSZ-1)
        swapnib
        ld c,a
        ld a,b
        sub c
        ret c
        ret z
        cp 17
        jr c,.few
        ld a,16
.few:   ld (c_rows),a
        ld b,a
        ld a,(iy+PSZ-2)
        add a,a
        ld c,a
        ld a,(iy+P_ATTR)
        and 8
        jr z,.plain
        ld a,(iy+P_W)
        sub c
        dec a
        jr .at
.plain: ld a,c
        inc a
.at:    ld hl,(iy+P_MASK)
        add hl,a
        ld a,h
        add a,(iy+PSZ-1)                        ; 16 lines of 16 bytes a row
        ld h,a
        push hl
        ld de,15
        xor a
.any:   or (hl)
        inc hl
        or (hl)
        add hl,de
        djnz .any
        pop hl
        or a
        ret z
        ld a,(v_cuts)
        cp MAXCUT
        ret nc
        push hl
        ; the picture's own pattern
        ld a,(iy+P_KIND)
        cp npart_own
        jr z,.own
        cp npart_head
        jr z,.head
        nextreg 0x52,PG_RES
        ld hl,STORE
        jr .src
.own:   call own_page
        ld hl,STORE
        jr .src
.head:  ld a,(iy+P_ATTR)
        and 0xF0                                ; not-address: mask
        call head_store
.src:   ld a,(e_src)
        ld d,a
        ld e,128
        mul d,e
        add hl,de
        ld de,cutbuf
        pop ix                                  ; the mask
        ld a,(iy+P_ATTR)
        and 8
        ld (c_mir),a
        ld b,16
.row:   ld a,(c_rows)
        or a
        jr z,.whole
        dec a
        ld (c_rows),a
        ld c,(ix+0)
        ld a,(ix+1)
        push af
        or c
        jr z,.empty
        pop af
        push bc
        ld b,a                                  ; C left, B right
        ld a,(c_mir)
        or a
        jr z,.nm
        ld a,c
        mirror a
        ld c,a
        ld a,b
        mirror a
        ld b,c
        ld c,a
.nm:    ld a,b
        ld (c_right),a
        ld b,8
.p:     ld a,b
        cp 4
        jr nz,.p1
        ld a,(c_right)
        ld c,a
.p1:    ld a,(hl)
        sla c
        jr nc,.p2
        and 0x0F                                ; not-address: mask
.p2:    sla c
        jr nc,.p3
        and 0xF0                                ; not-address: mask
.p3:    ld (de),a
        inc hl
        inc de
        djnz .p
        pop bc
        jr .next
.empty: pop af
.whole: push bc
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        pop bc
.next:  ld a,ixl
        add a,16
        ld ixl,a
        jr nc,.nc
        inc ixh
.nc:    djnz .row
        ld a,(v_cutb)
        ld hl,v_cuts
        add a,(hl)
        inc (hl)
        ld (e_n),a
        ld hl,cutbuf
        ld bc,128
        jp upload

; ---- the DMA's programs ----
dma_zero: db 0x83,0xC3,0x7D
        dw zero
dma_zlen: dw 0
        db 0x24,0x10,0xAD                       ; one byte, over and over -> memory upwards
dma_dst: dw 0
        db 0x82,0xCF,0x87
dma_zerol EQU $ - dma_zero
dma_pat: db 0x83,0xC3,0x7D
dma_src: dw 0
dma_len: dw 0
        db 0x14,0x28,0xAD                       ; memory upwards -> one port
        dw 0x005B
        db 0x82,0xCF,0x87
dma_patl EQU $ - dma_pat

; ---- times in turns of the loop `burn`: 26 clocks of 28 MHz, 3.25 T of 3.5 MHz. What the hooks cost depends on the machine: core 3.02 and
; JNext wait on every read at 28 MHz, core 3.03 does not; `waits` tells them apart by a timed loop. Measured by the check's own machine ----
ROAD_MORE EQU 4                                 ; not-address: turns: a line of the road with vehicles to hold it against
OWED_TEXT EQU 115                               ; not-address: turns: a letter
OWED_LINE EQU 70                                ; not-address: turns: a video line
PREP_MORE EQU 2                                 ; lines kept back beyond what the last pass needed
CAL_TURNS EQU 2000                              ; not-address: turns timed to tell the two apart
CAL_LINES EQU 31                                ; not-address: video lines they take: 28 without the wait, 34 with it
costs:
        dw 6395                                   ; not-address: turns: the faster clear of the view, less what every pass's hooks cost
        dw -197                                   ; not-address: turns: a drawer's call that is left out: the hook, less the drawer's own frame
        dw -39                                    ; not-address: turns: a line of a beam,
        db 9                                      ; not-address: turns: and for each vehicle it is held against
        dw -61                                    ; not-address: turns: anything else drawn after a vehicle
        dw -36                                    ; not-address: turns: and before the first
        db 31                                     ; not-address: turns: a line of the road
        db 0                                  ; not-address: a turn takes 26 clocks
costs_wait:
        dw 6280                                   ; not-address: turns: the faster clear of the view, less what every pass's hooks cost
        dw -217                                   ; not-address: turns: a drawer's call that is left out: the hook, less the drawer's own frame
        dw -43                                    ; not-address: turns: a line of a beam,
        db 12                                     ; not-address: turns: and for each vehicle it is held against
        dw -72                                    ; not-address: turns: anything else drawn after a vehicle
        dw -42                                    ; not-address: turns: and before the first
        db 36                                     ; not-address: turns: a line of the road
        db 215                                  ; not-address: 26 / 31 of 256: a turn takes 31 clocks

npart_rival EQU 0
npart_own EQU 1
npart_head EQU 2
npart_smoke EQU 3

zero:   db 0
v_speed: db 0
gsp:    dw 0
v_n:    db 0                                    ; pictures noted
v_who:  db 0                                    ; whose they are: 16 times the driver
v_me:   db 0                                    ; the player's driver
v_was:  db 0xFF                                 ; not-address: whose head is in the sprites' memory
v_own:  dw notab                                ; the pictures of the vehicle that is loaded
v_pose: db 0xFF                                 ; not-address: its picture in the sprites' memory
v_ownb: db D_OWN
v_cutb: db D_CUT
v_cuts: db 0
v_drawn: db 0
v_ready: db 0
v_slot: db 0
v_last: db 0
v_owed: dw 0
v_lines: dw 0                                   ; video lines the cuts and the sprites took
v_from: db 0
v_turns: dw 0                                   ; how long the last pass was held
v_prep: dw 1500                                 ; not-address: turns kept back for making the sprites ready
v_was_l: db 0
v_roads: db 0                                   ; lines of the road in this pass
v_roadsn: db 0
        ASSERT v_roads >> 8 == v_roadsn >> 8
v_pass: dw 6395                                 ; not-address: turns: `costs` or `costs_wait`, chosen when a race begins
v_call: dw -197                                 ; not-address: turns
v_beam: dw -39                                  ; not-address: turns
v_beamp: db 9                                  ; not-address: turns
v_scen: dw -61                                  ; not-address: turns
v_miss: dw -36                                  ; not-address: turns
v_road: db 31                                   ; not-address: turns
v_turn: db 0
v_free: dw MASKS
v_ymin: db 0xFF                                 ; not-address: lines the noted pictures lie between
v_ymax: db 0
n_kind: db 0
w_parts: db 0
w_src:  dw 0
w_x:    dw 0
w_x1:   db 0
w_y1:   db 0
w_w:    db 0
w_stride: db 0
w_mir:  db 0
o_x:    db 0
o_n:    db 0
o_y:    db 0
o_rows: db 0
o_dst:  dw 0
fill_h: db 0
fill_l: db 0
r_col:  db 0
l_col:  db 0
e_pat:  db 0
e_src:  db 0
e_n:    db 0
e_x0:   dw 0
e_x:    dw 0
e_y:    db 0
c_rows: db 0
c_mir:  db 0
c_right: db 0
cutbuf: ds 128
parts:  ds MAXP * PSZ
        ds 64
hstack:

; ---- the places ----
        ALIGN 8
sites:                                          ; where the drawer keeps SP (stored by the build), bytes wide, turned, turns a line
        db 0,0,1,0,19,0,0,0
        db 0,0,2,0,31,0,0,0
        db 0,0,3,0,43,0,0,0
        db 0,0,4,0,56,0,0,0
        db 0,0,5,0,68,0,0,0
        db 0,0,6,0,79,0,0,0
        db 0,0,7,0,90,0,0,0
        db 0,0,9,0,150,0,0,0
        db 0,0,8,0,135,0,0,0
        db 0,0,7,8,121,0,0,0
        db 0,0,9,8,154,0,0,0
        db 0,0,8,8,137,0,0,0
        db 0,0,6,8,106,0,0,0
        db 0,0,4,8,75,0,0,0
        db 0,0,0,0,0,0,0,0
N_SITES EQU ($ - sites) / 8
thunks:
.n = 0
        DUP N_SITES
        ld ix,sites + .n * 8
        jp h_draw
.n = .n + 1
        EDUP
; the pictures, stored by the build: base, bytes a line, sprites across, down, first pattern, bytes wide, 0; a base of 0 ends a list
rivtab: ds 8 * 10
cartab: ds 8 * 9
biketab: ds 8 * 4
headtab: ds 8 * 6
smoketab: ds 8 * 7
notab:  dw 0
        ALIGN 256
vec:    ds 512                                  ; by the low byte of the return address: the hook (stored by the build)
code_end:
        ASSERT code_end <= MASKS

; =============================== set-up, run by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,entries
        ld b,0                                  ; all 256, nine bits each
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,8                          ; the view: its first and last column are dark in the original
        nextreg 0x19,247
        nextreg 0x19,64
        nextreg 0x19,191
        nextreg 0x62,0                          ; the Copper waits for the first pass
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
setup_end:
entries EQU setup_end                           ; 512 bytes behind the code: stored by the build

        SAVEBIN "pdri_stub.bin",STUB_ORG,stub_end-STUB_ORG
        SAVEBIN "pdri_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "pdri_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

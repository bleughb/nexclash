; Enduro Racer, "Enhanced movement": the pictures in between and the game's own (page 21 at slot 7, INCLUDEd by enduro_racer_moved.asm).
;
; The step is worked out ahead (enduro_racer_ahead.asm), so where everything is and where it will be are both known. A picture in between has the road's
; edges, its bands, the sky's turn and every thing that is in both on their way from the one to the other: a thing by its feet, its lower edge and the
; middle of its picture; its picture is the nearer one's. What is only in the old one stays, what is new comes with the game's picture.
; The ground is drawn in one go, 80 rows of up to five fills each, by the DMA; the things and what they covered of the sky by its second dimension, from
; memory's real addresses. The sky lies in the picture unturned: rows 0 to 111 are turned by the Copper as they are shown, so only what was in front
; of it has to be put back.
;
; mv_road    the road of this update (h_road)
; mv_prep    the step's plots looked up and paired with those of the last picture
; mv_mid     a picture in between, FRAC_ / 256 of the way; mv_last the game's own
; mv_flat    the picture on show with its sky turned in memory
; mv_sites   the game's sites and the Copper; mv_tables what the pack's tables have to have besides
; Two generations of everything: V_GEN is the new one's.
        MMU 7,PG_MOVE
        ORG 0xE000                              ; not-address: the page in slot 7
WORK    EQU 0xC000                              ; not-address: PG_WORK at slot 6
W_RES   EQU WORK + 0x200                        ; RES bytes a plot, twice MAXNOTE
W_ID    EQU WORK + 0x700                        ; who it is (2), its distance, 0
W_TEXT  EQU WORK + 0x840                        ; the letters over the view
W_ACT   EQU WORK + 0x960                        ; by the old one's number: where the new one is, 0 nowhere
W_CLEAN EQU WORK + 0xB00                        ; what covers the sky in each of the two pictures: x, row, dots, rows
MAXCL   EQU 160
; a plot looked up: +0 page, +1 its place there (2), +3 dots a row (2), +5 rows left in that page, +6 rows a page, +7 turned round, +8 key,
; +9 twice its middle (2), +11 the row under its feet (2), +13 rows to draw, +14 rows it has, +15 its series of sizes, 0 none (a Next with 2 MB); in +7 the
; set of colours besides
RES     EQU 16
DMAP    EQU 0x6B                                ; the DMA's port

; ---- once an update
mv_prep: call hlib_pace_tick
        nextreg 0x56,PG_WORK
        nextreg 0x54,PG_TAB
        ld a,(v_gen)
        ld de,W_RES
        ld bc,W_ID
        ld hl,W_TEXT
        or a
        jr z,.g
        ld de,W_RES + MAXNOTE * RES
        ld bc,W_ID + MAXNOTE * 4
        ld hl,W_TEXT + MAXTEXT * 3
.g:     ld (p_rn),de
        ld (p_in),bc
        push hl
        ld hl,(W_RES * 2 + MAXNOTE * RES) & 0xFFFF
        or a
        sbc hl,de
        ld (p_ro),hl
        ld hl,(W_ID * 2 + MAXNOTE * 4) & 0xFFFF
        or a
        sbc hl,bc
        ld (p_io),hl
        ; the numbers there is one of
        call newrec
        ld a,(n_note)
        ld (ix+R_N),a
        ld a,(n_text)
        ld (ix+R_T),a
        ld a,(SITE_LOCAL_VAR_COUNTDOWN)
        ld (ix+R_C),a
        ld a,(v_turn)
        ld (ix+R_TURN),a
        ld a,(STAGE)
        cp SKIES
        jr c,.s
        ld a,SKIES - 1
.s:     ld (ix+R_ST),a
        ld (v_stage),a
        ld a,(SITE_LOCAL_ROAD_SCROLL)
        ld (ix+R_WAY),a
        pop de
        ld hl,textlist
        ld bc,MAXTEXT * 3
        ldir
        ld a,(n_note)
        or a
        jr z,.done
        ld b,a
        ld ix,notes
        ld iy,(p_rn)
        ld hl,(p_in)
.n:     push bc
        ld a,(ix+9)                             ; who
        ld (hl),a
        inc hl
        ld a,(ix+10)
        ld (hl),a
        inc hl
        ld a,(ix+8)
        ld (hl),a
        inc hl
        ld (hl),0
        inc hl
        push hl
        call lookup
        pop hl
        ld de,NOTE
        add ix,de
        ld de,RES
        add iy,de
        pop bc
        djnz .n
        call whose
.done:  ; does it go on from the last picture?
        call newrec
        push ix
        pop iy
        call oldrec
        ld a,(iy+R_ST)
        cp (ix+R_ST)
        jr nz,.jump
        ld a,(iy+R_TURN)                        ; the turn's way, in dots of 256
        sub (ix+R_TURN)
        ld (g_dturn),a
        add a,32
        cp 65
        jr nc,.jump
        ld a,(iy+R_CREST)                       ; no road at all
        cp 80
        jr z,.jump
        ld a,(ix+R_CREST)
        cp 80
        jr z,.jump
        call sided
        jp matches
.jump:  ld a,1
        ld (v_jump),a
        ret
; newrec, oldrec: IX = the numbers of this generation, of the other one. AF, DE lost
newrec: ld a,(v_gen)
        jr oldrec.r
oldrec: ld a,(v_gen)
        xor 1
.r:     ld ix,recs
        or a
        ret z
        ld de,R_LEN
        add ix,de
        ret
R_N     EQU 0                                   ; plots
R_T     EQU 1                                   ; letters
R_C     EQU 2                                   ; the count to the start
R_TURN  EQU 3
R_ST    EQU 4                                   ; the stage
R_WAY   EQU 5                                   ; how far the player has come
R_CREST EQU 6                                   ; rows without a road at the top
R_MID   EQU 7                                   ; where their left ground ends: 0 to 256
R_LEN   EQU 9

; lookup: the plot at IX -> its record at IY. AF, BC, DE, HL lost
lookup: ld (iy+13),0                            ; nothing to draw
        ld a,(ix+0)
        ld (iy+8),a
        ld e,(ix+2)
        ld d,(ix+3)
        ld h,high T_IDX
        ld l,d
        ld a,(hl)
        cp 0xFF
        ret z
        ld l,a                                  ; the last picture that begins in this page of memory or before
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_PIC
.seek:  ld c,(hl)
        inc l
        ld b,(hl)
        ld a,b
        or c
        ret z                                   ; before the first
        ex de,hl
        or a
        sbc hl,bc
        jr nc,.in
        add hl,bc
        ex de,hl
        add hl,-9
        jr .seek
.in:    ex de,hl                                ; HL its record + 1, DE how far into it
        ld a,l                                  ; which it is, from 1 on
        and 0xF8
        ld b,a
        ld a,h
        sub high T_PIC
        or b
        rrca
        rrca
        rrca
        ld (iy+15),a
        inc l
        ld c,(hl)                               ; bytes a row
        inc l
        ld a,d
        or e
        jr z,.whole                             ; nothing left out at the top
        ex de,hl
        push de
        ld d,c                                  ; HL / C: 127 rows at most
        ld e,64
        mul d,e
        xor a
        ld b,7
.dv:    sbc hl,de
        jr nc,.d1
        add hl,de
.d1:    ccf
        rla
        srl d
        rr e
        djnz .dv
        ld b,a
        ld a,h
        or l
        ld a,b
        pop hl
        ret nz                                  ; not at a row's start
.whole: ld b,a                                  ; rows left out
        ld a,(hl)
        cp b
        ret z
        ret c                                   ; behind it
        ld (iy+14),a
        ld d,c
        ld e,8
        mul d,e
        ld (iy+3),e
        ld (iy+4),d
        push de
        ; the set: the player 0, the others by their place in the game's list
        ld a,(ix+1)
        ld c,a
        and 0x0F
        jr z,.set0
        cp 3
        jr nc,.set0
        ld e,a
        ld a,c
        swapnib
        and 7                                   ; 0 to 5
        ld d,a
        inc l
        ld a,(hl)
        dec l
        dec e
        jr nz,.veh
        cp 5
        jr nz,.set0
        ld a,d                                  ; a rider: 1 to 4
        and 3
        inc a
        jr .set
.veh:   cp 3
        jr nz,.set0
        ld a,d                                  ; a vehicle: 0 to 2
.v3:    sub 3
        jr nc,.v3
        add a,3
        jr .set
.set0:  xor a
.set:   ld (iy+7),a
        inc l
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld c,(hl)                               ; rows a page
        ld (iy+6),c
        add a,a
        add a,a
        ex de,hl
        add hl,a
        ld a,(hl)
        ld (iy+0),a
        inc hl
        ld a,(hl)
        ld (iy+1),a
        inc hl
        ld a,(hl)
        and 0x1F
        ld (iy+2),a
        inc hl
        ld a,(hl)
        ld (iy+5),a
        ld a,(ix+1)
        and 0x80
        or (iy+7)
        ld (iy+7),a
        pop de
        ld l,(ix+4)
        ld h,(ix+5)
        add hl,hl
        add hl,de
        ld (iy+9),l
        ld (iy+10),h
        ; its rows: from its real top to where the game's ends, all of it where that is the screen's end
        ld c,(ix+6)
        ld a,(ix+7)
        add a,c
        jr c,.all
        cp 192
        ld a,(iy+14)
        jr nc,.rows
        ld a,(ix+7)
        add a,b
        jr .rows
.all:   ld a,(iy+14)
.rows:  ld (iy+13),a
        ld a,(iy+14)                            ; the row under its feet: the game's first, less those left out, and all
        sub b
        ld l,a
        ld h,0
        ld a,c
        add hl,a
        ld (iy+11),l
        ld (iy+12),h
        ret

; whose: on a Next with 2 MB, for each plot looked up: its series of sizes (nexclash/enduro_racer_sizes.py), its middle where the game has the thing's own
whose:  ld a,(v_big)
        or a
        ret z
        nextreg 0x54,PG_SIZES
        ld a,(n_note)
        ld b,a
        ld ix,notes
        ld iy,(p_rn)
.l:     ld a,(ix+1)
        and 0x0F
        jr z,.none                              ; the player is always the largest
        ld a,(iy+13)
        or a
        jr z,.none
        ld l,(iy+15)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,T_WHO - 4
        ld a,(hl)
        or a
        jr z,.none
        ld c,a
        inc l
        ld e,(hl)
        inc l
        ld a,(iy+8)
        cp (hl)
        jr c,.s
        inc l
        ld a,(hl)                               ; larger than its distance has it: a rider who jumps
        or a
        jr z,.s
        ld c,a
.s:     ld (iy+15),c
        ld a,e
        bit 7,(iy+7)
        jr z,.r
        neg
.r:     ld e,a
        rla
        sbc a,a
        ld d,a
        ld l,(iy+9)
        ld h,(iy+10)
        add hl,de
        ld (iy+9),l
        ld (iy+10),h
        jr .n
.none:  ld (iy+15),0
.n:     ld de,NOTE
        add ix,de
        ld de,RES
        add iy,de
        djnz .l
        nextreg 0x54,PG_TAB
        ret
PG_SIZES EQU 96                                 ; not-address: the first page only a Next with 2 MB has; at slot 4:
T_SIZE   EQU 0x8E00                             ; not-address: behind the curves, 256 bytes a series
T_SERIES EQU 0x9800                             ; not-address: a table in the page at slot 4
T_WHO    EQU 0x9840                             ; not-address: a table in the page at slot 4
SIZED    EQU 0x9B00                             ; not-address: the records of the picture being made, 16 bytes each

; sided: the rows only one of the two has a road in: as the other one's, moved by what they are apart in the first row both have. IX the old one's
; numbers, IY the new one's
sided:  ld a,(ix+R_CREST)
        ld c,(iy+R_CREST)
        cp c
        ret z
        ld hl,(r_base)                          ; the new one's
        ld a,(v_gen)
        ld de,-2
        or a
        jr nz,.o
        ld de,2
.o:     push hl
        add hl,de
        ex de,hl
        pop hl                                  ; HL the new one's, DE the old one's
        ld a,(ix+R_CREST)
        ld b,a
        cp c                                    ; from the one with a road (HL) to the one without (DE)
        jr nc,.w
        ex de,hl
        ld a,c
        ld c,b
        ld b,a
.w:     ; rows C to B - 1; B is in both
        push de
        push hl
        ld a,b
        sub c
        ld (sd_n),a
        ld d,b
        ld e,ROAD
        mul d,e
        pop hl
        add hl,de
        push hl
        pop ix                                  ; IX with, IY without, both at row B
        pop hl
        add hl,de
        push hl
        pop iy
        ld a,(iy+0)
        sub (ix+0)
        ld (sd_q),a
        ld l,(iy+4)
        ld h,(iy+5)
        ld e,(ix+4)
        ld d,(ix+5)
        or a
        sbc hl,de
        ld (sd_l),hl
        ld l,(iy+8)
        ld h,(iy+9)
        ld e,(ix+8)
        ld d,(ix+9)
        or a
        sbc hl,de
        ld (sd_r),hl
        ld a,(sd_n)
        ld b,a
.r:     ld de,-ROAD
        add ix,de
        add iy,de
        ld a,(sd_q)
        add a,(ix+0)
        ld (iy+0),a
        ld a,(ix+1)
        ld (iy+1),a
        ld l,(ix+4)
        ld h,(ix+5)
        ld de,(sd_l)
        add hl,de
        ld (iy+4),l
        ld (iy+5),h
        ld l,(ix+8)
        ld h,(ix+9)
        ld de,(sd_r)
        add hl,de
        ld (iy+8),l
        ld (iy+9),h
        djnz .r
        ret

; matches: for every new one the old one that it was. The same rider while the distance goes on (a record that jumps has got another rider), the same
; thing by the way while it has come nearer by as much as the player has gone
matches: call newrec
        ld b,(ix+R_N)
        ld c,(ix+R_WAY)
        call oldrec
        ld a,(ix+R_WAY)
        sub c
        and 0x7F
        ld (pr_way),a
        ld a,(ix+R_N)
        ld (pr_n),a
        or a
        ret z
        ld hl,W_ACT
.z:     ld (hl),0
        inc l
        ld (hl),0
        inc l
        dec a
        jr nz,.z
        ld a,b
        or a
        ret z
        ld iy,(p_in)
        ld hl,(p_rn)
        ld (pr_new),hl
        xor a
        ld (pr_j),a
.new:   push bc
        ld a,(pr_n)
        ld b,a                                  ; from behind the last one found, once round: they come in the same order
        ld a,(pr_j)
        ld c,a
.old:   ld a,c
        ld hl,pr_n
        cp (hl)
        jr c,.k
        ld c,0
.k:     ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        ld de,(p_io)
        add hl,de
        ld a,(hl)
        cp (iy+0)
        jr nz,.next
        inc hl
        ld a,(hl)
        cp (iy+1)
        jr nz,.next
        inc hl
        ld e,a                                  ; 0 the player and the riders, 1 the dust
        ld a,(hl)
        sub (iy+2)                              ; so much nearer
        ld d,a
        ld a,e
        cp 1
        jr z,.yes
        jr c,.rider
        ld a,(pr_way)
        sub d
        inc a
        cp 3
        jr nc,.next
        jr .yes
.rider: ld a,d                                  ; the same one, up to 16 nearer (at full speed it is 10) or 8 farther; else the record's next owner
        add a,8
        cp 25
        jr nc,.next
.yes:   ld a,c
        add a,a
        ld hl,W_ACT + 1
        add hl,a
        ld a,(hl)
        or a
        jr nz,.next                             ; it is another one's
        ld de,(pr_new)
        ld (hl),d
        dec hl
        ld (hl),e
        inc c
        ld a,c
        ld (pr_j),a
        jr .found
.next:  inc c
        djnz .old
.found: ld hl,(pr_new)
        add hl,RES
        ld (pr_new),hl
        ld de,4
        add iy,de
        pop bc
        djnz .new
        ret

; ---- a picture
; between: BC the old number, HL the new one -> HL = the old one + (new - old) * (FRAC + 1) / 256, to the old one's side. AF, DE lost
between: or a
        sbc hl,bc
        jp m,.neg
        call .mul
        add hl,bc
        ret
.neg:   xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        call .mul
        ld a,c
        sub l
        ld l,a
        ld a,b
        sbc a,h
        ld h,a
        ret
.mul:   ld a,(frac)
        ld e,a
        ld a,l
        ld d,a
        push de
        mul d,e
        add de,a
        ld l,d
        pop de
        ld a,h
        ld d,a
        mul d,e
        add de,a
        ld h,0
        add hl,de
        ret

mv_mid: ld a,(frac_)
        ld (frac),a
        call newrec
        push ix
        pop iy
        call oldrec
        ld a,(g_dturn)                          ; the sky's turn
        ld l,a
        rla
        sbc a,a
        ld h,a
        ld bc,0
        push ix
        call between
        pop ix
        ld a,l
        add a,(ix+R_TURN)
        call target
        ld b,0                                  ; the crest and what is behind it
        ld c,(ix+R_CREST)
        ld l,(iy+R_CREST)
        ld h,b
        ld a,c
        or a
        jr nz,.c1
        or l
        jr z,.nc
        ld a,(iy+R_MID)                         ; only one has one
        ld (ix+R_MID),a
        ld a,(iy+R_MID + 1)
        ld (ix+R_MID + 1),a
        jr .c2
.c1:    ld a,l
        or a
        jr nz,.c2
        ld a,(ix+R_MID)
        ld (iy+R_MID),a
        ld a,(ix+R_MID + 1)
        ld (iy+R_MID + 1),a
.c2:    call between
        ld a,l
.nc:    ld (g_crest),a
        ld c,(ix+R_MID)
        ld b,(ix+R_MID + 1)
        ld l,(iy+R_MID)
        ld h,(iy+R_MID + 1)
        call between
        ld (g_mid),hl
        push ix
        call ground
        call between_parts
        ld a,(frac)                             ; the marks of the nearer one, moved with the road
        add a,a
        jr c,.mn
        ld a,(v_gen)
        xor 1
        jr .m
.mn:    ld a,(v_gen)
.m:     call marks_
        call between_parts                      ; (marks, a whole new sky and a long interrupt are more than a frame)
        nextreg 0x56,PG_WORK
        call clean
        call between_parts
        pop ix
        ld a,(ix+R_N)
        ld (r_cnt),a
        push ix
        call way
        call things
        call between_parts
        pop ix
        call digits_
        ld hl,W_TEXT
        ld a,(v_gen)
        or a
        jr nz,.t
        ld hl,W_TEXT + MAXTEXT * 3
.t:     jp texts_

mv_last: ld a,255
        ld (frac),a
        call newrec
        ld a,(ix+R_ST)
        ld hl,v_palof
        cp (hl)
        jr z,.p
        ld (hl),a
        push ix
        call palette
        pop ix
.p:     ld a,(ix+R_TURN)
        call target
        ld a,(ix+R_CREST)
        ld (g_crest),a
        ld l,(ix+R_MID)
        ld h,(ix+R_MID + 1)
        ld (g_mid),hl
        push ix
        call between_parts                      ; (a new stage's colours before it)
        call ground
        call between_parts
        ld a,(v_gen)
        call marks_
        call between_parts                      ; (marks, a whole new sky and a long interrupt are more than a frame)
        nextreg 0x56,PG_WORK
        call clean
        call between_parts
        pop ix
        ld a,(ix+R_N)
        ld (r_cnt),a
        push ix
        call there
        call things
        call between_parts
        pop ix
        call digits_
        ld hl,W_TEXT
        ld a,(v_gen)
        or a
        jr z,.t
        ld hl,W_TEXT + MAXTEXT * 3
.t:     call texts_
        jp hlib_pace_tick                       ; (the copy comes next: the two together are more than a frame)

; target: the picture that is not on show is the one to make, its sky turned by A
target: ld (g_turn),a
        neg
        ld (v_tdst),a
        ld a,1
        ld (v_raw),a
        ld a,(v_show)
        xor PG_L2A ^ PG_L2B
        ld (v_dst),a
        ret
; between_parts: the clock and the keys are looked at while a picture is made: at least once a frame, or the clock loses one
between_parts:
        push ix
        push iy
        call hlib_pace_tick
        call poll
        pop iy
        pop ix
        ret

; way: where the things of a picture in between are, each at W_PL by the old one's number: which picture (2), x (2), y (2), key. Then their order
way:    ld a,(r_cnt)
        or a
        ret z
        ld b,a
        ld hl,SIZED
        ld (sz_at),hl
        ld iy,places
        ld ix,(p_ro)
        ld hl,W_ACT
.l:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld a,d
        or a
        jr nz,.both
        call stays
        jr .next
.both:  push ix
        push de
        ld c,(ix+9)                             ; twice the middle
        ld b,(ix+10)
        ld hl,9
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push de
        call between
        pop de
        ld (pl_x),hl
        ld c,(ix+11)                            ; the feet
        ld b,(ix+12)
        ld hl,11
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push de
        call between
        pop de
        ld (pl_y),hl
        ld c,(ix+8)
        ld b,0
        ld hl,8
        add hl,de
        ld l,(hl)
        ld h,b
        call between
        ld (iy+6),l
        pop de
        ld a,(frac)
        add a,a
        jr nc,.old
        push de                                 ; the nearer one's picture
        pop ix
.old:   call placed
        pop ix
.next:  ld de,PLACE
        add iy,de
        ld de,RES
        add ix,de
        pop hl
        pop bc
        djnz .l
        jr sort
; there: the same for the game's own picture; the order starts from the game's
there:  ld a,(r_cnt)
        or a
        ret z
        ld b,a
        ld hl,SIZED
        ld (sz_at),hl
        ld c,0
        ld iy,places
        ld ix,(p_rn)
        ld hl,order
.l:     ld (hl),c
        inc hl
        inc c
        push bc
        push hl
        call stays
        ld de,PLACE
        add iy,de
        ld de,RES
        add ix,de
        pop hl
        pop bc
        djnz .l
; sort: ORDER, numbers of PLACES, the largest key first; those with the same key stay as they were
sort:   ld a,(r_cnt)
        dec a
        ret z
        ld b,a
        ld hl,order + 1
.l:     push bc
        push hl
        ld a,(hl)                               ; this one goes in front of all with a smaller key
        ld c,a
        call .key
        ld b,a
.b:     dec hl
        ld a,l
        cp low order - 1
        jr z,.in
        ld a,(hl)
        push hl
        call .key
        pop hl
        cp b
        jr nc,.in
        ld a,(hl)
        inc hl
        ld (hl),a
        dec hl
        jr .b
.in:    inc hl
        ld (hl),c
        pop hl
        inc hl
        pop bc
        djnz .l
        ret
.key:   push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,places + 6
        ld a,(hl)
        pop hl
        ret
; stays: the thing at IX where it is
stays:  ld l,(ix+9)
        ld h,(ix+10)
        ld (pl_x),hl
        ld l,(ix+11)
        ld h,(ix+12)
        ld (pl_y),hl
        ld a,(ix+8)
        ld (iy+6),a
; placed: the picture at IX with its middle and its feet at PL_X, PL_Y -> the place at IY
placed: ld a,(v_big)
        or a
        jr z,.own
        ld a,(ix+15)
        or a
        jr nz,sized
.own:   push ix
        pop hl
        ld (iy+0),l
        ld (iy+1),h
        ld hl,(pl_x)
        ld e,(ix+3)
        ld d,(ix+4)
        or a
        sbc hl,de
        sra h
        rr l
        ld (iy+2),l
        ld (iy+3),h
        ld hl,(pl_y)
        ld e,(ix+14)
        ld d,0
        or a
        sbc hl,de
        ld (iy+4),l
        ld (iy+5),h
        ret
PLACE   EQU 8
; sized: the same for a thing with series A: of the size its key has. A record of its own for THING. AF, BC, DE, HL lost
sized:  nextreg 0x54,PG_SIZES
        dec a
        ld l,a
        or 0x80                                 ; the series' curve
        ld d,a
        ld e,(iy+6)
        ld a,(de)
        ld c,a
        ld a,l
        add a,a
        add a,a
        ld l,a
        ld h,high T_SERIES
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld b,(hl)                               ; pages a set of colours
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld a,(ix+7)
        and 7
        ld d,a
        ld e,b
        mul d,e
        ld a,(hl)
        add a,e
        inc hl
        ld de,(sz_at)
        ld (iy+0),e
        ld (iy+1),d
        ld (de),a
        inc e
        ldi
        ldi
        ld a,(hl)                               ; dots a row
        ld (de),a
        ld c,a
        inc e
        xor a
        ld (de),a
        inc e
        dec a                                   ; whole in its page
        ld (de),a
        inc e
        inc e
        ld a,(ix+7)
        ld (de),a
        ld a,e
        add a,6
        ld e,a
        inc hl
        ; rows: those the hill hides stay as many
        ld a,(ix+14)
        sub (ix+13)
        ld b,a
        ld a,(hl)
        sub b
        jr nc,.r
        xor a
.r:     ld (de),a
        ld a,e
        add a,3
        ld e,a
        jr nz,.p
        inc d
.p:     ld (sz_at),de
        ld e,(hl)
        inc hl
        ld a,(hl)                               ; twice its middle from the picture's
        bit 7,(ix+7)
        jr nz,.t
        neg
.t:     ld l,a
        rla
        sbc a,a
        ld h,a
        ld b,0
        or a
        sbc hl,bc                               ; less its dots a row
        ld bc,(pl_x)
        add hl,bc
        sra h
        rr l
        ld (iy+2),l
        ld (iy+3),h
        ld hl,(pl_y)
        ld d,0
        or a
        sbc hl,de
        ld (iy+4),l
        ld (iy+5),h
        ret

things: ld a,(r_cnt)
        or a
        ret z
        ld b,a
        ld hl,order
.l:     push bc
        ld a,(hl)
        inc hl
        push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,places
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        pop ix
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (o_x_),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (o_y_),de
        ld a,(ix+13)
        or a
        call nz,thing
        ld a,(v_ev)                             ; the keys
        or a
        call nz,poll
        pop hl
        pop bc
        ld a,b                                  ; the clock, at every fourth: all of them and an interrupt can be more than a frame
        and 3
        call z,.look
        djnz .l
        ret
.look:  push hl
        push bc
        call hlib_pace_tick
        pop bc
        pop hl
        ret

; the start: 3, 2, 1, GO by what is left of the game's count. IX the numbers
digits_: ld a,(ix+R_C)
        or a
        ret z
        cp 16
        ret nc
        cpl
        and 0x0C                                ; 15 to 12: 0, then 4, 8, and GO 12
        add a,a
        push ix
        nextreg 0x54,PG_TAB
        ld hl,T_CNT                             ; page, address, bytes a row, rows, x, y
        add hl,a
        ld ix,o_rec
        ld a,(hl)
        ld (ix+0),a
        inc hl
        ld a,(hl)
        ld (ix+1),a
        ld e,a
        inc hl
        ld a,(hl)
        and 0x1F
        ld (ix+2),a
        ld d,a
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld (ix+13),a
        inc hl
        ld a,(hl)
        ld (o_x_),a
        inc hl
        ld a,(hl)
        ld (o_x_ + 1),a
        inc hl
        ld a,(hl)
        ld (o_y_),a
        push de
        ld d,b
        ld e,8
        mul d,e
        ld (ix+3),e
        ld (ix+4),d
        pop hl
        call rowsof
        ld (ix+5),a
        ld hl,0
        call rowsof
        ld (ix+6),a
        xor a
        ld (o_y_ + 1),a
        ld (ix+7),a
        call thing
        pop ix
        ret
; rowsof: how many rows of DE dots lie behind place HL of a page -> A, 255 at most. HL lost
rowsof: push bc
        ld b,h
        ld c,l
        ld hl,0x2000
        or a
        sbc hl,bc
        xor a
.l:     sbc hl,de
        jr c,.x
        inc a
        jr nz,.l
        dec a
.x:     pop bc
        ret

; the letters over the view, R_T of them at HL. IX the numbers
texts_: ld a,(ix+R_T)
        or a
        ret z
        ld b,a
        ld ix,t_rec
.t:     push bc
        ld a,(hl)                               ; column
        inc hl
        add a,a
        add a,a
        add a,a
        ld (o_x_),a
        ld a,(hl)                               ; row
        inc hl
        ld (o_y_),a
        ld a,(hl)
        inc hl
        push hl
        inc a
        jr z,.no                                ; a blank
        dec a
        ld d,a
        ld e,64
        mul d,e
        ld hl,VIEWGLY & 0x1FFF
        add hl,de
        ld (t_rec + 1),hl
        xor a
        ld (o_x_ + 1),a
        ld (o_y_ + 1),a
        call thing
.no:    pop hl
        pop bc
        djnz .t
        ret
t_rec:  db PG_HUD + 1,0,0,8,0,255,255,0,0,0,0,0,0,8,8,0

; ---- the road and the ground in one go: 80 rows out of ROADS, 12 bytes each, six words in pairs, the old one and the new one or the other way round.
; A row with all it has takes less than two lines, and none begins in the lines before the frame's interrupt: so the stack pointer can read the table
        MACRO GSEG col                          ; A dots, not 0: the DMA goes on where it was
        exx
        out (c),d
        out (DMAP),a
        out (c),e
        ld a,ixh
        add a,col
        out (DMAP),a
        out (c),h
        out (c),l
        exx
        ENDM
        MACRO GREST col                         ; from where it is to the edge: all 256 if it is at 0
        xor a
        sub iyl
        jr nz,.one
        ld a,128
        GSEG col
        ld a,128
.one:   GSEG col
        ENDM
        MACRO FARMUL                            ; HL * (IXL + 1) / 256 -> HL
        ld a,l
        ld d,a
        ld e,ixl
        mul d,e
        add de,a
        ld l,d
        ld a,h
        ld d,a
        ld e,ixl
        mul d,e
        add de,a
        ld h,0
        add hl,de
        ENDM
        MACRO BETWEEN                           ; as the routine, with FRAC in IXL
        or a
        sbc hl,bc
        jp m,.neg                               ; (places are in +-4,000: no overflow)
        ld a,h
        or a
        jr nz,.far
        ld a,l
        ld d,a
        ld e,ixl
        mul d,e
        add de,a
        ld l,d
        add hl,bc
        jr .got
.neg:   ld a,h
        inc a
        jr nz,.nfar
        sub l
        jr z,.nfar
        ld d,a
        ld e,ixl
        mul d,e
        add de,a
        ld h,b
        ld a,c
        sub d
        ld l,a
        jr nc,.got
        dec h
        jr .got
.nfar:  xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        FARMUL
        ld a,c
        sub l
        ld l,a
        ld a,b
        sbc a,h
        ld h,a
        jr .got
.far:   FARMUL
        add hl,bc
.got:
        ENDM
        MACRO SHADEDOT                          ; at E in this row, where the kerbs are more than a line
        exx
        ld a,b
        exx
        ld d,a
        ld a,C_KERB + 2
        ld (de),a
        ENDM
        MACRO ROWWAIT                           ; not in the lines before the interrupt
.w:     ld a,0x25
        in a,(0x3B)
.g:     add a,11
        cp 5
        jr c,.w
        ENDM
ground: ld a,(v_gen)                            ; the new one's words are the second ones, or the first
        or a
        ld hl,0xE1C1                            ; POP BC, POP HL  ; not-address: two instructions to be written
        jr nz,.o
        ld hl,0xC1E1                            ; not-address: two instructions to be written
.o:     ld (g_p1),hl
        ld (g_p2),hl
        ld (g_p3),hl
        ld (g_sp),sp
        ld a,(frac)
        ld ixl,a
        add a,a
        ld a,0x78                               ; LD A,B: the old width
        jr nc,.ow
        ld a,0x7C                               ; LD A,H
.ow:    ld (g_wide),a
        ld a,(v_stage)
        cp SKIES - 1
        ld hl,g_k5
        jr nz,.nb
        ld hl,g_e                               ; the beach has no kerb on the right
.nb:    ld (g_k4 + 1),hl
        ld a,(v_dst)
        ld hl,HORIZON * 256
        call phys
        ld (gr_ext),a
        ld (gr_at),hl
        ld a,(v_dst)
        add a,3
        ld (g_page),a
        nextreg 0x56,a
        add a,3
        ld (g_last + 1),a
        ld hl,gr_init
        ld bc,GR_N * 256 + DMAP
        otir
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1F
        out (c),a
        ld bc,0xD000 + DMAP                     ; not-address: row 112 at slot 6, the port
        ld de,0x25F7
        ld hl,0xD387                            ; not-address: an instruction to be written
        exx
        ld a,(g_crest)                          ; a hill's top: only ground above it
        ld b,a
        ld c,1
        or a
        jp z,g_tab
g_hill: ROWWAIT
        ld a,c
        inc c
        rrca
        rrca
g_hb:   and 1
        ld ixh,a
        ld hl,(g_mid)
        ld a,l
        ld iyl,a
        or a
        jr z,.h0
        GSEG C_LEFT
        jr .h1
.h0:    ld a,h
        or a
        jr z,.h1
        GREST C_LEFT
        jr .h2
.h1:    GREST C_RIGHT
.h2:    exx
        inc b
        ld a,b
        exx
        cp 0xE0                                 ; not-address: slot 6's end
        jr nz,.h3
        ld a,(g_page)
        inc a
        ld (g_page),a
        nextreg 0x56,a
        exx
        ld b,0xC0                               ; not-address: slot 6
        exx
.h3:    dec b
        jp nz,g_hill
g_tab:  ld a,(g_crest)
        cp 80
        ret z
        ld d,a
        ld e,ROAD
        mul d,e
        ld hl,roads
        add hl,de
        ld sp,hl
g_row:  ld a,0x25                               ; not in the lines before the interrupt, and with the stack out of the table then: it is wanted again
        in a,(0x3B)
        add a,11
        cp 5
        jp c,g_hold
g_p1:   pop bc
        pop hl
g_wide: ld a,b
        ld iyh,a
        ld iyl,0
        ld e,ixl
        ld a,l
        sub c
        jp m,.qn
        ld d,a
        mul d,e
        add de,a
        ld a,d
        add a,c
        jr .q
.qn:    neg
        ld d,a
        mul d,e
        add de,a
        ld a,c
        sub d
.q:     rrca
        rrca
        rrca
        and 1
        ld ixh,a
g_p2:   pop bc
        pop hl
        BETWEEN
        ld a,h
        or a
        jr nz,.c1
        ld a,l
        or a
        jr z,.k1
        ld iyl,a
        GSEG C_LEFT
.k1:    ld a,iyh
        add hl,a
        ld a,h
        or a
        jr nz,.c2
        ld a,l
        sub iyl
        GSEG C_KERB
        ld a,iyh
        cp 4
        jr c,.d1
        ld e,iyl
        SHADEDOT
.d1:    ld a,l
        ld iyl,a
        jp g_p3
.c2:    xor a
        sub iyl
        GSEG C_KERB
        ld a,iyh
        cp 4
        jr c,.d2
        ld e,iyl
        SHADEDOT
.d2:    pop de
        pop de
        jp g_next
.c1:    jp p,.all
        ld a,iyh                                ; it begins outside
        add hl,a
        ld a,h
        or a
        jp nz,g_p3
        ld a,l
        or a
        jr z,g_p3
        ld iyl,a
        GSEG C_KERB
        jr g_p3
.all:   GREST C_LEFT
        pop de
        pop de
        jp g_next
g_p3:   pop bc
        pop hl
        BETWEEN
        ld a,h
        or a
        jr nz,.c3
        ld a,l
        sub iyl
        jr c,g_k4
        jr z,g_k4
        GSEG C_ROAD
        ld a,l
        ld iyl,a
g_k4:   jp g_k5
g_p3.c3: jp m,g_k4
        GREST C_ROAD
        jr g_next
g_k5:   ld a,iyh
        add hl,a
        ld a,h
        or a
        jr nz,.c4
        ld a,l
        sub iyl
        jr c,g_e
        jr z,g_e
        GSEG C_KERB
        ld a,l
        ld iyl,a
        ld a,iyh
        cp 4
        jr c,g_e
        ld e,l
        dec e
        SHADEDOT
        jr g_e
.c4:    jp m,g_e
        xor a
        sub iyl
        GSEG C_KERB
        jr g_next
g_e:    GREST C_RIGHT
g_next: exx
        inc b
        ld a,b
        exx
        cp 0xE0                                 ; not-address: slot 6's end
        jp nz,g_row
        ld a,(g_page)
        inc a
g_last: cp 0
        jr z,.done
        ld (g_page),a
        nextreg 0x56,a
        exx
        ld b,0xC0                               ; not-address: slot 6
        exx
        jp g_row
.done:  ld sp,(g_sp)
        ret
g_hold: ld hl,0
        add hl,sp
        ld sp,(g_sp)
g_held: ROWWAIT
        ld sp,hl
        jp g_p1
; phys: the picture whose first page is A, HL row and x -> A, HL the real address
phys:   cp PG_L2A
        ld a,(PG_L2A + 32) / 8
        ret z
        ld a,h
        add a,((PG_L2B + 32) & 7) * 32
        ld h,a
        ld a,(PG_L2B + 32) / 8
        adc a,0
        ret
; a fill at real addresses, port B going on; the block: length, colour, load, go
gr_init: db 0xC3,0x64,0x02,0x50,0x02,0x82,0xDF,0x09,0x7D
        dw 0,0
        db 0xAD
gr_at:  dw 0
        db 0xDB
gr_ext: db 0
        db 0xCF
GR_N    EQU $ - gr_init

; ---- the marks on the ground: list A's, each moved as the road is there from where its own picture has it
marks_: ld (mk_gen),a
        call m_list
        ld (mk_pg + 3),a
        ld a,(v_stage)
        cp 2                                    ; stages 3 and 5
        jr z,.go
        cp 4
        ret nz
.go:
mk_pg:  nextreg 0x54,0
        ld a,(v_dst)
        add a,3
        ld (mk_dst + 1),a
        ld a,0xFF
        ld (mk_cur + 1),a
        ld (mk_row),a
        ld b,h
        ld c,l
mk_m:   ld a,(bc)                               ; bit 7 a dash; the row from 112
        cp 0xFF
        jr nz,.on
        nextreg 0x54,PG_TAB
        ret
.on:
        ld l,a
        inc c                                   ; (two bytes a mark, from an even address)
        and 0x7F
        ld e,a
        ld a,(mk_row)
        cp e
        call nz,mk_shift
        ld a,(bc)
        inc bc
        ld de,(mk_by)
        add a,e
        ld e,a                                  ; x
        ld a,d
        adc a,0
        jr nz,mk_m                              ; outside by now
        ld a,l
        and 0x7F
        add a,HORIZON - 96
        ld h,a
        and 0x1F
        or 0xC0                                 ; not-address: slot 6
        ld d,a
        ld a,h
        swapnib
        rrca
        and 7
mk_dst: add a,0
mk_cur: cp 0
        jr z,.same
        ld (mk_cur + 1),a
        nextreg 0x56,a
.same:  bit 7,l
        jr nz,.dash
        ld h,1
        call .dots
        jr mk_m
.dash:  ld a,e
        cp 249
        jr nc,.edge
        add a,7                                 ; all of it on the left ground when its last dot is
        ld l,a
        ld h,d
        ld a,(hl)
        sub C_LEFT
        cp 2
        jr nc,.by
        ld l,e
        ld a,C_MARK + 1
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        jp mk_m
.edge:  ld a,e
        neg                                     ; what is left of the row
        ld h,a
        jr .each
.by:    ld h,8
.each:  call .dots
        jp mk_m
; .dots: H of them from DE. AF, HL, E lost
.dots:  ld a,(de)
        cp C_MARK                               ; marked already
        jr nc,.no
        sub C_KERB
        cp 3
        jr c,.no
        sub C_LEFT - C_KERB
        cp 2                                    ; carry: on the left ground
        ld a,C_MARK
        adc a,0
        ld (de),a
.no:    inc e
        dec h
        jr nz,.dots
        ret
; mk_shift: row E's: how far the road's left edge is from where the list's own picture has it. AF, DE lost
mk_shift: ld a,e
        ld (mk_row),a
        push bc
        push hl
        ld hl,g_crest                           ; above a hill's top there is no road: they go with the middle of the ground behind it
        cp (hl)
        jr c,.hill
        ld d,a
        ld e,ROAD
        mul d,e
        ld hl,roads + R_L
        add hl,de
        ld c,(hl)
        inc hl
        ld b,(hl)                               ; the first one's
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld h,b
        ld l,c                                  ; HL the first, DE the second
        ld a,(v_gen)
        or a
        jr z,.f
        ex de,hl
.f:     ld b,d                                  ; HL the new one, BC the old one
        ld c,e
        push hl
        push bc
        call between
        pop bc
        pop de
        ld a,(mk_gen)
        push hl
        ld hl,v_gen
        cp (hl)
        pop hl
        jr z,.n
        ld d,b
        ld e,c
.n:     or a
        sbc hl,de
.by:    ld (mk_by),hl
        pop hl
        pop bc
        ret
.hill:  call newrec
        ld a,(mk_gen)
        ld hl,v_gen
        cp (hl)
        call nz,oldrec
        ld hl,(g_mid)
        ld e,(ix+R_MID)
        ld d,(ix+R_MID + 1)
        or a
        sbc hl,de
        jr .by

; ---- what the things covered of the sky in this picture is put back, or all of it is new
clean:  ld a,(v_dst)
        cp PG_L2A
        ld hl,cl_a
        ld de,W_CLEAN
        jr z,.a
        ld hl,cl_b
        ld de,W_CLEAN + MAXCL * 4
.a:     ld (cn_rec),hl
        ld (cn_at),de
        ld ix,cl_init                           ; both rows 256 long
        call dma_
        ld a,(v_stage)
        ld hl,(cn_rec)
        cp (hl)
        jr z,.list
        ld (hl),a
        inc hl
        ld (hl),0
        xor a                                   ; all 112 rows, the upper half and the lower: with a wait for the interrupt and that one's own time
        call .half                              ; the whole of it is more than a frame
        ld a,HORIZON / 2
.half:  ld l,0
        call .sky
        ld hl,256
        ld a,HORIZON / 2
        call .job
        jp hlib_pace_tick
.list:  inc hl
        ld b,(hl)
        ld (hl),0
        ld a,b
        or a
        ret z
        ld iy,(cn_at)
.l:     push bc
        ld l,(iy+0)                             ; x, row, dots, rows
        ld a,(iy+1)
        call .sky
        ld a,(iy+2)
        ld l,a
        sub 1
        sbc a,a
        and 1
        ld h,a                                  ; 0 is 256
        ld a,(iy+3)
        call .job
        ld de,4
        add iy,de
        pop bc
        djnz .l
        ret
.job:   ld (jb_w),hl
        ld (jb_r),a
        jp bjob
; .sky: x L, row A of this stage's sky, and of the picture
.sky:   push af
        push hl
        call dest
        pop hl
        ld a,(v_stage)
        add a,a
        add a,a
        add a,PG_SKY + 32
        ld d,a
        and 7
        swapnib
        add a,a
        ld e,a
        pop af
        add a,e
        ld h,a
        ld (jb_s),hl
        ld a,0
        adc a,0
        ld e,a
        ld a,d
        srl a
        srl a
        srl a
        add a,e
        ld (jb_se),a
        ret
cl_init: db CL_N,0xC3,0x54,0x02,0x50,0x02,0x82,0xDF,0x03,0xEB,0,1,0xEF,0,1
CL_N    EQU $ - cl_init - 1
; dma_: the program at IX: its length, its bytes. AF, BC, HL lost
dma_:   push ix
        pop hl
        ld b,(hl)
        inc hl
        ld c,DMAP
        otir
        ret
; dest: L x, A row -> the place in the picture being made. AF, HL lost
dest:   ld h,a
        ld a,(v_dst)
        call phys
        ld (jb_d),hl
        ld (jb_de),a
        ret
; job: JB_* to the DMA, not over the frame's interrupt: about a line for each 256 dots, and two. AF, BC, DE, HL lost
bjob:   ld a,(jb_w)
        ld d,a
        ld a,(jb_r)
        ld e,a
        mul d,e
        ld a,(jb_w + 1)
        or a
        jr z,.n
        ld a,(jb_r)
        add a,d
        ld d,a
.n:     inc d
        inc d
        ld e,d
        inc e
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1F
        out (c),a
        inc b
.w:     in a,(c)
.g:     add a,8                                 ; 256 less the interrupt's line
        add a,d
        cp e
        jr c,.w
        ld hl,jb
        ld bc,JB_N * 256 + DMAP
        otir
        ret
jb:     db 0x1D
jb_s:   dw 0
        db 0xD7
jb_se:  db 0
        db 0xAD
jb_d:   dw 0
        db 0xDB
jb_de:  db 0
        db 0xE3
jb_w:   dw 0
        db 0xE7
jb_r:   dw 0
        db 0xCF,0x87
JB_N    EQU $ - jb

; ---- a thing: IX its record, O_X_, O_Y_ its left top. AF, BC, DE, HL lost
thing:  ld l,(ix+3)
        ld h,(ix+4)
        ld (o_rb),hl
        ; left and right -> O_C0 dots left out, O_W_ shown, O_DX
        ld de,(o_x_)
        bit 7,d
        jr nz,.left
        ld a,d
        or a
        ret nz
        ld a,e
        ld (o_dx),a
        ld bc,0
        ld (o_c0),bc
        ex de,hl                                ; HL x, DE dots
        add hl,de
        ld a,h
        or a
        jr z,.all
        ld hl,256
        ld a,(o_dx)
        ld c,a
        or a
        sbc hl,bc
        jr .w
.all:   ex de,hl
.w:     ld (o_w_),hl
        jr .rows
.left:  add hl,de                               ; what is left of it
        ret nc
        ld a,h
        or l
        ret z
        ld (o_w_),hl
        ld hl,0
        or a
        sbc hl,de
        ld (o_c0),hl
        xor a
        ld (o_dx),a
.rows:  ld hl,(o_y_)                            ; anything between the edges?
        bit 7,h
        jr nz,.y
        ld a,h
        or a
        ret nz
        ld a,l
        cp 192
        ret nc
.y:     ; where its first dot shown is in a row
        bit 7,(ix+7)
        ld hl,(o_c0)
        jr z,.fw
        ex de,hl
        ld hl,(o_rb)
        dec hl
        or a
        sbc hl,de
        bit 7,(ix+7)
.fw:    ld (o_c0),hl
        ld de,(o_rb)
        ld (th_st),de
        ld a,0x54
        jr z,.d
        ld a,0x44                               ; port A counts down
.d:     ld (th_dir),a
        ld hl,th_init
        ld bc,TH_N * 256 + DMAP
        otir
        ld a,(ix+0)
        ld (o_pg),a
        ld l,(ix+1)
        ld h,(ix+2)
        ld (o_off),hl
        ld a,(ix+5)
        ld (o_in),a
        ld a,(ix+13)
        ld (o_left),a
        ld hl,(o_y_)
        bit 7,h
        jr z,.top
        ld a,l
        neg                                     ; rows above the picture
        ret z                                   ; (256)
        ld b,a
        inc h
        ret nz
        ld a,(o_left)
        sub b
        ret z
        ret c
        ld (o_left),a
.up:    ld a,(o_in)
        cp b
        jr z,.whole
        jr nc,.part
.whole: ld c,a
        ld a,b
        sub c
        ld b,a
        call nextpage
        jr z,.top0
        jr .up
.part:  sub b
        ld (o_in),a
        call .down
.top0:  ld l,0
.top:   ld a,l
        ld (o_dy),a
        ld b,a
        ld a,192
        sub b
        ld b,a
        ld a,(o_left)
        cp b
        jr c,.seg
        ld a,b
        ld (o_left),a
.seg:   ld a,(o_dy)                             ; rows to do at once: of the thing, of its page, down to the ground
        cp HORIZON
        ld a,(o_left)
        jr nc,.gnd
        ld b,a
        ld a,(o_dy)
        ld c,a
        ld a,HORIZON
        sub c
        cp b
        jr c,.gnd
        ld a,b
.gnd:   ld b,a
        ld a,(o_in)
        cp b
        jr c,.pg
        ld a,b
.pg:    ld (jb_r),a
        ; the source
        ld a,(o_pg)
        add a,32
        ld b,a
        and 7
        swapnib
        add a,a
        ld c,a
        ld a,b
        srl a
        srl a
        srl a
        ld (jb_se),a
        ld hl,(o_off)
        ld a,h
        add a,c
        ld h,a
        ld de,(o_c0)
        add hl,de
        ld (jb_s),hl
        jr nc,.nc
        ld hl,jb_se
        inc (hl)
.nc:    ld a,(o_dy)
        cp HORIZON
        jr nc,.low
        ; over the sky: as far to the left as that is turned to the right, and round
        ld a,(g_turn)
        ld l,a
        ld a,(o_dx)
        sub l
        ld l,a
        ld a,(o_dy)
        push hl
        call dest
        pop hl
        ld de,(o_w_)
        ld h,0
        add hl,de
        ld a,h
        or a
        jr z,.one
        ld a,l
        or a
        jr z,.one
        ; two parts
        ld c,l                                  ; dots of the second one
        ld b,0
        ex de,hl
        or a
        sbc hl,bc
        ld (jb_w),hl
        push bc
        push hl
        call sjob
        pop de
        pop bc
        ld (jb_w),bc
        ld hl,(jb_s)
        bit 7,(ix+7)
        jr nz,.back
        add hl,de
        jr nc,.s2
        ld a,(jb_se)
        inc a
        ld (jb_se),a
        jr .s2
.back:  or a
        sbc hl,de
        jr nc,.s2
        ld a,(jb_se)
        dec a
        ld (jb_se),a
.s2:    ld (jb_s),hl
        ld l,0
        ld a,(o_dy)
        call dest
        call sjob
        jr .done
.one:   ld (jb_w),de
        call sjob
        jr .done
.low:   ld a,(o_dx)
        ld l,a
        ld a,(o_dy)
        call dest
        ld hl,(o_w_)
        ld (jb_w),hl
        call bjob
.done:  ld a,(jb_r)
        ld b,a
        ld hl,o_dy
        add a,(hl)
        ld (hl),a
        ld a,(o_left)
        sub b
        ret z
        ld (o_left),a
        ld a,(o_in)
        sub b
        jr z,.np
        ld (o_in),a
        call .down
        jp .seg
.np:    call nextpage
        jp .seg
; .down: B rows on in the page
.down:  ld a,(o_rb)
        ld d,a
        ld e,b
        mul d,e
        ld hl,(o_off)
        add hl,de
        ld a,(o_rb + 1)                         ; (256 dots a row and more)
        or a
        jr z,.dn
        ld a,h
        add a,b
        ld h,a
.dn:    ld (o_off),hl
        ret
nextpage: ld hl,o_pg
        inc (hl)
        ld hl,0
        ld (o_off),hl
        ld a,(ix+6)
        ld (o_in),a
        ld a,b
        or a
        ret
; sjob: a job over the sky, noted for the next time this picture is made
sjob:   ld hl,(cn_rec)
        inc hl
        ld a,(hl)
        cp MAXCL
        jr nc,.full
        inc (hl)
        ld hl,(cn_at)
        ld a,(jb_d)
        ld (hl),a
        inc hl
        ld a,(o_dy)
        ld (hl),a
        inc hl
        ld a,(jb_w)
        ld (hl),a
        inc hl
        ld a,(jb_r)
        ld (hl),a
        inc hl
        ld (cn_at),hl
        jp bjob
.full:  dec hl
        ld (hl),0xFF                            ; too many: all of the sky then
        jp bjob
th_init: db 0xC3
th_dir: db 0x54,0x02,0x50,0x02,0x82,0xDF,0x07,0xF3,0,0xEB
th_st:  dw 0
        db 0xEF,0,1
TH_N    EQU $ - th_init

; ---- the picture on show with the sky as it is seen, into the other one: that is on show next, and nothing of the Copper's from then on
mv_flat: ld ix,cl_init
        call dma_
        ld a,(v_show)
        ld (fl_s),a
        xor PG_L2A ^ PG_L2B
        ld (v_dst),a
        ld a,(v_tshow)                          ; row and place x of the screen show what is there at x + this
        ld c,a
        ld l,a
        ld e,0
        neg
        ld b,a                                  ; dots to the edge, 0 all
        sub 1
        sbc a,a
        and 1
        ld h,a
        push bc
        push hl
        ld a,b
        ld (jb_w),a
        ld a,h
        ld (jb_w + 1),a
        pop hl
        ld h,0
        ld a,HORIZON
        call .copy
        pop bc
        ld a,c
        or a
        jr z,.low
        ld (jb_w),a
        xor a
        ld (jb_w + 1),a
        ld l,a
        ld h,a
        ld e,b
        ld a,HORIZON
        call .copy
.low:   ld hl,256
        ld (jb_w),hl
        ld hl,HORIZON * 256
        ld e,l
        ld a,192 - HORIZON
        call .copy
        xor a
        ld (v_tdst),a
        ld (v_raw),a
        dec a
        ld (cl_a),a
        ld (cl_b),a
        ret
; .copy: A rows from row H, x L to the same row, x E
.copy:  ld (jb_r),a
        push de
        push hl
        ld a,(fl_s)
        call phys
        ld (jb_s),hl
        ld (jb_se),a
        pop hl
        pop de
        ld a,h
        ld l,e
        call dest
        jp bjob

; ---- a race begins: the place at once, empty: the sky and the left ground, no road yet
mv_empty: call newrec
        ld (ix+R_CREST),80
        ld (ix+R_MID),0
        ld (ix+R_MID + 1),1
        xor a
        ld (n_note),a
        ld (n_text),a
        ld (g_hb + 1),a                         ; no bands
        dec a
        ld (cl_a),a
        ld (cl_b),a
        call m_newlist
        nextreg 0x54,a
        ld (hl),0xFF
        nextreg 0x54,PG_TAB
        call mv_prep
        call newrec
        ld (ix+R_C),0                           ; and no count
        call mv_last
        ld a,1
        ld (g_hb + 1),a
        ret

; ---- the road of this update into this generation's words
mv_road: call roadlist                           ; the road and the marks together, with an interrupt, are more than a frame: a look at the clock between them
        jp hlib_pace_tick
mv_slowroad:                                    ; at the game's own speed its time is a debt
        call roadlist
        jp hlib_debt_tick
roadlist: ld hl,roads
        ld a,(v_gen)
        or a
        jr z,.g
        inc hl
        inc hl
.g:     ld (r_base),hl
        call road
        call newrec
        ld hl,(r_base)
        inc hl
        ld de,ROAD
        ld b,80
.c:     bit 7,(hl)
        jr z,.r
        add hl,de
        djnz .c
.r:     ld a,80
        sub b
        ld (ix+R_CREST),a
        ld hl,(r_base)
        ld de,R_L
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        bit 7,d                                 ; 0 to 256
        jr z,.p
        ld de,0
.p:     ld a,d
        or a
        jr z,.m
        ld de,256
.m:     ld (ix+R_MID),e
        ld (ix+R_MID + 1),d
        ret
ROAD    EQU 12
        INCLUDE "enduro_racer_road.asm"
; the panel's digits looked up, but what has changed is only noted, for the flip of its picture
mv_later: ld a,(v_pn)
        or a
        call nz,digits
        inc a
        ld (v_later),a
        call mv_refresh
        xor a
        ld (v_later),a
        ret
mv_refresh:
        INCLUDE "enduro_racer_refresh.asm"

; ---- at the start
; the pack's tables: rows a page behind each picture, rows left in its first page behind each place; and nothing from before
mv_tables: nextreg 0x54,PG_TAB
        ld ix,T_PIC + 8
.p:     ld a,(ix+0)
        or (ix+1)
        jr z,.done
        ld d,(ix+2)
        ld e,8
        mul d,e                                 ; dots a row
        ld hl,0
        call rowsof
        ld (ix+7),a
        ld b,(ix+4)
        ld l,(ix+5)
        ld h,(ix+6)
.s:     inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ld a,h
        and 0x1F
        ld h,a
        call rowsof
        pop hl
        inc hl
        ld (hl),a
        inc hl
        djnz .s
        ld de,8
        add ix,de
        jr .p
.done:  ld hl,roads
        ld de,roads + 1
        ld bc,80 * ROAD - 1
        ld (hl),b
        ldir
        ret

; the game's sites that are other ones than in the build without this, the interrupt's line, the Copper's list
mv_sites: ld hl,sites
        ld b,SITES_N
.l:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ldi
        inc bc
        ldi
        inc bc
        ldi
        inc bc
        djnz .l
        ld bc,HW_PORT_NEXT_REG_SELECT                            ; the interrupt's line: 248, at 60 Hz 224
        ld a,5
        out (c),a
        inc b
        in a,(c)
        and 4
        jr z,.hz
        ld a,256 - 224
        ld (bjob.g + 1),a
        add a,3
        ld (g_hill + 5),a
        ld (g_row + 5),a
        ld (g_held + 5),a
        ld a,224
        ld (v_irql),a
.hz:    nextreg 0x62,0
        nextreg 0x61,0
        ld hl,coplist
        ld b,COP_N
.c:     ld a,(hl)
        inc hl
        nextreg 0x60,a
        djnz .c
        ret
coplist: db 0x80 + 34 * 2,HORIZON - 1           ; behind the last row of the sky: from there on nothing is turned
        db 0x16,0
        db 0x80,200                             ; under the picture: the next one's sky
        db 0x16
        ASSERT $ - coplist == COP_TURN
        db 0
        db 0xFF,0xFF
COP_N   EQU $ - coplist
        MACRO SITE at, op, to
        dw at
        db op
        dw to
        ENDM
J_      EQU 0xC3
C_      EQU 0xCD
sites:  SITE SITE_LOCAL_RIDERS_BYTES,C_,h_r29
        SITE SITE_LOCAL_RIDERS_DOTS,C_,h_r53
        SITE SITE_LOCAL_PLAYER_BYTES,0xC2,h_p29
        SITE SITE_LOCAL_PLAYER_DOTS,J_,h_p53
        SITE SITE_LOCAL_EXTRAS_DOTS,J_,h_x53
        SITE SITE_LOCAL_SCENERY_CALL,C_,h_sdist
        SITE SITE_LOCAL_SCENERY_PLOT,J_,h_scn
        SITE SITE_LOCAL_COPY_CALL,C_,h_show
        SITE SITE_LOCAL_BACKDROP_CALL,C_,h_refill
        SITE SITE_LOCAL_STAGE_CALL,C_,h_stage
        SITE SITE_SCREEN_CLEAR,J_,h_clear
        SITE SITE_LOCAL_OVER_ENTRY,J_,h_over
        SITE SITE_LOCAL_IRQ_IN,J_,h_irq
        SITE SITE_LOCAL_IRQ_OUT,J_,h_isr_out
        SITE SITE_LOCAL_IRQ_WAY,0x3A,s_5cea
        SITE SITE_LOCAL_IRQ_SPEED_A,0x3A,s_7c34
        SITE SITE_LOCAL_IRQ_SPEED_B,0x3A,s_7c34
        SITE SITE_LOCAL_KEYS_MENU,C_,h_keys
        SITE SITE_LOCAL_KEYS_NAME_A,C_,h_keys
        SITE SITE_LOCAL_KEYS_NAME_B,C_,h_keys
        SITE SITE_LOCAL_KEYS_PLAY,C_,h_key1
        SITE SITE_LOCAL_KEYS_STEER,C_,h_key2
        SITE SITE_LOCAL_KEYS_WHEEL,C_,h_key3
        SITE SITE_LOCAL_PAUSE_CALL,C_,h_pause
        SITE SITE_LOCAL_STEER_CALL,C_,h_snap
        SITE SITE_LOCAL_ROADWAY_ENTRY,J_,h_roadway
        SITE SITE_LOCAL_MARKS_CALL,C_,h_road
        SITE SITE_LOCAL_TURN_A,C_,h_turn
        SITE SITE_LOCAL_TURN_B,0xCC,h_turn
        SITE SITE_LOCAL_BACKDROP_ENTRY,J_,h_backdrop
        SITE SITE_LOCAL_LEGS_ENTRY,J_,h_legs
        SITE SITE_LOCAL_SOUND_HIT,J_,h_hit
        SITE SITE_LOCAL_SOUND_FADING,J_,h_fade
        SITE SITE_LOCAL_NOISE_ENTRY,J_,h_noise
        SITE SITE_LOCAL_BEEP_A,C_,h_beep
        SITE SITE_LOCAL_BEEP_B,C_,h_beep
        SITE SITE_LOCAL_GLYPH_ENTRY,C_,h_glyph
        SITE SITE_LOCAL_BIG_ENTRY,C_,h_big
        SITE SITE_LOCAL_WIPE_STEP,C_,h_wipe
        SITE SITE_LOCAL_PANEL_CLEAR,C_,h_panel
        SITE SITE_LOCAL_WIPE_NEXT,J_,h_next
        SITE SITE_LOCAL_RISE_CALL,C_,h_rise
        SITE SITE_LOCAL_MENU_LINES,C_,h_menu
        SITE SITE_LOCAL_BOX_A,C_,h_box
        SITE SITE_LOCAL_BOX_B,C_,h_box
        SITE SITE_LOCAL_BAR_ON,C_,h_bar
        SITE SITE_LOCAL_BAR_OFF_A,C_,h_unbar
        SITE SITE_LOCAL_BAR_OFF_B,C_,h_unbar
SITES_N EQU ($ - sites) / 5

; ---- variables
p_rn:   dw 0                                    ; the records and names of the plots, of this generation and of the other
p_ro:   dw 0
p_in:   dw 0
p_io:   dw 0
recs:   ds 2 * R_LEN
sd_n:   db 0
sd_q:   db 0
sd_l:   dw 0
sd_r:   dw 0
pr_way: db 0
pr_n:   db 0
pr_j:   db 0
pr_new: dw 0
frac:   db 0
r_cnt:  db 0
sz_at:  dw 0
pl_x:   dw 0
pl_y:   dw 0
g_dturn: db 0
g_turn: db 0
g_crest: db 0
g_mid:  dw 0
g_page: db 0
g_sp:   dw 0
mk_gen: db 0
mk_row: db 0
mk_by:  dw 0
cl_a:   db 0xFF,0                               ; the stage whose sky is in the picture, 0xFF none; how much of it is covered
cl_b:   db 0xFF,0
cn_rec: dw 0
cn_at:  dw 0
fl_s:   db 0
o_x_:   dw 0
o_y_:   dw 0
o_rb:   dw 0
o_w_:   dw 0
o_c0:   dw 0
o_off:  dw 0
o_dx:   db 0
o_dy:   db 0
o_pg:   db 0
o_in:   db 0
o_left: db 0
o_rec:  ds RES
r_base: dw 0
r_ph:   db 0
r_n:    db 0
r_d:    db 0
r_d2:   db 0
r_d1:   db 0
r_dl:   db 0
r_got:  db 0
r_l:    db 0
r_k:    db 0
r_b:    db 0
r_fl:   db 0
r_fr:   db 0
r_c:    dw 0
r_r:    dw 0
r_lx:   dw 0
r_sl:   dw 0
r_sr:   dw 0
        db 0
order:  ds MAXNOTE
        ASSERT low order != 0
        ALIGN 8
places: ds MAXNOTE * PLACE
roads:  ds 80 * ROAD
move_end:
        ASSERT move_end <= 0x10000 && move_end > 0xE000         ; not-address: one page
        DISPLAY "the page of the pictures in between ends at ",/H,move_end

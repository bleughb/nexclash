; Enduro Racer, "Enhanced movement": the game's step ahead of its time, and the pictures in between (INCLUDEd by enduro_racer_painted.asm with MOVE).
;
; When a picture is on show the game works out its next step at once, at 28 MHz, instead of at its own speed. What it would draw on the way is noted
; with its registers and drawn later, in the same order (q...). The time the original takes for all that is counted, and the game's own picture still
; comes at that time. Until then pictures in between are made, one every two frames, from where things were to where they are (enduro_racer_move.asm).
;
; The keys are read when the original reads them. For the first reading, early in the step, the step waits. The second one, the steering's, comes
; much later: the step is worked out with the keys as they are at its start, and if they are others by then, the part behind the steering is put back
; from a copy (snap) and done again.
; Where the original makes a sound with the processor, waits, or changes the scene, the step goes on at the game's own speed (settle).
PG_MOVE EQU 21                                  ; not-address: the pictures in between, at slot 7
guard_a: db 0xD6,246                            ; SUB n: the first of the lines around the interrupt's, for a copy in the reader's page
guard_b: db 0xD6,244
PG_WORK EQU 20                                  ; not-address: their lists, at slot 6 (what the start-up needs of this page is in front)
Q_BUF   EQU 0xD000                              ; not-address: the drawing put off: place, AF, BC, DE, HL, IX, IY, SP
MAXQ    EQU 60                                  ; (measured: 46)
Q_COST  EQU 12                                  ; a note takes this many sixteenths of a line at 28 MHz
MARK_AF EQU 0xFFFF                              ; the second registers after a call was put off: no instruction of the step leaves these
MARK_D  EQU 0x3A                                ; not-address
;                                               ; and what is not in it, each time (measured in the simulator):
PLOT_OWN EQU 14                                 ; a plot's place and note
GLYPH_OWN EQU 3                                 ; a letter in the panel, left out
LETTER_OWN EQU 7                                ; one over the view
SCENE_OWN EQU 3                                 ; a thing by the way, whether it is seen or not
TURN_OWN EQU 6                                  ; a picture turned round
KEYS_OWN EQU 28                                 ; a reading of the keys
SNAP_OWN EQU 30                                 ; the copy, beside what the clock sees of it
SHOW_OWN EQU 38                                 ; the way to the picture, and the rest
GLYPH_T EQU 889                                ; what a letter of the game's takes
COP_TURN EQU 7                                  ; not-address: the byte of the Copper's list the sky's turn is in
LEGS    EQU SITE_LOCAL_LEGS_ENTRY
LEGSEND EQU SITE_LOCAL_LEGS_END
STEER_OR EQU SITE_LOCAL_KEYS_FIRST              ; the number in OR n: the first reading's keys

; ---- the list
; qadd: HL the place of a call the game makes now, its registers in s_af, s_bc, s_de, s_hl, IX and IY. AF, BC, DE, HL lost
qadd:   ld (q_to),hl
        call seen
        nextreg 0x56,PG_WORK
        ld a,(q_n)
        ld e,a
        inc a
        ld (q_n),a
        ld d,16
        mul d,e
        ld hl,Q_BUF
        add hl,de
        ld de,(q_to)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(s_af)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(s_bc)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(s_de)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(s_hl)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        push ix
        pop de
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        push iy
        pop de
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld de,(s_sp)
        ld (hl),e
        inc l
        ld (hl),d
        nextreg 0x56,GAME6
        ld hl,(v_mine)
        add hl,Q_COST
        ld (v_mine),hl
        ret
; qroom: before a call is put off. Z: the step is not ahead, or the list is full and it is not any more
qroom:  ld a,(q_n)
        cp MAXQ
        call nc,settle
        ld a,(v_fast)
        or a
        ret
; seen: what the step itself has put into the second registers since the last mark: only the last of it counts, and where it was. AF, DE, HL lost
seen:   ex af,af'
        push af
        ex af,af'
        pop hl
        ld de,MARK_AF
        or a
        sbc hl,de
        jr z,.x
        add hl,de
        ld (l_af),hl
        ld a,(q_n)
        ld (l_afn),a
.x:     exx
        ld a,b
        or c
        exx
        ret z
        ld a,(q_n)
        ld (l_xn),a
        exx
        ld (l_x),bc
        ld (l_x + 2),de
        ld (l_x + 4),hl
        exx
        ret
; mark: a call was put off. markx: one that leaves AF' alone. HL lost
mark:   ld hl,MARK_AF
        push hl
        ex af,af'
        pop af
        ex af,af'
markx:  exx
        ld bc,0
        ld d,MARK_D
        exx
        ret
; alts: before number A of the list, what the step had put there. AF, BC, DE, HL lost
alts:   ld b,a
        push bc
        ld hl,ls_af
        call .one
        pop bc
        ld hl,l_af
.one:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)                               ; l_afn
        inc hl
        cp b
        jr nz,.x
        ld (pl_alt),de
.x:     ld a,(hl)                               ; l_xn
        inc hl
        cp b
        ret nz
        ld de,pl_alt + 2
        ldi                                     ; C, B, E
        ldi
        ldi
        ld a,(hl)
        cp MARK_D
        jr z,.d
        ld (de),a
.d:     inc hl
        inc de
        ldi
        ldi
        ret

; play: the next of the list, in the game's memory, with the registers it had. Carry: none left, or it waits for the keys. All lost
play:   ld a,(q_p)
        ld hl,q_lim
        cp (hl)
        ccf
        ret c
        ld c,a
        push bc
        call alts
        pop bc
        nextreg 0x56,PG_WORK
        ld e,c
        ld d,16
        mul d,e
        ld hl,Q_BUF
        add hl,de
        ld de,p_e
        ld bc,16
        ldir
        nextreg 0x56,GAME6
        ld hl,q_p
        inc (hl)
        ld hl,(p_e)
        ld a,h
        or l
        jp z,dots
        ld (.to + 1),hl
        cp a
        ld a,h
        cp high SITE_LOCAL_REFILL_ENTRY
        call z,swap
        ld a,(p_e + 1)
        cp high LEGS
        jr nz,.go
        ld a,0xC9                               ; the loop's end becomes a return
        ld (LEGSEND),a
.go:    ld (p_sp),sp
        ld sp,(m_sp)
        ld hl,(pl_alt)
        push hl
        exx
        ld bc,(pl_alt + 2)
        ld de,(pl_alt + 4)
        ld hl,(pl_alt + 6)
        exx
        pop af
        ex af,af'
        ld ix,(p_e + 10)
        ld iy,(p_e + 12)
        ld hl,(p_e + 2)
        push hl
        pop af
        ld bc,(p_e + 4)
        ld de,(p_e + 6)
        ld hl,(p_e + 8)
.to:    call 0
        push af
        pop hl
        ld (p_af),hl
        ex af,af'
        push af
        ex af,af'
        pop hl
        ld (pl_alt),hl
        exx
        ld (pl_alt + 2),bc
        ld (pl_alt + 4),de
        ld (pl_alt + 6),hl
        exx
        ld sp,(p_sp)
        ld a,(p_e + 1)
        cp high LEGS
        jr nz,.nl
        ld a,0x08                               ; its EX AF,AF'
        ld (LEGSEND),a
        ld hl,(p_af)
        ld (pl_alt),hl
        or a
        ret
.nl:    cp high SITE_LOCAL_REFILL_ENTRY
        jr z,.r
        cp high SITE_LOCAL_ROADWAY_ENTRY
        jr nz,.ok
        jr .s
.r:     call swap
.s:     ld hl,(p_e + 14)                        ; both keep the stack's place in the game's memory
        ld (SITE_LOCAL_VAR_STACK),hl
.ok:    or a
        ret
; swap: the five numbers the backdrop is put back by, as they were when it was asked for, and back again
swap:   ld hl,rk
        ld de,SITE_LOCAL_VAR_TOP
        call .x
        ld de,SITE_LOCAL_VAR_REFILL + 3
        call .x
        dec de
        dec de
        call .x
        dec de
        dec de
        call .x
        dec de
        dec de
.x:     ld a,(de)                               ; 916C, then 5CF2, 5CF1, 5CF0, 5CEF
        ld c,(hl)
        ld (hl),a
        ld a,c
        ld (de),a
        inc hl
        inc de
        ret
; the marks' dots into the game's picture, from the list
dots:   call m_newlist
        nextreg 0x54,a
.m:     ld a,(hl)
        cp 0xFF
        jr z,.end
        ld b,a                                  ; bit 7 a dash; the row from 112
        inc l
        ld c,(hl)                               ; x
        inc hl
        push hl
        add a,a
        ld hl,ROWS + HORIZON * 2
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,c
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld a,c
        and 7
        ld de,dotbits
        bit 7,b
        jr nz,.dash
        or e
        ld e,a
        ld a,(de)
        or (hl)
        ld (hl),a
        pop hl
        jr .m
.dash:  ld de,dashbits
        or e
        ld e,a
        ld a,(de)
        ld (hl),a
        inc l
        cpl
        ld (hl),a
        pop hl
        jr .m
.end:   nextreg 0x54,GAME4
        or a
        ret
; m_newlist: A the page, HL the place at slot 4 of this update's marks. m_oldlist: the last one's
m_newlist: ld a,(v_gen)
m_list: ld hl,marklist
        or a
        ld a,PG_TAB
        ret z
        ld a,PG_WORK
        ret
m_oldlist: ld a,(v_gen)
        xor 1
        jr m_list

; ---- the calls that are put off, beside the plots, letters and marks
h_refill:                                       ; for CALL 9E7B: the backdrop back into the game's picture
        call quiet
        jp z,SITE_LOCAL_REFILL_ENTRY
        ld hl,rk
        ld a,(SITE_LOCAL_VAR_TOP)
        ld (hl),a
        inc hl
        ld de,(SITE_LOCAL_VAR_REFILL + 2)
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld de,(SITE_LOCAL_VAR_REFILL)
        ld (hl),d
        inc hl
        ld (hl),e
        ; its time: 24,378 T, 383 a row of the backdrop, 237 a row above it that is only cleared (and 347 for any)
        ld a,(SITE_LOCAL_VAR_REFILL + 2)
        ld d,a
        ld e,192                                ; 383 = 2 * 191.5
        mul d,e
        ld hl,24378                             ; not-address: a time in T states
        add hl,de
        add hl,de
        ld a,(rk + 1)
        ld b,a
        ld a,(rk)
        ld c,a
        ld a,b
        sub c
        jr c,.n
        jr z,.n
        ld d,a
        ld e,237
        mul d,e
        add hl,de
        add hl,347
.n:     ex de,hl
        ld c,0
        call owe_add
        ld hl,SITE_LOCAL_REFILL_ENTRY
putoff: call qadd
        call mark
back:   ld hl,(s_af)
        push hl
        pop af
        ld bc,(s_bc)
        ld de,(s_de)
        ld hl,(s_hl)
        ret
; back: AF, BC, DE, HL as they were at the hook
; quiet: the registers kept, and how the stack was at the call. Z: not put off, all registers but F as they were. NZ: the step is ahead
quiet:  ld (s_hl),hl
        push af
        pop hl
        ld (s_af),hl
        ld (s_bc),bc
        ld (s_de),de
        ld hl,2
        add hl,sp
        ld (s_sp),hl
        call qroom
        ret nz
.no:    call back
        push hl
        ld h,a
        xor a
        ld a,h
        pop hl
        ret
h_roadway:                                      ; JP h_roadway stands for LD IX,5B00: the road into the game's picture
        call quiet
        ld ix,SITE_LOCAL_ROAD_LIST
        jp z,SITE_LOCAL_ROADWAY_ENTRY + 4
        ; its time by the list: 3,242 T, 2,278 a row, 803 less where the distance changes, 2,188 less where there is no road
        ld hl,SITE_LOCAL_ROAD_LIST
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        push hl
        ld hl,0
        ld (rw_sum),hl
        ld hl,SITE_LOCAL_ROAD_LIST
        ld de,3241 + 803 - 24 * 80
        ld bc,80 * 256                          ; C DE the sum
.r:     ld a,(hl)
        cp 0xFF
        jr z,.e
        inc l
        push hl
        ld hl,90 + 24
        cp 0xFE
        jr z,.s
        ld hl,(rw_sum)
        add hl,a
        ld (rw_sum),hl
        ld hl,2278 + 24
        cp (ix+1)
        jr z,.s
        ld hl,2278 + 24 - 803
.s:     inc ix
        add hl,de
        jr nc,.c
        inc c
.c:     ex de,hl
        pop hl
        djnz .r
.e:     call owe_add
        ld a,(SITE_LOCAL_ROAD_FIRST)            ; 24 more for each row above the list, and 7 less for each step of distance
        ld d,a
        ld e,24
        mul d,e
        ld c,0
        call owe_add
        ld hl,(rw_sum)
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        or a
        sbc hl,de
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
        ex de,hl
        ld c,0xFF
        call owe_add
        pop hl
        call mine
        ld ix,SITE_LOCAL_ROAD_LIST
        ld hl,SITE_LOCAL_ROADWAY_ENTRY + 4
        jp putoff
h_turn: call quiet                              ; for CALL 970C: a picture turned round, at 0x8000
        jp z,SITE_LOCAL_MIRROR_ENTRY
        ld d,(ix+1)                             ; 193 T, 89 a row, 58 a byte (and 4 a byte once)
        ld e,89
        mul d,e
        ld hl,193
        add hl,de
        ld a,(ix+2)
        and 0x7F
        ld e,a
        ld d,(ix+1)
        mul d,e
        ld a,d
        ld d,58
        mul d,e
        add hl,de
        ld d,a
        ld e,58
        mul d,e
        ld a,h
        add a,e
        ld h,a
        bit 7,(ix+2)
        jr z,.f
        add hl,-796
.f:     ld c,0
        ex de,hl
        call owe_add
        MINE TURN_OWN
        ld hl,SITE_LOCAL_MIRROR_ENTRY
        call qadd
        call markx
        call back
        ld de,COPIED_AT
        ret
COPIED_AT EQU SITE_LOCAL_PICTURE_COPY
h_backdrop:                                     ; JP h_backdrop, NOP stand for LD IY,9A7F: the backdrop turned on by A dots
        call quiet
        jr nz,.off
        ld iy,SITE_LOCAL_BACKDROP_TABLE
        jp SITE_LOCAL_BACKDROP_ENTRY + 4
.off:   ld a,(s_af + 1)
        bit 7,a
        jr z,.p
        neg
.p:     ld b,a                                  ; 707 T a row for each dot, 830 for four at once, and 400 each time
        ld de,49
        cp 4
        jr c,.few
        sub 4
        ld b,a
        ld a,(SITE_LOCAL_VAR_REFILL + 2)
        ld d,a
        ld e,208
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        ld de,400
        add hl,de
        ex de,hl
.few:   push bc
        ld c,0
        call owe_add
        pop bc
        ld a,b
        or a
        jr z,.t
        ld a,(SITE_LOCAL_VAR_REFILL + 2)
        ld d,a
        ld e,177
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        ld de,410
        add hl,de
        ex de,hl
.l:     push bc
        push de
        ld c,0
        call owe_add
        pop de
        pop bc
        djnz .l
.t:
        push iy
        ld iy,SITE_LOCAL_BACKDROP_TABLE
        ld hl,SITE_LOCAL_BACKDROP_ENTRY + 4
        call qadd
        pop iy
        call mark
        jp back
h_legs: call quiet                              ; JP h_legs stands for LD L,(IX+3): the player's legs, dots changed in his picture
        jr nz,.off
        ld l,(ix+3)
        jp LEGS + 3
.off:   ld de,1700
        ld c,0
        call owe_add
        ld hl,LEGS + 3
        ld a,(ix+3)                             ; (the instruction this stands in for)
        ld (s_hl),a
        call qadd
        call back
        ex af,af'                               ; what the step had there is its own again
        push hl
        call mark
        pop hl
        jp LEGSEND + 1
q_glyph: push af                                ; a letter put off: the instructions h_glyph stands in for
        push bc
        push de
        jp SITE_LOCAL_GLYPH_ENTRY + 3

; ---- the original's time
; so_far: HL = the original's time from the last picture to here, sixteenths of a line: 8.1 times what the step took at 28 MHz, less what is the
; hooks' own, and what is owed. All lost but IX, IY
so_far: call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        call x16
        ld de,(v_mine)
        or a
        sbc hl,de
        jr nc,.p
        ld hl,0
.p:     ld d,h                                  ; * 8 1/8
        ld e,l
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        push hl
        call owed14
        pop de
        add hl,de
        ret nc
        ld hl,0xFFFF
        ret
x16:    add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ret
; now16: HL = the time since the last picture, sixteenths of a line, with what the last wait ran over. AF, BC, DE lost
now16:  call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        call x16
        ld de,(HLIB_V_PACE + 4)
        add hl,de
        ret
; mine: what went by since HL (lines of the clock) was the hooks' own. AF, BC, DE, HL lost
mine:   push hl
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        pop de
        or a
        sbc hl,de
        call x16
        ld de,(v_mine)
        add hl,de
        ld (v_mine),hl
        ret

; ---- the keys
; keys_now: D as the game's routine leaves it, with the pad. AF, D lost, BC, E, HL kept
keys_now: push hl
        push bc
        push de
        call pad_keys
        ld a,d
        pop de
        ld d,a
        pop bc
        pop hl
        ret
; h_key1: the first reading of an update (CALL 85B0): the throttle, the brake, H, R. The throttle counts at once and changes all that follows, so
; the step waits here for the original's moment; the drawing put off so far is done meanwhile
h_key1: ld a,(v_fast)
        or a
        jp z,pad_keys
        push hl
        push bc
        push de
        push ix
        push iy
        call seen
        MINE KEYS_OWN
        call so_far
        ld (v_t1),hl
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld (v_esn),hl
        ld (m_sp),sp
        ld sp,stack
        call lim
.l:     call play
        call now16
        ld de,(v_t1)
        or a
        sbc hl,de
        jr c,.l
        ld sp,(m_sp)
        call mark
        ld hl,(v_esn)
        call mine
        pop iy
        pop ix
        pop de
        call keys_now
        ld a,d
        and 0x60                                ; H, R, the pad's Start; G and H; CAPS SHIFT and Q, a switch the game has: at the game's speed from here on
        jr nz,.slow
        call menu_keys
        jr z,.slow
        ld a,0xFE
        in a,(0xFE)
        rra
        jr c,.out
        ld a,0xFB
        in a,(0xFE)
        rra
        jr c,.out
.slow:  call settle
.out:   pop bc
        pop hl
        ret
; h_key2: the second one: the steering. As the keys are now; they are read again at the original's moment (poll)
h_key2: ld a,(v_fast)
        or a
        jp z,pad_keys
        ld a,(v_redo)
        or a
        ld a,(v_d2)                             ; the second time: as they were read at their moment
        ld d,a
        ret nz
        call keys_now
        ld a,d
        ld (v_d2e),a
        push hl
        push bc
        push de
        MINE KEYS_OWN
        call so_far
        ld (v_t2),hl
        ld hl,v_ev
        set 0,(hl)
        ld a,1
        ld (v_rd2),a
        pop de
        pop bc
        pop hl
        ret
; h_key3: and one while the bike is picked up
h_key3: call settle
        jp pad_keys

; poll: the steering's keys at the original's moment, whatever is being drawn. All lost but IX, IY; slot 4 as it was
poll:   call now16                              ; (the clock wants to be looked at once a frame)
        ld a,(v_ev)
        bit 1,a
        call nz,.fade
        rra
        ret nc
        ld de,(v_t2)
        or a
        sbc hl,de
        ret c
        ld hl,v_ev
        res 0,(hl)
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x54
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x54,GAME4
        call keys_now
.now:   ld a,d
        ld (v_d2),a
        pop af
        nextreg 0x54,a
        ret
; a crash that dies away, one step an update: in its own time too. Slots 3 and 5 are the game's here. A, HL kept
.fade:  push hl
        push af
        ld de,(v_ft)
        or a
        sbc hl,de
        jr c,.not
        ld hl,v_ev
        res 1,(hl)
        ld hl,(SITE_LOCAL_VAR_NOISE)
        call fading
        ld a,(SITE_LOCAL_VAR_NOISE)             ; and into the copy the step may be done again from
        ld (sn_copy + SN_NOISE),a
.not:   pop af
        pop hl
        ret
polled  EQU poll.now                            ; (behind the reading: the check's)
; decide: when they have been read: was the step worked out with the right ones? If not it is done again from the copy, and this does not return.
; All lost
decide: ld a,(v_ev)
        or a
        ret nz
        ld hl,v_dec
        ld a,(hl)
        or a
        ret nz
        inc (hl)
        call lim
        ld a,(v_rd2)
        or a
        jp z,shadows                            ; the step has not come by there
        ld a,(v_d2e)
        ld hl,v_d2
        xor (hl)
        ld d,a
        ld a,(STEER_OR)                         ; what was down at the first reading is down at this one
        cpl
        and d
        jp nz,redo
        jp shadows

; ---- the copy of what the part behind the steering writes, and that part once more
h_snap: push af                                 ; for CALL ACDF, its first call
        ld a,(v_fast)
        or a
        jr nz,.f
        pop af
        jp SITE_LOCAL_STEER_ENTRY
.f:     pop af
        ld (sn_hl),hl
        push af
        pop hl
        ld (sn_af),hl
        ld (sn_bc),bc
        ld (sn_de),de
        ld (sn_ix),ix
        ld (sn_iy),iy
        ld (sn_sp),sp
        ld a,(SITE_LOCAL_VAR_SPEED)             ; the engine's sound goes by the new speed from now on
        ld (s_7c34),a
        call seen
        ld hl,l_af
        ld de,ls_af
        ld bc,10
        ldir
        ld a,0xFF
        ld (l_afn),a
        ld (l_xn),a
        call mark
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld (v_esn),hl
        ld a,(q_n)
        ld (q_lim),a
        ld hl,own
        ld de,sn_own
        ld bc,OWN_N
        ldir
        ld de,sn_copy
        ld hl,ranges
.r:     ld c,(hl)
        inc hl
        ld a,c
        or a
        jr z,.done
        ld b,0
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ldir
        pop hl
        inc hl
        jr .r
.done:  inc a
        ld (v_snap),a
        ld hl,(v_esn)
        call mine
        MINE SNAP_OWN
        ld (sn_own + v_mine - own),hl
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld (v_esn),hl
again:  ld ix,(sn_ix)
        ld iy,(sn_iy)
        ld bc,(sn_bc)
        ld de,(sn_de)
        ld hl,(sn_af)
        push hl
        pop af
        ld hl,(sn_hl)
        jp SITE_LOCAL_STEER_ENTRY

redo:   ld hl,ranges
        ld de,sn_copy
.r:     ld c,(hl)
        inc hl
        ld a,c
        or a
        jr z,.done
        ld b,0
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ex de,hl
        ldir
        ex de,hl
        pop hl
        inc hl
        jr .r
.done:  ld hl,sn_own
        ld de,own
        ld bc,OWN_N
        ldir
        call lim
        ld a,0xFF
        ld (l_afn),a
        ld (l_xn),a
        ld hl,(v_esn)
        call mine
        xor a
        ld (v_rd2),a
        inc a
        ld (v_redo),a
        call mark
        ld hl,(sn_sp)                           ; its way back is written again
        ld sp,hl
        ld (hl),low (SITE_LOCAL_STEER_CALL + 3)
        inc hl
        ld (hl),high (SITE_LOCAL_STEER_CALL + 3)
        jr again
; what is copied: bytes, place
        MACRO RANGE from, n
        db n
        dw from
        ENDM
SN_NOISE EQU 8 * 2 + 13 + 22 + 2                 ; where 6462 is in it
ranges: RANGE SITE_LOCAL_STEER_FROM_A,2
        RANGE SITE_LOCAL_STEER_FROM_B,2
        RANGE SITE_LOCAL_STEER_FROM_C,2
        RANGE SITE_LOCAL_STEER_FROM_D,2
        RANGE SITE_LOCAL_STEER_FROM_E,2
        RANGE SITE_LOCAL_STEER_FROM_F,2
        RANGE SITE_LOCAL_STEER_FROM_G,2
        RANGE SITE_LOCAL_STEER_FROM_H,2
        RANGE SITE_LOCAL_STEER_FROM_I,13
        RANGE SITE_LOCAL_STEER_FROM_LIST,22     ; (the word in front is the road's, drawn in between)
        RANGE SITE_LOCAL_STEER_FROM_J,2
        RANGE SITE_LOCAL_STEER_FROM_K,1
        RANGE SITE_LOCAL_STEER_FROM_L,4
        RANGE SITE_LOCAL_STEER_FROM_M,1
        RANGE SITE_LOCAL_STEER_FROM_N,2
        RANGE SITE_LOCAL_STEER_FROM_O,11
        RANGE SITE_LOCAL_STEER_FROM_P,2
        RANGE SITE_LOCAL_STEER_FROM_Q,1
        RANGE SITE_LOCAL_STEER_FROM_R,1
        RANGE SITE_LOCAL_STEER_FROM_S,1
        RANGE SITE_LOCAL_STEER_FROM_T,3
        RANGE SITE_LOCAL_STEER_FROM_U,2
        RANGE SITE_LOCAL_STEER_FROM_V,37
        RANGE SITE_LOCAL_STEER_FROM_W,45
        RANGE SITE_LOCAL_STEER_FROM_X,61
        RANGE SITE_LOCAL_STEER_FROM_Y,54
        RANGE SITE_LOCAL_STEER_FROM_Z,28
        db 0
SN_N    EQU 307                                 ; together
sn_copy: ds SN_N

; lim: how much of the list may be drawn: all of it when the keys behind it are certain, or do not matter
lim:    ld a,(v_snap)
        or a
        jr z,.all
        ld a,(v_dec)
        or a
        ret z
.all:   ld a,(q_n)
        ld (q_lim),a
        ret

; shadows: what the interrupt routine's engine sound goes by is the step's from now on. A lost
shadows: ld a,(SITE_LOCAL_VAR_WAY_ON)
        ld (s_5cea),a
        ld a,(SITE_LOCAL_VAR_SPEED)
        ld (s_7c34),a
        ret

; ---- settle: the step has come to something that has to be at its own time. What is put off is drawn, the original's time waited for (the keys
; read on the way), and it goes on at the game's speed. All registers kept
settle: push af
        ld a,(v_fast)
        or a
        jr nz,.go
        pop af
        ret
.go:    push bc
        push de
        push hl
        push ix
        push iy
        call seen
        call so_far
        ld (v_tgt),hl
        ld (m_sp),sp
        ld sp,stack
        call lim
.l:     call poll
        call decide
        call play
        jr nc,.l
        ld a,(v_ev)
        or a
        jr nz,.l
        call altsout
        ld hl,(v_tgt)
        ld a,(v_speed)
        call hlib_pace_wait
        call shadows
        ld hl,0
        ld (v_owed),hl
        xor a
        ld (v_owed + 2),a
        ld (v_fast),a
        ld sp,(m_sp)
        exx
        ld bc,(pl_alt + 2)
        ld de,(pl_alt + 4)
        ld hl,(pl_alt + 6)
        exx
        ld hl,(pl_alt)
        push hl
        pop af
        ex af,af'
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
altsout: ld a,(q_n)
        jp alts

; what has to be at its own time
h_hit:  call settle                             ; JP h_hit stands for LD (6462),A
        ld (SITE_LOCAL_VAR_NOISE),a
        jp SITE_LOCAL_SOUND_HIT + 3
h_noise: call settle                            ; JP h_noise for LD A,(7C2F): a noise the processor makes
        ld a,(SITE_LOCAL_VAR_AY)
        jp SITE_LOCAL_NOISE_ENTRY + 3
h_fade: ld a,(v_fast)                           ; JP h_fade, 2 NOP for LD A,H; DEC A; LD (6463),A: the crash dies away on the AY
        or a
        jr z,fading
        MINE KEYS_OWN                           ; nothing of it is read before the next update: POLL does it when it is time
        call so_far
        ld (v_ft),hl
        ld de,FADE_T
        ld c,0
        call owe_add
        ld hl,v_ev
        set 1,(hl)
        ret
FADE_T  EQU 325                                 ; T of the original's
fading: ld a,h
        dec a
        ld (SITE_LOCAL_VAR_NOISE + 1),a
        jp SITE_LOCAL_SOUND_FADING + 5
h_beep: call settle                             ; for CALL AB95: a beep
        jp SITE_LOCAL_BEEP_ENTRY
h_over: call settle                             ; JP h_over, NOP for XOR A; LD (6461),A: the race is over
        xor a
        ld (SITE_LOCAL_VAR_OVER),a
        jp SITE_LOCAL_OVER_GO

; ---- the picture is ready: CALL h_show stands for the CALL of the copier
h_show: push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,(v_fast)
        or a
        jr nz,.fast
        SPEED_IN
        call hlib_pace_open
        call begin
        ld (m_sp),sp
        ld sp,stack
        call owe_copy
        call alt_in
        ld a,(v_on)
        or a
        jr z,.copy
        call shown                              ; the one before is not on show yet (interrupts off for long)
        ld hl,mv_prep
        call m21
        ld hl,mv_last
        call m21
.copy:  call copy
        call owed14
        jr .wait
.fast:  call seen
        ld (m_sp),sp
        ld sp,stack
        call owe_copy
        MINE SHOW_OWN
        call mv_run
        ld hl,(v_tgt)
.wait:  push hl
        call hlib_pace_tick
        pop hl
        ld a,(v_speed)
        call hlib_pace_wait
        call hlib_pace_open                     ; the next one's time begins
opened: ld a,(v_on)                             ; (the original's copy ends here: the check's)
        ld (v_new),a                            ; the next interrupt is its frame, and SHOW_AFTER frames later it comes on show
        ld hl,(HLIB_V_PACE + 14)                ; the lines the interrupts of this update took, by their number
        ld de,(v_held)
        ld (v_held),hl
        or a
        sbc hl,de
        ld a,(v_ticks)
        ld e,a
        ld d,0
        dec a
        cp 16
        jr nc,.held                             ; (a first one)
        ld a,d
.each:  inc a
        sbc hl,de
        jr nc,.each
        ld (v_irqt),a
.held:  ld hl,0
        ld (v_owed),hl
        ld (v_mine),hl
        xor a
        ld (v_owed + 2),a
        ld (v_redo),a
        ld (v_ev),a
        ld (v_dec),a
        ld (v_rd2),a
        ld (v_snap),a
        ld (v_copied),a
        ld (q_n),a
        ld (q_p),a
        ld (q_lim),a
        inc a
        ld (v_fresh),a
        ld a,0xFF
        ld (l_afn),a
        ld (l_xn),a
        ld (ls_afn),a
        ld (ls_xn),a
        ld a,(SITE_LOCAL_VAR_TURN)              ; the backdrop the game puts into its buffer now
        ld (v_turn),a
        ld a,(v_l2)
        or a
        call nz,later
        call shadows
        ld a,(SITE_LOCAL_VAR_CRASH)
        ld (v_jump),a
        ld a,(v_on)                             ; ahead with the next step
        ld (v_fast),a
        or a
        jr z,.slow
        ld a,(v_owe)
        or a
        jr z,.drawn
        ld hl,mv_last
        call m21
        xor a
        ld (v_owe),a
.drawn: ld sp,(m_sp)
        call mark
        ld hl,0
        call mine
        jr .out
.slow:  ld sp,(m_sp)
        exx
        ld bc,(pl_alt + 2)
        ld de,(pl_alt + 4)
        ld hl,(pl_alt + 6)
        exx
        ld hl,(pl_alt)
        push hl
        pop af
        ex af,af'
        SPEED_OUT
        xor a
        ld (v_busy),a
.out:   pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld hl,(c_af)                            ; (in the place of what was pushed)
        ex (sp),hl
        ld bc,(c_bc)
        ld de,(c_de)
        ld hl,(c_hl)
        pop af
        ret
; alt_in: the second registers as the original has them now
alt_in: ex af,af'
        push af
        ex af,af'
        pop hl
        ld (pl_alt),hl
        exx
        ld (pl_alt + 2),bc
        ld (pl_alt + 4),de
        ld (pl_alt + 6),hl
        exx
        ret
; owe_copy: AF, BC, DE, HL lost
owe_copy: COPY_OWED
        ret
; copy: the game's own copy, of its buffer to its screen. It leaves the second registers as they are; the first ones as it leaves them are kept
copy:   ld hl,(m_sp)                            ; (its BC goes on from the caller's)
        add hl,8
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (p_sp),sp
        ld sp,(m_sp)
        call SITE_COPIER_ENTRY
        ld (c_hl),hl
        push af
        pop hl
        ld sp,(p_sp)
        ld (c_af),hl
        ld (c_bc),bc
        ld (c_de),de
        ret
; m21: CALL HL in the page of the pictures, the hooks' stack in use
m21:    nextreg 0x57,PG_MOVE
        call .go
        nextreg 0x54,GAME4
        nextreg 0x56,GAME6
        nextreg 0x57,GAME7
        ret
.go:    jp (hl)
; m21on: the same from the game's stack
m21on:  ld (p_sp),sp
        ld sp,stack
        call m21
        ld sp,(p_sp)
        ret
; shown: the picture that is ready on show at the lower edge, whether interrupts are on or not. AF, BC, DE, HL lost
shown:  ld a,(v_new)
        ld hl,v_flip
        or (hl)
        ret z
        call hlib_line
        ld a,h
        or a
        jr nz,shown
        ld a,l
        sub 192
        cp 40
        jr nc,shown
        ld hl,v_new
        ld a,(hl)
        ld (hl),0
        ld hl,v_flip
        or (hl)
        ret z
        ld (hl),1
        jp flip
; flat: the picture on show with its sky as it is seen, into the other one, which the next interrupt shows: the Copper's part is over. All lost
flat:   ld a,(v_l2)
        ld hl,v_new
        or (hl)
        inc hl                                  ; v_flip
        or (hl)
        ret z
        call shown
        ld a,(v_cop)
        or a
        ret z
        xor a
        ld (v_due),a
        ld hl,mv_flat
        call m21on
        ld a,1
        ld (v_flip),a
        ret

; mv_in: this page has just been put where the other build's was, interrupts off, page 16 still in slot 7. The pages of the pictures in between and of
; the pack's reader, the game's sites, then the hook that was on its way again. (Put there by mv_look: the game's stack, its speed)
mv_in:  ld sp,stack
        nextreg 0x56,PG_MREAD
        ld hl,0xC500                            ; not-address: slot 6; behind the tables and the path the loader writes
        ld de,0xE500                            ; not-address: a buffer in slot 7
        ld bc,0x1B00
        ldir
        nextreg 0x56,PG_MCODE
        nextreg 0x57,PG_MOVE
        ld hl,0xC000                            ; not-address: the page in slot 6
        ld de,0xE000                            ; not-address: the page in slot 7
        ld bc,0x2000
        ldir
        nextreg 0x56,GAME6
        ld hl,mv_sites
        call m21
        ld a,(MV_SPEED)
        nextreg 0x07,a
        ld sp,(MV_SP)
        pop hl                                  ; the way back into the other page's h_clear, and what that had put there
        pop hl
        pop de
        pop bc
        ei
        jp h_clear
; m21r: the same from the reader's page at slot 7
m21r:   call m21
        nextreg 0x57,PG_READ
        ret

; mv_run: the step is worked out, its time (V_TGT) still to come: pictures in between, the drawing put off, the keys, the game's own picture. It
; returns when that is ready
mv_run: call so_far
        ld (v_tgt),hl
        call lim
        ld hl,mv_prep
        call m21
        ld a,(v_redo)
        or a
        jr nz,.loop
        ld a,2
        ld (v_t),a
        ld a,(v_jump)                           ; what jumps does not glide
        ld hl,SITE_LOCAL_VAR_CRASH
        or (hl)
        jr z,.loop
        ld a,0x80
        ld (v_t),a
.loop:  call poll
        call decide
        ld a,(v_due)                            ; one is ready and waits for its frame, or the last update's is not on show yet
        ld hl,v_new
        or (hl)
        jr nz,.draw
        call next
        jr c,.last
        ld a,(frac_)
        ld hl,mv_mid
        call m21
        call took
        ld a,(v_t)
        add a,2
        ld (v_t),a
        add a,SHOW_AFTER - 2
        ld b,a
        di                                      ; still in time?
        ld a,(v_ticks)
        cp b
        jr nc,.late
        ld a,b
        ld (v_due),a
.late:  ei
        jr .loop
.draw:  call play
        call c,ended
        jr .loop
.last:  ld a,(v_ev)
        or a
        jr nz,.draw
        call play
        jr nc,.loop
        call ended
        jr nz,.loop
        call now16                              ; does it fit in before the update's end?
        ex de,hl
        ld hl,(v_tgt)
        or a
        sbc hl,de
        jr c,.owe
        ex de,hl
        ld hl,(v_took)
        call x16
        ex de,hl
        sbc hl,de
        jr c,.owe
        ld hl,mv_last
        jp m21
.owe:   ld a,1                                  ; no: it is drawn at the next one's start, before the keys are read. It is on show SHOW_AFTER frames later
        ld (v_owe),a
        ret
; ended: Z: all that was put off is drawn, and the game's own copy is done. It may be long before the update's end
ended:  ld a,(v_dec)                            ; (the keys are read: nothing is done again)
        dec a
        ret nz
        ld a,(q_p)
        ld hl,q_n
        cp (hl)
        ret nz
        ld hl,v_copied
        ld a,(hl)
        dec a
        ret z
        ld (hl),1
        call altsout
        call copy
        xor a
        ret

; next: the next picture in between: V_T, two frames each from the last update's, FRAC_ how far it is. Carry: none any more, the game's own is next
next:   call frames
        ld c,a                                  ; the game's own comes in frame C
.n:     ld a,(v_t)
        ld b,a
        add a,2
        ld hl,v_ticks
        cp c
        jr z,.in
        ccf
        ret c
.in:    ld a,b                                  ; the lines until its interrupt
        add a,SHOW_AFTER
        sub (hl)
        jr c,.late
        jr z,.late
        dec a
        ld hl,(v_left)
        jr z,.l
        push bc
        ld b,a
        call nl
.a:     add hl,de
        djnz .a
        pop bc
.l:     ld de,(v_took)
        or a
        sbc hl,de
        jr nc,.go
.late:  ld a,(v_t)                              ; it would come too late: it is left out
        add a,2
        ld (v_t),a
        ld hl,(v_took)
        add hl,-8
        ld (v_took),hl
        jr .n
.go:    ld a,b                                  ; 256 * B / C - 1
        ld b,8
.d:     add a,a
        jr c,.s
        cp c
        jr c,.z
.s:     sub c
        or a
.z:     ccf
        rl l
        djnz .d
        ld a,l
        dec a
        ld (frac_),a
        ld hl,(HLIB_V_PACE + 2)                 ; (looked at by FRAMES just now)
        ld (v_from),hl
        or a
        ret
; frames: A = the frame in which the game's own picture comes, from the last one's (0) on. V_LEFT the lines to the next interrupt
frames: call now16
        ex de,hl
        ld hl,(v_tgt)
        or a
        sbc hl,de
        jr nc,.p
        ld hl,0
.p:     ld b,4
.q:     srl h
        rr l
        djnz .q
        ld de,EDGE                              ; near an interrupt it is taken to come behind it: a picture too many does no harm
        add hl,de
        push hl
        call hlib_line
        ex de,hl
        ld hl,(v_irql)
        or a
        sbc hl,de
        jr nc,.w
        add hl,HLIB_PACE_NL
.w:     ld (v_left),hl
        ex de,hl
        pop hl
        ld a,(v_ticks)
        inc a
        or a
        sbc hl,de
        ret c
        call nl
        or a
.f:     inc a
        or a
        sbc hl,de
        jr nc,.f
        ret
; took: what a picture takes, for the next one's sake, in lines without the interrupts', and 12 to spare
took:   call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld de,(v_from)
        or a
        sbc hl,de
        ld de,12
        add hl,de
        ld (v_took),hl
        ret
; nl: DE = a frame's lines without what an interrupt takes, as measured in the last update. F lost
nl:     push hl
        ld hl,(v_irqt)
        ex de,hl
        ld hl,HLIB_PACE_NL
        or a
        sbc hl,de
        ex de,hl
        pop hl
        ret

; ---- its variables
q_to:   dw 0
q_p:    db 0
q_lim:  db 0
p_e:    ds 16
p_sp:   dw 0
p_af:   dw 0
m_sp:   dw 0
c_af:   dw 0
c_bc:   dw 0
c_de:   dw 0
c_hl:   dw 0
rk:     ds 5
s_sp:   dw 0
pl_alt: ds 8                                    ; AF', BC', DE', HL' as the original has them
l_af:   dw 0
l_afn:  db 0xFF
l_xn:   db 0xFF
l_x:    ds 6
ls_af:  dw 0                                    ; the same, before the steering
ls_afn: db 0xFF
ls_xn:  db 0xFF
ls_x:   ds 6
v_fast: db 0                                    ; the step is ahead of its time
v_redo: db 0
v_ev:   db 0                                    ; still to come: bit 0 the second reading, bit 1 a step of a crash's sound, before it
v_ft:   dw 0                                    ; when
v_dec:  db 0
v_snap: db 0
v_rd2:  db 0
rw_sum: dw 0
v_jump: db 1                                    ; no pictures in between: something does not go on from where it was
pad_keys EQU h_keys
v_ticks: db 0                                   ; interrupts since the game's last picture came on show
v_owe:  db 0                                    ; the game's own picture is still to be drawn
v_copied: db 0                                  ; the game's own copy is done
v_due:  db 0                                    ; the one that shows the picture in between
v_t:    db 0
frac_:  db 0
v_gen:  db 0
v_d2e:  db 0
v_d2:   db 0
v_t1:   dw 0
v_t2:   dw 0
v_tgt:  dw 0
v_esn:  dw 0
v_left: dw 0
v_took: dw 215
v_irqt: dw 20                                   ; lines an interrupt takes
v_held: dw 0
v_from: dw 0
v_irql: dw 248                                  ; the line an interrupt comes in
s_5cea: db 0
s_7c34: db 0
sn_af:  dw 0
sn_bc:  dw 0
sn_de:  dw 0
sn_hl:  dw 0
sn_ix:  dw 0
sn_iy:  dw 0
sn_sp:  dw 0
own:                                            ; of these a copy too
q_n:    db 0
n_note: db 0
n_text: db 0
n_dust: db 0
v_mine: dw 0                                    ; the hooks' own time in the step, sixteenths of a line at 28 MHz
v_owed: ds 3                                    ; T the original takes for its plots and its copy, of this update
OWN_N   EQU $ - own
sn_own: ds OWN_N

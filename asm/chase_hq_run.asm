; ---- Chase H.Q. painted: what happens at the doors. The game's parts run at 28 MHz, but not its time: every part's lines are counted, times how many
; the original takes for one of them, and at the end of an update the game waits until the original would be there. What that leaves goes to the
; views. A view goes to the screen only while the beam is below the view or in the panel: never half of one.
SHOW_END EQU 192 - 28                           ; not-address: a view goes to the screen before line 28: it takes 25 lines at the most, and the view begins at 64
SLOWEST EQU 18                                  ; not-address: the lines the test below takes longer where every read at 28 MHz waits
COPY    EQU 257 * 16 + 5                        ; not-address: the game's own copy to the screen (0xBC3E), which waits for the ULA: always as long
; for the part behind each door: how many lines of the original one of its lines is, where reads at 28 MHz do not wait and where they do (thousandths;
; START puts the machine's own between them: 256ths of 16ths); what is added (16ths: what the doors themselves take of it); its speed; what happens
; at the door
        MACRO PART k_, w_, c_, s_, h_
        dw k_ * 4096 / 1000
        dw (k_ - w_) * 4096 / 1000 / SLOWEST
        dw c_
        db s_
        dw h_
        ENDM
SLOW_   EQU -26                                 ; not-address
FAST_   EQU -56                                 ; not-address
PARTLEN EQU 9                                   ; not-address
parts:  PART 1000,1000,SLOW_,0,d_loop
        PART 8009,6547,FAST_,3,nothing
        PART 1000,1000,SLOW_,0,nothing
        PART 8014,6468,FAST_ - 23,3,d_long
        PART 8005,6611,FAST_,3,nothing
        PART 8001,6622,FAST_,3,nothing
        PART 8008,6568,FAST_,3,nothing
        PART 8007,6529,FAST_,3,nothing
        PART 8009,6619,FAST_,3,nothing
        PART 8111,6584,FAST_,3,nothing
        PART 8002,6462,FAST_,3,nothing
        PART 8195,6673,FAST_,3,nothing
        PART 0,0,COPY,3,d_state
        PART 1000,1000,SLOW_,0,d_wait
        DUP 4
        PART 1000,1000,0,0,d_out
        EDUP
        PART 8006,6560,FAST_,3,d_demo           ; the game drives by itself
        PART 0,0,COPY,3,d_state
        PART 8006,6560,FAST_,3,d_demo           ; and the drive that is over
        PART 0,0,COPY,3,d_state

; A = the door. Slots 2 and 3 are this code's, 4 to 7 the game's, before and after
tick:   ld (g_door),a
        cp D_AY
        jp z,ay_go
        cp D_NOISE
        jp z,noise_go
        cp D_SCR
        jp nc,scr_go
        call advance
        ld e,(ix+4)
        ld d,(ix+5)
        call due_add
        call poll
        ld a,(g_door)
        call part
        ld a,(ix+6)
        ld (g_speed),a
        ld l,(ix+7)
        ld h,(ix+8)
        call jphl
        ld a,(g_door)
        ld (g_prev),a
        call clock
        ld (t_mark),hl
        ret

; the original's time goes on by what the game has done since T_MARK. IX = its part
advance: call clock
        ld (t_now),hl
        ld de,(t_mark)
        or a
        sbc hl,de                               ; so many lines since the game went on
        ld a,(g_prev)
        call part
        ld e,(ix+0)
        ld a,(ix+1)
        cp 16
        jr nz,.fast
        ld a,h                                  ; at the game's own speed: 16 times
        ld h,l
        ld l,0
        srl a
        rr h
        rr l
        srl a
        rr h
        rr l
        srl a
        rr h
        rr l
        srl a
        rr h
        rr l
        jr .add
.fast:  ld d,l
        mul d,e
        ld e,d
        ld d,0
        ld h,a                                  ; L stays
        ex de,hl
        mul d,e
        add hl,de
        xor a
.add:   ld de,(t_due)
        add hl,de
        ld (t_due),hl
        ld hl,t_due + 2
        adc a,(hl)
        ld (hl),a
        ret
; and by DE 16ths of a line, with its sign
due_add: ld hl,(t_due)
        ld a,d
        rla
        sbc a,a
        add hl,de
        ld (t_due),hl
        ld hl,t_due + 2
        adc a,(hl)
        ld (hl),a
        ret
jphl:   jp (hl)
nothing: ret
part:   ld e,a
        ld d,PARTLEN
        mul d,e
        ld ix,parts
        add ix,de
        ret

; -> HL = the time in lines of the original, 228 of its T states each, 16 bits. AF, BC lost. The three timers count down: the first one line, the
; others the lines
clock:  ld b,0x1A
        ld c,0x3B
        in h,(c)
        dec b
        in l,(c)
        inc b
        in a,(c)
        cp h
        jr nz,clock
        xor a
        sub h
        ld h,a
        xor a
        sub l
        ld l,a
        ret
; is the beam where the packet HL may go to the screen, below the view or in the panel? C: yes. A pattern that waits takes 3 lines more. HL kept
unseen: push hl
        ld bc,K_LOADS
        add hl,bc
        ld a,(hl)
        cp 45
        jr c,.m
        ld a,45
.m:     ld h,a
        add a,a
        add a,h
        push af
        call beam
        pop af
        ld hl,(f_show)
        ld c,a
        ld b,0
        or a
        sbc hl,bc
        scf
        sbc hl,de
        ccf
        pop hl
        ret
; DE = the lines since the last line 192
beam:   ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld d,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld e,a
        dec b                                   ; the high bit once more: it must not have changed between the two
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        cp d
        jr nz,beam
        ex de,hl
        ld de,-192
        add hl,de
        bit 7,h
        jr z,.d
        ld de,(f_lines)
        add hl,de
.d:     ex de,hl
        ret

; the original's time in lines -> DE. AF lost
due:    ld de,(t_due)
        ld a,(t_due + 2)
        srl a
        rr d
        rr e
        srl a
        rr d
        rr e
        srl a
        rr d
        rr e
        srl a
        rr d
        rr e
        ret
; the original's time is now, HL
due_now: xor a
        add hl,hl
        rla
        add hl,hl
        rla
        add hl,hl
        rla
        add hl,hl
        rla
        ld (t_due),hl
        ld (t_due + 2),a
        ret
game_slots: nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        ret

; ---- the loop begins. Has the game been elsewhere?
d_loop: xor a
        ld (v_none),a
        ld a,(g_prev)
        cp 13
        jr nz,.new
        ld hl,(t_now)
        ld de,(t_mark)
        or a
        sbc hl,de
        ld de,300
        sbc hl,de
        ret c
.new:   ld a,(s_rows)                           ; a page was there
        or a
        jr z,.new1
        nextreg 0x57,PG_SCR
        call rows_back
        call game_slots                         ; TABLES reads the game's memory
.new1:  ld a,1
        ld (s_reset),a
        ld hl,(t_now)
        call due_now
        call tables                             ; the road's tables are in the game's memory by now
        jp game_slots
; ---- the same for the two loops that the game has besides, each with two doors: in the second one the player's car is not there
d_demo: ld a,(g_door)
        cp 20
        ld a,2
        jr nz,.a
        inc a
.a:     ld (v_none),a
        ld a,(g_prev)
        cp 19
        jp z,d_wait
        cp 21
        jp z,d_wait
        jr d_loop.new
; ---- the game's pages, chase_hq_screens.asm: A = D_SCR + which
scr_go: sub D_SCR
scr:    nextreg 0x57,PG_SCR
        call scr_run
        ld b,a
        res 7,b
        rlca
        push bc
        call c,mon_car
        pop bc
.c:     ld a,b
        or a
        jr z,.e
        push bc
        call cells.go
        pop bc
        djnz .c
.e:     ld a,14
        ld (g_prev),a
        xor a
        ld (g_speed),a
        jp game_slots
; ---- the game has done something by itself: when that took long, what follows is a new beginning
d_long: ld hl,(t_now)
        ld de,(t_mark)
        or a
        sbc hl,de
        ld de,6000                              ; 0.4 s
        sbc hl,de
        ret c
        ld a,1
        ld (s_reset),a
        ld hl,(t_now)
        jp due_now
; ---- out of the loop: the game shows its own pictures
d_out:  ld a,(v_pack)                           ; the queue is empty: the packet built next is the first one
        ld (q_head),a
        xor a
        ld (q_count),a
        ld (s_want),a
        ld (n_on),a
        call ay_all
        ld a,(s_page)
        ld hl,s_on
        or (hl)
        ret z

; ---- the end of an update: time for views, until the original is here, too
d_wait: ld hl,(c_updates)
        inc hl
        ld (c_updates),hl
        ld hl,(t_now)
        call due
        or a
        sbc hl,de                               ; behind already?
        bit 7,h
        jr nz,.w
        ld de,(c_behind)
        sbc hl,de
        jr c,.w1
        add hl,de
        ld (c_behind),hl
        jr .w1
.w:     call views
        call cells
        call poll
        call clock
        call due
        or a
        sbc hl,de
        bit 7,h
        jr nz,.w
        jp game_slots
.w1:    call views                              ; no time left, but a view there is
        call poll
        call game_slots
        call clock
        call due
        or a
        sbc hl,de
        ld de,1600                              ; five frames behind are never made good
        sbc hl,de
        ret c
        ld hl,(t_now)
        jp due_now

; a view, if one is wanted and there is room for it. C set: one was built
views:  ld a,(q_count)
        cp NPACK
        ret nc
        ld a,(g_moves)
        or a
        jr nz,.moves
        ld a,(s_want)                           ; Painted scenery alone: one for every update, when the original shows its own
        or a
        ret z
        xor a
        ld (s_want),a
        inc a
        ld (v_full),a
        call build
        ld de,(t_when)
        call queue
        scf
        ret
.moves: ; Enhanced movement: one for every frame, for the time when its frame begins to be seen
        call clock
        ld de,-40
        or a
        sbc hl,de
        ex de,hl
        ld hl,(f_time)
        or a
        sbc hl,de
        bit 7,h
        jr z,.time
        ld hl,(c_late)                          ; that one cannot be there in time
        inc hl
        ld (c_late),hl
        call f_next
        jr .moves
.time:  ld hl,(f_time)
        ld de,(t_b1)
        or a
        sbc hl,de
        bit 7,h
        scf
        ccf
        ret z                                   ; the game has to go on first
        ld hl,(f_time)
        ld de,(t_b0)
        or a
        sbc hl,de
        bit 7,h
        jr z,.in1
        ld hl,0                                 ; the picture stands still until T_B0
.in1:   push hl
        ld hl,(t_b1)
        ld de,(t_b0)
        or a
        sbc hl,de
        ex de,hl
        pop hl
        ld b,8                                  ; HL * 256 / DE: HL is less than DE, and that below 0x1000
        ld c,0
.dv:    add hl,hl
        sla c
        or a
        sbc hl,de
        jr nc,.dv1
        add hl,de
        jr .dv2
.dv1:   inc c
.dv2:   djnz .dv
        ld a,c
        ld (v_f),a
        xor a
        ld (v_full),a
        call build
        ld de,(f_time)
        call queue
        call f_next
        scf
        ret
; the next frame
f_next: ld a,(f_part)
        ld hl,f_ppart
        add a,(hl)
        ld (f_part),a
        ld hl,(f_time)
        ld de,(f_period)
        adc hl,de
        ld (f_time),hl
        ret
; the first frame that a view can be there for
f_first: call beam                              ; DE = the lines since a line 192
        call clock
        or a
        sbc hl,de
        ld (f_time),hl
        call f_next
        jp f_next

; ---- the views of the way to the state S1 that are still missing: all of them, before that becomes S0
rest:   ld a,(g_moves)
        or a
        ret z
        ld a,(s_reset)
        or a
        ret nz
.r:     call views
        jr c,.r
        ld a,(q_count)
        cp NPACK
        ret c                                   ; nothing left
        call poll                               ; no room for more
        jr .r

; ---- when the picture is to be at the new state: evened out, 35 to 85 ms after the original shows it. A new update of the game is there
; about 13 ms after that, so the way there is known before its first view is due
L_MIN   EQU 540                                 ; not-address
L_MID   EQU 920                                 ; not-address
L_MAX   EQU 1300                                ; not-address
L_LONG  EQU 3000                                ; not-address: a way longer than that begins with the picture standing still
plan:   ld a,(g_moves)
        or a
        ret z
        ld a,(s_reset)
        or a
        jr nz,.new
        ld hl,(t_when)
        ld de,(t_when0)
        or a
        sbc hl,de
        ld de,L_LONG
        or a
        sbc hl,de
        jr nc,.long
        add hl,de
        ld de,(t_len)
        or a
        sbc hl,de
        call .quart
        add hl,de
        ld (t_len),hl                           ; how long updates take now
        ex de,hl
        ld hl,(t_b1)
        ld (t_b0),hl
        add hl,de                               ; as long as that
        push hl
        ex de,hl
        ld hl,(t_when)
        ld bc,L_MID
        add hl,bc
        or a
        sbc hl,de
        call .quart                             ; and a quarter of the way to where it should be
        pop de
        add hl,de
        ex de,hl                                ; DE = the time
        ld hl,(t_when)
        ld bc,L_MIN
        add hl,bc
        push hl
        or a
        sbc hl,de
        pop hl
        bit 7,h
        jr .cmp
.set:   ld (t_b1),de
        ret
.cmp:   push hl                                 ; HL = the earliest, DE = the time
        or a
        sbc hl,de
        bit 7,h
        pop hl
        jr nz,.late
        ex de,hl
        jr .set
.late:  ld bc,L_MAX - L_MIN
        add hl,bc
        push hl
        or a
        sbc hl,de
        bit 7,h
        pop hl
        jr z,.set
        ex de,hl
        jr .set
.new:   call f_first
        ld hl,1640
        ld (t_len),hl
.long:  ld hl,(t_when)
        ld de,L_MID
        add hl,de
        ld (t_b1),hl
        ld de,-L_LONG
        add hl,de
        ld (t_b0),hl
        ret
.quart: sra h
        rr l
        sra h
        rr l
        ret

; the packet just built goes to the queue, to be shown from line DE on
queue:  ld a,(v_pack)
        ld b,a
        call packet
        ld bc,K_WHEN
        add hl,bc
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,q_count
        inc (hl)
        ld hl,v_pack
        ld a,(hl)
        inc a
        and NPACK - 1
        ld (hl),a
        ret
packet: push de                                 ; B = 0 to 3 -> HL
        ld d,b
        ld e,K_SIZE >> 8
        mul d,e
        ld a,e
        add a,packets >> 8
        ld h,a
        ld l,0
        pop de
        ret
; HL = the queue's packet B (0 the first) -> HL, C: it is due
due_pack: ld a,(q_head)
        add a,b
        and NPACK - 1
        ld b,a
        call packet
        push hl
        ld bc,K_WHEN
        add hl,bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        call clock
        or a
        sbc hl,de
        ld a,h
        cpl
        rla
        pop hl
        ret

; ---- called wherever there is a moment: what is due goes out, the view to the screen if the beam is where nobody sees it, sounds to the AY and the
; DMA. All registers and slots are kept
poll:   push af
        push bc
        push de
        push hl
        call ay_poll
        ld a,(n_on)
        or a
        call nz,noise_poll
        call flush
        pop hl
        pop de
        pop bc
        pop af
        ret
flush:  ld a,(q_count)
        or a
        ret z
        ld b,0
        call due_pack
        ret nc
        call unseen
        ret nc
        ld bc,0x243B                            ; the slots
        ld a,0x54
        out (c),a
        inc b
        in a,(c)
        ld (.s4 + 3),a
        ld (.s5 + 3),a
        dec b
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (.s7 + 3),a
        ld a,(q_count)                          ; is the one behind it due as well? Then this one is never seen
        dec a
        jr z,.this
        push hl
        ld b,1
        call due_pack
        pop hl
        jr nc,.this
        call loads
.s5:    nextreg 0x54,0
        call .gone
        ld hl,(c_drop)
        inc hl
        ld (c_drop),hl
        jp flush
.this:  push hl
        call lock
        pop hl
        call show
.s4:    nextreg 0x54,0
.s7:    nextreg 0x57,0
        call .gone
        ld hl,(c_views)
        inc hl
        ld (c_views),hl
        ld a,(s_on)
        or a
        ret nz
        jp pic_on
.gone:  ld hl,q_head
        ld a,(hl)
        inc a
        and NPACK - 1
        ld (hl),a
        ld hl,q_count
        dec (hl)
        ret
; the plan follows the beam: HL = the packet that is shown now, planned for the last line 192. An eighth of the difference
lock:   ld a,(g_moves)
        or a
        ret z
        ld bc,K_WHEN
        add hl,bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        call beam
        call clock
        or a
        sbc hl,de                               ; when that was
        pop de
        or a
        sbc hl,de
        ld de,100
        add hl,de
        ld a,h
        or a
        ret nz
        ld a,l
        cp 200
        ret nc                                  ; a frame late
        sub 100
        sra a
        sra a
        sra a
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld hl,(f_time)
        add hl,de
        ld (f_time),hl
        ret

; the packet at HL: its Copper list and sprites, and the patterns that had to wait. Slots 4 and 7 are lost
show:   push hl
        nextreg 0x57,PG_COP
        nextreg 0x62,0                          ; the Copper stands still
        nextreg 0x61,0
        nextreg 0x1C,1                          ; the lists write the clip's first two bytes: the other two stay right whatever happens
        nextreg 0x18,WIDE_X1
        nextreg 0x18,WIDE_X2
        nextreg 0x18,32
        nextreg 0x18,32 + 191
        ld bc,K_LIST
        add hl,bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        add a,63                                ; what follows the list's end is never reached
        jr nc,.n
        inc h
.n:     rlca
        rlca
        and 3
        ld l,a
        ld a,h
        add a,a
        add a,a
        or l                                    ; 64 bytes each time
        ex de,hl
        ld bc,0x243B
        ld d,0x60
        out (c),d
        inc b
.c:     call outs
        dec a
        jr nz,.c
        nextreg 0x62,0xC0                       ; from the list's beginning, and again at every line 0
        pop hl
.put:   push hl
        call loads
        pop hl
        ld bc,0x303B
        xor a
        out (c),a
        ld bc,0x0057
        ld a,10
.at:    call outs
        dec a
        jr nz,.at
        ld a,(s_dirty)
        or a
        ret z
        jp fade_put
loads:  push hl
        ld bc,K_LOADS
        add hl,bc
        ld a,(hl)
        pop hl
        or a
        ret z
        ld bc,K_LOAD
        add hl,bc
        ld b,a
.p:     push bc
        ld a,(hl)                               ; which half of which pattern
        inc hl
        rrca
        ld bc,0x303B
        out (c),a
        ld a,(hl)
        inc hl
        nextreg 0x54,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        ld bc,0x005B
        call outs
        call outs
        pop hl
        pop bc
        djnz .p
        ret

; ---- the wanted car on the monitor, as many of its lines from below as the game shows by now
mon_car: xor a
        ld (v_pack),a
        ld (v_frac),a
        ld a,(G_STAGE)
        dec a
        ld (v_stage),a
        nextreg 0x54,10
        ld hl,(0x9D10)                          ; not-address: 0x5D10, its pictures
        nextreg 0x54,4
        call thing
        or a
        ret z
        push af
        call t_begin
        pop af
        ld b,a
        add a,a
        add a,a
        ld l,a
        ld h,S_DIR >> 9
        add hl,hl
        ld e,(hl)
        inc l
        ld d,(hl)
        ld a,(de)                               ; as wide as that
        srl a
        neg
        add a,128
        ld l,a
        ld h,0
        ld (d_x),hl
        ld a,164 + 32
        ld (d_feet),a
        xor a
        call draw.size
        call things.out
        nextreg 0x1C,2
        nextreg 0x19,78
        nextreg 0x19,177
        nextreg 0x54,4
        ld a,(0x85EB)
        neg
        add a,164
        nextreg 0x19,a
        nextreg 0x19,163
        nextreg 0x15,0x41
        ld hl,packets
        jp show.put
; ---- the painted picture on and off
pic_on: ld a,1
        ld (s_on),a
        nextreg 0x12,PG_SET / 2
        nextreg 0x14,0xE3
        nextreg 0x4B,0
        nextreg 0x4A,0
        nextreg 0x1C,2
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,64
        nextreg 0x19,191
        nextreg 0x1C,1
        nextreg 0x18,WIDE_X1
        nextreg 0x18,WIDE_X2
        nextreg 0x18,32
        nextreg 0x18,32 + 191
        ld bc,0x123B
        ld a,2
        out (c),a
        nextreg 0x68,0x80
        nextreg 0x15,0x41
        ret
pic_off: xor a                                  ; nothing but the panel
        ld (s_on),a
        ld (s_page),a
        nextreg 0x62,0
        nextreg 0x61,0
        nextreg 0x68,0x80
        nextreg 0x15,0x40
        nextreg 0x12,PG_SET / 2
        nextreg 0x14,0xE3
        nextreg 0x4B,0
        nextreg 0x4A,0
        nextreg 0x70,0x10
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,256 - 32
        nextreg 0x1C,1
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,32 + 63
        ld bc,0x123B
        ld a,2
        out (c),a
        ret

; ---- a stage: its colours and its sky
stage:  ld (s_stage),a
        dec a
        ld (v_stage),a
        ld d,a
        ld e,3
        mul d,e
        ld a,e
        add a,PG_SKY
        ld (v_sky),a
        call fade_make
        call fade_put
        ld hl,(s1_turn)
        jp sky_all

; ---- once, at the end of the start-up, with the pack in memory: the clock runs, and the game gets its doors
start:  ld hl,w_at0
        ld de,w_at0 + 1
        ld bc,0x01FF - w_at0
        ld (hl),0
        ldir
        ld hl,0x0402                            ; behind the game's SP, that the start-up keeps there
        ld de,0x0403
        ld bc,0x1FFF - 0x0402
        ld (hl),0
        ldir
        nextreg 0x57,PG_MAP
        ld hl,0xE000                            ; not-address: slot 7
        ld de,0xE001                            ; not-address
        ld bc,0x1FFF
        ld (hl),0xFF
        ldir
        call text_new
        ld bc,0x183B                            ; the clock: 28 MHz / 16 / 114 = 228 T states of the original
        ld a,0x07
        out (c),a
        ld a,114
        out (c),a
        inc b
        ld a,0x57                               ; 256 of them
        out (c),a
        xor a
        out (c),a
        inc b
        ld a,0x57                               ; and 256 of those
        out (c),a
        xor a
        out (c),a
        ; how long do reads wait at 28 MHz? 16384 turns of 13 T states, two reads each: 117 lines, or 135
        call clock
        push hl
        ld bc,64
.t:     djnz .t
        dec c
        jr nz,.t
        call clock
        pop de
        or a
        sbc hl,de
        ld a,l
        sub 117
        jr nc,.t1
        xor a
.t1:    cp SLOWEST
        jr c,.t2
        ld a,SLOWEST
.t2:    ld (g_waits),a
        or a
        jr z,.t4
        ld ix,parts
        ld c,DOORS
.t3:    ld l,(ix+0)
        ld h,(ix+1)
        ld e,(ix+2)
        ld d,(ix+3)
        ld b,a
.t5:    sbc hl,de
        djnz .t5
        ld (ix+0),l
        ld (ix+1),h
        ld de,PARTLEN
        add ix,de
        dec c
        jr nz,.t3
.t4:    call game_slots
        ld a,14
        ld (g_prev),a
        ld a,(cfg_moves)
        ld (g_moves),a
        ld hl,SND_PAINTED
        or a
        jr z,.t6
        ld a,3                                  ; the noises do not stop the game: its first part is as fast as the others
        ld (parts + 6),a
        ld hl,(parts + PARTLEN)
        ld (parts),hl
        ld hl,FAST_ - 63
        ld (parts + 4),hl
        ld hl,D_NOISE_AT
        ld (0x8939),hl
        ld a,0xC3
        ld (0x8938),a
        ld hl,SND_MOVES
.t6:    ld (a_delay),hl
        ld hl,D_AY_AT
        ld (0x8097),hl
        ld a,0xC3
        ld (0x8096),a
        call sound_start
        ; how long is a frame? Eight of them, from line 192 to line 192
        ld hl,311
        ld (f_lines),hl
        call .line
        push hl
        ld b,8
.t7:    push bc
        call .line
        pop bc
        djnz .t7
        pop de
        or a
        sbc hl,de
        ld a,l
        and 7
        swapnib
        add a,a
        ld (f_ppart),a
        ld a,l
        srl h
        rra
        srl h
        rra
        srl h
        rra
        ld l,a
        ld (f_period),hl
        ld (f_lines),hl                         ; near enough: a line takes 0.98 to 1.0 of the clock's
        ld de,-SHOW_END
        add hl,de
        ld (f_show),hl
        call game_slots
        ; the doors: the game's CALLs
        ld hl,sites
        ld de,doors_at
        ld b,DOORS
.s:     ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        pop hl
        inc hl
        push hl
        ld hl,DOORLEN
        add hl,de
        ex de,hl
        pop hl
        djnz .s
        ; the pages: a word for each CALL and the number of its door, and the menu's interrupt, which waits already
        nextreg 0x56,15                         ; the end is a program of its own, still in bank 7
        ld hl,P_END_AT
        ld (0xC001),hl                          ; not-address: 0x5C00
        ld hl,P_ENDF_AT
        ld (0xC027),hl                          ; not-address: 0x5C26
        call game_slots
        ld hl,pages_at
        ld b,(sites - pages_at) / 4
.g:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        pop hl
        inc hl
        djnz .g
        ld a,1
        call stage                              ; colours for the panel
        ld a,6                                  ; and the page that is there now
        jp scr
; the time when line 192 begins -> HL
.line:  call beam
        ld a,d
        or a
        jr z,.l1
        jr .line
.l1:    ld a,e
        cp 60
        jr c,.line                              ; not yet through with the last one
.l2:    call beam
        ld a,d
        or a
        jr nz,.l2
        ld a,e
        cp 60
        jr nc,.l2
        call clock
        or a
        sbc hl,de
        ret
pages_at: dw 0xC59F,P_TITLE_AT, 0xC0ED,P_NAMES_AT, 0xFBA3,P_KEYS_AT, 0xC60C,P_LOGO_AT, 0xF7C1,P_IRQ_AT, 0xBDBE,P_IRQ_AT, 0x85B8,P_MON_AT
sites:  dw 0x8444,0x8447,0x8453,0x8456,0x8462,0x846B,0x8471,0x8477,0x8489,0x849B,0x84A1,0x84A4,0x84BC,0x84BF,0x8401,0x873C,0x8212,0x83FC
        dw 0x8228,0x827F,0x8772,0x8799

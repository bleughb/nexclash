; ---- Chase H.Q. painted: what happens at the doors. The game's parts run at 28 MHz, but not its time: every part's lines are counted, times how many
; the original takes for one of them, and at the end of an update the game waits until the original would be there. What that leaves goes to the
; views. A view goes to the screen only while the beam is below the view or in the panel: never half of one.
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
FAST_   EQU -51                                 ; not-address
PARTLEN EQU 9                                   ; not-address
parts:  PART 1000,1000,SLOW_,0,d_loop
        PART 8009,6547,FAST_,3,nothing
        PART 1000,1000,SLOW_,0,nothing
        PART 8014,6468,FAST_,3,nothing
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

; A = the door. Slots 2 and 3 are this code's, 4 to 7 the game's, before and after
tick:   ld (g_door),a
        call clock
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
        ld e,a
        ld a,(t_due + 2)
        adc a,e
        ld c,a
        ld e,(ix+4)
        ld d,(ix+5)
        ld a,d
        rla
        sbc a,a
        add hl,de
        adc a,c
        ld (t_due),hl
        ld (t_due + 2),a
        call flush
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
; is the beam where a view may go to the screen, below the view or in the panel? C: yes. AF, BC lost
unseen: ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        ret c                                   ; from line 256 on
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        cp 64 - 36                              ; what goes there takes 20 lines at the most
        ret c
        cp 192
        ccf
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
d_loop: ld a,(g_prev)
        cp 13
        jr nz,.new
        ld hl,(t_now)
        ld de,(t_mark)
        or a
        sbc hl,de
        ld de,300
        sbc hl,de
        ret c
.new:   ld a,1
        ld (s_reset),a
        ld hl,(t_now)
        call due_now
        call tables                             ; the road's tables are in the game's memory by now
        call game_slots
        ret
; ---- out of the loop: the game shows its own pictures
d_out:  xor a
        ld (q_count),a
        ld (s_want),a
        ld a,(s_on)
        or a
        ret z
        jp pic_off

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
        call flush
        call clock
        call due
        or a
        sbc hl,de
        bit 7,h
        jr nz,.w
        jp game_slots
.w1:    call views                              ; no time left, but a view there is
        call flush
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

; a view of the state, if one is wanted and there is room for it
views:  ld a,(s_want)
        or a
        ret z
        ld a,(q_count)
        cp 3
        ret nc
        xor a
        ld (s_want),a
        inc a
        ld (v_full),a
        call build
        ld de,(t_when)
        jp queue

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
        cp 3
        jr c,.p
        xor a
.p:     ld (hl),a
        ret
packet: push de                                 ; B = 0 to 2 -> HL
        ld d,b
        ld e,K_SIZE >> 8
        mul d,e
        ld a,e
        add a,packets >> 8
        ld h,a
        ld l,0
        pop de
        ret

; ---- the view that is due goes to the screen, if the beam is where nobody sees it
flush:  ld a,(q_count)
        or a
        ret z
        ld a,(q_head)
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
        bit 7,h
        pop hl
        ret nz                                  ; not yet
        call unseen
        ret nc
        push hl
        call show
        pop hl
        ld a,(q_head)
        inc a
        cp 3
        jr c,.h
        xor a
.h:     ld (q_head),a
        ld hl,q_count
        dec (hl)
        ld hl,(c_views)
        inc hl
        ld (c_views),hl
        ld a,(s_on)
        or a
        call z,pic_on
        jp game_slots

; the packet at HL: its Copper list, patterns and sprites
show:   push hl
        nextreg 0x57,PG_COP
        nextreg 0x62,0                          ; the Copper stands still
        nextreg 0x61,0
        ld bc,K_LIST
        add hl,bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (dma_a),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (dma_n),de
        ld a,0x60
        ld bc,0x243B
        out (c),a
        inc b
        ld (dma_b),bc
        call dma
        nextreg 0x62,0xC0                       ; from the list's beginning, and again at every line 0
        pop hl
        push hl
        ld bc,K_LOADS
        add hl,bc
        ld a,(hl)
        pop hl
        push hl
        or a
        jr z,.at
        ld bc,K_LOAD
        add hl,bc
        ld b,a
        ld de,128
        ld (dma_n),de
        ld de,0x005B
        ld (dma_b),de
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
        ld (dma_a),de
        push hl
        call dma
        pop hl
        pop bc
        djnz .p
.at:    pop hl
        ld (dma_a),hl
        ld hl,640
        ld (dma_n),hl
        ld hl,0x0057
        ld (dma_b),hl
        ld bc,0x303B
        xor a
        out (c),a
dma:    ld hl,dma_set                           ; memory to a port
        ld bc,DMALEN * 256 + 0x6B
        otir
        ret
dma_set: db 0x83,0x7D
dma_a:  dw 0
dma_n:  dw 0
        db 0x54,0x02,0x68,0x02,0xAD
dma_b:  dw 0
        db 0x82,0xCF,0x87
DMALEN  EQU $ - dma_set                         ; not-address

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
pic_off: xor a
        ld (s_on),a
        nextreg 0x62,0
        nextreg 0x61,0
        nextreg 0x15,0
        ld bc,0x123B
        out (c),a
        nextreg 0x68,0
        nextreg 0x70,0
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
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
        nextreg 0x54,PG_PAL
        ld a,(v_stage)
        add a,a
        add a,a
        or 0x80                                 ; not-address: slot 4
        ld h,a
        ld l,0
        nextreg 0x43,0x10                       ; Layer 2's
        call .set
        nextreg 0x43,0x20                       ; the sprites'
        call .set
        nextreg 0x43,0
        ld hl,(s1_turn)
        jp sky_all
.set:   nextreg 0x40,0
        ld bc,2
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        dec c
        jr nz,.c
        ret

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
        ld c,18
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
        ret
sites:  dw 0x8444,0x8447,0x8453,0x8456,0x8462,0x846B,0x8471,0x8477,0x8489,0x849B,0x84A1,0x84A4,0x84BC,0x84BF,0x8401,0x873C,0x8212,0x83FC

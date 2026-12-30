; ---- the game's own sounds. Its parts run eight times as fast as in the original, so what it sends to the AY (the siren changes its pitch ten times an
; update) is kept and passed on when the original would have sent it, A_DELAY later. The noises of the beeper stop the original while they last. With
; Enhanced movement they do not: the game's own loops are worked through without waiting, T state by T state, into a list of samples that the DMA sends
; to the DAC; its random numbers, its memory and its clock go on as if it had made the noise itself.
SND_PAINTED EQU 100                             ; not-address: lines
SND_MOVES EQU 460                               ; not-address
AY_COST EQU 0                                   ; not-address: 16ths of a line: the original's own writes, less what the door takes
D_AY_AT EQU doors_at + DOORS * DOORLEN
D_NOISE_AT EQU D_AY_AT + DOORLEN
SAMPLE  EQU 188                                 ; not-address: T states of the original a sample: 18.6 kHz

ay_go:  call advance
        ld a,(g_speed)
        or a
        jr z,.slow
        ld a,(a_count)
        cp 16
        call z,ay_one
        call due
        ld hl,(a_delay)
        add hl,de
        ex de,hl
        ld a,(a_head)
        ld l,a
        ld a,(a_count)
        add a,l
        and 15
        swapnib
        ld l,a
        ld h,a_ring >> 8
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ex de,hl
        ld hl,0xA213
        ld bc,12
        ldir
        ld hl,a_count
        inc (hl)
        jr .end
.slow:  call ay_all                             ; the game's own speed: at once
        ld hl,0xA21E
        call ay_out
.end:   ld hl,0xA212                            ; the registers as the game's own routine leaves them
        ld (SV_HL),hl
        ld hl,0xBEFD
        ld (SV_BC),hl
        ld a,0xFF
        ld (g_a),a
        ld a,0xBA
        ld (SV_AF),a
        ld de,AY_COST
        call due_add
        call poll
        call clock
        ld (t_mark),hl
        ret
ay_poll: ld a,(a_count)
        or a
        ret z
        ld a,(a_head)
        swapnib
        ld l,a
        ld h,a_ring >> 8
        ld e,(hl)
        inc l
        ld d,(hl)
        call clock
        or a
        sbc hl,de
        bit 7,h
        ret nz
        call ay_one
        jr ay_poll
ay_all: ld a,(a_count)
        or a
        ret z
        call ay_one
        jr ay_all
ay_one: ld hl,a_count
        dec (hl)
        ld hl,a_head
        ld a,(hl)
        inc (hl)
        res 4,(hl)
        swapnib
        add a,13
        ld l,a
        ld h,a_ring >> 8
ay_out: ld a,11                                 ; HL = the last of the twelve
        ld c,0xFD
.r:     ld b,0xFF
        out (c),a
        ld b,0xBF
        outd
        dec a
        jp p,.r
        ret

; ---- the DAC: from its middle, where it stands after a reset, down to 0, as the beeper: nobody hears that
sound_start: call n_ready
        ld bc,0x243B
        ld a,8
        out (c),a
        inc b
        in a,(c)
        or 8
        nextreg 8,a
        ld a,0x80
.d:     out (0xDF),a
        ld b,0
.w:     djnz .w
        dec a
        jr nz,.d
        out (0xDF),a
        ret

noise_poll: ld de,(n_time)
        call clock
        or a
        sbc hl,de
        bit 7,h
        ret nz
        xor a
        ld (n_on),a
        ld hl,(n_len)
        ld (.n),hl
        ld hl,.set
        ld bc,.end - .set << 8 | 0x6B
        otir
        ret
.set:   db 0x83,0x7D
        dw NZ_BUF
.n:     dw 0
        db 0x54,0x02,0x68,0x22,47,0xCD
        dw 0x00DF
        db 0x82,0xCF,0x87
.end:

; ---- a noise. The game was about to jump to one of its five routines: A = the address' low byte, D and E its numbers. While it is worked through:
; IX = the next sample, HL = T states of this sample so far, B = those of them that were high, C = what a sample full of them is / 188 * 256
NZ_LEVEL EQU 160                                ; not-address: how loud: what the DAC gets for EAR and MIC, 640 in the core's mixer, where a step of the DAC is 4. 255 at most
LOUD    EQU (NZ_LEVEL * 256 + SAMPLE / 2) / SAMPLE            ; not-address
SOFT    EQU LOUD * 4 / 5                        ; not-address: EAR alone: 512
noise_go: call advance
        call due
        ld hl,(a_delay)
        add hl,de
        ld (n_time),hl
        xor a
        ld (n_on),a
        ld a,(g_a)
        cp 0x0F                                 ; 0x8A0F: every second time only
        jr nz,.any
        ld a,(0x8A10)
        xor 1
        ld (0x8A10),a
        jr z,.make
        ld (g_a),a
        xor a
        ld (SV_AF),a
        ld hl,0x8A0F
        ld (SV_HL),hl
        jr .out
.any:   cp 0x17
        jr nz,.known
        ld hl,(SV_DE)
        ld de,0x0478
        or a
        sbc hl,de
        jr nz,.make
        call n_skid
        jr .on
.known: call n_find
        jr c,.on
.make:  call n_make
.on:    call due_add
        ld a,1
        ld (n_on),a
.out:   call poll
        call clock
        ld (t_mark),hl
        ret

; works a noise through -> its samples in NZ_BUF, N_LEN of them, DE = what it took, 16ths of a line, the game's registers and memory
n_make: ld ix,NZ_BUF
        ld hl,(SV_DE)
        ld a,h
        ld (n_d),a
        ld a,l
        ld (n_e),a
        ld hl,0
        ld bc,LOUD
        ld a,(g_a)
        cp 0x60
        jp z,n_play
        cp 0xD9
        jp z,n_steps
        cp 0x36
        jp z,n_sweep

; 0x8A17: for every D down to 1, E times: a click of 13 D + 14 T states, or none
n_rand: ld a,(n_d)
        push hl
        ld d,a
        ld e,13
        mul d,e
        ld hl,14
        add hl,de
        ld (n_h),hl
        neg                                     ; before it 185 + 13 (24 - D), and 256 where that is 0
        add a,24
        ld d,a
        ld e,13
        mul d,e
        ld hl,185
        add hl,de
        or a
        jr nz,.d1
        ld a,13
        add a,h
        ld h,a
.d1:    ld (n_q),hl
        pop hl
        ld de,4
        call n_lo
        ld a,(n_e)
        ld (n_i),a
.i:     exx
        ld hl,0x9618                            ; the game's random numbers
        ld a,(hl)
        sub 0x8D
        ld (hl),a
        inc hl
        inc (hl)
        inc (hl)
        inc (hl)
        add a,(hl)
        inc hl
        rrca
        rrc (hl)
        add a,(hl)
        ld (hl),a
        exx
        and 0x10
        jr nz,.click
        ld de,178
        call n_lo
        jr .n
.click: ld (SV_BC + 1),a                        ; (not 0: there was one)
        ld de,(n_q)
        call n_lo
        ld de,(n_h)
        call n_hi
        ld de,16
        call n_lo
.n:     ld a,(n_i)
        dec a
        ld (n_i),a
        jr z,.o
        and 15
        call z,poll
        jr .i
.o:     ld de,11
        call n_lo
        call poll
        ld a,(n_d)
        dec a
        ld (n_d),a
        jp nz,n_rand
        ld (SV_DE + 1),a
        ld de,0x961A
        ld (SV_HL),de
        ld a,(SV_BC + 1)
        cp 0x10
        jr nz,.b                                ; (0xBE as it came: no click)
        xor a
.b:     ld d,a
        ld e,0
        ld (SV_BC),de
        jp n_end0

; 0x8A36: clicks of 13 C + 14 T states, C from 20 to 1, five of each, 16 E T states apart (the first one 16 D)
n_sweep: ld a,20
        ld (n_i),a
.c:     ld a,5
        ld (n_j),a
        push hl
        ld a,(n_i)
        ld d,a
        ld e,13
        mul d,e
        ld hl,14
        add hl,de
        ld (n_h),hl
        pop hl
.h:     push hl
        ld a,(n_d)                              ; 16 D - 5 + 4 + 7 + 4 + 4 + 13 (24 - C) - 5 + 7 + 11
        ld d,a
        ld e,16
        mul d,e
        ld hl,27
        add hl,de
        ld a,(n_i)
        neg
        add a,24
        ld d,a
        ld e,13
        mul d,e
        add hl,de
        ex de,hl
        pop hl
        call n_lo
        ld a,(n_e)
        ld (n_d),a
        ld de,(n_h)
        call n_hi
        ld de,16
        call n_lo
        call poll
        ld a,(n_j)
        dec a
        ld (n_j),a
        jr nz,.h
        ld de,15
        call n_lo
        ld a,(n_i)
        dec a
        ld (n_i),a
        jr nz,.c
        ld a,(n_e)
        ld (SV_DE + 1),a
        ld de,0
        ld (SV_BC),de
        ld de,0x0505
        ld (SV_HL),de
        jr n_end0

; 0x89D9: 32 lengths, high and low by turns, 23 + 16 D T states each
n_steps: ld c,SOFT
        push hl
        ld a,(n_d)
        ld d,a
        ld e,16
        mul d,e
        ld hl,23
        add hl,de
        ld (n_q),hl
        pop hl
        ld a,32
        ld (n_i),a
        ld de,0x89EF
.g:     ld a,(de)
        inc de
        push de
        ld (n_j),a
.l:     ld de,(n_q)                             ; (one by one: the longest of them all is more than 16 bits)
        ld a,(n_i)
        call n_lev
        ld a,(n_j)
        dec a
        ld (n_j),a
        jr nz,.l
        ld de,31
        ld a,(n_i)
        call n_lev
        call poll
        pop de
        ld a,(n_i)
        dec a
        ld (n_i),a
        jr nz,.g
        ld (SV_BC),a
        ld (SV_BC + 1),a
        ld (SV_DE),a
        ld de,0x8A0F
        ld (SV_HL),de
n_end0: xor a
        ld (g_a),a
        ld a,0x42
        ld (SV_AF),a
        jr n_end

; 0x8960: 93 bytes, D bits of each, high and low; the bytes turn, and stay turned
n_play: ld c,SOFT
        ld de,0x897C
        ld a,93
        ld (n_i),a
        xor a
        ld (n_k),a                              ; the level so far
.y:     push de
        ld de,19
        ld a,(n_k)
        call n_lev
        pop de
        ld a,(n_d)
        ld (n_j),a
.b:     push de
        ld a,(de)
        rlca
        ld (de),a
        ld de,42                                ; until the OUT is done: 42, or 45 for a low one
        jr c,.b1
        ld e,45
.b1:    ld a,(n_k)
        call n_lev
        pop de
        push de
        ld a,(de)                               ; the bit is where it went to
        ld (n_k),a
        ld de,36
        call n_lev
        pop de
        ld a,(n_j)
        dec a
        ld (n_j),a
        jr nz,.b
        inc de
        call poll
        ld a,(n_i)
        dec a
        ld (n_i),a
        jr nz,.y
        ld (SV_BC),a
        ld (SV_BC + 1),a
        ld (SV_HL),de
        ld a,(n_k)
        and 1
        push af
        ld e,a
        ld a,0x42
        or e
        ld (SV_AF),a
        pop af
        swapnib
        ld (g_a),a

; the end: when it is over the DAC stays at 0. What it took is added to the original's time: N * 188 + HL T states, * 16 / 228
n_end:  push hl
        call n_put
        ld (ix+0),0
        inc ix
        push ix
        pop hl
        ld de,-NZ_BUF
        add hl,de
        ld (n_len),hl
        dec hl
        dec hl                                  ; whole samples
        ld b,h                                  ; * 13 + * 49 / 256
        ld c,l
        ld d,l
        ld e,13
        mul d,e
        ld a,b
        push de
        ld d,a
        ld e,13
        mul d,e
        ld a,e
        pop de
        add a,d
        ld d,a
        push de
        ld a,49
        ld d,c
        ld e,a
        mul d,e
        ld l,d
        ld h,0
        ld d,b
        ld e,a
        mul d,e
        add hl,de
        pop de
        add hl,de
        pop de                                  ; + * 18 / 256
        ld d,18
        mul d,e
        ld a,d
        add hl,a
        ex de,hl
        ret

; ---- what sounds every fourth update or so: 0x8A17 with D = 4 and E = 120, tyres and gravel. 480 times a click, 527 T states, or none, 178. Its
; samples are the same noise with every click in one of them. The game's random numbers live in B, C and D for so long
n_skid: ld hl,(0x9618)
        ld b,l
        ld c,h
        ld a,(0x961A)
        ld d,a
        ld hl,NZ_BUF
        exx
        ld hl,0                                 ; the clicks
        ld de,4 << 8 | (13 * 4 + 14) * LOUD / 256 ; D = 4 rows, E = a click's sample
        exx
        ld ixl,0                                ; the place between the samples
.row:   ld ixh,120
        exx
        ld a,e
        exx
        ld (.v + 1),a
.i:     ld a,c
        add a,3
        ld c,a
        ld a,b
        sub 0x8D
        ld b,a
        add a,c
        rrca
        rrc d
        add a,d
        ld d,a
        and 0x10
        jr nz,.click
        ld (hl),a                               ; 178 / 188 of a sample
        ld a,ixl
        add a,242
        ld ixl,a
        jr nc,.n
        inc hl
.n:     dec ixh
        jr nz,.i
        call poll
        exx
        ld a,e
        sub 13 * LOUD / 256
        ld e,a
        dec d
        exx
        jr nz,.row
        ld (hl),0
        ld a,b
        ld (0x9618),a
        ld a,c
        ld (0x9619),a
        ld a,d
        ld (0x961A),a
        ld de,1 - NZ_BUF
        add hl,de
        ld (n_len),hl
        ld hl,0                                 ; the game's registers
        ld (SV_BC),hl
        ld l,120
        ld (SV_DE),hl
        ld hl,0x961A
        ld (SV_HL),hl
        xor a
        ld (g_a),a
        ld a,0x42
        ld (SV_AF),a
        exx
        push hl
        exx
        pop bc                                  ; its time: 480 * 178 + 349 a click, and 4 * 15: 6004 and 24.49 of them
        ld hl,6004
        ld a,b
        or a
        jr z,.t
        ld hl,6004 + 24 * 256 + 126
.t:     ld d,c
        ld e,24
        mul d,e
        add hl,de
        ld d,c
        ld e,126
        mul d,e
        ld a,d
        add hl,a
        ex de,hl
        ret
.click: ld (hl),0                               ; 527 / 188, high near the end
        inc hl
        ld (hl),0
        ld a,ixl
        add a,206
        ld ixl,a
        jr nc,.v
        inc hl
.v:     ld (hl),0
        inc hl
        exx
        inc hl
        exx
        jr .n

; DE more T states, high if A's bit 0 is set, else low
n_lev:  rrca
        jr c,n_hi
n_lo:   add hl,de
        ld a,h
        or a
        jr nz,.e
        ld a,l
        cp SAMPLE
        ret c
.e:     call n_put
        ld de,-SAMPLE
        add hl,de
.z:     add hl,de                               ; whole samples of nothing
        jr nc,.r
        ld (ix+0),0
        inc ix
        jr .z
.r:     sbc hl,de
        ret
n_hi:   ld a,SAMPLE                             ; H is 0
        sub l
        inc d
        dec d
        jr nz,.full
        cp e
        jr z,.full
        jr c,.full
        ld a,b                                  ; less than what is left of the sample
        add a,e
        ld b,a
        add hl,de
        ret
.full:  ld h,a
        add a,b
        ld b,a
        ld a,e
        sub h
        ld e,a
        jr nc,.f1
        dec d
.f1:    push de
        call n_put
        ld d,SAMPLE
        ld e,c
        mul d,e
        ld a,d
        pop hl
        ld de,-SAMPLE
.z:     add hl,de                               ; whole samples of it
        jr nc,.r
        ld (ix+0),a
        inc ix
        jr .z
.r:     sbc hl,de
        ld b,l
        ret
; a sample is done
n_put:  ld d,b
        ld e,c
        mul d,e
        ld (ix+0),d
        inc ix
        ld b,0
        ret

; ---- the noises that are the same every time are made at the start. 0x8960 turns its bytes by D bits: eight are none, twelve are four, so there are
; two of each. PG_NOISE: eight times which it is, the game's registers after it, its length, its time and where it lies; then the samples
NZ_ALL  EQU 8                                   ; not-address
n_ready: ld hl,.which
        ld iy,0xE000                            ; not-address: slot 7
        ld de,0xE000 + 16 * NZ_ALL              ; not-address
        ld b,NZ_ALL
.n:     push bc
        push de
        ld a,(hl)
        ld (g_a),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (SV_DE),de
        push hl
        call n_key
        push de
        call n_make
        ld (.due + 1),de
        nextreg 0x57,PG_NOISE
        pop de
        ld (iy+0),e
        ld (iy+1),d
        push iy
        pop de
        inc e
        inc e
        ld hl,SV_HL
        ld bc,7                                 ; HL, DE, BC, F
        ldir
        ld a,(g_a)
        ld (de),a
        inc e
        ld hl,n_len
        ldi
        ldi
.due:   ld hl,0
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        inc e
        ex de,hl
        pop bc                                  ; the list
        pop de                                  ; the place
        ld (hl),e
        inc l
        ld (hl),d
        push bc
        ld hl,NZ_BUF
        ld bc,(n_len)
        ldir
        pop hl
        nextreg 0x57,1
        ld bc,16
        add iy,bc
        pop bc
        djnz .n
        ret
.which: db 0x60,0,8, 0x60,0,12, 0x60,0,8, 0x60,0,12, 0xD9,0,8, 0xD9,0,3, 0x36,120,120, 0x36,200,200
; which noise it is -> DE
n_key:  ld de,(SV_DE)                           ; D
        ld a,(g_a)
        ld e,a
        cp 0x60
        ret nz
        ld a,(0x8980)                           ; 0x0F, or 0xF0 when the bytes are turned
        rlca
        ld a,e
        adc a,0
        ld e,a
        ret
; is it one of them? C: yes, all is as after N_MAKE
n_find: call n_key
        nextreg 0x57,PG_NOISE
        ld hl,0xE000                            ; not-address
        ld bc,NZ_ALL << 8 | 15
.f:     ld a,(hl)
        inc l
        cp e
        jr nz,.no
        ld a,(hl)
        cp d
        jr z,.yes
.no:    ld a,l
        add a,c
        ld l,a
        djnz .f
        nextreg 0x57,1
        or a
        ret
.yes:   push de
        inc l
        ld de,SV_HL
        ld bc,7
        ldir
        ld a,(hl)
        ld (g_a),a
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld (n_len),bc
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        push de
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld de,NZ_BUF
        ldir
        nextreg 0x57,1
        pop de
        pop hl
        ld a,l
        and 0xFE
        cp 0x60
        jr nz,.done
        ld a,h
        cp 12
        jr nz,.done
        ld hl,0x897C
        ld b,93
.t:     ld a,(hl)
        swapnib
        ld (hl),a
        inc hl
        djnz .t
.done:  scf
        ret

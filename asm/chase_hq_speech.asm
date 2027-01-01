; Chase H.Q., "Arcade speech": page PG_SPK, slot 7 while something here runs. The phrases lie in pages PG_SAY on, 4 bits a sample, two in a byte, the
; high one first, 18.6 kHz (nexclash/chase_hq_speech.py makes them; the pack brings them). The DMA goes round and round through 4096 samples at
; RING and sends them to the DAC; here they are written, up to AHEAD of those that are heard. The game's noises are added to them: with a voice there is
; no DMA left for them alone. The DAC rests in its middle.
RING    EQU 0x3000                              ; not-address: slot 1, PG_HOOK: to 0x3FFF
AHEAD   EQU 2800                                ; not-address: 150 ms: the game leaves no longer hole between two POLLs
SOON    EQU 64                                  ; not-address: what is written this far ahead is not heard before it is there
SV_NZ   EQU NZ_BUF + 0x2000                     ; not-address: the noise that was made, in this page at slot 7
; the phrases, by their numbers in the table at PG_SAY's beginning: page, place at slot 6, bytes, a byte free
Y_NANCY EQU 0                                   ; not-address
Y_ROGER EQU 1                                   ; not-address: five answers, one a stage
Y_GO    EQU 6                                   ; not-address: five, as the car pulls away
Y_SIGHT EQU 11                                  ; not-address: the wanted car is seen,
Y_REPLY EQU 12                                  ; not-address: and five things to say to that
Y_TURBO EQU 17                                  ; not-address: two
Y_GOTHIM EQU 19                                 ; not-address
Y_TIMEUP EQU 20                                 ; not-address: the time is up, and there is a credit
Y_MORE  EQU 21                                  ; not-address: it is used
Y_WRONG EQU 22                                  ; not-address: it is over,
Y_CLOSE EQU 23                                  ; not-address: and the wanted car had been hit
Y_HIT   EQU 24                                  ; not-address: three
Y_CRASH EQU 27                                  ; not-address: two
Y_ALL   EQU 29                                  ; not-address
        ORG 0xE000                              ; not-address: slot 7
        jp say_fill
        jp say_event
        jp say_hush
        jp say_once
; the DMA stops where it is, and goes on with the next SAY_FILL
        ld a,0x83
        ld (y_off),a
        out (0x6B),a
        ret

; ---- once: the ring full of silence, and the DMA goes
say_once: call silence
        ld hl,.set
        ld bc,.end - .set << 8 | 0x6B
        otir
        ret
.set:   db 0x83,0x7D
        dw RING,0x1000
        db 0x54,0x02,0x68,0x22,47,0xCD
        dw 0x00DF
        db 0xA2,0xCF,0x87                       ; and again, for ever
.end:
silence: ld hl,RING
        ld de,RING + 1
        ld bc,0x0FFF
        ld (hl),128
        ldir
        ld hl,RING
        ld (y_sf),hl
        ld hl,0
        ld (y_quiet),hl
        ld (y_nl),hl
        xor a
        ld (y_id),a
        ld (y_q),a
        ld (y_q2),a
        ret
; ---- all of it stops at once
say_hush: ld a,(y_id)
        ld hl,y_q
        or (hl)
        ld hl,(y_nl)
        or h
        or l
        ret z
        jr silence

; -> DE = the sample that goes out next, its address
heard:  ld bc,0x006B
        ld a,0xBB
        out (c),a
        ld a,0x06                               ; its counter
        out (c),a
        ld a,0xA7
        out (c),a
        in l,(c)
        in h,(c)
        in e,(c)
        in d,(c)
        ld a,h
        cp d
        jr z,.ok
        bit 7,e                                 ; it went on between the two bytes
        jr z,.ok
        ex de,hl
.ok:    ld a,d
        and 0x0F
        or RING >> 8
        ld d,a
        ret

; ---- every 5 ms or so
say_fill: ld a,(y_off)
        or a
        jr z,.goes
        xor a
        ld (y_off),a
        ld a,0x87
        out (0x6B),a
.goes:  push ix
        exx
        push bc
        push de
        push hl
        exx
        ld a,0xFD                               ; G and H together open the menu in play: the voice stops
        in a,(0xFE)
        ld e,a
        ld a,0xBF
        in a,(0xFE)
        or e
        and 0x10
        call z,say_hush
        call heard
        ld (y_p),de
        push de
        call clock
        ld (y_pt),hl
        pop de
        ld hl,(y_sf)
        or a
        sbc hl,de
        ld a,h
        and 0x0F
        ld h,a                                  ; so many are still to be heard
        ld de,AHEAD + 1
        or a
        sbc hl,de
        jr nc,.late
        add hl,de
        ; a phrase that begins in silence begins at once
        ld a,(y_id)
        or a
        jr nz,.len
        ld a,(y_q)
        or a
        jr z,.len
        ld de,(y_quiet)
        ld a,d
        or e
        jr nz,.len
        ld de,(y_gap)
        ld a,d
        or e
        jr nz,.len
.late:  ld hl,0
        ld (y_nl),hl
        ld hl,(y_p)
        ld de,SOON + 1
        add hl,de
        res 0,l
        call ring
        ld (y_sf),hl
        ld hl,SOON
.len:   ex de,hl
        ld hl,AHEAD
        or a
        sbc hl,de
        res 0,l
        ; HL = so many to write
.more:  ld a,h
        or l
        jp z,.noise
        ld (y_n),hl
        ld a,(y_id)
        or a
        jr nz,.voice
        ld a,(y_q)
        or a
        jr z,.idle
        ld de,(y_gap)
        ld a,d
        or e
        jr nz,.gap
        call begin
        jr .voice
; nothing to say: silence, once round
.idle:  ld de,(y_quiet)
        ld a,d
        or e
        jr nz,.gap1
        ld de,(y_sf)                            ; it is there already
        add hl,de
        call ring
        ld (y_sf),hl
        jp .noise
.gap1:  ld bc,y_quiet
        jr .still
.gap:   ld bc,y_gap
.still: call least                              ; HL = the lesser of what is to be written and of DE, not beyond the ring's end
        ld a,(bc)                               ; the counter less so many
        sub l
        ld (bc),a
        inc bc
        ld a,(bc)
        sbc a,h
        ld (bc),a
        push hl
        ld b,h
        ld c,l
        ld hl,(y_sf)
        ld (hl),128
        ld d,h
        ld e,l
        inc de
        dec bc
        ld a,b
        or c
        jr z,.one
        ldir
.one:   pop bc
.wrote: ld hl,(y_sf)
        add hl,bc
        call ring
        ld (y_sf),hl
        ld hl,(y_n)
        or a
        sbc hl,bc
        jr .more
; the phrase goes on: at most 256 bytes at once
.voice: ld hl,0x1000
        ld (y_quiet),hl
        ld hl,(y_n)
        ld de,512
        call least
        srl h
        rr l                                    ; HL = bytes
        ld de,(y_left)
        call lesser
        ex de,hl
        ld hl,0xE000                            ; not-address: slot 6's end
        ld bc,(y_at)
        or a
        sbc hl,bc
        call lesser
        push hl
        ld a,(y_page)
        nextreg 0x56,a
        ld a,l
        ld ixl,a                                ; 0: 256
        exx
        ld hl,(y_at)
        exx
        ld de,(y_sf)
        ld bc,(y_step)                          ; C = the step, B = the last sample
        ld h,adpcm >> 8
.d:     exx
        ld a,(hl)
        inc hl
        exx
        ld ixh,a
        swapnib
        and 15
        or c
        ld l,a
        ld a,b
        add a,(hl)
        ld b,a
        inc h
        ld c,(hl)
        dec h
        ld (de),a
        inc de
        ld a,ixh
        and 15
        or c
        ld l,a
        ld a,b
        add a,(hl)
        ld b,a
        inc h
        ld c,(hl)
        dec h
        ld (de),a
        inc de
        dec ixl
        jp nz,.d
        ld (y_step),bc
        exx
        ld a,h
        cp 0xE0                                 ; not-address: the next page
        jr nz,.same
        ld hl,y_page
        inc (hl)
        ld hl,0xC000                            ; not-address: slot 6
.same:  ld (y_at),hl
        exx
        pop bc                                  ; bytes
        ld hl,(y_left)
        or a
        sbc hl,bc
        ld (y_left),hl
        jr nz,.go
        xor a                                   ; its end
        ld (y_id),a
        ld hl,GAP
        ld (y_gap),hl
        ld hl,y_q2                              ; the answer, if nothing else has come up
        ld e,(hl)
        ld (hl),a
        ld a,(y_q)
        or a
        jr nz,.go
        ld a,e
        ld (y_q),a
.go:    sla c
        rl b
        jp .wrote

; ---- the noises. One that lies ready begins when its time has come, near enough
.noise: ld a,(n_on)
        or a
        jr z,.mix
        xor a
        ld (n_on),a
        ld hl,(n_len)
        ld (y_nl),hl
        ld hl,SV_NZ
        ld (y_na),hl
        ld de,(y_pt)
        ld hl,(n_time)
        or a
        sbc hl,de
        bit 7,h
        jr z,.n1
        ld hl,0
.n1:    ld a,h                                  ; no further than AHEAD
        cp 6
        jr c,.n2
        ld hl,1536
.n2:    ld a,l                                  ; a line is 1.213 samples: + 54 / 256
        ld d,h
        ld e,54
        mul d,e
        add hl,de
        ld d,a
        ld e,54
        mul d,e
        ld a,d
        add hl,a
        add hl,SOON
        ld de,(y_p)
        add hl,de
        call ring
        ld (y_nf),hl
.mix:   ld hl,(y_nl)
        ld a,h
        or l
        jr z,.end
        ld de,(y_nf)
        ld hl,(y_sf)
        or a
        sbc hl,de
        ld a,h
        and 0x0F
        ld h,a
        or l
        jr z,.end
        ld de,(y_nl)
        call lesser
        ld b,h
        ld c,l                                  ; BC = so many
        ld hl,(y_nl)
        or a
        sbc hl,bc
        ld (y_nl),hl
        ld hl,0x1000
        ld (y_quiet),hl
        ld hl,(y_na)
        ld de,(y_nf)
.m:     ld a,(de)
        add a,(hl)
        jr nc,.m1
        ld a,255
.m1:    ld (de),a
        inc hl
        inc de
        bit 6,d                                 ; the ring's end
        jr z,.m2
        ld de,RING
.m2:    dec bc
        ld a,b
        or c
        jr nz,.m
        ld (y_na),hl
        ld (y_nf),de
.end:   exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        ret

; HL within the ring
ring:   ld a,h
        and 0x0F
        or RING >> 8
        ld h,a
        ret
; HL = the least of HL, DE and what is left until the ring's end. BC kept
least:  call lesser
        push hl
        ld de,(y_sf)
        ld hl,RING + 0x1000
        or a
        sbc hl,de
        pop de
; HL = the lesser of HL and DE. BC, DE kept
lesser: or a
        sbc hl,de
        jr nc,.de
        add hl,de
        ret
.de:    ld h,d
        ld l,e
        ret

; ---- phrase Y_Q - 1 begins
GAP     EQU 3700                                ; not-address: a fifth of a second between two of them
begin:  ld a,(y_q)
        ld (y_id),a
        dec a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0xC0                               ; not-address: slot 6
        nextreg 0x56,PG_SAY
        ld a,(hl)
        ld (y_page),a
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld (y_at),de
        ld e,(hl)
        inc l
        ld d,(hl)
        ld (y_left),de
        xor a
        ld (y_q),a
        ld hl,0x8000                            ; not-address: the DAC's middle, the smallest step
        ld (y_step),hl
        ret
; ---- A = a phrase that is to be said: at once, or after the one that is on. SAY_FREE: only when nobody speaks, NZ: somebody does
say_free: ld e,a
        ld a,(y_id)
        ld hl,y_q
        or (hl)
        ret nz
        ld a,e
        call say
        xor a
        ret
say:    inc a
        ld (y_q),a
        ld a,(y_id)
        or a
        ret nz
        ld h,a
        ld l,a
        ld (y_gap),hl
        ret

; ---- what the game is at. C = 0: an update; 1: the monitor before a stage; 2: it would say one of its own samples, (G_A) which; 3: the player's car
; has hit something
say_event: ld a,c
        dec a
        jp z,.monitor
        dec a
        jp z,.own
        dec a
        jp z,.crash
        ld a,(v_none)                           ; it drives by itself
        or a
        ret nz
        ld (e_mon),a
        ; the turbo
        ld a,(G_BURN)
        ld hl,e_burn
        call edge
        jr z,.t
        ld a,2
        call turn
        add a,Y_TURBO
        call say_free
.t:     ; the wanted car is there
        ld a,(G_HUNT)
        ld hl,e_hunt
        call edge
        jr z,.s
        ld a,Y_SIGHT
        call say_free
        jr nz,.s
        ld a,(G_STAGE)
        call five
        add a,Y_REPLY + 1
        ld (y_q2),a
.s:     ; it is hit, badly enough to be seen
        ld a,(G_LEVEL)
        ld hl,e_level
        cp (hl)
        ld (hl),a
        jr z,.h
        jr c,.h
        ld a,3
        call turn
        add a,Y_HIT
        call say_free
.h:     ; it is caught
        ld a,(G_OVER)
        cp 2
        sbc a,a
        inc a
        ld hl,e_over
        call edge
        call nz,.caught
        ; the credit was not used
        ld a,(G_LATE)
        ld (e_was),a
        cp 4
        ld a,0
        jr nz,.l
        inc a
.l:     ld hl,e_late
        call edge
        ret z
.last:  ld a,(G_LEVEL)
        or a
        ld a,Y_WRONG
        jp z,say
        ld a,Y_CLOSE
        jp say
.caught: ld a,Y_GOTHIM
        jp say
.crash: ld a,(v_none)
        or a
        ret nz
        ld a,2
        call turn
        add a,Y_CRASH
        jp say_free
.monitor: ld hl,e_mon
        ld a,1
        call edge
        ret z
        ld a,Y_NANCY
        call say
        ld a,(G_STAGE)                          ; and the answer
        call five
        add a,Y_ROGER + 1
        ld (y_q2),a
        ret
.own:   ld a,(g_a)
        cp 4
        jr c,.start
        jr nz,.used
        ld a,(0xA13D)                           ; credits
        or a
        jr z,.last
        ld a,Y_TIMEUP
        jp say
.used:  ld a,(e_was)                            ; on the title it is the game's beginning: Nancy comes next
        cp 3
        ret nz
        ld a,Y_MORE
        jp say
.start: ld a,(G_STAGE)
        call five
        add a,Y_GO
        jp say
; one of A of them, by turns -> 0 to A - 1
turn:   ld hl,e_turn
        inc (hl)
        ld e,a
        ld a,(hl)
.m:     sub e
        jr nc,.m
        add a,e
        ret
; a stage, 1 to 5 -> 0 to 4
five:   dec a
        cp 5
        ret c
        xor a
        ret
; A now, (HL) before: NZ when it has come up from 0
edge:   ld e,(hl)
        ld (hl),a
        or a
        ret z
        ld a,e
        or a
        ld a,1
        jr z,.up
        xor a
.up:    or a
        ret
; ---- 16 steps of 16 differences each, 3 bits and the sign; 256 behind them the step that follows, times 16
        ALIGN 256
adpcm:  INCLUDE "chase_hq_speech_steps.asm"
speech_end:
        ASSERT speech_end <= SV_NZ

; Chase H.Q. painted: what is done once, at the end of the start-up. It lies in the page of doors behind them, at slot 1, where the DMA's samples are
; in play: nothing of it is needed any more by then.
        ORG 0x2800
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
        ld a,(g_paint)
        or a
        jr z,.nomap
        nextreg 0x57,PG_MAP
        ld hl,0xE000                            ; not-address: slot 7
        ld de,0xE001                            ; not-address
        ld bc,0x1FFF
        ld (hl),0xFF
        ldir
        call text_new
.nomap:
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
        ld a,(g_moves)
        ld hl,g_music
        or (hl)
        inc hl
        inc hl
        or (hl)
        ld hl,SND_PAINTED
        jr z,.t6                                ; else a tune or a voice would stop with every noise, too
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
        ld hl,SND_PAINTED
        ld a,(g_moves)
        or a
        jr z,.t6
        ld hl,SND_MOVES
.t6:    ld (a_delay),hl
        ld hl,D_SAY_AT
        ld (0x83C8),hl
        ld hl,D_PAUSE_AT
        ld (0x88BD),hl
        ld hl,D_AY_AT
        ld (0x8097),hl
        ld a,0xC3
        ld (0x8096),a
        call sound_start
        ld a,(g_say)
        or a
        jr z,.t8
        ld hl,say_no                            ; the game's own samples stay out
        ld (say_to + 1),hl
.t8:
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
        call mus_init
        ld a,(g_paint)
        or a
        ld a,1
        call nz,stage                           ; colours for the panel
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
pages_at: dw 0xC59F,P_TITLE_AT, 0xC0ED,P_NAMES_AT, 0xFBA3,P_KEYS_AT, 0xC60C,P_LOGO_AT, 0xF7C1,P_IRQ_AT, 0xBDBE,P_IRQ_AT
sites:  dw 0x8444,0x8447,0x8453,0x8456,0x8462,0x846B,0x8471,0x8477,0x8489,0x849B,0x84A1,0x84A4,0x84BC,0x84BF,0x8401,0x873C,0x8212,0x83FC
        dw 0x8228,0x827F,0x8772,0x8799,0x85A8,0x85B7

; ---- the DAC: from its middle, where it stands after a reset, down to 0, as the beeper: nobody hears that
sound_start: nextreg 0x56,PG_SPK              ; this code lies where they are made otherwise
        call n_ready
        nextreg 0x56,0
        ld a,(g_say)
        or a
        ld a,PG_HOOK
        jr z,.p
        ld a,PG_SPK
.p:     ld (p_noise),a
        ld bc,0x243B
        ld a,8
        out (c),a
        inc b
        in a,(c)
        or 8
        nextreg 8,a
        ld a,(g_say)
        or a
        ld hl,say_x.once
        jp nz,say_x
        ld a,0x80
.d:     out (0xDF),a
        ld bc,16                                ; a quarter of a second
.w:     djnz .w
        dec c
        jr nz,.w
        dec a
        jr nz,.d
        out (0xDF),a
        ret

; ---- the noises that are the same every time are made at the start. 0x8960 turns its bytes by D bits: eight are none, twelve are four, so there are
; two of each. PG_NOISE: eight times which it is, the game's registers after it, its length, its time and where it lies; then the samples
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

; once
mus_init: ld a,(g_music)
        or a
        ret z
        ld a,0xC9                               ; the menu's player ends before it writes to the AY
        ld (0xECCF),a
        xor a                                   ; and its drums' level is 0, here and at the game's end, which lies in bank 7
        ld (0xF8D0),a
        ld (0xFA5B),a
        nextreg 0x56,15
        ld (0xD8D3),a                           ; not-address: 0x74D3
        ld (0xDA14),a                           ; not-address: 0x7614
        nextreg 0x56,0
        ld bc,0x243B
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; (bit 7 would open port 0x7FFD)
        or 2                                    ; three AYs
        nextreg 8,a
        dec b
        ld a,9
        out (c),a
        inc b
        in a,(c)
        or 0x40                                 ; the second one in the middle
        nextreg 9,a
        call clock
        ld (m_next),hl
        jp mus_quiet

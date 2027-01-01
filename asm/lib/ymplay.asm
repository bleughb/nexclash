; Shared hook library: a tune of nexclash/ymtune.py (seven packed streams a part) on the Next's second AY, a frame a call.
; For NEW engines whose menu offers another version's music. First user: asm/pang_music.asm. Tested by nexclash/ymtune.py selfcheck() and its game's checks.
;
; INCLUDE it in a page of the build's own that is at slot 0 while it runs (interrupts off, a stack of its own). Before the INCLUDE:
;   YP_RINGA, YP_RINGB  EQU: two 8K pages that nothing else uses while a tune plays: the streams' last 2K each. At slots 2 and 3
;   YP_TUNES            the label of the records' addresses, a word a tune, tune 1 first. A record: 1 byte: the part that follows the last
;                       one (0 the first), 0xFF: none: silence; then 23 bytes a part: its frames, then page and address (at slot 1) of each stream
; May be given (DEFINE), for a page with little room or for two chips (the library once in a MODULE for each, then YP_TUNES is the module's own):
;   YP_1K               the streams' last 1K each instead of 2K (ymtune.lz_encode(data, 1023)): two chips' rings are 14K then, and YP_RING is where the
;                       first of the seven lies, a high byte (4 a stream); YP_RINGA and YP_RINGB are not asked for
;   YP_CHIP             which chip: 0xFE the second one (if not given), 0xFD the third
;   YP_FAST             a frame in less than half the time, for some 400 bytes more: most of a tune's bytes are copies that go on, and each stream has code of its own
;                       for them. The same bytes come out. A ring then begins at a page that its pages divide: as above it does
; Its caller maps YP_RINGA and YP_RINGB before yp_frame and gives slots 1, 2 and 3 back afterwards.
;
;   yp_start    A = a tune, from its first frame
;   yp_stop     nothing plays: the next frames are silence
;   yp_frame    the next frame -> yp_regs, the AY's registers 0 to 10. A caller may change them (a fade)
;   yp_write    yp_regs -> the second AY; the first one is selected again
;   yp_silent   the second AY's volumes 0; what plays stands still
; All of them lose A, F, BC, DE, HL, yp_start and yp_frame IX too. NR 0x08 bit 1 (three AYs) is the caller's to set.
YP_NONE EQU 0xFF
YP_LZ   EQU 2                                   ; not-address: a copy's least length
yp_left: DW 0                                   ; frames to its part's end: 0 nothing plays
yp_rec: DW 0                                    ; its record
yp_per: DW 0, 0, 0
yp_regs: DS 11                                  ; the second AY's registers 0 to 10
yp_fb:  DS 10                                   ; a frame's bytes: three periods' steps, volume and mixer of three channels, the noise
yp_nb:  DB 2, 2, 2, 1, 1, 1, 1                  ; bytes a frame of each stream
        IFDEF YP_1K
yp_rb:  DB YP_RING, YP_RING + 4, YP_RING + 8, YP_RING + 12, YP_RING + 16, YP_RING + 20, YP_RING + 24 ; its ring
YP_HIGH EQU 3                                   ; not-address: the ring's pages less one
        ELSE
yp_rb:  DB 0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70 ; its ring
YP_HIGH EQU 7                                   ; not-address: the ring's pages less one
        ENDIF
yp_st:  DS 7 * 10                               ; page, address, literals left, bytes to copy, from, to, ring (from and to: places in it, with YP_FAST whole addresses)

yp_silent: ld hl,yp_mute
        ld d,8
        jr yp_out
yp_mute: DB 0, 0, 0
yp_write: ld hl,yp_regs
        ld d,0
; registers D to 10 from HL
yp_out: ld bc,0xFFFD                            ; not-address
        IFDEF YP_CHIP
        ld a,YP_CHIP
        ELSE
        ld a,0xFE
        ENDIF
        out (c),a
.r:
        IFDEF YP_FAST
        out (c),d
        ld b,0xC0                               ; (OUTI takes one off first)
        outi
        ld b,0xFF
        ELSE
        out (c),d
        ld b,0xBF
        ld e,(hl)
        out (c),e
        ld b,0xFF
        inc hl
        ENDIF
        inc d
        ld a,d
        cp 11
        jr nz,.r
        ld a,0xFF
        out (c),a
        ret

yp_start: dec a
        ld hl,YP_TUNES
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (yp_rec),de
        xor a
; A = the part of the tune
yp_part: ld hl,(yp_rec)
        inc hl
        ld e,a
        ld d,23
        mul d,e
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (yp_left),de
        ld ix,yp_st
        ld de,yp_rb
        ld b,7
.s:     ld a,(hl)
        ld (ix+0),a
        inc hl
        ld a,(hl)
        ld (ix+1),a
        inc hl
        ld a,(hl)
        ld (ix+2),a
        inc hl
        ld a,(de)
        ld (ix+9),a
        IFDEF YP_FAST
        ld (ix+8),a
        ENDIF
        inc de
        xor a
        ld (ix+3),a
        ld (ix+4),a
        ld (ix+7),a
        IFNDEF YP_FAST
        ld (ix+8),a
        ENDIF
        push de
        ld de,10
        add ix,de
        pop de
        djnz .s
        ld hl,0
        ld (yp_per),hl
        ld (yp_per + 2),hl
        ld (yp_per + 4),hl
        ret
yp_stop: ld hl,0
        ld (yp_left),hl
yp_hush: xor a
        ld (yp_regs + 8),a
        ld (yp_regs + 9),a
        ld (yp_regs + 10),a
        ret

        IFDEF YP_FAST
        IFNDEF YP_BYTES_IS
        DEFINE YP_BYTES_IS
; a byte of a copy that goes on -> PLACE_; DE from, HL to. A, F lost
        MACRO YP_BYTE place_
        ld a,(de)
        ld (hl),a
        ld (place_),a
        inc e
        call z,yp_round_d
        inc l
        call z,yp_round_h
        ENDM
; the MANY_ bytes, 1 or 2, of this frame of the stream at STREAM_ -> PLACE_: a copy that goes on at once, anything else as yp_slow does it. AF, B, DE, HL, IX lost
        MACRO YP_BYTES stream_, place_, many_
        ld a,(stream_ + 4)
        sub many_
        jr c,.slow
        ld (stream_ + 4),a
        ld de,(stream_ + 5)
        ld hl,(stream_ + 7)
        YP_BYTE place_
        IF many_ == 2
        YP_BYTE place_ + 1
        ENDIF
        ld (stream_ + 5),de
        ld (stream_ + 7),hl
        jr .done
.slow:  ld ix,stream_
        ld hl,place_
        ld b,many_
        call yp_slow
.done:
        ENDM
        MACRO YP_PERIOD at_
        ld hl,(yp_per + at_)
        ld de,(yp_fb + at_)
        add hl,de
        ld (yp_per + at_),hl
        ld (yp_regs + at_),hl
        ENDM
        ENDIF
; the next page of a ring, behind its last one the first
yp_round_d: inc d
        ld a,d
        and YP_HIGH
        ret nz
        ld a,d
        sub YP_HIGH + 1
        ld d,a
        ret
yp_round_h: inc h
        ld a,h
        and YP_HIGH
        ret nz
        ld a,h
        sub YP_HIGH + 1
        ld h,a
        ret
; IX = a stream: B bytes of it -> HL
yp_slow: ld a,(ix+0)
        nextreg 0x51,a
.b:     push hl
        push bc
        call yp_frame.getb
        pop bc
        pop hl
        ld (hl),a
        inc hl
        djnz .b
        ret
        ENDIF

yp_frame: ld hl,(yp_left)
        ld a,h
        or l
        jr z,yp_hush
        IFDEF YP_FAST
        YP_BYTES yp_st, yp_fb, 2
        YP_BYTES yp_st + 10, yp_fb + 2, 2
        YP_BYTES yp_st + 20, yp_fb + 4, 2
        YP_BYTES yp_st + 30, yp_fb + 6, 1
        YP_BYTES yp_st + 40, yp_fb + 7, 1
        YP_BYTES yp_st + 50, yp_fb + 8, 1
        YP_BYTES yp_st + 60, yp_fb + 9, 1
        YP_PERIOD 0                             ; the periods
        YP_PERIOD 2
        YP_PERIOD 4
        ld a,(yp_fb + 9)                        ; the noise
        ld (yp_regs + 6),a
        ELSE
        ld ix,yp_st
        ld hl,yp_fb
        ld de,yp_nb
        ld b,7
.s:     ld a,(ix+0)
        nextreg 0x51,a
        ld a,(de)
        inc de
        push bc
        push de
        ld b,a
.b:     push hl
        push bc
        call .getb
        pop bc
        pop hl
        ld (hl),a
        inc hl
        djnz .b
        ld de,10
        add ix,de
        pop de
        pop bc
        djnz .s
        ld hl,yp_fb                             ; the periods
        ld de,yp_per
        ld b,3
.p:     ld a,(de)
        add a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(de)
        adc a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz .p
        ld hl,yp_per
        ld de,yp_regs
        ld bc,6
        ldir
        ld a,(yp_fb + 9)                        ; the noise
        ld (de),a
        ENDIF
        ld hl,yp_fb + 6                         ; volume, no tone (bit 5), no noise (bit 6)
        ld de,yp_regs + 8
        ld bc,0x0100                            ; not-address: the channel's bit, the mixer
.v:     ld a,(hl)
        and 0x1F
        ld (de),a
        bit 5,(hl)
        jr z,.t
        ld a,c
        or b
        ld c,a
.t:     bit 6,(hl)
        jr z,.n
        ld a,b
        rlca
        rlca
        rlca
        or c
        ld c,a
.n:     inc hl
        inc de
        sla b
        bit 3,b
        jr z,.v
        ld a,c
        ld (yp_regs + 7),a
        ld hl,(yp_left)
        dec hl
        ld (yp_left),hl
        ld a,h
        or l
        ret nz
        ld hl,(yp_rec)                          ; the part's end: the one to go on with, or none
        ld a,(hl)
        cp YP_NONE
        jp nz,yp_part
        ret

; IX = a stream: its next byte -> A
.getb:  ld a,(ix+3)
        or a
        jr nz,.lit
        ld a,(ix+4)
        or a
        jr nz,.cp
        call .src                               ; a token
        cp 0x80
        jr nc,.m
        inc a
        ld (ix+3),a
.lit:   dec (ix+3)
        call .src
        jr .put
.m:     ld c,a                                  ; 1, length (4 bits), the distance's three high bits
        and 7
        ld d,a
        ld a,c
        rrca
        rrca
        rrca
        and 15
        add a,YP_LZ
        cp YP_LZ + 15
        jr nz,.len
        call .src                               ; a long one: its length less 17
        add a,YP_LZ + 15
.len:   ld (ix+4),a
        call .src
        ld e,a                                  ; the distance: 1 to 2,047
        ld l,(ix+7)
        ld h,(ix+8)
        or a
        sbc hl,de
        ld a,h
        and YP_HIGH
        IFDEF YP_FAST
        or (ix+9)
        ENDIF
        ld (ix+6),a
        ld (ix+5),l
.cp:    dec (ix+4)
        ld e,(ix+5)
        ld a,(ix+6)
        IFNDEF YP_FAST
        add a,(ix+9)
        ENDIF
        ld d,a
        ld a,(de)
        inc (ix+5)
        jr nz,.put
        ld c,a
        ld a,(ix+6)
        inc a
        and YP_HIGH
        IFDEF YP_FAST
        or (ix+9)
        ENDIF
        ld (ix+6),a
        ld a,c
.put:   ld e,(ix+7)
        ld c,a
        ld a,(ix+8)
        IFNDEF YP_FAST
        add a,(ix+9)
        ENDIF
        ld d,a
        ld a,c
        ld (de),a
        inc (ix+7)
        ret nz
        ld a,(ix+8)
        inc a
        and YP_HIGH
        IFDEF YP_FAST
        or (ix+9)
        ENDIF
        ld (ix+8),a
        ld a,c
        ret
.src:   ld l,(ix+1)
        ld h,(ix+2)
        ld a,(hl)
        inc hl
        ld (ix+1),l
        ld (ix+2),h
        ret

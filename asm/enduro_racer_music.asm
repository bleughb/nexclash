; Enduro Racer, "Atari ST music": the ST version's three tunes on the Next's second AY, in front; the crashes and beeps stay as they are, the engine
; steps back: the beeper has one level only, so its loop runs on with its time and without its sound (a site of the build's), and its note, the one the
; game itself has for a 128K, is made here on the third AY, quiet. With "AY sound" the game makes it, at mu_eng's volume.
; The second AY is made mono: each of the race's two voices would else come from one side only. The third is not the way to a louder tune: the chips'
; tone counters have no reset, so two with the same registers can be in opposite phase and take each other away
; (nexclash/enduro_racer_music.py, games/enduro_racer.md). A line of its own: it goes with every other one, and with the line off nothing of this
; is in the build.
;
; The clock is the game's interrupt, which it never turns off. h_isr_in, in the plain hooks' page and in the painted ones', begins with the stub
; below in place of LD A,(v_busy); the build writes that address, and where to go on, into each page's copy of it.
; What it takes is paid back: in a hook by the hook's own clock, else by the constant that h_isr_in puts on the debt (MU_COST more).
; The game's own two tunes (128K sound only) are played with their channels at volume 0: the table of a tune's start is one of the stub's page.
        DEVICE ZXSPECTRUMNEXT
PG_MUS  EQU 22                                  ; not-address: the player and the first tunes, at slot 0 while it runs
PG_DATA EQU 23                                  ; not-address: the rest
PG_RINGA EQU 30                                 ; not-address: four rings, at slot 2
PG_RINGB EQU 31                                 ; not-address: three, at slot 3
MU_COST EQU 105                                 ; 1/16 lines: a frame of the player outside a hook, as measured (enduro_racer_music_check.py)
MU_CAP  EQU 8                                   ; 256/16 lines: the debt behind which h_isr_in adds no more (4 without the player)
MSTACK  EQU 0x0140                              ; not-address: its stack
LZ_MIN  EQU 2
LZ_LONG EQU 17
TITLE   EQU 1                                   ; the tunes
RACE    EQU 2
AFTER   EQU 3
ENGINE  EQU 12                                  ; the engine's volume: a third of the race's tune
IN_RACE EQU 0x87                                ; not-address: high byte of the return address at the foot of the game's stack from a race's start to its names
        INCLUDE "lib/hlib_speed.asm"

        MMU 1,40                                ; not-address: any page
        ORG 0x3FD8                              ; not-address: behind everything in both hooks' pages
mu_stub:
mu_busy_at: ld a,(0)                            ; the instruction this stands in for: v_busy
mu_page_no: ld e,0
        nextreg 0x50,PG_MUS
        jp mu_run
mu_out: nextreg 0x50,0xFF
mu_busy_2: ld a,(0)
mu_on:  jp 0                                    ; behind that instruction
mu_vols: db 7,0x38,8,0,9,0,10,0                 ; the start of a tune of the game's: its two channels silent, the engine's as its own table has it
mu_eng: db 10,ENGINE                            ; the engine's with "AY sound", in place of the game's 15
mu_stub_end:
        ASSERT mu_stub_end <= 0x4000            ; not-address

        MMU 0,PG_MUS
        ORG 0x0000                              ; not-address
mu_sp:  DW 0
mu_busy: DB 0                                   ; a hook is at work: the game's pages may be away
mu_page: DB 0                                   ; the hooks' page that called
mu_sel: DB 0
mu_spd: DB 0
mu_ready: DB 0
mu_want: DB TITLE
mu_cur: DB 0                                    ; the tune that plays
mu_hold: DB 0                                   ; not 0: it stands still
mu_both: DB 0                                   ; bit 4: G and H together stop it,
mu_g:   DB 0                                    ; G alone does,
mu_h:   DB 0                                    ; H alone does
mu_pause: DB 0                                  ; the pause
mu_left: DW 0                                   ; frames to its end
mu_ticks: DW 0                                  ; frames played (for the checks)
mu_turn: DB 0                                   ; the interrupt routine's own, as it was the last time: it has changed, so the engine runs
mu_per: DW 0, 0, 0
mu_regs: DS 11                                  ; the second AY's registers 0 to 10
mu_fb:  DS 10                                   ; a frame's bytes: three periods' steps, volume and mixer of three channels, the noise
mu_nb:  DB 2, 2, 2, 1, 1, 1, 1                  ; bytes a frame of each stream
mu_rb:  DB 0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70 ; its ring
mu_st:  DS 7 * 10                               ; page, address, literals left, bytes to copy, from, to, ring
        ASSERT $ <= MSTACK - 0x40

        ORG MSTACK
mu_run: ld (mu_sp),sp
        ld sp,MSTACK
        ld (mu_busy),a
        ld a,e
        ld (mu_page),a
        ld bc,0x243B                            ; not-address: a hook may be between its choice of a register and its reading
        in a,(c)
        ld (mu_sel),a
        HLIB_SPEED_IN_ABC mu_spd
        call tick
        HLIB_SPEED_OUT_A mu_spd
        ld bc,0x243B                            ; not-address
        ld a,(mu_sel)
        out (c),a
        ld sp,(mu_sp)
        jp mu_out

tick:   ld a,(mu_ready)
        or a
        call z,boot
        ld a,(SITE_LOCAL_SOUND_VOLUMES + 7)     ; the engine's volume, 0 without the 128K's sound
        or a
        jr z,.v
        ld a,ENGINE
.v:     ld (mu_vols + 7),a
        call choose
        ld a,(mu_hold)
        or a
        jp nz,silent
        call engine
        nextreg 0x52,PG_RINGA
        nextreg 0x53,PG_RINGB
        ld a,(mu_want)
        ld hl,mu_cur
        cp (hl)
        jr z,.on
        ld (hl),a
        call start
.on:    call frame
        call write
        ld hl,(mu_ticks)
        inc hl
        ld (mu_ticks),hl
        ld a,(mu_page)
        nextreg 0x51,a
        nextreg 0x52,10
        nextreg 0x53,11
        ret

; which tune, and does it stand still? The game's memory says it, so not in a hook; G and H are looked at in every interrupt: together they open the
; menu in play, which knows the first AY only: silence before it does. With one of them alone, too, unless the player has it for a control
choose: ld a,(mu_busy)
        or a
        call z,look
        ld a,0xFD
        in a,(0xFE)
        cpl
        ld d,a                                  ; G, bit 4
        ld a,0xBF
        in a,(0xFE)
        cpl
        ld e,a                                  ; H
        and d
        ld hl,mu_both
        and (hl)
        ld c,a
        inc hl
        ld a,d
        and (hl)
        or c
        ld c,a
        inc hl
        ld a,e
        and (hl)
        or c
        inc hl
        or (hl)
        ld (mu_hold),a
        ret

look:   ld hl,0
        ld (mu_both),hl
        ld (mu_both + 2),hl
        ld a,(0xFFFF)                           ; not-address: the foot of the stack
        cp IN_RACE
        ld a,TITLE
        jr nz,.title
        ld a,(SITE_LOCAL_ROWS_TABLE + 0x81)     ; two of the picture's rows: this interrupt may have come with SP in the table, and stand in one of them
        cp high SITE_BUFFER_BASE
        jr nc,.race
        ld a,(SITE_LOCAL_ROWS_TABLE + 0xA1)
        cp high SITE_BUFFER_BASE
        jr nc,.race
        ld a,(mu_want)                          ; text goes to the screen: a race has ended, or none has begun
        cp RACE
        ret nz
        ld a,AFTER
        ld (mu_want),a
        ret
.race:  ld a,RACE
        ld (mu_want),a
        ld hl,(0xFFFA)                          ; not-address: what the race's loop has called
        ld de,SITE_LOCAL_PAUSE_CALL + 3
        or a
        sbc hl,de
        jr nz,.keys
        inc a
        ld (mu_pause),a
        ret
.title: ld (mu_want),a
        ld a,(SITE_LOCAL_VAR_DEMO)
        or a
        ret z
.keys:  ld hl,0x1010                            ; not-address: bit 4, both and G
        ld (mu_both),hl
        ld a,l
        ld (mu_h),a
        ld hl,SITE_LOCAL_KEYS_ROWS + 1          ; the seven keys as the menu has set them
        ld b,7
.k:     ld c,(hl)
        add hl,4
        ld a,(hl)
        add hl,6
        cp 0x10
        jr nz,.n
        ld a,c
        cp 0xFD
        jr nz,.nog
        xor a
        ld (mu_g),a
.nog:   cp 0xBF
        jr nz,.n
        ld a,b                                  ; H is the pause: the sixth of the seven
        cp 2
        jr z,.n
        xor a
        ld (mu_h),a
.n:     djnz .k
        ret

; the third AY's note of the engine, as the interrupt routine makes it on a 128K, from the same places: a hooks' page may have its own for them
engine: ld a,(SITE_LOCAL_VAR_AY)
        or a
        ret z                                   ; "AY sound": it does
        ld a,(SITE_LOCAL_SOUND_TURN)
        ld hl,mu_turn
        cp (hl)
        ld (hl),a
        ld de,0x0900                            ; not-address: register 9, volume 0
        jr z,.vol                               ; no race, or it is over
        ld hl,(SITE_LOCAL_IRQ_WAY + 1)
        ld a,(hl)
        or a
        ld hl,(SITE_LOCAL_IRQ_SPEED_A + 1)
        ld a,(hl)
        jr z,.road
        add a,9
.road:  cp 60                                   ; three gears
        jr c,.gear
        sub 60
        cp 70
        jr c,.gear
        sub 60
.gear:  cpl
        add a,0x80
        ld l,a
        ld h,0
        ld a,(SITE_LOCAL_VAR_SPEED_LOW)
        neg
        rla
        ld b,5
.s:     adc hl,hl
        djnz .s
        ld bc,0xFFFD                            ; not-address
        ld a,c
        out (c),a                               ; the third
        ld de,0x0300                            ; not-address: register 3 and 2: channel B, the one in the middle
        ld e,h
        call .de
        dec d
        ld e,l
        call .de
        ld de,0x073D                            ; not-address: the mixer: its tone alone
        call .de
        ld de,0x0900 + ENGINE                   ; not-address
.vol:   ld bc,0xFFFD                            ; not-address
        ld a,c
        out (c),a
        call .de
        ld a,b                                  ; the first again
        out (c),a
        ret
.de:    out (c),d
        ld b,0xBF
        out (c),e
        ld b,0xFF
        ret

; the second AY's volumes 0, and the third's
silent: ld bc,0xFFFD                            ; not-address
        ld a,c
        out (c),a
        call .all
        ld a,0xFE
        out (c),a
        call .all
        ld a,b                                  ; the first AY again: the game knows no other. It keeps its own choice of a register
        out (c),a
        ret
.all:   ld a,8
        ld e,0
.v:     out (c),a
        ld b,0xBF
        out (c),e
        ld b,0xFF
        inc a
        cp 11
        jr nz,.v
        ret

write:  ld bc,0xFFFD                            ; not-address
        ld a,0xFE
        out (c),a
        ld hl,mu_regs
        xor a
.r:     out (c),a
        ld b,0xBF
        ld e,(hl)
        out (c),e
        ld b,0xFF
        inc hl
        inc a
        cp 11
        jr nz,.r
        ld a,0xFF
        out (c),a
        ret

boot:   inc a
        ld (mu_ready),a
        ld bc,0x243B                            ; not-address
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; bit 7 would open port 0x7FFD
        or 2                                    ; three AYs
        nextreg 8,a
        dec b
        ld a,9
        out (c),a
        inc b
        in a,(c)
        or 0x40                                 ; the second one mono
        nextreg 9,a
        jp silent

; the tune mu_cur from its start
start:  ld a,(mu_cur)
        dec a
        ld e,a
        ld d,TUNE
        mul d,e
        ld hl,mu_tunes
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (mu_left),de
        ld ix,mu_st
        ld de,mu_rb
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
        inc de
        xor a
        ld (ix+3),a
        ld (ix+4),a
        ld (ix+7),a
        ld (ix+8),a
        push de
        ld de,10
        add ix,de
        pop de
        djnz .s
        ld hl,0
        ld (mu_per),hl
        ld (mu_per + 2),hl
        ld (mu_per + 4),hl
        ret

frame:  ld hl,(mu_left)
        ld a,h
        or l
        call z,start                            ; round again
        ld hl,(mu_left)
        dec hl
        ld (mu_left),hl
        ld ix,mu_st
        ld hl,mu_fb
        ld de,mu_nb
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
        call getb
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
        ld hl,mu_fb                             ; the periods
        ld de,mu_per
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
        ld hl,mu_per
        ld de,mu_regs
        ld bc,6
        ldir
        ld a,(mu_fb + 9)                        ; the noise
        ld (de),a
        ld hl,mu_fb + 6                         ; volume, no tone (bit 5), no noise (bit 6)
        ld de,mu_regs + 8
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
        ld (mu_regs + 7),a
        ret

; IX = a stream: its next byte -> A (nexclash/ymtune.py lz_encode)
getb:   ld a,(ix+3)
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
.m:     ld e,a                                  ; bits 3 to 6: the length less 2, or 15 and a byte more
        rrca
        rrca
        rrca
        and 15
        add a,LZ_MIN
        cp LZ_LONG
        jr nz,.short
        call .src
        add a,LZ_LONG
.short: ld (ix+4),a
        ld a,e
        and 7
        ld d,a
        call .src
        ld e,a                                  ; the distance
        ld l,(ix+7)
        ld h,(ix+8)
        or a
        sbc hl,de
        ld a,h
        and 7
        ld (ix+6),a
        ld (ix+5),l
.cp:    dec (ix+4)
        ld e,(ix+5)
        ld a,(ix+6)
        add a,(ix+9)
        ld d,a
        ld a,(de)
        inc (ix+5)
        jr nz,.put
        ld c,a
        ld a,(ix+6)
        inc a
        and 7
        ld (ix+6),a
        ld a,c
.put:   ld e,(ix+7)
        ld c,a
        ld a,(ix+8)
        add a,(ix+9)
        ld d,a
        ld a,c
        ld (de),a
        inc (ix+7)
        ret nz
        ld a,(ix+8)
        inc a
        and 7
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

TUNE    EQU 2 + 7 * 3                           ; a tune's record: its frames, then each stream's page and address (at slot 1). The build writes them, and
        ASSERT $ <= 0x04C6                      ; not-address: no instruction is read where the DivMMC looks for the ROM's
mu_tunes: DS 3 * TUNE                           ; the streams behind them
mu_end:
        DISPLAY "music: the stub's end ",/H,mu_stub_end,", the player's ",/H,mu_end

        MMU 1,40                                ; not-address
        SAVEBIN "enduro_racer_stub.bin",mu_stub,mu_stub_end - mu_stub
        MMU 0,PG_MUS
        SAVEBIN "enduro_racer_player.bin",0x0000,mu_end                 ; not-address

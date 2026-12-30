; Pang, "Atari ST music": the ST version's tunes on the Next's second AY in place of the game's; its effects stay on the first
; (nexclash/pang_music.py, games/pang.md). A line of its own: it combines with every other one, changes sites of its own only, and with the line
; off nothing of this is in the build.
;
; The game's driver (page 3 at 0xC000) goes on as ever, once a frame: its memory, its time and its effects are the original's. Only the
; volumes it gives the tune's three channels are 0: it reads them from a page of noughts in place of its table. Behind each call the ST's tune
; goes one frame on: which tune, its start, its fade and its end follow what the driver was asked for.
; - The stages: the driver has a tune for each of the 17 places, and the game a table of them, but it looks the place up by the stage's number
;   within its part of the tape, 0 to 11, so that only the first four are ever heard. Here each place has its own (MAYA: OURS in pang_music.py).
; - Two players: the game switches its music off at each stage's start, for time. Here it goes on.
; Pause: the game goes on calling its driver, so the tune plays on as the game's own does.
; The menu in play (G + H) knows the first AY only. It comes from the players' drawing, so right before that the second AY falls silent if both keys
; are down; the next call of the driver has the tune go on where it was.
        DEVICE ZXSPECTRUMNEXT
PG_MUS  EQU 82                                  ; not-address: the player, its tables, the first tunes: at slot 0 while it runs. 83 to 86: tunes
YP_RINGA EQU 81                                 ; not-address: four rings
YP_RINGB EQU 87                                 ; not-address: three
MU_ROM  EQU 0x3C00                              ; not-address: in the ROM copy, behind that page: the ROM's keypad code, which the game never runs
MU_LAST EQU 0x3D00                              ; not-address: its characters
MU_NIL  EQU 0x3B00                              ; not-address: 256 noughts in the ROM copy, behind the line table: the build writes them
MSTACK  EQU 0x0140                              ; not-address: the player's stack
DRV     EQU 0xC007                              ; not-address: the game's driver, a frame
DRV_WANT EQU 0xC000                             ; not-address: the tune it is to begin (255: silence); behind it the one that plays
DRV_FADE EQU 0xC004                             ; not-address: frames a step of its fade, 0 none
DRV_LOUD EQU 0xC500                             ; not-address: its table: master volume * 16 + volume
H_ROW   EQU 0xBFFE                              ; not-address: the half-row H to ENTER
G_ROW   EQU 0xFDFE                              ; not-address: A to G
GH_BIT  EQU 16                                  ; both keys' in their rows
FULL    EQU 16
STAGES  EQU 5                                   ; below this number: a stage's tune
HURRY   EQU 5                                   ; the tune of the last 50 seconds
LAST    EQU 50                                  ; not-address: the last stage
        INCLUDE "lib/hlib_speed.asm"

        MMU 0,PG_MUS
        ORG MU_ROM
; CALL mu_tick over CALL the driver, its page at 0xC000, interrupts off
mu_tick: push af
        push hl
        ld hl,(DRV_WANT)
        push hl
        call DRV
        ld a,r
        pop hl
        nextreg 0x50,PG_MUS
        ld (mu_r),a
        ld (mu_req),hl
        ld (mu_sp),sp
        ld sp,MSTACK
        jp mu_run
mu_back: ld sp,(mu_sp)                          ; A = R as the original has it, less what follows
        ld r,a
        nextreg 0x50,0xFF
        pop hl
        pop af
        ret
; CALL mu_look over CALL the players' drawing, interrupts off
mu_look: push af
        push hl
        ld a,r
        ld l,a
        ld a,high G_ROW
        in a,(low G_ROW)
        ld h,a
        ld a,high H_ROW
        in a,(low H_ROW)
        or h
        and GH_BIT
        call z,mu_quiet
        ld a,l                                  ; R: 4 more here than at the place this goes on to, and 3 to come
        sub 7
        xor l
        and 0x7F
        xor l
        ld r,a
        pop hl
        pop af
        jp SITE_LOCAL_SOUND_LOOK_GO
mu_quiet: push bc
        push de
        ld bc,0xFFFD                            ; not-address
        ld a,0xFE
        out (c),a
        ld de,0x0800                            ; not-address: register 8, volume 0
.v:     out (c),d
        ld b,0xBF
        out (c),e
        ld b,0xFF
        inc d
        ld a,d
        cp 11
        jr nz,.v
        ld a,0xFF
        out (c),a
        pop de
        pop bc
        ret
mu_rom_end:
        ASSERT mu_rom_end <= MU_LAST

        ORG 0x0000                              ; not-address: PG_MUS at slot 0
mu_sp:  DW 0
mu_req: DB 0                                    ; the tune the driver was asked for,
mu_was: DB 0                                    ; the one it had, 0 none
mu_r:   DB 0
mu_spd: DB 0
mu_sel: DB 0
mu_on:  DB 0                                    ; 1: the second AY is there
mu_vol: DB 0                                    ; the fade: 16 to 0
mu_fade: DB 0                                   ; frames to its next step, 0 no fade
mu_cur: DB 0                                    ; the tune begun last
mu_place: DB 1,2,3,4,5,8,12,13,14,15,16,17,2,5,9,15,17 ; the game's own table: the places' tunes. The build changes one: OURS in nexclash/pang_music.py
        ASSERT $ <= 0x0040                      ; not-address
        DS MSTACK - $
; the player's stack is below here
mu_run: push bc
        push de
        push ix
        ld bc,0x243B                            ; not-address: a hook may be about to read the register it has chosen
        in a,(c)
        ld (mu_sel),a
        HLIB_SPEED_IN_ABC mu_spd
        ld a,(mu_on)
        or a
        call z,mu_init
        ld a,(mu_was)
        or a
        jr nz,.on
        ld a,(mu_req)
        or a
        jr z,.on
        inc a
        jr z,.none
        dec a
        cp STAGES
        jr nc,.go
        call mu_stage
.go:    ld (mu_cur),a
        call yp_start
        ld a,FULL
        ld (mu_vol),a
        xor a
        ld (mu_fade),a
        jr .on
.none:  ld a,(SITE_LOCAL_SOUND_STOP)
        or a
        jr nz,.stop
        call mu_stage                           ; two players: the stage's tune, or that of the last 50 seconds,
        ld c,a
        ld hl,(SITE_LOCAL_CLOCK)                ; minutes, seconds
        inc l
        dec l
        jr nz,.w2
        ld a,h
        cp 0x51
        jr nc,.w2
        ld c,HURRY
.w2:    ld a,(mu_cur)
        cp c
        ld a,c
        jr nz,.go
        ld hl,(yp_left)                         ; from its start, or it plays already
        inc h
        dec h
        jr nz,.on
        inc l
        dec l
        jr z,.go
        jr .on
.stop:  call yp_stop
.on:    ld hl,mu_fade
        ld a,(hl)
        or a
        jr nz,.f
        ld a,(DRV_FADE)
        or a
        jr z,.play
        ld (hl),a
.f:     dec (hl)
        jr nz,.play
        ld a,(DRV_FADE)
        ld (hl),a
        ld hl,mu_vol
        dec (hl)
        jp p,.play
        inc (hl)
        call yp_stop
.play:  nextreg 0x52,YP_RINGA
        nextreg 0x53,YP_RINGB
        call yp_frame
        ld a,(mu_vol)
        cp FULL
        jr z,.w
        or a
        jr nz,.q
        inc a                                   ; its row of 1 is silence as well
.q:     swapnib
        ld c,a
        ld d,high DRV_LOUD
        ld hl,yp_regs + 8
        ld b,3
.v:     ld a,(hl)
        or c
        ld e,a
        ld a,(de)
        ld (hl),a
        inc hl
        djnz .v
.w:     call yp_write
        nextreg 0x51,0xFF
        nextreg 0x52,10                         ; not-address: the game's pages
        nextreg 0x53,11                         ; not-address
        ld bc,0x243B                            ; not-address
        ld a,(mu_sel)
        out (c),a
        HLIB_SPEED_OUT_A mu_spd
        pop ix
        pop de
        pop bc
        ld a,(mu_r)                             ; R: 7 more here than the original has behind its call, and 5 to come
        ld l,a
        sub 12
        xor l
        and 0x7F
        xor l
        jp mu_back
; -> A = the tune of the stage's place
mu_stage: ld a,(SITE_LOCAL_STAGE_NUMBER)
        cp LAST + 1                             ; hit as the last balls go, the game does not end: it plays a stage of number 51
        jr c,.in
        ld a,LAST
.in:    ld hl,mu_place - 1
.p:     inc hl
        sub 3
        jr nc,.p
        ld a,(hl)
        ret
; three AYs, the second silent
mu_init: inc a
        ld (mu_on),a
        ld bc,0x243B                            ; not-address
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; bit 7 would open port 0x7FFD
        or 2
        nextreg 8,a
        jp yp_silent
        INCLUDE "lib/ymplay.asm"
        ALIGN 2
YP_TUNES:                                       ; the build writes them: 17 places of records, the records, then tunes
mu_end:
        SAVEBIN "pang_mus_rom.bin",MU_ROM,mu_rom_end - MU_ROM
        SAVEBIN "pang_mus.bin",0x0000,mu_end

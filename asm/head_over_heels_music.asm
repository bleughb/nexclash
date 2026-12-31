; Head Over Heels, "Atari ST music": the ST version's two tunes on the Next's second AY (nexclash/head_over_heels_music.py).
; A line of its own: it combines with every other one, and with the line off nothing of this is in the build.
;
; One place of the game is changed: the first 12 bytes of its sound driver's writer (bank 1, C000), which the interrupt runs once a frame with the
; interrupts off. The driver itself goes on as ever, so the game's memory is the original's at all times. While it plays the theme or the tune for
; the start of a game, the first AY's volumes are 0 and the ST's frame goes to the second AY; every other tune and effect sounds as before.
; What plays is read from the driver's own state: 964B is 0x80 while a tune plays, C4D6 is the tune's third voice, which stays the same to its end.
; The writer's time is the original's (a delay fills it up) and so is R.
; With H down (G + H: the menu in play) the tune stands, and goes on behind it: the menu knows the first AY only.
        DEVICE ZXSPECTRUMNEXT
PG_MUS  EQU 88                                  ; not-address: the player, at slot 0 while it runs
PG_DATA EQU 82                                  ; not-address: the tunes, 512 frames of 16 bytes a page, at slot 1
MSTACK  EQU 0x0100                              ; not-address: the player's stack
G_TUNE  EQU 0x964B
G_VOICE EQU 0xC4D6                              ; not-address: bank 1
G_REGS  EQU 0xC523                              ; not-address: bank 1, the AY's registers 0 to 10
V_THEME EQU 0xC6A9                              ; not-address: bank 1
V_START EQU 0xC868                              ; not-address: bank 1
        INCLUDE "lib/hlib_speed.asm"

        MMU 0,PG_MUS
        ORG 0x0100
; at C000 stands: NEXTREG 0x50,PG_MUS / CALL mu_go / NEXTREG 0x50,0xFF / RET. AF, BC, DE, HL are free, as in the original
mu_go:  ld a,r
        ld (mu_r),a
        ld (mu_sp),sp
        ld sp,MSTACK
        ld bc,0x243B                            ; a hook that waits for a line may be between its OUT and its IN
        in a,(c)
        ld (mu_sel),a
        HLIB_SPEED_IN_ABC mu_spd
        ld a,(mu_on)
        or a
        call z,first
; which tune
        ld e,0
        ld a,(G_TUNE)
        cp 0x80
        jr nz,.tune
        ld hl,(G_VOICE)
        ld bc,-V_THEME                          ; not-address
        add hl,bc
        ld a,h
        or l
        jr z,.theme
        ld bc,V_THEME-V_START                   ; not-address
        add hl,bc
        ld a,h
        or l
        jr nz,.tune
        inc e
.theme: inc e
.tune:  ld a,(mu_cur)
        cp e
        jr z,.same
        ld a,e
        ld (mu_cur),a
        ld hl,0
        cp 2
        jr nz,.at
        ld hl,(mu_start)
.at:    ld (mu_at),hl
.same:
; the first AY: the driver's registers, without volume while a tune of ours plays
        ld hl,G_REGS
        ld d,0
.r:     call .reg
        ld a,d
        cp 8
        jr nz,.r
        ld a,e
        or a
        jr z,.v
        ld hl,mu_mute
.v:     call .reg
        ld a,d
        cp 11
        jr nz,.v
; the second AY
        ld a,0xFE
        out (c),a
        ld a,e
        or a
        jr z,.quiet
        ld a,0xBF                               ; H
        in a,(0xFE)
        and 0x10
        jr z,.quiet
        ld de,(mu_at)
        ld a,d
        srl a
        add a,PG_DATA
        nextreg 0x51,a
        ld a,d
        and 1
        ld h,a
        ld l,e
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        set 5,h                                 ; slot 1
        inc de
        ld (mu_at),de
        ld d,0
.s:     call .reg
        ld a,d
        cp 11
        jr nz,.s
        nextreg 0x51,0xFF
        ld hl,(mu_at)
        ld de,(mu_start)
        and a
        sbc hl,de
        jr nz,.last
        ld hl,(mu_loop)                         ; the theme goes round
        ld (mu_at),hl
.last:  ld hl,(mu_at)
        ld de,(mu_end)
        and a
        sbc hl,de
        jr nz,.done
        dec de                                  ; the other one's last frame is silence
        ld (mu_at),de
.done:  ld de,WAIT_TUNE                         ; not-address
        jr .pad
.quiet: ld hl,mu_mute
        ld d,8
.q:     call .reg
        ld a,d
        cp 11
        jr nz,.q
        ld de,WAIT_QUIET                        ; not-address
.pad:   ld a,0xFF                               ; the first AY again: the game knows no other
        out (c),a
.w:     dec de
        ld a,d
        or e
        jr nz,.w
        HLIB_SPEED_OUT_A mu_spd
        ld bc,0x243B
        ld a,(mu_sel)
        out (c),a
        ld a,(mu_r)
        ld b,a
        add a,R_REST                            ; not-address: as many as the original's instructions
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld sp,(mu_sp)
        ld r,a
        ret
; register D from (HL), and both go on. BC is the select port behind it
.reg:   ld bc,0xFFFD                            ; not-address
        out (c),d
        ld b,0xBF
        ld a,(hl)
        out (c),a
        inc hl
        inc d
        ld b,0xFF
        ret
; once: three AYs
first:  ld a,1
        ld (mu_on),a
        ld bc,0x243B
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; bit 7 would open port 0x7FFD
        or 2
        nextreg 8,a
        ret
WAIT_TUNE EQU 94                               ; not-address: set by measuring in an emulator with the waits of the memory at 28 MHz: the interrupt lasts as long as the original's
WAIT_QUIET EQU 146                              ; not-address
R_REST  EQU 20                                 ; not-address
mu_on:  DB 0
mu_cur: DB 0                                    ; 0 none, 1 the theme, 2 the start of a game
mu_at:  DW 0                                    ; its next frame
mu_mute: DB 0, 0, 0
mu_r:   DB 0
mu_sp:  DW 0
mu_sel: DB 0
mu_spd: DB 0
; the build writes these: the frame the theme goes back to, the first one of the other tune, the one behind its last
mu_loop: DW 0
mu_start: DW 0
mu_end: DW 0
mu_code_end:
        ASSERT mu_code_end <= 0x0300
        SAVEBIN "head_over_heels_mus.bin",mu_go,mu_code_end-mu_go

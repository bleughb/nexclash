; Shadow Warriors, "Atari ST music": the ST version's tunes on the Next's second AY; the game's own effects stay on the first
; (nexclash/shadow_warriors_music.py, games/shadow_warriors.md). A line of its own: it combines with every other one, changes sites of its
; own only, and with the line off nothing of this is in the build.
;
; The clock is the game's interrupt. Half of the time the game has the interrupts off when it comes (its plotter, its copier): two CTC channels
; count on from the last one that was taken, and the plotter's caller and the copier's rows look at them. A tick is late by 14 lines on average,
; and none is lost: every interrupt that was taken settles the count.
; In a load, and while the picture pack's reader works, nothing plays: the tune begins anew behind it (the reader's buffers are the rings' pages).
; With H down (pause, G + H) the tune stands, too, and goes on behind it: the menu in play knows the first AY only.
        DEVICE ZXSPECTRUMNEXT
PG_MUS  EQU 23                                  ; not-address: the player, its tables, the first tunes: at slot 0 while it runs
PG_HOME EQU 29                                  ; not-address: that page in the build, and 30, 31: what PG_DATA has in play: the first load copies them
PG_DATA EQU 24                                  ; not-address: and 25: the ROMs' pages of the start-up, which play does not need
PG_RINGA EQU 21                                 ; not-address: four rings, at slot 2: pages the reader needs while it works, and nothing else
PG_RINGB EQU 29                                 ; not-address: three, at slot 3
PG_SND  EQU 15                                  ; not-address: the upper page of the game's sound driver
PG_HOOK EQU 26                                  ; not-address: the hooks' page
PG_PNT  EQU 17                                  ; not-address: the painted build's page (its reader's calls come from there)
MU_ROM  EQU 0x3BC8                              ; not-address: behind the hooks of every build, before the zeros of ROM 1
MU_GATE EQU 0x38BF                              ; not-address: a RET in ROM 1's keypad code: the painted build calls it before each job of its reader
MU_LAST EQU 0x3C97                              ; not-address: zeros of the 128K's ROM 1
MU_N    EQU 0xF0                                ; CTC channel 2's count: it stands there till a frame has passed
MU_LAG  EQU 10                                  ; frames from a page's sound to its tune: a Next with 1 MB reads the page's picture 7 frames behind it, and that would cut the tune off
MU_STEP EQU 142                                 ; channel 1: 7 kHz / 142 = 20.3 ms: a little more than a frame
MU_COST EQU 99                                  ; a tick's time in sixteenths of a line: measured, HALT to HALT
MU_CAP  EQU 6                                   ; its high byte: more is not owed: some twenty ticks
MSTACK  EQU 0x0140                              ; not-address: the player's stack
MU_DATA EQU 0x2000                              ; not-address: a tune's page at slot 1
LZ_MIN  EQU 2
NONE    EQU 0xFF
EV_IRQ  EQU 0
EV_POLL EQU 1
EV_TEXT EQU 2
EV_OVER EQU 3
EV_NEXT EQU 4
EV_KEY  EQU 5
EV_LOAD EQU 6
EV_NUM  EQU 0x10                                ; and the game's own number for a tune
        INCLUDE "lib/hlib_speed.asm"

        MMU 0,PG_MUS
        ORG MU_GATE
        jp mu_hush
        ASSERT $ <= 0x3900

        ORG MU_ROM
; A = what has happened; all registers but A, F are kept. Interrupts off
mu_go:  nextreg 0x50,PG_MUS
        ld (mu_sp),sp
        ld sp,MSTACK
        jp mu_run
mu_back: ld sp,(mu_sp)
        nextreg 0x50,0xFF
        ret
; the game's interrupt: its registers are on the stack
mu_irq: xor a
        call mu_go
        jp SITE_LOCAL_SOUND_SERVICE
; its driver is to start the sound A (its page is at 0xC000): 0 to 2 are its tunes
mu_tune: cp 3
        jp nc,SITE_LOCAL_SOUND_START
        add a,EV_NUM
        jr mu_go
; the copier, behind each row: SP is in the table of cells, behind it. DE is the site's
mu_row: ld a,high 0x1A3B                        ; not-address: CTC channel 2
        in a,(low 0x1A3B)                       ; not-address: the CTC's port
        cp MU_N
        ret z
        ld a,EV_POLL
        jr mu_go
; a figure
mu_fig: call mu_see
        call SITE_LOCAL_FIGURE_DRAW
mu_see: ld a,high 0x1A3B                        ; not-address: the CTC's port
        in a,(low 0x1A3B)                       ; not-address: the CTC's port
        cp MU_N
        ret z
        ld a,EV_POLL
mu_ev:  di
        call mu_go
        ei
        ret
mu_text: ld a,EV_TEXT                           ; HL = the page's texts
        call mu_ev
        jp SITE_LOCAL_VIEW_DARK
mu_over: ld (SITE_LOCAL_LAST_FLAG),a
        ld a,EV_OVER
        jr mu_ev
mu_next: call SITE_LOCAL_VIEW_DARK
        ld a,EV_NEXT
        jr mu_ev
mu_key: ld a,EV_KEY
        call mu_ev
        jp SITE_LOCAL_PAUSE_KEY
; a round's load: A = the round, + 0x80 its second part. The site's own LD DE; HL kept
mu_first: di                                    ; the first one of all: the tunes to their places, before anything else needs the pages they came in
        push af
        nextreg 0x50,PG_HOME
        ld (mu_sp),sp
        ld sp,MSTACK
        call mu_boot
        ld sp,(mu_sp)
        nextreg 0x50,0xFF
        pop af
mu_load: ld d,a
        push af
        ld a,EV_LOAD
        call mu_ev
        pop af
        ld de,SITE_LOCAL_ROUND_PLACE
        ret
; the painted build is about to read from the card: its page is at slot 0, its stack in it
mu_hush: push af
        nextreg 0x50,PG_MUS
        ld (mu_sp),sp
        ld sp,MSTACK
        call mu_quiet
        ld sp,(mu_sp)
        nextreg 0x50,PG_PNT
        pop af
        ret
mu_rom_end:
        ASSERT mu_rom_end <= MU_LAST

        ORG 0x0000                              ; not-address: PG_MUS at slot 0
mu_sp:  DW 0
mu_e:   DB 0
mu_hl:  DW 0
mu_d:   DB 0
mu_spd: DB 0
mu_req: DB NONE                                 ; the tune to begin, 0 silence
mu_lag: DB 0                                    ; frames till then: what played before goes on
mu_cur: DB 0                                    ; the one that plays, or was the last
mu_hold: DB 0                                   ; 1: H is down
mu_wait: DB 0                                   ; 1: a round loads: nothing plays till the game does something behind it
mu_left: DW 0                                   ; frames to its part's end: 0 nothing plays
mu_rec: DW 0                                    ; its record
mu_seen: DB 0                                   ; interrupts since the title's number was seen, from 2 down
mu_due: DB 0
mu_n:   DB 0                                    ; ticks played now
mu_debt: DW 0, 0                                ; where the hooks' pages PG_HOOK and PG_PNT have their debt, at slot 2: the build writes it
mu_per: DW 0, 0, 0
mu_regs: DS 11                                  ; the second AY's registers 0 to 10
mu_fb:  DS 10                                   ; a frame's bytes: three periods' steps, volume and mixer of three channels, the noise
mu_nb:  DB 2, 2, 2, 1, 1, 1, 1                  ; bytes a frame of each stream
mu_rb:  DB 0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70 ; its ring
mu_st:  DS 7 * 10                               ; page, address, literals left, bytes to copy, from, to, ring
mu_num: DB 1, 5, 2                              ; the game's numbers: title, round clear, get ready
mu_way: DB 3, 6, 8, 11, 10, 9                   ; the streets, and the last enemies: the caves are the fourth here, the ST's fifth
mu_foe: DB 4, 7, 9, 4, 7, 4
mu_ticks: DW 0                                  ; ticks played (for the checks)
        ASSERT $ <= MSTACK - 0x40

        ORG MSTACK
mu_run: ld (mu_e),a
        push bc
        push de
        push hl
        push ix
        ld (mu_hl),hl
        ld a,d
        ld (mu_d),a
        ld bc,HW_PORT_NEXT_REG_SELECT                            ; not-address: a hook that waits for a line may be between its OUT and its IN
        in a,(c)
        push af
        HLIB_SPEED_IN_ABC mu_spd
        call event
        HLIB_SPEED_OUT_A mu_spd
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        pop ix
        pop hl
        pop de
        pop bc
        jp mu_back

event:  ld a,(mu_e)
        or a
        jr nz,.on
        ld hl,mu_seen
        cp (hl)
        jp z,irq
        dec (hl)
        jp irq
.on:
        cp EV_LOAD
        jp z,load
        ld hl,mu_wait                           ; the game goes on behind a load
        ld (hl),0
        dec a
        jp z,poll
        dec a
        jr z,text
        dec a
        jr z,over
        dec a
        jr z,next
        dec a
        jp z,key
        sub EV_NUM - EV_KEY
        jr nz,.num
        ld hl,mu_seen                           ; the title's number is 0, and so is no number: an interrupt between the game's two writes for an effect finds
        cp (hl)                                 ; that, once. (The original plays its title tune in the street from there on.) The title asks at every interrupt
        ld (hl),2
        ret z
.num:   ld hl,mu_num
        add hl,a
        ld a,(hl)
        jr page
over:   ld a,13
        jr page
text:   ld hl,(mu_hl)
        ld de,SITE_LOCAL_TEXT_CONTINUE
        or a
        sbc hl,de
        ld a,12
        jr z,page
        ld de,SITE_LOCAL_TEXT_FINISHED - SITE_LOCAL_TEXT_CONTINUE
        or a
        sbc hl,de
        ret nz
        ld a,15
; the tune A of a page: a little later
page:   ld hl,mu_req
        cp (hl)
        ret z
        call ask
        ld a,(mu_req)
        cp NONE
        ret z
        ld a,MU_LAG
        ld (mu_lag),a
        ret
next:   ld a,(SITE_LOCAL_LAST_FLAG)             ; the street begins, or its last enemy again
        ld hl,mu_foe
        bit 7,a
        jr nz,.foe
        ld a,(SITE_LOCAL_ROUND_DIGIT)
        sub '1'
        ld hl,mu_way
.foe:   and 7
pick:   add hl,a
        ld a,(hl)
; the tune A is wanted. It goes on if it plays
ask:    ld hl,mu_req
        ld c,a
        ld a,(hl)
        cp NONE
        jr nz,.new                              ; another one was waiting
        ld a,(mu_cur)
        cp c
        jr nz,.new
        ld de,(mu_left)
        ld a,d
        or e
        ret nz
.new:   ld (hl),c
        xor a
        ld (mu_lag),a
        ret
load:   ld a,1                                  ; the reader may be next, and it needs the rings' pages
        ld (mu_wait),a
        call mu_quiet
        ld a,(mu_d)
        bit 7,a
        ret z
        ld hl,mu_foe
        and 7
        jr pick
key:    ld a,0xBF
        in a,(0xFE)
        and 0x10
        ld hl,mu_hold
        jr z,.down
        ld (hl),0
        jr poll
.down:  ld (hl),1
        jp silent
; what plays begins anew at the next tick; till then nothing is heard. A, F are lost
mu_quiet: push hl
        push de
        push bc
        ld hl,(mu_left)
        ld a,h
        or l
        jr z,.s
        ld hl,mu_req
        ld a,(hl)
        cp NONE
        jr nz,.w                                ; another one is waiting
        ld a,(mu_cur)
        ld (hl),a
.w:     ld hl,0
        ld (mu_left),hl
.s:     call silent
        pop bc
        pop de
        pop hl
        ret

poll:   ld bc,0x1A3B                            ; not-address: the frames that passed without the interrupt
        in a,(c)
        ld e,a
        ld a,MU_N
        sub e
        ret z
        jr tick
irq:    ld bc,0x193B                            ; not-address: and the one that is ending now: more than half of it is over
.r:     in d,(c)
        inc b
        in e,(c)
        dec b
        in a,(c)                                ; it counts down: more than before means that it went round between the two
        cp d
        jr z,.k
        jr nc,.r                                ; (it does so just when an interrupt comes: this is no rare case)
.k:     ld d,a
        ld a,MU_N
        sub e
        ld e,a
        ld a,d
        cp MU_STEP / 2
        ld a,e
        adc a,0
        ld e,0x57                               ; channel 1 from its start: the next interrupt is a frame from here
        out (c),e
        ld e,MU_STEP
        out (c),e
        inc b
        or a
        ret z
; A frames of the tune
tick:   ld e,0x57                               ; channel 2: a counter, a constant follows, reset
        out (c),e
        ld e,MU_N
        out (c),e
        cp 5
        jr c,.few
        ld a,4                                  ; behind a load
.few:   ld (mu_due),a
        ld a,(mu_wait)
        or a
        ret nz
        nextreg 0x52,PG_RINGA
        nextreg 0x53,PG_RINGB
        ld a,(mu_req)
        cp NONE
        jr z,.on
        ld a,(mu_lag)
        ld hl,mu_due
        sub (hl)
        jr c,.now
        ld (mu_lag),a
        jr nz,.on
.now:   ld a,(mu_req)
        call start
        ld a,NONE
        ld (mu_req),a
        ld a,1
        ld (mu_due),a
.on:    ld a,(mu_hold)
        or a
        jr nz,.held
        ld a,(mu_due)
        ld (mu_n),a
.f:     call frame
        ld hl,(mu_ticks)
        inc hl
        ld (mu_ticks),hl
        ld hl,mu_due
        dec (hl)
        jr nz,.f
        call write
        ld a,(mu_n)
        ld d,a
        ld e,MU_COST
        mul d,e
        nextreg 0x52,PG_HOOK
        ld hl,(mu_debt)
        call owed
        nextreg 0x52,PG_PNT
        ld hl,(mu_debt + 2)
        call owed
.out:   nextreg 0x51,0xFF
        nextreg 0x52,10
        nextreg 0x53,11
        ret
.held:  call silent
        jr .out

; the time a tick takes is no time of the original's: the hooks' next waits (lib/hlib_pace.asm: the debt, at HL) are shorter by it: DE sixteenths of a line
owed:   ld bc,6                                 ; its window is open (the copy's rows behind row 5): that wait sees the tick itself
        add hl,bc
        ld a,(hl)
        or a
        ret nz
        sbc hl,bc
        ld a,(hl)
        add a,e
        ld c,a
        inc hl
        ld a,(hl)
        adc a,d
        cp MU_CAP
        ret nc                                  ; no figure is drawn just now
        ld (hl),a
        dec hl
        ld (hl),c
        ret

; the second AY's volumes 0
silent: ld bc,HW_PORT_AY_REG
        ld a,0xFE
        out (c),a
        call quiet1
        ld a,0xFF                               ; the first AY again: the game knows no other
        out (c),a
        ret
quiet1: ld bc,HW_PORT_AY_REG
        ld a,8
        ld e,0
.v:     out (c),a
        ld b,0xBF
        out (c),e
        ld b,0xFF
        inc a
        cp 11
        jr nz,.v
        ret

write:  ld bc,HW_PORT_AY_REG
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

start:  ld (mu_cur),a                           ; A = the tune, 0: silence
        or a
        jr z,none
        dec a
        ld hl,MU_TUNES
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (mu_rec),de
        xor a
; A = the part of the tune: 23 bytes: frames, then each stream's page and address
part:   ld hl,(mu_rec)
        inc hl
        ld e,a
        ld d,23
        mul d,e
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
none:   ld hl,0
        ld (mu_left),hl
hush:   xor a                                   ; the registers of silence
        ld (mu_regs + 8),a
        ld (mu_regs + 9),a
        ld (mu_regs + 10),a
        ret

frame:  ld hl,(mu_left)
        ld a,h
        or l
        jr z,hush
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
        ld hl,(mu_left)
        dec hl
        ld (mu_left),hl
        ld a,h
        or l
        ret nz
        ld hl,(mu_rec)                          ; the part's end: the one to go on with, or none
        ld a,(hl)
        cp NONE
        jp nz,part
        ret

; IX = a stream: its next byte -> A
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
.m:     ld c,a                                  ; 1, length (4 bits), the distance's three high bits
        and 7
        ld d,a
        ld a,c
        rrca
        rrca
        rrca
        and 15
        add a,LZ_MIN
        cp LZ_MIN + 15
        jr nz,.len
        call .src                               ; a long one: its length less 17
        add a,LZ_MIN + 15
.len:   ld (ix+4),a
        call .src
        ld e,a                                  ; the distance: 1 to 2,047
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

; once, from PG_HOME at slot 0: this page and the two behind it to their places; the second AY and the two channels
mu_boot: push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC mu_spd
        nextreg 0x52,PG_MUS
        ld hl,0
        ld de,0x4000                            ; not-address: the first byte of slot 2
        ld bc,0x2000                            ; not-address: a page
        ldir
        nextreg 0x52,PG_DATA
        nextreg 0x53,PG_HOME + 1
        call .copy
        nextreg 0x52,PG_DATA + 1
        nextreg 0x53,PG_HOME + 2
        call .copy
        nextreg 0x52,10
        nextreg 0x53,11
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; bit 7 would open port 0x7FFD
        or 2                                    ; three AYs
        nextreg 8,a
        ld bc,0x183B                            ; not-address: channel 0: a timer, 28 MHz / 16 / 250 = 7 kHz
        ld a,0x07
        out (c),a
        ld a,250
        out (c),a
        inc b
        ld a,0x57                               ; channel 1 counts it
        out (c),a
        ld a,MU_STEP
        out (c),a
        inc b
        ld a,0x57                               ; and channel 2 counts that
        out (c),a
        ld a,MU_N
        out (c),a
        call silent
        call quiet1                             ; the game's driver may play its first tune since the start: it ends, and the service asks for it again
        nextreg 0x57,PG_SND
        xor a
        ld (SITE_LOCAL_SOUND_PLAYS),a
        nextreg 0x57,1                          ; not-address: bank 0's page
        ld hl,mu_load                           ; from now on the site's way is the shorter one
        ld (SITE_LOCAL_ROUND_BEHIND + 1),hl
        ld hl,mu_irq                            ; the interrupt runs before the first load: only now is there a player for it
        ld (SITE_LOCAL_SOUND_IRQ + 1),hl
        ld hl,mu_tune
        ld (SITE_LOCAL_SOUND_BEGIN + 1),hl
        HLIB_SPEED_OUT_A mu_spd
        pop hl
        pop de
        pop bc
        ret
.copy:  ld hl,0x6000                            ; not-address: the first byte of slot 3
        ld de,0x4000                            ; not-address: the first byte of slot 2
        ld bc,0x2000                            ; not-address: a page's size
        ldir
        ret
        ALIGN 2
MU_TUNES:                                       ; the build writes them: 15 places of records, the records (which part to go on with, 0xFF none; its parts), then tunes
mu_end:
        DISPLAY "music: ROM part ends at ",/H,mu_rom_end," the player at ",/H,mu_end
        SAVEBIN "shadow_warriors_mus_rom.bin",MU_ROM,mu_rom_end - MU_ROM
        SAVEBIN "shadow_warriors_mus_gate.bin",MU_GATE,3
        SAVEBIN "shadow_warriors_mus.bin",0x0000,mu_end

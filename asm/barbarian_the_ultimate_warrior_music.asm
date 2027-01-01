; Barbarian, "Atari ST music": two tunes of the Atari ST version on the Next's second AY; the game's effects stay on the beeper
; (nexclash/barbarian_the_ultimate_warrior_music.py, games/barbarian_the_ultimate_warrior.md). A line of its own: it combines with every other one, changes sites of its
; own and bytes no other line has (PAGE1 from Z_WAYS on, three bytes of the pace's wait in PAGE0, the pages MUSPG to MUSPG + 1), and with the line off
; nothing of this is in the build.
;
; The tunes have a hundred steps a second, and the game runs with its interrupts off but for one HALT a picture. So the clock is the CTC: channel 0
; makes 7 kHz, channel 1 a hundredth of a second, channel 2 counts those. It is asked wherever time passes, and what is due is played:
; - z_wait: while a hook of ours waits for the original's time (the copier and the drawing: most of a fight);
; - z_halt: in place of the main loop's HALT: till the game's interrupt has come. Here a fight's tune is asked for;
; - z_delay: in the game's delay, once a millisecond; it is as long as before: its inner loop is shortened by what this takes;
; - z_beep, z_rise: between the steps of an effect; z_keys: whenever a key is looked at. Their time is made good like that of every hook;
; - z_menu: in place of the beeper's tune, on the first menu page and at the end: the game's own way out of it, a key; z_page: that page begins.
; z_pause: silence till the main loop runs again. The menu in play (G + H) knows the first AY only: with both keys down the tune stands.
; Interrupts may be on: the game's handler uses none of the slots 0 to 3, and the player's stack has room for it.
        INCLUDE "barbarian_the_ultimate_warrior_hooks.asm"

CTC_A   EQU 0x1A                ; port 0x1A3B: CTC channel 2, by IN A,(n)
CTC_N   EQU 0x3B
MU_N    EQU 240                 ; not-address: channel 2 begins there: 2.4 seconds
MU_ROW  EQU 70                  ; not-address: channel 1: 7 kHz / 70 = the tunes' hundred steps a second
MU_MOST EQU 4                   ; more steps than this are not made good
MU_COST EQU 99                  ; a step's time in sixteenths of a line at 3.5 MHz, with its way in and out
DLY_ASK EQU 11                  ; the delay's inner loop (16 T a turn): what asking takes
DLY_ROW EQU 84                  ; not-address: and a step
MARGIN  EQU 8                   ; lines before a wait's end from which on the pace's own loop waits alone
FIRST   EQU 12                  ; steps of the tune before a key is looked at: the beeper's first note was as long
MSTACK  EQU 0x0140              ; not-address: the player's stack
KEYSCAN EQU 0x028E              ; not-address: the ROM's KEY-SCAN, as the beeper's tune calls it
G_ROW   EQU 0xFDFE              ; not-address: the keys A to G
H_ROW   EQU 0xBFFE              ; not-address: H to ENTER
GH_BIT  EQU 16                  ; both keys' in their rows
EV_POLL EQU 0
EV_LATE EQU 1                   ; the same, and its time is made good
EV_MENU EQU 2
EV_FIGHT EQU 3
EV_PAUSE EQU 4
T_FIGHT EQU 1
T_MENU  EQU 2

        ORG Z_WAYS
; ==== PAGE1 ===============================================================================================================
z_sp:   dw 0
z_s0:   db 0
z_nr:   db 0
z_n:    db 0
; -> A = the steps played now, 0: none was due. F is lost, everything else kept
z_poll: ld a,CTC_A
        in a,(CTC_N)
z_seen: cp 0                    ; the player writes it: what it has seen last. So .seen in the hooks that ask for themselves
        ld a,EV_POLL
        ret z
; A = an event -> A = the steps played
z_ev:   push bc
        push af
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        ld (z_nr),a
        ld a,HW_NR_MMU0
        out (c),a
        inc b
        in a,(c)
        ld (z_s0),a
        pop af
        nextreg HW_NR_MMU0,MUSPG
        ld (z_sp),sp
        ld sp,MSTACK
        call m_run
        ld sp,(z_sp)
        ld (z_n),a
        ld a,(z_s0)
        nextreg HW_NR_MMU0,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,(z_nr)
        out (c),a
        pop bc
        ld a,(z_n)
        ret
; JP from hlib_pace_wait, PAGE0 at slot 0: HL = the original's time, A = the speed: its first instructions, and the wait but for its last lines
z_wait: ld b,a
        ld a,l
        cp low COPYTIME
        jr nz,.o
        ld a,h
        cp high COPYTIME
        jr nz,.o
        ld l,low (COPYTIME - ZPART)     ; the copier's own wait
        ASSERT high COPYTIME == high (COPYTIME - ZPART)
.o:
        ld a,(HLIB_V_PACE + 10)
        or a
        jr z,.go                ; no window is open
        push bc
        push hl
        inc b
        jr .sc
.sh:    srl h
        rr l
.sc:    djnz .sh
        ld de,(HLIB_V_PACE + 4)
        or a
        sbc hl,de               ; less what is owed
        jr c,.no
        ld b,4
.q:     srl h
        rr l
        djnz .q
        ld de,-MARGIN
        add hl,de
        jr nc,.no
        ld (.to + 1),hl
.l:     call z_poll
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
.to:    ld de,0                 ; written above
        or a
        sbc hl,de
        jr c,.l
.no:    pop hl
        pop bc
        ld a,(HLIB_V_PACE + 10)
.go:    jp hlib_pace_wait + 4
z_first_end:
        ASSERT z_first_end <= REGBLOCK

        ORG Z_MORE
; JP from SITE_MAIN_LOOP: EI, HALT, DI
z_halt: push af
        push bc
        ld a,(SITE_LOCAL_FRAME_COUNT)
        ld c,a                  ; first: interrupts can be on here (a fight's first picture)
        ld a,EV_FIGHT
        call z_ev
        ei
.l:     call z_poll
        ld a,(SITE_LOCAL_FRAME_COUNT)
        cp c
        jr z,.l                 ; the game's interrupt counts there
        di
        pop bc
        pop af
        jp SITE_MAIN_LOOP + 3
; JP from SITE_LOCAL_DELAY_OUTER: DEC C, JR NZ to the inner loop, RET
z_delay: push af
        call z_poll
        ld b,256 - DLY_ASK
        or a
        jr z,.k
        cp 3
        ld b,1
        jr nc,.k
        ld b,256 - DLY_ASK - 2 * DLY_ROW
        rra
        jr nc,.k
        ld b,256 - DLY_ASK - DLY_ROW
.k:     pop af
        dec c
        jp nz,SITE_LOCAL_DELAY_INNER
        ld b,0
        ret
; JP from SITE_LOCAL_KEY_DOWN: a key's number is in A
z_keys: ld c,a
        ld a,CTC_A
        in a,(CTC_N)
.seen:  cp 0
        ld a,EV_LATE
        call nz,z_ev
        ld a,c
        and 7
        jp SITE_LOCAL_KEY_DOWN + 3
; CALL from SITE_LOCAL_BEEP_RISE: A = a step's length
z_rise: push af
        ld a,CTC_A
        in a,(CTC_N)
.seen:  cp 0
        ld a,EV_LATE
        call nz,z_ev
        pop af
        jp SITE_LOCAL_BEEP_STEP
z_more_end:
z_seen2 EQU z_keys.seen
z_seen4 EQU z_rise.seen
        ASSERT z_more_end <= 0x4000     ; not-address: slot 1's end

        ORG Z_LAST
; JP from SITE_LOCAL_BEEP_PLAY: IX = an effect: its steps, 0. A step is as long as the original's but for 9 T
z_beep: push bc
.l:     ld a,(ix + 0)
        ld c,a
        or a
        jr z,.end
        ld a,CTC_A
        in a,(CTC_N)
.seen:  cp 0
        jr nz,.due
.on:    ld b,c
        call SITE_LOCAL_BEEP_HIGH
        ld b,c
        call SITE_LOCAL_BEEP_LOW
        inc ix
        jp .l
.due:   ld a,EV_LATE
        call z_ev
        jr .on
.end:   pop bc
        ld b,0
        ret
z_seen3 EQU z_beep.seen
; the CALLs of the beeper's tune
z_menu: di
        ld a,EV_MENU
        call z_ev
        ld b,FIRST
        ld hl,0                 ; without a clock it ends, too
.n:     dec hl
        ld a,h
        or l
        jr z,.l
        call z_poll
        or a
        jr z,.n
        djnz .n
.l:     call z_poll
        call KEYSCAN
        inc e
        jr z,.l
        ei
        ret
; the CALL that clears the page before the menu; the CALL of the effect at the pause's begin
z_page: push af
        ld a,EV_MENU
        call z_ev
        pop af
        jp SITE_LOCAL_PAGE_CLEAR
z_pause: push af
        ld a,EV_PAUSE
        call z_ev
        pop af
        jp SITE_LOCAL_BEEP_PAUSE
z_last_end:
        ASSERT z_last_end <= NIBTAB

; ==== MUSPG, at slot 0 ====================================================================================================
YP_RINGA EQU RINGPG
YP_RINGB EQU RINGPG + 1
YP_TUNES EQU M_TUNES
        ORG 0x8000              ; not-address: assembled here, for slot 0
        DISP 0x0000             ; not-address: slot 0
        jp m_setup
m_cur:  db 0                    ; the tune that plays
m_hold: db 0                    ; 1: a pause
m_e:    db 0
m_rows: db 0
m_last: db 0                    ; the clock as it was seen last
m_spd:  db 0
m_s2:   db 0
m_s3:   db 0
        ASSERT $ <= MSTACK - 0x60
        DS MSTACK - $
; A = an event -> A = the steps played. BC, AF lost. PAGE1 is at slot 1
m_run:  push de
        push hl
        push ix
        ld (m_e),a
        HLIB_SPEED_IN_ABC m_spd
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_MMU0 + 2
        out (c),a
        inc b
        in a,(c)
        ld (m_s2),a
        dec b
        ld a,HW_NR_MMU0 + 3
        out (c),a
        inc b
        in a,(c)
        ld (m_s3),a
        xor a
        ld (m_rows),a
        call m_event
        call m_due
        HLIB_SPEED_OUT_A m_spd
        pop ix
        pop hl
        pop de
        ld a,(m_rows)
        ret
m_event: ld a,(m_e)
        ld e,T_MENU
        cp EV_MENU
        jr z,.want
        ld e,T_FIGHT
        cp EV_FIGHT
        jr z,.want
        cp EV_PAUSE
        ret nz
        ld a,1
        ld (m_hold),a
        jp yp_silent
.want:  xor a
        ld (m_hold),a
        ld hl,m_cur
        ld a,e
        cp (hl)
        ret z                   ; it plays: it goes on
        ld (hl),a
        ld bc,HW_PORT_NEXT_REG_SELECT           ; here, not at the start: the start-up writes this register once more behind the setup
        ld d,8
        out (c),d
        inc b
        in d,(c)
        res 7,d                 ; bit 7 would open port 0x7FFD
        set 1,d                 ; three AYs
        out (c),d
        jp yp_start
m_due:  ld a,CTC_A
        in a,(CTC_N)
        ld hl,m_last
        ld e,(hl)
        ld (hl),a
        ld (z_seen + 1),a
        ld (z_seen2 + 1),a
        ld (z_seen3 + 1),a
        ld (z_seen4 + 1),a
        ld d,a
        ld a,e
        sub d
        ret z
        jr nc,.n
        add a,MU_N
.n:     cp MU_MOST + 1
        jr c,.f
        ld a,MU_MOST
.f:     ld e,a
        ld a,(m_hold)
        or a
        ret nz
        ld a,high G_ROW
        in a,(low G_ROW)
        ld d,a
        ld a,high H_ROW
        in a,(low H_ROW)
        or d
        and GH_BIT
        jp z,yp_silent          ; G and H: it stands
        ld a,(m_cur)
        or a
        ret z
        ld a,e
        ld (m_rows),a
        nextreg HW_NR_MMU0 + 2,YP_RINGA
        nextreg HW_NR_MMU0 + 3,YP_RINGB
.row:   push de
        call yp_frame
        pop de
        dec e
        jr nz,.row
        nextreg HW_NR_MMU0 + 1,PAGE1
        ld a,(m_s2)
        nextreg HW_NR_MMU0 + 2,a
        ld a,(m_s3)
        nextreg HW_NR_MMU0 + 3,a
        call yp_write
        ld a,(m_e)              ; a fight's picture has less time by that
        cp EV_LATE
        ret nz
        ld a,(m_cur)
        cp T_FIGHT
        ret nz
        ld a,(m_rows)
        ld e,a
        ld d,MU_COST
        mul d,e
        ld hl,(HLIB_V_PACE + 4)
        add hl,de
        ld a,h
        cp 0xC0
        ret nc                  ; as the pace's own limit
        ld (HLIB_V_PACE + 4),hl
        ret
; from the start-up, PAGE1 at slot 1
m_setup: ld bc,0x183B            ; not-address: CTC channel 0: a timer, 28 MHz / 16 / 250 = 7 kHz
        ld a,0x07
        out (c),a
        ld a,250
        out (c),a
        inc b
        ld a,0x57               ; channel 1 counts it
        out (c),a
        ld a,MU_ROW
        out (c),a
        inc b
        ld a,0x57               ; and channel 2 counts that
        out (c),a
        ld a,MU_N
        out (c),a
        in a,(c)
        ld (m_last),a
        ret
        INCLUDE "lib/ymplay.asm"
M_TUNES:
m_end:
        ENT

        SAVEBIN "bar_zways.bin",Z_WAYS,z_first_end-Z_WAYS
        SAVEBIN "bar_zmore.bin",Z_MORE,z_more_end-Z_MORE
        ASSERT code_end <= Z_LAST
        SAVEBIN "bar_zlast.bin",Z_LAST,z_last_end-Z_LAST
        SAVEBIN "bar_mus.bin",0x8000,m_end      ; not-address: MUSPG from its start

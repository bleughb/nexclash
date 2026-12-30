; Bomb Jack, "Atari ST music": the tunes of the Atari ST version on the AY; the game's effects stay on the beeper, as they are
; (nexclash/bomb_jack_music.py, games/bomb_jack.md). A line of its own: it combines with every other one and changes sites of its own only.
; Where the ST has each tune is not known: which one plays where is this module's table.
;
; A frame of music comes with an interrupt: in the menus the ROM's (IM 1, 0x0038), in play the game's (IM 2, 0xC38C). The title is silent:
; BASIC waits there. The game also waits with interrupts off: PLAYER n START!, GAME OVER, the bonus. There they are on, in IM 1, for the
; length of the wait: the game's own loop counts its time, and nothing but the tune comes of them. With G and H down, the keys of the
; cheats' menu in play, the tune is silent and stands still.
; Every register the hooks return is the original's.
        DEVICE NOSLOT64K
        OPT --zxnext
MUPAGE  EQU 28                  ; not-address: this page, at slot 0 while it runs: player, tables, the packed tunes
MUTUNE  EQU 29                  ; not-address: the tune that plays, unpacked: 14 registers of so many frames each; at slot 1
TUNE    EQU 0x2000              ; not-address: its place in slot 1
PLACE   EQU 0xFF7F              ; the level's place, 1 to 5
BONUSN  EQU 0x006E              ; not-address: the game's own count at 0xED02

; ==== in the ROM's copy, over routines of BASIC the game never comes to: the ways in and out ====================================
        ORG 0x37E2
rom:
s_int:  call s_in               ; 0x0038 jumps here from the first menu on (w_menu)
s_play: call s_in               ; 0xC38C DI, PUSH AF, PUSH HL jumps here
s_wait: call s_in               ; CALL over LD BC,0x82DC, the inner loop of each of the three waits
s_turn: call s_in               ; CALL over DEC L, JR NZ, the end of a turn of theirs
s_bon:  call s_in               ; 0xED02 CALL over LD BC,0x006E: the bonus page waits
s_cyc:  call s_in               ; 0xED0B JP over LD A,B, OR C, JR NZ,0xED05: a turn of its loop
s_quit: call s_in               ; 0xC37C CALL over LD HL,0xEE8E: the level ends, silence until the next begins
s_new:  call s_in               ; 0xE765 CALL over LD HL,0xF1FB: a new game
s_menu: call s_in               ; 0xE7CD CALL over IM 1, EI: the menu's interrupts
s_in:   di
        nextreg 0x50,MUPAGE
        jp m_in
s_out:  nextreg 0x50,255
        ret
s_outi: nextreg 0x50,255
        ei
        ret
rom_end:
        ASSERT rom_end <= 0x386E

; ==== the page =================================================================================================================
        ORG 0x0000              ; not-address: slot 0
page:
m_hl:   dw 0
m_way:  dw 0                    ; which way in: the address behind its CALL
m_sp:   dw 0
m_frame: dw 0                   ; the next frame of the tune
m_long: dw 0                    ; its frames
m_tune: db 0                    ; the tune in MUTUNE; 0: silence
m_spd:  db 0
m_sel:  db 0                    ; the NextReg that was chosen
m_on:   db 0                    ; 1: interrupts are on for a wait
; which tune plays where: the one table. nexclash/bomb_jack_music.py writes it
m_places: ds 5                  ; the five places
m_own:  db 0                    ; menu, high scores, names, bonus
m_over: db 0                    ; GAME OVER: played once, over the page behind it too

; every way in. The stack is the game's as it was before the way's CALL
m_in:   ld (m_hl),hl
        pop hl
        ld (m_way),hl
        ld (m_sp),sp
        ld sp,m_stack
        push af
        push bc
        push de
        ld bc,0x243B            ; the speed: a hook at 28 MHz may be what is interrupted
        in a,(c)
        ld (m_sel),a
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (m_spd),a
        nextreg 0x07,3
        nextreg 0x51,MUTUNE
        ld a,(m_way)
        sub low(s_play)
        ld l,a                  ; 0, 3, 6 ..
        ld h,0
        ld de,ways
        add hl,de
        jp (hl)
ways:   jp w_int
        jp w_play
        jp w_wait
        jp w_turn
        jp w_bon
        jp w_cyc
        jp w_quit
        jp w_new
        jp w_menu

; the registers but HL, and the speed, back; the stack is the game's
        MACRO BACK
        nextreg 0x51,255
        ld bc,0x243B
        ld a,(m_sel)
        out (c),a
        ld a,(m_spd)
        nextreg 0x07,a
        pop de
        pop bc
        pop af
        ld sp,(m_sp)
        ENDM

; ---- the menu begins: 0x0038 has its way in from now on. Not before: BASIC's own interrupts run until the game does, and the ROM is
; Sinclair's there ----
w_menu: nextreg 0x51,MUPAGE     ; this page at slot 1 too: the ROM's copy comes to slot 0, to be written
        jp .far+0x2000
.far:   nextreg 0x50,255
        ld bc,0x243B
        ld a,0x8C
        out (c),a
        inc b
        in a,(c)
        ld e,a
        nextreg 0x8C,0xC0       ; a write goes to the copy
        ld hl,s_int
        ld (0x0039),hl
        ld a,0xC3
        ld (0x0038),a
        ld a,e
        nextreg 0x8C,a
        nextreg 0x50,MUPAGE
        jp .near
.near:  BACK
        im 1
        ld hl,(m_hl)
        jp s_outi

; ---- 0x0038 ----
w_int:  ld a,(m_on)
        or a
        jr nz,.wait
        ld a,(m_tune)           ; a menu: its tune, once GAME OVER's is over
        ld hl,m_own
        cp (hl)
        jr z,.on
        inc hl
        cp (hl)
        jr z,.on
        ld a,(m_own)
        call start
.on:    call tick
        BACK
        ld hl,(m_hl)            ; the three instructions the way in stands on
        push af
        push hl
        ld hl,0x003D
        push hl
        ld hl,(0x5C78)
        jp s_out
.wait:  call tick               ; nothing of the ROM's: the game would find its keys and its clock changed
        BACK
        ld hl,(m_hl)
        jp s_outi

; ---- a frame of play ----
w_play: ld a,(m_tune)
        or a
        call z,place
        call tick
        BACK
        ld hl,(m_hl)
        push af
        push hl
        ld hl,0xC38F
        push hl
        ld hl,(m_hl)
        jp s_out

; ---- a wait: L counts its eight turns ----
w_wait: ld a,(m_hl)
        cp 8
        jr nz,.on               ; not its first
        ld hl,(m_sp)            ; whose: the address behind the site's CALL
        call peek
        ld a,l
        cp low(0xC35A)
        jr nz,.over
        call place
        jr .on
.over:  ld a,(m_over)
        call start
.on:    BACK
        ld bc,0x82DC
        jr w_on

w_bon:  ld a,(m_own)
        call start
        BACK
        ld bc,BONUSN
; interrupts on, in IM 1, until the wait is over
w_on:   push af
        ld a,1
        ld (m_on),a
        pop af
        im 1
        ld hl,(m_hl)
        jp s_outi

; ---- the waits' ends: what the game does next it does with interrupts off, as ever ----
        MACRO WAITED
        push af
        xor a
        ld (m_on),a
        pop af
        im 2
        ENDM
w_turn: BACK
        ld hl,(m_hl)
        dec l
        jr nz,.more
        WAITED
        jp s_out                ; back behind the site
.more:  ex (sp),hl              ; HL: the address behind the site's CALL
        push af
        add hl,-11              ; its loop's LD BC,0x82DC
        pop af
        ex (sp),hl
        jp s_outi

w_cyc:  ld bc,(m_stack-4)       ; the game's BC
        ld a,b
        or c
        jr z,.end
        BACK
        ld a,b
        or c
        ld hl,0xED05
        push hl
        ld hl,(m_hl)
        jp s_outi
.end:   BACK
        WAITED
        ld a,b
        or c
        ld hl,0xED0F            ; its RET
        push hl
        ld hl,(m_hl)
        jp s_out

; ---- silence ----
w_quit: call silent
        BACK
        ld hl,0xEE8E
        jp s_out
w_new:  call silent
        BACK
        ld hl,0xF1FB
        jp s_out

; HL = the word at HL in the game's memory
peek:   ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret

place:  ld a,(PLACE)
        dec a
        cp 5
        jr c,.ok
        xor a
.ok:    ld hl,m_places
        add hl,a
        ld a,(hl)
; A = a tune, from its first frame
start:  ld (m_tune),a
        ld e,a
        ld d,4
        mul d,e
        ld hl,tunes-4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (m_long),de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,TUNE
        call dzx0
        ld hl,0
        ld (m_frame),hl
        ret

silent: xor a
        ld (m_tune),a
mute:   ld e,0
        ld a,8
.v:     call ay
        inc a
        cp 11
        jr nz,.v
        ret
; register A = E
ay:     ld bc,0xFFFD            ; not-address
        out (c),a
        ld b,0xBF
        out (c),e
        ret

; the tune's next frame -> the AY
tick:   ld bc,0xBFFE            ; not-address: ENTER to H
        in a,(c)
        bit 4,a
        jr nz,.play
        ld b,0xFD               ; A to G
        in a,(c)
        bit 4,a
        jr z,mute
.play:  ld hl,(m_frame)
        ld de,TUNE
        add hl,de
        ld de,(m_long)
        xor a
.r:     push de
        ld e,(hl)
        cp 13
        jr nz,.w
        inc e                   ; the envelope's shape: 255 is not written, for writing it starts it anew
        jr z,.no
        dec e
.w:     call ay
.no:    pop de
        add hl,de
        inc a
        cp 14
        jr nz,.r
        ld hl,(m_frame)
        inc hl
        ld (m_frame),hl
        or a
        sbc hl,de
        ret c
        ld hl,0                 ; round again
        ld (m_frame),hl
        ld a,(m_tune)
        ld hl,m_over
        cp (hl)
        ret nz
        ld a,(m_own)            ; GAME OVER's plays once
        jp start

        INCLUDE "lib/dzx0.inc"

        ds 48
m_stack:
; frames and place of each tune, 1 to 7; the packed tunes behind them. The builder writes both
tunes:  ds 28
packed:

        SAVEBIN "bj_mrom.bin",rom,rom_end-rom
        SAVEBIN "bj_mus.bin",page,packed-page

; ---- "Atari ST music": five tunes on the Next's second AY, a frame every 50th of a second by the clock of 228 T states, whatever the game does.
; Their registers lie there frame by frame (nexclash/chase_hq_music.py): 744 frames a page, all of register 0 first, then all of register 1, up to 10.
; The game's own tune, on the title and at a stage's end, is worked through and does not go to its AY; its engine and siren step back (AY_OUT).
MU_FRAME EQU 307                                ; not-address: lines of the clock: 3.5 MHz / 228 / 50
T_ROWS  EQU 744                                 ; not-address: frames in a page
; a tune: its first frame, how many, the one that follows it (0: none). The Python side has the same numbers
T_TITLE EQU 1                                   ; not-address
T_DRIVE EQU 2                                   ; not-address
T_ARREST EQU 3                                  ; not-address
T_OVER  EQU 4                                   ; not-address
T_BRIEF EQU 5                                   ; not-address
T_LEN1  EQU 922                                 ; not-address
T_LEN2  EQU 3380                                ; not-address
T_LEN3  EQU 332                                 ; not-address
T_LEN4  EQU 724                                 ; not-address
T_LEN5  EQU 1843                                ; not-address
T_PAGES EQU (T_LEN1 + T_LEN2 + T_LEN3 + T_LEN4 + T_LEN5 + T_ROWS - 1) / T_ROWS ; not-address
        MACRO TUNE first_, frames_, then_
        db (first_) / T_ROWS
        dw 0xE000 + (first_) % T_ROWS           ; not-address: slot 7
        dw frames_
        db then_
        ENDM
m_tunes: TUNE 0,T_LEN1,T_TITLE
        TUNE T_LEN1,T_LEN2,T_DRIVE
        TUNE T_LEN1 + T_LEN2,T_LEN3,T_BRIEF
        TUNE T_LEN1 + T_LEN2 + T_LEN3,T_LEN4,0
        TUNE T_LEN1 + T_LEN2 + T_LEN3 + T_LEN4,T_LEN5,T_BRIEF
; which one: for a page (C = its door), for an update of the game
m_scr:  db T_TITLE,T_TITLE,0,T_BRIEF,T_BRIEF,T_BRIEF,T_TITLE,0
mus_scr: ld a,c
        ld hl,m_scr
        add hl,a
        ld a,(hl)
        or a
        ret z
        cp T_TITLE
        jr nz,mus_set
        ld a,(m_cur)                            ; the names after a game: its last tune goes on
        cp T_OVER
        ld a,T_TITLE
        jr nz,mus_set
        ld hl,(m_left)
        ld a,h
        or l
        ret nz
        ld a,T_TITLE
        jr mus_set
mus_game: ld c,0
        call say_ev
        ld a,(v_none)                         ; the game drives by itself
        or a
        ret nz
        ld a,(G_OVER)
        cp 2
        ld a,T_ARREST
        jr nc,mus_set
        ld a,(G_LATE)
        cp 2
        ld a,T_OVER
        jr nc,mus_set
        ld a,T_DRIVE
mus_set: ld hl,m_ev
        cp (hl)
        ret z
        ld (hl),a
        inc hl
        ld (hl),a
        ret
; the second AY's volumes 0; the first one is the one that is chosen afterwards, as before
mus_quiet: ld bc,0xFFFD
        ld a,0xFE
        out (c),a
        ld a,8
        ld e,0
.v:     out (c),a
        ld b,0xBF
        out (c),e
        ld b,0xFF
        inc a
        cp 11
        jr nz,.v
        ld a,b
        out (c),a
        ret
; A = the tune to begin with. One that plays already goes on
mus_start: ld hl,m_want
        ld (hl),0
        inc hl
        ld e,a
        cp (hl)
        jr nz,.new
        ld hl,(m_left)
        ld a,h
        or l
        ret nz
        ld hl,m_cur
.new:   ld (hl),e
        dec e
        ld d,6
        mul d,e
        ld hl,m_tunes
        add hl,de
        ld a,(p_tune)
        add a,(hl)
        ld (m_page),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (m_at),de
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (m_left),de
        ret
; is it time for a frame? POLL keeps the registers
mus_poll: ld a,(g_music)
        or a
        ret z
        call clock
        ld de,(m_next)
        or a
        sbc hl,de
        bit 7,h
        ret nz
        ld a,h
        cp 6                                    ; five frames late: they are left out
        jr c,.n
        add hl,de
        ex de,hl
.n:     ld hl,MU_FRAME
        add hl,de
        ld (m_next),hl
        ld a,(m_hit)                            ; is the noise over that the tune has stepped back for?
        or a
        jr z,.free
        call clock
        ld de,(m_until)
        or a
        sbc hl,de
        bit 7,h
        jr nz,.free
        xor a
        ld (m_hit),a
.free:
        ld a,0xFD                               ; G and H together open the menu in play, which knows the first AY only
        in a,(0xFE)
        ld e,a
        ld a,0xBF
        in a,(0xFE)
        or e
        and 0x10
        jp z,mus_quiet
        ld a,(m_want)
        or a
        call nz,mus_start
        ld hl,(m_left)
        ld a,h
        or l
        jr nz,.on
        ld a,(m_cur)
        or a
        ret z
        ld e,a                                  ; its end: the next one
        ld d,6
        mul d,e
        ld hl,m_tunes - 1
        add hl,de
        ld a,(hl)
        or a
        jp z,mus_quiet
        call mus_start
        ld hl,(m_left)
.on:    dec hl
        ld (m_left),hl
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        push af
        ld a,(m_page)
        nextreg 0x57,a
        ld hl,(m_at)
        ld bc,0xFFFD
        ld a,0xFE
        out (c),a
        xor a
.r:     out (c),a
        ld b,0xBF
        ld e,(hl)
        bit 3,a
        call nz,duck
        out (c),e
        ld b,0xFF
        add hl,T_ROWS
        inc a
        cp 11
        jr nz,.r
        ld a,b
        out (c),a
        pop af
        nextreg 0x57,a
        ld hl,(m_at)
        inc hl
        ld a,l
        cp (0xE000 + T_ROWS) & 255              ; not-address
        jr nz,.a
        ld a,h
        cp (0xE000 + T_ROWS) >> 8               ; not-address
        jr nz,.a
        ld hl,m_page
        inc (hl)
        ld hl,0xE000                            ; not-address
.a:     ld (m_at),hl
        ret

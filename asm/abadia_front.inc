; La Abadia del Crimen: the front end - the story scroll, the title screen, the controls page with Redefine keys - at the
; game's first update (Jon, 2026-12-09). Assembled at 0x0000: FRONT_PAGE is at slot 0 while it runs (fe_menu, the
; veneers), the code page at slot 1, banks 5 and 2 as the game has them (its key table), slots 6 and 7 borrowed for the
; art (6) and Layer 2 (7) and put back. Interrupts off. Everything it shows is the engine's
; (nexclash/abadia_del_crimen.py front_data, front_banks): the title screen and the controls page composed whole, the
; scroll's lines (rollers, the parchment's band), its text as masks of 2-bit coverage blended in the palettes' fixed
; colours, the smooth lettering's key names and prompts as mask records. On ENTER at the title: game_l2 (the game's
; Layer 2), slots 6 and 7 and the clock as they were.

SCREEN_PAGE EQU 58              ; pages 58-60: the title screen and the controls page, composed (256 x 192 colour
                                ; numbers each), zx0: a directory at the start (screen x 6 Layer 2 pages: page,
                                ; address at slot 6), then the streams (nexclash pack_screens)
SCR_TITLE EQU 0xC000            ; the title's entries
SCR_CTRL EQU 0xC000 + 18        ; the controls page's
ROWS_PAGE EQU 64                ; the scroll's lines, 256 bytes each: the top roller (FD_T), the parchment's band (64),
                                ; the bottom roller (FD_B)
MISC_PAGE EQU 69                ; palettes (the title's at 0, the scroll's at 0x200, the controls page's at 0x1000: 256
                                ; colours, 9-bit, two bytes each), the initial (32 x 32 at 0x400), the ornament (160 x 12
                                ; at 0x800, 0 transparent)
ITEXT_PAGE EQU 70               ; the story's masks: a row each 64 bytes (49 of 2-bit coverage from x 32, then its
                                ; colour: 0 none, else the first of its three fixed colours), 128 rows a page
CMASK_PAGE EQU 76               ; the controls page's mask records: a directory of 33 words (26 letters, ENTER, SPACE,
                                ; the last line, four prompts), each record: bytes a row, rows, x, the rows
MISC_CTRL_PAL EQU 0x1000
FRONT_DATA EQU 0x1000
FD_T    EQU FRONT_DATA + 0      ; the top roller's lines
FD_B    EQU FRONT_DATA + 1      ; the bottom roller's
FD_H    EQU FRONT_DATA + 2      ; the parchment's lines in the story (word): the language's text fits it
FD_END  EQU FRONT_DATA + 4      ; lines scrolled (word): the bottom roller stops near the screen's foot
FD_SPEED EQU FRONT_DATA + 6     ; frames a line of scroll
FD_HOLD EQU FRONT_DATA + 7      ; frames held at the end (word)
FD_NOVL EQU FRONT_DATA + 9      ; overlays
FD_PAUSE EQU FRONT_DATA + 16    ; (word) the pauses: (line scrolled, frames held) words, 0xFFFF at the end
FD_OVL  EQU FRONT_DATA + 18     ; (word) the overlays: (parchment line word, kind: 0 the initial, 1 the ornament; x)
FD_KEYS EQU FRONT_DATA + 30     ; 4 x (y, x): where each move's key name goes
FD_LASTY EQU FRONT_DATA + 40    ; the controls page's last line's y
TEXT_X0 EQU 32
C_INK   EQU 1                   ; the fixed colours: ink (1-3), red (4-6) over the parchment
C_RED   EQU 4

front:  ld bc,0x243B            ; the clock, slots 6 and 7 as they were
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (f_clk),a
        dec b
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (f_m6),a
        dec b
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (f_m7),a
        nextreg 0x07,3
        call f_intro
.t:     call f_title
        ld hl,f_tkeys
        call f_key
        cp 1
        jr z,.ctrl
        cp 2
        jr z,.story
!neg_fl2:
        call game_l2            ; ENTER: the game's Layer 2
        ld a,(f_m6)
        nextreg 0x56,a
        ld a,(f_m7)
        nextreg 0x57,a
!neg_front:
        ld a,(f_clk)
        nextreg 0x07,a
        ret
.ctrl:  call f_ctrl
        jr .t
.story: call f_intro
        jr .t

; f_key: HL = a list of (port high byte, bit mask, answer), 0 at the end. Waits for no key held, then for one of the
; list's. -> A = its answer. AF, BC, HL lost.
f_key:  call f_release
.s:     call f_tick             ; the intro's music a frame a frame while the key is awaited
        push hl
.l:     ld a,(hl)
        or a
        jr z,.n
        inc hl
        in a,(0xFE)
        and (hl)
        inc hl
        jr z,.y
        inc hl
        jr .l
.y:     ld a,(hl)
        pop hl
        ret
.n:     pop hl
        jr .s
f_tkeys: db 0xBF,0x01,0, 0xF7,0x01,1, 0xF7,0x02,2, 0   ; ENTER play, 1 controls, 2 the story
f_ckeys: db 0xBF,0x01,0, 0xF7,0x10,5, 0                ; ENTER back, 5 redefine

; f_pal: HL = a palette in MISC_PAGE (offset): Layer 2's second palette, shown. AF, B, HL lost.
f_pal:  nextreg 0x56,MISC_PAGE
        ld a,h
        add a,0xC0
        ld h,a
        nextreg 0x43,0x50
        nextreg 0x40,0
        ld b,0
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0x04
        nextreg 0x12,INTRO_BANK
        nextreg 0x16,0
        nextreg 0x17,0
        ret

; f_row: A = a Layer 2 row (0-191) -> slot 7 holds its page, D = its high byte, E = 0. AF lost.
f_row:  push af
        rlca
        rlca
        rlca
        and 7
        add a,INTRO_PAGE
        nextreg 0x57,a
        pop af
        and 31
        add a,0xE0
        ld d,a
        ld e,0
        ret

; f_src: A = one of the scroll's lines -> slot 6 holds its page, H = its high byte, L = 0. AF lost.
f_src:  push af
        rlca
        rlca
        rlca
        and 7
        add a,ROWS_PAGE
        nextreg 0x56,a
        pop af
        and 31
        add a,0xC0
        ld h,a
        ld l,0
        ret

; f_copy: A = a scroll line, (f_dst) = a Layer 2 row: the line copied there. AF, BC, DE, HL lost.
f_copy: call f_src
        ld a,(f_dst)
        call f_row
        ld bc,256
        ldir
        ret


; f_screen: HL = a screen's entries in SCREEN_PAGE (SCR_TITLE, SCR_CTRL): each of its 6 Layer 2 pages unpacked (dzx0,
; the code page's) from its stream there. AF, BC, DE, HL lost.
f_screen:
        ld c,INTRO_PAGE
        ld b,6
.c:     push bc
        nextreg 0x56,SCREEN_PAGE
        ld a,(hl)               ; the stream's page
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; and its address at slot 6
        inc hl
        push hl
        nextreg 0x56,a
        ld a,c
        nextreg 0x57,a
        ex de,hl
        ld de,0xE000
        call dzx0
        pop hl
        pop bc
        inc c
        djnz .c
        ret

; f_mblit: HL = a mask record (CMASK_PAGE at slot 6), D = y, E = x, C = the first of its three colours: each pixel the
; record covers (1-3) set to C + its coverage - 1. AF, BC, DE, HL lost.
f_mblit:
        ld a,(hl)
        ld (m_wb),a
        inc hl
        ld a,(hl)
        ld (m_h),a
        inc hl
        inc hl
        ld a,d
        ld (m_y),a
        ld a,e
        ld (m_x),a
        ld a,c
        dec a
        ld (m_c),a
.r:     ld a,(m_h)
        or a
        ret z
        dec a
        ld (m_h),a
        ld a,(m_y)
        call f_row
        ld a,(m_x)
        ld e,a
        ld a,(m_wb)
        ld b,a
.b:     ld a,(hl)
        inc hl
        call f_px4
        djnz .b
        ld a,(m_y)
        inc a
        ld (m_y),a
        jr .r

; f_px4: A = 4 pixels of coverage (2 bits each, the first in the top bits) at (DE): each covered pixel set to (m_c) +
; its coverage; E advanced by 4. AF, C lost.
f_px4:  ld c,4
.p:     rlca
        rlca
        push af
        and 3
        jr z,.n
        push hl
        ld hl,m_c
        add a,(hl)
        pop hl
        ld (de),a
.n:     inc e
        pop af
        dec c
        jr nz,.p
        ret

; ---- the story scroll: the whole scroll glides up a line a frame, stopping as each paragraph comes into view
f_intro:
        ld hl,0x200
        call f_pal
        ld hl,0
        ld (i_n),hl
        ld (i_step),hl
        xor a
        ld (i_s),a
        ld (f_arm),a
        ld hl,(FD_PAUSE)
        ld (i_pause),hl
        xor a
.f:     push af                 ; the first screen: the picture's lines 0-191
        ld (f_dst),a
        call f_iline
        pop af
        inc a
        cp 192
        jr nz,.f
.s:     call f_paused           ; a pause at this line?
        jr z,.done
        ld hl,(i_step)
        ld de,(FD_END)
        or a
        sbc hl,de
        jr nc,.h2
        ld a,(FD_SPEED)
        ld l,a
        ld h,0
        call f_wait
        jr z,.done
        ld a,(i_s)
        ld (f_dst),a
        call f_iline            ; the top row, next to come in at the foot: the picture's next line
        ld a,(i_s)
        inc a
        cp 192
        jr nz,.w
        xor a
.w:     ld (i_s),a
        nextreg 0x17,a
        ld hl,(i_step)
        inc hl
        ld (i_step),hl
        jr .s
.h2:    ld hl,(FD_HOLD)
        call f_wait
.done:  nextreg 0x17,0
        ret

; f_paused: if the next pause is at this line (i_step), hold its frames and move on to the next. -> Z: a key ended it.
; AF, BC, DE, HL lost.
f_paused:
        ld hl,(i_pause)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        and e
        inc a
        jr z,.no                ; 0xFFFF: no more
        push hl
        ld hl,(i_step)
        or a
        sbc hl,de
        pop hl
        jr nz,.no
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (i_pause),hl
        ex de,hl
!neg_pause:
        jp f_wait
.no:    or 1
        ret

; f_tick: a frame of the intro's music (f_music) when the raster has just passed line 192 since the last call; called
; from the loops that wait for a key. AF, BC lost (HL, DE kept).
f_tick: ld bc,0x243B
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld b,a
        ld a,(f_line)
        cp 192
        ld a,b
        ld (f_line),a
        ret nz
        cp 192
        ret z
        push hl
        push de
        call f_music
        pop de
        pop hl
        ret
; f_music: a frame of the intro's music (music.fe, MUSIC_PAGE at slot 7 for it, slot 7 put back). AF, BC, DE, HL lost.
f_music:
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x57,MUSIC_PAGE
        call music.fe
        pop af
        nextreg 0x57,a
        ret
; f_release: krelease (every key let go), the music going on meanwhile. AF, BC lost.
f_release:
        call f_tick
        xor a
        in a,(0xFE)
        cpl
        and 0x1F
        jr nz,f_release
        ret

; f_wait: HL frames (the raster's line 192 come and gone), or a key pressed after every key was let go (f_arm).
; -> Z: a key ended it. AF, BC, HL lost.
f_wait: ld a,h
        or l
        jr z,.d
        ld bc,0x243B
        ld a,0x1F
        out (c),a
        inc b
.a:     in a,(c)
        cp 192
        jr nz,.a
.b:     in a,(c)
        cp 192
        jr z,.b
        push hl
        call f_music            ; a frame of the intro's music (interrupts are off: the front end plays it)
        pop hl
        xor a
        in a,(0xFE)
        cpl
        and 0x1F
        jr z,.none
        ld a,(f_arm)
        or a
        jr z,.next
        xor a
        ret
.none:  ld a,1
        ld (f_arm),a
.next:  dec hl
        jr f_wait
.d:     or 1
        ret


; f_iline: the picture's line i_n into Layer 2's row (f_dst), then i_n + 1. The top roller's lines, the parchment's
; (its band again and again, the overlays and the text's masks over it), the bottom roller's, then black. AF, BC, DE,
; HL lost.
f_iline:
        ld hl,(i_n)
        inc hl
        ld (i_n),hl
        dec hl
        ld a,(FD_T)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        jr c,.top
        push hl                 ; the parchment's line, from its first
        ld de,(FD_H)
        or a
        sbc hl,de
        pop de
        jr c,.body
        ld a,(FD_B)
        ld e,a
        ld d,0
        push hl
        or a
        sbc hl,de
        pop hl
        jr c,.bot
        ld a,(f_dst)            ; past the scroll: black
        call f_row
        ld h,d
        ld l,e
        inc de
        ld (hl),0
        ld bc,255
        ldir
        ret
.top:   add hl,de               ; HL = the line, below FD_T
        ld a,l
        jp f_copy
.bot:   ld a,(FD_T)             ; the bottom roller's line L
        add a,64
        add a,l
        jp f_copy
.body:  ld (i_r),de             ; DE = the parchment's line
        ld a,e
        and 63
        ld b,a
        ld a,(FD_T)
        add a,b
        call f_copy
        call f_ovl
        ; fall into f_tmask

; f_tmask: the text's mask row for the parchment's line (i_r) over Layer 2's row (f_dst). AF, BC, DE, HL lost.
f_tmask:
        ld hl,(i_r)             ; page ITEXT_PAGE + r / 128, offset (r & 127) x 64
        ld a,l
        rla
        ld a,h
        rla
        add a,ITEXT_PAGE
        nextreg 0x56,a
        ld a,l
        and 127
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0xC000
        add hl,de
        push hl
        ld de,49
        add hl,de
        ld a,(hl)               ; its colour
        pop hl
        or a
        ret z
        dec a
        ld (m_c),a
        ld a,(f_dst)
        call f_row
        ld e,TEXT_X0
        ld b,49
.b:     ld a,(hl)
        inc hl
        call f_px4
        djnz .b
        ret

; f_ovl: the overlays' rows for the parchment's line (i_r): the initial (32 pixels, all drawn), the ornament (160, its
; 0s transparent). AF, BC, DE, HL lost.
f_ovl:  ld a,(FD_NOVL)
        ld (o_n),a
        ld hl,(FD_OVL)
.o:     ld a,(o_n)
        or a
        ret z
        dec a
        ld (o_n),a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (o_kind),a
        inc hl
        ld a,(hl)
        ld (o_x),a
        inc hl
        push hl
        ld hl,(i_r)
        or a
        sbc hl,de               ; the overlay's row
        jr c,.next
        ld a,h
        or a
        jr nz,.next
        ld a,(o_kind)
        or a
        ld a,l
        jr nz,.orn
        cp 32
        jr nc,.next
        ld l,a                  ; the initial: MISC 0x400 + row x 32
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0xC400
        add hl,de
        nextreg 0x56,MISC_PAGE
        ld a,(f_dst)
        call f_row
        ld a,(o_x)
        ld e,a
        ld bc,32
        ldir
        jr .next
.orn:   cp 12
        jr nc,.next
        ld l,a                  ; the ornament: MISC 0x800 + row x 160
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push hl
        add hl,hl
        add hl,hl
        pop de
        add hl,de
        ld de,0xC800
        add hl,de
        nextreg 0x56,MISC_PAGE
        ld a,(f_dst)
        call f_row
        ld a,(o_x)
        ld e,a
        ld b,160
.p:     ld a,(hl)
        or a
        jr z,.z
        ld (de),a
.z:     inc hl
        inc e
        djnz .p
.next:  pop hl
        jp .o

; ---- the title screen: composed whole
f_title:
        ld hl,0
        call f_pal
        ld hl,SCR_TITLE
        jp f_screen

; ---- the controls page: composed, the keys' names and its last line drawn over it; 5 redefines the keys
f_ctrl: ld hl,MISC_CTRL_PAL
        call f_pal
.d:     call f_page
        xor a
        call f_last
        ld hl,f_ckeys
        call f_key
        or a
        ret z                   ; ENTER: back to the title
        call f_redef
        jr .d

; f_page: the page, composed, and the keys' names. AF, BC, DE, HL lost.
f_page: ld hl,SCR_CTRL
        call f_screen
        ; fall into f_names

; f_names: each move's key (the game's table) by name at its place (FD_KEYS). AF, BC, DE, HL lost.
f_names:
        xor a
.m:     ld (f_nm),a
        ld l,a
        ld h,0
        add hl,hl
        ld de,redef_entries + 1 ; the move's letter entry (its Amstrad key number)
        add hl,de
        ld a,(hl)
        ld hl,SITE_LOCAL_KEY_TABLE
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)               ; row | bit << 3
        call f_kname            ; A = its record's number
        call f_rec              ; HL = the record
        ld a,(f_nm)
        add a,a
        ld e,a
        ld d,0
        push hl
        ld hl,FD_KEYS
        add hl,de
        ld d,(hl)               ; y
        inc hl
        ld e,(hl)               ; x
        pop hl
        ld c,C_INK
        call f_mblit
        ld a,(f_nm)
        inc a
        cp 4
        jr nz,.m
        ret

; f_last: A = 0 the page's last line, 1-4 that move's prompt: drawn at FD_LASTY in red. AF, BC, DE, HL lost.
f_last: add a,28
        call f_rec
        push hl
        inc hl
        inc hl
        ld e,(hl)               ; its x
        pop hl
        ld a,(FD_LASTY)
        ld d,a
        ld c,C_RED
        jp f_mblit

; f_rec: A = a record's number -> HL = the record (CMASK_PAGE at slot 6). AF lost.
f_rec:  nextreg 0x56,CMASK_PAGE
        add a,a
        ld l,a
        ld h,0xC0
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret

; f_kname: A = a table entry -> A = its name's record: 0-25 a letter, 26 ENTER, 27 SPACE. F, DE, HL lost.
f_kname:
        ld e,a
        and 7
        ld d,a
        add a,a
        add a,a
        add a,d
        ld d,a
        ld a,e
        rrca
        rrca
        rrca
        and 7
        add a,d
        ld e,a
        ld d,0
        ld hl,k_chars
        add hl,de
        ld a,(hl)
        cp 'e'
        ld e,26
        jr z,.k
        cp 's'
        ld e,27
        jr z,.k
        sub 'A'
        ret
.k:     ld a,e
        ret

; f_redef: a key for each move in turn, as the pause menu's Redefine keys (pz_redef): its prompt in the last line's
; place, Caps, Symbol, the digits and a key already given refused; both of the move's table entries written.
f_redef:
        call f_release
        xor a
        ld (f_mv),a
.mv:    call f_page
        ld a,(f_mv)
        inc a
        call f_last
.w:     call f_tick
        call kscan
        ld c,a
        inc a
        jr z,.w
        ld a,c
        or a
        jr z,.w
        cp 0x0F
        jr z,.w
        and 7
        cp 3
        jr z,.w
        cp 4
        jr z,.w
        ld hl,f_new
        ld a,(f_mv)
        or a
        jr z,.ok
        ld b,a
.dup:   ld a,(hl)
        cp c
        jr z,.w
        inc hl
        djnz .dup
.ok:    ld (hl),c
        ld a,(f_mv)
        add a,a
        ld e,a
        ld d,0
        ld hl,redef_entries
        add hl,de
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld hl,SITE_LOCAL_KEY_TABLE
        add hl,de
!neg_fredef:
        ld (hl),c
        ld e,a
        ld hl,SITE_LOCAL_KEY_TABLE
        add hl,de
        ld (hl),c
        call krelease
        ld a,(f_mv)
        inc a
        ld (f_mv),a
        cp 4
        jr nz,.mv
        ret

f_clk:  db 0
f_line: db 0                    ; f_tick: the raster's line at its last call
f_m6:   db 0
f_m7:   db 0
f_dst:  db 0
f_arm:  db 0
f_mv:   db 0                    ; f_redef's move
f_nm:   db 0                    ; f_names' move
f_new:  ds 4
m_wb:   db 0
m_h:    db 0
m_y:    db 0
m_x:    db 0
m_c:    db 0
o_n:    db 0
o_kind: db 0
o_x:    db 0
i_n:    dw 0
i_r:    dw 0
i_s:    db 0
i_step: dw 0
i_pause: dw 0

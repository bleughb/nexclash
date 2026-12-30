; Hero Quest (Gremlin 1991, 128K): heroes, monsters and the pointer as hardware sprites over the game's own room.
; Engine nexclash/hero_quest.py, facts games/hero_quest.md, places docs/sites/hero_quest.json (SITE_* names).
;
; The game draws the figures and the free-standing furniture of a room into a buffer in order of depth, copies the buffer to the
; screen and puts the background back. The hooks leave the figures out of the buffer and keep a list of them; furniture is drawn as
; ever and noted, too. At the copy each figure gets a set of six patterns from the ready pictures, less what furniture and boxes
; drawn after it cover (the game's own mask of them), and then the sprites change. The time that is left of what the game's
; drawing took is waited out there. A set stays in the pattern memory as long as its picture and what covers it are the same.
;
; Entries, exits and the wait: in the 128K ROM 1's keypad code (alt ROM image), which the game never runs. The rest: a page at
; slot 0 with its own stack, interrupts off (the interrupt handler sets the paging, and with it slot 0); a frame interrupt that came
; meanwhile is taken at the exit (hlib_late). R is the original's behind every hook.
; R: interrupts off: every hook turns them off at its entry (HLIB_IFF_DI) before HLIB_R_IN; the verify compares R.
        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_IFF_FIXED_R
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the first page of the pictures, ten a page, at slot 1
ROM_ORG EQU 0x3900                              ; not-address: in the keypad code of the 128K's ROM 1
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
NPIC    EQU 56                                  ; pictures
APAGE   EQU 10                                  ; pictures a page
SETLEN  EQU 768                                 ; not-address: bytes of a picture's six patterns
NSET    EQU 20                                  ; sets of six patterns in the sprite memory: ten on show, ten being made
MOSTFIG EQU 10                                  ; figures a pass; one more is drawn by the game
MOSTCOV EQU 16                                  ; pieces of furniture and boxes a pass
KEYLEN  EQU 8                                   ; a set's key: picture, x, y, what covers it (2), generation, 2 free
CURPAT  EQU 60                                  ; the pointer's pattern's name: behind the sets
CURKIND EQU 12                                  ; the pointer's sixteen colours
WIDEPIC EQU 32                                  ; dots of a set, and its lines:
HIGHPIC EQU 48
LINET   EQU 57                                  ; a video line in units of 4 T
LINES   EQU 311                                 ; video lines a frame
VIEWLEN EQU 5632                                ; not-address: bytes of the view
GAIN    EQU 122                                 ; units of 4 T a copied line saves
MOSTLINE EQU 120                                ; lines the hooks copy at most
ROUND   EQU 8                                   ; a round of the wait in units of 4 T
MAXDEBT EQU -6000                               ; units of 4 T that later passes make good for at most
; the hooks' own time beyond what they measure, in units of 4 T
OWN     EQU 163                                  ; any hook
OWNREC  EQU 98                                  ; a record's
OWNSHOW EQU 230                                 ; the copy's: both halves
OWNHIDE EQU 250                                 ; hiding all
OWNFULL EQU 0                                   ; kept in hand a pass
T_CUR   EQU 520                                 ; the pointer's drawing left out, in units of 4 T
; what the original's R gets from a site to where the game goes on, less the hook's own fetches (the verify measures it)
D_BEGIN EQU -28                                   ; not-address: R
D_FIG   EQU -30                                   ; not-address: R
D_GAME  EQU -28                                   ; not-address: R
D_CURS  EQU -59                                   ; not-address: R
D_CURG  EQU -29                                   ; not-address: R
D_SHOW  EQU 0                                   ; not-address: R
D_COMM  EQU -62                                   ; not-address: R
D_REST  EQU -29                                   ; not-address: R
D_CURO  EQU -29                                   ; not-address: R
D_ATTR  EQU -28                                   ; not-address: R
D_CLRS  EQU -28                                   ; not-address: R
D_CLRB  EQU -28                                   ; not-address: R
D_FILL  EQU -29                                   ; not-address: R
D_WHOLE EQU -27                                   ; not-address: R
D_MENU  EQU -27                                   ; not-address: R
D_BOX   EQU -28                                   ; not-address: R
D_PANEL EQU -27                                   ; not-address: R
D_BACK  EQU -28                                 ; not-address: R
D_FLOOR EQU -29                                   ; not-address: R
D_LATE  EQU -13                                 ; not-address: R: hlib_late_take's fetches, less the interrupt's own

        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
; the sites CALL these; what the site's own instruction did is done behind the hook
        MACRO HOOK n                            ; every register and flag kept
        push af
        ld a,n
        call enter
        pop af
        ENDM
t_begin: HOOK 0
        ld hl,SITE_LOCAL_ORDER_TABLE
        ret
t_rec:  HOOK 1
        ld l,(ix+6)
        ret
rec_out: pop af                                 ; the figure's drawing is left out: back to the loop
        inc sp
        inc sp
        ret
t_cur:  HOOK 2
        ld ix,SITE_LOCAL_POINTER_RECORD
        ret
cur_out: pop af
        ld ix,SITE_LOCAL_POINTER_RECORD
        inc sp
        inc sp
        ret
t_show: push hl                                 ; its place: the rounds to wait
        HOOK 3
        ex (sp),hl
        push af
t_wait: dec hl                                  ; 32 T a round, 6 fetches; interrupts as the game has them
        ld a,h
        or l
        nop
        nop
        jp nz,t_wait
        pop af
        pop hl
        HOOK 4                                  ; IX, HL and BC: where the game's copy goes on
        ret
t_rest: HOOK 5
        ld ix,SITE_LOCAL_RECORDS
        ret
t_curo: HOOK 6
        ld ix,SITE_LOCAL_POINTER_RECORD
        ret
t_attr: HOOK 7
        ld hl,HW_ATTR
        ret
t_clrs: HOOK 8
        ld hl,HW_SCREEN
        ret
t_clrb: HOOK 9
        ld hl,SITE_LOCAL_VIEWBUF
        ret
t_fill: HOOK 10
        ld ix,SITE_LOCAL_FILL_TABLE
        ret
t_whole: HOOK 11
        jp SITE_LOCAL_PAGE_IN
t_menu: HOOK 12
        jp SITE_LOCAL_PAGE_IN
t_box:  HOOK 13
        exx
        ld b,0x68                               ; not-address: the site's own LD B
        ret
t_panel: HOOK 14
        jp SITE_LOCAL_PANEL_COPY
t_back: HOOK 15
        ld hl,SITE_LOCAL_ATTR_STORE
        ret
t_floor: HOOK 16
        ld ix,SITE_LOCAL_FLOOR_WINDOWS
        ret

enter:  push af                                 ; the hook's number
        HLIB_IFF_DI
        nextreg 0x50,PG_HOOK
        jp slow
x_on:   nextreg 0x50,0xFF
        ei
        ret
x_off:  nextreg 0x50,0xFF
        nop
        ret
x_late: nextreg 0x50,0xFF
        jp hlib_late_take
HLIB_V_LATE EQU v_late
        DEFINE HLIB_LATE_LINES 311              ; not-address: the 128K's
        DEFINE HLIB_LATE_LINE 248
        INCLUDE "lib/hlib_late.asm"

; SD save (nexclash/sdengine.py). The game calls SA-BYTES and LD-BYTES with blocks without a header, and its load looks along the
; tape until the hero's name and number are the ones asked for; a load from the card gets the newest block of its flag and length.
; So each hero, by name and number, has a file of its own: SIGMAR-1.TAP (a letter or digit of the name as it is, else _). D (the
; block's length, high byte) 0: a hero's two blocks; else a quest tape's 1,024 bytes, in HEROQST.TAP.
; AF, BC, DE, HL and the other set as they were. Interrupts are off (the game's own DI).
card_sv: push af                                ; in place of CALL SA-BYTES
        call card_name
        pop af
        jp 0x04C6                               ; not-address: the module's jump in the alt ROM
card_ld: push af                                ; in place of JP LD-BYTES
        call card_name
        pop af
        jp 0x0562                               ; not-address: the module's jump in the alt ROM
card_name: push bc
        push de
        push hl
        ld bc,0x243B                            ; not-address: NextReg select; what slot 6 holds is kept
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        push af
        ld a,(card_page)
        nextreg 0x56,a
        ld a,d
        or a
        ld hl,card_quest
        ld de,(card_at)
        ld bc,13
        jr nz,.copy
        ld a,(SITE_LOCAL_HERO_SLOT)
        and 3
        ld c,a
        add a,a
        ld e,a
        ld d,0
        ld hl,SITE_LOCAL_HERO_NAMES             ; a line of text a hero: 3 bytes of codes, then the 6 of the name
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc de
        inc de
        inc de
        ex de,hl
        ld de,(card_at)
        ld b,6
.ch:    ld a,(hl)
        cp "0"
        jr c,.other
        cp "9" + 1
        jr c,.put
        cp "A"
        jr c,.other
        cp "Z" + 1
        jr c,.put
.other: ld a,"_"
.put:   ld (de),a
        inc hl
        inc de
        djnz .ch
        ld a,"-"
        ld (de),a
        inc de
        ld a,c
        add a,"1"
        ld (de),a
        inc de
        ld hl,card_type
        ld bc,5
.copy:  ldir
        pop af
        nextreg 0x56,a
        pop hl
        pop de
        pop bc
        ret
card_at: dw 0                                   ; stored by the build: the module's file name, its page in slot 6
card_page: db 0                                 ; stored by the build
card_type: db ".TAP",0
card_quest: db "HEROQST.TAP",0,0
rom_end:
        ASSERT rom_end <= 0x3C97                ; not-address: the end of the keypad code

        ORG 0x0000                              ; not-address: slot 0
HLIB_V_R EQU v_r
code:
        INCLUDE "lib/hlib_r.asm"

slow:   push af                                 ; P/V: the caller's interrupts
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        call hlib_late_mark                     ; what comes from here on is taken at the exit
        ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        push ix
        push iy
        ld hl,(v_sp)
        ld a,(hl)
        and 4                                   ; not-address: P/V
        ld (v_iff),a
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        add a,a
        ld hl,jumps
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,-OWN
        call pay
        jp (hl)
jumps:  dw h_begin,h_rec,h_cur,h_show,h_comm,h_rest,h_curo,h_attr,h_clrs,h_clrb,h_fill,h_whole,h_menu,h_box,h_panel,h_back,h_floor

; A = R's delta
exit:   call hlib_r_set
exit2:  call hlib_late_due
        ld b,0                                  ; interrupts off
        ld a,(v_iff)
.p_late:
        jr nc,.n
        or a
        jr z,.go
        ld b,2                                  ; on, and one came
        ld a,D_LATE & 127
        call hlib_r_add
        jr .go
.n:     or a
        jr z,.go
        inc b
.go:    ld a,b
        ld (v_exit),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(v_sp)
        pop af
        pop af
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ld a,(v_exit)
        dec a
        jp z,x_on
        jp m,x_off
        jp x_late

; v_bal += DE, held at the ends. BC, HL kept
pay:    push hl
        ld hl,(v_bal)
        or a
        adc hl,de
        jp po,.ok
        ld hl,32767                             ; not-address: the most
        bit 7,d
        jr z,.ok
        inc hl
.ok:    ld (v_bal),hl
        pop hl
        ret

; ---------------------------------------------------------------- a pass's drawing
h_begin:
        xor a
.p_begin:
        ld (v_n),a
        ld (v_c),a
        ld a,D_BEGIN & 127
        jp exit

; a record is drawn: IX = the record
h_rec:  ld e,(ix+10)
        ld d,(ix+11)
        ld hl,pic_lo                            ; the picture's number
        ld bc,NPIC
.f:     ld a,b
        or c
        jp z,.game
        ld a,e
        cpir
        jp nz,.game
        dec l
        set 6,l
        ld a,(hl)
        res 6,l
        inc l
        cp d
        jr nz,.f
        dec l
        ld a,l
        ld (v_pic),a
        set 7,l
        set 6,l
        ld a,(hl)                               ; its lines
        cp (ix+5)
        jp nz,.game
        ld a,(v_n)
        cp MOSTFIG
        jp nc,.game
        ld a,(ix+6)
        cp 2
        jr z,.t
        cp 3
        jp nz,.game
.t:     call left
        jp c,.game
        cp 4
        jp c,.game
        cp 229                                  ; not-address: x: the last whole place
        jp nc,.game
        dec a
        ld b,a                                  ; the picture's box: one dot more on each side
        ld a,(ix+3)
        cp 177                                  ; not-address: lines of the view and 1
        jp nc,.game
        sub (ix+5)
        jp c,.game
.p_y:
        add a,15
        ld c,a
        ld a,(v_n)
        inc a
        ld (v_n),a
        dec a
        add a,a
        add a,a
        ld hl,figs
        add hl,a
        ld a,(v_pic)
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        ld b,3                                  ; the game's mask of it covers the figures behind it
        ld a,FIGURE
        call note
; the time and the fetches left out
        ld a,(ix+6)
        cp 2
        ld bc,72 * 256 + 35                     ; not-address: T in units of 4, fetches
        ld hl,51 * 256 + 36                     ; not-address: T a line in units of 4, less a quarter; fetches a line
        jr z,.o
        call left
        and 7
        ld bc,88 * 256 + 44                     ; not-address
        jr z,.o
        ld bc,106 * 256 + 55                    ; not-address
        ld hl,94 * 256 + 76                     ; not-address
.o:     ld d,h
        ld e,(ix+5)
        push de
        mul d,e
        ld a,b
        add de,a
        ld a,(ix+5)                             ; 205 = 4 x 51 + 1, 378 = 4 x 94 + 2 T a line
        srl a
        bit 5,h                                 ; 51 has it, 94 has not
        jr z,.p
        srl a
.p:     add de,a
        call pay
        pop de
        ld d,l
        mul d,e
        ld a,e
        add a,c
        add a,D_FIG & 127
        ld hl,rec_out
        call goon
        ld de,-OWNREC
        call pay
        jp exit
; the game draws it: noted with what it covers
.game:  ld de,-OWNREC
        call pay
        ld a,(ix+6)
        cp 6
        jr nc,.no
        ld hl,widths
        add hl,a
        ld a,(hl)
        or a
        jr z,.no
        ld b,a
        xor a
        call note
        ld a,(v_n)
        ld (iy+7),a
.no:    ld a,D_GAME & 127
        jp exit

; record IX, B bytes a line, as a piece; A = FIGURE or 0. IY = its place
note:   ld (v_mark),a
        call room
        jr c,.full
        ld (iy+0),b
        call left
        ld c,a
        srl a
        srl a
        srl a
        ld (iy+1),a
        ld a,(ix+3)
        sub (ix+5)
        add a,16
        ld (iy+2),a
        ld a,(ix+5)
        ld (iy+3),a
        ld a,(ix+10)
        ld (iy+4),a
        ld a,(ix+11)
        ld (iy+5),a
        ld a,(ix+6)
        cp 3
        ld a,(v_mark)
        jr nz,.s
        ld a,c
        and 7
        ld c,a
        ld a,(v_mark)
        or c
.s:     ld (iy+6),a
        ld a,(v_n)                              ; a figure is counted already: its own number
        dec a
        ld (iy+7),a
        ret
.full:  ld iy,covs_old + MOSTCOV * 8            ; no place: into a spare one
        ret
FIGURE  EQU 0x40                                ; not-address: a piece's mark: a figure

; A = the record's left dot, CF: outside. Whole columns but for the shifted kind. E lost
left:   ld a,(ix+4)
        srl a
        ld e,a
        ld a,(ix+2)
        sub e
        ret c
        ld e,a
        ld a,(ix+6)
        cp 3
        ld a,e
        ret z
        and 0xF8
        ret

; IY = the next free place in the list of covers; CF: full (the figures then go without the cut)
room:   ld a,(v_c)
        cp MOSTCOV
        ccf
        ret c
        inc a
        ld (v_c),a
        dec a
        add a,a
        add a,a
        add a,a
        ld iy,covs
        ld d,0
        ld e,a
        add iy,de
        or a
        ret

; the hook goes on at HL. A kept
goon:   ex de,hl
        ld hl,(v_sp)
        inc hl
        inc hl
        inc hl
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ret

; the pointer is drawn: where it meets a figure as a sprite in front of it, elsewhere by the game, in the colours of the cells it is over
h_cur:  ld a,(v_n)
        or a
        jr z,.game
        ld ix,SITE_LOCAL_POINTER_RECORD
        ld a,(ix+4)
        srl a
        ld e,a
        ld a,(ix+2)
        sub e
        ld b,a
        and 0xFC
        ld (v_curx),a
        ld a,(ix+3)
        sub (ix+5)
        add a,16
        ld (v_cury),a
        ld c,a
        ld de,(v_curx)                          ; E
        ld a,(v_n)
        ld d,a
        ld hl,figs + 1
.f:     ld a,e                                  ; 16 x 8 dots against a figure's box
        sub (hl)
        inc hl
        jr nc,.r
        neg
        cp 16
        jr nc,.no
        jr .v
.r:     cp WIDEPIC
        jr nc,.no
.v:     ld a,c
        sub (hl)
        jr nc,.u
        neg
        cp 8
        jr c,.meets
        jr .no
.u:     cp HIGHPIC
        jr c,.meets
.no:    inc hl
        inc hl
        inc hl
        dec d
        jr nz,.f
.game:  ld a,D_CURG & 127
        jp exit
.meets: ld a,1
        ld (v_cur),a
; the picture's and mask's places as the game notes them in the record
        ld a,b
        and 4
        add a,a
        ld e,a
        add a,a
        add a,e
        ld hl,SITE_LOCAL_POINTER_PICTURE
        add hl,a
        ld (ix+10),l
        ld (ix+11),h
        ld de,48                                ; not-address: from its drawing to its mask
        add hl,de
        ld (ix+16),l
        ld (ix+17),h
        ld de,T_CUR
        call pay
        ld hl,cur_out
        call goon
        ld a,D_CURS & 127
        jp exit

h_rest: xor a                                   ; the background is back: no figure in the buffer
.p_rest:
        ld (v_n),a
        ld (v_c),a
.p_r:
        ld a,D_REST & 127
        jp exit
h_curo: xor a
        ld (v_cur),a
        ld a,D_CURO & 127
        jp exit

; ---------------------------------------------------------------- screens
h_box:  ld a,(v_n)                              ; a box over the room: IX = its place in the buffer, cells wide, cells high (less 2)
.p_box:
        or a
        jr z,.no
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        ld c,(ix+3)
        inc b
        inc b
        inc c
        inc c
        call rect
.no:    ld a,D_BOX & 127
        jp exit
h_panel: ld a,(v_n)
.p_panel:
        or a
        jr z,.no
        ld hl,8                                 ; not-address: the panel's place in the buffer
        ld bc,0x1008                            ; not-address: 16 cells wide, 8 high
        call rect
.no:    ld a,D_PANEL & 127
        jp exit
; HL = place in the buffer, B, C = cells wide, high: covers every figure in the list
rect:   call room
        jr c,.full
        ld (iy+0),b
        ld a,l
        and 31
        ld (iy+1),a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,16
        ld (iy+2),a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld (iy+3),a
        ld (iy+6),0x80                          ; not-address: a mark: all of it covers
        ld a,(v_n)
        ld (iy+7),a
        ret
.full:  xor a                                   ; no place to note it: no figure at all until the next pass
        ld (v_n),a
        ret

h_clrs: call hide                               ; the screen's dots are cleared
        call newroom
        ld a,D_CLRS & 127
        jp exit
h_clrb: call empty
        ld a,D_CLRB & 127
        jp exit
h_fill: call empty
        ld a,D_FILL & 127
        jp exit
h_whole: call empty                             ; a whole picture to screen and buffer
        call hide
        ld a,(SITE_LOCAL_PICTURE_LENGTH + 1)
        cp 0x1B                                 ; not-address: with its colours
        jr nz,.c
        xor a
        ld (v_black),a
.c:
        ld a,D_WHOLE & 127
        jp exit
h_menu: call empty
        call hide
        ld a,D_MENU & 127
        jp exit
h_attr: ld hl,(v_sp)                            ; one colour for the whole screen: A
        ld de,7
        add hl,de
        ld a,(hl)
        ld b,a
        rrca
        rrca
        rrca
        xor b
        and 7
        jr nz,.on
        ld a,1                                  ; ink = paper: nothing to be seen
        ld (v_black),a
        call sprites_off
        jr .x
.on:    call back
.x:     ld a,D_ATTR & 127
        jp exit
h_back: call back                               ; the room's colours come back
        ld a,D_BACK & 127
        jp exit
h_floor: call back                              ; the room's cells get the floor's colour
        ld a,D_FLOOR & 127
        jp exit
back:   ld a,(v_black)
        or a
        ret z
        xor a
        ld (v_black),a
        jp sprites_on

empty:  xor a                                   ; nothing in the buffer
        ld (v_n),a
        ld (v_c),a
        ld (v_cur),a
newroom: ld hl,v_gen                            ; what was cut is cut afresh
        inc (hl)
        ret nz
        ld hl,keys                              ; the count began again: no old key may look new
        ld b,NSET
        ld de,KEYLEN
.k:     ld (hl),0xFF
        add hl,de
        djnz .k
        ret

; ---------------------------------------------------------------- the copy: the figures' patterns
h_show: call getline
        ld (v_line),hl
        ld a,(v_n)
        or a
        jr z,.none
        ld a,(SITE_LOCAL_ROOM_COLOUR)
        ld hl,v_paper
        cp (hl)
        call nz,paper
        exx                                     ; the game's other registers
        push bc
        push de
        push hl
        call same                               ; the pieces of the last pass?
        call figures
        pop hl
        pop de
        pop bc
        exx
.none:  call attributes
        call getline
        ld de,(v_line)
        or a
        sbc hl,de
        jr nc,.l
        ld de,LINES
        add hl,de
.l:     ld d,LINET
        ld e,l
        mul d,e
        ld a,h                                  ; 256 lines and more: up to a frame
        or a
        jr z,.k
        ld a,d
        add a,LINET
        ld d,a
.k:     ld hl,0
        or a
        sbc hl,de
        ld de,-OWNSHOW
        add hl,de
        ex de,hl
        call pay
        ld hl,(v_bal)                           ; what is left is waited out
        ld de,-OWNFULL
        add hl,de
        ld bc,1
        bit 7,h
        jr nz,.debt
        ld de,ROUND * 2
        or a
        sbc hl,de
        jr c,.wait
        add hl,de
        ld b,3
        ex de,hl
        bsrl de,b
        ld b,d
        ld c,e
        ex de,hl
        ld hl,(v_bal)
        ld a,l
        and 7
        ld l,a
        ld h,0
        ld (v_bal),hl
        jr .wait
.debt:  ld de,MAXDEBT
        push hl
        or a
        sbc hl,de
        pop hl
        jp p,.wait
        ld (v_bal),de
.wait:  ld (v_wait),bc
        ld hl,(v_sp)
        ld de,8
        add hl,de
        ld (hl),c
        inc hl
        ld (hl),b
        ld a,D_SHOW & 127
        jp exit

; the wait is over: the sprites change
h_comm: ld a,(v_black)
        or a
        call z,sprites_on
; the copy's first lines, when the hooks owe time: at 28 MHz a line saves GAIN
        ld ix,SITE_LOCAL_LINE_TABLE
        ld hl,(v_bal)
        ld bc,VIEWLEN
        bit 7,h
        ld a,0
        jr z,.none
        or a
        ex de,hl
        ld hl,0
        sbc hl,de
        ld de,GAIN
.n:     inc a
        cp MOSTLINE
        jr z,.go
        or a
        sbc hl,de
        jr z,.go
        jr nc,.n
.go:    push af
        ld d,a
        ld e,GAIN
        mul d,e
        call pay
        pop af
        push af
        ld hl,SITE_LOCAL_VIEWBUF
        ld bc,VIEWLEN
.l:     ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        DUP 32
        ldi
        EDUP
        dec a
        jp nz,.l
        pop af
        jr .to
.none:  ld hl,SITE_LOCAL_VIEWBUF
.to:    ld (HSTACK - 8),ix
        ld (HSTACK - 6),hl
        ld (HSTACK - 2),bc
        ld d,a
        ld e,73                                 ; not-address: fetches of a line of the game's copy
        mul d,e
        push de
        ld a,(v_wait)                           ; the wait's own fetches: 6 a round
        neg
        ld d,a
        ld e,6
        mul d,e
        ld a,e
        pop de
        add a,e
        add a,D_COMM & 127
        and 127
        jp exit

; The sprites change by the Copper, all in one go: in a video line below the picture, so no figure is ever shown in two halves. The list:
; WAIT line 192 (or nothing, when it may be now), the first sprite, five registers a sprite, a number in NR 0x7F: done, HALT.
; A list that has not run yet is replaced: the next one writes every sprite either of them has.
; The sprites as the table says; the ones on show beyond it go. ATT holds v_make sprites
sprites_on:
        call shown
        ld a,(v_make)
        ld e,a
        cp d
        jr nc,.m
        ld a,d
.m:     or a
        ret z
        ld d,a                                  ; how many to write: the table is empty behind its end
        call list                               ; D sprites, E of them shown
        ld hl,ATT
.s:     ld a,0x35                               ; not-address: NextRegs of a sprite's five bytes
        out (c),a
        outinb
        inc a
        out (c),a
        outinb
        inc a
        out (c),a
        outinb
        inc a
        out (c),a
        outinb
        ld a,0x79                               ; not-address: the fifth, and on to the next sprite
        out (c),a
        outinb
        dec d
        jr nz,.s
        jr list_end
; no sprite on show; what was made stays ready
sprites_off:
        call shown
        ld a,d
        or a
        ret z
        ld e,0
        call list
        xor a
        ld h,0x38                               ; not-address: NextRegs: a sprite's fourth byte
        ld l,0x79                               ; not-address: its fifth, and on to the next sprite
.s:     out (c),h
        out (c),a
        out (c),l
        out (c),a
        dec d
        jr nz,.s
list_end:
        ld a,0x7F                               ; not-address: NextReg for a program's own use
        out (c),a
        ld a,(v_serial)
        out (c),a
        ld a,0xFF
        out (c),a
        out (c),a
        nextreg 0x62,0x40                       ; not-address: from the list's start, once
        ret
; D = the sprites that may be on show. BC, A lost
shown:  call listed
        ld a,(v_used)
        jr z,.x                                 ; the last list has run: its own
        ld d,a
        ld a,(v_most)
        cp d
        jr nc,.x
        ld a,d
.x:     ld (v_most),a
        ld d,a
        ret
; ZF: the last list has run. BC, A lost
listed: ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x7F                               ; not-address: NextReg for a program's own use
        out (c),a
        inc b
        in a,(c)
        ld bc,(v_serial)
        cp c
        ret
; a list begins: E sprites on show afterwards. BC = the port for its bytes; D, E kept
list:   push de
        call getline
        ld a,h
        or a
        jr nz,.big
        ld a,l
        cp 193                                  ; not-address: a line below the picture
        jr nc,.now
        ld a,e                                  ; nothing to come: also where the beam has not reached a figure yet, or is past them all
        or a
        jr nz,.wait
        push hl
        call listed
        pop hl
        jr nz,.wait                             ; what is on show is not known
        ld a,(v_seen)
        sub 3
        jr c,.past
        cp l
        jr nc,.now
.past:  ld a,(v_seen + 1)
        cp l
        jr c,.now
        jr .wait
.big:   ld a,l
        cp 300 - 256                            ; not-address: lines: enough left before the picture
        jr nc,.wait
.now:   ld b,0
        jr .go
.wait:
.p_wait:
        ld b,0x80
.go:    ld a,b
        nextreg 0x62,0                          ; not-address: the Copper stops
        nextreg 0x61,0
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld e,0x60                               ; not-address: NextReg: the list's bytes
        out (c),e
        inc b
        out (c),a                               ; WAIT line 192, or no operation
        rlca
        jr nc,.n
.p_line:
        ld a,192
.n:     out (c),a
        ld a,0x34                               ; not-address: NextReg: from sprite 0
        out (c),a
        xor a
        out (c),a
        ld hl,v_serial
        inc (hl)
        pop de
        ld a,e
        ld (v_used),a
        or a
        ret z
        ld hl,(v_top)
        ld (v_seen),hl
        ret
; no sprite on show and none waiting
hide:   ld de,-OWNHIDE
        call pay
        call sprites_off
        xor a
        ld (v_make),a
        ld hl,ATT
        ld de,ATT + 1
        ld bc,ATTLEN - 1
        ld (hl),a
        ldir
        ret

; the pieces against the last pass's: where one is another now, or gone, the sets it had a part in are made afresh
same:   ld a,(v_c)
        ld hl,v_cold
        ld b,(hl)                               ; the pieces then
        ld (hl),a
        ld c,a                                  ; and now
        ld a,b
        or a
        ret z                                   ; there were none: no set has any
        ld hl,covs
        ld de,covs_old
        exx
        ld de,0x8000                            ; not-address: the piece's bit, as in a key
        ld bc,0                                 ; the bits of the changed ones
        exx
.c:     push bc
        ld a,c
        or a
        jr z,.new                               ; gone
        push hl
        push de
        ld b,7                                  ; the eighth byte, the figures before it, shows in the keys' own bits
.b:     ld a,(de)
        cp (hl)
        jr nz,.d
        inc hl
        inc de
        djnz .b
        pop de
        pop hl
        jr .next
.d:     pop de
        pop hl
.new:   exx
        ld a,b
        or d
        ld b,a
        ld a,c
        or e
        ld c,a
        exx
.next:  pop bc
        add hl,8
        add de,8
        exx
        srl d
        rr e
        exx
        ld a,c
        or a
        jr z,.l
        dec c
.l:     djnz .c
        ld hl,covs
        ld de,covs_old
        ld a,(v_c)
        add a,a
        add a,a
        add a,a
        jr z,.k
        ld c,a
        ld b,0
        ldir
.k:     exx
        ld a,b
        or c
        ret z
        ld hl,keys + 3                          ; the pieces of each key
        ld e,NSET
.s:     ld a,(hl)
        and c
        ld d,a
        inc hl
        ld a,(hl)
        and b
        or d
        jr z,.n
        add hl,-4
        ld (hl),0xFF                            ; no picture has this number
        add hl,4
.n:     add hl,KEYLEN - 1
        dec e
        jr nz,.s
        ret

; every figure of the list gets its set
figures:
        ld hl,sets_new
        ld de,sets_vis
        ld bc,NSET
        ldir                                    ; what the last copy showed is on show
        ld hl,sets_new
        ld b,NSET
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        ld (v_i),a
.f:     call covered                            ; what covers it: v_mask; the key in v_key
        ld hl,keys                              ; is there a set of it?
        ld b,NSET
.k:     push hl
        ld de,v_key
        ld c,6
.b:     ld a,(de)
        cp (hl)
        jr nz,.n
        inc hl
        inc de
        dec c
        jr nz,.b
        pop hl
        ld a,NSET
        sub b
        jr .have
.n:     pop hl
        add hl,KEYLEN
        djnz .k
        call newset
        push af
        call make
        pop af
.have:  ld (v_set),a
        ld hl,sets_new
        add hl,a
        ld (hl),1
        ld a,(v_i)
        ld hl,figset
        add hl,a
        ld a,(v_set)
        ld (hl),a
        ld hl,v_i
        inc (hl)
        ld a,(v_n)
        cp (hl)
        jr nz,.f
        ret

; A = a set neither on show nor in this pass's list; its key = v_key
newset: ld a,(v_turn)
.t:     inc a
        cp NSET
        jr c,.i
        xor a
.i:     ld e,a
        ld hl,sets_new
        add hl,a
        ld a,(hl)
        add hl,NSET
.p_vis:
        or (hl)
        ld a,e
        jr nz,.t
        ld (v_turn),a
        ld d,a
        ld e,KEYLEN
        mul d,e
        ld hl,keys
        add hl,de
        ex de,hl
        ld hl,v_key
        ld bc,6
        ldir
        ret

; v_i's key: picture, and when something covers it x, y, which pieces, the generation
covered:
        ld a,(v_i)
        add a,a
        add a,a
        ld hl,figs
        add hl,a
        ld a,(hl)
        ld (v_key),a
        inc hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        ld (v_px),bc                            ; C = y, B = x
        ld de,0                                 ; the pieces that cover it, the first one in bit 15
        ld a,(v_c)
        or a
        jp z,.none
        push af
        ld iy,covs
        ld a,(v_key)
        or 0xC0
        ld l,a
        ld h,pic_lo >> 8
        ld a,(hl)
        add a,2
        ld (v_high),a
        ld a,b
        add a,25                                ; not-address: its 26 dots
        srl a
        srl a
        srl a
        inc a
        ld (v_end),a
        srl b
        srl b
        srl b                                   ; its first column
        ld a,(v_c)
.c:     push af
        ld a,(v_i)
        cp (iy+7)
        jr nc,.no                               ; drawn before the figure
        ld a,(v_end)
        dec a
        cp (iy+1)
        jr c,.no                                ; right of it
        ld a,(iy+1)
        add a,(iy+0)
        ld l,a
        ld a,(iy+6)
        and 7
        jr z,.w
        inc l                                   ; shifted: a column more
.w:     ld a,l
        dec a
        cp b
        jr c,.no                                ; left of it
        ld a,(v_high)
        add a,c
        dec a
        cp (iy+2)
        jr c,.no                                ; below it
        ld a,(iy+2)
        add a,(iy+3)
        jr c,.yes
        dec a
        cp c
        jr c,.no                                ; above it
.yes:   scf
        jr .bit
.no:    or a
.bit:   rl e
        rl d
        push de
        ld de,8
        add iy,de
        pop de
        pop af
        dec a
        jr nz,.c
        pop af
        neg
        add a,MOSTCOV
        ld b,a
        bsla de,b
.none:  ld (v_mask),de
        ld a,d
        or e
        ld hl,0
        jr z,.k
        ld hl,(v_px)
        ld a,(v_gen)
.k:     ld (v_key + 1),hl
        ld (v_key + 3),de
        ld (v_key + 5),a
        ret

; the patterns of picture v_key into set A
make:   ld d,a                                  ; its first pattern's name: 3 a set
        ld e,3
        mul d,e
        ld a,e
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_key)
        ld b,PG_PAT
.p:     cp APAGE
        jr c,.q
        sub APAGE
        inc b
        jr .p
.q:     ld d,a
        ld a,b
        nextreg 0x51,a
        ld e,SETLEN >> 8
        mul d,e
        ld h,e
        ld l,0
        ld de,SLOT1
        add hl,de
        ld de,(v_mask)
        ld a,d
        or e
        jr z,.send
        ld de,WORK
        ld a,SETLEN >> 4
.l:     DUP 16
        ldi
        EDUP
        dec a
        jp nz,.l
        nextreg 0x51,0xFF
        call cut
        ld hl,WORK
.send:  ld bc,0x005B
        ld a,SETLEN >> 5
.s:     DUP 32
        outinb
        EDUP
        dec a
        jp nz,.s
        nextreg 0x51,0xFF
        ret

; the dots of WORK that the pieces of v_mask cover: a figure's leave the room's floor colour, as the game's mask does; the others' are emptied
cut:    ld a,FIGURE
        ld hl,floor8
        call cut1
        xor a
        ld hl,wipe8
; the pieces of the kind A by the routine HL. COVER: 16 bytes a line, the box's columns from the sixth on, so a piece may stand out on both
; sides; bits of the dots that stay; every column all ones between two cuts
cut1:   ld (v_mark),a
        ld (.do1 + 1),hl
        ld (.do2 + 1),hl
        ld (.do3 + 1),hl
        ld (.do4 + 1),hl
        ld hl,0x00FF                            ; not-address: no line yet: first, behind the last
        ld (v_lo),hl
        ld de,(v_mask)
        ld iy,covs + 8 * (MOSTCOV - 1)          ; the last piece is in bit 0
.go:    srl d
        rr e
        jr nc,.n
        ld a,(v_mark)
        xor (iy+6)
        and FIGURE
        jr nz,.n
        push de
        call lay
        pop de
.n:     ld bc,-8
        add iy,bc
        ld a,d
        or e
        jr nz,.go
        ld a,(v_lo)
        ld c,a
        ld a,(v_hi)
        sub c
        ret c
        ret z
        ld ixl,a                                ; lines
        ld a,c                                  ; the first one in WORK: two patterns side by side
        swapnib
        and 15
        add a,WORK >> 8
        ld h,a
        ld a,c
        and 15
        add a,a
        add a,a
        add a,a
        ld l,a
        push hl
        exx
        pop hl
        ld d,pairs >> 8
        exx
        ld d,16
        ld e,c
        mul d,e
        ld hl,COVER + 5
        add hl,de
        ld a,(v_px + 1)
        and 7
        ld b,a                                  ; the box's left dot in its column
        ld c,0xFF
.line:  ld a,(hl)
        inc l
        and (hl)
        inc l
        and (hl)
        inc l
        and (hl)
        inc l
        and (hl)
        inc a
        jr z,.next
        add hl,-4
        ld d,(hl)
        ld (hl),c
        inc l
        ld e,(hl)
        bsla de,b
        ld a,d
.do1:   call wipe8
        ld d,(hl)
        ld (hl),c
        inc l
        ld e,(hl)
        bsla de,b
        ld a,d
.do2:   call wipe8
        exx
        ld a,l
        add a,128 - 8                           ; not-address: the pattern beside it
        ld l,a
        exx
        ld d,(hl)
        ld (hl),c
        inc l
        ld e,(hl)
        bsla de,b
        ld a,d
.do3:   call wipe8
        ld d,(hl)
        ld (hl),c
        inc l
        ld e,(hl)
        ld (hl),c
        bsla de,b
        ld a,d
.do4:   call wipe8
        exx
        ld a,l
        sub 128                                 ; not-address: back to the left pattern
        jr .step
.next:  exx
        ld a,l
        add a,8
.step:  ld l,a
        cp 128                                  ; not-address: a pattern's bytes
        jr nz,.r
        ld l,0
        inc h
.r:     exx
        ld de,12
        add hl,de
        dec ixl
        jp nz,.line
        ret

; eight dots at HL' (four bytes): those clear in A go. HL' behind them
wipe8:  exx
        cp 0xFF
        jr z,wipe_no
        or a
        jr z,.all
        DUP 4
        rlca
        rlca
        ld c,a
        and 3
        ld e,a
        ld a,(de)
        and (hl)
        ld (hl),a
        inc l
        ld a,c
        EDUP
        exx
        ret
.all:   DUP 4
        ld (hl),a
        inc l
        EDUP
        exx
        ret
wipe_no: inc l
        inc l
        inc l
        inc l
        exx
        ret
; the same, but a dot of the figure gets the outline's entry
floor8: exx
        cp 0xFF
        jr z,wipe_no
        or a
        jr z,.all
        DUP 4
        rlca
        rlca
        ld c,a
        and 3
        add a,4
        ld e,a
        ld a,(de)
        ld b,a                                  ; the two dots that go
        ld e,(hl)
        dec d
        ld a,(de)                               ; what they become
        inc d
        xor e
        and b
        xor e
        ld (hl),a
        inc l
        ld a,c
        EDUP
        exx
        ret
.all:   dec d
        DUP 4
        ld e,(hl)
        ld a,(de)
        ld (hl),a
        inc l
        EDUP
        inc d
        exx
        ret

; piece IY's mask into COVER
lay:    ld a,(v_px)                             ; the first line of both
        ld c,a
        ld a,(iy+2)
        sub c
        ld d,0                                  ; lines of the piece above the figure's box
        jr nc,.a
        neg
        ld d,a
        xor a
.a:     ld e,a                                  ; E = first line in the box
        ld a,(iy+3)
        sub d
        ret c
        ret z
        ld b,a                                  ; lines left of the piece
        ld a,(v_high)
        sub e
        ret c
        ret z
        cp b
        jr nc,.b
        ld b,a
.b:     ld a,(v_lo)
        cp e
        jr c,.c
        ld a,e
        ld (v_lo),a
.c:     ld a,e
        add a,b
        ld c,a
        ld a,(v_hi)
        cp c
        jr nc,.d
        ld a,c
        ld (v_hi),a
.d:     ld ixl,b                                ; lines
        ld b,d
        ld d,16
        mul d,e
        ld hl,COVER + 5
        add hl,de
        ld a,(v_px + 1)
        srl a
        srl a
        srl a
        ld c,a
        ld a,(iy+1)
        sub c                                   ; the piece's first column, seen from the box's (may be negative)
        bit 7,(iy+6)
        jr nz,.all
        add a,l
        ld l,a
        push hl
        exx
        pop de
        ld h,SITE_LOCAL_MASK_TABLE >> 8
        ld c,12
        exx
        ld d,b                                  ; the piece's bytes on that line
        ld e,(iy+0)
        mul d,e
        ld l,(iy+4)
        ld h,(iy+5)
        add hl,de
        MACRO COVERED                           ; byte A of the piece
        exx
        ld l,a
        ld a,(de)
        and (hl)
        ld (de),a
        inc e
        exx
        ENDM
        ld a,(iy+6)
        and 7
        jr z,.whole
        ld b,a
.s:     ld d,(hl)                               ; shifted: four bytes made of three
        inc hl
        ld e,(hl)
        bsrl de,b
        ld a,d
        COVERED
        ld a,e
        COVERED
        ld d,(hl)
        inc hl
        ld e,(hl)
        bsrl de,b
        ld a,e
        COVERED
        ld d,(hl)
        inc hl
        ld e,0
        bsrl de,b
        ld a,e
        COVERED
        exx
        ld a,c
        add de,a
        exx
        dec ixl
        jr nz,.s
        ret
.whole: ld a,16
        sub (iy+0)
        exx
        ld c,a
        exx
.w:     ld b,(iy+0)
.w1:    ld a,(hl)
        inc hl
        COVERED
        djnz .w1
        exx
        ld a,c
        add de,a
        exx
        dec ixl
        jr nz,.w
        ret
; a box: whole bytes
.all:   ld b,(iy+0)
        or a
        jp p,.r2
.l2:    dec b
        ret z
        inc a
        jr nz,.l2
.r2:    ld c,a
        add a,l
        ld l,a
        ld a,5
        sub c
        ret c
        ret z
        cp b
        jr nc,.m2
        ld b,a
.m2:    ld c,b
        xor a
.o2:    ld b,c
        push hl
.i2:    ld (hl),a
        inc l
        djnz .i2
        pop hl
        ld de,16
        add hl,de
        dec ixl
        jr nz,.o2
        ret

; the list as sprites, the pointer behind them all: ATT, v_make
attributes:
        ld de,ATT
        ld hl,0x00FF                            ; not-address: L = the first line, H = the last
        ld (v_top),hl
        ld a,(v_n)
        or a
        jp z,.cur
        ld b,a
        ld ix,figs
        ld iy,figset
.f:     push bc
        ld l,(ix+0)
        ld h,pic_lo >> 8
        set 7,l
        ld a,(hl)
        ld (v_kind),a
        ld a,(ix+2)
        ld hl,v_top
        cp (hl)
        jr nc,.a
        ld (hl),a
.a:     add a,HIGHPIC
        inc hl
        cp (hl)
        jr c,.b
        ld (hl),a
.b:     ld a,(iy+0)
        ld h,a
        ld l,3
        push de
        ex de,hl
        mul d,e
        ld a,e
        pop de
        or 0xC0                                 ; shown, with a fifth byte
        ld c,a
        ld hl,spots
        ld b,6
.s:     push bc
        ld a,(ix+1)
        add a,(hl)                              ; x of the piece and 32: the ninth bit beside the colours
        inc hl
        ld (de),a
        inc de
        ld a,(v_kind)
        adc a,0
        ld b,a
        ld a,(ix+2)
        add a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,(hl)                               ; which half of the name
        inc hl
        ld (de),a
        inc de
        pop bc
        bit 6,a
        jr z,.e
        inc c
.e:     djnz .s
        ld bc,4
        add ix,bc
        inc iy
        pop bc
        djnz .f
.cur:   ld a,(v_n)
        ld h,a
        ld l,6
        ex de,hl
        mul d,e
        ex de,hl
        ld a,(v_cur)
        or a
        jr z,.end
        inc l
        ld a,(v_curx)
        add a,32
        ld (de),a
        inc de
        ld a,CURKIND << 4
        adc a,0
        ld b,a
        ld a,(v_cury)
        push hl
        ld hl,v_top
        cp (hl)
        jr nc,.c
        ld (hl),a
.c:     add a,16
        inc hl
        cp (hl)
        jr c,.d
        ld (hl),a
.d:     pop hl
        sub 16
        add a,32
        ld (de),a
        inc de
        ld c,0x80
        jr nc,.y
        inc c
.y:     ld a,b
        ld (de),a
        inc de
        ld a,0xC0 | CURPAT
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
.end:   ld a,(v_make)                           ; empty what the last table had more
        ld c,a
        ld a,l
        ld (v_make),a
        ld a,(v_used)
        cp c
        jr nc,.g
        ld a,c
.g:     sub l
        ret c
        ret z
        ld b,a
        xor a
.z:     DUP 5
        ld (de),a
        inc de
        EDUP
        djnz .z
        ret

; the room's floor colour (A) as every kind's outline
paper:  ld (hl),a
        rrca
        rrca
        rrca
        and 15
        ld hl,papers
        add hl,a
        ld e,(hl)
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld a,(v_out)                            ; 0: a paint file has colours of its own
        or a
        jr z,.x
        ld a,OUTLINE
        ld b,CURKIND + 1
.k:     nextreg 0x40,a
        ld d,a
        ld a,e
        nextreg 0x41,a
        ld a,d
        add a,16
        djnz .k
.x:     nextreg 0x43,0
        ret
OUTLINE EQU 4                                   ; the outline's entry of a kind's sixteen

; HL = the video line
getline: ld bc,HW_PORT_NEXT_REG_SELECT
.l:     ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld l,a
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        cp h
        jr nz,.l
        ret

; ---------------------------------------------------------------- tables
widths: db 2,0,3,3,5,6                          ; bytes a line by the record's kind of drawing; 1 draws nothing
spots:  db 32,32,0x80, 48,32,0xC0, 32,48,0x80, 48,48,0xC0, 32,64,0x80, 48,64,0xC0      ; not-address: x, y, fifth byte
; the ULA's eight paper colours, dark and bright, as the Next shows them
papers: db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6, 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF     ; not-address: RRRGGGBB
        ALIGN 256
floors: ; what two dots of a figure become under the mask of one in front of it: the outline's entry
.v = 0
        DUP 256
        db (OUTLINE << 4) * (.v >= 16) * -1 | OUTLINE * ((.v & 15) != 0) * -1
.v = .v + 1
        EDUP
pairs:  db 0x00,0x0F,0xF0,0xFF, 0xFF,0xF0,0x0F,0x00     ; not-address: what stays of two dots, and what goes
v_out:  db 1                                    ; data: the outline takes the room's colour
        ALIGN 256
pic_lo: ds 64                                   ; the pictures' addresses, low bytes; high bytes; 16 x kind; lines (stored by the build)
pic_hi: ds 64
pic_kind: ds 64
pic_high: ds 64
code_end:

; ---------------------------------------------------------------- work
v_r:    ds 3
v_speed: db 0
v_late: dw 0
v_sp:   dw 0
v_iff:  db 0
v_exit: db 0
v_bal:  dw 0
v_line: dw 0
v_wait: dw 0
v_n:    db 0                                    ; figures in the buffer
v_c:    db 0                                    ; pieces in the buffer
v_mark: db 0
v_cold: db 0                                    ; pieces of the last list
v_high: db 0                                    ; lines of the figure's box, the column behind its last
v_end:  db 0
v_lo:   db 0                                    ; the lines of it that are covered
v_hi:   db 0
v_cur:  db 0                                    ; the pointer is in the buffer
v_curx: db 0
v_cury: db 0
v_black: db 0                                   ; 1: the screen's ink is its paper
v_paper: db 0
v_gen:  db 0
v_make: db 0                                    ; sprites in ATT
v_used: db 0                                    ; sprites on show after the last list
v_most: db 0                                    ; the most that may be on show until it has run
v_serial: db 0                                  ; the last list's number
v_top:  db 0                                    ; the first line of what the table shows, and the last
v_low:  db 0
v_seen: dw 0                                    ; the same of the last list
v_turn: db 0
v_i:    db 0
v_set:  db 0
v_pic:  db 0
v_kind: db 0
v_px:   dw 0                                    ; y, x of the figure's box
v_mask: dw 0
v_key:  ds KEYLEN
figs:   ds MOSTFIG * 4                          ; picture, x, y of the box, free
figset: ds MOSTFIG
covs:   ds MOSTCOV * 8                          ; bytes wide, column, line, lines, picture (2), shift (0x80: a box), figures before it
covs_old: ds MOSTCOV * 8 + 8                    ; and a spare place
keys:   ds NSET * KEYLEN,0xFF                   ; not-address: no set holds anything
sets_new: ds NSET                               ; 1: a set of the list made last
sets_vis: ds NSET                               ; 1: a set on show
ATT:    ds (MOSTFIG * 6 + 1) * 5
ATTLEN  EQU $ - ATT
        ALIGN 256
COVER:  ds HIGHPIC * 16,0xFF                    ; not-address: nothing covered
WORK:   ds SETLEN
work_end:
        ASSERT work_end <= HSTACK - 64
        ASSERT NSET * 3 <= CURPAT
        ASSERT low pairs == 0

        ORG SETUP_ORG
setup:  nextreg 0x51,PG_PAT                     ; the pointer's pattern lies behind the first page's pictures
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,CURPAT
        out (c),a
        ld hl,SLOT1 + APAGE * SETLEN
        ld bc,0x805B                            ; not-address: a pattern's 128 bytes to port 0x5B
.p:     ld a,(hl)
        inc hl
        out (0x5B),a
        djnz .p
        nextreg 0x51,0xFF
        nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0                                  ; 256 entries, two bytes each
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x43,0x00
        xor a
        ld b,128                                ; not-address: sprites
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        nextreg 0x62,0                          ; not-address: the Copper stopped; no list has run
        nextreg 0x7F,0                          ; not-address: a program's own NextReg
        nextreg 0x1C,2
        nextreg 0x19,0                          ; sprites in the screen area alone
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
colours: ds 512                                 ; stored by the build
setup_end:

        SAVEBIN "hq_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "hq_code.bin",code,work_end-code
        SAVEBIN "hq_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

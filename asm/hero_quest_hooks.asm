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
ROUND   EQU 8                                   ; a round of the wait in units of 4 T
MAXDEBT EQU -6000                               ; units of 4 T that later passes make good for at most
; the hooks' own time beyond what they measure, in units of 4 T
OWN     EQU 121                                  ; any hook
OWNREC  EQU 65                                  ; a record's
OWNSHOW EQU 230                                 ; the copy's: both halves
OWNFULL EQU 0                                   ; kept in hand a pass
T_CUR   EQU 520                                 ; the pointer's drawing left out, in units of 4 T
; what the original's R gets from a site to where the game goes on, less the hook's own fetches (the verify measures it)
D_BEGIN EQU -28                                   ; not-address: R
D_FIG   EQU -30                                   ; not-address: R
D_GAME  EQU -28                                   ; not-address: R
D_CURS  EQU -59                                   ; not-address: R
D_CURG  EQU -29                                   ; not-address: R
D_SHOW  EQU 0                                   ; not-address: R
D_COMM  EQU -60                                   ; not-address: R
D_REST  EQU -29                                   ; not-address: R
D_CURO  EQU -29                                   ; not-address: R
D_ATTR  EQU -28                                   ; not-address: R
D_CLRS  EQU -28                                   ; not-address: R
D_CLRB  EQU -28                                   ; not-address: R
D_FILL  EQU -29                                   ; not-address: R
D_WHOLE EQU -27                                   ; not-address: R
D_MENU  EQU -27                                   ; not-address: R
D_BOX   EQU -57                                   ; not-address: R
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
        HOOK 4
        ld ix,SITE_LOCAL_LINE_TABLE
        ret
t_rest: HOOK 5
        ld ix,SITE_LOCAL_RECORDS
        ret
t_curo: HOOK 6
        ld ix,SITE_LOCAL_POINTER_RECORD
        ret
t_attr: HOOK 7
        ld hl,0x5800
        ret
t_clrs: HOOK 8
        ld hl,0x4000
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
        call room
        jr c,.no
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
        ld a,0
        jr nz,.s
        ld a,c
        and 7
.s:     ld (iy+6),a
        ld a,(v_n)
        ld (iy+7),a
.no:    ld a,D_GAME & 127
        jp exit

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

; the pointer is drawn: over a room with figures as a sprite, elsewhere by the game
h_cur:  ld a,(v_n)
        or a
        ld a,D_CURG & 127
        jp z,exit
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
        ld a,1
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
        ld (v_n),a
        ld (v_c),a
        ld a,D_REST & 127
        jp exit
h_curo: xor a
        ld (v_cur),a
        ld a,D_CURO & 127
        jp exit

; ---------------------------------------------------------------- screens
h_box:  ld a,(v_n)                              ; a box over the room: IX = its place in the buffer, cells wide, cells high (less 2)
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
        call same                               ; the furniture of the last pass?
        call figures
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
        ld hl,0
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
        ld a,(v_wait)                           ; the wait's own fetches: 6 a round
        neg
        ld d,a
        ld e,6
        mul d,e
        ld a,e
        add a,D_COMM & 127
        and 127
        jp exit

; the sprites as the table says; the ones on show beyond it go. ATT holds v_make sprites
sprites_on:
        ld a,(v_make)
        ld e,a
        ld a,(v_used)
        ld d,a
        cp e
        jr nc,.m
        ld a,e
.m:     or a
        ret z
        ld b,a                                  ; how many to write
        ld a,e
        ld (v_used),a
        ld hl,ATT                               ; empty behind its end
        push bc
        ld bc,0x303B
        xor a
        out (c),a
        pop de                                  ; D = the count
        ld bc,0x0057
        ld a,d
.s:     outinb
        outinb
        outinb
        outinb
        outinb
        dec a
        jr nz,.s
        ret
; no sprite on show; what was made stays ready
sprites_off:
        ld a,(v_used)
        or a
        ret z
        ld d,a
        xor a
        ld (v_used),a
        ld bc,0x303B
        out (c),a
        ld bc,0x0057
        ld a,d
        ld de,0
.s:     out (c),e
        out (c),e
        out (c),e
        out (c),e
        out (c),e
        dec a
        jr nz,.s
        ret
; no sprite on show and none waiting
hide:   call sprites_off
        xor a
        ld (v_make),a
        ld hl,ATT
        ld de,ATT + 1
        ld bc,ATTLEN - 1
        ld (hl),a
        ldir
        ret

; the covers against the last pass's: another list, another generation
same:   ld a,(v_c)
        ld hl,v_cold
        cp (hl)
        jr nz,.new
        or a
        ret z
        ld c,a
        ld hl,covs
        ld de,covs_old
.c:     ld b,7                                  ; the eighth byte is the figures before it: not the piece's own
.b:     ld a,(de)
        cp (hl)
        jr nz,.new
        inc hl
        inc de
        djnz .b
        inc hl
        inc de
        dec c
        jr nz,.c
        ret
.new:   ld a,(v_c)
        ld (v_cold),a
        ld hl,covs
        ld de,covs_old
        ld bc,MOSTCOV * 8
        ldir
        jp newroom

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
        ld de,0                                 ; the pieces that cover it, the last one in bit 0
        ld a,(v_c)
        or a
        jr z,.none
        push af
        ld iy,covs
        srl b
        srl b
        srl b                                   ; its first column of five
.c:     push af
        ld a,(v_i)
        cp (iy+7)
        jr nc,.no                               ; drawn before the figure
        ld a,(iy+1)
        sub 5
        jr c,.l
        cp b
        jr nc,.no                               ; right of it
.l:     ld a,(iy+1)
        add a,(iy+0)
        ld l,a
        ld a,(iy+6)
        or a
        jr z,.w
        jp m,.w
        inc l                                   ; shifted: a column more
.w:     ld a,l
        dec a
        cp b
        jr c,.no                                ; left of it
        ld a,(iy+2)
        sub HIGHPIC
        jr c,.y
        cp c
        jr nc,.no                               ; below it
.y:     ld a,(iy+2)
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
        ld bc,0x303B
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

; the dots of WORK that the pieces of v_mask cover are emptied
cut:    ld hl,COVER
        ld de,COVER + 1
        ld bc,HIGHPIC * 5 - 1
        ld (hl),0
        ldir
        ld a,(v_c)
        ld de,(v_mask)
        ld iy,covs + 8 * (MOSTCOV - 1)
; the last piece is in bit 0
        neg
        add a,MOSTCOV
        jr z,.go
        ld b,a
        push de
        ld de,-8
.b:     add iy,de
        djnz .b
        pop de
.go:    srl d
        rr e
        jr nc,.n
        push de
        push iy
        call lay
        pop iy
        pop de
.n:     ld bc,-8
        add iy,bc
        ld a,d
        or e
        jr nz,.go
; COVER is laid on columns, WORK on the picture's own left dot
        ld a,(v_px + 1)
        and 7
        ld b,a                                  ; dots to the left
        ld ix,COVER
        ld hl,WORK
        ld c,HIGHPIC
.line:  ld a,(ix+0)
        or (ix+1)
        or (ix+2)
        or (ix+3)
        or (ix+4)
        jr z,.next
        push hl
        ld d,(ix+0)
        ld e,(ix+1)
        bsla de,b
        ld a,d
        call wipe
        ld d,(ix+1)
        ld e,(ix+2)
        bsla de,b
        ld a,d
        call wipe
        ld a,l
        add a,128 - 8                           ; not-address: the pattern beside it
        ld l,a
        ld d,(ix+2)
        ld e,(ix+3)
        bsla de,b
        ld a,d
        call wipe
        ld d,(ix+3)
        ld e,(ix+4)
        bsla de,b
        ld a,d
        call wipe
        pop hl
.next:  ld de,5
        add ix,de
        ld a,l
        add a,8
        ld l,a
        cp 128                                  ; not-address: a pattern's bytes
        jr nz,.r
        ld l,0
        inc h
.r:     dec c
        jp nz,.line
        ret

; eight dots at HL (four bytes): those set in A go. HL behind them; DE lost
wipe:   or a
        jr nz,.w
        add hl,4
        ret
.w:     push bc
        ld b,4
        ld d,pairs >> 8
.p:     rlca
        rlca
        ld c,a
        and 3
        add a,pairs & 255
        ld e,a
        ld a,(de)
        and (hl)
        ld (hl),a
        inc hl
        ld a,c
        djnz .p
        pop bc
        ret

; piece IY's covering dots into COVER: a byte a column, five columns from the figure's first, HIGHPIC lines from its first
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
        ld a,HIGHPIC
        sub e
        ret c
        ret z
        cp b
        jr nc,.b
        ld b,a
.b:     ld a,b
        ld (v_rows),a
        ld a,(iy+0)
        ld (v_wide),a
        ld a,d
        ld (v_skip),a
; the place in COVER of the box's first column on that line
        ld d,5
        mul d,e
        ld hl,COVER
        add hl,de
        ld (v_to),hl
        ld a,(v_px + 1)
        srl a
        srl a
        srl a
        ld c,a
        ld a,(iy+1)
        sub c
        ld (v_col),a                            ; the piece's first column, seen from the box's (may be negative)
        bit 7,(iy+6)
        jp nz,.all
        ld a,(v_skip)                           ; the piece's bytes on that line
        ld d,a
        ld e,(iy+0)
        mul d,e
        ld l,(iy+4)
        ld h,(iy+5)
        add hl,de
.line:  push hl
        ld a,(iy+6)
        or a
        jr z,.whole
; shifted: four bytes made of three
        ld b,a
        ld a,(hl)
        inc hl
        ld d,0
        ld e,a
        push af
        ld a,8
        sub b
        ld b,a                                  ; to the left by 8 - s: high bytes
        bsla de,b
        ld a,d
        ld (lbuf),a
        pop de
        ld e,(hl)
        inc hl
        bsla de,b
        ld a,d
        ld (lbuf + 1),a
        dec hl
        ld d,(hl)
        inc hl
        ld e,(hl)
        bsla de,b
        ld a,d
        ld (lbuf + 2),a
        ld d,(hl)
        ld e,0
        bsla de,b
        ld a,d
        ld (lbuf + 3),a
        ld hl,lbuf
        ld b,4
        jr .cols
.whole: ld b,(iy+0)
.cols:  ld a,(v_col)
        ld c,a
        ld de,(v_to)
        ld a,c
        or a
        jp p,.right
.left:  inc hl                                  ; columns left of the box
        dec b
        jr z,.done
        inc c
        jr nz,.left
        jr .put
.right: add de,a
.put:   ld a,5                                  ; columns left in the box
        sub c
        jr z,.done
        jr c,.done
        cp b
        jr nc,.m
        ld b,a
.m:     push hl
        ld l,(hl)
        ld h,SITE_LOCAL_MASK_TABLE >> 8
        ld a,(hl)
        cpl
        ld l,a
        ld a,(de)
        or l
        ld (de),a
        pop hl
        inc hl
        inc de
        djnz .m
.done:  ld hl,(v_to)
        add hl,5
        ld (v_to),hl
        pop hl
        ld a,(iy+0)
        add hl,a
        ld a,(v_rows)
        dec a
        ld (v_rows),a
        jp nz,.line
        ret
; a box: whole bytes
.all:   ld b,(iy+0)
        ld a,(v_col)
        ld c,a
        ld de,(v_to)
        or a
        jp p,.r2
.l2:    dec b
        ret z
        inc c
        jr nz,.l2
        jr .p2
.r2:    add de,a
.p2:    ld a,5
        sub c
        ret z
        ret c
        cp b
        jr nc,.m2
        ld b,a
.m2:    ld a,(v_rows)
        ld c,a
        ex de,hl
.o2:    push bc
        push hl
        ld a,0xFF
.i2:    ld (hl),a
        inc hl
        djnz .i2
        pop hl
        add hl,5
        pop bc
        dec c
        jr nz,.o2
        ret

; the list as sprites, the pointer behind them all: ATT, v_make
attributes:
        ld de,ATT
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
        ld a,(iy+0)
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
getline: ld bc,0x243B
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
        ALIGN 8
pairs:  db 0xFF,0xF0,0x0F,0x00                  ; not-address: what two dots leave of a byte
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
v_cold: db 0
v_cur:  db 0                                    ; the pointer is in the buffer
v_curx: db 0
v_cury: db 0
v_black: db 0                                   ; 1: the screen's ink is its paper
v_paper: db 0
v_gen:  db 0
v_make: db 0                                    ; sprites in ATT
v_used: db 0                                    ; sprites on show
v_turn: db 0
v_i:    db 0
v_set:  db 0
v_pic:  db 0
v_kind: db 0
v_px:   dw 0                                    ; y, x of the figure's box
v_mask: dw 0
v_key:  ds KEYLEN
v_rows: db 0
v_wide: db 0
v_skip: db 0
v_col:  db 0
v_to:   dw 0
lbuf:   ds 4
figs:   ds MOSTFIG * 4                          ; picture, x, y of the box, free
figset: ds MOSTFIG
covs:   ds MOSTCOV * 8                          ; bytes wide, column, line, lines, picture (2), shift (0x80: a box), figures before it
covs_old: ds MOSTCOV * 8
keys:   ds NSET * KEYLEN,0xFF                   ; not-address: no set holds anything
sets_new: ds NSET                               ; 1: a set of the list made last
sets_vis: ds NSET                               ; 1: a set on show
ATT:    ds (MOSTFIG * 6 + 1) * 5
ATTLEN  EQU $ - ATT
COVER:  ds HIGHPIC * 5
        ALIGN 256
WORK:   ds SETLEN
work_end:
        ASSERT work_end <= HSTACK - 64
        ASSERT NSET * 3 <= CURPAT
        ASSERT high pairs == high (pairs + 3)

        ORG SETUP_ORG
setup:  nextreg 0x51,PG_PAT                     ; the pointer's pattern lies behind the first page's pictures
        ld bc,0x303B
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

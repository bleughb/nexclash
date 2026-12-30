; Enduro Racer (Activision 1987, 48K): the riders, the vehicles, the player and his dust as hardware sprites in colours of their own.
; nexclash/enduro_racer.py builds it and puts the sites in; games/enduro_racer.md has the measurements behind the numbers here.
;
; The game composes every view in a back buffer, black on the colour of the sky or the ground, and copies it to the screen 5 to 6 times a
; second. All pictures go through one plotter that ORs them in: nothing covers anything, and a black rider in front of a black mountain is
; gone. Here the figures stay out of the buffer:
;
;   h_r29 h_r53 h_p29 h_p53 h_x53   a figure's plot: the game's own plotter draws it into a copy of the page at 0xE000 (its buffer empty), once
;                                   as it is and once from its filled shape; both are kept, a bit a dot
;   h_scn                           a piece of scenery: drawn as always, and noted
;   h_text                          the two texts the game prints over the picture (a lap's end) are noted: they cover every figure
;   h_show                          before the game's copy: what nearer scenery covers is cut out of the figures (the piece is drawn again into
;                                   the empty page), the sprites are made in the pattern half that is not on show, the time the original took
;                                   for its plots is waited out, the game copies its buffer, the new sprites are switched on
;   h_over h_stage h_clear          the end of play and a new stage: the figures go into the screen as the original leaves them, sprites off
;   h_keys                          the game's six reads of the controls: a pad works whichever controls are chosen, G and H together are not the pause
;   h_pause                         the pause: a pad ends it too, and G and H together (nxc's menu in play opens at the next update)
;   h_isr_in h_isr_out              the game's interrupt routine makes the engine's sound with a timed loop: always at the game's speed
;
; The filled shapes are worked out at the start from the player's own copy (`setup`): copies of the pages at 0xC000 and 0xE000 in which each
; figure's picture is its shape. No picture is in here.
;
; Interrupts are on throughout. The game's routine changes to a stack of its own, and puts back a row's address in the table at 0xFE00 when
; the interrupt came with SP in it: in whichever page is there, so in the copies too. It uses nothing at 0x2000 or 0xC000. The game's stack is
; in the page at 0xE000 as well: a CALL made after that page is changed returns before it is changed back.
;
; This page is at 0x2000 throughout, over the ROM: the game reads the ROM below 0x0400 only, for its noise.
; asm/enduro_racer_paint.asm is what a paint file adds (a colour for each part, outlines): it turns the calls at the labels .c_* over to itself.
; R is read once by the game (0xADA6, which way a fall goes): chance, so the hooks do not keep it.
        DEVICE ZXSPECTRUMNEXT
HOOK_PAGE  EQU 24                               ; 8K pages: this one
SHAPE6     EQU 25                               ; the game's page at 0xC000 with shapes for pictures
INK7       EQU 26                               ; its page at 0xE000 with an empty buffer
SHAPE7     EQU 27                               ; the same, with shapes for pictures
STORE6     EQU 28                               ; what the figures' plots gave, at 0xC000 while a hook reads or writes it
GAME6      EQU 0
GAME7      EQU 1
PLOT_COST  EQU 60                               ; 14 T each: a plot's hook outside its clock, at the game's speed (measured: the check's pace lines)
SHOW_COST  EQU 43                               ; and the show's
ISR_COST   EQU 15                               ; and the interrupt routine's two calls outside a hook
MAXFIG     EQU 12                               ; figures an update (measured: 9)
MAXSCN     EQU 32                               ; pieces of scenery (24)
WIDE       EQU 32                               ; bytes: a piece of scenery can be as wide as the picture (25)
MAXTXT     EQU 4                                ; texts (2)
MAXTILE    EQU 64                               ; sprites: half of the patterns (54 on the starting grid, 36 in play)

PLOT53     EQU SITE_PLOTTER_ENTRY
PLOT29     EQU SITE_LOCAL_PLOTTER_BYTES
MIRROR     EQU SITE_LOCAL_MIRROR_ENTRY
COPIED     EQU SITE_LOCAL_PICTURE_COPY          ; DE for a picture that was turned
ROWS       EQU SITE_LOCAL_ROWS_TABLE
PL_DIST    EQU SITE_LOCAL_VAR_PLAYER_DISTANCE
WINDOW     EQU 0x2000                           ; 0xE000 seen at 0xC000: this much lower

        INCLUDE "lib/hlib_speed.asm"
        MACRO SPEED_IN                          ; A, F, B, C lost. v_busy first: the interrupt routine goes to the game's speed from here on
        ld a,1
        ld (v_busy),a
        HLIB_SPEED_IN_ABC v_speed
        ENDM
        MACRO SPEED_OUT                         ; A, F lost
        ld a,(v_speed)
        nextreg 0x07,a
        ENDM

        ORG 0x2000
hooks_org:
; ---- the options (nxc's menu changes these bytes)
opt_colour: db 1                                ; 0: the figures black and see-through, as the original draws them

; ---- a figure's plot. In the game's registers: B rows, A bytes, DE picture, H x, carry x - 256, L row, IX its record
h_r29:  ld (s_hl),hl
        ld hl,PLOT29
        jr h_rider
h_r53:  ld (s_hl),hl
        ld hl,PLOT53
h_rider:
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        ld a,(iy+4)
        ld (s_dist),a
        ld a,(iy+0)
        and 1
        inc a                                   ; 1 a rider, 2 a vehicle
        jr figure
h_p29:  ld (s_hl),hl
        ld hl,PLOT29
        jr h_player
h_p53:  ld (s_hl),hl
        ld hl,PLOT53
h_player:
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        ld a,(PL_DIST)
        ld (s_dist),a
        xor a                                   ; 0 the player
        jr figure
h_x53:  ld (s_hl),hl
        ld hl,PLOT53
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        ld a,(PL_DIST)
        ld (s_dist),a
        ld a,3                                  ; 3 his dust
figure: ld (f_kind),a
        call entry
        jr c,.off
        call owe
        call room
        jr c,.plain
        ld de,(v_store)
        ld (f_ptr),de
        nextreg 0x56,SHAPE6
        nextreg 0x57,SHAPE7
        call do_plot
        nextreg 0x56,STORE6
        ld de,(f_ptr)
.c_grab1: call grab
        nextreg 0x56,GAME6
        nextreg 0x57,INK7                       ; the picture last: what the plotter leaves behind it is the original's
        ld (v_store),de
        call do_plot
        call keep
        nextreg 0x56,STORE6
        ld de,(v_store)
.c_grab2: call grab
        nextreg 0x56,GAME6
        nextreg 0x57,GAME7
        ld (v_store),de
        call list
        jr leave
.off:   call owe_none
.plain: call do_plot                            ; no room, or nothing of it in the picture: the game's own drawing
        call keep
        ; falls through

; leave: the time taken, the game's speed and registers back
leave:  ld a,PLOT_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        ld hl,(r_af2)
        push hl
        ex af,af'
        pop af
        ex af,af'
        exx
        ld bc,(r_bc2)
        ld de,(r_de2)
        ld hl,(r_hl2)
        exx
        ld hl,(r_af)
        push hl
        pop af
        ld bc,(r_bc)
        ld de,(r_de)
        ld hl,(r_hl)
        ret

; entry: the rest of the registers kept, 28 MHz, the clock, a new update's lists, and where the plot goes. Carry: nothing of it shows
entry:  ld (s_de),de
        ld (s_bc),bc
        ex af,af'
        push af
        pop hl
        ld (s_af2),hl
        ex af,af'
        exx
        ld (s_bc2),bc
        ld (s_de2),de
        ld (s_hl2),hl
        exx
        SPEED_IN
        call hlib_debt_open
        call begin
        jp place

; keep: the registers as the plotter leaves them
keep:   ld (r_hl),hl
        ld (r_de),de
        ld (r_bc),bc
        push af
        pop hl
        ld (r_af),hl
        ex af,af'
        push af
        pop hl
        ld (r_af2),hl
        ex af,af'
        exx
        ld (r_bc2),bc
        ld (r_de2),de
        ld (r_hl2),hl
        exx
        ret

; do_plot: the plot in s_ent .. s_de with the registers it came with. A turned picture is turned again (IX its record), as the plotter spoils it
do_plot:
        ld de,(s_de)
        ld a,d
        cp high COPIED
        jr nz,.go
        ld e,(ix+3)
        ld d,(ix+4)
        call MIRROR
.go:    ld hl,(s_af2)
        push hl
        ex af,af'
        pop af
        ex af,af'
        exx
        ld bc,(s_bc2)
        ld de,(s_de2)
        ld hl,(s_hl2)
        exx
        ld hl,(s_ent)
        ld (.to + 1),hl
        ld hl,(s_af)
        push hl
        pop af
        ld bc,(s_bc)
        ld de,(s_de)
        ld hl,(s_hl)
.to:    jp PLOT53

; begin: the first plot after a picture was shown empties the lists
begin:  ld a,(v_fresh)
        or a
        ret z
        xor a
        ld (v_fresh),a
        ld (n_fig),a
        ld (n_scn),a
        ld (n_txt),a
        ld (n_tile),a
        ld hl,STORE
        ld (v_store),hl
        ret

; place: the bytes and rows the plot in s_* covers -> f_col, f_w, f_row, f_rows. Carry: nothing of it shows (or it leaves the picture)
place:  ld hl,(s_af)                            ; H = bytes, L = flags
        ld a,(s_hl + 1)
        ld d,a                                  ; x
        ld c,h
        ld a,(s_ent)
        cp low PLOT29
        jr z,.k
        ld a,d
        and 7
        jr nz,.p
        ld a,(s_de + 1)
        cp high COPIED
        jr nz,.k
.p:     inc c                                   ; to the dot: a byte more
.k:     ld a,d
        rrca
        rrca
        rrca
        and 31
        ld e,a                                  ; column
        bit 0,l
        jr z,.right
        ld a,32
        sub e                                   ; bytes left of the picture
        cp h
        ccf
        ret c                                   ; the plotter's own test
        ld b,a
        ld a,c
        sub b
        ld c,a
        ld e,0
.right: ld a,e
        add a,c
        cp 33
        jr c,.fit
        ld a,32
        sub e
        ld c,a
.fit:   ld a,e
        ld (f_col),a
        ld a,c
        ld (f_w),a
        ld a,(s_hl)
        ld (f_row),a
        ld e,a
        ld a,(s_bc + 1)
        ld (f_rows),a
        add a,e
        ret c
        cp 193
        ccf
        ret

; owe: the time of this plot at 3.5 MHz, in T, added to v_owed (nexclash/enduro_racer.py plot_time is the same sum, checked against runs)
owe_none:
        ld de,159
        ld c,0
        jp owe_add
owe:    ld a,(f_w)                              ; a row: 113 + 31 a byte shown, 4 less for an odd number
        ld d,a
        ld e,31
        mul d,e
        ld hl,113
        add hl,de
        rrca
        jr nc,.even
        dec hl
        dec hl
        dec hl
        dec hl
.even:  ld bc,438                               ; and once: to the byte
        ld a,(s_ent)
        cp low PLOT29
        jr z,.sum
        ld bc,521                               ; to the dot, x a multiple of 8
        ld a,(s_de + 1)
        xor high COPIED
        ld (v_tmp),a                            ; 0: a turned picture, in its place already
        jr nz,.own
        ld bc,826
.own:   ld a,(s_hl + 1)
        and 7
        jr z,.sum
        cp 4
        jr c,.rr
        ld b,a                                  ; 4 to 7: 8 - n passes to the left
        ld a,8
        sub b
        ld de,834
        ld bc,41
        jr .pass
.rr:    ld de,820
        ld bc,44
.pass:  ex de,hl                                ; HL = once, DE = a row; A = passes, BC = once a pass
        push af
.n:     add hl,bc
        dec a
        jr nz,.n
        pop af
        push hl
        push de
        ld c,a
        ld a,(s_af + 1)                         ; 32 + 19 a byte, a pass
        ld d,a
        ld e,19
        mul d,e
        ld hl,32
        add hl,de
        ex de,hl
        pop hl
        ld b,c
.m:     add hl,de
        djnz .m
        pop bc
        ld a,(v_tmp)
        or a
        jr z,.turned
        ld a,(s_af + 1)                         ; the copy to 0x8000: 24 + 16 a byte
        ld d,a
        ld e,16
        mul d,e
        add hl,de
        ld de,24
        add hl,de
        jr .sum
.turned:
        ld a,c                                  ; 33 less without it
        sub 33
        ld c,a
        jr nc,.sum
        dec b
.sum:   ld a,(f_rows)                           ; HL a row, BC once
        ld d,l
        ld e,a
        mul d,e
        push de
        ld d,h
        ld e,a
        mul d,e                                 ; the upper part, * 256
        ld a,e
        ld h,d
        pop de
        add a,d
        ld d,a
        jr nc,.nc
        inc h
.nc:    ex de,hl                                ; HL + 65536 * D
        add hl,bc
        ld a,d
        adc a,0
        ld c,a
        ex de,hl
owe_add:                                        ; C DE
        ld hl,(v_owed)
        add hl,de
        ld (v_owed),hl
        ld a,(v_owed + 2)
        adc a,c
        ld (v_owed + 2),a
        ret

; room: is there room for this figure? Carry: no. Else its sprites are counted
room:   ld a,(n_fig)
        cp MAXFIG
        ccf
        ret c
        ld a,(f_w)
        ld d,a
        ld a,(f_rows)
        ld e,a
        mul d,e
        ld (f_size),de
        ld hl,(v_store)
        add hl,de
        add hl,de
        ld de,STORE_END + 1
        or a
        sbc hl,de
        ccf
        ret c
        ld a,(f_w)
        inc a
        srl a
        ld (f_cols),a
        ld d,a
        ld a,(f_rows)
        add a,15
        and 0xF0
        swapnib
        ld e,a
        mul d,e
        ld a,(n_tile)
        add a,e
        cp MAXTILE + 1
        ccf
        ret c
        ld (n_tile),a
        ret

; grab: the figure's bytes out of the page at 0xE000 to DE, and zeros in their place. DE goes on; AF, BC, HL lost
grab:   ld a,(f_w)
        ld (.w + 1),a
        neg
        add a,8
        add a,a
        ld (.z + 1),a                           ; f_w times DEC L / LD (HL),A
        ld a,(f_row)
        ld l,a
        ld h,ROWS / 512
        add hl,hl
        ld a,(f_col)
        ld (.c + 1),a
        ld a,(f_rows)
        ld b,a
.r:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld h,b
.c:     ld a,0
        add a,c                                 ; a row is 32 bytes on a boundary of 32
        ld l,a
.w:     ld bc,0
        ldir
        xor a
.z:     jr $ + 2
        DUP 8
        dec hl                                  ; HL, not L: behind column 31 is the next 256 bytes
        ld (hl),a
        EDUP
        pop hl
        pop bc
        djnz .r
        ret

; list: the figure into the list
list:   ld a,(n_fig)
        ld d,a
        inc a
        ld (n_fig),a
        ld e,FIG
        mul d,e
        ld hl,figs
        add hl,de
        ex de,hl
        ld hl,s_dist
        ldi
        ld hl,f_kind
        ld bc,FIG - 1
        ldir
        ret

; ---- scenery
h_sdist:
        ld (v_sdist),a
        jp SITE_LOCAL_SCENERY_ENTRY

h_scn:  ld a,(ix+3)                             ; the instruction this stands in for; carry goes on
        ld (s_hl),hl
        ld (s_ent),iy
        push af
        pop hl
        ld (s_af),hl
        ld a,(v_sdist)
        ld (s_dist),a
        call entry
        jr c,.off
        call owe
        ld a,(n_scn)
        cp MAXSCN
        jr nc,.go
        ld d,a
        inc a
        ld (n_scn),a
        ld e,SCN
        mul d,e
        ld hl,scns
        add hl,de
        ex de,hl
        ld hl,s_dist
        ld bc,SCN
        ldir
        jr .go
.off:   call owe_none
.go:    call do_plot
        call keep
        jp leave

; ---- a text over the picture: B its column, C its row, D its characters, 8 x 8 dots each, all of the cell written
h_text: push af
        push bc
        push de
        push hl
        ld a,(v_fresh)
        or a
        jr nz,.no                               ; no figure in this update
        ld a,(n_txt)
        cp MAXTXT
        jr nc,.no
        inc a
        ld (n_txt),a
        add a,a
        add a,a
        ld hl,txts - 4
        add hl,a
        ld (hl),b
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld (hl),8
.no:    pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_TEXT_ENTRY

; ---- the picture is ready: CALL h_show stands for the CALL of the copier
h_show: push af
        push bc
        push de
        push hl
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        SPEED_IN
        call hlib_pace_open
        call begin                              ; an update without a plot
        call cover
        call hlib_pace_tick
        nextreg 0x56,STORE6
.c_sprites: call sprites
        nextreg 0x56,GAME6
        call hlib_pace_tick
        call owed14
        push hl
        SPEED_OUT                               ; interrupts are on: the wait at the game's speed
        pop hl
        ld a,(v_speed)
        call hlib_pace_wait
        xor a
        ld (v_busy),a
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop hl
        pop de
        pop bc
        pop af
        call SITE_COPIER_ENTRY
        push af
        push bc
        push de
        push hl
        SPEED_IN
        call hlib_debt_open
        call commit
        ld hl,0
        ld (v_owed),hl
        xor a
        ld (v_owed + 2),a
        inc a
        ld (v_fresh),a
        ld a,SHOW_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        pop af
        ret

; owed14: HL = v_owed / 14, a sixteenth of a line
owed14: ld hl,(v_owed)
        ld a,(v_owed + 2)
        ld e,a
        ld d,0                                  ; D the rest, E H L the number, the answer comes in from the right
        ld b,24
.l:     add hl,hl
        rl e
        rl d
        ld a,d
        sub 14
        jr c,.n
        ld d,a
        inc l
.n:     djnz .l
        ld a,e
        or a
        ret z
        ld hl,0xFFFF
        ret

; cover: every figure loses what a nearer piece of scenery covers
cover:  ld a,(n_fig)
        or a
        ret z
        ld b,a
        ld hl,figs
.f:     push bc
        push hl
        ld de,g_dist                            ; the figure
        ld bc,FIG
        ldir
        ld a,(n_scn)
        or a
        jr z,.nf
        ld b,a
        ld hl,scns
.s:     ld a,(g_dist)
        ld c,a
        ld a,(hl)
        cp c
        jr nc,.ns                               ; not nearer
        push bc
        push hl
        ld de,s_dist
        ld bc,SCN
        ldir
        call place
        call nc,cover1
        pop hl
        pop bc
.ns:    ld a,SCN
        add hl,a
        djnz .s
.nf:    ld a,(n_txt)
        or a
        jr z,.nt
        ld b,a
        ld (v_text),a                           ; cover1 draws a block
        ld hl,txts
.t:     push bc
        ld de,f_col
        ld bc,4
        ldir
        push hl
        call cover1
        pop hl
        pop bc
        djnz .t
        xor a
        ld (v_text),a
.nt:    pop hl
        ld a,FIG
        add hl,a
        pop bc
        djnz .f
        ret

; block: the cells at f_* full
block:  ld a,(f_row)
        ld l,a
        ld h,ROWS / 512
        add hl,hl
        ld a,(f_rows)
        ld b,a
.r:     ld a,(f_col)
        add a,(hl)
        ld e,a
        inc hl
        ld d,(hl)
        inc hl
        push bc
        ld a,(f_w)
        ld b,a
        ld a,0xFF
.b:     ld (de),a
        inc de
        djnz .b
        pop bc
        djnz .r
        ret

; cover1: the piece in s_* at f_* over the figure at g_*
cover1: ld a,(f_col)                            ; the columns both have: B from, C up to
        ld b,a
        ld hl,g_col
        cp (hl)
        jr nc,.a
        ld b,(hl)
.a:     ld hl,f_w
        add a,(hl)
        ld c,a
        ld a,(g_col)
        ld hl,g_w
        add a,(hl)
        cp c
        jr nc,.b
        ld c,a
.b:     ld a,c
        sub b
        ret c
        ret z
        ld (.n + 1),a
        ld a,b
        ld (.sc + 1),a                          ; first column in the picture
        ld hl,g_col
        sub (hl)
        ld (.fc + 1),a                          ; and in the figure
        ld a,(f_row)                            ; the rows
        ld b,a
        ld hl,g_row
        cp (hl)
        jr nc,.c
        ld b,(hl)
.c:     ld hl,f_rows
        add a,(hl)
        ld c,a
        ld a,(g_row)
        ld hl,g_rows
        add a,(hl)
        cp c
        jr nc,.d
        ld c,a
.d:     ld a,c
        sub b
        ret c
        ret z
        ld (.rows + 1),a
        ld a,b
        ld (.first + 1),a
        ld hl,g_row
        sub (hl)
        ld d,a
        ld a,(g_w)
        ld e,a
        mul d,e
        ld hl,(g_ptr)
        add hl,de
.fc:    ld a,0
        add hl,a
        ld (.at + 1),hl
        nextreg 0x57,INK7
        ld a,(v_text)
        or a
        call nz,block
        ld a,(v_text)
        or a
        call z,do_plot
        nextreg 0x56,STORE6
.first: ld l,0
        ld h,ROWS / 512
        add hl,hl
        ld (.row + 1),hl
.rows:  ld b,0
.r:     push bc
.row:   ld hl,0
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (.row + 1),hl
.sc:    ld a,0
        add a,e
        ld e,a                                  ; DE the piece's bytes
.at:    ld hl,0                                 ; HL the figure's shape
        push hl
        ld bc,(g_size)
        add hl,bc
        ld b,h
        ld c,l                                  ; BC its picture
        pop hl
        push hl
        ld a,(g_w)
        add hl,a
        ld (.at + 1),hl
        pop hl
        exx
.n:     ld b,0
        exx
.l:     ld a,(de)
        cpl
        push af
        and (hl)
        ld (hl),a
        pop af
        push hl
        ld h,b
        ld l,c
        and (hl)
        ld (hl),a
        pop hl
        inc hl
        inc bc
        inc e
        exx
        dec b
        exx
        jr nz,.l
        pop bc
        djnz .r
        ld a,(f_row)                            ; the page empty again
        ld l,a
        ld h,ROWS / 512
        add hl,hl
        ld a,(f_w)
        neg
        add a,WIDE
        add a,a
        ld (.z + 1),a
        ld a,(f_col)
        ld b,a
        ld a,(f_w)
        add a,b
        ld (.e + 1),a
        ld a,(f_rows)
        ld b,a
.w:     ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
.e:     add a,0
        ld e,a                                  ; behind the row's last byte: at column 32 the next page's first
        jr nc,.w1
        inc d
.w1:    xor a
.z:     jr $ + 2
        DUP WIDE
        dec de
        ld (de),a
        EDUP
        djnz .w
        nextreg 0x56,GAME6
        nextreg 0x57,GAME7
        ret

; sprites: patterns into the half not on show and the attributes into attrs, the farthest figure first (a later sprite is in front)
sprites:
        ld a,(v_half)
        xor 32
        ld (v_half),a
        ld bc,0x303B
        out (c),a
        ld (v_pat),a                            ; the pattern, 2 to a number: v_n6 says which
        xor a
        ld (v_n6),a
        ld (v_made),a
        ld hl,attrs
        ld (v_attr),hl
.next:  ld a,(n_fig)
        or a
        ret z
        ld b,a
        ld hl,figs
        ld c,0                                  ; the best so far + 1, 0: none
.s:     ld a,(hl)
        cp DONE
        jr z,.no
        inc a
        cp c
        jr c,.no
        jr z,.no                                ; the same distance: the one drawn first goes behind
        ld c,a
        ld (.best + 1),hl
.no:    ld a,FIG
        add hl,a
        djnz .s
        ld a,c
        or a
        ret z
.best:  ld hl,0
        ld de,g_dist
        ld bc,FIG
        push hl
        ldir
        pop hl
        ld (hl),DONE
        call one
        jr .next

; one: the figure in g_*
one:    ld a,(g_kind)
        swapnib
        ld (v_pal),a
        ld a,(g_w)
        dec a
        ld (.st1 + 1),a
        dec a
        ld (.st2 + 1),a
        ld a,(g_row)
        add a,32
        ld (v_y),a
        ld a,(g_rows)
        ld (v_left),a
        ld de,(g_ptr)                           ; DE the shape, HL the picture
.tr:    ld a,(v_left)                           ; a row of tiles
        ld b,16
        sub b
        jr nc,.full
        add a,b
        ld b,a
        xor a
.full:  ld (v_left),a
        ld a,b
        ld (v_r),a
        ld a,16
        sub b
        ld (v_blank),a
        ld a,(g_col)                            ; x = 32 + 8 * column
        add a,4
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_x),hl
        ld a,(g_w)
        ld (v_cl),a
        push de
.tc:    push de
        ld hl,(g_size)
        add hl,de
        call attr
        exx
        ld h,high PIX
        ld a,(v_r)
        ld b,a
        exx
        ld a,(v_cl)
        dec a
        jr z,.single
.r2:    call byte
        call byte
.st2:   ld a,0                                  ; bytes a row - 2
        add hl,a
        add de,a
        exx
        dec b
        exx
        jr nz,.r2
        jr .blank
.single:
.r1:    call byte
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
.st1:   ld a,0
        add hl,a
        add de,a
        exx
        dec b
        exx
        jr nz,.r1
.blank: ld a,(v_blank)
        or a
        jr z,.done
        ld b,a
        xor a
.bl:    DUP 8
        out (0x5B),a
        EDUP
        djnz .bl
.done:  pop de
        inc de
        inc de
        ld a,(v_cl)
        sub 2
        ld (v_cl),a
        jr z,.row
        jr nc,.tc
.row:   pop de
        ld a,(g_w)                              ; 16 rows on
        swapnib
        add de,a
        ld a,(v_y)
        add a,16
        ld (v_y),a
        ld a,(v_left)
        or a
        jp nz,.tr
        ret

; byte: 8 dots: the picture's byte at HL and the shape's at DE -> 4 pattern bytes; both go on
byte:   ld b,(hl)
        inc hl
        ld a,(de)
        inc de
        ld c,a
        swapnib
        xor b
        and 0x0F
        xor b                                   ; picture 7-4, shape 7-4
        exx
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        dec h
        exx
        ld a,b
        swapnib
        xor c
        and 0xF0
        xor c                                   ; picture 3-0, shape 3-0
        exx
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        dec h
        exx
        ret

; attr: the next sprite: at v_x (then 16 more), v_y, in the colours of v_pal, with the next pattern. HL, DE kept
attr:   push hl
        push de
        ld hl,(v_attr)
        ld de,(v_x)
        ld (hl),e
        inc hl
        ld a,(v_y)
        ld (hl),a
        inc hl
        ld a,(v_pal)
        or d
        ld (hl),a
        inc hl
        ld a,(v_pat)
        or 0xC0                                 ; shown, five bytes
        ld (hl),a
        inc hl
        ld a,(v_n6)
        ld c,a
        rrca
        rrca
        or 0x80                                 ; 4 bits a dot
        ld (hl),a
        inc hl
        ld (v_attr),hl
        ld a,c
        xor 1
        ld (v_n6),a
        jr nz,.h
        ld hl,v_pat
        inc (hl)
.h:     ld hl,16
        add hl,de
        ld (v_x),hl
        ld hl,v_made
        inc (hl)
        pop de
        pop hl
        ret

; commit: the sprites on: the new attributes at once, the ones left over off
commit: ld bc,0x303B
        xor a
        out (c),a
        ld a,(v_made)
        or a
        jr z,.off
        ld d,a
        ld hl,attrs
        ld c,0x57
.l:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.l
.off:   ld a,(v_made)
        ld e,a
        ld a,(v_shown)
        sub e
        jr z,.set
        jr c,.set
        ld b,a
        ld a,e
.o:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .o
.set:   ld a,e
        ld (v_shown),a
        ret

; ---- no play: the figures into the screen, as the original leaves them there, and the sprites off
flush:  ld a,(v_fresh)
        or a
        jr z,.off                               ; the lists are of a picture not shown yet
        ld a,(n_fig)
        or a
        jr z,.off
        ld b,a
        ld hl,figs
.f:     push bc
        push hl
        ld de,g_dist
        ld bc,FIG
        ldir
        ld hl,(g_ptr)
        ld de,(g_size)
        add hl,de
        ex de,hl                                ; DE its picture
        ld a,(g_col)
        add a,a
        add a,a
        add a,a
        ld c,a                                  ; x
        ld a,(g_rows)
        ld b,a
        ld a,(g_row)
.r:     push bc
        push af
        push de
        ld d,a
        ld e,c
        pixelad
        pop de
        ld a,(g_w)
        ld b,a
.b:     ld a,(de)
        or (hl)
        ld (hl),a
        inc de
        inc l
        djnz .b
        pop af
        inc a
        pop bc
        djnz .r
        pop hl
        ld a,FIG
        add hl,a
        pop bc
        djnz .f
.off:   xor a
        ld (n_fig),a
        ld (v_made),a
        jp commit.off

; ---- the controls. D as the game's own routine leaves it, and the pad's directions and button; its Start is the pause
h_keys: call SITE_KEYS_READ
        call menu_keys
        jr nz,.pad
        res 5,d
.pad:   in a,(0x1F)
        rra
        jr nc,.l
        set 3,d
.l:     rra
        jr nc,.d
        set 2,d
.d:     rra
        jr nc,.u
        set 1,d
.u:     rra
        jr nc,.f
        set 0,d
.f:     rra
        jr nc,.s
        set 4,d
.s:     bit 2,a                                 ; bit 7 of the port
        ret z
        set 5,d
        ret
menu_keys:                                      ; Z: G and H are both down
        ld a,0xBF
        in a,(0xFE)
        and 0x10
        ret nz
        ld a,0xFD
        in a,(0xFE)
        and 0x10
        ret
; the game's wait at 0x8548 again, with the pad read in every mode, and G and H looked for
h_pause:
        call menu_keys
        ret z
        call .look
        jr nz,h_pause
.up:    call menu_keys
        ret z
        call .look
        jr z,.up
        ret
.look:  ld bc,0x9A13                            ; the game's: Z when nothing is pressed
        call SITE_LOCAL_KEYS_DELAY
        call SITE_KEYS_SCAN
        inc a
        ret nz
        in a,(0x1F)
        and 0x1F
        ret

h_over: call away                               ; keeps every register
        xor a                                   ; the instructions this stands in for
        ld (SITE_LOCAL_VAR_OVER),a
        jp SITE_LOCAL_OVER_GO

h_stage:
        call away
        push af
        push bc
        push de
        push hl
        ld hl,0                                 ; no debt from before
        ld (HLIB_V_PACE + 4),hl
        SPEED_IN
        nextreg 0x56,INK7                       ; the rows' addresses into the copies
        call rows
        nextreg 0x56,SHAPE7
        call rows
        nextreg 0x56,GAME6
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_STAGE_ENTRY
rows:   ld hl,ROWS
        ld de,ROWS - WINDOW
        ld bc,192 * 2
        ldir
        ret

away:   push af
        push bc
        push de
        push hl
        SPEED_IN
        call ready
        nextreg 0x56,STORE6
.c_flush: call flush
        nextreg 0x56,GAME6
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        pop af
        ret
ready:  ld a,(v_ready)
        or a
        ret nz
        jp setup

h_clear:
        push bc
        push de
        push hl
        SPEED_IN
        call ready
        xor a
        ld (n_fig),a
        ld (v_made),a
        call commit.off
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        xor a                                   ; the instructions this stands in for
        out (0xFE),a
        jp SITE_LOCAL_CLEAR_GO

; ---- the interrupt routine, on its own stack with every register kept: out of a hook's 28 MHz, and its time out of the hook's
h_isr_in:
        ld a,(v_busy)
        or a
        jr nz,.busy
        ld hl,(HLIB_V_PACE + 4)                 ; what these two calls take goes to the debt, which the next show repays;
        ld a,h                                  ; not without end, where nothing is shown for long
        cp 4
        jr nc,.go
        ld de,ISR_COST
        add hl,de
        ld (HLIB_V_PACE + 4),hl
        jr .go
.busy:
        ld bc,0x243B
        in a,(c)
        ld (i_sel),a
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (i_speed),a
        ld a,(v_speed)
        nextreg 0x07,a
        call hlib_pace_hold
.go:    ld a,(v_busy)
        ld (i_busy),a
        ld hl,(SITE_LOCAL_VAR_IRQ_STACK)        ; the instruction this stands in for
        ret
h_isr_out:
        ld a,(i_busy)
        or a
        jr z,.go
        call hlib_pace_resume
        ld a,(i_speed)
        nextreg 0x07,a
        ld bc,0x243B
        ld a,(i_sel)
        out (c),a
.go:    pop hl
        pop iy                                  ; the instructions this stands in for
        pop ix
        jp (hl)

HLIB_PACE_NL EQU 312
HLIB_V_PACE  EQU v_pace
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- once, at the game's first clear of the screen
setup:  push ix
        ld a,1
        ld (v_ready),a
        ld (v_fresh),a
        ld hl,SITE_START_TAIL                   ; where the start-up code stood: zeros again
        ld de,SITE_START_TAIL + 1
        ld bc,168 - 1
        ld (hl),0
        ldir
        ; the game's page at 0xC000 -> SHAPE6, 256 bytes at a time
        ld hl,0xC000
.c:     push hl
        nextreg 0x56,GAME6
        ld de,attrs
        ld bc,256
        ldir
        pop de
        push de
        nextreg 0x56,SHAPE6
        ld hl,attrs
        ld bc,256
        ldir
        pop hl
        inc h
        ld a,h
        cp 0xE0
        jr nz,.c
        nextreg 0x56,INK7
        call page7
        nextreg 0x56,SHAPE7
        call page7
        nextreg 0x56,SHAPE6
        nextreg 0x57,SHAPE7                     ; the stack is in the copy too: only balanced calls until GAME7 is back
        ld ix,SITE_GFX_TABLE + 1                ; 7 sizes of 5 riders and vehicles
        ld b,7
.z:     push bc
        ld b,5
.p:     push bc
        ld b,(ix+0)
        ld c,(ix+1)
        ld l,(ix+2)
        ld h,(ix+3)
        call shape
        ld bc,4
        add ix,bc
        pop bc
        djnz .p
        inc ix
        pop bc
        djnz .z
        ld ix,SITE_LOCAL_PLAYER_TABLE + 1       ; 10 of the player
        ld b,10
.y:     push bc
        ld b,(ix+0)
        ld c,(ix+1)
        ld l,(ix+2)
        ld h,(ix+3)
        call shape
        ld bc,9
        add ix,bc
        pop bc
        djnz .y
        ld hl,(SITE_LOCAL_EXTRAS_DUST_A + 1)    ; 4 of his dust, from the instructions that draw them
        ld bc,(SITE_LOCAL_EXTRAS_DUST_A + 4)
        call shape
        ld hl,(SITE_LOCAL_EXTRAS_DUST_B + 1)
        ld bc,(SITE_LOCAL_EXTRAS_DUST_B + 4)
        call shape
        ld hl,(SITE_LOCAL_EXTRAS_SPLASH_A + 1)
        ld bc,(SITE_LOCAL_EXTRAS_SPLASH_A + 4)
        call shape
        ld hl,(SITE_LOCAL_EXTRAS_SPLASH_B + 1)
        ld a,(SITE_LOCAL_EXTRAS_SPLASH_B + 4)
        ld b,a
        ld a,(SITE_LOCAL_EXTRAS_SPLASH_A + 4)
        ld c,a
        call shape
        nextreg 0x56,GAME6
        nextreg 0x57,GAME7
.c_tables: call tables
        ld b,128                                ; no sprite from before
        xor a
.off:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .off
        nextreg 0x4B,0                          ; the see-through index
        nextreg 0x15,1                          ; sprites on, in front, not on the border
        pop ix
        ret

page7:  ld hl,0xE000                            ; the page at 0xE000 into the one at 0xC000, its buffer empty
        ld de,0xE000 - WINDOW
        ld bc,0x2000
        ldir
        ld hl,SITE_BUFFER_BASE - WINDOW
        ld de,SITE_BUFFER_BASE - WINDOW + 1
        ld bc,ROWS - SITE_BUFFER_BASE - 1
        ld (hl),0
        ldir
        ret

; the pattern bytes for 4 dots, by picture * 16 + shape: 1 the lines, 2 the body; and the colours of the four kinds
tables: ld a,(opt_colour)
        or a
        ld a,2
        jr nz,.on
        xor a
.on:    ld (.b + 1),a
        ld hl,PIX
.i:     ld c,l
        ld de,0
        ld b,4
.d:     ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld a,c
        rlca                                    ; the picture's dot
        jr nc,.nb
        ld a,1
        jr .put
.nb:    bit 3,c
        ld a,0
        jr z,.put
.b:     ld a,2
.put:   or e
        ld e,a
        sla c                                   ; the next dot of both: bit 3 of the shape is always gone before the picture's come
        djnz .d
        ld (hl),d
        inc h
        ld (hl),e
        dec h
        inc l
        jr nz,.i
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld hl,colours
        ld a,(opt_colour)
        or a
        jr nz,.col
        ld hl,colours_off
.col:   ld a,1
        ld b,4
.k:     nextreg 0x40,a
        push af
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        nextreg 0x44,0                          ; the body black
        nextreg 0x44,0
        pop af
        add a,16
        djnz .k
        nextreg 0x43,0
        ret
colours:                                        ; RRRGGGBB, B: the player, riders, vehicles, dust
        db 0xE0,0, 0xE3,1, 0x03,1, 0xB6,1
colours_off:
        ds 8

; shape: the picture at HL, B rows and C bytes (their bits 7 are flags), becomes its filled shape: every dot that is not reached from outside
; through clear dots. A flood fill, a byte at a time, down and up until nothing changes. IX kept
shape:  res 7,b
        res 7,c
        push ix
        ld (.hl + 1),hl
        ld (.hl2 + 1),hl
        ld a,b
        ld (.b1 + 1),a
        ld (.b2 + 1),a
        ld (.b3 + 1),a
        ld a,c
        ld (.c1 + 1),a
        ld (.c2 + 1),a
        ld (.c3 + 1),a
        ld (.dn + 2),a                          ; IX + bytes a row: the row below
        neg
        ld (.up + 2),a
        ld hl,FLOOD - 16                        ; all outside dots found so far: none
        ld de,FLOOD - 15
        ld bc,16 + 448 + 16 - 1
        ld (hl),0
        ldir
.again: xor a
        ld (.ch + 1),a
        ld ix,FLOOD
.hl:    ld hl,0
.b1:    ld b,0                                  ; rows, from the top
        ld a,0xFF                               ; above the first row everything is outside
        ld (.edge + 1),a
.r1:    push bc
.c1:    ld b,0
        ld d,0x80                               ; and left of it
.x1:    ld a,(ix+0)
.up:    or (ix-1)
.edge:  or 0
        or d
        call spread
        rrca
        and 0x80
        ld d,a
        inc ix
        inc hl
        djnz .x1
        xor a
        ld (.edge + 1),a
        pop bc
        djnz .r1
        ld a,0xFF
        ld (.edge2 + 1),a
.b2:    ld b,0                                  ; and from the bottom, right to left
.r2:    push bc
.c2:    ld b,0
        ld d,1
.x2:    dec ix
        dec hl
        ld a,(ix+0)
.dn:    or (ix+1)
.edge2: or 0
        or d
        call spread
        rlca
        and 1
        ld d,a
        djnz .x2
        xor a
        ld (.edge2 + 1),a
        pop bc
        djnz .r2
.ch:    ld a,0
        or a
        jr nz,.again
.hl2:   ld hl,0
        ld de,FLOOD
.b3:    ld b,0
.r3:    push bc
.c3:    ld b,0
.x3:    ld a,(de)
        cpl
        ld (hl),a
        inc hl
        inc de
        djnz .x3
        pop bc
        djnz .r3
        pop ix
        ret
; spread: A dots reached in the byte at HL (picture), IX (outside so far) -> A all reached, stored
spread: ld e,a
        ld a,(hl)
        cpl
        ld c,a                                  ; the clear dots
        and e
.l:     ld e,a
        add a,a
        or e
        srl e
        or e
        and c
        ld e,a
        push af
        add a,a
        or e
        srl e
        or e
        and c
        pop de
        cp d
        jr nz,.l
        cp (ix+0)
        ret z
        ld (ix+0),a
        push af
        ld a,1
        ld (shape.ch + 1),a
        pop af
        ret
hooks_end:

; ---- variables. nexclash/enduro_racer.py fills the page behind hooks_end with zeros, but for v_fresh
v_ready: db 0
v_busy:  db 0                                   ; a hook is at work: its speed is not the game's
v_speed: db 0
i_sel:   db 0
i_speed: db 0
i_busy:  db 0
v_fresh: db 1                                   ; the lists are of the picture on show
v_owed:  ds 3                                   ; T the original's plots take, of this update
v_sdist: db 0
v_store: dw STORE
v_half:  db 0
v_pat:   db 0
v_n6:    db 0
v_made:  db 0
v_shown: db 0
v_attr:  dw attrs
v_pal:   db 0
v_x:     dw 0
v_y:     db 0
v_left:  db 0
v_r:     db 0
v_blank: db 0
v_cl:    db 0
v_tmp:   db 0
v_pace:  ds 26
n_fig:   db 0
n_scn:   db 0
n_tile:  db 0
n_txt:   db 0
v_text:  db 0
; a plot: its distance, entry and registers. SCN bytes, in this order in scns
s_dist:  db 0
s_ent:   dw 0
s_af:    dw 0
s_hl:    dw 0
s_bc:    dw 0
s_de:    dw 0
SCN      EQU $ - s_dist
s_af2:   dw 0
s_bc2:   dw 0
s_de2:   dw 0
s_hl2:   dw 0
r_af:    dw 0
r_bc:    dw 0
r_de:    dw 0
r_hl:    dw 0
r_af2:   dw 0
r_bc2:   dw 0
r_de2:   dw 0
r_hl2:   dw 0
; where it goes; f_kind to f_cols follow s_dist in figs
f_kind:  db 0
f_col:   db 0
f_w:     db 0
f_row:   db 0
f_rows:  db 0
f_ptr:   dw 0                                   ; its shape, f_size bytes, then its picture
f_size:  dw 0
f_cols:  db 0
FIG      EQU $ - f_kind + 1
g_dist:  db 0
g_kind:  db 0
g_col:   db 0
g_w:     db 0
g_row:   db 0
g_rows:  db 0
g_ptr:   dw 0
g_size:  dw 0
g_cols:  db 0
DONE     EQU 0xFF
figs:    ds MAXFIG * FIG
scns:    ds MAXSCN * SCN
txts:    ds MAXTXT * 4                          ; f_col, f_w, f_row, f_rows
         ALIGN 256
PIX:     ds 512
attrs:   ds MAXTILE * 5                         ; and 256 bytes of the start's copying
         ds 16
FLOOD:   ds 448 + 16
regblock: ds 96                                 ; the start-up code's
page_end:
         ASSERT page_end <= 0x4000
STORE    EQU 0xC000                             ; in STORE6: 3,456 bytes on the starting grid (measured), 1,986 in play
STORE_END EQU 0xE000

        SAVEBIN "enduro_racer_hooks.bin", hooks_org, regblock - hooks_org

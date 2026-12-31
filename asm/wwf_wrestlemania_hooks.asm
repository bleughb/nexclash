; WWF WrestleMania (Ocean 1991, 128K): the two wrestlers as solid hardware sprites, the tape's blocks from memory.
; Engine nexclash/wwf_wrestlemania.py, facts games/wwf_wrestlemania.md.
; The game draws a figure as up to six parts of 24 x 21 dots into the hidden screen; then come the ropes, clock, corner boxes and panel, each
; over what is there. The part drawer is replaced: a hook notes the part and gives the drawer's time back. Every routine that draws over
; the figures is noted too. Before the flip the noted parts go from ready-made 4-bit pictures into the hidden half of the pattern memory, what was
; drawn over them cut out; right after the interrupt sprites and screen change together.
; The pictures are made when an opponent has loaded, from the four banks the game keeps the two wrestlers in (each facing has its bank).
; Entries: bytes of the 128K's ROM 1 no 48K program has (alt ROM image). The rest: a page at slot 0 with its own stack.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAINT EQU 84                                 ; not-address: the painted dots, eight pages, two at a time at slots 6 and 7
PG_TAPE EQU 28                                  ; not-address: the tape's blocks
PG_PIC  EQU 56                                  ; not-address: the pictures, seven pages a bank of the game
ROM_ORG EQU 0x3B00                              ; not-address: in the 128K ROM 1's keypad code
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
MOSTEV  EQU 48                                  ; not-address: notes a pass
EVLEN   EQU 5                                   ; not-address: bytes of a note
NSPR    EQU 48                                  ; not-address: sprites
BLOCKS  EQU 50                                  ; not-address: blocks of the tape
; a note: +0 kind; part: +1 x (4 dots), +2 y, +3 picture, +4 bank. rectangle: +1 column, +2 line, +3 columns, +4 lines.
; letter: +1 column, +2 line, +3 number. ropes: the kind alone
K_PART  EQU 1                                   ; not-address
K_RECT  EQU 2                                   ; not-address
K_ROPES EQU 3                                   ; not-address
K_LETTER EQU 4                                  ; not-address
; the game's places: LC2's code and tables, the loader's
G_PARTSP    EQU SITE_LOCAL_STACK_PART
G_ROPESP    EQU SITE_LOCAL_STACK_ROPES
G_ROPES     EQU SITE_LOCAL_DRAW_ROPES
G_FLIP      EQU SITE_LOCAL_FLIP
G_BOXL      EQU SITE_LOCAL_DONE_BOXL
G_BOXL_OP   EQU SITE_LOCAL_OPERAND_BOXL
G_BOXR      EQU SITE_LOCAL_DONE_BOXR
G_BOXR_OP   EQU SITE_LOCAL_OPERAND_BOXR
G_BOXL2     EQU SITE_LOCAL_DONE_HOLDL
G_BOXL2_OP  EQU SITE_LOCAL_OPERAND_HOLDL
G_BOXR2     EQU SITE_LOCAL_DONE_HOLDR
G_BOXR2_OP  EQU SITE_LOCAL_OPERAND_HOLDR
G_PAGE7     EQU SITE_LOCAL_PAGE7
G_PLAYER    EQU SITE_LOCAL_PLAYER
G_LETTER    EQU SITE_LOCAL_DRAW_DIGIT
G_LETTER_OP EQU SITE_LOCAL_STACK_DIGIT
G_SHADE     EQU SITE_LOCAL_WIPE_STEP
G_WCALL     EQU SITE_LOCAL_WIPE_CALL
G_MASKS     EQU SITE_LOCAL_WIPE_MASKS
G_WSTART    EQU SITE_LOCAL_WIPE_START
G_QUIET     EQU SITE_LOCAL_QUIET
G_CLEAR     EQU SITE_LOCAL_CLEAR
G_GAME      EQU SITE_LOCAL_BEGIN_GAME
G_FRONT     EQU SITE_LOCAL_BEGIN_FRONT
G_WHICH     EQU SITE_LOCAL_WHICH
G_POSTS     EQU SITE_LOCAL_POSTS
G_LETTERS   EQU SITE_LOCAL_DIGITS
G_WHO       EQU SITE_LOCAL_CHOICE_PLAYER
G_FOE       EQU SITE_LOCAL_CHOICE_OPPONENT
G_PICTURES  EQU SITE_LOCAL_PICTURES
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_PART0 EQU 0x6E ; not-address: R
D_PART1 EQU 0x6D ; not-address: R
D_ROPES EQU 0x71 ; not-address: R
D_FLIP  EQU 0x00 ; not-address: R
D_SHOW  EQU 0x00 ; not-address: R
D_BOX   EQU 0x71 ; not-address: R
D_PANEL EQU 0x72 ; not-address: R
D_METER EQU 0x70 ; not-address: R
D_LETTER EQU 0x71 ; not-address: R
D_WIPE  EQU 0x5A ; not-address: R
D_WSTART EQU 0x71 ; not-address: R
D_CLEAR EQU 0x72 ; not-address: R
D_MAKE  EQU 0x00 ; not-address: R
; a pass takes three frames in the original. The hooks' work differs by more than a frame from pass to pass, so no fixed wait gives that time back:
; the interrupt lines gone by are counted (tick), and the flip waits for the third
PASSED  EQU 2                                   ; not-address: interrupts let go by before the flip's own HALT
BEHIND  EQU 303                                 ; not-address: lines left at most: 8 lines behind the interrupt's, so that HALT cannot catch it

        ORG ROM_ORG
t_part: nextreg 0x50,PG_HOOK
        jp h_part
t_ropes: nextreg 0x50,PG_HOOK
        jp h_ropes
t_flip: nextreg 0x50,PG_HOOK
        jp h_flip
t_boxl: nextreg 0x50,PG_HOOK
        jp h_boxl
t_boxr: nextreg 0x50,PG_HOOK
        jp h_boxr
t_boxl2: nextreg 0x50,PG_HOOK
        jp h_boxl2
t_boxr2: nextreg 0x50,PG_HOOK
        jp h_boxr2
t_panel: nextreg 0x50,PG_HOOK
        jp h_panel
t_meter: nextreg 0x50,PG_HOOK
        jp h_meter
t_letter: nextreg 0x50,PG_HOOK
        jp h_letter
t_wipe: nextreg 0x50,PG_HOOK
        jp h_wfast
t_wstart: nextreg 0x50,PG_HOOK
        jp h_wstart
t_clear: nextreg 0x50,PG_HOOK
        jp h_clear
t_make: nextreg 0x50,PG_HOOK
        jp h_make
t_load: nextreg 0x50,PG_HOOK
        jp h_load
t_code: nextreg 0x50,PG_HOOK
        jp h_code
t_front: nextreg 0x50,PG_HOOK
        jp h_front

x_part: nextreg 0x50,0xFF
        exx
        out (c),l                               ; the bank the original leaves paged
        exx
        ret
x_ropes: nextreg 0x50,0xFF
        ld (G_ROPESP),sp
        jp G_ROPES + 4
x_flip: nextreg 0x50,0xFF
        ei
        halt
        di
        nextreg 0x50,PG_HOOK
        jp h_show
x_show: nextreg 0x50,0xFF
        jp G_FLIP + 3
x_boxl: nextreg 0x50,0xFF
        ld (G_BOXL_OP),hl
        jp G_BOXL + 3
x_boxr: nextreg 0x50,0xFF
        ld (G_BOXR_OP),hl
        jp G_BOXR + 3
x_boxl2: nextreg 0x50,0xFF
        ld (G_BOXL2_OP),hl
        jp G_BOXL2 + 3
x_boxr2: nextreg 0x50,0xFF
        ld (G_BOXR2_OP),hl
        jp G_BOXR2 + 3
x_panel: nextreg 0x50,0xFF
        jp G_PAGE7
x_meter: nextreg 0x50,0xFF
        ld ix,G_PLAYER
        ret
x_letter: nextreg 0x50,0xFF
        ld (G_LETTER_OP),sp                     ; SP as the original has it there: the site is a JP
        jp G_LETTER + 4
x_wfast: nextreg 0x50,0xFF
        call G_SHADE                            ; the game's step, at 28 MHz: done before the beam is at the first line
        nextreg 0x50,PG_HOOK
        jp h_wipe
x_wipe: nextreg 0x50,0xFF
        jp G_WCALL + 6
x_wstart: nextreg 0x50,0xFF
        ld hl,G_MASKS
        jp G_WSTART + 3
x_clear: nextreg 0x50,0xFF
        jp G_QUIET
x_make: nextreg 0x50,0xFF
        jp G_CLEAR
x_load: nextreg 0x50,0xFF
        ret
x_code: nextreg 0x50,0xFF
        jp G_GAME
x_front: nextreg 0x50,0xFF
        jp G_FRONT
rom_end:
        ASSERT rom_end <= 0x3C98                ; not-address: the start-up's tail and registers

        ORG 0x0000                              ; not-address: slot 0
HLIB_V_R EQU v_r
code:   db 0xF3,0xAF,0x11,0xFF                  ; the ROM's first bytes
; R: the game has interrupts on only at the HALT before a flip, which runs in the ROM part; none comes inside a hook.
HLIB_V_LATE EQU v_late
        DEFINE HLIB_LATE_LINES 311              ; not-address: the 128K lines a frame
        INCLUDE "lib/hlib_late.asm"
        INCLUDE "lib/hlib_r.asm"                ; R: interrupts off: the match runs with DI (0x8303); its two EI (0x8301, 0x9B58) go straight into HALT, DI

        MACRO ENTER
        ld (v_sp),sp
        ld sp,HSTACK
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO LEAVE_A exit
        call hlib_r_set
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_speed
        ld sp,(v_sp)
        HLIB_R_OUT
        jp exit
        ENDM
        MACRO LEAVE delta, exit
        ld a,delta
        LEAVE_A exit
        ENDM
r_af    EQU HSTACK - 2                          ; not-address
r_bc    EQU HSTACK - 4                          ; not-address
r_de    EQU HSTACK - 6                          ; not-address
r_hl    EQU HSTACK - 8                          ; not-address

; ---------------------------------------------------------------- the notes
; IY = a new note of kind A, NC; carry: the list is full, or nothing it could cut was drawn yet
note:   call tick
        ld c,a
        ld hl,(v_list)
        ld a,(hl)
        cp MOSTEV
        jr nc,.full
        ld b,a
        ld a,c
        cp K_PART
        jr z,.go
        ld a,b
        or a
        jr z,.none                              ; the first note is always a part
.go:    inc (hl)
        ld iy,(v_end)
        ld de,EVLEN
        push iy
        add iy,de
        ld (v_end),iy
        pop iy
        ld (iy+0),c
        or a
        ret
.full:  ld a,1
        ld (v_over),a
.none:  scf
        ret
; a rectangle: B column, C line, D columns, E lines
rect:   push bc
        push de
        ld a,K_RECT
        call note
        pop de
        pop bc
        ret c
        ld (iy+1),b
        ld (iy+2),c
        ld (iy+3),d
        ld (iy+4),e
        ret

h_part: ENTER
        ld hl,(v_sp)
        ld (G_PARTSP),hl
        ld a,K_PART
        call note
        jr c,.no
        ld a,(ix+1)
        ld (iy+1),a
        ld a,(ix+0)
        ld (iy+2),a
        ld a,(ix+2)
        ld (iy+3),a
        exx
        ld a,h
        exx
        and 7
        ld (iy+4),a
.no:    ld hl,0x0042                            ; not-address: A 0 and the flags behind the drawer's last DEC A
        bit 0,(ix+1)
        jr z,.even
        inc l
.even:  ld (r_af),hl
        bit 0,(ix+1)
        ld a,D_PART0
        jr z,.r
        ld a,D_PART1
.r:     LEAVE_A x_part

h_ropes: ENTER
        ld a,K_ROPES
        call note
        LEAVE D_ROPES, x_ropes
h_boxl: ENTER
        ld bc,0x0108                            ; not-address: column 1, line 8
        ld de,0x0420                            ; not-address: 4 columns, 32 lines
        call rect
        LEAVE D_BOX, x_boxl
h_boxr: ENTER
        ld bc,0x1B08                            ; not-address: column 27, line 8
        ld de,0x0420                            ; not-address: 4 columns, 32 lines
        call rect
        LEAVE D_BOX, x_boxr
h_boxl2: ENTER
        ld bc,0x0108                            ; not-address: column 1, line 8
        ld de,0x0420                            ; not-address: 4 columns, 32 lines
        call rect
        LEAVE D_BOX, x_boxl2
h_boxr2: ENTER
        ld bc,0x1B08                            ; not-address: column 27, line 8
        ld de,0x0420                            ; not-address: 4 columns, 32 lines
        call rect
        LEAVE D_BOX, x_boxr2
h_panel: ENTER
        ld bc,0x0298                            ; not-address: column 2, line 152
        ld de,0x0318                            ; not-address: 3 columns, 24 lines
        call rect
        ld bc,0x1B98                            ; not-address: column 27, line 152
        ld de,0x0318                            ; not-address: 3 columns, 24 lines
        call rect
        ld bc,0x01B0                            ; not-address: column 1, line 176
        ld de,0x0508                            ; not-address: 5 columns, 8 lines
        call rect
        ld bc,0x1AB0                            ; not-address: column 26, line 176
        ld de,0x0508                            ; not-address: 5 columns, 8 lines
        call rect
        LEAVE D_PANEL, x_panel
h_meter: ENTER
        ld bc,0x0508                            ; not-address: column 5, line 8
        ld de,0x0120                            ; not-address: 1 column, 32 lines
        call rect
        ld bc,0x1A08                            ; not-address: column 26, line 8
        ld de,0x0120                            ; not-address: 1 column, 32 lines
        call rect
        LEAVE D_METER, x_meter
h_letter: ENTER
        ld a,K_LETTER
        call note
        jr c,.no
        ld a,(r_af + 1)
        ld (iy+3),a
        ld hl,(r_hl)                            ; a screen address: column, line
        ld a,l
        and 31
        ld (iy+1),a
        ld a,h
        and 0x18                                ; not-address: thirds
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        rrca
        rrca
        and 0x38                                ; not-address: rows
        or b
        ld b,a
        ld a,h
        and 7
        or b
        ld (iy+2),a
.no:    LEAVE D_LETTER, x_letter

; ---------------------------------------------------------------- the flip
h_flip: ENTER
        call tick
        ld a,(v_ready)
        or a
        jr nz,.made
        call convert
        ld a,PASSED + 1
        ld (v_passed),a                         ; far more than a pass has gone
.made:  ld a,(G_WHICH)                          ; 0: the screen just drawn is bank 7's
        ld c,a
        ld a,(v_half)
        ld e,a
        ld d,0
        ld hl,v_screens
        add hl,de
        ld (hl),c
        xor a
        ld (v_cells),a
        ld (v_mixed),a
        ld hl,(v_list)
        ld a,e
        call render
        call third
        LEAVE D_FLIP, x_flip
h_show: ENTER
        ld a,(v_half)
        call show
        xor 1
        call newlist
        xor a                                   ; the interrupt has just come: counting begins
        ld (v_passed),a
        ld hl,HLIB_LATE_LINES
        ld (v_last),hl
        LEAVE D_SHOW, x_show

; an interrupt line gone by since the last look is counted: called more than once a frame. All registers kept
tick:   push af
        push hl
        push de
        call hlib_late_left
        ld de,(v_last)
        ld (v_last),hl
        ex de,hl
        or a
        sbc hl,de                               ; the lines left went up: the interrupt's line passed
        jr nc,.n
        ld hl,v_passed
        inc (hl)
.n:     pop de
        pop hl
        pop af
        ret
; the flip's HALT must take the third interrupt: wait until two have gone by
third:  ld bc,0                                 ; an emulator with no line counter: give up
.w:     call tick
        ld a,(v_passed)
        cp PASSED
        jr c,.m
        jr nz,.d
        ld hl,(v_last)
        ld de,BEHIND
        or a
        sbc hl,de
        jr c,.d
.m:     dec bc
        ld a,b
        or c
        jr nz,.w
.d:     ret

; A = half: its list is the one the next pass fills, empty
newlist: ld (v_half),a
        ld hl,list0
        or a
        jr z,.a
        ld hl,list1
.a:     ld (v_list),hl
        ld a,(hl)
        ld (v_old),a
        ld (hl),0
        inc hl
        ld (v_end),hl
        ret

; the attributes of half A go out, sprites of the last set that are over go off; A kept
show:   push af
        ld bc,0x303B                            ; not-address: port number
        ld d,0
        out (c),d
        ld hl,attrs0
        ld de,v_n0
        or a
        jr z,.a
        ld hl,attrs1
        ld de,v_n1
.a:     ld a,(de)
        ld d,a
        ld e,a
        ld bc,0x0057                            ; not-address: port number
        or a
        jr z,.off
.o:     outinb
        outinb
        outinb
        outinb
        outinb
        dec d
        jr nz,.o
.off:   ld a,(v_shown)
        sub e
        jr z,.e
        jr c,.e
        ld d,a
        xor a
.z:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.z
.e:     ld a,e
        ld (v_shown),a
        pop af
        ret

; HL = list, A = half: patterns into that half, its attributes into its table
render: ld (v_rhalf),a
        ld ix,attrs0
        ld c,0
        or a
        jr z,.a
        ld ix,attrs1
        ld c,32                                 ; not-address: pattern 64 of the four-bit ones
.a:     ld a,c
        ld bc,0x303B                            ; not-address: port number
        out (c),a
        add a,a
        ld (v_pat),a
        ld b,(hl)
        inc hl
        push hl
        pop iy
        xor a
        ld (v_n),a
        ld a,b
        or a
        jr z,.end
.l:     ld (v_left),a
        call tick
        ld a,(iy+0)
        cp K_PART
        call z,part
        ld de,EVLEN
        add iy,de
        ld a,(v_left)
        dec a
        jr nz,.l
.end:   ld a,(v_rhalf)
        ld hl,v_n0
        or a
        jr z,.h
        inc hl
.h:     ld a,(v_n)
        ld (hl),a
        ret

; one part (IY = its note): its patterns that hold dots and lie on the screen
part:   ld a,(iy+4)
        ld e,a
        ld d,0
        ld hl,b_place
        add hl,de
        ld a,(hl)                               ; which of the four sets
        ld (v_set),a
        ld a,(iy+3)
        cp 110                                  ; not-address: pictures 110 up lie behind the 92
        jr c,.p
        sub 14                                  ; not-address
.p:     cp 112                                  ; not-address: seven pages of 16
        ret nc
        ld c,a
        ld a,(v_set)
        ld d,a
        ld e,112                                ; not-address
        mul
        ld hl,flags
        add hl,de
        ld b,0
        add hl,bc
        ld a,(hl)
        or a
        ret z
        ld (v_flags),a
        ld a,(v_set)
        ld d,a
        ld e,7
        mul
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,e
        add a,PG_PIC
        ld (v_page),a
        ld a,c
        and 15
        add a,a
        add a,SLOT1 >> 8
        ld h,a
        ld l,0
        ld (v_src),hl
        ld a,(iy+1)
        sub 32                                  ; not-address: 4 X - 128 in units of 4 dots
        ld b,a
        jr nc,.r                                ; 0 to 223
        cp -7
        ret c                                   ; no dot of it on the screen
.r:     ld (v_xu),a
        ld a,(iy+2)
        sub 61 - 16                             ; not-address: y + 16; less: above the screen or up to its first 16 lines
        ld (v_y16),a
        jr nc,.y
        cp -15
        ret c
.y:     ld b,4
        ld hl,0                                 ; pattern: H down, L across
.q:     push bc
        push hl
        ld a,(v_flags)
        rrca
        ld (v_flags),a
        call c,quarter
        pop hl
        ld a,l
        xor 4
        ld l,a
        jr nz,.n
        ld h,16
.n:     ld de,(v_src)
        ld bc,128
        ex de,hl
        add hl,bc
        ld (v_src),hl
        ex de,hl
        pop bc
        djnz .q
        ret

; a pattern: H = 0 or 16 down, L = 0 or 4 units across
quarter: ld a,(v_xu)
        add a,l
        ld (v_pxu),a                            ; -3..63
        add a,3
        cp 67                                   ; not-address: on the screen?
        ret nc
        ld a,(v_y16)
        add a,h
        ld (v_py),a                             ; line + 16: 1..207
        dec a
        cp 207                                  ; not-address: lines and 16, less one
        ret nc
        ld a,(v_cells)
        or a
        call nz,scan
        ret c                                   ; the wipe has blacked out all of it
        ld a,(v_n)
        cp NSPR
        jr nc,.full
        inc a
        ld (v_n),a
        ld a,(v_page)
        nextreg 0x51,a
        ld hl,(v_src)
        ld a,(v_mixed)
        or a
        jr nz,.cut
        ld a,(v_py)                             ; between the clock's lines and the ropes nothing is drawn over a figure
        sub 48 + 16                             ; not-address
        cp 107 - 15 - 48                        ; not-address
        call nc,cuts
        jr .up
.cut:   call cuts
        push hl
        call cells
        pop hl
.up:    ld bc,0x005B                            ; not-address: port number
        call out128
        nextreg 0x51,0xFF
        ld a,(v_pxu)                            ; x + 32
        add a,8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld (ix+0),l
        ld a,(v_py)
        add a,16
        ld (ix+1),a
        ld a,(v_set)
        bit 1,a
        ld a,(v_colours)
        jr z,.own
        ld a,(v_colours + 1)
.own:   or h
        ld (ix+2),a
        ld a,(v_pat)
        ld c,a
        inc a
        ld (v_pat),a
        srl c
        ld a,0
        rra                                     ; carry -> bit 7
        rrca                                    ; not-address: N6 is bit 6
        or 0x80                                 ; not-address: four bits a dot
        ld (ix+4),a
        ld a,c
        or 0xC0                                 ; not-address: visible, fifth byte
        ld (ix+3),a
        ld de,5
        add ix,de
        ret
.full:  ld a,1
        ld (v_over),a
        ret

; HL = a pattern: it goes to WORK, what the notes behind this part cover is taken out; HL = WORK
cuts:   ld de,WORK
        call ldi128
        push iy
        ld a,(v_left)
.l:     dec a
        jr z,.e
        ld (v_cl),a
        ld de,EVLEN
        add iy,de
        ld a,(iy+0)
        cp K_RECT
        jr z,.rect
        cp K_ROPES
        jr z,.ropes
        cp K_LETTER
        jr nz,.n
        call letter
        jr .n
.ropes: call ropes
        jr .n
.rect:  ld c,(iy+2)
        ld e,(iy+4)
        ld a,(v_py)
        cp c                                    ; most lie on other lines
        jr z,.n
        jr c,.n
        sub c
        sub 16                                  ; not-address: v_py is the line and 16
        jr c,.do
        cp e
        jr nc,.n
.do:    ld b,(iy+1)
        ld d,(iy+3)
        call cutrect
.n:     ld a,(v_cl)
        jr .l
.e:     pop iy
        ld hl,WORK
        ret

; B column, C line, D columns, E lines: those dots of WORK go
cutrect: ld a,(v_pxu)
        ld l,a
        ld a,b
        add a,a
        ld h,a                                  ; first unit
        add a,d
        add a,d
        sub l                                   ; behind the last, from the pattern's left
        ret z
        ret m
        cp 5
        jr c,.r1
        ld a,4
.r1:    ld b,a
        ld a,h
        sub l
        jp p,.l1
        xor a
.l1:    cp b
        ret nc
        ld d,a                                  ; units D..B
        ld a,b
        sub d
        ld b,a                                  ; B units
        ld a,(v_py)
        ld l,a
        ld a,c
        add a,16
        ld h,a                                  ; the rectangle's first line, + 16
        add a,e
        jr c,.big
        sub l
        ret z
        ret c
        cp 17
        jr c,.r2
.big:   ld a,16
.r2:    ld e,a
        ld a,h
        sub l
        jr nc,.l2
        xor a
.l2:    cp e
        ret nc
        ld c,a                                  ; lines C..E
        ld a,e
        sub c
        ld e,a                                  ; E lines
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,d
        add a,d
        ld l,a
        ld h,WORK >> 8
        xor a
        ld c,b
.row:   ld d,l
        ld b,c
.u:     ld (hl),a
        inc l
        ld (hl),a
        inc l
        djnz .u
        ld a,d
        add a,8
        ld l,a
        xor a
        dec e
        jr nz,.row
        ret

; the three ropes, four lines each, columns 1 to 30, and the two posts' columns
ropes:  ld a,(v_py)
        cp 142 + 16                             ; not-address: behind the last line of the posts
        ret nc
        cp 107 + 1                              ; not-address: above the first
        ret c
        ld bc,0x0170                            ; not-address: column 1, line 112
        ld de,0x1E04                            ; not-address: 30 columns, 4 lines
        call cutrect
        ld bc,0x017C                            ; not-address: column 1, line 124
        ld de,0x1E04                            ; not-address
        call cutrect
        ld bc,0x0188                            ; not-address: column 1, line 136
        ld de,0x1E04                            ; not-address
        call cutrect
        ld bc,0x006B                            ; not-address: column 0, line 107
        ld e,35                                 ; not-address: lines
        ld hl,G_POSTS
        call cutcol
        ld bc,0x1F6B                            ; not-address: column 31, line 107
        ld e,35                                 ; not-address: lines
        ld hl,G_POSTS + 70
        jr cutcol
letter: ld l,(iy+3)
        ld h,0
        add hl,hl
        ld de,G_LETTERS
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(iy+1)
        ld c,(iy+2)
        ld e,16
; column B, line C, E lines, HL = pairs (what is kept of the screen, what is set): their dots of WORK go
cutcol: ld a,(v_pxu)
        ld d,a
        ld a,b
        add a,a
        sub d
        inc a
        ret m                                   ; left of the pattern
        cp 5                                    ; not-address: units and one
        ret nc
        dec a
        ld (v_u),a                              ; -1..3
        ld a,(v_py)
        ld d,a
        ld a,c
        add a,16
        ld b,a
        add a,e
        jr c,.big
        sub d
        ret z
        ret c
        cp 17
        jr c,.r
.big:   ld a,16
.r:     ld e,a                                  ; behind the last line of the pattern
        ld a,b
        sub d
        jr nc,.in
        neg                                     ; so many pairs lie above the pattern
        push de
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        pop de
        xor a
.in:    ld c,a
        cp e
        ret nc
.row:   ld a,(hl)
        inc hl
        cpl
        or (hl)
        inc hl
        push hl
        push de
        ld d,a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(v_u)
        add a,a
        add a,l
        ld l,a
        ld h,WORK >> 8
        ld a,(v_u)
        rlca
        jr c,.low
        ld a,d
        swapnib
        call .four
        jr .l2
.low:   inc l
        inc l
.l2:    ld a,(v_u)
        cp 3
        jr z,.n
        ld a,d
        call .four
.n:     pop de
        pop hl
        inc c
        ld a,c
        cp e
        jr c,.row
        ret
.four:  push hl
        and 15
        add a,a
        add a,keeps & 255
        ld l,a
        ld h,keeps >> 8
        ld a,(hl)
        inc l
        ld b,(hl)
        pop hl
        and (hl)
        ld (hl),a
        inc l
        ld a,b
        and (hl)
        ld (hl),a
        inc l
        ret

; the wipe: carry: every cell this pattern lies in is black; v_mixed = 0: none is
scan:   ld a,(v_py)
        ld b,2                                  ; rows of cells
        ld c,a
        and 7
        jr z,.r
        inc b
.r:     ld a,(v_pxu)
        ld e,a
        and 1
        add a,2
        ld (v_wide),a                           ; columns
        sra e
        ld a,c
        rrca
        rrca
        rrca
        and 31
        sub 2                                   ; the row, from -2
        ld d,a
        ld c,0                                  ; bit 0: a clear cell, bit 1: a black one
.row:   push bc
        push de
        ld a,(v_wide)
        ld b,a
        ld a,d
        cp 24                                   ; not-address: rows
        jr nc,.off
        push de
        ld e,48                                 ; not-address: bytes a row of the table
        mul
        ld hl,G_MASKS
        add hl,de
        pop de
.c:     ld a,e
        cp 32                                   ; not-address: columns
        jr nc,.n                                ; beside the screen
        push hl
        add hl,a
        ld a,(hl)
        pop hl
        or a
        ld a,1
        jr nz,.w
        inc a
.w:     or c
        ld c,a
.n:     inc e
        djnz .c
.off:   ld a,c
        pop de
        pop bc
        ld c,a
        inc d
        djnz .row
        ld a,c
        and 2
        ld (v_mixed),a
        ld a,c
        rrca
        ccf                                     ; no clear cell
        ret

; the wipe: the dots of WORK in colour cells whose byte of the mask table is 0 go
cells:  xor a
        ld (v_row),a
.row:   ld a,(v_row)
        cp 16
        ret nc
        ld c,a
        ld a,(v_py)
        add a,c
        ld b,a                                  ; line + 16
        and 7
        ld d,a
        ld a,8
        sub d
        ld e,a                                  ; lines to the cell's end
        add a,c
        cp 17
        jr c,.a
        ld a,16
        sub c
        ld e,a
        ld a,16
.a:     ld (v_row),a
        ld a,b
        sub 16
        jr c,.row
        cp 192                                  ; not-address: lines
        ret nc
        rrca
        rrca
        rrca
        and 31
        ld d,a
        push de
        ld e,48                                 ; not-address: bytes a row of the table
        mul
        ld hl,G_MASKS
        add hl,de
        pop de
        ld (v_cellrow),hl
        ld d,0                                  ; the unit
.u:     ld a,(v_pxu)
        add a,d
        cp 64                                   ; not-address: units of a line; below 0 is above 64
        jr nc,.n
        push de
        srl a
        ld e,a
        ld d,0
        ld hl,(v_cellrow)
        add hl,de
        ld a,(hl)
        pop de
        or a
        jr nz,.n
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,d
        add a,d
        ld l,a
        ld h,WORK >> 8
        ld b,e
        xor a
.z:     ld (hl),a
        inc l
        ld (hl),a
        ld a,l
        add a,7
        ld l,a
        xor a
        djnz .z
.n:     inc d
        ld a,d
        cp 4
        jr c,.u
        jr .row

; ---------------------------------------------------------------- the wipe out of the ring, the clear, a new match
; the wipe works on bank 5's screen: the set that belongs to it is shown
h_wstart: ENTER
        ld a,(v_half)
        xor 1                                   ; the set on show
        ld e,a
        ld d,0
        ld hl,v_screens
        add hl,de
        ld a,(hl)
        or a
        jr nz,.ok                               ; it is bank 5's
        ld hl,(v_list)                          ; the other set's list: emptied for a pass that never came, its notes are still there
        ld a,(v_old)
        ld (hl),a
        ld a,e
        xor 1
        ld e,a
.ok:    ld a,e
        ld (v_whalf),a
        ld hl,list0
        or a
        jr z,.a
        ld hl,list1
.a:     ld (v_wlist),hl
        xor a
        ld (v_cells),a
        ld a,e
        call show
        LEAVE D_WSTART, x_wstart
; a step of the wipe. The figures without the cells it blacks out were made ready in the step before (a new letter of the wipe can reach column 31
; one frame late); behind the game's shading they are shown, the masks go one byte on, as in the game's own routine, and the next are made
h_wfast: ld (v_sp),sp
        ld sp,HSTACK
        push af
        HLIB_SPEED_IN v_speed2
        pop af
        ld sp,(v_sp)
        jp x_wfast
h_wipe: ENTER
        ld a,(v_speed2)
        ld (v_speed),a
        ld a,(v_cells)
        or a
        ld a,(v_whalf)
        call nz,show                            ; not at the first step: only column 31 can be black in it
        ld hl,G_MASKS + 1
        ld de,G_MASKS
        ld bc,0x0480                            ; not-address: length
        ldir
        ld (r_hl),hl
        ld (r_de),de
        ld (r_bc),bc
        call wrender
        LEAVE D_WIPE, x_wipe
; the figures with the masks as they are now -> the half not on show
wrender: ld a,1
        ld (v_cells),a
        ld a,(v_whalf)
        xor 1
        ld (v_whalf),a
        ld hl,(v_wlist)
        jp render
h_clear: ENTER
        call allout
        LEAVE D_CLEAR, x_clear
allout: xor a
        ld (v_n0),a
        ld (v_n1),a
        call show
        ld (list1),a
        jp newlist
h_make: ENTER
        ld a,(v_ready)
        or a
        call z,convert
        LEAVE D_MAKE, x_make

; ---------------------------------------------------------------- the tape: HL = where to, DE = how many bytes
h_load: ld (v_sp),sp
        ld sp,HSTACK
        HLIB_SPEED_IN v_speed
        ld (v_to),hl
        ld (v_len),de
        xor a
        ld (v_ready),a
        ld a,(v_block)
        ld c,a
        ld a,d
        or a
        jr nz,.data
        ld a,e
        cp 16                                   ; not-address: a header's length
        jr nz,.data
        ld a,c
        inc a
        and 0xFE                                ; not-address: headers are the even ones
        cp BLOCKS
        jr c,.h
        xor a                                   ; behind the last block the tape begins again
.h:     ld c,a
.data:  ld a,c
        inc a
        cp BLOCKS
        jr c,.i
        xor a
.i:     ld (v_block),a
        ld d,c
        ld e,5
        mul
        ld hl,tape
        add hl,de
        ld a,(hl)                               ; page
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; place in it
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_len)
        or a
        sbc hl,de
        pop hl
        jr nz,.bad
        ld b,d
        ld c,e
        ld de,(v_to)
.p:     ld (v_page),a
        nextreg 0x51,a
        push hl                                 ; bytes to the page's end
        push de
        ex de,hl
        ld hl,SLOT1 * 2
        or a
        sbc hl,de
        pop de
        push bc
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.last
        ld b,h
        ld c,l
        pop hl
        or a
        sbc hl,bc
        ex (sp),hl
        ldir
        pop bc
        ld hl,SLOT1
        ld a,(v_page)
        inc a
        jr .p
.last:  pop bc
        pop hl
        ldir
        nextreg 0x51,0xFF
        push de
        pop ix
        scf
        jr .out
.bad:   or a
.out:   ld hl,0
        ex de,hl
        ld a,0
        HLIB_SPEED_OUT v_speed
        ld sp,(v_sp)
        jp x_load

; the game's or the front end's files have loaded: their places are patched again
h_code: ld hl,l_code
        ld ix,x_code
        jr patch
h_front: ld hl,l_front
        ld ix,x_front
patch:  ld (v_sp),sp
        ld sp,HSTACK
.l:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.e
        ld c,(hl)
        inc hl
        ld b,0
        ldir
        jr .l
.e:     ld (v_ready),a
        ld sp,(v_sp)
        jp (ix)

; ---------------------------------------------------------------- the pictures of a match
convert: ex af,af'
        push af
        ex af,af'
        ld bc,0x243B                           ; not-address: port number
        ld a,0x56                               ; not-address: NextReg number
        out (c),a
        inc b
        in a,(c)
        ld (v_mmu),a
        dec b
        ld a,0x57                               ; not-address: NextReg number
        out (c),a
        inc b
        in a,(c)
        ld (v_mmu + 1),a
        xor a
.set:   ld (v_set),a
        ld e,a
        ld d,0
        ld hl,b_banks
        add hl,de
        ld a,(hl)
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld a,(v_set)                            ; who it is: the game's own choice of player and opponent, four apart
        bit 1,a
        ld a,(G_WHO)
        ld hl,v_colours
        jr z,.who
        inc hl
        ld a,(G_FOE)
.who:   rrca
        rrca
        and 7
        ld (v_fig),a
        ld e,a
        swapnib
        and 0x70
        ld (hl),a
        ld a,e
        call settab
        ld hl,G_PICTURES
        xor a
.pic:   ld (v_pic),a
        ld (v_psrc),hl
        ld c,a
        ld a,(v_set)
        ld d,a
        ld e,7
        mul
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,e
        add a,PG_PIC
        nextreg 0x51,a
        ld a,c
        and 15
        add a,a
        add a,SLOT1 >> 8
        ld (v_pdst),a
        ld a,c
        cp 92                                   ; not-address: pictures; 92 to 109 are none
        jr c,.do
        cp 96                                   ; not-address
        jr nc,.do
        ld hl,G_PICTURES + 126 * 110
        ld a,96                                 ; not-address
        jr .pic
.do:    call onepic
        call paint
        ld hl,(v_psrc)
        ld de,126                               ; not-address: bytes a picture
        add hl,de
        ld a,(v_pic)
        inc a
        cp 106                                  ; not-address: behind picture 119
        jr c,.pic
        ld a,(v_set)
        inc a
        cp 4
        jp c,.set
        ld a,(v_mmu)
        nextreg 0x56,a
        ld a,(v_mmu + 1)
        nextreg 0x57,a
        nextreg 0x51,0xFF
        ld a,1
        ld (v_ready),a
        ex af,af'
        pop af
        ex af,af'
        ret

; the picture at (v_psrc) -> four patterns at (v_pdst): two dots from the left, one line from the top
onepic: ld a,(v_pdst)
        ld h,a
        ld l,0
        ld d,h
        ld e,1
        ld (hl),l
        ld bc,511                               ; not-address: bytes of four patterns, less one
        ldir
        ld hl,(v_psrc)
        ld ix,rows + 8
        ld b,21                                 ; not-address: lines
.r:     push bc
        ld c,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push de
        ld a,(hl)                               ; the mask: a dot is the figure's where it is 0, or where the ink is set
        inc hl
        cpl
        or c
        ld (ix+4),a
        ld a,(hl)
        inc hl
        cpl
        or d
        ld d,a
        ld a,(hl)
        inc hl
        cpl
        or e
        ld e,a
        ld a,(ix+4)
        call .two
        ld (ix+4),a
        ld (ix+5),d
        ld (ix+6),e
        ld (ix+7),b
        pop de
        ld a,c
        call .two
        ld (ix+0),a
        ld (ix+1),d
        ld (ix+2),e
        ld (ix+3),b
        ld bc,8
        add ix,bc
        pop bc
        djnz .r
        jr .planes
.two:   ld b,0                                  ; A D E B two dots to the right
        srl a
        rr d
        rr e
        rr b
        srl a
        rr d
        rr e
        rr b
        ret
.planes: xor a
        ld (v_acc),a
        ld (v_acc + 1),a
        ld (v_acc + 2),a
        ld (v_acc + 3),a
        ld ix,rows + 8
        ld a,(v_pdst)
        ld h,a
        ld l,8                                  ; the second line
        ld (v_pline),hl
        ld b,21                                 ; not-address: lines
.line:  push bc
        ld a,b
        cp 7                                    ; not-address: from box line 16 on
        ld iy,v_acc
        jr nc,.up
        ld iy,v_acc + 2
.up:    ld a,(ix+4)
        or (ix+5)
        or (iy+0)
        ld (iy+0),a
        ld a,(ix+6)
        or (ix+7)
        or (iy+1)
        ld (iy+1),a
        ld de,(v_pline)
        ld b,2
.half:  push bc
        push de
        call byte
        inc ix
        call byte
        inc ix
        pop hl
        ld bc,128                               ; the pattern to the right
        add hl,bc
        ex de,hl
        pop bc
        djnz .half
        ld de,4
        add ix,de
        ld hl,(v_pline)                         ; a line on; from the 16th the two patterns below
        ld a,l
        add a,8
        ld l,a
        bit 7,a
        jr z,.same
        ld l,0
        inc h
.same:  ld (v_pline),hl
        pop bc
        djnz .line
        ld b,4                                  ; which patterns hold dots
        ld hl,v_acc + 3
        ld c,0
.f:     ld a,(hl)
        dec hl
        add a,255                               ; carry: some
        rl c
        djnz .f
        push bc
        ld a,(v_set)
        ld d,a
        ld e,112                                ; not-address
        mul
        ld hl,flags
        add hl,de
        ld a,(v_pic)
        ld e,a
        ld d,0
        add hl,de
        pop bc
        ld (hl),c
        ret

; eight dots at IX (ink; +4 shape) -> DE, four bytes; the shape's dots with all four neighbours are the inside
byte:   ld a,(ix+4)
        or a
        jr nz,.some
        ld a,e                                  ; no dot of the figure: the pattern is empty there
        add a,4
        ld e,a
        ret
.some:  ld a,(ix+4 - 1)                         ; the dot to the left of each
        rrca
        ld a,(ix+4)
        rra
        ld c,a
        ld a,(ix+4 + 1)
        rlca
        ld a,(ix+4)
        rla
        and c
        and (ix+4)
        and (ix+4 - 8)
        and (ix+4 + 8)
        ld b,a
        ld a,(ix+0)
        ld c,a                                  ; C = ink: the body
        cpl
        and b
        ld b,a                                  ; B = the inside: black dots within
        or c
        cpl
        and (ix+4)
        ld l,a                                  ; L = the outline
        push hl
        push bc
        ld a,c                                  ; the left four
        swapnib
        and 15
        ld c,a
        ld a,b
        swapnib
        and 15
        ld h,a
        ld a,l
        swapnib
        call .four
        pop bc
        pop hl
        ld a,c
        and 15
        ld c,a
        ld a,b
        and 15
        ld h,a
        ld a,l
; C = body, H = inside, A = outline: four dots, by the figure's table of entries (body, inside +32, outline +64)
.four:  and 15
        ld b,a
        ld a,h
        add a,a
        add a,32                                ; not-address
.low1:  add a,0                                 ; the table's place, set for each of the four sets
        ld l,a
.high:  ld h,0
        ld a,(hl)
        ld iyh,a
        inc l
        ld a,(hl)
        ld iyl,a
        ld a,b
        add a,a
        add a,64                                ; not-address
.low2:  add a,0
        ld l,a
        ld a,iyh
        or (hl)
        ld iyh,a
        inc l
        ld a,iyl
        or (hl)
        ld iyl,a
        ld a,c
        add a,a
.low3:  add a,0
        ld l,a
        ld a,iyh
        or (hl)
        ld (de),a
        inc de
        inc l
        ld a,iyl
        or (hl)
        ld (de),a
        inc de
        ret
; A = the figure (0 to 2 players, 3 to 7 opponents): its table of entries
settab: rrca                                    ; 128 bytes each
        ld h,a
        and 0x80
        ld (byte.low1 + 1),a
        ld (byte.low2 + 1),a
        ld (byte.low3 + 1),a
        ld a,h
        and 0x7F
        add a,entries >> 8
        ld (byte.high + 1),a
        ret

; painted dots of this picture, if any: the paint pages (figure and picture -> place; there: count, then line, byte, eight dots; 0 = as made)
paint:  nextreg 0x56,PG_PAINT
        ld a,(v_fig)
        ld d,a
        ld e,224                                ; not-address: 112 words a figure
        mul
        ld a,(v_pic)
        ld l,a
        ld h,G_PICTURES >> 9                    ; slot 6 again: here the paint pages'
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jp z,.e
        ld a,d                                  ; the page it lies in; the next one too, it may run over
        rlca
        rlca
        rlca
        and 7
        add a,PG_PAINT
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld a,d
        and 0x1F
        or G_PICTURES >> 8                      ; slot 6
        ld d,a
        ex de,hl
        ld b,(hl)
        inc hl
.l:     push bc
        ld b,(hl)                               ; line
        inc hl
        ld c,(hl)                               ; byte
        inc hl
        ld ix,.fwd
        ld a,(v_set)
        rrca
        jr nc,.f                                ; the second and fourth set are turned pictures
        ld a,2
        sub c
        ld c,a
        ld ix,.back
        inc hl
        inc hl
        inc hl
.f:     inc b                                   ; line of the box
        ld a,(v_pdst)
        ld d,a
        ld a,b
        cp 16
        jr c,.up
        inc d
        sub 16
.up:    add a,a
        add a,a
        add a,a
        ld e,a
        ld a,c
        add a,a
        add a,a
        inc a                                   ; bytes from the box's left: 1 to 12
        ld c,a
        ld b,4
.b:     push de
        ld a,c
        cp 8
        jr c,.in
        add a,128 - 8
.in:    add a,e
        ld e,a
        jp (ix)
.back:  ld a,(hl)
        dec hl
        swapnib
        jr .put
.fwd:   ld a,(hl)
        inc hl
.put:   push hl
        push bc
        ld c,a
        ld a,(de)
        ld b,a
        and 0xF0
        jr z,.r                                 ; no dot of the figure
        ld a,c
        and 0xF0
        jr z,.r
        ld h,a
        ld a,b
        and 0x0F
        or h
        ld b,a
.r:     ld a,b
        and 0x0F
        jr z,.w
        ld a,c
        and 0x0F
        jr z,.w
        ld h,a
        ld a,b
        and 0xF0
        or h
        ld b,a
.w:     ld a,b
        ld (de),a
        pop bc
        pop hl
        pop de
        inc c
        djnz .b
        ld a,(v_set)
        rrca
        jr nc,.n
        ld de,5
        add hl,de
.n:     pop bc
        djnz .l
.e:     ld a,(v_set)
        ld e,a
        ld d,0
        ld hl,b_banks
        add hl,de
        ld a,(hl)
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ret

out128:
        DUP 128
        outinb
        EDUP
        ret
ldi128:
        DUP 128
        ldi
        EDUP
        ret

b_banks: db 3,1,4,6                             ; the game's banks: player, player turned, opponent, opponent turned
b_place: db 0,1,0,0,2,2,3,0                     ; bank -> which of the four
v_ready: db 0
v_fig:  db 0
v_colours: db 0,0x30                          ; the two wrestlers' sixteens, as an attribute has them
v_block: db 28                                  ; not-address: the tape stands behind the front end's files
v_over: db 0                                    ; 1: a list was full
v_sp:   dw 0
v_r:    ds 3
v_speed: db 0
v_speed2: db 0
v_list: dw list0
v_end:  dw list0 + 1
v_half: db 0
v_passed: db 0
v_last: dw 0
v_late: dw 0
v_old:  db 0                                    ; notes the list held before it was emptied
v_screens: db 0xFF,0xFF
v_n0:   db 0
v_n1:   db 0
v_n:    db 0
v_shown: db 0
v_rhalf: db 0
v_pat:  db 0
v_left: db 0
v_cl:   db 0
v_set:  db 0
v_flags: db 0
v_page: db 0
v_src:  dw 0
v_xu:   db 0
v_y16:  db 0
v_pxu:  db 0
v_py:   db 0
v_u:    db 0
v_row:  db 0
v_cellrow: dw 0
v_cells: db 0
v_mixed: db 0
v_wide: db 0
v_wlist: dw list0
v_whalf: db 0
v_to:   dw 0
v_len:  dw 0
v_mmu:  dw 0
v_pic:  db 0
v_psrc: dw 0
v_pdst: db 0
v_pline: dw 0
v_acc:  ds 4
tape:   ds BLOCKS * 5                           ; page, place, length: filled by the build
l_code: ds 160                                  ; address, count, bytes: filled by the build
l_front: ds 48
list0:  ds 1 + MOSTEV * EVLEN
list1:  ds 1 + MOSTEV * EVLEN
attrs0: ds NSPR * 5
attrs1: ds NSPR * 5
        ds 4
rows:   ds 23 * 8 + 4                           ; a line: four bytes ink, four bytes shape
flags:  ds 4 * 112
        ALIGN 32
keeps:  ds 32                                   ; four covered dots -> two bytes that keep the others: filled by the build
        ALIGN 256
entries: ds 8 * 128                             ; a figure: four dots -> two bytes, for body, inside, outline: filled by the build
WORK:   ds 128
code_end:
        ASSERT $ <= HSTACK - 0x80               ; not-address

        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0                                  ; 256 entries of two bytes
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
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the higher number in front
        ret
colours: ds 512                                 ; stored by the build
setup_end:

        SAVEBIN "wwf_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "wwf_code.bin",code,code_end-code
        SAVEBIN "wwf_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

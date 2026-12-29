; Fat Worm Blows a Sparky (Durell 1986, 48K): a steady pace and modern controls. nexclash/fat_worm.py builds it and puts the
; sites in; games/fat_worm.md has the measurements behind the numbers here.
;
; The game never waits: a pass of its loop (0x7638) takes as long as the picture is heavy, 4 to 20 frames. Here the six calls
; that move, clear and draw run at 28 MHz, and the finished picture is copied to the screen every 6 frames exactly, as the
; beam leaves it. The two routines that make sound while they clear and copy stay at 3.5 MHz while they sound, so the pitch
; is the game's own. The game's logic, its order and its random numbers are untouched.
;
; The game runs with interrupts off throughout, with SP at 0xF000 or in its drawing buffer. Every hook here is reached with
; SP at 0xF000. None of the 48K is free for them: the list of things to draw, from 0xEB7E up, has no limit of its own (0xED2D with
; 17 objects on the board), and the stack comes down to meet it. So they have a page of their own, mapped at 0x2000 over the
; ROM. The game uses the ROM for its letters alone (0x3D00), which `start` copies into the page from the player's own ROM.
        DEVICE ZXSPECTRUMNEXT
FRAMES  EQU 6                   ; frames a pass
NL      EQU 312                 ; lines a frame (48K; the start-up code sets 50 Hz)
SHOW    EQU 192                 ; the first line under the picture: when it is copied to the screen
LATE    EQU 240                 ; not from this line on
SAMPLE  EQU 150                 ; lines between two looks at the controls while waiting

CONTROL EQU 0x8057              ; the game's: bit 0 right, 1 left, 2 faster, 3 slower, 4 halt, 5 blaster, 6 burper, 7 quit
FIRED   EQU 0x8053              ; the game's: a shot is asked for
FIREHELD EQU 0x8054             ; the game's: 0 when neither fire key was held at the last look
SOUND_C EQU 0x8055              ; the period of the sound the copy makes, 0 for none
SOUND_B EQU 0x8056              ; and of the one the clear makes
TUNE    EQU 0xE4B0              ; a run of sounds is playing (the copy takes the next one)
VARS    EQU 0x8004              ; the game's variables that the tape leaves at zero
VARS_LEN EQU 0x8055 - VARS
KEMP    EQU 0xE868              ; 14: the title's Kempston line is on

HOOK_PAGE EQU 22                ; bank 11's lower half
; the game's code for its joystick, 0x7C2D-0x7C51, which k_read takes the place of: 27 zeros for the G+H menu (nxc's
; play_menu.py --way), and three of its bytes as options, on when they are 0
menu_way EQU 0x7C2D
opt_pace EQU 0x7C4E             ; the original's own pace
opt_hold EQU 0x7C4F             ; the worm brakes when "faster" is let go
opt_fast EQU 0x7C50             ; 5 frames a pass, not 6
; and two bytes of the game's test for four bugs, 0x77CC-0x77CF, which s_bugs takes the place of
opt_three EQU 0x77CC            ; three bugs kill
opt_none EQU 0x77CD             ; bugs never do
; the hooks' variables, in the same dead code and in the game's key test at 0xD340-0xD343, which h_key takes the place of: not in
; the page at 0x2000, where a simulator with a plain ROM would not let them be written. nexclash/fat_worm.py sets their first values
last    EQU 0x7C48              ; word: the clock: the line at the last reading
el      EQU 0x7C4A              ; word: lines since the last picture was shown
samp    EQU 0x7C4C              ; word: el at the last look at the controls
prev    EQU 0xD340              ; the controls at the last look; first 0xFF
latch   EQU 0xD341              ; pressed since the game last asked
quit_n  EQU 0xD342              ; passes the quit key has been held
title_p EQU 0xD343              ; the pad's buttons at the title's last look; first 0xFF

        ORG 0x2000
hooks_org:

; ---- the clock. All registers kept.
; tick: called at least once a frame. tick_b, tick_c: after the clear or the copy at 3.5 MHz, which can pass a whole frame unseen;
; they last at least 184 and 325 lines and less than a frame more than that, so a shorter reading is a frame short.
tick_b: push hl
        ld hl,175
        jr tick_l
tick_c: push hl
        ld hl,280
        jr tick_l
tick:   push hl
        ld hl,0
tick_l: push af
        push bc
        push de
        push hl
        call line
        ld de,(last)
        ld (last),hl
        or a
        sbc hl,de
        jr nc,.n
        ld de,NL
        add hl,de
.n:     pop de                  ; the least it can be
        or a
        sbc hl,de
        jr nc,.m
        ld bc,NL
        add hl,bc
.m:     add hl,de
        ld de,(el)
        add hl,de
        ld (el),hl
        pop de
        pop bc
        pop af
        pop hl
        ret

line:   ld bc,0x243B            ; HL = the video line, 0 the first of the picture. AF, BC lost
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

fast:   ld a,(opt_pace)         ; 28 MHz, unless the original's pace is chosen. AF lost
        or a
        ret z
        nextreg 7,3
        ret
slow:   nextreg 7,0             ; 3.5 MHz. All kept
        ret

; ---- the loop's calls
s_move: ld a,0xFF               ; 765C, for CALL 9CF1
        ld (title_p),a
        call fast
        call tick
        jp 0x9CF1
s_things: call peek             ; 765F, for CALL D438
        jp 0xD438
s_turn: call peek               ; 7662, for CALL AAF3
        jp 0xAAF3
s_clear: call tick              ; 7665, for CALL EAA9
        ld a,(SOUND_B)
        or a
        jr z,.q
        call slow
        call 0xEAA9
        call fast
        jp tick_b
.q:     call 0xEAA9
        jp tick
s_draw: call tick               ; 7668, for CALL B2F4
        call 0xB2F4
        jp tick
s_drawn: call peek              ; B34D, for JP B306: after each object drawn
        jp 0xB306

s_show: call tick               ; 766B, for CALL E9E8: the picture is ready
        ld a,(opt_pace)
        or a
        jr z,.copy
.w:     call look
        call tick
        ld hl,(el)
        ld de,NL*FRAMES - 180
        ld a,(opt_fast)
        or a
        jr nz,.p
        ld de,NL*(FRAMES - 1) - 180     ; the longest pass takes 4.4 frames, so 5 always do
.p:
        or a
        sbc hl,de
        jr c,.w
        ld hl,(last)            ; then the next time the beam leaves the picture: always the same place in the frame, so
        ld a,h                  ; 6 frames after the last one, or a whole frame more if the work was not done by then
        or a
        jr nz,.w
        ld a,l
        cp SHOW
        jr c,.w
        cp LATE
        jr nc,.w
        ld hl,0
        ld (el),hl
        ld h,0xFF               ; one more look soon after
        ld (samp),hl
.copy:  ld a,(SOUND_C)
        ld hl,TUNE
        or (hl)
        jr z,.q
        call slow
        call 0xE9E8
        jp tick_c
.q:     call 0xE9E8
.t:     call tick
        jp slow

s_map:  call fast               ; 768E, for CALL CE0A: the map, all of it again when the worm enters another part of the board, which
        call tick               ; takes up to 1.7 frames at 3.5 MHz
        call 0xCE0A
        jr s_show.t

; the bugs on the worm: C = 4 less one for each of its first three parts with a bug on, A = the bugs on the fourth less one, with the
; flags of that. The game ends when all four have one
s_bugs: jp m,.n                 ; 77C9, for JP M,77D0; DEC C; JP Z,7815
        dec c
.n:     ld a,(opt_none)
        or a
        jr z,.on
        ld a,(opt_three)
        or a
        ld a,c
        jr nz,.four
        dec a                   ; one part without a bug is enough
        jp z,0x7815
        inc a
.four:  or a
        jp z,0x7815
.on:    jp 0x77D0

; ---- the controls
; look: a look at the controls every SAMPLE lines, while waiting and between the parts of the work, so that a short tap between two
; passes counts. AF, BC, DE, HL lost
peek:   call tick
        ld a,(opt_pace)
        or a
        ret z
look:   ld hl,(el)
        push hl
        ld de,(samp)
        or a
        sbc hl,de
        ld de,SAMPLE
        or a
        sbc hl,de
        pop hl
        ret c
        ld (samp),hl
        ld hl,0x7BE0            ; the game's key table, as the player set it
        ld e,1
.k:     ld a,(hl)
        inc hl
        call 0x7BE8             ; carry clear: held
        ccf
        rl e
        jr nc,.k
        ld a,e
        call extra
        ; fall into fresh

; fresh: A = the controls now. What was not held at the last look is kept for the game, whose own rule for the two fire keys
; stays: a shot for a press when neither was held. AF, BC, HL lost
fresh:  ld hl,prev
        ld b,(hl)
        ld (hl),a
        ld c,a
        ld a,b
        cpl
        and c
        and 0x7F                ; not the quit key
        ld c,a
        and 0x60
        jr z,.n
        ld a,b
        and 0x60
        jr nz,.n
        ld (FIREHELD),a         ; 0: a press of its own
.n:     ld a,(latch)
        or c
        ld (latch),a
        ret

; 7C29, in the game's own look at the keys, when they are in A: the cursor keys and the pad, the presses since the last look, and the
; quit key only when it is held for 8 passes, about a second.
k_read: push hl
        call extra
        push af
        call fresh
        pop af
        ld hl,latch
        or (hl)
        ld (hl),0
        ld hl,quit_n
        bit 7,a
        jr nz,.q
        ld (hl),0
        jr .n
.q:     inc (hl)
        bit 3,(hl)
        jr nz,.n
        and 0x7F
.n:     ld c,a
        ld a,(opt_hold)
        or a
        jr nz,.s
        bit 2,c
        jr nz,.s
        set 3,c
.s:     ld a,c
        ld (CONTROL),a
        pop hl
        jp 0x7C52

; extra: A = control bits -> A with the cursor keys (CAPS SHIFT and 5 6 7 8, as the Next's own send them) and the pad. BC, DE, HL lost
extra:  ld e,a
        ld a,0xFE
        in a,(0xFE)
        rra
        jr c,.pad
        ld a,0xF7
        in a,(0xFE)
        bit 4,a                 ; 5
        jr nz,.r
        set 1,e
.r:     ld a,0xEF
        in a,(0xFE)
        bit 2,a                 ; 8
        jr nz,.u
        set 0,e
.u:     bit 3,a                 ; 7
        jr nz,.d
        set 2,e
.d:     bit 4,a                 ; 6
        jr nz,.pad
        set 3,e
.pad:   call pad
        ld b,a
        and 15
        ld d,0
        ld c,e
        ld e,a
        ld hl,0x7C03            ; the game's own table: right, left, slower, faster
        add hl,de
        ld a,(hl)
        or c
        ld c,a
        bit 4,b                 ; fire (B): the blaster, or the burper with down held, as the game has it
        jr z,.nb
        ld a,0x20
        bit 2,b
        jr z,.f
        add a,a
.f:     or c
        ld c,a
        jr .na
.nb:    bit 6,b                 ; A: the burper. A one-button stick presses A with B on a pad port, so not then
        jr z,.na
        set 6,c
.na:    bit 5,b                 ; C, or a second fire button: the burper
        jr z,.nc
        set 6,c
        ld a,c
        ret
.nc:    bit 7,b                 ; START: halt. Not with C, for the same reason
        jr z,.ns
        set 4,c
.ns:    ld a,c
        ret

pad:    ld a,(KEMP)             ; A = the pad, 0 when the title's Kempston line is off. F lost
        cp 14
        ld a,0
        ret nz
        in a,(0x1F)
        ret

buttons: call pad               ; A = the pad's buttons, Z when none
        and 0xF0
        ret

; ---- the other screens
t_key:  call buttons            ; E51C, at the title: a button starts the game, once all were let go
        ld hl,title_p
        ld c,(hl)
        ld (hl),a
        jr z,.k
        ld a,c
        or a
        jp z,0x757F
.k:     ld a,0x23               ; the game's: key 0
        call 0x7BE8
        jp 0xE521

n_key:  call buttons            ; 7CA8, at the opening notice: any key or button goes on
        jr z,.k
        ld a,1
        jp 0x7CAC
.k:     xor a
        in a,(0xFE)
        cpl
        jp 0x7CAC

h_key:  call buttons            ; D33D, halted: any key or button goes on
        ld c,a
        xor a
        in a,(0xFE)
        cpl
        and 31
        or c
        jp z,0xD0B5
.r:     call 0x7C13             ; the key that halts the game also ends it: not again until it is let go
        ld a,(CONTROL)
        bit 4,a
        jr nz,.r
        ld a,0xFF               ; and a fire button that ends it is no shot
        ld (FIREHELD),a
        inc a
        ld (FIRED),a
        jp 0xD346

hooks_end:
        ASSERT $ <= 0x3C00
        SAVEBIN "fat_worm_hooks.bin",hooks_org,hooks_end-hooks_org

; ---- once, before the game: over the tape's own loader, which has done its work; the game's drawing buffer then takes the place
        ORG 0xFB00
start:  nextreg 0x52,HOOK_PAGE  ; the ROM's letters into the hooks' page, seen at 0x4000 for this
        ld hl,0x3C00
        ld de,0x5C00
        ld bc,0x0400
        ldir
        nextreg 0x52,10         ; the screen's page again
        nextreg 0x51,HOOK_PAGE  ; and from here on the hooks' page in the place of the ROM's upper half
        ld hl,0x4000            ; 7C92: where the opening notice is printed, which a snapshot of it has moved on
        ld (0x7CCB),hl
        ld hl,VARS              ; and the game's variables, where the start-up code was, to the zeros they are
        ld de,VARS + 1
        ld bc,VARS_LEN - 1
        ld (hl),0
        ldir
        ld hl,0x4000            ; the screen as the tape's loader leaves it: clear, yellow on blue
        ld de,0x4001
        ld bc,0x1800
        ld (hl),l
        ldir
        ld bc,0x02FF
        ld (hl),0x0E
        ldir
        ld a,(0xFC00)
        and a
        jp 0x7C96
start_end:
        ASSERT $ <= 0xFBAA
        SAVEBIN "fat_worm_start.bin",start,start_end-start

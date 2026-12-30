; Fat Worm Blows a Sparky (Durell 1986, 48K): new controls, and on the menu a steady speed and smooth scrolling. nexclash/fat_worm.py
; builds it and puts the sites in; games/fat_worm.md has the measurements behind the numbers here.
;
; The game never waits: a pass of its loop (0x7638) takes as long as the picture is heavy, 4 to 20 frames. With no line of the menu
; on it does so here too: every hook then goes straight to the game's own routine, at 3.5 MHz.
;
; "Enhanced speed": the six calls that move, clear and draw run at 28 MHz, and the finished picture is copied to the screen every 6
; frames exactly, as the beam leaves it ("Harder: faster game": 5). The two routines that make sound while they clear and copy stay
; at 3.5 MHz while they sound, so the pitch is the game's own.
;
; "Enhanced scrolling" has that pace, and between two passes' pictures two more, 2 frames apart: the places of the worm, its body and
; the things on the board on their way from the pass before (P) to this one (Q), drawn by the game's own routines. Each is made for
; the frame it can be ready for, 2 and 4 if there is time: as far on as the time then is, so that all moves evenly. They run in copies of the four 8K pages they write to (shadows), so nothing they do reaches the game. The order in a
; pass: the game's moves and its list of things to draw; picture 1; the pass's own picture; picture 2. Picture 1 is given up in
; time for the pass's own, which picture 2 cannot hold up at all.
;
; The game's logic, its order and its random numbers are untouched by all of it.
;
; The game runs with interrupts off throughout, with SP at 0xF000 or in its drawing buffer. Every hook here is reached with
; SP at 0xF000. None of the 48K is free for them: the list of things to draw, from 0xEB7E up, has no limit of its own (0xED2D with
; 17 objects on the board), and the stack comes down to meet it. So they have a page of their own, mapped at 0x2000 over the
; ROM. The game uses the ROM for its letters alone (0x3D00), which `start` copies into the page from the player's own ROM.
        DEVICE ZXSPECTRUMNEXT
NL         EQU 312                              ; lines a frame (48K; the start-up code sets 50 Hz)
SHOW       EQU 128                              ; the first line under the game's picture, which is the screen's upper two thirds: from here on a copy
WINDOW     EQU 172                              ; at 28 MHz stays ahead of the beam, up to this many lines later
SAMPLE     EQU 150                              ; lines between two looks at the controls while waiting
FAR        EQU 24                               ; a thing further on than this many units (a square is 256) is another one, or has jumped

CONTROL    EQU SITE_LOCAL_VAR_CONTROLS          ; the game's: bit 0 right, 1 left, 2 faster, 3 slower, 4 halt, 5 blaster, 6 burper, 7 quit
FIRED      EQU SITE_LOCAL_VAR_FIRED             ; the game's: a shot is asked for
FIREHELD   EQU SITE_LOCAL_VAR_FIRE_HELD         ; the game's: 0 when neither fire key was held at the last look
SOUND_C    EQU SITE_LOCAL_VAR_SOUND_COPY        ; the period of the sound the copy makes, 0 for none
SOUND_B    EQU SITE_LOCAL_VAR_SOUND_CLEAR       ; and of the one the clear makes
TUNE       EQU SITE_LOCAL_VAR_TUNE              ; a run of sounds is playing (the copy takes the next one)
COUNT      EQU SITE_LOCAL_VAR_PASSES            ; word: passes
PARTS      EQU SITE_LOCAL_VAR_PARTS             ; the parts of the worm's body
WORM       EQU SITE_LOCAL_WORM                  ; words: its x and y in its square; 7FFE its height
BODY       EQU SITE_LOCAL_BODY                  ; 16 bytes a part: three words from the part before, 2 bytes, then 8 AAF3 works out: its corners
THINGS     EQU SITE_LOCAL_OBJECTS_LIST          ; 30 bytes each: type, life, square x y (the worm's is 2 2), words x and y in it, sizes, two words more
THINGS_END EQU SITE_LOCAL_OBJECTS_END           ; word: up to here
LISTS      EQU SITE_LOCAL_SCENERY               ; the scenery of the nine squares round the worm: nine words and what is between them, 26 bytes
VARS       EQU SITE_LOCAL_VARS_FIRST            ; the game's variables that the tape leaves at zero
VARS_LEN   EQU SOUND_C - VARS
STACK      EQU SITE_BUFFER_BASE                 ; the game's SP in its loop
BLOCK      EQU SITE_LOCAL_OBJECTS_BLOCK         ; the things and the worm, 0x390 bytes
SLOT       EQU 0x2000                           ; what a page is
KEMP       EQU SITE_LOCAL_TEXT_KEMPSTON         ; 14: the title's Kempston line is on

; 8K pages. The game's own are 10 11 4 5 0 1 from 0x4000 up
HOOK_PAGE  EQU 22                               ; bank 11's lower half
KEPT       EQU 23                               ; what is kept of the pass before, seen at 0x4000: 0x6000-0x7FFF of it 0x2000 lower, and
kept8      EQU HW_SCREEN + 0x100                ; 0x8000-0x80FF as they are before AAF3, and
kept_now   EQU HW_SCREEN + 0x800                ; 0x7C70-0x7FFF as they are after it: the drawing counts in the things (+28), a picture of the pass at a time
kept_count EQU HW_SCREEN                        ; word: COUNT, of that pass
kept_parts EQU HW_SCREEN + 2                    ; PARTS; 0: nothing kept yet
whole      EQU HW_SCREEN + 3                    ; COUNT's low byte of the pass that SHADOW6 was copied whole for
edge_x     EQU HW_SCREEN + 4                    ; how far the worm's square moves this pass, -1 0 1; then what of it the in-between has done already
edge_y     EQU HW_SCREEN + 6
began      EQU HW_SCREEN + 8                    ; word: el when the last picture was begun
took       EQU HW_SCREEN + 10                   ; word: the lines it took
first      EQU HW_SCREEN + 12                   ; not 0: this pass has a picture 1
SHADOW6    EQU 24                               ; the game's pages at 0x6000, 0x8000, 0xA000 for the in-between pictures
SHADOW8    EQU 25
SHADOWA    EQU 26
SHADOWE    EQU 27                               ; and at 0xE000 for picture 1; 28 for picture 2: each has the buffer its picture is made in
corners    EQU SITE_MAIN_LOOP + 8               ; in SHADOW6, over the game's loop, which never runs there: 8 bytes a part
due        EQU SITE_MAIN_LOOP + 6               ; there too: the frame the picture is for
short      EQU SITE_MAIN_LOOP + 7               ; and lines to add to what it took: not 0 as long as it is not ready

; the game's code for its joystick, 0x7C2D-0x7C51, which k_read takes the place of: 27 zeros for the G+H menu (nxc's
; play_menu.py --way), and four of its bytes as options, on when they are 0
menu_way   EQU SITE_LOCAL_CONTROLS_JOYSTICK
opt_speed  EQU menu_way + 33                    ; "Enhanced speed"
opt_hold   EQU menu_way + 34                    ; the worm brakes when "faster" is let go
opt_fast   EQU menu_way + 35                    ; "Harder: faster game": 5 frames a pass, not 6
opt_smooth EQU menu_way + 36                    ; "Enhanced scrolling"
; and two bytes of the game's test for four bugs, 0x77CC-0x77CF, which s_bugs takes the place of
opt_three  EQU SITE_LOCAL_BUGS_TEST + 3         ; three bugs kill
opt_none   EQU SITE_LOCAL_BUGS_TEST + 4         ; bugs never do
; the hooks' variables, in the same dead code and in the game's key test at 0xD340-0xD345, which h_key takes the place of: not in
; the page at 0x2000, where a simulator with a plain ROM would not let them be written. nexclash/fat_worm.py sets their first values
last       EQU menu_way + 27                    ; word: the clock: the line at the last reading
el         EQU menu_way + 29                    ; word: lines since the last pass's picture, from line SHOW of the frame that was shown in
samp       EQU menu_way + 31                    ; word: el at the last look at the controls
prev       EQU SITE_LOCAL_HALTED_KEY            ; the controls at the last look; first 0xFF
latch      EQU SITE_LOCAL_HALTED_KEY + 1        ; pressed since the game last asked; bit 7: a fire key was, with neither held before
quit_n     EQU SITE_LOCAL_HALTED_KEY + 2        ; passes the quit key has been held
title_p    EQU SITE_LOCAL_HALTED_KEY + 3        ; the pad's buttons at the title's last look; first 0xFF
stage      EQU SITE_LOCAL_HALTED_KEY + 4        ; 0: the original's pace, or not in the loop; 1: the steady one; 2, 3: picture 1 or 2 is being drawn
ready      EQU SITE_LOCAL_HALTED_KEY + 5        ; bits 0-2: picture 1 is ready and not shown yet, for this frame; bits 4-6: picture 2

        MACRO NR reg,value      ; NEXTREG by its ports, as a simulator can follow it. AF, BC lost
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,reg
        out (c),a
        inc b
        ld a,value
        out (c),a
        ENDM
        MACRO PAGE slot,page
        NR 0x50 + slot,page
        ENDM

        MACRO TIMES part
.n      = 0
        DUP 256
        db high (.n * part)
.n      = .n + 1
        EDUP
.n      = 0
        DUP 256
        db low (.n * part)
.n      = .n + 1
        EDUP
        ENDM

        ORG 0x2000
hooks_org:

; ---- the clock. All registers kept.
; tick: called at least once a frame. tick_c: after the copy at 3.5 MHz, which can pass a whole frame unseen; it lasts at least 312
; lines and less than a frame more than that, so a shorter reading is a frame short.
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

line:   ld bc,HW_PORT_NEXT_REG_SELECT ; HL = the video line, 0 the first of the picture. AF, BC lost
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

speed:  push bc                 ; E: the clock, 3 for 28 MHz. The rest kept
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        out (c),e
        pop bc
        ret
fast:   push af
        push de
        ld e,3
.s:     call speed
        pop de
        pop af
        ret
slow:   push af
        push de
        ld e,0
        jr fast.s

paced:  ld a,(opt_speed)        ; Z: a line of the menu with the steady pace is on. AF lost
        or a
        ret z
        ld a,(opt_fast)
        or a
        ret z
        ld a,(opt_smooth)
        or a
        ret

; ---- the loop's calls. With stage 0 each is the game's own routine and nothing else
s_move: ld a,0xFF               ; 765C, for CALL 9CF1
        ld (title_p),a
        call paced
        ld a,0
        jr nz,.o
        call fast
        call tick
        inc a
.o:     ld (stage),a
        jp SITE_LOCAL_MOVE_ENTRY

s_things: ld a,(stage)          ; 765F, for CALL D438
        or a
        call nz,peek
        jp SITE_LOCAL_THINGS_ENTRY

s_turn: ld a,(stage)            ; 7662, for CALL AAF3
        or a
        jp z,SITE_LOCAL_TURN_ENTRY
        call peek
        ld a,(opt_smooth)
        or a
        jp nz,SITE_LOCAL_TURN_ENTRY
        PAGE 2,KEPT             ; what AAF3 begins from, for the in-betweens
        ld hl,SITE_LOCAL_VARS_PAGE
        ld de,kept8
        ld bc,0x0100
        call copy
        PAGE 2,10
        call SITE_LOCAL_TURN_ENTRY    ; first for the pass itself: what it does to the board is done once
        PAGE 2,KEPT
        ld hl,BLOCK
        ld de,kept_now
        ld bc,0x0390
        call copy
        PAGE 2,10
        call tick
        ld a,2
        jp between              ; which returns to the game

s_clear: ld a,(stage)           ; 7665, for CALL EAA9
        or a
        jp z,SITE_LOCAL_CLEAR_ENTRY
        call peek
        ld a,(SOUND_B)
        or a
        jr nz,.loud
        call SITE_LOCAL_CLEAR_ENTRY
        jp tick
.loud:  call slow
        call sweep
        call tick               ; 112 lines
        call fast
        call SITE_LOCAL_CLEAR_WALLS ; the rest of EAA9: the walls
        jp tick

; EAA9's own first half, which makes the sound: the same instructions, so the same times
sweep:  ld (SITE_LOCAL_VAR_STACK),sp
        ld sp,0
        ld de,0xFFFF
        ld a,(SOUND_B)
        ld l,a
        ld h,a
        ld a,1
        ld b,64
.l:
        DUP 2
        DUP 16
        push de
        EDUP
        dec l
        jp nz,$ + 8
        ld l,h
        xor 0xF8
        out (0xFE),a
        EDUP
        djnz .l
        ld sp,(SITE_LOCAL_VAR_STACK)
        ret

s_draw: ld a,(stage)            ; 7668, for CALL B2F4
        or a
        jp z,SITE_LOCAL_DRAW_ENTRY
        call peek
        call SITE_LOCAL_DRAW_ENTRY
        jp tick

s_drawn: ld a,(stage)           ; B34D, for JP B306: after each object drawn
        or a
        jp z,SITE_LOCAL_DRAW_NEXT
        call peek
        ld a,(stage)
        cp 2
        jp c,SITE_LOCAL_DRAW_NEXT
        call late
        jp c,SITE_LOCAL_DRAW_NEXT
        jp between.out          ; the picture is given up

s_show: ld a,(stage)            ; 766B, for CALL E9E8: the picture is ready
        or a
        jp z,SITE_COPIER_ENTRY
        call peek
        ld a,(opt_smooth)
        or a
        ld a,3
        jp z,between            ; which comes back to .w
.w:     call peek
        call frames
        ld hl,(el)
        or a
        sbc hl,de
        jr c,.w
        call window             ; the first time the beam is under the picture after that: always the same place in the frame, so
        jr nc,.w                ; 6 frames after the last one, or a whole frame more if the work was not done by then
        ld (el),hl
        ld hl,-0x100            ; one more look soon after
        ld (samp),hl
        xor a
        ld (ready),a
        ld a,(SOUND_C)
        ld hl,TUNE
        or (hl)
        jr z,.q
        ld a,1                  ; first without the sound, in 40 lines: then the game's own, which makes the sound as it copies the
        call shot               ; same picture once more
        call tick
        call slow
        call SITE_COPIER_ENTRY
        call tick_c
        call fast
        jr .k
.q:     call SITE_COPIER_ENTRY
        call tick
.k:     ld a,(opt_smooth)
        or a
        call z,keep
        jp slow

s_map:  ld a,(stage)            ; 768E, for CALL CE0A: the map, all of it again when the worm enters another part of the board, which
        or a                    ; takes up to 1.7 frames at 3.5 MHz
        jp z,SITE_LOCAL_MAP_ENTRY
        call fast
        call tick
        call SITE_LOCAL_MAP_ENTRY
        call tick
        xor a                   ; the game's other scenes have drawing loops of their own
        ld (stage),a
        jp slow

frames: ld a,(opt_fast)         ; DE = the lines of a pass. AF lost
        or a
        ld de,NL*5
        ret z
        ld de,NL*6
        ret

window: ld hl,(last)            ; carry: the beam is under the picture. HL = the lines from SHOW then. AF, DE lost
        ld de,-SHOW
        add hl,de
        ret nc
        ld de,WINDOW
        or a
        sbc hl,de
        add hl,de
        ret

; carry: there is still time for the picture being drawn (stage). Picture 1 as long as the pass's own can still be ready, picture 2
; as long as it can be shown. AF, DE, HL lost
late:   ld a,(opt_fast)
        or a
        ld a,(stage)
        jr z,.five
        ld hl,NL*3 + 158
        cp 3
        jr nz,.c
        ld hl,NL*5 + 140
        jr .c
.five:  ld hl,NL*2 + 170
        cp 3
        jr nz,.c
        ld hl,NL*4 + 160
.c:     ld de,(el)
        scf
        ex de,hl
        sbc hl,de               ; el - limit - 1
        ret

; serve: the in-between picture that is ready, once the frame it is for has come. AF, BC, DE, HL, IX lost
serve:  ld a,(ready)
        or a
        ret z
        call window
        ret nc
        ld a,(ready)
        and 0x70
        jr z,.one
        rrca
        rrca
        rrca
        rrca
        call since
        jr c,.one
        xor a                   ; picture 1 no more, if it was not shown
        ld (ready),a
        ld a,SHADOWE + 1
        jr shot
.one:   ld a,(ready)
        and 7
        ret z
        call since
        ret c
        ld a,(ready)
        and 0x70
        ld (ready),a
        ld a,SHADOWE
        jr shot

since:  ld b,a                  ; no carry: frame A has begun. AF, B, DE, HL lost
        ld hl,(el)
        ld de,NL
        or a
.l:     sbc hl,de
        ret c
        djnz .l
        ret

; shot: A = the page of a finished picture -> the screen, at 28 MHz without a sound. AF, BC, DE, HL, IX lost
shot:   ld e,a
        PAGE 7,e
        ld ix,0
        add ix,sp
        ld sp,STACK
        ld hl,HW_SCREEN
.t:     ld b,8
.r:
        DUP 15
        pop de
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        EDUP
        pop de
        ld (hl),e
        inc l
        ld (hl),d
        ld a,l
        sub 31
        ld l,a
        inc h
        dec b
        jp nz,.r
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        jr nz,.t
        ld a,h
        add a,8
        ld h,a
        cp 0x50
        jr c,.t
        ld a,(stage)            ; the page that was there: the game's, or the one a picture is being drawn in
        cp 2
        ld e,1
        jr c,.p
        add a,SHADOWE - 2
        ld e,a
.p:     PAGE 7,e
        ld sp,ix
        ret

; copy: BC bytes from HL to DE by DMA, at 28 MHz only: at 3.5 MHz it copies wrong on core 3.02.00 (docs/TECHNIQUES.md 1.0). AF lost
copy:   ld a,0x83
        out (0x6B),a
        ld a,0x7D               ; from A to B, with address and length
        out (0x6B),a
        ld a,l
        out (0x6B),a
        ld a,h
        out (0x6B),a
        ld a,c
        out (0x6B),a
        ld a,b
        out (0x6B),a
        ld a,0x54               ; A: memory, counting up, 2 cycles
        out (0x6B),a
        ld a,2
        out (0x6B),a
        ld a,0x50               ; B: the same
        out (0x6B),a
        ld a,2
        out (0x6B),a
        ld a,0xAD               ; all at once
        out (0x6B),a
        ld a,e
        out (0x6B),a
        ld a,d
        out (0x6B),a
        ld a,0xCF
        out (0x6B),a
        ld a,0x87
        out (0x6B),a
        ret

; ---- the in-between pictures
; keep: the places of this pass, for the next one's in-betweens
keep:   PAGE 2,KEPT
        ld hl,BLOCK
        ld de,BLOCK - SLOT
        ld bc,0x0390
        call copy
        ld hl,LISTS
        ld de,LISTS - SLOT
        ld bc,26
        call copy
        ld hl,(COUNT)
        ld (kept_count),hl
        ld a,(PARTS)
        ld (kept_parts),a
        PAGE 2,10
        ret

; between: A = the stage, 2 or 3: picture 1 or 2 is made in its page, and ready says so. Then to the game for picture 1 (this is
; the end of s_turn), to s_show for picture 2. No picture if there is no pass before this one, if the worm has jumped, if it is
; over one edge of its square and not the other (the scenery of that square is in no list), or if there is no time
between:
        ld (stage),a
        call late
        jp nc,.none
        PAGE 2,KEPT
        ld hl,(COUNT)
        dec hl
        ld de,(kept_count)
        or a
        sbc hl,de
        jp nz,.none
        ld a,(PARTS)
        ld hl,kept_parts
        cp (hl)
        jp nz,.none
        ; the frame it is for: the first it can be ready for, by what the last one took; 2 or later, 4 or later after a picture 1
        ld hl,(el)
        ld (began),hl
        ld de,(took)
        add hl,de
        ld de,10 - WINDOW
        add hl,de
        ld de,NL
        ld c,0
        jr nc,.min
.f:     inc c
        or a
        sbc hl,de
        jr nc,.f
.min:   ld a,(stage)
        cp 3
        ld hl,first
        jr z,.two
        ld (hl),0
        ld b,2
        jr .at
.two:   ld b,3
        ld a,(hl)
        or a
        jr z,.at
        inc b
.at:    ld a,c
        cp b
        jr nc,.max
        ld c,b
.max:   ld a,(opt_fast)
        or a
        ld b,high ways - 4
        ld a,5
        jr nz,.six
        ld b,high ways5 - 4
        dec a
.six:   ld hl,stage             ; picture 2 up to the frame before the pass's own; picture 1 two frames less (late), or not at all: its
        bit 0,(hl)              ; time is better left to picture 2
        jr nz,.last
        sub 2
.last:  cp c
        jr nc,.go
        ld hl,(took)            ; next time it may take less: a sixteenth off
        ld d,h
        ld e,l
        ld b,4
.h:     srl d
        rr e
        djnz .h
        or a
        sbc hl,de
        ld (took),hl
        jp .none
.go:
        ld a,c                  ; and C = the page of the table for it
        push af
        add a,a
        add a,b
        ld c,a
        push bc
        ; the game's page at 0x6000: all of it for the first picture of a pass, then only what the first one changed
        ld hl,whole
        ld a,(COUNT)
        cp (hl)
        ld (hl),a
        push af
        PAGE 2,SHADOW6
        pop af
        ld hl,3*SLOT
        ld de,HW_SCREEN
        ld bc,0x2000
        jr nz,.c
        ld hl,LISTS
        ld de,LISTS - SLOT
        ld bc,26
.c:     call copy
        ld hl,(last)
        push hl
        ld hl,(el)
        push hl
        ld hl,(samp)
        push hl
        PAGE 2,KEPT
        PAGE 3,SHADOW6
        pop hl
        ld (samp),hl
        pop hl
        ld (el),hl
        pop hl
        ld (last),hl
        ld hl,kept_now
        ld de,BLOCK
        ld bc,0x0390
        call copy
        PAGE 4,SHADOW8
        PAGE 5,SHADOWA
        ld hl,kept8
        ld de,SITE_LOCAL_VARS_PAGE
        ld bc,0x0100
        call copy
        xor a
        ld (SOUND_B),a
        pop bc
        pop af
        ld (due),a
        ld a,64
        ld (short),a
        ; the worm
        ld hl,WORM
        ld ix,edge_x
        call edge
        jp nc,.not
        ld hl,WORM + 2
        ld ix,edge_y
        call edge
        jp nc,.not
        ld hl,WORM + 10
        call mix
        ; is the in-between still in the square before
        ld hl,(edge_x)          ; L: the edge, H: over it already
        ld de,(edge_y)
        ld a,l
        sub h
        ld b,a                  ; B, A: what is still to come
        ld a,e
        sub d
        or b
        jr z,.lists             ; nothing: this pass's square
        ld a,h
        or d
        jp nz,.not              ; over one edge, not the other
        push bc
        ld hl,LISTS - SLOT      ; not over any yet: the scenery of the square before
        ld de,LISTS
        ld bc,26
        ldir
        pop bc
.lists:
        ; its body, and the corners worked out from both passes' (the thinner part that runs down it moves on evenly too)
        ld a,(PARTS)
        ld b,a
        ld hl,BODY
        ld ix,corners
.b:     push bc
        call mix
        call mix
        call mix
        inc hl
        inc hl
        ld b,8
.d:     push hl
        ld e,(hl)
        res 5,h
        ld a,e
        sub (hl)
        ld d,c
        jr c,.dn
        ld e,a
        ld a,(de)
        add a,(hl)
        jr .ds
.dn:    neg
        ld e,a
        ld a,(de)
        neg
        add a,(hl)
.ds:    ld (ix),a
        inc ix
        pop hl
        inc hl
        djnz .d
        pop bc
        djnz .b
        ; the things on the board
        ld ix,THINGS
.t:     ld de,(THINGS_END)
        push ix
        pop hl
        or a
        sbc hl,de
        jr nc,.made
        ld a,(ix)
        cp 0xF0                 ; not drawn
        jr z,.next
        cp 0xE3
        jr z,.next
        add hl,de
        ld de,-SLOT
        add hl,de
        push hl
        pop iy
        ld de,(THINGS_END - SLOT)
        push de
        res 5,d
        or a
        sbc hl,de
        pop de
        jr nc,.new
        ld a,(ix)
        cp (iy)
        jr nz,.new
        MACRO AXIS square,place,moves
        ld l,(ix + place)
        ld h,(ix + place + 1)
        ld e,(iy + place)
        ld d,(iy + place + 1)
        or a
        sbc hl,de
        ld a,(ix + square)
        sbc a,(iy + square)
        ld e,a
        ld a,(moves)
        add a,e                 ; A HL: how far it has moved, 24 bits, seen from the square the worm was in
        jr z,.up
        inc a
        jr nz,.far
        sub l                   ; back: -HL
        ld l,a
        sbc a,a
        sub h
        ld h,a
        cp FAR
        jr nc,.far
        call scale
        ex de,hl
        ld l,(iy + place)
        ld h,(iy + place + 1)
        or a
        sbc hl,de
        ld a,(iy + square)
        sbc a,0
        jr .put
.up:    ld a,h
        cp FAR
        jr nc,.far
        call scale
        ld e,(iy + place)
        ld d,(iy + place + 1)
        add hl,de
        ld a,(iy + square)
        adc a,0
.put:   ld (ix + place),l
        ld (ix + place + 1),h
        jr .sq
.far:   ld a,(moves)             ; at its new place
        add a,(ix + square)
.sq:    ld hl,moves + 1          ; and seen from the square the in-between is in
        sub (hl)
        ld (ix + square),a
        ENDM
        call axis_x
        call axis_y
        push ix
        pop hl
        ld de,10
        add hl,de
        call mix
        call mix
        jr .next
.new:   ld hl,(edge_x)          ; new on the board: at its place
        ld a,(ix + 2)
        add a,l
        sub h
        ld (ix + 2),a
        ld hl,(edge_y)
        ld a,(ix + 3)
        add a,l
        sub h
        ld (ix + 3),a
.next:  ld de,30
        add ix,de
        jr .t
.not:   ld a,0xFF
        ld (short),a
        jp .out
.made:  PAGE 2,10
        ld a,(stage)
        add a,SHADOWE - 2
        ld e,a
        PAGE 7,e
        ld sp,STACK
        call tick
        call SITE_LOCAL_TURN_ENTRY    ; without its AF5F-AF65, which puts new things on the board
        ld a,(PARTS)
        ld de,BODY + 8
        ld hl,corners
.e:     ld bc,8
        ldir
        ex de,hl
        ld c,8
        add hl,bc
        ex de,hl
        dec a
        jr nz,.e
        call peek
        call SITE_LOCAL_CLEAR_ENTRY
        call peek
        call SITE_LOCAL_DRAW_ENTRY
        xor a
        ld (short),a
        ld a,(stage)
        cp 2
        ld a,(due)
        jr z,.r
        rlca
        rlca
        rlca
        rlca
.r:     ld hl,ready
        or (hl)
        ld (hl),a
; back to the game's own pages, wherever it was: the clock goes on in them
.out:   ld hl,(last)
        ld de,(el)
        ld ix,(samp)
        ld a,(short)
        ld iyl,a
        PAGE 7,1
        PAGE 3,11
        PAGE 4,4
        PAGE 5,5
        PAGE 2,KEPT
        ld (last),hl
        ld (el),de
        ld (samp),ix
        ld sp,STACK - 2         ; as every hook has it
        ld a,iyl
        inc a
        jr z,.none
        ex de,hl
        ld de,(began)
        or a
        sbc hl,de
        ld d,0
        ld e,iyl
        add hl,de
        ld (took),hl
        ld a,e
        or a
        jr nz,.none
        ld a,1                  ; for picture 2 it says nothing
        ld (first),a
.none:  PAGE 2,10
        call tick
        ld hl,stage
        ld a,(hl)
        ld (hl),1
        cp 3
        jp z,s_show.w
        ret

axis_x: AXIS 2,4,edge_x
        ret
axis_y: AXIS 3,6,edge_y
        ret

; edge: HL -> the worm's x or y, a word that wraps at the edge of its square; IX -> edge_x or edge_y. The word becomes the
; in-between's, and IX: how far the square moves, and how far it has by then. No carry: it has jumped. C kept
edge:   ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        push hl
        push de
        res 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        push de
        call wraps
        ld (ix),a
        ld a,h
        add a,8                 ; under 8 units either way
        cp 16
        pop de
        pop hl
        ret nc
        push de
        push hl
        call mix
        pop hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop de
        call wraps
        ld (ix + 1),a
        scf
        ret

wraps:  or a                    ; from DE to HL, by the shorter way: A = 1 over the upper edge, -1 the lower, 0 neither; HL = HL - DE. B lost
        sbc hl,de
        sbc a,a
        ld b,a
        xor h
        rla
        ld a,0
        ret nc
        inc b
        ld a,1
        ret z
        ld a,0xFF
        ret

; mix: HL -> a word of this pass, the one of the pass before 0x2000 lower: it becomes the in-between's. HL + 2. AF, DE lost
mix:    res 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        set 5,h
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        or a
        sbc hl,de
        jr z,.e
        push de
        bit 7,h
        jr nz,.neg
        ld a,h
        cp FAR
        jr nc,.f
        call scale
        pop de
        add hl,de
.s:     ex de,hl
        pop hl
        ld (hl),d
        dec hl
        ld (hl),e
        inc hl
        inc hl
        ret
.neg:   xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        cp FAR
        jr nc,.f
        call scale
        pop de
        ex de,hl
        or a
        sbc hl,de
        jr .s
.f:     pop de
.e:     pop hl
        inc hl
        ret

scale:  ld d,c                  ; HL = HL * the part of the way, by the tables at C * 256. AF, AF', DE lost
        ld e,l
        ld a,(de)
        ex af,af'
        ld e,h
        ld a,(de)
        ld h,a
        inc d
        ld a,(de)
        ld l,a
        ex af,af'
        add a,l
        ld l,a
        ret nc
        inc h
        ret

; once, from `start`: the shadows of the pages whose code never changes in play
shadows: call fast
        PAGE 2,SHADOW8
        ld hl,4*SLOT
        call .c
        PAGE 2,SHADOWA
        ld h,0xA0
        call .c
        ld hl,SITE_LOCAL_TURN_NEW - 3*SLOT ; AAF3 without putting new things on the board: LD (AF64),DE and CALL
        ld b,7
.z:     ld (hl),0
        inc hl
        djnz .z
        PAGE 2,SHADOWE
        ld hl,7*SLOT
        call .c
        PAGE 2,SHADOWE + 1
        ld h,0xE0
        call .c
        PAGE 2,KEPT
        xor a
        ld (kept_parts),a
        ld hl,300
        ld (took),hl
        PAGE 2,10
        jp slow
.c:     ld l,0
        ld de,HW_SCREEN
        ld bc,0x2000
        jp copy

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
        jp z,SITE_LOCAL_BUGS_DEAD
        inc a
.four:  or a
        jp z,SITE_LOCAL_BUGS_DEAD
.on:    jp SITE_LOCAL_BUGS_ALIVE

; ---- the controls
; look: a look at the controls every SAMPLE lines, while waiting and between the parts of the work, so that a short tap between two
; passes counts. peek: the clock, the in-between picture that is due, and a look. AF, BC, DE, HL, IX lost
peek:   call tick
        call serve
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
        ld hl,SITE_LOCAL_KEYS_TABLE ; the game's key table, as the player set it
        ld e,1
.k:     ld a,(hl)
        inc hl
        call SITE_LOCAL_KEYS_HELD ; carry clear: held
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
        set 7,c                 ; a press of its own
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
        pop bc
        ld hl,latch
        ld a,(hl)
        ld (hl),0
        rlca
        jr nc,.f
        ld hl,FIREHELD          ; to the game neither fire key was held
        ld (hl),0
.f:     srl a                   ; without bit 7
        or b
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
        jp SITE_LOCAL_CONTROLS_END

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
        ld hl,SITE_LOCAL_KEYS_PLAY ; the game's own table: right, left, slower, faster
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
        jp z,SITE_LOCAL_TITLE_START
.k:     ld a,0x23               ; the game's: key 0
        call SITE_LOCAL_KEYS_HELD
        jp SITE_LOCAL_TITLE_ON

n_key:  call buttons            ; 7CA8, at the opening notice: any key or button goes on
        jr z,.k
        ld a,1
        jp SITE_LOCAL_NOTICE_ON
.k:     xor a
        in a,(0xFE)
        cpl
        jp SITE_LOCAL_NOTICE_ON

h_key:  call buttons            ; D33D, halted: any key or button goes on
        ld c,a
        xor a
        in a,(0xFE)
        cpl
        and 31
        or c
        jp z,SITE_LOCAL_HALTED_WAIT
.r:     call SITE_LOCAL_KEYS_READ ; the key that halts the game also ends it: not again until it is let go
        ld a,(CONTROL)
        bit 4,a
        jr nz,.r
        ld a,0xFF               ; and a fire button that ends it is no shot
        ld (FIREHELD),a
        inc a
        ld (FIRED),a
        jp SITE_LOCAL_HALTED_ON

hooks_code_end:
        ASSERT $ <= 0x2E00
        ORG 0x2E00              ; a part of the way in 256ths times 0 to 255, the high bytes, then the low ones: for frames 2 to 5 of 6, and
ways:   TIMES 85
        TIMES 128
        TIMES 171
        TIMES 213
ways5:  TIMES 102               ; 2 to 4 of 5
        TIMES 154
        TIMES 205
hooks_end:
        ASSERT $ == 0x3C00
        SAVEBIN "fat_worm_hooks.bin",hooks_org,hooks_end-hooks_org

; ---- once, before the game: over the tape's own loader, which has done its work; the game's drawing buffer then takes the place
        ORG SITE_LOCAL_LOADER_START
start:  nextreg 0x52,HOOK_PAGE  ; the ROM's letters into the hooks' page, seen at 0x4000 for this
        ld hl,0x3C00
        ld de,HW_SCREEN + 0x1C00
        ld bc,0x0400
        ldir
        nextreg 0x52,10         ; the screen's page again
        nextreg 0x51,HOOK_PAGE  ; and from here on the hooks' page in the place of the ROM's upper half
        call shadows
        ld hl,HW_SCREEN         ; 7C92: where the opening notice is printed, which a snapshot of it has moved on
        ld (SITE_LOCAL_PRINT_PLACE),hl
        ld hl,VARS              ; and the game's variables, where the start-up code was, to the zeros they are
        ld de,VARS + 1
        ld bc,VARS_LEN - 1
        ld (hl),0
        ldir
        ld hl,HW_SCREEN         ; the screen as the tape's loader leaves it: clear, yellow on blue
        ld de,HW_SCREEN + 1
        ld bc,HW_SCREEN_SIZE
        ld (hl),l
        ldir
        ld bc,0x02FF
        ld (hl),0x0E
        ldir
        ld a,(SITE_LOCAL_START_FLAG)
        and a
        jp SITE_LOCAL_START_ON
start_end:
        ASSERT $ <= SITE_LOCAL_LOADER_START + 0xAA
        SAVEBIN "fat_worm_start.bin",start,start_end-start

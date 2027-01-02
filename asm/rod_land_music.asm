; Rod-Land, "Atari ST music": the ST version's tunes on the Next's second AY (nexclash/rod_land_music.py, games/rod_land.md). Where the 128K game has
; a tune, on its pages, the ST's takes its place; in play, where the game has effects alone, tunes are added. The effects stay on the first AY, two steps softer.
; A line of its own: it changes places of its own only, so it goes with every other line, and with the line off nothing of this is in the build.
;
; The game's player goes on as ever: its memory and its time are the original's, only the volumes of its tune are not sent (mu_send).
; On the pages with music the game's interrupt calls that player once a frame: a tune's frame each time.
; In play interrupts are off but for one HALT a pass, and a pass takes two frames or three. So there the beam counts: the pass, the loading, the
; dissolve and every look a hook takes at the video line (hlib_line) come here, and once the beam has passed the interrupt's line a frame is played.
; Interrupts are never switched on. The line tells one frame,
; not two: where a long job has no call, a note is held. nexclash/rod_land_music_check.py counts that.
        DEVICE ZXSPECTRUMNEXT
PG_MUS  EQU 90                                  ; not-address: the player, its tables, the first tunes: at slot 0 while it runs. 91: tunes
YP_RINGA EQU 20                                 ; not-address: four rings, in the start-up's bank, which nothing needs once the game runs
YP_RINGB EQU 21                                 ; not-address: three
MU_ROM  EQU 0x3740                              ; not-address: in the ROM copy, behind the hooks and what the start writes there: the ROM's calculator
MU_LAST EQU 0x3A00                              ; not-address: the end of its room
MSTACK  EQU 0x00E0                              ; not-address: the player's stack
HLIB_LINE EQU 0x281A                            ; not-address: hlib_line in both sets of hooks (rod_land_music.py asserts it)
PAGE_ISR EQU 0x8CC2                             ; not-address: the game's interrupt on pages with music
INT_LINE EQU 248                                ; not-address: the line of the interrupt, 128K; the first interrupt puts down the one it finds
H_ROW   EQU 0xBFFE                              ; not-address: the half-row H to ENTER
G_ROW   EQU 0xFDFE                              ; not-address: the keys A to G
GH_BIT  EQU 16                                  ; both keys' in their rows
FX_BACK EQU 2                                   ; an effect is so many steps softer than in the game alone: the tune leads
IDLE    EQU 0x80                                ; nothing to do on a page with music
; ---- the tunes, by the ST's numbers ----
T_TITLE EQU 4
T_STORY EQU 6
T_FIRST EQU 7                                   ; the story after scene 10
T_END   EQU 5
T_CLEAR EQU 3
T_EXTRA EQU 9
SCENES  EQU 35
ROW_USUAL EQU 0x20                              ; not-address: the dissolve's row after the quick one
; ---- where the game is: mu_place ----
AT_PLAY EQU 0                                   ; the scene's tune
AT_KEEP EQU 1                                   ; between two scenes: what plays goes on
AT_CLEAR EQU 2
AT_EXTRA EQU 3

        MMU 0,PG_MUS
        ORG MU_ROM
; ---- the ways in ----
        MACRO WAY what
        push af
        ld a,what
        jp mu_go
        ENDM
x_tick: WAY 0 + IDLE
x_write: WAY 1
x_start: WAY 2
x_unpack: WAY 3 + IDLE
x_head: WAY 4
x_scene: WAY 5
x_pause: WAY 6
x_extra: WAY 7
x_xend: WAY 8
x_clear: WAY 9
x_story: WAY 10
x_end:  WAY 11
x_beat: WAY 12
x_quick: WAY 13 + IDLE
x_usual: WAY 14 + IDLE
R_JP    EQU 0x7F & -21                          ; not-address: R corrections: CALL a way, JP the original's place
R_WRITE EQU 0x7F & (233 - 31)                   ; not-address: ... the writer's own 11 registers
R_DRIVE EQU 0x7F & -29                          ; not-address: ... mu_drive's own
R_START EQU R_JP - 2                            ; three ways that do the game's own instructions in place of a jump
R_TEXT  EQU R_JP - 1
R_HEAD  EQU R_JP - 7                            ; the look for G and H in place of a jump
mu_rs:  DB R_JP, R_WRITE, R_START, R_JP, R_HEAD, R_JP, R_JP, R_TEXT, R_JP, R_TEXT, R_JP, R_JP, R_JP, R_JP, R_JP
        ASSERT low mu_rs <= 0xF1
; the interrupt in play: at its HALTs
mu_isr: call x_beat
        jp SITE_LOCAL_MUSIC_TO_ISR
; every look a hook takes at the video line
mu_look: call x_tick
        ld bc,HW_PORT_NEXT_REG_SELECT
        jp HLIB_LINE + 3
; the menu in play looks for G and H in the very next instruction, and it knows the first AY only: a tune's note would hang while it is open. So the look here
; is the last thing done: what is pressed between the two is missed, and that is as short as it can be (the check measures it)
mu_head: call x_head
        push af
        ld a,high (G_ROW & H_ROW)
        in a,(low G_ROW)
        and GH_BIT
        jr z,.key
.on:    pop af
        ld a,(SITE_LOCAL_DATA_PLAYER1_ON)
        ret
.key:   ld a,high G_ROW                         ; one of them is down, or both
        in a,(low G_ROW)
        and GH_BIT
        jr nz,.on
        ld a,high H_ROW
        in a,(low H_ROW)
        and GH_BIT
        call z,x_pause
        jr .on
mu_moved: call x_tick
        jp SITE_LOCAL_MUSIC_TO_MOVED
mu_show: call x_tick
        jp SITE_LOCAL_PASS_ENTRY
mu_cells: call SITE_LOCAL_MUSIC_TO_CELLS
        jp x_tick
mu_draw: call x_tick
        jr mu_cells
mu_panel: call x_tick
        jp SITE_LOCAL_PAGE_PANEL_PRINT
mu_rows1: call x_tick
        ld hl,1
        ret
mu_rows2: call x_tick
        ld hl,-1
        ret
mu_rows3: push af
        ld a,e                                  ; one row in 16
        and 15
        call z,x_tick
        pop af
        ld bc,13
        ret
mu_rows4: call x_tick
        ld a,d
        sub 8
        ret
mu_scene: call x_scene
        jp SITE_LOCAL_MUSIC_TO_SCENE
mu_pause: call x_pause
        jp SITE_LOCAL_MUSIC_TO_QUIET
mu_xend: call x_xend
        jp SITE_LOCAL_MUSIC_TO_QUIET
mu_story: call x_story
        jp SITE_LOCAL_MUSIC_TO_STORY
mu_ending: call x_end
        jp SITE_LOCAL_MUSIC_TO_STORY
mu_key: call x_tick
        xor a
        in a,(0xFE)
        ret
mu_extra: call x_extra
        ld (SITE_LOCAL_MUSIC_EXTRA_WHO),a
        ret
mu_clear: call x_clear
        ld hl,SITE_LOCAL_MUSIC_CLEAR_TEXT
        ret
mu_start: call x_start
        xor a
        ld (SITE_LOCAL_MUSIC_DRIVER_FIRST),a
        ret
mu_write: jp x_write
; HL = what is left to unpack: about one piece in eight
mu_unpack: push af
        ld a,l
        and 0x1C
        call z,x_unpack
        pop af
        jp SITE_LOCAL_MUSIC_TO_UNPACK
; a row of the dissolve is done. E = its place, 0x00 to 0xE0, and on for all that: every other row, and row 0x20 at twice the speed: that
; makes good what the calls take, for a step has a hundredth of a second to spare before it lasts a frame longer
mu_row: ld a,e
        or a
        jr z,.q
        cp ROW_USUAL
        jr z,.u
        bit 5,e
        call nz,x_tick
.r:     add a,0x20                              ; not-address: the next row
        ret
.q:     call x_quick
        jr .r
.u:     call x_usual
        jr .r
; the game's player in play, twice a pass: at 28 MHz. That makes good what the calls in the pass take
mu_drive: push af
        push bc
        push de
        ld bc,HW_PORT_NEXT_REG_SELECT
        in e,(c)
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld d,a
        nextreg 0x07,3
        dec b
        out (c),e
        ld a,r
        ld b,a
        add a,R_DRIVE
        xor b
        and 0x7F
        xor b
        ld r,a
        call SITE_LOCAL_MUSIC_DRIVER_FRAME
        ld a,d
        nextreg 0x07,a
        pop de
        pop bc
        pop af
        ret

; A = what, AF is on the stack. Keeps every register, the speed, the NextReg chosen and slots 0 to 3; R as the original has it
mu_go:  push bc
        push hl
        push de
        ld l,a
        ld a,r
        ld h,a
        ld a,(SITE_LOCAL_DATA_PAGE_ISR)
        cp low PAGE_ISR
        jr nz,.on
        bit 7,l
        jr nz,.no
.on:    ld bc,HW_PORT_NEXT_REG_SELECT
        in e,(c)
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld d,a
        nextreg 0x07,3
        dec b
        ld a,0x50                               ; not-address: NextReg number
        out (c),a
        inc b
        in a,(c)
        nextreg 0x50,PG_MUS
        ld (mu_slot),a
        ld (mu_spd),de
        ld (mu_sp),sp
        ld sp,MSTACK
        jp mu_do
mu_done: ld sp,(mu_sp)
        ld de,(mu_spd)
        ld a,(mu_slot)
        nextreg 0x50,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),e
        call mu_r
        ld a,d
        nextreg 0x07,a
        jr mu_go.out
mu_go.no: call mu_r
        DUP 4                                   ; as many instruction fetches as the other way takes
        nop
        EDUP
mu_go.out: pop de
        pop hl
        pop bc
        pop af
        ret
; R as the original has it: H = R at the way in, L = the way
mu_r:   ld a,l
        and 15
        ld bc,mu_rs
        add a,c
        ld c,a
        ld a,(bc)
        add a,h
        xor h
        and 0x7F
        xor h
        ld r,a
        ret
mu_rom_end:
        ASSERT mu_rom_end <= MU_LAST && low mu_isr != low PAGE_ISR

        ORG 0x0000                              ; not-address: PG_MUS at slot 0
mu_sp:  DW 0
mu_spd: DW 0                                    ; the NextReg chosen, the speed
mu_slot: DB 0
mu_rw:  DW 0                                    ; what, R
mu_on:  DB 0                                    ; 1: the second AY is there
mu_cur: DB 0                                    ; the tune begun last, 0 none
mu_story_next: DB 0                             ; the next story's tune, 0 the usual one
mu_place: DB AT_KEEP
mu_quick: DB 0                                  ; 1: a row of the dissolve is running at twice the speed
mu_hold: DB 1                                   ; 1: the beam's place is not known, the next call plays
mu_last: DW 0                                   ; its place at the last call, from the interrupt's line on
mu_int: DW INT_LINE                             ; that line
mu_fixed: DB 0, 255, T_CLEAR, T_EXTRA           ; the tune of a mu_place: 0 the scene's, 255 what plays
mu_scenes: DS SCENES + 1                        ; the scenes' tunes: the build writes them (rod_land_music.py)
        DS MSTACK - $
; the player's stack is below here
mu_do:  ld (mu_rw),hl
        push ix
        ld a,(mu_on)
        or a
        call z,mu_init
        ld a,(mu_rw)
        and 15
        add a,a
        ld hl,mu_jump
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,.back
        push de
        jp (hl)
.back:  pop ix
        ld hl,(mu_rw)
        jp mu_done
mu_jump: DW mu_tick, mu_send, mu_begin, mu_piece, mu_pass, mu_between, mu_hush, mu_at_extra, mu_extra_over, mu_at_clear, mu_at_story, mu_at_end, mu_beat, mu_faster, mu_slower

; three AYs, the second silent
mu_init: inc a
        ld (mu_on),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and 0x7F                                ; bit 7 would open port 0x7FFD
        or 2
        nextreg 0x08,a
        jp yp_silent

; what the game's player has for the chip: as it is, but for its tune's volumes, which are 0, and an effect's. Then the tune's frame
mu_send: ld a,(SITE_LOCAL_MUSIC_DRIVER_ON)
        or a
        ld a,11
        jr nz,.m
        ld a,(SITE_LOCAL_MUSIC_DRIVER_EFFECT)
        or a
        ld a,9                                  ; an effect lies over channel A
        jr nz,.m
        dec a
.m:     ld ixh,a
        ld hl,SITE_LOCAL_MUSIC_DRIVER_REGS
        ld d,0
.r:     ld bc,HW_PORT_AY_REG
        out (c),d
        ld e,(hl)
        inc hl
        ld a,d
        cp ixh
        jr c,.o
        ld e,0
.o:     ld a,d
        cp 8                                    ; not-address: the register of channel A's volume: the effect's
        jr nz,.w
        ld a,e
        or a
        jr z,.w
        sub FX_BACK
        jr c,.l
        jr nz,.k
.l:     ld a,1
.k:     ld e,a
.w:     ld b,0xBF
        out (c),e
        inc d
        ld a,d
        cp 11
        jr nz,.r
        ld a,(SITE_LOCAL_DATA_PAGE_ISR)
        cp low PAGE_ISR
        jp nz,mu_tick
        ld (mu_hold),a                          ; not 0
        ld a,(SITE_LOCAL_MUSIC_DRIVER_ON)
        or a
        jr nz,mu_off
        ld a,(mu_cur)
        or a
        jp nz,mu_play
        ld a,T_TITLE                            ; the game file is taken at the title: its tune has begun before
        call mu_begin.go
        ld a,T_TITLE
        jp mu_play
mu_off: xor a
        ld (mu_cur),a
        call yp_stop
        jp yp_silent

; a tune of the game's own begins: HL at the way in
mu_begin: ld hl,(mu_sp)
        inc hl
        inc hl
        ld a,(hl)
        cp low SITE_LOCAL_MUSIC_TUNE_TITLE
        ld a,T_TITLE
        jr z,.go
        ld hl,mu_story_next
        ld a,(hl)
        ld (hl),0
        or a
        jr nz,.go
        ld a,T_STORY
.go:    ld (mu_cur),a
        ld hl,mu_place                          ; behind a page nothing of the play before it goes on
        ld (hl),AT_KEEP
        jp yp_start

mu_piece: xor a
        ld (mu_place),a
        jp mu_tick
; the dissolve's row 0x20 (twice in a step) at 7 MHz, if the game's own speed is set
mu_faster: ld hl,mu_spd + 1
        ld a,(hl)
        or a
        jp nz,mu_tick
        inc (hl)
        ld a,1
        ld (mu_quick),a
        jp mu_tick
mu_slower: ld hl,mu_quick
        ld a,(hl)
        or a
        jp z,mu_tick
        xor a
        ld (hl),a
        ld (mu_spd + 1),a
        jp mu_tick
; the interrupt in play: always a frame's begin. Two calls at the same line are else no time at all
mu_beat: call mu_line
        ld (mu_int),hl
        ld hl,0
        ld (mu_last),hl
        jr mu_frame
; -> HL = the video line, BC = the NextReg port
mu_line: ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E                               ; not-address: NextReg number
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F                               ; not-address: NextReg number
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E                               ; not-address: NextReg number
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
; the beam: has a frame begun since the last call?
mu_tick: call mu_line
        ld de,(mu_int)
        or a
        sbc hl,de
        ld a,h
        and 1                                   ; the lines before the interrupt's come after all behind it
        ld h,a
        ld de,(mu_last)
        ld (mu_last),hl
        ld a,(mu_hold)
        or a
        jr nz,mu_frame
        sbc hl,de
        ret nc
mu_frame: xor a
        ld (mu_hold),a
        ld a,(mu_place)
        ld hl,mu_fixed
        add hl,a
        ld a,(hl)
        ld hl,mu_cur
        inc a
        jr z,.k
        dec a
        jr nz,.t
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        cp SCENES
        jr c,.s
        ld a,SCENES
.s:     ld de,mu_scenes
        add de,a
        ld a,(de)
.t:     cp (hl)
        jr z,mu_play
        ld (hl),a
        push af
        call yp_start
        pop af
        jr mu_play
.k:     ld a,(hl)
; A = the tune begun last: its next frame, none for 0
mu_play: or a
        ret z
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x52                               ; not-address: NextReg number
        out (c),a
        inc b
        in d,(c)
        dec b
        inc a
        out (c),a
        inc b
        in e,(c)
        push de
        nextreg 0x52,YP_RINGA
        nextreg 0x53,YP_RINGB
        call yp_frame
        pop de
        ld a,d
        nextreg 0x52,a
        ld a,e
        nextreg 0x53,a
        nextreg 0x51,0xFF
        jp yp_write

; a pass is under way
mu_pass: xor a
        ld (mu_place),a
        jp mu_tick
; silence, until the next frame is due. The line of the last call is long past: behind a pause it must not pass for a new frame
mu_hush: ld hl,0
        ld (mu_last),hl
        jp yp_silent
mu_at_clear: ld a,AT_CLEAR
        jr mu_at
mu_at_extra: ld a,AT_EXTRA
        jr mu_at
mu_extra_over: call mu_off
mu_between: ld a,AT_KEEP
mu_at:  ld (mu_place),a
        ret
mu_at_story: ld a,T_FIRST
        jr mu_next
mu_at_end: ld a,T_END
mu_next: ld (mu_story_next),a
        ret
        INCLUDE "lib/ymplay.asm"
        ALIGN 2
YP_TUNES:                                       ; the build writes them: 9 places of records, the records, then tunes
mu_end:
        SAVEBIN "rod_land_mus_rom.bin",MU_ROM,mu_rom_end - MU_ROM
        SAVEBIN "rod_land_mus.bin",0x0000,mu_end

; Ghouls'n'Ghosts (1989, 128K): every figure as hardware sprites over the game's own scenery.
; Engine nexclash/ghouls_n_ghosts.py, facts games/ghouls_n_ghosts.md, places docs/sites/ghouls_n_ghosts.json (SITE_* names).
;
; A pass of the game runs whole inside its interrupt routine: the scenery strips go to the screen (they take the last figures off), then
; a list of figures is blitted over them. The hooks stand at the two blitters: a figure becomes an entry of a sprite list, its picture
; (mask and ink, made by the game itself for each level) is turned into 4-bit patterns once and found again by its own bytes ever after.
; Platforms stay with the game's blitter, and cut what they cover out of the sprites that were in the list before them. Where the list
; ends all sprites change at once, before the beam starts on the picture that shows the new scenery; then the time the blitter would
; have taken is waited out. Letters written over the picture later in the pass cut the sprites under them, too.
;
; Entries and the wait: in the 128K ROM 1's keypad code (alt ROM image), which the game never runs. The rest: a page at slot 0 with its
; own stack. R: interrupts off: for a hook's length (a pass has them off anyway); a frame interrupt that came meanwhile is taken at the exit
; (hlib_late). R is the original's behind every hook.
        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_IFF_FIXED_R
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_TAB  EQU 27                                  ; not-address: the lists, at slot 1
PG_PRIV EQU 28                                  ; not-address: patterns of one pass, cut, at slot 5
PG_STORE EQU 32                                 ; not-address: pictures made so far, at slot 4: from this page
PG_LAST EQU 88                                  ; not-address: behind the last of them
PG_FULL EQU PG_LAST - 3                         ; not-address: from here on the store starts afresh at the next pass
ROM_ORG EQU 0x3900                              ; not-address: in the keypad code of the 128K's ROM 1
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
ST      EQU 0x8000                              ; not-address: memory slot four
PRIV    EQU 0xA000                              ; not-address: memory slot five
GAME_P4 EQU 4                                   ; not-address: the game's own page there
GAME_P5 EQU 5                                   ; not-address: and there
; the lists' page
HPG     EQU 0x2000                              ; not-address: 256 heads of chains: page (0 = none), address low, high
HLO     EQU 0x2100                              ; not-address
HHI     EQU 0x2200                              ; not-address
ATT     EQU 0x2300                              ; not-address: 128 sprites of 5 bytes
SPG     EQU 0x2600                              ; not-address: where a sprite's pattern lies: page, address
SLO     EQU 0x2680                              ; not-address
SHI     EQU 0x2700                              ; not-address
FREEL   EQU 0x2780                              ; not-address: free places of the pattern memory
RES     EQU 0x2800                              ; not-address: 48 pictures in the pattern memory, 32 bytes each
PLANE   EQU 640                                 ; not-address: 64 lines of 10 bytes
BM      EQU 0x3010                              ; not-address: three planes, a line of margin before the first
BO      EQU BM + 0x300                          ; not-address: byte4 counts on the distance
BK      EQU BO + 0x300                          ; not-address: size of a plane
NRES    EQU 48
MOSTSPR EQU 128
MOSTPRIV EQU 64
MOSTRUN EQU 7
; RES: +0 pass it was used in, +1 places (0 = free), +2 its entry's page (0 = none), +3 address, +8 the places
; an entry of the store: +0 the next one of the chain (page, address), +3 the picture's address, +5 bytes wide, +6 lines, +7 outline
; mask, +8 its RES or 255, +9 columns and +10 rows of patterns; +16 the picture's bytes, then the patterns
E_RES   EQU 8
E_KIND  EQU 11                                  ; whose picture it was first
E_SRC   EQU 16
PRINCESS EQU 14                                 ; her sixteen colours (the engine's kinds)
LEVTYPES EQU 8                                  ; so many types of a level's row
HITTYPE EQU 14                                  ; the game's type of a figure that goes up in smoke
LINET   EQU 57                                  ; a video line in units of 4 T
LINES   EQU 311                                 ; video lines a frame
; the hooks' own time beyond what they measure, in units of 4 T
OWNFIG  EQU 122                                 ; a figure's hook
OWNPASS EQU 480                                 ; the list's: both hooks and the wait's ends
OWNLOG  EQU 350                                 ; the logic's end, and what a line's size may hide
OWES    EQU 50                                  ; so little is not worth the fast logic
OWNCHAR EQU 1                                   ; a letter's: nothing, it pays for itself (0 letters = nothing cut ahead)
; what the original's R gets from a site to where the game goes on, less the hook's own fetches (the verify measures it)
D_BEGIN EQU -29                                   ; not-address: R
D_FIG   EQU -30                                   ; not-address: R
D_WIDE  EQU -28                                   ; not-address: R
D_NARR  EQU -30                                   ; not-address: R
D_END   EQU -33                                   ; not-address: R
D_HIDE  EQU -27                                   ; not-address: R
D_CARD  EQU -28                                 ; not-address: R
D_LOG   EQU -34                                 ; not-address: R: the logic's end
D_CHAR  EQU -29                                   ; not-address: R
D_LATE  EQU -13                                 ; not-address: R: hlib_late_take's fetches, less the interrupt's own

        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        MACRO HOOK n                            ; every register and flag kept
        push af
        ld a,n
        call enter
        pop af
        ENDM
; the pass draws its figures: JP back, so that the stack stands as in the original
t_list: HOOK 0
        inc sp
        inc sp
        call SITE_LOCAL_FIGURE_LIST
t_back: push hl                                 ; its place: where to go on
        push hl                                 ; its place: the rounds to wait
        HOOK 1
t_go:   ex (sp),hl
        push af
t_wait: dec hl                                  ; 32 T a round, 6 fetches
        ld a,h
        or l
        nop
        nop
        jp nz,t_wait
        pop af
        pop hl
        ret                                     ; to the game, or
t_fast: call SITE_LOCAL_LOGIC                   ; the game's next routine at 28 MHz: it gives back the time the hooks owe
t_logic:
        push hl
        push hl
        HOOK 7
        jr t_go
t_wide: HOOK 2
        rr c                                    ; the site's own
        rla
        ret
t_narr: HOOK 3
        inc sp
        inc sp
        ld (SITE_LOCAL_BLIT_SP),sp              ; the site's own
        jp SITE_LOCAL_BLIT_NARROW + 4
fig_out: pop af                                 ; the blit is left out: back to the list
        inc sp
        inc sp
        ret
t_hide: HOOK 4
        jp SITE_LOCAL_SCREEN_CLEAR
t_card: HOOK 5
        ld hl,SITE_LOCAL_PRINT                  ; the site's own
        ret
; a letter of a line of text comes at DE. A and flags are loaded afresh there, B and C behind that (0xB59B or 0xB5B6)
t_char: ld a,r
        ld c,a
        ld a,d                                  ; rows 0 to 19 are the picture
        cp 0x50                                 ; not-address: the screen's last third
        jr c,.in
        bit 7,e
        jr nz,.r                                ; the panel
.in:    ld a,(SITE_LOCAL_SHOWN)                 ; no figure on show: nothing to cut
        or a
        jr z,.r
        HLIB_IFF_DI
        jp pe,.on
        nextreg 0x07,3               ; in a pass: it is only noted. The game's letter at 28 MHz pays for that:
        nextreg 0x50,PG_HOOK                    ; the line of text must stand before the beam comes, as in the original
        call note
        nextreg 0x50,0xFF
        ld a,c                                  ; R as if this way had not been
        sub 13                                  ; not-address: fetches

        xor c
        and 0x7F
        xor c
        ld r,a
        call SITE_LOCAL_LETTER
        push af
        nextreg 0x50,PG_HOOK
        ld a,(v_speed)                          ; the list's hook of this pass has read it
        nextreg 0x07,a
        nextreg 0x50,0xFF
        pop af
        ret
.r:     ld a,c                                  ; R as if this way had not been
        sub 3
        xor c
        and 0x7F
        xor c
        ld r,a
        jp SITE_LOCAL_LETTER
.on:    ei
        ld a,c                                  ; outside of one: cut at once
        ld r,a
        HOOK 6
        jp SITE_LOCAL_LETTER

enter:  push af                                 ; the hook's number
        HLIB_IFF_DI
        nextreg 0x50,PG_HOOK
        jp slow
x_on:   nextreg 0x50,0xFF
        ei
        ret
x_off:  nextreg 0x50,0xFF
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
        ld a,(v_fast)                           ; the game's logic ran fast: that speed is the hooks' own
        or a
        jr z,.own
.p_own: ld a,(v_true)
        ld (v_speed),a
.own:   call hlib_late_mark                     ; what comes from here on is taken at the exit
        ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        push ix
        push iy
        nextreg 0x51,PG_TAB
        call getline
        ld (v_line),hl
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
        jp (hl)
jumps:  dw h_begin,h_end,h_wide,h_narr,h_hide,h_card,h_char,h_logic

; A = R's delta
exit:   call hlib_r_set
        nextreg 0x51,0xFF                       ; hlib_late lies there
        call hlib_late_due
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

; v_bal += DE, held at the lower end: a few big pictures made in one pass take more than a frame. All others kept
pay:    push hl
        ld hl,(v_bal)
        or a
        adc hl,de
        jp po,.ok
        ld hl,0x8000                            ; not-address: the least
.ok:    ld (v_bal),hl
        pop hl
        ret
; HL = the time since the hook's begin, units of 4 T (up to a frame)
took:   call getline
        ld de,(v_line)
        or a
        sbc hl,de
        jr nc,.l
        ld de,LINES
        add hl,de
.l:     ld d,LINET
        ld e,l
        ld a,h
        mul d,e
        or a
        jr z,.k
        ld a,d                                  ; 256 lines and more
        add a,LINET
        ld d,a
.k:     ex de,hl
        ret

; ---------------------------------------------------------------- the pass's list
h_begin:
        call relevel
        xor a                                   ; the logic of the last pass may have left another way
        ld (v_fast),a
        ld hl,v_pass
        inc (hl)
        xor a
.p_begin:
        ld (v_n),a
        ld (v_priv),a
        ld hl,0
        ld (v_bal),hl
        ld hl,RUNS                              ; the letters of the last pass, and room for this one's
        ld de,OLDRUNS
        ld bc,4 * MOSTRUN + 4
        ldir
        ld a,(v_run)
        sub low RUNS
        ld (v_old),a                            ; 4 bytes a run
        ld hl,RUNS
        ld (v_run),hl
        inc hl
        ld (hl),0                               ; no letter goes on from here
        ld a,(v_spage)
        cp PG_FULL
        call nc,flush
.p_r:   ld a,D_BEGIN & 127
        jp exit

; the game uses a type's number again in each level for another creature: the level's row of colours goes into the types' table
relevel:
        ld a,(SITE_LOCAL_LEVEL)                 ; the game's own level number
        and 7
        swapnib                                 ; 16 bytes a level
        ld hl,levels
        add hl,a
        ld d,high kinds
        ld b,LEVTYPES
.p_level:
.l:     ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        djnz .l
        ret

; the store is full: every picture is made anew. The patterns that are on show stay
flush:  ld hl,HPG
        ld de,HPG + 1
        ld bc,255                               ; not-address: 256 heads
        ld (hl),0
        ldir
        ld hl,RES + 2
        ld b,NRES
        ld de,32
.r:     ld (hl),0
        add hl,de
        djnz .r
        ld a,PG_STORE
        ld (v_spage),a
        ld hl,ST
        ld (v_sptr),hl
        ret

; a letter in a pass, at DE: the run it goes on with, or a new one. A run: where its next letter would come, letters, tall. C, DE, HL kept
note:   push hl
        ld hl,(v_run)
        ld a,(hl)
        cp e
        jr nz,.new
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr nz,.new
        inc (hl)
        inc hl
        inc hl
        inc (hl)
        pop hl
        ret
.new:   ld a,l
        cp low (RUNS + 4 * MOSTRUN)             ; no more room: this letter stays under the figures
        jr nc,.x
        ld a,4
        add hl,a
        ld (hl),e
        inc (hl)
        ld (v_run),hl
        inc hl
        ld (hl),d
        inc hl
        ld (hl),1
        inc hl
        ld a,(SITE_LOCAL_TALL)
        ld (hl),a
.x:     pop hl
        ret

; what the last pass wrote over the picture will be written again as long as the game is in the same state: the sprites lose those dots
text:   ld hl,0
        ld (v_owe),hl
        ld a,(SITE_LOCAL_STATE)
        ld hl,v_state
        cp (hl)
        ld (hl),a
        ret nz
        ld a,(v_old)
        or a
        ret z
        ld hl,OLDRUNS + 4
.run:   push af
        push hl
        ld a,(hl)                               ; its first letter's place
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        sub c
        ld e,a
        inc hl
        ld a,c
        ld (c_n),a
        ld a,(hl)
        call letters
        ld hl,(v_owe)
        ld d,c
        ld e,OWNCHAR
        mul d,e
        add hl,de
        ld (v_owe),hl
        ld a,1
        ld (c_solid),a
        call cutall
        pop hl
        ld a,4
        add hl,a
        pop af
        sub 4
        jr nz,.run
        ret
; c_x, c_y, c_h: letters at the screen address DE, A: tall. C kept
letters:
        or a
        ld a,8
        jr z,.low
        ld a,16
.low:   ld (c_h),a
        ld a,e
        and 31                                  ; not-address: column
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,32
        add hl,a
        ld (c_x),hl
        ld a,d
        and 0x18                                ; not-address: third
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 0xE0                                ; not-address: row
        rrca
        rrca
        add a,l
        ld l,a
        ld h,0
        ld a,32
        add hl,a
        ld (c_y),hl
        ret

; the list is complete: the sprites change
h_end:  ld a,GAME_P4
        ld (v_page),a
        call text
        call uploads
        call commit
        call took
        ld de,(v_owe)
        add hl,de
        ld de,OWNPASS
        add hl,de
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
        ex de,hl
        call pay
        ld hl,SITE_LOCAL_LIST_CALL + 3
        ld (v_to),hl
        ld hl,(v_bal)
        ld de,OWES
.p_fast:
        add hl,de
        jr c,.even                              ; -OWES to -1, or something to wait
        bit 7,h
        jr z,.even
        ld a,(v_speed)
        ld (v_true),a
        ld a,3
        ld (v_speed),a
        ld (v_fast),a
        ld hl,t_fast
        ld (v_to),hl
        call getline
        ld (v_from),hl
.even:  ld a,D_END & 127
        ld (v_dr),a
; the rounds and the place to go on into the stack; R; out
towait: ld hl,(v_bal)
        ld bc,1                                 ; rounds
        bit 7,h
        jr nz,.wait
        ld b,3
        ex de,hl
        bsrl de,b                               ; 8 units a round
        ld b,d
        ld c,e
        ld a,b
        or c
        jr nz,.wait
        inc c
.wait:
.p_wait:
        nop
        nop
        nop
        ld (v_wait),bc
        ld hl,(v_sp)
        ld de,8
        add hl,de
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld de,(v_to)
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,c                                  ; the wait's own fetches: 6 a round
        neg
        ld d,a
        ld e,6
        mul d,e
        ld a,(v_dr)
        add a,e
        and 127
        jp exit

; the logic has run at 28 MHz: what that saved is paid in, what is left over is waited, less a margin for the lines' size
h_logic:
        ld hl,(v_from)
        ld (v_line),hl
        call took                               ; HL = its time now, units of 4 T
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        srl d
        rr e
        add hl,de                               ; five and a half times as much is gone
        ld de,-OWNLOG
        add hl,de
        ex de,hl
        call pay
        xor a
        ld (v_fast),a
        ld hl,SITE_LOCAL_AFTER_LOGIC
        ld (v_to),hl
        ld a,D_LOG & 127
        ld (v_dr),a
        jr towait

; every sprite of the list at once, the old ones beyond it off
commit: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_n)
        ld e,a
        or a
        jr z,.none
        ld d,a
        ld hl,ATT
        ld c,0x57                               ; not-address: the attributes' port
.s:     ld b,5
        otir
        dec d
        jr nz,.s
.none:  ld a,(v_shown)
        sub e
        jr z,.x
        jr c,.x
        ld b,a
        ld a,e
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
.x:     ld a,e
        ld (v_shown),a
        ld (SITE_LOCAL_SHOWN),a
        ret

h_card: ld a,D_CARD & 127
        jr hide
h_hide: ld a,D_HIDE & 127
hide:   push af
        xor a
        ld (v_fast),a
        ld (v_n),a
        call commit
        pop af
        jp exit

; the cut patterns of the list go up; their sprites get new places
uploads:
        ld a,(v_priv)
        or a
        ret z
        ld (u_more),a
        xor a
        ld (u_left),a
        ld a,(v_n)
        ld b,a
        ld c,0
.l:     ld h,high SPG
        ld a,low SPG
        add a,c
        ld l,a
        ld a,(hl)
        cp PG_PRIV
        call z,upload1
        inc c
        djnz .l
        ret
; sprite C's cut pattern into the next place got, or into one of up to 20 new ones. BC kept
upload1:
        push bc
        ld a,(u_left)
        or a
        jr nz,.have
        ld a,(u_more)
        cp 20
        jr c,.few
        ld a,20
.few:   ld (u_left),a
        call place
        jr nc,.got
        ld a,(u_left)                           ; so many are not free: half of them
        srl a
        jr nz,.few
        jr .no
.got:
        ld a,(v_res)
        call resat
        ld a,8
        add a,l
        ld l,a
        ld (u_place),hl
.have:  pop bc
        push bc
        ld hl,u_left
        dec (hl)
        ld hl,u_more
        dec (hl)
        ld hl,(u_place)
        ld a,(hl)
        inc l
        ld (u_place),hl
        push af
        call pattern
        ld a,c                                  ; its picture data
        add a,low SLO
        ld l,a
        ld h,high SLO
        ld e,(hl)
        ld a,c
        add a,low SHI
        ld l,a
        ld h,high SHI
        ld d,(hl)
        ex de,hl
        nextreg 0x55,PG_PRIV
        call out128
        nextreg 0x55,GAME_P5
        pop af
        pop bc
        push bc
        call attat                              ; HL = its attributes
        inc hl
        inc hl
        inc hl
        ld e,a
        srl a
        or 0xC0                                 ; not-address: shown, five bytes
        ld (hl),a
        inc hl
        ld a,(hl)
        and 0xBF                                ; not-address: all but N6
        bit 0,e
        jr z,.e
        or 0x40                                 ; not-address: N6
.e:     ld (hl),a
        pop bc
        ret
.no:    xor a                                   ; no places at all: it stays uncut
        ld (u_left),a
        pop bc
        ret

; a pattern: 128 bytes at HL to the patterns' port, or to DE
out128: ld c,0x5B                               ; not-address: the port
        DUP 128                                 ; not-address
        outi
        EDUP
        ret
copy128:
        DUP 128                                 ; not-address
        ldi
        EDUP
        ret

; the pattern port at place A. A, BC kept
pattern:
        push bc
        push af
        srl a
        jr nc,.e
        or 0x80                                 ; not-address: the upper half
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop af
        pop bc
        ret
; HL = sprite C's attributes. A, BC, DE kept
attat:  push de
        ld d,c
        ld e,5
        mul d,e
        ld hl,ATT
        add hl,de
        pop de
        ret
; HL = record A of RES. A lost
resat:  push de
        ld d,a
        ld e,32
        mul d,e
        ld hl,RES
        add hl,de
        pop de
        ret

; A places of the pattern memory for this pass -> v_res = their record (its entry's page 0); CF: there are none. All but IX, IY lost.
; A record of this pass or of the one on show is never taken back
place:  ld (v_need),a
.again: ld a,(v_free)
        ld hl,v_need
        cp (hl)
        jr c,.evict
        ld hl,RES + 1                           ; a free record
        ld de,32
        ld b,NRES
        xor a
.f:     cp (hl)
        jr z,.got
        add hl,de
        djnz .f
.evict: ld hl,RES                               ; the one not used for longest
        ld b,NRES
        ld de,0xFF01                            ; D = its number, E = its age so far: two passes or more ; not-address: a number and an age
.o:     inc hl
        ld a,(hl)
        dec hl
        or a
        jr z,.n
        ld a,(v_pass)
        sub (hl)
        cp e
        jr c,.n
        jr z,.n
        ld e,a
        ld a,NRES
        sub b
        ld d,a
.n:     ld a,l
        add a,32
        ld l,a
        jr nc,.o1
        inc h
.o1:    djnz .o
        ld a,d
        inc a
        scf
        ret z
        dec a
        call evict
        jr .again
.got:   ld a,NRES
        sub b
        ld (v_res),a
        ld a,(v_need)
        ld (hl),a                               ; how many
        ld b,a
        dec hl
        ld a,(v_pass)
        ld (hl),a
        inc hl
        inc hl
        ld (hl),0
        ld a,l
        add a,6
        ld l,a
        ex de,hl                                ; DE = its places
        ld a,(v_free)
        ld c,a
        sub b
        ld (v_free),a
        ld a,c
        dec a
        add a,low FREEL
        ld l,a
        ld h,high FREEL
.p:     ld a,(hl)
        ld (de),a
        dec l
        inc de
        djnz .p
        or a
        ret
; record A goes: its places are free, its entry has no record
evict:  call resat
        inc hl
        ld b,(hl)
        ld (hl),0
        inc hl
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        or a
        jr z,.no
        nextreg 0x54,a
        push hl
        ld hl,E_RES
        add hl,de
        ld (hl),255                             ; not-address: none
        pop hl
        ld a,(v_page)
        nextreg 0x54,a                          ; as it was
.no:    ld a,l
        add a,4
        ld l,a
        ld a,(v_free)
        ld c,a
        add a,b
        ld (v_free),a
        ld a,c
        add a,low FREEL
        ld e,a
        ld d,high FREEL
.p:     ld a,(hl)
        ld (de),a
        inc hl
        inc e
        djnz .p
        ret

; ---------------------------------------------------------------- a figure
h_wide: ld a,D_WIDE & 127
        jr figure
h_narr: ld a,D_NARR & 127
figure: ld (v_dgame),a
        ld a,GAME_P4
        ld (v_page),a
        ld a,(SITE_LOCAL_FIGURE_X)
        and 0xF8                                ; not-address: whole columns
        ld (f_x),a
        ld a,(iy+5)
        ld (k_h),a
        ld c,a
        and 7
        jp nz,.game
        ld a,c
        dec a
        cp 56                                   ; not-address: lines at most
        jp nc,.game
        ld a,(iy+4)
        ld b,a
        and 7
        jp nz,.game
        ld a,b
        srl a
        srl a
        srl a
        ld (k_n),a
        dec a
        cp 9
        jp nc,.game
        ld a,(SITE_LOCAL_FIGURE_Y)
        ld (f_yo),a
        ld c,a
        ld a,(k_n)
        cp 5                                    ; the broad blitters draw on even lines
        ld a,c
        jr c,.y
        and 0xFE                                ; not-address: even
.y:     ld h,0
        cp 201                                  ; not-address: above the screen
        jr c,.y1
        dec h
.y1:    ld l,a
        ld de,31                                ; not-address: 32 to the picture's first line, less the margin
        add hl,de
.p_y:
        nop
        ld (f_y),hl
        ld l,(iy+10)
        ld h,(iy+11)
        ld (k_src),hl
        ld a,(k_n)                              ; the picture's bytes
        add a,a
        ld d,a
        ld a,(k_h)
        ld e,a
        mul d,e
        ld (k_len),de
        ld a,h
        cp 0xC0                                 ; not-address: the pictures lie below 0x8000 or above 0xC000: slots 4 and 5 are used here
        jr nc,.high
        add hl,de
        ld a,h
        cp 0x80                                 ; not-address
        jp nc,.game
        jr .mem
.high:  dec hl
        add hl,de
        jp c,.game
.mem:   ld e,(iy+0)
        ld d,high kinds
        ld a,(de)
        ld (f_kind),a
        bit 7,a
        jp nz,.platform
        ld c,a
        ld b,0
        ld hl,rings
        add hl,bc
        ld a,(hl)
        ld (k_ring),a
        call find
        call c,make
        jr c,.lost
        call resident
        jr c,.lost
        call sprites
; the time and the fetches left out
        ld a,(k_n)
        ld e,a
        add a,a
        add a,a
        add a,e
        ld hl,costs - 5
        add hl,a
        ld a,(k_h)
        rrca
        rrca
        rrca
        ld b,a                                  ; rows of 8 lines
        ld c,(hl)                               ; T: once
        inc hl
        ld d,(hl)                               ; and a row, in units of 16 T
        inc hl
        ld e,b
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        ld a,c
        add hl,a
        ld (v_cost),hl
        ex de,hl
        ld c,(hl)                               ; fetches: once
        inc hl
        ld d,(hl)                               ; a row
        inc hl
        ld a,(k_n)
        cp 5
        ld a,(f_yo)
        jr c,.kept
        and 0xFE                                ; not-address: even
        ld (SITE_LOCAL_FIGURE_Y),a              ; the broad blitters leave it so
        ld a,(k_n)
        cp 6
        jr c,.kept
        res 0,(iy+8)                            ; and the record's too
.kept:  ld a,(f_yo)
        rrca
        ld a,d
        jr nc,.even
        add a,(hl)                              ; a row on an odd line
.even:  ld d,a
        ld e,b
        mul d,e
        ld a,e
        add a,c
        ld c,a
        call odd
        add a,D_FIG & 127
        and 127
        ld (v_dgame),a
        ld hl,(v_sp)
        ld de,4                                 ; not-address: back to fig_out and not behind the hook
        add hl,de
        ld (hl),low fig_out
        inc hl
        ld (hl),high fig_out
        ld de,(v_cost)
        jr .pay
.lost:  ld hl,v_lost                            ; no room: the game draws it
        inc (hl)
.game:  ld de,0
.pay:   push de
        call took
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ld de,-OWNFIG
        add hl,de
        ex de,hl
        call pay
        nextreg 0x54,GAME_P4
        ld a,(v_dgame)
        jp exit
; the game draws it, over the figures before it in the list
.platform:
        ld a,(v_n)
        or a
        jr z,.game
        ld hl,(f_x)
        ld h,0
        ld de,32
        add hl,de
        ld (c_x),hl
        ld hl,(f_y)
        inc hl
        ld (c_y),hl
        ld a,(k_n)
        ld (c_n),a
        ld a,(k_h)
        ld (c_h),a
        xor a
        ld (c_solid),a
.p_plat:
        call cutall
        jr .game

; the few fetches the lines' formula leaves out: A += what the first line does, C kept
odd:    ld a,(k_n)
        dec a
        jr nz,.wide
        dec b
        jr nz,.n1
        ld a,c                                  ; narrow, one row
        sub 2
        ld c,a
.n1:    ld a,(f_yo)
        and 7
        ld a,c
        ret nz
        sub 8
        ret
.wide:  cp 5                                    ; not-address: six bytes and more
        ld a,(f_yo)
        jr c,.no
        and 6
        jr z,.no
        ld a,c
        add a,11
        ret
.no:    ld a,c
        ret

; a hash of the picture's address
hash:   ld hl,(k_src)
        ld a,l
        and 0xF0                                ; not-address: upper half
        ld c,a
        ld a,h
        and 0x0F                                ; not-address: lower half
        or c
        swapnib
        ld c,a
        ld a,(k_n)
        add a,a
        add a,a
        add a,a
        xor c
        ld l,a
        ld h,high HPG
        ret

; the picture's entry: v_page (at slot 4), v_ent; CF: there is none
find:   call hash
        ld a,(hl)
        inc h
        ld e,(hl)
        inc h
        ld d,(hl)
        ex de,hl
.l:     or a
        jp z,.none
        ld (v_page),a
        nextreg 0x54,a
        ld (v_ent),hl
        inc l
        inc l
        inc l
        ld de,k_src
        ld b,5                                  ; address, width, lines, outline
.k:     ld a,(de)
        cp (hl)
        jp nz,.next
        inc e
        inc l
        djnz .k
        ld a,l
        add a,E_SRC - 8
        ld l,a
        ld de,(k_src)                           ; the bytes themselves
        ld bc,(k_len)
        ld a,b
        swapnib
        ld b,a
        ld a,c
        swapnib
        or b
        ld b,a                                  ; 16 bytes at a time: a row of 8 lines is a multiple
.c:
.p_same:
        DUP 16
        ld a,(de)
        cp (hl)
        jp nz,.next
        inc de
        inc hl
        EDUP
        djnz .c
        ld a,(iy+0)
        cp HITTYPE                              ; a figure just hit: its last picture once more, in its own colour
        jr nz,.same
        ld hl,(v_ent)
        ld a,E_KIND
        add hl,a
.p_hit: ld a,(hl)
        ld (f_kind),a
.same:  or a
        ret
.next:  ld hl,(v_ent)
        ld a,(hl)
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        ex de,hl
        jp .l
.none:  scf
        ret

; its patterns in the pattern memory; CF: no place
resident:
        ld hl,(v_ent)
        ld de,E_RES
        add hl,de
        ld a,(hl)
        cp 255                                  ; not-address: none
        jr z,.load
        ld (v_res),a
        call resat
        ld a,(v_pass)
        ld (hl),a
        or a
        ret
.load:  inc hl
        ld a,(hl)
        inc hl
        ld d,a
        ld e,(hl)
        mul d,e
        ld a,e
        call place
        ret c
        ld a,(v_res)
        ld hl,(v_ent)
        ld de,E_RES
        add hl,de
        ld (hl),a
        call resat
        inc hl
        ld b,(hl)
        inc hl
        ld a,(v_page)
        ld (hl),a
        inc hl
        ld de,(v_ent)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        inc hl
        inc hl
        inc hl
        push hl
        call patterns
        pop de                                  ; its places
.up:    ld a,(de)
        inc de
        call pattern
        push bc
        call out128
        pop bc
        djnz .up
        or a
        ret
; HL = the entry's patterns
patterns:
        ld hl,(v_ent)
        ld de,(k_len)
        add hl,de
        ld de,E_SRC
        add hl,de
        ret

; the figure's sprites into the list
sprites:
        ld ix,(v_ent)
        ld a,(ix+9)
        ld (s_cols),a
        ld a,(ix+10)
        ld (s_rows),a
        ld a,(f_kind)
        and 15                                  ; not-address: sixteens
        swapnib
        ld (s_pal),a
        ld c,a                                  ; the first column's sixteen: the same, but for the picture of the two of them
        ld a,(k_n)
        cp 3
        jr nz,.one
        ld a,(f_kind)
        cp PRINCESS
        jr nz,.one
.p_left:
        ld c,0                                  ; not-address: the knight's sixteen
.one:   ld a,c
        ld (s_left),a
        ld a,(v_res)
        call resat
        ld a,8
        add a,l
        ld l,a
        ld (s_place),hl
        call patterns
        ld (s_src),hl
        ld hl,(f_y)
        ld (s_y),hl
.row:   ld hl,(f_x)
        ld h,0
        ld de,31                                ; not-address: 32 to the picture's first column, less the margin
        add hl,de
        ld (s_x),hl
        ld a,(s_cols)
        ld b,a
        ld hl,(s_y)                             ; a row that no line of the window meets has no sprites
        ld de,-17                               ; not-address: 32 less 15 lines
        add hl,de
        ld a,h
        or a
        jr nz,.skip
        ld a,l
        cp 175                                  ; not-address: 160 lines and 15
        jr c,.col
.skip:  ld hl,(s_place)
        ld a,b
        add a,l
        ld l,a
        ld (s_place),hl
        ld hl,(s_src)
        ld a,b
        srl a
        ld d,a
        ld e,0
        rr e
        add hl,de
        ld (s_src),hl
        jr .next
.col:   push bc
        ld a,(v_n)
        cp MOSTSPR
        jr nc,.full
        ld c,a
        inc a
        ld (v_n),a
        call attat
        ld de,(s_x)
        ld (hl),e
        inc hl
        ld a,(s_y)
        ld (hl),a
        inc hl
        ld a,(s_cols)                           ; the first column of a row?
        cp b
        ld a,(s_pal)
        jr nz,.pal
        ld a,(s_left)
.pal:   or d
        ld (hl),a
        inc hl
        ex de,hl
        ld hl,(s_place)
        ld a,(hl)
        inc l
        ld (s_place),hl
        ld b,a
        srl a
        or 0xC0                                 ; not-address: shown, five bytes
        ld (de),a
        inc de
        ld a,(s_y + 1)
        and 1
        or 0x80                                 ; not-address: 4 bits
        bit 0,b
        jr z,.e
        or 0x40                                 ; not-address: N6
.e:     ld (de),a
        ld h,high SPG
        ld a,c
        add a,low SPG
        ld l,a
        ld a,(v_page)
        ld (hl),a
        ld de,(s_src)
        ld a,c
        add a,low SLO
        ld l,a
        ld h,high SLO
        ld (hl),e
        ld a,c
        add a,low SHI
        ld l,a
        ld h,high SHI
        ld (hl),d
        ld hl,128                               ; not-address: a pattern
        add hl,de
        ld (s_src),hl
.full:  ld hl,(s_x)
        ld a,16
        add hl,a
        ld (s_x),hl
        pop bc
        djnz .col
.next:  ld hl,(s_y)
        ld a,16
        add hl,a
        ld (s_y),hl
        ld hl,s_rows
        dec (hl)
        jp nz,.row
        ret

; ---------------------------------------------------------------- a new picture
; a line of the picture is pairs of bytes, mask and ink; every other line stands from right to left
; the three planes, NB bytes a line, 64 lines, a line and a column of margin before the picture:
; BM the dots that are not ink, BO those reached from outside, BK the ones the mask covers
make:   ld a,(k_n)                              ; whole patterns: 8 n + 2 dots
        srl a
        inc a
        ld (m_cols),a
        add a,a
        ld (m_nb),a
        ld a,(k_h)
        add a,2 + 15
        swapnib
        and 15                                  ; not-address: rows of patterns
        ld (m_rows),a
        ld e,a
        ld a,(m_cols)
        ld d,a
        mul d,e                                 ; patterns
        ld d,e
        ld e,0
        srl d
        rr e
        ld hl,(k_len)
        add hl,de
        ld de,E_SRC
        add hl,de                               ; the entry's length
        ex de,hl
        ld hl,(v_sptr)
        add hl,de
        ld a,h
        cp high (ST + 0x2000)                   ; not-address: a page
        jr c,.fits
        ld hl,v_spage
        inc (hl)
        ld a,(hl)
        cp PG_LAST
        jr c,.new
        dec (hl)
        ld hl,ST + 0x1FFF                       ; not-address: nothing fits here any more
        ld (v_sptr),hl
        scf
        ret
.new:   ld hl,ST
        ld (v_sptr),hl
        add hl,de
.fits:  ld de,(v_sptr)
        ld (v_ent),de
        ld a,31                                 ; not-address: the next one at a whole 32 bytes
        add hl,a
        ld a,l
        and 0xE0                                ; not-address
        ld l,a
        ld (v_sptr),hl
        ld a,(v_spage)
        ld (v_page),a
        nextreg 0x54,a
        call hash                               ; first of its chain
        push hl
        ld a,(hl)
        ld (de),a
        ld a,(v_page)
        ld (hl),a
        inc h
        inc de
        ld a,(hl)
        ld (de),a
        ld a,(v_ent)
        ld (hl),a
        inc h
        inc de
        ld a,(hl)
        ld (de),a
        ld a,(v_ent + 1)
        ld (hl),a
        inc de
        pop hl
        ld hl,k_src
        ld bc,5
        ldir
        ld a,255                                ; not-address: none
        ld (de),a
        inc de
        ld a,(m_cols)
        ld (de),a
        inc de
        ld a,(m_rows)
        ld (de),a
        inc de
        ld a,(f_kind)
        ld (de),a
        ld hl,(v_ent)
        ld de,E_SRC
        add hl,de
        ex de,hl
        ld hl,(k_src)
        ld bc,(k_len)
        ldir
        exx                                     ; the game's other registers
        push bc
        push de
        push hl
        exx
        push iy
        push de
        call planes
        ld a,(k_ring)
        dec a
        jr z,.mask
        call flood
        call parts
        pop de
        call expand
        jr .done
.mask:  call keeps
        pop de
        push de
        call expand
        pop hl
        ex de,hl
        or a
        sbc hl,de                               ; how long: 0x01 -> 0x0F, 0x10 -> 0xF0
        ld b,h
        ld c,l
        ex de,hl
.m:     ld d,(hl)
        ld e,15
        mul d,e
        ld (hl),e
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.m
.done:
        pop iy
        exx
        pop hl
        pop de
        pop bc
        exx
        or a
        ret

; the picture's planes, one dot to the right and one line down
planes: ld a,(m_rows)                           ; lines of ten bytes at most: 640
        swapnib
        ld d,a
        ld a,(m_nb)
        ld e,a
        mul d,e
        ld b,d
        ld c,e
        push bc
        ld hl,BO
        call zeros
        pop bc
        push bc
        ld hl,BK
        call zeros
        pop hl
        ld a,16 + 15
        add hl,a
        ld b,h
        ld c,l
        ld hl,BM - 16                           ; not-address: a line before it, and one behind
        ld de,BM - 15                           ; not-address
        ld (hl),255                             ; not-address: no ink
        ldir
        ld a,(m_nb)
        ld hl,BM
        add hl,a
        ld ix,(k_src)                           ; the line in the picture
        ld a,(k_h)
        ld c,a
.row:   push hl                                 ; the line in the plane
        ex de,hl
        push ix
        pop hl
        ld a,(k_h)
        sub c
        rra
        jr c,.back
        push hl
        inc hl
        ld a,(k_n)
        ld b,a
        scf                                     ; no ink in the margin
.f1:    ld a,(hl)
        cpl
        rra
        ld (de),a
        inc hl
        inc hl
        inc de
        djnz .f1
        ld a,255                                ; not-address: no ink
        rra
        ld (de),a
        pop hl
        ex (sp),hl
        push hl
        ld de,BK - BM
        add hl,de
        ex de,hl
        pop hl
        ex (sp),hl
        ld a,(k_n)
        ld b,a
        or a
.f2:    ld a,(hl)
        cpl
        rra
        ld (de),a
        inc hl
        inc hl
        inc de
        djnz .f2
        jr .last
.back:  ld a,(k_n)
        dec a
        add a,a
        add hl,a
        push hl
        inc hl
        ld a,(k_n)
        ld b,a
        scf
.b1:    ld a,(hl)
        cpl
        rra
        ld (de),a
        dec hl
        dec hl
        inc de
        djnz .b1
        ld a,255                                ; not-address: no ink
        rra
        ld (de),a
        pop hl
        ex (sp),hl
        push hl
        ld de,BK - BM
        add hl,de
        ex de,hl
        pop hl
        ex (sp),hl
        ld a,(k_n)
        ld b,a
        or a
.b2:    ld a,(hl)
        cpl
        rra
        ld (de),a
        dec hl
        dec hl
        inc de
        djnz .b2
.last:  ld a,0
        rra
        ld (de),a
        pop hl
        ld a,(m_nb)
        add hl,a
        ld a,(k_n)
        add a,a
        ld e,a
        ld d,0
        add ix,de
        dec c
        jp nz,.row
        ret

; BO = the dots neither ink nor mask covers, BK = nothing
keeps:  ld a,(m_nb)
        ld e,a
        ld a,(k_h)
        inc a
        inc a
        ld d,a
        mul d,e
        ld b,d
        ld c,e
        ld hl,BM
        ld de,BO
        ld ix,BK
.l:     ld a,(ix+0)
        cpl
        and (hl)
        ld (de),a
        ld (ix+0),0
        inc hl
        inc de
        inc ix
        dec bc
        ld a,b
        or c
        jr nz,.l
        ret

; BC bytes of 0 at HL
zeros:  ld d,h
        ld e,l
        inc de
        ld (hl),0
        dec bc
        ldir
        ret

; BO = the dots that are not ink and reach the edge: lines down and up in turn until nothing is new. A line is looked at again only when
; its neighbour changed since the sweep before (CHG: the sweep a line changed in last)
flood:  ld a,(m_nb)
        ld b,a
        ld hl,BO
.t:     ld (hl),255                             ; not-address: the margin above
        inc hl
        djnz .t
        ld hl,CHG
        ld (hl),2                               ; the sweeps count from 2
        inc hl
        ld b,64
.g:     ld (hl),0
        inc hl
        djnz .g
        ld a,1
        ld (m_sweep),a
.down:  ld hl,m_sweep
        inc (hl)
        xor a
        ld (m_new),a
        ld ix,BO
        ld a,(m_nb)
        ld hl,BO
        add hl,a
        ex de,hl
        ld hl,BM
        add hl,a
        ld a,(k_h)
        inc a
        ld b,a
        ld c,1
.d:     dec c
        call newer
        inc c
        jr c,.d1
        call fillrow
        jr .d2
.d1:    ld a,(m_nb)
        add hl,a
        add de,a
        push bc
        ld c,a
        ld b,0
        add ix,bc
        pop bc
.d2:    inc c
        djnz .d
.p_up:
        ld a,(m_new)
        or a
        ret z
        ld hl,m_sweep
        inc (hl)
        xor a
        ld (m_new),a
        ld a,(k_h)                              ; from the last line but one up
        ld c,a
        ld d,a
        ld a,(m_nb)
        ld e,a
        mul d,e
        ld hl,BM
        add hl,de
        push hl
        ld hl,BO
        add hl,de
        push hl
        add hl,a
        push hl
        pop ix
        pop de
        pop hl
        ld a,c
        inc a
        ld b,a
.u:     inc c
        call newer
        dec c
        jr c,.u1
        push hl
        push de
        push ix
        call fillrow
        pop ix
        pop de
        pop hl
.u1:    push bc
        ld a,(m_nb)
        neg
        ld c,a
        ld b,255                                ; not-address: a line back
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        add ix,bc
        pop bc
        dec c
        djnz .u
        ld a,(m_new)
        or a
        jp nz,.down
        ret
; CF: line C has not changed in this sweep or the one before. HL, DE, BC kept
newer:  push hl
        ld hl,CHG
        ld a,c
        add hl,a
        ld a,(m_sweep)
        dec a
        dec a
        cp (hl)                                 ; sweep - 2 < changed: go
        ccf
        pop hl
        ret
; one line, number C: HL = BM's, DE = BO's, IX = the neighbour's in BO; all three go on by a line. BC kept
fillrow:
        push bc
        xor a
        ld (m_one),a
        ld a,(m_nb)
        ld b,a
        ld c,0
.l:     ld a,(de)
        or (ix+0)
        or c
        and (hl)
        jr z,.z
        cp (hl)
        call nz,bfill
.z:     ex de,hl
        cp (hl)
        jr z,.same
        ld (hl),a
        ld (m_one),a
.same:  ex de,hl
        rrca
        and 0x80                                ; not-address: into the next byte's first dot
        ld c,a
        inc hl
        inc de
        inc ix
        djnz .l
        push hl
        push de
        ld a,(m_nb)
        ld b,a
        ld c,0
.r:     dec hl
        dec de
        ld a,(de)
        or c
        and (hl)
        ex de,hl
        cp (hl)
        ex de,hl
        jr z,.s2
        call bfill
        ld (de),a
        ld (m_one),a
.s2:    rlca
        and 1
        ld c,a
        djnz .r
        pop de
        pop hl
        pop bc
        ld a,(m_one)
        or a
        ret z
        ld (m_new),a
        push hl
        ld hl,CHG
        ld a,c
        add hl,a
        ld a,(m_sweep)
        ld (hl),a
        pop hl
        ret
; the dots of A spread in the byte (HL) allows. Not 0 when it is not 0
bfill:  push bc
.i:     ld c,a
        add a,a
        or c
        ld b,a
        ld a,c
        srl a
        or b
        and (hl)
        cp c
        jr nz,.i
        pop bc
        ret

; BO = body and outline, BK = inside and outline
parts:  ld hl,BM
        ld de,BO
        ld ix,BK
        exx
        ld a,(m_nb)
        ld hl,BM
        ld d,h
        ld e,l
        add hl,a                                ; the line below
        ex de,hl
        ld c,a
        ld b,0
        or a
        sbc hl,bc                               ; the line above
        exx
.p_line:
        ld a,(k_ring)
        ld (.p_ring + 1),a
        ld a,(k_h)
        inc a
        inc a
.row:   push af
        ld a,(m_nb)
        ld b,a
.b:     inc hl
        ld a,(hl)
        add a,a
        dec hl
        ld a,(hl)
        rla
        ld c,a
        dec hl
        ld a,(hl)
        rra
        inc hl
        ld a,(hl)
        rra
        and c
        exx
        and (hl)
        ex de,hl
        and (hl)
        ex de,hl
        inc hl
        inc de
        exx
        cpl
        ld c,a                                  ; beside an ink dot
        ld a,(de)
        and c
.p_ring:
        and 255                                 ; stored: no outline = 0
        ld c,a
        ld a,(de)
        cpl
        and (hl)
        and (ix+0)
        or c
        ld (ix+0),a
        ld a,(hl)
        cpl
        or c
        ld (de),a
        inc hl
        inc de
        inc ix
        djnz .b
        pop af
        dec a
        jr nz,.row
        ret

; the planes as patterns at DE: 1 body, 2 inside, 3 outline
expand: ld hl,BO
        ld a,(m_rows)
.row:   push af
        push hl
        ld a,(m_cols)
.col:   push af
        push hl
        ld b,16
.line:  push bc
        call byte4
        call byte4
        ld a,(m_nb)
        sub 2
        add hl,a
        pop bc
        djnz .line
        pop hl
        inc hl
        inc hl
        pop af
        dec a
        jr nz,.col
        pop hl
        ld a,(m_nb)
        swapnib                                 ; 16 lines of ten bytes at most
        add hl,a
        pop af
        dec a
        jr nz,.row
        ret
byte4:  ld b,(hl)
        inc h
        inc h
        inc h
        ld c,(hl)
        dec h
        dec h
        dec h
        inc hl
        ld a,b
        or c
        jr nz,.some
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ret
.some:  push hl
        ld l,b
        ld h,high nibs
        ld b,h
        DUP 3
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc de
        inc b
        inc h
        EDUP
        ld a,(bc)
        add a,a
        or (hl)
        ld (de),a
        inc de
        pop hl
        ret

; ---------------------------------------------------------------- something drawn over the list's sprites
; c_x, c_y its place (as a sprite's), c_n bytes wide, c_h lines; c_solid: all of it, else the picture at k_src: what its mask or ink covers.
; Every sprite of the list that meets it is copied into the pass's own page once and loses those dots; m_new counts them.
; Pictures stand one dot left of whole columns with their margin, sprites too: all goes by columns of 8 dots, 4 bytes of a pattern
cutall: xor a
        ld (m_new),a
        ld (c_made),a
        ld a,(v_n)
        ld b,a
        ld c,0
.l:     push bc
        call cut1
        pop bc
        inc c
        djnz .l
        ld a,GAME_P4
        ld (v_page),a
        nextreg 0x54,a
        ret
cut1:   ld h,high SCUT
        ld a,c
        add a,low SCUT
        ld l,a
        ld (hl),0
        ld a,c
        ld (c_i),a
        call attat
        ld e,(hl)                               ; x
        inc hl
        ld c,(hl)                               ; y
        inc hl
        ld a,(hl)
        and 1
        ld d,a
        inc hl
        inc hl
        ld a,(hl)
        rrca                                    ; not-address: y's ninth bit
        sbc a,a
        ld b,a
        ld hl,(c_x)
        ex de,hl
        inc hl
        or a
        sbc hl,de                               ; its columns less the piece's, by dots
        ld a,h
        inc a
        jr z,.left
        dec a
        ret nz
        ld a,l
        srl a
        srl a
        srl a
        ld l,a
        ld a,(c_n)
        cp l
        ret c
        ld a,l
        jr .q
.left:  ld a,l
        cp 0xF8                                 ; not-address: one column to the left; two have nothing in common
        ret nz
        ld a,255                                ; not-address: -1
.q:     ld (c_q),a
        ld h,b
        ld l,c
        ld de,(c_y)
        or a
        sbc hl,de                               ; its first line in the piece
        ld a,h
        inc a
        jr z,.above
        dec a
        ret nz
        ld a,(c_h)
        sub l
        ret c
        ret z                                   ; below it
        ld h,0                                  ; H = its first line that is met, L = that line in the piece
        cp 16
        jr c,.rows
        ld a,16
        jr .rows
.above: ld a,l
        neg
        cp 16
        ret nc
        ld h,a
        ld l,0
        ld a,16
        sub h
        ld b,a
        ld a,(c_h)
        cp b
        jr c,.rows
        ld a,b
.rows:  ld (c_rows),a
        ld (c_from),hl
        ld a,(c_solid)
        or a
        call z,cutmask                          ; the piece's own dots, made at its first need
        ret c
        ld a,(c_i)
        ld c,a
        call own
        ret c
        ld a,1
        ld (hl),a                               ; SCUT
        ld (m_new),a
        ld a,(c_i)
        add a,low SLO
        ld l,a
        ld h,high SLO
        ld e,(hl)
        ld a,(c_i)
        add a,low SHI
        ld l,a
        ld h,high SHI
        ld d,(hl)                               ; DE = the copy
        ld a,(c_from + 1)
        add a,a
        add a,a
        add a,a
        add de,a
        nextreg 0x55,PG_PRIV
        ld a,(c_q)
        push de
        cp 255                                  ; not-address: -1
        call nz,column
        pop de
        ld a,4
        add de,a
        ld a,(c_q)
        inc a
        ld hl,c_n
        cp (hl)
        jr z,.c2
        jr nc,.end
.c2:    call column
.end:   nextreg 0x55,GAME_P5
        ret

; column A of the piece takes its dots from the 8 dots at DE, c_rows lines
column: ld c,a
        ld a,(c_solid)
        or a
        jr nz,.solid
        ld a,(p_page)
        nextreg 0x54,a
        ld a,(c_from)                           ; the line behind the margin
        inc a
        ld b,a
        and 0xF0                                ; not-address: rows of patterns
        swapnib
        ld h,a
        ld a,(p_cols)
        ld l,a
        push de
        ex de,hl
        mul d,e
        ld a,c
        srl a
        add a,e                                 ; the pattern
        ld d,a
        ld e,0
        srl d
        rr e
        ld hl,(p_pat)
        add hl,de
        pop de
        ld a,b
        and 15                                  ; not-address: lines of a pattern
        add a,a
        add a,a
        add a,a
        add hl,a
        bit 0,c
        jr z,.even
        ld a,4
        add hl,a
.even:  ld a,b
        and 15                                  ; not-address: lines of a pattern
        ld c,a
        ld a,16
        sub c                                   ; lines left in this pattern
        ld c,a
        ld a,(c_rows)
        cp c
        jr nc,.r0
        ld c,a
.r0:    sub c
        ld b,c
        ld c,a                                  ; B lines here, C in the one below
.r:     DUP 4
        ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc de
        EDUP
        ld a,4
        add hl,a
        add de,a
        djnz .r
        ld a,c
        or a
        ret z
        ld b,c
        ld c,0
        push de                                 ; the pattern below
        ld a,(p_cols)
        dec a
        ld d,a
        ld e,0
        srl d
        rr e
        add hl,de
        pop de
        jr .r
.solid: ld hl,first8
        ld a,c
        or a
        jr z,.s
        ld hl,last8
        ld a,(c_n)
        cp c
        jr z,.s
        ld a,(c_rows)
        ld b,a
        xor a
.z:     ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        add de,5
        djnz .z
        ret
.s:     ld a,(c_rows)
        ld b,a
.sr:    push hl
        DUP 4
        ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc de
        EDUP
        ld a,4
        add de,a
        pop hl
        djnz .sr
        ret
first8: db 0xF0,0,0,0                           ; the first dot of a column belongs to the one before
last8:  db 0x0F,0xFF,0xFF,0xFF                  ; not-address

; the piece's keep mask as an entry of the store (outline mask 1): p_page, p_pat, p_cols; CF: no room
cutmask:
        ld a,(c_made)
        or a
        jr nz,.has
        ld a,1
        ld (c_made),a
        ld (k_ring),a
        call find
        call c,make
        jr nc,.ok
        ld hl,v_lost
        inc (hl)
        ld a,2
        ld (c_made),a
.has:   cp 2
        ccf
        ret
.ok:    ld a,(v_page)
        ld (p_page),a
        call patterns
        ld (p_pat),hl
        ld hl,(v_ent)
        ld a,9                                  ; not-address: its columns' place
        add hl,a
        ld a,(hl)
        ld (p_cols),a
        or a
        ret

; sprite C has a pattern of its own in the pass's page. HL = its SCUT; CF: no room
own:    ld h,high SPG
        ld a,c
        add a,low SPG
        ld l,a
        ld a,(hl)
        cp PG_PRIV
        jr z,.has
        ld b,a
        ld a,(v_priv)
        cp MOSTPRIV
        ccf
        ret c
        inc a
        ld (v_priv),a
        ld (hl),PG_PRIV
        dec a
        ld d,a
        ld e,0
        srl d
        rr e
        ld hl,PRIV
        add hl,de                               ; the copy's place
        ld a,b
        nextreg 0x54,a
        nextreg 0x55,PG_PRIV
        ex de,hl
        push de
        ld a,c
        add a,low SLO
        ld l,a
        ld h,high SLO
        ld b,(hl)
        ld (hl),e
        ld a,c
        add a,low SHI
        ld l,a
        ld h,high SHI
        ld a,(hl)
        ld (hl),d
        ld h,a
        ld l,b
        pop de
        push bc
        call copy128
        pop bc
        nextreg 0x55,GAME_P5
.has:   ld h,high SCUT
        ld a,c
        add a,low SCUT
        ld l,a
        or a
        ret

; a letter comes at DE, over the sprites on show
h_char: ld a,GAME_P4
        ld (v_page),a
        ld a,(v_shown)
        ld b,a
        ld a,(v_n)
        cp b
        jr nz,.no                               ; a list is being made
        or a
        jr z,.no
        ld de,(HSTACK - 4)                      ; not-address: DE as it came
        ld a,(SITE_LOCAL_TALL)
        call letters
        ld a,1
        ld (c_n),a
        ld (c_solid),a
.p_char:
        call cutall
        ld a,(m_new)
        or a
        jr z,.no
        xor a
        ld (u_left),a
        ld a,(v_n)
        ld b,a
        ld c,0
.l:     ld a,1
        ld (u_more),a
        ld a,c
        add a,low SCUT
        ld l,a
        ld h,high SCUT
        ld a,(hl)
        or a
        jr z,.n
        push bc
        call upload1
        pop bc
        call attat
        inc hl
        inc hl
        inc hl
        ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        ld d,(hl)
        nextreg 0x38,a
        ld a,d
        nextreg 0x39,a
.n:     inc c
        djnz .l
.no:    ld a,D_CHAR & 127
        jp exit

; T once (units of 4), T a row of 8 lines (units of 16), fetches: once, a row, a row more on an odd line; for 1 to 9 bytes
costs:  db 138,32,79,79,0
        db 227,48,0,121,1
        db 229,66,4,41,2
        db 228,85,2,89,3
        db 228,102,3,9,1
        db 197,136,100,93,0
        db 200,154,100,13,0
        db 200,172,100,61,0
        db 200,190,99,109,0
code_end:
        ORG (code_end + 255) & 0xFF00           ; not-address: stored by the build
nibs:   ds 1024                                 ; a byte's dots as four bytes of 0x01 and 0x10
kinds:  ds 256                                  ; a figure's type -> its sixteen colours; 0x80: a platform
rings:  ds 16                                   ; sixteen colours -> 255, or 0: no outline
levels: ds 128                                  ; a row a level: LEVTYPES times (type, its sixteen colours); stored by the build
k_src:  dw 0                                    ; these five bytes are an entry's key
k_n:    db 0
k_h:    db 0
k_ring: db 0
        ASSERT high k_src == high k_ring
v_r:    ds 3
v_speed: db 0
v_late: dw 0
v_sp:   dw 0
v_iff:  db 0
v_exit: db 0
v_line: dw 0
v_pass: db 0
v_n:    db 0
v_shown: db 0
v_priv: db 0
v_bal:  dw 0
v_run:  dw RUNS
v_old:  db 0
v_state: db 0
v_owe:  dw 0
v_wait: dw 0
v_cost: dw 0
v_lost: db 0
v_dgame: db 0
v_spage: db PG_STORE
v_sptr: dw ST
v_page: db 0
v_fast: db 0
v_true: db 0
v_dr:   db 0
v_to:   dw 0
v_from: dw 0
v_ent:  dw 0
v_free: db 128
v_need: db 0
v_res:  db 0
k_len:  dw 0
f_x:    dw 0
f_y:    dw 0
f_yo:   db 0
f_kind: db 0
s_cols: db 0
s_rows: db 0
s_pal:  db 0
s_left: db 0
s_place: dw 0
s_src:  dw 0
s_x:    dw 0
s_y:    dw 0
m_cols: db 0
m_rows: db 0
m_nb:   db 0
m_new:  db 0
m_one:  db 0
m_sweep: db 0
CHG:    ds 66
RUNSA:
        ORG (RUNSA + 63) & 0xFFC0               ; not-address: runs of letters: one empty one before them
RUNS:   ds 4 * MOSTRUN + 4
OLDRUNS: ds 4 * MOSTRUN + 4
c_x:    dw 0
c_y:    dw 0
c_n:    db 0
c_h:    db 0
c_rows: db 0
c_from: dw 0
c_made: db 0
p_page: db 0
p_pat:  dw 0
p_cols: db 0
u_more: db 0
u_left: db 0
u_place: dw 0
c_solid: db 0
c_i:    db 0
c_q:    db 0
vars_end:
SCUTS:                                          ; which sprites the last piece cut: 128 bytes of one page
        ORG (SCUTS + 127) & 0xFF80              ; not-address: align to a half page
SCUT:   ds 128
work_end:
        ASSERT work_end <= HSTACK - 512         ; not-address

        ORG SETUP_ORG
setup:  nextreg 0x51,PG_TAB
        ld hl,HPG
        ld de,HPG + 1
        ld bc,0x1FFF                            ; not-address: the lists' page
        ld (hl),0
        ldir
        ld hl,FREEL
        ld b,128                                ; not-address: places
.f:     ld (hl),b
        dec (hl)
        inc hl
        djnz .f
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
        nextreg 0x19,16                         ; sprites in the picture alone: its outer columns are black on black
        nextreg 0x19,231
        nextreg 0x19,0
        nextreg 0x19,159
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
colours: ds 512                                 ; stored by the build
setup_end:

        SAVEBIN "gng128_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "gng128_code.bin",code,work_end-code
        SAVEBIN "gng128_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

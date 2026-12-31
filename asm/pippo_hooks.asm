; Pippo (Mastertronic 1986, 48K) - the player and everything that moves on the board as hardware sprites, the board on the ULA.
; Engine nexclash/pippo.py, facts games/pippo.md, sites docs/sites/pippo.json (SITE_* names).
;
; Each pass the game draws every record of 0x9B00 (5 bytes: type, flags, x, y, timer; x and y in 4 pixels) into a buffer,
; the grid lines over them and the player over the grid; the IM 2 handler copies the buffer to the screen when three
; interrupts have gone. Hooks:
;   e_fig    (a figure's picture address is ready, 0xA05A): the picture number and place go into LOG and the plotter gets the
;            game's own blank picture, so it takes its old time and the buffer holds the bare board. Dust, bursts, the
;            gravestone and the figures of the instruction pages (B = 0) keep their pictures.
;   e_tick   (the handler's entry, every interrupt): moves each gliding sprite one pixel on; when the copy comes now, the
;            copy runs at 7 MHz.
;   e_show   (the copy done): LOG becomes sprites in one burst; the pictures go into the buffer after all, so the game's memory
;            is the original's again before the next pass; then the time the copy saved is spent, less what the hooks took.
;   e_bub    (the view with the speech bubble at a lost life): the game leaves the player out of it and puts the bubble over
;            the figures: their sprites are cut where the bubble lies.
;   e_end    (play ends): the original leaves the last view, figures and all, on the screen under its BONUS or GAME OVER banner:
;            the sprites stay, cut where the banner lies. IM 1 is set, so no e_show can follow.
;   e_level  (a level is built, IM 1 too): the sprites stay, the old board is still on the screen.
;   e_half, e_delay (the picture change that grows from the middle, half way through a step and at its end): the figures it has
;            passed are cut. The game writes the step's rows just behind the beam, so no frame shows two steps: they keep their
;            own time, or come later, and the cuts' time comes off the delay that ends a step.
;   e_noise  (the board turns to white lines and melts away before the menu): the game works on the pixels themselves, so the
;            figures go into the picture as the original has them, and the sprites off, outside the shown picture.
; A cut: the figure's 4 patterns are sent again with the pixels inside a rectangle left out (`cut`).
; Patterns: 60 pictures of 4 tiles and the spring in every colour number, made by the engine from the game's own table (NEXT pages PAT_PAGE up). Each record has 3
; places of 4 patterns, one a pose, filled the first time a pose is shown.
; Pixel = the figure's own colour number (one fixed colour a type, never read from the screen), 2 its body's paper, 3 the
; outline (black, 1 pixel, up/down/left/right); the player 9, 4 and 5, which follow the board (`board`). Colours: `figpal` here and FIGPAL in the engine (verify compares them).
; Code: alternative ROM image, free end of the ROM, and the state page. STATE: slot 0 inside the interrupt hooks, slot 3 in the others
; (interrupts stay on there: the handler and the ROM's key scan use slots 0-2 and 4-5 only).
; R: the game takes random numbers from it (0xA433): every hook gives it back as the original has it.
        DEVICE ZXSPECTRUMNEXT

        DEFINE HLIB_IFF_FIXED_R                 ; the same fetches either way: R is given back
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

STATE     EQU 25                                ; not-address: the hooks' state page (bank 12, second half)
PAT_PAGE  EQU 26                                ; not-address: first page of the sprite patterns (banks 13-15)
SLOT3     EQU 11                                ; not-address: the game's own page at slot 3
UP        EQU 0x6000                            ; not-address: slot 3: where e_fig, e_bub and the hides see STATE

HLIB_V_R  EQU 0x0010                            ; not-address: state page: 3 bytes for R
V_MOV     EQU 0x0013                            ; not-address: figures still gliding
V_SPD     EQU 0x0014                            ; not-address: the caller's speed, latched before the copy
V_FAST    EQU 0x0015                            ; not-address: 1: this copy runs at 7 MHz
V_SPT     EQU 0x0016                            ; not-address: the caller's speed, latched by a glide step
V_GLIDE   EQU 0x0017                            ; not-address: 0: original movement steps (NXC option)
V_CNT     EQU 0x0018                            ; not-address: pictures in this view
V_BUB     EQU 0x0019                            ; not-address: 1: the view with the speech bubble
V_CX      EQU 0x001A                            ; not-address: cut: the figure's left edge in 2 pixels
V_FIX     EQU 0x001D                            ; not-address: bit 0, 1, 2: the player's body, inside, outline keep the palette's colour (paint file)
V_WIPE    EQU 0x001B                            ; not-address: steps of the picture change so far
V_CUTS    EQU 0x001E                            ; not-address: figures cut in this step
V_ON      EQU 0x001C                            ; not-address: 1: sprites may be on
RECTS     EQU 0x0020                            ; not-address: message and picture change: left, top, right, bottom (x in 2 pixels, sprite places)
WIPED     EQU RECTS + 4                         ; not-address: the second of them
LINE8     EQU 0x0028                            ; not-address: 8 bytes: a pattern row being cut
V_CELL    EQU 0x0030                            ; not-address: the place on the board map under the player, 2 bytes
V_TILE    EQU 0x0032                            ; not-address: the tile's colour number he has now
LOG       EQU 0x0100                            ; not-address: 5 bytes a record (its low address): picture (0 none), x, y, the record's type
FIG       EQU 0x0200                            ; not-address: 16 bytes a record, F_* below
ATTR      EQU 0x0300                            ; not-address: 36 sprites of 5 attribute bytes, as sent
HAVE      EQU 0x0400                            ; not-address: 3 bytes a record: the picture in each pattern place
T_POSE    EQU 0x0500                            ; not-address: picture -> pose 0-2
T_TYPE    EQU 0x0700                            ; not-address: picture -> type; bit 7: never a sprite
STATE_CODE EQU 0x0800                           ; not-address: code in the state page
F_PIC     EQU 0                                 ; not-address: picture shown (0: hidden)
F_UX      EQU 1                                 ; not-address: x, y of the last view, in 4 pixels
F_UY      EQU 2                                 ; not-address: as above
F_XL      EQU 3                                 ; not-address: sprite x now, 9 bits
F_XH      EQU 4                                 ; not-address: as above
F_Y       EQU 5                                 ; not-address: sprite y now
F_DX      EQU 6                                 ; not-address: glide step, -1 0 1
F_DY      EQU 7                                 ; not-address: as above
F_LEFT    EQU 8                                 ; not-address: glide steps left
F_PAL     EQU 9                                 ; not-address: palette offset
F_ATTR    EQU 10                                ; not-address: address of its sprites in ATTR (fixed)
F_SPR     EQU 12                                ; not-address: its first sprite (fixed)
F_PLACE   EQU 13                                ; not-address: 3 * record: its first pattern place (fixed)
F_TYPE    EQU 14                                ; not-address: the record's type
SPRING    EQU 7                                 ; not-address: the type whose pictures every thing borrows for a while
PLAYER    EQU 9                                 ; not-address: the player's own palette entries: body, inside, outline
INSIDE_P  EQU 4                                 ; not-address: as above
OUTLINE_P EQU 5                                 ; not-address: as above
SPRINGS   EQU 72                                ; not-address: pictures 72-95: the spring's 3 poses in the 8 colour numbers
FIGURES   EQU 9                                 ; not-address: records
SPRITES   EQU 36                                ; not-address: 4 a record
OFF       EQU 28                                ; not-address: sprite x and y of place 0: 32 less the picture's 4-pixel margin
STEP_PX   EQU 4                                 ; not-address: pixels of a movement step
MSG_TOP   EQU 32 + 56                           ; not-address: both banners: rows 7-12
MSG_END   EQU 32 + 104                          ; not-address: as above
BONUS_X0  EQU 16 + 4                            ; not-address: BONUS: columns 1-29
BONUS_X1  EQU 16 + 120                          ; not-address: as above
OVER_X0   EQU 16 + 12                           ; not-address: GAME OVER: columns 3-28
OVER_X1   EQU 16 + 116                          ; not-address: as above
STEPS     EQU 16                                ; not-address: steps after which the picture change has covered the screen
R_FIG     EQU 35                                ; not-address: instruction fetches of e_fig past the original's (verify proves each)
R_PAGE    EQU 7                                 ; not-address: an instruction page's figure
R_BUB     EQU 99                                ; not-address: added after e_bub's own fetches
R_END     EQU 97                                ; not-address: e_end
R_MAIN    EQU 101                               ; not-address: e_level
R_MENU    EQU 6                                 ; not-address: e_menu's fetches
R_HALF    EQU 101                               ; not-address: e_half
R_DELAY   EQU 81                                ; not-address: e_delay with figures on
R_OFF     EQU 106                               ; not-address: e_delay with none
R_BACK    EQU 0                                 ; not-address: after the delay
R_NOISE   EQU 101                               ; not-address: e_noise
R_TICK    EQU 118                               ; not-address: added after e_tick's own fetches
R_SHOW    EQU 118                               ; not-address: added after e_show's own fetches
LAST_WAIT EQU 13                                ; not-address: the step from which on no wait is left
SPARE     EQU 2000                              ; not-address: loops of 26 T: the delay's time less its own at 28 MHz and the hooks'
TOOK_CUT  EQU 380                               ; not-address: the same for each figure cut, on the safe side; an even number
EARLY     EQU 1200                              ; not-address: loops of 26 T at 7 MHz from the copy's end to past the picture's last line
BURN      EQU 609                               ; not-address: loops of 26 T: the copy's saved time less EARLY's and the hooks'
BURN_MOVE EQU 15                                ; not-address: loops less for each figure that glides
BURN_FIG  EQU 66                                ; not-address: loops less for each picture: its redraw and e_fig's time

        ORG 0x386E                              ; not-address: the alt ROM image's free area
rom_start:
        DB 0xFF                                 ; the ROM's own byte: something in the game reads this address as data
        INCLUDE "lib/hlib_r.asm"

; ---- 0xA05A: A = picture number, HL = its address, IX = record, B = 9 - record (0: an instruction page); DE, AF free ----
e_fig:  inc b
        dec b
        jr z,.page
        nextreg 0x53,STATE
        push hl
        push ix
        pop hl
        ld h,(UP + LOG) >> 8                    ; L = the record's low address
        ld (hl),a
        inc l
        inc l
        inc l
        ld e,(ix+0)
        ld (hl),e
        dec l
        ld d,(ix+3)
        ld (hl),d
        dec l
        ld e,(ix+2)
        ld (hl),e
        ld h,(UP + T_TYPE) >> 8
        ld l,a
        ld h,(hl)
        ld a,r                                  ; a constant taken off R, bit 7 kept: an interrupt in here changes nothing
        ld l,a
        sub R_FIG
        xor l
        and 0x7F
        xor l
        ld r,a
        bit 7,h
        pop hl
        nextreg 0x53,SLOT3
        jr z,.fig
        nop                                     ; as many fetches as the other way
        jp SITE_LOCAL_FIGURE_PICTURE + 6
.fig:   ld hl,SITE_LOCAL_BLANK_PICTURE
        jp SITE_LOCAL_FIGURE_PICTURE + 6
.page:  ld a,r
        ld e,a
        sub R_PAGE
        xor e
        and 0x7F
        xor e
        ld r,a
        ld e,(ix+2)
        jp SITE_LOCAL_FIGURE_PICTURE + 3

; ---- 0xA081: the interrupt handler's PUSH AF / LD A,(frame count) --------------------------------------------------------
e_tick: push af
        nextreg 0x50,STATE
        HLIB_R_IN
        ld a,(V_MOV)
        or a
        call nz,glide
        push hl                                 ; the tile under the player got another colour: so do his inside and outline
        ld hl,(V_CELL)
        ld a,(V_TILE)
        cp (hl)
        jr z,.same
        push bc
        call tile
        pop bc
.same:  pop hl
        ld a,(SITE_LOCAL_FRAME_COUNT)
        cp 2
        jr c,.out                               ; not three interrupts yet
        ld a,(SITE_LOCAL_VIEW_READY)
        dec a
        jr nz,.out
        push bc                                 ; the copy comes now, then e_show
        ld bc,0x243B                            ; not-address: NextREG select
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SPD),a
        jr nz,.own                              ; the player runs the game faster: leave it
        inc a
        ld (V_FAST),a
        nextreg 0x07,1                          ; speed: inside the hook: the view copy; e_show gives V_SPD back
.own:   pop bc
.out:   ld a,R_TICK
        call hlib_r_set
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ld a,(SITE_LOCAL_FRAME_COUNT)
        jp SITE_IRQ_HANDLER + 4

; ---- 0xA0B5: the copy is done: POP BC / POP DE / POP HL ------------------------------------------------------------------
e_show: nextreg 0x50,STATE
        HLIB_R_IN
        call show
        ld a,R_SHOW
        call hlib_r_set
        HLIB_R_OUT
        nextreg 0x50,0xFF
        pop bc
        pop de
        pop hl
        jp SITE_LOCAL_COPY_DONE + 3

; the main program's hooks: the state page at slot 0 with interrupts off, IFF as it was afterwards. AF, BC, DE, HL lost
        MACRO MAIN_IN
        HLIB_IFF_DI
        push af
        nextreg 0x50,STATE
        ld a,r
        ld (HLIB_V_R),a
        push ix
        ENDM
        MACRO MAIN_OUT fetches
        pop ix
        ld a,fetches
        jp main_out
        ENDM
main_out:
        call hlib_r_set
        HLIB_R_OUT
        nextreg 0x50,0xFF
        pop af
        ret po
        ei
        ret

; ---- 0xA3D9: the view with the speech bubble (every register but IY is loaded again after it) ----------------------------
e_bub:  call SITE_LOCAL_FIGURES_DRAW
        ld a,(SITE_LOCAL_BUBBLE_ROW)            ; the bubble's place as 0xA3E2-0xA3F6 make it
        add a,a
        add a,a
        add a,a
        inc a
        ld d,a
        ld a,(SITE_LOCAL_BUBBLE_COLUMN)
        add a,a
        add a,a
        add a,a
        add a,3
        ld e,a
        MAIN_IN
        call bubble
        MAIN_OUT R_BUB

; ---- 0xA44E: IM 1 / RET, the end of play; the word on the stack tells which banner follows --------------------------------
e_end:  im 1
        push af
        push bc
        push de
        push hl
        ld hl,8                                 ; not-address: over the four words pushed
        add hl,sp
        ld e,(hl)                               ; low byte of the return address
        call .main
        pop hl
        pop de
        pop bc
        pop af
        ret
.main:  MAIN_IN
        call ended
        MAIN_OUT R_END

; ---- 0x9C75: IM 1 / LD HL,nn, a level is built ---------------------------------------------------------------------------
e_level:
        im 1
        push af
        push bc
        push de
        call .main
        pop de
        pop bc
        pop af
        ld hl,SITE_LOCAL_RECORD_BLANK
        jp SITE_LOCAL_LEVEL_BUILD + 5
.main:  MAIN_IN
        call freeze
        MAIN_OUT R_MAIN

; ---- 0xA5DA: LD BC,nn, half way through a step (HL, DE and the other AF in use). The game writes nn there itself at the start
; of each step (0xA5A1, 0xA5C5: 0x0F02, or 0x0902 for the menu's smaller change): the build's LD HL before it hands it the
; address of e_half or e_menu, and the instruction is a JP -------------------------------------------------------------------
e_menu: ld a,r
        ld b,a
        sub R_MENU
        xor b
        and 0x7F
        xor b
        ld r,a
        ld bc,0x0902                            ; not-address: as the game has it, and in the game's memory too
        ld (SITE_LOCAL_WIPE_HALF + 1),bc
        jp SITE_LOCAL_WIPE_HALF + 3
e_half: push hl
        push de
        call .main
        pop de
        pop hl
        ld bc,0x0F02                            ; not-address: as the game has it, and in the game's memory too
        ld (SITE_LOCAL_WIPE_HALF + 1),bc
        jp SITE_LOCAL_WIPE_HALF + 3
.main:  MAIN_IN
        call half
        MAIN_OUT R_HALF

; ---- 0xA51D: CALL 0xA605, the delay of 2000 loops that ends a step -------------------------------------------------------
; The game's loop always runs all its turns, interrupts on. After cuts it runs at 28 MHz and the time left is waited out first.
e_delay:
        call .main                              ; BC = loops of 26 T to wait first, 0: no figure on
        ld a,b
        or c
        jp z,SITE_LOCAL_WIPE_DELAY
.wait:  dec bc
        ld a,b
        or c
        jr nz,.wait
        nextreg 0x07,3
        call SITE_LOCAL_WIPE_DELAY
        push af
        call .back
        pop af
        ret
.main:  MAIN_IN
        call ending
        pop ix
        jp main_out
.back:  MAIN_IN
        call slow
        MAIN_OUT R_BACK

; ---- 0xFDCA: LD HL,0x5800, the noise over the whole screen ----------------------------------------------------------------
e_noise:
        push af
        push bc
        push de
        call .main
        pop de
        pop bc
        pop af
        ld hl,HW_ATTR
        jp SITE_LOCAL_NOISE + 3
.main:  MAIN_IN
        call melt
        call sprites_off
        MAIN_OUT R_NOISE
rom_end:

; ---- the state page's code: seen at slot 0, interrupts off --------------------------------------------------------------
        ORG STATE_CODE
state_code:
; LOG becomes sprites, then the pictures go into the buffer after all (the screen has its copy): the game's memory is the
; original's again at the next pass. Then the copy's saved time is spent, less what the hooks took.
; A sprite written while the beam shows it is torn for a frame, and the copy ends near line 126 of the picture: wait for its end.
show:   ld a,(V_FAST)
        or a
        jr z,.own
        ld hl,EARLY                             ; at the copy's 7 MHz: a fixed time, so a pass keeps its length
.early: dec hl
        ld a,h
        or l
        jr nz,.early
        nextreg 0x07,3                          ; the caller's speed is in V_SPD (e_tick)
        jr .go
.own:   nextreg 0x07,3                          ; the player's own speed: the copy ends anywhere
        call border
.go:
        push ix
        xor a
        ld (V_MOV),a
        ld (V_CNT),a
        ld (V_WIPE),a
        ld h,a
        ld l,a
        ld (WIPED),hl
        ld (WIPED + 2),hl
        inc a
        ld (V_ON),a
        ld a,(V_BUB)
        or a
        jr nz,.keep
        ld (RECTS),hl
        ld (RECTS + 2),hl
.keep:  ld ix,FIG
        ld hl,LOG
        ld b,FIGURES
.rec:   push bc
        push hl
        call figure
        pop hl
        ld de,5
        add hl,de
        ld e,16
        add ix,de
        pop bc
        djnz .rec
        call board
        call send
        ld a,(V_BUB)
        or a
        push af
        call z,redraw
        pop af
        call nz,cut
        ld hl,LOG                               ; the view is dealt with
        ld de,5
        ld b,FIGURES
        xor a
        ld (V_BUB),a
.log:   ld (hl),a
        add hl,de
        djnz .log
        pop ix
        ld a,(V_SPD)
        nextreg 0x07,a
        ld a,(V_FAST)
        or a
        ret z
        xor a
        ld (V_FAST),a
        ld a,(V_CNT)                            ; the time saved, less the pictures' share
        ld e,a
        ld d,BURN_FIG
        mul d,e
        ld hl,BURN
        and a
        sbc hl,de
        ld a,(V_MOV)                            ; and the next interrupts' share, one glide step a moving figure each
        ld e,a
        ld d,BURN_MOVE
        mul d,e
        and a
        sbc hl,de
.burn:  dec hl
        ld a,h
        or l
        jr nz,.burn
        ret

; until the beam leaves the picture (line 192-255). No line counter: 65536 looks at the most. AF, BC, DE lost
border: ld de,0
.look:  ld bc,0x243B                            ; not-address: NextREG select
        ld a,0x1E                               ; the line, bit 8
        out (c),a
        inc b
        in a,(c)
        rra
        jr c,.no
        dec b
        ld a,0x1F                               ; bits 7-0
        out (c),a
        inc b
        in a,(c)
        cp 192
        ret nc
.no:    dec de
        ld a,d
        or e
        jr nz,.look
        ret

; The player has the colours of the board, as the original shows him: his body the ink, his inside and outline the paper of the tile
; under his middle, from the game's own tile colours and board map, never from the screen. Only palette entries 9, 4 and 5 are written;
; over a hole they stay. HL = the entry's colour, A = the entry
board:  ld a,(FIG + F_PIC)
        or a
        ret z
        ld a,(FIG + F_UY)
        add a,3
        and 0x38                                ; not-address: row * 8
        ld c,a
        rrca
        rrca
        rrca
        ld b,a
        ld a,c
        sub b
        ld b,a                                  ; row * 7
        ld a,(FIG + F_UX)
        inc a
        rrca
        rrca
        rrca
        and 7
        cp 7                                    ; not-address: off the board on the right
        ret z
        add a,b
        cp 35                                   ; not-address: tiles
        ret nc
        ld hl,SITE_LOCAL_BOARD_MAP
        add hl,a
        ld (V_CELL),hl
tile:   ld a,(hl)                               ; HL = the place on the map. AF, BC, HL lost
        ld (V_TILE),a
        or a
        ret z
        ld hl,SITE_LOCAL_BOARD_COLOURS
        add hl,a
        ld c,(hl)
        ld a,(V_FIX)
        ld b,a
        ld a,c
        and 7
        bit 6,c
        jr z,.ink
        add a,8
.ink:   ld hl,inks
        add hl,a
        ld a,PLAYER
        rr b
        call nc,.put
        ld a,c
        rrca
        rrca
        rrca
        and 15
        ld hl,inks
        add hl,a
        ld a,INSIDE_P
        rr b
        call nc,.put
        ld a,OUTLINE_P
        rr b
        ret c
.put:   nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        ret
inks:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; not-address: the Spectrum's colours, RRRGGGBB, then the bright ones
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF      ; not-address: as above

; ATTR to the sprites
send:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,ATTR
        ld bc,((SPRITES * 5) << 8) | 0x57       ; not-address: every sprite's 5 bytes to the attribute port
        otir
        ret

; the original's own draws again, now with the pictures: the things in their order, the grid lines, the player over them
redraw: ld hl,LOG
        ld b,FIGURES
.lp:    push bc
        push hl
        ld a,(hl)
        or a
        jr z,.n
        ld c,a
        ld a,l
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        push de
        ld e,c
        ld d,72                                 ; not-address: bytes of a picture
        mul d,e
        ld hl,SITE_LOCAL_PICTURE_TABLE
        add hl,de
        pop de
        or a                                    ; record 0: the player's picture goes to its own place first
        push af
        call z,SITE_LOCAL_PLAYER_SHIFT
        pop af
        call nz,SITE_LOCAL_FIGURE_PLOTTER
.n:     pop hl
        ld de,5
        add hl,de
        pop bc
        djnz .lp
        call SITE_LOCAL_GRID_LINES
        jp SITE_LOCAL_PLAYER_OVER

; every gliding figure one step on
glide:  push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC V_SPT
        call .all
        HLIB_SPEED_OUT_A V_SPT
        pop ix
        pop hl
        pop de
        pop bc
        ret
.all:   ld ix,FIG
        ld b,FIGURES
.f:     ld a,(ix+F_LEFT)
        or a
        jr z,.n
        push bc
        call step
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,(ix+F_SPR)
        out (c),a
        ld l,(ix+F_ATTR)
        ld h,(ix+F_ATTR+1)
        ld bc,(20 << 8) | 0x57                  ; not-address: 4 sprites of 5 bytes to the attribute port
        otir
        pop bc
.n:     ld de,16
        add ix,de
        djnz .f
        ret

; IX = figure: one pixel on, then its place into ATTR
step:   ld l,(ix+F_XL)
        ld h,(ix+F_XH)
        ld a,(ix+F_DX)
        ld e,a
        rlca
        sbc a,a
        ld d,a
        add hl,de
        ld (ix+F_XL),l
        ld (ix+F_XH),h
        ld a,(ix+F_Y)
        add a,(ix+F_DY)
        ld (ix+F_Y),a
        dec (ix+F_LEFT)
        jr nz,place
        ld hl,V_MOV
        dec (hl)
; IX = figure: x, y and the palette offset of its 4 sprites into ATTR
place:  ld l,(ix+F_ATTR)
        ld h,(ix+F_ATTR+1)
        ld e,(ix+F_XL)
        ld d,(ix+F_XH)
        ld c,(ix+F_Y)
        call .two
        ld a,c
        add a,16
        ld c,a
.two:   ld (hl),e                               ; the left one
        inc l
        ld (hl),c
        inc l
        ld a,(ix+F_PAL)
        or d
        ld (hl),a
        inc l
        inc l
        inc l
        ld a,e                                  ; the right one, 16 on
        add a,16
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        ld a,d
        adc a,(ix+F_PAL)
        ld (hl),a
        inc l
        inc l
        inc l
        ret

; HL = a record's LOG entry, IX = its figure
figure: ld a,(hl)
        or a
        jr z,.none
        ld c,a                                  ; the picture
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld b,(hl)                               ; the record's type
        ld hl,V_CNT                             ; every picture of the view costs its redraw
        inc (hl)
        ld h,T_TYPE >> 8
        ld l,c
        ld a,(hl)
        rlca
        jr nc,.have
        xor a                                   ; dust, a burst, the gravestone: no sprite
.none:
        cp (ix+F_PIC)
        ret z
        ld (ix+F_PIC),a                         ; not in this view: off
        ld (ix+F_LEFT),a
        ld l,(ix+F_ATTR)
        ld h,(ix+F_ATTR+1)
        inc l
        inc l
        inc l
        ld b,4
.off:   ld (hl),0x40                           ; not shown, still 5 bytes to the port
        ld a,l
        add a,5
        ld l,a
        djnz .off
        ret
.have:  cp SPRING * 2                           ; (rotated) a spring for a while: still the thing it was, in its colour
        jr nz,.own
        ld a,b
        cp SPRING
        jr z,.own
        and 7
        ld l,a
        add a,a
        add a,l
        add a,SPRINGS - 3 * SPRING
        add a,c
        ld c,a
.own:   ld a,(ix+F_TYPE)                        ; the same thing as in the last view, one step or none away: glide
        ld (ix+F_TYPE),b
        cp b
        jr nz,.jump
        ld a,(ix+F_PIC)
        or a
        jr z,.jump
        ld a,(V_GLIDE)
        or a
        jr z,.jump
        ld a,e
        sub (ix+F_UX)
        ld b,a
        inc a
        cp 3
        jr nc,.jump
        ld a,d
        sub (ix+F_UY)
        ld l,a
        inc a
        cp 3
        jr nc,.jump
        ld (ix+F_DX),b
        ld (ix+F_DY),l
        ld a,b
        or l
        push de
        push af
        ld e,(ix+F_UX)                          ; from the last view's place, reached or not
        ld d,(ix+F_UY)
        call at
        pop af
        pop de
        ld (ix+F_UX),e
        ld (ix+F_UY),d
        ld (ix+F_LEFT),0
        jr z,.placed
        ld (ix+F_LEFT),STEP_PX
        ld hl,V_MOV
        inc (hl)
        jr .placed
.jump:  ld (ix+F_UX),e
        ld (ix+F_UY),d
        ld (ix+F_LEFT),0
        call at
.placed:
        ld (ix+F_PIC),c
        ld a,(ix+F_TYPE)                        ; palette offset = type / 8
        and 0x38
        add a,a
        ld (ix+F_PAL),a
        ld h,T_POSE >> 8
        ld l,c
        ld a,(hl)
        add a,(ix+F_PLACE)
        ld l,a                                  ; the pattern place, 0-26
        ld h,HAVE >> 8
        ld a,c
        cp (hl)
        ld (hl),a
        ld a,l
        call nz,upload
        add a,a
        or 0xC0                                 ; visible, 5 bytes; its first pattern is 4 * place
        ld b,a
        ld l,(ix+F_ATTR)
        ld h,(ix+F_ATTR+1)
        inc l
        inc l
        inc l
        call .pair
        inc b
        call .pair
        ld a,(ix+F_LEFT)
        or a
        jp nz,step
        jp place
.pair:  ld (hl),b
        inc l
        ld (hl),0x80                            ; 4-bit, first half
        inc l
        inc l
        inc l
        inc l
        ld (hl),b
        inc l
        ld (hl),0xC0                            ; second half
        inc l
        inc l
        inc l
        inc l
        ret

; E, D = a place in 4 pixels -> the sprite place (x, y) of IX
at:     ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        ld a,l
        add a,OFF
        ld (ix+F_XL),a
        ld a,h
        adc a,0
        ld (ix+F_XH),a
        ld a,d
        add a,a
        add a,a
        add a,OFF
        ld (ix+F_Y),a
        ret

; A = pattern place, C = picture: its 512 bytes to the sprite memory. A, C, IX kept
upload: push af
        push bc
        call source
        ld bc,0x5B                              ; not-address: 256 bytes to the pattern port
        otir
        otir
        nextreg 0x53,SLOT3
        pop bc
        pop af
        ret
; A = pattern place, C = picture: the port set to it, HL = the picture's bytes, its page at slot 3. A, B lost
source: add a,a                                 ; its first pattern is 4 * place: the port counts them by twos
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        add a,PAT_PAGE
        nextreg 0x53,a
        ld a,c
        and 0x0F
        add a,a
        add a,UP >> 8
        ld h,a
        ld l,0
        ret

; ---- the end of play ------------------------------------------------------------------------------------------------------
; E, D = the bubble's place before the game's own adjustment: LOG without the player, the bubble's rectangle
bubble: ld ix,SITE_LOCAL_RECORDS
        call SITE_LOCAL_BUBBLE_ADJUST
        xor a
        ld (LOG),a                              ; the player: the original leaves him out of this view
        inc a
        ld (V_BUB),a
        ld hl,RECTS
        ld a,e
        add a,a
        ld c,a
        and 0xFC                                ; whole cells: 3, or 4 for a half-cell place
        add a,16
        ld (hl),a
        inc l
        bit 1,c
        ld b,12
        jr z,.w
        ld b,16
.w:     add a,b
        ld b,a
        ld a,d
        add a,a
        add a,a
        add a,32
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        add a,24
        ld (hl),a
        ret

; E = low byte of the address play returns to: the sprites stop where they were going, cut by the banner that comes
ended:  push de
        call freeze
        pop de
        ld a,e
        cp SITE_LOCAL_BOARD_DONE & 0xFF
        ld bc,(BONUS_X0 << 8) | BONUS_X1
        jr z,.b
        ld bc,(OVER_X0 << 8) | OVER_X1
.b:     ld hl,RECTS
        ld (hl),b
        inc l
        ld (hl),MSG_TOP
        inc l
        ld (hl),c
        inc l
        ld (hl),MSG_END
        call fast
        call cut
        jp slow

; no view waits any more (IM 1), every glide goes to its end
freeze: call fast
        ld a,(V_MOV)
        or a
        call nz,border
.g:     ld a,(V_MOV)
        or a
        jr z,.done
        call glide.all
        jr .g
.done:  ld hl,LOG
        ld de,5
        ld b,FIGURES
.log:   ld (hl),a
        add hl,de
        djnz .log
slow:   ld a,(V_SPT)
        nextreg 0x07,a
        ret
fast:   HLIB_SPEED_IN_ABC V_SPT
        ret

; half way: one ring more from the middle; the figures that end above the middle line are behind the rows and the beam
half:   ld a,(V_ON)
        or a
        ret z
        call fast
        xor a
        ld (V_CUTS),a
        ld hl,V_WIPE
        inc (hl)
        ld a,(hl)
        cp STEPS
        jr c,.k
        ld a,STEPS
.k:     add a,a
        add a,a
        ld b,a                                  ; 4 a step: 8 pixels, in 2 pixels
        add a,a
        ld c,a
        ld hl,WIPED
        ld a,16 + 64                            ; not-address: the middle column
        sub b
        ld (hl),a
        inc l
        ld a,32 + 96                            ; not-address: the middle line
        sub c
        jr nc,.t
        xor a
.t:     ld (hl),a
        inc l
        ld a,16 + 64                            ; not-address: as above
        add a,b
        ld (hl),a
        inc l
        ld a,32 + 96                            ; not-address: as above
        add a,c
        jr nc,.b
        ld a,255
.b:     ld (hl),a
        ld c,0
        call rings
        jp slow

; the end of a step: the other figures. BC = loops of 26 T to wait (0: no figure on), A = R's part
ending: ld a,(V_ON)
        or a
        ld bc,0
        ld a,R_OFF
        ret z
        call fast
        ld c,1
        call rings
        call slow
        ld a,(V_WIPE)
        cp STEPS
        call nc,sprites_off
        ld a,(V_WIPE)                           ; from here on a step ends just before an interrupt, where the next one waits
        cp LAST_WAIT                            ; for it: nothing to wait out, and a slower machine loses no frame
        jr nc,.least
        ld a,(V_CUTS)
        ld e,a
        ld d,TOOK_CUT / 2
        mul d,e
        ex de,hl
        add hl,hl
        ex de,hl
        ld hl,SPARE
        and a
        sbc hl,de
        jr z,.least
        jr nc,.bc
.least: ld hl,1
.bc:    ld b,h
        ld c,l
        ld a,R_DELAY
        sub c                                   ; 4 fetches a loop
        sub c
        sub c
        sub c
        and 0x7F
        ret

; C = 0: the figures that end above the middle line, 1: the others. Cut again only where the new ring takes something
rings:  ld ix,FIG
        ld b,FIGURES
.f:     push bc
        ld a,(ix+F_PIC)
        or a
        jr z,.n
        ld a,(ix+F_Y)
        cp 32 + 96 - 28                         ; not-address: 3 lines above, 25 of its own with the outline
        ld a,1
        jr nc,.low
        dec a
.low:   cp c
        call z,.ring
.n:     pop bc
        ld de,16
        add ix,de
        djnz .f
        ret
.ring:  ld a,(ix+F_XH)
        rra
        ld a,(ix+F_XL)
        rra
        ld (V_CX),a
        ld hl,WIPED
        call cut.meets
        ret nc
        ld hl,WIPED                             ; all of it inside the last step's ring: nothing left to take
        ld a,(V_CX)
        sub 4
        jr c,.new
        cp (hl)
        jr c,.new
        inc l
        ld a,(ix+F_Y)
        sub 8
        jr c,.new
        cp (hl)
        jr c,.new
        inc l
        ld a,(V_CX)
        add a,16 + 4
        ld b,a
        ld a,(hl)
        cp b
        jr c,.new
        inc l
        ld a,(ix+F_Y)
        add a,32 + 8
        ld b,a
        ld a,(hl)
        cp b
        ret nc
.new:   ld hl,V_CUTS
        inc (hl)
        jp cut.send

; the last view's figures into the screen, from the buffer that holds it whole, round the GAME OVER banner
melt:   ld a,(V_ON)
        or a
        ret z
        call fast
        call border
        ld de,0
.line:  push de
        pixelad
        ld d,h
        ld e,l
        ld a,h
        add a,(SITE_BUFFER_BASE - HW_SCREEN) >> 8
        ld h,a
        ex (sp),hl
        ld a,h
        ex (sp),hl
        ld bc,32
        sub MSG_TOP - 32
        cp MSG_END - MSG_TOP
        jr nc,.run
        ld c,(OVER_X0 - 16) / 4
        ldir
        add hl,(OVER_X1 - OVER_X0) / 4
        add de,(OVER_X1 - OVER_X0) / 4
        ld c,(16 + 128 - OVER_X1) / 4
.run:   ldir
        pop de
        inc d
        ld a,d
        cp 160                                  ; not-address: the lines a view has
        jr nz,.line
        jp slow

; every sprite off, no view noted, nothing gliding
sprites_off:
        ld hl,V_ON
        ld a,(hl)
        or a
        ret z
        call fast
        xor a
        ld (V_ON),a
        ld (V_MOV),a
        ld hl,FIG
        ld de,8                                 ; not-address: F_LEFT, then 16 on
        ld b,FIGURES
.fig:   ld (hl),a                               ; F_PIC
        add hl,de
        ld (hl),a
        add hl,de
        djnz .fig
        ld hl,ATTR + 3
        ld de,5
        ld b,SPRITES
.at:    ld (hl),0x40                            ; not shown, still 5 bytes to the port
        add hl,de
        djnz .at
        call send
        jp slow

; every figure that meets a rectangle: its patterns again without the pixels inside
cut:    push ix
        ld ix,FIG
        ld b,FIGURES
.f:     push bc
        ld a,(ix+F_PIC)
        or a
        call nz,.figure
        pop bc
        ld de,16
        add ix,de
        djnz .f
        pop ix
        ret
.figure:
        ld a,(ix+F_XH)
        rra
        ld a,(ix+F_XL)
        rra
        ld (V_CX),a
        ld hl,RECTS
        call .meets
        jr c,.send
        ld hl,WIPED
        call .meets
        ret nc
.send:  ld h,T_POSE >> 8
        ld l,(ix+F_PIC)
        ld a,(hl)
        add a,(ix+F_PLACE)
        ld h,HAVE >> 8
        ld l,a
        ld (hl),0                               ; not the whole picture any more
        ld c,(ix+F_PIC)
        call source
        xor a                                   ; tile 0-3
.tile:  push af
        ld b,0
.row:   push af
        push bc
        ld de,LINE8
        DUP 8
        ldi
        EDUP
        pop bc
        pop af
        push hl
        push af
        push bc
        call .rects
        ld hl,LINE8
        ld c,0x5B                               ; not-address: a row to the pattern port
        DUP 8
        outi
        EDUP
        pop bc
        pop af
        pop hl
        inc b
        bit 4,b
        jr z,.row
        pop af
        inc a
        cp 4
        jr nz,.tile
        nextreg 0x53,SLOT3
        ret
; A = tile, B = its row: the pixels of LINE8 inside a rectangle to 0
.rects: ld d,a
        and 2
        add a,a
        add a,a
        add a,a
        add a,b
        add a,(ix+F_Y)
        ld e,a                                  ; line
        ld a,(V_CX)
        bit 0,d
        jr z,.left
        add a,8
.left:  ld d,a                                  ; its left edge
        ld hl,RECTS
        call .one
        ld hl,WIPED
.one:   ld b,(hl)                               ; left
        inc l
        ld a,e
        cp (hl)                                 ; top
        ret c
        inc l
        ld c,(hl)                               ; right
        inc l
        cp (hl)                                 ; bottom
        ret nc
        ld h,LINE8 >> 8
        ld l,LINE8 & 0xFF
        ld a,d
        cp b
        jr c,.part
        add a,7
        cp c
        ld a,d
        jr nc,.part
        xor a                                   ; all 8 bytes inside
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        ret
.part:
.byte:  cp b
        jr c,.keep
        cp c
        jr nc,.keep
        ld (hl),0
.keep:  inc a
        inc l
        bit 4,l                                 ; LINE8 ends at 0x30
        jr z,.byte
        ret
; HL = a rectangle: carry when the figure's 32 x 32 pixels meet it
.meets: ld a,(V_CX)
        add a,16
        ld b,a
        ld a,(hl)
        cp b
        ret nc                                  ; left edge past the figure
        inc l
        ld a,(ix+F_Y)
        add a,32
        ld b,a
        ld a,(hl)
        cp b
        ret nc
        inc l
        ld a,(V_CX)
        cp (hl)
        ret nc
        inc l
        ld a,(ix+F_Y)
        cp (hl)
        ret
state_end:

; ---- start-up, once, in the loader stub ----------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin (z80tonex.STUB_ORG + 0x1000)
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 transparent
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, over the ULA; the higher number in front
        ret
; One fixed colour a figure type (RRRGGGBB), never read from the screen: palette offset = type / 8, colour 8 + type % 8;
; 2 is the paper inside every body, 3 the outline. The same table is FIGPAL in nexclash/pippo.py (verify compares them).
BODY      EQU 0x00                              ; not-address: black, the paper inside a figure
OUTLINE   EQU 0x00                              ; not-address: black, every figure's outline
        MACRO FIGSET a0,a1,a2,a3,a4,a5,a6,a7
        DB 0, 0, BODY, OUTLINE, 0, 0, 0, 0, a0, a1, a2, a3, a4, a5, a6, a7
        ENDM
figpal: ; type      0     1     2     3     4     5     6     7
        DB 0, 0, BODY, OUTLINE, 0xB6, 0xB6, 0, 0, 0x00, 0x00, 0x00, 0xFC, 0xE3, 0x16, 0xB4, 0x1F   ; not-address: 1 the player: black till the first view; 4 and 5 his inside and outline
        FIGSET 0x1C, 0xE0, 0x14, 0xFF, 0xA0, 0x1F, 0x1C, 0xA2   ; not-address: 8-15
        FIGSET 0xFC, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF, 0x9A, 0x00   ; not-address: 16-22; 22 the burst: a sprite only while it is a spring
        DS 13 * 16,0                             ; not-address: the other palette offsets: unused
setup_end:

        SAVEBIN "pippo_rom.bin",0x386E,rom_end-0x386E          ; not-address: the hook area, as above
        SAVEBIN "pippo_state.bin",STATE_CODE,state_end-STATE_CODE
        SAVEBIN "pippo_setup.bin",0xD000,setup_end-0xD000      ; not-address: the loader stub's setup origin, as above

; Brian Bloodaxe (The Edge, 1985, 48K) - every XOR figure and item a solid hardware sprite over the game's own pixels
; (patch.xor-overlay-keep-ula, patch.display-atomic-switch). Facts: games/brian_bloodaxe.md; sites: docs/sites/.
;
; The game draws and erases with one XOR plotter (SITE_PLOTTER_ENTRY), so a plot whose key (column, line, graphic,
; mirrored) is lit is an erase, any other a draw. The two JPs into it are hooked: the page code (PG at slot 1) keeps
; the list of lit keys and shows, moves or marks their sprites, then the game's own plotter runs, at 28 MHz, and the
; hook waits until the plot's original time has passed. An erased figure keeps its sprites until its next draw takes
; them over, or until the next pass of the main loop. Patterns are made by the build (nexclash/brian_bloodaxe.py),
; 1 body, 2 outline, 3 closed gaps, one 16 x 16 tile = 128 bytes, in pages PATPG...
; Interrupts stay on. The game's IM 2 handler plays its music in ROM BEEPER, so it always runs at the game's speed:
; e_isr slows it down inside a hook's window and leaves its time out of that window. It runs
; no ROM code above 0x1FFF, and page PG holds a copy of the alt ROM's hook bytes, so it finds e_isr there as well.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

PG      EQU 26                  ; not-address: Next page of the tables and the page code (MMU slot 1 inside a hook)
PATPG   EQU 28                  ; not-address: first Next page of the patterns (64 a page, MMU slot 6 while uploading)
G1      EQU 0xFF                ; not-address: MMU slot 1 shows the ROM
G6      EQU 0                   ; not-address: the 48K game's own page at slot 6
NSL     EQU 32                  ; not-address: figure slots
NOCAP   EQU 22                  ; not-address: first slot with no sprites (keeps the key of a figure that has none)
PLSL    EQU 31                  ; not-address: the player's slot (the highest sprite numbers: in front)
LPF     EQU 312                 ; not-address: video lines a frame (48K timing)
INTL    EQU 192                 ; not-address: first video line below the picture (no contention from here to the frame's end)
ROMISR  EQU 3                   ; not-address: lines the ROM half of the handler takes longer at the game's speed

; the hooks' variables, in page PG with everything else: the game's memory holds nothing of the build but its patched sites
V_WIN   EQU 0x2A90              ; not-address: in page PG: 0, or 0x80 + the game's speed while a hook's window is open
V_LIT   EQU V_WIN+1             ; slots in use
V_R     EQU V_WIN+2             ; R at the window's start
V_L0    EQU V_WIN+3             ; line at the handler's entry
V_HELD  EQU V_WIN+5             ; lines the handler took in all windows so far
V_START EQU V_WIN+7             ; line at the window's start
V_CONT  EQU V_WIN+9             ; the machine slows video memory down while the picture is drawn: 0 not known, 1 no, 2 yes
V_POLL  EQU V_WIN+10            ; polls of the wait at hand
V_CNT   EQU V_WIN+12            ; interrupts taken inside windows
V_HELD0 EQU V_WIN+13            ; V_HELD at the window's start
V_RI    EQU V_WIN+15            ; what the handler added to R in this window
V_RS    EQU V_WIN+16            ; R as the handler began
V_TXT   EQU V_WIN+17            ; the text screen: frames in a row with no key so far (TXFREE: a key counts), 0x80 = skipped
V_TXSPD EQU V_WIN+18            ; the game's speed when it was skipped
TXFREE  EQU 4                   ; not-address: frames without a key before one counts

; R is left as the original would have it (patch.preserve-r). R_SET k: R = E's R moved on by C + k in its low seven bits;
; B, A lost, 9 instruction fetches of which the last is 0 after LD R,A.
        MACRO R_SET
        ld a,e
        add a,c
        and 0x7F
        ld c,a
        ld a,e
        and 0x80
        or c
        ld r,a
        ENDM
; R_BACK n: R = R - n for a hook whose own length is fixed. A, C lost, E = the R read.
        MACRO R_BACK n
        ld a,r
        ld e,a
        ld c,n
        R_SET
        ENDM

; slot fields
S_ST    EQU 0                   ; 0 free, 1 lit, 2 erased (its sprites wait for the next draw)
S_SHOWN EQU 1                   ; sprites shown
S_KEY   EQU 2                   ; column, line, graphic number, mirrored
S_KIND  EQU 6
S_CUT   EQU 7                   ; 1: its patterns have a sea cut
S_BASE  EQU 8                   ; first sprite
S_CAP   EQU 9                   ; sprites it may use
S_W     EQU 10
S_H     EQU 11

        ORG 0x386E
; ---- plotter, two ways in: JP 0x5CF0 -> JP e_plot / e_plotm (mirrored graphics) -------------------------------
e_plotm: push af
        ld a,1
        jr pl_go
e_plot: push af
        ld a,0
        jr pl_go
pl_go:  push bc
        push de
        push hl
        ld d,a                  ; D = mirrored
        nextreg 0x51,PG         ; the same hook code goes on in the page's copy
        ld a,(SITE_LOCAL_PLOTTER_MODE)
        cp 0xAE                 ; not-address: XOR (HL): a figure; anything else is a tile or an effect
        jp nz,tile
        call enter
        call linex
        ld (V_START),hl
        ld (V_HELD0),bc         ; what the handler took before is not this window's
        ld hl,8                 ; stack: HL, DE, BC, AF, the plotter's return address
        add hl,sp
        call plot               ; the sprites; DE = the lines this plot takes in the original, A = its instruction fetches
        push de
        push af
        call clear_of_int
        ld hl,8                 ; stack: A, DE, HL, DE, BC, AF
        add hl,sp
        ld c,(hl)               ; the plotter leaves C and the carry as it finds them
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        pop af
        call SITE_PLOTTER_ENTRY ; the game's own pixels
        push af
        push bc
        push de
        push hl
        ld hl,10
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the target
        ld hl,0
        ld (V_POLL),hl
; wait until line - V_START - the handler's lines (within a frame) reaches DE
pw:     call linex
neg_wait:
        or a
        sbc hl,bc
        ld bc,(V_HELD0)
        add hl,bc
        ld bc,(V_START)
        or a
        sbc hl,bc
        ld bc,LPF
pw_n:   bit 7,h
        jr z,pw_c
        ld a,h
        inc a
        ld a,l
        jr nz,pw_a
        cp 0xF0                 ; not-address: -1..-16 is a rounding, not a frame gone by
        jr nc,pw_z
pw_a:   add hl,bc
        jr pw_n
pw_z:   ld hl,0
pw_c:   or a
        sbc hl,de
        jr nc,pw_end
        ld hl,(V_POLL)          ; a machine with no line counter: give up, never hang
        inc hl
        ld (V_POLL),hl
        bit 5,h
        jr z,pw
pw_end: ld hl,0                 ; the plotter's registers over the ones saved at the entry
        add hl,sp
        ld d,h
        ld a,l
        add a,12
        ld e,a
        jr nc,$+3
        inc d
        ld bc,8
        ldir
        pop hl
        pop hl
        pop hl
        pop hl
        pop bc                  ; B = the plotter's instruction fetches
        pop de
        ld a,b
        add a,RK_PLOT
        ld c,a
        call leave
        pop hl
        pop de
        pop bc
        pop af
        ret                     ; the plotter's own RET

; enter: a window opens: 28 MHz, R noted. D, E, H, L kept. The handler leaves register 7 selected. Interrupts are on at every one of these sites;
; they are off here for a few instructions, so that an interrupt is either before the window or counted in it.
enter:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        or 0x80
        nextreg 0x07,3
        di
        ld (V_WIN),a
        ld a,r
        ld (V_R),a
        xor a
        ld (V_RI),a
        ei
        ret
; leave: the window closes, the page goes: R = where the original would have it (C = what it adds from the window's start), the game's speed.
; Everything but H, L, D lost.
leave:  di
        ld a,(V_RI)
        add a,c
        ld c,a
        ld a,(V_R)
        ld e,a
        ld a,(V_WIN)
        and 3
        ld b,a
        xor a
        ld (V_WIN),a
        R_SET
        ld a,b
neg_speed:
        nextreg 0x07,a
        ei
        nextreg 0x51,G1
        ret

; ---- the death's loop (0x6CEB): CALL the helmet's plain store -> CALL e_hat ------------------------------------------
; The helmet is the top rows of Brian's graphic. It gets sprites of its own in Brian's slot (the highest numbers), so that
; it falls in front of his killer, which is kept whole.
e_hat:  push af
        push bc
        push de
        push hl
        nextreg 0x51,PG
        call enter
        call hat
        ld c,RK_HAT
        call leave
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_DEATH_HAT_PLOT

; ---- a tile, an effect or a clear through the plotter: the figures it writes over lose their sprites ------------
; e_clear goes the same number of instructions as e_plot to `tile`: one set of R constants serves both
e_clear: push af                ; local.clear.call: CALL 0x5CF0 with the clearing store
        ld a,0
        jr ec_go
ec_go:  push bc
        push de
        push hl
        ld d,a
        nextreg 0x51,PG
        ld a,(SITE_LOCAL_PLOTTER_MODE)
        cp 0xAE
        jp nz,tile
tile:   ld a,(V_LIT)
        or a
        jr z,ti_no
        call enter
neg_taint:
        call taint
        ld c,RK_TAINT
        call leave
        jr ti_out
ti_no:  nextreg 0x51,G1
        R_BACK RK_TILE
ti_out: pop hl
        pop de
        pop bc
        pop af
        jp SITE_PLOTTER_ENTRY

; ---- one pass of the main loop: CALL local.pass.first -> CALL e_pass ------------------------------------------
e_pass: push af
        push bc
        push de
        push hl
        nextreg 0x51,PG
        ld a,(V_LIT)
        or a
        jr z,pa_no
        call enter
neg_flush:
        call flush
        ld c,RK_FLUSH
        call leave
        jr pa_out
pa_no:  nextreg 0x51,G1
        R_BACK RK_PASS
pa_out: pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_PASS_FIRST

; ---- a new room, a text screen: no figure is lit any more --------------------------------------------------------
e_room: push bc                 ; screen.clear: XOR A / LD B,A / LD C,A
        push de
        push hl
        ld l,RK_ROOM
        call hide_sprites
        pop hl
        pop de
        pop bc
        xor a
        ld b,a
        ld c,a
        jp SITE_SCREEN_CLEAR+3
e_text: push af                 ; local.text.clear: LD A,7 / OUT (254),A
        push bc
        push de
        push hl
        ld l,RK_TEXT
        call hide_sprites
        pop hl
        pop de
        pop bc
        pop af
        ld a,7
        out (0xFE),a
        jp SITE_LOCAL_TEXT_CLEAR+4
hide_sprites:
        push hl
        nextreg 0x51,PG
        call enter
neg_room:
        call clearall
        ld a,(V_CONT)
        or a
        call z,probe
        pop bc                  ; C = what R gets
        jp leave

; ---- the game's interrupt handler: its registers are saved already (IX, HL, BC, DE, AF) -----------------------------
; The whole rest of the handler as one hook: the music step (its end, SITE_LOCAL_IRQ_END, is a RET now), the ROM's part, the
; registers back. Inside a window the music runs at the game's speed, and the handler's lines and what it adds to R are counted.
; R ends as without the hook: what the two routines add, measured, and the handler's own instructions.
e_isr:  ld a,r                  ; local.irq.body: JP 0x83BA
        ld l,a                  ; L = R at the start
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x51
        out (c),a
        inc b
        in a,(c)
        push af                 ; what slot 1 shows: the ROM, or page PG inside a hook
        nextreg 0x51,PG
        ld a,(V_WIN)
        ld h,a                  ; H = the window
        push hl
        or a
        jr z,is_1
        and 3
        nextreg 0x07,a          ; BEEPER's notes at the game's speed
        call line
        ld (V_L0),hl
is_1:   ld a,r
        push af
        call SITE_LOCAL_IRQ_MUSIC
        ld a,r
        pop bc
        sub b
        ld e,a                  ; E = the music's share of R
        pop hl
        push hl
        push de
        ld a,h
        or a
        jr z,is_2
        call line
        ld bc,(V_L0)
        or a
        sbc hl,bc
        ld bc,LPF
        jr nc,is_a
        add hl,bc
is_a:   ld bc,(V_HELD)
        add hl,bc
        ld bc,ROMISR
        add hl,bc
        ld (V_HELD),hl
        nextreg 0x07,3
is_2:   ld a,r
        push af
        call SITE_LOCAL_ROM_IM1
        ld a,r                  ; interrupts are on again: the next one is a frame away
        pop bc
        sub b
        pop de
        add a,e
        ld c,a                  ; C = both shares
        pop hl
        ld a,h
        or a
        jr z,is_3
        ld a,(V_RI)
        add a,c
        add a,RK_ISUM
        ld (V_RI),a
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
is_3:   ld a,c
        add a,RK_ISR
        ld e,l
        ld l,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7                  ; a hook may be about to read the speed
        out (c),a
        pop af
        nextreg 0x51,a
        ld c,l
        R_SET
        pop af
        pop de
        pop bc
        pop hl
        pop ix
        ret

; line: HL = the video line (0 = the first picture line), its high bit read twice. AF, BC lost.
line:   ld bc,HW_PORT_NEXT_REG_SELECT
li_r:   ld a,0x1E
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
        rra
        jr c,li_r
        ld a,h
        and 1
        ld h,a
        ret
; linex: HL = the video line, BC = V_HELD, both from between two interrupts: an interrupt in a window selects registers
; of its own, so a reading it fell into is made again. Interrupts stay as they are: polls with them off lost some. AF lost.
linex:  ld a,(V_CNT)
        push af
        call line
        ld bc,(V_HELD)
        pop af
        push hl
        ld hl,V_CNT
        cp (hl)
        pop hl
        jr nz,linex
        ret
; ---- the long text screen (local.text.clear on): an addition, any key or joystick fire ends it --------------------------
; The game prints it letter by letter with HALTs between. A skip only leaves the HALTs out and prints the rest at 28 MHz, so
; that the memory is the same as at its normal end. A key counts only after TXFREE frames without one: one held since the title
; does nothing. e_txend then waits for the key's release (5 seconds at most), or it would end the next screen's tune as well.
; IM 1 here and no music: the ROM's handler needs nothing of slot 1 and e_isr is not in use yet.
e_txt:  push bc                 ; local.text.letter: five HALTs after a letter
        ld b,5                  ; not-address: the HALTs
        call e_txw
        pop bc
        ret
e_txw:  push af                 ; local.text.line_wait, local.text.end_wait: B HALTs
        push hl
tx_l:   nextreg 0x51,PG
        ld hl,V_TXT
        bit 7,(hl)
        jr nz,tx_skip
        call keydown
        ld a,(hl)
        jr nz,tx_key
        cp TXFREE
        jr nc,tx_wait
        inc (hl)
        jr tx_wait
tx_key:
neg_txheld:
        cp TXFREE
        jr nc,tx_now
        ld (hl),0
tx_wait: nextreg 0x51,G1
        halt
        djnz tx_l
        jr tx_out
tx_now: ld (hl),0x80
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        pop bc
        and 3
        ld (V_TXSPD),a
        nextreg 0x07,3
tx_skip: nextreg 0x51,G1
neg_txstate:
        ld b,0
        pop hl
        pop af
        ret
tx_out: pop hl
        pop af
        ret
; local.text.last: CALL 0x6CB2 / RET, the text screen is over and cleared
e_txend: push af
        push bc
        push hl
        nextreg 0x51,PG
        ld a,(V_TXT)
        add a,a
        jr nc,te_out
        ld a,(V_TXSPD)
neg_txspeed:
        nextreg 0x07,a
        ld bc,0x0200            ; not-address: B = frames without a key still to come, C = 256 frames at most
te_l:   halt
        call keydown
        jr z,te_up
        ld b,3
te_up:  dec c
        jr z,te_out
neg_txrel:
        djnz te_l
te_out: nextreg 0x51,G1
        pop hl
        pop bc
        pop af
        jp SITE_LOCAL_TEXT_LAST_CALL
; NZ: a key, or fire on a Kempston joystick (its three high bits are 0 where there is one, as the game itself tests). A lost
keydown: xor a
        in a,(0xFE)
        or 0xE0
        inc a
        ret nz
        in a,(0x1F)
        cp 0x20
        jr nc,kd_no
        and 0x10
        ret
kd_no:  xor a
        ret
rom_end:
; What each hook adds to R after its own LD A,R so that R ends as in the original (mod 128): its site's own fetches, less
; the hook's before the LD A,R and after the LD R,A. Measured by the verify, which compares R at every hook.
RK_PLOT  EQU 88
RK_TAINT EQU 84
RK_FLUSH EQU 90
RK_ROOM  EQU 92
RK_TEXT  EQU 90
RK_TILE  EQU 104
RK_PASS  EQU 110
RK_ISR   EQU 117
RK_ISUM  EQU 6
RK_HAT   EQU 94

; ==== page PG at slot 1 ======================================================================================
        ORG 0x2000              ; not-address: MMU slot 1, where a hook maps its page
page_start:
SLOTS   EQU 0x2700              ; not-address: NSL records of 16 bytes (the build fills S_BASE, S_CAP)
PATUSED EQU 0x2900              ; not-address: 1 = the sprite hardware's pattern n is in use
SPRPAT  EQU 0x2980              ; not-address: pattern of sprite n
MASKS   EQU 0x2A00              ; not-address: 8 x 8 bytes: AND masks of a pattern line for its three cells
NEWPAT  EQU 0x2A40              ; not-address: patterns of the draw at hand (up to 12)
VARS    EQU 0x2A50              ; not-address: the page code's own variables
CONF    EQU 0x2A80              ; not-address: the build's choices: +0 player's colour, +1 a thrown thing's, +2 1 = the cut killer
HAT0    EQU 240                 ; not-address: DIR[HAT0 + n]: the helmet (the top rows) of graphic n of 1 to 8
DIR     EQU 0x2B00              ; not-address: graphic n (+256 mirrored): address of its record, 0 = none
v_col   EQU VARS+0
v_line  EQU VARS+1
v_num   EQU VARS+2
v_mir   EQU VARS+3
v_kind  EQU VARS+4
v_pal   EQU VARS+5              ; colour * 16
v_n     EQU VARS+6              ; sprites of this graphic
v_rec   EQU VARS+7              ; its record: lines, tiles, first pattern (2), fetches, the tiles' places (row * 16 + column)
v_slot  EQU VARS+9
v_last  EQU VARS+11             ; the slot erased last, 0 = none
v_rover EQU VARS+13
v_cut   EQU VARS+14
v_x     EQU VARS+15
v_tile  EQU VARS+17
v_pat   EQU VARS+18
v_y     EQU VARS+20
v_ret   EQU VARS+22
v_keep  EQU VARS+24             ; 1: the clear at hand is the death's: every figure but Brian stays

; one XOR plot. D = mirrored, HL = where the plotter's return address is. -> DE = its original length in lines, A = its
; instruction fetches. Everything else lost but the stack.
rets:   dw SITE_LOCAL_OBJECT_RET_A,SITE_LOCAL_OBJECT_RET_B,SITE_LOCAL_OBJECT_RET_C
        dw SITE_LOCAL_OBJECT_RET_D,SITE_LOCAL_OBJECT_RET_E
plot:   ld a,d
        ld (v_mir),a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_ret),de
        ld a,(SITE_LOCAL_PLOT_X)
        rrca
        rrca
        rrca
        and 31
        ld (v_col),a
        ld a,(SITE_LOCAL_PLOT_LINE)
        ld (v_line),a
        ld a,(SITE_LOCAL_PLOT_ID)
        ld (v_num),a
        ; who plots? An object's record is plotted from five places; else graphics 1-8 are the player's, any other is a
        ; thrown thing
        ld hl,rets
        ld bc,5*256+2           ; not-address: five places; kind 2
wh_l:   ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,wh_n
        cp d
        jr z,wh_k
wh_n:   djnz wh_l
        dec c
        ld a,(v_num)
        cp 9
        jr c,wh_k
        ld c,3
wh_k:   ld a,c
        ld (v_kind),a
        ; its record
        ld a,(v_num)
        ld l,a
        ld a,(v_mir)
        ld h,a
        add hl,hl
        ld de,DIR
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_rec),hl
        ; is the key lit?
        ld hl,SLOTS
        ld b,NSL
pk_l:   ld a,(hl)
        dec a
        jr nz,pk_n
        push hl
        inc l
        inc l
        ld de,v_col
        ld c,4
pk_c:   ld a,(de)
        cp (hl)
        jr nz,pk_x
        inc l
        inc e
        dec c
        jr nz,pk_c
        pop hl
        ld (hl),2               ; an erase: the sprites stay for the draw to come
        ld (v_last),hl
        jp target
pk_x:   pop hl
pk_n:   ld de,16
        add hl,de
        djnz pk_l
        call draw

; DE = the plot's original time in lines from V_START: its record's lines W without contention; a line of work takes
; 11/8 of a line while the picture is drawn (measured in an emulator: 1.37).
target: call tg_get
        ld a,e
        sub 4                   ; the hooks' own way in and out, at the game's speed
        jr c,tg_m
        ld e,a
tg_m:   ld hl,(v_rec)
        ld a,h
        or l
        ret z
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        ret
tg_get: ld hl,(v_rec)
        ld a,h
        or l
        ld d,h
        ld e,l
        ret z
        ld c,(hl)               ; C = W
        ld d,0
        ld e,c
        ld a,(V_CONT)
        cp 2
        ret nz                  ; no contention: that is the time
        ld hl,(V_START)
        ld a,h
        or a
        jr nz,tg_low
        ld a,l
        cp INTL
        jr nc,tg_low
        ld a,INTL
        sub l                   ; lines of picture left
        ld b,a
        srl a
        ld d,a
        srl a
        ld e,a
        srl a
        srl a
        srl a
        sub e
        neg
        add a,d                 ; * 23/32: the work they hold
        cp c
        jr nc,tg_all
        ld d,a                  ; the picture ends first: its lines, then the rest of the work
        ld a,c
        sub d
        ld l,b
        ld h,0
        ld e,a
        ld d,h
        add hl,de
        ex de,hl
        ret
tg_all: ld a,c
        call slow
        ld d,0
        ld e,a
        ret
tg_low: ld de,LPF
        ex de,hl
        or a
        sbc hl,de               ; lines to the frame's end (at most 120)
        ld a,l
        cp c
        jr nc,tg_w
        ld b,a
        ld a,c
        sub b
        call slow
        add a,b
        ld c,a
tg_w:   ld e,c
        ld d,0
        ret
slow:   ld d,a                  ; A * 11/8
        srl a
        srl a
        ld e,a
        srl a
        add a,e
        add a,d
        ret

; wait out a frame interrupt due in the next 16 lines (it comes at line 248; at the frame's end in the toolkit's simulator),
; so that it falls into this wait and not into the game's plotter (at most 14 lines at 28 MHz) that runs next
clear_of_int:
        ld de,0x1000            ; not-address: at most 4,096 looks, for a machine with no line counter
ci_l:   call linex
        ld a,h
        or a
        ld a,l
        jr nz,ci_hi
        cp 232
        ret c
        cp 249
        ret nc
        jr ci_w
ci_hi:  cp 40                   ; 296 - 256
        ret c
ci_w:   dec de
        ld a,d
        or e
        jr nz,ci_l
        ret

; a draw: v_* hold the key
draw:   ld hl,(v_rec)
        ld a,h
        or l
        jr z,dr_n               ; a graphic the build has no patterns of
        inc hl
        ld a,(hl)
dr_n:   ld (v_n),a
        ; the colour: the player's, the record's, or the graphic's own
        ld a,(v_kind)
        dec a
        jr nz,dr_c1
        ld a,(CONF)
        jr dr_col
dr_c1:  dec a
        jr nz,dr_c3
        ld a,(SITE_LOCAL_REC_COLOUR)
        ld c,a
        and 7
        ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 7                   ; the paper
        cp b
        jr z,dr_inv             ; ink = paper: the original shows nothing
        inc b
        dec b
        jr z,dr_c2              ; ink 0: the graphic is drawn inside out, the figure is the paper
        ld a,b
dr_c2:  bit 6,c
        jr z,dr_col
        or 8
        jr dr_col
dr_inv: xor a
        ld (v_n),a
        jr dr_col
dr_c3:  ld a,(CONF+1)
        ld c,a
        ld a,(v_num)
        cp SITE_LOCAL_SPIKE_A
        jr z,dr_c4
        cp SITE_LOCAL_SPIKE_B
        jr z,dr_c4
        ld a,c
        jr dr_col
dr_c4:  ld a,7                  ; not-address: ink white, the colour of the spikes' records
dr_col: swapnib
        and 0xF0
        ld (v_pal),a
        ; its slot: the one just erased, if it is the same kind of figure and large enough
        ld hl,(v_last)
        ld a,h
        or l
        jr z,ds_new
        ld de,0
        ld (v_last),de
        ld a,(hl)
        cp 2
        jr nz,ds_new
        ld d,h
        ld a,l
        add a,S_KIND
        ld e,a
        ld a,(de)
        ld b,a
        ld a,(v_kind)
        cp b
        jr nz,ds_new
        ld a,l
        add a,S_CAP
        ld e,a
        ld a,(de)
        ld b,a
        ld a,(v_n)
        ld c,a
        ld a,b
        cp c
        jr nc,ds_old
        push hl
        call hide               ; too small: gone now, another slot for the new picture
        call free
        pop hl
ds_new: ld a,(v_n)
        ld c,a
        ld a,(v_kind)
        dec a
        jr nz,ds_any
        ld hl,SLOTS+PLSL*16
        ld a,(hl)
        dec a
        jr z,ds_any             ; lit already
        ld a,(SLOTS+PLSL*16+S_CAP)
        cp c
        jr nc,ds_got
ds_any: ld hl,SLOTS
        ld b,PLSL
        ld a,c
        or a
        jr nz,ds_l
        ld hl,SLOTS+NOCAP*16
        ld b,PLSL-NOCAP
ds_l:   ld a,(hl)
        or a
        jr nz,ds_n
        ld d,h
        ld a,l
        add a,S_CAP
        ld e,a
        ld a,(de)
        cp c
        jr nc,ds_got
ds_n:   ld de,16
        add hl,de
        djnz ds_l
        xor a                   ; no room: the figure keeps the original's look
        cp c
        ret z                   ; not even a slot without sprites
        ld (v_n),a
        ld c,a
        jr ds_any
ds_got: ld a,(hl)
        or a
        jr nz,ds_old            ; the player's slot, erased earlier
        push hl
        ld hl,V_LIT
        inc (hl)
        pop hl
ds_old: ld (v_slot),hl
        ; the sea: does any cell the sprites touch have its ink and paper alike?
        push hl
        call sea
        ld (v_cut),a
        pop hl
        ; the same picture as the slot shows, uncut both times: its patterns stay
        ld d,h
        ld a,(v_cut)
        or a
        jr nz,du_up
        ld a,l
        add a,S_CUT
        ld e,a
        ld a,(de)
        or a
        jr nz,du_up
        ld a,l
        inc a
        ld e,a                  ; S_SHOWN
        ld a,(de)
        ld b,a
        ld a,(v_n)
        cp b
        jr nz,du_up
        ld a,l
        add a,S_KEY+2
        ld e,a
        ld a,(de)
        ld b,a
        ld a,(v_num)
        cp b
        jr nz,du_up
        inc e
        ld a,(de)
        ld b,a
        ld a,(v_mir)
        cp b
        jr nz,du_up
        call slotset
        xor a
        jr attrs
du_up:  call slotset
        call upload
        ld a,1

; the sprites' attributes, all at once. A = 1: with the patterns in NEWPAT (the old ones are then free)
attrs:  ld (v_tile),a
        ld a,(v_col)            ; x = column * 8 - 1 + 32
        add a,a
        add a,a
        ld l,a
        ld h,0
        add hl,hl
        ld de,31
        add hl,de
        ld (v_x),hl
        ld hl,(v_slot)
        ld d,h
        ld a,l
        add a,S_BASE
        ld e,a
        ld a,(de)
        ld c,a                  ; C = sprite
        ld a,(v_n)
        ld b,a
        or a
        jp z,at_rest
        ld hl,(v_rec)
        ld de,5
        add hl,de
        ex de,hl                ; DE = the tiles' places
        ld hl,NEWPAT
at_l:   push bc
        push hl
        ld a,c
        nextreg 0x34,a
        ld b,(hl)               ; the new pattern
        ld h,SPRPAT/256
        ld a,c
        add a,SPRPAT%256
        ld l,a
        ld a,(v_tile)
        or a
        jr z,at_same
        ld a,(hl)
        cp 128
        jr nc,at_nop
        push hl
        add a,PATUSED%256       ; the pattern it showed is free
        ld l,a
        ld h,PATUSED/256
        ld (hl),0
        pop hl
at_nop: ld (hl),b
at_same: ld a,(hl)
        ld (v_pat),a
        ld a,(de)
        and 0xF0                ; 16 * row
        ld hl,v_line
        add a,(hl)
        ld b,0
        jr nc,at_y1
        inc b
at_y1:  add a,31                ; line - 1 + 32
        jr nc,at_y2
        inc b
at_y2:  nextreg 0x36,a
        ld (v_y),a
        ld c,b                  ; C = the high bit of y: below the picture
        ld a,(de)
        inc de
        push de
        swapnib
        and 0xF0
        ld e,a
        ld d,0
        ld hl,(v_x)
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,(v_pal)
        or h
        nextreg 0x37,a
        pop de
        ld a,(v_pat)
        ld b,a
        and 1
        rrca
        rrca                    ; N6
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        ld a,c
        or a
        jr nz,at_off
        ld a,(v_y)
        cp 224
        jr nc,at_off
        ld a,b
        srl a
        or 0xC0                 ; shown, fifth byte on
        jr at_v
at_off: xor a
at_v:   nextreg 0x38,a
        pop hl
        inc l
        pop bc
        inc c
        dec b
        jp nz,at_l
at_rest:                        ; the sprites the old picture had more
        ld hl,(v_slot)
        inc l
        ld a,(hl)               ; shown before
        ld b,a
        ld a,(v_n)
        ld (hl),a
        ld d,a
        ld a,b
        sub d
        ret c
        ret z
        ld b,a
        jp hidesp

; the slot takes the new key
slotset: ld hl,(v_slot)
        ld (hl),1
        inc l
        inc l
        ex de,hl
        ld hl,v_col
        ld bc,5                 ; not-address: column, line, number, mirrored, kind
        ldir
        ld a,(v_cut)
        ld (de),a
        inc e
        inc e
        inc e
        ld a,(SITE_LOCAL_PLOT_WIDTH)
        ld (de),a
        inc e
        ld a,(SITE_LOCAL_PLOT_ROWS)
        ld (de),a
        ret

; hide B sprites from C on, their patterns free
hidesp: ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        ld h,SPRPAT/256
        add a,SPRPAT%256
        ld l,a
        ld a,(hl)
        ld (hl),0xFF
        cp 128
        jr nc,hs_n
        ld h,PATUSED/256
        add a,PATUSED%256
        ld l,a
        ld (hl),0
hs_n:   inc c
        djnz hidesp
        ret

; slot HL: its sprites hidden (HL kept)
hide:   push hl
        inc l
        ld b,(hl)
        ld (hl),0
        ld a,l
        add a,S_BASE-1
        ld l,a
        ld c,(hl)
        ld a,b
        or a
        call nz,hidesp
        pop hl
        ret
; slot HL: free (its sprites are hidden). A lost
free:   ld (hl),0
        push hl
        ld hl,V_LIT
        dec (hl)
        pop hl
        ret

; the pass: figures erased and not drawn again are gone
flush:  ld hl,0
        ld (v_last),hl
        ld hl,SLOTS
        ld b,NSL
fl_l:   ld a,(hl)
        cp 2
        jr nz,fl_n
        push bc
        call hide
        call free
        pop bc
fl_n:   ld de,16
        add hl,de
        djnz fl_l
        ret

; does this machine slow video memory down? 256 bytes copied onto themselves in the first picture lines at the game's
; speed: 24 lines without contention, over 30 with it. Once, at the first room (no interrupt falls in these lines).
probe:  ld bc,0
pb_w:   push bc
        call linex
        pop bc
        inc bc
        bit 6,b
        ret nz                  ; no line counter
        ld a,h
        or a
        jr nz,pb_w
        ld a,l
        cp 100
        jr nc,pb_w
        push hl
        nextreg 0x07,0          ; speed: inside the hook: the copy is timed at 3.5 MHz
        ld hl,HW_ATTR
        ld d,h
        ld e,l
        ld bc,256
        ldir
        nextreg 0x07,3
        call linex
        pop de
        or a
        sbc hl,de
        ld a,l
        cp 28
        ld a,1
        jr c,pb_s
        inc a
pb_s:   ld (V_CONT),a
        ret

clearall: ld hl,SLOTS
        ld b,NSL
        xor a
        ld (V_LIT),a
        ld de,16
ca_l:   ld (hl),a
        inc l
        ld (hl),a
        dec l
        add hl,de
        djnz ca_l
        ld h,a
        ld l,a
        ld (v_last),hl
        ld bc,0x8000            ; not-address: a count, B = 128 sprites from C = 0
        call hidesp
        ret

; the plotter writes a tile or clears a box (x, line, rows, width in its variables): a lit figure under it keeps its key
; (the game may still erase it) and loses its sprites; the clear of a figure's own box drops it whole
taint:  call deathclr
        ld a,(SITE_LOCAL_PLOT_X)
        rrca
        rrca
        rrca
        and 31
        ld (v_col),a
        ld a,(SITE_LOCAL_PLOT_LINE)
        ld (v_line),a
        ld hl,SLOTS
        ld b,NSL
ta_l:   ld a,(hl)
        or a
        jr z,ta_n
        push hl
        ld d,h
        ld a,(v_keep)
        or a
        jr z,ta_any
        ld a,l
        add a,S_KIND
        ld e,a
        ld a,(de)
        dec a                   ; the player's is kind 1
        jp nz,ta_x
ta_any: ld e,l
        inc e
        inc e
        ld a,(de)               ; its column
        ld c,a
        ld a,(v_col)
        cp c
        jr nz,ta_box
        inc e
        ld a,(de)
        dec e
        ld c,a
        ld a,(v_line)
        cp c
        jr nz,ta_box
        ld a,(SITE_LOCAL_PLOTTER_MODE-1)
        cp 0x3E                 ; not-address: LD A,n: the clearing store
        jr nz,ta_box
        push bc
        call hide
        call free
        pop bc
        jr ta_x
ta_box: ld a,(de)               ; its column C, width: apart when col >= C + W or C >= col + w
        ld c,a
        ld a,e
        add a,S_W-S_KEY
        ld l,a
        ld a,c
        add a,(hl)
        ld h,a
        ld a,(v_col)
        cp h
        jr nc,ta_x
        ld h,a
        ld a,(SITE_LOCAL_PLOT_WIDTH)
        add a,h
        ld h,a
        ld a,c
        cp h
        jr nc,ta_x
        inc e
        ld a,(de)               ; the lines the same
        ld c,a
        ld a,e
        add a,S_H-S_KEY-1
        ld l,a
        ld h,d
        ld a,c
        add a,(hl)
        ld h,a
        ld a,(v_line)
        cp h
        jr nc,ta_x
        ld h,a
        ld a,(SITE_LOCAL_PLOT_ROWS)
        add a,h
        ld h,a
        ld a,c
        cp h
        jr nc,ta_x
        pop hl
        push hl
        push bc
        call hide
        pop bc
ta_x:   pop hl
ta_n:   ld de,16
        add hl,de
        dec b
        jp nz,ta_l
        ret

; v_keep: is this the box clear of the death (LD A,0 stored, 0x6C15 called from the death at 0x6CEB)? The stack holds the
; return into taint's caller, HL, DE, BC, AF, the return into 0x6C15 and that routine's own return.
deathclr: xor a
        ld (v_keep),a
        ld a,(CONF+2)
        or a
        ret nz                  ; the original's look was asked for
        ld a,(SITE_LOCAL_PLOTTER_MODE-1)
        cp 0x3E                 ; not-address: LD A,n: the clearing store
        ret nz
        ld hl,14                ; this routine's own return is on top
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld bc,SITE_LOCAL_DEATH_CLEAR_RET
        sbc hl,bc               ; carry is clear after CP
        ret nz
neg_keep:
        ld a,1
        ld (v_keep),a
        ret

; one step of the helmet's fall: its sprites in Brian's slot, at the place the plain store is about to draw it
hat:    ld a,(CONF+2)
        or a
        ret nz
        ld a,(SITE_LOCAL_PLOT_ID)
        ld (v_num),a
        cp 9
        ret nc
        add a,HAT0
        ld l,a
        ld h,0
        add hl,hl
        ld de,DIR
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_rec),hl
        or h
        ret z
        inc hl
        ld a,(hl)
        ld (v_n),a
        ld a,(SITE_LOCAL_PLOT_X)
        rrca
        rrca
        rrca
        and 31
        ld (v_col),a
        ld a,(SITE_LOCAL_PLOT_LINE)
        ld (v_line),a
        xor a
        ld (v_mir),a
        inc a
        ld (v_kind),a
        ld a,(CONF)
        swapnib
        and 0xF0
        ld (v_pal),a
neg_hat:
        ld hl,SLOTS+PLSL*16
        ld (v_slot),hl
        ld a,(hl)
        or a
        jr nz,ht_1
        ld hl,V_LIT
        inc (hl)
ht_1:   call sea
        ld (v_cut),a
        call slotset
        call upload
        ld a,1
        jp attrs

; A = 1 when a cell under the sprites (the picture and a pixel round it) has its ink and paper alike and not black: the
; sea, where the original shows nothing of a figure
sea:    ld a,(v_n)
        or a
        ret z
        ld a,(v_line)
        call cellrow            ; A = first cell row (of line - 1), HL = its first cell
        ld c,a
        ld a,(SITE_LOCAL_PLOT_ROWS)
        ld b,a
        ld a,(v_line)
        add a,b
        rrca
        rrca
        rrca
        and 31
        cp 24
        jr c,se_r
        ld a,23
se_r:   sub c
        inc a
        ld b,a                  ; rows of cells
        ld a,(v_col)
        dec a
        ld c,a                  ; first column (255 = one off the left)
        ld a,(SITE_LOCAL_PLOT_WIDTH)
        add a,2
        ld d,a
        ld a,c
        inc a
        jr nz,se_c
        ld c,0
        dec d
se_c:   ld a,c
        add a,d
        sub 33
        jr c,se_w
        ld e,a                  ; past the right edge by A + 1
        inc e
        ld a,d
        sub e
        ld d,a
se_w:   ld a,l
        add a,c
        ld l,a                  ; D cells a row, B rows, HL = the first
se_l:   push hl
        ld e,d
se_x:   ld a,(hl)
        ld c,a
        rrca
        rrca
        rrca
        xor c
        and 7
        jr nz,se_n
        ld a,c
        and 7
        jr nz,se_hit
se_n:   inc l
        dec e
        jr nz,se_x
        pop hl
        ld a,32
        add hl,a
        djnz se_l
        xor a
        ret
se_hit: pop hl
        ld a,1
        ret
; A = a picture line + 1 (0: none above) -> A = the cell row of line A - 1, HL = that row's first cell
cellrow: or a
        jr z,cr_0
        dec a
cr_0:   rrca
        rrca
        rrca
        and 31
        ld l,a
        ld h,0
        ld c,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,HW_ATTR/256
        add a,h
        ld h,a
        ld a,c
        ret

; the patterns of the new picture into free hardware patterns, their numbers into NEWPAT
upload: ld a,(v_n)
        or a
        ret z
        ld b,a
        ld hl,(v_rec)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = its first pattern
        inc hl
        inc hl
        ld (v_x),hl             ; the tiles' places
        ld hl,NEWPAT
up_l:   push bc
        push hl
        ld hl,v_rover
        ld c,(hl)
        ld h,PATUSED/256
up_f:   inc c                   ; the next free pattern (at most 120 sprites hold one, so there is one)
        res 7,c
        ld a,c
        add a,PATUSED%256
        ld l,a
        ld a,(hl)
        or a
        jr nz,up_f
        inc (hl)
        ld a,c
        ld (v_rover),a
        pop hl
        ld (hl),a
        inc l
        push hl
        push de
        srl a
        jr nc,up_s
        or 0x80
up_s:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e                  ; page PATPG + n / 64, address slot 6 + (n AND 63) * 128
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,0xC0
        ld h,a
        ld a,e
        ld b,6
        push de
up_p:   srl d
        rra
        djnz up_p
        pop de
        add a,PATPG
        nextreg 0x56,a
        ld a,(v_cut)
        or a
        jr nz,up_cut
        ld bc,0x805B            ; not-address: 128 bytes to the pattern port
        otir
        jr up_n
up_cut: call cutpat
up_n:   nextreg 0x56,G6
        ld hl,(v_x)
        inc hl
        ld (v_x),hl
        pop de
        inc de
        pop hl
        pop bc
        djnz up_l
        ret

; one pattern at HL with the sea's cells left out: each pattern line ANDed with the mask of its three cells
cutpat: push hl
        ld hl,(v_x)
        ld a,(hl)
        ld e,a                  ; the tile's place
        and 0x0F
        add a,a
        ld b,a
        ld a,(v_col)
        add a,b
        dec a
        ld (v_tile),a           ; its first cell's column (the pixel left of the picture)
        ld a,e
        and 0xF0
        ld b,a
        ld a,(v_line)
        add a,b
        ld (v_y),a              ; its first line + 1
        pop hl
        ld b,16
        ld c,0xFF               ; the cell row the mask is of
cu_l:   push bc
        push hl
        ld a,(v_y)
        ld b,c
        call cellrow
        cp b
        pop de
        jr z,cu_go              ; the same cells as the line above
        push de
        push af
        ld b,3
        ld a,(v_tile)
        ld e,a
        ld d,0                  ; the three cells' flags
        pop af
        push af
        cp 24
        jr nc,cu_m
cu_f:   ld a,e
        cp 32
        ccf
        jr c,cu_o
        push hl
        add a,l
        ld l,a
        ld a,(hl)
        pop hl
        ld c,a
        rrca
        rrca
        rrca
        xor c
        and 7
        jr nz,cu_c              ; carry 0 after AND
        ld a,c
        and 7
        jr z,cu_c
        scf
        jr cu_o
cu_c:   or a
cu_o:   rl d
        inc e
        djnz cu_f
cu_m:   ld a,d
        and 7
        add a,a
        add a,a
        add a,a
        ld (v_pat),a            ; its line of MASKS
        pop af
        pop de
        pop bc
        ld c,a
        push bc
cu_go:  ld hl,MASKS
        ld a,(v_pat)
        add a,l
        ld l,a
        ld b,8
cu_b:   ld a,(de)
        and (hl)
neg_cut:
        out (0x5B),a
        inc de
        inc l
        djnz cu_b
        ex de,hl
        ld a,(v_y)
        inc a
        ld (v_y),a
        pop bc
        djnz cu_l
        ret
page_end:

; ==== start-up, called once by the stub ========================================================================
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld b,0
st_c:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz st_c
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jp p,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, higher number in front, not over the border
        ; the build's option bytes: what a pattern's codes 2 (outline) and 3 (closed gap) become
        ld de,0                 ; E = the code 2 becomes, D = the code 3 becomes
        ld a,(opts+3)           ; the original's see-through look: neither is drawn
        or a
        jr nz,st_map
        ld a,(opts)
        ld e,a
        ld a,(opts+1)
        ld d,a
        cp 3
        jr nz,st_map
        ld a,e
        cp 2
        ret z
; an option: every pattern byte through a table of what its two codes become, at 28 MHz (about a sixth of a second)
st_map: ld bc,HW_PORT_NEXT_REG_SELECT   ; the stub's own page at slot 5 and its speed are put back
        ld a,0x55
        out (c),a
        inc b
        in a,(c)
        push af
        dec b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
        ld hl,LUT
st_l:   ld a,l
        call st_one
        ld c,a
        ld a,l
        swapnib
        call st_one
        swapnib
        or c
        ld (hl),a
        inc l
        jr nz,st_l
        ld d,h
        ld a,(opts+2)           ; pattern pages
        ld b,a
        ld a,PATPG
st_p:   nextreg 0x55,a
        push af
        push bc
        ld hl,0xA000            ; not-address: MMU slot 5
st_b:   ld b,64
st_4:   DUP 4
        ld e,(hl)
        ld a,(de)
        ld (hl),a
        inc hl
        EDUP
        djnz st_4
        ld a,h
        cp 0xC0                 ; not-address: the end of slot 5
        jr nz,st_b
        pop bc
        pop af
        inc a
        djnz st_p
        pop af
        nextreg 0x07,a
        pop af
        nextreg 0x55,a
        ret
; the code in A's low half -> what it becomes, A's high half 0
st_one: and 0x0F
        cp 2
        jr z,st_2
        cp 3
        ret nz
        ld a,d
        ret
st_2:   ld a,e
        ret
LUT     EQU 0xDE00              ; not-address: 256 bytes of the stub's bank past the set-up code
opts:   db 2,3,0,0              ; the build writes them: outline code, gap code, pattern pages, 1 = see-through
colours:                        ; the build appends the 256 palette bytes
setup_end:

        SAVEBIN "bb_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "bb_page.bin",page_start,page_end-page_start
        SAVEBIN "bb_setup.bin",setup,setup_end-setup

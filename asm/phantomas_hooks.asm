; Phantomas (Dinamic, 48K) - every moving figure as hardware sprites (games/phantomas.md).
; Every game address is a SITE_* name (docs/sites/phantomas.json); hardware values are HW_* names.
; The game XORs its figures on the screen with one plotter (a second one draws the arrows of one room) and takes a figure
; off by drawing it again. Both plotters still run, so the picture the game reads (floor, walls, switches, hits) stays its
; own; a sprite lies exactly over each figure. The patch:
; - e_plot (the plotter): a draw of a figure already in the list takes it out, any other puts it in. An erased figure's
;   sprite stays until the draw that follows moves it (the calls listed in later), so it does not blink; it moves while the
;   beam is off its old and new lines. Then the plotter's body runs at 28 MHz and the hook waits until the original's time is over;
; - e_arrow: the same for the arrows' plotter;
; - e_box (the painter of a figure's colour box): the box goes to a shadow of the colours, not to the screen, so the scenery
;   keeps its colours. The game's logic reads the colours (bright: deadly or free) in e_rd0-2 and e_rdhl: they read the shadow;
; - e_attr, e_cycle, e_print, e_fill, e_walls, e_sign, e_switch, e_item: the game's own colour changes go to the shadow too;
; - e_wipe (the emptier of the window begins: room change, scene, game over, menu): the figures' colours go to the screen and the
;   sprites go off, before the first line is cleared. What stands there then is the original's own picture, which the game wipes;
; - e_over (game over begins): the shadow's colours are not the window's any more;
; - e_pass (once a pass): an erased figure that no draw followed goes.
; Entries in the alt ROM image; the work, the lists, the shadow and a stack in a page of its own at slot 0. That page holds
; the ROM's interrupt code as well (0x0000-0x03B7), so interrupts may stay on while it is there.

        DEVICE ZXSPECTRUMNEXT

ORGROM  EQU 0x386E      ; not-address: the free block of the 48K ROM
PG      EQU 25          ; not-address: the hooks' page (slot 0)
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
PGORG   EQU 0x03B8      ; not-address: the code in that page
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
WIN     EQU 0x2000      ; not-address: slot 1, where a page of pictures is mapped
; in the page (made by the build)
HEADS   EQU 0x0E00      ; not-address: 256 chain heads by hash
RECS    EQU 0x0F00      ; not-address: the picture records, 11 bytes each, from number 1
SHADOW  EQU 0x1800      ; not-address: the shadow of 0x5800-0x5AFF: the same address with bit 14 off
TIMES   EQU 0x1B00      ; not-address: 16 bytes a size: the plotter's time by x AND 7, 1/16 lines
VARS    EQU 0x1C00      ; not-address
STACK   EQU 0x1F80      ; not-address: down from here
; a picture's record
R_GLO   EQU 0           ; its graphic, low and high; its size: height * 16 + width in cells
R_GHI   EQU 1
R_SIZE  EQU 2
R_PAGE  EQU 3           ; its patterns: page, first pattern in it
R_OFF   EQU 4
R_TILES EQU 5           ; rows * 16 + columns of sprites; 0: no figure, left on the screen
R_DX    EQU 6           ; from the graphic's corner to the first sprite's, signed
R_DY    EQU 7
R_COL   EQU 8           ; bits 0-3 its colour, 0: the one the game gives with the draw; bit 7: the player
R_TIME  EQU 9           ; its row of TIMES * 16
R_NEXT  EQU 10
RECLEN  EQU 11
; the places: 8 of 16 bytes. The last is the player's: the highest sprites, in front
PLACES  EQU VARS + 0x80
P_STATE EQU 0           ; 0 free, 1 on, 2 erased, its sprite still there
P_KEY   EQU 1           ; x, y, graphic, size: 5 bytes
P_SET   EQU 6           ; the set of 8 patterns on show: 0 or 1
P_IMG   EQU 7           ; the pictures in the two sets
P_COL   EQU 9
P_TOP   EQU 10          ; screen lines the sprites cover: first, last + 1
P_END   EQU 11
P_PLAY  EQU 12
NPLACE  EQU 8

HLIB_V_PACE EQU VARS            ; 26 bytes
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
HLIB_V_R EQU VARS + 0x1C        ; 3
V_SP    EQU VARS + 0x20         ; 2: the game's stack
V_SPD   EQU VARS + 0x22         ; the caller's CPU speed
V_KEY   EQU VARS + 0x24         ; 5: x, y, graphic, size of the draw
V_LATER EQU VARS + 0x29         ; 1: an erased figure waits for the draw that follows
V_KNOWN EQU VARS + 0x2A         ; 1: the picture is in the table
V_TGT   EQU VARS + 0x2C         ; 2: the plotter's time
V_NUM   EQU VARS + 0x2E         ; the picture's number
V_WAIT  EQU VARS + 0x2F         ; not 0: an erased figure waits
V_FRESH EQU VARS + 0x30         ; 1: the window was or is being emptied, the shadow is taken new from the screen
V_LOST  EQU VARS + 0x31         ; figures that found no place, pictures not in the table
V_RB    EQU VARS + 0x32         ; e_box: R, A, rows and columns
V_AB    EQU VARS + 0x33
V_RC    EQU VARS + 0x34         ; 2
V_COL   EQU VARS + 0x36
V_A     EQU VARS + 0x37
V_LO    EQU VARS + 0x38         ; lines the beam must be off: first, last + 1
V_HI    EQU VARS + 0x39
V_N     EQU VARS + 0x3A
V_X     EQU VARS + 0x3C         ; 2
V_DR    EQU VARS + 0x3E         ; the delta of R p_attr leaves with
V_CAL   EQU VARS + 0x4C         ; draws still to be timed at the game's own speed (the build starts with CALS)
V_REAL  EQU VARS + 0x4E         ; 2: lines they took
V_PLAIN EQU VARS + 0x50         ; 2: lines the table says, 1/16
V_F     EQU VARS + 0x52         ; this machine's time for a draw against the table's, 128 = the same
V_T0    EQU VARS + 0x54         ; 2: the line a timed draw began on
V_LINE  EQU VARS + 0x56         ; option bytes: pages on to the pictures without outline (0: with it),
V_SEE   EQU VARS + 0x57         ; and on to those the scenery shows through (0: solid)
REC     EQU VARS + 0x40         ; 11: the record of the picture drawn

; R as the original leaves it: deltas mod 128, measured by the verifier
D_PLOT  EQU 0           ; not-address
D_BACK  EQU 92           ; not-address
D_PASS  EQU 111           ; not-address
D_WIPE  EQU 108           ; not-address
D_ATTR  EQU 116           ; not-address
D_CYCLE EQU 39           ; not-address
D_PRINT EQU 109           ; not-address
D_FILL  EQU 107           ; not-address
D_WALLS EQU 109           ; not-address
D_ARROW EQU 0           ; not-address
D_ABACK EQU 90           ; not-address
D_BOX   EQU 3           ; not-address
D_RD    EQU 112           ; not-address
D_RDHL  EQU 112           ; not-address
D_SIGN  EQU 114         ; not-address
D_SWITCH EQU 113        ; not-address
D_ITEM  EQU 115         ; not-address
D_OVER  EQU 116         ; not-address
; the original's times in 1/16 lines, less what the hook spends outside its window
T_TIMED EQU 64          ; not-address: a timed draw against the table: the hook's own way in and out and the box painter
T_SMALL EQU 75          ; not-address: a pass's small hooks (the colour reads, this one), made up for by the next draw
T_ATTR  EQU 1475        ; not-address
T_WIPE  EQU 160         ; not-address: what e_wipe takes, made up for by the next draw
T_CYCLE EQU 3570        ; not-address

        INCLUDE "lib/hlib_speed.asm"

; ---- entries, in the alt ROM ----
        ORG ORGROM
        MACRO PAGE_IN
        nextreg HW_NR_MMU0,PG
        ENDM
        MACRO PAGE_OUT
        nextreg HW_NR_MMU0,ROMPG
        ENDM
; R moved on by delta (bits 0-6; bit 7 is never set in this game). A, F lost
        MACRO RSTEP delta
        ld a,r
        add a,delta
        and 0x7F
        ld r,a
        ENDM

e_plot: ld (SITE_LOCAL_PLOT_MODE),a     ; the plotter's second instruction; its first, the DI, stands where it was
        PAGE_IN
        jp p_plot
x_body: PAGE_OUT
        jp SITE_LOCAL_PLOT_BODY
x_back: PAGE_IN                         ; the plotter's end; its EI is a NOP
        jp p_back
x_out:  PAGE_OUT
        ei
        ret
x_ret:  PAGE_OUT
        ret

e_arrow:
        PAGE_IN
        jp p_arrow
x_abody:
        PAGE_OUT
        jp SITE_LOCAL_ARROW_BODY
x_aback:
        PAGE_IN
        jp p_aback

e_box:  PAGE_IN
        jp p_box

; the power is gone: the game paints the whole window, in turns and at last yellow, with its own code: the shadow is old from here on
e_over: push af
        PAGE_IN
        ld a,1
        ld (V_FRESH),a
        PAGE_OUT
        RSTEP D_OVER
        pop af
        ld b,0x30
        ld a,7
        jp SITE_LOCAL_OVER_ON

e_pass: ld ix,SITE_LOCAL_CONTROLS
        PAGE_IN
        jp p_pass
x_pass: PAGE_OUT
        jp SITE_LOCAL_PASS_ON

hide_sprites:
e_wipe: PAGE_IN
        jp p_wipe
x_wipe: PAGE_OUT
        jp SITE_LOCAL_WIPE_THIRD

e_attr: PAGE_IN
        jp p_attr
e_cycle:
        PAGE_IN
        jp p_cycle
x_attr: PAGE_OUT
        ld a,(SITE_LOCAL_OBJECT_COUNT)
        ret

e_print:
        ld hl,(SITE_LOCAL_PLOT_GRAPHIC)
        PAGE_IN
        jp p_print
x_print:
        PAGE_OUT
        jp SITE_LOCAL_PRINT_ON

e_fill: ex af,af'
        ld a,c
        ex af,af'
        PAGE_IN
        jp p_fill
x_fill: PAGE_OUT
        jp SITE_LOCAL_FILL_ON

e_walls:
        sbc hl,de
        PAGE_IN
        jp p_walls
x_walls:
        PAGE_OUT
        ld b,0x40
        jp SITE_LOCAL_WALLS_ON          ; the head of its loop

; the door sign's four cells: A
e_sign: ld hl,SITE_LOCAL_SIGN_CELLS
        PAGE_IN
        ld (SHADOW + (SITE_LOCAL_SIGN_CELLS & 0x3FF)),a
        ld (SHADOW + (SITE_LOCAL_SIGN_CELLS & 0x3FF) + 1),a
        ld (SHADOW + (SITE_LOCAL_SIGN_CELLS & 0x3FF) + 32),a
        ld (SHADOW + (SITE_LOCAL_SIGN_CELLS & 0x3FF) + 33),a
        PAGE_OUT
        push af
        RSTEP D_SIGN
        pop af
        jp SITE_LOCAL_SIGN_ON

; a wall switch pressed: its cell yellow
e_switch:
        ld (hl),6
        PAGE_IN
        res 6,h
        ld (hl),6
        set 6,h
        PAGE_OUT
        push af
        RSTEP D_SWITCH
        pop af
        pop hl
        jp SITE_LOCAL_SWITCH_ON

; a thing on the wall: its next colour
e_item: and 7
        add a,0x40
        ld (hl),a
        PAGE_IN
        res 6,h
        ld (hl),a
        PAGE_OUT
        push af
        RSTEP D_ITEM
        pop af
        pop hl
        jp SITE_LOCAL_ITEM_ON

; the logic's reads of the colours
e_rd0:  PAGE_IN
        push ix
        ex (sp),hl
        res 6,h
        nop                             ; as many instructions as the others (R)
        jr x_rd
e_rd1:  PAGE_IN
        push ix
        ex (sp),hl
        res 6,h
        inc hl
        jr x_rd
e_rd2:  PAGE_IN
        push ix
        ex (sp),hl
        res 6,h
        inc hl
        inc hl
x_rd:   ld l,(hl)
        PAGE_OUT
        RSTEP D_RD
        ld a,l
        pop hl
        ret
e_rdhl: PAGE_IN                         ; LD A,(HL) / AND 0x40
        res 6,h
        ld a,(hl)
        set 6,h
        PAGE_OUT
        push bc
        ld b,a
        RSTEP D_RDHL
        ld a,b
        pop bc
        and 0x40
        ret
rom_end:

; ---- the work, in its page at slot 0 ----
        ORG PGORG
page_start:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- a draw by the figure plotter. Its body loads every register it uses but IX, IY and the other AF
p_plot: ld (V_SP),sp
        ld sp,STACK
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        push ix
        call hlib_pace_open
        ld hl,(SITE_LOCAL_PLOT_X)
        ld (V_KEY),hl
        ld hl,(SITE_LOCAL_PLOT_GRAPHIC)
        ld (V_KEY + 2),hl
        ld a,(SITE_LOCAL_PLOT_HEIGHT)
        swapnib
        ld b,a
        ld a,(SITE_LOCAL_PLOT_WIDTH)
        or b
        ld (V_KEY + 4),a
        ld a,(SITE_LOCAL_PLOT_COLOUR)
        ld c,a
        and 7
        bit 6,c
        jr z,.dark
        or 8
.dark:  ld (V_COL),a
        call h_later
        call h_find
        call h_figure
        pop ix
        ld sp,(V_SP)
        ld hl,x_back
        push hl
        ld a,(V_CAL)
        or a
        jr nz,.time
        ld a,(V_KNOWN)
        or a
        jr nz,.known
        HLIB_SPEED_OUT_A V_SPD          ; a picture of unknown time: the body at the game's own speed
        jr .known
.time:  call hlib_line                  ; the first draws: timed
        ld (V_T0),hl
        HLIB_SPEED_OUT_A V_SPD
.known: ld a,D_PLOT
        call hlib_r_set
        HLIB_R_OUT
        jp x_body

p_back: ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        call h_time
        ld a,D_BACK
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_out

; wait until the original's draw would have ended
h_time: ld a,(V_KNOWN)
        or a
        ret z
        ld a,(V_CAL)
        or a
        jr nz,h_cal
        ld de,(V_TGT)                   ; the table's time x V_F / 128
        ld a,(V_F)
        ld h,a
        ld l,d
        ld d,a
        mul d,e
        ex de,hl
        mul d,e
        ld a,h
        add de,a
        ld a,l
        add a,a
        ex de,hl
        adc hl,hl
        ld a,(V_SPD)
        jp hlib_pace_wait

; a memory's contention is the machine's own: the first draws run at the game's speed between two looks at the beam, and what they
; took against the table is the measure of all later ones
h_cal:  dec a
        ld (V_CAL),a
        call hlib_line
        ld de,(V_T0)
        or a
        sbc hl,de
        jr nc,.same
        ld de,HLIB_PACE_NL
        add hl,de
.same:  ld de,(V_REAL)
        add hl,de
        ld (V_REAL),hl
        ld hl,(V_TGT)
        ld de,(V_PLAIN)
        add hl,de
        add hl,T_TIMED
        ld (V_PLAIN),hl
        ld a,(V_CAL)
        or a
        ret nz
        ld b,3                          ; V_F = 128 x 16 x lines / sixteenths = 2048 x lines / sixteenths: 256 x lines / (sixteenths / 8)
.d:     srl h
        rr l
        djnz .d
        ex de,hl                        ; DE = what the table says, 1/2 lines
        ld hl,(V_REAL)
        xor a
        ld b,8                          ; lines x 256 / DE, the lines being less than DE
.b:     add hl,hl
        rla                             ; 8 bits of quotient
        push hl
        sbc hl,de
        jr c,.no
        inc sp
        inc sp
        inc a
        jr .n
.no:    pop hl
.n:     djnz .b
        ld (V_F),a
        ret

; ---- the arrows: A = x, B = y, both kept, HL too; no colours, a hit is read from the screen
p_arrow:
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_R_IN
        ld (V_KEY),a
        ld c,a
        ld a,b
        ld (V_KEY + 1),a
        ld hl,SITE_LOCAL_GFX_ARROW
        ld (V_KEY + 2),hl
        ld a,0x12
        ld (V_KEY + 4),a
        ld a,c
        cp SITE_LOCAL_ARROW_END         ; there it is not drawn again
        sbc a,a
        and 1
        ld (V_LATER),a
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        call h_find
        call h_figure
        ld a,D_ARROW
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        push hl                         ; the body leaves by the original's RET: what it pops is laid out here
        ld hl,x_aback
        ex (sp),hl
        push af
        push hl
        ld c,a
        HLIB_R_OUT
        jp x_abody
p_aback:
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        call h_time
        ld a,D_ABACK
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_ret

; ---- may this erased figure wait for a draw? By the caller; the player's by the caller of his draw
h_later:
        xor a
        ld (V_LATER),a
        ld hl,(V_SP)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,later
        call .in
        pop hl
        ret nz
        ld a,d
        cp SITE_LOCAL_PLAYER_BACK >> 8
        jr nz,.yes
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,never
        call .in
        ret z
.yes:   ld a,1
        ld (V_LATER),a
        ret
.in:    ld a,(hl)                       ; Z: DE is in the list at HL
        inc hl
        ld c,(hl)
        inc hl
        or c
        jr z,.not
        dec hl
        dec hl
        ld a,(hl)
        inc hl
        inc hl
        cp e
        jr nz,.in
        ld a,c
        cp d
        jr nz,.in
        ret
.not:   inc a
        ret
later:  dw SITE_LOCAL_PLAYER_BACK, SITE_LOCAL_OBJECT_ERASE_BACK, SITE_LOCAL_ROCKET_BACK, SITE_LOCAL_FLAME_BACK
        dw SITE_LOCAL_HELI_BACK, SITE_LOCAL_ROTOR_BACK, SITE_LOCAL_TAIL_BACK, SITE_LOCAL_BALL_BACK
        dw SITE_LOCAL_RIDER_BACK_RIGHT, SITE_LOCAL_RIDER_BACK_LEFT, 0
never:  dw SITE_LOCAL_STILL_EARTH, SITE_LOCAL_STILL_MOON, SITE_LOCAL_STILL_HELI, SITE_LOCAL_STILL_GROUND, 0

; ---- the picture's record: V_REC, V_NUM, V_TGT
h_find: ld a,(V_KEY + 2)
        rrca
        rrca
        rrca
        ld hl,V_KEY + 3
        add a,(hl)
        ld l,a
        ld h,HEADS >> 8
        ld a,(hl)
.l:     or a
        jr z,.none
        ld (V_NUM),a
        ld d,a
        ld e,RECLEN
        mul d,e
        ld hl,RECS - RECLEN
        add hl,de
        push hl
        ld de,V_KEY + 2
        ld b,3
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc hl
        inc de
        djnz .c
        pop hl
        ld de,REC
        ld bc,RECLEN
        ldir
        ld a,1
        ld (V_KNOWN),a
        ld a,(V_KEY)
        and 7
        add a,a
        ld hl,REC + R_TIME
        add a,(hl)
        ld l,a
        ld h,TIMES >> 8
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (V_TGT),hl
        ret
.no:    pop hl
        ld de,R_NEXT
        add hl,de
        ld a,(hl)
        jr .l
.none:  ld (V_KNOWN),a
        ld hl,V_LOST
        inc (hl)
        ret

; ---- the figure of V_KEY switched: on show already: off (or to wait); else shown
h_figure:
        ld a,(V_KNOWN)
        or a
        ret z
        ld a,(REC + R_TILES)
        or a
        ret z                           ; scenery drawn with the same plotter
        ld hl,PLACES
        ld b,NPLACE
.s:     ld a,(hl)
        dec a
        jr nz,.next
        push hl
        inc l
        ld de,V_KEY
        ld c,5
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc l
        inc e
        dec c
        jr nz,.c
        pop ix
        ld a,(ix + P_PLAY)
        or a
        call z,h_alone
        ld a,(V_LATER)
        or a
        jp z,h_hide
        ld (ix + P_STATE),2
        ld (V_WAIT),a
        ret
.no:    pop hl
.next:  ld a,l
        add a,16
        ld l,a
        djnz .s
; a draw: the place that waits for it, of the same size and kind; else those that wait go, and a free one is taken
        ld a,(REC + R_COL)
        and 0x80
        ld c,a
        ld ix,PLACES
        ld de,16
        ld b,NPLACE
.w:     ld a,(ix + P_STATE)
        cp 2
        jr nz,.w1
        ld a,(ix + P_PLAY)
        cp c
        jr nz,.w1
        ld a,(V_KEY + 4)
        cp (ix + P_KEY + 4)
        jp z,h_show
.w1:    add ix,de
        djnz .w
        push bc
        call h_gone
        pop bc
        ld ix,PLACES + (NPLACE - 1) * 16
        ld a,c
        or a
        jr z,.obj
        ld a,(ix + P_STATE)
        or a
        jp z,h_show
.obj:   ld ix,PLACES
        ld de,16
        ld b,NPLACE - 1
.f:     ld a,(ix + P_STATE)
        or a
        jp z,h_show
        add ix,de
        djnz .f
        ld hl,V_LOST
        inc (hl)
        ret

; ---- the figure of V_KEY / V_REC to the place at IX: patterns to the set not on show, then the sprites, the beam elsewhere
h_show: ld a,(ix + P_STATE)
        or a
        ld a,255
        ld c,0
        jr z,.free
        ld a,(ix + P_TOP)
        ld c,(ix + P_END)
.free:  ld (V_LO),a
        ld a,c
        ld (V_HI),a
        ld a,(V_NUM)
        ld c,a
        ld a,(ix + P_SET)
        cp 1
        ld b,a
        ld a,(ix + P_IMG)
        jr nz,.s0
        ld a,(ix + P_IMG + 1)
.s0:    cp c
        jr z,.ready                     ; the set on show holds it
        ld a,b
        xor 1
        ld (ix + P_SET),a
        ld b,a
        ld a,(ix + P_IMG)
        jr z,.s1
        ld a,(ix + P_IMG + 1)
.s1:    cp c
        call nz,h_load
.ready: ld a,(REC + R_COL)
        and 0x80
        ld (ix + P_PLAY),a
        ld a,(REC + R_COL)
        and 15
        jr nz,.col
        ld a,(V_COL)
.col:   swapnib
        ld (ix + P_COL),a
        push ix
        pop de
        inc e
        ld hl,V_KEY
        ld bc,5
        ldir
        ld a,(REC + R_DY)
        add a,175                       ; not-address: the plotter's y is counted from the bottom, as the ROM's
        sub (ix + P_KEY + 1)
        ld (ix + P_TOP),a
        ld b,a
        ld hl,V_LO
        cp (hl)
        jr nc,.lo
        ld (hl),a
.lo:    ld a,(REC + R_TILES)
        and 0xF0
        add a,b
        ld (ix + P_END),a
        ld hl,V_HI
        cp (hl)
        jr c,.hi
        ld (hl),a
.hi:    ld (ix + P_STATE),1
        ld l,(ix + P_KEY)               ; sprite x of the first column
        ld h,0
        ld a,(REC + R_DX)
        add a,32
        ld e,a
        ld d,0
        add hl,de
        ld (V_X),hl
        call h_first                    ; A = the place's first sprite, and the slot of its first pattern
        ld c,a
        bit 0,(ix + P_SET)
        jr z,.set
        add a,4                         ; eight patterns a set, two to a slot
.set:   or 0xC0
        ld d,a                          ; D = attribute 3: shown, 5 bytes, slot
        ld e,0x80                       ; E = attribute 4: 4 bits, the slot's first or second half
        call h_beam
        ld a,c
        nextreg 0x34,a
        ld a,(ix + P_TOP)
        add a,32
        ld b,a                          ; B = sprite y
        ld a,(REC + R_TILES)
        ld c,a                          ; C = rows, columns
        ld a,8
        ld (V_N),a
.row:   push bc
        ld hl,(V_X)
        ld a,c
        and 15
        ld c,a
.tile:  ld a,l
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,h
        or (ix + P_COL)
        nextreg 0x37,a
        ld a,e
        nextreg 0x39,a
        ld a,d
        nextreg 0x78,a                  ; and the next sprite
        ld a,e
        xor 0x40
        ld e,a
        bit 6,a
        jr nz,.half
        inc d
.half:  add hl,16
        ld a,(V_N)
        dec a
        ld (V_N),a
        dec c
        jr nz,.tile
        pop bc
        ld a,b
        add a,16
        ld b,a
        ld a,c
        sub 16
        ld c,a
        cp 16
        jr nc,.row
        ld a,(V_N)
        or a
        ret z
        ld b,a
.rest:  nextreg 0x78,0
        djnz .rest
        ret

; A = the first of the eight sprites of the place at IX
h_first:
        ld a,ixl
        and 0x70
        rrca
        ret

; ---- the patterns of the record in REC, number C, to set B of the place at IX
h_load: call h_first
        bit 0,b
        jr z,.set0
        add a,4
        ld (ix + P_IMG + 1),c
        jr .slot
.set0:  ld (ix + P_IMG),c
.slot:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_LINE)
        ld d,a
        ld a,(V_SEE)
        add a,d
        ld d,a
        ld a,(REC + R_PAGE)
        add a,d
        nextreg HW_NR_MMU0 + 1,a
        ld a,(REC + R_OFF)
        ld d,a
        ld e,128
        mul d,e
        add de,WIN
        ex de,hl
        ld a,(REC + R_TILES)
        ld d,a
        and 15
        ld e,a
        ld a,d
        swapnib
        and 15
        ld d,a
        mul d,e
        ld a,e
        ld c,SPORT
.t:     ld b,128
        otir
        dec a
        jr nz,.t
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; ---- the sprites of the place at IX off, the place free
h_hide: ld (ix + P_STATE),0
        ld a,(ix + P_TOP)
        ld (V_LO),a
        ld a,(ix + P_END)
        ld (V_HI),a
        call h_beam
neg_hide:
        call h_first
        nextreg 0x34,a
        ld b,8
.l:     nextreg 0x78,0
        djnz .l
        ret

; ---- another figure is taken off while the player waits: his own draw did not follow at once, so a scene goes on without him
h_alone:
        ld a,(PLACES + (NPLACE - 1) * 16 + P_STATE)
        cp 2
        ret nz
        push ix
        ld ix,PLACES + (NPLACE - 1) * 16
        call h_hide
        pop ix
        ret

; ---- every place that waits: off
h_gone: ld hl,V_WAIT
        ld a,(hl)
        or a
        ret z
        ld (hl),0
        ld ix,PLACES
        ld b,NPLACE
.l:     ld a,(ix + P_STATE)
        cp 2
        push bc
        call z,h_hide
        pop bc
        ld de,16
        add ix,de
        djnz .l
        ret

; ---- wait until the beam is off lines V_LO - 2 to V_HI (at most 4,096 looks: no line counter, no wait)
h_beam: push bc
        push de
        ld a,(V_LO)
        sub 2
        jr nc,.lo
        xor a
.lo:    ld d,a
        ld a,(V_HI)
        ld e,a
        ld hl,0x1000
.l:     push hl
        call hlib_line
        ld a,h
        ld b,l
        pop hl
        or a
        jr nz,.done
        ld a,b
        cp d
        jr c,.done
        cp e
        jr z,.in
        jr nc,.done
.in:    dec hl
        ld a,h
        or l
        jr nz,.l
.done:  pop de
        pop bc
        ret

; ---- a figure's colour box: A the colour (or, V_MODE's flag set, the scenery's from the game's second map), HL the two
; "one cell more" flags, DE the first cell: on the screen (then the shadow gets it) or in the second map
p_box:  ld (V_AB),a
        ld a,r
        ld (V_RB),a
        push hl
        push de
        ld bc,(SITE_LOCAL_PLOT_HEIGHT)
        ld a,b
        ld b,c
        ld c,a
        add hl,bc
        ld b,h
        ld c,l
        ld (V_RC),bc
        ex de,hl
        ld a,h
        cp HW_ATTR_END >> 8
        jr c,.shad
        jr z,.shad
        jr .colour
.shad:  res 6,h
        ld a,(SITE_LOCAL_BOX_FROM_MAP)
        or a
        jr nz,.map
.colour:
        ld de,32
        ld a,(V_AB)
.r:     push bc
        push hl
.c:     ld (hl),a
        inc hl
        dec c
        jr nz,.c
        pop hl
        add hl,de
        pop bc
        djnz .r
        ld d,9                          ; instructions the original runs for a cell
        jr .end
.map:   push bc
        push hl
        ld de,SITE_LOCAL_COLOUR_MAP - SHADOW
        ex de,hl
        add hl,de
        ex de,hl                        ; DE = the cell in the second map
.m:     ld a,(de)
        ld (hl),a
        inc de
        inc hl
        dec c
        jr nz,.m
        pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .map
        ld d,19
.end:   push af
        push bc
        ld bc,(V_RC)
        push de
        ld d,b
        ld e,c
        mul d,e
        ld a,e
        pop de
        ld e,a
        mul d,e
        ld a,b
        add a,a
        add a,b
        add a,a
        add a,e
        add a,D_BOX
        ld hl,V_RB
        add a,(hl)
        and 0x7F
        ld (hl),a
        pop bc
        pop af
        ld (V_AB),a
        ld a,(V_RB)
        ld r,a
        ld a,(V_AB)
        pop de
        pop hl
        jp x_ret

; ---- one pass of the game's loop: figures erased and not drawn again go
p_pass: ld (V_SP),sp
        ld sp,STACK
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_SPD
        ld hl,T_SMALL
        call hlib_debt_add
        ld a,(V_WAIT)
        or a
        jr z,.none
        push ix
        call h_gone
        pop ix
.none:  ld a,D_PASS
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_pass

; ---- the window is about to be emptied. The XOR picture of every figure still stands under its sprites, and the shadow holds the
; colours the original has on its screen: they go there first, then the sprites off, so at no place of the beam a figure is missing
p_wipe: ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        ld a,(V_FRESH)
        or a
        jr nz,.off                      ; no room since the last time: the shadow is old, no figure is on
        ld hl,SHADOW + 32
        ld de,HW_ATTR + 32
        ld bc,18 * 32
        ldir
.off:   call neg_off
.on:    ld hl,PLACES
        ld b,NPLACE
        xor a
.p:     ld (hl),a
        add hl,16
        djnz .p
        ld (V_WAIT),a
        inc a
        ld (V_FRESH),a
        ld hl,T_WIPE
        call hlib_debt_add
        ld a,D_WIPE
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_wipe
neg_off:
        nextreg 0x34,0
        ld b,NPLACE * 8
.h:     nextreg 0x78,0
        djnz .h
        ret

; ---- the colours of the screen to the game's second map (and, the window new, to the shadow). Else the shadow's go there: they
; are what the original has on the screen, figures' boxes included; the panel's rows are taken from the screen
p_attr: ld (V_SP),sp
        ld sp,STACK
        push af
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        ld a,(V_FRESH)
        or a
        ld hl,HW_ATTR
        ld de,SHADOW
        ld bc,HW_ATTR_SIZE
        jr nz,.all
        ld hl,HW_ATTR + 19 * 32
        ld de,SHADOW + 19 * 32
        ld bc,5 * 32
.all:   ldir
        xor a
        ld (V_FRESH),a
        ld a,D_ATTR
        ld (V_DR),a
        ld hl,T_ATTR
h_copy: ld (V_TGT),hl
        pop af
        push af
        ld hl,SHADOW
        ld de,SITE_LOCAL_COLOUR_MAP
        ld bc,HW_ATTR_SIZE
        ldir
        ld h,(HW_ATTR_END >> 8) + 1     ; as behind the original's LDIR
        push af
        push bc
        push de
        push hl
        ld hl,(V_TGT)
        ld a,(V_SPD)
        call hlib_pace_wait
        ld a,(V_DR)
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        HLIB_R_OUT
        jp x_attr

; ---- the window's colours one step on, screen and shadow
p_cycle:
        ld (V_SP),sp
        ld sp,STACK
        push af
        HLIB_R_IN
        HLIB_SPEED_IN_ABC V_SPD
        call hlib_pace_open
        ld hl,HW_ATTR + 33
        ld b,18
.r:     push bc
        ld b,30
.c:     ld a,(hl)
        inc a
        add a,8
        and 0x3F
        ld (hl),a
        res 6,h
        ld a,(hl)
        inc a
        add a,8
        and 0x3F
        ld (hl),a
        set 6,h
        inc hl
        djnz .c
        inc hl
        inc hl
        pop bc
        djnz .r
        pop bc                          ; the flags of its last AND, for the copy
        push af
        ld a,D_CYCLE
        ld (V_DR),a
        ld hl,T_CYCLE
        jp h_copy

; ---- characters printed in a room: their colour to the shadow. HL: the first cell's pixels
p_print:
        ld (V_SP),sp
        ld sp,STACK
        push af
        push hl
        HLIB_R_IN
        ld a,(V_FRESH)
        or a
        jr nz,.no
        push bc
        push de
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or SHADOW >> 8
        ld h,a
        ld bc,(SITE_LOCAL_PLOT_X)       ; here: C rows, B columns
        ld a,(SITE_LOCAL_PLOT_HEIGHT)   ; here: the colour
.r:     push bc
        push hl
.c:     ld (hl),a
        inc hl
        djnz .c
        pop hl
        ld de,32
        add hl,de
        pop bc
        dec c
        jr nz,.r
        pop de
        pop bc
.no:    ld a,D_PRINT
        call hlib_r_set
        pop hl
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_print

; ---- a box of cells filled with A: HL first, B rows, C columns (in the other A too)
p_fill: ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        ld e,a
        ld a,(V_FRESH)
        or a
        jr nz,.no
        HLIB_SPEED_IN V_SPD
        res 6,h
        ld a,e
        ld de,32
.r:     push bc
        push hl
.c:     ld (hl),a
        inc hl
        dec c
        jr nz,.c
        pop hl
        add hl,de
        pop bc
        djnz .r
        HLIB_SPEED_OUT_A V_SPD
.no:    ld a,D_FILL
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_fill

; ---- the flashing wall: two cells, six rows up from HL. The shadow gets their last colour at once: nothing reads it meanwhile
p_walls:
        ld (V_SP),sp
        ld sp,STACK
        push af
        push hl
        HLIB_R_IN
        ld a,(V_FRESH)
        or a
        jr nz,.no
        push bc
        ld a,h
        and 3
        or SHADOW >> 8
        ld h,a
        ld b,6
.r:     ld (hl),7
        inc l
        ld (hl),7
        dec l
        ld a,l
        sub 32
        ld l,a
        jr nc,.n
        dec h
.n:     djnz .r
        pop bc
.no:    ld a,D_WALLS
        call hlib_r_set
        pop hl
        pop af
        HLIB_R_OUT
        ld sp,(V_SP)
        jp x_walls
page_end:
        ASSERT page_end <= HEADS

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld d,0                  ; 16 rows: index 1 the row's colour, 2-15 the colours themselves
.row:   xor a
        nextreg 0x41,a
        ld a,d
        ld hl,colours
        add hl,a
        ld a,(hl)
        nextreg 0x41,a
        ld hl,colours + 2
        ld b,14
.k:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .k
        inc d
        bit 4,d
        jr z,.row
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        nextreg 0x34,0
        ld b,128
.h:     nextreg 0x78,0
        djnz .h
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
colours:                        ; RRRGGGBB: 0 not used, then the ULA's own Spectrum colours; 8 = black, 9-15 bright
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "phan_rom.bin",ORGROM,rom_end-ORGROM
        SAVEBIN "phan_page.bin",PGORG,page_end-PGORG
        SAVEBIN "phan_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

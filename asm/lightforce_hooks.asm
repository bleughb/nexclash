; Light Force (Faster Than Light, 1986, 48K): every masked figure as hardware sprites.
;
; The game composes each screen update in a back buffer (pixels E800, attributes E500, 32 x 24 cells,
; circular): its plotter D80C saves what is under a figure in a list (AFA0), then masks the figure in and
; writes the figure's attributes over the cells (the clash). The update, which is the IM 2 handler's
; whole body (9A73, interrupts off), copies the buffer to the screen (D24B), puts everything back from
; the list (DC25), and draws the next picture.
;
; Here every game byte stays the original's. Three sites change:
;   D959 2A 08 D8  LD HL,(D808)   -> JP h_plot    the masked branch of the plotter: the figure is noted
;   9A74 CD 4B D2  CALL D24B      -> CALL h_copy  the update's copy: sprites shown, the figures taken out
;                                                 of the buffer with the game's own restore, then the copy
;   D24B 3A 04 B6  LD A,(B604)    -> JP h_menu    any other copy (menus): sprite layer off
; The plotter still draws every figure into the buffer, so the game's memory is the original's at every
; hook exit but one: between h_copy and the game's own restore (9A7A) the buffer already holds the
; scenery without figures. The game's restore then writes the same bytes again. The screen shows the
; scenery alone, and the sprites are the figures: 16 x 16 pieces, 4 bits a pixel, built from the game's
; own graphic, mask and colour bytes when a figure in those colours is first drawn.
;
; Pace (card patch.pace-limiter): the copier's time is constant (135,305 T on a 48K). It runs at 28 MHz inside a
; window that then waits out the rest, less the time the other hook work took (the debt), so an update
; lasts what it did. The copy therefore ends inside the top border, with the sprites set just before it.
;
; Memory: code and state in RAM page 24, mapped at 0x2000 only while a hook runs. The ROM the game sees
; is Sinclair's with the veneers below (0x386E.., unused 0xFF bytes in that ROM).
;
; The in-game menu (asm/pause, docs/PAUSE-MENU.md): G and H held together in play. The update's hook reads
; the two half-rows inside its debt window, so a miss costs the game no time and no R. On a hit the shared
; runtime runs here in the page, on the hook's stack, interrupts off as the update has them: Options turns
; the two trainers on and off where the game has them (9F15; 9A80-9A84). Its two pictures are not in this
; source: the engine writes them into the page at HOME_ART and OPTIONS_ART (the labels are a language's).
; The build with the original graphics has one site, the same CALL: h_stock reads the keys and goes on to
; the copier with every register and R as the game's own CALL leaves them.
        DEVICE ZXSPECTRUMNEXT
HOOK_PAGE EQU 24
BACKUP_PAGE EQU 26              ; the menu's copy of the screen: bank 13, in the file for this alone
MENU_KEY_MASK EQU 0x0F          ; 1 back, 2 options, 3 and 4 the trainers
HOME_ART EQU 0x3900             ; the menu's two pictures, packed as runtime.inc's draw reads them: the engine's
OPTIONS_ART EQU 0x3C80
R_STOCK EQU 0x80-17             ; the original-graphics hook: R as its LD A,R read it, to R as the game's CALL leaves it (measured)
T_LIVES EQU 0x9F15              ; Infinite lives: DEC (HL) / NOP
T_IMM   EQU 0x9A80              ; Immunity: 5 bytes
HLIB_PACE_NL EQU 312
T_COPY16 EQU 9665               ; 135,305 T on a 48K, memory contention included, in 1/16 lines (hooklib.lines16)
MAXF    EQU 48                  ; figures noted between two copies
MAXP    EQU 96                  ; sprites between two copies
NKEY    EQU 40                  ; figures in one generation of the pattern cache
GROUND  EQU 0x30                ; a cell with no colour of its own (attribute 38-3F): yellow paper, not bright
R_PLOT  EQU 0x80-15
R_COPY  EQU 0x80-24
R_MENU  EQU 10
D_PLOT  EQU 37                  ; a hook's time the line counter does not see (3.5 MHz entry and exit), 1/16 lines: measured
D_COPY  EQU 93                  ; the same for the copy hook, its wait's polling included

G_LIST  EQU 0xAFA0              ; the save list
G_TABLE EQU 0x62BC              ; figure table: pointer, rows (bit 7: a mask), width (bit 7: mirrored)
G_SKIP  EQU 0xD801              ; word: not 0 when the plotter cut the figure at the top
G_H     EQU 0xB5B1              ; lines the plotter draws
G_XL    EQU 0xD804              ; left edge, 2-pixel units + 64
G_YT    EQU 0xD805              ; top line in the play area
G_MID   EQU 0xD806
G_GID   EQU 0xD807
G_W     EQU 0xB5B2              ; bytes a line as plotted: the table's, or one more when shifted 4 pixels

HLIB_V_R EQU v_r
HLIB_V_PACE EQU v_pace
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "pause/shortcut.inc"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---------------------------------------------------------------- 9A74: the update's copy
copy_body:
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_debt_open
        pause_chord pz_none     ; G and H: the in-game menu
!neg_pz: call pz_sprites
pz_none:
        call commit
        call peek
        ld hl,v_dith
        ld a,(hl)
        xor 1
        ld (hl),a
        add a,D_COPY            ; D_COPY and D_COPY + 1 by turns: the window counts sixteenths of a line,
        call hlib_debt_close    ; the hook's unseen time falls between two of them
        call hlib_pace_open
        pop hl
        pop de
        pop bc
        pop af
        push af
        ld a,r
        ld (v_r0),a
        pop af
        call copier             ; the game's copier, whole, at 28 MHz
        push af
        push bc
        push de
        push hl
        ld a,r
        ld hl,v_r0
        sub (hl)
        ld (v_r0),a             ; the M1s it took
!neg_spd:
        HLIB_SPEED_OUT v_speed  ; the wait runs at the caller's clock
        ld hl,T_COPY16
!neg_wait:
        ld a,(v_speed)
        call hlib_pace_wait
!neg_rc: ld a,R_COPY
        call hlib_r_set
        ld a,(v_r0)
        call hlib_r_add
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_R_OUT
        jp x_copy

copier: ld a,(0xB604)           ; D24B's own first instruction (the site there is h_menu's)
        jp 0xD24E

; peek: the game's restore DC25 run now, so the copy shows the scenery alone; the list and the four
; operands the restore writes are put back, and the game's own call (9A7A) does it all again.
peek:   ld hl,(G_LIST)
        ld a,h
        or l
        ret z
        push ix
        push hl
        ld a,(0xDBDE)
        ld h,a
        ld a,(0xDC07)
        ld l,a
        push hl
        ld a,(0xDBE6)
        ld h,a
        ld a,(0xDC0E)
        ld l,a
        push hl
        call 0xDC25
        pop hl
        ld a,h
        ld (0xDBE6),a
        ld a,l
        ld (0xDC0E),a
        pop hl
        ld a,h
        ld (0xDBDE),a
        ld a,l
        ld (0xDC07),a
        pop hl
!neg_head:
        ld (G_LIST),hl
        pop ix
        ret

; commit: the figures noted since the last copy become the sprites on show. The game's list says how
; many are in the buffer: figures noted before it emptied the list elsewhere are left out.
commit: ld hl,G_LIST
        ld c,0
.l:     ld a,(hl)
        inc hl
        or (hl)
        jr z,.n
        inc hl
        ld b,(hl)               ; bytes a line
        inc hl
        ld e,(hl)               ; lines
        inc hl
        inc hl
        inc hl
        ld a,e
        srl e
        srl e
        srl e
        add a,e
        ld e,a
        ld d,0
.m:     add hl,de
        djnz .m
        inc c
        jr nz,.l
        dec c
.n:     ld a,(v_nfig)
        sub c
!neg_stale:
        jr nc,.k
        xor a
.k:     ld hl,v_fcnt
        ld c,0                  ; sprites left out
        or a
        jr z,.g
        ld b,a
.s:     ld a,(hl)
        inc hl
        add a,c
        ld c,a
        djnz .s
.g:     ld a,(v_npc)
        sub c
        ld d,a                  ; D = sprites to show
        ld l,c
        ld h,0
        ld b,h
        add hl,hl
        add hl,hl
        add hl,bc
        ld bc,v_attr
        add hl,bc
        ld bc,0x303B
        xor a
        out (c),a               ; from sprite 0
        ld bc,0x0057
        ld a,d
        or a
        jr z,.h
        ld e,d
.o:     outinb
        outinb
        outinb
        outinb
        outinb
        dec e
        jr nz,.o
.h:     ld a,(v_shown)
        ld b,a
        ld a,d
        ld (v_shown),a
.x:     cp b
        jr nc,.d
        nextreg 0x34,a          ; shown last time, not now
!neg_hide:
        nextreg 0x38,0
        inc a
        jr .x
.d:     nextreg 0x15,0x01       ; the sprite layer on (h_menu turns it off)
        xor a
        ld (v_nfig),a
        ld (v_npc),a
        ld hl,v_attr
        ld (v_ap),hl
        ld a,(v_age)
        cp 2
        ret nc
        inc a
        ld (v_age),a
        ret

; ---------------------------------------------------------------- D959: a masked figure
plot_body:
        ld (v_sp),sp
        ld sp,stack_top
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_debt_open
        call figure
        ld a,D_PLOT
        call hlib_debt_close
!neg_rp: ld a,R_PLOT
        call hlib_r_set
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT v_speed
        pop af
        ld sp,(v_sp)
        HLIB_R_OUT
        jp x_plot

; figure: note the figure the plotter is about to draw: its sprites' five attribute bytes each.
figure: ld a,(v_nfig)
        cp MAXF
        jr nc,.rs
        ld a,(v_npc)
        cp MAXP-8
        jr c,.rm
.rs:    xor a                   ; full and never shown: not the update's figures
        ld (v_nfig),a
        ld (v_npc),a
        ld hl,v_attr
        ld (v_ap),hl
.rm:    ld a,(v_nfig)
        ld e,a
        ld d,0
        inc a
        ld (v_nfig),a
        ld hl,v_fcnt
        add hl,de
        ld (hl),d
        ld (v_fp),hl
        ld a,(G_XL)
        and 3
        ret nz                  ; the game draws nothing at such a position (DA0F)
        ld a,(G_GID)
        ld (v_key),a
        call entry
        ld (b_g),de
        ld (v_key+6),a
        ld a,b
        ld (b_rows),a
        ld a,c
        ld (b_w),a
        ld a,(G_MID)
        ld (v_key+1),a
        call entry
        ld (b_m),de
        rrca
        ld hl,v_key+6
        or (hl)
        ld (hl),a               ; which way round the game holds the two just now
        ld a,(b_rows)
        cp b
        ret nz                  ; a mask of another size: left to the ULA
        or a
        ret z
        cp 7
        ret nc
        ld e,a
        ld hl,(G_SKIP)
        ld a,h
        or l
        ld a,e
        jr z,.fr
        ld a,(G_H)              ; cut at the top: only the first G_H / 8 cell rows are drawn, and only
        rrca                    ; they go into the patterns (the key says how many)
        rrca
        rrca
        and 0x1F
        ret z
        cp e
        jr c,.cr
        ld a,e
        jr .fr
.cr:    ld (b_rows),a
        ld hl,v_key+6
        or (hl)
        ld (hl),a
        ld a,(b_rows)
.fr:    inc a
        srl a
        ld (b_prows),a
        ld d,a
        ld a,(b_w)
        cp c
        ret nz
        or a
        ret z
        cp 7
        ret nc
        inc a
        srl a
        ld (b_cols),a
        ld e,a
        xor a
.mu:    add a,e
        dec d
        jr nz,.mu
        ld (b_n),a              ; 16 x 16 pieces
        ld a,(0xDA4B)           ; the two colour replacements the plotter is set for
        ld (v_key+2),a
        ld a,(0xDA4F)
        ld (v_key+3),a
        ld a,(0xDA53)
        ld (v_key+4),a
        ld a,(0xDA57)
        ld (v_key+5),a
        call find
        jr nc,.hv
        call alloc
        ret c
        call build
        ld a,(b_base)
.hv:    ld (b_pat),a
        ; where: X = 32 + 2 x (left edge - 64), 4 more when the plotter shifted the figure
        ld a,(G_XL)
        sub 64
        ld l,a
        ld h,0
        add hl,hl
!neg_x:  ld de,32
        add hl,de
        ld a,(G_W)
        ld e,a
        ld a,(b_w)
        cp e
        jr z,.ns
        ld de,4
        add hl,de
.ns:    ld (b_x),hl
        ; Y = 32 + 8 + top line. Cut at the top, the masked plotter still starts at the figure's FIRST
        ; row (it lowers the height and puts the top at line 0; DA23 never moves on in the data).
        ld a,(G_YT)
        ld l,a
        ld h,0
        ld bc,40
        add hl,bc
        ld (b_py),hl
        xor a
        ld (b_pr),a
.r:     xor a
        ld (b_pc),a
        ld hl,(b_x)
        ld (b_px),hl
.c:     ld hl,(b_py)
        ld a,h
        or a
        jr nz,.nx               ; below the picture
        ld hl,(b_px)
        ld de,320
        or a
        sbc hl,de
        jr nc,.nx               ; right of it
        ld a,(v_npc)
        cp MAXP
        jr nc,.nx
        inc a
        ld (v_npc),a
        ld hl,(v_fp)
        inc (hl)
        ld de,(v_ap)
        ld hl,(b_px)
        ld a,l
        ld (de),a
        inc de
        ld a,(b_py)
        ld (de),a
        inc de
        ld a,h
        and 1
        ld (de),a
        inc de
        ld a,(b_pat)
        srl a
        or 0xC0                 ; on show, a fifth byte follows
        ld (de),a
        inc de
        ld a,(b_pat)
        rrca
        rrca
!neg_n6: and 0x40                ; which half of the 256 bytes
        or 0x80                 ; 4 bits a pixel
        ld (de),a
        inc de
        ld (v_ap),de
.nx:    ld hl,b_pat
        inc (hl)
        ld hl,(b_px)
        ld de,16
        add hl,de
        ld (b_px),hl
        ld a,(b_pc)
        inc a
        ld (b_pc),a
        ld hl,b_cols
        cp (hl)
        jr c,.c
        ld hl,(b_py)
        ld de,16
        add hl,de
        ld (b_py),hl
        ld a,(b_pr)
        inc a
        ld (b_pr),a
        ld hl,b_prows
        cp (hl)
        jp c,.r
        ret

; entry: A = a figure table number -> DE = its data, B = cell rows, C = bytes a line, A = bit 7 mirrored
entry:  ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,G_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        and 0x7F
        ld b,a
        inc hl
        ld a,(hl)
        and 0x7F
        ld c,a
        ld a,(hl)
        and 0x80
        ret

; find: v_key in the cache -> carry clear, A = its first pattern; carry set: not there
find:   ld a,(v_nkey)
        or a
        scf
        ret z
        ld b,a
        ld hl,v_kt
.e:     push hl
        ld de,v_key
        ld c,7
.c:     ld a,(de)
        cp (hl)
        jr nz,.n
        inc de
        inc hl
        dec c
        jr nz,.c
        ld a,(hl)
        pop hl
        or a
        ret
.n:     pop hl
        ld de,8
        add hl,de
        djnz .e
        scf
        ret

; alloc: b_n patterns for v_key -> carry clear, b_base; carry set: no room. Two generations of 64
; patterns: when one is full the other is taken, once nothing on show can still use it (two copies
; after the last change).
alloc:  ld a,(b_n)
        ld c,a
        ld a,(v_nkey)
        cp NKEY
        jr nc,.f
        ld a,(v_next)
        add a,c
        cp 65
        jr c,.ok
.f:     ld a,(v_age)
!neg_age:
        cp 2
        ret c
        xor a
        ld (v_age),a
        ld (v_nkey),a
        ld (v_next),a
        ld a,(v_gen)
        xor 64
        ld (v_gen),a
.ok:    ld a,(v_next)
        ld b,a
        add a,c
        ld (v_next),a
        ld a,(v_gen)
        add a,b
        ld (b_base),a
        ld a,(v_nkey)
        ld l,a
        ld h,0
        inc a
        ld (v_nkey),a
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,v_kt
        add hl,de
        ex de,hl
        ld hl,v_key
        ld bc,7
        ldir
        ld a,(b_base)
        ld (de),a
        or a
        ret

; build: the figure's patterns b_base.., piece by piece: each cell's 8 x 8 pixels through a 16-entry
; table (two mask bits, two graphic bits -> two pixels) made for the cell's ink and paper.
build:  ld a,(b_base)
        ld (b_pat),a
        xor a
        ld (b_pr),a
.r:     xor a
        ld (b_pc),a
.c:     ld a,(b_pat)
        rrca                    ; pattern N: slot N / 2, bit 7 = its second half
        ld bc,0x303B
        out (c),a
        ld a,(b_pr)
        add a,a
        call half
        ld a,(b_pr)
        add a,a
        inc a
        call half
        ld hl,b_pat
        inc (hl)
        ld a,(b_pc)
        inc a
        ld (b_pc),a
        ld hl,b_cols
        cp (hl)
        jr c,.c
        ld a,(b_pr)
        inc a
        ld (b_pr),a
        ld hl,b_prows
        cp (hl)
        jr c,.r
        ret

; half: A = a cell row -> eight lines of the current piece (two cells wide)
half:   ld hl,b_rows
        cp (hl)
        jr c,.in
        ld b,64                 ; below the figure
        ld a,0x88
.bl:    out (0x5B),a
        djnz .bl
        ret
.in:    ld e,a
        ld a,(b_w)
        ld d,a
        xor a
        inc e
        jr .mt
.ma:    add a,d
.mt:    dec e
        jr nz,.ma
        ld l,a                  ; cell row x width
        ld h,0
        ld e,a
        ld d,h
        add hl,hl
        add hl,hl
        add hl,hl
        push hl
        add hl,de               ; x 9: the row in the graphic (attributes, then 8 lines)
        ld de,(b_g)
        add hl,de
        ex (sp),hl
        ld de,(b_m)             ; x 8: the row in the mask
        add hl,de
        ld a,(b_pc)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld (p_m),hl
        pop hl
        add hl,de               ; the first cell's attribute
        push hl
        ld a,(b_w)
        ld e,a
        add hl,de
        ld (p_g),hl             ; its first line
        pop hl
        ld a,(hl)
        push hl
        call colour
        ld hl,t0
        call table
        pop hl
        ld a,(b_pc)
        add a,a
        inc a
        ld e,a
        ld a,(b_w)
        dec a
        cp e
        ld a,0
        jr c,.one               ; the figure is one cell wide here
        inc hl
        ld a,(hl)
        call colour
        ld hl,t1
        call table
        ld a,1
.one:   ld (c_on1),a
        ld a,8
.ln:    push af
        ld hl,(p_g)
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (c_g1),a
        ld hl,(p_m)
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld (c_m1),a
        ld hl,t0
        call emit4
        ld a,(c_on1)
        or a
        ld de,0x00FF            ; no cell: all mask
        ld hl,t_off
        jr z,.e1
        ld a,(c_g1)
        ld d,a
        ld a,(c_m1)
        ld e,a
        ld hl,t1
.e1:    call emit4
        ld a,(b_w)
        ld e,a
        ld d,0
        ld hl,(p_g)
        add hl,de
        ld (p_g),hl
        ld hl,(p_m)
        add hl,de
        ld (p_m),hl
        pop af
        dec a
        jr nz,.ln
        ret

; emit4: D = 8 graphic bits, E = 8 mask bits (0 = figure), HL = the cell's table -> 4 pattern bytes
emit4:  ld (e_t),hl
        ld b,4
.b:     xor a
        sla e
        rla
        sla e
        rla
        sla d
        rla
        sla d
        rla
        ld hl,(e_t)
        add hl,a
        ld a,(hl)
        out (0x5B),a
        djnz .b
        ret

; table: B = ink, C = paper (sprite colours), HL = t0 / t1 -> the 16 bytes, unless made for them already
table:  push hl
        ld de,16
        add hl,de
        ld a,(hl)
        cp b
        jr nz,.mk
        inc hl
        ld a,(hl)
        dec hl
        cp c
        jr nz,.mk
        pop hl
        ret
.mk:    ld (hl),b
        inc hl
        ld (hl),c
        pop hl
        xor a
.l:     push af
        bit 1,a
        ld d,b                  ; a set graphic bit is ink, inside the mask or not: the plotter ORs
        jr nz,.h                ; the graphic over what the mask keeps (the ship's edging)
        bit 3,a
        ld d,8                  ; 8: the transparent colour
        jr nz,.h
        ld d,c
.h:     bit 0,a
        ld e,b
        jr nz,.w
        bit 2,a
        ld e,8
        jr nz,.w
        ld e,c
.w:     ld a,d
        swapnib
        or e
        ld (hl),a
        inc hl
        pop af
        inc a
        cp 16
        jr nz,.l
        ret

; colour: A = a cell's attribute in the graphic -> B = ink, C = paper as sprite colours (bright x 8 +
; colour; bright black is black). The plotter's own rule (DA46): either replacement, else the cell's
; paper for an attribute 38-3F, else the attribute.
colour: ld hl,v_key+2
        cp (hl)
        jr nz,.a
        inc hl
        ld a,(hl)
        jr .v
.a:     inc hl
        inc hl
        cp (hl)
        jr nz,.b
        inc hl
        ld a,(hl)
        jr .v
.b:     ld c,a
        and 0xF8
        cp 0x38
        ld a,c
        jr nz,.v
        and 7
!neg_gnd:
        or GROUND
.v:     ld c,a
        and 7
        ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        bit 6,c
        ld c,a
        ret z
        ld a,b
        or a
        jr z,.p
        or 8
        ld b,a
.p:     ld a,c
        or a
        ret z
        or 8
        ld c,a
        ret
code_end:

; ---- state: zero at start but v_ap, v_age and the two tables' colours
v_sp:   dw 0
v_speed: db 0
v_r:    ds 3
v_r0:   db 0
v_pace: ds 26
v_nfig: db 0                    ; figures noted
v_npc:  db 0                    ; their sprites
v_ap:   dw v_attr               ; where the next sprite's bytes go
v_fp:   dw 0
v_shown: db 0                   ; sprites on show
v_age:  db 2                    ; copies since the cache changed generation, at most 2
v_dith: db 0                    ; 0 / 1 by turns (copy_body)
v_gen:  db 0                    ; 0 / 64: the generation's first pattern
v_next: db 0
v_nkey: db 0
v_key:  ds 7                    ; graphic, mask, the plotter's four colour bytes, mirrored bits
b_g:    dw 0
b_m:    dw 0
b_w:    db 0
b_rows: db 0
b_cols: db 0
b_prows: db 0
b_n:    db 0
b_base: db 0
b_pat:  db 0
b_pr:   db 0
b_pc:   db 0
b_x:    dw 0
b_px:   dw 0
b_py:   dw 0
p_g:    dw 0
p_m:    dw 0
e_t:    dw 0
c_on1:  db 0
c_g1:   db 0
c_m1:   db 0
t0:     ds 16
        db 0xFF,0xFF
t1:     ds 16
        db 0xFF,0xFF
t_off:  ds 16,0x88
v_fcnt: ds MAXF                 ; sprites of each figure noted
v_kt:   ds NKEY*8               ; key (7), first pattern
v_attr: ds MAXP*5
stack:  ds 256
stack_top:

; ---------------------------------------------------------------- the in-game menu
        MACRO pause_sound       ; the sound is the ROM's beeper, played by the foreground: nothing is latched
        ENDM
        MACRO resume_sound
        ENDM
        MACRO draw_settings
        call pz_show
        ENDM
        MACRO handle_settings
        call pz_keys
        ENDM
home_art EQU HOME_ART
options_art EQU OPTIONS_ART
; the shared menu's colours, as the other games with it have them (RGB333 pairs)
menu_palette: db 0x00,0x00, 0x00,0x01, 0x24,0x01, 0x45,0x01, 0x69,0x00, 0xFA,0x00, 0x2F,0x01, 0xFF,0x01

; from the update's hook: registers saved, the hook's stack, 28 MHz. The pause is nobody's debt.
pz_sprites:
        call pz_menu
        jp hlib_debt_open

; the runtime takes a byte of the game's (controller_page) for "a restart controller is attached": zero
; while it runs. The register selection is kept.
pz_menu:
        ld bc,0x243B
        in a,(c)
        push af
        ld hl,controller_page
        ld a,(hl)
        push af
        ld (hl),0
        call menu
        pop af
        ld (controller_page),a
        pop af
        ld bc,0x243B
        out (c),a
        ret

pz_show:
        ld a,(T_LIVES)
        or a
        ld a,1
        jr z,.l
        xor a
.l:     ld de,0x5800+32*8+25
        call state
        ld a,(T_IMM)
        cp 0xAF
        ld a,1
        jr z,.i
        xor a
.i:     ld de,0x5800+32*11+25
        jp state

pz_keys:
        ld a,0xF7
        in a,(0xFE)
        bit 2,a                 ; 3
        jr z,.lives
        bit 3,a                 ; 4
        ret nz
        ld a,(T_IMM)
        cp 0xAF
        ld hl,pz_on
        jr nz,.put
        ld hl,pz_off
.put:   ld de,T_IMM
        ld bc,5
        ldir
        jr .done
.lives: ld hl,T_LIVES
        ld a,(hl)
        or a
        ld (hl),0
        jr nz,.done
        ld (hl),0x35
.done:  call pz_show
        jp release
pz_on:  db 0xAF,0x32,0x7F,0xB5,0xC2
pz_off: db 0x3A,0x7F,0xB5,0x3C,0xCA

; ---------------------------------------------------------------- 9A74 in the build with the original graphics
stock_body:
        ld (v_sp),sp            ; nothing is written under the game's stack pointer
        ld sp,stack_top
        push af
        ld a,r
        ld (v_rs),a
        pause_chord pz_skip
        push bc
        push de
        push hl
        call pz_menu
        pop hl
        pop de
        pop bc
pz_skip:
        push bc
        ld a,(v_rs)
        ld b,a
        and 0x80
        ld c,a
        ld a,b
!neg_rs: add a,R_STOCK
        and 0x7F
        or c
        ld r,a
        pop bc
        pop af
        ld sp,(v_sp)
        jp x_stock
v_rs:   db 0

        INCLUDE "pause/runtime.inc"
page_end:
        ASSERT page_end <= 0x386E

; ---- veneers: the same bytes in the ROM the game sees and in the page
        ORG 0x386E
ven:
h_copy: nextreg 0x51,HOOK_PAGE
        jp copy_body
x_copy: nextreg 0x51,255
        ret
h_plot: nextreg 0x51,HOOK_PAGE
        jp plot_body
x_plot: nextreg 0x51,255
        ld hl,(0xD808)
        jp 0xD95C
; any copy but the update's: the sprite layer off. No page, no state, the game's own stack: these
; copies run with interrupts on.
h_menu:
!neg_menu:
        nextreg 0x15,0
        push af
        push bc
        ld a,r
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        sub R_MENU
        and 0x7F
        or c
        ld r,a
        pop bc
        pop af
        ld a,(0xB604)
        jp 0xD24E
h_stock: nextreg 0x51,HOOK_PAGE
        jp stock_body
x_stock: nextreg 0x51,255
        jp 0xD24B
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= HOME_ART
        ASSERT ven_end <= 0x3D00

; ---- setup (stub bank, 0xD000): sprite palette, transparency, clip window, every sprite hidden
        ORG 0xD000
setup:  nextreg 0x4B,8          ; colour 8 (bright black) is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,pal
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,8          ; the window the game's copier fills: x 8-255, y 8-191
        nextreg 0x19,255
        nextreg 0x19,8
        nextreg 0x19,191
        nextreg 0x15,0x00       ; layer off until the first update's copy
        ret
; black, blue, red, magenta, green, cyan, yellow, white; then bright (8 unused: transparent)
pal:    db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "lf_page.bin",page,page_end-page
        SAVEBIN "lf_ven.bin",ven,ven_end-ven
        SAVEBIN "lf_setup.bin",setup,setup_end-setup

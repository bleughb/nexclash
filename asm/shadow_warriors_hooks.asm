; Shadow Warriors (Ocean 1990, 128K): everything the figure plotter draws as 16 x 16 hardware sprites, in the cells' own colours.
; Engine nexclash/shadow_warriors.py, facts games/shadow_warriors.md, places docs/sites/shadow_warriors.json (SITE_* names).
;
; One pass of the game: the map becomes a table of cell pointers, every figure's plot replaces cells of that table (own cells) or cuts
; black out of them (edge cells, in a pool), the copier waits for the frame and draws the table behind the beam. The hooks:
;   plot  (after the plotter's clipping)   the figure's cells in blocks of 2 x 2: a list of sprites, new patterns made in a page; then the
;         rest of the time the original's plot takes is waited out. A figure that does not fit is drawn by the game's own plotter
;   row   (the copier's step to the next row)   behind row 5 the beam has left the view and the copy is ahead of its return: the new
;         patterns and the sprites go up together, so figures and scenery change in the same picture
;   load  (a round's graphics are unpacked)   no pattern holds any more; the colours are made from the game's own table
;   fade  (one step of the view's fade)   the sprites' colours fade with it; after the last step they are off
;   pad   (end of the key reading)   the Kempston pad's directions and buttons join the keys
;   unpack (inside the load)   the figures' silhouettes are worked out (shadow_warriors_shapes.asm): the black round a figure is left out
;         of its sprites, so that the scenery comes up to its outline
; PAINTED: assembled by shadow_warriors_painted.asm ("Painted scenery"): each hook looks first whether the round's pictures are there (P_ON).
; Entries and exits: in the 128K ROM 1's keypad code (alt ROM image), which the game never runs. The rest: a page at slot 0 with its own
; stack, interrupts off (the game has them off in the plot and the copy, too; its handler's paging writes set slots 0 and 1 back).
; R: interrupts off: the game reads R after a HALT and after waits only (games/shadow_warriors.md); the verify leaves R out.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 27                                  ; not-address: the new patterns of a pass, 64 of 128 bytes, at slot 1
PG_SHP  EQU 28                                  ; not-address: the silhouettes' code, at slot 0
PG_MASK EQU 30                                  ; not-address: and 31: the silhouettes, 8 bytes for each cell of a stream, at slot 5
PG_RING EQU 32                                  ; not-address: and 33: a painted build's outlines, in the same way
ROM_ORG EQU 0x3900                              ; not-address: in the keypad code of the 128K's ROM 1
MU_GATE EQU 0x38BF                              ; not-address: a RET in ROM 1's keypad code; with "Atari ST music" the player's (shadow_warriors_music.asm)
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
PATS    EQU 0x2000                              ; not-address: PG_PAT at slot 1
SLOTOF  EQU 0x0900                              ; not-address: stream address less BASE * 256 -> pattern slot, 0xFF none
BASE    EQU 0x81                                ; not-address: the page the first stream is in
STREAMS EQU 0x10                                ; not-address: the streams' pages
KEYLO   EQU 0x1900                              ; not-address: slot -> the stream address it is known by
KEYHI   EQU 0x1980                              ; not-address: 0: none
MARK    EQU 0x1A00                              ; not-address: slot -> the last pass that uses it
STAGED  EQU 0x1A80                              ; not-address: the slots of the new patterns
LIST    EQU 0x1B00                              ; not-address: 128 sprites of 5 bytes
ROW0    EQU 0x1D80                              ; not-address: two rows of cells, 16 bytes a column: graphic (2), colour byte, stream address (2)
ROW1    EQU ROW0 + 8                            ; the row below
COL     EQU 16
LIMITS  EQU 0x1EA0                              ; not-address: a painted build: address behind a table of graphics, its kind's colours in KINDS
KINDS   EQU 0x1EC0                              ; not-address: body (0: the cells' own), inside, outline (an entry twice in a byte)
NIB     EQU 0x1F00                              ; not-address: four dots -> two bytes of dot masks
NSPR    EQU 128
NNEW    EQU 64
MAXW    EQU 17                                  ; cells of the widest figure
CLEAR   EQU 8                                   ; the entry no cell uses: bright black
FIRST   EQU 9                                   ; table column of the first block seen
COLS    EQU 28                                  ; columns a block can stand in
        IFNDEF PAINTED
OWN     EQU 23                                  ; the hook's own way in and out, in sixteenths of a line (measured)
        ELSE
OWN     EQU 30                                  ; and by way of the painted build's page
        ENDIF
CROW    EQU 0xE2 + 2 * 5                        ; not-address: IX low behind row 5 of the copy
CLAST   EQU 0xE2 + 2 * 13                       ; not-address: and behind its last one
CTIME   EQU 29 * 16                             ; a row's time there, in sixteenths of a line: 231 lines for the eight (measured). Whole ones: a wait drops the rest
SHOWN   EQU 77                                  ; what row 5's clock does not see: the calls of rows 0 to 5, the last one's way out, the five looks at the pad
; the original's time, in units of 4 T: a figure, a row, a skip, a skipped cell, a cell of the edge, an own cell
        MACRO TIMES a, b, c, d, e, f
        DW a, b, c, d, e, f
        ENDM
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
t_plot: di
        IFDEF PAINTED
        nextreg 0x50,PG_PNT
        ld (p_sp),sp
        ld sp,PSTACK
        ld a,(p_on)
        or a
        jp nz,pk_plot
        ld sp,(p_sp)
        ENDIF
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        ld a,(v_ready)
        or a
        jp nz,hk_plot
        ld sp,(v_sp)                            ; no round was loaded since the start: the silhouettes are made now
        push bc
        push hl
        call .now
        pop hl
        pop bc
        jr t_plot
.now:   nextreg 0x50,PG_SHP
        ld (s_sp),sp
        ld sp,SSTACK
        jp mk_now
t_unpack: push af                               ; interrupts are off
        nextreg 0x50,PG_SHP
        ld (s_sp),sp
        ld sp,SSTACK
        jp mk_open
x_open: ld sp,(s_sp)
        nextreg 0x50,0xFF
        pop af
        push af
        call SITE_LOCAL_UNPACKER
        pop af
        nextreg 0x50,PG_SHP
        ld (s_sp),sp
        ld sp,SSTACK
        jp mk_load
x_made: ld sp,(s_sp)
        nextreg 0x50,PG_HOOK
        ld a,1
        ld (v_ready),a
        nextreg 0x50,0xFF
        ret
        IFDEF PAINTED
; from the painted page: a job D, E of the pack's reader (nxb_job)
x_job:  call MU_GATE
        ld (p_jsp),sp
        nextreg 0x50,PG_SHP
        ld sp,SSTACK
        call mk_job
        nextreg 0x50,PG_PNT
        ld sp,(p_jsp)
        ret
        ENDIF
x_game: ld sp,(v_sp)                            ; the game's own plot of this figure: the site's own instructions
        nextreg 0x50,0xFF
        ld a,(ix+3)
        jp SITE_PLOTTER_ENTRY + 4
x_plot: ld sp,(v_sp)
        nextreg 0x50,0xFF
        ei
        ret
t_row:  ld e,(ix+0)
        ld d,(ix+1)
        ld a,ixl
        cp CROW
        ret nz
        IFDEF PAINTED
        nextreg 0x50,PG_PNT
        ld (p_sp),sp
        ld sp,PSTACK
        ld a,(p_on)
        or a
        jp nz,pk_show
        ld sp,(p_sp)
        ENDIF
t_fast: nextreg 0x50,PG_HOOK                    ; the rows behind row 5 come here
        ld (v_sp),sp
        ld sp,HSTACK
        jp hk_show
x_show: ld sp,(v_sp)
        nextreg 0x50,0xFF
        ret
t_load:
        IFNDEF PAINTED
        nextreg 0x15,0                          ; no sprites till the first copy
        ENDIF
        push af                                 ; A = the round, + 0x80 its second part: the site's next instructions keep it for the unpacker
        di
        IFDEF PAINTED
        nextreg 0x50,PG_PNT
        ld (p_sp),sp
        ld sp,PSTACK
        jp pk_load
x_pload: ld sp,(p_sp)
        ENDIF
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        jp hk_load
x_load: ld sp,(v_sp)
        IFDEF PAINTED
        nextreg 0x50,PG_PNT
        ld a,(p_pan)
        nextreg 0x50,0xFF
        ei
        or a                                    ; a painted build's sprites have their colours elsewhere, and a text may be on show
        call z,colours
        ELSE
        nextreg 0x50,0xFF
        ei
        call colours
        ENDIF
        ld hl,SITE_LOCAL_ROUND_SOURCE
        pop af
        ret
t_fade: ld e,b                                  ; the site's own three instructions; the PUSH under this call's return
        dec e
        inc sp
        inc sp
        push bc
        push hl
        push de
        IFDEF PAINTED
        call quiet
        di
        nextreg 0x50,PG_PNT
        ld (p_sp),sp
        ld sp,PSTACK
        ld a,(p_pan)
        or a
        jp nz,pk_fade                           ; E = the view's colour, 0 the last step
        ld sp,(p_sp)
        nextreg 0x50,0xFF
        ei
        ENDIF
        ld a,e
        or a
        jr z,.off
        call faded
        jr .on
.off:   nextreg 0x15,0
        call colours
.on:    pop de
        pop hl
        jp SITE_LOCAL_VIEW_FADE + 3
        IFDEF PAINTED
x_fade: ld sp,(p_sp)
        nextreg 0x50,0xFF
        ei
        jr t_fade.on
; the painted build's ways in at the game's own characters, and behind its lives and energy
t_char: push hl                                 ; the site's own three instructions; it does not read HL, BC and DE any more
        push bc
        push de
        push af
        ld d,h
        ld e,a
        call gate
        pop af
        jp SITE_LOCAL_CHAR_ENTRY + 3
t_box:  call SITE_LOCAL_BOXES_ROUTINE
        push hl
        push bc
        push de
        push af
        ld e,0
        call gate
        pop af
        pop de
        pop bc
        pop hl
        ret
gate:   call quiet8
        HLIB_IFF_DI
        push af
        nextreg 0x50,PG_PNT
        ld (p_sp),sp
        ld sp,PSTACK
        ld a,(p_pan)
        or a
        jp nz,pk_gate
x_gate: ld sp,(p_sp)
        nextreg 0x50,0xFF
        pop af
        HLIB_IFF_EI                             ; as the game had them
        ret
; the frame's interrupt comes at line 248: with less than 72 lines to it (quiet8: 8), it is waited for, so that the DI behind this loses none. DE kept
quiet8: push de
        ld de,248 - 8
        jr quiet.w
quiet:  push de
        ld de,248 - 72
.w:     dec d
        jr z,.go                                ; a machine without a line counter
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        jr c,.go
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        cp e
        jr c,.go
        cp 250
        jr c,.w
.go:    pop de
        ret
        ENDIF
; every drawn colour of the sprites = the view's colour E
faded:  ld a,e
        call rgb
        nextreg 0x43,0x20
        ld c,0
.l:     ld a,c
        and 7
        jr z,.n                                 ; black and the empty dot stay
        ld a,c
        nextreg 0x40,a
        ld a,l
        nextreg 0x44,a
        ld a,h
        nextreg 0x44,a
.n:     inc c
        bit 7,c
        jr z,.l
        ret
; eight sets of sixteen colours from the game's own table: entry = the cell's colour number + 8 if bright, set = the figure's colours
colours: nextreg 0x43,0x20
        nextreg 0x40,0
        nextreg 0x4B,CLEAR
        ld hl,SITE_LOCAL_INK_TABLE
        ld b,8
.set:   ld c,0
.l:     push hl
        ld a,c
        and 7
        jr z,.k                                 ; entry 0: black
        ld e,a
        ld d,0
        add hl,de
        ld a,(hl)
        and 7
.k:     or a
        jr z,.d
        bit 3,c
        jr z,.d
        or 8
.d:     call rgb
        ld a,l
        nextreg 0x44,a
        ld a,h
        nextreg 0x44,a
        pop hl
        inc c
        bit 4,c
        jr z,.l
        ld de,8
        add hl,de
        djnz .set
        ret
rgb:    add a,a                                 ; A = 0-15 -> L, H: the two bytes of the ULA's own colour
        ld e,a
        ld d,0
        ld hl,shades
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ret
shades: DB 0x00,0, 0x02,1, 0xA0,0, 0xA2,1, 0x14,0, 0x16,1, 0xB4,0, 0xB6,1       ; the ULA's: 5 of 7
        DB 0x00,0, 0x03,1, 0xE0,0, 0xE7,1, 0x1C,0, 0x1F,1, 0xFC,0, 0xFF,1       ; bright: 7 of 7 (magenta: not the empty colour)
; the keys are in C: left 4, right 3, up 2, down 1, fire 0. Kempston: right 0, left 1, down 2, up 3, buttons 4-6
t_pad:  in a,(0x1F)
        ld e,a
        and 0x03
        cp 0x03
        jr z,.x                                 ; left and right at once: no pad there
        ld a,e
        and 0x0C
        cp 0x0C
        jr z,.x
        ld a,e
        and 0x70
        jr z,.r
        set 0,c
.r:     rr e
        jr nc,.l
        set 3,c
.l:     rr e
        jr nc,.d
        set 4,c
.d:     rr e
        jr nc,.u
        set 1,c
.u:     rr e
        jr nc,.x
        set 2,c
.x:     ld a,c
        pop bc
        pop de
        pop hl
        ret
; H is the game's pause and one half of G + H, the cheats menu's keys. H alone pauses as ever; with G too while H is held there is no pause.
; Until G is seen the menu's hook (in the game's own look at H) is not run: it would open the menu and the game would then stand in its pause
t_pause: push de
        ld e,0
.w:     ld a,0xFD
        in a,(0xFE)
        and 0x10
        jr nz,.n
        ld e,1
.n:     ld a,e
        or a
        call nz,SITE_LOCAL_PAUSE_KEY
        ld a,0xBF
        in a,(0xFE)
        and 0x10
        jr z,.w
        ld a,e
        pop de
        or a
        ret nz
        jp SITE_LOCAL_PAUSE_WAIT
rom_end:

        IFDEF PAINTED
        MMU 0,PG_HOOK                           ; the assembler's memory: the pages at slot 0 are kept apart
        ENDIF
        ORG 0x0080                              ; not-address: the hooks' page
v_sp:   DW 0
v_spd:  DB 0
v_n:    DB 0                                    ; sprites in the list
v_was:  DB 0                                    ; sprites on show
v_new:  DB 0                                    ; new patterns
v_gen:  DB 1                                    ; this pass
v_rr:   DB 0                                    ; the last slot given
v_n0:   DB 0                                    ; sprites before this figure
v_x0:   DB 0                                    ; its table column
v_w:    DB 0
v_mir:  DB 0                                    ; 8: mirrored
v_pal:  DB 0
v_y:    DB 0                                    ; sprite line of the pair of rows
v_vis:  DB 0                                    ; rows the original draws, still to come
v_left: DB 0                                    ; rows of the graphic, still to come
v_bx:   DB 0
v_slot: DB 0
v_paint: DB 0                                   ; 1: KINDS has other colours than the game's
v_body: DB 0
v_ready: DB 0                                   ; 1: there are silhouettes
v_str:  DW 0
v_t:    DW 0, 0, 0, 0, 0, 0                     ; the times that hold for this figure
t_norm: TIMES 110, 28, 37, 10, 219, 120
t_mirr: TIMES 158, 35, 36, 10, 322, 228
v_pace: DS 26
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_pace.asm"

; ---- a figure: IX = its record, IY = the graphic (width, height), HL = the stream at the first row seen, B = that row, C = rows seen
hk_plot: push bc
        push hl
        push ix
        push iy
        ld (v_str),hl
        ld a,b
        add a,14                                ; row 0 of the view = line 80 of the screen, 112 of the sprites
        add a,a
        add a,a
        add a,a
        ld (v_y),a
        ld a,c
        ld (v_vis),a
        HLIB_SPEED_IN_ABC v_spd
        call hlib_pace_open
        nextreg 0x51,PG_PAT
        ld a,(v_n)
        ld (v_n0),a
        ld a,(v_paint)
        or a
        call nz,kind
        ld a,(ix+6)
        ld (v_x0),a
        ld a,(iy+0)
        ld (v_w),a
        cp MAXW + 1
        jp nc,p_game
        ld a,(ix+3)
        ld c,a
        and 0x70
        ld (v_pal),a
        ld hl,t_norm
        ld a,c
        and 15
        ld a,0
        jr z,.nm
        ld hl,t_mirr
        ld a,8
.nm:    ld (v_mir),a
        ld de,v_t
        ld bc,12
        ldir
        ld a,(ix+7)                             ; rows cut off above
        neg
        bit 7,(ix+7)
        jr nz,.cut
        xor a
.cut:   ld c,a
        ld a,(iy+1)
        sub c
        ld (v_left),a
        ld iy,(v_t)
        call clear_rows
        bit 0,c
        jr z,.pair
        ld a,(v_y)                              ; an odd number: the first pair has its lower row alone, as in the whole figure
        sub 8
        ld (v_y),a
        jr .low
.pair:  ld ix,ROW0
        call read_row
.low:   ld a,(v_left)
        or a
        jr z,.put
        ld ix,ROW1
        call read_row
.put:   call put_pair
        jp c,p_game
        ld a,(v_vis)
        dec a
        bit 7,a
        jr nz,.done
        ld a,(v_left)
        or a
        jr z,.done
        ld a,(v_y)
        add a,16
        ld (v_y),a
        call clear_rows
        jr .pair
.done:  nextreg 0x55,HOME5
        push iy                                 ; units of 4 T -> sixteenths of a line: x 72 / 256
        pop hl
        srl h
        rr l
        srl h
        rr l
        ld d,h
        ld e,l
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        add hl,de
        ld de,-OWN
        add hl,de
        ld a,(v_spd)
        call hlib_pace_wait
        nextreg 0x51,0xFF
        HLIB_SPEED_OUT_A v_spd
        jp x_plot
p_game: nextreg 0x55,HOME5
        ld a,(v_n0)                             ; no room: what is in the list of it goes, the game draws it
        ld (v_n),a
        ld hl,0
        ld a,(v_spd)
        call hlib_pace_wait
        nextreg 0x51,0xFF
        HLIB_SPEED_OUT_A v_spd
        pop iy
        pop ix
        pop hl
        pop bc
        jp x_game

; the painted colours of the figure IY
kind:   push iy
        pop de
        ld hl,LIMITS
.l:     ld a,e
        sub (hl)
        inc hl
        ld a,d
        sbc a,(hl)
        inc hl
        jr c,.got
        inc hl
        jr .l
.got:   ld l,(hl)
        ld a,(hl)
        ld (v_body),a
        inc l
        ld a,(hl)
        ld (cellp.i1),a
        ld (cellp.i2),a
        inc l
        xor (hl)
        ld (cellp.x1),a
        ld (cellp.x2),a
        ret

clear_rows: ld hl,ROW0 + 1                      ; a graphic's high byte 0: an empty cell. One column more than the figure is wide
        ld de,8
        ld a,(v_w)
        inc a
        add a,a
        ld b,a
        xor a
.a:     ld (hl),a
        add hl,de
        djnz .a
        ret

; ---- a row of the stream into IX; IY = the time so far
read_row: ld a,(v_left)
        dec a
        ld (v_left),a
        ld a,(v_vis)                            ; a row below the view: only to make the pair whole, no time
        dec a
        ld (v_vis),a
        push iy
        push af
        ld de,(v_t + 2)
        add iy,de
        ld hl,(v_str)
        ld a,(v_w)
        ld b,a
.cell:  ld a,(hl)
        and 7
        jr z,.at
        ld c,a
        push hl
        ld de,(v_t + 4)
        add iy,de
        ld de,(v_t + 6)
.sk:    add iy,de
        push de
        ld de,COL
        add ix,de
        pop de
        dec b
        dec c
        jr nz,.sk
        pop hl
        ld a,b
        dec a
        cp MAXW
        jr c,.at
        inc hl                                  ; past the row's end: as the game, the next row
        inc hl
        jp .end
.at:    inc hl
        ld a,(hl)
        or a
        jr z,.none
        dec hl
        ld (ix+3),l
        ld (ix+4),h
        ld a,(hl)
        and 0xF8
        ld e,a
        inc hl
        ld a,(hl)
        and 0x7F
        ld d,a
        ld (ix+0),e
        ld (ix+1),d
        push hl
        ld hl,-SITE_LOCAL_CELL_PICTURES         ; the cell's attribute: 40 = the edge
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld de,SITE_LOCAL_CELL_ATTRS
        add hl,de
        ld a,(hl)
        cp 0x40
        jr nz,.own
        ld a,CLEAR * 0x11
        ld de,(v_t + 8)
        jr .set
.own:   ld e,a
        and 7
        jr z,.col                               ; black, bright or not
        bit 6,e
        jr z,.col
        or 8
.col:   ld e,a
        ld a,(v_body)
        or a
        jr z,.cc
        ld e,a
.cc:    ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
        or e
        ld de,(v_t + 10)
.set:   ld (ix+2),a
        add iy,de
        pop hl
        ld a,(hl)
        inc hl
        ld de,COL
        add ix,de
        dec b
        jr z,.end
        rlca
        jp nc,.cell
        ld de,(v_t + 6)                         ; the row's last cell: the rest is stepped over
.rest:  add iy,de
        djnz .rest
        jr .end
.none:  inc hl
        ld de,COL
        add ix,de
        dec b
        jp nz,.cell
.end:   ld (v_str),hl
        pop af
        pop de
        bit 7,a
        ret z
        push de
        pop iy
        ret

; ---- the pair of rows -> sprites. CF: no room
put_pair: xor a
        ld (v_bx),a
        ld ix,ROW0
.l:     ld a,(ix+1)
        or (ix+9)
        jp z,.one
        ld a,(v_mir)                            ; its column in the table
        or a
        ld a,(v_bx)
        jr z,.nm
        neg
        ld c,a
        ld a,(v_w)
        dec a
        dec a
        add a,c
.nm:    ld c,a
        ld a,(v_x0)
        add a,c
        ld c,a
        sub FIRST
        cp COLS
        jp nc,.two
        ld a,(v_n)
        cp NSPR
        jp nc,.full
        ld a,(ix+1)                             ; known by the address of its first cell in the stream
        or a
        ld l,(ix+3)
        ld h,(ix+4)
        jr nz,.key
        ld a,(ix+COL+1)
        or a
        ld l,(ix+COL+3)
        ld h,(ix+COL+4)
        jr nz,.key
        ld l,(ix+11)
        ld h,(ix+12)
.key:   ld a,h
        sub BASE
        cp STREAMS
        jp nc,.full
        push bc
        push hl
        add a,SLOTOF >> 8
        ld h,a
        ld a,(hl)
        cp 0xFF
        jr nz,.have
        pop hl
        push hl
        call give
        jr nc,.have
        pop hl
        pop bc
        scf
        ret
.have:  pop hl
        pop bc
        ld (v_slot),a
        ld l,a
        ld h,MARK >> 8
        ld a,(v_gen)
        ld (hl),a
        ld a,(v_n)                              ; the sprite: 5 bytes
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,LIST
        add hl,de
        ld a,c                                  ; x = 32 + 8 * (column - 8)
        sub 4
        ld c,0
        add a,a
        add a,a
        add a,a
        rl c
        ld (hl),a
        inc hl
        ld a,(v_y)
        ld (hl),a
        inc hl
        ld a,(v_pal)
        ld b,a
        ld a,(v_mir)
        or b
        or c
        ld (hl),a
        inc hl
        ld a,(v_slot)
        srl a
        ld b,0
        rr b                                    ; bit 7: the half
        srl b
        or 0xC0
        ld (hl),a
        inc hl
        ld a,b
        or 0x80
        ld (hl),a
        ld hl,v_n
        inc (hl)
.two:   ld a,(v_bx)
        inc a
        ld (v_bx),a
        ld de,COL
        add ix,de
.one:   ld a,(v_bx)
        inc a
        ld (v_bx),a
        ld de,COL
        add ix,de
        ld b,a
        ld a,(v_w)
        dec a
        cp b
        jp nc,.l
        or a
        ret
.full:  scf
        ret

; ---- a slot no sprite of this pass uses for the block at IX, known by HL -> A; its pattern made. CF: none
give:   ld a,(v_new)
        cp NNEW
        ccf
        ret c
        ld b,NSPR
        ld a,(v_gen)
        ld c,a
        ld d,MARK >> 8
        ld a,(v_rr)
        ld e,a
.f:     inc e
        res 7,e
        ld a,(de)
        cp c
        jr nz,.got
        djnz .f
        scf
        ret
.got:   ld a,e
        ld (v_rr),a
        push hl
        ld d,KEYLO >> 8                         ; what it held is forgotten
        ld a,(de)
        ld l,a
        set 7,e
        ld a,(de)
        or a
        jr z,.new
        sub BASE - (SLOTOF >> 8)
        ld h,a
        ld (hl),0xFF
.new:   pop hl
        ld a,h
        ld (de),a
        res 7,e
        ld a,l
        ld (de),a
        ld a,h
        sub BASE - (SLOTOF >> 8)
        ld h,a
        ld (hl),e
        push de
        ld a,(v_new)
        ld l,a
        inc a
        ld (v_new),a
        ld h,STAGED >> 8
        ld a,l
        add a,STAGED & 255
        ld l,a
        ld (hl),e
        sub STAGED & 255                        ; its bytes: PATS + 128 * number
        ld d,a
        ld e,0
        srl d
        rr e
        ld a,d
        add a,PATS >> 8
        ld d,a
        push ix
        call cellp
        ld bc,COL
        add ix,bc
        ld a,e
        add a,4 - 64
        ld e,a
        call cellp
        ld bc,8 - COL
        add ix,bc
        ld a,e
        sub 4
        ld e,a
        call cellp
        ld bc,COL
        add ix,bc
        ld a,e
        add a,4 - 64
        ld e,a
        call cellp
        pop ix
        pop de
        ld a,e
        or a
        ret
; the bytes of the cell at IX in the masks from page C on -> HL, at slot 5
mask:   ld l,(ix+3)
        ld a,(ix+4)
        sub BASE
        ld h,a
        add hl,hl
        add hl,hl
        ld a,h
        rlca
        rlca
        rlca
        and 1
        add a,c
        nextreg 0x55,a
        ld a,h
        and 0x1F
        or MASKW >> 8
        ld h,a
        ret
; CELL, and in a painted build its black dots in the kind's colours: those of the outline (PG_RING) and those inside
cellp:  call cell
        ld a,(v_paint)
        or a
        ret z
        ld c,PG_RING
        call mask
        ld a,e
        sub 64
        ld e,a
.r:     ld c,(hl)
        inc l
        push hl
        ld b,4
.b:     sla c
        sbc a,a
.x1:    EQU $ + 1
        and 0
.i1:    EQU $ + 1
        xor 0
        and 0xF0
        ld l,a
        sla c
        sbc a,a
.x2:    EQU $ + 1
        and 0
.i2:    EQU $ + 1
        xor 0
        and 0x0F
        ld h,a
        ld a,(de)
        and 0xF0
        jr z,.hi
        ld l,0
.hi:    ld a,(de)
        and 0x0F
        jr z,.lo
        ld h,0
.lo:    ld a,(de)
        or l
        or h
        ld (de),a
        inc e
        djnz .b
        pop hl
        ld a,e
        add a,4
        ld e,a
        ld a,l
        and 7
        jr nz,.r
        ret
; a cell at IX -> 8 lines of 4 bytes at DE, 8 apart; DE moves on by 64
cell:   ld a,(ix+1)
        or a
        jp z,.none
        ld h,a
        ld l,(ix+0)
        ld a,(ix+2)
        ld (.c1),a
        ld (.c2),a
        ld (.c3),a
        ld (.c4),a
        ld b,NIB >> 8
        ld a,8
.l:     push af
        ld a,(hl)
        and 0xF0
        rrca
        rrca
        rrca
        ld c,a
        ld a,(bc)
.c1:    EQU $ + 1
        and 0
        ld (de),a
        inc e
        inc c
        ld a,(bc)
.c2:    EQU $ + 1
        and 0
        ld (de),a
        inc e
        ld a,(hl)
        and 0x0F
        add a,a
        ld c,a
        ld a,(bc)
.c3:    EQU $ + 1
        and 0
        ld (de),a
        inc e
        inc c
        ld a,(bc)
.c4:    EQU $ + 1
        and 0
        ld (de),a
        ld a,e
        add a,5
        ld e,a
        inc l
        pop af
        dec a
        jr nz,.l
        ld c,PG_MASK                            ; what lies outside the silhouette is made transparent: 8 bytes, 1 bits
        call mask
        xor a
        DUP 7
        or (hl)
        inc l
        EDUP
        or (hl)
        ret z                                   ; nothing: a cell inside the figure
        ld a,l
        and 0xF8
        ld l,a
        ld a,e
        sub 64
        ld e,a
.m:     ld a,(hl)
        or a
        jr z,.sk
        push hl
        ld l,a
        and 0xF0
        rrca
        rrca
        rrca
        call .two
        ld a,l
        and 0x0F
        add a,a
        call .two
        pop hl
        ld a,e
        sub 4
        ld e,a
.sk:    ld a,e
        add a,8
        ld e,a
        inc l
        ld a,l
        and 7
        jr nz,.m
        ret
.two:   ld c,a
        ld a,(bc)
        and CLEAR * 0x11
        ld h,a
        ld a,(de)
        or h
        ld (de),a
        inc e
        inc c
        ld a,(bc)
        and CLEAR * 0x11
        ld h,a
        ld a,(de)
        or h
        ld (de),a
        inc e
        ret
.none:  ld b,8
        ld a,CLEAR * 0x11
.n:     ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
        inc e
        ld (de),a
        ld c,a
        ld a,e
        add a,5
        ld e,a
        ld a,c
        djnz .n
        ret

; ---- behind row 5 of the copy: IX and the other set are the copier's; DE is the next row's place
hk_show: ld a,ixl
        cp CROW
        jp nz,.late
        HLIB_SPEED_IN_ABC v_spd
        call hlib_debt_open
        nextreg 0x51,PG_PAT
        ld a,(v_new)
        or a
        jp z,.nop
        ld d,a
        ld e,STAGED & 255
        ld hl,PATS
.p:     push de
        ld d,STAGED >> 8
        ld a,(de)
        rrca                                    ; bit 7: the half, bits 0-5 the pattern
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x005B                            ; not-address: port, B = 0
        ld a,8
.o:     DUP 16
        outi
        EDUP
        dec a
        jp nz,.o
        pop de
        inc e
        dec d
        jp nz,.p
.nop:   nextreg 0x51,0xFF
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_n)
        or a
        jr z,.hide
        ld d,a
        ld hl,LIST
        ld c,0x57
.a:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.a
.hide:  ld a,(v_n)
        ld d,a
        ld a,(v_was)
        sub d
        jr z,.done
        jr c,.done
        ld d,a
        ld c,0x57
        xor a
.h:     out (c),a                               ; attribute 3 = 0: off, four bytes
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.h
.done:  ld a,(v_n)
        ld (v_was),a
        nextreg 0x1C,2                          ; the view's window: 16-231, 80-191
        nextreg 0x19,16
        nextreg 0x19,231
        nextreg 0x19,80
        nextreg 0x19,191
        nextreg 0x15,1
        call next_pass
        ld a,SHOWN
        call hlib_debt_close
        ld hl,t_fast                            ; the copy catches up with the beam: the rows behind this one at 28 MHz, each in a window of its own.
.site:  ld (SITE_LOCAL_COPY_ROW + 1),hl         ; What is owed goes off their time, and the last one ends when the original's does
        ld a,ixl
        cp CLAST
        jr z,.out
.open:  call hlib_pace_open
.back:  ld e,(ix+0)
        ld d,(ix+1)
        jp x_show
.late:  ld hl,CTIME
        ld a,(v_spd)
        call hlib_pace_wait
        ld a,ixl
        cp CLAST
        jr nz,.open
        ld hl,t_row
        jr .site
.out:   HLIB_SPEED_OUT_A v_spd
        jr .back
next_pass: xor a
        ld (v_n),a
        ld (v_new),a
        ld hl,v_gen
        inc (hl)
        ret nz
        inc (hl)
        ld hl,MARK
        ld b,NSPR
.m:     ld (hl),a
        inc l
        djnz .m
        ret

; ---- new graphics: every known pattern is forgotten
hk_load: HLIB_SPEED_IN_ABC v_spd
        ld de,KEYHI
        ld b,NSPR
.l:     ld a,(de)
        or a
        jr z,.n
        sub BASE - (SLOTOF >> 8)
        ld h,a
        xor a
        ld (de),a
        res 7,e
        ld a,(de)
        ld l,a
        set 7,e
        ld (hl),0xFF
.n:     inc e
        djnz .l
        call next_pass
        HLIB_SPEED_OUT_A v_spd
        jp x_load
code_end:
        ASSERT rom_end <= 0x3C98
        DISPLAY "code ends at ",/H,code_end," ROM part at ",/H,rom_end
        ASSERT code_end <= SLOTOF

        IFNDEF PAINTED
        SAVEBIN "shadow_warriors_rom.bin",ROM_ORG,rom_end - ROM_ORG
        SAVEBIN "shadow_warriors_code.bin",0x0080,code_end - 0x0080
        ENDIF

        IFDEF PAINTED
        MMU 0,PG_SHP
        ENDIF
        INCLUDE "shadow_warriors_shapes.asm"
        ASSERT shp_end <= SSTACK - 0x100
        DISPLAY "silhouettes end at ",/H,shp_end
        IFNDEF PAINTED
        SAVEBIN "shadow_warriors_shapes.bin",0x0080,shp_end - 0x0080
        ENDIF

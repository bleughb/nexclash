; Rastan (Imagine 1988, 48K): the hero, his weapon, the enemies, shots and things to pick up as hardware sprites in colours of their own, and
; the twelve parts of the tape in memory. nexclash/rastan.py builds it and puts the sites in; games/rastan.md has the measurements.
;
; The game keeps the view as a list of 32 by 16 cells, 8 bytes and a colour each. Once an update it copies the cells that figures stand on,
; draws the figures into the copies (a mask and a picture a byte), points the list at them, sends the list to the screen and puts it back. The
; figures are black lines on whatever colour the cell has. Here they stay out of the list:
;
;   h_fig       a figure is clipped and placed, its composition would start: noted instead (what, where, which picture)
;   h_obj       the same for one of the 8 small objects
;   h_show      for the game's copy to the screen: the noted figures become sprites in the pattern half that is not on show, the time the
;               original takes for its composition is waited out, the copy runs at 28 MHz, the new sprites go on with it, and the rest of
;               the copy's own time is waited out
;   h_restore   nothing to put back, unless a figure was composed as the original does it
;   h_over h_end h_done    play stops: the figures go into the screen as the original leaves them there, sprites off
;   h_clear     a cleared screen has no sprites; the first one of all makes the tables
;   h_load      a part comes from its pages, not from the tape: no messages, no key
;   h_keys h_start h_wait h_tune   a pad works whichever controls are chosen, a second button jumps
;   h_isr       an interrupt inside a hook runs at the game's speed, and its time is not the hook's
;
; Every picture has a rim of paper one dot wide: that rim is the black outline here, the ink stays black, the paper inside takes the figure's
; colour. A few pictures are nearly all ink: there the ink takes the colour and all paper is black.
;
; This page is at 0x2000 throughout, over the ROM. The game reads the ROM below 0x0600 (0xB20A, while it looks for a rope with a wrong mask).
; The stack is at the top of memory. R is read by the game for chance only, so the hooks do not keep it.
        DEVICE ZXSPECTRUMNEXT
PARTS      EQU 32                               ; 8K pages: the twelve parts, two pages each, in banks 16 to 27
COLOURS    EQU 25                               ; the page with the figures' colours by part
KINDS      EQU 16
MAXTILE    EQU 64                               ; sprites: half of the patterns (measured: 52 at most, not one left out)
RECORDS    EQU 13 + 8                           ; every figure and every object
REC        EQU 8                                ; kind, column, row, width, height, how, picture
R_KIND     EQU 0
R_COL      EQU 1
R_ROW      EQU 2
R_W        EQU 3                                ; cells; 0: a small object
R_H        EQU 4
R_HOW      EQU 5                                ; bit 0 the ink takes the colour, bit 1 turned left to right, bit 2 a red object
R_PIC      EQU 6
K_HERO     EQU 0
K_WEAPON   EQU 1
K_BOSS     EQU 11
K_ITEM     EQU 12
K_BURST    EQU 13
K_OWN      EQU 14
K_SHOT     EQU 15
TYPES      EQU 18                               ; types of figures in the table
; what the original takes, in 14 T: a sixteenth of a line (measured, games/rastan.md), with the waits of a 48K's memory at 0x4000 to 0x7FFF
; (1.3 % of an update). Composing a figure and putting its cells back:
T_FIG      EQU -69                              ; a figure, less the hook's own time, which is longer
T_ROW      EQU 17                               ; a row of cells
T_CELL     EQU 62                               ; a cell
T_ROW_M    EQU 21                               ; the same turned left to right
T_CELL_M   EQU 83
T_OBJ      EQU 30                               ; a small object, less the hook's
T_COPY     EQU 11264                            ; the copy to the screen and the look at 13 figures for cells to put back, less what the show leaves unmeasured

VIEW_X     EQU SITE_LOCAL_VAR_VIEW_X
VIEW_Y     EQU SITE_LOCAL_VAR_VIEW_Y

        INCLUDE "lib/hlib_speed.asm"
        MACRO SPEED_IN                          ; A, F, B, C lost. v_busy first: the interrupt routine goes to the game's speed from here on
        ld a,1
        ld (v_busy),a
        HLIB_SPEED_IN_ABC v_speed
        ENDM
        MACRO SPEED_OUT                         ; A, F lost
        ld a,(v_speed)
        nextreg 0x07,a
        ENDM

        ORG 0x2000
hooks_org:
; ---- the options (nxc's menu changes these bytes)
opt_colour: db 1                                ; 0: the original's own drawing, nothing of it touched
opt_scene: db 0                                 ; 1: Painted scenery: view, panel and figures from the pack beside the patch, if it is there

; ---- a figure. IY its record, HL its first cell in the list; everything the game worked out for it is in the record already
h_fig:  ld a,(opt_colour)
        or a
        jr z,.plain
        ld a,(iy+3)                             ; rows and columns in view
        or a
        jp z,SITE_LOCAL_FIGURE_NEXT
        ld a,(iy+4)
        or a
        jp z,SITE_LOCAL_FIGURE_NEXT
        push hl
        push de
        call begin
        ld a,(iy+9)
        inc a
        srl a
        ld d,a
        ld a,(iy+8)
        inc a
        srl a
        ld e,a
        mul d,e
        ld a,(n_tile)
        add a,e
        cp MAXTILE + 1
        jr c,.fits
        ld hl,(v_comp)                          ; no room: composed as the original does it, and put back by h_restore
        push iy
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_comp),hl
        ld hl,n_comp
        inc (hl)
        pop de
        pop hl
.plain: ld a,(iy+3)                             ; the instruction this stands in for
        jp SITE_LOCAL_FIGURE_GO
.fits:  ld (n_tile),a
        ld hl,(v_rec)
        call kind                               ; A the kind, C bit 0: its ink takes the colour
        ld (hl),a
        inc hl
        ld a,(VIEW_X + 1)                       ; the picture's left cell in the view: x is in half cells
        add a,a
        add a,a
        ld b,a
        ld a,(VIEW_X)
        or b
        ld b,a
        ld d,(iy+6)
        ld e,(iy+5)
        srl d
        rr e
        ld a,e
        sub b
        ld (hl),a
        inc hl
        ld a,(VIEW_Y + 1)
        add a,a
        add a,a
        ld b,a
        ld a,(VIEW_Y)
        or b
        ld b,a
        ld a,(iy+7)
        sub b
        ld (hl),a
        inc hl
        ld a,(iy+9)
        ld (hl),a
        inc hl
        ld a,(iy+8)
        ld (hl),a
        inc hl
        ld a,(iy+0x2F)                          ; the step its legs are at, from the next record: bits 6 and 7. Its own by its place: 4 and 5
        and 3
        add a,a
        add a,a
        ld b,a
        ld a,(iy+0)
        and 2
        ld a,(iy+5)
        jr z,.step
        neg                                     ; turned: it walks to the left
.step:  and 3
        or b
        swapnib
        or c
        ld c,a
        ld a,(iy+0)
        and 2
        or c
        ld (hl),a
        inc hl
        ld a,(iy+0)                             ; the picture half a cell on: when x is odd, or turned, not both
        rrca
        xor (iy+5)
        and 1
        ld e,(iy+0x17)
        ld d,(iy+0x18)
        jr z,.pic
        ex de,hl
        ld c,(iy+0x19)
        ld b,(iy+0x1A)
        add hl,bc
        ex de,hl
.pic:   ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_rec),hl
        call inverse
        ld hl,n_rec
        inc (hl)
        ; the time the original takes for it
        bit 1,(iy+0)
        ld bc,T_ROW * 256 + T_CELL
        jr z,.t
        ld bc,T_ROW_M * 256 + T_CELL_M
.t:     ld d,c
        ld e,(iy+4)
        mul d,e
        ld a,b
        add de,a                                ; a row of it
        ld a,(iy+3)
        ld b,a
        ld hl,(v_owed)
.r:     add hl,de
        djnz .r
        ld de,T_FIG
        add hl,de
        ld (v_owed),hl
        pop de
        pop hl
        jp SITE_LOCAL_FIGURE_DRAWN

; begin: the first figure or object of an update: the lists are empty. AF lost
begin:  ld a,(v_fresh)
        or a
        ret z
        push hl
        xor a
        ld (v_fresh),a
        ld (n_rec),a
        ld (n_tile),a
        ld (n_comp),a
        ld h,a
        ld l,a
        ld (v_owed),hl
        ld hl,recs
        ld (v_rec),hl
        ld hl,comps
        ld (v_comp),hl
        pop hl
        ret

; kind: A the kind of the figure at IY, C 1 when the ink of its picture takes the colour. DE, B lost
kind:   push hl
        ld c,0
        push iy
        pop hl
        ld de,SITE_LOCAL_WEAPON_RECORD
        or a
        sbc hl,de
        pop hl
        ld a,K_HERO
        ret c
        ld a,K_WEAPON
        ret z
        ld a,(iy+0x10)
        cp 0xFF
        jr nz,.type
        ld a,(iy+8)                             ; things to pick up are 2 cells high
        cp 2
        ld a,K_ITEM
        ret z
        inc a
        ret
.type:  or a
        jp p,.t
        ld a,K_ITEM                             ; a weapon to pick up
        ret
.t:     cp TYPES
        ld b,a
        ld a,K_BOSS
        ret nc
        push hl
        ld hl,types
        ld a,b
        add hl,a
        ld a,(hl)
        pop hl
        rlca
        jr nc,.n
        inc c
.n:     rrca
        and 0x7F
        ret
; by type, bit 7: the pictures of this type are nearly all ink
types:  db K_BOSS                               ; 00 the bosses
        db 2                                    ; 01 four-legged beast
        db 3,3                                  ; 02 03 skeleton with four arms
        db 4,4                                  ; 04 05 soldier
        db 0x85                                 ; 06 bat
        db 6,6                                  ; 07 08 wizard
        db 7,0x87                               ; 09 0A horned fighter
        db K_WEAPON                             ; 0B its sword: a blade as the hero's
        db 8                                    ; 0C snake
        db 9,9                                  ; 0D 0E lizard man
        db 10,0x8A,0x8A                         ; 0F 10 11 skeleton with a shield, his sword

; inverse: the picture just noted (its record ends at HL) is one of four that are nearly all ink. AF, BC, DE lost
inverse:
        push hl
        ld b,4
        ld hl,.list
.l:     ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,.no
        cp d
        jr z,.yes
.no:    djnz .l
        pop hl
        ret
.yes:   pop hl
        push hl
        ld de,R_HOW - REC
        add hl,de
        set 0,(hl)
        pop hl
        ret
.list:  dw SITE_LOCAL_PICTURE_BURST, SITE_LOCAL_PICTURE_GEM, SITE_LOCAL_PICTURE_THING_A, SITE_LOCAL_PICTURE_THING_B

; ---- a small object. IY its record, HL its place in the list, its picture on the stack
h_obj:  ld a,(opt_colour)
        or a
        jr z,.plain
        call begin
        ld a,(n_tile)
        cp MAXTILE
        jr nc,.plain
        inc a
        ld (n_tile),a
        ld a,(hl)                               ; the list keeps its cell; the game puts it back itself at the end of the update
        ld (iy+8),a
        inc hl
        ld a,(hl)
        ld (iy+9),a
        pop de
        ld hl,(v_rec)
        ld a,(iy+0)
        rlca
        ld a,K_OWN
        jr c,.k
        inc a
.k:     ld (hl),a
        inc hl
        ld a,(iy+1)
        ld (hl),a
        inc hl
        ld a,(iy+2)
        ld (hl),a
        inc hl
        ld (hl),0
        inc hl
        ld (hl),0
        inc hl
        ld a,(iy+0)
        and 4
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_rec),hl
        ld hl,n_rec
        inc (hl)
        ld hl,(v_owed)
        ld a,T_OBJ
        add hl,a
        ld (v_owed),hl
        jp SITE_LOCAL_OBJECT_NEXT
.plain: ld c,(iy+0x0A)                          ; the instruction this stands in for
        jp SITE_LOCAL_OBJECT_GO

; ---- the copy to the screen
h_show: ld a,(opt_colour)
        or a
        jp z,SITE_COPIER_ENTRY
        SPEED_IN
        call hlib_pace_open
        call begin                              ; an update without a figure
        nextreg 0x50,COLOURS                    ; painted: the figures' code is there
        call make
        nextreg 0x50,0xFF
        SPEED_OUT                               ; interrupts are on: the wait at the game's speed
        ld hl,(v_owed)
        ld a,(v_speed)
        call hlib_pace_wait
        nextreg 0x07,3
        call hlib_pace_open
        ld a,(v_paint)
        or a
        jr z,.copy
        nextreg 0x50,COLOURS
        call sc_draw                            ; the painted view into the Layer 2 that is not on show
        call pn_show                            ; and what changed in the painted panel
        nextreg 0x50,0xFF
.copy:  call SITE_COPIER_ENTRY
        ld a,(v_paint)
        or a
        jr z,.go
        nextreg 0x50,COLOURS
        call sc_flip                            ; the other Layer 2 on show, and with it the sprites
        nextreg 0x50,0xFF
.go:    call commit
        ld a,(v_panel)
        or a
        call z,panel
        ld a,1
        ld (v_fresh),a
        SPEED_OUT                               ; the picture is there; the original would still be copying
        ld hl,T_COPY
        ld a,(v_speed)
        call hlib_pace_wait
        xor a
        ld (v_busy),a
        ret

; panel: the sword beside the lives in the colour the blade has in play: all of it in the bright white. Once, after a clear of the screen
panel:  ld hl,HW_ATTR + 19 * 32 + 26
        ld b,4
.c:     set 6,(hl)
        inc l
        djnz .c
        ld a,1
        ld (v_panel),a
        ret

; ---- the list put back
h_restore:
        ld a,(opt_colour)
        or a
        jp z,SITE_LOCAL_RESTORE_ENTRY
        ld a,(n_comp)
        or a
        ret z
        ld hl,(v_comp)
.f:     push af
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)
        push hl
        push de
        pop iy
        ld b,1
        call SITE_LOCAL_RESTORE_SLOT
        pop hl
        pop af
        dec a
        jr nz,.f
        ret

; ---- the sprites of what was noted, objects first: a later sprite is in front, as the later figure is in the original
make:   ld hl,attrs
        ld (v_attr),hl
        xor a
        ld (v_made),a
        ld a,(v_half)
        xor 64
        ld (v_half),a
        ld (v_pat),a
        ld a,(n_rec)
        or a
        ret z
        ld b,a
        ld hl,recs
.r:     push bc
        ld de,g_kind
        ld bc,REC
        ldir
        push hl
        call one
        call hlib_pace_tick
        pop hl
        pop bc
        djnz .r
        ret

one:    ld a,(v_paint)
        or a
        jp nz,sc_one                            ; painted; it comes back to .own for what it does not have
.own:   xor a
        ld (v_dot),a
        ld a,(g_w)
        or a
        jr nz,.fig
        call object                             ; a picture of 2 by 2 cells, a dot further to the left and up
        jr .how
.fig:   call planes
.how:   ld a,(g_how)
        rrca
        ld hl,0xA32F                            ; CPL / AND E / AND C; not-address: three opcodes, the paper inside
        ld a,0xA1
        jr nc,.code
        ld hl,0                                 ; the ink itself
        ld a,l
.code:  ld (byte.how),hl
        ld (byte.how + 2),a
.tiles:                                         ; the painting (rastan_paint.asm) comes back here
        ; its tiles of 2 by 2 cells, row by row
        ld a,(g_row)
        ld c,a
        ld l,1
        ld a,(g_h)
.y:     ld b,a                                  ; B rows of cells left, C the row in the view, L the line in the planes
        ld a,c
        inc a
        cp 17                                   ; -1 to 15: some of it is in view
        jr nc,.yn
        ld h,high planes_at + 1
        ld a,(g_w)
.x:     ld d,a                                  ; D columns left
        call column
        inc a
        cp 33
        jr nc,.xn
        push bc
        push de
        push hl
        call tile
        pop hl
        pop de
        pop bc
.xn:    inc h
        inc h
        ld a,d
        sub 2
        jr z,.yn
        jr nc,.x
.yn:    ld a,l
        add a,16
        ld l,a
        inc c
        inc c
        ld a,b
        sub 2
        ret z
        ret c
        jr .y

; column: A = the view's column of the tile at H (turned pictures count from their other end). E lost
column: ld a,(g_how)
        and 2
        ld a,h
        jr nz,.m
        sub high planes_at + 1
        ld e,a
        ld a,(g_col)
        add a,e
        ret
.m:     sub high planes_at + 1 - 2
        ld e,a
        ld a,(g_w)
        sub e
        ld e,a
        ld a,(g_col)
        add a,e
        ret

; tile: 16 by 16 dots of the planes from column H, line L into the next pattern; B rows and D columns of cells are left of the picture, C and E - 1
; its place in the view. No sprite when there is nothing in it.
tile:   dec a
        ld (v_col),a
        ld a,c
        ld (v_row),a
        ld a,16
        dec b
        jr nz,.rows
        rrca                                    ; its last row of cells: 8 lines, then nothing
.rows:  ld (v_lines),a
        ld a,d
        dec a
        ld (v_two),a                            ; 0: only one column is left
        ld a,(v_pat)
        ld bc,HW_PORT_SPRITE_SLOT
        rrca                                    ; the port's bit 7: the second half of a 256-byte pattern
        out (c),a
        ld a,(v_lines)
        ld b,a
        exx
        ld h,high PIX
        ld b,0
        exx
.l:
.one:   call byte                               ; h_over puts another routine here
        ld a,(v_two)
        or a
        jr z,.pad
        inc h
.two:   call byte
        dec h
        jr .n
.pad:   xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
.n:     inc l
        djnz .l
        ld a,(v_lines)
        cp 16
        jr z,.full
        ld b,64
        xor a
.z:     out (0x5B),a
        djnz .z
.full:  exx
        ld a,b
        exx
        or a
        ret z                                   ; nothing in it: the next tile takes the pattern
; the next sprite
        ld de,(v_attr)
        ld a,(v_dot)
        ld c,a
        ld a,(v_col)                            ; -1 to 31: x = 8 * column + 32, less the dot
        add a,4
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld a,l
        sub c
        jr nc,.x
        dec b
.x:     ld (de),a
        inc de
        ld a,(v_row)                            ; -1 to 15: y = 8 * row + 16 + 32, less the dot
        add a,6
        add a,a
        add a,a
        add a,a
        sub c
        ld (de),a
        inc de
        ld a,(g_kind)
        swapnib
        ld c,a
        ld a,(g_how)
        and 2
        add a,a
        add a,a                                 ; turned left to right by the sprite itself
        or c
        or b
        ld (de),a
        inc de
        ld hl,v_pat
        ld a,(hl)
        inc (hl)
        rrca
        ld c,a
        and 0x3F
        or 0xC0                                 ; shown, five bytes
        ld (de),a
        inc de
        ld a,c
        rrca
        and 0x40
        or 0x80                                 ; 4 bits a dot
        ld (de),a
        inc de
        ld (v_attr),de
        ld hl,v_made
        inc (hl)
        ret

; byte: 8 dots at HL (H the column, L the line; the ink is at L + 128): 1 for a black dot, 2 for a coloured one. A, C, E lost
byte:   ld c,(hl)                               ; what is not clear
        inc c
        dec c
        jr z,.none
        dec h                                   ; and stays so when moved a dot to either side, up and down
        ld a,(hl)
        inc h
        rra
        ld a,c
        rra
        ld e,a
        inc h
        ld a,(hl)
        dec h
        rla
        ld a,c
        rla
        and e
        dec l
        and (hl)
        inc l
        inc l
        and (hl)
        dec l
        ld e,a
        set 7,l
        ld a,(hl)
        res 7,l
.how:   cpl                                     ; the paper inside; or three NOPs: the ink
        and e
        and c
        ld e,a
        swapnib
        xor c
        and 0x0F
        xor c
        exx
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        dec h
        ld b,1
        exx
        ld a,c
        swapnib
        xor e
        and 0xF0
        xor e
        exx
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        dec h
        exx
        ret
.none:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; planes: the noted picture apart: a page a column from planes_at + 1 page on; lines from 1: not clear, lines from 129: ink. Round it 255: a dot at the
; picture's edge is no rim, or pictures that are put together would show a line between them.
planes: ld de,(g_pic)
        ld l,1
        ld a,(g_h)
.r:     push af
        ld a,(g_w)
        ld b,a
        ld h,high planes_at + 1
.c:     push bc
        ld b,8
.d:     ld a,(de)                               ; the mask: 1 leaves the background
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        set 7,l
        ld (hl),a
        res 7,l
        or c
        ld (hl),a
        inc l
        djnz .d
        ld a,l
        sub 8
        ld l,a
        inc h
        pop bc
        djnz .c
        ld a,l
        add a,8
        ld l,a
        pop af
        dec a
        jr nz,.r
        ld a,(g_w)
        ld b,a
        ld h,high planes_at + 1
.g:     ld (hl),255                             ; below it
        inc h
        djnz .g
        ld b,l
        dec b
        ld l,1
.e:     ld (hl),255                             ; to its right
        inc l
        djnz .e
        ret

; object: the 8 by 8 dots of a small object, ink, a dot into 2 by 2 cells, with a black dot on every side of each
object: ld a,1
        ld (v_dot),a
        ld hl,g_how
        set 0,(hl)
        ld a,2
        ld (g_w),a
        ld (g_h),a
        ld h,high planes_at + 1
        call .clear
        call .clear
        ld de,(g_pic)
        ld hl,(high planes_at + 1) * 256 + 130
        ld b,8
.i:     ld a,(de)
        inc de
        srl a
        ld (hl),a
        ld a,0
        rra
        inc h
        ld (hl),a
        dec h
        inc l
        djnz .i
        ld l,129                                ; 10 lines
        ld b,10
.s:     ld d,(hl)
        inc h
        ld e,(hl)                               ; DE the line
        push hl
        ld h,d
        ld l,e
        add hl,hl
        ld a,h
        or d
        ld h,a
        ld a,l
        or e
        ld l,a
        srl d
        rr e
        ld a,h
        or d
        ld d,a
        ld a,l
        or e
        ld e,a
        pop hl
        ld a,e                                  ; the right column
        dec l
        or (hl)
        inc l
        inc l
        or (hl)
        dec l
        res 7,l
        ld (hl),a
        set 7,l
        dec h
        ld a,d
        dec l
        or (hl)
        inc l
        inc l
        or (hl)
        dec l
        res 7,l
        ld (hl),a
        set 7,l
        inc l
        djnz .s
        ret
.clear: ld l,1
        ld b,16
        xor a
.z:     ld (hl),a
        set 7,l
        ld (hl),a
        res 7,l
        inc l
        djnz .z
        ld l,128
        ld (hl),a
        inc h
        ret

; commit: the sprites on: the new attributes at once, the ones left over off
commit: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_made)
        or a
        jr z,.off
        ld d,a
        ld hl,attrs
        ld c,0x57
.l:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.l
.off:   ld a,(v_made)
        ld e,a
        ld a,(v_shown)
        sub e
        jr z,.set
        jr c,.set
        ld b,a
        ld a,e
.o:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .o
.set:   ld a,e
        ld (v_shown),a
        ret

; ---- play stops: the figures into the screen as the original leaves them there. The sprites stay on over them, up to the next clear of the screen
h_over: ld hl,s_over                            ; but not where the text comes
        call paged
        call away
        ld hl,SITE_LOCAL_TEXT_OVER              ; the instruction this stands in for
        ret
h_end:  call away
        jp SITE_LOCAL_KEYS_WAIT_ANY                 ; the CALL this stands in for
h_done: call away
        ld a,1                                  ; the instructions this stands in for
        ld (SITE_LOCAL_VAR_DONE),a
        ret
away:   ld a,1
        ld (v_fire),a                           ; a button that is down now is no answer to what comes
        ld a,(v_ready)
        or a
        ret z
        SPEED_IN
        ld a,(n_rec)
        or a
        jr z,.none
        ld b,a
        ld hl,recs
.r:     push bc
        ld de,g_kind
        ld bc,REC
        ldir
        push hl
        ld a,(g_w)
        or a
        push af
        call z,ink_object
        pop af
        call nz,ink
        pop hl
        pop bc
        djnz .r
.none:  SPEED_OUT
        xor a
        ld (n_rec),a
        ld (v_busy),a
        ret
none:   nextreg 0x69,0                          ; Layer 2 off
        xor a
        ld (n_rec),a
        ld (v_made),a
        jp commit.off

; ink: a figure into the screen: its mask and its picture
ink:    ld de,(g_pic)
        ld a,(g_h)
        ld b,a
        ld a,(g_row)
        ld c,a
.y:     push bc
        ld a,(g_w)
        ld b,a
        ld l,0                                  ; the picture's column
.x:     push bc
        push hl
        ld a,c
        cp 16
        jr nc,.skip
        ld a,(g_how)
        and 2
        ld a,l
        jr z,.p
        ld a,(g_w)
        dec a
        sub l
.p:     ld l,a
        ld a,(g_col)
        add a,l
        cp 32
        jr nc,.skip
        call cell
        ld b,8
.l:     call dots
        ld c,a
        call dots                               ; C the mask, A the picture
        push af
        ld a,(hl)
        and c
        ld (hl),a
        pop af
        or (hl)
        ld (hl),a
        inc h
        djnz .l
        jr .xn
.skip:  ld hl,16
        add hl,de
        ex de,hl
.xn:    pop hl
        inc l
        pop bc
        djnz .x
        pop bc
        inc c
        djnz .y
        ret
; dots: A = the next byte at DE, turned if the picture is
dots:   ld a,(g_how)
        and 2
        ld a,(de)
        inc de
        ret z
        push bc
        ld b,8
        ld c,a
.b:     rr c
        rla
        djnz .b
        pop bc
        ret
; cell: HL = the screen byte of the view's column A, row C. AF lost
cell:   ld l,a
        ld a,c
        add a,2
        ld h,a
        and 7
        rrca
        rrca
        rrca
        or l
        ld l,a
        ld a,h
        and 0x18
        or high HW_SCREEN
        ld h,a
        ret
ink_object:
        ld a,(g_row)
        ld c,a
        ld a,(g_col)
        call cell
        push hl
        ld de,(g_pic)
        ld b,8
.l:     ld a,(de)
        inc de
        ld c,a
        rrca
        and 0x7F
        or c
        sla c
        or c
        cpl
        and (hl)
        ld (hl),a
        dec de
        ld a,(de)
        inc de
        or (hl)
        ld (hl),a
        inc h
        djnz .l
        pop hl
        ld a,h                                  ; its colour cell: the ink black, or red
        and 0x18
        rrca
        rrca
        rrca
        or high HW_ATTR
        ld h,a
        ld a,(g_how)
        and 4
        rrca
        ld c,a
        ld a,(hl)
        and 0x78
        or c
        ld (hl),a
        ret

; ---- the screen is cleared
h_clear:
        push af
        ld hl,4
        add hl,sp
        ld e,(hl)                               ; who has it cleared
        inc hl
        ld d,(hl)
        ld (v_from),de
        ld a,1
        ld (v_fire),a
        ld hl,s_clear
        call paged
        pop af
        ld hl,HW_SCREEN                         ; the instruction this stands in for
        ret

; ---- the hero with the axe, on the title and the screens between the parts and at the end: his sprites, then the original's drawing under them
h_title:
        pop hl                                  ; which screen it is
        push hl
        ld (v_from),hl
        ld hl,2                                 ; and who asked for the title: only the menu has the lines with the keys. Not with POP: the stack may end here
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_for),de
        ld hl,p_hero                            ; the picture or the sprites first, or he would stand there grey while the original draws him
        call coloured
        ld hl,SITE_LOCAL_PICTURE_HERO           ; the instruction this stands in for
        jp SITE_LOCAL_TITLE_BODY

; ---- a step of the fade to black, of the whole screen: the sprites with it
h_fade: ld a,(SITE_LOCAL_FADE_COUNT + 1)
        cp 3                                    ; 768 colour cells; else the upper half, and the hero stays
        ld d,0
        jr z,.all
        ld d,PANEL_FROM                         ; the letters alone
.all:   ld hl,s_fade
        call coloured
        ld bc,4000                              ; the instruction this stands in for
        ret

; coloured: the routine at HL in the colours' page, with the colours or the painting on only. paged: in any case. A, F, B, C, D, E, H, L lost
coloured:
        ld bc,(opt_colour)                      ; and opt_scene
        ld a,b
        or c
        ret z
paged:  SPEED_IN
        nextreg 0x50,COLOURS
        call .go
        nextreg 0x50,0xFF                       ; the ROM
        SPEED_OUT
        xor a
        ld (v_busy),a
        ret
.go:    jp (hl)

; ---- a part: from its two pages to where the tape puts it
h_load: SPEED_IN
        ld a,(SITE_LOCAL_VAR_PART)
        sub 'A'
        add a,a
        add a,PARTS
        push af
        nextreg 0x50,a
        ld hl,0
        ld de,SITE_LOCAL_PART_BASE
        ld bc,0x2000
        ldir
        pop af
        inc a
        nextreg 0x50,a
        ld h,b                                  ; 0
        ld l,b
        ld bc,PART - 0x2000
        ldir
        nextreg 0x50,COLOURS
        call sc_load                            ; the part's colours too
        nextreg 0x50,0xFF                       ; the ROM
        SPEED_OUT
        xor a
        ld (v_busy),a
        ld hl,SITE_LOCAL_IRQ_JUMP               ; the game's own last step
        ld (SITE_LOCAL_TUNE_VECTOR),hl
        ld a,0xCD                               ; a button ends the part's tune as any key does
        ld hl,h_tune
        ld (SITE_LOCAL_TUNE_KEY_A),a
        ld (SITE_LOCAL_TUNE_KEY_A + 1),hl
        ld (SITE_LOCAL_TUNE_KEY_B),a
        ld (SITE_LOCAL_TUNE_KEY_B + 1),hl
        ei                                      ; as the loader leaves it
        ret
PART    EQU 13568                               ; bytes

; ---- the controls: as the game reads them, and the pad's; its second button jumps. G and H together are nxc's menu, not a step down
h_keys: call SITE_KEYS_READ
        ld c,(iy+0x0D)
        ld a,0xBF
        in a,(0xFE)
        ld b,a
        ld a,0xFD
        in a,(0xFE)
        or b
        and 0x10
        jr nz,.pad
        res 2,c
.pad:   in a,(0x1F)
        bit 5,a
        jr z,.one
        or 8
.one:   or c
        and 0x1F
        ld (iy+0x0D),a
        ret
; the menu's look at 0: a button starts too. Carry: neither
h_start:
        ld a,(v_page)                           ; the painted title: the line that is lit may be another one now
        dec a
        ld hl,p_menu
        call z,paged
        call .look
        ret c
        ld a,1                                  ; play begins at the next clear of the screen
        ld (v_go),a
        ret
.look:  ld a,0xEF
        in a,(0xFE)
        rra
        ret nc
; button: no carry when a button goes down that was up at the last look. AF lost
button: push hl
        ld hl,v_fire
        in a,(0x1F)
        and 0x30
        jr z,.up
        ld a,(hl)
        ld (hl),1
        pop hl
        or a
        ret z
        scf
        ret
.up:    ld (hl),a
        pop hl
        scf
        ret
; any key: or a button
h_wait: call button
        ret nc
        rrc c                                   ; the instructions this stands in for
        jp SITE_LOCAL_KEYS_WAIT_LOOP

; the tune's look at all keys, SUB A / IN A,(FE): a new button is every key. It is not used up here: the menu starts the game with it, as it does
; with a 0 that is still down. Everything but AF kept
h_tune: push hl
        ld hl,v_fire
        in a,(0x1F)
        and 0x30
        jr nz,.down
        ld (hl),a
.keys:  pop hl
        xor a
        in a,(0xFE)
        ret
.down:  ld a,(hl)
        or a
        jr nz,.keys
        pop hl
        ret

; ---- the interrupt routine makes the clicks of the beeper by its own length: at the game's speed also when it comes inside a hook, and its
; time is left out of the hook's
h_isr:  push de                                 ; the instructions this stands in for
        push bc
        push af
        ld a,(v_busy)
        or a
        jp z,SITE_LOCAL_IRQ_BODY
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        ld (i_sel),a
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (i_speed),a
        ld a,(v_speed)
        nextreg 0x07,a
        call hlib_pace_hold
        ld hl,.back
        push hl
        push hl                                 ; three words for the game's POPs
        push hl
        push hl
        jp SITE_LOCAL_IRQ_BODY                  ; its RETI comes to .back, interrupts on
.back:  call hlib_pace_resume
        ld a,(i_speed)
        nextreg 0x07,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,(i_sel)
        out (c),a
        pop hl
        pop af
        pop bc
        pop de
        ret

HLIB_PACE_NL EQU 312
HLIB_V_PACE  EQU v_pace
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_pace.asm"

; ---- once, at the game's first clear of the screen
setup:  ld a,1
        ld (v_ready),a
        ld (v_fresh),a
        ld hl,SITE_START_TAIL                   ; where the start-up code stood: zeros again
        ld de,SITE_START_TAIL + 1
        ld bc,TAIL - 1
        ld (hl),0
        ldir
        ld hl,planes_at + 1                     ; left of a picture, and above it
        ld b,64
.l:     ld (hl),255
        inc l
        djnz .l
        ld hl,planes_at + 0x100
        ld b,8
.t:     ld (hl),255
        inc h
        djnz .t
        ; the pattern bytes of 4 dots, by what is not clear * 16 + what is coloured: 0, 1 or 2 a dot
        ld hl,PIX
.i:     ld c,l
        ld de,0
        ld b,4
.d:     ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
.dot:   ld a,2
        bit 3,c
        jr nz,.put
        dec a
        bit 7,c
        jr nz,.put
        dec a
.put:   or e
        ld e,a
        sla c
        djnz .d
        ld (hl),d
        inc h
        ld (hl),e
        dec h
        inc l
        jr nz,.i
        ld b,128                                ; no sprite from before
        xor a
.off:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .off
        nextreg 0x4B,0                          ; the see-through index
        nextreg 0x1C,2                          ; the sprites' window from its first value on: the view, rows 2 to 17
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,143
        nextreg 0x15,1                          ; sprites on, in front, not on the border
        ret
hooks_end:

; ---- variables
v_ready:  db 0
v_busy:   db 0                                  ; 1: inside a hook at 28 MHz
v_speed:  db 0
i_sel:    db 0
i_speed:  db 0
v_fresh:  db 0                                  ; 1: what is noted is on show, the next one noted starts again
v_owed:   dw 0
v_half:   db 0
v_pat:    db 0
v_made:   db 0
v_shown:  db 0
v_attr:   dw 0
v_rec:    dw 0
v_comp:   dw 0
v_dot:    db 0
v_col:    db 0
v_row:    db 0
v_lines:  db 0
v_two:    db 0
v_fire:   db 0                                  ; 1: a button was down at the last look
n_rec:    db 0
n_tile:   db 0
n_comp:   db 0
v_paint:  db 0                                  ; 1: this part is shown painted, from the pack (rastan_scene.asm)
v_l2:     db 0                                  ; Layer 2's first 16K bank as it goes on show next
v_l2y:    db 0                                  ; and the scroll value that goes with it
v_from:   dw 0                                  ; where the hero's drawing, or the clear of the screen, was called from
v_for:    dw 0                                  ; and where that was
v_was:    db 0                                  ; the colour option as the patch set it: a painted part is always in colour
v_page:   db 0                                  ; the painted page on show: 1 the title, 2 after a castle, 3 the end; 0 none
v_go:     db 0                                  ; 1: the next clear of the screen is the one before play
v_panel:  db 0                                  ; 1: the panel's sword has its colour
v_fade:   db 0                                  ; steps of the fade done
v_pace:   ds 26
g_kind:   db 0
g_col:    db 0
g_row:    db 0
g_w:      db 0
g_h:      db 0
g_how:    db 0
g_pic:    dw 0
recs:     ds RECORDS * REC
comps:    ds 13 * 2
attrs:    ds MAXTILE * 5
free_a:                                         ; from here to PIX, and behind the start-up code's block to planes_at: empty, the painting's
          ALIGN 256
PIX:      ds 512
regblock: ds 96                                 ; the start-up code's
          ALIGN 256
planes_at: ds 10 * 256
page_end:
          ASSERT page_end <= HW_SCREEN
TAIL      EQU 168                               ; bytes of the start-up code
        SAVEBIN "rastan_hooks.bin", hooks_org, regblock - hooks_org

; ---- the figures' colours by part, in a page of their own (at 0 while a part is loaded): the arcade's, whose rounds have the same enemies in
; other colours. Parts A and B are its round 1, C and D round 2 and so on. A kind that a round of the arcade does not have: as in its nearest round
        MACRO K r,g,b                           ; a kind: its black, its colour, the outline's black
        db 0,0, (r) << 5 | (g) << 2 | (b) >> 1, (b) & 1, 0,0
        ENDM
        ORG 0
part_table:
        ; part A: hero, weapon, beast, four arms, soldier, bat, wizard, horned, snake, lizard, shield, boss, item, burst, own shot, shot
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 0,5,0
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 6,1,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part B: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 0,5,0
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 6,1,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part C: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 0,5,0
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 0,5,6
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part D: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 0,5,0
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 0,5,6
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part E: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 4,4,4
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 5,0,4
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part F: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 0,4,6
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 4,4,4
        K 1,4,0
        K 2,5,0
        K 7,7,3
        K 5,0,4
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part G: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 6,0,0
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 6,5,0
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 2,5,3
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part H: the same order
        K 7,5,4
        K 7,7,7
        K 7,3,1
        K 6,0,0
        K 2,5,0
        K 4,3,0
        K 0,5,4
        K 6,5,0
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 2,5,3
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part I: the same order
        K 7,5,4
        K 7,7,7
        K 0,5,0
        K 6,0,0
        K 6,3,0
        K 4,3,0
        K 0,5,4
        K 4,4,4
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 0,5,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part J: the same order
        K 7,5,4
        K 7,7,7
        K 0,5,0
        K 6,0,0
        K 6,3,0
        K 4,3,0
        K 0,5,4
        K 4,4,4
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 0,5,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part K: the same order
        K 7,5,4
        K 7,7,7
        K 0,5,0
        K 6,0,0
        K 6,3,0
        K 4,3,0
        K 7,3,0
        K 6,5,0
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 7,2,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
        ; part L: the same order
        K 7,5,4
        K 7,7,7
        K 0,5,0
        K 6,0,0
        K 6,3,0
        K 4,3,0
        K 7,3,0
        K 6,5,0
        K 1,4,0
        K 6,3,0
        K 7,7,3
        K 7,2,0
        K 7,5,0
        K 7,3,0
        K 7,6,0
        K 7,2,0
part_table_end:
        SAVEBIN "rastan_colours.bin", part_table, part_table_end - part_table

; ---- behind it: what is done outside play, with this page at 0
screens_org:
; part_colours: every kind's black, colour and black again (the painting's outline) as the part has them. A to L lost
part_colours:
        ld c,0
; colours_less: the same with C taken off each of red, green and blue, down to 0
colours_less:
        ld a,(SITE_LOCAL_VAR_PART)
        sub 'A'
        cp 12
        jr c,.part
        xor a                                   ; no part yet: the first one's
.part:  ld d,a
        ld e,KINDS * 6
        mul d,e
        ex de,hl
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld a,1
        ld b,KINDS
.k:     nextreg 0x40,a
        push af
        push bc
        ld b,3
.v:     ld e,(hl)                               ; RRRGGGBB
        inc hl
        ld a,e
        and 3
        add a,a
        or (hl)                                 ; and blue's last bit
        inc hl
        call .less
        ld d,a
        ld a,e
        rrca
        rrca
        and 7
        call .less
        add a,a
        add a,a
        ld (s_green),a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        call .less
        rrca
        rrca
        rrca
        ld e,a
        ld a,d
        srl a
        or e
        ld e,a
        ld a,(s_green)
        or e
        nextreg 0x44,a
        ld a,d
        and 1
        nextreg 0x44,a
        djnz .v
        pop bc
        pop af
        add a,16
        djnz .k
        nextreg 0x43,0
        ret
.less:  sub c
        ret nc
        xor a
        ret

; s_clear: the screen is cleared: the set-up the first time, no sprites, the part's colours, the sprites' window the view (rows 2 to 17)
s_clear:
        ld a,(v_ready)
        or a
        jr nz,.set
        call setup
        ld a,(opt_colour)                       ; the option as it was set
        ld (v_was),a
.set:   call .title
        jr nz,.new
        ld a,(v_page)                           ; the painted title is on show already: a part was loaded behind it
        dec a
        ret z
.new:   ld a,(opt_colour)
        or a
        jr z,.off
        call s_black                            ; the picture goes with its sprites, the original takes two frames for it
.off:   call none
        xor a
        ld (v_fade),a
        ld (v_panel),a
        ld (v_page),a
        ld (v_paint),a
        ld a,(v_was)
        ld (opt_colour),a
        ld e,143
        call s_window
        call part_colours
        ld hl,v_go
        ld a,(hl)
        ld (hl),0
        or a
        jr z,.page
        call sc_show
        jp pn_start
.page:  call .title
        ret nz
        ld e,a                                  ; 0
        jp p_page
.title: ld hl,(v_from)                          ; Z: the title comes
        ld de,SITE_LOCAL_TITLE_ENTRY + 3
        xor a
        sbc hl,de
        ret
s_black:
        ld hl,HW_ATTR                           ; every colour cell black
        ld de,HW_ATTR + 1
        ld bc,HW_ATTR_SIZE - 1
        ld (hl),l
        ldir
        ret
s_window:
        nextreg 0x1C,2                          ; from its first value on
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        ld a,e
        nextreg 0x19,a
        ret

; s_fade: the picture's colours have gone down one step; D the first of Layer 2's that go: 0, or the letters' with the upper half of the screen alone
s_fade: ld a,(v_page)
        or a
        jr nz,.is
        ld a,(opt_colour)
        or a
        ret z
        ld a,d
        or a
        ret nz                                  ; the hero stays
.is:    ld hl,v_fade
        ld a,(hl)
        cp 7
        ret nc
        inc (hl)
        ld c,(hl)
        ld a,(v_page)
        or a
        jp nz,p_colours
        push bc
        call colours_less
        pop bc
        jp sc_colours

; s_title: the three pictures the original draws next. They stand ten rows of cells lower than the view's. The ground is black there: no outline,
; every dot the original lights has the colour, or a thin thing as the axe's handle would be gone
s_title:
        ld hl,s_hero
        ld de,recs
        ld bc,3 * REC
        ldir
        ld a,3
        ld (n_rec),a
        ld hl,(one.how)
        push hl
        ld a,(one.how + 2)
        push af
        ld a,0xC3                               ; JP
        ld (one.how),a
        ld hl,s_how
        ld (one.how + 1),hl
        call make
        pop af
        ld (one.how + 2),a
        pop hl
        ld (one.how),hl
        ld hl,attrs + 1
        ld a,(v_made)
        ld b,a
.y:     ld a,(hl)
        add a,S_DOWN * 8
        ld (hl),a
        add hl,5
        djnz .y
        ld e,191
        call s_window
        call commit
        xor a
        ld (n_rec),a
        ret
s_how:  ld hl,0x002F                            ; CPL / NOP / AND C: what is neither clear nor ink
        ld a,0xA1
        jp one.code
S_DOWN     EQU 10
s_hero:    db K_HERO, 6, 13 - S_DOWN, 4, 3, 0
           dw SITE_LOCAL_PICTURE_HERO
           db K_HERO, 6, 16 - S_DOWN, 4, 3, 0
           dw SITE_LOCAL_PICTURE_LEGS
           db K_WEAPON, 5, 10 - S_DOWN, 3, 4, 0
           dw SITE_LOCAL_PICTURE_AXE

; s_over: the figures of the last update once more, without the cells GAME OVER is printed in: columns 10 to 21 of the view's rows 6 and 7
s_over: ld a,(n_rec)
        or a
        push af
        call sc_hole
        pop af
        jr z,.none
        ld hl,s_one
        ld (tile.one + 1),hl
        ld hl,s_two
        ld (tile.two + 1),hl
        call make
        call commit
        ld hl,byte
        ld (tile.one + 1),hl
        ld (tile.two + 1),hl
.none:  xor a
        ld (sc_holes),a
        ret
S_COL      EQU 10
S_COLS     EQU 12
S_ROW      EQU 6
S_ROWS     EQU 2
; in place of `byte`, for the first and the second column of a tile: 8 clear dots in the text's cells. A small object that touches them is left out
s_one:  ld c,0
        jr s_byte
s_two:  ld c,1
s_byte: ld a,(v_dot)
        or a
        jr nz,.small
        ld a,(g_how)
        and 2
        rrca                                    ; turned: the columns change places
        xor c
        ld c,a
        ld a,(v_col)
        add a,c
        sub S_COL
        cp S_COLS
        jp nc,byte
        ld a,(v_row)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(v_lines)
        sub b
        add a,c
        sub S_ROW * 8
        cp S_ROWS * 8
        jp nc,byte
.none:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret
.small: ld a,(v_col)
        sub S_COL - 1
        cp S_COLS + 2
        jp nc,byte
        ld a,(v_row)
        sub S_ROW - 1
        cp S_ROWS + 2
        jp nc,byte
        jr .none
s_green:   db 0
screens_end:
        SAVEBIN "rastan_screens.bin", screens_org, screens_end - screens_org

        INCLUDE "rastan_scene.asm"
        SAVEBIN "rastan_scene.bin", scene_org, scene_end - scene_org
        SAVEBIN "rastan_reader.bin", reader_org, reader_end - reader_org

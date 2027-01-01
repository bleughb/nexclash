; Frankie Goes to Hollywood (Ocean, 1985, 48K): every figure of the rooms and of the mini-games as hardware sprites.
; Engine nexclash/frankie_goes_to_hollywood.py, facts games/frankie_goes_to_hollywood.md, addresses docs/sites/frankie_goes_to_hollywood.json.
; The game builds its picture in a hidden buffer and copies the changed rows to the screen. All its figures go through one routine, which
; sets the picture up and jumps to one of three plotters. f_fig takes the plotter's place: it makes the figure's patterns in the sprite set
; that is not on show, cut where the game would have cut it, and waits out the plotter's time. f_copy lets the game copy its buffer, then
; shows the new set and hides the old one.
; Interrupts stay on. The game's handler makes sound with timed loops, so i_wrap gives it the game's own speed when it lands in a hook.
; The hero and the cat get a dark edge, which takes longer to make than the plotter to draw: the patterns of each of their 24 pictures are
; made once, when it is first drawn, and kept (`store`, three pages, seen at 0 while a hook uses them; the ROM is there otherwise).
; Painted builds alone (a paint file's figures, docs/COLOURS.md) have the block `paint` behind this code and go to it from the places pt_*:
; every kind of figure then has its own colours for its dots, the dark ones inside it and its outline. No other build holds a byte of it.
; R is not kept: see the game notes. The page lies at 0x2000 all the time (the game never runs the ROM); nothing is put at 0x3D00.
        DEVICE ZXSPECTRUMNEXT
SETN    EQU 64                                  ; not-address: sprites (and patterns) of a set
ROOM    EQU SETN - 8                            ; not-address: a figure takes 8 at most (32 x 64 dots)
TALL    EQU 60                                  ; not-address: the tallest figure the buffers hold
EDGE    EQU 2                                   ; not-address: the colour of the dark dots in a pattern, 1 is the figure
TALLED  EQU 46                                  ; not-address: the tallest with an edge: three sprites
STORE   EQU 23                                  ; not-address: the first of the 8K pages of finished patterns
STORED  EQU 30                                  ; not-address: pictures they hold, ten a page, 768 bytes each
XOFF    EQU 40                                  ; not-address: the buffer's first shown column is dot 40
HLIB_PACE_NL EQU 312                            ; not-address: lines a frame, 48K
        INCLUDE "lib/hlib_speed.asm"

        ORG 0x2000                              ; not-address: the hooks' own page
hooks_org:
; four pages: a byte of dots -> the four pattern bytes, two dots a byte
lut:
N = 0
        DUP 256
        DB ((N >> 7) & 1) << 4 | ((N >> 6) & 1)
N = N + 1
        EDUP
N = 0
        DUP 256
        DB ((N >> 5) & 1) << 4 | ((N >> 4) & 1)
N = N + 1
        EDUP
N = 0
        DUP 256
        DB ((N >> 3) & 1) << 4 | ((N >> 2) & 1)
N = N + 1
        EDUP
N = 0
        DUP 256
        DB ((N >> 1) & 1) << 4 | (N & 1)
N = N + 1
        EDUP
        ASSERT EDGE = 2
; three pages of rows: byte column c of the box (0-3), row r (from 0) at c * 64 + r + 1
ink:    DS 256                                  ; the figure's dots
wide:   DS 256                                  ; the same, one dot wider on both sides
dark:   DS 256                                  ; the dark dots round it
hints:  DS 256                                  ; by the low byte of a picture's address: its place in `keys` + 1
masks:  DS 48                                   ; what is seen of each row of cells: 4 bytes a row of cells, in the box's own dots
v_pace: DS 26                                   ; hlib_pace.asm
HLIB_V_PACE EQU v_pace
v_solid: DB 1                                   ; 0: "Original see-through", no dark dots
v_next: DB 0                                    ; sprites used in the set being filled
v_set:  DB 0                                    ; its first sprite: 0 or SETN
v_old:  DB 0                                    ; sprites on show, of the other set
v_in:   DB 0                                    ; not 0 inside a hook: i_wrap does its work
v_tur:  DB 0                                    ; not 0 while a hook runs at 28 MHz: the game's speed + 1
v_speed: DB 0
v_sp:   DW 0
v_rec:  DW 0                                    ; the figure's record + 3
v_img:  DW 0
v_map:  DW 0                                    ; the map cell of its corner
v_wh:                                           ; width, then height, in dots
v_w:    DB 0
v_h:    DB 0
v_x:    DB 0
v_y:    DB 0
v_row:  DB 0                                    ; the buffer row above its first
v_pal:  DB 0                                    ; its colour * 16
v_m:    DB 0                                    ; 1: a dark edge, one dot all round
v_bw:   DB 0                                    ; the box: width and height with the edge
v_bh:   DB 0
v_bx:   DB 0                                    ; its corner
v_by:   DB 0
v_n:    DB 0                                    ; bytes a row of the picture
v_cols: DB 0                                    ; cells the box touches across
v_rows: DB 0                                    ; and down
v_hid:  DB 0                                    ; 1: a cell of it is not seen
v_l:    DB 0                                    ; the window's frame, in cells
v_r:    DB 0
v_t:    DB 0
v_b:    DB 0
v_sx:   DW 0                                    ; the sprite being made: X, Y
v_sy:   DW 0
v_c:    DB 0                                    ; 0 or 128: its byte column
v_i:    DB 0                                    ; its first row, + 1
v_left: DB 0                                    ; rows of the box still to come
v_blk:  DB 0                                    ; high byte of this picture's finished patterns, their page at 0
v_many: DB 0                                    ; pictures kept
keys:   DS STORED * 3                           ; each one's address, height (bit 7: the hero's lower part)
regblock: DS 32                                 ; the start registers, written by the loader stub
        DS 96
stack_top:

; ================= the start menu, with a pad =================
; CALL in its loop. FIRE alone picks Kempston and starts, as 3 and then 0 do. No pad reads as FF: every direction at once, so not that.
f_pad:  call SITE_LOCAL_TITLE_TUNE
        in a,(0x1F)
        and 0x1F
        cp 0x10
        ret nz
        pop af                                  ; not back into the loop
        ld a,2
        ld (SITE_LOCAL_START_CHOICE),a
        jp SITE_LOCAL_START_GO

; ================= the interrupt =================
; JP at the handler's first three bytes (PUSH AF / PUSH BC / PUSH DE)
i_wrap: push af
        ld a,(v_in)
        or a
        jr nz,i_in
        push bc
        push de
        jp SITE_LOCAL_ISR_REST
i_in:   push bc
        push de
        push hl
        call hlib_pace_hold
        ld a,(v_tur)
        or a
        jr z,i_1
        dec a
        nextreg 0x07,a                          ; the game's own speed for the handler's sound
i_1:    call i_game                             ; back with interrupts on (EI / RETI)
        di
        ld a,(v_tur)
        or a
        jr z,i_2
neg_isr: nextreg 0x07,3
i_2:    call hlib_pace_resume
        pop hl
        pop de
        pop bc
        pop af
        ei
        ret
i_game: push af
        push bc
        push de
        jp SITE_LOCAL_ISR_REST

; 28 MHz from here on. The speed is read before v_in is set: i_wrap selects NextREGs only after that. AF, BC lost.
        MACRO FAST
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_speed),a
        inc a
        ld (v_tur),a
        ld (v_in),a
        nextreg 0x07,3
        ENDM
; the game's speed again. An interrupt between the two writes puts 28 MHz back, so it is written once more after v_tur. AF lost.
        MACRO SLOW
        HLIB_SPEED_OUT_A v_speed
        xor a
        ld (v_tur),a
        HLIB_SPEED_OUT_A v_speed
        ENDM

; ================= a figure =================
; JP in the place of POP HL / LD (HL),C / INC L. On the stack: record + 2, the buffer's place, the way back. B = height, C = width,
; DE = the picture; AF' = x & 7, DE' = its corner's map cell, C' = its colour. No register is read after the plotter's return.
f_game: pop hl                                  ; no room: the game draws it
        ld (hl),c
        inc l
        jp SITE_LOCAL_PLOT_REST
f_fig:  ld a,(v_next)
        cp ROOM + 1
        jr nc,f_game
        ld a,b
        dec a                                   ; a height of 0 as well
        cp TALL
        jr nc,f_game
        pop hl
        ld (hl),c                               ; the game's own note of the size, for its clearing
        inc l
        ld (hl),b
        ld (v_img),de
        pop de
        ld (v_sp),sp
        ld sp,stack_top
        ld (v_rec),hl
        ld (v_wh),bc
        FAST
        ld a,d
        ld (v_row),a
        exx
        ld (v_map),de
        ld a,c
        exx
        and 7                                   ; not-address: a colour
        swapnib
        ld (v_pal),a
        call hlib_pace_open

        ld hl,(v_rec)
        ld a,l
        sub 3
        ld l,a
        ld d,(hl)
        inc l
        ld e,(hl)                               ; D = x, E = y
        ld a,l
        add a,6
        ld l,a
        ld a,(hl)                               ; the picture table's high byte: the hero and the cat get the edge
pt_kind: cp high SITE_LOCAL_PICTURES_HERO       ; painted: CALL q_kind / NOP
        jr z,f_edge
        cp high SITE_LOCAL_PICTURES_CAT
        ld a,0
        jr nz,f_m
f_edge: ld a,(v_wh + 1)
        cp TALLED + 1
        ld a,0
        jr nc,f_m
        ld a,(v_solid)
f_m:    ld (v_m),a
        ld c,a
        ld a,d
        ld (v_x),a
        sub c
        ld (v_bx),a
        ld a,e
        ld (v_y),a
        sub c
        ld (v_by),a
        ld hl,(v_wh)                            ; L = width, H = height
        sla c
        ld a,l
        add a,c
        ld (v_bw),a
        ld a,h
        add a,c
        ld (v_bh),a
        ld a,l
        add a,7
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        ld (v_n),a

        ; the last row the copier must show, as the plotters note it
        ld a,e
        and 7
        add a,h
        dec a
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        ld hl,v_row
        add a,(hl)
        inc a
        jp m,f_low
        ld a,0xFF                               ; not-address: past the buffer's end
f_low:  ld b,a
        ld a,(SITE_LOCAL_DIRTY_LAST)
        cp b
        jr nc,f_masks
        ld a,b
        ld (SITE_LOCAL_DIRTY_LAST),a

; ---- what is seen: a cell is not when bit 7 of its map cell is set
f_masks: ld a,(v_m)
        ld hl,(v_map)
        or a
        jr z,f_corner
        ld a,(v_x)
        and 7
        jr nz,f_up
        dec hl                                  ; the edge reaches into the cell to the left
        dec hl
f_up:   ld a,(v_y)
        and 7
        jr nz,f_corner
        add hl,-56                              ; not-address: and into the row above, 28 cells of two bytes
f_corner:
        ld a,(v_bx)
        and 7
        ld b,a
pt_wide: ld a,(v_bw)                            ; painted: CALL q_wide
        add a,b
        dec a
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        inc a
        ld (v_cols),a
        ld a,(v_by)
        and 7
        ld b,a
        ld a,(v_bh)
        add a,b
        dec a
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        inc a
        ld (v_rows),a
        xor a
        ld (v_hid),a
        ld a,(SITE_LOCAL_WINDOW_OPEN)
        or a
        jr z,f_noframe
        push hl
        ld hl,(v_sp)
        inc hl
        ld a,(hl)                               ; who called: before the window's frame is drawn, or after it
        pop hl
        cp high SITE_LOCAL_WINDOW_FRAME
        jr nz,f_noframe
        ld a,(SITE_LOCAL_WINDOW_RECT)
        dec a
        ld (v_l),a
        ld a,(SITE_LOCAL_WINDOW_RECT + 1)
        inc a
        ld (v_r),a
        ld a,(SITE_LOCAL_WINDOW_RECT + 2)
        dec a
        ld (v_t),a
        ld a,(SITE_LOCAL_WINDOW_RECT + 3)
        inc a
        ld (v_b),a
        jr f_rowsof
f_noframe:
        ld a,0xFF                               ; not-address: no frame: rows from 255 up
        ld (v_t),a
        xor a
        ld (v_b),a
f_rowsof:
        ld de,masks
        ld a,(v_rows)
        ld b,a
        ld a,(v_by)
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        ld c,a                                  ; C = the row of cells
f_mrow: push bc
        push de
        push hl
        ld a,(v_cols)
        ld b,a
        ld de,m_five
        ld c,0xFF                               ; not-address: all seen so far
f_mcell: ld a,(hl)
        add a,a
        sbc a,a
        cpl
neg_map: ld (de),a
        and c
        ld c,a
        inc hl
        inc hl
        inc e
        djnz f_mcell
        ld a,c
        ld (m_all),a
        pop hl
        pop de
        pop bc
        push bc
        push hl
neg_frame: call f_frame                         ; C = the row of cells: the frame's cells
        ld a,(m_all)
        inc a
        jr nz,f_cut
        ex de,hl
        ld b,4                                  ; all of the row is seen
f_seen: ld (hl),0xFF
        inc hl
        djnz f_seen
        ex de,hl
        jr f_mnext
f_cut:  ld a,1
        ld (v_hid),a
        push de
        ld hl,m_five
        ld b,(hl)
        inc l
        ld c,(hl)
        inc l
        ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        ld l,(hl)
        ld a,(v_bx)
        and 7
        jr z,f_shifted
f_shift: sla l                                  ; from the cells' columns to the box's
        rl e
        rl d
        rl c
        rl b
        dec a
        jr nz,f_shift
f_shifted:
        ld a,d
        ld l,e
        pop de
        ex de,hl
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ex de,hl
f_mnext: pop hl
        add hl,56                               ; not-address: the map's next row
        pop bc
        inc c
        djnz f_mrow

; ---- the picture's rows
        ld a,(v_m)
        or a
        jp nz,f_edged
        ld a,(v_n)
        ld c,a
        ld a,(v_h)
        ld b,a
        ld hl,(v_img)
        ld de,ink + 1
        dec c
        jr z,f_p1
        dec c
        jr z,f_p2
f_p3:   ld a,(hl)
        ld (de),a
        inc hl
        set 6,e
        ld a,(hl)
        ld (de),a
        inc hl
        res 6,e
        set 7,e
        ld a,(hl)
        ld (de),a
        inc hl
        res 7,e
        inc e
        djnz f_p3
        ld l,193                                ; not-address: byte column 3
        jr f_clear
f_p2:   ld a,(hl)
        ld (de),a
        inc hl
        set 6,e
        ld a,(hl)
        ld (de),a
        inc hl
        res 6,e
        inc e
        djnz f_p2
        jp f_clip
f_p1:   ld a,(hl)
        ld (de),a
        inc hl
        inc e
        djnz f_p1
        ld l,65                                 ; not-address: byte column 1
f_clear: ld h,high ink                          ; the other half of the sprite: empty
        ld a,(v_h)
        ld b,a
        xor a
f_cl:   ld (hl),a
        inc l
        djnz f_cl
        jp f_clip

; with the edge: the finished patterns, or the first time their making
f_edged: ld de,(v_img)
        ld a,(v_h)
        ld c,a
        ld a,(v_rec + 1)
        cp high SITE_LOCAL_HERO_LOWER
        jr nz,k_1
        set 7,c
k_1:    ld h,high hints                         ; DE, C = its key
        ld l,e
        ld a,(hl)
        or a
        jr z,k_look
        dec a
        ld b,a
        call k_same
        jr z,k_found
k_look: ld a,(v_many)
        or a
        jr z,k_make
        ld b,a
k_next: dec b
        call k_same
        jr z,k_old
        ld a,b
        or a
        jr nz,k_next
k_make:
pt_room: ld a,(v_many)                          ; painted: CALL q_room
        ld b,a
        cp STORED
        jr nc,k_last
        inc a
        ld (v_many),a
        jr k_put
k_last: dec b                                   ; no room: the last place is used again
k_put:  ld a,b
        call k_at
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        call k_hint
        call k_page
        call f_make
pt_pack: call f_pack                            ; painted: CALL q_pack
        jp f_out
k_old:  call k_hint
k_found: call k_page
        jp f_out
k_hint: ld h,high hints
        ld l,e
        ld a,b
        inc a
        ld (hl),a
        ret
k_at:   ld l,a                                  ; A = a place in `keys` -> HL
        add a,a
        add a,l
        ld hl,keys
        add hl,a
        ret
k_same: ld a,b                                  ; Z: place B holds DE, C. A, HL lost
        call k_at
        ld a,(hl)
        cp e
        ret nz
        inc hl
        ld a,(hl)
        cp d
        ret nz
        inc hl
pt_same: ld a,(hl)                              ; painted: JP q_same
neg_key: cp c
        ret
k_page: ld a,b                                  ; B = a place: its page to 0, v_blk = the high byte of its patterns
        ld h,STORE
k_p1:   cp 10                                   ; not-address: pictures a page
        jr c,k_p2
        sub 10                                  ; not-address: the same
        inc h
        jr k_p1
k_p2:   ld l,a
        add a,a
        add a,l
        ld (v_blk),a
        ld a,h
        nextreg 0x50,a
        ret

; its rows of dots, the dark ones too, then the patterns from them. The picture is one dot in from the box's corner
f_make: ld a,(v_bh)                            ; the box's first and last row, and the rows beyond them, hold no dot
        ld c,a
        ld hl,ink + 1
        call f_zero4
        ld a,c
        ld l,a
        call f_zero4
        ld h,high wide
        ld l,0
        call f_zero4
        ld l,1
        call f_zero4
        ld l,c
        call f_zero4
        ld a,c
        inc a
        ld l,a
        call f_zero4
        ld bc,ink + 2
        exx
        ld hl,(v_img)
        ld a,(v_h)
        ld b,a
        exx
f_erow: exx
        ld a,(v_n)
        ld c,a
        ld d,(hl)
        inc hl
        ld e,0
        dec c
        jr z,f_e1
        ld e,(hl)
        inc hl
        dec c
        jr z,f_e1
        ld a,(hl)
        inc hl
        jr f_e2
f_e1:   xor a
f_e2:   push de
        exx
        pop hl
        ld d,a
        ld e,0
        ld (m_row),hl
        ld (m_row + 2),a
        srl h
        rr l
        rr d
        rr e                                    ; one dot to the right: the figure in the box
        ld a,h
        ld (bc),a
        set 6,c
        ld a,l
        ld (bc),a
        set 7,c
        ld a,e
        ld (bc),a
        res 6,c
        ld a,d
        ld (bc),a
        res 7,c
        inc b                                   ; the page `wide`: the dots, one to the left and one to the right of them
        ld a,(m_row)                            ; low byte first: byte 1 of the picture
        or l
        ld (m_wide + 1),a
        ld a,(m_row + 1)
        or h
        ld (m_wide),a
        ld a,(m_row + 2)
        or d
        ld (m_wide + 2),a
        ld a,e
        ld (m_wide + 3),a
        srl h
        rr l
        rr d
        rr e
        ld a,(m_wide)
        or h
        ld (bc),a
        set 6,c
        ld a,(m_wide + 1)
        or l
        ld (bc),a
        set 7,c
        ld a,(m_wide + 3)
        or e
        ld (bc),a
        res 6,c
        ld a,(m_wide + 2)
        or d
        ld (bc),a
        res 7,c
        dec b
        inc c
        exx
        dec b
        exx
        jr nz,f_erow

        ld a,(v_bw)                             ; the dark dots: next to the figure, up, down, across or aslant, and not in it
        add a,7
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        ld c,a
        ld l,1
f_dcol: ld a,(v_bh)
        ld b,a
        push hl
f_drow: ld h,high wide
        dec l
        ld a,(hl)
        inc l
        or (hl)
        inc l
        or (hl)
        dec l
        dec h
        xor (hl)                                ; the figure's own dots are all in it
        ld h,high dark
neg_dark: ld (hl),a
        inc l
        djnz f_drow
        pop hl
        ld a,l
        add a,64                                ; not-address: the next byte column
        ld l,a
        dec c
        jr nz,f_dcol
        cp 65                                   ; not-address: an odd number of them: the sprite's other half is empty
        jr z,f_dodd
        cp 193                                  ; not-address: the same
        jr nz,f_deven
f_dodd: ld h,high dark
        ld a,(v_bh)
        ld b,a
        xor a
f_dz:   ld (hl),a
        inc l
        djnz f_dz
f_deven: ld a,(v_rec + 1)
        cp high SITE_LOCAL_HERO_LOWER           ; the hero's lower part lies in front of the upper: no edge across the waist
        ret nz
        ld hl,dark + 1
neg_waist: call f_zero4
        ret

f_pack: ld a,(v_blk)
        exx
        ld h,a
        ld l,0
        exx
        ld a,(v_bh)
        ld (v_left),a
        ld a,1
        ld (v_i),a
p_down: xor a
        ld (v_c),a
p_across: ld a,(v_i)
        ld hl,v_c
        add a,(hl)
        ld c,a
        ld a,(v_left)
        ld (m_left),a
        ld b,16
p_row:  ld a,(m_left)
        or a
        jr z,p_none
        dec a
        ld (m_left),a
        ld l,c
        call p_byte
        ld l,c
        set 6,l
        call p_byte
        jr p_rn
p_none: exx                                     ; below the box
        ld b,8
        xor a
p_n1:   ld (hl),a
        inc hl
        djnz p_n1
        exx
p_rn:   inc c
        djnz p_row
        ld a,(v_c)
        xor 128                                 ; not-address: the other pair of byte columns
        ld (v_c),a
        jr nz,p_across
        ld a,(v_i)
        add a,16
        ld (v_i),a
        ld a,(v_left)
        sub 16
        ld (v_left),a
        ret z
        ret c
        jr p_down
; eight dots: L = their byte's place in `ink` and `dark` -> four bytes at HL'
p_byte: ld h,high ink
        ld e,(hl)
        ld h,high dark
        ld l,(hl)
        ld h,high lut
        ld d,h
        DUP 4
        ld a,(hl)
        add a,a                                 ; EDGE
        ex de,hl
        or (hl)
        ex de,hl
        exx
        ld (hl),a
        inc hl
        exx
        inc h
        inc d
        EDUP
        ret

; ---- the cells that are not seen, out of the rows
f_clip: ld a,(v_hid)
        or a
        jr z,f_out
        ld de,masks
        ld a,(v_bh)
        ld c,a                                  ; C = rows left
        ld a,(v_by)
        and 7
        neg
        add a,8
        ld b,a                                  ; B = rows of the first row of cells
        ld l,1
f_ccell: ld a,c
        cp b
        jr nc,f_cn
        ld b,a
f_cn:   ld a,c
        sub b
        ld c,a
        push bc
        ld c,4
f_ccol: ld a,(de)
        inc de
        cp 0xFF                                 ; not-address: all of it seen
        jr z,f_cskip
        push bc
        push hl
        ld c,a
f_crow: ld h,high ink
        ld a,(hl)
        and c
neg_clip: ld (hl),a
        inc l
        djnz f_crow
        pop hl
        pop bc
f_cskip: ld a,l
        add a,64                                ; not-address: the next byte column
        ld l,a
        dec c
        jr nz,f_ccol
        ld a,l                                  ; once round: the first column again
        add a,b
        ld l,a
        pop bc
        ld b,8
        ld a,c
        or a
        jr nz,f_ccell

; ---- the sprites
f_out:  ld a,(v_bh)
        ld (v_left),a
        ld a,1
        ld (v_i),a
        ld a,(v_y)
        ld l,a
        ld h,0
        add hl,32                               ; not-address: the sprites' line of the screen's first
        ld a,(v_m)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (v_sy),hl
f_down: ld hl,(v_sy)
        add hl,-33                              ; not-address: the last sprite line with no dot in the picture
        ld a,h
        or a
        jr nz,f_dnext
        ld a,l
        cp 159                                  ; not-address: the picture's lines 16 to 159, less that
        jr nc,f_dnext
        xor a
        ld (v_c),a
        ld a,(v_x)
        ld l,a
        ld h,0
        add hl,-(XOFF - 32)
        ld a,(v_m)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (v_sx),hl
f_across:
        ld hl,(v_sx)
        add hl,-17                              ; not-address: the last sprite column with no dot in the picture
        ld a,h
        or a
        jr nz,f_anext
        ld a,l
        cp 231                                  ; not-address: the picture's columns 0 to 215, less that
        call c,f_sprite
f_anext: ld a,(v_bw)
        cp 17                                   ; not-address: wider than a sprite
        jr c,f_dnext
        ld a,(v_c)
        xor 128                                 ; not-address: the next pair of byte columns
        ld (v_c),a
        jr z,f_dnext
        ld hl,(v_sx)
        add hl,16
        ld (v_sx),hl
        jr f_across
f_dnext: ld hl,(v_sy)
        add hl,16
        ld (v_sy),hl
        ld a,(v_i)
        add a,16
        ld (v_i),a
        ld a,(v_left)
        sub 16
        ld (v_left),a
        jr z,f_wait
        jr nc,f_down

; ---- the plotter's time, in 1/16 lines: a part for each width, and one for each line by width, place in the cell and bytes touched
f_wait: ld a,(v_n)
        dec a
        ld c,a
        ld hl,t_fix
        add hl,a
        ld a,(hl)
        push af
        ld a,(v_x)
        and 7
        ld b,a
        ld a,(v_w)
        add a,b
        dec a
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        sub c
        jr z,f_w1
        ld a,8
f_w1:   add a,b
        ld b,a
        ld a,c
        swapnib
        or b
        ld hl,t_line
        add hl,a
        ld d,(hl)
        ld a,(v_h)
        ld e,a
        mul d,e
        ld b,3
        bsrl de,b                               ; the table holds eighths
        ex de,hl
        pop af
        add hl,a
        bit 7,a
        jr z,f_w2
        dec h                                   ; a signed part
f_w2:   nextreg 0x50,0xFF                       ; the ROM again
        bit 7,h
        jr z,f_w3
        ld de,0                                 ; less than nothing: the rest is owed
        ex de,hl
        or a
        sbc hl,de
        call hlib_debt_add
        ld hl,0
f_w3:   ld a,(v_speed)
neg_wait: call hlib_pace_wait                   ; at 28 MHz: i_wrap keeps the handler at the game's speed
        SLOW
        xor a
        ld (v_in),a
        ld sp,(v_sp)
        ret

; a row of one page in all four byte columns: 0. HL = the first; A lost, HL kept
f_zero4: xor a
        ld (hl),a
        set 6,l
        ld (hl),a
        set 7,l
        ld (hl),a
        res 6,l
        ld (hl),a
        res 7,l
        ret

; the frame's cells in m_five are not seen. C = the row of cells. A, B, HL lost
f_frame: ld a,(v_t)
        cp c
        jr z,f_flat
        ret nc                                  ; above it
        ld a,(v_b)
        cp c
        jr z,f_flat
        ret c                                   ; below it
        ld a,(v_l)                              ; its two sides
        call f_fcell
        ld a,(v_r)
f_fcell: ld hl,v_bx                             ; A = a column of cells
        ld b,(hl)
        srl b
        srl b
        srl b
        sub b
        ret c
        ld hl,v_cols
        cp (hl)
        ret nc
        ld hl,m_five
        add a,l
        ld l,a
        ld (hl),0
        xor a
        ld (m_all),a
        ret
f_flat: ld a,(v_l)                              ; its top or bottom: from side to side
f_fl:   push af
        call f_fcell
        pop af
        ld hl,v_r
        cp (hl)
        ret nc
        inc a
        jr f_fl

; a sprite of the box: 16 x 16 dots from byte column v_c, row v_i, at v_sx, v_sy. All but the alternate set lost
f_sprite:
        ld hl,v_next
        ld a,(v_set)
        add a,(hl)
        inc (hl)
        ld e,a                                  ; E = sprite and pattern
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(v_sx)
        ld a,l
        out (0x57),a
        ld a,(v_sy)
        out (0x57),a
        ld a,h
        and 1
        ld hl,v_pal
        or (hl)
        out (0x57),a
        ld a,e
        rrca
        ld e,a                                  ; bit 7 = the half, bits 0-5 the slot
        and 0x3F
        or 0x40                                 ; not yet shown
        out (0x57),a
        ld a,e
        rrca
        or 0x80                                 ; not-address: four bits a dot
        and 0xC0
        out (0x57),a
        out (c),e
        ld a,(v_m)
        or a
        jr nz,f_kept
        ld a,(v_i)
        ld hl,v_c
        add a,(hl)
        ld c,a                                  ; C = the first row's byte
        ld a,(v_left)
        cp 16
        jr c,f_s1
        ld a,16
f_s1:   ld b,a
        push bc
f_one:  ld e,c
        ld d,high ink
        ld a,(de)
        ld l,a
        ld h,high lut
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        set 6,e
        ld a,(de)
        ld l,a
        ld h,high lut
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        inc c
        djnz f_one
        pop bc                                  ; the rows below the box: empty
        ld a,16
        sub b
        ret z
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
f_r1:   out (0x5B),a
        djnz f_r1
        ret

; the finished patterns of the box's row v_i, byte column v_c
f_kept: ld a,(v_i)
        dec a
        ld b,a                                  ; B = rows above it: 0, 16, 32
        swapnib
        ld hl,v_blk
        add a,(hl)
        ld h,a
        ld a,(v_c)
        ld l,a
        ld a,(v_hid)
        or a
        jr nz,u_cut
        ld c,0x5B                               ; not-address: the pattern port
        ld a,8
u_all:  DUP 16
        outi
        EDUP
        dec a
        jr nz,u_all
        ret
; cut: by the rows of cells it lies in
u_cut:  push hl
        ld a,(v_by)
        and 7
        add a,b
        ld c,a
        and 7
        neg
        add a,8
        ld (m_cnt),a                            ; rows left in the first
        ld a,c
        rrca
        rrca
        rrca
        and 31                                  ; not-address: eighths
        ld c,a
        ld a,(v_c)
        rlca
        add a,c
        add a,c
        add a,a
        ld hl,masks
        add hl,a
        ex de,hl                                ; DE = its two mask bytes
        pop hl
        ld a,16
        ld (m_left),a
u_seg:  ld a,(m_left)
        ld b,a
        ld a,(m_cnt)
        cp b
        jr nc,u_1
        ld b,a
u_1:    ld a,(m_left)
        sub b
        ld (m_left),a                           ; B = rows of this part
        ld a,8
        ld (m_cnt),a
        ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        push de
        ld e,a
        and c
        inc a
        jr z,u_full
        ld a,e
        or c
        jr z,u_none
        push hl
        push bc
        ld hl,m_bits
        push de
        ld a,c
        call u_spread
        pop de
        ld a,e
        call u_spread
        pop bc
        pop hl
u_r:    push bc
        ld de,m_bits
        ld b,8
u_b:    ld a,(de)
neg_cut: and (hl)
        out (0x5B),a
        inc hl
        inc de
        djnz u_b
        pop bc
        djnz u_r
        jr u_next
u_full: ld c,0x5B                               ; not-address: the pattern port
        ld a,b
u_f:    DUP 8
        outi
        EDUP
        dec a
        jr nz,u_f
        jr u_next
u_none: ld a,b
        add a,a
        add a,a
        add a,a
        ld b,a
        add hl,a
        xor a
u_e:    out (0x5B),a
        djnz u_e
u_next: pop de
        inc de
        inc de
        inc de
        ld a,(m_left)
        or a
        jr nz,u_seg
        ret
; A = eight dots -> FF at HL for each pattern half byte that is seen. A, C, D, E lost
u_spread: ld e,a
        ld d,high lut
        DUP 4
        ld a,(de)
        ld c,a
        swapnib
        and 0xF0
        sub c
        ld (hl),a
        inc hl
        inc d
        EDUP
        ret

; ================= the copy to the screen =================
; JP in the place of the copier's LD DE,(4 bytes). The game's copy first, then the sprites it goes with.
f_copy: call f_body
        ld (v_sp),sp
        ld sp,stack_top
        FAST
        call hlib_debt_open
        ld a,(v_set)
        ld c,a
        nextreg 0x34,a
        ld a,(v_next)
        or a
        jr z,f_hide
        ld b,a
f_show: ld a,c
        srl a
        or 0xC0
neg_show: nextreg 0x78,a                        ; the fourth attribute, then the next sprite
        inc c
        djnz f_show
f_hide: ld a,(v_set)
        xor SETN
        ld (v_set),a
        nextreg 0x34,a
        ld a,(v_old)
        or a
        jr z,f_flip
        ld b,a
f_h1:   nextreg 0x78,0x40
        djnz f_h1
f_flip: ld a,(v_next)
        ld (v_old),a
        xor a
        ld (v_next),a
        ld a,T_COPY
        call hlib_debt_close
        SLOW
        xor a
        ld (v_in),a
        ld sp,(v_sp)
        ret
f_body: ld de,(SITE_LOCAL_DIRTY_LAST)
        jp SITE_LOCAL_COPY_REST

m_five: DS 5                                    ; a row of cells: FF seen, 0 not
m_all:  DB 0                                    ; FF: every one seen
m_row:  DS 3
m_wide: DS 4
m_left: DB 0
m_cnt:  DB 0
m_bits: DS 8
        ASSERT high m_five = high m_all
; measured over a whole recorded game (172,180 calls no interrupt fell into): the plotter's time from the hook's place to its return
T_OUT   EQU 36                                  ; not-address: the hook's own time outside its window, 1/16 lines
T_COPY  EQU 14                                  ; not-address: the same of f_copy
t_fix:  DB 43 - T_OUT, 22 - T_OUT, 22 - T_OUT   ; one byte wide, two, three; signed
t_line: DB 68,78,56,50,61,62,62,62              ; one byte wide, by x & 7
        DB 99,99,99,109,103,105,99,90           ; the same, touching two bytes
        DB 119,119,153,153,185,185,185,146      ; two bytes wide
        DB 146,146,159,173,180,168,157,149
        DB 177,196,208,225,239,225,207,207      ; three
        DB 207,224,224,236,254,239,219,206
        INCLUDE "lib/hlib_pace.asm"
code_end:
        ASSERT code_end <= 0x3D00               ; not-address: DivMMC watches fetches from 0x3D00 on
        SAVEBIN "frankie_goes_to_hollywood_hooks.bin",hooks_org,code_end-hooks_org

; ================= a painted build's block =================
; Its data stand above 0x3D00, where nothing is run: the dots outside the figure, laid out as `ink`; then the tables and the working bytes.
SEA     EQU 0x3D00                              ; not-address: in the hooks' page
QMAP    EQU 0x3E00                              ; not-address: the same; two dots' codes (0 see-through, 1 the figure, 2 inside, 3 outline) -> their colours
QTABS   EQU 0x3E80                              ; not-address: the same; picture table (2 bytes), low byte of its kind's place in QKINDS; then that of all others
QKINDS  EQU 0x3F00                              ; not-address: the same; body, inside, outline, what they need (bit 0: the inside told apart, bit 1: QMAP)
TABS    EQU 14                                  ; not-address: picture tables
q_f     EQU 0x3FE0                              ; not-address: a row's free dots
q_w     EQU 0x3FE4                              ; not-address: those reached from outside
q_zero  EQU 0x3FE8                              ; not-address: 0, then the colours of the figure being drawn
q_now   EQU q_zero + 1
QOWNER  EQU 0x3FA0                              ; not-address: the kind each kept picture was made for: kinds share the pictures of the blasts
q_id    EQU 0x3FEF                              ; not-address: the kind being drawn: the low byte of its place in QKINDS
q_turn  EQU 0x3FF0                              ; not-address: the place given away next
q_l     EQU 0x3FF1                              ; not-address: the row
q_ch    EQU 0x3FF2                              ; not-address: not 0: the last sweep reached more
        ORG 0x3400                              ; not-address: behind the hooks
        ASSERT code_end <= 0x3400
paint:
; HL = the high byte of the figure's picture table, in A too; D, E = x, y. Every figure gets the edge's way: the cat's high byte goes back
q_kind: push de
        ld d,a
        dec l
        ld e,(hl)
        ld hl,QTABS
        ld b,TABS
q_k1:   ld a,(hl)
        inc l
        xor e
        ld c,a
        ld a,(hl)
        inc l
        xor d
        or c
        jr z,q_k2
        inc l
        djnz q_k1
q_k2:   ld a,(hl)
        ld (q_id),a
        ld l,a
        ld h,high QKINDS
        ld de,q_now
        ldi
        ldi
        ldi
        ldi
        pop de
        ld a,high SITE_LOCAL_PICTURES_CAT
        ret
; a place for a new picture: the free ones, then each in turn
q_room: ld a,(v_many)
        cp STORED
        jr c,q_owns
        pop hl
        ld a,(q_turn)
        cp STORED
        jr c,q_r1
        xor a
q_r1:   ld b,a
        inc a
        ld (q_turn),a
        ld a,b
        call q_owns
        jp k_put
q_owns: ld h,high QOWNER                        ; A = the place, kept
        add a,low QOWNER
        ld l,a
        ld a,(q_id)
        ld (hl),a
        ld a,l
        sub low QOWNER
        ret
; the end of k_same: height and part, C, then the kind. Z: the same
q_same: ld a,(hl)
        cp c
        ret nz
        ld a,b
        add a,low QOWNER
        ld l,a
        ld h,high QOWNER
        ld a,(q_id)
        cp (hl)
        ret
; the cells a figure can touch: a dot of the burst lies beyond its width, so its outline needs all of the bytes and the edge
q_wide: ld a,(v_n)
        add a,a
        add a,a
        add a,a
        add a,2
        ret
; the finished patterns in the kind's colours
q_pack: ld a,(q_now + 3)
        rrca
        jr nc,q_p1
        call q_sea
        ld l,0
q_or:   ld h,high SEA                           ; a dark dot reached from outside is the outline: 3, not 2
        ld a,(hl)
        ld h,high dark
        and (hl)
        ld h,high ink
        or (hl)
        ld (hl),a
        inc l
        jr nz,q_or
q_p1:   call f_pack
        ld a,(q_now + 3)
        and 2
        ret z
        ld de,QMAP
        ld hl,q_zero
q_m1:   ld a,(hl)
        swapnib
        ld c,a
        push hl
        ld hl,q_zero
        ld b,4
q_m2:   ld a,(hl)
        or c
        ld (de),a
        inc l
        inc e
        djnz q_m2
        pop hl
        inc l
        ld a,e
        add a,12                                ; not-address: the next row of sixteen
        ld e,a
        cp 0x40                                 ; not-address: four of them
        jr nz,q_m1
        ld a,(v_bh)
        add a,15
        swapnib
        and 15
        ld b,a                                  ; B = its rows of sprites, 256 bytes each
        ld a,(v_blk)
        ld h,a
        ld l,0
        ld d,high QMAP
q_a:    ld e,(hl)
neg_q_map: ld a,(de)
        ld (hl),a
        inc l
        jr nz,q_a
        inc h
        djnz q_a
        ret
; the dots outside the figure: from the box's rim, which holds none of it, through every dot that is not the figure's, up, down and across
q_sea:  ld hl,SEA
        xor a
q_s1:   ld (hl),a
        inc l
        jr nz,q_s1
        call q_rim
        ld a,(v_bh)
        inc a
        ld l,a
        call q_rim
q_s2:   xor a
        ld (q_ch),a
        inc a
        ld (q_l),a
        ld a,(v_bh)
        ld b,a
q_down: push bc
        ld a,(q_l)
        ld l,a
        dec a
        ld c,a
        call q_row
        ld a,(q_l)
        inc a
        ld (q_l),a
        pop bc
        djnz q_down
        ld a,(q_ch)
        or a
        ret z
        xor a
        ld (q_ch),a
        ld a,(v_bh)
        ld b,a
        ld (q_l),a
q_up:   push bc
        ld a,(q_l)
        ld l,a
        inc a
        ld c,a
        call q_row
        ld a,(q_l)
        dec a
        ld (q_l),a
        pop bc
        djnz q_up
        ld a,(q_ch)
        or a
        ret z
        jr q_s2
q_rim:  ld a,0xFF                               ; not-address: every dot
        ld (hl),a
        set 6,l
        ld (hl),a
        set 7,l
        ld (hl),a
        res 6,l
        ld (hl),a
        ret
; row L, reached from the row C beside it
q_row:  ld b,high SEA
        ld de,q_f
        DUP 4
        ld h,high ink
        ld a,(hl)
        cpl
        ld (de),a
        ld h,high SEA
        ld a,(bc)
        or (hl)
        ex de,hl
        and (hl)
        set 2,l
        ld (hl),a
        res 2,l
        inc l
        ex de,hl
        ld a,l
        add a,64                                ; not-address: the next byte column
        ld l,a
        ld a,c
        add a,64                                ; not-address: the same
        ld c,a
        EDUP
        ld hl,q_w + 3                           ; a carry runs through free dots to the left
        ld de,q_f + 3
        ld c,0
        DUP 4
        ld a,(de)
        ld b,a
        rr c
        adc a,(hl)
        rl c
        cpl
        and b
        or (hl)
        ld (hl),a
        dec l
        dec e
        EDUP
        inc l
        inc e
        ld c,0
        DUP 4                                   ; and, the row in a mirror, to the right
        ld a,(de)
        mirror a
        ld b,a
        ld a,(hl)
        mirror a
        rr c
        adc a,b
        rl c
        cpl
        and b
        mirror a
        or (hl)
        ld (hl),a
        inc l
        inc e
        EDUP
        ld a,(q_l)
        ld l,a
        ld h,high SEA
        ld de,q_w
        ld c,0
        DUP 4
        ld a,(de)
        ld b,a
        xor (hl)
        or c
        ld c,a
        ld (hl),b
        inc e
        ld a,l
        add a,64                                ; not-address: the next byte column
        ld l,a
        EDUP
        ld a,(q_ch)
        or c
        ld (q_ch),a
        ret
paint_end:
        ASSERT paint_end <= SEA
        SAVEBIN "frankie_goes_to_hollywood_paint.bin",paint,paint_end-paint

; ================= the loader stub's set-up =================
        ORG 0xD000                              ; not-address: the loader stub's bank, seen at 0xC000
setup:  nextreg 0x15,0                          ; no sprites until they are all off
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128                                ; not-address: every sprite
s_off:  xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz s_off
        nextreg 0x4B,0                          ; not-address: index 0 see-through
        nextreg 0x43,0x20                       ; not-address: the sprites' first palette
        ld hl,s_cols
        ld de,0x0800                            ; not-address: eight colours, from palette place 0
s_pal:  ld a,e
        nextreg 0x40,a
        nextreg 0x44,0                          ; place 0: see-through
        nextreg 0x44,0
        ld a,(hl)
        inc hl
        nextreg 0x44,a                          ; place 1: the figure
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        nextreg 0x44,0                          ; place 2: the dark dots, black
        nextreg 0x44,0
        ld a,e
        add a,16
        ld e,a
        dec d
        jr nz,s_pal
pt_cols: nextreg 0x43,0                         ; painted: CALL q_cols / NOP
        nextreg 0x1C,2                          ; not-address: the sprites' window from its first value
        nextreg 0x19,0                          ; not-address: x 0
        nextreg 0x19,215                        ; not-address: to 215
        nextreg 0x19,16                         ; not-address: lines 16
        nextreg 0x19,159                        ; not-address: to 159: the game's picture
        nextreg 0x15,0x41                       ; not-address: sprites on, the lower number in front
        ret
; the eight colours as the screen shows them without BRIGHT, nine bits each
s_cols: DB 0x00,0, 0x02,1, 0xA0,0, 0xA2,1, 0x14,0, 0x16,1, 0xB4,0, 0xB6,1
setup_end:
        SAVEBIN "frankie_goes_to_hollywood_setup.bin",setup,setup_end-setup
; a painted build's: places 3 to 15 of the eight palettes, the same in each. 1 stays the game's colour, 2 black
q_cols: ld e,3
q_c1:   ld a,e
        nextreg 0x40,a
        ld hl,s_paints
        ld b,13                                 ; not-address: places
q_c2:   ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz q_c2
        ld a,e
        add a,16
        ld e,a
        cp 0x80                                 ; not-address: eight palettes
        jr c,q_c1
        nextreg 0x43,0
        ret
; black, white, dark white, dark red, red, orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
s_paints: DB 0x00, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7
q_cols_end:
        SAVEBIN "frankie_goes_to_hollywood_paint_setup.bin",q_cols,q_cols_end-q_cols

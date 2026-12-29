; Camelot Warriors (Dinamic 1987, 48K): knight, creatures and set pieces as hardware sprites over the game's own drawing.
; Engine nexclash/camelot_warriors.py, facts games/camelot_warriors.md; every game address is a SITE_* name
; (docs/sites/camelot_warriors.json). The game draws one figure a time: at the draw's entry the hook keeps what is drawn, at
; the draw's end (the copy to the screen is done) the figure goes on show as ready-made patterns, uploaded by DMA into the
; hidden one of two groups for its slot. The game's paint of the cells round a creature goes into a copy in this page instead
; of the screen, and the game's own collision read gets that copy: the same decisions, no coloured squares.
; Entries: free bytes of the 48K ROM (alt ROM image). The rest: a page of RAM at slot 0 with its own stack and its own copy of
; the interrupt's part of the ROM (put there by the build).
        DEVICE ZXSPECTRUMNEXT
STILL   EQU 450                                 ; not-address: turns of the wait after a still figure
LINES   EQU 312                                 ; not-address: video lines a frame
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_REC  EQU 27                                  ; not-address: the pictures' table and records, at slot 1
PG_PAT  EQU 32                                  ; not-address: the first page of patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
WB      EQU 0x1800                              ; not-address: the attributes as the original has them (same low 12 bits as the screen's)
MASKBUF EQU 0x1B80                              ; not-address: one pattern, cut
OV      EQU 0x1C00                              ; not-address: per cell the colour the game's paint put there, or 0xFF
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
ATTR    EQU 0x5800                              ; not-address: the screen's colour cells
KEYS    EQU 0x02BF                              ; not-address: the ROM's KEYBOARD, called by its interrupt routine
NOSLOT  EQU 0xFF                                ; not-address: no sprite slot for this draw
SOLW    EQU 12                                  ; not-address: columns of the solid-cell box
SOLH    EQU 11                                  ; not-address: rows of it
RECMAX  EQU 42                                  ; not-address: bytes of a record at most
F_PART  EQU 1                                   ; not-address: record flag: colours fixed part by part
F_FROG  EQU 2                                   ; not-address: the knight as a frog
F_HOLD  EQU 4                                   ; not-address: the candle holder, mirrored at its other place
HOLDX   EQU 96                                  ; not-address: left of this x the holder is the mirrored one
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the hook goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_DRAW  EQU 0x70                                ; not-address: R
D_PIN   EQU 0x00                                ; not-address: R
D_POUT  EQU 0x69                                ; not-address: R
D_SHOW  EQU 0x60                                ; not-address: R
D_CIN   EQU 0x00                                ; not-address: R
D_COUT  EQU 0x69                                ; not-address: R
D_KN    EQU 0x70                                ; not-address: R
D_PANEL EQU 0x70                                ; not-address: R
D_ROOM  EQU 0x70                                ; not-address: R
D_TITLE EQU 0x70                                ; not-address: R

; =============================== entries, in the alt ROM image ===============================
        MACRO ENTER
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        ENDM
        MACRO LEAVE
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        ENDM
        ORG ROM_ORG
t_draw: ENTER
        call h_draw
        LEAVE
        jp SITE_LOCAL_DRAW_BODY
t_paint: ENTER
        call h_pin
        call SITE_LOCAL_PAINT_MAIN
        call h_pout
        LEAVE
        ret
; the draw's copy of the composed box to the screen: the figure's new patterns are made ready before it (in the pair not
; on show), the copy waits until the beam is off the figure, and the sprites switch right behind it. The game's copy
; runs with the ROM at 0x0000 as in the original: a write below 0x4000 is lost there, never into the hooks
t_show: ENTER
        call h_prep
        LEAVE
        call SITE_LOCAL_COPY_MAIN
        ENTER
        call h_show
        LEAVE
        ret
t_coll: ENTER
        call h_cin
        call SITE_LOCAL_COLLIDE_MAIN
        call h_cout
        LEAVE
        ret
t_knight: ENTER
        call h_knight
        LEAVE
        jp SITE_LOCAL_RESTORE
t_panel: ENTER
        call h_panel
        LEAVE
        jp SITE_LOCAL_PANEL_MAIN
t_room: ENTER
        call h_room
        LEAVE
        jp SITE_LOCAL_ROOM_LOAD
t_title: ENTER
        call h_title
        LEAVE
        jp SITE_LOCAL_TITLE_MAIN
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
        DEFINE HLIB_R_ISR isr
HLIB_V_R EQU v_r
code:   ds 0x38 - RSET                          ; not-address: so that hlib_r_isr itself stands at 0x0038: an interrupt inside a hook
        INCLUDE "lib/hlib_r.asm"
RSET    EQU hlib_r_isr - hlib_r_set
        ASSERT hlib_r_isr == 0x38               ; not-address: the interrupt's place
rom_keys: ds 0x400 - $                          ; not-address: the ROM's key tables and key scan (0x0205-0x03xx), put here by the build

; the ROM's interrupt routine, instruction for instruction
isr:    push af
        push hl
        ld hl,(HW_FRAMES)
        inc hl
        ld (HW_FRAMES),hl
        ld a,h
        or l
        jr nz,.k
        inc (iy+0x40)                           ; not-address: FRAMES + 2
.k:     push bc
        push de
        call KEYS
        pop de
        pop bc
        pop hl
        pop af
        ei
        ret

; every hook: registers and R as they came, 28 MHz inside
        MACRO HOOK
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO UNHOOK delta
        ld a,delta
        call hlib_r_set
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ret
        ENDM

; the game's own paint, collision read and screen copy run at 28 MHz (they pay for the hooks' time): the speed the
; game had is kept, left at 28 on the way out of the first hook and given back by the second
fast:   ld a,(v_speed)
        ld (v_orig),a
        ld a,3
        ld (v_speed),a                          ; not-address: 28 MHz
        ret
slow:   ld a,(v_orig)
        ld (v_speed),a
        ret

; ---- the draw's entry: what is drawn now ---------------------------------------------------------------
h_draw: HOOK
!neg_draw: call capture
        UNHOOK D_DRAW

; slot of the caller: knight 0; creatures c2, c0, c1 -> 1, 2, 3 (the game's drawing order: later in front)
capture: ld hl,(v_sp)
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the caller's return address
        xor a
        ld (v_kind),a                           ; 0 knight, 1 creature
        ld (v_known),a
        ld hl,SITE_LOCAL_RET_KNIGHT_ON
        call same
        jr z,.kn
        ld hl,SITE_LOCAL_RET_KNIGHT_OFF
        call same
        jr z,.kn
        ld hl,SITE_LOCAL_RET_CREATURE_ON
        call same
        jr z,.cr
        ld hl,SITE_LOCAL_RET_CREATURE_OFF
        call same
        jr z,.cr
        jr .no
.cr:    ld a,1
        ld (v_kind),a
        ld a,(SITE_LOCAL_VAR_INDEX)
        cp 3
        jr nc,.no
        ld hl,slots
        add a,l
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        ld a,(hl)
        jr .set
.no:    ld a,NOSLOT
        jr .set
.kn:    xor a
.set:   ld (v_slot),a
        cp NOSLOT
        ret z
        ld hl,(SITE_LOCAL_VAR_PICTURE)
        ld de,SITE_LOCAL_BLANK
        and a
        sbc hl,de
        ret z                                   ; the empty picture: the figure goes
        add hl,de
        call lookup                             ; HL = the picture -> the record in v_rec, carry if none
        ret c
        ld a,(SITE_LOCAL_VAR_X)
        ld (v_x),a
        ld a,(SITE_LOCAL_VAR_Y)
        ld (v_y),a
        ld a,(SITE_LOCAL_VAR_LINES)
        ld (v_lines),a
        cp 3
        ret c                                   ; too few lines: the game composes nothing
        ld b,a
        ld a,(v_rec+1)
        cp b
        ret c                                   ; more lines than the picture has: not this picture
        ; its colours and patterns
        ld hl,(v_rec+4)
        ld (v_pats),hl
        ld a,(v_kind)
        or a
        jr nz,.creature
        ld a,(v_rec+2)
        and F_FROG
!neg_frog: jr z,.white
        ld a,1
        jr .pal
.white: xor a
        jr .pal
.creature: ld a,(SITE_LOCAL_VAR_INK)
!neg_ink: and 7
        ld c,a
        ld a,(v_rec+2)
        and F_PART
        jr z,.solid
        ld a,c
        or a
        jr nz,.mono
        ld a,(v_rec+2)
        and F_HOLD
        jr z,.parts
        ld a,(v_x)
        cp HOLDX
        jr nc,.parts
        ld hl,(v_rec+8)
!neg_mirror: ld (v_pats),hl
.parts: ld a,8                                  ; not-address: the palette of the fixed parts
        jr .pal
.mono:  ld hl,(v_rec+6)
        ld (v_pats),hl
        ld a,c
        add a,8
        jr .pal
.solid: ld a,c
        or a
        ret z                                   ; no colour byte, no fixed colours: the original's own drawing stays
        add a,8
.pal:   ld (v_pal),a
        ld a,1
        ld (v_known),a
        ret
same:   ld a,l                                  ; Z when HL = DE
        cp e
        ret nz
        ld a,h
        cp d
        ret
slots:  db 2, 3, 1                              ; creature index 0, 1, 2

; HL = a picture's address: binary search in the table; its record into v_rec; carry: none
lookup: nextreg 0x51,PG_REC
        ld (v_want),hl
        ld hl,0
        ld (v_lo),hl
        ld hl,(SLOT1)                           ; the count
        ld (v_hi),hl
.l:     ld hl,(v_hi)
        ld de,(v_lo)
        and a
        sbc hl,de
        jr z,.none
        jr c,.none
        srl h
        rr l
        add hl,de                               ; HL = the middle
        ld (v_mid),hl
        add hl,hl
        add hl,hl
        ld de,SLOT1+2
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(v_want)
        and a
        sbc hl,de
        pop hl
        jr z,.hit
        jr c,.below
        ld hl,(v_mid)
        inc hl
        ld (v_lo),hl
        jr .l
.below: ld hl,(v_mid)
        ld (v_hi),hl
        jr .l
.hit:   ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld de,v_rec
        ld bc,RECMAX
        ldir
        nextreg 0x51,0xFF
        and a
        ret
.none:  nextreg 0x51,0xFF
        scf
        ret

; ---- the game's paint: into the copy, unless the figure has no sprite ---------------------------------
h_pin:  HOOK
        xor a
        ld (v_red),a
        ld a,(SITE_LOCAL_PAINT_MAIN)
        cp 0xC9                                 ; not-address: RET: the game has its paint off
        jr z,pin_x
        ld a,(iy+1)
        or a
        jr z,pin_x
        call rect                               ; v_at, v_rows, v_cols: the cells it can write
        ld a,(v_known)
        or a
        jr z,pin_scr                            ; no sprite for it: the game paints the screen
        ld a,(v_title)
        or a
        jr nz,pin_scr
        ld a,1
        ld (v_red),a
        call copy_in
!neg_paint: ld hl,WB
        ld (SITE_LOCAL_PAINT_OPERAND),hl
pin_x:  call fast
        UNHOOK D_PIN
pin_scr: call forget                            ; what it writes now is on the screen: the copy holds it no more
        jr pin_x
h_pout: HOOK
        ld a,(v_red)
        or a
        jr z,pout_x
        ld hl,ATTR
        ld (SITE_LOCAL_PAINT_OPERAND),hl
        call keep
        ld ix,8                                 ; not-address: above IY and IX stand HL, DE, BC, AF
        add ix,sp
        set 6,(ix-3)                            ; not-address: HL's high byte: the screen's address, as the original's paint leaves it
pout_x: call slow
        UNHOOK D_POUT

; the rectangle's cells below 0x40 (those the paint writes) out of the copy
forget: ld hl,(v_at)
        ld a,(v_rows)
        dec a
        ld b,a
        ld a,(iy+1)
        and 7
        ld a,(iy+1)
        rrca
        rrca
        rrca
        and 0x1F
        jr nz,.a
        inc a
.a:     ld b,a                                  ; the paint's own rows: lines / 8 (or 1), one more off a row's edge
        ld a,(iy+0)
        and 7
        jr z,.r
        inc b
.r:     push bc
        push hl
        ld a,(v_cols)
        ld b,a
.c:     ld a,h
        cp 3
        jr nc,.x
        push hl
        ld de,ATTR
        add hl,de
        ld a,(hl)
        cp 0x40                                 ; not-address: a cell the paint leaves
        pop hl
        jr nc,.k
        push hl
        ld de,OV
        add hl,de
        ld (hl),0xFF
        pop hl
.k:     inc hl
        djnz .c
.x:     pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .r
        ret

; the paint's rectangle from the game's own box: IY+0 y, +1 lines, +2 column, +3 columns
rect:   ld a,(iy+0)
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(iy+2)
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     ld (v_at),hl
        ld a,(iy+1)
        rrca
        rrca
        rrca
        and 0x1F
        add a,2
        ld (v_rows),a
        ld a,(iy+3)
        or a
        jr nz,.c
        ld a,1
.c:     ld (v_cols),a
        ret
; the cells of the rectangle as the original has them -> WB
copy_in: ld hl,(v_at)
        ld a,(v_rows)
        ld b,a
.r:     push bc
        push hl
        ld a,(v_cols)
        ld b,a
.c:     ld a,h
        cp 3
        jr nc,.x                                ; past the cells
        push hl
        ld de,OV
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr nz,.o
        ld de,ATTR-OV
        add hl,de
        ld a,(hl)
.o:     ld c,a
        pop hl
        push hl
        ld de,WB
        add hl,de
        ld (hl),c
        pop hl
        inc hl
        djnz .c
.x:     pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .r
        ret
; after the paint: per cell, what differs from the screen is paint
keep:   ld hl,(v_at)
        ld a,(v_rows)
        ld b,a
.r:     push bc
        push hl
        ld a,(v_cols)
        ld b,a
.c:     ld a,h
        cp 3
        jr nc,.x
        push hl
        ld de,WB
        add hl,de
        ld c,(hl)
        ld de,ATTR-WB
        add hl,de
        ld a,(hl)
        cp c
        jr nz,.p
        ld c,0xFF
.p:     pop hl
        push hl
        ld de,OV
        add hl,de
        ld (hl),c
        pop hl
        inc hl
        djnz .c
.x:     pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .r
        ret

; ---- the collision read: from the copy, with the paint in it ---------------------------------------------
h_cin:  HOOK
        ; only the cells the read can reach: from the figure's first cell, its rows and columns and one more of each
        ld a,(SITE_LOCAL_VAR_ROWS)
        add a,2
        cp 25                                   ; not-address: cell rows and one
        jr c,.rows
        ld a,24                                 ; not-address: cell rows
.rows:  ld b,a                                  ; B = rows
        ld a,(SITE_LOCAL_VAR_COLS)
        add a,2
        cp 33                                   ; not-address: cell columns and one
        jr c,.cols
        ld a,32                                 ; not-address: cell columns
.cols:  ld c,a                                  ; C = columns
        ld a,(SITE_LOCAL_VAR_Y)
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(SITE_LOCAL_VAR_X)
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a
        ld d,0
        add hl,de                               ; HL = the first cell
.r:     push bc
        push hl
        ld a,h
        cp 3
        jr nc,.x
        ld de,ATTR
        add hl,de
        ld d,h
        ld e,l
        ld a,d
        sub high (ATTR-WB)
        ld d,a                                  ; DE = the copy's cell
        push bc
        ld b,0
        ldir
        pop bc
        pop hl
        push hl                                 ; the row's first cell again: the paint over the copy
        ld a,h
        add a,high WB
        ld d,a
        ld e,l
        ld a,l
        push de
        ld de,OV
        add hl,de
        pop de
        ld b,c
.o:     ld a,(hl)
        cp 0xFF
        jr z,.n
!neg_coll: ld (de),a
.n:     inc hl
        inc de
        djnz .o
.x:     pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .r
        ld hl,WB
        ld (SITE_LOCAL_COLLIDE_OPERAND),hl
        call fast
        UNHOOK D_CIN
h_cout: HOOK
        call slow
        ld hl,ATTR
        ld (SITE_LOCAL_COLLIDE_OPERAND),hl
        push ix
        pop hl
        set 6,h                                 ; not-address: the screen's address again, in IX
        push hl
        pop ix
        ld hl,2                                 ; not-address: IX saved above IY
        add hl,sp
        push ix
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        UNHOOK D_COUT

; ---- the knight's box gets the room's colours: so does the copy -------------------------------------------
h_knight: HOOK
!neg_knight: call unpaint
        UNHOOK D_KN
unpaint: ld a,(SITE_LOCAL_VAR_Y)
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(SITE_LOCAL_VAR_X)
        ld c,a
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a
        ld d,0
        add hl,de
        ld de,OV
        add hl,de                               ; HL = the first cell
        ld a,c
        and 7
        ld c,0
        jr z,.al
        inc c
.al:    ld a,(SITE_LOCAL_VAR_WIDTH)
        add a,c
        ld c,a                                  ; C = columns
        ld a,(SITE_LOCAL_VAR_LINES)
        rrca
        rrca
        rrca
        and 0x1F
        ld b,a
        or a
        ret z
.r:     push bc
        push hl
        ld b,c
.c:     ld a,h
        cp high (OV+768)
        jr nc,.x
        ld (hl),0xFF
        inc hl
        djnz .c
.x:     pop hl
        ld de,32
        add hl,de
        pop bc
        djnz .r
        ret

; ---- a panel, a room, the title: every sprite off ----------------------------------------------------------
h_panel: HOOK
!neg_panel: call sprites_off
        call panel_cells
        UNHOOK D_PANEL
h_room: HOOK
        xor a
        ld (v_title),a
!neg_room: call sprites_off
        ld hl,OV
        ld de,OV+1
        ld bc,767                               ; not-address: cells less one
        ld (hl),0xFF
        ldir
        UNHOOK D_ROOM
h_title: HOOK
        ld a,1
!neg_title: ld (v_title),a
        call sprites_off
        UNHOOK D_TITLE
; the panel writes two rows of cells over the room: the copy holds no paint there any more
panel_cells: ld a,(SITE_LOCAL_VAR_PANEL_ROW)
        cp 23                                   ; not-address: rows that leave room for the second
        ret nc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(SITE_LOCAL_VAR_PANEL_COL)
        ld e,a
        ld d,0
        add hl,de
        ld de,OV
        add hl,de
        call .row
        ld de,32
        add hl,de
.row:   push hl
        ld a,(SITE_LOCAL_VAR_PANEL_WIDTH)
        ld b,a
.p:     ld (hl),0xFF
        inc hl
        djnz .p
        pop hl
        ret
sprites_off: ld hl,v_last
        ld b,32
.l:     ld (hl),0
        inc hl
        djnz .l
        ld b,128                                ; not-address: sprites
        xor a
.s:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .s
        ld hl,v_shown
        ld b,4
.z:     ld (hl),0
        inc hl
        djnz .z
        ld hl,0xFFFF
        ld (v_keys),hl
        ld (v_keys+2),hl
        ld (v_keys+4),hl
        ld (v_keys+6),hl
        ret

; ---- the draw's end: the figure goes on show --------------------------------------------------------------
h_prep: HOOK
        call prep
!neg_beam: call beam_off
        call fast
        UNHOOK D_PIN
h_show: HOOK
        call slow
!neg_show: call commit
        call still_time
        UNHOOK D_SHOW
; a figure that did not move cost the hooks next to nothing, the game's copy at 28 MHz less than at its own clock:
; about half a millisecond back, so that a room of still pictures does not run ahead of the original
still_time: ld a,(v_act)
        cp 2
        ret nz
        ld a,(v_move)
        or a
        ret nz
        ld bc,STILL
.d:     dec bc
        ld a,b
        or c
        jr nz,.d
        ret
commit: ld a,(v_act)
        dec a
        jp z,sh_hide
        dec a
        jp z,attrs
        ret
prep:   xor a
        ld (v_act),a
        ld (v_move),a
        ld a,(v_slot)
        cp NOSLOT
        ret z
        ld a,1
        ld (v_act),a                            ; hide, unless the figure is one to show
        ld a,(v_known)
        or a
        jp z,forget_last
        ld a,(v_title)
        or a
        jp nz,forget_last
        ld a,2
        ld (v_act),a
        call moved                              ; v_move: not the figure, place and lines it showed last
        call solid                              ; v_cut: cut by lines or by solid cells
        ld a,(v_slot)
        ld e,a
        ld d,0
        ld hl,v_group
        add hl,de
        ld (v_gp),hl
        ld hl,v_keys
        add hl,de
        add hl,de
        ld (v_kp),hl
        ld a,(v_cut)
        or a
        jr nz,.up
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_pats)
        and a
        sbc hl,de
        jr z,.same
.up:    ld hl,(v_gp)
        ld a,(hl)
!neg_group: xor 1
        ld (hl),a
        call upload
        ld hl,(v_pats)
        ld a,(v_cut)
        or a
        jr z,.k
        ld hl,0xFFFF                            ; a cut set is made again at every show
.k:     ex de,hl
        ld hl,(v_kp)
        ld (hl),e
        inc hl
        ld (hl),d
.same:  ret
sh_hide: ld a,(v_slot)
        ld e,a
        ld d,0
        ld hl,v_shown
        add hl,de
        ld a,(hl)
        ld (hl),0
        or a
        ret z
        ld b,a
        ld a,(v_slot)
        add a,a
        add a,a
        add a,a
        add a,a
!neg_off:
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; this slot's figure against the one it showed last: place, lines, picture -> v_move
moved:  ld a,(v_slot)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,v_last
        add hl,de                               ; eight bytes a slot: x, y, lines, patterns
        ld de,v_x
        ld a,(de)
        call .one
        ld a,(v_y)
        call .one
        ld a,(v_lines)
        call .one
        ld a,(v_pats)
        call .one
        ld a,(v_pats+1)
.one:   cp (hl)
        jr z,.n
        ld (hl),a
        push af
        ld a,1
        ld (v_move),a
        pop af
.n:     inc hl
        ret
forget_last: ld a,(v_slot)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,v_last+2
        add hl,de
        ld (hl),0                               ; no figure shows no lines
        ret

; wait while the beam is from 16 lines above a moving figure to 8 below it: its new dots and its sprites go on show
; together, unseen. A line counter that stands still ends the wait by the count.
beam_off: ld a,(v_act)
        cp 2
        ret nz
        ld a,(v_move)
        or a
        ret z
        ld a,(v_rec+1)
        add a,24                                ; not-address: the 16 above and 8 below
        ld l,a
        ld h,0
        ld (v_span),hl
        ld a,(v_y)
        ld e,a
        ld d,0                                  ; DE = the figure's top line
        ld hl,16                                ; not-address: lines above
        and a
        sbc hl,de                               ; how far the wait starts above line 0, or -(its first line)
        jr nc,.k
        ld de,LINES
        add hl,de
.k:     ld (v_top),hl                           ; added to a line: its place in the wait's lines
        ld ix,0
.w:     inc ix
        ld a,ixh
        cp 8                                    ; not-address: turns, far over a frame's lines
        ret nc
        call vline                              ; HL = the line
        ld de,(v_top)
        add hl,de
        ld de,LINES
        and a
        sbc hl,de
        jr nc,.m
        add hl,de
.m:     ld de,(v_span)
        and a
        sbc hl,de
        jr c,.w
        jr z,.w
        ret
; HL = the video line now, the high bit read twice
vline:  ld bc,0x243B                          ; not-address: the NextReg select port
.r:     ld a,0x1E                               ; not-address: the line's high bit
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F                               ; not-address: the line's low byte
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E                               ; not-address: the high bit again
        out (c),a
        inc b
        in a,(c)
        dec b
        cp h
        jr nz,.r
        and 1
        ld h,a
        ret

; the box's cells that hide a figure: ink and paper alike in what the original shows there
solid:  xor a
        ld (v_cut),a
        dec a
        ld (v_limit),a                          ; the last box line shown: all, unless lines are cut
        ld a,(v_rec+1)
        ld b,a
        ld a,(v_lines)
        cp b
        jr z,.full
        ld a,(v_lines)
        ld (v_limit),a
!neg_cutf: ld a,1
        ld (v_cut),a
.full:  ld hl,v_sol
        ld de,v_sol+1
        ld bc,SOLW*SOLH-1
        ld (hl),0
        ldir
        ld a,(v_x)
        sub 1
        ld l,a
        sbc a,a
        ld h,a                                  ; HL = x - 1
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld a,l
        ld (v_col0),a                           ; the box's first cell column, -1 at the left edge
        ld a,(v_y)
        sub 1
        ld l,a
        sbc a,a
        ld h,a
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld a,l
        ld (v_row0),a
        ; the box in cells, from its first cell
        ld a,(v_x)
        dec a
        ld c,a
        ld a,(v_col0)
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,c
        sub b
        ld (v_xr),a                             ; x - 1 from the box's first cell
        ld b,a
        ld a,(v_rec)
        add a,a
        add a,a
        add a,a
        add a,b
        inc a
        rrca
        rrca
        rrca
        and 0x1F
        inc a
        ld (v_ncol),a
        ld a,(v_y)
        dec a
        ld c,a
        ld a,(v_row0)
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,c
        sub b
        ld (v_yr),a
        ld b,a
        ld a,(v_lines)
        add a,b
        inc a
        rrca
        rrca
        rrca
        and 0x1F
        inc a
        ld (v_nrow),a
        ld ix,v_sol
        ld a,(v_row0)
        ld c,a                                  ; C = the cell row
        ld a,(v_nrow)
        ld b,a
.r:     push bc
        ld a,c
        cp 24                                   ; not-address: cell rows
        jr nc,.nr
        ld a,c
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(v_col0)
        ld e,a                                  ; E = the column
        ld a,(v_ncol)
        ld d,a
.c:     ld a,e
        cp 32                                   ; not-address: cell columns
        jr nc,.nc
        push hl
        push de
        ld d,0
        add hl,de
        ld de,OV
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr nz,.o
        ld de,ATTR-OV
        add hl,de
        ld a,(hl)
.o:     ld d,a
        and 7
        ld e,a
        ld a,d
        rrca
        rrca
        rrca
        and 7
        cp e
        pop de
        pop hl
        jr nz,.nc
!neg_mask: ld (ix+0),1
.nc:    inc ix
        inc e
        dec d
        jr nz,.c
        ld a,(v_ncol)
        neg
        add a,SOLW
        ld e,a
        ld d,0
        add ix,de                               ; on to the next row of marks
        jr .n
.nr:    ld de,SOLW
        add ix,de
.n:     pop bc
        inc c
        djnz .r
        ld hl,v_sol
        ld a,(v_nrow)
        ld b,a
.s:     push hl
        ld a,(v_ncol)
        ld c,a
.t:     ld a,(hl)
        or a
        jr nz,.hit
        inc hl
        dec c
        jr nz,.t
        pop hl
        ld de,SOLW
        add hl,de
        djnz .s
        ret
.hit:   pop hl
        ld a,1
        ld (v_cut),a
        ret

; the patterns of the figure into its slot's group: by DMA, a whole picture at once, or one by one when cut
upload: ld a,(v_slot)
        add a,a
        ld e,a
        ld hl,(v_gp)
        ld a,(hl)
        add a,e                                 ; slot * 2 + group
        add a,a
        add a,a
        add a,a                                 ; * 8: the 8-bit pattern slot (sixteen patterns of 4 bits)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_cut)
        or a
        jr nz,cut_up
        ld hl,(v_pats)
        call pat_addr                           ; page at slot 1, HL = the pattern
        ld (dma_src),hl
        ld a,(v_rec+3)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; * 128
        ld (dma_len),hl
        call dma
        nextreg 0x51,0xFF
        ret
; HL = a pattern's number: its page to slot 1, HL = its address
pat_addr: ld a,l
        and 0x3F
        ld d,a
        add hl,hl
        add hl,hl                               ; H = number / 64
        ld a,h
        add a,PG_PAT
        nextreg 0x51,a
        ld a,d
        ld l,0
        srl a
        rr l
        or high SLOT1
        ld h,a
        ret
dma:    ld hl,dmaprog
        ld bc,dmaprog_end-dmaprog << 8 | 0x6B   ; not-address: the DMA port
        otir
        ret
dmaprog: db 0xC3, 0x7D
dma_src: dw 0
dma_len: dw 0
        db 0x14, 0x28, 0xAD, 0x5B, 0x00, 0x82, 0xCF, 0x87        ; not-address: port B = the sprite pattern port
dmaprog_end:

; one pattern after another: copied out, the hidden pixels cleared, sent
cut_up: ld hl,(v_pats)
        ld (v_pat),hl
        ld a,(v_rec+3)
        ld (v_left),a
        ld hl,v_rec+10
        ld (v_piece),hl
.p:     ld hl,(v_pat)
        call pat_addr
        ld de,MASKBUF
        ld bc,128                               ; not-address: bytes of a pattern
        ldir
        nextreg 0x51,0xFF
        ld hl,(v_piece)
        ld a,(v_xr)
        add a,(hl)
        ld (v_px),a                             ; the sprite's left from the box's first cell
        inc hl
        ld a,(v_yr)
        add a,(hl)
        ld (v_py),a
        ld a,(hl)
        ld (v_dy),a                             ; its top line in the picture's box (0 the line above)
        inc hl
        ld (v_piece),hl
        ld ix,MASKBUF
        ld b,16                                 ; not-address: lines
.r:     push bc
        ld a,(v_dy)
        ld c,a
        ld a,(v_limit)
        cp c                                    ; box line 0 is the line above; line n is the picture's n-1
!neg_cut: jr c,.zero
        ld a,(v_py)
        rrca
        rrca
        rrca
        and 0x1F
        ld l,a
        add a,a
        add a,l
        add a,a
        add a,a                                 ; * SOLW
        ld e,a
        ld d,0
        ld hl,v_sol
        add hl,de
        ex de,hl                                ; DE = the row of marks
        ld h,d
        ld l,e
        xor a
        ld b,SOLW
.any:   or (hl)
        inc hl
        djnz .any
        or a
        jr z,.kept                              ; no solid cell in this row: the line as it is
        ld a,(v_px)
        ld c,a                                  ; C = the pixel's x from the box's first cell
        ld b,8                                  ; not-address: bytes a line
.b:     call mark
        jr z,.l
        ld a,(ix+0)
        and 0x0F
        ld (ix+0),a
.l:     inc c
        call mark
        jr z,.m
        ld a,(ix+0)
        and 0xF0
        ld (ix+0),a
.m:     inc c
        inc ix
        djnz .b
        jr .n
.kept:  ld bc,8                                 ; not-address: bytes a line
        add ix,bc
        jr .n
.zero:  ld b,8
.z:     ld (ix+0),0
        inc ix
        djnz .z
.n:     ld hl,v_py
        inc (hl)
        ld hl,v_dy
        inc (hl)
        pop bc
        djnz .r
        ld hl,MASKBUF
        ld (dma_src),hl
        ld hl,128
        ld (dma_len),hl
        call dma
        ld hl,(v_pat)
        inc hl
        ld (v_pat),hl
        ld hl,v_left
        dec (hl)
        jp nz,.p
        ret
; C = x from the box's first cell, DE = the row of marks -> Z: not hidden
mark:   ld a,c
        rrca
        rrca
        rrca
        and 0x1F
        cp SOLW
        jr nc,.n
        ld l,a
        ld h,0
        add hl,de
        ld a,(hl)
        or a
        ret
.n:     xor a
        ret

; the slot's sprites: piece i at (x - 1 + dx, y - 1 + dy), the slot's group's patterns
attrs:  ld a,(v_slot)
        add a,a
        add a,a
        add a,a
        add a,a
        nextreg 0x34,a
        ld (v_spr),a
        ld a,(v_slot)
        add a,a
        ld e,a
        ld hl,(v_gp)
        ld a,(hl)
        add a,e
        add a,a
        add a,a
        add a,a
        add a,a                                 ; slot * 32 + group * 16
        ld (v_p),a
        ld a,(v_rec+3)
        ld (v_left),a
        ld hl,v_rec+10
.s:     ld a,(v_spr)
        nextreg 0x34,a
        inc a
        ld (v_spr),a
        ld a,(v_x)
        add a,31                                ; not-address: the sprites' left edge (32) less the margin
        ld e,a
        ld a,0
        adc a,a
        ld d,a                                  ; DE = x - 1 + 32
        ld a,e
        add a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,d
        adc a,0
        ld d,a
        ld a,(v_y)
        add a,31                                ; not-address: the sprites' top edge (32) less the margin
        add a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(v_pal)
        add a,a
        add a,a
        add a,a
        add a,a
        or d
        nextreg 0x37,a
        ld a,(v_p)
        ld c,a
        srl a
        or 0xC0                                 ; on show, five bytes
        nextreg 0x38,a
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80                                 ; four bits a dot, the half
        nextreg 0x39,a
        ld a,c
        inc a
        ld (v_p),a
        ld a,(v_left)
        dec a
        ld (v_left),a
        jr nz,.s
        ld a,(v_slot)                           ; the sprites the picture before had more
        ld e,a
        ld d,0
        ld hl,v_shown
        add hl,de
        ld a,(v_rec+3)
        ld c,a
        ld a,(hl)
        ld (hl),c
        sub c
        ret c
        ret z
        ld b,a
        ld a,(v_spr)
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_act:  db 0
v_move: db 0
v_top:  dw 0
v_span: dw 0
v_last: ds 32
v_orig: db 0
v_title: db 1                                   ; the start file stands on the title page
v_slot: db NOSLOT
v_kind: db 0
v_known: db 0
v_red:  db 0
v_x:    db 0
v_y:    db 0
v_lines: db 0
v_pal:  db 0
v_pats: dw 0
v_cut:  db 0
v_limit: db 0
v_rec:  ds RECMAX
v_want: dw 0
v_lo:   dw 0
v_hi:   dw 0
v_mid:  dw 0
v_at:   dw 0
v_rows: db 0
v_cols: db 0
v_group: ds 4
v_shown: ds 4
v_keys: ds 8, 0xFF
v_gp:   dw 0
v_kp:   dw 0
v_col0: db 0
v_row0: db 0
v_ncol: db 0
v_nrow: db 0
v_xr:   db 0
v_yr:   db 0
v_px:   db 0
v_py:   db 0
v_dy:   db 0
v_pat:  dw 0
v_left: db 0
v_piece: dw 0
v_spr:  db 0
v_p:    db 0
v_sol:  ds SOLW*SOLH
code_end:
        ASSERT code_end <= WB

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0                                  ; 256 entries
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
        ld b,128                                ; not-address: sprites
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the higher number in front
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "came_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "came_code.bin",code,code_end-code
        SAVEBIN "came_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

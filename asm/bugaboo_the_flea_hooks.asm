; Bugaboo the Flea (Quicksilva 1983, 48K): the flea and the dragon as hardware sprites over the bare cave; the cave's scroll moved in one
; step in the lower border. Engine nexclash/bugaboo_the_flea.py, facts games/bugaboo_the_flea.md; every game address is a SITE_* name.
; The game writes its figures straight to the screen as whole cells, only over empty cave cells. The hooks show each figure as a ready-made
; picture and walk the game's own cell loop without the screen write (same instructions, so registers, R, memory and time stay).
; The scroll routines are replaced whole: wait, start when the beam is below the cave, shift the screen, move the sprites, return at the
; original's mean time.
; Entries: free bytes of the 48K ROM (alt ROM image). The rest: a page of RAM at slot 0 with its own stack and its own copy of the
; interrupt's part of the ROM (put there by the build); interrupts stay as the game has them and lose nothing, R included.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, two pages, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
KEYS    EQU 0x02BF                              ; not-address: the ROM's KEYBOARD, called by its interrupt routine
CLS     EQU 0x0DAF                              ; not-address: the ROM's CLS
LOW_LINE EQU 176                                ; not-address: the first raster line below the cave
FRAMEL  EQU 312                                 ; not-address: raster lines a frame (50 Hz)
SHIFTL  EQU 76                                  ; not-address: lines the shift takes, about
T_LEFT  EQU 836                                 ; not-address: the original's time in lines of 224 T with the ULA's waits (181k T, 808 lines) and the callers' share, contended
T_RIGHT EQU 836                                 ; not-address: the same
T_UP    EQU 837                                 ; not-address: the same
T_DOWN  EQU 837                                 ; not-address: the same
DRAGONS EQU 12                                  ; not-address: the dragon's sprites, the first; the flea's four lie over them
FLEAS   EQU 4                                   ; not-address: the flea's sprites
ENTRY   EQU 1 + 3 * DRAGONS                     ; not-address: bytes of a picture's sprite list
        INCLUDE "lib/hlib_speed.asm"

; what R gets before the game's own cell walk runs, or before the hook's RET
D_FLEA  EQU 0x6A                                ; not-address: R register delta
D_DRAGON EQU 0x6B                               ; not-address: R register delta
D_LEFT  EQU 0x23                                ; not-address: R register delta
D_RIGHT EQU 0x23                                ; not-address: R register delta
D_UP    EQU 0x75                                ; not-address: R register delta
D_DOWN  EQU 0x18                                ; not-address: R register delta
D_ROOM  EQU 0x70                                ; not-address: R register delta
D_CLS   EQU 0x70                                ; not-address: R register delta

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
t_flea: ENTER
        call h_flea
        LEAVE
        ret
t_dragon: ENTER
        call h_dragon
        LEAVE
        ret
t_left: ENTER
        call h_left
        LEAVE
        ret
t_right: ENTER
        call h_right
        LEAVE
        ret
t_up:   ENTER
        call h_up
        LEAVE
        ret
t_down: jr c,t_dorig                            ; its SBC takes the carry: neither caller has it set
        ENTER
        call h_down
        LEAVE
        ret
t_dorig: ld hl,0x5AA0                           ; not-address: the first instruction, again
        jp SITE_LOCAL_DOWN_ORIG
t_room: ENTER
        call h_room
        LEAVE
        jp SITE_LOCAL_ROOM_GO                   ; the draw itself, unpatched: its row loop jumps into its first instructions
t_cls:  ENTER
        call h_cls
        LEAVE
        jp CLS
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
        push af                                 ; HSTACK - 4 (the entry's CALL took 2)
        push bc                                 ; - 6
        push de                                 ; - 8
        push hl                                 ; - 10
        push ix
        ENDM
        MACRO UNHOOK delta
        ld a,delta
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ENDM

; ---- the flea: its picture from HL, then the game's own walk over its four cells ------------------------------
h_flea: HOOK
        ld a,h
        cp high SITE_LOCAL_BLANK
        jr z,f_off
        ld de,SITE_LOCAL_PICS_FLEA
        and a
        sbc hl,de
        jr c,f_x
        ld a,h
        or a
        jr nz,f_x                                ; past the eight pictures
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld (v_fpic),a
        ld a,(SITE_LOCAL_VAR_FLEA_X)
        ld (v_fx),a
        ld a,(SITE_LOCAL_VAR_FLEA_Y)
        ld (v_fy),a
        ld a,1
        ld (v_fon),a
neg_flea: call show_flea
        jr f_x
f_off:   ; the blank cells: the erase. The game draws the flea again at once behind three of its four erases: the picture stays, or the
        ; beam finds none for eight lines of every pass. Only the erase of the caught flea has no draw behind it
        ld hl,(v_sp)                            ; the game's SP: the return address of the entry's caller
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_LOCAL_FLEA_CAUGHT
        and a
        sbc hl,de
        jr nz,f_x
        xor a
        ld (v_fon),a
neg_foff: call show_flea
f_x:     UNHOOK D_FLEA
        jp sk_flea

; ---- the dragon: the same. Its erase before its move (from the game's one erase) is left to the draw behind it ----
h_dragon: HOOK
        ld a,h
        cp high SITE_LOCAL_BLANK
        jr z,d_blank
        ld de,SITE_LOCAL_PICS_DRAGON
        and a
        sbc hl,de
        jr c,d_off
        ld bc,192                               ; not-address: bytes of a picture
        ld a,0xFF
d_n:     inc a
        sbc hl,bc
        jr nc,d_n
        cp 6
        jr nc,d_off
        ld (v_dpic),a
        ld a,(SITE_LOCAL_VAR_SCROLL_X)
        ld b,a
        ld a,(SITE_LOCAL_VAR_DRAGON_X)
        sub b
        ld (v_dx),a
        cp 32                                   ; not-address: a column on the screen
        jr c,d_row
        cp -5
        jr c,d_off
d_row:   ld a,(SITE_LOCAL_VAR_SCROLL_Y)
        ld b,a
        ld a,(SITE_LOCAL_VAR_DRAGON_Y)
        sub b
        ld (v_dy),a
        cp 22                                   ; not-address: a row of the cave's window
        jr c,d_on
        cp -3
        jr c,d_off
d_on:    ld a,1
        ld (v_don),a
neg_dragon: call show_dragon
        jr d_x
d_blank: ; HL = the blank cells: the erase. The one before the dragon's move is followed by its draw at once: the picture stays
        ld hl,(v_sp)                            ; the game's SP: the return address of the entry's caller
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_LOCAL_DRAGON_AFTER
        and a
        sbc hl,de
        jr z,d_x
d_off:   xor a
        ld (v_don),a
neg_doff: call show_dragon
d_x:     UNHOOK D_DRAGON
        jp sk_dragon

; ---- the cave is drawn or the screen cleared: no figure -------------------------------------------------------
h_room: HOOK
neg_room: call hide
        UNHOOK D_ROOM
        ret
h_cls:  HOOK
neg_cls: call hide
        UNHOOK D_CLS
        ret
hide:   xor a
        ld (v_fon),a
        ld (v_don),a
        ld (v_debt),a
        ld (v_debt+1),a
        call show_flea
        jp show_dragon

; ---- a figure's sprites ---------------------------------------------------------------------------------------
show_flea: ld a,(v_fon)
        ld hl,0
        or a
        jr z,.go
        ld a,(v_fpic)
        call list
        ld a,(v_fx)
        ld d,a
        ld a,(v_fy)
        ld e,a
.go:    ld bc,FLEAS * 256 + DRAGONS             ; B sprites from slot C
        ld a,0x00                               ; not-address: the flea's sixteen colours
        jr sprites
show_dragon: ld a,(v_don)
        ld hl,0
        or a
        jr z,.go
        ld a,(v_dpic)
        add a,8                                 ; not-address: behind the flea's eight
        call list
        ld a,(v_dx)
        ld d,a
        ld a,(v_dy)
        ld e,a
.go:    ld bc,DRAGONS * 256
        ld a,0x10                               ; not-address: the dragon's sixteen colours
        jr sprites
; A = picture -> HL = its sprite list
list:   ld e,a
        ld d,0
        ld hl,v_tab
        ld b,ENTRY
.m:     add hl,de
        djnz .m
        ret
; HL = list (0 = none) of the figure at cell D (column), E (row), both signed; B sprites from slot C; A = colours
sprites: ld (v_pal),a
        ld a,h
        or l
        jr z,s_n0
        ld a,d
        push de
        call cell_px
        ld (v_x),de                             ; its column in sprite dots, less the margin
        pop de
        ld a,e
        call cell_px
        ld a,e
        ld (v_y),a
        ld a,(hl)                               ; how many sprites the picture takes
        inc hl
        jr s_n
s_n0:    xor a
s_n:     ld (v_left),a
s_l:     ld a,c
        nextreg 0x34,a
        ld a,(v_left)
        or a
        jr z,s_hide
        dec a
        ld (v_left),a
        push bc
        ld c,(hl)
        inc hl
        ld b,0
        push hl
        ld hl,(v_x)
        add hl,bc
        ex de,hl                                ; DE = x
        pop hl
        ld a,e
        nextreg 0x35,a
        ld a,(v_y)
neg_y:  add a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,d
        and 1
        ld b,a
        ld a,(v_pal)
        or b
        nextreg 0x37,a
        ld a,(hl)                               ; the pattern's number
        inc hl
        srl a
        ld b,0
        rl b
        or 0xC0                                 ; on show, five bytes
        nextreg 0x38,a
        ld a,b
        rrca
        rrca                                    ; its half in bit 6
        or 0x80                                 ; four bits a dot
        nextreg 0x39,a
        pop bc
        inc c
        djnz s_l
        ret
s_hide:  nextreg 0x38,0
        inc c
        djnz s_l
        ret
; A = a signed cell -> DE = A * 8 + 31 (the sprite's place: the border is 32, the margin 1)
cell_px: ld e,a
        add a,a
        sbc a,a
        ld d,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push bc
        ld bc,31
        add hl,bc
        pop bc
        ex de,hl
        ret

; ---- the game's own cell walk, the screen write made a read (same time, same R, same flags) ---------------------
sk_flea: ld a,(SITE_LOCAL_VAR_FLEA_X)
        ld e,a
        ld a,(SITE_LOCAL_VAR_FLEA_Y)
        ld d,a
        nextreg 0x07,3                          ; two of the four cells at 28 MHz: they make up the hook's own time
        call sk_cell
        inc e
        call sk_cell
        ld a,(v_speed)
        nextreg 0x07,a
        inc d
        call sk_cell
        dec e
        call sk_cell
        ret
sk_dragon: ld a,low sk_fast1                  ; the first three cells at 28 MHz: they make up the hook's own time
        ld (sk_call + 1),a
        ld a,high sk_fast1
        ld (sk_call + 2),a
        ld c,4
        ld a,(SITE_LOCAL_VAR_DRAGON_Y)
        ld (SITE_LOCAL_VAR_CUR_ROW),a
sk_row:   ld a,(SITE_LOCAL_VAR_DRAGON_X)
        ld (SITE_LOCAL_VAR_CUR_COL),a
        ld a,(SITE_LOCAL_VAR_SCROLL_Y)
        ld d,a
        ld a,(SITE_LOCAL_VAR_CUR_ROW)
        sub d
        jp m,sk_norow
        cp 22                                   ; not-address: rows of the window
        jp p,sk_norow
        ld d,a
        ld b,6                                  ; not-address: cells of a row
sk_cl:  ld a,(SITE_LOCAL_VAR_SCROLL_X)
        ld e,a
        ld a,(SITE_LOCAL_VAR_CUR_COL)
        sub e
        jp m,sk_nocell
        cp 32                                   ; not-address: columns
        jp p,sk_nocell
        ld e,a
        push bc
sk_call: call sk_fast1
        pop bc
sk_next:  ld a,(SITE_LOCAL_VAR_CUR_COL)
        inc a
        ld (SITE_LOCAL_VAR_CUR_COL),a
        djnz sk_cl
sk_done:  ld a,(SITE_LOCAL_VAR_CUR_ROW)
        inc a
        ld (SITE_LOCAL_VAR_CUR_ROW),a
        dec c
        jr nz,sk_row
        ret
sk_nocell: push bc
        ld bc,8
        add hl,bc
        ld b,42                                 ; not-address: the game's wait
sk_w:     djnz sk_w
        pop bc
        jr sk_next
sk_norow: push bc
        ld bc,0x30                              ; not-address: a row's bytes
        add hl,bc
sk_w2:    djnz sk_w2
        pop bc
        jr sk_done
; the fetches the fast cells added are taken off R again (bit 7 kept)
sk_rback: push af
        push bc
        ld a,r
        ld b,a
        add a,111 - 1                           ; not-address: -18, the JP to here included
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret
sk_fast1: nextreg 0x07,3
        call sk_cell
        ld a,(v_speed)
        nextreg 0x07,a
        push hl
        ld hl,sk_fast2
        ld (sk_call + 1),hl
        pop hl
        jp sk_rback
sk_fast2: nextreg 0x07,3
        call sk_cell
        ld a,(v_speed)
        nextreg 0x07,a
        push hl
        ld hl,sk_fast3
        ld (sk_call + 1),hl
        pop hl
        jp sk_rback
sk_fast3: nextreg 0x07,3
        call sk_cell
        ld a,(v_speed)
        nextreg 0x07,a
        push hl
        ld hl,sk_cell
        ld (sk_call + 1),hl
        pop hl
        jp sk_rback
sk_cell: push de
        ld a,d
        and 0x18
        add a,0x40
        ld b,a
        ld a,d
        rrca
        rrca
        rrca
        and 0xE0
        add a,e
        ld e,a
        ld d,b
        ld b,8                                  ; not-address: lines
.l:     ld a,(hl)
        ld e,(hl)                               ; the game writes (DE) here: 7 T and one fetch, the same
        inc d
        inc hl
        djnz .l
        pop de
        ret

; ---- the scroll: wait, shift below the beam, move the sprites ---------------------------------------------------
        MACRO SCROLL time, shift, dx, dy
        HOOK
        ld hl,time
        call waits
        call shift
        ld a,dx
        ld c,dy
        call moved
        call timed
        ENDM
h_left: SCROLL T_LEFT, sh_left, -1, 0
        ld hl,0x0042                            ; not-address: the original's exit: A = 0, F of its last DEC A
        call exit_h
        ld hl,0x0000                            ; not-address: register BC value
        ld (HSTACK - 6),hl
        ld hl,0x5ABF                            ; not-address: DE, HL as the original leaves them
        ld (HSTACK - 8),hl
        ld hl,0x5AA0                            ; not-address: the same
        ld (HSTACK - 10),hl
        UNHOOK D_LEFT
        ret
h_right: SCROLL T_RIGHT, sh_right, 1, 0
        ld hl,0x0042                            ; not-address: registers A and F
        call exit_h
        ld hl,0x0000                            ; not-address: register BC value
        ld (HSTACK - 6),hl
        ld hl,0x5AA0                            ; not-address: register DE value
        ld (HSTACK - 8),hl
        ld hl,0x5ABF                            ; not-address: register HL value
        ld (HSTACK - 10),hl
        UNHOOK D_RIGHT
        ret
h_up:   SCROLL T_UP, sh_up, 0, -1
        ld hl,0x5AA0                            ; not-address: its three row pointers as it leaves them
        ld (SITE_LOCAL_VAR_UP_ATTR),hl
        ld hl,0x50C0                            ; not-address: a screen address the original leaves
        ld (SITE_LOCAL_VAR_UP_FROM),hl
        ld hl,0x50A0                            ; not-address: a screen address the original leaves
        ld (SITE_LOCAL_VAR_UP_TO),hl
        ld hl,0x0040                            ; not-address: registers A and F
        call exit_h
        ld hl,0x0020                            ; not-address: register BC value
        ld (HSTACK - 6),hl
        ld hl,0x50A0                            ; not-address: register DE value
        ld (HSTACK - 8),hl
        ld hl,0x50C0                            ; not-address: register HL value
        ld (HSTACK - 10),hl
        UNHOOK D_UP
        ret
h_down: SCROLL T_DOWN, sh_down, 0, 1
        ld hl,0x5800                            ; not-address: its colour row pointer as it leaves it
        ld (SITE_LOCAL_VAR_DOWN_ATTR),hl
        ld a,(HSTACK - 3)                       ; the caller's A, which stays
        ld d,a
        ld e,0                                  ; S, Z, C clear as its last SBC leaves them
        push de
        pop af
        ld hl,0x581F                            ; not-address: the last byte its last LDIR copied: F's bits 3 and 5
        ld de,v_scratch
        ld bc,1
        ldi
        push af
        pop hl
        call exit_h
        ld hl,0x0000                            ; not-address: register BC value
        ld (HSTACK - 6),hl
        ld hl,0x5840                            ; not-address: register DE value
        ld (HSTACK - 8),hl
        ld hl,0x5820                            ; not-address: register HL value
        ld (HSTACK - 10),hl
        UNHOOK D_DOWN
        ret
exit_h: ld (HSTACK - 4),hl
        ret

; A = columns, C = rows the cave went: both figures go with it
moved:  ld b,a
        ld a,(v_fx)
        add a,b
neg_fmove: ld (v_fx),a
        ld a,(v_dx)
        add a,b
neg_dmove: ld (v_dx),a
        ld a,(v_fy)
        add a,c
        ld (v_fy),a
        ld a,(v_dy)
        add a,c
        ld (v_dy),a
        call show_dragon
        jp show_flea

; DE = the raster line
raster: ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in d,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in e,(c)
        ld a,d
        and 1
        ld d,a
        ret
; HL = the routine's time in lines: wait so that the shift starts below the cave and the return is at the original's mean time
waits:  ld de,(v_debt)
        add hl,de
        ld (v_target),hl
        push hl
        call raster
        ld hl,LOW_LINE
        and a
        sbc hl,de                               ; lines to line 176
        jr nc,.p
        ld de,FRAMEL
        add hl,de
.p:     ld (v_w0),hl
        ex de,hl
        pop hl
        and a
        sbc hl,de                               ; what is left after the first line 176
        ld de,FRAMEL / 2 - SHIFTL
        add hl,de
        ld a,0xFF
        bit 7,h
        jr nz,.k
        ld de,-FRAMEL
.d:     inc a
        add hl,de
        jr c,.d
        jr .k2
.k:     xor a
.k2:    ld (v_k),a
        inc a
        ld b,a                                  ; so many times line 176
.f:     push bc
        call raster
        ld a,e
        cp LOW_LINE
        jr nz,.not
        ld a,d
        or a
        jr z,.in                                ; on it now
.not:   call raster
        ld a,d
        or a
        jr nz,.not
        ld a,e
        cp LOW_LINE
        jr nz,.not
.in:    pop bc
        dec b
        jr z,.go
        push bc
.out:   call raster
        ld a,e
        cp LOW_LINE
        jr z,.out
        pop bc
        jr .f
.go:    call raster
        ld (v_from),de
        ret
; after the shift: the debt = the target less the time taken
timed:  call raster
        ld (v_end),de
        ld hl,LOW_LINE
        ex de,hl
        and a
        sbc hl,de                               ; lines since 176
        jr nc,.p
        ld de,FRAMEL
        add hl,de
.p:     ld de,(v_w0)
        add hl,de
        ld a,(v_k)
        or a
        jr z,.s
        ld b,a
        ld de,FRAMEL
.m:     add hl,de
        djnz .m
.s:     ex de,hl
        ld hl,(v_target)
        and a
        sbc hl,de
        ld (v_debt),hl
        ret

; ---- the shifts: rows 0-21 of the cave ---------------------------------------------------------------------------
; C = row (0-21) -> DE = the address of its first line's first byte
row_at: ld a,c
        and 0x18
        or 0x40
        ld d,a
        ld a,c
        rrca
        rrca
        rrca
        and 0xE0
        ld e,a
        ret
; C = row -> DE = its colours
col_at: ld a,c
        rrca
        rrca
        rrca
        ld e,a
        and 3
        or 0x58
        ld d,a
        ld a,e
        and 0xE0
        ld e,a
        ret
        MACRO N31 op
        DUP 31
        op
        EDUP
        ENDM
sh_left:
neg_left: ld c,0
.row:   call row_at
        push bc
        ld ixl,8                                ; not-address: lines
.line:  push de
        ld h,d
        ld l,e
        inc l
        N31 ldi
        xor a
        ld (de),a
        pop de
        inc d
        dec ixl
        jr nz,.line
        pop bc                                  ; the copies counted BC down
        call col_at
        push bc
        ld h,d
        ld l,e
        inc l
        N31 ldi
        pop bc
        inc c
        ld a,c
        cp 22                                   ; not-address: rows
        jp c,.row
        ret
sh_right:
neg_right: ld c,0
.row:   call row_at
        push bc
        ld ixl,8                                ; not-address: lines
.line:  push de
        ld a,e
        or 30
        ld l,a
        ld h,d
        inc a
        ld e,a
        N31 ldd
        xor a
        ld (de),a
        pop de
        inc d
        dec ixl
        jr nz,.line
        pop bc                                  ; the copies counted BC down
        call col_at
        push bc
        ld a,e
        or 30
        ld l,a
        ld h,d
        inc a
        ld e,a
        N31 ldd
        pop bc
        inc c
        ld a,c
        cp 22                                   ; not-address: rows
        jp c,.row
        ret
sh_up:
neg_up: ld c,0
.row:   inc c
        call row_at
        push de
        call col_at
        push de
        dec c
        call col_at
        pop hl
        call copy32
        call row_at
        pop hl                                  ; HL = the row below, DE = this one
        call copy_row
        inc c
        ld a,c
        cp 21                                   ; not-address: rows moved
        jp c,.row
        ret
sh_down:
neg_down: ld c,20
.row:   call row_at
        push de
        call col_at
        push de
        inc c
        call col_at
        pop hl
        call copy32
        call row_at
        pop hl
        call copy_row
        dec c
        dec c
        jp p,.row
        ret
; 8 lines of 32 bytes from HL to DE; C kept
copy_row: ld ixl,8                              ; not-address: lines
.line:  push de
        push hl
        call copy32
        pop hl
        pop de
        inc h
        inc d
        dec ixl
        jr nz,.line
        ret
; 32 bytes from HL to DE; C kept
copy32: push bc
        DUP 32
        ldi
        EDUP
        pop bc
        ret

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_fon:  db 0
v_fpic: db 0
v_fx:   db 0
v_fy:   db 0
v_don:  db 0
v_dpic: db 0
v_dx:   db 0
v_dy:   db 0
v_pal:  db 0
v_left: db 0
v_x:    dw 0
v_y:    db 0
v_debt: dw 0
v_target: dw 0
v_w0:   dw 0
v_k:    db 0
v_from: dw 0                                    ; the line the last shift started at
v_end:  dw 0                                    ; and ended at
v_scratch: db 0
v_tab:  ds ENTRY * 14                           ; each picture's sprites (dx, dy, pattern), stored by the build
        ds 64                                   ; not-address: the stack: a hook, an interrupt in it
HSTACK:
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld b,32                                 ; not-address: the flea's sixteen, the dragon's sixteen
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld a,(patterns)                         ; all patterns, once
        ld d,a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x51,PG_PAT
        ld hl,SLOT1
.t:     ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        bit 6,h                                 ; behind slot 1: the next page
        jr z,.s
        nextreg 0x51,PG_PAT + 1
        ld hl,SLOT1
.s:     dec d
        jr nz,.t
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the cave alone: the upper 176 lines
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,175
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
patterns: db 0                                  ; how many: stored by the build
colours: ds 32                                  ; stored by the build
setup_end:

        SAVEBIN "buga_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "buga_code.bin",code,code_end-code
        SAVEBIN "buga_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

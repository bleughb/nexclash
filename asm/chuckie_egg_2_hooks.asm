; Chuckie Egg 2 (A&F, 48K game): Harry, the creatures and the falling item as hardware sprites over the game's own screen.
; Engine nexclash/chuckie_egg_2.py, facts games/chuckie_egg_2.md; every game address is a SITE_* name (docs/sites/chuckie_egg_2.json).
; The game draws straight to the screen and its hits are read from the screen's dots, so every dot stays the game's. The sprite lies
; over the figure's own dots; only the ink the draw would give the cells under a converted figure is not written (the cell keeps the
; scenery's colour). A cell whose ink would equal its paper is written as the game writes it (the game hides dots that way).
; Entries: the game's own unused memory (docs/sites local.area). The rest: a page of RAM at slot 0 with its own stack. Interrupts are
; off inside a hook (the ROM's interrupt routine stands at 0x38, under the page) and given back as they were.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
RECS    EQU 9                                   ; not-address: Harry, seven creatures, the falling item
RECLEN  EQU 26                                  ; not-address: bytes of a creature's record
HALF    EQU 64                                  ; not-address: half the pattern places
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        DEFINE HLIB_IFF_FIXED_R

; what the original's R gets from a site to where the game goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_DRAW  EQU 0x6B                                ; not-address: R
D_ERASE EQU 0x6B                                ; not-address: R
D_CLS   EQU 0x6B                                ; not-address: R
D_WIPE  EQU 0x6C                                ; not-address: R
D_WIPE2 EQU 0x6C                                ; not-address: R
D_SET   EQU 0x6B                                ; not-address: R

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:
        INCLUDE "lib/hlib_r.asm"

        MACRO HOOK
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN v_speed
        ENDM
        MACRO UNHOOK delta
        ld a,delta
        call hlib_r_set
        HLIB_SPEED_OUT v_speed
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret
        ENDM

; where the registers HOOK pushed stand, counted from the hooks' stack top
S_AF    EQU HSTACK - 4                          ; (below the call's return address)
S_BC    EQU HSTACK - 6
S_HL    EQU HSTACK - 10
S_IX    EQU HSTACK - 12

; ---- a draw's colour cells: the hook writes them (the game's loop, less the cells a sprite stands on), and takes the picture ------
h_draw: HOOK
        ld a,0xFF
        ld (v_slot),a
        inc a
        ld (v_found),a
        ld (v_vis),a
        call rec_of                             ; A = the record's number, carry: none
        jr c,d_cells
        ld (v_slot),a
        call find                               ; v_found, v_entry
d_cells: ld bc,(S_BC)
        ld a,b
        inc a
        ld e,a
        ld d,7                                  ; not-address: fetches of a cell, and of a row besides
        mul d,e
        ld d,c
        mul d,e
        ld a,e
        ld (v_more),a                           ; what the original's R gets from the loop's rows and cells
        ld hl,(S_HL)
        ld bc,(S_BC)
        ld de,32                                ; not-address: a row of cells
d_row:   push bc
        push hl
d_cell:  ld a,(hl)
        and 0xF8
        or (iy+9)                               ; not-address: a field of the record
        ld c,a
        ld a,(v_found)
        or a
        jr z,d_write
        ld a,c
        rrca
        rrca
        rrca
        xor c
        and 7
        jr z,d_write                             ; ink and paper alike: the game hides the dots there
        ld a,1
        ld (v_vis),a
neg_ink: jr d_next
d_write: ld (hl),c
d_next:  inc hl
        djnz d_cell
        ld a,c
        ld (v_last),a
        pop hl
        pop bc
        add hl,de
        dec c
        jr nz,d_row
        ld (S_HL),hl
        xor a
        ld (S_BC),a                             ; C = 0, B as it was
        ld a,(v_last)
        ld h,a
        ld l,0x42                               ; not-address: the flags of the loop's last DEC C (Z, N)
        ld (S_AF),hl
        ld a,(v_slot)
        cp 0xFF
        jp z,d_x
        ld l,a
        call state_of                           ; IX = its state
        ld a,(v_vis)
neg_hide: and a
        ld (ix+0),a
        ld a,1
neg_dirty: ld (v_dirty),a
        ld a,(v_vis)
        or a
        jr z,d_done
        ld hl,(v_entry)
        ld (ix+1),l
        ld (ix+2),h
        ld a,(iy+4)                             ; not-address: the screen place -> dots
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld (ix+3),a
        ld a,(iy+4)                             ; not-address: a field of the record
        rrca
        rrca
        and 0x38
        ld b,a
        ld a,(iy+5)                             ; not-address: a field of the record
        and 7
        or b
        ld b,a
        ld a,(iy+5)                             ; not-address: a field of the record
        add a,a
        add a,a
        add a,a
        and 0xC0
        or b
        ld (ix+4),a
        ld a,(SITE_LOCAL_VAR_PAPER)
        or (iy+9)                               ; not-address: a field of the record
        and 0x40                                ; bright
        rrca
        rrca
        rrca
        ld b,a
        ld a,(iy+9)                             ; not-address: a field of the record
        and 7
        or b
        ld (ix+5),a
d_done:  ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = who asked for the draw
        ld hl,SITE_LOCAL_RET_LIST
        and a
        sbc hl,de
neg_outside: call nz,settle                     ; outside the interrupt's list: now
neg_ix: jr d_x
        ld (S_IX),ix
d_x:    ld a,D_DRAW
        call hlib_r_set
        ld a,(v_more)
        call hlib_r_add
        HLIB_SPEED_OUT v_speed
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---- an erase: the sprite goes unless the draw of the same record follows at once ------------------------------------------------
h_erase: HOOK
        call rec_of
        jr c,e_x
        ld l,a
        call state_of
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = who asked for the erase
        ld hl,SITE_LOCAL_RET_ERASE_LIST
        call same
        jr z,e_x
        ld hl,SITE_LOCAL_RET_ERASE_ONE
        call same
        jr z,e_x
        ld hl,SITE_LOCAL_RET_ERASE_TWO
        call same
        jr z,e_x
        xor a
neg_erase: ld (ix+0),a
        inc a
        ld (v_dirty),a
        call settle
e_x:     UNHOOK D_ERASE
same:   and a
        sbc hl,de
        ret

h_cls:  HOOK
neg_cls: call hide
        UNHOOK D_CLS
h_wipe: HOOK
neg_wipe: call hide
        UNHOOK D_WIPE
h_wipe2: HOOK
neg_wipe2: call hide
        UNHOOK D_WIPE2
h_settle: HOOK
neg_settle: call settle
        UNHOOK D_SET

hide:   ld hl,state
        ld de,8
        ld b,RECS
.l:     ld (hl),0
        add hl,de
        djnz .l
        jr commit

settle: ld a,(v_dirty)
        or a
        ret z
; ---- the records on show -> the sprites, the falling item at the back, Harry in front ----------------------------------------------
commit: xor a
        ld (v_dirty),a
        ld a,3
        ld (v_try),a
c_again: ld a,RECS - 1
c_up:    ld (v_at),a
        ld l,a
        call state_of
        ld a,(ix+0)
        or a
        jr z,c_un
        ld l,(ix+1)
        ld h,(ix+2)
        push hl
        pop ix                                  ; IX = the picture's entry: cache at +5
        ld a,(ix+5)
        inc a
        jr nz,c_un
        ld a,(v_fill)
        add a,(ix+4)
        cp HALF + 1
        jr c,c_fits
        call flush
        ld hl,v_try
        dec (hl)
        jr nz,c_again
        jr c_emit
c_fits:  call upload
c_un:    ld a,(v_at)
        sub 1
        jr nc,c_up
c_emit:  nextreg 0x43,0x20                       ; the sprites' first palette
        xor a
        ld (v_n),a
        ld a,RECS - 1
c_em:    ld (v_at),a
        ld l,a
        call state_of
        ld a,(ix+0)
        or a
        call nz,one
        ld a,(v_at)
        sub 1
        jr nc,c_em
        nextreg 0x43,0x00
        ld a,(v_was)
        ld hl,v_n
        sub (hl)
        jr c,c_kept
        jr z,c_kept
        ld b,a
        ld a,(hl)
neg_off:
c_off:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz c_off
c_kept:  ld a,(v_n)
        ld (v_was),a
        ret

; IX = a record's state: its colours into its sixteen, its sprites
one:    ld a,(v_at)
        swapnib
        ld c,a                                  ; C = the palette offset
        inc a
        nextreg 0x40,a
        ld a,(ix+5)
        call colour
neg_col: nextreg 0x41,a
        ld a,c
        add a,2                                 ; not-address: the inside's entry, then the outline's (0x40 counts on)
        nextreg 0x40,a
        ld a,(SITE_LOCAL_VAR_PAPER)             ; the play area's main background
        rrca
        rrca
        rrca
        and 7
        ld b,a
        ld a,(SITE_LOCAL_VAR_PAPER)
        and 0x40                                ; bright
        rrca
        rrca
        rrca
        or b
        call colour
neg_in:  nextreg 0x41,a
neg_line: nextreg 0x41,a
        ld a,(ix+3)
        ld e,a
        ld d,0
        ld hl,32                                ; not-address: the sprites' origin
        add hl,de
        ld (v_x),hl
        ld a,(ix+4)
neg_y:  add a,32                                ; not-address: the sprites' origin
        ld (v_y),a
        ld l,(ix+1)
        ld h,(ix+2)
        push hl
        pop ix                                  ; IX = the picture's entry
        ld a,(ix+4)
        ld (v_left),a
        ld a,(ix+5)
        ld (v_place),a
        ld l,(ix+6)
        ld h,(ix+7)
        inc hl
        inc hl                                  ; HL = the pieces' places
o_piece: ld a,(v_n)
        cp 128                                  ; not-address: sprites
        ret nc
        nextreg 0x34,a
        inc a
        ld (v_n),a
        ld a,(hl)                               ; dx, signed
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        push hl
        ld hl,(v_x)
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld c,h                                  ; C = x's ninth bit
        pop hl
        ld a,(v_y)
        add a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(v_at)
        swapnib
        or c
        nextreg 0x37,a
        ld a,(v_place)
        srl a
        or 0xC0                                 ; on show, five bytes
        nextreg 0x38,a
        ld a,(v_place)
        rrca
        rrca
        and 0x40                                ; the half
        or 0x80                                 ; four bits a dot
        nextreg 0x39,a
        ld a,(v_place)
        inc a
        ld (v_place),a
        ld a,(v_left)
        dec a
        ld (v_left),a
        jr nz,o_piece
        ret

; A = colour 0-15 -> the Next's byte
colour: push hl
        ld hl,colours
        add hl,a
        ld a,(hl)
        pop hl
        ret

; the other half of the pattern memory is free: forget what is where
flush:  ld a,(v_half)
        xor HALF
        ld (v_half),a
        xor a
        ld (v_fill),a
        ld hl,t_pics + 5
        ld de,8
        ld a,(v_count)
        ld b,a
.f:     ld (hl),0xFF
        add hl,de
        djnz .f
        ret

; IX = a picture's entry: its patterns go to the next places
upload: ld a,(v_fill)
        ld hl,v_half
        add a,(hl)
        ld (ix+5),a
        ld c,a                                  ; C = the place
        ld a,(v_fill)
        add a,(ix+4)
        ld (v_fill),a
        ld l,(ix+6)
        ld h,(ix+7)
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = its first pattern in the pages
        ld b,(ix+4)
.l:     push bc
        ld a,c
        rrca                                    ; the pattern's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        and 0x3F
        ld h,a
        xor a
        srl h
        rra
        ld l,a
        ld a,h
        or high SLOT1
        ld h,a
        ld a,e
        rlca
        rlca
        and 3
        sla d
        sla d
        or d
        srl d
        srl d
        add a,PG_PAT
        nextreg 0x51,a
        ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        inc de
        pop bc
        inc c
        djnz .l
        nextreg 0x51,0xFF
        ret

; -> A = the number of the record at IY (0 Harry, 1-8 from the creatures' first), carry: none of these
rec_of: push hl
        push de
        push bc
        push iy
        pop de
        ld hl,SITE_LOCAL_REC_HARRY
        and a
        sbc hl,de
        jr z,.harry
        ld hl,SITE_LOCAL_REC_FIRST
        ld bc,RECLEN
        ld a,1
.l:     push hl
        and a
        sbc hl,de
        pop hl
        jr z,.got
        add hl,bc
        inc a
        cp RECS
        jr c,.l
        scf
        jr .x
.harry: xor a
.got:   and a
.x:     pop bc
        pop de
        pop hl
        ret
; L = a record's number -> IX = its state
state_of: push de
        ld e,l
        ld d,8
        mul d,e
        ld ix,state
        add ix,de
        pop de
        ret

; the record's picture in the table -> v_entry, v_found; a size other than the listed one is not that picture
find:   ld e,(iy+0)                             ; not-address: a field of the record
        ld d,(iy+1)                             ; not-address: DE = the picture
        ld b,0                                  ; lowest
        ld a,(v_count)
        ld c,a                                  ; one past the highest
.l:     ld a,b
        cp c
        ret nc
        add a,c
        rra
        ld (v_mid),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        push bc
        ld bc,t_pics
        add hl,bc
        pop bc
        ld a,(hl)
        inc hl
        sub e
        ld a,(hl)
        sbc a,d
        jr c,.above
        dec hl
        ld a,(hl)
        cp e
        jr nz,.below
        inc hl
        ld a,(hl)
        cp d
        jr nz,.below
        inc hl
        ld a,(hl)
        cp (iy+7)                               ; not-address: width
        ret nz
        inc hl
        ld a,(hl)
        cp (iy+6)                               ; not-address: rows
        ret nz
        ld bc,-3
        add hl,bc
        ld (v_entry),hl
        ld a,1
        ld (v_found),a
        ret
.above: ld a,(v_mid)
        inc a
        ld b,a
        jr .l
.below: ld a,(v_mid)
        ld c,a
        jr .l

v_speed: db 0
v_more: db 0
v_found: db 0
v_vis:  db 0
v_slot: db 0
v_entry: dw 0
v_mid:  db 0
v_last: db 0
v_dirty: db 0
v_try:  db 0
v_at:   db 0
v_n:    db 0
v_was:  db 0
v_fill: db 0
v_half: db 0
v_place: db 0
v_left: db 0
v_x:    dw 0
v_y:    db 0
v_count: db 0                                   ; pictures: stored by the build
colours: db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; not-address: the computer's colours
         db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF      ; not-address: the bright ones
state:  ds 8 * RECS                             ; on show, picture's entry, x, y, colour
        ds 80                                   ; not-address: the stack
HSTACK:
t_pics:                                         ; the pictures, stored by the build: picture, width, rows, pieces, place, list
code_end:

; =============================== entries, in the game's unused memory ===============================
HLIB_V_R EQU v_r
        ORG SITE_LOCAL_AREA
; the way in, shared: R kept, interrupts off, the page in, the hooks' own stack. The caller's registers are untouched.
; R: interrupts off: the game calls every draw and erase between DI and HALT; where its title clears the screen with them on, one could only come in the three fetches before the DI
enter:  HLIB_R_IN
        push af
        HLIB_IFF_DI
        jp pe,.on
        ld a,0                                  ; NOP
        jp .st
.on:    ld a,0xFB                               ; not-address: EI
        nop
.st:    ld (v_ei),a
        pop af
        nextreg 0x50,PG_HOOK
        ld (v_hl),hl
        pop hl                                  ; back into the entry
        ld (v_sp),sp
        ld sp,HSTACK
        push hl
        ld hl,(v_hl)
        ret
leave:  ld (v_hl),hl
        pop hl
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        push hl
        ld hl,(v_hl)
        ret
t_draw: call enter
        call h_draw
        call leave
        jp out
t_erase: call enter
        call h_erase
        call leave
        call out
        ld l,(iy+0x0E)                          ; not-address: a field of the record
        ret
t_cls:  call enter
        call h_cls
        call leave
        call out
        ld hl,SITE_LOCAL_PIXELS
        ret
t_wipe: call enter
        call h_wipe
        call leave
        call out
        jp SITE_LOCAL_WIPE_ENTRY
t_wipe2: call enter
        call h_wipe2
        call leave
        call out
        jp SITE_LOCAL_WIPE2_ENTRY
t_settle: call enter
        call h_settle
        call leave
        call out
        jp z,t_done                             ; two fetches either way
        jp SITE_LOCAL_DRAW_ENTRY
t_done: ret
out:
v_ei:   nop                                     ; EI when interrupts were on
        ret
v_r:    ds 3
v_sp:   dw 0
v_hl:   dw 0
area_end:
        ASSERT area_end <= SITE_LOCAL_AREA + 0x140   ; not-address: the loader's tail comes later in the same unused memory

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        ld c,0
.f:     ld a,c
        nextreg 0x40,a
        ld hl,entries
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        ld a,c
        add a,16
        ld c,a
        cp 16 * RECS
        jr c,.f
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
entries: ds 16                                  ; stored by the build
setup_end:

        SAVEBIN "chk2_area.bin",SITE_LOCAL_AREA,area_end-SITE_LOCAL_AREA
        SAVEBIN "chk2_code.bin",code,code_end-code
        SAVEBIN "chk2_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

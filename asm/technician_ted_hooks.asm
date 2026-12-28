; Technician Ted (Hewson 1984, 48K): Ted, the objects of every room and the title figure as hardware sprites over the bare scenery.
; Engine nexclash/technician_ted.py, facts games/technician_ted.md; every game address is a SITE_* name (docs/sites/technician_ted.json).
; The game ORs its figures into a work buffer, finds its hits there, and copies the changed rows to the screen; a clean copy of the
; room puts the buffer right again. Here the same copy takes the clean rows and the clean colours (two operands), so the screen shows
; the scenery alone, and the hooks show each figure as ready-made pictures: a room's pictures all go into the pattern memory when the
; room is set up, a plot adds its sprites to a list, and the list goes on show where the copy to the screen begins. The work buffer,
; the game's hits and its time stay the original's. The moving cells (belts) are drawn into the work buffer alone: t_ext copies them into the clean copy.
; Entries: free bytes of the 48K ROM (alt ROM image). The rest: a page of RAM at slot 0 with its own stack and its own copy of the
; interrupt's part of the ROM (put there by the build); interrupts stay as the game has them and lose nothing, R included.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_ROOM EQU 27                                  ; not-address: the rooms' lists, at slot 1
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
ROOMS   EQU 50                                  ; not-address: the rooms with a list: 0-48 and the title room with the prize
TITLE   EQU 48                                  ; not-address: the title room
PRIZE   EQU 49                                  ; not-address: its list with the prize
PLAYERS EQU 16                                  ; not-address: Ted's pictures, first in the table
RECLEN  EQU 33                                  ; not-address: bytes of an object's record
KEYS    EQU 0x02BF                              ; not-address: the ROM's KEYBOARD, called by its interrupt routine
MOST    EQU 64                                  ; not-address: sprites a list holds
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_ROOM  EQU 0x6F                                ; not-address: R
D_EXT   EQU 0x6F                                ; not-address: R
D_SHOW  EQU 0x6F                                ; not-address: R
D_HIDE  EQU 0x6F                                ; not-address: R
D_PLOT  EQU 0x70                                ; not-address: R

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
t_room: ENTER
        call h_room
        LEAVE
        ld hl,(SITE_LOCAL_VAR_ROOM)
        ret
t_ext:  ENTER
        call h_ext
        LEAVE
        ld a,(SITE_LOCAL_VAR_FROZEN)
        ret
t_show: ENTER
        call h_show
        LEAVE
        ld (SITE_LOCAL_VAR_COPY_OFFSET),a
        ret
t_hide: ENTER
        call h_hide
        LEAVE
        ld (SITE_LOCAL_VAR_BORDER),a
        ret
t_object: ENTER
        call h_object
        LEAVE
        jp SITE_PLOTTER_ENTRY
t_player: ENTER
        call h_player
        LEAVE
        jp SITE_PLOTTER_ENTRY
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
        ret
        ENDM

; ---- the title page: no figure ----------------------------------------------------------------------------
h_hide: HOOK
neg_title: call none
        UNHOOK D_HIDE
none:   xor a
        ld (v_n),a
        jp show

; ---- a room is set up: sprites off, its colours and pictures ------------------------------------------------
h_room: HOOK
neg_room: call none
        ld a,(SITE_LOCAL_VAR_ROOM)
        cp TITLE
        jr nz,.r
        ld a,(SITE_LOCAL_PICS_TITLE)            ; the figure's first line; the prize has an empty one
        or a
        ld a,TITLE
        jr nz,.r
        ld a,PRIZE
.r:     cp ROOMS
        jr c,.ok
        xor a
        ld (v_tab + 5 * PLAYERS + 1),a          ; no such room: no list
        jr .x
.ok:    nextreg 0x51,PG_ROOM
        ld l,a
        ld h,high SLOT1
        ld a,(hl)
        ld e,a
        ld a,l
        add a,ROOMS
        ld l,a
        ld d,(hl)                               ; DE = the room's list: 6 x 3 colours, then the pictures
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld c,0
.p:     ld a,c
        inc a                                   ; entries 1-3 of a figure's sixteen: body, inside, outline
        nextreg 0x40,a
        ld b,3
.c:     ld a,(de)
        inc de
        nextreg 0x41,a
        djnz .c
        ld a,c
        add a,16
        ld c,a
        cp 96                                   ; not-address: six figures of sixteen entries
        jr c,.p
        nextreg 0x43,0x00
        ld ix,v_tab + 5 * PLAYERS
        ld a,(v_first)
        ld c,a                                  ; C = the pattern place
.f:     nextreg 0x51,PG_ROOM
        ld a,(de)
        ld (ix+0),a
        inc de
        ld a,(de)
        ld (ix+1),a
        inc de
        or a
        jr z,.x
        ld a,(de)
        ld (ix+2),a
        ld l,a
        inc de
        ld a,(de)
        inc de
        ld b,a
        and 0x7F
        ld (ix+3),a
        ld h,a                                  ; HL = the picture's own list
        bit 7,b                                 ; the same patterns as the picture before
        jr z,.new
        ld a,(ix-1)
        ld (ix+4),a
        jr .n
.new:   ld (ix+4),c
        push de
        call upload
        pop de
.n:     push bc
        ld bc,5
        add ix,bc
        pop bc
        jr .f
.x:     nextreg 0x51,0xFF
        UNHOOK D_ROOM

; HL = a picture's list (first pattern, number of patterns, places), C = the pattern place: its patterns go there; C moves on
upload: ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = its first pattern in the pages
        inc hl
        ld b,(hl)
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
        bit 0,d
        jr z,.low
        add a,4
.low:   add a,PG_PAT
        nextreg 0x51,a
        ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        inc de
        pop bc
        inc c
        djnz .l
        ret

; ---- the belts stand in the work buffer, no figure yet: into the clean copy too --------------------------------
h_ext:  HOOK
        xor a
        ld (v_n),a                              ; a new list
        ld hl,SITE_LOCAL_EXTRAS
        call ext_set
        call ext_set
        UNHOOK D_EXT
ext_set:   ld a,(hl)
        inc hl
        or a
        ret z
        ld b,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the first cell's place in the work buffer
        inc hl
        push hl
ext_cell:  push bc
        push de
        ld h,d
        ld l,e
        ld a,d
        add a,high (SITE_LOCAL_BUFFER_CLEAN - SITE_BUFFER_BASE)
        ld d,a
        ld b,8                                  ; not-address: lines
ext_l:     ld a,(hl)
neg_ext: ld (de),a
        inc h
        inc d
        djnz ext_l
        pop de
        push de
        ld a,d
        rrca
        rrca
        rrca
        and 1
        add a,high SITE_LOCAL_ATTRS_WORK
        ld h,a
        add a,high (SITE_LOCAL_ATTRS_CLEAN - SITE_LOCAL_ATTRS_WORK)
        ld d,a
        ld a,(hl)
neg_exc: ld (de),a
        pop de
        pop bc
        inc e
        djnz ext_cell
        pop hl
        jr ext_set

; ---- a plot: its picture's sprites join the list ---------------------------------------------------------------
h_player: HOOK
        ld ix,v_tab
        xor a                                   ; Ted's colours are the first sixteen
        jr plot
h_object: HOOK
        ld a,(ix+9)                             ; its colour byte: ink and paper alike = the game hides it (the end: the bell
        rrca                                    ; still to come, the note Ted has taken)
        rrca
        rrca
        xor (ix+9)
        and 7
neg_dark: jp z,plot_x
        push ix
        pop bc
        ld a,c                                  ; the record's number, from its place
        sub low SITE_LOCAL_OBJECTS
        ld c,0x10                               ; not-address: the first object's colours
.d:     sub RECLEN
        jr c,.i
        ld b,a
        ld a,c
        add a,0x10                              ; not-address: the next sixteen
        ld c,a
        ld a,b
        jr .d
.i:     ld a,c
        ld ix,v_tab + 5 * PLAYERS
plot:   ld (v_pal),a
        ld bc,5
.s:     ld a,(ix+1)
        or a
        jp z,plot_x                                 ; no such picture
        cp d
        jr nz,.n
        ld a,(ix+0)
        cp e
        jr z,.hit
.n:     add ix,bc
        jr .s
.hit:   ld a,l                                  ; the place in the buffer -> dots
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld c,a                                  ; C = x of its byte
        ld a,h
        and 7
        ld b,a
        ld a,l
        rrca
        rrca
        and 0x38
        or b
        ld b,a
        ld a,h
        rlca
        rlca
        rlca
        and 0x40                                ; the second 64 lines
        or b
        add a,32
        ld b,a                                  ; B = y as a sprite's
        ld l,(ix+2)
        ld h,(ix+3)
        ld d,(ix+4)                             ; D = the picture's first pattern place
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld (v_left),a
        ld a,(v_n)
        cp MOST - 6
        jr nc,plot_x
        push hl
        ld e,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld a,e
        ld e,d
        ld d,0
        push de
        ld e,a
        ld d,0
        add hl,de
        ld de,v_list
        add hl,de
        ex de,hl                                ; DE = the list's end
        pop hl
        ld a,l
        pop hl
        ld (v_slot),a
plot_l:     ld a,(hl)                               ; the sprite's place in the picture: x + 32
        inc hl
        push bc
        ld b,0
        add a,c
        jr nc,.nc
        inc b
.nc:    ld (de),a
        inc de
        ld a,(v_pal)
        or b
        ld (v_x8),a
        pop bc
        ld a,(hl)
        inc hl
neg_y:  add a,b
        ld (de),a
        inc de
        ld a,(v_x8)
        ld (de),a
        inc de
        ld a,(v_slot)
        srl a
        ld (v_x8),a                             ; the pattern's number
        ld a,0
        rra
        rrca
        or 0x80                                 ; four bits a dot, the half
        push af
        ld a,(v_x8)
        or 0xC0                                 ; on show, five bytes
        ld (de),a
        inc de
        pop af
        ld (de),a
        inc de
        ld a,(v_slot)
        inc a
        ld (v_slot),a
        ld a,(v_n)
        inc a
        ld (v_n),a
        ld a,(v_left)
        dec a
        ld (v_left),a
        jr nz,plot_l
plot_x:     UNHOOK D_PLOT

; ---- the update's rows go to the screen now: the list goes on show ------------------------------------------------
h_show: HOOK
        call show
        UNHOOK D_SHOW
show:   ld a,(v_n)
        ld b,a
        ld c,0
        or a
        jr z,sh_off
        ld hl,v_list
neg_show:
sh_l:     ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push af
        ld a,d
        nextreg 0x39,a
        pop af
        nextreg 0x38,a
        inc c
        djnz sh_l
sh_off:   ld a,(v_was)                            ; the sprites the pass before had more
        sub c
        jr c,sh_done
        jr z,sh_done
        ld b,a
        ld a,c
neg_off:
sh_h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz sh_h
sh_done:  ld a,c
        ld (v_was),a
        ret

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_first: db 0                                   ; the first pattern place behind Ted's: stored by the build
v_pal:  db 0
v_left: db 0
v_slot: db 0
v_x8:   db 0
v_n:    db 0
v_was:  db 0
v_list: ds 5 * MOST
v_tab:  ds 5 * PLAYERS + 5 * 33                 ; picture, its list, its first pattern place; Ted's stored by the build
        ds 64                                   ; not-address: the stack: a hook, an interrupt in it
HSTACK:
t_pics:                                         ; the pictures' lists, stored by the build
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        ld c,0
.f:     ld a,c
        nextreg 0x40,a
        ld hl,colours
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        ld a,c
        add a,16
        ld c,a
        jr nz,.f
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld a,(players)                          ; Ted's patterns stay in the first places
        ld d,a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x51,PG_PAT
        ld hl,SLOT1
.t:     ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        dec d
        jr nz,.t
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the play area alone: the upper 128 lines
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
players: db 0                                   ; how many: stored by the build
colours: ds 16                                  ; stored by the build
setup_end:

        SAVEBIN "ted_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "ted_code.bin",code,code_end-code
        SAVEBIN "ted_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

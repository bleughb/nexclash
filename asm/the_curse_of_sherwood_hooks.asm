; The Curse of Sherwood (Mastertronic 1987, 48K): the player, the creatures, the arrows, the things to pick up and the doorway as
; hardware sprites over the bare scenery. Engine nexclash/the_curse_of_sherwood.py, facts games/the_curse_of_sherwood.md; every game
; address is a SITE_* name (docs/sites/the_curse_of_sherwood.json).
; The game draws every figure into a back buffer and copies the buffer to the screen. Here the plots are returned from at once (all
; other code of a draw runs), each draw is noted, and the copy of the buffer brings the sprites of the noted figures with it: the
; patterns go into the half of the pattern memory that is not shown before the copy, the attributes are written once behind the
; copy's line 44 at a moment when the beam is not in the play area. The time the plots no longer take is given back after the copy.
; The hooks stand in a RAM page at slot 0 with their own stack and their own copy of the interrupt's part of the ROM; the ROM
; itself is left byte for byte (the game's random numbers read it): the entries are 128 bytes of RAM the game never touches.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_LOOK EQU 27                                  ; not-address: picture address -> picture number, at slot 1
PG_DESC EQU 28                                  ; not-address: the pictures' lists and the player's dots, at slot 1
PG_PAT  EQU 29                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
KEYS    EQU 0x02BF                              ; not-address: the ROM's KEYBOARD, called by its interrupt routine
MOST    EQU 16                                  ; not-address: figures a list holds
SPRITES EQU 64                                  ; not-address: sprites a list holds
BASE    EQU 0x7A00                              ; not-address: the lowest picture address, lookup's base
MIRROR  EQU 3840                                ; not-address: the lookup's second half
DESCLEN EQU 32                                  ; not-address: bytes of a picture's list
PLDOTS  EQU SLOT1 + 0x1600                      ; not-address: the player's dots, 192 bytes a picture
DOORID  EQU 0                                   ; not-address: the doorway's picture number
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_PLAYER EQU 108                                  ; not-address: R
D_REC    EQU 108                                  ; not-address: R
D_ARROW  EQU 123                                  ; not-address: R
D_DOOR   EQU 107                                  ; not-address: R
D_HIDE   EQU 108                                  ; not-address: R
D_UNHIDE EQU 108                                  ; not-address: R
D_CLR    EQU 107                                  ; not-address: R
D_COPY   EQU 51                                  ; not-address: R

; =============================== the entries, in the game's unused RAM ===============================
        ORG SITE_LOCAL_STUBS
stubs:
sw:     nextreg 0x50,PG_HOOK
        ret
back:   nextreg 0x50,0xFF
        ret
        MACRO ENTRY handler
        call sw
        call handler
        call back
        ENDM
t_player: ENTRY h_player
        jp SITE_LOCAL_PLAYER_CALLED
t_rec:  ENTRY h_rec
        jp SITE_LOCAL_SAVE_UNDER
t_arrow: call SITE_LOCAL_ARROW_CALLED
        ENTRY h_arrow
        ret
t_door: ENTRY h_door
        ld (SITE_LOCAL_DOOR_PATCH),a
        ret
t_copy: call sw
        jp h_copy
t_hide: ENTRY h_hide
        jp SITE_LOCAL_INK_FILL
t_unhide: ENTRY h_unhide
        jp SITE_LOCAL_INK_FILL
t_clr_a: ENTRY h_clr
        ld hl,0x4000                            ; not-address: the screen
        jp SITE_LOCAL_CLEAR_A + 3
t_clr_b: ENTRY h_clr
        ld hl,0x4000                            ; not-address: the screen
        jp SITE_LOCAL_CLEAR_B + 3
stubs_end:
        ASSERT stubs_end - stubs <= 128         ; not-address: the unused bytes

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

        MACRO SAVE
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO REST
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM
; a hook on its own stack: registers and R as they came, 28 MHz inside
        MACRO HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        SAVE
        ENDM
        MACRO UNHOOK delta
        ld a,delta
        call hlib_r_set
        REST
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ld sp,(v_sp)
        ret
        ENDM

; ---- sprites off and on -----------------------------------------------------------------------------------
h_hide: HOOK
neg_msg: nextreg 0x15,0x00
        UNHOOK D_HIDE
h_unhide: HOOK
        nextreg 0x15,0x01
        UNHOOK D_UNHIDE
h_clr:  HOOK
neg_clr: nextreg 0x15,0x00
        xor a
        ld (v_n),a
        UNHOOK D_CLR

; ---- a draw is noted --------------------------------------------------------------------------------------
; a figure in the list: picture, x (2), y, palette, composed?, sunk, vanishing
h_player: HOOK
        xor a
        ld (v_mirr),a
        ld a,(ix+2)
        cp 32                                   ; not-address: lines of a figure
        jr c,.y
        and 0xFC
.y:     add a,16
        ld (v_y),a
        call x_fine
        ld a,(SITE_LOCAL_SINK)
        ld (v_sink),a
        ld c,a
        ld a,(SITE_LOCAL_VANISH)
        ld (v_van),a
        or c
        jr z,.r
        ld a,32                                 ; not-address: put together, all its lines
.r:     ld c,a
        ld a,(ix+2)                             ; cut at the bottom inside a row of four: the window cannot cut there
        cp 0x90                                 ; not-address: lines
        jr c,.cut
        and 3
        jr z,.cut
        ld c,(ix+12)
.cut:   ld a,c
        ld (v_mode),a
        ld a,(ix+12)
        call twice_plot
        xor a
        ld (v_pal),a
        ld hl,(SITE_LOCAL_PICTURE_INK)
neg_player: call note
        UNHOOK D_PLAYER

h_rec:  HOOK
        xor a
        ld (v_mode),a
        ld (v_mirr),a
        ld a,(ix+0)
        cp 0x20                                 ; not-address: record types: creatures, small ones, things
        jp nc,.item
        cp 16                                   ; not-address: the small ones
        jp nc,.small
        ld a,(ix+2)
        and 0xFC
        add a,16
        ld (v_y),a
        call x_fine
        bit 0,(ix+1)
        jr z,.full
        ld a,(ix+12)
        call twice_plot
        jr .c
.full:  ld hl,479                               ; not-address: two plots of 32 lines, in 26 T
        call owe
.c:     ld a,(ix+8)
        or a
        jp nz,.dead
        ld a,(ix+0)
        dec a
        call pal
        bit 7,(ix+14)
        jr z,.plain
        ld a,1                                  ; the mirrored set: the picture's number stands in the lookup's second half
        ld (v_mirr),a
        ld hl,SITE_LOCAL_PICS_CREATURES
        ld de,0x180
        ld b,(ix+0)
.t:     add hl,de
        djnz .t
        ld e,0x60
        ld d,0
        ld a,(ix+13)
        or a
        jp z,.go
        ld b,a
.f:     add hl,de
        djnz .f
        jp .go
.dead:  ld a,14                                 ; not-address: the effects' colours
        call pal
.plain: ld hl,(SITE_LOCAL_PICTURE_INK)
        jp .go
.small: ld a,(ix+2)
        and 0xFC
        add a,24
        ld (v_y),a
        call x_fine
        ld hl,240                               ; not-address: two plots of 16 lines, in 26 T
        call owe
        ld a,(ix+8)
        or a
        jp nz,.dead
        ld a,11                                 ; not-address: the small ones' colours
        call pal
        bit 7,(ix+14)
        jr nz,.plain
        ld a,1
        ld (v_mirr),a
        ld a,(ix+0)
        sub 16
        ld hl,SITE_LOCAL_PICS_SMALL
        ld de,0x80
        or a
        jr z,.s
        ld b,a
.s1:    add hl,de
        djnz .s1
.s:     ld e,32                                 ; not-address: bytes of a small picture
        ld d,0
        ld a,(ix+13)
        or a
        jp z,.go
        ld b,a
        jr .f
.item:  ld a,(ix+2)
        and 0xFC
        add a,36
        ld (v_y),a
        call x_byte
        ld hl,69                                ; not-address: one plot of 12 lines, in 26 T
        call owe
        ld a,12                                 ; not-address: the things' colours
        call pal
        ld hl,(SITE_LOCAL_PICTURE_DRAWN)
.go:
neg_rec: call note
        ld a,D_REC                              ; UNHOOK, with the planted fault's place behind the registers
        call hlib_r_set
        REST
neg_ix: ds 4                                    ; not-address: four NOPs (a broken build loses IX here)
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ld sp,(v_sp)
        ret

h_arrow: HOOK
        xor a
        ld (v_mode),a
        ld (v_mirr),a
        ld a,(ix+2)
        and 0xFC
        add a,24
        ld (v_y),a
        call x_byte
        ld hl,128                               ; not-address: two plots of 8 lines, in 26 T (measured)
        call owe
        ld a,13                                 ; not-address: the arrows' colours
        call pal
        ld hl,(SITE_LOCAL_PICTURE_DRAWN)
        ld de,-16
        add hl,de
neg_arrow: call note
        UNHOOK D_ARROW

h_door: HOOK
        xor a
        ld (v_mode),a
        ld a,152                                ; not-address: the doorway's line
        ld (v_y),a
        ld hl,112                               ; not-address: the doorway's column
        ld (v_x),hl
        ld hl,600                               ; not-address: its plots, in 26 T (measured)
        call owe
        ld a,15                                 ; not-address: the doorway's colours
        call pal
        ld a,(v_doorink)                        ; the doorway takes the room's ink (switched off by the paint file)
        or a
        jr z,.n
        ld a,(SITE_LOCAL_DOOR_CELL)
        and 7
        ld e,a
        ld d,0
        ld hl,t_ink
        add hl,de
        nextreg 0x43,0x20
        nextreg 0x40,241                        ; not-address: sprite palette entry, block 15 body
        ld a,(hl)
        nextreg 0x41,a
        nextreg 0x43,0x00
.n:     ld a,DOORID
neg_door: call add_figure
        UNHOOK D_DOOR

pal:    add a,a
        add a,a
        add a,a
        add a,a
        ld (v_pal),a
        ret
; v_x = (ix+1 - 128) * 4: a figure to the half byte
x_fine: ld l,(ix+1)
        ld h,0
        ld de,-128
        add hl,de
        add hl,hl
        add hl,hl
        ld (v_x),hl
        ret
; v_x = ((ix+1 >> 1) - 64) * 8: whole bytes
x_byte: ld a,(ix+1)
        srl a
        ld l,a
        ld h,0
        ld de,-64
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_x),hl
        ret
; A = lines: two plots of them in 26 T, and what a player pass measured besides: lines * 46 / 2
twice_plot: ld e,a
        ld d,46                                 ; not-address: measured
        mul d,e
        srl d
        rr e
        ex de,hl
; HL = time the original takes that the build does not, in 26 T
owe:    ld de,(v_owed)
        add hl,de
        ld (v_owed),hl
        ret
; HL = a picture's address: its number from the lookup, then into the list
note:   ld de,-BASE
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,(v_mirr)
        or a
        jr z,.a
        ld de,MIRROR
        add hl,de
.a:     ld de,SLOT1
        add hl,de
        nextreg 0x51,PG_LOOK
        ld a,(hl)
        nextreg 0x51,0xFF
        cp 0xFF                                 ; not-address: no such picture
        ret z
add_figure: ld c,a
        ld a,(v_n)
        cp MOST
        ret nc
        inc a
        ld (v_n),a
        dec a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,v_figs
        add hl,de
        ld (hl),c
        inc hl
        ex de,hl
        ld hl,v_x
        ld bc,7
        ldir
        ret

; ---- the copy of the back buffer to the screen: the sprites go with it --------------------------------------
        MACRO LINE                              ; one line of the game's own copy
        push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(SITE_LOCAL_COPY_PLACE)
        ld bc,0x20                              ; not-address: bytes a line
        ldir
        ld (SITE_LOCAL_COPY_PLACE),hl
        pop hl
        pop bc
        ENDM
h_copy: ld (v_sp),sp
        ld sp,HSTACK
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        SAVE
        call build
        ld a,1
        ld (v_pend),a
        ld bc,0x243B                            ; not-address: the raster's low byte selected for the looks in the copy
        ld a,0x1F
        out (c),a
        REST
        HLIB_SPEED_OUT v_speed
        ld hl,SITE_LOCAL_LINE_TABLE             ; the game's own copy, instruction for instruction
        ld de,SITE_LOCAL_BUFFER
        ld (SITE_LOCAL_COPY_PLACE),de
        ld b,44                                 ; not-address: the lines before the first look
cp_a:   LINE
        djnz cp_a
        ld b,100                                ; not-address: the rest of the 144
cp_p:   LINE
        push af                                 ; is the raster outside the play area? (its low byte: 192-255, 0-40, 256-296)
        ld a,0x25                               ; not-address: port 0x253B, the raster's register selected above
        in a,(0x3B)                             ; not-address: port
        cp 192                                  ; not-address: the first line under the play area
        jr nc,cp_hit
v_latest EQU $ + 1
        cp 41                                   ; not-address: the latest line for the write (measured)
        jr c,cp_hit
        pop af
        djnz cp_p
        jr cp_end
cp_hit: call poll
        pop af
        djnz cp_c                               ; (DJNZ leaves the flags as the line's copy left them)
        jr cp_end
cp_c:   LINE
        djnz cp_c
cp_end:
        HLIB_SPEED_IN v_speed
        SAVE
        ld a,(v_pend)
        or a
        call nz,show                            ; never, on the machine: no moment came
        call pay
        ld a,D_COPY
        call hlib_r_set
        REST
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ld sp,(v_sp)
        jp back

; the moment has come: the sprites go on show; B = the copy's lines still to come
poll:   push bc
        push de
        push hl
        ld a,100                                ; not-address: lines looked at, 3 units of 26 T each
        sub b
        ld e,a
        ld d,3                                  ; not-address: units
        mul d,e
        ld hl,(v_cost)
        add hl,de
        ld (v_cost),hl
        nextreg 0x07,3
        call show
        ld a,(v_speed)
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        ret

; what the beam moment brings: every sprite of the new list, the places behind it emptied
show:   xor a
        ld (v_pend),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,v_attr
        ld a,(v_count)
        ld e,a
        or a
        jr z,sh_z
        ld d,a
        ld bc,0x0057                            ; not-address: the sprite attribute port
neg_show:
.l:     DUP 5
        outinb
        EDUP
        dec d
        jr nz,.l
sh_z:   ld a,(v_was)
        sub e
        jr c,sh_d
        jr z,sh_d
        ld d,a
        ld bc,0x0057                            ; not-address: the sprite attribute port
        xor a
neg_off:
.o:     DUP 4
        out (c),a
        EDUP
        dec d
        jr nz,.o
sh_d:   ld a,e
        ld (v_was),a
        nextreg 0x15,0x01
        ret

; the time still owed, less what the hooks took, at the game's own speed (26 T a turn)
pay:    ld hl,(v_cost)
        ld de,(v_owed)
        ex de,hl
        or a
        sbc hl,de                               ; owed - cost (signed)
        ld bc,0
        ld (v_cost),bc
        bit 7,h
        jr nz,pay_keep
        ld (v_owed),bc
        ld a,h
        or l
        ret z
        ld b,h
        ld c,l
        ld a,(v_speed)
        nextreg 0x07,a
neg_pay:
pay_l:  dec bc
        ld a,b
        or c
        jr nz,pay_l
        nextreg 0x07,3
        ret
pay_keep: ld (v_owed),hl
        ret

; ---- the new list's patterns and attributes ----------------------------------------------------------------
build:  ld a,(v_bank)
        xor 64                                  ; not-address: the other half of the pattern places
neg_bank: ld (v_bank),a
        ld (v_slot),a
        xor a
        ld (v_count),a
        ld hl,(c_base)
        call cost
        ld a,(v_n)
        or a
        ret z
        ld b,a
        ld hl,v_figs
.f:     push bc
        ld a,(hl)
        inc hl
        ld (v_pic),a
        ld de,v_x
        ld bc,7
        ldir
        push hl
        call figure
        pop hl
        pop bc
        djnz .f
        xor a
        ld (v_n),a
        ret
cost:   ld de,(v_cost)
        add hl,de
        ld (v_cost),hl
        ret
; one figure: its picture's list, then its sprites
figure: ld hl,(c_figure)
        call cost
        ld a,(v_pic)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,SLOT1
        add hl,de
        nextreg 0x51,PG_DESC
        ld de,v_desc
        ld bc,DESCLEN
        ldir
        ld a,(v_mode)
        or a
neg_mode: jp nz,composed
        ld a,(v_desc)                           ; how many sprites
        or a
        jr z,.x
        ld b,a
        ld ix,v_desc + 2
.s:     push bc
        ld e,(ix+2)
        ld d,(ix+3)                             ; DE = the pattern
        ld a,(v_slot)
        call place
        call sprite
        ld bc,4
        add ix,bc
        pop bc
        djnz .s
.x:     nextreg 0x51,0xFF
        ret
; A = the pattern place, DE = the pattern: uploaded unless it is there
place:  ld l,a
        ld h,0
        add hl,hl
        ld bc,v_tags
        add hl,bc
        ld a,(hl)
        cp e
        jr nz,.up
        inc hl
        ld a,(hl)
        cp d
        ret z
        dec hl
.up:    ld (hl),e
        inc hl
        ld (hl),d
        push de
        ld hl,(c_upload)
        call cost
        pop de
        ld a,e                                  ; 64 patterns a page
        rlca
        rlca
        and 3
        ld c,a
        ld a,d
        add a,a
        add a,a
        add a,c
        add a,PG_PAT
        nextreg 0x51,a
        ld a,e
        and 0x3F
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or high SLOT1
        ld h,a
; HL = 128 bytes: into the pattern place v_slot
upload: ld a,(v_slot)
        rrca                                    ; the pattern's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x005B                            ; not-address: the pattern port
        ld a,8
.o:     DUP 16
        outinb
        EDUP
        dec a
        jr nz,.o
        ret
; the sprite of list entry IX in the pattern place v_slot
sprite: ld a,(v_count)
        cp SPRITES
        ret nc
        ld e,a
        inc a
        ld (v_count),a
        ld d,5
        mul d,e
        ld hl,v_attr
        add hl,de
        ex de,hl                                ; DE = its five bytes
        ld a,(ix+0)                             ; dx, signed
        ld l,a
        rlca
        sbc a,a
        ld h,a
        ld bc,(v_x)
        add hl,bc
        ld bc,32                                ; not-address: the sprites' left border
        add hl,bc
        ld a,l
        ld (de),a
        inc de
        ld a,(v_y)
        add a,32                                ; not-address: the sprites' top border
        add a,(ix+1)
        ld (de),a
        inc de
        ld a,h
        and 1
        ld c,a
        ld a,(v_pal)
        or c
        ld (de),a
        inc de
        ld a,(v_slot)
        srl a                                   ; the pattern's number, its half in the carry
        ld c,a
        ld a,0
        rra
        rrca                                    ; bit 6
        or 0x80                                 ; four bits a dot
        ld b,a
        ld a,c
        or 0xC0                                 ; on show, five bytes
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        ld a,(v_slot)
        inc a
        ld (v_slot),a
        ld hl,(c_sprite)
        jp cost

; ---- the player sunk or vanishing: put together from his dots, as the game does it -----------------------------
ROWS    EQU 34                                  ; not-address: lines of the box: a figure's 32, one above, one below
STRIDE  EQU 4 * 50                              ; not-address: bytes of a plane
composed: ld hl,(c_compose)
        call cost
        ld hl,c_body - 4
        ld de,c_body - 3
        ld bc,3 * STRIDE - 1
        ld (hl),0
        ldir
        nextreg 0x51,PG_DESC
        ld a,(v_desc + 1)                       ; which of the player's pictures
        ld e,a
        ld d,192                                ; not-address: bytes of one: ink 96, body 96
        mul d,e
        ld hl,PLDOTS
        add hl,de
        ld (v_src),hl
        ld a,(v_sink)
neg_sink: ld c,a                                ; C = how far the body sinks
        ld b,a
        ld a,(v_van)
        or a
        ld a,0
        jr nz,co_k
        ld a,b                                  ; the ink one line further, but for 0 and 31
        or a
        jr z,co_k
        cp 31                                   ; not-address: the last step
        ld a,0
        jr z,co_k
        ld a,b
        inc a
co_k:   ld (v_k),a
        ld hl,(v_src)                           ; the ink
        ld a,(v_k)
        ld de,c_ink
        call rows_in
        ld hl,(v_src)
        ld de,96
        add hl,de                               ; the body
        ld a,(v_sink)
        ld de,c_body
        call rows_in
        ld a,(v_van)
        or a
        jr z,co_no
        cp 0xFF                                 ; not-address: gone and back
        jr z,co_no
        cp 0x19                                 ; not-address: the turn of the count
        jr c,co_v
        ld b,a
        ld a,0x30                               ; not-address: the count's end
        sub b
co_v:   ld (v_k),a
neg_van: call vanish
co_no:  ld a,(v_mode)
        cp 32                                   ; not-address: all lines
        jr nc,co_all
        inc a                                   ; the box's first line under the cut
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,c_body
        add hl,de
        call cut_from
        ld de,c_ink - c_body - 12
        add hl,de
        call cut_from
co_all: call outline
        call pieces
        nextreg 0x51,0xFF
        ret
; three lines of a plane cleared (a figure ends at most 3 lines above the window's)
cut_from: ld b,12                       ; not-address: three lines
        xor a
.c:     ld (hl),a
        inc hl
        djnz .c
        ret
; HL = 32 lines of 3 bytes, A = lines down, DE = the box: line n goes to box line n + A + 1, one dot to the right
rows_in: cp 32                                  ; not-address: lines
        ret nc
        ld b,a
        ld a,32
        sub b
        push af
        ld a,b
        inc a
        add a,a
        add a,a
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        pop af
        ld b,a
.l:     ld a,(hl)
        inc hl
        srl a
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        rra
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        rra
        ld (de),a
        inc de
        ld a,0
        rra
        ld (de),a
        inc de
        djnz .l
        ret
; v_k = v: four bands of ink lines cleared
vanish: ld a,(v_k)
        ld e,a
        ld d,0
.d:     sub 3                                   ; not-address: a third
        jr c,.n
        inc d
        jr .d
.n:     inc d                                   ; D = lines a band: v / 3 + 1
        ld a,e
        and 7
        ld e,a                                  ; E = the first band's first line: v & 7
        ld b,4
.b:     push bc
        ld c,e
        ld b,d
.l:     ld a,c
        inc a                                   ; the box's line
        add a,a
        add a,a
        ld l,a
        ld h,0
        push de
        ld de,c_ink
        add hl,de
        pop de
        xor a
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        ld a,c
        inc a
        and 31
        ld c,a
        djnz .l
        ld a,e
        add a,8
        and 31
        ld e,a
        pop bc
        djnz .b
        ret
; body |= ink, then the outline: up, down, left, right of the body
outline: ld hl,c_body
        ld de,c_ink
        ld b,4 * ROWS
.o:     ld a,(de)
        or (hl)
        ld (hl),a
        inc hl
        inc de
        djnz .o
        ld ix,c_body
        exx                                     ; HL' the output (never IY: the interrupt counts through it)
        push hl
        ld hl,c_out
        exx
        ld b,ROWS
.r:     push bc
        ld h,(ix+0)
        ld l,(ix+1)
        ld d,(ix+2)
        ld e,(ix+3)                             ; HLDE = the line
        push hl
        push de
        ld b,1                                  ; not-address: one dot
        bsla de,b
        add hl,hl                               ; HL << 1; the carry out of DE below
        bit 7,(ix+2)
        jr z,.a
        inc l
.a:     ld (v_tmp),hl
        ld (v_tmp + 2),de
        pop de
        pop hl
        srl h
        rr l
        rr d
        rr e                                    ; HLDE >> 1
        ld a,(v_tmp + 1)
        or h
        or (ix-4)
        or (ix+4)
        ld c,a
        ld a,(ix+0)
        cpl
        and c
        call out_byte
        ld a,(v_tmp)
        or l
        or (ix-3)
        or (ix+5)
        ld c,a
        ld a,(ix+1)
        cpl
        and c
        call out_byte
        ld a,(v_tmp + 3)
        or d
        or (ix-2)
        or (ix+6)
        ld c,a
        ld a,(ix+2)
        cpl
        and c
        call out_byte
        ld a,(v_tmp + 2)
        or e
        or (ix-1)
        or (ix+7)
        ld c,a
        ld a,(ix+3)
        cpl
        and c
        call out_byte
        ld bc,4
        add ix,bc
        pop bc
        dec b
        jp nz,.r
        jr out_end
out_byte: exx
        ld (hl),a
        inc hl
        exx
        ret
out_end: exx
        pop hl
        exx
        ret
; the box as six sprites: 2 across, 3 down
pieces: ld hl,t_six
        ld b,6
.p:     push bc
        ld de,v_desc + 2
        ld bc,2
        ldir
        push hl
        ld ix,v_desc + 2
        ld c,(ix+0)                             ; dx + 1: 0 or 16
        inc c
        ld a,(ix+1)
        inc a                                   ; dy + 1: the first box line
        ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 3                                   ; the first byte of a line
        ld c,a
        ld a,b
        add a,a
        add a,a
        add a,c
        ld l,a
        ld h,0
        ld (v_src),hl                           ; the offset in each plane
        exx
        push hl
        ld hl,c_pat
        exx
        ld a,16                                 ; not-address: lines of a sprite
.y:     ld (v_k),a
        ld a,2
.byte:  ld (v_left),a
        ld hl,(v_src)
        ld de,c_ink
        add hl,de
        ld e,(hl)                               ; E = ink
        ld bc,c_body - c_ink
        add hl,bc
        ld d,(hl)                               ; D = body
        ld bc,c_out - c_body
        add hl,bc
        ld c,(hl)                               ; C = outline
        ld b,4
.two:   call dot
        swapnib
        ld l,a
        call dot
        or l
        call out_byte
        djnz .two
        ld hl,v_src
        inc (hl)
        ld a,(v_left)
        dec a
        jr nz,.byte
        ld hl,(v_src)
        inc hl
        inc hl
        ld (v_src),hl
        ld a,(v_k)
        dec a
        jp nz,.y
        exx
        pop hl
        exx
        ld a,(v_slot)                           ; not what a ready-made picture left there
        ld l,a
        ld h,0
        add hl,hl
        ld de,v_tags + 1
        add hl,de
        ld (hl),0xFF
        ld hl,c_pat
        call upload
        ld ix,v_desc + 2
        call sprite
        pop hl
        pop bc
        dec b
        jp nz,.p
        ret
; C, D, E = the next dot of outline, body, ink -> A = 1 ink, 2 body, outline's value, 0
dot:    xor a
        sla c
        jr nc,dot_a
v_outval EQU $ + 1
        ld a,3
dot_a:  sla d
        jr nc,dot_b
        ld a,2
dot_b:  sla e
        ret nc
        ld a,1
        ret
t_six:  db -1,-1, 15,-1, -1,15, 15,15, -1,31, 15,31

t_ink:  db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; not-address: the computer's colours

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_n:    db 0
v_count: db 0
v_was:  db 0
v_pend: db 0
v_bank: db 0
v_slot: db 0
v_pic:  db 0
v_mirr: db 0
v_x:    dw 0                                    ; the list entry's seven bytes behind the picture number
v_y:    db 0
v_pal:  db 0
v_mode: db 0
v_sink: db 0
v_van:  db 0
v_k:    db 0
v_left: db 0
v_src:  dw 0
v_tmp:  ds 4
v_owed: dw 0
v_cost: dw 0
v_doorink: db 1
; costs of the hooks' own work, in 26 T of 3.5 MHz (measured; data)
c_base:  dw 190                                 ; not-address: time
c_figure: dw 24                                ; not-address: time
c_upload: dw 18                                ; not-address: time
c_sprite: dw 4                                 ; not-address: time
c_compose: dw 420                               ; not-address: time
v_figs: ds 8 * MOST
v_desc: ds DESCLEN
v_attr: ds 5 * SPRITES
v_tags: ds 2 * 128, 0xFF
        ds 4                                    ; the line above the box, then its lines and more: a sprite reads 48
c_body: ds STRIDE
c_ink:  ds STRIDE
c_out:  ds STRIDE
c_pat:  ds 128
        ds 160                                  ; not-address: the stack: a hook, an interrupt in it
HSTACK:
code_end:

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
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the play area alone: lines 48-191
        nextreg 0x19,255
        nextreg 0x19,48
        nextreg 0x19,191
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "cos_stubs.bin",stubs,stubs_end-stubs
        SAVEBIN "cos_code.bin",code,code_end-code
        SAVEBIN "cos_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

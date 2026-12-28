; Roller Coaster (Elite 1986, 128K): every figure as hardware sprites over a second screen that holds the room without them.
; Engine nexclash/roller_coaster.py, facts games/roller_coaster.md; game addresses are SITE_* names (docs/sites/roller_coaster.json).
; The game XORs its figures into the screen (bank 5) and reads dots and colours back from it, so bank 5 stays the game's. Bank 7 is
; shown: it gets the room as drawn, a ride that starts to move is XORed out of it once, and its colours follow bank 5 at every pass
; except where a figure's own paint lies. Figures are ready-made sprite pieces; their patterns go into the pattern memory as needed.
; Entries: free zero bytes of the 128K's ROM 1 (the build carries both ROMs). Every patched CALL still calls the game's routine.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_LOOK EQU 27                                  ; not-address: the pictures' table, at slot 1
PG_PAT  EQU 28                                  ; not-address: the patterns, 64 a page, at slot 1
PG_ROMHI EQU 24                                 ; not-address: page of the ROM's upper half (the build's)
PG_ROMLO EQU 25                                 ; not-address: its lower half
PG_B7   EQU 14                                  ; not-address: the second screen's page, at slot 1
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
ROM_ORG EQU 0x3C97                              ; not-address: free zeros of the 128K's ROM 1 behind its keypad code
REGS_AT EQU 0x3CEC                              ; not-address: the start-up's register block (20 bytes)
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
REC     EQU 0xAFC8                              ; not-address: the record of the figure call
V_WIDTH EQU SITE_LOCAL_VAR_WIDTH
V_LINES EQU SITE_LOCAL_VAR_LINES
P1      EQU SITE_LOCAL_VAR_PROTECT
P2      EQU SITE_LOCAL_VAR_PROTECT + 1
V_PLAYER EQU SITE_LOCAL_VAR_PLAYER_COLOUR
V_CART  EQU SITE_LOCAL_VAR_CART_COLOUR
ENTRY   EQU 12                                  ; not-address: bytes of a list entry
MARKS   EQU 256                                 ; not-address: cells a paint can hold at once (26 seen)
NENT    EQU 32                                  ; not-address: entries
MOSTSPR EQU 128                                 ; not-address: sprites
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_GDONE EQU 0x75                                ; not-address: R
PLOT_SPEED EQU 1                                ; not-address: 7 MHz
D_FIG   EQU 0x74                                ; not-address: R
D_PAINT EQU 0x75                                ; not-address: R
D_PDONE EQU 0x75                                ; not-address: R
D_CALL  EQU 0x75                                ; not-address: R
D_OVER  EQU 0x75                                ; not-address: R

; =============================== entries, in the alt ROM image ===============================
        MACRO STUB label
        nextreg 0x50,PG_HOOK
        jp label
        ENDM
        ORG ROM_ORG
s_fig:    STUB h_fig
s_paint:  STUB h_paint
s_bag:    STUB h_bag
s_cart:   STUB h_cart
s_flash:  STUB h_flash
s_over:   STUB h_over
s_clear:  STUB h_clear
s_loop:   STUB h_loop
s_splash: STUB h_splash
x_ret:    nextreg 0x50,0xFF
          ret
s_pdone:  STUB h_pdone
s_gdone:  STUB h_gdone
rom_end:
        ASSERT rom_end <= REGS_AT               ; not-address: the register block follows

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
        MACRO HOOK
        HLIB_R_IN                               ; R: interrupts off: the game is DI at every site; the verify fails at a site entered with IFF set
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO REGS
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ENDM
code:   jp nobody
        ds 0x38 - $                             ; not-address: the interrupt's place
        ei                                      ; no interrupt comes here: the game is DI at every site (the verify checks it)
        ret
        INCLUDE "lib/hlib_r.asm"
nobody: ret
v_sp:   dw 0
v_r:    ds 3
v_speed: db 0
HLIB_V_R EQU v_r

; the way out: slot 1 the ROM again, R, the registers, the speed
exit:   nextreg 0x51,0xFF
        call hlib_r_set
        REGS
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        jp x_ret

; ---- the figure call: the record holds the new picture and the old one --------------------------------------
h_fig:  HOOK
        call fig
        ld a,(state)
        cp 2
        call z,faster
        ld a,D_FIG
        nextreg 0x51,0xFF
        call hlib_r_set
        REGS
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ld a,(V_WIDTH)                          ; the displaced instruction
        jp x_ret

; the figure routine runs at PLOT_SPEED until it returns (its XOR work: no port, no sound): the time pays the hooks
faster: ld hl,v_third                           ; two calls of three: the measured share that pays the hooks (pace 1.00)
        ld a,(hl)
        inc a
        cp 3
        jr c,faster_count
        xor a
faster_count:
        ld (hl),a
        or a
        ret z
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)                               ; DE = who called the figure routine
        inc hl
        ld d,(hl)
        ld a,e
        cp s_gdone & 255
        jr nz,faster_swap
        ld a,d
        cp s_gdone >> 8
        ret z
faster_swap:
        ld (v_caller),de
        ld (hl),s_gdone >> 8
        dec hl
        ld (hl),s_gdone & 255
        ld a,(v_speed)
        ld (v_fspeed),a
        or a
        ret nz                                  ; the player chose a faster one
        ld a,PLOT_SPEED
        ld (v_speed),a
        ret

h_gdone: HOOK
        ld a,(v_fspeed)
        ld (v_speed),a
        ld hl,(v_caller)
        ld (v_back),hl
        ld a,D_GDONE
        jp go_a

fig:    ld a,(state)
        or a
        ret z
        dec a
        call z,room_stands
        ld hl,REC + 2                           ; new: address, shift, picture
        ld de,k_new
        ld bc,2
        ldir
        ld a,(REC + 4)
        ld (de),a
        inc de
        ld hl,REC + 5
        ldi
        ldi
        ld a,(V_WIDTH)
        ld (de),a
        inc de
        ld a,(V_LINES)
        ld (de),a
        ld hl,REC + 9                           ; old
        ld de,k_old
        ldi
        ldi
        ld a,(REC + 11)
        ld (de),a
        inc de
        ld hl,REC + 12
        ldi
        ldi
        ld a,(V_WIDTH)
        ld (de),a
        inc de
        ld a,(V_LINES)
        ld (de),a
        ld hl,k_new
        ld de,k_old
        ld b,7
fig_same:  ld a,(de)
        cp (hl)
        jr nz,fig_moves
        inc hl
        inc de
        djnz fig_same
        ld hl,k_new                             ; old == new: a paint only, a figure's if the sprite is listed
        call find
        ld a,0
        jr nc,fig_sp
        inc a
fig_sp:    ld (v_fp),a
        ret
fig_moves: ld a,1
        ld (v_fp),a
        ld a,(V_WIDTH)
        or a
        ret z
        ld a,(V_LINES)
        or a
        ret z
        ld hl,(k_old + 3)
        call is_fx
        jr c,fig_xo
        ld hl,k_old
        call find
        jr nc,fig_xo
        ld (iy+5),0                             ; off the list
        jr fig_new
fig_xo: ld a,1
        ld (v_stood),a
    ld hl,k_old
        call xorkey
fig_new:   ld hl,(k_new + 3)
        call is_fx
        jr c,fig_xn
        call colour
        ld hl,k_new
        call add
        jr c,fig_draw
fig_xn:    ld hl,k_new
        call xorkey
fig_draw: ld a,1
        ld (v_dirty),a
        ld hl,v_stood                           ; it was part of the room: shown at once
        ld a,(hl)
        ld (hl),0
        or a
        ret z
        jp draw

; HL = a picture: carry if it is the death splash, which stays XOR work on the second screen
is_fx:  ld de,SITE_LOCAL_PICS_DEATH_FIRST
        or a
        sbc hl,de
        jr c,is_fx_no
        ld de,SITE_LOCAL_PICS_DEATH_END - SITE_LOCAL_PICS_DEATH_FIRST
        sbc hl,de
        ret
is_fx_no:    or a
        ret

; -> A = the colour byte of the new picture: the record's, the player's, the cart's, or the last one of its kind
colour: ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = who called the figure call
        ld hl,SITE_LOCAL_BACK_PIG_A
        call colour_is
        jr z,colour_pig
        ld hl,SITE_LOCAL_BACK_PIG_B
        call colour_is
        jr z,colour_pig
        ld hl,SITE_LOCAL_BACK_PIG_C
        call colour_is
        jr z,colour_pig
        ld a,(REC)
        cp 0x63                                 ; not-address: no colour of its own
        jr nz,colour_done
        ld hl,SITE_LOCAL_BACK_PLAYER
        call colour_is
        ld a,(V_PLAYER)
        jr z,colour_done
        ld hl,SITE_LOCAL_BACK_CART
        call colour_is
        ld a,(V_CART)
        jr z,colour_done
        ld a,(v_pig)
        jr colour_done
colour_pig:   ld a,(REC)
        cp 0x63                                 ; not-address: no colour of its own
        jr nz,colour_keep
        ld a,(v_pig)
colour_keep:  ld (v_pig),a
colour_done:  ld (v_colour),a
        ret
colour_is:    or a
        sbc hl,de
        ret

; the room stands drawn: the second screen gets it, and is shown
room_stands:
        nextreg 0x51,PG_B7
        ld hl,HW_SCREEN
        ld de,SLOT1
        ld bc,HW_SCREEN_SIZE
        ldir
        ld a,2
        ld (state),a
        nextreg 0x69,0x40                       ; not-address: the second screen
        ret

; HL = a key (address, shift, picture, width, lines) -> carry and IY = its entry
find:   ld iy,list
        ld b,NENT
find_n:     ld a,(iy+5)
        or a
        jr z,find_next
        push hl
        push iy
        pop de
        ld c,7
find_c:     ld a,(de)
        cp (hl)
        jr nz,find_no
        inc de
        inc hl
        dec c
        jr nz,find_c
        pop hl
        scf
        ret
find_no:    pop hl
find_next:  ld de,ENTRY
        add iy,de
        djnz find_n
        or a
        ret

; HL = a key, v_colour: into the list if the picture is one of the table's -> carry if it is
add:    push hl
        call look                               ; -> IX = its record in the table
        pop hl
        ret nc
        ld iy,list
        ld de,ENTRY
        ld b,NENT
add_n:     ld a,(iy+5)
        or a
        jr z,add_free
        add iy,de
        djnz add_n
        or a
        ret
add_free:  push iy
        pop de
        ld bc,7
        ldir
        ld a,(v_colour)
        ld (iy+7),a
        ld a,(ix+3)
        ld (iy+8),a                             ; depth
        ld a,(ix+4)
        ld (iy+9),a                             ; forced colour block
        ld a,(ix+5)
        ld (iy+10),a                            ; its pieces
        ld a,(ix+6)
        ld (iy+11),a
        nextreg 0x51,0xFF
        scf
        ret

; HL = a key -> carry and IX = its record (low byte, width, lines, depth, block, pieces)
look:   nextreg 0x51,PG_LOOK
        inc hl
        inc hl
        inc hl
        ld c,(hl)                               ; the picture's low byte
        inc hl
        ld e,(hl)                               ; high byte
        inc hl
        ld a,(hl)                               ; width
        ld (v_w),a
        inc hl
        ld a,(hl)
        ld (v_h),a
        ld l,e
        ld h,0
        add hl,hl
        ld de,SLOT1
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        ret z
        push de
        pop ix
        ld de,7
look_n:     ld a,(ix+1)
        or a
        ret z
        ld a,(ix+0)
        cp c
        jr nz,look_x
        ld a,(v_w)
        cp (ix+1)
        jr nz,look_x
        ld a,(v_h)
        cp (ix+2)
        jr nz,look_x
        scf
        ret
look_x:     add ix,de
        jr look_n

; HL = a key: its picture XORed into the second screen
xorkey: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (v_shift),a
        ld (v_dst),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (v_w),a
        ld a,(hl)
        ld (v_h),a
        ex de,hl                                ; HL = the picture
; HL = picture, v_dst = screen address, v_shift, v_w, v_h
xorpic: push hl
        ld a,(v_h)
        ld b,a
        ld a,(v_w)
        ld e,a
        ld d,0
        ld hl,0
        or a
        jp z,xorpic_none
        ld a,b
        or a
        jp z,xorpic_none
xorpic_mul:   add hl,de
        djnz xorpic_mul
        ld b,h
        ld c,l                                  ; BC = its bytes
        ld a,h
        or a
        jp nz,xorpic_none                             ; more than the buffer: no picture of the game's
        pop hl
        ld a,h
        cp 0x40                                 ; not-address: the ROM below
        jr nc,xorpic_copy
        cp 0x20                                 ; not-address: the ROM's upper half
        jr nc,xorpic_hi
        nextreg 0x51,PG_ROMLO
        set 5,h
        jr xorpic_copy
xorpic_hi:    nextreg 0x51,PG_ROMHI
xorpic_copy:  ld de,buf
        ldir
        nextreg 0x51,PG_B7
        ld hl,(v_dst)
        ld de,HW_SCREEN - SLOT1
        or a
        sbc hl,de
        ex de,hl                                ; DE = the line's place in the second screen
        ld hl,buf
        ld a,(v_h)
        ld c,a
xorpic_line:  ld a,d
        cp (SLOT1 + 0x1800) >> 8                ; not-address: the colours begin: off the picture
        ret nc
        push de
        ld a,(v_w)
        ld b,a
xorpic_byte:  ld a,(hl)
        inc hl
        push bc
        push hl
        ld h,a
        ld l,0
        ld a,(v_shift)
        or a
        jr z,xorpic_put
        ld b,a
xorpic_sh:    srl h
        rr l
        djnz xorpic_sh
xorpic_put:   ld a,(de)
        xor h
        ld (de),a
        inc de
        ld a,l
        or a
        jr z,xorpic_n
        ld a,(de)
        xor l
        ld (de),a
xorpic_n:     pop hl
        pop bc
        djnz xorpic_byte
        pop de
        inc d
        ld a,d
        and 7
        jr nz,xorpic_nl
        ld a,e
        add a,32
        ld e,a
        jr c,xorpic_nl
        ld a,d
        sub 8
        ld d,a
xorpic_nl:    dec c
        jr nz,xorpic_line
        ret
xorpic_none:  pop hl
        ret

; ---- the sprites: every listed figure, the rest first, then the player, the cart in front ----------------------
flush:  ld a,(v_dirty)
        or a
        ret z
draw:   xor a
        ld (v_dirty),a
        ld hl,v_stamp
        inc (hl)
        xor a
        ld (v_n),a
        ld (v_depth),a
draw_d:     ld iy,list
        ld a,NENT
draw_e:     ld (v_left),a
        ld a,(iy+5)
        or a
        jr z,draw_next
        ld a,(v_depth)
        cp (iy+8)
        jr nz,draw_next
        call figure
draw_next:  ld de,ENTRY
        add iy,de
        ld a,(v_left)
        dec a
        jr nz,draw_e
        ld a,(v_depth)
        inc a
        ld (v_depth),a
        cp 3
        jr c,draw_d
neg_off EQU $
        ld a,(v_n)                              ; the sprites it had more before
        ld e,a
        ld a,(v_was)
        sub e
        jr c,draw_end
        jr z,draw_end
        ld d,a
draw_off:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),e
        ld bc,0x57                           ; not-address: the sprite attribute port
        xor a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        inc e
        dec d
        jr nz,draw_off
draw_end:   ld a,(v_n)
        ld (v_was),a
        ret

; IY = an entry
figure: ld a,(iy+9)                             ; a forced block
        or a
        jr nz,figure_col
        ld a,(iy+7)
        ld c,a
        rrca
        rrca
        rrca
        xor c
        and 7
neg_hide EQU $
        ret z                                   ; ink and paper alike: the game hides it
        ld a,c
        and 7
        bit 6,c
        jr z,figure_col
        or 8
figure_col:   add a,a
        add a,a
        add a,a
        add a,a
        ld (v_pal),a
        ld l,(iy+0)
        ld h,(iy+1)
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        add a,(iy+2)
        ld (v_x),a                              ; x in dots
        ld a,l                                  ; y from the address
        and 0xE0
        rrca
        rrca
        ld c,a
        ld a,h
        and 7
        or c
        ld c,a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        or c
        ld (v_y),a
        ld a,(iy+5)                             ; over the right edge?
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(v_x)
        add a,c
        ld a,0
        jr nc,figure_nw
        jr z,figure_nw
        inc a
figure_nw:    ld (v_wrap),a
        nextreg 0x51,PG_LOOK
        ld l,(iy+10)
        ld h,(iy+11)
        ld a,(hl)                               ; how many pieces
        inc hl
figure_p:     or a
        ret z
        ld (v_pieces),a
        ld a,(hl)                               ; dx + 8
        inc hl
        ld c,a
        ld b,0
        ld a,(v_x)
        add a,c
        ld c,a
        jr nc,figure_a
        inc b
figure_a:     ld a,c                                  ; BC = x + 32 - 8
        add a,24
        ld c,a
        jr nc,figure_b
        inc b
figure_b:     ld (v_sx),bc
        ld a,(hl)                               ; dy + 8
        inc hl
        ld c,a
        ld a,(v_y)
        add a,c
neg_y EQU $
        add a,24
        ld (v_sy),a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call pattern                            ; DE = the piece -> A = its place
        ld (v_slot),a
        call put
        ld a,(v_wrap)
        or a
        jr z,figure_nr
        ld hl,(v_sx)
        ld de,-(256 + 32 - 15)
        add hl,de
        jr nc,figure_nr                               ; it ends left of the edge
        ld de,17                                ; not-address: 256 dots left of where it was
        add hl,de
        ld (v_sx),hl
        ld a,(v_sy)
        add a,8
        ld (v_sy),a
        call put
figure_nr:    nextreg 0x51,PG_LOOK
        pop hl
        ld a,(v_pieces)
        dec a
        jr figure_p

put:    ld a,(v_n)
        cp MOSTSPR
        ret nc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        inc a
        ld (v_n),a
        ld bc,0x57                           ; not-address: the sprite attribute port
        ld a,(v_sx)
        out (c),a
        ld a,(v_sy)
        out (c),a
        ld a,(v_sx + 1)
        and 1
        ld e,a
        ld a,(v_pal)
        or e
        out (c),a
        ld a,(v_slot)
        srl a
        or 0xC0                                 ; not-address: shown, with a fifth byte
        out (c),a
        ld a,(v_slot)
        rrca
        rrca
        and 0x40                                ; not-address: the pattern's half
        or 0x80                                 ; not-address: four bits
        out (c),a
        ret

; DE = a piece -> A = its place in the pattern memory, loaded if it is not there
pattern:
        ld hl,slot_of
        add hl,de
        ld a,(hl)
        cp 0xFF                                 ; not-address: nowhere
        jr z,pattern_load
        ld c,a
        ld b,used >> 8
        push af
        ld a,(v_stamp)
        ld (bc),a
        pop af
        ret
pattern_load:  push de
        ld a,(v_stamp)
        ld b,a
        dec a
        ld c,a
        ld a,(v_hand)
pattern_s:     inc a
        and 127
        ld l,a
        ld h,used >> 8
        ld a,(hl)
        cp b
        jr z,pattern_busy
        cp c
        jr z,pattern_busy
        jr pattern_free
pattern_busy:  ld a,l
        jr pattern_s
pattern_free:  ld a,l
        ld (v_hand),a
        ld (hl),b
        ld c,a
        add a,a
        ld l,a
        ld h,id_of >> 8
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        cp 0xFF                                 ; not-address: the place was empty
        jr z,pattern_new
        push hl
        ld hl,slot_of
        add hl,de
        ld (hl),0xFF
        pop hl
pattern_new:   pop de
        ld (hl),d
        dec hl
        ld (hl),e
        ld hl,slot_of
        add hl,de
        ld (hl),c
        ld a,e
        rlca
        rlca
        and 3
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        add a,PG_PAT
        nextreg 0x51,a
        ld a,e
        and 63
        srl a
        ld h,a
        ld l,0
        rr l
        ld de,SLOT1
        add hl,de
        ld a,c
        rrca                                    ; place / 2, the odd one's half in bit 7
        ld d,a
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
pattern_o:     outinb
        djnz pattern_o
        pop bc
        ld a,c
        ret

; ---- the painter: whose colour lies in a cell ------------------------------------------------------------------
h_paint: HOOK
        ld hl,(v_sp)
        ld a,(hl)                               ; the site
        cp (SITE_LOCAL_RECT_PAINT + 3) & 255
        jp z,h_rect
        ld a,(state)
        cp 2
        jr nz,h_paint_no
        ld a,(hl)                               ; a cart left or in a room paints as standing
        cp (SITE_LOCAL_CART_PAINT + 3) & 255
        ld a,0
        jr z,h_paint_standing
        ld a,(v_fp)
h_paint_standing:
        call marks_in
h_paint_no:    ld hl,s_pdone
        ld de,SITE_LOCAL_PAINT_ROUTINE
        call push2
        ld a,D_PAINT
        nextreg 0x51,0xFF
        call hlib_r_set
        REGS                                    ; the painter at 28 MHz (no port, no sound in it): the time pays the hooks
        HLIB_R_OUT
        jp x_ret
; the rectangle painter (the game's other one): D cells wide and C rows, from its bottom right cell HL leftwards and upwards,
; colour E. The game paints a ride's cart and its moving lines with it over the scenery and puts the colours back itself
h_rect: ld a,(state)
        cp 2
        jr nz,h_rect_no
        ld hl,(v_sp)                            ; only for the cart's move: the game keeps the colours under it and puts them
        inc hl                                  ; back at its next step. Its other callers draw the room
        inc hl
        ld a,(hl)
        cp SITE_LOCAL_BACK_RECT & 255
        jr nz,h_rect_no
        ld a,1                                  ; a figure's paint
neg_rect EQU $ - 1
        ld (v_figure),a
        ld hl,(HSTACK - 8)                      ; HL = the bottom right cell
        ld de,(HSTACK - 6)                      ; E = the colour, D = width
        ld a,e
        ld (v_colour),a
        ld a,(HSTACK - 4)                       ; C = rows
        ld c,a
        ld a,d
        or a
        jr z,h_rect_no
        ld a,c
        or a
        jr z,h_rect_no
        ld b,a                                  ; to the top left cell
        ld a,d
        dec a
        ld e,a
        ld a,l
        sub e
        ld l,a
        ld a,h
        sbc a,0
        ld h,a
        dec b
        jr z,h_rect_top
h_rect_up:  ld a,l
        sub 32
        ld l,a
        jr nc,h_rect_u1
        dec h
h_rect_u1:  djnz h_rect_up
h_rect_top: call marks_row
h_rect_no:  ld a,(P1)                               ; the displaced instruction
        ld (HSTACK - 1),a
        ld a,D_PAINT                            ; R: one instruction of the game's, as the painter's CALL is
        jp exit
; A = a figure's paint: the painter's registers are those saved
marks_in: ld (v_figure),a
        ld hl,(HSTACK - 8)
        ld de,(HSTACK - 6)
        ld a,(HSTACK - 1)
        jp marks
; the game's stack gets HL, then DE: the RET of x_ret runs DE, whose RET comes to HL
push2:  push hl
        ld hl,(v_sp)
        pop bc
        dec hl
        ld (hl),b
        dec hl
        ld (hl),c
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        ld (v_sp),hl
        ret
h_pdone: HLIB_R_IN                              ; R: interrupts off: as above
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld hl,v_flash
        ld a,(hl)
        ld (hl),0
        or a
        jr z,h_pdone_on
        ld a,(state)
        cp 2
        call z,sync
        call flush
h_pdone_on:
        ld a,D_PDONE
        jp exit

; HL = screen address, E = colour, A = shift
marks:  ld (v_shift),a
        ld a,e
        ld (v_colour),a
        ld a,(V_WIDTH)
        ld d,a
        ld a,(v_shift)
        or a
        jr z,marks_w
        inc d
marks_w:     ld a,h
        and 7
        ld b,a
        ld a,(V_LINES)
        add a,b
        ld b,a
        rrca
        rrca
        rrca
        and 31
        ld c,a
        ld a,b
        and 7
        jr z,marks_h
        inc c
marks_h:     ld a,h
        rrca
        rrca
        rrca
        and 3
        or 0x58                                 ; not-address: the colours
        ld h,a
        ld a,c
        or a
        ret z
        ld a,d
        or a
        ret z
marks_row:   push hl
        ld b,d
marks_cell:  ld a,h
        sub 0x58                                ; not-address: outside the colours
        cp 3
        jr nc,marks_skip
        ld a,(P1)
        cp (hl)
        jr z,marks_skip
        ld a,(P2)
        cp (hl)
        jr z,marks_skip
        push bc
        push de
        push hl
        call mark
        pop hl
        pop de
        pop bc
marks_skip:  inc hl
        djnz marks_cell
        pop hl
        push de
        ld de,32
        add hl,de
        pop de
        dec c
        jr nz,marks_row
        ret
mark:   ld a,(hl)
        ld c,a                                  ; what the cell holds
        ld de,flags - HW_ATTR
        add hl,de                               ; HL = its flag
        ld a,(v_figure)
neg_fp EQU $
        or a
        jr z,mark_stand
        ld a,(hl)
        cp 1
        jr nz,mark_under
        ld de,mine - flags
        add hl,de
        ld a,(hl)
        or a
        sbc hl,de
        cp c
        jr z,mark_mine
mark_under: ld de,under - flags
        add hl,de
        ld (hl),c
        or a
        sbc hl,de
mark_mine:  ld de,mine - flags
        add hl,de
        ld a,(v_colour)
        ld (hl),a
        or a
        sbc hl,de
        ld a,(hl)
        or a
        jr nz,mark_one
        push hl
        ld hl,(v_mend)
        ld de,marklist + 2 * MARKS
        or a
        sbc hl,de
        pop hl
        ret nc                                  ; no room left: the cell is not held
        push hl
        ld de,-flags
        add hl,de
        ex de,hl                                ; DE = the cell's number
        ld hl,(v_mend)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_mend),hl
        pop hl
mark_one:   ld (hl),1
        ret
mark_stand: ld a,(hl)
        cp 1
        ret nz
        ld (hl),2
        ret

; the second screen's colours: the game's, but under a figure's paint what was there before it. The colours held go into the
; game's own for the length of the copy (the second screen is the one shown: it never holds a figure's paint, not for a moment),
; and the game's are put back before the hook ends
sync:   nextreg 0x51,PG_B7
        ld ix,marklist                          ; read
        ld iy,marklist                          ; written
sync_n:     push ix
        pop hl
        ld de,(v_mend)
        or a
        sbc hl,de
        jr nc,sync_copy
        ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        ld hl,flags
        add hl,de
        ld a,(hl)
        cp 1
        jr nz,sync_drop
        push hl
        ld hl,HW_ATTR
        add hl,de
        ld c,(hl)
        ld hl,mine
        add hl,de
        ld a,(hl)
        cp c
        jr nz,sync_gone
        ld hl,under
        add hl,de
        ld a,(hl)
        ld hl,HW_ATTR
        add hl,de
neg_under EQU $
        ld (hl),a
        pop hl
        ld (iy+0),e
        ld (iy+1),d
        inc iy
        inc iy
        jr sync_n
sync_gone:  pop hl
sync_drop:  ld (hl),0
        jr sync_n
sync_copy:  ld (v_mend),iy
        ld hl,HW_ATTR                           ; LDI in 32s: what it saves over LDIR pays the way back
        ld de,SLOT1 + HW_SCREEN_SIZE
        ld a,HW_ATTR_SIZE / 32
neg_sync EQU $ - 1
sync_ldi:
        DUP 32
        ldi
        EDUP
        dec a
        jr nz,sync_ldi
        ld hl,(v_mend)
        ld de,marklist
        or a
        sbc hl,de
        ret z
        srl h
        rr l
        ld a,l                                  ; the cells held: 256 at the most (0 = 256)
        ex de,hl
sync_back:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,mine                              ; what the cell held: the paint
        add hl,de
        ld c,(hl)
        ld hl,HW_ATTR
        add hl,de
        ld (hl),c
        pop hl
        dec a
        jr nz,sync_back
        ret

; ---- a bag taken: off the second screen too ---------------------------------------------------------------------
h_bag:  HOOK
        ld a,(state)
        cp 2
        jr nz,h_bag_no
        ld a,(HSTACK - 1)                       ; row
        ld c,a
        and 0x18
        or HW_SCREEN >> 8
        ld d,a
        ld a,c
        and 7
        rrca
        rrca
        rrca
        ld e,a
        ld a,(HSTACK - 4)                       ; column (C)
        add a,e
        ld e,a
        ld (v_dst),de
        ld a,1
        ld (v_w),a
        ld a,8
        ld (v_h),a
        xor a
        ld (v_shift),a
        ld hl,(HSTACK - 6)
neg_bag EQU $
        call xorpic
h_bag_no:    ld hl,SITE_LOCAL_BAG_ROUTINE
        jp go

; ---- the player puts a cart up, or gets into one -----------------------------------------------------------------
h_cart: HOOK
        ld a,(state)
        cp 2
        jr nz,h_cart_no
        ld hl,(HSTACK - 8)
        ld (k_new),hl
        ld a,(HSTACK - 1)
        ld (k_new + 2),a
        ld hl,(HSTACK - 6)
        ld (k_new + 3),hl
        ld a,(V_WIDTH)
        ld (k_new + 5),a
        ld a,(V_LINES)
        ld (k_new + 6),a
        ld hl,k_new
        call find
        jr nc,h_cart_put
        ld (iy+5),0
        jr h_cart_draw
h_cart_put:   ld a,(V_CART)
        ld (v_colour),a
        ld hl,k_new
        call add
        jr c,h_cart_draw
        ld hl,k_new
        call xorkey
h_cart_draw:
neg_cart EQU $
        call draw
h_cart_no:    ld hl,SITE_LOCAL_PLOT_ROUTINE
        jp go

; the game's routine at HL, as the patched CALL called it: it returns to the site
go:     ld (v_back),hl
        ld a,D_CALL
go_a:
        nextreg 0x51,0xFF
        call hlib_r_set
        ld hl,(v_sp)
        ld de,(v_back)
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        ld (v_sp),hl
        REGS
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        jp x_ret

; ---- the colour flash: the second screen's colours behind it -------------------------------------------------------
h_flash: HOOK
        ld a,1
        ld (v_flash),a
        ld hl,s_pdone
        ld de,SITE_LOCAL_FLASH_SWAP
        call push2
        ld a,D_CALL
        call hlib_r_set
        REGS
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        jp x_ret
; ---- game over: no sprite, the game's own screen ----------------------------------------------------------------------
h_over: HOOK
        call gone
        xor a
        ld (state),a
        ld ix,(HSTACK - 10)
        res 3,(ix+86)                           ; the displaced instruction
        ld a,D_OVER
        jp exit

; ---- the room is cleared: a new one builds up on the game's own screen --------------------------------------------------
h_clear: HOOK
neg_clear EQU $
        call gone
        ld a,1
        ld (state),a
        ld hl,SITE_LOCAL_BLACK_ROUTINE
        jp go

gone:   ld hl,list
        ld de,list + 1
        ld bc,NENT * ENTRY - 1
        ld (hl),0
        ldir
        ld hl,flags
        ld de,flags + 1
        ld bc,HW_ATTR_SIZE - 1
        ld (hl),0
        ldir
        ld hl,marklist
        ld (v_mend),hl
        nextreg 0x69,0                          ; not-address: the game's own screen
        jp draw

; ---- once a pass -----------------------------------------------------------------------------------------------------
h_loop: HOOK
        ld a,(state)
        cp 2
        jr nz,h_loop_no
neg_loop EQU $
        call sync
        call flush
        nextreg 0x51,PG_B7
        ld a,(v_quarter)                        ; the panel: a quarter at every pass
        inc a
        and 3
        ld (v_quarter),a
        add a,a
        add a,0x50                              ; not-address: the panel's third of the screen
        ld h,a
        ld l,0x40                               ; not-address: its third row
        ld b,2
h_loop_q:     push bc
        push hl
        ld de,HW_SCREEN - SLOT1
        or a
        sbc hl,de
        ex de,hl
        pop hl
        push hl
        ld bc,192
neg_panel EQU $
        ldir
        pop hl
        inc h
        pop bc
        djnz h_loop_q
        nextreg 0x69,0x40                       ; not-address: the second screen
h_loop_no:    ld hl,SITE_LOCAL_LOOP_READ
        jp go

; ---- the death splash: shown on the game's own screen ----------------------------------------------------------------
h_splash: HOOK
        call flush
        nextreg 0x69,0                          ; not-address: the game's own screen
        ld hl,SITE_LOCAL_SPLASH_ROUTINE
        jp go

v_back:  dw 0
v_dirty: db 0
v_caller: dw 0
v_fspeed: db 0
v_third: db 0
v_flash: db 0
v_stood: db 0
state:   db 0                                   ; 0 nothing, 1 a room is being drawn, 2 it stands: the second screen is shown
v_fp:    db 0
v_figure: db 0
v_pig:   db 0x47                                ; not-address: a colour byte
v_colour: db 0
v_shift: db 0
v_dst:   dw 0
v_w:     db 0
v_h:     db 0
v_n:     db 0
v_was:   db 0
v_depth: db 0
v_left:  db 0
v_pal:   db 0
v_x:     db 0
v_y:     db 0
v_wrap:  db 0
v_sx:    dw 0
v_sy:    db 0
v_slot:  db 0
v_pieces: db 0
v_stamp: db 2
v_hand:  db 127
v_quarter: db 0
v_mend:  dw marklist
k_new:   ds 7
k_old:   ds 7
        ALIGN 256
used:    ds 256                                 ; per place: the draw that used it last
id_of:   ds 256, 0xFF                           ; per place: its piece
slot_of: ds 640, 0xFF                           ; per piece: its place
list:    ds NENT * ENTRY
buf:     ds 200
        ds 64
HSTACK:
flags:   ds HW_ATTR_SIZE
mine:    ds HW_ATTR_SIZE
under:   ds HW_ATTR_SIZE
marklist: ds 2 * MARKS
code_end:
        ASSERT code_end <= 0x2000               ; not-address: one page

; =============================== the loader stub's set-up ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        ld c,0
setup_f:     ld a,c
        nextreg 0x40,a
        rrca
        rrca
        rrca
        rrca
        and 15
        ld hl,inks
        ld e,a
        ld d,0
        add hl,de
        ld a,(hl)
        ld e,a                                  ; E = the block's colour
        xor a
        nextreg 0x41,a                          ; 0: see-through
        ld a,e
        nextreg 0x41,a                          ; 1: the body
        xor a
        nextreg 0x41,a                          ; 2: inside
        nextreg 0x41,a                          ; 3: the outline
        ld hl,free
        ld b,12
setup_c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz setup_c
        ld a,c
        add a,16
        ld c,a
        jr nz,setup_f
        nextreg 0x43,0x00
        xor a
setup_h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,setup_h
        nextreg 0x69,0
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
inks:   ds 16                                   ; stored by the build
free:   ds 12
setup_end:
        SAVEBIN "roll_rom.bin",ROM_ORG,rom_end-ROM_ORG
                SAVEBIN "roll_code.bin",code,code_end-code
        SAVEBIN "roll_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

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
NCELL   EQU 576                                 ; not-address: cells a paint is held in: the play area's 18 rows
; the list of cells a paint holds: every cell of the play area fits (a cell is in it once: its flag), so it cannot overflow. The
; recording needs 250 at the most (two bytes a cell, in the upper half of the second screen's bank, which nothing else uses)
MARKS   EQU NCELL
PG_WORK EQU 15                                  ; not-address: that page, at slot 1
marklist EQU SLOT1
NENT    EQU 32                                  ; not-address: entries
MOSTSPR EQU 128                                 ; not-address: sprites
; scenery in front (the upper bytes of the second screen's page, behind its 6912): a class a cell of the play area, 0 the figure shows,
; 1 the cell hides it whole, 2 the cell's own dots hide it; then the key of the cut copy in each place of the pattern memory
FMAP    EQU SLOT1 + 0x1B00                      ; not-address: 18 rows of 32
CKEY    EQU FMAP + 576                          ; not-address: 128 keys of 4: the piece and then what the cut depends on
HTAB    EQU CKEY + 512                          ; not-address: 128 places found by a key's sum
DENSE   EQU 16                                  ; not-address: dots of 64 from which a protected cell is stuff and not lines
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (nexclash/hooklib.py r_delta)
D_GDONE EQU 0x75                                ; not-address: R
PLOT_SPEED EQU 1                                ; not-address: 7 MHz
CUT_SPEED EQU 2                                 ; not-address: 14 MHz: the figure routine's speed where many sprites are cut
CUTS    EQU 4                                   ; not-address: sprites cut or left out in the last draw from which it is
D_FIG   EQU 0x74                                ; not-address: R
D_PAINT EQU 0x75                                ; not-address: R
D_PDONE EQU 0x75                                ; not-address: R
D_CALL  EQU 0x75                                ; not-address: R
D_OVER  EQU 0x75                                ; not-address: R
D_STEP  EQU 0x76                                ; not-address: R
D_JUMP  EQU 0x75                                ; not-address: R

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
faster: ld a,(v_ncut)                           ; the cuts cost time: every call then
        cp CUTS
        jr c,faster_share
        ld hl,v_other                           ; three calls of seven at CUT_SPEED, four at PLOT_SPEED (JNext pace 0.99 standing, 1.03 walking)
        ld a,(hl)
        inc a
        cp 7
        jr c,faster_seven
        xor a
faster_seven: ld (hl),a
        ld c,CUT_SPEED
        cp 3
        jr c,faster_at
        ld c,PLOT_SPEED
        jr faster_at
faster_share: ld c,PLOT_SPEED
        ld hl,v_third                           ; two calls of three: the measured share that pays the hooks (pace 1.00)
        ld a,(hl)
        inc a
        cp 3
        jr c,faster_count
        xor a
faster_count:
        ld (hl),a
        or a
        ret z
faster_at:    ld hl,(v_sp)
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
        ld a,c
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
; the list as it is now, at once; as long as the game's own screen is shown its own figures are on it: no sprite beside them
show_now: ld a,1
        ld (v_dirty),a
        ld a,(v_open)
        or a
neg_open EQU $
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

; the room stands drawn: the second screen gets its dots. Its colours come with the pass (sync), and only then h_loop shows it
room_stands:
        nextreg 0x51,PG_B7
        ld hl,HW_SCREEN
        ld de,SLOT1
        ld bc,HW_SCREEN_SIZE
        ldir
        call survey
        ld a,2
        ld (state),a
neg_early EQU $ + 3
        nextreg 0x69,0                          ; not-address: still the game's own screen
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
xorkey: push hl
        call forget                             ; the scenery changes: no cut copy holds
        pop hl
        ld e,(hl)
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
; (not while the game's own screen is shown, its figures on it: the flash of a new room comes before its first pass)
flush:  ld a,(v_open)
        or a
neg_flush EQU $
        ret z
        ld a,(v_dirty)
        or a
        ret z
draw:   xor a
        ld (v_dirty),a
        ld hl,v_stamp
        inc (hl)
        xor a
        ld (v_n),a
        ld (v_depth),a
        ld (v_ncut),a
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
        ld (v_piece),de
        call putc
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
        call putc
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
        call newplace                           ; -> C = L = the place
        pop de
        ld a,c
        add a,a
        ld l,a
        ld h,id_of >> 8
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,slot_of
        add hl,de
        ld (hl),c
        call source                             ; -> HL = its 128 bytes
        jr upload
; -> C = a place no sprite on show and none of this draw uses (the piece or the cut copy in it forgotten)
newplace:
        ld a,(v_stamp)
        ld b,a
        dec a
        ld c,a
        ld d,0                                  ; places looked at
        ld a,(v_hand)
newplace_s:  inc a
        and 127
        ld l,a
        ld h,used >> 8
        ld a,(hl)
        cp b
        jr z,newplace_busy
        cp c
        jr nz,newplace_free
newplace_busy: inc d
        jp p,newplace_on
        ld c,b                                  ; a full round: only this draw's places are held
newplace_on:   ld a,l
        jr newplace_s
newplace_free: ld a,l
        ld (v_hand),a
        ld (hl),b
        ld c,a
        add a,a
        ld l,a
        ld h,id_of >> 8
        ld e,(hl)
        ld (hl),0xFF
        inc hl
        ld d,(hl)
        ld (hl),0xFF
        ld a,d
        cp 0xFF                                 ; not-address: the place was empty or held a cut copy
        jr z,newplace_new
        ld hl,slot_of
        add hl,de
        ld (hl),0xFF
newplace_new:  nextreg 0x51,PG_B7
        call keyat
        inc hl
        ld (hl),0xFF                            ; no key
        ld l,c
        ret
; C = a place -> HL = its key
keyat:  ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        ld de,CKEY
        add hl,de
        ret
; DE = a piece -> its page at slot 1, HL = its 128 bytes
source: ld a,e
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
        ret
; HL = 128 bytes, C = the place -> the pattern memory, A = the place
upload: ld a,c
        rrca                                    ; place / 2, the odd one's half in bit 7
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
upload_o:     outinb
        djnz upload_o
        pop bc
        ld a,c
        ret

; ---- scenery in front ------------------------------------------------------------------------------------------
; The game keeps two colours a room (P1, P2) from its painter: those cells are scenery, and a figure's dots XORed into them are seen
; only as part of it. Such a cell hides the figure whole where its drawing is stuff (water, bricks, rock), by its own dots where it
; is lines, and not at all where it is empty. A sprite over such a cell is a copy of its piece with those dots taken out.
; DE = a piece, v_sx, v_sy: the sprite put
putc:   ld a,(v_anyfront)
        or a
neg_front EQU $
        jr z,putc_whole
        call near
        ld de,(v_piece)
        or a
        jr z,putc_whole
        ld hl,v_ncut
        inc (hl)
        dec a
        ret nz                                  ; wholly behind the scenery: no sprite
        call cutpat
        jr putc_slot
putc_whole:    ld de,(v_piece)
        call pattern                            ; DE = the piece -> A = its place
putc_slot:     ld (v_slot),a
        jp put
; the cells under the sprite: A = 0 none is in front, 1 it is cut, 2 nothing of it is left. v_rows: three rows of three cells,
; bit 2 the left one; v_two: a cell that hides by its own dots is among them
near:   nextreg 0x51,PG_B7
        ld hl,(v_sx)                            ; x + 32
        ld a,l
        and 7
        ld (v_ox),a
        srl h
        rr l
        srl l
        srl l
        ld a,l
        sub 4
        ld (v_cx),a
        ld a,(v_sy)                             ; y + 32
        ld c,a
        and 7
        ld (v_oy),a
        ld a,c
        rrca
        rrca
        rrca
        and 31
        sub 4
        ld c,a                                  ; C = row
        xor a
        ld (v_two),a
        ld ix,v_rows
        ld b,3
near_r:       ld d,0
        ld a,c
        cp 18                                   ; not-address: the play area's rows
        jr nc,near_put
        rrca
        rrca
        rrca
        ld e,a                                  ; E: the row turned, its low bits on top
        and 7
        add a,FMAP >> 8
        ld h,a
        ld a,e
        and 0xE0
        ld l,a                                  ; HL = the row's classes
        ld a,(v_cx)
        ld e,a
        call near_cell
        call near_cell
        call near_cell
near_put:     ld (ix+0),d
        inc ix
        inc c
        djnz near_r
        ld a,(v_ox)                             ; cells the sprite does not reach do not count
        or a
        ld e,7                                  ; E = a row wholly reached
        jr nz,near_oy
        ld e,6
near_oy:      ld hl,v_rows
        ld a,(hl)
        and e
        ld (hl),a
        ld b,a                                  ; B = row 0
        inc hl
        ld a,(hl)
        and e
        ld (hl),a
        ld c,a                                  ; C = row 1
        inc hl
        ld a,(v_oy)
        or a
        jr z,near_no3
        ld a,(hl)
        and e
near_no3:     ld (hl),a
        ld d,a                                  ; D = row 2
        or b
        or c
        ret z
        ld a,(v_two)
        or a
        jr nz,near_cut
        ld a,b
        cp e
        jr nz,near_cut
        ld a,c
        cp e
        jr nz,near_cut
        ld a,(v_oy)
        or a
        ld a,2
        ret z
        ld a,d
        cp e
        ld a,2
        ret z
near_cut:     ld a,1
        ret
; HL = the row's classes, E = a column: its bit into D
near_cell:
        sla d
        ld a,e
        inc e
        cp 32
        ret nc
        push hl
        add a,l
        ld l,a
        ld a,(hl)
        pop hl
        or a
        ret z
        set 0,d
        dec a
        ret z
        ld (v_two),a
        ret
; DE = a piece over a front cell -> A = the place of its cut copy. The key: where only whole cells hide, the dots in the cell and
; which cells (the same copy serves wherever that repeats); where a cell's own dots hide, the place on the screen
cutpat: ld a,(v_two)
        or a
        jr z,cut_rel
        ld a,(v_sx + 1)
        and 1
        rrca
        rrca
        rrca                                    ; bit 5
        or 0x80
        or d
        ld d,a
        ld (v_key),de
        ld a,(v_sx)
        ld (v_key + 2),a
        ld a,(v_sy)
        ld (v_key + 3),a
        jr cut_look
cut_rel:      ld a,(v_rows)                     ; three rows alike: the line in the cell does not matter
        ld hl,v_rows + 1
        cp (hl)
        jr nz,cut_rel_oy
        inc hl
        ld a,(v_oy)
        or a
        jr z,cut_rel_oy
        ld a,(v_rows)
        cp (hl)
        jr nz,cut_rel_oy
        ld (hl),0
        xor a
        ld (v_oy),a
cut_rel_oy:   ld a,(v_rows + 1)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(v_rows)
        or l
        ld l,a                                  ; rows 0 and 1
        ld a,(v_rows + 2)
        rrca
        rrca
        ld h,a
        and 0xC0
        or l
        ld (v_key + 3),a
        ld a,h
        and 1                                   ; row 2's left cell: the ninth bit
        rlca
        rlca
        or d
        ld d,a
        ld (v_key),de
        ld a,(v_oy)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(v_ox)
        or l
        ld (v_key + 2),a
cut_look:     ld hl,v_key                       ; HL = where the key may be found: a place by its sum, or the one beside it
        ld a,(hl)
        rlca
        inc hl
        xor (hl)
        rlca
        rlca
        inc hl
        xor (hl)
        rlca
        inc hl
        xor (hl)
        and 63
        add a,HTAB & 255
        ld l,a
        ld h,HTAB >> 8
        ld (v_hash),hl
        call cut_try
        ret z
        ld hl,(v_hash)
        ld a,l
        add a,64
        ld l,a
        call cut_try
        ret z
        jr cut_make
; HL = an entry of HTAB -> Z and A = the place, its copy this key's; else NZ
cut_try:      ld a,(hl)
        and 127
        ld c,a
        call keyat
        ld de,v_key
        ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
neg_cache EQU $
        ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        ret nz
        ld l,c
        ld h,used >> 8
        ld a,(v_stamp)
        ld (hl),a
        ld a,c
        cp a                                    ; Z
        ret
cut_make:     call newplace
        ld hl,(v_hash)                          ; the new copy stands first, the one that stood there beside it
        ld b,(hl)
        ld (hl),c
        ld a,l
        add a,64
        ld l,a
        ld (hl),b
        call keyat
        ex de,hl
        ld hl,v_key
        push bc
        ld bc,4
        ldir
        pop bc
        push bc
        ld de,(v_piece)
        call source
        ld de,buf
        ld bc,128
        ldir
        nextreg 0x51,PG_B7
        ld hl,buf
        ld a,(v_two)
        or a
        jr nz,cut_dots
        ld ix,v_rows                            ; each row's 16 dots, once
        push iy                                 ; the list's entry
        ld iy,v_m3
        call rowmask
        call rowmask
        call rowmask
        pop iy
        ld hl,buf
        ld a,(v_oy)
        ld c,a                                  ; C = the line in the cells, from the top row's first
        ld b,16
cut_rows:     ld a,c
        rrca
        rrca
        and 6
        ld e,a
        ld d,0
        push hl
        ld hl,v_m3
        add hl,de
        ld d,(hl)
        inc hl
        ld e,(hl)
        pop hl
        call cut16
        inc c
        djnz cut_rows
        jr cut_up
cut_dots:     ld a,(v_sy)
        sub 32                                  ; above the screen wraps past the play area: not cut
        ld c,a                                  ; C = the screen's line
        ld b,16
cut_line:     ld de,0
        ld a,c
        cp 144                                  ; not-address: the play area's lines
        jr nc,cut_put
        push bc
        push hl
        call frontline                          ; -> DE = the dots hidden, the left one first
        pop hl
        pop bc
cut_put:      call cut16
        inc c
        djnz cut_line
cut_up:       pop bc
        ld hl,buf
        jp upload
; IX = a row's three cells, IY = where its 16 dots go: both move on
rowmask:      ld a,(ix+0)
        inc ix
        rrca
        rrca
        rrca                                    ; the left cell's bit in the carry
        ld e,a
        sbc a,a
        ld h,a                                  ; H = its 8 dots
        ld a,e
        rlca
        ld e,a
        rlca                                    ; the middle one's
        sbc a,a
        ld l,a
        rlc e                                   ; the right one's in the carry
        rlc e
        sbc a,a
        ld c,a
        ex de,hl                                ; D = left, E = middle
        ld h,e
        ld a,(v_ox)
        ld b,a
        bsla de,b
        ld (iy+0),d
        ld d,h
        ld e,c
        bsla de,b
        ld (iy+1),d
        inc iy
        inc iy
        ret
; DE = 16 dots hidden: 8 bytes at HL
cut16:        ld a,d
        or e
        jr z,cut16_skip
        push bc
        call cut8
        ld d,e
        call cut8
        pop bc
        ret
cut16_skip:   ld de,8
        add hl,de
        ret
; D = 8 dots hidden: 4 bytes at HL, two dots each
cut8:   ld b,4
cut8_b:       ld a,(hl)
        rl d
        jr nc,cut8_r
        and 0x0F
cut8_r:       rl d
        jr nc,cut8_s
        and 0xF0
cut8_s:       ld (hl),a
        inc hl
        djnz cut8_b
        ret
; C = a line of the play area -> DE = which of the 16 dots from the sprite's left edge are hidden
frontline:
        ld a,c
        and 0xC0
        rrca
        rrca
        rrca
        ld b,a
        ld a,c
        and 7
        or b
        or SLOT1 >> 8
        ld h,a
        ld a,c
        and 0x38
        add a,a
        add a,a
        ld l,a                                  ; HL = the line in the second screen, its column 0
        ld a,c
        rrca
        rrca
        rrca
        and 31
        ld b,a                                  ; row
        rrca
        rrca
        rrca
        and 0x07
        add a,FMAP >> 8
        ld d,a
        ld a,b
        rrca
        rrca
        rrca
        and 0xE0
        ld e,a                                  ; DE = the row's classes
        ld a,(v_cx)
        ld c,a
        call frontcol
        ld (v_m),a
        inc c
        call frontcol
        ld (v_m + 1),a
        inc c
        call frontcol
        ld (v_m + 2),a
        ld a,(v_sx)
        and 7
        ld b,a
        ld a,(v_m)
        ld d,a
        ld a,(v_m + 1)
        ld e,a
        bsla de,b
        ld h,d
        ld a,(v_m + 1)
        ld d,a
        ld a,(v_m + 2)
        ld e,a
        bsla de,b
        ld e,d
        ld d,h
        ret
; C = a column, HL = the line at column 0, DE = the row's classes at column 0 -> A = the dots hidden in that cell
frontcol:
        ld a,c
        cp 32
        jr nc,frontcol_0
        push hl
        push de
        ld a,e
        or c
        ld e,a
        ld a,l
        or c
        ld l,a
        ld a,(de)
        or a
        jr z,frontcol_end
        dec a
        jr nz,frontcol_dots
        ld a,0xFF
        jr frontcol_end
frontcol_dots:    ld a,(hl)
frontcol_end:     pop de
        pop hl
        ret
frontcol_0:       xor a
        ret
; the classes of the room that stands: every cell of the play area (slot 1 = the second screen, just copied)
survey: xor a
        ld (v_anyfront),a
        ld c,0                                  ; row
survey_r:     ld e,0                                  ; column
survey_c:     call classify
        inc e
        ld a,e
        cp 32
        jr c,survey_c
        inc c
        ld a,c
        cp 18                                   ; not-address: the play area's rows
        jr c,survey_r
forget: nextreg 0x51,PG_B7                      ; no cut copy holds
        ld hl,CKEY + 1
        ld de,4
        ld b,128
forget_n:     ld (hl),0xFF
        add hl,de
        djnz forget_n
        ret
; C = row, E = column: the cell's class by its colour and its dots on the second screen
classify:
        ld h,0
        ld l,c
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        or e
        ld l,a                                  ; HL = the cell's number
        push hl
        ld a,h
        or HW_ATTR >> 8                         ; the game's colours: a protected cell's are never painted
        ld h,a
        ld a,(hl)
        ld hl,P1
        cp (hl)
        jr z,classify_front
        inc hl
        cp (hl)
neg_colour EQU $
        jr z,classify_front
        xor a
        jr classify_put
classify_front:
        ld a,c
        and 0x18
        or SLOT1 >> 8
        ld h,a
        ld a,c
        and 7
        rrca
        rrca
        rrca
        or e
        ld l,a                                  ; HL = the cell's top line
        ld d,0                                  ; its dots
        ld b,8
classify_l:   ld a,(hl)
classify_b:   add a,a
        jr nc,classify_z
        inc d
classify_z:   or a
        jr nz,classify_b
        inc h
        djnz classify_l
        ld a,d
        or a
        jr z,classify_put
        ld (v_anyfront),a
        cp DENSE
neg_dense EQU $ - 1
        ld a,1
        jr nc,classify_put
        inc a
classify_put:  pop hl
        push de
        ld de,FMAP
        add hl,de
        pop de
        ld (hl),a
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
marks_row:   nextreg 0x51,PG_WORK                  ; the list
        push hl
        ld b,d
marks_cell:  ld a,h
        sub 0x58                                ; not-address: outside the colours
        cp 3
        jr nc,marks_skip
        cp 2                                    ; below the play area: the panel's colours are the game's
        jr c,marks_in_play
        ld a,l
        cp NCELL & 255
        jr nc,marks_skip
marks_in_play: ld a,(P1)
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
neg_marks EQU $ + 1
        ld de,marklist + 2 * MARKS
        or a
        sbc hl,de
        pop hl
        jr c,mark_room
        ld a,1                                  ; no room left (cannot be: the verify fails by this name)
        ld (v_over),a
        ret
mark_room:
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
sync:   nextreg 0x51,PG_WORK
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
        nextreg 0x51,PG_B7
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
        ld b,h
        ld c,l                                  ; BC = the cells held
        ex de,hl
        nextreg 0x51,PG_WORK
sync_back:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,mine                              ; what the cell held: the paint
        add hl,de
        ld a,(hl)
        ld hl,HW_ATTR
        add hl,de
        ld (hl),a
        pop hl
        dec bc
        ld a,b
        or c
        jr nz,sync_back
        nextreg 0x51,PG_B7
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
        ld a,(HSTACK - 1)                       ; row
        ld c,a
        ld a,(HSTACK - 4)                       ; column
        ld e,a
        nextreg 0x51,PG_B7
        call classify                           ; the bag is gone: its cell hides nothing now
        call forget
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
        call show_now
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

gone:   xor a
        ld (v_anyfront),a
        ld (v_open),a
        ld hl,list
        ld de,list + 1
        ld bc,NENT * ENTRY - 1
        ld (hl),0
        ldir
        ld hl,flags
        ld de,flags + 1
        ld bc,NCELL - 1
        ld (hl),0
        ldir
        ld hl,marklist
        ld (v_mend),hl
        nextreg 0x69,0                          ; not-address: the game's own screen
        jp draw

; ---- once a pass -----------------------------------------------------------------------------------------------------
h_loop: HOOK
        ld hl,(v_sp)
        ld a,(hl)                               ; the site
        cp (SITE_LOCAL_STEP_WAIT + 3) & 255
        jr z,h_step
        cp (SITE_LOCAL_JUMP_START + 3) & 255
        jr z,h_jump
neg_loop EQU $
        call refresh
        ld hl,SITE_LOCAL_LOOP_READ
        jp go
; ---- once a step of a jump or a fall: the game moves everything there in loops of their own, many steps without its main loop. The
; wait of such a step, where all its figures are drawn and painted (the site shares the entry of the pass: the ROM's zeros are full)
h_step:
        ld a,(iy+15)                            ; the displaced instruction: LD B,(IY+15)
        ld (HSTACK - 3),a
neg_step EQU $
        call refresh
        ld a,D_STEP
        jp exit
; ---- the head of a jump's loop: the main loop comes here from its rides' step without a pass (also straight after a fall), and
; the figures move twice more before the loop's first wait
h_jump:
        ld (iy+23),2                            ; the displaced instruction
neg_jump EQU $
        call flush                              ; the sprites alone: colours and panel come at the step's wait
        ld a,D_JUMP
        jp exit
; the second screen's colours, the sprites, a quarter of the panel; shown
refresh: ld a,(state)
        cp 2
        ret nz
        call sync
        ld a,1
        ld (v_open),a                           ; it is shown below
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
        ret

; ---- the death splash: shown on the game's own screen ----------------------------------------------------------------
h_splash: HOOK
        call flush
        nextreg 0x69,0                          ; not-address: the game's own screen
        xor a
        ld (v_open),a                           ; until the next pass shows the second screen again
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
v_open:  db 0                                   ; the second screen is on show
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
v_over:  db 0                                   ; the list was full (never: MARKS)
v_anyfront: db 0
v_piece: dw 0
v_cx:    db 0
v_ox:    db 0
v_oy:    db 0
v_two:   db 0
v_rows:  ds 3
v_hash:  dw 0
v_m3:    ds 6
v_ncut:  db 0
v_other: db 0
v_key:   ds 4
v_m:     ds 3
k_new:   ds 7
k_old:   ds 7
buf:     ds 200                          ; here: it fills part of the way to the next 256
        ALIGN 256
used:    ds 256                                 ; per place: the draw that used it last
id_of:   ds 256, 0xFF                           ; per place: its piece
slot_of: ds 640, 0xFF                           ; per piece: its place
list:    ds NENT * ENTRY
        ds 64
HSTACK:
flags:   ds NCELL
mine:    ds NCELL
under:   ds NCELL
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

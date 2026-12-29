; Bobby Bearing (The Edge 1986, 48K code): the balls and marks as hardware sprites, the room on the ULA.
;
; The game composes every pass in a buffer (192 lines of 32 bytes) from a depth-sorted list and copies
; rectangles of it to the screen. Its ball plotter is skipped; the hook puts the ball into a second,
; 4 bits a pixel buffer instead (the pixel is the sprite's palette index), front scenery clears what it
; covers, and every rectangle the game copies to the screen is copied to a second screen as well: what a
; pass does not copy keeps its old figure, as on the original's screen. When the rectangles are on the
; screen, every 16 x 16 tile of the second screen that changed gets a new sprite.
;
; Speed: only figure boxes are worked on. Two lists hold them (figures of the pass in the buffer, figures
; on the second screen), and scenery, copies and cells touch only what a box and they have in common. The
; figures lie ready in the .nex in their colours, at an even and an odd dot (nexclash/bobby_bearing.py
; figure_pages), so a ball is one copy; the rare cases (crushed, cut by an edge) are drawn dot by dot.
; Pace: the loop has no clock, so the hooks keep a running account (v_owe): what each took, less the
; plot of a ball left out. The copy pays it: it does as many character rows of the game's rectangle at
; 28 MHz as are owed and leaves the others to the game. OWE_ values: measured in the simulator, 8 T each.
;
; Code: alt ROM image 1 (0x2100-). While a hook works: MMU slot 0 = a page of the second buffer or screen
; (128 bytes a line, 64 lines a page), slot 5 = a page of the figures or the second screen, slot 2 = the
; hooks' state page (the ULA still shows bank 5, and the game's interrupt, in RAM at 0xFB08, touches none
; of the slots). Interrupts are off meanwhile; one that came then is taken at the hook's exit (hlib_late.asm), so that
; the game's sound ticks keep their count. Region: first line + 32, end line + 32, first byte, end byte.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"

BUFPG   EQU 28                  ; three pages of the second buffer
SCRPG   EQU 32                  ; three pages of the second screen
STPG    EQU 31                  ; the state page (the NEX holds both, empty)
FIGPG   EQU 35                  ; five pages of figures: 28 pictures of 2 x 144 bytes a page, the marks behind the last ones
FIGMARK EQU 0x1200              ; not-address: the marks in the fifth page: 2 x 2 x 180 bytes
VIEW    EQU SITE_LOCAL_VIEW_BUFFER
MAXBOX  EQU 12                  ; figures a pass (the game shows at most five and a mark); more share the last box
MAXSBOX EQU 16                  ; the same on the second screen
SCANBOX EQU 8                   ; from so many boxes on, a tile is looked at before it gets a sprite
RETPLOT EQU SITE_LOCAL_PLOT_RETURN
RETCRUSH EQU SITE_LOCAL_CRUSH_RETURN

ST      EQU HW_SCREEN
v_inpass EQU ST+0
v_nbox  EQU ST+1                ; figures of this pass (0 outside a pass)
v_nold  EQU ST+2                ; figures of the last pass, still in the buffer
v_nsb   EQU ST+3                ; boxes on the second screen
v_bob   EQU ST+4                ; 2 bytes: line, column of Bobby's own entry
v_live  EQU ST+6                ; tiles with a sprite
v_nd    EQU ST+7                ; tiles changed
v_kind  EQU ST+8
v_off   EQU ST+9                ; 2
v_w     EQU ST+11
v_h     EQU ST+12
v_row   EQU ST+13               ; 2, signed
v_col   EQU ST+15
v_cnt   EQU ST+16
v_vo    EQU ST+17               ; outline, inside, body of the kind: high nibble form ...
v_vf    EQU ST+18
v_vp    EQU ST+19
v_vol   EQU ST+20               ; ... and low nibble form
v_vfl   EQU ST+21
v_vpl   EQU ST+22
v_i     EQU ST+23
v_tx    EQU ST+24
v_ty    EQU ST+25
v_nfree EQU ST+26               ; free patterns
v_nsh   EQU ST+27               ; sprites to show, to hide
v_nhd   EQU ST+28
v_scan  EQU ST+29
v_pg    EQU ST+30               ; the page on show in slot 0
v_base  EQU ST+31
v_sx    EQU ST+32               ; slice: first byte, bytes
v_sw    EQU ST+33
v_img   EQU ST+34
v_last  EQU ST+36               ; 2: line, column of the last entry that was not the question mark
v_ps    EQU ST+38
HLIB_V_LATE EQU ST+44             ; 2: the lines left to the frame interrupt when a hook began (hlib_late.asm)
v_owe   EQU ST+40               ; 2, signed: time the hooks still owe the game, in 8 T of 3.5 MHz
v_boxes EQU ST+0x40             ; MAXBOX regions
v_sbox  EQU ST+0x80             ; MAXSBOX regions
r_y0    EQU ST+0xC0             ; the region asked about
r_y1    EQU ST+0xC1
r_x0    EQU ST+0xC2
r_x1    EQU ST+0xC3
i_y0    EQU ST+0xC8             ; what it has in common with a box
i_y1    EQU ST+0xC9
i_x0    EQU ST+0xCA
i_x1    EQU ST+0xCB
v_splane EQU ST+0x200           ; 20 rows of 8 bytes: solid (1 spare byte each side)
v_iplane EQU ST+0x300           ; not-address: the ink plane, a page on
KINDTAB EQU ST+0x400            ; 4 kinds x 3: body, inside, outline (palette indices; 0 = not drawn)
v_free  EQU ST+0x480            ; not-address: 128 free patterns (the .nex holds them all)
v_dirty EQU ST+0x500            ; not-address: 16 across x 12 down: 1 = the tile is in the list of changed ones
v_slot  EQU ST+0x600            ; not-address: the tile's sprite + 1
v_dl    EQU ST+0x700            ; not-address: the changed tiles
KEEPTAB EQU ST+0x800            ; not-address: 4 x 256: what 8 dots of scenery leave of each byte (2 dots) of a figure
MASKS   EQU ST+0xC00            ; not-address: 6 x 256: 0xF where a figure has no dot: ball, question mark, arrow, even and odd
v_shl   EQU ST+0x1300           ; not-address: tile, sprite
v_hdl   EQU ST+0x1400           ; not-address: sprites

OWE_PASS EQU 62                 ; a pass, with the entries' hooks (without the boxes to clear)
OWE_WIPE EQU 38                 ; a box cleared in the buffer
OWE_BALL EQU -407               ; a ball: its copy less the game's plot
OWE_OVER EQU 90                 ; ... over another figure
OWE_SLOW EQU 1800               ; ... dot by dot
OWE_SCEN EQU 40                 ; a scenery picture looked at
OWE_CUT EQU 60                  ; ... that cuts a figure
OWE_COPY EQU 55                 ; a rectangle
OWE_CLEAR EQU 55                ; ... a box on the second screen cleared for it
OWE_FIG EQU 85                  ; ... a figure copied
OWE_END EQU 20                  ; the sprites of a pass
OWE_TILE EQU 46                 ; ... a tile
OWE_MAX EQU 4000                ; not-address: no more than this is paid back
OWE_MIN EQU -500                ; and no more than this is kept in hand

        ORG 0x2100              ; not-address: alt ROM image 1

; ---------------------------------------------------------------- entry / exit
F_HL    EQU 2                   ; the caller's registers from IX on
F_DE    EQU 4
F_BC    EQU 10
F_AF    EQU 12
F_SP    EQU 14
        MACRO ENTER             ; everything kept; IX = the frame
        push af
        push bc
        HLIB_IFF_DI
        push af
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        nextreg 0x07,3
        nextreg 0x52,STPG
        call hlib_late_mark     ; at 28 MHz: what comes from here on is taken at the exit
        and 3
        push af
        push de
        push hl
        push ix
        ld ix,0
        add ix,sp
        ENDM
        MACRO LEAVE
        nextreg 0x52,STPG       ; some hooks leave with the game's page back at slot 2 already
        call hlib_late_due      ; CF: the frame interrupt came while they were off
        nextreg 0x52,10
        pop ix
        pop hl
        pop de
        jr c,.late
        pop af
        nextreg 0x07,a
        pop af
        HLIB_IFF_EI
        pop bc
        pop af
        jp .done
.late:  pop af
        nextreg 0x07,a
        pop af
        jp po,.off              ; the caller's interrupts off: none to take
        pop bc
        pop af
        push .done
        jp hlib_late_take       ; the game's routine, at the game's speed, then on at .done with interrupts on
.off:   pop bc
        pop af
.done:
        ENDM
        MACRO OWE what              ; HL lost
        ld hl,(v_owe)
        add hl,what
        ld (v_owe),hl
        ENDM
        MACRO SLOTS             ; slots 0 and 5 as the game has them
        nextreg 0x50,0xFF
        nextreg 0x55,5
        ENDM

; ---------------------------------------------------------------- the pass begins
e_pass:
        ENTER
        OWE OWE_PASS
        call clear_boxes
        ld a,1
        ld (v_inpass),a
        SLOTS
        LEAVE
        ld de,SITE_LOCAL_SAVE_WORK
        jp SITE_LOCAL_PASS_BEGIN+3

clear_boxes:                    ; wipe the figures of the pass before from the second buffer
        ld a,(v_nbox)
        or a
        jr nz,cb_n
        ld a,(v_nold)
        or a
        ret z
cb_n:   ld b,a
        ld hl,v_boxes
cb_box: push bc
        ld de,i_y0
        ldi
        ldi
        ldi
        ldi
        push hl
        OWE OWE_WIPE
        ld a,BUFPG
        call clear_reg
        pop hl
        pop bc
        djnz cb_box
        xor a
        ld (v_nbox),a
        ld (v_nold),a
        ret

; ---------------------------------------------------------------- regions
isect:                          ; HL = a box: i_ = what r_ and it have in common; carry = nothing. HL on by 3
        ld de,r_y0
        ld a,(de)
        cp (hl)
        jr nc,is_1
        ld a,(hl)
is_1:   ld b,a                  ; the later start
        inc l
        inc e
        ld a,(de)
        cp (hl)
        jr c,is_2
        ld a,(hl)
is_2:   ld c,a                  ; the earlier end
        inc l
        inc e
        ld a,b
        cp c
        jr nc,is_no
        ld (i_y0),bc            ; (C first: put right below)
        ld a,(de)
        cp (hl)
        jr nc,is_3
        ld a,(hl)
is_3:   ld b,a
        inc l
        inc e
        ld a,(de)
        cp (hl)
        jr c,is_4
        ld a,(hl)
is_4:   ld c,a
        ld a,b
        cp c
        ccf
        ret c
        ld a,c
        ld (i_x1),a
        ld a,b
        ld (i_x0),a
        ld bc,(i_y0)
        ld a,b
        ld (i_y0),a
        ld a,c
        ld (i_y1),a
        or a
        ret
is_no:  inc l
        scf
        ret

reg_at:                         ; line i_y0, byte v_sx -> HL = place in its page, A = the page's number 0-2
        ld a,(i_y0)
        sub 32
        ld e,a
        and 63
        srl a                   ; line * 128
        ld h,a
        ld a,0
        rra
        ld l,a
        ld a,(v_sx)
        or l
        ld l,a
        ld a,e
        rlca
        rlca
        and 3
        ret

slice:                          ; the next up to 32 bytes across: v_sw; Z or carry = none left
        ld a,(i_x1)
        ld hl,v_sx
        sub (hl)
        ret z
        ret c
        cp 33
        jr c,sl_1
        ld a,32
sl_1:   ld (v_sw),a
        or a
        ret

clear_reg:                      ; region i_ of the pages from A on: empty
        ld (v_base),a
        push ix
        ld a,(i_x0)
        ld (v_sx),a
cr_sl:  call slice
        jp z,cr_out
        jp c,cr_out
        ld a,(v_sw)
        ld e,a
        ld d,0
        ld hl,cr_end
        or a
        sbc hl,de
        sbc hl,de
        push hl
        pop ix                  ; IX = into the row of writes
        call reg_at
        ld de,(v_base)
        add a,e
        ld (v_pg),a
        nextreg 0x50,a
        ld a,(v_sw)
        ld e,a
        ld a,128
        sub e
        ld e,a
        ld d,0                  ; DE = to the next line
        ld bc,(i_y0)            ; C = first, B = end
        ld a,b
        sub c
        ld b,a
        xor a
cr_row: jp (ix)
        DUP 32
        ld (hl),a
        inc hl
        EDUP
cr_end: add hl,de
        bit 5,h
        jr nz,cr_page
cr_next:djnz cr_row
        ld a,(v_sw)
        ld hl,v_sx
        add a,(hl)
        ld (hl),a
        jp cr_sl
cr_page:ld hl,v_pg              ; line 64 of a page: the next page, its first line
        inc (hl)
        ld a,(hl)
        nextreg 0x50,a
        ld a,(v_sx)
        ld l,a
        ld h,0
        xor a
        jr cr_next
cr_out: pop ix
        ret

copy_reg:                       ; region i_ from the second buffer (slot 0) to the second screen (slot 5)
        push ix
        push iy
        ld a,(i_x0)
        ld (v_sx),a
cg_sl:  call slice
        jp z,cg_out
        jp c,cg_out
        ld a,(v_sw)
        ld e,a
        ld d,0
        ld hl,cg_end
        or a
        sbc hl,de
        sbc hl,de
        push hl
        pop ix
        call reg_at
        ld (v_pg),a
        add a,BUFPG
        nextreg 0x50,a
        add a,SCRPG-BUFPG
        nextreg 0x55,a
        ld bc,(i_y0)
        ld a,b
        sub c
        ld iyl,a
cg_row: ld a,h
        or 0xA0
        ld d,a
        ld e,l
        ld bc,128               ; what is left of it after the copies leads to the next line
        jp (ix)
        DUP 32
        ldi
        EDUP
cg_end: add hl,bc
        bit 5,h
        jr nz,cg_page
cg_next:dec iyl
        jr nz,cg_row
        ld a,(v_sw)
        ld hl,v_sx
        add a,(hl)
        ld (hl),a
        jp cg_sl
cg_page:ld hl,v_pg
        inc (hl)
        ld a,(hl)
        add a,BUFPG
        nextreg 0x50,a
        add a,SCRPG-BUFPG
        nextreg 0x55,a
        ld a,(v_sx)
        ld l,a
        ld h,0
        jr cg_next
cg_out: pop iy
        pop ix
        ret

add_box:                        ; HL = a region, DE = a list, BC = its count's address, A = room for: one more box
        push hl
        ld l,a
        ld a,(bc)
        cp l
        jr nc,ab_full
        inc a
        ld (bc),a
        dec a
        add a,a
        add a,a
        add de,a
        pop hl
        ldi
        ldi
        ldi
        ldi
        ret
ab_full:dec a                   ; no room: the last box grows
        add a,a
        add a,a
        add de,a
        pop hl
        ld b,2
ab_l:   ld a,(de)
        cp (hl)
        jr c,ab_1
        ld a,(hl)
        ld (de),a
ab_1:   inc hl
        inc de
        ld a,(de)
        cp (hl)
        jr nc,ab_2
        ld a,(hl)
        ld (de),a
ab_2:   inc hl
        inc de
        djnz ab_l
        ret

split:                          ; DE = buffer offset -> v_row (line), v_col (byte)
        ld a,e
        and 31
        ld (v_col),a
        ld b,5
sp_l:   srl d
        rr e
        djnz sp_l
        ld (v_row),de
        ret


chunk:                          ; HL = line (signed), C = byte column -> HL = address in slot 0; carry = outside
        ld a,h
        or a
        jr nz,ch_no
        ld a,l
        cp 192
        jr nc,ch_no
        ld a,c
        cp 32
        jr nc,ch_no
        ld a,l
        rlca
        rlca
        and 3
        add a,BUFPG
        nextreg 0x50,a
        ld a,l
        and 63
        srl a                   ; line * 128
        ld h,a
        ld a,0
        rra
        ld l,a
        ld a,c
        add a,a
        add a,a
        add a,l
        ld l,a
        or a
        ret
ch_no:  scf
        ret


; ---------------------------------------------------------------- a ball or a mark is plotted
e_ball:                         ; at LD DE,0xFF00: HL = place in the buffer, (SP) = the plotter's caller
        ENTER
        ld l,(ix+F_SP)
        ld h,(ix+F_SP+1)
        ld de,RETPLOT
        or a
        sbc hl,de
        jr z,b_ours
        add hl,de
        ld de,RETCRUSH
        or a
        sbc hl,de
        jp nz,b_game            ; the room builder's call: the game plots
b_ours:
        ld a,(v_inpass)
        or a
        jp z,b_game
        OWE OWE_BALL
        ld de,(SITE_LOCAL_ENTRY_PLACE)      ; E = line, D = column
        ld a,(SITE_LOCAL_ENTRY_SHIFT)
        ld c,a
        ld a,e
        cp 0xA8
        jr c,b_in               ; no ball of the panel is higher
        ld hl,panel_tab
        ld b,5
b_pan:  ld a,(hl)
        inc hl
        cp e
        jr nz,b_pn1
        ld a,(hl)
        cp d
        jr nz,b_pn1
        inc hl
        ld a,(hl)
        cp c
        dec hl
        jp z,b_panel            ; a ball of the panel stays on the ULA
b_pn1:  inc hl
        inc hl
        djnz b_pan
b_in:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,c
        ld d,a                  ; D = column in dots, E = line
        ; who it is, and which of the figures: C
        ld a,(SITE_LOCAL_ENTRY_PICTURE)
        ld c,a
        cp 0x20
        jr c,b_k0
        cp 0x40
        jr c,b_place
        cp 0x60
        ld b,2
        jr c,b_kind
        inc b
        cp 0xFF
        jr z,b_place
        ld c,0x80
        cp 0x6B
        jr z,b_kind
        inc c
        cp 0x6D
        jr z,b_kind
        ld c,0xFF               ; a picture that is not among the figures
        jr b_kind
b_place:                        ; a stunned or crushed ball: Bobby if it is at his own entry's place
        push de
        ld a,c
        inc a
        jr nz,b_cmp
        ld l,(ix+F_SP+4)        ; crushed: the plotter's line is up to 2 lower, so its place is read in the list:
        ld h,(ix+F_SP+5)        ; the walk keeps the next entry's address on the stack
        dec hl
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)
        ld a,d                  ; the game has moved it 4 to the left
        add a,4
        ld d,a
b_cmp:  ld hl,(v_bob)
        or a
        sbc hl,de
        pop de
        ld b,1
        jr nz,b_kind
        ld a,c
        inc a
        jr z,b_k0
        ld a,c                  ; his brothers' pictures in his own colours
        add a,0x40
        ld c,a
b_k0:   ld b,0
b_kind: ld a,b
        ld (v_kind),a
        ld a,c
        ld (v_img),a
        inc a
        jp z,b_slow
        ld hl,(SITE_LOCAL_PLOT_SIZE)
        ld a,l
        cp 16
        jp nz,b_slow
        ld a,h
        cp 3
        jp nz,b_slow
        ; its box
        ld bc,0x1009            ; not-address: 16 lines, 9 bytes
        ld a,(v_img)
        rla
        jr nc,b_box
        ld bc,0x120A            ; not-address: a mark: its outline goes round it, 18 lines, 10 bytes
        ld a,d
        or a
        jp z,b_slow
        ld a,e
        or a
        jp z,b_slow
        dec d
        dec e
b_box:  ld a,e
        add a,32
        jp c,b_slow
        ld (r_y0),a
        add a,b
        jp c,b_slow
        ld (r_y1),a
        cp 225
        jp nc,b_slow
        ld a,d
        srl a
        ld (r_x0),a
        add a,c
        ld (r_x1),a
        cp 129
        jp nc,b_slow
        ; its picture
        ld a,(v_img)
        ld c,a
        bit 7,a
        jr nz,b_mark
        ld b,FIGPG
b_page: sub 28
        jr c,b_pg1
        inc b
        jr b_page
b_pg1:  add a,28
        ld c,MASKS>>8
        ld h,a
        add a,a
        bit 0,d
        jr z,b_ev
        inc a
        inc c
b_ev:   ld d,a
        ld e,144
        mul d,e
        jr b_have
b_mark: and 1
        add a,a
        bit 0,d
        jr z,b_mev
        inc a
b_mev:  ld d,a
        add a,(MASKS>>8)+2
        ld c,a
        ld e,180
        mul d,e
        ld hl,FIGMARK
        add hl,de
        ex de,hl
        ld b,FIGPG+4
b_have: ld a,d
        or 0xA0
        ld d,a                  ; DE = the picture in slot 5, B = its page, C = its mask's high byte
        ld a,b
        nextreg 0x55,a
        push bc
        push de
        ; is another figure of this pass under it?
        ld a,(v_nbox)
        or a
        jr z,b_alone
        ld b,a
        ld hl,v_boxes
b_look: push bc
        call isect
        pop bc
        jr nc,b_over
        inc l
        djnz b_look
b_alone:call b_dest
        pop de
        pop bc
        ex de,hl                ; HL = picture, DE = buffer
        push ix
        ld ix,bl_nine
        ld a,(v_img)
        rla
        ld a,16
        jr nc,bl_row
        ld ix,bl_ten
        ld a,18
bl_row: ld bc,128
        jp (ix)
bl_ten: ldi
bl_nine:DUP 9
        ldi
        EDUP
        ex de,hl
        add hl,bc
        ex de,hl
        bit 5,d
        jr nz,bl_page
bl_next:dec a
        jr nz,bl_row
        pop ix
        jp b_done
bl_page:push hl
        ld hl,v_pg
        inc (hl)
        push af
        ld a,(hl)
        nextreg 0x50,a
        ld a,(r_x0)
        ld e,a
        ld d,0
        pop af
        pop hl
        jr bl_next

b_over: OWE OWE_OVER
        call b_dest
        pop de
        pop bc
        ld b,c
        ld c,0                  ; BC = mask, DE = picture, HL = buffer
        push ix
        push iy
        ld ix,bm_nine
        ld iyh,119
        ld iyl,16
        ld a,(v_img)
        rla
        jr nc,bm_row
        ld ix,bm_ten
        ld iyh,118
        ld iyl,18
bm_row: jp (ix)
        MACRO MASKED
        ld a,(bc)
        and (hl)
        ex de,hl
        or (hl)
        ex de,hl
        ld (hl),a
        inc hl
        inc de
        inc c
        ENDM
bm_ten: MASKED
bm_nine:DUP 9
        MASKED
        EDUP
        ld a,iyh
        add hl,a
        bit 5,h
        jp nz,bm_page
bm_next:dec iyl
        jr nz,bm_row
        pop iy
        pop ix
b_done: ld hl,r_y0
b_keep: ld de,v_boxes
        ld bc,v_nbox
        ld a,MAXBOX
        call add_box
b_end:  SLOTS
        ; leave as the plotter does: B = bytes wide, C = 0, HL 32 x lines on, DE past the pictures, A the last byte, flags of DEC C -> 0
        ld bc,(SITE_LOCAL_PLOT_SIZE)      ; C = lines, B = bytes wide
        ld (ix+F_BC),0
        ld (ix+F_BC+1),b
        ld e,c
        ld d,32
        mul d,e
        ld l,(ix+F_HL)
        ld h,(ix+F_HL+1)
        add hl,de               ; HL past the last line
        ld (ix+F_HL),l
        ld (ix+F_HL+1),h
        ld d,b
        ld e,c
        mul d,e                 ; E = bytes of the picture
        ld d,SITE_LOCAL_SHIFT_BUFFER>>8
        ld (ix+F_DE),e
        ld (ix+F_DE+1),d
        ld a,b
        add a,-33               ; HL - 32 + wide - 1
        add hl,a
        dec h                   ; (add hl,a is unsigned)
        ld a,e
        add a,0x3F              ; the last byte's place in the mask
        ld e,a
        ld a,(de)
        cpl
        and (hl)
        ld b,a
        ld a,e
        sub 0x40
        ld e,a
        ld a,(de)
        or b
        ld (ix+F_AF+1),a
        ld (ix+F_AF),0x42       ; not-address: Z and N, as DEC C leaves them
        LEAVE
        ret

bm_page:ld hl,v_pg
        inc (hl)
        ld a,(hl)
        nextreg 0x50,a
        ld a,(r_x0)
        ld l,a
        ld h,0
        jp bm_next

b_dest: ld hl,(r_y0)            ; r_ -> HL = its place in the second buffer, mapped
        ld (i_y0),hl
        ld a,(r_x0)
        ld (v_sx),a
        call reg_at
        add a,BUFPG
        ld (v_pg),a
        nextreg 0x50,a
        ret

b_panel:OWE 30-OWE_BALL
b_game: LEAVE
        ld de,SITE_LOCAL_SHIFT_BUFFER
        jp SITE_LOCAL_BALL_PLOT+3

panel_tab:                      ; the five balls of the panel: line, column, shift
        db 0xA8,0x05,2
        db 0xA8,0x00,6
        db 0xB0,0x03,0
        db 0xAD,0x04,5
        db 0xAD,0x01,3

b_slow:                         ; crushed, cut by an edge, or not among the figures: dot by dot
        OWE OWE_SLOW
        ld a,(v_kind)
        ld c,a
        add a,a
        add a,c
        ld l,a
        ld h,KINDTAB>>8
        ld c,(hl)               ; body
        inc hl
        ld b,(hl)               ; inside
        inc hl
        ld a,(hl)               ; outline
        ld (v_vol),a
        swapnib
        ld (v_vo),a
        ld a,b
        ld (v_vfl),a
        swapnib
        ld (v_vf),a
        ld a,c
        ld (v_vpl),a
        swapnib
        ld (v_vp),a
        ld e,(ix+F_HL)
        ld d,(ix+F_HL+1)
        ld hl,0x10000-VIEW
        add hl,de
        ld (v_off),hl
        ld a,(SITE_LOCAL_PLOT_SIZE)
        ld (v_h),a
        ld a,(SITE_LOCAL_PLOT_SIZE+1)
        ld (v_w),a
        push ix
        call planes
        call draw
        pop ix
        ; its box, a line and a byte larger on every side, inside the buffer
        ld de,(v_off)
        call split              ; DE = line
        ld a,d
        or a
        jp nz,b_end
        ld a,e
        cp 192
        jp nc,b_end
        add a,32
        ld b,a
        cp 32
        jr z,bs_top
        dec a
bs_top: ld (r_y0),a
        ld a,(v_h)
        inc a
        add a,b
        jr c,bs_low
        cp 224
        jr c,bs_y1
bs_low: ld a,224
bs_y1:  ld (r_y1),a
        ld a,(v_col)
        ld b,a
        or a
        jr z,bs_left
        dec a
bs_left:add a,a
        add a,a
        ld (r_x0),a
        ld a,(v_w)
        inc a
        add a,b
        cp 32
        jr c,bs_x1
        ld a,32
bs_x1:  add a,a
        add a,a
        ld (r_x1),a
        jp b_done

planes:                         ; solid and ink of the picture into two planes with a blank row and byte round them
        ld hl,v_splane
        ld de,v_splane+1
        ld bc,0x1FF             ; not-address: the two planes less one
        ld (hl),0
        ldir
        ld a,(v_h)
        ld b,a
        ld hl,SITE_LOCAL_SHIFT_BUFFER
        ld de,v_splane+9
pl_row: push bc
        push de
        ld a,(v_w)
        ld b,a
pl_byte:ld c,(hl)               ; ink
        set 6,l
        ld a,(hl)               ; mask
        res 6,l
        or c
        ld (de),a               ; solid
        inc d
        ld a,c
        ld (de),a               ; ink (one page on)
        dec d
        inc hl
        inc de
        djnz pl_byte
        pop de
        ld a,8
        add de,a
        pop bc
        djnz pl_row
        ret

draw:                           ; lines -1 .. h, bytes -1 .. w of the box into the second buffer
        ld de,(v_off)
        call split
        ld hl,(v_row)
        dec hl
        ld (v_row),hl
        ld a,(v_col)
        dec a
        ld (v_col),a
        ld ix,v_splane          ; IX = the row's byte -1
        ld a,(v_h)
        add a,2
        ld (v_cnt),a
dr_row: ld a,(v_w)
        add a,2
        ld (v_i),a
        ld a,(v_col)
        ld (v_tx),a
        push ix
dr_byte:call masks              ; B = drawn, C = outline, D = inside, E = body
        ld a,b
        or a
        jr z,dr_next
        push bc
        push de
        ld hl,(v_row)
        ld a,(v_tx)
        ld c,a
        call chunk
        pop de
        pop bc
        jr c,dr_next
        call pixels
dr_next:inc ix
        ld hl,v_tx
        inc (hl)
        ld hl,v_i
        dec (hl)
        jr nz,dr_byte
        pop ix
        ld de,8
        add ix,de
        ld hl,(v_row)
        inc hl
        ld (v_row),hl
        ld hl,v_cnt
        dec (hl)
        jr nz,dr_row
        ret

masks:                          ; IX = the solid byte (the ink one 256 on)
        ld a,(v_i)
        ld l,a                  ; L = w + 2 for the first byte, 1 for the last
        ld a,(v_w)
        add a,2
        sub l
        ld h,a                  ; H = 0 for the first byte
        ; E = left neighbours, D = right neighbours of the 8 pixels
        ld b,(ix+0)             ; solid
        ld a,0
        cp h
        jr z,mk_nop             ; the first byte has no byte before it
        ld a,(ix-1)
mk_nop: rra                     ; carry = its last pixel
        ld a,b
        rra
        ld d,a                  ; D = the pixel to the left of each
        ld a,l
        dec a
        jr z,mk_non             ; the last byte has none after it (A = 0)
        ld a,(ix+1)
mk_non: rla                     ; carry = its first pixel
        ld a,b
        rla
        ld e,a                  ; E = the pixel to the right of each
        ; up / down: rows 8 bytes away; the planes have a blank row above and blank rows below
        ld a,d
        or e
        ld c,a                  ; C = any neighbour left or right
        ld a,d
        and e
        ld d,a                  ; D = both
        ld a,(ix+8)
        or c
        ld c,a
        ld a,(ix+8)
        and d
        ld d,a
        push ix
        pop hl
        ld a,l
        sub 8
        ld l,a
        jr nc,mk_hb
        dec h
mk_hb:  ld a,h
        cp v_splane>>8
        jr c,mk_top             ; above the first row: nothing
        ld a,(hl)
        jr mk_up
mk_top: xor a
mk_up:  ld e,a
        or c
        ld c,a                  ; C = any neighbour solid
        ld a,e
        and d
        and b
        ld d,a                  ; D = interior: solid with four solid neighbours
        cpl
        and b
        ld l,a                  ; L = edge
        ld a,(v_kind)
        cp 3
        ld a,0
        jr nz,mk_ring
        ld a,b                  ; a mark has no ring of its own: the outline is added round it
        cpl
        and c
mk_ring:ld h,a                  ; H = added outline
        ld a,(ix+0)             ; solid
        push hl
        ld hl,0x100             ; not-address: from the solid plane to the ink plane
        push ix
        pop de
        add hl,de
        ld c,(hl)               ; C = ink
        pop hl
        ld b,a
        cpl
        ld e,a
        ld a,c
        and l                   ; ink on the edge
        or h
        ld l,a                  ; L = outline
        ld a,b
        and c
        ld e,a
        ld a,l
        cpl
        and e
        ld d,a                  ; D = inside: ink, not outline
        ld a,c
        cpl
        and b
        ld e,a                  ; E = body: solid, not ink
        ld c,l                  ; C = outline
        or d
        or c
        ld b,a                  ; B = drawn
        ret

pixels:                         ; HL = the 4 bytes of these 8 pixels; B drawn, C outline, D inside, E body
        ld a,4
        ld (v_ty),a
px_two: sla b
        jr nc,px_skip1
        xor a
        bit 7,c
        jr z,px_a1
        ld a,(v_vo)
px_a1:  bit 7,d
        jr z,px_a2
        ld a,(v_vf)
px_a2:  bit 7,e
        jr z,px_a3
        ld a,(v_vp)
px_a3:  push bc
        ld c,a
        ld a,(hl)
        and 0x0F
        or c
        ld (hl),a
        pop bc
px_skip1:
        sla c
        sla d
        sla e
        sla b
        jr nc,px_skip2
        xor a
        bit 7,c
        jr z,px_b1
        ld a,(v_vol)
px_b1:  bit 7,d
        jr z,px_b2
        ld a,(v_vfl)
px_b2:  bit 7,e
        jr z,px_b3
        ld a,(v_vpl)
px_b3:  push bc
        ld c,a
        ld a,(hl)
        and 0xF0
        or c
        ld (hl),a
        pop bc
px_skip2:
        sla c
        sla d
        sla e
        inc hl
        ld a,(v_ty)
        dec a
        ld (v_ty),a
        jr nz,px_two
        ret

; ---------------------------------------------------------------- a 32 x 32 picture of the list: it covers what is behind
e_scen:                         ; at LD BC,0x0420: HL = buffer place, DE = picture (ink, mask 128 on)
        push af
        nextreg 0x52,STPG
        ld a,(v_nbox)
        or a
        jr nz,sc_look
        nextreg 0x52,10
        pop af
sc_plot:ld bc,0x0420            ; not-address: 4 bytes wide, 32 lines
        jp SITE_LOCAL_SCENERY_PLOT+3
sc_look:pop af
        ENTER
        OWE OWE_SCEN
        ld e,(ix+F_HL)
        ld d,(ix+F_HL+1)
        ld hl,0x10000-VIEW
        add hl,de
        ld a,l
        and 31
        add a,a
        add a,a
        ld (r_x0),a
        add a,16
        ld (r_x1),a
        ld b,5
sc_line:sra h
        rr l
        djnz sc_line
        ld de,32
        add hl,de               ; the line, 32 on
        ld a,h
        or a
        jr nz,sc_out
        ld a,l
        cp 224
        jr nc,sc_out
        ld (r_y0),a
        add a,32
        ld (r_y1),a
        ld a,(v_nbox)
        ld b,a
        ld hl,v_boxes
sc_box: push bc
        call isect
        push hl
        call nc,sc_cut
        pop hl
        pop bc
        inc l
        djnz sc_box
        nextreg 0x50,0xFF
sc_out: LEAVE
        jp sc_plot

sc_cut:                         ; region i_ of the second buffer: the picture's dots come out
        OWE OWE_CUT
        ld a,(i_x0)
        and 0xFC
        ld (v_sx),a
        ld c,a
        ld a,(i_x1)
        add a,3
        sub c
        srl a
        srl a
        ld (v_sw),a             ; bytes of the picture across
        ld b,a
        ld a,4
        sub b
        ld (v_ps),a             ; to its next line
        ld a,(r_x0)
        ld b,a
        ld a,c
        sub b
        srl a
        srl a
        ld b,a
        ld a,(i_y0)
        ld hl,r_y0
        sub (hl)
        add a,a
        add a,a
        add a,b
        add a,(ix+F_DE)
        ld c,a
        ld b,(ix+F_DE+1)        ; (a picture begins at a page)
        push bc
        call reg_at
        pop de
        add a,BUFPG
        ld (v_pg),a
        nextreg 0x50,a
        push iy
        ld bc,(i_y0)
        ld a,b
        sub c
        ld iyl,a
sk_row: ld a,(v_sw)
        ld iyh,a
sk_byte:ld a,(de)               ; the ink
        ld c,a
        set 7,e
        ld a,(de)               ; the mask, 128 on
        res 7,e
        inc e
        or c
        jr z,sk_none
        ld c,a
        ld b,KEEPTAB>>8
        DUP 4
        ld a,(bc)
        and (hl)
        ld (hl),a
        inc hl
        inc b
        EDUP
        dec iyh
        jr nz,sk_byte
        jr sk_end
sk_none:ld a,4
        add hl,a
        dec iyh
        jr nz,sk_byte
sk_end: ld a,(v_ps)
        add a,e
        ld e,a
        ld a,(v_ps)
        add a,a
        add a,a
        add a,112
        add hl,a
        bit 5,h
        jr nz,sk_page
sk_next:dec iyl
        jr nz,sk_row
        pop iy
        ret
sk_page:ld hl,v_pg
        inc (hl)
        ld a,(hl)
        nextreg 0x50,a
        ld a,(v_sx)
        ld l,a
        ld h,0
        jr sk_next

; ---------------------------------------------------------------- a rectangle goes to the screen
e_copy:                         ; at ADD HL,DE / POP DE / LD B,rows: HL = buffer, DE = offset, (SP) = screen
        ENTER
        OWE OWE_COPY
        ld a,(v_nbox)
        ld hl,v_nsb
        or (hl)
        jp z,cp_game            ; no figure anywhere
        ld a,e
        and 31
        ld c,a                  ; C = column
        add a,a
        add a,a
        ld (r_x0),a
        ld b,5
cp_ln:  srl d
        rr e
        djnz cp_ln
        ld a,d
        or a
        jp nz,cp_game
        ld a,e
        cp 192
        jp nc,cp_game
        add a,32
        ld (r_y0),a
        ld e,a
        ld a,(SITE_LOCAL_COPY_ROWS)
        add a,a
        add a,a
        add a,a
        add a,e
        jr c,cp_low
        cp 224
        jr c,cp_y1
cp_low: ld a,224
cp_y1:  ld (r_y1),a
        ld a,(SITE_LOCAL_COPY_WIDTH)
        add a,c
        cp 32
        jr c,cp_x1
        ld a,32
cp_x1:  add a,a
        add a,a
        ld (r_x1),a
        ; what it covers on the second screen goes (from the last box to the first: one that is gone gives its place to the last)
        ld a,(v_nsb)
        or a
        jr z,cp_new
cp_old: dec a
        ld c,a
        add a,a
        add a,a
        ld l,a
        ld h,v_sbox>>8
        set 7,l                 ; v_sbox is 0x80 into its page
        push bc
        push hl
        call isect
        jr c,cp_onx
        OWE OWE_CLEAR
        call mark
        ld a,SCRPG
        call clear_reg
        pop hl
        push hl
        ld de,i_y0              ; the whole box?
        ld b,4
cp_all: ld a,(de)
        cp (hl)
        jr nz,cp_onx
        inc e
        inc l
        djnz cp_all
        pop de                  ; it is empty now: the last box takes its place
        push de
        ld hl,v_nsb
        dec (hl)
        ld a,(hl)
        add a,a
        add a,a
        ld l,a
        ld h,v_sbox>>8
        set 7,l
        ldi
        ldi
        ldi
        ldi
cp_onx: pop hl
        pop bc
        ld a,c
        or a
        jr nz,cp_old
        ; what the pass has there comes
cp_new: ld a,(v_nbox)
        or a
        jr z,cp_game
        ld b,a
        ld hl,v_boxes
cp_fig: push bc
        call isect
        push hl
        jr c,cp_nx
        OWE OWE_FIG
        call mark
        call copy_reg
        ld hl,i_y0
        ld de,v_sbox
        ld bc,v_nsb
        ld a,MAXSBOX
        call add_box
cp_nx:  pop hl
        pop bc
        inc l
        djnz cp_fig
        ; the game's own copy, as 0x944C-0x9475 does it, for as many rows as the hooks owe
cp_game:SLOTS
        ld a,(SITE_LOCAL_COPY_WIDTH)
        ld e,a
        ld d,21                 ; a row at 28 MHz gives back 168 T a byte and 640 T
        mul d,e
        ld a,80
        add de,a
        ld a,(SITE_LOCAL_COPY_ROWS)
        ld b,a
        ld c,0                  ; C = rows done here
        ld hl,(v_owe)
        ld a,h                  ; not more than OWE_MAX
        rla
        jr c,cp_ahead
        push hl
        push bc
        ld bc,OWE_MAX
        or a
        sbc hl,bc
        pop bc
        pop hl
        jr c,cp_pay
        ld hl,OWE_MAX
cp_pay: ld a,h
        or l
        jr z,cp_paid
        or a
        sbc hl,de
        inc c
        jr c,cp_paid
        djnz cp_pay
        jr cp_paid
cp_ahead:
        push hl                 ; not less than OWE_MIN
        push bc
        ld bc,OWE_MIN
        or a
        sbc hl,bc
        pop bc
        pop hl
        jr nc,cp_paid
        ld hl,OWE_MIN
cp_paid:ld (v_owe),hl
        ld a,(SITE_LOCAL_COPY_WIDTH)
        ld e,a
        ld d,0
        nextreg 0x52,10
        ld a,c
        or a
        jr nz,cp_some
        LEAVE                   ; nothing owed: the game copies it all
        add hl,de
        pop de
        push af
        ld a,(SITE_LOCAL_COPY_ROWS)
        ld b,a
        pop af
        jp SITE_LOCAL_COPY_RECT+4
cp_some:ld b,c
        push bc
        ld hl,cs_end
        or a
        sbc hl,de
        sbc hl,de
        push hl
        ld l,(ix+F_HL)
        ld h,(ix+F_HL+1)
        ld e,(ix+F_DE)
        ld d,(ix+F_DE+1)
        add hl,de
        ld e,(ix+F_SP)
        ld d,(ix+F_SP+1)
        ex (sp),ix              ; IX = into the row of copies, the frame on the stack
cs_cell:push bc
        ld a,8
cs_line:push de
        ld bc,32                ; what is left of it after the copies leads to the next line
        jp (ix)
        DUP 32
        ldi
        EDUP
cs_end: add hl,bc
        pop de
        inc d
        dec a
        jr nz,cs_line
        pop bc
        ld a,d
        sub 8
        ld d,a
        ld a,e
        add a,0x20
        ld e,a
        and 0xE0
        jr z,cs_third
cs_next:djnz cs_cell
        pop ix
        ld (ix+F_HL),l
        ld (ix+F_HL+1),h
        ld (ix+F_SP),e
        ld (ix+F_SP+1),d
        push af
        pop hl
        ld (ix+F_AF),l
        ld (ix+F_AF+1),h
        pop bc                  ; C = rows done
        ld a,(SITE_LOCAL_COPY_ROWS)
        sub c
        inc a                   ; the game's own count at the end of this row
        ld (ix+F_BC),0
        ld (ix+F_BC+1),a
        LEAVE
        pop de
        jp SITE_LOCAL_COPY_RECT+0x2A        ; not-address: the game's loop goes on with its next row, if any
cs_third:                       ; the next third of the screen
        ld a,e
        and 0x1F
        ld e,a
        ld a,d
        add a,8
        ld d,a
        jr cs_next

mark:                           ; the tiles of region i_ have changed
        ld bc,(i_y0)            ; C = first line, B = end
        ld a,b
        sub 33
        and 0xF0
        ld b,a
        ld a,c
        sub 32
        and 0xF0
        ld c,a
        ld a,b
        sub c
        swapnib
        inc a
        ld b,a                  ; B = tiles down
        ld a,(i_x0)
        srl a
        srl a
        srl a
        ld e,a
        add a,c
        ld l,a                  ; L = the first tile
        ld a,(i_x1)
        dec a
        srl a
        srl a
        srl a
        sub e
        inc a
        ld c,a                  ; C = tiles across
        ld h,v_dirty>>8
        ld de,(v_nd)
        ld d,v_dl>>8
mk_row: push bc
        push hl
mk_tile:ld a,(hl)
        or a
        jr nz,mk_have
        inc (hl)
        ld a,l
        ld (de),a
        inc e
mk_have:inc l
        dec c
        jr nz,mk_tile
        pop hl
        pop bc
        ld a,l
        add a,16
        ld l,a
        djnz mk_row
        ld a,e
        ld (v_nd),a
        ret

; ---------------------------------------------------------------- every rectangle is on the screen: the sprites
e_end:
        ENTER
        xor a
        ld (v_inpass),a
        ld a,(v_nbox)
        ld (v_nold),a
        xor a
        ld (v_nbox),a
        ld a,(v_nd)
        or a
        jr z,en_none
        ld a,(v_nsb)            ; many boxes: some may be empty by now
        cp SCANBOX
        ccf
        sbc a,a
        ld (v_scan),a
        call sprites
        SLOTS
en_none:LEAVE
        xor a
        ld (SITE_LOCAL_LIST_COUNT),a
        jp SITE_LOCAL_COPY_DONE+4

sprites:                        ; every changed tile: a new sprite with a pattern of its own number, or none
        push ix
        xor a
        ld (v_nsh),a
        ld (v_nhd),a
        ld a,(v_nd)
        ld ixl,a
        ld ixh,0
su_tile:ld a,ixh
        ld l,a
        ld h,v_dl>>8
        ld c,(hl)               ; C = the tile
        ld l,c
        ld h,v_dirty>>8
        ld (hl),0
        ; does a box reach it?
        ld a,c
        and 0xF0
        add a,32
        ld (r_y0),a
        add a,16
        ld (r_y1),a
        ld a,c
        and 15
        add a,a
        add a,a
        add a,a
        ld (r_x0),a
        add a,8
        ld (r_x1),a
        ld a,(v_nsb)
        or a
        jp z,su_gone
        ld b,a
        ld hl,v_sbox
su_look:push bc
        call isect
        pop bc
        jr nc,su_some
        inc l
        djnz su_look
        jp su_gone
su_some:ld a,c                  ; its place on the second screen: 16 lines stay in one page
        rlca
        rlca
        and 3
        add a,SCRPG
        nextreg 0x50,a
        ld a,c
        and 0x30
        srl a
        ld h,a
        ld a,(r_x0)
        ld l,a
        ld a,(v_scan)
        or a
        jr z,su_used
        push hl
        ld de,121               ; to the next line's first byte
        ld b,16
        xor a
su_scan:or (hl)
        DUP 7
        inc l
        or (hl)
        EDUP
        add hl,de
        djnz su_scan
        pop hl
        or a
        jp z,su_gone
su_used:push hl
        ld hl,v_nfree
        ld a,(hl)
        or a
        jp z,su_poor
        dec (hl)
        dec a
        add a,v_free&0xFF
        ld l,a
        ld h,v_free>>8
        ld e,(hl)               ; E = the new sprite and pattern
        ld hl,v_nsh
        ld a,(hl)
        inc (hl)
        add a,a
        ld l,a
        ld h,v_shl>>8
        ld (hl),c
        inc l
        ld (hl),e
        ld l,c
        ld h,v_slot>>8
        ld a,(hl)
        inc e
        ld (hl),e
        dec e
        or a
        jr nz,su_change
        ld hl,v_live
        inc (hl)
        jr su_up
su_change:
        call su_hide
su_up:  ld a,e                  ; select the 4-bit pattern E
        srl a
        jr nc,su_sel
        or 0x80
su_sel: ld bc,0x303B            ; not-address: the sprite slot port
        out (c),a
        pop hl
        ld c,0x5B               ; not-address: the sprite pattern port
        ld de,120
        ld a,16
su_line:DUP 8
        outinb
        EDUP
        add hl,de
        dec a
        jr nz,su_line
su_next:inc ixh
        dec ixl
        jp nz,su_tile
        ld a,(v_nd)
        ld e,a
        ld d,OWE_TILE
        mul d,e
        ld hl,(v_owe)
        add hl,de
        add hl,OWE_END
        ld (v_owe),hl
        ; all patterns are there: the new ones on, the old ones off
        ld a,(v_nsh)
        or a
        jr z,at_hide
        ld d,a
        ld hl,v_shl
at_l:   ld c,(hl)               ; the tile
        inc hl
        ld e,(hl)               ; the sprite
        inc hl
        push hl
        ld h,c
        ld bc,0x303B            ; not-address: the sprite slot port
        out (c),e
        ld bc,0x0057            ; not-address: the sprite attribute port
        ld a,h
        and 15
        swapnib                 ; x 16
        add a,32
        out (c),a               ; x
        ld a,0
        adc a,a
        ld l,a                  ; x bit 8
        ld a,h
        and 0xF0
        add a,32
        out (c),a               ; y
        out (c),l
        ld a,e
        srl a
        or 0xC0                 ; visible, a fifth byte follows
        out (c),a
        ld a,e
        and 1
        rrca
        rrca                    ; bit 6: the pattern's lowest bit
        or 0x80                 ; 4 bits a pixel
        out (c),a
        pop hl
        dec d
        jr nz,at_l
at_hide:ld a,(v_nhd)
        or a
        jr z,at_end
        ld b,a
        ld hl,v_hdl
        ld a,(v_nfree)
        add a,v_free&0xFF
        ld e,a
        ld d,v_free>>8
at_h:   ld a,(hl)
        inc hl
        nextreg 0x34,a
        nextreg 0x38,0
        ld (de),a               ; free again
        inc e
        djnz at_h
        ld a,e
        sub v_free&0xFF
        ld (v_nfree),a
at_end: xor a
        ld (v_nd),a
        ld a,(v_live)
        or a
        jr nz,at_out
        ld (v_nsb),a            ; no sprite: the second screen is empty
at_out: pop ix
        ret

su_poor:pop hl                  ; no pattern free: the tile goes without
su_gone:ld l,c
        ld h,v_slot>>8
        ld a,(hl)
        or a
        jp z,su_next
        ld (hl),0
        ld hl,v_live
        dec (hl)
        call su_hide
        jp su_next

su_hide:dec a                   ; sprite A - 1 is hidden at the end
        ld d,a
        ld hl,v_nhd
        ld a,(hl)
        inc (hl)
        ld l,a
        ld h,v_hdl>>8
        ld (hl),d
        ret

; ---------------------------------------------------------------- a new room opens cell by cell
e_open:                         ; at PUSH HL / PUSH DE / LD B,8: HL = screen, DE = buffer
        push af
        nextreg 0x52,STPG
        ld a,(v_live)
        or a
        jr nz,op_look
        nextreg 0x52,10
        pop af
        push hl
        push de
        ld b,8
        jp SITE_LOCAL_CELL_OPEN+4
op_look:pop af
        push hl
        push de
        ENTER
        ld hl,0x10000-VIEW
        add hl,de
        ex de,hl
        call split              ; E = line, v_col = column
        ld a,e
        cp 192
        jr nc,op_out
        ld a,(v_col)
        srl a
        ld c,a
        ld a,e
        and 0xF0
        add a,c
        ld l,a
        ld h,v_slot>>8
        ld a,(hl)
        or a
        jr z,op_out             ; no figure in its tile
        ld a,l
        ld (v_dl),a
        ld a,e
        add a,32
        ld (i_y0),a
        add a,8
        ld (i_y1),a
        ld a,(v_col)
        add a,a
        add a,a
        ld (i_x0),a
        add a,4
        ld (i_x1),a
        ld a,SCRPG
        call clear_reg
        ld a,1
        ld (v_nd),a
        ld (v_scan),a
        call sprites
        SLOTS
op_out: nextreg 0x52,10         ; the game's own copy of the cell, at 28 MHz: it pays for the look
        ld l,(ix+F_HL)
        ld h,(ix+F_HL+1)
        ld e,(ix+F_DE)
        ld d,(ix+F_DE+1)
        ld b,8
op_line:ld a,(de)
        ld (hl),a
        inc h
        ld a,e
        add a,0x20
        ld e,a
        ld a,d
        adc a,0
        ld d,a
        djnz op_line
        ld (ix+F_HL),l
        ld (ix+F_HL+1),h
        ld (ix+F_DE),e
        ld (ix+F_DE+1),d
        push af
        pop hl
        ld (ix+F_AF),l
        ld (ix+F_AF+1),h
        ld (ix+F_BC+1),b
        LEAVE
        jp SITE_LOCAL_CELL_OPEN+0x11        ; not-address: the end of the game's loop

; ---------------------------------------------------------------- Bobby's own entry: its place is kept
e_entry:                        ; at LD (HL),E / INC HL / LD (HL),D: DE = the entry's line and column
        push af
        nextreg 0x52,STPG
        ld a,(SITE_LOCAL_MARK_FLAG)
        cp 0x6B                 ; the question mark over a stunned ball has an entry of its own
        jr z,en_out
        ld (v_last),de
en_out: nextreg 0x52,10
        pop af
        ld (hl),e
        inc hl
        ld (hl),d
        jp SITE_LOCAL_ENTRY_WRITE+3

        MACRO KEEPPLACE         ; Bobby's entry is the last one kept
        push hl
        nextreg 0x52,STPG
        ld hl,(v_last)
        ld (v_bob),hl
        nextreg 0x52,10
        pop hl
        ENDM

e_bob1:                         ; at LD DE,(0xFE42)
        KEEPPLACE
        ld de,(SITE_LOCAL_BOBBY_OPERAND)
        jp SITE_LOCAL_BOBBY_ENTRY1+4

e_bob2:                         ; at CALL 0x7648
        KEEPPLACE
        push hl
        ld hl,SITE_LOCAL_BOBBY_ENTRY2+3
        ex (sp),hl
        jp SITE_LOCAL_DELAY

; ---------------------------------------------------------------- the ending clears the buffer for its text
e_hide:                         ; at LD HL,0xCDE7
        ENTER
        xor a
        ld (v_inpass),a
        call clear_boxes
        SLOTS
        LEAVE
        ld hl,VIEW
        jp SITE_LOCAL_END_WIPE+3
        INCLUDE "lib/hlib_late.asm"
rom_end:

        ASSERT rom_end < 0x3D00
        SAVEBIN "bb_rom.bin",0x2100,rom_end-0x2100

        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld hl,palette
        ld b,16
st_p:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz st_p
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        ret
palette:                        ; 0 clear; bobby, brother, enemy, mark: body, inside, outline
        db 0x00
        db 0xB6,0x00,0x00       ; dark white: the ink of the game's own white
        db 0x1F,0x00,0x00
        db 0xE0,0x00,0x00
        db 0xFC,0x00,0x00
        db 0x00,0x00,0x00
setup_end:
        SAVEBIN "bb_setup.bin",setup,setup_end-setup

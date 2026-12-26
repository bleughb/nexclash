; Bobby Bearing (The Edge 1986, 48K code): the balls and marks as hardware sprites, the room on the ULA.
;
; The game composes every pass in a buffer (192 lines of 32 bytes) from a depth-sorted list and copies
; rectangles of it to the screen. Its ball plotter is skipped; the hook draws the ball into a second,
; 4 bits a pixel buffer instead (the pixel is the sprite's palette index), front scenery clears what it
; covers, and when the rectangles are on the screen one box of 16 x 16 sprites a figure is made from it.
;
; Code: alt ROM image 1 (0x2100-). While a hook draws: MMU slot 0 = a page of the second buffer
; (128 bytes a line, 64 lines a page), slot 2 = the hooks' state page (the ULA still shows bank 5,
; and the game's interrupt, in RAM at 0xFB08, touches neither slot). Interrupts are off meanwhile.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"

BUFPG   EQU 28                  ; three pages of the second buffer
STPG    EQU 31                  ; the state page (the NEX holds both, empty)
VIEW    EQU SITE_LOCAL_VIEW_BUFFER
MAXBOX  EQU 12                  ; figures a pass (the game shows at most five and a mark)
MAXSPR  EQU 64                  ; sprites a set; set A patterns 0-63, set B 64-127
RETPLOT EQU SITE_LOCAL_PLOT_RETURN

ST      EQU HW_SCREEN
v_inpass EQU ST+0
v_nbox  EQU ST+1
v_set   EQU ST+2                ; 0 or 64: the pattern set shown
v_shown EQU ST+3                ; sprites shown
v_bob   EQU ST+4                ; 2 bytes: line, column of Bobby's own entry
v_nrec  EQU ST+6
v_speed EQU ST+7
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
v_nx    EQU ST+26
v_ny    EQU ST+27
v_bx    EQU ST+28               ; 2: the box's left pixel
v_by    EQU ST+30               ; 2: its top line
v_eo    EQU ST+32               ; 1: an opened cell meets a figure
v_boxes EQU ST+0x40             ; MAXBOX * 4: offset (2), bytes wide, lines
v_recs  EQU ST+0x80             ; MAXSPR * 4: x (2), y, pattern
v_splane EQU ST+0x200           ; 20 rows of 8 bytes: solid (1 spare byte each side)
v_iplane EQU ST+0x300           ; not-address: the ink plane, a page on
KINDTAB EQU ST+0x400            ; 4 kinds x 3: body, inside, outline (palette indices; 0 = not drawn)

        ORG 0x2100              ; not-address: alt ROM image 1

; ---------------------------------------------------------------- entry / exit
        MACRO ENTER             ; every register kept by the caller's pushes
        HLIB_IFF_DI
        push af
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x52,STPG
        ld (v_speed),a
        nextreg 0x07,3
        ENDM
        MACRO LEAVE
        nextreg 0x50,0xFF
        ld a,(v_speed)
        nextreg 0x07,a
        nextreg 0x52,10
        pop af
        HLIB_IFF_EI
        ENDM
        MACRO PUSHALL
        push af
        push bc
        push de
        push hl
        ENDM
        MACRO POPALL
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; ---------------------------------------------------------------- the pass begins
e_pass:
        PUSHALL
        ENTER
        call clear_boxes
        ld a,1
        ld (v_inpass),a
        LEAVE
        POPALL
        ld de,SITE_LOCAL_SAVE_WORK
        jp SITE_LOCAL_PASS_BEGIN+3

clear_boxes:                    ; wipe the figures of the pass before from the second buffer
        ld a,(v_nbox)
        or a
        ret z
        ld b,a
        ld hl,v_boxes
cb_box: push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)               ; bytes wide
        inc hl
        ld c,(hl)               ; lines
        inc hl
        push hl
        add a,2
        ld (v_w),a
        ld a,c
        add a,2
        ld (v_h),a
        call split              ; DE -> v_row, v_col
        ld hl,(v_row)
        dec hl
        ld (v_row),hl
        ld a,(v_col)
        dec a
        ld (v_col),a
cb_row: ld hl,(v_row)
        ld a,(v_col)
        ld c,a
        ld a,(v_w)
        ld b,a
cb_byte:push bc
        push hl
        call chunk              ; HL row, C byte column -> HL address, mapped
        jr c,cb_skip
        xor a
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
cb_skip:pop hl
        pop bc
        inc c
        djnz cb_byte
        ld hl,(v_row)
        inc hl
        ld (v_row),hl
        ld hl,v_h
        dec (hl)
        jr nz,cb_row
        pop hl
        pop bc
        djnz cb_box
        xor a
        ld (v_nbox),a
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
        PUSHALL
        ld hl,8
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,RETPLOT
        or a
        sbc hl,de
        jp nz,b_game            ; the room builder's call: the game plots
        ld de,(SITE_LOCAL_ENTRY_PLACE)      ; E = line, D = column
        ld a,(SITE_LOCAL_ENTRY_SHIFT)
        ld c,a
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
        jp z,b_game             ; a ball of the panel stays on the ULA
b_pn1:  inc hl
        inc hl
        djnz b_pan
        ENTER
        ld a,(v_inpass)
        or a
        jr nz,b_in
        LEAVE
        jp b_game
b_in:
        ; who it is
        ld a,(SITE_LOCAL_ENTRY_PICTURE)
        ld b,a
        cp 0xFF
        jr z,b_place
        cp 0x20
        jr c,b_k0
        cp 0x40
        jr c,b_place
        cp 0x60
        ld a,2
        jr c,b_kind
        ld a,3
        jr b_kind
b_place:                        ; a stunned or crushed ball: Bobby if it is at his own entry's place
        ld de,(SITE_LOCAL_ENTRY_PLACE)
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(SITE_LOCAL_ENTRY_SHIFT)
        add a,d
        ld d,a                  ; D = column in pixels, E = line
        ld a,b
        inc a
        jr nz,b_cmp
        ld a,d                  ; crushed: the game has moved it 4 to the left
        add a,4
        ld d,a
b_cmp:  ld hl,(v_bob)
        or a
        sbc hl,de
        ld a,1
        jr nz,b_kind
b_k0:   xor a
b_kind: ld (v_kind),a
        ; the colours of the kind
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
        ; the box
        ld hl,0                 ; HL = the caller's HL (the buffer address)
        add hl,sp
        inc hl
        inc hl                  ; (the IFF word)
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,0x10000-VIEW
        add hl,de
        ld (v_off),hl
        ld a,(SITE_LOCAL_PLOT_SIZE)
        ld (v_h),a
        ld a,(SITE_LOCAL_PLOT_SIZE+1)
        ld (v_w),a
        ld a,(v_nbox)
        cp MAXBOX
        jr nc,b_full
        inc a
        ld (v_nbox),a
        dec a
        add a,a
        add a,a
        ld de,v_boxes
        add de,a
        ld hl,v_off
        ldi
        ldi
        ldi
        ldi
b_full: call planes
        call draw
        LEAVE
        ; leave as the plotter does: BC = 0, HL 32 x lines on, DE past the pictures, A the last byte, flags of DEC C -> 0
        pop hl
        pop de
        pop bc
        pop af
        ld bc,(SITE_LOCAL_PLOT_SIZE)      ; C = lines, B = bytes wide
        ld e,c
        ld d,32
        mul d,e
        add hl,de               ; HL past the last line
        push hl
        ld d,b
        ld e,c
        mul d,e                 ; E = bytes of the picture
        ld a,e
        push af                 ; its length
        dec a                   ; the last byte's place
        ld de,SITE_LOCAL_MASK_BUFFER
        add de,a
        ld a,(de)
        cpl
        push af
        ld a,b
        add a,-33               ; HL - 32 + wide - 1
        add hl,a
        dec h                   ; (add hl,a is unsigned)
        pop af
        and (hl)
        ld b,a
        ld a,e
        sub 0x40
        ld e,a
        ld a,(de)
        or b
        ld h,a
        ld l,0x42               ; not-address: Z and N, as DEC C leaves them
        pop de                  ; D = length (pushed AF)
        ld e,d
        ld d,SITE_LOCAL_SHIFT_BUFFER>>8
        ex (sp),hl              ; HL = past the last line, (SP) = AF
        pop af
        ld bc,0
        ret

b_game: POPALL
        ld de,SITE_LOCAL_SHIFT_BUFFER
        jp SITE_LOCAL_BALL_PLOT+3

panel_tab:                      ; the five balls of the panel: line, column, shift
        db 0xA8,0x05,2
        db 0xA8,0x00,6
        db 0xB0,0x03,0
        db 0xAD,0x04,5
        db 0xAD,0x01,3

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
        PUSHALL
        ENTER
        ld a,(v_inpass)
        or a
        jr z,sc_out
        ld a,(v_nbox)
        or a
        jr z,sc_out
        ld hl,0
        add hl,sp
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = buffer address
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = picture
        push de
        ld hl,0x10000-VIEW
        add hl,bc
        ex de,hl
        call split
        pop ix
        ld a,32
        ld (v_cnt),a
sc_row: ld a,(v_col)
        ld c,a
        ld b,4
sc_byte:ld a,(ix+0)             ; the ink
        ld d,a
        ld a,ixl
        or 0x80
        ld ixl,a
        ld a,(ix+0)             ; the mask, 128 on
        or d
        ld d,a
        ld a,ixl
        and 0x7F
        ld ixl,a
        ld a,d
        or a
        jr z,sc_next
        push bc
        ld hl,(v_row)
        call chunk
        pop bc
        jr c,sc_next
        ld e,4
sc_px:  sla d
        jr nc,sc_1
        ld a,(hl)
        and 0x0F
        ld (hl),a
sc_1:   sla d
        jr nc,sc_2
        ld a,(hl)
        and 0xF0
        ld (hl),a
sc_2:   inc hl
        dec e
        jr nz,sc_px
sc_next:inc ix
        inc c
        djnz sc_byte
        ld hl,(v_row)
        inc hl
        ld (v_row),hl
        ld hl,v_cnt
        dec (hl)
        jr nz,sc_row
sc_out: LEAVE
        POPALL
        ld bc,0x0420            ; not-address: 4 bytes wide, 32 lines
        jp SITE_LOCAL_SCENERY_PLOT+3

; ---------------------------------------------------------------- every rectangle is on the screen: the sprites
e_end:
        PUSHALL
        ENTER
        xor a
        ld (v_inpass),a
        ld a,(v_set)
        xor 64
        ld (v_set),a
        call sprites
        LEAVE
        POPALL
        xor a
        ld (SITE_LOCAL_LIST_COUNT),a
        jp SITE_LOCAL_COPY_DONE+4

sprites:                        ; a box of 16 x 16 sprites a figure, patterns cut from the second buffer
        xor a
        ld (v_nrec),a
        ld a,(v_nbox)
        or a
        jp z,attrs
        ld (v_cnt),a
        ld ix,v_boxes
su_box: ld e,(ix+0)
        ld d,(ix+1)
        call split
        ld a,(v_col)            ; the left pixel: the byte's first, less 2 (even, with the 1-pixel margin)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,-2
        ld (v_bx),hl
        ld hl,(v_row)
        dec hl
        ld (v_by),hl
        ld a,(ix+2)             ; sprites across: (8 * bytes + 4 + 15) / 16
        add a,a
        add a,a
        add a,a
        add a,19
        swapnib
        and 15
        ld (v_nx),a
        ld a,(ix+3)             ; down: (lines + 2 + 15) / 16
        add a,17
        swapnib
        and 15
        ld (v_ny),a
        xor a
        ld (v_ty),a
su_ty:  xor a
        ld (v_tx),a
su_tx:  ld a,(v_nrec)
        cp MAXSPR
        jp nc,attrs
        ld e,a
        ld hl,v_set
        add a,(hl)              ; the pattern
        ld d,a
        ld a,e
        add a,a
        add a,a
        ld hl,v_recs
        add hl,a
        ld a,(v_tx)
        swapnib                 ; x 16
        push de
        ld de,(v_bx)
        add de,a
        ld a,e
        add a,32
        ld (hl),a
        inc hl
        ld a,d
        adc a,0
        and 1
        ld (hl),a
        inc hl
        ld a,(v_ty)
        swapnib
        ld e,a
        ld a,(v_by)
        add a,e
        add a,32
        ld (hl),a
        inc hl
        pop de
        ld (hl),d
        ld a,(v_nrec)
        inc a
        ld (v_nrec),a
        ld a,d                  ; select the 4-bit pattern D
        srl a
        jr nc,su_sel
        or 0x80
su_sel: ld bc,0x303B            ; not-address: the sprite slot port
        out (c),a
        ld a,(v_ty)
        swapnib
        ld l,a
        ld h,0
        ld de,(v_by)
        add hl,de               ; HL = the sprite's first line
        ld a,(v_col)
        add a,a
        add a,a
        dec a                   ; the byte of its first pixel
        ld e,a
        ld a,(v_tx)
        add a,a
        add a,a
        add a,a
        add a,e
        ld e,a                  ; E = byte offset in the line (-1 ..)
        ld d,16
su_line:push hl
        push de
        ld a,h
        or a
        jr nz,su_blank
        ld a,l
        cp 192
        jr nc,su_blank
        rlca
        rlca
        and 3
        add a,BUFPG
        nextreg 0x50,a
        ld a,l
        and 63
        srl a
        ld h,a
        ld a,0
        rra
        ld l,a
        ld a,e
        cp 0xFF                 ; a byte left of the screen: the line's first
        jr nz,su_off
        xor a
su_off: add hl,a
        ld c,0x5B               ; not-address: the sprite pattern port
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        jr su_done
su_blank:
        ld bc,0x005B            ; not-address: the sprite pattern port
        xor a
        ld e,8
su_bl:  out (c),a
        dec e
        jr nz,su_bl
su_done:pop de
        pop hl
        inc hl
        dec d
        jr nz,su_line
        ld hl,v_tx
        inc (hl)
        ld a,(v_nx)
        cp (hl)
        jp nz,su_tx
        ld hl,v_ty
        inc (hl)
        ld a,(v_ny)
        cp (hl)
        jp nz,su_ty
        ld de,4
        add ix,de
        ld hl,v_cnt
        dec (hl)
        jp nz,su_box
attrs:  ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        ld a,(v_nrec)
        or a
        jr z,at_hide
        ld d,a
        ld hl,v_recs
        ld bc,0x0057            ; not-address: the sprite attribute port
at_l:   ld a,(hl)
        out (c),a               ; x
        inc hl
        ld e,(hl)               ; x bit 8
        inc hl
        ld a,(hl)
        out (c),a               ; y
        inc hl
        out (c),e
        ld a,(hl)               ; pattern
        inc hl
        ld e,a
        srl a
        or 0xC0                 ; visible, a fifth byte follows
        out (c),a
        ld a,e
        and 1
        rrca
        rrca                    ; bit 6: the pattern's lowest bit
        or 0x80                 ; 4 bits a pixel
        out (c),a
        dec d
        jr nz,at_l
at_hide:ld a,(v_nrec)
        ld e,a
        ld a,(v_shown)
        sub e
        jr c,at_end
        jr z,at_end
        ld d,a
        ld bc,0x0057            ; not-address: the sprite attribute port
        xor a
at_h:   out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,at_h
at_end: ld a,(v_nrec)
        ld (v_shown),a
        ret

; ---------------------------------------------------------------- a new room opens cell by cell
e_open:                         ; at PUSH HL / PUSH DE / LD B,8: HL = screen, DE = buffer
        PUSHALL
        ENTER
        ld a,(v_nbox)
        or a
        jr z,op_out
        ld hl,0
        add hl,sp
        inc hl
        inc hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; the caller's DE
        ld hl,0x10000-VIEW
        add hl,de
        ex de,hl
        call split
        xor a
        ld (v_eo),a
        ld a,8
        ld (v_cnt),a
op_row: ld hl,(v_row)
        ld a,(v_col)
        ld c,a
        call chunk
        jr c,op_next
        ld b,4
op_b:   ld a,(hl)
        or a
        jr z,op_b1
        ld (hl),0
        ld a,1
        ld (v_eo),a
op_b1:  inc hl
        djnz op_b
op_next:ld hl,(v_row)
        inc hl
        ld (v_row),hl
        ld hl,v_cnt
        dec (hl)
        jr nz,op_row
        ld a,(v_eo)
        or a
        call nz,sprites         ; the same pattern set, cut anew
op_out: LEAVE
        POPALL
        push hl
        push de
        ld b,8
        jp SITE_LOCAL_CELL_OPEN+4

; ---------------------------------------------------------------- Bobby's own entry: its place is kept
        MACRO KEEPPLACE
        push af
        push hl
        nextreg 0x52,STPG
        ld a,(SITE_LOCAL_MARK_FLAG)
        cp 0x6B
        jr z,.kp
        ld hl,(SITE_LOCAL_BOBBY_PLACE)
        ld (v_bob),hl
.kp:    nextreg 0x52,10
        pop hl
        pop af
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

; ---------------------------------------------------------------- the ending clears the buffer for its text: no figures
e_hide:                         ; at LD HL,0xCDE7
        PUSHALL
        ENTER
        xor a
        ld (v_inpass),a
        call clear_boxes
        xor a
        ld (v_nrec),a
        call attrs
        LEAVE
        POPALL
        ld hl,VIEW
        jp SITE_LOCAL_END_WIPE+3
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
        db 0xFF,0x00,0x00
        db 0x1F,0x00,0x00
        db 0xE0,0x00,0x00
        db 0xFC,0x00,0x00
        db 0x00,0x00,0x00
setup_end:
        SAVEBIN "bb_setup.bin",setup,setup_end-setup

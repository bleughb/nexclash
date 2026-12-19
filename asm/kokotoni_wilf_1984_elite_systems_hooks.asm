; Kokotoni Wilf (Elite Systems, 1984, 48K) - every figure a hardware sprite over the game's own XOR pixels
; (patch.xor-overlay-keep-ula), the figure colours the game paints kept in a hidden attribute copy
; (patch.attribute-shadow). Facts: games/kokotoni_wilf_1984_elite_systems.md; sites: docs/sites/<game>.json.
;
; The object loop copies each record to the workspace SITE_LOCAL_WS, processes it (erase / appear / move, XOR) and
; copies it back. e_obj runs right after the processing: state 0 hides the figure's sprites, any other state shows
; the committed image at the committed place, see-through (ink pixels only) in the figure's ink (ink 0, Wilf: bright
; white, an agent-chosen default), with a black
; 4-neighbour outline (four copies of the silhouette one pixel off, behind the colour sprite).
; Attribute shadow: Next page SHPAGE at slot 6 while a hook runs (shadow cell = attribute cell + 0x8000). The painter's
; store (e_paint) and Wilf's cell read (e_read) use it; the room draw (e_room) copies the new room's colours into it.
; Slot 6 is never touched by the ROM's IM 1 handler, so no DI is needed. All hooks: alt ROM image 1, no RAM of their
; own (the stack only), 28 MHz inside, the caller's speed back on the way out.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

WS      EQU SITE_LOCAL_WORKSPACE
SHPAGE  EQU 25                  ; not-address: Next page of the attribute shadow (bank 12's upper half, built empty)
SHSLOT  EQU 0x56                ; not-address: NextReg of MMU slot 6, where a hook maps the shadow
NFIG    EQU 6                   ; not-address: figures with sprites (records 0-5)
NBLK    EQU 4                   ; not-address: 16 x 16 blocks per figure at most
SPF     EQU NBLK*5              ; not-address: sprites per figure (5 a block)
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
SCRBOT  EQU 175                 ; not-address: ROM PIXEL-ADD's bottom line
DEFINK  EQU 15                  ; not-address: palette offset of the default figure colour (bright white), for ink 0

        ORG 0x386E
; ---- local.objloop.after: LD BC,25 -> JP e_obj ------------------------------------------------------------
e_obj:  push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,10                ; the record address the loop pushed (under AF BC DE HL and the speed)
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,-SITE_FIGURE_TABLE
        add hl,de
        ld a,h
        or a
        jr nz,obj_out
        ld a,l
        ld b,-1
obj_div: inc b
        sub SITE_FIGURE_SIZE
        jr nc,obj_div           ; B = record number
        ld a,b
        cp NFIG
        jr nc,obj_out
        ld a,(WS+SITE_FIGURE_FLAGS)
        or a
neg_state:
        jr z,obj_hide
        call show
        jr obj_out
obj_hide: call hidefig
obj_out: HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld bc,SITE_FIGURE_SIZE  ; the displaced LD BC,25
        jp SITE_LOCAL_OBJLOOP_AFTER+3

; ---- local.attr.store: LD A,(HL) / AND 248 / OR C / LD (HL),A -> JP e_paint ---------------------------------
e_paint: push de
        ld e,c                  ; the figure ink
        push bc
        HLIB_SPEED_IN_SP
        call shmap              ; D = the slot's page before
        ld b,h
        set 7,h                 ; the shadow cell
        ld a,(hl)
        and 0xF8
neg_paint:
        or e
        ld (hl),a
        ld h,b
        push af                 ; the result and its flags
        ld a,d
        nextreg SHSLOT,a
        pop de                  ; D = result, E = its flags
        HLIB_SPEED_OUT_SP
        pop bc
        push de
        pop af                  ; A, F as LD A,(HL) / AND / OR C leave them
        pop de
        jp SITE_LOCAL_ATTR_STORE+5

; ---- local.attr.read: CALL celladdr / LD A,(HL) -> JP e_read / NOP -------------------------------------------
e_read: call SITE_LOCAL_ATTR_CELLADDR
        push af                 ; F as the cell address routine leaves it
        push bc
        push de
        HLIB_SPEED_IN_SP
        call shmap
        ld b,h
neg_read:
        set 7,h
        ld c,(hl)               ; the shadow cell
        ld h,b
        call shunmap
        HLIB_SPEED_OUT_SP
        ld a,c
        pop de
        pop bc
        ex (sp),hl
        ld h,a                  ; the saved A becomes the cell
        ex (sp),hl
        pop af
        jp SITE_LOCAL_ATTR_READ+4

; ---- local.room.call_a / _b: CALL room draw -> CALL e_room ------------------------------------------------------
e_room: push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
neg_room:
        call hidall
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        call SITE_LOCAL_ROOM_DRAW
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call shmap
        push de                 ; D = the slot's page before (the LDIR moves DE)
        ld hl,HW_ATTR
        ld de,HW_ATTR+0x8000    ; not-address: the shadow is the attribute file one bit up
        ld bc,0x300              ; not-address: the attribute file's size
neg_copy:
        ldir
        pop de
        call shunmap
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- colour stores of the item marks and the effect: the store as the game, then the shadow cell follows ------
e_mark: ld (hl),a               ; local.item.mark: LD (HL),A / LD A,22
        push af
        ld a,7                  ; the painted ink stays in the shadow
        call mirror
        pop af
        ld a,22                 ; not-address: the displaced LD A,22
        jp SITE_LOCAL_ITEM_MARK+3
e_unmark: ld (hl),a             ; local.item.unmark: LD (HL),A / POP BC / LD A,22
        push af
        ld a,7
        call mirror
        pop af
        pop bc
        ld a,22                 ; not-address: the displaced LD A,22
        jp SITE_LOCAL_ITEM_UNMARK+4
e_fxa:  sbc hl,de               ; local.fx.cell_a: SBC HL,DE / LD (HL),15
        call fxst
        jp SITE_LOCAL_FX_CELL_A+4
e_fxb:  sbc hl,de               ; local.fx.cell_b
        call fxst
        jp SITE_LOCAL_FX_CELL_B+4
e_fxc:  inc hl                  ; local.fx.cell_c: INC HL / LD (HL),15
        call fxst
        jp SITE_LOCAL_FX_CELL_C+3
e_fxd:  dec hl                  ; local.fx.cell_d: DEC HL / LD (HL),15
        call fxst
        jp SITE_LOCAL_FX_CELL_D+3
fxst:   ld (hl),15              ; not-address: the effect's colour (white on blue)
        push af
        xor a                   ; the whole byte to the shadow
neg_fx:
        call mirror
        pop af
        ret
e_plot: call SITE_LOCAL_ROM_PLOT_SUB    ; local.fx.plot: CALL PLOT-SUB; it ends in PO-ATTR: HL = the colour cell
        push af
        push hl
        ld a,(SITE_LOCAL_SYS_P_FLAG)
        bit 4,a
        ld a,0
        jr nz,pl_k              ; INK 9: the ink comes from the paper, as on the ULA
        ld a,(SITE_LOCAL_SYS_MASK_T)
        and 7                   ; the ink bits PO-ATTR kept from the cell
pl_k:   call mirror
        pop hl
        pop af
        ret

; mirror: HL = a colour cell the game just stored, A = the ink bits the shadow keeps (0 or 7, or MASK_T's);
; shadow = (ULA AND NOT A) OR (shadow AND A). Every register and flag kept.
mirror: push af
        push bc
        push de
        push hl
        ld e,a
        HLIB_SPEED_IN_SP
        call shmap
        ld b,h
        ld c,(hl)               ; the cell as the game stored it
        set 7,h
        ld a,(hl)               ; the shadow cell
        xor c
        and e
        xor c
        ld (hl),a
        ld h,b
        call shunmap
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ret

; shmap: D = MMU slot 6's page, then the shadow there. A, F, B, C lost.
shmap:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SHSLOT
        out (c),a
        inc b
        in a,(c)
        ld d,a
        nextreg SHSLOT,SHPAGE
        ret
; shunmap: page D back into slot 6. A lost, flags kept.
shunmap: ld a,d
        nextreg SHSLOT,a
        ret

; ---- sprites ------------------------------------------------------------------------------------------------
; first sprite of figure B -> A (1 + B * SPF). Only A, F change.
sprbase: push bc
        ld a,b
        add a,a
        add a,a                 ; 4B
        ld c,a
        add a,a
        add a,a                 ; 16B
        add a,c                 ; 20B
        inc a
        pop bc
        ret

; hide the SPF sprites of figure B. A, F, C lost.
hidefig: call sprbase
        ld c,SPF
hf_l:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        dec c
        jr nz,hf_l
        ret

hidall: xor a
hd_l:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,hd_l
        ret

; show figure B from the workspace: blocks of 16 x 16, bw = (W + 1) / 2 across, bh = (H + 15) / 16 down,
; bw * bh <= NBLK (else no sprite). In the loop: B figure, C block number, D bw, E bh, H by, L bx.
show:   ld a,(WS+SITE_FIGURE_Y)
        cp SCRBOT+1
        jp nc,hidefig
        ld a,(WS+SITE_LOCAL_IMG_WIDTH)
        or a
        jp z,hidefig
        inc a
        srl a
        ld d,a                  ; bw
        ld a,(WS+SITE_LOCAL_IMG_HEIGHT)
        or a
        jp z,hidefig
        add a,15
        rra                     ; the ADD's carry comes back as bit 7
        srl a
        srl a
        srl a
        ld e,a                  ; bh
        xor a
        ld h,e
sh_m:   add a,d
        jr c,sh_big
        dec h
        jr nz,sh_m
        cp NBLK+1
        jr c,sh_ok
sh_big: jp hidefig
sh_ok:  ld c,0
        ld h,0
sh_by:  ld l,0
sh_bx:  push bc
        push de
        push hl
        call block
        pop hl
        pop de
        pop bc
        inc c
        inc l
        ld a,l
        cp d
        jr nz,sh_bx
        inc h
        ld a,h
        cp e
        jr nz,sh_by
        ld a,c                  ; hide the blocks this image does not use
sh_h:   cp NBLK
        ret nc
        push af
        ld l,a
        call sprbase
        ld c,a
        ld a,l
        add a,a
        add a,a
        add a,l
        add a,c                 ; first sprite of block L
        ld c,5
sh_h3:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        dec c
        jr nz,sh_h3
        pop af
        inc a
        jr sh_h

; block: B figure, C block, L bx, H by. 4-bit pattern p = 4 B + C from the image, then its five sprites.
block:  push bc
        push hl
        ld a,b
        add a,a
        add a,a
        add a,c
        srl a                   ; the 8-bit slot p / 2, carry = the second half
        jr nc,bl_lo
        or 0x80
bl_lo:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(WS+SITE_LOCAL_IMG_WIDTH)
        ld e,a
        ld d,0                  ; DE = W
        ld a,h
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; 16 by
        ld a,(WS+SITE_LOCAL_IMG_HEIGHT)
        sub c
        cp 17
        jr c,bl_r
        ld a,16
bl_r:   ld b,a                  ; lines with image in this block
        ld hl,(WS+SITE_FIGURE_SPRITE)
        ld a,c
        or a
        jr z,bl_s1
bl_s0:  add hl,de               ; 16 by lines of W bytes
        dec a
        jr nz,bl_s0
bl_s1:  ex (sp),hl              ; HL = (by, bx); the stack keeps the line start
        ld a,l
        add a,a                 ; 2 bx
        ex (sp),hl
        ld e,a
        add hl,de               ; + 2 bx
        inc a
        ld d,a                  ; D = 2 bx + 1
        ld a,(WS+SITE_LOCAL_IMG_WIDTH)
        ld e,a                  ; E = W
        ld c,16
bl_row: ld a,b
        or a
        jr z,bl_zero
        dec b
        ld a,(hl)
        call pix4
        ld a,d
        cp e
        jr nc,bl_one            ; no second byte in this image line
        inc hl
        ld a,(hl)
        dec hl
        jr bl_two
bl_one: xor a
bl_two: call pix4
        push de
        ld d,0
        add hl,de               ; next line
        pop de
        dec c
        jr nz,bl_row
        jr bl_spr
bl_zero: push bc
        ld b,8
bl_z:   out (PATP),a
        djnz bl_z
        pop bc
        dec c
        jr nz,bl_row
bl_spr: pop hl                  ; (by, bx)
        pop bc                  ; B figure, C block
        call sprbase
        ld e,a
        ld a,c
        add a,a
        add a,a
        add a,c
        add a,e
        ld e,a                  ; E = the block's first sprite
        ld a,b
        add a,a
        add a,a
        add a,c
        ld d,a                  ; D = p
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(WS+SITE_FIGURE_X)
        add a,l
        ld l,a
        ld a,0
        adc a,0
        ld b,a                  ; B:L = x of the block
        ld a,h
        add a,a
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,(WS+SITE_FIGURE_Y)
        ld c,a
        ld a,SCRBOT+32
        sub c
        add a,h
        ld h,a                  ; H = sprite y (top line 175 - y, + 32)
        ; the outline: four black copies one pixel off; then the colour on top (a higher sprite is in front)
        ld c,-1
        xor a
        call spr
        ld c,1
        xor a
        call spr
        ld c,0
        dec h
        xor a
        call spr
        inc h
        inc h
        xor a
        call spr
        dec h
        ld a,(WS+SITE_FIGURE_COLOUR)
        and 7
        jr nz,ink_ok
        ld a,DEFINK             ; ink 0 (Wilf's record; he never paints): the default colour, bright white
ink_ok: add a,a
        add a,a
        add a,a
        add a,a
neg_ink:
        jp spr

; spr: sprite E (E + 1 after), pattern D, x = B:L + C (C = -1, 0, 1) + 32, y = H, A = palette offset * 16
spr:    push hl
        push bc
        push af
        ld a,e
        nextreg 0x34,a
        ld h,b
        ld b,0
        bit 7,c
        jr z,sp_p
        dec b                   ; dx = -1
sp_p:   add hl,bc
        ld bc,32
        add hl,bc
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld c,a
        pop af
        push af
        or c
        nextreg 0x37,a
        pop af
        pop bc
        pop hl
        ld a,h
        nextreg 0x36,a
        ld a,d
        srl a
        or 0xC0                 ; visible, fifth byte on, slot p / 2
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca                    ; N6 = p & 1
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        inc e
        ret

; pix4: A = 8 pixels -> 4 pattern bytes, nibble 1 for an ink pixel. A, F lost.
pix4:   push bc
        ld c,a
        ld b,4
p4_l:   xor a
        rl c
        jr nc,p4_a
neg_pix:
        ld a,0x10
p4_a:   rl c
        jr nc,p4_b
        inc a
p4_b:   out (PATP),a
        djnz p4_l
        pop bc
        ret
rom_end:

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        ld hl,colours           ; offset n, index 1 = Spectrum ink n
        ld d,0
st_c:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,st_c
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, higher number in front
        ld bc,HW_PORT_NEXT_REG_SELECT   ; the shadow starts as a copy of the attribute file
        ld a,0x55               ; slot 5 (the stub's code and stack are elsewhere)
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x55,SHPAGE
        ld hl,HW_ATTR
        ld de,0xA000+HW_ATTR-HW_SCREEN  ; not-address: the shadow page seen at slot 5, at the cell's own offset
        ld bc,0x300              ; not-address: the attribute file's size
        ldir
        pop af
        nextreg 0x55,a
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "kw_rom.bin",e_obj,rom_end-e_obj
        SAVEBIN "kw_setup.bin",setup,setup_end-setup

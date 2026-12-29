; Dan Dare II: Mekon's Revenge (Virgin 1988, 48K): the figures as hardware sprites over the game's own drawing.
; Engine nexclash/dan_dare_ii_mekon_s_revenge.py, facts games/dan_dare_ii_mekon_s_revenge.md; every game address is a SITE_* name
; (docs/sites/dan_dare_ii_mekon_s_revenge.json). The game keeps drawing its figures on the screen (its shot routine finds them
; there); at the draw itself the hook puts the ready pattern of the same picture over them, cut by the game's own cell map.
; Entries: free bytes of the 48K ROM (alt ROM image). The rest: a page of RAM at slot 0 with its own stack. No hook uses DI.
; While a hook runs, the jump of the game's IM 2 vector leads to hlib_r_isr, which calls the game's handler and keeps R right;
; the hook puts the jump back before it leaves.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 32                                  ; not-address: the first page of patterns, ten pictures a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
PICS    EQU 62                                  ; not-address: pictures of the table
NSPR    EQU 6                                   ; not-address: sprites a figure
PATLEN  EQU 768                                 ; not-address: bytes of a figure's six patterns
; the state of a slot
S_ON    EQU 0                                   ; not-address: 1: the slot has a figure
S_PIC   EQU 1                                   ; not-address: its picture's number
S_X     EQU 2                                   ; not-address: x byte
S_Y     EQU 3                                   ; not-address: y
S_CELL  EQU 4                                   ; not-address: the game's cell map at its top left cell
S_GRP   EQU 6                                   ; not-address: the pair of pattern groups on show
S_SHOT  EQU 8                                   ; not-address: 24 lines, a bit a byte column a shot wrote
S_LEN   EQU 32                                  ; not-address: bytes a slot
        INCLUDE "lib/hlib_speed.asm"

D_SHOW  EQU 89                                  ; not-address: R
D_OFF   EQU 88                                  ; not-address: R
D_HIDE  EQU 88                                  ; not-address: R
D_SLIDE EQU 88                                  ; not-address: R
D_WHITE EQU 89                                  ; not-address: R
D_FLASH EQU 89                                  ; not-address: R
D_PRE   EQU 0x00                                ; not-address: R
D_POST  EQU 50                                  ; not-address: R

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
; the draw, in place of its CALL of the screen address routine: B x byte, C y, DE picture, HL record+5, IX cell map
t_show: ENTER
        call h_show
        LEAVE
        jp SITE_LOCAL_SCRADDR
; an empty record, in place of LD A,L / ADD A,6
t_off:  ENTER
        call h_off
        LEAVE
        ld a,l
        add a,6                                 ; not-address: the original's own instructions
        ret
; screen clear, in place of LD HL,0x5800
t_clear: ENTER
        call h_clear
        LEAVE
        ld hl,0x5800                            ; not-address: the original's own
        ret
; full room redraw, in place of LD HL,0x4000
t_room: ENTER
        call h_room
        LEAVE
        ld hl,0x4000                            ; not-address: the original's own
        ret
; screen slide, in place of LD HL,0x5001 (behind its HALT and DI)
t_slide: ENTER
        call h_slide
        LEAVE
        ld hl,0x5001                            ; not-address: the original's own
        ret
; white-out and the flashing that follows: tail calls
t_white: ENTER
        call h_white
        LEAVE
        jp SITE_LOCAL_WHITE_MAIN
t_flash: ENTER
        call h_flash
        LEAVE
        jp SITE_LOCAL_FLASH_MAIN
; the shot lines (the option "Shot lines cut figures" only: the default build keeps the game's own call): what they write
; inside a figure's box is noted and cut from its sprite
t_shot: ENTER
        call h_pre
        LEAVE
        call SITE_LOCAL_SHOTS_MAIN
        ENTER
        call h_post
        LEAVE
        ret
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
        DEFINE HLIB_R_ISR isr_game
HLIB_V_R EQU v_r
code:
        INCLUDE "lib/hlib_r.asm"
isr_game: jp SITE_LOCAL_ISR_MAIN

        MACRO BEGIN
        HLIB_SPEED_IN v_speed
        push hl
        ld hl,hlib_r_isr
        ld (SITE_LOCAL_ISR_JUMP),hl
        pop hl
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO FINISH delta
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
        push hl
        ld hl,SITE_LOCAL_ISR_MAIN
        ld (SITE_LOCAL_ISR_JUMP),hl
        pop hl
        ENDM

h_show: BEGIN
        call show
        FINISH D_SHOW
        ret
h_off:  BEGIN
        call off
        FINISH D_OFF
        ret
h_clear: BEGIN
p_clear: call hide_all
        FINISH D_HIDE
        ret
h_room: BEGIN
p_room: call hide_all
        FINISH D_HIDE
        ret
h_slide: BEGIN
p_slide: call hide_all
        FINISH D_SLIDE
        ret
h_white: BEGIN
p_white: call white
        FINISH D_WHITE
        ret
h_flash: BEGIN
p_flash: call flash
        FINISH D_FLASH
        ret
h_pre:  BEGIN
        call pre
        FINISH D_PRE
        ret
h_post: BEGIN
p_post: call post
        FINISH D_POST
        ret

; A = slot -> IX = its state
state:  add a,a
        add a,a
        add a,a
        add a,a
        add a,a                                 ; not-address: S_LEN
        ld e,a
        ld d,0
        ld ix,slots
        add ix,de
        ret

show:   ld a,l
        rlca
        rlca
        rlca
        and 7                                   ; not-address: record 0x6100, 0x6120, 0x6140 -> slot
        cp 3
        ret nc
        ld (v_slot),a
        ld (v_x),bc
        ld (v_cell),ix
        ld (v_pic),de
        call state
        ld hl,(v_pic)                           ; picture -> number
        ld de,0 - SITE_LOCAL_PICTURES
        add hl,de
        ld a,l
        and 31
        jr nz,show_none
        add hl,hl
        add hl,hl
        add hl,hl                               ; H = offset / 32
        ld a,h
        cp PICS * 3
        jr nc,show_none
        ld c,a
        ld b,0
        ld hl,div3
        add hl,bc
        ld a,(hl)
        cp 0xFF
        jr z,show_none
        ld (v_num),a
        ld a,(ix+S_GRP)
neg_grp: xor 1
        ld (ix+S_GRP),a
        ld (ix+S_ON),1
p_commit: call commit
        push ix
        pop hl
        ld de,S_SHOT
        add hl,de
        ld b,24
.z:     ld (hl),0
        inc hl
        djnz .z
        call cells
        call render
p_late: jp done
show_none:  ld (ix+S_ON),0
        jp hide_slot
done:   ret
; HL = the slot's four saved cell bytes
saved:  ld a,(v_slot)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,v_saved
        add hl,de
        ret
; the cells under the figure, one byte a character row, kept as the draw found them (the game may write its map later, a
; figure on the screen stays as it was drawn)
cells:  call saved
        ex de,hl
        ld l,(ix+S_CELL)
        ld h,(ix+S_CELL+1)
        ld b,4
.c:     ld a,(hl)
        and 15
        ld (de),a
        inc de
        ld a,l
        add a,32                                ; not-address: a character row of the map
        ld l,a
        jr nc,.n
        inc h
.n:     djnz .c
        ret
; the draw's own values into the state (a planted fault does this behind the sprites: one pass late)
commit: ld a,(v_num)
p_pic:  ld (ix+S_PIC),a
        ld bc,(v_x)
p_pos:  ld (ix+S_X),b
        ld (ix+S_Y),c
        ld hl,(v_cell)
        ld (ix+S_CELL),l
        ld (ix+S_CELL+1),h
        ret

off:    ld a,l
        rlca
        rlca
        rlca
        and 7                                   ; not-address: the slot
        cp 3
        ret nc
        ld (v_slot),a
        call state
        ld (ix+S_ON),0
p_off:  jp hide_slot

hide_all: xor a
        ld (v_white),a
        ld a,2
.s:     ld (v_slot),a
        call state
        ld (ix+S_ON),0
        call hide_slot
        ld a,(v_slot)
        dec a
        jp p,.s
        ret

white:  ld a,1
        ld (v_white),a
        ld a,2
.s:     ld (v_slot),a
        call hide_slot
        ld a,(v_slot)
        dec a
        jp p,.s
        ret

flash:  xor a
        ld (v_white),a
        ld a,2
.s:     ld (v_slot),a
        call state
        ld a,(ix+S_ON)
        or a
        call nz,attrs
        ld a,(v_slot)
        dec a
        jp p,.s
        ret

; the six sprites of slot v_slot off
hide_slot: ld a,(v_slot)
        ld e,a
        add a,a
        add a,e
        add a,a
        ld e,a                                  ; slot * 6
        ld b,NSPR
.h:     ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        inc e
        djnz .h
        ret

; ---- the pattern of the slot's figure (IX): as it is, or cut, then into the hidden pair and on show ----------------
render: ld a,(ix+S_PIC)
        ld l,a
        ld h,0
        add hl,hl
        ld de,pictab
        add hl,de
        ld a,(hl)
        nextreg 0x51,a                          ; the picture's page
        inc hl
        ld h,(hl)
        ld l,0
        ld (v_src),hl
        call saved                              ; HL = the cell bytes as they were at the draw
        ld de,v_cells
        ld bc,4
        ldir
        ld hl,v_cells
        ld a,(hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        ld c,a
        push ix
        pop hl
        ld de,S_SHOT
        add hl,de
        ld b,24
        ld a,c
.o:     or (hl)
        inc hl
        djnz .o
        ld hl,(v_src)
        or a
neg_cut: jr z,.send
        ld (copy_src),hl
        ld hl,copyprog
        ld bc,copyprog_end-copyprog << 8 | 0x6B         ; not-address: the DMA port
        otir
        call cut
        ld hl,work
.send:  ld (dma_src),hl
        ; pattern number: (slot * 2 + pair) * 6
        ld a,(v_slot)
        add a,a
        add a,(ix+S_GRP)
        ld e,a
        add a,a
        add a,e
        add a,a
        ld (v_pat),a
        rrca
        ld e,a
        and 0x3F                                ; not-address: the slot's number
        ld d,a
        ld a,e
        and 0x80                                ; not-address: its second half
        or d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,dmaprog
        ld bc,dmaprog_end-dmaprog << 8 | 0x6B   ; not-address: the DMA port
        otir
        nextreg 0x51,0xFF
        ld a,(v_white)
        or a
        ret nz
; the six sprites of slot v_slot (state IX) at its place, with the patterns of its pair
attrs:  ld a,(ix+S_X)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,30                                ; not-address: the sprites' left edge (32) less the margin (2)
        add hl,de
        ld (v_px),hl
        ld a,(ix+S_Y)
p_y:    add a,31                                ; not-address: the sprites' top edge (32) less the margin (1)
        ld (v_py),a
        ld a,(ix+S_PIC)
        ld e,a
        ld d,0
        ld hl,kinds
        add hl,de
        ld a,(hl)
        ld (v_pal),a
        ld a,(v_slot)
        add a,a
        add a,(ix+S_GRP)
        ld e,a
        add a,a
        add a,e
        add a,a
        ld d,a                                  ; D = first pattern
        ld a,(v_slot)
        ld e,a
        add a,a
        add a,e
        add a,a
        ld e,a                                  ; E = first sprite
        ld iy,places
        ld b,NSPR
.s:     ld a,e
        nextreg 0x34,a
        ld a,(iy+0)
        ld hl,(v_px)
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     nextreg 0x35,a
        ld a,(v_py)
        add a,(iy+1)
        nextreg 0x36,a
        ld a,(v_pal)
        or h
        nextreg 0x37,a
        ld a,d
        rrca
        ld c,a
        and 0x3F                                ; not-address: N5-N0
        or 0xC0                                 ; not-address: visible, five attribute bytes
        nextreg 0x38,a
        ld a,c
        and 0x80
        rrca                                    ; N6
        or 0x80                                 ; not-address: 4 bits a dot
        nextreg 0x39,a
        inc iy
        inc iy
        inc d
        inc e
        djnz .s
        ret
places: db 0,0, 16,0, 32,0, 0,16, 16,16, 32,16

; work: the figure's barred byte columns emptied. A line of the box is 24 bytes over three sprites; byte column n of the picture
; holds its bytes 4n+1 .. 4n+4 (the margin left of the picture is 2 dots), the outline's dot beside column 0 the low half of
; byte 0, beside column 3 the high half of byte 17
cut:    xor a                                   ; A = the box line
.l:     ld (v_line),a
        ld c,a
        or a
        jr z,.py
        dec c                                   ; C = picture line
        cp 25                                   ; not-address: the margin below follows the last line
        jr nz,.py
        dec c
.py:    ld a,(ix+S_Y)
        and 7
        add a,c
        rrca
        rrca
        rrca
        and 7
        ld e,a
        ld d,0
        ld hl,v_cells
        add hl,de
        ld b,(hl)
        push ix
        pop hl
        ld a,c
        add a,S_SHOT
        ld e,a
        add hl,de
        ld a,b
        or (hl)
        and 15
        jr z,.next
        ld b,a                                  ; B = barred columns
        ld a,(v_line)
        ld e,a
        ld hl,rowtab
        add hl,de
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the line's first byte
        ex de,hl                                ; HL = the line's first byte
        ld d,h
        ld e,l                                  ; DE keeps it
        xor a
        bit 0,b
        jr z,.c1
        ld a,(hl)
        and 0xF0                                ; not-address: the dot right of byte column 0's left edge
        ld (hl),a
        inc hl
        xor a
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
.c1:    bit 1,b
        jr z,.c2
        ld hl,5                                 ; not-address: bytes 5-7 of the first sprite, byte 0 of the second
        add hl,de
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        ld hl,128                               ; not-address: the second sprite
        add hl,de
        ld (hl),a
.c2:    bit 2,b
        jr z,.c3
        ld hl,129                               ; not-address: bytes 1-4 of the second sprite
        add hl,de
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
.c3:    bit 3,b
        jr z,.next
        ld hl,133                               ; not-address: bytes 5-7 of the second sprite, byte 0 of the third, its dot
        add hl,de
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        ld hl,256                               ; not-address: the third sprite
        add hl,de
        ld (hl),a
        inc hl
        ld a,(hl)
        and 0x0F                                ; not-address: the outline dot right of column 3
        ld (hl),a
.next:  ld a,(v_line)
        inc a
        cp 26                                   ; not-address: lines of the box
        jp c,.l
        ret
rowtab:
_row = 0
        DUP 26
        dw work + (_row >> 4) * 384 + (_row & 15) * 8
_row = _row + 1
        EDUP

; ---- the shot lines: the screen under each figure before and after ----------------------------------------------
; pre: the 24 x 4 screen bytes of every slot with a figure kept
pre:    ld hl,v_snap
        ld (v_at),hl
        ld a,0
.s:     ld (v_slot),a
        call state
        ld a,(ix+S_ON)
        or a
        call nz,keep
        ld a,(v_slot)
        inc a
        cp 3
        jr c,.s
        ret
; the screen line of box line C: -> HL, carry when off the screen
line:   ld a,(ix+S_Y)
        add a,c
        cp 192                                  ; not-address: lines of the screen
        ccf
        ret c
        ld l,a
        rrca
        rrca
        rrca
        and 0x18                                ; not-address: third
        ld h,a
        ld a,l
        and 7
        or h
        or 0x40                                 ; not-address: the screen's high byte
        ld h,a
        ld a,l
        rlca
        rlca
        and 0xE0
        add a,(ix+S_X)
        ld l,a
        and a
        ret
keep:   call snapat
        ld c,0
.l:     call line
        jr c,.skip
        ldi
        ldi
        ldi
        ldi
        inc c                                   ; LDI counts BC down
        inc c
        inc c
        inc c
        jr .nx
.skip:  inc de
        inc de
        inc de
        inc de
.nx:    inc c
        ld a,c
        cp 24
        jp c,.l
        ret
; DE = the slot's 96 bytes in v_snap
snapat: ld a,(v_slot)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,a                                 ; slot * 32
        ld e,a
        ld d,0
        ld h,d
        ld l,e
        add hl,hl
        add hl,de                               ; * 96
        ld de,v_snap
        add hl,de
        ex de,hl
        ret

post:   ld a,0
.s:     ld (v_slot),a
        call state
        ld a,(ix+S_ON)
        or a
        call nz,compare
        ld a,(v_slot)
        inc a
        cp 3
        jr c,.s
        ret
compare: xor a
        ld (v_new),a
        call snapat                             ; DE = what was there
        push ix
        pop iy                                  ; IY = state + line
        ld c,0
.l:     call line
        jr c,.skip
        ld (v_ls),hl                            ; the quick look: nearly every line is as it was
        ld (v_lde),de
        DUP 3
        ld a,(de)
        cp (hl)
        jp nz,.slow
        inc de
        inc l
        EDUP
        ld a,(de)
        cp (hl)
        jp nz,.slow
        inc de
        jp .nx
.slow:  ld hl,(v_ls)
        ld de,(v_lde)
        ld b,4
        push hl
        ld hl,0
        ld (v_bits),hl
        pop hl
.b:     ld a,(de)
        cp (hl)
        jr z,.same
        scf
        jr .bit
.same:  and a
.bit:   ld a,(v_bits)
        rra                                     ; column n ends in bit 4 + n
        ld (v_bits),a
        inc de
        inc l
        djnz .b
        ld a,(v_bits)
        rrca
        rrca
        rrca
        rrca
        and 15
        jr z,.nx
        ld b,a
        ld a,(iy+S_SHOT)
        ld h,a
        or b
        ld (iy+S_SHOT),a
        cp h
        jr z,.nx
        ld a,1
        ld (v_new),a
        jr .nx
.skip:  inc de
        inc de
        inc de
        inc de
.nx:    inc iy
        inc c
        ld a,c
        cp 24
        jp c,.l
        ld a,(v_new)
        or a
        ret z
        ld a,(ix+S_GRP)
        xor 1
        ld (ix+S_GRP),a
        jp render

copyprog: db 0xC3, 0x7D
copy_src: dw 0
        dw PATLEN
        db 0x14, 0x10, 0xAD
        dw work
        db 0x82, 0xCF, 0x87                     ; not-address: memory to memory
copyprog_end:
dmaprog: db 0xC3, 0x7D
dma_src: dw 0
        dw PATLEN
        db 0x14, 0x28, 0xAD, 0x5B, 0x00, 0x82, 0xCF, 0x87        ; not-address: port B = the sprite pattern port
dmaprog_end:

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_slot: db 0
v_x:    dw 0
v_cell: dw 0
v_pic:  dw 0
v_num:  db 0
v_white: db 0
v_src:  dw 0
v_cells: ds 4
v_saved: ds 12
v_pat:  db 0
v_px:   dw 0
v_py:   db 0
v_pal:  db 0
v_line: db 0
v_at:   dw 0
v_new:  db 0
v_bits: dw 0
v_ls:   dw 0
v_lde:  dw 0
slots:  ds 3 * S_LEN
; filled by the build: picture offset / 32 -> number, number -> page and high byte, number -> palette block
div3:   ds PICS * 3
pictab: ds PICS * 2
kinds:  ds PICS
v_snap: ds 3 * 96
work:   ds PATLEN
code_end:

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

        SAVEBIN "dd2_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "dd2_code.bin",code,code_end-code
        SAVEBIN "dd2_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

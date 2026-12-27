; Thanatos (Durell 1986, 128K) - figures as ready-made, paintable pictures on two Layer 2 screens over the game's own screen.
; Engine nexclash/thanatos.py, facts games/thanatos.md, sites docs/sites/thanatos.json (game addresses: SITE_* names).
;
; The game builds the play area (lines 0-127) in a back buffer: scenery and figures through one masked drawer (0x7DF4),
; then a copier PUSHes the buffer to the screen and clears it. Four hooks:
;   h_fig    (drawer entry)  a picture of the directory in one of its colours is laid on the hidden Layer 2 screen, clipped to
;                            the play area, and the game's drawer is skipped; anything else runs the game's drawer.
;   h_pre    (before the copier) waits out what the skipped drawer would have taken: the game keeps its own pace.
;   h_commit (the copier's second call) after the copy: shows the hidden screen while the beam is below the play area, and
;                            empties the other one where the pass before last had drawn.
;   h_hide   (the game's screen clear) no figures until the next whole picture.
; Interrupts stay as the game has them: its IM 2 vector's JR reads 0x0000, which holds 0xF3 in the ROM and in every page
; mapped there. Layer 2 is written through the write-only map of port 0x123B at 0x0000: reads there stay the picture page's.
        DEVICE ZXSPECTRUMNEXT

ORGP    EQU 0x3884              ; not-address: the ROM's free bytes in the copy of the ROM the slot 1 page holds
PG_HOOK EQU 24                  ; not-address: Next page of slot 1: ROM bytes and this code
PG_L2   EQU 32                  ; not-address: 32-35 screen A, 36-39 screen B (lines 0-127), 40-41 never shown
PG_DIR  EQU 42                  ; not-address: the directory, the lists; the pictures follow from 43 on
L2_SHOW EQU 2                   ; not-address: port 0x123B: Layer 2 shown
L2_WR   EQU 9                   ; not-address: port 0x123B: writes at 0x0000 go to the hidden (shadow) screen
D_PTR   EQU 0x0010              ; not-address: offsets in the directory page: a word a high byte 0x91-0xCF
D_FIRST EQU 0x91                ; not-address: high byte of the first picture's address
D_HIGHS EQU 0x3F                ; not-address: that many high bytes
D_ZERO  EQU 0x1A00              ; not-address: 256 zeros
D_PAL   EQU 0x1B00              ; not-address: Layer 2 colours
CUT_LO  EQU 0x9C                ; not-address: high bytes of the sea's waves (0x9C3F, 0x9D40), which are drawn over figures
CUT_END EQU 0x9E                ; not-address: the first high byte above them
D_LISTS EQU 0x1C00              ; not-address: rectangles of screen A; B 0x100 further
PASS_T  EQU 4000                ; not-address: 3.5 MHz T a pass spends in the hooks beside the figures (measured)
MAXREC  EQU 64                  ; not-address: rectangles a screen

        INCLUDE "lib/hlib_speed.asm"
        ORG ORGP
h_fig:  push af
        ld a,(SITE_LOCAL_PLOTTER_DESCRIPTOR)
        cp 0x80                 ; scenery takes the colours it stands on: the game's own drawer
        jr z,.scen
        ld (v_shift),a          ; the colour, for a moment
        xor a
        ld (v_cut),a
        jr .go
; a wave drawn over figures takes their dots away first; then the game's drawer draws it
.scen:  ld a,h
        cp CUT_LO
        jr c,.plain
        cp CUT_END
        jr nc,.plain
        ld a,(v_back)
        or a
        ld a,(v_num)
        jr z,.num
        ld a,(v_num+1)
.num:   or a                    ; no figure on the hidden screen yet: nothing to take away
        jr z,.plain
        ld (v_cut),a
        ld a,0x80
        ld (v_shift),a
.go:    push bc
        push de
        push hl
        call fast
        nextreg 0x50,PG_DIR
        ld a,(v_shift)
        ld c,a
        ld a,h
        sub D_FIRST
        jr c,h_none
        cp D_HIGHS
        jr nc,h_none
        add a,a
        add a,D_PTR
        ld e,a
        ld d,0
        ld a,(de)
        ld b,a
        inc e
        ld a,(de)
        ld d,a
        ld e,b                  ; DE = the entries of this high byte
.look:  ld a,(de)
        cp l
        jr nz,.next
        inc de
        ld a,(de)
        dec de
        cp c
        jr z,found
        cp 0xFE                 ; end of the entries: its low byte may be L
        jr z,h_none
.next:  inc de
        ld a,(de)
        cp 0xFE
        jr z,h_none
        ld a,15
        add de,a
        jr .look
        jr h_none
.plain: pop af
        ld ix,SITE_LOCAL_PLOTTER_DESCRIPTOR
        jp SITE_LOCAL_PLOTTER_BODY
; the game's own drawer, from inside the hook
h_none: nextreg 0x50,0xFF
        call slow
        pop hl
        pop de
        pop bc
        jr h_fig.plain

; the stack holds HL DE BC AF of the call
found:  ex de,hl
        ld de,e_low
        ld bc,16
        ldir
        pop hl
        pop de
        pop bc
        pop af
        push af
        push bc
        push de
        push hl
        ld (v_shift),a
        ld e,a                  ; E = pixels right of the cell
        ld a,(SITE_LOCAL_PLOTTER_DESCRIPTOR-1)
        ld d,a                  ; D = the flags: 7 mirrored, 6 upside down
        ld a,c
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        add hl,a
        ld a,(e_x)
        bit 7,d
        jr z,.x
        ld a,(e_xm)
.x:     call addsg              ; HL = left edge
        ld a,(e_w)
        ld c,a                  ; C = dots a line to draw
        xor a
        ld (v_skip),a
        bit 7,h
        jr z,.right
        ld a,l
        neg
        jp z,f_off               ; -256
        inc h
        jp nz,f_off
        cp c
        jp nc,f_off
        ld (v_skip),a
        ld l,a
        ld a,c
        sub l
        ld c,a
        ld l,0
        jr .xok
.right: ld a,h
        or a
        jp nz,f_off
        ld a,l
        add a,c
        jr nc,.xok
        jr z,.xok
        ld e,a                  ; that many are past the edge
        ld a,c
        sub e
        ld c,a
.xok:   ld a,l
        ld (v_px),a
        ld a,c
        ld (v_w),a
        ld a,b
        ld l,a
        ld h,0
        ld a,(e_y)
        bit 6,d
        jr z,.y
        ld a,b
        rla
        sbc a,a
        ld h,a
        ld a,(e_yf)
.y:     call addsg              ; HL = top line
        ld a,(e_h)
        ld b,a                  ; B = lines to draw
        ld e,0                  ; E = lines left out at the top
        bit 7,h
        jr z,.low
        inc h
        jp nz,f_off
        ld a,l
        neg
        jp z,f_off
        cp b
        jp nc,f_off
        ld e,a
        ld a,b
        sub e
        ld b,a
        ld l,0
.low:   ld a,h
        or a
        jp nz,f_off
        ld a,(SITE_LOCAL_PLOTTER_LIMIT)
        bit 6,d
        jr z,.lim
        ld a,128
.lim:   ld h,a                  ; the first line below: the game's own limit
        ld a,l
        cp h
        jp nc,f_off
        add a,b
        sub h
        jr c,.yok
        ld h,a
        ld a,b
        sub h
        ld b,a
.yok:   ld a,b
        ld (v_h),a
        ld a,l
        ld (v_py),a
; the rectangle goes on the hidden screen's list
        push de
        ld a,(v_back)           ; 0 or 1
        ld hl,v_num
        add hl,a
        ld e,a
        ld a,(hl)
        cp MAXREC
        jr c,.room
        ld (v_bad),a
        pop de
        jp f_off
.room:  inc (hl)
        add a,a
        add a,a
        ld l,a
        ld a,e
        add a,high D_LISTS
        ld h,a
        ld a,(v_px)
        ld (hl),a
        inc l
        ld a,(v_py)
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        ld (hl),b
; what the game's drawer would have taken: (row + shift * pixels) * lines + rest
        pop de
        ld a,(v_shift)
        bit 7,d
        jr z,.sh
        cpl
.sh:    and 7
        push de
        ld e,a
        ld a,c
        cp 2
        jr c,.edge              ; only the line's margin shows: the game drew nothing
        ld a,(e_shift)
        ld d,a
        mul d,e
        ld hl,(e_row)
        add hl,de
        ld e,l
        ld d,b
        mul d,e
        push de
        ld e,h
        ld d,b
        mul d,e
        ld h,e
        ld l,0
        pop de
        add hl,de
        ld de,(e_rest)
        add hl,de
        ex de,hl
        call owe
.edge:  pop de
; source: first line, first dot, step
        ld a,(e_w)
        ld c,a
        ld a,e                  ; lines left out at the top
        bit 6,d
        jr z,.up
        ld a,(e_h)
        dec a
        sub e
.up:    push de
        ld e,a
        ld d,c
        mul d,e
        ld hl,(e_off)
        add hl,de
        pop de
        ld a,(v_skip)
        bit 7,d
        jr z,.fwd
        ld b,a
        ld a,c
        dec a
        sub b
.fwd:   add hl,a                ; HL = the first dot
        ld b,0
        push hl
        ld h,b
        ld l,c                  ; the picture's width
        bit 6,d
        jr z,.dn
        call neghl
.dn:    ld a,(v_w)
        ld c,a
        bit 7,d
        ld a,0xBC               ; LDDRX: the source runs down, the screen up
        jr nz,.back
        ld a,0xB4               ; LDIRX
        or a
        sbc hl,bc
        jr .step
.back:  add hl,bc
.step:  ld (s_op+1),a
        ld (s_step+1),hl
        ld a,c
        ld (s_w+1),a
        ld a,(v_px)
        ld (s_px+1),a
        ld a,(e_page)
        nextreg 0x50,a
        ld a,(v_h)
        ld ixl,a
        ld a,(v_py)
        pop hl
        call l2at
s_px:   ld e,0
f_line:
s_w:    ld bc,0
        push de
        xor a
s_op:   ldirx
        pop de
s_step: ld bc,0
        add hl,bc
        inc d
        bit 6,d
        jr z,.same
        call l2next
.same:  dec ixl
        jr nz,f_line
        call l2off
f_off:
        ld a,(v_cut)
        or a
        jp nz,h_none
        nextreg 0x50,0xFF
        call slow
        ld ix,SITE_LOCAL_PLOTTER_DESCRIPTOR
        pop hl
        pop de
        pop bc
        pop af
        ret

addsg:  add hl,a                ; HL + signed A
        rla
        ret nc
        dec h
        ret
neghl:  xor a
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        ret

; line A of the hidden screen -> D = its high byte at 0x0000, writes mapped
l2at:   ld d,a
        and 0x40
        or L2_WR
        res 6,d
l2set:  push bc
        ld b,a
        ld a,(v_shown)
        or b
        ld bc,HW_PORT_LAYER2
        out (c),a
        pop bc
        ret
l2next: ld d,0
        ld a,0x40 | L2_WR
        jr l2set0
l2off:  xor a
l2set0: push bc
        ld bc,(v_shown)
        or c
        ld bc,HW_PORT_LAYER2
        out (c),a
        pop bc
        ret

; owed time + DE (units of 2 T at 3.5 MHz, DE signed)
owe:    ld hl,(v_owe)
        add hl,de
        ld (v_owe),hl
        ld a,(v_owe+2)
        adc a,0
        bit 7,d
        jr z,.p
        dec a
.p:     ld (v_owe+2),a
        ret

fast:   HLIB_SPEED_IN_ABC v_speed
        ret
slow:   HLIB_SPEED_OUT_A v_speed
        ret

; ---- the game goes to copy its buffer: first the time the skipped drawer would have taken -------------------------------
h_pre:  push af
        push de
        push hl
        ld a,(v_owe+2)
        or a
        jp m,.go                ; nothing owed: it stays on the account
        ld hl,(v_owe)
        ld e,a
        ld a,l
        and 15
        ld (v_owe),a
        xor a
        ld (v_owe+1),a
        ld (v_owe+2),a
        srl e
        rr h
        rr l
        srl e
        rr h
        rr l
        srl e
        rr h
        rr l
        srl e
        rr h
        rr l                    ; rounds of 32 T
        ld a,h
        or l
        jr z,.go
.wait:  inc de
        dec hl
        ld a,h
        or l
        jr nz,.wait
.go:    pop hl
        pop de
        pop af
        di
        call SITE_LOCAL_COMMIT_TUNE
        jp SITE_LOCAL_COMMIT+4

; ---- the copier's second call ------------------------------------------------------------------------------------------
h_commit:
        call SITE_COPIER_ENTRY
        push af
        push bc
        push de
        push hl
        call fast
        ld de,0-PASS_T/2
        call owe
        call line
        cp 128
        jr nc,.below            ; the beam is past the play area
        sub 128
        neg
        ld d,a                  ; lines to wait
        ld e,114
        mul d,e                 ; a line: 228 T
        ld hl,0
        or a
        sbc hl,de
        ex de,hl
        call owe
.beam:  call line
        cp 128
        jr c,.beam
.below: ld a,(v_back)
        ld c,a
        add a,a
        add a,PG_L2 / 2
        nextreg 0x12,a          ; shown
        xor 2
        nextreg 0x13,a          ; written from now on
        ld a,c
        xor 1
        ld (v_back),a
        ld a,L2_SHOW
        ld (v_shown),a
        call l2off
; empty it where it was drawn on
        ld a,(v_back)
        ld hl,v_num
        add hl,a
        ld b,(hl)
        ld (hl),0
        add a,high D_LISTS
        ld h,a
        ld l,0
        ld a,b
        or a
        jr z,c_empty
        nextreg 0x50,PG_DIR
c_rect:  push bc
        ld a,(hl)
        ld (c_px+1),a
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        ld (c_w+1),a
        inc l
        ld b,(hl)
        inc l
        push hl
        ld a,d
        call l2at
c_row:   push bc
c_px:   ld e,0
        ld hl,D_ZERO
c_w:    ld bc,0
        push de
        ldir
        pop de
        pop bc
        inc d
        bit 6,d
        call nz,l2next
        djnz c_row
        call l2off              ; the operands above are written with the map off
        pop hl
        pop bc
        djnz c_rect
        nextreg 0x50,0xFF
c_empty: call slow
        pop hl
        pop de
        pop bc
        pop af
        ret

; the beam's line, 255 for 256 and more
line:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        ld a,255
        ret c
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ret

; ---- the game clears the screen ----------------------------------------------------------------------------------------
h_hide: xor a
        ld (v_shown),a
        call l2off
        ld hl,0x5AFF            ; not-address: the instruction the hook stands on
        jp SITE_LOCAL_CLEAR+3

v_shift: db 0
v_cut:  db 0
v_skip: db 0
v_px:   db 0
v_py:   db 0
v_w:    db 0
v_h:    db 0
v_shown: dw 0
v_back: db 1                    ; screen B is drawn on first
v_num:  db 0,0
v_bad:  db 0
v_speed: db 0
v_owe:  ds 3,0
e_low:  db 0                    ; the directory entry in use: low byte, colour
        db 0
e_page: db 0
e_off:  dw 0
e_w:    db 0
e_h:    db 0
e_x:    db 0
e_xm:   db 0
e_y:    db 0
e_yf:   db 0
e_row:  dw 0
e_shift: db 0
e_rest: dw 0
regs:   ds 20,0                 ; the start-up tail's register block
code_end:
        ASSERT code_end <= 0x3D00       ; not-address: the ROM's font begins

; ---- start-up, called once by the loader stub ------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
WINDOW  EQU 0xA000              ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,10
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,WINDOW
        ld de,WINDOW + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        nextreg 0x55,PG_DIR
        ld hl,WINDOW + D_PAL
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x13,PG_L2 / 2 + 2
        nextreg 0x14,0xE3       ; the transparent colour
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the play area
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,127
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a               ; hidden until the game has drawn a whole picture
        ret
setup_end:

        SAVEBIN "thanatos_code.bin",ORGP,code_end-ORGP
        SAVEBIN "thanatos_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

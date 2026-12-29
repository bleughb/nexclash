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
; R, from which the game takes its chances, leaves every hook as the original's code would leave it:
;   the game's own drawer still runs for every figure, at 28 MHz, into a buffer page of its own (PG_OWN: a copy of the page
;   0x6000-0x7FFF), so its M1 cycles, registers and the interrupts taken inside it are the game's own; the hooks' own M1 cycles
;   are taken off R (enter_d, leave: the R_* constants count them).
;   Interrupts: the IM 2 vector's JR reads 0x0000: 0xF3 in the ROM (the game's own way). Every page the hooks map there holds 0
;   and a JP h_irq: an interrupt inside a hook runs the game's routine and puts its M1 cycles on the account (v_r).
; That page also holds what the figures' masks leave of the dark patches on the ground (o_cut). Layer 2 is written through the write-only map of port 0x123B at 0x0000: reads there stay the picture page's.
        DEVICE ZXSPECTRUMNEXT

ORGP    EQU 0x3884              ; not-address: the ROM's free bytes in the copy of the ROM the slot 1 page holds
PG_HOOK EQU 24                  ; not-address: Next page of slot 1: ROM bytes and this code
PG_OWN  EQU 25                  ; not-address: the figures' own buffer page, in slot 3 (the drawer) or slot 5 (o_* routines)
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
SCEN_T  EQU 240                 ; not-address: 3.5 MHz T of the hook round a scenery picture (measured)
CUT_T   EQU 7000                ; not-address: 3.5 MHz T of a pass with ground patches under figures (measured)
R_GAME  EQU -40                 ; M1 cycles: what the way through a hook adds to R, taken off: scenery
R_OWN   EQU -45                 ; a figure
R_PRE   EQU -40                 ; before the copier
R_DONE  EQU -39                 ; after it
R_IRQ   EQU -4                  ; an interrupt inside a hook
R_PAD   EQU 108                 ; h_hide: up to a round of 128
OWN     EQU 0x4000              ; not-address: slot 5 less slot 3
GROUND  EQU 88                  ; not-address: the first line of the ground
MAXP    EQU 12                  ; not-address: dark patches a pass
MAXREC  EQU 64                  ; not-address: rectangles a screen

        INCLUDE "lib/hlib_speed.asm"
        ORG ORGP
h_fig:  push af
        push bc
        HLIB_SPEED_IN_ABC v_speed
        push de
        push hl
        call enter_d
        ei
        xor a
        ld (v_cut),a
        ld a,(SITE_LOCAL_PLOTTER_DESCRIPTOR)
        ld c,a
        cp 0x80                 ; scenery takes the colours it stands on: the game's own drawer
        call z,o_scen           ; Z: a wave over figures takes their dots away first
        jr z,.find
        bit 7,c
        jr nz,h_none
.find:  ld a,h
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
; the game's own drawer goes on in the game's buffer
h_none: ld de,0-SCEN_T/2
        call owe
        ld a,R_GAME
        call leave
        ei
        call slow
        pop hl
        pop de
        pop bc
        pop af
        ld ix,SITE_LOCAL_PLOTTER_DESCRIPTOR
        jp SITE_LOCAL_PLOTTER_BODY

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
        call o_ready
        ld a,R_OWN
        call leave
        ei
        nextreg 0x53,PG_OWN     ; the game's drawer, at 28 MHz, draws in the figures' own buffer
        pop hl
        pop de
        pop bc
        pop af
        ld ix,SITE_LOCAL_PLOTTER_DESCRIPTOR
        call SITE_LOCAL_PLOTTER_BODY
        push af
        nextreg 0x53,11         ; not-address: the game's own page back at slot 3
        ld a,(v_speed)
        nextreg 0x07,a
        pop af
        ret

; ---- R and interrupts --------------------------------------------------------------------------------------------------
; Hook mode on, interrupts off (28 MHz: far shorter than the interrupt's pulse): v_r = R, bit 7 apart. AF lost.
enter_d:
        nextreg 0x55,PG_OWN
        di                      ; before the page: h_irq counts only from the reading of R on
        nextreg 0x50,PG_DIR
        ld a,r
        ld (v_r),a
        and 0x80
        ld (v_r+1),a
        ret
; Hook mode off, R = v_r + A, interrupts off. AF, HL lost.
leave:  ld hl,v_r
        di
        add a,(hl)
        and 0x7F
        inc hl
        or (hl)
        ld r,a
        nextreg 0x50,0xFF
        nextreg 0x55,5          ; not-address: the game's own page
        ret
; an interrupt in hook mode: the game's routine; what it adds to R in the original goes on the account. v_r stands in the own
; page (slot 5): while Layer 2 is written, every write below 0x4000 goes to the picture, this page's bytes included
h_irq:  push af
        push hl
        ld hl,v_r
        ld a,r
        sub (hl)
        neg
        ld (hl),a
        call SITE_LOCAL_COMMITTUNE
        ld a,r
        add a,(hl)
        add a,R_IRQ
        ld (hl),a
        pop hl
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

slow:   HLIB_SPEED_OUT_A v_speed
        ret

; ---- the game goes to copy its buffer: first the time the skipped drawer would have taken -------------------------------
h_pre:  push af
        push bc
        HLIB_SPEED_IN_ABC v_speed
        push de
        push hl
        call enter_d
        ei
        call o_cut
        call slow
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
        ld b,4
.div:   srl e
        rr h
        rr l
        djnz .div               ; rounds of 32 T
        ld a,h
        or l
        jr z,.go
.wait:  inc de
        dec hl
        ld a,h
        or l
        jr nz,.wait
.go:    nextreg 0x07,3
        ld a,R_PRE
        call leave
        ei
        call slow
        pop hl
        pop de
        pop bc
        pop af
        di
        call SITE_LOCAL_COMMITTUNE
        jp SITE_LOCAL_COMMIT+4

; ---- the copier's second call ------------------------------------------------------------------------------------------
h_commit:
        call SITE_COPIER_ENTRY
        push af
        push bc
        HLIB_SPEED_IN_ABC v_speed
        push de
        push hl
        call enter_d
        ei                      ; an interrupt in the wait or the emptying goes to h_irq: the copier's caller turns them off again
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
c_empty: ld a,R_DONE
        call leave
        call slow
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
h_hide: push af
        xor a
        ld (v_shown),a
        call l2off
        push bc
        ld b,R_PAD
        djnz $
        pop bc
        pop af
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

; ---- in the figures' own buffer page (bytes the game keeps no part of the drawer in), run at slot 5 ------------------------
        ORG SITE_LOCAL_OWN_ROOM + OWN
own:
; scenery HL. -> Z: a wave over figures already drawn. A dark patch on the ground is noted for o_cut. BC, HL kept
o_scen: ld a,(v_land)
        or a
        jr z,.new
        push bc                 ; drawn after figures: what they cut goes first, the ground is copied again for the next figure
        push hl
        call o_patch
        pop hl
        pop bc
.new:   ld a,h
        cp CUT_LO
        jr c,.patch
        cp CUT_END
        jr nc,.patch
        ld a,(v_back)
        or a
        ld a,(v_num)
        jr z,.num
        ld a,(v_num+1)
.num:   or a                    ; no figure on the hidden screen yet: nothing to take away
        jr z,.no
        ld (v_cut),a
        xor a
        ret
.no:    or 1
        ret
.patch: ld de,o_list
.p:     ld a,(de)
        inc de
        cp l
        ld a,(de)
        inc de
        jr nz,.n
        cp h
        jr z,.yes
.n:     or a
        jr nz,.p
        jr .no
; its lines and cells, clipped to the ground and the screen
.yes:   push bc
        push hl
        ld a,(hl)
        ld (.high+1),a
        inc hl
        ld a,(hl)
        and 0x3F
        add a,15
        rrca
        rrca
        rrca
        and 7
        ld (.wide+1),a
        ld hl,10                ; the call's BC under this routine's two and the hook's return, HL and DE
        add hl,sp
        ld a,(hl)
        inc hl
        ld b,(hl)               ; B = the lowest line, A = the cell
        ld c,a
.wide:  add a,0                 ; the first cell past it
        bit 7,c
        jr z,.in
        ld c,0
        dec a
        jp m,.out
        inc a
.in:    cp 33                   ; not-address: cells
        jr c,.w
        ld a,32
.w:     sub c
        jr c,.out
        jr z,.out
        ld e,a                  ; C = first cell, E = cells
        ld a,b
        inc a
.high:  sub 0
        cp GROUND
        jr nc,.top
        ld a,GROUND
.top:   ld d,a                  ; D = first line
        ld a,b
        inc a
        cp 128
        jr c,.low
        ld a,128
.low:   sub d
        jr c,.out
        jr z,.out
        ld b,a                  ; B = lines
        ld a,(v_np)
        cp MAXP
        jr nc,.out
        inc a
        ld (v_np),a
        dec a
        add a,a
        add a,a
        ld hl,v_pl
        add hl,a
        ld (hl),d
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),e
.out:   pop hl
        pop bc
        or 1
        ret

; the drawer's call data in the own page; before a pass's first figure also the colour cells, whose state its way depends on;
; and the ground when dark patches lie on it, before the first figure after any scenery
o_ready: ld hl,(SITE_LOCAL_PLOTTER_DESCRIPTOR-1)
        ld (SITE_LOCAL_PLOTTER_DESCRIPTOR-1+OWN),hl
        ld a,(SITE_LOCAL_PLOTTER_LIMIT)
        ld (SITE_LOCAL_PLOTTER_LIMIT+OWN),a
        ld a,(SITE_LOCAL_PLOTTER_LIMIT+4)
        ld (SITE_LOCAL_PLOTTER_LIMIT+4+OWN),a
        ld hl,v_first
        ld a,(hl)
        or a
        jr nz,.land
        inc (hl)
        ld hl,SITE_LOCAL_BUFFER + 0x1000
        ld de,SITE_LOCAL_BUFFER + 0x1000 + OWN
        ld bc,0x200
        ldir
.land:  ld a,(v_land)
        or a
        ret nz
        ld a,(v_np)
        or a
        ret z
        ld (v_land),a
        ld de,0-CUT_T/2
        call owe
        ld hl,SITE_LOCAL_BUFFER + 32*GROUND
        ld de,SITE_LOCAL_BUFFER + 32*GROUND + OWN
        ld bc,32*(128-GROUND)
        ldir
        ret

; the pass is drawn: a dark patch keeps the dots that the figures' masks have left in the own page
o_cut:  call o_patch
        xor a
        ld (v_np),a
        ld (v_first),a
        ret
o_patch: ld a,(v_land)
        or a
        ret z
        xor a
        ld (v_land),a
        ld a,(v_np)
        ld b,a
        ld hl,v_pl
.r:     push bc
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld e,32
        mul d,e
        add de,a
        ld a,d
        add a,high SITE_LOCAL_BUFFER
        ld d,a
.l:     push bc
        push de
        ld l,e
        ld a,d
        add a,high OWN
        ld h,a
        ld b,c
.b:     ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        djnz .b
        pop de
        pop bc
        ld a,32
        add de,a
        djnz .l
        pop hl
        pop bc
        djnz .r
        ret
o_list: dw SITE_LOCAL_PATCH_A,SITE_LOCAL_PATCH_B,SITE_LOCAL_PATCH_C,SITE_LOCAL_PATCH_D,0
v_r:    db 0,0                  ; R on the account, its bit 7
v_first: db 0                   ; the colour cells are copied in this pass
v_land: db 0                    ; the ground is copied and not yet cut
v_np:   db 0
v_pl:   ds 4*MAXP,0             ; first line, lines, first cell, cells
own_end:
        ASSERT own_end <= SITE_LOCAL_OWN_LIMIT + OWN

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
        SAVEBIN "thanatos_own.bin",own,own_end-own
        SAVEBIN "thanatos_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

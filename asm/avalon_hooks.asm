; The Legend of Avalon (Hewson, 1984, 48K) - every figure a hardware sprite over the game's own pixels
; (the game's stores keep running, so the ULA screen stays the original's). Facts: games/avalon.md; sites:
; docs/sites/avalon.json.
;
; plotter.entry draws every figure on the screen itself (HL points at the graphic's address; OR when local.plot.mode
; = 1, AND NOT otherwise). Every picture of every figure is ready made in pages of the .nex (nexclash/avalon.py,
; Art): line, inside and outline are palette entries of their own, so nothing is drawn, widened or filled here.
; - lookup: the graphic's address, or a sum of its first part for the turned pictures the game makes at 0x8000-0x83FF,
;   gives the picture's record; a graphic without one is scenery and stays on the ULA screen;
; - an erase marks the figure (V_PEND); the next call of the plotter takes it out, or, when it is a draw, puts the new
;   place and picture in: the figure keeps its sprites and its place in the order;
; - a picture is uploaded only when the entry does not hold it already.
; The hero stays in front of the rest. The hooks' time is owed (V_DEBT) and paid by running the plotter's own body at
; 28 MHz. R is kept as the original's at every return (card patch.preserve-r: see flag, rest and the fast exits); the
; game never lets an interrupt in, so none can come between.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half, built by the Patch)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
PSLOT   EQU 0x52                ; not-address: NextReg of MMU slot 2 (a picture page during an upload)
PHOME   EQU 10                  ; not-address: the game's own page of slot 2
NLIVE   EQU 8                   ; not-address: figures at most (16 patterns each: all 128)
PICS    EQU 2*0x2000            ; not-address: slot 2's first byte (an upload's picture page)
SPRP    EQU 0x57                ; not-address: the sprite attribute port
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
SELP    EQU 0x303B              ; not-address: the sprite and pattern select port
ST      EQU 6*0x2000            ; not-address: slot 6's first byte; the offsets below are in our own page
V_N     EQU ST+0            ; not-address: figures in the order
V_PEND  EQU ST+1            ; not-address: the erased figure's entry (0xFF none)
V_OVF   EQU ST+2            ; not-address: figures without a free entry (a count)
V_PG    EQU ST+3            ; not-address: the game's page of slot 6
V_KIND  EQU ST+4            ; not-address: kept 0
V_CLS   EQU ST+5            ; not-address: caller class: 0 none, 1 the hero, 2 by its picture
V_G     EQU ST+6            ; not-address: the graphic's address
V_X     EQU ST+8            ; not-address: local.plot.x
V_Y     EQU ST+10           ; not-address: local.plot.y
V_MODE  EQU ST+11           ; not-address: local.plot.mode
V_REC   EQU ST+12           ; not-address: the picture's record
V_COL   EQU ST+14           ; not-address: the palette offset, in bits 4-7
V_RW    EQU ST+15           ; not-address: the R rest writes
V_FAST  EQU ST+16           ; not-address: 1 = this call's body runs at 28 MHz
V_DEBT  EQU ST+17           ; not-address: signed: the hooks' time owed (units of 4 T at 3.5 MHz)
V_COST  EQU ST+19           ; not-address: this call's estimated time
V_SX    EQU ST+21           ; not-address: sprite X
V_SY    EQU ST+23           ; not-address: sprite Y
V_P     EQU ST+24           ; not-address: the position in paint
V_W     EQU ST+25           ; not-address: tiles left
ORDER   EQU ST+0x30             ; not-address: NLIVE entries in draw order
SHOWN   EQU ST+0x38             ; not-address: NLIVE counts of sprites on show at each position
LIVE    EQU ST+0x40             ; not-address: NLIVE x 16: used, record (2: its picture is uploaded), G (2), X (2), Y, colour
BUCK    EQU ST+0x200            ; not-address: 256 x 2: the first key of each low byte (0 none)
PCODE   EQU ST+0xE00            ; not-address: the page's code
RSAVE   EQU 29                  ; not-address: M1s from the site to save's LD A,R (JP, CALL, 13 pushes, the speed macro, POP)
RTAIL   EQU 15                  ; not-address: rest's 14 M1s after its LD R,A and the tail's JP (the displaced code runs in both)
RSTASH  EQU SITE_SCREEN_CLEAR+3 ; the clear site's two NOPs (never run): the fast body's real return
KBASE   EQU 170                 ; not-address: every call (units of 4 T at 3.5 MHz, memory waits at 28 MHz counted)
KFIG    EQU 60                  ; not-address: a figure's call: its record and key looked up
KPOS    EQU 110                 ; not-address: a position painted
KTILE   EQU 110                 ; not-address: a pattern uploaded
KB0     EQU 281                 ; not-address: plotter.entry's body: a call (fit on the recording)
KP      EQU 59                  ; not-address: a part (237 T)
KR      EQU 65                  ; not-address: a row (260 T)
DCAP    EQU 0x6000              ; not-address: the debt cap (about 1.4 frames)

        ORG 0x386E
; ---- plotter.entry: LD E,(HL) / INC HL / LD D,(HL) -> JP e_db ----------------------------------------------------
; stack after save: +0 speed, +2 IY, +4 IX, +6 BC', +8 DE', +10 HL', +12 DE, +14 BC, +16 AF, +18 HL, +20 the caller.
e_db:   call save
        ld ix,0
        add ix,sp
        ld l,(ix+18)
        ld h,(ix+19)
        ld e,(hl)               ; the graphic's address (read before the state page hides slot 6)
        inc hl
        ld d,(hl)
        ld l,(ix+20)
        ld h,(ix+21)
        call cls
        ld c,a
        ld b,0
        call work
        call flag
        call rest
        ld e,(hl)               ; the displaced LD E,(HL) / INC HL / LD D,(HL)
        inc hl
        ld d,(hl)
        jp SITE_LOCAL_PLOTTER_BODY
; ---- local.block.entry: LD A,0 / LD (nn),A -> JP e_dd / NOP / NOP ----------------------------------------------
e_clr:  call save
        call map
        call clear
        xor a
        ld (V_FAST),a           ; the clear's own code at the caller's speed
        call flag
        call rest
        ld a,14                 ; the displaced LD A,14 / LD (nn),A
        ld (SITE_LOCAL_CLEAR_FLAG),a
        jp SITE_LOCAL_CLEAR_BODY

; flag: (state page mapped) R for rest: V_RW = the R rest writes so that R at the game code the tail jumps to is the
; original's (card patch.preserve-r; the speed slot's F holds R as save read it, RSAVE M1s after the site, and RTAIL
; M1s follow rest's LD R,A up to that game code: 14 in rest, the displaced 2 or 3 and the JP); then the speed slot's F
; = V_FAST (C: the body at 28 MHz). A fast body: the caller's return address goes to RSTASH and the caller slot to
; the exit for the latched speed, so the body's RET comes to xit k with the stack as the original's.
flag:   ld ix,2
        add ix,sp
        ld a,(ix+0)             ; R at save
        ld e,a
        sub RSAVE+RTAIL
        xor e
        and 0x7F
        xor e                   ; bits 6:0 moved back, bit 7 as it was
        ld (V_RW),a
        ld a,(V_FAST)
        ld (ix+0),a
        or a
        ret z
        ld l,(ix+20)
        ld h,(ix+21)
        ld (RSTASH),hl
        ld a,(ix+1)             ; the latched speed
        ld e,a
        add a,a
        add a,e
        add a,a                 ; 6 bytes an exit
        ld hl,xit0
        add hl,a
        ld (ix+20),l
        ld (ix+21),h
        ret
; exits of the fast body: the body's RET comes here (one per latched speed); the caller's speed back, R as the
; original's on its RET (R at the exit's entry: 8 M1s to the LD A,R, 3 after the LD R,A), every register and flag as
; the body left them, then the caller's return from RSTASH (the stack word under SP as the original's: that return).
xit0:   push hl
        push af
        ld a,0
        jr xcom
xit1:   push hl
        push af
        ld a,1
        jr xcom
xit2:   push hl
        push af
        ld a,2
        jr xcom
xit3:   push hl
        push af
        ld a,3
        jr xcom
xcom:
neg_xit:
        nextreg 0x07,a          ; the caller's speed back after the fast body
        ld a,r
        ld l,a
        sub 11
        xor l
        and 0x7F
        xor l
        ld hl,(RSTASH)
neg_rx: ld r,a
        pop af
        ex (sp),hl
        ret
; save: every register and the caller's speed on the stack, then 28 MHz. The state page is not mapped yet.
save:   ex (sp),hl
        push af
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
        HLIB_SPEED_IN_SP
        pop bc                  ; the speed slot's F = R (flag turns it into V_RW)
        ld a,r
        ld c,a
        push bc
        jp (hl)
; map: the state page at slot 6, the game's page kept in V_PG. A, F lost.
map:    push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        pop bc
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        ret
; rest: the game's page and the caller's speed back (not for a fast body: its exit does that), R as flag set it,
; every register as save found it; returns to the hook's tail (the displaced code and the JP to the game).
rest:   ld a,(V_RW)
        ld e,a
        ld a,(V_PG)
        nextreg SSLOT,a
        pop hl
        pop af
        jr c,rs_f
neg_spd:
        nextreg 0x07,a
rs_f:   ld a,e
neg_r:  ld r,a
rs_p:   pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret
; work: DE = graphic, B = kind, C = class: the call's arguments into the state page, then fig.
work:   call map
        ld (V_G),de
        ld a,b
        ld (V_KIND),a
        ld a,c
        ld (V_CLS),a
        ld hl,(SITE_LOCAL_PLOT_X)
        ld (V_X),hl
        ld a,(SITE_LOCAL_PLOT_Y)
        ld (V_Y),a
        ld a,(SITE_LOCAL_PLOT_MODE)
        ld (V_MODE),a
        ld hl,KBASE
        ld (V_COST),hl
        call fig
        jp acct
; cls: HL = return address -> A = the caller's class (0: not a figure caller). DE kept.
cls:    push de
        ld de,ctab
cl_l:   ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        ld b,a
        inc de
        or c
        jr z,cl_e
        ld a,(de)
        inc de
        push af
        ld a,l
        cp c
        jr nz,cl_n
        ld a,h
        cp b
        jr nz,cl_n
        pop af
        pop de
        ret
cl_n:   pop af
        jr cl_l
cl_e:   pop de
        ret
ctab:   dw SITE_LOCAL_CALL_ROOM_DRAW+3
        db 2
        dw SITE_LOCAL_CALL_ROOM_ERASE+3
        db 2
        dw SITE_LOCAL_CALL_HERO_DRAW+3
        db 1
        dw SITE_LOCAL_CALL_HERO_ERASE+3
        db 2
        dw SITE_LOCAL_CALL_TITLE_DRAW+3
        db 1
        dw SITE_LOCAL_CALL_TITLE_ERASE+3
        db 2
        dw SITE_LOCAL_CALL_RISE_DRAW+3
        db 1
        dw SITE_LOCAL_CALL_RISE_ERASE+3
        db 2
        dw SITE_LOCAL_CALL_EXTRA_DRAW+3
        db 2
        dw SITE_LOCAL_CALL_EXTRA_ERASE+3
        db 2
        dw SITE_LOCAL_CALL_EXTRA_ERASE2+3
        db 2
        dw SITE_LOCAL_CALL_END_DRAW+3
        db 2
        dw 0
rom_end:
        SAVEBIN "av_rom.bin",e_db,rom_end-e_db

; ---- the state page's own code (Next page SPAGE at slot 6 while a hook runs) -------------------------------
        ORG PCODE
fig:    ld a,(V_CLS)
        or a
        jp z,flush
        ld a,(V_G+1)            ; a graphic in slot 6 (hidden by the state page): not followed
        and 0xE0
        cp 0xC0
        jp z,flush
        call lookup
        jp nc,flush
        ld de,KFIG
        call cost
        ld a,(V_MODE)
        dec a
        jr nz,erase
        call colour
        call find
        jp nz,draw
; the figure stands there already: its colour may have changed
        ld a,(V_PEND)
        cp c
        jr nz,ag_f
        ld a,0xFF
        ld (V_PEND),a
        jr ag_c
ag_f:   push ix
        push bc
        call flush
        pop bc
        pop ix
ag_c:   ld a,(V_COL)
        cp (ix+8)
        ret z
        ld (ix+8),a
        call place
        jp paint
; erase: the figure goes at the next call
erase:  call flush
        call find
        ret nz
        ld a,c
neg_find:
        ld (V_PEND),a
        ret
; cost: DE more units for this call. HL lost.
cost:   ld hl,(V_COST)
        add hl,de
        ld (V_COST),hl
        ret
; lookup: carry and V_REC when the graphic V_G has a picture.
lookup: ld hl,(V_G)
        ld a,h
        cp 0x84
        jr nc,lk_k
        cp 0x80
        ret c
        inc hl                  ; a picture the game made: the sum of its first part (Art.key)
        ld e,(hl)
        inc hl
        inc hl
        ld b,(hl)
        ld d,b
lk_s:   inc hl
        ld a,e
        rlca
        xor (hl)
        ld e,a
        add a,d
        ld d,a
        djnz lk_s
        ld a,d
        and 0x7F
        ld h,a
        ld l,e
lk_k:   ex de,hl                ; DE = the key
        ld h,BUCK>>9
        ld l,e
        add hl,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
lk_l:   ld a,h
        or a
        ret z                   ; no key left: carry clear
        ld a,(hl)               ; a key: high byte, record (2), then the next of the same low byte
        inc hl
        cp d
        jr z,lk_y
        inc hl
        inc hl
        bit 7,(hl)
        inc hl
        jr z,lk_l
        or a
        ret
lk_y:   ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (V_REC),hl
        scf
        ret
; colour: V_COL from the record: a fixed palette, or the object's own ink from the game's variable
colour: ld hl,(V_REC)
        ld a,(hl)
        cp 0xFF
        jr nz,co_f
        ld a,(SITE_LOCAL_OBJECT_COLOUR)
        or a
        jr nz,co_o
        ld a,(SITE_LOCAL_ROOM_COLOUR)
co_o:   and 7
neg_col:
co_f:   swapnib
        ld (V_COL),a
        ret
; find: Z, C = the entry and IX its record when the key V_G, V_X, V_Y is shown
find:   ld ix,LIVE
        ld bc,NLIVE*256
fd_l:   ld a,(ix+0)
        or a
        jr z,fd_n
        ld hl,(V_G)
        ld a,(ix+3)
        cp l
        jr nz,fd_n
        ld a,(ix+4)
        cp h
        jr nz,fd_n
        ld hl,(V_X)
        ld a,(ix+5)
        cp l
        jr nz,fd_n
        ld a,(ix+6)
        cp h
        jr nz,fd_n
        ld a,(V_Y)
        cp (ix+7)
        ret z
fd_n:   ld de,16
        add ix,de
        inc c
        djnz fd_l
        ld a,c
        or a                    ; NZ: C = NLIVE
        ret
; draw: a new place or picture, when the plotter would show any part of it
draw:   call seen
        jp nc,flush
        ld a,(V_PEND)
        cp 0xFF
        jr z,dr_new
        ld c,a                  ; the figure erased just before: its entry and place in the order stay
        ld a,0xFF
        ld (V_PEND),a
        call entry
        call fill
        call place
        jp paint
dr_new: ld a,(V_N)
        cp NLIVE
        jr c,dr_f
        ld hl,V_OVF
        inc (hl)
        ret
dr_f:   ld ix,LIVE              ; a free entry, the one that still holds the picture if there is one
        ld bc,NLIVE*256
        ld l,0xFF
dr_l:   ld a,(ix+0)
        or a
        jr nz,dr_x
        ld l,c
        ld de,(V_REC)
        ld a,(ix+1)
        cp e
        jr nz,dr_x
        ld a,(ix+2)
        cp d
        jr z,dr_g
dr_x:   ld de,16
        add ix,de
        inc c
        djnz dr_l
        ld c,l
dr_g:   call entry
        call fill
        ld (ix+0),1
        ld a,(V_CLS)
        ld (ix+9),a
        ld a,(V_N)              ; last in the order, but behind the hero
        ld b,a
        inc a
        ld (V_N),a
        ld hl,ORDER
        ld a,b
        add hl,a
        or a
        jr z,dr_p
neg_front:
        ld a,(V_CLS)
        dec a
        jr z,dr_p
        dec hl
        ld a,(hl)
        inc hl
        push hl
        ld l,a
        ld h,LIVE>>12
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,LIVE-((LIVE>>12)<<12)+9
        add hl,de
        ld a,(hl)
        pop hl
        dec a
        jr nz,dr_p
        dec hl                  ; the hero moves one up
        ld a,(hl)
        inc hl
        ld (hl),a
        dec hl
        dec b
dr_p:   ld (hl),c
        ld c,b
; repaint: every position from C to the last, then the ones no longer used
repaint:
        ld a,(V_N)
        cp c
        jr z,rp_h
        jr c,rp_h
        push bc
        call paint
        pop bc
        inc c
        jr repaint
rp_h:   ld a,c
        cp NLIVE
        ret nc
        push bc
        ld b,0
        call hide
        pop bc
        inc c
        jr rp_h
; entry: IX = entry C
entry:  ld a,c
        swapnib
        ld e,a
        ld d,0
        ld ix,LIVE
        add ix,de
        ret
; place: C = the position of entry C
place:  ld a,c
        ld hl,ORDER
        ld c,0
pl_l:   cp (hl)
        ret z
        inc hl
        inc c
        jr pl_l
; fill: the call's key and colour into entry C (IX); its picture uploaded unless the entry holds it
fill:   ld hl,(V_G)
        ld (ix+3),l
        ld (ix+4),h
        ld hl,(V_X)
        ld (ix+5),l
        ld (ix+6),h
        ld a,(V_Y)
        ld (ix+7),a
        ld a,(V_COL)
        ld (ix+8),a
        ld hl,(V_REC)
        ld a,(ix+1)
        cp l
        jr nz,fi_u
        ld a,(ix+2)
        cp h
        ret z
fi_u:
neg_up: ld (ix+1),l
        ld (ix+2),h
        push bc
        ld a,c
        add a,a
        add a,a
        add a,a
        ld bc,SELP
        out (c),a
        ld de,5                 ; record: colour, dx, dy, columns, rows, page, first pattern, patterns
        add hl,de
        ld a,(hl)
        nextreg PSLOT,a
        inc hl
        ld d,(hl)
        ld e,128
        inc hl
        ld a,(hl)
        mul d,e
        ld hl,PICS
        add hl,de
        ld d,a
        push de
        ld e,KTILE
        mul d,e
        push hl
        call cost
        pop hl
        pop de
        ld e,d
        ld c,PATP
fi_t:   ld d,8
fi_l:   DUP 16
        outi
        EDUP
        dec d
        jr nz,fi_l
        dec e
        jr nz,fi_t
        nextreg PSLOT,PHOME
        pop bc
        ret
; seen: carry when a part of the graphic at V_X, V_Y falls into the plotter's area (its own tests)
seen:   ld hl,(V_G)
        ld b,(hl)
        inc hl
se_l:   ld a,(hl)
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        push hl
        ld hl,(V_X)
        add hl,de
        ex de,hl
        pop hl
        ld a,(V_Y)
        add a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        inc d
        dec d
        jr nz,se_n
        ld d,a
        ld a,e
        cp 0xE8
        ld a,d
        jr nc,se_n
        cp 0x70
        ret c
        add a,c
        jr nc,se_n
        or a
        scf
        ret nz
se_n:   ld a,c
        add hl,a
        djnz se_l
        or a
        ret
; flush: the erased figure leaves the order
flush:  ld a,(V_PEND)
        cp 0xFF
        ret z
        ld c,a
        ld a,0xFF
        ld (V_PEND),a
        call entry
        ld (ix+0),0
        call place
        ld a,(V_N)
        dec a
        ld (V_N),a
        sub c
        jp z,repaint
        ld b,a
        ld d,h
        ld e,l
        inc hl
fl_l:   ld a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz fl_l
        jp repaint
; paint: position C's sprites, 16 a position, from its entry
paint:  ld de,KPOS
        call cost
        ld a,c
        ld (V_P),a
        ld hl,ORDER
        add hl,a
        ld c,(hl)
        call entry
        ld a,c
        swapnib
        ld b,a                  ; the first pattern
        ld l,(ix+1)
        ld h,(ix+2)
        inc hl
        ld e,(hl)               ; sprite X = x + dx + 8 + 32
        ld a,e
        rla
        sbc a,a
        ld d,a
        inc hl
        push hl
        ld l,(ix+5)
        ld h,(ix+6)
        add hl,de
        add hl,40
        ld (V_SX),hl
        pop hl
        ld a,(ix+7)             ; sprite Y = y + dy + 16 + 32: from 0xD0 on it counts from above the top
        add a,(hl)
        add a,48
        ld (V_SY),a
        inc hl
        ld d,(hl)               ; columns
        inc hl
        ld e,(hl)               ; rows
        ld a,(V_P)
        swapnib
        push bc
        ld bc,SELP
        out (c),a
        pop bc
        ld c,SPRP
pt_r:   push de
        ld hl,(V_SX)
pt_c:   out (c),l
        ld a,(V_SY)
        out (c),a
        ld a,h
        and 1
        or (ix+8)
        out (c),a
        ld a,b
        srl a
        or 0xC0
        out (c),a
        ld a,b
        rrca
        rrca
        and 0x40
        or 0x80
        out (c),a
        inc b
        add hl,16
        dec d
        jr nz,pt_c
        ld a,(V_SY)
        add a,16
        ld (V_SY),a
        pop de
        dec e
        jr nz,pt_r
        ld a,b
        and 15
        jr nz,pt_n
        ld a,16
pt_n:   ld b,a
        ld a,(V_P)
        ld c,a
; hide: the sprites of position C from number B to the ones on show; B is what it shows now
hide:   ld hl,SHOWN
        ld a,c
        add hl,a
        ld a,(hl)
        ld (hl),b
        sub b
        ret z
        ret c
        ld e,a
        ld a,c
        swapnib
        add a,b
        ld bc,SELP
        out (c),a
        ld c,SPRP
        xor a
hd_l:   out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,hd_l
        ret
; clear: the play area is wiped: every figure out
clear:
hide_sprites:
neg_clr:
        xor a
        ld (V_N),a
        dec a
        ld (V_PEND),a
        ld hl,LIVE
        ld b,NLIVE
cr_l:   ld (hl),0
        add hl,16
        djnz cr_l
        ld c,0
        jp rp_h
; acct: the call's estimated time onto the debt (capped); with a debt above 0 the body runs at 28 MHz (V_FAST) and
; its estimated saving comes off (27/32: 28 MHz with its memory waits).
acct:   ld hl,(V_COST)
        ld de,(V_DEBT)
        add hl,de
        bit 7,h
        jr nz,ac_c
        ld de,DCAP
        or a
        sbc hl,de
        add hl,de
        jr c,ac_c
        ld hl,DCAP
ac_c:   ld (V_DEBT),hl
        xor a
        ld (V_FAST),a
        bit 7,h
        ret nz
        ld a,h
        or l
        ret z
        ld a,(V_G+1)            ; a graphic in slot 6 (hidden by the state page): no estimate, no fast body
        and 0xE0
        cp 0xC0
        ret z
neg_acct:
        ld hl,(V_G)             ; HL = the plotter body's estimated time: a call, a part, a row
        ld a,(hl)
        inc hl
        ld bc,KB0
bt_l:   push af
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld d,a
        ld e,KR
        mul d,e
        ld hl,KP
        add hl,de
        add hl,bc
        ld b,h
        ld c,l
        pop hl
        add hl,a
        pop af
        dec a
        jr nz,bt_l
        ld h,b
        ld l,c
        ld d,b
        ld e,c
        ld b,3
        bsrl de,b
        or a
        sbc hl,de
        ld b,2
        bsrl de,b
        or a
        sbc hl,de
        ex de,hl
        ld hl,(V_DEBT)
        or a
        sbc hl,de
        ld (V_DEBT),hl
        ld a,1
        ld (V_FAST),a
        ret
page_end:
        SAVEBIN "av_page.bin",PCODE,page_end-PCODE

; ---- the loader stub's part: palette, clip window, sprites on (every sprite hidden) ----
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld d,0                  ; palette offset d: ink d & 7, BRIGHT d >> 3
        ld hl,colours
        ld b,0
st_o:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz st_o
        nextreg 0x4B,0          ; the transparent index of 4-bit patterns
        xor a
st_h:   nextreg 0x34,a          ; every sprite hidden
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x1C,2          ; the clip window: the plotter's play area
        nextreg 0x19,16
        nextreg 0x19,239
        nextreg 0x19,16
        nextreg 0x19,127
        nextreg 0x15,0x01       ; sprites on, sprite 127 in front
        ret
colours:                        ; 16 palettes of 16 follow (the Patch writes them)
setup_end:
        SAVEBIN "av_setup.bin",setup,setup_end-setup

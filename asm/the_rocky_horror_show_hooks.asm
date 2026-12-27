; The Rocky Horror Show (CRL, 1985, 128K): the people as hardware sprites over the game's own rooms.
;
; Each pass of the game copies the clean room to a buffer (0xC000, screen layout, 128 lines), draws the lift and doors into
; it, plots everybody in the room with ONE plotter (0x85B4, masked, any dot place), the farthest first, and copies the buffer
; to the screen without waiting. The same plotter draws pieces of the room (pillars, statues, balustrade, speech box) that
; stand before somebody plotted earlier.
;
; plot_body tells a figure from a piece by the caller's address. A figure is not plotted: from its picture in memory (the
; game turns and exchanges pictures there) the hook makes two 1-bit planes, A and B: together each dot's palette entry, 0 clear,
; 1 a line of the drawing, 2 inside it, 3 the outline round it (1 dot; every figure's box has the room). A piece clears its
; dots from both planes of the figures noted before it, then the game plots it as ever. At the buffer's copy the planes go to the half of the pattern memory not shown,
; and an interrupt changes all sprites in one border: the first after the copy's start when the beam is above line 103,
; else the second. The hero in the lift is drawn by other code: his OR is left out and he joins the list with the lift's
; lines cleared from him.
;
; The game has no clock but its own work, so a plot left out is waited out (exact table by width, height and dot place), less
; the hooks' own time since the last one (hlib_pace's debt). R moves on by what the plot counts: the game reads it for chance.
;
; Painting is data only (page PAINT_PAGE and the next, at 0x0000 while patterns are made or sent): which figures have their
; outline, and for any picture of the game a map of palette entries, found by the picture's own bytes (the game moves and turns
; pictures in memory). Entries 4 to 15 of each figure's 16 colours are free.
;
; Memory: code, tables, state and planes in page CODE_PAGE, mapped at 0x2000 only while a hook body runs. The veneers and
; two short stacks are in RAM the game never touches (0x8101, 0x66D1). The interrupt table's bytes point to 0x6767 instead of
; 0x8181, so v_int sees every interrupt of every handler: the play handler writes port 0x7FFD, which puts the ROM back in
; slots 0 and 1; v_int gives slot 1 back the page the interrupt found there.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24                ; not-address: a Next page number
PAINT_PAGE EQU 25               ; not-address: a Next page number; the pages' layout (made by the engine):
LUT     EQU 0x0000              ; not-address: in the paint page: two dots a byte from four bits of A and four of B
OPAQUE  EQU 0x0200              ; not-address: in every paint page: a pattern byte -> 15 for each dot that is not clear
OUTL    EQU 0x0300              ; not-address: in the first: 0xFF or 0 by role: the outline is shown or not
PDIR    EQU 0x0310              ; not-address: in the first: the painted pictures: check, page, address; page 0 ends it
MAX_FIG EQU 12                  ; not-address: figures a list holds
MAX_SPR EQU 40                  ; not-address: sprites a set holds
E_LEN   EQU 12                  ; not-address: bytes of a list entry
; list entry: +0 x, +1 y + 32, +2 plane width in bytes (even), +3 plane height (16 or 32), +4 palette offset, +5 A, +7 B, +9 paint page (0 none), +10 its map
POOL_LEN EQU 0x6C0              ; not-address: plane bytes for one pass's figures
; the hooks' own time outside a window at 3.5 MHz, sixteenths of a line (counted: veneer, entry, exit)
T_OWN   EQU 104                 ; not-address: a figure's plot
T_PIECE EQU 62                  ; not-address: a piece's plot, before the game's own
T_HOOK  EQU 42                  ; not-address: the other hooks
T_INT   EQU 36                  ; not-address: v_int around the game's handler
T_MAN   EQU 543                 ; not-address: the hero ORed over the lift's door: 32 lines of 2 bytes at 0x8439
BEAM_LAST EQU 103               ; not-address: a copy that starts on this line or later changes the sprites at the second interrupt
LINE_INT EQU 248                ; not-address: the line of the interrupt, 128K timing
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311            ; not-address: lines a frame, 128K timing
        INCLUDE "lib/hlib_speed.asm"

; the hook body begins: own stack, every register kept on it, R noted, 28 MHz
        MACRO ENTER
        ld (v_sp),sp
        ld sp,h_top
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,1
        ld (v_busy),a
        HLIB_SPEED_IN_ABC v_speed
        ENDM

        ORG 0x2000
page:
        INCLUDE "lib/hlib_pace.asm"

; leave: the hook body's end. v_rd = what R is to move on by. Registers from the hook's stack, the caller's speed and stack.
leave:  ld a,(v_r)
        ld b,a
        ld a,(v_rd)
        add a,b
        xor b
        and 0x7F
        xor b
        ld (v_ro),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT_A v_speed
        xor a
        ld (v_busy),a
        ld a,(v_ro)
        ld r,a
        pop af
        ld sp,(v_sp)
        jp v_out

; own: HL sixteenths of a line the hooks took outside every window: kept until the next figure's window
own:    ld de,(v_own)
        add hl,de
        ld (v_own),hl
        ret

; settle: that time and the interrupts' go to the debt
settle: ld hl,v_ic
        ld a,(hl)
        ld (hl),0
        ld hl,(v_own)
        ld de,T_INT
        or a
        jr z,.d
        ld b,a
.l:     add hl,de
        djnz .l
.d:     ld de,0
        ld (v_own),de
        jp hlib_debt_add

; win_open / win_wait (HL = the time to fill): a pace window, held while the game's interrupt handler runs
win_open:
        call hlib_pace_open
        ld a,1
        ld (v_win),a
        ret
win_wait:
        ld a,(v_speed)
        call hlib_pace_wait
        xor a
        ld (v_win),a
        ret

; ---------------------------------------------------------------- a pass begins (0x97FC): the other list, empty
pass_body:
        ENTER
        ld a,(v_half)
        xor 1
        ld (v_half),a
        call list_new
        ld a,R_HOOK
        ld (v_rd),a
        ld hl,T_HOOK
        call own
        jp leave

; list_new: the list of half v_half emptied. list_at: IX = its header (+0 figures, +1 the next free plane byte), HL = its entries
list_new:
        call list_at
        ld (ix+0),0
        ld hl,pools
        ld a,(v_half)
        or a
        jr z,.a
        ld hl,pools + POOL_LEN
.a:     ld (ix+1),l
        ld (ix+2),h
        ret
list_at:
        ld ix,list0
        ld hl,list0 + 3
        ld a,(v_half)
        or a
        ret z
        ld ix,list1
        ld hl,list1 + 3
        ret

; ---------------------------------------------------------------- the plotter (0x85B4)
; C x, B line, HL picture (width x height bytes ink, as many mask), E width in bytes, D height; the caller's address on the
; stack. Back with carry: a figure, done (BC, DE, HL as they came, IX = BC, IYh = D, IYl = E + 1 as the plotter leaves them).
; Back without carry: a piece of the room, the game plots it.
plot_body:
        ENTER
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = where the caller goes on
        ld hl,who_tab
        call find
        jp nc,piece
        inc a
        jr nz,.role
        ld de,(SITE_LOCAL_FIGURE_ROUTINE)       ; everybody in the figure table: who, by the routine that gave the picture
        ld hl,role_tab
        call find
        jp nc,piece
        inc a
.role:  dec a
        ld (v_role),a
; the plot's time and R count, by size and dot place
        ld de,(h_top - 6)       ; E width, D height
        ld (v_w),de
        ld hl,size_tab
        ld b,SIZES
        ld c,0
.z:     ld a,(hl)
        inc hl
        cp e
        jr nz,.zn
        ld a,(hl)
        cp d
        jr z,.zf
.zn:    inc hl
        inc c
        djnz .z
        jp piece                ; a size no figure of the game has: drawn as ever
.zf:    ld a,(h_top - 4)        ; C: x
        and 7
        ld l,a
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,l                 ; size x 8 + dot place
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de               ; x 3
        ld de,tr_tab
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_time),de
        ld a,(hl)
        add a,R_PLOT
        ld c,a
        ld a,(h_top - 3)        ; B: the line
        ld b,a
        ld a,(v_h)
        add a,b
        xor b
        and 0xC0
        jr z,.r
        dec c                   ; a plot that crosses into the next third of the screen counts two less
        dec c
.r:     ld a,c
        ld (v_rd),a
; room in the list and in the planes?
        call new_entry
        jr c,piece
        call settle
        call win_open
        ld hl,(h_top - 8)       ; the picture
        ld a,(v_w)
        dec a
        call z,inset
        call planes
        ld hl,(h_top - 4)       ; as the plotter leaves the registers: IX = BC, IY = height, width + 1
        ld (h_top - 10),hl
        ld hl,(h_top - 6)
        inc l
        ld (h_top - 12),hl
        ld a,1
        ld (h_top - 2),a        ; F: carry
        ld hl,(v_time)
        ld de,T_OWN
        or a
        sbc hl,de
        call win_wait
        jp leave

; inset: the 8 x 8 picture at HL fills its box: one dot in and down in a 16 x 16 one, so that its outline has room. HL = that
inset:  dec (iy+0)
        dec (iy+1)
        ld de,sbuf
        xor a
        call .half
        ld a,0xFF
        call .half
        ld hl,0x1002
        ld (v_w),hl
        ld hl,sbuf
        ret
.half:  ld c,a                  ; the empty bits: 0 ink, 1 mask
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld b,8
.r:     ld a,c
        rra
        ld a,(hl)
        inc hl
        rra
        ld (de),a
        inc de
        ld a,c
        rra                     ; bit 7 = the dot pushed out, the rest empty
        ld (de),a
        inc de
        djnz .r
        ld b,14
        ld a,c
.e:     ld (de),a
        inc de
        djnz .e
        ret

; find: DE looked up in the table at HL (word, byte; ends with a word below 0x100). Carry and A = the byte, or no carry.
find:   ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or a
        ret z
        ld a,(hl)
        inc hl
        ex de,hl
        sbc hl,bc
        add hl,bc
        ex de,hl
        jr nz,find
        scf
        ret

; ---- a piece of the room: its dots are cleared from the figures noted before it
piece:  xor a
        ld (h_top - 2),a        ; F: no carry
        ld a,R_PIECE
        ld (v_rd),a
        ld hl,T_PIECE
        call own
        call list_at
        ld a,(ix+0)
        or a
        jp z,leave
        ld (v_i),a
        push hl
        call hlib_debt_open
        pop iy
.e:     call cut
        ld de,E_LEN
        add iy,de
        ld hl,v_i
        dec (hl)
        jr nz,.e
        xor a
        call hlib_debt_close
        jp leave

; cut: IY = a list entry; the piece's dots (its ink, and where its mask is 0) cleared from both planes. IY kept.
cut:    ld a,(h_top - 3)
        add a,32
        ld b,a                  ; B = the piece's first line + 32
        ld c,(iy+1)
        cp c
        jr nc,.f
        ld a,c
.f:     ld (v_r0),a             ; the first line of both
        ld a,(h_top - 5)
        add a,b
        ld d,a                  ; the piece's end
        ld a,(iy+3)
        add a,c                 ; the figure's
        cp d
        jr c,.g
        ld a,d
.g:     ld hl,v_r0
        sub (hl)
        ret c
        ret z
        ld (v_rows),a
        ld a,(hl)
        sub b
        ld (v_pr),a             ; lines of the piece above the first
        ld a,(hl)
        sub c
        ld (v_fr),a             ; lines of the figure above it
        xor a
        ld (v_j),a
.col:   ld a,(v_j)              ; HL = x of the piece's byte column less the figure's x
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(h_top - 4)
        ld e,a
        ld d,0
        add hl,de
        ld e,(iy+0)
        or a
        sbc hl,de
        ld a,l
        and 7
        ld (.sh + 1),a
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l                    ; HL = the plane column, -1 the one left of it
        ld a,h
        or a
        jr z,.p
        inc a
        jp nz,.next
        ld a,l
        inc a
        jp nz,.next             ; more than one column to the left
        ld (.m0 + 1),a          ; the left part lies outside
        dec a
        ld (.m1 + 1),a
        jr .in
.p:     ld a,l
        cp (iy+2)
        jp nc,.next
        inc a
        cp (iy+2)
        ld a,0
        jr nc,.q                ; the right part lies outside
        dec a
.q:     ld (.m1 + 1),a
        ld a,0xFF
        ld (.m0 + 1),a
.in:    push hl
        ld a,(v_fr)
        ld d,a
        ld e,(iy+2)
        mul d,e
        pop hl
        add hl,de
        ld e,(iy+5)
        ld d,(iy+6)
        add hl,de               ; the plane byte
        ld d,(iy+2)
        ld e,(iy+3)
        mul d,e
        dec de
        ld (.p1 + 2),de         ; to the other plane
        ld a,(iy+2)
        dec a
        sub e
        ld e,a
        ld a,0
        sbc a,d
        ld d,a
        dec de
        ld (.ws + 2),de         ; and back to the next row
        push hl
        ld a,(v_pr)
        ld d,a
        ld a,(h_top - 6)
        ld e,a
        ld (.w + 1),a
        mul d,e
        ld a,(v_j)
        add de,a
        ld hl,(h_top - 8)
        add hl,de
        push hl
        pop ix                  ; IX = the piece's ink
        ld de,(h_top - 6)
        mul d,e
        add hl,de
        ex de,hl
        pop hl
        push iy
        push de
        pop iy                  ; IY = its mask
        ld a,(v_rows)
        ld c,a
.row:   ld a,(iy+0)
        cpl
        or (ix+0)
        ld d,a
        ld e,0
.sh:    ld b,0
        bsrl de,b
        ld a,d
.m0:    and 0
        cpl
        ld d,a
        ld a,e
.m1:    and 0
        cpl
        ld e,a
        ld a,(hl)
        and d
        ld (hl),a
        inc hl
        ld a,(hl)
        and e
        ld (hl),a
.p1:    add hl,0
        ld a,(hl)
        and d
        ld (hl),a
        inc hl
        ld a,(hl)
        and e
        ld (hl),a
.ws:    add hl,0
.w:     ld de,0
        add ix,de
        add iy,de
        dec c
        jr nz,.row
        pop iy
.next:  ld hl,v_j
        inc (hl)
        ld a,(h_top - 6)
        cp (hl)
        jp nz,.col
        ret

; ---------------------------------------------------------------- a list entry and its planes
; new_entry: v_w x v_h bytes, v_role, x and line from the caller's C and B: IY = the entry, its planes empty. Carry: no room.
new_entry:
        call list_at
        ld a,(ix+0)
        cp MAX_FIG
        ccf
        ret c
        ld d,a
        ld e,E_LEN
        mul d,e
        add hl,de
        push hl
        pop iy
        ld a,(v_w)
        inc a
        and 0xFE
        ld d,a
        ld (iy+2),a
        ld a,(v_h)
        add a,15
        and 0xF0
        ld e,a
        ld (iy+3),a
        mul d,e                 ; DE = a plane's bytes
        ld l,(ix+1)
        ld h,(ix+2)
        ld (iy+5),l
        ld (iy+6),h
        push hl
        add hl,de
        ld (iy+7),l
        ld (iy+8),h
        add hl,de
        ld b,h
        ld c,l                  ; BC = behind both
        ld de,pools + POOL_LEN
        ld a,(v_half)
        or a
        jr z,.l
        ld de,pools + 2 * POOL_LEN
.l:     ex de,hl
        or a
        sbc hl,bc
        pop hl
        ret c
        ld (ix+1),c
        ld (ix+2),b
        inc (ix+0)
        ld a,(h_top - 4)
        ld (iy+0),a
        ld a,(h_top - 3)
        add a,32
        ld (iy+1),a
        ld a,(v_role)
        swapnib
        ld (iy+4),a
; both planes empty
        push hl
        ld h,b
        ld l,c
        pop bc
        or a
        sbc hl,bc
        ld d,b
        ld e,c
        ld b,h
        ld c,l
        ld h,d
        ld l,e
        inc de
        dec bc
        ld (hl),0
        ldir
        or a
        ret

; planes: IY = the entry, HL = the picture (v_w x v_h ink, then mask), v_role. The solid dots: ink (entry 1), and the mask's blank
; dots that touch no dot outside the figure (entry 2; diagonals too: the game's rim of paper colour is left out). Round them the
; outline (entry 3): the dots above, below, left and right, where the paint page's OUTL has 0xFF for the role.
planes: ld (v_pic),hl
        ld de,(v_w)
        mul d,e
        add hl,de
        ld (v_msk),hl
; 1 the outside: mask and no ink, rows with a full byte between them
        ex de,hl                ; DE = mask
        ld hl,(v_pic)
        ld bc,ubuf
        ld a,0xFF
        ld (bc),a
        inc bc
        ld a,(v_h)
        ld ixh,a
.ar:    ld a,(v_w)
        ld ixl,a
.ab:    ld a,(hl)
        cpl
        ex de,hl
        and (hl)
        ex de,hl
        ld (bc),a
        inc hl
        inc de
        inc bc
        dec ixl
        jr nz,.ab
        ld a,0xFF
        ld (bc),a
        inc bc
        dec ixh
        jr nz,.ar
; 2 each dot of it with its left and right neighbours
        ld hl,ubuf
        ld de,dbuf
        ld a,(v_h)
        ld ixh,a
.br:    ld a,(v_w)
        ld ixl,a
.bb:    ld a,(hl)
        rra
        inc hl
        ld c,(hl)
        ld a,c
        rra
        ld b,a
        inc hl
        ld a,(hl)
        rla
        ld a,c
        rla
        or b
        or c
        ld (de),a
        inc de
        dec hl
        dec ixl
        jr nz,.bb
        inc hl
        dec ixh
        jr nz,.br
        ld a,0xFF
        ld b,5                  ; (the row below the last is outside; dbuf's lead is the row above the first)
.fp:    ld (de),a
        inc de
        djnz .fp
; 3 the body: ink, or not (outside, or touching it, above and below too); rows with an empty byte between them
        ld a,(v_w)
        ld (.d2 + 2),a
        ld b,a
        neg
        ld (.d1 + 2),a
        inc b
        inc b
        ld hl,bbuf
        xor a
.zt:    ld (hl),a
        inc hl
        djnz .zt
        ld b,h
        ld c,l
        ld ix,dbuf
        ld de,(v_pic)
        ld hl,(v_msk)
        push iy
        ld a,(v_h)
        ld iyh,a
.cr:    ld a,(v_w)
        ld iyl,a
.d1:    ld a,(ix+0)
        or (ix+0)
.d2:    or (ix+0)
        or (hl)
        cpl
        ex de,hl
        or (hl)
        ex de,hl
        ld (bc),a
        inc hl
        inc de
        inc ix
        inc bc
        dec iyl
        jr nz,.d1
        xor a
        ld (bc),a
        inc bc
        dec iyh
        jr nz,.cr
        ld a,(v_w)
        ld d,a
        xor a
.zb:    ld (bc),a
        inc bc
        dec d
        jr nz,.zb
        pop iy
; 4 A = the solid dots and the outline, B = the outline
        ld a,PAINT_PAGE
        call slot0
        ld a,(v_role)
        add a,LOW OUTL
        ld l,a
        ld h,HIGH OUTL
        ld a,(hl)
        ld (.om + 1),a
        ld d,(iy+2)
        ld e,(iy+3)
        mul d,e
        ld (.pb + 2),de         ; from a plane to the other
        ld e,(iy+5)
        ld d,(iy+6)
        ld a,(v_w)
        ld c,a
        and 1
        ld (v_odd),a
        ld b,0
        ld hl,bbuf + 2
        add hl,bc               ; the first solid byte
        ld a,c
        inc a
        ld (.o2 + 2),a
        neg
        ld (.o1 + 2),a
        push iy
        ld a,(v_h)
        ld iyh,a
        push hl
        pop ix
        dec hl
.or:    ld a,(v_w)
        ld iyl,a
.ob:    ld a,(hl)
        rra
        inc hl
        ld c,(hl)
        ld a,c
        rra
        ld b,a
        inc hl
        ld a,(hl)
        rla
        ld a,c
        rla
        or b
        or c
.o1:    or (ix+0)
.o2:    or (ix+0)
        xor c                   ; round the solid dots
.om:    and 0
        ld b,a
        push de
.pb:    add de,0
        ld (de),a
        pop de
        ld a,b
        or c
        ld (de),a
        inc de
        inc ix
        dec hl
        dec iyl
        jr nz,.ob
        inc hl
        inc ix
        ld a,(v_odd)
        add de,a
        dec iyh
        jr nz,.or
        pop iy
; 5 the lines: out of A, into B; and the picture's check: E = the sum of its ink bytes, D = the sum of the sums
        ld e,(iy+5)
        ld d,(iy+6)
        ld l,(iy+7)
        ld h,(iy+8)
        push hl
        pop ix
        ld hl,0
        ld (v_chk),hl
        ld hl,(v_pic)
        ld a,(v_h)
.kr:    ld (v_rows),a
        ld a,(v_w)
        ld b,a
.kb:    ld c,(hl)
        inc hl
        ld a,c
        or (ix+0)
        ld (ix+0),a
        inc ix
        ld a,(de)
        cpl
        or c
        cpl
        ld (de),a
        inc de
        push hl
        ld hl,v_chk
        ld a,c
        add a,(hl)
        ld (hl),a
        inc hl
        add a,(hl)
        ld (hl),a
        pop hl
        djnz .kb
        ld a,(v_odd)
        add de,a
        ld b,0
        ld c,a
        add ix,bc
        ld a,(v_rows)
        dec a
        jr nz,.kr
; 6 is this picture painted?
        ld (iy+9),0
        ld de,(v_chk)
        ld hl,PDIR
.dl:    ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc c
        dec c
        jr z,.nd
        cp e
        jr nz,slot0.dn
        ld a,b
        cp d
        jr nz,slot0.dn
        ld (iy+9),c
        inc hl
        ld a,(hl)
        ld (iy+10),a
        inc hl
        ld a,(hl)
        ld (iy+11),a
.nd:    ld a,255
        ; falls through
; slot0: page A at 0x0000 (255: the ROM), kept over an interrupt. A kept
slot0:  ld (v_s0),a
        nextreg 0x50,a
        ret
.dn:    inc hl
        inc hl
        inc hl
        jr planes.dl

; ---------------------------------------------------------------- the hero in the lift
; lift_body: after the lift's picture went into the buffer. The strip no longer holds him (his OR into it is a NOP now); when he
; is inside he is the pass's first figure: 32 lines from strip row 48, only the rows the game shows, the lift's lines before him.
lift_body:
        ENTER
        ld a,R_LIFT
        ld (v_rd),a
        ld hl,T_HOOK
        call own
        ld a,(SITE_LOCAL_LIFT_HERO)
        or a
        jp z,leave
        call hlib_debt_open
        ld a,(SITE_LOCAL_HERO_RECORD)
        cp 7                    ; not-address: a room number
        ld a,(SITE_LOCAL_LIFT_PLACE)
        jr nz,.r4
        ld bc,0x5815            ; not-address: the line 56 + 32 and the column 21
        add a,b
        ld b,a                  ; his line + 32
        sub 120                 ; not-address: 56 + 32 + 32: rows shown = 32 - the lift's place
        neg
        jr z,.no
        jp m,.no
        ld d,0                  ; the first row shown
        ld e,a                  ; behind the last
        jr .go
.r4:    ld c,22                 ; not-address: a screen column
        sub 40
        add a,32
        ld b,a                  ; his line + 32
        ld a,40                 ; not-address: 8 + 32: the shaft's first line
        sub b
        jr nc,.t
        xor a
.t:     cp 32
        jr nc,.no
        ld d,a
        ld e,32
.go:    call man
.no:    xor a
        call hlib_debt_close
        jp leave

; man_body: in place of the OR of the hero over the lift's door: HL picture, B and C in characters. The OR's time is waited out.
man_body:
        ENTER
        ld a,R_MAN
        ld (v_rd),a
        call settle
        call win_open
        ld bc,(h_top - 4)
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,32
        ld b,a
        ld de,32                ; rows 0 to 31
        call man
        ld hl,(h_top - 6)       ; as 0x8439 leaves the registers: IY = DE, IX = 0
        ld (h_top - 12),hl
        ld hl,0
        ld (h_top - 10),hl
        ld hl,T_MAN - T_OWN
        call win_wait
        jp leave

; man: B = his line + 32, C = his column, D = the first row shown, E = behind the last. He becomes the list's only figure.
man:    push de
        push bc
        call list_new
        xor a
        ld (v_role),a
        ld hl,0x2002
        ld (v_w),hl
        call new_entry
        pop bc
        push bc
        ld (iy+1),b
        ld a,c
        add a,a
        add a,a
        add a,a
        ld (iy+0),a
        ld hl,(SITE_LOCAL_LIFT_PICTURE + 1)
        call planes
        pop bc
        pop de
        ld l,(iy+5)
        ld h,(iy+6)
        push hl
        pop ix
        xor a
        ld (v_i),a
        ld a,b
        sub 32
        ld b,a                  ; the line on the screen
.r:     ld a,(v_i)
        cp d
        jr c,.none
        cp e
        jr nc,.none
        push bc
        push de
        ld d,b
        ld e,c
        sla e
        sla e
        sla e
        pixelad                 ; HL = 0x4000 + the line's byte
        pop de
        ld a,h
        add a,HIGH (SITE_BUFFER_BASE - HW_SCREEN)
        ld h,a
        ld a,(hl)
        cpl
        ld c,a
        and (ix+0)
        ld (ix+0),a
        ld a,c
        and (ix+64)             ; the other plane: 32 rows of 2 bytes on
        ld (ix+64),a
        inc l
        ld a,(hl)
        cpl
        ld c,a
        and (ix+1)
        ld (ix+1),a
        ld a,c
        and (ix+65)
        ld (ix+65),a
        pop bc
        jr .n
.none:  xor a
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+64),a
        ld (ix+65),a
.n:     inc ix
        inc ix
        inc b
        ld hl,v_i
        inc (hl)
        bit 5,(hl)
        jr z,.r
        ret

; ---------------------------------------------------------------- the buffer goes to the screen: the sprites of the list
copy_body:
        ENTER
        call hlib_debt_open
        call send
        ld a,R_HOOK
        ld (v_rd),a
        ld a,T_HOOK
        call hlib_debt_close
        jp leave

; send: the current list as sprites in the pattern half not shown, and when they change
send:   xor a
        ld (v_pend),a
        ld (v_k),a
        ld a,(v_nb)
        xor 64
        ld (v_nb),a
        srl a                   ; two 4-bit patterns to a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        call list_at
        ld a,(ix+0)
        ld (v_i),a
        push hl
        pop iy
        ld de,a_tab
.f:     ld a,(v_i)
        or a
        jr z,.when
        dec a
        ld (v_i),a
        call figure
        ld bc,E_LEN
        add iy,bc
        jr .f
.when:  ld a,255
        call slot0
        call hlib_line
        ld bc,BEAM_LAST
        or a
        sbc hl,bc
        jr c,.one
        ld bc,LINE_INT - BEAM_LAST
        or a
        sbc hl,bc
        jr nc,.one
        ld a,2
        jr .p
.one:   ld a,1
.p:     ld (v_pend),a
        ret

; figure: IY = the entry, DE = the next attributes. Tiles column by column.
figure: ld l,(iy+10)
        ld h,(iy+11)
        ld (v_map),hl
        ld a,(iy+9)
        or a
        ld hl,tile
        jr z,.pg
        ld hl,ptile
.pg:    ld (.tc + 1),hl
        jr nz,.pp
        ld a,PAINT_PAGE
.pp:    call slot0              ; every paint page begins with the same tables
        ld a,(iy+2)
        srl a
        ld (v_tc),a
        xor a
        ld (v_tx),a
.tx:    xor a
        ld (v_ty),a
.ty:    ld a,(v_k)
        cp MAX_SPR
        ret nc
        call attrs
        push de
.tc:    call tile
        pop de
        ld a,(v_ty)
        add a,16
        ld (v_ty),a
        cp (iy+3)
        jr nz,.ty
        ld hl,v_tx
        inc (hl)
        ld a,(v_tc)
        cp (hl)
        jr nz,.tx
        ret

; attrs: the tile's five attributes to DE
attrs:  ld a,(v_tx)
        swapnib                 ; x 16
        ld l,a
        ld h,0
        ld a,(iy+0)
        add hl,a
        ld a,32
        add hl,a
        ld a,l
        ld (de),a
        inc de
        ld a,(v_ty)
        add a,(iy+1)
        ld (de),a
        inc de
        ld a,h
        or (iy+4)
        ld (de),a
        inc de
        ld a,(v_k)
        ld hl,v_nb
        add a,(hl)
        ld l,a
        srl a
        or 0xC0                 ; shown, a fifth byte follows
        ld (de),a
        inc de
        ld a,l
        rrca
        rrca
        and 0x40
        or 0x80                 ; a 4-bit pattern, and which half of the slot
        ld (de),a
        inc de
        ld hl,v_k
        inc (hl)
        ret

; tile: 16 rows of two bytes of each plane as a 4-bit pattern. ptile: the same with a map's entries where it has any
tile:   ld hl,eight
        jr ptile.go
ptile:  ld hl,peight
.go:    ld (.e1 + 1),hl
        ld (.e2 + 1),hl
        ld a,(v_ty)
        ld d,a
        ld e,(iy+2)
        mul d,e
        ld a,(v_tx)
        add a,a
        add de,a
        ld l,(iy+7)
        ld h,(iy+8)
        add hl,de
        push hl
        pop ix                  ; IX = the B plane
        ld l,(iy+5)
        ld h,(iy+6)
        add hl,de
        ex de,hl                ; DE = the A plane
        ld a,(iy+2)
        dec a
        ld (.a + 1),a
        ld (.b + 1),a
        push iy
        ld iy,(v_map)
        ld h,HIGH LUT
        ld c,0x5B
        ld a,16
.r:     ld (v_rows),a
.e1:    call eight
        inc de
        inc ix
.e2:    call eight
.a:     ld a,0
        add de,a
        push de
.b:     ld de,0
        add ix,de
        pop de
        ld a,(v_rows)
        dec a
        jr nz,.r
        ld (v_map),iy
        pop iy
        ret
; the table's place for eight dots' left and right four: DE = A byte, IX = B byte
        MACRO LEFT4
        ld a,(de)
        swapnib
        xor (ix+0)
        and 0x0F
        xor (ix+0)
        swapnib
        ld l,a
        ENDM
        MACRO RIGHT4
        ld a,(de)
        swapnib
        xor (ix+0)
        and 0xF0
        xor (ix+0)
        ld l,a
        ENDM
eight:  LEFT4
        ld a,(hl)
        out (c),a
        inc h
        ld a,(hl)
        out (c),a
        dec h
        RIGHT4
        ld a,(hl)
        out (c),a
        inc h
        ld a,(hl)
        out (c),a
        dec h
        ret
peight: LEFT4
        call .two
        RIGHT4
.two:   call .one
        inc h
        call .one
        dec h
        ret
.one:   ld b,(hl)               ; two dots as drawn
        push hl
        ld h,HIGH OPAQUE
        ld l,b
        ld a,(iy+0)
        inc iy
        and (hl)                ; the map's entries where a dot is
        ld l,a
        ld a,(hl)
        cpl
        and b
        or l
        pop hl
        out (c),a
        ret

; ---------------------------------------------------------------- pictures that end
; room_body: a new room's picture is about to replace the old one: the figures of the old one stay as long as it does (off at
; the second interrupt from here) and the pass's list begins again
room_body:
        ENTER
        ld a,(v_off)
        or a
        jr nz,.on
        ld a,2
        ld (v_off),a
.on:    xor a
        ld (v_pend),a
        call list_new
        ld a,R_HOOK
        ld (v_rd),a
        jp leave
; off_body: the picture is gone at once (death, start page)
off_body:
        ENTER
        xor a
        ld (v_pend),a
        ld (v_off),a
        call hide
        ld a,R_OFF
        ld (v_rd),a
        jp leave
; end_body: the last line of text goes over the picture on the screen, lines 48 to 55: the figures shown (the other list) get out
; of its way
end_body:
        ENTER
        ld a,(v_half)
        xor 1
        ld (v_half),a
        call list_at
        ld a,(ix+0)
        or a
        jr z,.x
        ld b,a
        push hl
        pop iy
.f:     push bc
        ld a,80                 ; not-address: line 48 + 32
.l:     ld c,a
        sub (iy+1)
        jr c,.n
        cp (iy+3)
        jr nc,.n
        ld d,a
        ld e,(iy+2)
        mul d,e
        ld l,(iy+5)
        ld h,(iy+6)
        add hl,de
        push hl
        call .wipe
        ld d,(iy+2)
        ld e,(iy+3)
        mul d,e
        pop hl
        add hl,de
        call .wipe
.n:     ld a,c
        inc a
        cp 88                   ; not-address: line 56 + 32
        jr nz,.l
        pop bc
        ld de,E_LEN
        add iy,de
        djnz .f
        call send
.x:     ld a,R_HOOK
        ld (v_rd),a
        jp leave
.wipe:  ld b,(iy+2)
        xor a
.z:     ld (hl),a
        inc hl
        djnz .z
        ret

; ---------------------------------------------------------------- the interrupt
; int_in: the sprites change when it is their time; the game's own speed for its handler. AF, BC lost.
int_in: ld bc,0x243B            ; not-address: the register select port
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_ispd),a
        nextreg 0x07,3
        nextreg 0x50,255        ; the game's handler has the ROM
        push de
        push hl
        ld hl,v_off
        ld a,(hl)
        or a
        jr z,.p
        dec (hl)
        call z,hide
.p:     ld hl,v_pend
        ld a,(hl)
        or a
        jr z,.t
        dec (hl)
        call z,commit
.t:     ld a,(v_win)
        or a
        jr z,.c
        call hlib_pace_hold
        jr .s
.c:     ld hl,v_ic
        inc (hl)
.s:     pop hl
        pop de
        ld a,(v_busy)
        or a
        ld a,(v_speed)
        jr nz,.b
        ld a,(v_ispd)
.b:     nextreg 0x07,a
        ret
int_out:
        ld a,(v_s0)
        nextreg 0x50,a
        ld a,(v_ispd)
        nextreg 0x07,a
        ld a,(v_win)
        or a
        ret z
        push hl
        call hlib_pace_resume
        pop hl
        ret

; commit: the set made is shown, sprites beyond it off. NextREGs only: a hook may be sending patterns through the ports.
commit: ld hl,a_tab
        ld b,0
        ld a,(v_k)
        or a
        jr z,.rest
.s:     ld a,b
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        nextreg 0x38,a
        ld a,c
        nextreg 0x39,a
        inc b
        ld a,(v_k)
        cp b
        jr nz,.s
.rest:  ld a,(v_n)
        ld c,a
        ld a,b
        ld (v_n),a
.o:     ld a,b
        cp c
        ret nc
        nextreg 0x34,a
        nextreg 0x38,0
        inc b
        jr .o
; hide: every sprite off
hide:   ld a,(v_n)
        ld c,a
        xor a
        ld (v_n),a
        ld b,a
        jr commit.o

; ---------------------------------------------------------------- tables
; who called the plotter: the address it goes on at, the role (0xFF: ask role_tab)
who_tab:
        dw SITE_LOCAL_CALL_PEOPLE + 3
        db 0xFF
        dw SITE_LOCAL_CALL_BOLT + 3
        db 8
        dw SITE_LOCAL_CALL_SYRINGE + 3
        db 9
        dw SITE_LOCAL_CALL_DISC + 3
        db 10
        dw SITE_LOCAL_CALL_MUSHROOM + 3
        db 11
        dw SITE_LOCAL_CALL_SECOND_MUSHROOM + 3
        db 11
        dw 0
; the figure table's routines: 0 the hero (dressed, without his clothes), 1 the partner (two routines), 2 high hair, 3 short hair,
; 4 the strong man, 5 the long dress, 6 the hunched man, 7 the motorbike
role_tab:
        dw SITE_LOCAL_WHO_HERO
        db 0
        dw SITE_LOCAL_WHO_BARE_HERO
        db 0
        dw SITE_LOCAL_WHO_PARTNER
        db 1
        dw SITE_LOCAL_WHO_STILL_PARTNER
        db 1
        dw SITE_LOCAL_WHO_HIGH_HAIR
        db 2
        dw SITE_LOCAL_WHO_SHORT_HAIR
        db 3
        dw SITE_LOCAL_WHO_STRONG
        db 4
        dw SITE_LOCAL_WHO_LONG_DRESS
        db 5
        dw SITE_LOCAL_WHO_HUNCHED
        db 6
        dw SITE_LOCAL_WHO_BIKE
        db 7
        dw 0
SIZES   EQU 6                   ; not-address: entries of size_tab
size_tab:
        db 1,8, 2,32, 3,32, 3,24, 4,32, 5,32
; the plotter's time (sixteenths of a line) and R count for a width, height and dot place: counted over its instructions, exact
        MACRO PLOT_TR w,h
.s = 0
        DUP 8
        IF .s == 0
        dw ((361 + h*1715/8 + 108*h*w) * 16 + 114) / 228
        db (65 + h*321/8 + 15*h*w) & 127
        ELSE
        dw ((474 + h*1715/8 + 108*h*w + .s * (32 + 94*h + 68*h*w)) * 16 + 114) / 228
        db (83 + h*321/8 + 15*h*w + .s * (5 + 14*h + 8*h*w)) & 127
        ENDIF
.s = .s + 1
        EDUP
        ENDM
tr_tab:
        PLOT_TR 1,8
        PLOT_TR 2,32
        PLOT_TR 3,32
        PLOT_TR 3,24
        PLOT_TR 4,32
        PLOT_TR 5,32
; what R moves on by at the end of a hook, so that it stands where the game's own instructions leave it
R_HOOK  EQU -18 & 127
R_OFF   EQU -18 & 127
R_PIECE EQU -19 & 127
R_PLOT  EQU -18 & 127
R_MAN   EQU 11
R_LIFT  EQU -17 & 127
code_end:

; ---------------------------------------------------------------- state
v_sp:   dw 0
v_r:    db 0
v_ro:   db 0
v_rd:   db 0
v_busy: db 0                    ; a hook body runs (at 28 MHz; the interrupt gives the handler v_speed)
v_win:  db 0                    ; a pace window runs
v_speed: db 0
v_ispd: db 0
v_ic:   db 0                    ; interrupts outside every window since the last figure
v_own:  dw 0
v_half: db 0                    ; the list in the making
v_nb:   db 64                   ; the first pattern of the set shown or on its way
v_n:    db 0                    ; sprites shown
v_k:    db 0                    ; sprites of the set made
v_pend: db 0                    ; interrupts until it is shown
v_off:  db 0                    ; interrupts until all go off
v_role: db 0
v_w:    db 0                    ; (v_w, v_h: one word)
v_h:    db 0
v_time: dw 0
v_pic:  dw 0
v_msk:  dw 0
v_odd:  db 0
v_s0:   db 255                  ; the page in slot 0
v_chk:  dw 0
v_map:  dw 0
v_i:    db 0
v_j:    db 0
v_r0:   db 0
v_rows: db 0
v_pr:   db 0
v_fr:   db 0
v_tc:   db 0
v_tx:   db 0
v_ty:   db 0
v_pace: ds 26
list0:  db 0                    ; (valid before the first pass too)
        dw pools
        ds MAX_FIG * E_LEN
list1:  db 0
        dw pools + POOL_LEN
        ds MAX_FIG * E_LEN
a_tab:  ds MAX_SPR * 5
        db 0xFF,0xFF,0xFF,0xFF,0xFF
dbuf:   ds 165
ubuf:                           ; (read for the last time before the body is written there)
bbuf:   ds 205
sbuf:   ds 64
pools:  ds 2 * POOL_LEN
page_end:
        ASSERT page_end <= 0x4000        ; not-address: the end of the hook's 8K page

; ---- in RAM the game never touches
        ORG SITE_LOCAL_FREE_A
ven_a:
v_out:  nextreg 0x51,255
        ret
v_pass: nextreg 0x51,CODE_PAGE
        call pass_body
        ld hl,SITE_LOCAL_ROOM_BUFFER
        jp SITE_LOCAL_PASS_ENTRY + 3
v_plot: nextreg 0x51,CODE_PAGE
        call plot_body
        ret c
        ld ixl,c
        ld ixh,b
        jp SITE_PLOTTER_ENTRY + 4
v_copy: nextreg 0x51,CODE_PAGE
        call copy_body
        ld hl,SITE_BUFFER_BASE
        jp SITE_COPIER_ENTRY + 3
v_box:  nextreg 0x51,CODE_PAGE
        call copy_body
        ld hl,SITE_BUFFER_BASE
        jp SITE_LOCAL_BOX_COPY + 3
v_room: nextreg 0x51,CODE_PAGE
        call room_body
        ld de,HW_SCREEN
        jp SITE_LOCAL_ROOM_COPY + 3
v_dead: nextreg 0x51,CODE_PAGE
        call off_body
        di
        ld (SITE_LOCAL_KIND_DEATH),a
        jp SITE_LOCAL_DEATH + 4
v_page: nextreg 0x51,CODE_PAGE
        call off_body
        di
        ld hl,SITE_LOCAL_IDLE_HANDLER
        jp SITE_LOCAL_PAGES + 4
v_end:  nextreg 0x51,CODE_PAGE
        call end_body
        ld hl,SITE_LOCAL_END_TEXT
        jp SITE_LOCAL_END_LINE + 3
ven_a_end:
        ASSERT ven_a_end <= SITE_LOCAL_FREE_A + 120

        ORG SITE_LOCAL_FREE_B
ven_b:  ds 56                   ; the hooks' stack
h_top:
i_sp:   dw 0
i_sel:  db 0
i_pg:   db 0
        ds SITE_LOCAL_VECTOR_NEW - $                    ; the interrupt's stack
i_top:  jp v_int
; every interrupt, whichever handler the game has set: slot 1 and the selected register number are kept over it
v_int:  ld (i_sp),sp
        ld sp,i_top
        push af
        push bc
        ld bc,0x243B            ; not-address: the register select port
        in a,(c)
        ld (i_sel),a
        ld a,0x51
        out (c),a
        inc b
        in a,(c)
        ld (i_pg),a
        nextreg 0x51,CODE_PAGE
        call int_in
        nextreg 0x51,255
        pop bc
        pop af
        call SITE_IRQ_HANDLER
        push af
        push bc
        nextreg 0x51,CODE_PAGE
        call int_out
        ld a,(i_pg)
        nextreg 0x51,a
        ld bc,0x243B            ; not-address: the register select port
        ld a,(i_sel)
        out (c),a
        pop bc
        pop af
        ld sp,(i_sp)
        ret
v_lift: call SITE_LOCAL_LIFT_DRAW
        nextreg 0x51,CODE_PAGE
        jp lift_body
v_man:  nextreg 0x51,CODE_PAGE
        jp man_body
ven_b_end:
        ASSERT ven_b_end <= SITE_LOCAL_FREE_B + 247

; ---- setup (stub bank, 0xD000): sprite palette, transparency, clip window
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; a 4-bit pattern's colour 0 is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,figpal
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jp p,.h
        nextreg 0x1C,2
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,0
        nextreg 0x19,127        ; the room inside its frame: x 8-247, lines 0-127
        nextreg 0x15,0x01       ; sprites on, in front of the screen, a higher number before a lower
        ret
figpal:                         ; 16 x 16 colours, RRRGGGBB: each role's offset 0 clear, 1 lines, 2 inside, 3 outline, 4 to 15 free (the engine's FIGPAL)
        ds 256
setup_end:

        SAVEBIN "rhs_page.bin",page,page_end-page
        SAVEBIN "rhs_vena.bin",ven_a,ven_a_end-ven_a
        SAVEBIN "rhs_venb.bin",ven_b,ven_b_end-ven_b
        SAVEBIN "rhs_setup.bin",setup,setup_end-setup

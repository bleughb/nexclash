; City Connection (Lemos, Manuel 1988, 48K) - car, vans, cat, balloons, oil, spikes, cans and the lost car's pieces as
; hardware sprites (games/city_connection.md).
; Every game address is a SITE_* name (docs/sites/city_connection.json); hardware values are HW_* names.
; The game draws its figures into a picture buffer, tests them there against each other, and copies the buffer to the screen.
; All of that still runs. The figures' bodies are the ink of the cells they stand on: the one thing wrong with them is their
; colour. So they stay in the buffer and on the ULA, and a sprite that covers every pixel of the body lies on each.
; - e_copy (after the HALT and the interrupt's sound, at the head of the game's own wait of 463 turns): which copy this is, is
;   read from its return address (BACKS), which figures stand in the buffer from the game's own records. Then, below the picture
;   (line 192 on): the sprites are made and shown, a road strip that lies over a figure is cut out of its pattern, the cans,
;   which colour their whole cell, give the cell its own colour back, and the game's copy runs at 28 MHz;
; - e_end (the copy's end): the cans go back into the buffer, and the hook waits until the original's copy would have ended
;   (lib/hlib_pace.asm). The original's copy is slower than the beam: its new picture is seen from the next frame on; so is this.
; No other instruction of the game is touched. Stubs in the alt ROM image at ROM_ORG; the work in the state page at slot 0.
; Interrupts are off from the game's DI before the wait to its EI after the copy.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
PATPG   EQU 26          ; not-address: bank 13: the fixed patterns, two 8K pages
PIECEPG EQU 28          ; not-address: banks 14-16: 16 patterns for each picture of the car
NFIX    EQU 94          ; not-address: fixed patterns, slots 0-93
SPIECE  EQU 94          ; not-address: slots 94-109: the pieces of the car's present picture
SDYN    EQU 110         ; not-address: slots 110-127: patterns cut by a road
OFF     EQU 32          ; not-address: sprite x and y of the screen's corner
VIEW_X1 EQU 24          ; not-address: the window the game copies, columns 3-28
VIEW_X2 EQU 231         ; not-address
VIEW_Y1 EQU 24          ; not-address: its rows 3-22; row 23 is the lowest road, always whole, over every figure
VIEW_Y2 EQU 183         ; not-address
MAXSPR  EQU 48          ; not-address
; what stands in the buffer at a copy
M_CAR   EQU 1
M_BAL   EQU 2
M_FIGS  EQU 4           ; vans, oil, spikes, cat
M_CANS  EQU 8
M_PCS   EQU 16
M_FADE  EQU 64          ; the warp ride: its colours fade until the window is black
M_ROW   EQU 32          ; the bonus page: a balloon every 12 pixels
; figure numbers in FTAB: 0-19 the car's pictures, then
F_VAN   EQU 20
F_CAT   EQU 28
F_BAL   EQU 30
F_OIL   EQU 31
F_SPK   EQU 32
F_CAN   EQU 33
F_DEB   EQU 34
; state page
CUTB    EQU 0x0A00      ; not-address: 128: the pattern being cut
RMASK   EQU 0x0A80      ; not-address: 8: one row of what stays
SPR     EQU 0x0B00      ; not-address: MAXSPR x 8: x, y, x bit 8, slot, source page, address, rows (bit 7: cut below)
FTAB    EQU 0x1000      ; not-address: pointers, then per figure: tiles, 7 bytes each (the build writes them)
V_SPD   EQU 0x1E00
V_SP    EQU 0x1E02      ; 2: the game's stack
V_MODE  EQU 0x1E04      ; this copy's BACKS byte
V_CNT   EQU 0x1E05      ; sprites made
V_PREV  EQU 0x1E06      ; sprites shown
V_DYN   EQU 0x1E07      ; the cut slot taken last
V_HAVE  EQU 0x1E08      ; the pattern being cut is in CUTB
V_PL    EQU 0x1E09      ; the car picture + 1 whose pieces are in the slots
V_LAST  EQU 0x1E0A      ; the copy before's BACKS byte
V_SW    EQU 0x1E0B      ; cans exchanged: bits 0 and 1
V_FREE  EQU 0x1E0D      ; cut slots left in this pass
V_LIM   EQU 0x1E0C      ; rows of the figure being added, 0: all
HLIB_V_R EQU 0x1E24     ; not-address: 3
HLIB_V_PACE EQU 0x1E40  ; not-address: 26 bytes
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; R as the original leaves it (the game takes random numbers from it): mod 128, measured by the verifier
D_WAIT  EQU 35          ; not-address: e_copy, as after the wait
D_END   EQU 105         ; not-address: e_end, as after the instruction it stands for
; from the head of the wait to the end of the copy, 1/16 lines (14 T): on a 48K with its memory waits (CMIOSimulator)
; 523.9 lines; less what the two hooks take outside the measured window
TGT16   EQU 8330        ; not-address

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
; which figures stand in the buffer, by the copy's return address
backs:  dw SITE_LOCAL_BACK_PASS
        db M_CAR | M_BAL | M_FIGS | M_CANS
        dw SITE_LOCAL_BACK_READY
        db M_CAR
        dw SITE_LOCAL_BACK_COUNT
        db M_CAR
        dw SITE_LOCAL_BACK_PIECES
        db M_FIGS | M_PCS
        dw SITE_LOCAL_BACK_WARP
        db M_CAR | M_FADE
        dw SITE_LOCAL_BACK_STREET
        db M_CANS
        dw SITE_LOCAL_BACK_BONUS
        db M_CANS
        dw SITE_LOCAL_BACK_BALLOON
        db M_CANS | M_ROW
        dw 0                    ; every other page: no figure in it
        db 0

h_pre:  ld hl,0                 ; each copy is timed by itself: at a player's faster clock nothing is owed to the next
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
        ld hl,(V_SP)            ; the game's stack: AF, the return address
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,backs
.b:     ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or c
        jr z,.got
        ld a,b
        cp d
        jr nz,.n
        ld a,c
        cp e
        jr z,.got
.n:     inc hl
        jr .b
.got:   ld a,(V_MODE)
        ld (V_LAST),a
        ld a,(hl)
        ld (V_MODE),a
; below the picture: from here to line 24 of the next frame nothing that changes is on show
neg_beam:
        ld de,0
.w:     dec de
        ld a,d
        or e
        jr z,.go                ; no line counter
        push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.w                ; 256-311: above the picture
        ld a,l
        cp 192
        jr c,.w
        cp 248
        jr nc,.w
.go:    call hlib_pace_tick
neg_list:
        call h_list
neg_cut:
        call h_cuts
; sprites and copy together, after the frame's interrupt line: a picture taken at any frame's end shows both old or both new
        ld de,0
.v:     dec de
        ld a,d
        or e
        jr z,neg_show           ; no line counter
        push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,neg_show          ; 256-311
        ld a,l
        cp 192
        jr c,neg_show
        cp 248
        jr c,.v
neg_show:
        call h_commit
        xor a
        ld (V_SW),a
        ld a,(V_MODE)
        and M_CANS
        ret z
neg_swap:
        ld ix,SITE_LOCAL_CAN_FIRST + CANREC     ; the one drawn last first
        ld c,2
        call swap
        ld ix,SITE_LOCAL_CAN_FIRST
        ld c,1
        call swap
        ret
CANREC  EQU 10          ; not-address

; after the copy: the buffer as the game left it, the pieces of the car made ready, the original's time waited out
h_post: call hlib_pace_tick
neg_back:
        ld a,(V_SW)
        rrca
        ld ix,SITE_LOCAL_CAN_FIRST
        push af
        call c,swapit
        pop af
        rrca
        ld ix,SITE_LOCAL_CAN_FIRST + CANREC
        call c,swapit
        ld a,(V_MODE)
        and M_PCS
        call z,h_pieces
        ld hl,TGT16
        ld a,(V_SPD)
neg_time:
        jp hlib_pace_wait

; the can at IX: if it is in the window and no road lies on it, its cell takes the colour it covers, and back. C = its bit
swap:   call canseen
        ret nz
        ld a,(V_SW)
        or c
        ld (V_SW),a
swapit:
        ld l,(ix+7)
        ld h,(ix+8)
        ld a,(ix+9)
        ld c,(hl)
        ld (hl),a
        ld (ix+9),c
        ret

; Z: the can at IX stands in the buffer, whole. BC kept
canseen: bit 0,(ix+0)
        jr z,.no
        ld a,(ix+1)
        cp 3
        jr c,.no
        cp 29
        jr nc,.no
        ld a,(ix+2)
        cp 24
        jr nc,.no
        push bc
        ld l,(ix+5)
        ld h,(ix+6)
        ld de,SITE_LOCAL_GFX_CAN
        ld b,8
.l:     ld a,(de)
        cp (hl)
        jr nz,.d
        inc de
        inc h
        djnz .l
        xor a
.d:     pop bc
        ret
.no:    or 1
        ret

; ---- the list: SPR from the game's records, in the order the game draws (a later sprite is in front) ----
h_list: xor a
        ld (V_CNT),a
        ld (V_LIM),a
        ld iy,SPR
        ld a,(V_MODE)
        and M_FADE
        jr z,h_lit
        ld a,(SITE_LOCAL_FADE_MASK)
neg_fade:
        or a
        ret z                   ; black on black: the original shows no car either
h_lit:  ld a,(V_MODE)
        bit 0,a
        call nz,l_car
        ld a,(V_MODE)
        bit 1,a
        call nz,l_bal
        ld a,(V_MODE)
        bit 2,a
        call nz,l_figs
        ld a,(V_MODE)
        bit 3,a
        call nz,l_cans
        ld a,(V_MODE)
        bit 5,a
        call nz,l_row
        ld a,(V_MODE)
        bit 4,a
        ret z
; the lost car's pieces
        ld a,(V_LAST)
        and M_PCS
neg_pieces:
        call z,h_pieces         ; the first copy: the pieces of the picture it was lost in
        ld ix,SITE_LOCAL_FLYING_LIST
        ld b,0
.p:     ld a,(ix+0)
        or a
        jr z,.n
        ld e,(ix+1)
        ld d,(ix+2)
        bit 2,a
        jr z,.own
        ld a,F_DEB
        call addfig
        jr .n
.own:   call addpc
.n:     ld de,5
        add ix,de
        inc b
        bit 4,b
        jr z,.p
        ret

l_car:  ld a,(SITE_LOCAL_CAR_PICTURE)
        cp F_VAN
        ret nc
        ld l,a
        add a,a
        add a,a
        ld h,0
        ld c,a
        ld b,0
        ld a,l
        ld hl,SITE_LOCAL_CAR_TABLE + 1
        add hl,bc
        ld c,a
        ld a,(SITE_LOCAL_CAR_Y)
        sub (hl)
        inc a
        ld d,a
        ld a,(SITE_LOCAL_CAR_X)
        ld e,a
        ld a,c
        jp addfig

l_bal:  ld hl,SITE_LOCAL_BALLOON
        ld c,F_BAL
; the record at HL: flag, x, y; C = the figure
l_rec:  ld a,(hl)
        or a
        ret z
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,c
        jp addfig

l_figs: ld ix,SITE_LOCAL_VANS
        ld b,4
.v:     ld a,(ix+0)
        or a
        jr z,.nv
        ld e,(ix+1)
        ld a,(ix+2)
        sub 14
        ld d,a
        ld a,(ix+3)
        and 7
        add a,F_VAN
        call addfig
.nv:    ld de,4
        add ix,de
        djnz .v
        ld hl,SITE_LOCAL_OIL_FIRST
        ld c,F_OIL
        call l_rec
        ld hl,SITE_LOCAL_OIL_FIRST + 7
        ld c,F_OIL
        call l_rec
        ld hl,SITE_LOCAL_SPIKE_FIRST
        call l_spk
        ld hl,SITE_LOCAL_SPIKE_FIRST + 6
        call l_spk
        ld hl,(SITE_LOCAL_CAT + 3)
        ld de,SITE_LOCAL_GFX_CAT
        or a
        sbc hl,de
        ld c,F_CAT
        jr z,.c
        inc c
.c:     ld hl,SITE_LOCAL_CAT
        jr l_rec
l_spk:  push hl
        ld de,5
        add hl,de
        ld a,(hl)
        pop hl
        dec a
        ret z
        ret m
        cp 11
        jr nc,.all
        or 0x80
        ld (V_LIM),a            ; it grows out of the road: only so many lines yet
.all:   ld c,F_SPK
        call l_rec
        xor a
        ld (V_LIM),a
        ret

l_cans: ld ix,SITE_LOCAL_CAN_FIRST
        call .c
        ld ix,SITE_LOCAL_CAN_FIRST + CANREC
.c:     call canseen
        ret nz
        ld a,(ix+1)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(ix+2)
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,F_CAN
        jp addfig

; the bonus page: a balloon at every 12th pixel from the second place to the present one
l_row:  ld hl,SITE_LOCAL_BALLOON
        ld a,(hl)
        or a
        ret z
        inc hl
        ld a,(hl)
        inc hl
        ld d,(hl)
        ld c,a
        ld a,BAL0 + 12
.l:     cp c
        jr z,.d
        ret nc
.d:     ld e,a
        push af
        ld a,F_BAL
        push bc
        call addfig
        pop bc
        pop af
        add a,12
        ret c
        jr .l
BAL0    EQU 0x58        ; not-address: x the page starts from

; piece B at E, D
addpc:  push bc
        ld a,(V_PL)
        dec a
        ld l,a                  ; the picture
        srl a
        srl a
        add a,PIECEPG
        ld (.pg),a
        ld a,l
        and 3
        add a,a
        add a,a
        add a,a                 ; x 0x800
        ld h,a
        ld l,0
        ld a,b
        srl a
        jr nc,.e
        ld l,0x80
.e:     add a,h
        add a,HOOKSLOT1 >> 8
        ld h,a
        ld (.ad),hl
        ld a,b
        add a,SPIECE
        ld (.sl),a
        ld hl,.tile
        call addtile
        pop bc
        ret
.tile:  db 0,0
.sl:    db 0
        db 8
.pg:    db 0
.ad:    dw 0
HOOKSLOT1 EQU 0x2000    ; not-address: slot 1

; figure A at x = E, y = D: its tiles into the list. BC, IX kept
addfig: push bc
        ld l,a
        ld a,d
        cp 192                  ; the game draws nothing there
        jr nc,.x
        ld h,0
        add hl,hl
        ld bc,FTAB
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(hl)
        inc hl
.t:     push bc
        call addtile
        pop bc
        djnz .t
.x:     pop bc
        ret

; the tile at HL (dx, dy, slot, rows, page, address) of a figure at E, D -> SPR. HL past it. BC lost
addtile: ld a,(V_CNT)
        cp MAXSPR
        jr nc,.skip
        ld a,(hl)
        ld c,a
        rlca
        sbc a,a
        ld b,a
        push hl
        ld h,0
        ld l,e
        add hl,bc
        ld bc,OFF
        add hl,bc
        ld (iy+0),l
        ld (iy+2),h
        pop hl
        inc hl
        ld a,(hl)
        dec hl
        add a,d
        add a,OFF
        cp VIEW_Y2 + 1 + OFF
        jr nc,.skip
        ld (iy+1),a
        inc hl
        inc hl
        ld a,(hl)
        ld (iy+3),a
        inc hl
        ld a,(V_LIM)
        or a
        jr nz,.lim
        ld a,(hl)
.lim:   ld (iy+7),a
        inc hl
        ld a,(hl)
        ld (iy+4),a
        inc hl
        ld a,(hl)
        ld (iy+5),a
        inc hl
        ld a,(hl)
        ld (iy+6),a
        inc hl
        ld bc,8
        add iy,bc
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
        ret
.skip:  ld bc,7
        add hl,bc
        ret

; ---- the roads lie over the figures: their cells are cut out of the patterns they touch ----
STRIPS: db 64                   ; first line of the strip, its 32 cell bits
        dw SITE_LOCAL_ROAD_CELLS
        db 104
        dw SITE_LOCAL_ROAD_CELLS + 24
        db 144
        dw SITE_LOCAL_ROAD_CELLS + 48

h_cuts: ld a,18                 ; free slots, taken in a ring: those of the last pass, still on show, come last
        ld (V_FREE),a
        ld a,(V_CNT)
        or a
        ret z
        ld b,a
        ld iy,SPR
.s:     push bc
        call cut1
        pop bc
        ld de,8
        add iy,de
        djnz .s
        ret

cut1:   xor a
        ld (V_HAVE),a
        ld a,(iy+7)
        bit 7,a
        jr z,.whole
        and 0x7F
        ld (iy+7),a
        call load
        ld a,(iy+7)             ; the lines below its present height
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,CUTB >> 8
.z:     ld (hl),0
        inc l
        bit 7,l
        jr z,.z
.whole: ld ix,STRIPS
        ld b,3
.st:    push bc
        call strip
        pop bc
        ld de,3
        add ix,de
        djnz .st
        ld a,(V_HAVE)
        or a
        ret z
        ld a,(V_FREE)           ; a slot of its own
        dec a
        ret m                   ; none left: uncut
        ld (V_FREE),a
        ld a,(V_DYN)            ; 0-17
        inc a
        cp 128 - SDYN
        jr c,.r
        xor a
.r:     ld (V_DYN),a
        add a,SDYN
        ld (iy+3),a
        call slot
        ld hl,CUTB
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes to the pattern port
        otir
        ret

; pattern slot A selected for upload
slot:   srl a
        jr nc,.e
        or 0x80                 ; not-address: bit 7 of the port value
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; the pattern of the sprite at IY into CUTB, once
load:   ld a,(V_HAVE)
        or a
        ret nz
        inc a
        ld (V_HAVE),a
        ld a,(iy+4)
        nextreg HW_NR_MMU0 + 1,a
        ld l,(iy+5)
        ld h,(iy+6)
        ld de,CUTB
        ld bc,128
        ldir
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; the strip at IX out of the sprite at IY
strip:  ld a,(iy+1)
        sub OFF
        ld c,a                  ; the tile's first line
        ld a,(ix+0)
        sub c
        jr c,.above
        ld d,a                  ; the strip starts on row D
        cp (iy+7)
        ret nc
        add a,8
        jr .lo
.above: add a,8
        ret nc
        ret z
        ld d,0
.lo:    cp (iy+7)
        jr c,.r
        ld a,(iy+7)
.r:     ld e,a                  ; to before row E
        push de
        ld l,(iy+0)             ; x + 32: cell of its left pixel + 1 = (x + 32 - 24) / 8
        ld h,(iy+2)
        ld a,l
        and 7
        ld b,a                  ; the pixels the cells are ahead
        ld de,-24
        add hl,de
        srl h
        rr l
        srl l
        srl l
        ld a,l
        ld l,(ix+1)
        ld h,(ix+2)
        push af
        call cell
        ld d,c
        pop af
        inc a
        push af
        call cell
        ld e,c
        pop af
        inc a
        call cell
        inc b
        jr .sh1
.sh:    sla c
        rl e
        rl d
.sh1:   djnz .sh                ; DE = the road over the tile's 16 columns
        ld a,d
        or e
        jr nz,.cut
        pop de
        ret
.cut:   push de
        call load
        pop de
        ld hl,RMASK
        ld b,8
.m:     xor a
        sla e
        rl d
        jr c,.a
        or 0xF0
.a:     sla e
        rl d
        jr c,.c
        or 0x0F
.c:     ld (hl),a
        inc hl
        djnz .m
        pop de
        ld a,d
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,CUTB >> 8
        ld a,e
        sub d
        ld b,a                  ; rows
.row:   push bc
        ld de,RMASK
        ld b,8
.by:    ld a,(de)
        and (hl)
        ld (hl),a
        inc l
        inc de
        djnz .by
        pop bc
        djnz .row
        ret

; C = 0xFF when cell A (its column + 1) of the strip whose bits are at HL is there, else 0. A, F lost
cell:   push hl
        ld c,a
        rrca
        rrca
        rrca
        and 0x1F
        add hl,a
        ld a,c
        and 7
        inc a
        ld c,a
        ld a,(hl)
.s:     rlca
        dec c
        jr nz,.s
        sbc a,a
        ld c,a
        pop hl
        ret

; ---- the sprites of this copy on, the others off ----
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld iy,SPR
        or a
        jr z,sprites_off
.w:     ld a,c
        nextreg 0x34,a
        ld a,(iy+0)
        nextreg 0x35,a
        ld a,(iy+1)
        nextreg 0x36,a
        ld a,(iy+2)
        nextreg 0x37,a
        ld a,(iy+3)
        srl a
        ld d,a
        ld a,0x80
        jr nc,.e
        ld a,0xC0
.e:     nextreg 0x39,a
        ld a,d
        or 0xC0
        nextreg 0x38,a          ; visible last
        ld de,8
        add iy,de
        inc c
        djnz .w
sprites_off:                    ; what the last copy showed and this one does not: a page with no figure in it takes all off
        ld a,(V_PREV)
        sub c
        jr c,.d
        jr z,.d
        ld b,a
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
.d:     ld a,(V_CNT)
        ld (V_PREV),a
        ret

; the 16 pieces of the car's present picture into their slots, when others are there
h_pieces: ld a,(SITE_LOCAL_CAR_PICTURE)
        cp F_VAN
        ret nc
        ld l,a
        inc a
        ld h,a
        ld a,(V_PL)
        cp h
        ret z
        ld a,h
        ld (V_PL),a
        ld a,l
        srl a
        srl a
        add a,PIECEPG
        nextreg HW_NR_MMU0 + 1,a
        ld a,l
        and 3
        add a,a
        add a,a
        add a,a
        add a,HOOKSLOT1 >> 8
        ld h,a
        ld l,0
        ld a,SPIECE
        call slot
        ld a,8
        ld bc,SPORT             ; 8 x 256 bytes
.l:     otir
        dec a
        jr nz,.l
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG 0x3920              ; not-address: free ROM bytes above 0x3900-0x391F
e_copy: nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        push ix
        push iy
        call h_pre
        pop iy
        pop ix
neg_r:  ld a,D_WAIT
        call hlib_r_set
        HLIB_R_OUT
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ld bc,0                 ; as the wait leaves them
        xor a
        jp SITE_LOCAL_COPY_LOOP ; the game's copy, at 28 MHz

e_end:  nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        push ix
        push iy
        call h_post
        pop iy
        pop ix
        HLIB_SPEED_OUT_A V_SPD
        ld a,D_END
        call hlib_r_set
        HLIB_R_OUT
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ld hl,(SITE_LOCAL_COPY_HL)
        jp SITE_LOCAL_COPY_END + 3
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; entries 1-15: PALETTE of the engine
        ld hl,colours
        ld b,15
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT       ; the fixed patterns, slots 0-93
        xor a
        out (c),a
        nextreg HW_NR_MMU0 + 1,PATPG
        ld hl,HOOKSLOT1
        ld de,32 * 256 + SPORT  ; not-address: 32 x 256 bytes, the port
        call .up
        nextreg HW_NR_MMU0 + 1,PATPG + 1
        ld hl,HOOKSLOT1
        ld de,(NFIX * 128 - 0x2000 + 255) / 256 * 256 + SPORT   ; not-address
        call .up
        nextreg HW_NR_MMU0 + 1,ROMPG
        nextreg 0x1C,2          ; the sprites' clip window: the game's
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
.up:    ld b,0
        ld c,e
        otir
        dec d
        jr nz,.up
        ret
colours:                        ; RRRGGGBB, entries 1-15
        db 0x00,0xB6,0xB6       ; the car: body, windows, outline
        db 0x00,0x00            ; the others: details, outline
        db 0xE0,0xFF,0xFC,0xA0  ; their bodies: vans and spikes; cat; balloon and oil; cans
        db 0x02,0x03,0x14,0x1C,0x1F,0xE7        ; free, for painting
setup_end:

        SAVEBIN "city_rom.bin",0x3920,rom_end-0x3920
        SAVEBIN "city_page.bin",0,page_end
        SAVEBIN "city_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

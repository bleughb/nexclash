; Bounder (Gremlin Graphics 1986, 48K) - the ball and the four objects of a pass as hardware sprites (games/bounder.md).
; Every game address is a SITE_* name (docs/sites/bounder.json); hardware values are HW_* names.
; The game draws five records a pass into a back buffer with one masked plotter, copies the buffer's 30 x 128 view to the
; screen and puts the scenery saved under the figures back. All of that still runs, so the game's memory and the time of
; the plots are the original's. The patch:
; - e_fig (the plotter's CALL): the figure is noted (picture, x, y), then drawn as before;
; - e_copy (the copier): the saved scenery is written back first (the game writes the same bytes again after the copy),
;   so the copy shows the scenery alone; the noted figures become 4-bit sprites from patterns the build made; a copy with
;   no plot before it takes the figures away, as in the original. All at 28 MHz, padded to the copy's own time
;   (lib/hlib_pace.asm: the game waits for no frame);
; - e_window (a message box or the pause box is drawn over the view): the part of a sprite under the box is cut out;
; - e_wipe (the box that closes over the view at the end of a game): the sprites' clip window follows it;
; - e_title (the title picture clears the colour cells): every sprite off, the clip window whole again.
; Stubs in the alt ROM image at ROM_ORG; the work in the state page at slot 0 while a hook runs (interrupts are off at
; every site but e_title, which maps nothing). The hooks use their own stack.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
HALF    EQU 64          ; not-address: 4-bit patterns in a half
MAXFIG  EQU 8           ; not-address: more than the five records
XOFF    EQU 32          ; not-address: sprite x of screen column 0
YOFF    EQU 40          ; not-address: sprite y of the view's first line (screen line 8)
VIEW_X1 EQU 8           ; not-address: the view on the screen
VIEW_X2 EQU 247         ; not-address
VIEW_Y1 EQU 8           ; not-address
VIEW_Y2 EQU 135         ; not-address
; state page
CUTT    EQU 0x0680      ; not-address: 20 x 128 bytes: a sprite's own copy of its tile, once something is cut out of it
SPATT   EQU 0x1100      ; not-address: 8 bytes a sprite: 5 attribute bytes, pattern page, address
FIGS    EQU 0x1300      ; not-address: MAXFIG x 4: picture, x, y, 0
FTAB    EQU 0x1400      ; not-address: 112 pointers, then per picture: tiles, 5 bytes each (the build writes them)
V_SPD   EQU 0x1E00
V_SP    EQU 0x1E02      ; 2: the game's stack
V_N     EQU 0x1E04      ; figures noted
V_CALLS EQU 0x1E05      ; plots since the last copy
V_CNT   EQU 0x1E06      ; sprites made
V_PREV  EQU 0x1E07      ; sprites shown
V_BASE  EQU 0x1E08      ; first pattern of the half being filled: 0 or 64
V_RA    EQU 0x1E09      ; R before and after the game's copy
V_RB    EQU 0x1E0A
V_X0    EQU 0x1E0C      ; 2: the box: sprite coordinates, first and past the last
V_X1    EQU 0x1E0E
V_Y0    EQU 0x1E10
V_Y1    EQU 0x1E12
V_A0    EQU 0x1E14      ; the box inside one tile
V_A1    EQU 0x1E15
V_B0    EQU 0x1E16
V_B1    EQU 0x1E17
V_LAST  EQU 0x1E19      ; the last byte the original's copy moves: a figure can stand in it
V_DARK  EQU 0x1E18      ; the made sprites wait for the view's colours
V_NC    EQU 0x1E1A      ; squares noted
SQ      EQU 0x1E60      ; not-address: 5 x 3 bytes: a square's x, y, the sprites made before it
HLIB_V_R EQU 0x1E24     ; not-address: 3: R at entry, R to set, A at the exit
HLIB_V_PACE EQU 0x1E40  ; not-address: 26 bytes
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; R as the original leaves it (the game takes random numbers from it): deltas mod 128, measured by the verifier
D_FIG   EQU 106         ; not-address
D_COPY  EQU 97          ; not-address
D_WIN   EQU 104         ; not-address
D_WIPE  EQU 106         ; not-address
; the copier's time, JP to its return, in 1/16 lines (14 T), less the hook's time outside the window
TGT16   EQU 5385        ; not-address
KFIG    EQU 38          ; not-address: a noted figure's time, 1/16 lines
KCOPY   EQU 32          ; not-address: e_copy's own way in and out at the caller's clock

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
; the plotter is about to draw: its x, y, picture noted
h_fig:  ld hl,V_CALLS
        inc (hl)
        ld a,(SITE_LOCAL_FIGURE_NUMBER)
        cp NPIC
        ret nc                  ; 255: nothing is drawn
        ld c,a
        ld a,(V_N)
        cp MAXFIG
        ret nc
        ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        add a,a
        ld l,a
        ld h,FIGS >> 8
        ld (hl),c
        inc l
        ld de,(SITE_LOCAL_FIGURE_X)     ; E = x, D = y
        ld (hl),e
        inc l
        ld (hl),d
        ret
NPIC    EQU 112         ; not-address: pictures in the table
FLOOR1  EQU 69          ; not-address: 69-72, the speckled square: ground the original does not let stand out: no sprite, it
FLOOR2  EQU 72          ; not-address: is drawn into the clean scenery as the original draws it, and cut out of figures drawn before it

; DE = A, signed
        MACRO SEXDE
        ld e,a
        rlca
        sbc a,a
        ld d,a
        ENDM

; the scenery saved by this pass's five plots written back, last saved first, as the game does after the copy. An empty
; record's piece has the address 0 (the game writes it into the ROM): left out, our page is there
h_rest: ld a,(V_CALLS)
        or a
        ret z
        ld hl,SITE_LOCAL_SAVE_LIST + 4 * SAVELEN
        ld b,5
.r:     push bc
        push hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        bit 7,d
        jr z,.skip
        ld bc,24 * 256 + 0xFF   ; 24 lines; C outlasts the 96 LDIs
.l:     ld a,e
        ldi
        ldi
        ldi
        ldi
        ld e,a
        inc d
        ld a,d
        and 7
        jr nz,.n
        ld a,e                  ; the next cell row: D is a third further on
        add a,32
        ld e,a
        jr c,.third
        ld a,d
        sub 8
        ld d,a
        jr .n
.third: bit 4,d
        jr z,.n
        ld d,SITE_BUFFER_BASE >> 8
.n:     djnz .l
.skip:  pop hl
        ld de,-SAVELEN
        add hl,de
        pop bc
        djnz .r
        ret
SAVELEN EQU 98          ; not-address: a saved piece: its address, 24 x 4 bytes

; carry: picture A is the speckled square
is_floor: sub FLOOR1
        cp FLOOR2 - FLOOR1 + 1
        ret

; the squares of this pass into the clean buffer, as the plotter does it: x a whole column, three columns of 24 bytes, cut out
; by the mask table at the byte OR the one above. The game's own restore takes them out again
h_floor: ld a,(V_N)
        or a
        ret z
        ld b,a
        ld ix,FIGS
.f:     push bc
        ld a,(ix+0)
        call is_floor
        call c,square
        ld de,4
        add ix,de
        pop bc
        djnz .f
        ret
square: ld e,(ix+0)             ; 72 x the picture
        ld d,72
        mul d,e
        ld hl,SITE_GFX_TABLE
        add hl,de
        ex de,hl                ; DE = the bytes
        ld a,(ix+1)
        rrca
        rrca
        rrca
        and 0x1F
        ld (V_A0),a             ; column
        ld b,3
.c:     push bc
        ld a,(ix+2)
        ld (V_B0),a             ; line of the view
        ld b,24
        ld c,0                  ; the byte above
.r:     push bc
        ld a,(de)
        ld b,a
        or c
        ld l,a
        ld h,SITE_LOCAL_MASK_TABLE >> 8
        ld c,(hl)               ; the mask
        ld a,(V_B0)
        ld l,a
        inc a
        ld (V_B0),a
        jp m,.no                ; the plotter's own row test: a line late
        ld a,(SITE_LOCAL_SCROLL)
        add a,l
        ld l,a                  ; the buffer's line: E000 + 256 x (line & 7) + 32 x (line / 8 & 7) + 8 x 256 x (line / 64 & 1)
        and 7
        ld h,a
        ld a,l
        and 0x40
        rrca
        rrca
        rrca
        or h
        or SITE_BUFFER_BASE >> 8
        ld h,a
        ld a,l
        and 0x38
        add a,a
        add a,a
        ld l,a
        ld a,(V_A0)
        or l
        ld l,a
        ld a,(hl)
        and c
        or b
        ld (hl),a
.no:    ld a,b
        pop bc
        ld c,a
        inc de
        djnz .r
        ld hl,V_A0
        inc (hl)
        pop bc
        djnz .c
        ret

; the squares again, after the sprites are shown: what was drawn before a square lies under it
h_under: ld a,(V_NC)
        or a
        ret z
        ld b,a
        ld hl,SQ
.s:     push bc
        push hl
        ld a,(hl)
        inc l
        ld e,a
        ld d,0
        ld a,(hl)
        inc l
        ld c,(hl)               ; the sprites made before it
        ld hl,XOFF
        add hl,de
        ld (V_X0),hl
        ld de,24
        add hl,de
        ld (V_X1),hl
        SEXDE
        ld hl,YOFF
        add hl,de
        ld (V_Y0),hl
        ld de,24
        add hl,de
        ld (V_Y1),hl
        ld a,c
        push iy
        call cutn
        pop iy
        pop hl
        ld de,3
        add hl,de
        pop bc
        djnz .s
        ret

; the noted figures -> SPATT, their patterns into the half no sprite shows
h_build: xor a
        ld (V_CNT),a
        ld (V_NC),a
        ld a,(V_BASE)
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_N)
        or a
        ret z
        ld b,a
        ld ix,FIGS
        ld iy,SPATT
.f:     push bc
        ld a,(ix+0)
        ld l,a
        call is_floor
        jr nc,.fig
        ld a,(V_NC)
        inc a
        ld (V_NC),a
        ld l,a
        add a,a
        add a,l
        add a,(SQ & 0xFF) - 3
        ld l,a
        ld h,SQ >> 8
        ld a,(ix+1)
        ld (hl),a
        inc l
        ld a,(ix+2)
        ld (hl),a
        inc l
        ld a,(V_CNT)
        ld (hl),a
        jp .nf
.fig:   ld h,0
        add hl,hl
        ld de,FTAB
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld a,(hl)
        inc hl
        or a
        jp z,.nf
        ld b,a
.t:     push bc
        ld a,(hl)               ; x
        inc hl
        push hl
        SEXDE
        ld l,(ix+1)
        ld h,0
        add hl,de
        ld de,XOFF
        add hl,de
        ld (iy+0),l
        ld a,h
        and 1
        ld (iy+2),a
        pop hl
        ld a,(hl)               ; y
        inc hl
        push hl
        SEXDE
        ld a,(ix+2)
        ld l,a
        rlca
        sbc a,a
        ld h,a
        add hl,de
        ld de,YOFF
        add hl,de
        ld (iy+1),l
        ld a,h
        and 1
        ld c,a
        ld a,(V_CNT)            ; the pattern
        ld e,a
        inc a
        ld (V_CNT),a
        ld a,(V_BASE)
        add a,e
        srl a
        ld b,a
        ld a,0
        rra
        rrca
        or c
        or 0x80
        ld (iy+4),a
        ld a,b
        or 0xC0
        ld (iy+3),a
        pop hl
        ld a,(hl)
        inc hl
        ld (iy+5),a
        nextreg HW_NR_MMU0 + 1,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (iy+6),e
        ld (iy+7),d
        push hl
        ex de,hl
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes to the pattern port
        otir
        pop hl
        ld de,8
        add iy,de
        pop bc
        djnz .t
.nf:    ld de,4
        add ix,de
        pop bc
        dec b
        jp nz,.f
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; this pass's sprites on, the others off
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld hl,SPATT
        or a
        jr z,.hd
.w:     ld a,c
        nextreg 0x34,a
        call attrs
        inc hl
        inc hl
        inc hl
        inc c
        djnz .w
.hd:    ld a,(V_PREV)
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
        ld a,(V_BASE)
        xor HALF
        ld (V_BASE),a
        ret
attrs:  ld a,(hl)               ; the five attribute bytes at HL to the selected sprite
        nextreg 0x35,a
        inc hl
        ld a,(hl)
        nextreg 0x36,a
        inc hl
        ld a,(hl)
        nextreg 0x37,a
        inc hl
        ld a,(hl)
        inc hl
        push af
        ld a,(hl)
        nextreg 0x39,a
        inc hl
        pop af
        nextreg 0x38,a          ; visible last
        ret

; the first half of e_copy: before the game's copy
h_pre:  call hlib_pace_open
        ld hl,(SITE_LOCAL_VIEW_PTR)     ; the line above the view's first (the buffer goes round), column 30
        ld a,h
        dec h
        and 7
        jr nz,.ok
        ld a,l
        sub 32
        ld l,a
        jr c,.third
        ld a,h
        add a,8
        ld h,a
        jr .ok
.third: ld a,h
        cp SITE_BUFFER_BASE >> 8
        jr nc,.ok
        add a,16
        ld h,a
.ok:    ld a,l
        add a,29
        ld l,a
        ld a,(hl)
        ld (V_LAST),a
neg_rest:
        call h_rest
neg_floor:
        call h_floor
        call h_build
        jp hlib_pace_tick
; the second: after it. The window's target: the copier's own time less the hooks' at the caller's clock
h_post: call hlib_pace_tick
        ld a,(SITE_LOCAL_MESSAGE_DUE)   ; a game's very first copy: every colour cell of the view is still black (0x875E) and the
        or a                            ; original's figures cannot be seen: the sprites wait for the message box, which
        jr z,neg_show                   ; the view's colours come just before (0x92AD)
        ld a,(SITE_LOCAL_LEVEL_NUMBER)
        dec a
        jr nz,neg_show
        inc a
neg_dark:
        ld (V_DARK),a
        jr shown
neg_show:
        call h_commit
neg_under:
        call h_under
shown:
        ld a,(V_CALLS)
        ld e,a
        ld d,KFIG
        mul d,e
        ld hl,TGT16 - KCOPY
        or a
        sbc hl,de
        xor a
        ld (V_N),a
        ld (V_CALLS),a
        ld a,(V_SPD)
        jp hlib_pace_wait

; a box is about to be drawn: HL = its first colour cell, IX = its record. Every sprite under it loses those pixels
h_cut:  push hl
        call hlib_debt_open
        ld a,(V_DARK)
        or a
        jr z,.lit
        xor a
        ld (V_DARK),a
        call h_commit
        call h_under
.lit:   pop hl
        ld a,l
        and 0x1F
        call .x8
        ld de,XOFF
        ex de,hl
        add hl,de
        ld (V_X0),hl
        ld a,(ix+4)
        add a,2
        push de
        call .x8b
        pop de
        ld de,(V_X0)
        add hl,de
        ld (V_X1),hl
        ld a,c                  ; the row, by .x8
        call .x8b
        ld de,YOFF - VIEW_Y1
        add hl,de
        ld (V_Y0),hl
        ld a,(ix+5)
        add a,2
        call .x8b
        ld de,(V_Y0)
        add hl,de
        ld (V_Y1),hl
        ld a,(V_PREV)
        call cutn
        xor a
        jp hlib_debt_close
; A = column, HL = the cell -> HL = 8 x column, C = its row
.x8:    ld b,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,h
        and 3
        add a,a
        add a,a
        add a,a
        or c
        ld c,a
        ld a,b
.x8b:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ret

; the box cut out of the first A sprites
cutn:   or a
        ret z
        ld b,a
        ld iy,SPATT
        ld c,0
.s:     push bc
        call cut1
        pop bc
        ld de,8
        add iy,de
        inc c
        djnz .s
        ret

; sprite C, its bytes at IY
cut1:   ld l,(iy+0)
        ld a,(iy+2)
        and 1
        ld h,a
        ld (.x),hl
        ld de,(V_X0)
        call .rel
        ld (V_A0),a
        ld de,(V_X1)
        call .rel
        ld (V_A1),a
        ld hl,V_A0
        cp (hl)
        ret z
        ld l,(iy+1)
        ld a,(iy+4)
        rrca
        sbc a,a                 ; bit 8 of y: above the picture, negative
        ld h,a
        ld (.x),hl
        ld de,(V_Y0)
        call .rel
        ld (V_B0),a
        ld de,(V_Y1)
        call .rel
        ld (V_B1),a
        ld hl,V_B0
        cp (hl)
        ret z
        push bc
        ld a,(iy+5)
        or a
        jr z,.own               ; cut before: its copy is here
        nextreg HW_NR_MMU0 + 1,a
        ld d,c
        ld e,128
        mul d,e
        ld hl,CUTT
        add hl,de
        ex de,hl
        ld l,(iy+6)
        ld h,(iy+7)
        ld (iy+5),0
        ld (iy+6),e
        ld (iy+7),d
        ld bc,128
        ldir
        nextreg HW_NR_MMU0 + 1,ROMPG
.own:   ld a,(V_B0)
.row:   ld b,a                  ; the row
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(iy+6)
        ld d,(iy+7)
        add hl,de
        ld a,(V_A0)
.px:    ld c,a
        push hl
        srl a
        ld e,a
        ld d,0
        add hl,de
        bit 0,c
        ld a,0x0F
        jr z,.l
        ld a,0xF0
.l:     and (hl)
        ld (hl),a
        pop hl
        inc c
        ld a,(V_A1)
        cp c
        ld a,c
        jr nz,.px
        inc b
        ld a,(V_B1)
        cp b
        ld a,b
        jr nz,.row
        pop bc
        ld a,c
        nextreg 0x34,a
        nextreg 0x38,0          ; off while its pattern changes
        push bc
        ld a,(iy+4)
        rla
        rla                     ; bit 6: the pattern's half
        ld a,(iy+3)
        jr nc,.e
        or 0x80                 ; not-address: bit 7 of the port value
        jr .o
.e:     and 0x3F
.o:     and 0xBF
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld l,(iy+6)
        ld h,(iy+7)
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes to the pattern port
        otir
        pop bc
        ld a,c
        nextreg 0x34,a
        push iy
        pop hl
        jp attrs
; DE - (.x), held to 0-16
.rel:   ld hl,(.x)
        ex de,hl
        or a
        sbc hl,de
        bit 7,h
        jr nz,.zero
        ld a,h
        or a
        jr nz,.full
        ld a,l
        cp 17
        ret c
.full:  ld a,16
        ret
.zero:  xor a
        ret
.x:     dw 0

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG 0x3920              ; not-address: free ROM bytes above 0x3900-0x391F
        MACRO ENTER
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        ENDM
        MACRO LEAVE delta
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

e_fig:  ENTER
neg_fig:
        call h_fig
        LEAVE D_FIG
        jp SITE_PLOTTER_ENTRY

e_copy: ENTER
        HLIB_SPEED_IN V_SPD
        push ix
        push iy
        call h_pre
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld hl,(SITE_LOCAL_VIEW_PTR)
        push af
        ld a,r
        ld (V_RA),a
        pop af
        call SITE_LOCAL_COPY_BODY       ; at 28 MHz, on the hooks' stack
        push af
        push bc
        push de
        push hl
        ld a,r
        ld (V_RB),a
        ex af,af'               ; the last LDI (A = 1 there) leaves bits 5 and 3 of its byte + 1 in F'; the original's byte
        push af
        pop bc
        ld a,(V_LAST)
        inc a
        and 0x0A
        ld l,a
        rlca
        rlca
        rlca
        rlca
        or l
        and 0x28
        ld l,a
        ld a,c
        and 0xD7
        or l
        ld c,a
        push bc
        pop af
        ex af,af'
        call h_post
        ld hl,V_RA
        ld a,(V_RB)
        sub (hl)
        add a,D_COPY
        call hlib_r_set
        HLIB_SPEED_OUT_A V_SPD
        HLIB_R_OUT
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ret

; the message box (JP) and the pause box (CALL): both always with interrupts off
e_window: ld hl,SITE_LOCAL_WINDOW_CELL
        ld ix,SITE_LOCAL_WINDOW_RECORD
        jr e_box
e_pause: nop                    ; two fetches: R as from e_window
        nop
e_box:  ENTER
        HLIB_SPEED_IN V_SPD
        push iy
neg_cut:
        call h_cut
        pop iy
        HLIB_SPEED_OUT_A V_SPD
        LEAVE D_WIN
        jp SITE_LOCAL_BOX_DRAW

; the closing box has drawn its corner at (L & 31): the next step blacks that row and column out
e_wipe: pop hl
        ENTER
        ld a,l
        and 0x1F
        inc a
        add a,a
        add a,a
        add a,a
        nextreg 0x1C,2
neg_wipe:
        nextreg 0x19,a
        nextreg 0x19,VIEW_X2
        nextreg 0x19,a
        nextreg 0x19,VIEW_Y2
        LEAVE D_WIPE
        jp SITE_LOCAL_WIPE_LOOP

; interrupts may be on: no page, no stack of ours; every sprite off, the whole view again
sprites_off:
e_title: push af
        ld a,127
.h:     nextreg 0x34,a
.neg:
        nextreg 0x38,0
        dec a
        jp p,.h
        nextreg 0x1C,2
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        ld a,28                 ; as many instructions more as make 128: R is then as the original's
.r:     nop
        nop
        dec a
        jr nz,.r
        pop af
        ld hl,HW_ATTR
        jp SITE_LOCAL_TITLE_PICTURE + 3
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; indices 1-15: the Spectrum colours (bit 3 bright, 8 = black)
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
        nextreg 0x1C,2          ; the sprites' clip window: the view
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
colours:                        ; RRRGGGBB, indices 1-15: the ULA's own Spectrum colours
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "boun_rom.bin",0x3920,rom_end-0x3920
        SAVEBIN "boun_page.bin",0,page_end
        SAVEBIN "boun_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

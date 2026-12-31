; ---- Chase H.Q. painted: the pages (PG_SCR, at slot 7). A page is a painting of 256 x 128 in Layer 2 below the panel; what the game writes shows on top
; of it as the game's own dots: the ULA's picture, its paper clear, its inks in the painting's colours. The game keeps its own time and speed there.
; Doors with numbers from D_SCR on come here, the game's interrupt on its pages as well. -> A = how many times 32 cells of the panel are to be looked at,
; + 128: the monitor's car is to be drawn
        ORG 0xE000                              ; not-address: slot 7
P_DARK  EQU 1                                   ; not-address
P_TITLE EQU 2                                   ; not-address
P_MON   EQU 3                                   ; not-address
P_END   EQU 4                                   ; not-address
P_CONG  EQU 5                                   ; not-address
MOVING  EQU 16                                  ; not-address
scr_run: add a,a
        ld hl,.t
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jp (hl)
.t:     dw at_text,at_logo,at_irq,at_mon,at_end0,at_end,at_first,rows_back

; ---- lists and letters: the title before its name is there, the names, the keys
at_text: ld a,P_DARK
        call page
        xor a
        ret
; ---- the name's letters have come together: the painted one takes their place
at_logo: ld a,P_TITLE
        call page
        xor a
        ret
; ---- the start-up's end: the game waits on its title page
at_first: ld a,1
        ld (z_all),a
        ld a,P_TITLE
        call page
        ld a,8
        ret
; ---- every frame of a page
at_irq: ld a,(s_page)
        or a
        ret z
        ld a,1
        ret

; ---- the monitor, each time the game has drawn it. Its signals are the game's attributes, the car comes line by line
at_mon: ld a,(s_page)
        cp P_MON
        jr z,.on
        ld a,P_MON
        call page
        nextreg 0x54,PG_PAL                     ; the stage's sprites
        ld a,(G_STAGE)
        dec a
        add a,a
        add a,a
        add a,0x82                              ; not-address: 1024 bytes a stage, 512 behind the first
        ld h,a
        ld l,0
        nextreg 0x43,0x22
        nextreg 0x40,0
        ld bc,2
.pal:   ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .pal
        dec c
        jr nz,.pal
        ld a,255
        ld (m_rows),a
.on:    nextreg 0x54,10                         ; the game's screen at slot 4
        ld hl,0x9A17                            ; not-address: 0x5A17
        ld de,64 + 64
        call .bar
        ld hl,0x9A57                            ; not-address
        ld de,64 + 80
        call .bar
        ld a,(G_STAGE)
        cp 5
        ld a,8
        ret z                                   ; nobody knows that car
        nextreg 0x54,4
        ld a,(0x85EB)                           ; so many lines of it by now
        ld hl,m_rows
        cp (hl)
        ld a,8
        ret z
        ld a,(0x85EB)
        ld (hl),a
        ld a,8 + 128
        ret
        ; seven lamps, 4 rows from E: HL = the game's cells
.bar:   nextreg 0x56,PG_SET + 6                 ; column 216 = 192 + 24
        ld d,0xD8                               ; not-address: slot 6
        ld b,7
.l:     push bc
        push de
        ld a,(hl)
        inc l
        rrca
        rrca
        rrca
        and 7
        add a,112
        cp 112 + 4
        jr nz,.d
        add a,8                                 ; green: they shine
.d:     ld c,a
        ld b,7
.c:     push de
        ld a,c
        DUP 4
        ld (de),a
        inc e
        EDUP
        pop de
        inc d
        call .next
        djnz .c
        pop de
        ld a,d
        add a,8
        ld d,a
        pop bc
        cp 0xE0                                 ; not-address
        jr c,.n
        ld d,0xC0                               ; not-address
        nextreg 0x56,PG_SET + 7
.n:     djnz .l
        ret
.next:  ld a,d
        cp 0xE0                                 ; not-address: a lamp never crosses a page: 216 is a multiple of 8
        ret

; ---- the end: first four pieces one after the other, each alone in the middle, from the dark and into it; then the whole picture piece by piece, the
; hands last; all but those go dark before them; then the words on the last page. How far the game is in its list says which piece, one cell of its
; attributes how bright that is
at_end0: ld a,P_END
        call page
        xor a
        ld (e_step),a
        ld (e_still),a
        ret
at_end: ld a,(s_page)
        cp P_CONG
        jr z,.cells
        nextreg 0x55,5
        ld hl,(0xA16D)
        ld ix,e_steps
        ld bc,0x0A00                            ; not-address
.f:     ld e,(ix+0)
        ld d,(ix+1)
        ex de,hl
        or a
        sbc hl,de                               ; the step's last place in the list
        ex de,hl
        jr nc,.at
        ld de,E_REC
        add ix,de
        inc c
        djnz .f
        ld a,P_CONG
        call page
.cells: ld a,1
        ret
.at:    ld a,c
        or a
        jr z,.cells                             ; nothing yet
        ld hl,e_step
        cp (hl)
        jr z,.same
        ld (hl),a
        ; the next piece: the numbers that change are black, then it is drawn with them. The one before stands, with those that all of them share
        bit 7,(ix+2)
        jr z,.stand
        push ix
        call view_black
        pop ix
        jr .new
.stand: ld a,7
        ld (e_still),a
        xor a
        call e_colours
        ld a,(e_piece_now)
        ld c,0
        call e_piece
.new:   xor a
        ld (e_now),a
        ld a,MOVING
        call e_colours
        ld a,(ix+2)
        and 7
        ld (e_piece_now),a
        ld c,(ix+2)
        set 0,c                                 ; (bit 6: in the middle)
        call e_piece
.same:  nextreg 0x54,10
        ld a,(e_step)
        cp 9
        jr z,.hands
        call e_bright
        ld hl,e_now
        cp (hl)
        jp z,.cells
        ld (hl),a
        ld a,MOVING
        call e_colours
        jp .cells
.hands: call e_bright                           ; that is the first piece: all of them but the hands
        ld hl,e_still
        cp (hl)
        jr z,.h
        ld (hl),a
        xor a
        call e_colours
.h:     nextreg 0x55,5
        ld a,(0xA16D)
        cp (ix+0)
        ld a,7
        jr nz,.h1
        nextreg 0x54,10
        ld a,(0x99AC)                           ; not-address: 0x59AC
        and 7
.h1:    ld hl,e_now
        cp (hl)
        jp z,.cells
        ld (hl),a
        ld a,MOVING
        call e_colours
        jp .cells
; the cell of step IX -> A = 0 to 7
e_bright: ld l,(ix+3)
        ld h,(ix+4)
        ld a,(hl)
        bit 7,(ix+5)
        jr z,.ink
        rrca
        rrca
        rrca
.ink:   and 7
        ld e,a
        ld a,(ix+5)
        and 7                                   ; the most it has
        ld d,a
        cp e
        ld a,7
        ret c
        ret z
        ld a,e                                  ; 7 * E / D
        add a,a
        add a,a
        add a,a
        sub e
        ld e,255
.q:     inc e
        sub d
        jr nc,.q
        ld a,e
        ret
E_REC   EQU 6                                   ; not-address
        MACRO STEP last,flags,cell,most         ; + 128: the picture is black before; + 64: in the middle; the most + 128: its paper
        dw last                                 ; not-address
        db flags
        dw cell                                 ; not-address
        db most
        ENDM
e_steps: STEP 0x5D03,0,0,0
        STEP 0x5D0C,0xC0 + 0,0x9989,0x85
        STEP 0x5D15,0xC0 + 2,0x9989,0x85
        STEP 0x5D1E,0xC0 + 3,0x99B4,0x07
        STEP 0x5D27,0xC0 + 4,0x9989,0x84
        STEP 0x5D2F,0x80 + 0,0x9902,0x85
        STEP 0x5D37,2,0x9911,0x85
        STEP 0x5D3F,3,0x9A2D,0x07
        STEP 0x5D47,4,0x9A11,0x84
        STEP 0x5D4F,1,0x9902,0x85
e_step: db 0
e_piece_now: db 0
e_now:  db 0                                    ; how bright the piece is that comes or goes, 0 to 7
e_still: db 0                                   ; and those that stand
; piece A into the picture, C = 1: with the numbers that change; + 64: in the middle
e_piece: ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,e_rects
        add hl,de
        ld a,(hl)                               ; its first column
        ld (.x + 1),a
        ld e,a
        inc hl
        ld a,(hl)                               ; its first row
        ld (.y + 1),a
        ld (.y1 + 1),a
        inc hl
        ld a,32
        bit 6,c
        ld a,(hl)                               ; how many columns
        ld b,a
        ld a,32
        jr z,.x0
        ld a,b
        rrca                                    ; (a multiple of 8)
        neg
        add a,128 + 32
        sub e
.x0:    ld (.dx + 1),a                          ; from the painting's columns to the picture's
        inc hl
        ld d,(hl)                               ; and rows
        bit 6,c
        jr z,.y0
        ld a,d
        rrca
        neg
        add a,64
        ld (.y1 + 1),a
.y0:    ld a,c
        and 1
        ld (.how + 1),a
.x:     ld a,0
.col:   push bc
        push de
        push af
        ld e,a
        rlca                                    ; 64 columns a page of the painting
        rlca
        and 3
        add a,PG_PIC
        nextreg 0x54,a
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        set 7,h                                 ; slot 4: 128 bytes a column
        push hl
        ld l,e
        ld h,0
.dx:    ld a,0                                  ; -60 to 120
        ld c,a
        cp 128
        jr c,.dx1
        dec h
.dx1:   add hl,a
        ld a,h                                  ; HL = the picture's column
        and 1
        ld h,a
        ld c,l
        ld a,l
        and 0xE0                                ; not-address
        or h
        rlca
        rlca
        rlca
        ld h,a                                  ; bits 7 to 5, and 8: / 32
        and 7
        bit 3,h
        jr z,.lo
        add a,8
.lo:    pop hl
        add a,PG_SET
        nextreg 0x55,a
        ld a,c
        and 31
        or 0xA0                                 ; not-address: slot 5
        ld b,a
.y:     ld a,0
        add a,l
        ld l,a
.y1:    ld a,0
        add a,64
        ld c,a                                  ; BC = where it goes
.how:   ld a,0
        or a
        jr nz,.dot
.plain: ld a,(hl)
        ld (bc),a
        inc l
        inc c
        dec d
        jr nz,.plain
        jr .next
.dot:   ld a,(hl)                               ; 128 to 191 -> 0 to 63, 192 to 207 -> 208 to 223
        inc l
        sub 128
        cp 64
        jr c,.put
        add a,208 - 64
.put:   ld (bc),a
        inc c
        dec d
        jr nz,.dot
.next:
        pop af
        pop de
        pop bc
        inc a
        djnz .col
        ret

; the end's 80 colours, E_SCALE sevenths as bright. A = 0: numbers 128 to 207, those of the pieces that stand; MOVING: 0 to 63, 208 to 223
e_colours: ld (.m + 1),a
        or a
        ld a,(e_now)
        jr nz,.s0
        ld a,(e_still)
.s0:
        add a,a
        add a,a
        add a,a
        ld (.r + 1),a
        ld (.g + 1),a
        ld (.b + 1),a
        nextreg 0x54,PG_PAL
        ld hl,PICPAL + 256 * (P_END - 1)
        nextreg 0x43,0x12
.m:     ld a,0
        or a
        ld a,128
        jr z,.s
        xor a
.s:     nextreg 0x40,a
        ld b,80
.c:     ld a,(.m + 1)
        or a
        jr z,.go
        ld a,b
        cp 16
        jr nz,.go
        nextreg 0x40,208
.go:    push bc
        ld a,(hl)
        inc hl
        ld c,(hl)                               ; the lowest bit of blue
        inc hl
        ld e,a
        rlca
        rlca
        rlca
        and 7
.r:     or 0
        call .t
        ld d,a                                  ; red
        ld a,e
        rrca
        rrca
        and 7
.g:     or 0
        call .t
        ld b,a                                  ; green
        ld a,e
        and 3
        rr c
        adc a,a
.b:     or 0
        call .t
        ld c,a                                  ; blue
        ld a,d
        rrca
        rrca
        rrca
        ld d,a
        ld a,b
        add a,a
        add a,a
        or d
        srl c
        push af
        or c
        nextreg 0x44,a
        pop af
        sbc a,a                                 ; (the carry of the shift was kept in F by the PUSH)
        and 1
        nextreg 0x44,a
        pop bc
        djnz .c
        ret
.t:     push hl
        ld hl,e_shades
        add hl,a
        ld a,(hl)
        pop hl
        ret
e_shades: 
v_      = 0
        DUP 8
c_      = 0
        DUP 8
        db (v_ * c_ + 3) / 7
c_      = c_ + 1
        EDUP
v_      = v_ + 1
        EDUP
e_rects: db 0,0,80,72, 80,0,104,72, 184,0,72,72, 0,72,120,56, 120,72,136,56
m_rows: db 0

; ---- painting A in place of the view; 0: nothing there but black. The game's letters stay to be seen while it changes
page:   ld hl,s_page
        cp (hl)
        ret z
        ld b,a
        push bc
        ld a,(hl)
        or a
        call z,pic_off                          ; the drive's picture was there, or nothing: the panel alone
        pop bc
        ld a,b
        ld (s_page),a
.on:    nextreg 0x1C,1                          ; the view's rows of Layer 2 are dark
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,32 + 63
        ld a,1
        ld (s_rows),a
        ld a,(s_page)
        dec a
        add a,a
        add a,a
        add a,a
        ld b,8
        call unpack
        ld a,(s_page)
        cp P_END
        jr z,.black                             ; that one comes in pieces
        ld ixh,PG_PIC
        ld ixl,PG_SET + 1
        ld a,4
.p:     push af
        ld a,ixh
        nextreg 0x55,a
        inc ixh
        ld hl,0xA000                            ; not-address: slot 5
        call .half
        call .half
        pop af
        dec a
        jr nz,.p
        jr .col
.half:  ld a,ixl
        nextreg 0x56,a
        inc ixl
        ld de,0xC040                            ; not-address: slot 6, row 64
.c:     ld bc,128
        ldir
        ld e,64
        inc d
        ld a,d
        cp 0xE0                                 ; not-address
        jr nz,.c
        jp poll                                 ; (a tune goes on)
.black: call view_black
.col:   ; its colours, Layer 2's from 128 on, and those of the game's inks
        nextreg 0x54,PG_PAL
        ld a,(s_page)
        dec a
        add a,PICPAL >> 8
        ld h,a
        ld l,0
        nextreg 0x43,0x12
        nextreg 0x40,128
        ld b,0
.l:     ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .l
        ld a,(s_page)
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,p_inks
        add hl,de
        nextreg 0x43,0x42                       ; the ULA's second set: the first one stays as it is
        nextreg 0x40,0
        ld b,16
.i:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .i
        ld b,16
.w:     nextreg 0x41,0xE3                       ; every paper, and the border
        djnz .w
        ; and it is there
        nextreg 0x1C,5
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,32 + 191
        nextreg 0x1A,0
        nextreg 0x1A,255
        nextreg 0x1A,64
        nextreg 0x1A,191
        ld a,(s_page)
        cp P_MON
        jr z,.mon
        cp P_END
        jr z,.end
        nextreg 0x15,0x48                       ; the ULA over Layer 2
        nextreg 0x68,0
        ret
.mon:   ; (the monitor's car is switched on when it is drawn)
.end:   nextreg 0x68,0x80
        ret

; ---- the view's rows of Layer 2 are black: number 224, that no painting has
view_black: ld ixl,PG_SET + 1
        ld b,8
.b:     push bc
        ld a,ixl
        nextreg 0x56,a
        inc ixl
        ld hl,0xC040                            ; not-address: slot 6
        ld b,32
.b1:    push bc
        push hl
        ld d,h
        ld e,l
        inc e
        ld (hl),224
        ld bc,127
        ldir
        pop hl
        inc h
        pop bc
        djnz .b1
        pop bc
        djnz .b
        ret
; ---- back to the road: its rows and the colours that the paintings have used
rows_back: ld a,(s_rows)
        or a
        ret z
        xor a
        ld (s_rows),a
        ld (s_page),a
        dec a
        ld (s_stage),a                          ; the sky and all colours with the stage
        ld ixl,PG_SET
        ld a,40
.p:     push af
        ld b,1
        call unpack
        ld a,ixl
        nextreg 0x55,a
        inc ixl
        ld hl,0xC000                            ; not-address: slot 6
        ld de,0xA000 + R_ROAD                   ; not-address
        ld b,32
.c:     push bc
        push de
        ld bc,96
        ldir
        pop de
        pop bc
        inc d
        djnz .c
        pop af
        inc a
        cp 50
        jr nz,.p
        xor a
        ret

; ---- the pieces A to A + B - 1 of PG_ZIP, 4096 bytes or less each -> PG_PIC on, at slot 6. Slots 4 and 5 are lost, IX kept
unpack: ld c,PG_PIC
        ld de,0xC000                            ; not-address
.p:     push af
        push bc
        push de
        ld l,a
        add a,a
        add a,l
        ld l,a
        ld h,0x80                               ; not-address: slot 4: a word and a page each
        nextreg 0x54,PG_ZIP
        ld a,c
        nextreg 0x56,a
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        nextreg 0x54,a
        inc a
        nextreg 0x55,a
        ld h,b
        ld l,c
        call zip.dzx0
        call poll                               ; (a tune goes on)
        pop de
        pop bc
        ld a,d
        xor 0x10
        ld d,a
        and 0x10
        jr nz,.n
        inc c
.n:     pop af
        inc a
        djnz .p
        ret
        MODULE zip
        INCLUDE "lib/dzx0.inc"
        ENDMODULE
; the game's inks 0 to 7 and bright, on each of the pages. 0xE3: not to be seen
p_inks: db 0xE3,0x57,0xE8,0xEB,0xD0,0x9B,0xF4,0xDB,  0xE3,0x77,0xF1,0xEF,0xF9,0xDF,0xFD,0xFF     ; lists: red is orange, cyan ice, green gold
        db 0xE3,0x57,0xF0,0xEB,0xD0,0xE3,0xF4,0xDB,  0xE3,0x77,0xF5,0xEF,0xF9,0xE3,0xFD,0xFF     ; the title: cyan is the name, which is painted
        ds 16,0xE3                                                                                 ; the monitor
        ds 16,0xE3                                                                                 ; the end's picture
        db 0xE3,0x24,0x48,0x6D,0x8D,0xB1,0xD5,0xF9,  0xE3,0x25,0x49,0x92,0xB6,0xDB,0xDF,0xFF     ; the last words: the inks are how bright they are
        DISP $ - 0x2000                         ; not-address: at slot 6
        INCLUDE "chase_hq_forks.asm"
        ENT
scr_end:
        ASSERT scr_end <= 0xFFFF                ; not-address

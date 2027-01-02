; Rod-Land, "Painted scenery": the pages, in PAINTPG (asm/rod_land_paint.asm has the hooks that lead here). Interrupts off, 28 MHz.
; The painted picture stands on Layer 2. Over it lies the game's own screen, from the page's first text line on: its paper is see-through, its
; inks 4 to 7 change their shade four times a text row by the copper, as the painted letters do. Before a page dissolves its letters go into
; Layer 2's picture; the game's screen then is the mask, as for a scene.
G_LINE: DB 0                                    ; first line of the game's screen on show
G_FLAGS: DB 0                                   ; PG_*
G_PIC:  DB 255                                  ; the picture on show
G_MUS:  DB 0                                    ; 1: the interrupt would play music
G_NEXT: DW 0                                    ; lines from the window's start to the next interrupt
G_SP:   DW 0
        DS 64
G_STACK:

; ---- the music goes on: what the interrupts would have played till now. Every register but AF is lost -------------------------------------
; Every place that works longer than a frame with interrupts off opens a window (p_since), then calls hlib_pace_tick and this
p_music: ld a,(G_MUS)
        or a
        ret z
.a:     ld hl,(HLIB_V_PACE + 2)
        ld de,(G_NEXT)
        or a
        sbc hl,de
        ret c
        call p_frame
        add hl,de
        ld (G_NEXT),hl
        ld a,0x56                               ; not-address: NextReg number
        call p_nr
        push af
        ld a,0x57                               ; not-address: NextReg number
        call p_nr
        pop hl
        ld l,a                                  ; H, L: slots 6 and 7
        ld (G_SP),sp
        ld sp,G_STACK
        push hl
        nextreg 0x56,12                         ; not-address: bank 6, the player
        nextreg 0x57,13                         ; not-address: ... its second half
        call SITE_LOCAL_PAGE_MUSIC_PLAY         ; keeps every register
        pop hl
        ld a,h
        nextreg 0x56,a
        ld a,l
        nextreg 0x57,a
        ld sp,(G_SP)
        jr .a
; -> HL = lines a frame. AF lost
p_frame: ld hl,(HLIB_V_PACE + 6)
        ld a,h
        or l
        ret nz
        ld hl,HLIB_PACE_NL
        ret
; D = 1: interrupts were on. A window from now on
p_since: xor a
        ld (G_MUS),a
        dec d
        jr nz,.no
        ld hl,(SITE_LOCAL_DATA_PAGE_ISR)
        ld de,PAGE_ISR
        sbc hl,de                               ; carry is clear
        jr nz,.no
        inc a
        ld (G_MUS),a
.no:    call hlib_pace_open
        ld de,(HLIB_V_PACE)                     ; the line now
        ld hl,INT_LINE
        or a
        sbc hl,de
        jr z,.wrap
        jr nc,.in
.wrap:  ex de,hl
        call p_frame
        add hl,de
.in:    ld (G_NEXT),hl
        ret
PAGE_ISR  EQU 0x8CC2                            ; not-address: the game's interrupt on pages with music
INT_LINE  EQU 248                               ; not-address: the line of the interrupt, 128K
p_since_end:
        call hlib_pace_tick
        call p_music
        xor a
        ld (G_MUS),a
        ld (HLIB_V_PACE + 10),a                 ; the window is closed, no debt
        ld h,a
        ld l,a
        ld (HLIB_V_PACE + 4),hl
        ret

; ---- a page: A = its picture (255 none: all black), B = first line of the game's screen, C = flags, D = 1 interrupts were on ---------------------
p_page: ld (.pic),a
        ld e,a
        bit 7,c                                 ; PG_KEEP
        jr z,.new
        ld a,(V_STATE)
        cp 4
        jr nz,.new
        ld a,(G_PIC)
        cp e
        ret z
.new:   ld a,c
        ld (G_FLAGS),a
        ld a,b
        ld (G_LINE),a
        call p_since
        nextreg 0x62,0                          ; the copper stops
        nextreg 0x43,0x20                       ; the first colours, the usual use of the game's
        call p_inks.usual
        ld a,(G_FLAGS)
        bit 2,a                                 ; PG_BAR
        push af
        call nz,p_bar
        pop af
        call z,p_bare
.pic    EQU $ + 1
        ld a,0
        cp 255
        jp z,p_since_end
        ld e,a
        ld a,(G_FLAGS)
        bit 3,a                                 ; PG_STORY
        jr z,.n
        ld a,(SITE_LOCAL_DATA_PAGE_STORYNO)
        cp 10
        jr c,.s
        ld a,120                                ; the last picture is higher
        ld (G_LINE),a
        ld a,10
.s:     add a,e
        ld e,a
.n:     xor a
        ld (V_PNO),a
        ld a,(G_FLAGS)
        and 4                                   ; PG_BAR
        ld a,255
        jr z,.all
        ld a,11                                 ; not-address: the stream with the panel's lines
.all:   ld (V_LEFT),a
        ld a,255
        ld (V_HAVE),a
        ld a,0x57                               ; not-address: NextReg number
        call p_nr
        push af
        push de
        nextreg 0x57,PACKPG
        ld d,J_PAGE
        call 0xFFFD                             ; not-address: the reader's way in
        pop de
        pop af
        nextreg 0x57,a
        ld a,255
        ld (G_PIC),a
        ld a,(V_PNO)
        or a
        jr nz,.show                             ; it did not come
        ld a,e
        ld (G_PIC),a
        cp E_BACK
        jr z,.scene
        ld a,1
        ld (V_PCOL),a
        ld a,PAGECOL
        call p_l2col
        jr .col
.scene: ld a,(V_PCOL)
        or a
        call nz,p_scenecol
.col:   call p_inks
        call p_copper
.show:  call hlib_pace_tick
        call p_music
.top:   call hlib_line                          ; from the bottom border on
        ld de,192
        or a
        sbc hl,de
        jr c,.top
        ld a,(V_PNO)
        or a
        jr nz,.own
        nextreg 0x12,LA / 2
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x42,7                          ; ULANext: the ink is the lowest three bits
        nextreg 0x43,0x01
        nextreg 0x62,0xC0                       ; the copper, from its start at every picture
        ld a,(G_LINE)
.over:  nextreg 0x1C,4
        nextreg 0x1A,0
        nextreg 0x1A,255
        nextreg 0x1A,a
        ld a,(G_FLAGS)
        and 4                                   ; PG_BAR
        ld a,191
        ld b,4
        jr z,.last
        ld a,175
        inc b
.last:  nextreg 0x1A,a
        nextreg 0x15,0x11                       ; the game's screen over sprites over Layer 2
        ld a,(V_PNO)
        or a
        jr z,.st
        nextreg 0x15,0x09                       ; the game's own page: its paper is not see-through, the girls stand before it, Layer 2 behind
.st:    ld a,b
        ld (V_STATE),a
        jp p_since_end
.own:   xor a                                   ; the game's page as it is
        jr .over

; Layer 2's first colours: the scenes' again; p_l2col: the 256 at the start of page A
p_scenecol:
        xor a
        ld (V_PCOL),a
        ld a,COLPG
p_l2col: nextreg 0x53,a
        nextreg 0x43,0x10
        nextreg 0x40,0
        ld hl,0x6000                            ; not-address: where slot 3 stands
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x43,0x20
        nextreg 0x53,11                         ; not-address: the game's page
        ret

; the game's colours for its letters: inks 1 to 3 as they stay, 4 to 7 the copper changes, all papers see-through
p_inks: nextreg 0x43,0x00
        nextreg 0x40,0
        nextreg 0x41,KEYCOL
        ld hl,p_shades + 16
        ld b,3
.i:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .i
        nextreg 0x40,128                        ; not-address: ULANext's papers
        ld b,32
.p:     nextreg 0x41,KEYCOL
        djnz .p
        ret
; the usual eight
.usual: nextreg 0x43,0x00
        nextreg 0x40,0
        ld hl,.eight
        ld b,8
.u:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .u
        nextreg 0x43,0x20
        ret
.eight: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; not-address: colours

; the letters' colours, RRRGGGBB: four shades from the top of a letter to its foot, inks 4 to 7; then inks 1, 2, 3
p_shades:
        DB 0xDE,0x9D,0x5C,0x34                  ; not-address: green
        DB 0xFE,0xF8,0xF0,0xC8                  ; not-address: gold, the painted letters' own shades
        DB 0xFE,0xFA,0xF1,0xCD                  ; not-address: rose
        DB 0xFF,0xFF,0xDB,0xB7                  ; not-address: white
        DB 0x73,0xE9,0xEF                       ; not-address: blue, red, pink
        ASSERT $ - p_shades == 19

; the copper: at lines 0, 2, 4 and 6 of each text row, right of the picture, the next line's shade
p_copper:
        nextreg 0x61,0
        nextreg 0x62,0
        ld c,0                                  ; the line
.l:     ld a,(G_FLAGS)
        and 16                                  ; PG_FLAT
        ld a,c
        jr z,.s
        sub FLAT_LINE
        jr z,.s                                 ; from the drawings' first line on the first shade
        cp FLAT_LINES
        jr c,.next                              ; ... and it stays to their last
        ld a,c
.s:     rrca
        and 3
        ld hl,p_shades
        add hl,a
        nextreg 0x60,0x80 + 2 * COP_COL         ; WAIT
        ld a,c
        nextreg 0x60,a
        nextreg 0x60,0x40                       ; the colour's number: 4
        nextreg 0x60,4
        ld b,4
.i:     nextreg 0x60,0x41
        ld a,(hl)
        add hl,4
        nextreg 0x60,a
        djnz .i
.next:  inc c
        inc c
        ld a,c
        cp 192
        jr nz,.l
        nextreg 0x60,0xFF                       ; the end
        nextreg 0x60,0xFF
        ret
COP_COL   EQU 36                                ; not-address: of 8 dots
FLAT_LINE EQU 118                               ; not-address: the line before last over the credits page's drawings, text rows 15 to 20
FLAT_LINES EQU 50                               ; not-address: to their last line

; ---- the letters on show put into Layer 2's picture ------------------------------------------------------------------------------------------
p_letters:
        call p_shown
        nextreg 0x52,a
        ld a,(G_LINE)
        ld c,a                                  ; the line
.y:     ld a,c
        rlca
        rlca
        rlca
        and 7
        add a,LA
        nextreg 0x53,a
        ld a,c
        and 0x1F
        or 0x60                                 ; not-address: where slot 3 stands
        ld d,a
        ld e,0
        ld a,c                                  ; the line's place on the game's screen
        and 7
        ld h,a
        ld a,c
        rrca
        rrca
        rrca
        and 0x18
        or h
        or 0x40                                 ; not-address: where slot 2 stands
        ld h,a
        ld a,c
        add a,a
        add a,a
        and 0xE0
        ld l,a
        ld b,32
.x:     ld a,(hl)
        or a
        call nz,.dots
        inc l
        ld a,e
        add a,8
        ld e,a
        djnz .x
        inc c
        ld a,(G_FLAGS)
        and 4                                   ; PG_BAR
        ld a,192
        jr z,.e
        ld a,176
.e:     cp c
        jr nz,.y
        nextreg 0x52,10                         ; not-address: bank 5
        nextreg 0x53,11                         ; not-address
        ret
; A = eight dots of cell HL, DE = their place, C = the line
.dots:  push bc
        push de
        push hl
        ld b,a
        ld a,h                                  ; its colour
        rrca
        rrca
        rrca
        and 3
        or 0x58                                 ; not-address: the colours of the game's screen
        ld h,a
        ld a,(hl)
        and 7
        jr z,.none
        cp 4
        jr c,.flat
        sub 4
        add a,a
        add a,a
        ld l,a                                  ; ink's first shade
        call p_step
        add a,l
        jr .put
.flat:  add a,16 - 1                            ; not-address: inks 1 to 3 behind the sixteen shades
.put:   add a,C_INK
        ld c,a
.d:     sla b
        jr nc,.o
        ld a,c
        ld (de),a
.o:     inc e
        ld a,b
        and a                                   ; the bits not looked at yet, a 0 behind them
        jr nz,.d
.none:  pop hl
        pop de
        pop bc
        ret
; C = the line -> A = its shade, 0 to 3: lines 1 and 2, 3 and 4, 5 and 6, 7 and the next 0
p_step: ld a,(G_FLAGS)
        and 16                                  ; PG_FLAT
        jr z,.s
        ld a,c
        sub FLAT_LINE + 1
        cp FLAT_LINES
        ld a,0
        ret c
.s:     ld a,c
        dec a
        rrca
        and 3
        ret

; ---- a page dissolves: D = 1 interrupts were on ----------------------------------------------------------------------------------------------
p_pfade: xor a
        ld (V_ROWS),a
        ld (V_COV),a
        ld a,(V_STATE)
        cp 4
        ret c
        ld a,(V_PNO)
        or a
        ret nz                                  ; the game's own page: its own dissolve
        ld hl,(SITE_LOCAL_DISSOLVE_DRAW + 1)
        ld a,h
        and 0x1F
        or l
        ret nz                                  ; from a line further down: the letters alone
        call p_since
        call p_letters
        call hlib_pace_tick
        call p_music
        nextreg 0x1C,4                          ; the letters are in the picture: the game's screen away while it is filled
        nextreg 0x1A,255
        nextreg 0x1A,0
        nextreg 0x1A,191
        nextreg 0x1A,0
        nextreg 0x62,0
        call p_keep
        ld hl,0x5800                            ; not-address: the colours of the game's screen
        ld de,0x7800                            ; not-address: ... kept behind its dots
        ld bc,HW_ATTR_SIZE
        ldir
        ld hl,0x5800                            ; not-address: the colours of the game's screen
        ld de,0x5801                            ; not-address: the next byte
        ld bc,0x02FF
        ld (hl),7
        ldir
        ld a,(V_STATE)
        cp 5
        ld a,175
        jr z,.bar
        ld a,(SITE_LOCAL_DISSOLVE_DRAW + 7)
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a
        ld a,24
        sub e
        ld (V_ROWS),a
        ld a,191
.bar:   nextreg 0x43,0x22                       ; not-address: the second ULA colours, the others' first
        nextreg 0x1C,4
        nextreg 0x1A,0
        nextreg 0x1A,255
        nextreg 0x1A,0
        nextreg 0x1A,a
        ld a,1
        ld (V_COV),a
        nextreg 0x52,10                         ; not-address: bank 5
        nextreg 0x53,11                         ; not-address
        jp p_since_end

; a step's end: each of the A rows below the part the game takes, as the row over it
p_rows: ld c,a
        call p_shown
        nextreg 0x52,a
        ld a,24
        sub c
        ld b,a                                  ; the row
.r:     push bc
        ld a,b
        call .at
        ex de,hl                                ; DE = its place
        ld a,b
        dec a
        call .at
        ld b,8
.l:     push bc
        push hl
        push de
        ld bc,32
        ldir
        pop de
        pop hl
        pop bc
        inc h
        inc d
        djnz .l
        pop bc
        inc b
        ld a,b
        cp 24
        jr nz,.r
        nextreg 0x52,10                         ; not-address: bank 5
        ret
.at:    ld l,a                                  ; A = a row -> HL = its first line on the game's screen at slot 2
        and 0x18
        or 0x40                                 ; not-address: where slot 2 stands
        ld h,a
        ld a,l
        and 7
        rrca
        rrca
        rrca
        ld l,a
        ret

; the page is gone, or its letters are. Slot 2: WORK, slot 3: TAB
p_pfaded:
        call hide
        ld a,(V_COV)
        or a
        ret z
        xor a
        ld (V_COV),a
        ld (V_ROWS),a
        ld a,(V_STATE)
        cp 5
        push af
        call z,p_bar
        pop af
        call nz,p_bare
        nextreg 0x43,0x20
        call p_inks.usual
        call p_back
        ld bc,HW_ATTR_SIZE                      ; HL, DE: the colours, as they were
        ldir
        ret

; Enduro Racer, "Painted scenery": what is not in a hurry (INCLUDEd by enduro_racer_painted.asm behind the pack's reader, page 16 at slot 7; FAR calls it):
; the set-up with the title, the slide to the left, the start of a race, and the pages outside the race: credits, menu with its two boxes, names.
; Art and numbers: nexclash/enduro_racer_pages.py.
;
; A page has both pictures of Layer 2: the one on show (V_DST) and its clean ground in the other. It is unpacked during the slide, a sixth of it a step.
; After that the game goes on as always, and each letter, bar and box it draws is drawn here too, at its place: the ground first, then the letter. The
; credits are one picture that rises as the game's lines do. Without the pages in the pack (V_ART = 0) they stay the game's own.
; The code is at slot 7, so slots 4 and 6 are what is read and what is written, and the stack is the hooks'.
PG_ART  EQU 24                                  ; not-address: the shared art, then three pages of packed pictures; what the build without the line has there is not used with it
PG_TMP  EQU 28                                  ; not-address: a box being unpacked, two pages
ART_PAGES EQU 4                                 ; not-address
; PG_ART at slot 4
A_BAR   EQU 0x9000                              ; not-address: ten rows of 176, 256 apart
A_LIST  EQU 0x90B0                              ; not-address: the packed streams: page, address at slot 4; 3 pages of 6, the first box, the second in two
A_SIGNS EQU 0x92B0                              ; not-address: by code - 32: its cell; 0xFF the space, 0xFE nothing of ours
A_PAL   EQU 0x9A00                              ; not-address: the colours of the three pages
T_TITLE EQU 0x9E00                              ; not-address: the title's, at the end of the last page
FRAMES  EQU 52                                  ; cells 0 to 51 the letters, then the eight pieces of the frame round the chosen letter
R_GOLD  EQU 160                                 ; the ramps: palette numbers of edge, light, middle, dark
R_WHITE EQU 164
R_ICE   EQU 168
R_GREEN EQU 172
R_CYAN  EQU 176
R_RED   EQU 180
R_PINK  EQU 184
P_CREDITS EQU 1
P_MENU  EQU 2
P_NAMES EQU 3
RISE    EQU 164                                 ; steps the credits rise
PRINTAT EQU SITE_LOCAL_PRINT_AT

; ---- the game's first clear of the screen: everything from the card
p_setup:
        ld a,1
        ld (v_ready),a
        ld hl,SITE_START_TAIL                   ; where the start-up code stood: zeros again
        ld de,SITE_START_TAIL + 1
        ld bc,168 - 1
        ld (hl),0
        ldir
        ld b,2                                  ; what cannot be read is tried once more, all of it
.try:   xor a
        ld (nxb_state),a
        ld (v_art),a
        ld hl,0
        ld (nxb_pass),hl
        ld (nxb_bad),hl
        call nxb_run                            ; (all registers kept)
        ld a,(v_art)
        ld c,a
        ld a,(j_ok)
        and c
        jr nz,.read
        ld a,(nxb_path)
        or a
        jr z,.read                              ; no pack: nothing to try
        djnz .try
.read:  ld a,(j_ok)
        ld (v_on),a
        or a
        jp nz,.on
        ld b,a
        ld a,(v_art)
        add a,a                                 ; what is wrong, for the player to tell: 0 no pack, 1 nothing of it could be used, 3 its pages could, the race's pictures not
        ld c,a
        ld a,(nxb_path)
        or a
        jr z,.none
        inc c
.none:  ld a,c
        add a,'0'
        ld (.digit),a
        ld a,b
        ld (v_art),a                            ; the card's error after the title: off again
        ld a,(v_l2)
        or a
        call nz,off
        ; it says so on the loading screen's last row, for a while or until a key: the game would else begin as if the line were off
        ld hl,0x50E0                            ; not-address: the screen's last row of cells
        ld b,8
.r:     push hl
        ld d,h
        ld e,l
        inc e
        ld (hl),0
        push bc
        ld bc,31
        ldir
        pop bc
        pop hl
        inc h
        djnz .r
        ld hl,0x5AE0                            ; not-address: its colours
        ld b,32
.c:     ld (hl),0x57                            ; not-address: white on red
        inc l
        djnz .c
        ld hl,.text
        ld de,0x50E2                            ; not-address: the message's place on the screen
.t:     ld a,(hl)
        or a
        jr z,.said
        inc hl
        push hl
        push de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,SITE_LOCAL_FONT_THIN
        add hl,bc
        ld b,8
.g8:    ld a,(hl)
        ld (de),a
        inc hl
        inc d
        djnz .g8
        pop de
        pop hl
        inc e
        jr .t
.said:  ld d,SAID
        jr .f
.text:  db "PAINTED SCENERY NOT LOADED "
.digit: db "0",0
.on:
    IFDEF MOVE
        ld hl,mv_tables
        call m21r
    ENDIF
        nextreg 0x54,PG_TAB
        ld a,(v_43)
        or 0x20                                 ; the sprites' first palette
        nextreg 0x43,a
        nextreg 0x40,0
        ld hl,T_SPR
        call pairs
        ld a,(v_43)
        nextreg 0x43,a
        nextreg 0x4B,0                          ; the see-through number
        ld bc,HW_PORT_SPRITE_SLOT                            ; no sprite from before
        xor a
        out (c),a
        ld h,2                                  ; 128 of 4 bytes
        ld bc,0x0057
.sp:    out (c),a
        djnz .sp
        dec h
        jr nz,.sp
        ld bc,HW_PORT_NEXT_REG_SELECT                            ; the interrupt's line: 248, at 60 Hz 224
        ld a,5
        out (c),a
        inc b
        in a,(c)
        and 4
        jr z,.hz
        ld a,222
        ld (guard_a + 1),a
        ld a,220
        ld (guard_b + 1),a
.hz:    ld a,(v_l2)
        or a
        ret z
        ; the title stays a little longer than the card takes, or until a key
        ld d,HOLD
.f:     call .line
        jr nz,.f
.g:     xor a
        in a,(0xFE)
        cpl
        and 0x1F
        ret nz
        call .line
        jr z,.g
        dec d
        jr nz,.f
        ret
.line:  ld bc,HW_PORT_NEXT_REG_SELECT                            ; Z: the beam is in the first half of the picture's lines
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ret nz
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        and 0x80
        ret
HOLD    EQU 100                                 ; frames
SAID    EQU 250

; the reader's job for the pages, before the race's: the art, and the title on show at once. Nothing here is an error for the race.
j_art:  ld hl,2                                 ; kind 2, number 0: the art
        ld bc,0
        call nxb_find
        ret c
        ld b,ART_PAGES
        ld a,PG_ART
        call pages
        ret c
        ld a,1
        ld (v_art),a
        ld hl,2                                 ; number 1: the title, into the second picture; the buffer is the first
        ld bc,1
        call nxb_find
        ret c
        ld b,6
        ld a,PG_L2B
        call pages
        ret c
        nextreg 0x54,PG_ART + ART_PAGES - 1
        ld a,0x50                               ; the second palette, then on show
        nextreg 0x43,a
        nextreg 0x40,0
        ld hl,T_TITLE
        call pairs
        nextreg 0x43,4
        ld a,4
        ld (v_43),a
        ld a,PG_L2B
        ld (v_show),a
        ld (v_dst),a
        nextreg 0x12,PG_L2B / 2
        nextreg 0x15,0
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        dec a
        ld (v_l2),a
        ret

; ---- the slide. DE = where the game goes on behind it
p_clear: push de
        ld a,(v_ready)
        or a
    IFDEF MOVE
        call z,p_setup
    ELSE
        call z,mv_look
    ENDIF
        ld a,(v_off)
        or a
        call nz,off
        pop de
        xor a
        ld (v_page),a
        ld (v_jobs),a
        ld (v_wipe),a
        ld b,a
        ld a,(v_l2)
        or a
        jr z,.w
        ld a,32                                 ; the steps to come
        ld (v_wipe),a
.w:     ld a,(v_art)
        or a
        jr z,.set
        ld hl,.pages
.l:     inc b
        ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,.no
        cp d
        jr z,.set
.no:    ld a,b
        cp P_NAMES
        jr nz,.l
        ld b,0                                  ; a race, or nothing
.set:   ld a,b
        ld (v_next),a
        or a
        ret z
        ld a,6
        ld (v_jobs),a
        ld a,(v_show)
        xor PG_L2A ^ PG_L2B
        ld (v_dst),a
        ret
.pages: dw SITE_LOCAL_PAGE_CREDITS,SITE_LOCAL_PAGE_MENU,SITE_LOCAL_PAGE_NAMES

; a step of it. The picture goes a step behind the screen, so nothing of the game's own shows beside it, and is off a moment after the last step
p_wipe: ld a,(v_wipe)
        or a
        jr z,.job
        dec a
        ld (v_wipe),a
        jr nz,.on
        ld hl,v_off                             ; frames: a step takes two
        ld (hl),4
.on:    cpl                                     ; 31 - A: how many steps the screen has gone
        add a,32
        add a,a
        add a,a
        add a,a
        nextreg 0x16,a
        ld e,a
        nextreg 0x1C,1
        nextreg 0x18,0
        ld a,255
        sub e
        nextreg 0x18,a
        ld a,(v_y1)
        nextreg 0x18,a
        nextreg 0x18,191
        ld b,e
        call sprites
.job:   ld hl,v_jobs                            ; a sixth of the page to come
        ld a,(hl)
        or a
        ret z
        dec (hl)
        ld a,6
        sub (hl)
        dec a                                   ; which
        ld c,a
        ld a,(v_dst)
; sixth.of: number C of the page V_NEXT into the picture that begins at page A
sixth:
.of:    add a,c
        ld b,a
        ld a,(v_next)
        dec a
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,c
; stream: number A of the list into page B
stream: nextreg 0x54,PG_ART
        ld e,a
        add a,a
        add a,e
        add a,low A_LIST
        ld l,a
        ld h,high A_LIST
        ld a,b
        nextreg 0x56,a
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld h,(hl)
        ld l,e
        nextreg 0x54,a
        ld de,0xC000                            ; not-address: the page in slot 6
; unzx: dzx0 (asm/lib/dzx0.inc) with a look at the clock at every 64th match: these 8K take up to 26 ms, and of more than a frame between two looks the clock
; loses one. A step of the slide has a window open, a box or the menu a debt
unzx:   ld bc,0xFFFF
        push bc
        inc bc
        ld a,0x80
.lit:   call dzx0.elias
        ldir
        add a,a
        jr c,.new
        call dzx0.elias
.copy:  ex (sp),hl
        push hl
        add hl,de
        ldir
        ld hl,z_n
        dec (hl)
        call z,look
        pop hl
        ex (sp),hl
        add a,a
        jr nc,.lit
.new:   pop bc
        ld c,0xFE
        call dzx0.loop
        inc c
        ret z
        ld b,c
        ld c,(hl)
        inc hl
        rr b
        rr c
        push bc
        ld bc,1
        call nc,dzx0.back
        inc bc
        jr .copy
; look: at the clock, in a page's work. HL lost
look:   push af
        push bc
        push de
        ld a,64
        ld (z_n),a
        ld a,(v_win)
        or a
        ld hl,hlib_debt_tick
        jr z,.go
        ld hl,hlib_pace_tick
.go:    call .to
        pop de
        pop bc
        pop af
        ret
.to:    jp (hl)
z_n:    db 64

; the slide is over: the page's own picture
p_start: ld a,(v_next)
        or a
        ret z
        ld (v_page),a
        push af
        call off
        ld (v_box),a
        ld (v_bar),a
        nextreg 0x54,PG_ART
        pop af
        push af
        dec a
        add a,a
        add a,high A_PAL
        ld h,a
        ld l,0
        ld a,0xFF
        ld (v_palof),a                          ; the race has to bring its own again
        call palette.at
        call dma_up
        ld a,(v_dst)                            ; the clean ground into the other picture
        ld d,a
        xor PG_L2A ^ PG_L2B
        ld e,a
        ld b,6
.p:     ld a,d
        nextreg 0x54,a
        ld a,e
        nextreg 0x56,a
        call copy8k
        inc d
        inc e
        djnz .p
        call nomap
        pop af
        cp P_CREDITS
        jr nz,.on
        xor a
        ld (v_k),a
        call rise
        call flip.rise
.on:    ld a,1
        ld (v_flip),a
        ret

; slot 4's page into slot 6's by DMA, a row of 256 at a time; none starts in the three lines around the interrupt's. BC, DE kept
copy8k: push bc
        push de
        ld a,0x80                               ; not-address: slot 4
        ld (dmc + 2),a
        ld a,0xC0                               ; not-address: slot 6
        ld (dmc + 7),a
        ld a,(guard_a + 1)
        ld (.g + 1),a
        ld d,32
.r:     ld bc,HW_PORT_NEXT_REG_DATA
.w:     in a,(c)
.g:     sub 246
        cp 3
        jr c,.w
        ld hl,dmc
        ld bc,10 * 256 + 0x6B
        otir
        ld hl,dmc + 2
        inc (hl)
        ld hl,dmc + 7
        inc (hl)
        dec d
        jr nz,.r
        pop de
        pop bc
        ret
dmc:    db 0x7D
        dw 0,256
        db 0xAD
        dw 0
        db 0xCF,0x87

; ---- a step of the credits: the whole picture a dot up
p_rise: ld a,(v_page)
        cp P_CREDITS
        ret nz
        ld hl,v_k
        inc (hl)
        ld a,(hl)
        call rise
        ld hl,v_flip                            ; with the next interrupt
        set 1,(hl)
        ret
rise:   ld b,a                                  ; A steps up: the picture begins at row RISE - A
        ld a,RISE
        sub b
        jr nc,.a
        xor a
.a:     ld (v_y1),a
        neg
        jr z,.b
        add a,192
.b:     ld (v_rise),a
        ret

; ---- a letter of a page: A its code, B its column, C its row, V_DE's low byte its colours
p_char: ld hl,(PRINTAT)                         ; the game adds this to every place
        add hl,bc
        ld b,h
        ld c,l
        ld d,a
        ld a,(v_page)
        cp P_CREDITS
        ret z                                   ; its lines are in the picture
        ld a,d
        sub 32
        cp 64
        ret nc
        nextreg 0x54,PG_ART
        ld h,high A_SIGNS
        add a,low A_SIGNS
        ld l,a
        ld d,(hl)                               ; its cell
        ld a,(v_page)
        cp P_NAMES
        jr z,.names
        ld a,c
        cp 32
        ret c                                   ; the band is in the picture
        ld a,d
        inc a
        jr z,.m
        cp FRAMES + 1
        ret nc                                  ; the boxes have their frames
.m:     call mapped
        ld (hl),d
        jr .ink
.names: ld a,d
        cp 0xFE
        ret z
        ld a,c                                  ; the headings go below the cup
        cp 16
        jr nz,.n
        ld c,36
.n:     cp 32
        jr nz,.ink
        ld c,44
.ink:   call ground8
        ld a,d
        inc a
        ret z                                   ; a space
        ld e,0                                  ; the frame has colours of its own
        cp FRAMES + 1
        jr nc,sign
        ld a,(v_de)
        call ramp

; sign: D over what is there, E is added to its numbers. B column, C row; they and DE are kept
sign:   push bc
        push de
        call spot
        ex de,hl
        res 7,d                                 ; not-address: slot 6 for slot 4: 0x80 to 0xC0
        set 7,d
        set 6,d
        ld c,l
        push de
        ld e,h
        ld d,64
        mul d,e
        ex de,hl
        set 7,h                                 ; not-address: slot 4
        pop de
        nextreg 0x54,PG_ART
        ld b,8
.r:     push bc
        ld b,8
.d:     ld a,(hl)
        inc hl
        or a
        jr z,.n
        add a,c
        ld (de),a
.n:     inc e
        djnz .d
        ld a,e
        sub 8
        ld e,a
        inc d
        pop bc
        djnz .r
        pop de
        pop bc
        ret

; ramp: the attribute A of a letter in row C -> E what is added to its numbers. AF lost
ramp:   ld e,a
        and 0x38
        jr z,.ink
        cp 0x10                                 ; a key, white on red
        ld e,R_GOLD - 1
        ret z
        ld e,R_ICE - 1                          ; the boxes' lines, white on blue
        ret
.ink:   ld a,e
        and 7
        ld e,R_GOLD - 1
        cp 6
        ret z
        ld e,R_WHITE - 1
        cp 7
        ret z
        ld e,R_CYAN - 1
        cp 5
        ret z
        ld e,R_GREEN - 1
        cp 4
        ret z
        ld a,c
        cp 48
        ld e,R_RED - 1                          ; a heading
        ret c
        ld e,R_PINK - 1                         ; a name being typed
        ret

; spot: column B, row C -> HL in the clean ground at slot 4, the same place of the picture on show at slot 6. AF lost
spot:   ld a,c
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,(v_dst)
        add a,l
        nextreg 0x56,a
        sub l
        xor PG_L2A ^ PG_L2B
        add a,l
        nextreg 0x54,a
        ld a,c
        and 31
        or 0x80                                 ; not-address: slot 4
        ld h,a
        ld a,b
        add a,a
        add a,a
        add a,a
        ld l,a
        ret

; ground8: 8 x 8 dots of the ground at column B, row C. BC, DE kept
ground8: push bc
        push de
        call spot
        ld e,l
        ld a,h
        xor 0x40
        ld d,a
        ld a,8
.r:     DUP 8
        ldi
        EDUP
        add hl,248
        add de,248
        dec a
        jr nz,.r
        pop de
        pop bc
        ret

; mapped: column B, row C -> HL where the cell that is there is noted. A lost
mapped: ld h,0
        ld l,c
        add hl,hl
        add hl,hl
        ld a,l
        add a,b
        ld l,a
        add hl,map
        ret
nomap:  ld hl,map
        ld de,map + 1
        ld bc,32 * 24 - 1
        ld (hl),0xFF
        ldir
        ret

; ---- the bar behind the chosen line: V_BC its place, V_DE: its width in columns, the colours it leaves behind
p_unbar: xor a
        jr bar
p_bar:  ld a,1
bar:    ld (b_on),a
        ld a,(v_page)
        cp P_MENU
        ret nz
        ld hl,(PRINTAT)
        ld bc,(v_bc)
        add hl,bc
        ld (b_at),hl
        ld a,(v_de + 1)
        ld (b_wide),a
        ld b,a
        ld a,(v_box)
        or a
        jr nz,.rows
        ld (v_barat),hl                         ; the menu's own: to be cleared when the lines are printed again
        ld a,(b_on)
        or a
        jr z,.o
        ld a,b
.o:     ld (v_bar),a
.rows:  call barrows
        ld bc,(b_at)                            ; and the letters over it
        ld a,(b_wide)
.l:     push af
        call mapped
        ld d,(hl)
        ld a,d
        inc a
        jr z,.no
        ld e,R_WHITE - 1
        ld a,(b_on)
        or a
        jr nz,.w
        ld a,(v_de)
        call ramp
.w:     call sign
.no:    inc b
        pop af
        dec a
        jr nz,.l
        ret

; its ten rows, from the one above the letters; in a box only eight, the letters' own
barrows: ld bc,(b_at)
        ld d,0                                  ; the row of the art
        ld a,(v_box)
        or a
        jr nz,.r
        dec c
.r:     call spot
        push de
        push bc
        ld a,h
        xor 0x40
        ld d,a
        ld e,l
        ld a,(b_wide)
        add a,a
        add a,a
        ld b,a                                  ; half of it
        push bc
        push de
        ld l,a
        ld h,0
        add hl,hl
        ld b,h
        ld c,l
        ld a,d
        xor 0x40
        ld h,a
        ld l,e
        ldir
        pop de
        pop bc
        ld a,(b_on)
        or a
        jr z,.n
        nextreg 0x54,PG_ART
        ld hl,2                                 ; the row of the art, pushed
        add hl,sp
        inc hl
        ld a,(hl)
        add a,high A_BAR
        ld h,a
        ld l,0
        ld a,176
        sub b
        ld c,b
        call .half
        ld l,a                                  ; the right end
        ld b,c
        call .half
.n:     pop bc
        pop de
        inc c
        inc d
        ld a,(v_box)
        or a
        ld a,d
        jr z,.z
        cp 7
        jr nz,.z
        ld d,9
.z:     cp 10
        jr nz,.r
        ret
.half:  push af
.d:     ld a,(hl)
        inc l
        or a
        jr z,.t
        ld (de),a
.t:     inc e
        djnz .d
        pop af
        ret

; ---- a box of the menu opens: V_BC = where the game puts it. Into the picture and into its ground
p_box:  ld a,(v_page)
        cp P_MENU
        ret nz
        ld hl,boxes
        ld b,1
        ld a,(v_bc)
        cp 0x58                                 ; the control mode's
        jr z,.b
        inc b
        ld hl,boxes + 5
.b:     ld a,b
        ld (v_box),a
        push hl
        ld a,18                                 ; its picture: one stream, or two
        ld b,PG_TMP
        jr z,.one
        inc a
        push af
        inc b
        inc a
        call stream
        pop af
        ld b,PG_TMP
.one:   call stream
        pop hl
        call frame
        ld a,PG_TMP
        ld (t_page),a
        ld hl,0x8000                            ; not-address: the page in slot 4
.r:     push de
        push hl
        call look
        call spot
        ld a,h
        xor 0x40
        ld d,a
        ld e,l
        ld a,(t_page)
        nextreg 0x54,a
        pop hl
        push bc
        ld a,(b_wide)
        ld c,a
        ld b,0
        push hl
        push de
        push bc
        ldir
        pop bc
        pop de
        pop hl
        ex (sp),hl                              ; L the row
        push hl
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,(v_dst)
        xor PG_L2A ^ PG_L2B
        add a,l
        nextreg 0x56,a
        pop hl
        ex (sp),hl
        ldir
        ld a,h
        cp 0xA0                                 ; not-address: slot 4's end
        jr nz,.s
        ld h,0x80                               ; not-address: slot 4
        ld a,(t_page)
        inc a
        ld (t_page),a
.s:     pop bc
        pop de
        inc c
        dec d
        jr nz,.r
        ret
; frame: a box at HL -> B its column, C its row, D its rows, B_WIDE its dots a row
frame:  ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld (b_wide),a
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)                               ; the first sixth of the ground it covers
        ret
boxes:  db 8,88,144,56,2
        db 12,104,128,80,3

; ---- the menu's lines are about to be printed again: a box and the bar away
p_menu: ld a,(v_page)
        cp P_MENU
        ret nz
        ld a,(v_box)
        or a
        jr z,.bar
        ld hl,boxes
        dec a
        jr z,.b
        ld hl,boxes + 5
.b:     call frame
        push bc
        push de
        ld b,3                                  ; the ground from its streams
.g:     push bc
        push af
        ld c,a
        ld a,(v_dst)
        xor PG_L2A ^ PG_L2B
        call sixth.of
        pop af
        inc a
        pop bc
        djnz .g
        pop de
        pop bc
.r:     push de                                 ; and from there to the picture
        push bc
        call look
        call spot
        ld a,h
        xor 0x40
        ld d,a
        ld e,l
        ld a,(b_wide)
        ld c,a
        ld b,0
        ldir
        pop bc
        pop de
        inc c
        dec d
        jr nz,.r
        xor a
        ld (v_box),a
.bar:   ld a,(v_bar)
        or a
        jr z,.m
        ld (b_wide),a
        ld hl,(v_barat)
        ld (b_at),hl
        xor a
        ld (v_bar),a
        ld (b_on),a
        call barrows
.m:     jp nomap

; ---- a race begins: the painted place at once, empty. The game comes by here after every fall too (it is the other player's turn, if there is one): the
; view stays as it was then until the next picture, as the game's own does
p_panel: ld a,(v_off)
        or a
        call nz,off
        ld hl,cells                             ; no number in the panel
        ld de,cells + 1
        ld bc,32 * 4 - 1
        ld (hl),0xFF
        ldir
        call panel
        ld a,(v_l2)
        or a
        jr nz,.keep
        call hlib_pace_open
    IFDEF MOVE
        ld a,(SITE_LOCAL_VAR_TURN)
        ld (v_turn),a
        ld hl,mv_empty
        call m21r
        ld a,1
    ELSE
        ld hl,roads                             ; no road yet
        ld de,ROAD
        ld bc,80 * 256
.r:     ld (hl),0x40
        inc hl
        inc hl
        ld (hl),0
        inc hl
        ld (hl),1
        dec hl
        dec hl
        dec hl
        add hl,de
        djnz .r
        xor a
        ld (n_note),a
        ld (n_text),a
        nextreg 0x54,PG_TAB
        ld a,0xFF
        ld (marklist),a
        ld a,(SITE_LOCAL_VAR_TURN)
        ld (v_turn),a
        ld a,1
        ld (v_quiet),a                          ; and no count
        call render
        xor a
        ld (v_quiet),a
        inc a
    ENDIF
        ld (v_flip),a
        jr .fresh
.keep:  ld a,1
.fresh: ld (v_fresh),a
        ret

; panel: the 48 patterns of the empty panel, and the sprites in their places
panel:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x54,PG_HUD
        ld hl,0x8000                            ; not-address: the page in slot 4
        ld d,48
.p:     ld bc,0x005B
        otir
        ld a,h
        cp 0xA0                                 ; not-address: slot 4's end
        jr nz,.q
        nextreg 0x54,PG_HUD + 1
        ld h,0x80                               ; not-address: slot 4
.q:     dec d
        jr nz,.p
        nextreg 0x54,GAME4
        ld b,0
; sprites: the 48 of the panel, B dots further left
sprites:
        ld e,b
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld d,0                                  ; the pattern
.s:     ld bc,0x0057
        ld a,d                                  ; x: 32 + 16 * column
        and 15
        swapnib
        add a,32
        ld l,a
        ld a,0
        adc a,a
        ld h,a
        ld a,l
        sub e
        ld l,a
        ld a,h
        sbc a,0
        ld h,a                                  ; carry: left of everything
        push af
        out (c),l
        ld a,d
        and 0x30
        add a,32
        out (c),a
        ld a,h
        and 1
        out (c),a
        pop af
        ld a,d
        jr c,.no
        or 0x80
.no:    out (c),a
        inc d
        ld a,d
        cp 48
        jr nz,.s
        ret

v_k:    db 0                                    ; steps the credits have risen
v_box:  db 0                                    ; the box that is open: 1 the control mode, 2 the keys
v_bar:  db 0                                    ; columns of the menu's bar, 0 none
v_barat: dw 0                                   ; row, column
b_on:   db 0
b_at:   dw 0
b_wide: db 0
t_page: db 0
map:    ds 32 * 24                              ; the cells on show, 0xFF none

    IFNDEF MOVE
; "Enhanced movement": with the line on, and on a core whose DMA has the second dimension (3.03), the three pages of the build with it take the places
; of this one's (enduro_racer_moved.asm); it goes on there. If not, all stays as it is. In the place of p_setup, once
mv_look: ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp 0x33
        jp c,p_setup
        nextreg 0x56,PG_MHOOK
        ld a,(MV_LINE + 0xA000)                 ; not-address: slot 1's place at slot 6
        or a
        jr nz,.on
        nextreg 0x56,GAME6
        jp p_setup
.on:    ld hl,(v_sp)
        ld (MV_SP + 0xA000),hl                  ; not-address: the page of the pictures in between, in slot 5
        ld a,(v_speed)
        ld (MV_SPEED + 0xA000),a                ; not-address: the page of the pictures in between, in slot 5
        di
        ld hl,0xC000                            ; not-address: the page in slot 6
        ld de,hooks_org
        ld bc,0x2000
        ldir
        jp hooks_org
    ENDIF

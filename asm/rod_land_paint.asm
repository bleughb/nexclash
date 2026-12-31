; Rod-Land, "Painted scenery": the painted hooks that take the place of asm/rod_land_hooks.asm's Layer 2 and dissolve parts, in the alternate ROM.

; ---- flowers and score marks: the item list, 16 x (address in the work map, code, count) -----------------------------------------
; They stand first in the list of sprites, under every figure, as the game draws its cells first.
; begin: a new list, on the page that is not on show, with them; newlist: with nothing
begin:  call newlist
; In a scene with a boss the game leaves the list alone (entries of the scene before stand in it): no kind of flower, nothing drawn.
items:  ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_SCN + 6
        ld a,(hl)
        inc a
        ret z
        jr items2
newlist:
        xor a
        ld (V_RSUM),a
        ld (W_N),a
        ld a,(W_LS)
        xor high (W_LISTA ^ W_LISTB)
        ld (W_L),a
        call keep
        ld hl,W_GEN
        inc (hl)
        jr nz,.g
        inc (hl)
.g:     ld a,(hl)
        inc hl
        cp (hl)
        jr nz,.g2                               ; never the number of the list on show
        dec hl
        inc (hl)
.g2:    ld hl,BASE_T
        ld (W_T),hl
        ret
items2: ld hl,SITE_LOCAL_DATA_ITEMS
        ld b,16
.i:     push bc
        ld c,(hl)                               ; the cell: 0x8420 + 16 x row + column
        inc hl
        inc hl
        ld a,(hl)                               ; 10 a flower, 22 to 32 a mark, 2 nothing
        inc hl
        inc hl
        push hl
        cp 10
        jr z,.flower
        sub 22
        jr c,.no
        cp 12
        jr nc,.no
        ld hl,T_MRK                             ; two apart, as the words are
        add hl,a
        ld a,O_MARKS * 16
        jr .put
.flower:
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_SCN + 6
        ld a,(hl)                               ; its kind x 6 bytes
        ld e,a
        add a,a
        add a,e
        add a,a
        ld hl,T_FLO
        add hl,a
        ld a,(SITE_LOCAL_DATA_FLOWER)           ; the drawing code of the phase
        cp low SITE_LOCAL_CODE_FLOWER1
        jr z,.ph
        inc hl
        inc hl
        cp low SITE_LOCAL_CODE_FLOWER2
        jr z,.ph
        inc hl
        inc hl
.ph:    ld a,O_FLOWER * 16
.put:   ld (W_A),a
        ld a,c
        sub 0x20                                ; not-address: the map's first byte in its page
        ld c,a
        and 0x0F
        swapnib
        push hl
        ld l,a
        ld h,0
        add hl,32
        ld (W_X),hl
        pop hl
        ld a,c
        and 0xF0
        add a,32
        ld (W_Y),a
        call tile
.no:    pop hl
        pop bc
        djnz .i
        ret

; ---- a scene is loaded: its picture first, from the pack ------------------------------------------------------------------------
; The game's own preparation then runs at 28 MHz; e_show waits at the scene's first change of screens till the original's time is over.
e_load: HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN V_FSPD
        call hlib_pace_open
        nextreg 0x50,PAINTPG
        call p_load
        nextreg 0x50,0xFF
        pop ix
        ld a,DELTA_O
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld hl,SITE_LOCAL_DATA_ITEMS             ; the two instructions this hook displaced
        ld (SITE_LOCAL_DATA_ITEM_NEXT),hl
        jp SITE_LOCAL_SCENE_LOAD + 6

; ---- the dissolve ---------------------------------------------------------------------------------------------------------------
; The game takes dots out of the screen on show, step by step. That screen is kept, filled and laid over sprites and Layer 2, its set dots
; see-through, its clear ones black: so the game's own code takes the painted picture's dots away. Then it gets back what the game made of it.
e_fade: push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        nextreg 0x50,PAINTPG
        ld a,(V_STATE)
        cp 3
        call z,p_fade
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        pop af
        call SITE_LOCAL_DISSOLVE_ENTRY
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        nextreg 0x50,PAINTPG
        xor a
        ld (V_PEND),a
        ld a,(V_STATE)
        cp 3
        call z,p_faded
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the pages -------------------------------------------------------------------------------------------------------------------
; Painted picture on Layer 2, the game's own text of its own screen over it (its paper see-through, its ink shaded by the copper), its girls and
; letters as sprites. The game's code runs on; what it draws itself lies behind the window of its screen that is left out.
; e_page stands where a page calls one of four routines: the place it was called from tells which page. Every register but F comes back.
PG_CLEAR  EQU 0                                 ; not-address: the routine: 0xF562 clears the page: first it, then the picture
PG_PRINT  EQU 1                                 ; not-address: 0xB168 prints: first the picture
PG_TYPE   EQU 2                                 ; not-address: 0xF435 types: first the picture
PG_GIRLS  EQU 3                                 ; not-address: 0xBC34 draws two girls: a picture if there is one, then their sprites
PG_BAR    EQU 4                                 ; not-address: the panel stays
PG_STORY  EQU 8                                 ; not-address: the picture's number is the story's
PG_FLAT   EQU 16                                ; not-address: text rows 15 to 20 hold a drawing: one shade
PG_DARK   EQU 32                                ; not-address: no picture, all black
PG_ONLY   EQU 64                                ; not-address: the picture alone, no routine
PG_KEEP   EQU 128                               ; not-address: nothing when that picture is on show
        MACRO PAGE_ROW site,picture,line,flags
        DW site + 3                             ; not-address: behind the CALL
        DB picture,line,flags
        ENDM
pages:  PAGE_ROW SITE_LOCAL_PAGE_TITLE,E_TITLE,72,PG_CLEAR                      ; not-address: first line of the game's screen on show
        PAGE_ROW e_first.call,E_TITLE,72,PG_PRINT + PG_ONLY                     ; not-address: the same
        PAGE_ROW SITE_LOCAL_PAGE_TITLE_TEXT,E_TITLE,72,PG_PRINT + PG_KEEP       ; not-address: the same, from the controls
        PAGE_ROW SITE_LOCAL_PAGE_CONTROLS,E_KEYS,72,PG_GIRLS + PG_KEEP          ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_KEYS,E_KEYS,72,PG_GIRLS + PG_KEEP              ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_RODS,E_RODS,152,PG_CLEAR                       ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_SHOES,E_SHOES,152,PG_CLEAR                     ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_FIGHT,E_FIGHT,136,PG_CLEAR                     ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_SCORES,E_BACK,0,PG_CLEAR
        PAGE_ROW SITE_LOCAL_PAGE_SCORES_GIRLS,255,0,PG_GIRLS                    ; not-address: the picture stays
        PAGE_ROW SITE_LOCAL_PAGE_STORY,E_STORY,112,PG_CLEAR + PG_STORY          ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_TAKEN,E_BACK,0,PG_TYPE
        PAGE_ROW SITE_LOCAL_PAGE_CREDITS,E_BACK,0,PG_PRINT + PG_FLAT
        PAGE_ROW SITE_LOCAL_PAGE_ENERGY,E_FAIRY,152,PG_CLEAR                    ; not-address: line
        PAGE_ROW SITE_LOCAL_PAGE_CLEAR_TEXT,E_BACK,0,PG_PRINT + PG_BAR
        PAGE_ROW SITE_LOCAL_PAGE_EXTRA_TEXT,E_BACK,0,PG_PRINT + PG_BAR
        PAGE_ROW SITE_LOCAL_PAGE_OVER,E_BACK,0,PG_PRINT + PG_BAR
        PAGE_ROW SITE_LOCAL_PAGE_OVER_END,255,0,PG_CLEAR + PG_DARK              ; not-address: none
        PAGE_ROW SITE_LOCAL_PAGE_NAME1,E_BACK,0,PG_GIRLS
        PAGE_ROW SITE_LOCAL_PAGE_NAME2,E_BACK,0,PG_GIRLS

e_page: push hl                                 ; its place takes the routine to go on with
        push af
        push bc
        push de
        push hl
        push ix
        ex af,af'
        push af
        ex af,af'
        ld hl,14                                ; not-address: what was pushed
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,pages
.f:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.is
.n:     add hl,4
        jr .f
.is:    inc hl
        ld a,(hl)                               ; picture
        inc hl
        ld b,(hl)                               ; line
        inc hl
        ld c,(hl)                               ; flags
        ld e,a
        ld hl,e_nop
        bit 6,c                                 ; PG_ONLY
        jr nz,.go
        ld a,c
        and 3
        ld hl,SITE_LOCAL_PAGE_PRINT
        dec a
        jr z,.go
        ld hl,SITE_LOCAL_PAGE_TYPE
        dec a
        jr z,.go
        push de
        push bc
        dec a
        jr z,.girls
        call SITE_LOCAL_PAGE_CLEAR
        jr .done
.girls: halt                                    ; what 0xBC34 does but for the two figures
        call SITE_LOCAL_PAGE_BANK_FIGURES
        ld a,130                                ; not-address: the value the game writes there
        ld (SITE_LOCAL_DATA_PAGE_PLOTTO),a
        call SITE_LOCAL_PAGE_BACK
.done:  pop bc
        pop de
        ld hl,e_nop
.go:    push de
        ex de,hl
        ld hl,14                                ; not-address: the place kept at the entry
        add hl,sp
        ld (hl),e
        inc hl
        ld (hl),d
        pop de
        HLIB_IFF_DI
        push af
        ld d,0
        jp po,.off
        inc d                                   ; interrupts are on: the music goes on while the card is read
.off:   HLIB_SPEED_IN V_SPD
        ld a,e
        inc a
        jr nz,.load
        bit 5,c                                 ; PG_DARK
        jr z,.stays
.load:  push bc
        nextreg 0x50,PAINTPG
        ld a,e
        call p_page
        pop bc
.stays: PAGES_IN
        call newlist
        ld a,c
        and 3
        cp PG_GIRLS
        jr nz,.no
        ld ix,SITE_LOCAL_DATA_PAGE_RECORD1
        call g24
        ld ix,SITE_LOCAL_DATA_PAGE_RECORD2
        call g24
.no:    call commit
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop af
        HLIB_IFF_EI
        ex af,af'
        pop af
        ex af,af'
        pop ix
        pop hl
        pop de
        pop bc
        pop af
e_nop:  ret

; the title is on show when the game starts: a turn of its loop comes here once
e_first: ld hl,(e_was)
        ld (SITE_LOCAL_PAGE_TITLE_LOOP),hl
        ld a,(e_was + 2)
        ld (SITE_LOCAL_PAGE_TITLE_LOOP + 2),a
.call:  call e_page
        jp SITE_LOCAL_PAGE_TITLE_LOOP
e_was:  call SITE_LOCAL_PAGE_TITLE_KEYS         ; the instruction this hook displaced

; a girl, a letter: the first three bytes of the record at IX, whatever stands in its fourth. IX lost
g24:    ld hl,fig24
        jr g16.a
g16:    ld hl,fig16
.a:     ld d,1
        ld e,(ix+2)
        push de
        ld d,(ix+1)
        ld e,(ix+0)
        push de
        ld ix,0
        add ix,sp
        call .go
        pop de
        pop de
        ret
.go:    jp (hl)

; the dissolve's entry, 0xB584: a page's picture goes with its text, when the page goes from its first line on; else only the text
e_dis:  push af
        push bc
        push de
        HLIB_IFF_DI
        push af
        ld d,0
        jp po,.off
        inc d
.off:   HLIB_SPEED_IN V_SPD
        nextreg 0x50,PAINTPG
        call p_pfade
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT V_SPD
        pop af
        HLIB_IFF_EI
        pop de
        pop bc
        pop af
        ld hl,120                               ; not-address: the instruction this hook displaced
        call SITE_LOCAL_DISSOLVE_ENTRY + 3
        push af
        push bc
        push de
        push hl
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        nextreg 0x50,PAINTPG
        ld a,(V_STATE)
        cp 4
        call nc,p_pfaded
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop af
        HLIB_IFF_EI
        pop hl
        pop de
        pop bc
        pop af
        ret
; a step's end: the lines below the part the game takes
e_row:  push af
        push bc
        push de
        push hl
        di                                      ; the step begins with EI
        HLIB_SPEED_IN V_SPD
        nextreg 0x50,PAINTPG
        ld a,(V_ROWS)
        or a
        call nz,p_rows
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_DISSOLVE_STEP

; a step of the curtain: the picture's window as the game darkens its columns. C and DE kept
e_curt: halt
        ex af,af'
        push af
        neg
        add a,17                                ; steps so far, this one with them
        add a,a
        add a,a
        add a,a
        nextreg 0x1C,1
        nextreg 0x18,a
        cpl
        nextreg 0x18,a
        nextreg 0x18,0
        nextreg 0x18,191
        pop af
        ex af,af'
        xor a                                   ; the two instructions this hook displaced
        ld b,c
        ret

; BOSS CLEAR!: both girls
e_both: HLIB_IFF_DI
        push af
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        call newlist
        ld a,(SITE_LOCAL_DATA_PLAYER1_ON)
        or a
        ld ix,SITE_LOCAL_PAGE_CLEAR_RECORD1
        call nz,g24
        ld a,(SITE_LOCAL_DATA_PLAYER2_ON)
        or a
        ld ix,SITE_LOCAL_PAGE_CLEAR_RECORD1 + 3
        call nz,g24
        call commit
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop af
        HLIB_IFF_EI
        jp SITE_LOCAL_PAGE_BANK_GAME
; the bonus page: IX = the rising letter; those before it stand where their last frame left them
e_rise: HLIB_IFF_DI
        push af
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        push ix
        call newlist
        ld b,38                                 ; not-address: the first letter's picture
        ld c,39                                 ; not-address: its column / 2
.l:     ld a,(SITE_LOCAL_DATA_PAGE_LETTERNO)
        cp b
        jr z,.last
        push bc
        ld h,1
        ld l,b
        push hl
        ld h,c
        ld l,88                                 ; not-address: line + 32 of a letter's last frame
        push hl
        ld ix,0
        add ix,sp
        call fig16
        pop hl
        pop hl
        pop bc
        inc b
        ld a,c
        add a,10
        ld c,a
        jr .l
.last:  pop ix
        call g16
        call commit
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop af
        HLIB_IFF_EI
        ret
; a frame of these two pages, interrupts off: the panel counts
e_count:
        call SITE_LOCAL_PAGE_PANEL_PRINT        ; the CALL this hook displaced
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        PAGES_IN
        nextreg 0x50,PAINTPG
        call p_panel
        PAGES_OUT
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        pop af
        ret

; the flash before a scene with a boss: the play area of the game's own screen on show
e_flash:
        di
        nextreg 0x43,0x20
        nextreg 0x1C,4
        nextreg 0x1A,0
        nextreg 0x1A,255
        nextreg 0x1A,0
        nextreg 0x1A,175
        nextreg 0x15,0x11                       ; the screen over sprites over Layer 2
        ld hl,0x5800                            ; not-address: the instruction this hook displaced
        ret
e_dark: nextreg 0x1C,4
        nextreg 0x1A,255
        nextreg 0x1A,0
        nextreg 0x1A,191
        nextreg 0x1A,0
        nextreg 0x15,0x01                       ; sprites over Layer 2 over the screen
        jp SITE_LOCAL_SCENE_LOAD                ; the instruction this hook displaced

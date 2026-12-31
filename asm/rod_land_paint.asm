; Rod-Land, "Painted scenery": the painted hooks that take the place of asm/rod_land_hooks.asm's Layer 2 and dissolve parts, in the alternate ROM.

; ---- flowers and score marks: the item list, 16 x (address in the work map, code, count) -----------------------------------------
; They stand first in the list of sprites, under every figure, as the game draws its cells first.
; begin: a new list, on the page that is not on show, with them
begin:  xor a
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
        ld hl,SITE_LOCAL_DATA_ITEMS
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

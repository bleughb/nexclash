; The Way of the Exploding Fist (48K) - the two fighters as ready-made hardware sprites over the game's own scenery.
; Facts and design: games/way_of_the_exploding_fist.md; places: docs/sites/way_of_the_exploding_fist.json.
; The game fills a window from the clean scenery, draws one or both fighters into it (SITE_LOCAL_FIG_DRAW) and copies it to
; the screen. The build leaves the draw out: the window reaches the screen as bare scenery, the fighter is a picture made at
; build time (16 x 16 tiles of 4-bit patterns in pages of the .nex, one set for each fighter).
; h_fig (both CALLs of the draw): the fighter's sprites listed in RAM, his tiles uploaded to the half of his patterns that is
;   not shown when his picture changed, then a wait until the time of the draw left out has passed (a table: picture, side
;   he looks to, dots of shift).
; h_copy (the three CALLs of the copier): the copy, then both fighters' sprites; the one the game draws last in front.
; hide_sprites (the screen's clearing): every sprite gone before the scene is.
; The game reads R (SITE_LOCAL_RANDOM_R): each hook leaves R as the original would.
; Memory: PAGE_A at MMU slot 1 for the whole game: hooks and state in 0x2000-0x2BFF, the ROM's own bytes above (the game
; reads ROM 0x3100-0x33FF and 0x3900-0x3AFF as tables, and the font). Slot 0: PG_TAB, then a page of tiles, only inside h_fig.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

VARS    EQU 0x2900              ; not-address: hook state (zero at start)
STK     EQU 0x2A00              ; not-address: the private stack's top
HLIB_V_PACE EQU VARS + 48       ; not-address: the pace window's 26 bytes
HLIB_PACE_NL EQU 312            ; not-address: lines a frame (48K timing)
        DEFINE HLIB_PACE_LEAN
PG_TAB  EQU 25                  ; not-address: Next page of the tables
NMAX    EQU 16                  ; not-address: sprites a fighter
LISTS   EQU 0x2700              ; not-address: the fighters' attributes (NMAX x 5 each), none shown at the start
PICS    EQU 59                  ; not-address: pictures of a fighter
C_FIG   EQU 16                  ; not-address: 1/16 lines of h_fig's part outside its window
C_COPY  EQU 16                  ; not-address: 1/16 lines of h_copy's part outside its window

; the table page at slot 0, by picture: T_TIME words (16 a picture: fighter, side, shift), T_R bytes (the same), T_DIR 8 bytes:
; list, tiles, a page for each fighter, the address in it (the engine's Art.tables())
T_TIME  EQU 0x0000              ; not-address: in PG_TAB
T_R     EQU 0x0800              ; not-address: in PG_TAB
T_DIR   EQU 0x0C00              ; not-address: in PG_TAB

V_R     EQU VARS + 0            ; R to set
V_LATCH EQU VARS + 1            ; the caller's speed
V_SP    EQU VARS + 2            ; word: the game's SP
V_K     EQU VARS + 4            ; the fighter: 0, 1
V_PIC   EQU VARS + 5            ; his picture
V_FLIP  EQU VARS + 6            ; 0, or 1: he looks to the left
V_BC    EQU VARS + 8            ; word: the draw's position in the window
V_X     EQU VARS + 10           ; word: his place across, as sprites count
V_Y     EQU VARS + 12           ; his place down
V_ATTR  EQU VARS + 13           ; palette and mirror
V_PAT   EQU VARS + 14           ; the next 4-bit pattern
V_LEFT  EQU VARS + 15           ; sprites of his not used
V_TIME  EQU VARS + 16           ; word: the draw's time
V_NOW   EQU VARS + 18           ; 2 bytes: picture + 1 in each fighter's shown half (0 = none)
V_HALF  EQU VARS + 20           ; 2 bytes: that half
V_DIR   EQU VARS + 22           ; word: his picture's entry in T_DIR

        ORG 0x2000
h_fig:  ld (V_SP),sp
        ld sp,STK
        ld a,r
        ld (V_R),a
        ld (V_BC),bc
        HLIB_SPEED_IN_ABC V_LATCH
        call hlib_pace_open
        nextreg 0x50,PG_TAB
        call plan
        call list
        call tiles
        nextreg 0x50,0xFF
neg_t:  ld hl,(V_TIME)
        ld a,(V_LATCH)
        call hlib_pace_wait
        HLIB_SPEED_OUT_A V_LATCH
        ld sp,(V_SP)
        ld a,(V_R)
neg_r:  ld r,a
        ret

; what to draw: fighter, picture, the draw's time and its R
plan:   ld a,(SITE_LOCAL_FIG_KIND)      ; 0 fighter 1, 1 fighter 2 (the game's own switch for the second one's cloth)
        and 1
        ld (V_K),a
        ld hl,SITE_LOCAL_FIG1_PICTURE
        ld de,SITE_LOCAL_FIG1_PLACE
        jr z,.k
        ld hl,SITE_LOCAL_FIG2_PICTURE
        ld de,SITE_LOCAL_FIG2_PLACE
.k:     ld c,(hl)
        ld a,c
        cp PICS
        jr c,.in
        ld c,0                          ; no such picture in the game
.in:    ld a,c
        ld (V_PIC),a
        ex de,hl
        ld a,(hl)
        inc hl
        ld b,(hl)
        add a,a
        ld l,a
        ld a,0
        adc a,0
        ld h,a
        ld (V_X),hl                     ; 2 dots a step
        ld a,b
        ld (V_Y),a
        ld a,(SITE_LOCAL_FIG_SIDE)
        and 1
        ld (V_FLIP),a
        ld b,a                          ; picture x 16 + fighter x 8 + side x 4 + shift
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        push hl                         ; picture x 8: its entry
        add hl,hl
        ld a,(V_K)
        add a,a
        add a,b
        add a,a
        add a,a
        ld b,a
        ld a,(V_BC + 1)
        and 3
        or b
        or l
        ld l,a
        ex de,hl
        ld hl,T_R
        add hl,de
        ld a,(hl)                       ; the draw's R, its rows' share still to come
        push af
        ld hl,T_TIME
        add hl,de
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,C_FIG
        or a
        sbc hl,de
        ld (V_TIME),hl
        pop af
        pop hl
        ld de,T_DIR
        add hl,de
        ld (V_DIR),hl
        ld e,(hl)
        inc hl
        ld d,(hl)                       ; his list: parts, their rows; the ground shadow's sprites; his
        ex de,hl
        ld e,a
        ld b,(hl)
        inc hl
.p:     ld a,(hl)                       ; the draw's own multiplication by the row: one more instruction a set bit
        inc hl
        inc a
        jr z,.gr
        dec a
        ld c,a
        ld a,(V_BC)
        add a,c
        jr .b
.gr:    ld a,(SITE_LOCAL_WIN_TOP)
        cpl
        add a,1 + 0xBE - 0x0C           ; not-address: the ground's row on the screen less the window's top
.b:     add a,a
        jr nc,.z
        inc e
.z:     jr nz,.b
        djnz .p
        ld a,(V_R)
        ld d,a
        add a,e
        and 0x7F
        ld e,a
        ld a,d
        and 0x80
        or e
        ld (V_R),a
        push hl
        ld a,(V_K)                      ; the half of his patterns to use: the other one, when his picture changed
        ld e,a
        ld d,0
        ld hl,V_NOW
        add hl,de
        ld a,(V_PIC)
        inc a
        cp (hl)
        ld hl,V_HALF
        add hl,de
        ld a,(hl)
        jr z,same
neg_h:  xor 1
        ld (hl),a
same:   and 1
        add a,e
        add a,e
        swapnib                         ; x 16
        ld (V_PAT),a
        pop hl
        ld a,(V_FLIP)
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        inc a
        swapnib
        or b
        ld (V_ATTR),a
        ret

; his attributes: HL = the list at its sprites
list:   ld a,(V_K)
        or a
        ld de,LISTS
        jr z,.d
        ld de,LISTS + NMAX * 5
.d:     ld a,NMAX
        ld (V_LEFT),a
        ld a,0xBE - 0x0C                ; not-address: the ground's row: his shadow there first, behind him
        call some
        ld a,(V_Y)
        call some
        ld a,(V_LEFT)
        or a
        ret z
        ld b,a
.e:     inc de
        inc de
        inc de
        ld a,0x40                       ; not shown
        ld (de),a
        inc de
        inc de
        djnz .e
        ret

; A = the row they hang on; HL = how many, then (dx, dx looking left, dy), 32 more than dots
some:   ld c,a
        ld a,(hl)
        inc hl
        or a
        ret z
        ld b,a
.s:     push bc
        ld a,(V_FLIP)
        or a
        ld a,(hl)
        inc hl
        jr z,.r
        ld a,(hl)
.r:     inc hl
        push hl
        ld hl,(V_X)
        add hl,a
        ld a,l
        ld (de),a
        ld b,h
        pop hl
        inc de
        ld a,(hl)
        inc hl
        add a,c
        ld (de),a
        inc de
        ld a,b
        and 1
        ld b,a
        ld a,(V_ATTR)
        or b
        ld (de),a
        inc de
        ld a,(V_PAT)
        inc a
        ld (V_PAT),a
        dec a
        srl a
        ld b,0x80
        jr nc,.n
        ld b,0xC0
.n:     or 0xC0
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        ld a,(V_LEFT)
        dec a
        ld (V_LEFT),a
        pop bc
        djnz .s
        ret

; his tiles, when the picture is not the one he shows
tiles:  ld a,(V_K)
        ld e,a
        ld d,0
        ld hl,V_NOW
        add hl,de
        ld a,(V_PIC)
        inc a
        cp (hl)
        ret z
        ld (hl),a
        ld hl,V_HALF
        add hl,de
        ld a,(hl)
        and 1
        add a,e
        add a,e
        add a,a                         ; 16 patterns of 128 bytes: 8 slots of 256 a half
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(V_DIR)
        inc hl
        inc hl                          ; tiles; a page for each fighter; the address in it
        ld b,(hl)
        inc hl
        ld c,e
        ld e,(hl)
        inc hl
        dec c
        jr nz,.one
        ld e,(hl)
.one:   inc hl
        ld a,e
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        nextreg 0x50,a
        ld a,b
.t:     ld bc,0x805B                    ; not-address: 128 bytes to the pattern port
        otir
        dec a
        jr nz,.t
        ret

; the copier, then the sprites
h_copy: call SITE_COPIER_ENTRY
        push af
        ld a,r
        ld (V_R),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC V_LATCH
        call hlib_debt_open
neg_s:  call show
        ld a,C_COPY
        call hlib_debt_close
        HLIB_SPEED_OUT_A V_LATCH
        ld a,(V_R)
        ld b,a
        sub 6                           ; the hook's own instructions
        xor b
        and 0x7F                        ; bit 7 stays
        xor b
        pop hl
        pop de
        pop bc
neg_rc: ld r,a
        pop af
        ret

; both lists to the sprites: the fighter the game draws last in front
show:   ld a,(SITE_LOCAL_DEPTH_FLAG)
        or a
        ld hl,LISTS + NMAX * 5
        ld de,LISTS
neg_d:  jr z,.o
        ex de,hl
.o:     xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,NMAX * 5 << 8 | 0x57      ; not-address: bytes, attribute port
        otir
        ex de,hl
        ld b,NMAX * 5
        otir
        ret

; the screen is about to be cleared: LD HL,0x5800 replaced
hide_sprites: ld a,r
        ld (V_R),a
        push bc
        push de
        HLIB_SPEED_IN_ABC V_LATCH
        ld hl,LISTS + 3
        ld de,5
        ld b,NMAX * 2
.h:     ld (hl),0x40
        add hl,de
        djnz .h
neg_hd: call show
        HLIB_SPEED_OUT_A V_LATCH
        ld a,(V_R)
        ld b,a
        sub 4                           ; the hook's own instructions
        xor b
        and 0x7F
        xor b
        pop de
        pop bc
        ld r,a
        ld hl,0x5800                    ; not-address: the attributes (the instruction left out)
        ret

        INCLUDE "lib/hlib_pace.asm"
code_end:
        ASSERT code_end <= LISTS
        ORG LISTS
        DUP NMAX * 2
        db 0,0,0,0x40,0
        EDUP
lists_end:

        ORG 0xD000                      ; not-address: the loader stub's setup origin, outside the game's memory
setup:  nextreg 0x43,0x20               ; sprite palette 0, one entry after the other
        nextreg 0x40,0x10
        ld hl,colours
        ld b,64                         ; 32 entries, two bytes each (9-bit colour)
neg_pal: ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz neg_pal
        nextreg 0x4B,0                  ; the see-through entry
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01               ; sprites over the screen, inside the clip window
        ret
colours: ds 64
setup_end:

        SAVEBIN "wotef_page.bin",0x2000,lists_end-0x2000
        SAVEBIN "wotef_setup.bin",0xD000,setup_end-0xD000   ; not-address: the setup origin

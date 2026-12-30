; Enduro Racer, "Painted scenery": every picture of the race in full colour on Layer 2, from the picture pack beside the patch
; (nexclash/enduro_racer_painted.py, games/enduro_racer.md). This page takes the place of enduro_racer_hooks.asm at 0x2000 when the line is on.
;
; The game goes on drawing its own black picture into its own buffer, untouched, and copies it to its own screen, all of it under Layer 2 and at
; 28 MHz. What it draws is noted on the way, and before the copy the same view is made again in the Layer 2 picture that is not on show:
;
;   h_road                          the road is worked out from the game's own lists, its two edges a row, and its marks on the ground are looked up
;   h_r29 h_r53 h_p29 h_p53 h_x53 h_scn   a plot: noted (picture, place, distance), then drawn by the game as always
;   h_glyph h_big                   a letter or a digit: into the panel, or noted for the view
;   h_show                          sky, ground, road, then every object from the farthest to the nearest, then the texts; the game's copy; the time the
;                                   original took for its plots and its copy is waited out; the interrupt routine shows the new picture
;   h_stage h_clear h_wipe          the first picture of a race, the end of it, and the screen pushed out to the left
;
; The panel is hardware sprites in front of Layer 2, with a palette of its own: the sky turns behind it.
; Slots 4 and 6 are the hooks' own while they work: the interrupt routine and its table are in slots 2, 3 and 5, the stack in 7.
; Without a pack (none, a bad one, the card's error) nothing is painted: the game shows its own picture.
        DEVICE ZXSPECTRUMNEXT
        DEFINE PAINTED
PG_READ EQU 16                                  ; not-address: 8K pages. The pack's reader, at slot 7: bank 8's lower page (INF1 nxb 8:1024)
PG_HOOK EQU 17                                  ; not-address: this page, at slot 1
PG_L2A  EQU 32                                  ; not-address: Layer 2, two pictures of six pages; what comes from the card lies here first
PG_L2B  EQU 38                                  ; not-address
PG_SKY  EQU 44                                  ; not-address: five skies of four pages (112 rows, the rest empty)
PG_TAB  EQU 64                                  ; not-address: the tables below
PG_HUD  EQU 65                                  ; not-address: the panel's 48 patterns; behind them the letters for the view
PG_GLY  EQU 67                                  ; not-address: the panel's letters and digits, 64 bytes each
PG_OBJ  EQU 68                                  ; not-address: the objects, to page 95 at most, the last of a Next with 1 MB
GAME4   EQU 4                                   ; not-address: the game's pages in slots 4, 6 and 7
GAME6   EQU 0
GAME7   EQU 1
; the tables' page, at slot 4
T_PAL   EQU 0x8000                              ; not-address: the five stages' 256 colours, 2 bytes each
T_SPR   EQU 0x8A00                              ; not-address: the panel's 256
T_IDX   EQU 0x8C00                              ; not-address: by an address' high byte: the last picture at or below its end
T_PIC   EQU 0x8E00                              ; not-address: a picture: address, bytes a row, rows, colour sets, its places (2), 0
T_LOC   EQU 0x9200                              ; not-address: a place: page, address at slot 4, 0
T_CNT   EQU 0x9700                              ; not-address: 3, 2, 1, GO: page, address, bytes a row, rows, x (2), y
marklist EQU 0x9800                             ; not-address: the marks on the ground, noted in play: row (+ 0x80: a dash), x; 0xFF the end
VIEWGLY EQU 0x9000                              ; not-address: the view's letters in PG_HUD + 1
; the colours of the ground (palette numbers)
C_ROAD  EQU 240                                 ; light, dark
C_KERB  EQU 242                                 ; light, dark, the outer edge
C_LEFT  EQU 245                                 ; light, dark
C_RIGHT EQU 247                                 ; light, dark
C_MARK  EQU 249                                 ; the marks; + 1 on the water in the last stage
C_PLATE EQU 224                                 ; the dark cell behind the letters of the lap table; the letters are 225 to 239
ICE     EQU 44                                  ; glyphs: 0 to 43 in gold, the same in ice, 88 the large digits, four cells each
BIG     EQU 88
HORIZON EQU 112                                 ; the first row of the ground
SKIES   EQU 5

PLOT_COST  EQU 45                               ; 14 T each: a plot's hook outside its clock, at the game's speed (measured: the check's pace lines)
ROAD_COST  EQU 20
SHOW_COST  EQU 43
GLYPH_COST EQU 14
ISR_COST   EQU 29
PAGE_COST  EQU 14
STEP_T     EQU (146640 + 26954) / 14 - 80       ; a step of the slide in the original, sixteenths of a line: T, and what the screen's memory makes it wait;
                                                ; less what the interrupts take longer here
START_T    EQU 8870                             ; what a page's start behind it and its longest sixths take (measured): the last step is shorter by that
MAXNOTE    EQU 40                               ; plots an update (measured: 27)
MAXTEXT    EQU 48                               ; letters over the view (32)
MARKS_T    EQU 250                              ; the game's marks: T that do not go by the list
COPY_T     EQU 67471 + 7400                     ; the game's copy in T, with what the screen's memory makes it wait (measured), and more for each row above 64
COPY_ROW   EQU 623
COPY_8     EQU 29
PLOT53     EQU SITE_PLOTTER_ENTRY
PLOT29     EQU SITE_LOCAL_PLOTTER_BYTES
COPIED     EQU SITE_LOCAL_PICTURE_COPY          ; DE for a picture that was turned
ROWS       EQU SITE_LOCAL_ROWS_TABLE
PL_SPEED   EQU SITE_LOCAL_VAR_PLAYER_SPEED
STAGE      EQU SITE_LOCAL_VAR_STAGE

        INCLUDE "lib/hlib_speed.asm"
        MACRO SPEED_IN                          ; A, F, B, C lost. v_busy first: the interrupt routine goes to the game's speed from here on
        ld a,1
        ld (v_busy),a
        HLIB_SPEED_IN_ABC v_speed
        ENDM
        MACRO SPEED_OUT                         ; A, F lost
        ld a,(v_speed)
        nextreg 0x07,a
        ENDM

        MMU 1,PG_HOOK
        ORG 0x2000
hooks_org:
; ---- a plot. In the game's registers: B rows, A bytes, DE picture, H x, carry x - 256, L row, IX its record
h_r29:  ld (s_hl),hl
        ld hl,PLOT29
        jr h_rider
h_r53:  ld (s_hl),hl
        ld hl,PLOT53
h_rider:
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        ld a,(iy+4)
        ld (s_dist),a
        ld a,iyl                                ; which of the six records: 0x80 + 15 n
        add a,5
        and 0x70
        ld l,a
        ld a,(iy+0)
        and 1
        inc a                                   ; 1 a rider, 2 a vehicle
        or l
        jr plot
h_p29:  ld (s_hl),hl
        ld hl,PLOT29
        jr h_player
h_p53:  ld (s_hl),hl
        ld hl,PLOT53
h_player:
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        xor a                                   ; 0 the player, and nothing is nearer: at distance 0, behind it what the game drew there before
        ld (s_dist),a
        jr plot
h_x53:  ld (s_hl),hl
        ld hl,PLOT53
        ld (s_ent),hl
        push af
        pop hl
        ld (s_af),hl
        xor a                                   ; the player's
        ld (s_dist),a
        ld a,3                                  ; 3 his dust
        jr plot
h_sdist:
        ld (v_sdist),a
        jp SITE_LOCAL_SCENERY_ENTRY
h_scn:  ld a,(ix+3)                             ; the instruction this stands in for; carry goes on
        ld (s_hl),hl
        ld (s_ent),iy
        push af
        pop hl
        ld (s_af),hl
        ld a,(v_sdist)
        ld (s_dist),a
        ld a,4                                  ; 4 scenery
plot:   ld (s_kind),a
        ld (s_de),de
        ld (s_bc),bc
        SPEED_IN
        call hlib_debt_open
        call begin
        call place
        push af
        call c,owe_none
        pop af
        call nc,owe
        call note
        ld hl,(s_af)
        push hl
        pop af
        ld bc,(s_bc)
        ld de,(s_de)
        ld hl,(s_ent)
        ld (.to + 1),hl
        ld hl,(s_hl)
.to:    call PLOT53
        push af
        push bc
        push de
        push hl
        ld a,PLOT_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        pop af
        ret

; note: the plot into the list
note:   ld a,(n_note)
        cp MAXNOTE
        ret nc
        ld d,a
        inc a
        ld (n_note),a
        ld e,NOTE
        mul d,e
        ld hl,notes
        add hl,de
        ld a,(s_dist)                           ; the farther first; at the same distance scenery is behind a figure
        cp 126
        jr c,.k
        ld a,126
.k:     add a,a
        add a,2                                 ; 0: drawn already
        ld c,a
        ld a,(s_kind)
        ld b,a
        cp 4
        jr nz,.nk
        inc c
.nk:    ld (hl),c
        inc hl
        ld de,(s_de)
        ld a,d
        cp high COPIED
        jr nz,.own
        ld e,(ix+3)                             ; a turned picture: where it really is
        ld d,(ix+4)
        set 7,b
.own:   ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(s_hl + 1)
        ld (hl),a
        inc hl
        ld a,(s_af)                             ; carry: x - 256
        rra
        sbc a,a
        ld (hl),a
        inc hl
        ld a,(s_hl)
        ld (hl),a
        inc hl
        ld a,(s_bc + 1)
        ld (hl),a
        ret

; begin: the first plot after a picture was shown empties the lists
begin:  ld a,(v_fresh)
        or a
        ret z
        xor a
        ld (v_fresh),a
        ld (n_note),a
        ld (n_text),a
        ret

        INCLUDE "enduro_racer_time.asm"

; ---- the picture is ready: CALL h_show stands for the CALL of the copier
h_show: push af
        push bc
        push de
        push hl
        push ix
        push iy
        SPEED_IN
        call hlib_pace_open
        call begin                              ; an update without a plot
        ld a,(v_on)
        or a
        call nz,render
        ld a,(SITE_LOCAL_VAR_TOP)               ; what the copy takes: the same for all, and more for each row above 64
        ld b,a
        ld a,(SITE_LOCAL_VAR_TOP + 1)
        cp b
        jr c,.t
        ld a,b
.t:     ld b,a
        ld a,64
        sub b
        ld hl,COPY_T & 0xFFFF
        ld c,COPY_T >> 16
        jr z,.u
        jr c,.u
        ld b,a
        add a,7
        rrca
        rrca
        rrca
        and 0x1F
        ld d,a
        ld e,COPY_8
        mul d,e
        add de,80
        add hl,de
        jr nc,.v
        inc c
.v:     ld de,COPY_ROW
.l:     add hl,de
        jr nc,.n
        inc c
.n:     djnz .l
.u:
        ex de,hl
        call owe_add
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        call SITE_COPIER_ENTRY
        push af
        push bc
        push de
        push hl
        call hlib_pace_tick
        call owed14
        push hl
        SPEED_OUT                               ; interrupts are on: the wait at the game's speed
        pop hl
        ld a,(v_speed)
        call hlib_pace_wait
        ld a,(v_on)
        ld (v_flip),a                           ; the next interrupt shows it
        SPEED_IN
        call hlib_debt_open
        ld hl,0
        ld (v_owed),hl
        xor a
        ld (v_owed + 2),a
        inc a
        ld (v_fresh),a
        ld a,(SITE_LOCAL_VAR_TURN)              ; the backdrop the game puts into its buffer now
        ld (v_turn),a
        ld a,(v_l2)
        or a
        call nz,refresh
        ld a,SHOW_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        pop af
        ret

; owed14: HL = v_owed / 14, a sixteenth of a line
owed14: ld hl,(v_owed)
        ld a,(v_owed + 2)
        ld e,a
        ld d,0                                  ; D the rest, E H L the number, the answer comes in from the right
        ld b,24
.l:     add hl,hl
        rl e
        rl d
        ld a,d
        sub 14
        jr c,.n
        ld d,a
        inc l
.n:     djnz .l
        ld a,e
        or a
        ret z
        ld hl,0xFFFF
        ret

; ---- the picture that is not on show
render: ld a,(v_flip)                           ; the one before was not shown yet (interrupts off for long)
        or a
        call nz,flip
        ld a,(v_show)
        xor PG_L2A ^ PG_L2B
        ld (v_dst),a
        ld a,(STAGE)
        cp SKIES
        jr c,.s
        ld a,SKIES - 1
.s:     ld (v_stage),a
        ld hl,v_palof
        cp (hl)
        jr z,.p
        ld (hl),a
        call palette
.p:     call sky
        call hlib_pace_tick
        call ground
        call marks
        call hlib_pace_tick
        call objects
        call digits
        call texts
        nextreg 0x54,GAME4
        nextreg 0x56,GAME6
        jp hlib_pace_tick

; palette: the stage's colours into the palette of Layer 2 that is not on show; the flip changes over
palette:
        nextreg 0x54,PG_TAB
        ld a,(v_stage)
        add a,a
        add a,high T_PAL
        ld h,a
        ld l,0
.at:    ld a,(v_43)
        and 0x04
        ld a,0x50                               ; the first is on show: write the second
        jr z,.w
        ld a,0x10
.w:     ld b,a
        ld a,(v_43)
        or b
        nextreg 0x43,a
        nextreg 0x40,0
        call pairs
        ld a,1
        ld (v_newpal),a
        ret
pairs:  ld b,0                                  ; 256 colours of two bytes at HL
.l:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .l
        ret

; flip: the new picture on show. In the interrupt routine, so in the frame's edge. AF, BC, HL lost
flip:   ld hl,v_flip                           ; bit 0 the picture, bit 1 the credits have risen
        ld a,(hl)
        ld (hl),0
        rra
        jr nc,.rise
        rra
        call c,.rise
        ld a,(v_dst)
        ld (v_show),a
        srl a
        nextreg 0x12,a
        ld hl,v_newpal
        ld a,(hl)
        or a
        jr z,.p
        ld (hl),0
        ld hl,v_43
        ld a,(hl)
        xor 0x04
        ld (hl),a
        nextreg 0x43,a
.p:     ld a,(v_l2)
        or a
        ret nz
        inc a
        ld (v_l2),a
        ld bc,0x123B
        ld a,2
        out (c),a
        ld a,(v_page)
        sub 1
        sbc a,a
        and 1                                   ; the panel's sprites: not over a page
        nextreg 0x15,a
        ret
.rise:  ld a,(v_rise)
        nextreg 0x17,a
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        ld a,(v_y1)
        nextreg 0x18,a
        nextreg 0x18,191
        ret

; ---- DMA. The program in dm: port A's address, how many, port B's address
; A transfer holds the processor, and a frame's interrupt that comes in one would be lost: none starts in the three lines around it
; (guard_a, guard_b: the first of them, setup)
dma_up: ld hl,dm_up                             ; both ports count up
        jr dma_set
dma_fix: ld hl,dm_fix                           ; port A stands still: a fill
dma_set: ld bc,DM_SET * 256 + 0x6B
        otir
        ld bc,0x243B                            ; the line's low byte for the guard: the interrupt routine puts the choice back
        ld a,0x1F
        out (c),a
        ret
dm_up:  db 0xC3,0x54,0x02,0x50,0x02,0x82
DM_SET  EQU $ - dm_up
dm_fix: db 0xC3,0x64,0x02,0x50,0x02,0x82

; ---- the sky: 112 rows, turned as the game turns its backdrop
sky:    call dma_up
        ld a,(v_turn)                           ; dot x shows x - turn
        neg
        ld (dm1 + 1),a                          ; from there to the end of the row, to the left edge
        ld (dm2 + 3),a                          ; and from the start as much as is left
        ld e,a
        ld d,0
        ld hl,256
        or a
        sbc hl,de
        ld (dm1 + 3),hl
        ld a,l
        ld (dm2 + 6),a
        ld a,e
        or a
        ld a,0
        jr nz,.two
        ld a,sk_next - sk_sec - 2                   ; no second part
.two:   ld (sk_sec + 1),a
        ld a,(v_stage)
        add a,a
        add a,a
        add a,PG_SKY
        ld d,a
        ld a,(v_dst)
        ld e,a
sk_page: ld a,d
        nextreg 0x54,a
        ld a,e
        nextreg 0x56,a
        push de
        ld a,0x80                               ; not-address: slot 4
        ld (dm1 + 2),a
        ld (dm2 + 2),a
        ld a,0xC0                               ; not-address: slot 6
        ld (dm1 + 7),a
        ld (dm2 + 7),a
        ld d,32
        ld a,(v_dst)
        add a,3
        cp e
        jr nz,sk_row
        ld d,HORIZON - 96
sk_row:   ld bc,0x253B
sk_g:     in a,(c)
guard_a: sub 246
        cp 3
        jr c,sk_g
        ld hl,dm1
        ld bc,10 * 256 + 0x6B
        otir
sk_sec:   jr $ + 2
        ld hl,dm2
        ld b,10
        otir
sk_next:  ld hl,dm1 + 2
        inc (hl)
        ld hl,dm2 + 2
        inc (hl)
        ld hl,dm1 + 7
        inc (hl)
        ld hl,dm2 + 7
        inc (hl)
        dec d
        jr nz,sk_row
        pop de
        inc d
        inc e
        ld a,(v_dst)
        add a,4
        cp e
        jr nz,sk_page
        ret
dm1:    db 0x7D
        dw 0,0
        db 0xAD
        dw 0
        db 0xCF,0x87
dm2:    db 0x7D
        dw 0,0
        db 0xAD
        dw 0
        db 0xCF,0x87

; ---- the ground and the road, 80 rows from their records
; roads: 80 records of 8 bytes: +0 bit 0 the dark band, bit 6 no road here, bit 7 (h_road's own) not known yet; +1 how wide the kerbs are;
; +2 where the left kerb begins, +4 the right one, signed words; +6 free
ROAD    EQU 8
ground: call dma_fix
        ld iy,roads
        ld a,(v_stage)
        cp SKIES - 1
        ld a,0
        jr nz,.k
        dec a                                   ; the beach: water's edge on the left, no kerb on the right
.k:     ld (g_beach),a
        ld a,(v_dst)
        add a,3
        ld (g_page),a
        nextreg 0x56,a
        ld a,0xD0                               ; not-address: row 112 at slot 6
        ld (g_d),a
g_row:  ld bc,0x253B
g_g:    in a,(c)
guard_b: sub 244                                ; a row with its kerbs takes up to three lines
        cp 5
        jr c,g_g
        ld a,(iy+0)
        and 1
        ld (g_band),a
        bit 6,(iy+0)
        jr z,.road
        ld l,(iy+2)                             ; the left ground, then the right
        ld h,(iy+3)
        call clamp
        ld (g_x4),hl
        ld (g_x1),hl
        jp .out
.road:  ld l,(iy+2)
        ld h,(iy+3)
        ld c,(iy+1)
        ld b,0
        push hl
        add hl,bc
        call clamp
        ld (g_x2),hl
        pop hl
        call clamp
        ld (g_x1),hl
        ld l,(iy+4)
        ld h,(iy+5)
        push hl
        add hl,bc
        call clamp
        ld (g_x4),hl
        pop hl
        call clamp
        ld bc,(g_x2)                            ; far away the two kerbs can meet
        or a
        sbc hl,bc
        add hl,bc
        jr nc,.ok
        ld h,b
        ld l,c
.ok:    ld (g_x3),hl
        ld a,(g_beach)
        or a
        jr z,.nb
        ld (g_x4),hl
.nb:    ld hl,(g_x1)                            ; the left kerb
        ld bc,(g_x2)
        call kerb
        ld bc,(g_x3)                            ; the tarmac
        ld de,(g_x2)
        ld a,low fills
        call seg
        ld hl,(g_x3)                            ; the right kerb
        ld bc,(g_x4)
        call kerb
        ld a,(iy+1)                             ; their outer dots, where they are more than a line
        cp 4
        jr c,.out
        ld a,(g_d)
        ld d,a
        ld a,(iy+3)
        or a
        jr nz,.nl
        ld e,(iy+2)
        ld a,C_KERB + 2
        ld (de),a
.nl:    ld a,(g_beach)
        or a
        jr nz,.out
        ld hl,(g_x4)
        ld a,h
        or a
        jr nz,.out                              ; it leaves the picture
        or l
        jr z,.out
        ld e,l
        dec e
        ld a,C_KERB + 2
        ld (de),a
.out:   ld de,0                                 ; the ground on the left and on the right
        ld bc,(g_x1)
        ld a,low fills + C_LEFT - C_ROAD
        call seg
        ld de,(g_x4)
        ld bc,256
        ld a,low fills + C_RIGHT - C_ROAD
        call seg
        ld bc,ROAD
        add iy,bc
        ld hl,g_d
        inc (hl)
        ld a,(hl)
        cp 0xE0                                 ; not-address: slot 6's end
        jp nz,g_row
        ld a,(g_page)
        inc a
        ld (g_page),a
        nextreg 0x56,a
        ld b,a
        ld a,0xC0                               ; not-address: slot 6
        ld (g_d),a
        ld a,(v_dst)
        add a,6
        cp b
        jp nz,g_row
        ret
; clamp: HL signed -> 0 to 256. AF lost
clamp:  bit 7,h
        jr nz,.z
        ld a,h
        or a
        ret z
        ld hl,256
        ret
.z:     ld hl,0
        ret
; seg: from x DE up to BC in the colour of the byte at fills' low byte A, + the band. AF, BC, DE, HL lost
seg:    ld hl,g_band
        add a,(hl)
        ld (dmf + 1),a
        ld h,b
        ld l,c
        or a
        sbc hl,de
        ret z
        ret c
        ld (dmf + 3),hl
        ld a,(g_d)
        ld d,a
        ld (dmf + 6),de
        ld hl,dmf
        ld bc,10 * 256 + 0x6B
        otir
        ret
; kerb: from x HL up to BC, 15 dots at most. AF, BC, DE, HL lost; D the row
kerb:   ld e,l
        ld a,(g_d)
        ld d,a
        ld a,c
        sub l
        ret z
        ld b,a
        ld a,(g_band)
        add a,C_KERB
.l:     ld (de),a
        inc e
        djnz .l
        ret
dmf:    db 0x7D
        dw fills,0
        db 0xAD
        dw 0
        db 0xCF,0x87

; ---- the marks on the ground, from marklist: a dot, or a dash of eight, wherever there is no kerb
marks:  ld a,(v_stage)
        cp 2                                    ; stages 3 and 5
        jr z,.go
        cp 4
        ret nz
.go:    nextreg 0x54,PG_TAB
        ld a,(v_dst)
        add a,3
        ld (.dst + 1),a
        ld bc,marklist
        ld a,0xFF
        ld (.pg + 1),a
.m:     ld a,(bc)                               ; bit 7 a dash; the row from 112
        cp 0xFF
        ret z
        ld l,a
        inc c                                   ; (two bytes a mark, from an even address)
        ld a,(bc)
        ld e,a                                  ; x
        inc bc
        ld a,l
        and 0x7F
        add a,HORIZON - 96
        ld h,a
        and 0x1F
        or 0xC0                                 ; not-address: slot 6
        ld d,a
        ld a,h
        swapnib
        rrca
        and 7
.dst:   add a,0
.pg:    cp 0
        jr z,.same
        ld (.pg + 1),a
        nextreg 0x56,a
.same:  bit 7,l
        jr nz,.dash
        ld h,1
        call .dots
        jr .m
.dash:  ld a,e
        cp 249
        jr nc,.edge
        add a,7                                 ; all of it on the left ground when its last dot is
        ld l,a
        ld h,d
        ld a,(hl)
        sub C_LEFT
        cp 2
        jr nc,.by
        ld l,e
        ld a,C_MARK + 1
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        jr .m
.edge:  ld a,e
        neg                                     ; what is left of the row
        ld h,a
        jr .each
.by:    ld h,8
.each:  call .dots
        jr .m
; .dots: H of them from DE. AF, HL, E lost
.dots:  ld a,(de)
        cp C_MARK                               ; marked already
        jr nc,.no
        sub C_KERB
        cp 3
        jr c,.no
        sub C_LEFT - C_KERB
        cp 2                                    ; carry: on the left ground
        ld a,C_MARK
        adc a,0
        ld (de),a
.no:    inc e
        dec h
        jr nz,.dots
        ret

; ---- the objects, the farthest first
objects:
        ld a,(n_note)
        or a
        ret z
        ld b,a                                  ; the keys apart
        ld hl,notes
        ld de,keys
.k:     ld a,(hl)
        ld (de),a
        inc de
        add hl,NOTE
        djnz .k
.next:  ld a,(n_note)                           ; the largest key, the first of equal ones
        ld b,a
        ld hl,keys
        xor a
        ld c,a
.f:     ld a,(hl)
        cp c
        jr c,.no
        jr z,.no
        ld c,a
        ld (.at + 1),hl
.no:    inc hl
        djnz .f
        ld a,c
        or a
        ret z
.at:    ld hl,0
        ld (hl),0
        ld de,keys
        or a
        sbc hl,de
        ld d,l
        ld e,NOTE
        mul d,e
        ld hl,notes + 1
        add hl,de
        ld de,o_kind
        ld bc,NOTE - 1
        ldir
        call object
        call hlib_pace_tick
        jr .next

; object: the note in o_*: its picture looked up, then blit
object: nextreg 0x54,PG_TAB
        ld de,(o_addr)
        ld h,high T_IDX
        ld l,d
        ld a,(hl)
        cp 0xFF
        ret z
        ld l,a                                  ; the last picture that begins in this page of memory or before
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_PIC
.seek:  ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or c
        ret z                                   ; before the first
        ex de,hl
        or a
        sbc hl,bc
        jr nc,.in                               ; HL = how far into it
        add hl,bc
        ex de,hl
        add hl,-10
        jr .seek
.in:    ex de,hl                                ; HL: its bytes a row, rows, sets, places; DE = how far into it
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ex de,hl
        ld d,0
        ld e,c
        ld a,-1
.d:     inc a                                   ; the rows the game left out at the top
        or a
        sbc hl,de
        jr nc,.d
        add hl,de
        ld d,a
        ld a,h
        or l
        jr nz,.un                               ; not at a row's start
        ld a,d
        cp b
        jr nc,.un                               ; behind it
        ld (b_skip),a
        ld a,c
        ld (b_w),a
        ; the set: the player 0, the others by their place in the game's list
        pop hl
        ld a,(o_kind)
        ld c,a
        and 0x0F
        jr z,.set0
        cp 3
        jr nc,.set0
        ld b,a
        ld a,c
        swapnib
        and 7                                   ; 0 to 5
        ld e,a
        ld a,(hl)
        cp 5
        jr nz,.veh
        ld a,e                                  ; a rider: 1 to 4
        and 3
        inc a
        jr .set
.veh:   cp 3
        jr nz,.set0
        ld a,e                                  ; a vehicle: 0 to 2
.v3:    sub 3
        jr nc,.v3
        add a,3
        jr .set
.set0:  xor a
.set:   inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        add a,a
        add a,a
        ex de,hl
        add hl,a
        ld a,(hl)
        ld (b_page),a
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (b_ptr),hl
        ld a,(o_row)                            ; from its real top to where the game's ends
        ld hl,b_skip
        sub (hl)
        ld (b_y),a
        sbc a,a
        ld (b_y + 1),a
        ld a,(o_rows)
        add a,(hl)
        ld (b_rows),a
        ld hl,(o_x)
        ld (b_x),hl
        ld a,(o_kind)
        and 0x80
        ld (b_mir),a
        jr blit
.un:    pop hl
        ret

; blit: b_page, b_ptr its first dot at slot 4, b_w bytes of 8 dots a row, b_x and b_y (signed) its left top, b_rows, b_mir turned.
; A row never goes over a page's end: the next one begins the next page.
blit:   ld a,(b_w)
        ld d,a
        ld e,8
        mul d,e
        ld (b_rb),de                            ; dots a row
        ; left and right
        ld hl,(b_x)
        bit 7,h
        jr nz,.left
        ld a,h
        or a
        ret nz
        ld a,l
        ld (b_dx),a
        ld hl,256
        ld b,0
        ld c,a
        or a
        sbc hl,bc                               ; the dots to the edge
        sbc hl,de
        add hl,de
        jr c,.n
        ex de,hl
.n:     ld de,0                                 ; none left out on the left
        jr .cols
.left:  ex de,hl                                ; HL = the row, DE = x
        add hl,de
        ret nc
        ld a,h
        or l
        ret z
        ld a,e
        neg
        ld e,a
        ld d,0
        xor a
        ld (b_dx),a
.cols:  ld a,(b_mir)                            ; HL = dots shown of a row, DE = left out before them
        or a
        jr z,.fw
        push hl
        ld hl,(b_rb)
        or a
        sbc hl,de
        dec hl
        ex de,hl
        pop hl
.fw:    ld (b_from),de
        ld a,l                                  ; the chain's rounds of 32, the first a part
        neg
        and 31
        add a,a
        ld (b_in),a
        ld de,31
        add hl,de
        ld a,l
        and 0xE0
        rlca
        rlca
        rlca
        ld l,a
        ld a,h
        rlca
        rlca
        rlca
        or l
        ld (b_loops),a
        ; top and bottom
        ld a,(b_rows)
        ld c,a
        ld hl,(b_y)
        bit 7,h
        jr z,.top
        ld a,l                                  ; rows above the picture
        neg
        ld b,a
        ld a,c
        sub b
        ret z
        ret c
        ld c,a
        push bc
.s:     call nextrow
        djnz .s
        pop bc
        ld l,0
.top:   ld a,l
        cp 192
        ret nc
        ld (b_dy),a
        add a,c
        jr c,.cut
        cp 193
        jr c,.all
.cut:   ld a,192
        sub l
        ld c,a
.all:   ld a,c
        ld (b_n),a
        ld a,(b_mir)
        or a
        ld hl,chain
        jr z,.ch
        ld hl,chainm
.ch:    ld a,(b_in)
        add hl,a
        ld (.jp + 1),hl
        ld a,0xFF
        ld (.dp + 1),a
.row:   ld a,(b_page)
        nextreg 0x54,a
        ld a,(b_dy)
        ld c,a
        and 0x1F
        or 0xC0                                 ; not-address: slot 6
        ld d,a
        ld a,c
        swapnib
        rrca
        and 7
        ld hl,v_dst
        add a,(hl)
.dp:    cp 0
        jr z,.same
        ld (.dp + 1),a
        nextreg 0x56,a
.same:  ld a,(b_dx)
        ld e,a
        ld hl,(b_ptr)
        ld bc,(b_from)
        add hl,bc
        ld a,(b_loops)
        ld ixl,a
        xor a
.jp:    call 0
        ld hl,b_dy
        inc (hl)
        ld hl,b_n
        dec (hl)
        ret z
        call nextrow
        jr .row
; nextrow: b_ptr and b_page to the next row. AF, DE, HL lost
nextrow: ld hl,(b_ptr)
        ld de,(b_rb)
        add hl,de
        ld (b_ptr),hl
        add hl,de
        dec hl
        ld a,h
        cp 0xA0                                 ; not-address: slot 4's end
        ret c
        ld hl,0x8000                            ; not-address: slot 4
        ld (b_ptr),hl
        ld hl,b_page
        inc (hl)
        ret
chain:
        DUP 32
        ldix
        EDUP
        dec ixl
        jr nz,chain
        ret
chainm:
        DUP 32
        lddx
        EDUP
        dec ixl
        jr nz,chainm
        ret

; ---- the start: 3, 2, 1, GO by what is left of the game's count
digits: ld a,(v_quiet)
        or a
        ret nz
        ld a,(SITE_LOCAL_VAR_COUNTDOWN)
        or a
        ret z
        cp 16
        ret nc
        cpl
        and 0x0C                                ; 15 to 12: 0, then 4, 8, and GO 12
        add a,a
        nextreg 0x54,PG_TAB
        ld hl,T_CNT
        add hl,a
        ld de,b_page
        ld bc,8                                 ; page, address, bytes a row, rows, x, y
        ldir
        xor a
        ld (b_mir),a
        ld (b_y + 1),a
        jp blit

; ---- the texts over the view
texts:  ld a,(n_text)
        or a
        ret z
        ld b,a
        ld hl,textlist
        nextreg 0x54,PG_HUD + 1
.t:     push bc
        ld c,(hl)                               ; column
        inc hl
        ld b,(hl)                               ; row
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld hl,v_dst
        ld l,(hl)
        call letter
        pop hl
        pop bc
        djnz .t
        ret
; letter: A its glyph (0xFF: a blank) at column C, row B, of the picture whose first page is L; PG_HUD + 1 at slot 4.
; v_plate not 0: on a dark cell, as the game writes over what is there. AF, BC, DE, HL lost; slot 6 changed
letter: ld d,a
        ld a,b
        and 0xE0
        swapnib
        rrca
        add a,l
        nextreg 0x56,a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,b
        and 0x1F
        or 0xC0                                 ; not-address: slot 6
        ld b,a
        ld a,(v_plate)
        or a
        jr z,.g
        push bc
        ld h,b
        ld l,c
        ld c,8
.p:     ld b,8
        push hl
.q:     ld (hl),C_PLATE
        inc l
        djnz .q
        pop hl
        inc h
        dec c
        jr nz,.p
        pop bc
.g:     ld a,d
        inc a
        ret z
        ld e,64
        mul d,e
        ld hl,VIEWGLY
        add hl,de
        ld d,b
        ld e,c
        ld b,8
.r:     push bc
        push de
        xor a
        DUP 8
        ldix
        EDUP
        pop de
        pop bc
        inc d
        djnz .r
        ret

; ---- a letter of the game's. CALL h_glyph stands for PUSH AF, PUSH BC, PUSH DE: A its code, B column, C row
h_glyph:
        ld (g_hl),hl
        pop hl
        push af
        push bc
        push de
        push hl
        push af
        push bc
        push de
        ld (v_de),de
        ld h,a
        ld a,(v_on)
        or a
        jr z,.out
        push hl
        push bc
        SPEED_IN
        call hlib_debt_open
        pop bc
        pop af
        call glyph
        ld a,GLYPH_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
.out:   pop de
        pop bc
        pop af
        ld hl,(g_hl)
        ret
glyph:  ld l,a
        ld a,(v_page)
        or a
        ld a,l
        ld hl,p_char
        jp nz,far
        sub 0x20
        ld e,a                                  ; its number: 0 to 9, A to Z, nine signs; 0xFF nothing
        ld a,0xFF
        jr c,.k
        bit 6,e
        jr nz,.k
        ld d,0
        ld hl,codes
        add hl,de
        ld a,(hl)
.k:     ld e,a
        ld a,c
        cp 40
        jr nc,.view
        ; the panel: where its numbers change, all else is in the picture
        and 7
        ret nz
        ld a,c
        cp 8
        jr z,.r1
        cp 24
        jr z,.r3
        cp 32
        jr z,.big
        ret
.r1:    ld a,b
        cp 5
        ret c
        cp 12
        jr c,.put                               ; the best score
        cp 25
        ret c
        inc e                                   ; the score, in the other colour
        jr z,.ice
        ld a,e
        add a,ICE
        ld e,a
.ice:   dec e
        jr .put
.r3:    ld a,b
        cp 25
        jr c,.big
        cp 28
        jr c,.put                               ; the speed
        ret
.big:   ld a,e                                  ; a large digit is only ever wiped with blanks here
        inc a
        ret nz
        ld a,b
        cp 7
        ret c
        cp 9
        jr c,.put
        cp 13
        ret c
        cp 17
        ret nc
.put:   ld a,e
        ld d,b
        ld b,c
        ld c,d
        srl b
        srl b
        srl b
        jp cell                                 ; A, C column, B row in cells
.view:  ld a,(v_l2)
        ld hl,v_flip
        or (hl)
        ret z
        push de
        ld l,c                                  ; into the picture being made, or, after the race, into the one on show
        ld h,(ROWS / 2) >> 8
        add hl,hl
        inc hl
        ld a,(hl)
        cp high SITE_BUFFER_BASE
        pop de
        jr c,.shown
        push bc
        push de
        call begin
        pop de
        pop bc
        ld a,(n_text)
        cp MAXTEXT
        ret nc
        ld l,a
        inc a
        ld (n_text),a
        ld a,l
        add a,a
        add a,l
        ld hl,textlist
        add hl,a
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),e
        ret
.shown: ld a,1
        ld (v_plate),a
        ld a,(v_dst)                            ; the last picture: the next interrupt may still have to show it
        ld l,a
        ld a,b
        ld b,c
        ld c,a
        ld a,e
        nextreg 0x54,PG_HUD + 1
        call letter
        nextreg 0x54,GAME4
        nextreg 0x56,GAME6
        xor a
        ld (v_plate),a
        ret

; ---- a large digit. CALL h_big, NOP stand for LD B,A / INC B / LD A,0xF1: A the digit, D column, E row
h_big:  push af
        push de
        push hl
        ld l,a
        ld a,(v_on)
        or a
        jr z,.out
        push de
        push hl
        SPEED_IN
        call hlib_debt_open
        pop hl
        pop de
        ld a,e
        cp 24
        jr nz,.done
        ld a,l
        cp 10
        jr nc,.done
        add a,a
        add a,a
        add a,BIG
        ld c,d
        ld b,3
        call .two
        inc b
        call .two
.done:  ld a,GLYPH_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
.out:   pop hl
        pop de
        pop af
        ld b,a
        inc b
        ld a,0xF1
        ret
.two:   call .one
        inc c
        call .one
        dec c
        ret
.one:   push bc
        push af
        call cell
        pop af
        pop bc
        inc a
        ret nz
        dec a                                   ; a blank: the next one too
        ret

; ---- refresh: the panel's digits as the game has them on its own screen, once an update: an old one cannot stay, whatever happened.
; A digit is known by two of its lines, one XOR the other. All lost but the index registers
refresh: ld hl,fields
.f:     ld a,(hl)                               ; its place in a third of the screen, cell row and column; 0 the end
        or a
        ret z
        ld e,a
        inc hl
        ld d,(hl)                               ; how many, bit 7 in ice, bit 6 large
        inc hl
        push hl
.c:     push de
        ld l,e
        bit 6,d
        jr nz,.large
        ld h,0x41                               ; not-address: line 1
        ld a,(hl)
        ld h,0x43                               ; not-address: line 3
        xor (hl)
        ld hl,thinof + 9
        call .find
        jr c,.next
        jr nz,.t
        bit 7,d
        jr z,.t
        add a,ICE
.t:     call .to
        call cell
        jr .next
.large: inc l
        ld h,0x47                               ; not-address: line 7, its right half
        ld a,(hl)
        add hl,31
        ld h,0x40                               ; not-address: line 8, its left half
        xor (hl)
        ld hl,largeof + 9
        call .find
        jr c,.next
        jr nz,.b
        add a,a
        add a,a
        add a,BIG
.b:     call .to
        call h_big.two
        inc b
        call h_big.two
.next:  pop de
        inc e
        bit 6,d
        jr z,.n
        inc e
.n:     dec d
        ld a,d
        and 0x0F
        jr nz,.c
        pop hl
        jr .f
; A in the table that ends at HL: Z, A the digit; NZ, A 0xFF: nothing there; carry: not a digit
.find:  ld bc,10
        cpdr
        jr nz,.un
        ld a,c
        cp a
        ret
.un:    cp 1
        ccf
        ret c
        dec a
        ret
.to:    ld b,a                                  ; the place E -> C its column, B its row
        ld a,e
        and 31
        ld c,a
        ld a,e
        swapnib
        rrca
        and 7
        ld e,a
        ld a,b
        ld b,e
        ret
fields: db 0x25,7,0x39,0x87,0x79,3,0x67,0x41,0x6D,0x42,0                        ; best score, score, speed, stage, time
thinof: db 0x5E,0x40,0x3B,0x30,0x90,0x01,0x41,0x78,0x81,0xFB
largeof: db 0x81,0x16,0x63,0x0B,0xA4,0x7B,0x67,0x62,0x61,0x7D

; cell: glyph A (0xFF: nothing) into the panel at column C, row B (cells): noted, and its half of a sprite's pattern made again. All lost
cell:   ld e,a
        ld a,b
        dec a                                   ; rows 1 to 4 are kept
        swapnib
        add a,a
        add a,c                                 ; 32 a row
        ld hl,cells
        add hl,a
        ld a,(hl)
        cp e
        ret z
        ld (hl),e
        res 0,l                                 ; the half's left cell (cells is on an even address)
        ld (.h + 1),hl
        ; the pattern: row / 2 * 16 + column / 2, bit 7 its lower half
        ld a,b
        srl a
        swapnib
        ld e,a
        ld a,c
        srl a
        add a,e
        ld e,a
        ld d,b
        srl d
        jr nc,.up
        set 7,a
.up:    ld bc,0x303B
        out (c),a
        ld d,a
        ld a,e                                  ; its base: 256 bytes a pattern, 32 a page
        swapnib
        rrca
        and 7
        add a,PG_HUD
        nextreg 0x54,a
        nextreg 0x56,PG_GLY
        ld a,e
        and 0x1F
        or 0x80                                 ; not-address: slot 4
        ld e,d
        ld d,a
        ld a,e
        and 0x80
        ld e,a                                  ; DE = the base
.h:     ld hl,0
        ld a,(hl)
        inc hl
        ld h,(hl)
        call .addr
        push bc
        ld a,h
        call .addr
        pop hl                                  ; HL = the left glyph, BC = the right one
        ld a,8
.row:   ld (.n + 1),a
        call .eight
        push hl
        ld h,b
        ld l,c
        call .eight
        ld b,h
        ld c,l
        pop hl
.n:     ld a,0
        dec a
        jr nz,.row
        nextreg 0x54,GAME4
        nextreg 0x56,GAME6
        ret
.eight: push bc
        ld bc,0x085B                            ; B the count: port 0x5B takes any high byte
.d:     ld a,(hl)
        or a
        jr nz,.o
        ld a,(de)
.o:     out (c),a
        inc hl
        inc e
        djnz .d
        pop bc
        ret
.addr:  ld bc,EMPTY                             ; A a glyph -> BC its 64 bytes at slot 6
        inc a
        ret z
        dec a
        push de
        ld d,a
        ld e,64
        mul d,e
        ld a,d
        or 0xC0                                 ; not-address: slot 6
        ld b,a
        ld c,e
        pop de
        ret

; ---- the road of this update: CALL h_road stands for the CALL of the marks, the last of it
h_road: ld a,(v_on)
        or a
        jp z,SITE_LOCAL_MARKS_ENTRY
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        SPEED_IN
        call hlib_debt_open
        call begin
        call road
        call find_marks
        ld a,ROAD_COST
        call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; road: the game's list, one distance a row, into roads
road:   ld hl,roads                             ; not known yet
        ld de,ROAD
        ld b,80
.c:     ld (hl),0x80
        add hl,de
        djnz .c
        xor a
        ld (r_got),a
        ld a,(SITE_LOCAL_ROAD_SCROLL)
        cpl
        ld (r_ph),a
        ld a,(SITE_LOCAL_ROAD_FIRST)
        cp 80
        jp nc,.ends
        ld (r_n),a
        ld ix,SITE_LOCAL_ROAD_LIST
        ld d,a
        ld e,ROAD
        mul d,e
        ld hl,roads
        add hl,de
        push hl
        pop iy
.dist:  ld a,(r_n)
        cp 80
        jp nc,.ends
        ld a,(ix+0)
        ld (r_d),a
        cp 0xFF
        jp z,.ends
        ld b,1                                  ; so many rows of it
.run:   ld a,(ix+1)
        inc ix
        ld hl,r_d
        cp (hl)
        jr nz,.len
        inc b
        ld a,b
        cp 80
        jr c,.run
.len:   ld a,b
        ld (r_l),a
        ld a,(hl)
        cp 0xFE
        jp z,.none
        call middle
        jp c,.none
        ld (r_c),hl
        ld a,(r_got)                            ; the first and the last distance, for what is above and below
        or a
        ld a,(r_d)
        jr nz,.dl
        ld (r_d1),a
        ld (r_got),a                            ; not 0: a distance is 1 or more where a road is first seen
.dl:    ld (r_dl),a
        call half
        push hl
        ld bc,(r_c)
        add hl,bc
        ld (r_r),hl
        pop de
        ld h,b
        ld l,c
        or a
        sbc hl,de
        ld (r_lx),hl
        ld a,(r_d)                              ; the kerb by the scale, the band by how far the player has come
        ld l,a
        ld h,high SITE_LOCAL_ROAD_SCALE
        ld a,(hl)
        srl a
        cp 0x70
        jr c,.w
        ld a,0x70
.w:     rrca
        rrca
        rrca
        and 0x0F
        inc a
        ld (r_k),a
        ld a,(r_d)
        ld hl,r_ph
        add a,(hl)
        cpl
        rrca
        rrca
        and 1
        ld (r_b),a
        ld hl,0
        ld (r_sl),hl
        ld (r_sr),hl
        ld a,(r_l)
        dec a
        jr z,.rows
        ld a,(ix+0)                             ; to the next distance's place, a row at a time
        cp 0xFF
        jr nz,.d2
        xor a
.d2:    ld (r_d2),a
        call middle
        jr c,.rows
        push hl
        ld a,(r_d2)
        call half
        ex de,hl
        pop hl
        push hl
        or a
        sbc hl,de
        ld bc,(r_lx)
        or a
        sbc hl,bc
        push de
        call step
        ld (r_sl),hl
        pop de
        pop hl
        add hl,de
        ld bc,(r_r)
        or a
        sbc hl,bc
        call step
        ld (r_sr),hl
.rows:  xor a
        ld (r_fl),a
        ld (r_fr),a
        ld a,(r_l)
        ld b,a
.row:   ld a,(r_b)
        ld (iy+0),a
        ld a,(r_k)
        ld (iy+1),a
        ld hl,(r_lx)
        ld (iy+2),l
        ld (iy+3),h
        ex de,hl
        ld hl,(r_sl)
        ld a,(r_fl)
        add a,l
        ld (r_fl),a                             ; the carry stays through all of this
        ld l,h
        ld h,0
        bit 7,l
        jr z,.p1
        dec h
.p1:    adc hl,de
        ld (r_lx),hl
        ld hl,(r_r)
        ld (iy+4),l
        ld (iy+5),h
        ex de,hl
        ld hl,(r_sr)
        ld a,(r_fr)
        add a,l
        ld (r_fr),a                             ; the carry stays through all of this
        ld l,h
        ld h,0
        bit 7,l
        jr z,.p2
        dec h
.p2:    adc hl,de
        ld (r_r),hl
        ld de,ROAD
        add iy,de
        ld a,(r_n)
        inc a
        ld (r_n),a
        cp 80
        jr nc,.ends
        djnz .row
        jp .dist
.none:  ld a,(r_l)                              ; rows with no road
        ld b,a
        ld de,ROAD
.nr:    add iy,de
        ld a,(r_n)
        inc a
        ld (r_n),a
        djnz .nr
        jp .dist
.ends:
; the rows the list leaves out. Between two: the nearer one's place. Above the first: as the road goes on, to nothing at the horizon, or only
; the ground when the first is near (a hill's top). Below the last: as the road comes on
        ld iy,roads                             ; the first
        ld b,80
        ld de,ROAD
.f:     bit 7,(iy+0)
        jr z,.first
        add iy,de
        djnz .f
        ld iy,roads                             ; none at all: ground
        ld b,80
.g:     ld (iy+0),0x40
        ld (iy+2),128
        ld (iy+3),0
        add iy,de
        djnz .g
        ret
.first: ld a,80
        sub b
        ld (r_n),a                              ; its row
        call above
        ; between: from the bottom up
        ld iy,roads + 79 * ROAD
        ld b,80
        ld c,0                                  ; rows below the last
.b:     bit 7,(iy+0)
        jr z,.last
        inc c
        ld de,-ROAD
        add iy,de
        djnz .b
.last:  ld a,c
        ld (r_l),a
        push iy
        jr .n
.m:     bit 7,(iy+0)
        jr z,.n
        push iy
        pop hl
        ld d,h
        ld e,l
        add hl,ROAD
        push bc
        ld bc,6
        ldir
        pop bc
.n:     ld de,-ROAD
        add iy,de
        djnz .m
        pop iy
; below the last (IY): what the four rows before it did, a fourth of it a row
below:  ld a,(r_l)
        or a
        ret z
        ld ixl,a
        ld l,(iy+2)                             ; not four rows of road: straight down
        ld h,(iy+3)
        cp 76
        jr nc,.str
        bit 6,(iy+0 - 4 * ROAD)
        jr z,.four
.str:   ld (r_lx),hl
        ld l,(iy+4)
        ld h,(iy+5)
        ld (r_r),hl
        ld hl,0
        ld (r_sl),hl
        ld (r_sr),hl
        jr .on
.four:  ld c,(iy+2 - 4 * ROAD)
        ld b,(iy+3 - 4 * ROAD)
        ld (r_lx),hl
        or a
        sbc hl,bc
        ld (r_sl),hl
        ld l,(iy+4)
        ld h,(iy+5)
        ld c,(iy+4 - 4 * ROAD)
        ld b,(iy+5 - 4 * ROAD)
        ld (r_r),hl
        or a
        sbc hl,bc
        ld (r_sr),hl
.on:    ld hl,(r_lx)                            ; in fourths
        add hl,hl
        add hl,hl
        ld (r_lx),hl
        ld hl,(r_r)
        add hl,hl
        add hl,hl
        ld (r_r),hl
        ld a,(iy+1)
        ld (r_k),a
        ld a,(r_dl)                             ; the bands go on, 16 rows each
        add a,a
        add a,a
        ld (r_d),a
.r:     ld de,ROAD
        add iy,de
        ld a,(r_d)
        dec a
        ld (r_d),a
        sra a
        sra a
        ld hl,r_ph
        add a,(hl)
        cpl
        rrca
        rrca
        and 1
        ld (iy+0),a
        ld a,(r_k)
        ld (iy+1),a
        ld hl,(r_lx)
        ld de,(r_sl)
        add hl,de
        ld (r_lx),hl
        sra h
        rr l
        sra h
        rr l
        ld (iy+2),l
        ld (iy+3),h
        ld hl,(r_r)
        ld de,(r_sr)
        add hl,de
        ld (r_r),hl
        sra h
        rr l
        sra h
        rr l
        ld (iy+4),l
        ld (iy+5),h
        dec ixl
        jr nz,.r
        ret
; above the first row (IY, r_n): its left kerb moves as between it and the next, and the road is five dots narrower a row
above:  ld a,(r_n)
        or a
        ret z
        ld b,a
        ld l,(iy+2)
        ld h,(iy+3)
        ld (r_lx),hl
        ex de,hl
        ld l,(iy+4)
        ld h,(iy+5)
        or a
        sbc hl,de
        ld (r_c),hl                             ; how wide
        ld a,(r_d1)
        cp 100
        jr nc,.far
        ld de,(r_lx)                            ; a hill's top: the ground behind it
        srl h
        rr l
        add hl,de
        ex de,hl
.g:     push bc
        ld bc,-ROAD
        add iy,bc
        pop bc
        ld a,b
        rrca
        rrca
        and 1
        or 0x40
        ld (iy+0),a
        ld (iy+2),e
        ld (iy+3),d
        djnz .g
        ret
.far:   ld hl,0                                 ; twice how far the middle moves a row
        bit 7,(iy+0 + ROAD)
        jr nz,.mid                              ; the row behind it is a gap
        ld l,(iy+2 + ROAD)
        ld h,(iy+3 + ROAD)
        ld e,(iy+4 + ROAD)
        ld d,(iy+5 + ROAD)
        add hl,de
        ld de,(r_lx)
        or a
        sbc hl,de
        ld e,(iy+4)
        ld d,(iy+5)
        or a
        sbc hl,de
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
.mid:   ld (r_sl),hl
        ld hl,(r_lx)                            ; twice the middle
        ld e,(iy+4)
        ld d,(iy+5)
        add hl,de
        ld (r_lx),hl
        ld a,(iy+0)
        ld (r_b),a
.u:     ld de,-ROAD
        add iy,de
        ld a,(r_b)
        ld (iy+0),a
        ld (iy+1),1
        ld hl,(r_c)
        add hl,-5
        bit 7,h
        jr z,.p
        ld hl,0
.p:     ld (r_c),hl
        ex de,hl
        ld hl,(r_lx)
        push bc
        ld bc,(r_sl)
        add hl,bc
        pop bc
        ld (r_lx),hl
        push hl
        or a
        sbc hl,de
        sra h
        rr l
        ld (iy+2),l
        ld (iy+3),h
        pop hl
        add hl,de
        sra h
        rr l
        ld (iy+4),l
        ld (iy+5),h
        djnz .u
        ret

; middle: the road's middle at distance A -> HL, signed. Carry: no road is seen there. AF, BC, DE lost
middle: ld e,a
        ld h,high SITE_LOCAL_ROAD_CURVE
        ld a,e
        or low SITE_LOCAL_ROAD_CURVE
        ld l,a
        ld a,(hl)
        cp 0xFF
        scf
        ret z
        ld l,a
        ld h,0
        ld a,(SITE_LOCAL_ROAD_OFFSET + 1)
        ld c,a
        ld b,0
        ld a,(SITE_LOCAL_ROAD_OFFSET)
        cp 0xC6
        jr nz,.sub
        add hl,bc
        jr .v
.sub:   or a
        sbc hl,bc
.v:     ld a,h                                  ; 384 and more: the other side
        or a
        jr z,.pos
        jp m,.pos
        ld a,l
        cp 0x80
        jr c,.pos
        dec h
        dec h
.pos:   ld a,h
        rlca
        and 1
        ld b,a                                  ; 1: to the left
        jr z,.abs
        ld a,l
        neg
        ld l,a
        ld a,0
        sbc a,h
        ld h,a
.abs:   ld a,(SITE_LOCAL_ROAD_SIDE)
        cp 0x28
        jr nz,.s
        ld a,b
        xor 1
        ld b,a
.s:     push bc
        ld d,high SITE_LOCAL_ROAD_SCALE
        ld a,(de)
        ld c,a                                  ; |v| * scale * 4 / 256
        ld d,l
        ld e,a
        mul d,e
        ld b,h
        ld h,d
        ld l,e
        ld a,b
        or a
        jr z,.lo
        ld d,b
        ld e,c
        mul d,e
        ld a,e
        add a,h
        ld h,a
.lo:    xor a                                   ; HL * 4, its upper two bytes
        add hl,hl
        rla
        add hl,hl
        rla
        ld l,h
        ld h,a
        pop bc
        ex de,hl
        ld hl,128
        ld a,b
        or a
        jr nz,.min
        add hl,de
        or a
        ret
.min:   or a
        sbc hl,de
        or a
        ret
; half: half of the road at distance A -> HL
half:   or low SITE_LOCAL_ROAD_HALF
        ld l,a
        ld h,high SITE_LOCAL_ROAD_HALF
        ld l,(hl)
        ld h,0
        ret
; step: HL / r_l in 256ths of a dot, rounded to the lower -> HL. AF, BC, DE lost
step:   bit 7,h
        push af
        jr z,.p
        ld a,l
        neg
        ld l,a
        ld a,0
        sbc a,h
        ld h,a
.p:     ld a,(r_l)                              ; HL:0 / C, 24 bits by 8
        ld c,a
        xor a
        ld e,a                                  ; the answer's low byte comes in here
        ld b,24
.l:     sla e
        adc hl,hl
        rla
        jr c,.s
        cp c
        jr c,.n
.s:     sub c
        inc e
.n:     djnz .l
        ld h,l                                  ; HL E: the answer's upper byte is 0 (a dot's 256ths fit in 16 bits)
        ld l,e
        pop af
        ret z
        ld a,h
        cpl
        ld h,a
        ld a,l
        cpl
        ld l,a
        ret

; find_marks: the game's marks on the ground (stages 3 and 5), in the place of its own routine: the same dots into its picture, the same
; variables behind it, the places into marklist, and the T it takes for them added to v_owed. A distance at a time from the nearest: how many
; go by its scale, each at a random place on a line around the road's middle. Stage 3: a dot on the road's inner half. Stage 5: a dot on the
; road left of that, a dash of eight left of the road
find_marks:
        ld de,58                                ; T of the routine left at once
        ld c,0
        ld a,(STAGE)
        cp 2
        ld hl,.low3
        ld ix,.mid3
        jr z,.go
        cp 4
        jp c,.end
        ld hl,.low5
        ld ix,.mid5
.go:    ld (.jl + 1),hl
        ld (.jm + 1),ix
        ld hl,(SITE_LOCAL_ROAD_OFFSET)          ; an instruction and its number
        ld (SITE_LOCAL_MARKS_OFFSET),hl
        ld a,(SITE_LOCAL_ROAD_SIDE)
        ld (SITE_LOCAL_MARKS_SIDE),a
        ld a,(PL_SPEED)                         ; where in the ROM the numbers come from: on with the player
        add a,a
        add a,a
        ld hl,(SITE_LOCAL_MARKS_SEED)
        add hl,a
        res 5,h
        ld (SITE_LOCAL_MARKS_SEED),hl
        ld (m_ptr),hl
        ld ix,SITE_LOCAL_ROAD_LIST
        ld a,(SITE_LOCAL_ROAD_FIRST)
        ld e,a
        nextreg 0x54,PG_TAB                     ; the game's page there is done with
        ld b,0
.last:  ld a,(ix+1)
        inc a
        jr z,.n
        inc b
        inc e
        inc ix
        jr .last
.n:     ld a,e
        ld (m_row),a
        ld a,b
        ld (m_left),a
        ld d,b                                  ; 60 T for each of the list
        ld e,60
        mul d,e
        add de,MARKS_T
        ld c,0
        call owe_add
        exx                                     ; there: HL the T of a distance, DE its row in the game's picture, BC the list
        push bc
        push de
        push hl
        ld bc,marklist
        exx
.dist:  ld a,(ix-1)
        sub (ix+0)                              ; how much nearer than the one behind it
        ld de,134
        jp z,.time
        ld c,(ix+0)
        ld l,c
        ld h,high SITE_LOCAL_ROAD_SCALE
        ld e,(hl)
        cp e                                    ; * 256 / the scale: the lower byte
        jr c,.q
.r:     sub e
        cp e
        jr nc,.r
.q:     ld b,8
.q1:    sla l
        add a,a                                 ; as in the game's division a bit that falls out here is lost
        cp e
        jr c,.q3
        sub e
        inc l
.q3:    djnz .q1
        ld a,l
        inc a
        srl a
        inc a
        ld (m_dots),a
        ld a,(m_row)
        add a,a
        ld hl,ROWS + HORIZON * 2
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (SITE_LOCAL_MARKS_ROW),de
        push de
        exx
        pop de
        ld a,b                                  ; the list is full: these over the last ones
        cp high marklist + 6
        jr c,.fit
        ld bc,marklist + 0x600
.fit:   exx
        ; the road there: its middle, and a quarter of it to both sides
        ld a,c
        or low SITE_LOCAL_ROAD_HALF
        ld l,a
        ld h,high SITE_LOCAL_ROAD_HALF
        ld a,(hl)
        ld (SITE_LOCAL_MARKS_HALF),a
        srl a
        ld b,a
        ld h,high SITE_LOCAL_ROAD_CURVE
        ld a,(hl)
        ld l,c
        ld h,high SITE_LOCAL_ROAD_SCALE
        ld l,(hl)
        ld de,1574
        cp 0xFF
        jr z,.none
        ld h,a
        ld de,(SITE_LOCAL_MARKS_OFFSET)         ; E: ADD or SUB, D the number
        ld a,e
        cp 0xC6
        ld a,h
        jr nz,.sub
        add a,d
        jr .sum
.sub:   sub d
.sum:   ld c,0
        jr nc,.pos
        bit 7,a
        ld de,1613
        jr z,.none
        neg
        inc c
.pos:   ld d,a
        ld e,l
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        bit 7,h
        ld de,1974
        jr nz,.none
        ld a,(SITE_LOCAL_MARKS_SIDE)            ; JR NZ or JR Z
        and 8
        rrca
        rrca
        rrca
        xor c
        ld a,h
        jr z,.right
        neg
.right: add a,0x80
        ld (SITE_LOCAL_MARKS_MIDDLE),a
        ld c,a
        ld de,0x00FF
        sub b
        jr c,.l
        ld d,a
.l:     add a,b
        add a,b
        jr c,.h
        ld e,a
.h:     exx
        ld hl,1998
        exx
        jr .dots
.none:  push de                                 ; no road is seen there: all dashes, or nothing
        exx
        pop hl
        exx
        ld a,(SITE_LOCAL_MARKS_MIDDLE)
        ld c,a
        ld a,(SITE_LOCAL_VAR_WAY)
        and a
        ld a,0xFF
        jr z,.w
        inc a
.w:     ld d,a
        ld e,a
.dots:  ld a,d
        ld (SITE_LOCAL_MARKS_LOW),a
        ld a,e
        ld (SITE_LOCAL_MARKS_HIGH),a
        sub d                                   ; stage 5: up to here a dash
        srl a
        neg
        add a,d
        ld iyl,a
        ld a,(m_dots)
        ld b,a
        ld hl,(m_ptr)
.dot:   inc hl
        res 5,h
        ld a,(hl)
        xor l
        add a,c
        cp d
.jl:    jp c,.low3
        cp e
.jm:    jp c,.mid3
.nx:    djnz .dot
.done:  ld (m_ptr),hl
        ld a,(m_dots)
        ld d,a
        ld e,109
        mul d,e
        push de
        exx
        pop de
        add hl,de
        push hl
        exx
        pop de
.time:  ld c,0
        call owe_add
        dec ix
        ld hl,m_row
        dec (hl)
        ld hl,m_left
        dec (hl)
        jp nz,.dist
        ld hl,(m_ptr)
        ld (SITE_LOCAL_MARKS_RANDOM),hl
        exx
        ld a,0xFF
        ld (bc),a
        pop hl
        pop de
        pop bc
        exx
        nextreg 0x54,GAME4
        ret
.end    EQU owe_add
.low3:  exx
        add hl,12
        exx
        djnz .dot
        jp .done
.mid5:  exx
        add hl,31
        exx
        djnz .dot
        jp .done
.low5:  ld iyh,a
        ld a,iyl
        cp iyh
        ld a,iyh
        jr nc,.dash
        exx
        add hl,171
        jr .plot
.mid3:  exx
        add hl,121
.plot:  push hl
        ld l,a
        and 7                                   ; the game's table: nothing at the first dot of a byte, the others one to the left
        jr z,.none8
        dec l
        ld a,(m_row)
        ld (bc),a
        inc c
        ld a,l
        ld (bc),a
        inc bc
        and 7
        push de
        ld de,dotbits
        or e
        ld e,a
        ld a,(de)
        pop de
        ld h,a
        ld a,l
        rrca
        rrca
        rrca
        and 31
        or e
        ld l,a
        ld a,h
        ld h,d
        or (hl)
        ld (hl),a
.none8: pop hl
        exx
        dec b
        jp nz,.dot
        jp .done
.dash:  exx
        push hl
        ld l,a
        ld a,(m_row)
        or 0x80
        ld (bc),a
        inc c
        ld a,l
        ld (bc),a
        inc bc
        and 7
        push de
        ld de,dashbits
        or e
        ld e,a
        ld a,(de)
        ld h,a
        ld a,e
        add a,8
        ld e,a
        ld a,(de)
        ld iyh,a
        pop de
        ld a,l
        rrca
        rrca
        rrca
        and 31
        or e
        ld l,a
        ld a,h
        ld h,d
        ld (hl),a                               ; over what is there, two bytes; behind the last column as the game does it
        inc l
        cpl
        ld (hl),a
        pop hl
        add hl,185
        ld a,iyh
        add hl,a
        exx
        dec b
        jp nz,.dot
        jp .done

; ---- the other places
        INCLUDE "enduro_racer_keys.asm"

h_stage:                                        ; a stage is set up: what was noted is never shown, and no debt from before
        push hl
        push af
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
        ld (v_owed),hl
        xor a
        ld (v_owed + 2),a
        inc a
        ld (v_fresh),a
        ld a,(SITE_LOCAL_VAR_TURN)
        ld (v_turn),a
        pop af
        pop hl
        jp SITE_LOCAL_STAGE_ENTRY

; a race begins: CALL h_panel stands for LD HL,0x4000 before the panel is printed
h_panel: push af
        push bc
        push de
        push ix
        push iy
        ld a,(v_on)
        or a
        jr z,.out
        SPEED_IN
        ld hl,p_panel
        call far
        SPEED_OUT
        xor a
        ld (v_busy),a
        ld (HLIB_V_PACE + 10),a                 ; the clock's window was only for its sake
.out:   pop iy
        pop ix
        pop de
        pop bc
        pop af
        ld hl,0x4000                            ; not-address: the instruction this stands in for
        ret

; far: CALL HL in the reader's page (enduro_racer_pages.asm) at slot 7, on the hooks' own stack. A, BC, DE are handed over
far:    ld (v_sp),sp
        ld sp,stack
        nextreg 0x57,PG_READ
        call .go
        nextreg 0x54,GAME4
        nextreg 0x56,GAME6
        nextreg 0x57,GAME7
        ld sp,(v_sp)
        ret
.go:    jp (hl)

h_clear:                                        ; the screen is about to be pushed out to the left
        push bc
        push de
        push hl
        SPEED_IN
        ld hl,6                                 ; the way back tells what comes next
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,p_clear
        call far
        SPEED_OUT
        xor a
        ld (v_busy),a
        ld (v_flip),a
        pop hl
        pop de
        pop bc
        xor a                                   ; the instructions this stands in for
        out (0xFE),a
        jp SITE_LOCAL_CLEAR_GO

; a step of it: CALL h_wipe, NOP stand for LD IX,0xFE00
h_wipe: ld ix,ROWS
        push af
        ld a,(v_on)
        or a
        jr z,.out
        push bc
        push de
        push hl
        ld hl,p_wipe
        call slide
        pop hl
        pop de
        pop bc
.out:   pop af
        ret
; and its end: JP h_next stands for DEC A, JR NZ
h_next: dec a
        jp nz,SITE_LOCAL_WIPE_LOOP
        push af
        ld a,(v_on)
        or a
        jr z,h_wipe.out
        push bc
        push de
        push hl
        ld a,(v_next)
        or a
        ld hl,START_T
        call nz,hlib_debt_add
        call stepped
        SPEED_IN
        ld hl,p_start
        call far
        SPEED_OUT
        xor a
        ld (v_busy),a
        pop hl
        pop de
        pop bc
        jr h_wipe.out
; slide: FAR HL, then the game's own part of the step at 28 MHz too. The time the original takes for it is waited out at the next one, so a page can
; be unpacked in between
slide:  push hl
        call stepped
        SPEED_IN
        ld a,1
        ld (v_win),a
        call hlib_pace_open
        pop hl
        call far
        jp hlib_pace_tick
stepped: ld a,(v_win)
        or a
        ret z
        xor a
        ld (v_win),a
        call hlib_pace_tick
        SPEED_OUT
        ld hl,STEP_T
        ld a,(v_speed)
        call hlib_pace_wait
        xor a
        ld (v_busy),a
        ret
debts:  call hlib_debt_close
        SPEED_OUT
        xor a
        ld (v_busy),a
        ret

; ---- the pages outside the race (enduro_racer_pages.asm)
; pages: FAR HL when one is on show. BC and DE are handed over in V_BC, V_DE; all registers kept but HL
page:   push af
        push bc
        push de
        ld a,(v_page)
        or a
        jr z,.out
        ld (v_bc),bc
        ld (v_de),de
        push hl
        SPEED_IN
        call hlib_debt_open
        pop hl
        call far
        ld a,PAGE_COST
        call debts
.out:   pop de
        pop bc
        pop af
        ret
h_menu: ld hl,p_menu                            ; CALL h_menu stands for LD HL,0x5880: all lines are printed again
        call page
        ld hl,0x5880                            ; not-address: the instruction this stands in for
        ret
h_box:  push hl                                 ; for CALL 83C5: a box
        ld hl,p_box
        call page
        pop hl
        jp SITE_LOCAL_BOX_ENTRY
h_bar:  push hl                                 ; for CALL 865E: the bar behind a line
        ld hl,p_bar
        call page
        pop hl
        jp SITE_LOCAL_BAR_ENTRY
h_unbar: push hl                                ; for CALL 8658: away with it
        push de
        push bc
        ld bc,(SITE_LOCAL_BAR_PLACE)
        ld de,(SITE_LOCAL_BAR_SIZE)
        ld hl,p_unbar
        call page
        pop bc
        pop de
        pop hl
        jp SITE_LOCAL_BAR_AWAY
h_rise: call SITE_LOCAL_RISE_ENTRY              ; for CALL 84B2: the credits, a dot up
        push hl
        ld hl,p_rise
        call page
        pop hl
        ret

; off: Layer 2 and the panel's sprites off. AF, BC lost
off:    ld bc,0x123B
        xor a
        ld (v_off),a
        ld (v_l2),a
        ld (v_y1),a
        out (c),a
        nextreg 0x15,a
        nextreg 0x16,a
        nextreg 0x17,a
        nextreg 0x1C,1
        nextreg 0x18,a
        nextreg 0x18,255
        nextreg 0x18,a
        nextreg 0x18,191
        ret

        DEFINE IRQ_OWN_STACK
IRQ_SP  EQU regblock + 96                       ; the start-up code's bytes are free by now
h_irq:  ld (i_sp),sp                            ; JP h_irq stands for LD HL,(the stack)
        ld sp,IRQ_SP
        call .do
        ld sp,(i_sp)
        jp SITE_LOCAL_IRQ_IN + 3
.do:    ld a,(v_off)
        or a
        jr z,.on
        dec a
        ld (v_off),a
        call z,off
.on:    ld a,(v_flip)
        or a
        call nz,flip
        INCLUDE "enduro_racer_irq.asm"

HLIB_PACE_NL EQU 312
HLIB_V_PACE  EQU v_pace
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_pace.asm"

codes:  db 0xFF,41,40,0xFF,0xFF,0xFF,0xFF,39,0xFF,0xFF,0xFF,0xFF,37,43,36,0xFF  ; space ! " ' , - .
        db 0,1,2,3,4,5,6,7,8,9,38,0xFF,0xFF,0xFF,0xFF,42                        ; 0 to 9 : ?
        db 44,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24                      ; the game has its per cent sign at @
        db 25,26,27,28,29,30,31,32,33,34,35,0xFF,0xFF,0xFF,0xFF,0xFF
        ALIGN 32
dotbits: db 0x80,0x40,0x20,0x10,0x08,0x04,0x02,0x01
dashbits: db 0xFF,0x7F,0x3F,0x1F,0x0F,0x07,0x03,0x01
        db 12,27,52,77,102,127,152,177          ; T of the game's shift, by the dot in the byte
fills:  db C_ROAD,C_ROAD + 1,0,0,0,C_LEFT,C_LEFT + 1,C_RIGHT,C_RIGHT + 1
        ALIGN 2
cells:  ds 32 * 4,0xFF                          ; the panel's glyphs, its rows 1 to 4
EMPTY:  ds 64
hooks_end:

; ---- variables: zeros in the build, but for v_fresh and v_palof
v_fresh: db 1                                   ; the lists are of the picture on show
v_palof: db 0xFF                                ; the stage whose colours are in
v_ready: db 0
v_on:    db 0                                   ; the pictures are in memory
v_busy:  db 0                                   ; a hook is at work: its speed is not the game's
v_speed: db 0
i_sel:   db 0
i_speed: db 0
i_busy:  db 0
v_owed:  ds 3                                   ; T the original takes for its plots and its copy, of this update
v_sdist: db 0
v_tmp:   db 0
v_pace:  ds 26
v_dst:   db PG_L2A                              ; the first page of the picture being made
v_show:  db PG_L2A                              ; and of the one on show
v_flip:  db 0                                   ; 1: the next interrupt shows it
v_newpal: db 0                                  ; with the other palette
v_43:    db 0
v_l2:    db 0                                   ; Layer 2 is on
v_stage: db 0
v_turn:  db 0
v_plate: db 0
v_quiet: db 0
v_wipe:  db 0
v_off:   db 0                                   ; frames until the picture that was pushed out goes off
v_sp:    dw 0
v_art:   db 0                                   ; the pages outside the race are in memory
v_page:  db 0                                   ; the one on show: 1 the credits, 2 the menu, 3 the names; 0 none, or a race
v_next:  db 0                                   ; the one that comes behind the slide
v_jobs:  db 0                                   ; sixths of it that are not unpacked yet
v_win:   db 0                                   ; the clock runs for a step of the slide
v_y1:    db 0                                   ; the first row of Layer 2 on show
v_rise:  db 0                                   ; and which row of the picture is at the top
v_bc:    dw 0
v_de:    dw 0
g_hl:    dw 0
g_d:     db 0
g_page:  db 0
g_band:  db 0
g_beach: db 0
g_x1:    dw 0
g_x2:    dw 0
g_x3:    dw 0
g_x4:    dw 0
r_ph:    db 0
r_n:     db 0
r_d:     db 0
r_d2:    db 0
r_d1:    db 0
r_dl:    db 0
r_got:   db 0
r_l:     db 0
r_k:     db 0
r_b:     db 0
r_fl:    db 0
r_fr:    db 0
r_c:     dw 0
r_r:     dw 0
r_lx:    dw 0
r_sl:    dw 0
r_sr:    dw 0
m_ptr:   dw 0
m_row:   db 0
m_left:  db 0
m_dots:  db 0
s_kind:  db 0
s_dist:  db 0
s_ent:   dw 0
s_af:    dw 0
s_hl:    dw 0
s_bc:    dw 0
s_de:    dw 0
f_col:   db 0
f_w:     db 0
f_row:   db 0
f_rows:  db 0
o_kind:  db 0
o_addr:  dw 0
o_x:     dw 0
o_row:   db 0
o_rows:  db 0
b_page:  db 0
b_ptr:   dw 0
b_w:     db 0
b_rows:  db 0
b_x:     dw 0
b_y:     dw 0
b_mir:   db 0
b_skip:  db 0
b_rb:    dw 0
b_from:  dw 0
b_dx:    db 0
b_in:    db 0
b_loops: db 0
b_dy:    db 0
b_n:     db 0
NOTE    EQU 8                                   ; key, kind, address (2), x (2), row, rows
n_note:  db 0
n_text:  db 0
keys:    ds MAXNOTE
notes:   ds MAXNOTE * NOTE
textlist: ds MAXTEXT * 3
roads:   ds 80 * ROAD
         ds 64
stack:
regblock: ds 96                                 ; the start-up code's
page_end:
        ASSERT page_end <= 0x4000               ; not-address: one page
        DISPLAY "painted hooks' page ends at ",/H,page_end

        INCLUDE "enduro_racer_pack.asm"         ; and enduro_racer_pages.asm in it

        MMU 1,PG_HOOK
        SAVEBIN "enduro_racer_painted.bin",hooks_org,page_end - hooks_org
        MMU 7,PG_READ
        SAVEBIN "enduro_racer_pack.bin",0xE000,pack_end - 0xE000        ; not-address: the reader's page at slot 7
        SAVEBIN "enduro_racer_way.bin",PACKRUN,3

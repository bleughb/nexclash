; Avenger (Gremlin 1986, 48K) - ninja, beasts, bursts, smoke, stars and the things that lie about as hardware sprites
; (games/avenger.md).
; Every game address is a SITE_* name (docs/sites/avenger.json); hardware values are HW_* names.
; The game composes each figure into tiles of its own, puts them into the map and copies the map's window to the screen. The
; composer still runs, in its own time. The figures come as sprites:
; - e_pic (the composer's three CALLs of 0xADF8): notes the record and its picture;
; - e_copy (the CALL of the view copy): the patterns of new pictures; the map without the figures' tiles, from the bytes the
;   composer keeps for that; then, while the beam is below the window, sprites and the game's own copy at 28 MHz;
; - e_post (after it): the figures' tiles into the map again, and the original's time waited out;
; - e_close, e_shut, e_open: the sprites' clip window follows the picture as it closes and opens at a change of level;
; - e_text: a text over the window is cut out of the figures it covers;
; - e_turn, e_run: the last scene: the inks of the whole screen run round, the figures' with them;
; - e_wipe: the screen is cleared: sprites off.
; Interrupts are never on in this game. Stubs in the alt ROM image at ROM_ORG (no variable there); the work and all variables
; in the state page at slot 0.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
PATPG   EQU 26          ; not-address: banks 13 and 14: the pictures, 512 bytes each, 16 to a page
HOOKSLOT1 EQU 0x2000    ; not-address: slot 1
OFF     EQU 32          ; not-address: sprite x and y of the screen's corner
VIEW_X1 EQU 40          ; not-address: the window: columns 5-27, rows 1-14
VIEW_X2 EQU 223         ; not-address: the clip window in lines
VIEW_Y1 EQU 8           ; not-address: the clip window in lines
VIEW_Y2 EQU 119         ; not-address: the clip window in lines
RECSIZE EQU 28          ; not-address
SDYN    EQU 38          ; not-address: pattern slots 0-31: two sets of 4 for records 0-3; 32-37: two for records 4-6; then cuts
MAXSPR  EQU 32          ; not-address
MAXNOTE EQU 7           ; not-address
MAXCUT  EQU 6           ; not-address
; state page
CUTB    EQU 0x0A00      ; not-address: 128: the pattern being cut
NOTES   EQU 0x0A80      ; not-address: MAXNOTE x 4: record address, picture address
CUTS    EQU 0x0AA0      ; not-address: MAXCUT x 3: left, right (inclusive), top, as sprite places
SPR     EQU 0x0B00      ; not-address: MAXSPR x 8: x, y, attribute 2, slot, source page, source address, spare
PMAP    EQU 0x1000      ; not-address: 1,232: picture address / 8 -> picture number, 0xFF none (the build writes it)
V_SPD   EQU 0x1E00
V_SP    EQU 0x1E02      ; 2: the game's stack
V_CNT   EQU 0x1E04      ; sprites made
V_PREV  EQU 0x1E05      ; sprites shown
V_DYN   EQU 0x1E06      ; next free cut slot
V_N     EQU 0x1E07      ; figures noted
V_COL   EQU 0x1E08      ; 2: the view's left edge in the level, pixels
V_ROW   EQU 0x1E0A      ; 2: its top
V_NCUT  EQU 0x1E0C      ; texts cut out since the last copy
V_FIG   EQU 0x1E0D      ; the figure being added
V_FLAG  EQU 0x1E0E      ; its attribute 2: mirror, colour set
V_BASE  EQU 0x1E0F      ; its first slot
V_MSK   EQU 0x1E10
V_W     EQU 0x1E11      ; its width
V_MAP   EQU 0x1E12      ; figures whose cells of the map are given back for the copy
V_REC   EQU 0x1E13      ; its record 0-6
V_RUN   EQU 0x1E14      ; turns of the last scene's running inks, mod 8
CURF    EQU 0x1E18      ; not-address: 7: the picture + 1 in each record's slots
CURS    EQU 0x1E20      ; not-address: 7: which of its two sets
HLIB_V_R EQU 0x1E28     ; not-address: 3
HLIB_V_PACE EQU 0x1E50  ; not-address: 26 bytes
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; R as the original leaves it (the game takes random numbers from it), mod 128, measured by the verifier
D_PIC   EQU 101          ; not-address
D_COPY  EQU 75           ; not-address
D_POST  EQU 0           ; not-address
D_CLIP  EQU 102           ; not-address
D_SHUT  EQU 101           ; not-address
D_TEXT  EQU 101           ; not-address
D_RUN   EQU 66           ; not-address
D_WIPE  EQU 101           ; not-address
; the copy with its CALL, 1/16 lines (14 T): on a 48K with its memory waits 100,300 T (CMIOSimulator), less what the hooks take
; outside the measured window; and what e_pic adds to a figure
TGT16   EQU 7124        ; not-address
PIC16   EQU 45          ; not-address

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
        jp 0                    ; not used

; record IX draws picture DE: noted
h_pic:  ld a,(V_N)
        cp MAXNOTE
        ret nc
        ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        add a,a
        add a,NOTES & 0xFF
        ld l,a
        ld h,NOTES >> 8
        push ix
        pop bc
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ret

h_pre:  xor a
        ld (V_RUN),a
        ld hl,0                 ; each copy is timed by itself, less the figures' notes
        ld (HLIB_V_PACE + 4),hl
        ld a,(V_N)
        or a
        jr z,.nd
        ld b,a
        ld de,PIC16
.d:     add hl,de
        djnz .d
        ld (HLIB_V_PACE + 4),hl
.nd:    call hlib_pace_open
neg_list:
        call h_list
neg_floor:
        call h_clean
        call h_beam
        call hlib_pace_tick
neg_show:
        call h_commit
        ld a,(SITE_LOCAL_ITEMS_STEP)
        and 3
        or 0x28                 ; bright, an ink of the game's own; black when it is 0
neg_ink:
        ld (PALT + 17),a
        call h_pal
        ld a,(SITE_LOCAL_VIEW_CLOSED)
        or a
        jr nz,.sh
        ld bc,VIEW_X1 * 256 + VIEW_X2   ; not-address: an open picture shows them all
        ld de,VIEW_Y1 * 256 + VIEW_Y2   ; not-address: the clip window in lines
        call clip
.sh:    ld a,SDYN
        ld (V_DYN),a
        xor a
        ld (V_NCUT),a
        ret

; until the beam is below the window: from line 120 to 239 the copy ends before it is back
h_beam: ld de,0
.w:     dec de
        ld a,d
        or e
        ret z                   ; no line counter
        push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.w                ; 256-311
        ld a,l
.neg:
        cp VIEW_Y2 + 1
        jr c,.w
        cp 240
        jr nc,.w
        ret

h_post: call hlib_pace_tick
.neg:   call h_codes
; HL' and DE as the original's copy leaves them: the last cell's tile and its last two lines, a figure's when it is there
        ld hl,(HSTK - 10)       ; IX: the row behind the last one
        ld de,22 - 96           ; not-address: its last cell in the row before
        add hl,de
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,SITE_LOCAL_TILE_FIRST
        add hl,de
        push hl
        exx
        pop hl
        exx
        ld de,6
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (HSTK - 6),de
        ld a,(SITE_LOCAL_VIEW_CLOSED)
        or a
        call nz,h_clean         ; a closed picture: its opening still takes the colours by the map
        xor a
        ld (V_N),a
        ld hl,TGT16
        ld a,(V_SPD)
neg_time:
        jp hlib_pace_wait

; the figures' cells of the map given back the bytes the composer kept, the last figure first, as the game does after its copy:
; the copier then shows the scenery alone, in its own colours
h_clean: ld a,(V_N)
        or a
        ret z
        ld (V_MAP),a
        ld b,a
        add a,a
        add a,a
        add a,(NOTES & 0xFF) - 4
        ld l,a
        ld h,NOTES >> 8
.n:     push bc
        push hl
        call cells
        ld e,(ix+20)
        ld d,(ix+21)
.r:     push bc
        push hl
        ld b,c
.c:     ld a,(de)
        ld (hl),a
        inc de
        inc hl
        djnz .c
        pop hl
        ld bc,96                ; not-address: cells in a row of the map
        add hl,bc
        pop bc
        djnz .r
        pop hl
        ld bc,-4
        add hl,bc
        pop bc
        djnz .n
        ret
; and the tiles' numbers put into them again, the first figure first
h_codes: ld a,(V_MAP)
        or a
        ret z
        ld b,a
        xor a
        ld (V_MAP),a
        ld hl,NOTES
.n:     push bc
        push hl
        call cells
        ld d,(ix+15)
.r:     push bc
        push hl
        ld b,c
.c:     ld (hl),d
        inc d
        inc hl
        djnz .c
        pop hl
        ld bc,96                ; not-address: cells in a row of the map
        add hl,bc
        pop bc
        djnz .r
        pop hl
        ld bc,4
        add hl,bc
        pop bc
        djnz .n
        ret
; the note at HL: IX its record, HL its first cell in the map, B rows, C cells in a row
cells:  ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        pop ix
        ld l,(ix+4)
        ld h,(ix+5)
        ld b,(ix+12)
        inc b
        ld a,(ix+13)
        and 7
        inc a
        ld c,a
        ret

; ---- the list: SPR from the notes, first drawn at the back ----
h_list: xor a
        ld (V_CNT),a
        ld iy,SPR
        ld hl,(SITE_LOCAL_VIEW_ORIGIN)
        ld de,-SITE_LOCAL_VIEW_ZERO
        add hl,de
        ld de,96                ; not-address: cells in a row of the map
        ld bc,-1
        or a
.d:     inc bc
        sbc hl,de
        jr nc,.d
        add hl,de               ; HL = column, BC = row
        add hl,hl
        add hl,hl
        add hl,hl
        ld (V_COL),hl
        ld h,b
        ld l,c
        add hl,hl
        add hl,hl
        add hl,hl
        ld (V_ROW),hl
        ld a,(V_N)
        or a
        ret z
        ld b,a
        ld hl,NOTES
.n:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        pop ix
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call h_fig
        pop hl
        pop bc
        djnz .n
        ret

; record IX with picture DE
h_fig:  ld hl,-SITE_LOCAL_GFX_FIRST
        add hl,de
        ld a,h
        cp 0x27                 ; not-address: 1,232 x 8 bytes of pictures and masks
        ret nc
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld de,PMAP
        add hl,de
        ld a,(hl)
        cp 0xFF
        ret z
        ld (V_FIG),a
; its number
        push ix
        pop hl
        ld de,-SITE_LOCAL_RECORD_FIRST
        add hl,de
        ld a,l
        ld c,-1
.r:     inc c
        sub RECSIZE
        jr nc,.r
        ld a,c
        ld (V_REC),a
        ld b,0
; other slots when the picture is another one
        ld hl,CURF
        add hl,bc
        ld a,(V_FIG)
        inc a
        cp (hl)
        jr z,.same
        ld (hl),a
        ld hl,CURS
        add hl,bc
        ld a,(hl)
        xor 1
        ld (hl),a
        call .slot
.neg:
        call h_send
        jr .have
.same:  ld hl,CURS
        add hl,bc
        ld a,(hl)
        call .slot
.have:  ld a,(ix+11)
        and 2
        rlca
        rlca                    ; bit 3: mirrored
.neg2:
        nop
        nop
        ld c,a
        ld a,(V_REC)
        or a
        ld b,0x20               ; the ninja's own colours
        jr z,.th
        cp 4
        ld b,0x10               ; the things' colours
        jr z,.th
        cp 5
        jr z,.th
        cp 6
        ld b,0x30               ; the flying star: the picture of a lying one, its ink black
        jr z,.th
        ld b,0
.th:    ld a,b
        or c
        ld (V_FLAG),a
; its place: x and 0xFFFE less the view's
        ld l,(ix+0)
        ld h,(ix+1)
        res 0,l
        ld de,(V_COL)
        or a
        sbc hl,de
        ld de,VIEW_X1 + OFF
        add hl,de
        ex de,hl                ; DE = sprite x
        ld l,(ix+2)
        ld h,(ix+3)
        ld bc,(V_ROW)
        or a
        sbc hl,bc
        ld bc,VIEW_Y1 + OFF
        add hl,bc
        ld a,h
        or a
        ret nz                  ; above or below
        ld a,l
        cp VIEW_Y2 + OFF + 1
        ret nc
        ld c,l                  ; C = sprite y
        ld a,(ix+12)
        cp 2
        ld a,(V_BASE)
        jr z,.one
        ld a,(ix+12)
        add a,a
        add a,a
        add a,a
        sub 16
        ld (V_W),a              ; where the right tiles of a mirrored figure's left half go
        ld a,(V_BASE)
        call .pair              ; the upper two
        ld a,c
        add a,16
        ld c,a
        ld a,(V_BASE)
        add a,2
.pair:  push af
        push de
        ld a,(V_FLAG)
        bit 3,a
        jr z,.p1
        ld hl,(V_W)
        ld h,0
        add hl,de
        ex de,hl
.p1:    pop hl
        pop af
        push af
        push hl
        call .add
        pop hl
        push hl
        ld a,(V_FLAG)
        bit 3,a
        ld de,16
        jr z,.p2
        ld a,(V_W)
        sub 16
        ld e,a
        sbc a,a
        ld d,a
.p2:    add hl,de
        ex de,hl
        pop hl
        pop af
        push hl
        inc a
        call .add
        pop de
        ret
.one:
; slot A at DE, C -> SPR
.add:   ld b,a
        ld a,(V_CNT)
        cp MAXSPR
        ret nc
        ld a,d
        cp 2
        ret nc                  ; left or right of the screen
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
        ld (iy+0),e
        ld (iy+1),c
        ld a,(V_FLAG)
        or d
        ld (iy+2),a
        ld (iy+3),b
        ld hl,V_BASE            ; its source, for a cut: the picture's page, its pattern
        ld a,b
        sub (hl)
        ld l,0
        rra
        rr l
        ld h,a                  ; x 128
        ld a,(V_FIG)
        and 15
        add a,a
        add a,h
        add a,HOOKSLOT1 >> 8
        ld (iy+6),a
        ld (iy+5),l
        ld a,(V_FIG)
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,PATPG
        ld (iy+4),a
        push de
        ld de,8
        add iy,de
        pop de
        ret
; A = the set -> V_BASE
.slot:  ld b,a
        ld a,(V_REC)
        cp 4
        jr nc,.s1
        add a,a
        add a,b
        add a,a
        add a,a
        jr .s2
.s1:    add a,a
        add a,b
        add a,32 - 8
.s2:    ld (V_BASE),a
        ret

; picture V_FIG to the slots from V_BASE: one pattern for a thing or a star, else four
h_send: ld a,(V_BASE)
        call slot
        ld a,(V_FIG)
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,PATPG
        nextreg HW_NR_MMU0 + 1,a
        ld a,(V_FIG)
        and 15
        add a,a
        add a,HOOKSLOT1 >> 8
        ld h,a
        ld l,0
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes to the pattern port
        otir
        ld a,(V_REC)
        cp 4
        jr nc,.e
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes, the pattern port
        otir
        ld b,0
        otir
.e:     nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; pattern slot A selected for upload
slot:   srl a
        jr nc,.e
        or 0x80                 ; not-address: bit 7 of the port value
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; ---- the sprites of the list on, the others off ----
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld iy,SPR
        or a
        jr z,.hd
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
        ret

; ---- the sprites' 64 colours. In the last scene the ink of every cell goes on by one a turn, from black: a figure's own ink
; (bit 4) is then the picture's, an ink of the game's (bit 5) goes on from where it was ----
; the cells down to the ninja's middle -> BC of the hook's caller
h_part: ld hl,(SITE_LOCAL_RECORD_FIRST + 2)
        ld de,(V_ROW)
        or a
        sbc hl,de               ; his top in the window
        ld de,VIEW_Y1 + 20      ; not-address: to a little below his middle
        add hl,de
        ld a,l
        and 0xF8
        ld l,a
        add hl,hl
        add hl,hl               ; 32 cells a row
        ld a,h
        or a
        jr z,.l
        cp 2
        jr c,.k
.l:     ld hl,0x100             ; not-address: half of them
.k:     ld (HSTK - 4),hl
        ret
h_run:  ld de,(HSTK - 8)        ; the cell it stands at: the rest of 512
        ld hl,HW_ATTR + 0x200
        or a
        sbc hl,de
        ld (HSTK - 4),hl
        ld a,(V_PREV)
        or a
        ret z
        ld a,(V_RUN)
        inc a
        and 7
        ld (V_RUN),a
h_pal:  nextreg 0x43,0x20
        nextreg 0x40,0
        ld a,(V_RUN)
        ld e,a
        ld hl,PALT
        ld b,64
.l:     ld a,(hl)
        inc hl
        ld c,a
        and 15
        inc e
        dec e
        jr z,.w
        bit 4,c
        jr z,.g
        ld a,e
        or 8
.g:     bit 5,c
        jr z,.w
        add a,e
        and 7
        or 8
.w:     push hl
        ld hl,COLS
        add a,l
        ld l,a
        ld a,(hl)
        pop hl
        nextreg 0x41,a
        djnz .l
        ret

; ---- the clip window ----
; closing: D = steps left (11 to 1): columns 5 + n to 27 - n are left after step n = 12 - D
h_close: ld a,12
        sub d
        add a,a
        add a,a
        add a,a
        ld b,a                  ; 8 n
        ld a,VIEW_X2
        sub b
        ld c,a
        ld a,VIEW_X1
        add a,b
        ld b,a
        ld de,VIEW_Y1 * 256 + VIEW_Y2   ; not-address: the clip window in lines
; the window: B left, C right, D top, E bottom
clip:   nextreg 0x1C,2
        ld a,b
        nextreg 0x19,a
        ld a,c
        nextreg 0x19,a
        ld a,d
        nextreg 0x19,a
        ld a,e
        nextreg 0x19,a
        ret
; opening: D = steps left (7 to 1): rows D to 15 - D are open
h_open: ld a,d
        dec a
        push de
        call z,h_codes          ; the last rows are drawn
        pop de
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a                  ; 8 D
        ld a,127
        sub d
        ld e,a
        ld bc,VIEW_X1 * 256 + VIEW_X2   ; not-address: the clip window in lines
        jr clip
h_shut: ld bc,0xFF00            ; not-address: nothing: left of the right edge
        ld de,0xFF00            ; not-address: the clip window in lines
        jr clip

hide_sprites: xor a
        ld (V_CNT),a
        ld (V_N),a
        ld (V_NCUT),a
        ld (V_RUN),a
neg_wipe:
        call h_commit
        jr h_shut

; ---- a text at HL, its letters at DE: cut out of the figures when it lies in the window ----
h_text: ld a,(V_PREV)
        or a
        ret z
        ld a,h
        and 0x18
        ld c,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or c                    ; its row
        dec a
        cp 14
        ret nc
        add a,a
        add a,a
        add a,a
        add a,VIEW_Y1 + OFF
        ld b,a                  ; its first line
        ld a,l
        and 31
        ld c,a
        push bc
        ld b,0
.n:     inc b
        inc de
        ld a,(de)
        or a
        jr nz,.n
        ld a,b
        pop bc
        add a,c
        cp 28                   ; as far as the window goes
        jr c,.k
        ld a,28
.k:     add a,a
        add a,a
        add a,a
        add a,OFF - 1
        ld d,a                  ; its right edge
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,OFF
        ld e,a
        ld a,(V_NCUT)
        cp MAXCUT
        ret nc
        ld c,a
        inc a
        ld (V_NCUT),a
        ld a,c
        add a,a
        add a,c
        add a,CUTS & 0xFF
        ld l,a
        ld h,CUTS >> 8
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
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
        call h_beam
        jp h_commit

; the sprite at IY: its picture less every text it meets, in a slot of its own
cut1:   xor a
        ld (V_W),a              ; not loaded
        ld a,(V_NCUT)
        ld b,a
        ld ix,CUTS
.c:     push bc
        call .meet
        call nc,.cut
        pop bc
        ld de,3
        add ix,de
        djnz .c
        ld a,(V_W)
        or a
        ret z
        ld a,(V_DYN)
        cp 128
        ret nc                  ; no slot left: uncut
        ld (iy+3),a
        inc a
        ld (V_DYN),a
        dec a
        call slot
        ld hl,CUTB
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes, the pattern port
        otir
        ret
; carry: the text at IX does not touch it
.meet:  bit 0,(iy+2)
        scf
        ret nz
        ld a,(ix+1)
        cp (iy+0)
        ret c
        ld a,(iy+0)
        add a,15
        jr c,.y
        cp (ix+0)
        ret c
.y:     ld a,(ix+2)
        add a,7
        cp (iy+1)
        ret c
        ld a,(iy+1)
        add a,15
        cp (ix+2)
        ret
.cut:   ld a,(V_W)
        or a
        jr nz,.in
        inc a
        ld (V_W),a
        ld a,(iy+4)
        nextreg HW_NR_MMU0 + 1,a
        ld l,(iy+5)
        ld h,(iy+6)
        ld de,CUTB
        ld bc,128
        ldir
        nextreg HW_NR_MMU0 + 1,ROMPG
.in:    ld hl,CUTB
        ld d,(iy+1)             ; line
        ld b,16
.row:   push bc
        ld a,d
        sub (ix+2)
        cp 8
        jr nc,.skip
        ld e,(iy+0)             ; screen x of the pattern's left pixel, C = the step to the next
        ld c,1
        bit 3,(iy+2)
        jr z,.nm
        ld a,e
        add a,15
        ld e,a
        ld c,-1
.nm:    ld b,8
.b:     call .at
        ld a,0xF0
        jr nc,.o1               ; outside: the left pixel stays
        xor a
.o1:    ld (V_MSK),a
        ld a,e
        add a,c
        ld e,a
        call .at
        ld a,(V_MSK)
        jr c,.o2
        or 0x0F
.o2:    and (hl)
        ld (hl),a
        inc hl
        ld a,e
        add a,c
        ld e,a
        djnz .b
        jr .nr
.skip:  ld bc,8
        add hl,bc
.nr:    pop bc
        inc d
        djnz .row
        ret
.at:    ld a,(ix+1)             ; carry: x E is in the text
        cp e
        ccf
        ret nc
        ld a,e
        cp (ix+0)
        ccf
        ret

; the sprites' colours as Spectrum colours 0-15, +16 for an ink, +32 for an ink the game sets: offset 0 the beasts, bursts and smoke; offset 1 the things and
; stars that lie about, whose colour 1 is the game's; offset 2 the ninja (the option `Ninja bright red` changes his 7 to 10 and
; the axe man's 10 to 2); offset 3 the flying star, whose colour 1 is black
PALT:   db 0,17,18,19,20,21,22,23,8,25,26,27,28,29,14,15
        db 0,40,18,19,20,21,22,23,8,25,26,27,28,29,30,15
        db 0,17,18,19,20,21,22,23,8,25,26,27,28,29,30,31
        db 0,40,18,19,20,21,22,23,8,25,26,27,28,29,30,15
        ALIGN 16
COLS:                           ; RRRGGGBB: the ULA's own Spectrum colours
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG 0x386E              ; not-address: free ROM bytes
; the state page in, every register the hooks use kept
        MACRO H_IN
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        push ix
        push iy
        ENDM
        MACRO H_OUT delta
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

e_pic:  call SITE_LOCAL_PICTURE_FIND
        H_IN
        HLIB_SPEED_IN V_SPD
        call h_pic
        HLIB_SPEED_OUT_A V_SPD
neg_r:  H_OUT D_PIC
        ret

e_copy: H_IN
        HLIB_SPEED_IN V_SPD
        call h_pre
        H_OUT D_COPY
        jp SITE_COPIER_ENTRY    ; the game's copy, at 28 MHz; it returns to e_post's CALL

e_post: H_IN
        call h_post
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_POST
        ld a,(SITE_LOCAL_VIEW_CLOSED)
        ret

e_close: H_IN
neg_close:
        call h_close
        H_OUT D_CLIP
        jp SITE_LOCAL_BEEP_STEP

e_open: H_IN
neg_open:
        call h_open
        H_OUT D_CLIP
        jp SITE_LOCAL_BEEP_STEP

e_shut: ld (SITE_LOCAL_VIEW_CLOSED),a
        H_IN
neg_shut:
        call h_shut
        H_OUT D_SHUT
        ret

e_text: H_IN
        HLIB_SPEED_IN V_SPD
neg_text:
        call h_text
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_TEXT
        ex af,af'
        push hl
        exx
        jp SITE_LOCAL_TEXT_BODY

e_wipe: H_IN
        HLIB_SPEED_IN V_SPD
        call hide_sprites
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_WIPE
        xor a
        out (0xFE),a            ; the border port
        ret

; a turn of the last scene goes over the cells from the top; the ninja's ink changes when it comes by his middle:
; e_turn ends the first part of it there, e_run changes the colours and lets the game do the rest
e_turn: ld hl,HW_ATTR
        H_IN
        call h_part
        H_OUT 0
        jp SITE_LOCAL_LAST_CELL
e_run:  ld a,h
        cp (HW_ATTR >> 8) + 2   ; not-address: the first line behind the window
        jr nc,e_rend
        H_IN
        HLIB_SPEED_IN V_SPD
neg_run:
        call h_run
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_RUN
        jp SITE_LOCAL_LAST_CELL
e_rend: xor a
        call SITE_LOCAL_LAST_TICK
        jp SITE_LOCAL_LAST_BACK
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x4B,0          ; 4-bit index 0 see-through (the hooks write the colours at every copy)
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; the clip window: nothing until a level opens
        nextreg 0x19,0xFF
        nextreg 0x19,0
        nextreg 0x19,0xFF
        nextreg 0x19,0
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
setup_end:

        SAVEBIN "avenger_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "avenger_page.bin",0,page_end
        SAVEBIN "avenger_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

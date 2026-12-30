; Rastan painted: the panel round the view (included by rastan_scene.asm, in the page at slot 0).
;
; Layer 2 is as high as the screen: a third of it, 64 lines, is the panel and serves both pictures of the view. Banks L2BANK and + 1 are the first
; picture, + 2 the panel, + 3 and + 4 the second; the scroll value puts the panel's lines round either. Its lines: 0 to 47 the screen's 144 to 191,
; 48 to 63 the screen's 0 to 15.
; The panel changes only where the game's own values do: pn_was has them as they are shown.
; The pictures come from the pack once, as part 12, and stay behind the twelve parts of the game, where their banks are free (PN_SIZE bytes each):
;   0, 1    the panel's two pages, ZX0
;   2       the heart at rest, beating
;   3       place 1 empty, its item; place 2
;   4       the 8 cells of the bar (red first, middle, last, yellow middle, last, empty first, middle, last), the round's digits
;   5       the score's digits, the high score's
;   6       the lives' digits
;   7 to 9  the letters in gold, steel-blue and red: 0-9 A-Z . , ! ? - : '
;   10, 11  places 3 and 4, 5 and 6
PANEL   EQU 2 * L2BANK + 4
PN_FREE EQU PART - 0x2000                       ; behind a part, in the second page of its bank
PN_SIZE EQU 0x4000 - PART                      ; not-address: the size of a bank, less a part
PN_AT   EQU PARTS + 1                           ; the first such page; the others two pages on each
PN_PART EQU 12                                  ; the pack's number for them
PN_BLACK EQU 196                                ; the panel's own black

; pn_get: once: the pictures from the pack. All registers lost but IX, IY; slots 2 to 5 lost
pn_get: ld a,(pn_there)
        inc a
        ret nz
        ld (pn_there),a                         ; 0: the pack has none, until it does
        nextreg 0x53,READER
        ld e,PN_PART
        call nxb_run
        ld a,(pk_held)
        cp PN_PART
        ret nz
        ld hl,pk_pages
        ld de,pn_now
        ld bc,6
        ldir
        ld hl,pn_now
        ld bc,PN_AT                             ; B which, C its page
.e:     ld a,(hl)                               ; two to a page
        nextreg 0x54,a
        ld a,c
        nextreg 0x55,a
        push hl
        push bc
        ld hl,W4
        bit 0,b
        jr z,.first
        ld hl,W4 + PN_SIZE
.first: ld de,W5 + PN_FREE
        ld bc,PN_SIZE
        ldir
        pop bc
        pop hl
        inc c
        inc c
        inc b
        bit 0,b
        jr nz,.e
        inc hl
        ld a,b
        cp 12
        jr nz,.e
        ld a,1
        ld (pn_there),a
        ret

; pn_put: the whole panel into Layer 2, its values not shown yet. Slots 2 to 4 lost
pn_put: ld a,(pn_there)
        dec a
        ret nz
        nextreg 0x53,READER
        nextreg 0x52,PANEL
        nextreg 0x54,PN_AT
        ld hl,W4 + PN_FREE
        ld de,W2
        call dzx0
        nextreg 0x52,PANEL + 1
        nextreg 0x54,PN_AT + 2
        ld hl,W4 + PN_FREE
        ld de,W2
        call dzx0
        ld hl,pn_was
        ld de,pn_was + 1
        ld bc,PN_N - 1
        ld (hl),255
        ldir
        ret

; pn_start: play begins: the panel at once, round a black view, up to the first picture
pn_start:
        ld a,(v_paint)
        or a
        ret z
        ld a,(pn_there)
        dec a
        ret nz
        call sc_page
        ld b,4
        call pn_black
        nextreg 0x52,10
        ld a,17                                 ; every part begins with a full bar, not drawn yet
        ld (pn_new),a
        call pn_show
        jp pn_on

; pn_show: what changed since the last time. The game's own pages at slots 2 to 5 before and after
pn_show:
        ld a,(pn_there)
        dec a
        ret nz
        ld hl,SITE_LOCAL_VAR_SCORE              ; 7 digits, then the high score's
        ld de,pn_now
        ld bc,14
        ldir
        ld a,(SITE_LOCAL_PART_CASTLE + 1)       ; the round
        ld (de),a
        inc de
        ld a,(SITE_LOCAL_VAR_LIVES)
        ld (de),a
        inc de
        ld a,(SITE_LOCAL_PANEL_HEART)
        ld (de),a
        inc de
        ld hl,SITE_LOCAL_PANEL_ITEMS            ; 3 bytes a place, the first its picture; 10: empty
        ld b,6
.i:     ld a,(hl)
        add hl,3
        cp 10
        ld a,0
        jr z,.empty
        inc a
.empty: ld (de),a
        inc de
        djnz .i
        ld hl,HW_ATTR + 22 * 32 + 7             ; the bar as the game has drawn it: it fills its own value again before the bar
        ld bc,17 * 256
.bar:   ld a,(hl)
        inc hl
        and 0x38                                ; a lost cell is black
        jr z,.lost
        inc c
.lost:  djnz .bar
        ld a,c
        or a                                    ; none: it may be the start, where all of it comes
        jr nz,.some
        ld a,(pn_new)
.some:  ld (de),a
        xor a
        ld (pn_new),a
        nextreg 0x52,PANEL
        nextreg 0x53,PANEL + 1
        ld hl,pn_now
        ld de,pn_was
        ld ix,pn_table
        ld b,PN_N - 1
.v:     ld a,(de)
        cp (hl)
        jr z,.same
        ld a,(hl)
        ld (de),a
        push hl
        push de
        push bc
        call pn_one
        pop bc
        pop de
        pop hl
.same:  inc hl
        inc de
        push bc
        ld bc,PN_ROW
        add ix,bc
        pop bc
        djnz .v
        ld a,(de)
        cp (hl)
        jr z,.end
        ld a,(hl)
        ld (de),a
        call pn_bar
.end:   nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        jp hlib_pace_tick

; the value A of the row at IX: its picture
pn_one: cp (ix+8)
        jr c,.ok
        xor a
.ok:    ld b,a
        ld a,(ix+0)
        nextreg 0x54,a
        ld l,(ix+1)
        ld h,(ix+2)
        ld e,(ix+5)                             ; bytes a picture
        ld d,(ix+6)
        inc b
        jr .n
.add:   add hl,de
.n:     djnz .add
        ld e,(ix+3)
        ld d,(ix+4)
        ld a,(ix+7)                             ; its lines; its width goes with them
        ld c,8
        cp 16
        jr z,.lines
        ld c,16                                 ; a place
        bit 7,(ix+9)
        jr z,.lines
        ld c,40                                 ; the heart
.lines: push de
        push bc
        ld b,0
        ldir
        pop bc
        pop de
        inc d
        dec a
        jr nz,.lines
        ret

; the bar: A of 17 cells are full
pn_bar: ld c,a
        nextreg 0x54,PN_AT + 2 * 4
        ld de,W2 + 32 * 256 + 56
        ld b,0                                  ; B the cell
.c:     ld a,b
        cp c
        jr nc,.lost
        ld l,0                                  ; red: the first, the middle ones, the seventh
        or a
        jr z,.at
        inc l
        cp 6
        jr c,.at
        ld l,2
        jr z,.at
        inc l                                   ; yellow: the middle ones, the last
        cp 16
        jr c,.at
        inc l
        jr .at
.lost:  ld l,5
        or a
        jr z,.at
        inc l
        cp 16
        jr c,.at
        inc l
.at:    ld h,64
        ld a,h
        ex de,hl
        mul d,e
        ex de,hl                                ; HL = 64 * L
        add hl,W4 + PN_FREE
        push bc
        push de
        ld a,8
.y:     push de
        ld bc,8
        ldir
        pop de
        inc d
        dec a
        jr nz,.y
        pop de
        ld a,e
        add a,8
        ld e,a
        pop bc
        inc b
        ld a,b
        cp 17
        jr nz,.c
        ret

; of each value but the energy: the page of its pictures, the first one's address, its place, bytes a picture, lines, how many there are, bit 7 the heart
        MACRO PN_VALUE which, at, line, column, bytes, lines, many, heart
        db PN_AT + 2 * which
        dw W4 + PN_FREE + at
        dw W2 + line * 256 + column
        dw bytes
        db lines, many, heart
        ENDM
PN_ROW  EQU 10
pn_table:
N = 0
        DUP 7
        PN_VALUE 5, 0, 48, 48 + 8 * N, 128, 16, 10, 0
N = N + 1
        EDUP
N = 0
        DUP 7
        PN_VALUE 5, 1280, 48, 136 + 8 * N, 128, 16, 10, 0
N = N + 1
        EDUP
        PN_VALUE 4, 512, 48, 248, 128, 16, 10, 0
        PN_VALUE 6, 0, 24, 224, 128, 16, 10, 0
        PN_VALUE 2, 0, 8, 8, 1280, 32, 2, 128
        PN_VALUE 3, 0, 0, 56, 512, 32, 2, 0
        PN_VALUE 3, 1024, 0, 80, 512, 32, 2, 0
        PN_VALUE 10, 0, 0, 104, 512, 32, 2, 0
        PN_VALUE 10, 1024, 0, 128, 512, 32, 2, 0
        PN_VALUE 11, 0, 0, 152, 512, 32, 2, 0
        PN_VALUE 11, 1024, 0, 176, 512, 32, 2, 0
PN_N    EQU ($ - pn_table) / PN_ROW + 1
pn_new:   db 0                                  ; the bar to show where the game has none yet
pn_there: db 255                                ; 1: the pictures are there; 0: the pack has none; 255: not asked yet
pn_now:   ds PN_N
pn_was:   ds PN_N
        ASSERT PN_N == 24

; pn_list: the game's texts at HL in painted letters, on what Layer 2 has there; black behind them is there already. A text: its colour, the address of its
; first cell, its letters, the last with bit 7; 0 behind the last text. Slots 2 and 4 lost
pn_list:
        ld a,(hl)
        inc hl
        or a
        ret z
        ld c,PN_AT + 2 * 7                      ; yellow and green: gold
        cp 5
        jr c,.set
        jr z,.steel
        cp 7
        jr nz,.set
        inc c                                   ; white: red
        inc c
.steel: inc c                                   ; cyan: steel-blue
        inc c
.set:   ld a,c
        nextreg 0x54,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,e                                  ; the cell's column and row
        and 31
        add a,a
        add a,a
        add a,a
        ld (.x + 1),a
        ld a,e
        and 0xE0
        rrca
        rrca
        ld e,a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        add a,e
        add a,4                                 ; the letters' first line: four below the cell's
        ld c,a                                  ; C the line on the screen
        ld b,0                                  ; B the letters' line, times 8
.line:  push hl
        ld a,(v_l2y)                            ; where it is in the picture
        add a,c
        jr c,.over
        cp 192
        jr c,.in
.over:  sub 192
.in:    ld e,a
        rlca
        rlca
        rlca
        and 7
        ld d,a
        ld a,(v_l2)
        add a,a
        add a,d
        nextreg 0x52,a
        ld a,e
        and 31
        or high W2
        ld d,a
.x:     ld e,0
.l:     ld a,(hl)
        and 0x7F
        cp ' '
        jr z,.gap
        sub '0'
        cp 10
        jr c,.at
        sub 'A' - '0' - 10
.at:    push hl
        push de
        ld e,a
        ld d,64
        mul d,e
        ld hl,W4 + PN_FREE
        add hl,de
        ld a,b
        add hl,a
        pop de
        push de
        push bc
        xor a
        DUP 8
        ldix
        EDUP
        pop bc
        pop de
        pop hl
.gap:   ld a,e
        add a,8
        ld e,a
        bit 7,(hl)
        inc hl
        jr z,.l
        inc c
        ld a,b
        add a,8
        ld b,a
        cp 64
        jr z,.next
        pop hl
        jp .line
.next:  pop de                                  ; HL is behind the text
        jp pn_list

; pn_screen: the texts that come after the last castle or any other, in painted letters on black. The hero's sprites are there already
pn_screen:
        ld a,(v_paint)
        or a
        ret z
        ld a,(pn_there)
        dec a
        ret nz
        ld hl,(v_from)                          ; who had him drawn: the title keeps its own letters
        ld a,h
        cp high SITE_LOCAL_CASTLE_DONE
        ret nz
        ld a,l
        ld hl,SITE_LOCAL_TEXT_CREDITS
        cp low (SITE_LOCAL_CREDITS_HERO + 3)
        jr z,.is
        ld hl,SITE_LOCAL_TEXT_QUEST
        ld a,(SITE_LOCAL_PART_CASTLE + 1)
        cp 6
        jr z,.is
        ld hl,SITE_LOCAL_TEXT_CASTLE
.is:    push hl
        nextreg 0x69,0
        ld a,L2BANK
        ld (v_l2),a
        ld a,192 - 16
        ld (v_l2y),a
        ld a,2 * L2BANK
        ld b,6
        call pn_black
        pop hl
        call pn_list
        nextreg 0x52,10
        nextreg 0x54,4
        xor a
        ld (v_fade),a
        ld c,a
        call sc_colours
        jr pn_on

; B pages from A on black. Slot 2 lost
pn_black:
        nextreg 0x52,a
        inc a
        push af
        push bc
        ld hl,W2
        ld de,W2 + 1
        ld bc,0x1FFF
        ld (hl),PN_BLACK
        ldir
        call hlib_pace_tick
        pop bc
        pop af
        djnz pn_black
        ret

; Layer 2's picture v_l2 on show
pn_on:  ld a,(v_l2)
        nextreg 0x12,a
        ld a,(v_l2y)
        nextreg 0x17,a
        nextreg 0x69,0x80
        ret

; pn_fade: a step of the fade of the upper half: the letters alone, the hero stays
pn_fade:
        ld a,(v_paint)
        or a
        ret z
        ld a,(pn_there)
        dec a
        ret nz
        ld hl,v_fade
        ld a,(hl)
        cp 7
        ret nc
        inc (hl)
        ld c,(hl)
        ld a,1
        ld (sc_l2),a
        call sc_colours
        xor a
        ld (sc_l2),a
        ret

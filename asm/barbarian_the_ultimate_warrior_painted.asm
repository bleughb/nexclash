; Barbarian, "Painted scenery": throne room, arena, menu pages, score line, life marks and serpents on Layer 2, from the picture pack beside the
; patch (games/barbarian_the_ultimate_warrior.md). It goes with "Enhanced colours" and changes only bytes that no other line has: PAGE1
; 0x3400 to 0x37FF, the pages PAINTPG and PACKPG, its own sites, flag F_PNT. The pack's reader (barbarian_the_ultimate_warrior_pack.asm) has put
; everything into memory before the game runs, or cleared the flag: then all of this passes the game's work through untouched.
; Layer 2 covers the game's screen, which the game goes on writing underneath. It changes where and when the game changes its own:
; - y_wipe: a line of the screen is cleared: that line of the wall behind the menu; y_cells: the same for the two cell rows at the bottom;
; - y_row: a cell row of a new scenery: its eight lines of the painted room or arena; y_windows: the arena's two windows;
; - y_text: a character is printed. The score line and the life marks at once, where they have changed; the text of a page is printed unseen
;   and comes up in seven steps: it is kept in a list, and drawn when the first step begins, in thirteen numbers of the palette that are its own;
; - y_in, y_out: such a step, up or down: these thirteen colours;
; - y_serpent: a serpent's head: quiet or hissing.
; Interrupts may be on in here: slots 0 to 3 are mapped, which the game's interrupt does not use, and nothing is written through SP.
        INCLUDE "barbarian_the_ultimate_warrior_hooks.asm"

        ORG Y_WIPE
; ==== PAGE1: the ways in ==================================================================================================
        jp yw_wipe
        ASSERT $ == Y_ROW
        jp yw_row
; from the base's hooks, which have the speed and A, F, HL: A = the line
yw_wipe: push de
        ld de,p_wipe
        jr yw_do
yw_row: push de
        ld de,p_row
yw_do:  push bc
        push ix
        ld (Y_A),a
        push de
        call map0
        pop de
        call ycall
        call unmap0
        ld hl,0                 ; a change of the scenery takes a hundred frames: one more is not made good in the first pictures of the fight
        ld (HLIB_V_PACE + 4),hl
        pop ix
        pop bc
        pop de
        ret
; the routine DE of PAINTPG with A, HL and IYL as they came
ycall:  nextreg HW_NR_MMU0,PAINTPG
        ld (.to + 1),de
        ld hl,(Y_HL)
        ld a,(Y_A)
.to:    call 0                  ; not-address: written above
        nextreg HW_NR_MMU0,PAGE0
        ret
Y_A:    db 0
Y_HL:   dw 0

; a site: the routine first, then the game's own first instructions, then its code from there on. All registers are kept
        MACRO YSITE routine
        push af
        ld a,(F_PNT)
        or a
        jr z,.off
        pop af
        call yenter
        dw routine
        jr .on
.off:   pop af
.on:
        ENDM
; the word behind the CALL: the routine
yenter: HLIB_SPEED_IN V_LATCH
        ld (Y_A),a
        ld (Y_HL),hl
        ex (sp),hl
        push af
        push bc
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        push ix
        push de
        call map0
        call hlib_debt_open
        pop de
        call ycall
        ld a,YPART
        call hlib_debt_close
        call unmap0
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ex (sp),hl
        HLIB_SPEED_OUT V_LATCH
        ret

y_text: YSITE p_text            ; JP from SITE_LOCAL_TEXT_PRINT
        push hl
        sub 0x30
        jp SITE_LOCAL_TEXT_PRINT + 3
y_cells: YSITE p_cells          ; the CALLs at SITE_LOCAL_CLEAR_CELLS and SITE_LOCAL_CLEAR_CELLS22
        jp SITE_LOCAL_CLEAR_CELLS_TO
y_in:   YSITE p_in              ; JP from SITE_LOCAL_FADE_IN
        push hl
        push bc
        push af
        jp SITE_LOCAL_FADE_IN + 3
y_out:  YSITE p_out             ; the CALL at SITE_LOCAL_FADE_OUT
        jp SITE_LOCAL_FADE_OUT_TO
y_windows: YSITE p_windows      ; JP from SITE_LOCAL_WINDOWS
        ld hl,0x482A            ; not-address: the site's own instruction, the first window on the screen
        jp SITE_LOCAL_WINDOWS + 3
y_serpent: YSITE p_serpent      ; JP from SITE_LOCAL_SERPENT_PICTURE
        ld hl,SITE_LOCAL_SERPENT_TABLE
        jp SITE_LOCAL_SERPENT_PICTURE + 3
y_end:
        ASSERT y_end <= 0x3800   ; not-address: the base's code

; ==== PAINTPG, at slot 0 ==================================================================================================
G_WARM  EQU 49 * 64             ; not-address: PARTS: 49 letters cold, the same warm
G_MARKS EQU 98 * 64             ; not-address: full, half, empty, last
G_FADE  EQU 102 * 64            ; not-address: eight steps of the text's colours
NFADE   EQU 13                  ; not-address: such colours
NCOMMON EQU 206                 ; not-address: the palette of all pictures; the text's follow
G_LEFT  EQU G_FADE + 8 * 2 * NFADE      ; not-address: the left serpent's heads, 24 x 23, quiet and hissing
G_RIGHT EQU 98 * 64             ; not-address: the page behind it: the letters again in the text's own numbers, then the right serpent
HEADW   EQU 24                  ; not-address: a head's dots across
HEADH   EQU 23                  ; not-address: and down
HEADY   EQU 11                  ; not-address: its first line on the screen
MAXLIST EQU 200                 ; not-address: characters of a page

        ORG 0xA000              ; not-address: assembled here, for slot 0
        DISP 0x0000             ; not-address: the window of slot 0
paint:
P_CACHE: ds 256                 ; what stands in the top eight cell rows
P_LIST: ds 3 * MAXLIST          ; the text of a page that is not seen yet: character, cell row, column
P_N:    db 0                    ; characters in it
P_LEVEL: db 0                   ; the text's step, 0 to 7
P_SCENE: db SCENES              ; the first page of the scene on show
P_CLEAN: db 0                   ; 1: the wall is on show without anything
P_HEADS: db 0, 0                ; the serpents' heads on show: 0 quiet, 1 hissing
P_CELL: ds 64
        ASSERT (P_CELL >> 8) == (P_CELL + 63) >> 8

; A = a line that has been cleared
p_wipe: cp 56                   ; not-address: the first
        jr nz,.go
        call .new
        ld a,56                 ; not-address: that line
.go:    ld l,a
        ld a,(P_CLEAN)
        or a
        ret nz
        ld a,l
        ld b,1
        jr lines
.new:   xor a
        ld (P_N),a
        ld (P_LEVEL),a
        ld a,SCENES
        ld (P_SCENE),a
        ret

; HL = the colour cells of a row that has been cleared
p_cells: ld a,(P_CLEAN)
        or a
        ret nz
        ld a,h
        and 3
        rrca
        rrca                    ; 64 lines a third
        ld h,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or h
        ld b,8
        jr lines

; A = the first line of a row of the new scenery
p_row:  ld l,a
        xor a
        ld (P_CLEAN),a
        ld a,(SITE_LOCAL_SCENERY_POINTER + 1)
        cp high SITE_LOCAL_SCENERY_ROOM
        ld a,SCENES + 6
        jr z,.r
        ld a,SCENES + 12
.r:     ld (P_SCENE),a
        ld a,l
        ld b,8
        jr lines

p_windows: ld a,SCENES + 18
        ld (P_SCENE),a
        ld a,71                 ; not-address: the windows' lines
        ld b,25
; the lines A to A + B - 1 of the scene, columns 16 to 239, onto Layer 2
lines:  ld c,a
.l:     push bc
        ld a,c
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,(P_SCENE)
        add a,l
        nextreg HW_NR_MMU0 + 2,a
        ld a,LSHOW
        add a,l
        nextreg HW_NR_MMU0 + 3,a
        ld a,c
        and 0x1F
        or 0x40
        ld h,a
        or 0x20
        ld d,a
        ld l,16
        ld e,l
        ld a,7
.b:     DUP 32
        ldi
        EDUP
        dec a
        jr nz,.b
        pop bc
        inc c
        djnz .l
home:   nextreg HW_NR_MMU0 + 2,10       ; not-address: the pages of the game's screen and buffer
        nextreg HW_NR_MMU0 + 3,11       ; not-address: the second of them
        ret

; A = a character, HL = its cell on the screen
p_text: ld c,a
        ld a,h
        cp 0x48                 ; not-address: the top third: score line and marks
        jr nc,.page
        ld h,high P_CACHE
        ld a,(hl)
        cp c
        ret z
        ld (hl),c
        ld e,l
        ld a,l
        cp 32
        jr c,p_mark
        rlca
        rlca
        rlca
        and 7
        ld d,a
        ld a,e
        and 0x1F
        ld e,a
        ld b,0
        jp letter
.page:  and 0x18
        rrca
        rrca
        rrca
        or 0x58
        ld h,a
        ld b,(hl)               ; the colours of its cell
        and 3
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or d
        ld d,a
        ld a,l
        and 0x1F
        ld e,a
        ld a,b
        and 0x3F
        jr nz,warm              ; to be seen at once
        ld hl,P_N               ; black on black: it comes up later
        ld a,(hl)
        cp MAXLIST
        ret nc
        inc (hl)
        ld l,a
        ld h,0
        ld a,c
        ld b,h
        ld c,l
        add hl,hl
        add hl,bc
        ld bc,P_LIST
        add hl,bc
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        ret

; a life mark: the last one that a side has left burns brighter. E = its column, 0 to 2 or 29 to 31; the outer one of three goes first
p_mark: ld a,e
        cp 1
        jr z,.mid
        cp 30
        jr z,.mid
.one:   ld a,c
        call .kind
        ld d,0
        jp mark
.mid:   push bc
        push de
        call .one
        pop de
        pop bc
        dec e                   ; the one before it: is it alone now?
        ld l,e
        ld h,high P_CACHE
        ld b,(hl)
        ld a,c
        cp 0x3A
        jr nz,.not
        ld a,b
        cp 0x3C
        ld a,3
        jr z,.last
.not:   ld a,b
        call .kind
.last:  ld d,0
        jp mark
.kind:  sub 0x3A                ; 0 none, 1 half, 2 whole -> empty, half, full: 2, 1, 0
        cp 3
        jr c,.k
        xor a
.k:     neg
        add a,2
        ret

; the text of a page: the first option and what is typed in warm, all else cold; B = 1 warm, + 2 in the text's own numbers
warm:   ld b,3
        ld a,d
        cp 12                   ; not-address: the first option's row
        jr z,letter
        ld a,e
        cp 21                   ; not-address: the keys' column
        jr nc,letter
        dec b
; character C into the cell row D, column E
letter: push bc
        push de
        ld a,c
        cp 0x3A
        jr c,.digit
        jr z,.blank
        cp 0x41
        jr nc,.abc
        cp 0x3F
        ld l,42                 ; not-address: the question mark
        jr z,.l
        ld l,48                 ; not-address: the copyright sign
        jr nc,.l
.blank: ld hl,P_CELL
        ld b,64
.z:     ld (hl),0
        inc hl
        djnz .z
        jr .draw
.abc:   cp 0x5B
        jr nc,.blank
        sub 7                   ; not-address: A follows 9
.digit: sub 0x30
        ld l,a
.l:     ld a,PARTS
        bit 1,b
        jr z,.p
        inc a
.p:     ld d,l
        ld e,64
        mul d,e
        bit 0,b
        jr z,.c
        ld hl,G_WARM
        add hl,de
        ex de,hl
.c:     call fetch
.draw:  pop de
        pop bc
        jr cell
; mark A into the cell row D, column E
mark:   push de
        ld d,a
        ld e,64
        mul d,e
        ld hl,G_MARKS
        add hl,de
        ex de,hl
        ld a,PARTS
        call fetch
        pop de
; P_CELL over the scene into the cell row D, column E
cell:   ld a,d
        rrca
        rrca
        and 7
        ld l,a
        ld a,(P_SCENE)
        add a,l
        nextreg HW_NR_MMU0 + 2,a
        ld a,LSHOW
        add a,l
        nextreg HW_NR_MMU0 + 3,a
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        or 0x40
        ld h,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld l,a
        ld de,P_CELL
        ld b,8
.y:     ld c,8
.x:     ld a,(de)
        or a
        jr nz,.g
        ld a,(hl)
.g:     inc e
        set 5,h
        ld (hl),a
        res 5,h
        inc l
        dec c
        jr nz,.x
        ld a,l
        sub 8
        ld l,a
        inc h
        djnz .y
        jp home
; 64 bytes from DE of page A to P_CELL
fetch:  nextreg HW_NR_MMU0 + 2,a
        ld hl,0x4000            ; not-address: the window of slot 2
        add hl,de
        ld de,P_CELL
        ld bc,64
        ldir
        ret

; HL = the line of cells: the first of a step up?
p_in:   ld a,l
        cp 0x45                 ; not-address: the heading's cells
        ret nz
        ld a,h
        cp 0x59                 ; not-address: their high byte
        ret nz
        ld hl,P_LEVEL
        ld a,(hl)
        or a
        jr nz,.up
        ld (P_CLEAN),a
        call fade               ; the wall's own colour first, while the text is drawn
        ld a,(P_N)
        or a
        jr z,.none
        ld b,a
        ld hl,P_LIST
.c:     push bc
        ld c,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push hl
        call warm
        pop hl
        pop bc
        djnz .c
        xor a
        ld (P_N),a
.none:  ld hl,P_LEVEL
.up:    ld a,(hl)
        cp 7
        ret nc
        inc (hl)
        inc a
; the text's colours at step A
fade:   nextreg HW_NR_MMU0 + 2,PARTS
        ld d,a
        ld e,2 * NFADE
        mul d,e
        ld hl,0x4000 + G_FADE   ; not-address: the window of slot 2
        add hl,de
        nextreg 0x43,0x10       ; Layer 2's first palette
        nextreg 0x40,NCOMMON
        ld b,NFADE
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        jp home

p_out:  ld a,l
        cp 0xE3                 ; not-address: the first cells of a step down
        ret nz
        ld a,h
        cp 0x58                 ; not-address: their high byte
        ret nz
        ld hl,P_LEVEL
        ld a,(hl)
        or a
        ret z
        dec (hl)
        dec a
        push af
        call fade
        pop af
        ret nz
        ld a,80                 ; not-address: gone: the wall where the text was, cell rows 10 to 18
        ld b,72                 ; not-address: nine rows
        call lines
        ld a,1
        ld (P_CLEAN),a
        ret

; A = the state of a serpent, 0 to 13; IYL = whose it is
p_serpent: ld c,1
        cp 4
        jr c,.quiet
        cp 10
        jr c,.k
.quiet: dec c
.k:     ld a,iyl
        cp low SITE_LOCAL_ACTOR_RECORDS
        ld hl,P_HEADS
        ld de,0x4000 + G_LEFT   ; not-address: the window of slot 2
        ld b,PARTS
        ld a,0
        jr z,.s
        inc hl
        ld de,0x4000 + G_RIGHT  ; not-address: the window of slot 2
        inc b
        ld a,256 - HEADW
.s:     ld (.x + 1),a
        ld a,(hl)
        cp c
        ret z
        ld (hl),c
        ld a,b
        nextreg HW_NR_MMU0 + 2,a
        ex de,hl
        dec c
        jr nz,.q
        ld de,HEADW * HEADH
        add hl,de
.q:     ld a,HEADY
        ld b,HEADH
.l:     push bc
        ld c,a
        rlca
        rlca
        rlca
        and 7
        add a,LSHOW
        nextreg HW_NR_MMU0 + 3,a
        ld a,c
        and 0x1F
        or 0x60
        ld d,a
.x:     ld e,0                  ; written above
        ld a,c
        ld bc,HEADW
        ldir
        inc a
        pop bc
        djnz .l
        jp home
paint_end:
        ASSERT paint_end <= 0x2000      ; not-address: a page
        ENT
        SAVEBIN "bar_yways.bin",Y_WIPE,y_end-Y_WIPE
        SAVEBIN "bar_paint.bin",0xA000,paint_end        ; not-address: PAINTPG from its start

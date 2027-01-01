; Bomb Jack (Elite, 1986, 48K): "Painted scenery", the page PAINTPG: its code runs at slot 0, called from the ways t_* in the alternate
; ROM (asm/bomb_jack_hooks.asm), and leaves through o_ret there, the next address pushed first.
;
; Layer 2 lies between the ULA and the sprites and shows the painting; the game goes on drawing its own screen underneath, so its
; memory, its registers and its pace are the original's. The paintings come from the .nxb (asm/bomb_jack_pack.asm). V_ON 0: no pack, or its
; first entry is bad: every routine here does what the build without the painting does. V_WIN 0 with V_ON 1: this place's picture is
; bad: the window is see-through, the game's own picture shows in the painted panel, sprites as without the painting.
;
; Slots 4 to 6 are borrowed: the game's code runs in slots 4 to 7 of a 48K game, pages 4, 5, 0, 1; its stack is in slot 7 and stays
; there, so an interrupt may come (the menu prints with interrupts on): 0x0038 hands it to the ROM. Slots 2 and 3 stay too.
; Every register the game reads again is kept.

        INCLUDE "bomb_jack_shared.asm"

FROW    EQU 0xF211      ; the game's row, column and colour of the character it prints
FCOL    EQU 0xF213
FATTR   EQU 0xF214
OPTION  EQU 0xF235      ; the control chosen in the menu, 0 to 3
PLAYER  EQU 0xFF61      ; 1 or 2
LIVES   EQU 0xFF73
LIVESY  EQU 0xFF74
PLACENO EQU 0xFF7F      ; 1 to 5
BLOCK   EQU 0xEDD6
L2PORT  EQU 0x123B
GS4     EQU 4           ; the game's pages
GS5     EQU 5
GS6     EQU 0
GS7     EQU 1
LAB0    EQU 0x959A      ; the score labels' graphics, 96 bytes each
LABHALF EQU 24          ; a label's right half: so many slots below its left one (no platform is a sprite then)

        ORG 0x0000
        DS 0x38,0               ; the variables V_*
        ASSERT $ == 0x38
        jp o_irq

; the speed it was called at, for a routine that began with CALL fast. A lost
        MACRO SLOW
        ld a,(V_SPD)
        nextreg 0x07,a
        ENDM
        MACRO BACK
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        nextreg 0x56,GS6
        SLOW
        pop hl
        pop de
        pop bc
        pop af
        ENDM
; on to an address, no register touched
        MACRO GOTO to
        push hl
        ld hl,to
        ex (sp),hl
        jp o_ret
        ENDM
; Z if a painted place is in the window. A lost
        MACRO INPLACE
        ld a,(V_WIN)
        dec a
        ENDM

; ==== the window is cleared: black, until the next picture is there; the sprites go ============================================
p_cls:  push af
        ld a,(V_OPEN)
        or a
        call nz,shut
        ld a,(V_ON)
        or a
        jr z,.no
        push bc
        call fast
        call black
        SLOW
        ld bc,0x123B            ; not-address: Layer 2's port: on from the first clear, or the game's own menu is seen before the painted one
        ld a,2
        out (c),a
        pop bc
        xor a
        ld (V_WIN),a
.no:    pop af
        GOTO e_cls

; the opening picture goes: the first clear after the key that ends it. The ROM has cleared the game's own below: black
shut:   push bc
        xor a
        ld (V_OPEN),a
        ld bc,0x123B            ; not-address: Layer 2's port
        out (c),a
        nextreg 0x12,LSHOW/2
        nextreg 0x43,0x10       ; the first palettes again
        pop bc
        ret

black:  nextreg 0x43,0x10       ; Layer 2's first palette; the first ones are on show
        nextreg 0x40,0
        ld b,NLIT
        call .b
        nextreg 0x40,NCURSOR    ; the panel's lit name stays
        ld b,NCURSORS
.b:     nextreg 0x44,0
        nextreg 0x44,0
        djnz .b
        ret

; 28 MHz from here on; the speed it was, which the player may have chosen, is kept for SLOW. No register changes
fast:   push af
        push bc
        ld bc,0x243B            ; not-address
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SPD),a
        pop bc
        pop af
        nextreg 0x07,3
        ret

; ==== a job of the reader's page: D = 0, E = the place; D = 1, E = the page. Interrupts are off ==================================
job:    ld (V_SP),sp
        ld sp,V_STACK
        nextreg 0x57,PACKPG
        call PACKRUN
        nextreg 0x57,GS7
        ld sp,(V_SP)
        ret

; CALL over CALL SCENERY at a level's start: HL = the scenery's list
p_plc:  push af                                 ; the place of the caller's speed, for o_plc
        push af
        ld a,(V_ON)
        or a
        jr z,.no
        push bc
        push de
        push hl
        ld a,(PLACENO)
        dec a
        ld e,a
        ld d,0
        call job
        ld bc,0x243B                            ; not-address
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld hl,9                                 ; not-address: past HL, DE, BC and AF: the high byte of the word under them
        add hl,sp
        ld (hl),a
        nextreg 0x07,3
        pop hl
        pop de
        pop bc
        pop af
        jp o_plc
.no:    pop af
        inc sp
        inc sp
        GOTO SCENERY

; the pages: CALL over LD HL,their first text. The menu's run with interrupts on, the bonus inside the interrupt routine
        MACRO PAGE number,text
        ld hl,text
        push de
        ld de,0x0100+number
        ENDM
p_p0:   PAGE 0,0xEEDE           ; the menu
        jr page
p_p1:   PAGE 1,0xF022           ; BEST BOMBERS
        jr page
p_p2:   PAGE 2,0xF067           ; WELL DONE PLAYER n
page:   push af
        ld a,(V_ON)
        or a
        jr z,page_no
        di
        push bc
        push hl
        call job
        pop hl
        pop bc
        pop af
        pop de
        ei
        jp o_ret
p_p3:   PAGE 3,0xF12F           ; the bonus
        push af
        ld a,(V_ON)
        or a
        jr z,page_no
        push bc
        push hl
        call job
        pop hl
        pop bc
page_no: pop af
        pop de
        jp o_ret

; ==== a character: JP over its plot. A = its code - 32; everything but A is loaded again behind the site ========================
p_chr:  ld c,a
        ld a,(V_ON)
        or a
        jr z,.out
        push bc
        call fast
        call char
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        nextreg 0x56,GS6
        SLOW
        pop bc
.out:   ld hl,0xEC53
        push hl
        ld a,c
        add a,a
        ld l,a
        ld h,0
        jp o_ret

char:   ld a,(FCOL)
        cp 26
        jp nc,digit
        ld a,(V_WIN)
        or a
        ret z
        dec a
        ld b,a                  ; 0: in play; 1 + n: page n
        ld a,(V_MUTE)
        or a
        ret nz
        ld a,c
        cp 96
        jr c,.known
        ld c,0
.known: ld a,b
        or a
        push af
        call z,under            ; the painting under PLAYER n START! is kept
        call colour             ; A = 0 yellow, 1 ice blue, 2 pink
        add a,PARTS
        nextreg 0x55,a
        call cell               ; DE = its first dot on Layer 2, slot 4; L = the page's number
        pop af
        jr z,.glyph             ; in play nothing was printed there before
        push bc
        ld a,l
        add a,LPLACE
        nextreg 0x56,a
        ld h,d
        ld l,e
        set 6,h                 ; slot 6
        call block8
        pop bc
        call cell
.glyph: push de
        ld d,c
        ld e,64
        mul d,e
        add de,0xA000
        ex de,hl
        pop de
; the 8 x 8 numbers at HL onto DE, CLEAR stays
glyph8: ld a,8
.r:     push af
        push de
        ld bc,8
        ld a,CLEAR
        ldirx
        pop de
        inc d
        pop af
        dec a
        jr nz,.r
        ret

; cell: the game's row and column -> DE = the first dot at slot 4 (the page mapped), L = the page's number, 0 to 5. C kept
cell:   ld a,(FROW)
        ld e,a
        rrca
        rrca
        and 7
        ld l,a
        add a,LSHOW
        nextreg 0x54,a
        ld a,e
        and 3
        add a,a
        add a,a
        add a,a
        or 0x80
        ld d,a
        ld a,(FCOL)
        add a,a
        add a,a
        add a,a
        ld e,a
        ret

; 8 lines of 8 from HL to DE, both 256 a line
block8: ld a,8
.r:     push hl
        push de
        DUP 8
        ldi
        EDUP
        pop de
        pop hl
        inc h
        inc d
        dec a
        jr nz,.r
        ret

; colour: B = 0 in play, 1 + the page -> A = which of the three alphabets
colour: ld a,b
        or a
        ret z                   ; PLAYER n START!, PLAYER n GAME OVER: yellow
        ld a,(FATTR)
        dec b
        jr z,.menu
        dec b
        jr z,.best
        dec b
        jr z,.name
        cp 0x46                 ; the bonus: how many bombs
        jr z,.yel
        cp 0x04
        jr z,.ice
.pink:  ld a,2
        ret
.name:  cp 0x47                 ; the cursor
        jr z,.pink
        cp 0x03                 ; the message; the rest is the name, the score, the headline
        jr z,.ice
.yel:   xor a
        ret
.ice:   ld a,1
        ret
.menu:  cp 0x46
        jr nz,.ice
        ld a,(OPTION)           ; the chosen control: rows 17 to 20
        add a,17
        ld b,a
        ld a,(FROW)
        cp b
        jr nz,.yel
        ld a,(FCOL)
        cp 4
        jr c,.yel
        jr .pink
.best:  cp 0x47                 ; the name entered last
        jr z,.pink
        ld a,(FROW)
        cp 11
        jr c,.yel
        rrca
        jr c,.ice
        jr .yel

; under: what PLAYER n START! will cover, once a level: 8 columns from 9 on, rows 10 and 11: lines 80 to 95 of page 2. BC kept
under:  ld a,(V_SAVED)
        or a
        ret nz
        inc a
        ld (V_SAVED),a
        push bc
        nextreg 0x54,LSHOW+2
        nextreg 0x55,PARTS+2
        ld hl,0x9000+72         ; line 80 - 64 at slot 4
        ld de,0xA000+A_SAVE
        ld a,16
.l:     push hl
        ld bc,64
        ldir
        pop hl
        inc h
        dec a
        jr nz,.l
        pop bc
        ret

; the panel's digits: rows 2 (player 1) and 20 (player 2)
digit:  sub 26
        ld b,a                  ; its place, 0 to 5
        ld a,(FROW)
        ld hl,0xA000+A_DGRND
        ld de,0xA000+A_DIGIT-16*64
        cp 2
        jr z,.on
        cp 20
        ret nz
        ld hl,0xA000+A_DGRND+48*8
        ld de,0xA000+A_DIGIT+640-16*64
.on:    nextreg 0x55,PARTS
        push de                 ; the digits, as if they began with the space
        ld a,b
        add a,a
        add a,a
        add a,a
        add hl,a
        push bc
        push hl
        call cell
        pop hl
        ld a,8
.g:     push de
        DUP 8
        ldi
        EDUP
        pop de
        inc d
        add hl,40
        dec a
        jr nz,.g
        pop bc
        pop hl
        ld a,c
        sub 16
        cp 10
        ret nc                  ; no digit: the ground alone
        push hl
        call cell
        pop hl
        push de
        ld d,c
        ld e,64
        mul d,e
        add hl,de
        pop de
        jp glyph8

; ==== the lives: CALL over LD IX,their block =====================================================================================
p_liv:  push af
        ld a,(V_ON)
        or a
        jr z,.no
        push bc
        push de
        push hl
        call fast
        call lives
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        SLOW
        pop hl
        pop de
        pop bc
.no:    pop af
        ld ix,0xF2A2
        jp o_ret

lives:  nextreg 0x55,PARTS+1
        ld a,(LIVESY)
        ld c,a
        ld hl,0xA000+A_LGRND
        cp 96
        jr c,.one
        ld hl,0xA000+A_LGRND+48*16
.one:   ld b,16
        push bc
.g:     push bc
        ld a,c
        call line
        ld e,208
        ld bc,48
        ldir
        pop bc
        inc c
        djnz .g
        pop bc
        ld a,(LIVES)
        or a
        ret z
        cp 4
        jr c,.few
        ld a,3
.few:   ld b,a
        ld e,208
.i:     push bc
        ld hl,0xA000+A_LIFE
        ld a,c
        cp 96
        jr c,.p1
        inc h
.p1:    ld b,16
.l:     push bc
        ld a,c
        call line
        push de
        ld bc,16
        ld a,CLEAR
        ldirx
        pop de
        pop bc
        inc c
        djnz .l
        pop bc
        ld a,e
        add a,16
        ld e,a
        djnz .i
        ret

; line A of Layer 2 -> D = its address' high byte at slot 4, the page mapped. BC, E, HL kept
line:   ld d,a
        swapnib
        rrca
        and 7
        add a,LSHOW
        nextreg 0x54,a
        ld a,d
        and 0x1F
        or 0x80
        ld d,a
        ret

; ==== whose turn it is: JP over JP BLOCK, the name in the panel in white ==========================================================
p_act:  push af
        ld a,(V_ON)
        or a
        jr z,.no
        push bc
        push de
        push hl
        call fast
        nextreg 0x55,PARTS+3
        ld a,(PLAYER)
        ld b,a
        ld hl,0xA000+A_NAME
        dec a
        jr nz,.a
        add hl,46*8
.a:     ld c,8                  ; not-address: line 8
        call .name
        ld hl,0xA000+A_NAME+2*46*8
        ld a,b
        cp 2
        jr nz,.b
        add hl,46*8
.b:     ld c,152
        call .name
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        SLOW
        pop hl
        pop de
        pop bc
.no:    pop af
        GOTO BLOCK
.name:  push bc
        ld b,8
.l:     push bc
        ld a,c
        call line
        ld e,209
        ld bc,46
        ldir
        pop bc
        inc c
        djnz .l
        pop bc
        ret

; ==== a platform's tile, A: CALL over CALL TILE ==================================================================================
p_tl:   push af
        INPLACE
        jr nz,.no
        pop af
        push af
        push bc
        push de
        push hl
        call fast
        cp 15
        jr nc,.x
        nextreg 0x55,PARTS+3
        ld d,a
        ld e,48
        mul d,e
        ld hl,0xA000+A_TILE
        add hl,de
        ld a,(62163)
        and 0xF8
        ld e,a
        ld a,(62165)
        ld c,a
        ld b,6
.l:     push bc
        ld a,c
        cp 192
        jr nc,.off
        call line
        push de
        ld bc,8
        ld a,CLEAR
        ldirx
        pop de
.off:   pop bc
        inc c
        djnz .l
.x:     BACK
        GOTO TILE
.no:    pop af
        GOTO e_tl

; ==== the level is shown: PLAYER n START! goes. JP over LD DE,nn ====================================================================
p_go:   push af
        ld a,(V_SAVED)
        or a
        jr z,.no
        push bc
        push hl
        xor a
        ld (V_SAVED),a
        call fast
        nextreg 0x54,LSHOW+2
        nextreg 0x55,PARTS+2
        ld de,0x9000+72
        ld hl,0xA000+A_SAVE
        ld a,16
.l:     push de
        ld bc,64
        ldir
        pop de
        inc d
        dec a
        jr nz,.l
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        SLOW
        pop hl
        pop bc
.no:    pop af
        GOTO e_go

; ==== GAME OVER: JP over LD HL,its text; for one of two players it stands under PLAYER n ===========================================
p_gov:  push af
        INPLACE
        jr nz,.no
        ld a,72                 ; not-address: line
        call plate
        pop af
        ld hl,0xC45A
        jr gvout
.no:    pop af
        GOTO e_gov
p_gv2:  push af
        INPLACE
        ld a,92                 ; not-address: line
        call z,plate
        pop af
        ld hl,0xC48F
gvout:  push hl
        ld hl,0xF11D
        jp o_ret
plate:  push bc
        push de
        call fast
        ld c,a
        nextreg 0x55,PARTS+3
        ld hl,0xA000+A_PLATE
        ld b,40
.l:     push bc
        ld a,c
        call line
        ld e,40
        ld bc,128
        ld a,CLEAR
        ldirx
        pop bc
        inc c
        djnz .l
        ld a,1
        ld (V_MUTE),a
        nextreg 0x54,GS4
        nextreg 0x55,GS5
        SLOW
        pop de
        pop bc
        ret

; ==== a score label where a bomb was: CALL over CALL PLOT, and over CALL REST when it goes ==========================================
p_lab:  push af
        call labels
        jr nz,.no
        push bc
        push de
        push hl
        call fast
        call bslot              ; B = the bomb's slot
        jr c,.x
        ld a,(XNEW)             ; its graphics, as the plot takes them: 48 further for each two dots
        and 6
        ld e,a
        ld d,48
        mul d,e
        ld hl,(GFX)
        add hl,de
        add hl,0-LAB0
        ld c,0
.d:     ld a,h
        or l
        jr z,.have
        add hl,-96
        inc c
        ld a,c
        cp 4
        jr c,.d
        jr .x                   ; no label's
.have:  ld a,c
        add a,a
        add a,a
        add a,V_LABS
        ld e,a
        ld d,0
        call spr1               ; the left half; DE = the right one's pattern, L = X, C = the palette offset
        ld a,b
        sub LABHALF
        nextreg 0x34,a
        ld a,(de)
        cp 255
        jr z,.none
        ld h,a
        ld a,l
        add a,16
        ld l,a
        call xy
        jr .x
.none:  nextreg 0x38,0
.x:     SLOW
        pop hl
        pop de
        pop bc
.no:    pop af
        GOTO PLOT

p_lbg:  push af
        call labels
        jr nz,.no
        push bc
        push de
        push hl
        call bslot
        jr c,.x
        ld a,b
        nextreg 0x34,a
        nextreg 0x38,0
        sub LABHALF
        nextreg 0x34,a
        nextreg 0x38,0
.x:     pop hl
        pop de
        pop bc
.no:    pop af
        GOTO REST
; Z if the labels are sprites here. A lost
labels: ld a,(V_LAB)
        dec a
        ret nz
        INPLACE
        ret

; ==== the game's colour cycle (menu, high scores, name entry, bonus): CALL over LD DE,nn ============================================
; the ice blue letters shine, the cursor blinks
p_cyc:  push af
        ld a,(V_WIN)
        cp 2
        jr c,.out
        push bc
        push hl
        call fast
        ld a,(V_BEAT)
        inc a
        cp SHINE*NSHINE*2
        jr c,.k
        xor a
.k:     ld (V_BEAT),a
        nextreg 0x43,0x10
        nextreg 0x40,NCURSOR
        ld hl,V_FIX+2*(NCURSOR-NFIXAT)
        ld b,2*NCURSORS
        bit 2,a
        jr z,.lit
.dark:  nextreg 0x44,0
        djnz .dark
        jr .ice
.lit:   push af
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        pop af
.ice:   ld c,0
.s:     sub SHINE
        jr c,.st
        inc c
        jr .s
.st:    ld a,c                  ; which shade comes first
        cp NSHINE
        jr c,.f
        sub NSHINE
.f:     ld c,a
        nextreg 0x40,NLETTER
        ld b,NSHINE
.i:     ld a,c
        add a,a
        add a,low (V_FIX+2*(NLETTER-NFIXAT))
        ld l,a
        ld h,high V_FIX
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        nextreg 0x44,a
        inc c
        ld a,c
        cp NSHINE
        jr c,.n
        ld c,0
.n:     djnz .i
        SLOW
        pop hl
        pop bc
.out:   pop af
        ld de,0x5800
        jp o_ret
SHINE   EQU 4                   ; not-address: calls a step
NSHINE  EQU 5                   ; not-address: shades
p_end:
        ASSERT p_end <= A_CELLS ; not-address: behind the code the colours, the stack

; Barbarian, "Enhanced colours": the painted figures as hardware sprites over the game's own scenery (games/barbarian_the_ultimate_warrior.md).
; Assembled with the base hooks, whose names it uses; its own bytes lie where a build without it has nothing it needs: PAGE1 0x2000 to
; 0x33FF (the scratch planes: with this line on the plotter is the game's own again and draws into the buffer as ever), PAGE0 from FIGCODE on.
; - x_act, where an actor's picture is chosen (SITE_LOCAL_ACTOR_PICTURE): its painting's tiles go to the half of its 32 patterns that is not on
;   show, unless they are there, and its sprites into the list, in the order the game draws: a later figure lies over an earlier one;
; - x_draw, round the game's own drawing of it: the time;
; - x_obj, where a flying or lying piece is drawn (SITE_LOCAL_OBJECT_DRAW): a head, the sorcerer's bolt; their patterns never change;
; - x_star, in place of the star a hit prints: a sprite over the figures, until the next picture;
; - x_copy, at the copier: the list goes out at the top of the frame, then the CLEAN scenery to the screen, not the buffer.
; The tables behind the code and the packed tiles come from nexclash/barbarian_the_ultimate_warrior_painted.py.
        INCLUDE "barbarian_the_ultimate_warrior_hooks.asm"

LIST    EQU 0x3200              ; not-address: MAXSPR x 5 attribute bytes
MAXSPR  EQU 50                  ; not-address: 15 + 15 + 14 + 2 are drawn at most
STARSPR EQU 127                 ; not-address: the last sprite
SPRATTR EQU 0x57                ; not-address: the sprites' attribute port
STARPAT EQU 126                 ; not-address: its pattern, behind the pieces'
PIECEPAT EQU 96                 ; not-address: the pieces' patterns, behind the actors' 3 x 32
OVERLAP EQU 0xC0                ; not-address: attribute 3: on show, a fifth byte follows

; ==== PAGE1: the ways in, from the sites ===================================================================================
        ORG 0x2000              ; not-address: PAGE1, plane 0's place
        MACRO XIN
        HLIB_SPEED_IN V_LATCH
        push af
        push bc
        push de
        push hl
        push ix
        call map0
        ENDM
        MACRO XOUT
        call unmap0
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT V_LATCH
        ENDM

; JP from SITE_LOCAL_ACTOR_PICTURE: A = the picture, IY = the record
x_act:  ld (iy + 8),a           ; the game's own first two instructions
        XIN
        call hlib_debt_open
        ld a,(iy + 8)
        call act
        ld a,HOOKPART
        call hlib_debt_close
        XOUT
        ld hl,SITE_LOCAL_ACTOR_TABLE
        jp SITE_LOCAL_ACTOR_PICTURE + 6

; the CALL at SITE_LOCAL_ACTOR_PIECES: the game's drawing of the actor into its buffer, which this line never shows, runs at 28 MHz and lasts
; as long as ever, less what x_act has just cost: so a new picture does not make its loop longer
x_draw: XIN
        call hlib_pace_open
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        call SITE_LOCAL_ACTOR_PIECES_TO
        push af
        push bc
        push de
        push hl
        push ix
        ld a,(V_LATCH)
        ld c,a
        ld a,DRAWK
        call hlib_pace_waitk
        XOUT
        ret

; JP from SITE_LOCAL_OBJECT_DRAW: IX = the record: the flying piece, or the opponent's own head, which is part of his painting
x_obj:  XIN
        call hlib_debt_open
        ld a,ixl
        cp low SITE_LOCAL_OBJECT_RECORD
        call z,obj
        ld a,HOOKPART
        call hlib_debt_close
        XOUT
        ld l,(ix + 2)
        jp SITE_LOCAL_OBJECT_DRAW + 3

; the CALL at SITE_LOCAL_STAR_PRINT: HL = the cell on the screen
x_star: XIN
        push hl
        call hlib_debt_open
        pop hl
        call star
        ld a,HOOKPART
        call hlib_debt_close
        XOUT
        ld b,0                  ; as the game's print leaves it
        ret

; JP from SITE_COPIER_ENTRY
x_copy: ld (SITE_LOCAL_COPIER_SP_SAVE),sp
        HLIB_SPEED_IN V_LATCH
        push af
        push ix
        call map0
        call hlib_pace_open
        call commit
        call unclip
        ld hl,(SITE_LOCAL_SCENERY_POINTER)
        ld de,SCENOFF + FIRSTROW * 28
        add hl,de
        xor a
        call copy_rows
        jp h_cend
x_end:
        ASSERT x_end <= LIST
; ---- what the hooks keep, as it is when the game starts
        ORG LIST + MAXSPR * 5
        ASSERT $ <= 0x33E0      ; not-address: PAGE1, the state below
        ORG 0x33E0              ; not-address: PAGE1, behind the list
state:
W_SEEN: db 0                    ; bit n: actor n (3: the piece) is in the list
W_NUM:  db 0                    ; sprites in the list
W_LAST: db 0                    ; sprites on show
W_AT:   dw LIST                 ; the list's end
W_WHO:  db 0                    ; the actor, 0 to 2
W_PIC:  db 255, 255, 255, 255, 255, 255 ; the picture in each half of each actor's patterns: none yet
W_SHOW: db 0, 0, 0              ; the half on show
W_HALF: db 0, 0, 0              ; the half of the list
W_X:    dw 0                    ; the figure's place across + 32
W_Y:    db 0                    ; down + 32
W_B2:   db 0                    ; palette offset * 16, turned round * 8
W_PAT:  db 0                    ; the next sprite's pattern
W_WM:   db 0                    ; the figure's width - 16
W_STAR: db 0                    ; 1: the star is on show
state_end:
SCENOFF EQU 0x03F0              ; not-address: the scenery's first row of the buffer, from its pointer on

; ==== PAGE0, behind the base's part =======================================================================================
        ORG 0x4000 + FIGCODE    ; not-address: assembled here, for slot 0
        DISP FIGCODE
; ---- once, before the game runs: the tiles unpacked, the sprites' colours, the patterns that stay
fig_start: jp init

; A = the picture, IY = the record
act:    ld c,a
        ld a,iyl
        ld b,0
        sub low SITE_LOCAL_ACTOR_RECORDS
        jr z,.who
        inc b
        cp SITE_LOCAL_ACTOR_RECORD_SIZE
        jr z,.who
        inc b
.who:   ld a,b
        ld (W_WHO),a
        call seen
        ld a,(W_WHO)
        ld e,a
        ld d,PICS * 2
        mul d,e
        ld hl,figtab
        add hl,de
        ld a,c
        add hl,a
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret z                   ; a picture without a painting: none is known
; HL = the figure: tiles, palette offset * 16, width - 16, then left and top as it is, left and top turned round (top + 32), then the tiles
        ld a,(hl)
        ld (.count + 1),a
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld (W_WM),a
        inc hl
        bit 0,(iy + 2)
        jr z,.st
        set 3,b                 ; turned round: the sprites mirrored
        inc hl
        inc hl
.st:    ld a,b
        ld (W_B2),a
        ld e,(hl)               ; left, signed
        ld a,e
        rla
        sbc a,a
        ld d,a
        inc hl
        ld a,(hl)
        ld (W_Y),a
        inc hl
        bit 3,b
        jr nz,.tu
        inc hl
        inc hl
.tu:    push hl
        ld l,(iy + 3)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld (W_X),hl
        pop hl                  ; HL = the tiles
; which half of the actor's patterns
        push hl
        ld a,(W_WHO)
        ld hl,W_SHOW
        add hl,a
        ld b,(hl)               ; the half on show
        call .picat
        cp c
        jr z,.have              ; it is that picture still
        ld a,b
        xor 1
        ld b,a
        call .picat
        cp c
        jr z,.have
        ld (hl),c
        call .base
        pop hl
        push hl
        call upload
.have:  ld a,(W_WHO)
        ld hl,W_HALF
        add hl,a
        ld (hl),b
        call .base
        ld (W_PAT),a
        pop hl
.count: ld b,0                  ; written above
.tile:  push bc
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push hl
        rrca
        rrca
        and 0x3F                ; row * 8 + column
        ld e,a
        and 7
        swapnib
        ld c,a                  ; 16 * column
        ld a,e
        and 0x38
        add a,a                 ; 16 * row
        ld b,a
        ld a,(W_Y)
        add a,b
        ld (.y + 1),a
        ld a,(W_B2)
        and 8
        ld a,c
        jr z,.nt
        ld a,(W_WM)
        sub c
.nt:    ld e,a                  ; signed: -16 to 64
        rla
        sbc a,a
        ld d,a
        ld hl,(W_X)
        add hl,de
        ld a,h
        and 1
        ld b,a
        ld a,(W_B2)
        or b
        ld c,a
        ld a,l
.y:     ld b,0                  ; written above
        ld hl,W_PAT
        ld e,(hl)
        inc (hl)
        call put
        pop hl
        pop bc
        djnz .tile
        ret
; the picture in half B of the actor's patterns -> A, its place HL
.picat: ld a,(W_WHO)
        add a,a
        add a,b
        ld hl,W_PIC
        add hl,a
        ld a,(hl)
        ret
; the first pattern of half B: 32 * actor + 16 * half -> A
.base:  ld a,(W_WHO)
        add a,a
        add a,b
        swapnib
        ret

; a sprite at the end of the list: A = X low, B = Y, C = the third byte, E = its pattern
put:    ld d,a
        ld hl,W_NUM
        ld a,(hl)
        cp MAXSPR
        ret nc
        inc (hl)
        ld hl,(W_AT)
        ld (hl),d
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        srl e
        ld a,e
        ld e,0x80               ; 4 bits a dot
        jr nc,.ev
        ld e,0xC0               ; the second half of the slot
.ev:    or OVERLAP
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (W_AT),hl
        ret

; actor A (3: the piece) comes into the list. Is it there already, a new picture has begun and the last was never shown: from the start
seen:   ld b,a
        inc b
        ld a,1
        jr .d
.s:     add a,a
.d:     djnz .s
        ld e,a
        ld hl,W_SEEN
        and (hl)
        call nz,fresh
        ld a,(W_SEEN)
        or e
        ld (W_SEEN),a
        ret
fresh:  xor a
        ld (W_SEEN),a
        ld (W_NUM),a
        ld hl,LIST
        ld (W_AT),hl
        ret

; the tiles at HL to the patterns from A on; .count of act = how many. AF, DE, HL lost
upload: push bc
        rrca                    ; an even pattern: the first half of slot A / 2
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(act.count + 1)
        ld b,a
.t:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld a,d                  ; bits 9 and 8 of the tile, then its row and column
        and 3
        ld l,a
        ld a,e
        rlca
        rlca
        and 3
        ld h,a
        ld a,l
        add a,a
        add a,a
        or h
        add a,TILES             ; 64 tiles a page
        nextreg HW_NR_MMU0 + 2,a
        ld a,e
        and 0x3F
        rrca
        ld h,a
        ld a,0
        rra
        ld l,a
        res 7,h
        set 6,h                 ; slot 2 + 128 * (tile and 63)
        ld bc,128 * 256 + 0x5B  ; not-address: a tile, to the sprites' pattern port
        otir
        pop hl
        pop bc
        djnz .t
        nextreg HW_NR_MMU0 + 2,10       ; not-address: the page of the game's screen
        pop bc
        ret

; IX = the flying piece's record
obj:    ld a,3
        call seen
        ld l,(ix + 2)
        ld h,(ix + 3)
        ld c,(hl)               ; the piece
        ld hl,pieces
.f:     ld a,(hl)
        inc a
        ret z                   ; none of the painted ones
        dec a
        cp c
        jr z,.is
        add hl,8                ; not-address: a record
        jr .f
; a piece's record: its number, sprites, first pattern, palette offset * 16, left, left turned round, top + 32 + 92, width - 16
.is:    inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld (W_PAT),a
        inc hl
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        bit 0,(ix + 0)
        jr z,.st
        or 8
        ld e,(hl)
.st:    inc hl
        ld (W_B2),a
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (W_WM),a
        push de
        ld l,(ix + 6)           ; its place in the buffer: 32 bytes a row
        ld h,(ix + 7)
        ld a,l
        and 0x1F
        add a,a
        add a,a
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl               ; 8 * column
        ex de,hl
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,h
        sub high SITE_BUFFER_BASE
        add a,a
        add a,a
        add a,a
        or c                    ; the row
        pop hl                  ; H = top, L = left
        add a,h
        ld (W_Y),a
        ld h,0
        add hl,de
        ld de,32
        add hl,de
        ld (W_X),hl
        ld c,0
.sp:    push bc
        ld a,(W_B2)
        and 8
        ld a,c
        jr z,.nt
        ld a,(W_WM)
        sub c
.nt:    ld e,a
        rla
        sbc a,a
        ld d,a
        ld hl,(W_X)
        add hl,de
        ld a,h
        and 1
        ld c,a
        ld a,(W_B2)
        or c
        ld c,a
        ld a,(W_Y)
        ld b,a
        ld a,l
        ld hl,W_PAT
        ld e,(hl)
        inc (hl)
        call put
        pop bc
        ld a,c
        add a,16
        ld c,a
        djnz .sp
        ret

; the star of a hit, at once: the game prints it at once, too. HL = its cell on the screen; its painting is 16 x 16, the cell in the middle.
; The game makes the cell's ink red for its star; the scenery keeps its colour here
star:   ld a,l
        and 0x1F
        add a,a
        add a,a
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        ld bc,32 - 4
        add hl,bc
        ex de,hl                ; DE = X
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or c
        add a,32 - 4
        ld h,a
        ld a,STARSPR
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        out (0x57),a            ; not-address: the sprites' attribute port
        ld a,h
        out (SPRATTR),a
        ld a,d
        or STARSET * 16
        out (SPRATTR),a
        ld a,OVERLAP | STARPAT / 2
        out (SPRATTR),a
        ld a,0x80 | (STARPAT & 1) << 6
        out (SPRATTR),a
        ld a,1
        ld (W_STAR),a
        ld hl,(SITE_LOCAL_STAR_CELL)
        ld a,(hl)
        and 0xF8
        ld (hl),a
        ret

; the list to the sprites, those of the last picture off
commit: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(W_NUM)
        ld e,a
        or a
        jr z,.no
        add a,a
        add a,a
        add a,e
        ld b,a
        ld c,SPRATTR
        ld hl,LIST
        otir
.no:    ld hl,W_LAST
        ld a,(hl)
        ld (hl),e
        sub e
        jr z,.st
        jr c,.st
        ld b,a
.off:   xor a
        out (SPRATTR),a
        out (SPRATTR),a
        out (SPRATTR),a
        ld a,0x40               ; off, a fifth byte follows
        out (SPRATTR),a
        xor a
        out (SPRATTR),a
        djnz .off
.st:    ld hl,W_STAR
        ld a,(hl)
        or a
        jr z,.half
        ld (hl),0
        nextreg 0x34,STARSPR
        nextreg 0x38,0
.half:  ld hl,W_HALF
        ld de,W_SHOW
        ldi
        ldi
        ldi
        jp fresh

; ---- before the game runs. Slots 2 to 5 are used and given back; the stack is the stub's, at slot 7
init:   ld b,4
        ld a,HW_NR_MMU0 + 2
.sv:    push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in e,(c)
        pop bc
        ld d,a
        push de
        inc a
        djnz .sv
        ld a,7
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
        ld hl,packs             ; the page and place of each stream
        ld a,TILES
        ld b,NPACK
.un:    push bc
        push af
        nextreg HW_NR_MMU0 + 3,a
        ld a,(hl)
        inc hl
        nextreg HW_NR_MMU0 + 4,a
        inc a
        nextreg HW_NR_MMU0 + 5,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        ld de,0x6000            ; not-address: the window of slot 3
        call f.dzx0
        pop hl
        pop af
        inc a
        pop bc
        djnz .un
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colset
        ld b,0
.pal:   ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .pal
        ld a,NSTAY              ; the pieces and the star: tiles that are always there
        ld (act.count + 1),a
        ld hl,stay
        ld a,PIECEPAT
        call upload
        ld a,1
        ld (act.count + 1),a
        ld a,STARPAT
        call upload
        nextreg HW_NR_MMU0 + 2,10       ; not-address: put back below, too
        pop af
        nextreg 0x07,a
        ld b,4
.rs:    pop de
        ld a,d
        ld (.nr + 2),a
        ld a,e
.nr:    nextreg HW_NR_MMU0,a    ; written above
        djnz .rs
        ret

        MODULE f
        INCLUDE "lib/dzx0.inc"
        ENDMODULE
; ---- the tables: nexclash/barbarian_the_ultimate_warrior_painted.py writes them from here on: the streams, the pieces, the tiles that stay, the colours, the figures
PICS    EQU 116                 ; not-address: pictures 0 to 115
NPACK   EQU 16                  ; not-address: streams, a page of tiles each
NSTAY   EQU 20                  ; not-address: tiles of the pieces, two for each of ten
STARSET EQU 13                  ; not-address: the star's colours
packs:  ds NPACK * 3
pieces: ds 10 * 8 + 1
stay:   ds NSTAY * 2 + 2        ; and the star's
colset: ds 512
figtab: ds 3 * PICS * 2
figs:
f_end:
        ENT
        SAVEBIN "bar_ways.bin",0x2000,x_end-0x2000              ; not-address: PAGE1 from its start
        SAVEBIN "bar_state.bin",state,state_end-state
        SAVEBIN "bar_figs.bin",0x4000+FIGCODE,f_end-FIGCODE     ; not-address: PAGE0 from FIGCODE

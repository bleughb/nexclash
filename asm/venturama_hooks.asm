; Venturama (Your Sinclair, 1992, 48K) - player, creatures and raft as hardware sprites that glide (games/venturama.md).
; Every game address is a SITE_* name (docs/sites/venturama.json), hardware values are HW_*.
; The game is compiled BASIC and prints its figures as characters, a whole cell a step. Here:
; - e_print (over CALL print): the ROM prints the same character from a font of zeros: the same work and time, the same colours,
;   an empty cell. e_ply, e_mon, e_raft: a figure has been printed: its new place and picture.
; - e_isr (ROM 0x0038): once a frame, above the picture, every sprite goes on towards its place and is written.
; - e_lift: the lift scrolls its shaft up a line: the player's sprite with it. e_clear: a room goes, all sprites with it.
;   e_fade: the screen fades through the inks: the sprites too. e_page: the screen is cleared: all sprites go.
; - Cells whose colour is bright and not white hide the player in the original (it does not print him there): the same cells are
;   cut out of his sprite (cover).
; The stubs live in alt ROM image 1, the work in a page of its own, mapped into slot 3 inside a hook only. Interrupts stay on.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HPAGE   EQU 25          ; not-address: Next page of the hooks' code and variables
GAMEP3  EQU 11          ; not-address: the game's own page in slot 3
PATPAGE EQU 26          ; not-address: Next page of the patterns, 128 bytes each
NPAT    EQU 55          ; patterns sent at the start: 17 + 16 + 16 pictures, raft 2 x 3
PATRAFT EQU 49          ; first pattern of the raft
PATCUT  EQU 56          ; the player's with cells cut out, an even number
WAIT    EQU 3           ; interrupts the first half of a creature waits for the second
GLIDE   EQU 7           ; frames a step takes: two more than lie between two steps of a walk (5 on average): a late one finds him moving
SPR     EQU 32          ; the sprite border
FONT0   EQU 0x3AE0      ; not-address: 544 zeros in the ROM image: 68 empty characters
; what a hook costs the game, 256 = 1,070 T: the interrupt, a sprite written, his cells cut, a figure's new place, a slow print
D_ISR   EQU 148
D_SHOW  EQU 40
D_CUT   EQU 400
D_PLACE EQU 128
D_PRINT EQU 78
NENT    EQU 7           ; 5 pieces of creatures, the raft, the player
; a record
E_ON    EQU 0           ; on show
E_X     EQU 1           ; where the sprite is, pixels
E_Y     EQU 2
E_GX    EQU 3           ; where it goes
E_GY    EQU 4
E_N     EQU 5           ; frames left to get there
E_PAT   EQU 7           ; its pattern
E_PAL   EQU 8           ; palette offset << 4
E_DIRTY EQU 9           ; to be written
E_SPR   EQU 10          ; its first hardware sprite
E_CNT   EQU 11          ; how many

        ORG 0x386E
; R goes back as the original leaves it: read at the start (A, off the stack at the end), then plus a hook's own constant: what the
; displaced code adds less what the stub fetches outside the two (K_*, modulo 128; the verify compares R at every hook)
; An interrupt that comes inside a hook, between the reading and the writing, is not counted in R: neither the game nor the ROM reads R.
        MACRO R_OUT delta
        pop af
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        add a,delta
        and 0x7F
        or c
        ld r,a
        ENDM
; the same for a hook whose way is always the same: less what it fetches itself. HL and AF lost
        MACRO R_LESS delta
        ld a,r
        ld l,a
        and 0x80
        ld h,a
        ld a,l
        add a,delta
        and 0x7F
        or h
        ld r,a
        ENDM
; the ROM leaves the last line of the character it printed in A' (F' = its flags): HL = the game's CHARS, A = the character
        MACRO LAST_LINE
        push de
        ld e,a
        ld d,8
        mul d,e
        add hl,de
        pop de
        ld a,l
        or 7
        ld l,a
        ld a,(hl)
        or a
        ex af,af'
        ENDM
K_ISR   EQU 112                 ; not-address: modulo 128
K_FAST  EQU 73                 ; not-address: the same
K_SLOW  EQU 90                 ; not-address: the same
K_MON   EQU 112                 ; not-address: the same
K_PLY   EQU 112                 ; not-address: the same
K_RAFT  EQU 112                 ; not-address: the same
K_STR   EQU 115                 ; not-address: the same
K_GONE  EQU 111                 ; not-address: the same
K_FADE  EQU 112                 ; not-address: the same
K_LD    EQU 111                 ; not-address: the same

; ---- once a frame: JP from ROM 0x0038 over PUSH AF / PUSH HL / the first byte of LD HL,(FRAMES) ----------------------------
; It may come inside another hook: the page in slot 3 and the selected register go back as they were.
e_isr:  push af
        push hl
        push bc
        push de
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld a,r
        push af
        ld a,0x53               ; not-address: a register's number
        out (c),a
        inc b
        in a,(c)
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x53,HPAGE
        call p_isr
        HLIB_SPEED_OUT_SP
        pop af
        nextreg 0x53,a
        R_OUT K_ISR
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        pop de
        pop bc
        ld hl,(HW_FRAMES)
        jp 0x003D

; ---- figure.print.* (CALL over CALL print): A = the character ---------------------------------------------------------------
e_print:
        push hl
        push af
        nextreg 0x53,HPAGE
        ld hl,(v_debt)          ; what the hooks have cost, 256 = what a print at 28 MHz saves
        inc h
        dec h
        jr z,.slow
        dec h
        ld (v_debt),hl
        nextreg 0x53,GAMEP3
        push bc
        ld l,a
        HLIB_SPEED_IN_SP
        ld a,l
        ld hl,(HW_CHARS)
        push hl
        ld hl,FONT0 - 0x20*8    ; not-address: a figure's first character is 0x20
        ld (HW_CHARS),hl
        call SITE_LOCAL_CHAR_PRINT
        pop hl
        ld (HW_CHARS),hl
        LAST_LINE
        HLIB_SPEED_OUT_SP
        pop bc
        R_LESS K_FAST
        pop af
        pop hl
        ret
.slow:  add hl,D_PRINT
        ld (v_debt),hl
        nextreg 0x53,GAMEP3
        ld hl,(HW_CHARS)
        push hl
        ld hl,FONT0 - 0x20*8    ; not-address: as above
        ld (HW_CHARS),hl
        call SITE_LOCAL_CHAR_PRINT
        pop hl
        ld (HW_CHARS),hl
        LAST_LINE
        R_LESS K_SLOW
        pop af
        pop hl
        ret
; the first cell of a creature's piece: its sprite is there before the cells under it go empty
e_mon:  call h_mon
        jp e_print
; the player is printed (CALL over CALL ROM 0x0D4D)
e_ply:  call h_ply
        jp 0x0D4D
; the raft's string (CALL over CALL string): DE = the string, BC its length
e_raft: call h_raft
        push hl
        ld hl,(HW_CHARS)
        push hl
        ld hl,FONT0 - 0x78*8    ; not-address: the raft's first character
        ld (HW_CHARS),hl
        call SITE_LOCAL_STRING_PRINT
        pop hl
        ld (HW_CHARS),hl
        push af                 ; (the raft's last line is empty: A' is right as it is)
        R_LESS K_STR
        pop af
        pop hl
        ret
; a creature is tamed (CALL over CALL string, which draws the picture of the scenery in its place): that first, then the sprite off
e_gone: call SITE_LOCAL_STRING_PRINT
        call h_gone
        ret
; ---- CALLs over LD HL,routine ------------------------------------------------------------------------------------------------
e_lift: call h_lift
        ld hl,SITE_LOCAL_SCROLL_ENTRY
        ret
e_clear:
        call h_clear
        ld hl,SITE_LOCAL_WINDOW_ENTRY
        ret
; the whole screen is cleared (CALL over CALL ROM 0x0D6B)
e_page: call h_page
        jp 0x0D6B
e_fade: call h_fade
        ld hl,SITE_LOCAL_WINDOW_ENTRY
        ret
; the work of all these, in the hooks' page (table work there); every register kept
h_mon:  push af
        xor a
        jr hook
h_ply:  push af
        ld a,4
        jr hook
h_raft: push af
        ld a,8
        jr hook
h_gone: push af
        ld a,12
        jr hook
h_lift: push af
        ld a,16
        jr hook
h_clear:
        push af
        ld a,20
        jr hook
h_page: push af
        ld a,28
        jr hook
h_fade: push af
        ld a,24
hook:   push bc
        push de
        push hl
        ld l,a
        ld a,r
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x53,HPAGE
        call p_hook             ; E = the constant for R
        nextreg 0x53,GAMEP3
        HLIB_SPEED_OUT_SP
        R_OUT e
        pop hl
        pop de
        pop bc
        pop af
        ret
rom_end:
        ASSERT rom_end <= FONT0 - 20    ; the stub's register block comes between

; ==== the hooks' page, slot 3 =============================================================================================
        ORG 0x6000              ; not-address: the hooks' own page, slot 3
page:
v_ent:                          ; the records, 16 bytes each
        DUP 5
        ds E_SPR
        db 3 + ($ - v_ent) / 16, 1
        ds 4
        EDUP
        ds E_SPR
        db 0,3                  ; the raft: sprites 0-2, behind the rest
        ds 4
        ds E_SPR
        db 8,1                  ; the player
        ds 4
v_busy: db 0                    ; a hook is at the records: the interrupt lets them be
v_ride: db 0                    ; the picture on show stays as it is: a lift ride, the fade
v_cut:  db 0                    ; the player's pattern on show
v_glide: db 1                   ; 0: whole steps, as in the original (an option of the build)
v_cov:  ds 3                    ; for three rows of cells: bits 0-2 = the cells that hide him
v_msk:  ds 8
v_debt: dw 0
v_was:  ds 3                    ; v_cov as his sprite was cut last
v_same: db 0                    ; v_cov is set already
v_wait: db 0                    ; interrupts the first half still waits for the second
v_half: ds 4                    ; the first half of a creature: its place, pattern and palette
PLY     EQU v_ent + 96          ; not-address: the player's record
RAFT    EQU v_ent + 80          ; not-address: the raft's
        ASSERT low v_ent == 0

; ---- once a frame -----------------------------------------------------------------------------------------------------------
p_isr:  ld a,(v_busy)
        or a
        ret nz
        push ix
        ld ix,v_ent
        ld a,(v_wait)
        or a
        jr z,.e
        dec a
        ld (v_wait),a
        jr nz,.e
        call half               ; the second half has not come (he was lost at the first): this one is shown alone
        xor a
        ld (v_busy),a
.e:     ld a,(ix+E_ON)
        or a
        jr z,.n
        ld a,(ix+E_N)
        or a
        jr z,.s
        ld a,(ix+E_GX)
        sub (ix+E_X)
        call part
        add a,(ix+E_X)
        ld (ix+E_X),a
        ld a,(ix+E_GY)
        sub (ix+E_Y)
        call part
        add a,(ix+E_Y)
        ld (ix+E_Y),a
        dec (ix+E_N)
        jr .w
.s:     ld a,(ix+E_DIRTY)
        or a
        jr nz,.w
        ld a,ixl                ; standing still: has a cell of his changed its colour (a thing drawn over him)?
        cp low PLY
        jr nz,.n
        ld a,(v_ride)
        or a
        jr nz,.n
        call covbits            ; more cells may hide him; one that opens again waits for his next print, as in the original
        ld hl,(v_was)
        ld de,(v_cov)
        ld a,l
        or e
        ld e,a
        ld a,h
        or d
        ld d,a
        ld (v_cov),de
        ld a,(v_was + 2)
        ld h,a
        ld a,(v_cov + 2)
        or h
        ld (v_cov + 2),a
        ld a,1
        ld (v_same),a
        ld hl,(v_was)
        or a
        sbc hl,de
        jr nz,.w
        ld hl,v_was + 2
        ld a,(v_cov + 2)
        cp (hl)
        jr nz,.w
        xor a
        ld (v_same),a
        jr .n
.w:     call show
.n:     ld de,16
        add ix,de
        ld a,ixl
        cp low (v_ent + NENT*16)
        jp nz,.e
        pop ix
        ld hl,(v_debt)          ; with a limit: a menu prints no figure for a long time
        ld a,h
        cp 16
        ret nc
        add hl,D_ISR
        ld (v_debt),hl
        ret

; A = the way left, signed -> this frame's part of it, one E_Nth, rounded
part:   or a
        ret z
        ld c,0
        jp p,.p
        neg
        inc c
.p:     cp 25
        jr c,.q
        ld a,24
.q:     add a,a
        add a,a
        add a,a
        add a,(ix+E_N)
        ld l,a
        ld h,high steps
        jr nc,.r
        inc h
.r:     dec hl
        ld a,(hl)
        bit 0,c
        ret z
        neg
        ret

; the record's sprites as it says
show:   ld (ix+E_DIRTY),0
        ld hl,(v_debt)
        add hl,D_SHOW
        ld (v_debt),hl
        ld d,(ix+E_PAT)
        ld a,ixl
        cp low PLY
        jr nz,.k
        ld a,(v_ride)
        or a
        call z,cover
        ld a,(v_cut)
        ld d,a
.k:     ld e,(ix+E_CNT)
        ld b,(ix+E_SPR)
        ld a,(ix+E_X)
        add a,SPR
        ld l,a
        ld a,0
        adc a,(ix+E_PAL)
        ld c,a                  ; L, C = the column with its ninth bit, C the palette too
.l:     ld a,b
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,(ix+E_Y)
        add a,SPR
        nextreg 0x36,a
        ld a,c
        nextreg 0x37,a
        ld a,d
        rrca
        and 0x80
        rrca
        or 0x80                 ; 4 bits a pixel, the odd half of the slot
        nextreg 0x39,a
        ld a,d
        srl a
        or 0xC0
        nextreg 0x38,a
        inc d
        inc b
        ld a,l
        add a,16
        ld l,a
        jr nc,.x
        inc c
.x:     dec e
        jr nz,.l
        ret

; ---- a new place (the caller frees v_busy when all is written): IX = the record, D = line, E = column, C = pattern, B = palette offset << 4 ----------------------------------
place:  ld a,1
        ld (v_busy),a
        ld (ix+E_PAT),c
        ld (ix+E_PAL),b
        ld a,(ix+E_ON)
        or a
        jr z,.jump
        ld a,(v_glide)
        or a
        jr z,.jump
        ld a,e
        sub (ix+E_GX)
        ld h,a
        ld a,d
        sub (ix+E_GY)
        ld l,a
        or h
        jr z,.same              ; the same place, another picture perhaps
        ld a,h
        add a,8                 ; more than a cell away: not a step
        cp 17
        jr nc,.jump
        ld a,l
        add a,8
        cp 17
        jr nc,.jump
        ld (ix+E_N),GLIDE
        jr .go
.jump:  ld (ix+E_X),e
        ld (ix+E_Y),d
        ld (ix+E_N),0
.go:    ld (ix+E_GX),e
        ld (ix+E_GY),d
.same:  ld a,(ix+E_ON)
        ld (ix+E_ON),1
        ld (ix+E_DIRTY),1
        or a
        call z,show             ; new: on show at once, whatever line the beam is on, before the game's own picture of it goes
        ld hl,(v_debt)
        add hl,D_PLACE
        ld (v_debt),hl
        ret

; L = 4 * the hook's number, DE as the game has it -> E = its constant for R
p_hook: ld h,high work
        ld a,(hl)
        inc l
        push hl
        ld h,(hl)
        ld l,a
        call .go
        pop hl
        inc l
        ld e,(hl)
        ret
.go:    jp (hl)

p_ply:  push ix
        ld ix,PLY
        xor a
        ld (v_ride),a
        ld a,(SITE_LOCAL_PICTURE)
        sub 0x20                ; pictures of four characters each
        rrca
        rrca
        and 31
        ld c,a
        ld b,0x70               ; dark white
        ld a,(SITE_LOCAL_PLAYER_COLUMN)
        call eight
        ld e,a
        ld a,(SITE_LOCAL_PLAYER_ROW)
        call eight
        ld d,a
placed: call place
placed2: pop ix
        xor a
        ld (v_busy),a
        ret
eight:  add a,a
        add a,a
        add a,a
        ret

; a creature's piece, its first cell about to be printed: the ROM's print position is that cell
p_mon:  ld a,(SITE_LOCAL_PIECE_NUMBER)
        dec a
        cp 5
        ret nc
        push ix
        ld ix,v_ent
        swapnib
        ld ixl,a
        ld a,(SITE_LOCAL_PICTURE)
        sub 0x20                ; as for the player
        rrca
        rrca
        and 31
        add a,17                ; the first font's pictures
        ld c,a
        ld a,(HW_CHARS + 1)
        cp high SITE_LOCAL_FONT_TWO
        jr nz,.f
        ld a,c
        add a,16
        ld c,a
.f:     ld a,(HW_ATTR_T)        ; the ink the game has just set, dark or bright (bit 6)
        bit 6,a
        res 3,a
        jr z,.g
        set 3,a
.g:     swapnib
        and 0xF0
        ld b,a
        ld hl,(SITE_LOCAL_SYS_PLACE)
        ld a,l
        and 31
        call eight
        ld e,a
        ld a,l
        and 0xE0
        rrca
        rrca
        ld l,a
        ld a,h
        and 0x18
        call eight
        or l
        ld d,a
        ld a,(HW_CHARS + 1)     ; the creatures of the second font are two halves: they set off together, when the second is here
        cp high SITE_LOCAL_FONT_TWO
        jp nz,placed
        ld a,ixl
        or a                    ; 0: the first record
        jr nz,.two
        ld a,(ix+E_ON)
        or a
        jp z,placed             ; not on show yet: at once
        ld (v_half),de
        ld (v_half + 2),bc
        pop ix
        ld a,WAIT
        ld (v_wait),a
        ret
.two:   ld a,(v_wait)
        or a
        jp z,placed             ; the first is there already
        push de
        push bc
        ld ix,v_ent
        call half
        xor a
        ld (v_wait),a
        pop bc
        pop de
        ld ix,v_ent + 16        ; not-address: the second record
        jp placed
half:   ld de,(v_half)
        ld bc,(v_half + 2)
        jp place

; the raft: DE = its string, one of two pictures
p_raft: push ix
        ld ix,RAFT
        ld c,PATRAFT
        ld a,e
        cp low SITE_LOCAL_RAFT_STRING_ONE
        jr z,.a
        ld c,PATRAFT + 3
.a:     ld b,0x30               ; dark magenta
        ld a,(SITE_LOCAL_RAFT_COLUMN)
        call eight
        ld e,a
        ld d,13*8               ; its row, fixed in the game's code
        jp placed

; the shaft (columns 14-17) goes one line up, the player with it
p_lift: ld a,(PLY + E_ON)
        or a
        ret z
        ld a,(PLY + E_GX)
        sub 14*8
        cp 2*8 + 1
        ret nc
        ld a,1
        ld (v_busy),a
        ld (PLY + E_DIRTY),a
        ld a,(v_ride)
        or a
        jr nz,.on
        push ix                 ; it begins: he is at his place, cut as he was printed there
        ld ix,PLY
        ld hl,(PLY + E_GX)
        ld (PLY + E_X),hl
        ld (ix+E_N),0
        call cover
        pop ix
        ld a,1
        ld (v_ride),a
.on:    ld hl,PLY + E_Y
        dec (hl)
        ld hl,PLY + E_GY
        dec (hl)
        xor a
        ld (v_busy),a
        ret

; the creature's sprites go: DE = the end of the string just printed: the beast's (the first two pieces) or this piece's
p_gone: xor a
        ld (v_wait),a
        ld a,e
        cp low (SITE_LOCAL_BEAST_STRING + 8)
        jr nz,.one
        xor a
        call .off
        ld a,1
        jr .off
.one:   ld a,(SITE_LOCAL_PIECE_NUMBER)
        dec a
        cp 5
        ret nc
.off:   ld e,a
        swapnib
        ld l,a
        ld h,high v_ent
        xor a
        ld (hl),a               ; one byte: the interrupt sees the record on or off
        ld a,e
        add a,3
        nextreg 0x34,a
        nextreg 0x38,0
        ret

; everything off, at once
p_clear:
        ld a,1
        ld (v_busy),a
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 9
        jr nz,.h
        ld b,NENT
        ld hl,v_ent + E_ON
        ld de,16
.z:     ld (hl),0
        add hl,de
        djnz .z
        xor a
        ld (v_ride),a
        ld (v_wait),a
        ld (v_busy),a
        ret

; the whole window takes ink 7 .. 0 in turn: the figures too; with ink 0 they are black on black and still there: the last
; life's end fades three times over, and the figures come back with ink 7 each time. The clearing of the screen takes them off
p_fade: ld a,(SITE_LOCAL_WINDOW_ENTRY + 1)
        and 7
        or 8
        swapnib
        ld c,a
        ld a,1
        ld (v_busy),a
        push ix
        ld ix,v_ent
        ld b,NENT
.e:     ld (ix+E_PAL),c
        ld a,(ix+E_ON)
        or a
        jr z,.n
        push bc
        call show
        pop bc
.n:     ld de,16
        add ix,de
        djnz .e
        pop ix
        ld a,1                  ; the first step still saw the room's own colours: his cut stays
        ld (v_ride),a
        xor a
        ld (v_busy),a
        ret

; ---- the player's pattern without the cells that hide him -> v_cut -------------------------------------------------------------
; The original looks at a cell's colour and prints him only where it is 0-63 or 71.
cover:  ld a,(v_same)
        or a
        call z,covbits
        xor a
        ld (v_same),a
        ld hl,(v_cov)
        ld (v_was),hl
        ld a,(v_cov + 2)
        ld (v_was + 2),a
        or l
        or h
        ld a,(ix+E_PAT)
        jr nz,cutout
        ld (v_cut),a
        ret
; -> v_cov, B = his column, C = his line
covbits:
        ld a,(ix+E_Y)
        ld l,a
        and 0xF8
        ld h,0
        ld c,l                  ; C = line
        ld l,a
        add hl,hl
        add hl,hl               ; row * 32
        ld a,(ix+E_X)
        ld b,a                  ; B = column of pixels
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ld a,h
        add a,high HW_ATTR
        ld h,a
        ld de,v_cov
.row:   push de
        push hl
        ld d,0                  ; this row's bits
        ld e,1
.col:   ld a,(hl)
        cp 64
        jr c,.see
        cp 71
        jr z,.see
        ld a,d
        or e
        ld d,a
.see:   inc l
        ld a,l
        and 31
        jr z,.rx                ; the screen ends
        sla e
        bit 3,e
        jr nz,.rx
        bit 2,e
        jr z,.col
        ld a,b                  ; a third column only between two cells
        and 7
        jr nz,.col
.rx:    ld a,d
        pop hl
        pop de
        ld (de),a
        inc e
        ld a,l
        add a,32
        ld l,a
        jr nc,.nh
        inc h
.nh:    ld a,e
        cp low (v_cov + 3)
        jr nz,.row
        ld a,c
        and 7
        jr nz,.t
        ld (v_cov + 2),a        ; no third row
.t:     ld a,c                  ; rows from line 128 on are no room
        cp 121
        jr c,.u
        xor a
        ld (v_cov + 1),a
        ld (v_cov + 2),a
.u:     cp 113
        jr c,.v
        xor a
        ld (v_cov + 2),a
.v:     ret
cutout: push bc
        ld hl,(v_debt)
        add hl,D_CUT
        ld (v_debt),hl
        ld d,a
        ld e,128
        mul d,e
        ld hl,plpat
        add hl,de
        ld de,sheet
        ld bc,128
        ldir
        pop bc
        ld a,b
        and 7
        neg
        ld b,a                  ; B = the first cell's column in the picture, C = its line
        ld a,c
        and 7
        neg
        ld c,a
        ld de,v_cov
.band:  ld a,(de)
        or a
        call nz,wipe
        ld a,c
        add a,8
        ld c,a
        inc e
        ld a,e
        cp low (v_cov + 3)
        jr nz,.band
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,PATCUT / 2
        out (c),a
        ld hl,sheet
        ld bc,128*256 + 0x5B    ; not-address: the sprite pattern port, 128 bytes
        otir
        ld a,PATCUT
        ld (v_cut),a
        ret

; cells A (bits 0-2) of the eight lines from C on out of the sheet; B, C, DE kept
wipe:   push de
        push bc
        ld e,a
        ld hl,v_msk
        ld a,0xFF
        DUP 8
        ld (hl),a
        inc l
        EDUP
        ld c,3
.c:     srl e
        jr nc,.nc
        push bc
        ld c,8
.x:     ld a,b
        cp 16
        jr nc,.nx
        srl a
        ld hl,v_msk
        add a,l
        ld l,a
        ld a,(hl)
        bit 0,b
        jr nz,.odd
        and 0x0F
        jr .st
.odd:   and 0xF0
.st:    ld (hl),a
.nx:    inc b
        dec c
        jr nz,.x
        pop bc
.nc:    ld a,b
        add a,8
        ld b,a
        dec c
        jr nz,.c
        pop bc
        push bc
        ld b,8
.y:     ld a,c
        cp 16
        jr nc,.ny
        push bc
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high sheet
        ld de,v_msk
        ld b,8
.b:     ld a,(de)
        and (hl)
        ld (hl),a
        inc l
        inc e
        djnz .b
        pop bc
.ny:    inc c
        djnz .y
        pop bc
        pop de
        ret
        ASSERT high v_cov == high (v_cov + 11)

        ALIGN 256
steps:                          ; the way left 0-24, frames left 1-8
WAY=0
        DUP 25
LEFT=1
        DUP 8
        db (2*WAY + LEFT) / (2*LEFT)
LEFT=LEFT+1
        EDUP
WAY=WAY+1
        EDUP
        ALIGN 256
work:   dw p_mon,K_MON,p_ply,K_PLY,p_raft,K_RAFT,p_gone,K_GONE,p_lift,K_LD,p_clear,K_LD,p_fade,K_FADE,p_clear,K_PLY
page_end:
sheet   EQU 0x6F00              ; not-address: 128 bytes of the hooks' page behind the code
plpat   EQU 0x7000              ; not-address: the player's 17 patterns again, filled in by the build
        ASSERT page_end <= sheet

; ---- start-up, called once by the stub ----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x57,PATPAGE
        ld hl,0xE000            ; not-address: memory slot 7
        ld d,NPAT
.s:     ld bc,128*256 + 0x5B    ; not-address: the sprite pattern port, 128 bytes
        otir
        dec d
        jr nz,.s
        nextreg 0x57,21         ; not-address: the stub's own page
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the room's 128 lines
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; 16 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 black (body and outline), 3-15 the Spectrum's for painting
        MACRO TYPE body
        db 0,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xFF,0xE0,0xE7,0x1C,0x1F,0xFC
        ENDM
palette:                        ; dark inks 0-7, bright ones 0-7: the player is 7, the raft 3, a creature what the game gives it
        TYPE 0x00
        TYPE 0x02
        TYPE 0xA0
        TYPE 0xA2
        TYPE 0x14
        TYPE 0x16
        TYPE 0xB4
        TYPE 0xB6
        TYPE 0x00
        TYPE 0x03
        TYPE 0xE0
        TYPE 0xE7
        TYPE 0x1C
        TYPE 0x1F
        TYPE 0xFC
        TYPE 0xFF
setup_end:

        SAVEBIN "ven_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "ven_page.bin",0x6000,page_end-0x6000   ; not-address: the hooks' page
        SAVEBIN "ven_setup.bin",0xD000,setup_end-0xD000 ; not-address: the stub's setup origin

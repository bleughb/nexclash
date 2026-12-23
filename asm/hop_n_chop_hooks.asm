; Hop 'n' Chop (Redwood Designs, 1995, 48K) - player, enemies and flying objects as hardware sprites (games/hop_n_chop.md).
; Every game address is a SITE_* name (docs/sites/hop_n_chop.json), hardware values are HW_*.
; The game is compiled BASIC: one drawer puts a figure into the clean copy of the room and writes the box to the screen.
; - e_fig (the drawer's start): the figure's four sprites, then the drawer goes on with an empty picture: it writes the
;   clean room, with its own time and its own registers. The drawer first clears its buffer, 256 bytes; the hook does that at
;   28 MHz and spends the rest of that time on its work, the wait for the beam and what the other hooks owe.
; - e_obj (a flying object printed by the ROM): its sprite; then the ROM prints a space that changes nothing.
; - e_off / e_hit / e_caught: one object's sprite goes. e_clear: all go. e_restore: the clean room is copied back, and the
;   sprites of each third of the screen go when it has been copied, as the original's figures do.
; - e_bub: the speech bubble covers what lies under it: those pixels are cut out of the figures' sprites.
; The stubs live in alt ROM image 1, the work in the hooks' own page, mapped into slot 3 inside a hook only: the game's
; stack and the ROM interrupt handler never use it. Interrupts stay on. Nothing in the game or the ROM reads R.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HPAGE   EQU 25          ; not-address: Next page of the hooks' code and variables
GAMEP3  EQU 11          ; not-address: the game's own page in slot 3
PATPAGE EQU 26          ; not-address: Next pages 26-27: the patterns, 128 bytes each
GAMEP4  EQU 4           ; not-address: the game's own page in slot 4
NPIC    EQU 34          ; pictures of the game
PATOBJ  EQU 72          ; not-address: first pattern of the characters; 0-71: 18 pictures of 4 patterns
NPAT    EQU 81          ; not-address: patterns sent at the start
PATCUT  EQU 84          ; not-address: 16 patterns for figures cut by a bubble
SPROBJ  EQU 16          ; first hardware sprite of the objects; 0-15 the figures, enemy 3 first, the player last
NOBJ    EQU 12
DX      EQU 31          ; sprite border 32, less the outline's column
DXM     EQU 25          ; the same for a mirrored picture: 26 of the 32 columns are used, from the other side
DOBJ    EQU 28          ; sprite border 32, less the 4 clear pixels round a character

        ORG 0x386E
; the frame of every hook that keeps all registers
        MACRO HOOK_IN
        push af
        push bc
        push de
        push hl
        ld d,a
        HLIB_SPEED_IN_SP
        nextreg 0x53,HPAGE
        ENDM
        MACRO HOOK_OUT
        nextreg 0x53,GAMEP3
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; ---- plotter.entry (JP). Stack: the call-through's return, then the caller's. Leaves the registers the drawer has after
; its buffer is cleared (B = A = 0, DE = the buffer), HL = the picture it is to draw ---------------------------------------
e_fig:  HLIB_SPEED_IN_SP
        nextreg 0x53,HPAGE
        call p_fig
        nextreg 0x53,GAMEP3
        HLIB_SPEED_OUT_SP
        ld de,SITE_LOCAL_BUFFER
        ld bc,low SITE_LOCAL_CALL_BACK  ; B = 0, C as the call-through left it
        xor a
        jp SITE_LOCAL_PLOTTER_BODY

; ---- local.object.print, local.object.new (CALL, A = the character) -------------------------------------------------------
e_obj:  push af
        push bc
        push de
        push hl
        ld d,a
        HLIB_SPEED_IN_SP
        nextreg 0x53,HPAGE
        call p_obj              ; D = the character to print: a space when its sprite is on show
        nextreg 0x53,GAMEP3
        HLIB_SPEED_OUT_SP
        ld hl,(SITE_LOCAL_SYS_MASK)
        ld a,d
        cp 32
        jr nz,.raw
        push hl
.neg_ov: ld l,0xFF              ; every colour of the cell stays
        set 0,h                 ; OVER 1
        ld (SITE_LOCAL_SYS_MASK),hl
        call SITE_LOCAL_PRINT_CHAR
        pop hl
        ld (SITE_LOCAL_SYS_MASK),hl
        ld a,l                  ; what the ROM's print leaves for the original's character: the mask in D',
        exx
        ld d,a
        exx
        ld hl,SITE_LOCAL_SYS_FLAGS
        res 0,(hl)              ; and "the last character was no space"
        jr .out
.raw:   call SITE_LOCAL_PRINT_CHAR
.out:   pop hl
        pop de
        pop bc
        pop af
        ret

; ---- one object's sprite goes -------------------------------------------------------------------------------------------
e_off:  call off1
        ld hl,(SITE_LOCAL_OBJECT_NUMBER)
        ret
e_caught:
        call off1
        ld hl,K_CAUGHT
        ret
e_hit:  call off1
        jp SITE_LOCAL_LIFE_LOST
off1:   HOOK_IN
        call p_off
        HOOK_OUT
        ret

; ---- all sprites go: the play area is cleared, the clean room is put back -------------------------------------------------
e_clear:
        call offall
        ld hl,K_CLEAR
        ret
e_restore:                      ; JP over LD BC,4096: HL and DE are set
        ld bc,2048              ; not-address: the top third of the screen
        ldir
        HOOK_IN
        call p_top
        HOOK_OUT
        ld bc,2048              ; not-address: the middle third
        ldir
        call offall
        jp SITE_LOCAL_ROOM_COPY + 5     ; not-address: the routine's RET
offall: HOOK_IN
        call p_all
        HOOK_OUT
        ret

; ---- local.bubble (CALL over CALL print.open), local.text.line (CALL over LD HL,nn) ----------------------------------------
e_bub:  HOOK_IN
        call p_bub
        HOOK_OUT
        jp SITE_LOCAL_PRINT_OPEN
e_text: HOOK_IN
        call p_text
        HOOK_OUT
        ld hl,SITE_LOCAL_SYS_PICTURE
        ret
rom_end:
; the displaced instructions' operands, checked against the game's bytes by the build
K_CAUGHT  EQU 0xA5DC            ; not-address: operand, compared with local.object.caught's bytes
K_CLEAR   EQU 0xE6CF            ; not-address: operand, compared with local.room.clear's bytes

; ==== the hooks' page, slot 3 =============================================================================================
        ORG 0x6000
page:
v_fig:  ds 16                   ; 4 figures: sprite Y (0 = hidden), X, attribute 2, first pattern
v_obj:  ds NOBJ*2               ; objects: row + 1 (0 = hidden), column
v_idx:  db 0
v_pat:  db 0
v_new:  ds 4                    ; the figure being shown, as in v_fig
v_rect: ds 6                    ; the bubble in sprite coordinates: X (2 bytes), Y, the same of its tail
v_x:    dw 0
v_y:    db 0
v_mir:  db 0
v_pace: ds 26
v_buf:  ds 128
HLIB_V_PACE  EQU v_pace
HLIB_PACE_NL EQU 312            ; not-address: lines a frame
        DEFINE HLIB_PACE_CAP 0x1800     ; not-address: at most about a frame carried over
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"

; the drawer's 256 clears and what is round them: 6,711 T, less the stub's own at 3.5 MHz, in 1/16 lines of 224 T
T_FIG   EQU 459                 ; not-address: a time
T_STUB  EQU 34                  ; not-address: a time: e_obj outside its window
T_OFF   EQU 26                  ; not-address: a time: the other hooks outside theirs

; ---- a figure -------------------------------------------------------------------------------------------------------------
p_fig:  call hlib_pace_open
        ld hl,SITE_LOCAL_BUFFER
        ld de,SITE_LOCAL_BUFFER + 1
        ld (hl),0
        ld bc,255
        ldir
        ld hl,6                 ; p_fig's return, the speed, the call-through's return, the caller's
        add hl,sp
        ld a,(hl)
        cp low SITE_LOCAL_ENEMY_BACK
        ld a,3
        jr nz,.pl
        ld a,(SITE_LOCAL_ENEMY_NUMBER)
        ld b,a
        ld a,3
.neg_no: sub b                  ; enemy 1 in front of 2 in front of 3
        and 3
.pl:    ld (v_idx),a
        ld de,(SITE_LOCAL_SYS_PICTURE)
        ld hl,ftab
        ld b,NPIC
.s:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.f
.n:     inc hl
        inc hl
        inc hl
        djnz .s
        call gone               ; no picture, or one the build does not know: the drawer draws it
        ld hl,(SITE_LOCAL_SYS_PICTURE)
        ld de,SITE_LOCAL_PICTURE_NONE
        or a
        sbc hl,de
        add hl,de
        jr nz,.x
        ld hl,SITE_LOCAL_BUFFER
.x:     push hl
        call pay
        pop hl
        ret
.f:     inc hl
        ld a,(hl)
        ld (v_new + 3),a
        inc hl
        ld b,(hl)               ; B = palette offset and mirror
        ld c,DX
        bit 3,b
        jr z,.m
        ld c,DXM
.m:     ld a,(SITE_LOCAL_PLACE_X)
        add a,c
        ld (v_new + 1),a
        jr nc,.lo
        inc b
.lo:    ld a,b
        ld (v_new + 2),a
        ld a,(SITE_LOCAL_PLACE_Y)
        ld b,a
        ld a,175 + 31           ; not-address: lines
        sub b
        ld (v_new),a
        ld e,a
        call figrec
        ld d,(hl)
        push hl
        ld a,27                 ; the figure's lines with its outline, and one
        call beam
        pop de
        ld hl,v_new
        ld bc,4
        ldir
        ld a,(v_new + 3)
        call show
        ld hl,SITE_LOCAL_BUFFER
        push hl
        call pay
        pop hl
        ret

pay:    ld hl,T_FIG
        xor a
        jp hlib_pace_wait

; HL = the record of figure v_idx
figrec: ld a,(v_idx)
        add a,a
        add a,a
        ld l,a
        ld h,high v_fig
        ret
        ASSERT low v_fig == 0

; figure v_idx hidden
gone:   call figrec
        ld a,(hl)
        or a
        ret z
        ld d,a
        ld e,a
        ld (hl),0
        ld a,27
        call beam
        ld a,(v_idx)
        add a,a
        add a,a
        ld b,4
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; the figure in v_new on show as sprites v_idx * 4 .. + 3, A = its first pattern (a multiple of 4)
show:   ld d,a
        ld a,(v_new + 2)
        ld c,a
        and 8
        jr z,.a
        inc d                   ; mirrored: the right half comes first
.a:     ld a,(v_idx)
        add a,a
        add a,a
        ld b,a                  ; B = hardware sprite
        ld hl,(v_new)           ; L = Y, H = X
        call .two
        ld a,l
        add a,16
        ld l,a
        inc d
        inc d
.two:   push hl
        push bc
        push de
        call part
        inc b
        ld a,h
        add a,16
        ld h,a
        jr nc,.x
        inc c
.x:     ld a,d
        xor 1
        ld d,a
        call part
        pop de
        pop bc
        pop hl
        inc b
        inc b
        ret

; one 4-bit sprite: B = number, H = X, L = Y, C = attribute 2, D = pattern. AF lost
part:   ld a,b
        nextreg 0x34,a
        ld a,h
        nextreg 0x35,a
        ld a,l
        nextreg 0x36,a
        ld a,c
        nextreg 0x37,a
half:   ld a,d                  ; attributes 3 and 4 of the sprite chosen: on show, pattern D
        srl a
        ld e,0x80               ; not-address: 4 bits a pixel
        jr nc,.e
        set 6,e
.e:     or 0xC0
        nextreg 0x38,a
        ld a,e
        nextreg 0x39,a
        ret

; back when the beam is outside the lines of a thing that goes from D to E (sprite Y; D = 0: not on show) and is A lines high
beam:   ld c,a
        ld a,d
        or a
        jr nz,.o
        ld d,e
.o:     ld a,d
        cp e
        jr c,.k
        ld d,e                  ; D = the upper of the two
        ld e,a
.k:     dec d
        dec d
        dec d
        ld a,e
        add a,c
        ld e,a                  ; D-E: the lines to stay off, + 32
        ld b,16                 ; a video line counter that stands still: give up
.b:     push bc
        ld b,0
.w:     push bc
        call hlib_line
        ld a,h
        or a
        ld a,l
        pop bc
        jr nz,.go
        add a,32
        jr c,.go
        cp d
        jr c,.go
        cp e
        jr nc,.go
        djnz .w
        pop bc
        djnz .b
        ret
.go:    pop bc
        ret

; ---- a flying object ------------------------------------------------------------------------------------------------------
; D = its character -> D = 32 when its sprite is on show, else the character
p_obj:  push de
        call hlib_debt_open
        pop de
        ld a,d
        sub 60                  ; characters 60-64: blades, star, spark, dropped fruit
        cp 5
        jr c,.k
        sub 52                  ; characters 112-115: what the player throws, one for each world
        cp 4
        jr nc,.no
        add a,5
.k:     add a,PATOBJ
        ld (v_pat),a
        ld a,(SITE_LOCAL_OBJECT_NUMBER)
        dec a
        cp NOBJ
        jr nc,.no
        ld hl,(SITE_LOCAL_SYS_PLACE)
        ld a,l
        and 31
        ld b,a                  ; B = column
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld l,a
        ld a,h
        and 0x18
        or l
        inc a
        ld c,a                  ; C = row + 1
        push bc
        call objrec
        ld a,(hl)
        ld (hl),c
        inc hl
        ld (hl),b
        or a
        call nz,.py
        ld d,a
        ld a,c
        call .py
        ld e,a
        push de
        ld a,13                 ; a character's lines with its outline, from its sprite's 4th
        call beam
        pop de
        pop bc
        ld l,e                  ; Y
        ld a,b
        add a,a
        add a,a
        add a,a                 ; column * 8
        ld h,a
        ld a,(SITE_LOCAL_OBJECT_INK)
        and 7
        or 8
        rlca
        rlca
        rlca
        rlca
        ld c,a                  ; C = palette offset 8 + ink
        ld a,h
        add a,DOBJ
        ld h,a
        jr nc,.lo
        inc c
.lo:    ld a,(SITE_LOCAL_OBJECT_NUMBER)
        add a,SPROBJ - 1
        ld b,a
        ld a,(v_pat)
        ld d,a
        call part
        ld d,32
.no:    push de
        ld a,T_STUB
        call hlib_debt_close
        pop de
        ret
.py:    dec a                   ; row + 1 -> sprite Y
        add a,a
        add a,a
        add a,a
        add a,DOBJ
        ret

; HL = the record of the object whose number is in the game's variable. AF lost
objrec: ld a,(SITE_LOCAL_OBJECT_NUMBER)
        dec a
        add a,a
        add a,low v_obj
        ld l,a
        ld h,high v_obj
        ret
        ASSERT high v_obj == high (v_obj + NOBJ*2)

p_off:  call hlib_debt_open
        ld a,(SITE_LOCAL_OBJECT_NUMBER)
        dec a
        cp NOBJ
        jr nc,.x
        call objrec
        ld a,(hl)
        or a
        jr z,.x
        ld (hl),0
        call p_obj.py
        ld d,a
        ld e,a
        ld a,13
        call beam
        ld a,(SITE_LOCAL_OBJECT_NUMBER)
        add a,SPROBJ - 1
        nextreg 0x34,a
        nextreg 0x38,0
.x:     ld a,T_OFF
        jp hlib_debt_close

; ---- everything off --------------------------------------------------------------------------------------------------------
p_all:  call hlib_debt_open
        ld de,32*256 + 32       ; every sprite is in lines 0-149
        ld a,150
        call beam
        xor a
        ld b,SPROBJ + NOBJ
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ld hl,v_fig
        ld b,16 + NOBJ*2
.z:     ld (hl),0
        inc hl
        djnz .z
        ld a,T_OFF
        jp hlib_debt_close
        ASSERT v_obj == v_fig + 16

; ---- the top third of the screen is wiped: what lies in it alone goes ---------------------------------------------------------
p_top:  call hlib_debt_open
        ld de,32*256 + 32
        ld a,66                 ; its lines and two
        call beam
        ld hl,v_fig
        ld b,4
        xor a
.f:     ld c,a
        ld a,(hl)
        cp 32 + 64 - 25         ; the figure and its outline end above line 64
        jr nc,.n
        ld (hl),0
        ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
.n:     inc hl
        inc hl
        inc hl
        inc hl
        ld a,c
        add a,4
        djnz .f
        ld hl,v_obj
        ld b,NOBJ
        ld c,a                  ; SPROBJ
.o:     ld a,(hl)
        cp 9                    ; row + 1
        jr nc,.m
        ld (hl),0
        ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
.m:     inc hl
        inc hl
        inc c
        djnz .o
        ld a,T_OFF
        jp hlib_debt_close

; ---- a line of the big text: 20 columns from 6, 2 rows: the objects under it go -----------------------------------------------
p_text: ld a,(SITE_LOCAL_TEXT_ROW)
        ld c,a
        ld b,2
.r:     push bc
        ld b,6
        inc c
        ld e,20
        call under
        pop bc
        inc c
        djnz .r
        ret

; objects in row C - 1, columns B .. B + E - 1 go
under:  ld hl,v_obj
        ld d,SPROBJ
.o:     ld a,(hl)
        inc hl
        cp c
        jr nz,.n
        ld a,(hl)
        sub b
        cp e
        jr nc,.n
        dec hl
        ld (hl),0
        inc hl
        ld a,d
        nextreg 0x34,a
        nextreg 0x38,0
.n:     inc hl
        inc d
        ld a,d
        cp SPROBJ + NOBJ
        jr nz,.o
        ret

; ---- the speech bubble: 8 x 3 cells, and the tail: one cell under its fourth column ------------------------------------------
p_bub:  call hlib_debt_open
        ld a,(SITE_LOCAL_BUBBLE_ROW)
        inc a
        ld c,a
        ld a,(SITE_LOCAL_BUBBLE_COLUMN)
        ld b,a
        ld e,8
        call under
        inc c
        call under
        inc c
        call under
        inc c
        inc b
        inc b
        inc b
        ld e,1
        call under
        ld a,(SITE_LOCAL_BUBBLE_COLUMN)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        ld (v_rect),hl
        ld de,24
        add hl,de
        ld (v_rect + 3),hl
        ld a,(SITE_LOCAL_BUBBLE_ROW)
        add a,a
        add a,a
        add a,a
        add a,32
        ld (v_rect + 2),a
        add a,24
        ld (v_rect + 5),a
        xor a
.f:     ld (v_idx),a
        call figrec
        ld a,(hl)
        or a
        call nz,cutfig
        ld a,(v_idx)
        inc a
        cp 4
        jr nz,.f
        nextreg 0x54,GAMEP4
        ld a,T_OFF
        jp hlib_debt_close

; the four parts of the figure whose record is at HL
cutfig: ld de,v_new
        ld bc,4
        ldir
        ld b,0
.p:     push bc
        ld a,(v_new + 2)
        and 8
        ld (v_mir),a
        ld a,(v_new + 2)
        and 1
        ld h,a
        ld a,(v_new + 1)
        ld l,a
        bit 0,b
        jr z,.l
        ld de,16
        add hl,de
.l:     ld (v_x),hl             ; the part's left column, sprite coordinates
        ld a,(v_new)
        bit 1,b
        jr z,.u
        add a,16
.u:     ld (v_y),a
        ld c,a
        ; any of the bubble's lines (24 and the tail's 8) in the part's 16?
        ld a,(v_rect + 2)
        sub 15
        ld e,a
        ld a,c
        sub e
        cp 32 + 15
        jr nc,.next
        ; any of its 64 columns?
        ld de,(v_rect)
        ld a,e
        sub 15
        ld e,a
        jr nc,.nb
        dec d
.nb:    or a
        sbc hl,de
        ld a,h
        or a
        jr nz,.next
        ld a,l
        cp 64 + 15
        jr nc,.next
        call cutpart
.next:  pop bc
        inc b
        ld a,b
        cp 4
        jr nz,.p
        ret

; part B of the figure in v_new: its pattern with the bubble's pixels out, in the figure's own spare pattern
cutpart:
        push bc
        ld a,(v_mir)
        or a
        ld a,b
        jr z,.n
        xor 1
.n:     ld c,a
        ld a,(v_new + 3)
        add a,c                 ; A = pattern: page, address
        ld e,PATPAGE
        cp 64
        jr c,.p
        sub 64
        inc e
.p:     ld d,a
        ld a,e
        nextreg 0x54,a
        ld e,128
        mul d,e
        ld hl,0x8000            ; not-address: memory slot 4
        add hl,de
        ld de,v_buf
        ld bc,128
        ldir
        ld hl,v_buf
        ld a,(v_y)
        ld c,a                  ; C = line
        ld b,16
.row:   push bc
        push hl
        ld a,(v_rect + 2)
        ld b,a
        ld a,c
        sub b
        ld de,(v_rect)
        ld b,64
        cp 24
        jr c,.cut
        ld a,(v_rect + 5)
        ld b,a
        ld a,c
        sub b
        ld de,(v_rect + 3)
        ld b,8
        cp 8
        call c,cutrow
        jr .rn
.cut:   call cutrow
.rn:    pop hl
        ld bc,8
        add hl,bc
        pop bc
        inc c
        djnz .row
        pop bc
        push bc
        ld a,(v_idx)
        add a,a
        add a,a
        add a,b
        ld e,a                  ; E = hardware sprite
        add a,PATCUT
        ld d,a                  ; D = pattern
        srl a
        jr nc,.ev
        or 0x80                 ; not-address: the second half of the slot
.ev:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,v_buf
        ld bc,128*256 + 0x5B    ; not-address: the sprite pattern port, 128 bytes
        otir
        ld a,e
        nextreg 0x34,a
        call half
        pop bc
        ret

; one row of 16 pixels at HL: those in columns DE .. DE + B - 1 go
cutrow: push hl
        ld hl,(v_x)
        or a
        sbc hl,de
        ex de,hl                ; DE = the first pixel's column in the rectangle
        pop hl
        ld c,0                  ; C = pixel from the left
.p:     ld a,d
        or a
        jr nz,.keep
        ld a,e
        cp b
        jr nc,.keep
        ld a,(v_mir)
        or a
        ld a,c
        jr z,.n
        xor 15                  ; its place in the pattern
.n:     push hl
        srl a
        push af
        add a,l
        ld l,a
        jr nc,.h
        inc h
.h:     pop af
        ld a,0xF0
        jr nc,.lft
        cpl
.lft:   cpl
        and (hl)
        ld (hl),a
        pop hl
.keep:  inc de
        inc c
        ld a,c
        cp 16
        jr nz,.p
        ret

; address of each picture, its first pattern, palette offset << 4 | 8 when mirrored: filled in by the build
ftab:   ds NPIC*4
page_end:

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
        ld d,64
        call .send
        nextreg 0x57,PATPAGE + 1
        ld hl,0xE000            ; not-address: memory slot 7
        ld d,NPAT - 64
        call .send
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
        nextreg 0x1C,0x02       ; the clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
.send:  ld bc,128*256 + 0x5B    ; not-address: the sprite pattern port, 128 bytes
        otir
        dec d
        jr nz,.send
        ret
; 16 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 black (body and outline), 3-15 the Spectrum's for painting
        MACRO TYPE body
        db 0,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xFF,0xE0,0xE7,0x1C,0x1F,0xFC
        ENDM
palette:
        TYPE 0xB6               ; the player: dark white
        TYPE 0x1C               ; snake: bright green
        TYPE 0xFF               ; penguin: bright white
        TYPE 0xE7               ; monkey: bright magenta
        TYPE 0xFC               ; bee: bright yellow
        TYPE 0x1F               ; bird: bright cyan
        TYPE 0xB6
        TYPE 0xB6
        TYPE 0x00               ; objects: the ink the game gives them, bright
        TYPE 0x03
        TYPE 0xE0
        TYPE 0xE7
        TYPE 0x1C
        TYPE 0x1F
        TYPE 0xFC
        TYPE 0xFF
setup_end:

        SAVEBIN "hnc_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "hnc_page.bin",0x6000,page_end-0x6000   ; not-address: the hooks' page
        SAVEBIN "hnc_setup.bin",0xD000,setup_end-0xD000 ; not-address: the stub's setup origin

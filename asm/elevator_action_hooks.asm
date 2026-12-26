; Elevator Action (Quicksilva, 1987, 48K-128K) - agent, spies, shots and numbers as hardware sprites (games/elevator_action.md).
; Every game address is a SITE_* name (docs/sites/elevator_action.json); hardware values are HW_* names. The start file holds the
; program MOVED bytes lower than it runs: the sites are the start file's, the hooks add MOVED; the game moves the patched bytes too.
; A pass builds the picture in a buffer (scenery, then figures), waits for the interrupt and copies it to the screen in 2.1 frames,
; playing the music while it copies. The patch:
; - the six calls that work out where a figure goes in the buffer give a place in the ROM (d4rom): the figures are drawn in full
;   onto nothing. Shots and numbers stay out by CP (HL) in place of LD (HL),A;
; - e_fig, e_head, e_shot, e_hit, e_num note each of them, e_up and e_down move the notes with the buffer;
; - e_show, right after the wait: the buffer goes to the screen at once by DMA, the sprites are set from the notes, all before the
;   beam reaches the window. The game's slow copy then writes the same bytes again and plays its music;
; - the agent's own drawing runs at 28 MHz (e_fig to e_end): that pays for e_show, for the waits can be as short as 3,500 T;
; - e_clear: the game clears a rectangle of the screen (the agent gets into the car, the GAME OVER box, a new screen): the
;   sprites lose what lies in it.
; The code, its tables and its variables are one RAM page at slot 1 for the whole run, with the ROM's own bytes where the 128's
; interrupt patch runs (0x386E-0x3C96); the game never writes 0x7FFD. It never reads R: R is not kept.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

MOVED   EQU SITE_LOCAL_MOVED_BY
CODE    EQU 0x2000      ; not-address: the hook page, at slot 1
NOTES   EQU 0x3000      ; not-address: 64 x 4: C, B (the picture, or B = K_*), D row, E column
SHX     EQU 0x3100      ; not-address: 128 x: the sprites on show: x low
SHY     EQU 0x3180      ; not-address: their y
SHA     EQU 0x3200      ; not-address: their attribute 2
SHP     EQU 0x3280      ; not-address: their pattern
BUF     EQU 0x3300      ; not-address: 128 bytes: a pattern cut by a cleared rectangle
VARS    EQU 0x3380      ; not-address
V_PTR   EQU VARS        ; not-address: 2 bytes, the next note
V_SPD   EQU VARS+2      ; not-address: speed of the caller of e_show, e_clear
V_FSPD  EQU VARS+3      ; not-address: speed of the caller of e_fig
V_FAST  EQU VARS+4      ; not-address: 1: the agent's drawing runs at 28 MHz
V_SRC   EQU VARS+5      ; not-address: 2 bytes: end of the picture the made one was copied from
V_N     EQU VARS+7      ; not-address: sprites written
V_LAST  EQU VARS+8      ; not-address: sprites on show
V_X     EQU VARS+9      ; not-address: 2 bytes
V_Y     EQU VARS+11     ; not-address
V_A2    EQU VARS+12     ; not-address
V_COLS  EQU VARS+13     ; not-address
V_FLIP  EQU VARS+14     ; not-address
V_T     EQU VARS+15     ; not-address: place in TILES
V_XY    EQU VARS+16     ; not-address: 2 bytes
V_FULL  EQU VARS+18     ; not-address: figures without a sprite, a pattern or a picture (never: the verifier reads it)
V_FLASH EQU VARS+19     ; not-address: passes 0-5, for the number's flash
V_FREE  EQU VARS+20     ; not-address: the next pattern of a cut figure
V_RX    EQU VARS+21     ; not-address: the rectangle: x, pixels across, y, pixels down
V_RW    EQU VARS+22     ; not-address
V_RY    EQU VARS+23     ; not-address
V_RH    EQU VARS+24     ; not-address
V_ROPE  EQU VARS+25     ; not-address: 2 bytes: column, row of the rope's new cell, row 0: none
V_WALL  EQU VARS+30     ; not-address: the wall colour the figures' outline and inside have now
PICS    EQU 0x3400      ; not-address: 64 pictures x 8: place in TILES, columns, rows, mirrored (8), x, y to add, palette * 16, 0
TILES   EQU 0x3600      ; not-address: patterns of the pictures, 255: empty
FIRSTFREE EQU 0x3700    ; not-address: 1 byte: the first pattern no picture uses
KEPT    EQU 0x3710      ; not-address: 16 x 4: the shots, hits and numbers of the last pass, as noted
V_KEPT  EQU VARS+27     ; not-address: their number * 4
V_AGENT EQU VARS+28     ; not-address: 2 bytes: column, row where the agent stood in the last picture
K_SHOT  EQU 1           ; not-address: notes that are no figures: the byte in B
K_HIT   EQU 2           ; not-address
K_NUM   EQU 3           ; not-address
P_HEAD  EQU 50          ; not-address: 6 heads of two rows
P_TALL  EQU 56          ; not-address: 3 heads of three rows
P_MADE  EQU 32          ; not-address: 9 places: the pictures the made one comes from, 3 to 5 unused
P_SHOT  EQU 59          ; not-address
P_HIT   EQU 60          ; not-address: 2
P_NUM   EQU 62          ; not-address: and 63, its colours turned round
PATPAGE EQU 26          ; not-address: the patterns' two pages
WINDOW  EQU 0xA000      ; not-address: slot 5's address
SLOT5   EQU 5           ; not-address: the game's own 8K page there
ATTRP   EQU 0x57        ; not-address: sprite attribute port
PATP    EQU 0x5B        ; not-address: sprite pattern port
SIZE    EQU 96          ; not-address: bytes of a picture

        ORG CODE
; ==== notes ===================================================================================================================
; a place in the ROM in place of the buffer's: the game's own routine but for one operand
d4rom:  push de
        ld a,7
        and d
        rrc a
        rrc a
        rrc a
        or e
        ld l,a
        ld a,d
        and 0x18
        or 0                    ; the buffer's page in the original
        ld h,a
        pop de
        ret
; note: A = low byte, H = high byte or K_*, D = row, E = column. HL lost
note:   push bc
        ld b,h
        ld hl,(V_PTR)
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld (hl),d
        inc l
        ld (hl),e
        inc l
        ld (V_PTR),hl
        pop bc
        ret

; a figure's first row: CALL e_fig over CALL the row test. BC = picture, D = row, E = column
e_fig:  ld h,b
        ld a,c
        call note
        ld hl,(SITE_LOCAL_AGENT_PICTURE)
        or a
        sbc hl,bc
        jr nz,.no
        push bc                 ; the agent: his drawing pays for e_show
        HLIB_SPEED_IN_ABC V_FSPD
        ld a,1
        ld (V_FAST),a
        pop bc
.no:    jp SITE_LOCAL_FIGURE_TEST+MOVED
; its last row: CALL e_end over CALL Z,draw a row
e_end:  call z,SITE_PLOTTER_ENTRY+MOVED
        push af
        ld a,(V_FAST)
        or a
        jr z,.no
        xor a
        ld (V_FAST),a
        ld a,(V_FSPD)
        nextreg 0x07,a
.no:    pop af
        ret
; the head on the stairs: CALL e_head over CALL place
e_head: ld h,b
        ld a,c
        call note
        jr d4rom
; shots, hits, numbers: CALL over CALL place; the place in the buffer stays the game's, the stores behind it are CP (HL)
e_shot: ld h,K_SHOT
        ld a,(ix+5)
.n:     call note
        jp SITE_LOCAL_BUFFER_PLACE+MOVED
e_hit:  ld a,(ix+5)
        or a
        ld a,l
        ld h,K_HIT
        jr nz,e_shot.n
        or 0x80                 ; it starts three lines lower
        jr e_shot.n
e_num:  ld h,K_NUM
        jr e_shot.n
; the rope above him goes over his head, a cell each time: CALL e_rope over CALL place
e_rope: ld (V_ROPE),de
        jp SITE_LOCAL_BUFFER_PLACE+MOVED
; a picture two cells wide has been copied: CALL e_made over LD HL,the made picture. HL = its end
e_made: ld (V_SRC),hl
        ld hl,SITE_LOCAL_MADE_INK
        ret
; the buffer moves a row: CALL over LD HL,the copy's operand
e_up:   push af
        ld a,-1
        jr moved
e_down: push af
        ld a,1
moved:  push bc
        ld b,a
        ld hl,NOTES
.l:     ld a,(V_PTR)
        cp l
        jr z,.e
        inc l
        inc l
        ld a,(hl)
        add a,b
        ld (hl),a
        inc l
        inc l
        jr .l
.e:     ld a,(V_KEPT)           ; those of the last pass too
        srl a
        srl a
        jr z,.z
        ld hl,KEPT+2
        ld c,a
.k:     ld a,(hl)
        add a,b
        ld (hl),a
        inc l
        inc l
        inc l
        inc l
        dec c
        jr nz,.k
.z:     pop bc
        pop af
        ld hl,SITE_LOCAL_COPY_OPERAND
        ret

; ==== right after the wait: CALL e_show over LD HL,the copy's operand. IX = music ==============================================
e_show: push af
        push ix
        HLIB_SPEED_IN_ABC V_SPD
        call blit
        ld hl,6                 ; IX, AF, the way back to the copy: who called it?
        add hl,sp
        ld a,(hl)
        cp low (SITE_LOCAL_DROP_COPY+MOVED+3)
        jr nz,.new
        inc hl
        ld a,(hl)
        cp high (SITE_LOCAL_DROP_COPY+MOVED+3)
        jr z,.again
.new:   call keep
        jr .show
.again: call again
.show:  call wall
        call show
        ld de,(V_ROPE)
        ld a,d
        or a
        ld bc,0x0101            ; not-address: one cell
        call nz,clear
        xor a
        ld (V_ROPE+1),a
        ld hl,(SITE_LOCAL_AGENT_DRAWN)
        ld (V_AGENT),hl
        ld a,(V_SPD)
        nextreg 0x07,a
        pop ix
        pop af
        ld hl,SITE_LOCAL_COPY_OPERAND
        ret

; wall: the figures' inside and outline have the colour of this round's walls, from the game's own byte; written when it changes
wall:   ld a,(SITE_LOCAL_WALL_COLOUR)
        ld hl,V_WALL
        cp (hl)
        ret z
        ld (hl),a
        rrca
        rrca
        rrca
        and 7                   ; its paper
        ld hl,papers
        add hl,a
        ld c,(hl)
        ld a,2                  ; not-address: entry 2 of agent, spies, 100, shots; 3 follows by itself
        ld b,4
.k:     nextreg 0x40,a
        ld l,a
        ld a,c
        nextreg 0x41,a
        nextreg 0x41,a
        ld a,l
        add a,16
        djnz .k
        ret
papers: db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

; keep: the shots, hits and numbers noted in this pass, for the passes that leave them alone
keep:   ld hl,NOTES
        ld de,KEPT
.l:     ld a,(V_PTR)
        cp l
        jr z,.e
        inc l
        ld a,(hl)
        dec l
        cp K_NUM+1
        jr nc,.no
        ld a,e
        cp low KEPT+64
        jr z,.e
        ldi
        ldi
        ldi
        ldi
        jr .l
.no:    inc l
        inc l
        inc l
        inc l
        jr .l
.e:     ld a,e
        sub low KEPT
        ld (V_KEPT),a
        ret
; again: they stand as they were, behind spies and agent, who are drawn over them. But for those in the 4 rows by 3 columns where the
; agent was drawn last: the scenery has gone back there. The cross of the shot that hit him goes so with his first step down
again:  ld hl,KEPT
        ld d,h
        ld e,l
        ld a,(V_KEPT)
        srl a
        srl a
        ret z
        ld b,a
.i:     push bc
        push hl
        ld c,(hl)               ; what it is, B its kind, its row, its column
        inc l
        ld b,(hl)
        inc l
        ld a,(V_AGENT+1)
        ld ixl,a
        ld a,(hl)
        sub ixl
        cp 4                    ; not-address: his rows
        jr c,.row
        cp -1                   ; a hit that starts three lines lower reaches into the next row
        jr nz,.stay
        ld a,b
        cp K_HIT
        jr nz,.stay
        bit 7,c
        jr z,.stay
.row:   inc l
        ld a,(V_AGENT)
        ld ixl,a
        ld a,(hl)
        sub ixl
        ld c,a
        ld a,b
        cp K_NUM
        ld a,c
        jr nz,.one
        cp 2                    ; not-address: a number goes when both its columns are his
        jr .c
.one:   cp 3                    ; not-address: his columns
.c:     jr nc,.stay
        pop hl
        ld bc,4
        add hl,bc
        jr .next
.stay:  pop hl
        ldi
        ldi
        ldi
        ldi
.next:  pop bc
        djnz .i
        ld a,e
        sub low KEPT
        ld (V_KEPT),a
        ret z
; the notes of this pass move up, those kept go in front of them
        ld c,a
        ld b,0
        ld hl,(V_PTR)
        ld a,l
        push hl
        add hl,bc
        ld (V_PTR),hl
        ex de,hl
        pop hl
        push bc
        ld c,a
        or a
        jr z,.first
        dec hl
        dec de
        lddr
.first: pop bc
        ld hl,KEPT
        ld de,NOTES
        ldir
        ret

; blit: rows 2 to 23 of the buffer and their colours to the screen, by DMA: eight pieces of the first third, the rest in one, the
; colours. The interrupt has just been: none falls into it
blit:   ld hl,packet
        ld bc,((packet_end-packet)<<8)+HW_PORT_DMA
        otir
        ld hl,SITE_BUFFER_BASE+0x40    ; not-address: row 2
        ld de,HW_SCREEN+0x40    ; not-address: row 2
        ld a,8
.l:     push af
        ld bc,192               ; not-address: 6 rows
        call copy
        inc h
        inc d
        pop af
        dec a
        jr nz,.l
        ld hl,SITE_BUFFER_BASE+0x800   ; not-address: the second third
        ld de,HW_SCREEN+0x800   ; not-address: the second third
        ld bc,0x1000            ; not-address: two thirds
        call copy
        ld hl,SITE_BUFFER_BASE+0x1840  ; not-address: the colours of row 2
        ld de,HW_ATTR+0x40      ; not-address: row 2
        ld bc,704               ; not-address: 22 rows
; copy: BC bytes from HL to DE
copy:   ld a,0x7D               ; WR0: A to B, the start and the length follow
        out (HW_PORT_DMA),a
        ld a,l
        out (HW_PORT_DMA),a
        ld a,h
        out (HW_PORT_DMA),a
        ld a,c
        out (HW_PORT_DMA),a
        ld a,b
        out (HW_PORT_DMA),a
        ld a,0xAD               ; WR4: continuous, the destination follows
        out (HW_PORT_DMA),a
        ld a,e
        out (HW_PORT_DMA),a
        ld a,d
        out (HW_PORT_DMA),a
        ld a,0xCF               ; load
        out (HW_PORT_DMA),a
        ld a,0x87               ; go
        out (HW_PORT_DMA),a
        ret
packet: db 0xC3                 ; reset
        db 0x54,0x02            ; WR1: A is memory, upwards, 2 cycles
        db 0x50,0x02            ; WR2: B is memory, upwards, 2 cycles
        db 0x82                 ; WR5: stop at the end
packet_end:

show:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld (V_N),a
        ld hl,NOTES
.n:     ld a,(V_PTR)
        cp l
        jr z,.done
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        push hl
        call figure
        pop hl
        jr .n
.done:  ld hl,NOTES
        ld (V_PTR),hl
        ld a,(FIRSTFREE)
        ld (V_FREE),a
        ld hl,V_FLASH
        inc (hl)
        ld a,(hl)
        cp 6
        jr nz,.fl
        ld (hl),0
.fl:
; the sprites of the last picture beyond those written now go off
        ld a,(V_N)
        ld c,a
        ld a,(V_LAST)
        sub c
        jr z,.z
        jr c,.z
        ld b,a
        xor a
.l:     out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .l
.z:     ld a,c
        ld (V_LAST),a
        ret

; figure: BC, D, E as noted
figure: ld a,d
        cp 24                   ; not-address: rows
        jr c,.in
        cp -8
        ret c                   ; below the window: nothing drawn, its y would come out at the top
.in:    ld a,b
        cp K_NUM+1
        jr c,.small
        cp 0xE4                 ; not-address: a high byte: the heads lie below
        jr c,.head
        ld hl,-SITE_LOCAL_FIGURES
        add hl,bc
        ld bc,SIZE
        ld a,-1
.f:     inc a
        or a
        sbc hl,bc
        jr nc,.f
        cp 21                   ; not-address: the made picture's place among them
        jr nz,.own
; the made picture: the one it was copied from, moved to the right by the shift the game has given it
        ld hl,(V_SRC)
        ld bc,-SITE_LOCAL_HALF_FIGURES-64
        add hl,bc
        add hl,hl
        add hl,hl
        ld a,(SITE_LOCAL_AGENT_SIDE)
        or a
        ld a,(SITE_LOCAL_AGENT_SHIFT)
        jr nz,.r
        add a,8
.r:     ld c,a
        ld a,h
        add a,P_MADE
        ld b,a
        ld a,c
        jr .at
.own:   ld b,a
        xor a
.at:    ld c,a                  ; pixels more to the right
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,c
        ld e,a
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,b
        jr put
.head:  ld hl,-SITE_LOCAL_HEAD_TALL_FIRST
        add hl,bc
        ld a,h
        or l
        ld a,P_TALL
        jr z,.h
        ld hl,-SITE_LOCAL_HEAD_TALL_MORE
        add hl,bc
        ld a,h
        or a
        jr nz,.two
        ld a,l
        rlca
        rlca
        add a,P_TALL+1
        jr .h
.two:   ld hl,-SITE_LOCAL_HEAD_PICTURES
        add hl,bc
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,P_HEAD
.h:     ld b,a
        xor a
        jr .at
.small: cp K_HIT
        jr c,.shot
        jr nz,.num
        ld b,P_HIT+1
        bit 3,c                 ; not-address: tells the two pictures' low bytes apart
        jr z,.hx
        dec b
.hx:    ld a,d
        add a,a
        add a,a
        add a,a
        bit 7,c
        jr z,.y
        add a,3
.y:     ld d,a
.x:     ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,b
        jr put
.shot:  ld a,d
        add a,a
        add a,a
        add a,a
        add a,2
        ld d,a
        ld b,P_SHOT
        ld a,c
        or a
        jr nz,.x
        ld a,d
        add a,4
        ld d,a
        jr .x
.num:   ld b,P_NUM
        ld a,(V_FLASH)          ; the original's cells flash, 16 frames each way: three passes
        cp 3
        jr c,.even
        inc b
.even:  xor a
        jr .at

; put: A = picture, E = x, D = y on the screen
put:    ld (V_XY),de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,PICS
        add hl,de
        ld a,(hl)
        ld (V_T),a
        inc hl
        ld a,(hl)
        or a
        jp z,.none
        ld (V_COLS),a
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld (V_FLIP),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        or (hl)
        ld (V_A2),a
        ld a,(V_XY)
        add a,e
        ld l,a
        ld a,0
        adc a,a
        ld h,a
        ld (V_X),hl
        ld a,(V_XY+1)
        add a,d
        ld (V_Y),a
.row:   ld a,(V_COLS)
        ld c,a
        ld a,(V_FLIP)
        or a
        ld a,(V_T)
        jr z,.t
        add a,c                 ; mirrored: the row's patterns from right to left
        dec a
.t:     ld ixl,a
        ld hl,(V_X)
.cell:  push bc
        ld c,ixl
        ld b,high TILES
        ld a,(bc)
        cp 255
        jr z,.empty
        ld c,a                  ; the pattern
        ld a,(V_N)
        cp 128
        jr nc,.full
        ld e,a
        inc a
        ld (V_N),a
        ld d,high SHX
        ld a,l
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,(V_Y)
        ld (de),a
        out (ATTRP),a
        inc d
        res 7,e
        ld a,(V_A2)
        or h
        ld (de),a
        out (ATTRP),a
        set 7,e
        ld a,c
        ld (de),a
        srl a
        or 0xC0
        out (ATTRP),a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        out (ATTRP),a
.empty: ld a,(V_FLIP)
        or a
        jr z,.up
        dec ixl
        dec ixl
.up:    inc ixl
        ld bc,16
        add hl,bc
        pop bc
        dec c
        jr nz,.cell
        ld a,(V_COLS)
        ld hl,V_T
        add a,(hl)
        ld (hl),a
        ld hl,V_Y
        ld a,(hl)
        add a,16
        ld (hl),a
        djnz .row
        ret
.full:  pop bc
.none:  ld hl,V_FULL
        inc (hl)
        ret

; ==== a rectangle of the screen is cleared: CALL e_clear over CALL screen place. D = row, E = column, B = rows, C = columns =====
e_clear: push bc
        push de
        push hl
        push ix
        push de
        push bc
        HLIB_SPEED_IN_ABC V_SPD
        pop bc
        pop de
        call clear
        ld a,(V_SPD)
        nextreg 0x07,a
        pop ix
        pop hl
        pop de
        pop bc
        jp SITE_LOCAL_SCREEN_PLACE+MOVED
clear:  ld a,b
        cp 24                   ; not-address: rows
        jr z,.all
        ld hl,V_RX
        ld a,e
        call .px
        ld a,c
        call .px
        ld a,d
        call .px
        ld a,b
        call .px
        ld a,c
        cp 3                    ; not-address: columns: the agent's own place (he gets into the car): his outline goes with him
        jr nz,.box
        ld hl,V_RX
        dec (hl)
        inc hl
        inc (hl)
        inc (hl)
        inc hl
        dec (hl)
        inc hl
        inc (hl)
        inc (hl)
.box:   ld a,(V_LAST)
        or a
        ret z
        ld l,0
.s:     push hl
        call crossed
        call c,cut
        pop hl
        inc l
        ld a,(V_LAST)
        cp l
        jr nz,.s
        ret
.px:    add a,a
        add a,a
        add a,a
        ld (hl),a
        inc hl
        ret
.all:   xor a
        ld (V_LAST),a
        ld hl,NOTES
        ld (V_PTR),hl
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        ret

; crossed: L = sprite: carry: the rectangle touches it. Keeps HL
crossed: ld h,high SHA
        bit 0,(hl)
        ret nz                  ; x 256 and up (carry clear)
        ld h,high SHY
        set 7,l
        ld a,(V_RY)
        ld c,a
        ld a,(hl)
        res 7,l
        sub 32
        sub c                   ; its first line in the rectangle
        ld c,a
        ld a,(V_RH)
        call .in
        ret nc
        ld h,high SHX
        ld a,(V_RX)
        ld c,a
        ld a,(hl)
        sub 32
        sub c
        ld c,a
        ld a,(V_RW)
; carry: C in 0 to A-1, or -15 to -1
.in:    ld b,a
        ld a,c
        cp b
        ret c
        cp -15
        ccf
        ret

; cut: L = sprite: it gets a pattern of its own without what lies in the rectangle
cut:    ld h,high SHP
        set 7,l
        ld c,(hl)
        push hl
        ld a,c
        call get
        pop hl
        push hl
        ld h,high SHY
        ld a,(V_RY)
        add a,32
        sub (hl)
        ld e,a                  ; the rectangle's first line in the sprite (may be below 0)
        res 7,l
        ld h,high SHX
        ld a,(V_RX)
        add a,32
        sub (hl)
        ld d,a                  ; its first column
        ld h,high SHA
        ld c,(hl)               ; bit 3: mirrored
        ld hl,BUF
        ld b,0                  ; line
.y:     ld a,b
        sub e
        push hl
        ld hl,V_RH
        cp (hl)
        pop hl
        jr c,.line
        ld a,8
        add a,l
        ld l,a
        jr .ny
.line:  push bc
        ld b,0                  ; pixel of the line
.x:     ld a,b
        bit 3,c
        jr z,.r
        xor 15
.r:     sub d
        push hl
        ld hl,V_RW
        cp (hl)
        pop hl
        jr nc,.keep
        ld a,(hl)
        bit 0,b
        jr nz,.low
        and 0x0F
        jr .put
.low:   and 0xF0
.put:   ld (hl),a
.keep:  bit 0,b
        jr z,.n
        inc l
.n:     inc b
        ld a,b
        cp 16
        jr nz,.x
        pop bc
.ny:    inc b
        ld a,b
        cp 16
        jr nz,.y
; a pattern for it: its own from the other rectangle's cut, or a free one. Its bytes go to the pages too, for the next cut
        pop hl
        push hl
        ld h,high SHP
        set 7,l
        ld a,(FIRSTFREE)
        dec a
        cp (hl)
        ld a,(hl)
        jr c,.own
        ld a,(V_FREE)
        cp 128
        jr c,.free
        ld hl,V_FULL            ; none left: the sprite goes off
        inc (hl)
        pop hl
        ld a,l
        and 127
        nextreg 0x34,a
        nextreg 0x38,0
        ret
.free:  ld (hl),a
        inc a
        ld (V_FREE),a
        dec a
.own:   push af
        call put_back
        pop af
        ld e,a
        srl a
        jr nc,.h
        or 0x80
.h:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,BUF
        ld bc,0x8000+PATP       ; not-address: 128 bytes to a port
        otir
        pop hl
        ld a,l
        and 127
        nextreg 0x34,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret
; pattern A -> BUF, and BUF -> pattern A, in the patterns' pages
get:
        call place
        HLIB_IFF_DI             ; the interrupt's tune lies at slot 5
        push af
        ld a,d
        nextreg HW_NR_MMU0+5,a
        ld de,BUF
        ld bc,128
        ldir
        nextreg HW_NR_MMU0+5,SLOT5
        pop af
        HLIB_IFF_EI
        ret
put_back:
        call place
        HLIB_IFF_DI             ; the interrupt's tune lies at slot 5
        push af
        ld a,d
        nextreg HW_NR_MMU0+5,a
        ld de,BUF
        ex de,hl
        ld bc,128
        ldir
        nextreg HW_NR_MMU0+5,SLOT5
        pop af
        HLIB_IFF_EI
        ret
; pattern A: its page in D, its address in HL
place:  ld b,a
        rlca
        rlca
        and 1
        add a,PATPAGE
        ld d,a
        ld a,b
        and 0x3F
        rrca
        ld l,0
        jr nc,.e
        ld l,0x80
.e:     and 0x1F
        add a,high WINDOW
        ld h,a
        ret
rom_end:

; ---- start-up, called once by the loader stub --------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x15,0          ; sprites off while they are set up
        ld b,128
.h:     ld a,b
        dec a
        nextreg 0x34,a
        nextreg 0x38,0
        djnz .h
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment
        nextreg 0x40,0
        ld hl,palette
        ld b,palette_end-palette
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPAGE
        call .page
        ld a,PATPAGE+1
        call .page
        nextreg HW_NR_MMU0+5,SLOT5
        nextreg 0x1C,0x02       ; the clip window: rows 2 to 23
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA, the higher number in front
        ret
.page:  nextreg HW_NR_MMU0+5,a
        ld hl,WINDOW
        ld a,32                 ; 8K: 64 patterns
        ld bc,PATP
.u:     otir
        dec a
        jr nz,.u
        ret
; one fixed colour a figure kind, RRRGGGBB: 0 clear, 1 the lines, 2 the body between them, 3 the outline (wall: gives both the
; round's wall colour), 4-15 the Spectrum's
; for painting
        MACRO KIND lines,body
        db 0,lines,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        KIND 0x03,0x00          ; the agent: bright blue, as in the original in every round
        KIND 0xE0,0x00          ; spies: bright red
        KIND 0x03,0x00          ; the 100 in a spy's place: blue, as in the original
        KIND 0x03,0x00          ; shots: the same
        KIND 0xE0,0xFC          ; the number on a door: the game's red on yellow
        KIND 0xFC,0xE0          ; and turned round: the original's cells flash
palette_end:
setup_end:

        SAVEBIN "ea_page.bin",CODE,rom_end-CODE
        SAVEBIN "ea_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

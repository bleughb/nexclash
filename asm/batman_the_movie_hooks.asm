; Batman: The Movie (Ocean 1989, 128K) - levels 1 and 5 (the two platform levels): every figure, shot and spark as hardware sprites
; over the untouched scenery. Engine nexclash/batman_the_movie.py, facts games/batman_the_movie.md, sites
; docs/sites/batman_the_movie.json (SITE_* names). Levels 2-4 run as in the original.
;
; Every pass (3 frames) the game builds the view in its back buffer, draws the figure parts and the shots into it with masks, and
; copies it to the screen. The build turns the drawers' stores into NOPs (engine): they run as before, their time, R and registers
; the game's own, but the buffer keeps the scenery alone. Hooks:
;   e_s1 e_m1 e_s5 e_m5  a part, as stored / mirrored, in level 1 / 5: its picture's 16 x 16 pieces are added to the pass's list, new
;                        pieces go to pattern slots that neither this pass nor the one on show uses.
;   e_t1 e_t5            a shot: the same.
;   e_c1 e_c5            the copy begins: the list is finished. It is shown in one burst while the beam is outside the play area:
;   e_b1 e_b5            now, or at one of the copy's eight bands (the copy is longer than the beam's way through the play area); the
;                        jump stands at the band's site only while a list waits.
;   e_rv e_pc e_pu e_re  a view comes or goes in random 4 x 4 pieces (reveal): the sprites come and go with the same pieces, by a
;                        Layer 2 picture in front of them that covers what the original does not show yet or no more.
;   e_cl                 all cells go black (a new card): what is left of the sprites goes with them.
; Hook code: alternative ROM image 0 (the game keeps ROM 0 selected and reads no ROM). The state page is at slot 2, the level's
; picture list, a pattern page or a Layer 2 page at slot 0, inside a hook only and with interrupts off (the game's handler pages).
; R: every hook leaves it as the original would.
        DEVICE ZXSPECTRUMNEXT

        DEFINE HLIB_IFF_FIXED_R
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 2 inside a hook
SCREEN_PG EQU 10                                ; not-address: the page at slot 2 outside a hook (bank 5's lower half)
UPPER_PG  EQU 11                                ; not-address: the page at slot 3 outside a hook
DIR_PG    EQU 26                                ; not-address: level 1's picture list; level 5's is the next page
PAT_PG    EQU 28                                ; not-address: level 1's first pattern page; level 5's are PAT_STEP on
PAT_STEP  EQU 8                                 ; not-address: pages a level
L2_BANK   EQU 22                                ; not-address: the Layer 2 picture's first 16K bank
L2_PG     EQU 44                                ; not-address: ... its first page
CLEAR2    EQU 0xE3                              ; not-address: Layer 2: see-through
LEVEL5    EQU SITE_LOCAL_LEVEL5_OFFSET          ; not-address: level 5's code lies this much higher
ORDER_N   EQU 0x01                              ; not-address: sprites on, in front of the ULA
ORDER_L   EQU 0x05                              ; not-address: the same behind Layer 2

; the level's picture list (at slot 0)
D_REC     EQU 0x0000                            ; not-address: 3 tables x 64 records: entry address, 0 none
D_SHOT    EQU 0x0180                            ; not-address: 32 shot pictures: entry address

; the state page
ST        EQU HW_SCREEN                         ; not-address: slot 2
V_SP      EQU ST + 0x00                         ; 2 bytes: the game's stack
V_R0      EQU ST + 0x02
V_SPD     EQU ST + 0x03                         ; the caller's speed
V_LEV     EQU ST + 0x04                         ; level of the cached patterns: 0 or 1, 0xFF none
V_UPD     EQU ST + 0x05                         ; number of this pass (pattern stamps)
V_NS      EQU ST + 0x06                         ; sprites in the list
V_DONE    EQU ST + 0x07                         ; 1 = the list has been finished: the next part starts a new one
V_PEND    EQU ST + 0x08                         ; 1 = finished and not yet on show
V_ON      EQU ST + 0x09                         ; sprites on show
V_MELT    EQU ST + 0x0A                         ; 1 the view goes, 2 it comes
V_LOST    EQU ST + 0x0B                         ; pieces with no slot or no place, or pictures unknown: never in the recording
V_NEXT    EQU ST + 0x0C                         ; next pattern slot to look at
V_ARG     EQU ST + 0x0D                         ; bit 0 mirrored, bit 1 level 5
V_TOP     EQU ST + 0x0E                         ; the picture's top, sprite y
V_X0      EQU ST + 0x10                         ; 2 bytes: its left side, sprite x
V_PAL     EQU ST + 0x12                         ; palette offset and mirror bit
V_PTR     EQU ST + 0x14                         ; 2 bytes: next place in LIST
V_ID      EQU ST + 0x16                         ; 2 bytes: pattern number
V_IY      EQU ST + 0x18                         ; 2 bytes: the caller's IY
V_CX      EQU ST + 0x1A                         ; cover: first cell column, V_CY row
V_CY      EQU ST + 0x1B
V_CN      EQU ST + 0x1C                         ; cover: columns, V_CR rows left
V_CR      EQU ST + 0x1D
V_INK     EQU ST + 0x1E                         ; cover: the cell's ink and paper
V_PAP     EQU ST + 0x1F
V_FIRST   EQU ST + 0x20                         ; cover: columns of a row
V_UPN     EQU ST + 0x21                         ; pieces sent since the start (the engine's count), 2 bytes
V_FAST    EQU ST + 0x23                         ; 1 = the drawer runs on at 28 MHz, up to its common end
V_CRED    EQU ST + 0x24                         ; 2 bytes: time won in this pass, less the hooks' own, in units of 8 T
V_RAW     EQU ST + 0x26                         ; the part's first line, signed
V_A       EQU ST + 0x27
V_UPS     EQU ST + 0x28                         ; pieces this part sent
V_TILES   EQU ST + 0x29                         ; sprites in the list before this part
V_REC     EQU ST + 0x2A                         ; low byte of the part's record address, 0xFF a shot
V_LAST    EQU ST + 0x2B                         ; palette row of the drawing before this one
FALLEN    EQU 0x34                              ; not-address: record 13: the lying body every fallen man shares
JOKER     EQU 0x40                              ; not-address: the Joker's palette row
ROWT      EQU ST + 0x60                         ; 16: time won a line by a picture's width, + 8 mirrored (engine)
INKS      EQU ST + 0x40                         ; 16 colours: ink + 8 x bright (engine)
LIST      EQU ST + 0x100                        ; 128 x 5 attribute bytes
STAMP     EQU ST + 0x400                        ; 128: the pass each slot was last used in
OWNER     EQU ST + 0x500                        ; 128 x 2: the pattern number in each slot
SLOT      EQU ST + 0x600                        ; 512: pattern number -> slot, 0xFF none
HSTK      EQU ST + 0x1FF0                       ; the hooks' stack
MAXS      EQU 128                               ; not-address: sprites
PLAY_END  EQU 136                               ; not-address: the first line under the play area
SAFE_TOP  EQU 3                                 ; not-address: a burst begun on a line before this one ends above the play area

; R at the hook's end, for the original's (measured by the engine's verify)
K_PART    EQU 86                               ; not-address: refresh count
K_FAST    EQU 78                                ; not-address: refresh count
K_SHOT    EQU 84                               ; not-address: refresh count
K_COPY    EQU 84                               ; not-address: refresh count
K_BAND    EQU 86                               ; not-address: refresh count
K_REV     EQU 86                               ; not-address: refresh count
K_END     EQU 87                               ; not-address: refresh count
K_CLR     EQU 84                               ; not-address: refresh count

; interrupts off, the state page in, the hook's own stack, 28 MHz. A and F lost; the caller's interrupt state on the stack.
        MACRO ENTER
        HLIB_IFF_DI
        nextreg 0x52,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        HLIB_SPEED_IN_ABC V_SPD
        ld a,r
        ld (V_R0),a
        push de
        push hl
        ENDM

; the same way back, but at 28 MHz still: the drawer's common end gives the speed back (e_x1, e_x5).
        MACRO LEAVE_FAST k
        ld a,(V_R0)
        ld l,a
        add a,k
        and 0x7F
        ld h,a
        ld a,l
        and 0x80
        or h
        ld r,a
        pop hl
        pop de
        pop bc
        nextreg 0x50,0xFF
        pop af
        ld sp,(V_SP)
        nextreg 0x52,SCREEN_PG
        HLIB_IFF_EI
        ENDM

; the way back: R as the original would have it (k), everything but A and F as found.
        MACRO LEAVE k
        ld a,(V_R0)
        ld l,a
        add a,k
        and 0x7F
        ld h,a
        ld a,l
        and 0x80
        or h
        ld r,a
        pop hl
        pop de
        pop bc
        nextreg 0x50,0xFF
        ld a,(V_SPD)
        nextreg 0x07,a
        pop af
        ld sp,(V_SP)
        nextreg 0x52,SCREEN_PG
        HLIB_IFF_EI
        ENDM

        ORG ROM_ORG

; ---- a figure part: HL = its record, D = y / 2, E = x / 4 ----------------------------------------------------------------
        MACRO PART arg, back
        ENTER
        ld a,arg
        call part
        ld a,(V_FAST)
        or a
        jr nz,.fast
        LEAVE K_PART
        ld a,d
        add a,a
        sub (hl)
        jp back
.fast:  LEAVE_FAST K_FAST
        ld a,d
        add a,a
        sub (hl)
        jp back
        ENDM
e_s1:   PART 0, SITE_PLOTTER_ENTRY + 3
e_m1:   PART 1, SITE_LOCAL_PLOT_MIRROR + 3
e_s5:   PART 2, SITE_PLOTTER_ENTRY + LEVEL5 + 3
e_m5:   PART 3, SITE_LOCAL_PLOT_MIRROR + LEVEL5 + 3

; ---- the end every drawing that draws comes to: LD SP,nn / RET. The two DI / LD (nn),SP before it save SP at SITE_LOCAL_SPARE now --------
        MACRO DRAWN saved
        nextreg 0x52,STATE
        ld (V_A),a
        ld a,(V_SPD)
        nextreg 0x07,a
        ld a,(V_A)
        nextreg 0x52,SCREEN_PG
        ld sp,(saved)
        ret
        ENDM
e_x1:   DRAWN SITE_LOCAL_SPARE
e_x5:   DRAWN SITE_LOCAL_SPARE + LEVEL5

; ---- a shot: A = its line, E = its column + 1, the operand of the drawer = its picture --------------------------------------
        MACRO SHOT arg, oper, table, back
        push af
        ENTER
        ld hl,(V_SP)                            ; A as the game had it, under the caller's stack pointer
        inc hl
        ld d,(hl)
        ld a,(oper)
        sub table & 0xFF
        and 0x3E
        ld l,a
        ld a,arg
        call shot
        LEAVE K_SHOT
        pop af
        ld d,a
        and 0xF0
        jp back
        ENDM
e_t1:   SHOT 0, SITE_LOCAL_OPERAND_SHOT, SITE_LOCAL_MISSILES, SITE_LOCAL_SHOT + 3
e_t5:   SHOT 2, SITE_LOCAL_OPERAND_SHOT + LEVEL5, SITE_LOCAL_LEVEL5_SHOTS, SITE_LOCAL_SHOT + LEVEL5 + 3

; ---- the copy to the screen begins: the pass's list is finished ------------------------------------------------------------
        MACRO COPY oper, band, entry, back
        push af
        ENTER
        call pad
        call finish
        call show
        ld a,(V_PEND)
        or a
        jr z,.x
        ld a,0xC3                               ; the beam is in the play area: the copy's bands look again
        ld (band),a
        ld hl,entry
        ld (band + 1),hl
.x:     LEAVE K_COPY
        pop af
        ld a,(oper)
        jp back
        ENDM
e_c1:   COPY SITE_LOCAL_OPERAND_NOISE, SITE_LOCAL_COPY_BAND, e_b1, SITE_COPIER_ENTRY + 3
e_c5:   COPY SITE_LOCAL_OPERAND_NOISE + LEVEL5, SITE_LOCAL_COPY_BAND + LEVEL5, e_b5, SITE_COPIER_ENTRY + LEVEL5 + 3

; ---- a band of the copy (SP is the copier's, A and F are free) --------------------------------------------------------------
        MACRO BAND band, back
        ENTER
.s:     call show
        ld a,(V_PEND)
        or a
        jr z,.d
        ld a,ixl                                ; still waiting: only the last band may not go on (a copy at a faster clock)
        add a,0x12                              ; not-address: the copier's own step
        jr nc,.x
        jr .s
.d:     ld hl,SITE_LOCAL_BAND_CODE              ; shown: the game's own bytes back
        ld (band),hl
        ld a,SITE_LOCAL_LAST_BAND_BYTE
        ld (band + 2),a
.x:     LEAVE K_BAND
        ld ixh,SITE_BUFFER_BASE >> 8
        jp back
        ENDM
e_b1:   BAND SITE_LOCAL_COPY_BAND, SITE_LOCAL_COPY_BAND + 3
e_b5:   BAND SITE_LOCAL_COPY_BAND + LEVEL5, SITE_LOCAL_COPY_BAND + LEVEL5 + 3

; the time won in this pass is spent here, so that the copy begins when the original's does
pad:    ld a,(V_DONE)
        or a
        ret nz
        ld hl,(V_CRED)
        ld de,C_COPY
        or a
        sbc hl,de
        ret c
        ret z
        ld a,h
        cp 0x40                                 ; not-address: more than a pass can win: below zero
        ret nc
.w:     ex (sp),hl                              ; 64 T at 28 MHz a round = 8 T
        ex (sp),hl
        dec hl
        ld a,h
        or l
        jr nz,.w
        ret

finish: ld hl,V_DONE
        ld a,(hl)
        ld (hl),1
        or a
        jr z,.n
        xor a                                   ; no part and no shot since the last pass
        ld (V_NS),a
.n:     ld a,1
        ld (V_PEND),a
        ld hl,V_UPD
        inc (hl)
        ret

; the finished list, in one burst, if it waits and the beam is outside the play area
show:   ld a,(V_PEND)
        or a
        ret z
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        jr nz,burst
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        cp SAFE_TOP
        jr c,burst
        cp PLAY_END
        ret c
burst:  xor a
        ld (V_PEND),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        ld hl,LIST
        ld a,(V_NS)
        ld d,a
        or a
        jr z,.o
        ld e,a
.b:     ld b,5
        otir
        dec e
        jr nz,.b
.o:     ld a,(V_ON)                             ; those shown before and not now
        sub d
        jr c,.d
        jr z,.d
        ld e,a
.h:     xor a
        out (c),a
        out (c),a
        out (c),a
        ld a,0x40                               ; hidden, still 5 bytes
        out (c),a
        xor a
        out (c),a
        dec e
        jr nz,.h
.d:     ld a,d
        ld (V_ON),a
        ret

; ---- A = arg, HL = record, D, E ----------------------------------------------------------------------------------------------
part:   ld (V_ARG),a
        xor a
        ld (V_FAST),a
        ld (V_UPS),a
        ld a,l
        ld (V_REC),a
        call begin
        ld a,(V_NS)
        ld (V_TILES),a
        ld a,(V_ARG)
        and 2
        ld a,SITE_FIGURE_TABLE >> 8
        jr z,.p
        ld a,SITE_LOCAL_LEVEL5_FIGURES >> 8
.p:     ld b,0
        cp h
        jr z,.t
        inc b                                   ; the objects' table, or the next page: the pictures half a cell on
        bit 0,e
        jr z,.t
        inc b
.t:     ld a,l                                  ; entry = D_REC + 128 x table + record / 2
        srl a
        and 0x7E
        ld l,a
        ld h,0
        srl b
        jr nc,.e
        set 7,l
.e:     ld a,b
        add a,h
        ld h,a
        ld c,(hl)
        inc l
        ld b,(hl)
        ld a,b
        or c
        jp z,lost
        ld h,b
        ld l,c                                  ; HL = entry: pieces, palette, y offset, x offset, width in bytes
        ld a,d
        add a,a
        inc hl
        inc hl
        sub (hl)
        jp p,.y
        and 0xFE                                ; cut at the top: whole pairs of lines
.y:     ld (V_RAW),a
        add a,40                                ; not-address: 32 + the play area's first line
        ld (V_TOP),a
        inc hl
        ld a,(V_ARG)
        rrca
        ld a,e
        jr c,.m
        sra a
        sub (hl)
        inc hl
        jr .x
.m:     sra a
        jr nc,.m2
        inc a
.m2:    add a,(hl)
        inc hl
        sub (hl)
        inc a
.x:     ld e,a                                  ; signed byte column of its left side
        ld c,(hl)                               ; C = bytes a line
        inc hl
        ld b,(hl)                               ; B = lines
        dec hl
        dec hl
        dec hl
        dec hl
        dec hl
        push hl
        push de
        ld a,(V_ARG)                            ; does the drawer get to its common end, and how many lines does it draw?
        ld d,a
        ld a,e
        add a,c                                 ; the column after its last one
        jp m,.slow
        jr z,.slow
        cp 28                                   ; not-address: columns
        jr c,.w
        ld a,28                                 ; not-address: columns
.w:     bit 7,e
        jr nz,.w2                               ; it begins left of the buffer: all of these columns
        sub e
        jr c,.slow
        jr z,.slow
.w2:    ld c,a                                  ; C = bytes a line that it draws
        ld a,(V_RAW)
        or a
        jp m,.cut
        ld l,a
        ld a,128                                ; not-address: lines
        sub l
        cp b
        jr c,.r
        ld a,b
        jr .r
.cut:   add a,b
        jp m,.slow
        jr z,.slow
.r:     ld b,a                                  ; time won: lines x the time a line of this width takes
        ld a,d
        and 1
        rlca
        rlca
        rlca
        or c
        ld hl,ROWT
        add hl,a
        ld e,(hl)
        ld d,b
        mul d,e
        ld a,1
        ld (V_FAST),a
        jr .add
.slow:  ld de,-C_SLOW
.add:   ld hl,(V_CRED)
        add hl,de
        ld de,C_PART
        or a
        sbc hl,de
        ld (V_CRED),hl
        pop de
        pop hl
        call place
        ld a,(V_TILES)                          ; less the time of its sprites and of the pieces sent
        ld b,a
        ld a,(V_NS)
        sub b
        ld e,a
        ld d,C_TILE
        mul d,e
        push de
        ld a,(V_UPS)
        ld e,a
        ld d,C_SEND
        mul d,e
        pop hl
        add hl,de
        ex de,hl
        ld hl,(V_CRED)
        or a
        sbc hl,de
        ld (V_CRED),hl
        ret
C_PART    EQU 7                                 ; not-address: units of 8 T: a part's hook, less what the drawer wins besides its lines
C_SLOW    EQU 52                                ; not-address: ... more when the drawer turns back at once
C_TILE    EQU 9                                 ; not-address: ... a sprite, its attributes sent too
C_SEND    EQU 55                                ; not-address: ... a piece sent
C_COPY    EQU 154                               ; not-address: ... the copy's hook
C_SHOT    EQU 60                                ; not-address: ... a shot's
; HL = entry (pieces, palette, y offset, x offset, bytes a line, lines), E = byte column (signed), V_TOP
place:  ld a,e
        rlca
        sbc a,a
        ld d,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,48                               ; not-address: 32 + the play area's first column
        ld (V_X0),hl
        ex de,hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        ld a,(V_REC)                            ; the fallen Joker's own two parts come first, then the body he shares: his colour too
        cp FALLEN
        jr nz,.k
        ld a,(V_LAST)
        cp JOKER
        jr nz,.k
        ld c,a
.k:     ld a,c
        ld (V_LAST),a
        ld a,(V_ARG)
        and 1
        rlca
        rlca
        rlca
        or c
        ld (V_PAL),a
        ld a,5
        add hl,a
        ld a,b
        or a
        ret z
; B pieces: dx, dx mirrored, dy, pattern number (2)
.l:     push bc
        ld c,(hl)
        inc hl
        ld a,(V_ARG)
        rrca
        jr nc,.s
        ld c,(hl)
.s:     inc hl
        ld a,(V_TOP)
        add a,(hl)                              ; sprite y: 40..167 is the play area
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld b,a
        cp 25                                   ; not-address: ends above the play area
        jr c,.n
        cp 168                                  ; not-address: begins below it
        jr nc,.n
        ld a,c
        rlca
        sbc a,a
        ld h,a
        ld l,c
        push de
        ld de,(V_X0)
        add hl,de
        pop de
        bit 7,h
        jr nz,.n
        ld a,h
        or a
        jr nz,.r
        ld a,l
        cp 33                                   ; not-address: ends left of it
        jr c,.n
        jr .g
.r:     dec a
        jr nz,.n
        ld a,l
        cp 8                                    ; not-address: 264 = begins right of it
        jr nc,.n
.g:     call piece
.n:     pop hl
        pop bc
        djnz .l
        ret

lost:   ld hl,V_LOST
        inc (hl)
        ret

; ---- D = line, L = twice the picture's number, E = column + 1 -------------------------------------------------------------------
shot:   ld (V_ARG),a
        ld a,0xFF
        ld (V_REC),a
        call begin
        push hl
        push de
        ld hl,(V_CRED)
        ld de,C_SHOT
        or a
        sbc hl,de
        ld (V_CRED),hl
        pop de
        pop hl
        ld h,D_SHOT >> 8
        set 7,l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or h
        jr z,lost
        ld a,d
        add a,40                                ; not-address: as above
        ld (V_TOP),a
        dec e
        jp place

; ---- a new list if the last one is finished; the level's pages; HL, DE kept ------------------------------------------------------
begin:  ld a,(V_ARG)
        rrca
        and 1
        ld b,a
        add a,DIR_PG
        nextreg 0x50,a
        ld a,(V_LEV)
        cp b
        jr z,.l
        ld a,b
        ld (V_LEV),a
        push hl                                 ; another level: none of the patterns is one of its own
        push de
        ld hl,SLOT
        ld de,SLOT + 1
        ld bc,511                               ; not-address: the table less one
        ld (hl),0xFF
        ldir
        ld hl,OWNER
        ld de,OWNER + 1
        ld bc,255                               ; not-address: the table less one
        ld (hl),0xFF
        ldir
        pop de
        pop hl
.l:     ld a,(V_DONE)
        or a
        ret z
        xor a
        ld (V_DONE),a
        ld (V_NS),a
        ld (V_LAST),a
        push hl
        ld hl,LIST
        ld (V_PTR),hl
        ld hl,0
        ld (V_CRED),hl
        pop hl
        ret

; ---- HL = sprite x, B = sprite y, DE = pattern number -> one more sprite ------------------------------------------------------------
piece:  ld a,(V_NS)
        cp MAXS
        jp nc,lost
        push hl
        push bc
        ld hl,SLOT
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr nz,.have
        ld (V_ID),de
        push hl
        call free
        pop hl
        jr c,.none
        ld (hl),a
        call send
.have:  ld e,a                                  ; stamped with this pass
        ld hl,STAMP
        add hl,a
        ld a,(V_UPD)
        ld (hl),a
        pop bc
        pop hl
        ld c,e
        ex de,hl
        ld hl,(V_PTR)
        ld (hl),e
        inc hl
        ld (hl),b
        inc hl
        ld a,(V_PAL)
        or d
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80
        ld (hl),a
        inc hl
        ld (V_PTR),hl
        ld hl,V_NS
        inc (hl)
        ret
.none:  pop bc
        pop hl
        jp lost

; a slot used neither in this pass nor in the one on show -> A, its old owner forgotten; carry: none
free:   ld a,(V_NEXT)
        ld c,a
        ld b,MAXS
        ld a,(V_UPD)
        ld d,a
.f:     ld hl,STAMP
        ld a,c
        add hl,a
        ld a,d
        sub (hl)
        cp 2
        jr nc,.ok
        inc c
        res 7,c
        djnz .f
        scf
        ret
.ok:    ld a,c
        inc a
        and 0x7F
        ld (V_NEXT),a
        ld hl,OWNER
        ld a,c
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        inc a
        jr z,.un
        push hl
        ld hl,SLOT
        add hl,de
        ld (hl),0xFF
        pop hl
.un:    ld de,(V_ID)
        ld (hl),d
        dec hl
        ld (hl),e
        ld a,c
        or a
        ret

; pattern V_ID to slot A. A kept
send:   push af
        srl a
        jr nc,.h
        or 0x80
.h:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(V_ID)                            ; page = first + number / 64, offset = 128 x the rest
        ld a,l
        and 63
        ld e,a
        add hl,hl
        add hl,hl
        ld a,(V_LEV)
        or a
        ld a,PAT_PG
        jr z,.l
        ld a,PAT_PG + PAT_STEP
.l:     add a,h
        nextreg 0x50,a
        ld d,128
        mul d,e
        ex de,hl
        ld bc,0x805B                            ; not-address: 128 bytes to the pattern port
        otir
        ld a,(V_LEV)
        add a,DIR_PG
        nextreg 0x50,a
        ld hl,V_UPS
        inc (hl)
        ld hl,(V_UPN)
        inc hl
        ld (V_UPN),hl
        pop af
        ret

; ---- the reveal begins (A and F are free): sprites on show go with the old view; a list never shown comes with the new one -------
e_rv:   ENTER
        ld a,(V_ON)
        or a
        jr z,.in
        ld a,1                                  ; (what a pass drew after the last copy was never on show)
        ld (V_DONE),a
        ld hl,e_pc
        jr .on
.in:    ld a,(V_DONE)
        or a
        jr nz,.x
        ld a,(V_NS)
        or a
        jr z,.x
        call cover
        call finish                             ; the level's first picture: its sprites wait behind the cover
        ld a,2
        ld hl,e_pu
.on:    ld (V_MELT),a
        nextreg 0x52,SCREEN_PG
        ld a,0xC3
        ld (SITE_LOCAL_PIECE_DRAW),a
        ld (SITE_LOCAL_PIECE_DRAW + 1),hl
        nextreg 0x52,STATE
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        nextreg 0x15,ORDER_L
        ld a,(V_PEND)
        or a
        call nz,burst                           ; all of it is covered: the beam does not matter
.x:     LEAVE K_REV
        ld a,(SITE_LOCAL_OPERAND_REVEAL)
        jp SITE_LOCAL_REVEAL + 3

; ---- one 4 x 4 piece: HL = buffer, DE = screen, C = its half of the byte, D' E' = the noise. The game's own work and its time;
; on Layer 2 black (e_pc: the old view's piece is gone) or see-through (e_pu: the new one's is there)
        MACRO PIECE colour
        HLIB_IFF_DI
        push af
        push bc
        HLIB_SPEED_IN_SP
        pop af
        pop bc                                  ; C = which half; the speed back on the stack
        push af
        ld a,d
        rrca
        rrca
        and 6
        ld b,a
        ld a,e
        rlca
        and 1
        or b
        add a,L2_PG
        nextreg 0x50,a                          ; the third of a third of Layer 2 with these lines
        push hl
        ld a,e
        rrca
        rrca
        and 0x18
        ld h,a
        ld a,d
        and 7
        or h
        ld h,a
        ld a,e
        add a,a
        add a,a
        add a,a
        bit 0,c
        jr z,.l
        add a,4
.l:     ld l,a                                  ; its first pixel
        ex (sp),hl
        ex de,hl                                ; HL = screen, DE = buffer, (SP) = Layer 2
        ld b,4
.r:     ld a,c
        cpl
        and (hl)
        ld (hl),a
        ld a,(de)
        and c
        or (hl)
        ld (hl),a
        inc h
        inc d
        ex (sp),hl
        ld a,colour
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        dec l
        dec l
        dec l
        inc h
        ex (sp),hl
        exx
        ld a,d
        xor e
        ld d,a
        out (0xFE),a
        exx
        ld a,PIECE_W
.w:     dec a
        jr nz,.w
        djnz .r
        pop hl
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop af
        HLIB_IFF_EI
        jp SITE_LOCAL_PIECE_DONE
        ENDM
PIECE_W   EQU 14                                ; not-address: rounds of the waiting loop a line, to the original's time
e_pc:   PIECE 0
e_pu:   PIECE CLEAR2

; ---- the reveal's end: POP AF / JP Z,nn / RET ------------------------------------------------------------------------------------
e_re:   ENTER
        ld a,(V_MELT)
        or a
        jr z,.x
        ld b,a
        xor a
        ld (V_MELT),a
        push bc
        nextreg 0x52,SCREEN_PG
        ld hl,SITE_LOCAL_PIECE_CODE & 0xFFFF
        ld (SITE_LOCAL_PIECE_DRAW),hl
        ld a,SITE_LOCAL_LAST_PIECE_BYTE
        ld (SITE_LOCAL_PIECE_DRAW + 2),a
        nextreg 0x52,STATE
        pop bc
        dec b
        push af
        call z,sprites_off
        call plain
        pop af
        call z,wipe                             ; (the coming view has taken its cover away itself)
.x:     LEAVE K_END
        pop af
        jp z,SITE_LOCAL_MUSIC_AFTER
        ret

; ---- XOR A / CALL nn: every cell black -----------------------------------------------------------------------------------------------
e_cl:   push af
        ENTER
        ld a,(V_ON)
        or a
        call nz,sprites_off
        LEAVE K_CLR
        pop af
        xor a
        call SITE_ATTR_WRITER
        jp SITE_SCREEN_CLEAR + 4

sprites_off:    xor a                                   ; no sprite on show, the list empty
        ld (V_NS),a
        inc a
        ld (V_DONE),a
        jp burst

plain:  ld bc,HW_PORT_LAYER2                    ; Layer 2 off
        xor a
        out (c),a
        nextreg 0x15,ORDER_N
        ret

wipe:   ld a,L2_PG                              ; ... see-through again
.p:     nextreg 0x50,a
        push af
        ld (V_ID),sp
        ld sp,0x2000                            ; not-address: the page's end, filled downwards
        ld hl,CLEAR2 * 257                      ; not-address: two pixels
        ld b,0
.f:
        DUP 16
        push hl
        EDUP
        djnz .f
        ld sp,(V_ID)
        pop af
        inc a
        cp L2_PG + 5                            ; not-address: lines 0-159
        jr nz,.p
        ret

; ---- Layer 2 over every sprite of the list: the picture now on the screen ------------------------------------------------------------
cover:  ld hl,LIST
        ld a,(V_NS)
        ld b,a
.s:     push bc
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        sub 32
        ld c,a
        and 7
        add a,23                                ; not-address: 16 + 7
        rrca
        rrca
        rrca
        and 3
        ld (V_CR),a
        ld a,c
        rrca
        rrca
        rrca
        and 31
        ld (V_CY),a
        ld a,(hl)
        rrca                                    ; carry = x bit 8
        ld a,e
        rra
        ld d,a                                  ; x / 2
        rrca
        rrca
        and 63
        sub 4                                   ; not-address: 32 pixels of border
        ld (V_CX),a
        ld a,e
        and 7
        add a,23                                ; not-address: 16 + 7
        rrca
        rrca
        rrca
        and 3
        ld (V_FIRST),a
        inc hl
        inc hl
        inc hl
        push hl
.row:   ld a,(V_CY)
        dec a
        cp 16                                   ; not-address: rows of the play area
        jr nc,.next
        ld a,(V_FIRST)
        ld (V_CN),a
        ld a,(V_CX)
        ld e,a
.col:   ld a,e
        sub 2
        cp 27                                   ; not-address: columns of the play area
        push de
        call c,cell
        pop de
        inc e
        ld hl,V_CN
        dec (hl)
        jr nz,.col
.next:  ld hl,V_CY
        inc (hl)
        ld hl,V_CR
        dec (hl)
        jr nz,.row
        pop hl
        pop bc
        djnz .s
        ret

cell:   ld a,(V_CY)                             ; E = column, V_CY = row: its 64 pixels
        ld d,a
        nextreg 0x50,UPPER_PG - 1               ; the screen at slot 0
        rrca
        rrca
        rrca
        and 3
        or 0x18                                 ; not-address: the cells' third pages
        ld h,a
        ld a,d
        rrca
        rrca
        rrca
        and 0xE0
        or e
        ld l,a
        ld a,(hl)                               ; its colours
        ld b,a
        and 7
        ld c,a
        ld a,b
        rrca
        rrca
        rrca
        and 8
        ld b,a
        or c
        ld c,a
        push hl
        ld hl,INKS
        add hl,a
        ld a,(hl)
        ld (V_INK),a
        pop hl
        ld a,(hl)
        rrca
        rrca
        rrca
        and 7
        or b
        push hl
        ld hl,INKS
        add hl,a
        ld a,(hl)
        ld (V_PAP),a
        pop hl
        ld a,d
        and 0x18
        ld h,a                                  ; HL = its first line on the screen
        ld a,d
        srl a
        srl a
        add a,L2_PG
        nextreg 0x53,a                          ; Layer 2 at slot 3
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        or LAYER_HI
        ld d,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld b,8
.l:     push bc
        ld c,(hl)
        ld b,8
.b:     rlc c
        ld a,(V_PAP)
        jr nc,.q
        ld a,(V_INK)
.q:     ld (de),a
        inc e
        djnz .b
        ld a,e
        sub 8
        ld e,a
        inc d
        inc h
        pop bc
        djnz .l
        nextreg 0x53,UPPER_PG
        ret
LAYER_HI  EQU 0x60                              ; not-address: slot 3's first page number of 256 bytes
rom_end:

; ---- start-up, from the loader's stub -------------------------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,3                          ; sprites and Layer 2 clipped at the play area
        nextreg 0x19,16
        nextreg 0x19,231
        nextreg 0x19,8
        nextreg 0x19,135
        nextreg 0x18,16
        nextreg 0x18,231
        nextreg 0x18,8
        nextreg 0x18,135
        ld bc,HW_PORT_LAYER2                    ; Layer 2 off, its picture in our bank, see-through colour the usual one
        xor a
        out (c),a
        nextreg 0x12,L2_BANK
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x14,CLEAR2
        nextreg 0x15,ORDER_N                    ; sprites on, over the ULA; the higher number in front
        ret
; Palette rows, one a figure kind: index 1 black (the drawing), 2 the kind's one fixed colour, 3 the outline. The engine's KINDS
; hold the same colours (verify compares them).
OUTLINE   EQU 0xB6                              ; not-address: dark white, every figure's outline
        MACRO FIGSET body
        DB 0, 0x00, body, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        ENDM
figpal: FIGSET 0xB6                             ; not-address: 0 Batman: dark white (the owner's player colour)
        FIGSET 0xB6                             ; not-address: 1 the Joker's men: black as Batman
        FIGSET 0xFF                             ; not-address: 2 shots, bombs, sparks, gas: bright white
        FIGSET 0xB4                             ; not-address: 3 falling stones, ladder: yellow
        FIGSET 0xE7                             ; not-address: 4 the Joker: bright magenta
        FIGSET 0x1C                             ; not-address: 5 acid drops: bright green
        FIGSET 0xE0                             ; not-address: 6 rats: bright red
        DUP 9
        FIGSET 0xB6                             ; not-address: 7-15 not used
        EDUP
setup_end:

        SAVEBIN "btmv_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "btmv_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

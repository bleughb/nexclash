; Through the Trap Door (Piranha, 1987, 48K): the figures on Layer 2 over the clean scenery.
;
; The game composes a map of 32 x 22 cells (set, tile, colour) from its objects, back to front, and draws the cells that
; differ from the last map into its own screen (bank 5). All of that runs on, byte for byte. The machine shows bank 7
; instead, which these hooks keep as the scenery alone, with the figures on a double Layer 2 picture over it:
;   h_clear  the map clear (one place, a constant time): the same clear at 28 MHz, the pass's cell list opened
;   h_scan   the search through the object list, once a layer, and the composing, at 28 MHz; each object found told figure
;            or scenery
;   h_cell   the end of each cell: cell, place in the picture data, set, tile and colour noted in the list
;   h_pass   before the game draws the map: the list becomes Layer 2 cells (the back picture); then the time saved is waited out
;   h_row    while the game draws, when 6 or 14 rows are drawn: Layer 2 and bank 7 change together, off the video beam's
;            picture, when the game has come to the figures that changed
;   h_bank5  where the game recolours or fills the whole screen: its own screen shown, Layer 2 off
;   h_back   the end of a run of colours (all are back at what they were): the clean picture again
;   h_room   the end of a room change: all scenery new at the next pass
;   h_panel, h_char   panel cells and characters: into bank 7 too
; The game may run with the ROM's interrupt routine on (the listed snapshot does), which also writes through the game's IY:
; the hooks that change IY or the memory map hold interrupts off; the others leave IY, the map and the ROM as they are, and
; each stack used here has room below it.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24                ; slot 1 for good: this code, its list, the ROM's character set at 0x3D00
DATA_PAGE EQU 25                ; slot 5 in h_pass: scenery maps
CUR_PAGE EQU 26                 ; slot 6: this pass's figure cells, touched cells, changed scenery
PREV_PAGE EQU 27                ; slot 7: the cells of Layer 2 picture 0 (and the next page: picture 1)
COL_PAGE EQU 29                 ; slot 7 while a cell is drawn: 8 colours x 256 pairs of nibbles x 4 pixels
BERK_PAGE EQU 30                ; the same with the player's own body colour
CUT_PAGE EQU 31                 ; the same for scenery in front: everything it covers clear
IDX_PAGE EQU 32                 ; slot 5 while a cell is drawn: 8 pages, picture place and tile -> mask, drawn picture
MASK_PAGE EQU 40                ; 2 pages of 8-byte masks
PTR_PAGE EQU 42                 ; slot 3 while the list is read: cell pointers
CODE2_PAGE EQU 43               ; slot 2 in h_pass: the code only it needs
L2_BANK0 EQU 22                 ; pages 44-49
L2_BANK1 EQU 25                 ; pages 50-55
IMG_PAGE EQU 56                 ; 16 pages of figure cells drawn once, each 8 x 8 in a 256 x 32 picture, 124 a page
IMG_PAGES EQU 16
IDX_PAGES EQU 8
ENTRIES EQU 0xA800              ; not-address: the first entry of an index page, at slot 5
ENTRY   EQU 11
SHADOW_PAGE EQU 14              ; bank 7's screen
ASIDE_PAGE EQU 15               ; bank 7's other half: a new scenery before it is shown
TRANS   EQU 0xE3
MARK    EQU 0xFE                ; no picture holds this colour: LDIX copies everything but it
ROWS    EQU 22
CELLS   EQU 704
MAPSIZE EQU CELLS * 3
SNEW    EQU 0xA100              ; not-address: scenery map of this pass (set | 0x20 visited | 0x80 figure, tile, colour)
SSHOWN  EQU SNEW + 0x1000       ; ... the one bank 7 shows, without the figure bit: address bit 12 apart
PTRS    EQU SNEW & 0x1FFF | 0x6000      ; not-address: slot 3: at 3 x cell the cell's address in CUR: address bits 15-14 apart
CUR     EQU 0xC000              ; not-address: 8 bytes a cell: last event (2), signature (5), number of events
TCUR    EQU CUR + CELLS * 8     ; the cells with a figure in this pass
SDIRTY  EQU TCUR + CELLS * 2    ; scenery cells that may have changed
PREV    EQU 0xE000              ; not-address: signature and number at the same offsets as CUR
TPREV   EQU PREV + CELLS * 8
WIN6    EQU 0xC000              ; not-address: slot 6 as a window on Layer 2 or bank 7
LINES   EQU 312
CLEAR_LINES EQU 308             ; the map clear's 69,038 T
CLEAR_T4 EQU 39450              ; not-address: 32 x the lines of four of them
BACK_LINES EQU 18
OWE_MIN EQU 64
ROW_LINES EQU 11                ; what h_row takes beyond its own count
COUNT_LINES EQU 25              ; counting the cells outside a new room
FIXED_LINES EQU 32              ; the hooks' other time, a pass; and 2 lines an object (measured, the panel's cells included)
LAST_LINE EQU 300               ; last video line a change of picture may start on
LAST_ALL EQU 236                ; ... with all scenery to copy (72 lines)
BERK    EQU 0x1F                ; the player's type

        INCLUDE "lib/hlib_iff.asm"
; A = 0xFB (EI) or 0 (NOP): what gives the caller's interrupt state back; interrupts off
        MACRO IFF_OFF
        HLIB_IFF_DI
        ld a,0
        jp po,$+5
        ld a,0xFB
        ENDM
        ORG 0x2000
page:
; ------------------------------------------------------------- the end of a cell
; The game has just composed a cell: A = the step to the next, DE = the cell's colour address, IX = the place in the picture
; (its colour byte, or its tile while one colour holds for all). The cell's event, 8 bytes, downwards: place, colour address,
; tile, colour byte, set + kind, object. (Not at 0xB41F, where the colour is written: the game reads the bytes 0xB41E-0xB422 as the
; window of "room 0".)
h_cell: ld (.bc + 1),bc
        ld (.sp + 1),sp
        ld sp,(v_lp)
        push ix
        push de
        ld a,(SITE_LOCAL_VAR_COLOUR)
        or a
        jr nz,.one
        ld a,(ix + 0)
.one:   ld c,a                  ; the picture's own colour byte, before any paper is taken from the cell below
        dec de
        ld a,(de)
        ld b,a
        push bc
        dec de
        ld a,c
        and 56
        jr nz,.own
        bit 7,(ix + 1)
        jr nz,.own
        ld a,(de)
.take:  or 0
        jr .put
.own:   ld a,(de)
.kind:  or 0
.put:   ld b,a
.obj:   ld c,0                  ; the object's number in this pass
        push bc
        inc de
        inc de
        ld (v_lp),sp
        ld a,(v_lp + 1)
        cp list_low / 256
        call c,list_full
.sp:    ld sp,0
.bc:    ld bc,0
        ld a,(ix + 1)
        cp 255                  ; the game's own two instructions
        jp z,SITE_LOCAL_PICTURE_END
        jp SITE_LOCAL_CELL_STEP

list_full:                      ; no room: the event is dropped (the next one takes its place)
        ld a,(v_lp)
        add a,8
        ld (v_lp),a
        ld a,(v_lp + 1)
        adc a,0
        ld (v_lp + 1),a
        ret

; ------------------------------------------------------------- the search through the object list, and the composing
; The game reads the whole list once a layer to find the objects of this room and layer, and composes each one found: the
; same steps, and the game's own composing, at 28 MHz. The time it took is counted; h_pass waits out what it would have
; taken at 3.5 MHz (v_k: how much faster this machine ran the map clear). Each object's kind goes into the cell hook: figure
; (0x40: bit 7 of byte 10 of a 13-byte record), the player (0x60) or scenery (0x20).
h_scan: nextreg 7,3
        push bc
        call tick
        ld hl,(v_el)
        ld (v_el0),hl
        xor a
        ld (v_objs),a
        pop bc
        ld d,0
.layer: ld ix,(SITE_LOCAL_VAR_LIST)
        ld e,6
.rec:   ld a,(ix + 0)
        cp 255
        jr z,.end
        cp 254
        jr nz,.r
        ld e,13
        inc ix
        ld a,(ix + 0)
.r:     cp b
        jr nz,.next
        ld a,c
        cp (ix + 1)
        jr nz,.next
        ld a,e
        cp 13
        jr nz,.scen
        bit 7,(ix + 10)
        jr z,.scen
        ld a,(ix + 8)
.type:  and 0x7F                ; (bit 7: on his way up)
        cp BERK
        ld a,0x40
        jr nz,.set
        ld a,0x60
        jr .set
.scen:  ld a,0x20
.set:   ld (h_cell.kind + 1),a
        or 0x80
        ld (h_cell.take + 1),a
        ld a,(v_objs)
        inc a
        ld (v_objs),a
        ld (h_cell.obj + 1),a
        exx
        push ix
        call SITE_LOCAL_OBJECT_DRAW
        pop ix
        exx
        push bc
        push de
        call tick
        pop de
        pop bc
.next:  add ix,de
        jr .rec
.end:   dec c
        jr nz,.layer
        push af
        push bc
        push de
        call tick
        ld hl,(v_el)
        ld de,(v_el0)
        or a
        sbc hl,de
        ld (v_comp),hl
        ld a,(v_spd)
        nextreg 7,a
        pop de
        pop bc
        pop af
        ld hl,(SITE_LOCAL_VAR_MAP)
        ret

; ------------------------------------------------------------- the video line
rdline: ld bc,HW_PORT_NEXT_REG_SELECT            ; -> DE = the line, 0 = the picture's first
        ld a,0x1E
        out (c),a
        inc b
        in d,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in e,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        cp d
        jr nz,rdline
        and 1
        ld d,a
        ret
tick:   call rdline             ; v_el += lines since the last tick
        ld hl,(v_line)
        ld (v_line),de
        ex de,hl
        or a
        sbc hl,de
        jr nc,.pos
        ld bc,LINES
        add hl,bc
.pos:   ld bc,(v_el)
        add hl,bc
        ld (v_el),hl
        ret

; ------------------------------------------------------------- the map clear, at 28 MHz
h_clear:
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        nextreg 7,3
        call rdline
        ld (v_line),de
        ld hl,0
        ld (v_el),hl
        ld hl,list_top
        ld (v_lp),hl
        ld hl,(v_ff)
        ld a,h
        or l
        jr nz,.game
        ld a,(SITE_LOCAL_VAR_MAP + 1)   ; a game's first pass has no map yet (address 0, the ROM)
        or a
        jr z,.game
        ld a,(v_k)
        or a
        jr z,.first
        ld hl,(SITE_LOCAL_VAR_MAP)      ; no cell outside the room: all of it, from the end down
        ld de,MAPSIZE
        add hl,de
        ld (.sp + 1),sp
        ld sp,hl
        ld de,0
        ld b,(MAPSIZE - 64) / 32
.push:  .16 push de
        djnz .push
.sp:    ld sp,0
        ld hl,(SITE_LOCAL_VAR_MAP)      ; its start with room for an interrupt's stack
        ld b,64
        xor a
.head:  ld (hl),a
        inc hl
        djnz .head
        ld hl,(SITE_LOCAL_VAR_MAP)
        ld de,MAPSIZE
        add hl,de
        jr .same
.first: call outside            ; (the game may have been saved in such a room)
        call gauge
.game:  call SITE_LOCAL_MAP_CLEAR
.same:  push hl
        call tick
        pop hl
        ld a,(v_spd)
        nextreg 7,a
        ld de,3                 ; as the game's routine leaves them
        ld bc,0
        xor a
        ret

; how fast this machine is at 28 MHz: four map clears of 69,038 T each, timed. v_k = 32 x as fast as at 3.5 MHz
gauge:  call tick
        ld hl,0
        ld (v_el),hl
        ld b,4
.c:     push bc
        call SITE_LOCAL_MAP_CLEAR
        pop bc
        djnz .c
        call tick
        ld hl,(v_ff)            ; less for the cells outside the room: 42 T each, 24 on this scale
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld hl,CLEAR_T4
        or a
        sbc hl,de
        ld de,(v_el)
        ld a,255
.d:     inc a
        cp 255
        jr z,.k
        or a
        sbc hl,de
        jr nc,.d
.k:     ld (v_k),a
        ret

; ------------------------------------------------------------- a pass
h_pass: ld (v_sp),sp
        ld sp,hstack
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
.neg_iff:
        IFF_OFF
        ld (.ei),a
        nextreg 7,3
        call rdline
        ld (v_line),de
        xor a
        ld (v_page),a
        nextreg 0x52,CODE2_PAGE
        nextreg 0x55,DATA_PAGE
        nextreg 0x56,CUR_PAGE
        ld a,(v_back)
        add a,PREV_PAGE
        ld (v_prev),a
        nextreg 0x57,a
        ld a,(SITE_LOCAL_VAR_MAP + 1)   ; ... and draws nothing
        or a
        jr nz,.map
        ld hl,list_top
        ld (v_lp),hl
.map:   call events
        call tick
        call cells
        call tick
        nextreg 0x55,DATA_PAGE
        ld hl,(v_sd)            ; anything to change? the back picture, the scenery, or the picture before
        ld de,SDIRTY
        or a
        sbc hl,de
        ld a,h
        or l
        ld hl,v_drawn
        or (hl)
        inc hl
        or (hl)                 ; v_drawn2: the last pass changed Layer 2
        inc hl
        or (hl)                 ; v_full
        jr z,.same
        ld hl,(v_sd)            ; the last line the change may start on, so that the beam comes to no cell before it is drawn:
        ld de,SDIRTY            ; 300 less half a line a cell; many cells, or a new room: all of it drawn aside first, then copied
        or a
        sbc hl,de
        srl h
        rr l
        ld a,h
        or a
        jr nz,.many
        ld a,l
        cp 129
        jr nc,.many
        ld a,(v_full)
        or a
        jr nz,.many
        srl l
        ld a,LAST_LINE - 192
        sub l
        jr .limit
.many:  call prepare
        call tick
        ld a,LAST_ALL - 192
.limit: ld (change.last + 1),a
        ld a,1
        ld (v_flip),a           ; a change of picture is due: when, pay says
.same:  ld hl,v_drawn
        ld a,(hl)
        ld (hl),0
        inc hl
        ld (hl),a
        call pay
        nextreg 0x52,10
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        call fastq
.neg_speed: nextreg 7,a
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
.ei:    nop
        jp SITE_LOCAL_MAP_COPY

; the game's copy has drawn 6, 14 or all 22 rows (E = 0xC0, D = the page of the next colour cell)
h_row:  ld a,d
        push hl
        ld hl,v_flip
        cp (hl)
        jp nz,.no
        ld (v_page),a
        ld (v_sp),sp
        ld sp,hstack
        push bc
        push de
        push ix
        push iy
.neg_iff:
        IFF_OFF
        ld (.ei),a
        ld a,(v_fast)
        or a
        jp nz,.repaid
.place: nextreg 7,3
        call rdline
        ld (v_line),de
        ld hl,0
        ld (v_el),hl
        nextreg 0x52,CODE2_PAGE
        nextreg 0x55,DATA_PAGE
.hold:  call tick
        ld hl,(v_el)
        ld de,(v_hold)
        or a
        sbc hl,de
        jr c,.hold
        call change
        ld a,(v_flip)           ; a second part, due by now too?
        or a
        jr z,.done
        ld hl,v_page
        cp (hl)
        jr c,.again
        jr nz,.done
.again: ld hl,(v_hold)          ; counted without the first part's delay, which is in v_el here
        ld de,(v_dly)
        add hl,de
        ld (v_hold),hl
        jr .hold
.done:  call tick
        ld hl,(v_el)            ; paid back at the next pass
        ld de,(v_debt)
        add hl,de
        add hl,ROW_LINES
        ld (v_debt),hl
        nextreg 0x52,10
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        call fastq
.sp:    nextreg 7,a
        pop iy
        pop ix
        pop de
        pop bc
        ld sp,(v_sp)
.ei:    nop
.no:    pop hl
        ld a,d
        cp 90
        jp nz,SITE_LOCAL_COPY_GOON
        ret                     ; the end of the copy, as in the game
.repaid: dec a                  ; the game drew at 28 MHz, to pay back: what that saved
        ld (v_real),a
        ld b,a
        xor a
        ld (v_fast),a
        cp b
        jr nz,.r0
        ld (v_flip),a
.r0:    call tick
        ld a,(v_el)             ; lines x v_k / 32 at 3.5 MHz
        ld e,a
        ld a,(v_k)
        ld d,a
        mul d,e
        ex de,hl
        ld b,5
        call halve
        ld a,(v_el + 1)
        or a
        jr z,.r1
        ld a,(v_k)
        ld e,a
        ld d,8
        mul d,e
        add hl,de
.r1:    ld de,(v_el)
        or a
        sbc hl,de
        ld de,(v_debt)
        ex de,hl
        or a
        sbc hl,de
        bit 7,h
        jr z,.r3
        ex de,hl                ; more than was owed: waited out
        ld hl,0
        or a
        sbc hl,de
        ld de,(v_el)
        add hl,de
        ld (v_goal),hl
.r2:    call tick
        ld hl,(v_el)
        ld de,(v_goal)
        or a
        sbc hl,de
        jr c,.r2
.r3:    ld (v_debt),hl
        ld a,(v_real)
        or a
        jp nz,.place            ; and here the picture changes
        ld a,(v_spd)
        jp .sp

; the speed for the game's drawing: its own; or, with time owed, 28 MHz as far as the next place with something to do:
; nobody sees it draw (-> A; h_row puts the speed back there, and waits out what was gained too much)
fastq:  ld a,(v_spd)
        or a
        ret nz
        ld a,(v_page)
        cp 0x5A
        jr nc,.no               ; it is the end
        ld a,(v_shown)
        or a
        jr z,.no                ; it is seen
        ld hl,(v_debt)
        ld de,OWE_MIN
        or a
        sbc hl,de
        jr c,.no
        ld b,2                  ; the picture changes there
        ld hl,v_flip
        ld a,(hl)
        or a
        jr nz,.to
        ld (hl),0x5A
        dec b                   ; or it has: up to the end
.to:    ld a,b
        ld (v_fast),a
        ld hl,0
        ld (v_el),hl
        call rdline
        ld (v_line),de
        ld a,3
        ret
.no:    xor a
        ret

; the change of picture: Layer 2 and bank 7, below the television's picture
change: xor a
        ld (v_flip),a
        nextreg 0x55,DATA_PAGE
.beam:  call tick
        ld hl,(v_line)
        ld de,-192
        add hl,de
        jr nc,.beam             ; the picture is being shown
        ld a,l
.last:  cp 0
        jr nc,.beam             ; too late: the next frame
.now:   ld a,(v_split)
        or a
        jp nz,part              ; the upper rows first
        nextreg 0x62,0          ; the copper stops: one picture again
        ld a,(v_back)           ; the picture just made is shown, the other is next
        or a
        jr nz,.b1
        nextreg 0x12,L2_BANK0
        jr .sw
.b1:    nextreg 0x12,L2_BANK1
.sw:    xor 1
        ld (v_back),a
        call scenery
        ld a,(v_shown)
        or a
        ret nz
        jp show7

; the time the clear and this hook should take in all, less what they took: waited out, or owed. A change of picture that
; is due before the game would draw falls into the wait
pay:    ld a,(v_spd)            ; the player runs the machine faster: no wait
        or a
        jr z,.count
        ld hl,0
        ld (v_debt),hl
        ld a,(v_flip)
        or a
        ret z
        jp change
.count: ld a,(v_comp)           ; the composing: lines x v_k / 32
        ld e,a
        ld a,(v_k)
        ld d,a
        mul d,e
        ex de,hl
        ld b,5
        call halve
        ld a,(v_comp + 1)
        or a
        jr z,.low
        ld a,(v_k)
        ld e,a
        ld d,8
        mul d,e
        add hl,de
.low:   push hl
        ld hl,list_top          ; less the cell hook's part of it: 3/2 lines a cell
        ld de,(v_lp)
        or a
        sbc hl,de               ; 8 a cell
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl               ; 96 a cell
        ld b,6
        call halve
        push hl
        ld hl,(v_ff)            ; and 3/16 line for each cell outside the room: the clear was shorter
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld b,4
        call halve
        pop de
        add hl,de
        ld a,(v_objs)
        add hl,a
        add hl,a
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ld bc,CLEAR_LINES - FIXED_LINES
        add hl,bc
        ld de,(v_debt)
        or a
        sbc hl,de
        push hl
        call tick
        pop hl
        ld de,(v_el)
        or a
        sbc hl,de
        push hl                 ; lines left (below 0: owed)
        ld a,(v_flip)
        or a
        call nz,plan
        pop hl
        push hl                 ; plan took its time too
        ld hl,(v_el)
        ld (v_el0),hl
        call tick
        ld hl,(v_el)
        ld de,(v_el0)
        or a
        sbc hl,de
        ld a,l
        cp 16
        jr c,.short
        ld (v_ptime),hl         ; (plan did run)
.short: ex de,hl
        pop hl
        or a
        sbc hl,de
        ld de,0
        bit 7,h
        jr z,.left
        ex de,hl                ; owed: DE = -HL, HL = 0
        ld hl,0
        or a
        sbc hl,de
        ex de,hl
        ld hl,0
.left:  ld (v_debt),de
        ld de,(v_el)
        add hl,de
        ld (v_goal),hl
.wait:  ld a,(v_flip)
        dec a
        jr nz,.w1
        ld hl,(v_el)            ; due in the wait: from v_when lines on
        ld de,(v_when)
        or a
        sbc hl,de
        bit 7,h
        call z,change
.w1:    ld hl,(v_goal)          ; time for a cell drawn ahead?
        ld de,(v_el)
        or a
        sbc hl,de
        jr c,.w2
        ld de,16
        sbc hl,de
        call nc,ahead
.w2:    call tick
        ld hl,(v_el)
        ld de,(v_goal)
        or a
        sbc hl,de
        jr c,.wait
        ld a,(v_flip)
        dec a
        jr z,.wait              ; still due: the game's drawing waits for it
        ld de,(v_debt)
        add hl,de
        ld (v_debt),hl
        ret

halve:  srl h
        rr l
        djnz halve
        ret

; BC = a cell's place in CUR -> A = its Layer 2 page, at slot 6, DE = its first byte there. BC, HL kept.
l2at:   ld a,b
        and 0x1F
        rrca
        rrca
        and 7
        ld d,a
        ld a,(v_back)
        or a
        ld a,L2_BANK0 * 2
        jr z,.p
        ld a,L2_BANK1 * 2
.p:     add a,d
        nextreg 0x56,a
        push af
        ld a,b
        and 3
        rlca
        rlca
        rlca
        or WIN6 / 256
        ld d,a
        ld e,c
        pop af
        ret

; the 8 x 8 pixels at DE in colour A; DE kept, HL and B lost
fill:   ld h,d
        ld l,e
        ld b,8
.r:
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        ld l,e
        inc h
        djnz .r
        ret

; ------------------------------------------------------------- which picture the machine shows
; port 0x7FFD puts the ROM into slot 1: these bytes stand in the ROM image the game's machine shows there too
show7:  ld a,0x38
        call page7
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        ld a,1
        ld (v_shown),a
        dec a
        ld (v_had),a
        ret
page7:  push af
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,8
        out (c),a
        inc b
        in a,(c)
        or 0x80                 ; 48K paging unlocked for the next write, which locks it again
        out (c),a
        ld bc,HW_PORT_PAGING_7FFD
        pop af
        out (c),a
        nextreg 0x51,CODE_PAGE
        ret
show5:  push bc
        call own5
        ld a,1
        ld (v_full),a
        ld (v_had),a            ; bank 7 and Layer 2 keep the picture
        pop bc
        ret
own5:   ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        ld a,0x30
        call page7
        xor a
        ld (v_shown),a
        ret
h_bank5: push af
        ld a,(v_shown)
        or a
        call nz,show5
        pop af
        ld hl,HW_ATTR
        ret
; all in one colour (the menu, a game's start): what was shown does not come back, the game's own screen stays
h_fill: call h_bank5
.gone:  push af
        xor a
        ld (v_had),a
        pop af
        ret
; the run took every colour once or three times round, and made all bright: the picture kept is right again but for that
h_back: push af
        push bc
        ld a,(v_had)
        or a
        jr z,.no
        IFF_OFF
        ld (.ei),a
        call fast
        nextreg 0x56,SHADOW_PAGE
        ld hl,WIN6 + HW_SCREEN_SIZE
        ld bc,CELLS
.c:     set 6,(hl)
        cpi
        jp pe,.c
        nextreg 0x56,0
        call show7
        ld hl,(v_debt)
        add hl,BACK_LINES
        ld (v_debt),hl
        ld a,(v_spd2)
        nextreg 7,a
.ei:    nop
.no:    pop bc
        pop af
        ld hl,SITE_LOCAL_MAP_A
        ret
h_room: pop ix
        push af
        push bc
        push de
        push hl
        call fast
        ld a,1
        ld (v_full),a
        call outside
        ld hl,(v_debt)
        add hl,COUNT_LINES
        ld (v_debt),hl
        ld a,(v_spd2)
        nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        ret
; the cells outside the room (marked in both maps) counted: the next map clear must know them
outside: ld hl,SITE_LOCAL_MAP_A
        ld de,0
        ld bc,CELLS
.c:     ld a,(hl)
        inc a
        jr nz,.n
        inc de
.n:     add hl,3
        dec bc
        ld a,b
        or c
        jr nz,.c
        ld (v_ff),de
        ret
fast:   ld bc,HW_PORT_NEXT_REG_SELECT     ; the speed kept in v_spd2, 28 MHz
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd2),a
        nextreg 7,3
        ret

; ------------------------------------------------------------- panel cells and characters: into bank 7 too
h_panel: call SITE_LOCAL_CELL_DRAW
        push af
        push bc
        push de
        push hl
        push ix
        pop hl
        call copycell
        pop hl
        pop de
        pop bc
        pop af
        ret
h_char: push af                 ; HL = the colour cell of the lower half, BC = 32
        push bc
        push de
        push hl
        call copycell
        pop hl
        push hl
        call nofigure
        pop hl
        push hl
        ld bc,-32
        add hl,bc
        push hl
        call copycell
        pop hl
        call nofigure
        pop hl
        pop de
        pop bc
        pop af
        and a
        sbc hl,bc
        ret
; HL = a colour cell of the game's screen with a character: a figure shown there goes, as in the game's own picture
nofigure: ld a,(v_shown)
        or a
        ret z
        ld bc,CUR / 8 - HW_ATTR         ; -> its place in CUR
        add hl,bc
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        cp CUR / 256 + ROWS
        ret nc
        ex de,hl
        IFF_OFF
        ld (.ei),a
        call fast
        ld b,d
        ld c,e
        ld a,(v_back)
        xor 1
        ld (v_back),a           ; (the picture shown, for l2at)
        add a,PREV_PAGE
        push af
        push bc
        call l2at
        ld a,TRANS
        call fill
        pop hl
        pop af
        nextreg 0x56,a
        ld a,l
        or 7
        ld l,a
        ld (hl),0xFF            ; nothing a later pass can take for the same
        ld a,(v_back)
        xor 1
        ld (v_back),a
        nextreg 0x56,0
        ld a,(v_spd2)
        nextreg 7,a
.ei:    nop
        ret
; HL = a colour cell of the game's screen: the cell to bank 7
copycell: ex de,hl
        IFF_OFF
        ld (.ei),a
        call fast
        ex de,hl
        nextreg 0x56,SHADOW_PAGE
        ld d,h
        ld e,l
        set 7,d
        ld a,(hl)
        ld (de),a
        ld a,h
        add a,a
        add a,a
        add a,a
        and 0x5B
        ld h,a
        ld d,a
        set 7,d
        ld b,8
.b:     ld a,(hl)
        ld (de),a
        inc h
        inc d
        djnz .b
        nextreg 0x56,0
        ld a,(v_spd2)
        nextreg 7,a
.ei:    nop
        ret
code_end:

; ------------------------------------------------------------- variables
v_lp:   dw list_top             ; the list's last event
v_sp:   dw 0
v_spd:  db 0
v_spd2: db 0
v_line: dw 0
v_el:   dw 0
v_goal: dw 0
v_comp: dw 0                    ; lines the composing took
v_el0:  dw 0
v_k:    db 0
v_objs: db 0
v_debt: dw 0
v_back: db 0                    ; the Layer 2 picture not shown
v_prev: db 0
v_tc:   dw 0
v_tpp:  dw 0
v_tp0:  dw TPREV                ; ends of the two pictures' lists
v_tp1:  dw TPREV
v_sd:   dw 0
v_seenp: dw 0
v_new:  dw 0
v_gone: dw 0
v_flip: db 0                    ; 0 no change of picture due, 1 due in the wait, 0x58-0x5A when the game has drawn 6, 14, 22 rows
v_hold: dw 0                    ; lines to wait at that place first
v_when: dw 0                    ; v_flip = 1: the line count from which the change is due
v_split: db 0                   ; the change comes in two parts: the first row of the second part (0: in one)
v_page: db 0
v_fast: db 0                    ; the game draws at 28 MHz: 1 to the end of the copy, 2 to the place of the change
v_real: db 0
v_dly:  dw 0                    ; lines the first part holds the drawing up at its place
v_ptime: dw 70                  ; lines plan took the last time
second: ds 5,0                  ; v_flip, v_hold, v_when of the second part
v_drawn: db 0                   ; this pass changed the back picture (keep the order: h_pass)
v_drawn2: db 0
v_full: db 1
v_had:  db 0                    ; bank 7 and Layer 2 hold the last picture, not shown
v_shown: db 0                   ; 0 the game's screen, 1 bank 7 and Layer 2
v_ff:   dw 0                    ; cells outside the room
v_miss: dw 0
v_ntick: db 32
r_ev:   dw 0
r_last: dw 0
r_cols: dw 0
r_kind: db 0
r_page: db 0
r_img:  db 0
r_ent:  dw 0
v_bp:   db 0                    ; the next entry to draw ahead: its index page, its address
v_ba:   dw ENTRIES
r_dest: dw 0
v_ipage: db IMG_PAGE            ; where the next drawn figure cell goes
v_iat:  dw WIN6 + 8
        ALIGN 32
work:   ds 16,0
regblock: ds 20,0
        ds 160,0
hstack:
        ds 64,0                 ; an interrupt on the list's stack
        ds (0x2C00 - $) & 0x7FFF,0      ; not-address: room for 544 events (485 at most in the recording)
list_low EQU $ & 0xFF00         ; not-address: a page mask
        ds 0x3D00 - $,0
list_top:
        ds HW_ATTR_SIZE,0            ; the ROM's character set, put there by the engine
page_end:
        ASSERT list_low + 8 * 544 <= list_top
        ASSERT SDIRTY + 2 * ((list_top - list_low) / 8) + 32 <= 0xE000   ; not-address: the page's end

; ============================================================= the second code page: slot 2, in h_pass only
        ORG 0x4000              ; not-address: slot 2 while h_pass runs
page2:
; ------------------------------------------------------------- the list -> this pass's scenery map and figure cells
events: ld (.sp + 1),sp
        ld sp,SNEW + MAPSIZE
        ld de,0
        ld b,MAPSIZE / 32
.clr:   .16 push de
        djnz .clr
.sp:    ld sp,0
        nextreg 0x53,PTR_PAGE
        ld a,(v_lp)
        ld (.el + 1),a
        ld a,(v_lp + 1)
        ld (.eh + 1),a
        ld iy,TCUR
        ld ix,0                 ; scenery cells of this pass
        ld hl,SDIRTY
        ld (v_sd),hl
        ld hl,0
        ld (v_new),hl
        ld hl,SNEW              ; BC = from the game's map to this one
        ld de,(SITE_LOCAL_VAR_MAP)
        or a
        sbc hl,de
        ld b,h
        ld c,l
        ld (.bc + 1),bc
        ld de,list_top
.next:  ld a,e
.el:    cp 0
        jr nz,.ev
        ld a,d
.eh:    cp 0
        jp z,.end
        ld a,e
.ev:    sub 3
        ld e,a
        jr nc,.e1
        dec d
.e1:    ld a,(de)
        ld h,a
        dec e
        ld a,(de)
        ld l,a
        add hl,bc               ; HL = the scenery map's colour byte of the cell
        ld a,h
        cp (SNEW + MAPSIZE) / 256
        jr nc,.high
.in:    dec e
        dec e
        dec e                   ; the set and kind
        ld a,(de)
        bit 6,a
        jp nz,.fig
        add a,a
        inc e
        ld a,(de)
        jr c,.take
.own:   ld (hl),a               ; written, and compared with what bank 7 shows, byte by byte
        set 4,h
        cp (hl)
        jr nz,.s1
        dec hl
        inc e
        ld a,(de)
        cp (hl)
        jr nz,.s2
        res 4,h
        ld (hl),a
        dec hl
        dec e
        dec e
        ld a,(hl)
        or a
        jr nz,.old
        inc ix
        ld a,(de)
        and 0x3F
        ld (hl),a
        set 4,h
        cp (hl)
        jr nz,.s3
.done:  dec e
        jp .next
.high:  jr nz,.out              ; below the map: the game draws there too, nothing shows
        ld a,l
        cp (SNEW + MAPSIZE + 2) & 255
        jr c,.in
.out:   dec e
        dec e
        dec e
        dec e
        jr .next
.take:  ld a,(hl)               ; the paper of the scenery below; a solid cell's ink
        bit 6,a
        jr z,.pap
        add a,a
        add a,a
        add a,a
.pap:   and 56
        ld (hl),a
        ld a,(de)
        and 0xC7
        or (hl)
        jr .own
.s1:    dec hl                  ; another colour
        inc e
        ld a,(de)
.s2:    res 4,h                 ; another tile
        ld (hl),a
        dec hl
        dec e
        dec e
        ld a,(hl)
        bit 5,a
        jr nz,.s2b
        inc ix
        call isnew
.s2b:   call oldset
        jr .dirty
.s3:    res 4,h                 ; another set, or nothing before
        call isnew
.dirty: push de
        ld de,(v_sd)
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_sd),hl
        pop de
        jr .done
.old:   bit 5,a                 ; the cell holds something of this pass: scenery, or a figure (bit 7) this one stands before
        jr nz,.o1
        inc ix
        call isnew
.o1:    call oldset
        ld a,(hl)
        and 0x7F
        set 4,h
        cp (hl)
        jr z,.done
        res 4,h
        jr .dirty
.fig:   dec hl
        dec hl
        ld a,(hl)
        bit 7,a
        jr nz,.more
        set 7,(hl)
        ld a,h                  ; its first figure: the cell's place in CUR
        xor (SNEW ^ PTRS) / 256
        ld h,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (iy + 0),l
        ld (iy + 1),h
        inc iy
        inc iy
        dec e
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,e
        add a,6
        ld e,a
        ld a,(de)               ; place
        ld (hl),a
        inc l
        inc e
        ld a,(de)
        ld (hl),a
        inc l
        dec e
        dec e
        dec e
        dec e
        ld a,(de)               ; tile
        ld (hl),a
        inc l
        dec e
        ld a,(de)
        ld (hl),a
        inc l
        dec e
        ld a,(de)
        ld (hl),a
        inc l
        ld (hl),1
        dec e
        ld h,d                  ; the event is its own next one
        ld a,e
        add a,4
        ld l,a
        ld (hl),e
        inc l
        ld (hl),d
        jp .next
.more:  call append
.bc:    ld bc,0
        dec e
        jp .next
.end:   ld (v_tc),iy
        nextreg 0x53,11
        ld hl,(v_seenp)         ; scenery cells gone: those before + new ones - those now
        ld de,(v_new)
        add hl,de
        push ix
        pop de
        ld (v_seenp),de
        or a
        sbc hl,de
        ld a,h
        or l
        ret z
        ld (v_gone),hl          ; looked for, and put into the list as changed
        ld ix,CELLS
        ld hl,SSHOWN
        ld de,SNEW
.g:     ld a,(de)
        xor (hl)
        and 0x20
        jr nz,.g1
.g2:    add hl,3
        add de,3
        dec ixl
        jr nz,.g
        dec ixh
        jp p,.g
        ret
.g1:    ld a,(hl)
        or a
        jr z,.g2
        push hl
        ld hl,(v_sd)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_sd),hl
        ld hl,(v_gone)
        dec hl
        ld (v_gone),hl
        ld a,h
        or l
        pop hl
        jr nz,.g2
        ret

isnew:  set 4,h                 ; HL = the cell: did bank 7 show no scenery there?
        ld a,(hl)
        res 4,h
        or a
        ret nz
        push hl
        ld hl,(v_new)
        inc hl
        ld (v_new),hl
        pop hl
        ret
oldset: ld a,(hl)               ; the set byte, the figure bit kept; before a figure: an event of its cell too
        and 0x80
        ld (hl),a
        ld a,(de)
        and 0x3F
        or (hl)
        ld (hl),a
        ret p
        push hl
        push bc
        call append
        pop bc
        pop hl
        ret

; HL = the cell in the scenery map, DE = the event + 1: the event joins its cell's others, behind the last; the signature
; takes it in. DE kept, BC lost.
append: ld a,e
        add a,5
        ld e,a
        ld a,(de)
        ld c,a
        inc e
        ld a,(de)
        ld b,a                  ; BC = its place
        ld a,e
        sub 7
        ld e,a                  ; DE = the event
        ld a,h
        xor (SNEW ^ PTRS) / 256
        ld h,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push bc
        ld c,(hl)
        inc l
        ld b,(hl)               ; BC = the last event before
        ld a,(bc)
        ex de,hl
        cp (hl)
        ex de,hl
        jr z,.again
        ld (hl),d
        dec l
        ld (hl),e
        inc l
        push hl
        ld h,b
        ld l,c
        set 2,l
        ld a,(hl)
        ld (hl),e
        inc l
        ld b,(hl)
        ld (hl),d
        ld h,d
        ld l,e
        set 2,l
        ld (hl),a
        inc l
        ld (hl),b
        pop hl
.mix:   pop bc
        inc l
        ld a,(hl)
        rlca
        adc a,c
        ld (hl),a
        inc l
        ld a,(hl)
        rla
        adc a,b
        ld (hl),a
        inc l
        inc e
        inc e
        inc e
        ex de,hl
        ld c,(hl)
        dec l
        ld b,(hl)
        dec l
        ex de,hl
        ld a,(hl)
        rla
        adc a,c
        ld (hl),a
        inc l
        ld a,(hl)
        rla
        adc a,b
        ld (hl),a
        inc l
        ld a,(de)
        ld c,a
        ld a,(hl)
        rla
        adc a,c
        ld (hl),a
        inc l
        inc (hl)
        ret
.again: push hl                 ; the same object draws the cell again: its new cell stands for the old one, as in the game
        push de
.paper: inc e                   ; and if it takes its paper from below, the old one gives it: Berk's shoulder on his wing
        ld a,(de)               ; set and kind
        rlca
        jr nc,.kept
        ld h,b
        ld l,c
        inc l
        ld a,(hl)
        ld (.low + 1),a
        inc l
        ld a,(hl)               ; the old one's colour byte: a solid cell gives its ink, another its own paper
        bit 6,a
        jr z,.pap
        add a,a
        add a,a
        add a,a
        jr .give
.pap:   ld l,a
.low:   ld a,0
        rlca
        ld a,l
        jr c,.kept              ; it had none of its own
.give:  and 56
        jr z,.kept
        ld l,a
        ld a,(de)
        and 0x7F                ; now a cell with a paper of its own
        ld (de),a
        inc e
        ld a,(de)
        and 0xC7
        or l
        ld (de),a
.kept:  pop de
        push de
        ld h,b
        ld l,c
        ex de,hl
        ld b,4
        jr .c1
.c:     inc l                   ; (the link of the old event stays: bytes 4 and 5)
        inc e
.c1:    ld a,(hl)
        ld (de),a
        djnz .c
        ld a,l
        add a,3
        ld l,a
        ld a,e
        add a,3
        ld e,a
        ld a,(hl)
        ld (de),a
        inc l
        inc e
        ld a,(hl)
        ld (de),a
        pop de
        pop hl
        jr .mix

; ------------------------------------------------------------- the back Layer 2 picture: its cells that changed
cells:  ld hl,rowfig            ; the rows with figures: 2 this pass's, 1 the last pass's
        ld b,ROWS
.zero:  srl (hl)
        inc hl
        djnz .zero
        ld a,(v_back)           ; the list of the cells this picture held
        or a
        ld hl,v_tp0
        jr z,.p
        inc hl
        inc hl
.p:     ld (v_tpp),hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,TPREV
.clr:   ld a,l
        cp e
        jr nz,.c1
        ld a,h
        cp d
        jr z,.fresh
.c1:    ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,c
        or 7
        ld c,a
        ld a,(bc)
        or a
        jr nz,.clr
        push hl
        push de
        set 5,b
        ld (bc),a
        res 5,b
        ld a,c
        and 0xF8
        ld c,a
        call l2at
        ld a,TRANS
        call fill
        nextreg 0x56,CUR_PAGE
        ld a,1
        ld (v_drawn),a
        pop de
        pop hl
        jr .clr
.fresh: ld hl,TCUR
        ld de,TPREV
.nx:    ld bc,(v_tc)
        ld a,l
        cp c
        jr nz,.t1
        ld a,h
        cp b
        jr z,.last
.t1:    ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld c,a
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld b,a
        push hl
        push de
        and 0x1F                ; its row holds a figure
        ld hl,rowfig
        add hl,a
        set 1,(hl)
        ld h,b
        ld a,c
        add a,7
        ld l,a
        ld d,h
        ld e,l
        set 5,d
        ld b,6
        push hl
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.diff
        dec l
        dec e
        djnz .cmp
        pop hl
        ld (hl),0
        jr .nxt
.diff:  ld a,(hl)
        ld (de),a
        dec l
        dec e
        djnz .diff
        pop hl
        ld (hl),0
        ld a,l
        and 0xF8
        ld l,a
        call render
        ld a,1
        ld (v_drawn),a
        ld hl,v_ntick           ; the time counted now and then: a busy pass is longer than a frame
        dec (hl)
        jr nz,.nxt
        ld (hl),32
        call tick
.nxt:   pop de
        pop hl
        jr .nx
.last:  ld hl,(v_tpp)
        ld (hl),e
        inc hl
        ld (hl),d
        ret

; one cell of the back picture from its events, back to front. HL = its place in CUR
render: ld c,(hl)               ; the last event
        inc l
        ld b,(hl)
        dec l
        push bc
        ld b,h
        ld c,l
        call l2at
        ld (r_page),a
        ld (r_dest),de
        pop hl
        ld (r_last),hl
        ld a,MARK               ; the first figure is copied whole, clear pixels too
        ld (r_skip + 1),a
.ev:    set 2,l                 ; the next event
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld (r_ev),hl
        inc l
        ld a,(hl)               ; set, kind
        ld (r_kind),a
        inc l
        ld c,(hl)               ; colour byte
        inc l
        ld b,(hl)               ; tile
        bit 6,a
        jp z,render_cut
        call find
        ld (r_ent),hl
        jr z,.none              ; not in the table
        inc hl                  ; HL = the entry's mask: page, address, colour byte, kind of its drawn picture behind
        inc hl
        ld a,(hl)
        or a
        jr z,.make
        ld (r_img),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        cp c
        jr nz,.new              ; the same tile in other colours now: drawn aside, not kept
        inc hl
        ld a,(r_kind)
        cp (hl)
        jr nz,.new
        ex de,hl
        ld a,(r_img)
        jr copy
.none:  ld hl,0
        ld (r_ent),hl
.new:   ld a,IMG_PAGE           ; (the first picture of the first page is the place for that)
        ld hl,WIN6
        push af
        push hl
        call draw
        pop hl
        set 5,h
        pop af
        jr copy
.make:  call make
        jr nz,.new
; A = page, HL = address (slot 7) of a drawn cell -> the cell of the back picture, clear pixels skipped but in the first
copy:   nextreg 0x57,a
        ld a,(r_page)
        nextreg 0x56,a
        ld de,(r_dest)
        ld a,l
        ld (copyrow.l1 + 1),a
        ld a,e
        ld (copyrow.e1 + 1),a
        cp 0xF8
        ld a,0x14               ; INC D
        jr nz,.d
        xor a                   ; the last column: DE goes into the next line by itself
.d:     ld (copyrow.i1),a
        ld ixl,8
r_skip: ld a,MARK
copyrow:
        DUP 8
        ldix
        EDUP
.i1:    inc d
        inc h
.e1:    ld e,0
.l1:    ld l,0
        dec ixl
        jp nz,copyrow
        ld a,TRANS
        ld (r_skip + 1),a
        jr evnext

render_cut:                     ; scenery in front: what it covers shows bank 7
        nextreg 0x57,CUT_PAGE
        ld de,(r_dest)
        ld (draw.de + 1),de
        ld a,e
        ld (rows.x + 1),a
        ld a,(r_page)
        nextreg 0x56,a
        ld a,(r_kind)
        rlca
        jr c,.part
        ld a,c
        and 56
        jr z,.part
        ld a,TRANS
        call fill
        jr evnext
.part:  call mask
        xor a
        ld (rows.empty + 1),a
        ld a,TRANS
        ld (rows.ink + 1),a
        ld a,PREV / 1024
        ld (rows.k1 + 1),a
        ld (rows.k2 + 1),a
        call tile
        call rows
evnext: ld hl,(r_ev)
        ld de,(r_last)
        or a
        sbc hl,de
        add hl,de
        jp nz,render.ev
        nextreg 0x56,CUR_PAGE
        ld a,(v_prev)
        nextreg 0x57,a
        ret

; HL = an entry's page byte, (r_ent) its mask address, BC, (r_kind): the cell drawn into the next free place and noted in the
; entry -> A = page, HL = address (slot 7), Z; NZ: no room
make:   ld a,(v_ipage)
        cp IMG_PAGE + IMG_PAGES
        jr c,.room
        or a
        ret
.room:
        ld (hl),a
        inc hl
        ld de,(v_iat)
        set 5,d
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld a,(r_kind)
        ld (hl),a
        ld hl,(v_iat)
        ld a,(v_ipage)
        push af
        push hl
        call draw
        pop hl
        push hl
        ld a,l                  ; the next place: 31 in a row (the last column would carry into the next line)
        add a,8
        cp 0xF8
        jr nz,.col
        ld a,h
        add a,8
        ld h,a
        cp 0xE0
        ld a,0
        jr nz,.col
        ld hl,v_ipage
        inc (hl)
        ld hl,WIN6
.col:   ld l,a
        ld (v_iat),hl
        pop hl
        set 5,h
        pop af
        ld d,a
        xor a
        ld a,d
        ret

; in the time left over: one figure cell of the table drawn before it is needed (a new room would need a hundred at once)
ahead:  ld a,(v_bp)
        cp IDX_PAGES
        ret nc
        add a,IDX_PAGE
        nextreg 0x55,a
        ld hl,(v_ba)
        ld b,24                 ; looked at in one go
.e:     push hl
        inc hl
        inc hl
        ld a,(hl)               ; the place's high byte
        or a
        jr z,.end
        rlca
        jr nc,.skip             ; scenery
        inc hl
        ld e,(hl)               ; tile
        inc hl
        ld (r_ent),hl
        inc hl
        inc hl
        ld a,(hl)
        or a
        jr nz,.skip             ; drawn
        push hl
        inc hl
        inc hl
        inc hl
        ld c,(hl)               ; colour byte
        inc hl
        ld a,(hl)
        ld (r_kind),a
        pop hl
        ld b,e
        call make
        ld b,1                  ; that was one
.skip:  pop hl
        ld de,ENTRY
        add hl,de
        djnz .e
        ld (v_ba),hl
        ret
.end:   pop hl
        ld hl,ENTRIES
        ld (v_ba),hl
        ld hl,v_bp
        inc (hl)
        ret

; one figure cell alone into page A at HL (slot 6). B = tile, C = colour byte, (r_kind)
draw:   nextreg 0x56,a
        ld (.de + 1),hl
        ld a,l
        ld (rows.x + 1),a
        ld a,(r_kind)
        bit 5,a
        ld a,COL_PAGE
        ld hl,cols
        jr z,.pg
        ld a,BERK_PAGE
        ld hl,colsb
.pg:    ld (r_cols),hl
        nextreg 0x57,a
        ld a,1
        ld (rows.empty + 1),a
        ld a,(r_kind)
        rlca
        jr c,.plain             ; its paper was taken from below: none of its own
        ld a,c
        rrca
        rrca
        rrca
        and 7
        jr z,.plain
        call colour             ; a paper of its own: the whole cell
.de:    ld de,0
        push bc
        call fill
        pop bc
        xor a
        ld (rows.empty + 1),a
        call mask_all           ; (A = 0: no black of its own)
        ld a,TRANS
        jr .draw
.plain: ld hl,(r_ent)
        ld a,h
        or a
        ld a,0xFF               ; a place not in the table: all black
        jr z,.all
        call maskat
        jr .got
.all:   call mask_all
.got:   ld a,MARK
.draw:  ld (rows.a1 + 1),a
        ld (rows.a2 + 1),a
        ld a,c
        and 7
        push af
        call colour
        ld (rows.ink + 1),a
        pop af
        add a,PREV / 1024
        ld (rows.k1 + 1),a
        ld (rows.k2 + 1),a
        call tile
        call rows
        ld a,MARK               ; (scenery in front expects it so)
        ld (rows.a1 + 1),a
        ld (rows.a2 + 1),a
        ret

; A = 0-7 -> A = its Layer 2 colour (bright). BC kept
colour: ld hl,(r_cols)
        add hl,a
        ld a,(hl)
        ret
cols:   db 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF       ; bright magenta 0xE7: 0xE3 is the clear one
colsb:  db 0x00
v_player: db 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF           ; the player's body: the game's blue, or the option's

; B = tile, (r_kind) = set, C = colour byte -> the 8 ink bytes at work + 0, 2, 4 ... BC kept
tile:   push bc
        ld a,(r_kind)
        and 0x1F
        ld hl,SITE_LOCAL_TILES_SETS
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld de,work
        bit 7,c
        ld b,8
        jr nz,.mir
.b:     ld a,(hl)
        inc hl
        ld (de),a
        inc e
        inc e
        djnz .b
        pop bc
        ret
.mir:   ld a,(hl)
        inc hl
        mirror a
        ld (de),a
        inc e
        inc e
        djnz .mir
        pop bc
        ret

; (r_ev) = the event (its place), B = tile, (r_kind) -> HL = its entry's mask address, NZ; Z: not known. BC kept, slot 5 the page
find:   ld hl,(r_ev)
        ld a,l
        add a,6
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)               ; DE = the place, always above 0x8000: bit 15 says figure
        ld a,e
        and 7
        add a,IDX_PAGE
        nextreg 0x55,a
        ld h,d
        ld l,e
        srl h
        rr l
        srl h
        rr l
        res 0,l
        ld a,h
        and 7
        or 0xA0
        ld h,a                  ; HL = the bucket at 0xA000
        ld a,(r_kind)
        bit 6,a
        jr nz,.on
        res 7,d
.on:    ld a,(hl)               ; a bucket, or the head of an entry: the address of the next one
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret z
        push hl
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        cp d
        jr nz,.no
        ld a,(hl)
        inc hl
        cp b
        jr nz,.no
        pop de
        or 1
        ret
.no:    pop hl
        jr .on

mask:   call find
        jr nz,maskat
        ld hl,(v_miss)
        inc hl
        ld (v_miss),hl
        ld a,0xFF
        jr mask_all
maskat: push bc                 ; HL = an entry's mask address
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,MASK_PAGE
        bit 6,d
        jr z,.pg
        res 6,d
        inc a
.pg:    nextreg 0x55,a
        ex de,hl
        ld de,work + 1
        ld b,8
.b:     ld a,(hl)
        inc hl
        ld (de),a
        inc e
        inc e
        djnz .b
        pop bc
        ret
mask_all:                       ; all 8 bytes A
        push bc
        ld hl,work + 1
        ld b,8
.b:     ld (hl),a
        inc l
        inc l
        djnz .b
        pop bc
        ret

; 8 rows: ink over mask over what is there (or clear), two pixels tables of 4 a row
rows:   push bc
        ld ix,work
        ld de,(draw.de + 1)
.row:   ld a,(ix + 0)
        ld b,(ix + 1)
        ld c,a
        or b
        jr nz,.some
.empty: ld a,0
        or a
        jr z,.next
        ld a,TRANS
        jr .same
.some:  ld a,c
        inc a
        jr nz,.mix
.ink:   ld a,0
.same:  ld h,d
        ld l,e
        DUP 7
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        jr .next
.mix:   ld a,b
        and 15
        ld l,a
        ld a,c
        and 15
        swapnib
        or l
        ld l,a
.k1:    ld h,0
        add hl,hl
        add hl,hl
        ld (.lo + 1),hl
        ld a,b
        swapnib
        and 15
        ld l,a
        ld a,c
        and 0xF0
        or l
        ld l,a
.k2:    ld h,0
        add hl,hl
        add hl,hl
.a1:    ld a,MARK
        .4 ldix
.lo:    ld hl,0
.a2:    ld a,MARK
        .4 ldix
        ld a,e                  ; the last column: DE has gone on into the next row
        or a
        jr nz,.next
        dec d
.next:
.x:     ld e,0
        inc d
        inc ix
        inc ix
        ld a,ixl
        cp (work + 16) & 255
        jr nz,.row
        pop bc
        ret

; ------------------------------------------------------------- bank 7: the scenery that changed
; all of it drawn aside, before the beam is waited for
prepare: ld a,1
        ld (v_full),a
        nextreg 0x56,ASIDE_PAGE
        ld hl,SNEW
        ld b,CELLS / 32
.row:   push bc
        ld b,32
.c:     push bc
        push hl
        call sccell
        pop hl
        add hl,3
        pop bc
        djnz .c
        push hl
        call tick
        pop hl
        pop bc
        djnz .row
        ld hl,(v_ff)
        ld a,h
        or l
        ret z
        nextreg 0x57,1
        ld hl,SITE_LOCAL_MAP_A          ; outside the room: red
        ld de,WIN6 + HW_SCREEN_SIZE
        ld bc,CELLS
.ff:    ld a,(hl)
        inc a
        jr nz,.no
        ld a,18
        ld (de),a
.no:    add hl,3
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.ff
        ret
; the picture has just changed: bank 7 follows, ahead of the beam
scenery: nextreg 0x56,SHADOW_PAGE
        ld a,(v_full)
        or a
        jr nz,.all
        nextreg 0x57,CUR_PAGE   ; the list is in CUR's page
        ld hl,SDIRTY + 0x2000
.l:     ld de,(v_sd)
        set 5,d
        ld a,l
        cp e
        jr nz,.l1
        ld a,h
        cp d
        ret z
.l1:    ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        call sccell
        pop hl
        jr .l
.all:   nextreg 0x57,ASIDE_PAGE
        ld hl,WIN6 + 0x2000     ; rows 0-15, then 16-21 (the panel below stays), then the colours
        ld de,WIN6
        ld a,0x1000 / 64
.p:     .64 ldi
        dec a
        jp nz,.p
        ld a,8
.q:     .192 ldi
        ld l,0
        ld e,l
        inc h
        inc d
        dec a
        jp nz,.q
        ld hl,WIN6 + 0x2000 + HW_SCREEN_SIZE
        ld de,WIN6 + HW_SCREEN_SIZE
        ld a,CELLS / 64
.a:     .64 ldi
        dec a
        jp nz,.a
        xor a
        ld (v_full),a
        ret

; HL = a cell of the scenery map: drawn in bank 7 if it is not what is shown (or all is new)
sccell: ld d,h
        ld e,l
        set 4,d
        ld a,(v_full)
        or a
        jr nz,.draw
        ld a,(hl)
        and 0x7F
        ld b,a
        ld a,(de)
        cp b
        jr nz,.draw
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        jr nz,.d1
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        ret z
        dec hl
        dec de
.d1:    dec hl
        dec de
.draw:  push hl
        ld a,(hl)
        and 0x7F
        ld (de),a
        inc hl
        inc de
        ldi
        ldi
        pop hl
        ld b,(hl)               ; set
        inc hl
        ld c,(hl)               ; tile
        inc hl
        ld a,(hl)
        ld (.at + 1),a
        ld a,h                  ; the cell's place in CUR = 256 x row + 8 x column
        xor (SNEW ^ PTRS) / 256
        ld h,a
        dec hl
        nextreg 0x53,PTR_PAGE
        ld a,(hl)
        and 0x1F
        ld d,a                  ; row
        dec hl
        ld a,(hl)
        nextreg 0x53,11
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a                  ; column
        ld a,d
        rrca
        rrca
        rrca
        ld l,a
        and 0xE0
        or e
        ld e,a
        ld a,l
        and 3
        or (WIN6 + HW_SCREEN_SIZE) / 256
        ld l,a                  ; the colour's page
        ld a,d
        and 24
        or WIN6 / 256
        ld d,a                  ; DE = the cell's first byte
.at:    ld a,0
        ld h,l
        ld l,e
        push af
        and 0x7F
        or 0x40
        ld (hl),a
        ld a,b
        and 0x1F
        jr nz,.tile
        pop af                  ; nothing there: black on black, as the game leaves such a cell
        ret
.tile:  ld hl,SITE_LOCAL_TILES_SETS
        add hl,a
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,c
        ld b,8
        ld c,0
        push de
        ld e,a
        ld d,8
        mul d,e
        add hl,de
        pop de
        pop af
        rlca
        jr c,.mir
.b:     ld a,(hl)
        ld (de),a
        inc hl
        inc d
        djnz .b
        ret
.mir:   ld a,(hl)
        mirror a
        ld (de),a
        inc hl
        inc d
        djnz .mir
        ret

; When does the picture change? As the game does it, or as near as one change can come: the game draws its map from the top
; down in two to three television pictures. HL = lines left until it starts (below 0: the original has started).
; Its time, in 1/8 lines: 190 a row, 5 a cell that holds something, 21 more if it changed, 13 more if it is drawn turned round.
; For each row with a figure in which a cell changes: the first picture that shows it in the original. Ours changes before picture
; max(first, last - 1), so no row is more than one picture off where the original spreads them over three. Where it takes more
; (a new room comes in from the top in four or five) ours changes in two parts, the upper rows first: v_split.
plan:   push hl
        ld hl,0
        ld (v_dly),hl
        pop hl
        ld a,(v_shown)          ; the game's own screen is on show (after its colours ran): as long as it draws
        or a
        jp z,.own5
        push hl                 ; how much later than the original this machine starts to draw: this takes its time too
        ex de,hl
        ld hl,(v_ptime)
        or a
        sbc hl,de
        bit 7,h
        jr z,.owed
        ld hl,0
.owed:  ld (p_from),hl
        ld hl,0
        ld (p_r),hl
        pop hl
        ld de,(v_line)          ; the original's start, on a scale of lines whose pictures start at multiples of 312
        add hl,de
        ld de,LINES * 12
        add hl,de
        ld (v_start),hl
        nextreg 0x57,1
        ld hl,(SITE_LOCAL_VAR_MAP)
        ld de,SITE_LOCAL_MAP_A
        or a
        sbc hl,de
        add hl,de
        jr nz,.old
        ld de,SITE_LOCAL_MAP_B
.old:   ld a,h                  ; (a game's first pass draws map A, which is empty)
        or a
        jr nz,.map
        ld hl,SITE_LOCAL_MAP_A
        ld de,SITE_LOCAL_MAP_A
.map:   ld ix,rowfig
        ld iy,0                 ; time so far
        ld b,ROWS
.row:   push bc
        ld bc,0x2000            ; C = cells that hold something
        ld (ix + ROWS),c        ; changed cells of the row
        exx
        ld hl,402               ; sixteenths of a line: 32 cells that hold nothing (176 T each), then what each other one adds
        exx
.cell:  ld a,(hl)
        or a
        jr z,.empty
        inc a
        jr z,.empty
        inc hl
        ld a,(hl)
        dec hl
        or a
        jr z,.nought            ; tile 0: nothing drawn
        inc c
        ld a,(de)
        cp (hl)
        jr nz,.new
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        jr nz,.new1
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        jr nz,.new2
        inc hl
        inc de
        djnz .cell
        jr .end
.new:   inc hl
        inc de
.new1:  inc hl
        inc de
.new2:  inc (ix + ROWS)
        ld a,(hl)
        inc hl
        inc de
        exx
        ld de,40
        rlca
        jr nc,.n1
        ld e,88                 ; turned round
.n1:    add hl,de
        exx
        djnz .cell
        jr .end
.nought: exx
        ld de,6
        add hl,de
        exx
.empty: ld a,(de)               ; emptied: the game draws there too; at a new room the old map is empty as well
        or a
        jr nz,.e2
        ld a,(v_full)
        or a
        jr z,.e1
        inc (ix + ROWS)
        jr .e1
.e2:    inc a
        jr z,.e1
        inc (ix + ROWS)
.e1:    add hl,3
        add de,3
        djnz .cell
.end:   ld a,c
        exx
        ld e,a
        ld d,9
        mul d,e
        add hl,de
        ex de,hl
        add iy,de
        exx
        push iy                 ; the row's end, in lines from the start
        pop bc
        push hl
        ld h,b
        ld l,c
        ld b,4
        call halve
        ld b,h
        ld c,l
        ld a,(ix + 0)           ; a row that counts: a figure, and the game draws in it
        and a
        jr z,.skip
        ld a,(ix + ROWS)
.skip:  ld (ix + ROWS),a
        push ix
        pop hl
        push de
        ld de,rowfig
        or a
        sbc hl,de
        ld a,l                  ; the row
        add hl,hl
        ld de,rowend
        add hl,de
        ld (hl),c
        inc hl
        ld (hl),b
        pop de
        pop hl
        pop bc
        inc ix
        dec b
        jp nz,.row
        ; the pictures
        ld ix,rowfig + ROWS
        ld hl,rowend
        ld de,LINES - 1         ; - 8 x row
        ld bc,0xFF00            ; not-address: B = first, C = last picture
        ld a,ROWS
.pic:   push af
        ld a,(ix + 0)
        or a
        jp z,.p2
        push hl
        push de
        ld a,(hl)
        inc hl
        ld d,(hl)
        ld e,a                  ; DE = the row's end
        dec hl
        dec hl
        ld a,(hl)
        dec hl
        ld l,(hl)
        ld h,a                  ; the end of the one before
        or a
        sbc hl,de
        ld (p_long),hl          ; - its length
        pop hl
        push hl
        add hl,de
        ld de,(v_start)
        add hl,de
        ld de,LINES
        ld a,0xFF
.div:   inc a
        or a
        sbc hl,de
        jr nc,.div
        push hl
        ld (p_last),a
        ld a,(p_last)
        ld de,(p_long)          ; the figure may stand at the row's start
        add hl,de
        ld de,LINES - 8
        add hl,de
        bit 7,h
        jr z,.p0
        dec a
.p0:    ld (p_first),a
        pop hl
        ld de,12                ; nearly a picture later: counted so for the last one (the start is an estimate)
        add hl,de
        ld hl,p_last
        jr nc,.p1
        inc (hl)
.p1:    ld a,(v_split)
        or a
        jr nz,.in               ; the second part already
        ld a,(hl)
        sub b
        jr c,.in
        cp 3
        jr c,.in
        ld (p_part),bc          ; spread over four pictures or more: a second part from this row on
        ld a,(p_row)
        ld (v_split),a
        ld bc,0xFF00            ; not-address: as above
.in:    ld a,(p_first)
        cp b
        jr nc,.i1
        ld b,a
.i1:    ld a,(hl)
        cp c
        jr c,.i2
        ld c,a
.i2:    pop de
        pop hl
.p2:    inc hl
        inc hl
        inc ix
        add de,-8
        ld a,(p_row)
        inc a
        ld (p_row),a
        pop af
        dec a
        jp nz,.pic
        ld (p_row),a
        ld a,b
        inc a
        jr nz,.some
        ld a,0x59               ; no figure: scenery alone
        ld (v_flip),a
        ld hl,0
        ld (v_hold),hl
        ret
.own5:  ld a,0x5A               ; ours follows when the game has drawn all
        ld (v_flip),a
        ld hl,0
        ld (v_hold),hl
        ret
.some:  ld a,(v_split)
        or a
        jp z,.one
        push bc
        ld bc,(p_part)
        call .one               ; the first part's time
        ld hl,v_flip
        ld de,p_one
        ld bc,5
        ldir
        call .delay
        pop bc
        call .one               ; the second's
        ld hl,v_flip
        ld de,second
        ld bc,5
        ldir
        ld hl,p_one
        ld de,v_flip
        ld bc,5
        ldir
        ret
; from where the drawing goes on after the first part: its time, and the rows that part copies
.delay: ld hl,(p_t)
        ld de,(p_from)
        ld a,(v_flip)
        cp 1
        jr z,.d1                ; in the wait
        sub 0x58
        add a,a
        add a,a
        add a,a
        add a,5
        add a,a
        ld de,rowend
        add de,a
        ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (p_r),hl
        ex de,hl
        ld de,(p_arr)
.d1:    or a
        sbc hl,de
        bit 7,h
        jr z,.d2
        ld hl,0                 ; at once
.d2:    ld a,(v_split)
        ld c,a
        add a,a
        add a,c
        add a,10
        add hl,a
        ld (v_dly),hl
        add hl,de
        ld (p_from),hl
        ret
; when the drawing is at row end DE, in lines like it -> DE: p_from at row end p_r, from there as in the original, or at
; 28 MHz when more than OWE_MIN lines late, but not earlier than the original
.arr:   push hl
        ld (p_x),de
        ld hl,(p_from)
        ld bc,(p_r)
        or a
        sbc hl,bc
        push hl
        ld bc,OWE_MIN
        or a
        sbc hl,bc
        pop hl
        jr c,.slow
        ex de,hl
        ld bc,(p_r)
        or a
        sbc hl,bc
        jr nc,.a1
        ld hl,0
.a1:    ld d,h                  ; x 5/32
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld b,5
        call halve
        ld de,(p_from)
        add hl,de
        ld de,(p_x)
        or a
        sbc hl,de
        jr c,.a2
.slow:  add hl,de
        ex de,hl
.a2:    pop hl
        ld (p_arr),de
        ret
.one:   dec c
        ld a,b
        sub c
        ccf
        sbc a,a
        ld (p_flex),a           ; not 0: the picture after that one is as good (no row is two off)
        ld a,c
        cp b
        jr nc,.n
        ld a,b
.n:     ld e,a                  ; its picture starts at 312 x A; the change is due 120 lines before
        ld d,LINES / 2
        mul d,e
        ex de,hl
        add hl,hl
        ld de,-120
        add hl,de
        ld de,(v_start)
        or a
        sbc hl,de
        ld (p_t),hl             ; HL = lines from the start of the original's drawing
        ld de,(p_r)
        ld a,d
        or e
        jr nz,.pl               ; (a second part after a first one in the drawing)
        ld de,(p_from)
        push hl
        or a
        sbc hl,de
        bit 7,h
        pop hl
        jr nz,.wait             ; before the drawing starts here
.pl:
        ld a,(change.last + 1)  ; the last of the three places from which the change can still start in time
        sub 16
        cp 60
        jr c,.mar
        ld a,60
.mar:   ld e,a
        ld d,0
        ld (v_margin),de
        add hl,de
        ld a,0x5A
        ld de,(rowend + 2 * 21)
        call .before
        ret nc
        dec a
        ld de,(rowend + 2 * 13)
        call .before
        ret nc
        dec a
        ld de,(rowend + 2 * 5)
        call .before
        ret nc
        ld a,(p_flex)
        or a
        jr z,.wait
        ld de,LINES
        add hl,de
        ld de,(rowend + 2 * 5)
        call .arr
        or a
        sbc hl,de
        bit 7,h
        jr nz,.wait             ; but 6 long rows would miss that one too
        ld a,0x58               ; the drawing need not wait for it: when 6 rows are drawn
        ld (v_flip),a
        ld hl,0
        ld (v_hold),hl
        ret
.wait:  ld hl,(p_r)
        ld a,h
        or l
        ld hl,0
        ld (v_hold),hl
        ret nz                  ; a second part that is late already: where the first one was
        ld hl,(p_t)             ; in the wait: at this line count
        ld de,(v_start)
        add hl,de
        ld de,LINES * 12
        or a
        sbc hl,de
        ld de,(v_line)
        or a
        sbc hl,de
        ld de,(v_el)
        add hl,de
        ld (v_when),hl
        ret
.before: call .arr
        or a
        sbc hl,de
        bit 7,h
        jr z,.here
        add hl,de
        scf
        ret
.here:  ld (v_flip),a
        ld de,(v_margin)        ; how long to hold there, up to 40 lines before the time: not the space below an earlier picture
        add de,40
        or a
        sbc hl,de
        jr nc,.hold
        ld hl,0
.hold:  ld (v_hold),hl
        or a
        ret
p_row:  db 0
p_first: db 0                   ; the pictures of the row's first and last cell
p_last: db 0
p_long: dw 0
p_part: dw 0                    ; the first part's
p_one:  ds 5,0
p_flex: db 0
p_t:    dw 0                    ; the change's time, in lines from the start of the original's drawing
p_from: dw 0                    ; the drawing here goes on at this time ...
p_r:    dw 0                    ; ... from this row end
p_arr:  dw 0
p_x:    dw 0
v_start: dw 0
v_margin: dw 0
rowfig: ds ROWS,0               ; a figure in the row, in this pass or the last? then: cells the game changes in such a row
        ds ROWS,0
        dw 0
rowend: ds 2 * ROWS,0           ; lines from the start of the game's drawing to the end of the row
; The first part of a change in two: Layer 2 shows the new picture down to row v_split and the old one below it (the copper
; changes NR 0x12 there, every frame, until the second part), bank 7 gets a new room's scenery down to that row.
part:   ld e,a
        ld a,(v_back)
        or a
        ld bc,L2_BANK0 * 256 + L2_BANK1
        jr z,.b
        ld bc,L2_BANK1 * 256 + L2_BANK0
.b:     ld a,b
        nextreg 0x12,a          ; B = the new picture, C = the old
        nextreg 0x62,0
        nextreg 0x61,0
        nextreg 0x60,0x80 + (40 << 1)   ; wait for the right border of the last line above the row
        ld a,e
        add a,a
        add a,a
        add a,a
        dec a
        nextreg 0x60,a
        nextreg 0x60,0x12
        ld a,c
        nextreg 0x60,a
        nextreg 0x60,0x80       ; below the picture: the new one again
        nextreg 0x60,200
        nextreg 0x60,0x12
        ld a,b
        nextreg 0x60,a
        nextreg 0x60,0xFF
        nextreg 0x60,0xFF
        nextreg 0x62,0xC0       ; from the top of every frame
        ld a,(v_full)
        or a
        jr z,.done              ; no new room: the scenery that changed comes with the second part
        nextreg 0x56,SHADOW_PAGE
        nextreg 0x57,ASIDE_PAGE
        ld a,e
        ld b,0                  ; the row
        push de
.row:   push af
        push bc
        ld a,b
        and 0x18
        or WIN6 / 256
        ld d,a
        add a,0x20
        ld h,a
        ld a,b
        rrca
        rrca
        rrca
        and 0xE0
        ld e,a
        ld l,a
        ld a,8
.line:  push hl
        push de
        .32 ldi
        pop de
        pop hl
        inc h
        inc d
        dec a
        jr nz,.line
        pop bc
        inc b
        pop af
        dec a
        jr nz,.row
        pop de
        ld d,32                 ; their colours
        mul d,e
        ld b,d
        ld c,e
        ld hl,WIN6 + 0x2000 + HW_SCREEN_SIZE
        ld de,WIN6 + HW_SCREEN_SIZE
        ldir
.done:  ld hl,second
        ld de,v_flip
        ld bc,5
        ldir
        xor a
        ld (v_split),a
        ret
page2_end:
        ASSERT page2_end <= 0x6000      ; not-address: the page's end

; ------------------------------------------------------------- setup (stub bank, 0xD000)
WIN5    EQU 0xA000              ; not-address: slot 5 as a window
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  ld a,L2_BANK0 * 2
        call .buf
        ld a,L2_BANK1 * 2
        call .buf
        nextreg 0x55,SHADOW_PAGE        ; bank 7 starts as the screen
        ld hl,HW_SCREEN
        ld de,WIN5
        ld bc,6912
        ldir
        nextreg 0x55,5
        nextreg 0x70,0
        nextreg 0x12,L2_BANK1
        nextreg 0x14,TRANS
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,175
        nextreg 0x15,0
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        ret
.buf:   ld b,6
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,WIN5
        ld de,WIN5 + 1
        ld bc,0x1FFF
        ld (hl),TRANS
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        ret
setup_end:

        SAVEBIN "ttd_page.bin",page,page_end-page
        SAVEBIN "ttd_code2.bin",page2,page2_end-page2
        SAVEBIN "ttd_setup.bin",setup,setup_end-setup

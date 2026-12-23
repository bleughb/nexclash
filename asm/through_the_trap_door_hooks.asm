; Through the Trap Door (Piranha, 1987, 48K): the figures on Layer 2 over the clean scenery.
;
; The game composes a map of 32 x 22 cells (set, tile, colour) from its objects, back to front, and draws the cells that
; differ from the last map into its own screen (bank 5). All of that runs on, byte for byte. The machine shows bank 7
; instead, which these hooks keep as the scenery alone, with the figures on a double Layer 2 picture over it:
;   h_clear  the map clear (one place, a constant time): the same clear at 28 MHz, the pass's cell list opened
;   h_scan   the search through the object list, once a layer: at 28 MHz, each object found told figure or scenery
;   h_take, h_put   the end of each cell: cell, place in the picture data, set, tile and colour noted in the list
;   h_pass   before the game draws the map: the list becomes Layer 2 cells (the back picture) and bank 7 cells; both
;            change together, off the video beam's picture; then the time the clear saved is waited out
;   h_bank5  where the game recolours or fills the whole screen: its own screen shown, Layer 2 off, until the next pass
;   h_room   the end of a room change: all scenery new at the next pass
;   h_panel, h_char   panel cells and characters: into bank 7 too
; The game may run with the ROM's interrupt routine on (the listed snapshot does): slot 0 keeps the ROM, slot 2 the
; system variables and slot 4 the game's stack in every hook, and each stack used here has room below it.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24                ; slot 1 for good: this code, its list, the ROM's character set at 0x3D00
DATA_PAGE EQU 25                ; slot 5 in h_pass: scenery maps
CUR_PAGE EQU 26                 ; slot 6: this pass's figure cells, touched cells, changed scenery
PREV_PAGE EQU 27                ; slot 7: the cells of Layer 2 picture 0 (and the next page: picture 1)
COL_PAGE EQU 29                 ; slot 7 while a cell is drawn: 8 colours x 256 pairs of nibbles x 4 pixels
BERK_PAGE EQU 30                ; the same with the player's own body colour
CUT_PAGE EQU 31                 ; the same for scenery in front: everything it covers clear
IDX_PAGE EQU 32                 ; slot 5 while a cell is drawn: 4 pages, picture place and tile -> mask
MASK_PAGE EQU 36                ; 2 pages of 8-byte masks
PTR_PAGE EQU 38                 ; slot 3 while the list is read: cell pointers
L2_BANK0 EQU 20                 ; pages 40-45
L2_BANK1 EQU 23                 ; pages 46-51
SHADOW_PAGE EQU 14              ; bank 7's screen
TRANS   EQU 0xE3
MARK    EQU 0xFE                ; no picture holds this colour: LDIX copies everything but it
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
FIXED_LINES EQU 6               ; the hooks' time outside the two windows, a pass
ROOM_LINES EQU 300              ; last video line a change of picture may start on
BERK    EQU 0x1F                ; the player's type

        ORG 0x2000
page:
; ------------------------------------------------------------- the end of a cell
; The cell's event, 8 bytes, downwards: place (IX), the cell's colour address (DE), tile, colour byte, set + kind, -.
; C = the picture's own colour byte (before any paper is taken from the cell below); the game's BC is on the stack.
        MACRO CELL_END knd, bits, spl
        ld (spl + 1),sp
        ld sp,(v_lp)
        push ix
        push de
        ld h,d
        ld l,e
        dec hl
        ld b,(hl)
        push bc
        dec hl
        ld a,(hl)
knd:    or bits
        push af
        ld (v_lp),sp
        ld a,(v_lp + 1)
        cp list_low / 256
        call c,list_full
spl:    ld sp,0
        pop bc
        pop hl
        ld a,(ix + 1)
        ENDM

h_take: nextreg 7,3
        and 56
        or b
        or c
        ld (de),a               ; the game's own write
        push bc
        ld a,b
        or c
        ld c,a
        CELL_END k_take, 0x80, s_take
k_spd1: nextreg 7,0
        jp SITE_LOCAL_CELL_NEXT
h_put:  nextreg 7,3
        ld (de),a
        push bc
        ld c,a
        CELL_END k_put, 0, s_put
k_spd2: nextreg 7,0
        jp SITE_LOCAL_CELL_NEXT

list_full:                      ; no room: the event is dropped (the next one takes its place)
        ld a,(v_lp)
        add a,8
        ld (v_lp),a
        ld a,(v_lp + 1)
        adc a,0
        ld (v_lp + 1),a
        ret

; ------------------------------------------------------------- the search through the object list
; The game reads the whole list once a layer to find the objects of this room and layer: the same steps at 28 MHz, each
; one's time at 3.5 MHz counted in HL (units of 5 T) for the wait in h_pass. An object found is composed by the game's code
; at the game's speed; its kind goes into the cell hooks: figure
; (0x40: bit 7 of byte 10 of a 13-byte record), the player (0x60) or scenery (0x20).
h_scan: nextreg 7,3
        ld d,0
        ld hl,0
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
        jr nz,.other
        ld a,c
        cp (ix + 1)
        jr nz,.lay
        ld a,30                 ; (174 T less what is run at 3.5 MHz here)
        add hl,a
        ld a,e
        cp 13
        jr nz,.scen
        bit 7,(ix + 10)
        jr z,.scen
        ld a,(ix + 8)
        cp BERK
        ld a,0x40
        jr nz,.set
        ld a,0x60
        jr .set
.scen:  ld a,0x20
.set:   ld (k_put + 1),a
        or 0x80
        ld (k_take + 1),a
        exx
        push ix
.spd3:  nextreg 7,0
        call SITE_LOCAL_OBJECT_DRAW
        nextreg 7,3
        pop ix
        exx
        jr .next
.lay:   ld a,25                 ; 125 T
        jr .add
.other: ld a,19                 ; 95 T
.add:   add hl,a
.next:  add ix,de
        jr .rec
.end:   ld a,33                 ; 164 T
        add hl,a
        ld a,255
        cp a
        dec c
        jr nz,.layer
        ld (v_scan),hl
        ld hl,(SITE_LOCAL_VAR_MAP)
.spd4:  nextreg 7,0
        ret

; ------------------------------------------------------------- the video line
rdline: ld bc,0x243B            ; -> DE = the line, 0 = the picture's first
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
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        ld (k_spd1 + 3),a
        ld (k_spd2 + 3),a
        ld (h_scan.spd3 + 3),a
        ld (h_scan.spd4 + 3),a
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
        nextreg 7,3
        call rdline
        ld (v_line),de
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
        ld a,(v_room)
        or a
        call nz,count_ff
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
.beam:  call tick
        ld de,(v_line)
        ld a,d
        or a
        jr nz,.hi
        ld a,e
        cp 192
        jr c,.beam
        jr .now
.hi:    ld a,e
        cp ROOM_LINES - 256
        jr nc,.beam
.now:   ld a,(v_back)           ; the picture just made is shown, the other is next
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
        call z,show7
.same:  ld hl,v_drawn
        ld a,(hl)
        ld (hl),0
        inc hl
        ld (hl),a
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        call pay
        ld a,(v_spd)
        nextreg 7,a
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
        jp SITE_LOCAL_MAP_COPY

; the time the clear and this hook should take in all, less what they took: waited out, or owed
pay:    ld hl,list_top
        ld de,(v_lp)
        or a
        sbc hl,de               ; 8 a cell: 28 T a cell = 1/8 line
        ld b,6
.d:     srl h
        rr l
        djnz .d
        ex de,hl
        ld hl,(v_ff)            ; 32 T less for each cell outside the room: 1/7 line
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        add hl,de
        ex de,hl
        ld hl,(v_scan)          ; the search: units of 5 T, 1/64 + 1/128 - 1/1024 of them lines
        ld b,6
        call halve
        push hl
        ld b,1
        call halve
        ex (sp),hl
        push hl
        ld b,4
        call halve
        ld b,h
        ld c,l
        pop hl
        or a
        sbc hl,bc
        pop bc
        add hl,bc
        ld bc,CLEAR_LINES - FIXED_LINES
        add hl,bc
        or a
        sbc hl,de
        ld de,(v_debt)
        or a
        sbc hl,de
        push hl
        call tick
        pop hl
        ld de,(v_el)
        or a
        sbc hl,de
        bit 7,h
        jr nz,.owe
        ex de,hl                ; DE = lines left
        ld hl,(v_el)
        add hl,de
        ld (v_goal),hl
.wait:  call tick
        ld hl,(v_el)
        ld de,(v_goal)
        or a
        sbc hl,de
        jr c,.wait
        ld (v_debt),hl
        ret
.owe:   ex de,hl
        ld hl,0
        or a
        sbc hl,de
        ld (v_debt),hl
        ret

halve:  srl h
        rr l
        djnz halve
        ret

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
        ld (hl),e
        inc l
        ld b,(hl)
        ld (hl),d               ; BC = the last event before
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
        pop bc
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

; ------------------------------------------------------------- the back Layer 2 picture: its cells that changed
cells:  ld a,(v_back)           ; the list of the cells this picture held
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

; BC = a cell's place in CUR -> its Layer 2 page at slot 6, DE = its first byte there, (r_x) = E. BC, HL kept.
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
        ld a,b
        and 3
        rlca
        rlca
        rlca
        or WIN6 / 256
        ld d,a
        ld e,c
        ld a,c
        ld (rows.x + 1),a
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

; one cell of the back picture from its events, back to front. HL = its place in CUR
render: ld c,(hl)               ; the last event
        inc l
        ld b,(hl)
        dec l
        push bc
        ld b,h
        ld c,l
        call l2at
        ld (.de + 1),de
        pop hl
        ld (r_last),hl
        ld a,1
        ld (r_first),a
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
        jp z,.cut
        bit 5,a
        ld a,COL_PAGE
        ld hl,cols
        jr z,.pg
        ld a,BERK_PAGE
        ld hl,colsb
.pg:    ld (r_cols),hl
        nextreg 0x57,a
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
        ld (r_first),a
        call mask0
        jr .draw
.plain: call mask
.draw:  ld a,c
        and 7
        push af
        call colour
        ld (rows.ink + 1),a
        ld a,(r_first)
        or a
        ld (rows.empty + 1),a
        ld a,TRANS
        jr z,.over
        ld a,MARK
.over:  ld (rows.a1 + 1),a
        ld (rows.a2 + 1),a
        pop af
        add a,PREV / 1024
        ld (rows.k1 + 1),a
        ld (rows.k2 + 1),a
        call tile
        call rows
        xor a
        ld (r_first),a
        jr .nx
.cut:   ld a,(r_kind)           ; scenery in front: what it covers shows bank 7
        rlca
        jr c,.cutp
        ld a,c
        and 56
        jr z,.cutp
        ld de,(.de + 1)
        ld a,TRANS
        call fill
        jr .nx
.cutp:  nextreg 0x57,CUT_PAGE
        call mask
        xor a
        ld (rows.empty + 1),a
        ld a,TRANS
        ld (rows.ink + 1),a
        ld a,MARK
        ld (rows.a1 + 1),a
        ld (rows.a2 + 1),a
        ld a,PREV / 1024
        ld (rows.k1 + 1),a
        ld (rows.k2 + 1),a
        call tile
        call rows
.nx:    ld hl,(r_ev)
        ld de,(r_last)
        or a
        sbc hl,de
        add hl,de
        jp nz,.ev
        nextreg 0x56,CUR_PAGE
        ld a,(v_prev)
        nextreg 0x57,a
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

mask0:  xor a
        jr mask_all
; (r_ev) = the event (its place), B = tile, kind -> the 8 mask bytes at work + 1, 3 ...; not known: all. BC kept
mask:   push bc
        ld hl,(r_ev)
        ld a,l
        add a,6
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)               ; DE = the place, always above 0x8000: bit 15 says scenery
        ld a,d
        rrca
        rrca
        and 3
        add a,IDX_PAGE
        nextreg 0x55,a
        ld a,d
        and 3
        ld h,a
        ld l,e
        add hl,hl
        set 7,h
        set 5,h                 ; HL = the bucket at 0xA000
        ld a,(r_kind)
        bit 6,a
        jr nz,.f
        res 7,d
.f:     ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        or h
        jr z,.none
.try:   ld a,(hl)
        inc hl
        cp d
        jr nz,.no1
        ld a,(hl)
        inc hl
        cp b
        jr nz,.no2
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
.no1:   inc hl
.no2:   inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jr nz,.try
.none:  ld hl,(v_miss)
        inc hl
        ld (v_miss),hl
        ld a,0xFF
        pop bc
mask_all:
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
        ld de,(render.de + 1)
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
.a1:    ld a,0
        .4 ldix
.lo:    ld hl,0
.a2:    ld a,0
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
.all:   ld hl,SNEW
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
        xor a
        ld (v_full),a
        ld hl,(v_ff)
        ld a,h
        or l
        ret z
        nextreg 0x57,1
        ld hl,SITE_LOCAL_MAP_A          ; outside the room: red
        ld de,WIN6 + 0x1800
        ld bc,CELLS
.ff:    ld a,(hl)
        inc a
        jr nz,.no
        ld a,18
        ld (de),a
.no:    inc hl
        inc hl
        inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.ff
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
        or (WIN6 + 0x1800) / 256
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

; a new room: how many cells lie outside it
count_ff: xor a
        ld (v_room),a
        nextreg 0x57,1          ; the game's maps: these cells are marked in both
        ld hl,SITE_LOCAL_MAP_A
        ld de,0
        ld bc,CELLS
.c:     ld a,(hl)
        inc a
        jr nz,.n
        inc de
.n:     inc hl
        inc hl
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.c
        ld (v_ff),de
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
        ret
page7:  push af
        ld bc,0x243B
        ld a,8
        out (c),a
        inc b
        in a,(c)
        or 0x80                 ; 48K paging unlocked for the next write, which locks it again
        out (c),a
        ld bc,0x7FFD
        pop af
        out (c),a
        nextreg 0x51,CODE_PAGE
        ret
show5:  push bc
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        ld a,0x30
        call page7
        xor a
        ld (v_shown),a
        inc a
        ld (v_full),a
        pop bc
        ret
h_bank5: push af
        ld a,(v_shown)
        or a
        call nz,show5
        pop af
        ld hl,HW_ATTR
        ret
h_room: pop ix
        push af
        ld a,1
        ld (v_room),a
        ld (v_full),a
        pop af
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
        ld bc,0xFFE0
        add hl,bc
        call copycell
        pop hl
        pop de
        pop bc
        pop af
        and a
        sbc hl,bc
        ret
; HL = a colour cell of the game's screen: the cell to bank 7
copycell: ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (.sp + 3),a
        nextreg 7,3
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
.sp:    nextreg 7,0
        ret
code_end:

; ------------------------------------------------------------- variables
v_lp:   dw list_top             ; the list's last event
v_sp:   dw 0
v_spd:  db 0
v_line: dw 0
v_el:   dw 0
v_goal: dw 0
v_scan: dw 0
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
v_drawn: db 0                   ; this pass changed the back picture (keep the order: h_pass)
v_drawn2: db 0
v_full: db 1
v_room: db 1
v_shown: db 0                   ; 0 the game's screen, 1 bank 7 and Layer 2
v_ff:   dw 0                    ; cells outside the room
v_miss: dw 0
v_ntick: db 32
r_ev:   dw 0
r_last: dw 0
r_cols: dw 0
r_kind: db 0
r_first: db 0
        ALIGN 32
work:   ds 16,0
regblock: ds 20,0
        ds 160,0
hstack:
        ALIGN 256
        ds 64,0                 ; an interrupt on the list's stack
list_low EQU $ & 0xFF00
        ds 0x3D00 - $,0
list_top:
        ds 0x300,0              ; the ROM's character set, put there by the engine
page_end:
        ASSERT list_low + 8 * 512 <= list_top
        ASSERT SDIRTY + 2 * ((list_top - list_low) / 8) + 32 <= 0xE000   ; not-address: the page's end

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
        SAVEBIN "ttd_setup.bin",setup,setup_end-setup

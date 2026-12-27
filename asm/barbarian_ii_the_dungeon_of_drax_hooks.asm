; Barbarian II: The Dungeon of Drax (Palace 1988, 128K): hero, creatures and effects as hardware sprites over the game's own clean scenery.
; Engine nexclash/barbarian_ii_the_dungeon_of_drax.py, facts games/barbarian_ii_the_dungeon_of_drax.md, sites docs/sites/<same>.json.
; The game puts figures into spare cells, points its view table at them, copies the view (0xAA2D) and takes them out of the table
; again (0xA9E7). Hook e_view stands at the CALL of the copier: patterns of the new picture go into the half not on show, the game's
; own 0xA9E7 cleans the table, below the view the sprites change and the game's copier puts the bare scenery on the screen; the rest
; of the original's time is waited out. Hook e_black: sprites off as the view is blackened.
; The interrupt handler pages music in by port 0x7FFD: that puts the ROM back into slots 0 and 1, where the hook's pages are. So
; the vector's JP leads to `isr` while the hook runs, which maps them again behind the handler. No DI anywhere.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hook
PG_HERO EQU 27                                  ; not-address: 2 pages: the pictures' lists: man, princess
PG_FOE  EQU 29                                  ; not-address: 2 pages: creatures and effects: levels 1 and 2, 3 and 4
PG_LIB  EQU 32                                  ; not-address: the tiles, 64 a page
STUBS   EQU SITE_LOCAL_SPARE_BYTES + 88         ; behind the start-up tail
HLIST   EQU 0x3C00                              ; not-address: 64 x 5 attribute bytes
BUF     EQU 0x3E00                              ; not-address: the picture's list in hand
BUFLEN  EQU 134                                 ; not-address: bytes: 6 + 4 x 32
KEEP    EQU 0x3F00                              ; not-address: 0xFF a line of the picture that is drawn, from 16 lines above it
KEEPLEN EQU 144                                 ; not-address: lines
MOST    EQU 64                                  ; not-address: sprites and patterns of a half
PRINCESS EQU 53                                 ; not-address: the byte at local.hero.which with her pictures in
SPR_ON  EQU 0x01                                ; not-address: NextReg 0x15: sprites on
SHOWN_AT EQU 160                                ; not-address: first line below the view
LATEST  EQU 238                                 ; not-address: last line at which the copier still ends before the view (108 lines with an interrupt)
SPAN    EQU 660                                 ; not-address: lines the original's copy takes at least (151,099 T, 228 a line)
        INCLUDE "lib/hlib_speed.asm"

; =============================== stubs, in spare bytes of the game's bank 2 ===============================
        ORG STUBS
e_view: push hl
        push de
        ld hl,isr
        ld (SITE_LOCAL_VECTOR_OPERAND),hl
        nextreg 0x51,PG_HOOK
        jp h_view
x_view: push hl
        ld hl,SITE_LOCAL_HANDLER
        ld (SITE_LOCAL_VECTOR_OPERAND),hl
        pop hl
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ret
e_black: nextreg 0x15,0x00
        ld hl,HW_ATTR + 160
        jp SITE_LOCAL_REST_OF_BLACK
isr:    push hl
        ld hl,isr_out
        ex (sp),hl
        jp SITE_LOCAL_HANDLER
isr_out: nextreg 0x51,PG_HOOK
i_slot0: nextreg 0x50,0xFF                      ; operand: the page the hook has in slot 0
        ret
stubs_end:

; =============================== the hook's page ===============================
        ORG 0x2000                              ; not-address: slot 1
code:
h_view: HLIB_SPEED_IN_ABC v_speed               ; A, B, C and the flags are the copier's to set
        call rline
        ld (v_last),hl
        ld hl,0
        ld (v_gone),hl
        call figures
.neg_clean: call SITE_LOCAL_CLEAN                   ; the game's own: its table shows the scenery alone
below:  call tick                               ; until the beam is below the view, with time for the whole copy before it comes back
        ld de,-SHOWN_AT
        add hl,de                               ; a line above: a high number
        ld de,LATEST - SHOWN_AT + 1
        or a
        sbc hl,de
.neg_beam: jr nc,below
        call flip
        call SITE_LOCAL_COPIER                  ; the game's own: IX, IY, BC, F and the other set are what it leaves
        push af
        push bc
rest:   call tick
        ld hl,(v_gone)
        ld de,SPAN
        or a
        sbc hl,de
.neg_time: jr c,rest
        pop bc
        HLIB_SPEED_OUT_A v_speed
        pop af
        pop de                                  ; HL and DE pass through the copier
        pop hl
        jp x_view

; ---- the lines since the hook began; HL = the line now (called at least once a frame)
tick:   call rline
        ld de,(v_last)
        ld (v_last),hl
        push hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,311                               ; not-address: lines of a 128K frame
        add hl,de
.p:     ld de,(v_gone)
        add hl,de
        ld (v_gone),hl
        pop hl
        ret

rline:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        cp h
        jr nz,rline
        ret

; ---- the sprites of this picture: list and patterns
figures: ld a,(v_half)
.neg_half: xor MOST
        ld (v_half),a                           ; the half that is not on show: patterns 0-63 or 64-127
        ld (v_pat),a
        rrca                                    ; two patterns a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; from here on the patterns follow each other
        ld iy,HLIST
        ld a,MOST
        ld (v_left),a
        ld a,(SITE_LOCAL_VAR_LEVEL)
        dec a
        cp 4                                    ; not-address: levels
        jr nc,.off
        ld (v_level),a
        ld c,a                                  ; the hero: page by man or princess, 80 pictures a level
        ld a,(SITE_LOCAL_HERO_WHICH)
.neg_her: cp PRINCESS
        ld a,PG_HERO
        jr nz,.man
        inc a
.man:   ld b,a
        ld a,(SITE_LOCAL_VAR_HERO)
        cp 80                                   ; not-address: pictures
        jr nc,.nohero
        call index
        ld ix,SITE_LOCAL_VAR_RECORDS
        ld de,0x0A00                            ; not-address: 10 records, palette row 0
        call draw
.nohero: ld a,(SITE_LOCAL_VAR_FOE)
        cp 62                                   ; not-address: pictures
        jr nc,.nofoe
        call foepage
        ld ix,SITE_LOCAL_VAR_RECORDS + 200
        ld de,0x0A10                            ; not-address: 10 records, palette row 1
        call draw
.nofoe: ld ix,SITE_LOCAL_VAR_RECORDS + 400
        bit 0,(ix+0)
        jr z,.off
        call effect
        jr nz,.off
        call foepage
        ld de,0x0120                            ; not-address: 1 record, palette row 2
        call draw
.neg_off:
.off:   ld a,(v_left)                           ; the rest of the 64: not on show
        or a
        ret z
.o:     ld (iy+0),0
        ld (iy+1),0
        ld (iy+2),0
        ld (iy+3),0x40
        ld (iy+4),0x80
        ld de,5
        add iy,de
        dec a
        jr nz,.o
        ret

; A = picture, C = level or 0 / 1, B = page -> HL = its place in the page's index
index:  ld d,c
        ld e,160                                ; not-address: bytes a level
        mul d,e
        ld l,a
        ld h,0
        add hl,hl
        add hl,de
        ret

foepage: push af
        ld a,(v_level)
        srl a
        ld b,PG_FOE
        jr z,.one
        inc b
.one:   ld a,(v_level)
        and 1
        ld c,a
        pop af
        jr index

; the effect's number in the level's table by its address -> A = 62 + place, Z; NZ: none
effect: ld e,(ix+12)
        ld d,(ix+13)
        ld hl,SITE_LOCAL_TABLE_EFFECTS
        ld b,18                                 ; not-address: entries
.e:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.is
.n:     inc hl
        djnz .e
        inc b                                   ; NZ
        ret
.is:    ld a,62 + 18                            ; not-address: numbers
        sub b
        cp a
        ret

; ---- one figure: B = page, HL = its index place, IX = its first record, D = how many, E = palette row << 4
draw:   ld a,e
        ld (v_row),a
        ld a,d
        ld (v_recs),a
        ld a,b
        call slot0
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret z                                   ; an empty picture
        ld de,BUF
        ld bc,BUFLEN
        ldir
        ld (v_first),ix
        ld a,(BUF+1)
        ld e,a
        ld d,0
        add ix,de                               ; the first strip's record
        bit 0,(ix+0)
        ret z                                   ; no figure
        ld a,(BUF+5)
        inc a
.neg_owner: call z,ownerof                          ; a head or a hand: the kind of its owner
        dec a
        ld hl,(v_row)
        ld h,0
        ld de,v_kinds
        srl l
        srl l
        srl l
        srl l
        add hl,de
.neg_kind: ld (hl),a
        ld a,(SITE_LOCAL_VAR_WORLD)             ; column of the picture's own zero
        ld c,a
        ld a,(ix+5)
        sub c
        call signed
        ld a,(BUF+3)
        bit 1,(ix+0)
        jr nz,.turned
        neg
        call addcol                             ; x - offset
        ld de,-64 + 32                          ; not-address: the lists' bias, the border
        jr .x
.turned: ld a,(BUF+4)
        call addcol                             ; x + offset + width: the picture goes to the left from there
        ld de,64 - 16 + 32                      ; not-address: bias, tile, border
.x:     add hl,de
        ld (v_x),hl
        ld a,(v_row)
        bit 1,(ix+0)
        jr z,.r0
.neg_turn: or 8                                    ; not-address: the sprite's mirror bit
.r0:    ld (v_attr2),a
        ld a,(BUF+2)
        neg
        add a,(ix+2)
        call signed
        add hl,hl
        add hl,hl
        add hl,hl
.neg_y:  ld de,40 + 32 - 16                      ; not-address: the view's first line, the border, the lists' bias
        add hl,de
        ld (v_y),hl
.neg_cut: call cuts
        ld a,(BUF)
        ld b,a
        ld hl,BUF+6
.t:     push bc
        ld a,(v_left)
        or a
        jr z,.full
        dec a
        ld (v_left),a
        call tile
        pop bc
        djnz .t
        ret
.full:  pop bc
        ret

signed: ld l,a                                  ; A -> HL with its sign
        add a,a
        sbc a,a
        ld h,a
        ret

addcol: ld d,0                                  ; HL + A (signed), then cells to dots
        or a
        jp p,.p
        dec d
.p:     ld e,a
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ret

slot0:  ld (i_slot0+3),a
        nextreg 0x50,a
        ret

ownerof: ld hl,(SITE_LOCAL_VAR_OWNER)
        ex de,hl
        ld hl,owners
        ld b,24                                 ; not-address: entries
.o:     ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,.n
        cp d
        jr z,.is
.n:     inc hl
        djnz .o
        ld a,(puffkind)
        inc a
        ret
.is:    ld a,(hl)
        inc a
        ret

; ---- strips the original drops because they begin left of the world: KEEP says which lines stay (v_cut: 0 all of them)
cuts:   xor a
        ld (v_cut),a
        ld ix,(v_first)
        ld a,(v_recs)
        ld b,a
        ld de,20                                ; not-address: a record
.look:  call strip
        jr c,.cut
        add ix,de
        djnz .look
        ret
.cut:   ld a,1
        ld (v_cut),a
        ld hl,KEEP
        ld de,KEEP+1
        ld bc,KEEPLEN-1
        ld (hl),0
        ldir
        ld ix,(v_first)
        ld a,(v_recs)
        ld b,a
        ld hl,KEEP+16                           ; row 0 of the picture
.row:   bit 0,(ix+0)
        jr z,.next
        push hl
        call strip
        pop hl
        jr c,.next
        push hl                                 ; the outline above, where no strip lies there
        ld c,8
        ld de,(v_first)
        push hl
        push ix
        pop hl
        or a
        sbc hl,de
        pop hl
        jr z,.above
        bit 0,(ix-20)
        jr nz,.noabove
.above: dec hl
        inc c
.noabove: ld a,b                                ; and the one below
        dec a
        jr z,.below
        bit 0,(ix+20)
        jr nz,.fill
.below: inc c
.fill:  ld (hl),0xFF
        inc hl
        dec c
        jr nz,.fill
        pop hl
.next:  ld de,8
        add hl,de
        ld de,20                                ; not-address: a record
        add ix,de
        djnz .row
        ret

; IX = a record -> carry: in use and dropped by the original (its place left of the world's first column); BC, DE stay
strip:  or a
        bit 0,(ix+0)
        ret z
        ld a,(SITE_LOCAL_VAR_WORLD)
        ld l,a
        ld a,(ix+5)
        sub l
        ld l,a
        ld a,(ix+6)
        sbc a,0
        ld h,a
        ld a,l
        add a,a
        sbc a,a
        cp h
        scf
        ret nz
        ccf
        ret

; ---- one tile: HL = its 4 bytes (x + 64, y + 16, number), IY = the next sprite
tile:   ld e,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld hl,(v_x)
        ld d,0
        ld a,(v_attr2)
        and 8                                   ; not-address: the mirror bit
        jr nz,.minus
        add hl,de
        jr .x
.minus: or a
        sbc hl,de
.x:     ld a,h                                  ; a sprite's place is 9 bits: one far outside the view would come in again
        cp 2
.neg_far: jp nc,.away
        ld a,(v_attr2)
        bit 0,h
        jr z,.x8
        inc a
.x8:    ld (iy+0),l
        ld (iy+2),a
        ld hl,(v_y)
        ld b,0
        add hl,bc
        ld (iy+1),l
        ld a,(v_pat)
        ld e,a
        inc a
        ld (v_pat),a
        ld a,h
        and 1
        bit 0,e
        jr z,.even
        or 0x40
.even:  or 0x80
        ld (iy+4),a
        srl e
        ld a,e
        or 0xC0
        ld (iy+3),a
        ld de,5
        add iy,de
        pop hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        push bc
        ld a,e                                  ; page = number / 64
        rlca
        rlca
        and 3
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        add a,PG_LIB
        call slot0
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l                                    ; x 128
        pop de                                  ; E = its line in the picture + 16
        ld a,(v_cut)
        or a
        jp nz,.lines
        ld bc,0x005B                            ; not-address: the patterns' port
        REPT 128
        outinb
        ENDR
        pop hl
        ret
.away:  pop hl
        inc hl
        inc hl
        ld a,(v_left)
        inc a
        ld (v_left),a
        ret
.lines: ld d,KEEP >> 8
        ld b,16
.l:     push bc
        ld a,(de)
        inc de
        ld c,a
        ld b,8
.b:     ld a,(hl)
        inc hl
        and c
        out (0x5B),a
        djnz .b
        pop bc
        djnz .l
        pop hl
        ret

; ---- below the view: this picture's sprites and colours
flip:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,HLIST
        ld bc,0x0057                            ; not-address: the attributes' port
        ld a,MOST / 4
.a:     REPT 20
        outinb
        ENDR
        dec a
        jr nz,.a
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0
        ld ix,v_kinds
        ld c,3
.k:     ld d,(ix+0)
        inc ix
        ld e,32                                 ; not-address: bytes a kind
        mul d,e
        ld hl,colours
        add hl,de
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        dec c
        jr nz,.k
        nextreg 0x43,0x00
        nextreg 0x15,SPR_ON
        ret

v_speed: db 0
v_last: dw 0
v_gone: dw 0
v_half: db MOST
v_pat:  db 0
v_left: db 0
v_level: db 0
v_row:  dw 0
v_recs: db 0
v_first: dw 0
v_x:    dw 0
v_y:    dw 0
v_attr2: db 0
v_cut:  db 0
v_kinds: db 0,0,0
puffkind: db 0                                  ; the build stores the smoke's number
owners: ds 72                                   ; and these: 24 x address, kind
        ALIGN 32
colours: ds 1024                                ; 32 kinds x 16 colours x 2 bytes
code_end:
; places the broken builds of the tests write to
neg_clean EQU h_view.neg_clean
neg_beam EQU below.neg_beam
neg_far EQU tile.neg_far
neg_time EQU rest.neg_time
neg_half EQU figures.neg_half
neg_her EQU figures.neg_her
neg_off EQU figures.neg_off
neg_owner EQU draw.neg_owner
neg_kind EQU draw.neg_kind
neg_turn EQU draw.neg_turn
neg_y EQU draw.neg_y
neg_cut EQU draw.neg_cut
        ASSERT code_end <= HLIST

; =============================== start-up, run once by the loader's stub ===============================
        ORG 0xD000                              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x4B,0
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the view: rows 5-19
        nextreg 0x19,255
        nextreg 0x19,40
        nextreg 0x19,159
        nextreg 0x15,0x00
        ret
setup_end:

        SAVEBIN "barbarian2_stub.bin",STUBS,stubs_end-STUBS
        SAVEBIN "barbarian2_code.bin",code,code_end-code
        SAVEBIN "barbarian2_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

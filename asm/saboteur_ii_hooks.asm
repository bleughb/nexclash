; Saboteur II (Durell 1987, 48K): heroine, guards, pumas, bats, flames, what is thrown, glider and motorbike as hardware sprites.
; Engine nexclash/saboteur_ii.py, facts games/saboteur_ii.md; every game address is a SITE_* name (docs/sites/saboteur_ii.json).
; One renderer draws the play area: for each marked cell of 32 x 18 it stacks five maps (scenery, guards 1, guards 2, heroine,
; foreground) into one cell. Here it leaves the three figure maps out, and glider and motorbike are taken out of the foreground map
; while it runs; behind it the figures of the pass go on show as ready-made pictures (pages of the .nex), cut where the foreground or
; a cell that hides figures stands before them. What the figures' cells took in the original is waited out. New room, menu and
; cleared screen: sprites off. Two guards or pumas may stand in one map (three rooms): each keeps its own record and is drawn whole.
; R leaves every hook as the original has it: the game draws its chances from it.
; The game runs with interrupts on: they stay on, the page at slot 0 hands each one to the ROM (isr). So the hooks keep to the
; game's own stack and leave IY and the second register set alone. Entries: free bytes of the 48K ROM (alt ROM image).
        DEVICE ZXSPECTRUMNEXT
PG_PLANE EQU 38                                 ; not-address: each tile's dots that count when covered, and its body's
PG_HOOK EQU 26                                  ; not-address: 8K page of the hook, at slot 0
PG_LIB  EQU 28                                  ; not-address: the pictures' tiles, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a tile page stands
COLS    EQU 32                                  ; not-address: cells a map row
ROWS    EQU 18                                  ; not-address: rows of a map
MOST    EQU 64                                  ; not-address: sprites and patterns of a half
SPR_ON  EQU 0x01                                ; not-address: NextReg 0x15: sprites on, in front of the screen
BELOW   EQU 144                                 ; not-address: first line below the play area
LATEST  EQU 300                                 ; not-address: last line at which the change is done before the beam is back
LINES   EQU 312                                 ; not-address: lines of a 48K frame
EXPAND  EQU 0x1800                              ; not-address: 4 x 256: two dots' mask of a line of eight, pair by pair
HLIST   EQU 0x1C00                              ; not-address: 64 x 5 attribute bytes
BUF     EQU 0x1D40                              ; not-address: a tile that is cut
w_hid   EQU 0x1E80                              ; not-address: 18 lines x 3 bytes
w_vis   EQU w_hid + 64
w_see   EQU 0x1F00                              ; not-address: 18 lines x 4 bytes
KEEP    EQU 0x1DC0                              ; not-address: five rows of the foreground map while glider or motorbike are out of it
HIDES   EQU 199                                 ; not-address: scenery codes from here on hide every figure (the game's stamps)
SOLID   EQU 228                                 ; not-address: foreground codes from here on are solid
FLAME   EQU 163                                 ; not-address: a flame's codes: 163 nozzle, 164 middle, 165 end
FLAMES  EQU 10                                  ; not-address: cells of a flame
FLAME_COLS EQU 25                               ; not-address: the game lays a flame's cell up to this count of columns
THINGS  EQU 6                                   ; not-address: thrown things and bats at a time
FIRST_THING EQU 210                             ; not-address: their first cell code
THING_CODES EQU 16                              ; not-address
PIC     EQU 9                                   ; not-address: bytes of an entry of t_pics
R_PIC   EQU 0                                   ; a figure's record: its picture's address (high byte 0: none)
R_PLACE EQU 2                                   ; its first cell in the map
R_COL   EQU 4
R_ROW   EQU 5
R_FLAG  EQU 6                                   ; 0 as drawn, 1 turned round
R_MAP   EQU 7                                   ; 0 guards 1, 1 guards 2, 2 heroine
R_FIRE  EQU 8                                   ; the first cell of its flame (high byte 0xFF: none)
REC     EQU 10                                  ; not-address: bytes of a record
RECS    EQU 4                                   ; not-address: records a pass. The game's 101 guards keep to their stretch of rooms: never
                                                ; more than two in one room, in three rooms both in the same map
CELLS   EQU ROWS * COLS
; R as the original leaves it (it draws its chances from it): instruction fetches, hooklib.r_check
R_PASS  EQU 85                                   ; not-address: a count
R_ROOM  EQU 6                                   ; not-address: a count
R_STAMP EQU 103                                   ; not-address: a count
R_FLAME EQU 104                                   ; not-address: a count
R_CLEAR EQU 12                                   ; not-address: a count
R_ISR   EQU 19                                   ; not-address: a count: the interrupt's way in and out, between the two readings
R_ISR2  EQU 8                                   ; not-address: a count: the same, before and behind them
R_FRONT EQU 82                                  ; not-address: a count: a cell of glider or motorbike in the foreground map
        INCLUDE "lib/hlib_speed.asm"

; =============================== entries, in the alt ROM image ===============================
        ORG ROM_ORG
e_menu:
neg_menu: nextreg 0x15,0x00
        call r_clear
v_menu: ld hl,0                                 ; operand: the game's own, stored by the build
        ret
e_clear: nextreg 0x15,0x00
        call r_clear
v_clear: ld hl,0
        ret
e_flash:
neg_flash: nextreg 0x15,0x00
        call r_clear
v_flash: ld hl,0
        ret
; ---- R without what these three take more than the original's one instruction
r_clear: push af
        push bc
        ld a,r
        ld b,a
        sub R_CLEAR
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret
; ---- a new room is drawn whole, the maps of figures are empty
e_room:
neg_hide: nextreg 0x15,0x00
        nextreg 0x50,PG_HOOK
        ld a,R_ROOM                             ; not 0; and the fetches of this way in
        ld (v_room),a
; ---- each pass: the scenery, then the figures
e_pass: nextreg 0x50,PG_HOOK
        call h_before
        nextreg 0x50,0xFF
        call SITE_LOCAL_RENDER_ENTRY
        push af
        nextreg 0x50,PG_HOOK
        call h_after
        nextreg 0x50,0xFF
        pop af
        ret
; ---- a guard or puma is stamped into its map: HL = there, DE = picture, A = column, IX = the guard
e_stamp: push af
        push hl
        nextreg 0x50,PG_HOOK
        call h_stamp
        nextreg 0x50,0xFF
        pop hl
        pop af
        jp SITE_LOCAL_STAMP_ENTRY
; ---- a flame begins at HL
e_flame: ld (SITE_LOCAL_FLAME_PLACE),hl
        push af
        push hl
        nextreg 0x50,PG_HOOK
        call h_flame
        nextreg 0x50,0xFF
        pop hl
        pop af
        ret
; ---- the ROM's interrupt routine comes back here
isr_back: nextreg 0x50,PG_HOOK
        jp isr_end
rom_end:

; =============================== the hook's page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:   ds 0x34                                 ; not-address
to_rom: nextreg 0x50,0xFF                       ; the next byte fetched is the ROM's at 0x38
        jp isr
isr:    push af
        ld a,r
        ld (v_ir),a
        push hl
        ld hl,isr_back
        ex (sp),hl
        nextreg 0x51,0xFF
        jp to_rom
isr_end: ld a,(v_slot1)
        nextreg 0x51,a
        push hl                                 ; R goes on by what the ROM's routine took alone; the hook's sum gets the same
        ld a,(v_ir)
        ld l,a
        ld a,r
        ld h,a
        sub l
        sub R_ISR
        ld l,a
        ld a,(v_isr)
        add a,l
        ld (v_isr),a
        ld a,(v_ir)
        add a,l
        sub R_ISR2
        xor h
        and 0x7F
        xor h
        ld r,a
        pop hl
        pop af
        ret

; R at the hook's start, kept; no interrupt in it yet (one that falls between the two is seen: once more). A and flags are lost
        MACRO R_IN
        xor a
        ld (v_isr),a
        ld a,r
        ld (v_r0),a
        ld a,(v_isr)
        or a
        jr z,.r_in
        ld a,-8                                 ; not-address: the fetches of the second try
        ld (v_isr),a
        ld a,r
        ld (v_r0),a
.r_in:
        ENDM

; (at) = R less the interrupts' fetches in the hook so far: between two of these stand the renderer and the interrupts in it.
; more: what a second try adds. A, BC and flags are lost
        MACRO R_NOW at,more
        ld a,(v_isr)
        ld c,a
        ld a,r
        ld b,a
        ld a,(v_isr)
        cp c
        jr z,.at
        ld c,a
        ld a,r
        sub more
        ld b,a
.at:    ld a,b
        sub c
        ld (at),a
        ENDM

; R = as at the start and A more, and what the interrupts in the hook took: until none has come between
r_out:  push hl
        push bc
        ld b,a
.again: ld a,(v_isr)
        ld c,a
        add a,b
        ld hl,v_r0
        add a,(hl)
        xor (hl)
        and 0x7F
        xor (hl)
.neg_r: ld r,a
        ld a,(v_isr)
        cp c
        jr nz,.again
        pop bc
        pop hl
        ret
neg_r   EQU r_out.neg_r

; ---- a record for each guard or puma: two may stand in one map, where the second one's cells take the place of the first one's
h_stamp: push bc
        push af
        R_IN
        ld c,l
        ld b,h
        ld a,(v_recs)
.neg_recs: cp RECS
        jr nc,.full
        inc a
        ld (v_recs),a
        dec a
        push de
        ld d,a
        ld e,REC
        mul d,e
        ld hl,recs
        add hl,de
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        push hl
        ld hl,SITE_LOCAL_LAYER_GUARD1
        ld a,(ix+9)
        rlca
        jr nc,.one
        ld hl,SITE_LOCAL_LAYER_GUARD2
.one:   ld a,c
        sub l
        ld c,a
        ld a,b
        sbc a,h
        ld b,a
        pop hl
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        pop af
        push af
        ld (hl),a
        inc hl
        ld a,(ix+9)
        and 0x7F
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        ld (hl),a
        inc hl
        ld a,(ix+9)
        rlca
        and 1
        ld (hl),a
        inc hl
        ld bc,(v_fire)
        ld (hl),c
        inc hl
        ld (hl),b
.full:  ld a,0xFF
        ld (v_fire+1),a
        ld a,R_STAMP
        call r_out
        pop af
        pop bc
        ret
neg_recs EQU h_stamp.neg_recs

; ---- the flame of the guard whose stamp comes next
h_flame: push bc
        R_IN
        ld bc,SITE_LOCAL_LAYER_GUARD1
        or a
        sbc hl,bc
        ld (v_fire),hl
        ld a,R_FLAME
        call r_out
        pop bc
        ret

; ---- glider and motorbike stand in the foreground map: out of it while the renderer runs. The rooms that have them are known.
h_before: R_IN
        call take_out
        R_NOW v_r1,2                            ; not-address: a count
        ret

take_out: xor a
        ld (v_front),a
        ld (v_fronts),a
.neg_front: jr .look
.look:  HLIB_SPEED_IN_ABC v_speed               ; the search at the hook's clock: at the game's it cost over 1 %
        ld hl,(SITE_LOCAL_THIS_ROOM)
        ld de,-SITE_LOCAL_ROOM_BIKES
        add hl,de
        ld a,h
        or a
        jr nz,.glider
        ld a,l
        cp 8                                    ; not-address: rooms the motorbike goes through
        jr nc,.glider
        ld ix,front_bike
        jr .is
.glider: ld hl,SITE_LOCAL_LAYER_FORE + 5 * COLS ; the glider flies on through the rooms after the first: wherever its cells
        ld c,0                                  ; stand in its two top rows, each at its own column of the picture
.find:  ld a,(hl)
        sub 69                                  ; not-address: its first cell code
        cp 29                                   ; not-address: its cell codes
        jr nc,.no
        push hl
        ld hl,t_glider_at
        add hl,a
        ld a,c
        sub (hl)                                ; the cell (from row 5) less the code's own place: the picture's column
        add a,10                                ; not-address: -10 .. 31
        cp 42                                   ; not-address: that many columns
        pop hl
        jr nc,.no
        ld ix,front_glider
        jr .is
.no:    inc hl
        inc c
        ld a,c
        cp 2 * COLS
        jr c,.find
        jp .bye
.is:
        ld l,(ix+0)
        ld h,(ix+1)
        ld de,KEEP
        ld bc,5 * COLS
        ldir
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,5 * COLS
.c:     ld a,(hl)
        sub (ix+2)
        cp (ix+3)
        jr nc,.n
        ld (hl),0xFF
        ld c,a
        cp (ix+4)                               ; a code of the motorbike standing without its rider
        jr c,.r
        ld a,(ix+5)
        ld (v_front),a
        jr .p
.r:     ld a,(v_front)
        or a
        jr nz,.p
        inc a
        ld (v_front),a
.p:     push hl                                 ; its place: this cell's less the code's own in the picture
        push de
        ld a,c
        ld e,(ix+6)
        ld d,(ix+7)
        add de,a
        ld a,(de)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld (v_fplace),hl
        pop de
        pop hl
        push hl                                 ; the cells drawn this pass took their time in the original
        push de
        ld de,SITE_LOCAL_CELL_FLAGS - SITE_LOCAL_LAYER_FORE
        add hl,de
        ld a,(hl)
        or a
        jr z,.q
        ld hl,v_fronts
        inc (hl)
.q:     pop de
        pop hl
.n:     inc hl
        djnz .c
        ld (v_fix),ix
.bye:   HLIB_SPEED_OUT_A v_speed
        ret

neg_front EQU take_out.neg_front

h_after: push bc
        R_NOW v_r2,7                            ; not-address: a count
        push de
        push hl
        push ix
        HLIB_SPEED_IN_ABC v_speed
        call rline
        ld (v_last),hl
        ld hl,0
        ld (v_gone),hl
        ld a,(v_fronts)
        ld d,a
        ld e,T_FRONT
        mul d,e
        ld (v_time),de
        ld a,(v_fronts)
        ld d,a
        ld e,R_FRONT
        mul d,e
        ld a,e
        ld (v_rskip),a
        ld a,(v_front)
        or a
        jr z,.same
        ld ix,(v_fix)                           ; the foreground map as it was: its cells cut the figures
        ld e,(ix+0)
        ld d,(ix+1)
        ld hl,KEEP
        ld bc,5 * COLS
.neg_keep: ldir
.same:  ld a,(v_room)
        or a
        call z,tally                            ; a new room: no figure is in the maps yet
        call draw
        ld a,(v_speed)                          ; eighths of a line -> lines, fewer when the game runs at a higher clock
        add a,3
        ld b,a
        ld hl,(v_time)
.s:     srl h
        rr l
        djnz .s
        ld a,(v_recs)                           ; less what the hooks take outside the wait: eight lines, and four a stamp
        add a,a
        add a,a
        add a,8                                 ; (eight: the search for the glider and the trim of covered parts)
        ld e,a
        ld d,0
        or a
        sbc hl,de
        jr nc,.z
        ld hl,0
.z:     ld (v_lines),hl
.beam:  call tick                               ; HL = the line now
        ld de,-BELOW
        add hl,de
        ld de,LATEST - BELOW
        or a
        sbc hl,de
        jr c,.now                               ; below the play area
        call over
        jr c,.beam                              ; there is time left: until the beam is there
.now:   call flip
.rest:  call tick
        call over
.neg_time: jr c,.rest
        xor a                                   ; the next pass stamps its own
        ld (v_recs),a
        HLIB_SPEED_OUT_A v_speed
        ld bc,(v_room)                          ; C
        xor a
        ld (v_room),a
        ld a,(v_r2)                             ; the renderer's fetches, and those it left out
        ld hl,v_r1
        sub (hl)
        ld hl,v_rskip
.neg_skip: add a,(hl)
        sub c
        add a,R_PASS
        call r_out
        pop ix
        pop hl
        pop de
        pop bc
        ret
neg_skip EQU h_after.neg_skip
neg_time EQU h_after.neg_time
neg_keep EQU h_after.neg_keep

over:   ld hl,(v_gone)                          ; carry: the original's time is not over
        ld de,(v_lines)
        or a
        sbc hl,de
        ret

; ---- the lines since the hook began; HL = the line now (called at least once a frame)
tick:   call rline
        ld de,(v_last)
        ld (v_last),hl
        push hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,LINES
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

; ---- the pass's figures, back to front, as sprites into the half that is not on show
draw:   xor a
        ld (v_isfront),a
        ld a,(v_half)
.neg_half: xor MOST
        ld (v_half),a
        ld (v_pat),a
        rrca                                    ; two patterns a slot
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; from here on the patterns follow each other
        ld hl,HLIST
        ld (v_ap),hl
        ld a,MOST
        ld (v_left),a
        xor a
        ld (v_ink),a
        ld a,(v_room)
        or a
        jr nz,.front                            ; she is not in the maps yet
        xor a                                   ; the guards of the map behind, then those of the other
.map:   ld (v_map),a
        ld a,(v_recs)
        or a
        jr z,.next
        ld b,a
        ld ix,recs                              ; in the order of their stamps
.g:     push bc
        push ix
        ld a,(v_map)
        cp (ix+R_MAP)
.neg_guards: call z,figure
        pop ix
        ld a,(v_map)
        or a
.neg_flames: call z,flame
        ld de,REC
        add ix,de
        pop bc
        djnz .g
.next:  ld a,(v_map)
        xor 1
        jr nz,.map
        ld hl,(SITE_LOCAL_PLAYER_PICTURE)
        ld (r_player+R_PIC),hl
        ld hl,(SITE_LOCAL_PLAYER_PLACE)
        ld (r_player+R_PLACE),hl
        ld hl,(SITE_LOCAL_PLAYER_COLUMN)        ; column, row
        ld (r_player+R_COL),hl
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        ld (r_player+R_FLAG),a
        ld a,(SITE_LOCAL_PLAYER_COLOUR)
        and 7
        ld hl,inks
        add hl,a
        ld a,(hl)
.neg_ink: ld (v_ink),a
        ld ix,r_player
.neg_player: call figure
        xor a
        ld (v_ink),a
.neg_things: call things
.front: call front
        ld a,0xFF
        ld (v_slot1),a
        nextreg 0x51,0xFF
        ld hl,(v_ap)                            ; the rest of the 64: not on show
        ld a,(v_left)
        or a
        ret z
.neg_off: ld b,a
        xor a
.o:     ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        djnz .o
        ret
neg_half EQU draw.neg_half
neg_flames EQU draw.neg_flames
neg_guards EQU draw.neg_guards
neg_ink EQU draw.neg_ink
neg_player EQU draw.neg_player
neg_things EQU draw.neg_things
neg_off EQU draw.neg_off

; IX = a record. The picture is known by its address and the sum of two of its cells (some pictures change in place)
figure: ld e,(ix+R_PIC)
        ld d,(ix+R_PIC+1)
        ld a,d
        or a
        ret z
        ld hl,t_pics
        ld b,PICS
.f:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        push hl
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,d
        ld l,e
        add hl,a
        ld c,(hl)
        pop hl
        ld a,(hl)
        inc hl
        push hl
        ld h,d
        ld l,e
        add hl,a
        ld a,(hl)
        add a,c
        pop hl
        cp (hl)
        jr z,.is
        pop hl
.n:     ld a,PIC - 1
        add hl,a
        djnz .f
        ret                                     ; no picture of the game's
.is:    inc hl
        pop de
        bit 0,(ix+R_FLAG)
neg_turn: jr z,.l
        inc hl
        inc hl
.l:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        ld e,(ix+R_PLACE)
        ld d,(ix+R_PLACE+1)
        ld (v_place),de
        ld a,(ix+R_COL)
        ld (v_col),a
        ld a,(ix+R_ROW)
        ld (v_line0),a
        call shows
        jp nz,picture
        ret                                     ; wholly outside or hidden

; Z: none of the figure's cells is on the map: outside it, hidden, or (heroine) not stamped. IX = record, HL = list
shows:  ld b,(hl)                               ; rows
        inc hl
        ld c,(hl)
        ld l,(ix+R_PIC)
        ld h,(ix+R_PIC+1)
        ld de,(v_place)
        ld a,(v_line0)
        ld (v_sy),a
.row:   push bc
        push de
        ld a,(v_col)
        ld b,a
        bit 0,(ix+R_FLAG)
        jr z,.x
        ld a,c                                  ; turned round: from its last column back
        dec a
        add de,a
        add a,b
        ld b,a
.x:     ld a,(hl)
        inc hl
        inc a
        jr z,.n
        ld a,b
        cp COLS
        jr nc,.n
        ld a,(v_sy)
        cp ROWS
        jr nc,.n
        push hl
        ld hl,SITE_LOCAL_LAYER_BACK
        bit 1,(ix+R_MAP)
        jr z,.b
        ld hl,SITE_LOCAL_LAYER_PLAYER
.b:     add hl,de
        ld a,(hl)
        pop hl
        jr nz,.girl
        cp HIDES
        jr nc,.n
.yes:   pop de
        pop bc
        or 1
        ret
.girl:  inc a
        jr nz,.yes
.n:     bit 0,(ix+R_FLAG)
        jr nz,.d
        inc de
        inc b
        jr .e
.d:     dec de
        dec b
.e:     dec c
        jr nz,.x
        pop de
        pop bc
        ld a,COLS
        add de,a
        ld a,(v_sy)
        inc a
        ld (v_sy),a
        djnz .row
        xor a
        ret

; ---- what the renderer left out: the cells it draws this pass that hold a figure, map by map, whether a picture is known or not.
; Their time goes into v_time, their fetches into v_rskip
tally:  xor a
        ld (v_shock),a
        ld hl,SITE_LOCAL_CELL_FLAGS
        ld de,0                                 ; D guards 1, E guards 2, B heroine
        ld bc,CELLS / 16
        xor a
.u:     REPT 16
        cp (hl)
        call nz,.cell                           ; A stays 0
        inc hl
        ENDR
        dec c
        jp nz,.u
        push de
        push de
        push bc                                 ; operands the loops left out write as they go: as the last cell of each map leaves them
        push de
        ld hl,0
        ld (v_best),hl
        ld a,d
        or a
        jr z,.e1
        ld hl,(v_end)
        ld de,SITE_LOCAL_LAYER_GUARD1
        ld bc,SITE_LOCAL_TILES_GUARD + 7        ; not-address: a cell's last line
        ld a,(SITE_LOCAL_MIRROR_GUARD1)
        call .end
.neg_end: ld (SITE_LOCAL_MASK_BYTE1),a
.e1:    pop de
        ld a,e
        or a
        jr z,.e2
        ld hl,(v_end+2)
        ld de,SITE_LOCAL_LAYER_GUARD2
        ld bc,SITE_LOCAL_TILES_GUARD + 7        ; not-address: a cell's last line
        ld a,(SITE_LOCAL_MIRROR_GUARD2)
        call .end
        ld (SITE_LOCAL_MASK_BYTE2),a
.e2:    pop bc
        ld a,b
        or a
        jr z,.e3
        push bc
        ld hl,(v_end+4)
        ld de,SITE_LOCAL_LAYER_PLAYER
        ld bc,SITE_LOCAL_TILES_PLAYER + 7       ; not-address: a cell's last line
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        call .end
        ld (SITE_LOCAL_MASK_BYTE3),a
        pop bc
.e3:
        ld a,(v_shock)                          ; the colour site: three NOPs for one LD, not reached where she stands in a flame
        sub b
        add a,a
        ld hl,v_rskip
        add a,(hl)
        ld (hl),a
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        ld c,4                                  ; not-address: her place in the tables
        call .add
        pop bc
        ld a,(SITE_LOCAL_MIRROR_GUARD1)
        ld c,0
        call .add
        pop bc
        ld b,c
        ld a,(SITE_LOCAL_MIRROR_GUARD2)
        ld c,2
.add:   or a                                    ; B cells, A the map's flag
        jr z,.t
        inc c
.t:     ld a,c
        ld hl,cost
        add hl,a
        ld d,b
        ld e,(hl)
        mul d,e
        ld a,rcost - cost
        add hl,a
        ld a,(hl)
        ld hl,(v_time)
        add hl,de
        ld (v_time),hl
        ld d,b
        ld e,a
        mul d,e
        ld a,(v_rskip)
        add a,e
        ld (v_rskip),a
        ret
.end:   push af                                 ; HL = the last cell of the map DE, BC = the last line of cell 0, A = turned
        ld a,(hl)
        or a
        sbc hl,de
        ld d,a
        ld e,8
        mul d,e
        ex de,hl
        add hl,bc
        ld c,(hl)
        pop af
        or a
        jr z,.f
        ld hl,(v_best)
        or a
        sbc hl,de
        jr z,.last
        jr nc,.f                                ; an earlier map's cell came later
.last:  ld (v_best),de
        ld a,c
        ld (SITE_LOCAL_MIRROR_BYTE),a
.f:     ld a,c
        ret
.cell:  push hl
        add hl,SITE_LOCAL_LAYER_PLAYER - SITE_LOCAL_CELL_FLAGS
        ld a,(hl)
        add hl,CELLS
        and (hl)
        add hl,CELLS
        and (hl)
        inc a
        jr nz,.some
        pop hl
        ret                                     ; A = 0
.some:  add hl,-2 * CELLS
        ld a,(hl)
        cp 0xFF
        jr z,.n3
        inc b
        ld (v_end+4),hl
.n3:    add hl,CELLS                            ; the next map
        inc a                                   ; Z: she is not here
        ld a,(hl)
        jr z,.n4
        sub FLAME
        cp 3
        jr nc,.n4
        push hl
        add hl,-CELLS
        ld a,(hl)
        add hl,SITE_LOCAL_LAYER_BACK - SITE_LOCAL_LAYER_PLAYER
        sub FIRST_THING                         ; a thing against the night sky is white: past the flame's test
        cp 14                                   ; not-address: codes of thrown things, four in the middle are none
        jr nc,.in
        sub 4
        cp 4
        jr c,.in
        ld a,(hl)
        dec a                                   ; the sky's code is 1
        jr z,.sky
.in:    ld a,(v_shock)
        inc a
        ld (v_shock),a
.sky:   pop hl
.n4:    ld a,(hl)
        inc a
        jr z,.n1
        inc d
        ld (v_end),hl
.n1:    add hl,CELLS
        ld a,(hl)
        inc a
        jr z,.n2
        inc e
        ld (v_end+2),hl
.n2:    pop hl
        xor a
        ret

neg_end EQU tally.neg_end

; ---- a guard's flame, as the game's own loop lays it: ten cells from its place, up to the first that hides. IX = his record
flame:  ld a,(ix+R_FIRE+1)
        inc a
        ret z
        ld e,(ix+R_FIRE)
        ld d,(ix+R_FIRE+1)
        ld c,(ix+R_COL)
        dec c                                   ; the game's own count of columns
        ld b,FLAMES
.c:     ld a,c
        cp FLAME_COLS
        jr nc,.none
        ld hl,SITE_LOCAL_LAYER_BACK
        add hl,de
        ld a,(hl)
        cp HIDES
        ret nc
        push bc
        push de
        push ix
        ld (v_place),de
        ld a,b                                  ; nozzle, eight times the middle, end
        cp FLAMES
        ld c,0
        jr z,.k
        ld c,2
        dec a
        jr nz,.k
        ld c,4
.k:     ld a,c
        bit 0,(ix+R_FLAG)
        jr z,.f
        add a,6                                 ; not-address: three lists turned round follow
.f:     ld c,a
        ld a,(SITE_LOCAL_FLASH_COLOUR)          ; red and yellow by turns: a palette row each
        and 4
        ld a,c
        jr z,.r
        add a,12                                ; not-address: the yellow one's lists
.r:     ld hl,t_flame
        call cell
        pop ix
        pop de
        pop bc
.none:  bit 0,(ix+R_FLAG)
        jr nz,.d
        inc de
        inc c
        jr .e
.d:     dec de
        dec c
.e:     djnz .c
        ret

; ---- thrown things and bats, each one the heroine's map holds
things: ld ix,SITE_LOCAL_THINGS
        ld b,THINGS
.t:     push bc
        ld a,(ix+0)
        or a
        jr z,.none
        xor 1                                   ; the game has turned to its next look already
        ld e,(ix+3)
        ld d,(ix+4)
        ld (v_place),de
        ld hl,SITE_LOCAL_LAYER_PLAYER
        add hl,de
        cp (hl)
        jr nz,.none
        sub FIRST_THING
        cp THING_CODES
        jr nc,.none
        add a,a
        ld c,a
        ld a,(SITE_LOCAL_MIRROR_FLAG)
        rrca
        ld a,c
        jr nc,.f
        add a,2 * THING_CODES
.f:     ld hl,t_thing
        push ix
        call cell
        pop ix
.none:  ld de,7                                 ; not-address: bytes a thing
        add ix,de
        pop bc
        djnz .t
        ret

; HL = table, A = offset in it, v_place = the cell: a picture of one cell
cell:   add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        or h
        ret z
        ld de,(v_place)
        ld a,e
        and COLS - 1
        ld (v_col),a
        ld a,e                                  ; row = place / 32
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,d
        add a,a
        add a,a
        add a,a
        or c
        ld (v_line0),a
        jp picture

; ---- glider or motorbike: in front of all
front:  ld a,(v_front)
        or a
        ret z
        ld (v_isfront),a                        ; its own cells do not cut it, and it has nothing to trim
        ld ix,(v_fix)
        dec a
        add a,a
        ld l,(ix+8)
        ld h,(ix+9)
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_list),hl
        ld hl,(v_fplace)
        ld de,-SITE_LOCAL_LAYER_FORE
        add hl,de
        ld (v_place),hl
        ld a,(ix+10)
        ld (v_line0),a
        ld a,l                                  ; its row is always the same one: the column is what is left, below 0 too
        sub (ix+11)
        ld (v_col),a

; v_list = rows, columns, palette row, dots of margin at the left, cells under a tile, first tile, tiles; v_place, v_col, v_line0
picture: ld ix,(v_list)
        ld hl,(v_place)
        ld de,-COLS - 1
        add hl,de
        ld (v_cell0),hl
        ld a,(v_line0)
        add a,a
        add a,a
        add a,a
.neg_y: add a,28                                ; not-address: the picture's 32, less 4 of margin
        ld (v_y0),a
        ld a,(v_col)
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,32
        sub (ix+3)
        add hl,a
        ld (v_x0),hl
        ld a,(v_ink)
        or a
        jr nz,.own
        ld a,(ix+2)
.own:   ld (v_row),a
        ld l,(ix+4)
        ld h,(ix+5)
        ld (v_seg),hl
        ld l,(ix+6)
        ld h,(ix+7)
        ld (v_num),hl
        ld b,(ix+8)
        ld de,9
        add ix,de
.t:     push bc
        ld a,(v_left)
        or a
        call nz,tile
        ld hl,(v_num)
        inc hl
        ld (v_num),hl
        pop bc
        inc ix
        djnz .t
        ret
neg_y   EQU picture.neg_y

; (IX) = a tile: row and column in the picture, a nibble each; v_num = its number
tile:   dec a
        ld (v_left),a
        ld hl,(v_ap)
        ld a,(ix+0)
        and 0x0F
        swapnib
        ld de,(v_x0)
        add de,a
        ld (hl),e
        inc hl
        ld a,(ix+0)
        and 0xF0
        ld c,a
        ld a,(v_y0)
        add a,c
        ld (hl),a
        inc hl
        ld a,d
        and 1
        ld d,a
        ld a,(v_row)
        or d
        ld (hl),a
        inc hl
        ld a,(v_pat)
        ld e,a
        inc a
        ld (v_pat),a
        srl e
        ld a,0x80
        jr nc,.even
        ld a,0xC0
.even:  ld d,a
        ld a,e
        or 0xC0
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld (v_ap),hl
        ld de,(v_num)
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
        ld (v_slot1),a
        nextreg 0x51,a
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l                                    ; x 128
        ld a,h
        add a,SLOT1 >> 8
        ld h,a
        ld (v_src),hl
        ld e,c                                  ; two rows of cells a row of tiles, two cells a tile
        ld d,4
        mul d,e
        ld a,(ix+0)
        and 0x0F
        add a,a
        add de,a
        ld hl,(v_cell0)
        add hl,de
        ld (v_cell),hl
        ld hl,(v_seg)
.s:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(v_cell)
        add hl,de
        push hl
        ld de,SITE_LOCAL_LAYER_BACK
        add hl,de
        ld a,(hl)
        pop hl
        cp HIDES
        ld a,SOLID
.neg_back: jr nc,.solid
        ld de,SITE_LOCAL_LAYER_FORE
        add hl,de
        ld a,(hl)
.solid: pop hl
        cp 0xFF
.neg_fore: call nz,cut
        ld de,6
        add hl,de
        ld a,(hl)                               ; the next one's flag
        inc hl
        or a
        jr nz,.s
.neg_trim: call trim
        ld hl,(v_src)
        ld bc,0x005B                            ; not-address: the patterns' port
        ld a,4
.u:     REPT 32
        outinb
        ENDR
        dec a
        jr nz,.u
        ret
neg_back EQU tile.neg_back
neg_fore EQU tile.neg_fore
neg_trim EQU tile.neg_trim

; ---- a covered part takes its outline and inside with it (the verify's seen_of): a dot of them beside a covered dot of the
; figure stays only when it touches a body dot that is on show. A tile's planes are 18 lines of 3 bytes, the tile with one dot
; more on every side: at 0 the dots that count when covered, at 64 the body's.
trim:   ld a,(v_isfront)
        or a
        ret nz
        ld hl,w_see                             ; what lets through: 18 lines of four cells
        ld de,w_see + 1
        ld bc,71                                ; not-address: a count
        ld (hl),0xFF
        ldir
        ld hl,0
        ld (v_any),hl
        ld hl,(v_seg)
        ld de,-s_cell
        add hl,de
        ld a,h
        or l
        ld de,(v_cell)
        ld hl,0x0303                            ; not-address: a cell's picture: three cells, from dot 3 of the first
        ld c,0
        jr z,.kind
        ld hl,0x0407                            ; not-address: a figure's: four, from dot 7 of the one on the left
        dec de
        ld c,-1
.kind:  ld (v_o),de
        ld a,h
        ld (v_ncol),a
        ld a,l
        ld (v_shift),a
        ld a,(ix+0)
        and 0x0F
        add a,a
        add a,c
        ld c,a
        ld a,(v_col)
        dec a
        add a,c
        ld (v_cx),a                             ; the column of the first cell (outside 0..31: off the map)
        ld a,0x01                               ; a bit a cell of the window: 4 a row
        ld (v_bit),a
        ld hl,w_see
        ld bc,0x0503                            ; not-address: the cell row above: 5 lines from its line 3
        call .row
        ld a,0x10                               ; not-address
        ld (v_bit),a
        ld hl,w_see + 5 * 4
        ld bc,0x0800                            ; not-address
        call .row
        ld a,0x01
        ld (v_bit),a
        ld a,1                                  ; the third row's bits are in the second byte
        ld (v_high),a
        ld hl,w_see + 13 * 4
        ld bc,0x0500                            ; not-address: the row below: lines 0..4
        call .row
        xor a
        ld (v_high),a
        ld hl,(v_any)
        ld a,h
        or l
        ret z
        ld a,PG_PLANE
        call .page
        ld a,(v_num)
        and 63
        ld d,a
        ld e,0
        srl d
        rr e                                    ; x 128
        ld a,d
        add a,SLOT1 >> 8
        ld d,a
        ld a,e
        add a,54                                ; not-address: behind the counting dots: the cells that hold any
        ld e,a
        ld hl,(v_any)
        ld a,(de)
        and l
        ld l,a
        inc e
        ld a,(de)
        and h
        or l
        jr nz,.work
        ld a,PG_LIB
        jp .page                                ; nothing that counts is in a cell that covers
.work:  push ix
        ld hl,w_see                             ; the 18 dots of each line, three bytes, in place
        ld ix,w_see
        ld c,18
        ld a,(v_shift)
        ld b,a
.sl:    REPT 3
        ld d,(hl)
        inc hl
        ld e,(hl)
        bsla de,b
        ld (ix+0),d
        inc ix
        ENDR
        inc hl
        dec c
        jr nz,.sl
        ld a,(v_num)
        and 63
        ld d,a
        ld e,0
        srl d
        rr e                                    ; x 128
        ld a,d
        add a,SLOT1 >> 8
        ld d,a
        ld hl,w_see
        ld ix,w_hid
        ld b,54                                 ; not-address: 18 lines x 3
.hv:    ld a,(de)
        ld c,a
        ld a,(hl)
        cpl
        and c
        ld (ix+0),a
        set 6,e
        ld a,(de)
        and (hl)
        ld (ix+64),a
        res 6,e
        inc e
        inc hl
        inc ix
        djnz .hv
        ld a,PG_LIB
        call .page                              ; the tile's page back
        xor a
.y:     ld (v_r),a
        ld e,a
        add a,a
        add a,e
        add a,w_hid & 255
        ld l,a
        ld h,w_hid >> 8
        call spread
        jr z,.yn
        ld (v_k),de                             ; beside what is covered: e = left, d = middle, c = right
        ld a,c
        ld (v_k + 2),a
        ld a,(v_r)
        ld e,a
        add a,a
        add a,e
        add a,w_vis & 255
        ld l,a
        ld h,w_vis >> 8
        call spread
        ld hl,v_k                               ; ... and not beside a body dot on show
        ld a,e
        cpl
        and (hl)
        ld b,a
        inc hl
        ld a,d
        cpl
        and (hl)
        ld d,a
        inc hl
        ld a,c
        cpl
        and (hl)
        add a,a                                 ; dots 1..16 of the 18 -> b, c
        ld a,d
        rla
        ld c,a
        ld a,b
        rla
        ld b,a
        or c
        jr z,.yn
        ld a,(v_src+1)
        cp BUF >> 8
        jr z,.have
        push bc
        ld hl,(v_src)
        ld de,BUF
        ld (v_src),de
        ld bc,128
        ldir
        pop bc
.have:  ld a,(v_r)
        add a,a
        add a,a
        add a,a
        add a,BUF & 255
        ld e,a
        ld d,BUF >> 8
        ld a,b
        call clear
        ld a,e
        add a,4
        ld e,a
        ld a,c
        call clear
.yn:    ld a,(v_r)
        inc a
        cp 16
        jp c,.y
        pop ix
        ret

; A = the first page of the tiles or of their planes: the one that holds this tile's, at slot 1
.page:  ld c,a
        ld de,(v_num)
        ld a,e
        rlca
        rlca
        and 3
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        add a,c
        ld (v_slot1),a
        nextreg 0x51,a
        ret

; this cell covers: its bit
.mark:  push hl
        ld hl,v_any
        ld a,(v_high)
        add hl,a
        ld a,(v_bit)
        or (hl)
        ld (hl),a
        pop hl
        ret

; HL = where the row's lines go, B = how many, C = the cell's first line. v_o moves down a cell row behind it
.row:   ld a,b
        ld (v_lines2),a
        ld a,c
        ld (v_first_line),a
        ld a,(v_cx)
        ld c,a
        ld de,(v_o)
        ld a,(v_ncol)
        ld b,a
.col:   push bc
        push de
        push hl
        ld a,c
        cp COLS
        jr nc,.open                             ; off the map: nothing covers
        ld a,d
        cp CELLS >> 8
        jr c,.in
        jr nz,.open
        ld a,e
        cp CELLS & 255
        jr nc,.open
.in:    push hl
        ld hl,SITE_LOCAL_LAYER_BACK
        add hl,de
        ld a,(hl)
        cp HIDES
        jr nc,.all
        ld hl,SITE_LOCAL_LAYER_FORE
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr z,.none
        cp 69                                   ; not-address: the glider's and motorbike's cells cut, but trim nothing:
        jr c,.code                              ; the rider sits in them, and the trim of every tile of hers cost 7 %
        cp 69 + 68                              ; not-address
        jr c,.none
.code:  cp SOLID
        jr nc,.all
        ld e,a
        ld d,17                                 ; not-address: bytes a cell of the foreground
        mul d,e
        ld hl,SITE_LOCAL_FORE_TILES - 2 * 17    ; not-address: the site is code 2
        add hl,de
        ld a,(v_first_line)
        add a,a
        add hl,a
        call .mark
        pop de                                  ; DE = where the lines go
        ld a,(v_lines2)
        ld b,a
.g:     ld a,(hl)
        inc hl
        ld c,a
        ld a,(hl)
        inc hl
        cpl
        and c
        ld (de),a
        ld a,4
        add de,a
        djnz .g
        jr .open
.none:  pop hl
        jr .open
.all:   call .mark
        pop hl
        ld a,(v_lines2)
        ld b,a
        ld de,4
.z:     ld (hl),0
        add hl,de
        djnz .z
.open:  ld a,(v_bit)
        add a,a
        ld (v_bit),a
        pop hl
        inc hl
        pop de
        inc de
        pop bc
        inc c
        djnz .col
        ld hl,(v_o)                             ; next row of cells
        ld de,COLS
        add hl,de
        ld (v_o),hl
        ret

; HL = three lines of three bytes -> e, d, c = all of them together and one dot to each side. Z: nothing
spread: ld a,(hl)
        inc l
        ld d,(hl)
        inc l
        ld c,(hl)
        inc l
        REPT 2
        or (hl)
        inc l
        ld e,a
        ld a,d
        or (hl)
        inc l
        ld d,a
        ld a,c
        or (hl)
        inc l
        ld c,a
        ld a,e
        ENDR
        ld e,a
        or d
        or c
        ret z
        ld b,e                                  ; to the right
        ld h,d
        ld l,c
        srl b
        rr h
        rr l
        ld a,b
        or e
        ld b,a
        ld a,h
        or d
        ld h,a
        ld a,l
        or c
        ld l,a
        sla c                                   ; to the left
        rl d
        rl e
        ld a,l
        or c
        ld c,a
        ld a,h
        or d
        ld d,a
        ld a,b
        or e
        ld e,a
        or 1                                    ; NZ
        ret

; A = the dots that go of eight (bit 7 the left one), DE = their four bytes in the buffer; DE kept
clear:  or a
        ret z
        cpl
        ld l,a
        ld h,EXPAND >> 8
        push de
        REPT 4
        ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc h
        ENDR
        pop de
        ret

; A = the foreground's code there, HL = lines, first line x 2, place in the tile, first pair, pairs, 8 - pairs: only what the
; foreground lets through stays. HL is kept.
cut:    push hl
        ld (v_code),a
        ld a,(v_isfront)
        or a
        jr z,.cut
        ld a,(v_code)
        sub 69                                  ; not-address: the glider's and the motorbike's codes
        cp 68                                   ; not-address: how many
        jr nc,.cut
        pop hl
        ret
.cut:
        ld de,v_count
        ld bc,6
        ldir
        ld a,(v_src+1)
        cp BUF >> 8
        jr z,.have
        ld hl,(v_src)
        ld de,BUF
        ld (v_src),de
        ld bc,128
        ldir
.have:  ld a,(v_dest)
        add a,BUF & 255
        ld e,a
        ld d,BUF >> 8
        ld a,(v_code)
        cp SOLID
        jr nc,.all
        ld c,a
        push de
        ld e,a
        ld d,17                                 ; not-address: bytes a cell of the foreground
        mul d,e
        ld hl,SITE_LOCAL_FORE_TILES - 2 * 17     ; not-address: the site is code 2
        add hl,de
        pop de
        ld a,(v_line)
        add hl,a
.l:     ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld l,a                                  ; mask 1 and data 0: the figure shows
        ld a,c
        cpl
        and l
        ld l,a
        ld a,(v_first)
        add a,EXPAND >> 8
        ld h,a
        ld a,(v_pairs)
        ld b,a
.b:     ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc h
        djnz .b
        ld a,(v_step)
        add a,e
        ld e,a
        pop hl
        ld a,(v_count)
        dec a
        ld (v_count),a
        jr nz,.l
        pop hl
        ret
.all:   ld a,(v_pairs)
        ld b,a
        xor a
.a:     ld (de),a
        inc e
        djnz .a
        ld a,(v_step)
        add a,e
        ld e,a
        ld hl,v_count
        dec (hl)
        jr nz,.all
        pop hl
        ret

; ---- this pass's sprites on show, all at once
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
        nextreg 0x15,SPR_ON
        ret

; pic, place, column, row, flag, map, flame
recs:   ds REC * RECS                           ; this pass's guards and pumas
r_player: db 0,0,0,0,0,0,0,2,0,0xFF
cost:   ds 6                                    ; eighths of a line a cell: each map as drawn, turned round (the build stores them)
rcost:  ds 6                                    ; its instruction fetches, the same way (the build stores them)
inks:   ds 8                                    ; ink -> palette row x 16 of a heroine in it, 0 = her own (the build stores them)
T_FRONT EQU 22                                  ; not-address: eighths of a line a cell of the foreground
v_recs: db 0
v_fire: dw 0xFFFF                               ; the flame just laid: its guard's stamp follows
v_map:  db 0
v_sy:   db 0
v_shock: db 0                                   ; cells she shares with a flame
v_rskip: db 0
v_end:  dw 0,0,0                                ; the last cell of each map, guards 1, guards 2, heroine
v_best: dw 0
v_r0:   db 0                                    ; R at the hook's start, before and behind the renderer, at an interrupt
v_r1:   db 0
v_r2:   db 0
v_ir:   db 0
v_isr:  db 0                                    ; fetches of the interrupts in the hook
v_room: db 0                                    ; not 0: a new room is drawn whole
v_isfront: db 0                                 ; not 0: the glider's or motorbike's picture is being made
v_any:  dw 0                                    ; the trim: which cells of the window cover
v_bit:  db 0
v_high: db 0
v_o:    dw 0
v_ncol: db 0
v_shift: db 0
v_cx:   db 0
v_r:    db 0
v_k:    ds 3
v_lines2: db 0
v_first_line: db 0
v_front: db 0                                   ; 0 none, 1 glider or motorbike with its rider, 2 motorbike standing
v_fronts: db 0
v_fix:  dw 0
v_fplace: dw 0
v_slot1: db 0xFF
v_speed: db 0
v_last: dw 0
v_gone: dw 0
v_time: dw 0
v_lines: dw 0
v_list: dw 0
v_place: dw 0
v_col:  db 0
v_line0: db 0
v_ink:  db 0
v_src:  dw 0
v_cell0: dw 0
v_cell: dw 0
v_seg:  dw 0
v_num:  dw 0
v_ap:   dw 0
v_x0:   dw 0
v_y0:   db 0
v_row:  db 0
v_half: db MOST
v_pat:  db 0
v_left: db 0
v_code: db 0
v_count: db 0                                   ; six bytes in this order: cut copies them
v_line: db 0
v_dest: db 0
v_first: db 0
v_pairs: db 0
v_step: db 0
; the cells under a tile: map offset, lines, first line x 2, place in the tile, first pair of dots, pairs, 8 - pairs, another one follows
s_figure:                                       ; a figure's tile: 2 cells across; 4 lines, 8 lines, 4 lines down
        dw 0
        db 4,8,0,0,4,4,1
        dw 1
        db 4,8,4,0,4,4,1
        dw COLS
        db 8,0,32,0,4,4,1
        dw COLS + 1
        db 8,0,36,0,4,4,1
        dw 2 * COLS
        db 4,0,96,0,4,4,1
        dw 2 * COLS + 1
        db 4,0,100,0,4,4,0
s_cell:                                         ; one cell's: it stands in the middle
        dw 0
        db 4,8,0,2,2,6,1
        dw 1
        db 4,8,2,0,4,4,1
        dw 2
        db 4,8,6,0,2,6,1
        dw COLS
        db 8,0,32,2,2,6,1
        dw COLS + 1
        db 8,0,34,0,4,4,1
        dw COLS + 2
        db 8,0,38,0,2,6,1
        dw 2 * COLS
        db 4,0,96,2,2,6,1
        dw 2 * COLS + 1
        db 4,0,98,0,4,4,1
        dw 2 * COLS + 2
        db 4,0,102,0,2,6,0
; first row in the map, first code, codes, first code without a rider, its look, places of the codes, lists, row, row's first place
front_glider: dw SITE_LOCAL_LAYER_FORE + 5 * COLS
        db 69,29,29,1                           ; not-address: cell codes
        dw t_glider_at,t_glider
        db 5,5 * COLS
front_bike: dw SITE_LOCAL_LAYER_FORE + 10 * COLS
        db 98,39,32,2                           ; not-address: cell codes
        dw t_bike_at,t_bike
        db 10,(10 * COLS) & 255
; made by the build
t_glider_at: ds 29                              ; not-address: a byte a code: rows x 32 + columns into the picture
t_bike_at: ds 39                                ; not-address
t_glider: dw 0
t_bike: dw 0,0
t_flame: ds 24                                  ; red as drawn (3 codes), turned round, yellow as drawn, turned round
t_thing: ds 4 * THING_CODES                     ; as drawn, turned round
PICS    EQU 39                                  ; not-address: pictures of the three figure maps
t_pics: ds PIC * PICS                           ; address, two cells, their sum, list as drawn, list turned round
lists:
code_end:
        ASSERT KEEP + 5 * COLS <= SLOT1

; =============================== start-up, run once by the loader's stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each row: see-through
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld de,PALBYTES
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        dec de
        ld a,d
        or e
        jr nz,.c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the play area alone: 32 x 18 cells
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,143
        call planes
        ret
; ---- the tiles' two planes, from the tiles the start-up maker has made (they are not in the file) -----------------------------
; ptab (the build appends it): 1 = make them (0: the file holds them, a painted build); for each picture one way round: info
; (bit 0 a picture one cell wide, bit 1 glider or motorbike: nothing counts when covered, bit 2 turned round: its tiles are
; not in the file either), tiles (0 ends the list), each tile's place (row * 16 + column), and for a turned picture each
; tile's source among the tiles of the picture before it, which is this one as drawn; then the few dots that count and are not body: tile (2, high byte 255 ends), byte, bits.
; A tile's body dots are set into a canvas of bits, 16 bytes a line with a dot of room all round; its planes are the 18 x 18
; dots round it. Tiles at slot 2, planes at slot 3; interrupts are off.
T0      EQU 0xE0                                ; not-address: the high byte of four tables of 256, then the canvas
CANVAS  EQU 0xE4                                ; not-address: its high byte
planes: ld hl,ptab
        ld a,(hl)
        or a
        ret z
        inc hl
        ld (p_ptr),hl
        nextreg 0x07,3                          ; speed: start-up
        ld hl,0
        ld (p_tile),hl
        ld c,l                                  ; the tables: a byte of two dots -> which are the body's, at bits 7-6, 5-4 ...
.t:     ld a,c
        and 0xF0
        cp 0x10
        ld a,0
        jr nz,.t1
        ld a,0x80
.t1:    ld e,a
        ld a,c
        and 0x0F
        cp 1
        ld a,e
        jr nz,.t2
        or 0x40
.t2:    ld b,T0
        ld (bc),a
        rrca
        rrca
        inc b
        ld (bc),a
        rrca
        rrca
        inc b
        ld (bc),a
        rrca
        rrca
        inc b
        ld (bc),a
        inc c
        jr nz,.t
        ; the list of the dots of our own follows the pictures
        ld hl,(p_ptr)
.sk:    inc hl
        ld a,(hl)
        inc hl
        or a
        jr z,.sk2
        ld e,a
        dec hl
        dec hl
        bit 2,(hl)                              ; turned: the sources behind the places
        inc hl
        inc hl
        jr z,.sk1
        add hl,a
.sk1:   ld a,e
        add hl,a
        jr .sk
.sk2:   ld (p_exc),hl
.pic:   ld hl,(p_ptr)
        ld a,(hl)
        ld (p_info),a
        inc hl
        ld a,(hl)
        inc hl
        or a
        jp z,.done
        ld (p_count),a
        ld (p_list),hl
        add hl,a
        ld (p_ptr),hl
        ld hl,p_info
        bit 2,(hl)
        jp z,.drawn
        ; turned: each tile is a tile of the picture before, the other way round
        ld hl,(p_ptr)
        ld (p_src),hl
        add hl,a
        ld (p_ptr),hl
        ld b,a
        ld hl,(p_tile)
        ld (p_dest),hl
.tu:    push bc
        ld hl,(p_src)
        ld a,(hl)
        inc hl
        ld (p_src),hl
        ld hl,(p_first)                         ; the picture before
        add hl,a
        call p_at
        add a,PG_LIB
        nextreg 0x52,a
        set 6,h                                 ; not-address: slot 2
        push hl
        ld hl,(p_dest)
        push hl
        inc hl
        ld (p_dest),hl
        pop hl
        call p_at
        add a,PG_LIB
        nextreg 0x53,a
        ld a,h
        or 0x60                                 ; not-address: slot 3
        ld d,a
        ld a,l
        add a,7                                 ; a line's last byte
        ld e,a
        pop hl
        ld b,16
.tl:    DUP 8
        ld a,(hl)
        swapnib
        ld (de),a
        inc l
        dec e
        EDUP
        ld a,e
        add a,16
        ld e,a
        djnz .tl
        pop bc
        djnz .tu
        ; the canvas cleared: the lines this picture's windows reach, 16 bytes each, by PUSH
.drawn: ld hl,(p_count)                          ; L: tiles
        ld h,0
        ld de,(p_list)
        add hl,de
        dec hl
        ld a,(hl)                               ; the last tile is in the lowest row
        and 0xF0
        add a,18                                ; not-address: lines of its window
        ld b,a                                  ; lines
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,CANVAS
        ld h,a
        ld (p_sp),sp
        ld sp,hl
        ld de,0
.cl:    DUP 8
        push de
        EDUP
        djnz .cl
        ld sp,(p_sp)
        ld hl,(p_tile)
        ld (p_first),hl
        ; first: every tile's body dots onto the canvas
        ld ix,(p_list)
        ld a,(p_count)
.in:    push af
        ld hl,(p_tile)
        call p_at
        add a,PG_LIB
        nextreg 0x52,a
        set 6,h                                 ; not-address: slot 2
        ld (p_sp),sp
        ld sp,hl                                ; the tile's bytes, two at a time
        ld a,(ix+0)
        and 0x0F
        add a,a
        add a,17                                ; not-address: a line and a byte in
        ld e,a
        ld a,(ix+0)
        swapnib
        and 0x0F
        add a,CANVAS
        ld d,a                                  ; DE: its place on the canvas
        ld a,16
.row:   ex af,af'
        DUP 2
        pop bc
        ld h,T0
        ld l,c
        ld a,(hl)
        inc h
        ld l,b
        or (hl)
        pop bc
        inc h
        ld l,c
        or (hl)
        inc h
        ld l,b
        or (hl)
        ld (de),a
        inc e
        EDUP
        ld a,e
        add a,14
        ld e,a
        jr nc,.nc
        inc d
.nc:    ex af,af'
        dec a
        jr nz,.row
        ld sp,(p_sp)
        inc ix
        ld hl,(p_tile)
        inc hl
        ld (p_tile),hl
        pop af
        dec a
        jr nz,.in
        ; then: each tile's planes from the canvas
        ld hl,(p_first)
        ld (p_tile),hl
        ld ix,(p_list)
        ld a,(p_count)
.out:   push af
        ld hl,(p_tile)
        call p_at
        add a,PG_PLANE
        nextreg 0x53,a
        ld a,h
        or 0x60                                 ; not-address: slot 3
        ld h,a
        ld (p_dest),hl
        ld de,64                                ; not-address: the body's plane behind the other
        add hl,de
        ex de,hl
        ld a,(ix+0)
        and 0x0F
        add a,a
        ld l,a
        ld a,(ix+0)
        swapnib
        and 0x0F
        add a,CANVAS
        ld h,a
        ld a,18
.wl:    ex af,af'
        ld a,(hl)
        rrca
        and 0x80
        ld b,a
        inc l
        ld a,(hl)
        ld c,a
        srl a
        or b
        ld (de),a
        inc e
        ld a,c
        rrca
        and 0x80
        ld b,a
        inc l
        ld a,(hl)
        ld c,a
        srl a
        or b
        ld (de),a
        inc e
        ld a,c
        rrca
        and 0x80
        ld b,a
        inc l
        ld a,(hl)
        and 0x80
        rrca
        or b
        ld (de),a
        inc e
        ld a,l
        add a,13                                ; not-address: the next line of the canvas
        ld l,a
        jr nc,.nc2
        inc h
.nc2:   ex af,af'
        dec a
        jr nz,.wl
        ld a,(p_info)
        and 2
        jr nz,.next                             ; nothing counts when covered: the file's zeros stay
        ld hl,(p_dest)
        ld d,h
        ld e,l
        ld a,64                                 ; not-address: the body's plane
        add hl,a
        ld bc,54                                ; not-address: 18 lines of 3 bytes
        ldir
        ; the dots of our own
.exc:   ld hl,(p_exc)
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        ld hl,(p_tile)
        or a
        sbc hl,bc
        pop hl
        jr nz,.cells
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld (p_exc),hl
        ld hl,(p_dest)
        add hl,a
        ld a,(hl)
        or c
        ld (hl),a
        jr .exc
        ; which of the window's cells hold such dots
.cells: ld hl,(p_dest)
        ld a,5
        call p_or
        call p_nib
        ld (p_nibs),a
        ld a,8
        call p_or
        call p_nib
        swapnib
        ld b,a
        ld a,(p_nibs)
        or b
        ld (p_nibs),a
        ld a,5
        call p_or
        call p_nib
        ld (p_nibs + 1),a
        ld hl,(p_dest)
        ld a,54
        add hl,a
        ld de,(p_nibs)
        ld (hl),e
        inc hl
        ld (hl),d
.next:  inc ix
        ld hl,(p_tile)
        inc hl
        ld (p_tile),hl
        pop af
        dec a
        jp nz,.out
        jp .pic
.done:  nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x07,0                          ; speed: start-up
        ret
; tile HL -> A = its page from the first, HL = its place in the page
p_at:   ld a,l
        and 63
        ld e,a
        ld a,l
        rlca
        rlca
        and 3
        ld d,a
        ld a,h
        add a,a
        add a,a
        or d
        ld d,a                                  ; D: tile / 64
        ld a,e
        rrca
        ld e,a
        and 0x1F
        ld h,a
        ld a,e
        and 0x80
        ld l,a                                  ; HL = (tile and 63) * 128
        ld a,d
        ret
; A lines of 3 bytes from HL or'ed into E, D, C; HL behind them
p_or:   ld b,a
        ld c,0
        ld d,c
        ld e,c
.l:     ld a,(hl)
        or e
        ld e,a
        inc hl
        ld a,(hl)
        or d
        ld d,a
        inc hl
        ld a,(hl)
        or c
        ld c,a
        inc hl
        djnz .l
        ret
; E, D, C (dots 0-7, 8-15, 16-23 of a window) -> A: a bit for each of its cells across
p_nib:  ld b,0
        ld a,(p_info)
        rrca
        jr c,.thin
        bit 7,e                                 ; dot 0 | 1-8 | 9-16 | 17
        jr z,.w1
        set 0,b
.w1:    ld a,e
        add a,a
        jr nz,.w1y
        bit 7,d
        jr z,.w2
.w1y:   set 1,b
.w2:    ld a,d
        add a,a
        jr nz,.w2y
        bit 7,c
        jr z,.w3
.w2y:   set 2,b
.w3:    bit 6,c
        jr z,.end
        set 3,b
        jr .end
.thin:  ld a,e                                  ; dots 0-4 | 5-12 | 13-17
        and 0xF8
        jr z,.t1
        set 0,b
.t1:    ld a,e
        and 0x07
        jr nz,.t1y
        ld a,d
        and 0xF8
        jr z,.t2
.t1y:   set 1,b
.t2:    ld a,d
        and 0x07
        jr nz,.t2y
        ld a,c
        and 0xC0
        jr z,.end
.t2y:   set 2,b
.end:   ld a,b
        ret
p_ptr:  dw 0
p_exc:  dw 0
p_list: dw 0
p_tile: dw 0
p_first: dw 0
p_dest: dw 0
p_nibs: dw 0
p_src:  dw 0
p_sp:   dw 0
p_info: db 0
p_count: db 0
PALBYTES EQU 448                                ; not-address: 14 rows of 16 colours, two bytes each
colours: ds PALBYTES                            ; the build stores them
ptab:
setup_end:

        SAVEBIN "sab2_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "sab2_code.bin",code,code_end-code
        SAVEBIN "sab2_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

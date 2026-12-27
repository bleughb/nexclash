; Escape from the Planet of the Robot Monsters (Domark 1990, 128K): figures in colours of their own on Layer 2, in the game's order.
; Engine nexclash/escape_from_the_planet_of_the_robot_monsters.py, facts games/escape_from_the_planet_of_the_robot_monsters.md,
; places docs/sites/escape_from_the_planet_of_the_robot_monsters.json (SITE_* names).
;
; Every pass the game draws a list of records, far to near, into a buffer and copies it to the screen. h_fig stands where its
; drawer has a record. A figure is left out of the buffer: its ready coloured picture goes on a hidden Layer 2 picture. A thing that
; is part of the room (desks, crates, doors, fences, gates, shadows, lift beams) is drawn by the game's own code, at 28 MHz, and
; its solid dots are taken off the figures drawn before it, so the room shows through in its own colours. h_show stands
; for the CALL of the copy: it waits out what the original's drawing would still take, lets the game copy, shows the
; hidden picture and clears the figures of the one now hidden. h_other: any other user of the copy (texts, pictures) takes
; Layer 2 off. h_black: the same when the view is painted black after a game over. h_ink: the game paints a level's cells in the
; one attribute of its level data; the line round the figures takes that attribute's ink, the colour of the floors.
;
; Memory: the code is in the alternate 48K ROM (slot 1); the game's own paging (port 0x7FFD) leaves that alone. While a hook works
; with interrupts off: slot 0 the data page, slot 5 the pictures, slots 6 and 7 the Layer 2 picture. Interrupts are on only with
; the game's own paging back.
; Time: v_debt = T of the original not yet spent, in units of 8 T. The hooks' share is counted for memory that waits at 28 MHz.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
PG_DATA EQU 25                  ; not-address: Next page of the data (24: the alternate ROM image)
PG_L2   EQU 32                  ; not-address: 32-35 picture A, 36-39 picture B
PG_ART  EQU 42                  ; not-address: the pictures
ART     EQU 0xA000              ; not-address: the MMU slot 5 window
WIN     EQU 0xC000              ; not-address: the MMU slot 6 window
SKIP    EQU 0xFF                ; in a room thing's picture: outside its body
COLS    EQU 18                  ; a figure's picture with its margin
FROM    EQU 0x5D00              ; not-address: the first address the picture table knows
CHUNKS  EQU 1208                ; pieces of 32 bytes it knows
MAXBOX  EQU 24
TOPLINE EQU 16                  ; the view's first line on the screen
LINES   EQU 112
; the data page, seen in slot 0. Its first 256 bytes take what a picture at the very edge writes behind the last page
v_debt  EQU 0x100
v_back  EQU 0x102               ; the first page of the hidden picture
v_miss  EQU 0x103               ; drawn by the game for want of a picture
v_page  EQU 0x104
v_rows  EQU 0x105
v_row0  EQU 0x106
v_x     EQU 0x107
v_y     EQU 0x108
v_flags EQU 0x109
v_full  EQU 0x10A
v_ptr   EQU 0x10C
v_box   EQU 0x10E               ; the boxes of the hidden picture
v_wide  EQU 0x110
v_look  EQU 0x112               ; the record's flags, and whether its address turns the picture round: read before slots 5 to 7 are changed
v_turn  EQU 0x113
boxa    EQU 0x120               ; how many, then x, y, lines
boxb    EQU 0x180
CHUNK   EQU 0x200               ; per 32 bytes from FROM the number of the picture there, 0xFF none
RECS    EQU 0x700               ; per picture: start (2), flags, lines, page, place in the page (2), number for the second player
COST    EQU 0xC00               ; per way of drawing: T of a line / 2, rest / 4 (2)
PAL     EQU 0xD00
KINDS_N EQU 13                  ; kinds of figure, each with a line entry of its own
F_ROOM  EQU 7
F_WIDE  EQU 6
F_DUKE  EQU 5                   ; the second player's kind takes the other picture
; the hooks' own time in units of 4 T
OWN_FIG  EQU 143                ; a figure, drawn and cleared ...
OWN_LINE EQU 45                 ; ... and a line of it, in 2 T
OWN_BLACK EQU 126               ; the same, drawn all black
OWN_ROOM EQU 92                ; a room thing ...
OWN_BOX  EQU 6                  ; ... for each figure before it ...
OWN_CUT  EQU 26                 ; ... and a cut:
OWN_CUTL EQU 29                 ; a line of it 16 dots wide, in 2 T (32: twice)
OWN_SHOW EQU 225                ; with 150 T more than measured: a pass is never the longer one for it

        ORG ORGP
; ---------------------------------------------------------------- the drawer has a record in IX
h_fig:  bit 1,(ix+12)
        jr nz,.in
        bit 2,(ix+12)
        jr z,.in
        bit 1,(ix+12)           ; outside the view: the game's own way out
        jp SITE_LOCAL_DRAW_TURN
.in:    di
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        push af
        nextreg 0x50,PG_DATA
        call .do
.back:  pop af
.neg_speed: nextreg 0x07,a
        ei
        ret
.do:    ld a,(ix+4)
        ld (v_y),a
        ld a,(ix+3)
        ld (v_x),a
        ld a,(ix+12)
        ld (v_look),a
        ld a,(ix+7)
        and 1
        ld (v_turn),a
; which picture
        ld a,(ix+7)
        and 0xFE
        ld c,a
        ld b,(ix+8)             ; BC = where its first line stands
        ld h,b
        ld l,c
        ld de,0x10000 - FROM
        add hl,de
        jp nc,miss
        ex de,hl
        ld a,b
        ld b,5
        bsrl de,b
        ld b,a
        ld hl,0x10000 - CHUNKS
        add hl,de
        jp c,miss
        ld hl,CHUNK
        add hl,de
        ld a,(hl)
        cp 0xFF
        jp z,miss
.rec:   call record
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld h,b
        ld l,c
        or a
        sbc hl,de
        ex de,hl                ; DE = bytes into it
        pop hl
        jr nc,.got
        sub 1
        jp c,miss
        jr .rec
.got:   ld a,(hl)
        ld (v_flags),a
        bit F_DUKE,a
        jr z,.one
        ld a,(ix+6)
.neg_duke: cp 5                    ; the second player falls
        jr nz,.one
        push de
        ld de,5
        add hl,de
        ld a,(hl)
        call record
        inc hl
        inc hl
        pop de
.one:   inc hl
        ld a,(hl)
        ld (v_full),a
        inc hl
        ld c,(ix+13)
        bit 1,(ix+12)
        jr z,.nw
        ld c,(ix+9)
.nw:    ld b,2
        bsrl de,b               ; E = lines left out at the top
        ld a,d
        or a
        jp nz,miss
        ld a,(v_flags)
        and 1 << F_WIDE
        jr z,.whole
        ld a,e
        or a
        jp nz,miss              ; a wide thing is always whole
.whole: ld a,c
        or a
        jp z,miss
        ld (v_rows),a
        add a,e
        jp c,miss
        ld d,a
        ld a,(v_full)
        cp d
        jp c,miss
        ld a,e
        ld (v_row0),a
        ld a,(v_flags)
        bit F_ROOM,a
        jr nz,.own
        res 4,(ix+12)           ; all black for one pass only
.own:   ld a,(hl)
        inc hl
        nextreg 0x55,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_ptr),hl
        ld a,(v_flags)
        bit F_ROOM,a
        jp nz,room

; ---------------------------------------------------------------- a figure
        call owe                ; the original's time
        ld b,OWN_LINE
        ld a,(v_look)
        bit 4,a
        jr z,.nb
        ld b,OWN_BLACK
.nb:    ld a,(v_rows)
        add a,2
        ld e,a
        ld d,b
        mul d,e
        ld b,1
        bsrl de,b
        add de,OWN_FIG
        call spend
        ld a,(v_x)              ; the first two columns of cells are dark: a figure there is not seen
        and 0xFE
        jp z,back
; the picture's first line and how many: the margin above and below only where the figure is whole
        ld a,(v_row0)
        or a
        ld hl,(v_ptr)
        ld a,(v_y)
        ld c,a
        ld a,(v_rows)
        ld b,a
        ld a,(v_row0)
        jr nz,.cut
        inc b
        dec c
        ld a,c
        inc a
        jr nz,.ends             ; the view's first line: no margin above
        inc c
        dec b
        add hl,COLS
        jr .ends
.cut:   inc a
        ld e,a
        ld d,COLS
        mul d,e
        add hl,de
.ends:  ld a,(v_rows)
        ld e,a
        ld a,(v_row0)
        add a,e
        ld e,a
        ld a,(v_full)
        cp e
        jr nz,.last
        inc b
.last:  ld a,(v_x)
        and 0xFE
        dec a
        ld e,a
        ld d,c
; remembered for the clearing and for the things in front: x, y, lines
        push hl
        ld hl,(v_box)
        ld a,(hl)
        cp MAXBOX
        jr nc,.many
        inc (hl)
        inc hl
        ld c,a
        add a,a
        add a,c
        add hl,a
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        pop hl
        call window
        push ix
        ld a,(v_look)
        bit 4,a
        jp nz,.black
        and 8
        ld c,a
        ld a,(v_turn)
        or c
        ld ixl,b
        ld a,0
        jr nz,.mir
.r:     push de
        DUP COLS
        ldix
        EDUP
        pop de
        inc d
        call z,nextpage
        dec ixl
        jp nz,.r
.done:  pop ix
        jp back
.many:  pop hl
        jp miss
.mir:   add hl,COLS - 1         ; turned round: read from right to left
.m:     push de
        DUP COLS
        lddx
        EDUP
        add hl,2 * COLS
        pop de
        inc d
        call z,nextpage
        dec ixl
        jp nz,.m
        jr .done
; all black for this pass
.black: and 8
        ld c,a
        ld a,(v_turn)
        or c
        ld ixl,b
        ld bc,0
        jr z,.b
        add hl,COLS - 1
        ld bc,0x10000 - 2       ; not-address: two back
.b:     push de
        ld ixh,COLS
.d:     ld a,(hl)
        inc hl
        add hl,bc
        or a
        jr z,.n
.ink:   ld a,0                  ; the entry that is black (the build writes it)
        ld (de),a
.n:     inc de
        dec ixh
        jr nz,.d
        pop de
        ld a,b
        or a
        jr z,.p
        add hl,2 * COLS
.p:     inc d
        call z,nextpage
        dec ixl
        jp nz,.b
        jp .done
; the game's own paging
back:   nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        nextreg 0x50,0xFF
        ret

; A = number of a picture -> HL = its row. DE lost
record: ld e,a
        ld d,8
        mul d,e
        ld hl,RECS
        add hl,de
        ret
; x, line in E, D -> slots 6 and 7, DE = the place there. A lost
window: ld a,d
        rlca
        rlca
        rlca
        and 7
        ld (v_page),a
        push bc
        ld c,a
        ld a,(v_back)
        add a,c
        pop bc
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld a,d
        and 31
        or high WIN
        ld d,a
        ret
; two pages on. DE = the place there, A = 0 or what it was
nextpage: push af
        push bc
        ld a,(v_page)
        add a,2
        ld (v_page),a
        ld b,a
        ld a,(v_back)
        add a,b
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ld d,high WIN
        pop bc
        pop af
        ret

; no picture, or no room to remember it: the game draws it as it always did
miss:   ld hl,v_miss
        inc (hl)
        jr own
; the game's own drawing, with its own paging
own:    call back
.neg_own: call .go
        di
        ret
.go:    bit 1,(ix+12)
        jp SITE_LOCAL_DRAW_TURN

; ---------------------------------------------------------------- a thing of the room
room:   call owe
        ld h,d                  ; 27/32 of it: the game's code runs at 28 MHz
        ld l,e
        ld b,3
        bsrl de,b
        push de
        ld b,2
        bsrl de,b
        pop hl
        add hl,de
        ex de,hl
        add de,OWN_ROOM
        call spend
        ld hl,(v_box)
        ld a,(hl)
        or a
        jp z,own
        inc hl
        ld b,a
        ld e,a
        ld d,OWN_BOX
        mul d,e
        call spend
        ld c,16
        ld a,(v_x)
        and 0xFE
        ld e,a
        ld a,(v_flags)
        bit F_WIDE,a
        jr z,.nw
        ld c,32
        ld a,e
        and 0xF8
        ld e,a
.nw:    ld a,e
        ld (v_x),a
        ld a,c
        ld (v_wide),a
; is one of the figures under it?
.box:   ld a,(hl)               ; its x is odd, one less than the figure's: 255 is -1
        inc hl
        inc a
        ld d,a                  ; D = x + 1
        ld a,e
        add a,c
        jr c,.right             ; the thing ends behind the last column
        cp d
        jr c,.no2               ; ends before the figure begins
.right: ld a,d
        add a,COLS - 1
        jr c,.lines
        cp e
        jr c,.no2
.lines: ld d,(hl)               ; its first line
        ld a,(v_y)
        push bc
        ld c,a
        ld a,(v_rows)
        add a,c
        jr c,.low
        dec a
        cp d
        jr c,.no1               ; the thing ends above it
.low:   inc hl
        ld a,(hl)
        add a,d
        dec a
        cp c
        pop bc
        jr c,.no0
        jr .cut
.no1:   pop bc
.no2:   inc hl
.no0:   inc hl
        djnz .box
        jp own
; take its solid dots off
.cut:   ld a,(v_rows)
        ld b,a
        ld e,a
        ld d,OWN_CUTL
        mul d,e
        ld a,(v_wide)
        bit 5,a
        jr nz,.w2
        ld b,1
        bsrl de,b
.w2:    add de,OWN_CUT
        call spend
        ld a,(v_row0)
        ld e,a
        ld d,16
        mul d,e
        ld hl,(v_ptr)
        add hl,de
        ld a,(v_x)
        ld e,a
        ld a,(v_y)
        ld d,a
        call window
        ld a,(v_y)              ; not below the view
        ld b,a
        ld a,LINES
        sub b
        ld b,a
        ld a,(v_rows)
        cp b
        jr c,.fits
        ld a,b
.fits:  push ix
        ld ixl,a
        ld a,(v_turn)
        ld b,a
        ld a,(v_look)
        ld c,a
        ld a,(v_wide)
        ld ixh,a
        bit 5,a
        jr nz,.kind
        bit 3,c
        jr nz,.turn
.kind:  bit 0,b
        jr nz,.turn
.neg_cut: ld a,SKIP
.r:     push de
        ld b,0
        ld c,ixh
        ldirx
        pop de
        inc d
        call z,nextpage
        dec ixl
        jr nz,.r
.done:  pop ix
        jp own
.turn:  ld a,ixh
        dec a
        add hl,a
        ld a,SKIP
.t:     push de
        ld b,0
        ld c,ixh
        lddrx
        ld c,ixh
        add hl,bc
        add hl,bc
        pop de
        inc d
        call z,nextpage
        dec ixl
        jr nz,.t
        jr .done

; ---------------------------------------------------------------- time
; what the original's drawing of this record takes -> DE in 4 T, and into v_debt. All but IX lost
owe:    ld a,(v_flags)
        bit F_WIDE,a
        jr z,.fig
        ld a,(v_turn)
        add a,8
        jr .have
.fig:   ld a,(v_x)
        and 6
        ld c,0
        jr z,.ns
        inc c
.ns:    ld a,(v_look)
        and 8
        ld b,a
        ld a,(v_turn)
        or b
        jr z,.nm
        set 1,c
.nm:    ld a,(v_look)
        bit 4,a
        jr z,.nb
        set 2,c
.nb:    ld a,c
.have:  ld c,a
        add a,a
        add a,c
        ld hl,COST
        add hl,a
        ld d,(hl)
        inc hl
        ld a,(v_rows)
        ld e,a
        mul d,e
        ld b,1
        bsrl de,b
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        add hl,de
        ex de,hl
        push de
        srl d
        rr e
        ld hl,(v_debt)
        add hl,de
        ld (v_debt),hl
        pop de
        ret
; DE times 4 T spent. A, BC, IX kept, but HL and DE
spend:  push hl
        push af
        srl d
        rr e
        ld hl,(v_debt)
        or a
        sbc hl,de
        ld (v_debt),hl
        pop af
        pop hl
        ret

; ---------------------------------------------------------------- the main loop's copy
h_show: di
        nextreg 0x50,PG_DATA
        ld de,OWN_SHOW
        call spend
        ld hl,(v_debt)
        bit 7,h
        jr nz,.late
        ld a,l
        and 3
        ld (v_debt),a
        xor a
        ld (v_debt + 1),a
.late:  nextreg 0x50,0xFF       ; interrupts stay off: the original loses most of them while it draws, the wait does so too
        bit 7,h
        jr nz,.copy
        ld de,0x10000 - 4       ; not-address: four units a round
.neg_wait:
.w:     add hl,de               ; 32 T a round
        nop
        ld a,0
        jp c,.w
.copy:  di
        call copy
        di
        push bc                 ; as the copy leaves them: a pass with no tile to clean ends with this BC in the second set
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        push af
        nextreg 0x50,PG_DATA
        ld a,(SITE_LOCAL_COPY_SHIFT + 1)
        srl a
        ld c,a
        ld a,192 - TOPLINE
        sub c
        nextreg 0x17,a
        nextreg 0x1C,1
        nextreg 0x18,16
        nextreg 0x18,239
        ld a,TOPLINE
        add a,c
        nextreg 0x18,a
        add a,LINES - 1
        nextreg 0x18,a
        ld a,(v_back)
        ld b,a
        srl a
        nextreg 0x12,a          ; the hidden picture is on show
        ld a,b
.neg_flip: xor PG_L2 ^ (PG_L2 + 4)
        ld (v_back),a
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        ld hl,(v_box)
        ld a,l
        xor low (boxa ^ boxb)
        ld l,a
        ld a,h
        xor high (boxa ^ boxb)
        ld h,a
        ld (v_box),hl
        ld a,(hl)
.neg_clear: or a
        ld (hl),0
        jr z,.none
        ld b,a
.box:   inc hl                  ; the game's interrupts between two figures
        nextreg 0x50,PG_DATA
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        push hl
        push bc
        ld b,c
        call window
        ex de,hl
        ld e,l
        xor a
.line:  DUP COLS
        ld (hl),a
        inc l
        EDUP
        ld l,e
        inc h
        jr nz,.same
        ex de,hl
        call nextpage
        ex de,hl
        ld l,e
.same:  djnz .line
        nextreg 0x56,0
        nextreg 0x57,1
        nextreg 0x50,0xFF
        ei
        nop
        di
        pop bc
        pop hl
        dec b
        jp nz,.box
.none:  nextreg 0x50,0xFF
        pop af
        nextreg 0x07,a
.neg_keep: pop hl
        pop de
        pop bc
        ei
        ret
copy:   call SITE_LOCAL_COPY_MUSIC
        jp SITE_LOCAL_COPY_REST
; any other user of the copy
h_other: di
.neg_other: call off
        jr copy
h_black: call off
        jp SITE_LOCAL_CELLS_FILL
; ---------------------------------------------------------------- a level's cells are painted, A = the level's attribute
h_ink:  push af
        push hl
        push bc
        ld c,a
        and 7
        bit 6,c
        jr z,.dim
        or 8
.dim:   ld hl,inks
        add hl,a
        ld c,(hl)               ; the colour the ULA shows that ink in
        ld hl,v_follow
        ld b,KINDS_N
.l:     ld a,(hl)
        inc hl
        or a
        jr z,.n                 ; a paint file has given this kind's line a colour of its own
        nextreg 0x40,a
        ld a,c
        nextreg 0x41,a
.n:     djnz .l
        pop bc
        pop hl
        pop af
        jp SITE_LOCAL_CELLS_FILL
; the Next's own ULA colours, RRRGGGBB: ink 0-7, then the bright ones (bright magenta is 0xE7, as 0xE3 is the transparent one)
inks:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF    ; not-address: colours
v_follow: ds KINDS_N            ; the line entries that take the level's colour (the build writes them; 0: not this one)
off:    push af
        push bc
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a
        pop bc
        pop af
        ret
code_end:

; ---------------------------------------------------------------- start-up, run by the loader stub
        ORG 0xD000              ; not-address: the stub's setup origin
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,8
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on
        nextreg 0x40,0
        nextreg 0x55,PG_DATA
        ld hl,SETUP_WINDOW + PAL
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,192 - TOPLINE
        nextreg 0x71,0
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA; it is shown with the first copy of the game
        ret
setup_end:
        SAVEBIN "robm_code.bin",ORGP,code_end-ORGP
        SAVEBIN "robm_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

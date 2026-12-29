; Samurai Warrior: The Battles of Usagi Yojimbo (Firebird 1988, 48K) - the rabbit, his enemies and everybody he meets as
; hardware sprites (games/samurai_warrior.md).
; Every game address is a SITE_* name (docs/sites/samurai_warrior.json); hardware values are HW_* names.
; The game draws each picture in a back buffer: the scenery anew, then its figures from up to four records of 41 bytes, then it
; copies the buffer to the screen. 24 changed bytes let its figure plotter write back what it read (the same time), so the
; buffer holds the scenery alone until the copy.
; - e_wait (in place of the wait before the copy): the figures' pictures from the records, sent to sprite slots that are not on
;   show (after a sword's click there is no wait: e_copy does it);
; - e_copy (in place of the copy): below the window the scenery to the screen and the sprites changed with it; then the game's own plotter once more, with its own
;   bytes, so that the buffer ends as the original leaves it; the original's time is waited out;
; - e_step, e_sky: a new scene comes in seven colour steps: the sprites' light parts follow;
; - e_wipe, e_black: the wipe of the screen has reached the figures, or all colours go black: sprites off.
; A figure's picture is one of the library's (made by the build) or made here once, from the game's own bytes, when it is new.
; Stubs in the alt ROM image at ROM_ORG (no variable there); work and variables in the state page at slot 0.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
ROM_ORG EQU 0x386E      ; not-address: the 48K ROM's free bytes
STATE   EQU 25          ; state page (8K page), at slot 0 inside the hooks
WORKPG  EQU 26          ; canvas page, at slot 1
IDXPG   EQU 27          ; the library's keys, 32 bytes an entry, at slot 1
LIBPG   EQU 32          ; the library: 2K an entry, four a page, at slot 1
NMAX    EQU 224         ; entries at most
GAMEPG  EQU 10          ; bank 5's first page, the game's at slot 2
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
SLOT1   EQU 0x2000      ; not-address
OFF     EQU 32          ; not-address: sprite x and y of the screen's corner
VIEW_Y1 EQU 16          ; not-address: the window: lines 16-127, columns 7-30
VIEW_Y2 EQU 127         ; not-address
RECSIZE EQU 41          ; not-address
KEYLEN  EQU 22          ; not-address: the record's bytes that say what its picture is
; canvas page (slot 1): a page a column, a byte a line from 1 on, three planes; two empty columns
; and an empty line round the figure
CS      EQU 0x20        ; not-address: the pages; solid from byte 0
CI      EQU 0x50        ; not-address: ink from here
CM      EQU 0xA0        ; not-address: mask from here
OUTB    EQU 0x2C00      ; not-address: 2K: the picture being made
TTAB    EQU 0x3400      ; not-address: 4 x 3 pages: eight pixels -> a pattern byte: light, ring, ink (the build writes it)
SLOT2   EQU 0x4000      ; not-address: the library's page while OUTB is copied into it
; state page
PTAB    EQU 0x0A00      ; not-address: 12 x (address, its two bytes): the plotter's changed places (the build writes it)
KEYB    EQU 0x0A30      ; not-address: the key asked for
PARTB   EQU 0x0A48      ; not-address: 4 x 6: line, column (+128), lines, bytes, picture
V_SPD   EQU 0x0A60
V_SP    EQU 0x0A62      ; 2: the game's stack
V_SP2   EQU 0x0A64      ; 2
V_CNT   EQU 0x0A66      ; sprites made
V_PREV  EQU 0x0A67      ; sprites shown
V_SET   EQU 0x0A68      ; 0 or 64: the half of the sprite slots in use
V_N     EQU 0x0A69      ; figures
V_F     EQU 0x0A6A      ; figure
V_HASH  EQU 0x0A6B
V_ENT   EQU 0x0A6C      ; its library entry
V_META  EQU 0x0A6D      ; 4: first column, first line, tiles across, tiles down
V_P     EQU 0x0A71      ; parts
V_L0    EQU 0x0A72
V_P0    EQU 0x0A73
V_H     EQU 0x0A74
V_W     EQU 0x0A75
V_COL   EQU 0x0A76
V_LINE  EQU 0x0A77      ; 2: the line at the entry
V_HAS   EQU 0x0A79      ; not-address: 8: which entry a set's figure slot holds (255: none)
HLIB_V_R EQU 0x0A82     ; not-address: 3
V_FC    EQU 0x0A86      ; first canvas column of the picture
V_ONE   EQU 0x0A87      ; 0: one byte wide
V_READY EQU 0x0A85      ; 1: the figures are ready (e_prep)
HLIB_V_PACE EQU 0x0A88  ; not-address: 26 bytes
V_HI    EQU 0x0ABD      ; entries in use (the build writes it)
V_NEXT  EQU 0x0ABE      ; next entry to make (the build writes it)
V_FIRST EQU 0x0ABF      ; first entry the hooks may use (the build writes it)
KTAB    EQU 0x0AC0      ; not-address: a colour a kind; 63: the player (the build writes it)
HASHT   EQU 0x0B00      ; not-address: a byte an entry (the build writes it)
SPR     EQU 0x0C00      ; not-address: 64 x 4: x, y, attribute 2, slot
VTAB    EQU 0x0D00      ; not-address: 112 x (buffer, screen) (the build writes it)
HSTK    EQU 0x1000      ; not-address: the hooks' stack, down from here
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
; R as the original leaves it, mod 128, measured by the verifier
D_WAIT  EQU 27           ; not-address
D_COPY  EQU 115           ; not-address
D_IN    EQU 0           ; not-address
D_STEP  EQU 76           ; not-address
D_SKY   EQU 76           ; not-address
D_WIPE  EQU 121           ; not-address
D_BLACK EQU 120           ; not-address
TWAIT   EQU 178 * 16    ; not-address: the wait before the copy (179.9)
TCOPY   EQU 210 * 16    ; not-address: the copy's time in 1/16 lines (215.5 with its memory waits)
TEARLY  EQU 3 * 16      ; not-address: and more when it starts high on the screen (219.3)
WIPED   EQU 0x0C00      ; not-address: bytes of the screen that are blank when the sprites go
TSTEP   EQU 10 * 16     ; not-address: the first loop of a colour step

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
        jp 0                    ; not used
h_copy: ld a,(V_READY)          ; each picture is timed by itself: what e_wait took too long is given back here
        or a
        jr nz,.r
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
.r:     call hlib_pace_open
        ld hl,(HLIB_V_PACE)
        ld (V_LINE),hl
        ld hl,V_READY
        ld a,(hl)
        ld (hl),0
        or a
        call z,h_prep           ; after a click nothing is ready
; below the window: from here to its first line in the next frame nothing that changes is on show
.negb:
        ld de,0
.w:     push de
        call hlib_line
        pop de
        dec de
        ld a,d
        or e
        jr z,.go                ; no line counter
        ld a,h
        or a
        jr nz,.hi
        ld a,l
        cp VIEW_Y2 + 1
        jr c,.w
        jr .go
.hi:    ld a,l
        cp 34                   ; 290 on: too late for this frame's gap
        jr nc,.w
.go:    call h_view
.negs:
        call h_commit
.negf:
        call h_figs
        ld hl,TCOPY
        ld de,(V_LINE)
        ld a,d
        or a
        jr nz,.t
        ld a,e
        cp 100
        jr nc,.t
        ld hl,TCOPY + TEARLY
.t:     ld a,(V_SPD)
.negt:
        call hlib_pace_wait
        nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; the game waits 180 lines before the copy: time for the figures
h_wait: ld hl,0
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
        call h_prep
        ld a,1
        ld (V_READY),a
        nextreg HW_NR_MMU0 + 1,ROMPG
        ld hl,TWAIT
        ld a,(V_SPD)
        jp hlib_pace_wait

; the scenery: 24 columns, 112 lines, from the buffer to the screen
h_view: ld (V_SP2),sp
        ld sp,VTAB
        ld a,112
.l:     pop hl
        pop de
        DUP 24
        ldi
        EDUP
        dec a
        jp nz,.l
        ld sp,(V_SP2)
        ret

; the game's own plotter over the buffer, with its own bytes: figures, records and registers as in the original
h_figs: ld hl,PTAB
        ld b,12
.on:    ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        djnz .on
        ld a,0xC3
        ld (SITE_LOCAL_FIGURES_DONE),a
        ld hl,.back
        ld (SITE_LOCAL_FIGURES_DONE + 1),hl
        ld a,(SITE_LOCAL_FIGURES_COUNT)
        ld (SITE_LOCAL_FIGURES_LEFT),a
        ld (V_SP2),sp
        jp SITE_LOCAL_FIGURES_DRAW
.back:  ld sp,(V_SP2)
        ld hl,0x7BED            ; not-address: the bytes ED 7B of LD SP,(nn)
        ld (SITE_LOCAL_FIGURES_DONE),hl
        ld a,SITE_LOCAL_STACK_KEPT & 255
        ld (SITE_LOCAL_FIGURES_DONE + 2),a
        ld hl,PTAB
        ld b,12
.off:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        ld a,0xA7
        ld (de),a
        inc de
        ld a,0xB7
        ld (de),a
        djnz .off
        ret

; ---- the figures: pictures into the sprite slots not on show, the list of sprites ----
h_prep: ld a,(V_SET)
        xor 64
        ld (V_SET),a
        xor a
        ld (V_CNT),a
        ld (V_F),a
        ld iy,SPR
        ld a,(SITE_LOCAL_FIGURES_COUNT)
        or a
        ret z
        cp 5
        jr c,.n
        ld a,4
.n:     ld (V_N),a
        ld ix,SITE_LOCAL_RECORDS
.f:     call h_key
        call h_find
        ld (V_ENT),a
        call h_send
        call h_place
        ld de,RECSIZE
        add ix,de
        ld a,(V_F)
        inc a
        ld (V_F),a
        ld hl,V_N
        cp (hl)
        jr c,.f
        ret

; what the picture of the record at IX is made of -> KEYB: +0x0C lines, bytes, picture; then up to three parts of 6 bytes
h_key:  push ix
        pop hl
        ld de,0x0C              ; not-address
        add hl,de
        ld de,KEYB
        ld bc,4
        ldir
        ld a,3
.p:     ex af,af'
        ld a,(hl)
        or a
        jr z,.z                 ; no more parts: the rest of the record is old
        ld c,6
        ldir
        ex af,af'
        dec a
        jr nz,.p
        ret
.z:     ex af,af'
        ld b,a
        add a,a
        add a,b
        add a,a
        ld b,a
        xor a
.c:     ld (de),a
        inc de
        djnz .c
        ret

; KEYB -> A = its entry; a new one is made
h_find: ld hl,KEYB
        ld b,KEYLEN
        xor a
.h:     rlca
        xor (hl)
        inc hl
        djnz .h
        ld (V_HASH),a
        nextreg HW_NR_MMU0 + 1,IDXPG
        ld a,(V_HI)
        ld c,a
        ld b,0
        ld hl,HASHT
.s:     ld a,b
        or c
        jp z,h_make
        ld a,(V_HASH)
        cpir
        jp nz,h_make
        push hl
        push bc
        ld a,l
        dec a
        ld (V_ENT),a
        call h_entry
        ld de,KEYB
        ld b,KEYLEN
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc hl
        inc de
        djnz .c
        pop bc
        pop hl
        ld a,(V_ENT)
        ret
.no:    pop bc
        pop hl
        jr .s

h_entry:                        ; A = an entry -> HL = its key in the index page
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or SLOT1 >> 8
        ld h,a
        ret

; entry (V_ENT) of the figure (V_F): its measures, its patterns into the figure's 16 slots unless they are there
h_send: nextreg HW_NR_MMU0 + 1,IDXPG
        ld a,(V_ENT)
        call h_entry
        ld de,KEYLEN
        add hl,de
        ld de,V_META
        ld bc,4
        ldir
        ld a,(V_SET)
        rlca
        rlca
        rlca
        rlca                    ; 64 -> 4
        ld hl,V_F
        add a,(hl)
        ld e,a
        ld d,0
        ld hl,V_HAS
        add hl,de
        ld a,(V_ENT)
        cp (hl)
        ret z
        ld (hl),a
        ld c,a
        srl a
        srl a
        add a,LIBPG
        nextreg HW_NR_MMU0 + 1,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        or SLOT1 >> 8
        ld h,a
        ld l,0
        ld a,(V_META + 3)
        or a
        ret z
        ld d,a                  ; rows of tiles
        call h_slot
        ld e,a
.r:     push hl
        ld a,e
        srl a                   ; a multiple of 4: the port takes slot / 2
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_META + 2)
        ld c,SPORT
.t:     ld b,128
.b:     DUP 16
        outi
        EDUP
        jp nz,.b
        dec a
        jr nz,.t
        pop hl
        inc h
        inc h                   ; 512 bytes a row of tiles
        ld a,e
        add a,4
        ld e,a
        dec d
        jr nz,.r
        ret

h_slot: ld a,(V_F)              ; A = the figure's first slot in the set not on show
        add a,a
        add a,a
        add a,a
        add a,a
        push bc
        ld b,a
        ld a,(V_SET)
        add a,b
        pop bc
        ret

; the sprites of the figure at IX -> SPR
h_place:
        ld a,(V_META + 2)
        or a
        ret z
        ld a,(V_META)           ; its first column x 8
        ld l,a
        rlca
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+5)
        sub SITE_LOCAL_SHIFT_PAGES
        ld e,a
        ld d,0
        add hl,de               ; + the shift: from the record's column to the figure's left edge
        ld a,(ix+0)
        ld e,a
        rlca
        sbc a,a
        ld d,a
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; the record's column x 8
        ld a,(ix+2)
        or a
        ld a,0
        jr nz,.m
        add hl,de
        ld de,8 + OFF           ; buffer column 0 is column 1 of the screen
        add hl,de
        ld bc,16
        jr .x
.m:     sbc hl,de
.negm:
        ld de,32 + 7 - 15 + OFF
        add hl,de
        ld bc,-16
        ld a,8
.x:     ld (.at + 1),a
        push hl                 ; the colour: its kind, the last record is the player
        ld a,(V_F)
        inc a
        ld hl,V_N
        cp (hl)
        ld a,63
.negp:
        jr z,.k
        ld a,(ix+0x22)
        and 31
.k:     add a,KTAB & 255
        ld l,a
        ld h,KTAB >> 8
        ld a,(hl)
        pop hl
        add a,a
        add a,a
        add a,a
        add a,a
.at:    or 0
        ld (.a2 + 1),a
        ld a,(V_META + 1)
        add a,(ix+1)
        add a,VIEW_Y1 + OFF
        ld (.y + 3),a
        call h_slot
        ld (.s + 1),a
        ld a,(V_META + 3)
.r:     push af
        push hl
        ld a,(V_META + 2)
        ld d,a
.s:     ld e,0
.t:     ld (iy+0),l
.y:     ld (iy+1),0
        ld a,h
        and 1
.a2:    or 0
        ld (iy+2),a
        ld (iy+3),e
        inc e
        add hl,bc
        push bc
        ld bc,4
        add iy,bc
        pop bc
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
        dec d
        jr nz,.t
        pop hl
        ld a,(.y + 3)
        add a,16
        ld (.y + 3),a
        ld a,(.s + 1)
        add a,4
        ld (.s + 1),a
        pop af
        dec a
        jr nz,.r
        ret

; ---- the sprites of the list on, the others off ----
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld hl,SPR
        or a
        jr z,.hd
.w:     ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        srl a
        ld d,a
        ld a,0x80
        jr nc,.e
        ld a,0xC0
.e:     nextreg 0x39,a
        ld a,d
        or 0xC0
        nextreg 0x38,a          ; visible last
        inc c
        djnz .w
.hd:    ld a,(V_PREV)
        sub c
        jr c,.d
        jr z,.d
        ld b,a
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
.d:     ld a,(V_CNT)
        ld (V_PREV),a
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret

; ---- colours: A = 255: every colour its own, else every colour but black is colour A ----
; Sixteen sets of sixteen: colour 1 of a set is the set's own number, the others are the Spectrum colours
h_pal:  ld hl,COLS
        cp 255
        jr z,.own
        add a,l
        ld l,a
        ld e,(hl)
        ld l,COLS & 255
        ld b,16
        nextreg 0x43,0x20
        nextreg 0x40,0
.s:     xor a
        nextreg 0x41,a
        ld a,e
        DUP 7
        nextreg 0x41,a
        EDUP
        xor a
        nextreg 0x41,a
        ld a,e
        DUP 7
        nextreg 0x41,a
        EDUP
        djnz .s
        ret
.own:   nextreg 0x43,0x20
        nextreg 0x40,0
        ld d,COLS & 255
.o:     xor a
        nextreg 0x41,a
        ld l,d
        ld a,(hl)
        nextreg 0x41,a
        ld l,(COLS & 255) + 2
        ld b,14
.i:     ld a,(hl)
        inc l
        nextreg 0x41,a
        djnz .i
        inc d
        ld a,d
        cp (COLS & 255) + 16
        jr nz,.o
        ret

; a colour step (C = the colour byte, paper C / 8), or the scene's own colours
h_step: ld a,c
        rrca
        rrca
        rrca
        and 7
        jr h_sky.p
h_sky:  ld a,255
.p:     push af
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
        pop af
neg_pal:
        jp h_pal

; ---- a picture the library does not have: made from the game's bytes, KEYB -> A = its entry ----
h_make: push ix
        push iy
        nextreg HW_NR_MMU0 + 1,WORKPG
        xor a
        ld (V_P),a
        ld de,PARTB
        ld hl,KEYB
        ld a,(hl)
        or a
        jr z,.nm
        ld a,0x80
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld bc,4
        ldir
        ld a,1
        ld (V_P),a
.nm:    ld hl,KEYB + 4
        ld b,3
.p:     ld a,(hl)
        or a
        jr z,.pe
        push bc
        xor 0x80
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        xor 0x80
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        or a
        jr z,.empty
        ld bc,4
        ldir
        ld a,(V_P)
        inc a
        ld (V_P),a
        jr .pn
.empty: dec de
        dec de
        ld bc,4
        add hl,bc
.pn:    pop bc
        djnz .p
.pe:    ld hl,0x8080            ; not-address: line 0, column 0
        ld a,(V_P)
        or a
        jr z,.b0
        ld hl,0xFFFF            ; not-address
.b0:    ld (V_L0),hl            ; and V_P0
        ld hl,0
        ld (V_H),hl             ; and V_W
        or a
        jp z,h_out
        ld b,a                  ; the box round all parts
        ld ix,PARTB
        ld de,6
.b:     ld a,(ix+0)
        ld hl,V_L0
        cp (hl)
        jr nc,.b1
        ld (hl),a
.b1:    add a,(ix+2)
        ld hl,V_H
        cp (hl)
        jr c,.b2
        ld (hl),a
.b2:    ld a,(ix+3)
        cp 6
        jr c,.b3
        ld a,5                  ; the plotter's widest
        ld (ix+3),a
.b3:    ld a,(ix+1)
        ld hl,V_P0
        cp (hl)
        jr nc,.b4
        ld (hl),a
.b4:    add a,(ix+3)
        ld hl,V_W
        cp (hl)
        jr c,.b5
        ld (hl),a
.b5:    add ix,de
        djnz .b
        ld hl,V_L0
        ld a,(V_H)
        sub (hl)
        cp 65
        jr c,.b6
        ld a,64
.b6:    ld (V_H),a
        inc hl
        ld a,(V_W)
        sub (hl)
        cp 9
        jr c,.b7
        ld a,8
.b7:    ld (V_W),a
        dec a
        ld (V_ONE),a
        ld a,(V_W)              ; the canvas empty: columns 0 to W + 3
        add a,4
        ld d,CS
.e:     ld h,d
        ld l,0
        ld (hl),l
        ld e,1
        ld bc,CM
        ldir
        dec (hl)
        ld c,65
        ldir
        inc d
        dec a
        jr nz,.e
        ld a,(V_P)
        ld b,a
        ld ix,PARTB
.d:     push bc
        call h_part
        ld de,6
        add ix,de
        pop bc
        djnz .d
; solid = ink or not mask
        ld a,(V_W)
        ld d,a
        ld h,CS + 2
.s:     ld a,(V_H)
        ld b,a
        ld l,CI + 1
.s1:    ld c,(hl)               ; ink
        ld a,l
        add a,CM - CI
        ld l,a
        ld a,(hl)
        cpl
        or c
        ld c,a
        ld a,l
        sub CM
        ld l,a
        ld (hl),c
        add a,CI + 1
        ld l,a
        djnz .s1
        inc h
        dec d
        jr nz,.s
; the ring closed where the picture's black reaches its edge: solid = solid and what lies beside, above and below ink. Not below
; the last line, where the ground cuts the legs
        ld a,CS + 2
        ld (V_FC),a
        ld a,(V_ONE)
        or a
        jr z,.lines
        ld a,(V_W)
        add a,2
        ld b,a
        ld h,CS + 1
.g:     push bc
        ld a,(V_H)
        inc a
        ld b,a
        ld l,CI
.g1:    ld c,(hl)
        dec h
        ld a,(hl)
        rra
        ld a,c
        rra
        ld d,a
        inc h
        inc h
        ld a,(hl)
        rla
        ld a,c
        rla
        or d
        ld d,a
        dec h
        dec l
        ld a,(hl)
        inc l
        inc l
        or (hl)
        dec l
        or d
        ld d,a
        ld a,l
        sub CI
        ld l,a
        ld a,(hl)
        or d
        ld (hl),a
        ld a,l
        add a,CI + 1
        ld l,a
        djnz .g1
        pop bc
        inc h
        djnz .g
        dec h                   ; the columns either side are part of the picture when something came into them
        call h_any
        jr z,.g2
        ld hl,V_W
        inc (hl)
.g2:    ld h,CS + 1
        call h_any
        jr z,.g3
        ld hl,V_FC
        dec (hl)
        ld hl,V_P0
        dec (hl)
        ld hl,V_W
        inc (hl)
.g3:    ld a,(V_W)
        cp 9
        jr c,.lines
        ld a,8
        ld (V_W),a
.lines: ld hl,V_L0              ; one line more, on top
        dec (hl)
        ld hl,V_H
        inc (hl)
        jp h_out

h_any:  ld a,(V_H)              ; NZ: something in canvas column H
        inc a
        ld b,a
        ld l,0
        xor a
.a1:    or (hl)
        inc l
        djnz .a1
        or a
        ret

h_part: ld a,(V_P0)             ; the part at IX over the canvas: ink = ink and mask or its ink; mask = mask and its mask
        ld c,a
        ld a,(ix+1)
        sub c
        add a,CS + 2
        ld (V_COL),a
        ld a,(V_L0)
        ld c,a
        ld a,(ix+0)
        sub c
        add a,CI + 1
        ld l,a
        ld e,(ix+4)
        ld d,(ix+5)
        ld b,(ix+2)
.y:     ld a,l
        cp CI + 65
        ret nc
        push bc
        ld a,(V_COL)
        ld h,a
        ld b,(ix+3)
        inc b
        dec b
        jr z,.ye
.x:     ld a,h
        cp CS + 10
        jr nc,.skip
        ld a,l
        add a,CM - CI
        ld l,a
        ld a,(de)
        ld c,a
        inc de
        and (hl)
        ld (hl),a
        ld a,l
        sub CM - CI
        ld l,a
        ld a,(hl)
        and c
        ld c,a
        ld a,(de)
        inc de
        or c
        ld (hl),a
        inc h
        djnz .x
.ye:    pop bc
        inc l
        djnz .y
        ret
.skip:  inc de
        inc de
        inc h
        djnz .x
        jr .ye

        MACRO LOOK n
        ld l,c
        ld a,(hl)
        inc h
        ld l,d
        or (hl)
        inc h
        ld l,b
        or (hl)
        inc h
        ld (iy+n),a
        ENDM

; the canvas -> patterns in OUTB, 4 x 4 tiles; then the entry
h_out:  ld (V_SP2),sp
        ld sp,OUTB + 0x800      ; not-address
        ld hl,0
        ld b,0
.z:     push hl
        push hl
        push hl
        push hl
        djnz .z
        ld sp,(V_SP2)
        ld a,(V_W)
        or a
        jp z,h_keep
        xor a
.col:   ld (V_COL),a
        ld c,a
        srl a                   ; tile column x 128 + the half x 4
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,c
        and 1
        add a,a
        add a,a
        or l
        ld l,a
        ld de,OUTB
        add hl,de
        push hl
        pop iy
        ld a,(V_FC)
        add a,c
        ld h,a
        ld l,0
        ld a,(V_H)
        ld b,a
        ld c,(hl)               ; C = this line, E = the line above
        ld e,0
.line:  push bc
        ld a,c
        or a
        jr nz,.some
        inc l
        ld c,(hl)
        ld e,a
        jr .nx
.some:  ld b,e
        inc l
        ld e,(hl)               ; the line below
        ld a,b
        and e
        and c
        ld d,a
        dec l
        dec h
        ld a,(hl)
        rra
        ld a,c
        rra
        and d
        ld d,a
        inc h
        inc h
        ld a,(hl)
        rla
        ld a,c
        rla
        and d                   ; solid with solid on all four sides
        cpl
        and c
        ld d,a                  ; the ring
        ld a,(V_ONE)
        or a
        jr nz,.wide
        ld d,a                  ; a picture one byte wide (the coin) is all its own colour
.wide:  dec h
        ld ixh,c
        ld ixl,e
        push hl
        ld a,l
        add a,CI
        ld l,a
        ld b,(hl)               ; ink
        ld a,b
        cpl
        ld e,a
        and d
        ld d,a                  ; ring without ink
        ld a,e
        and c
        xor d
        ld c,a                  ; light part inside
        ld h,TTAB >> 8
        LOOK 0
        LOOK 1
        LOOK 2
        LOOK 3
        pop hl
        inc l
        ld e,ixh
        ld c,ixl
.nx:    ld a,c                  ; C = the next line, E = this one
        pop bc
        ld c,a
        ld a,l
        push de
        ld de,8
        and 15
        jr nz,.r
        ld de,8 + 512 - 128
.r:     add iy,de
        pop de
        dec b
        jp nz,.line
        ld a,(V_COL)
        inc a
        ld hl,V_W
        cp (hl)
        jp c,.col

; OUTB -> the next entry
h_keep: ld a,(V_NEXT)
        ld (V_ENT),a
        ld c,a
        inc a
        cp NMAX
        jr c,.n
        ld a,(V_FIRST)
.n:     ld (V_NEXT),a
        ld hl,V_HI
        ld a,c
        cp (hl)
        jr c,.h
        inc (hl)
.h:     ld hl,V_HAS             ; no slot holds what this entry was
        ld b,8
.i:     ld a,(hl)
        cp c
        jr nz,.i1
        ld (hl),255
.i1:    inc hl
        djnz .i
        ld h,HASHT >> 8
        ld l,c
        ld a,(V_HASH)
        ld (hl),a
        nextreg HW_NR_MMU0 + 1,IDXPG
        ld a,c
        call h_entry
        ex de,hl
        ld hl,KEYB
        ld bc,KEYLEN
        ldir
        ld a,(V_P0)
        xor 0x80
        ld (de),a
        inc de
        ld a,(V_L0)
        xor 0x80
        ld (de),a
        inc de
        ld a,(V_W)
        inc a
        srl a
        ld (de),a
        inc de
        ld a,(V_H)
        add a,15
        srl a
        srl a
        srl a
        srl a
        ld (de),a
        ld a,(V_ENT)
        ld c,a
        srl a
        srl a
        add a,LIBPG
        nextreg HW_NR_MMU0 + 1,WORKPG
        nextreg HW_NR_MMU0 + 2,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        or SLOT2 >> 8
        ld d,a
        ld e,0
        ld hl,OUTB
        ld bc,0x800             ; not-address
        ldir
        nextreg HW_NR_MMU0 + 2,GAMEPG
        pop iy
        pop ix
        ld a,(V_ENT)
        ret

        ALIGN 16
COLS:                           ; RRRGGGBB: the ULA's own Spectrum colours
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG ROM_ORG
; the state page in, every register the hooks use kept
        MACRO H_IN
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        push ix
        push iy
        ENDM
        MACRO H_OUT delta
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

; interrupts are off from 0x9660 to the next HALT
e_wait: H_IN
        HLIB_SPEED_IN V_SPD
        call h_wait
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_WAIT
        ld bc,0                 ; as the game's loop ends
        ld a,b
        or c
        jp SITE_COPIER_ENTRY

e_copy: H_IN
        HLIB_SPEED_IN V_SPD
        call h_copy
        HLIB_SPEED_OUT_A V_SPD
neg_r:  ld a,D_COPY
        call hlib_r_set
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ld sp,SITE_LOCAL_COPY_LAST_FROM      ; the registers as the last turn of the game's copy leaves them
        pop hl
        pop de
        pop bc
        exx
        pop de
        pop bc
        ld hl,SITE_LOCAL_COPY_LAST_SCREEN
        pop af
        exx
        ld sp,SITE_LOCAL_COPY_LAST_STACK
        ld hl,-64
        add hl,sp
        ld sp,hl
        ld ix,0x0100            ; not-address: 1 -> 0, for the flags
        dec ixh
        jp SITE_LOCAL_COPY_DONE

; the rows of sky in a colour step: C = the colour byte, A = rows
        MACRO ROWS
        ld hl,SITE_LOCAL_WINDOW_COLOURS
        ld de,8
.r:     ex af,af'
        ld b,24
.c:     ld (hl),c
        inc hl
        djnz .c
        add hl,de
        ex af,af'
        dec a
        jr nz,.r
        ENDM
        MACRO TAIL_WAIT delta
        H_IN
        ld hl,TSTEP
        ld a,(V_SPD)
        call hlib_pace_wait
        HLIB_SPEED_OUT_A V_SPD
        H_OUT delta
        ENDM
e_step: H_IN
        HLIB_SPEED_IN V_SPD
        call h_step
        H_OUT D_IN
        ROWS
        TAIL_WAIT D_STEP
        jp SITE_LOCAL_STEP_REST
e_sky:  H_IN
        HLIB_SPEED_IN V_SPD
        call h_sky
        H_OUT D_IN
        ROWS
        TAIL_WAIT D_SKY
        jp SITE_LOCAL_SKY_REST

; the screen is wiped by one LDIR from its top, nearly two frames long: the sprites go when it is half-way through the middle
; third, where the figures stand. A, BC, DE, HL are set anew here
e_wipe: ld a,r
        ld b,a
        add a,D_WIPE
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a
        xor a
        out (0xFE),a
        ld hl,HW_SCREEN
        ld de,HW_SCREEN + 1
        ld bc,WIPED
        ld (hl),a
        ldir
.off:   nextreg 0x15,0
        ld bc,HW_SCREEN_SIZE - WIPED
        ldir
        jp SITE_LOCAL_WIPE_REST

; all colours black: BC, DE, HL are set anew there
e_black:
        nextreg 0x15,0
        push af
        ld a,r
        ld b,a
        add a,D_BLACK
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a
        pop af
        ld hl,HW_ATTR
        jp SITE_LOCAL_BLACK_REST
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x15,0          ; no sprite before the first picture
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; the sprites' clip window: the game's
        nextreg 0x19,56
        nextreg 0x19,247
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        nextreg HW_NR_MMU0,STATE        ; the colours, in case the game is not at its start
        ld a,255
        call h_pal
        nextreg HW_NR_MMU0,ROMPG
        ret
setup_end:

        SAVEBIN "samurai_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "samurai_page.bin",0,page_end
        SAVEBIN "samurai_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

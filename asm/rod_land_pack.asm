; Rod-Land: "Painted scenery" from the picture pack beside the patch (docs/formats/NXB.md, nxc.rod-land-painted-zx0@1; games/rod_land.md).
; Page PACKPG (bank 43's lower page), in every build with the paintings: the shared reader (lib/nxb_reader.asm) and this game's jobs. Only a
; build with the line on comes here, through 0xFFFD, this page at slot 7:
; - D = J_START, once, before the game runs: every part all scenes need is checked first (tables, kit, panel, colours, patterns, the bosses).
;   Only when all are good they take the place of the build's own pictures, the painted hooks that of the build's own in the alternate ROM's
;   page (before the start-up copies it), and the game's bytes they need are written. Otherwise nothing is changed and the build plays as it is;
; - D = J_SCENE, E = 0 to 34: the scene's picture into LA, lines 0 to 175, and its boss's pictures into BOSSPG. A picture that does not come
;   leaves the place black: platforms, figures and panel are there all the same.
; An entry is a count n, n lengths, n ZX0 streams of up to 8,192 bytes, a page each.

        DEVICE NOSLOT64K
        OPT --zxnext

        INCLUDE "rod_land_shared.asm"

        ORG 0xE000              ; not-address: where slot 7 stands
page:
NXB_MAXE  EQU 64
NXB_BUF   EQU PACKBUF
NXB_STACK EQU 0xFFF0            ; not-address: the reader's own stack, below its way in
        INCLUDE "lib/nxb_reader.asm"

MAXS    EQU 8                   ; not-address: streams an entry has at most
WIN4    EQU 0x8000              ; not-address: slots 4 and 5
WIN5    EQU 0xA000              ; not-address: slot 5 alone
WIN6    EQU 0xC000              ; not-address: where slot 6 stands
PARTS   EQU 13                  ; not-address: streams of a page's picture with its colours
j_lens: ds 2*PARTS
j_n:    db 0
j_at:   dw 0
j_to:   db 0
j_play: db 0                    ; 1: all is ready, in play: the time is kept

nxb_job:
        ld a,d
        inc a
        jp z,start
        dec d
        jp z,picture            ; J_PAGE
        push de
        ld c,e
        ld b,0
        ld hl,0
        ld a,LA
        call entry
        call c,black
        pop de
        ld hl,bosses
        ld b,4
.b:     ld a,(hl)
        inc hl
        cp e
        jr z,.boss
        djnz .b
        ret
.boss:  ld c,e
        ld b,0
        ld hl,3
        ld a,BOSSPG
        call entry
        ret nc
        ld hl,V_LOST            ; PAINTPG is at slot 0
        inc (hl)
        ret
bosses: db 3,12,29,34           ; not-address: scenes

; a page's picture, E = its entry (kind 1): streams of up to 4,096 bytes, two a page, into LA; the thirteenth, its 512 bytes of colours, into
; PAGECOL. Before a page is shown for the first time its whole entry is checked, in pieces; then each stream is read alone. So the music goes on
; between them. One that is not good is the game's own page (V_PNO).
picture:
        ld a,(nxb_state)
        dec a
        jp nz,.not              ; no pack any more
        ld c,e
        ld b,0
        ld hl,1
        call nxb_find
        jp c,.not
        nextreg 0x56,NXB_BUF
        call check
        jp c,.not
        ld hl,0
        ld (nxb_roff),hl
        ld (nxb_roff+2),hl
        ld bc,2+2*PARTS
        ld (j_at),bc
        call .read
        jp c,.not
        ld a,(WIN6)
        ld (j_n),a
        sub PARTS-1             ; twelve, or thirteen with its colours
        cp 2
        jp nc,.not
        ld hl,WIN6+2
        ld de,j_lens
        ld bc,2*PARTS
        ldir
        ld a,(j_n)
        ld l,a
        ld h,0
        add hl,hl
        add hl,2
        ld (j_at),hl            ; its first stream
        ld ix,j_lens
        ld c,0
.s:     push bc
        ld a,(V_LEFT)           ; PAINTPG is at slot 0
        cp c
        jr z,.skip              ; the last lines: the panel stands there
        ld hl,(j_at)
        ld (nxb_roff),hl
        ld c,(ix+0)
        ld b,(ix+1)
        ld a,b
        or c
        jp z,.bad
        ld a,b
        cp 0x20                 ; not-address: a page's length, its high byte
        jp nc,.bad
        push ix
        call .read
        pop ix
        jp c,.bad
        call tick
        pop bc
        push bc
        ld a,c
        cp PARTS-1
        ld de,WIN4
        jr z,.col
        srl a
        jr nc,.even
        ld d,high (WIN4+0x1000) ; not-address: the page's second half
.even:  add a,LA
        nextreg 0x54,a
        jr .un
.col:   nextreg 0x54,PAGECOL
.un:    ld hl,WIN6
        push ix
        call dzx0
        pop ix
        call tick
.skip:  ld l,(ix+0)
        ld h,(ix+1)
        ld de,(j_at)
        add hl,de
        ld (j_at),hl
        inc ix
        inc ix
        pop bc
        inc c
        ld a,(j_n)
        cp c
        jr nz,.s
        ret
.bad:   pop bc
.not:   ld a,1
        ld (V_PNO),a
        ret
; BC bytes from nxb_roff to slot 6
.read:  ld ix,WIN6
        call nxb_range
        ret

; the entry found: its CRC-32, once a session, in pieces with the music between them (nxb_verify does it in one go). Carry: not good
check:  call nxb_passed
        ret nz
        ld de,(nxb_ent+4)
        ld bc,(nxb_ent+6)       ; its offset
        call nxb_seek
        ret c
        ld hl,(nxb_ent+10)
        ld a,h
        or l
        scf
        ret nz                  ; no page is that long
        call nxb_crc_init
        ld hl,(nxb_ent+8)       ; bytes left
.p:     ld bc,PIECE
        or a
        sbc hl,bc
        jr nc,.n
        add hl,bc
        ld b,h
        ld c,l
        ld hl,0
.n:     push hl
        push bc
        ld ix,WIN6
        call nxb_fread
        pop bc
        jr c,.lost
        ld hl,WIN6
        call nxb_crc_run
        call tick
        pop hl
        ld a,h
        or l
        jr nz,.p
        ld de,nxb_ent+12
        call nxb_crc_cmp
        jp nc,nxb_pass_it
        jp nxb_fail
.lost:  pop hl
        jp nxb_fail
PIECE   EQU 0x0800              ; not-address: a piece of the check, about half a frame with its reading

; no picture: LA black, lines 0 to 175
black:  ld hl,V_LOST
        inc (hl)
        ld b,6
        ld a,LA
.p:     nextreg 0x54,a
        push af
        push bc
        ld hl,WIN4
        ld (hl),0
        ld de,WIN4+1
        ld a,b
        ld bc,0x1FFF            ; not-address: a page less one
        dec a
        jr nz,.w
        ld bc,0x0FFF            ; not-address: its last sixteen lines are the panel's
.w:     ldir
        pop bc
        pop af
        inc a
        djnz .p
        ret

; entry: BC = number, HL = kind: its streams into the pages from A on. Carry: it is not there or not good
entry:  ld (j_to),a
        call nxb_find
        ret c
        ld de,5                 ; a count, a length, a stream of a byte
        call nxb_load
        ret c
        call tick
        nextreg 0x55,NXB_BUF
        ld a,(WIN5)
        ld (j_n),a
        dec a
        cp MAXS
        ccf
        ret c
        ld hl,WIN5+2
        ld de,j_lens
        ld bc,2*MAXS
        ldir
        ld a,(j_n)
        ld b,a
        add a,a
        add a,2
        ld l,a
        ld h,0
        ld (j_at),hl
        ld ix,j_lens
; the lengths: each 1 or more and within two pages, together the entry
.l:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        ld a,d
        cp 0x20                 ; not-address: a page's length, its high byte
        ccf
        ret c
        add hl,de
        ret c
        inc ix
        inc ix
        djnz .l
        ld de,(nxb_ent+8)
        or a
        sbc hl,de
        scf
        ret nz
        ld ix,j_lens
        ld a,(j_n)
        ld b,a
.s:     push bc
        ld a,(j_to)
        nextreg 0x54,a
        inc a
        ld (j_to),a
        ld hl,(j_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,NXB_BUF
        nextreg 0x55,a          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or high WIN5
        ld h,a
        ld de,WIN4
        call dzx0
        call tick
        ld hl,(j_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (j_at),hl
        inc ix
        inc ix
        pop bc
        djnz .s
        or a
        ret

; the time goes on: hlib_pace_tick in the alternate ROM, its state in the game's page at slot 4
tick:   ld a,(j_play)
        or a
        ret z
        nextreg 0x54,4          ; not-address: bank 2's lower page
        push ix
        call A_TICK
        call A_MUSIC
        pop ix
        ret

; ==== once, before the game runs =============================================================================================
start:  ld a,255                ; the game's screen stays black till the first page: its window from a column behind its last
        call .win
        call .check
        ld a,(j_play)
        or a
        ret nz                  ; all is ready
.win:   nextreg 0x1C,4
        nextreg 0x1A,a
        cpl
        nextreg 0x1A,a
        nextreg 0x1A,0
        nextreg 0x1A,191
        ld a,0
        ret
.check: ld hl,parts
.v:     ld a,(hl)
        inc a
        jr z,good
        push hl
        call .find
        call nc,nxb_verify
        pop hl
        jr c,.no
        inc hl
        inc hl
        inc hl
        jr .v
.no:    ld a,(nxb_state)
        dec a
        ret nz                  ; no pack, or refused, and closed at once
        ld a,2
        ld (nxb_state),a        ; nothing is read any more
        jp nxb_open.close
.find:  ld a,(hl)               ; kind, number, first page
        inc hl
        ld c,(hl)
        ld b,0
        ld l,a
        ld h,b
        jp nxb_find
parts:  db 3,3,0, 3,12,0, 3,29,0, 3,34,0, 2,1,PATPG, 2,2,PATPG+6, 2,0,0, 255

good:   ld bc,1
        ld hl,2
        ld a,PATPG
        call entry
        ret c
        ld bc,2
        ld hl,2
        ld a,PATPG+6
        call entry
        ret c
        ld bc,0
        ld hl,2
        ld a,KITPG
        call entry              ; kit, panel, colours, and the tables, which go to their own place
        ret c
        ld a,KITPG+3
        ld b,TABPG
        call copy
; the colours: Layer 2's and the sprites', each twice; the second ULA set has its ink see-through
        nextreg 0x54,COLPG
        ld hl,WIN4
        ld a,0x10               ; not-address: Layer 2, first; NEXTREG 0x43's bits 6-4
        call colours
        ld a,0x20               ; not-address: sprites, first
        call colours
        ld hl,WIN4+C_DIM
        ld a,0x50               ; not-address: Layer 2, second
        call colours
        ld a,0x60               ; not-address: sprites, second
        call colours
        nextreg 0x43,0x40       ; the ULA's second
        ld b,0
        xor a
.u:     nextreg 0x40,a
        nextreg 0x41,0
        inc a
        djnz .u
        nextreg 0x40,7
        nextreg 0x41,KEYCOL
        nextreg 0x40,15
        nextreg 0x41,KEYCOL
        nextreg 0x43,0x20
        nextreg 0x4A,0          ; where no layer has a dot: black
; Layer 2: 256 x 192, no scroll; the scene's picture stands in LA, off till the first scene
        nextreg 0x70,0
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x12,LA/2
        ld a,PANPG              ; the panel into both
        nextreg 0x54,a
        ld a,LA+5
        call good_pan
        ld a,LB+5
        call good_pan
        ld a,LM+5
        call good_pan
; the hooks, and the game's bytes that lead to them
        nextreg 0x54,ROMPG
        nextreg 0x55,ALTPAGE
        ld hl,WIN4
        ld de,WIN5+ROMAT
        ld bc,ROMLEN
        ldir
        ld hl,WIN4+ROMLEN       ; page, offset, n, bytes; 255
.p:     ld a,(hl)
        inc hl
        inc a
        jr z,.on
        dec a
        nextreg 0x55,a
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        or high WIN5
        ld d,a
        ld c,(hl)
        inc hl
        ld b,0
        ldir
        jr .p
.on:    nextreg 0x54,PAINTPG
        ld a,1
        ld (WIN4+V_ON),a
        ld (j_play),a
        ld a,255
        ld (WIN4+V_HAVE),a
        ret
good_pan:   nextreg 0x55,a
        ld hl,WIN4
        ld de,WIN5+0x1000       ; not-address: line 176
        ld bc,0x1000            ; not-address: sixteen lines
        ldir
        ret

; page A copied to page B
copy:   nextreg 0x54,a
        ld a,b
        nextreg 0x55,a
        ld hl,WIN4
        ld de,WIN5
        ld bc,0x2000            ; not-address: a page
        ldir
        ret
; 256 colours of two bytes at HL into the palette A
colours: nextreg 0x43,a
        nextreg 0x40,0
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        ret

        INCLUDE "lib/dzx0.inc"
page_end:
        ASSERT page_end <= 0xFF80       ; not-address: the reader's stack
        ORG 0xFFFD                      ; not-address: the way in
way:    jp nxb_run
        SAVEBIN "rodland_pack.bin",page,page_end-page
        SAVEBIN "rodland_way.bin",way,3

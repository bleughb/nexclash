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
j_lens: ds 2*MAXS
j_n:    db 0
j_at:   dw 0
j_to:   db 0
j_play: db 0                    ; 1: in play: the time is kept

nxb_job:
        ld a,d
        inc a
        jp z,start
        ld a,1
        ld (j_play),a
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
        pop ix
        ret

; ==== once, before the game runs =============================================================================================
start:  ld hl,parts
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
        call .pan
        ld a,LB+5
        call .pan
        ld a,LM+5
        call .pan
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
        ld a,255
        ld (WIN4+V_HAVE),a
        ret
.pan:   nextreg 0x55,a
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

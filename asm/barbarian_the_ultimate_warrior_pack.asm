; Barbarian: "Painted scenery" from the picture pack beside the patch (docs/formats/NXB.md, nxc.barbarian-painted-zx0@1).
; Page PACKPG: the shared reader (lib/nxb_reader.asm) and this game's one job. Only a build with the line on comes here, once, before the game
; runs, through 0xFFFD, with this page at slot 7:
;   the opening picture is read, unpacked and shown; behind it lettering, marks and serpents and the four scenes are read and unpacked into
;   pages of their own. Then the file is closed: nothing is read while the game runs.
; If anything is not there or does not pass its checks, there is no painting at all: Layer 2 is off, the flag F_PNT is 0 and the game shows its own
; pictures from its opening screen on.
; The build has that screen without its colours, so that it is not seen before the painted one; they are put back here in either case.

        DEVICE NOSLOT64K
        OPT --zxnext

        INCLUDE "barbarian_the_ultimate_warrior_shared.asm"

NCOL    EQU 219                 ; not-address: colours: 206 of the pictures, 13 of the text
O_LENS  EQU 2 * NCOL            ; not-address: kind 1, number 0, the opening picture: behind the colours six lengths, six streams
KEYCOL  EQU 0xE3                ; not-address: the colour that is see-through

        ORG 0xE000              ; not-address: slot 7
page:
NXB_MAXE  EQU 8
NXB_BUF   EQU PACKBUF
NXB_STACK EQU 0xFFF0            ; not-address: this page's end, below its way in
        INCLUDE "lib/nxb_reader.asm"

j_at:   dw 0
j_lens: ds 12
j_cells: ds HW_ATTR_SIZE        ; the opening screen's colours: the build writes them

nxb_job:
        ld bc,0
        ld hl,1
        ld de,O_LENS + 18
        call get
        jp c,.bad
        ld de,O_LENS
        ld bc,6 * 256 + LSHOW
        call streams
        jp c,.bad
        nextreg 0x55,NXB_BUF
        nextreg 0x43,0x10       ; Layer 2's first palette
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: slot 5
        ld b,NCOL
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x70,0          ; 256 x 192, 256 colours
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x14,KEYCOL
        nextreg 0x1C,0x01       ; its window: the whole screen
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x12,LSHOW / 2
        ld a,2
        call layer
        ld bc,0
        ld hl,2                 ; kind 2: lettering, marks, serpents: two lengths, two streams
        ld de,6
        call get
        jp c,.bad
        ld de,0
        ld bc,2 * 256 + PARTS
        call streams
        jp c,.bad
        ld bc,0                 ; kind 0: the scenes: six lengths, six streams each
.s:     push bc
        ld hl,0
        ld de,18
        call get
        pop bc
        jp c,.bad
        push bc
        ld a,c
        add a,a
        add a,c
        add a,a
        add a,SCENES
        ld c,a
        ld b,6
        ld de,0
        call streams
        pop bc
        jp c,.bad
        inc c
        ld a,c
        cp 4
        jr nz,.s
        jr .end
.bad:   xor a
        call layer
        xor a
        ld (F_PNT),a
.end:   ld hl,j_cells           ; the game's opening screen has its colours again: under the painted one, or to be seen
        ld de,HW_ATTR
        ld bc,HW_ATTR_SIZE
        ldir
        ld a,(nxb_state)
        dec a
        ret nz                  ; no pack, or refused, and closed at once
        ld a,2
        ld (nxb_state),a        ; nothing is read any more
        jp nxb_open.close

; entry BC of kind HL, DE its least length, into the buffer. Carry: not there, or not good
get:    push de
        call nxb_find
        pop de
        ret c
        jp nxb_load

; Layer 2: A = 2 on, 0 off. (NR 0x69 would do it too, but its other bits are the ULA's)
layer:  ld bc,HW_PORT_LAYER2
        out (c),a
        ret

; the entry has B lengths at DE, then that many streams up to its end: each unpacked into a page, from page C on. Carry: not so
streams: ld a,c
        ld (.page + 1),a
        nextreg 0x55,NXB_BUF
        push bc
        ld hl,0xA000            ; not-address: slot 5
        add hl,de
        push de
        ld de,j_lens
        ld c,b
        ld b,0
        sla c
        ldir
        pop hl
        pop bc
        ld a,b
        add a,a
        add hl,a                ; the first stream
        ld (j_at),hl
        ld ix,j_lens
; their lengths first: none 0, none beyond the entry's end, the last one ends there
        push bc
.len:   ld e,(ix + 0)
        ld d,(ix + 1)
        inc ix
        inc ix
        ld a,d
        or e
        jr z,.no
        ld a,d
        cp 0x20                 ; not-address: a stream is never longer than what it holds
        jr nc,.no
        add hl,de
        jr c,.no
        djnz .len
        ld de,(nxb_ent + 8)
        or a
        sbc hl,de
        jr nz,.no
        pop bc
        ld ix,j_lens
.s:     push bc
.page:  ld a,0                  ; written above
        nextreg 0x54,a
        inc a
        ld (.page + 1),a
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
        or 0xA0
        ld h,a
        ld de,0x8000            ; not-address: slot 4
        call dzx0
        ld a,d                  ; a page, no more and no less
        xor 0xA0                ; not-address: the end of slot 4
        or e
        jr nz,.no
        ld hl,(j_at)
        ld e,(ix + 0)
        ld d,(ix + 1)
        add hl,de
        ld (j_at),hl
        inc ix
        inc ix
        pop bc
        djnz .s
        or a
        ret
.no:    pop bc
        scf
        ret
        INCLUDE "lib/dzx0.inc"
page_end:
        ASSERT page_end <= 0xFF80       ; not-address: the reader's stack, 112 bytes
        SAVEBIN "bar_pack.bin",0xE000,page_end-0xE000   ; not-address: slot 7
        ORG PACKRUN
way:    jp nxb_run
        SAVEBIN "bar_way.bin",way,3

; Bomb Jack: "Painted scenery" from the picture pack beside the patch (docs/formats/NXB.md, nxc.bomb-jack-painted-zx0@1; games/bomb_jack.md).
; Page 26 (bank 13's lower page), in every build: the shared reader (lib/nxb_reader.asm) and this game's jobs. Only a build with the line on
; comes here, through 0xFFFD, this page at slot 7 and the page PAINTPG at slot 0 (asm/bomb_jack_paint.asm):
; - D = 255, once, before the game runs: the opening picture is read and shown (asm/bomb_jack_paint.asm takes it away at the first clear), or, if it
;   does not come, the game's own gets its colours; then the whole pack is read and the file closed: letters, digits, plate, platforms and the panel; the
;   painted figures: their patterns, their colours, the hooks' table of blocks in the alternate ROM's page, before the start-up copies that;
;   the nine pictures, as they are packed, into the pages STORE;
; - D = 0, E = 0 to 4: a place, unpacked unless its six pages still hold it, onto Layer 2 beside the panel, with its colours;
; - D = 1, E = 0 to 3: a page: menu, high scores, name entry, bonus: the same.
; What is not there or does not pass its checks is not shown: without the first entry there is no painting at all, without the figures the
; build's own stay, for a bad place or page the window is see-through and the game's own picture shows in the painted panel.

        DEVICE NOSLOT64K
        OPT --zxnext

        INCLUDE "bomb_jack_shared.asm"

ALTPAGE EQU 24                  ; the alternate ROM's 0x2000 to 0x3FFF, until the start-up has copied it
BLOCKS  EQU 0x3A61-0x2000       ; bomb_jack_hooks.asm: blocks, 98 of 4 bytes; tiles, 15, follow. The build checks both places
TILEPAL EQU 0x3978-0x2000       ; not-address: and the palette offset of the platforms' sprites there
TILESET EQU 10                  ; not-address: the pack's: for a window without its picture
NBLOCK  EQU 98*4+15             ; not-address
; ---- a picture (kind 0: a place; kind 1: a page) ----
C_LENS  EQU 2*(NPLACE+4)        ; not-address: behind its colours and the platforms' four: six lengths
C_DATA  EQU C_LENS+12           ; not-address: six streams: Layer 2, 256 x 192; the panel's columns are empty
; ---- the opening picture (kind 4, number 0) ----
O_LENS  EQU 512                 ; not-address: behind its 256 colours: six lengths
O_DATA  EQU O_LENS+12           ; not-address: six streams: 256 x 192
CELLS   EQU 0x5800              ; not-address: the screen's colour cells, 768
; ---- the parts (kind 2, number 0) ----
P_LENS  EQU 2*(NFIX+NPANELS)    ; not-address: behind the fixed colours and the panel's: ten lengths
P_DATA  EQU P_LENS+20           ; not-address: ten streams: Layer 2 with the panel, the four pages PARTS
; ---- the figures (kind 3, number 0) ----
F_TABLE EQU 512                 ; not-address: behind the sprites' 256 colours: blocks and tiles, then the labels' 16 bytes
F_LENS  EQU F_TABLE+NBLOCK+16   ; not-address: two lengths
FPAGE   EQU 6                   ; not-address: they are unpacked into the buffer's last two pages
F_DATA  EQU F_LENS+4            ; not-address: two streams: the patterns

        ORG 0xE000      ; not-address: slot 7
page:
NXB_MAXE  EQU 16
NXB_BUF   EQU PACKBUF
NXB_STACK EQU 0xFFF0    ; not-address
        INCLUDE "lib/nxb_reader.asm"

j_have: db 255                  ; the picture that lies unpacked in LPLACE
j_ok:   ds NPICS                ; 1: the picture is in its two pages of STORE
j_from: db 0                    ; the first page of the entry unpack reads
j_at:   dw 0
j_lens: ds 20
j_cols: ds C_LENS               ; the colours of the picture in LPLACE

nxb_job:
        ld a,d
        inc a
        jp z,start_all
        ld a,d
        or a
        ld a,e
        jr z,.n
        add a,NPLACES
.n:     ld e,a                  ; 0 to 8
        ld hl,j_have
        cp (hl)
        jr z,show
        ld (hl),255
        push de
        call picture
        pop de
        jr c,bare
        ld a,e
        ld (j_have),a

; ==== the picture onto Layer 2, columns 0 to 207; the window is black till its colours come ======================================
show:   push de
        ld b,6
        ld a,LPLACE
        ld c,LSHOW
.p:     nextreg 0x54,a
        push af
        ld a,c
        nextreg 0x55,a
        push bc
        ld hl,0x8000            ; not-address: slot 4
        ld a,32
.l:     ld d,h
        set 5,d                 ; slot 5
        res 6,d
        ld e,0
        ld l,e
        ld bc,208               ; not-address: the window's width
        ldir
        inc h
        dec a
        jr nz,.l
        pop bc
        inc c
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2's first palette
        nextreg 0x40,0
        ld hl,j_cols
        ld b,NPLACE
        call pairs
        push hl
        ld hl,V_FIX
        ld b,NFIX
        call pairs
        pop hl
        nextreg 0x40,NTILE
        ld b,4
        call pairs
        pop de
        ld a,e
        sub NPLACES
        jr nc,.page
        nextreg 0x15,0x01       ; bombs show under PLAYER n START!, as in the original: its letters stand in front of them
        ld a,-1
.page:  add a,2                 ; 1: a place; 2 and on: a page
        ld (V_WIN),a
        xor a
        ld (V_MUTE),a
        ld (V_SAVED),a
; Layer 2 on. (NR 0x69 would do it too, but its other bits are the ULA's)
on:     ld bc,0x123B            ; not-address: Layer 2's port
        ld a,2
        out (c),a
        ret

; no picture: the window see-through
bare:   ld a,CLEAR
        call fill
        xor a
        ld (V_WIN),a
        ld (V_SAVED),a
        jr on

; the window full of the colour A
fill:   ld (.c+1),a
        ld b,6
        ld a,LSHOW
.p:     nextreg 0x54,a
        inc a
        push af
        push bc
        ld h,0x80               ; not-address: slot 4
        ld a,32
.l:     ld l,0
.c:     ld (hl),0               ; written above
        ld d,h
        ld e,1
        ld bc,207               ; not-address: the window's width - 1
        ldir
        inc h
        dec a
        jr nz,.l
        pop bc
        pop af
        djnz .p
        ret

; picture: number A of the nine from STORE into LPLACE, its colours and lengths into j_cols, j_lens. Carry: it is not there
picture:
        ld hl,j_ok
        add hl,a
        ld e,a
        ld a,(hl)
        dec a
        scf
        ret nz
        ld a,e
        add a,a
        add a,STORE
        ld (j_from),a
        nextreg 0x55,a
        ld hl,0xA000            ; not-address: slot 5
        ld de,j_cols
        ld bc,C_LENS
        ldir
        ld de,j_lens
        ld bc,12
        ldir
        ld hl,C_DATA
        ld ix,j_lens
        ld a,LPLACE
        ld b,6
; unpack: B streams from HL within the entry, their lengths at IX, into the pages A, A + 1, ... Carry: one is not a page long
unpack: ld (j_at),hl
.s:     push bc
        push af
        nextreg 0x54,a
        ld hl,(j_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,(j_from)
        add a,c
        nextreg 0x55,a          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000            ; not-address: slot 4
        call dzx0
        ld a,d
        xor 0xA0                ; not-address: the end of slot 4
        or e
        jr nz,.bad
        ld hl,(j_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (j_at),hl
        inc ix
        inc ix
        pop af
        inc a
        pop bc
        djnz .s
        or a
        ret
.bad:   pop af
        pop bc
        scf
        ret

; lengths: B streams from HL within the entry, their lengths at IX: each 1 or more and within two pages, together the entry
lengths: ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        push hl
        ld a,h
        and 0x1F
        ld h,a
        add hl,de
        jr c,.no
        push bc
        ld bc,0x4001            ; not-address: two pages and one
        or a
        sbc hl,bc
        pop bc
        jr nc,.no
        pop hl
        add hl,de
        ret c
        inc ix
        inc ix
        djnz lengths
        ld de,(nxb_ent+8)
        or a
        sbc hl,de
        ret z
        scf
        ret
.no:    pop hl
        scf
        ret

; pairs: B colours of two bytes from HL into the palette that is chosen
pairs:  ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz pairs
        ret

; ==== once, before the game runs =============================================================================================
start_all:
        ld a,NXB_BUF
        ld (j_from),a
        xor a
        ld (V_OPEN),a
        call opening
        ld hl,A_CELLS           ; its colours back: under the painted one, or to be seen
        ld de,CELLS
        ld bc,768               ; not-address: the cells of a screen
        ldir
        call start
        ld a,(nxb_state)
        dec a
        ret nz                  ; no pack, or refused, and closed at once
        ld a,2
        ld (nxb_state),a        ; nothing is read any more
        jp nxb_open.close

; the opening picture. While it is on show nothing below touches LPLACE, Layer 2's second palette or, in NR 0x43, the bit that shows it
opening: ld bc,0
        ld hl,4
        call nxb_find
        ret c
        ld de,O_DATA+6
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+O_LENS     ; not-address: slot 5
        ld de,j_lens
        ld bc,12
        ldir
        ld hl,O_DATA
        ld ix,j_lens
        ld b,6
        call lengths
        ret c
        ld hl,O_DATA
        ld ix,j_lens
        ld a,LPLACE
        ld b,6
        call unpack
        ret c
        nextreg 0x55,NXB_BUF
        nextreg 0x43,0x54       ; Layer 2's second palette is written, and shown
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: slot 5
        ld b,0
        call pairs
        call regs
        nextreg 0x12,LPLACE/2
        ld a,1
        ld (V_OPEN),a
        jp on

regs:   nextreg 0x70,0          ; 256 x 192, 256 colours
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x14,KEYCOL
        nextreg 0x1C,0x01       ; its clip window: the whole screen
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        ret

start:  xor a
        ld (V_ON),a
        ld (V_WIN),a
        ld (V_LAB),a
        ld (V_SAVED),a
        ld bc,0
        ld hl,2
        call nxb_find
        ret c
        ld de,P_DATA+10
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+P_LENS     ; not-address: slot 5
        ld de,j_lens
        ld bc,20
        ldir
        ld hl,P_DATA
        ld ix,j_lens
        ld b,10
        call lengths
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000            ; not-address: slot 5
        ld de,V_FIX
        ld bc,2*NFIX
        ldir
        nextreg 0x43,0x14
        nextreg 0x40,NPANEL
        ld b,NPANELS
        call pairs
        nextreg 0x40,CLEAR
        nextreg 0x44,KEYCOL
        nextreg 0x44,1
        ld hl,P_DATA
        ld ix,j_lens
        ld a,LSHOW
        ld b,6
        call unpack
        ret c
        ld hl,(j_at)
        ld a,PARTS
        ld b,4
        call unpack
        ret c
        xor a                   ; behind the panel the window: a colour the first clear makes black
        call fill
        ld a,(V_OPEN)
        or a
        jr nz,.open
        call regs
        nextreg 0x12,LSHOW/2
.open:  ld a,1
        ld (V_ON),a

; the nine pictures
        ld de,0
.pic:   push de
        call store
        pop de
        jr c,.none
        ld hl,j_ok
        add hl,de
        ld (hl),1
.none:  inc e
        ld a,e
        cp NPICS
        jr nz,.pic
; the figures; the last pages of the buffer are free then
        ld bc,0
        ld hl,3
        call nxb_find
        ret c
        ld a,(nxb_ent+9)
        cp FPAGE*32             ; not-address: a page's length, its high byte
        ccf
        ret c
        ld de,F_DATA+2
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+F_LENS     ; not-address: slot 5
        ld de,j_lens
        ld bc,4
        ldir
        ld hl,F_DATA
        ld ix,j_lens
        ld b,2
        call lengths
        ret c
        ld hl,F_DATA
        ld ix,j_lens
        ld a,NXB_BUF+FPAGE
        ld b,2
        call unpack
        ret c
        nextreg 0x55,NXB_BUF
        nextreg 0x43,0x24       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,0xA000            ; not-address: slot 5
        ld b,0
        call pairs
        nextreg 0x54,ALTPAGE
        ld de,0x8000+BLOCKS     ; not-address: slot 4
        ld bc,NBLOCK
        ldir
        ld a,TILESET*16
        ld (0x8000+TILEPAL),a   ; not-address: slot 4
        ld de,V_LABS
        ld bc,16
        ldir
        ld bc,0x303B
        xor a
        out (c),a
        ld a,NXB_BUF+FPAGE
        call send
        ld a,NXB_BUF+FPAGE+1
        call send
        ld a,1
        ld (V_LAB),a
        ret
; store: picture E, checked, into its two pages. Carry: it is not there or not good
store:  ld a,e
        add a,a
        add a,STORE
        ld (.to+1),a
        ld a,e
        ld hl,0
        sub NPLACES
        jr c,.place
        inc l
        jr .find
.place: ld a,e
.find:  ld c,a
        ld b,0
        call nxb_find
        ret c
        ld a,(nxb_ent+9)
        cp 0x40
        ccf
        ret c                   ; two pages at most
        ld de,C_DATA+6
        call nxb_load
        ret c
        nextreg 0x55,NXB_BUF
        ld hl,0xA000+C_LENS     ; not-address: slot 5
        ld de,j_lens
        ld bc,12
        ldir
        ld hl,C_DATA
        ld ix,j_lens
        ld b,6
        call lengths
        ret c
.to:    ld a,0                  ; not-address: its first page, written above
        nextreg 0x54,a
        call .copy
        inc a
        nextreg 0x54,a
        nextreg 0x55,NXB_BUF+1
.copy:  ld hl,0xA000            ; not-address: slot 5
        ld de,0x8000            ; not-address: slot 4
        ld bc,0x2000            ; not-address: a page
        ldir
        or a
        ret

send:   nextreg 0x54,a
        ld hl,0x8000            ; not-address: slot 4
        ld a,32
        ld bc,0x005B
.u:     otir
        dec a
        jr nz,.u
        ret

        INCLUDE "lib/dzx0.inc"
page_end:
        ASSERT page_end <= 0xFF80       ; not-address: the reader's stack
        ORG 0xFFFD                      ; not-address: the way in
        jp nxb_run
        SAVEBIN "bj_pack.bin",page,page_end-page
        SAVEBIN "bj_way.bin",0xFFFD,3   ; not-address

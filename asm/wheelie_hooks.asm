; Wheelie (Microsphere, 1983, 48K): the hooks. Facts: games/wheelie.md; the game's places: docs/sites/wheelie.json (SITE_...).
; The game draws every figure with ONE cell-list walker (plotter.entry): a cell is saved in a list, drawn over and coloured; the
; next figure's cells look at the colours and dots found there (bike hit: colour 7), and the game's chances are taken from bytes
; the list lies in. So the walker runs on unchanged, but on a copy of the cells in our page, at slot 4 while it runs:
;   h_walk   brings the cells the picture covers from the screen into the copy (unless a figure of this pass drew there), lays the
;            picture's sprites down in a buffer, then lets the walker run; h_post gives the list the screen's own addresses.
;   h_erase  empties the list; the screen never held a figure, so nothing is put back.
;   h_com    the pass has drawn: all sprites change at once, the ones left over go. h_out / h_clr: every sprite off.
; Bike pictures (up to 8 patterns) go to the one of two places in sprite memory that is not on show; all others stay there always.
; Interrupts are never touched: slot 4 holds nothing the ROM's interrupt reads. R is not used by the game.

        DEVICE ZXSPECTRUMNEXT

ROM_ORG EQU 0x386E              ; not-address: free (0xFF) bytes of the 48K ROM, in the alt ROM image
SPAGE   EQU 25                  ; not-address: Next page of the copy, the tables and the variables
LIB     EQU 26                  ; not-address: first Next page of the patterns
GAMEP   EQU 4                   ; not-address: the game's own page of slot 4
SSLOT   EQU 0x54                ; not-address: NextReg of MMU slot 4
SL      EQU 4*0x2000            ; not-address: slot 4's first byte; the copy: pixels 0x8000-0x8FFF, colours 0x9800-0x99FF
SHIFT   EQU 0x40                ; not-address: the copy's distance from the screen, high byte
PTRS    EQU SL+0x1000           ; not-address: 256 words: a picture's sprites (0: none), then the lists they point to
STAMP   EQU SL+0x1A00           ; not-address: 512: the pass that brought the cell into the copy
ATB     EQU SL+0x1C00           ; not-address: 48 x 5: the sprites laid down by this pass
V_PASS  EQU SL+0x1D00           ; not-address: number of the pass, 1-255
V_NEXT  EQU SL+0x1D01           ; not-address: sprites laid down
V_PREV  EQU SL+0x1D02           ; not-address: sprites on show
V_CNT   EQU SL+0x1D03           ; not-address: the list's count before the walker
V_A     EQU SL+0x1D04           ; not-address: the picture asked for
V_SHOW  EQU SL+0x1D05           ; not-address: which bike place is on show (0, 1)
V_BUF   EQU SL+0x1D06           ; not-address: which one this pass uses
V_PICS  EQU SL+0x1D07           ; not-address: 2: the picture in each place (0: none; no bike picture is 0)
V_DE    EQU SL+0x1D09           ; not-address: row and column of the figure
V_X     EQU SL+0x1D0B           ; not-address: sprite x of the figure
V_Y     EQU SL+0x1D0D           ; not-address: sprite y of the figure
V_PAL   EQU SL+0x1D0F           ; not-address: palette row x 16
V_PAT   EQU SL+0x1D10           ; not-address: the pattern in work
V_MISS  EQU SL+0x1D11           ; not-address: figures with no picture or no room (a count)
MAXSPR  EQU 48                  ; not-address: room in ATB
PLACE0  EQU 112                 ; not-address: the two bike places in sprite memory, 8 patterns each
ENTRY   EQU 7                   ; not-address: bytes of a list entry: four lines, colour, address
CNT     EQU SITE_PLOTTER_ENTRY+8                ; operand of the walker's LD A,(count)
PEND    EQU SITE_PLOTTER_ENTRY+4                ; operand of the walker's LD HL,(end)

        ORG ROM_ORG
; ENTER: AF, BC, DE, HL and the caller's speed on the stack, 28 MHz, our page at slot 4. LEAVE undoes it, the speed last.
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)                ; bits 1:0: the caller's programmed speed
        nextreg 7,3
        and 3
        push af
        nextreg SSLOT,SPAGE
        ENDM
        MACRO LEAVE
        pop af
        nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; ---- plotter.entry: A picture, C colour, D row, E column. The game's return address is under what we push.
h_walk: ENTER
        ld (V_DE),de
        ld hl,9                 ; not-address: the A pushed first
        add hl,sp
        ld a,(hl)
        ld (V_A),a
        call count
        ld (V_CNT),a
        or a
        jr nz,h_wa_go
        ld (V_NEXT),a           ; an empty list: a new pass
        ld a,(V_SHOW)
        ld (V_BUF),a
        ld hl,V_PASS
        inc (hl)
        jr nz,h_wa_go
        inc (hl)                ; 256 passes: the old stamps mean nothing any more
        ld hl,STAMP
        ld de,STAMP+1
        ld bc,511               ; not-address: a byte a cell
        ld (hl),0
        ldir
h_wa_go: call bring
        call lay
neg_walk_speed:
        LEAVE                   ; our page stays at slot 4 for the walker
        push hl
        ld hl,h_post
        ex (sp),hl
        ld b,a                  ; the displaced instructions
        ld a,c
        exx
        jp SITE_PLOTTER_ENTRY+3

; the walker has drawn: the new entries get the screen's addresses, and so do the registers that still hold one
h_post: ENTER
        call count
        ld hl,V_CNT
        sub (hl)
        jr z,h_po_none
        ld b,a
        ld hl,(PEND)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,1-ENTRY
h_po_e: dec hl
        ld a,(hl)
neg_list:
        sub SHIFT
        ld (hl),a
        add hl,de
        djnz h_po_e
        exx
        ld a,d
        and 0xE0
        cp SL>>8
        ld a,d
        jr nz,h_po_hit          ; the hit test used DE for itself
        sub SHIFT
h_po_hit:
        ld d,a
        exx
        ld hl,3                 ; not-address: the H pushed
        add hl,sp
        ld a,(hl)
        and 0xE0
        cp SL>>8
        jr nz,h_po_none
        ld a,(hl)
        sub SHIFT
        ld (hl),a
h_po_none: nextreg SSLOT,GAMEP
        LEAVE
        ret

; A = the list's count
count:  ld hl,(CNT)
        ld a,(hl)
        ret

; the cells of picture V_A, drawn from V_DE, into the copy
bring:  ld de,(V_DE)
        ld a,(V_A)
        ld l,a
        ld h,0
        add hl,hl
        ld bc,SITE_LOCAL_PICTURE_TABLE
        add hl,bc
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
brin_run: ld a,(hl)
        add a,e
        ld e,a
        inc hl
        ld a,(hl)
        add a,d
        ld d,a
        inc hl
brin_cell: call cell
        ld a,(V_A)
        and 0x20                ; four lines higher: the cell above too
        jr z,brin_full
        dec d
        call cell
        inc d
brin_full: ld bc,8
        add hl,bc
        ld a,(hl)
        inc a
        jr z,brin_end
        inc d
        jr brin_cell
brin_end: inc hl
        ld a,(hl)
        cp 0x80
        jr nz,brin_run
        ret
; row D, column E: its colour and its lines 0, 2, 4, 6 (all the walker saves), once a pass
cell:   ld a,d
        cp 16
        ret nc
        ld a,e
        cp 32
        ret nc
        push hl
        ld a,d
        rrca
        rrca
        rrca
        ld l,a
        and 1
        add a,STAMP>>8
        ld h,a
        ld a,l
        and 0xE0
        or e
        ld l,a
        ld a,(V_PASS)
neg_stamp:
        cp (hl)
        jr z,cell_had
        ld (hl),a
        push de
        ld a,h
        sub (STAMP-SL-HW_SCREEN_SIZE)>>8
        ld d,a                  ; colour in the copy
        sub SHIFT
        ld h,a
        ld e,l
        ld a,(hl)
        ld (de),a
        pop bc                  ; B the row, C the column
        push bc
        ld a,b
        and 8
        add a,0x40              ; the screen's thirds
        ld h,a
        add a,SHIFT
        ld d,a
        ld b,4
cell_l: ld a,(hl)
        ld (de),a
        inc h
        inc h
        inc d
        inc d
        djnz cell_l
        pop de
cell_had: pop hl
        ret

; the sprites of picture V_A at V_DE into the buffer; a bike picture into sprite memory where it is not there yet
lay:    ld a,(V_A)
        ld l,a
        ld h,0
        add hl,hl
        ld bc,PTRS
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jp z,miss
        ld a,(V_NEXT)
        cp MAXSPR-8
        jp nc,miss
        ld de,(V_DE)
        push hl
        ld a,e
        call times8
        ld (V_X),hl
        ld a,d
        call times8
        ld a,(V_A)
        and 0x20
        jr z,lay_full
neg_half:
        ld de,-4                ; not-address: lines
        add hl,de
lay_full: ld (V_Y),hl
        pop hl
        ld b,(hl)               ; sprites
        inc hl
        ld a,(hl)
        ld (V_PAL),a
        inc hl
        ld e,(hl)               ; page, 0: always in sprite memory
        inc hl
        ld a,(hl)               ; its pattern there, or the first one in the page
        inc hl
        ld (V_PAT),a
        ld a,e
        or a
        call nz,bike
        ld a,(V_NEXT)
        ld e,a
        add a,b
        ld (V_NEXT),a
        ld d,5
        mul d,e
        push ix
        ld ix,ATB
        add ix,de
lay_s:  ld a,(hl)               ; dx
        inc hl
        push hl
        ld hl,(V_X)
        call plus
        ld (ix+0),l
        ld a,h
        cp 2                    ; not-address: 9 bits; beyond: off the picture
        jr c,lay_in
        inc a
        jr z,lay_in                ; just left of it
        ld (ix+3),0
        ld (ix+4),0
        pop hl
        inc hl
        jr lay_next
lay_in: ld a,h
        and 1
        ld h,a
        ld a,(V_PAL)
        or h
        ld (ix+2),a
        pop hl
        ld a,(hl)               ; dy
        inc hl
        push hl
        ld hl,(V_Y)
        call plus
        ld (ix+1),l
        ld a,h
        or a
        pop hl
        ld a,0
        jr nz,lay_st               ; above or below the picture
        ld a,(V_PAT)
        srl a
neg_show:
        or 0xC0                 ; shown, fifth byte
lay_st: ld (ix+3),a
        ld a,(V_PAT)
        and 1
        rrca
        rrca
        or 0x80                 ; 16 colours, pattern bit 0 at bit 6
        ld (ix+4),a
lay_next: ld a,(V_PAT)
        inc a
        ld (V_PAT),a
        ld de,5
        add ix,de
        djnz lay_s
        pop ix
        ret

miss:   ld hl,V_MISS
        inc (hl)
        ret
; HL = 8 x A + 32, A signed: character cell -> sprite coordinate
times8: ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ret
; HL = HL + A, A signed
plus:   ld e,a
        add a,a
        sbc a,a
        ld d,a
        add hl,de
        ret

; a bike picture: E page, V_PAT its first pattern there, B patterns -> V_PAT, V_BUF
bike:   push hl
        ld a,(V_A)
        and 0xDF
        ld c,a
        ld a,(V_SHOW)
        ld d,a
        call holds
neg_holds:
        jr z,bike_use
        ld a,d
        xor 1
        ld d,a
        call holds
        jr z,bike_use
        ld (hl),c               ; not in either place: into the one not on show
        push bc
        push de
        ld a,(V_PAT)            ; its place in the page: 128 bytes each
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,SL>>8
        ld h,a
        ld a,d
        add a,a
        add a,a
        add a,PLACE0/2          ; 256 bytes a slot number
        ld d,b
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        nextreg SSLOT,a
        ld c,0x5B               ; not-address: the pattern port
bike_p: ld b,128
        otir
        dec d
        jr nz,bike_p
        nextreg SSLOT,SPAGE
        pop de
        pop bc
bike_use: ld a,d
        ld (V_BUF),a
        add a,a
        add a,a
        add a,a
        add a,PLACE0
        ld (V_PAT),a
        pop hl
        ret
; HL -> the picture in bike place A; Z: it is C
holds:  ld hl,V_PICS
        add a,l
        ld l,a
        ld a,(hl)
        cp c
        ret

; ---- local.erase.entry: the list is emptied, with the registers as the original leaves them
h_erase:
        push hl
        ld hl,(CNT)
        ld a,(hl)
        and a
        jr z,h_er_no
        inc sp                  ; the HL kept is not wanted
        inc sp
        ld (hl),0
        ld d,a
        ld e,ENTRY
        mul d,e
        ld hl,(PEND)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        sbc hl,de               ; carry clear since AND A
        ex de,hl
        ld hl,(PEND)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,5                 ; not-address: the first entry's address
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        sub 0x11
        and 0xF8
        ld h,a
        ex de,hl
        ld bc,0
        xor a
        ret
h_er_no:
        pop hl
        ret

; ---- the places where a pass draws: the game's own routine, then all sprites change at once
h_all:  push hl
        ld hl,h_com
        ex (sp),hl
        jp SITE_LOCAL_DRAW_ALL
h_bike: push hl
        ld hl,h_com
        ex (sp),hl
        jp SITE_LOCAL_DRAW_BIKE
h_others:
        push hl
        ld hl,h_com
        ex (sp),hl
        jp SITE_LOCAL_DRAW_OTHERS
h_met:  push hl
        ld hl,h_com
        ex (sp),hl
        jp SITE_LOCAL_GHOST_FAR
h_com:  ENTER
        call count
        or a
        jr nz,h_co_some
        ld (V_NEXT),a           ; nothing was drawn
h_co_some: call commit
        nextreg SSLOT,GAMEP
neg_speed:
        LEAVE
        ret
; the figures leave the picture for a while: every sprite off, then the game's erase
h_out:  call off
        jp SITE_LOCAL_ERASE_ENTRY
; ---- screen.clear
h_clr:  call off
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+3
off:    ENTER
        xor a
        ld (V_NEXT),a
neg_off:
        call commit
        nextreg SSLOT,GAMEP
        LEAVE
        ret

commit: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_NEXT)
        ld e,a
        or a
        jr z,comm_hide
        ld b,a
        add a,a
        add a,a
        add a,b
        ld b,a
        ld c,0x57               ; not-address: the attribute port
        ld hl,ATB
neg_attr:
        otir
comm_hide: ld hl,V_PREV
        ld a,(hl)
        ld (hl),e
        sub e
        jr z,comm_done
        jr c,comm_done
        add a,a                 ; four bytes switch one off
        add a,a
        ld b,a
        ld c,0x57               ; not-address: the attribute port
        xor a
neg_hide:
comm_h: out (c),a
        djnz comm_h
comm_done: ld a,(V_BUF)
        ld (V_SHOW),a
        ret
rom_end:

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        nextreg 0x4B,0          ; entry 0 of each row: see-through
        ld hl,colours
        ld b,colours_end-colours
st_c:   ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz st_c
        nextreg 0x43,0
        nextreg 0x1C,0x02
        nextreg 0x19,0          ; sprites only in the play area: 256 x 128, as the walker cuts its cells
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x1C,0x02
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x57               ; not-address: NextReg of MMU slot 7
        out (c),a
        inc b
        in e,(c)
        ld a,LIB
        call st_p
        ld a,LIB+1
        call st_p
        ld a,e
        nextreg 0x57,a
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top, not over the border
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected, as every hook leaves it
        ret
st_p:   nextreg 0x57,a
        ld hl,7*0x2000          ; not-address: slot 7's first byte
        ld c,0x5B               ; not-address: the pattern port
        ld d,32                 ; not-address: 32 x 256 bytes
        ld b,0
st_o:   otir
        dec d
        jr nz,st_o
        ret
colours:
        ds 224                  ; not-address: seven rows of 16 colours, two bytes each; the build stores them
colours_end:
setup_end:

        SAVEBIN "wh_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "wh_setup.bin",setup,setup_end-setup

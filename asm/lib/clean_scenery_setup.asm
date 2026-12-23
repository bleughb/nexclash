; Shared hook library: start-up of the option "Clean scenery" (lib/clean_scenery.asm, lib/clean_scenery_ring.asm). Called once by
; the engine's setup: Layer 2 cleared, its two palettes, its registers; off. CS_L2 Layer 2's first page, CS_MMU and CS_WIN the slot
; it is written through (given back as found). PALETTES? -> 32 bytes (cleanscenery.palette(), palette(True)); PAGES? = 8K pages used (4 = 128 lines); LINES? on show.
        MACRO CS_SETUP PALETTES?, PAGES?, LINES?
        ld bc,0x243B
        ld a,CS_MMU
        out (c),a
        inc b
        in a,(c)
        push af                                 ; what the slot holds now
        ld a,CS_L2
.cs_c:  nextreg CS_MMU,a
        push af
        ld hl,CS_WIN
        ld de,CS_WIN + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop af
        inc a
        cp CS_L2 + PAGES?
        jr nz,.cs_c
        pop af
        nextreg CS_MMU,a
        nextreg 0x43,0x10                       ; Layer 2's first palette
        ld hl,PALETTES?
        ld b,16
        nextreg 0x40,0
.cs_p:  ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .cs_p
        nextreg 0x43,0x50                       ; and its second
        ld b,16
        nextreg 0x40,0
.cs_q:  ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .cs_q
        nextreg 0x43,0
        nextreg 0x12,CS_L2 / 2
        nextreg 0x70,0                          ; 256 x 192, 8 bits
        nextreg 0x71,0
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x1C,1                          ; Layer 2 clip index reset
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,LINES? - 1
        nextreg 0x69,0
        ENDM

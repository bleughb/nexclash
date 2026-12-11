; La Abadia del Crimen: the tape's loading picture held at start-up (Jon, 2026-12-09: "about 4 s or a key", for this game
; an exception to the 2026-11-22 no-hold rule). Included in the set-up, which CALLs hold first.
;
; From the set-up: interrupts off, 3.5 MHz, the stub bank at 0xC000-0xFFFF, the ROM at slots 0 and 1. The picture is the
; tape's SCREEN$ as it holds it (6,912 bytes at PIC_PAGE, the engine's: from the player's tape, or carried by the .nxc
; for the snapshot); HOLD_ON 0: no picture, Layer 2 black. It is drawn on Layer 2's own banks INTRO_BANK.. in the ULA's
; 16 colours (Layer 2's second palette), held HOLD frames or until a key pressed after every key was let go (the NXC
; menu's ENTER), and LEFT ON SHOW, opaque, over the game's first frames: the front end (abadia_front.asm) takes it over
; at the game's first update and sets the game's own Layer 2 when it ends. Slots 0 and 1 back to the ROM, 3.5 MHz.
; AF, BC, DE, HL lost.

INTRO_BANK EQU 25               ; 16K banks 25-27: the start's Layer 2 (above the build's own pages, which end at 24)
INTRO_PAGE EQU INTRO_BANK * 2
PIC_PAGE EQU 57                 ; the loading picture (the front end's bank 28, its upper page)
HOLD_DATA EQU 0xE000            ; the engine writes: picture present (1 byte), frames to hold (word), 0xFF (handle)
HOLD_ON EQU HOLD_DATA
HOLD_N  EQU HOLD_DATA + 1
HOLD_HANDLE EQU HOLD_DATA + 3   ; NEXLOAD writes the .nex's file handle here when the header asks (the pictures)

hold:   ld e,8                  ; the AY's three volumes to 0: the snapshot caught a sound mid-note, and the stub has
.v:     ld bc,0xFFFD            ; put its registers back; held for the picture and the front end it is a screech. The
        out (c),e               ; game sets them again with its next sound
        ld b,0xBF
        xor a
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.v
        nextreg 0x07,3          ; 28 MHz
        xor a
        out (0xFE),a            ; a black border
        nextreg 0x43,0x50       ; Layer 2's second palette written, auto-increment: the ULA's 16 colours
        nextreg 0x40,0
        ld hl,h_pal
        ld b,32
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0x04       ; and shown
        nextreg 0x12,INTRO_BANK
        nextreg 0x70,0          ; 256 x 192
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x1C,1          ; its clip window: all of it
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x50,PIC_PAGE   ; the picture at 0x0000
        ld e,0                  ; E = the line
.y:     ld a,e
        rlca
        rlca
        rlca
        and 7
        add a,INTRO_PAGE
        nextreg 0x51,a          ; its Layer 2 row at 0x2000 + (y mod 32) x 256
        ld a,e
        and 31
        add a,0x20
        ld d,a
        push de
        ld a,e                  ; HL = the line's first byte: (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        and 7
        ld h,a
        ld a,e
        and 0xC0
        rrca
        rrca
        rrca
        or h
        ld h,a
        ld a,e
        and 0x38
        rlca
        rlca
        ld l,a
        ld a,e                  ; BC = its attributes: 0x1800 + (y >> 3) x 32
        and 0xF8
        ld c,a
        ld b,0
        sla c
        rl b
        sla c
        rl b
        ld a,b
        add a,0x18
        ld b,a
        ld e,0                  ; DE = the Layer 2 pixel
.x:     push bc
        ld a,(HOLD_ON)
        or a
        ld a,(bc)               ; the attribute: ink 0-2, paper 3-5, bright 6
        jr nz,.a
        xor a                   ; no picture: black
.a:     ld b,a
        and 7
        ld c,a                  ; C = ink
        ld a,b
        rrca
        rrca
        rrca
        and 7                   ; A = paper
        bit 6,b
        jr z,.n8
        set 3,c                 ; bright: 8-15
        or 8
.n8:    ld b,a                  ; B = paper
        ld a,(HOLD_ON)
        or a
        ld a,(hl)               ; the 8 pixels
        jr nz,.q
        xor a
.q:     push hl
        ld h,8
.b:     rlca
        jr nc,.pp
        ld l,a
        ld a,c
        ld (de),a
        ld a,l
        jr .nx
.pp:    ld l,a
        ld a,b
        ld (de),a
        ld a,l
.nx:    inc e
        dec h
        jr nz,.b
        pop hl
        inc hl
        pop bc
        inc bc
        ld a,e
        or a
        jr nz,.x                ; 32 bytes: E back to 0
        pop de
        inc e
        ld a,e
        cp 192
        jr nz,.y
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ld bc,0x123B
        ld a,2
        out (c),a               ; Layer 2 on
        ld a,(HOLD_ON)
        or a
        jr z,.done              ; no picture: nothing to hold
        xor a
        ld (h_arm),a
        ld hl,(HOLD_N)
!neg_hold:
        call hwait
.done:  nextreg 0x07,0
        ret

; hwait: HL frames (the raster's line 192 come and gone, NR 0x1F), or a key pressed after every key was let go.
; AF, BC, HL lost.
hwait:  ld a,h
        or l
        ret z
        ld bc,0x243B
        ld a,0x1F
        out (c),a
        inc b
.a:     in a,(c)
        cp 192
        jr nz,.a
.b:     in a,(c)
        cp 192
        jr z,.b
        xor a
        in a,(0xFE)             ; every row
        cpl
        and 0x1F
        jr z,.none
        ld a,(h_arm)
        or a
        ret nz                  ; a new key: the hold ends
        jr .next
.none:  ld a,1
        ld (h_arm),a
.next:  dec hl
        jr hwait

; the ULA's 16 colours, 9-bit (0-7 normal, 8-15 bright; bright magenta (7,0,5), not 0xE3, Layer 2's transparent colour)
h_pal:  db 0x00,0, 0x02,1, 0xA0,0, 0xA2,1, 0x14,0, 0x16,1, 0xB4,0, 0xB6,1
        db 0x00,0, 0x03,1, 0xE0,0, 0xE2,1, 0x1C,0, 0x1F,1, 0xFC,0, 0xFF,1
h_arm:  db 0

; Automania (Mikro-Gen 1985; a 48K game snapshotted on a 128K machine) - the moving figures as hardware sprites over the game's own screen.
; Engine nexclash/automania.py, facts games/automania.md, sites docs/sites/automania.json (every game address below is a SITE_* name).
;
; The game XORs each 16 x 16 figure onto the screen with ONE plotter (graphic number in A, position in two variables); a second
; plot of the same graphic at the same place erases it. The plotter keeps writing the screen exactly as the game wrote it, so
; every pixel and attribute the game reads stays the original's. The hooks keep a table of the figures that are drawn right now
; (graphic, x, y -> sprite number = table index) and put a sprite over each one:
;   e_plot   (plotter entry)   a plot of a key that is in the table is an ERASE (the sprite stays until the plot is done: the
;            tail hides it); a plot of a new key is a DRAW: a table entry is taken, the graphic is turned into a 4 bit pattern
;            (uploaded to the pattern slot of that sprite) and the sprite is shown BEFORE the plot runs, so the figure's ink
;            is covered from the first byte the plot writes. Plots called from the four fixed-position scenery callers
;            (return address on the stack) are not touched: they stay on the ULA.
;   e_exit   (plotter tail)    the sprite of an erase plot is hidden after the XOR has removed the ink.
;   e_clear  (play area clear) every sprite hidden, the table emptied (the clear wipes the figures without an erase plot).
;   e_room   (room draw) the same wipe: the room is repainted from its cells and the figures of the room before are not erased.
; The hooks run at 28 MHz and give the caller's speed back. Interrupts are never touched (DI is the plotter's own first
; instruction). Code and tables in alt ROM image 1 (the game never runs ROM code), state in scratch.area.

        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs here)
LUT4      EQU 0x3000                            ; not-address: 256 x 4 bytes in the alt ROM image: a graphic byte as 4 pattern bytes
TCOL      EQU 0x3400                            ; not-address: 256 bytes in the alt ROM image: palette offset << 4 of each graphic
ST        EQU SITE_SCRATCH_AREA
V_ID      EQU ST                                ; the sprite number (table index) of the plot in flight
V_ACT     EQU ST + 1                            ; 0 nothing at the exit, 1 hide the sprite V_ID
V_G       EQU ST + 2                            ; the graphic number of the plot in flight
V_BAD     EQU ST + 3                            ; counts draws that found the table full (the verifier fails on it)
LIVE      EQU ST + 0x20                         ; NLIVE entries of 4 bytes: graphic, x, y, used
NLIVE     EQU 32                                ; not-address: sprites 0-31 are the figures

        ASSERT (LIVE & 255) + 4 * NLIVE <= 256

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG

; ---- plotter entry: DI / PUSH AF / PUSH HL are run last -----------------------------------------------------------------
e_plot: di
        ld (V_G),a
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,10                                ; not-address: stack offset of the caller's return address (4 pushes and the speed word)
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = return address
        ld hl,SITE_LOCAL_PLOT_STATIC1 + 3
        or a
        sbc hl,de
        jp z,.out
        ld hl,SITE_LOCAL_PLOT_STATIC2 + 3
        or a
        sbc hl,de
        jp z,.out
        ld hl,SITE_LOCAL_PLOT_STATIC3 + 3
        or a
        sbc hl,de
        jp z,.out
        ld hl,SITE_LOCAL_PLOT_STATIC4 + 3
        or a
        sbc hl,de
        jp z,.out
        ld a,(SITE_LOCAL_PLOT_POS)
        ld d,a                                  ; D = x
        ld a,(SITE_LOCAL_PLOT_POS + 1)
        ld e,a                                  ; E = y
        ld a,(V_G)
        ld c,a                                  ; C = graphic
        ld hl,LIVE
        ld b,NLIVE
.s:     ld a,(hl)
        inc hl
        cp c
        jr nz,.n3
        ld a,(hl)
        inc hl
        cp d
        jr nz,.n2
        ld a,(hl)
        inc hl
        cp e
        jr nz,.n1
        ld a,(hl)                               ; the used flag
        or a
        jp nz,.found
.n3:    inc hl                                  ; a mismatch at byte k leaves HL k+1 into the entry: 3, 2 or 1 steps to the next one
.n2:    inc hl
.n1:    inc hl
        djnz .s
; not in the table: a DRAW
        ld hl,LIVE + 3
        ld b,NLIVE
.f:     ld a,(hl)
        or a
        jr z,.got
        ld a,l
        add a,4
        ld l,a
        djnz .f
        jp .bad                                 ; table full: the figure stays on the ULA alone
.got:   ld a,l
        sub (LIVE & 255) + 3
        rrca
        rrca
        and 0x3F
        ld b,a                                  ; B = sprite number
        ld (V_ID),a
        ld (hl),1                               ; used
        dec hl
        ld (hl),e
        dec hl
        ld (hl),d
        dec hl
        ld (hl),c
; the pattern: 4 bit slot (id >> 1), half (id & 1)
        ld a,b
        and 1
        rrca
        ld l,a
        ld a,b
        srl a
        or l
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_G)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; graphic * 32
        ld de,SITE_GFX_TABLE
        add hl,de
        ld bc,0x205B                            ; not-address: B = 32 source bytes, C = the sprite pattern port
.u:     ld a,(hl)
        inc hl
        push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,LUT4
        add hl,de
        outinb
        outinb
        outinb
        outinb
        pop hl
        djnz .u
; the sprite: x + 32 (nine bits), y + 32, palette offset of the graphic, pattern id, visible last
        ld a,(V_ID)
        nextreg 0x34,a
        ld a,(SITE_LOCAL_PLOT_POS)
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,(SITE_LOCAL_PLOT_POS + 1)
        add a,32
        nextreg 0x36,a
        ld a,(V_G)
        ld c,a
        ld b,TCOL >> 8
        ld a,(bc)
        or h
        nextreg 0x37,a
        ld a,(V_ID)
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,(V_ID)
        srl a
        or 0xC0
        nextreg 0x38,a
        jr .out
; in the table: an ERASE; the tail hides the sprite once the XOR has run
.found: ld (hl),0
        ld a,l
        sub (LIVE & 255) + 3
        rrca
        rrca
        and 0x3F
        ld (V_ID),a
        ld a,1
        ld (V_ACT),a
        jr .out
.bad:   ld hl,V_BAD
        inc (hl)
.out:   HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        push af                                 ; the displaced instructions
        push hl
        jp SITE_PLOTTER_ENTRY + 3

; ---- plotter tail: POP IX / POP DE are run first ----------------------------------------------------------------------
e_exit: pop ix
        pop de
        push af
        ld a,(V_ACT)
        or a
        jr nz,.go
        pop af
        jp SITE_PLOTTER_EXIT + 3
.go:    push bc
        HLIB_SPEED_IN_SP
        ld a,(V_ID)
        nextreg 0x34,a
        nextreg 0x38,0
        xor a
        ld (V_ACT),a
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp SITE_PLOTTER_EXIT + 3

; ---- play area clear: PUSH HL / PUSH BC / PUSH DE are run first -------------------------------------------------------
e_clear: push hl
        push bc
        push de
        call wipe
        jp SITE_SCREEN_CLEAR + 3

; ---- room draw: LD A,(room mode) is run last ---------------------------------------------------------------------------
; The room draw repaints the whole room from its cells WITHOUT erase plots, so every figure drawn before it is gone from the
; screen: the same wipe as the play-area clear.
e_room: call wipe
        ld a,(SITE_LOCAL_ROOM_MODE)
        jp SITE_LOCAL_ROOM_DRAW + 3

; every sprite hidden, the live-figure table emptied; every register kept
wipe:   push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,LIVE
        ld de,LIVE + 1
        ld bc,4 * NLIVE - 1
        ld (hl),0
        ldir
        ld b,NLIVE
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        xor a
        ld (V_ACT),a
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ret
rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     ld e,0
.n:     ld a,e
        cp 1
        ld a,0
        jr nz,.w
        ld a,(hl)
.w:     nextreg 0x41,a
        inc e
        ld a,e
        cp 16
        jr nz,.n
        inc hl
        dec d
        jr nz,.k
        nextreg 0x4B,0                          ; transparent index 0
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; the ink of each palette offset (the figure type): RRRGGGBB; 0 objects cyan, 1 Wally yellow, 2 enemies red, 3 robots magenta, 4 hazards white, 5 graphic 169 green
colours: DB 0x1F,0xFC,0xE0,0xE3,0xFF,0x1C,0xFC,0xFC,0xFC,0xFC,0xFC,0xFC,0xFC,0xFC,0xFC,0xFC
setup_end:

        SAVEBIN "aut_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "aut_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

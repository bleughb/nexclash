; Kinetik (Firebird 1987; a 48K game snapshotted on a 128K machine) - the moving figures as hardware sprites over the game's own screen.
; Engine nexclash/kinetik.py, facts games/kinetik.md, sites docs/sites/kinetik.json (every game address below is a SITE_* name).
;
; The game XORs each figure onto the screen with one plotter: a call erases the record's OLD image and draws the NEW one
; (16 rows x 3 bytes, pre-shifted by x and 7), for the 10 records of a pool. The plotter keeps writing the screen exactly as
; the game wrote it (the screen and every attribute stay the original's). Two hooks put a sprite over each figure's ink:
;   e_plot   (plotter entry; the displaced LD (nn),BC is run here): the NEW image becomes a PENDING sprite (id 19 - record);
;            the record's own sprite (id 9 - record) still shows the OLD image, so old and new ink are both covered while
;            the plot runs (card patch.display-atomic-switch).
;   e_exit   (plotter tail; the displaced LD SP,(nn) is run here): the pending image moves into the record's sprite, the
;            pending one is hidden; an erase plot (the game's erase flag) hides the record's sprite instead.
;   h_clear  (the pool clear) and e_copy (the room copy, which wipes the figures from the screen): every figure sprite hidden.
; One pattern per (type, shift): 72 patterns of 16 x 16, 4 bit, uploaded by the setup routine; one palette offset per type.
; The hooks run at 28 MHz and give the caller's speed back. Interrupts are never touched (the game runs DI throughout).
; State and tables in scratch.area (RAM no instruction of the recording used); code in alt ROM image 1.

        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs here)
ST        EQU SITE_SCRATCH_AREA
V_ID      EQU ST                                ; the sprite id of the plot in flight (9 - record number)
V_ACT     EQU ST + 1                            ; 0 nothing to do at the exit, 1 show the pending image, 2 hide the record's sprite
V_A0      EQU ST + 2                            ; the new image's five sprite attribute bytes
V_A1      EQU ST + 3
V_A2      EQU ST + 4
V_A3      EQU ST + 5
V_A4      EQU ST + 6
V_BAD     EQU ST + 7                            ; counts plots the entry hook could not place (the verifier fails on it)
TTYPE     EQU ST + 0x10                         ; 16 bytes: type of a graphic base's high byte - 0x67 (0xFF = none)
TPAT      EQU ST + 0x20                         ; 72 bytes: palette offset << 4 | window offset of each pattern
PAT_PAGE  EQU 22                                ; not-address: 8K pages of the extra bank holding the 72 patterns (9216 bytes)
NPAT_A    EQU 32                                ; not-address: 256-byte pattern slots in the first page
NPAT_B    EQU 4                                 ; not-address: ... and in the second
NREC      EQU 10                                ; not-address: records in the pool
REC_SIZE  EQU 20                                ; not-address: bytes of a record

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG

; ---- plotter entry ---------------------------------------------------------------------------------------------------
e_plot: ld (SITE_LOCAL_PLOT_POS),bc             ; the displaced instruction
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        xor a
        ld (V_ACT),a
        push hl                                 ; the record
        ld de,0x10000 - SITE_LOCAL_FIGURES_POOL
        add hl,de
        ld a,h
        or a
        jp nz,.bad2
        ld a,l
        ld b,0xFF
.dv:    inc b
        sub REC_SIZE
        jr nc,.dv                               ; B = the record number
        ld a,NREC - 1
        sub b
        jp c,.bad2
        ld (V_ID),a
        pop hl
        ld a,(SITE_LOCAL_PLOT_ERASE_FLAG)
        or a
        jr z,.new
        ld a,2
        ld (V_ACT),a
        jp .out
.new:   ld de,SITE_LOCAL_FIGURES_BASE + 1
        add hl,de
        ld a,(hl)                               ; the high byte of the figure's graphic base
        sub SITE_GFX_TABLE >> 8
        jp c,.bad
        cp 16
        jp nc,.bad
        ld e,a
        ld d,0
        ld hl,TTYPE
        add hl,de
        ld a,(hl)
        cp 0xFF
        jp z,.bad
        add a,a
        add a,a
        add a,a
        ld d,a                                  ; type * 8
        ld bc,(SITE_LOCAL_PLOT_POS)             ; B row index, C x
        ld a,c
        and 7
        or d
        ld e,a                                  ; the pattern number (type * 8 + shift)
        srl a
        or 0xC0                                 ; visible, attribute 4 follows
        ld (V_A3),a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                                 ; 4 bit pattern, the half of the slot
        ld (V_A4),a
        ld a,191 + 32
        sub b
        ld (V_A1),a                             ; y = 191 - B + 32
        ld d,0
        ld hl,TPAT
        add hl,de
        ld a,(hl)                               ; palette offset << 4 | window offset
        ld e,a
        and 0x0F
        ld l,a
        ld h,0
        ld a,c
        and 0xF8
        ld c,a
        ld b,0
        add hl,bc
        ld bc,32
        add hl,bc                               ; x = (C and 0xF8) + window offset + 32, nine bits
        ld a,e
        and 0xF0
        or h
        ld (V_A2),a
        ld a,l
        ld (V_A0),a
        ld a,(V_ID)
        add a,10
        nextreg 0x34,a                          ; the pending sprite
        ld a,(V_A0)
        nextreg 0x35,a
        ld a,(V_A1)
        nextreg 0x36,a
        ld a,(V_A2)
        nextreg 0x37,a
        ld a,(V_A3)
        nextreg 0x38,a
        ld a,(V_A4)
        nextreg 0x39,a
        ld a,1
        ld (V_ACT),a
        jp .out
.bad2:  pop hl
.bad:   ld hl,V_BAD
        inc (hl)
.out:   HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_PLOTTER_ENTRY + 4

; ---- plotter tail ----------------------------------------------------------------------------------------------------
e_exit: ld sp,(SITE_LOCAL_PLOT_SP_SAVE)         ; the displaced instruction
        push af
        ld a,(V_ACT)
        or a
        jr nz,.go
        pop af
        ret
.go:    push bc
        HLIB_SPEED_IN_SP
        ld a,(V_ID)
        nextreg 0x34,a                          ; the record's sprite
        ld a,(V_ACT)
        cp 2
        jr z,.hide
        ld a,(V_A0)
        nextreg 0x35,a
        ld a,(V_A1)
        nextreg 0x36,a
        ld a,(V_A2)
        nextreg 0x37,a
        ld a,(V_A3)
        nextreg 0x38,a
        ld a,(V_A4)
        nextreg 0x39,a
        jr .pend
.hide:  nextreg 0x38,0
.pend:  ld a,(V_ID)
        add a,10
        nextreg 0x34,a                          ; the pending sprite off
        nextreg 0x38,0
        xor a
        ld (V_ACT),a
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

; ---- the pool clear and the room copy: every figure sprite off -------------------------------------------------------
hide_all:
        push af
        push bc
        HLIB_SPEED_IN_SP
        ld b,2 * NREC
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

h_clear: call hide_all
        ld a,(SITE_LOCAL_FIGURES_COUNT)         ; the displaced instruction
        ret

e_copy: ld d,0                                  ; the displaced instructions
        ld (SITE_LOCAL_PLOT_SP_SAVE),sp
        call hide_all
        jp SITE_COPIER_ENTRY + 6
rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a                               ; pattern 0
        nextreg 0x55,PAT_PAGE
        ld hl,HW_SCREEN + 0x6000                ; not-address: slot 5, 0xA000
        ld d,NPAT_A
        call .patterns
        nextreg 0x55,PAT_PAGE + 1
        ld hl,HW_SCREEN + 0x6000                ; not-address: slot 5, 0xA000
        ld d,NPAT_B
        call .patterns
        nextreg 0x55,5
        jr .palette
.patterns:
        ld bc,0x5B
        otir
        dec d
        jr nz,.patterns
        ret
.palette:
        nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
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
; the ink of each palette offset (the type): RRRGGGBB. ship, ship, filled octagon, dart, rocket, double bar, A shape, ring, eyes
colours: DB 0xFF,0xFF,0xFC,0x1C,0x1F,0xF4,0xFF,0xF4,0xFC,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF
setup_end:

        SAVEBIN "kin_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "kin_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

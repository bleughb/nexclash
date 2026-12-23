; Battlecar Marauder (Hewson Consultants 1988, 128K) - every moving figure as hardware sprites, the ground on the ULA.
; Engine nexclash/marauder.py, facts games/marauder.md, sites docs/sites/marauder.json (SITE_* names).
;
; The game redraws its whole 224 x 144 view on the shown screen every update (0xAADB, interrupts off) and draws every
; object through one jump (0x9558: INC E / LD A,(DE) / JP (HL); B = y, DE = record + 1, HL = the type's drawer). Hooks
; (cards patch.display-atomic-switch, patch.restore-speed):
;   e_obj    (the object jump): a picture the build has as a sprite is noted in REC and not drawn; the drawer's own time
;            is spent here (T_BURN), so the view is drawn at the original's beam times and one update stays two frames.
;            Every other object (emplacements, explosions, score labels, pictures the recording never showed) goes on to
;            the original's drawer.
;   e_view   (the CALL of the view routine): runs it, then every noted figure becomes 4-bit sprites in one burst, later
;            drawn = in front, as the game sorts them; the ones left over from the last update are hidden.
;   e_clear  (the screen clear, before the menu): every sprite hidden.
; Patterns never change after start-up: the engine makes them at build time from the game's own drawers (NEXT pages
; PAT_PAGE up), setup sends them to the sprite memory once. Pixel 1 = the figure (one fixed colour a kind, palette offset
; = kind, never read from the screen), 2 = its body's paper (black), 3 = the outline (black, 1 pixel, up/down/left/right).
; Colours: `figpal` (setup) and FIGPAL in the engine; verify compares them.
; The car (0x8A64) and the small missile (0x9470) are shifted into a buffer after an update for the next one: their
; pictures are the ones of that moment (SITE_LOCAL_CAR_DRAWN; PICS, kept by e_view), not the record's newer number.
; Code and look-up pages: alternative ROM image 1 (the game runs no ROM code; its font at 0x3D00 stays the ROM's); state
; page STATE at slot 0 inside a hook only (interrupts are off from 0xAADF to 0x9511, past both play hooks).
; R: the game reads it once a game, at its start (0x66BF, the random seed), after the menu's screen clear: e_clear hands it
; back exactly. In play it is not kept: the HALT at 0x847D steps R with the time waited, so no hook there can keep it.
        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_speed.asm"

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin
T_ROW     EQU 0x2800                            ; not-address: 1 byte a type: the type's first place in T_IDX
T_LIM     EQU 0x2900                            ; not-address: 1 byte a type: its picture count (0: no figure)
T_IDX     EQU 0x2A00                            ; not-address: 1 byte a (type, picture): image number (0: original drawer)
T_BURN    EQU 0x2B00                            ; not-address: 1 byte an image: the drawer's time, 25 T a unit
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
V_PTR     EQU 0x0004                            ; not-address: state page: 2 bytes: the next free place in REC
V_OLD     EQU 0x0006                            ; not-address: sprites shown by the last commit
V_CNT     EQU 0x0007                            ; not-address: sprites sent by this commit so far
V_BX      EQU 0x0008                            ; not-address: 2 bytes: the figure's sprite x
V_BY      EQU 0x000A                            ; not-address: 2 bytes: the figure's sprite y
V_PAL     EQU 0x000C                            ; not-address: the figure's palette offset (bits 7-4)
PICS      EQU 0x0010                            ; not-address: 16 bytes: a record's missile picture as shifted (0xFF none)
REC       EQU 0x0100                            ; not-address: records of 4 bytes: image, y, record address + 2, x
IMG_LO    EQU 0x0200                            ; not-address: an image's pieces, address low
IMG_HI    EQU 0x0300                            ; not-address: an image's pieces, address high
IMG_CAR   EQU 1                                 ; not-address: image numbers 1-8: the car's headings
IMG_MIS   EQU 9                                 ; not-address: image numbers 9-24: the missile's directions
IMG_REST  EQU 25                                ; not-address: the first image number that is the record's own
CLIP_Y    EQU 74                                ; not-address: a record from this y down is cut by the view's end (nothing left at 80)
TOP_Y     EQU 192                               ; not-address: from here up a record is above the view
ENTER_Y   EQU 248                               ; not-address: 248-255 enter at the top (the drawers draw nothing at 192-247)
T_MISSILE EQU 0x35                              ; not-address: the missile's type number
PAT_PAGE  EQU 40                                ; not-address: first Next page of the sprite patterns (bank 20)
VIEW_X1   EQU 16                                ; not-address: the view on the screen: x 16-239, y 0-143
VIEW_X2   EQU 239                               ; not-address: as above
VIEW_Y2   EQU 143                               ; not-address: as above

        ORG ROM_ORG
        DS 0x400,0                              ; not-address: T_ROW, T_LIM, T_IDX, T_BURN: filled in by the engine

; ---- the object jump: B = y, DE = record + 1 (type), HL = the drawer; IX, IY and the other register set belong to the row renderer ----
e_obj:  push hl
        ld a,(de)
        ld l,a
        inc e
        ld a,(de)                               ; the picture
        ld h,T_LIM >> 8
        cp (hl)
        jr nc,.pass                             ; no figure, or a picture the build does not have
        dec h
        add a,(hl)
        ld l,a
        ld h,T_IDX >> 8
        ld a,(hl)
        or a
        jr z,.pass
        nextreg 0x50,STATE
        ld c,a
        ld hl,(V_PTR)
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld (hl),e
        inc l
        inc e
        inc e
        ld a,(de)                               ; x
        ld (hl),a
        inc l
        ld a,l
        ld (V_PTR),a
        nextreg 0x50,0xFF
        ld h,T_BURN >> 8
        ld l,c
        ld a,b
        ld b,(hl)
        cp CLIP_Y                               ; the view's end cuts the drawing short: all of it, half, none
        jr c,.burn
        cp CLIP_Y + 4
        jr c,.half
        cp ENTER_Y
        jr c,.none
        jr .burn
.half:  srl b
.burn:  nop                                     ; the drawer's own time, at the game's own speed
        nop
        nop
        djnz .burn
.none:  pop hl
        ret                                     ; to the drawer's caller (0xAB61 / 0xAB7C: both load all they use)
.pass:  pop hl                                  ; E = record + 2, A = the picture: as the displaced INC E / LD A,(DE)
        ld a,(de)
        jp (hl)

; ---- the CALL of the view routine: the view, then the sprites -------------------------------------------------------------
e_view: call SITE_COPIER_ENTRY
        nextreg 0x50,STATE
        push af
        HLIB_SPEED_IN_SP                        ; AF, BC lost; the caller's speed on the stack
        push de
        push hl
        push ix
        xor a
        ld (V_CNT),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; attributes from sprite 0
        ld de,REC
.rec:   ld a,(V_PTR)
        cp e
        jr z,.done
        call figure
        jr .rec
.done:  ld a,(V_CNT)
        ld c,a
        ld a,(V_OLD)
        sub c
        jr c,.none
        jr z,.none
        ld b,a                                  ; the last commit's sprites past this one's: hidden (4 bytes each)
        xor a
.hide:  out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .hide
.none:  ld a,c
        ld (V_OLD),a
        ld hl,REC
        ld (V_PTR),hl
        ld hl,SITE_FIGURE_TABLE - 13            ; the records' type bytes, 16 apart: the missiles' pictures 0x9470 shifts now
        ld de,PICS
.pics:  ld a,(hl)
        inc l
        cp T_MISSILE
        ld a,0xFF
        jr nz,.p1
        ld a,(hl)
.p1:    ld (de),a
        inc e
        ld a,l
        add a,15
        ld l,a
        jr nc,.pics
        pop ix
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop af
        nextreg 0x50,0xFF
        jp SITE_LOCAL_VIEW_AFTER

; one record at DE (moved on by 4) -> its sprites
figure: ld a,(de)
        ld h,IMG_LO >> 8
        ld l,a
        cp IMG_REST
        jr nc,.img
        cp IMG_MIS
        jr nc,.mis
        ld a,(SITE_LOCAL_CAR_DRAWN)
        and 7
        add a,IMG_CAR
        ld l,a
        jr .img
.mis:   inc e                                   ; the missile as it was shifted; new since then: nothing yet
        inc e
        ld a,(de)
        dec e
        dec e
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,PICS & 0xFF
        ld c,a
        ld b,PICS >> 8
        ld a,(bc)
        cp 16
        jp nc,.skip
        add a,IMG_MIS
        ld l,a
.img:   ld a,(hl)
        inc h
        ld h,(hl)
        ld l,a
        push hl
        pop ix                                  ; pieces: count, x rule, palette offset, y limit; dx, dy, attribute 3, attribute 4
        inc e
        ld a,(de)                               ; y, in 2 lines
        inc e
        cp (ix+3)
        jr c,.y
        cp TOP_Y
        jp c,.skip1
.y:     ld l,a
        ld h,0
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_BY),hl
        inc e
        ld a,(de)                               ; x, in 2 pixels
        inc e
        bit 1,(ix+1)
        jr nz,.pod
        bit 0,(ix+1)
        jr nz,.x                                ; to the pixel (the car, the missile)
        and 0xFC                                ; by whole cells: the picture holds the shift
.x:     ld l,a
        ld h,0
        add hl,hl
        ld c,16
        jr .x2
.pod:   and 0xF8                                ; the pod: its x is in pixels, by whole cells
        ld l,a
        ld h,0
        ld c,32
.x2:    ld b,0
        add hl,bc
        ld (V_BX),hl
        ld b,(ix+0)
        ld a,(ix+2)
        ld (V_PAL),a
        ld a,b
        or a
        ret z
        ld c,0x57
.piece: ld hl,(V_BX)
        ld a,(ix+4)
        call addsgn
        out (c),l
        ld a,h
        and 1
        push af
        ld hl,(V_BY)
        ld a,(ix+5)
        call addsgn
        out (c),l
        pop af
        ld l,a
        ld a,(V_PAL)
        or l
        out (c),a
        ld a,(ix+6)
        out (c),a
        ld a,h
        and 1
        or (ix+7)
        out (c),a
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
        inc ix
        inc ix
        inc ix
        inc ix
        djnz .piece
        ret
.skip1: dec e
        dec e
.skip:  ld a,e
        add a,4
        ld e,a
        ret

addsgn: push de                                 ; HL + A (signed)
        ld e,a
        rlca
        sbc a,a
        ld d,a
        add hl,de
        pop de
        ret

; ---- the screen clear (0x93F0: DI / LD (nn),SP): every sprite off --------------------------------------------------------
e_clear:
        di
        push af
        ld a,r                                  ; R before the site + 5
        push hl
        push af
        nextreg 0x50,STATE
sprites_off:
        ld a,(V_OLD)
        or a
        jr z,.none
.lp:    dec a
        nextreg 0x34,a
        nextreg 0x38,0
        jr nz,.lp
        ld (V_OLD),a
.none:  ld hl,REC
        ld (V_PTR),hl
        nextreg 0x50,0xFF
        pop af                                  ; R as the original has it at the end of the displaced instructions (+ 3):
        ld h,a                                  ; 5 more are fetched after LD R,A; bit 7 kept
        sub 7
        xor h
        and 0x7F
        xor h
        ld r,a
        pop hl
        pop af
        ld (SITE_LOCAL_CLEAR_SP),sp
        jp SITE_SCREEN_CLEAR + 5
rom_end:

; ---- start-up, once, in the loader stub ----------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's setup origin (z80tonex.STUB_ORG + 0x1000)
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,figpal
        ld b,0                                  ; not-address: 256 colours
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                          ; 4-bit index 0 transparent
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PAT_PAGE
        call pats
        ld a,PAT_PAGE + 1
        call pats
        nextreg 0x50,0xFF
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,0
        nextreg 0x19,VIEW_Y2
        nextreg 0x15,0x01                       ; sprites on, over the ULA; the higher number in front
        ret
pats:   nextreg 0x50,a                          ; 8K of patterns
        ld hl,0
        ld de,0x2000                            ; not-address: 8K
        ld c,0x5B
.b:     ld b,0
        otir
        dec d
        ld a,d
        or a
        jr nz,.b
        ret
; One fixed colour a figure kind (RRRGGGBB; index 1 the figure, 2 its body's paper, 3 the outline), never read from the
; screen. Change after a board test here and in nexclash/marauder.py KINDS / OUTLINE together (verify compares them).
BODY      EQU 0x00                              ; not-address: black, the paper inside a figure
OUTLINE   EQU 0x00                              ; not-address: black, every figure's outline
        MACRO FIGSET ink
        DB 0, ink, BODY, OUTLINE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        ENDM
figpal:
        FIGSET 0xB6                              ; not-address: 0 the player's car: dark white (the owner's player colour)
        FIGSET 0xFF                              ; not-address: 1 the player's shots: bright white
        FIGSET 0xE0                              ; not-address: 2 enemy shots: bright red
        FIGSET 0xE3                              ; not-address: 3 crawlers (0x1F): bright magenta
        FIGSET 0x1C                              ; not-address: 4 tanks (0x21, 0x23, 0x2D): bright green
        FIGSET 0x1F                              ; not-address: 5 walkers (0x25, 0x31): bright cyan
        FIGSET 0xE0                              ; not-address: 6 mines (0x29, 0x41): bright red
        FIGSET 0xE3                              ; not-address: 7 mines (0x2B, 0x43): bright magenta
        FIGSET 0x1C                              ; not-address: 8 drones (0x33, 0x45): bright green
        FIGSET 0x1F                              ; not-address: 9 missiles (0x35): bright cyan
        FIGSET 0xFC                              ; not-address: 10 the supply aircraft (0x2F): bright yellow
        FIGSET 0xFF                              ; not-address: 11 its pod (0x39): bright white
        DS 4 * 16,0                             ; not-address: kinds 12-15: none
setup_end:

        SAVEBIN "marauder_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "marauder_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

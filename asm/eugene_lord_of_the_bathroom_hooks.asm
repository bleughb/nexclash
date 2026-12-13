; Eugene - Lord of the Bathroom (Miner Tech, a Manic Miner hack, 48K game on a 128K snapshot) - every moving figure, the
; items and the portal as hardware sprites. Back-buffer composer: the game plots into the dirty pixel buffer and paints
; the dirty attribute buffer, then LDIRs both to the ULA. Logic (pixel collisions, attribute reads) only reads the
; buffers, so they stay exactly as the original leaves them; only the two LDIRs' SOURCES change: pixels from the clean
; pixel buffer, attributes from the clean attribute buffer (room 15: the animation set it shows). The LDIRs keep their
; length, so the game's speed (no frame sync, interrupts off the whole game) does not change.
;
; Differences from the Manic Miner design (this game's code proved them): the cavern load runs FIRST (it copies the
; Willy frames at its end), room 15's attribute animation overwrites the dirty buffer after all figure paint, 24 sprite
; slots (18 figures a pass at most), the hook counter at SITE_LOCAL_HOOK_COUNTER (the game reads the byte above it).
;
; Sprites: slots in plot order (higher slot on top = the game's own overwrite order). Patterns, 4-bit, rebuilt at every
; cavern load:
;  0-7 Willy, 8-15 guardian frames, 16-17 Kong falling frames solid, 18 item solid, 19 portal solid, 20 portal inverted
;  (FLASH), 21 Eugene.
; Nibbles: 1 = ink (palette offset = the figure's ink + 8 * BRIGHT), 2 = item paper, 3 = portal paper,
;  4 = cavern background paper; the last three set in the sprite palette at each cavern load.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

CNT      EQU SITE_LOCAL_HOOK_COUNTER
NSPR     EQU 24                 ; not-address: sprite slots used
PLOT     EQU SITE_PLOTTER_ENTRY
ITEMPLOT EQU SITE_LOCAL_PLOT_ITEM_ROWS
CAVLOAD  EQU SITE_LOCAL_CAVERN_LOAD
BGATTR   EQU SITE_LOCAL_VAR_BG_ATTR
CAVERN   EQU SITE_LOCAL_VAR_CAVERN
ROOM_ANIM EQU 15                ; not-address: the room with the attribute animation
WIL      EQU SITE_LOCAL_WILLY_RECORD
PAT_G    EQU 8                  ; not-address: pattern numbers
PAT_K    EQU 16                 ; not-address: pattern numbers
PAT_I    EQU 18                 ; not-address: pattern numbers
PAT_P    EQU 19                 ; not-address: pattern numbers
PAT_E    EQU 21                 ; not-address: pattern numbers

; the pattern and palette build, assembled twice: in the alt ROM image (every cavern load) and in the set-up routine
; (the snapshot starts inside a cavern, so the first patterns come from there)
        MACRO BUILD
build:
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld de,0x0100            ; D = ink nibble, E = paper nibble
        ld hl,SITE_LOCAL_GFX_WILLY
        ld a,8
        call pats
        ld hl,SITE_LOCAL_GFX_GUARDIAN
        ld a,8
        call pats
        ld e,4
        ld hl,SITE_LOCAL_GFX_KONG   ; Kong falling: overwrites what is behind him
        ld a,2
        call pats
        ld e,2
        ld hl,SITE_LOCAL_GFX_ITEM   ; item: 8 x 8, rest transparent
        ld b,8
.i:     push bc
        ld a,(hl)
        inc hl
        call px8
        xor a
        ld b,4
.z:     out (0x5B),a
        djnz .z
        pop bc
        djnz .i
        xor a
        ld b,64
.y:     out (0x5B),a
        djnz .y
        ld e,3
        ld hl,SITE_LOCAL_GFX_PORTAL
        ld a,1
        call pats
        ld de,0x0301
        ld hl,SITE_LOCAL_GFX_PORTAL ; portal, FLASH phase
        ld a,1
        call pats
        ld de,0x0100
        ld hl,SITE_LOCAL_GFX_EUGENE
        ld a,1
        call pats
        ld a,(SITE_LOCAL_VAR_ITEM_PAPER)   ; palette: item paper
        ld b,2
        call papers
        ld a,(SITE_LOCAL_VAR_PORTAL_ATTR)  ; portal paper
        ld b,3
        call papers
        ld a,(BGATTR)           ; background paper
        ld b,4
        call papers
        ret

; A patterns from HL
pats:   push af
        ld b,32
.r:     ld a,(hl)
        inc hl
        push bc
        call px8
        pop bc
        djnz .r
        pop af
        dec a
        jr nz,pats
        ret

; A = 8 pixels -> 4 pattern bytes, D = ink nibble, E = paper nibble. Destroys A, B, C.
px8:    ld c,a
        ld b,4
.a:     sla c
        ld a,e
        jr nc,.p0
        ld a,d
.p0:    swapnib
        sla c
        jr nc,.p1
        or d
        jr .w
.p1:    or e
.w:     out (0x5B),a
        djnz .a
        ret

; A = attribute: sprite palette index (o << 4) + B = its paper colour, every offset o
papers: push hl
        ld c,a
        rrca
        rrca
        rrca
        and 7
        ld l,a
        ld a,c
        and 0x40
        rrca
        rrca
        rrca
        or l
        ld l,a
        ld h,0
        push de
        ld de,cols
        add hl,de
        pop de
        ld c,(hl)               ; colour
        ld a,b
.l:     nextreg 0x40,a
        ld h,a
        ld a,c
        nextreg 0x41,a
        ld a,h
        add a,16
        cp b
        jr nz,.l
        pop hl
        ret

cols:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
        ENDM

        ORG 0x386E              ; not-address: alt ROM image, below the DivMMC span
; ---- plot hooks: registers as the plot call expects them, all kept; each ends in the plot itself ----
e_hg:   push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,(iy+0)
        ld b,a
        ld a,e
        call frame
        jr plot1

e_sky:  push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,(BGATTR)
        and 0x40
        or (iy+0)
        ld b,a
        ld a,e
        call frame
        jr plot1

e_kfl:  push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,(BGATTR)
        and 0x40
        or 6
        ld b,a
        ld a,e
        rlca
        rlca
        rlca
        and 1                   ; E = 0x40 or 0x60
        add a,PAT_K
        ld c,a
        jr plot1

e_eug:  push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,(SITE_LOCAL_VAR_ITEMS_LEFT)   ; items left: white, else the game's cycling ink
        or a
        ld a,7
        jr nz,.k
        ld a,(SITE_LOCAL_VAR_FRAME_CTR)
        rrca
        rrca
        and 7
.k:     ld b,a
        ld a,(BGATTR)
        and 0x40
        or b
        ld b,a
        ld c,PAT_E
plot1:  push de
        push hl
        call put
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp PLOT

; A = E of the plot call = frame * 32 -> C = guardian pattern
frame:  rlca
        rlca
        rlca
        and 7
        add a,PAT_G
        ld c,a
        ret

e_item: push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        ld a,(iy+0)
        ld b,a
        ld c,PAT_I
        ex de,hl                ; DE = where the item is plotted
        call put
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp ITEMPLOT

e_port: push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        ld hl,(SITE_LOCAL_VAR_PORTAL_POS)
        push hl
        ld a,(SITE_LOCAL_VAR_PORTAL_ATTR)
        ld b,a
        ld c,PAT_P
        rlca
        jr nc,.n                ; no FLASH
        ld a,(SITE_LOCAL_VAR_FRAME_CTR)    ; down 4 per game loop: about the ULA's flash rate
        and 0x10
        jr z,.n
        inc c
.n:     call put
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

e_wil:  push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        ld a,(BGATTR)
        and 0x40
        or 7
        ld b,a
        ld a,(WIL+2)
        and 1
        add a,a
        add a,a
        ld c,a
        ld a,(WIL+1)
        and 3
        or c
        ld c,a                  ; pattern 0-7 = the frame the plot selects
        ld a,(WIL+4)
        and 31
        ld d,a
        ld a,(WIL)
        rrca
        and 0x7F
        ld e,a
        call putxy
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld a,(WIL)
        ret

; ---- blits ----
e_blit: push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,(CNT)
        ld b,a
.h:     ld a,b
        cp NSPR
        jr nc,.e
        nextreg 0x34,a
        nextreg 0x38,0
        inc b
        jr .h
.e:     xor a
        ld (CNT),a
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld hl,SITE_LOCAL_BUF_PIX_CLEAN
        ret

; HL on arrival: after the pixel LDIR (not 0x5D..); SITE_LOCAL_BUF_ATTR_DIRTY + 0x1FF after the extra-life fill of the
; dirty buffer. Source: the clean layer; the whole dirty buffer after the fill; in the animation room the set the
; game's own animation call shows (its phase has advanced when the pass counter reads 1).
e_attr: push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,h
        cp (SITE_LOCAL_BUF_ATTR_DIRTY>>8)+1
        jr z,.fill
        ld a,(CAVERN)
        cp ROOM_ANIM
        jr z,.anim
        ld hl,SITE_LOCAL_BUF_ATTR_CLEAN
        jr .out
.fill:  ld hl,SITE_LOCAL_BUF_ATTR_DIRTY    ; the whole play area is the effect's colour
        jr .out
.anim:  ld a,(SITE_LOCAL_VAR_ANIM_COUNT)
        ld h,a
        ld a,(SITE_LOCAL_VAR_ANIM_PHASE)
        dec h
        jr nz,.sh
        dec a
        jr nz,.sh
        ld a,4
.sh:    ld hl,SITE_LOCAL_ANIM_SET_A        ; shown phase 1
        cp 1
        jr z,.out
        ld hl,SITE_LOCAL_ANIM_SET_C        ; 3
        cp 3
        jr z,.out
        ld hl,SITE_LOCAL_ANIM_SET_B        ; 2 and 4
.out:   HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

; ---- screens without figures ----
e_hl40: push af
        push bc
        HLIB_SPEED_IN_SP
        call hide
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld hl,HW_SCREEN
        ret
e_de82: push af
        push bc
        HLIB_SPEED_IN_SP
        call hide
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld de,SITE_LOCAL_ENDING_GRAPHIC
        ret

hide:   push af
        xor a
        ld (CNT),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp NSPR
        jr nz,.h
        pop af
        ret

; ---- one sprite. HL = buffer address, B = attribute (ink + BRIGHT), C = pattern ----
put:    ld a,l
        and 31
        ld d,a                  ; column
        ld a,l
        and 0xE0
        rrca
        rrca
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        and 0x18
        rlca
        rlca
        rlca
        or e
        ld e,a                  ; pixel row
; D = column, E = pixel row, B = attribute, C = pattern
putxy:  ld a,(CNT)
        cp NSPR
        ret nc
        nextreg 0x34,a
        inc a
        ld (CNT),a
        ld a,e
        add a,32
        nextreg 0x36,a
        ld a,b
        and 0x40
        rrca
        rrca
        rrca
        ld e,a
        ld a,b
        and 7
        or e
        swapnib
        ld e,a                  ; palette offset << 4
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,32
        nextreg 0x35,a
        ld a,e
        adc a,0                 ; X8
        nextreg 0x37,a
        ld a,c
        rrca
        and 0x3F
        or 0xC0
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret

; ---- cavern load: the load FIRST (it rewrites the Willy frames at its end), then hide everything, build this
; cavern's patterns and palette. Every register the load returns is kept. ----
e_cav:  call CAVLOAD
        push af
        push bc
        HLIB_SPEED_IN_SP
        push de
        push hl
        call hide
        call rom_build.build
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

        MODULE rom_build
        BUILD
        ENDMODULE
rom_end:

; --- setup routine (stub bank): sprite palette 0, this snapshot's patterns and paper entries, palette (index
; o << 4 + 1 = Spectrum colour o), hide, on ---
        ORG SITE_LOCAL_SETUP_CALL
setup:  nextreg 0x43,0x20           ; sprite palette 0
        call stub_build.build
        ld hl,stub_build.cols
        ld b,16
        ld a,1
.p:     nextreg 0x40,a
        ld c,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,c
        add a,16
        djnz .p
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
        MODULE stub_build
        BUILD
        ENDMODULE
setup_end:

        SAVEBIN "eug_rom.bin",0x386E,rom_end-0x386E             ; not-address: alt ROM image
        SAVEBIN "eug_setup.bin",SITE_LOCAL_SETUP_CALL,setup_end-SITE_LOCAL_SETUP_CALL

; Hobgoblin (Atlantis 1991, 128K snapshot) - hero, creatures, shots, puffs and pick-ups as hardware sprites
; (games/hobgoblin.md).
; Every game address is a SITE_* name (docs/sites/hobgoblin.json); hardware values are HW_* names.
; The game draws a picture from a list of tiles: scenery first, then every live record of nine puts its figure's tiles over it,
; then the list is copied to the screen. The build turns the two stores that put a figure's tile into the list into loads (six
; bytes, the same time), so the list and the screen hold the scenery alone. The sprites come from the records:
; - e_copy (CALL in place of the copy's): the list of sprites from the records, then, below the window (line 176 on), sprites,
;   colours and the game's own copy at 28 MHz;
; - e_post (in place of the CALL after it): waits until the original's copy would have ended. The original's copy starts behind
;   the beam and ends ahead of it, so its new picture is seen whole from the next frame on; so is this one. Interrupts stay off
;   between the two: the interrupt that falls into the original's copy is lost there as well;
; - e_fade (the CALL of a fade-out's step): the sprites' colours go down with the picture's;
; - e_hide: the picture has faded to black: sprites off;
; - e_box: GAME OVER is printed over the still picture: its box is cut out of the figures.
; Stubs in the alt ROM image at ROM_ORG (no variable there); the work and all variables in the state page at slot 0.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
ROM_ORG EQU 0x2800      ; not-address: the alt ROM image's hook origin (the game runs no ROM code)
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
PATPG   EQU 26          ; not-address: bank 13: the patterns, two 8K pages
HOOKSLOT1 EQU 0x2000    ; not-address: slot 1
OFF     EQU 32          ; not-address: sprite x and y of the screen's corner
VIEW_X1 EQU 16          ; not-address: the window the game copies: columns 2-29, rows 8-21
VIEW_X2 EQU 239         ; not-address
VIEW_Y1 EQU 64          ; not-address
VIEW_Y2 EQU 175         ; not-address
LIST_Y  EQU 48          ; not-address: screen line of the list's first row
BOX_X1  EQU 80 + OFF    ; not-address: GAME OVER: columns 10-21, rows 11-14
BOX_X2  EQU 176 + OFF   ; not-address
BOX_Y1  EQU 88 + OFF    ; not-address
BOX_Y2  EQU 120 + OFF   ; not-address
MAXSPR  EQU 48          ; not-address
RECSIZE EQU 23          ; not-address
NREC    EQU 9           ; not-address
NPIC    EQU 33          ; not-address: pictures in each of the four tables
; state page
CUTB    EQU 0x0A00      ; not-address: 128: the pattern being cut
SPR     EQU 0x0B00      ; not-address: MAXSPR x 4: x, y, attribute 2, slot
FTAB    EQU 0x1000      ; not-address: 132 pointers, then per figure: tiles, 4 bytes each (the build writes them)
V_SPD   EQU 0x1E00
V_SP    EQU 0x1E02      ; 2: the game's stack
V_CNT   EQU 0x1E04      ; sprites made
V_PREV  EQU 0x1E05      ; sprites shown
V_DYN   EQU 0x1E06      ; next free cut slot
V_LIM   EQU 0x1E07      ; highest ink of a fade's step
V_PHASE EQU 0x1E08      ; 1/48 lines from the entry to the next line's start
V_FREE  EQU 0x1DFF      ; not-address: first pattern slot not in use (the build writes it)
HLIB_V_R EQU 0x1E24     ; not-address: 3
HLIB_V_PACE EQU 0x1E40  ; not-address: 26 bytes
HLIB_PACE_NL EQU 311    ; not-address: 128K timing
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; R as the original leaves it, mod 128, measured by the verifier
D_COPY  EQU 101          ; not-address: e_copy, as at the copy's first instruction
D_POST  EQU 100          ; not-address: e_post, as at the next routine's first instruction
D_FADE  EQU 101         ; not-address
D_FEND  EQU 100          ; not-address
D_HIDE  EQU 99          ; not-address
D_BOX   EQU 0           ; not-address
; the copy with its CALL takes 387.9 lines on a 128K with its memory waits (CMIOSimulator, JNext). The pass is over a line or two
; before or after the next interrupt, so a line too many would cost it a whole frame: the window runs from line start to line
; start, and the part of a line that was over at the hook's entry is given back at its end
TGT16   EQU 383 * 16    ; not-address
FCUT    EQU 48          ; not-address: the entries and exits of e_fade at the game's own speed, 1/16 lines
FINE    EQU 51          ; not-address: 1/48 lines: a whole line and what the hooks leave of the last one

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
        jp 0                    ; not used
h_pre:  ld bc,0x243B            ; not-address: the register select port
        ld a,0x1F
        out (c),a
        inc b
        in e,(c)
        ld d,0
.s:     inc d                   ; 39 T a turn at 28 MHz, 47 to a line
        jr z,.o                 ; no line counter
        in a,(c)
        cp e
        jr z,.s
.o:     ld a,d
        ld (V_PHASE),a
        ld hl,0                 ; each copy is timed by itself
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
neg_list:
        call h_list
; below the window: from here to line 64 of the next frame nothing that changes is on show
neg_beam:
        ld de,0
.w:     dec de
        ld a,d
        or e
        jr z,.go                ; no line counter
        push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.go1              ; 256-310: above the picture
        ld a,l
        cp VIEW_Y2 + 1
        jr c,.w
        jr .go
.go1:   ld a,l
        cp 34                   ; 290 on: too late for this frame's gap
        jr nc,.w
.go:    call hlib_pace_tick
neg_pick:
        ld a,(SITE_LOCAL_PICKUP_COLOUR)
        call h_pick
neg_show:
        call h_commit
        ld a,7
        jp h_pal

; after the copy: the original's time waited out
h_post: call hlib_pace_tick
        ld hl,TGT16
        ld a,(V_SPD)
neg_time:
        call hlib_pace_wait
        ld a,(V_PHASE)
        ld d,a
        ld a,(V_SPD)
        or a
        ret nz                  ; at a player's faster clock whole lines are enough
        ld a,FINE
        sub d
        ret c
        ret z
        ld d,a
        ld bc,0x253B            ; not-address: the register data port
.f:     in a,(c)
        cp e
        inc hl
        dec d
        jr nz,.f
        ret

; the pick-ups' colour from the game's colour byte A
h_pick: ld c,a
        and 7
        bit 6,c
        jr z,.d
        or 8
.d:     ld (PALT + 17),a
        ret

; ---- the list: SPR from the game's records, record 0 at the back ----
h_list: xor a
        ld (V_CNT),a
        ld iy,SPR
        ld ix,SITE_LOCAL_RECORDS
        ld b,NREC
.r:     push bc
        bit 7,(ix+0)
        call nz,h_rec
        ld de,RECSIZE
        add ix,de
        pop bc
        djnz .r
        ret

h_rec:  ld a,(ix+6)
        cp NPIC
        ret nc
        bit 3,(ix+0)
        jr z,.right
.neg:
        add a,NPIC * 2
.right: bit 2,(ix+1)
        jr z,.even
        add a,NPIC
.even:  ld l,a
        ld h,0
        add hl,hl
        ld de,FTAB
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(ix+2)
        and 0xF8
        cp 128
        ret nc                  ; no row of the list
        add a,LIST_Y + OFF
        ld d,a
        ld a,(ix+1)
        and 0xF8
        ld e,a
        ld a,(hl)               ; tiles
        inc hl
        or a
        ret z
        ld b,a
; the tile at HL (dx, dy, slot, attribute 2) of a figure at E, D -> SPR
.t:     ld a,(V_CNT)
        cp MAXSPR
        ret nc
        inc a
        ld (V_CNT),a
        push bc
        ld a,(hl)
        ld c,a
        rlca
        sbc a,a
        ld b,a                  ; BC = dx
        inc hl
        push hl
        ld h,0
        ld l,e
        add hl,bc
        ld bc,OFF
        add hl,bc
        ld b,h
        ld (iy+0),l
        pop hl
        ld a,(hl)
        inc hl
        add a,d
        ld (iy+1),a
        ld a,(hl)
        inc hl
        ld (iy+3),a
        ld a,(hl)
        inc hl
        or b
        ld (iy+2),a
        ld bc,4
        add iy,bc
        pop bc
        djnz .t
        ret

; ---- the sprites of the list on, the others off ----
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld iy,SPR
        or a
        jr z,.hd
.w:     ld a,c
        nextreg 0x34,a
        ld a,(iy+0)
        nextreg 0x35,a
        ld a,(iy+1)
        nextreg 0x36,a
        ld a,(iy+2)
        nextreg 0x37,a
        ld a,(iy+3)
        srl a
        ld d,a
        ld a,0x80
        jr nc,.e
        ld a,0xC0
.e:     nextreg 0x39,a
        ld a,d
        or 0xC0
        nextreg 0x38,a          ; visible last
        ld de,4
        add iy,de
        inc c
        djnz .w
.hd:    ld a,(V_PREV)
        sub c
        jr c,.d
        jr z,.d
        ld b,a
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
.d:     ld a,(V_CNT)
        ld (V_PREV),a
        ret

; ---- the sprites' 32 colours, no ink above A (7: as they are) ----
h_pal:  ld (V_LIM),a
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,PALT
        ld b,32
.l:     ld a,(V_LIM)
        ld d,a
        ld a,(hl)
        inc hl
        ld e,a
        and 7
        cp d
        jr c,.k
        ld a,d
.k:     or a
        jr z,.z                 ; ink 0: black, whatever its brightness
        bit 3,e
        jr z,.z
        or 8
.z:     push hl
        ld hl,COLS
        add a,l
        ld l,a
        ld a,(hl)
        pop hl
        nextreg 0x41,a
        djnz .l
        ret

; a step of the fade: after it no ink is above C' - 1
h_fade: ld hl,0
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
        ld a,(V_PREV)
        or a
        ret z
        exx
        ld a,c
        exx
        dec a
        and 7
neg_fade:
        jr h_pal

; the copy's time for the window's rows (788 T each) waited out, less the hook's
h_fend: ld a,(SITE_LOCAL_WINDOW_ROWS)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; x 48
        add hl,de
        add hl,de
        add hl,de
        add hl,de
        add hl,de
        add hl,de
        add hl,de               ; x 55, 1/16 lines
        ld de,-FCUT
        add hl,de
        ld a,(V_SPD)
neg_ftime:
        jp hlib_pace_wait

hide_sprites: xor a
        ld (V_CNT),a
neg_hide:
        call h_commit
        ld a,7
        jr h_pal

; ---- the box of GAME OVER out of the sprites that are on show ----
h_box:  ld a,(V_FREE)
        ld (V_DYN),a
        ld a,(V_CNT)
        or a
        ret z
        ld b,a
        ld iy,SPR
.s:     push bc
        call cut1
        pop bc
        ld de,4
        add iy,de
        djnz .s
        ret

cut1:   bit 0,(iy+2)            ; x 256 on: right of the box
        ret nz
        ld a,(iy+0)
        cp BOX_X2
        ret nc
        add a,15
        jr c,.x
        cp BOX_X1
        ret c
.x:     ld a,(iy+1)
        cp BOX_Y2
        ret nc
        add a,15
        jr c,.y
        cp BOX_Y1
        ret c
.y:     ld a,(V_DYN)
        cp 128
        ret nc                  ; no slot left: uncut
        ld a,(iy+3)             ; its pattern into CUTB
        ld l,a
        rlca
        rlca
        and 3
        add a,PATPG
        nextreg HW_NR_MMU0 + 1,a
        ld a,l
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld de,HOOKSLOT1
        add hl,de
        ld de,CUTB
        ld bc,128
        ldir
        nextreg HW_NR_MMU0 + 1,ROMPG
        ld hl,CUTB
        ld d,(iy+1)             ; screen line
        ld b,16
.row:   push bc
        ld a,d
        cp BOX_Y1
        jr c,.skip
        cp BOX_Y2
        jr nc,.skip
        ld a,(iy+0)
        ld e,a                  ; screen x of the pattern's left pixel, C = the step to the next
        ld c,1
        bit 3,(iy+2)
        jr z,.nm
        add a,15
        ld e,a
        ld c,-1
.nm:    ld b,8
.b:     call .in
        ld a,0xF0
        jr nc,.o1               ; outside the box: the left pixel stays
        xor a
.o1:    ld (V_LIM),a
        ld a,e
        add a,c
        ld e,a
        call .in
        ld a,(V_LIM)
        jr c,.o2
        or 0x0F
.o2:    and (hl)
        ld (hl),a
        inc hl
        ld a,e
        add a,c
        ld e,a
        djnz .b
        jr .nr
.skip:  ld bc,8
        add hl,bc
.nr:    pop bc
        inc d
        djnz .row
        ld a,(V_DYN)
        ld (iy+3),a
        inc a
        ld (V_DYN),a
        dec a
        srl a
        jr nc,.e
        or 0x80                 ; not-address: bit 7 of the port value
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,CUTB
        ld bc,0x8000 + SPORT    ; not-address: 128 bytes to the pattern port
        otir
        ret
.in:    ld a,e                  ; carry: x E is in the box
        cp BOX_X1
        ccf
        ret nc
        cp BOX_X2
        ret

; the sprites' colours as Spectrum colours 0-15: offset 0 the figures; offset 1 the pick-ups, whose colour 1 is the game's
PALT:   db 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
        db 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
        ALIGN 16
COLS:                           ; RRRGGGBB: the ULA's own Spectrum colours
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG ROM_ORG
; the state page in, every register the hooks use kept
        MACRO H_IN
        di
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        push ix
        push iy
        ENDM
        MACRO H_OUT delta
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

e_copy: H_IN
        HLIB_SPEED_IN V_SPD
        call h_pre
neg_r:  H_OUT D_COPY
        jp SITE_COPIER_ENTRY    ; the game's copy, at 28 MHz; it returns to e_post's CALL

e_post: H_IN
        call h_post
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_POST
        ei
        jp SITE_LOCAL_ANIMATE_ENTRY

; a step takes the original nearly a whole frame, so the hook's own time is taken from the copy of the colours
e_fade: call SITE_LOCAL_WAIT_ENTRY
        H_IN
        HLIB_SPEED_IN V_SPD
        call h_fade
        H_OUT D_FADE
        call SITE_LOCAL_FADE_COPY       ; at 28 MHz, still above the picture
        H_IN
        call h_fend
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_FEND
        ei
        ret

e_hide: H_IN
        HLIB_SPEED_IN V_SPD
        call hide_sprites
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_HIDE
        ei
        ld b,16
        call SITE_LOCAL_WAIT_FRAMES
        jp SITE_LOCAL_FADE_REST

e_box:  H_IN
        HLIB_SPEED_IN V_SPD
neg_box:
        call h_box
        HLIB_SPEED_OUT_A V_SPD
        H_OUT D_BOX
        ei
        push af                 ; the wait for the gap below the window: the game's page and stack, interrupts on, so that
        push bc                 ; CAPS SHIFT with SPACE can leave it
        push hl
.w:     ld bc,0x243B            ; not-address: the register select port
        ld a,0x1F
        di
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        ei
        bit 0,h
        jr nz,.w
        ld a,l
        cp VIEW_Y2 + 1
        jr c,.w
        cp 210
        jr nc,.w
        pop hl
        pop bc
        pop af
        H_IN
        HLIB_SPEED_IN V_SPD
        call h_commit
        H_OUT 0
        call SITE_LOCAL_TEXT_PRINTER
        H_IN
        HLIB_SPEED_OUT_A V_SPD
        H_OUT 0
        ei
        ret
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x4B,0          ; 4-bit index 0 see-through (the hooks write the colours at every picture)
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT       ; the patterns, slots 0-127
        xor a
        out (c),a
        ld a,PATPG
        call .up
        ld a,PATPG + 1
        call .up
        nextreg HW_NR_MMU0 + 1,ROMPG
        nextreg 0x1C,2          ; the sprites' clip window: the game's
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
.up:    nextreg HW_NR_MMU0 + 1,a
        ld hl,HOOKSLOT1
        ld de,32 * 256 + SPORT  ; not-address: 32 x 256 bytes, the port
.u:     ld b,0
        ld c,e
        otir
        dec d
        jr nz,.u
        ret
setup_end:

        SAVEBIN "hobgoblin_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "hobgoblin_page.bin",0,page_end
        SAVEBIN "hobgoblin_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

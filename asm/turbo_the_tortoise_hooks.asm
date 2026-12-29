; Turbo the Tortoise (Hi-Tec 1992, 128K) - every figure, lift, box and thing as hardware sprites (games/turbo_the_tortoise.md).
; Every game address is a SITE_* name (docs/sites/turbo_the_tortoise.json); hardware values are HW_* names.
; The game draws the scenery anew into a buffer on every pass, plots the figures of a table over it, waits for the interrupt and
; copies the buffer to the screen ahead of the beam. The build takes the plots out, so buffer and screen hold the scenery alone:
; - e_fig (JP in place of the CALL to the plotter): notes the figure and the time its plot takes; a picture the tables do not
;   know is plotted by the game as in the original;
; - e_copy (the CALL of the copier): sprites and patterns from the notes, the patterns into the half of the pattern memory that
;   is not on show; the plots' time waited out; then the copier;
; - e_show (first instruction after the copier's HALT): the sprites change, before the beam reaches the picture;
; - e_wipe (first instruction of the wipe): the noted figures are plotted into the buffer by the game's own plotters and copied to
;   the screen by its own copier, under the sprites; sprites off; the game wipes its own picture.
; Stubs in the alt ROM image at ROM_ORG (no variable there); the work and all variables in the state page at slot 0. The game
; keeps interrupts off but for the HALTs, and its stack has 14 bytes: every hook sets its own.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
ROM_ORG EQU 0x2800      ; not-address: the alt ROM image's hook origin (the game reads the font at 0x3C00 only)
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
APORT   EQU 0x57        ; not-address: the sprite attribute port (low byte)
PATPG   EQU 26          ; not-address: bank 13 on: the patterns, 64 to an 8K page
HOOKSLOT1 EQU 0x2000    ; not-address: slot 1
OFFX    EQU 32          ; not-address: sprite x of the screen's left edge
OFFY    EQU 32 + 64     ; not-address: sprite y of the buffer's first line
VIEW_X1 EQU 24          ; not-address: the window the game copies: columns 3-28, lines 64-191
VIEW_X2 EQU 231         ; not-address
VIEW_Y1 EQU 64          ; not-address
VIEW_Y2 EQU 191         ; not-address
CLEAR   EQU 0           ; not-address: the see-through pattern value
MAXFIG  EQU 20          ; not-address
MAXSPR  EQU 48          ; not-address
HALF    EQU 64          ; not-address: 4-bit patterns in a half of the pattern memory
; state page: the hooks' variables (zero at start)
V_SPD   EQU 0x0BC0
V_SP    EQU 0x0BC2      ; 2: the game's stack
V_NFIG  EQU 0x0BC4      ; figures noted for the next picture
V_SHOWN EQU 0x0BC5      ; notes of the picture on show (0: no sprites)
V_NSPR  EQU 0x0BC6      ; sprites of the next picture
V_PREV  EQU 0x0BC7      ; sprites on show
V_BACK  EQU 0x0BC8      ; first pattern of the half not on show
V_NOTE  EQU 0x0BCA      ; 2: next note
V_SUM   EQU 0x0BCC      ; 2: the plots' time, 1/64 lines
V_ATT   EQU 0x0BCE      ; 2: next sprite
V_PAT   EQU 0x0BD0      ; next pattern
V_BX    EQU 0x0BD2      ; 2: the figure's left edge, sprite x
V_BY    EQU 0x0BD4      ; 2: its top, sprite y
V_LINES EQU 0x0BD6      ; its lines
V_SPAN  EQU 0x0BD7      ; its width less 16, for the mirrored
V_FLIP  EQU 0x0BD8      ; 8 mirrored
V_COL   EQU 0x0BD9      ; attribute 2: colour set
V_LEFT  EQU 0x0BDA      ; pieces left / figures left in the wipe
V_CALLS EQU 0x0BDB      ; figures left
V_WPTR  EQU 0x0BDC      ; 2
V_WCOL  EQU 0x0BDE      ; the wipe's colour byte
V_WSP   EQU 0x0BE0      ; 2: the game's stack in the wipe
HLIB_V_PACE EQU 0x0BE4  ; 26 bytes
HLIB_PACE_NL EQU 311    ; not-address: 128K timing
KEEP    EQU 0x0C00      ; not-address: 12: the game's stack while its plotters run for the wipe
NOTES   EQU 0x0C10      ; not-address: MAXFIG x 10: x, line, height, picture 2, plotter 2, entry 2, the plotter's row in PLOTS
NOTESZ  EQU 10          ; not-address
BUCKETS EQU 0x0D00      ; not-address: 4 x 64 pointers: pictures by zone (0 those that stay in memory) and address
ATT     EQU 0x1E00      ; not-address: MAXSPR x 5: the sprites' attributes
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; an entry of the picture tables: address 2, next 2, first pattern 2, colour set 1, height 1, pieces 1, then dx, dy a piece (signed:
; every picture has a margin of one dot on all sides, so an outline is only a matter of the patterns' data)
; the time of the hooks' own entries and exits, taken from the plots' time, 1/64 lines
OVERFIG EQU 75          ; not-address: a figure
OVERALL EQU 150         ; not-address: a picture
STACK_LOW EQU SITE_LOCAL_STACK_TOP - 10         ; the lowest word the plotters and the copier use

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
        jp 0                    ; not used

; a figure: E = x, D = line, B = height, HL = picture. Carry: noted; no carry: not known, every register as at entry
h_fig:  ld a,(V_NFIG)
        cp MAXFIG
        ret nc
        push de
        push bc
        push hl
        ex de,hl                ; DE = the picture
        ld a,d
        cp SITE_LOCAL_PICTURES_STAY / 256
        ld a,0
        jr nc,.z
        ld a,(SITE_LOCAL_ZONE)
        and 3
.z:     add a,a
        ld h,a                  ; zone x 512 / 4: 64 pointers of 2 bytes a zone
        ld l,0
        srl h
        rr l
        srl h
        rr l
        ld a,d
        xor e
        and 63
        add a,a
        add a,l
        ld l,a
        ld bc,BUCKETS
        add hl,bc
.l:     ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jr z,.no                ; carry clear
        ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,h_fig_yes
.n:     inc hl
        jr .l
.no:    pop hl
        pop bc
        pop de
neg_known:
        or a
        ret
h_fig_yes: dec hl
        ex de,hl                ; DE = the entry
        pop hl
        ld (V_BX),hl
        pop bc
        pop hl                  ; H = line, L = x
        push de
        ex de,hl
        ld hl,(V_NOTE)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        inc hl
        ld a,(V_BX)
        ld (hl),a
        inc hl
        ld a,(V_BX + 1)
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_PLOTTER_VAR)
        ld (hl),a
        inc hl
        ld c,a
        ld a,(SITE_LOCAL_PLOTTER_VAR + 1)
        ld (hl),a
        inc hl
        ex (sp),hl
        ex de,hl                ; DE = the entry, H = line
        ex (sp),hl              ; HL = the note's place, stack: line
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld de,PLOTS             ; the plotter by the low byte of its address
        push hl
        ex de,hl
.p:     ld a,(hl)
        cp c
        jr z,.f
        ld de,6
        add hl,de
        jr .p
.f:     ex de,hl
        pop hl
        ld (hl),e               ; the plotter's row: PLOTS lies in one 256-byte page
        inc hl
        ld (V_NOTE),hl
        ld hl,V_NFIG
        inc (hl)
; the time: pairs of lines really drawn x the pair's time + the start
        pop hl                  ; H = line
        ld a,h
        or a
        jp m,.top
        ld a,128
        sub h
        cp b
        jr c,.v
        ld a,b
        jr .v
.top:   add a,b
        ld b,a
        jr c,.v
        xor a
        ld b,a
.v:     srl a
        srl b
        ld c,a
        ld a,b
        sub c
        ld (V_LEFT),a           ; pairs of lines past the foot of the buffer
        ld a,c
        ex de,hl
        inc hl
        ld e,(hl)               ; time of a pair
        inc hl
        or a
        jr z,.none
        ld d,a
        mul d,e
        ld c,(hl)               ; start, less the hook's own time
        inc hl
        ld b,(hl)
        inc hl
        inc hl
        ld a,(hl)               ; the mirrored plotters count in IYL and leave there what the foot cut off
        or a
        jr z,.two
        ld a,(V_LEFT)
        db 0xFD,0x6F            ; ld iyl,a
.two:   ld h,b
        ld l,c
        add hl,de
.sum:   ld de,(V_SUM)
        add hl,de
        ld (V_SUM),hl
        scf
        ret
.none:  ld hl,43 - OVERFIG      ; not-address: 153 T
        jr .sum

; ---- the next picture's sprites and patterns, then the rest of the plots' time ----
h_copy: ld hl,0
        ld (HLIB_V_PACE + 4),hl         ; the HALT lines every pass up again: no debt from one to the next
        call hlib_pace_open
        xor a
        ld (V_NSPR),a
        ld hl,ATT
        ld (V_ATT),hl
        ld a,(V_BACK)
        ld (V_PAT),a
        rrca                            ; the port wants N6 in bit 7; a half starts on an even pattern
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_NFIG)
        or a
        jr z,.t
        ld b,a
        ld hl,NOTES
.f:     push bc
        push hl
        call h_one
        pop hl
        ld de,NOTESZ
        add hl,de
        pop bc
        djnz .f
        nextreg HW_NR_MMU0 + 1,ROMPG
.t:     ld hl,(V_SUM)
        ld de,OVERALL
        or a
        sbc hl,de
        bit 7,h
        jr z,.p
        ld hl,0
.p:     srl h
        rr l
        srl h
        rr l                            ; 1/16 lines
        ld a,(V_SPD)
neg_time:
        call hlib_pace_wait
        ld hl,0
        ld (V_SUM),hl
        ret

; the figure of the note at HL
h_one:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        and 0xFE
        ret z                           ; no line plotted: nothing shows, not the outline above either
        ld (V_LINES),a
        inc hl
        inc hl
        inc hl
        inc hl
        inc hl                          ; + 7: the entry
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld l,a
        ld h,PLOTS / 256
        ld a,l
        add a,4
        ld l,a
        ld a,(hl)                       ; width less 16
        ld (V_SPAN),a
        inc hl
        ld a,(hl)
        ld (V_FLIP),a
        ld h,b
        ld l,c                          ; HL = the entry
        ld a,e
        and 0xF8
        ld c,a
        ld b,0
        ld a,e
        cp 0xE8
        jr c,.in
; x 232 on: a place left of the view, or right of it (columns 29 on are never copied); the game's address runs on into the
; next row of characters, so what comes out at the left edge stands 16 lines lower
        dec b                           ; x - 256
        ld a,d
        add a,16
        ld d,a
.in:    push hl
        ld hl,OFFX
        add hl,bc
        ld (V_BX),hl
        ld a,d
        ld e,a
        rlca
        sbc a,a
        ld d,a                          ; DE = line, -128 to 127
        ld hl,OFFY
        add hl,de
        ld (V_BY),hl
        pop hl
        inc hl
        inc hl
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)                       ; first pattern
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld hl,V_FLIP
        or (hl)
        ld (V_COL),a
        pop hl
        ld a,(hl)                       ; the picture's height
        inc hl
        ld e,a
        ld a,(V_LINES)
        cp e
        jr c,.cut                       ; the game cuts it at the foot: so are we
        ld a,126                        ; whole, with the margin below it
        ld (V_LINES),a
.cut:   ld a,(hl)
        inc hl
        or a
        ret z
        ld (V_LEFT),a
; a piece: HL = dx, dy; BC = pattern
.p:     ld e,(hl)
        inc hl
        ld a,(V_FLIP)
        or a
        jr z,.r
        ld a,(V_SPAN)
        sub e
        ld e,a
.r:     ld a,e
        rlca
        sbc a,a
        ld d,a
        push hl
        ld hl,(V_BX)
        add hl,de
        ex de,hl                        ; DE = sprite x
        pop hl
; out of the view at the left or right?
        ld a,d
        or a
        jr z,.x0
        cp 1
        jr nz,.next                     ; left of 0
        ld a,e
        cp VIEW_X2 + 1 + OFFX - 256
        jr nc,.next
        jr .x1
.x0:    ld a,e
        cp VIEW_X1 + OFFX - 15
        jr c,.next
.x1:    ld a,(hl)                       ; dy
        push hl
        push de
        ld e,a
        rlca
        sbc a,a
        ld d,a
        ld hl,(V_BY)
        add hl,de
        ld a,h
        or a
        jr nz,.out                      ; above 0: far off
        ld a,l
        cp VIEW_Y1 + 32 - 15
        jr c,.out
        cp VIEW_Y2 + 1 + 32
        jr nc,.out
        ld a,(V_LINES)
        sub e                           ; lines of the piece still in the picture
        jr z,.out
        jp m,.out
        ld e,a
        ld a,(V_NSPR)
        cp MAXSPR
        jr nc,.out
        inc a
        ld (V_NSPR),a
        ld a,l
        pop hl                          ; HL = x
        push bc
        ld c,a
        push de
        ld de,(V_ATT)
        ld a,l
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,(V_COL)
        or h
        ld (de),a
        inc de
        ld a,(V_PAT)
        inc a
        ld (V_PAT),a
        dec a
        srl a
        ld c,0x80
        jr nc,.ev
        ld c,0xC0                       ; N6
.ev:    or 0xC0                         ; visible, five bytes
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld (V_ATT),de
        pop de
        pop bc
        ld a,e                          ; lines
        call h_pat
        pop hl
        jr .n2
.out:   pop de
        pop hl
.next:
.n2:    inc hl
        inc bc
        ld a,(V_LEFT)
        dec a
        ld (V_LEFT),a
        jp nz,.p
        ret

; pattern BC to the port, its first A lines, the rest see-through. BC kept
h_pat:  push bc
        ld e,a
        ld a,c
        and 63
        ld h,a
        ld l,0
        srl h
        rr l                            ; x 128
        push hl
        ld a,c
        rlca
        rl b
        rlca
        rl b                            ; B = BC / 64
        ld a,b
        add a,PATPG
        nextreg HW_NR_MMU0 + 1,a
        pop hl
        ld a,h
        or HOOKSLOT1 / 256
        ld h,a
        ld a,e
        cp 16
        jr nc,h_pat_all
neg_cut:
        add a,a
        add a,a
        add a,a                         ; bytes
        ld d,a
        ld b,a
        ld c,SPORT
        otir
        ld a,128
        sub d
        ld b,a
        ld a,CLEAR
.c:     out (SPORT),a
        djnz .c
        pop bc
        ret
h_pat_all: ld bc,0x8000 + SPORT            ; not-address: 128 bytes to the pattern port
        otir
        pop bc
        ret

; ---- the sprites change ----
h_show: ld a,(V_NFIG)
        ld (V_SHOWN),a
        xor a
        ld (V_NFIG),a
        ld hl,NOTES
        ld (V_NOTE),hl
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_NSPR)
        ld d,a
        ld e,a
        or a
        jr z,.nb
        ld hl,ATT
        ld c,APORT
.b:     ld b,5
        otir
        dec d
        jr nz,.b
.nb:    ld a,(V_PREV)
        sub e
        jr c,.nh
        jr z,.nh
        ld d,a
        xor a
.h:     out (APORT),a
        out (APORT),a
        out (APORT),a
        out (APORT),a
        dec d
        jr nz,.h
.nh:    ld a,e
        ld (V_PREV),a
        ld a,(V_BACK)
neg_half:
        xor HALF
        ld (V_BACK),a
        ret

; ---- the wipe: the figures into the game's own picture, then sprites off ----
h_wipe: ld a,(V_SHOWN)
        or a
        ret z
        ld (V_CALLS),a
        ld hl,STACK_LOW
        ld de,KEEP
        ld bc,12
        ldir
        ld hl,NOTES
        ld (V_WPTR),hl
neg_paint:
.f:     ld hl,(V_WPTR)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        push af
        ld a,(hl)
        inc hl
        push af
        ld a,(hl)
        inc hl
        ld (.go + 1),a
        ld a,(hl)
        ld (.go + 2),a
        ld hl,(V_WPTR)
        ld a,NOTESZ
        add hl,a
        ld (V_WPTR),hl
        pop af
        ld h,a
        pop af
        ld l,a
        push hl
        ld hl,.back                     ; the plotters leave through this word
        ld (SITE_LOCAL_STACK_TOP - 4),hl
        pop hl
        ld (V_WSP),sp
        ld sp,SITE_LOCAL_STACK_TOP - 4
.go:    jp 0
.back:  ld sp,(V_WSP)
        ld hl,V_CALLS
        dec (hl)
        jr nz,.f
        ld hl,.copied
        ld (SITE_LOCAL_STACK_TOP),hl    ; the copier leaves through this word
        ld hl,SITE_LOCAL_COPY_SOURCE
        jp SITE_LOCAL_COPY_NEXT
.copied: ld sp,(V_WSP)
        ld hl,KEEP
        ld de,STACK_LOW
        ld bc,12
        ldir
        xor a
        ld (V_NSPR),a
        ld (V_NFIG),a
        ld h,a
        ld l,a
        ld (V_SUM),hl
neg_hide:
        jp h_show

; the plotters: low byte of the address, 1/64 lines a pair of lines (T / 3.5625), start 2 (less the hook's), width - 16, mirror
        ALIGN 64
        MACRO PLOT addr, pair, start, wide, flip
        db addr & 255, pair
        dw start - OVERFIG
        db wide, flip
        ENDM
PLOTS:  PLOT SITE_LOCAL_PLOT_R2, 47, 45, 0, 0
        PLOT SITE_LOCAL_PLOT_R3, 67, 51, 8, 0
        PLOT SITE_LOCAL_PLOT_R6, 128, 57, 32, 0
        PLOT SITE_LOCAL_PLOT_L2, 66, 42, 0, 8
        PLOT SITE_LOCAL_PLOT_L3, 91, 61, 8, 8
        PLOT SITE_LOCAL_PLOT_L6, 176, 59, 32, 8

        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- the alt ROM ----
        ORG ROM_ORG
        MACRO H_IN
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        ENDM
        MACRO H_OUT
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

e_fig:  H_IN
        HLIB_SPEED_IN V_SPD
        call h_fig
        jr nc,e_orig
        HLIB_SPEED_OUT_A V_SPD
        H_OUT
        jp SITE_LOCAL_FIGURE_DONE
; not in the tables: the game's own plot
e_orig: HLIB_SPEED_OUT_A V_SPD
        H_OUT
        push hl                         ; the return word, then the plotter, HL as it was
        ld hl,SITE_LOCAL_FIGURE_DONE
        ex (sp),hl
        push hl
        ld hl,(SITE_LOCAL_PLOTTER_VAR)
        ex (sp),hl
        ret

e_copy: H_IN
        HLIB_SPEED_IN_ABC V_SPD
        call h_copy
        HLIB_SPEED_OUT_A V_SPD
        H_OUT
        jp SITE_LOCAL_COPIER

e_show: H_IN
        HLIB_SPEED_IN_ABC V_SPD
        call h_show
        HLIB_SPEED_OUT_A V_SPD
        H_OUT
        ld hl,SITE_LOCAL_COPY_SOURCE
        jp SITE_LOCAL_COPY_NEXT

e_wipe: H_IN
        ld (V_WCOL),a
        HLIB_SPEED_IN_ABC V_SPD
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
        call hlib_pace_open
        ld a,(V_SHOWN)
        push af
        push ix                         ; the caller goes on with these after the wipe; the plotters and the copier use them
        push iy
        exx
        push hl
        push de
        exx
        call h_wipe
        exx
        pop de
        pop hl
        exx
        pop iy
        pop ix
        call hlib_pace_tick
        pop af
        ld hl,SITE_LOCAL_WIPE_WAIT
        or a
        jr z,.w
        ld de,(HLIB_V_PACE + 2)         ; lines used: 228 T each, 26 T a turn of the wipe's wait
        ld d,9
        mul d,e
        or a
        sbc hl,de
        jr c,.min
        jr nz,.w
.min:   ld hl,1
.w:     push hl
        exx
        pop bc                          ; the wait's count, in the set the wipe has it in
        exx
        HLIB_SPEED_OUT_A V_SPD
        ld a,(V_WCOL)
        H_OUT
        call SITE_LOCAL_COLOURS
        ld hl,HW_SCREEN
        ld de,SITE_LOCAL_WIPE_LAST
        ld c,SITE_LOCAL_WIPE_COUNT
        exx
        jp SITE_LOCAL_WIPE_LOOP
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x4B,CLEAR      ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; the first sprite palette, counting up
        nextreg 0x40,0
        nextreg HW_NR_MMU0 + 1,PALPG
        ld hl,HOOKSLOT1 + PALOFF
        ld b,0
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg HW_NR_MMU0 + 1,ROMPG
        nextreg 0x1C,2          ; the sprites' clip window: the game's
        nextreg 0x19,VIEW_X1
        nextreg 0x19,VIEW_X2
        nextreg 0x19,VIEW_Y1
        nextreg 0x19,VIEW_Y2
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
setup_end:
PALPG   EQU PATPG + 9
PALOFF  EQU 0x1F00      ; not-address: the 256 colours, at the end of the patterns' last page

        SAVEBIN "turbo_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "turbo_page.bin",0,page_end
        SAVEBIN "turbo_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

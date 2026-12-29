; Paperboy (Elite Systems 1986, 48K) - every moving figure of the street as hardware sprites (games/paperboy.md).
; Every game address is a SITE_* name (docs/sites/paperboy.json); hardware values are HW_* names.
; The game draws a pass into a back buffer (25 bytes x 128 rows, the lowest row first) with two masked plotters, copies 22 x 120
; of it to the window and takes the figures out again at the start of the next pass. All of that still runs but the copy. The patch:
; - e_plot (the 24 x 24 plotter) and e_paper (the papers' CALL of the 8 x 8 one): the first figure since the last copy saves the
;   window's part of the buffer (the street without figures); the figure's picture and place are noted, the game draws on;
; - e_copy (in place of the copy): waits until the beam is outside the window, sets the sprites in one burst and shows the saved
;   street, then waits out the original's time (lib/hlib_pace.asm: the game waits for no frame);
; - what the game draws into the street for good and what was a figure (one that was hit: e_plot by its caller; a paper that landed:
;   e_land) keeps its colour: a second list, moved by e_scroll with the street, behind the others; a sign or a patch drawn over it
;   (e_plot by its caller, e_patch) and the cleared buffer (e_clear) end it.
; Stubs in the alt ROM image at ROM_ORG; the work in the state page at slot 0 while a hook runs (interrupts are off at every site).
; The hooks use their own stack. The patterns are sent once, at the start.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
PATPG   EQU 26          ; not-address: the first of the two pages of patterns
WX1     EQU 8           ; not-address: the window on the screen
WX2     EQU 183         ; not-address
WY1     EQU 64          ; not-address
WY2     EQU 182         ; not-address: its last line never shows a figure
ROWS    EQU 120         ; not-address
COLS    EQU 22          ; not-address: bytes a row
STRIDE  EQU 25          ; not-address: bytes a row of the buffer
XBIAS   EQU 40          ; not-address: sprite x of the plotter's x 0
YBASE   EQU 216         ; not-address: sprite y of a 24-line picture's first line, plus the plotter's row
MAXFIG  EQU 14          ; not-address: a pass draws at most 9
MAXLIE  EQU 10          ; not-address
KPAPER  EQU 48          ; not-address: table index of the four pictures of a paper
KNONE   EQU 63          ; not-address: an index without tiles
LAST    EQU 0x90        ; not-address: the plotters draw only rows 25-143
FIRST   EQU 25          ; not-address
; state page
FTAB    EQU 0x0700      ; not-address: 64 pointers, then per picture: tiles, 5 bytes each: x, y, attributes 2 (the figure's palette), 3, 4 (the build writes them)
SPATT   EQU 0x0B00      ; not-address: 5 bytes a sprite
SPMAX   EQU 96          ; not-address
FIGS    EQU 0x0D00      ; not-address: MAXFIG x 4: index, sprite x of its column 0, row, 0
LIES    EQU 0x0D40      ; not-address: MAXLIE x 4: the same
V_SPD   EQU 0x0D80
V_SP    EQU 0x0D82      ; 2: the game's stack
V_N     EQU 0x0D84      ; figures noted since the last copy
V_NL    EQU 0x0D85      ; figures lying in the street
V_CNT   EQU 0x0D86      ; sprites made
V_PREV  EQU 0x0D87      ; sprites shown
V_OWE   EQU 0x0D88      ; 2: the hooks' time since the last copy, 1/16 lines
V_KEY   EQU 0x0D8A      ; 4: the figure being noted
V_SZ    EQU 0x0D8E      ; its size
HLIB_V_R EQU 0x0D90     ; not-address: 3
HLIB_V_PACE EQU 0x0DA0  ; not-address: 26 bytes
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
SAVED   EQU 0x0E00      ; not-address: ROWS x COLS: the street without figures, the window's top row first
PAL     EQU 0x1900      ; not-address: 16 palettes of 16 colours, one a figure kind: 1 body, 2 inside, 3 outline, 4-15 free for painting
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; R as the original leaves it: deltas mod 128, measured by the verifier
D_PLOT  EQU 0x69           ; not-address
D_PAPER EQU 0x6A           ; not-address
D_LAND  EQU 0x6A           ; not-address
D_PATCH EQU 0x6A           ; not-address
D_MOVE  EQU 0x69           ; not-address
D_CLEAR EQU 0x69           ; not-address
D_COPY  EQU 0x3E           ; not-address
; time, 1/16 lines (14 T) at the caller's clock
TGT16   EQU 4510        ; not-address: the original's copy with its waits (64,300 T) less the rest of what the hooks cost, by the emulator
KCOPY   EQU 40          ; not-address: e_copy's own way in and out
KFIG    EQU 60          ; not-address: a noted figure
KSAVE   EQU 470         ; not-address: the save
KOTHER  EQU 40          ; not-address: any other hook

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
; HL = the time a hook took: added to what the next copy gives back
owe:    ld de,(V_OWE)
        add hl,de
        ld (V_OWE),hl
        ret

; a 24 x 24 picture: B = x, C = row, HL = its offset (0x90 a picture) -> V_KEY; the size
key24:  ld a,h
        cp 0x16                 ; not-address: past the last picture
        jr nc,.no
        ld a,l
        rlca
        ld a,h
        rla                     ; offset / 128: a number of its own for each picture
        jr .k
.no:    ld a,KNONE
.k:     ld e,24
        jr key
; a paper: L = its offset, 16 a picture
key8:   ld a,l
        rrca
        rrca
        rrca
        rrca
        and 3
        add a,KPAPER
        ld e,8
key:    ld hl,V_KEY
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld (hl),c
        ld a,e
        ld (V_SZ),a
        ret

; e_plot's work: the caller tells what the picture is
h_plot: call key24
        ld hl,(V_SP)            ; the return address of the plotter's CALL
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_LOCAL_HIT_CALL + 3
        or a
        sbc hl,de
neg_lie: jp z,h_lies
        ld hl,SITE_LOCAL_SIGN_A_CALL + 3
        or a
        sbc hl,de
        jp z,h_over
        ld hl,SITE_LOCAL_SIGN_B_CALL + 3
        or a
        sbc hl,de
        jp z,h_over
        ld hl,SITE_LOCAL_SIGN_C_CALL + 3
        or a
        sbc hl,de
        jp z,h_over
h_note: ld a,(V_N)
        or a
neg_save: call z,h_save         ; the first figure since the last copy: the buffer is the bare street
        ld hl,KFIG
        call owe
        ld a,(V_N)
        cp MAXFIG
        ret nc
        ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        add a,a
        ld l,a
        ld h,FIGS >> 8
        ld de,(V_KEY)           ; E = index, D = x
        ld a,d
        cp 176                  ; not-address: past the window's right edge
        jr c,.in
        ld e,KNONE
.in:    ld (hl),e
        inc l
        add a,XBIAS
        ld (hl),a
        inc l
        ld a,(V_KEY + 2)
        ld (hl),a
        ret

h_over: ld hl,KOTHER
        call owe
; the lying figures the new picture (V_KEY, V_SZ) touches go: something else stands there now
over:   ld a,(V_NL)
        or a
        ret z
        ld c,a
        ld hl,LIES
        ld de,LIES
.l:     ld a,(hl)               ; B = the lying one's size
        ld b,24
        cp KPAPER
        jr c,.s
        ld b,8
.s:     push bc
        push de
        ld a,(V_SZ)
        ld c,a
        inc l
        ld a,(V_KEY + 1)
        cp 216                  ; not-address: x + XBIAS would not fit: nothing lies there
        jr nc,.keep
        add a,XBIAS
        sub (hl)
        call near
        jr nc,.keep
        inc l
        ld a,(V_KEY + 2)
        sub (hl)
        dec l
        call near
        jr nc,.keep
        dec l
        pop de
        pop bc
        ld a,(V_NL)
        dec a
        ld (V_NL),a
        jr .n
.keep:  dec l
        pop de
        pop bc
        ld a,(hl)               ; moved up
        ld (de),a
        inc l
        inc e
        ld a,(hl)
        ld (de),a
        inc l
        inc e
        ld a,(hl)
        ld (de),a
        dec l
        dec l
        inc e
        inc e
.n:     ld a,l
        add a,4
        ld l,a
        dec c
        jr nz,.l
        ret
; A, F = new - old: carry when the two stretches meet; B = the old one's size, C = the new one's
near:   jr c,.neg
        cp b
        ret
.neg:   neg
        cp c
        ret

; the picture (V_KEY) is drawn into the street for good and was a figure: it keeps its colour
h_lies: call over
        ld hl,KOTHER
        call owe
        ld a,(V_SZ)
        ld b,a
        ld a,LAST + 1
        sub b
        ld b,a
        ld a,(V_KEY + 2)
        cp FIRST
        ret c                   ; only one that is whole
        cp b
        ret nc
        ld a,(V_KEY + 1)
        cp 176                  ; not-address: as above
        ret nc
        ld a,(V_NL)
        cp MAXLIE
        ret nc
        ld l,a
        inc a
        ld (V_NL),a
        ld a,l
        add a,a
        add a,a
        add a,LIES & 0xFF
        ld l,a
        ld h,LIES >> 8
        ld de,(V_KEY)
        ld (hl),e
        inc l
        ld a,d
        add a,XBIAS
        ld (hl),a
        inc l
        ld a,(V_KEY + 2)
        ld (hl),a
        ret

; the street has moved by the game's step: left and down
h_move: ld hl,KOTHER
        call owe
        ld a,(V_NL)
        or a
        ret z
        ld b,a
        ld c,0                  ; how many stay
        ld hl,LIES
        ld de,LIES
.l:     push bc
        ld a,(hl)
        ld c,24
        cp KPAPER
        jr c,.s
        ld c,8
.s:     ld (de),a
        ld a,(SITE_LOCAL_STEP)
        ld b,a
        inc l
        inc e
        ld a,(hl)
        sub b
        ld (de),a
        jr c,.out
        add a,c
        jr c,.ok
        cp XBIAS + 1
        jr c,.out               ; past the left edge
.ok:    inc l
        inc e
        ld a,(hl)
        sub b
        ld (de),a
        jr c,.out2
        add a,c
        cp FIRST + 1
        jr c,.out2              ; below the window
        inc l
        inc e
        inc l
        inc e
        pop bc
        inc c
        jr .n
.out:   inc l
        inc e
.out2:  inc l
        inc l
        dec e
        dec e
        pop bc
.n:     djnz .l
        ld a,c
        ld (V_NL),a
        ret

; the window's part of the buffer, top row first
h_save: ld hl,KSAVE
        call owe
        HLIB_SPEED_IN_ABC V_SPD
        call h_grab
        HLIB_SPEED_OUT_A V_SPD
        ret
h_grab: ld hl,SITE_BUFFER_BASE + (ROWS - 1) * STRIDE
        ld de,SAVED
        ld a,ROWS
.r:     DUP COLS
        ldi
        EDUP
        ld bc,-(COLS + STRIDE)
        add hl,bc
        dec a
        jp nz,.r
        ret

; both lists -> SPATT: the lying ones first (behind), then this pass's in the game's order
h_make: ld de,SPATT
        ld b,0                  ; sprites
        ld hl,LIES
        ld a,(V_NL)
neg_lies: call .list
        ld hl,FIGS
        ld a,(V_N)
        call .list
        ld a,b
        ld (V_CNT),a
        ret
.list:  or a
        ret z
.f:     push af
        ld a,b
        cp SPMAX - 9            ; not-address: room for the largest picture
        jr nc,.next
        push hl
        ld a,(hl)
        inc l
        ld c,(hl)               ; x
        inc l
        ld l,(hl)               ; row
        push af
        ld a,l
        cp LAST
        jr nc,.hid
        cp 2
        jr c,.hid
        ld a,YBASE
        sub l
        ld (.y),a
        pop af
        add a,a
        ld l,a
        ld h,FTAB >> 8
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,(hl)
        inc hl
        or a
        jr z,.none
.t:     push af
        ld a,(hl)
        inc hl
        add a,c
        ld (de),a
        inc de
.y EQU $ + 1
        ld a,0
        add a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        inc b
        pop af
        dec a
        jr nz,.t
.none:  pop hl
        jr .next
.hid:   pop af
        pop hl
.next:  ld a,l
        add a,4
        ld l,a
        pop af
        dec a
        jr nz,.f
        ret

; SPATT to the sprites in one burst, those shown before and not now off
h_commit:
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_CNT)
        ld e,a
        or a
        ld bc,0x0057            ; not-address: the attribute port, counting up
        jr z,.off
        ld hl,SPATT
.w:     ld b,5
        otir
        dec a
        jr nz,.w
.off:   ld a,(V_PREV)
        sub e
        jr c,.d
        jr z,.d
        ld b,a
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a               ; not visible, no fifth byte
        djnz .h
.d:     ld a,e
        ld (V_PREV),a
        ret

; until the beam is outside the window and far enough before it: from there the sprites and the rows from the top down are
; written ahead of it
h_zone: ld de,0
.p:     call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp WY2 + 2
        ret nc
        cp WY1 - 8
        ret c
        dec de
        ld a,d
        or e
        jr nz,.p                ; an emulator without a line counter: not for ever
        ret

; the saved street to the window
h_show: ld hl,SAVED
        ld de,SITE_LOCAL_WINDOW_TOP
        ld a,ROWS
.r:     push af
        DUP COLS
        ldi
        EDUP
        ld a,e
        sub COLS
        ld e,a
        inc d
        ld a,d
        and 7
        jr nz,.n
        ld a,e
        add a,32
        ld e,a
        jr c,.n
        ld a,d
        sub 8
        ld d,a
.n:     pop af
        dec a
        jp nz,.r
        ret

h_copy: call hlib_pace_open
        ld a,(V_N)
        or a
        jr nz,.list
        call h_grab             ; no figure since the last copy: the buffer itself
.list:  call h_make
neg_zone: call h_zone
neg_commit: call h_commit
        call h_show
        call hlib_pace_tick
        xor a
        ld (V_N),a
        ld de,(V_OWE)
        ld hl,0
        ld (V_OWE),hl
        ld hl,TGT16 - KCOPY
        or a
        sbc hl,de
        jr nc,.w
        ld hl,0
.w:     ld a,(V_SPD)
        jp hlib_pace_wait

h_clear: xor a
        ld (V_NL),a
        ret

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG 0x3920              ; not-address: free ROM bytes above 0x3900-0x391F
        MACRO ENTER
        nextreg HW_NR_MMU0,STATE
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
        ENDM
        MACRO LEAVE delta
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ENDM

; the 24 x 24 plotter: HL = the picture, B = x, C = its lowest row
e_plot: ENTER
neg_plot:
        call h_plot
        LEAVE D_PLOT
        ld de,SITE_GFX_TABLE
        jp SITE_PLOTTER_ENTRY + 3

; a paper in the air
e_paper: ENTER
        call key8
neg_paper:
        call h_note
        LEAVE D_PAPER
        jp SITE_LOCAL_PAPER_PLOTTER

; a paper that landed: drawn into the street for good
e_land: ENTER
        call key8
        call h_lies
        LEAVE D_LAND
        jp SITE_LOCAL_PAPER_PLOTTER

; a piece of the street drawn new (a broken window, a letter box)
e_patch: ENTER
        call key8
        call h_over
        LEAVE D_PATCH
        jp SITE_LOCAL_PAPER_PLOTTER

; the street has moved
e_move: ENTER
        call h_move
        LEAVE D_MOVE
        ld a,(SITE_LOCAL_SCROLLED)
        ret

; the buffer is about to be cleared
e_clear: ENTER
neg_clear:
        call h_clear
        LEAVE D_CLEAR
        ld hl,SITE_BUFFER_BASE
        ret

; the copy
e_copy: ENTER
        HLIB_SPEED_IN V_SPD
        call h_copy
        HLIB_SPEED_OUT_A V_SPD
        ld hl,(V_SP)
        ld (SITE_LOCAL_SAVED_SP),hl
        ld a,D_COPY
        call hlib_r_set
        HLIB_R_OUT
        pop hl
        pop hl
        pop bc
        pop hl
        ld hl,END_AF
        push hl
        pop af
        ld hl,END_HL
        ld de,END_DE
        ld b,0
        ld sp,(V_SP)
        nextreg HW_NR_MMU0,ROMPG
        ret
; what the original's copy leaves: its last row's pointers
END_AF  EQU 0xF788      ; not-address: A and F after the last row
END_DE  EQU SITE_BUFFER_BASE + ROWS * STRIDE - STRIDE - 1       ; not-address
END_HL  EQU SITE_BUFFER_BASE + ROWS * STRIDE + COLS - 1         ; not-address
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        nextreg HW_NR_MMU0 + 1,STATE
        ld hl,0x2000 + PAL      ; not-address: the palettes are data of the build: a paint file changes them
        ld b,0
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PATPG
        call .page
        ld a,PATPG + 1
        call .page
        nextreg HW_NR_MMU0 + 1,ROMPG
        nextreg 0x1C,2          ; the sprites' clip window: the window
        nextreg 0x19,WX1
        nextreg 0x19,WX2
        nextreg 0x19,WY1
        nextreg 0x19,WY2
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
.page:  nextreg HW_NR_MMU0 + 1,a
        ld hl,0x2000            ; not-address: slot 1
        ld d,32
        ld bc,0x005B            ; not-address: the pattern port
.b:     otir
        dec d
        jr nz,.b
        ret
setup_end:

        SAVEBIN "pboy_rom.bin",0x3920,rom_end-0x3920
        SAVEBIN "pboy_page.bin",0,page_end
        SAVEBIN "pboy_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

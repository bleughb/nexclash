; Spellbound (Mastertronic, 1985, 48K) - Magic Knight as two hardware sprites OVER the game's XOR pixels (overlay).
; The Knight plotter (plotter.entry) XORs the old image out and the new one in (16 x 32 pixels, frame 0 blank) and,
; before that, calls the attribute painter (attr.writer), which gives the cells under him his colour: the clash.
; Every pixel write stays. The painter still runs, but its one store is three NOPs (local.painter.store), so his
; colour never reaches the screen. The hook at the painter call (local.knight.paintcall + 2) shows the new frame as
; sprites 0 (top half) and 1 (bottom half) at the new place, in the ink of his record's colour, then continues into
; the painter exactly when the game would. Frame 0, or a record whose mask is 0xFF (the game does not paint: the
; figure takes the cells' own colours), hides both sprites and leaves the figure to the screen.
; The Knight's own pixels never reach the ULA: the plotter's ten screen stores are turned into compares of the same
; length and time (local.plot.store.a/b/c), so only the sprites show him and nothing of him lags behind them.
; Writers that would replace his pixels end the sprites until his next plot: the room builder (local.room.reset: always) and a
; window's frame and clear when the window's cells meet his (approved default 5).
; The hook lives in alt ROM image 1 (no RAM but the stack), 28 MHz inside, the caller's speed kept on the stack.
; Pattern cache (2026-12-20, pace): the start-up uploads frames 1-32 of the game's graphics table once, frame f as pattern
; slot f, so a plot only selects slot f (no upload a plot). A window's cut-out goes into a spare slot (0 or SPARE, by turns,
; never the one on show) and the sprites are switched to it; his next plot selects his frame's slot again.
; It starts after 0x39FF / 0x3A00: the game runs IM 2 with I = 0x39 and reads its vector there (0xFF, 0xFF).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

NEWX    EQU SITE_LOCAL_PLOT_SCRATCH+0x23   ; not-address: offsets in the plotter's work area
NEWY    EQU SITE_LOCAL_PLOT_SCRATCH+0x24
COLOUR  EQU SITE_LOCAL_PLOT_SCRATCH+0x29
MASK    EQU SITE_LOCAL_PLOT_SCRATCH+0x2A
NFRAME  EQU SITE_FIGURE_TABLE+3 ; the frame wanted, record 0
KX      EQU SITE_FIGURE_TABLE   ; where his pixels are now: x, then y
KY      EQU SITE_FIGURE_TABLE+1
WINBOX  EQU SITE_LOCAL_WINDOW_BOX
SHOWN   EQU SITE_FIGURE_TABLE+2 ; the frame on the screen, record 0
ATTR_T  EQU HW_SYSVARS+0x8F      ; not-address: the system variable's offset (the name HW_ATTR_T is cut short by the HW_ATTR define)
COVER   EQU SITE_LOCAL_HOOK_STATE ; the hooks' own two bytes: his cells that windows have
ROWS    EQU 32                  ; not-address: pixel rows of a frame (2 bytes each)
ROM_ORG EQU 0x3A01              ; not-address: the alt ROM image's free span after the IM 2 vector bytes
NFR     EQU 33                  ; not-address: frames in the graphics table (0 blank, 1-32 cached as slots 1-32)
SPARE   EQU 33                  ; not-address: the second spare pattern slot for window cut-outs (the first is slot 0)

        ORG ROM_ORG
; ---- local.knight.paintcall + 2: CALL NZ,painter -> CALL e_pt (Z = the game skips the painter) ----
e_pt:   push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(NFRAME)
        or a
        jr z,pt_hide            ; frame 0 is blank
neg_skip:
        call show
        jr pt_out
pt_hide:
neg_hide:
        call hide_sprites
pt_out: pop af                  ; HLIB_SPEED_OUT_SP, written out for the negative control's label
neg_spd: nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af                  ; the flags of the game's CP 255
        jp nz,SITE_ATTR_WRITER  ; as the game: the painter returns to the plotter
        ret

; A = frame (not 0). Pattern slot A (256 bytes: two 4-bit halves, cached at start-up) = the whole frame, sprites 0 and 1
; at (NEWX, NEWY). No window is over him from here: COVER cleared.
show:   ld hl,0
        ld (COVER),hl
        ld de,(COLOUR)          ; E = colour, D = mask
        ld a,e                  ; palette offset = ink + 8 x BRIGHT (his own, or the cell's when the mask keeps it)
        bit 6,d
        jr z,.b
        call cellat
        ld a,(hl)
.b:     and 0x40
        rrca
        rrca
        rrca
        ld c,a
        ld a,e
        and 7
        or c
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; C = palette offset << 4
        ld a,(NEWX)
        add a,32
        ld e,a
        ld a,0
        adc a,0
        or c
        ld d,a                  ; D = attribute 2 (palette offset, x bit 8), E = attribute 0
        xor a
        ld h,a                  ; H = sprite, L = rows down
        ld l,a
        call spr
        inc h
        ld l,16
spr:    ld a,h
        nextreg 0x34,a
        ld a,e
        nextreg 0x35,a
        ld a,d
        nextreg 0x37,a
        ld a,(NEWY)
neg_y:  add a,32
        ld b,a
        ld a,0
        adc a,0
        ld c,a
        ld a,b
        add a,l
        ld b,a
        ld a,c
        adc a,0                 ; y bit 8
        ld c,a
        ld a,b
        nextreg 0x36,a
        ld a,(NFRAME)
neg_slot:
        or 0xC0                 ; visible, attribute 4 used, pattern slot = the frame (the cache)
        nextreg 0x38,a
        ld a,h                  ; sprite 1: the second half of the pattern (N6)
        rrca
        rrca
        or 0x80                 ; 4-bit pattern
        or c
        nextreg 0x39,a
        ret

; A = frame, D = pattern slot: slot D = the frame less the cells in HL' (COVER's layout: bit 3 x row + column, from the
; cell of his record's place (KX, KY); a set bit = a window has that cell; bit 15 is not a cell). BC', DE', HL' used.
upl:    ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,SITE_GFX_TABLE
        add hl,bc
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,d
        out (c),a
        ld b,ROWS
.r:     ld a,(KY)
        sub b                   ; ROWS is 4 cells: (KY + row) & 7
        and 7
        jr z,.n                 ; a new cell row
        ld a,b
        cp ROWS
        jr nz,.k
.n:     call nmask
.k:     exx
        ld a,d
        exx
        and (hl)
        ld e,a
        call pix4
        inc hl
        exx
        ld a,e
        exx
        and (hl)
        ld e,a
        call pix4
        inc hl
        djnz .r
        ret

; The next cell row's three bits from HL' -> D', E' = the pixels of his 16 kept in that row
nmask:  exx
        ld a,l
        rra
        sbc a,a
        ld d,a
        ld a,l
        rra
        rra
        sbc a,a
        ld e,a
        ld a,l
        rra
        rra
        rra
        sbc a,a
        ld c,a                  ; D', E', C' = 0xFF where the window has the column
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,(KX)
        and 7
        jr z,nm_s
        ld b,a
nm_l:   sla c                   ; the 24 bits moved to his 16 pixels
        rl e
        rl d
        djnz nm_l
nm_s:   ld a,d
neg_wm: cpl
        ld d,a
        ld a,e
        cpl
        ld e,a
        exx
        ret

; HL = attribute address of the cell at (NEWX, NEWY)
cellat: ld a,(NEWY)
        and 0xF8
        ld l,a
        ld h,HW_ATTR >> 10
        add hl,hl
        add hl,hl
        ld a,(NEWX)
        rrca
        rrca
        rrca
        and 31
        or l
        ld l,a
        ret

hide_sprites:   nextreg 0x34,0          ; no register and no flag is used: callable from any hook
        nextreg 0x38,0
        nextreg 0x34,1
        nextreg 0x38,0
        ret

; ---- local.room.reset: LD (shown),A displaced. A new room is about to be built over him: his sprites end here
; (the original's old image goes as the scenery is drawn; his first plot in the new room shows them again) ----
e_rb:
neg_rb: call hide_sprites
neg_disp:
        ld (SHOWN),a
        jp SITE_LOCAL_ROOM_RESET+3

; ---- local.window.frame: LD (ATTR_T),A displaced. The frame's box is the whole window; the clear that follows
; (local.window.clear, not patched) takes the same box less its border ----
e_wf:   call wtest
        ld (ATTR_T),a
        jp SITE_LOCAL_WINDOW_FRAME+3

; The window box (cells, inclusive) against the Knight's 16 x 32 pixels at his record's place: sprites hidden when
; they meet: wmask takes the window's cells out of his pattern. Every register and flag kept.
wtest:  push af
        push bc
        push hl
        ld hl,(WINBOX)          ; L = left column, H = top row
        ld bc,(WINBOX+2)        ; C = right column, B = bottom row
        call btest
        pop hl
        pop bc
        pop af
        ret

; L, H = left column, top row; C, B = right column, bottom row. Uses A and the flags.
btest:
        ld a,(KX)
        rrca
        rrca
        rrca
        and 31                  ; his first column
        cp c
        jr z,wt_c
        jr nc,wt_no               ; right of the box
wt_c:   ld a,(KX)
        add a,15
        rra
        srl a
        srl a                   ; his last column (9-bit x + 15)
        cp l
        jr c,wt_no                ; left of the box
        ld a,(KY)
        rrca
        rrca
        rrca
        and 31                  ; his first row
        cp b
        jr z,wt_r
        jr nc,wt_no               ; below the box
wt_r:   ld a,(KY)
        add a,31
        rra
        srl a
        srl a                   ; his last row
        cp h
        jr c,wt_no                ; above the box
neg_wh: call wmask
wt_no:  ret

; The window L, H (left column, top row) to C, B (right column, bottom row) meets him: its cells join COVER and his
; pattern goes up again without the pixels in COVER's cells, as the original's windows replace them and leave the rest
; of him (a second window over the first keeps the first's cells out). Nothing when no frame is on the screen (the
; room builder has ended his sprites). 28 MHz for the upload, the caller's speed back. A, BC, HL used.
wmask:  ld a,(SHOWN)
        or a
        ret z
        push de
        ld a,(KX)
        rrca
        rrca
        rrca
        and 31
        ld d,a                  ; his first column
        ld e,0
        call wm_col
        rr e
        call wm_col
        rr e
        call wm_col
        rr e
        ld a,e
        rlca
        rlca
        rlca
        ld e,a                  ; bits 0-2: the window has his column 0-2
        ld a,(KY)
        rrca
        rrca
        rrca
        and 31
        add a,4
        ld d,a                  ; the row of his fifth cell row
        ld c,h                  ; top row
        ld hl,1                 ; the 1 ends the loop after five rows
wm_r:   add hl,hl
        add hl,hl
        add hl,hl
        ld a,d
        cp c
neg_row:
        jr c,wm_o               ; above the box
        ld a,b
        cp d
        jr c,wm_o               ; below it
        ld a,l
        or e
        ld l,a
wm_o:   dec d
        bit 7,h
        jr z,wm_r
        res 7,h
neg_acc:
        ld de,(COVER)           ; the cells earlier windows have; bit 15: the spare slot SPARE is on show (else slot 0)
        ld a,l
        or e
        ld l,a
        ld a,h
        or d
        ld h,a
        ld a,d
        or e
        jr z,wm_f               ; no window before: his frame's slot is on show, slot 0 is free
        ld a,h
        xor 0x80                ; a window before: the other spare
        ld h,a
wm_f:   ld (COVER),hl
        exx
        push bc
        push de
        push hl
        ld hl,(COVER)
        exx
        HLIB_SPEED_IN_SP
        ld a,(SHOWN)
        ld d,a
neg_spare:
        ld a,(COVER+1)
        rla
        sbc a,a
        and SPARE
        ld d,a                  ; D = the spare slot not on show
        ld a,(SHOWN)
        call upl
        ld a,d
        or 0xC0                 ; visible, attribute 4 used, the spare slot
        nextreg 0x34,0
neg_sw: nextreg 0x38,a
        nextreg 0x34,1
        nextreg 0x38,a
        pop af                  ; HLIB_SPEED_OUT_SP
        nextreg 0x07,a
        exx
        pop hl
        pop de
        pop bc
        exx
        pop de
        ret

; column D in L..C -> carry; D + 1
wm_col: ld a,d
        inc d
        cp l
        jr c,wm_z
        ld a,c
        inc a
        cp d
        ccf
        ret
wm_z:   or a
        ret

; E = 8 pixels -> 4 pattern bytes (value 1 = ink)
pix4:   call pix2
        call pix2
        call pix2
pix2:   xor a
        sla e
        jr nc,pix_a
neg_pix:
        ld a,0x10
pix_a:  sla e
        jr nc,pix_b
        inc a
pix_b:  out (0x5B),a            ; not-address: the sprite pattern port
        ret
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
GPAGE   EQU (SITE_GFX_TABLE - 0xC000) >> 13         ; not-address: the 8K page of the 48K RAM's 0xC000-0xFFFF holding the table
GWIN    EQU 0x6000 + ((SITE_GFX_TABLE + 64) & 0x1FFF) ; not-address: frame 1 of the table with that page at MMU slot 3
        ASSERT (SITE_GFX_TABLE >> 13) == ((SITE_GFX_TABLE + NFR * 64 - 1) >> 13)
        ASSERT SITE_GFX_TABLE >= 0xC000      ; not-address: the 48K RAM's top 16K (pages 0 and 1)
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  ld bc,HW_PORT_SPRITE_SLOT       ; pattern slot 0 zero (the first spare)
        xor a
        out (c),a
        ld b,a
.q:     out (0x5B),a            ; not-address: the sprite pattern port
        djnz .q
; the cache: frames 1-32 of the game's own graphics table as pattern slots 1-32, once (the game never writes the table:
; the verify compares the slot with the table at every plot). The table's page is mapped at slot 3 for the copy, then
; slot 3 gets back what the stub had there.
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x53               ; not-address: NextReg MMU slot 3
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x53,GPAGE
        ld bc,HW_PORT_SPRITE_SLOT
neg_cache:
        ld a,1
        out (c),a               ; slot 1; the uploads run on through the slots
        ld hl,GWIN
.f:     ld e,(hl)
        inc hl
        ld c,4                  ; 4 pattern bytes a graphics byte (value 1 = ink)
.p:     xor a
        sla e
        jr nc,.a
        ld a,0x10
.a:     sla e
        jr nc,.b
        inc a
.b:     out (0x5B),a            ; not-address: the sprite pattern port
        dec c
        jr nz,.p
        ld a,l
        cp low (GWIN + (NFR - 1) * 64)
        jr nz,.f
        ld a,h
        cp high (GWIN + (NFR - 1) * 64)
        jr nz,.f
        pop af
        nextreg 0x53,a
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; offset n, index 1 = Spectrum colour n (BRIGHT n >= 8)
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sb_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "sb_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

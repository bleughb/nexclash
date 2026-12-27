; Jason's Gem (48K) - every moving figure as hardware sprites over the game's own screen (games/jasons_gem.md).
; Every game address is a SITE_* name (docs/sites/jasons_gem.json). Overlay: the game's plotters still draw the
; screen exactly as the original (no store is changed), and the figure's sprites cover it:
; - b_f8 / b_f16 / b_f32 (the three callers of the overwrite plotter): one figure each (the game keeps ONE record of each kind,
;   whatever routine draws it: a place of its own per calling site left a second man standing where the first routine drew him);
; - b_x (the four draws of the XOR plotter): object A or B by the calling site. The two erases are not hooked: a draw always
;   follows, so the sprite stays until it moves (no blink between them);
; - b_clr (the screen clears the game can reach with a figure shown): every figure hidden;
; - b_off (the man's rows wiped at the end of his last walk): the man hidden.
; Patterns: 4-bit, all pictures of the game made once at build time (nexclash/jasons_gem.py, set_art), uploaded by the setup and
; never written again: a hook writes sprite attributes only. Entries 1 ink, 2 inside, 3 outline (1 pixel up, down, left, right);
; 4-15 are free for paint. LIB says where the patterns of a graphic address are and where its box begins; a graphic that is not in
; it shows no sprite (the game's own drawing stays on the screen).
; Depth: the figure drawn last is in front: each draw moves its figure to the top hardware numbers (ORD), the others keep their
; order below; the attributes are kept in a shadow table (SH, 4 sprites a figure) and written out in ORD order.
; Hooks run at 28 MHz and give the caller's speed back (HLIB_SPEED_*_SP).
; Memory (B2 redesign): every byte the hooks write lives in the hook page (the stub bank's upper 8K page), mapped at
; slot 0 only inside the hooks. The game's RAM holds only the site patches and the entry stubs (constant code in
; scratch.area, never written), so the game's memory stays the original's at every hook return.
; Interrupts stay as the game has them (IM 1, no DI anywhere). One taken while the hook page is at slot 0 lands on the
; page's 0x0038 (p_isr): it marks the interrupt pending (PEND, in the stubs) and returns with interrupts off, leaving R
; as it found it (its own M1s and the acknowledge taken back with LD R,A); the stub's exit (s_pend, the ROM at slot 0
; again, R already set) runs the ROM's IM 1 handler there by RST 0x38 (it ends with EI). R then counts the RST (as the
; acknowledge) and the handler as the original counts them, wherever in the hook the interrupt came: none is lost
; (card patch.isr-deferral).

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin (stub bank)
PAGE    EQU 21          ; not-address: z80tonex.STUB_PAGE_HI (hook_page_data), slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
PATPAGE EQU 22          ; not-address: the two 8K pages of patterns (extra bank 11)
SLOT5   EQU 5           ; not-address: the 48K's own page in slot 5
WINDOW  EQU 0xA000      ; not-address: slot 5, the patterns' window in the setup
F_MAN   EQU 0           ; the figures: the 8 x 16 man, the 16 x 16 lander, the 32 x 16 craft, the XOR pair
F_LANDER EQU 1
F_CRAFT EQU 2
F_XOR   EQU 3           ; and 4
NFIG    EQU 5
FSPR    EQU 4           ; sprites a figure (2 x 2 at most)
NPAT    EQU 78          ; not-address: patterns of all pictures
NPIC    EQU 37          ; not-address: pictures in LIB
FBYTES  EQU FSPR*5      ; 5 attribute bytes a sprite
A3_HID  EQU 0x40        ; not-address: attribute 3 of a hidden sprite (it still has its fifth byte)
PORT_SATTR EQU 0x57     ; not-address: sprite attribute port
PORT_SPAT EQU 0x5B      ; not-address: sprite pattern port
SCRATCH_LEN EQU 1536    ; not-address: bytes of scratch.area
SCR_HI  EQU 0x40        ; not-address: high byte of the pixel area's first byte
SCR_ROWS_HI EQU 0x18    ; not-address: the pixel area is 0x18 pages long
PAGE_LEN EQU 0x2000     ; not-address: one 8K page
ISR_K   EQU 10          ; not-address: p_isr's M1s (acknowledge + 6 + LD A,R) and the 3 after its LD R,A
; R deltas (mod 128; card patch.preserve-r, lib/hlib_r.asm): M1s the original runs from the site to the return point
; minus the hook's M1s through HLIB_R_IN and after HLIB_R_OUT's LD R,A; measured by the verifier (R compared).
D_PLOT  EQU 109         ; not-address: before a plot of the overwrite plotter's callers
D_X     EQU 111         ; not-address: before the XOR plotter
D_END   EQU 112         ; not-address: after a plot
D_CLR   EQU 110         ; not-address
D_OFF   EQU 110         ; not-address

        INCLUDE "lib/hlib_speed.asm"

; BIN / BOUT: the body's frame in the hook page. BIN keeps AF BC DE HL IX on the stack and the caller's speed above
; them (28 MHz from here); HL and DE are still the caller's after it. BOUT gives the speed back, sets the R the stub's
; HLIB_R_OUT writes, and returns every register as the caller had it.
; BPLOT: the same, but the CPU stays at 28 MHz for the game's own plotter, which the stub calls next; b_end (EOUT) then waits at the
; caller's speed for what is left of the original's time (PAD_*, 26 T a count) and gives the speed back: the rooms' main loop
; (0xBCBD) has no HALT, so a hook's time would slow the whole game down.
PAD_F8  EQU 450         ; not-address
PAD_F16 EQU 993         ; not-address
PAD_F32 EQU 1997        ; not-address
PAD_X   EQU 88          ; not-address
        MACRO BIN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        ENDM
        MACRO BPLOT pad,delta
        ld hl,pad
        ld (V_PAD),hl
        pop af                  ; HLIB_SPEED_IN_SP's: the caller's speed
        ld (V_SPD),a
        ld a,delta
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM
        MACRO EOUT delta
        push af
        push bc
        ld a,(V_SPD)
        nextreg 0x07,a
        ld bc,(V_PAD)
.w:     dec bc
        ld a,b
        or c
        jr nz,.w
        ld a,delta
        call hlib_r_set
        pop bc
        pop af
        ret
        ENDM
        MACRO BOUT delta
        HLIB_SPEED_OUT_SP
        ld a,delta
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM

; ---- the hook page (slot 0 inside the hooks) ----------------------------------------------------------------------
        ORG 0
page:   ds 0x38,0
neg_isr:
p_isr:  push af                 ; IM 1 lands here while the page is in: pending, R as it was before the acknowledge
        push bc
        ld a,2
        ld (PEND),a
        ld a,r                  ; R0 + 7: the acknowledge and the 6 M1s above
        ld b,a
        sub ISR_K
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a                  ; + 3 M1s to the interrupted code: R0
        pop bc
        pop af
        ret                     ; interrupts left off: s_pend runs the ROM handler, which ends with EI
HLIB_V_R:
        db 0,0,0                ; R at entry, R to set, A at the exit (lib/hlib_r.asm)
        INCLUDE "lib/hlib_r.asm"

; ---- the callers --------------------------------------------------------------------------------------------------
b_f8:   BIN
        ld hl,(SITE_LOCAL_FIG8_POS)
        ld de,(SITE_LOCAL_FIG8_GFX)
        ld a,(SITE_LOCAL_FIG8_BIT)
        ld c,a
        ld a,F_MAN
neg_f8: call figure
        BPLOT PAD_F8,D_PLOT

b_f16:  BIN
        ld hl,(SITE_LOCAL_FIG16_POS)
        ld de,(SITE_LOCAL_FIG16_GFX)
        ld a,(SITE_LOCAL_FIG16_BIT)
        ld c,a
        ld a,F_LANDER
neg_f16: call figure
        BPLOT PAD_F16,D_PLOT

b_f32:  BIN
        ld hl,(SITE_LOCAL_FIG32_POS)
        ld de,SITE_LOCAL_FIG32_GFX
        ld a,(SITE_LOCAL_FIG32_BIT)
        ld c,a
        ld a,F_CRAFT
neg_f32: call figure
        BPLOT PAD_F32,D_PLOT

b_x:    BIN                     ; HL screen byte, DE graphic; the calling site says which object
        push hl
        ld hl,17                ; the high byte of the site's return address: this push, speed, 5 pushes, the stub's call
        add hl,sp
        ld a,(hl)
        pop hl
        ASSERT high SITE_LOCAL_XOR_CALL2 = high SITE_LOCAL_XOR_CALL3 && high SITE_LOCAL_XOR_CALL5 = high SITE_LOCAL_XOR_CALL6
        cp high SITE_LOCAL_XOR_CALL5
        ld a,F_XOR
neg_xb: jr c,.a
        inc a
.a:     ld c,0x80               ; byte aligned
neg_fx: call figure
        BPLOT PAD_X,D_X

b_end:                          ; after the plot
spd_f8: EOUT D_END

b_clr:  BIN
        xor a
.f:     push af
        call hide_sprites
        pop af
        inc a
        cp NFIG
        jr c,.f
neg_clr: call flush
        BOUT D_CLR

b_off:  BIN
        ld a,F_MAN
        call hide_sprites
neg_off: call flush
        BOUT D_OFF

; ---- shared -------------------------------------------------------------------------------------------------------
figure:                         ; A = figure, HL = screen byte, C = start pixel bit, DE = graphic
        ld (V_F),a
        push hl
        call hide_sprites               ; its four sprites off; IX = its shadow
        pop hl
        ld a,h                  ; a place outside the pixel area (the game XORs off the screen too): hidden
        sub SCR_HI
        cp SCR_ROWS_HI
        jr nc,fig_end
        push hl
        ld hl,LIB
        ld b,NPIC
.s:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.hit
.n:     inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .s
        pop hl                  ; a graphic that is not in the library: hidden
        jr fig_end
.hit:   inc hl
        ex (sp),hl              ; HL = screen byte, the entry on the stack
        call pos                ; -> A = pixel x, D = pixel y
        pop hl
        ld c,(hl)               ; first pattern
        inc hl
        ld b,(hl)               ; the box's left + 32
        inc hl
        push af
        ld a,(hl)               ; the box's top + 32
neg_y:  add a,d
        ld (V_Y),a
        inc hl
        ld a,(hl)
        ld (V_S),a              ; bit 0: two columns, bit 1: two rows
        pop af
        ld l,a
        ld h,0
        ld e,b
        ld d,h
        add hl,de
        ex de,hl                ; DE = sprite x (9 bits)
        ld a,(V_Y)
        ld b,a
        call row
        ld a,(V_S)
        and 2
        jr z,fig_top
        ld a,b
        add a,16
        ld b,a
        call row
fig_top:
neg_top: call totop
fig_end: jp flush

row:    push de                 ; one or two sprites at DE, B from pattern C
        call spr
        ld a,(V_S)
        rrca
        jr nc,.one
        ld hl,16
        add hl,de
        ex de,hl
        call spr
.one:   pop de
        ret

spr:    ld (ix+0),e
        ld (ix+1),b
        ld a,d
        and 1
        ld (ix+2),a
        ld a,c                  ; 4-bit pattern C: N5-N0 = C / 2, N6 = bit 0
        srl a
        or 0xC0
        ld (ix+3),a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (ix+4),a
        inc c
        push de
        ld de,5
        add ix,de
        pop de
        ret

shadow:                         ; A = figure -> HL = its shadow attributes (FBYTES each)
        add a,a
        add a,a
        ld l,a
        add a,a
        add a,a
        add a,l
        ld hl,SH
        add a,l
        ld l,a
        ret nc
        inc h
        ret

hide_sprites:                   ; A = figure: its sprites off in the shadow; IX = the shadow. Keeps BC, DE
        call shadow
        push hl
        pop ix
        ld a,A3_HID
        ld (ix+3),a
        ld (ix+8),a
        ld (ix+13),a
        ld (ix+18),a
        ret

totop:  ld a,(V_F)              ; the figure drawn last: the top hardware numbers
        ld hl,ORD
        ld bc,NFIG
        cpir
        ld d,h
        ld e,l
        dec de
        ld a,b
        or c
        jr z,.t
        ldir
.t:     ld a,(V_F)
        ld (de),a
        ret

flush:  xor a                   ; every hardware sprite from the shadow, in ORD order
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld de,ORD
        ld b,NFIG
.f:     push bc
        ld a,(de)
        inc de
        call shadow
        ld bc,FBYTES<<8 | PORT_SATTR
        otir
        pop bc
        djnz .f
        ret

pos:                            ; HL screen byte, C start bit -> A = pixel x (0-255), D = pixel y
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,h
        and 7
        or b
        ld d,a
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        dec a
        ld b,8
.b:     inc a
        rlc c
        ret c
        djnz .b
        ret

; ---- state (the hook page only) -----------------------------------------------------------------------------------
V_F:    db 0
V_SPD:  db 0                    ; the caller's speed and the wait after the plot
V_PAD:  dw 0
V_Y:    db 0
V_S:    db 0
SH:                             ; shadow sprite attributes, FSPR sprites a figure: hidden
        DUP NFIG*FSPR
        db 0,0,0,A3_HID,0
        EDUP
ORD:                            ; hardware order -> figure (the last drawn on top)
        DUP NFIG, I
        db I
        EDUP
LIB:    ds NPIC*6,0             ; per picture: graphic address, first pattern, box left + 32, box top + 32, shape (set_art)
page_end:
        DISPLAY "page end ", /H, page_end
        ASSERT page_end <= PAGE_LEN
        SAVEBIN "hooks_page.bin", page, page_end - page

; ---- the entry stubs (game RAM, scratch.area: constant code, never written) ---------------------------------------
; Each: slot 0 = the hook page, R latched, the body (keeps every register), R set, slot 0 = the ROM, the displaced
; instructions, back.
        ORG SITE_SCRATCH_AREA
stubs:
; Around a plot: the body before it, the game's own plot at 28 MHz (called, so that it comes back here), the body after it.
; ---- LD HL,(graphic) at the 8 x 16 caller -> JP e_f8 ----
e_f8:   nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_f8
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        call i_f8
        nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_end
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        jp s_pend
i_f8:   ld hl,(SITE_LOCAL_FIG8_GFX)
        jp SITE_LOCAL_FIG8_ENTRY+3
; ---- PUSH HL / PUSH DE / PUSH BC at the 16 x 16 caller -> JP e_f16 ----
e_f16:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_f16
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        call i_f16
        nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_end
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        jp s_pend
i_f16:  push hl
        push de
        push bc
        jp SITE_LOCAL_FIG16_ENTRY+3
; ---- LD HL,(position) at the 32 x 16 caller -> JP e_f32 ----
e_f32:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_f32
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        call i_f32
        nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_end
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        jp s_pend
i_f32:  ld hl,(SITE_LOCAL_FIG32_POS)
        jp SITE_LOCAL_FIG32_ENTRY+3
; ---- CALL XOR plotter (HL screen byte, DE graphic) at its four draws -> CALL e_x ----
e_x:    nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_x
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        call SITE_LOCAL_XOR_ENTRY
        nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_end
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        jp s_pend
; ---- LD HL,(the first pixel byte) at each screen clear -> CALL e_clr ----
e_clr:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_clr
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        ld hl,HW_SCREEN
        ret
; ---- LD HL,(position) where the man's rows are wiped -> CALL e_off ----
e_off:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_off
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        ld hl,(SITE_LOCAL_FIG8_POS)
        ret
; ---- the exit: an interrupt the page took (PEND 2) runs the ROM's IM 1 handler here; 1 M1 more than no interrupt (as
; the acknowledge) plus the handler's own, so R needs no fix-up. A kept (PEND 2 -> RRCA gives 1, the "none" value).
s_pend: push af
        ld a,(PEND)
        rrca
        jr c,.no                ; PEND 1: none
        ld (PEND),a
        pop af
        rst 0x38                ; the ROM's IM 1 handler, as the original takes it (ends with EI; RET)
        ret
.no:    pop af
        nop
        ret
PEND:   db 1                    ; 1: no interrupt pending, 2: one taken in the hook page (never 0: own bytes)
stubs_end:
        DISPLAY "stubs end ", /H, stubs_end
        ASSERT stubs_end <= SITE_SCRATCH_AREA + SCRATCH_LEN
        SAVEBIN "hooks_stubs.bin", stubs, stubs_end - stubs

; ---- setup (the loader stub calls it once) -------------------------------------------------------------------------
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 1, auto-increment
        nextreg 0x40,0
        ld hl,pal
        ld b,16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x43,0x00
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
        ld d,PATPAGE            ; the patterns of all pictures (no stack use while the window is in)
.u:     ld a,d
        nextreg HW_NR_MMU0+5,a
        ld hl,WINDOW
        ld bc,PORT_SPAT
        ld a,32                 ; 8K: 64 4-bit patterns
.o:     otir
        dec a
        jr nz,.o
        inc d
        ld a,d
        cp PATPAGE+2
        jr nz,.u
        nextreg HW_NR_MMU0+5,SLOT5
        nextreg 0x15,0x01       ; sprites on, under the border, sprite 127 in front
        ret
pal:                            ; RRRGGGBB: 0 see-through, 1 ink (white, not bright), 2 inside (blue), 3 outline (blue), 4-15 for paint
        db 0xE3, 0xB6, 0x02, 0x02, 0x00, 0x03, 0xA0, 0xE0, 0xA2, 0xE7, 0x14, 0x1C, 0x16, 0x1F, 0xB4, 0xFC
setup_end:
        SAVEBIN "hooks_setup.bin", setup, setup_end - setup

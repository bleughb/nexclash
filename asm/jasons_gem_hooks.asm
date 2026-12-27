; Jason's Gem (48K) - every moving figure as hardware sprites over the game's own screen (games/jasons_gem.md).
; Every game address is a SITE_* name (docs/sites/jasons_gem.json). Overlay: the game's plotters still draw the
; screen exactly as the original (no store is changed), and a sprite per figure covers it:
; - b_f8 / b_f16 / b_f32 (the three callers of the overwrite plotter): the figure's graphic as the caller passes it
;   (8 x 16, 16 x 16 in quarters, 32 x 16 in strips) at its pixel x, one sprite slot per calling site (table filled
;   on first use), SOLID: ink pixels in the ink colour, paper pixels inside the figure's outline in the paper colour,
;   transparent only outside it (inside = ink to the left and right in the row and above and below in the column);
; - b_x (the six calls of the XOR plotter): objects A and B by their records; the second call at the same place
;   with the same graphic is the erase (sprite hidden), any other call shows the object there. See-through as the
;   original (XOR shows the background through the figure): ink pixels only;
; - b_clr (the screen clear): every sprite hidden, XOR objects forgotten.
; Depth: the figure drawn last is in front: each draw moves its logical sprites to the top hardware numbers (ORD),
; the others keep their order below; the attributes are kept in a shadow table (SH) and written out in ORD order.
; Patterns double-buffered per sprite (never an upload into a shown pattern). Hooks run at 28 MHz and give the
; caller's speed back (HLIB_SPEED_*_SP).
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
SPR_X   EQU 0           ; not-address: sprite numbers of the XOR pair (2)
SPR_16  EQU 2           ; not-address: 16 x 16 figures, N16 entries x 1 sprite
SPR_8   EQU 8           ; not-address: 8 x 16 figures, N8 entries x 1 sprite
SPR_32  EQU 20          ; not-address: 32 x 16 figures, N32 entries x 2 sprites
SPR_SPARE EQU 24        ; not-address: two spare logical sprites
NSPR    EQU 26          ; not-address: sprites the hooks use
N16     EQU 6
N8      EQU 12
N32     EQU 2
PALBASE EQU 0x10        ; not-address: sprite palette entries 0x10-0x1F = the 16 Spectrum colours
INK     EQU PALBASE+7   ; not-address: white ink (every figure type's most common cell colour is 0x0F)
PAPER   EQU PALBASE+1   ; not-address: blue paper
TRANS   EQU 0xE3        ; not-address: the sprite transparency index (NR 0x4B default)
PORT_SATTR EQU 0x57     ; not-address: sprite attribute port
PORT_SPAT EQU 0x5B      ; not-address: sprite pattern port
SCRATCH_LEN EQU 1536    ; not-address: bytes of scratch.area
SCR_HI  EQU 0x40        ; not-address: high byte of the pixel area's first byte
SCR_ROWS_HI EQU 0x18    ; not-address: the pixel area is 0x18 pages long
PAGE_LEN EQU 0x2000     ; not-address: one 8K page
ISR_K   EQU 10          ; not-address: p_isr's M1s (acknowledge + 6 + LD A,R) and the 3 after its LD R,A
; R deltas (mod 128; card patch.preserve-r, lib/hlib_r.asm): M1s the original runs from the site to the return point
; minus the hook's M1s through HLIB_R_IN and after HLIB_R_OUT's LD R,A; measured by the verifier (R compared).
D_F8    EQU 110         ; not-address
D_F16   EQU 110         ; not-address
D_F32   EQU 110         ; not-address
D_X     EQU 111         ; not-address
D_CLR   EQU 110         ; not-address

        INCLUDE "lib/hlib_speed.asm"

; BIN / BOUT: the body's frame in the hook page. BIN keeps AF BC DE HL IX on the stack and the caller's speed above
; them (28 MHz from here); HL and DE are still the caller's after it. BOUT gives the speed back, sets the R the stub's
; HLIB_R_OUT writes, and returns every register as the caller had it.
        MACRO BIN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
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

; ---- the 8 x 16 caller --------------------------------------------------------------------------------------------
b_f8:   BIN
        call caller
        ld hl,T8
        ld b,N8
        call slotof
        jr c,f8_out
neg_b8: add a,SPR_8
        ld hl,(SITE_LOCAL_FIG8_GFX)
        ld (V_G),hl
        ld hl,(SITE_LOCAL_FIG8_POS)
        ld (V_HL),hl
        ld hl,SITE_LOCAL_FIG8_BIT
        ld c,(hl)
        ld hl,P8
neg_f8: call figure
f8_out:
spd_f8: BOUT D_F8

; ---- the 16 x 16 caller -------------------------------------------------------------------------------------------
b_f16:  BIN
        call caller
        ld hl,T16
        ld b,N16
        call slotof
        jr c,f16_out
        add a,SPR_16
        ld hl,(SITE_LOCAL_FIG16_GFX)
        ld (V_G),hl
        ld hl,(SITE_LOCAL_FIG16_POS)
        ld (V_HL),hl
        ld hl,SITE_LOCAL_FIG16_BIT
        ld c,(hl)
        ld hl,P16
neg_f16: call figure
f16_out: BOUT D_F16

; ---- the 32 x 16 caller -------------------------------------------------------------------------------------------
b_f32:  BIN
        call caller
        ld hl,T32
        ld b,N32
        call slotof
        jr c,f32_out
        add a,a
        add a,SPR_32
        ld hl,SITE_LOCAL_FIG32_GFX
        ld (V_G),hl
        ld hl,(SITE_LOCAL_FIG32_POS)
        ld (V_HL),hl
        ld hl,SITE_LOCAL_FIG32_BIT
        ld c,(hl)
        ld hl,P32
neg_f32: call figure
f32_out: BOUT D_F32

; ---- the XOR plotter's calls (HL screen byte, DE graphic) ---------------------------------------------------------
b_x:    BIN
        ld (V_HL),hl
        ld (V_G),de
        ld c,1                  ; object B unless HL and DE are object A's record
        ld de,(SITE_LOCAL_XOR_A_POS)
        or a
        sbc hl,de
        jr nz,x_obj
        ld hl,(V_G)
        ld de,(SITE_LOCAL_XOR_A_GFX)
        or a
        sbc hl,de
        jr nz,x_obj
        dec c
x_obj:  ld ix,XS                ; 5 bytes an object: shown, HL, DE
        ld a,c
        add a,a
        add a,a
        add a,c
        ld e,a
        ld d,0
        add ix,de
        ld a,c
        add a,SPR_X
        ld (V_N),a
        ld a,(ix+0)
        or a
        jr z,x_show
        ld a,(V_HL)
        cp (ix+1)
        jr nz,x_show
        ld a,(V_HL+1)
        cp (ix+2)
        jr nz,x_show
        ld a,(V_G)
        cp (ix+3)
        jr nz,x_show
        ld a,(V_G+1)
        cp (ix+4)
        jr nz,x_show
        ld (ix+0),0             ; the erase: hidden
        ld a,(V_N)
neg_xh: call hide1
        jr x_out
x_show: ld (ix+0),1
        ld hl,(V_HL)
        ld (ix+1),l
        ld (ix+2),h
        ld hl,(V_G)
        ld (ix+3),l
        ld (ix+4),h
        ld c,0x80               ; byte aligned
        ld a,(V_N)
        ld hl,PX
neg_fx: call figure
x_out:  BOUT D_X

; ---- the screen clear ---------------------------------------------------------------------------------------------
b_clr:  BIN
        ld hl,SH+3              ; every sprite's visible bit off, then written out
        ld de,4
        ld b,NSPR
clr_h:  ld (hl),0
        add hl,de
        djnz clr_h
neg_clr: call flush
        xor a
        ld (XS),a
        ld (XS+5),a
        BOUT D_CLR

; ---- shared -------------------------------------------------------------------------------------------------------
caller:                         ; DE = the hooked routine's return address (16 bytes up: this call, speed, 5 pushes,
        ld hl,16                ; the stub's call of the body)
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ret

slotof:                         ; HL = table of B words, DE = key -> A = entry (NC), C = table full (key not stored)
        push hl
        push bc
        ld c,0
.f:     ld a,(hl)
        cp e
        jr nz,.n
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr z,.hit
.n:     inc hl
        inc hl
        inc c
        djnz .f
        pop bc
        pop hl
        ld c,0
.z:     ld a,(hl)                ; a free entry is 0xFFFF (never a return address here)
        inc hl
        and (hl)
        inc a
        jr z,.new
        inc hl
        inc c
        djnz .z
        ld hl,V_DROP
        inc (hl)
        scf
        ret
.new:   ld (hl),d
        dec hl
        ld (hl),e
        ld a,c
        or a
        ret
.hit:   ld a,c
        pop bc
        pop hl
        or a
        ret

hide1:  call shadow              ; A = logical sprite: attribute 3 with the visible bit off
        inc hl
        inc hl
        inc hl
        ld (hl),0
        jp flush

shadow: ld l,a                  ; A = logical sprite -> HL = its 4 shadow attribute bytes
        ld h,0
        add hl,hl
        add hl,hl
        ld de,SH
        add hl,de
        ret

totop:  ld hl,ORD               ; A = logical sprite: drawn last, so in front: the top hardware number
        ld bc,NSPR
        cpir
        ld d,h
        ld e,l
        dec de
        ld a,b
        or c
        jr z,.t
        ldir
.t:     ld a,(V_N)
        ld (de),a
        ret

flush:  xor a                   ; every hardware sprite from the shadow, in ORD order
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,ORD
        ld b,NSPR
.f:     push bc
        ld a,(hl)
        inc hl
        push hl
        call shadow
        ld bc,0x0400 | PORT_SATTR
        otir
        pop hl
        pop bc
        djnz .f
        ret

figure:                         ; A = first sprite, HL = parameters, C = start pixel bit, V_G graphic, V_HL screen
        ld (V_N),a
        ld a,c
        ld (V_C),a
        ld de,V_W
        ld bc,6
        ldir
        ld a,(V_HL+1)           ; a place outside the pixel area (the game XORs off the screen too): hidden
        sub SCR_HI
        cp SCR_ROWS_HI
        jr c,fig_on
        ld a,(V_NS)
        ld b,a
        ld a,(V_N)
fig_off: push af
        push bc
        call hide1
        pop bc
        pop af
        inc a
        djnz fig_off
        ret
fig_on: call gather
        call masks
        call pos
        jp emit

gather:                         ; GBUF (16 rows x 4 bytes) = the graphic bytes as the caller hands them to the plotter
        ld hl,GBUF
        ld b,64
.z:     ld (hl),0
        inc hl
        djnz .z
        ld hl,(V_G)
        ld de,GBUF
        ld b,16
.r:     push bc
        push hl
        push de
        ld a,(V_W)
        ld b,a
.k:     ld a,(hl)
        ld (de),a
        inc de
        ld a,(V_CS)
        call addhla
        djnz .k
        pop de
        pop hl
        ex de,hl
        ld a,4
        call addhla
        ex de,hl
        ld a,(V_RS)
        call addhla
        pop bc
        ld a,b
        cp 9                    ; row 7 done: the lower half
        jr nz,.nj
        ld a,(V_HJ)
        call addhla
.nj:    djnz .r
        ret

addhla: add a,l
        ld l,a
        ret nc
        inc h
        ret

masks:                          ; MBUF = the paper pixels shown: inside the outline (solid) or none (see-through)
        ld a,(V_SOLID)
        neg
        ld hl,MBUF
        ld b,64
.f:     ld (hl),a
        inc hl
        djnz .f
        ld a,(V_SOLID)
        or a
        ret z
neg_m:  call mrow
        jp mcol

mrow:   ld ix,GBUF              ; ink to the left (from the first ink pixel on) and to the right in the row
        ld b,16
.r:     push bc
        ld c,0
        ld b,4
.p:     ld a,c
        or a
        ld a,0xFF
        jr nz,.ps
        ld a,(ix+0)
        call smr
.ps:    and (ix+64)
        ld (ix+64),a
        ld a,c
        or (ix+0)
        ld c,a
        inc ix
        djnz .p
        ld c,0
        ld b,4
.s:     dec ix
        ld a,c
        or a
        ld a,0xFF
        jr nz,.ss
        ld a,(ix+0)
        call sml
.ss:    and (ix+64)
        ld (ix+64),a
        ld a,c
        or (ix+0)
        ld c,a
        djnz .s
        ld de,4
        add ix,de
        pop bc
        djnz .r
        ret

smr:    ld e,7                  ; every bit at or right of the leftmost set bit
.l:     ld d,a
        srl a
        or d
        dec e
        jr nz,.l
        ret

sml:    ld e,7                  ; every bit at or left of the rightmost set bit
.l:     ld d,a
        add a,a
        or d
        dec e
        jr nz,.l
        ret

mcol:   ld ix,GBUF              ; ink above and below in the column
        ld b,4
.k:     push bc
        push ix
        ld c,0
        ld b,16
        ld de,4
.d:     ld a,(ix+0)
        or c
        ld c,a
        and (ix+64)
        ld (ix+64),a
        add ix,de
        djnz .d
        ld c,0
        ld b,16
        ld de,-4
.u:     add ix,de
        ld a,(ix+0)
        or c
        ld c,a
        and (ix+64)
        ld (ix+64),a
        djnz .u
        pop ix
        inc ix
        pop bc
        djnz .k
        ret

pos:                            ; V_HL screen byte, V_C start bit -> V_X pixel x (0-255), V_Y pixel y
        ld hl,(V_HL)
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
        ld (V_Y),a
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_C)
        ld e,0
.b:     add a,a
        jr c,.d
        inc e
        bit 3,e
        jr z,.b
.d:     ld a,b
        add a,e
        ld (V_X),a
        xor a
        ld (V_X+1),a
        ret

emit:                           ; V_NS sprites from V_N: 16 x 16 8-bit patterns, double-buffered, then the attributes
        ld ix,GBUF
        ld a,(V_NS)
        ld b,a
emit_j: push bc
        ld a,(V_N)
        ld e,a
        ld d,0
        ld hl,TOG
        add hl,de
        ld a,(hl)
        xor 1
        ld (hl),a
        ld d,a
        ld a,e
        add a,a
        or d
        ld (V_P),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        push ix
        ld h,16
.row:   ld l,2
.byt:   ld d,(ix+0)
        ld e,(ix+64)
        ld b,8
.bit:   ld a,TRANS
        rlc e
        jr nc,.nm
        ld a,PAPER
.nm:    rlc d
        jr nc,.ni
        ld a,INK
.ni:    out (PORT_SPAT),a
        djnz .bit
        inc ix
        dec l
        jr nz,.byt
        inc ix
        inc ix
        dec h
        jr nz,.row
        pop ix
        ld a,(V_N)              ; the shadow attributes of logical sprite V_N
        call shadow
        ld de,(V_X)
        ld a,32
        add a,e
        ld (hl),a
        inc hl
        ld a,0
        adc a,d
        ld d,a
        ld a,(V_Y)
        add a,32
        ld (hl),a
        inc hl
        ld a,d
        and 1
        ld (hl),a
        inc hl
        ld a,(V_P)
        or 0x80
        ld (hl),a
        ld a,(V_N)
neg_top: call totop
        ld hl,(V_X)
        ld de,16
        add hl,de
        ld (V_X),hl
        ld hl,V_N
        inc (hl)
        inc ix
        inc ix
        pop bc
        dec b
        jp nz,emit_j
        jp flush

; ---- parameters: W bytes a row, row step, column step, lower-half jump, sprites, solid -----------------------------
P8:     db 1, 1, 0, 0, 1, 1
P16:    db 2, 1, 8, 8, 1, 1
P32:    db 4, 1, 8, 24, 2, 1
PX:     db 2, 2, 1, 0, 1, 0

; ---- state (the hook page only) -----------------------------------------------------------------------------------
V_W:    db 0
V_RS:   db 0
V_CS:   db 0
V_HJ:   db 0
V_NS:   db 0
V_SOLID: db 0
V_N:    db 0
V_P:    db 0
V_C:    db 0
V_Y:    db 0
V_X:    dw 0
V_G:    dw 0
V_HL:   dw 0
V_DROP: db 0
XS:     db 0,0,0,0,0,0,0,0,0,0  ; per XOR object: shown flag, HL, DE
T8:     ds N8*2,0xFF            ; free entries 0xFFFF
T16:    ds N16*2,0xFF
T32:    ds N32*2,0xFF
TOG:    ds NSPR,1               ; pattern buffer last used (either is free at the start)
SH:                             ; shadow sprite attributes by logical sprite: hidden
        DUP NSPR
        db 0,0,0,0
        EDUP
ORD:                            ; hardware number -> logical sprite (the last drawn on top)
        DUP NSPR, I
        db I
        EDUP
GBUF:   ds 64,0                 ; the graphic, 16 rows x 4 bytes
MBUF:   ds 64,0                 ; the paper pixels shown (GBUF + 64: the routines address it as (ix+64))
page_end:
        DISPLAY "page end ", /H, page_end
        ASSERT page_end <= PAGE_LEN
        SAVEBIN "hooks_page.bin", page, page_end - page

; ---- the entry stubs (game RAM, scratch.area: constant code, never written) ---------------------------------------
; Each: slot 0 = the hook page, R latched, the body (keeps every register), R set, slot 0 = the ROM, the displaced
; instructions, back.
        ORG SITE_SCRATCH_AREA
stubs:
; ---- LD HL,(graphic) at the 8 x 16 caller -> JP e_f8 ----
e_f8:   nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_f8
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        ld hl,(SITE_LOCAL_FIG8_GFX)
        jp SITE_LOCAL_FIG8_ENTRY+3
; ---- PUSH HL / PUSH DE / PUSH BC at the 16 x 16 caller -> JP e_f16 ----
e_f16:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_f16
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        push hl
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
        ld hl,(SITE_LOCAL_FIG32_POS)
        jp SITE_LOCAL_FIG32_ENTRY+3
; ---- CALL XOR plotter (HL screen byte, DE graphic) at its six calls -> CALL e_x ----
e_x:    nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_x
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        jp SITE_LOCAL_XOR_ENTRY
; ---- PUSH HL / PUSH DE / PUSH BC at the screen clear -> JP e_clr ----
e_clr:  nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        call b_clr
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        call s_pend
        push hl
        push de
        push bc
        jp SITE_SCREEN_CLEAR+3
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
        nextreg 0x40,PALBASE
        ld hl,pal
        ld b,16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x43,0x00
        nextreg 0x4B,TRANS
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, under the border, sprite 127 in front
        ret
pal:    db 0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6
        db 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF
setup_end:
        SAVEBIN "hooks_setup.bin", setup, setup_end - setup

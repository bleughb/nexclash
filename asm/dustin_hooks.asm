; Dustin (Dinamic, 48K) - every walking figure as hardware sprites (games/dustin.md).
; Every game address is a SITE_* name (docs/sites/dustin.json); hardware values are HW_* names.
; The game draws its figures, back to front, into a back buffer with one masked plotter, after each figure draws again
; the scenery that stands in front of it, copies the buffer to the screen and puts the scenery saved under the figures
; back. All of that still runs, so the game's memory is the original's. The patch:
; - e_fig (the plotter's CALL): the figure is noted (number, place), then drawn as before;
; - e_obj (the JP that draws front scenery again): noted (number, place, how many figures it covers), then drawn;
; - e_copy (the three CALLs of the copier): the saved scenery is written back first (the game writes the same bytes
;   again later), so the copy shows the room alone; the noted figures become 4-bit sprites from patterns made by the
;   build (ink black, one fixed colour a figure type, a 1-pixel outline in one colour), the pixels behind front
;   scenery cut out; patterns go to the half no sprite shows, the sprites change after the copy. All of it, the copy
;   included, runs at 28 MHz and is padded to the copy's original time (lib/hlib_pace.asm: the game has no frame wait);
; - e_room (a new room's scenery) and e_fade (the fade at the start and end): every sprite hidden first.
; Stubs in the alt ROM image at ROM_ORG; the work in the state page at slot 0 while a hook runs (interrupts are off
; in play; e_fade, where they may be on, maps nothing). The hooks use their own stack.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
SPORT   EQU 0x5B        ; not-address: the sprite pattern port (low byte)
MAXSPR  EQU 64          ; not-address: sprites a pass, patterns a half
MAXFIG  EQU 16          ; not-address
MAXOBJ  EQU 32          ; not-address
XOFF    EQU 32          ; not-address: sprite x of buffer column 0
YOFF    EQU 56          ; not-address: sprite y of buffer line 0 (screen line 24)
; state page
TILE    EQU 0x1000      ; not-address: the tile being cut, 128 bytes
SPATT   EQU 0x1080      ; not-address: 64 x 5 sprite attribute bytes
REV     EQU 0x1200      ; not-address: bit-reverse table (the build writes it)
FIGS    EQU 0x1300      ; not-address: MAXFIG x 4: number, x, y, 0
OBJS    EQU 0x1380      ; not-address: MAXOBJ x 4: number, x, y, figures drawn before it
FTAB    EQU 0x1400      ; not-address: 64 pointers, then per graphic: tiles, 6 bytes each (the build writes them)
V_SPD   EQU 0x1E00
V_SP    EQU 0x1E02      ; 2: the game's stack
V_N     EQU 0x1E04      ; figures noted
V_NO    EQU 0x1E05      ; front scenery noted
V_CNT   EQU 0x1E06      ; sprites made
V_PREV  EQU 0x1E07      ; sprites shown
V_BASE  EQU 0x1E08      ; first pattern of the half being filled: 0 or 64
V_DROP  EQU 0x1E09      ; figures, scenery or tiles left out
V_FI    EQU 0x1E0A      ; figure being made
V_MIR   EQU 0x1E0B      ; its mirror bit (0x40)
V_FX    EQU 0x1E0C      ; 2: its x in sprite coordinates
V_FY    EQU 0x1E0E
V_NT    EQU 0x1E0F      ; tiles left
V_TX    EQU 0x1E10      ; 2: the tile's place
V_TY    EQU 0x1E12
V_G     EQU 0x1E14      ; 2: front scenery graphic, this row
V_M     EQU 0x1E16      ; 2: mask, this row
V_OC    EQU 0x1E18      ; its columns
V_OM    EQU 0x1E19      ; its mirror bit (0x80)
V_BC    EQU 0x1E1A      ; first byte column under the tile (signed)
V_SH    EQU 0x1E1B      ; pixels into it
V_RN    EQU 0x1E1C      ; rows left
V_PT    EQU 0x1E1E      ; 2: tile row
V_SRC   EQU 0x1E20      ; 2: the tile's pattern in slot 1
V_OI    EQU 0x1E22      ; scenery left to test
V_W     EQU 0x1E23      ; bytes a row (h_rest)
HLIB_V_PACE EQU 0x1E40  ; not-address: 26 bytes
HLIB_PACE_NL EQU 312    ; not-address: 48K timing
HLIB_V_R EQU 0x1E24     ; not-address: 3: R at entry, R to set, A at the exit
; R as the original leaves it (nothing in the game reads it; the build gives it back all the same): deltas mod 128, measured by the
; verifier (hooklib.r_check)
D_FIG   EQU 106           ; not-address
D_OBJ   EQU 106           ; not-address
D_PRE   EQU 0           ; not-address
D_POST  EQU 89           ; not-address
D_ROOM  EQU 106           ; not-address
HSTK    EQU 0x2000      ; not-address: the hooks' stack, down from here
; the copier's time, CALL 0x88A2 to its return, in 1/16 lines (14 T), less the hook's time outside the window
; 5526 + 330: the copy as counted, and half of the wait states its screen writes meet on a 48K (about 665 in the emulator)
TGT16   EQU 5856        ; not-address
KFIG    EQU 40          ; not-address: a noted figure's time, 1/16 lines
KOBJ    EQU 43          ; not-address: a noted piece of scenery's
KCOPY   EQU 24          ; not-address: e_copy's own way in and out at the caller's clock

        INCLUDE "lib/hlib_speed.asm"
        DEFINE HLIB_PACE_LEAN

; ---- the state page ----
        ORG 0
; the figure noted: E = x, D = y. Keeps nothing but the figure's registers (saved by the stub)
h_fig:  ld a,(V_N)
        cp MAXFIG
        jr nc,h_drop
        ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        add a,a
        ld l,a
        ld h,FIGS >> 8
        ld a,(SITE_LOCAL_FIGURE_NUMBER)
        ld (hl),a
        inc hl
        res 0,e                 ; as the plotter does
        ld (hl),e
        inc hl
        ld (hl),d
        ret
h_drop: ld hl,V_DROP
        inc (hl)
        ret

; front scenery: A = number, E = x, D = y. The same piece again: it covers the figures drawn since too
h_obj:  res 0,e
        ld c,a
        ld hl,OBJS
        ld a,(V_NO)
        or a
        jr z,.new
        ld b,a
.l:     ld a,(hl)
        inc l
        cp c
        jr nz,.n1
        ld a,(hl)
        cp e
        jr nz,.n1
        inc l
        ld a,(hl)
        cp d
        jr nz,.n2
        inc l
        ld a,(V_N)
        ld (hl),a
        ret
.n1:    inc l
.n2:    inc l
        inc l
        djnz .l
.new:   ld a,(V_NO)
        cp MAXOBJ
        jr nc,h_drop
        inc a
        ld (V_NO),a
        ld (hl),c
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(V_N)
        ld (hl),a
        ret

; the save-under list written back, newest first, the list left as it is
h_rest: ld ix,(SITE_LOCAL_SAVE_PTR)
.l:     ld l,(ix+4)
        ld h,(ix+5)
        ld a,h
        or l
        ret z
        ld b,(ix+0)             ; columns, one more when x is inside a byte
        ld a,(ix+2)
        and 7
        jr z,.w
        inc b
.w:     ld a,b
        ld (V_W),a
        push hl
        ld l,(ix+3)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+2)
        rrca
        rrca
        rrca
        and 31
        ld de,SITE_BUFFER_BASE
        add hl,de
        add hl,a
        ex de,hl
        pop hl
        ld a,(ix+1)
        add a,a
        add a,a
        add a,a
.r:     push af
        ld a,(V_W)
        ld c,a
        ld b,0
        ldir
        neg
        add a,32
        add de,a
        pop af
        dec a
        jr nz,.r
        ld bc,6
        add ix,bc
        jr .l

; the noted figures as sprites: patterns uploaded to the half not shown, attributes to SPATT
h_build:
        xor a
        ld (V_CNT),a
        ld (V_FI),a
.f:     ld a,(V_FI)
        ld hl,V_N
        cp (hl)
        jp nc,.end
        push af
        call hlib_pace_tick
        pop af
        add a,a
        add a,a
        ld l,a
        ld h,FIGS >> 8
        ld b,(hl)               ; number
        inc l
        ld e,(hl)
        inc l
        ld a,(hl)
        add a,YOFF
        ld (V_FY),a
        ld d,0
        ld hl,XOFF
        add hl,de
        ld (V_FX),hl
        ld a,b
        and 0x40
        ld (V_MIR),a
        ld a,b
        and 63
        add a,a
        ld l,a
        ld h,FTAB >> 8
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jr nz,.known
        call h_drop
        jp .nf
.known: ld a,(hl)
        inc hl
        or a
        jp z,.nf
        ld (V_NT),a
.t:     ld a,(V_CNT)
        cp MAXSPR
        jr c,.room
        call h_drop
        jp .end
.room:  ld a,(V_MIR)            ; the tile's x: +0 as drawn, +1 mirrored
        or a
        ld a,(hl)
        inc hl
        jr z,.nm
        ld a,(hl)
.nm:    inc hl
        ld e,a
        rlca
        sbc a,a
        ld d,a
        push hl
        ld hl,(V_FX)
        add hl,de
        ld (V_TX),hl
        pop hl
        ld a,(V_FY)
        add a,(hl)
        ld (V_TY),a
        inc hl
        ld a,(hl)
        nextreg HW_NR_MMU0 + 1,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (V_SRC),de
        push hl
        ld a,(V_CNT)            ; attributes at SPATT + 5 count
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,SPATT
        add hl,de
        ld de,(V_TX)
        ld (hl),e
        inc hl
        ld a,(V_TY)
        ld (hl),a
        inc hl
        ld a,(V_MIR)            ; 0x40 -> bit 3
        rrca
        rrca
        rrca
        or d
        ld (hl),a
        inc hl
        ld a,(V_CNT)
        ld b,a
        ld a,(V_BASE)
        add a,b
        ld b,a                  ; pattern N
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,b
        rrca
        rrca
        and 0x40
        or 0x80
        ld (hl),a
        ld a,b
        rrca                    ; pattern slot N >> 1, bit 7 = N & 1
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        call h_cuts             ; HL = the 128 bytes to upload
        ld bc,128 * 256 + SPORT ; 128 bytes
        otir
        ld hl,V_CNT
        inc (hl)
        pop hl
        ld a,(V_NT)
        dec a
        ld (V_NT),a
        jp nz,.t
.nf:    ld hl,V_FI
        inc (hl)
        jp .f
.end:   nextreg HW_NR_MMU0 + 1,ROMPG
        ret

; the scenery in front cut out of the tile. -> HL = its 128 bytes: the pattern itself when nothing covers it
h_cuts: ld a,(V_NO)
        or a
        jr z,.none
        ld (V_OI),a
        xor a
        ld (V_PT),a             ; 0: not copied yet
        ld ix,OBJS
.l:     ld a,(V_FI)             ; drawn after this figure?
        cp (ix+3)
.neg_cut:
        jr nc,.nx
        call h_cut
.nx:    ld bc,4
        add ix,bc
        ld hl,V_OI
        dec (hl)
        jr nz,.l
        ld a,(V_PT)
        or a
        ld hl,TILE
        ret nz
.none:  ld hl,(V_SRC)
        ret

; one piece of scenery (IX) against the tile
h_cut:  ld a,(ix+0)
        and 127
        dec a
        add a,a                 ; x 6
        ld c,a
        add a,a
        add a,c
        ld c,a
        ld b,0
        ld iy,SITE_LOCAL_OBJECT_TABLE
        add iy,bc
        ld e,(ix+1)             ; HL = tile x - scenery x
        ld d,0
        ld hl,(V_TX)
        ld bc,-XOFF
        add hl,bc
        or a
        sbc hl,de
        ld a,(iy+4)
        ld (V_OC),a
        add a,a
        add a,a
        add a,a
        ld b,a                  ; its width
        call .in
        ret nc
        ld a,l
        ld c,a
        and 7
        ld (V_SH),a
        ld a,c
        sra a
        sra a
        sra a
        ld (V_BC),a
        ld e,(ix+2)             ; HL = tile y - scenery y
        ld d,0
        ld a,(V_TY)
        sub YOFF
        ld l,a
        ld h,0
        jr nc,.yp
        dec h
.yp:    or a
        sbc hl,de
        ld a,(iy+5)
        add a,a
        add a,a
        add a,a
        ld b,a                  ; its height
        call .in
        ret nc
        ld de,TILE              ; first tile row, rows, first scenery row
        ld a,b
        sub l
        bit 7,l
        jr z,.top
        ld a,l
        neg
        ld c,a                  ; tile rows above it
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,16
        sub c
        cp b
        jr c,.rh
        ld a,b
.rh:    ld l,0
        jr .rs
.top:   cp 16
        jr c,.rs
        ld a,16
.rs:    ld (V_RN),a
        push de
        ld a,(V_OC)
        ld e,a
        ld d,l
        mul d,e                 ; Z80N
        ld l,(iy+0)
        ld h,(iy+1)
        add hl,de
        ld (V_G),hl
        ld l,(iy+2)
        ld h,(iy+3)
        add hl,de
        ld (V_M),hl
        ld a,(ix+0)
        and 0x80
        ld (V_OM),a
        ld a,(V_PT)             ; the first cut: the pattern into TILE
        or a
        jr nz,.have
        ld hl,(V_SRC)
        ld de,TILE
        ld bc,128
        ldir
.have:  pop hl
        ld a,l
        or 0x80                 ; TILE rows are at 0x1000-0x107F: bit 7 marks V_PT used
        ld (V_PT),a
        ; HL = tile row
.row:   push hl
        ld a,(V_BC)
        call .byte
        ld d,a
        push de
        ld a,(V_BC)
        inc a
        call .byte
        pop de
        ld e,a
        push de
        ld a,(V_BC)
        add a,2
        call .byte
        pop de
        ld c,a
        ld a,(V_SH)
        ld b,a
        bsla de,b               ; Z80N
        push de
        ld e,c
        ld d,0
        bsla de,b
        ld a,d
        pop de
        or e
        ld e,a                  ; DE = the 16 pixels it hides, left in bit 15
        or d
        jr z,.rowe
        ld a,(V_MIR)
        or a
        jr z,.nr
        ld h,REV >> 8
        ld l,d
        ld a,(hl)
        ld l,e
        ld d,(hl)
        ld e,a
.nr:    pop hl
        push hl
        ld b,8
.pp:    ld a,0xFF
        sla e
        rl d
        jr nc,.p1
        and 0x0F
.p1:    sla e
        rl d
        jr nc,.p2
        and 0xF0
.p2:    and (hl)
        ld (hl),a
        inc hl
        djnz .pp
.rowe:  ld a,(V_OC)
        ld hl,(V_G)
        add hl,a
        ld (V_G),hl
        ld hl,(V_M)
        add hl,a
        ld (V_M),hl
        pop hl
        ld a,8
        add hl,a
        ld a,(V_RN)
        dec a
        ld (V_RN),a
        jr nz,.row
        ret
; carry: HL (signed) in -15 .. B - 1
.in:    ld a,h
        or a
        jr nz,.neg
        ld a,l
        cp b
        ret
.neg:   inc a
        ret nz                  ; far left (carry clear)
        ld a,l
        cp 0xF1
        ccf
        ret
; A = byte column -> A = the pixels the scenery hides there (cleared by its mask, or its own ink); outside it 0
.byte:  ld hl,V_OC
        cp (hl)
        jr c,.i
        xor a
        ret
.i:     ld c,a
        ld a,(V_OM)
        or a
        ld a,c
        jr z,.f
        ld a,(hl)
        dec a
        sub c
.f:     ld hl,(V_M)
        add hl,a
        ld b,(hl)
        ld hl,(V_G)
        add hl,a
        ld a,b
        cpl
        or (hl)
        ld l,a
        ld a,(V_OM)
        or a
        ld a,l
        ret z
        ld h,REV >> 8
        ld a,(hl)
        ret

; every sprite off
hide_sprites: xor a
        ld (V_CNT),a
; this pass's sprites on, the others off; nothing noted any more
h_commit:
        ld a,(V_CNT)
        ld b,a
        ld c,0
        ld hl,SPATT
        or a
        jr z,.hd
.w:     ld a,c
        nextreg 0x34,a
        ld a,(hl)
        nextreg 0x35,a
        inc hl
        ld a,(hl)
        nextreg 0x36,a
        inc hl
        ld a,(hl)
        nextreg 0x37,a
        inc hl
        ld a,(hl)
        nextreg 0x38,a
        inc hl
        ld a,(hl)
        nextreg 0x39,a
        inc hl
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
        ld a,(V_BASE)
        xor MAXSPR
        ld (V_BASE),a
        ret

; the first half of e_copy: before the copier
h_pre:  call hlib_pace_open
        call h_rest
        call h_build
        jp hlib_pace_tick
; the second: after it. The window's target: the copier's own time less the hooks' at the caller's clock
h_post: call hlib_pace_tick
        call h_commit
        ld a,(V_N)
        ld e,a
        ld d,KFIG
        mul d,e
        ld hl,TGT16 - KCOPY
        or a
        sbc hl,de
        ld a,(V_NO)
        ld e,a
        ld d,KOBJ
        mul d,e
        or a
        sbc hl,de
        xor a
        ld (V_N),a
        ld (V_NO),a
        ld a,(V_SPD)
        jp hlib_pace_wait

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_r.asm"
page_end:

; ---- the alt ROM ----
        ORG 0x3920              ; the free ROM bytes above 0x3900-0x391F, which the game reads (0x9A28)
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
        ENDM

e_fig:  ENTER
neg_fig:
        call h_fig
        LEAVE D_FIG
        nextreg HW_NR_MMU0,ROMPG
        jp SITE_LOCAL_COMPOSER

e_obj:  ENTER
        call h_obj
        LEAVE D_OBJ
        nextreg HW_NR_MMU0,ROMPG
        jp SITE_LOCAL_OBJECT_DRAW

e_copy: ENTER
        HLIB_SPEED_IN V_SPD
        push ix
        push iy
neg_pre:
        call h_pre
        pop iy
        pop ix
        LEAVE D_PRE
        call SITE_COPIER_ENTRY          ; at 28 MHz; its lines are 24-151, never below 0x4000
        ld (V_SP),sp
        ld sp,HSTK
        push af
        push bc
        push de
        push hl
        HLIB_R_IN
neg_post:
        call h_post
        HLIB_SPEED_OUT_A V_SPD
        LEAVE D_POST
        nextreg HW_NR_MMU0,ROMPG
        ret

e_room: ENTER
neg_room:
        call hide_sprites
        xor a
        ld (V_N),a
        ld (V_NO),a
        LEAVE D_ROOM
        nextreg HW_NR_MMU0,ROMPG        ; the room copy writes to address 0 up: the ROM must be there
        jp SITE_LOCAL_ROOM_COPY

; interrupts may be on: no page, no stack of ours. Its registers are set by the routine it goes on to; A is kept
e_fade: push af
        ld a,MAXSPR - 1
.h:     nextreg 0x34,a
        nextreg 0x38,0
        dec a
        jp p,.h
        ld a,30                 ; and as many instructions more as make 128: R is then as the original's
.r:     nop
        nop
        dec a
        jr nz,.r
        nop
        nop
        nop
        pop af
        jp SITE_LOCAL_FADE_ENTRY
rom_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; indices 1-15: the Spectrum colours (bit 3 bright, 8 = black)
        ld hl,colours
        ld b,15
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
        nextreg 0x15,0x01       ; sprites on, over the ULA, inside the display; a later sprite is in front
        ret
colours:                        ; RRRGGGBB, indices 1-15: the ULA's own Spectrum colours
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "dust_rom.bin",0x3920,rom_end-0x3920
        SAVEBIN "dust_page.bin",0,page_end
        SAVEBIN "dust_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

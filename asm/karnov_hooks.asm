; Karnov (48K) - every figure of the plot loop as 16 x 16 hardware sprites instead of the compiled-stream plot into the
; back buffer. Facts: games/karnov.md; sites: docs/sites/karnov.json.
;
; One pass of the game: erase loop, plot loop (one figure plotter call per entity), the flash routine, the frame wait
; (EI / HALT / DI), then the copier writes the back buffer to the screen. It copies 14 rows of cells, then every colour cell, then
; the last 5 rows; it comes to the colour cells about 22 lines before the beam reaches the play window again. The hooks:
;   begin  (start of the plot loop)   clear the list, open the draw phase
;   note   (inside the figure plotter, at CALL frame lookup)  the figure's 16 x 16 chunks go into the list instead of
;          the stream plot; a figure the build does not know, a full list or a plot outside the draw phase run the
;          game's own plotter unchanged
;   wait   (EI / HALT / DI)           after a plot loop, before the halt: every listed chunk's picture through the content cache
;          (asm/lib/hlib_pcache.asm, one 256-byte row = two 4-bit chunks, source page mapped over MMU slot 5 only here) into a
;          slot no sprite on show uses, and its sprite's five bytes into the table OAM
;   third  (the copier's step to the next third of the screen)  at the last one: the table goes to the sprites, those beyond
;          this pass's are hidden. The figures change with the picture they belong to
;   clear  (LDIR of the game's screen wipe: title, a new life, a new level, every text page)  the wipe in six parts; the
;          figures of a third of the screen go when half its lines are black
; The hooks run at 28 MHz (interrupts are off in all of them), the wipe and the halt at the game's own speed.
; The hooks, their state and tables live in a RAM page over MMU slot 1 (0x2000-0x3FFF), which also carries the ROM font
; bytes 0x3D00-0x3FFF the game reads.

        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_speed.asm"

NSPR    EQU 48                  ; not-address: list entries (sprites) per pass
V_INPASS EQU 0x2000             ; not-address: hook RAM in the slot 1 page: 1 inside the draw phase
V_N     EQU 0x2001              ; not-address: entries in the list
V_PREV  EQU 0x2002              ; not-address: sprites on show
V_NEW   EQU 0x2003              ; not-address: sprites in the table OAM
V_GEN   EQU 0x2004              ; not-address: commit generation (marks the slots used in this commit)
V_RR    EQU 0x2005              ; not-address: round-robin slot pointer
V_IDX   EQU 0x2006              ; not-address: sprite number being written
V_MIR   EQU 0x2007              ; not-address: 8 when the figure is mirrored against the table's picture
V_INK   EQU 0x2008              ; not-address: palette offset of the figure, in bits 4-7
V_NC    EQU 0x2009              ; not-address: chunks left of the figure
V_T0    EQU 0x200A              ; not-address: chunk x offset, bit 0: the half of the row
V_T1    EQU 0x200B              ; not-address: chunk y offset
V_T2    EQU 0x200C              ; not-address: row number
V_BX    EQU 0x200D              ; not-address: word: 8 * dx (mirrored: plus 8 w - 16)
V_BY    EQU 0x200F              ; not-address: word: 16 + 8 * dy  
V_SP    EQU 0x2011              ; not-address: word: the copier's SP (it reads the buffer with POP)
V_D     EQU 0x2013              ; not-address: the figure's time given back, 26 T for each chunk on show
V_N0    EQU 0x2014              ; not-address: entries in the list before the figure
V_SPD   EQU 0x2015              ; not-address: the speed the hook found
V_OX    EQU 0x2016              ; not-address: how far the figure's first chunk begins left of it (0 to 15)
V_OY    EQU 0x2017              ; not-address: 16 less how far it begins above it
LIST    EQU 0x2020              ; not-address: NSPR entries of 4 bytes: x low, attribute 3 (ink, mirror, bit 1 the half, x bit 8), y low, row
HSTACK  EQU 0x2100              ; not-address: the third hook's own stack, downward
ROW_OF  EQU 0x3200              ; not-address: slot -> row, 0xFF = none (64 bytes)
MARK    EQU 0x3240              ; not-address: slot -> generation of the last pass that uses it (64 bytes)
PT_LO   EQU 0x3300              ; not-address: pointer table, 256 slots: stream address low
PT_HI   EQU 0x3400              ; not-address: stream address high
EN_LO   EQU 0x3500              ; not-address: entry address low
EN_HI   EQU 0x3600              ; not-address: entry address high, 0 = empty slot
TY_INK  EQU 0x3700              ; not-address: figure type -> palette offset << 4 (256 bytes)
SLOT_OF EQU 0x3800              ; not-address: row -> pattern slot, 0xFF = not resident (256 bytes)
OAM     EQU 0x3900              ; not-address: NSPR sprites of 5 bytes, attributes 0 to 4
HLIB_PCACHE EQU 0x3100          ; not-address: hlib_pcache keys (128 bytes, 256-aligned)
SRC_WIN EQU 0xA000              ; not-address: MMU slot 5, where the data page of a row is mapped for the upload
SRC_PAGE0 EQU 26                ; not-address: first 8K data page (32 rows each)
SLOT5_HOME EQU 5                ; not-address: the 8K page the game has in MMU slot 5

        ORG 0x2100

; ---- local.plot.begin: replaces LD IY,first (4 bytes) by CALL h_begin / NOP -------------------------------------
h_begin:
        push af
        ld a,1
        ld (V_INPASS),a
        xor a
        ld (V_N),a
        pop af
        ld iy,SITE_LOCAL_ENTITY_FIRST
        ret

; ---- local.frame.wait.halt: replaces EI / HALT / DI by CALL h_wait ------------------------------------------------
h_wait: push af
        ld a,(V_INPASS)
        or a
        call nz,prepare
        pop af
        ei
w_halt: halt
        di
        ret

; ---- local.plot.note: JP h_note replaces CALL frame lookup (IY = entity, B and C live for the original) ---------
h_note: push af
        push bc
        push de
        push hl
        push ix
        ld a,(V_INPASS)
        or a
        jp z,n_game
        HLIB_SPEED_IN_ABC V_SPD
        call SITE_LOCAL_SPRITE_FRAME_LOOKUP   ; HL = the figure's stream (the game's own pointer, which it also rewrites)
        ex de,hl                ; DE = stream; its entry through the pointer table (open addressing, slot = low xor high)
        ld a,e
        xor d
        ld c,a
pr_l:   ld b,EN_HI >> 8
        ld a,(bc)
        or a
        jp z,n_orig             ; an empty slot: a stream the build does not know
        ld b,PT_LO >> 8
        ld a,(bc)
        cp e
        jr nz,pr_n
        ld b,PT_HI >> 8
        ld a,(bc)
        cp d
        jr z,pr_hit
pr_n:   inc c
        jr pr_l
pr_hit: ld b,EN_LO >> 8
        ld a,(bc)
        ld l,a
        ld b,EN_HI >> 8
        ld a,(bc)
        ld h,a                  ; HL = the entry: flag, w, h, chunks, time, place of the first chunk (2), then 3 bytes per chunk
        dec de
        dec de
        ld a,(de)               ; the stream's own flag byte now (the game mirrors it in RAM)
        and 8
        ld b,a
        ld a,(hl)
neg_mir:
        xor b
        ld (V_MIR),a            ; 0 as the table's picture, 8 mirrored
        inc hl
        ld b,(hl)               ; w
        inc hl
        ld c,(iy+5)             ; h: the entity's own height, which the plotter's vertical test uses
        inc hl
        ld a,(V_N)
        add a,(hl)              ; chunks
        cp NSPR + 1
        jp nc,n_orig            ; the list would overflow
        ld a,(hl)
        ld (V_NC),a
        inc hl
        ld a,(hl)
        ld (V_D),a
        inc hl
        ld a,(hl)
        ld (V_OX),a
        inc hl
        ld a,(hl)
        ld (V_OY),a
        inc hl
        push hl                 ; first chunk
        ld a,(V_N)
        ld (V_N0),a
        ld l,(iy+0x0B)          ; the figure's type: its one colour, whatever its pose
        ld h,TY_INK >> 8
neg_ink:
        ld a,(hl)
        ld (V_INK),a
        ld a,(iy+3)             ; the original's LD (IY+9),y
        ld (iy+9),a
        ld hl,SITE_LOCAL_SCROLL_Y
        sub (hl)                ; dy, signed
        ld d,a
        bit 7,a
        jr z,n_pos
        add a,c
        jp z,n_off              ; the whole figure above the window
        jp m,n_off
        jr n_vis
n_pos:  cp 19                   ; not-address: cell rows in the play window
        jp nc,n_off
n_vis:  ld a,d                  ; BY = 16 + 8 dy - the chunks' own beginning
        call sx8
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_OY)
        ld e,a
        ld d,0
        add hl,de
        ld (V_BY),hl
        ld a,(iy+1)
        ld hl,SITE_LOCAL_SCROLL_X
        sub (hl)                ; dx, signed
        call sx8
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_OX)
        ld c,a
        ld a,(V_MIR)
        or a
        ld a,c
        jr nz,n_bm
neg_room:
        neg                     ; the chunks begin so far left of the figure
        jr n_bs
n_bm:   ld a,b                  ; mirrored: 8 w - 16 and as far to the right
        add a,a
        add a,a
        add a,a
        sub 16
        add a,c
n_bs:   ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
        ld (V_BX),hl
        pop de                  ; first chunk
n_chunk:
        ld a,(de)
        ld (V_T0),a
        inc de
        ld a,(de)
        ld (V_T1),a
        inc de
        ld a,(de)
        ld (V_T2),a
        inc de
        push de
        ld hl,(V_BX)
        ld a,(V_T0)
        and 0xF0
        ld c,a
        ld b,0
        ld a,(V_MIR)
        or a
        jr nz,n_sub
        add hl,bc
        jr n_xt
n_sub:  or a
        sbc hl,bc
n_xt:   push hl                 ; px: visible when -16 < px < 256
        ld bc,15
        add hl,bc
        ld bc,271
        or a
        sbc hl,bc
        pop hl
        jr nc,n_skip
neg_x:
        ld bc,32
        add hl,bc               ; sprite x = px + 32
        push hl
        ld hl,(V_BY)            ; py = BY + chunk y: visible when 0 < py < 168
        ld a,(V_T1)
        ld c,a
        ld b,0
        add hl,bc
        push hl
        dec hl
        ld bc,167
        or a
        sbc hl,bc
        pop hl
        jr nc,n_skip2
        ld a,l
        add a,32
        ld c,a                  ; y low
        pop hl                  ; x
        ld a,(V_N)
        add a,a
        add a,a
        add a,LIST & 0xFF
        ld e,a
        ld d,LIST >> 8
        ld a,l
        ld (de),a
        inc de
        ld a,(V_T0)
neg_half:
        and 1                   ; the half of the row
        add a,a
        ld b,a
        ld a,(V_INK)
        or b
        ld b,a
        ld a,(V_MIR)
        or b
        or h
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,(V_T2)
        ld (de),a
        ld hl,V_N
        inc (hl)
        jr n_next
n_skip2: pop hl
n_skip:
n_next: pop de
        ld hl,V_NC
        dec (hl)
        jp nz,n_chunk
        ld a,(iy+0x0A)          ; drawn: the next pass erases it
        or 0x20
        ld (iy+0x0A),a
; The game's speed follows its drawing. What the original's plotter would take more than the hooks do is waited out at 3.5 MHz.
        ld a,(V_N0)
        ld b,a
        ld a,(V_N)
        sub b
        jr z,n_out
        ld b,a
        ld a,(V_D)
        ld e,a
        ld d,0
        ld h,d
        ld l,d
n_mul:  add hl,de
        djnz n_mul
        HLIB_SPEED_OUT_A V_SPD
n_wait: dec hl
        ld a,h
        or l
        jr nz,n_wait
        jr n_out
n_off:  pop hl                  ; not on screen: the original returns without the erase mark
n_out:  HLIB_SPEED_OUT_A V_SPD
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret                     ; the plotter's own return to the plot loop
n_orig: HLIB_SPEED_OUT_A V_SPD
n_game: pop ix
        pop hl
        pop de
        pop bc
        pop af
        call SITE_LOCAL_SPRITE_FRAME_LOOKUP
        jp SITE_LOCAL_PLOT_NOTE + 3

; sx8: A signed -> HL. AF lost.
sx8:    ld l,a
        rla
        sbc a,a
        ld h,a
        ret

; prepare: the listed chunks' pictures and the table OAM, for the copier that follows. AF lost.
prepare:
        push bc
        HLIB_SPEED_IN_ABC V_SPD
        push de
        push hl
        push ix
        xor a
        ld (V_INPASS),a
        ld hl,V_GEN
        inc (hl)
        jr nz,c_gen
        ld hl,MARK              ; the generation wrapped: the slots on show (255) become generation 1, the others 0
        ld b,64
c_clr:  ld a,(hl)
        inc a
        ld a,0
        jr nz,c_c1
        inc a
c_c1:   ld (hl),a
        inc l
        djnz c_clr
        ld a,2
        ld (V_GEN),a
c_gen:  xor a
        ld (V_IDX),a
        ld ix,LIST
        ld hl,OAM
        push hl
c_loop: ld a,(V_IDX)
        ld hl,V_N
        cp (hl)
        jp nc,c_end
        ld l,(ix+3)             ; row
        ld e,l
        ld h,SLOT_OF >> 8
        ld a,(hl)
        cp 0xFF
        jr nz,c_have
        ld a,(V_GEN)
        ld d,a
neg_slot:
        dec a
        ld c,a                  ; the generation on show
        ld b,64
c_find: ld a,(V_RR)             ; a slot no sprite on show and none of this pass uses
        inc a
        and 63
        ld (V_RR),a
        add a,MARK & 0xFF
        ld l,a
        ld h,MARK >> 8
        ld a,(hl)
        cp d
        jr z,c_nxt
        cp c
        jr nz,c_got
c_nxt:  djnz c_find
c_any:  ld a,(V_RR)             ; none (over 64 rows in two passes): one on show
        inc a
        and 63
        ld (V_RR),a
        add a,MARK & 0xFF
        ld l,a
        ld a,(hl)
        cp d
        jr z,c_any
c_got:  ld a,(V_RR)
        ld l,a                  ; the row that leaves the slot
        ld h,ROW_OF >> 8
        ld a,(hl)
        cp 0xFF
        jr z,c_free
        push hl
        ld l,a
        ld h,SLOT_OF >> 8
        ld (hl),0xFF
        pop hl
c_free: ld (hl),e               ; ROW_OF[slot] = row
        ld l,e
        ld h,SLOT_OF >> 8
        ld a,(V_RR)
        ld (hl),a               ; SLOT_OF[row] = slot
c_have: ld (V_T1),a             ; slot (the upload loses BC)
        add a,MARK & 0xFF
        ld l,a
        ld h,MARK >> 8
        ld a,(V_GEN)
        ld (hl),a
        ld a,e                  ; row: page = first data page + row / 32, row in page = row and 31
        rlca
        rlca
        rlca
        and 7
        add a,SRC_PAGE0
        nextreg 0x55,a
        ld d,a                  ; D = page
        ld a,e
        and 31
        ld e,a                  ; E = row in page
        add a,SRC_WIN >> 8
        ld h,a
        ld l,0                  ; HL = the 256 source bytes
        ld a,e
        ld e,d
        ld d,a                  ; DE = key: page | row << 8
        ld a,(V_T1)
        call hlib_pc_upload
        pop hl                  ; the sprite's five bytes
        ld a,(ix+0)
        ld (hl),a               ; x
        inc l
        ld a,(ix+2)
        ld (hl),a               ; y
        inc l
        ld a,(ix+1)
        and 0xF9
        ld (hl),a               ; palette offset, mirror, x bit 8
        inc l
        ld a,(V_T1)
        or 0xC0                 ; visible, with attribute 4
        ld (hl),a
        inc l
        ld a,(ix+1)
        and 2                   ; the chunk's half -> bit 6
        rrca
        rrca
        rrca
        or 0x80                 ; 4-bit pattern
        ld (hl),a
        inc l
        push hl
        ld bc,4
        add ix,bc
        ld hl,V_IDX
        inc (hl)
        jp c_loop
c_end:  pop hl
        nextreg 0x55,SLOT5_HOME
        ld a,(V_N)
        ld (V_NEW),a
        HLIB_SPEED_OUT_A V_SPD
        pop ix
        pop hl
        pop de
        pop bc
        ret

; ---- local.copier.third: JP h_third replaces CP 0x50 / JR Z (A = high byte of the next screen row) -------------------------
h_third:
        cp 0x50                 ; not-address: high byte of the last third
        jp nz,SITE_LOCAL_COPIER_THIRD + 4
        ld (V_SP),sp            ; the copier's SP reads the buffer
        ld sp,HSTACK
        push af
        push bc
        push hl
        HLIB_SPEED_IN_ABC V_SPD
        ld hl,OAM
        ld c,0
        ld a,(V_NEW)
        or a
        jr z,t_rest
        ld b,a
t_loop: ld a,c
        nextreg 0x34,a
        ld a,(hl)
        nextreg 0x35,a
        inc l
        ld a,(hl)
        nextreg 0x36,a
        inc l
        ld a,(hl)
        nextreg 0x37,a
        inc l
        ld a,(hl)
        nextreg 0x38,a
        inc l
        ld a,(hl)
        nextreg 0x39,a
        inc l
        inc c
        djnz t_loop
t_rest: ld a,(V_PREV)           ; the sprites of the last pass beyond this one's
        sub c
        jr z,t_out
        jr c,t_out
        ld b,a
t_h:    ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz t_h
t_out:  ld a,(V_NEW)
        ld (V_PREV),a
        HLIB_SPEED_OUT_A V_SPD
        pop hl
        pop bc
        pop af
        ld sp,(V_SP)
        jp SITE_LOCAL_COPIER_COLOURS

; ---- local.screen.wipe: JP h_clear replaces LDIR / LD BC,0x02FF (HL = 0x4000, DE = 0x4001, BC = 0x17FF) ---------------------
; Display lines of a third go black in the order 0, 8, 16 .. 1, 9, 17 ..: after half its bytes every cell is half black
h_clear:
        ld a,64 + 24            ; sprite y (display y + 32) of a middle at the end of the first third
        call cl_half
        call cl_go
        ld a,128 + 24
        call cl_half
        call cl_go
        ld a,255
        call cl_half
        ld bc,0x3FF             ; not-address: the last part is a byte short, as the original's
        ldir
        xor a
        ld (V_PREV),a
        ld (V_NEW),a
        ld bc,0x2FF             ; not-address: the length the original loads next
        jp SITE_LOCAL_SCREEN_WIPE + 5
cl_go:  ld bc,0x400             ; not-address: half a third
        ldir
        ret
cl_half:
        push af
        call cl_go
        pop af
        push hl
        push de
        ld d,a                  ; every sprite above that line
        HLIB_SPEED_IN_ABC V_SPD
        ld a,(V_PREV)
        or a
        jr z,cl_out
        ld b,a
        ld c,0
        ld hl,OAM + 1
        ld e,5
cl_l:   ld a,(hl)
        cp d
        jr nc,cl_n
        ld a,c
        nextreg 0x34,a
neg_wipe:
        nextreg 0x38,0
cl_n:   ld a,l
        add a,e
        ld l,a
        inc c
        djnz cl_l
cl_out: HLIB_SPEED_OUT_A V_SPD
        pop de
        pop hl
        ret

        DEFINE HLIB_CPU_ONLY
        INCLUDE "lib/hlib_pcache.asm"

        ALIGN 16
rom_end:
        ASSERT rom_end <= 0x2800

; ---- start-up, called once by the stub (the loader stub's own bank, outside game memory) ------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20       ; sprite palette 0
        ld hl,colours           ; offset n: 1 the colour of ink n (9 bits), 2 black (inside), 3 black (outline), 4 the player's trousers,
        ld d,0                  ; 5 and 6 his lightning, 7 to 15 for painting; the index goes on by itself
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld b,2                  ; not-address: bytes of a colour
        call pl_send
        push hl
        ld hl,shared
        ld b,shared_end-shared
        call pl_send
        pop hl
        inc d
        ld a,d
        cp 8
        jr nz,.c
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,0x02       ; reset the sprite clip index
        nextreg 0x19,0          ; play window: x 0-255, y 16-167
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,167
        nextreg 0x15,0x01
        ret
pl_send:
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz pl_send
        ret
shared: db 0x00,0x00, 0x00,0x00                                         ; 2 inside, 3 outline: black
        db 0xE0,0x00, 0x1F,0x01, 0xFF,0x01                              ; 4 bright red, 5 bright cyan, 6 bright white
        db 0x02,0x01, 0xA0,0x00, 0xA2,0x01, 0x14,0x00, 0xB4,0x00, 0xB6,0x01, 0x03,0x01, 0x1C,0x00, 0xFC,0x00     ; 7-15 for painting
shared_end:
colours:                        ; ink 0 unused, 1 bright yellow (the player's body), then as the Spectrum's bright inks: 2 red, 3 magenta, 4 green, 5 cyan,
        db 0x00,0x00, 0xFC,0x00, 0xE0,0x00, 0xE3,0x01, 0x1C,0x00, 0x1F,0x01, 0xFC,0x00, 0xFF,0x01      ; 6 yellow, 7 white
setup_end:

        SAVEBIN "kn_rom.bin",0x2100,rom_end-0x2100
        SAVEBIN "kn_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

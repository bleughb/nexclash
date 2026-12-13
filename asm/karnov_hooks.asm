; Karnov (48K) - every figure of the plot loop as 16 x 16 hardware sprites instead of the compiled-stream plot into the
; back buffer. Facts: games/karnov.md; sites: docs/sites/karnov.json.
;
; One pass of the game: erase loop, plot loop (one figure plotter call per entity), the flash routine, the frame wait
; (EI / HALT / DI), then the copier writes the back buffer to the screen. The hooks:
;   begin  (start of the plot loop)   clear the list, open the draw phase
;   note   (inside the figure plotter, at CALL frame lookup)  the figure's 16 x 16 chunks go into the list instead of
;          the stream plot; a figure the build does not know, a full list or a plot outside the draw phase run the
;          game's own plotter unchanged
;   wait   (EI / HALT / DI)           hide the sprites when no plot loop came since the last wait (menu, pause)
;   commit (end of the copier)        every listed chunk: pattern through the content cache (asm/lib/hlib_pcache.asm,
;          one 256-byte row = two 4-bit chunks, source page mapped over MMU slot 5 only here, interrupts are off in the
;          pass), then the sprite attributes; sprites beyond this pass's are hidden
; The hooks, their state and tables live in a RAM page over MMU slot 1 (0x2000-0x3FFF), which also carries the ROM font
; bytes 0x3D00-0x3EFF the game reads.

        DEVICE ZXSPECTRUMNEXT

NSPR    EQU 48                  ; not-address: list entries (sprites) per pass
V_INPASS EQU 0x2000             ; not-address: hook RAM in the slot 1 page: 1 inside the draw phase
V_N     EQU 0x2001              ; not-address: entries in the list
V_PREV  EQU 0x2002              ; not-address: sprites shown by the last commit
V_SEEN  EQU 0x2003              ; not-address: a plot loop began since the last wait
V_GEN   EQU 0x2004              ; not-address: commit generation (marks the slots used in this commit)
V_RR    EQU 0x2005              ; not-address: round-robin slot pointer
V_IDX   EQU 0x2006              ; not-address: sprite number being written
V_MIR   EQU 0x2007              ; not-address: 8 when the figure is mirrored against the table's picture
V_INK   EQU 0x2008              ; not-address: palette offset of the figure
V_NC    EQU 0x2009              ; not-address: chunks left of the figure
V_T0    EQU 0x200A              ; not-address: chunk x offset
V_T1    EQU 0x200B              ; not-address: chunk y offset
V_T2    EQU 0x200C              ; not-address: chunk number
V_BX    EQU 0x200D              ; not-address: word: 8 * dx (mirrored: plus 8 w - 16)
V_BY    EQU 0x200F              ; not-address: word: 16 + 8 * dy  
LIST    EQU 0x2020              ; not-address: NSPR entries of 4 bytes: x low, attribute 3 (ink, mirror, x bit 8), y low, chunk
SLOT_OF EQU 0x3180              ; not-address: row -> pattern slot, 0xFF = not resident (128 bytes)
ROW_OF  EQU 0x3200              ; not-address: slot -> row, 0xFF = none (64 bytes)
MARK    EQU 0x3240              ; not-address: slot -> generation of the last commit that showed it (64 bytes)
PT_LO   EQU 0x3300              ; not-address: pointer table, 256 slots: stream address low
PT_HI   EQU 0x3400              ; not-address: stream address high
EN_LO   EQU 0x3500              ; not-address: entry address low
EN_HI   EQU 0x3600              ; not-address: entry address high, 0 = empty slot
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
        ld (V_SEEN),a
        xor a
        ld (V_N),a
        pop af
        ld iy,SITE_LOCAL_ENTITY_FIRST
        ret

; ---- local.frame.wait.halt: replaces EI / HALT / DI by CALL h_wait ------------------------------------------------
h_wait: push af
        ld a,(V_SEEN)
        or a
        jr z,w_hide
        xor a
        ld (V_SEEN),a
        pop af
w_ei:   ei
w_halt: halt
        di
        ret
w_hide: push bc
        call hide_all
        pop bc
        pop af
        jr w_ei

; hide_all: sprites 0 .. V_PREV - 1 hidden. AF, BC lost.
hide_all:
        ld a,(V_PREV)
        or a
        ret z
        ld b,a
        xor a
        ld (V_PREV),a
        ld c,a
ha_l:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz ha_l
        ret

; ---- local.plot.note: JP h_note replaces CALL frame lookup (IY = entity, B and C live for the original) ---------
h_note: push af
        push bc
        push de
        push hl
        push ix
        ld a,(V_INPASS)
        or a
        jp z,n_orig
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
        ld h,a                  ; HL = the entry: flag, w, h, chunks, ink, then 3 bytes per chunk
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
        ld (V_INK),a
        inc hl
        push hl                 ; first chunk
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
n_vis:  ld a,d                  ; BY = 16 + 8 dy
        call sx8
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,16
        add hl,de
        ld (V_BY),hl
        ld a,(iy+1)
        ld hl,SITE_LOCAL_SCROLL_X
        sub (hl)                ; dx, signed
        call sx8
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_MIR)
        or a
        jr z,n_bx
        ld a,b                  ; mirrored: 8 w - 16 added
        add a,a
        add a,a
        add a,a
        sub 16
        ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
n_bx:   ld (V_BX),hl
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
        ld a,(V_INK)
neg_ink:
        add a,a
        add a,a
        add a,a
        add a,a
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
        jr n_out
n_off:  pop hl                  ; not on screen: the original returns without the erase mark
n_out:  pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret                     ; the plotter's own return to the plot loop
n_orig: pop ix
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

; ---- local.copier.tail: JP h_commit replaces POP HL / POP BC / POP AF -----------------------------------------------
h_commit:
        pop hl
        pop bc
        pop af
        push af
        push bc
        push hl
        push de
        push ix
        xor a
        ld (V_INPASS),a
        ld a,(V_GEN)
        inc a
        jr nz,c_gen
        ld hl,MARK              ; the generation wrapped: forget every mark
        ld b,64
c_clr:  ld (hl),a
        inc l
        djnz c_clr
        ld a,1
c_gen:  ld (V_GEN),a
        xor a
        ld (V_IDX),a
        ld ix,LIST
c_loop: ld a,(V_IDX)
        ld hl,V_N
        cp (hl)
        jp nc,c_end
        ld a,(ix+3)             ; chunk number: row = number / 2, half = number and 1
        srl a
        ld e,a                  ; row
        ld l,a
        set 7,l
        ld h,SLOT_OF >> 8
        ld a,(hl)
        cp 0xFF
        jr nz,c_have
c_find: ld a,(V_RR)             ; a slot not shown in this commit
        inc a
        and 63
        ld (V_RR),a
        ld l,a
        set 6,l
        ld h,MARK >> 8
        ld a,(V_GEN)
        cp (hl)
        jr z,c_find
        ld a,(V_RR)
        ld l,a                  ; the row that leaves the slot
        ld h,ROW_OF >> 8
        ld a,(hl)
        cp 0xFF
        jr z,c_free
        push hl
        ld l,a
        set 7,l
        ld h,SLOT_OF >> 8
        ld (hl),0xFF
        pop hl
c_free: ld (hl),e               ; ROW_OF[slot] = row
        ld l,e
        set 7,l
        ld h,SLOT_OF >> 8
        ld a,(V_RR)
        ld (hl),a               ; SLOT_OF[row] = slot
c_have: ld l,a
        set 6,l
        ld h,MARK >> 8
        ld a,(V_GEN)
        ld (hl),a
        ld a,l
        and 63
        ld (V_T1),a             ; slot (the upload loses BC)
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
        ld a,(V_IDX)
        nextreg 0x34,a
        ld a,(ix+0)
        nextreg 0x35,a
        ld a,(ix+2)
        nextreg 0x36,a
        ld a,(ix+1)
        nextreg 0x37,a
        ld a,(V_T1)
        or 0xC0                 ; visible, with attribute 4
        nextreg 0x38,a
        ld a,(ix+3)
        and 1
        rrca
neg_half:
        rrca                    ; the chunk's half -> bit 6
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        ld bc,4
        add ix,bc
        ld hl,V_IDX
        inc (hl)
        jp c_loop
c_end:  ld a,SLOT5_HOME
        nextreg 0x55,a
        ld a,(V_N)              ; the sprites of the last pass beyond this one's
        ld e,a
        ld a,(V_PREV)
        ld b,a
        ld a,e
        ld (V_PREV),a
        ld a,b
        sub e
        jr z,c_out
        jr c,c_out
        ld b,a
        ld c,e
c_h1:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz c_h1
c_out:  pop ix
        pop de
        pop hl
        pop bc
        pop af
        jp SITE_LOCAL_COPIER_TAIL + 3

        DEFINE HLIB_CPU_ONLY
        INCLUDE "lib/hlib_pcache.asm"

        ALIGN 16
rom_end:
        ASSERT rom_end <= 0x3100

; ---- start-up, called once by the stub (the loader stub's own bank, outside game memory) ------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n, index 1 = the colour of ink n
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
        nextreg 0x1C,0x02       ; reset the sprite clip index
        nextreg 0x19,0          ; play window: x 0-255, y 16-167
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,167
        nextreg 0x15,0x01
        ret
colours:
        db 0x00,0xFF,0xFC,0x1F,0x1C,0xF0,0xE3,0xE0
        db 0x00,0xFF,0xFC,0x1F,0x1C,0xF0,0xE3,0xE0
setup_end:

        SAVEBIN "kn_rom.bin",0x2100,rom_end-0x2100
        SAVEBIN "kn_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

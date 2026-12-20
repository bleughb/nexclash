; Mikie (Imagine, 1985, 48K) - the moving figures as hardware sprites over the unchanged screen (games/mikie.md).
; Every game address is a SITE_* name (docs/sites/mikie.json); hardware values are HW_* names.
; The two plotters run as they are, so the screen bytes stay the original's. After each plot the figure's box
; (3 bytes x 32 rows for both plotters) is read back as screen AND NOT scenery copy (the
; figure's own pixels; the plotters OR the scenery back in), and becomes 2 x 2 16 x 16 4-bit sprites in one colour:
; the ink most of those pixels show on screen at that moment (standing answer: colour differs / none). Each record
; has its own sprite slot (4 sprites, double-buffered patterns). The erase hides its record's sprites; the room
; reveal and the screen wipe of the pixel area (title, high-score, game-over and room changes) hide every sprite.
; Some figures go without the erase (the screen text overwrites them), so each plot also sweeps: a slot not plotted
; for STALE ticks of the game's frame tick is hidden.
; Stubs live in the printer buffer (never touched by the game); the work runs in the stub bank's upper page, mapped
; at slot 0 inside the hooks with interrupts off (the game's IM 2 handler can drop the interrupted return address,
; so no interrupt may land while slot 0 or the speed is the hooks'). R is kept (card patch.preserve-r: the column
; code tests R bit 7).

        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_IFF_FIXED_R

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PAGE    EQU 21          ; not-address: the stub bank's upper page (hook_page_data), slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
PORT_PATT EQU 0x5B      ; not-address: the sprite pattern upload port
POPC    EQU 0x1B00      ; not-address: the pixel-count table (256-aligned)
WORK    EQU 0x1C00      ; not-address: 32 rows x 4 bytes of the figure's pixels (256-aligned)
COUNTS  EQU 0x1D00      ; not-address: 16 x 2 pixel counts by colour index (256-aligned)
NIBS    EQU 0x1D40      ; not-address: 4 pattern bytes for the pixel pairs 00 01 10 11
NIBS_LO EQU NIBS & 0xFF   ; not-address
OBJBUF  EQU 0x1E00      ; not-address: per slot, the pattern buffer in use (0 / 1)
LASTF   EQU 0x1E10      ; not-address: per slot, the game's frame tick at its last shown plot
SHOWN   EQU 0x1E20      ; not-address: per slot, 1 while its sprites are shown
STALE   EQU 16          ; not-address: ticks without a plot after which a slot's sprites are hidden (normal gaps <= 12)
V_SPD   EQU 0x1F00      ; not-address: the caller's speed
HLIB_V_R EQU 0x1F01     ; not-address: 3 bytes
V_SLOT  EQU 0x1F04      ; not-address
V_ROWS  EQU 0x1F05      ; not-address
V_COLS  EQU 0x1F06      ; not-address
V_COL   EQU 0x1F07      ; not-address: the figure's colour index
V_P0    EQU 0x1F09      ; not-address: first pattern (128-byte units)
V_ADDR  EQU 0x1F0A      ; not-address: 2, the box's top-left screen byte
V_X     EQU 0x1F0C      ; not-address: 2, sprite x of the box's left edge
V_Y     EQU 0x1F0E      ; not-address: 2, sprite y of its top row
V_MADE  EQU 0x1F10      ; not-address: sprites made (a count, for the verifier)
NREC1   EQU 7           ; not-address: records of the main table
STRIDE1 EQU 11          ; not-address: bytes a record
NREC2   EQU 9           ; not-address: records of the second table
STRIDE2 EQU 8           ; not-address
SLOT2   EQU 7           ; not-address: first slot of the second table
NSLOT   EQU 16          ; not-address
ROWS1   EQU 32          ; not-address: the main plotter's box
COLS1   EQU 3           ; not-address
ROWS2   EQU 32          ; not-address: 16 zig-zag steps of 2 rows, 3 bytes wide: the second plotter's box
COLS2   EQU 3           ; not-address
SCN_XOR EQU (HW_SCREEN ^ SITE_LOCAL_SCENERY_COPY) >> 8
SCN_END_HI EQU (SITE_LOCAL_SCENERY_COPY >> 8) + 0x18    ; not-address: the copy is 6144 bytes (0x18 pages)
D_PLOT  EQU 109         ; not-address: R deltas (mod 128), measured by the verifier (hooklib.r_check)
D_PLOT2 EQU 109         ; not-address
D_ERASE EQU 109         ; not-address
D_REVEAL EQU 109        ; not-address
D_CLEAR EQU 109         ; not-address

        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

; ---- the hook page (slot 0 inside the hooks) ----
        ORG 0
; b_plot: main plotter exit. Stack: +0 return, +2 IFF, +4 AF, +6 the record (the plotter's PUSH IX).
b_plot: push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        ld hl,12
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_FIGURE_TABLE
        ld b,NREC1
        ld c,STRIDE1
        xor a
        call find
        ld hl,(SITE_LOCAL_PLOTTER_COLUMN+1)
        ld bc,ROWS1*256+COLS1
neg_plot:
        call make
neg_sweep:
        call sweep
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; b_plot2: second plotter exit, IX = the record, its +3/+4 = the box's screen address (the zig-zag draw: 3 bytes, 32 rows).
b_plot2:
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        push ix
        pop de
        ld hl,SITE_LOCAL_FIGURE2_TABLE
        ld b,NREC2
        ld c,STRIDE2
        ld a,SLOT2
        call find
        ld l,(ix+3)
        ld h,(ix+4)
        ld bc,ROWS2*256+COLS2
neg_plot2:
        call make
        call sweep
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; b_erase: the erase, IX = the record: its sprites hidden.
b_erase:
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        push ix
        pop de
        ld hl,SITE_FIGURE_TABLE
        ld b,NREC1
        ld c,STRIDE1
        xor a
        call find
neg_erase:
        call hide_slot
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; b_reveal: the room reveal: every sprite hidden.
b_reveal:
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
neg_reveal:
        call hide_all_sprites
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; b_clear: the screen wipe (LD (HL),L / LDIR, HL = its start): a wipe of the pixel area hides every sprite (the title,
; the high-score table, game over and the room-change screens; a wipe of the attributes or of the scenery copy does not).
b_clear:
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        ld a,h
        cp HW_SCREEN >> 8
neg_clear:
        call z,hide_all_sprites
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; sweep: every shown slot not plotted for STALE ticks of the game's frame counter is hidden (a figure the game stops
; plotting without the erase, such as a thrown object or a teacher leaving: its pixels go, so its sprites must).
sweep:  ld a,(SITE_LOCAL_FRAME_TICK)
        ld e,a
        ld hl,SHOWN
        ld bc,NSLOT*256
.s:     ld a,(hl)
        or a
        jr z,.n
        ld a,l
        sub SHOWN - LASTF
        ld l,a
        ld a,e
        sub (hl)
        ld d,a
        ld a,l
        add a,SHOWN - LASTF
        ld l,a
        ld a,d
        cp STALE
        jr c,.n
        push hl
        push bc
        push de
        ld a,c
        call hide_slot
        pop de
        pop bc
        pop hl
.n:     inc l
        inc c
        djnz .s
        ret

; find: HL = table, DE = record, B = records, C = stride, A = first slot -> A = slot, or 0xFF. BC, HL lost.
find:
.l:     push af
        or a
        push hl
        sbc hl,de
        pop hl
        jr z,.f
        pop af
        inc a
        push de
        ld e,c
        ld d,0
        add hl,de
        pop de
        djnz .l
        ld a,0xFF
        ret
.f:     pop af
        ret

; hide_slot: A = slot (0xFF: none) -> its 4 sprites hidden. A, B, HL lost.
hide_slot:
        cp 0xFF
        ret z
        ld l,a
        ld h,SHOWN >> 8
        push af
        ld a,l
        add a,SHOWN & 0xFF
        ld l,a
        ld (hl),0
        pop af
        add a,a
        add a,a
        ld b,4
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; hide_all_sprites: sprites 0-63 hidden. A, B, HL lost.
hide_all_sprites:
        ld hl,SHOWN
        ld b,NSLOT
        xor a
.z:     ld (hl),a
        inc l
        djnz .z
        ld b,NSLOT*4
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; make: HL = the box's top-left screen byte, B = rows, C = columns, A = slot (0xFF: none) -> the slot's 4 sprites
; show the box's figure pixels (screen AND NOT scenery copy) in the colour most of them show. Keeps nothing.
make:   cp 0xFF
        ret z
        ld (V_SLOT),a
        ld (V_ADDR),hl
        ld a,b
        ld (V_ROWS),a
        ld a,c
        ld (V_COLS),a
        push hl
        ld hl,WORK              ; WORK (128) cleared; COUNTS (32) cleared
        ld b,64
        xor a
.z:     ld (hl),a
        inc l
        ld (hl),a
        inc l
        djnz .z
        ld hl,COUNTS
        ld b,16
.z2:    ld (hl),a
        inc l
        ld (hl),a
        inc l
        djnz .z2
        pop hl
        ld de,WORK
        ld a,(V_ROWS)
        ld b,a
.row:   push bc
        push hl
        push de
        ld a,(V_COLS)
        ld b,a
.col:   ld c,h
        ld a,h
        xor SCN_XOR
        ld h,a
        ld a,(hl)               ; the scenery copy's byte
        cpl
        ld h,c
        and (hl)                ; the screen's byte AND NOT scenery: the figure's pixels
        ld (de),a
        or a
        jr z,.nc
        push hl
        push bc
        ld c,a
        ld a,h                  ; HL = the cell's attribute
        rrca
        rrca
        rrca
        and 3
        or HW_ATTR >> 8
        ld h,a
        ld a,(hl)
        ld b,a
        and 7
        jr z,.blk
        ld l,a
        ld a,b
        rrca
        rrca
        rrca
        and 8
        or l
        jr .ink
.blk:   ld a,8                  ; black ink: index 8
.ink:   add a,a
        ld l,c                  ; A = the byte's pixel count (POPC table)
        ld h,POPC >> 8
        ld c,a
        ld a,(hl)
        ld l,c
        ld h,COUNTS >> 8
        add a,(hl)
        ld (hl),a
        jr nc,.p0
        inc l
        inc (hl)
.p0:    pop bc
        pop hl
.nc:    inc l
        inc de
        djnz .col
        pop de
        ld a,e
        add a,4
        ld e,a
        pop hl
        inc h                   ; the next screen row
        ld a,h
        and 7
        jr nz,.same
        ld a,l
        add a,32
        ld l,a
        jr c,.same
        ld a,h
        sub 8
        ld h,a
.same:  pop bc
        ld a,h
        cp HW_ATTR >> 8         ; below the screen's last row: stop
        jr nc,.done
        djnz .row
.done:
; the colour: the index with the most pixels (ties: the lower index; none: 0)
        ld hl,COUNTS+2
        ld de,0
        ld c,0
        ld b,1
.ch:    ld a,(hl)
        inc l
        push hl
        ld h,(hl)
        ld l,a
        push hl
        or a
        sbc hl,de
        pop hl
        jr z,.nx
        jr c,.nx
        ex de,hl
        ld c,b
.nx:    pop hl
        inc l
        inc b
        ld a,b
        cp 16
        jr nz,.ch
        ld a,c
        or a
        jr nz,.some
        ld a,(V_SLOT)           ; no pixel: the slot's sprites hidden, nothing uploaded
        jp hide_slot
.some:  ld (V_COL),a
neg_colour:
        ld hl,NIBS              ; NIBS = 0, c, c << 4, c << 4 | c
        ld (hl),0
        inc l
        ld (hl),a
        add a,a
        add a,a
        add a,a
        add a,a
        inc l
        ld (hl),a
        or c
        inc l
        ld (hl),a
; sprite position of the box: x = 32 + 8 * column, y = 32 + row
        ld hl,(V_ADDR)
        ld a,l
        and 31
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_X),hl
        ex de,hl
        ld a,h                  ; row = (H & 7) | ((L >> 2) & 0x38) | ((H << 3) & 0xC0)
        and 7
        ld c,a
        ld a,l
        rrca
        rrca
        and 0x38
        or c
        ld c,a
        ld a,h
        rlca
        rlca
        rlca
        and 0xC0
        or c
        ld l,a
        ld h,0
        ld bc,32
        add hl,bc
        ld (V_Y),hl
; the other pattern buffer of this slot
        ld a,(V_SLOT)
        ld l,a
        ld h,OBJBUF >> 8
        ld a,(hl)
        xor 1
        ld (hl),a
        ld c,a
        ld a,(V_SLOT)
        add a,a
        add a,c
        add a,a
        add a,a
        ld (V_P0),a
        ld b,0
.pj:    push bc
        ld a,(V_P0)
        add a,b
        srl a
        jr nc,.e
        or 0x80
.e:     push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld a,b                  ; DE = WORK + 64 * (j >> 1) + 2 * (j & 1)
        and 2
        rrca
        rrca
        rrca
        ld e,a
        ld a,b
        and 1
        add a,a
        add a,e
        ld e,a
        ld d,WORK >> 8
        ld h,16
.pr:    ld a,(de)
        call outb
        inc e
        ld a,(de)
        call outb
        ld a,e
        add a,3
        ld e,a
        dec h
        jr nz,.pr
        pop bc
        push bc
        ld a,(V_SLOT)           ; sprite 4 * slot + j
        add a,a
        add a,a
        add a,b
        nextreg 0x34,a
        ld hl,(V_X)
        bit 0,b
        jr z,.x0
        ld de,16
        add hl,de
.x0:    ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld c,a
        ld hl,(V_Y)
        bit 1,b
        jr z,.y0
        ld de,16
        add hl,de
.y0:    ld a,l
        nextreg 0x36,a
        ld a,c
        nextreg 0x37,a
        ld a,(V_P0)
        add a,b
        ld c,a
        srl a
        and 63
        or 0xC0
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld c,a
        ld a,h
        and 1
        or c
        nextreg 0x39,a
        pop bc
        inc b
        ld a,b
        cp 4
        jp nz,.pj
        ld a,(V_MADE)
        inc a
        ld (V_MADE),a
        ld a,(V_SLOT)           ; shown, at this tick
        add a,SHOWN & 0xFF
        ld l,a
        ld h,SHOWN >> 8
        ld (hl),1
        sub SHOWN - LASTF
        ld l,a
        ld a,(SITE_LOCAL_FRAME_TICK)
        ld (hl),a
        ret

; outb: A = 8 pixels -> 4 pattern bytes (two 4-bit pixels each) from NIBS. Keeps BC, DE, HL.
outb:   or a
        jr z,.zero
        push bc
        push hl
        ld c,a
        ld h,NIBS >> 8
        ld b,4
.o:     ld a,c
        rlca
        rlca
        ld c,a
        and 3
        or NIBS_LO
        ld l,a
        ld a,(hl)
        out (PORT_PATT),a
        djnz .o
        pop hl
        pop bc
        ret
.zero:  out (PORT_PATT),a
        out (PORT_PATT),a
        out (PORT_PATT),a
        out (PORT_PATT),a
        ret

        INCLUDE "lib/hlib_r.asm"

; POPC: the pixel count of each byte value (256-aligned)
        ORG POPC
        db 0,1,1,2,1,2,2,3,1,2,2,3,2,3,3,4
        db 1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5
        db 1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7
        db 1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7
        db 2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6
        db 3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7
        db 3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7
        db 4,5,5,6,5,6,6,7,5,6,6,7,6,7,7,8
page_end:

; ---- the stubs (printer buffer) ----
; Each: the displaced instruction where the stack must be the game's, then AF and the caller's IFF saved, DI,
; slot 0 = the hook page, R latched; the body; R set, slot 0 back to the ROM, IFF back, the displaced rest.
        MACRO ENTER
        push af
        HLIB_IFF_DI
        push af
        nextreg HW_NR_MMU0,PAGE
        HLIB_R_IN
        ENDM

        ORG SITE_SCRATCH_AREA
; ---- LD SP,(saved SP) at the plotter's exit -> JP s_plot / NOP ----
s_plot: ld sp,(SITE_LOCAL_SP_SAVE)
        ENTER
        call b_plot
        ld a,D_PLOT
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        jp SITE_PLOTTER_EXIT+4
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        jp SITE_PLOTTER_EXIT+4

; ---- LD SP,(saved SP) at the second plotter's exit -> JP s_plot2 / NOP ----
s_plot2:
        ld sp,(SITE_LOCAL_SP_SAVE)
        ENTER
        call b_plot2
        ld a,D_PLOT2
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        jp SITE_LOCAL_PLOTTER2_EXIT+4
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        jp SITE_LOCAL_PLOTTER2_EXIT+4

; ---- CALL coord-to-screen at the erase's entry -> JP s_erase ----
s_erase:
        ENTER
        call b_erase
        ld a,D_ERASE
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        call SITE_LOCAL_COORD_SCREEN
        jp SITE_COPIER_ENTRY+3
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        call SITE_LOCAL_COORD_SCREEN
        jp SITE_COPIER_ENTRY+3

; ---- LD H,scenery / LD D,scenery end at the room reveal -> JP s_reveal / NOP ----
s_reveal:
        ENTER
        call b_reveal
        ld a,D_REVEAL
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        ld h,SITE_LOCAL_SCENERY_COPY >> 8
        ld d,SCN_END_HI
        jp SITE_SCREEN_CLEAR+4
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        ld h,SITE_LOCAL_SCENERY_COPY >> 8
        ld d,SCN_END_HI
        jp SITE_SCREEN_CLEAR+4

; ---- LD (HL),L / LDIR at the screen wipe -> JP s_clear ----
s_clear:
        ENTER
        call b_clear
        ld a,D_CLEAR
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        ld (hl),l
        ldir
        jp SITE_LOCAL_SCREEN_WIPE+3
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        ld (hl),l
        ldir
        jp SITE_LOCAL_SCREEN_WIPE+3
stub_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; indices 1-15: the Spectrum colours (1-7, 8 = black, 9-15 bright)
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
        nextreg 0x15,0x01       ; sprites on
        ret
colours:                        ; RRRGGGBB
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "mikie_page.bin",0,page_end
        SAVEBIN "mikie_stubs.bin",SITE_SCRATCH_AREA,stub_end-SITE_SCRATCH_AREA
        SAVEBIN "mikie_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

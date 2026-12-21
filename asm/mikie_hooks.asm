; Mikie (Imagine, 1985, 48K) - the moving figures as hardware sprites over the unchanged screen (games/mikie.md).
; Every game address is a SITE_* name (docs/sites/mikie.json); hardware values are HW_* names.
; The two plotters run as they are, so the screen bytes stay the original's. After each plot the figure is shown
; as 2 x 2 16 x 16 4-bit sprites built from the figure itself, never from the screen: the build (nexclash/mikie.py
; make_pages) turns every graphic the plotters can use into sprite patterns once: ink where the graphic has a pixel,
; paper inside its outline (the graphic filled from outside), see-through outside it (owner rule 2026-12-21:
; "default shouldn't be see through"). Pattern value 1 = ink, 2 = paper; each record's slot has its own palette
; offset, set at each plot to the ink and the paper most of the figure's cells show (standing answer: colour
; differs / none). Box cells the plotter leaves undrawn (the figure behind a desk: the depth table under the box,
; the same test as the column code) stay see-through. Depth: the last plotted figure is in front (the plot order,
; as on the original screen): each show takes the next sprite group above every other; the groups are packed down
; when the top is reached. The upload is skipped when the slot's graphic, place and box are unchanged (the
; patterns in its buffer are still right). The erase hides its record's sprites; the room reveal and the screen
; wipe of the pixel area (title, high-score, game-over and room changes) hide every sprite. Some figures go
; without the erase (the screen text overwrites them), so each plot also sweeps: a slot not plotted for STALE ticks
; of the game's frame tick is hidden.
; Stubs live in the printer buffer (never touched by the game); the work runs in the stub bank's upper page, mapped
; at slot 0 inside the hooks with interrupts off (the game's IM 2 handler can drop the interrupted return address,
; so no interrupt may land while slot 0 or the speed is the hooks'); the pattern and count pages are mapped at
; slot 1 there and the ROM given back before the stub returns. R is kept (card patch.preserve-r: the column code
; tests R bit 7).

        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_IFF_FIXED_R

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
PAGE    EQU 21          ; not-address: the stub bank's upper page (hook_page_data), slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
PBASE   EQU 24          ; not-address: first 8K page of the sprite patterns (16 graphics a page, 512 bytes each)
CBASE   EQU 36          ; not-address: first 8K page of the cell counts (64 graphics a page, 128 bytes each: 8 row alignments)
GBASE   EQU 39          ; not-address: first 8K page of the build's graphic copies (64 a page, 128 bytes each: the 96 source bytes)
NFRAMES EQU 40          ; not-address: words in the frame table (graphic index = frame x 4 + shift)
N2      EQU 160         ; not-address: graphic index of the second plotter's first shift
SLOT1   EQU 0x2000      ; not-address: slot 1, where the pattern and count pages are mapped inside the hooks
PORT_PATT EQU 0x5B      ; not-address: the sprite pattern upload port
PORT_ATTR EQU 0x57      ; not-address: the sprite attribute upload port
NREC1   EQU 7           ; not-address: records of the main table
STRIDE1 EQU 11          ; not-address: bytes a record
NREC2   EQU 9           ; not-address: records of the second table
STRIDE2 EQU 8           ; not-address
SLOT2   EQU 7           ; not-address: first slot of the second table
NSLOT   EQU 16          ; not-address
NGRP    EQU 32          ; not-address: sprite groups of 4
STALE   EQU 16          ; not-address: ticks without a plot after which a slot's sprites are hidden (normal gaps <= 12)
SCN_END_HI EQU (SITE_LOCAL_SCENERY_COPY >> 8) + 0x18    ; not-address: the copy is 6144 bytes (0x18 pages)
D_PLOT  EQU 109         ; not-address: R deltas (mod 128), measured by the verifier (hooklib.r_check)
D_PLOT2 EQU 109         ; not-address
D_ERASE EQU 109         ; not-address
D_REVEAL EQU 109        ; not-address
D_CLEAR EQU 110         ; not-address (the stub's tail is the LDIR alone: LD (HL),L runs in b_clear)

; work areas in the hook page (assembled with their start values at the end of the page)
SHADOW  EQU 0x1A00      ; not-address: per slot, its 4 sprites' 5 attribute bytes (20 bytes a slot)
GOK     EQU 0x1B40      ; not-address: per graphic: 0 not compared since the last wipe, 1 the build's, 2 differs
VIS     EQU 0x1C00      ; not-address: 32 figure rows: bit k = byte column k is drawn (256-aligned)
CELLV   EQU 0x1C20      ; not-address: 5 cell rows: bit k = a drawn row of column k in the cell
INKC    EQU 0x1C40      ; not-address: 16 words, figure pixels by ink index
PAPC    EQU 0x1C60      ; not-address: 16 words, by paper index
CELLC   EQU 0x1C80      ; not-address: per slot, its CELLV (8 bytes a slot)
KEYS    EQU 0x1600      ; not-address: per slot, the key of its last plot (32 bytes a slot; 0xFF none)
OBJBUF  EQU 0x1E00      ; not-address: per slot, the pattern buffer in use (0 / 1)
LASTF   EQU 0x1E10      ; not-address: per slot, the game's frame tick at its last shown plot
SHOWN   EQU 0x1E20      ; not-address: per slot, 1 while its sprites are shown
GRP     EQU 0x1E30      ; not-address: per slot, its sprite group (0xFF none)
OWNER   EQU 0x1E40      ; not-address: per group, its slot (0xFF none)
BUFK    EQU 0x1E60      ; not-address: per slot, the graphic its buffer holds (0xFF none)
BUFV    EQU 0x1200      ; not-address: per slot, the VIS its buffer was sent with (32 bytes a slot)
V_SPD   EQU 0x1F00      ; not-address: the caller's speed
HLIB_V_R EQU 0x1F01     ; not-address: 3 bytes
V_SLOT  EQU 0x1F04      ; not-address
V_N     EQU 0x1F05      ; not-address: the graphic index
V_COL0  EQU 0x1F06      ; not-address: the figure's first byte column
V_ROW0  EQU 0x1F07      ; not-address: the figure's first row
V_X     EQU 0x1F08      ; not-address: the record's x
V_P0    EQU 0x1F09      ; not-address: first pattern (128-byte units)
V_UP    EQU 0x1F0A      ; not-address: 1 = new patterns to make
V_BX    EQU 0x1F0B      ; not-address: the box's first byte column
V_BY    EQU 0x1F0C      ; not-address: the box's first row
V_C     EQU 0x1F0D      ; not-address: the figure's depth level
V_BIT   EQU 0x1F0E      ; not-address
V_LEN   EQU 0x1F0F      ; not-address
V_MADE  EQU 0x1F10      ; not-address: sprites made (a count, for the verifier)
V_NEXTG EQU 0x1F12      ; not-address: the next free sprite group (all above it free)
V_ALL   EQU 0x1F13      ; not-address: AND of VIS
V_DEBT  EQU 0x1F15      ; not-address: wipe/reveal hook time not yet repaid, in wipe bytes (one byte at 28 MHz saves ~18 T)
V_RN    EQU 0x1F16      ; not-address: wipe bytes run at 28 MHz in this call
V_RD    EQU 0x1F17      ; not-address: the R delta the wipe stub sets (D_CLEAR + 2 per byte run here)
V_LS    EQU 0x1F18      ; not-address: 2, the video line at the hook's start
DOVER   EQU 15          ; not-address: wipe bytes for a stub call's 3.5 MHz part (entry, speed latch, exit: ~280 T)
V_DE0   EQU 0x1F1C      ; not-address: 2, the depth cell of the box's first column
V_REC   EQU 0x1F1E      ; not-address: 2, the record
V_INK   EQU 0x1F20      ; not-address
V_PAP   EQU 0x1F21      ; not-address
V_RB    EQU 0x1F22      ; not-address
V_RBITS EQU 0x1F23      ; not-address: the drawn columns of the pattern row being sent
OUTX    EQU 2           ; not-address: pattern pixels left of the graphic (the 1-pixel outline's room; nexclash/mikie.py OUTX)
V_KEY   EQU 0x1F40      ; not-address: NKEY bytes, this plot's key: graphic, place, box, R bit 7, depth level and
                        ; pointer, the 15 depth bytes under the box (the table changes under a still figure)
NKEY    EQU 24          ; not-address
V_SRC   EQU 0x1F2E      ; not-address: 2, the live graphic's first source byte (the build's copy order)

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
        ld (V_REC),de
        ld hl,SITE_FIGURE_TABLE
        ld b,NREC1
        ld c,STRIDE1
        xor a
        call find
neg_plot:
        call plot1
neg_sweep:
        call sweep
        nextreg HW_NR_MMU0+1,ROMPG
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
neg_plot2:
        call plot2
        call sweep
        nextreg HW_NR_MMU0+1,ROMPG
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
        call lnow
        ld (V_LS),hl
neg_reveal:
        call hide_all_sprites
        call debt_add
        HLIB_SPEED_OUT V_SPD
        pop hl
        pop de
        pop bc
        ret

; b_clear: the screen wipe (LD (HL),L / LDIR, HL = its start): a wipe of the pixel area hides every sprite (the title,
; the high-score table, game over and the room-change screens; a wipe of the attributes or of the scenery copy does not).
; Pace repay (card patch.pace-limiter: the game's own work repays the hooks' debt): the reveal and wipe hooks run
; with interrupts off between the game's frame waits, so their time delays the game's next HALT pause (0xAD8C) and
; can push it past an interrupt: the whole game then runs one frame late. Their time (video lines, plus DOVER for
; the 3.5 MHz part) is kept in V_DEBT and repaid here: the first V_DEBT bytes of a wipe of 256 bytes or more run at
; 28 MHz, so the wipe ends when the original's would. The stub's R delta grows by 2 per byte taken from its LDIR.
b_clear:
        push bc
        push de
        push hl
        HLIB_SPEED_IN V_SPD
        ld (hl),l               ; the wipe's first byte (the stub's tail is the LDIR alone)
        ld a,h
        push af
        call lnow
        ld (V_LS),hl
        pop af
        cp HW_SCREEN >> 8
neg_clear:
        call z,hide_all_sprites
        call debt_add
        pop hl
        pop de
        pop bc
        ld a,D_CLEAR
        ld (V_RD),a
        ld a,(V_DEBT)
        or a
        jp z,bclr_x
        inc b
        dec b
        jp z,bclr_x                 ; under 256 bytes: nothing repaid here
        ld (V_RN),a
        push bc
        ld c,a
        ld b,0
neg_repay:
        ldir                    ; the wipe's first V_RN bytes at 28 MHz
        pop bc
        push hl
        ld hl,V_RN
        ld a,c
        sub (hl)
        ld c,a
        ld a,b
        sbc a,0
        ld b,a
        ld a,(hl)
        add a,a
        add a,D_CLEAR
        ld (V_RD),a
        pop hl
        xor a
        ld (V_DEBT),a
bclr_x: HLIB_SPEED_OUT V_SPD
        ret

; lnow: HL = the video line (NR 0x1E / 0x1F, read until the MSB holds still). AF, BC lost.
lnow:   ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; debt_add: V_DEBT += the wipe bytes worth the lines since V_LS (12 a line) + DOVER, at most 255. AF, BC, DE, HL lost.
debt_add:
        call lnow
        ld de,(V_LS)
        or a
        sbc hl,de
        jr nc,.p
        ld de,312
        add hl,de
.p:     ld a,h
        or a
        jr nz,.cap
        ld a,l
        cp 20
        jr nc,.cap
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,a
        add a,DOVER
        ld e,a
        ld a,(V_DEBT)
        add a,e
        jr nc,.s
.cap:   ld a,255
.s:     ld (V_DEBT),a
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

; ---- the sprite groups: the last shown slot is the top group ----
; hide_group: A = group -> its 4 sprites hidden (4 attribute bytes each, byte 3 = 0). A, BC lost.
hide_group:
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,16*256+PORT_ATTR
        xor a
.h:     out (c),a
        djnz .h
        ret

; hide_slot: A = slot (0xFF: none) -> its sprites hidden. A, BC, HL lost.
hide_slot:
        cp 0xFF
        ret z
        ld h,SHOWN >> 8
        add a,SHOWN & 0xFF
        ld l,a
        ld (hl),0
        add a,GRP - SHOWN
        ld l,a
        ld a,(hl)
        cp 0xFF
        ret z
        ld (hl),0xFF
        add a,OWNER & 0xFF
        ld l,a
        ld (hl),0xFF
        sub OWNER & 0xFF
        jr hide_group

; hide_all_sprites: sprites 0-127 hidden, every group free, every slot's key void, every graphic compared again.
; A, BC, HL lost.
hide_all_sprites:
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,PORT_ATTR
        ld h,128
.h:     ld b,4
.h4:    out (c),a
        djnz .h4
        dec h
        jr nz,.h
        ld hl,SHOWN
        ld b,NSLOT
.z:     ld (hl),a
        inc l
        djnz .z
        ld (V_NEXTG),a
        ld hl,GOK
        ld b,N2+4
.g:     ld (hl),a
        inc l
        djnz .g
        ld a,0xFF
        ld hl,GRP
        ld b,NSLOT+NGRP         ; GRP and OWNER are one run
.f:     ld (hl),a
        inc l
        djnz .f
        ld hl,KEYS
        ld de,32
        ld b,NSLOT
.k:     ld (hl),0xFF
        add hl,de
        djnz .k
        ret

; write_shadow: A = group, E = slot -> the slot's 20 attribute bytes written at the group. A, BC, HL lost.
write_shadow:
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        add a,a
        add a,a
        ld l,a
        add a,a
        add a,a
        add a,l                 ; 20 x slot
        ld l,a
        ld h,SHADOW >> 8
        jr nc,.n
        inc h
.n:     ld bc,20*256+PORT_ATTR
        otir
        ret

; compact: the shown groups packed down to 0.. in their order (the top stays the top). Keeps nothing.
compact:
        ld d,0                  ; the next packed group
        ld e,0                  ; the group looked at
.g:     ld a,e
        add a,OWNER & 0xFF
        ld l,a
        ld h,OWNER >> 8
        ld a,(hl)
        cp 0xFF
        jr z,.n
        push de
        ld c,a                  ; the slot
        ld a,e
        cp d
        jr z,.same
        ld (hl),0xFF            ; its old group free
        ld a,d
        add a,OWNER & 0xFF
        ld l,a
        ld (hl),c
        ld a,c
        add a,GRP & 0xFF
        ld l,a
        ld (hl),d
        push de
        ld a,d
        ld e,c
        call write_shadow
        pop de
        ld a,e
        call hide_group
.same:  pop de
        inc d
.n:     inc e
        ld a,e
        cp NGRP
        jr nz,.g
        ld a,d
        ld (V_NEXTG),a
        ret

; raise: the slot's group freed and hidden unless it is already the top one (the slot is shown again on top). Keeps nothing.
raise:  ld a,(V_SLOT)
        add a,GRP & 0xFF
        ld l,a
        ld h,GRP >> 8
        ld a,(hl)
        cp 0xFF
        ret z
        ld c,a
        ld a,(V_NEXTG)
        dec a
        cp c
        ret z                   ; already the top group
        ld (hl),0xFF
        ld a,c
        add a,OWNER & 0xFF
        ld l,a
        ld (hl),0xFF
        ld a,c
        jp hide_group

; ensure_group: the slot gets the next group if it has none (packing the groups down first when none is left).
; -> A = its group. Keeps nothing.
ensure_group:
        ld a,(V_SLOT)
        add a,GRP & 0xFF
        ld l,a
        ld h,GRP >> 8
        ld a,(hl)
        cp 0xFF
        ret nz
        ld a,(V_NEXTG)
        cp NGRP
        call z,compact
        ld a,(V_SLOT)
        ld c,a
        add a,GRP & 0xFF
        ld l,a
        ld h,GRP >> 8
        ld a,(V_NEXTG)
        ld (hl),a
        ld b,a
        inc a
        ld (V_NEXTG),a
        ld a,b
        add a,OWNER & 0xFF
        ld l,a
        ld (hl),c
        ld a,b
        ret

; ---- the plots ----
; plot1: A = slot of the main plotter's record (V_REC) or 0xFF. Keeps nothing.
plot1:  cp 0xFF
        ret z
        ld (V_SLOT),a
        ld hl,(V_REC)
        inc hl
        ld a,(hl)
        ld (V_X),a
        inc hl
        ld a,(hl)
        ld (V_ROW0),a
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; the frame
        cp NFRAMES
        jp nc,hide_cur
        ld c,a
        ld hl,(SITE_LOCAL_SHIFT_LOOKUP+1)    ; the plotter's second mode (local.plotter.mode2): no sprite
        ld de,SITE_LOCAL_SHIFT_TABLE
        or a
        sbc hl,de
        jp nz,hide_cur
        ld a,c
        add a,a
        add a,a
        ld b,a
        ld a,(V_X)
        and 6
        rrca
        add a,b
        ld (V_N),a
        ld a,c                  ; the graphic: frame table word + shift table word, as the plotter makes it
        add a,a
        ld l,a
        ld h,0
        ld de,SITE_LOCAL_FRAME_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(V_X)
        and 6
        ld l,a
        ld h,0
        push de
        ld de,SITE_LOCAL_SHIFT_TABLE
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop de
        add hl,de
        ld de,(SITE_LOCAL_GRAPHIC_BASE)
        or a
        sbc hl,de
        jp nz,hide_cur          ; not the graphic the patterns were made from: no sprite
        ld hl,32                ; the build's copy starts at byte column 0's first row
        add hl,de
        ld (V_SRC),hl
        ld a,(V_X)
        rrca
        rrca
        rrca
        and 31
        ld (V_COL0),a
        ld hl,V_KEY
        ld a,(V_N)
        ld (hl),a
        inc l
        ld a,(V_X)
        ld (hl),a
        inc l
        ld a,(V_ROW0)
        ld (hl),a
        inc l
        ld de,(SITE_LOCAL_BOX_XY)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(HLIB_V_R)
        and 0x80
        ld (hl),a
        inc l
        ld a,(SITE_LOCAL_DEPTH_LEVEL+1)
        ld (hl),a
        inc l
        ld de,(SITE_LOCAL_DEPTH_PTR+1)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ex de,hl                ; the 15 depth bytes: 5 a box column, stride 24
        ld bc,19
        ldi
        ldi
        ldi
        ldi
        ldi
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        ldi
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        ldi
        call key_check
        ld a,(V_UP)
        or a
        jp z,fig_common
        call gcheck
        jp nz,hide_void
neg_vis:
        call vis1
        jp fig_common

; plot2: A = slot of the second plotter's record (IX) or 0xFF. Keeps nothing.
plot2:  cp 0xFF
        ret z
        ld (V_SLOT),a
        ld a,(ix+1)
        ld (V_X),a
        and 6
        ld c,a
        rrca
        add a,N2
        ld (V_N),a
        ld l,c
        ld h,0
        ld de,SITE_LOCAL_FIGURE2_SHIFTS
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld e,(ix+5)
        ld d,(ix+6)
        ld (V_SRC),de
        or a
        sbc hl,de
        jp nz,hide_cur
        ld l,(ix+3)
        ld h,(ix+4)
        ld a,l
        and 31
        ld (V_COL0),a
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
        ld (V_ROW0),a
        ld de,V_KEY
        ld a,(V_N)
        ld (de),a
        inc e
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        inc e
        xor a
        ld b,NKEY-3
.k0:    ld (de),a
        inc e
        djnz .k0
        call key_check
        ld a,(V_UP)
        or a
        jr z,fig_common
        call gcheck
        jp nz,hide_void
        ld hl,VIS               ; the second plotter draws every row of its box
        ld b,32
        ld a,7
.v:     ld (hl),a
        inc l
        djnz .v
        ; fall through

; fig_common: V_SLOT, V_N, V_COL0, V_ROW0; V_UP = 1 with VIS made, 0 = the buffer's patterns still right.
fig_common:
        ld a,(V_UP)
        or a
        jr z,.cached
        call upload
        call cellv
        jr .col
.cached:
        ld a,(V_SLOT)
        add a,a
        add a,a
        add a,a
        add a,CELLC & 0xFF
        ld l,a
        ld h,CELLC >> 8
        ld de,CELLV
        ld bc,5
        ldir
.col:   call colours
        or a
        jr z,hide_cur
        jp show

; hide_void: the graphic differs from the build's (the game's overlay): no sprite, the original's pixels show; the key
; voided so the next plot looks again.
hide_void:
        call key_addr
        ld (hl),0xFF
hide_cur:
        ld a,(V_SLOT)
        jp hide_slot

; gcheck: the live graphic (V_SRC, 96 bytes) against the build's copy, once a graphic until the next screen wipe.
; -> Z = the build's, NZ = differs. Slot 1 left at the copy's page. Keeps nothing.
gcheck: ld a,(V_N)
        ld l,a
        ld h,GOK >> 8
        ld a,l
        add a,GOK & 0xFF
        ld l,a
        ld a,(hl)
        dec a
        ret z                   ; 1: the build's
        dec a
        jr z,.nz                ; 2: differs
        push hl
        ld a,(V_N)              ; slot 1 = GBASE + n / 64, DE = SLOT1 + (n AND 63) x 128
        rlca
        rlca
        and 3
        add a,GBASE
        nextreg HW_NR_MMU0+1,a
        ld a,(V_N)
        and 63
        srl a
        ld d,a
        ld a,0
        rra
        ld e,a
        ld a,d
        or SLOT1 >> 8
        ld d,a
        ld hl,(V_SRC)
        ld b,96
.c:     ld a,(de)
        cp (hl)
        jr nz,.bad
        inc hl
        inc de
        djnz .c
        pop hl
        ld (hl),1
        xor a
        ret
.bad:   pop hl
        ld (hl),2
.nz:    or 1
        ret

; key_check: V_KEY against the slot's KEYS entry: V_UP = 0 if the same, else 1 (and the entry takes V_KEY). Keeps nothing.
key_check:
        call key_addr
        ex de,hl
        ld hl,V_KEY
        ld bc,NKEY*256
.c:     ld a,(de)
        cp (hl)
        jr z,.s
        ld c,1
        ld a,(hl)
        ld (de),a
.s:     inc e
        inc l
        djnz .c
        ld a,c
        ld (V_UP),a
        ret

; key_addr: -> HL = the slot's KEYS entry. A lost.
key_addr:
        ld a,(V_SLOT)
        rrca
        rrca
        rrca
        ld l,a
        and 0x1F
        add a,KEYS >> 8
        ld h,a
        ld a,l
        and 0xE0
        ld l,a
        ret

; vis1: VIS from the box and the depth table, the column code's own test: a box cell is drawn when its depth byte is
; >= the figure's level, except an equal byte with R bit 7 set (the plotter's skip flag) in the first four steps.
; Box row rb is figure row rb + box y - figure y. Keeps nothing.
vis1:   ld a,(SITE_LOCAL_DEPTH_LEVEL+1)
        ld b,a
        ld a,21
        sub b
        ld (V_C),a
        ld hl,(SITE_LOCAL_DEPTH_PTR+1)
        ld (V_DE0),hl
        ld a,(SITE_LOCAL_BOX_XY)
        rrca
        rrca
        rrca
        and 31
        ld (V_BX),a
        ld a,(SITE_LOCAL_BOX_XY+1)
        ld (V_BY),a
        ; fast: the box is the figure's and every one of its 15 cells passes: every row of every column drawn
        ld hl,V_ROW0
        cp (hl)
        jp nz,.slow
        ld a,(V_BX)
        ld hl,V_COL0
        cp (hl)
        jp nz,.slow
        ld hl,(V_DE0)
        ld a,(V_C)
        ld c,a
        ld e,3
.fc:    ld b,4                  ; steps 0-3: an equal byte with R bit 7 set is not drawn
.fs:    ld a,(hl)
        cp c
        jp c,.slow
        jr nz,.fn
        ld a,(HLIB_V_R)
        rla
        jp c,.slow
.fn:    inc hl
        djnz .fs
        ld a,(hl)               ; step 4
        cp c
        jp c,.slow
        ld a,l                  ; the next column: + 24 from its first cell
        add a,20
        ld l,a
        adc a,h
        sub l
        ld h,a
        dec e
        jr nz,.fc
        ld hl,VIS
        ld a,7
        REPT 32
        ld (hl),a
        inc l
        ENDR
        ret
.slow:  ld hl,VIS
        ld b,32
        xor a
.z2:    ld (hl),a
        inc l
        djnz .z2
        ld c,0                  ; the box column
.col:   ld a,(V_BX)
        add a,c
        ld hl,V_COL0
        sub (hl)                ; the figure's byte column k
        cp 3
        jr nc,.nextc
        ld e,a
        ld d,0
        ld hl,bits
        add hl,de
        ld a,(hl)
        ld (V_BIT),a
        push bc
        ld a,c                  ; HL = the depth cell of this column (stride 24)
        add a,a
        add a,c
        add a,a
        add a,a
        add a,a
        ld hl,(V_DE0)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(V_ROW0)
        ld e,a
        ld a,(V_BY)
        sub e
        ld e,a                  ; E = the figure row of this step's first box row
        ld a,(V_BY)
        and 7
        ld d,a                  ; D = the box's row in its cell
        ld b,0                  ; the step
.step:  ld a,b
        or a
        jr nz,.n0
        ld a,8
        sub d
        jr .len
.n0:    cp 4
        ld a,8
        jr nz,.len
        ld a,d
.len:   ld (V_LEN),a
        ld a,(V_C)
        ld c,a
        ld a,(hl)
        cp c
        jr c,.adv               ; under the figure's level: not drawn
        jr nz,.vis
        ld a,b
        cp 4
        jr z,.vis               ; the last step has no flag test
        ld a,(HLIB_V_R)
        rla
        jr c,.adv
.vis:   push hl
        ld a,(V_LEN)
        or a
        jr z,.vd
        ld c,a
        ld a,e
.vr:    cp 32
        jr nc,.vs
        ld l,a
        ld h,VIS >> 8
        push af
        ld a,(V_BIT)
        or (hl)
        ld (hl),a
        pop af
.vs:    inc a
        dec c
        jr nz,.vr
.vd:    pop hl
.adv:   ld a,(V_LEN)
        add a,e
        ld e,a
        inc hl
        inc b
        ld a,b
        cp 5
        jr nz,.step
        pop bc
.nextc: inc c
        ld a,c
        cp 3
        jp nz,.col
        ret
bits:   db 1,2,4

; upload: the slot's other pattern buffer gets the graphic's 4 patterns (rows or columns not drawn sent as see-through).
; Keeps nothing.
upload: ld hl,VIS
        ld b,32
        ld a,7
.a:     and (hl)
        inc l
        djnz .a
        ld (V_ALL),a
        ld a,(V_SLOT)           ; DE = the slot's BUFV
        rrca
        rrca
        rrca
        ld e,a
        and 0x1F
        add a,BUFV >> 8
        ld d,a
        ld a,e
        and 0xE0
        ld e,a
        ld a,(V_SLOT)           ; the buffer holds this graphic sent with these drawn rows: nothing to send
        add a,BUFK & 0xFF
        ld l,a
        ld h,BUFK >> 8
        ld a,(V_N)
        cp (hl)
        ld (hl),a
        ld hl,VIS
        jr nz,.cp               ; another graphic: send, keeping VIS
        ld b,32
.c:     ld a,(de)
        cp (hl)
        jr nz,.d
        inc e
        inc l
        djnz .c
        ret
.d:     ld a,l                  ; DE / HL back to the rows' start
        and 0xE0
        ld l,a
        ld a,e
        and 0xE0
        ld e,a
.cp:    ld bc,32
        ldir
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
        srl a                   ; a 4-bit pattern pair, N6 = 0 (P0 is a multiple of 4)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_N)
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,PBASE
        nextreg HW_NR_MMU0+1,a
        ld a,(V_N)
        and 15
        add a,a
        add a,SLOT1 >> 8
        ld h,a
        ld l,0
        ld c,PORT_PATT
        ld a,(V_ALL)
        cp 7
        jp nz,.masked
        ld d,4
.f:     REPT 128
        outi
        ENDR
        dec d
        jp nz,.f
        ret
.masked:                        ; each pattern byte follows its graphic byte column's drawn test (mikie.py pcol): left
        ld e,0                  ; sprite bytes 0-4 column 0, 5-7 column 1; right sprite 8 column 1, 9-13 column 2, 14-15
.p:     ld a,e                  ; nothing. The pattern: 0 top left, 1 top right, 2 bottom left, 3 bottom right
        and 2
        add a,a
        add a,a
        add a,a
        ld (V_RB),a
        ld d,16
.r:     push hl
        ld a,(V_RB)
        ld l,a
        ld h,VIS >> 8
        ld a,(hl)               ; the row's drawn columns
        pop hl
        ld (V_RBITS),a
        bit 0,e
        jr nz,.rt
        and 1
        ld b,5
        call outn
        ld a,(V_RBITS)
        and 2
        ld b,3
        call outn
        jr .rn
.rt:    and 2
        ld b,1
        call outn
        ld a,(V_RBITS)
        and 4
        ld b,5
        call outn
        xor a
        ld b,2
        call outn
.rn:    ld a,(V_RB)
        inc a
        ld (V_RB),a
        dec d
        jp nz,.r
        inc e
        ld a,e
        cp 4
        jp nz,.p
        ret

; outn: NZ = B pattern bytes from HL, Z = B see-through bytes; HL += B. B = 0 after; keeps C (the port's low byte), DE.
outn:   jr z,.zero
.l:     ld a,(hl)
        out (c),a
        inc hl
        djnz .l
        ret
.zero:  xor a
.z:     out (c),a
        inc hl
        djnz .z
        ret

; cellv: CELLV[cell row] = the drawn columns of its figure rows; kept as the slot's CELLC. Keeps nothing.
cellv:  ld hl,CELLV
        xor a
        ld b,5
.z:     ld (hl),a
        inc l
        djnz .z
        ld a,(V_ROW0)
        and 7
        ld c,a
        ld hl,VIS
        ld b,32
.j:     ld a,l
        add a,c
        rrca
        rrca
        rrca
        and 31
        add a,CELLV & 0xFF
        ld e,a
        ld d,CELLV >> 8
        ld a,(de)
        or (hl)
        ld (de),a
        inc l
        djnz .j
        ld a,(V_SLOT)
        add a,a
        add a,a
        add a,a
        add a,CELLC & 0xFF
        ld e,a
        ld d,CELLC >> 8
        ld hl,CELLV
        ld bc,5
        ldir
        ret

; colours: the ink and the paper most of the figure's drawn cells show, each cell weighted by the figure's pixels
; in it (its outline filled: the build's cell counts for this graphic and row alignment); ties: the lower index.
; The slot's palette entries 1 (ink) and 2 (paper) set. -> A = the ink index, 0 = no figure pixel drawn. Keeps nothing.
colours:
        call colours_fast
        jp z,.set
        ld hl,INKC
        ld b,32
        xor a
.z:     ld (hl),a
        inc l
        ld (hl),a
        inc l
        djnz .z
        ld a,(V_N)
        rlca
        rlca
        and 3
        add a,CBASE
        nextreg HW_NR_MMU0+1,a
        ld a,(V_N)              ; HL = SLOT1 + (n & 63) x 128 + (row & 7) x 16
        and 63
        rrca
        ld l,a
        and 0x80
        ld h,l
        ld l,a
        ld a,h
        and 0x1F
        or SLOT1 >> 8
        ld h,a
        ld a,(V_ROW0)
        and 7
        add a,a
        add a,a
        add a,a
        add a,a
        add a,l
        ld l,a                  ; HL = 15 counts: column k, cell row r at 5k + r
        ld c,0                  ; k
.k:     ld b,0                  ; r
.r:     ld a,(hl)
        inc hl
        or a
        jp z,.nx
        push hl
        push bc
        ld e,a                  ; the weight
        ld a,b
        add a,CELLV & 0xFF
        ld l,a
        ld h,CELLV >> 8
        push hl
        ld a,c
        ld hl,bits
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        pop hl
        and (hl)
        jp z,.skip
        ld a,(V_ROW0)
        rrca
        rrca
        rrca
        and 31
        add a,b
        cp 24
        jp nc,.skip
        ld l,a                  ; the cell row
        ld a,(V_COL0)
        add a,c
        cp 32
        jp nc,.skip
        ld c,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld a,h
        or HW_ATTR >> 8
        ld h,a
        ld a,(hl)               ; the cell's attribute
        ld d,a
        and 7                   ; ink index: 1-7, 8 = black, bright + 8
        jr z,.ib
        ld c,a
        ld a,d
        rrca
        rrca
        rrca
        and 8
        or c
        jr .i
.ib:    ld a,8
.i:     add a,a
        add a,INKC & 0xFF
        ld l,a
        ld h,INKC >> 8
        ld a,(hl)
        add a,e
        ld (hl),a
        jr nc,.i2
        inc l
        inc (hl)
.i2:    ld a,d                  ; paper index
        rrca
        rrca
        rrca
        and 7
        jr z,.pb
        ld c,a
        ld a,d
        rrca
        rrca
        rrca
        and 8
        or c
        jr .p
.pb:    ld a,8
.p:     add a,a
        add a,PAPC & 0xFF
        ld l,a
        ld h,PAPC >> 8
        ld a,(hl)
        add a,e
        ld (hl),a
        jp nc,.skip
        inc l
        inc (hl)
.skip:  pop bc
        pop hl
.nx:    inc b
        ld a,b
        cp 5
        jp nz,.r
        inc c
        ld a,c
        cp 3
        jp nz,.k
        ld hl,PAPC
        call best
        ld (V_PAP),a
        ld hl,INKC
        call best
        ld (V_INK),a
.set:   ld a,(V_INK)
        or a
        ret z
        ld a,(V_SLOT)           ; palette entries slot x 16 + 1 (ink), + 2 (paper)
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(V_INK)
neg_colour:
        call pal_out
neg_paper:
        call pal_paper
        ld a,(V_INK)
        ret
pal_paper:
        ld a,(V_SLOT)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,2
        nextreg 0x40,a
        ld a,(V_PAP)
        ; fall through
; pal_out: A = colour index 1-15 -> its RGB332 written to the selected palette entry. A, DE lost.
pal_out:
        ld de,colours_tab-1
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(de)
        nextreg 0x41,a
        ret

; colours_fast: every row of the figure drawn, its 5 x 3 cells on the screen and of one attribute, a graphic with a
; pixel: V_INK / V_PAP from that attribute (the full rule gives the same) and Z; NZ = the full rule is needed.
; Keeps nothing.
colours_fast:
        ld a,(V_ALL)
        cp 7
        ret nz
        ld a,(V_COL0)
        cp 30
        jp nc,.nz
        ld a,(V_ROW0)
        cp 192-32-7
        jp nc,.nz
        ld a,(V_N)              ; the graphic's flag: the build's count entry +15 = 1 if it has a pixel
        rlca
        rlca
        and 3
        add a,CBASE
        nextreg HW_NR_MMU0+1,a
        ld a,(V_N)
        and 63
        srl a
        ld h,a
        ld a,0
        rra
        or 15
        ld l,a
        ld a,h
        or SLOT1 >> 8
        ld h,a
        ld a,(hl)
        or a
        jp z,.nz
        ld a,(V_ROW0)           ; HL = the attribute of the first cell
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(V_COL0)
        or l
        ld l,a
        ld a,h
        or HW_ATTR >> 8
        ld h,a
        ld c,(hl)
        ld de,30
        ld b,5
.r:     ld a,(hl)
        cp c
        jp nz,.nz
        inc hl
        ld a,(hl)
        cp c
        jp nz,.nz
        inc hl
        ld a,(hl)
        cp c
        jp nz,.nz
        add hl,de
        djnz .r
        ld a,c                  ; ink index: 1-7, 8 = black, bright + 8
        and 7
        jr nz,.i1
        ld a,8
        jr .i2
.i1:    ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 8
        or b
.i2:    ld (V_INK),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        jr nz,.p1
        ld a,8
        jr .p2
.p1:    ld b,a
        ld a,c
        rrca
        rrca
        rrca
        and 8
        or b
.p2:    ld (V_PAP),a
        xor a
        ret
.nz:    or 1
        ret

; best: HL = 16 words (index 0-15) -> A = the index 1-15 with the most (ties: the lower), 0 if all are 0. Keeps nothing.
best:   inc l
        inc l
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
        ret

; show: the slot's 4 sprites at the figure's place from its pattern buffer, palette offset = slot, made the top group.
show:   ld a,(V_SLOT)
        ld l,a
        ld h,OBJBUF >> 8
        ld c,(hl)
        add a,a
        add a,c
        add a,a
        add a,a
        ld (V_P0),a
        ld a,(V_SLOT)           ; DE = the slot's shadow
        add a,a
        add a,a
        ld l,a
        add a,a
        add a,a
        add a,l
        ld e,a
        ld d,SHADOW >> 8
        jr nc,.s0
        inc d
.s0:    ld a,(V_COL0)           ; HL = sprite x = 32 + 8 x column - OUTX
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32-OUTX
        add hl,bc
        ld b,0                  ; sprite j
.j:     push hl
        bit 0,b
        jr z,.x0
        ld a,l
        add a,16
        ld l,a
        jr nc,.x0
        inc h
.x0:    ld a,l
        ld (de),a               ; attr 0: x
        inc de
        ld c,h                  ; x bit 8
        ld a,(V_ROW0)
        add a,32
        ld l,a
        ld a,0
        adc a,0
        ld h,a
        bit 1,b
        jr z,.y0
        ld a,l
        add a,16
        ld l,a
        jr nc,.y0
        inc h
.y0:    ld a,l
        ld (de),a               ; attr 1: y
        inc de
        ld a,(V_SLOT)           ; attr 2: palette offset = slot, x bit 8
        add a,a
        add a,a
        add a,a
        add a,a
        or c
        ld (de),a
        inc de
        ld a,(V_P0)
        add a,b
        ld c,a
        srl a
        and 63
        or 0xC0                 ; attr 3: visible, attr 4 follows, pattern
        ld (de),a
        inc de
        ld a,c
        and 1
        rrca
        rrca
        or 0x80                 ; attr 4: 4-bit, N6, y bit 8
        or h
        ld (de),a
        inc de
        pop hl
        inc b
        ld a,b
        cp 4
        jr nz,.j
neg_depth:
        call raise
        call ensure_group
        ld c,a
        ld a,(V_SLOT)
        ld e,a
        ld a,c
        call write_shadow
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

colours_tab:                    ; RRRGGGBB of the colour indices 1-15 (1-7, 8 = black, 9-15 bright)
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

        INCLUDE "lib/hlib_r.asm"
code_end:
        ASSERT code_end <= KEYS

; the work areas and their start values
        ORG SHADOW
        ds 320,0
        ORG GOK
        ds 0xC0,0
        ORG VIS
        ds 0x80,0               ; VIS, CELLV, INKC, PAPC
        ORG CELLC
        ds 0x80,0
        ORG KEYS
        ds 0x200,0xFF           ; no slot plotted yet
        ORG OBJBUF
        ds 0x30,0               ; OBJBUF, LASTF, SHOWN
        ds NSLOT+NGRP,0xFF      ; GRP, OWNER: no group used
        ds NSLOT,0xFF           ; BUFK: no buffer holds a graphic yet
        ORG BUFV
        ds 0x200,0
        ORG V_SPD
        ds 0x40+NKEY,0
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
        ld a,(V_RD)
        call hlib_r_set
        pop af
        jp pe,.on
        pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        nop
        ldir
        jp SITE_LOCAL_SCREEN_WIPE+3
.on:    pop af
        HLIB_R_OUT
        nextreg HW_NR_MMU0,ROMPG
        ei
        ldir
        jp SITE_LOCAL_SCREEN_WIPE+3
stub_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,1          ; indices 1-15: the Spectrum colours (1-7, 8 = black, 9-15 bright)
        ld hl,setup_colours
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
setup_colours:                  ; RRRGGGBB
        db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "mikie_page.bin",0,page_end
        SAVEBIN "mikie_stubs.bin",SITE_SCRATCH_AREA,stub_end-SITE_SCRATCH_AREA
        SAVEBIN "mikie_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

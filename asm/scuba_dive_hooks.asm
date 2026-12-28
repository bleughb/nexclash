; Scuba Dive (Durell, 48K) - the figures as ready-made hardware sprites over the game's own pixels (games/scuba_dive.md).
; Every game address is a SITE_* name (docs/sites/scuba_dive.json); hardware values are HW_* names.
; Every ULA pixel and attribute write stays the original's (the game reads figure pixels for collisions and cell
; colours for its logic). The hooks only add sprites:
; - e_plot (the save-under plotter's draw-or-erase choice): a draw shows the record's picture; an erase (bit 0 of
;   (IX+13) clear) hides it;
; - e_diver (the diver plot's frame choice): the same for the diver;
; - e_octo (the octopus: a 6 x 4 cell picture of the scene, redrawn as its arms move);
; - e_scene, e_clear, e_cls (scene drawer, full clear, the ROM CLS calls): every sprite off.
; The game shifts fixed 1-bit pictures by whole dots into a buffer before it plots them. The build holds every one of
; them as finished 4-bit tiles (nexclash/scuba_dive.py, class Art: body, inside, outline, a dot of margin) in pages from
; LIB on, so a sprite is the fixed picture placed to the dot. A figure owns one ENTRY: a run of sprites with the
; patterns of the same numbers; its tiles are uploaded only when its picture changes. Sprite order is fixed: octopus
; behind, large creatures, small creatures, the diver in front. Colour: the palette row of the creature's own colour
; byte in its record, or the row its picture names; no screen cell is read.
; Pace: the plotter (to its return) and the diver's XOR loop (to 0xE287) run at 28 MHz after the hook, in one pace
; window each (asm/lib/hlib_pace.asm, x K); the hook's own work goes to the debt, which the windows repay.
; Hooks are in the alt ROM image at ROM_ORG (below the ROM font the game reads at 0x3D00+); the work is in the state
; page, mapped at slot 0 inside the hooks. R is left as the original leaves it (the game reads R for random numbers).

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
STATE   EQU 21          ; not-address: state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
KR      EQU 14          ; not-address: R correction (M1s from the site to LD A,R plus those after LD R,A, less the original's)
KRET    EQU 16          ; not-address: R correction of the plot window's end (2 M1s before LD A,R, the RET after)
K_PLOT  EQU 104         ; not-address: pace factor x 16 (the original's time per unit of 28 MHz time, JNext about 6.5)
K_DIVER EQU 104         ; not-address: the same for the diver's XOR loop
FIX_PLOT EQU 128        ; not-address: the plot window's fixed cost, sixteenths of a line: the hook code inside it, which K counts as the
                        ; game's, and the ends of both hooks (measured by the verifier's clock: original against build)
FIX_DIVER EQU 120       ; not-address: the same for the diver's
UNMEAS  EQU 7           ; not-address: a hook's 3.5 MHz entry and exit, sixteenths of a line
LOOK    EQU 0x0800      ; not-address: LOOK + 2 x ((the byte after a picture - KEY0) / 16) -> its PICS record, 0 none
KEY0    EQU 0x6000      ; not-address: the first key (game graphics 0x6000-0x9C4F; the engine checks the range)
KEYS    EQU 0x03C8      ; not-address: keys in the table
PICS    EQU 0x0F90      ; not-address: 8 bytes a picture: tile page, tile address (slot 1), left, top (signed dots
                        ; from the picture's corner), tiles across, tiles, palette row x 16 (0xFF: the record's colour)
ENTS    EQU 0x1E00      ; not-address: entries, 8 bytes each: owner (2, 0 free), PICS record its patterns hold (2),
                        ; first sprite, sprites, sprites in use, 0
NBIG    EQU 9           ; not-address: entries of 8 sprites
NSMALL  EQU 10          ; not-address: entries of 4 sprites
OCTO_AT EQU SITE_LOCAL_SCENE_ENTRY-5    ; word: the octopus's screen address, two columns to its left
BOAT_DECK EQU SITE_LOCAL_BOAT_END-101   ; two bytes of the boat picture that differ with the divers on its deck
TBUF    EQU 0x1D00      ; one tile (128 bytes), being trimmed
T_LOX   EQU 0x1D80      ; the box's first and last dot in the play area, across (two bytes) and down (two bytes)
T_HIX   EQU 0x1D81
T_LOY   EQU 0x1D82
T_HIY   EQU 0x1D83
T_WMAX  EQU 0x1D84      ; the box's last dot across, down
T_HMAX  EQU 0x1D85
T_BASE  EQU 0x1D86      ; 2: the picture's tiles (slot 1)
T_OX    EQU 0x1D88      ; the tile's first dot in the box, across, down (two bytes)
T_OY    EQU 0x1D89
T_TILE  EQU 0x1D8A      ; its number
T_DIRTY EQU 0x1D8B      ; a dot of it was taken off
E_DIVER EQU ENTS + 8 * (NBIG + NSMALL)
E_OCTO  EQU E_DIVER + 8
NENT    EQU NBIG + NSMALL + 2
MARGIN  EQU 32          ; not-address: a sprite's place of the screen's first dot
RIGHT   EQU 224         ; not-address: MARGIN + 192: past the play area
V_SPD   EQU 0x1F40      ; the caller's speed
V_DROP  EQU 0x1F41      ; figures left out: no free entry
V_MISS  EQU 0x1F42      ; figures left out: a picture the build does not hold
OUTLINE EQU 3           ; not-address: the margin's palette entry
V_X     EQU 0x1F44      ; 2: the picture's corner (sprite coordinates)
V_Y     EQU 0x1F46      ; 2
V_ROW   EQU 0x1F48      ; palette row x 16
V_PIC   EQU 0x1F49      ; 2: its PICS record
V_OWN   EQU 0x1F4B      ; 2: its owner
V_SPR   EQU 0x1F4D      ; the next sprite
V_ACROSS EQU 0x1F4E     ; tiles across
V_LEFT  EQU 0x1F4F      ; tiles left
V_SEEN  EQU 0x1F50      ; a tile is in the play area
V_RET   EQU 0x1F52      ; 2: the plotter's return address while its window is open (0 none)
V_WSPD  EQU 0x1F54      ; the plot window caller's speed
V_DSPD  EQU 0x1F55      ; the diver window caller's speed
V_DOPEN EQU 0x1F56      ; the diver window is open
HLIB_V_PACE EQU 0x1F60  ; 26 bytes, zero at start
HLIB_PACE_NL EQU 312

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; In: the caller's AF / BC / DE / HL; R read right after the site (stack +8: F, +9: A = R).
        MACRO HOOK_IN
        push af
        ld a,r
        push af
        push bc
        push de
        push hl
        ENDM
; Work entry: interrupts off, state page in, 28 MHz, IX / IY kept; P/V of the pushed AF = the caller's IFF.
        MACRO WORK_IN
        HLIB_IFF_DI
        push af
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        push ix
        push iy
        ENDM
; Exit (E = the R correction): the caller's speed, the ROM, R = (R read) - E, the caller's IFF and registers.
; 10 M1s from LD R,A to the end on both IFF paths.
        MACRO WORK_OUT
        di
        HLIB_SPEED_OUT_A V_SPD
        nextreg HW_NR_MMU0,ROMPG
        ld hl,9
        add hl,sp
        ld a,(hl)
        ld b,a
        sub e
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a
        pop af
        jp po,.off
        ei
        jr .on
.off:   nop
        nop
.on:    pop hl
        pop de
        pop bc
        inc sp
        inc sp
        pop af
        ENDM

        ORG 0x386E
; ---- the plotter's BIT 0,(IX+13) / JR NZ / LD HL,blank -> JP e_plot ----
e_plot: HOOK_IN
        WORK_IN
        call p_open0
neg_plot:
        call plot
        call p_open                 ; the window: the plotter runs on at 28 MHz, its RET comes to e_pret
        pop iy
        pop ix
        ld e,KR                 ; the original's Z path runs one instruction more, this hook's two more
        bit 0,(ix+13)
        jr nz,.k
        inc e
.k:     WORK_OUT
        bit 0,(ix+13)
        jp nz,SITE_LOCAL_PLOT_CHOOSE+9
        ld hl,SITE_LOCAL_BLANK_IMAGE
        jp SITE_LOCAL_PLOT_CHOOSE+9
; ---- the plotter's RET (its return address swapped by e_plot): the window's wait, then the caller ----
e_pret: dec sp                  ; the return address goes back into this slot
        dec sp
        HOOK_IN
        WORK_IN
        call p_close
        pop iy
        pop ix
        ld e,KRET
        WORK_OUT
        ret
; ---- the diver plot's BIT 1,(IX+13) / JR NZ / LD DE,blank -> JP e_diver ----
e_diver:
        HOOK_IN
        WORK_IN
        call hlib_debt_open
neg_diver:
        call diver
        call d_open
        pop iy
        pop ix
        ld e,KR
        bit 1,(ix+13)
        jr nz,.k
        inc e
.k:     WORK_OUT
        bit 1,(ix+13)
        jp nz,SITE_LOCAL_DIVER_CHOOSE+9
        ld de,SITE_LOCAL_BLANK_IMAGE
        jp SITE_LOCAL_DIVER_CHOOSE+9
; ---- after the diver's XOR loop: LD HL,(image pointer) -> JP e_ddone: the window's wait ----
e_ddone:
        HOOK_IN
        WORK_IN
        call d_close
        pop iy
        pop ix
        ld e,KR+1
        WORK_OUT
        ld hl,(SITE_LOCAL_IMAGE_PTR)
        jp SITE_LOCAL_DIVER_DONE+3
; ---- the scene drawer's DI / LD DE,screen -> JP e_scene ----
e_scene:
        HOOK_IN
        WORK_IN
neg_scene:
        call hide_all
        pop iy
        pop ix
        ld e,KR+1
        WORK_OUT
        di
        ld de,HW_SCREEN
        jp SITE_LOCAL_SCENE_ENTRY+4
; ---- the octopus drawer's DI / PUSH IY (DE = its new picture) -> JP e_octo ----
e_octo: HOOK_IN
        WORK_IN
        push de
        call hlib_debt_open
        pop de
neg_octo:
        call octo
        ld a,UNMEAS
        call hlib_debt_close
        pop iy
        pop ix
        ld e,KR+1
        WORK_OUT
        di
        push iy
        jp SITE_LOCAL_ITEM_ENTRY+3
; ---- the clear's LD (flag),A -> JP e_clear ----
e_clear:
        HOOK_IN
        WORK_IN
        call hide_all
        pop iy
        pop ix
        ld e,KR+1
        WORK_OUT
        ld (SITE_LOCAL_CLEAR_FLAG),a
        jp SITE_LOCAL_CLEAR_ENTRY+3
; ---- CALL ROM CLS -> CALL e_cls ----
e_cls:  HOOK_IN
        WORK_IN
        call hide_all
        pop iy
        pop ix
        ld e,KR
        WORK_OUT
        jp SITE_LOCAL_ROM_CLS
rom_end:

; ---- the state page ----
        ORG 0
; p_open0: a plot outside any window: its work goes to the debt. HL kept (the image).
p_open0:
        push hl
        ld hl,(V_RET)
        ld a,h
        or l
        call z,hlib_debt_open
        pop hl
        ret
; p_open: outside a window, open one: the return address (stack +18 here) swapped for e_pret, the caller's speed kept
p_open: ld hl,(V_RET)
        ld a,h
        or l
        ret nz                  ; a plot inside the window (none seen): it runs inside the same window
        ld a,UNMEAS
        call hlib_debt_close
        ld hl,FIX_PLOT
        call hlib_debt_add
        call hlib_pace_open
        ld hl,18
        add hl,sp
        ld e,(hl)
        ld (hl),low e_pret
        inc hl
        ld d,(hl)
        ld (hl),high e_pret
        ld (V_RET),de
        ld a,(V_SPD)
        ld (V_WSPD),a
        ld a,3
        ld (V_SPD),a            ; the exit leaves 28 MHz on
        ret
; p_close: the caller's speed back, the wait (the plotter's 28 MHz time x K_PLOT, less the debt), the return
; address back in its slot (stack +18 here)
p_close:
        ld a,(V_WSPD)
        ld (V_SPD),a            ; (the wait runs at 28 MHz, interrupts off: WORK_OUT gives the caller's speed back)
        ld c,a
        ld a,K_PLOT
        call hlib_pace_waitk
        ld hl,18
        add hl,sp
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,0
        ld (V_RET),hl
        ret
; d_open / d_close: the same for the diver's XOR loop (it always runs on to 0xE287)
d_open: ld a,UNMEAS
        call hlib_debt_close
        ld hl,FIX_DIVER
        call hlib_debt_add
        call hlib_pace_open
        ld a,(V_SPD)
        ld (V_DSPD),a
        ld a,3
        ld (V_SPD),a
        ld (V_DOPEN),a
        ret
d_close:
        ld a,(V_DOPEN)
        or a
        ret z                   ; 0xE287 without the diver hook (not seen): nothing to wait for
        xor a
        ld (V_DOPEN),a
        ld a,(V_DSPD)
        ld (V_SPD),a            ; (the wait runs at 28 MHz, interrupts off: WORK_OUT gives the caller's speed back)
        ld c,a
        ld a,K_DIVER
        jp hlib_pace_waitk

; plot: IX record, IY its size block (when bit 0 of (IX+13) is set). Keeps nothing.
plot:   bit 0,(ix+13)
        jp z,hide_ix
        ld a,(iy+2)
        ld c,(iy+3)
        call corner
        ld a,(ix+4)             ; the record's colour byte: what the game XORs into a water cell (6)
neg_colour:
        xor 6
        call colour
        call picture
        jr z,miss
        ld (V_OWN),ix
        call entry
        jp z,show
        ld hl,V_DROP
        inc (hl)
        ret
miss:   ld hl,V_MISS            ; no such picture: its old one must not stay
        inc (hl)
        jp hide_ix

; diver: IX record.
diver:  ld iy,E_DIVER
        bit 0,(ix+13)
        jp z,free
        ld a,(ix+0)
        ld c,(ix+1)
        call corner
        call picture
        jr z,.miss
        ld (V_OWN),ix
        jp show
.miss:  ld hl,V_MISS
        inc (hl)
        jp free

; octo: DE = the picture. Its place: the screen address in OCTO_AT + 2 columns.
octo:   push de
        ld b,0
        ld de,(OCTO_AT)
        ld a,e
        and 31
        add a,2
        call corner.dots
        ld (V_X),hl
        ld a,d
        and 0x18
        ld c,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or c
        call corner.dots
        ld (V_Y),hl
        pop hl
        ld de,192               ; not-address: bytes a picture
        add hl,de
        ld iy,E_OCTO
        call lookup
        jr z,.miss
        ld hl,1                 ; its owner: any but 0
        ld (V_OWN),hl
        jp show
.miss:  ld hl,V_MISS
        inc (hl)
        jp free

; corner: A = column, C = row (signed characters), IX = the record: V_X, V_Y = the picture's corner: characters x 8 + the
; dots the game has shifted it by ((IX+2), (IX+3); 0 there is 8 when its step and side flags differ, as at 0xB3B4-0xB43E)
corner: ld b,(ix+2)
        inc b
        djnz .x
        ld l,a
        ld a,(ix+13)            ; bit 4 against bit 7 of (IX+17)
        add a,a
        add a,a
        add a,a
        xor (ix+17)
        ld a,l
        jp p,.x
        ld b,8
.x:     call .dots
        ld (V_X),hl
        ld a,c
        ld b,(ix+3)
        inc b
        djnz .y
        ld l,a
        ld a,(ix+13)            ; bit 3 against bit 7 of (IX+18)
        add a,a
        add a,a
        add a,a
        add a,a
        xor (ix+18)
        ld a,l
        jp p,.y
        ld b,8
.y:     call .dots
        ld (V_Y),hl
        ret
.dots:  ld l,a                  ; HL = 8 x A (signed) + B + MARGIN
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,b
        add a,MARGIN
        add hl,a
        ret

; colour: A = an attribute's ink and bright -> V_ROW
colour: ld b,a
        and 7
        bit 6,b
        jr z,.d
        add a,8
.d:     swapnib
        ld (V_ROW),a
        ret

; picture: IX = the record -> V_PIC and NZ, or Z when the build does not hold it. (IX+11/12) is the byte after it.
picture:
        ld l,(ix+11)
        ld h,(ix+12)
        ld a,h
        cp high SITE_LOCAL_BOAT_END
        jr nz,lookup
        ld a,l
        cp low SITE_LOCAL_BOAT_END
        jr nz,lookup
        ld de,(BOAT_DECK)    ; the boat: the divers on its deck (the lives) are drawn into the game's picture
        ld hl,(LOOK + 2 * ((SITE_LOCAL_BOAT_END - KEY0) / 16))
        ld a,e                  ; bit 6 the third, bit 0 the second, D not 0 the first
        ld b,3
        ld c,0
        bit 6,a
        jr nz,.n
        dec b
        bit 0,a
        jr nz,.n
        dec b
        ld a,d
        or a
        jr nz,.n
        ld b,c
.n:     ld a,b
        add a,a
        add a,a
        add a,a
        add hl,a
        jr found
; lookup: HL = the byte after the picture
lookup: ld de,0x10000 - KEY0
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,h
        cp high KEYS
        jr c,.in
        jr nz,no_pic
        ld a,l
        cp low KEYS
        jr nc,no_pic
.in:    add hl,hl
        ld de,LOOK
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret z
found:  ld (V_PIC),hl
        or 1
        ret
no_pic: xor a
        ret

; entry: V_OWN's entry for V_PIC -> IY and Z, or NZ when none is free. One too small is given back first.
entry:  ld de,(V_OWN)
        ld iy,ENTS
        ld b,NBIG+NSMALL
        call seek
        jr nz,.new
        call tiles
        ld a,(iy+5)
        cp c
        jr c,.small
        xor a
        ret
.small: call free
.new:   ld de,0
        call tiles
        ld a,c
        cp 5
        jr nc,.big
        ld iy,ENTS + 8 * NBIG
        ld b,NSMALL
        call seek
        ret z
.big:   ld iy,ENTS
        ld b,NBIG
; seek: the entry from IY on (B of them) whose owner is DE: Z
seek:   ld a,(iy+0)
        cp e
        jr nz,.n
        ld a,(iy+1)
        cp d
        ret z
.n:     push de
        ld de,8
        add iy,de
        pop de
        djnz seek
        or 1
        ret
; tiles: C = V_PIC's tiles
tiles:  ld hl,(V_PIC)
        ld a,6
        add hl,a
        ld c,(hl)
        ret

; show: V_PIC at V_X, V_Y in V_ROW as the entry IY's sprites
show:   ld hl,(V_OWN)
        ld (iy+0),l
        ld (iy+1),h
        ld hl,(V_PIC)
        ld a,(iy+2)
        cp l
        jr nz,.load
        ld a,(iy+3)
        cp h
        jr z,.have
.load:  push hl
        call off                ; its patterns are about to change
        pop hl
        ld (iy+2),l
        ld (iy+3),h
        call upload
.have:  ld hl,(V_PIC)
        ld a,3
        add hl,a
        ld a,(hl)               ; left
        inc hl
        push hl
        ld hl,(V_X)
        call .add
        ld (V_X),hl
        pop hl
        ld a,(hl)               ; top
        inc hl
        push hl
        ld hl,(V_Y)
        call .add
        ld (V_Y),hl
        pop hl
        ld a,(hl)
        ld (V_ACROSS),a
        inc hl
        ld a,(hl)
        ld (V_LEFT),a
        ld (iy+6),a
        inc hl
        ld a,(hl)
        cp 0xFF
        jr z,.own
        ld (V_ROW),a
.own:
        call trim
        ld a,(iy+4)
        ld (V_SPR),a
        xor a
        ld (V_SEEN),a
.row:   ld a,(V_ACROSS)
        ld b,a
        ld de,(V_X)
.tile:  ld a,(V_SPR)
        nextreg 0x34,a
        ld hl,(V_Y)
        ld a,d
        or h
        jr nz,.out              ; past the left or top edge, or far away
        ld a,e
        cp RIGHT
        jr nc,.out
        ld a,l
        cp RIGHT
        jr nc,.out
        nextreg 0x36,a
        ld a,e
        nextreg 0x35,a
        ld a,(V_ROW)
        nextreg 0x37,a
        ld a,(V_SPR)            ; pattern = sprite number: N6 in attribute 4
        rrca
        ld c,a
        and 0x80
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,c
        and 0x3F
        or 0xC0
        ld (V_SEEN),a
        jr .set
.out:   xor a
.set:   nextreg 0x38,a
        ld hl,V_SPR
        inc (hl)
        ld hl,V_LEFT
        dec (hl)
        jr z,.done
        ex de,hl
        ld a,16
        add hl,a
        ex de,hl
        djnz .tile
        ld hl,(V_Y)
        ld a,16
        add hl,a
        ld (V_Y),hl
        jr .row
.done:  ld a,(V_SEEN)
        or a
        ret nz
        ld (iy+0),a             ; all of it outside the play area: the entry is free
        ld (iy+1),a
        ld (iy+6),a
        ret
.add:   ld e,a                  ; HL += A (signed)
        rla
        sbc a,a
        ld d,a
        add hl,de
        ret

; trim: a dot of the margin on an edge of the play area shows only beside a body dot that shows (up, down, left or right).
; V_X, V_Y = the box; V_ACROSS, V_LEFT = tiles across, tiles. A tile with such a dot is sent again without it, and the
; entry's patterns are marked stale, so the picture is loaded again at the next draw.
trim:   ld a,(V_ACROSS)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,a
        dec a
        ld (T_WMAX),a
        ld c,a
        ld a,(V_LEFT)
        ld e,0
.d:     inc e
        sub b
        jr nz,.d
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
        dec a
        ld (T_HMAX),a
        ld hl,(V_X)
        call span
        ret c
        ld (T_LOX),de
        ld a,(T_HMAX)
        ld c,a
        ld hl,(V_Y)
        call span
        ret c
        ld (T_LOY),de
        ld hl,(T_LOX)           ; L = first, H = last
        ld a,l
        or a
        jr nz,.work
        ld a,(T_WMAX)
        cp h
        jr nz,.work
        ld hl,(T_LOY)
        ld a,l
        or a
        jr nz,.work
        ld a,(T_HMAX)
        cp h
        ret z                   ; all of the box is in the play area
.work:  ld hl,(V_PIC)
        ld a,(hl)
        nextreg HW_NR_MMU0+1,a  ; slot 1
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (T_BASE),de
        xor a
        ld (T_TILE),a
        ld (T_OX),a
        ld (T_OY),a
.tile:  call one_tile
        ld hl,T_TILE
        inc (hl)
        ld a,(V_LEFT)
        cp (hl)
        jr z,.end
        ld a,(T_OX)
        add a,16
        ld (T_OX),a
        ld b,a
        ld a,(T_WMAX)
        cp b
        jr nc,.tile
        xor a
        ld (T_OX),a
        ld a,(T_OY)
        add a,16
        ld (T_OY),a
        jr .tile
.end:   nextreg HW_NR_MMU0+1,ROMPG
        ret

; span: HL = a box's first dot (sprite coordinates), C = its last dot -> E, D = the first and last of its dots in the
; play area; carry: none
span:   ex de,hl
        ld hl,MARGIN
        or a
        sbc hl,de               ; (signed: a box may start left of or above the sprite plane's first dot)
        ld b,0
        jp m,.hi
        ld a,h
        or a
        jr nz,.none
        ld b,l
.hi:    ld hl,RIGHT-1
        or a
        sbc hl,de
        jp m,.none
        ld a,h
        or a
        jr nz,.all
        ld a,l
        cp c
        jr c,.set
.all:   ld a,c
.set:   cp b
        ret c
        ld e,b
        ld d,a
        ret
.none:  scf
        ret

; one_tile: the edge lines through tile T_TILE; sent again when a dot of it was taken off
one_tile:
        xor a
        ld (T_DIRTY),a
        ld a,(T_TILE)           ; its bytes into TBUF
        ld d,a
        ld e,128
        mul d,e
        ld hl,(T_BASE)
        add hl,de
        ld de,TBUF
        ld bc,128
        ldir
        ld a,(T_LOX)
        or a
        call nz,column
        ld a,(T_WMAX)
        ld b,a
        ld a,(T_HIX)
        cp b
        call nz,column
        ld a,(T_LOY)
        or a
        call nz,row
        ld a,(T_HMAX)
        ld b,a
        ld a,(T_HIY)
        cp b
        call nz,row
        ld a,(T_DIRTY)
        or a
        ret z
        ld a,(T_TILE)
        add a,(iy+4)            ; its sprite and pattern: off while the pattern changes
        nextreg 0x34,a
        nextreg 0x38,0
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,TBUF
        ld bc,0x805B            ; not-address: 128 bytes to the sprite pattern port
        otir
        ld (iy+2),0             ; the patterns are no longer the picture's: load it again next time
        ld (iy+3),0
        ret
; column: A = the box column on a left or right edge -> its 16 dots in this tile
column: ld d,a
        and 0xF0
        ld b,a
        ld a,(T_OX)
        cp b
        ret nz
        ld a,(T_OY)
        ld e,a
        ld b,16
.n:     call dot
        inc e
        djnz .n
        ret
; row: the same for a box row on the top or bottom edge
row:    ld e,a
        and 0xF0
        ld b,a
        ld a,(T_OY)
        cp b
        ret nz
        ld a,(T_OX)
        ld d,a
        ld b,16
.n:     call dot
        inc d
        djnz .n
        ret
; dot: D, E = a box dot on an edge: a margin dot that shows with no body dot beside it that shows is taken off. BC, DE kept.
dot:    call inview
        ret c
        call pixel
        cp OUTLINE
        ret nz
        dec d
        call body
        inc d
        ret c
        inc d
        call body
        dec d
        ret c
        dec e
        call body
        inc e
        ret c
        inc e
        call body
        dec e
        ret c
        push de
        call pixel              ; HL = its byte in the picture
        ld a,l
        and 0x7F
        ld l,a
        ld h,high TBUF
        ld a,0x0F
        bit 0,d
        jr z,.and               ; an even dot is the high half
        ld a,0xF0
.and:   and (hl)
        ld (hl),a
        ld a,1
        ld (T_DIRTY),a
        pop de
        ret
; body: D, E = a box dot -> carry: it shows and is of the figure's body (neither see-through nor margin)
body:   call inview
        jr c,.no
        call pixel
        or a
        ret z
        cp OUTLINE
        jr z,.no
        scf
        ret
.no:    or a
        ret
; inview: carry: the box dot D, E is outside the play area or the box
inview: ld hl,(T_LOX)
        ld a,d
        cp l
        ret c
        ld a,h
        cp d
        ret c
        ld hl,(T_LOY)
        ld a,e
        cp l
        ret c
        ld a,h
        cp e
        ret
; pixel: D, E = a box dot -> A = its palette entry, HL = its byte. BC, DE kept.
pixel:  push bc
        push de
        ld a,e
        swapnib
        and 0x0F                ; its tile row
        ld b,a
        ld a,(V_ACROSS)
        ld c,a
        ld a,d
        swapnib
        and 0x0F
        inc b
        jr .add
.mul:   add a,c
.add:   djnz .mul               ; A = the tile
        ld h,a
        ld a,e
        and 0x0F
        ld l,a                  ; A x 128 + row x 8 + dot / 2
        ld a,d
        and 0x0F
        srl a
        ld c,a
        ld a,l
        add a,a
        add a,a
        add a,a
        or c
        ld l,a
        ld c,h
        ld b,128
        ld d,b
        ld e,c
        mul d,e
        ld a,l
        add de,a
        ld hl,(T_BASE)
        add hl,de
        pop de
        ld a,(hl)
        bit 0,d
        jr nz,.low
        swapnib
.low:   and 0x0F
        pop bc
        ret

; upload: the tiles of the PICS record HL into the entry's patterns
upload: ld a,(iy+4)
        rrca                    ; 4-bit pattern n: slot n / 2, half n AND 1 in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(hl)
        nextreg HW_NR_MMU0+1,a  ; slot 1
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,4
        add hl,a
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        ex de,hl
        ld c,0x5B               ; not-address: the sprite pattern port
.b:     DUP 16
        outi
        EDUP
        dec a
        jp nz,.b
        nextreg HW_NR_MMU0+1,ROMPG
        ret

; hide_ix: the record IX's entry given back, its sprites off
hide_ix:
        push ix
        pop de
        ld iy,ENTS
        ld b,NBIG+NSMALL
        call seek
        ret nz
; free: the entry IY given back, its sprites off
free:   xor a
        ld (iy+0),a
        ld (iy+1),a
; off: the entry IY's sprites off
off:    ld b,(iy+6)
        ld (iy+6),0
        inc b
        dec b
        ret z
        ld a,(iy+4)
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ret

; hide_all: every sprite off, every entry free
hide_sprites:                   ; every sprite off (scene draw, screen clear, ROM CLS: the menu, the dive start and the end screens)
hide_all:
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jp p,.h
        ld iy,ENTS
        ld de,8
        ld b,NENT
        xor a
.e:     ld (iy+0),a
        ld (iy+1),a
        ld (iy+6),a
        add iy,de
        djnz .e
        ret

        INCLUDE "lib/hlib_pace.asm"
page_end:

; ---- the loader stub's setup: palette, sprites off, clip window, layer order ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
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
        jp p,.h
        nextreg 0x1C,2          ; sprite clip window: the play area (screen columns 0-23, rows 0-23)
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x19,0
        nextreg 0x19,191
neg_depth:
        nextreg 0x15,0x01       ; sprites on, S over L over U, sprite 127 on top
        ret
colours:                        ; 16 rows of 16 (nexclash/scuba_dive.py fills it)
        ds 256
setup_end:

        SAVEBIN "scuba_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "scuba_page.bin",0,page_end
        SAVEBIN "scuba_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

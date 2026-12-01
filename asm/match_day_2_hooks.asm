; Match Day II (Ocean, 1987, 48K) - every figure as hardware sprites in its team's live colours (games/match_day_2.md).
; The game draws figures by XOR straight to the screen from its interrupt handler: 0xA72A CALL C,0xADF6 runs the
; draw pass when the main loop asked for one; it calls 0xB33E per object (20 records of 27 bytes at 0xA24A), which
; XORs the old image off and the new one on (0xB405 into the unrolled chain 0xB486-0xB55D) and paints team 2's ink
; into the cells (0xB459-0xB47A). The record keeps what is on the screen: IX+1 bit 0 drawn, IX+21/22 graphic DE,
; IX+23/24 screen address (bottom row of the first column), IX+25 columns, IX+26 rows, IX+2 bit 4 drawn twice.
; The pass runs unchanged with MMU slot 2 on a trash page (TRASH): its pixel and attribute writes land there, every
; register and game byte stays the original's (A at the pass's exit excepted: dead, 0xAB8A loads it). The ULA keeps
; the scenery (pitch lines, goals, crowd, score, clock, menus). The pass runs at 28 MHz in a pace window (card
; patch.pace-limiter): h_commit waits until its 28 MHz time x PACE_K / 16 has passed, its own work repaid.
; At the pass's end h_commit shows every drawn object as sprites from its record: the graphic address is looked up
; (a hash table, page 27, or 30 when the keepers face the other way) to an unshifted atlas image and the pixel
; offset; the atlas (all images,
; 16x16 4-bit tiles, mirrored where that saves a pattern) is uploaded once by setup. Depth: the ball's shadow
; behind all, players and the ball by their bottom row (the ball by its shadow's), the kickometer markers in
; front; the higher sprite number is drawn on top. Colours by role from the game's live colour scheme: team 1 =
; the pitch ink (0xA76B), team 2 = 0xA76C, the ball, shadow and markers the pitch ink, enclosed paper of a
; player in the pitch paper (solid, as Match Day). The screen clear 0xA762 and the colour fill 0xA7A8 hide them.
;
; Sites (original bytes checked by nexclash/match_day_2.py):
;   0xA72A DC F6 AD  CALL C,0xADF6   the draw pass                         -> CALL C,h_draw
;   0xA762 21 00 40  LD HL,0x4000    the screen clear                      -> JP h_cls
;   0xA7A8 F5 CD F5  PUSH AF / CALL  the attribute fill (blackout, menus)   -> JP h_col
; Code: entries in alt ROM image 1 at 0x3A08 (after the IM 2 vector bytes 0x39FF-0x3A00, kept FF FF); the commit
; and the pace library in the state page (the stub bank's upper page 21), mapped at 0x6000 inside h_draw's window
; opening and h_commit only. Interrupts stay on:
; a nested interrupt takes the game's short entry 0xA749 (0xA141, 0xA705, 0xA706 and the stack only).
; R as the original's at every exit (card patch.preserve-r); the caller's speed kept (card patch.restore-speed).

        DEVICE ZXSPECTRUMNEXT

STATE   EQU 21          ; state page: commit code + tables (z80tonex hook_page_data), slot 3 inside h_commit
TRASH   EQU 26          ; the draw pass's slot 2 page (bank 13): its writes, never shown
PAT0    EQU 28          ; the atlas: 128 4-bit patterns, pages 28-29 (bank 14), uploaded by setup
ULA0    EQU 10          ; bank 5, 0x4000-0x5FFF
ULA1    EQU 11          ; bank 5, 0x6000-0x7FFF
OBJ0    EQU 0xA24A      ; the 20 object records (27 bytes)
COL1    EQU 0xA76B      ; the pitch attribute of the colour scheme (team 1 ink, pitch paper, BRIGHT)
COL2    EQU 0xA76C      ; team 2's ink
ADF6    EQU 0xADF6
RESUME  EQU 0xA72D      ; after the draw pass: CALL 0xAAC8 (A is loaded at 0xAB8A before any read)
SPR_ON  EQU 0x01        ; NR 0x15: sprites visible, SLU, not over the border
SPR_OFF EQU 0x00

; state page (at 0x6000 inside h_commit; the engine writes the tables, the code is assembled here)
V_R     EQU 0x6800      ; 3 bytes: hlib_r
V_SPD   EQU 0x6803      ; speed latch
V_COL   EQU 0x6804      ; 2 bytes: COL1, COL2 at the last palette write (FF FF at start)
V_LASTN EQU 0x6806      ; sprites shown by the last commit
V_N     EQU 0x6807      ; sprites this commit
V_MISS  EQU 0x6808      ; graphic addresses not found (the verifier reads it; 0 in every run)
V_X     EQU 0x680A      ; 2 bytes: x of the image's unshifted left edge, screen pixels (signed)
V_Y     EQU 0x680C      ; 2 bytes: y of the image's top row (signed)
V_PAL   EQU 0x680E      ; palette offset << 4 of the object being shown
V_OBJN  EQU 0x680F      ; drawn objects this commit
V_K     EQU 0x6810      ; the object being shown
YB      EQU 0x6820      ; 20 bytes: bottom row of each object (when drawn)
RECADDR EQU 0x6900      ; 20 x 2: the records' addresses
KEY     EQU 0x6A00      ; 20 bytes: depth key per object (FE = not drawn)
LIST    EQU 0x6B00      ; 20 bytes: object indices in the last commit's depth order (kept between commits)
IMGPTR  EQU 0x7400      ; 2-byte pointer per image id (record: n, n x (dx, dy + 33 - rows, X mirror, attr 3, attr 4))
HASH    EQU 27          ; bank 13's upper page: graphic address -> image, x offset + 32 (at slot 2 in the commit)
HASH_M  EQU 30          ; bank 15's lower page: the same with the keepers' graphics facing the other way
KFLAG   EQU 0xB0AF      ; the game's keeper-facing flag (CPL'd at 0xB0B0 before 0xAA3A mirrors their graphics)
V_KF0   EQU 0x6811      ; its value in the start snapshot
NOBJ    EQU 20
HMUL    EQU 23          ; the hash multiplier (match_day_2.HMUL: at most 2 probes over the atlas)
DOUBLE  EQU 0x7600      ; image id -> its drawn-twice variant (IX+2 bit 4), 0 = none
RGB     EQU 0x7F00      ; ULA colour 0-15 (BRIGHT + 8) -> RRRGGGBB

; R deltas (hooklib.r_check confirms them on the verifier)
D_DRAW   EQU 0x7F & -20 ; h_draw: R read 12 M1s after the CALL's start (the original's: 1), 9 more after LD R,A
D_COMMIT EQU 0x7F & -11 ; h_commit: R read 7 M1s after the original's resume point; 4 more after LD R,A
V_R0    EQU 0x6812      ; h_draw's R
HLIB_V_PACE EQU 0x6880  ; 26 bytes, zero at start
HLIB_PACE_NL EQU 312
        IFNDEF PACE_K
PACE_K  EQU 99          ; the pass's original time per unit of its 28 MHz time, x 16 (JNext: 96 -1.12%, 104 +1.56%)
        ENDIF
D_FIXED EQU 34          ; the hooks' 3.5 MHz parts, 1/16 lines (h_draw's entry ~231 T, h_commit's exit ~250 T)
D_HIDE   EQU 0x7F & -8  ; h_cls / h_col

HLIB_V_R EQU V_R
        INCLUDE "lib/hlib_speed.asm"

; RSET delta: A = R read -> R = A + delta in bits 6:0, bit 7 kept. A and flags lost (no RAM: ROM hooks).
        MACRO RSET delta
        push bc
        ld b,a
        add a,delta
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        pop bc
        ld r,a
        ENDM

        ORG 0x3A08
; ---- 0xA72A CALL C,0xADF6: the draw pass into the trash page, then the commit ------------------------------------
h_draw: ex (sp),hl              ; the pass returns to h_commit instead of 0xA72D (no extra stack)
        ld hl,h_commit
        ex (sp),hl
        push af
        push bc
        push de
        push hl
        nextreg 0x53,STATE
        ld a,r
        ld (V_R0),a             ; 12 M1s after the original's CALL C began
        HLIB_SPEED_IN V_SPD     ; the caller's speed latched; the pass runs at 28 MHz in a pace window
        call hlib_pace_open
        ld a,(V_R0)
        RSET D_DRAW             ; R as the original's at 0xADF6, 9 M1s from here
        nextreg 0x53,ULA1
neg_trash:
        nextreg 0x52,TRASH
        pop hl
        pop de
        pop bc
        pop af
        jp ADF6

h_commit:
        nextreg 0x52,ULA0
        nextreg 0x53,STATE
        push af
        ld a,r
        ld (V_R),a
        pop af
        push af
        push bc
        push de
        push hl
        push ix
        call hlib_nest_open     ; the commit's own time is left out of the window and repaid by its wait
neg_commit:
        call commit
        xor a
        call hlib_nest_close
        ld hl,D_FIXED
        call hlib_debt_add      ; the hooks' 3.5 MHz parts (h_draw's entry, the exit below)
        HLIB_SPEED_OUT V_SPD    ; the wait at the caller's clock: a nested interrupt runs at its own
        ld a,(V_SPD)
        ld c,a
        ld a,PACE_K
neg_pace:
        call hlib_pace_waitk    ; until the pass has taken the original's time: its 28 MHz time x K / 16
        pop ix
        pop hl
        pop de
        pop bc
        ld a,D_COMMIT
        call hlib_r_set
        pop af
        ld (V_R + 2),a
        ld a,(V_R + 1)
        ld r,a
        ld a,(V_R + 2)
        nextreg 0x53,ULA1
        jp RESUME

; ---- 0xA762 LD HL,0x4000: the screen clear hides the sprites -----------------------------------------------------
h_cls:  push af
        ld a,r
        RSET D_HIDE
        pop af
neg_cls:
        nextreg 0x15,SPR_OFF
        ld hl,0x4000
        jp 0xA765

; ---- 0xA7A8 PUSH AF / CALL 0xA7F5: the attribute fill (the blackout before a clear, menus) hides them too ----------
h_col:  push af
neg_col:
        nextreg 0x15,SPR_OFF
        call 0xA7F5
        push af
        ld a,r
        RSET D_HIDE
        pop af
        jp 0xA7AC
rom_end:

; ---- the commit, in the state page --------------------------------------------------------------------------------
        ORG 0x6000
commit:
; colours: rewrite the three palette blocks when the scheme changed
        ld a,(COL1)
        ld b,a
        ld a,(COL2)
        ld c,a
        ld hl,(V_COL)
        ld a,l
        cp b
        jr nz,.pal
        ld a,h
        cp c
        jr z,.nopal
.pal:   ld l,b
        ld h,c
        ld (V_COL),hl
        call palette
.nopal:
; per object: its bottom row (YB) and depth key (KEY): the shadow 0, the markers FF, the ball its shadow's row, a
; player his own; not drawn FE (in both)
        ld ix,OBJ0
        ld de,27
        ld hl,YB
        ld c,0
.yb:    ld a,0xFE
        bit 0,(ix+1)
        jr z,.st
        call ybot
        ld (hl),a
        ld b,a
        ld a,c
        or a
        jr z,.ky                ; the shadow: key 0
        cp 5
        ld a,0xFF
        jr c,.ky                ; a marker
        ld a,b
        jr nz,.ky               ; a player
        ld a,(YB)               ; the ball: its shadow's row when the shadow is drawn
        cp 0xFE
        jr c,.ky
        ld a,b
        jr .ky
.st:    ld (hl),a
.ky:    push hl
        ld l,c
        ld h,KEY >> 8
        ld (hl),a
        pop hl
        inc hl
        add ix,de
        inc c
        ld a,c
        cp NOBJ
        jr nz,.yb
; insertion sort of the persistent order LIST by KEY (stable; the last commit's order makes it nearly sorted)
        ld d,KEY >> 8
        ld c,1
.si:    ld l,c
        ld h,LIST >> 8
        ld a,(hl)
        ld (V_K),a
        ld e,a
        ld a,(de)
        ld b,a                  ; the key to place
.sj:    ld a,l
        or a
        jr z,.sput
        dec l
        ld e,(hl)
        ld a,(de)               ; the key before it
        cp b
        jr z,.sstop
        jr c,.sstop
        inc l
        ld (hl),e
        dec l
        jr .sj
.sstop: inc l
.sput:  ld a,(V_K)
        ld (hl),a
        inc c
        ld a,c
        cp NOBJ
        jr nz,.si
.sorted:
; show, sprite 0 upwards in depth order (the higher number is drawn on top); the hash table at slot 2: the keepers'
; graphics face the other way when the game's flag 0xB0AF differs from the start's (0xAA3A mirrors them in place)
        ld a,(KFLAG)
        ld hl,V_KF0
        cp (hl)
        ld a,HASH
        jr z,.kf
        ld a,HASH_M
.kf:    nextreg 0x52,a
        ld bc,0x303B
        xor a
        out (c),a
        ld (V_N),a
        ld hl,LIST
.obj:   push hl
        ld a,(hl)
        ld l,a
        ld h,KEY >> 8
        ld a,(hl)
        cp 0xFE
        call nz,show
        pop hl
        inc l
        ld a,l
        cp NOBJ
        jr nz,.obj
        nextreg 0x52,ULA0
; hide the sprites the last commit showed beyond this one
        ld a,(V_N)
        ld c,a
        ld a,(V_LASTN)
        sub c
        jr c,.hid
        jr z,.hid
        ld b,a
        xor a
.hl:    out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .hl
.hid:   ld a,(V_N)
        ld (V_LASTN),a
neg_show:
        nextreg 0x15,SPR_ON
        ret

; IX = record -> A = the bottom row's y. Keeps BC, DE, HL.
ybot:   push bc
        ld a,(ix+24)
        ld c,a
        and 0x18
        rlca
        rlca
        rlca
        ld b,a
        ld a,(ix+23)
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,c
        and 7
        or b
        pop bc
        ret

; L = object index -> its sprites
show:   ld a,l
        add a,a
        ld l,a
        ld h,RECADDR >> 8
        ld a,(hl)
        ld ixl,a
        inc l
        ld a,(hl)
        ld ixh,a
        ld a,l
        rrca
        and 0x7F                ; the index again
        ld (V_K),a
        ld b,0x20               ; the ball, its shadow, the markers: block 2
        cp 6
        jr c,.blk
        ld b,0x00
        bit 7,(ix+0)
        jr z,.blk
        ld b,0x10               ; team 2: block 1
.blk:   ld a,b
        ld (V_PAL),a
; the graphic address in the hash table (2048 slots of lo, hi, image, x offset + 32 at 0x4000; linear probe)
        ld e,(ix+21)
        ld d,(ix+22)
        push de
        ld a,e
        ld e,HMUL
        mul d,e                 ; slot = (hi * HMUL + lo) & 0x7FF
        add a,e
        ld l,a
        ld a,d
        adc a,0
        and 7
        ld h,a
        pop de
        add hl,hl
        add hl,hl
        set 6,h
.probe: ld a,(hl)
        cp e
        jr nz,.next
        inc l
        ld a,(hl)
        dec l
        cp d
        jr z,.hit
.next:  ld a,(hl)
        inc l
        or (hl)
        jr z,.miss              ; an empty slot (lo 0, hi 0)
        inc hl
        inc hl
        inc hl
        res 5,h                 ; wrap inside 0x4000-0x5FFF
        jr .probe
.miss:  ld hl,V_MISS
        inc (hl)
        ret
.hit:   inc l
        inc l
        ld b,(hl)               ; image id
        inc l
        ld c,(hl)               ; x offset + 32
        bit 4,(ix+2)
        jr z,.one
        ld l,b
        ld h,DOUBLE >> 8
        ld a,(hl)
        or a
        jr z,.one
        ld b,a
.one:
; X base = 8 * column + offset + 32 (0..286)
        ld a,(ix+23)
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,c
        ld d,0
        add hl,de
        ex de,hl
        ld a,(V_K)
        add a,YB & 0xFF
        ld l,a
        ld h,YB >> 8
        ld c,(hl)               ; C = bottom row
; the image record: n, then per tile dx, dy + 33 - rows, X mirror, attribute 3, attribute 4
        ld l,b
        ld h,0
        add hl,hl
        ld a,l
        add a,IMGPTR & 0xFF
        ld l,a
        ld a,h
        adc a,IMGPTR >> 8
        ld h,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(hl)               ; tiles
        inc hl
.tile:  ld a,(hl)               ; dx (signed: a mirrored keeper's first tile can start left of the image)
        inc hl
        push hl
        ld l,a
        rlca
        sbc a,a
        ld h,a
        add hl,de               ; X
        bit 7,h
        jr nz,.offp             ; left of the screen
        ld a,h
        or a
        jr z,.xok
        ld a,l
        cp 288 - 256
        jr nc,.offp             ; right of the screen
.xok:   ld a,l
        ld ixl,a                ; X low
        ld a,h
        ld ixh,a                ; X8
        pop hl
        ld a,(hl)
        add a,c                 ; Y = bottom + dy + 33 - rows
        cp 224
        jr nc,.toff
        push af
        ld a,ixl
        out (0x57),a
        pop af
        out (0x57),a
        inc hl
        ld a,(V_PAL)
        or (hl)
        or ixh
        out (0x57),a
        inc hl
        ld a,(hl)
        out (0x57),a
        inc hl
        ld a,(hl)
        out (0x57),a
        inc hl
        ld a,(V_N)
        inc a
        ld (V_N),a
        djnz .tile
        ret
.offp:  pop hl
.toff:  inc hl
        inc hl
        inc hl
        inc hl
        djnz .tile
        ret

; B = COL1, C = COL2 -> sprite palette blocks 0 (team 1), 1 (team 2), 2 (ball, shadow, markers):
; index 1 = the ink, index 2 = the pitch paper (a player's enclosed pixels)
palette:
        nextreg 0x43,0x20
        ld a,b
        and 0x40
        rrca
        rrca
        rrca
        ld e,a                  ; 8 when BRIGHT
        ld a,b
        rrca
        rrca
        rrca
        and 7
        or e
        call rgb
        ld d,a                  ; the pitch paper
        nextreg 0x40,0x01
        ld a,b
        and 7
        or e
        call rgb
        nextreg 0x41,a
        ld a,d
        nextreg 0x41,a
        nextreg 0x40,0x11
        ld a,c
        and 7
        or e
        call rgb
        nextreg 0x41,a
        ld a,d
        nextreg 0x41,a
        nextreg 0x40,0x21
        ld a,b
        and 7
        or e
        call rgb
        nextreg 0x41,a
        ld a,d
        nextreg 0x41,a
        ret

rgb:    push hl
        ld l,a
        ld h,RGB >> 8
        ld a,(hl)
        pop hl
        ret

        INCLUDE "lib/hlib_pace.asm"

hlib_r_set:
        push bc
        ld c,a
        ld a,(V_R)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (V_R + 1),a
        pop bc
        ret
page_end:

; ---- setup: the atlas into pattern memory, sprites off, index 0 transparent -----------------------------------------
        ORG 0xD000
setup:  nextreg 0x54,PAT0
        nextreg 0x55,PAT0 + 1
        ld bc,0x303B
        xor a
        out (c),a
        ld hl,0x8000
        ld d,64
.up:    ld bc,0x005B
        otir
        dec d
        jr nz,.up
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,SPR_OFF
        ret
setup_end:

        SAVEBIN "md2_rom.bin",0x3A08,rom_end-0x3A08
        SAVEBIN "md2_page.bin",0x6000,page_end-0x6000
        SAVEBIN "md2_setup.bin",0xD000,setup_end-0xD000

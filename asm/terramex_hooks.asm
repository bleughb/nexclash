; Terramex (Grandslam 1987, 128K) - the plotters' figures (explorer, creatures) and items as hardware sprites over the
; game's own screen. Engine nexclash/terramex.py, facts games/terramex.md, sites docs/sites/terramex.json (every game
; address below is a SITE_* name).
;
; The game ORs each figure (3 x 24 bytes, a mask over the row above, the row and the row below) into a back buffer
; with the plotter 0x9C7E, the items into buffer and screen with 0x9DF8, then copies the dirty boxes to the screen. The
; build turns the plotters' stores into loads (same length and time; card patch.scratch-redirect) and adds three hooks:
;   e_commit (after the copier, the frame's scenery complete on the screen): every figure slot and item slot becomes
;            four 16 x 16 4-bit sprites (24 x 24 used): pixel 1 = the figure (its type's ink), 2 = the mask's surround
;            (black, the play area's paper), 0 = transparent; draw order kept (later on top).
;   e_hider  (room set-up) and e_hidel (leaving play): every figure sprite off; the next commit shows them again.
; Pattern cache (card optimise.pattern-cache): an image is fixed by (graphic, mirror, figure or item): the graphics
; never changed over the recording. 32 entries of 4 patterns; a miss builds into the entry unused longest, never one
; the last commit or this one shows.
; The interrupt routine writes 7FFD (music in bank 6), which on the Next puts the ROM back in slots 0 and 1, so the
; hooks' state page sits at slot 5 (0xA000-0xBFFF: never touched by the interrupt routine or the music, measured) and
; interrupts stay as the game has them. Code: alt ROM image 1 (slot 1, kept by a 7FFD write). Hooks run at 28 MHz,
; give the caller's speed back and hand R back as the original leaves it (the game reads R at 0x91FB and 0x93A6).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 5 inside a hook
GAME_PG   EQU 5                                 ; not-address: the game's own page at slot 5 (bank 2, upper half)
ST        EQU 0xA000                            ; not-address: slot 5, where the state page is while a hook runs
HLIB_V_R  EQU ST + 0x00                         ; not-address: state: R at entry, R to set, A saved
V_CUR     EQU ST + 0x04                         ; not-address: state: commit counter (cache stamps)
V_OLD     EQU ST + 0x05                         ; not-address: state: sprites shown by the last commit
V_NEW     EQU ST + 0x06                         ; not-address: state: sprites made by this commit so far
V_BAD     EQU ST + 0x07                         ; not-address: state: figures dropped (the verifier fails on it)
V_E       EQU ST + 0x08                         ; not-address: state: this image's cache entry (0-31)
V_G       EQU ST + 0x09                         ; not-address: state: key: graphic number
V_F       EQU ST + 0x0A                         ; not-address: state: key: bit 7 mirrored, bit 0 item
V_COL     EQU ST + 0x0B                         ; not-address: state: palette offset (high nibble)
V_X       EQU ST + 0x0C                         ; not-address: state: x pixel, then y line at V_X + 1
V_FORCE   EQU ST + 0x0F                         ; not-address: state: misses that took an entry on show
KEYS      EQU ST + 0x100                        ; not-address: state: 32 keys of 2 bytes (graphic, flags)
STAMP     EQU ST + 0x140                        ; not-address: state: V_CUR at each entry's last use
NIB       EQU ST + 0x200                        ; not-address: state: 256 x 2 bytes: (graphic nibble, mask nibble) -> 4 pixels
FCOL      EQU ST + 0x400                        ; not-address: state: figure graphic -> palette offset
ICOL      EQU ST + 0x500                        ; not-address: state: item graphic -> palette offset
WG        EQU ST + 0x600                        ; not-address: state: image bytes, screen column c row r at WG + 24 c + r
WM        EQU WG + 72                           ; not-address: state: the mask bytes, same layout
NENT      EQU 32                                ; not-address: cache entries
MAXSPR    EQU 64                                ; not-address: sprites 0-63 (8 images of 4)
EMPTY     EQU 127                               ; not-address: the figure slots' empty graphic (all zero bytes)
DELTA     EQU 118                                 ; not-address: R correction of e_commit (verifier: hooklib.r_check)
DELTA_H   EQU 118                                 ; not-address: R correction of e_hider
DELTA_L   EQU 116                                 ; not-address: R correction of e_hidel

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- after the copier: the frame's figures and items become sprites ---------------------------------------------------
e_commit:
        nextreg 0x55,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        ld hl,V_CUR
        inc (hl)
        xor a
        ld (V_NEW),a
        ld ix,SITE_FIGURE_TABLE
        ld b,5
.f:     push bc
        ld a,(ix+2)
        cp EMPTY
        jr z,.fn
        ld (V_G),a
        ld a,(ix+3)
        and 0x80
        ld (V_F),a
        ld l,(ix+0)
        ld h,(ix+1)
        call place
.fn:    ld de,4
        add ix,de
        pop bc
        djnz .f
        ld ix,SITE_LOCAL_ITEM_SLOT0
        call item
        ld ix,SITE_LOCAL_ITEM_SLOT1
        call item
        ld ix,SITE_LOCAL_ITEM_SLOT2
        call item
        ld a,(V_NEW)                            ; the last commit's sprites not reused: off
        ld c,a
        ld a,(V_OLD)
        sub c
        jr c,.hd2
        jr z,.hd2
        ld b,a
        ld a,c
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .hd
.hd2:   ld a,c
        ld (V_OLD),a
        HLIB_SPEED_OUT_SP
        ld a,DELTA
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        ld hl,SITE_FIGURE_TABLE + 0x40    ; the displaced LD HL,new boxes
        jp SITE_LOCAL_COMMIT_BODY

; IX = item slot: x on a cell column, y, graphic (254, 255: none)
item:   ld a,(ix+2)
        cp 254
        ret nc
        ld (V_G),a
        ld a,1
        ld (V_F),a
        ld a,(ix+0)
        and 0xF8
        ld l,a
        ld h,(ix+1)
        ; fall into place

; L = x, H = y, V_G / V_F = the key: four sprites from V_NEW on. IX kept.
place:  ld (V_X),hl
        ld a,(V_NEW)
        cp MAXSPR - 3
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    call lookup
        call nc,build
        ld a,(V_F)
        and 1
        ld h,high FCOL
        jr z,.c
        ld h,high ICOL
.c:     ld a,(V_G)
        ld l,a
        ld a,(hl)
        ld (V_COL),a
        ld c,0                                  ; quarter q: column q and 1, row q >> 1
.q:     ld a,(V_NEW)
        nextreg 0x34,a
        ld a,c
        and 1
        rrca
        rrca
        rrca
        rrca                                    ; 16 * (q and 1)
        add a,32
        ld l,a
        ld h,0
        ld a,(V_X)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a                                  ; HL = X = 32 + x + 16 * column
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld b,a                                  ; X8
        ld a,c
        and 2
        add a,a
        add a,a
        add a,a                                 ; 16 * row
        add a,32
        ld hl,V_X + 1
        add a,(hl)                              ; Y = 32 + y + 16 * row (y at most 104)
        nextreg 0x36,a
        ld a,(V_COL)
        or b
        nextreg 0x37,a
        ld a,(V_E)
        add a,a
        ld b,a
        ld a,c
        srl a
        add a,b                                 ; pattern 4 e + q: N5-N0 = 2 e + (q >> 1)
        or 0xC0                                 ; visible, attribute 4 follows
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca                                    ; N6 = q and 1
        or 0x80                                 ; 4-bit pattern
        nextreg 0x39,a
        ld hl,V_NEW
        inc (hl)
        inc c
        ld a,c
        cp 4
        jr nz,.q
        ret

; V_G / V_F -> V_E = the image's entry, carry set when it already holds the image (a hit). A miss takes the entry with
; the oldest stamp of age 2 or more (never shown by the last commit or this one) and writes the key. Stamp = V_CUR.
lookup: ld hl,KEYS
        ld a,(V_G)
        ld d,a
        ld a,(V_F)
        ld e,a
        ld b,NENT
.l:     ld a,(hl)
        cp d
        jr nz,.n
        inc l
        ld a,(hl)
        dec l
        cp e
        jr z,.hit
.n:     inc l
        inc l
        djnz .l
        ld hl,STAMP
        ld bc,NENT << 8                         ; B = entries, C = the best age
        ld de,0                                 ; D = the best entry, E = this entry
.a:     ld a,(V_CUR)
        sub (hl)
        cp c
        jr c,.a2
        jr z,.a2
        ld c,a
        ld d,e
.a2:    inc l
        inc e
        djnz .a
        ld a,c
        cp 2
        jr nc,.fr
        ld hl,V_FORCE
        inc (hl)
.fr:    ld a,d
        ld (V_E),a
        add a,a
        add a,low KEYS
        ld l,a
        ld h,high KEYS
        ld a,(V_G)
        ld (hl),a
        inc l
        ld a,(V_F)
        ld (hl),a
        call stamp
        or a                                    ; carry clear: a miss
        ret
.hit:   ld a,l
        sub low KEYS
        srl a
        ld (V_E),a
        call stamp
        scf
        ret

stamp:  ld a,(V_E)
        add a,low STAMP
        ld l,a
        ld h,high STAMP
        ld a,(V_CUR)
        ld (hl),a
        ret

; A = a graphic byte -> A as the plotter sees it (mirrored through the game's table when V_F bit 7). HL kept.
mir:    push hl
        ld hl,V_F
        bit 7,(hl)
        jr z,.n
        ld h,high SITE_LOCAL_MIRROR_TABLE
        ld l,a
        ld a,(hl)
.n:     pop hl
        ret

; The image of V_G / V_F into entry V_E: the plotter's bytes (graphic, mask = table[above | row | below], the row
; above column's first row 0, the row below the last row the next byte in memory, as 0x9C7E reads them), mirrored in
; screen column order when V_F bit 7, then 4 patterns: (columns 0-1, rows 0-15), (column 2), (columns 0-1, rows 16-23),
; (column 2, rows 16-23); the rest transparent. IX kept.
build:  push ix
        ld a,(V_G)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; 72 * graphic
        ld a,(V_F)
        and 1
        ld de,SITE_GFX_TABLE
        jr z,.g
        ld de,SITE_LOCAL_ITEM_GRAPHICS
.g:     add hl,de
        ld ix,WG
        ld a,(V_F)
        rla
        jr nc,.c0
        ld ix,WG + 48                           ; mirrored: graphic column 0 is screen column 2
.c0:    ld b,3
.col:   push bc
        ld c,0                                  ; the row above the first row
        ld b,24
.row:   ld a,(hl)
        call mir
        ld d,a
        inc hl
        ld a,(hl)
        call mir
        or d
        or c
        ld e,a
        ld a,d
        ld (ix+0),a
        ld c,a
        push hl
        ld h,high SITE_MASK_TABLE
        ld l,e
        ld a,(hl)
        pop hl
        ld (ix+72),a
        inc ix
        djnz .row
        ld a,(V_F)
        rla
        jr nc,.nx
        ld de,-48
        add ix,de
.nx:    pop bc
        djnz .col
        ld a,(V_E)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; pattern 4 e, from its first byte
        ld ix,WG
        ld d,16
.tl:    ld a,(ix+0)
        ld e,(ix+72)
        call put
        ld a,(ix+24)
        ld e,(ix+96)
        call put
        inc ix
        dec d
        jr nz,.tl
        ld ix,WG + 48
        ld d,16
.tr:    ld a,(ix+0)
        ld e,(ix+72)
        call put
        ld b,4
        call zeros
        inc ix
        dec d
        jr nz,.tr
        ld ix,WG + 16
        ld d,8
.bl:    ld a,(ix+0)
        ld e,(ix+72)
        call put
        ld a,(ix+24)
        ld e,(ix+96)
        call put
        inc ix
        dec d
        jr nz,.bl
        ld b,64
        call zeros
        ld ix,WG + 64
        ld d,8
.br:    ld a,(ix+0)
        ld e,(ix+72)
        call put
        ld b,4
        call zeros
        inc ix
        dec d
        jr nz,.br
        ld b,64
        call zeros
        pop ix
        ret

; A = graphic byte, E = mask byte -> 4 pattern bytes out (NIB: 2 bytes per (graphic nibble, mask nibble)). D, E kept.
put:    push de
        ld d,a
        and 0xF0
        ld l,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        or l
        call nib
        ld a,d
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        ld l,a
        ld a,e
        and 15
        or l
        call nib
        pop de
        ret

nib:    ld l,a
        ld h,NIB >> 9
        add hl,hl                               ; NIB + 2 * index
        ld bc,0x025B
        otir
        ret

; B = count: that many transparent pattern bytes out
zeros:  ld c,0x5B
        xor a
.z:     out (c),a
        djnz .z
        ret

; ---- room set-up and leaving play: every figure sprite off (Default 5; the next commit shows them again) ----------------
e_hider:
        nextreg 0x55,STATE
        HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        call hide_sprites
        HLIB_SPEED_OUT_SP
        ld a,DELTA_H
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        push af                                 ; the displaced PUSH AF / LD HL,room list
        ld hl,SITE_LOCAL_ROOM_TABLE
        jp SITE_LOCAL_ROOM_BODY

e_hidel:
        nextreg 0x55,STATE
        HLIB_R_IN
        push af
        push bc
        HLIB_SPEED_IN_SP
        call hide_sprites
        HLIB_SPEED_OUT_SP
        ld a,DELTA_L
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x55,GAME_PG
        push hl                                 ; the displaced CALL: its return address, then the callee
        ld hl,SITE_LOCAL_PLAY_LEAVE + 3
        ex (sp),hl
        jp SITE_LOCAL_LEAVE_CALLEE

; every figure sprite (0 .. MAXSPR - 1) off, V_OLD = 0. AF, B lost.
hide_sprites:
        ld b,MAXSPR
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        xor a
        ld (V_OLD),a
        ret

rom_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     ld e,0
.n:     ld a,e
        cp 1
        ld a,0                                  ; every other index black (2 = the mask surround)
        jr nz,.w
        ld a,(hl)
.w:     nextreg 0x41,a
        inc e
        ld a,e
        cp 16
        jr nz,.n
        inc hl
        dec d
        jr nz,.k
        nextreg 0x4B,0                          ; transparent index 0
        xor a
.hd:    nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hd
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,0                          ; the play area: the buffer's 128 lines, full width
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01                       ; sprites on, over the ULA, sprite 127 on top
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "terramex_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "terramex_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

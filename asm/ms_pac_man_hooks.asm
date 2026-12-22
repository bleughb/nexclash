; Ms. Pac-Man (Atarisoft 1984, 128K) - the six figure records as hardware sprites over the game's own screen.
; Engine nexclash/ms_pac_man.py, facts games/ms_pac_man.md, sites docs/sites/ms_pac_man.json (game addresses: SITE_*).
;
; Play runs in an IM 2 handler with DI: a draw loop over 6 figure records (each ORed onto the screen by one plotter,
; which reads the screen back), then a move loop that takes random numbers from R. The game keeps drawing every
; figure on the ULA; the build adds (cards patch.display-atomic-switch, patch.preserve-r):
;   e_draw  (draw loop tail, JP over DJNZ head / LD B,6): while figures are left, the DJNZ back to the head; after the
;           last one, all 6 records become sprites in one burst (patterns into the bank not shown, then attributes),
;           then LD B,6 and on to the move loop.
;   e_maze  (maze builder entry): every figure sprite off, then the displaced LD HL.
;   e_alt   (the handler's other mode, between-play animations): every figure sprite off, then the displaced LD IX.
; R is handed back exactly as the original leaves it at the continue point (the move loop reads it). The commit runs at
; 28 MHz and gives the caller's speed back; the loop-back path and the hide hooks run at the caller's speed.
; Code: alt ROM image 1 (ROM code never runs: no PC below 0x4000 over the whole recording); state: page STATE at slot 0
; inside the commit only (the handler runs DI).
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 in the commit
V_R0      EQU 0x0000                            ; not-address: state page offset: R read at the commit's entry
V_BANK    EQU 0x0001                            ; not-address: state page offset: pattern bank of the last commit (0 / 16)
V_SPR     EQU 0x0002                            ; not-address: state page offset: the record's first sprite
SHADOW    EQU 14                                ; not-address: bank 7's first 8K page (the shadow screen), slot 0 in the commit
KEYS      EQU 0x0040                            ; not-address: state page offset: pattern keys, 2 banks x 6 records x 3 bytes
O_BASE    EQU 0x0081                            ; not-address: state page offset: a figure's outside / hole map, 3 columns 16 apart, row 0 first (pads at -1 and +8 stay 0)
HC        EQU 0x0600                            ; not-address: state page offset: hole cache, 128 entries of 32 bytes (key graphic, column-2 flag; 24 hole bytes by column)
I_OFF     EQU 0x30                              ; not-address: offset of the figure's ink copy from O_BASE (same layout)
EXP       EQU 0x0100                            ; not-address: 1024 bytes: byte -> 4 nibble-pair bytes (pixel 1 or 0)
NSPR      EQU 12                                ; not-address: sprites 0-11, two per record
REC_STEP  EQU 32                                ; not-address: figure record size
DELTA_L   EQU 5                                 ; not-address: R correction of the loop-back path
DELTA_C   EQU 7                                 ; not-address: R correction of the commit path
DELTA_H   EQU 17                                ; not-address: R correction of the two hide hooks
DELTA_K   EQU 19                                ; not-address: R correction of the delay hooks
HLIB_IFF_FIXED_R EQU 1

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; RADJ k: A = bit 7 of A, (A - k) in bits 6:0 (R keeps bit 7: only LD R,A changes it). Flags lost.
        MACRO RADJ k
        sub k
        jp pe,2F                                ; 0x80..0x80+k-1 became positive: bit 7 back on
        jr nc,1F
        and 0x7F                                ; 0..k-1 borrowed into bit 7: off again
        jr 1F
2:      or 0x80
1:
        ENDM

        ORG ROM_ORG

; ---- draw loop tail: DJNZ head; after the last figure the commit, then LD B,6 ------------------------------------------
; M1 count: the site's JP, PUSH AF, LD A,R (2) before the read: A = R0 + 4 where R0 is R before the site. The original
; reaches the head with R0 + 1 (DJNZ) and the move head with R0 + 2 (DJNZ, LD B,6).
e_draw: push af
        ld a,r
        djnz .back
        jr .last
.back:  RADJ DELTA_L                            ; after LD R,A: POP AF, JP = 2 M1 -> R0 + 1
        ld r,a
        pop af
        jp SITE_LOCAL_DRAW_HEAD

.last:  nextreg 0x50,STATE
        ld (V_R0),a
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_SP                        ; A, F, B, C lost; the caller's speed on the stack
        ld a,(V_BANK)
        xor 16
        ld (V_BANK),a
        ld ix,SITE_LOCAL_FIGURE_FIRST
        ld bc,0x0600                            ; 6 records, sprite 0 first
.rec:   push bc
        ld a,(ix+6)
        or a
        jr z,.off
        ld a,(ix+23)
        and 0x14
        cp 4                                    ; the plotter draws nothing for this flag mix (0xC1C6)
        jr z,.off
        call figure
        jr .nx
.off:   ld a,c
        call hide2
.nx:    ld de,-REC_STEP
        add ix,de
        pop bc
        inc c
        inc c
        djnz .rec
        call shadow
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(V_R0)
        RADJ DELTA_C                            ; after LD R,A: NEXTREG (2), POP AF, LD B,6, JP = 5 M1 -> R0 + 2
        ld r,a
        nextreg 0x50,0xFF
        pop af
        ld b,6
        jp SITE_LOCAL_MOVE_HEAD

; The shown screen: bank 5's 6912 bytes into bank 7 (page SHADOW at slot 0) by zxnDMA, each committed figure's cells
; that hold its colour take the scenery's attribute (the maze copy, cell + 0x2500), then the ULA shows bank 7. Game
; memory (bank 5) stays the original's: the game reads its attributes back (walls, collisions). AF, BC, DE, HL, IX lost.
shadow: nextreg 0x50,SHADOW
        ld hl,dma_copy
        ld bc,(dma_copy_end-dma_copy)*256+0x6B
        otir
        ld ix,SITE_LOCAL_FIGURE_FIRST
        ld b,6
.r:     push bc
        ld a,(ix+6)
        or a
        jr z,.n
        ld a,(ix+23)
        and 0x14
        cp 4
        jr z,.n
        ld l,(ix+20)
        ld h,(ix+21)                            ; the figure's first attribute cell
        ld c,(ix+9)
        call cells
        ld de,32
        add hl,de
        call cells
.n:     ld de,-REC_STEP
        add ix,de
        pop bc
        djnz .r
        nextreg 0x69,0x40                       ; ULA shows bank 7 (Timex modes off, Layer 2 off: as the game has them)
        nextreg 0x50,STATE
        ret

; HL = attribute cell (game view), C = figure colour: 3 cells from HL (past column 31 on at column 1, as the plotter's
; 0xC1F2); a shown cell holding C takes the scenery's. HL kept; AF, B, DE lost.
cells:  push hl
        ld b,3
.c:     ld a,h
        cp 0x5B
        jr nc,.x                                ; below the attribute file
        ld d,h
        ld e,l
        ld a,h
        add a,0x25
        ld h,a
        ld a,(hl)                               ; the scenery's attribute (the maze copy)
        ex de,hl
        res 6,h                                 ; the shown copy: HL - 0x4000 (page SHADOW at slot 0)
        ld e,a
        ld a,(hl)
        cp c
        jr nz,.k
        ld (hl),e
.k:     set 6,h
        ld a,l
        and 31
        cp 31
        jr z,.w
        inc hl
        djnz .c
        jr .x
.w:     ld a,l
        sub 30
        ld l,a
        djnz .c
.x:     pop hl
        ret

dma_copy:
        db 0x83,0xC3,0x7D
        dw 0x4000,0x1B00                        ; not-address: bank 5's screen, 6912 bytes
        db 0x14,0x10,0xAD
        dw 0x0000                               ; not-address: page SHADOW at slot 0
        db 0x82,0xCF,0x87
dma_copy_end:

; A = first sprite of a record: it and the next one off. AF lost.
hide2:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
        ret

; IX = record, C = its first sprite. Sprite C: graphic columns 0-1, sprite C + 1: column 2 (when +24 is not 0).
; Patterns: 4-bit pattern C + bank (bank 0 or 16), rows 0-7 written, rows 8-15 stay 0 from the setup; written only when
; the bank's key for the record (graphic address, third-column flag) differs (the graphics are never rewritten in play).
figure: ld a,c
        ld (V_SPR),a
        srl a                                   ; the record's key: KEYS + 32 * (bank / 16) + 3 * (sprite / 2)
        ld l,a
        add a,a
        add a,l
        ld l,a
        ld a,(V_BANK)
        add a,a
        add a,l
        add a,KEYS
        ld l,a
        ld h,0
        ld a,(ix+7)                             ; key = graphic, third-column flag: the bank's patterns already hold it
        cp (hl)
        jr nz,.m0
        inc hl
        ld a,(ix+8)
        cp (hl)
        jr nz,.m1
        inc hl
        ld a,(ix+24)
        cp (hl)
        jp z,.two                               ; a hit: place only
        jr .m2
.m0:    ld (hl),a
        inc hl
        ld a,(ix+8)
.m1:    ld (hl),a
        inc hl
        ld a,(ix+24)
.m2:    ld (hl),a
        call holes                              ; IY = the enclosed paper pixels (solid inside the shape), by column
        ld a,(V_SPR)
        ld hl,V_BANK
        add a,(hl)
        call pslot
        ld l,(ix+7)
        ld h,(ix+8)                             ; HL = the new graphic, 8 bytes a column
        ld b,8
.ra:    push bc
        ld a,(hl)
        ld e,(iy+0)
        call expand
        push hl
        ld bc,8
        add hl,bc
        ld a,(hl)
        ld e,(iy+8)
        call expand
        pop hl
        inc hl
        inc iy
        pop bc
        djnz .ra
        ld a,(ix+24)
        or a
        jr z,.two
        ld a,(V_SPR)
        ld hl,V_BANK
        add a,(hl)
        inc a
        call pslot
        ld l,(ix+7)
        ld h,(ix+8)
        ld de,16
        add hl,de                               ; column 2
        add iy,de                               ; IY was moved 8 rows on: its column 2 is 8 + 8 further
        ld de,-8
        add iy,de
        ld b,8
.rb:    push bc
        ld a,(hl)
        ld e,(iy+0)
        call expand
        ld bc,0x045B
        xor a
.z:     out (c),a
        djnz .z
        inc hl
        inc iy
        pop bc
        djnz .rb
.two:   ; place: screen address -> X = 32 + 8 * column, Y = 32 + line
        ld l,(ix+18)
        ld h,(ix+19)
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        ld e,a                                  ; 8 * column (0-248)
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld d,a                                  ; line bits 7:6
        ld a,l
        rrca
        rrca
        and 0x38
        or d
        ld d,a
        ld a,h
        and 7
        or d
        add a,32
        ld d,a                                  ; D = Y (at most 223)
        ld a,(ix+9)                             ; colour attribute: palette offset = ink + 8 * bright
        and 7
        bit 6,(ix+9)
        jr z,.nb
        or 8
.nb:    add a,a
        add a,a
        add a,a
        add a,a
        ld l,a                                  ; L = offset << 4
        ld a,(V_SPR)
        call place
        ld a,(ix+24)
        or a
        jr z,.hb
        ld a,e
        add a,16
        ld e,a
        jr nc,.nc
        ld a,l
        xor 1                                   ; carry into X8 (place adds the 32 offset's X8 itself)
        ld l,a
.nc:    ld a,(V_SPR)
        inc a
        jp place
.hb:    ld a,(V_SPR)
        inc a
        nextreg 0x34,a
        nextreg 0x38,0
        ret

; A = sprite, E = 8 * column (+16), D = Y, L = palette offset << 4 | extra X8. Pattern = sprite + bank.
place:  nextreg 0x34,a
        push af
        ld a,e
        add a,32
        nextreg 0x35,a
        ld a,0
        adc a,0                                 ; X8 from X = 32 + E
        xor l
        nextreg 0x37,a
        ld a,d
        nextreg 0x36,a
        pop af
        push hl
        ld h,a
        ld a,(V_BANK)
        add a,h
        ld h,a                                  ; H = 4-bit pattern 0-127
        srl a
        or 0xC0                                 ; visible, attribute 4 follows
        nextreg 0x38,a
        ld a,h
        and 1
        rrca
        rrca                                    ; N6 in bit 6
        or 0x80                                 ; 4-bit pattern, Y8 = 0
        nextreg 0x39,a
        pop hl
        ret

; A = 4-bit pattern 0-127: the pattern port's slot (bit 7 = the second half of a 256-byte slot). BC lost.
pslot:  srl a
        jr nc,.e
        or 0x80
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; A = 8 ink pixels, E = 8 hole pixels (never both) -> 4 pattern bytes out of the sprite pattern port: nibble 1 ink,
; 2 hole (palette entry 2 of every offset is black, opaque: the paper the original shows there), 0 transparent.
; EXP: 4 bytes per value, nibbles 0 / 1. BC, DE lost.
expand: push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,EXP
        add hl,bc
        ld a,e
        or a
        jr nz,.f                                ; holes in this byte
        ld bc,0x045B
        otir
        pop hl
        ret
.f:     push hl
        ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        add hl,bc
        ex de,hl                                ; DE = the holes' 4 bytes
        pop hl                                  ; HL = the ink's 4 bytes
        ld bc,0x045B
.x:     ld a,(de)
        add a,a
        add a,(hl)
        out (c),a
        inc hl
        inc de
        djnz .x
        pop hl
        ret

; IX = record -> IY = its graphic's 24 hole bytes (column-major, as the graphic) in the hole cache (direct-mapped by
; graphic address / 8; the graphics are never rewritten in play), made by flood on a miss. AF, BC, DE, HL lost.
holes:  ld l,(ix+7)
        ld h,(ix+8)
        add hl,hl
        add hl,hl
        ld a,l
        and 0xE0
        ld l,a
        ld a,h
        and 0x0F
        add a,HIGH HC
        ld h,a                                  ; HC + 32 * ((graphic / 8) mod 128)
        push hl
        pop iy
        ld a,(ix+7)
        cp (iy+0)
        jr nz,.miss
        ld a,(ix+8)
        cp (iy+1)
        jr nz,.miss
        ld a,(ix+24)
        cp (iy+2)
        jr nz,.miss
.hit:   ld de,3
        add iy,de
        ret
.miss:  push iy
        call flood
        pop iy
        ld a,(ix+7)
        ld (iy+0),a
        ld a,(ix+8)
        ld (iy+1),a
        ld a,(ix+24)
        ld (iy+2),a
        push iy
        pop de
        inc de
        inc de
        inc de
        ld hl,O_BASE
        ld bc,8
        ldir
        ld hl,O_BASE+16
        ld c,8
        ldir
        ld hl,O_BASE+32
        ld c,8
        ldir
        jr .hit

; IX = record. The ink copy (3 columns x 8 rows, column 2 zero for a two-column figure) at O_BASE + I_OFF, then the
; outside: zero pixels 4-connected to the 24 x 8 box's edge, spread until nothing changes; left at O_BASE as the holes:
; zero pixels not outside. AF, BC, DE, HL, IY lost.
flood:  ld l,(ix+7)
        ld h,(ix+8)
        ld de,O_BASE+I_OFF
        ld bc,8
        ldir
        ld de,O_BASE+I_OFF+16
        ld c,8
        ldir
        ld de,O_BASE+I_OFF+32
        ld b,8
        ld a,(ix+24)
        or a
        jr z,.z2
.c2:    ld a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz .c2
        jr .seed
.z2:    xor a
.zl:    ld (de),a
        inc de
        djnz .zl
.seed:  ld iy,O_BASE
        ld b,8
.sl:    ld a,b
        cp 8
        jr z,.full
        dec a
        jr z,.full
        ld a,(iy+I_OFF)
        cpl
        and 0x80                                ; the left edge
        ld (iy+0),a
        ld (iy+16),0
        ld a,(iy+I_OFF+32)
        cpl
        and 1                                   ; the right edge
        ld (iy+32),a
        jr .sn
.full:  ld a,(iy+I_OFF)                         ; the top and bottom rows: every zero pixel is outside
        cpl
        ld (iy+0),a
        ld a,(iy+I_OFF+16)
        cpl
        ld (iy+16),a
        ld a,(iy+I_OFF+32)
        cpl
        ld (iy+32),a
.sn:    inc iy
        djnz .sl
.iter:  ld h,0                                  ; H = 1 when a row grew
        ld iy,O_BASE
        ld b,8
.row:   ld d,(iy+0)
        ld e,(iy+16)
        ld c,(iy+32)
        ld a,e                                  ; column 0: itself, left, right, up, down; not ink
        rlca
        and 1
        ld l,a
        ld a,d
        add a,a
        or l
        ld l,a
        ld a,d
        srl a
        or l
        or d
        or (iy-1)
        or (iy+1)
        ld l,a
        ld a,(iy+I_OFF)
        cpl
        and l
        cp d
        jr z,.s0
        ld (iy+0),a
        ld h,1
.s0:    ld a,c                                  ; column 1
        rlca
        and 1
        ld l,a
        ld a,e
        add a,a
        or l
        ld l,a
        ld a,d
        rrca
        and 0x80
        or l
        ld l,a
        ld a,e
        srl a
        or l
        or e
        or (iy+15)
        or (iy+17)
        ld l,a
        ld a,(iy+I_OFF+16)
        cpl
        and l
        cp e
        jr z,.s1
        ld (iy+16),a
        ld h,1
.s1:    ld a,e                                  ; column 2
        rrca
        and 0x80
        ld l,a
        ld a,c
        add a,a
        or l
        ld l,a
        ld a,c
        srl a
        or l
        or c
        or (iy+31)
        or (iy+33)
        ld l,a
        ld a,(iy+I_OFF+32)
        cpl
        and l
        cp c
        jr z,.s2
        ld (iy+32),a
        ld h,1
.s2:    inc iy
        djnz .row
        ld a,h
        or a
        jp nz,.iter
        ld iy,O_BASE                            ; holes = neither ink nor outside
        ld b,8
.fl:    ld a,(iy+0)
        or (iy+I_OFF)
        cpl
        ld (iy+0),a
        ld a,(iy+16)
        or (iy+I_OFF+16)
        cpl
        ld (iy+16),a
        ld a,(iy+32)
        or (iy+I_OFF+32)
        cpl
        ld (iy+32),a
        inc iy
        djnz .fl
        ret

; ---- hide hooks: every figure sprite off (stateless: no MMU, interrupts held off around the NextReg pairs) ------------
; M1 count before the read: the site's JP, PUSH AF, HLIB_IFF_DI (6, fixed), PUSH AF, LD A,R (2): A = R0 + 11.
; After LD R,A: POP BC, POP AF, JP PE, JR or EI, POP AF, the displaced instruction, JP = 7 M1 + the displaced one's
; prefix. Both sites' originals reach their continue point with R0 + 1 + that prefix: delta 17.
e_maze: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld hl,SITE_LOCAL_MAZE_COPY               ; the displaced LD HL,maze copy
        jp SITE_LOCAL_MAZE_BODY

e_alt:  push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld ix,SITE_FIGURE_TABLE                 ; the displaced LD IX,records
        jp SITE_LOCAL_ALT_BODY

; The freezes with interrupts off and no handler (ghost eaten, death, fruit eaten, the level-end flash) draw on the ULA
; for up to 3 s: every figure sprite off and bank 5 shown (as e_maze), until the next commit. Delta 17 as e_maze: each
; original runs only its displaced instruction from the site to the continue point.
e_ghost: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        set 2,(ix+23)                           ; the displaced instruction
        jp SITE_LOCAL_FREEZE_GHOST_BODY

e_death: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld a,(0xB3EA)                           ; not-address: the displaced LD A,(game flags)
        jp SITE_LOCAL_FREEZE_DEATH_BODY

e_fruit: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld (ix+6),0                             ; the displaced instruction
        jp SITE_LOCAL_FREEZE_FRUIT_BODY

e_flash: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_H
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld de,HW_ATTR                           ; the displaced LD DE,0x5800
        jp SITE_LOCAL_FREEZE_FLASH_BODY

; The delays with interrupts off and no handler after a screen draw (3 x 65535 loop at the delay routine, which is never
; hooked: its DJNZ target lies inside a JP's bytes): every figure sprite off and bank 5 shown, then the CALL done by hand
; (PUSH HL / LD HL,return / EX (SP),HL / JP) so the hook stops at the routine's entry with the original's stack.
; M1 after LD R,A: POP BC, POP AF, JP PE, JR or EI, POP AF, PUSH HL, LD HL, EX (SP),HL, JP = 9 (+ LD B,3 in e_flash0);
; the original reaches the entry with R0 + 1 (CALL; + LD B,3): delta 19.
e_text_a: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_K
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        push hl
        ld hl,SITE_LOCAL_DELAY_TEXT_A + 3                     ; not-address: the caller's return address
        ex (sp),hl
        jp SITE_LOCAL_DELAY_BODY

e_text_b: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_K
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        push hl
        ld hl,SITE_LOCAL_DELAY_TEXT_B + 3                     ; not-address: the caller's return address
        ex (sp),hl
        jp SITE_LOCAL_DELAY_BODY

e_maze4: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_K
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        push hl
        ld hl,SITE_LOCAL_DELAY_MAZE4 + 3                     ; not-address: the caller's return address
        ex (sp),hl
        jp SITE_LOCAL_DELAY_BODY

e_pause: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_K
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        push hl
        ld hl,SITE_LOCAL_DELAY_PAUSE + 3                     ; not-address: the caller's return address
        ex (sp),hl
        jp SITE_LOCAL_DELAY_BODY

e_flash0: push af
        HLIB_IFF_DI
        push af
        ld a,r
        or a                                    ; R as a value: its P/V is never used
        push bc
        push af
        call hide_all
        pop af
        RADJ DELTA_K
        ld r,a
        pop bc
        pop af
        jp pe,.on
        jr .off
.on:    ei
.off:   pop af
        ld b,3                                  ; the displaced LD B,3
        push hl
        ld hl,SITE_LOCAL_DELAY_FLASH0 + 5                     ; not-address: the caller's return address
        ex (sp),hl
        jp SITE_LOCAL_DELAY_FLASH_WAIT

hide_all:
        nextreg 0x69,0                          ; ULA shows bank 5 again (the game's own screen)
        ld b,NSPR
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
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
        ld a,0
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
        ld bc,HW_PORT_SPRITE_SLOT               ; 4-bit patterns 0-31 (both banks) all transparent
        xor a
        out (c),a
        ld de,4096                              ; not-address: 16 slots of 256 bytes
        ld c,0x5B
.p:     out (c),a
        dec de
        ld a,d
        or e
        ld a,0
        jr nz,.p
        nextreg 0x1C,2                          ; sprite clip index reset, the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "mspacman_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "mspacman_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

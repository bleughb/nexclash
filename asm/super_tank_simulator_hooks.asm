; Super Tank Simulator (Code Masters, 1989, 48K) - figures as hardware sprites. Facts and decisions:
; games/super_tank_simulator.md. Module: nexclash/super_tank_simulator.py (atlas, site table, verifier).
;
; The target is the TOSEC tape. The build starts at the tape's 62-byte loader (0x6000), which reads the SCREEN$ and
; the main block with ROM LD-BYTES: 0x0556 in the alt ROM jumps to t_feed, which copies each block from the
; player's tape (Next pages 32-37, supplied by the .nxc) and, after the main block, runs the installer: every game
; site checked against its original bytes, then written (none written on any difference), then the options.
; In play (back-buffer composer: buffer 0x5E00-0x6F3F, 23 bytes a row, copied to the screen by 0x946E):
;   t_plot (0xCA77, the masked plotter's entry) lists the figure (descriptor, selector 0xC86F, buffer address) and
;     sets the plotter's four stores (0xCAA7, 0xCB10, 0xCB13, 0xCB3D) to CP (HL) (same length, T-states and memory
;     cycle as LD (HL),A; the flags after each are dead): the plot runs at the original's speed and writes nothing.
;     A descriptor the atlas lacks gets LD (HL),A back: the game draws it in the buffer as the original.
;   t_shot (0xD96E, inside the shot plotter 0xD956) lists the shot; its four stores are CP (HL) for good.
;   t_bend (0x951D, the blit's end) and t_b2 (0x944A, the menu's copier) show the listed figures: patterns from the
;     atlas into a cache of 31 shape slots (4 x 4-bit 16 x 16 patterns each), then every sprite attribute in one
;     burst (card patch.display-atomic-switch); a slot shown last time is never overwritten.
;   t_clr (0xABAF, the buffer clear) and t_wipe (0xA745, the screen wipe) hide every sprite.
;   t_attr (0xAA56, the level's tile colours copied to 0xF600): with the scenery option, FLASH set on each, so the
;     scenery takes ULA+ palettes 2 / 3 (the panel too, FLASH set once by the installer); text keeps 0 / 1.
; Hook RAM: Next page HP at slot 2 (0x4000) while a hook runs, interrupts off; atlas pages at slot 0 during an
; upload. 28 MHz inside, the caller's speed kept on the stack (card patch.restore-speed); IFF read twice (card
; patch.iff-safe-read). The game never reads R: R is not preserved.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

HP      EQU 26                  ; hook page (16K bank 13's lower half)
TAPE_P0 EQU 32                  ; the SCREEN$ block at page 32, the main block from page 33
SHOT_E  EQU 85                  ; first shot entry (player 0 / 4 px, enemy 0 / 4 px)
MAXFIG  EQU 40
NSLOT   EQU 32                  ; shape slots (slot 0: the shots, resident)

V_N     EQU 0x4000              ; figures listed since the last show
V_SPR   EQU 0x4001              ; sprites shown by the last show
V_NOW   EQU 0x4002              ; show counter
INSTALLED EQU 0x4003            ; 1 = the installer wrote the game sites
V_X     EQU 0x4004
V_Y     EQU 0x4005
V_PAL   EQU 0x4006
V_E     EQU 0x4007
HKEY    EQU 0x4008              ; descriptor hash: (lo + hi * HKEY) & 255
V_BEST  EQU 0x4009
V_SLOT  EQU 0x400A
V_CNT   EQU 0x400B              ; sprites in the burst table
OPT_ENH EQU 0x40F0              ; .nxc options, one byte each (0 off)
OPT_SCEN EQU 0x40F1
OPT_LIVES EQU 0x40F2
OPT_IMM EQU 0x40F3
OPT_L2  EQU 0x40F4
LIST    EQU 0x4100              ; MAXFIG x 4: entry, sprite X, sprite Y, 0
HASH    EQU 0x4200              ; 256 x 4: descriptor lo, hi, entry (selector 0), entry (selector 1); 255 = none
ATLAS   EQU 0x4600              ; 128 x 4: page, offset high byte (slot 0), palette offset << 4, 0
ESLOT   EQU 0x4800              ; entry -> shape slot (0 = not loaded)
SLOTE   EQU 0x4880              ; shape slot -> entry (255 = free)
SLOTT   EQU 0x48A0              ; shape slot -> last show stamp
SITES   EQU 0x4900              ; installer: DW addr / DB n / n original / n new ... DW 0
ATTR    EQU 0x4B00              ; sprite attribute burst, 5 bytes a sprite
SHOTPAT EQU 0x4D00              ; 4 x 128 bytes: the shot patterns (4-bit patterns 0-3)
PAL_DEF EQU 0x4F00              ; sprite palette 0, 256 entries (RRRGGGBB): Default
PAL_ENH EQU 0x5000              ;   Enhanced
ULAP    EQU 0x5100              ; ULA+ palette, 64 entries (GGGRRRBB)

        MACRO HK_IN                     ; registers kept, caller's IFF (P/V) and speed on the stack, 28 MHz, HP mapped
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x52,HP
        ENDM
        MACRO HK_OUT
        nextreg 0x52,10
        HLIB_SPEED_OUT_SP
        pop af
        HLIB_IFF_EI
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        ORG 0x386E
; ---- 0x0556 (ROM LD-BYTES, the tape loader's two calls): IX = destination, DE = length, A = flag, CF = load ----
t_feed: di
        push hl
        push bc
        push af
        HLIB_SPEED_IN_SP                ; one word: the caller's speed
        ld a,d                          ; the block by its length
        ld c,TAPE_P0
        cp 0x1B                         ; 6,912: the SCREEN$
        jr z,.k
        ld c,TAPE_P0+1
        cp 0x8B                         ; 35,764: the main block
        jr nz,.no
.k:     push de                         ; the length, for the exit
        push ix
        pop de                          ; DE = destination
        pop hl
        push hl                         ; HL = bytes left
.pg:    ld a,c
        nextreg 0x50,a                  ; the tape page at 0x0000
        ld a,h
        cp 0x20
        jr c,.last
        push hl
        push bc
        ld hl,0
        ld bc,0x2000
        ldir
        pop bc
        pop hl
        ld a,h
        sub 0x20
        ld h,a
        inc c
        or l
        jr nz,.pg
        jr .done
.last:  ld a,h
        or l
        jr z,.done
        ld b,h
        ld c,l
        ld hl,0
        ldir
.done:  nextreg 0x50,0xFF
        pop de                          ; DE = the length
        ld a,d
        cp 0x8B
        call z,install                  ; the main block: the game sites
        add ix,de                       ; what LD-BYTES leaves: IX past the data, DE 0, H 0, A 0 and CP 1's flags,
        ld de,0                         ; AF' = the flag byte and the LOAD carry (its entry EX AF,AF'; tap2sna too)
        HLIB_SPEED_OUT_SP
        pop bc
        ld c,0x01
        push bc
        pop af
        ex af,af'
        pop bc
        pop hl
        ld h,0
        ld a,(23624)                    ; the border from BORDCR, as SA/LD-RET
        and 0x38
        rrca
        rrca
        rrca
        out (0xFE),a
        push bc
        ld bc,0x0093
        push bc
        pop af
        pop bc
        ei
        ret
.no:    HLIB_SPEED_OUT_SP               ; another block (the 128K one, never asked on a locked 48K): not found
        pop af
        pop bc
        pop hl
        or a
        ei
        ret

; ---- the installer (from t_feed after the main block; interrupts off) ----------------------------------------
install:
        push de
        push ix
        nextreg 0x52,HP
        ld hl,SITES             ; first every original checked
.c:     call site
        jr z,.w
.cl:    ld a,(de)
        cp (hl)
        jr nz,.out              ; one differs: the game runs unpatched
        inc de
        inc hl
        djnz .cl
        add hl,bc               ; skip the new bytes (C = n)
        jr .c
.w:     ld hl,SITES
.w1:    call site
        jr z,.ok
        ld b,0
        add hl,bc               ; past the original bytes
        ldir                    ; the new bytes over the site
        jr .w1
.ok:    ld a,1
        ld (INSTALLED),a
        call p_setup            ; patterns, palettes
.out:   ld a,(OPT_LIVES)        ; the cheats, each over its own original byte
        or a
        jr z,.e
        ld hl,0xA24C            ; the operand of SUB 1 on the lives -> 0
        ld a,(hl)
        cp 0x01
        jr nz,.e
        ld (hl),0
.e:     ld a,(OPT_IMM)
        or a
        jr z,.d
        ld hl,0xCE07            ; JP NZ,0xCE3F in the hit test -> JP: the shell and contact tests skipped
        ld a,(hl)
        cp 0xC2
        jr nz,.d
        ld (hl),0xC3
.d:     ld a,(OPT_L2)           ; new: start at level 2 (the front view): the start values' last byte 1 -> 2
        or a
        jr z,.f
        ld hl,0xABF7
        ld a,(hl)
        cp 1
        jr nz,.f
        ld (hl),2
.f:     ld a,(INSTALLED)
        or a
        ld a,(OPT_SCEN)
        jr nz,.sc
        xor a
.sc:    nextreg 0x52,10
        or a
        call nz,panel           ; the scenery option: FLASH on the panel's cells
        pop ix
        pop de
        ret
; HL = entry -> DE = site, B = C = n, HL at the original bytes; Z = end of table
site:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld c,(hl)
        ld b,c
        inc hl
        ld a,1
        or a
        ret
; FLASH on every attribute cell outside the play area (columns 1-20 of rows 2-19): ULA+ palettes 2 / 3
panel:  ld hl,0x5800
        ld b,0
.p:     ld a,l
        and 31
        ld c,a                  ; column
        ld a,h
        sub 0x58
        ld d,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld e,a
        ld a,d
        rlca
        rlca
        rlca
        or e                    ; row = (address - 0x5800) >> 5
        cp 2
        jr c,.f
        cp 20
        jr nc,.f
        ld a,c
        or a
        jr z,.f
        cp 21
        jr c,.n
.f:     set 7,(hl)
.n:     inc hl
        ld a,h
        cp 0x5B
        jr nz,.p
        ret

; ---- 0xCA77, the masked plotter's entry (EX DE,HL / PUSH DE / LD E,(HL) displaced): DE = descriptor, HL = buffer
t_plot: HK_IN
        call p_plot
        HK_OUT
        ex de,hl
        push de
        ld e,(hl)
        jp 0xCA7A

; ---- 0xD96E in the shot plotter (LD B,A / LD A,(HL) / AND C displaced): HL = buffer, A = 0x60 / 0x06 (alignment)
t_shot: HK_IN
        call p_shot
        HK_OUT
        ld b,a
        ld a,(hl)
        and c
        jp 0xD971

; ---- 0x951D, the end of the blit (LD SP,(0x8FA4) displaced; then the blit's EI / RET) --------------------------
t_bend: ld sp,(0x8FA4)
        HK_IN
        call p_show
        HK_OUT
        ei
        ret

; ---- 0x944A, the menu's pixel copier (LD IX,0x9523 displaced) ----------------------------------------------------
t_b2:   HK_IN
        call p_show
        HK_OUT
        ld ix,0x9523
        jp 0x944E

; ---- 0xABAF, the buffer clear (LD HL,0x5E00 displaced): a new screen, every sprite hidden ----------------------
t_clr:  HK_IN
.neg:
        call p_hide
        HK_OUT
        ld hl,0x5E00
        jp 0xABB2

; ---- 0xA745, the screen wipe (LD HL,0xA9A3 displaced): every sprite hidden ------------------------------------
t_wipe: HK_IN
        call p_hide
        HK_OUT
        ld hl,0xA9A3
        jp 0xA748

; ---- 0xAA56, the level's tile colours copied to 0xF600 (LDIR / INC IX displaced) -------------------------------
t_attr: ldir
        HK_IN
        call p_attr
        HK_OUT
        inc ix
        jp 0xAA5A
rom_end:

; =================================================================================================================
; The hook page (slot 2 while a hook runs)
        ORG 0x5800
hp_code:
; descriptor DE -> A = atlas entry (selector from 0xC86F) or 255; open addressing from (lo + hi * HKEY) & 255
lookup: push bc
        push hl
        push de
        ld a,(HKEY)
        ld e,a
        mul d,e                 ; DE = hi * HKEY
        ld a,e
        pop de
        add a,e                 ; + lo
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,HASH
        add hl,bc
.pr:    ld a,(hl)
        inc hl
        ld c,(hl)
        cp e
        jr nz,.nx
        ld a,c
        cp d
        jr z,.hit
.nx:    ld a,(hl)               ; hi | lo: an empty slot ends the search
        dec hl
        or (hl)
        inc hl
        jr z,.no
        inc hl                  ; the next slot (HL at its hi byte)
        inc hl
        inc hl
        ld a,h
        cp (HASH >> 8) + 4      ; past the end: wrap
        jr nz,.pr
        ld h,HASH >> 8
        jr .pr
.hit:   inc hl
        ld a,(0xC86F)           ; the second picture when set
        or a
        jr z,.s0
        inc hl
.s0:    ld a,(hl)
        pop hl
        pop bc
        ret
.no:    pop hl
        pop bc
        ld a,255
        ret

; the plotter's entry: DE = descriptor, HL = buffer address
p_plot: call lookup
        ld b,0x77               ; LD (HL),A: the game draws it
        cp 255
        jr z,.st
        ld c,a
        ld a,(V_N)
        cp MAXFIG
        jr nc,.st               ; the list is full (never in the recordings): drawn as the original
        ld a,(0xC7BB)           ; x, 2-pixel units: X = 2 * (x & ~1) + 16
        and 0xFE
        add a,a
        add a,16
        call addfig
.neg:
        ld b,0xBE               ; CP (HL): nothing written
.st:    ld a,b
        ld (0xCAA7),a
        ld (0xCB10),a
        ld (0xCB13),a
        ld (0xCB3D),a
        ret

; the shot plotter: HL = buffer address; stack: ret, speed, IFF, IX, HL, DE, BC, AF (A = 0x60 / 0x06), then the
; game's: return 0xD94E, BC, DE, HL = the shot's record (player 0xD8D6-, enemy 0xD8F6-)
p_shot: push hl
        ld ix,2
        add ix,sp
        ld a,(ix+22+1)          ; record high byte... record address at (sp+2+22)
        ld h,a
        ld l,(ix+22)
        ld de,0xD8F6
        or a
        sbc hl,de               ; NC = enemy shell
        ld c,SHOT_E
        jr c,.p
        ld c,SHOT_E+2
.p:     ld a,(ix+15)            ; the entry A: 0x06 = the 4-pixel alignment
        cp 0x06
        jr nz,.a
        inc c
.a:     pop hl
        ld a,(0xC7BB)           ; X = 8 * column + 16 (the alignment is in the pattern)
        and 0xFC
        add a,a
        add a,16
        jp addfig

; C = entry, A = sprite X, HL = buffer address -> listed (Y from the buffer row: 0x5E00 + 46 * y + column)
addfig: ld (V_X),a
        ld a,(V_N)
        cp MAXFIG
        ret nc                  ; the list is full: not shown (never in the recording)
        push hl
        ld a,(0xC7BB)
        srl a
        srl a
        ld e,a
        ld d,0
        or a
        sbc hl,de               ; minus the column
        ld de,0x5E00
        or a
        sbc hl,de               ; = 46 * y
        ld de,46 << 6
        xor a
        ld b,7
.dv:    sla a
        or a
        sbc hl,de
        jr nc,.ge
        add hl,de
        jr .nx
.ge:    inc a
.nx:    srl d
        rr e
        djnz .dv
        add a,a
.neg:
        add a,24                ; Y = 2 * y - 8 + 32
        ld (V_Y),a
        ld a,(V_N)
        ld l,a
        inc a
        ld (V_N),a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,LIST
        add hl,de
        ld (hl),c
        inc hl
        ld a,(V_X)
        ld (hl),a
        inc hl
        ld a,(V_Y)
        ld (hl),a
        pop hl
        ret

; an empty show: every sprite hidden, the list cleared
p_hide: xor a
        ld (V_N),a
; the listed figures shown, then the list cleared
p_show: ld hl,V_NOW
        inc (hl)
        xor a
        ld (V_CNT),a
        ld de,ATTR
        ld ix,LIST
        ld a,(V_N)
        or a
        jr z,.burst
        ld b,a
.f:     push bc
        ld a,(ix+1)
        ld (V_X),a
        ld a,(ix+2)
        ld (V_Y),a
        ld a,(ix+0)
        ld (V_E),a
        call palof
        ld a,(V_E)
        cp SHOT_E
        jr c,.fig
        sub SHOT_E              ; a shot: pattern 0-3, one sprite
        ld b,a
        call spr
        jr .nf
.fig:   call slotof             ; A = shape slot (0: none free, not shown)
        or a
        jr z,.nf
        add a,a
        add a,a
        ld b,a                  ; patterns 4 x slot + 0-3: top left, top right, bottom left, bottom right
        call spr
        inc b
        ld a,(V_X)
        add a,16
        ld (V_X),a
        call spr
        inc b
        ld a,(V_X)
        sub 16
        ld (V_X),a
        ld a,(V_Y)
        add a,16
        ld (V_Y),a
        call spr
        inc b
        ld a,(V_X)
        add a,16
        ld (V_X),a
        call spr
.nf:    inc ix
        inc ix
        inc ix
        inc ix
        pop bc
        djnz .f
.burst: ld a,(V_CNT)
        ld e,a                  ; E = sprites written
        ld bc,0x303B
        xor a
        out (c),a
        ld a,e
        or a
        jr z,.nb
        ld d,a
        ld hl,ATTR
        ld c,0x57
.b:     ld b,5
        otir
        dec d
        jr nz,.b
.nb:
.neg:
        ld a,(V_SPR)            ; the sprites shown last time and not now: hidden
        sub e
        jr z,.nh
        jr c,.nh
        ld d,a
        ld c,0x57
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.h
.nh:    ld a,e
        ld (V_SPR),a
        xor a
        ld (V_N),a
        ret

; one sprite at DE: X = (V_X), Y = (V_Y), palette (V_PAL), 4-bit pattern B
spr:    ld a,(V_X)
        ld (de),a
        inc de
        ld a,(V_Y)
        ld (de),a
        inc de
        ld a,(V_PAL)
        ld (de),a
        inc de
        ld a,b
        srl a
        or 0xC0                 ; visible, the 5-byte form
        ld (de),a
        inc de
        ld a,b
        and 1
        rrca
        rrca                    ; N6
        or 0x80                 ; 4-bit pattern
        ld (de),a
        inc de
        ld a,(V_CNT)
        inc a
        ld (V_CNT),a
        ret

; (V_PAL) = the entry's palette offset
palof:  ld a,(V_E)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        push de
        ld de,ATLAS+2
        add hl,de
        pop de
        ld a,(hl)
        ld (V_PAL),a
        ret

; the shape slot of entry (V_E), loaded when not resident -> A (0 = none free)
slotof: ld a,(V_E)
        ld l,a
        ld h,ESLOT >> 8
        ld a,(hl)
        or a
        jr z,.load
.use:   ld l,a
        ld h,SLOTT >> 8
        ld a,l
        add a,SLOTT & 255
        ld l,a
        ld a,(V_NOW)
        ld (hl),a
        ld a,l
        sub SLOTT & 255
        ret
.load:  push de
        ld hl,SLOTT+1           ; the slot shown longest ago (free slots first); never one shown now or last time
        ld b,NSLOT-1
        ld c,0                  ; best age
        ld e,0                  ; best slot
.l:     push hl
        ld a,l
        sub SLOTT & 255
        ld d,a                  ; slot
        add a,SLOTE & 255
        ld l,a
        ld a,(hl)
        pop hl
        cp 255
        ld a,255
        jr z,.age
        ld a,(V_NOW)
        sub (hl)
.age:   cp c
        jr c,.nx
        jr z,.nx
        ld c,a
        ld e,d
.nx:    inc hl
        djnz .l
        ld a,c
.neg:
        cp 2                    ; a slot shown now or by the last show keeps its patterns
        jr c,.none
        ld a,e
        ld (V_SLOT),a
        add a,SLOTE & 255       ; the old entry loses its slot
        ld l,a
        ld h,SLOTE >> 8
        ld a,(hl)
        cp 255
        jr z,.fr
        push hl
        ld l,a
        ld h,ESLOT >> 8
        ld (hl),0
        pop hl
.fr:    ld a,(V_E)
        ld (hl),a
        ld l,a
        ld h,ESLOT >> 8
        ld a,(V_SLOT)
        ld (hl),a
        call upload
        pop de
        ld a,(V_SLOT)
        jr .use
.none:  pop de
        xor a
        ret

; entry (V_E) -> its four patterns into shape slot (V_SLOT): 512 bytes at 8-bit pattern 2 x slot
upload: push de
        ld a,(V_E)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,ATLAS
        add hl,de
        ld a,(hl)               ; page
        inc hl
        ld d,(hl)               ; offset high byte
        nextreg 0x50,a
        ld a,(V_SLOT)
        add a,a
        ld bc,0x303B
        out (c),a
        ld h,d
        ld l,0
        ld bc,0x005B
        otir
        otir
        nextreg 0x50,0xFF
        pop de
        ret

; the level's tile colours at 0xF600: FLASH on each with the scenery option
p_attr: ld a,(OPT_SCEN)
        or a
        ret z
        ld a,(INSTALLED)
        or a
        ret z
        ld hl,0xF600
        ld b,255
.a:     set 7,(hl)
        inc hl
        djnz .a
        ret

; after the sites are written: the shot patterns, the sprite palette (Default or Enhanced), ULA+ for the scenery
p_setup:
        ld bc,0x303B            ; shots: 4-bit patterns 0-3 (8-bit slots 0, 1)
        xor a
        out (c),a
        ld hl,SHOTPAT
        ld bc,0x005B
        otir
        otir
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,PAL_DEF
        ld a,(OPT_ENH)
        or a
        jr z,.pd
        ld hl,PAL_ENH
.pd:    ld b,0
.pl:    ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .pl
        ld a,(OPT_SCEN)
        or a
        ret z
        ld hl,ULAP              ; ULA+: 64 entries, then mode on
        ld e,0
.u:     ld bc,0xBF3B
        out (c),e
        ld b,0xFF
        ld a,(hl)
        out (c),a
        inc hl
        inc e
        ld a,e
        cp 64
        jr nz,.u
        ld bc,0xBF3B
        ld a,0x40
        out (c),a
        ld b,0xFF
        ld a,1
        out (c),a
        ret
hp_end:

; ---- start-up, called once by the stub (3.5 MHz, interrupts off) ------------------------------------------
        ORG 0xD000
setup:  nextreg 0x4B,0          ; pixel value 0 transparent
        nextreg 0x1C,2          ; sprite clip window: the play area
        nextreg 0x19,8
        nextreg 0x19,167
        nextreg 0x19,16
        nextreg 0x19,159
        ld bc,0x303B
        xor a
        out (c),a
        ld d,128
.h:     xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        dec d
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, over the ULA
        ret
setup_end:

        SAVEBIN "sts_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sts_hp.bin",0x5800,hp_end-0x5800
        SAVEBIN "sts_setup.bin",0xD000,setup_end-0xD000

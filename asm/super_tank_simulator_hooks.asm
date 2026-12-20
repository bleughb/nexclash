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

        IFDEF PAINTED
; The "Painted scenery" build (option 'painted'): the owner's painted tiles and panel on Layer 2. The game's back
; buffer is mirrored at 8 bits a pixel in a shadow (pages 60-63, 184 bytes a buffer row: buffer byte b at
; 0x8000 + 8 * (b - 0x5E00) while mapped at slots 4-7): every tile draw, scroll move, text byte and clear is queued
; by its hook and replayed at the next blit start, where the window is copied into the hidden Layer 2 buffer; the
; show that puts up the sprites flips Layer 2 in the same burst. Sprites over Layer 2 over the ULA (NR 0x15 SLU).
OPT_PAINT EQU 0x40F5
P_ON    EQU 0x40F6              ; 1: the painting came from the pack at start-up (setup); 0: none, and every painted
                                ; part of the hooks below is skipped, so the game runs as the default build
P_SPLIT EQU 0x40F8              ; the site table's first painted site (written by the build): DW 0 there if P_ON is 0
P_SP    EQU 0x5140              ; the game's SP while the private stack is in use
P_FRONT EQU 0x5142              ; the 16K bank Layer 2 shows (24 or 27)
P_FLIP  EQU 0x5143              ; the bank the next show puts up (0: none)
P_SPD   EQU 0x5144              ; the speed the blit was entered at
P_QN    EQU 0x7A42              ; page 27: queued entries (2 bytes)
Q_TILES EQU 0x7A44              ; page 27: tiles queued since the last blit (their time goes to the debt there)
P_TBASE EQU 0x7A48              ; page 27: the level's tile base and level, read for a replay
P_LEVEL EQU 0x7A4A
P_HN    EQU 0x5147              ; holes listed
P_PG    EQU 0x5148              ; a page being written
P_TMP   EQU 0x514A              ; 8 bytes
P_HOLES EQU 0x5160              ; 8 x 4: buffer address, rows, bytes (a figure drawn in the buffer: see-through)
HLIB_V_PACE EQU 0x5180          ; 26 bytes (hlib_pace)
P_STRIP EQU 0x7A00              ; page 27, 2 x 32: the character each cell of the score strip shows (255 unknown)
C_CH    EQU 0x7A40              ; page 27: the character t_chr checks
P_RLDS  EQU 0x5240              ; 128 x 8: the band shift's end groups
L2A     EQU 24                  ; Layer 2 buffers: banks 24-26 and 27-29
L2B     EQU 27
SHPG    EQU 60                  ; the shadow: pages 60-63
TPG0    EQU 64                  ; painted tiles: section s at page 64 + s, slot k at k * 64
FONTPG  EQU 71                  ; the painted font: (code - 0x20) * 64
PACK_PAGE EQU 72                ; the picture pack's reader: bank 36's lower page, at slot 7 while setup runs it
PK_BUF  EQU 74                  ; its buffer: pages 74-81
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
        ENDIF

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
        IFDEF PAINTED
        ld a,(P_ON)
        or a
        jr z,.out               ; no painting: Layer 2 stays off
        nextreg 0x53,27
        call x_l2on             ; Layer 2: palette, panel shown, shadow cleared
        nextreg 0x53,11
        ENDIF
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
        IFDEF PAINTED
        call h_dplot              ; with the painting: its time to the debt (every register kept)
        ENDIF
        call p_plot
        HK_OUT
        ex de,hl
        push de
        ld e,(hl)
        jp 0xCA7A

; ---- 0xD96E in the shot plotter (LD B,A / LD A,(HL) / AND C displaced): HL = buffer, A = 0x60 / 0x06 (alignment)
t_shot: HK_IN
        IFDEF PAINTED
        call h_dshot              ; with the painting: its time to the debt (every register kept)
        ENDIF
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
        IFDEF PAINTED
        ld a,(P_ON)
        or a
        jr z,.off               ; no painting: the caller's speed back, as the default build
        nextreg 0x53,27
        call e_bend             ; the blit's window: wait out the original's time; A = the speed it was entered at
        nextreg 0x53,11
        ld hl,1
        add hl,sp
        ld (hl),a               ; HK_OUT gives that speed back, not the blit's 28 MHz
.off:
        ENDIF
        HK_OUT
        ei
        ret

; ---- 0x944A, the menu's pixel copier (LD IX,0x9523 displaced) ----------------------------------------------------
t_b2:   HK_IN
        IFDEF PAINTED
        ld a,(P_ON)
        or a
        jr z,.off
        nextreg 0x53,27
        call e_b2               ; the queue replayed, the window into the hidden Layer 2 buffer
        nextreg 0x53,11
.off:
        ENDIF
        call p_show
        HK_OUT
        ld ix,0x9523
        jp 0x944E

; ---- 0xABAF, the buffer clear (LD HL,0x5E00 displaced): a new screen, every sprite hidden ----------------------
t_clr:  HK_IN
.neg:
        call p_hide
        IFDEF PAINTED
        ld a,(P_ON)
        or a
        jr z,.off
        nextreg 0x53,27
        call e_clr              ; the shadow cleared too (queued)
        nextreg 0x53,11
.off:
        ENDIF
        HK_OUT
        ld hl,0x5E00
        jp 0xABB2

; ---- 0xA745, the screen wipe (LD HL,0xA9A3 displaced): every sprite hidden ------------------------------------
t_wipe: HK_IN
        call p_hide
        IFDEF PAINTED
        ld a,(P_ON)
        or a
        jr z,.off
        nextreg 0x53,27
        call flush              ; the shadow brought up to date: the wipe's copies follow it
        nextreg 0x53,11
.off:
        ENDIF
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

        IFDEF PAINTED
; ---- the painted build's hooks: CALL gate / DW target, then the displaced instructions and the way back ----------
t_tile: push af                 ; 0x9AB0, a scenery tile drawn (HL = its pixels, DE = the buffer): queued at the
        nextreg 0x53,27         ; caller's speed with only page 27 mapped (slot 3, never read by the game's interrupt
        call q_tile             ; handler): interrupts stay as they are (the most frequent hook)
        nextreg 0x53,11
        jr nc,.q
        call gate               ; the queue full: replayed first, then the tile queued
        dw d_tilef
.q:     pop af
        ldi
        ex de,hl
        jp 0x9AB3
t_vsh:  call gate               ; 0xCCFF, the overhead view moved down 4 rows
        dw d_vsh
        ld hl,0x6CBB
        jp 0xCD02
t_shr:  call gate               ; 0xCC8D, moved right a byte
        dw d_shr
        ld hl,0x6D1A
        jp 0xCC90
t_shl:  call gate               ; 0xCBEF, moved left a byte
        dw d_shl
        ld hl,0x5F70
        jp 0xCBF2
t_rld:  call gate               ; 0xCBFA, the front view's bands moved left 4 pixels
        dw d_rld
        ld d,h
        ld e,l
        dec de
        jp 0xCBFD
t_txt:  push af                 ; 0xA419, the text printer's byte (HL = where): the buffer printer's only
        ld a,(0x9C51)
        dec a
        jr nz,.s
        pop af
        call gate
        dw d_txt
        push af
.s:     pop af
        ld c,a
        ld a,(0x9C4B)
        jp 0xA41D
t_chr:  push af                 ; 0xA3B5, a character printed (A = code, HL = where)
        nextreg 0x53,27
        call c_chr              ; Z: the score strip shows it already (only slot 3 mapped: interrupts may stay on,
        nextreg 0x53,11         ; the game's handler never reads 0x6000-0x7FFF)
        jr z,.s
        pop af
        call gate
        dw d_chr
        push af
.s:     pop af
        push de
        push hl
        ld (0x9C46),hl
        jp 0xA3BA
t_bst:  di                      ; 0x946E, the blit's start: the window prepared, the blit run at 28 MHz
        call gate
        dw e_bst
        nextreg 0x07,3
        ld (0x8FA4),sp
        jp 0x9473
t_wcopy: call gate              ; 0xA8D9, a wipe's 8 rows (HL = buffer, DE = screen, BC = bytes a row)
        dw d_wcopy
        push ix
        ld ix,0xA902
        jp 0xA8DF

; every register kept, interrupts off, 28 MHz, the hook page at slot 2 and page 27 at slot 3; IX = the frame:
; +1 the caller's speed, +4 BC, +6 DE, +8 HL, +13 A. 28 MHz as early and the caller's speed as late as it can be
; (the 3.5 MHz parts are the hooks' main cost: card patch.restore-speed)
gate:   push af
        HLIB_IFF_DI
        push af                 ; IFF
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        nextreg 0x07,3
        and 3
        ld c,a                  ; C = the caller's speed (B any)
        ex (sp),hl              ; HL = BC, the caller's HL on the stack
        push de
        push hl                 ; the caller's BC
        push ix
        push bc                 ; the speed (C)
        ld ix,0
        add ix,sp               ; +0 speed (C), +2 IX, +4 BC, +6 DE, +8 HL, +10 IFF, +12 AF, +14 return
        ld l,(ix+14)
        ld h,(ix+15)            ; HL = the DW after the CALL
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (ix+14),l
        ld (ix+15),h            ; back past it
        nextreg 0x52,HP
        nextreg 0x53,27
        ex de,hl
        call .jp
        nextreg 0x53,11
        nextreg 0x52,10
        pop bc                  ; C = the speed
        pop ix
        ld a,c
        pop bc
        pop de
        pop hl
        nextreg 0x07,a
        pop af
        HLIB_IFF_EI
        pop af
        ret
.jp:    jp (hl)
        ENDIF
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
        IFDEF PAINTED
        cp 0x77
        jr nz,.nhole
        ld a,(P_ON)
        or a
        call nz,p_hole          ; drawn in the buffer: Layer 2 lets the ULA show it (painted)
.nhole: ld a,b
        ENDIF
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
        IFDEF PAINTED
        ld a,(P_FLIP)           ; Layer 2's new picture with the sprites
        or a
        ret z
        nextreg 0x12,a
        ld (P_FRONT),a
        xor a
        ld (P_FLIP),a
        ENDIF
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

        IFDEF PAINTED
; t_plot's and t_shot's painted part, only with the painting (P_ON): the hook's time to the debt (page 27 at slot 3).
; Every register kept.
h_dplot: push af
        ld a,(P_ON)
        or a
        jr z,h_x
        nextreg 0x53,27
        call d_plot
        jr h_d11
h_dshot: push af
        ld a,(P_ON)
        or a
        jr z,h_x
        nextreg 0x53,27
        call d_shot
h_d11:  nextreg 0x53,11
h_x:    pop af
        ret

; a figure the masked plotter draws in the buffer (HL): its rows (A), bytes (B, one more when C bit 0 shifts it)
; listed, so the window is see-through there and the ULA shows it. Keeps every register.
p_hole: push af
        push bc
        push de
        push hl
        push ix
        ld ix,0
        add ix,sp               ; +10 ret p_plot, +12 ret t_plot, +14 speed, +16 IFF, +18 IX, +20 HL, +22 DE,
        ld a,(P_HN)             ; +24 BC, +26 AF (the plotter's entry registers)
        cp 8
        jr nc,.x
        ld e,a
        inc a
        ld (P_HN),a
        ld a,e
        add a,a
        add a,a
        add a,P_HOLES & 255
        ld e,a
        ld d,P_HOLES >> 8
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld a,(ix+27)            ; rows
        ld (de),a
        inc de
        ld a,(ix+24)            ; C bit 0: shifted 4 pixels, one byte more
        and 1
        add a,(ix+25)           ; B: bytes
        ld (de),a
.x:     pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDIF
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
        IFDEF PAINTED
        call s_pack
        ENDIF
        ret
        IFDEF PAINTED
; ---- Painted scenery: the painting from the picture pack beside the patch (lib/nxb_reader.asm, docs/formats/NXB.md),
; once, here; then P_ON 1, or P_ON 0 and the site table cut before the painted sites (the game as the default build)
s_pack: ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        push af                 ; slot 7 as the stub found it (the stub's stack is at slot 6)
        nextreg 0x57,PACK_PAGE
        call nxb_run            ; the tiles, the panel and the font into their pages, the tables into page 27
        ld a,(pk_ok)
        ld e,a
        nextreg 0x57,HP         ; the hook page at slot 7 (+0xA000)
        ld a,e
        ld (P_ON+0xA000),a
        or a
        jr nz,.on
        ld hl,(P_SPLIT+0xA000)
        ld a,h
        or l
        jr z,.on
        ld a,h
        add a,0xA0
        ld h,a
        xor a
        ld (hl),a               ; DW 0 over the first painted site: the installer stops there
        inc hl
        ld (hl),a
.on:    pop af
        nextreg 0x57,a
        ret
        ENDIF
setup_end:

        IFDEF PAINTED
; =================================================================================================================
; The picture pack's reader: bank 36's lower page (PACK_PAGE), at slot 7 while s_pack runs it. The painting is not
; in the .nex: it is the one entry (kind 0, number 1) of the .nxb beside the patch, whose path the loader writes into
; nxb_path (INF1 nxb=... 36:1024). The entry (codec nxc.super-tank-simulator-scenery-zx0@1):
;   +0     n, the pages it fills (1 to 32)
;   +1     1,936 bytes: page 27's 0x7200-0x798F (TIDX, LVSEC, L2PAL)
;   +1937  n x 5: the page (48-59 the Layer 2 buffers, 64-71 the tiles and the font), its ZX0 stream's offset in the
;          entry and its length (2 bytes each, least significant first)
;   then the streams (a stream may serve more than one page: the two Layer 2 buffers share theirs)
        ORG 0xE000
pk_page:
NXB_MAXE  EQU 8
NXB_BUF   EQU PK_BUF
NXB_STACK EQU 0x0000
        INCLUDE "lib/nxb_reader.asm"
PK_TABLES EQU 0x7200
PK_TABLEN EQU 0x7990-0x7200
PK_DIR  EQU 1+PK_TABLEN
PK_LEAST EQU PK_DIR+5
pk_ok:  db 0
pk_n:   db 0
pk_s0:  dw 0                    ; the streams' least offset: past the list
pk_dir: ds 5*32

nxb_job:
        xor a
        ld (pk_ok),a
        ld bc,1
        ld hl,0
        call nxb_find           ; kind 0 (a place), number 1: the painting
        ret c
        ld de,PK_LEAST
        call nxb_load
        ret c
        call pk_check
        jp c,nxb_fail           ; a list the codec refuses: the entry failed, the game as the default build
        call pk_show
        ld a,1
        ld (pk_ok),a
        ret

; the entry's list against its length -> carry: refused. The list copied to pk_dir.
pk_check:
        nextreg 0x55,PK_BUF
        nextreg 0x56,PK_BUF+1   ; the entry's first 16K at 0xA000
        ld a,(0xA000)
        or a
        scf
        ret z
        cp 33
        ccf
        ret c
        ld (pk_n),a
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de               ; 5n
        push hl
        ld de,PK_DIR
        add hl,de
        ld (pk_s0),hl           ; the streams start past the list
        ex de,hl
        ld hl,(nxb_ent+8)
        or a
        sbc hl,de
        pop bc
        ret c                   ; the list past the entry's end
        ld hl,0xA000+PK_DIR
        ld de,pk_dir
        ldir
        ld ix,pk_dir
        ld a,(pk_n)
        ld b,a
.e:     ld a,(ix+0)             ; the page
        cp 48
        ret c
        cp 60
        jr c,.pg
        cp 64
        ret c
        cp 72
        ccf
        ret c
.pg:    ld l,(ix+1)
        ld h,(ix+2)             ; HL = the stream's offset
        ld de,(pk_s0)
        or a
        sbc hl,de
        ret c                   ; inside the list
        add hl,de
        ld e,(ix+3)
        ld d,(ix+4)             ; DE = its length
        ld a,d
        or e
        scf
        ret z
        push hl
        add hl,de
        jr c,.past              ; past 64K
        ex de,hl
        ld hl,(nxb_ent+8)
        or a
        sbc hl,de
        jr c,.past              ; past the entry's end
        pop hl
        ld a,h
        and 0x1F
        ld h,a
        ld e,(ix+3)
        ld d,(ix+4)
        add hl,de               ; its offset in its first page + its length
        ld de,0x4001
        or a
        sbc hl,de
        ccf
        ret c                   ; past the page after its first: more than slots 5 and 6 hold
        ld de,5
        add ix,de
        djnz .e
        or a
        ret
.past:  pop hl
        scf
        ret

; the tables into page 27, every stream into its page (slot 4; the stream at slots 5 and 6)
pk_show:
        nextreg 0x54,27
        nextreg 0x55,PK_BUF
        ld hl,0xA001
        ld de,0x8000+PK_TABLES-0x6000
        ld bc,PK_TABLEN
        ldir
        ld ix,pk_dir
        ld a,(pk_n)
        ld b,a
.s:     push bc
        ld a,(ix+0)
        nextreg 0x54,a
        ld l,(ix+1)
        ld h,(ix+2)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,PK_BUF
        nextreg 0x55,a
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000
        call dzx0
        ld de,5
        add ix,de
        pop bc
        djnz .s
        ret

        INCLUDE "lib/dzx0.inc"
pk_end:
        ASSERT pk_end <= 0xFF00
        ELSE
        ORG 0xE000              ; the default build reads no pack (asm2profile wants every SAVEBIN's file)
pk_page:
        db 0
pk_end:
        ENDIF

; =================================================================================================================
; Page 27 (slot 3 while a painted hook runs): the painted build's code, its queue and the build's tables
        ORG 0x6000
p27:
        IFDEF PAINTED
QUEUE   EQU 0x6E00              ; 256 x 4: op, slot, buffer offset (2)
TIDX    EQU 0x7200              ; 7 x 256: the section's tile -> its slot + 1 (0: not painted)
LVSEC   EQU 0x7900              ; level 0-15 -> section (255 none)
L2PAL   EQU 0x7910              ; 64 x 2: the Layer 2 palette (entry 0: 0xE3, see-through)
GLYPH   EQU 0x79A0              ; 64
ZERO    EQU 0x79E0              ; a zero byte, the fills' source
PSTK    EQU 0x8000              ; the private stack (from 0x7FFF down)
SHB     EQU 0x8000              ; the shadow at slots 4-7
BLIT16  EQU 4880                ; the original blit's time, 1/16 lines: 68,400 T contended (OverSpec profile)

; ---- the hooks outside the blit's window: their time goes to the debt, which the window repays (card
; patch.pace-limiter). Each hook's time is near constant, so a constant a call (1/16 lines, OverSpec's 48K timing,
; games/super_tank_simulator.md "Pace"): reading the line twice a call would cost a quarter of the hook.
TILE16  EQU 22                  ; t_tile, queued at the caller's speed (counted, added at the next blit)
CHR16   EQU 26                  ; t_chr, the strip already showing the character
GLYPH16 EQU 30                  ; + a glyph drawn into both Layer 2 buffers
SHIFT16 EQU 23                  ; t_vsh, t_shr, t_shl, t_rld, t_txt: one entry queued
PLOT16  EQU 21                  ; t_plot (HK_IN / HK_OUT, the lookup, the list)
SHOT16  EQU 18                  ; t_shot
d_tilef: call flush
        ld l,(ix+8)
        ld h,(ix+9)
        ld e,(ix+6)
        ld d,(ix+7)
        jp q_tile
d_vsh:  call e_vsh
        jr d_q
d_shr:  call e_shr
        jr d_q
d_shl:  call e_shl
        jr d_q
d_rld:  call e_rld
        jr d_q
d_txt:  call e_txt
d_q:    ld hl,SHIFT16
        jp hlib_debt_add
d_chr:  call e_chr
        ld hl,CHR16
        jp hlib_debt_add
d_wcopy: jp e_wcopy             ; a wipe's rows: the transition's own time, not the game's pace
d_plot: push af
        push hl
        ld hl,PLOT16
        jr d_hk
d_shot: push af
        push hl
        ld hl,SHOT16
d_hk:   push bc
        push de
        call hlib_debt_add
        pop de
        pop bc
        pop hl
        pop af
        ret

; ---- a tile queued as it is drawn: HL = its pixels (byte 1 of the entry: 0x80 on, never an op's 0), DE = the
; buffer address; HL, DE kept; CF: the queue is full (256), nothing queued
q_tile: ld bc,(P_QN)             ; BC is free here: 0x9AB0's LDI and LD BC,0x16 leave no trace of it
        ld a,b
        or a
        jr nz,.full
        inc bc
        ld (P_QN),bc
        ld a,c
        dec a                   ; the entry's number, 0-255
        rlca
        rlca
        ld c,a
        and 3
        add a,QUEUE >> 8
        ld b,a
        ld a,c
        and 0xFC
        ld c,a                  ; BC = QUEUE + 4 x number
        ld a,l
        ld (bc),a
        inc c
        ld a,h
        ld (bc),a
        inc c
        ld a,e
        ld (bc),a
        inc c
        ld a,d
        ld (bc),a
        ld a,(Q_TILES)
        inc a
        ld (Q_TILES),a
        or a
        ret
.full:  scf
        ret

; ---- queued: A = op (1 down 4 rows, 2 right a byte, 3 left a byte, 4 bands left 4 pixels, 5 text byte, 6 clear),
; C = 0, HL = the buffer address; a full queue (256) replayed first
qadd:   push af
        push hl
        ld hl,(P_QN)
        ld a,h
        or a
        call nz,flushr
        pop hl
        ld de,0x5E00
        or a
        sbc hl,de
        ex de,hl
        ld hl,(P_QN)
        add hl,hl
        add hl,hl
        ld a,h
        add a,QUEUE >> 8
        ld h,a
        pop af
        ld (hl),a
        inc hl
        ld (hl),c
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,(P_QN)
        inc hl
        ld (P_QN),hl
        ret
flushr: push af
        push bc
        push de
        push hl
        call flush
        pop hl
        pop de
        pop bc
        pop af
        ret
; ---- the queue replayed onto the shadow (from any hook, on the game's stack)
flush:  ld hl,(P_QN)
        ld a,h
        or l
        ret z
        push ix
        ld (P_SP),sp
        ld sp,PSTK
        call shadow_in
        call apply
        call shadow_out
        ld sp,(P_SP)
        pop ix
        ret

shadow_in:                      ; the tile base and level for the tiles in the queue, then the shadow (registers kept)
        push hl
        push af
        ld hl,(0x894C)
        ld (P_TBASE),hl
        ld a,(0x8FB5)
        ld (P_LEVEL),a
        pop af
        pop hl
        nextreg 0x54,SHPG
        nextreg 0x55,SHPG+1
        nextreg 0x56,SHPG+2
        nextreg 0x57,SHPG+3
        ret
shadow_out:
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
        nextreg 0x50,0xFF
        ret

e_vsh:  ld a,1
        jr qop
e_shr:  ld a,2
        jr qop
e_shl:  ld a,3
        jr qop
e_rld:  ld a,4
        jr qop
e_clr:  ld a,6
qop:    ld c,0
        ld hl,0x5E00
        jp qadd

e_txt:  ld a,(0x9C51)
        dec a
        ret nz                  ; the screen printer: t_chr
        ld l,(ix+8)
        ld h,(ix+9)
        ld de,0x5E00
        or a
        sbc hl,de
        ret c
        ld de,0x1000            ; rows from 178 are never shown or moved into view
        sbc hl,de
        ret nc
        ld l,(ix+8)
        ld h,(ix+9)
        ld a,5
        ld c,0
        jp qadd

; ---- the queue onto the shadow (shadow mapped, private stack)
apply:  ld hl,(P_QN)
        ld a,h
        or l
        ret z
        ld ix,QUEUE
.e:     push hl
        ld a,(ix+1)
        or a
        jp nz,.tile             ; a tile as drawn (its pixels' high byte), else an op
        ld a,(ix+0)
        dec a
        jr z,.vsh
        dec a
        jr z,.shr
        dec a
        jr z,.shl
        dec a
        jp z,.rld
        dec a
        jr z,.txt
        dec a
        jr z,.clr
        jr .next
.tt:    ld l,(ix+2)             ; a tile with no painting: see-through
        ld h,(ix+3)
        call .sb
        jr nc,.next
        ld a,8
.tz:    ld b,8
.tz1:   ld (hl),0
        inc hl
        djnz .tz1
        ld bc,176
        add hl,bc
        dec a
        jr nz,.tz
        jr .next
.vsh:   ld hl,dma_vsh
        jr .dma
.shr:   ld hl,dma_shr
        jr .dma
.shl:   ld hl,dma_shl
        jr .dma
.clr:   ld hl,dma_clr
.dma:   ld bc,15 * 256 + 0x6B
        otir
        jr .next
.txt:   call .sa
        jr nc,.next
        ld b,8
.t1:    ld (hl),0
        inc hl
        djnz .t1
.next:  ld de,4
        add ix,de
        pop hl
        dec hl
        ld a,h
        or l
        jr nz,.e
        ld (P_QN),hl
        ret
.tile:  ld l,(ix+0)
        ld h,a
        ld de,(P_TBASE)
        or a
        sbc hl,de
        jr c,.tt
        ld a,h
        cp 8
        jr nc,.tt
        ld a,l
        and 7
        jr nz,.tt
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l                    ; L = the tile
        ld a,(P_LEVEL)
        and 15
        add a,LVSEC & 255
        ld e,a
        ld d,LVSEC >> 8
        ld a,(de)
        cp 7
        jp nc,.tt
        ld c,a
        add a,TIDX >> 8
        ld h,a
        ld a,(hl)               ; its slot + 1
        or a
        jp z,.tt
        dec a
        ld b,a
        ld a,c
        add a,TPG0
        nextreg 0x50,a          ; the section's page at slot 0
        ld l,(ix+2)
        ld h,(ix+3)
        call .sb
        jr nc,.next
        ex de,hl                ; DE = the shadow
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; HL = slot * 64
        ld a,8
.tr:    ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ex de,hl
        ld bc,176
        add hl,bc
        ex de,hl
        dec a
        jr nz,.tr
        jp .next
; the bands: 128 rows of 23 bytes from 0x6252, each 46 groups of 4 pixels: groups 1-44 move left one, group 0 goes
; to 44, group 45 stays (the RLD loop's own order)
.rld:   ld hl,SHB + (0x6252 - 0x5E00) * 8
        ld de,P_RLDS
        ld a,128
.sv:    push hl
        ldi
        ldi
        ldi
        ldi
        ld bc,176
        add hl,bc
        ldi
        ldi
        ldi
        ldi
        pop hl
        ld bc,184
        add hl,bc
        dec a
        jr nz,.sv
        ld hl,dma_rld
        ld bc,15 * 256 + 0x6B
        otir
        ld hl,P_RLDS
        ld de,SHB + (0x6252 - 0x5E00) * 8 + 176
        ld a,128
.rs:    ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ex de,hl
        ld bc,176
        add hl,bc
        ex de,hl
        dec a
        jr nz,.rs
        jp .next
; HL = the shadow address of the entry's buffer offset (.sb: of the buffer address HL); NC past the rows kept
.sb:    ld de,0x5E00
        or a
        sbc hl,de
        ld a,h
        jr .sc
.sa:    ld l,(ix+2)
        ld a,(ix+3)
.sc:    cp 0x10
        ret nc
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        set 7,h
        scf
        ret

        MACRO DMA_MOVE src, dst, len, wr1, wr2
        db 0x83,0xC3,0x7D
        dw src, len
        db wr1, wr2, 0xAD
        dw dst
        db 0x82,0xCF,0x87
        ENDM
dma_vsh: DMA_MOVE SHB + (0x6CBB - 0x5E00) * 8 + 7, SHB + (0x6D17 - 0x5E00) * 8 + 7, 3404 * 8, 0x04, 0x00
dma_shr: DMA_MOVE SHB + (0x6D1A - 0x5E00) * 8 + 7, SHB + (0x6D1B - 0x5E00) * 8 + 7, 3496 * 8, 0x04, 0x00
dma_shl: DMA_MOVE SHB + (0x5F70 - 0x5E00) * 8, SHB + (0x5F6F - 0x5E00) * 8, 3496 * 8, 0x14, 0x10
dma_clr: DMA_MOVE ZERO, SHB, 0x8000, 0x24, 0x10
dma_rld: DMA_MOVE SHB + (0x6252 - 0x5E00) * 8 + 4, SHB + (0x6252 - 0x5E00) * 8, 128 * 184 - 4, 0x14, 0x10
dma_row: db 0x83,0xC3,0x7D      ; then per row: A, B, load, enable
        dw 0, 160
        db 0x14,0x10,0xAD
        dw 0
        db 0x82
dma_see: db 0x83,0xC3,0x7D      ; then per row: B, load, enable
        dw ZERO, 160
        db 0x24,0x10,0xAD
        dw 0
        db 0x82

; ---- 0x946E, the blit's start: the pace window opened (the blit's DI time, card patch.pace-limiter), the queue
; replayed, the window (or, in the front view's hit flash, see-through: the original's colours) and the holes
; into the hidden Layer 2 buffer; the show at the blit's end puts it up
e_bst:  ld a,(ix+0)
        ld (P_SPD),a
        ld a,(Q_TILES)          ; the tiles queued since the last blit: their time to the debt
        ld e,a
        ld d,TILE16
        mul d,e
        ex de,hl
        call hlib_debt_add
        xor a
        ld (Q_TILES),a
        call hlib_pace_open
        ld a,(0xD617)
        ld (P_TMP),a
        jr e_win
e_b2:   xor a
        ld (P_TMP),a
e_win:  push ix
        ld (P_SP),sp
        ld sp,PSTK
        call shadow_in
        call apply
        ld a,(P_FRONT)
        xor L2A ^ L2B
        ld (P_FLIP),a
        add a,a
        ld (P_PG),a
        nextreg 0x50,a
        ld a,(P_TMP)
        or a
        jr nz,.see
        ld hl,dma_row
        ld bc,13 * 256 + 0x6B
        otir
        ld hl,SHB + 24 * 184 + 24
        ld de,16 * 256 + 8
        ld b,144
.r:     ld c,0x6B
        ld a,0x1D
        out (c),a
        out (c),l
        out (c),h
        call .b
        push bc
        ld bc,184
        add hl,bc
        pop bc
        djnz .r
        jr .h
.see:   ld hl,dma_see
        ld bc,13 * 256 + 0x6B
        otir
        ld de,16 * 256 + 8
        ld b,144
.s:     ld c,0x6B
        call .b
        djnz .s
.h:     call holes
        call shadow_out
        ld sp,(P_SP)
        pop ix
        ret
.b:     ld a,0xAD               ; B = DE, load, enable; the next row (the next page after 32)
        out (c),a
        out (c),e
        out (c),d
        ld a,0xCF
        out (c),a
        ld a,0x87
        out (c),a
        inc d
        ld a,d
        cp 0x20
        ret nz
        ld d,0
        ld a,(P_PG)
        inc a
        ld (P_PG),a
        nextreg 0x50,a
        ret

; the holes (figures the plotter drew in the buffer) see-through in the hidden buffer; the list emptied
holes:  ld a,(P_HN)
        or a
        ret z
        ld b,a
        ld ix,P_HOLES
.h:     push bc
        ld l,(ix+0)
        ld h,(ix+1)
        ld de,0x5E00
        or a
        sbc hl,de
        ld de,23
        ld c,0
.dv:    or a
        sbc hl,de
        jr c,.dd
        inc c
        jr .dv
.dd:    add hl,de               ; L = column, C = buffer row
        ld a,l
        sub 2
        ld e,a                  ; first cell (window cells 1-20)
        add a,(ix+3)
        cp 21
        jr c,.c1
        ld a,21
.c1:    ld d,a                  ; end cell
        ld a,e
        bit 7,a
        jr nz,.c0
        or a
        jr nz,.c2
.c0:    ld e,1
.c2:    ld a,e
        cp d
        jr nc,.nx               ; nothing in the window
        ld a,c
        sub 8                   ; the screen row
        ld c,a
        ld b,(ix+2)
.row:   ld a,c
        cp 16
        jr c,.rn
        cp 160
        jr nc,.rn
        push bc
        push de
        rlca
        rlca
        rlca
        and 7                   ; the row's page
        ld b,a
        ld a,(P_FLIP)
        add a,a
        add a,b
        nextreg 0x50,a
        ld a,c
        and 31
        ld h,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,d
        sub e
        add a,a
        add a,a
        add a,a
        ld b,a
.z:     ld (hl),0
        inc hl
        djnz .z
        pop de
        pop bc
.rn:    inc c
        djnz .row
.nx:    pop bc
        ld de,4
        add ix,de
        djnz .h
        xor a
        ld (P_HN),a
        ret

; ---- 0x951D (t_bend, after the show): the original blit's time waited out; A = the speed it was entered at
e_bend: ld hl,BLIT16
        ld a,(P_SPD)
        call hlib_pace_wait
        ld a,(P_SPD)
        ret

; ---- 0xA8D9, a wipe's 8 rows: the same bytes from the shadow to the shown Layer 2 buffer
e_wcopy: ld l,(ix+8)
        ld h,(ix+9)
        ld de,0x5E00
        or a
        sbc hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        set 7,h
        ld (P_TMP),hl           ; the shadow
        ld l,(ix+4)
        ld h,(ix+5)
        add hl,hl
        add hl,hl
        add hl,hl
        ld (dma_w+5),hl         ; bytes a row x 8
        ld e,(ix+6)
        ld d,(ix+7)             ; the screen: y = ((D & 0x18) << 3) | ((E & 0xE0) >> 2) | (D & 7), x = 8 * (E & 31)
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or b
        ld b,a                  ; the character row's first line
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,(P_FRONT)
        add a,a
        add a,c
        ld (P_PG),a
        ld a,b
        and 31
        ld h,a
        ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,d
        and 7
        add a,h
        ld h,a                  ; HL = the row in its page
        push ix
        ld (P_SP),sp
        ld sp,PSTK
        call shadow_in
        ld a,(P_PG)
        nextreg 0x50,a
        ex de,hl
        ld hl,(P_TMP)
        ld b,8
.r:     ld (dma_w+3),hl
        ld (dma_w+10),de
        push bc
        push hl
        ld hl,dma_w
        ld bc,15 * 256 + 0x6B
        otir
        pop hl
        ld bc,184
        add hl,bc
        pop bc
        inc d
        djnz .r
        call shadow_out
        ld sp,(P_SP)
        pop ix
        ret
dma_w:  DMA_MOVE 0, 0, 0, 0x14, 0x10

; ---- t_chr's first look, at the caller's speed: A = the character, HL = where -> Z when the strip shows it already
; (as e_chr would skip it); every register but AF kept
c_chr:  ld (C_CH),a
        ld a,(0x9C51)
        or a
        jr nz,.no
        ld a,(0x9C4A)
        dec a
        jr nz,.no
        ld a,(0x9C4B)
        or a
        jr nz,.no
        ld a,(0x9C50)
        or a
        jr nz,.no
        ld a,h
        cp 0x50
        jr nz,.no
        ld a,l
        sub 0xA0                ; rows 21 and 22 at their first line: 0x50A0-0x50DF
        cp 0x40
        jr nc,.no
        push hl
        ld l,a
        ld h,P_STRIP >> 8
        ld a,(C_CH)
        cp (hl)
        pop hl
        ret
.no:    or 1
        ret

; ---- 0xA3B5 with the screen printer (0x9C51 = 0): the score strip's characters in the painted font, into both
; Layer 2 buffers (a character already shown is not drawn again); anything else see-through
e_chr:  ld a,(0x9C51)
        or a
        ret nz
        ld l,(ix+8)
        ld h,(ix+9)
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld b,a
        ld a,h
        and 0x18
        or b
        ld b,a                  ; B = the character row
        ld a,l
        and 31
        ld e,a                  ; E = the column
        ld a,(0x9C4A)
        dec a
        jp nz,.see
        ld a,(0x9C4B)
        or a
        jp nz,.see
        ld a,(0x9C50)
        ld c,a
        ld a,h
        and 7
        or c
        jp nz,.see
        ld a,b
        sub 21
        cp 2
        jp nc,.see
        rrca
        rrca
        rrca
        add a,e
        ld l,a
        ld h,P_STRIP >> 8
        ld a,e
        dec a
        cp 20
        jp nc,.see
        ld a,(ix+13)
        cp (hl)
        ret z
        ld (hl),a
        push af
        push bc
        push de
        ld hl,GLYPH16
        call hlib_debt_add
        pop de
        pop bc
        pop af
        sub 0x20
        jp c,.see
        cp 0x60
        jp nc,.see
        ld l,a                  ; the glyph to GLYPH
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        nextreg 0x50,FONTPG
        push de
        ld de,GLYPH
        ld bc,64
        ldir
        pop de
        ld c,2 * L2A + 5
        call .put
        ld c,2 * L2B + 5
        call .put
        nextreg 0x50,0xFF
        ret
.put:   ld a,c                  ; rows 168-175 or 176-183: page 5's lines 8-15 or 16-23
        nextreg 0x50,a
        ld a,(ix+8)
        rlca
        rlca
        rlca
        and 7                   ; 5 (row 21) or 6 (row 22)
        sub 4
        add a,a
        add a,a
        add a,a                 ; 8 or 16
        ld h,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld l,a
        push de
        ex de,hl
        ld hl,GLYPH
        ld a,8
.p:     ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ex de,hl
        ld bc,248
        add hl,bc
        ex de,hl
        dec a
        jr nz,.p
        pop de
        ret
.see:   ld a,(0x9C4A)           ; see-through: the cells the character can reach, both buffers
        inc a
        ld c,a
.sc:    ld a,b
        cp 24
        jr nc,.sd
        push bc
        ld c,2 * L2A
        call .sz
        ld c,2 * L2B
        call .sz
        pop bc
        ld a,b
        sub 21
        cp 2
        jr nc,.sn
        rrca
        rrca
        rrca
        add a,e
        ld l,a
        ld h,P_STRIP >> 8
        ld (hl),255
.sn:    inc b
        dec c
        jr nz,.sc
.sd:    nextreg 0x50,0xFF
        ret
.sz:    ld a,b                  ; cell (B, E) of the buffer at page C on: 8 lines of 8 see-through pixels
        rrca
        rrca
        and 7
        add a,c
        nextreg 0x50,a
        ld a,b
        and 3
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,8
.z:     push hl
        ld (hl),0
        ld d,h
        ld e,l
        inc de
        push bc
        ld bc,7
        ldir
        pop bc
        pop hl
        inc h
        dec a
        jr nz,.z
        ld e,l                  ; E back (the column, from L / 8)
        srl e
        srl e
        srl e
        ret

; ---- the installer, after the sites: the Layer 2 palette, the shadow cleared, Layer 2 on showing the panel
x_l2on: push hl
        push de
        push bc
        nextreg 0x43,0x10       ; Layer 2 palette 0, auto-increment
        nextreg 0x40,0
        ld hl,L2PAL
        ld b,128
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x70,0          ; 256 x 192
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x1C,1          ; its clip window: the whole screen
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        nextreg 0x12,L2A
        ld a,L2A
        ld (P_FRONT),a
        xor a
        ld (P_FLIP),a
        ld (P_HN),a
        ld h,a
        ld l,a
        ld (P_QN),hl
        ld (Q_TILES),a
        ld a,SHPG
.c:     nextreg 0x50,a
        ld hl,0
        ld de,1
        ld bc,0x1FFF
        ld (hl),l
        ldir
        inc a
        cp SHPG + 4
        jr nz,.c
        nextreg 0x50,0xFF
        ld hl,P_STRIP
        ld b,64
.s:     ld (hl),255
        inc hl
        djnz .s
        nextreg 0x69,0x80       ; Layer 2 on
        pop bc
        pop de
        pop hl
        ret

        INCLUDE "lib/hlib_pace.asm"

p27_code_end:
        ASSERT p27_code_end <= QUEUE
        ELSE
        db 0
        ENDIF
p27_end:

        SAVEBIN "sts_p27.bin",0x6000,p27_end-0x6000
        SAVEBIN "sts_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sts_hp.bin",0x5800,hp_end-0x5800
        SAVEBIN "sts_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "sts_pack.bin",0xE000,pk_end-0xE000

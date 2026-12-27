; Ant Attack (Quicksilva, 1983, 48K) - every figure a hardware sprite over the game's own pixels (overlay form: the
; game's stores keep running, so the back buffer and the screen stay the original's). Facts: games/ant_attack.md;
; sites: docs/sites/ant_attack.json.
;
; The compose pass (local.pass.entry) scans the map by height layer and draws, in scan order, cubes (JP (IY) at
; local.cube.jump: local.cube.a or local.cube.b) and figures (local.plotter.call -> plotter.entry) into the back
; buffer (row y at buffer.base + 32 y), then local.copier.call copies the buffer to the screen. Four hooks:
; - e_cube records each cube's map cell (at most 255 a pass), then JP (IY): the cube is drawn as before;
; - e_fig records the figure (its graphic (IX+0), its cell, the cube count so far: later cubes are in front of it),
;   then JP plotter.entry;
; - e_copy builds the sprites of the pass at 28 MHz in the state page, then runs the game's copier (its return word made
;   e_ret) at the speed that repays the pace debt (below);
;   the sprites:
;   each figure (at most NFIG, draw order) is a window of 18 rows x 4 bytes round its 16 x 16 graphic: region = the
;   pixels the plotter forces (mask 0 or data 1), solid: data 1 = body (index 1, black: the game's ink), data 0 =
;   inside (index 2, white: the game's paper); a 1-pixel outline (up, down, left, right; index 3, white), switched by
;   the kind's byte in v_outl (the shared NXC option `No figure outlines` clears all four); every pixel a later cube
;   forces is clipped (the cube silhouette SIL, 16 rows of 2 bytes, the drawers' own constants: both drawers force
;   the same bits). 4 sprites of 16 x 16 (4-bit) a figure:
;   sprites 4i .. 4i+3, so a later figure is in front. A graphic's unclipped patterns are built once and kept in a
;   cache (pages PPAGE on, at slot 7); a slot's patterns are uploaded only when its graphic or clip changed, an
;   attribute only when it changed; unused sprites are hidden.
; - e_bas (ROM STACK-BC, BASIC's return from USR): every sprite hidden once a screen other than play is drawn.
; Palette offset = the figure's kind (boy, girl, ant, other: by its graphic number); the colours of the four palettes
; are a table in the state page (PALT), never read from the screen. Slot 6 = state page SPAGE while a
; hook runs (interrupts stay on: the ROM's IM 1 handler touches neither slot 6 nor 7 nor the NextREG ports).
; IY (but e_bas, which runs the LD IY it covers) and the alternate registers are not used by the hooks. R is put back
; at every hook return (patch.preserve-r: the divergence check compares it), relatively on the fixed paths, from the
; entry read on the variable ones.
; Pace: the added time is a debt in video lines, repaid by the game's own copier run faster (e_copy, e_ret).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half, built by the Patch)
PPAGE   EQU 26                  ; not-address: the first of the 4 Next pages of cached patterns (26-29: banks 13, 14)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
PSLOT   EQU 0x57                ; not-address: NextReg of MMU slot 7
GPG6    EQU 0                   ; not-address: the 48K game's page at slot 6 (bank 0)
GPG7    EQU 1                   ; not-address: the 48K game's page at slot 7
NFIG    EQU 8                   ; not-address: figures with sprites a pass (4 sprites each)
SPRP    EQU 0x57                ; not-address: the sprite attribute port
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
ST      EQU 6*0x2000            ; not-address: slot 6's first byte; the offsets below are in our own page
V_NF    EQU ST+0                ; not-address: figures recorded this pass
V_NC    EQU ST+1                ; not-address: cubes recorded this pass
V_OVF   EQU ST+2                ; not-address: figures beyond NFIG (a count)
V_COVF  EQU ST+3                ; not-address: cubes beyond 255 (a count)
V_SPD   EQU ST+4                ; not-address: the caller's speed (hlib latch)
V_I     EQU ST+5                ; not-address: the figure in work
V_XB    EQU ST+6                ; not-address: its buffer byte column
V_Y     EQU ST+8                ; not-address: 2 bytes: its buffer row (signed)
V_CI    EQU ST+12               ; not-address: its first later cube
V_S     EQU ST+13               ; not-address: the sprite in work
V_NZ    EQU ST+14               ; not-address: the pattern in work has a pixel
V_PC    EQU ST+15               ; not-address: the part's column (0, 1)
V_PR    EQU ST+16               ; not-address: the part's row (0, 1)
V_GR    EQU ST+0x18             ; not-address: the figure's key head: its graphic,
V_B     EQU ST+0x19             ; not-address: 2 bytes: its buffer address,
V_PAL   EQU ST+0x1B             ; not-address: its palette offset
V_K     EQU ST+0x1C             ; not-address: 2 bytes: 514 - its buffer address (the clip's offset)
V_R     EQU ST+0x20             ; not-address: R at e_copy's entry
V_DEBT  EQU ST+0x22             ; not-address: 2 bytes: the pace debt in video lines (224 T at 3.5 MHz)
V_L0    EQU ST+0x24             ; not-address: 2 bytes: the line at the work's start
V_SS    EQU ST+0x26             ; not-address: the copier's speed this pass (NextREG 7 value)
V_SHOWN EQU ST+0x27             ; not-address: sprites may be shown (set at each copy, cleared by hide_all_sprites)
DCAP    EQU 624                 ; not-address: the debt cap: two frames of lines
SAVE28  EQU 316                 ; not-address: lines the copier saves at 28 MHz (80871 T at 3.5 MHz = 361 lines)
SAVE14  EQU 271                 ; not-address: at 14 MHz
SAVE7   EQU 180                 ; not-address: at 7 MHz
FIG     EQU ST+0x40             ; not-address: NFIG x 4: graphic, cell (2), first later cube
ATT     EQU ST+0x100            ; not-address: 32 x 8: the attributes last sent (5 bytes)
CLH     EQU (ST+0x200)>>8       ; not-address: cube cells, low bytes (the buffer address after the conversion)
CHH     EQU (ST+0x300)>>8       ; not-address: cube cells, high bytes
REGH    EQU (ST+0x400)>>8       ; not-address: window (18 rows x 4 bytes, index 4 row + byte): the forced pixels
INKH    EQU (ST+0x500)>>8       ; not-address: window: data bits
VISH    EQU (ST+0x600)>>8       ; not-address: window: not clipped
RNGH    EQU (ST+0x700)>>8       ; not-address: window: the outline
PALT    EQU ST+0x800            ; not-address: 4 kinds x 16 palette bytes (built by the Patch; a paint file edits them)
PATB    EQU ST+0x900            ; not-address: 128 bytes: the pattern in work
SIL     EQU ST+0x980            ; not-address: 32 bytes: the cube silhouette (forced bits, 16 rows x 2)
PCODE   EQU ST+0xA00            ; not-address: the page's code
CBUF    EQU ST+0x1800           ; not-address: 512 bytes: a clipped figure's patterns before the upload
IDXH    EQU (ST+0x1A00)>>8      ; not-address: graphic -> its cache entry + 1 (0: not built)
V_NX    EQU ST+0x28             ; not-address: the next free cache entry
V_LNF   EQU ST+0x29             ; not-address: figures with sprites at the last copy
NCACHE  EQU 64                  ; not-address: cache entries: 4 pages of 16
TMPH    EQU PATB>>8             ; not-address: the outline's row dilation (72 bytes) before the pattern is built
KEYH    EQU (ST+0x1000)>>8      ; not-address: NFIG x 256: the key of the figure each slot last built (head 4,
                                ; VIS 72 at 4): a slot whose key is unchanged keeps its patterns
PATS    EQU 7*0x2000            ; not-address: slot 7 while e_copy works: a page of 16 cached graphics' patterns

        ORG 0x386E
; ---- local.cube.jump: JP (IY) / NOP -> JP e_cube. HL = the cube's cell. Every register kept; R put back relatively
; (the M1s from the JP to the LD A,R: 20 on the record path, 17 on the full path; the original's JP (IY) is 2)
e_cube: push af
        nextreg SSLOT,SPAGE
        push de
        ex de,hl
        ld a,(V_NC)
        ld l,a
        inc a
        jr z,ec_full
        ld (V_NC),a
neg_cub:
        ld h,CLH
        ld (hl),e
        inc h
        ld (hl),d
        ex de,hl
        nextreg SSLOT,GPG6
        ld a,r
        ld e,a
neg_rc: sub 21                  ; not-address: R fix-up, 20 M1s to the read + 1 (3 after the set, the original's 2)
        xor e
        and 0x7F
        xor e                   ; bit 7 kept as it was
        pop de
        ld r,a
        pop af
        jp (iy)
ec_full:
        ld hl,V_COVF
        inc (hl)
        ex de,hl
        nextreg SSLOT,GPG6
        ld a,r
        ld e,a
        sub 18                  ; not-address: R fix-up of the full path (17 M1s + 1)
        xor e
        and 0x7F
        xor e
        pop de
        ld r,a
        pop af
        jp (iy)
; ---- local.plotter.call: CALL plotter.entry -> CALL e_fig. IX = the figure record, HL = its cell. Every register
; kept; R put back relatively (34 M1s from the CALL to the LD A,R on the record path, 18 on the full path)
e_fig:  push af
        nextreg SSLOT,SPAGE
        push hl
        push de
        ex de,hl
        ld a,(V_NF)
        cp NFIG
        jr nc,ef_over
        inc a
        ld (V_NF),a
        dec a
        add a,a
        add a,a
        add a,FIG & 0xFF
        ld l,a
        ld h,FIG >> 8
neg_g:  ld a,(ix+0)
        ld (hl),a
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(V_NC)
        ld (hl),a
        pop de
        pop hl
        nextreg SSLOT,GPG6
        ld a,r
        push bc
        ld c,a
        sub 35                  ; not-address: R fix-up, 34 M1s to the read + 1
        xor c
        and 0x7F
        xor c
        pop bc
        ld r,a
        pop af
        jp SITE_PLOTTER_ENTRY
ef_over:
        ld hl,V_OVF
        inc (hl)
        pop de
        pop hl
        nextreg SSLOT,GPG6
        ld a,r
        push bc
        ld c,a
        sub 19                  ; not-address: R fix-up of the full path (18 M1s + 1)
        xor c
        and 0x7F
        xor c
        pop bc
        ld r,a
        pop af
        jp SITE_PLOTTER_ENTRY
; ---- local.copier.call: CALL copier.entry -> CALL e_copy. The sprites of the pass first (28 MHz), then the pace
; debt (lines: the record hooks by count, the work by the beam) repaid by running the game's own copier faster
; (lesson.pace-debt-fast-body): the return word becomes e_ret and the copier runs as game code at speed V_SS
e_copy: push af
        ld a,r                  ; R at the entry (absolute: the work's length varies)
        push bc
        push de
        push hl
        push ix
        nextreg SSLOT,SPAGE
        ld (V_R),a
        HLIB_SPEED_IN V_SPD
        nextreg PSLOT,PPAGE
        call debt0              ; the record hooks' time, by count (before work empties the counts)
        call beam
        ld (V_L0),hl
        call work
        call debt1              ; the work's time by the beam; the copier's speed chosen
        nextreg PSLOT,GPG7
        ld hl,10                ; not-address: the return word, above the 5 pushes
        add hl,sp
        ld (hl),e_ret & 0xFF
        inc hl
        ld (hl),e_ret >> 8
        ld a,(V_R)              ; R as the original has it at the copier: read at entry + 1 - 4 - 7 (pops and JP)
        ld c,a
        sub 10                  ; not-address: R fix-up, 4 M1s to the read, 7 after the set
        xor c
        and 0x7F
        xor c
        ld b,a
        ld a,(V_SS)
        nextreg 0x07,a          ; not-address: the copier's speed (NextREG 7)
        nextreg SSLOT,GPG6
        ld a,b
        ld r,a
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_COPIER_ENTRY
; the copier's RET lands here: the caller's speed back, R put back relatively (12 M1s from the RET to the read)
e_ret:  push af
        push bc
        nextreg SSLOT,SPAGE
        ld a,(V_SPD)
neg_spd:
        nextreg 0x07,a          ; not-address: the caller's speed (NextREG 7)
        nextreg SSLOT,GPG6
        ld a,r
        ld c,a
        sub 14                  ; not-address: R fix-up, 12 M1s to the read + 2
        xor c
        and 0x7F
        xor c
        ld r,a
        pop bc
        pop af
        jp SITE_LOCAL_COPIER_CALL+3
; ---- ROM STACK-BC (BASIC's return from USR, and its functions; never called by the game's code): every sprite
; hidden once a screen other than play is drawn (Default 5), the pass's lists and the pace debt emptied
; (lesson.pace-debt-reset-at-menus). JP e_bas over LD IY,ERR_NR; R put back relatively (from before hide_all_sprites on the
; rare hide path).
e_bas:  push af
        push bc
        nextreg SSLOT,SPAGE
        xor a
        ld (V_NF),a
        ld (V_NC),a
        ld (V_DEBT),a
        ld (V_DEBT+1),a
        ld a,(V_SHOWN)
        or a
neg_bas:
        jr nz,eb_h
        nextreg SSLOT,GPG6
        ld a,r
        ld c,a
        sub 20                  ; not-address: R fix-up, 17 M1s to the read, 5 after the set, the original's 2
        xor c
        and 0x7F
        xor c
eb_x:   ld r,a
        pop bc
        pop af
        ld iy,HW_SYSVARS+0x3A   ; ERR_NR, as STACK-BC's first instruction
        jp 0x2D2F               ; not-address: ROM STACK-BC after its LD IY
eb_h:   ld a,r                  ; once a screen other than play: R from before hide_all_sprites (15 M1s to the read)
        ld c,a
        call hide_all_sprites
        nextreg SSLOT,GPG6
        ld a,c
        sub 18                  ; not-address: R fix-up of the hide path
        xor c
        and 0x7F
        xor c
        jr eb_x

; hide_all_sprites: every sprite of the figures hidden (sent when shown), every slot's key emptied
hide_all_sprites:
        push bc
        push de
        push hl
        xor a
        ld (V_SHOWN),a
        ld (V_LNF),a
ha_k:   ld c,a
        add a,KEYH
        ld h,a
        ld l,1
        ld (hl),0
        inc l
        ld (hl),0
        ld a,c
        inc a
        cp NFIG
        jr c,ha_k
        xor a
ha_s:   ld (V_S),a
        call hide
        ld a,(V_S)
        inc a
        cp 32
        jr c,ha_s
        pop hl
        pop de
        pop bc
        ret

; beam: HL = the video line now (NextREG 0x1E / 0x1F, the MSB read twice); B, C, D, E lost
beam:   ld bc,HW_PORT_NEXT_REG_SELECT
bm_r:   ld a,0x1E               ; not-address: NextREG active line MSB
        out (c),a
        inc b
        in d,(c)
        dec b
        inc a
        out (c),a
        inc b
        in e,(c)
        dec b
        dec a
        out (c),a
        inc b
        in a,(c)
        dec b
        cp d
        jr nz,bm_r
        and 1
        ld h,a
        ld l,e
        ret

; debt0: V_DEBT += the record hooks' added time this pass, in lines (cube 15/16 line, figure 3/2, e_copy's and
; e_ret's own time at the caller's clock 2)
debt0:  ld hl,(V_DEBT)
        ld a,(V_NC)
        ld e,a
        ld d,0
        add hl,de
        rrca
        rrca
        rrca
        rrca
        and 15
        ld e,a
        or a
        sbc hl,de
        ld a,(V_NF)
        ld e,a
        add hl,de
        srl e
        add hl,de
        ld e,2                  ; not-address: e_copy's and e_ret's own lines at the caller's clock
        add hl,de
        ld (V_DEBT),hl
        ret
; lap: V_DEBT += the video lines since the last sample (V_L0), a frame of 312 or 262 lines added at a wrap. Called
; after each figure: the whole work can be longer than a frame, one figure is not
lap:    call beam
        ld de,(V_L0)
        ld (V_L0),hl
        or a
        sbc hl,de
        jr nc,d1_p
        ld de,312               ; not-address: lines a frame at 50 Hz
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,5                  ; not-address: NextREG 5, bit 2 = 60 Hz
        out (c),a
        inc b
        in a,(c)
        and 4
        jr z,d1_w
        ld de,262               ; not-address: lines a frame at 60 Hz
d1_w:   add hl,de
d1_p:   ld de,(V_DEBT)
        add hl,de
        ld (V_DEBT),hl
        ret
; debt1: the rest of the work's lines, the debt capped at DCAP; then the copier's speed V_SS: the fastest whose
; saving fits the debt (the saving taken off), the caller's own speed when that is not 3.5 MHz (no debt kept then)
debt1:  call lap
        ld hl,(V_DEBT)
        ld de,DCAP
        or a
        sbc hl,de
        jr c,d1_c
        ld hl,0
d1_c:   add hl,de               ; HL = min(debt, DCAP)
        ld a,1
        ld (V_SHOWN),a
        ld a,(V_SPD)
        or a
        jr z,d1_s
        ld (V_SS),a             ; the caller runs faster than 3.5 MHz: its own speed, no debt
        ld hl,0
        ld (V_DEBT),hl
        ret
d1_s:   ld c,3                  ; not-address: 28 MHz first
        ld de,SAVE28
        or a
        sbc hl,de
        jr nc,d1_x
        add hl,de
        dec c
        ld de,SAVE14
        or a
        sbc hl,de
        jr nc,d1_x
        add hl,de
        dec c
        ld de,SAVE7
        or a
        sbc hl,de
        jr nc,d1_x
        add hl,de
        dec c
d1_x:   ld (V_DEBT),hl
        ld a,c
        ld (V_SS),a
        ret

; cell: HL = a map cell -> HL = its buffer address (the game's own local.cell.address: A, F, H, L)
cell:   jp SITE_LOCAL_CELL_ADDRESS

; ---- work: the sprites of the pass (28 MHz, slot 6 = state, slot 7 = stored patterns) --------------------------
work:   ld a,(V_NF)
        or a
        jr z,wk_hide
        ld a,(FIG+3)            ; the cubes after the first figure: cells -> buffer addresses, in place
        ld b,a
wk_cv:  ld a,(V_NC)
        cp b
        jr z,wk_f
        ld l,b
        ld h,CLH
        ld e,(hl)
        inc h
        ld d,(hl)
        ex de,hl
        call cell
        ex de,hl
        ld (hl),d
        dec h
        ld (hl),e
        inc b
        jr wk_cv
wk_f:   xor a
        ld (V_I),a
wk_l:   ld hl,V_NF
        ld a,(V_I)
        cp (hl)
        jr nc,wk_hide
        call figure
        call lap                ; the work so far, sampled within a frame
        ld hl,V_I
        inc (hl)
        jr wk_l
wk_hide:                                ; slots V_NF .. NFIG-1: no key; sprites 4 V_NF .. 31 hidden
        ld a,(V_NF)
wk_k:   cp NFIG
        jr nc,wk_s
        ld c,a
        add a,KEYH
        ld h,a
        ld l,1
        ld (hl),0
        inc l
        ld (hl),0
        ld a,c
        inc a
        jr wk_k
wk_s:   ld a,(V_LNF)          ; only the slots shown at the last copy can have sprites to hide
        add a,a
        add a,a
        ld c,a
        ld a,(V_NF)
        ld (V_LNF),a
        add a,a
        add a,a
wh_l:   cp c
        jr nc,wk_end
        ld (V_S),a
        push bc
        call hide
        pop bc
        ld a,(V_S)
        inc a
        jr wh_l
wk_end: xor a
neg_rst:
        ld (V_NF),a
        ld (V_NC),a
        ret

; hide: sprite V_S hidden (sent when it was not)
hide:   call attp
        ld b,5
hd_l:   ld a,(hl)
        or a
        jr nz,hd_s
        inc hl
        djnz hd_l
        ret
hd_s:   call attp
        ld b,5
hd_z:   ld (hl),0
        inc hl
        djnz hd_z
        ld a,(V_S)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        xor a
        out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        ret
; attp: HL = ATT + 8 V_S
attp:   ld a,(V_S)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,ATT
        add hl,de
        ret
rom_end:
        SAVEBIN "aa_rom.bin",e_cube,rom_end-e_cube

; ---- the state page's own code (Next page SPAGE at slot 6 while a hook runs) -------------------------------------
        ORG PCODE
; figure: figure V_I -> its window of visible pixels (the clip), then, when its graphic or clip changed, its 4
; patterns (from the graphic's cached patterns, the clipped pixels taken out) and in any case its 4 attributes. A
; figure that only moved keeps its patterns.
figure: ld a,(V_I)
        add a,a
        add a,a
        add a,FIG & 0xFF
        ld l,a
        ld h,FIG >> 8
        ld c,(hl)               ; the graphic
        ld a,c
        ld (V_GR),a
        inc l
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        ld (V_CI),a
        ex de,hl
        call cell
        ld (V_B),hl
        ld a,l
        and 31
        ld (V_XB),a
        ld a,h                  ; row = (address - buffer.base) >> 5, signed
        sub SITE_BUFFER_BASE >> 8
        ld h,a
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld (V_Y),hl
        ld h,VISH               ; nothing clipped
        ld l,0
        ld (hl),0xFF
        ld de,(VISH << 8) | 1
        ld bc,71
        ldir
        call clip
neg_trim:
        call trim
        call kind
        call fkey               ; the same graphic and clip as this slot's last build: its patterns stand
        call nz,pats
        xor a
        ld (V_PR),a
fg_r:   xor a
        ld (V_PC),a
fg_c:   call attr
        ld hl,V_PC
        inc (hl)
        ld a,(hl)
        cp 2
        jr c,fg_c
        ld hl,V_PR
        inc (hl)
        ld a,(hl)
        cp 2
        jr c,fg_r
        ret
; trim: an outline pixel stands only beside a figure pixel that shows: when a cube clips the figure, VIS loses
; every pixel outside the figure that has no visible figure pixel above, below, left or right of it (else a figure
; behind a wall leaves bits of its outline on the floor beside it). VIS &= REG | (the visible REG moved 1 pixel)
trim:   ld hl,VISH << 8
        ld a,0xFF
        ld b,9
tr_a:   DUP 8
        and (hl)
        inc l
        EDUP
        djnz tr_a
        inc a
        ret z                   ; nothing clipped: the whole outline stands
        ld hl,INKH << 8         ; the visible REG as 2 bytes a row (bytes 1, 2; a row above and below empty) at
        ld b,40                 ; INK 2 (r + 1), REG itself at INK 128 + 2 r
        xor a
tr_c:   ld (hl),a
        inc l
        djnz tr_c
        ld l,128
        ld b,36
tr_d:   ld (hl),a
        inc l
        djnz tr_d
        ld a,(V_GR)             ; REG: the graphic's forced pixels (mask 0 or data 1), window rows 1-16
        ld c,a
        rrca
        rrca
        and 63
        add a,SITE_GFX_TABLE >> 8
        ld d,a
        ld a,c
        and 3
        rrca
        rrca
        ld e,a
        ld l,130
        ld b,32
tr_g:   ld a,(de)
        cpl
        ld c,a
        inc de
        ld a,(de)
        inc de
        or c
        ld (hl),a
        inc l
        djnz tr_g
        ld e,4                  ; rv = REG & VIS: VIS bytes 5, 6, then 9, 10 ..
        ld d,INKH
        ld c,130
        ld b,16
tr_v:   ld h,VISH
        ld a,e
        add a,a
        sub 3
        ld l,a
        ld a,(hl)
        ld h,INKH
        ld l,c
        and (hl)
        ld (de),a
        inc e
        inc c
        ld h,VISH
        ld a,e
        add a,a                 ; e = 2 (r + 1) + 1, VIS byte 4 r + 2
        sub 4
        ld l,a
        ld a,(hl)
        ld h,INKH
        ld l,c
        and (hl)
        ld (de),a
        inc e
        inc c
        djnz tr_v
        ld l,0                  ; row r: L = 2 r
tr_k:   ld h,INKH
        push hl
        ld d,(hl)               ; above
        inc l
        ld e,(hl)
        inc l
        ld b,(hl)               ; the row
        inc l
        ld c,(hl)
        inc l
        ld a,(hl)               ; below
        or d
        ld d,a
        inc l
        ld a,(hl)
        or e
        ld e,a
        ld a,b
        srl a                   ; byte 1: moved right,
        or d
        ld d,a
        ld a,c
        rla
        ld a,b
        rla                     ; and left, with byte 2's first pixel
        or d
        ld d,a
        ld a,b
        rra
        ld a,c
        rra                     ; byte 2: moved right, with byte 1's last pixel,
        or e
        ld e,a
        ld a,c
        add a,a                 ; and left
        or e
        ld e,a
        ld a,l
        add a,128 - 5           ; not-address: REG of the row
        ld l,a
        ld a,(hl)
        or d
        ld d,a
        inc l
        ld a,(hl)
        or e
        ld e,a
        pop hl
        ld a,l
        add a,a
        ld l,a
        ld h,VISH
        ld a,b
        rlca
        and 1                   ; byte 0: the pixel left of byte 1's first
        and (hl)
        ld (hl),a
        inc l
        ld a,d
        and (hl)
        ld (hl),a
        inc l
        ld a,e
        and (hl)
        ld (hl),a
        inc l
        ld a,c
        rrca
        and 0x80                ; byte 3: the pixel right of byte 2's last
        and (hl)
        ld (hl),a
        inc l
        ld a,l
        srl a
        ld l,a
        cp 36
        jr c,tr_k
        ret

; pats: the slot's 4 patterns (512 bytes) uploaded: the graphic's cached patterns, or, when a cube clips the figure,
; a copy of them (CBUF) with the clipped pixels taken out
pats:   call cached             ; HL = the entry, its page at slot 7
        ex de,hl
        ld hl,VISH << 8
        ld a,0xFF
        ld b,9
av_l:   DUP 8
        and (hl)
        inc l
        EDUP
        djnz av_l
        inc a
        ex de,hl
        jr z,send
        ld de,CBUF
        ld bc,512
        ldir
        call mask
        ld hl,CBUF
send:   ld a,(V_I)              ; pattern slot 4 V_I: the first half of the 256-byte pattern 2 V_I
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,PATP
        ld a,16
sn_l:   DUP 32
        outi
        EDUP
        dec a
        jr nz,sn_l
        ret
; mask: every clipped bit of VIS takes its pixel out of CBUF: window row r, byte k is at CBUF + 256 (r >> 4) +
; 128 (k >> 1) + 8 (r & 15) + 4 (k & 1)
mask:   ld hl,VISH << 8
        ld de,CBUF
mk_r:   call mbyte              ; k = 0
        ld a,e
        add a,4
        ld e,a
        call mbyte              ; k = 1
        ld a,e
        add a,124
        ld e,a
        call mbyte              ; k = 2
        ld a,e
        add a,4
        ld e,a
        call mbyte              ; k = 3
        ld a,e
        sub 124                 ; not-address: back to k = 0 of the next row (132 on, less 8)
        ld e,a
        cp 128
        jr c,mk_n
        ld e,0
        inc d
mk_n:   ld a,l
        cp 72
        jr c,mk_r
        ret
; mbyte: the VIS byte at HL (HL += 1) applied to the 4 pattern bytes at DE (DE kept)
mbyte:  ld a,(hl)
        inc l
        cp 0xFF
        ret z
        ld c,a
        push de
        ld a,(de)               ; nothing in these 4 pattern bytes (most of a window is empty): done
        ld b,a
        inc e
        ld a,(de)
        or b
        ld b,a
        inc e
        ld a,(de)
        or b
        ld b,a
        inc e
        ld a,(de)
        or b
        jr z,mb_x
        dec e
        dec e
        dec e
        sla c
        sbc a,a
        and 0xF0
        ld b,a
        sla c
        sbc a,a
        and 0x0F
        or b
        ld b,a
        ld a,(de)
        and b
neg_msk:
        ld (de),a
        inc e
        DUP 3
        sla c
        sbc a,a
        and 0xF0
        ld b,a
        sla c
        sbc a,a
        and 0x0F
        or b
        ld b,a
        ld a,(de)
        and b
        ld (de),a
        inc e
        EDUP
mb_x:   pop de
        ret
clr0:   ld l,0
        ld b,72
        xor a
c0_l:   ld (hl),a
        inc l
        djnz c0_l
        ret
; gbyte: DE = mask, data; HL = window byte (REG page) -> REG = NOT mask OR data, INK = data; DE += 2, L += 1
gbyte:  ld a,(de)
        cpl
        ld c,a
        inc de
        ld a,(de)
        inc de
        inc h
        ld (hl),a
        dec h
        or c
        ld (hl),a
        inc l
        ret

; clip: every cube from V_CI on clears the window bits its silhouette forces. cube - figure + 514 = 32 (dr + 16) +
; (dc + 2) when the cube meets the window, so only a high byte below 5 is looked at further
clip:   ld hl,514
        ld de,(V_B)
        or a
        sbc hl,de
        ex de,hl                ; DE = 514 - the figure's buffer address
        ld a,(V_CI)
        ld l,a
        ld a,(V_NC)
        sub l
        ret z
        ld b,a                  ; the later cubes
        ld h,CLH
cp_l:   ld a,(hl)
        add a,e
        ld c,a
        inc h
        ld a,(hl)
        adc a,d
        dec h
        cp 5
        jr c,cp_hit
cp_n:   inc l
        djnz cp_l
        ret
cp_hit: push bc
        push de
        push hl
        ld h,a
        ld a,c
        and 31
        cp 5
        jr nc,cp_o
        ld l,c
        ld c,a                  ; dc + 2
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld e,a
        ld a,h
        add a,a
        add a,a
        add a,a
        or e                    ; dr + 16
        cp 33
        jr nc,cp_o
neg_clip:
        call apply
cp_o:   pop hl
        pop de
        pop bc
        jr cp_n
; apply: A = dr + 16, C = dc + 2: window row of silhouette row r = r + dr + 1, byte of silhouette byte k = k + dc + 1
apply:  sub 15
        ld e,a
        ld ix,SIL
        ld d,16
ap_l:   ld a,e
        cp 18
        jr nc,ap_n
        add a,a
        add a,a
        add a,c
        dec a
        ld l,a
        ld h,VISH
        ld a,c
        or a
        jr z,ap_k
        ld a,(ix+0)
        cpl
        and (hl)
        ld (hl),a
ap_k:   inc l
        ld a,c
        cp 4
        jr z,ap_n
        ld a,(ix+1)
        cpl
        and (hl)
        ld (hl),a
ap_n:   inc ix
        inc ix
        inc e
        dec d
        jr nz,ap_l
        ret

; fkey: Z when slot V_I's stored key is this figure's (graphic, VIS); else NZ and the key stored. The patterns
; depend on nothing else: the place on the screen is in the attributes only
fkey:   ld a,(V_I)
        add a,KEYH
        ld h,a
        ld l,0
        ld a,(V_GR)
        cp (hl)
neg_gk:
        jr nz,fk_s
        inc l
        ld a,(hl)
        dec a
        jr nz,fk_s
        ld l,4
        ld de,VISH << 8
        ld b,72
fk_c:   ld a,(de)
        cp (hl)
        jr nz,fk_s
        inc e
        inc l
        djnz fk_c
        xor a                   ; Z: the same (INC L above left the flags of a count)
neg_key:
        ret
fk_s:   ld a,(V_GR)
        ld l,0
        ld (hl),a
        inc l
        ld (hl),1
        ld l,4
        ex de,hl
        ld hl,VISH << 8
        ld bc,72
        ldir
        or 1
        ret

; cached: the graphic's 4 unclipped patterns: HL = their address, their page at slot 7. Built on the first use (the
; outline byte of its kind as it is then), 16 entries a page from page PPAGE on; all dropped when NCACHE are used
cached: ld a,(V_GR)
        ld l,a
        ld h,IDXH
        ld a,(hl)
        or a
        jr z,cd_new
        dec a
        jp entry
cd_new: ld a,(V_NX)
        cp NCACHE
        jr c,cd_u
        ld d,h
        ld e,0
        push hl
        ld l,e
        ld (hl),e
        inc e
        ld bc,255
        ldir
        pop hl
        xor a
cd_u:   ld c,a
        inc a
        ld (V_NX),a
        ld (hl),a
        ld a,c
        call entry
        push hl
        call build
        pop hl
        ret
; entry: A = entry number -> its page at slot 7, HL = its address (512 bytes an entry)
entry:  ld l,a
        swapnib
        and 15
        add a,PPAGE
        nextreg PSLOT,a
        ld a,l
        and 15
        add a,a
        add a,PATS >> 8
        ld h,a
        ld l,0
        ret
; build: the graphic V_GR's patterns (window, outline, no clip) written at HL
build:  push hl
        ld a,(V_GR)             ; the graphic's address: gfx.table + (64 g & 0x3FFF)
        ld c,a
        rrca
        rrca
        and 63
        add a,SITE_GFX_TABLE >> 8
        ld d,a
        ld a,c
        and 3
        rrca
        rrca
        ld e,a
        ld h,REGH               ; window cleared: forced pixels and data 0
        call clr0
        ld h,INKH
        call clr0
        ld hl,(REGH << 8) | 5   ; row 0 of the graphic = window row 1, bytes 1-2
        ld b,16
bd_g:   call gbyte
        call gbyte
        inc l
        inc l
        djnz bd_g
        call ring
        pop ix
        xor a
        ld (V_PR),a
bd_r:   xor a
        ld (V_PC),a
bd_c:   call part
        ld hl,V_PC
        inc (hl)
        ld a,(hl)
        cp 2
        jr c,bd_c
        ld hl,V_PR
        inc (hl)
        ld a,(hl)
        cp 2
        jr c,bd_r
        ret

; ring: RNG = the pixels above, below, left and right of the forced pixels, not forced (all 0 when the kind's
; outline byte is 0)
ring:   ld h,RNGH
        call clr0
        ld a,(V_PAL)
        ld e,a
        ld d,0
        ld hl,v_outl
        add hl,de
        ld a,(hl)
        or a
        ret z
        ld l,0                  ; TMP = each row dilated sideways
rg_h:   ld h,REGH
        ld b,(hl)
        inc l
        ld c,(hl)
        inc l
        ld d,(hl)
        inc l
        ld e,(hl)
        dec l
        dec l
        dec l
        push de
        push bc
        sla e                   ; one pixel left
        rl d
        rl c
        rl b
        ld h,TMPH
        ld (hl),b
        inc l
        ld (hl),c
        inc l
        ld (hl),d
        inc l
        ld (hl),e
        dec l
        dec l
        dec l
        pop bc
        pop de
        push de
        push bc
        srl b                   ; one pixel right
        rr c
        rr d
        rr e
        ld a,b
        or (hl)
        ld (hl),a
        inc l
        ld a,c
        or (hl)
        ld (hl),a
        inc l
        ld a,d
        or (hl)
        ld (hl),a
        inc l
        ld a,e
        or (hl)
        ld (hl),a
        dec l
        dec l
        dec l
        pop bc
        pop de
        ld a,b
        or (hl)
        ld (hl),a
        inc l
        ld a,c
        or (hl)
        ld (hl),a
        inc l
        ld a,d
        or (hl)
        ld (hl),a
        inc l
        ld a,e
        or (hl)
        ld (hl),a
        inc l
        ld a,l
        cp 72
        jr c,rg_h
        ld l,0                  ; RNG = the row dilated (TMP) with the rows above and below as they are, less REG
rg_v:   ld h,TMPH
        ld a,(hl)
        ld c,a
        ld h,REGH               ; above and below: straight neighbours only (no diagonals)
        ld a,l
        cp 4
        jr c,rg_a
        sub 4
        ld e,l
        ld l,a
        ld a,(hl)
        or c
        ld c,a
        ld l,e
rg_a:   ld a,l
        cp 68
        jr nc,rg_b
        add a,4
        ld e,l
        ld l,a
        ld a,(hl)
        or c
        ld c,a
        ld l,e
rg_b:   ld h,REGH
        ld a,(hl)
        cpl
        and c
        ld h,RNGH
        ld (hl),a
        inc l
        ld a,l
        cp 72
        jr c,rg_v
        ret

;
; kind: V_PAL = the figure's kind by its graphic number: 0 boy (220-239), 1 girl (below 128), 2 ant (248 on), 3 the
; rest (grenade and burst)
kind:   ld a,(V_GR)
        ld c,0
        cp 128
        jr nc,kd_1
        inc c
        jr kd_s
kd_1:   cp 248
        jr c,kd_2
        ld c,2
        jr kd_s
kd_2:   cp 220
        jr c,kd_3
        cp 240
        jr c,kd_s
kd_3:   ld c,3
kd_s:   ld a,c
neg_ink:
        ld (V_PAL),a
        ret

; part: the 128 pattern bytes at IX (IX += 128) from window bytes 2 V_PC, 2 V_PC + 1, rows 16 V_PR on (18 rows)
part:
        ld a,(V_PR)             ; first window row: 0 or 16
        swapnib
        ld b,16
pt_r:   cp 18
        jr nc,pt_z
        push af
        push bc
        add a,a
        add a,a
        ld b,a
        ld a,(V_PC)
        add a,a
        add a,b
        ld l,a                  ; window index of the part's first byte
        call pbyte
        inc l
        call pbyte
        pop bc
        pop af
        jr pt_n
pt_z:   push af
        xor a
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+2),a
        ld (ix+3),a
        ld (ix+4),a
        ld (ix+5),a
        ld (ix+6),a
        ld (ix+7),a
        ld de,8
        add ix,de
        pop af
pt_n:   inc a
        djnz pt_r
        ret
; pbyte: window byte L -> 4 pattern bytes at IX (IX += 4). D = bit 0 of each pixel's index, E = bit 1: body (data 1)
; 1, inside (data 0) 2, outline 3
pbyte:  ld h,RNGH
        ld c,(hl)               ; C = outline
        ld h,REGH
        ld b,(hl)               ; B = forced
        ld h,INKH
        ld a,(hl)
        and b
        or c
        ld d,a
        ld a,(hl)
        cpl
        and b
        or c
        ld e,a
        or d
        jr z,pb_0               ; nothing in this byte: 4 clear pattern bytes
        ld b,4
pb_l:   xor a
        sla e
        rla
        sla d
neg_pix:
        rla
        add a,a
        add a,a                 ; the left pixel in bits 4-5
        sla e
        rla
        sla d
        rla                     ; the right pixel in bits 0-1
        ld (ix+0),a
        inc ix
        djnz pb_l
        ret
pb_0:   ld (ix+0),a
        ld (ix+1),a
        ld (ix+2),a
        ld (ix+3),a
        ld de,4
        add ix,de
        ret

; attr: sprite 4 V_I + 2 V_PR + V_PC: its attributes sent when they changed
attr:   ld a,(V_I)
        add a,a
        ld hl,V_PR
        add a,(hl)
        add a,a
        ld hl,V_PC
        add a,(hl)
        ld (V_S),a
        ld a,(V_XB)             ; X = 8 column + 24 + 16 V_PC
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,24
        add hl,de
        ld a,(V_PC)
        swapnib
        ld e,a
        add hl,de
        ex de,hl                ; DE = X
        ld hl,(V_Y)             ; Y = row + 31 + 16 V_PR
        ld bc,31
        add hl,bc
        ld a,(V_PR)
        swapnib
        ld c,a
        add hl,bc
        ld a,h                  ; 0 <= Y < 512, else hidden
        cp 2
        jp nc,hide
        ld ix,PATB              ; the new attributes in PATB
        ld (ix+0),e
        ld (ix+1),l
        ld a,(V_PAL)
        swapnib
        or d
        ld (ix+2),a
        ld a,(V_S)
        srl a
        or 0xC0
        ld (ix+3),a
        ld a,(V_S)
        rrca
        rrca
        and 0x40
        or h
        or 0x80
        ld (ix+4),a
        call attp
        ld de,PATB
        ld b,5
ea_c:   ld a,(de)
        cp (hl)
        jr nz,ea_u
        inc de
        inc hl
        djnz ea_c
        ret
ea_u:   call attp
        ex de,hl
        ld hl,PATB
        ld bc,5
        ldir
        ld a,(V_S)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,PATB
        ld bc,(5 << 8) | SPRP
        otir
        ret

v_outl: db 1,1,1,1              ; the outline of each kind (boy, girl, ant, other): 1 on (default), 0 off
page_end:
        SAVEBIN "aa_page.bin",PCODE,page_end-PCODE

        ORG SIL
; the cube silhouette: the bits local.cube.a and local.cube.b force (AND 0 or OR 1, or a whole byte), 16 rows x 2
sil:    db 0x01,0x80, 0x07,0xE0, 0x1F,0xF8, 0x7F,0xFE
        db 0xFF,0xFF, 0xFF,0xFF, 0xFF,0xFF, 0xFF,0xFF
        db 0xFF,0xFF, 0xFF,0xFF, 0xFF,0xFF, 0xFF,0xFF
        db 0x7F,0xFE, 0x1F,0xF8, 0x07,0xE0, 0x01,0x80
sil_end:
        SAVEBIN "aa_sil.bin",sil,sil_end-sil

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        nextreg 0x52,SPAGE      ; the state page at slot 2 while its palettes are read (restored: page 10)
        ld hl,0x4000+(PALT-ST)  ; not-address: PALT seen at slot 2
        ld b,64
st_p:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz st_p
        nextreg 0x52,10
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a          ; every sprite hidden
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x1C,2          ; the sprite clip window: the copied play area (x 8-247, y 12-127)
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,12
        nextreg 0x19,127
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
setup_end:

        SAVEBIN "aa_setup.bin",setup,setup_end-setup

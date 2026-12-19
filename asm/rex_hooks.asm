; Rex (Martech 1988, 128K) - the plotter's figures (player, enemies) as hardware sprites over the game's own screen.
; Engine nexclash/rex.py, facts games/rex.md, sites docs/sites/rex.json (every game address below is a SITE_* name).
;
; The game draws scenery into a back buffer, ORs each figure into it with one plotter (pre-shifted graphics, a mirror
; branch) and copies 30 x 168 bytes of the buffer to the screen. The build turns the plotter's two stores into NOP (the
; buffer keeps the scenery only; flags and registers as the original) and adds two hooks (card patch.scratch-redirect):
;   e_plot   (plotter entry): records the figure (x, y, width, height, mirror, graphic) in the state page, then runs
;            the displaced PUSH DE / OR A / JP NZ.
;   e_commit (copier tail, after the displayed frame is complete): every record becomes 16 x 16 4-bit sprites at the
;            figure's screen place, coloured with the ink of the screen cell under the tile; the sprites of the last
;            commit that are not reused are hidden. Then the displaced LD SP,(nn) / RET.
; Pattern cache (card optimise.pattern-cache): a tile's image is fixed by its key (graphic address, mirror, tile column,
; tile row, height, width; the graphics at 0x8198-0x9240 never changed over the whole recording), so each of the 128
; 4-bit pattern slots keeps the key of the image it holds; a hit only places the sprite, a miss expands into the set's
; slot unused longest, never one the last commit or this one shows.
; Hooks run at 28 MHz and give the caller's speed back; R is handed back as the original leaves it (the game takes
; random numbers from R). The game runs DI throughout. Code: alt ROM image 1; state: page STATE at slot 0 in a hook.
        DEVICE ZXSPECTRUMNEXT

ROM_ORG   EQU 0x2800                            ; not-address: the alt ROM image's hook origin (ROM code never runs)
STATE     EQU 21                                ; not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside a hook
HLIB_V_R  EQU 0x0000                            ; not-address: state page offset: R at entry, R to set, A saved
V_N       EQU 0x0004                            ; not-address: state page offset: records since the last commit
V_OLD     EQU 0x0005                            ; not-address: sprites shown by the last commit
V_NEW     EQU 0x0006                            ; not-address: sprites made by this commit so far
V_BAD     EQU 0x0007                            ; not-address: records or tiles dropped (the verifier fails on it)
V_K0      EQU 0x0008                            ; not-address: graphic byte of the tile's left half (0xFF none)
V_K1      EQU 0x0009                            ; not-address: ... of its right half
V_ROWS    EQU 0x000A                            ; not-address: rows of the figure left from the tile's first row
V_W       EQU 0x000B                            ; not-address: figure width in bytes
V_FLIP    EQU 0x000C                            ; not-address: mirror flag
V_TC      EQU 0x000D                            ; not-address: tile column
V_TR      EQU 0x000E                            ; not-address: tile row
V_TCHI    EQU 0x000F                            ; not-address: last tile column
V_COL     EQU 0x0010                            ; not-address: the figure's palette offset (fcol)
V_E       EQU 0x0011                            ; not-address: this tile's cache entry = 4-bit pattern slot 0-127
V_CUR     EQU 0x0012                            ; not-address: commit counter (cache stamps)
V_FORCE   EQU 0x0013                            ; not-address: misses that took a slot on show (all 16 of the set shown)
V_KEY     EQU 0x0018                            ; not-address: 5 bytes: graphic low, high, flip | col << 1 | row << 3, height, width
KEYS      EQU 0x0800                            ; not-address: pattern cache: 128 entries of 8 bytes (the 5-byte key)
STAMP     EQU 0x0C00                            ; not-address: pattern cache: V_CUR at each entry's last use (start 0x80)
WAYS      EQU 16                                ; not-address: entries a set (8 sets of 16)
REC       EQU 0x0020                            ; not-address: records, REC_SIZE bytes each
REC_SIZE  EQU 8                                 ; not-address: x, y, w, h, flip, graphic (2), spare
NREC      EQU 16                                ; not-address: records per frame (7 seen)
MAXSPR    EQU 64                                ; not-address: sprites (4-bit patterns 0-63)
EXP       EQU 0x0100                            ; not-address: 1024 bytes: byte -> 4 nibble-pair bytes (pixel 1 or 0)
DELTA     EQU 119                               ; not-address: R correction (verifier: hooklib.r_check)
DELTA_B   EQU 118                               ; not-address: ... the JP NZ not taken runs one more JP
MULTI_INK EQU 7                                 ; not-address: white, both figure types' most common on-screen ink (games/rex.md Colours)
DELTA_H   EQU 118                               ; not-address: R correction of the two hide hooks (3 or 1 M1 displaced)

        INCLUDE "lib/hlib_speed.asm"

        ORG ROM_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- plotter entry: record the figure ---------------------------------------------------------------------------------
e_plot: nextreg 0x50,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP                        ; AF, BC lost; DE, HL as at entry
        ld hl,9
        add hl,sp
        ld a,(hl)                               ; A at entry (stack: speed, HL, DE, BC, F, A)
        or a
        jr z,.f0
        ld a,1
.f0:    ld (V_FLIP),a
        ld hl,2
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                  ; HL = the shift table
        ld a,(SITE_LOCAL_PLOT_ARGS)
        and 7
        ld c,a
        ld a,(V_FLIP)
        or a
        ld a,c
        jr z,.nf
        neg
        add a,7                                 ; mirror: entry 7 - (x and 7)
.nf:    add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)                               ; the shift offset
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a                                  ; DE = graphic + offset
        ld a,(SITE_LOCAL_PLOT_OVERRIDE)
        bit 7,a
        jr z,.src
        ld de,(SITE_LOCAL_PLOT_OVERRIDE + 1)
.src:   ld a,(V_N)
        cp NREC
        jr c,.room
        ld hl,V_BAD
        inc (hl)
        jr .out
.room:  ld l,a
        inc a
        ld (V_N),a
        ld a,l
        add a,a
        add a,a
        add a,a
        add a,REC
        ld l,a
        ld h,0                                  ; HL = the record (REC + n * 8 < 256)
        ld bc,(SITE_LOCAL_PLOT_ARGS)
        ld (hl),c                               ; x
        inc hl
        ld (hl),b                               ; y
        inc hl
        ld bc,(SITE_LOCAL_PLOT_ARGS + 2)
        ld (hl),c                               ; width
        inc hl
        ld (hl),b                               ; height
        inc hl
        ld a,(V_FLIP)
        ld (hl),a                               ; mirror flag
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d                               ; graphic
.out:   HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        push af
        or a
        ld a,DELTA
        jr nz,.r
        ld a,DELTA_B
.r:     call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        push de                                 ; the displaced instructions
        or a
        jp nz,SITE_LOCAL_PLOTTER_FLIP
        jp SITE_LOCAL_PLOTTER_BODY

; ---- window drawer and screen clear: every figure sprite off (Default 5; the next commit shows the figures again) --------
e_hidew:
        nextreg 0x50,STATE
        HLIB_R_IN
        push af
        call hide_sprites
        ld a,DELTA_H
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        push ix                                 ; the displaced instructions
        push bc
        jp SITE_LOCAL_WINDOW_BODY

e_hidec:
        nextreg 0x50,STATE
        HLIB_R_IN
        push af
        call hide_sprites
        ld a,DELTA_H
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ld hl,HW_SCREEN                         ; the displaced LD HL,screen
        jp SITE_LOCAL_CLEAR_BODY

; every figure sprite (0 .. MAXSPR - 1) off, V_OLD = 0; BC kept, AF lost. Records since the last commit stay for the
; next commit. All of them, not only the V_OLD the last commit showed: a rare event, about 3,600 T.
hide_sprites:
        push bc
        ld b,MAXSPR
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        xor a
        ld (V_OLD),a
        pop bc
        ret

; ---- copier tail: the frame's figures become sprites ----------------------------------------------------------------
e_commit:
        ld sp,(SITE_LOCAL_COPIER_SP_SAVE)       ; the displaced instruction
        nextreg 0x50,STATE
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        xor a
        ld (V_NEW),a
        ld hl,V_CUR
        inc (hl)
        ld a,(V_N)
        or a
        jr z,.hide
        ld b,a
        ld ix,REC
.fig:   push bc
        call figure
        ld de,REC_SIZE
        add ix,de
        pop bc
        djnz .fig
.hide:  ld a,(V_NEW)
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
        xor a
        ld (V_N),a
        HLIB_SPEED_OUT_SP
        ld a,DELTA
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ret

; IX = record: its tiles. Mirror: graphic byte k lands at window byte 3 - k, else at 1 + k (window byte 0 = x/8 - 1).
figure: call fcol
        ld a,(ix+2)
        ld (V_W),a
        ld c,a
        ld a,(ix+4)
        ld (V_FLIP),a
        or a
        jr z,.n
        ld a,4
        sub c
        jr nc,.lo
        xor a
.lo:    ld b,3                                  ; mirror: window bytes 4 - w .. 3
        jr .t
.n:     ld a,1
        ld b,c                                  ; normal: window bytes 1 .. w
.t:     srl a
        ld (V_TC),a
        srl b
        ld a,b
        ld (V_TCHI),a
.col:   xor a
        ld (V_TR),a
.row:   ld a,(V_TR)
        add a,a
        add a,a
        add a,a
        add a,a
        cp (ix+3)
        jr nc,.ncol                             ; past the figure's height: next column
        call tile
        ld hl,V_TR
        inc (hl)
        jr .row
.ncol:  ld hl,V_TC
        ld a,(V_TCHI)
        cp (hl)
        ret z
        inc (hl)
        jr .col

tile:   ld a,(V_NEW)
        cp MAXSPR
        jr c,.ok
        ld hl,V_BAD
        inc (hl)
        ret
.ok:    ; the cache key: graphic, mirror | tile column << 1 | tile row << 3, height, width
        ld a,(ix+5)
        ld (V_KEY),a
        ld a,(ix+6)
        ld (V_KEY+1),a
        ld a,(V_TR)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_TC)
        add a,a
        or c
        ld c,a
        ld a,(V_FLIP)
        or c
        ld (V_KEY+2),a
        ld a,(ix+3)
        ld (V_KEY+3),a
        ld a,(V_W)
        ld (V_KEY+4),a
        call lookup
        jp c,.attr                              ; hit: the slot holds this image
        ; miss: the graphic bytes of the tile's two halves
        ld a,(V_TC)
        add a,a                                 ; window byte j0
        ld c,a
        ld a,(V_FLIP)
        or a
        ld a,c
        jr nz,.m
        dec a                                   ; k0 = j0 - 1
        ld (V_K0),a
        inc a
        ld (V_K1),a                             ; k1 = j0
        jr .k
.m:     ld a,3
        sub c
        ld (V_K0),a                             ; k0 = 3 - j0
        dec a
        ld (V_K1),a                             ; k1 = 2 - j0
.k:     ld a,(V_K0)
        call kvalid
        ld (V_K0),a
        ld a,(V_K1)
        call kvalid
        ld (V_K1),a
        ; pattern slot = the cache entry
        ld a,(V_E)
        ld e,a
        srl a
        bit 0,e
        jr z,.p0
        or 0x80
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ; the graphic row pointer: graphic + 16 * tile row * width
        ld a,(V_TR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(ix+3)
        sub b
        ld (V_ROWS),a
        ld l,(ix+5)
        ld h,(ix+6)
        ld a,b
        or a
        jr z,.r0
        ld a,(V_W)
        ld e,a
        ld d,0
.mul:   add hl,de
        djnz .mul
.r0:    ld b,16
.line:  push bc
        ld a,(V_ROWS)
        or a
        jr z,.blank
        dec a
        ld (V_ROWS),a
        ld a,(V_K0)
        call gbyte
        call expand
        ld a,(V_K1)
        call gbyte
        call expand
        ld a,(V_W)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        pop bc
        djnz .line
        jr .attr
.blank: ld bc,0x085B                            ; 8 bytes of 0 to the pattern port
        xor a
.bl:    out (c),a
        djnz .bl
        pop bc
        djnz .line
.attr:  ; sprite V_NEW: X = 32 + 8 * (x/8 - 1) + 16 * tile column, Y = 32 + y + 8 + 16 * tile row
        ld a,(V_NEW)
        nextreg 0x34,a
        ld a,(ix+0)
        and 0xF8
        ld l,a
        ld h,0
        ld a,(V_TC)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,24                                ; 32 - 8
        ld e,a
        ld d,0
        add hl,de                               ; HL = X
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld c,a                                  ; X8
        ld a,(V_TR)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,40                                ; 32 + 8
        ld l,a
        ld h,0
        ld e,(ix+1)
        add hl,de                               ; HL = Y
        ld a,l
        nextreg 0x36,a
        ld a,h
        and 1
        ld b,a                                  ; Y8
        ld a,(V_COL)                            ; colour: the figure's (fcol)
        or c
        nextreg 0x37,a
        ld a,(V_E)
        srl a
        or 0xC0                                 ; visible, attribute 4 follows
        nextreg 0x38,a
        ld a,(V_E)
        and 1
        rrca
        rrca                                    ; N6 in bit 6
        or 0x80                                 ; 4-bit pattern
        or b                                    ; Y8
        nextreg 0x39,a
        ld hl,V_NEW
        inc (hl)
        ret

; V_KEY -> V_E = the tile's cache entry (0-127), carry set when it already holds the key (a hit). Set = ((graphic low >> 4)
; xor (graphic high >> 1)) + 5 * (mirror + 2 * column + 4 * row), and 7 (measured over the recording: 3.8% misses).
; A miss takes the set's entry with the oldest stamp, of age 2 or more (never shown by the last commit or this one), and
; writes the key there. The entry's stamp becomes V_CUR. AF, BC, DE, HL lost.
lookup: ld a,(V_KEY)
        rrca
        rrca
        rrca
        rrca
        and 15
        ld c,a
        ld a,(V_KEY+1)
        srl a
        xor c
        ld c,a
        ld a,(V_TR)
        add a,a
        ld b,a
        ld a,(V_TC)
        add a,b
        add a,a
        ld b,a
        ld a,(V_FLIP)
        add a,b
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,c
        and 7                                   ; the set
        ld b,a
        and 1
        rrca
        ld l,a
        ld a,b
        srl a
        add a,high KEYS
        ld h,a                                  ; HL = KEYS + 128 * set
        ld a,(V_KEY)
        ld c,a
        ld b,WAYS
.lp:    ld a,c
        cp (hl)
        jr z,.cand
.nx:    ld a,l
        add a,8
        ld l,a
        djnz .lp
        jr .miss
.cand:  push hl
        push bc
        ld de,V_KEY+1
        ld b,4
.cb:    inc l
        ld a,(de)
        cp (hl)
        jr nz,.no
        inc de
        djnz .cb
        pop bc
        pop hl
        call entry_of
        call stamp
        scf
        ret
.no:    pop bc
        pop hl
        jr .nx
.miss:  ld a,l
        xor 0x80                                ; back to the set's first entry (16 x 8 bytes on)
        ld l,a
        call entry_of
        ld l,a
        ld h,high STAMP
        ld d,a                                  ; D = the chosen entry, C = its age
        ld c,0
        ld b,WAYS
.ag:    ld a,(V_CUR)
        sub (hl)
        cp c
        jr c,.ag2
        jr z,.ag2
        ld c,a
        ld d,l
.ag2:   inc l
        djnz .ag
        ld a,c
        cp 2
        jr nc,.free
        ld hl,V_FORCE
        inc (hl)
.free:  ld a,d
        ld (V_E),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high KEYS
        ld h,a                                  ; HL = KEYS + 8 * entry
        ld de,V_KEY
        ld b,5
.wk:    ld a,(de)
        ld (hl),a
        inc de
        inc l
        djnz .wk
        ld a,(V_E)
        call stamp
        or a                                    ; carry clear: a miss
        ret

; HL = an entry's key -> A = V_E = the entry (0-127)
entry_of:
        ld a,h
        sub high KEYS
        rrca
        rrca
        rrca                                    ; * 32
        ld e,a
        ld a,l
        rrca
        rrca
        rrca
        and 31
        or e
        ld (V_E),a
        ret

; A = entry -> its stamp = V_CUR; A kept
stamp:  push hl
        ld l,a
        ld h,high STAMP
        push af
        ld a,(V_CUR)
        ld (hl),a
        pop af
        pop hl
        ret

; IX = record -> V_COL = palette offset (ink + 8 * bright, high nibble): the one ink of every screen cell in the
; figure's box (columns of its window bytes, lines y + 8 .. y + 8 + h - 1, clipped to the copier window), or MULTI_INK
; when the box shows more than one ink (standing answer 4: a figure whose colour changes with the cell takes its most
; common on-screen colour).
fcol:   ld a,(ix+1)                             ; y (buffer row)
        cp 16
        jr nc,.t1
        ld a,16
.t1:    cp 184
        jp nc,.multi                            ; below the window: no pixel shown
        add a,8
        rrca
        rrca
        rrca
        and 31
        ld d,a                                  ; first cell row
        ld a,(ix+1)
        add a,(ix+3)
        jr c,.bc
        dec a                                   ; last buffer row y + h - 1
        cp 184
        jr c,.b1
.bc:    ld a,183
.b1:    cp 16
        jp c,.multi                             ; above the window
        add a,8
        rrca
        rrca
        rrca
        and 31
        sub d
        jr c,.multi
        inc a
        ld b,a                                  ; cell rows
        ld a,(ix+4)
        or a
        ld a,(ix+2)
        jr z,.cn
        ld c,a
        ld a,4
        sub c
        jr nc,.m1
        xor a
.m1:    ld c,a                                  ; mirror: window bytes max(4 - w, 0) .. 3
        ld a,3
        jr .cc
.cn:    ld c,1                                  ; normal: window bytes 1 .. w
.cc:    ld e,a
        ld a,(ix+0)
        rrca
        rrca
        rrca
        and 31
        dec a                                   ; window byte 0 = x/8 - 1
        ld h,a
        add a,e
        cp 31
        jr c,.c1
        ld a,30
.c1:    ld l,a                                  ; last column (at most 30)
        ld a,h
        add a,c
        inc a
        cp 2
        jr nc,.c0
        ld a,2
.c0:    dec a
        ld e,a                                  ; first column (at least 1)
        ld a,l
        sub e
        jr c,.multi
        inc a
        ld c,a                                  ; cell columns
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        call inkof
        ld d,a                                  ; the first cell's ink
.rw:    push hl
        push bc
.cl:    ld a,(hl)
        call inkof
        cp d
        jr nz,.diff
        inc hl
        dec c
        jr nz,.cl
        pop bc
        pop hl
        ld a,l
        add a,32
        ld l,a
        adc a,h
        sub l
        ld h,a
        djnz .rw
        ld a,d
        jr .set
.diff:  pop bc
        pop hl
.multi: ld a,MULTI_INK
.set:   rlca
        rlca
        rlca
        rlca
        ld (V_COL),a
        ret

; A = attribute -> A = ink + 8 * bright; E lost
inkof:  ld e,a
        and 7
        bit 6,e
        ret z
        or 8
        ret

; A = graphic byte index k -> A = k, or 0xFF when outside 0 .. width - 1
kvalid: cp 0x80
        jr nc,.no
        ld c,a
        ld a,(V_W)
        dec a
        cp c
        ld a,c
        ret nc
.no:    ld a,0xFF
        ret

; A = k (0xFF none), HL = row pointer -> A = the graphic byte as the screen shows it (mirrored when V_FLIP)
gbyte:  cp 0xFF
        jr nz,.g
        xor a
        ret
.g:     push hl
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        pop hl
        push af
        ld a,(V_FLIP)
        or a
        jr z,.nm
        pop af
        push hl
        ld hl,SITE_MASK_TABLE
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        pop hl
        ret
.nm:    pop af
        ret

; A = 8 pixels -> 4 pattern bytes out of the sprite pattern port (EXP: 4 bytes per value)
expand: push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,EXP
        add hl,de
        ld bc,0x045B
        otir
        pop hl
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
        nextreg 0x1C,2                          ; sprite clip index reset
        nextreg 0x19,8                          ; the copier's window: columns 1-30, lines 24-191
        nextreg 0x19,247
        nextreg 0x19,24
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, over the ULA
        ret
; RRRGGGBB of palette offset p = ink + 8 * bright (the Spectrum's colours)
colours: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "rex_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "rex_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

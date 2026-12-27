; Freddy Hardest (48K game in a 128K snapshot) - the figures of the alien base as hardware sprites. Facts and design:
; games/freddy_hardest.md; sites: docs/sites/freddy_hardest.json.
;
; The game composes every figure into a back buffer (plotter 0xF562, post-clip point = local.plot.postclip), copies the
; buffer to the screen once an update and restores the rectangles under the plots at the end of the update. Design:
;   h_plot    (CALL in place of the CALL to the address helper at the post-clip point) for a converted caller: the game's
;             own composer runs twice on scratch images (zero and 0xFF background) = ink and silhouette of the figure;
;             16 x 16 tiles of 4-bit sprite pixels (1 ink, 2 black) are hashed, kept in the pattern cache and listed;
;             then the game's own path runs unchanged on the real buffer (registers, R and memory exactly as the
;             original), and the trampoline puts the buffer rectangle back, so the figure never reaches the ULA.
;             Other callers: the original helper call.
;   h_copy    (in place of the first instruction of the copier) runs the copier, then writes the sprite list and hides the rest: the
;             sprites change when the picture does, as the original's figures do (a room change shows the old room, figures and
;             all, for 7 to 10 frames while the new one is composed).
;   h_drop    (in place of the first instruction of the restore routine) forgets figures plotted and never copied.
;   h_fade    (the screen dissolve at the end of a game) paints the shown figures into the display and takes the sprites off, so
;             the figures dissolve with the picture.
; The hooks, their state and the scratch images live in the RAM page over MMU slot 1 (0x2000-0x3FFF), in bytes of the
; ROM the game never reads (from local.rom.free_from).

        DEVICE ZXSPECTRUMNEXT

NSPR    EQU 64                  ; not-address: list entries (sprites) per update
PCH     EQU 0x3000              ; not-address: hook page data: hlib_pcache keys (128 bytes, 256-aligned), then the state
HLIB_PCACHE EQU PCH             ; not-address: hlib_pcache keys
HLIB_V_R EQU PCH + 0x80         ; not-address: hlib_r: +0 R at entry, +1 R to set, +2 A saved
V_SPD   EQU PCH + 0x83          ; not-address: the caller's speed latch
V_GEN   EQU PCH + 0x84          ; not-address: update generation (marks the slots shown)
V_N     EQU PCH + 0x85          ; not-address: list entries
V_PREV  EQU PCH + 0x86          ; not-address: sprites shown by the last commit
V_RR    EQU PCH + 0x87          ; not-address: round-robin slot pointer
V_OVF   EQU PCH + 0x88          ; not-address: tiles dropped (list or slots full)
V_PO    EQU PCH + 0x89          ; not-address: palette offset of the figure
V_W     EQU PCH + 0x8A          ; not-address: width in bytes
V_H     EQU PCH + 0x8B          ; not-address: rows
V_X     EQU PCH + 0x8C          ; not-address: x of the plot
V_Y     EQU PCH + 0x8D          ; not-address: y of the plot
V_WP    EQU PCH + 0x8E          ; not-address: width of the image in bytes (shifted: one more)
V_TW    EQU PCH + 0x8F          ; not-address: tiles across
V_TH    EQU PCH + 0x90          ; not-address: tile rows
V_TX    EQU PCH + 0x91          ; not-address: tile column in work
V_TY    EQU PCH + 0x92          ; not-address: tile row in work
V_R     EQU PCH + 0x93          ; not-address: rows left in the tile
V_T0    EQU PCH + 0x94          ; not-address: temp
V_CNT   EQU PCH + 0x95          ; not-address: converted plots (a test counter); tiles left in the dissolve hook
V_D     EQU PCH + 0x96          ; not-address: (2) real buffer address of a row byte less its scratch B address
V_K     EQU PCH + 0x98          ; not-address: third key byte of the tile in work
V_AO    EQU PCH + 0x99          ; not-address: (2) attribute rectangle origin
V_AR    EQU PCH + 0x9B          ; not-address: attribute rectangle rows
V_AC    EQU PCH + 0x9C          ; not-address: attribute rectangle cells across
V_T1    EQU PCH + 0x9D          ; not-address: temp
V_T2    EQU PCH + 0x9E          ; not-address: temp
SV_IN   EQU PCH + 0xA0          ; not-address: registers at entry (20 bytes)
SV_OUT  EQU PCH + 0xC0          ; not-address: registers at the end of the original path (20 bytes)
MISC    EQU PCH + 0x100         ; not-address: one page: slot -> generation (64), slot -> third key byte (64), tile bytes (64), pace, saved cells
MARK    EQU MISC                ; not-address: slot -> generation of the last use (64 bytes, 256-aligned)
CHK     EQU MISC + 0x40         ; not-address: slot -> third key byte
RBUF    EQU MISC + 0x80         ; not-address: the tile in work as 16 rows of (ink, black) for two columns: 64 bytes
HLIB_V_PACE EQU MISC + 0xC0     ; not-address: (26) the pace limiter's state
SVA     EQU MISC + 0xE0         ; not-address: the attribute cells saved by the shots' paint (24 bytes)
HLIB_PACE_NL EQU 311            ; not-address: lines a frame, 128K timing
TILE    EQU PCH + 0x200         ; not-address: the tile in work (128 bytes of pixels, 128 zero bytes for the 8-bit slot)
LIST    EQU PCH + 0x300         ; not-address: NSPR entries of 4 bytes: x low, y, palette offset << 4 | x bit 8, 0xC0 | slot
FIGPG   EQU 25                  ; not-address: the 8K page after the hooks' own: each pattern slot's rows (64 x 64 bytes), then the list on show
FIGS    EQU 0xE000              ; not-address: FIGPG's place while it is mapped (slot 7, interrupts off)
FIGL    EQU FIGS + 0x1000       ; not-address: the list on show (256 bytes)
SCRA    EQU 0x3400              ; not-address: scratch image on a zero background, 48 rows of 32 bytes
SCRB    EQU SCRA + 0x600        ; not-address: scratch image on a 0xFF background

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        ORG 0x22D0              ; not-address: just above the ROM the game reads (local.rom.free_from)
        INCLUDE "lib/hlib_r.asm"

        MACRO SAVE_ALL base
        ld (base + 2),bc
        ld (base + 4),de
        ld (base + 6),hl
        push af
        pop hl
        ld (base + 0),hl
        ld (base + 8),ix
        ld (base + 10),iy
        ex af,af'
        push af
        pop hl
        ld (base + 12),hl
        ex af,af'
        exx
        ld (base + 14),bc
        ld (base + 16),de
        ld (base + 18),hl
        exx
        ENDM

        MACRO LOAD_ALL base
        exx
        ld bc,(base + 14)
        ld de,(base + 16)
        ld hl,(base + 18)
        exx
        ld hl,(base + 12)
        push hl
        pop af
        ex af,af'
        ld ix,(base + 8)
        ld iy,(base + 10)
        ld bc,(base + 2)
        ld de,(base + 4)
        ld hl,(base + 0)
        push hl
        pop af
        ld hl,(base + 6)
        ENDM

save_in:
        SAVE_ALL SV_IN
        ret
load_in:
        LOAD_ALL SV_IN
        ret
save_out:
        SAVE_ALL SV_OUT
        ret
load_out:
        LOAD_ALL SV_OUT
        ret

; ---- the post-clip point: CALL h_plot replaces CALL address helper (3 bytes) ---------------------------------------
h_plot:
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        call save_in
        ld hl,2
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the caller's return address (stack: this CALL's return, then the caller's)
        ld hl,callers
        ld b,NCALL
.find:  ld a,(hl)
        inc hl
        cp e
        jr nz,.skip
        ld a,(hl)
        cp d
        jr z,.found
.skip:  inc hl
        inc hl
        djnz .find
        ld a,123                ; R: the original runs the helper call here (delta = 1 - 2 - 4, mod 128)
        call hlib_r_set
        call load_in
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        jp SITE_LOCAL_HELPER_ADDRESS
.found: inc hl
        ld a,(hl)
        ld (V_PO),a
        call hlib_pace_open     ; the window: the time the original plot takes
        ld a,(V_GEN)
        or a
        jr nz,.g
        inc a
        ld (V_GEN),a
.g:     ld hl,V_CNT
        inc (hl)
        ld a,(SITE_LOCAL_VAR_WIDTH)
        and 0x7F
        ld (V_W),a
        ld a,(SITE_LOCAL_VAR_ROWS)
        ld (V_H),a
        ld hl,(SV_IN + 4)       ; DE at entry: E = x, D = y
        ld a,l
        ld (V_X),a
        ld a,h
        ld (V_Y),a
        ld a,(V_Y)              ; V_D = back buffer + 32 * y + x / 8 - SCRB (the scratch image to the real buffer)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_X)
        srl a
        srl a
        srl a
        ld e,a
        ld d,0
        add hl,de
        ld de,SITE_LOCAL_BUF_BACK - SCRB
        add hl,de
        ld (V_D),hl
        ld a,(V_X)
        and 7
        ld a,(V_W)
        jr z,.al
        inc a
.al:    ld (V_WP),a
        inc a
        srl a
        ld (V_TW),a
        ld a,(V_H)
        add a,15
        srl a
        srl a
        srl a
        srl a
        ld (V_TH),a
        ; the two scratch images: h rows of V_TW * 2 bytes of 32
        ld hl,SCRA
        xor a
        call fill_img
        ld hl,SCRB
        ld a,0xFF
        call fill_img
        ld hl,.afterA
        push hl
        ld hl,SCRA
        push hl
        jp SITE_LOCAL_COMPOSE_ENTRY
.afterA:
        ld hl,.afterB
        push hl
        ld hl,SCRB
        push hl
        jp SITE_LOCAL_COMPOSE_ENTRY
.afterB:
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    call do_tile
        ld a,(V_TX)
        inc a
        ld (V_TX),a
        ld hl,V_TW
        cp (hl)
        jr c,.tx
        ld a,(V_TY)
        inc a
        ld (V_TY),a
        ld hl,V_TH
        cp (hl)
        jr c,.ty
        ; the game's own path on the real buffer, as at the post-clip point
        call load_in
        inc sp                  ; drop the CALL's return (the post-clip point itself)
        inc sp
        ld hl,tramp
        push hl                 ; the composer's RET comes here
        call SITE_LOCAL_HELPER_ADDRESS
        push hl
        call SITE_LOCAL_SAVE_ENTRY
        pop hl
        jp SITE_LOCAL_COMPOSE_ENTRY + 1

; the composer has returned: the original's registers are in place
tramp:  call save_out
        ld ix,(SITE_LOCAL_VAR_RECT_PTR)
        ld e,(ix - 6)           ; the rect just saved: buffer address, width, rows, saved bytes
        ld d,(ix - 5)
        ld c,(ix - 4)
        ld b,(ix - 3)
        ld l,(ix - 2)
        ld h,(ix - 1)
.row:   ld a,b
        ld (V_T0),a
        ld b,0
        push bc
        ldir
        pop bc
        ld a,32
        sub c
        add a,e
        ld e,a
        jr nc,.nc
        inc d
.nc:    ld a,(V_T0)
        ld b,a
        djnz .row
        call pace_target
        ld a,(V_SPD)
        call hlib_pace_wait
        call rdelta
        call hlib_r_set
        call load_out
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        ret

; A = the R delta for the converted path: the original's M1 count from the post-clip point to its return, less the hook's
; own entry (4) and exit (2) instructions, mod 128 (fitted on 30 widths x heights for each alignment)
rdelta: ld a,(SITE_LOCAL_VAR_POS)
        and 7
        ld a,(SITE_LOCAL_VAR_WIDTH)
        ld d,a
        jr z,.al
        ld e,42
        mul d,e
        ld a,e
        add a,28
        ld d,a
        ld a,(SITE_LOCAL_VAR_ROWS)
        ld e,a
        mul d,e
        ld a,e
        add a,68 - 6
        and 127
        ret
.al:    ld e,20
        mul d,e
        ld a,e
        add a,28
        ld d,a
        ld a,(SITE_LOCAL_VAR_ROWS)
        ld e,a
        mul d,e
        ld a,e
        add a,64 - 6
        and 127
        ret

; ---- the pace window's target (1/16 lines at 3.5 MHz, 228 T a line): the original plot's exact time, measured
; T = 571 + h * (202 + 122 * w) aligned, 567 + h * (198 + 261 * w) shifted; per width w a 16-bit rate K = row T * 16 / 228
; in 1/256, so lines16 = 40 + h * K / 256. HL = target.
pace_target:
        ld a,(SITE_LOCAL_VAR_WIDTH)
        and 0x7F
        cp 8
        jr c,.w
        ld a,7
.w:     add a,a
        ld e,a
        ld d,0
        ld a,(SITE_LOCAL_VAR_POS)
        and 7
        ld hl,kal
        jr z,.k
        ld hl,ksh
.k:     add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; D = K high, E = K low
        ld a,(SITE_LOCAL_VAR_ROWS)
        ld b,a
        ld c,e
        ld e,d
        ld d,b
        mul d,e                 ; h * K high
        ex de,hl
        ld d,b
        ld e,c
        push hl
        mul d,e                 ; h * K low
        pop hl
        ld e,d
        ld d,0
        add hl,de
        ld de,40
        add hl,de
        ret

; ---- fill a scratch image: HL = base, A = value: V_H rows, the first V_TW * 2 bytes of each --------------------------
fill_img:
        ld (V_T1),a
        ld a,(V_H)
        ld (V_T0),a
.r:     ld a,(V_T1)
        ld (hl),a
        ld a,(V_TW)
        add a,a
        dec a
        ld c,a
        ld b,0
        push hl
        ld d,h
        ld e,l
        inc de
        ldir
        pop hl
        ld de,32
        add hl,de
        ld a,(V_T0)
        dec a
        ld (V_T0),a
        jr nz,.r
        ret

; ---- one tile: V_TX, V_TY ----------------------------------------------------------------------------------------
do_tile:
        call build_rb
        call hash_rb            ; DE = key (never 0), V_K = third byte; carry: nothing to show
        ret c
        ld a,(V_N)
        cp NSPR
        jr c,.room
.drop:  ld hl,V_OVF
        inc (hl)
        ret
.room:  call find_slot
        jr c,.drop
        ld (V_T0),a
        ld a,(V_N)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,LIST
        add hl,de
        ld a,(V_X)
        and 0xF8
        ld e,a
        ld d,0
        ld a,(V_TX)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        add a,e
        ld e,a
        jr nc,.n
        inc d
.n:     ld (hl),e               ; x low
        inc hl
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_Y)
        add a,b
        add a,32
        ld (hl),a               ; y
        inc hl
        ld a,(V_PO)
        swapnib
        or d
        ld (hl),a               ; palette offset << 4, x bit 8
        inc hl
        ld a,(V_T0)
        or 0xC0
        ld (hl),a               ; visible, attribute 4 follows, pattern slot
        ld hl,V_N
        inc (hl)
        ret

; HL = scratch A byte -> C = ink bits, B = black bits. Black = clear in both images. A picture bit outside the silhouette
; (set in A, clear in B) toggles the background in the game's shifted composer: the real buffer byte decides, a set
; background bit comes out black (the original clears it), a clear one stays ink. DE kept.
rowbyte:
        ld c,(hl)
        ld a,h
        add a,(SCRB >> 8) - (SCRA >> 8)
        ld h,a
        ld a,(hl)
        ld b,a
        cpl
        and c
        jr nz,.tog
        ld a,b
        or c
        cpl
        ld b,a
        ret
.tog:   push de
        ex de,hl
        ld hl,(V_D)
        add hl,de
        and (hl)                ; the toggled bits that were set in the real buffer
        cpl
        and c
        ld c,a                  ; ink without them
        ld a,b
        or c
        cpl
        ld b,a                  ; black = clear in ink and B
        pop de
        ret

; the tile's rows into RBUF as (ink, black) for two columns: 4 bytes a row, 16 rows (rows below the figure are zero)
build_rb:
        ld a,(V_TY)
        add a,a
        add a,SCRA >> 8
        ld h,a
        ld a,(V_TX)
        add a,a
        ld l,a
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_H)
        sub b
        cp 17
        jr c,.n
        ld a,16
.n:     ld (V_R),a
        cp 16
        jr z,.full
        push hl
        ld hl,RBUF
        ld de,RBUF + 1
        ld bc,63
        ld (hl),0
        ldir
        pop hl
.full:  ld de,RBUF
.row:   push hl
        call rowbyte
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        pop hl
        push hl
        inc l
        call rowbyte
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        pop hl
        ld a,l
        add a,32
        ld l,a
        jr nc,.nc
        inc h
.nc:    ld a,(V_R)
        dec a
        ld (V_R),a
        jr nz,.row
        ret

; DE = 16-bit content key of RBUF (never 0), V_K = a third byte; carry set when the tile is empty
hash_rb:
        ld hl,RBUF
        ld b,64
        ld de,0
        ld c,0
.l:     ld a,c                  ; third byte: xor, rotate, add the running sum (mixes the two kinds of arithmetic)
        xor (hl)
        rlca
        add a,d
        ld c,a
        ld a,(hl)
        inc hl
        adc a,d                 ; ADC, not ADD: with plain sums two of the recording's 885 tiles had one key
        ld d,a
        adc a,e
        ld e,a
        djnz .l
        ld a,c
        ld (V_K),a
        or d
        or e
        jr nz,.ok
        ld hl,RBUF              ; all three zero: empty, or a hash that happens to be 0
        ld b,64
        xor a
.z:     or (hl)
        inc hl
        djnz .z
        or a
        jr nz,.one
        scf
        ret
.ok:    ld a,d
        or e
        ret nz
.one:   ld e,1
        or a
        ret

; the tile in RBUF as 16 x 16 sprite nibbles in TILE (ink 1, black 2): 32 pairs
build_tile:
        ld hl,RBUF
        ld ix,TILE
        ld a,32
        ld (V_R),a
.p:     ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        call px8
        pop hl
        ld a,(V_R)
        dec a
        ld (V_R),a
        jr nz,.p
        ret

; C = ink bits, B = black bits (8 pixels, bit 7 left) -> 4 bytes at IX (left pixel = high nibble)
px8:    ld d,4
.l:     xor a
        sla b
        rla
        add a,a
        sla c
        adc a,0
        swapnib
        ld e,a
        xor a
        sla b
        rla
        add a,a
        sla c
        adc a,0
        or e
        ld (ix + 0),a
        inc ix
        dec d
        jr nz,.l
        ret

; DE = key, V_K = third byte -> A = pattern slot (uploaded when new), carry set when no slot is free
find_slot:
        ld hl,HLIB_PCACHE
        ld b,64
        ld c,0
.s:     ld a,(hl)
        cp e
        jr nz,.nx
        set 6,l
        ld a,(hl)
        res 6,l
        cp d
        jr nz,.nx
        ld l,c
        ld h,CHK >> 8
        set 6,l
        ld a,(V_K)
        cp (hl)
        ld h,HLIB_PCACHE >> 8
        ld l,c
        jr z,.hit
.nx:    inc l
        inc c
        djnz .s
        ld b,64
.rr:    ld a,(V_RR)
        inc a
        and 63
        ld (V_RR),a
        ld l,a
        ld h,MARK >> 8
        ld a,(hl)
        or a
        jr z,.free
        ld c,a
        ld a,(V_GEN)
        cp c
        jr z,.busy
        dec a
        cp c
        jr z,.busy
.free:  ld a,(V_GEN)
        ld (hl),a
        set 6,l
        ld a,(V_K)
        ld (hl),a               ; the slot's third key byte
        res 6,l
        ld a,l
        ld (V_T0),a
        push de
        call build_tile
        pop de
        ld hl,TILE
        ld a,(V_T0)
        call hlib_pc_upload
        ld a,(V_T0)             ; the tile's rows kept for the dissolve
        ld e,a
        ld d,64
        mul d,e
        ld a,d
        or FIGS >> 8
        ld d,a
        ld hl,RBUF
        ld bc,64
        call fig_copy
        ld a,(V_T0)
        or a
        ret
.busy:  djnz .rr
        scf
        ret
.hit:   ld l,c
        ld h,MARK >> 8
        ld a,(V_GEN)
        ld (hl),a
        ld a,c
        or a
        ret

; ---- BC bytes from HL to DE with FIGPG in slot 7 instead of the game's page 1; interrupts off meanwhile. AF, BC, DE, HL lost
fig_copy:
        HLIB_IFF_DI
        push af
        nextreg 0x57,FIGPG
        ldir
        nextreg 0x57,1
        pop af
        HLIB_IFF_EI
        ret

; ---- the commit: CALL h_copy replaces LD BC,0x0F00 at the start of the copier --------------------------------------
; commit_core: the list to the sprite registers, the sprites the last update showed beyond it hidden, the list emptied
commit_core:
        ld a,(V_N)
        ld e,a
        or a
        jr z,.nolist
        ld b,a
        ld c,0
        ld hl,LIST
.w:     ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        nextreg 0x38,a
        nextreg 0x39,0x80
        inc c
        djnz .w
.nolist:
        ld a,(V_PREV)
        sub e
        jr z,.nh
        jr c,.nh
        ld b,a
        ld c,e
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
.nh:    ld a,e
        ld (V_PREV),a
        or a
        jr z,.nl
        ld hl,LIST              ; the list on show, for the dissolve
        ld de,FIGL
        ld bc,NSPR * 4
        call fig_copy
.nl:    xor a
        ld (V_N),a
        ld a,(V_GEN)
        inc a
        jr nz,.g
        ld hl,MARK
        ld de,MARK + 1
        ld bc,63
        ld (hl),0
        ldir
        inc a
.g:     ld (V_GEN),a
        ret

h_copy: ld bc,0x0F00            ; not-address: the instruction replaced
        call SITE_COPIER_ENTRY + 3
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        push af
        push bc
        push de
        push hl
        call commit_core
        pop hl
        pop de
        pop bc
        ld a,121                ; R: delta 1 - 4 - 4 (the original LD BC,nn is 1 M1; here CALL, LD, CALL before and RET after)
        call hlib_r_set
        pop af
        inc sp                  ; past the copier's second instruction, which has run: back to its caller
        inc sp
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        ret

; ---- CALL h_drop / NOP replaces LD IX,(rect pointer) at the start of the restore routine: what is still in the list was plotted and
; not copied (a room left in the middle of an update), and the original never shows it
h_drop:
        HLIB_R_IN
        push af
        xor a
        ld (V_N),a
        ld ix,(SITE_LOCAL_VAR_RECT_PTR)
        ld a,123                ; R: delta 2 - 3 - 4 (the original LD IX,(nn) is 2 M1; here CALL, RET and NOP follow)
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ret

; ---- the dissolve: CALL h_fade replaces LD DE,0 at its start. The figures on show go into the display, then every sprite off
h_fade:
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        push af
        push bc
        push de
        push hl
        push ix
        ld a,(V_PREV)
        or a
        jr z,sprites_off
        ld (V_CNT),a
        ld hl,FIGL
        ld de,LIST
        ld bc,NSPR * 4
        call fig_copy
        ld hl,LIST
.e:     ld a,(hl)
        sub 32
        ld (V_X),a
        inc hl
        ld a,(hl)
        sub 32
        ld (V_Y),a
        inc hl
        inc hl
        ld a,(hl)
        and 63
        inc hl
        push hl
        ld e,a
        ld d,64
        mul d,e
        ld a,d
        or FIGS >> 8
        ld h,a
        ld l,e
        ld de,RBUF
        ld bc,64
        call fig_copy
        call draw_tile
        pop hl
        ld a,(V_CNT)
        dec a
        ld (V_CNT),a
        jr nz,.e
sprites_off:
        xor a
        ld (V_N),a
        call commit_core
        pop ix
        pop hl
        pop de
        pop bc
        ld de,0
        ld a,123                ; R: delta 1 - 2 - 4 (the original LD DE,nn is 1 M1; here CALL and RET)
        call hlib_r_set
        pop af
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        ret

; the tile in RBUF into the display at V_X, V_Y (x a multiple of 8), inside the play window as the sprites are
draw_tile:
        ld de,(V_X)
        ld ix,RBUF
        ld b,16
.r:     ld a,d
        cp 128
        ret nc                  ; below the window, and so is the rest
        call .b
        ld a,e
        add a,8
        ld e,a
        call .b
        ld a,e
        sub 8
        ld e,a
        inc d
        djnz .r
        ret
.b:     ld a,e
        cp 8
        jr c,.o
        cp 248
        jr nc,.o
        pixelad
        ld a,(ix + 1)
        cpl
        and (hl)
        or (ix + 0)
        ld (hl),a
.o:     inc ix
        inc ix
        ret

; ---- the shots' attribute paint: CALL h_attr replaces CALL 0xF8A9 after the shots' plot. The game's own routine runs;
; the cells it painted (the figure is a sprite with its own colour) are put back from a copy taken before. R: the
; routine's own M1 count is measured (two LD A,R) because it depends on the rectangle.
ATTR_R  EQU 117                 ; not-address: R delta = measured - 11 (O = 1 + B, E = 4, N = 2; two reads span B + 6)
h_attr:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        xor a
        ld (V_AR),a
        ld hl,(SITE_LOCAL_VAR_ATTR_SIZE)
        ld a,l
        cp 7
        jr nc,.go               ; wider than six cells: not undone (not in the recording)
        ld (V_AC),a
        ld a,h
        srl a
        srl a
        srl a
        ld b,a
        ld a,(SITE_LOCAL_VAR_POS + 1)
        and 7
        jr z,.r
        inc b
.r:     ld a,b
        cp 5
        jr nc,.go               ; more than four rows
        ld (V_AR),a
        ld hl,(SITE_LOCAL_VAR_POS)
        ld a,l
        srl a
        srl a
        srl a
        ld e,a
        ld d,0
        ld a,h
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,de
        ld de,SITE_LOCAL_ATTR_BUF
        add hl,de
        ld (V_AO),hl
        ld de,SVA
        call attr_copy
.go:    pop hl
        pop de
        pop bc
        pop af
        push af
        ld a,r
        ld (V_T1),a
        pop af
        call SITE_ATTR_WRITER
        push af
        ld a,r
        ld (V_T2),a
        pop af
        push af
        push bc
        push de
        push hl
        ld a,(V_AR)
        or a
        jr z,.done
        ld hl,SVA
        ld de,(V_AO)
        call attr_copy_back
.done:  ld a,(V_T2)
        ld hl,V_T1
        sub (hl)
        add a,ATTR_R
        and 127
        ld (V_T1),a
        pop hl
        pop de
        pop bc
        pop af
        push af
        ld a,(V_T1)
        call hlib_r_set
        pop af
        HLIB_R_OUT
        ret

; HL = origin in the attribute buffer, DE = packed copy: V_AR rows of V_AC cells
attr_copy:
        ld a,(V_AR)
        ld b,a
.r:     push bc
        ld a,(V_AC)
        ld c,a
        ld b,0
        push hl
        ldir
        pop hl
        ld bc,32
        add hl,bc
        pop bc
        djnz .r
        ret
attr_copy_back:
        ld a,(V_AR)
        ld b,a
.r:     push bc
        ld a,(V_AC)
        ld c,a
        ld b,0
        push de
        ldir
        pop de
        ld bc,32
        ex de,hl
        add hl,bc
        ex de,hl
        pop bc
        djnz .r
        ret

PLAYER  EQU 7                   ; not-address: Freddy, dark white in every pose. Walking, hanging, crouching, fighting, standing on the
                                ; lift and his own explosion come from seven CALL sites (games/freddy_hardest.md "One figure, seven callers")
callers:                        ; return address (CALL site + 3) and palette offset (Spectrum colour + 8 * bright)
        dw SITE_LOCAL_CALLER_FREDDY_MAIN + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_FREDDY_POSE2 + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_FIGHTER_A + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_FIGHTER_B + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_FIGHTER_C + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_BURSTS + 3
        db 14
        dw SITE_LOCAL_CALLER_ALIENS + 3
        db 12
        dw SITE_LOCAL_CALLER_GUN_SLAB + 3
        db 13
        dw SITE_LOCAL_CALLER_WEDGE + 3
        db 13
        dw SITE_LOCAL_CALLER_NPC + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_DOTS + 3
        db 14
        dw SITE_LOCAL_CALLER_EXPLOSION + 3
        db PLAYER
        dw SITE_LOCAL_CALLER_SHIP + 3
        db 15
NCALL   EQU 13

        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"
        DEFINE HLIB_CPU_ONLY
        INCLUDE "lib/hlib_pcache.asm"

; pace rates: per width 0-7 the row time * 16 / 228 in 1/256 (aligned 202 + 122 w, shifted 198 + 261 w T a row)
kal:
KW      DEFL 0
        DUP 8
        dw ((202 + 122 * KW) * 4096) / 228
KW      DEFL KW + 1
        EDUP
ksh:
KW      DEFL 0
        DUP 8
        dw ((198 + 261 * KW) * 4096) / 228
KW      DEFL KW + 1
        EDUP

rom_end:
        ASSERT rom_end <= PCH

; ---- start-up, called once by the stub (the loader stub's own bank, outside game memory) ------------------------
        ORG SITE_LOCAL_SETUP_CALL
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,cols
        ld b,16
        ld a,1
.p:     nextreg 0x40,a
        ld c,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,c
        inc a
        nextreg 0x40,a
        nextreg 0x41,0          ; index 2 of every offset: black
        ld a,c
        add a,16
        djnz .p
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,0x02       ; reset the sprite clip index
        nextreg 0x19,8          ; the play window: x 8-247, y 0-127
        nextreg 0x19,247
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01
        ret
cols:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "fh_rom.bin",0x22D0,rom_end-0x22D0             ; not-address: the hook page's code
        SAVEBIN "fh_setup.bin",SITE_LOCAL_SETUP_CALL,setup_end-SITE_LOCAL_SETUP_CALL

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
;   h_commit  (in place of the first instruction of the restore routine) writes the sprite list, hides the rest.
; The hooks, their state and the scratch images live in the RAM page over MMU slot 1 (0x2000-0x3FFF), in bytes of the
; ROM the game never reads (from local.rom.free_from).

        DEVICE ZXSPECTRUMNEXT

NSPR    EQU 100                 ; not-address: list entries (sprites) per update
SCRA    EQU 0x2E00              ; not-address: scratch image on a zero background, 48 rows of 32 bytes
SCRB    EQU 0x3A00              ; not-address: scratch image on a 0xFF background (SCRA + 0x0C00)
HLIB_PCACHE EQU 0x3400          ; not-address: hlib_pcache keys (128 bytes, 256-aligned)
HLIB_V_R EQU 0x3480             ; not-address: hlib_r: +0 R at entry, +1 R to set, +2 A saved
V_SPD   EQU 0x3483              ; not-address: the caller's speed latch
V_GEN   EQU 0x3484              ; not-address: update generation (marks the slots shown)
V_N     EQU 0x3485              ; not-address: list entries
V_PREV  EQU 0x3486              ; not-address: sprites shown by the last commit
V_RR    EQU 0x3487              ; not-address: round-robin slot pointer
V_OVF   EQU 0x3488              ; not-address: tiles dropped (list or slots full)
V_PO    EQU 0x3489              ; not-address: palette offset of the figure
V_W     EQU 0x348A              ; not-address: width in bytes
V_H     EQU 0x348B              ; not-address: rows
V_X     EQU 0x348C              ; not-address: x of the plot
V_Y     EQU 0x348D              ; not-address: y of the plot
V_WP    EQU 0x348E              ; not-address: width of the image in bytes (shifted: one more)
V_TW    EQU 0x348F              ; not-address: tiles across
V_TH    EQU 0x3490              ; not-address: tile rows
V_TX    EQU 0x3491              ; not-address: tile column in work
V_TY    EQU 0x3492              ; not-address: tile row in work
V_R     EQU 0x3493              ; not-address: rows left in the tile
V_T0    EQU 0x3494              ; not-address: temp
V_CNT   EQU 0x3495              ; not-address: converted plots (a test counter)
SV_IN   EQU 0x34A0              ; not-address: registers at entry (20 bytes)
SV_OUT  EQU 0x34C0              ; not-address: registers at the end of the original path (20 bytes)
MARK    EQU 0x3500              ; not-address: slot -> generation of the last use (64 bytes, 256-aligned)
TILE    EQU 0x3600              ; not-address: the tile in work (128 bytes of pixels, 128 zero bytes for the 8-bit slot)
LIST    EQU 0x3700              ; not-address: NSPR entries of 4 bytes: x low, y, palette offset << 4 | x bit 8, 0xC0 | slot

        INCLUDE "lib/hlib_speed.asm"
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
        ; the two scratch images: h rows of 32 bytes
        ld a,(V_H)
        ld h,a
        ld l,0
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld b,h
        ld c,l
        dec bc
        push bc
        ld hl,SCRA
        ld de,SCRA + 1
        ld (hl),0
        ldir
        pop bc
        ld hl,SCRB
        ld de,SCRB + 1
        ld (hl),0xFF
        ldir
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

; ---- one tile: V_TX, V_TY ----------------------------------------------------------------------------------------
do_tile:
        call build_tile
        ld hl,TILE
        ld b,128
        xor a
.z:     or (hl)
        inc hl
        djnz .z
        ret z                   ; nothing to show
        call hash16             ; DE = key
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

; the tile's 16 x 16 nibbles into TILE: ink = scratch A bit, black = bit clear in both images
build_tile:
        ld hl,TILE
        ld de,TILE + 1
        ld bc,127
        ld (hl),0
        ldir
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
        ld ix,TILE
.row:   push hl
        ld c,(hl)
        ld a,h
        add a,0x0C
        ld h,a
        ld a,(hl)
        or c
        cpl
        ld b,a
        call px8
        pop hl
        push hl
        inc l
        ld c,(hl)
        ld a,h
        add a,0x0C
        ld h,a
        ld a,(hl)
        or c
        cpl
        ld b,a
        call px8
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

; DE = 16-bit content hash of TILE (never 0)
hash16: ld ix,TILE
        ld b,128
        ld de,0x3C6D
.l:     ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        add hl,de
        ld a,(ix + 0)
        inc ix
        ld e,a
        ld d,0
        add hl,de
        ex de,hl
        djnz .l
        ld a,d
        or e
        ret nz
        inc e
        ret

; DE = key -> A = pattern slot (uploaded when new), carry set when no slot is free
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
        ld a,l
        ld (V_T0),a
        ld hl,TILE
        call hlib_pc_upload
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

; ---- the commit: CALL h_commit / NOP replaces LD IX,(rect pointer) at the start of the restore routine -------------
h_commit:
        HLIB_R_IN
        HLIB_SPEED_IN V_SPD
        push af
        push bc
        push de
        push hl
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
        xor a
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
        pop hl
        pop de
        pop bc
        pop af
        ld ix,(SITE_LOCAL_VAR_RECT_PTR)
        ld a,123                ; R: delta 2 - 3 - 4 (the original LD IX,(nn) is 2 M1; here CALL, RET and NOP follow)
        call hlib_r_set
        HLIB_SPEED_OUT V_SPD
        HLIB_R_OUT
        ret

callers:                        ; return address (CALL site + 3) and palette offset (Spectrum colour + 8 * bright)
        dw SITE_LOCAL_CALLER_FREDDY_MAIN + 3
        db 15
        dw SITE_LOCAL_CALLER_FREDDY_POSE2 + 3
        db 15
        dw SITE_LOCAL_CALLER_FIGHTER_A + 3
        db 10
        dw SITE_LOCAL_CALLER_FIGHTER_B + 3
        db 10
        dw SITE_LOCAL_CALLER_FIGHTER_C + 3
        db 10
        dw SITE_LOCAL_CALLER_BURSTS + 3
        db 14
        dw SITE_LOCAL_CALLER_ALIENS + 3
        db 12
        dw SITE_LOCAL_CALLER_GUN_SLAB + 3
        db 13
        dw SITE_LOCAL_CALLER_WEDGE + 3
        db 13
        dw SITE_LOCAL_CALLER_NPC + 3
        db 11
        dw SITE_LOCAL_CALLER_DOTS + 3
        db 14
        dw SITE_LOCAL_CALLER_EXPLOSION + 3
        db 14
        dw SITE_LOCAL_CALLER_SHIP + 3
        db 15
NCALL   EQU 13

        DEFINE HLIB_CPU_ONLY
        INCLUDE "lib/hlib_pcache.asm"

rom_end:
        ASSERT rom_end <= SCRA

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

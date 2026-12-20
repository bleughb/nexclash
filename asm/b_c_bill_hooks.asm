; B.C. Bill (48K) - every XOR figure a hardware sprite over the game's own pixels (patch.xor-overlay-keep-ula),
; the figure colours the painter sets kept in a hidden attribute copy that the walking random read sees
; (patch.virtual-read). Facts: games/b_c_bill.md; sites: docs/sites/b_c_bill.json.
;
; Hidden copy: Next page SHPAGE, mapped at MMU slot 0 only while a hook runs (interrupts off), the cell of
; attribute address A at A - 0x4000 (RES 6,H). It holds the original's attribute file at every moment: the
; painter's cell store (e_paint) goes there only, the other attribute writers (e_rle_a / e_rle_b / e_fill)
; store to the ULA as the game and mirror into it. The random routine's read (e_vread) returns the hidden cell
; for an attribute address and hlib_vread's answer elsewhere (the original byte of every patched byte, the
; alt-ROM hook area included). The figure table of the sprite toggles lives in the same page at offset 0.
; Figures: the interrupt handler's queue calls the dispatcher once per XOR plot, so a plot is a toggle of the
; key (plotter entry, graphic, x, y): e_fig shows a new key on 2 or 6 sprites (16 x 16, 4-bit) or hides the
; key's sprites when the same plot comes again (the erase), then runs the dispatcher as the game.
; Hooks in alt ROM image 1 (no RAM of their own but HLIB_V_VREAD, covered by the virtual read's table); the
; figure toggle and sprite code in SHPAGE at 0x0120, run while e_fig has the page at slot 0.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

SHPAGE  EQU 25                  ; not-address: Next page of the hidden copy + figure table (bank 12's upper half)
MMU0    EQU 0x50                ; not-address: NextReg of MMU slot 0, where a hook maps SHPAGE
ROMPG   EQU 0xFF                ; not-address: MMU value that shows the ROM again
NBIG    EQU 6                   ; not-address: big figure slots, 6 sprites each (ids 1-36)
NSMALL  EQU 26                  ; not-address: small figure slots, 2 sprites each (ids 37-88)
NSLOT   EQU NBIG+NSMALL         ; not-address: figure slots (the recording's peak is 24 open, 3 of them big, 41 sprites)
SPS     EQU 6                   ; not-address: sprites a big slot
NSPR    EQU NBIG*SPS+NSMALL*2   ; not-address: figure sprites (ids 1-88, 4-bit patterns 0-87)
NENT    EQU 8                   ; not-address: known plotter entries
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
FT      EQU 0x0000              ; not-address: the figure table, 8 bytes a slot (256 bytes), in SHPAGE at slot 0
KEY     EQU 0x0100              ; not-address: scratch key (ent 2, graphic 2, y, x) in SHPAGE
V_S     EQU 0x0106              ; not-address: scratch: slot
V_W     EQU 0x0107              ; not-address: scratch: bytes a graphic row (2, 3 or 4)
V_R     EQU 0x0108              ; not-address: scratch: rows
V_PAL   EQU 0x0109              ; not-address: scratch: palette offset * 16
V_K     EQU 0x010A              ; not-address: scratch: sprite of the slot
V_Y     EQU 0x010B              ; not-address: scratch: sprite y
V_C     EQU 0x010C              ; not-address: scratch: sprite columns of the figure (1 or 2)
V_N     EQU 0x010D              ; not-address: scratch: sprites of the slot (2 or 6)
V_COL   EQU 0x010E              ; not-address: scratch: column of sprite V_K (0 or 1)
V_BR    EQU 0x010F              ; not-address: scratch: block row of sprite V_K (16 lines each)
V_HIT   EQU 0x0110              ; not-address: scratch: 1 = the slot's patterns already hold this graphic
P4TAB   EQU 0x0800              ; not-address: SHPAGE: 4 pattern bytes for each graphic byte (1 KB, aligned)
PCACHE  EQU 0x0C00              ; not-address: SHPAGE: per slot the entry and graphic its patterns hold (4 bytes)
ATTRH   EQU HW_ATTR>>8          ; the attribute file's high byte
HLIB_V_VREAD   EQU SITE_LOCAL_HOOK_VREAD_RAM
HLIB_VREAD_TAB EQU vtab
VHI     EQU 0xE000              ; not-address: no patched byte at or above this (the game's stack is up there)
VTAB_SIZE EQU 208               ; not-address: room for the virtual read's table and original bytes (filled by the engine)

        ORG 0x386E              ; not-address: the 48K ROM's free block
; ---- local.paint.cell: EX AF,AF' / LD A,(HL) / AND 248 (/ LD (HL),A / EX AF,AF' / OR (HL) / LD (HL),A) -> JP e_paint
; In: A = ink byte, HL = cell. Out as the original: A = ink OR (cell AND 248) with OR's flags, A' = cell AND 248
; with AND's flags; the hidden cell holds the result, the ULA cell is not written.
; 28 MHz from the speed switch to the exit (patch.restore-speed, stack form): the caller's speed is written back
; while interrupts are still off, so the game's interrupt handler never starts at the hook's speed.
e_paint: push hl
        push bc
        push de
        ld d,a                  ; the ink byte
neg_speed:
        HLIB_SPEED_IN_SP        ; [hl] [bc] [de] [speed]
        HLIB_IFF_DI
        ld e,0
        jp po,$+5               ; JP 3 bytes + LD E,1 2 bytes
        ld e,1                  ; E bit 0 = the caller's IFF
        nextreg MMU0,SHPAGE
        res 6,h                 ; the hidden cell
        ld a,(hl)
        and 0xF8                ; not-address: AND 248 as the game
        push af                 ; A', F' to be
        or d
neg_paint:
        ld (hl),a
        nextreg MMU0,ROMPG
        push af
        pop bc                  ; B = result, C = OR's flags
        pop af
        ex af,af'               ; A' = cell AND 248, F' = AND's flags
        HLIB_SPEED_OUT_SP       ; the caller's speed, interrupts still off
        bit 0,e
        jr z,ep_x
        ei
ep_x:   push bc
        pop af                  ; A, F = the OR
        pop de
        pop bc
        pop hl
        jp SITE_LOCAL_PAINT_CELL+8

; ---- local.rand.read: LD A,(HL) / POP HL / POP DE (/ RET) -> JP e_vread. A = the original's byte at HL, F kept.
; The walker also reads the stack below SP (stale bytes): the live byte is read before the hook pushes anything,
; and an address at or above VHI (no patched byte there; the engine checks it) returns that byte as it was.
; 28 MHz from the speed switch to the exit; the attribute path gives the speed back before its EI.
e_vread: ld a,(hl)              ; the live byte, before any push
        push af                 ; A = the live byte, F = the caller's
        push bc
        HLIB_SPEED_IN_SP        ; [af] [bc] [speed]
neg_vread:
        ld a,h
        cp VHI>>8
        jr nc,ev_live
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,ev_lib
        HLIB_IFF_DI
        ld c,0
        jp po,$+5               ; JP 3 bytes + LD C,1 2 bytes
        ld c,1                  ; C bit 0 = the caller's IFF
        nextreg MMU0,SHPAGE
neg_attr:
        res 6,h
        ld b,(hl)               ; the hidden cell
        set 6,h
        nextreg MMU0,ROMPG
        HLIB_SPEED_OUT_SP
        bit 0,c
        jr z,ev_put
        ei
ev_put: ld a,b                  ; B = the answer
        pop bc
        ex (sp),hl              ; L = the caller's F
        ld h,a
        ex (sp),hl
        pop af                  ; A = the answer, F = the caller's
        jr ev_end
ev_lib: call hlib_vread         ; F kept
        ld b,a
        HLIB_SPEED_OUT_SP
        jr ev_put
ev_live: HLIB_SPEED_OUT_SP
        pop bc
        pop af                  ; the live byte
ev_end: pop hl
        pop de
        jp SITE_LOCAL_RAND_READ+3

; ---- local.rle.store_a / _b: LD (DE),A / INC DE / CALL wrap -> JP e_rle_a / e_rle_b. The address test runs at the
; caller's speed (most stores are pixel bytes: a speed switch would cost more than the test, lesson
; hook-call-overhead-at-28mhz); an attribute store's mirror runs at 28 MHz (mirror_at).
e_rle_a: ld (de),a
        push af
        ld a,d
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,era_r
        pop af
        call mirror_at
        push af
era_r:  pop af
        inc de
        push hl
        ld hl,SITE_LOCAL_RLE_STORE_A+5   ; the game's own return address: the wrap may pop it (POP AF) at the end
        ex (sp),hl
        jp SITE_LOCAL_RLE_WRAP
e_rle_b: ld (de),a
        push af
        ld a,d
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,erb_r
        pop af
        call mirror_at
        push af
erb_r:  pop af
        inc de
        push hl
        ld hl,SITE_LOCAL_RLE_STORE_B+5   ; the game's own return address: the wrap may pop it (POP AF) at the end
        ex (sp),hl
        jp SITE_LOCAL_RLE_WRAP

; ---- local.fill.loop: LD (HL),A / INC HL / DJNZ (/ RET) -> JP e_fill: the whole loop, each cell mirrored
e_fill: ld (hl),a
        call mirror_hl
        inc hl
        djnz e_fill
        jp SITE_LOCAL_FILL_LOOP+4

; ---- local.screen.draw: LD A,255 / LD (full-screen flag),A -> JP e_cls: the decoder redraws the whole screen over
; the figures, so every figure slot is freed and its sprites hidden; then the displaced code.
e_cls:  push af
        push bc
        push de
        push hl
        HLIB_IFF_DI
        ld e,0
        jp po,$+5               ; JP 3 bytes + LD E,1 2 bytes
        ld e,1                  ; E bit 0 = the caller's IFF
        nextreg MMU0,SHPAGE
        ld hl,FT
        ld b,0                  ; not-address: the figure table's 256 bytes (NSLOT * 8)
cl_l:   ld (hl),0
        inc hl
        djnz cl_l
        nextreg MMU0,ROMPG
        ld a,1                  ; not-address: the first figure sprite
        ld b,NSPR
neg_cls:
hide_sprites:                   ; every figure sprite off while the decoder draws a whole screen (title, level screens)
cl_h:   nextreg 0x34,a
        nextreg 0x38,0
        bit 0,e
        jr z,cl_n
        ei                      ; an interrupt may come between two sprites, never inside a pair
        nop
        di
cl_n:   inc a
        djnz cl_h
        bit 0,e
        jr z,cl_x
        ei
cl_x:   pop hl
        pop de
        pop bc
        pop af
        ld a,0xFF               ; not-address: the displaced LD A,255
        ld (SITE_LOCAL_RLE_WRAP+10),a   ; the decoder's whole-screen flag (0xCA13), as the game
        jp SITE_LOCAL_SCREEN_DRAW+5

; mirror_de: the byte just stored at DE goes to the hidden copy too when DE is an attribute cell. All kept.
mirror_hl: push de
        ld d,h
        ld e,l
        call mirror_de
        pop de
        ret
mirror_de: push af
        ld a,d
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,md_x
        pop af
        jr mirror_at
md_x:   pop af
        ret
; mirror_at: DE = an attribute cell just stored -> the same byte in the hidden copy, at 28 MHz (speed given back
; before the EI). All kept.
mirror_at: push af
        push bc
        HLIB_SPEED_IN_SP        ; [af] [bc] [speed]
        push hl
        ld h,d
        ld l,e
        ld c,(hl)
        HLIB_IFF_DI
        ld b,0
        jp po,$+5               ; JP 3 bytes + LD B,1 2 bytes
        ld b,1                  ; B bit 0 = the caller's IFF
        nextreg MMU0,SHPAGE
        res 6,h
neg_mirror:
        ld (hl),c
        nextreg MMU0,ROMPG
        pop hl
        HLIB_SPEED_OUT_SP
        bit 0,b
        jr z,ma_x
        ei
ma_x:   pop bc
        pop af
        ret

; ---- local.fig.call: CALL plotter.entry -> CALL e_fig (in the interrupt handler, interrupts off).
; A = frame, DE = descriptor, H = x, L = y: toggle the key's sprites, then the dispatcher as the game.
e_fig:  push af
        push bc
        HLIB_SPEED_IN_SP        ; 28 MHz from here to the exit (DE, HL saved after the switch)
        push de
        push hl
        nextreg MMU0,SHPAGE
        ld (KEY+4),hl           ; y, x
        ld hl,9                 ; not-address: the saved A under HL, DE, the speed word, BC and F
        add hl,sp
        ld a,(hl)
        and 7                   ; not-address: the frame as the dispatcher takes it
        ex de,hl                ; HL = descriptor
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (KEY),de             ; the plotter entry
        add a,a
        ld c,a
        ld b,0
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (KEY+2),hl           ; the graphic
        call toggle
        nextreg MMU0,ROMPG
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp SITE_PLOTTER_ENTRY

        INCLUDE "lib/hlib_vread.asm"

vtab:   ds VTAB_SIZE,0xFF
rom_end:

; ---- the figure toggle and the sprites: code in SHPAGE, run at slot 0 while e_fig has it mapped -----------------
        ORG 0x0120              ; not-address: SHPAGE offset of this code (after the figure table and scratch)
pcode:
toggle: ld hl,FT
        ld bc,NSLOT*256         ; B = slots, C = slot number
tg_l:   ld a,(hl)
        or a
        jr z,tg_n
        push hl
        push bc
        inc hl
        ld de,KEY
        ld b,6                  ; not-address: key bytes
tg_c:   ld a,(de)
        cp (hl)
        jr nz,tg_ne
        inc hl
        inc de
        djnz tg_c
        pop bc
        pop hl
        ld (hl),0               ; the erase: the slot is free again
        ld a,c
neg_erase:
        jp hideslot
tg_ne:  pop bc
        pop hl
tg_n:   ld de,8                 ; not-address: bytes a slot
        add hl,de
        inc c
        djnz tg_l
        call entinfo            ; a new key: its size, or no sprite
        ret nc
        ld a,(V_R)              ; sprites needed = columns * blocks of 16 rows
        add a,15                ; not-address: round up to a block
        rrca
        rrca
        rrca
        rrca
        and 0x0F                ; not-address: blocks
        ld b,a
        ld a,(V_C)
        cp 2                    ; not-address: two columns
        ld a,b
        jr nz,tg_1c
        add a,a
tg_1c:  cp 3                    ; not-address: more than a small slot holds
        jr nc,tf_big
        ld hl,FT+NBIG*8         ; a small figure: a small slot first
        ld bc,NSMALL*256+NBIG
neg_small:
        call tf_find
        jr z,tf_got
tf_big: ld hl,FT
        ld bc,NBIG*256
        call tf_find
        ret nz                  ; every slot in use: no sprite
tf_got: ld (hl),1
        inc hl
        ex de,hl
        ld hl,KEY
        ld a,c
        ld (V_S),a
        ld bc,6                 ; not-address: key bytes
        ldir
        jp show

; tf_find: HL = first slot, C = its number, B = slots -> Z and HL / C at a free slot, else NZ.
tf_find: ld a,(hl)
        or a
        ret z
        ld de,8                 ; not-address: bytes a slot
        add hl,de
        inc c
        djnz tf_find
        or 1                    ; not-address: NZ, none free
        ret

; entinfo: KEY's plotter entry one of the known -> carry, (V_W) bytes a row, (V_R) rows, (V_C) columns; else no carry.
entinfo: ld hl,ents
        ld b,NENT
ei_l:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(KEY)
        cp e
        jr nz,ei_n
        ld a,(KEY+1)
        cp d
        jr nz,ei_n
        ld a,(hl)
        ld (V_W),a
        inc hl
        ld a,(hl)
        ld (V_R),a
        ld a,(V_W)
        cp 2                    ; not-address: 16 px: one sprite column
        ld a,1
        jr z,ei_c
        inc a
ei_c:   ld (V_C),a
        scf
        ret
ei_n:   inc hl
        inc hl
        djnz ei_l
        or a
        ret
ents:   dw SITE_LOCAL_PLOT_E16X8
        db 2,8                  ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X16
        db 2,16                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X24
        db 2,24                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X32
        db 2,32                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X28
        db 3,28                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X16
        db 3,16                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X40
        db 3,40                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E32X16
        db 4,16                 ; not-address: bytes a row, rows

; hideslot: A = slot -> its sprites hidden. A, F, B lost.
hideslot: call sprbase
hs_l:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hs_l
        ret

; sprbase: A = slot -> A = its first sprite id, B = its sprites (big: 1 + 6 slot, 6; small: 37 + 2 (slot - 6), 2).
sprbase: cp NBIG
        jr nc,sb_s
        ld b,a
        add a,a
        add a,b
        add a,a
        inc a
        ld b,SPS
        ret
sb_s:   sub NBIG
        add a,a
        add a,NBIG*SPS+1        ; not-address: the first small slot's sprite id
        ld b,2                  ; not-address: sprites a small slot
        ret

; show: slot (V_S), size (V_W, V_R, V_C), KEY's graphic and place: colour from the hidden cell under the figure's
; top-left pixel (ink, bright), then each sprite of the slot (column k mod columns, block row k / columns).
show:   ld a,(KEY+4)            ; y
        and 0xF8                ; not-address: the cell row * 8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl               ; row * 32
        ld a,(KEY+5)            ; x
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: column
        or l
        ld l,a
        ld de,HW_ATTR-HW_SCREEN
        add hl,de               ; the hidden cell (slot 0)
        ld a,(hl)
        ld b,a
        and 7                   ; not-address: ink
        bit 6,b
        jr z,sw_nb
        or 8                    ; not-address: bright half of the palette
sw_nb:  add a,a
        add a,a
        add a,a
        add a,a
        ld (V_PAL),a
        ld a,(V_S)              ; the pattern cache: the slot's patterns still hold this entry and graphic?
        add a,a
        add a,a
        ld l,a
        ld h,PCACHE>>8
        ld de,KEY
        ld bc,4*256+1           ; not-address: B = key bytes compared, C = 1 a hit so far
sw_c:   ld a,(de)
        cp (hl)
        jr z,sw_c1
neg_cache:
        ld c,0
        ld (hl),a               ; the cache holds the new key once the patterns are uploaded below
sw_c1:  inc hl
        inc de
        djnz sw_c
        ld a,c
        ld (V_HIT),a
        ld a,(V_S)
        call sprbase
        ld a,b
        ld (V_N),a
        xor a
sw_k:   ld (V_K),a
        call one
        ld a,(V_K)
        inc a
        ld hl,V_N
        cp (hl)
        jr nz,sw_k
        ret

; kpos: sprite (V_K) -> (V_COL), (V_BR). A, F lost.
kpos:   ld a,(V_C)
        cp 2                    ; not-address: two columns
        ld a,(V_K)
        jr z,kp_2
        ld (V_BR),a
        xor a
        ld (V_COL),a
        ret
kp_2:   push af
        and 1
        ld (V_COL),a
        pop af
        srl a
        ld (V_BR),a
        ret

; one: sprite (V_K) of slot (V_S).
one:    ld a,(V_S)
        call sprbase
        ld b,a
        ld a,(V_K)
        add a,b
        ld e,a                  ; E = sprite id
        call kpos
        ld a,(V_BR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a                  ; D = 16 * block row
        ld a,(V_R)
        dec a
        cp d
        jr c,on_hide            ; no row of this block
        ld a,(KEY+4)
        add a,d
        jr c,on_hide
        add a,32                ; not-address: sprite y offset
        jr c,on_hide            ; past line 223: not shown (the clip ends at line 191)
        ld (V_Y),a
        ld a,(V_HIT)
        or a
        call z,upload           ; a cache hit: the patterns are already there
        ld a,e
        nextreg 0x34,a
        ld a,(V_COL)
        or a
        ld l,0
        jr z,on_x
        ld l,16                 ; not-address: second column
on_x:   ld a,(KEY+5)
        ld h,0
        add a,l
        jr nc,on_x1
        inc h
on_x1:  add a,32                ; not-address: sprite x offset
        jr nc,on_x2
        inc h
on_x2:  nextreg 0x35,a
        ld a,(V_PAL)
        or h
        nextreg 0x37,a
        ld a,(V_Y)
        nextreg 0x36,a
        call patno
        ld b,a
        srl a
        or 0xC0                 ; not-address: visible, fifth byte on, slot p / 2
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca                    ; N6 = p AND 1
        or 0x80                 ; not-address: 4-bit pattern
        nextreg 0x39,a
        ret
on_hide: ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        ret

; patno: A = pattern number of sprite (V_K) of slot (V_S) = its sprite id - 1. F lost.
patno:  push bc
        ld a,(V_S)
        call sprbase
        dec a
        ld b,a
        ld a,(V_K)
        add a,b
        pop bc
        ret

; upload: pattern of sprite (V_K): 16 lines of the graphic from block row (V_BR), column (V_COL): column 0 is
; graphic bytes 0-1, column 1 bytes 2 (24 px) or 2-3 (32 px).
upload: push de
        call patno
        srl a
        jr nc,up_lo
        or 0x80                 ; not-address: second half of the 8-bit slot
up_lo:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_W)
        ld e,a
        ld d,0                  ; DE = bytes a row
        ld a,(V_BR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; C = first line
        ld hl,(KEY+2)
        or a
        jr z,up_s
        ld b,a
up_s0:  add hl,de
        djnz up_s0
up_s:   ld a,(V_COL)
        or a
        jr z,up_s1
        inc hl
        inc hl                  ; the third byte of each row
up_s1:  ld b,16                 ; not-address: lines a pattern
up_row: ld a,(V_R)
        dec a
        cp c
        jr c,up_zero            ; past the graphic's last row
        ld a,(hl)
        call pix4
        ld a,(V_COL)
        or a
        jr z,up_two0
        ld a,(V_W)
neg_w32:
        cp 4                    ; not-address: 32 px: column 1 has a second byte
        jr z,up_two0
        xor a
        jr up_two
up_two0: inc hl
        ld a,(hl)
        dec hl
up_two: call pix4
        add hl,de
        inc c
        djnz up_row
        pop de
        ret
up_zero: push bc
        ld b,8                  ; not-address: bytes of an empty line
        xor a
up_z:   out (PATP),a
        djnz up_z
        pop bc
        inc c
        djnz up_row
        pop de
        ret

; pix4: A = 8 pixels -> 4 pattern bytes, nibble 1 for an ink pixel, from the table P4TAB. A, F lost.
pix4:   push bc
        push hl
        ld l,a
        ld h,P4TAB>>10
neg_pix:
        add hl,hl
        add hl,hl               ; HL = P4TAB + 4 * A
        ld bc,4*256+PATP        ; not-address: B = bytes (OUTI's count), C = the pattern port
        outi
        outi
        outi
        outi
        pop hl
        pop bc
        ret

        ds P4TAB-$,0
p4tab:                          ; byte k of entry v: left pixel (bit 7-2k) nibble 0x10, right pixel (bit 6-2k) 0x01
p4v = 0
        DUP 256
        db (p4v>>7&1)*0x10|(p4v>>6&1),(p4v>>5&1)*0x10|(p4v>>4&1),(p4v>>3&1)*0x10|(p4v>>2&1),(p4v>>1&1)*0x10|(p4v&1)
p4v = p4v + 1
        EDUP
pcode_end:

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        ld hl,colours           ; offset n, index 1 = Spectrum colour n (0-7 normal, 8-15 bright)
        ld d,0
st_c:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16                   ; not-address: palette offsets
        jr nz,st_c
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                  ; not-address: sprites
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, clipped to the paper
        ld bc,HW_PORT_NEXT_REG_SELECT   ; the hidden copy starts as a copy of the attribute file
        ld a,0x55               ; not-address: slot 5 (the stub's code and stack are elsewhere)
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x55,SHPAGE
        ld hl,HW_ATTR
        ld de,0xA000+HW_ATTR-HW_SCREEN  ; not-address: SHPAGE seen at slot 5, at the cell's own offset
        ld bc,0x300             ; not-address: the attribute file's size
        ldir
        pop af
        nextreg 0x55,a
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "bcb_rom.bin",e_paint,rom_end-e_paint
        SAVEBIN "bcb_setup.bin",setup,setup_end-setup
        SAVEBIN "bcb_page.bin",pcode,pcode_end-pcode

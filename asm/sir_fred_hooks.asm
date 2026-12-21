; Sir Fred (Made in Spain, 1986, 48K) - every figure a hardware sprite over the game's own XOR pixels
; (patch.xor-overlay-keep-ula). Facts: games/sir_fred.md; sites: docs/sites/sir_fred.json.
;
; One routine moves every figure: local.mover.entry XORs a graphic on (DE at HL, C rows of 2 bytes) and another off
; (DE' at HL', C'), the hero included (local.hero.draw falls into it). Each side toggles a figure exactly as the XOR
; toggles its pixels: a figure is keyed by (place, rows, image bytes); a side whose key is in the list takes it out,
; any other side puts it in. Figures that come in are shown at the hook's entry, figures that go out are hidden at
; its exit (after the mover's last row), so the sprites cover the XOR from entry to exit. Each figure: 4 sprites of
; 16 x 16 (4-bit) at (x - 1, y - 1), solid inside a 1-pixel outline from its shape (option byte v_outl, the shared
; NXC option `No figure outlines` clears it): ink pixels in the ink of the colour cell under the figure's middle
; (palette offset ink + 8 x BRIGHT), outline pixels in that cell's paper (pattern index 8 + paper). The list is in
; draw order: a later figure takes higher sprites (sprite 127 on top), and a figure drawn again where it is (both
; sides the same) comes to the front. Patterns: a cache of 32 images (4 patterns
; each) keyed by (rows, paper, image); a miss builds the image at 28 MHz.
; The room clear (local.room.clear) hides every sprite and empties the list: the room draw that follows overwrites
; every figure without the mover. State: Next page SPAGE at slot 6 while a hook runs (the ROM's IM 1 handler never
; touches slot 6; an image the game keeps in slot 6 is read with the game's page put back for each byte).
; All hooks: alt ROM image 1, the stack only, 28 MHz inside, the caller's speed back on the way out.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half, built empty)
SSLOT   EQU 0x56                ; not-address: NextReg of MMU slot 6
NLIVE   EQU 8                   ; not-address: figures with sprites at most (5 seen at once)
NCACHE  EQU 32                  ; not-address: cached images (4 patterns each: all 128 4-bit patterns)
MAXROWS EQU 24                  ; not-address: rows of the tallest figure a sprite set takes
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
; the state page as seen at slot 6 (not-address: offsets in our own page)
ST      EQU 6*0x2000            ; not-address: slot 6's first byte
V_N     EQU ST+0                ; not-address: figures in the list
V_RR    EQU ST+1                ; not-address: the next cache entry to replace
V_SKIP  EQU ST+2                ; not-address: 1 = both sides the same figure (nothing changes)
V_OVF   EQU ST+3                ; not-address: figures with no free list entry (a count)
V_K     EQU ST+4                ; not-address: cache index in work
V_PG    EQU ST+5                ; not-address: the game's page of slot 6
V_BIG   EQU ST+7                ; not-address: sides taller than MAXROWS (a count)
V_FROM  EQU ST+8                ; not-address: the first list entry to repaint (NLIVE or more: none)
V_HI    EQU ST+9                ; not-address: sprites shown by the last paint (4 x figures)
V_I     EQU ST+10               ; not-address: list index in work (front)
V_RB    EQU ST+11               ; not-address: R as save read it (card patch.preserve-r)
V_RS    EQU ST+12               ; not-address: R for rest to set
V_RT    EQU ST+13               ; not-address: A kept while rest sets R
V_RET   EQU ST+14               ; not-address: 2 bytes: the mover's caller (the body runs on the game's own stack)
; R (the game reads it: 8 LD A,R in the snapshot) is left as the original leaves it: save reads R once the state page
; is mapped; before each rest, rset sets V_RS = that R + a constant delta (bit 7 kept), so that R at the hook's return
; point is the original's. Every path from the site to save's LD A,R and from rest's LD R,A to the return point is
; straight-line code: the deltas are constants (the verify compares R at every hook return).
; M1 counts: the site's JP, CALL save and save up to its LD A,R read R + 39 (38 from the mover's RET, which the original runs
; too); rest from its LD R,A to its RET runs 20.
D_MV1   EQU (4-39-20-5)&0x7F    ; not-address: to the mover body: the original's LD A,L / DEC A / RLC A (4); those + JP (5)
D_MV2   EQU (0-39-20-1)&0x7F    ; not-address: to the caller: mv_back's PUSH HL + CALL save .. LD A,R (39); its RET (1)
D_CLR   EQU (1-39-20-2)&0x7F    ; not-address: to the room clear's body: the original's LD HL,nn (1); the hook's LD HL,nn + JP (2)
TMP     EQU ST+0x50             ; not-address: one list entry in work (front), after LIVE's NLIVE x 8
T1      EQU ST+0x1400           ; not-address: 4 x 256: figure byte -> pattern byte j, ink nibbles 1 (Patch fills it)
TF      EQU ST+0x1800           ; not-address: 4 x 256: outline byte -> pattern byte j, nibbles 0xF (masked by K)
LIVE    EQU ST+0x10             ; not-address: NLIVE x 8: x, y, rows, cache, palette offset, leaving
IMG_N   EQU ST+0x60             ; not-address: the drawn side's image (48 bytes)
IMG_O   EQU ST+0x90             ; not-address: the other side's image
CACHE   EQU ST+0x100            ; not-address: NCACHE x 64: rows (0 = empty), paper, 48 image bytes
BUF_I   EQU ST+0xA00            ; not-address: 34 rows x 3: the figure's pixels, rows -1 .. 32
PCODE   EQU ST+0xC00            ; not-address: the page's code
BUF_M   EQU ST+0xB00            ; not-address: 32 rows x 3: the outline square (the figure's pixels and their ring)

        ORG 0x386E
; ---- local.mover.entry: LD A,L / DEC A / RLC A -> JP e_mv / NOP --------------------------------------------
; stack after save: +0 slot page, +2 speed, +4 IY, +6 IX, +8 BC', +10 DE', +12 HL', +14 DE, +16 BC, +18 AF, +20 HL,
; +22 the mover's caller. The body runs on the game's own stack (SP as the original's, so an interrupt lands at the same
; place): the caller's return slot holds mv_back while it runs, and mv_back puts the caller back in that slot.
e_mv:   call save
        ld ix,0
        add ix,sp
        ld l,(ix+22)            ; before pre (pre's paint and toggles move IX)
        ld h,(ix+23)
        ld (V_RET),hl
        ld hl,mv_back
        ld (ix+22),l
        ld (ix+23),h
        call pre
        ld a,D_MV1
        call rset
        call rest
        ld a,l                  ; the displaced LD A,L / DEC A / RLC A
        dec a
        rlc a
        jp SITE_LOCAL_MOVER_BODY
mv_back:                        ; the mover's RET comes here; the caller's slot (just popped) is written again
        push hl
        call save
        ld ix,0
        add ix,sp
        ld hl,(V_RET)
        ld (ix+22),l
        ld (ix+23),h
        call post
        ld a,D_MV2
        call rset
        call rest
        ret
; save: every register, the caller's speed, then 28 MHz and the state page at slot 6. Flags kept until the push.
save:   ex (sp),hl
        push af
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
        HLIB_SPEED_IN_SP
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg SSLOT,SPAGE
        ld (V_PG),a
        ld a,r
        ld (V_RB),a
        jp (hl)
; rset: A = delta -> V_RS = bit 7 of V_RB, (V_RB + A) in bits 6:0. AF, BC lost.
rset:   ld c,a
        ld a,(V_RB)
        ld b,a
        add a,c
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (V_RS),a
        ret
; rest: the game's page and the caller's speed back, every register as save found it.
rest:   pop hl
        pop af
        ld (V_RT),a
        ld a,(V_RS)
neg_r:  ld r,a
        ld a,(V_RT)
        nextreg SSLOT,a
neg_spd:
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret

; pre: both sides' images into the state page, then each side toggles its figure; new figures shown.
pre:    xor a
        ld (V_SKIP),a
        ld e,(ix+14)
        ld d,(ix+15)
        ld b,(ix+16)
        ld hl,IMG_N
        call rdimg
        ld e,(ix+10)
        ld d,(ix+11)
        ld b,(ix+8)
        ld hl,IMG_O
        call rdimg
        ld a,(ix+16)            ; the same figure on both sides: the XOR leaves the screen as it was
        or a
        jr z,pre_t
        cp (ix+8)
        jr nz,pre_t
        cp MAXROWS+1
        jr nc,pre_t
        ld a,(ix+20)
        cp (ix+12)
        jr nz,pre_t
        ld a,(ix+21)
        cp (ix+13)
        jr nz,pre_t
        ld b,(ix+16)
        ld hl,IMG_N
        ld de,IMG_O
        call imgeq
        jr nz,pre_t
        ld a,1
        ld (V_SKIP),a
        ld l,(ix+20)            ; drawn again where it is: still the latest draw, so it comes to the front
        ld h,(ix+21)
        ld b,(ix+16)
        ld de,IMG_N
        call front
        jp paint
pre_t:  ld l,(ix+20)
        ld h,(ix+21)
        ld b,(ix+16)
        ld de,IMG_N
        push ix
        call tog
        pop ix
        ld l,(ix+12)
        ld h,(ix+13)
        ld b,(ix+8)
        ld de,IMG_O
        call tog
        jp paint

; post (after the mover): the figures that went out are dropped, the rest kept in order.
post:   ld a,(V_SKIP)
        or a
        ret nz
        ld a,(V_N)
        or a
        ret z
        ld b,a
        ld hl,LIVE
        ld de,LIVE
        ld c,0
po_l:   push hl
        pop ix
        ld a,(ix+5)
        or a
        jr nz,po_d
        push bc
        ld bc,8
        ldir
        pop bc
        inc c
        jr po_n
po_d:   ld a,(V_FROM)          ; repaint from the first entry that moves down
        cp c
        jr c,po_k
        ld a,c
        ld (V_FROM),a
po_k:   ld a,l
        add a,8
        ld l,a
po_n:   djnz po_l
        ld a,c
        ld (V_N),a
        jp paint

; ---- local.room.clear: LD HL,attributes -> JP e_clr -------------------------------------------------------------
e_clr:  call save
        xor a
        ld (V_FROM),a
neg_clr:
        ld (V_N),a
hide_sprites:                   ; every sprite hidden (paint of an empty list) before the game's next screen
        call paint
        ld a,D_CLR
        call rset
        call rest
        ld hl,HW_ATTR           ; the displaced LD HL,attributes
        jp SITE_LOCAL_ROOM_WIPE

; rdimg: B rows (0 .. MAXROWS, else nothing) of 2 bytes from DE (game memory) to HL (state page): one LDIR when
; no byte lies in slot 6 (and the image does not wrap), else byte by byte.
rdimg:  ld a,b
        or a
        ret z
        cp MAXROWS+1
        ret nc
        add a,a
        ld c,a
        ld b,0
        push hl
        ld h,d
        ld l,e
        add hl,bc
        dec hl                  ; the image's last byte (carry: it wraps)
        jr c,rd_x
        ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_x
        ld a,h
        and 0xE0
        cp 0xC0
        jr z,rd_x
        pop hl
        ex de,hl
        ldir
        ret
rd_x:   pop hl
        ld b,c
rd_l:   ld a,d
        and 0xE0
        cp 0xC0
        jr z,rd_s
        ld a,(de)
rd_w:   ld (hl),a
        inc hl
        inc de
        djnz rd_l
        ret
rd_s:   ld a,(V_PG)             ; the image lies in slot 6: the game's page back for this byte
        nextreg SSLOT,a
        ld a,(de)
        nextreg SSLOT,SPAGE
        jr rd_w

; imgeq: B rows (1 or more) of 2 bytes at HL and DE -> Z if the same. A, B, HL, DE lost.
imgeq:
ie_l:   ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        djnz ie_l
        ret

; paint: list entries from V_FROM to the end on their sprites (entry p = sprites 4p .. 4p+3, so a later entry is
; in front), streamed through the attribute port; the sprites shown before after them hidden. V_FROM >= NLIVE: none.
paint:  ld a,(V_FROM)
        cp NLIVE
        ret nc
        ld e,a
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a               ; sprite 4 x V_FROM: the attribute stream starts here
        ld a,e
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld bc,LIVE
        add hl,bc
        push hl
        pop ix
        ld a,(V_N)
        sub e
        jr z,pt_h
        jr c,pt_h
        ld b,a
pt_l:   push bc
        call pent
        pop bc
        ld de,8
        add ix,de
        djnz pt_l
pt_h:   ld a,(V_N)
        add a,a
        add a,a
        ld c,a                  ; 4n: the first sprite no figure uses
        ld a,(V_HI)
        sub c
        jr z,pt_e
        jr c,pt_e
        ld b,a
        ld a,c
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        xor a
pt_hl:  out (0x57),a            ; 4 bytes, attribute 3 = 0: hidden
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz pt_hl
pt_e:   ld a,c
        ld (V_HI),a
        ld a,0xFF
        ld (V_FROM),a
        ret

; pent: figure IX on the next 4 sprites of the stream: 2 x 2 blocks of 16 x 16 at (x - 1, y - 1).
pent:   ld a,(ix+3)
        add a,a
        add a,a
        ld d,a                  ; the image's first 4-bit pattern
        ld a,(ix+4)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(ix+0)
        add a,31
        ld l,a
        ld a,0
        adc a,0
        or e
        ld h,a                  ; attribute 2: palette offset, X bit 8
        ld a,(ix+1)
        add a,31
        ld b,a
        push hl
        call spr
        call x16
        call spr
        pop hl
        ld a,b
        add a,16
        ld b,a
        call spr
        call x16
spr:    ld a,l                  ; one sprite: X, Y, attribute 2, visible + 5th byte + pattern, 4-bit + N6
        out (0x57),a
        ld a,b
        out (0x57),a
        ld a,h
        out (0x57),a
        ld a,d
        srl a
        or 0xC0
        out (0x57),a
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        out (0x57),a
        inc d
        ret
x16:    ld a,l
        add a,16
        ld l,a
        ret nc
        inc h
        ret

v_outl: db 0xFF                 ; the outline option: 0xFF on (default), 0 = `No figure outlines`
rom_end:

; ---- the state page's own code (Next page SPAGE, seen at slot 6 while a hook runs; built into the page) ---------
        ORG PCODE
; tog: the side at place HL (L = x, H = y), B rows, image DE (state page) toggles its figure.
tog:    ld a,b
        or a
        ret z
        cp MAXROWS+1
        jr c,tg_s
        ld hl,V_BIG
        inc (hl)
        ret
tg_s:   ld a,(V_N)
        or a
        jr z,tg_add
        ld c,a
        ld ix,LIVE
tg_f:   ld a,(ix+5)
        or a
        jr nz,tg_n
        ld a,(ix+0)
        cp l
        jr nz,tg_n
        ld a,(ix+1)
        cp h
        jr nz,tg_n
        ld a,(ix+2)
        cp b
        jr nz,tg_n
        push hl
        push de
        push bc
        ld a,(ix+3)
        call cptr
        call imgeq
        pop bc
        pop de
        pop hl
neg_find:
        jr nz,tg_n
        ld (ix+5),1             ; goes out at the exit
        ret
tg_n:   push de
        ld de,8
        add ix,de
        pop de
        dec c
        jr nz,tg_f
tg_add: push hl                 ; an empty image shows nothing (never in the list, so it matched nothing)
        ld h,d
        ld l,e
        ld c,b
        sla c
        xor a
tg_z:   or (hl)
        inc hl
        dec c
        jr nz,tg_z
        pop hl
        or a
        ret z
        ld a,(V_N)
        cp NLIVE
        jr c,tg_r
        ld hl,V_OVF
        inc (hl)
        ret
tg_r:   push de
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld ix,LIVE
        add ix,de
        pop de
        ld (ix+0),l
        ld (ix+1),h
        ld (ix+2),b
        ld (ix+5),0
        ld a,(V_FROM)          ; repaint from the new entry
        cp NLIVE
        jr c,tg_c
        ld a,(V_N)
        ld (V_FROM),a
tg_c:   call cell
        ld c,a
neg_ink:
        and 7
        bit 6,c
        jr z,tg_b
        or 8
tg_b:   ld (ix+4),a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        ld c,a
        call cget
        ld (ix+3),a
        ld hl,V_N
        inc (hl)
        ret

; front: the shown figure at place HL, B rows, image DE (both sides the same: drawn again) moves to the end of the
; list (the latest draw is in front); paint repaints from its old entry. Nothing if it is last or not shown.
front:  ld a,(V_N)
        cp 2
        ret c
        ld c,a
        ld ix,LIVE
        xor a
        ld (V_I),a
fr_f:   ld a,(ix+5)
        or a
        jr nz,fr_n
        ld a,(ix+0)
        cp l
        jr nz,fr_n
        ld a,(ix+1)
        cp h
        jr nz,fr_n
        ld a,(ix+2)
        cp b
        jr nz,fr_n
        push hl
        push de
        push bc
        ld a,(ix+3)
        call cptr
        call imgeq
        pop bc
        pop de
        pop hl
neg_front:
        jr z,fr_y
fr_n:   push de
        ld de,8
        add ix,de
        pop de
        ld a,(V_I)
        inc a
        ld (V_I),a
        dec c
        jr nz,fr_f
        ret
fr_y:   dec c                   ; the entries after it
        ret z
        push ix
        pop hl
        ld de,TMP
        ld b,0
        push bc
        ld c,8
        ldir                    ; the entry kept; HL = the next one
        pop bc
        push ix
        pop de
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a
        ldir                    ; the later entries one place down; DE = the last entry
        ld hl,TMP
        ld c,8
        ldir
        ld a,(V_I)
        ld (V_FROM),a
        ret

; cell: the colour cell under the figure's middle (x + 8, y + rows / 2; bottom row 23 at most) -> A.
cell:   push hl
        push de
        ld a,l
        add a,8
        rrca
        rrca
        rrca
        and 31
        ld e,a
        ld a,b
        srl a
        add a,h
        jr c,ce_c
        cp 192
        jr c,ce_o
ce_c:   ld a,191
ce_o:   and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld d,0
        add hl,de
        ld de,HW_ATTR
        add hl,de
        ld a,(hl)
        pop de
        pop hl
        ret

; cptr: cache entry A -> HL its image bytes. Only HL and F change.
cptr:   push de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,CACHE+2
        add hl,de
        pop de
        ret

; cget: image DE, B rows, C paper -> A the cache entry holding its patterns (built on a miss). IX kept.
cget:   ld iy,CACHE
        xor a
cg_l:   ld (V_K),a
        ld a,(iy+0)
        cp b
        jr nz,cg_n
        ld a,(iy+1)
        cp c
        jr nz,cg_n
        push bc
        push de
        push iy
        pop hl
        inc hl
        inc hl
        call imgeq
        pop de
        pop bc
neg_cache:
        jr nz,cg_n
        ld a,(V_K)
        ret
cg_n:   push de
        ld de,64
        add iy,de
        pop de
        ld a,(V_K)
        inc a
        cp NCACHE
        jr nz,cg_l
        ld a,(V_RR)             ; a miss: the next entry no shown figure uses
cg_v:   and NCACHE-1
        call inuse
        jr nc,cg_f
        inc a
        jr cg_v
cg_f:   ld (V_K),a
        inc a
        ld (V_RR),a
        ld a,(V_K)
        push bc
        push de
        call cptr
        dec hl
        ld (hl),c
        dec hl
        ld (hl),b
        inc hl
        inc hl
        ex de,hl
        ld a,b
        add a,a
        ld c,a
        ld b,0
        ldir
        pop de
        pop bc
        call build
        ld a,(V_K)
        ret

; inuse: carry if cache entry A is shown by a figure in the list. A kept.
inuse:  push bc
        push hl
        ld c,a
        ld a,(V_N)
        or a
        jr z,iu_n
        ld b,a
        ld hl,LIVE+3
iu_l:   ld a,(hl)
        cp c
        jr z,iu_y
        ld a,l
        add a,8
        ld l,a
        djnz iu_l
iu_n:   ld a,c
        pop hl
        pop bc
        or a
        ret
iu_y:   ld a,c
        pop hl
        pop bc
        scf
        ret

; build: cache entry V_K's four patterns from image DE (B rows) with paper C: pixels (x + 1, y + 1) of a 32 x 32
; square, nibble 1 = ink, 8 + paper = outline, 0 = clear. IX kept.
build:  push ix
        push bc
        ld hl,BUF_I
        ld b,102
        xor a
bd_c:   ld (hl),a
        inc hl
        djnz bd_c
        pop bc
        push bc
        ld hl,BUF_I+6           ; row -1 and row 0 stay clear: image row 0 is pattern row 1
        ex de,hl
bd_i:   ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        srl a
        ld (de),a
        inc de
        ld a,c
        rra
        ld (de),a
        inc de
        ld a,0
        rra
        ld (de),a
        inc de
        djnz bd_i
        ld ix,BUF_I+3
        ld iy,BUF_M
        ld b,32
bd_m:   ld a,(ix-3)             ; v = rows above, at and below; the outline square = v | v << 1 | v >> 1
        or (ix+0)
        or (ix+3)
        ld d,a
        ld a,(ix-2)
        or (ix+1)
        or (ix+4)
        ld e,a
        ld a,(ix-1)
        or (ix+2)
        or (ix+5)
        ld c,a
        ld h,d
        ld l,e
        sla a
        rl l
        rl h
        or c
        ld c,a
        ld a,l
        or e
        ld e,a
        ld a,h
        or d
        ld d,a
        ld h,d
        ld l,e
        ld a,c
        srl h
        rr l
        rra
        or c
        ld (iy+2),a
        ld a,l
        or e
        ld (iy+1),a
        ld a,h
        or d
        ld (iy+0),a
        ld de,3
        add ix,de
        add iy,de
        dec b
        jp nz,bd_m
        pop bc
        ld a,(v_outl)           ; K = the outline nibble 8 + paper in both halves, 0 with the option off
        or a
        jr z,bd_o
        ld a,c
        or 8
        ld l,a
        add a,a
        add a,a
        add a,a
        add a,a
        or l
bd_o:   ld (e8_k0+1),a
        ld (e8_k1+1),a
        ld (e8_k2+1),a
        ld (e8_k3+1),a
        ld a,(V_K)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld ix,BUF_I+3
        ld iy,BUF_M
        call q_l
        ld ix,BUF_I+3
        ld iy,BUF_M
        call q_r
        push ix
        push iy
        call q_l
        pop iy
        pop ix
        call q_r
        pop ix
        ret

q_l:    ld b,16
ql_l:   push bc
        ld c,(ix+0)
        ld e,(iy+0)
        call emit8
        ld c,(ix+1)
        ld e,(iy+1)
        call emit8
        ld de,3
        add ix,de
        add iy,de
        pop bc
        djnz ql_l
        ret
q_r:    ld b,16
qr_l:   push bc
        ld c,(ix+2)
        ld e,(iy+2)
        call emit8
        xor a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ld de,3
        add ix,de
        add iy,de
        pop bc
        djnz qr_l
        ret

; emit8: C = 8 figure pixels, E = 8 outline-square pixels (the figure's too) -> 4 pattern bytes, from two tables:
; T1 (the figure's pixels as ink nibbles 1) or (TF (the outline-only pixels as nibbles 0xF) and K (8 + paper in both
; nibbles, set by build)). Byte j is table page j. A, DE, HL lost.
emit8:  ld a,c
        or e
        jr nz,e8_g
        out (PATP),a            ; 8 clear pixels (most of a figure's square)
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ret
e8_g:   ld a,c
        cpl
        and e
        ld e,a                  ; the outline-only pixels
        ld d,TF>>8
        ld l,c
        ld h,T1>>8
        ld a,(de)
e8_k0:  and 0
neg_pix:
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
e8_k1:  and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
e8_k2:  and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
e8_k3:  and 0
        or (hl)
        out (PATP),a
        ret

page_end:

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld d,0                  ; palette offset d: ink d & 7, BRIGHT d >> 3
st_o:   xor a
        nextreg 0x41,a          ; index 0: clear
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 1: the ink
        ld b,6
st_z:   xor a
        nextreg 0x41,a
        djnz st_z
        ld e,0
st_p:   ld a,e
        call col
        nextreg 0x41,a          ; index 8 + paper: the outline
        inc e
        ld a,e
        cp 8
        jr nz,st_p
        inc d
        ld a,d
        cp 16
        jr nz,st_o
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, sprite 127 on top
        ret
col:    push hl                 ; A = Spectrum colour 0-7, D bit 3 = BRIGHT -> A = the Next colour
        ld hl,colours
        bit 3,d
        jr z,cl_n
        ld hl,colours+8
cl_n:   add a,l
        ld l,a
        jr nc,cl_k
        inc h
cl_k:   ld a,(hl)
        pop hl
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sf_rom.bin",e_mv,rom_end-e_mv
        SAVEBIN "sf_setup.bin",setup,setup_end-setup
        SAVEBIN "sf_page.bin",PCODE,page_end-PCODE

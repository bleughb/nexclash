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
; is mapped; before each exit, rset sets V_RS = that R + a constant delta (bit 7 kept), so that R at the hook's return
; point is the original's. Every path from the site to save's LD A,R and from the exit's LD R,A to the return point is
; straight-line code: the deltas are constants (the verify compares R at every hook return).
; M1 counts: the site's JP, the entry (speed read, 28 MHz) and save up to its LD A,R: 41 (mv_back from its first
; instruction: 30; the mover's RET the original runs too); the exit from its LD R,A to the jump: 18 (e_mv), 20 (the others).
D_MV1   EQU (4-41-18)&0x7F      ; not-address: to the mover body: the original's LD A,L / DEC A / RLC A (4)
D_MV2   EQU (0-30-20)&0x7F      ; not-address: to the caller (the original's own RET is the mover's)
D_CLR   EQU (1-41-20)&0x7F      ; not-address: to the room clear's body: the original's LD HL,nn (1)
; pace window (card patch.pace-limiter): the mover body runs at 28 MHz inside a window opened at e_mv and waited out
; at mv_back's end to the original's time for the call (target: the model of its T in games/sir_fred.md, exact on the
; replays), less the build's own time outside the window
HLIB_V_PACE EQU ST+0xC0         ; not-address: 26 bytes of the pace library's state (zero at start)
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K timing
        DEFINE HLIB_PACE_LEAN
T_OUT   EQU 78                  ; not-address: T at 3.5 MHz outside the window (entry, exit) less half a line (the
                                ; window's start lies anywhere in its first line)
V_SPD   EQU ST+0xE0             ; not-address: the caller's speed (e_mv's entry), for mv_back's exit
V_TGT   EQU ST+0xE1             ; not-address: 2 bytes: the window's target, 1/16 lines
V_BC    EQU ST+0xE6             ; not-address: build: pattern rows left in this colour row (+1)
V_BR    EQU ST+0xE7             ; not-address: build: the colour row of the pattern row
V_NR    EQU ST+0xEB             ; not-address: gkey: colour rows the square covers
V_NC    EQU ST+0xEC             ; not-address: gkey: colour columns the square covers
V_C0    EQU ST+0xED             ; not-address: gkey: the first column (signed)
V_R0    EQU ST+0xEE             ; not-address: gkey: the first row (signed)
V_RU    EQU ST+0xEF             ; not-address: gkey: 1 = every covered row one paper
V_CU    EQU ST+0xF0             ; not-address: gkey: 1 = every covered column one paper
V_AX    EQU ST+0xF1             ; not-address: gkey: (x - 1) & 7
V_AY    EQU ST+0xF2             ; not-address: gkey: (y - 1) & 7
KTAB    EQU ST+0x900            ; not-address: build: 5 colour rows x 3 byte columns x 4 pattern-byte masks (8 + paper)
V_KEY   EQU ST+0x940            ; not-address: 22 bytes: the pattern key: (x - 1) & 7 | (y - 1) & 7 << 3, then the
                                ; papers of 5 x 4 colour cells from the square's first (row by row), 0 pad
V_MSK   EQU ST+0x958            ; not-address: build: 4 nibble masks, the left cell's pixels of a byte column
KEYS    EQU ST+0x1C00           ; not-address: NCACHE x 32: each cache entry's key (V_KEY's 22 bytes)
TMP     EQU ST+0x50             ; not-address: one list entry in work (front), after LIVE's NLIVE x 8
T1      EQU ST+0x1400           ; not-address: 4 x 256: figure byte -> pattern byte j, ink nibbles 1 (Patch fills it)
TF      EQU ST+0x1800           ; not-address: 4 x 256: outline byte -> pattern byte j, nibbles 0xF (masked by K)
LIVE    EQU ST+0x10             ; not-address: NLIVE x 8: x, y, rows, cache, palette offset, leaving
IMG_N   EQU ST+0x60             ; not-address: the drawn side's image (48 bytes)
IMG_O   EQU ST+0x90             ; not-address: the other side's image
CACHE   EQU ST+0x100            ; not-address: NCACHE x 64: rows (0 = empty), 0, 48 image bytes (its key in KEYS)
BUF_I   EQU ST+0xA00            ; not-address: 34 rows x 3: the figure's pixels, rows -1 .. 32
PCODE   EQU ST+0xAD0            ; not-address: the page's code
BUF_M   EQU ST+0xA70            ; not-address: 32 rows x 3: the outline square (the figure's pixels and their ring)

        ORG 0x386E
; Every hook: ENTER (A, F, B, C kept; the caller's speed read, then 28 MHz: only these first instructions run at the
; caller's clock), save; the exit (HOOK_EXIT) puts every register back, the caller's speed last.
        MACRO ENTER
        push af
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)                ; NextReg 7: bits 1:0 the caller's programmed speed (card patch.restore-speed)
        nextreg 7,3
        pop bc
        and 3
        push af
        call save
        ENDM
; HOOK_EXIT: the game's page at slot 6, R as rset left it, every register but A and F (the speed word and AF stay on
; the stack for the hook's own last instructions).
        MACRO HOOK_EXIT
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected again, as every hook leaves it
        pop af
        ld (V_RT),a
        ld a,(V_RS)
        ld r,a
        ld a,(V_RT)
        nextreg SSLOT,a
        pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop hl
        ENDM
; ---- local.mover.entry: LD A,L / DEC A / RLC A -> JP e_mv / NOP --------------------------------------------
; stack after save: +0 slot page, +2 IY, +4 IX, +6 BC', +8 DE', +10 HL', +12 DE, +14 BC, +16 HL, +18 speed (A = +19),
; +20 AF, +22 the mover's caller. The body runs on the game's own stack (SP as the original's, so an interrupt lands at
; the same place) and at 28 MHz inside the pace window: the caller's return slot holds mv_back while it runs, and
; mv_back puts the caller back in that slot, waits the window out and puts the caller's speed back.
e_mv:   ENTER
        call hlib_pace_open
        ld ix,0
        add ix,sp
        ld a,(ix+19)
        ld (V_SPD),a
        ld l,(ix+22)            ; before pre (pre's paint and toggles move IX)
        ld h,(ix+23)
        ld (V_RET),hl
        ld hl,mv_back
        ld (ix+22),l
        ld (ix+23),h
        call target
        call pre
        ld ix,0
        add ix,sp
        ld a,(ix+16)            ; the displaced LD A,L / DEC A / RLC A, into the frame's AF
        dec a
        rlc a
        push af
        pop hl
        ld (ix+20),l
        ld (ix+21),h
        ld a,D_MV1
        call rset
        HOOK_EXIT
        pop af                  ; the speed word: the body runs at 28 MHz (mv_back puts the speed back)
        pop af
        jp SITE_LOCAL_MOVER_BODY
mv_back:                        ; the mover's RET comes here (28 MHz); the caller's slot (just popped) is written again
        dec sp
        dec sp
        push af
        push af
        call save
        ld ix,0
        add ix,sp
        ld hl,(V_RET)
        ld (ix+22),l
        ld (ix+23),h
        ld a,(V_SPD)
        ld (ix+19),a
        call post
        ld hl,(V_TGT)           ; the window waited out to the original's time for the call
        ld a,(V_SPD)
        call hlib_pace_wait
        ld a,D_MV2
        call rset
        ld bc,HW_PORT_NEXT_REG_SELECT
neg_sel:
        ld a,7
        out (c),a               ; NextReg 7 selected again, as every hook leaves it
        pop af
        ld (V_RT),a
        ld a,(V_RS)
neg_r:  ld r,a
        ld a,(V_RT)
        nextreg SSLOT,a
        pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop hl
        pop af
neg_spd:
        nextreg 7,a
        pop af
        ret
; save: every register but A, F (ENTER pushed them and the speed), then the state page at slot 6 and R read.
save:   ex (sp),hl
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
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

; pre: both sides' images into the state page, then each side toggles its figure; new figures shown.
pre:    xor a
        ld (V_SKIP),a
        ld e,(ix+12)
        ld d,(ix+13)
        ld b,(ix+14)
        ld hl,IMG_N
        call rdimg
        ld e,(ix+8)
        ld d,(ix+9)
        ld b,(ix+6)
        ld hl,IMG_O
        call rdimg
        ld a,(ix+14)            ; the same figure on both sides: the XOR leaves the screen as it was
        or a
        jr z,pre_t
        cp (ix+6)
        jr nz,pre_t
        cp MAXROWS+1
        jr nc,pre_t
        ld a,(ix+16)
        cp (ix+10)
        jr nz,pre_t
        ld a,(ix+17)
        cp (ix+11)
        jr nz,pre_t
        ld b,(ix+14)
        ld hl,IMG_N
        ld de,IMG_O
        call imgeq
        jr nz,pre_t
        ld a,1
        ld (V_SKIP),a
        ld l,(ix+16)            ; drawn again where it is: still the latest draw, so it comes to the front
        ld h,(ix+17)
        ld b,(ix+14)
        ld de,IMG_N
        call front
        jp paint
pre_t:  ld l,(ix+16)
        ld h,(ix+17)
        ld b,(ix+14)
        ld de,IMG_N
        push ix
        call tog
        pop ix
        ld l,(ix+10)
        ld h,(ix+11)
        ld b,(ix+6)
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
e_clr:  ENTER
        xor a
        ld (V_FROM),a
neg_clr:
        ld (V_N),a
hide_sprites:                   ; every sprite hidden (paint of an empty list) before the game's next screen
        call paint
        ld ix,0
        add ix,sp
        ld (ix+16),HW_ATTR & 0xFF       ; the displaced LD HL,attributes, into the frame's HL
        ld (ix+17),HW_ATTR >> 8
        ld a,D_CLR
        call rset
        HOOK_EXIT
        pop af
        nextreg 7,a
        pop af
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
        call gkey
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

; cget: image DE, B rows, key V_KEY -> A the cache entry holding its patterns (built on a miss). IX kept.
cget:   ld iy,CACHE
        xor a
cg_l:   ld (V_K),a
        ld a,(iy+0)
        cp b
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
        push bc
        push de
        ld a,(V_K)
        call kptr
        ld de,V_KEY
        ld b,11
        call imgeq              ; the key: alignment and the papers under the square
        pop de
        pop bc
neg_key:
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
        push bc
        push de
        ld a,(V_K)
        call kptr
        ex de,hl
        ld hl,V_KEY
        ld bc,22
        ldir                    ; the entry's key
        pop de
        pop bc
        push bc
        push de
        ld a,(V_K)
        call cptr
        dec hl
        ld (hl),0
        dec hl
        ld (hl),b
        inc hl
        inc hl
        ex de,hl
        ld a,b
        add a,a
        ld c,a
        ld b,0
        ldir                    ; rows and the image
        pop de
        pop bc
        call build
        ld a,(V_K)
        ret

; kptr: cache entry A -> HL its key in KEYS. Only HL and F change.
kptr:   push de
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,KEYS
        add hl,de
        pop de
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

; build: cache entry V_K's four patterns from image DE (B rows) and key V_KEY: pixels (x + 1, y + 1) of a 32 x 32
; square, nibble 1 = ink, 8 + paper = outline (the paper of the 8 x 8 colour cell the pixel lies in), 0 = clear. IX kept.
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
        call ktab               ; the outline masks per colour row and byte column
        ld a,(V_K)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld ix,BUF_I+3
        ld iy,BUF_M
        xor a
        call pinit
        call q_l
        ld ix,BUF_I+3
        ld iy,BUF_M
        xor a
        call pinit
        call q_r
        push ix
        push iy
        ld a,16
        call pinit
        call q_l
        pop iy
        pop ix
        ld a,16
        call pinit
        call q_r
        pop ix
        ret

q_l:    ld b,16
ql_l:   push bc
        call bstep
        ld c,(ix+0)
        ld e,(iy+0)
        call emit_a
        ld c,(ix+1)
        ld e,(iy+1)
        call emit_b
        ld de,3
        add ix,de
        add iy,de
        pop bc
        djnz ql_l
        ret
q_r:    ld b,16
qr_l:   push bc
        call bstep
        ld c,(ix+2)
        ld e,(iy+2)
        call emit_c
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

; pinit: A = the first pattern row of a pass -> its colour row's masks in the emitters, V_BC / V_BR for bstep.
pinit:  ld c,a
        ld a,(V_KEY)
        rrca
        rrca
        rrca
        and 7                   ; the key's (y - 1) & 7
        add a,c
        ld c,a
        and 7
        ld b,a
        ld a,9
        sub b
        ld (V_BC),a             ; the pass's rows in this colour row, + 1
        ld a,c
        rrca
        rrca
        rrca
        and 0x1F
        ld (V_BR),a
        jr ldk
; bstep: before each pattern row: at a colour row's end, the next row's masks.
bstep:  ld hl,V_BC
        dec (hl)
        ret nz
        ld (hl),8
        ld a,(V_BR)
        inc a
        ld (V_BR),a
; ldk: A = colour row 0 .. 4 -> its 12 masks into the three emitters' immediates.
ldk:    ld l,a
        add a,a
        add a,l
        add a,a
        add a,a
        ld l,a
        ld h,KTAB>>8            ; KTAB is page-aligned
        ld a,(hl)
        ld (ea_k0+1),a
        inc l
        ld a,(hl)
        ld (ea_k1+1),a
        inc l
        ld a,(hl)
        ld (ea_k2+1),a
        inc l
        ld a,(hl)
        ld (ea_k3+1),a
        inc l
        ld a,(hl)
        ld (eb_k0+1),a
        inc l
        ld a,(hl)
        ld (eb_k1+1),a
        inc l
        ld a,(hl)
        ld (eb_k2+1),a
        inc l
        ld a,(hl)
        ld (eb_k3+1),a
        inc l
        ld a,(hl)
        ld (ec_k0+1),a
        inc l
        ld a,(hl)
        ld (ec_k1+1),a
        inc l
        ld a,(hl)
        ld (ec_k2+1),a
        inc l
        ld a,(hl)
        ld (ec_k3+1),a
        ret

; ktab: KTAB from V_KEY: for colour row r and byte column g, byte j's mask = its left pixel's nibble from the cell
; it lies in (column g while 2j + (x - 1) & 7 < 8, else g + 1), the right pixel's the same; 8 + paper in that nibble
; (0 with the outline option off). AF, BC, DE, HL, IY lost.
ktab:   ld a,(V_KEY)
        and 7
        ld c,a                  ; (x - 1) & 7
        ld hl,V_MSK
        ld b,0
kt_m:   ld e,0
        ld a,b
        add a,c
        cp 8
        jr nc,kt_1
        ld e,0xF0
kt_1:   ld a,b
        inc a
        add a,c
        cp 8
        jr nc,kt_2
        ld a,e
        or 0x0F
        ld e,a
kt_2:   ld (hl),e
        inc hl
        inc b
        inc b
        ld a,b
        cp 8
        jr nz,kt_m
        ld iy,V_KEY+1
        ld hl,KTAB
        ld d,15
        ld e,3
kt_l:   ld a,(iy+0)
        call kv
        ld b,a                  ; the left cell's nibbles
        ld a,(iy+1)
        call kv
        ld c,a                  ; the right cell's
        push de
        ld de,V_MSK
        REPT 4
        ld a,(de)
        and b
        ld (hl),a
        ld a,(de)
        cpl
        and c
        or (hl)
        ld (hl),a
        inc hl
        inc de
        ENDR
        pop de
        inc iy
        dec e
        jr nz,kt_n
        inc iy                  ; the row's fourth cell: only ever a right cell
        ld e,3
kt_n:   dec d
        jr nz,kt_l
        ret
; kv: A = paper -> A = 8 + paper in both nibbles, 0 with the outline option off. F lost.
kv:     push bc
        ld c,a
        ld a,(v_outl)
        or a
        jr z,kv_x
        ld a,c
        or 8
        ld c,a
        add a,a
        add a,a
        add a,a
        add a,a
        or c
kv_x:   pop bc
        ret

; emit_a / emit_b / emit_c (byte columns 0, 1, 2): C = 8 figure pixels, E = 8 outline-square pixels (the figure's
; too) -> 4 pattern bytes, from two tables: T1 (the figure's pixels as ink nibbles 1) or (TF (the outline-only pixels
; as nibbles 0xF) and the byte's mask (8 + paper of the cell each pixel lies in, set by ldk)). Byte j is table page j.
; A, DE, HL lost.
emit_a:
        ld a,c
        or e
        jr nz,ea_g
        out (PATP),a            ; 8 clear pixels (most of a figure's square)
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ret
ea_g: ld a,c
        cpl
        and e
        ld e,a                  ; the outline-only pixels
        ld d,TF>>8
        ld l,c
        ld h,T1>>8
        ld a,(de)
ea_k0: and 0
neg_pix:
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ea_k1: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ea_k2: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ea_k3: and 0
        or (hl)
        out (PATP),a
        ret

emit_b:
        ld a,c
        or e
        jr nz,eb_g
        out (PATP),a            ; 8 clear pixels (most of a figure's square)
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ret
eb_g: ld a,c
        cpl
        and e
        ld e,a                  ; the outline-only pixels
        ld d,TF>>8
        ld l,c
        ld h,T1>>8
        ld a,(de)
eb_k0: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
eb_k1: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
eb_k2: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
eb_k3: and 0
        or (hl)
        out (PATP),a
        ret

emit_c:
        ld a,c
        or e
        jr nz,ec_g
        out (PATP),a            ; 8 clear pixels (most of a figure's square)
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ret
ec_g: ld a,c
        cpl
        and e
        ld e,a                  ; the outline-only pixels
        ld d,TF>>8
        ld l,c
        ld h,T1>>8
        ld a,(de)
ec_k0: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ec_k1: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ec_k2: and 0
        or (hl)
        out (PATP),a
        inc d
        inc h
        ld a,(de)
ec_k3: and 0
        or (hl)
        out (PATP),a
        ret

; gkey: place HL (L = x, H = y), B rows -> V_KEY: the alignment of the figure's square to the colour cells and the
; papers of the cells the square's outline can lie in (clamped to the screen; cells it cannot reach 0). Keys that
; give the same patterns are made equal: one paper everywhere -> alignment 0; one paper a row -> x alignment 0;
; one paper a column -> y alignment 0. All 0 with the outline option off. B, DE, HL, IX kept.
gkey:   push hl
        push de
        push bc
        push iy
        ld iy,V_KEY
        ld a,(v_outl)
        or a
        jr nz,gk_on
        ld b,22
gk_z:   ld (iy+0),a
        inc iy
        djnz gk_z
        jp gk_x
gk_on:  ld a,l
        dec a
        and 7
        ld (V_AX),a
        add a,17
        rrca
        rrca
        rrca
        and 7
        inc a
        ld (V_NC),a             ; colour columns the square's 18 outline columns reach
        ld a,h
        dec a
        and 7
        ld (V_AY),a
        ld c,a
        ld a,b
        add a,c
        inc a
        rrca
        rrca
        rrca
        and 7
        inc a
        ld (V_NR),a             ; colour rows its rows + 2 outline rows reach
        ld a,l
        add a,7
        rra
        srl a
        srl a
        dec a
        ld (V_C0),a             ; (x - 1) >> 3, -1 for x = 0
        ld a,h
        add a,7
        rra
        srl a
        srl a
        dec a
        ld (V_R0),a
        ld a,(V_AY)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_AX)
        or c
        ld (iy+0),a
        ld (iy+21),0
        inc iy
        ld a,(V_R0)
        ld d,a
        ld b,0
gk_r:   ld a,(V_C0)
        ld e,a
        ld c,0
gk_c:   ld a,(V_NR)
        dec a
        cp b
        jr c,gk_0
        ld a,(V_NC)
        dec a
        cp c
        jr c,gk_0
        call gpap
        jr gk_s
gk_0:   xor a
gk_s:   ld (iy+0),a
        inc iy
        inc e
        inc c
        ld a,c
        cp 4
        jr nz,gk_c
        inc d
        inc b
        ld a,b
        cp 5
        jr nz,gk_r
        ld a,1                  ; the shapes of the papers
        ld (V_RU),a
        ld (V_CU),a
        ld hl,V_KEY+1
        ld a,(V_NR)
        ld b,a
gu_r:   push hl
        ld a,(V_NC)
        ld c,a
        ld e,(hl)
gu_c:   ld a,(hl)
        cp e
        jr z,gu_k
        xor a
        ld (V_RU),a
gu_k:   inc hl
        dec c
        jr nz,gu_c
        pop hl
        ld de,4
        add hl,de
        djnz gu_r
        ld hl,V_KEY+1
        ld a,(V_NC)
        ld c,a
gv_c:   push hl
        ld a,(V_NR)
        ld b,a
        ld e,(hl)
gv_r:   ld a,(hl)
        cp e
        jr z,gv_k
        xor a
        ld (V_CU),a
gv_k:   push de
        ld de,4
        add hl,de
        pop de
        djnz gv_r
        pop hl
        inc hl
        dec c
        jr nz,gv_c
        ld a,(V_RU)
        ld c,a
        ld a,(V_CU)
        and c
        jr nz,gn_a
        ld a,c
        or a
        jr nz,gn_r
        ld a,(V_CU)
        or a
        jr nz,gn_c
        jr gk_x
gn_a:   ld hl,V_KEY+1           ; one paper: every cell, no alignment
        ld a,(hl)
        ld b,20
ga_l:   ld (hl),a
        inc hl
        djnz ga_l
        xor a
        ld (V_KEY),a
        jr gk_x
gn_r:   ld a,(V_KEY)            ; one paper a row: each covered row's across, no x alignment
        and 0x38
        ld (V_KEY),a
        ld hl,V_KEY+1
        ld a,(V_NR)
        ld b,a
gr_l:   ld a,(hl)
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        djnz gr_l
        jr gk_x
gn_c:   ld a,(V_KEY)            ; one paper a column: each covered column's down, no y alignment
        and 7
        ld (V_KEY),a
        ld hl,V_KEY+1
        ld a,(V_NC)
        ld c,a
        ld de,4
gc_l:   push hl
        ld a,(hl)
        ld b,5
gc_r:   ld (hl),a
        add hl,de
        djnz gc_r
        pop hl
        inc hl
        dec c
        jr nz,gc_l
gk_x:   pop iy
        pop bc
        pop de
        pop hl
        ret
; gpap: D = colour row, E = colour column (signed; clamped to the screen) -> A = that cell's paper. HL lost.
gpap:   ld a,d
        bit 7,a
        jr z,gp_1
        xor a
gp_1:   cp 24
        jr c,gp_2
        ld a,23
gp_2:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        bit 7,a
        jr z,gp_3
        xor a
gp_3:   cp 32
        jr c,gp_4
        ld a,31
gp_4:   or l
        ld l,a
        ld a,h
        add a,HW_ATTR>>8
        ld h,a
        ld a,(hl)
        rrca
        rrca
        rrca
        and 7
        ret

; target: IX = the mover's frame -> V_TGT = the original body's T for this call (the model in games/sir_fred.md,
; exact on the replays) less T_OUT, in 1/16 lines (T / 14). AF, BC, DE, HL lost.
target: ld a,(ix+16)            ; the main side: x = L, y = H, rows = C
        ld c,(ix+17)
        ld b,(ix+14)
        ld de,277
        ld hl,257
        call ts
        push hl
        ld a,(ix+10)            ; the other side: L', H', C'
        ld c,(ix+11)
        ld b,(ix+6)
        ld de,262
        ld hl,252
        call ts
        pop de
        add hl,de
        ld de,423-T_OUT
        add hl,de
        ld a,(ix+14)            ; less 65 a row both sides run together
        cp (ix+6)
        jr c,tg_mn
        ld a,(ix+6)
tg_mn:  or a
        jr z,tg_dv
        ld b,a
        ld de,65
tg_sb:  or a
        sbc hl,de
        djnz tg_sb
tg_dv:  xor a                   ; HL / 14
        ld b,16
tg_dl:  add hl,hl
        rla
        cp 14
        jr c,tg_dn
        sub 14
        inc l
tg_dn:  djnz tg_dl
        ld (V_TGT),hl
        ret
; ts: A = x, C = y, B = rows, DE = the row's T base ((x - 1) & 7 < 7), HL = the row's T for (x - 1) & 7 = 7 -> HL =
; the side's T: 12 (14) + a row's T a row, + 39 a row that starts a character row (20 one that starts a third).
ts:     dec a
        and 7
        cp 7
        jr z,ts_7
        neg
        add a,7
        ld l,a
        ld h,0
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex (sp),hl
        ex de,hl
        or a
        sbc hl,de
        pop de
        add hl,de
        ex de,hl                ; DE = base + 15 x (7 - s)
        ld hl,12
        jr ts_m
ts_7:   ex de,hl
        ld hl,14
ts_m:   ld a,b
        or a
        ret z
ts_l:   add hl,de
        inc c
        ld a,c
        and 7
        jr nz,ts_n
        push de
        ld de,39
        ld a,c
        and 0x3F
        jr nz,ts_a
        ld e,20
ts_a:   add hl,de
        pop de
ts_n:   djnz ts_l
        ret

        INCLUDE "lib/hlib_pace.asm"

page_end:
        SAVEBIN "sf_page.bin",PCODE,page_end-PCODE   ; here: the setup below shares its addresses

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
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected, as every hook leaves it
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

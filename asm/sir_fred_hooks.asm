; Sir Fred (Made in Spain, 1986, 48K) - every figure a hardware sprite over the game's own XOR pixels
; (patch.xor-overlay-keep-ula). Facts: games/sir_fred.md; sites: docs/sites/sir_fred.json.
;
; One routine moves every figure: local.mover.entry XORs a graphic on (DE at HL, C rows of 2 bytes) and another off
; (DE' at HL', C'), the hero included (local.hero.draw falls into it). Each side toggles a figure exactly as the XOR
; toggles its pixels: a figure is keyed by (place, rows, image bytes); a side whose key is in the list takes it out,
; any other side puts it in. One switch a figure: the game's pixels and the sprites change together, inside one call, with
; the beam off the rows of every figure that changes (bwait), so no displayed frame shows a part of a move. Calls that belong
; to one move (HOLDC below: the swimmer's two halves, a creature taken off and put on, a fighter and his sword) wait for the
; last of them: until then a copy of the game's body runs on an empty image (the screen keeps the old figure; registers, R,
; time and variables as the original's), and the last call XORs the kept sides and shows the new sprites. Each figure: 4 sprites of
; 16 x 16 (4-bit) at (x - 1, y - 1). Colours are fixed per figure, never read from the screen (owner, 2026-12-22): the
; figure's own pixels (its body) in the palette offset of its graphic (fcol, table COLT: the hero bright yellow, on
; land and swimming; every other graphic one colour of its own), its 1-pixel gaps (its lines) in LINE_INK; wider gaps stay see-through; a 1-pixel outline in
; OUTL_INK: the pixels outside that solid shape directly above, below, left or right of it, never diagonal (option
; byte v_outl, the shared NXC option `No figure outlines` clears it). The list is in
; draw order: a later figure takes higher sprites (sprite 127 on top), and a figure drawn again where it is (both
; sides the same) comes to the front. Patterns: a cache of 32 images (4 patterns
; each) keyed by (rows, image, the swimmer's seam); a miss builds the image at 28 MHz.
; The room clear (local.room.clear) and the whole screen's (local.screen.wipe) hide every sprite and empty the list: the room draw that follows overwrites
; every figure without the mover. State: Next page SPAGE at slot 6 while a hook runs (the ROM's IM 1 handler never
; touches slot 6; an image the game keeps in slot 6 is read with the game's page put back for each byte).
; All hooks: alt ROM image 1, the stack only, 28 MHz inside, the caller's speed back on the way out.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

LINE_INK EQU 0                 ; not-address: the lines' colour (0-7, + 8 BRIGHT): black, as the original's gaps
OUTL_INK EQU 0                 ; not-address: the outline's colour (0-7, + 8 BRIGHT): black, the contrast that parts the hero from the scenery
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
D_END   EQU (2-45-20)&0x7F      ; not-address: past local.blast.done / local.curtain.line: 2 displaced, 4 more before ENTER
D_CLR   EQU (1-44-20)&0x7F      ; not-address: to the clear's body: the original's LD HL,nn (1); 3 more before ENTER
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
V_DE    EQU ST+0xE3             ; not-address: 2 bytes: the side's graphic address (the game's DE or DE'), for fcol
V_SEAM  EQU ST+0xE5             ; not-address: 2 bytes: the swimmer's seam (seam): bit 15 - r = the left half's last pixel of row r
V_HOLD  EQU ST+0xE7             ; not-address: 1 = this call's move goes on in the next call: nothing is shown yet
V_HN    EQU ST+0xE8             ; not-address: kept sides (HELD)
V_TOP   EQU ST+0xE9             ; not-address: the first line of the figures that change (0xFF: none yet)
V_BOT   EQU ST+0xEA             ; not-address: the line after their last
V_ROWS  EQU ST+0xEB             ; not-address: rows to XOR in this switch
V_ADD   EQU ST+0xEC             ; not-address: figures this call puts in
V_ODE   EQU ST+0xED             ; not-address: 4 bytes: what a held call's DE and DE' lack at its return (own image - ZIMG)
V_CPY   EQU ST+0xF4             ; not-address: 1 = COPY is made
V_R0    EQU ST+0xF5             ; not-address: R before and after the copy's run
V_R1    EQU ST+0xF6             ; not-address: its second byte
V_S     EQU ST+0xF3             ; not-address: the sprite paint writes
V_POLL  EQU ST+0xF1             ; not-address: 2 bytes: polls left of a beam wait
HELD    EQU ST+0x1D00           ; not-address: NHELD x 64: x, y, rows, 0, 48 image bytes
NHELD   EQU 4                   ; not-address: sides kept at most (one move: 3)
V_CLP   EQU ST+0xF7             ; not-address: 1 = the patterns being built are cut to CLIP
PCODE2  EQU ST+0x1E00           ; not-address: more of the page's code
V_COV   EQU ST+0x1FF4           ; not-address: NLIVE bytes: colour cells of each figure's square the curtain has
MBUF    EQU ST+0x1FFC           ; not-address: 4 bytes: one row of cells as a pixel mask
CLIP    EQU ST+0x60             ; not-address: 32 rows x 3 (the place of IMG_N, IMG_O, idle then): 0 bits where the curtain has the cell
COLT    EQU ST+0x9A0            ; not-address: fcol's table (graphic address, palette offset), built by the engine
TMP     EQU ST+0x50             ; not-address: one list entry in work (front), after LIVE's NLIVE x 8
T1      EQU ST+0x1400           ; not-address: 4 x 256: figure byte -> pattern byte j, nibbles 1 (Patch fills them)
T2      EQU ST+0x1800           ; not-address: 4 x 256: enclosed (line) pixels -> pattern byte j, nibbles 2
COPY    EQU ST+0x1C17           ; not-address: the game's mover body, made at the first use (mkcopy): the same low bytes
BODYC   EQU COPY+SITE_LOCAL_MOVER_BODY-SITE_LOCAL_MOVER_ENTRY
LIVE    EQU ST+0x10             ; not-address: NLIVE x 8: x, y, rows, cache, palette offset, leaving, graphic address
IMG_N   EQU ST+0x60             ; not-address: the drawn side's image (48 bytes)
IMG_O   EQU ST+0x90             ; not-address: the other side's image
CACHE   EQU ST+0x100            ; not-address: NCACHE x 64: rows (0 = empty), 0, 48 image bytes, 2 bytes V_SEAM
BUF_I   EQU ST+0xA00            ; not-address: 34 rows x 3: the figure's pixels, rows -1 .. 32
SOFF    EQU 102                 ; not-address: BUF_S - BUF_I (an IX displacement)
BUF_S   EQU BUF_I+SOFF          ; not-address: 34 rows x 3: the solid shape (the figure and its 1-pixel lines)
PCODE   EQU ST+0xAD0            ; not-address: the page's code
BUF_M   EQU ST+0x900            ; not-address: 32 rows x 3: the solid shape and its 4-neighbour ring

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
        call switch             ; else the beam wait and the kept sides
        ld a,(V_HOLD)           ; the move goes on in the next call
        dec a
        jp z,held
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
mv_go:  ld hl,(V_RET)
        ld (ix+22),l
        ld (ix+23),h
        ld a,(V_SPD)
        ld (ix+19),a
        call after              ; the sprites change here, right after the game's pixels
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
        ld (V_ADD),a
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
        call hull
        ld de,IMG_N
        jp front
pre_t:  ld l,(ix+12)            ; each side's graphic address (the game's DE, DE'): its figure's colour
        ld h,(ix+13)
        ld (V_DE),hl
        ld l,(ix+16)
        ld h,(ix+17)
        ld b,(ix+14)
        call hull
        ld de,IMG_N
        push ix
        call tog
        pop ix
        ld l,(ix+8)
        ld h,(ix+9)
        ld (V_DE),hl
        ld l,(ix+10)
        ld h,(ix+11)
        ld b,(ix+6)
        call hull
        ld de,IMG_O
        jp tog
; hull: the rows of a side at HL, B rows, counted among those that change (V_TOP, V_BOT). BC, DE, HL kept.
hull:   ld a,b
        or a
        ret z
        ld a,(V_TOP)
        cp h
        jr c,hu_b
        ld a,h
        ld (V_TOP),a
hu_b:   ld a,h
        add a,b
        ret c
        push hl
        ld hl,V_BOT
        cp (hl)
        jr c,hu_e
        ld (hl),a
hu_e:   pop hl
        ret

; post (after the game's pixels changed): the figures that went out are dropped, the rest kept in order, the sprites set.
post:   ld hl,0                 ; new places: no cell of theirs is known to be the curtain's
        ld (V_COV),hl
        ld (V_COV+2),hl
        ld (V_COV+4),hl
        ld (V_COV+6),hl
        ld a,(V_N)
        or a
        jp z,paint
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

; ---- local.room.clear: LD HL,attributes -> JP e_clr; local.screen.wipe (the whole screen, before the menu):
; LD HL,screen -> JP e_wip. HL is dead at both (the displaced instruction loads it): the resume address goes on the stack.
; local.blast.done (XOR A / LD (nn),A, after the blast's cells were wiped) -> JP e_bla; local.curtain.line (LD IX,nn, before
; each line of the closing curtain) -> JP e_cur: every register lives, so the resume address goes under HL.
e_bla:  push hl
        ld hl,SITE_LOCAL_BLAST_NEXT
        ex (sp),hl
        jr cl_go
e_cur:  push hl
        ld hl,SITE_LOCAL_CURTAIN_NEXT
        ex (sp),hl
        jr cl_go
e_wip:  ld hl,SITE_LOCAL_SCREEN_WIPED
        push hl
        jr cl_go
e_clr:  ld hl,SITE_LOCAL_ROOM_WIPE
        push hl
        jr cl_go
cl_go:  ENTER
        ld ix,0
        add ix,sp
        call ended              ; -> A = the delta of R
        call rset
        HOOK_EXIT
        pop af
        nextreg 7,a
        pop af
        ret                     ; to the site's next instruction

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
; in front), lowest first: a figure that moves down the list is shown twice for a moment, never not at all. The sprites
; shown before after them hidden. V_FROM >= NLIVE: none.
paint:  ld a,(V_FROM)
        cp NLIVE
        ret nc
        ld e,a
        add a,a
        add a,a
        ld (V_S),a              ; sprite 4 x V_FROM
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
pt_hl:  nextreg 0x34,a
        nextreg 0x38,0          ; hidden
        inc a
        djnz pt_hl
pt_e:   ld a,c
        ld (V_HI),a
        ld a,0xFF
        ld (V_FROM),a
        ret

; pent: figure IX on the next 4 sprites (V_S): 2 x 2 blocks of 16 x 16 at (x - 1, y - 1).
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
spr:    ld a,(V_S)              ; one sprite: hidden while it changes (its figure is still shown by the old one), then
        nextreg 0x34,a          ; 5th byte 4-bit + N6, X, Y, attribute 2, and visible + 5th byte + pattern last
        inc a
        ld (V_S),a
        nextreg 0x38,0
        ld a,d
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,l
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,h
        nextreg 0x37,a
        ld a,d
        srl a
        or 0xC0
        nextreg 0x38,a
        inc d
        ret
x16:    ld a,l
        add a,16
        ld l,a
        ret nc
        inc h
        ret

; bwait: until the beam is off the lines V_TOP - 2 .. V_BOT and will be for the switch: V_ROWS / 6 + 6 lines (the
; sprites of a line are read a line before it). 65536 polls at most (an emulator with no line counter). IX kept.
bwait:  ld a,(V_TOP)
        inc a
        ret z                   ; nothing changes
        ld hl,0
        ld (V_POLL),hl
bw_l:   call hlib_line
        ld a,(V_ROWS)           ; HL = line - (V_TOP - 2 - time)
        srl a
        srl a
        srl a
        ld c,a
        srl a
        add a,c
        add a,8                 ; 2 lines before the first row, 6 for the sprites and the entry
        ld e,a
        ld d,0
        add hl,de
        ld a,(V_TOP)
        ld e,a
        or a
        sbc hl,de
        jr nc,bw_p
        ld de,HLIB_PACE_NL
        add hl,de
bw_p:   ld de,HLIB_PACE_NL
        or a
        sbc hl,de
        jr nc,bw_q
        add hl,de
bw_q:   ld a,(V_BOT)            ; the lines to keep off: V_BOT - V_TOP + 1 + the time before
        ld b,a
        ld a,(V_TOP)
        ld e,a
        ld a,b
        sub e
        inc a
        ld e,a
        ld d,0
        push hl
        ld a,(V_ROWS)
        srl a
        srl a
        srl a
        ld l,a
        srl a
        add a,l
        add a,8
        ld l,a
        ld h,0
        add hl,de
        ex de,hl
        pop hl
        or a
        sbc hl,de
neg_beam:
        ret nc
        ld hl,(V_POLL)
        dec hl
        ld (V_POLL),hl
        ld a,h
        or l
        jr nz,bw_l
        ret
v_outl: db 0xFF                 ; the outline option: 0xFF on (default), 0 = `No figure outlines`
rom_end:

; ---- the state page's own code (Next page SPAGE, seen at slot 6 while a hook runs; built into the page) ---------
        ORG PCODE
; HOLDC: the calls of the mover (their return addresses) after which a move goes on. 0: always, 1: when the call puts
; nothing in (the figure is only taken off; another call puts it on again), 2: only from local.person.fight, 3: as 1, but
; the pixels go at once and only the sprites stay (the game redraws scenery under him before it puts him on again).
HOLDC:  dw SITE_LOCAL_HERO_SWIMRET1
        db 0
        dw SITE_LOCAL_HERO_FIGHTRET
        db 0
        dw SITE_LOCAL_PERSON_RET
        db 2
        dw SITE_LOCAL_CREATURE_OFFRET
        db 1
        dw SITE_LOCAL_FISH_RET
        db 1
        dw SITE_LOCAL_HERO_DIVERET
        db 1
        dw SITE_LOCAL_HERO_SWIMRET2
        db 1
        dw SITE_LOCAL_ARROW_AIMRET
        db 1
        dw SITE_LOCAL_BLADE_RET
        db 1
        dw SITE_LOCAL_HERO_REDRAWRET
        db 3
        dw 0
; switch: IX = the mover's frame (after pre). A held call: its sides kept, an empty image for the game's body. Else the
; beam off the figures that change, and the kept sides' pixels; the body (this call's own sides) and the sprites follow.
switch: call holdq
        ld a,(V_HOLD)
        or a
        jr z,sw_go
        dec a
        ret nz                  ; only the sprites stay: the sprites cover what goes
        ld l,(ix+16)
        ld h,(ix+17)
        ld b,(ix+14)
        ld de,IMG_N
        call keep
        ld l,(ix+10)
        ld h,(ix+11)
        ld b,(ix+6)
        ld de,IMG_O
        call keep
        ld l,(ix+12)
        ld h,(ix+13)
        ld de,ZIMG
        or a
        sbc hl,de
        ld (V_ODE),hl
        ld (ix+12),e
        ld (ix+13),d
        ld l,(ix+8)
        ld h,(ix+9)
        or a
        sbc hl,de
        ld (V_ODE+2),hl
        ld (ix+8),e
        ld (ix+9),d
        ret
sw_go:  ld a,(ix+14)
        add a,(ix+6)
        ld hl,V_ROWS
        add a,(hl)
        ld (hl),a
        call bwait
        jp kept
; holdq: V_HOLD = 1 when the call's return address is in HOLDC and its condition holds. IX kept.
holdq:  xor a
        ld (V_HOLD),a
        ld a,(V_SKIP)
        or a
        ret nz
        ld a,(V_HN)
        cp NHELD-1
        ret nc                  ; no room for two more sides: shown now
        ld a,(ix+14)
        cp MAXROWS+1
        ret nc
        ld a,(ix+6)
        cp MAXROWS+1
        ret nc
        ld de,(V_RET)
        ld hl,HOLDC
hq_l:   ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld a,b
        or a
        ret z                   ; the end
        cp d
        jr nz,hq_l
        dec hl
        dec hl
        dec hl
        ld a,(hl)
        inc hl
        inc hl
        inc hl
        cp e
        jr nz,hq_l
        ld a,c
        or a
        jr z,hq_y
        dec a
        jr z,hq_1
        dec a
        jr z,hq_f
        ld a,(V_ADD)
        or a
        ret nz
        ld a,2
        ld (V_HOLD),a
        ret
hq_1:   ld a,(V_ADD)
        or a
        ret nz
        jr hq_y
hq_f:   ld a,(ix+24)            ; the caller's own return address
        cp SITE_LOCAL_PERSON_FIGHT & 0xFF
        ret nz
        ld a,(ix+25)
        cp SITE_LOCAL_PERSON_FIGHT >> 8
        ret nz
hq_y:
neg_hold:
        ld a,1
        ld (V_HOLD),a
        ret
; keep: a side (place HL, B rows, image DE) into HELD. IX kept.
keep:   ld a,b
        or a
        ret z
        ld a,(V_ROWS)
        add a,b
        ld (V_ROWS),a
        push de
        push hl
        ld a,(V_HN)
        inc a
        ld (V_HN),a
        dec a
        call hptr
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        inc hl
        inc hl
        ex de,hl
        pop hl
        ld bc,48
        ldir
        ret
; hptr: HL = HELD entry A. AF, HL lost.
hptr:   rrca
        rrca
        ld l,a
        ld h,HELD>>8
        ret
; mkcopy: the game's body (local.mover.entry on, 0xE0 bytes) copied into the state page, its own addresses with it.
mkcopy: ld a,(V_CPY)
        or a
        ret nz
        ld hl,SITE_LOCAL_MOVER_ENTRY
        ld de,COPY
        ld bc,0xE0              ; not-address: its length
        ldir
        ld hl,FIXC
        ld b,9
mk_l:   ld e,(hl)
        inc hl
        ld d,COPY>>8
        ld a,(de)
        add a,(COPY-SITE_LOCAL_MOVER_ENTRY)>>8
        ld (de),a
        djnz mk_l
        ld a,1
        ld (V_CPY),a
        ret
FIXC:   db 0x25,0x28,0x38,0x3B,0x43,0x4C,0x82,0xC6,0xF0  ; not-address: where the high bytes of its 9 absolute operands lie
ZIMG:   ds 48                   ; an empty image: the copy XORs nothing
; held: a call whose move goes on (IX = the frame, the images empty): the copy of the body gives the registers, the R and
; the two operands the original leaves; then as after the game's body.
held:   call mkcopy
        ld l,(ix+10)
        ld h,(ix+11)
        ld e,(ix+8)
        ld d,(ix+9)
        ld c,(ix+6)
        ld b,(ix+7)
        exx
        ld l,(ix+16)
        ld h,(ix+17)
        ld e,(ix+12)
        ld d,(ix+13)
        ld c,(ix+14)
        ld b,(ix+15)
        ld a,r
        ld (V_R0),a
        ld a,l
        dec a
        rlc a
        call BODYC
        push af
        ld a,r
        ld (V_R1),a
        ld (ix+16),l
        ld (ix+17),h
        ld (ix+12),e
        ld (ix+13),d
        ld (ix+14),c
        ld (ix+15),b
        exx
        ld (ix+10),l
        ld (ix+11),h
        ld (ix+8),e
        ld (ix+9),d
        ld (ix+6),c
        ld (ix+7),b
        exx
        pop hl
        ld (ix+20),l
        ld (ix+21),h
        ld a,(COPY+SITE_LOCAL_MOVER_SHIFTM-SITE_LOCAL_MOVER_ENTRY)
        ld (SITE_LOCAL_MOVER_SHIFTM),a
        ld a,(COPY+SITE_LOCAL_MOVER_SHIFTS-SITE_LOCAL_MOVER_ENTRY)
        ld (SITE_LOCAL_MOVER_SHIFTS),a
        ld a,(V_R0)             ; V_RB as mv_back would read it: the site's R + 4 (displaced) + the body's M1 + 30
        ld b,a
        ld a,(V_R1)
        sub b
        ld b,a                  ; the body's M1 + 9 (the instructions round it)
        ld a,(V_RB)
        ld c,a
        add a,b
        sub 9+7
        and 0x7F
        ld b,a
        ld a,c
        and 0x80
        or b
        ld (V_RB),a
        jp mv_go
; kept: the copy of the game's own body on each kept side (place, rows, image), nothing on its other side. IX kept.
kept:   ld a,(V_HN)
        or a
        ret z
        call mkcopy
        push ix
        ld a,(V_HN)
        ld b,a
        xor a
kp_l:   push bc
        push af
        call hptr
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        inc hl
        ex de,hl                ; HL = the place, DE = the image
        exx
        ld hl,0x0101            ; not-address: a place for the empty side
        ld c,0
        exx
        ld a,l
        dec a
        rlc a
        call BODYC
        pop af
        inc a
        pop bc
        djnz kp_l
        pop ix
        ret
; after: the mover's body is done. A held call: DE and DE' as the original leaves them. Else the switch ends: figures
; out dropped, sprites set, nothing kept. IX = the frame.
after:  ld a,(V_HOLD)
        or a
        jr z,af_g
        dec a
        ret nz
        ld l,(ix+12)
        ld h,(ix+13)
        ld de,(V_ODE)
        add hl,de
        ld (ix+12),l
        ld (ix+13),h
        ld l,(ix+8)
        ld h,(ix+9)
        ld de,(V_ODE+2)
        add hl,de
        ld (ix+8),l
        ld (ix+9),h
        ret
af_g:   call post
; none: nothing kept, no rows waiting.
none:   xor a
        ld (V_HN),a
        ld (V_ROWS),a
        ld (V_BOT),a
        dec a
        ld (V_TOP),a
        ret
; flush: before the room clear: a kept move's pixels, with the beam off every shown figure. -> A = 0, V_FROM = 0.
flush:  ld a,(V_N)
        or a
        jr z,fl_n
        ld b,a
        ld ix,LIVE
fl_l:   push bc
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        call hull
        ld bc,8
        add ix,bc
        pop bc
        djnz fl_l
        call hlib_debt_open
        ld a,0xFF               ; not-address: 53 lines more: the game's own loop has blacked the figures' cells by then
        ld (V_ROWS),a
        call bwait
        ld a,(V_HN)
        or a
        jr z,fl_d
        ex af,af'
        push af
        call kept
        pop af
        ex af,af'
fl_d:   ld a,7                  ; not-address: the hook's own entry and exit, 1/16 lines
        call hlib_debt_close
fl_n:   call none
        xor a
        ld (V_FROM),a
        ret

; tog: the side at place HL (L = x, H = y), B rows, image DE (state page), graphic address V_DE toggles its figure.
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
tg_c:   call fcol               ; the figure's fixed colour (its graphic's), never the screen's
        ld (ix+4),a
        ld a,(V_DE)
        ld (ix+6),a             ; the graphic's address, kept with the entry (the verify reads it)
        ld a,(V_DE+1)
        ld (ix+7),a
        call seam
        call cget
        ld (ix+3),a
        ld hl,V_ADD
        inc (hl)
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

; fcol: the figure's fixed colour from its graphic's address V_DE -> A = palette offset (ink + 8 x BRIGHT). COLT
; (built by nexclash/sir_fred.py from games/sir_fred.md, Colours): 3-byte entries (address low, high, offset), the
; last (0, 0, offset) the colour of every graphic not listed. Every graphic of the hero, on land (local.hero.frame) and
; swimming (local.hero.swim, two halves), gives bright yellow (14). Never read from the screen, so a figure keeps one colour
; wherever it goes. The game composes a second person in the swimming buffer too, 24 rows (local.person.draw; the
; swimmer's halves have 16): looked up at the address + 1. IX = the list entry (its rows). HL, DE kept.
fcol:   push hl
        push de
        ld de,(V_DE)
        ld a,d
        cp SITE_LOCAL_HERO_SWIM>>8
        jr nz,fc_g
        ld a,(ix+2)
        cp MAXROWS
neg_rows:
        jr nz,fc_g
        inc e
fc_g:   ld hl,COLT
fc_l:   ld a,(hl)
        inc hl
        or (hl)
        jr z,fc_y               ; the end: every other graphic
        dec hl
        ld a,(hl)
        cp e
        jr nz,fc_n
        inc hl
        ld a,(hl)
        cp d
        jr z,fc_y
        dec hl
fc_n:   inc hl
        inc hl
        inc hl
        jr fc_l
fc_y:   inc hl
        ld a,(hl)
neg_col:
        and 0x0F
        nop                     ; (the negative 'colour changes between moments' makes these 3 bytes LD A,R / NOP)
        pop de
        pop hl
        ret

; seam: V_SEAM for the figure V_DE in the list entry IX: 0, but for the swimmer's right half (16 rows, 16 pixels to the
; right of the left one and drawn after it) the last pixel of each row of the left half: where it is lit the right
; half has no outline pixel over it (the two halves are one figure). The left half is still in the game's buffer, 32
; bytes before. HL, F, A lost.
seam:   ld hl,0
        ld (V_SEAM),hl
        ld hl,(V_DE)
        ld a,h
        cp SITE_LOCAL_HERO_SWIM>>8
        ret nz
        bit 5,l                 ; the halves lie at + 0 / + 32, the last frame's at + 64 / + 96
        ret z
        ld a,(ix+2)
        cp 16
        ret nz
        push bc
        push de
        ld de,1-32
        add hl,de
        ld b,16
sm_l:   ld a,(hl)
        rra
        rl e
        rl d
        inc hl
        inc hl
        djnz sm_l
        ld (V_SEAM),de
        pop de
        pop bc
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

; cget: image DE, B rows -> A the cache entry holding its patterns (built on a miss). The patterns depend on the
; image and V_SEAM only (the colours are the sprite's palette offset and fixed indexes). IX kept.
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
        ld hl,(V_SEAM)
        ld a,l
        cp (iy+50)
        jr nz,cg_n
        ld a,h
        cp (iy+51)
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
cnew:   ld a,(V_RR)             ; a miss: the next entry no shown figure uses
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
        ld a,(V_K)
        call cptr
        ld c,48
        add hl,bc
        ld de,(V_SEAM)
        ld (hl),e
        inc hl
        ld (hl),d
        pop de
        pop bc
        call build
        ld a,(V_K)
        ret

; cells: C = the curtain's cells in the 5 rows x 4 columns under figure IX. IX, IY kept.
cells:  ld c,0
        ld e,(ix+1)
        dec e
        ld b,5
ce_r:   ld a,e
        cp 192                  ; not-address: off the picture
        ret nc
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(ix+0)
        dec a
        rrca
        rrca
        rrca
        and 0x1F
        or l
        ld l,a
        ld a,h
        add a,HW_ATTR >> 8
        ld h,a
        ld a,(HW_ATTR_T)
        ld d,4
ce_c:   cp (hl)
        jr nz,ce_n
        inc c
ce_n:   inc hl
        dec d
        jr nz,ce_c
        ld a,e
        add a,8
        ld e,a
        djnz ce_r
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

; build: cache entry V_K's four patterns from image DE (B rows): pixels (x + 1, y + 1) of a 32 x 32 square, nibble 1
; = the figure's own pixels (its body, in the sprite's palette offset), 2 = its 1-pixel lines (lines: LINE_INK),
; 3 = the outline (OUTL_INK): the pixels outside that solid shape with a solid pixel directly above, below, left or
; right (never diagonal, 1 pixel); 0 = clear. With the outline option off, nibble 3 pixels are clear. IX kept.
build:  push ix
        push bc
        ld hl,BUF_I
        ld b,204                ; BUF_I and BUF_S
        xor a
bd_c:   ld (hl),a
        inc hl
        djnz bd_c
        pop bc
        push bc
        push de
        ld hl,BUF_I+6           ; row -1 and row 0 stay clear: image row 0 is pattern row 1
        ex de,hl
        call shift3
        pop de
        pop bc
        call lines              ; the solid shape: the figure and its 1-pixel lines
        ld ix,BUF_S+3
        ld iy,BUF_M
        ld b,32
bd_m:   ld d,(ix+0)             ; the row's solid pixels, one left and one right of each: h | h << 1 | h >> 1
        ld a,(ix+1)
neg_diag:
        or (ix+1)               ; (no change; the negative 'diagonal outline pixel' makes it OR (IX-2): the row above)
        ld e,a
        ld a,(ix+2)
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
        or c                    ; then the rows directly above and below (no shift: no diagonal)
        or (ix-1)
        or (ix+5)
        ld (iy+2),a
        ld a,l
        or e
        or (ix-2)
        or (ix+4)
neg_thick:
        or (ix+4)               ; (no change; the negative 'outline 2 px' makes it OR (IX+7): two rows below)
        ld (iy+1),a
        ld a,h
        or d
        or (ix-3)
        or (ix+3)
        ld (iy+0),a
        ld de,3
        add ix,de
        add iy,de
        dec b
        jp nz,bd_m
        ld de,(V_SEAM)          ; no outline over the swimmer's other half: the ring pixel left of image row r
        ld hl,BUF_M+3
        ld b,16
bd_s:   sla e
        rl d
        jr nc,bd_t
neg_seam:
        res 7,(hl)
bd_t:   inc hl
        inc hl
        inc hl
        djnz bd_s
        ld a,(V_CLP)
        or a
        call nz,cut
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
        ld ix,BUF_I+3+48
        ld iy,BUF_M+48
        call q_l
        ld ix,BUF_I+3+48
        ld iy,BUF_M+48
        call q_r
        pop ix
        ret

; shift3: B rows of 2 bytes at HL -> DE, 3 bytes a row, one pixel to the right (the square's column 0 stays clear).
shift3: ld a,(hl)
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
        djnz shift3
        ret

; lines: BUF_I -> BUF_S, 32 pattern rows: the figure and its lines, the pixels with a figure pixel on both sides
; (left and right, or above and below: a 1-pixel gap inside the drawing, the original's black lines). Wider gaps
; (between the legs, under an arm) stay out: the scenery shows through them (owner, 2026-12-22). A, BC, DE, H lost.
lines:  ld ix,BUF_I+3
        ld b,32
ln_l:   ld d,(ix+0)
        ld e,(ix+1)
        ld c,(ix+2)
        ld a,e
        rla
        ld a,d
        rla                     ; byte 0 shifted left
        ld h,a
        ld a,d
        srl a                   ; and right
        and h
        ld h,a
        ld a,(ix-3)
        and (ix+3)
        or h
        or d
        ld (ix+SOFF),a
        ld a,c
        rla
        ld a,e
        rla                     ; byte 1 shifted left
        ld h,a
        ld a,d
        rra
        ld a,e
        rra                     ; and right
        and h
        ld h,a
        ld a,(ix-2)
        and (ix+4)
        or h
        or e
        ld (ix+SOFF+1),a
        ld a,c
        add a,a                 ; byte 2 shifted left
        ld h,a
        ld a,e
        rra
        ld a,c
        rra                     ; and right
        and h
        ld h,a
        ld a,(ix-1)
        and (ix+5)
        or h
        or c
        ld (ix+SOFF+2),a
        inc ix
        inc ix
        inc ix
        djnz ln_l
        ret

; q_l / q_r: 16 pattern rows of the left (byte columns 0, 1) or right (column 2, then 8 clear pixels) patterns.
q_l:    ld b,16
ql_l:   push bc
        ld c,(ix+0)
        ld b,(ix+SOFF)
        ld e,(iy+0)
        call emit
        ld c,(ix+1)
        ld b,(ix+SOFF+1)
        ld e,(iy+1)
        call emit
        ld de,3
        add ix,de
        add iy,de
        pop bc
        djnz ql_l
        ret
q_r:    ld b,16
qr_l:   push bc
        ld c,(ix+2)
        ld b,(ix+SOFF+2)
        ld e,(iy+2)
        call emit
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

; emit: C = 8 figure pixels, B = 8 solid pixels (the figure's too), E = 8 ring pixels (the solid's too) -> 4 pattern
; bytes: byte j = T1[j][figure or outline] | T2[j][lines or outline] (nibbles 1, 2, 3 = 1 + 2; table page j). A, BC, DE, HL lost.
emit:   ld a,c
        or e
        jr nz,em_g
        out (PATP),a            ; 8 clear pixels (most of a figure's square)
        out (PATP),a
        out (PATP),a
        out (PATP),a
        ret
em_g:   ld a,b
        cpl
        and e
        ld e,a                  ; the ring outside the solid shape
        ld a,(v_outl)
        and e
        ld e,a                  ; the outline pixels (none with the option off)
        ld a,c
        cpl
        and b                   ; the enclosed pixels (the lines)
        or e                    ; nibble 3 = 1 + 2: an outline pixel is in both tables
        ld b,a
        ld a,c
        or e
        ld l,a
        ld c,b
        ld h,T1>>8
        ld b,T2>>8
        ld a,(bc)
neg_pix:
        or (hl)
        out (PATP),a
        inc b
        inc h
        ld a,(bc)
        or (hl)
        out (PATP),a
        inc b
        inc h
        ld a,(bc)
        or (hl)
        out (PATP),a
        inc b
        inc h
        ld a,(bc)
        or (hl)
        out (PATP),a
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

; ---- how a figure ends without the mover (games/sir_fred.md, Ends) ---------------------------------------------
        ORG PCODE2
; ended: IX = the frame of a clear, the blast's end or a curtain line -> A = the delta of R; the displaced instructions.
ended:  ld a,(ix+23)
        cp SITE_LOCAL_BLAST_NEXT >> 8
        jr z,blast
        cp SITE_LOCAL_CURTAIN_NEXT >> 8
        jp z,curt
        push ix
        call flush              ; a kept move's pixels first; the beam off every figure
neg_clr:
        ld (V_N),a              ; A = 0 (flush)
hide_sprites:                   ; every sprite hidden (paint of an empty list) before the game's next screen
        call paint
        pop ix
        ld (ix+16),0            ; the displaced LD HL,attributes or screen (both page starts), into the frame's HL
        ld a,(ix+23)
        cp SITE_LOCAL_ROOM_WIPE >> 8
        ld a,HW_ATTR >> 8
        jr z,cl_h
        ld a,HW_SCREEN >> 8
cl_h:   ld (ix+17),a
        ld a,D_CLR
        ret
; blast: the game has wiped the blast's cells (AND, no XOR): a figure with no pixel left on the screen is gone. Its sprites
; go with the next mover call, the hero's redraw a few instructions on.
blast:  xor a
        ld (SITE_LOCAL_BLAST_FLAG),a
        ld (ix+21),a            ; A = 0, F = Z P of the displaced XOR A
        ld (ix+20),0x44
        push ix
        ld a,(V_N)
        or a
        jr z,bl_e
        ld b,a
        ld ix,LIVE
bl_l:   push bc
        ld a,(ix+5)
        or a
        call z,lit
neg_blast:
        jr nz,bl_n              ; going already, or pixels left
        ld (ix+5),1
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        call hull
bl_n:   ld bc,8
        add ix,bc
        pop bc
        djnz bl_l
bl_e:   pop ix
        ld a,D_END
        ret
; lit: NZ if a pixel of the figure IX is set on the screen. IX kept.
lit:    ld a,(ix+3)
        call cptr
        ld b,(ix+2)
        ld c,(ix+1)
lt_r:   ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld a,c
        cp 192                  ; not-address: the rows of the picture
        jr nc,lt_n
        push hl
        push bc
        and 7
        ld h,a
        ld a,c
        rra
        rra
        rra
        and 0x18
        or h
        or HW_SCREEN >> 8
        ld h,a
        ld a,c
        rla
        rla
        and 0xE0
        ld l,a
        ld a,(ix+0)
        rrca
        rrca
        rrca
        and 0x1F
        or l
        ld l,a
        ld c,0
        ld a,(ix+0)
        and 7
        jr z,lt_0
        ld b,a
lt_s:   srl d
        rr e
        rr c
        djnz lt_s
lt_0:   ld a,(hl)
        and d
        ld d,a
        inc l
        ld a,(hl)
        and e
        or d
        ld d,a
        inc l
        ld a,(hl)
        and c
        or d
        pop bc
        pop hl
        ret nz
lt_n:   inc c
        djnz lt_r
        xor a
        ret
; curt: each figure cut where a colour cell has become the curtain's (the ROM's plots set it, ATTR_T).
curt:   push ix
        ld (ix+4),SITE_LOCAL_CURTAIN_COORDS & 0xFF      ; the displaced LD IX
        ld (ix+5),SITE_LOCAL_CURTAIN_COORDS >> 8
        ld a,(V_N)
        or a
        jr z,cu_e
        ld b,a
        ld ix,LIVE
        ld iy,V_COV
cu_l:   push bc
        call cells              ; -> C
        ld a,c
        cp (iy+0)
neg_curt:
        jr z,cu_n               ; no more than before
        ld (iy+0),c
        call cover
        push iy
        ld a,(ix+3)             ; the same image, cut, under a cache entry of its own that no other figure matches
        call cptr
        ex de,hl
        ld hl,48
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (V_SEAM),hl
        ld b,(ix+2)
        ld a,1
        ld (V_CLP),a
        call cnew
        ld (ix+3),a
        call cptr
        dec hl
        dec hl
        xor a
        ld (hl),a
        ld (V_CLP),a
        ld (V_FROM),a
        pop iy
cu_n:   ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        call hull
        inc iy
        ld bc,8
        add ix,bc
        pop bc
        djnz cu_l
        ld a,(V_FROM)
        or a
        call z,bwait            ; something changed: the sprites, with the beam off every figure
        call paint
        call none
cu_e:   pop ix
        ld a,D_END
        ret
; cover: figure IX -> CLIP (pixel (x - 1, y - 1) first): 0 bits in the curtain's cells.
cover:  ld hl,CLIP
        ld e,(ix+1)
        dec e
        ld d,32
        call cv_row
cv_r:   ld a,(MBUF)
        ld (hl),a
        inc hl
        ld a,(MBUF+1)
        ld (hl),a
        inc hl
        ld a,(MBUF+2)
        ld (hl),a
        inc hl
        inc e
        dec d
        ret z
        ld a,e
        and 7
        call z,cv_row
        jr cv_r
cv_row: push hl
        push de
        ld a,e
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(ix+0)
        dec a
        rrca
        rrca
        rrca
        and 0x1F
        or l
        ld l,a
        ld a,h
        add a,HW_ATTR >> 8
        ld h,a
        ld a,e
        ex de,hl
        ld hl,MBUF
        ld b,4
        cp 192                  ; not-address: off the picture: no cell (zeros of the ROM's character set)
        jr c,cv_c
        ld de,0x3D00            ; not-address: a place in the ROM
cv_c:   ld a,(HW_ATTR_T)
        ex de,hl
        cp (hl)
        inc hl
        ex de,hl
        ld (hl),0
        jr z,cv_f
        ld (hl),0xFF
cv_f:   inc hl
        djnz cv_c
        ld a,(ix+0)
        dec a
        and 7
        jr z,cv_e
        ld b,a
cv_s:   ld hl,MBUF+3
        sla (hl)
        dec hl
        rl (hl)
        dec hl
        rl (hl)
        dec hl
        rl (hl)
        djnz cv_s
cv_e:   pop de
        pop hl
        ret
; cut: the figure, its solid shape and its ring (BUF_I, BUF_S, BUF_M) less what CLIP takes.
cut:    ld hl,BUF_I+3
        call ct_a
        ld hl,BUF_S+3
        call ct_a
        ld hl,BUF_M
ct_a:   ld de,CLIP
        ld b,96
ct_l:   ld a,(de)
        and (hl)
        ld (hl),a
        inc hl
        inc de
        djnz ct_l
        ret
page2_end:
        ASSERT page2_end <= V_COV
        SAVEBIN "sf_page2.bin",PCODE2,page2_end-PCODE2

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        ld d,0                  ; palette offset d: index 1 = ink d & 7, BRIGHT d >> 3
st_o:   xor a
        nextreg 0x41,a          ; index 0: clear
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 1: the ink
        push de
        ld d,LINE_INK
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 2: the lines (a figure's 1-pixel gaps)
        ld d,OUTL_INK
        ld a,d
        and 7
        call col
        nextreg 0x41,a          ; index 3: the outline
        pop de
        ld b,12
st_z:   xor a
        nextreg 0x41,a
        djnz st_z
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

; The Skool engine's hook body (Skool Daze; meant to serve Back to Skool as a second profile).
; The including file defines the game's addresses (EQUs below) and the page origin, then INCLUDEs this file.
;
; The game composes every 8x8 play-area cell in one routine: the cell's background tile, then each of the
; characters (24 x 32 pixels, 3 x 4 tiles) that covers the cell, (cell OR graphic) AND mask, in character order.
; The build replaces that routine's last loop (scratch -> screen) by e_fin, which writes the background tile, so
; the ULA keeps the background only (the scratch and every register stay the original's), and shows each character as four 16 x 16 4-bit hardware sprites made from the same tiles:
; mask 1 + graphic 1 = ink (index 1), mask 0 enclosed by ink = paper (index 2), mask 0 outside = the game's
; mask edge (index 3, black), else clear. The patterns are made with the patch (a frame store), not here.
; Sprite 4k..4k+3 = character k: the game's order is the depth order (later characters in front).
; Commit points (each wraps the game's own CALL): after the dirty-cell refresh and after each one-column scroll
; step, where the screen holds exactly what the character buffers say (games/skool_daze.md "Model").
;
; Required EQUs: STORE_TAB, STORE_FR, SLOT3, LEFTCOL, SCRATCH, FIN_ADJ, CHAR0, NCHAR, ROW0, TTAB, GFXB, GFXT, TEACH0, TEACH1, REFRESH, SCROLL_R, SCROLL_L,
; HOOK_ORG (in the slot-1 RAM page; ROM free space 0x386E-0x3CFF).
; Hooks run with interrupts on: they never touch IX, IY, I, IFF or the alternate registers; the IM 1 handler
; uses slots 0 and 2 only. The caller's speed is kept on the stack (card patch.restore-speed); R is put back
; to what the original leaves at its return (card patch.preserve-r).

POOL    EQU 32              ; pattern sets of four 4-bit patterns (128 patterns)
FREE    EQU POOL - NCHAR    ; sets not shown: a changed character is drawn into one, then shown (no tearing)

        ORG HOOK_ORG
; ---- entries: CALL REFRESH / CALL SCROLL_R / CALL SCROLL_L at their sites become CALL e_ref / e_sr / e_sl
e_ref:  push af                  ; cells being watched: their dirty bits, before the refresh clears them
        ld a,r                  ; IFF once: R as a value (put back after the step, whose length varies)
        ld (v_r0),a
        ld a,(v_nwatch)
        or a
        call nz,watch_pre
        ld a,(v_r0)
        ld r,a
        pop af
        call REFRESH
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0200 + REF_ADJ  ; B = 2: a refresh
        jr cr_j
e_sr:   call SCROLL_R
        jr commit_r
e_sl:   call SCROLL_L
        jr commit_l

; R at the original's return = R read - ADJ (bits 6:0; bit 7 kept): C = ADJ, B = what the commit was for
commit_l:
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0100 + R_ADJ    ; B = 1: a left scroll step (the new right-hand column is skool)
        jr cr_j
commit_r:
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,R_ADJ
cr_j:   push de
        ld d,a
neg_r:  sub c
        and 0x7F
        ld e,a
        ld a,d
        and 0x80
        or e
        ld (v_r),a
        pop de
        ld a,b
        ld (v_kind),a
        cp 1
        jr nz,cr_n
        ld a,(v_cut)            ; one fewer cut column
        or a
        jr z,cr_n
        dec a
        ld (v_cut),a
cr_n:   push de
        push hl
        ld bc,0x243B            ; HLIB_SPEED_IN_SP: the caller's speed kept on the stack, then 28 MHz
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
neg_skip:
        call commit
        pop af                  ; HLIB_SPEED_OUT_SP
neg_spd: nextreg 0x07,a
        pop hl
        pop de
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        ret

; ---- the composer's last loop (LD B,8 / LD DE,SCRATCH / 8 x (scratch -> screen)) -> JP e_fin: the screen
; gets the cell's background tile, the scratch keeps the composed cell, and every register (A = the scratch's
; last byte, B = 0, DE = SCRATCH + 8, HL = screen + 0x800, F from the last INC E, R) is what the loop leaves.
; Runs at the caller's speed, no stack. In: D = skool row, E = skool column, HL = the cell's screen address.
e_fin:  ld a,(v_cut)             ; no column shows the school yet (the questions, the cast of characters): the cell
        cp 32                   ; as the original composes it, characters in (no sprite is shown then)
        jr nc,fin_cs
        ld a,e
        and 0x60
        rrca
        rrca
        or 0x80
        ld b,a
        ld a,(de)
        ld e,a
        ld d,b                  ; DE = the cell's background tile, line 0 (C is the original's, kept)
        ld b,8
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        ld (v_rf),a
fin_l:  ld a,(de)
        ld (hl),a
        inc h
        inc d
        djnz fin_l
        ld a,(v_rf)             ; R: the original's 43 M1s from the site through its RET
        ld e,a
        and 0x80
        ld d,a
        ld a,e
neg_fr: add a,FIN_ADJ
        and 0x7F
        or d                    ; carry clear, as after the original's ADD A,64
        ld r,a
        ld a,(SCRATCH + 7)
        ld de,SCRATCH + 7
        inc e                   ; F as the original's last INC E
        ret
fin_cs: ld de,SCRATCH
        ld b,8
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        ld (v_rf),a
fin_c:  ld a,(de)               ; the original loop: the scratch to the screen
        ld (hl),a
        inc h
        inc e
        djnz fin_c
        ld a,(v_rf)
        ld e,a
        and 0x80
        ld d,a
        ld a,e
        add a,FIN_ADJC
        and 0x7F
        or d
        ld r,a
        ld a,(SCRATCH + 7)
        ld de,SCRATCH + 7
        inc e
        ret

; ---- commit: every character's sprites from its buffer and LEFTCOL
commit: ld a,(v_cut)            ; screen columns 0..v_cut-1 do not show the skool yet (the start-up question)
        cp 32
        jr c,cm_c
        xor a
        ld (v_k),a
cm_hall: call hide4
        ld a,(v_k)
        inc a
        ld (v_k),a
        cp NCHAR
        jr nz,cm_hall
        jp l2_commit
cm_c:   add a,a
        add a,a
        add a,a
        nextreg 0x1C,2          ; sprite clip window index reset
        nextreg 0x19,a          ; x1
        nextreg 0x19,255        ; x2
        nextreg 0x19,0          ; y1
        nextreg 0x19,CLIP_Y2    ; y2: the play area only
        xor a
cm_k:   ld (v_k),a
        add a,CHAR0
        ld h,a
        ld l,0x62
        ld a,(LEFTCOL)
        ld e,a
        ld a,(hl)               ; x
        sub e
        add a,2                 ; x - LEFTCOL + 2: 0..33 for a character the play area can show
        cp 34
        jr nc,cm_hide
        ld c,a
        dec l
        ld a,(hl)               ; y
        sub ROW0 - 3            ; y - ROW0 + 3: 0..23
        cp 24
        jr nc,cm_hide
        ld b,a
        dec l
        ld a,(hl)               ; animation state
        push bc
        call upload
        pop bc
        ld l,c                  ; X = (x - LEFTCOL) * 8 + 32 = C * 8 + 16
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,16
        add hl,de
        ld a,b                  ; Y = (y - ROW0) * 8 + 32 = B * 8 + 8
        add a,a
        add a,a
        add a,a
neg_y:  add a,8
        ld b,a
        ld a,(v_k)
        ld e,a
        ld d,0
        push hl
        ld hl,v_pal
        add hl,de
        ld c,(hl)               ; palette offset << 4
        ld hl,v_set
        add hl,de
        ld a,(hl)               ; pattern set shown
        add a,a
        add a,a
        ld d,a                  ; D = first pattern (set x 4)
        ld a,e
        add a,a
        add a,a
        ld e,a                  ; E = first sprite (4k)
        pop hl
        call spr                ; top left
        push de
        ld de,16
        add hl,de
        pop de
        call spr                ; top right
        push de
        ld de,-16
        add hl,de
        pop de
        ld a,b
        add a,16
        ld b,a
        call spr                ; bottom left
        push de
        ld de,16
        add hl,de
        pop de
        call spr                ; bottom right
        jr cm_n
cm_hide: call hide4
cm_n:   ld a,(v_k)
        inc a
        cp NCHAR
        jr nz,cm_k
        jp l2_commit                    ; the painted school follows the view

; hide character v_k's four sprites
hide4:  ld a,(v_k)
        add a,a
        add a,a
        ld e,4
hd_h:   nextreg 0x34,a
neg_hide:
        nextreg 0x38,0
        inc a
        dec e
        jr nz,hd_h
        ret

; sprite E (then E+1), pattern D (then D+1), at X = HL, Y = B, palette offset C
spr:    ld a,e
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,b
        nextreg 0x36,a
        ld a,h
        and 1
        or c
        nextreg 0x37,a
        ld a,d
        srl a
        or 0xC0                 ; visible, fifth byte used
        nextreg 0x38,a
        ld a,d
        and 1
        rrca
        rrca                    ; N6
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        inc e
        inc d
        ret

; A = state of character v_k. When it differs from the state shown, the frame's four patterns are copied from the
; frame store (built with the patch: STORE_TAB maps graphic set x state to a 16-bit frame number, frames 16 to
; a page from STORE_FR) into a free set of the pool, and the character's set becomes that one (the old set goes back to the
; pool). The store pages are mapped at slot 3 only for the copy: the IM 1 handler uses slots 0 and 2 only.
upload: ld c,a
        ld a,(v_k)
        ld e,a
        ld d,0
        ld hl,v_valid
        add hl,de
        ld a,(hl)
        ld (hl),1
        ld hl,v_state
        add hl,de
        or a
        jr z,up_go
        ld a,c
        cp (hl)
neg_cache:
        ret z
up_go:  ld (hl),c
        ld hl,v_set             ; swap the shown set with the next free one
        add hl,de
        push hl
        ld a,(v_head)
        ld e,a
        ld hl,v_free
        add hl,de
        ld b,(hl)               ; B = free set
        pop hl
        ld a,(hl)
        ld (hl),b
        ld c,a                  ; C = old set
        ld a,(v_tail)
        ld e,a
        ld hl,v_free
        add hl,de
        ld (hl),c
        inc a
        and 15
        ld (v_tail),a
        ld a,(v_head)
        inc a
        and 15
        ld (v_head),a
        ld a,b                  ; patterns 4B..4B+3 = 256-byte slots 2B, 2B+1
        add a,a
        ld bc,0x303B
        out (c),a
        ld a,(v_k)              ; the table entry (2 bytes): 0x6000 + 512 x set (teachers 1) + 2 x state
        add a,CHAR0
        ld h,0x60
        cp TEACH0
        jr c,up_t
        cp TEACH1
        jr nc,up_t
        ld h,0x62
up_t:   ld a,(v_k)
        ld e,a
        ld d,0
        push hl
        ld hl,v_state
        add hl,de
        ld a,(hl)
        pop hl
        add a,a
        ld l,a
        jr nc,up_u
        inc h
up_u:   nextreg 0x53,STORE_TAB
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = frame (0 = blank)
        ld a,d                  ; page = STORE_FR + frame / 16
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        or c
        add a,STORE_FR
        nextreg 0x53,a
        ld a,e
        and 15
        add a,a
        or 0x60
        ld h,a
        ld l,0                  ; HL = 0x6000 + 512 x (frame AND 15)
        ld bc,0x005B            ; 256 bytes x 2 to the pattern port
neg_copy:
        otir
        otir
        nextreg 0x53,SLOT3      ; the game's page back
        ret
; ---- the game's writers over the school, outside the refresh and the scroll steps (the whole recording's list:
; games/skool_daze.md). Each runs the original, then measures the cells it changed against the painting. Kinds:
;   0 the block routine (8 x 3 cells from HL to the attributes at DE, then their pixels: the lines box, the panel)
;   1 a speech bubble put up (attributes 0x38 two rows above the lip, the lip cell itself)
;   2 the bubble taken down (attributes back; the same cells wait for the next refresh, which redraws their pixels)
;   3 FLASH cleared on every attribute (a new game): every attribute against v_attr
;   4 one attribute written at v_whl (a shield's FLASH toggled, the last shield's FLASH set)
;   5 a map cell marked for the refresh (chalk on a blackboard, a board wiped, a bubble's lip put back): it and
;     the cell right of it are watched (skool_layer.inc watch_add) until a refresh redraws them
e_blk:  ld (v_wde),de                   ; BLOCK's first instructions: JP here
        call blk_body
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,BLK_ADJ           ; kind 0
        jr wr_post
blk_body:
        push de
        ld bc,8
        jp BLOCK + 4
e_bub:  push hl                         ; BUBBLE's first instruction (LD A,(LEFTCOL)): JP here
        ld hl,(BUBPOS)
        ld (v_bub),hl
        pop hl
        call bub_body
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0100 + BUB_ADJ  ; kind 1
        jr wr_post
bub_body:
        ld a,(LEFTCOL)
        jp BUBBLE + 3
e_unb:  push hl                         ; UNBUBBLE's first instructions (PUSH HL / CALL nn): JP here
        ld hl,(BUBPOS)
        ld (v_bub),hl
        pop hl
        call unb_body
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0200 + UNB_ADJ  ; kind 2
        jr wr_post
unb_body:
        push hl
        call UNB_CALL
        jp UNBUBBLE + 4
e_fcl:  call fcl_body                   ; FLASHCLR's first instruction (LD HL,nn): JP here
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0300 + FCL_ADJ  ; kind 3
        jr wr_post
fcl_body:
        ld hl,0x5A00
        jp FLASHCLR + 3
e_shl:  ld (de),a                       ; SHIELD's LD (DE),A / LD (HL),A / LD A,B: CALL here
        ld (hl),a
        ld (v_whl),hl
        ld a,b
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0400 + SHL_ADJ  ; kind 4
        jr wr_post
e_drt:  ld (v_wde),de                   ; MARK's first instruction (LD A,(LEFTCOL)): JP here
        call drt_body
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0500 + DRT_ADJ  ; kind 5
        jr wr_post
drt_body:
        ld a,(LEFTCOL)
        jp MARK + 3
e_fst:  set 7,(hl)                      ; FLASHSET's SET 7,(HL) / RET: JP here
        ld (v_whl),hl
        push af
        ld a,r                  ; IFF once: R as a value, not the interrupt state
        push bc
        ld bc,0x0400 + FST_ADJ  ; kind 4
wr_post:
        push de
        ld d,a
        sub c
        and 0x7F
        ld e,a
        ld a,d
        and 0x80
        or e
        ld (v_r),a
        push hl
        ld a,b
        ld (v_wk),a
        ld bc,0x243B            ; HLIB_SPEED_IN_SP: the caller's speed kept on the stack, then 28 MHz
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 0x07,3
neg_wr: call wr_cells
        pop af                  ; HLIB_SPEED_OUT_SP
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        ld a,(v_r)
        ld r,a
        pop af
        ret
wr_cells:
        ld a,(v_wk)
        or a
        jr nz,wc_1
        ld hl,(v_wde)           ; 0: the block, 3 rows x 8 from its attribute address
        call at_rc
        ret nc
        ld de,0x0308
        jp update_rect
wc_1:   cp 3
        jp z,attr_scan
        jr c,wc_b
        cp 5
        jr z,wc_m
        ld hl,(v_whl)           ; 4: one attribute
        jp update_at
wc_m:   ld de,(v_wde)           ; 5: a map cell marked for the refresh (D map row, E map column), and the cell right
        ld a,d                  ; of it (a letter of chalk runs into it before the game marks it): watched
        sub ROW0
        ret c
        cp ROWS
        ret nc
        ld b,a
        ld c,e
        push bc
        call watch_add
        pop bc
        inc c
        ld a,c
        cp MAPW
        ret nc
        jp watch_add
wc_b:   ld hl,(v_bub)           ; 1, 2: the bubble before the call: (L map column, H map row, 0 = none)
        ld de,(BUBPOS)          ; ... and after
        cp 1
        jr nz,wc_u
        ld a,h
        or a
        ret nz                  ; a bubble was already up: nothing put up
        ld a,d
        or a
        ret z                   ; none put up
        ex de,hl
        jr wc_r
wc_u:   ld a,h
        or a
        ret z                   ; none was up
        ld a,d
        or a
        ret nz                  ; still up
        call bub_rect           ; taken down: the attributes are back, the pixels wait for the next refresh
        ld a,(LEFTCOL)
        add a,c
        ld c,a                  ; map column
        jp l2_pend
wc_r:   call bub_rect
        jp update_rect
bub_rect:                       ; HL = the lip (L map column, H map row) -> the game's bubble rectangle: rows (lip
        ld a,h                  ; row - 2) to the lip row, screen columns ((lip - LEFTCOL) AND 0x18) + 0..7
        sub ROW0 + 2
        ld b,a
        ld a,(LEFTCOL)
        ld c,a
        ld a,l
        sub c
        and 0x18
        ld c,a
        ld de,0x0308
        ret

; HL = attribute address -> B = row, C = column, carry set when in the play area's attributes
at_rc:  ld a,h
        sub 0x58
        ccf
        ret nc
        cp 3
        ret nc
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or b
        ld b,a
        ld a,l
        and 31
        ld c,a
        scf
        ret
hooks_end:

; ---- hook state (RAM: the slot-1 page) -----------------------------------------------------------------
v_k:    db 0
v_kind: db 0              ; the commit's: 0 a scroll step right, 1 left, 2 the refresh
v_wk:   db 0              ; the writer's kind
v_wde:  dw 0
v_whl:  dw 0
v_bub:  dw 0              ; the bubble position before the writer ran
v_r0:   db 0
v_rf:   db 0
v_r:    db 0
v_head: db 0
v_tail: db FREE
v_cut:  db 32               ; the start-up question fills the screen: no column is skool yet
v_valid: ds NCHAR           ; 0: no pattern drawn for the character yet
v_state: ds NCHAR           ; state whose patterns the character's set holds
v_set:
sn = 0
        DUP NCHAR
        db sn
sn = sn + 1
        EDUP
v_free:                     ; ring of the free sets (16 entries, FREE in use)
fn = NCHAR
        DUP FREE
        db fn
fn = fn + 1
        EDUP
        ds 16 - FREE
v_pal:  ds NCHAR            ; palette offset << 4 per character (written by the build from the colours)
regs:   ds 20               ; register block for the start-up tail
page_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000
setup:  nextreg 0x4B,0          ; sprite transparency: index 0
        xor a                   ; every sprite hidden (a previous program may have left some shown)
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment: 256 9-bit entries (two writes each)
        nextreg 0x40,0
        ld hl,palette
        call pal512
        nextreg 0x43,0x10       ; Layer 2 palette 0
        nextreg 0x40,0
        ld hl,l2pal
        call pal512
        nextreg 0x43,0x00
        nextreg 0x14,TRANSP     ; global transparency: a colour the paintings never use
        nextreg 0x12,L2PAGE / 2 ; Layer 2 banks
        nextreg 0x70,0          ; 256 x 192, 8-bit
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x69,0          ; Layer 2 off until the school is on screen
        nextreg 0x1C,2
        nextreg 0x19,255        ; empty clip until the first commit
        nextreg 0x19,0
        nextreg 0x19,0
        nextreg 0x19,CLIP_Y2
        nextreg 0x15,0x01       ; sprites on top, then Layer 2, then the ULA; not over the border
        ret
pal512: ld b,0                  ; 256 entries from HL, 2 bytes each, to NEXTREG 0x44
pl_l:   ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz pl_l
        ret
palette: ds 512                 ; written by the build: sprites, bank b = character kind b (9-bit pairs)
l2pal:  ds 512                  ; ... Layer 2: 0 see-through, the painting's colours, 240-255 the Spectrum's
setup_end:

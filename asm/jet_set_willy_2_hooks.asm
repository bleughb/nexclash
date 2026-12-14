; Jet Set Willy II (48K): the figures as hardware sprites over the game's own XOR plots and back buffer (overlay).
; Engine nexclash/jet_set_willy_2.py, facts games/jet_set_willy_2.md, sites docs/sites/jet_set_willy_2.json (every game
; address below is a SITE_* name).
;
; The game XORs 16 x 16 images into a back buffer and copies the buffer to the ULA once an update; it keeps all of that
; (the pixel collision test reads the buffer). The hooks only note each figure in a shadow table (10 entries of 8 bytes:
; shown flag, X, Y, attribute 2, pattern, source low, source high); the copier call commits the table to the sprites
; after the copy. The five attribute stores of the figures' colour paint are NOPs (the Python engine patches them).
;   draw call (guardian)  CALL hook, then JP to the plotter: entry by the record's slot (IY), image DE, colour byte
;   erase call            flag 0: the sprite is hidden until the draw call of the same update shows it again
;   Willy's draw          JP hook (replays LD A,(column)), entry 9
;   commit                CALL copier, then every flagged entry through the pattern cache to its sprite, the others hidden
;   room load, clear      every flag 0, every sprite hidden at once
; Pattern cache: 128 4-bit patterns keyed by the image address (images are immutable), 16-slot probe window from a hash,
; the slot's stamp = the commit that last used it (a slot used by this commit is never evicted).
; Hook code lives in the alt ROM (the title text stays), the tables in local.scratch.data (bytes the whole recording never touches).

        DEVICE ZXSPECTRUMNEXT

CODE      EQU 0x3000                            ; not-address: the hooks' origin in the alt ROM page (Sinclair's 0x2000-0x3FFF)
DAT       EQU SITE_LOCAL_SCRATCH_DATA
KLO       EQU DAT + 0x7C                        ; 128 key low bytes (256-aligned)
KHI       EQU KLO + 0x80                        ; 128 key high bytes
STAMP     EQU KLO + 0x100                       ; 128 stamps
SHADOW    EQU STAMP + 0x80                      ; 10 entries x 8
V_R       EQU SHADOW + 0x50                     ; HLIB_V_R: 3 bytes
HLIB_V_R  EQU V_R
V_GEN     EQU V_R + 3
V_CAND    EQU V_R + 4
TAB_END   EQU V_R + 5
        ASSERT (KLO & 255) == 0
        ASSERT TAB_END <= 0xFF00    ; not-address: upper bound of the hook tables
NSPR      EQU 10                                ; not-address: sprites used (guardian records 0-8, Willy 9)
ESIZE     EQU 8                                 ; not-address: bytes of one shadow entry
WILLY_I   EQU 9                                 ; not-address: Willy's entry
EXTRA_I   EQU 8                                 ; not-address: the off-grid record's entry

        INCLUDE "lib/hlib_speed.asm"
        MACRO HK_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ENDM

        MACRO HK_OUT
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ENDM

        ORG CODE
        INCLUDE "lib/hlib_r.asm"                ; the macros HLIB_R_IN / _OUT and hlib_r_set

; ---- guardian draw: CALL in place of CALL plotter (return 0x7CB2); IY = record, DE = image -------------------------------
e_gdraw:
        HK_IN
        call slot_entry
        ld a,(SITE_LOCAL_VAR_COLOUR)
        and 0x7F                                ; not-address: bit 7 is the flash bit, not part of the colour
        sub 0x44                                ; not-address: the colour bytes 0x44 0x45 0x46 paint green, cyan, yellow
        cp 3
        jr c,.k
        ld a,3                                  ; every other colour byte: white (palette block 3)
.k:     ld b,a
        call set_entry
        ld a,R_GDRAW
        call hlib_r_set
        HK_OUT
        jp SITE_PLOTTER_ENTRY

; ---- guardian erase: CALL Z in place of CALL Z plotter ----------------------------------------------------------------
e_gerase:
        HK_IN
        call slot_entry
        ld (hl),0
        ld a,R_GERASE
        call hlib_r_set
        HK_OUT
        jp SITE_PLOTTER_ENTRY

; ---- Willy erase: CALL in place of CALL plotter ------------------------------------------------------------------------
e_werase:
        HK_IN
        ld hl,SHADOW + WILLY_I * ESIZE
        ld (hl),0
        ld a,R_WERASE
        call hlib_r_set
        HK_OUT
        jp SITE_PLOTTER_ENTRY

; ---- Willy draw: JP in place of LD A,(column); DE = image, IX = row table pointer --------------------------------------
e_wdraw:
        HK_IN
        ld hl,SHADOW + WILLY_I * ESIZE
        ld b,3
        call set_entry
        ld a,R_WDRAW
        call hlib_r_set
        HK_OUT
        ld a,(SITE_LOCAL_VAR_COLUMN)            ; the replaced instruction
        jp SITE_LOCAL_WILLY_PLOT + 3

; ---- game over: CALL in place of CALL copier (0x7A5D, the caption and the animated figure): every sprite goes first ----------
e_over:
        HK_IN
        call hide_all
        ld a,R_OVER
        call hlib_r_set
        HK_OUT
        jp SITE_COPIER_ENTRY

; HL = the entry of record IY. The off-grid record is slot 8. DE kept.
slot_entry:
        push de
        push iy
        pop hl
        ld a,l
        cp SITE_LOCAL_FIGURE_EXTRA & 255
        ld a,EXTRA_I
        jr z,.s
        ld a,l
        sub SITE_FIGURE_TABLE & 255
        ld d,a
        ld e,16                               ; not-address: (offset x 16) >> 8 = offset / 17 for the 17-byte records
        mul d,e
        ld a,d
.s:     ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,SHADOW
        add hl,de
        pop de
        ret

; HL = the entry, DE = the image, B = palette block, IXl = 2 x y, the column in the game's variable
set_entry:
        ld a,d
        cp SITE_LOCAL_GFX_BLANK >> 8
        jr nz,.s
        ld a,e
        cp SITE_LOCAL_GFX_BLANK & 255
        jr nz,.s
        ld (hl),0                               ; the blank image: nothing to show
        ret
.s:     ld (hl),1
        inc l
        ld a,(SITE_LOCAL_VAR_COLUMN)
        add a,a
        add a,a
        add a,a                                 ; x = 8 x column
        add a,32                                ; not-address: the sprite origin lies 32 left of the ULA
        ld (hl),a
        ld a,0
        adc a,0                                 ; X bit 8
        ld c,a
        inc l
        ld a,ixl
        srl a                                   ; y
        add a,32
        ld (hl),a
        inc l
        ld a,b
        swapnib                                ; palette block in bits 7:4
        or c
        ld (hl),a
        inc l
        inc l                                   ; +4: the pattern, found at the commit
        ld (hl),e
        inc l
        ld (hl),d
        ret

; ---- commit: CALL in place of CALL copier --------------------------------------------------------------------------------
e_copier:
        call SITE_COPIER_ENTRY
        HK_IN
        push ix
        HLIB_SPEED_IN_SP
        call commit_all
        HLIB_SPEED_OUT_SP
        pop ix
        ld a,R_COPIER
        call hlib_r_set
        HK_OUT
        ret

commit_all:
        ld a,(V_GEN)
        inc a
        jr nz,.g
        inc a                                   ; 0 is the empty stamp
.g:     ld (V_GEN),a
        ld ix,SHADOW
        ld b,NSPR
        ld c,0
.s:     ld a,(ix+0)
        or a
        jr z,.off
        ld e,(ix+5)
        ld d,(ix+6)
        push bc
        call lookup                             ; A = pattern 0-127 of the image at DE
        pop bc
        ld l,a
        ld a,c
        nextreg 0x34,a
        ld a,(ix+1)
        nextreg 0x35,a
        ld a,(ix+2)
        nextreg 0x36,a
        ld a,(ix+3)
        nextreg 0x37,a
        ld a,l
        srl a
        or 0xC0                                 ; visible, attribute 4 follows; pattern N = p >> 1
        nextreg 0x38,a
        ld a,l
        and 1
        rrca
        rrca                                    ; N6 = p & 1
        or 0x80                                 ; 4-bit sprite
        nextreg 0x39,a
        jr .n
.off:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
.n:     ld de,ESIZE
        add ix,de
        inc c
        djnz .s
        ret

; DE = the image address. -> A = the pattern holding it (uploaded on a miss). BC, HL lost, DE kept.
lookup:
        push de
        ld b,5
        bsrl de,b                               ; (address >> 5): one 32-byte image a step
        ld a,e
        and 127
        pop de
        ld c,a
        ld a,0xFF
        ld (V_CAND),a
        ld b,16                                 ; not-address: probe window
.l:     ld h,high KLO
        ld l,c
        ld a,(hl)
        cp e
        jr nz,.nm
        set 7,l
        ld a,(hl)
        cp d
        jr z,.hit
.nm:    ld h,high STAMP
        ld l,c
        ld a,(V_GEN)
        cp (hl)
        jr z,.nx                             ; used by this commit: not for eviction
        ld a,(V_CAND)
        inc a
        jr nz,.nx
        ld a,c
        ld (V_CAND),a
.nx:    inc c
        res 7,c
        djnz .l
        ld a,(V_CAND)                           ; miss: the first slot not used by this commit
        ld c,a
        ld h,high KLO
        ld l,a
        ld (hl),e
        set 7,l
        ld (hl),d
        ld h,high STAMP
        res 7,l
        ld a,(V_GEN)
        ld (hl),a
        push bc
        call upload
        pop bc
        ld a,c
        ret
.hit:   ld h,high STAMP
        res 7,l
        ld a,(V_GEN)
        ld (hl),a
        ld a,c
        ret

; DE = the image (16 rows x 2 bytes, 1 bit = ink), C = the pattern: 128 bytes to pattern RAM, ink = index 1
upload:
        ld a,c
        srl a
        jr nc,.e
        or 0x80                                 ; the pattern's second 128 bytes
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ex de,hl
        ld d,16
.row:   ld a,(hl)
        call emit8
        inc hl
        ld a,(hl)
        call emit8
        inc hl
        dec d
        jr nz,.row
        ret

; A = 8 pixels -> 4 pattern bytes to the pattern port (bit 7 first; a pair is one byte, left pixel in the high nibble)
emit8:  ld b,4
        ld c,a
.p:     xor a
        rl c
        jr nc,.l
        ld a,0x10
.l:     rl c
        jr nc,.r
        or 1
.r:     out (0x5B),a                            ; not-address: the sprite pattern port
        djnz .p
        ret

; ---- room load: JP in place of LD DE,buffer; every figure goes -----------------------------------------------------------
e_room:
        HK_IN
        call hide_all
        ld a,R_ROOM
        call hlib_r_set
        HK_OUT
        ld de,SITE_BUFFER_BASE                  ; the replaced instruction
        jp SITE_LOCAL_ROOM_LDIR + 3

; ---- screen clear: JP in place of LD HL,screen -------------------------------------------------------------------
e_clear:
        HK_IN
        call hide_all
        ld a,R_CLEAR
        call hlib_r_set
        HK_OUT
        ld hl,HW_SCREEN                         ; the replaced instruction (A is the caller's: 0x7603 is also an entry)
        jp SITE_SCREEN_CLEAR + 3

hide_all:
        push ix
        ld hl,SHADOW
        ld b,NSPR * ESIZE
        xor a
.f:     ld (hl),a
        inc hl
        djnz .f
        HLIB_SPEED_IN_SP
        ld b,NSPR
        ld c,0
.h:     ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz .h
        HLIB_SPEED_OUT_SP
        pop ix
        ret

hooks_end:

R_GDRAW   EQU 123                               ; not-address: hlib_r_set deltas, tuned from the verifier's R check
R_GERASE  EQU 123                               ; not-address
R_WERASE  EQU 123                               ; not-address
R_WDRAW   EQU 122                               ; not-address
R_COPIER  EQU 122                               ; not-address
R_ROOM    EQU 122                               ; not-address
R_CLEAR   EQU 122                               ; not-address
R_OVER    EQU 123                               ; not-address

; ---- the tables: zero at the start ------------------------------------------------------------------------------------------
        ORG KLO
        DS TAB_END - KLO
tab_end:

; ---- start-up, called once by the stub --------------------------------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0
        nextreg 0x40,0x01                       ; one colour per figure type: entry 1 of each 16-block
        nextreg 0x41,0x1C                       ; guardians painted 0x44: bright green
        nextreg 0x40,0x11
        nextreg 0x41,0x1F                       ; 0x45: bright cyan
        nextreg 0x40,0x21
        nextreg 0x41,0xFC                       ; 0x46: bright yellow
        nextreg 0x40,0x31
        nextreg 0x41,0xFF                       ; the others and Willy: bright white
        nextreg 0x4B,0
        nextreg 0x19,0                          ; sprite clip window: the play area, rows 0-127 (x1, x2, y1, y2)
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,127
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
setup_end:

        SAVEBIN "jsw2_hooks.bin",CODE,hooks_end-CODE
        SAVEBIN "jsw2_tab.bin",KLO,tab_end-KLO
        SAVEBIN "jsw2_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

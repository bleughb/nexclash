; Wizard's Lair (Bubble Bus, 1985, 48K) - the six figure slots as hardware sprites over the game's own pixels
; (patch.xor-overlay-keep-ula). Facts: games/wizard_s_lair.md; sites: docs/sites/wizard_s_lair.json.
;
; plotter.entry XORs each of six 32-byte slot records (figure.table) off and on again, with SP on its row table, so
; no hook sits inside it: its four CALL sites call h_plot, which runs the plotter unchanged and then sets every
; slot's two 16 x 16 sprites from what the record says is drawn (+0/+1 row-table pointer, +2/+3 image, +4 byte
; column). A slot whose drawn image lies in the blank graphic's or the burst's four pre-shifts shows no sprite (the
; burst is an effect: its XOR stays on the ULA). local.slots.blank hides slots 1-5, local.slots.reset,
; local.play.clear and screen.clear hide all six. The ULA keeps every byte (the game reads its colour cells).
; Patterns (optimise.pattern-cache): four 4-bit 16 x 16 patterns per image (a 32 x 32 box, the 24 x 16 drawing at
; 1,1: the 1-pixel margin for an outline), keyed by the image's address AND its 48 bytes (a hit compares the record's
; bytes with the entry's copy: an image rewritten in place is rebuilt). Body = the ink pixels, inside = the clear
; pixels of the 24 x 16 box not 4-connected through clear pixels to its edge, outline = the pixels up, down, left or
; right of those two. Which palette entry each part takes is data, three bytes a kind (KTAB: wizard, monster, axe;
; entry x 0x11, 0 = the part is not drawn). Palette offset = the slot; entry 1 = the slot's ink (+9, the game's own
; record), BRIGHT, written each pass; 2 and 3 black; 4-15 the Spectrum's colours for painting (set once). No
; screen byte is read for a colour. A full cache evicts one entry this pass has not used.
; Hooks: alt ROM image 1 (the 48K ROM's free span) enters and leaves; the state page (Next page SPAGE) sits at MMU
; slot 3 while a hook runs (no hook reads 0x6000-0x7FFF of the game) with its own stack; 28 MHz inside, the
; caller's speed back, every register (R included) as the original leaves it.

        DEVICE ZXSPECTRUMNEXT

SPAGE   EQU 25                  ; not-address: Next page of the hooks' state (bank 12's upper half)
SSLOT   EQU 0x53                ; not-address: NextReg of MMU slot 3
NENT    EQU 32                  ; not-address: cache entries (4 patterns each: all 128 4-bit patterns)
NSLOT   EQU 6                   ; not-address: figure slots

ST      EQU 3*0x2000            ; not-address: slot 3's first byte (the state page while a hook runs)
V_SPD   EQU ST+0                ; not-address: the caller's speed
V_PG    EQU ST+1                ; not-address: the game's page of slot 3
V_SP    EQU ST+2                ; not-address: 2 bytes: the game's SP (AF, BC pushed)
V_RB    EQU ST+4                ; not-address: R as the entry read it
V_RS    EQU ST+5                ; not-address: R for the exit to set
V_NE    EQU ST+6                ; not-address: next free cache entry
V_I     EQU ST+7                ; not-address: the slot in work
V_E     EQU ST+8                ; not-address: its cache entry
V_RST   EQU ST+9                ; not-address: 1 = the cache was emptied this pass
V_X     EQU ST+10               ; not-address: sprite x (low 8 bits)
V_X8    EQU ST+11               ; not-address: sprite x bit 8
V_Y     EQU ST+12               ; not-address: the figure's first screen row
V_INK   EQU ST+13               ; not-address: Next colour of the ink
V_KIND  EQU ST+14               ; not-address: 0 wizard, 1 monster, 2 axe: the KTAB row of the slot in work
V_CH    EQU ST+15               ; not-address: flood: a row changed
V_MISS  EQU ST+16               ; not-address: 2 bytes: entries built (a count)
V_EMP   EQU ST+18               ; not-address: 2 bytes: cache emptied (a count)
V_IMG   EQU ST+20               ; not-address: 2 bytes: the drawn image
V_DP    EQU ST+22               ; not-address: 2 bytes: the image's directory byte
V_RET   EQU ST+24               ; not-address: 2 bytes: h_plot's caller return
V_PASS  EQU ST+26               ; not-address: the show pass number (wraps)
V_EVI   EQU ST+28               ; not-address: 2 bytes: entries evicted (a count)
V_VIC   EQU ST+27               ; not-address: the last entry the eviction looked at
V_NB    EQU ST+30               ; not-address: entries built in this show call
V_DEF   EQU ST+31               ; not-address: 1 = lookup deferred the slot (no build left this call)
V_DMASK EQU ST+32               ; not-address: bit i = slot i deferred in this show call (the verify reads it)
V_CSPD  EQU ST+33               ; not-address: h_plot's caller speed (the plotter runs at 28 MHz)
V_L0    EQU ST+34               ; not-address: 2 bytes: the beam line as h_plot started
V_POLL  EQU ST+36               ; not-address: 2 bytes: line polls left (an emulator without a line counter)
V_R     EQU ST+38               ; not-address: 4 bytes: an outline row moved right
V_RTB   EQU ST+42               ; not-address: 2 bytes: entries built at run time (a count)
V_LIB   EQU ST+44               ; not-address: 1 = the library holds the picture in work
V_LHL   EQU ST+45               ; not-address: 2 bytes: its patterns in the window
SR      EQU ST+0x90             ; not-address: 51: the picture in work: address 2, its 48 bytes, kind
LIBPG   EQU 26                  ; not-address: the library's first page: the directory; entry pages follow
LIBSLOT EQU 0x56                ; not-address: NextReg of MMU slot 6, the library's window while looked up
LIB     EQU 0xC000              ; not-address: that window
PLOTLN  EQU 113                 ; not-address: lines of 224 T the original plotter call takes at 3.5 MHz (25240 T)
NBMAX   EQU 1                   ; not-address: entries built at most in one show call (the rest wait a pass)
USE     EQU ST+0x40             ; not-address: NENT: the pass that last used each entry
COLS    EQU ST+0x30             ; not-address: 16 Next colours: Spectrum colour + 8 x BRIGHT (Patch fills)
KTAB    EQU ST+0x80             ; not-address: 9: body, inside, outline of each kind: entry x 0x11 (Patch fills; paint)
DIR     EQU ST+0x100            ; not-address: 256: (image >> 4) & 0xFF -> entry + 1 (0 none)
STK     EQU ST+0x300            ; not-address: the hooks' own stack (grows down)
CB      EQU ST+0x300            ; not-address: 48: the image's clear pixels (rows of 3 bytes)
CR      EQU CB+0x30             ; not-address: 48: the same, each row bit-reversed
OB      EQU CB+0x60             ; not-address: 48: clear pixels reached from the box edge
HB      EQU CB+0x90             ; not-address: 48: the holes (clear, not reached)
REV     EQU ST+0x400            ; not-address: 256: bit-reversed bytes (Patch fills)
MT      EQU ST+0x500            ; not-address: 4 x 256: byte -> pattern byte j, set pixels' nibbles 0xF (Patch fills)
WK      EQU ST+0x16C0           ; not-address: 4 buffers of 20 rows x 4 bytes (box rows -1..18, pixel 0 = bit 31)
WIK     EQU WK                  ; not-address: body
WHO     EQU WK+80               ; not-address: inside
WOU     EQU WK+160              ; not-address: outline
WSO     EQU WK+240              ; not-address: body + inside
PCODE   EQU ST+0x900            ; not-address: the page's code
ENT     EQU ST+0x1800           ; not-address: NENT x 64: image address 2, its 48 bytes as built

; R: a JP hook reads R 7 M1s after the site (JP 1, 4 pushes, LD A,R 2); after the exit's LD R,A come 8 M1s, the
; displaced instruction (the original's own M1s) and the JP back: delta = -16. h_reset (a CALL site, the routine
; reached by a JP after the exit): -15. h_plot: 51 M1s before the plotter and 7 after it, 9 at the exit: -67.
D_JP    EQU (0-16)&0x7F         ; not-address: R delta of the JP hooks
D_CALL  EQU (0-15)&0x7F         ; not-address: R delta of h_reset
D_PLOT  EQU (0-67)&0x7F         ; not-address: R delta of h_plot

        ORG 0x386E
; ENTER: AF, BC on the game's stack, the caller's speed and slot-3 page read, 28 MHz, the state page at slot 3, the
; hooks' own stack, every other register saved there, R read.
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        ld a,r
        ld l,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)                ; NextReg 7: bits 1:0 the caller's programmed speed (card patch.restore-speed)
        and 3
        ld e,a
        nextreg 7,3
        dec b
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        ld d,a
        nextreg SSLOT,SPAGE
        dec b
        ld a,7
        out (c),a               ; NextReg 7 selected again, as every hook leaves it
        ld (V_SPD),de           ; V_SPD = speed, V_PG = the game's page
        ld a,l
        ld (V_RB),a
        pop hl
        pop de
        ld (V_SP),sp
        ld sp,STK
        push hl
        push de
        push ix
        push iy
        exx
        push hl
        push de
        push bc
        exx
        ENDM
; LEAVE delta: every register back, the game's SP and page, R = the entry's R + delta, the caller's speed last; ends
; after POP AF.
        MACRO LEAVE delta
        ld a,delta
        call rset
        exx
        pop bc
        pop de
        pop hl
        exx
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(V_SPD)
        ld b,a
        ld a,(V_PG)
        ld c,a
        ld a,(V_RS)
        ld sp,(V_SP)
        ld r,a
        ld a,c
        nextreg SSLOT,a
        ld a,b
        nextreg 7,a
        pop bc
        pop af
        ENDM

; ---- the 4 CALL plotter.entry sites: CALL h_plot -------------------------------------------------------------
; The plotter runs at the caller's SP (it saves SP in game memory): the caller's return goes to the state page for a
; moment and h_after takes its place. The plotter reads no register (A, F, BC, DE, HL are free before it).
h_plot: pop hl                  ; the caller's return
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,SSLOT
        out (c),a
        inc b
        in a,(c)
        ld e,a
        nextreg SSLOT,SPAGE
        ld (V_RET),hl
        dec b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_CSPD),a           ; the caller's speed
        dec b                   ; the beam line, high bit first (no retry: a fixed M1 count for R; a read across
        ld a,0x1E               ; line 255/256 or the frame's end only shortens this window)
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld l,a
        dec b
        ld (V_L0),hl            ; the window starts: the plotter's original time is waited out after show
        ld a,7
        out (c),a               ; NextReg 7 selected again
        nextreg 7,3
        ld a,e
        nextreg SSLOT,a
        ld hl,h_after
        push hl
        jp SITE_PLOTTER_ENTRY   ; the original plotter at 28 MHz, at the caller's SP
h_after:
        push hl                 ; the caller's return goes here at the exit
        ENTER
        ld a,(V_CSPD)
        ld (V_SPD),a            ; the caller's speed, read before the plotter
        call show
        call pwait
        call putret
        ld a,D_PLOT
        call rset
        exx
        pop bc
        pop de
        pop hl
        exx
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(V_SPD)
        ld b,a
        ld a,(V_PG)
        ld c,a
        ld a,(V_RS)
        ld sp,(V_SP)
neg_r:  ld r,a
        ld a,c
        nextreg SSLOT,a
        ld a,b
neg_spd:
        nextreg 7,a
        pop bc
        pop af
        ret

; ---- local.slots.blank (LD HL,slot 1 +5): JP h_blank ---------------------------------------------------------
h_blank:
        ENTER
neg_blank:
        call hide15
        LEAVE D_JP
        ld hl,SITE_FIGURE_TABLE+0x25    ; the displaced LD HL,nn (slot 1's x)
        jp SITE_LOCAL_SLOTS_BLANK+3

; ---- local.reset.call.a/b/c (CALL local.slots.reset): CALL h_reset ----------------------------------------------
h_reset:
        ENTER
        call hide_all_sprites
        LEAVE D_CALL
        jp SITE_LOCAL_SLOTS_RESET

; ---- local.play.clear (LD HL,attributes): JP h_clear ----------------------------------------------------------
h_clear:
        ENTER
neg_clr:
        call hide_all_sprites
        LEAVE D_JP
        ld hl,HW_ATTR
        jp SITE_LOCAL_PLAY_CLEAR+3

; ---- screen.clear (LD HL,screen): JP h_cls -------------------------------------------------------------------
h_cls:  ENTER
        call hide_all_sprites
        LEAVE D_JP
        ld hl,HW_SCREEN
        jp SITE_SCREEN_CLEAR+3
rom_end:

; ================================ the state page's code (slot 3) =================================================
        ORG PCODE
rset:   ld b,a                  ; A = delta -> V_RS = bit 7 of V_RB, (V_RB + delta) in bits 6:0
        ld a,(V_RB)
        ld c,a
        add a,b
        and 0x7F
        ld b,a
        ld a,c
        and 0x80
        or b
        ld (V_RS),a
        ret

; putret: the caller's return into the word h_after pushed (above AF, BC on the game's stack)
putret: ld hl,(V_SP)
        ld de,4
        add hl,de
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
        ret

; hide4: A = first sprite: four sprites off. hide15: sprites of slots 1-5. hide_all_sprites: all 24.
hide15: ld a,4
        ld e,4*(NSLOT-1)
        jr hd
hide_all_sprites:
        xor a
        ld e,4*NSLOT
        jr hd
hide4:  ld e,4
hd:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        xor a
hd_l:   out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a            ; attribute 3 = 0: not shown, no fifth byte
        dec e
        jr nz,hd_l
        ret

; line: HL = the beam line (NR 0x1E bit 0, NR 0x1F), read until the high bit holds; NextReg 7 selected again
line:   ld bc,HW_PORT_NEXT_REG_SELECT
ln_a:   ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        ld h,a
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        dec b
        ld l,a
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        cp h
        jr nz,ln_a
        ld a,7
        out (c),a
        ret

; pwait: until PLOTLN lines (>> the caller's speed) have passed since V_L0 (the window: the plotter at 28 MHz, the
; sprites, any builds, then the original plotter's time); no wait once past; gives up after 65535 polls
pwait:  ld a,(V_CSPD)
        ld b,a
        ld a,PLOTLN
        inc b
        jr pw_s
pw_h:   srl a
pw_s:   djnz pw_h
        ld e,a
        ld d,0
        ld hl,0xFFFF
        ld (V_POLL),hl
pw_l:   push de
        call line
        pop de
        ld bc,(V_L0)
        or a
        sbc hl,bc
        jr nc,pw_p
        ld bc,312
        add hl,bc
pw_p:   or a
        sbc hl,de
        ret nc
        ld hl,(V_POLL)
        dec hl
        ld (V_POLL),hl
        ld a,h
        or l
        ret z
        jr pw_l

; HL < 192 -> carry
lt192:  ld a,h
        or a
        ret nz
        ld a,l
        cp 192
        ret

; A = Spectrum colour + 8 x BRIGHT -> A = Next colour
col8:   ld hl,COLS
        add a,l
        ld l,a
        ld a,(hl)
        ret

; ---- show: every slot's sprites from its record (after the plotter) --------------------------------------------
show:   ld hl,V_PASS
        inc (hl)
        xor a
        ld (V_NB),a
        ld (V_DMASK),a
        ld (V_DEF),a
sh_top: xor a
        ld (V_I),a
sh_l:   ld a,(V_I)
        rrca
        rrca
        rrca                    ; x 32: the record
        ld ixl,a
        ld ixh,SITE_FIGURE_TABLE>>8
        ld l,(ix+2)
        ld h,(ix+3)             ; the drawn image
        ld (V_IMG),hl
        push hl
        ld de,SITE_LOCAL_BLANK_GFX
        or a
        sbc hl,de
        call lt192
        pop hl
        jp c,sh_hide            ; an empty slot
        ld de,SITE_LOCAL_BURST_GFX
        or a
        sbc hl,de
        call lt192
neg_burst:
        jp c,sh_hide            ; the burst: an effect on the ULA
        ld l,(ix+0)
        ld h,(ix+1)             ; the drawn row-table entry
        ld a,(ix+4)
        add a,(hl)              ; its low byte + the byte column, as the plotter adds them
        inc hl
        ld h,(hl)
        ld l,a
        and 31
        add a,a
        add a,a
        add a,a
        add a,31                ; sprite x = pixel x + 32 - 1 (the margin)
        ld (V_X),a
        ld a,0
        adc a,0
        ld (V_X8),a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,h
        and 7
        or b
        add a,31                ; sprite y = the first line's screen row + 32 - 1
        ld (V_Y),a
        ld a,(ix+9)             ; the figure's own ink (the game's record), BRIGHT
        and 7
        or 8
        call col8
        ld (V_INK),a
        ld a,(V_I)              ; its kind: slot 0 the wizard, 1-4 monsters, 5 the axe
        or a
        jr z,sh_kd
        cp NSLOT-1
        ld a,1
        jr c,sh_kd
        inc a
sh_kd:  ld (V_KIND),a
        call lookup
        jp c,sh_top             ; the cache was emptied: every slot again
        ld a,(V_DEF)
        or a
        jr z,sh_got
        xor a                   ; deferred: no sprite this pass (the plotter's XOR figure shows on the ULA)
        ld (V_DEF),a
        ld a,(V_I)
        ld b,a
        inc b
        ld a,0x80
sh_dm:  rlca
        djnz sh_dm
        ld hl,V_DMASK
        or (hl)
        ld (hl),a
        jp sh_hide
sh_got: ld a,(V_I)
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a          ; sprite palette entry 1 of the slot's offset: the only entry written while it runs
        ld a,(V_INK)
        nextreg 0x41,a
        ld a,(V_I)
        add a,a
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a               ; four sprites a slot: top left, top right, bottom left, bottom right
        ld e,0
sh_s:   ld a,e                  ; x = base + 16 on the right
        and 1
        rlca
        rlca
        rlca
        rlca
        ld d,a
        ld a,(V_X)
        add a,d
        out (0x57),a
        ld a,(V_X8)
        adc a,0
        ld d,a                  ; x bit 8
        ld a,e
        and 2
        rlca
        rlca
        rlca
        ld c,a
        ld a,(V_Y)
        add a,c
        out (0x57),a
        ld a,(V_I)
        rlca
        rlca
        rlca
        rlca
        or d
        out (0x57),a            ; palette offset = the slot, x bit 8
        ld a,(V_E)              ; patterns 4e..4e+3: the 8-bit slot is 2e + k / 2, its half k & 1
        add a,a
        ld c,a
        ld a,e
        rrca
        and 1
        add a,c
        or 0xC0                 ; shown, fifth byte
        out (0x57),a
        ld a,e
        and 1
        rrca
        rrca                    ; bit 6 = the second half
        or 0x80                 ; 4-bit
        out (0x57),a
        inc e
        ld a,e
        cp 4
        jr nz,sh_s
        jr sh_n
sh_hide:
        ld a,(V_I)
        add a,a
        add a,a
        call hide4
sh_n:   ld a,(V_I)
        inc a
        ld (V_I),a
        cp NSLOT
        jp nz,sh_l
        ret

; ---- lookup: V_IMG -> V_E (built if new or rewritten); carry = the cache was emptied (restart the pass) ---------
lookup: push ix
        ld hl,(V_IMG)
        ld a,l
        and 0xF0
        ld b,a
        ld a,h
        and 0x0F
        or b
        rrca
        rrca
        rrca
        rrca                    ; (image >> 4) & 0xFF
        ld l,a
        ld h,DIR>>8
        ld (V_DP),hl
        ld a,(hl)
        or a
        jr z,lk_new
        dec a
        ld (V_E),a
        call eptr
        ld de,(V_IMG)
        ld a,(hl)
        cp e
        jr nz,lk_col
        inc l
        ld a,(hl)
        cp d
        jr nz,lk_col
        inc l
neg_cmp:
        call cmp48
        jr nz,lk_rb             ; the same address, other bytes: rebuilt in place
lk_ok:  call stamp
        pop ix
        or a
        ret
lk_rb:  call avail
        jp nc,lk_def
        jr lk_b
lk_col: call avail
        jr nc,lk_def
        call isused             ; the directory's entry holds another image: reused if this pass has not used it
        jr nz,lk_b
        jr lk_n2
lk_new: call avail
        jr nc,lk_def
lk_n2:  ld a,(V_NE)
        cp NENT
        jr c,lk_al
        ; full: evict the next entry this pass has not used
        ld b,NENT
lk_v:   ld a,(V_VIC)
        inc a
        and NENT-1
        ld (V_VIC),a
        ld (V_E),a
        call isused
        jr nz,lk_ev
        djnz lk_v
        ld hl,DIR               ; none (never with six slots): emptied, the pass restarts
        xor a
        ld b,a
lk_z:   ld (hl),a
        inc l
        djnz lk_z
        ld (V_NE),a
        ld hl,(V_EMP)
        inc hl
        ld (V_EMP),hl
        ld a,1
        ld (V_RST),a
        nextreg LIBSLOT,0
        pop ix
        scf
        ret
lk_ev:  call eptr               ; the victim's directory byte cleared if it points at the victim
        ld a,(hl)
        inc l
        ld h,(hl)
        call dirb
        ld h,DIR>>8
        ld a,(V_E)
        inc a
        cp (hl)
        jr nz,lk_e2
        ld (hl),0
lk_e2:  ld hl,(V_EVI)           ; counted as an eviction
        inc hl
        ld (V_EVI),hl
        ld a,(V_E)
        inc a
        ld hl,(V_DP)
        ld (hl),a
        jr lk_b
lk_al:  ld (V_E),a
        inc a
        ld (V_NE),a
        ld hl,(V_DP)
        ld (hl),a
lk_b:   call build
        jp lk_ok

lk_def: ld a,1                  ; no build left this call: the slot waits a pass
        ld (V_DEF),a
        pop ix
        or a
        ret
nbfull: ld a,(V_NB)             ; carry = a build is still allowed this call
        cp NBMAX
        ret

; avail: the picture V_IMG of kind V_KIND into SR; carry = it can be had now: from the library (its page left in the
; window) or built at run time (builds left this call)
avail:  ld hl,(V_IMG)
        ld (SR),hl
        ld de,SR+2
        ld bc,48
        ldir
        ld a,(V_KIND)
        ld (de),a
        call libf
        ld a,0
        adc a,0
        ld (V_LIB),a
        jp z,nbfull
        scf
        ret

; libf: carry = the library holds SR (address, 48 bytes and kind all equal): V_LHL = its patterns, the page left in
; the window; else the window is given back
libf:   nextreg LIBSLOT,LIBPG
        ld hl,(SR)
        REPT 4
        srl h
        rr l
        ENDR
        ld a,(V_KIND)           ; the wizard's table, then the others'
        or a
        ld a,h
        jr z,lf_t
        add a,0x10
lf_t:   add a,LIB>>8
        ld h,a
        ld a,(hl)               ; page number x 16 + place in the page
        cp 0xFF
neg_use:
        jr z,lf_no
        ld c,a
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,LIBPG+1
        nextreg LIBSLOT,a
        ld a,c
        and 15
        ld b,a                  ; place
        rrca
        rrca
        and 0xC0
        ld l,a
        ld a,b
        srl a
        srl a
        add a,(LIB+0x1C00)>>8
        ld h,a                  ; its record
        ld a,b
        add a,a
        add a,LIB>>8
        ld (V_LHL+1),a
        xor a
        ld (V_LHL),a
        ld de,SR
        ld b,51
lf_c:   ld a,(de)
        cp (hl)
neg_lcmp:
        jr nz,lf_no
        inc de
        inc hl
        djnz lf_c
        scf
        ret
lf_no:  nextreg LIBSLOT,0
        or a
        ret

; libup: the library's 512 pattern bytes into entry V_E
libup:  ld a,(V_E)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(V_LHL)
        ld bc,0x005B            ; not-address: the patterns' port
        ld d,8
lu_l:
        REPT 64
        outinb
        ENDR
        dec d
        jp nz,lu_l
        nextreg LIBSLOT,0
        ret

; isused: entry V_E -> Z = this pass used it (USE = V_PASS)
isused: ld a,(V_E)
        add a,USE&0xFF
        ld l,a
        ld h,USE>>8
        ld a,(V_PASS)
        cp (hl)
        ret
stamp:  ld a,(V_E)
        add a,USE&0xFF
        ld l,a
        ld h,USE>>8
        ld a,(V_PASS)
        ld (hl),a
        ret
; dirb: A = image low byte, H = high -> L = (image >> 4) & 0xFF
dirb:   and 0xF0
        ld l,a
        ld a,h
        and 0x0F
        or l
        rrca
        rrca
        rrca
        rrca
        ld l,a
        ret

eptr:   ld a,(V_E)              ; HL = ENT + 64 x entry
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,ENT
        add hl,de
        ret

; DE = the image, HL = the entry's copy (64-aligned block): Z = the same 48 bytes and kind
cmp48:
        REPT 48
        ld a,(de)
        cp (hl)
        ret nz
        inc de
        inc l
        ENDR
        ld a,(V_KIND)
        cp (hl)
        ret

; ---- build: entry V_E from image V_IMG: copy, holes, two 4-bit patterns -------------------------------------------
build:  ld hl,(V_MISS)
        inc hl
        ld (V_MISS),hl
        call eptr
        ex de,hl
        ld hl,SR
        push de
        ld bc,51
        ldir                    ; address, the 48 bytes as built, kind
        pop hl
        ld a,(V_LIB)
        or a
        jp nz,libup
        ld a,(V_NB)
        inc a
        ld (V_NB),a
        ld bc,(V_RTB)
        inc bc
        ld (V_RTB),bc
        inc hl
        inc hl                  ; the copy
        push hl
        ld de,CB
        ld b,48
bd_c:   ld a,(hl)
        cpl
        ld (de),a
        inc hl
        inc de
        djnz bd_c
        ld ix,CB                ; CR: each row reversed; OB: the box edge
        ld b,16
bd_r:   ld h,REV>>8
        ld l,(ix+2)
        ld a,(hl)
        ld (ix+0x30),a
        ld l,(ix+1)
        ld a,(hl)
        ld (ix+0x31),a
        ld l,(ix+0)
        ld a,(hl)
        ld (ix+0x32),a
        ld a,(ix+0)
        and 0x80
        ld (ix+0x60),a
        xor a
        ld (ix+0x61),a
        ld a,(ix+2)
        and 0x01
        ld (ix+0x62),a
        inc ix
        inc ix
        inc ix
        djnz bd_r
        ld hl,CB                ; rows 0 and 15: every clear pixel is on the edge
        ld de,OB
        ld bc,3
        ldir
        ld hl,CB+45
        ld de,OB+45
        ld bc,3
        ldir
bd_f:   ld ix,CB+3              ; flood: down then up until the up sweep changes no row (then fixed)
        ld b,15
bd_d:   push bc
        ld a,(ix+0x5D)
        and (ix+0)
        or (ix+0x60)
        ld d,a
        ld a,(ix+0x5E)
        and (ix+1)
        or (ix+0x61)
        ld e,a
        ld a,(ix+0x5F)
        and (ix+2)
        or (ix+0x62)
        ld c,a
        call hfill
        call rstore
        inc ix
        inc ix
        inc ix
        pop bc
        djnz bd_d
        xor a
        ld (V_CH),a
        ld ix,CB+42
        ld b,15
bd_u:   push bc
        ld a,(ix+0x63)
        and (ix+0)
        or (ix+0x60)
        ld d,a
        ld a,(ix+0x64)
        and (ix+1)
        or (ix+0x61)
        ld e,a
        ld a,(ix+0x65)
        and (ix+2)
        or (ix+0x62)
        ld c,a
        call hfill
        call rstore
        dec ix
        dec ix
        dec ix
        pop bc
        djnz bd_u
        ld a,(V_CH)
        or a
        jr nz,bd_f
        ld hl,OB                ; HB = clear and not reached
        ld de,CB
        ld ix,HB
        ld b,48
bd_h:   ld a,(hl)
        cpl
        ex de,hl
neg_hole:
        and (hl)
        ex de,hl
        ld (ix+0),a
        inc hl
        inc de
        inc ix
        djnz bd_h
        ; ---- the three parts as 32-bit rows (box row r = buffer row r + 1), then the four patterns
        ld hl,WK
        ld de,WK+1
        ld (hl),0
        ld bc,319
        ldir
        pop hl                  ; the copy
        ld de,WIK+8
        call wide
        ld hl,HB
        ld de,WHO+8
        call wide
        ld hl,WIK
        ld de,WHO
        ld ix,WSO
        ld b,80
bd_s:   ld a,(de)
        or (hl)
        ld (ix+0),a
        inc hl
        inc de
        inc ix
        djnz bd_s
        ld ix,WSO+4             ; outline: the neighbours of body + inside, less body + inside (box rows 0..17)
        ld iy,WOU+4
        ld b,18
bd_o:   push bc
        ld d,(ix+0)
        ld e,(ix+1)
        ld b,(ix+2)
        ld c,(ix+3)
        ld h,d
        ld l,e
        push bc
        srl d
        rr e
        rr b
        rr c                    ; moved right
        ld (V_R),de
        ld (V_R+2),bc
        pop bc
        ld d,h
        ld e,l
        sla c
        rl b
        rl e
        rl d                    ; moved left
        ld a,d
        ld hl,V_R+1
        or (hl)                 ; DE stored low byte first: E at V_R, D at V_R+1
        or (ix-4)
        or (ix+4)
        ld h,a
        ld a,(ix+0)
        cpl
        and h
neg_out:
        ld (iy+0),a
        ld a,(V_R)
        or e
        or (ix-3)
        or (ix+5)
        ld h,a
        ld a,(ix+1)
        cpl
        and h
        ld (iy+1),a
        ld a,(V_R+3)
        or b
        or (ix-2)
        or (ix+6)
        ld h,a
        ld a,(ix+2)
        cpl
        and h
        ld (iy+2),a
        ld a,(V_R+2)
        or c
        or (ix-1)
        or (ix+7)
        ld h,a
        ld a,(ix+3)
        cpl
        and h
        ld (iy+3),a
        ld bc,4
        add ix,bc
        add iy,bc
        pop bc
        dec b
        jp nz,bd_o
        ld a,(V_KIND)           ; the kind's three entry bytes into the AND operands
        ld c,a
        add a,a
        add a,c
        ld c,a
        ld b,0
        ld hl,KTAB
        add hl,bc
        ld a,(hl)
        ld (k_b+1),a
        inc hl
        ld a,(hl)
        ld (k_i+1),a
        inc hl
        ld a,(hl)
        ld (k_o+1),a
        ld a,(V_E)              ; patterns 4e..4e+3 = two 8-bit slots from 2e
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld ix,WHO+4             ; top left: byte columns 0-1
        ld b,16
        call emit
        ld ix,WHO+6             ; top right
        ld b,16
        call emit
        ld ix,WHO+68            ; bottom left: box rows 16, 17, the rest empty
        ld b,2
        call emit
        call zeros
        ld ix,WHO+70
        ld b,2
        call emit
        call zeros
        ret
nx3:    inc ix
        inc ix
        inc ix
        inc iy
        inc iy
        inc iy
        ret

; wide: HL = 16 rows of 3 bytes -> DE = 16 rows of 4, one pixel to the right (the margin)
wide:   ld b,16
wd_l:   push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push de
        ld e,(hl)
        inc hl
        xor a
        srl c
        rr b
        rr e
        rra
        ex (sp),hl              ; HL = the row in the buffer, the source pushed
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),a
        inc hl
        ex de,hl
        pop hl
        pop bc
        djnz wd_l
        ret

; emit: IX = WHO + row + column, B = rows: 16 pixels a row (2 mask bytes) -> 8 pattern bytes
emit:   push bc
        ld e,(ix-80)
        ld c,(ix+0)
        ld b,(ix+80)
        call pbyte
        ld e,(ix-79)
        ld c,(ix+1)
        ld b,(ix+81)
        call pbyte
        ld bc,4
        add ix,bc
        pop bc
        djnz emit
        ret
; pbyte: E body, C inside, B outline (8 pixels) -> 4 pattern bytes
pbyte:  ld h,MT>>8
        ld iyl,4
pb_l:   ld l,e
        ld a,(hl)
k_b:    and 0x11
        ld d,a
        ld l,c
        ld a,(hl)
k_i:    and 0x22
        or d
        ld d,a
        ld l,b
        ld a,(hl)
k_o:    and 0x33
        or d
        out (0x5B),a
        inc h
        dec iyl
        jr nz,pb_l
        ret
zeros:  xor a                   ; 14 empty rows of a pattern
        ld b,112
zr_l:   out (0x5B),a
        djnz zr_l
        ret

; rstore: D E C = the row's reached pixels: changed -> V_CH, stored
rstore: ld a,d
        xor (ix+0x60)
        ld b,a
        ld a,e
        xor (ix+0x61)
        or b
        ld b,a
        ld a,c
        xor (ix+0x62)
        or b
        ret z
        ld a,1
        ld (V_CH),a
        ld (ix+0x60),d
        ld (ix+0x61),e
        ld (ix+0x62),c
        ret

; hfill: D E C (left to right) = seeds inside the row's clear pixels (IX = its CB row) -> every clear run that holds
; a seed. Leftward by the carry of CB + seeds; rightward the same in the bit-reversed row.
hfill:  ld a,(ix+2)
        add a,c
        ld l,a
        ld a,(ix+1)
        adc a,e
        ld h,a
        ld a,(ix+0)
        adc a,d
        xor (ix+0)
        and (ix+0)
        or d
        ld d,a
        ld a,h
        xor (ix+1)
        and (ix+1)
        or e
        ld e,a
        ld a,l
        xor (ix+2)
        and (ix+2)
        or c
        ld c,a
        ld h,REV>>8             ; reversed: C' = rev C (left), E' = rev E, D' = rev D (right)
        ld l,c
        ld c,(hl)
        ld l,e
        ld e,(hl)
        ld l,d
        ld d,(hl)
        ld a,(ix+0x32)
        add a,d
        ld l,a
        ld a,(ix+0x31)
        adc a,e
        ld h,a
        ld a,(ix+0x30)
        adc a,c
        xor (ix+0x30)
        and (ix+0x30)
        or c
        ld c,a
        ld a,h
        xor (ix+0x31)
        and (ix+0x31)
        or e
        ld e,a
        ld a,l
        xor (ix+0x32)
        and (ix+0x32)
        or d
        ld d,a
        ld h,REV>>8             ; back: left = rev D', middle = rev E', right = rev C'
        ld l,d
        ld a,(hl)
        ld l,c
        ld c,(hl)
        ld d,a
        ld l,e
        ld e,(hl)
        ret

page_end:
        SAVEBIN "wl_page.bin",PCODE,page_end-PCODE

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        nextreg 0x40,0
        xor a
        ld b,a
st_p:   nextreg 0x41,a          ; every index black (index 0 transparent; 2 inside and 3 outline stay black)
        djnz st_p
        ld d,0                  ; entries 4-15 of each slot's offset: the Spectrum's colours, for painting
st_o:   ld a,d
        add a,4
        nextreg 0x40,a
        ld hl,st_cols
        ld b,12
st_c:   ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz st_c
        ld a,d
        add a,16
        ld d,a
        cp NSLOT*16
        jr nz,st_o
        xor a
        nextreg 0x4B,0          ; index 0 transparent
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
st_cols: db 0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xFF,0xFC,0x1F,0x1C,0xE0   ; blue .. white, bright white .. bright red
setup_end:

        SAVEBIN "wl_rom.bin",h_plot,rom_end-h_plot
        SAVEBIN "wl_setup.bin",setup,setup_end-setup

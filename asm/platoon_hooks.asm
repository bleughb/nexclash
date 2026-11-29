; Platoon (Ocean 1988, 128K): every masked figure draw becomes 4-bit hardware sprites; scenery,
; HUD and text stay on the ULA.
;
; The game restores the scenery cells of a back buffer (threaded rows at 0xE5CE-0xFCEB: screen
; address, 32 bytes, return address), draws its figures into it with masks, waits for the
; interrupt and copies the buffer to the screen with interrupts off (games/platoon.md).
;
; Draws: the game's OWN routine runs three times: on the game's buffer at the caller's speed (the
; original draw and time, so the screen stays the original's), then at 28 MHz with MMU slot 7
; (0xE000-0xFFFF, where the buffer is) mapped to plane Z (buffer area zero) and to plane F (buffer
; area 0xFF). Z ends as the image bits and F as mask | image: a pixel is figure ink where Z = 1,
; opaque paper where F = 0 and transparent elsewhere, later draws over earlier ones as in the
; original. The 28 MHz runs go to the pace debt.
; An interrupt during a run arrives through the plane's vector at 0xFDFD: isr_w maps the game
; page back and runs the game's handler on the game stack, then maps the plane again.
;
; Copy: the hook builds the sprites from the planes (one 16x16 tile per touched screen square,
; each pixel in its 8x8 cell's ink or paper, as the original shows it), waits for the bottom
; border, copies the threaded rows to the screen at 28 MHz, shows the new sprites, and waits
; until the original copy would have ended (pace window). Interrupts stay off throughout, as in
; the original copy. Sprites go off when no copy has come for IDLE_MAX frames (menus, panels).
;
; Sites (original bytes checked by nexclash/platoon.py; overlays 1 and 2 are patched in the banks
; they are stored in, so the game's own exchange brings the hooks in with the code):
;   0x82F9 F5 F5 3A  jungle figures              -> JP h_82f9
;   0x7BF9 DD 7E 00  jungle shots                -> JP h_7bf9
;   0x812A F3 ED 73  jungle copy                 -> JP h_c0
;   0x8BA6 F5 21 23  overlay 1 figures           -> JP h_8ba6
;   0x8A7C F3 ED 73  overlay 1 copy              -> JP h_c1
;   0x84ED CD F2 84  overlay 2 figures           -> JP h_84ed
;   0x8659 CD 5E 86  overlay 2 mirrored figures  -> JP h_8659
;   0x7A6A CD 6F 7A  overlay 2 small figures     -> JP h_7a6a
;   0x88E4 ED 73 3D  overlay 2 copy              -> JP h_c2
;   0x856C 21 47 58  jungle squad panel          -> JP h_panel
;   0x851F 06 09 0E  overlay 1 opaque column     -> JP h_851f
;   0x6876 F4 82 68  interrupt handler           -> JP isr_h

        DEVICE ZXSPECTRUMNEXT
        DEFINE HLIB_PACE_LEAN
HLIB_V_PACE  EQU 0xFE40         ; 26 bytes, game bank 0 (IM 2 table bytes 0xFE0A-0xFEFE: never read, the bus byte is 0xFF)
HLIB_PACE_NL EQU 311            ; 128K timing, 50 Hz
        INCLUDE "lib/hlib_speed.asm"

ZPG     EQU 32                  ; plane Z (Next 8K pages)
TPG     EQU 40                  ; 16 pages of nibble tables (attribute / 16)
FPG     EQU 33                  ; plane F
HPG     EQU 34                  ; hook work page, MMU slot 0 inside the copy hook only
GPG7    EQU 1                   ; the game's page at slot 7 (bank 0 upper half)
IDLE_MAX EQU 8                  ; frames without a copy before the sprites go off
MAXT    EQU 64                  ; tiles a picture (one pattern half)
K_RUN2  EQU 10                  ; runs 2 + 3 debt: run 1 lines x 10 / 2 (28 MHz is about 6.5x the original)
A_HOOK  EQU 14                  ; a draw hook's fixed extra time, 1/16 lines (calibrated on the JNext pace run)
A_ISRW  EQU 8                   ; isr_w's extra time, 1/16 lines
LATE    EQU 330                 ; window lines after which the picture is shown at once (no border wait)

; ---- game bank 0, 0xFE60-0xFE7F (slot 7 = game page; 0xFE00-0xFE09 is the start's key wait) ----
V_GSP   EQU 0xFE60              ; game SP at a draw hook's entry (the saved inputs)
V_CUR   EQU 0xFE62              ; plane page at slot 7 during a run, else 0
V_HALF  EQU 0xFE63              ; pattern half being shown
V_NSPR  EQU 0xFE64              ; sprites shown
V_IDLE  EQU 0xFE65              ; frames since the last copy
V_SPD   EQU 0xFE66              ; draw hook speed latch
V_L0    EQU 0xFE67              ; line before run 1 (2 bytes)
V_BUF   EQU 0xFE70              ; copy: buffer start
V_END   EQU 0xFE72              ; copy: the original's exit (LD SP,nn / EI ...)
V_CSP   EQU 0xFE74              ; copy: game SP
V_ROWS  EQU 0xFE76              ; copy: rows in the buffer
V_SPC   EQU 0xFE78              ; copy speed latch
V_LAST  EQU 0xFE79              ; section of the last copy (planes emptied when it changes)
V_IH    EQU 0xFE7A              ; isr_w: HL
V_MAGIC EQU 0xFE7E              ; 0xA55A once the state above is zeroed
; ---- planes Z and F, same address in both ----
V_ZSP   EQU 0xFE80              ; isr_w: SP inside the plane
V_ZHL   EQU 0xFE82              ; draw hook: HL across the map
; ---- page HPG at slot 0 (copy hook) ----
CTABS   EQU 0x0000              ; attribute x 16: pixel pair z1 z0 f1 f0 -> two nibbles (nexclash/platoon.py)
ROWADDR EQU 0x1000              ; 192 x 2: buffer address of each screen pixel row (0 = none)
ATTROW  EQU 0x1180              ; 24 x 2: buffer address of each cell row's attributes
DIRTY   EQU 0x1200              ; 12 x 16 tiles: 1 = touched
SPRL    EQU 0x1300              ; MAXT x 5 sprite attribute bytes
PATBUF  EQU 0x1500              ; 128 bytes: one pattern
V_NEWH  EQU 0x1600              ; half being built
V_TILE  EQU 0x1601              ; tile index (row * 16 + column)
V_NT    EQU 0x1602              ; tiles built
V_ROW   EQU 0x1603              ; pixel row inside the tile
V_SPS   EQU 0x1604              ; SP while the scan pops the planes
V_WBUF  EQU 0x1606              ; buffer start the row tables were walked for
V_WROWS EQU 0x1608              ; rows counted by that walk
V_T     EQU 0x160A              ; byte 0: page, table high; byte 1: page, table high
V_SL    EQU 0x160E              ; next sprite list entry
HSTK    EQU 0x1FF0              ; copy hook stack

        ORG 0x2000

; ---- trampolines: the displaced instructions, then the original ----
t_82f9: push af
        push af
        ld a,(0x5F99)
        jp 0x82FE
t_8ba6: push af
        ld hl,0x8323
        jp 0x8BAA

; ---- one draw hook: the routine at tramp twice, Z at the caller's speed, F at 28 MHz ----
        MACRO POPIN
        ex af,af'
        pop af
        ex af,af'
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM
; One draw hook: the routine at tramp three times. Run 1 at the caller's speed on the game's buffer
; (the original's draw and time), runs 2 and 3 at 28 MHz on planes Z and F (their time goes to the
; debt). The inputs stay on the game stack at V_GSP between the runs.
        MACRO DRAWHOOK tramp, r0, ra, rb
        push af
        push bc
        push de
        push hl
        push ix
        ex af,af'
        push af
        ex af,af'
        ld (V_GSP),sp
        call hlib_line
        ld (V_L0),hl
        POPIN
        ld sp,(V_GSP)           ; run 1 pushes below the saved inputs
        call tramp
r0:     ld sp,(V_GSP)
        call run1_done          ; debt for runs 2 and 3 from run 1's lines; 28 MHz
        ld a,ZPG
        ld (V_CUR),a
        POPIN
        nextreg 0x57,ZPG
        ld (V_ZHL),hl
        ld hl,ra
        push hl
        ld hl,(V_ZHL)
        jp tramp
ra:     nextreg 0x57,GPG7
        ld sp,(V_GSP)
        ld a,FPG
        ld (V_CUR),a
        POPIN
        nextreg 0x57,FPG
        ld (V_ZHL),hl
        ld hl,rb
        push hl
        ld hl,(V_ZHL)
        jp tramp
rb:     nextreg 0x57,GPG7
        push af
        xor a
        ld (V_CUR),a
        ld a,(V_SPD)
        nextreg 0x07,a
        pop af
        ENDM

h_82f9: DRAWHOOK t_82f9, h_82f9_0, h_82f9_a, h_82f9_b
        ret
h_8ba6: DRAWHOOK t_8ba6, h_8ba6_0, h_8ba6_a, h_8ba6_b
        ret
h_84ed: DRAWHOOK 0x84F2, h_84ed_0, h_84ed_a, h_84ed_b
        ei
        ret
h_8659: DRAWHOOK 0x865E, h_8659_0, h_8659_a, h_8659_b
        ei
        ret
h_7a6a: DRAWHOOK 0x7A6F, h_7a6a_0, h_7a6a_a, h_7a6a_b
        ei
        ret
; jungle shots: the cell test that ends a shot stays the original's; the draw loop is the hook's
h_7bf9: ld a,(ix+0)
        cp 0xCB
        jr c,.d
        cp 0xDC
        jr nc,.d
        ld ix,0x5F90
        jp 0x7CC7
.d:     DRAWHOOK 0x7C0B, h_7bf9_0, h_7bf9_a, h_7bf9_b
        ret

; run1_done: game page mapped, inputs under SP + 2. Debt += run 1 lines x K_RUN2 / 2 + A_HOOK;
; then 28 MHz with the caller's speed latched. AF, BC, DE, HL lost.
run1_done:
        call hlib_line
        ld de,(V_L0)
        or a
        sbc hl,de
        jr nc,.p
        ld de,HLIB_PACE_NL
        add hl,de
.p:     ld a,h
        or a
        jr z,.s
        ld hl,255               ; a run past an interrupt: cap
.s:     ld a,l
        ld h,0
        ld e,a
        ld d,0
        ld b,K_RUN2 - 1
.m:     add hl,de
        djnz .m
        srl h
        rr l
        ld de,A_HOOK
        add hl,de
        call hlib_debt_add
        HLIB_SPEED_IN_ABC V_SPD
        ret

; ---- interrupt during a run (vector of planes Z and F): the game's handler on the game page ----
isr_w:  ld (V_ZSP),sp           ; in the plane
        nextreg 0x57,GPG7
        ld (V_IH),hl
        ld hl,(V_GSP)
        ld sp,hl                ; under the saved inputs
        ld hl,.back
        push hl
        ld hl,(0xFDFE)          ; the game's current handler
        push hl
        ld hl,(V_IH)
        ret                     ; into the handler; its RETI comes to .back with interrupts on
.back:  di
        push af                 ; game page: decide, restore AF, then map the plane
        ld a,(V_CUR)
        cp ZPG
        jr nz,.f
        pop af
        nextreg 0x57,ZPG
        jr .t
.f:     pop af
        nextreg 0x57,FPG
.t:     ld sp,(V_ZSP)
        ei
        ret

; ---- bunker: a nine-row opaque column (0x8523 LDI loop) drawn after the figures covers them ----
; The original loop, then the same nine bytes leave the figure planes (Z = 0, F = 0xFF).
h_851f: ld b,9
        ld c,0xFF
        push de
.l:     ldi
        ld a,0x23
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        djnz .l
        ex (sp),hl              ; HL = first destination; the loop's HL saved
        push af
        push bc
        push de
        ld (V_GSP),sp           ; an interrupt while a plane is mapped runs the handler under this
        ld a,ZPG
        ld c,0
        call .pl
        ld a,FPG
        ld c,0xFF
        call .pl
        pop de
        pop bc
        pop af
        pop hl
        jp 0x852E
.pl:    ld (V_CUR),a
        push hl
        ld de,36
        ld b,9
        nextreg 0x57,a          ; no stack use until the game page is back
.c:     ld (hl),c
        add hl,de
        djnz .c
        nextreg 0x57,GPG7
        pop hl
        xor a
        ld (V_CUR),a
        ret

; ---- the squad panel covers the playfield: sprites off until the next copy ----
h_panel:
        nextreg 0x15,0x00
        ld hl,0x5847
        jp 0x856F

; ---- interrupt handler hook: count frames since the last copy, sprites off when idle ----
isr_h:  push af
        push hl
        ld hl,V_IDLE
        ld a,(hl)
        cp IDLE_MAX
        jr nc,.off
        inc (hl)
        jr .on
.off:   nextreg 0x15,0x00
.on:    pop hl
        pop af
        call p,0x6882
        jp 0x6879

; ---- copy hooks (interrupts off) ----
h_c0:   di
        ld (0x8184),sp
        ld hl,0xE624
        ld de,0x8183
        jr copyhook
h_c1:   di
        ld (0x8AD4),sp
        ld de,0x8AD3
        jr copyhook
h_c2:   ld (0x893D),sp
        ld hl,0xE5CE
        ld de,0x893C
copyhook:
        push af
        push bc
        push ix
        push iy
        push hl                 ; the game fills its IM 2 table (0xFE00-0xFF00) at start, over the hook
        push de                 ; state: zero it once, marked by V_MAGIC
        ld hl,(V_MAGIC)
        ld de,0xA55A
        or a
        sbc hl,de
        jr z,.ready
        ld hl,HLIB_V_PACE
        ld de,HLIB_V_PACE + 1
        ld bc,V_MAGIC - HLIB_V_PACE - 1
        ld (hl),0
        ldir
        ld hl,0xA55A
        ld (V_MAGIC),hl
.ready: pop de
        pop hl
        ld (V_BUF),hl
        ld (V_END),de
        ld (V_CSP),sp
        call hlib_pace_open
        HLIB_SPEED_IN_ABC V_SPC
        nextreg 0x50,HPG
        ld sp,HSTK
        nextreg 0x54,ZPG
        nextreg 0x55,FPG
        call newsec             ; a section change: the planes hold the last section's figures
cp_m:   call walk
        call hlib_pace_tick
        call tiles
        call hlib_pace_tick
        call mirror
cp_t:   call bottom
cp_b:   call publish            ; sprites first: the copy then stays ahead of the beam
        call ulacopy
cp_p:   call hlib_pace_tick
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x50,0xFF
        ld sp,(V_CSP)
        xor a
        ld (V_IDLE),a
        ld hl,(V_ROWS)          ; the original: 92,170 T for 162 rows in JNext = rows x 40 (1/16 lines)
        add hl,hl
        add hl,hl
        add hl,hl               ; x8
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl               ; x32
        add hl,de               ; x40
        ld a,(V_SPC)
        call hlib_pace_wait
        ld a,(V_SPC)
        nextreg 0x07,a
        pop iy
        pop ix
        pop bc
        pop af
        ld hl,(V_END)
        jp (hl)

; walk: the threaded rows from V_BUF -> ROWADDR, ATTROW, V_ROWS (kept while the buffer is the same).
walk:   ld hl,(V_BUF)
        ld de,(V_WBUF)
        or a
        sbc hl,de
        jr nz,.new
        ld hl,(V_WROWS)
        ld (V_ROWS),hl
        ret
.new:   ld hl,ROWADDR
        ld de,ROWADDR + 1
        ld bc,192 * 2 + 24 * 2 - 1
        ld (hl),0
        ldir
        ld ix,(V_BUF)
        ld bc,0
.row:   inc bc
        ld l,(ix+0)
        ld h,(ix+1)             ; screen address
        ld a,h
        cp 0x58
        jr nc,.att
        ld a,l                  ; y = (H & 7) | ((L >> 2) & 0x38) | ((H << 3) & 0xC0)
        rrca
        rrca
        and 0x38
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        rlca
        rlca
        rlca
        and 0xC0
        or e
        ld l,a
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        jr .put
.att:   ld a,l                  ; cell row = (address - 0x5800) / 32
        and 0xE0
        ld e,a
        ld a,h
        and 3
        or e
        rlca
        rlca
        rlca
        and 0x1F
        ld l,a
        ld h,0
        add hl,hl
        ld de,ATTROW
        add hl,de
.put:   push ix
        pop de
        inc de
        inc de                  ; the 32 data bytes
        ld (hl),e
        inc hl
        ld (hl),d
        ld l,(ix+34)
        ld h,(ix+35)
        ld de,36
        add ix,de
        ld de,(V_END)
        or a
        sbc hl,de
        jr nz,.row
        ld (V_ROWS),bc
        ld (V_WROWS),bc
        ld hl,(V_BUF)
        ld (V_WBUF),hl
        ret

; tiles: mark touched 16x16 squares, build their patterns into the hidden half, reset the planes.
; Planes: Z at 0x8000 (buffer address - 0x6000), F at 0xA000 (- 0x4000). Interrupts are off: the
; row test pops the planes with SP.
tiles:  ld hl,DIRTY
        ld de,DIRTY + 1
        ld bc,191
        ld (hl),0
        ldir
        ld (V_SPS),sp
        ld ix,ROWADDR
        ld b,0                  ; y
.y:     ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        or l
        jp z,.ny
        ld de,0x10000 - 0x6000
        add hl,de               ; Z row
        ld sp,hl
        xor a
        DUP 16
        pop de
        or d
        or e
        EDUP
        jr nz,.det
        ld de,0x2000
        add hl,de               ; F row
        ld sp,hl
        ld a,0xFF
        DUP 16
        pop de
        and d
        and e
        EDUP
        inc a
        jr z,.ny
        ld de,0x10000 - 0x2000
        add hl,de               ; Z row again
.det:   ld a,b
        and 0xF0
        ld e,a
        ld d,DIRTY >> 8         ; DIRTY + row * 16
        ld c,16
.x:     ld a,(hl)               ; Z, two bytes
        inc hl
        or (hl)
        jr nz,.mk
        set 5,h                 ; F
        ld a,(hl)
        dec hl
        and (hl)
        inc hl
        res 5,h
        inc a
        jr z,.nm
.mk:    ld a,1
        ld (de),a
.nm:    inc hl
        inc e
        dec c
        jr nz,.x
.ny:    inc ix
        inc ix
        inc b
        ld a,b
        cp 192
        jp nz,.y
cp_s:   ld sp,(V_SPS)
        ; build the marked tiles
        ld hl,SPRL
        ld (V_SL),hl
        ld iy,0                 ; IYL = tiles built
        ld a,(V_HALF)
        xor 1
        ld (V_NEWH),a
        ld hl,DIRTY
.t:     ld a,(hl)
        or a
        jr z,.nt
        ld a,iyl
        cp MAXT
        jr nc,.nt
        push hl
        ld a,l
        ld (V_TILE),a
        call onetile
        pop hl
        inc iyl
.nt:    inc l
        ld a,l
        cp 192
        jr nz,.t
        ld a,iyl
        ld (V_NT),a
        ret

; onetile: pattern of tile V_TILE, uploaded; sprite entry at IX (+5); planes reset. The pattern is
; written backwards with PUSH (interrupts are off), from row 15 to row 0, right to left. A nibble pair
; (z, f) of a cell with attribute a looks up page TPG + a / 16 at slot 3: two bytes at
; 0x6000 + (a & 15) * 0x200 + (z << 4 | f) and + 0x100 (four pixels, left first).
onetile:
        ld (V_SPS),sp
        ld sp,PATBUF + 128
        ld a,15
        ld (V_ROW),a
.r:     ld a,(V_TILE)
        and 0xF0
        ld b,a
        ld a,(V_ROW)
        add a,b                 ; y
        ld b,a
        and 7
        cp 7
        jr nz,.same
        ; cell row: attributes of the tile's two cells -> pages and table bases
        ld a,b
        rrca
        rrca
        and 0x3E
        ld l,a
        ld h,0
        ld de,ATTROW
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        ld hl,0x0707
        jr z,.at
        ld a,(V_TILE)
        and 15
        add a,a
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl                ; L = attribute of byte 0, H = byte 1
.at:    ld a,l
        call tsel
        ld (V_T),de             ; E = page, D = table high, byte 0
        ld a,h
        call tsel
        ld (V_T + 2),de         ; byte 1
.same:  ld l,b
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jr nz,.have
        ld b,a                  ; no row: eight transparent bytes
        ld c,a
        push bc
        push bc
        push bc
        push bc
        jp .next
.have:  ld a,(V_TILE)
        and 15
        add a,a
        inc a                   ; byte 1
        add a,e
        ld l,a
        adc a,d
        sub l
        ld h,a
        ld de,0x10000 - 0x6000
        add hl,de               ; Z of byte 1
        ld d,(hl)
        ld (hl),0
        set 5,h
        ld e,(hl)               ; F of byte 1
        ld (hl),0xFF
        dec hl
        ld a,(hl)               ; F of byte 0
        ld (hl),0xFF
        ld ixl,a
        res 5,h
        ld a,(hl)               ; Z of byte 0
        ld (hl),0
        ld ixh,a
        ; byte 1
        ld a,(V_T + 2)
        nextreg 0x53,a
        ld a,(V_T + 3)
        ld h,a
        ld a,d                  ; low nibbles
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 0x0F
        or l
        ld l,a
        ld c,(hl)
        inc h
        ld b,(hl)
        dec h
        push bc
        ld a,e                  ; high nibbles
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld l,a
        ld a,d
        and 0xF0
        or l
        ld l,a
        ld c,(hl)
        inc h
        ld b,(hl)
        push bc
        ; byte 0
        ld a,(V_T)
        nextreg 0x53,a
        ld a,(V_T + 1)
        ld h,a
        ld d,ixh
        ld e,ixl
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 0x0F
        or l
        ld l,a
        ld c,(hl)
        inc h
        ld b,(hl)
        dec h
        push bc
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld l,a
        ld a,d
        and 0xF0
        or l
        ld l,a
        ld c,(hl)
        inc h
        ld b,(hl)
        push bc
.next:  ld a,(V_ROW)
        sub 1
        ld (V_ROW),a
        jp nc,.r
        ld sp,(V_SPS)
        nextreg 0x53,11         ; game page back at slot 3
        ; pattern number p = half * 64 + tile slot
        ld a,(V_NEWH)
        rrca
        rrca
        add a,iyl
        ld e,a                  ; p
        srl a                   ; 256-byte slot, carry = second 128 bytes
        jr nc,.lo
        or 0x80
.lo:    ld bc,0x303B
        out (c),a
        ld hl,PATBUF
        ld c,0x5B
        DUP 128
        outi
        EDUP
        ld ix,(V_SL)
        ld a,(V_TILE)           ; X = 32 + column * 16, Y = 32 + row * 16
        and 15
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        ld (ix+0),a
        ld a,0
        adc a,a
        ld (ix+2),a
        ld a,(V_TILE)
        and 0xF0
        add a,32
        ld (ix+1),a
        ld a,e
        srl a
        or 0xC0                 ; visible, 5-byte form, N5-N0
        ld (ix+3),a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit pattern, N6 in bit 6
        ld (ix+4),a
        ld de,5
        add ix,de
        ld (V_SL),ix
        ret

; tsel: A = attribute -> E = its table page, D = table high byte at slot 3
tsel:   ld e,a
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        add a,TPG
        ld d,a                  ; page
        ld a,e
        and 0x0F
        add a,a
        add a,0x60
        ld e,d
        ld d,a
        ret

; newsec: on the first copy of a section, both planes back to empty (its pictures start from the ULA).
newsec: ld a,(0x704B)
        ld hl,V_LAST
        cp (hl)
        ret z
        ld (hl),a
        ld hl,0x85CE            ; Z: buffer area 0xE5CE-0xFCFF
        ld de,0x85CF
        ld bc,0x1731
        ld (hl),0
        ldir
        ld hl,0xA5CE            ; F
        ld de,0xA5CF
        ld bc,0x1731
        ld (hl),0xFF
        ldir
        ret

; mirror: overlay 2 reads graphics at 0xE000-0xE5CD (slot 7): copy them into both planes.
mirror: ld a,(0x704B)
        cp 2
        ret nz
        ld hl,0xE000
        ld de,0x8000
        ld bc,0x05CE
        ldir
        ld hl,0xE000
        ld de,0xA000
        ld bc,0x05CE
        ldir
        ret

; bottom: in the paper, wait for the bottom border while the window is young (under LATE lines);
; in the border or the top blank, or late, show at once (ulacopy runs ahead of the beam). Interrupts off.
bottom: call hlib_pace_tick       ; readings under a frame apart (the window spans a wrap)
        call hlib_line
        ld a,h
        or a
        ret nz                  ; 256-310
        ld a,l
        cp 192
        ret nc
        ld hl,(HLIB_V_PACE + 2)
        ld de,LATE
        or a
        sbc hl,de
        ret nc
        jr bottom

; ulacopy: the threaded rows to the screen, as the original copy writes them, from the row the beam is
; on (wrapping to the top), so the copy stays ahead of the beam when it is shown late.
ulacopy:
        call hlib_line
        ld a,h
        or a
        jr nz,.top
        ld a,l
        cp 192
        jr nc,.top
        ld h,0
        add hl,hl
        ld de,ROWADDR
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jr z,.top
        dec de
        dec de                  ; that row's record
        ex de,hl
        ld de,(V_BUF)
        push hl
        or a
        sbc hl,de               ; bytes before it
        ld b,h
        ld c,l
        call div36              ; BC = records before it
        pop hl
        push bc                 ; the records after the wrap
        push hl
        ld hl,(V_ROWS)
        or a
        sbc hl,bc
        ld b,h
        ld c,l
        pop hl
        call .copy              ; from the beam's row to the end
        pop bc
        ld a,b
        or c
        ret z
        ld hl,(V_BUF)
        jr .copy
.top:   ld hl,(V_BUF)
        ld bc,(V_ROWS)
.copy:
.r:     push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        DUP 32
        ldi
        EDUP
        inc hl
        inc hl
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,.r
        ret

; div36: BC = BC / 36 (a whole number of 36-byte records). AF, DE lost.
div36:  push hl
        ld h,b
        ld l,c
        ld bc,0
        ld de,36
.d:     or a
        sbc hl,de
        jr c,.e
        inc bc
        jr .d
.e:     pop hl
        ret

; publish: the new sprites, the old ones hidden, the pattern half flipped, sprites on.
publish:
        xor a
        ld bc,0x303B
        out (c),a
        ld a,(V_NT)
        or a
        jr z,.hide
        ld e,a
        ld hl,SPRL
        ld bc,0x0557
.s:     ld b,5
        otir
        dec e
        jr nz,.s
.hide:  ld a,(V_NSPR)
        ld e,a
        ld a,(V_NT)
        ld d,a
        sub e
        jr nc,.done
        neg
        ld e,a                  ; old sprites to hide
        ld c,0x57
        xor a
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,.h
.done:  ld a,(V_NT)
        ld (V_NSPR),a
        ld a,(V_NEWH)
        ld (V_HALF),a
        nextreg 0x15,0x01
        ret

        INCLUDE "lib/hlib_pace.asm"

rom_end:
        ASSERT rom_end <= 0x3CE0
REGS    EQU 0x3CE0              ; the stub's 20-byte register block (no code)

; ---- colour tables (data, written by nexclash/platoon.py): attribute -> palette index ----
INKT    EQU 0x3E00              ; ink (0x3F00: paper); black 1, normal 2-8, bright 9-15

; ---- setup (stub page, called once before the game starts) ----
        ORG 0xD000
setup:  nextreg 0x4B,0x00       ; sprite transparency: index 0
        nextreg 0x43,0x20       ; edit sprite palette 0
        ld hl,pal
        nextreg 0x40,0x00
        ld b,16
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0x00
        xor a                   ; hide all 128 sprites
        ld bc,0x303B
        out (c),a
        ld c,0x57
        ld e,128
.h:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,.h
        nextreg 0x19,0          ; sprite clip window: the whole ULA area
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x00       ; sprites off until the first copy, sprites over Layer 2 over ULA
        ret
; 9-bit palette (RRRGGGBB, then B0): 0 unused, 1 black, 2-8 normal blue..white, 9-15 bright
pal:    DB 0xE3,0x01, 0x00,0x00
        DB 0x02,0x01, 0xA0,0x00, 0xA2,0x01, 0x14,0x00, 0x16,0x01, 0xB4,0x00, 0xB6,0x01
        DB 0x03,0x01, 0xE0,0x00, 0xE7,0x01, 0x1C,0x00, 0x1F,0x01, 0xFC,0x00, 0xFF,0x01
setup_end:

        SAVEBIN "pl_rom.bin",0x2000,rom_end-0x2000
        SAVEBIN "pl_setup.bin",0xD000,setup_end-0xD000

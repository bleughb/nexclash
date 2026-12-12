; Barbarian: The Ultimate Warrior (48K) - every figure as 16 x 16 hardware sprites. Facts and design: games/barbarian_the_ultimate_warrior.md.
; One piece plotter (SITE_PLOTTER_ENTRY) draws every figure into the back buffer (SITE_BUFFER_BASE, 32 bytes a row, 96 rows
; at most): the game restores clean scenery into it each frame, draws the figures, then the copier (SITE_COPIER_ENTRY)
; shows it. The hook at the plotter's entry runs the game's own plotter twice on scratch copies of the buffer in this
; page instead of once on the buffer: plane 0 (all 0x00 before the call) takes the figure's ink, plane 1 (all 0xFF)
; takes ink plus the bits the piece leaves alone, so the original's result is (buffer AND plane1) OR plane0. The
; buffer itself keeps the scenery only. The hook also notes which figure type drew into each 16 x 16 tile (the owner map).
; The hook at the copier's entry turns plane 0 into sprites (one 16 x 16 tile of the buffer = one sprite, one palette bank
; a figure type), removes the figures' paper from the buffer (buffer AND plane 1), clears the planes and runs the copier.
; Memory: this file is the Next page at MMU slot 1 (0x2000-0x3FFF) for the whole game (the game never touches the ROM
; there): planes 0x2000-0x3BFF, code 0x3800-0x3CFF, nibble table 0x3D00, state 0x3D20-0x3DFF, tail restore 0x3E00,
; the stub's register block 0x3F00. Interrupts are off wherever a hook runs (the game's loop is DI between its frame wait
; and the next). The hooks use the game's stack and the page state; 28 MHz inside, the caller's speed given back.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

PLANE0  EQU 0x2000              ; not-address: this page's plane 0 (ink), 0xC00 bytes
PLANE1  EQU 0x2C00              ; not-address: plane 1 (ink or untouched), 0xC00 bytes
PSIZE   EQU 0x0C00              ; not-address: bytes of a plane = 96 buffer rows
SHIFT0  EQU (SITE_BUFFER_BASE - PLANE0) >> 8     ; not-address: buffer page - plane 0 page
SHIFT1  EQU (SITE_BUFFER_BASE - PLANE1) >> 8
NOWNER  EQU 84                  ; not-address: tiles: 6 tile rows x 14 tile columns
FIRSTROW EQU 4                  ; not-address: the first buffer row the copier shows
ROWSHOWN EQU 89                 ; not-address: buffer rows the copier shows
SPR0    EQU 0                   ; not-address: the first sprite number

OWNER   EQU 0x3D40              ; not-address: NOWNER bytes: 0 = no figure, else the figure type + 1
NIBTAB  EQU 0x3D00              ; not-address: nibble -> two pattern bytes
V_LATCH EQU 0x3D20              ; not-address: the caller's speed
V_ENTRY EQU 0x3D21              ; word: SP at a hook's entry
V_FRAME EQU 0x3D23              ; word: SP after the register frame
V_SP    EQU 0x3D25              ; word: scratch SP
V_N     EQU 0x3D27              ; sprites shown by this commit
V_SHOWN EQU 0x3D28              ; sprites shown by the last commit
V_OWN   EQU 0x3D29              ; the figure type + 1 of the plot being marked
V_TR1   EQU 0x3D2A
V_TC0   EQU 0x3D2B
V_TC1   EQU 0x3D2C
V_TR    EQU 0x3D2D              ; commit: tile row
V_TC    EQU 0x3D2E              ; commit: tile column
V_ROWS  EQU 0x3D2F              ; commit: rows of this tile row (16, or 9 at the bottom)
V_Y     EQU 0x3D30              ; commit: sprite Y of this tile row (screen y + 32)
V_X0    EQU 0x3D31              ; commit: screen byte column of buffer column 2
V_P     EQU 0x3D32              ; word: plane 0 address of the tile's first row
V_OWNP  EQU 0x3D34              ; word: the tile's owner map address

; ---- SITE_PLOTTER_ENTRY: JP h_plot (3 bytes; the game's LD A,(DE) / INC E / BIT 7,A are replayed by plot_run) ----------
        ORG 0x3800
h_plot: HLIB_SPEED_IN V_LATCH   ; keeps every register and flag
        ld (V_ENTRY),sp
        push af
        push bc
        push de
        push hl
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        ld (V_FRAME),sp
        ld a,h
        sub high SITE_BUFFER_BASE
        cp high PSIZE
        jr nc,pl_orig             ; not a buffer address: the plotter as the game has it
        call mark_owner
        call restore_regs
neg_h0: ld a,h
        sub SHIFT0
        ld h,a
        call plot_run
        call restore_regs
neg_h1: ld a,h
        sub SHIFT1
        ld h,a
        call plot_run
        ld sp,(V_FRAME)
        push af
neg_map: ld a,h
        add a,SHIFT1            ; the address back to the buffer's, as the game's plotter leaves HL
        ld h,a
        pop af
        ld sp,(V_ENTRY)
neg_spd:
        HLIB_SPEED_OUT V_LATCH
        ret                     ; the plotter's own RET: the caller's return address is on the stack
pl_orig:  call restore_regs
        ld sp,(V_ENTRY)
        HLIB_SPEED_OUT V_LATCH
plot_run:                       ; the plotter's first instructions, replayed, then the game's own code
        ld a,(de)
        inc e
        bit 7,a
        jp SITE_PLOTTER_ENTRY + 4

; The registers of the plot's entry back (the frame the hook pushed), the frame left in place.
restore_regs:
        ld (V_SP),sp
        ld sp,(V_FRAME)
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        ret

; HL = a buffer address (the piece's first byte): the tiles the piece's 3 x 21 bytes reach take the figure type.
mark_owner:
        ld hl,(V_ENTRY)         ; the plotter's return address: the actor call, or a JP from the object code
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_LOCAL_ACTOR_PLOT_CALL + 3
        or a
        sbc hl,de
        ld a,3
        jr nz,.t
        ld a,iyh
        cp high SITE_LOCAL_ACTOR_RECORDS
        ld a,3
        jr nz,.t
        ld a,iyl
        sub low SITE_LOCAL_ACTOR_RECORDS
        ld b,0
.dv:    sub SITE_LOCAL_ACTOR_RECORD_SIZE
        jr c,.q
        inc b
        jr .dv
.q:     ld a,b
        cp 3
        jr c,.t
        ld a,3
.t:     inc a
        ld (V_OWN),a
        ld hl,(V_FRAME)         ; the entry HL is in the frame: af', hl', de', bc', hl, de, bc, af
        ld de,2 + 6
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl                ; HL = the buffer address
        ld de,-SITE_BUFFER_BASE
        add hl,de
        ld a,l                  ; B = row, C = column
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,h
        add a,a
        add a,a
        add a,a
        or c
        ld b,a
        ld a,l
        and 31
        ld c,a
        ld a,b                  ; first tile row: (row - 4) / 16, not below 0
        sub FIRSTROW
        jr nc,.r0
        xor a
.r0:    rrca
        rrca
        rrca
        rrca
        and 15
        ld d,a
        ld a,b                  ; last tile row: (row + 16) / 16, at most 5
        add a,16
        rrca
        rrca
        rrca
        rrca
        and 15
        cp 6
        jr c,.r1
        ld a,5
.r1:    ld (V_TR1),a
        ld a,c                  ; first tile column: (column - 2) / 2, not below 0
        sub 2
        jr nc,.c0
        xor a
.c0:    srl a
        ld (V_TC0),a
        ld a,c                  ; last tile column: column / 2, at most 13
        srl a
        cp 14
        jr c,.c1
        ld a,13
.c1:    ld (V_TC1),a
        ld b,d                  ; B = the tile row
.mr:    ld d,b
        ld e,14
        mul d,e
        ld hl,OWNER
        add hl,de
        ld a,(V_TC0)
        ld c,a
.mc:    ld a,(V_TC1)
        cp c
        jr c,.mn
        push hl
        ld e,c
        ld d,0
        add hl,de
        ld a,(V_OWN)
        ld (hl),a
        pop hl
        inc c
        jr .mc
.mn:    ld a,(V_TR1)
        cp b
        ret c
        ret z
        inc b
        jr .mr

; ---- SITE_COPIER_ENTRY: JP h_copy; the game's first instruction LD (nn),SP is replayed at the end ---------------------
h_copy: HLIB_SPEED_IN V_LATCH
        push af
        push bc
        push de
        push hl
        xor a
        ld (V_N),a
        ld (V_TR),a
hc_tr:    ld a,(V_TR)             ; tile row: buffer rows 4 + 16 TR on
        add a,a
        add a,a
        add a,a
        add a,a                 ; 16 TR
        ld b,a
        add a,FIRSTROW
        ld c,a                  ; C = the buffer row
        ld a,FIRSTROW + ROWSHOWN
        sub c
        cp 17
        jr c,hc_nr
        ld a,16
hc_nr:    ld (V_ROWS),a
        ld l,b                  ; the copier's table: one word a shown row, from row 4: B = 16 TR
        ld h,0
        add hl,hl
        ld de,SITE_LOCAL_COPIER_ROW_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the screen address of the tile row's first row
        ld a,e
        and 31
        ld (V_X0),a
        ld a,d                  ; y = (D and 0x18) << 3 | (E and 0xE0) >> 2 | D and 7
        and 0x18
        rlca
        rlca
        rlca
        ld b,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,d
        and 7
        or b
neg_y:  add a,32
        ld (V_Y),a
        ld a,c                  ; plane 0 address of the first tile: PLANE0 + row 32 + 2
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,PLANE0 + 2
        add hl,de
        ld (V_P),hl
        ld a,(V_TR)
        ld e,a
        ld d,14
        mul d,e
        ld hl,OWNER
        add hl,de
        ld (V_OWNP),hl
        xor a
        ld (V_TC),a
hc_tc:    ld hl,(V_OWNP)          ; a tile no figure's piece reached has no ink: not scanned
        ld a,(V_TC)
        ld e,a
        ld d,0
        add hl,de
        ld a,(hl)
        or a
        jp z,hc_nt
        ld hl,(V_P)             ; any ink in the tile's rows x 2 bytes?
        ld a,(V_ROWS)
        ld b,a
        ld de,32
        xor a
hc_sc:    or (hl)
        inc l
        or (hl)
        dec l
        add hl,de
        djnz hc_sc
        or a
        jp z,hc_nt
        ld a,(V_N)              ; a sprite: pattern n
        ld b,a
        srl a
        ld c,a                  ; slot n / 2
        ld a,b
        and 1
        rrca                    ; bit 7 = the second half of the slot
        or c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(V_P)
        ld a,(V_ROWS)
        ld b,a
hc_pr:    push bc
        ld a,(hl)
        ld c,a
        inc l
        ld a,(hl)
        dec l
        ld e,a
        ld a,c
        call conv
        ld a,e
        call conv
        ld de,32
        add hl,de
        pop bc
        djnz hc_pr
        ld a,(V_ROWS)           ; the rows below the tile's: transparent
        ld b,a
        ld a,16
        sub b
        jr z,hc_pd
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
hc_pz:    out (0x5B),a            ; not-address: the sprite pattern port
        djnz hc_pz
hc_pd:    ld hl,(V_OWNP)
        ld a,(V_TC)
        ld e,a
        ld d,0
        add hl,de
        ld a,(hl)               ; the figure type + 1
        or a
        jr nz,hc_o
        ld a,4
hc_o:     dec a
        ld e,a
        ld d,0
        ld hl,typepal
        add hl,de
        ld a,(hl)
        ld (V_OWN),a            ; palette offset << 4
        ld a,(V_TC)             ; X = (V_X0 + 2 TC) * 8 + 32, nine bits
        add a,a
        ld e,a
        ld a,(V_X0)
        add a,e
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
neg_x:  ld de,32
        add hl,de
        ld a,(V_N)
        ld b,a
        add a,SPR0
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,(V_Y)
        nextreg 0x36,a
        ld a,(V_OWN)
        or h                    ; X bit 8
        nextreg 0x37,a
        ld a,b
        srl a
        or 0xC0                 ; visible, the fifth attribute follows
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca                    ; bit 6 = the second half of the slot
        or 0x80                 ; 4-bit sprite
        nextreg 0x39,a
        ld a,(V_N)
        inc a
        ld (V_N),a
hc_nt:    ld hl,(V_P)             ; the next tile: 2 bytes right
        inc l
        inc l
        ld (V_P),hl
        ld a,(V_TC)
        inc a
        ld (V_TC),a
        cp 14
        jp nz,hc_tc
        ld a,(V_TR)
        inc a
        ld (V_TR),a
        cp 6
        jp nz,hc_tr
        ld a,(V_SHOWN)          ; the sprites shown last time and not now are hidden
        ld hl,V_N
        sub (hl)
        jr z,hc_hd
        jr c,hc_hd
        ld b,a
        ld a,(hl)
        add a,SPR0
hc_hl:    nextreg 0x34,a
neg_hide: nextreg 0x38,0
        inc a
        djnz hc_hl
hc_hd:    ld a,(V_N)
        ld (V_SHOWN),a
        ; the figures' paper out of the buffer: buffer AND plane 1 over the shown rows, columns 2 to 29
        ld hl,SITE_BUFFER_BASE + FIRSTROW * 32 + 2
        ld de,PLANE1 + FIRSTROW * 32 + 2
        ld b,ROWSHOWN
hc_ar:    push bc
        ld b,28
hc_ac:    ld a,(de)
        and (hl)
neg_and: ld (hl),a
        inc e
        inc l
        djnz hc_ac
        ld a,e                  ; the next row: 4 bytes on
        add a,4
        ld e,a
        ld a,l
        add a,4
        ld l,a
        jr nc,hc_an
        inc h
        inc d
hc_an:    pop bc
        djnz hc_ar
        ld (V_SP),sp            ; the planes: 0 and 0xFF, the owner map: 0
        ld sp,PLANE0 + PSIZE
neg_pl0: ld hl,0
        ld b,PSIZE / 16
hc_f0:    push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        djnz hc_f0
        ld sp,PLANE1 + PSIZE
neg_pl1: ld hl,0xFFFF
        ld b,PSIZE / 16
hc_f1:    push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        djnz hc_f1
        ld sp,(V_SP)
        ld hl,OWNER
        ld b,NOWNER
        xor a
hc_fo:    ld (hl),a
        inc hl
        djnz hc_fo
        pop hl
        pop de
        pop bc
        pop af
neg_spc:
        HLIB_SPEED_OUT V_LATCH
        db 0xED, 0x73           ; LD (nn),SP: the copier's first instruction
        dw SITE_LOCAL_COPIER_SP_SAVE
        jp SITE_COPIER_ENTRY + 4

; A = a byte of plane 0 (leftmost pixel = bit 7): the 4 pattern bytes of its 8 pixels to the pattern port
conv:   push hl
        push af
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        add a,a
        ld l,a
        ld h,high NIBTAB
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop af
        and 0x0F
        add a,a
        ld l,a
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop hl
        ret

; palette offset << 4 of the figure types: the player, the opponent, the third actor, the objects
typepal: db 0x10, 0x20, 0x30, 0x40
code_end:
        ASSERT code_end <= NIBTAB

        ORG NIBTAB
; nibble (leftmost pixel = bit 3) -> two pattern bytes (leftmost pixel = high nibble of a byte)
nibtab: db 0x00,0x00, 0x00,0x01, 0x00,0x10, 0x00,0x11
        db 0x01,0x00, 0x01,0x01, 0x01,0x10, 0x01,0x11
        db 0x10,0x00, 0x10,0x01, 0x10,0x10, 0x10,0x11
        db 0x11,0x00, 0x11,0x01, 0x11,0x10, 0x11,0x11
page_end:

; ---- start-up, called once by the stub -----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; bank n (offset n), index 1 = the colour of figure type n - 1
        ld d,1
.c:     ld a,d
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
        cp 5
        jr nz,.c
        nextreg 0x4B,0          ; sprite transparency index
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites visible (SLU order)
        ret
colours: db 0xFC, 0xE3, 0x1F, 0xFF      ; RGB332: bright yellow (player), magenta (opponent), cyan (third actor), white (objects)
setup_end:

        SAVEBIN "bar_page.bin",0x3800,page_end-0x3800
        SAVEBIN "bar_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

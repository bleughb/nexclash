; Match Day 2.3: the owner's painted look as two options over the 2.2 build. asm/matchday_v21_hooks.asm is included
; unchanged, so its bytes are 2.2's; this file adds code in bytes 2.2 does not use (alt ROM 0x3967-0x3BFE, the stub
; bank's free space), and nexclash/matchday_v23.py writes an option's bytes only when it is on:
;   Enhanced colours (painted players): pg_getbank (a JP at getbank) fills a whole palette bank when a team pair is
;     first seen: 0 see-through, 1 strip, 2 socks, 3 strip in shadow, 4 socks in shadow (PE_KIT, by the game's 3-bit
;     kit colour), 5-15 the eleven painted colours (PE_FIX), 9-bit; the row tables (banks 13-15) hold the painted
;     sheet's indices. PE_FLAG (stub bank) tells s_setup the option is on.
;   Painted scenery (painted pitch): Layer 2 (256 x 192, banks 16-18) under the sprites and over the ULA holds the
;     painted pitch at the game's camera (0xE60B): s_frame (e_frpost's CALL w_close) draws the world columns that
;     came into view and sets the X scroll; s_crowd draws the painted crowd tiles where the game's copier (0x9898)
;     put its tiles; s_off (e_cls / e_exit's CALL hideall) turns Layer 2 off. s_setup (the setup's last NEXTREG)
;     unpacks the painting at start-up and starts a copper list that keeps the clock box (screen x 224-255, lines
;     0-25) and the score line (lines 184-191) on the ULA.
; Every game byte, register and the game's stack below the match loop's level stay the original's; the painted
; pages are read at slot 6 only (the IM 2 handler never touches it), Layer 2 is written through the 0x123B write
; window over 0x0000-0x3FFF (nothing the handler runs writes there).

        INCLUDE "matchday_v21_hooks.asm"

; ---- Next memory the options use (none of it in the .nex: the stub bank and these are free at run time)
L2BANK    EQU 16                  ; Layer 2: banks 16-18
PITCH_PG  EQU 40                  ; painted pitch: column x at page PITCH_PG + x / 32, (x & 31) * 256, rows 0-183
CROWD_PG  EQU 72                  ; painted crowd tiles: tile t at page CROWD_PG + t / 8, (t & 7) * 768, 32 a row
SV_ON     EQU ST+0x1E00           ; 1 = Layer 2 on and holding the view at SV_CAM
SV_CAM    EQU ST+0x1E02           ; world x of screen column 0 that Layer 2 holds
Y0        EQU 24                  ; first row s_cols draws (tiles: the crowd is s_crowd's; still stand: 0)
PS_ORG    EQU 0x3A40              ; Painted scenery's alt ROM code (Enhanced colours' ends below it)
VECWORD   EQU 0x3BFF              ; the IM 2 vector word (matchday_v21.VECTOR): the code ends below it

; =============================================================================================
; Enhanced colours (alt ROM, from rom_end + 20)
; =============================================================================================
        ORG rom_end+20              ; the stub's register block (20 bytes) follows the hooks
pe_begin:
; C = strip, B = socks (the game's 3-bit kit colours) -> A = palette bank (allocated and filled on first use).
; BC kept, DE / HL lost: as getbank. 2 bytes of stack below the caller's, as getbank.
pg_getbank:
        ld a,c
        and 7
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,b
        and 7
        or e
        ld e,a
        ld d,0
        ld hl,COMBO
        add hl,de
        ld a,(hl)
        or a
        jr z,.new
        dec a
        ret
.new:   ld a,(NBANK)
        cp 16
        jr c,.f
        ld a,15                     ; all 16 in use (never in a match): reuse the last
        jr .w
.f:     inc a
        ld (NBANK),a
        dec a
.w:     inc a
        ld (hl),a
        dec a
        push af
        nextreg 0x43,0x20           ; sprite palette 0, auto-increment
        add a,a
        add a,a
        add a,a
        add a,a
        nextreg 0x40,a              ; entry 16 * bank
        xor a
        nextreg 0x44,a
        nextreg 0x44,a              ; 0: see-through (the transparency index)
        ld a,c
        call pe_kit                 ; 1: strip
        ld a,b
        call pe_kit                 ; 2: socks
        ld a,c
        call pe_shd                 ; 3: strip in shadow
        ld a,b
        call pe_shd                 ; 4: socks in shadow
        ld hl,PE_FIX
        ld e,22
.x:     ld a,(hl)
        nextreg 0x44,a
        inc hl
        dec e
        jr nz,.x                    ; 5-15: the painted colours
        pop af
        ret
pe_shd: and 7
        or 8
        jr pe_k2
pe_kit: and 7
pe_k2:  add a,a
        ld e,a
        ld d,0
        ld hl,PE_KIT
        add hl,de
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        ret
PE_KIT: ds 32                       ; 9-bit (RRRGGGBB, B0): kit colours 0-7, then their shadows (matchday_v23.KIT)
PE_FIX: ds 22                       ; 9-bit: palette entries 5-15 (the painted sheet's colours)
pe_end:
        ASSERT pe_end <= PS_ORG

; =============================================================================================
; Painted scenery (alt ROM, from PS_ORG)
; =============================================================================================
        ORG PS_ORG
ps_begin:
; e_frpost's CALL w_close lands here: slot 6 = the state page, 28 MHz, the window open, the game's stack (at most
; 12 bytes used below e_frpost's); A, F, BC, DE, HL free. Leaves slot 6 = the state page and goes on to w_close.
s_frame:
        ld hl,(CAMERA)
        ld de,(SV_CAM)
        ld (SV_CAM),hl
        ld a,(LASTCR)
        ld b,a                      ; B = 1: the copier had nothing to copy this pass
        ld a,(SV_ON)
        or a
        jr z,.all                   ; Layer 2 off: the whole view (invisible while it is drawn), then on
        push hl
        or a
        sbc hl,de                   ; the camera's move
        ld a,h
        or l
        jr z,.same
        ld a,h
        or a
        jr z,.right
        inc a
        jr nz,.far                  ; 256 or more: the whole view
        xor a                       ; left: the columns from the new camera to the old one
        sub l
        ld c,a
        pop hl
        ld a,2
        jr .cols
.right: ld c,l                      ; right: the columns from old + 256 to new + 256
        pop hl
        inc h
        ld a,l
        sub c
        ld l,a
        jr nc,.r1
        dec h
.r1:    ld a,2
        jr .cols
.same:  pop hl
        ld a,2
        jr .crowd
.far:   pop hl
        ld a,2
        jr .c0
.all:   xor a
        ld b,a                      ; the crowd too
.c0:    ld c,0                      ; 256 columns
.cols:  push af
        call s_cols                 ; HL = first world column, C = how many, A = visibility (0 or 2)
        pop af
.crowd: dec b                       ; still stand: these 4 bytes are NOPs (the stand is in the columns)
        call nz,s_crowd
        ld bc,0x123B
        ld a,2
        out (c),a                   ; Layer 2 on, its write window closed
        ld a,(CAMERA)
        nextreg 0x16,a              ; X scroll: world x camera at screen column 0
        nextreg 0x56,STATE_PG
        ld a,1
        ld (SV_ON),a
        jp w_close

; HL = first world column (0-1023), C = columns (0 = 256), A = 0x123B visibility bit. Each column from its painted
; page (slot 6) into Layer 2 through the write window, rows Y0-183. AF, BC, DE, HL lost; 8 bytes of stack.
s_cols: or 1
.c:     push bc
        push hl
        push af
        ex de,hl
        ld a,e
        and 0xE0
        or d
        rlca
        rlca
        rlca
        add a,PITCH_PG
        nextreg 0x56,a              ; the column's page
        ld a,e
        and 31
        or 0xC0
        ld h,a
.y0a:   ld l,Y0                     ; HL = its first row
.y0b:   ld d,(Y0-1)&255            ; DE = Layer 2 row Y0 (after the INC), column x & 255 (third 0)
        pop af
        push af
        ld bc,0x123B
        out (c),a
.y0c:   ld bc,64-Y0
.r0:    inc d                       ; (before LDI: INC sets P/V)
        ldi
        dec de                      ; LDI carries into D at column 255
        jp pe,.r0
        add a,0x40
        ld bc,0x123B
        out (c),a
        ld d,0xFF
        ld bc,64
.r1:    inc d                       ; (before LDI: INC sets P/V)
        ldi
        dec de                      ; LDI carries into D at column 255
        jp pe,.r1
        add a,0x40
        ld bc,0x123B
        out (c),a
        ld d,0xFF
        ld bc,56
.r2:    inc d                       ; (before LDI: INC sets P/V)
        ldi
        dec de                      ; LDI carries into D at column 255
        jp pe,.r2
        pop af
        pop hl
        pop bc
        inc hl
        dec c
        jr nz,.c
        ret

; Rows 0-23: the painted crowd tiles as the copier left the game's. Place p (0-6) came from its operand (PS_OPS: the
; source after its 24 rows, so - 96), tile t = (source - 0xE048) / 96 (t = shift * 3 + kind); its byte i went to
; screen column (E0 + 4p + i) mod 28, E0 = ((-camera) & 0x18) / 8. A = visibility bit. 8 bytes of stack.
s_crowd:
        or 1
        ld bc,0x123B
        out (c),a                   ; write window: third 0
        ld a,(CAMERA)
        neg
        and 0x18
        rrca
        rrca
        rrca
        ld c,a                      ; C = screen column of place 0's first byte
        ld hl,PS_OPS
.p:     push hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,-0xE048-96
        add hl,de                   ; 96 t
        ld b,0xFF
        ld de,-96
.d:     inc b
        add hl,de
        jr c,.d                     ; B = t
        ld a,b
        cp 8
        ld a,CROWD_PG+1
        sbc a,0
        nextreg 0x56,a              ; the tile's page
        ld a,b
        and 7
        ld l,a
        add a,a
        add a,l
        add a,0xC0
        ld h,a
        ld l,0                      ; HL = the painted tile, row 0
        ld b,4
.i:     push bc
        push hl
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(CAMERA)
        add a,c
        ld c,a                      ; C = Layer 2 column of screen column (E0 + 4p + i) mod 28
        ld d,0
        ld b,24
.r:     ld e,c
        REPT 7
        ld a,(hl)
        ld (de),a
        inc l
        inc e
        ENDR
        ld a,(hl)
        ld (de),a
        inc hl                      ; the chunk may end a 256-byte block (byte 3 of rows 7, 15): carry into H
        inc e
        ld a,l
        add a,24
        ld l,a
        jr nc,.n
        inc h
.n:     inc d
        djnz .r
        pop hl
        ld a,l
        add a,8
        ld l,a
        pop bc
        inc c
        ld a,c
        cp 28
        jr c,.k
        ld c,0
.k:     djnz .i
        pop hl
        inc hl
        inc hl
        ld a,l
        cp low(PS_OPS_END)
        jr nz,.p
        ret
PS_OPS: dw 0x9939, 0x9947, 0x9955, 0x9963, 0x9971, 0x997F, 0x998D
PS_OPS_END:

; e_cls / e_exit's CALL hideall: Layer 2 off (the menus, the walk-on scene, the half-time screens are the ULA's)
s_off:  xor a
        ld (SV_ON),a
        ld bc,0x123B
        out (c),a
        jp hideall
ps_end:
        ASSERT ps_end <= VECWORD
        ASSERT high(PS_OPS) == high(PS_OPS_END)

; =============================================================================================
; Stub bank (0xC000-0xFFFF at start-up): s_setup and the painting's data
; =============================================================================================
PE_FLAG   EQU 0xD07F              ; Enhanced colours writes 1 here: s_setup leaves the figures' palette alone
PS_PAL    EQU 0xD200              ; Layer 2 palette: count, then 9-bit pairs (matchday_v23 writes it)
PS_COP    EQU 0xD280              ; copper list: count, then instruction bytes
PS_TAB    EQU 0xD300              ; streams: count, then per stream: destination page, source page (0 = this bank),
                                  ; source address (the source page at slot 5, 0xA000)
FILLSTOP  EQU 0xD2F0              ; Painted scenery alone: the old figures' fill colour (9-bit pair), +2 = 1 on
        ORG 0xD080
; The setup's last instruction NEXTREG 0x15,0x01 is a JP here when Painted scenery is on.
s_setup:
        nextreg 0x15,0x01           ; (the replaced instruction) sprites on, sprites / Layer 2 / ULA
        nextreg 0x12,L2BANK
        nextreg 0x70,0              ; 256 x 192, 8 bits a pixel
        nextreg 0x16,0
        nextreg 0x71,0
        nextreg 0x17,0
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,183            ; the pitch rows only: the score line is the ULA's
        nextreg 0x43,0x10           ; Layer 2 palette 1st, auto-increment
        nextreg 0x40,0
        ld hl,PS_PAL
        ld b,(hl)
        inc hl
.pal:   ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        djnz .pal
        nextreg 0x62,0              ; copper stopped while its list is written
        nextreg 0x61,0
        ld hl,PS_COP
        ld b,(hl)
        inc hl
.cop:   ld a,(hl)
        nextreg 0x60,a
        inc hl
        djnz .cop
        nextreg 0x62,0xC0           ; run, from the top of every frame
        ld hl,PS_TAB
        ld b,(hl)
        inc hl
.s:     push bc
        ld a,(hl)
        nextreg 0x54,a              ; destination page at 0x8000
        inc hl
        ld a,(hl)
        or a
        jr z,.own
        nextreg 0x55,a              ; source page at 0xA000
.own:   inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        ld de,0x8000
        call dzx0
        pop hl
        pop bc
        djnz .s
        nextreg 0x54,4              ; bank 2 back at 0x8000-0xBFFF
        nextreg 0x55,5
        ld bc,0x123B
        xor a
        out (c),a                   ; Layer 2 off until a match is on the screen
        ld a,(PE_FLAG)
        or a
        ret nz
        ld a,(FILLSTOP+2)
        or a
        ret z
        nextreg 0x43,0x20           ; Painted scenery alone: the old figures' pitch-green fill (index 13 of every
        ld a,13                     ; bank) becomes FILLSTOP's colour
        ld b,16
.fs:    nextreg 0x40,a
        push af
        ld a,(FILLSTOP)
        nextreg 0x44,a
        ld a,(FILLSTOP+1)
        nextreg 0x44,a
        pop af
        add a,16
        djnz .fs
        ret
        INCLUDE "lib/dzx0.inc"
s_setup_end:
        ASSERT s_setup_end <= PS_PAL

        SAVEBIN "md23_pe.bin",pe_begin,pe_end-pe_begin
        SAVEBIN "md23_ps.bin",ps_begin,ps_end-ps_begin
        SAVEBIN "md23_setup.bin",s_setup,s_setup_end-s_setup

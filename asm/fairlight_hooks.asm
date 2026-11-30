; Fairlight (The Edge, 1985; 128K release) - engine 'fairlight': the figures in colour on Layer 2.
; Design: games/fairlight.md "## Design". All hook code lives in the alt ROM image (0x386E-0x3CFF, the 48K ROM's
; spare 0xFF bytes; probe romread: the game never reads or runs them). State: the composer mode in NextReg $7F
; (1 = objects, 0 = HUD), and the pace tick TICK on page 38 (frames since the last update, from h_pg6).
;
; The game draws every figure with one masked composer (bank 0, 0xE3E4 / 0xE3F3): per screen row, per byte,
;   screen = (screen AND d8) OR (image combined with the background buffer 0xC000 under d9 / da / db)
; with the per-byte masks in the tables 0xD800 (d8: keep the screen), 0xD900 (d9: background), 0xDA00 / 0xDB00
; (fixed pixels, when the row's JR at 0xE486 is 0). A pixel the composer wrote and that is not background is a
; figure pixel ("owned"). h_row runs at each row's end (0xE4DA) and mirrors the row: owned paper pixels get the
; room's body colour on Layer 2, every other pixel the composer wrote becomes transparent (the ULA shows through:
; ink, background). Pixels under d8 keep their Layer 2 value. The room clear (0xE5BA) clears Layer 2.
; Sites (original bytes checked by nexclash/fairlight.py):
;   0xE4DA POP HL / INC C / INC H    -> CALL h_row    (the row mirror; returns with those three done)
;   0xE5BA LD HL,0x5B00              -> JP h_clear    (Layer 2 cleared, then the original clear)
;   0xED44 JP 0xE3E4 (object pass)   -> JP h_obj      (mode 1)
;   0xECA0 CALL 0xE3E4 (HUD item)    -> CALL h_hud    (mode 0)
;   0xEC3F CALL 0xE3F3 (HUD text)    -> CALL h_hud3   (mode 0)
;   0xEC72 JP 0xE3F3 (HUD icons)     -> JP h_hud3     (mode 0)
;   0x7C3B LD HL,0xC000 (title copy) -> JP h_title    (Layer 2 cleared, then the original copy)
; Paging sites (both builds; the plain build has only these): the game pages with OUT (FD),A at A = 0x10, 0x11,
; 0x13, 0x14, i.e. ports 0x10FD..0x14FD. A 128K Spectrum takes them as 7FFD; the Next's 1FFD decode (A15..A12 =
; 0001) takes them first, and with 1FFD decoding off they reach 7FFD only at 128K machine timing (VHDL: 7FFD needs
; A14 = 1 at +3 timing). Both builds crashed on a real Next when the game paged (2026-11-30). h_pg* write the same
; value to port 0x7FFD itself, which every Next decodes as 7FFD:
;   0x7C18 / 0x7C21 / 0x7C2F LD (0xB733),A / OUT (FD),A  -> JP h_pg1 / h_pg2 / h_pg3
;   0x7C46 / 0x7C4D LD A,0x13 / 0x10 / OUT (FD),A           -> JP h_pg4 / h_pg5
;   0xB709 LD A,0x13 / OUT (FD),A (the IM 2 handler)      -> JP h_pg6
;   0xB710 LD A,(0xB733) / OUT (FD),A (the IM 2 handler)  -> JP h_pg7
; Pace sites (both builds; slowdown removed, owner 2026-11-30): every figure moves 2 units an update, so a fixed
; PACE_K frames an update keeps the characters' walking speed while the update itself runs at 28 MHz:
;   0xB709 (h_pg6) also counts TICK, saturating at 255
;   0xFF26 CALL 0xE038 (one update)  -> JP h_pace (wait for TICK >= PACE_K, zero it, 28 MHz, run 0xE038 -> 0xFF29)
;   0xC049 LD HL,0xC01D (beeper)     -> JP h_snd  (3.5 MHz for the beeper engine's timed loops)
; Every hook keeps all registers, flags, IFF, R (RLEAVE), the MMU and the CPU speed (hlib_speed stack forms;
; h_pace and h_snd set it on purpose: 28 MHz for the update, 3.5 MHz for sound), and
; port 0x123B (left 0x02: Layer 2 shown, no write-over). Interrupts stay as the game has them: the game's IM 1
; handler is the ROM's, which writes no byte below 0x4000 and touches no Next port.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

L2_BANK   EQU 16            ; Layer 2 16K banks 16-18 (8K pages 32-37)
PACE_PAGE EQU 38            ; 8K page (bank 19, lower half): TICK, the frame count; nothing else uses it
TICK      EQU 0x8000        ; TICK in slot 4 while PACE_PAGE is mapped there
PACE_K    EQU 2             ; frames an update: the quiet rooms' walking pace (recording: 2 frames)
TRANS     EQU 0xE3          ; Layer 2 transparent colour (NR $14)
P_SHOW    EQU 0x02          ; port 0x123B: Layer 2 visible, no write-over
ROOM_ATTR EQU 0xFF8E        ; the room's one attribute (0xF0CC fills 0x5800-0x5AFF with it)
ROW_N     EQU 0xFFF3        ; bytes per row before the last one (IY+0x73)
JR_DA     EQU 0xE487        ; 0: the da / db pass is on for the row bytes
JR_LAST   EQU 0xE4AD        ; 0: the row has its last (edge) byte
JR_DAL    EQU 0xE4BD        ; 0: the da / db pass is on for the last byte

; RENTRY: the first thing a hook does (after the site's CALL / JP): A, F and R saved, two words.
        MACRO RENTRY
        push af
        ld a,r
        push af
        ENDM
; RLEAVE k: R put back so that the target instruction is fetched with the original's R (bit 7 kept), A and F
; restored. k = o - m - 6: o = the original's M1 cycles from the site to the target, m = the hook's M1 cycles
; after RLEAVE up to the target (RENTRY's ld a,r reads R0 + 4, R0 the site's fetch; ld r,a then pop bc / pop af).
        MACRO RLEAVE k
        pop af
        push bc
        ld b,a
        add a,k & 255
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ENDM

        ORG 0x386E
rom_start:

; ------------------------------------------------------------------------------------------- the row mirror
; In: SP -> 0xE4DD, row start; C = the index of the last byte (bytes start+k, k < n = (ROW_N), use index
; C - n + k; the last byte, at HL with index C, only when (JR_LAST) = 0, its keep mask in D).
h_row:  RENTRY
        push bc
        push de
        push hl
        push ix
        exx
        push bc
        push de
        push hl
        exx
        ld a,d                          ; the last byte's keep mask (d8 OR the row-end mask), entry D
        exx
        ld d,a                          ; D' = last keep mask
        exx
        ld bc,0x243B                    ; the composer mode (NR $7F): 0 -> every written pixel transparent
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        or a
        jr z,.hud
        ld a,(ROOM_ATTR)
        ld l,a
        ld h,bodytab >> 8
        ld a,(hl)                       ; body colour XOR TRANS
.hud:   exx
        ld c,a                          ; C' = body XOR TRANS (0 in HUD mode)
        ld a,(JR_DA)
        sub 1
        sbc a,a
        ld e,a                          ; E' = 0xFF when the da / db pass is on
        ld a,(ROW_N)
        ld b,a                          ; B' = n (0 = 256, as the game's DJNZ)
        exx
        HLIB_SPEED_IN_SP                ; one word on the stack until HLIB_SPEED_OUT_SP
        ld hl,22                        ; the row start: 9 words saved, the speed word, 0xE4DD
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix                          ; IX = the row's first screen byte
        ld a,h                          ; Layer 2 write-over on the row's third: (H >> 3 & 3) << 6 | 3
        add a,a
        add a,a
        add a,a
        and 0xC0
        or 3
        ld bc,0x123B
        out (c),a
        ld a,l                          ; D = row within the third: H & 7 | (L >> 2 & 0x38)
        rrca
        rrca
        and 0x38
        ld d,a
        ld a,h
        and 7
        or d
        ld d,a
        ld a,l                          ; E = column byte * 8
        add a,a
        add a,a
        add a,a
        ld e,a
        exx
        ld a,b
        exx
        neg
        ld hl,14                        ; the entry C: speed, HL', DE', BC', IX, HL, DE, then BC
        add hl,sp
        add a,(hl)                      ; entry C - n
        ld c,a
.row:   ld b,0xD8
        ld a,(bc)                       ; d8
        call mbyte
        inc c
        inc ix
        exx
        dec b
        exx
        jr nz,.row
        ld a,(JR_LAST)
        or a
        jr nz,.done
        ld a,(JR_DAL)                   ; the last byte's own da / db switch
        sub 1
        sbc a,a
        exx
        ld e,a
        ld a,d                          ; its keep mask
        exx
        call mbyte
.done:  ld bc,0x123B
        ld a,P_SHOW
        out (c),a
        HLIB_SPEED_OUT_SP
        exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        pop hl
        pop de
        pop bc
        RLEAVE -8                       ; o = 3 (POP HL / INC C / INC H), m = 5 (below)
        pop hl                          ; 0xE4DD
        ex (sp),hl                      ; HL = the row start, 0xE4DD the return
        inc c
        inc h                           ; the flags of the original INC H (carry kept from entry)
        ret

; One screen byte: A = d8, C = its table index, IX = its screen byte (written), DE = its 8 Layer 2 pixels
; (DE += 8 on return). C' = body XOR TRANS, E' = 0xFF if the da / db pass is on. A, B, H, L lost.
mbyte:  cpl
        ld l,a                          ; L = the written bits (not d8)
        or a
        jr z,.none
        ld b,0xD9
        ld a,(bc)
        ld h,a                          ; H = d9 (background)
        inc b
        ld a,(bc)
        and h                           ; da AND d9: fixed pixels, owned when the pass is on
        exx
        and e
        exx
        ld b,a
        ld a,h
        cpl
        or b
        and l                           ; owned = written AND (not d9 OR (d9 AND da AND pass))
        ld h,a
        ld a,(ix+0)
        cpl
        and h                           ; owned paper pixels
        ld h,l                          ; H = written, L = owned paper
        ld l,a
        exx
        ld a,c
        exx
        ld b,a                          ; B = body XOR TRANS
        REPT 8
        sla l
        sbc a,a
        and b
        xor TRANS                       ; body or transparent
        sla h
        jr nc,$+3
        ld (de),a
        inc e
        ENDR
        ret
.none:  ld a,e
        add a,8
        ld e,a
        ret

; ------------------------------------------------------------------------------------------- room clear
; 0xE5BA LD HL,0x5B00 (the start of the full clear: attributes, then pixels). Layer 2 pages 32-37 filled with
; TRANS by the zxnDMA through slot 4 (0x8000, bank 2) with interrupts held off, slot 4 put back.
h_clear:
        RENTRY
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call l2clr
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2
        ld hl,0x5B00
        jp 0xE5BD

; 0x7C3B LD HL,0xC000 (bank 5): the title picture's copy from bank 4 to the screen (0x7C39, from 0xF065): the
; title over a room, so Layer 2 is cleared first.
h_title:
        RENTRY
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call l2clr
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        RLEAVE -7                       ; o = 1 (LD HL,nn), m = 2
        ld hl,0xC000
        jp 0x7C3E

; Layer 2 pages 32-37 filled with TRANS by the zxnDMA through slot 4, slot 4 put back. A, F, B, C, D, E, H, L lost.
; Interrupts are held off while slot 4 is a Layer 2 page (the game's IM 2 handler must see bank 2 there) and IFF
; is put back as it came (P/V of LD A,I = IFF2). LD A,I is read twice: on a Z80 that accepts an interrupt at the end
; of LD A,I, P/V reads 0 with interrupts on (the NMOS quirk; SkoolKit models it); the interrupt is then taken before
; the second read, which reads IFF right. A false 1 never happens, so either read's 1 is IFF on.
l2clr:  ld a,i
        jp pe,.on
        ld a,i
.on:    push af
        di
        ld d,L2_BANK * 2
        ld e,6
.pg:    ld a,d
        nextreg 0x54,a
        ld hl,s_dma
        ld bc,(s_dma_len << 8) | 0x6B
        otir
        inc d
        dec e
        jr nz,.pg
        nextreg 0x54,4
        pop af
        ret po
        ei
        ret

s_dma:  db 0x83, 0x7D                   ; disable; WR0 A -> B, port A address and length follow
        dw s_trans
        dw 0x2000
        db 0x24, 0x10, 0xAD             ; WR1 A fixed memory; WR2 B incrementing memory; WR4 continuous, B address
        dw 0x8000
        db 0x82, 0xCF, 0x87             ; WR5; load; enable
s_dma_len EQU $ - s_dma
s_trans:
        db TRANS

; ------------------------------------------------------------------------------------------- composer modes
h_obj:  RENTRY
        nextreg 0x7F,1
        RLEAVE -6                       ; o = 1 (JP), m = 1
        jp 0xE3E4

h_hud:  RENTRY
        nextreg 0x7F,0
        RLEAVE -6                       ; o = 1 (CALL), m = 1
        jp 0xE3E4

h_hud3: RENTRY
        nextreg 0x7F,0
        RLEAVE -6                       ; o = 1 (CALL / JP), m = 1
        jp 0xE3F3

; ------------------------------------------------------------------------------------------- paging
; PGOUT: A to port 0x7FFD; A, BC and the flags kept. 5 M1 cycles.
        MACRO PGOUT
        push bc
        ld bc,0x7FFD
        out (c),a
        pop bc
        ENDM
; Each hook does the site's work (6 M1s: the LD and PGOUT) before RENTRY, so RENTRY reads R0 + 10:
; k = o - m - 6 - 6 = 2 - 1 - 12 = -11 (o: the original's LD and OUT, m: the JP back).
h_pg1:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C1D
h_pg2:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C26
h_pg3:  ld (0xB733),a
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C34
h_pg4:  ld a,0x13
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C4A
h_pg5:  ld a,0x10
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0x7C51
h_pg6:  ld a,0x13
        PGOUT
        RENTRY
        nextreg 0x54,PACE_PAGE          ; the frame tick (interrupts are off in the handler; the main line maps
        ld a,(TICK)                     ; slot 4 away from page 4 only with interrupts off)
        inc a
        jr z,.sat                       ; saturates at 255
        ld (TICK),a
.sat:   nextreg 0x54,4
        RLEAVE -11
        jp 0xB70D
h_pg7:  ld a,(0xB733)
        PGOUT
        RENTRY
        RLEAVE -11
        jp 0xB715


; ------------------------------------------------------------------------------------------- pace
; The game has no frame lock: one update (0xFF26 CALL 0xE038, once a pass of the main loop) takes 1 to 20+ frames
; by what moves; every figure moves 2 units an update. h_pace waits until PACE_K interrupts have been counted since
; the last update (h_pg6's TICK), zeroes the count and runs the update at 28 MHz: every room at the quiet rooms'
; pace. Interrupts off at the site (none seen): no wait. It HALTs between checks: a busy poll that holds interrupts
; off for its slot 4 read misses interrupts at 28 MHz (JNext: 3-4 frames an update instead of 2). At most 8 HALTs.
h_pace: RENTRY
        push bc
        ld a,i                          ; P/V = IFF2, read twice (the LD A,I quirk: l2clr)
        jp pe,.on
        ld a,i
.on:    push af
        jp po,.go                       ; interrupts off at the site: no wait
        ld b,8                          ; at most 8 frames
.w:     di                              ; slot 4 is away from page 4 only with interrupts off
        nextreg 0x54,PACE_PAGE
        ld a,(TICK)
        nextreg 0x54,4
        ei
        cp PACE_K
        jr nc,.go
        halt                            ; to the next interrupt (h_pg6 counts it)
        djnz .w
.go:    di
        nextreg 0x54,PACE_PAGE
        xor a
        ld (TICK),a
        nextreg 0x54,4
        pop af
        jp po,.off                      ; IFF back as it came
        ei
.off:   nextreg 0x07,3                  ; 28 MHz until the next speed change (h_snd)
        pop bc
        RLEAVE -9                       ; o = 1 (CALL), m = 4
        push hl
        ld hl,0xFF29                    ; the CALL's return address
        ex (sp),hl
        jp 0xE038

; The beeper sound engine (0xC049, bank 0; also the title's) plays at 3.5 MHz, its own clock: pitch and length as
; the original. The rest of that update runs at 3.5 MHz too; the next h_pace sets 28 MHz again.
h_snd:  RENTRY
        nextreg 0x07,0
        RLEAVE -7                       ; o = 1 (LD HL), m = 2
        ld hl,0xC01D
        jp 0xC04C

rom_code_end:
        ASSERT rom_code_end <= 0x3BEC   ; + the converter's 20-byte register block, below bodytab

; Body colour by room attribute, stored XOR TRANS (nexclash/fairlight.py BODY: bright white, or bright yellow in
; a room with white ink or paper; FLASH ignored). Written by fairlight.py into the alt ROM image (bodytab_xor).
        ORG 0x3C00
bodytab:
        ds 256, 0
rom_end:
        SAVEBIN "fairlight_rom.bin", rom_start, rom_end - rom_start

; ------------------------------------------------------------------------------------------- setup
; Called once by the converter's stub (setup_call), slot 7 = its page 21: Layer 2 bank 16, all transparent, shown
; over the ULA (NR $15 = 0: sprites, Layer 2, ULA), mode 0.
        ORG 0xD000
setup:  nextreg 0x12,L2_BANK
        nextreg 0x14,TRANS
        nextreg 0x15,0x00
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x70,0
        nextreg 0x7F,0
        ld a,L2_BANK * 2
        ld e,6
.pg:    nextreg 0x57,a
        ld hl,u_dma
        ld bc,(u_dma_len << 8) | 0x6B
        otir
        inc a
        dec e
        jr nz,.pg
        nextreg 0x57,21                 ; z80tonex.STUB_PAGE_HI
        ld bc,0x123B
        ld a,P_SHOW
        out (c),a
        ret
u_dma:  db 0x83, 0x7D
        dw u_trans
        dw 0x2000
        db 0x24, 0x10, 0xAD
        dw 0xE000
        db 0x82, 0xCF, 0x87
u_dma_len EQU $ - u_dma
u_trans:
        db TRANS
setup_end:
        SAVEBIN "fairlight_setup.bin", setup, setup_end - setup

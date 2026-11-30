; Turrican II: the tape block service, the hook installer (stage 2 step 1) and the clash fix (step 2).
; The hook page is page 21 (the stub bank's upper half), mapped in slot 1 (0x2000-0x3FFF) during play; slot 0 is
; the alt ROM: the 128K machine's 48K BASIC ROM with LD-BYTES (0x0556) sent to ld_bytes.
; Every tape block is packed and unpacks itself; ld_bytes serves a block by its flag from NEX pages filled from the
; player's TZX and points the block's handover JP (its unpacker's last instruction, at 0x4074) at the installer;
; the installer applies that block's poke list (sites, site stubs, level parameters, trainer bytes) and jumps to the
; block's own start.
; Clash fix (levels where the list sets lv_on): the game runs unchanged and draws into its back buffer as before.
; Plot stubs note each figure draw; the snapshot after the attribute pass keeps the scenery attributes; the copier
; hook converts the noted figures into sprite patterns, waits for the beam below the play area, shows the sprites,
; runs the game's own copier at 28 MHz with its attribute source pointed at the scenery copy for this copy only,
; and waits until the original copier's time has passed. Wipes: sprites off and the screen's attributes as the
; original's. Messages: the text printer's copy is a present whose sprites are transparent where the text is, so
; the text stays on top of the figures as the original prints it over them.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HOOK_PAGE EQU 21                ; this page (z80tonex.STUB_PAGE_HI); the alt ROM's 0x2000-0x3FFF hold its boot copy
POKE_PAGE EQU 19                ; 8K page of poke lists (bank 9, upper half): a word per flag, then the lists
WORK_PAGE EQU 84                ; bank 42 low: S, the scenery attributes (0x0000), B, the buffer's own (0x0200)
TABLE_PAGE EQU 85               ; bank 42 high: conversion tables, 512 bytes per colour index (turrican_2.tables)
BORDCR  EQU $5C48
SCREEN_JP EQU $4075             ; the unpacker's copy of its handover JP target, in screen memory
TRAINER_BYTE EQU $4040          ; the trainer choice (turrican_2.TRAINER_BYTE): the boot copies it to options; the
                                ; main block's prefix overwrites it with its unpacker before anything reads it
BUF_ATTR EQU $D002              ; the copied part of the attribute buffer: 16 rows of 28 from column 2
SCR_ATTR EQU $5802
DMAX    EQU 48                  ; draw list entries
SMAX    EQU 64                  ; sprites (and patterns: one 4-bit pattern half)
SAFE_LO EQU 128                 ; the beam may be from line 128 (below the play area) ...
SAFE_HI EQU 296                 ; ... to here when the sprites switch; the copy then outruns it
COP_LINES16 EQU 5709            ; the original copier's time on the Next, 1/16 lines (JNext, 137 copies of 1.1)
INT_LINE EQU 248                ; the frame interrupt's video line (NR 0x1E/0x1F numbering; JNext, 128K timing)
PLOT_SLOW16 EQU 22              ; a plot stub's parts at the game's clock (about 310 T), 1/16 lines
SNAP_SLOW16 EQU 13              ; the snapshot's (about 180 T)
COP_SLOW16 EQU 12               ; the copier hook's outside its window (about 170 T)
LINT_LATE16 EQU 24              ; the line interrupt comes up to two lines after the halt hook

; Figure kinds (turrican_2.KINDS): the plot stubs' info byte
K_M16   EQU 0                   ; H row, L x, DE graphic: 16 rows of 2 (pix, mask) pairs, 2 x 2 colours at +64
K_N24   EQU 1                   ; 24 rows of 3 pairs, 3 x 3 colours at +144 (ink 0 is black)
K_N24M  EQU 2                   ; the same, drawn mirrored
K_M24   EQU 3
K_M24M  EQU 4
K_O16   EQU 5                   ; opaque 16 x 16, graphic at site+0x26, colour byte at DE, row H AND 0xF8
K_SMALL EQU 6                   ; IX: row, x; graphic at site+29; 8 rows of 1 pair
K_SHOT  EQU 7                   ; laser segment: row pointer in SP, column at site+15, graphic at site+5
K_PLAYER EQU 8                  ; stub at the mirror test: row pointer in SP, DE graphic, column at site+13

        ORG $2000
begin:
; ROM LD-BYTES replaced. In: A = flag, IX = destination, DE = length asked for (the game asks 0xBFFF, more than
; any block), carry set. Copies the block's data and then its checksum byte, as LD-BYTES stores them when DE runs
; past the block, and redirects the block's handover. Out as LD-BYTES after such a load: IX and DE past the
; checksum byte, Z set and carry clear (the stub retries on NZ), border from BORDCR, interrupts on.
; A flag with no block returns NZ: the stub asks again, as a tape without that block would leave it waiting.
ld_bytes:
        di
        nextreg $51,HOOK_PAGE   ; a 7FFD write (the main block's 128K test) maps ROM back into slot 1
        ld (svc_sp),sp
        ld sp,svc_stack
        HLIB_SPEED_IN svc_speed
        ld (svc_de),de
        cp 13
        jr nc,.none
        ld (svc_flag),a
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,block_table
        add hl,de               ; HL = block_table + 3 x flag: first page, length
        ld a,(hl)
        or a
        jr z,.none
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (svc_len),bc
        push ix
        pop de
.page:  nextreg $50,a           ; the block's next 8K page at 0x0000
        push af
        ld hl,0
        ld a,b
        cp $20
        jr c,.last
        jr nz,.full
        ld a,c
        or a
        jr z,.last
.full:  push bc
        ld bc,$2000
        ldir
        pop bc
        ld a,b
        sub $20
        ld b,a
        pop af
        inc a
        jr .page
.last:  ldir
        pop af
        nextreg $50,$ff
        push ix
        pop hl
        ld bc,$83
        add hl,bc               ; the loaded block's handover JP target (0x5E43)
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (orig_target),bc
        ld bc,installer
        ld (hl),b
        dec hl
        ld (hl),c
        ld a,(svc_flag)
        ld (cur_flag),a
        push de
        pop ix                  ; IX past the checksum byte
        ld hl,(svc_de)
        ld bc,(svc_len)
        or a
        sbc hl,bc
        ex de,hl                ; DE = length asked for - bytes stored
        call border
        HLIB_SPEED_OUT svc_speed
        ld sp,(svc_sp)
        xor a                   ; Z, NC
        ei
        ret
.none:  call border
        HLIB_SPEED_OUT svc_speed
        ld sp,(svc_sp)
        or 1                    ; NZ, NC
        ei
        ret

border: ld a,(BORDCR)           ; SA/LD-RET: the border from BORDCR
        and $38
        rrca
        rrca
        rrca
        out ($fe),a
        ret

; Entered from the unpacker's handover JP at 0x4074 with the unpacker's registers (interrupts off). Puts the
; unpacker's JP target back where the original leaves it, applies the flag's poke list and jumps to the block's
; start with every register as the unpacker left it. Sprites go off and the clash fix state starts again: the new
; block's list sets lv_on and the stubs.
; List entries: n (1-127), address, n bytes; or 0x80 + n, an option mask, address, n bytes (applied only when
; options AND mask is not zero: the trainers); 0 ends the list.
installer:
        nextreg $51,HOOK_PAGE
        ld (svc_sp),sp
        ld sp,svc_stack
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN svc_speed
        nextreg $15,0           ; sprites off
        nextreg $22,0           ; no line interrupt
        ld a,1                  ; the DMA is the hooks' alone (the game never touches it); copies under a frame
        call hlib_dma_init
        xor a
        ld (lv_on),a
        ld hl,0
        ld (v_x),hl
        ld (v_carry),hl
        ld (v_dcnt),a
        ld (v_valid),a
        ld (v_off),a
        ld (v_shown),a
        ld (v_hole),a
        ld hl,(orig_target)
        ld (jump+1),hl
        ld (SCREEN_JP),hl
        ld a,(cur_flag)
        add a,a
        ld l,a
        ld h,0
        nextreg $50,POKE_PAGE
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
.next:  ld a,(hl)
        inc hl
        or a
        jr z,.done
        bit 7,a
        jr z,.always
        and $7f
        ld c,a
        ld a,(options)
        and (hl)
        inc hl
        jr nz,.apply
        ld b,0
        inc hl
        inc hl
        add hl,bc
        jr .next
.always: ld c,a
.apply: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,0
        ldir
        jr .next
.done:  nextreg $50,$ff
        ld hl,dlist
        ld (v_lptr),hl
        HLIB_SPEED_OUT svc_speed
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(svc_sp)
jump:   jp 0

; ---------------------------------------------------------------------------------------------------------------
; Plot stubs (written per level by the installer, turrican_2.plot_stub) enter here from a plotter's first
; instruction: ld (v_hsp),sp; ld sp,svc_stack; push hl; ld hl,info; call plot_common; pop hl; ld sp,(v_hsp);
; <the displaced instruction>; jp <after it>. info: kind, site address. The game's SP may be a data pointer (the
; laser walks the row table with it): nothing is written below it. The body runs at 28 MHz (the stub and the
; entry up to the switch at the game's clock). R: the site's JP, the stub and this entry make E = 10 M1s up to
; and including LD A,R; after LD R,A come 6 (pop af, ret, pop hl, ld sp,(nn), jp) besides the displaced
; instruction, which the original runs too: R is set to the reading - 16 (hlib_r: delta = O - E - N).
plot_common:
        push af
        ld a,r
        ld (v_r),a
        push bc
        HLIB_SPEED_IN_ABC v_pspeed      ; 28 MHz for the body (the caller's speed latched, put back at plot_out)
        push de
        push hl
        call debt_in
        pop hl
        ld a,(v_dcnt)
        cp DMAX
        jp nc,plot_out
        inc a
        ld (v_dcnt),a
        ld a,(hl)               ; kind
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = site
        push ix
        ld ix,(v_lptr)
        ld (ix+0),a
        ld (ix+5),0             ; not mirrored
        ld (ix+6),0
        cp K_O16
        jr z,.o16
        cp K_SMALL
        jr z,.small
        cp K_SHOT
        jr z,.shot
        cp K_PLAYER
        jp z,.player
        cp K_N24M
        jr z,.mir
        cp K_M24M
        jr nz,.hl
.mir:   ld (ix+5),1
.hl:    ld (ix+3),e             ; graphic = DE
        ld (ix+4),d
        call game_hl            ; HL = the game's HL
        ld (ix+1),h             ; row = H
        ld a,l
        rrca
        rrca
        rrca
        and $1f
        ld (ix+2),a             ; column = L >> 3
        jp .next
.o16:   ld a,(de)
        ld (ix+6),a             ; its colour byte
        ld hl,$26
        add hl,bc
        ld a,(hl)
        ld (ix+3),a
        inc hl
        ld a,(hl)
        ld (ix+4),a             ; graphic: the operand at site+0x26
        call game_hl
        ld a,h
        and $f8
        ld (ix+1),a
        ld a,l
        rrca
        rrca
        rrca
        and $1f
        ld (ix+2),a
        jr .next
.small: pop hl                  ; the game's IX
        push hl
        ld a,(hl)
        ld (ix+1),a             ; row = (IX+0)
        inc hl
        ld a,(hl)
        rrca
        rrca
        rrca
        and $1f
        inc a
        ld (ix+2),a             ; column = (IX+1) >> 3, + 1
        ld hl,29
        add hl,bc
        ld a,(hl)
        ld (ix+3),a
        inc hl
        ld a,(hl)
        ld (ix+4),a
        jr .next
.shot:  ld hl,15
        add hl,bc
        ld a,(hl)
        ld (ix+2),a             ; column: the operand at site+15
        ld hl,5
        add hl,bc
        ld a,(hl)
        ld (ix+3),a
        inc hl
        ld a,(hl)
        ld (ix+4),a             ; graphic: the operand at site+5
        call sp_row
        ld (ix+1),a
        jr .next
.player: ld (ix+3),e
        ld (ix+4),d
        ld de,-7
        add hl,de               ; HL = info - 5: the stub's copy of the displaced LD A,(nn) (the site holds the JP)
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(de)               ; the mirror flag
        inc a
        jr nz,.pl1
        ld (ix+5),1
.pl1:   ld hl,13
        add hl,bc
        ld a,(hl)
        ld (ix+2),a             ; column: the normal path's operand at site+13
        call sp_row
        ld (ix+1),a
.next:  ld de,8
        add ix,de
        ld (v_lptr),ix
        pop ix
plot_out:
        ld de,PLOT_SLOW16
        call debt_out
        ld a,(v_r)
        ld b,a
        sub 16
        and $7f
        ld c,a
        ld a,b
        and $80
        or c
        ld (v_r+1),a
        pop de
        HLIB_SPEED_OUT_A v_pspeed
        pop bc
        ld a,(v_r+1)
        ld r,a
        pop af
        ret

; HL = the game's HL (pushed by the stub; plot_common's frame: ret, AF, BC, DE, IX, then this call's return)
game_hl:
        push de
        ld hl,14
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        pop de
        ret

; A = the row the game's SP points at in the row table: (SP - rowtab) / 2
sp_row: ld hl,(v_hsp)
        ld de,(lv_rowtab)
        or a
        sbc hl,de
        srl h
        rr l
        ld a,l
        ret

; ---------------------------------------------------------------------------------------------------------------
; Sprites off for a wipe or a message (stubs like the plot stubs, at the wipe entries and the text printer): the
; screen's attributes go back to the original's (B) when a present put the scenery's there; sprites stay off
; until the next attribute snapshot. R as plot_common.
hide_common:
        push af
        ld a,r
        ld (v_r),a
        push bc
        HLIB_SPEED_IN_ABC v_pspeed
        push de
        push hl
        call debt_in
        nextreg $22,0
        nextreg $15,0
        ld a,1
        ld (v_off),a
        ld a,(v_shown)
        or a
        jr z,.r
        xor a
        ld (v_shown),a
        nextreg $50,WORK_PAGE
        ld hl,$0200
        ld de,SCR_ATTR
        call copy_rows
        nextreg $50,$ff
.r:     pop hl
        jp plot_out

; 16 rows of 28 bytes: HL compact source or buffer (32 a row) as set by the caller's routine below
copy_rows:                      ; HL compact (28 a row) -> DE screen or buffer rows (32 a row)
        ld a,16
.row:   ld bc,28
        ldir
        ex de,hl
        ld bc,4
        add hl,bc
        ex de,hl
        dec a
        jr nz,.row
        ret

rows_rows:                      ; HL rows (32 a row) -> DE rows (32 a row), 28 bytes each
        ld a,16
.row:   ld bc,28
        ldir
        ld bc,4
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        dec a
        jr nz,.row
        ret

rows_out:                       ; HL rows (32 a row) -> DE compact
        ld a,16
.row:   ld bc,28
        ldir
        ld bc,4
        add hl,bc
        dec a
        jr nz,.row
        ret

; ---------------------------------------------------------------------------------------------------------------
; The attribute snapshot: the CALL after the loop's attribute pass enters here (its return address on the game's
; stack as the original's). Keeps the scenery attributes (S), starts the draw list, then jumps to that CALL's own
; target with every register as it came. R: E = 7 (CALL, ld (nn),sp, ld sp,nn, push af, ld a,r); after LD R,A,
; 4 (pop af, ld sp,(nn), jp) to the target's entry, where the original has R = site + 1: reading - 10.
snap:
        ld (v_csp),sp
        ld sp,svc_stack
        push af
        ld a,r
        ld (v_cr),a
        push hl
        ld hl,(snap_t1)         ; the update loop's CALL target
        jr snap_go
snap2:                          ; the message loop's CALL after its attribute pass
        ld (v_csp),sp
        ld sp,svc_stack
        push af
        ld a,r
        ld (v_cr),a
        push hl
        ld hl,(snap_t2)
snap_go:
        ld (snap_jp + 1),hl
        pop hl
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC v_speed
        nextreg $22,0
        call debt_in
        ld a,(lv_on)
        or a
        jr z,.out
        ld hl,$D000             ; S: the scenery's attributes, the buffer's whole 512 bytes (DMA, else LDIR)
        ld de,scenery
        ld bc,512
        call hlib_dma_backend
        or a
        jr z,.cpu
        ld (hlib_dma_row_src),hl
        ld (hlib_dma_row_dst),de
        ld (hlib_dma_row_len),bc
        ld hl,hlib_dma_row
        ld bc,(hlib_dma_row_end - hlib_dma_row) * 256 + $6b
        otir
        jr .cp
.cpu:   ldir
.cp:
        xor a
        ld (v_dcnt),a
        ld (v_off),a
        ld hl,dlist
        ld (v_lptr),hl
        inc a
        ld (v_valid),a
.out:   ld de,SNAP_SLOW16
        call debt_out
        HLIB_SPEED_OUT_A v_speed
        ld a,-10
        call r_target
        pop hl
        pop de
        pop bc
        ld a,(v_cr+1)
        ld r,a
        pop af
        ld sp,(v_csp)
snap_jp: jp 0                   ; operand: the entry's target (snap_t1 or snap_t2)

; v_cr+1 = R target: bit 7 of the reading, (reading + A) in bits 6:0. AF, BC lost.
r_target:
        ld c,a
        ld a,(v_cr)
        ld b,a
        add a,c
        and $7f
        ld c,a
        ld a,b
        and $80
        or c
        ld (v_cr+1),a
        ret

; Hook time before the HALT (worlds 1-3: one HALT an update). Each hook before it adds its time, measured on the
; video line at 28 MHz, plus its parts at the game's clock (DE, 1/16 lines), to v_x; the halt hook reads it.
debt_in:                        ; v_l0 = the line now. AF, BC, HL lost; DE kept.
        call hlib_line
        ld (v_l0),hl
        ret

debt_out:                       ; v_x += 16 x (lines since v_l0) + DE. AF, BC, HL lost; DE kept.
        call hlib_line
        ld bc,(v_l0)
        or a
        sbc hl,bc
        jr nc,.p
        ld bc,311
        add hl,bc
.p:     add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ld bc,(v_x)
        add hl,bc
        ld (v_x),hl
        ret

; The update loop's call of the HALT limiter (LD IY,n; EI; HALT; DI; ...) enters here. This build reaches it
; D = v_carry + v_x later than the original (1/16 lines): v_x the hooks' time since the last HALT, v_carry how
; late the last one left it. If the original was before the interrupt that came while the hooks ran (D more than
; the lines since INT_LINE), it took that interrupt: so does this build, at once, as a real interrupt: the line
; interrupt armed two lines on, the limiter's own EI; HALT meets it, the ROM's IM 1 routine runs and returns to the
; limiter's DI as the original's does; disarmed by the next hook (before any later HALT). The lines since the
; interrupt carry. Otherwise the limiter's HALT meets the same interrupt as the original's.
; R: as the snapshot (reading - 10 at the limiter's entry); the HALT's own R count follows the wait in both.
halt_hook:
        ld (v_csp),sp
        ld sp,svc_stack
        push af
        ld a,r
        ld (v_cr),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC v_speed
        nextreg $22,0
        ld hl,(v_x)
        ld de,(v_carry)
        add hl,de
        ld (v_d),hl             ; D
        ld hl,0
        ld (v_x),hl
        ld (v_carry),hl
        call since_int          ; DE = 1/16 lines since the interrupt
        ld hl,(v_d)
        or a
        sbc hl,de
        jr c,.go
        jr z,.go
        ld hl,v_slips
        inc (hl)
        ld hl,LINT_LATE16
        add hl,de
        ld (v_carry),hl         ; late by the lines since the interrupt, and the line interrupt's own
        call hlib_line
        inc hl
        inc hl
        ld de,311
        or a
        sbc hl,de
        jr nc,.w
        add hl,de
.w:     ld a,l
        nextreg $23,a
        ld a,h
        and 1
        or 2
        nextreg $22,a           ; line interrupt on (ULA interrupt kept)
.go:    HLIB_SPEED_OUT_A v_speed
        ld a,-10
        call r_target
        pop hl
        pop de
        pop bc
        ld a,(v_cr+1)
        ld r,a
        pop af
        ld sp,(v_csp)
halt_jp: jp 0                   ; operand poked: the level's limiter

since_int:                      ; DE = 16 x ((line - INT_LINE) mod 311). AF, BC, HL lost.
        call hlib_line
        ld bc,INT_LINE
        or a
        sbc hl,bc
        jr nc,.p
        ld bc,311
        add hl,bc
.p:     add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ret

; ---------------------------------------------------------------------------------------------------------------
; The copier call, and the text printer's JP to the copier (message loop), enter here (the copier's return address
; on the game's stack as the original's; the site's one M1 either way).
; Clash fix on and a snapshot this update: the present (window of the original copier's time). Otherwise the game's
; copier at the game's clock, as the original (sprites off).
; R: E = 7; the original returns with R = site + 1 + K (K: the copier's M1s with its RET, cop_k); after LD R,A, 4
; (pop af, ld sp,(nn), ret): reading + K - 10. Plain path: at the copier's entry R = site + 1, 4 after: reading - 10.
copier_hook:
        ld (v_csp),sp
        ld sp,svc_stack
        push af
        ld a,r
        ld (v_cr),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC v_speed
        nextreg $22,0           ; the halt hook's line interrupt off
        ld a,(lv_on)
        or a
        jp z,cop_plain
        ld a,(v_off)
        or a
        jp nz,cop_plain
        ld a,(v_valid)
        or a
        jp z,cop_plain
        call hlib_pace_open
        call text_hole
        call build
        call safe
        call show
        nextreg $50,WORK_PAGE   ; B = the buffer's attributes (the original's screen ones, for a later hide)
        ld hl,BUF_ATTR
        ld de,$0200
        call rows_out
        nextreg $50,$ff
        ld hl,scenery + 2       ; the copier's attribute source: S, for this copy only
cop_src: ld (0),hl              ; operand poked: the copier's LD HL,0xD002 operand
        pop hl
        pop de
        pop bc
        pop af
cop_call: call 0                ; the game's copier at 28 MHz, the game's registers (operand poked)
        push af
        push bc
        push de
        push hl
        ld hl,(v_csp)
cop_sp: ld (0),hl               ; the SP the copier saved, as the original's (operand: the copier's own, poked)
        ld hl,BUF_ATTR
cop_src2: ld (0),hl             ; its attribute source back to the buffer (operand poked)
        exx                     ; HL' (where its attribute source ended) as the original's
        push bc
        ld bc,$D000 - scenery
        add hl,bc
        pop bc
        exx
        ld a,1
        ld (v_shown),a
        call hlib_pace_tick
        ld hl,COP_LINES16
        ld a,(v_speed)
        call hlib_pace_wait
        ld hl,(v_carry)         ; the window's overrun (the library's debt) and its slow parts carry to the HALT
        ld de,(HLIB_V_PACE + 4)
        add hl,de
        ld de,COP_SLOW16
        add hl,de
        ld (v_carry),hl
        ld hl,0
        ld (HLIB_V_PACE + 4),hl
        ld a,(cop_k)
        sub 10
        call r_target
        HLIB_SPEED_OUT_A v_speed
        pop hl
        pop de
        pop bc
        ld a,(v_cr+1)
        ld r,a
        pop af
        ld sp,(v_csp)
        ret
cop_plain:
        nextreg $15,0
        xor a
        ld (v_shown),a
        ld (v_valid),a
        HLIB_SPEED_OUT_A v_speed
        ld a,-10
        call r_target
        pop hl
        pop de
        pop bc
        ld a,(v_cr+1)
        ld r,a
        pop af
        ld sp,(v_csp)
cop_jp: jp 0                    ; the game's copier (operand poked)

; Wait until the beam is below the play area (lines SAFE_LO to SAFE_HI), keeping the window's count.
safe:   ld de,0
.poll:  push de
        call hlib_line
        pop de
        ld a,h
        or a
        jr nz,.hi
        ld a,l
        cp SAFE_LO
        ret nc
        jr .wait
.hi:    ld a,l
        cp SAFE_HI - 256
        ret c
.wait:  push de
        call hlib_pace_tick
        pop de
        dec de
        ld a,d
        or e
        jr nz,.poll
        ret                     ; no line counter: go on

; ---------------------------------------------------------------------------------------------------------------
; Patterns for the noted figures into the pattern half not on show; the sprite list (x, y, pattern, spare).
; Each figure: W byte columns of graphic, rows R, at column col and row-table row y (screen line y - 24); colour
; index per cell from the kind (turrican_2.KINDS; index = 1 black, 2-8 inks 1-7, 9-15 bright).
build:
        ld hl,pbyte             ; the pattern bytes with or without the text's hole (one choice a present)
        ld a,(v_hole)
        or a
        jr z,.pb
        ld hl,pbyte_h
.pb:    ld (pattern.c1 + 1),hl
        ld (pattern.c2 + 1),hl
        ld a,(v_half)
        ld (v_pat),a
        xor a
        ld (v_ns),a
        ld hl,sprlist
        ld (v_sp),hl
        ld hl,$ffff
        ld (v_lastg),hl
        ld a,(v_dcnt)
        or a
        ret z
        ld b,a
        push ix
        ld ix,dlist
        nextreg $50,TABLE_PAGE
.fig:   push bc
        call figure
        ld de,8
        add ix,de
        pop bc
        djnz .fig
        nextreg $50,$ff
        pop ix
        ret

; One draw entry at IX.
figure: ld a,(ix+0)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,kinds
        add hl,de               ; the kind's 8 bytes: W, rows, colour mode, colour offset lo, hi, colour rows,
        ld a,(hl)               ; fixed index, bytes a pair (2 masked, 1 opaque)
        ld (f_w),a
        inc hl
        ld a,(hl)
        ld (f_rows),a
        inc hl
        ld a,(hl)
        ld (f_mode),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (f_crows),a
        inc hl
        ld a,(hl)
        ld (f_fix),a
        inc hl
        ld a,(hl)
        ld (f_pair),a
        ld l,(ix+3)
        ld h,(ix+4)
        ld (f_g),hl
        add hl,de
        ld (f_col),hl           ; colour bytes
        ; the same graphic as the last single-pattern figure: reuse its pattern (not in a text present)
        ld a,(v_hole)
        or a
        jr nz,.cells
        ld a,(f_mode)
        cp 3
        jr nz,.cells
        ld a,(f_w)
        cp 3
        jr nc,.cells
        ld a,(f_rows)
        cp 17
        jr nc,.cells
        ld hl,(v_lastg)
        ld de,(f_g)
        or a
        sbc hl,de
        jr nz,.cells
        ld a,(v_lastk)
        cp (ix+0)
        jr nz,.cells
        ld a,(v_lastp)
        ld (f_pn),a
        ld c,0
        ld b,0
        jp add_sprite
.cells: call colours
        ; sprites: rows of 16, columns of 2 bytes
        ld b,0                  ; b = sprite row
.srow:  ld c,0                  ; c = sprite column (in bytes: 0, 2)
.scol:  ld a,(v_pat)
        ld hl,v_half
        sub (hl)
        cp SMAX
        ret nc                  ; the half is full: the rest of this update's figures are not shown
        push bc
        call pattern
        pop bc
        call add_sprite
        inc c
        inc c
        ld a,(f_w)
        cp c
        jr z,.ncol
        jr nc,.scol
.ncol:  ld a,b
        add a,16
        ld b,a
        ld a,(f_rows)
        cp b
        jr z,.done
        jr nc,.srow
.done:  ld a,(f_mode)
        cp 3
        ret nz
        ld hl,(f_g)
        ld (v_lastg),hl
        ld a,(ix+0)
        ld (v_lastk),a
        ld a,(f_pn)
        ld (v_lastp),a
        ret

; The sprite for pattern f_pn at sprite row B, column C (bytes) of the figure at IX.
add_sprite:
        ld a,(v_ns)
        cp SMAX
        ret nc
        inc a
        ld (v_ns),a
        ld hl,(v_sp)
        ld a,(ix+2)             ; x = 32 + 8 x (col + C): 9 bits
        add a,c
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push bc
        ld bc,32
        add hl,bc
        pop bc
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(ix+1)             ; y = 8 + row + B (screen line row - 24, sprite y + 32): 9 bits
        ld e,a
        ld d,0
        push hl
        ld l,b
        ld h,0
        add hl,de
        ld de,8
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(f_pn)
        ld (hl),a
        inc hl
        ld (v_sp),hl
        ret

; f_ci: the colour index of each cell (up to 4 rows of 3), from the kind's colour mode:
; 0 = m16 style (0 = not written: the figure's own from its other cells), 1 = n24 style (0 = black ink),
; 2 = one byte for all cells in the entry (o16), 3 = the kind's fixed index.
colours:
        ld a,(f_mode)
        cp 3
        jr nz,.own
        ld a,(f_fix)
        ld hl,f_ci
        ld b,12
.fill:  ld (hl),a
        inc hl
        djnz .fill
        ret
.own:   cp 2
        jr nz,.bytes
        ld a,(ix+6)
        ld hl,f_raw
        ld b,12
.f2:    ld (hl),a
        inc hl
        djnz .f2
        jr .map
.bytes: ld hl,f_raw
        ld b,12
.clr:   ld (hl),0
        inc hl
        djnz .clr
        ld hl,(f_col)           ; f_crows rows of f_w bytes -> f_raw (rows of 3)
        ld de,f_raw
        ld a,(f_crows)
        ld b,a
.br:    push bc
        push de
        ld a,(f_w)
        ld c,a
        ld b,0
        ldir
        pop de
        ex de,hl
        ld bc,3
        add hl,bc
        ex de,hl
        pop bc
        djnz .br
.map:   ; fallback for mode 0/2: the first non-zero byte, else bright white
        ld hl,f_raw
        ld b,12
        ld c,0
.fb:    ld a,(hl)
        or a
        jr nz,.got
        inc hl
        djnz .fb
        ld a,$47
.got:   ld (f_fallback),a
        ld hl,f_raw
        ld de,f_ci
        ld b,12
.m:     ld a,(hl)
        or a
        jr nz,.nz
        ld a,(f_mode)
        cp 1
        ld a,0
        jr z,.nz                ; n24 style: 0 is black ink
        ld a,(f_fallback)
.nz:    call index
        ld (de),a
        inc hl
        inc de
        djnz .m
        ret

; A = an attribute byte's ink and bright -> colour index (1 black, 2-8 inks, 9-15 bright inks)
index:  push bc
        ld c,a
        and 7
        jr z,.black
        inc a
        bit 6,c
        jr z,.k
        add a,7
.k:     pop bc
        ret
.black: ld a,1
        pop bc
        ret

; One 16 x 16 pattern: sprite row B (figure rows B to B+15), byte columns C, C+1. Pattern f_pn = v_pat++.
pattern:
        ld a,(v_pat)
        ld (f_pn),a
        inc a
        ld (v_pat),a
        dec a
        push bc
        ld e,a                  ; upload index: 256-byte slot n >> 1, bit 7 = the odd half
        srl a
        bit 0,e
        jr z,.ev
        or $80
.ev:    ld bc,$303b
        out (c),a
        pop bc
        ld a,b
        ld (p_r0),a
        ld a,c
        ld (p_c0),a
        ld d,16                 ; rows
.row:   push de
        ld a,(p_c0)
.c1:    call pbyte              ; operand: pbyte or pbyte_h (build)
        ld a,(p_c0)
        inc a
.c2:    call pbyte
        ld hl,p_r0
        inc (hl)
        pop de
        dec d
        jr nz,.row
        ret

; A text present (entered from the text printer's JP, not from the loop's CALL): the hole is the printed text, byte
; columns h_c0 to h_c1-1 (the printer's column variable, the column after the last character, less the characters
; printed: its string pointer less the string's start) on the lines the printer writes, marked in h_map: its walk of
; the row table from its row variable x 2 (lv_tform bit 0: as 16 bits, else 8), 16 rows, or (bit 1) 8 times every
; other row and the line below it.
text_hole:
        ld hl,(v_csp)           ; the game's return address
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(lv_copret)       ; the loop's copier call returns here
        or a
        sbc hl,de
        ld a,0
        jp z,.set
        ld hl,(lv_tstr)
        ld c,(hl)
        inc hl
        ld b,(hl)               ; BC = the string's start
        ld hl,(lv_tptr)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; HL = the printer's pointer (at the end mark)
        or a
        sbc hl,bc
        ld b,l                  ; characters printed
        ld hl,(lv_tcol)
        ld a,(hl)               ; the column after the last character
        ld (h_c1),a
        sub b
        ld (h_c0),a
        ld hl,h_map
        ld b,16
.clr:   ld (hl),0
        inc hl
        djnz .clr
        ld hl,(lv_trow)
        ld l,(hl)
        ld h,0
        add hl,hl               ; row x 2
        ld a,(lv_tform)
        bit 0,a
        jr nz,.w16
        ld h,0                  ; as the printer's ADD A,A
.w16:   ld de,(lv_rowtab)
        add hl,de               ; its first row-table entry
        ld b,16
        bit 1,a
        jr z,.row
        ld b,8
.row:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        call .mark
        ld a,(lv_tform)
        bit 1,a
        jr z,.nx
        inc d                   ; the line below (INC H)
        call .mark
        inc hl                  ; and the row it takes and leaves
        inc hl
.nx:    djnz .row
        ld a,1
.set:   ld (v_hole),a
        ret
; The line of back buffer address DE (0xC000-0xCFFF, screen layout) marked in h_map; HL and B kept.
.mark:  ld a,d
        sub $c0
        ret c
        cp $10
        ret nc
        push hl
        push bc
        ld c,a
        and 7
        ld b,a                  ; line bits 0-2
        ld a,e
        rrca
        rrca
        and $38                 ; bits 3-5
        or b
        ld b,a
        ld a,c
        and 8
        rlca
        rlca
        rlca                    ; bit 6
        or b
        ld c,a                  ; the line, 0-127
        rrca
        rrca
        rrca
        and $0f
        ld hl,h_map
        add hl,a
        ld a,c
        and 7
        ld b,a
        ld a,1
        jr z,.m1
.m0:    add a,a
        djnz .m0
.m1:    or (hl)
        ld (hl),a
        pop bc
        pop hl
        ret

; pbyte, but blank where the text is: figure row (p_r0) on line (ix+1) + (p_r0) - 24, byte column A at screen
; column (ix+2) + A.
pbyte_h:
        ld c,a
        ld a,(p_r0)
        add a,(ix+1)
        jr c,.out               ; row 256 or more: below the play area
        sub 24
        jr c,.out
        cp 128
        jr nc,.out
        ld e,a
        rrca
        rrca
        rrca
        and $0f
        ld hl,h_map
        add hl,a
        ld a,e
        and 7
        ld b,a
        ld a,(hl)
        jr z,.t
.sh:    rrca
        djnz .sh
.t:     rrca
        jr nc,.out              ; not a text line
        ld a,(ix+2)
        add a,c
        ld hl,h_c0
        cp (hl)
        jr c,.out
        inc hl
        cp (hl)                 ; h_c1
        jr nc,.out
        jp pbyte.blank
.out:   ld a,c
        ; fall into pbyte

; 8 pixels (4 bytes) for figure byte column A at figure row (p_r0): transparent outside the figure.
pbyte:  ld c,a
        ld a,(f_w)
        dec a
        cp c
        jp c,.blank
        ld a,(p_r0)
        ld b,a
        ld a,(f_rows)
        dec a
        cp b
        jp c,.blank
        ld a,(ix+5)             ; mirrored: column W-1-c, bits reversed
        or a
        ld a,c
        jr z,.nm
        ld a,(f_w)
        dec a
        sub c
.nm:    ld e,a                  ; E = graphic column
        ld a,(f_w)
        ld d,a
        ld a,e
        ld e,b
        mul d,e                 ; DE = row x W
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a                  ; DE = row x W + column
        ld a,(f_pair)
        cp 2
        jr nz,.op
        ex de,hl
        add hl,hl
        ex de,hl                ; x 2: (pix, mask) pairs
.op:    ld hl,(f_g)
        add hl,de
        ld a,(hl)               ; pix
        ld d,a
        ld e,0                  ; mask (opaque: none)
        ld a,(f_pair)
        cp 2
        jr nz,.o2
        inc hl
        ld e,(hl)
.o2:    ld a,(ix+5)
        or a
        jr z,.cell
        ld a,d
        mirror a
        ld d,a
        ld a,e
        mirror a
        ld e,a
.cell:  ; colour index: cell row min(((y + r) >> 3) - (y >> 3), crows-1), cell column c
        push de
        ld a,(ix+1)
        ld e,a
        add a,b
        rra                     ; carry in from the add: 9-bit sum
        rrca
        rrca
        and $3f
        ld d,a                  ; (y + r) >> 3
        ld a,e
        rrca
        rrca
        rrca
        and $1f
        ld e,a
        ld a,d
        sub e                   ; cell row
        ld e,a
        ld a,(f_crows)
        dec a
        cp e
        jr nc,.cr
        ld e,a
.cr:    ld a,e                  ; index = row x 3 + c
        add a,a
        add a,e
        add a,c
        ld e,a
        ld d,0
        ld hl,f_ci
        add hl,de
        ld a,(hl)
        add a,a                 ; table page offset: index x 512 = (index x 2) << 8
        ld h,a
        pop de
        ; bytes: pixels 7-4 of (pix, mask), then 3-0; each 2 bytes from the table (byte 0 at +0, byte 1 at +256)
        ld a,d
        and $f0
        ld l,a
        ld a,e
        swapnib
        and $0f
        or l
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
        ld a,d
        swapnib
        and $f0
        ld l,a
        ld a,e
        and $0f
        or l
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        ret
.blank: xor a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        ret

; Sprite attributes for this update's list (sprites 0 to ns-1), the rest of the last update's hidden; then the
; other pattern half for the next update and the sprites on.
show:   ld bc,$303b
        xor a
        out (c),a
        ld a,(v_ns)
        or a
        jr z,.hide
        ld b,a
        ld hl,sprlist
.s:     ld a,(hl)               ; x low
        out ($57),a
        inc hl
        ld c,(hl)               ; x bit 8
        inc hl
        ld a,(hl)               ; y low
        out ($57),a
        inc hl
        ld e,(hl)               ; y bit 8
        inc hl
        ld a,c
        and 1
        out ($57),a             ; palette offset 0, no mirror, X8
        ld a,(hl)               ; pattern
        inc hl
        ld d,a
        srl a
        or $c0                  ; visible, 5th byte
        out ($57),a
        ld a,d
        and 1
        rrca
        rrca                    ; N6 in bit 6
        or $80                  ; 4-bit pattern
        ld d,a
        ld a,e
        and 1
        or d
        out ($57),a
        djnz .s
.hide:  ld a,(v_nspr)
        ld hl,v_ns
        sub (hl)
        jr c,.done
        jr z,.done
        ld b,a
.h:     xor a                   ; 4 bytes: byte 3 bit 6 clear (no 5th)
        out ($57),a
        out ($57),a
        out ($57),a
        out ($57),a
        djnz .h
.done:  ld a,(v_ns)
        ld (v_nspr),a
        nextreg $15,1           ; sprites on, over the ULA
        ld a,(v_half)
        xor SMAX
        ld (v_half),a
        ret

; Kind table (8 bytes each): W, rows, colour mode, colour offset (word), colour rows, fixed index, bytes a pair
kinds:  db 2, 16, 0 : dw 64 : db 2, 0, 2         ; K_M16
        db 3, 24, 1 : dw 144 : db 3, 0, 2        ; K_N24
        db 3, 24, 1 : dw 144 : db 3, 0, 2        ; K_N24M
        db 3, 24, 1 : dw 144 : db 3, 0, 2        ; K_M24
        db 3, 24, 1 : dw 144 : db 3, 0, 2        ; K_M24M
        db 2, 16, 2 : dw 0 : db 1, 0, 1          ; K_O16
        db 1, 8, 3 : dw 0 : db 1, 14, 2          ; K_SMALL: bright yellow
        db 1, 8, 3 : dw 0 : db 1, 14, 2          ; K_SHOT: bright yellow
        db 3, 32, 3 : dw 0 : db 1, 15, 2         ; K_PLAYER: bright white

        DEFINE HLIB_NO_BLITTER
        INCLUDE "lib/hlib_dma.asm"
        DEFINE HLIB_PACE_LEAN
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_pace.asm"

options:     db 0               ; trainer bits, from TRAINER_BYTE at boot (bit 0: lives, time, specials)
cur_flag:    db 1               ; the block last served (the start snapshot holds the main block, flag 1)
orig_target: dw 0               ; that block's handover target
svc_flag:    db 0
svc_speed:   db 0
svc_sp:      dw 0
svc_de:      dw 0
svc_len:     dw 0
block_table: ds 3 * 13          ; per flag 1-12: first 8K page, length (data and checksum byte)
code_end:
        ASSERT code_end <= tramp
        SAVEBIN "t2_code.bin",begin,code_end-begin

; The page starts as the ROM's own 0x2000-0x3FFF: the game reads ROM bytes in 0x3800-0x3FFF (the font, and two
; table walks in 1.2 and 3.2), so nothing of the hooks may go above 0x37FF. Below are RAM only (zero at start).
tramp   EQU $3000               ; per level (the installer's list): parameters, then the site stubs
lv_on   EQU tramp               ; 1 = clash fix on in this level
lv_rowtab EQU tramp + 1         ; its row table
cop_k   EQU tramp + 3           ; the copier's M1s with its RET (mod 128)
snap_t1 EQU tramp + 4           ; the update loop's CALL after its attribute pass: its target
snap_t2 EQU tramp + 6           ; the message loop's
lv_copret EQU tramp + 8         ; the loop's copier call + 3 (a present from elsewhere is the text printer's)
lv_trow EQU tramp + 10          ; the text printer's row variable,
lv_tcol EQU tramp + 12          ; its column variable,
lv_tstr EQU tramp + 14          ; its string address variable,
lv_tptr EQU tramp + 16          ; its string pointer (an operand in its code)
lv_tform EQU tramp + 18         ; its form (turrican_2.TEXT_FORMS): bit 0 row x 2 as 16 bits, bit 1 a line below each
lv_stubs EQU tramp + 19
tramp_end EQU $3200
scenery EQU $3200               ; S: the scenery's attributes at the snapshot, 16 rows of 32 (columns 2-29 used)
dlist   EQU $3400               ; DMAX entries of 8: kind, row, column, graphic (2), mirrored, colour byte, spare
sprlist EQU dlist + 8 * DMAX    ; SMAX entries of 5: x (2), y (2), pattern
vars    EQU sprlist + 5 * SMAX
v_hsp   EQU vars                ; the game's SP at a stub
v_lptr  EQU vars + 2
v_dcnt  EQU vars + 4
v_valid EQU vars + 5            ; a snapshot since the last copier call
v_off   EQU vars + 6            ; sprites off (wipe, message) until the next snapshot
v_shown EQU vars + 7            ; the screen holds the scenery's attributes from a present (B the original's)
v_half  EQU vars + 8            ; first pattern of the half the next present fills (0 or 64)
v_nspr  EQU vars + 9
v_r     EQU vars + 10           ; 2: R reading and target (stubs)
v_cr    EQU vars + 12           ; 2: the same (snapshot, copier)
v_csp   EQU vars + 14
v_speed EQU vars + 16
v_pspeed EQU vars + 17
v_pat   EQU vars + 18
v_ns    EQU vars + 19
v_sp    EQU vars + 20
v_lastg EQU vars + 22
v_lastk EQU vars + 24
v_lastp EQU vars + 25
f_w     EQU vars + 26
f_rows  EQU vars + 27
f_mode  EQU vars + 28
f_crows EQU vars + 29
f_fix   EQU vars + 30
f_pair  EQU vars + 31
f_g     EQU vars + 32
f_col   EQU vars + 34
f_pn    EQU vars + 36
f_fallback EQU vars + 37
p_r0    EQU vars + 38
p_c0    EQU vars + 39
f_raw   EQU vars + 40           ; 12
f_ci    EQU vars + 52           ; 12
v_pace  EQU vars + 64           ; 26
v_x     EQU vars + 90           ; 1/16 lines of hook time since the last HALT
v_l0    EQU vars + 92
v_slips EQU vars + 94           ; interrupts taken at once through the line interrupt (a count, for the checks)
v_skips EQU vars + 95           ; interrupts let pass first (early)
v_carry EQU vars + 96           ; how late the last HALT left this build (and the copier window's overrun)
v_d     EQU vars + 98
v_hole  EQU vars + 100          ; this present is the text printer's: no sprite pixels where the text is
h_c0    EQU vars + 101          ; the text's first byte column
h_c1    EQU vars + 102          ; one past its last
h_map   EQU vars + 103          ; 16: the lines it writes (bit = line 0-127)
vars_end EQU vars + 119
svc_stack EQU $37E0             ; top of the hook stack (grows down to vars_end)
regblock EQU $37E0              ; the stub's 20-byte register block (written at boot only)
        ASSERT vars_end + 96 <= svc_stack
        ASSERT regblock + 20 <= $3800

; ---------------------------------------------------------------------------------------------------------------
; Boot set-up (stub_extra, run once by the stub from the stub bank at 0xD000): the trainer choice from bank 5's
; TRAINER_BYTE to options; sprite palette 0 from the ULA's ink
; colours (index 1 black, 2-8 inks 1-7, 9-15 bright inks 1-7), index 0 transparent, every sprite hidden, the clip
; window on the play area (ULA columns 2-29, lines 0-127), sprites off until the first present.
        ORG $D000
setup:  ld a,(TRAINER_BYTE)      ; the trainer choice (a TRN1 POKE in bank 5) to options, page 21 at 0xE000
        ld (options + $C000),a
        nextreg $43,$20         ; sprite palette 0, auto-increment
        nextreg $40,1
        ld e,0                  ; ULA ink 0 (black) -> 1
        call .copy
        ld e,1
.n:     call .copy              ; inks 1-7 -> 2-8
        inc e
        ld a,e
        cp 8
        jr nz,.n
        ld e,9
.b:     call .copy              ; bright inks 9-15 -> 9-15
        inc e
        ld a,e
        cp 16
        jr nz,.b
        nextreg $4b,0           ; transparent index 0
        nextreg $43,$00
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $1c,2           ; sprite clip index reset
        nextreg $19,16
        nextreg $19,239
        nextreg $19,0
        nextreg $19,127
        nextreg $15,0
        ret
; ULA palette entry E (first ULA palette) -> the next sprite palette entry (9-bit)
.copy:  nextreg $43,$00
        ld a,e
        nextreg $40,a
        ld bc,$243b
        ld a,$41
        out (c),a
        inc b
        in d,(c)
        dec b
        ld a,$44
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        nextreg $43,$20
        ld a,(.at)
        nextreg $40,a
        inc a
        ld (.at),a
        ld a,d
        nextreg $44,a
        ld a,h
        nextreg $44,a
        ret
.at:    db 1
setup_end:
        SAVEBIN "t2_setup.bin",setup,setup_end-setup

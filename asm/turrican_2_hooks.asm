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
WORK_PAGE EQU 84                ; bank 42 low: S, the scenery attributes (0x0000), B, the buffer's own (0x0200);
                                ; in slot 0 for the copy (interrupts off), else through slot 3 (WORK_AT)
WORK_AT EQU $6000               ; slot 3, bank 5's upper half (page BANK5_HI) the rest of the time
BANK5_HI EQU 11
TABLE_PAGE EQU 85               ; bank 42 high: conversion tables, 512 bytes per colour index (turrican_2.tables)
BORDCR  EQU $5C48
SCREEN_JP EQU $4075             ; the unpacker's copy of its handover JP target, in screen memory
BLOCK_JP EQU $5E43              ; the loaded block's own copy of that target (the prefix copies it to SCREEN_JP);
                                ; the start's main block keeps the original's there: the set-up points it here
TRAINER_BYTE EQU $4040          ; the trainer choice (turrican_2.TRAINER_BYTE): the boot copies it to options; the
                                ; main block's prefix overwrites it with its unpacker before anything reads it
BUF_ATTR EQU $D002              ; the copied part of the attribute buffer: 16 rows of 28 from column 2
SCR_ATTR EQU $5802
DMAX    EQU 48                  ; draw list entries
SMAX    EQU 64                  ; sprites (and patterns: one 4-bit pattern half)
SAFE_LO EQU 128                 ; the beam may be from line 128 (below the play area) ...
SAFE_HI EQU 296                 ; ... to here when the sprites switch; the copy then outruns it
INT_LINE EQU 248                ; the frame interrupt's video line (NR 0x1E/0x1F numbering; JNext, 128K timing)
; Hook time before the HALT, 1/16 lines of the game's clock (constants: a line reading per stub added more noise
; than the stub's own time varies; JNext, run folder tmp/r5): a plot stub's by kind (table kcost), the snapshot's,
; a hide stub's and its attribute copy's, the halt hook's up to its line reading, the copier hook's outside its
; window. The window's target is the original copier's time for the line it starts on (cop_time).
SNAP_COST16 EQU 52
SNAP_CPU16 EQU 94               ; the snapshot's LDIR on cores without the DMA
HIDE_COST16 EQU 33
HIDE_COPY16 EQU 84
HALT_PRE16 EQU 13               ; the halt hook from its CALL to its line reading, less the original's to its EI
HALT_POST16 EQU 34              ; the halt hook from its line reading to the limiter's EI (18), and the reading's
                                ; place in its line (up to 16)
COP_SLOW16 EQU 22
LINT_LATE16 EQU 40              ; the line interrupt comes two to three lines after the halt hook's reading: after
                                ; its EI (two lines on, a reading late in its line lost the interrupt in JNext)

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
K_SHIP  EQU 9                   ; world 3's ship, 32 x 16: L row, H x (column (H >> 3) + 1), graphic at site+0x17
K_SHIPT EQU 10                  ; the same, graphic at site+0x1D (3.3's form, with a flag test before it)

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
.fast:                          ; no tape messages: LD A,(svc_speed) here becomes LD A,3 (the unpack at 28 MHz)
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
.latch:                         ; no tape messages: its LD (svc_speed),A becomes NOPs (ld_bytes latched the speed)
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
.out:                           ; steady speed: its LD A,(svc_speed) becomes CALL st_speed (28 MHz in a level)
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
        ld (v_info),hl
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
        jp z,.o16
        cp K_SMALL
        jp z,.small
        cp K_SHOT
        jp z,.shot
        cp K_PLAYER
        jp z,.player
        cp K_SHIP
        jp z,.ship
        cp K_SHIPT
        jp z,.shipt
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
.shipt: ld hl,$1D - $17
        add hl,bc
        ld b,h
        ld c,l
.ship:  ld hl,$17
        add hl,bc
        ld a,(hl)
        ld (ix+3),a
        inc hl
        ld a,(hl)
        ld (ix+4),a             ; graphic: the LD DE,nn operand at site+0x17 (+0x1D)
        call game_hl
        ld (ix+1),l             ; row = L
        ld a,h
        rrca
        rrca
        rrca
        and $1f
        inc a
        ld (ix+2),a             ; column = (H >> 3) + 1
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
        ld hl,(v_info)          ; the stub's cost by kind
        ld a,(hl)
        ld hl,kcost
        add hl,a
        ld e,(hl)
        ld d,0
plot_add:                       ; v_x += DE
        ld hl,(v_x)
        add hl,de
        ld (v_x),hl
        ld a,(v_r)
        ld b,a
plot_rd: sub 16                 ; R: the reading - 16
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
        nextreg $22,0
        nextreg $15,0
        ld a,1
        ld (v_off),a
        ld a,(v_shown)
        or a
        jr z,.r
        xor a
        ld (v_shown),a
        nextreg $53,WORK_PAGE   ; slot 3: interrupts may be on here, and the ROM's IM 1 routine never uses it
        ld hl,WORK_AT + $0200
        ld de,SCR_ATTR
        call copy_rows
        nextreg $53,BANK5_HI
        ld de,HIDE_COST16 + HIDE_COPY16
        jr .r2
.r:     ld de,HIDE_COST16
.r2:    pop hl
        jp plot_add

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
        ld de,SNAP_COST16
        ld a,(lv_on)
        or a
        jr z,.out
        nextreg $53,WORK_PAGE   ; S: the scenery's attributes, the buffer's whole 512 bytes (DMA, else LDIR), into
        ld hl,$D000             ; WORK_PAGE through slot 3 (interrupts may be on: the IM 1 routine needs slot 0)
        ld de,WORK_AT + scenery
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
        ld de,SNAP_COST16
        jr .cp
.cpu:   ldir
        ld de,SNAP_COST16 + SNAP_CPU16
.cp:    nextreg $53,BANK5_HI
        xor a
        ld (v_dcnt),a
        ld (v_off),a
        ld hl,dlist
        ld (v_lptr),hl
        inc a
        ld (v_valid),a
.out:   ld hl,(v_x)
        add hl,de
        ld (v_x),hl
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

; The update loop's call of the HALT limiter (LD IY,n; EI; HALT; DI; ...) enters here. This build reaches it
; D = v_carry + v_x later than the original (1/16 lines): v_x the hooks' time since the last HALT, v_carry how
; late the last one left it. If the original was before the interrupt that came while the hooks ran (D more than
; the lines since INT_LINE), it took that interrupt; if the next one comes before this build's own EI, the
; original took that one (HALT_POST16). Either way so does this build, at once, as a real interrupt: the line
; interrupt armed three lines on, the limiter's own EI; HALT meets it, the ROM's IM 1 routine runs and returns to the
; limiter's DI as the original's does; disarmed by the next hook (before any later HALT). The lines since the
; interrupt carry to the copier window, which repays them. Otherwise the limiter's HALT meets the same interrupt
; as the original's.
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
        ld de,HALT_PRE16        ; the original was at its HALT this much before this reading
        add hl,de
        ld (v_d),hl             ; D
        ld hl,0
        ld (v_x),hl
        ld (v_carry),hl
        call since_int          ; DE = 1/16 lines since the interrupt
        ld hl,(v_d)
        or a
        sbc hl,de
        jr z,.nx
        ld hl,LINT_LATE16
        jr nc,.slip             ; D more: the original took the last interrupt
.nx:    ld hl,311 * 16 - HALT_POST16
        or a
        sbc hl,de
        jr nc,.go               ; this build's EI comes before the next interrupt: both take it
        ld hl,LINT_LATE16 - 311 * 16    ; it would come after it: the original took that one
.slip:  add hl,de
        ld (v_carry),hl         ; late by the lines since that interrupt, and the line interrupt's own
        ld hl,v_slips
        inc (hl)
        call hlib_line
        inc hl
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
; Clash fix on and a snapshot this update: the present (window of the original copier's time, less how late the
; HALT left this build; ticked once a figure, as the build can pass the window's start line). The original's time
; comes from the line it would have started on (cop_time). Otherwise the game's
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
        ld hl,(v_carry)         ; how late this build is: what the HALT left (worlds without a HALT: and the
        ld a,(lv_nohalt)        ; hooks' time since the last window); the window repays it (the library's debt)
        or a
        jr z,.dh
        ld de,(v_x)
        add hl,de
        ld de,0
        ld (v_x),de
.dh:    ld (HLIB_V_PACE + 4),hl
        call since_int          ; when the original made this call: now (the line's middle) less that
        ld hl,8
        add hl,de
        ld de,(HLIB_V_PACE + 4)
        or a
        sbc hl,de
        jr nc,.s
.wrap:  ld de,311 * 16
        add hl,de
        jr nc,.wrap
.s:     ld (v_cs),hl
        call text_hole
        call build
.safe:  call safe               ; steady speed: CALL st_wait
        call show
        nextreg $50,WORK_PAGE   ; B = the buffer's attributes (the original's screen ones, for a later hide); the
        ld hl,BUF_ATTR          ; page stays for the copy (interrupts are off)
        ld de,$0200
        call rows_out
        ld hl,scenery + 2       ; the copier's attribute source: S, for this copy only
cop_src: ld (0),hl              ; operand poked: the copier's LD HL,0xD002 operand
        pop hl
        pop de
        pop bc
        pop af
cop_call: call 0                ; the game's copier at 28 MHz, the game's registers (operand poked)
        nextreg $50,$ff
        push af
        push bc
        push de
        push hl
        ld hl,(v_csp)
cop_sp: ld (0),hl               ; the SP the copier saved, as the original's (operand: the copier's own, poked)
        ld hl,BUF_ATTR
cop_src2: ld (0),hl             ; its attribute source back to the buffer (operand poked)
        ld hl,(lv_cvar)         ; where its attribute source ended, as the original's: the stored form's
        ld a,h                  ; variable and HL, else HL'
        or l
        jr z,.exx
        ld bc,$D000 - scenery
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        add hl,bc
        ex de,hl
        ld (hl),d
        dec hl
        ld (hl),e
        pop hl
        add hl,bc
        push hl
        jr .fixed
.exx:   exx
        push bc
        ld bc,$D000 - scenery
        add hl,bc
        pop bc
        exx
.fixed:
        ld a,1
        ld (v_shown),a
        call hlib_pace_tick
        ld bc,(v_cs)            ; the original copier's time for that start
        call cop_time
        ld a,(v_speed)
.pwait: call hlib_pace_wait     ; steady speed: three NOPs (no original copier time to wait out)
        ld hl,(HLIB_V_PACE + 4) ; what the window could not repay, and its slow parts, carry to the HALT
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
.valid: ld (v_valid),a          ; steady speed: CALL st_plain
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

; HL = the original copier call's time (1/16 lines) for a call BC = 1/16 lines after INT_LINE: the level's model
; (lv_cmod -> cmod_exx / cmod_stored, turrican_2.COPIER_MODEL): from r0 up from lo to hi over lr, high to rf,
; down over lf, then lo; slopes kr, kf in 1/256 of (hi - lo) a sixteenth. IX kept, IY saved.
cop_time:
        push iy
        ld iy,(lv_cmod)
        ld l,c
        ld h,b
        ld e,(iy+0)
        ld d,(iy+1)
        or a
        sbc hl,de
        jr nc,.d
        ld de,311 * 16
        add hl,de
.d:     ld e,(iy+2)             ; HL = d, since r0
        ld d,(iy+3)
        push hl
        or a
        sbc hl,de
        pop hl
        jr nc,.up
        ld a,(iy+4)             ; rising: lo + d x kr / 256
        call .mul
        ld e,(iy+10)
        ld d,(iy+11)
        add hl,de
        pop iy
        ret
.up:    ld e,(iy+5)             ; rf
        ld d,(iy+6)
        or a
        sbc hl,de
        jr c,.hi                ; between the rise and the fall: hi
        ld e,(iy+7)             ; lf
        ld d,(iy+8)
        push hl
        sbc hl,de
        pop hl
        jr nc,.lo
        ld a,(iy+9)             ; falling: hi - e x kf / 256
        call .mul
        ex de,hl
        ld l,(iy+12)
        ld h,(iy+13)
        or a
        sbc hl,de
        pop iy
        ret
.hi:    ld l,(iy+12)
        ld h,(iy+13)
        pop iy
        ret
.lo:    ld l,(iy+10)
        ld h,(iy+11)
        pop iy
        ret
.mul:   ld d,h                  ; HL = HL x A / 256 (HL under 0x800)
        ld e,a
        mul d,e
        push de
        ld d,l
        ld e,a
        mul d,e
        ld l,d
        ld h,0
        pop de
        add hl,de
        ret
; The copier time models (JNext, run folder tmp/r5/copfit.py: 600 to 1,500 calls a level, residual 31 to 33 T rms):
; r0, lr, kr, rf, lf, kf, lo, hi. The stored form's copier runs in contended bank 5 (3.1, 3.3, 4.1, 4.2, 5.2).
cmod_exx:    dw 398, 606 : db 54 : dw 2942, 726 : db 45 : dw 5588, 5715
cmod_stored: dw 4926, 1056 : db 106 : dw 2637, 1491 : db 75 : dw 6025, 6463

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
        exx                     ; the game's alternate registers (the patterns use them)
        push bc
        push de
        push hl
        exx
        ld ix,dlist
        nextreg $50,TABLE_PAGE
.fig:   push bc
.fcall: call figure             ; Enhanced colours: CALL en_figure
.tick:  call hlib_pace_tick     ; the window counts every line: a long build may pass its start line
        ld de,8
        add ix,de
        pop bc
        djnz .fig
        nextreg $50,$ff
        exx
        pop hl
        pop de
        pop bc
        exx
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
.x:     ld (hl),e               ; Enhanced colours: CALL en_x (the pattern's palette slice in x's high byte)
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
; Set up once a pattern: each column's place in the graphic (DE for the first, the alternate DE for the second),
; its colour's table page (H, H') and its conversion (conv: masked pairs, convm: the same mirrored, convo: opaque
; bytes, blank4: outside the figure); then each row is two calls, the table page changing at the cell rows. Rows
; past the figure are blank. In a text present a column inside the text's columns is blank on the text's lines.
pattern:
        ld a,(v_pat)
        ld (f_pn),a
        inc a
        ld (v_pat),a
        dec a
        ld e,a                  ; upload index: 256-byte slot n >> 1, bit 7 = the odd half
        srl a
        bit 0,e
        jr z,.ev
        or $80
.ev:    push bc
        ld bc,$303b
        out (c),a
        pop bc
        ld a,b
        ld (p_r0),a
        ld a,(f_w)              ; rows of the graphic a row apart: W pairs (W bytes opaque)
        ld e,a
        ld a,(f_pair)
        cp 2
        ld a,e
        ld hl,convo
        jr nz,.op
        add a,a
        ld hl,conv
        bit 0,(ix+5)
        jr z,.op
        ld hl,convm
.op:    ld (p_step),a
        cp e
        jr z,.o1                ; opaque: the conversion leaves DE on the byte
        dec a                   ; masked: on the mask byte
.o1:    ld (conv.sk + 1),a
        ld (convm.sk + 1),a
        ld (convo.sk + 1),a
        ld (.c0 + 1),hl
        ld (p_conv),hl
        ld a,c
        inc a
        cp e
        jr c,.in1
        ld hl,blank4            ; the second column is outside the figure
.in1:   ld (.c1 + 1),hl
        ld (p_conv1),hl
        ld a,(f_rows)           ; rows of the figure in this pattern
        sub b
        cp 16
        jr c,.nr
        ld a,16
.nr:    ld (p_nrow),a
        ld a,(ix+1)             ; the first row's screen line (text) and cell row
        ld l,a
        ld h,0
        ld a,b
        add hl,a
        push hl
        ld de,-24
        add hl,de
        ld (p_line),hl
        pop hl
        ld a,l
        and 7
        neg
        add a,8
        ld (p_left),a           ; rows to the next cell row
        ld a,l
        srl h
        rra
        rra
        rra
        and $3f
        ld e,a                  ; (y + B) >> 3
        ld a,(ix+1)
        rrca
        rrca
        rrca
        and $1f
        neg
        add a,e
        ld (p_cr),a             ; the cell row (clamped in .cells)
        ld hl,f_ci
        ld a,c
        add hl,a
        ld (p_ci),hl
        ld e,0                  ; text columns: bit 0 the first column, bit 1 the second
        ld a,(v_hole)
        or a
        jr z,.nh
        ld a,(ix+2)
        add a,c
        inc a
        call .inh
        rl e
        ld a,(ix+2)
        add a,c
        call .inh
        rl e
.nh:    ld a,e
        ld (p_hc),a
        ld a,c                  ; sources: the second column's in the alternate DE, the first's in DE
        inc a
.sa:    call .src               ; Enhanced colours: both CALL en_src
        push hl
        exx
        pop de
        exx
        ld a,c
.sb:    call .src
        ex de,hl
        ld a,(p_cr)
        call .cells
        ld a,(p_nrow)
        ld b,a
.row:   ld a,(p_hc)
        or a
        call nz,.hrow
.c0:    call 0                  ; operand: the first column's conversion
        exx
.c1:    call 0                  ; the second's
        exx
        ld a,(p_left)
        dec a
        jr nz,.nb
        ld a,(p_cr)
        inc a
        call .cells
        ld a,8
.nb:    ld (p_left),a
        djnz .row
        ld a,(p_nrow)
        sub 16
        ret z
        neg
        ld b,a
        xor a
.bl:    out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        djnz .bl
        ret
; HL = the graphic's address of figure row B (p_r0), screen column A of the figure (mirrored: W - 1 - A)
.src:   ld l,a
        bit 0,(ix+5)
        jr z,.nm
        ld a,(f_w)
        dec a
        sub l
        ld l,a
.nm:    ld a,(f_w)
        ld d,a
        ld a,(p_r0)
        ld e,a
        mul d,e
        ld a,l
        add de,a
        ld a,(f_pair)
        cp 2
        jr nz,.s1
        ex de,hl
        add hl,hl
        ex de,hl
.s1:    ld hl,(f_g)
        add hl,de
        ret
; Cell row A (clamped to the figure's colour rows): H = the first column's table page, H' the second's. B, DE
; and the alternate DE kept.
.cells: ld hl,f_crows
        cp (hl)
        jr c,.ck
        ld a,(hl)
        dec a
.ck:    ld (p_cr),a
        ld l,a
        add a,a
        add a,l
        ld hl,(p_ci)
        add hl,a
        ld a,(hl)
        inc hl
        ld l,(hl)
        sla l
        add a,a
        ld h,a
        ld a,l
        exx
        ld h,a
        exx
        ret
; Carry set when screen column A is inside the text (h_c0 to h_c1 - 1)
.inh:   ld hl,h_c0
        cp (hl)
        ccf
        ret nc
        inc hl
        cp (hl)
        ret
; A text present's row: on a text line (h_map) its text columns are blank. H, B, DE kept.
.hrow:  push hl
        ld hl,(p_line)
        inc hl
        ld (p_line),hl
        dec hl
        ld a,h
        or a
        jr nz,.nt
        ld a,l
        cp 128
        jr nc,.nt
        ld c,a
        rrca
        rrca
        rrca
        and $0f
        ld hl,h_map
        add hl,a
        ld a,c
        and 7
        ld c,(hl)
        jr z,.tb
.sh:    rrc c
        dec a
        jr nz,.sh
.tb:    bit 0,c
        jr z,.nt
        ld a,(p_hc)
        ld hl,(p_conv)
        rra
        jr nc,.h0
        ld hl,hole4
.h0:    ld (.c0 + 1),hl
        ld hl,(p_conv1)
        rra
        jr nc,.h1
        ld hl,hole4
.h1:    ld (.c1 + 1),hl
        pop hl
        ret
.nt:    ld hl,(p_conv)
        ld (.c0 + 1),hl
        ld hl,(p_conv1)
        ld (.c1 + 1),hl
        pop hl
        ret

; 8 pixels (4 bytes to the pattern port) from the (pix, mask) pair at DE through table page H (the 4-pixel table:
; index pix nibble << 4 | mask nibble, byte 0 at +0, byte 1 at +256); DE then steps to the next row's pair.
conv:   ld a,(de)               ; pix
        ld c,a
        inc de
        ld a,(de)               ; mask
        swapnib
        xor c
        and $0f
        xor c                   ; pixels 7-4: pix high nibble, mask high nibble
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
        ld a,c
        swapnib
        ld c,a
        ld a,(de)
        xor c
        and $0f
        xor c                   ; pixels 3-0
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
.sk:    ld a,0                  ; operand: to the next row's pair
        add de,a
        ret
convm:  ld a,(de)               ; the same, mirrored
        mirror a
        ld c,a
        inc de
        ld a,(de)
        mirror a
        swapnib
        xor c
        and $0f
        xor c
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
        ld a,c
        swapnib
        ld c,a
        ld a,(de)
        mirror a
        xor c
        and $0f
        xor c
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
.sk:    ld a,0
        add de,a
        ret
convo:  ld a,(de)               ; opaque: no mask (cleared pixels black)
        ld c,a
        and $f0
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
        ld a,c
        swapnib
        and $f0
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
.sk:    ld a,0
        add de,a
        ret
hole4:  ld a,(p_step)           ; a column under the text: transparent, DE to the next row
        add de,a
blank4: xor a                   ; outside the figure: transparent
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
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
.pal:   and 1                   ; Enhanced colours: AND $F1 (the palette offset add_sprite put there)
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

; A plot stub's time by kind, 1/16 lines of the game's clock (JNext: the stub's whole time less the instruction
; it displaces; run folder tmp/r5)
kcost:  db 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29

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
        db 4, 16, 3 : dw 0 : db 1, 15, 2         ; K_SHIP: bright white
        db 4, 16, 3 : dw 0 : db 1, 15, 2         ; K_SHIPT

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

; ---------------------------------------------------------------------------------------------------------------
; Steady speed (1.1, a menu choice, off by default; games/turrican_2.md "Round 7"). The build without it holds the
; ROM's bytes here; with it, this block and five changes to the code above (turrican_2.steady_changes): the game at
; 28 MHz in every level (the installer's exit, st_speed); no interrupt in play (the update loop's HALT call only
; sets IY as the limiter's LD IY,n does, st_halt); each present st_beats' lines after the last one's target time
; (st_wait), the level's beat: the original's pace in its quiet scenes (turrican_2.STEADY_BEAT), so busy scenes no
; longer slow down. Time is read from the line counter at the snapshot (st_snap), each figure of the build, the
; present's waits and after the copy (st_tick, at hlib_pace_tick's head: the window it keeps is not used); each
; stretch between two readings must be under a frame (at 28 MHz: JNext, Round 7).
        ORG code_end
st_begin:
st_speed:                       ; A = the speed the installer leaves: 28 MHz in a level, 3.5 MHz in the main block
        ld a,(cur_flag)         ; (title, menus, name entry, ending: the game's own speed; the latch would hold the
        cp 2                    ; level's 28 MHz after a game over)
        ld a,3
        ret nc
        xor a
        ret
st_halt:                        ; the HALT hook's head jumps here: IY as the limiter leaves it, nothing else
        push hl
        push de
        ld hl,(halt_jp + 1)     ; the level's limiter: LD IY,n; EI; HALT; DI; LD (n),IY; RET
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        pop iy
        pop de
        pop hl
        ret
st_plain:                       ; the plain present (A = 0): no target to keep
        ld (v_valid),a
        ld (st_ok),a
        ret
st_wait:                        ; in the present for safe: the beat, then the beam below the play area
        ld a,(st_ok)
        or a
        jr z,.first
        call hlib_line
        call .adv               ; st_acc: lines since the last target
.loop:  ld a,(cur_flag)
        add a,a
        ld e,a
        ld d,0
        ld hl,st_beats
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the level's beat (lines)
        ld hl,(st_acc)
        or a
        sbc hl,de
        jr nc,.due
        call hlib_line
        call .adv
        jr .loop
.due:   ld de,ST_CATCH          ; past the target: the next one counts from it, by at most ST_CATCH lines
        push hl
        sbc hl,de
        pop hl
        jr c,.keep
        ex de,hl
.keep:  ld (st_acc),hl
        call safe
        call hlib_line
        jr .adv
.first: ld a,1
        ld (st_ok),a
        ld hl,0
        ld (st_acc),hl
        call safe
        call hlib_line
        ld (st_prev),hl
        ret
.adv:   ex de,hl                ; HL = the line now: st_acc += lines since st_prev (under a frame), st_prev = now
        ld hl,(st_prev)
        ld (st_prev),de
        ex de,hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,HLIB_PACE_NL
        add hl,de
.p:     ld de,(st_acc)
        add hl,de
        ld (st_acc),hl
        ret
st_tick:                        ; hlib_pace_tick's head jumps here (a figure in the build, the safe wait, after
        call hlib_line          ; the copy): the lines so far to st_acc; it loses what the tick loses
        jp st_wait.adv
st_snap:                        ; the snapshot hook's LD HL,(v_x): mid-update, the lines so far (DE kept)
        push de
        call hlib_line
        call st_wait.adv
        pop de
        ld hl,(v_x)
        ret
ST_CATCH EQU 155                ; half a frame
st_ok:    db 0                  ; a present since the last plain one (a target to count from)
st_prev:  dw 0                  ; the line at the last reading
st_acc:   dw 0                  ; lines from the last target to st_prev
st_beats: ds 2 * 13             ; per flag: the level's beat in lines (the build writes STEADY_BEAT)
st_end:
        ASSERT st_end <= tramp
        SAVEBIN "t2_steady.bin",st_begin,st_end-st_begin

; ---------------------------------------------------------------------------------------------------------------
; Enhanced colours (1.2, a menu choice, off by default; games/turrican_2.md "Round 8"). The owner's painted sheet:
; every figure the sheet holds is shown from a painted 4-bit picture made ahead of time (turrican_2.enhanced_images),
; in a palette slice of its own (index 0 clear, 1 black, 2-15 its colours); a figure the sheet does not hold keeps
; the per-cell colours. Without it the build is 1.1's: this block takes the first 512 bytes of TABLE_PAGE (colour
; index 0's tables, which no figure uses) and runs from slot 0 during the build only (TABLE_PAGE is there, interrupts
; off); the pictures and each level's index are in their own pages (EN_INDEX_PAGE, the image pages), mapped in slot 7
; for one figure and put back after it (en_figure). Seven changes to the code above (turrican_2.enhanced_changes).
EN_INDEX_PAGE EQU 82            ; bank 41 low: palettes at 0xE000, their loader at 0xE200 (en_palette), the
EN_DIR  EQU $E300               ; directory: per flag, the level's index address (0: none); an index: 64 bucket heads (entry + 1),
EN_ENT  EQU 9                   ; then entries: g (2), W, colour (0xFF any), page, image (2), palette slice << 4, next
        ORG $0000
en_begin:
en_figure:                      ; build's CALL figure: the figure, then slot 7 back if a picture page was there
        call figure
        ld a,(en_on)
        or a
        ret z
        xor a
        ld (en_on),a
        ld a,(en_g7)
        nextreg $57,a
        ret
en_fig:                         ; figure's CALL colours: the colours, then the figure's picture if the sheet has it
        call colours
        ld bc,$243B             ; the game's slot 7 page (put back by en_figure)
        ld a,$57
        out (c),a
        inc b
        in a,(c)
        ld (en_g7),a
        nextreg $57,EN_INDEX_PAGE
        ld a,(en_pl)            ; the first time: the palette slices after slice 0
        or a
        call z,en_palette
        ld a,(cur_flag)
        add a,a
        ld l,a
        ld h,high EN_DIR
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jp z,.none
        ld (en_base),de
        ld hl,(f_g)
        ld a,l
        xor h
        and 63
        ex de,hl
        add hl,a
        ld a,(hl)               ; bucket: entry + 1
.walk:  or a
        jp z,.none
        dec a
        ld e,a
        ld d,EN_ENT
        mul d,e
        ld hl,(en_base)
        add hl,de
        ld de,64
        add hl,de               ; HL = the entry
        ld de,(f_g)
        ld a,(hl)
        cp e
        jr nz,.nx
        inc hl
        ld a,(hl)
        cp d
        jr nz,.nx1
        inc hl
        ld a,(f_w)
        cp (hl)
        jr nz,.nx2
        inc hl
        ld a,(hl)               ; colour: 0xFF any, else the o16 entry's ink and bright
        inc a
        jr z,.hit
        ld a,(ix+0)
        cp 5                    ; K_O16
        jr nz,.hit
        ld a,(ix+6)
        and $47
        cp (hl)
        jr z,.hit
        jr .nx3
.nx:    inc hl
.nx1:   inc hl
.nx2:   inc hl
.nx3:   ld de,5
        add hl,de
        ld a,(hl)               ; next
        jr .walk
.hit:   inc hl
        ld a,(hl)               ; page
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (en_img),de
        ld e,a
        ld a,(hl)
        ld (en_pal),a
        ld a,(f_w)
        add a,a
        add a,a
        ld (en_step),a
        sub 4
        ld (en_skip),a
        add a,5
        ld (en_skipm),a
        ld a,(ix+5)
        and 1
        ld (en_mir),a
        ld a,1
        ld (en_on),a
        ld a,e
        nextreg $57,a
        ret
.none:  ld a,(en_g7)
        nextreg $57,a
        ret
en_op:                          ; pattern's LD (p_step),A: as the original, and this pattern's slice; a painted
        ld (p_step),a           ; figure's conversion (HL) and step (A) are the picture's
        push af
        push hl
        ld a,(f_pn)
        ld hl,en_patpal
        add hl,a
        ld a,(en_on)
        or a
        jr nz,.img
        ld (hl),a
        pop hl
        pop af
        ret
.img:   ld a,(en_pal)
        ld (hl),a
        pop hl
        pop af
        ld hl,convI
        ld a,(en_mir)
        or a
        jr z,.n
        ld hl,convIm
.n:     ld a,(en_step)
        ld (p_step),a
        ret
en_src:                         ; pattern's CALL .src (A = the screen column): a painted figure's picture row
        ld l,a
        ld a,(en_on)
        or a
        ld a,l
        jp z,pattern.src
        ld a,(en_mir)
        or a
        ld a,l
        jr z,.nm
        ld a,(f_w)
        dec a
        sub l
.nm:    add a,a
        add a,a
        ld l,a
        ld a,(p_r0)
        ld d,a
        ld a,(en_step)
        ld e,a
        mul d,e
        ld a,l
        add de,a
        ld hl,(en_img)
        add hl,de
        ret
convI:  ld a,(de)               ; 8 pixels of the picture (4 bytes), DE to the next row
        out ($5b),a
        inc de
        ld a,(de)
        out ($5b),a
        inc de
        ld a,(de)
        out ($5b),a
        inc de
        ld a,(de)
        out ($5b),a
        ld a,(en_skip)
        inc a
        add de,a
        ret
convIm: ld a,3                  ; the same, mirrored: the bytes backwards, each pair swapped
        add de,a
        ld a,(de)
        swapnib
        out ($5b),a
        dec de
        ld a,(de)
        swapnib
        out ($5b),a
        dec de
        ld a,(de)
        swapnib
        out ($5b),a
        dec de
        ld a,(de)
        swapnib
        out ($5b),a
        ld a,(en_skipm)
        dec a
        add de,a
        ret
en_x:                           ; add_sprite's x: the pattern's slice in its high byte (show passes it on)
        ld (hl),e
        inc hl
        push hl
        ld a,(f_pn)
        ld hl,en_patpal
        add hl,a
        ld a,(hl)
        pop hl
        or d
        ld (hl),a
        ret
en_on:    db 0                  ; this figure is painted
en_pl:    db 0                  ; the palette slices are loaded
en_g7:    db 0                  ; the game's slot 7 page
en_mir:   db 0
en_pal:   db 0
en_step:  db 0                  ; picture bytes a row (W x 4)
en_skip:  db 0                  ; to the next row after a column (convI)
en_skipm: db 0                  ; the same from the column's first byte - 1 (convIm)
en_img:   dw 0
en_base:  dw 0
en_patpal: ds 128               ; per pattern: its palette slice << 4
en_end:
        ASSERT en_end <= $0200
        SAVEBIN "t2_enh.bin",en_begin,en_end-en_begin
        ORG $E200                       ; in the index page (mapped in slot 7 when en_fig calls it)
en_palette:                     ; slices 1 to N (N at 0xE000, then each slice's 16 entries, 2 bytes each)
        inc a
        ld (en_pl),a
        nextreg $43,$20         ; sprite palette 0, auto-increment
        nextreg $40,16
        ld hl,$E000
        ld a,(hl)
        inc hl
        add a,a
        add a,a
        add a,a
        add a,a                 ; entries
        ld b,a
.e:     ld a,(hl)
        inc hl
        nextreg $44,a
        ld a,(hl)
        inc hl
        nextreg $44,a
        djnz .e
        nextreg $43,$00
        ret
en_pal_end:
        ASSERT en_pal_end <= EN_DIR
        SAVEBIN "t2_enpal.bin",en_palette,en_pal_end-en_palette

; The page starts as the ROM's own 0x2000-0x3FFF: the game reads ROM bytes in 0x3800-0x3FFF (the font, and two
; table walks in 1.2 and 3.2), so nothing of the hooks may go above 0x37FF. Below are RAM only (zero at start).
tramp   EQU $3200               ; per level (the installer's list): parameters, then the site stubs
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
lv_cmod EQU tramp + 19          ; the level's copier time model (cmod_exx or cmod_stored)
lv_cvar EQU tramp + 21          ; the stored-form copier's source variable (0: the EXX form, HL')
lv_nohalt EQU tramp + 23        ; 1: no HALT in the update loop (worlds 4 and 5): the copier window repays v_x
lv_stubs EQU tramp + 24
tramp_end EQU $3400
scenery EQU $0000               ; S: the scenery's attributes at the snapshot, 16 rows of 32 (columns 2-29 used),
                                ; at 0x0000 of WORK_PAGE (mapped in slot 0 for the snapshot and the copy)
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
p_hc    EQU vars + 39           ; the pattern's text columns (bit 0 first, bit 1 second)
f_raw   EQU vars + 40           ; 12
f_ci    EQU vars + 52           ; 12
v_pace  EQU vars + 64           ; 26
v_x     EQU vars + 90           ; 1/16 lines of hook time since the last HALT
v_info  EQU vars + 92            ; a plot stub's info (its kind first)
v_slips EQU vars + 94           ; interrupts taken at once through the line interrupt (a count, for the checks)
v_skips EQU vars + 95           ; interrupts let pass first (early)
v_carry EQU vars + 96           ; how late the last HALT left this build (and the copier window's overrun)
v_d     EQU vars + 98
v_hole  EQU vars + 100          ; this present is the text printer's: no sprite pixels where the text is
h_c0    EQU vars + 101          ; the text's first byte column
h_c1    EQU vars + 102          ; one past its last
h_map   EQU vars + 103          ; 16: the lines it writes (bit = line 0-127)
p_step  EQU vars + 119           ; the graphic's bytes a row
p_conv  EQU vars + 120          ; 2: the first column's conversion
p_conv1 EQU vars + 122          ; 2: the second's
p_nrow  EQU vars + 124          ; rows of the figure in the pattern
p_line  EQU vars + 125          ; 2: the screen line of the next row
p_left  EQU vars + 127          ; rows to the next cell row
p_cr    EQU vars + 128          ; the cell row
p_ci    EQU vars + 129          ; 2: f_ci + the first column
v_cs    EQU vars + 131          ; 2: 1/16 lines after INT_LINE when the original made this copier call
vars_end EQU vars + 133
svc_stack EQU $37E0             ; top of the hook stack (grows down to vars_end)
regblock EQU $37E0              ; the stub's 20-byte register block (written at boot only)
        ASSERT vars_end + 96 <= svc_stack
        ASSERT regblock + 20 <= $3800

; ---------------------------------------------------------------------------------------------------------------
; Boot set-up (stub_extra, run once by the stub from the stub bank at 0xD000): the main block's handover to the
; installer and the screen's zeros at PL_P_AT (the start keeps the original's bytes in both, so the trainer's POKEs
; of them for the clash fix off change nothing here); the trainer choice from bank 5's TRAINER_BYTE to options;
; sprite palette 0 from the ULA's ink
; colours (index 1 black, 2-8 inks 1-7, 9-15 bright inks 1-7), index 0 transparent, every sprite hidden, the clip
; window on the play area (ULA columns 2-29, lines 0-127), sprites off until the first present.
        ORG $D000
setup:  ld hl,installer
        ld (BLOCK_JP),hl
        ld hl,PL_P_AT
        ld de,PL_P_AT + 1
        ld bc,PL_P_LEN - 1
        ld (hl),0
        ldir
        ld a,(TRAINER_BYTE)      ; the trainer choice (a TRN1 POKE in bank 5) to options, page 21 at 0xE000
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

; ---------------------------------------------------------------------------------------------------------------
; The clash fix off (1.3: the tape start, the owner's three layers of 2026-12-01). Each level's unpack writes all of
; 0x507E-0xFFFF (the printer buffer too), so the fix off's own code lives in RAM bank 1, which the game never pages:
; the .nxc's fix-off start carries it there (turrican_2.tape_start), and its PC is tape_init (bank 1 at 0xC000),
; which keeps the trainer choice (TRAINER_BYTE, a TRN1 POKE) in the handover table, puts pl_p in the screen at
; PL_P_AT, points the main block's handover (BLOCK_JP) at it and enters the original start (0x5DC0) with its
; registers. The trainer's TRN1 POKEs (turrican_2.trainer_pokes) write the same pl_p and BLOCK_JP and TRAINER_BYTE;
; with the clash fix on the set-up undoes the first two.
; Each block's handover then reaches pl_p (screen memory the load and the unpack never write), which pages bank 1
; and runs plain_t from the printer buffer: it puts the gate (plain_t2) there (the printer buffer is dead in play; the
; ROM's interrupt reads only 0x5B66 and 0x5B88-0x5B8A, kept as the level leaves them), swaps the screen bytes pl_p
; took back, pages bank 0, puts the handover target back in both copies (the unpacker's; the main block's own),
; writes the archive POKE (the level's counter DEC A -> NOP; tc_dummy with the trainer off) and points the block's
; stub's CALL 0x0556 (copied to 0x4001 before every load) at the gate, then sets A, F, BC, DE and HL as the unpacker
; leaves them at every handover (0, 0x44, 0, 0x5DDE, 0x481E) and jumps to the block's start. No stack: the
; unpacker's SP (0x4A00) is screen memory.
; The gate maps bank 1's lower page at 0x0000 and enters feed: the block of the flag asked for from the tape banks
; (TAP1), as LD-BYTES leaves an over-long load (the checksum byte stored as data, NC with Z); it notes the block's
; table entry and handover target in bank 1, swaps pl_p into the screen and points the block's own copy of the
; target at it; the prefix copies that with the unpacker.
PL_P_AT EQU $4082               ; pl_p's place: a play area row (line 0 of row 4, columns 2-22), copied over at
PL_P_LEN EQU 21                 ; the level's first update
PL_7FFD EQU $10                 ; the game's 7FFD in every load and handover (bank 0, ROM 1)
b1_tcore EQU $C000              ; bank 1 (at 0xC000 while paged): plain_t's image,
b1_t2   EQU $C060               ; the gate's (plain_t2),
b1_p    EQU $C0A0               ; pl_p's place in the screen swapped with pl_p,
b1_orig EQU $C0C0               ; 2: the block's handover target (the main block's in the start)
b1_ent  EQU $C0C2               ; 2: its table entry (flag 1's in the start)
b1_tab  EQU $C100               ; + 8 x flag: the counter (the main block, or the trainer off: tc_dummy), the stub's
                                ; CALL 0x0556 operand, the
                                ; block's own copy of its target (the main block: BLOCK_JP; a level: tc_jp + 1)

        ORG PL_P_AT
pl_p:   ld bc,$7FFD
        ld a,PL_7FFD | 1
        out (c),a               ; bank 1 at 0xC000
        ld hl,b1_tcore
        ld de,plain_t
        ld bc,PL_TC_LEN
        ldir
        jp plain_t
        ASSERT $ - pl_p == PL_P_LEN
        SAVEBIN "t2_pl_p.bin",pl_p,PL_P_LEN

        ORG $5B14               ; 0x5B14-0x5B65 (the ROM's SWAP below, FLAGS3 above)
plain_t2:                       ; the gate (1.3, the tape start): every block's stub calls it in place of LD-BYTES
        di                      ; as LD-BYTES at 0x0559: an IM 1 interrupt must not find the feeder at 0x0038
        nextreg $50,F_PAGE      ; bank 1's lower page at 0x0000: the feeder
        jp feed
PL_T2_LEN EQU $ - plain_t2
        ASSERT $ <= $5B66
        SAVEBIN "t2_pl_t2.bin",plain_t2,PL_T2_LEN

        ORG $5B8B               ; 0x5B8B-0x5BFF (the ROM's keypad bytes below)
plain_t:                        ; bank 1 paged, interrupts off
        ld hl,b1_t2
        ld de,plain_t2
        ld bc,PL_T2_LEN
        ldir                    ; the gate for this block's stub
        ld hl,b1_p
        ld de,PL_P_AT
        ld b,PL_P_LEN
.sw:    ld c,(hl)               ; the screen as plain_t2 found it, pl_p back in bank 1
        ld a,(de)
        ld (hl),a
        ld a,c
        ld (de),a
        inc hl
        inc de
        djnz .sw
        ld hl,(b1_ent)
        ld de,tc_cnt + 1
        ldi
        ldi
        ld de,tc_stb + 1
        ldi
        ldi
        ld de,tc_rst + 1
        ldi
        ldi
        ld hl,(b1_orig)
        ld (tc_jp + 1),hl
        ld bc,$7FFD
        ld a,PL_7FFD
        out (c),a               ; bank 0
        ld (SCREEN_JP),hl       ; the unpacker's copy of the target, as the original leaves it
tc_rst: ld (0),hl               ; the main block's own copy (a level: tc_jp's operand)
        xor a
tc_cnt: ld (0),a                ; the archive POKE (the main block: tc_dummy)
        ld hl,plain_t2
tc_stb: ld (0),hl               ; the stub's CALL 0x0556 -> CALL plain_t2 (the gate)
        ld bc,0
        ld de,$5DDE
        ld hl,$481E
        xor a                   ; A, F, BC, DE, HL as the unpacker leaves them
tc_jp:  jp 0
tc_dummy: db 0
PL_TC_LEN EQU $ - plain_t
        ASSERT $ <= $5C00
        SAVEBIN "t2_pl_t.bin",plain_t,PL_TC_LEN

; ---------------------------------------------------------------------------------------------------------------
; ST music (1.4, a menu choice, off by default; games/turrican_2.md "Round 9"): the Atari ST score (Chris Huelsbeck,
; ST conversion by Jochen Hippel) on the second AY chip, the game's sound effects left on the first; the ST's
; digidrums as samples on the DACs, timed by the Copper. The streams, the samples and this player are in banks the
; build lists and the game never pages (turrican_2_music). The game runs with interrupts off, so the 50 Hz tick is
; the CTC (channels 0-2 cascaded: 7 kHz, 50 Hz, a frame count): polls in the tile, scroll and attribute passes and
; after the limiter's HALT (level trampolines, turrican_2_music.tramps), in every line reading of the hooks (the copier
; window's wait among them: hlib_line's head), and the main block's own music tick (its CALL 0x82D0) read channel 2;
; when a frame is due the player runs: the due frames' streams, the AY, the Drums. Requests: the installer's list
; writes mu_req (a level's tune); in the main block the player follows the game's own tune (on, off, its fade) and
; mutes the first chip, whose music it replaces. Without it the build is 1.3's.
MU_PAGE  EQU 12                 ; bank 6 low: the player, its state and tables, in slot 0 while it runs
MU_RINGA EQU 13                 ; bank 6 high: the rings of streams 0-3, slot 6 while it runs
MU_RINGB EQU 6                  ; bank 3 low: the rings of streams 4-7, slot 7 while it runs
MU_N     EQU $F0                ; CTC channel 2's reload: it reads MU_N until the next 50 Hz edge
MU_RK    EQU 20                 ; mu_poll's R: the reading less this (a trampoline with three NOPs, or mu_main)
MU_RS    EQU 23                 ; the player's R at its exit: its reading less this (mu_poll's reading then as fast)
MU_GLUE  EQU $339C              ; the glue (100 bytes to tramp_end, after the stubs and the music trampolines)
AY2_SEL  EQU $FE                ; TurboSound: 1, left on, right on, 111, chip 10 (the second AY)
AY1_ON   EQU $FF                ; the first AY, left and right on
AY1_MUTE EQU $9F                ; the first AY, left and right off (the main block: the game's tune, replaced)
MU_T_TITLE EQU 1                ; turrican_2_music.TUNES order (checked by the build)
MU_T_END EQU 14
MU_SLOTS EQU 121                ; drum samples a frame: 121 Copper moves (6,050 Hz at 50 Hz)

        ORG st_end              ; 0x31EB: mu_main (the steady block before it, the stubs after it)
mu_main:                        ; the main block's music tick, its CALL 0x82D0 (interrupts on), comes here
        nextreg $51,HOOK_PAGE   ; its 128K test left the ROM in slot 1
        ld (mu_tsp),sp
        ld sp,svc_stack         ; no hook runs in the game's own code: their stack is free
        call mu_poll
        jp mu_main2
mu_head_end:
        ASSERT mu_head_end <= tramp
        SAVEBIN "t2_mhead.bin",mu_main,mu_head_end-mu_main

        ORG MU_GLUE
mu_main2:
        ld sp,(mu_tsp)
        ei                      ; as the game called its tick (mu_enter turned interrupts off)
        jp $82D0                ; the game's own player, as the original (its chip muted)
mu_poll:                        ; a trampoline or mu_main, on svc_stack: a frame due on the CTC -> the player
        push af
        ld a,$1A
        in a,($3B)              ; CTC channel 2
        cp MU_N
        call nz,mu_enter
mu_poll_ret:
        ld a,r                  ; R as the game would have it after the displaced instruction (MU_RK)
        sub MU_RK
        and $7F
        ld r,a
        pop af
        ret
mu_enter:                       ; interrupts off, slot 0 -> the player (A, F, B, C kept on the stack)
        push af
        push bc
        di
        ld bc,$243B
        ld a,$50
        out (c),a
        inc b
        in a,(c)                ; slot 0 as it is
        nextreg $50,MU_PAGE
        jp mu_entry
mu_exit:                        ; the player's end: A = slot 0's page as it was
        nextreg $50,a
        pop bc
        pop af
        ret
mu_wpoll:                       ; the copier window's wait calls its line reading here: a frame due -> the player
        push af                 ; (the wait's time is the original copier's anyway)
        ld a,$1A
        in a,($3B)
        cp MU_N
        call nz,mu_enter
mu_wpoll_ret:
        pop af
mu_wread: jp 0                  ; operand: the reading the wait called (turrican_2.music_changes)
mu_line:                        ; hlib_line's head: from Steady speed's wait, the same (other readings are the
        pop hl                  ; hooks' own timing: no player there)
        push hl
mu_w2:  ld bc,0                 ; operand: st_wait's return from hlib_line
        or a
        sbc hl,bc
        jr nz,mu_line_ret
        ld a,$1A
        in a,($3B)
        cp MU_N
        call nz,mu_enter
mu_line_ret:
        ld bc,$243B
        jp hlib_line + 3
mu_req:  db 0                   ; the installer's list: bit 7 a new request, bits 0-6 the tune (0: none)
mu_tsp:  dw 0
mu_limt: dw 0                   ; the list: the limiter trampoline's return from mu_poll
mu_lret: dw 0                   ; the list: the update loop's limiter call's return (worlds 1-3; 0: none)
mu_glue_end:
        ASSERT mu_glue_end <= tramp_end
        SAVEBIN "t2_mglue.bin",MU_GLUE,mu_glue_end-MU_GLUE

; The player (MU_PAGE in slot 0). Its tables (written by turrican_2_music.pages): MU_TUNES, a tune each (MU_TSIZE):
; loop segment (0xFF none), next tune (0 none), segments, then each segment's frames (2) and its 8 streams (page,
; address in slot 5); MU_SAMP: per drum sample its page, address (slot 5), length; mu_cbuf: the Copper list (121
; slots: WAIT its line and place, MOVE NR 0x2D its sample; then a HALT); mu_l2s: a line's first slot after it.
MU_TSIZE EQU 55
LZ_MIN   EQU 3
        ORG $0000
mu_entry:
        ld (mu_s0),a
        ld a,r
        ld (mu_rd),a
        ld (mu_sp),sp
        ld sp,mu_stack
        push de
        push hl
        push ix
        ld hl,(mu_sp)           ; the caller: mu_poll (the game's code) or mu_line (a hook)
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (mu_from),hl
        ld bc,$243B
        ld a,$07
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (mu_spd),a
        dec b
        nextreg $07,3
        ld a,$55
        out (c),a
        inc b
        in a,(c)
        ld (mu_s5),a
        dec b
        ld a,$56
        out (c),a
        inc b
        in a,(c)
        ld (mu_s6),a
        dec b
        ld a,$57
        out (c),a
        inc b
        in a,(c)
        ld (mu_s7),a
        nextreg $56,MU_RINGA
        nextreg $57,MU_RINGB
        call mu_tick
        ld a,(mu_s5)
        nextreg $55,a
        ld a,(mu_s6)
        nextreg $56,a
        ld a,(mu_s7)
        nextreg $57,a
        ld a,(mu_spd)
        nextreg $07,a
        pop ix
        pop hl
        pop de
        ld sp,(mu_sp)
        ld a,(mu_rd)
        sub MU_RS
        and $7F
        ld r,a
        ld a,(mu_s0)
        jp mu_exit

mu_tick:
        ld hl,(mu_from)         ; mu_poll's return: then the trampoline's is at the caller's SP + 4
        ld de,mu_poll_ret
        or a
        sbc hl,de
        jr nz,.go
        ld hl,(mu_sp)
        ld de,8
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; HL = the trampoline's return from mu_poll
        ld de,(mu_limt)
        or a
        sbc hl,de
        jr nz,.go
        ld hl,(mu_tsp)          ; the limiter's trampoline: the game's SP holds the limiter's return
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,(mu_lret)
        or a
        sbc hl,de
        ret z                   ; the update loop's HALT: the copier window, next, plays the frame (its time repaid)
.go:    ld bc,$243B
        call hlib_line + 3      ; the line now (the player's own time, for the hooks' total below)
        ld (mu_l0),hl
        ld a,(mu_init)
        or a
        call z,mu_setup
        ld bc,$1A3B
        in a,(c)
        ld e,a
        ld a,MU_N
        sub e                   ; frames due
        cp 9
        jr c,.d
        ld a,8                  ; a long gap (a load): from here at the tune's tempo
.d:     ld (mu_due),a
        ld a,$57                ; channel 2: counter, rising edge, a constant follows, reset
        out (c),a
        ld a,MU_N
        out (c),a
        ld a,(mu_req)
        bit 7,a
        jr z,.q
        and $7F
        ld (mu_req),a
        call mu_start
.q:     ld a,(cur_flag)
        dec a
        ld a,AY1_ON
        jr nz,.lv
        call mu_mainblk
        ld a,AY1_MUTE
.lv:    ld (mu_pan1),a
        ld a,(mu_due)
        or a
        jr z,.w
        ld b,a
.f:     push bc
        call mu_frame
        pop bc
        djnz .f
.w:     call mu_write
        call mu_drums
        ld a,(cur_flag)         ; the game's own code was stopped for the player: its time to the hooks' (v_x)
        dec a
        ret z
        ld hl,(mu_from)
        ld de,mu_poll_ret
        or a
        sbc hl,de
        ret nz                  ; a hook's wait: the window keeps its own time
        ld bc,$243B
        call hlib_line + 3
        ld de,(mu_l0)
        or a
        sbc hl,de               ; lines the player took
        jr nc,.p
        ld de,311
        add hl,de
.p:     add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(v_x)
        add hl,de
        ld a,(mu_due)
        or a
        jr z,.s
        ld b,a
        ld de,MU_POLL16
.c:     add hl,de
        djnz .c
.s:     ld (v_x),hl
        ret
MU_POLL16 EQU 120               ; 1/16 lines a due frame: the polls that found no frame due (JNext pace, Round 9:
                                ; 0, 56, 120, 180 tried; 120 kept every level within 0.7%)

mu_setup:                       ; once: TurboSound and the DACs on, the CTC, the second AY silent, the Copper
        ld bc,$243B
        ld a,$08
        out (c),a
        inc b
        in a,(c)
        and $7F                 ; never bit 7 (it would unlock 7FFD)
        or $0A                  ; TurboSound, DACs
        nextreg $08,a
        ld bc,$183B
        ld a,$07                ; channel 0: timer, prescaler 16, constant follows, reset
        out (c),a
        ld a,250                ; 28 MHz / 16 / 250 = 7 kHz
        out (c),a
        inc b
        ld a,$57                ; channel 1: counter of channel 0, 140: 50 Hz
        out (c),a
        ld a,140
        out (c),a
        inc b
        ld a,$57                ; channel 2: counter of channel 1, the frames
        out (c),a
        ld a,MU_N
        out (c),a
        xor a
        ld (mu_cur),a
        call mu_silent
        nextreg $2D,0           ; DACs A and D at rest (a drum's silence: the YM's level 0)
        xor a
        ld (mu_dact),a
        call mu_cupload         ; the Copper stopped (A = 0): the list at rest
        nextreg $62,$C0         ; then from its start every frame
        ld a,1
        ld (mu_init),a
        ret

mu_mainblk:                     ; the main block: the game's tune on, off, its fade (master volume)
        ld a,($82DA)            ; its player's LD A,n: 0xFF playing, 0 stopped
        or a
        jr z,.off
        ld a,(mu_cur)
        or a
        jr nz,.att
        ld a,($5DD3)            ; 0xFF: the game completed (the end screen follows)
        inc a
        ld a,MU_T_TITLE
        jr nz,.st
        ld a,MU_T_END
.st:    call mu_start
.att:   ld a,($87A7)            ; its LD A,n: the master volume, 15 down to 0 as it fades
        cpl
        and 15
        ld (mu_att),a
        ret
.off:   ld a,(mu_cur)
        or a
        ret z
        xor a
        jp mu_start

mu_start:                       ; A = the tune (0: none)
        ld (mu_cur),a
        xor a
        ld (mu_att),a
        ld a,(mu_dact)
        or a
        jr z,.d
        ld a,2
        ld (mu_dact),a          ; a drum playing: the rest written once
.d:     ld a,(mu_cur)
        or a
        jr z,mu_silent
        dec a
        ld e,a
        ld d,MU_TSIZE
        mul d,e
        ld hl,MU_TUNES
        add hl,de
        ld (mu_tune),hl
        xor a
mu_seg:                         ; A = the segment of the tune at mu_tune: its streams from their start
        ld hl,(mu_tune)
        ld e,a
        ld d,26
        mul d,e
        add hl,de
        inc hl
        inc hl
        inc hl                  ; the segment
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (mu_left),de
        ld ix,mu_st
        ld de,mu_rb
        ld b,8
.s:     ld a,(hl)
        ld (ix+0),a             ; page
        inc hl
        ld a,(hl)
        ld (ix+1),a
        inc hl
        ld a,(hl)
        ld (ix+2),a             ; address
        inc hl
        ld a,(de)
        ld (ix+9),a             ; its ring
        inc de
        xor a
        ld (ix+3),a
        ld (ix+4),a
        ld (ix+7),a
        ld (ix+8),a
        push de
        ld de,10
        add ix,de
        pop de
        djnz .s
        ld hl,0
        ld (mu_per),hl
        ld (mu_per + 2),hl
        ld (mu_per + 4),hl
        ld a,1
        ld (mu_force),a
        ret

mu_silent:                      ; no tune: volumes 0, tone and noise off, the drum stopped
        xor a
        ld (mu_regs + 8),a
        ld (mu_regs + 9),a
        ld (mu_regs + 10),a
        ld (mu_left),a
        ld (mu_left + 1),a
        ld a,$3F
        ld (mu_regs + 7),a
        ld a,$FF
        ld (mu_shape),a
        ld a,(mu_dact)
        or a
        ret z
        ld a,2
        ld (mu_dact),a          ; write the rest once
        ret

mu_frame:                       ; one frame of the tune
        ld hl,(mu_left)
        ld a,h
        or l
        ret z                   ; none playing
        ld ix,mu_st
        ld hl,mu_fb
        ld de,mu_nb             ; bytes a frame per stream
        ld b,8
.s:     ld a,(ix+0)
        nextreg $55,a           ; the stream's page in slot 5 for its bytes
        ld a,(de)
        inc de
        push bc
        push de
        ld b,a
.b:     push hl
        push bc
        call mu_getb
        pop bc
        pop hl
        ld (hl),a
        inc hl
        djnz .b
        ld de,10
        add ix,de
        pop de
        pop bc
        djnz .s
        ld hl,mu_fb             ; the periods: deltas
        ld de,mu_per
        ld b,3
.p:     ld a,(de)
        add a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(de)
        adc a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz .p
        ld hl,mu_per
        ld de,mu_regs
        ld b,3
.q:     ld a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        and 15
        ld (de),a
        inc hl
        inc de
        djnz .q
        ld hl,mu_fb + 6         ; volume, tone off (bit 5), noise off (bit 6) per channel
        ld de,mu_regs + 8
        ld c,0                  ; the mixer
        ld b,1                  ; channel bit
.v:     ld a,(hl)
        and $1F
        ld (de),a
        ld a,(hl)
        bit 5,a
        jr z,.t
        ld a,c
        or b
        ld c,a
.t:     ld a,(hl)
        bit 6,a
        jr z,.n
        ld a,b
        rlca
        rlca
        rlca
        or c
        ld c,a
.n:     inc hl
        inc de
        sla b
        ld a,b
        cp 8
        jr nz,.v
        ld a,c
        ld (mu_regs + 7),a
        ld a,(mu_fb + 9)
        ld (mu_regs + 6),a
        ld a,(mu_fb + 10)
        ld (mu_regs + 11),a
        ld a,(mu_fb + 11)
        ld (mu_regs + 12),a
        ld a,(mu_fb + 12)
        cp $FF
        jr z,.e
        ld (mu_shape),a         ; written (it restarts the envelope)
.e:     ld a,(mu_fb + 13)       ; the drum: 0 none, 0xFF stop, k sample k
        or a
        jr z,.l
        inc a
        jr nz,.go
        ld a,(mu_dact)
        or a
        jr z,.l
        ld a,2
        ld (mu_dact),a
        jr .l
.go:    ld a,(mu_fb + 13)
        call mu_dstart
.l:     ld hl,(mu_left)
        dec hl
        ld (mu_left),hl
        ld a,h
        or l
        ret nz
        ld hl,(mu_tune)         ; the segment's end: loop, the next tune, or none
        ld a,(hl)
        cp $FF
        jp nz,mu_seg
        inc hl
        ld a,(hl)
        jp mu_start

mu_getb:                        ; IX = a stream: its next byte (A), kept in its ring
        ld a,(ix+3)
        or a
        jr nz,.lit
        ld a,(ix+4)
        or a
        jr nz,.cp
        call .src               ; a token
        cp $80
        jr nc,.m
        inc a
        ld (ix+3),a
.lit:   dec (ix+3)
        call .src
        jr .put
.m:     sub $80 - LZ_MIN
        ld (ix+4),a
        call .src
        ld e,a
        call .src
        ld d,a                  ; the distance
        ld l,(ix+7)
        ld h,(ix+8)
        or a
        sbc hl,de
        ld a,h
        and 7
        ld (ix+6),a
        ld (ix+5),l
.cp:    dec (ix+4)
        ld l,(ix+5)
        ld h,(ix+6)
        ld a,h
        add a,(ix+9)
        ld d,a
        ld e,l
        ld a,(de)               ; the ring's byte
        inc hl
        ld e,a
        ld a,h
        and 7
        ld (ix+6),a
        ld (ix+5),l
        ld a,e
.put:   ld c,a
        ld l,(ix+7)
        ld h,(ix+8)
        ld a,h
        add a,(ix+9)
        ld d,a
        ld e,l
        ld a,c
        ld (de),a
        inc hl
        ld a,h
        and 7
        ld (ix+8),a
        ld (ix+7),l
        ld a,c
        ret
.src:   ld l,(ix+1)
        ld h,(ix+2)
        ld a,(hl)
        inc hl
        ld (ix+1),l
        ld (ix+2),h
        ret

mu_write:                       ; the second AY: the registers that changed (all after a start), then the first
        ld hl,mu_regs           ; chip selected again (muted in the main block)
        ld de,mu_out
        ld bc,8
        ldir
        ld b,3                  ; volumes less the fade (an envelope volume: fixed, less the fade)
.a:     ld a,(mu_att)
        ld c,a
        ld a,(hl)
        or a
        jr z,.z
        bit 4,a
        jr z,.k
        ld a,c
        or a
        ld a,(hl)
        jr z,.z
        ld a,15
.k:     sub c
        jr nc,.z
        xor a
.z:     ld (de),a
        inc hl
        inc de
        djnz .a
        ld bc,2
        ldir                    ; R11, R12
        ld bc,$FFFD
        ld a,AY2_SEL
        out (c),a
        ld hl,mu_out
        ld de,mu_shadow
        ld a,(mu_force)
        ld (mu_fl),a
        xor a
        ld (mu_force),a
.r:     ld (mu_reg),a
        ld a,(mu_fl)
        or a
        ld a,(de)
        jr nz,.wr
        cp (hl)
        jr z,.nx
.wr:    ld a,(mu_reg)
        out (c),a
        ld a,(hl)
        ld (de),a
        ld b,$BF
        out (c),a
        ld b,$FF
.nx:    inc hl
        inc de
        ld a,(mu_reg)
        inc a
        cp 13
        jr nz,.r
        ld a,(mu_shape)
        cp $FF
        jr z,.p
        ld e,a
        ld a,13
        out (c),a
        ld b,$BF
        out (c),e
        ld b,$FF
        ld a,$FF
        ld (mu_shape),a
.p:     ld a,(mu_pan1)
        out (c),a
        ret

; Drums: on DACs A and D (left, right), a sample's 121 slots a frame in the Copper's list (a WAIT and a MOVE to
; NR 0x2D each), from the slot the beam is at now (mu_l2s), each tick;
; the slots it has passed this frame hold the next frame's. A tick passes ((now - then) mod 121) slots and the due
; frames' whole ones (the video frame and the CTC's 50 Hz differ by a few percent: the nearer count).
mu_dstart:                      ; A = sample (1..): from its first byte at the slot the beam is at
        dec a
        ld e,a
        ld d,5
        mul d,e
        ld hl,MU_SAMP
        add hl,de
        ld de,mu_dsmp
        ld bc,5
        ldir                    ; page, address, length
        ld hl,0
        ld (mu_di),hl
        ld a,1
        ld (mu_dact),a
        ld (mu_dnew),a
        ret

mu_drums:
        ld a,(mu_dact)
        or a
        ret z
        ld bc,$243B
        call hlib_line + 3      ; HL = the line (past hlib_line's head: no poll)
        ld de,mu_l2s
        add hl,de
        ld a,(hl)               ; the first slot not yet run
        ld (mu_pnow),a
        ld a,(mu_dnew)
        or a
        jr nz,.st
        ld a,(mu_due)
        or a
        jr z,.st                ; no frame passed
        ld b,a
        ld a,(mu_pnow)          ; slots passed: (now - then) mod 121, then whole frames, the nearer count
        ld hl,mu_pprev
        sub (hl)
        jr nc,.m
        add a,MU_SLOTS
.m:     ld e,a
        ld d,0
        cp 60
        jr nc,.w
        ld hl,MU_SLOTS
        add hl,de
        ex de,hl
.w:     dec b
        jr z,.o
.wf:    ld hl,MU_SLOTS
        add hl,de
        ex de,hl
        djnz .wf
.o:     ld hl,(mu_di)
        add hl,de
        ld (mu_di),hl
.st:    xor a
        ld (mu_dnew),a
        ld a,(mu_pnow)
        ld (mu_pprev),a
        ld a,(mu_dact)
        cp 2
        jr z,.rest
        ld a,(mu_dsmp)
        nextreg $55,a
        ld hl,(mu_dlen)
        ld de,(mu_di)
        or a
        sbc hl,de               ; samples left
        jr c,.rest
        jr z,.rest
        ld b,h
        ld c,l                  ; BC = samples left
        ld hl,(mu_daddr)
        add hl,de               ; HL = its next byte
        jr .fill
.rest:  ld a,2                  ; at rest: written once
        ld (mu_dact),a
        ld bc,0
.fill:  push hl
        ld a,(mu_pnow)
        ld e,a
        ld d,4
        mul d,e
        ld hl,mu_cbuf + 3
        add hl,de
        ex de,hl                ; DE = the slot's value
        pop hl
        ld a,MU_SLOTS
        ld (mu_dn),a
.f:     ld a,b
        or c
        ld a,0
        jr z,.v
        ld a,(hl)
        inc hl
        dec bc
.v:     ld (de),a               ; NR 0x2D: DACs A (left) and D (right)
        inc de
        inc de
        inc de
        inc de
        ld a,(mu_pnow)
        inc a
        cp MU_SLOTS
        jr nz,.n
        xor a
        ld de,mu_cbuf + 3
.n:     ld (mu_pnow),a
        ld a,(mu_dn)
        dec a
        ld (mu_dn),a
        jr nz,.f
        ld a,(mu_dact)
        cp 2
        ld a,$C0
        jr nz,mu_cupload
        xor a
        ld (mu_dact),a
        ld a,$C0
mu_cupload:                     ; A = the Copper's mode ($C0 running: kept, no restart): the list from index 0
        nextreg $61,0
        nextreg $62,a
        ld bc,$243B
        ld a,$60
        out (c),a
        inc b
        ld hl,mu_cbuf
        ld de,MU_SLOTS          ; 4 bytes a slot, then the HALT
.u:     outinb
        outinb
        outinb
        outinb
        dec de
        ld a,d
        or e
        jr nz,.u
        outinb
        outinb
        ret

mu_nb:   db 2, 2, 2, 1, 1, 1, 4, 1      ; a frame's bytes per stream (turrican_2_music.STREAM_BYTES)
mu_rb:   db $C0, $C8, $D0, $D8, $E0, $E8, $F0, $F8   ; the rings' pages (slots 6 and 7)
mu_vars:
mu_init:  db 0
mu_s0:    db 0
mu_rd:    db 0
mu_sp:    dw 0
mu_from:  dw 0
mu_spd:   db 0
mu_s5:    db 0
mu_s6:    db 0
mu_s7:    db 0
mu_due:   db 0
mu_pan1:  db AY1_ON
mu_cur:   db 0
mu_att:   db 0
mu_tune:  dw 0
mu_left:  dw 0
mu_per:   ds 6
mu_force: db 0
mu_fl:    db 0
mu_reg:   db 0
mu_shape: db $FF
mu_regs:  ds 14
mu_out:   ds 13
mu_shadow: ds 13
mu_fb:    ds 14
mu_st:    ds 80             ; 8 streams: page, address (2), literals, match left, match source (2), position (2), ring
mu_dact:  db 0              ; 0 at rest, 1 a sample, 2 the rest to write once
mu_dnew:  db 0
mu_dsmp:  db 0              ; page
mu_daddr: dw 0
mu_dlen:  dw 0
mu_di:    dw 0              ; the sample's byte at the slot the beam was at
mu_pnow:  db 0
mu_pprev: db 0
mu_dn:    db 0
mu_dptr:  dw 0
mu_l0:    dw 0
mu_vars_end:
        ds 64
mu_stack:
mu_code_end:
        ASSERT mu_code_end <= MU_TABLES
MU_TABLES EQU $1000             ; the build's tables from here: MU_TUNES, MU_SAMP, mu_cbuf, mu_l2s
MU_TUNES EQU MU_TABLES
MU_SAMP  EQU MU_TUNES + 16 * MU_TSIZE
mu_cbuf  EQU MU_SAMP + 5 * 32
mu_l2s   EQU mu_cbuf + 4 * MU_SLOTS + 2
MU_END   EQU mu_l2s + 320
        ASSERT MU_END <= $2000
        SAVEBIN "t2_music.bin",mu_entry,mu_code_end-mu_entry

; The fix off's tape delivery (1.3, the owner's three layers, 2026-12-01): no tape. The gate (plain_t2) maps bank 1's
; lower page (F_PAGE) at 0x0000-0x1FFF and jumps here; the block's 8K pages from the tape banks (TAP1, the blocks'
; pages of the fix on) are mapped at 0x2000-0x3FFF in turn. The feeder writes nothing below 0x4000 (bank 1's state
; through slot 6) and uses the game's stack no deeper than LD-BYTES does. It returns as the ROM's LD-BYTES leaves
; an over-long load (SkoolKit's LoadTracer, every block; games/turrican_2.md "Tape start"): the block's data and
; checksum byte at IX, IX past them, DE less their count, A 0, F 0x50 (Z, NC), B 0, C 0x7E, HL 0x0001, AF' 0x7E6D,
; the border from BORDCR, interrupts on (the ROM's own EI), and the stack below SP as the ROM leaves it (05E6, 05CD, AF).
F_PAGE  EQU 2                   ; bank 1's lower page (0xC000-0xDFFF while 7FFD pages bank 1)
f_tab   EQU $C180               ; 3 x flag: the block's first 8K page, its length (data and checksum)
b1_dums EQU $C1C0               ; 2 x (flag - 1): tc_dummy (the trainer off)
b1_cnts EQU $C1E0               ; 2 x (flag - 1): the counters (the trainer on; the main block: tc_dummy)
b1_plp  EQU $C200               ; pl_p's image (tape_init puts it in the screen)
        ASSERT b1_tab + 8 * 13 <= f_tab
        ASSERT b1_cnts == b1_dums + $20
        ORG $C240
feed_at:
        DISP feed_at - $C000
feed:   push de                 ; [SP-4]: DE as asked (the stub's 0xBFFF)
        ld l,a                  ; A = the flag asked for
        ld h,0
        ld c,l
        ld b,h
        add hl,hl
        add hl,bc
        ld bc,f_tab - $C000
        add hl,bc               ; HL = its entry (through slot 0)
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; A = its first page, BC = its length
        push bc                 ; [SP-6]: the length
        push ix
        pop de                  ; DE = the destination
.page:  nextreg $51,a
        ld hl,$2000
        inc a
        ex af,af'               ; the next page
        ld a,b
        cp $20
        jr c,.last
        push bc                 ; [SP-8]
        ld bc,$2000
        ldir
        pop bc
        ld a,b
        sub $20
        ld b,a
        ex af,af'
        jr .page
.last:  ld a,b
        or c
        jr z,.copied
        ldir
.copied:
        nextreg $51,$ff
        push de
        pop ix                  ; IX past the checksum byte
        nextreg $56,F_PAGE      ; bank 1 at 0xC000-0xDFFF (the block is in place): plain_t2's old work
        ld a,($4000)            ; the block's flag
        rlca
        rlca
        rlca
        ld l,a
        ld h,b1_tab >> 8
        ld (b1_ent),hl
        ld hl,(BLOCK_JP)
        ld (b1_orig),hl
        ld hl,b1_p
        ld de,PL_P_AT
        ld b,PL_P_LEN
.sw:    ld c,(hl)               ; pl_p into the screen, the screen's bytes into bank 1
        ld a,(de)
        ld (hl),a
        ld a,c
        ld (de),a
        inc hl
        inc de
        djnz .sw
        ld hl,PL_P_AT
        ld (BLOCK_JP),hl        ; the handover to pl_p, through the prefix's copy
        nextreg $56,0           ; bank 0 back (PL_7FFD)
        ld a,(BORDCR)           ; SA/LD-RET: the border from BORDCR
        and $38
        rrca
        rrca
        rrca
        out ($fe),a
        pop bc                  ; the length
        pop hl                  ; DE as asked
        or a
        sbc hl,bc
        ex de,hl                ; DE = DE - the length
        ld hl,$7E6D
        push hl
        pop af
        ex af,af'               ; AF' 0x7E6D
        ld hl,$0050
        push hl                 ; [SP-4]: AF as SA/LD-RET pushes it
        ld hl,$05CD
        push hl                 ; [SP-6]: LD-8-BITS's return
        ld hl,$05E6
        push hl                 ; [SP-8]: LD-EDGE-2's
        pop hl
        pop hl
        ld bc,$007E
        ld hl,$0001
        scf
        jp f_exit               ; then the ROM's own exit: EI, JR C, POP AF, RET (0x054F)
feed_end:
        ENT
        ASSERT feed_end <= $054B
        SAVEBIN "t2_feed.bin",feed_at,feed_end+$C000-feed_at
        ORG $C54B
        DISP $054B
f_exit: nextreg $50,$ff         ; the next fetch is the ROM's EI at 0x054F (SA/LD-RET's end): an interrupt finds the
        ASSERT $ == $054F       ; ROM at 0x0038, as after a real load
        ENT
        SAVEBIN "t2_fexit.bin",$C54B,4

; The tape start's PC (7FFD $11: bank 1 at 0xC000). The trainer choice (TRAINER_BYTE, the start's zero or the TRN1
; POKE's 1) picks the counters (b1_cnts) or tc_dummy (b1_dums) for the handover table, the same instructions either
; way (R); TRAINER_BYTE back to the start's zero; pl_p into the screen and the main block's handover at it (as the
; TRN1 POKEs do). Then the start state exactly: tape_start() fills the registers' operands from the start's header
; and lowers its R by INIT_FETCHES; the ROM's OUT (C),A / RET, POP BC / RET and POP AF / RET put bank 0 back and
; enter 0x5DC0.
        ORG $C600
tape_init:
        ld a,(TRAINER_BYTE)
        and 1
        rrca
        rrca
        rrca                    ; 0x20 with the trainer, else 0
        add a,b1_dums & $FF
        ld l,a
        ld h,b1_dums >> 8
        ld de,b1_tab + 8
        ld b,12
.tab:   ld a,(hl)               ; the entry's counter
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        ld (de),a
        inc hl
        ld a,e
        add a,7
        ld e,a
        djnz .tab
        xor a
        ld (TRAINER_BYTE),a
        ld hl,b1_plp
        ld de,PL_P_AT
        ld bc,PL_P_LEN
        ldir
        ld hl,PL_P_AT
        ld (BLOCK_JP),hl
        ld hl,$5DC0
        push hl
init_af: ld hl,0
        push hl
        ld hl,$0554
        push hl
init_bc: ld hl,0
        push hl
        ld hl,$0cf6
        push hl
init_hl: ld hl,0
init_de: ld de,0
        ld bc,$7ffd
        ld a,PL_7FFD
        jp $1e7d
init_end:
        ASSERT init_end <= $C700
        SAVEBIN "t2_init.bin",tape_init,init_end-tape_init

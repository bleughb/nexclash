; Navy SEALs (Ocean, 1989, 128K) - engine 'navy_seals' hooks (nexclash/navy_seals.py; games/navy_seals.md).
; Profile hooks section: "sites": "navy_seals" - every game address comes from docs/sites/navy_seals.json (SITE_*).
;
; The game draws every figure with one drawer (plotter.entry): a list of 23 six-byte entries (flags, rows, graphic,
; screen address), depth-sorted by the game, walked with SP; each active entry is drawn masked (AND/OR), mirrored
; through the game's bit-reverse table, or copied unmasked, 1-3 bytes wide, two lines a loop; 1-byte masked figures
; (bullets) also leave a two-line shadow 20 lines lower. Interrupts are off in the whole drawer.
; The hooks run the game's own drawing code on each active entry with slot 2 (the screen) mapped to a scratch page,
; so the screen keeps the scenery and the registers and self-modified bytes end as the original's: over page ZP
; (pixels 0x00: the ink) and page FP (pixels 0xFF: ink and transparent), which give the entry's 4-bit sprites (ink:
; its type's colour, mask holes: black, the rest transparent; the scratch bytes put back as they are read), or, when
; every sprite of the entry is in the pattern cache, once over page JK (its bytes never read). Sprites in list order
; (the game's depth), committed in one burst at the drawer's end. Pattern cache: 128 4-bit slots, key graphic
; address, flags, bank, rows and sprite number; a slot shown now or used in this call is never taken. The player's
; work buffer is keyed by the frame it was built from (local.player.build: the frame's graphic pointer and bank, the
; direction, x & 7, kept by h_bld); a buffer copied from itself and entries whose lines do not fall in 16-line bands are
; converted every time, with no key.
; R is kept as the original's (the game reads R): every hook reads R on entry and sets it on exit to the original's
; value at that point. Pace: the whole drawer runs at 28 MHz in one pace window; its target is the original's time
; from the list (per variant, a fixed part and a part per row; tgt_add), so the game keeps the original's pace.
; The door-frame mode (local.mode non-zero: frame pillars drawn over the figures) draws as the original, sprites off.
; The still pictures and the map room switch the sprites off.
;
; Memory: alt ROM images 0 and 1 at ROM_ORG: entry and exit stubs only. Page HP (8K) at slot 0 while a hook runs:
; tables, code, variables, stack, the cache's keys. Pages ZP, FP, JK at slot 2 during a pass; ZP at slot 2 and FP
; at slot 3 while an entry's patterns are made. The game's own code runs with slots 0 and 3 as the game has them.

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; hook page (slot 0)
JK      EQU 27                  ; scratch page, bytes never read (slot 2)
ZP      EQU 28                  ; scratch page, pixels 0x00 (slot 2)
FP      EQU 29                  ; scratch page, pixels 0xFF (slot 2, or slot 3 while patterns are made)
GP2     EQU 10                  ; the game's slot 2 page (bank 5 lower half: the screen)
GP3     EQU 11                  ; the game's slot 3 page (bank 5 upper half)
ROM_ORG EQU 0x386E              ; not-address: the 48K ROM's free 0xFF bytes, the stubs' place in the alt ROM
SPR_ON  EQU 0x01                ; NR 0x15: sprites visible, SLU
SPR_OFF EQU 0x00
CLIP_X1 EQU 16                  ; the play area: columns 2-29 (0, 1, 30, 31 are black on black over the play rows)
CLIP_X2 EQU 239
CLIP_Y1 EQU 0
CLIP_Y2 EQU 191
MAXR    EQU 64                  ; most rows (2 lines each) a sprite entry may have
NSPR    EQU 63                  ; sprites a call: two calls' slots (shown + new) always leave a free one of 128
NBAND   EQU 24
TGT_SKIP EQU 34                 ; an entry not drawn: 61 T, 1/128 lines (in TGT_CALL for all 23; drawn ones less it)
TGT_CALL EQU (27+20-OUTSIDE)*128/228+23*TGT_SKIP ; the original's LD HL / LD DE / LD B and LD SP / RET, 1/128 lines
NWIN    EQU 8                   ; cache slots probed for a key
NSLOT   EQU 128                 ; 4-bit pattern slots
OUTSIDE EQU 150                 ; T at 3.5 MHz the hooks spend outside the pace window each call
BLD128  EQU BLD_T*128/228       ; h_bld's time (at the game's 3.5 MHz, 1/128 lines): off the next drawer call's target
BLD_T   EQU 577                 ; T of s_bld + h_bld + s_bret less the original's LD (nn),SP, measured in the replay
PST     EQU SITE_LOCAL_PLAYER_STATE
PAL_PLAYER EQU 0x10             ; palette offset << 4 per figure type
PAL_BULLET EQU 0x20
PAL_OTHER  EQU 0x30
PAL_SHADOW EQU 0x40
; the original's on-screen colours (owner 2026-12-19 "Original colours"): each type's most common ink under its pixels
; in the recording (games/navy_seals.md, design answer 4), as the Next's standard ULA colours (RRRGGGBB)
COL_PLAYER EQU 0x16             ; cyan
COL_BULLET EQU 0x1F             ; bright cyan (the one-byte figures: bullets)
COL_OTHER  EQU 0x16             ; cyan
COL_SHADOW EQU 0x16             ; cyan (the bullets' two-line shadow)
SETUP_ORG  EQU 0xD000           ; not-address: the stub bank's setup place (the converter's STUB_ORG + 0x1000)
STACK_TOP  EQU 0x7FFE           ; not-address: the game's stack top, LD SP,0x7FFE at plotter.exit

; page HP, at 0x0000 while a hook runs
SPREAD  EQU 0x0000              ; 8 tables of 256 (k = 0-3): at 2k, bits 7-2k, 6-2k of the ink byte -> nibbles 1/0;
                                ; at 2k+1, the same bits of the byte over 0xFF clear (mask holes) -> nibbles 2/0
                                ; (mask holes black as the original shows them, owner 2026-12-19 "do A for navy seals")
LADDR   EQU 0x14FC              ; the entry's line addresses (130 at most; stepped 16-bit, so no page alignment)
BANDS   EQU 0x1600              ; NBAND x 5: first line, lines, x, y, width
VARS    EQU 0x1700
STK     EQU 0x1900
ATTR    EQU 0x1900              ; NSPR x 5 attribute bytes
CK0     EQU 0x1C00              ; cache keys per slot: +0 graphic low, +0x80 graphic high, +0x100 flags | bank << 3,
CK3     EQU 0x1D80              ; +0x180 rows, +0x200 sprite number + 1 (0: no key), +0x280 call stamp XOR 0x80
ESPR    EQU 0x1F00              ; the entry's sprites: pattern slot
ESPK    EQU 0x1F40              ; the entry's sprites: 1 = store the key after the conversion

v_sp    EQU VARS+0              ; game SP at the hook
v_rs    EQU VARS+2              ; R at the site
v_rv    EQU VARS+3              ; R to load on the way out
v_mode  EQU VARS+4
v_spd   EQU VARS+5              ; incoming speed (HLIB_SPEED_IN_ABC latch)
v_pass  EQU VARS+6              ; 0, 1, 2: the passes; 3: once, as the original
v_ent   EQU VARS+7              ; the entry (2)
v_tgt   EQU VARS+9              ; rerun target: 0 draw.body, 1 draw.skip
v_rtg   EQU VARS+10             ; R the original has at that target
v_t128   EQU VARS+11             ; the original's time of this call so far, 1/128 lines (2)
v_cur   EQU VARS+13             ; call stamp
v_mut   EQU VARS+14             ; the entry: no key (work buffer, lines not in 16-line bands)
v_nspr  EQU VARS+15
v_pnum  EQU VARS+16
v_pslot EQU VARS+17
v_w     EQU VARS+18
v_nb    EQU VARS+19
v_nh    EQU VARS+20
v_nband EQU VARS+21
v_pal   EQU VARS+22
v_fill  EQU VARS+23
v_k1    EQU VARS+24
v_k0    EQU VARS+25
v_cw    EQU VARS+26
v_need  EQU VARS+27
v_force EQU VARS+28
v_lx    EQU VARS+29
v_ly    EQU VARS+30
v_a3    EQU VARS+31
v_a4    EQU VARS+32
v_miss  EQU VARS+33             ; the entry has a sprite not in the cache: two passes and its patterns made
v_key   EQU VARS+70             ; graphic (2), flags | bank << 3, rows
v_h0    EQU VARS+74             ; the key's first probe slot
v_j     EQU VARS+75             ; sprite number in the entry
v_best  EQU VARS+76             ; the probe's oldest slot
v_age   EQU VARS+77             ; its age
v_scr   EQU VARS+78             ; the entry's screen address (2)
v_spc   EQU VARS+80             ; SP while a conversion loop walks LADDR (2)
v_hy    EQU VARS+82             ; the shadow's first line (y)
v_pp    EQU VARS+83             ; the player's frame at the last build: graphic pointer (2)
v_pd    EQU VARS+85             ; its direction
v_px    EQU VARS+86             ; its x
v_pb    EQU VARS+87             ; the page at 0xC000 then
v_bt    EQU VARS+88             ; non-zero: a build since the last drawer call (its time comes off the drawer's target)
v_kx    EQU VARS+89             ; the key's extra: 0, or for the player 0x80 | (x & 7) << 4 | direction << 3
v_bpal  EQU VARS+90             ; the band's palette offset (a bullet's shadow band: PAL_SHADOW)
v_pm    EQU VARS+92             ; 1: the keyed player as its 16-pixel frame: one sprite column, placed at x & 7
v_ps    EQU VARS+93             ; then the buffer's shift (x & 7 at the build)
v_bx    EQU VARS+94             ; the fast bands' x (pixels)
v_bw    EQU VARS+95             ; the fast bands' width (bytes)
v_f0    EQU VARS+96             ; cv3: the keyed player's three bytes over 0xFF
v_f1    EQU VARS+97
v_f2    EQU VARS+98
v_i0    EQU VARS+99             ; cv3: its two ink bytes once shifted
v_i1    EQU VARS+100
v_n     EQU VARS+91             ; M1s of the entries stepped in h_next's run (mod 256; R is 7 bits, so the sum may wrap)
HLIB_V_DB   EQU VARS+34
HLIB_DB_HALF EQU 32
HLIB_DB_SPR0 EQU 0
HLIB_V_PACE EQU VARS+40
HLIB_PACE_NL EQU 311
        DEFINE HLIB_PACE_LEAN

        INCLUDE "lib/hlib_speed.asm"

; ---- alt ROM stubs ------------------------------------------------------------------------------------------------
        ORG ROM_ORG
s_draw: nextreg 0x50,HP                         ; plotter.entry: JP s_draw
        jp h_draw
s_next: nextreg 0x50,HP                         ; local.draw.next: JP s_next
        jp h_next
s_done: nextreg 0x50,HP                         ; local.draw.done: JP s_done
        jp h_done
s_exit: nextreg 0x50,HP                         ; plotter.exit: JP s_exit
        jp h_exit
s_42d:  nextreg 0x50,0xFF
        jp SITE_PLOTTER_ENTRY+3
s_cb:   nextreg 0x50,0xFF                       ; as the game's LD SP,HL / POP AF / JP C,draw.skip
        jp c,SITE_LOCAL_DRAW_SKIP
        jp SITE_LOCAL_DRAW_BODY
s_437:  nextreg 0x50,0xFF
        jp SITE_LOCAL_DRAW_BODY
s_505:  nextreg 0x50,0xFF
        jp SITE_LOCAL_DRAW_SKIP
s_508:  nextreg 0x50,0xFF                       ; as the game's EXX / JR draw.step
        exx
        jp SITE_LOCAL_DRAW_STEP
s_ret:  nextreg 0x50,0xFF                       ; as the game's LD SP,0x7FFE / RET
        ld sp,STACK_TOP
        ret
s_bld:  nextreg 0x50,HP                         ; local.player.build: JP s_bld
        jp h_bld
s_bret: nextreg 0x50,0xFF                       ; as the game's LD (nn),SP (its own operand: the LD SP,0 at +0x1D)
        ld (SITE_LOCAL_PLAYER_BUILD+0x1E),sp
        jp SITE_LOCAL_PLAYER_BUILD+4

; local.still.entry (PUSH HL / PUSH DE / PUSH BC): sprites off. R: read = site + 5, 8 M1s after LD R,A, the
; original's 3 -> load read - 10. The two pushes land where the game's own three pushes then write.
s_still:
        push af
        push bc
        ld a,r
        ld b,a
        add a,(-10)&0xFF
        xor b
        and 0x7F
        xor b
neg_rst:
        ld r,a
        pop bc
        pop af
neg_still:
        nextreg 0x15,SPR_OFF
        push hl
        push de
        push bc
        jp SITE_LOCAL_STILL_ENTRY+3

; irq.vector (the IM 2 vector word): every interrupt comes here first. Sprites off when it came from
; local.wipe.entry's HALTs (return address +15 or +16, a HALT at +14: bank 0 is paged), so the box wipe never shows
; sprites whichever of its four callers (two in bank 0, not hook places) started it; the drawer's next call switches
; them on again. AF and HL are pushed and popped: 4 bytes below the interrupt's own return address, free stack
; (the play routine 0x6CF7 pushes over them at every interrupt; AF' is the game's and not touched). Every path is 13
; M1s from the first test to the tail (the NOP run pads the early outs), so one R fix serves all: 23 M1s after
; LD R,A to irq.handler, which the original reaches with no M1 of its own -> load read - 26.
s_vec:  push af
        ld a,r
        rlca
neg_ia: add a,(-52)&0xFF
        rrca
        ld r,a
        push hl
        ld hl,4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        cp (SITE_LOCAL_WIPE_ENTRY+15)>>8
        jr nz,irq_a
        ld a,l
        sub (SITE_LOCAL_WIPE_ENTRY+15)&0xFF
        cp 2
        jr nc,irq_b
        ld a,(SITE_LOCAL_WIPE_ENTRY+14)
        cp 0x76
        jr nz,irq_c
neg_irq:
        nextreg 0x15,SPR_OFF
        jr irq_t
irq_a:  nop
        nop
        nop
        nop
irq_b:  nop
        nop
        nop
irq_c:  nop
        nop
        nop
irq_t:  pop hl
        pop af
        jp SITE_IRQ_HANDLER

; local.maproom.entry (LD HL,0x4008 / LD BC,0x1070, then XOR A): sprites off. A, F, B, C free (set next).
; R: read = site + 3, 5 M1s after LD R,A, the original's 2 -> load read - 6.
s_map:  ld a,r
        ld b,a
        add a,(-6)&0xFF
        xor b
        and 0x7F
        xor b
        ld r,a
neg_map:
        nextreg 0x15,SPR_OFF
        ld hl,HW_SCREEN+8
        ld bc,0x1070                            ; not-address: 16 rows, 112 bytes (the game's operands)
        jp SITE_LOCAL_MAPROOM_ENTRY+6
rom_end:

; ---- page HP: tables -----------------------------------------------------------------------------------------------
        ORG SPREAD
k = 0
        DUP 4
n = 0
        DUP 256
        db ((n >> (7 - 2 * k)) & 1) << 4 | ((n >> (6 - 2 * k)) & 1)
n = n + 1
        EDUP
n = 0
        DUP 256
        db (((n >> (7 - 2 * k)) & 1) ^ 1) << 5 | (((n >> (6 - 2 * k)) & 1) ^ 1) << 1
n = n + 1
        EDUP
k = k + 1
        EDUP

; ---- page HP: code -------------------------------------------------------------------------------------------------
        MACRO HIN                               ; site JP 1 + stub 3 + these 6 M1s before the read: R site = read - 10
        ld (v_sp),sp
        ld sp,STK
        push af
        ld a,r
        call rsite
        ENDM

; rsite: A = R read in HIN -> v_rs = R at the site (bit 7 kept). A, F lost.
rsite:  push bc
        ld b,a
        sub 10
        xor b
        and 0x7F
        xor b
        ld (v_rs),a
        pop bc
        ret

; radd: A = R, C = M1s -> A = R + C in bits 6:0, bit 7 kept. F lost.
radd:   push bc
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
        pop bc
        ret

; EMIT4 x, y: x = the byte over 0x00 (ink), y = the byte over 0xFF -> 4 pattern bytes (ink 1, mask hole 2). A, H, L lost.
        MACRO EMIT4 xr, yr
        ld h,high SPREAD
        ld l,xr
        ld a,(hl)
        inc h
        ld l,yr
        or (hl)
        out (0x5B),a
        inc h
        ld l,xr
        ld a,(hl)
        inc h
        ld l,yr
        or (hl)
        out (0x5B),a
        inc h
        ld l,xr
        ld a,(hl)
        inc h
        ld l,yr
        or (hl)
        out (0x5B),a
        inc h
        ld l,xr
        ld a,(hl)
        inc h
        ld l,yr
        or (hl)
        out (0x5B),a
        ENDM

; ---- plotter.entry: LD HL,list displaced (A, F, HL, DE, B dead; C kept) --------------------------------------------
h_draw: HIN
        push bc
        HLIB_SPEED_IN_ABC v_spd                 ; the whole drawer at 28 MHz, in one pace window
        call hlib_pace_open
        ld hl,(TGT)                             ; the original's fixed part
        ld a,(v_bt)
        or a
        jr z,.nb
        xor a
        ld (v_bt),a
        ld de,-BLD128                           ; less the build hook's time since the last call
        add hl,de
.nb:    ld (v_t128),hl
        ld a,(SITE_LOCAL_MODE)
        ld (v_mode),a
        or a
        jr z,dr_spr
neg_mode:
        nextreg 0x15,SPR_OFF
        jr dr_out
dr_spr: xor a
        ld (v_nspr),a
        ld hl,v_cur
        inc (hl)
        ld a,(hl)
        and 0x3F
        call z,c_age
dr_out: ld a,(v_rs)
        ld c,(1-7)&0xFF                         ; the original's LD HL: 1 M1; 7 M1s after LD R,A
        call radd
        ld (v_rv),a
        pop bc
        pop af
        ld a,(v_rv)
        ld r,a
        ld hl,SITE_LOCAL_DRAW_LIST
        ld sp,(v_sp)
        jp s_42d

; c_age: every 64 calls, a stamp older than 128 calls is brought to 128 (ages never wrap to "shown"). A, F, B-E, HL lost.
c_age:  ld a,(v_cur)
        ld c,a
        ld hl,CK0+0x280
        ld b,NSLOT
.l:     ld a,(hl)
        xor 0x80
        ld d,a
        ld a,c
        sub d
        and 0x80
        jr z,.n
        ld (hl),c                               ; stamp = cur - 128, stored XOR 0x80
.n:     inc l
        djnz .l
        ret

; ---- local.draw.next: LD SP,HL / POP AF / JP C,skip displaced. Main set: HL entry, B count, DE 6 ---------------------
h_next: HIN
        ld a,(hl)
        and 0x81
        cp 0x01
        jr nz,nx_drawn
; carry, not minus: not drawn (its time is in TGT_CALL). The entries not drawn after it are stepped here, as the game
; steps them (LD SP,HL / POP AF / JP C,draw.skip / JP M / ADD HL,DE / DEC B / JP NZ,next: 7 M1s each, no write), so
; a run of them costs one return; the last of the run (or the list's last entry) goes back to the game's draw.skip.
        xor a
        ld (v_n),a                              ; M1s of the entries stepped, added to R once
nx_ff:  ld a,b
        cp 2
        jr c,nx_sk                              ; the list's last entry: the game steps it to plotter.exit
        push hl
        add hl,de                               ; the next entry (DE = 6, the game's)
        ld a,(hl)
        and 0x81
        cp 0x01
        jr nz,nx_ffd                            ; drawn: the game steps to it
        inc sp
        inc sp                                  ; the old entry dropped
        dec b
        ld a,(v_n)
neg_ff: add a,7                                 ; the original's 7 M1s an entry not drawn
        ld (v_n),a
        jr nx_ff
nx_ffd: pop hl
nx_sk:  push bc
        ld a,(v_n)
        add a,(3-6)&0xFF                        ; the original's 3 M1s; 6 M1s after LD R,A to draw.skip
        ld c,a
        ld a,(v_rs)
        call radd
        pop bc
        ld (v_rv),a
        pop af
        ld a,(v_rv)
        ld r,a
        ld sp,hl
        pop af
        jp s_cb
nx_drawn:
        push bc
        push de
        push hl
        push ix
        push iy
        ld (v_ent),hl
        call hlib_pace_tick                     ; once a drawn entry: readings well under a frame apart
        call tgt_add
        ld a,3
        ld (v_pass),a
        ld a,(v_mode)
        or a
        jr nz,nx_exit                           ; door-frame mode: as the original
        ld hl,(v_ent)
        call plan
        jr c,nx_exit                            ; cannot be sprites: drawn once on the screen, as the original
        call cache
        ld a,(v_miss)
        or a
        ld a,JK
        ld b,2
        jr z,nx_p
        ld a,ZP
        ld b,0                                  ; the pass over 0x00, then the pass over 0xFF (mask holes)
nx_p:
neg_zp: nextreg 0x52,a                          ; the pass's scratch page in the screen's place
        ld a,b
        ld (v_pass),a
nx_exit:
        ld hl,(v_ent)
        ld b,(hl)                               ; the entry's flags
        ld a,(v_rs)
        ld c,3                                  ; the original's 3 M1s
        call radd
        ld (v_rtg),a
        ld c,(-6)&0xFF                          ; 6 M1s after LD R,A to draw.skip ...
        bit 0,b
        jr nz,.n
        dec c                                   ; ... 7 to draw.body
.n:     call radd
        ld (v_rv),a
        ld a,b
        and 1
        ld (v_tgt),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld a,(v_rv)
        ld r,a
        ld sp,hl
        pop af
        jp s_cb

; ---- local.draw.done: EXX / JR step displaced. The drawing set active, the main set in the shadow --------------------
h_done: HIN
        ld a,(v_pass)
        cp 3
        jr z,dn_final
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,(v_pass)
        or a
        jr nz,dn_p1
neg_fp: nextreg 0x52,FP                         ; the pass over 0xFF next
        ld a,1
        ld (v_pass),a
        ld a,(v_rtg)
        ld c,(-8)&0xFF                          ; 8 M1s after LD R,A to the target
        call radd
        ld (v_rv),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(v_tgt)
        or a
        ld a,(v_rv)
        jr nz,dn_r5
        ld r,a
        exx
        ld sp,(v_ent)
        pop af
        jp s_437
dn_r5:  ld r,a
        exx
        ld sp,(v_ent)
        pop af
        jp s_505
dn_p1:  cp 1
        jr nz,dn_j
        nextreg 0x52,ZP                         ; ZP at slot 2, FP at slot 3: the patterns
        nextreg 0x53,FP
neg_conv:
        call pl_fill
        call l_conv
        nextreg 0x53,GP3
dn_j:   nextreg 0x52,GP2
neg_spr:
        call l_attr
        ld a,3
        ld (v_pass),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
dn_final:
        push bc
        ld a,(v_rs)
        ld c,(2-8)&0xFF                         ; the original's EXX / JR: 2; 8 M1s after LD R,A
        call radd
        ld (v_rv),a
        pop bc
        ld a,(v_rv)
        ld r,a
        pop af
        ld sp,(v_sp)
        jp s_508

; ---- plotter.exit: LD SP,0x7FFE / RET displaced. Main set active --------------------------------------------------
h_exit: HIN
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,(v_mode)
        or a
        jr nz,ex_w
        ld hl,ATTR
        ld a,(v_nspr)
        call hlib_commit
neg_clip:
        nextreg 0x1C,2                          ; sprite clip window = the play area (CLIP_*): figures entering at the
        nextreg 0x19,CLIP_X1                    ; edges stay hidden over the black margins, as the original's
        nextreg 0x19,CLIP_X2                    ; black-on-black attributes hide them (here each update: the replay
        nextreg 0x19,CLIP_Y1                    ; checks it)
        nextreg 0x19,CLIP_Y2
neg_on: nextreg 0x15,SPR_ON
ex_w:   ld hl,(v_t128)
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l                                    ; the original's time, 1/16 lines
        ld a,(v_spd)
neg_wait:
        call hlib_pace_wait
neg_spd:
        HLIB_SPEED_OUT_A v_spd
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        push bc
        ld a,(v_rs)
neg_r:  ld c,(2-6)&0xFF                         ; the original's LD SP / RET: 2; 6 M1s after LD R,A
        call radd
        ld (v_rv),a
        pop bc
        ld a,(v_rv)
        ld r,a
        pop af
        jp s_ret

; ---- local.player.build: LD (nn),SP displaced (every register kept). The frame the buffer is built from -> v_pp ... v_pb
h_bld:  HIN
        push bc
        push hl
        ld hl,(PST+9)
        ld (v_pp),hl                            ; the frame's graphic pointer (the builder then sets it to the buffer)
        ld a,(PST+3)
        ld (v_pd),a
        ld a,(PST+1)
        ld (v_px),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (v_pb),a
        ld a,1
        ld (v_bt),a
        pop hl
        ld a,(v_rs)
neg_br: ld c,(2-9)&0xFF                         ; the original's LD (nn),SP: 2; 9 M1s after LD R,A
        call radd
        ld (v_rv),a
        pop bc
        ld a,(v_rv)
        ld r,a
        pop af
        ld sp,(v_sp)
        jp s_bret

; ---- tgt_add: the entry (v_ent) -> its original time added to v_t128 (TGT: per variant fixed + per row) ------------------
tgt_add:
        ld hl,(v_ent)
        ld c,(hl)                               ; flags
        inc hl
        ld d,(hl)                               ; rows (0: 256)
        xor a
        ld b,a                                  ; 0: not drawn
        ld a,c
        and 0x81
        cp 0x01
        jr z,.idx
        ld b,1                                  ; masked 1-3
        bit 7,c
        jr z,.k
        ld b,4                                  ; mirrored 4-6
        bit 0,c
        jr z,.k
        ld b,7                                  ; unmasked 7-9
.k:     bit 2,c
        jr z,.w1
        inc b                                   ; P/V: three bytes
.w2:    inc b
        jr .idx
.w1:    bit 6,c
        jr z,.w2                                ; not Z: two bytes
.idx:   ld a,b
        add a,a
        add a,b
        ld l,a
        ld h,0
        ld bc,TGT+2
        add hl,bc
        ld c,(hl)
        inc hl
        ld b,(hl)                               ; BC = the variant's fixed part
        inc hl
        ld e,(hl)                               ; E = per row
        ld hl,(v_t128)
        add hl,bc
        ld a,d
        or a
        jr z,.r256
        mul d,e
        add hl,de
        ld (v_t128),hl
        ret
.r256:  ld d,e
        ld e,0
        add hl,de
        ld (v_t128),hl
        ret

; ---- plan: HL = entry -> LADDR, v_nb, v_nh, v_w, v_pal, v_mut, BANDS; CY = cannot be sprites ------------------------
plan:   push hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)                               ; the graphic's high byte
        pop hl
        and 0xE0
        cp 0x40
        scf
        ret z                                   ; a graphic in slot 2 (the scratch pages' place): as the original
        ld a,(hl)
        ld c,a                                  ; C = flags (kept to the hatch test)
        ld b,1
        bit 2,c
        jr z,pl_w2
        ld b,3                                  ; P/V: three bytes
        jr pl_w
pl_w2:  bit 6,c
        jr nz,pl_w
        ld b,2                                  ; not Z: two bytes
pl_w:   ld a,b
        ld (v_w),a
        push hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld de,SITE_LOCAL_PLAYER_BUFFER
        or a
        sbc hl,de
        ld a,PAL_PLAYER
        jr z,pl_pk
        ld a,(v_w)
        dec a
        ld a,PAL_BULLET
        jr z,pl_pk
neg_pal:
        ld a,PAL_OTHER
pl_pk:  ld (v_pal),a
        cp PAL_PLAYER
        ld a,0
        jr nz,pl_m
        ld a,(v_pp+1)
        cp 0xC0
        ccf
        sbc a,a
        inc a                                   ; 1: a frame not from the paged graphics (the buffer itself): no key
pl_m:   ld (v_mut),a
        xor a
        ld (v_pm),a
        pop hl
        inc hl
        ld a,(hl)                               ; rows
        or a
        scf
        ret z
        cp MAXR+1
        ccf
        ret c
        ld b,a
        add a,a
        ld (v_nb),a
        inc hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the screen address, as the game's HL
        ld (v_scr),de
        xor a
        ld (v_nh),a
        ld a,c
        and 0xC5
        cp 0x40
        jr nz,pl_nh                             ; the shadow: one-byte masked entries only
        ld a,2
        ld (v_nh),a
; An even first line (the drawer's unchecked INC H never at a line 7 of a cell) and lines inside the pixels: the
; lines run down from it unbroken, so the bands are 16 lines each from the first (and the shadow's 2). Else line by line.
pl_nh:  ld de,(v_scr)
        ld a,d
        sub 0x40
        cp 0x18
        jp nc,pl_slow
        bit 0,d
        jp nz,pl_slow
pl_fh:  ld a,e
        and 31
        ld c,a
        ld a,(v_w)
        add a,c
        cp 33
        ccf
        ret c                                   ; past column 31
        ld a,c
        add a,a
        add a,a
        add a,a
        ld (v_lx),a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,d
        and 7
        or b                                    ; A = y of the first line
        ld (v_ly),a
        ld b,a
        ld a,(v_nb)
        add a,b
        ret c                                   ; past the last pixel line
        cp 193
        ccf
        ret c                                   ; past the last pixel line
        add a,20
        ld (v_hy),a                             ; the shadow's first line: 2 cell rows and 4 lines below the end
        ld a,(v_nh)
        or a
        jr z,pl_fz
        ld a,(v_hy)
        cp 190
        jp nc,pl_slow                           ; the shadow past the pixels (or near): line by line
        and 7
        cp 7
        jp z,pl_slow                            ; the shadow's second line broken by the unchecked INC H
pl_fz:  ld ix,BANDS
        xor a
        ld (v_need),a
        ld a,(v_lx)
        ld (v_bx),a
        ld a,(v_w)
        ld (v_bw),a
; The keyed player (3 bytes: its 16-pixel frame shifted right by x & 7 in the buffer, either direction): one sprite
; column of the unshifted frame, placed x & 7 to the right, so a frame's patterns serve every x.
        cp 3
        jr nz,pl_fz2
        ld a,(v_pal)
        cp PAL_PLAYER
        jr nz,pl_fz2
        ld a,(v_mut)
        or a
        jr nz,pl_fz2
        inc a
        ld (v_pm),a
        inc a
        ld (v_bw),a
        ld a,(v_px)
        and 7
        ld (v_ps),a
        ld b,a
        ld a,(v_lx)
neg_ps: add a,b
        ld (v_bx),a
pl_fz2: xor a
        ld c,a                                  ; C = the band's first line
        ld a,(v_nb)
        ld e,a                                  ; E = lines left
        ld a,(v_bw)
        inc a
        srl a
        ld d,a                                  ; D = sprites a band
        ld b,0                                  ; B = bands
pl_fb:  ld (ix+0),c
        ld a,e
        cp 16
        jr c,.s
        ld a,16
.s:     ld (ix+1),a
        ld a,(v_bx)
        ld (ix+2),a
        ld a,(v_ly)
        add a,c
        ld (ix+3),a
        ld a,(v_bw)
        ld (ix+4),a
        ld a,(v_need)
        add a,d
        ld (v_need),a
        inc b
        push de
        ld de,5
        add ix,de
        pop de
        ld a,c
        add a,16
        ld c,a
        ld a,e
        sub 16
        ld e,a
        jr z,pl_fx
        jr nc,pl_fb
pl_fx:  ld a,(v_nh)
        or a
        jr z,pl_fn
        ld a,(v_nb)
        ld (ix+0),a
        ld (ix+1),2
        ld a,(v_lx)
        ld (ix+2),a
        ld a,(v_hy)
        ld (ix+3),a
        ld (ix+4),1
        inc b
        ld hl,v_need
        inc (hl)
pl_fn:  ld a,b
        ld (v_nband),a
        jr pl_room
pl_slow:
        ld a,1
        ld (v_mut),a                            ; lines not in 16-line bands from the first: no key
        call pl_fill
        ld hl,LADDR
        ld a,(v_nb)
        ld b,a
        ld a,(v_w)
        ld c,a
        call plan_chk
        ret c
        ld a,(v_nh)
        or a
        jr z,pl_bands
        ld b,a
        ld c,1
        call plan_chk
        ret c
pl_bands:
        ld ix,BANDS
        xor a
        ld (v_nband),a
        ld (v_need),a
        inc a
        ld (v_force),a
        ld hl,LADDR
        ld a,(v_nb)
        ld b,a
        ld a,(v_w)
        ld (v_cw),a
        ld c,0
        call plan_bl
        ret c
        ld a,(v_nh)
        or a
        jr z,pl_room
        ld b,a
        ld a,1
        ld (v_cw),a
        ld (v_force),a
        call plan_bl
        ret c
pl_room:
        ld a,(v_pal)
        cp PAL_PLAYER
        jr nz,pl_r7
        ld a,(v_need)
        cp 8
        jr c,pl_r7
        ld a,1
        ld (v_mut),a                            ; sprite numbers past 7 do not fit beside the player's extra
pl_r7:  ld a,(v_need)
        ld b,a
        ld a,(v_nspr)
        add a,b
        cp NSPR+1
        ccf
        ret
; pl_fill: the entry's lines (v_scr, v_nb, v_nh) -> LADDR, as the drawer walks them. A, F, BC, DE, HL lost
pl_fill:
        ld de,(v_scr)
        ld a,(v_nb)
        srl a
        ld b,a
        ld hl,LADDR
pl_l:   ld (hl),e                               ; two lines a loop, the first INC H unchecked (as the game)
        inc hl
        ld (hl),d
        inc hl
        inc d
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        inc d
        call down_chk
        djnz pl_l
        ld a,(v_nh)
        or a
        ret z
        ld b,2
pl_h1:  ld a,e
        add a,32
        ld e,a
        jr nc,pl_h2
        ld a,d
        add a,8
        ld d,a
pl_h2:  djnz pl_h1
        ld b,4
pl_h3:  inc d
        call down_chk
        djnz pl_h3
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        inc d
        ld (hl),e
        inc hl
        ld (hl),d
        ret

; plan_chk: HL = lines, B = count, C = width -> CY: a line outside the pixels, or past column 31
plan_chk:
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        cp high HW_SCREEN
        ret c
        cp high HW_ATTR
        ccf
        ret c
        ld a,e
        and 31
        add a,c
        cp 33
        ccf
        ret c
        djnz plan_chk
        or a
        ret
; plan_bl: HL = lines, B = count, C = first line's index, IX = band -> bands of up to 16 lines, one y apart
plan_bl:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld (v_lx),a
        ld a,e
        and 0xE0
        rrca
        rrca
        ld e,a
        ld a,d
        and 7
        or e
        ld e,a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        or e
        ld (v_ly),a
        ld a,(v_force)
        or a
        jr nz,.new
        ld a,(ix+1)
        cp 16
        jr z,.new
        ld a,(ix+3)
        add a,(ix+1)
        ld d,a
        ld a,(v_ly)
        cp d
        jr nz,.new
        ld a,(v_lx)
        cp (ix+2)
        jr nz,.new
        inc (ix+1)
        jr .nx
.new:   ld a,(v_nband)
        or a
        jr z,.first
        cp NBAND
        scf
        ret z
        ld de,5
        add ix,de
.first: inc a
        ld (v_nband),a
        xor a
        ld (v_force),a
        ld (ix+0),c
        ld (ix+1),1
        ld a,(v_lx)
        ld (ix+2),a
        ld a,(v_ly)
        ld (ix+3),a
        ld a,(v_cw)
        ld (ix+4),a
        inc a
        srl a
        ld d,a
        ld a,(v_need)
        add a,d
        ld (v_need),a
.nx:    inc c
        dec b
        jp nz,plan_bl
        or a
        ret

; down_chk: D, E as the game's H, L after INC H: a character row or third crossed -> as the game. A lost.
down_chk:
        ld a,d
        and 7
        ret nz
        ld a,d
        sub 8
        ld d,a
        ld a,e
        add a,32
        ld e,a
        ret nc
        ld a,d
        add a,8
        ld d,a
        ret

; ---- cache: the entry's key -> ESPR / ESPK for its v_need sprites, v_miss --------------------------------------------
; Key: graphic address, flags & 0xC5 | bank at 0xC000 << 3 (graphics from 0xC000), rows, sprite number + 1. A sprite
; probes NWIN slots from its own place; a miss takes the oldest of them not stamped in this call or the last (shown),
; else the oldest of all with no key kept (NSPR leaves one). The player's work buffer and irregular entries: no key.
cache:  ld hl,(v_ent)
        ld a,(hl)
        and 0xC5
        ld c,a
        inc hl
        ld a,(hl)
        ld (v_key+3),a                          ; rows
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        xor a
        ld (v_kx),a
        ld a,(v_pal)
        cp PAL_PLAYER
        jr nz,c_gfx
        ld a,(v_mut)
        or a
        jr nz,c_gfx
        ld de,(v_pp)                            ; the player: the frame the buffer was built from
        ld a,(v_pd)
        or a
        jr z,.d0
        ld a,0x08
.d0:    ld b,a
        ld a,(v_pm)
        or a
        ld a,0                                  ; as one column of the unshifted frame: no x & 7 in the key
        jr nz,c_ks
        ld a,(v_px)
c_ks:
neg_kx: and 7
        rlca
        rlca
        rlca
        rlca
        or b
        or 0x80
        ld (v_kx),a
        ld a,(v_pb)
        jr c_bank
c_gfx:  ld a,d
        cp 0xC0
        jr c,c_lo
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)                                ; the page at 0xC000
        pop bc
c_bank: and 0x0E
        add a,a
        add a,a
        or c
        ld c,a                                  ; | bank << 3
c_lo:   ld (v_key),de                           ; the graphic
        ld a,c
        ld (v_key+2),a
        add a,e
        add a,d
        ld hl,v_key+3
        xor (hl)
        ld hl,v_kx
        xor (hl)
        and NSLOT-1
        ld (v_h0),a
        xor a
        ld (v_miss),a
        ld (v_j),a
.spr:   call c_one
        ld hl,v_j
        inc (hl)
        ld a,(v_need)
        cp (hl)
        jr nz,.spr
        ret

; c_one: sprite v_j -> ESPR[j] = its slot (stamped this call), ESPK[j] = 1 when its key is stored after the conversion
c_one:  ld a,(v_j)
        add a,a
        add a,a
        add a,a
        ld hl,v_h0
        add a,(hl)
        and NSLOT-1
        ld c,a                                  ; C = the window's first slot
        ld a,(v_mut)
        or a
        jr nz,co_vic
        call c_num
        ld e,a                                  ; E = sprite number + 1 | the extra
        ld b,NWIN
        ld l,c
co_pr:  ld h,high CK0
        ld a,(v_key)
        cp (hl)
        jr nz,co_no
        set 7,l
        ld a,(v_key+1)
        cp (hl)
        jr nz,co_no
        res 7,l
        inc h
        ld a,(v_key+2)
        cp (hl)
        jr nz,co_no
        set 7,l
        ld a,(v_key+3)
        cp (hl)
        jr nz,co_no
        res 7,l
        inc h
        ld a,e
        cp (hl)
        jr nz,co_no
neg_hit:
        ld a,l                                  ; a hit: the slot holds this image
        ld d,1
        jr co_set
co_no:  ld a,l
        inc a
        and NSLOT-1
        ld l,a
        djnz co_pr
co_vic: ld l,c
        ld b,NWIN
        call c_old
        ld d,1                                  ; D = keep the key
        jr nc,co_mis
        ld l,0
        ld b,NSLOT
        call c_old
        ld d,0
co_mis: ld l,a
        ld h,(CK0+0x200)>>8
        ld (hl),0                               ; no key until the image is made
        ld a,1
        ld (v_miss),a
        ld a,(v_mut)
        or a
        jr z,co_k
        ld d,0
co_k:   ld a,l
co_set: ld l,a
        ld h,(CK0+0x200)>>8
        set 7,l
        ld a,(v_cur)
        xor 0x80
neg_st: ld (hl),a                               ; stamped: this call
        res 7,l
        ld a,(v_j)
        ld c,a
        ld b,0
        ld a,l
        ld hl,ESPR
        add hl,bc
        ld (hl),a
        ld hl,ESPK
        add hl,bc
        ld (hl),d
        ret

; c_num: -> A = sprite number + 1 | v_kx (the key's last byte). F lost
c_num:  push hl
        ld a,(v_j)
        inc a
        ld hl,v_kx
        or (hl)
        pop hl
        ret

; c_old: L = first slot, B = slots -> A = the oldest slot stamped before the last call; CY: none. A, F, BC, DE, HL lost
c_old:  ld h,(CK0+0x200)>>8
        ld a,(v_cur)
        ld c,a
        ld de,0x01FF                            ; D = the best age (over 1: not this call, not shown), E = its slot
.l:     set 7,l
        ld a,(hl)
        xor 0x80
        res 7,l
        neg
        add a,c                                 ; the slot's age in calls
        cp d
        jr c,.n
        jr z,.n
        ld d,a
        ld e,l
.n:     ld a,l
        inc a
        and NSLOT-1
        ld l,a
        djnz .l
        ld a,e
        cp 0xFF
        ccf
        ret

; ---- l_conv: every sprite of the entry -> its pattern, from ZP (slot 2, over 0x00: the ink), the scratch bytes put
; back as they are read; then the keys
l_conv: xor a
        ld (v_j),a
        ld a,(v_nband)
        ld b,a
        ld iy,BANDS
cv_band:
        push bc
        ld a,(iy+4)
        ld (v_cw),a
        xor a
        ld (v_k0),a
cv_col: ld a,(v_j)
        ld e,a
        ld d,0
        ld hl,ESPR
        add hl,de
        ld a,(hl)
        rrca                                    ; slot / 2, N6 in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_k0)
        inc a
        ld hl,v_cw
        cp (hl)
        sbc a,a
        ld (v_k1),a                             ; FF: a second byte in this sprite
        ld l,(iy+0)
        ld h,0
        add hl,hl
        ld de,LADDR
        add hl,de
        ld (v_spc),sp
        ld sp,hl                                ; SP walks the band's lines (interrupts are off in the drawer)
        ld a,(iy+1)
        ld ixl,a
        ld a,(v_k1)
        or a
        jp z,cv_1
        ld a,(v_pm)
        or a
        jp nz,cv3
cv2:    pop hl                                  ; two bytes a line: HL = the first in ZP
        ld d,(hl)
neg_rz: ld (hl),0
        set 5,h                                 ; the same byte in FP
        ld e,(hl)
        ld (hl),0xFF
        inc l
        ld b,(hl)
        ld (hl),0xFF
        res 5,h
        ld c,(hl)
        ld (hl),0
        EMIT4 d,e
        EMIT4 c,b
        dec ixl
        jp nz,cv2
        jp cv_pad
cv3:    pop hl                                  ; the keyed player: three bytes a line, shifted back by x & 7
        ld d,(hl)
        ld (hl),0
        set 5,h                                 ; FP: the mask holes
        ld a,(hl)
        ld (hl),0xFF
        ld (v_f0),a
        inc l
        ld a,(hl)
        ld (hl),0xFF
        ld (v_f1),a
        inc l
        ld a,(hl)
        ld (hl),0xFF
        ld (v_f2),a
        res 5,h
        ld c,(hl)
        ld (hl),0
        dec l
        ld e,(hl)
        ld (hl),0
        ld a,(v_ps)
        or a
        jr z,cv3e
        ld b,a
cv3s:   sla c
        rl e
        rl d
        djnz cv3s
        ld a,d
        ld (v_i0),a
        ld a,e
        ld (v_i1),a
        ld a,(v_f2)
        ld c,a
        ld a,(v_f1)
        ld e,a
        ld a,(v_f0)
        ld d,a
        ld a,(v_ps)
        ld b,a
cv3t:   scf                                     ; over 0xFF: the pixels shifted in are clear of the figure
        rl c
        rl e
        rl d
        djnz cv3t
        ld a,(v_i0)
        ld b,a
        ld a,(v_i1)
        ld c,a
        EMIT4 b,d
        EMIT4 c,e
        dec ixl
        jp nz,cv3
        jp cv_pad
cv3e:   ld a,(v_f0)
        ld b,a
        ld a,(v_f1)
        ld c,a
        EMIT4 d,b
        EMIT4 e,c
        dec ixl
        jp nz,cv3
        jp cv_pad
cv_1:   ld a,(v_k0)
        or a
        jr nz,cv1c
cv1a:   pop hl                                  ; one byte a line, the band's first column
        ld d,(hl)
        ld (hl),0
        set 5,h
        ld e,(hl)
        ld (hl),0xFF
        EMIT4 d,e
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        dec ixl
        jp nz,cv1a
        jr cv_pad
cv1c:   pop hl                                  ; one byte a line, the band's third column
        inc l
        inc l
        ld d,(hl)
        ld (hl),0
        set 5,h
        ld e,(hl)
        ld (hl),0xFF
        EMIT4 d,e
        xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        dec ixl
        jp nz,cv1c
cv_pad: ld sp,(v_spc)
        ld a,16
        sub (iy+1)
        jr z,cv_key
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
.z:     out (0x5B),a
        djnz .z
cv_key: ld a,(v_j)
        ld e,a
        ld d,0
        ld hl,ESPK
        add hl,de
        ld a,(hl)
        or a
        jr z,cv_nk
        ld hl,ESPR
        add hl,de
        ld l,(hl)
        ld h,high CK0
        ld a,(v_key)
        ld (hl),a
        set 7,l
        ld a,(v_key+1)
        ld (hl),a
        res 7,l
        inc h
        ld a,(v_key+2)
        ld (hl),a
        set 7,l
        ld a,(v_key+3)
        ld (hl),a
        res 7,l
        inc h
        call c_num
        ld (hl),a                               ; the key: sprite number + 1 | the extra
cv_nk:  ld hl,v_j
        inc (hl)
        ld a,(v_k0)
        add a,2
        ld (v_k0),a
        ld hl,v_cw
        cp (hl)
        jp c,cv_col
        ld de,5
        add iy,de
        pop bc
        dec b
        jp nz,cv_band
        ret

; ---- l_attr: the entry's sprites -> ATTR (5 bytes each, list order) --------------------------------------------------
l_attr: xor a
        ld (v_j),a
        ld a,(v_nband)
        ld b,a
        ld iy,BANDS
at_band:
        push bc
        ld a,(v_nb)
        ld c,a
        ld a,(iy+0)
        cp c                                    ; NC: the band starts past the body's lines (a bullet's shadow)
        ld a,(v_pal)
        jr c,at_pb
        ld a,PAL_SHADOW
at_pb:  ld (v_bpal),a
        ld a,(iy+4)
        ld (v_cw),a
        xor a
        ld (v_k0),a
at_col: ld a,(v_j)
        ld e,a
        ld d,0
        ld hl,ESPR
        add hl,de
        ld a,(hl)
        ld c,a
        srl a
        or 0xC0
        ld (v_a3),a                             ; visible, 5-byte form, pattern slot
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (v_a4),a                             ; 4-bit, N6
        ld a,(v_nspr)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,ATTR
        add hl,de
        ex de,hl                                ; DE = this sprite's attributes
        ld a,(v_k0)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld a,(iy+2)
        add a,l
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        ld bc,32
        add hl,bc                               ; HL = x + 32
        ld a,l
        ld (de),a
        inc de
        ld a,(iy+3)
neg_y:  add a,32
        ld (de),a
        inc de
        ld a,(v_bpal)
        or h
        ld (de),a
        inc de
        ld a,(v_a3)
        ld (de),a
        inc de
        ld a,(v_a4)
        ld (de),a
        ld hl,v_nspr
        inc (hl)
        ld hl,v_j
        inc (hl)
        ld a,(v_k0)
        add a,2
        ld (v_k0),a
        ld hl,v_cw
        cp (hl)
        jp c,at_col
        ld de,5
        add iy,de
        pop bc
        dec b
        jp nz,at_band
        ret

; ---- TGT: the original's time (1/128 lines at 3.5 MHz, 228 T a line): the call's fixed part less the hooks' time
; outside the window, then per variant (not drawn; masked 1-3 bytes; mirrored 1-3; unmasked 1-3) the fixed part (word)
; and the part per row (byte). Fitted to the drawer's own time per entry (games/navy_seals.md "Pace"); the mirrored and
; unmasked one-byte forms never ran in the recording: from their code.
TGT:    dw TGT_CALL
        dw 0
        db 0
        dw 73-TGT_SKIP
        db 147
        dw 84-TGT_SKIP
        db 104
        dw 76-TGT_SKIP
        db 145
        dw 56-TGT_SKIP
        db 107
        dw 58-TGT_SKIP
        db 173
        dw 12-TGT_SKIP
        db 231
        dw 3-TGT_SKIP
        db 56
        dw 4-TGT_SKIP
        db 86
        dw 5-TGT_SKIP
        db 117

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_commit.asm"
hcode_end:
        ASSERT LADDR + 260 <= BANDS
        ASSERT hcode_end <= LADDR
        ASSERT HLIB_V_PACE + 26 <= STK - 0x100

; ---- setup, called once by the stub (stub bank, 0xD000) -------------------------------------------------------------
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        ld hl,pal
        ld b,8
.p:     ld a,(hl)
        inc hl
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .p
        nextreg 0x4B,0                          ; index 0 transparent
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,SPR_OFF
        ret
pal:    db 0x11,COL_PLAYER,0x12,0x00,0x21,COL_BULLET,0x22,0x00,0x31,COL_OTHER,0x32,0x00,0x41,COL_SHADOW,0x42,0x00
setup_end:

        SAVEBIN "ns_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "ns_hpage.bin",SPREAD,hcode_end-SPREAD
        SAVEBIN "ns_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

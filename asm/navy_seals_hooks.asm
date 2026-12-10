; Navy SEALs (Ocean, 1989, 128K) - engine 'navy_seals' hooks (nexclash/navy_seals.py; games/navy_seals.md).
; Profile hooks section: "sites": "navy_seals" - every game address comes from docs/sites/navy_seals.json (SITE_*).
;
; The game draws every figure with one drawer (plotter.entry): a list of 23 six-byte entries (flags, rows, graphic,
; screen address), depth-sorted by the game, walked with SP; each active entry is drawn masked (AND/OR), mirrored
; through the game's bit-reverse table, or copied unmasked, 1-3 bytes wide, two lines a loop; 1-byte masked figures
; (bullets) also leave a two-line shadow 20 lines lower. Interrupts are off in the whole drawer.
; The hooks run the game's own drawing code three times on each active entry's own bytes: over 0x00 (the ink), over
; 0xFF (ink and transparent), and as it is (registers, the self-modified bytes and the last result exactly as the
; original's). The first two give the entry's 4-bit sprites (ink: its type's colour, mask holes: black, the rest
; transparent), in list order (the game's depth); at the drawer's end every byte the entries changed is put back, so
; the screen keeps the scenery only, and the sprites are committed in one burst. R is kept as the original's
; (the game reads R): every hook reads R on entry and sets it on exit to the original's value at that point.
; The door-frame mode (local.mode non-zero: frame pillars drawn over the figures) runs the drawer as it is, sprites off.
; The still pictures and the map room switch the sprites off.
;
; Memory: alt ROM images 0 and 1 at ROM_ORG: entry and exit stubs only. Page HP (8K) at slot 0 while a hook runs:
; tables, code, variables, stack. Page BP (8K) at slot 3 (0x6000) while a hook works: the saved bytes, the captures,
; the attribute table. The game's own code (each pass) runs with slots 0 and 3 as the game has them.

        DEVICE ZXSPECTRUMNEXT

HP      EQU 26                  ; hook page (slot 0)
BP      EQU 27                  ; buffer page (slot 3)
GP3     EQU 11                  ; the game's slot 3 page (bank 5 upper half)
ROM_ORG EQU 0x386E              ; not-address: the 48K ROM's free 0xFF bytes, the stubs' place in the alt ROM
SPR_ON  EQU 0x01                ; NR 0x15: sprites visible, SLU
SPR_OFF EQU 0x00
MAXR    EQU 64                  ; most rows (2 lines each) a sprite entry may have
NSPR    EQU 64                  ; sprites a frame (one half of the 4-bit pattern memory)
NBAND   EQU 24
PAL_PLAYER EQU 0x10             ; palette offset << 4 per figure type
PAL_BULLET EQU 0x20
PAL_OTHER  EQU 0x30
COL_PLAYER EQU 0xFC             ; bright yellow (RRRGGGBB)
COL_BULLET EQU 0xFF             ; bright white
COL_OTHER  EQU 0xE0             ; bright red
SETUP_ORG  EQU 0xD000           ; not-address: the stub bank's setup place (the converter's STUB_ORG + 0x1000)
STACK_TOP  EQU 0x7FFE           ; not-address: the game's stack top, LD SP,0x7FFE at plotter.exit

; page HP, at 0x0000 while a hook runs
SPREAD  EQU 0x0000              ; 4 tables of 256: bits 7-2k, 6-2k of the index -> nibbles 1/0
LADDR   EQU 0x1400              ; the entry's line addresses (130 at most)
BANDS   EQU 0x1600              ; NBAND x 5: first line, lines, x, y, width
VARS    EQU 0x1700
STK     EQU 0x1900
; page BP, at 0x6000 while a hook works
SAVE    EQU 0x6000              ; not-address: saved line items, 6 bytes each (address, width, 3 bytes)
SAVE_END EQU 0x7AFF             ; not-address: the end of the saved items in page BP
CAP     EQU 0x7B00              ; not-address: page BP: per line: 3 bytes over 0x00, 3 bytes over 0xFF
ATTR    EQU 0x7E10              ; not-address: page BP: NSPR x 5 attribute bytes

v_sp    EQU VARS+0              ; game SP at the hook
v_rs    EQU VARS+2              ; R at the site
v_rv    EQU VARS+3              ; R to load on the way out
v_mode  EQU VARS+4
v_spd   EQU VARS+5              ; incoming speed (HLIB_SPEED_IN_ABC latch)
v_pass  EQU VARS+6              ; 0, 1, 2: the passes; 3: once, as the original
v_ent   EQU VARS+7              ; the entry (2)
v_tgt   EQU VARS+9              ; rerun target: 0 draw.body, 1 draw.skip
v_rtg   EQU VARS+10             ; R the original has at that target
v_esave EQU VARS+11             ; this entry's first saved item (2)
v_savep EQU VARS+13             ; saved items' end (2)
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

mapb:   nextreg 0x53,BP
        ret
unmapb: nextreg 0x53,GP3
        ret

; ---- plotter.entry: LD HL,list displaced (A, F, HL, DE, B dead; C kept) --------------------------------------------
h_draw: HIN
        push bc
        ld a,(SITE_LOCAL_MODE)
        ld (v_mode),a
        or a
        jr z,dr_spr
neg_mode:
        nextreg 0x15,SPR_OFF
        jr dr_out
dr_spr: HLIB_SPEED_IN_ABC v_spd
        ld hl,SAVE
        ld (v_savep),hl
        xor a
        ld (v_nspr),a
        ld (v_pnum),a
        call hlib_db_back
        ld (v_pslot),a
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

; ---- local.draw.next: LD SP,HL / POP AF / JP C,skip displaced. Main set: HL entry, B count, DE 6 ---------------------
h_next: HIN
        push bc
        push de
        push hl
        push ix
        push iy
        ld (v_ent),hl
        ld a,3
        ld (v_pass),a
        ld a,(v_mode)
        or a
        jr nz,nx_exit                           ; door-frame mode: as the original
        ld a,(hl)
        and 0x81
        cp 0x01
        jr z,nx_exit                            ; carry, not minus: the entry is not drawn
        call plan
        jr c,nx_exit                            ; cannot be sprites: drawn once on the screen, as the original
        call mapb
        call l_save
        xor a
        call l_fill
        call unmapb
        xor a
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
        call mapb
        ld a,(v_pass)
        or a
        jr nz,dn_p1
        ld hl,CAP
        call l_cap
        ld a,0xFF
        call l_fill
        ld a,1
        jr dn_re
dn_p1:  cp 1
        jr nz,dn_p2
        ld hl,CAP+3
        call l_cap
neg_back:
        call l_rest                             ; the entry's bytes as they were, for the real pass
        ld a,2
dn_re:  ld (v_pass),a
        call unmapb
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
dn_p2:
neg_spr:
        call l_sprites
        ld a,3
        ld (v_pass),a
        call unmapb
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
        ld a,(v_mode)
        or a
        jr nz,ex_x
        push bc
        push de
        push hl
        push ix
        push iy
        call mapb
neg_rall:
        call l_restall                          ; the screen as it was before the drawer: the scenery
        ld hl,ATTR
        ld a,(v_nspr)
        call hlib_commit
neg_on: nextreg 0x15,SPR_ON
        call unmapb
neg_spd:
        HLIB_SPEED_OUT_A v_spd
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
ex_x:   push bc
        ld a,(v_rs)
neg_r:  ld c,(2-6)&0xFF                         ; the original's LD SP / RET: 2; 6 M1s after LD R,A
        call radd
        ld (v_rv),a
        pop bc
        ld a,(v_rv)
        ld r,a
        pop af
        jp s_ret

; ---- plan: HL = entry -> LADDR, v_nb, v_nh, v_w, v_pal, BANDS; CY = cannot be sprites --------------------------------
plan:   ld a,(hl)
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
        xor a
        ld (v_nh),a
        ld a,c
        and 0xC5
        cp 0x40
        jr nz,pl_nh                               ; the shadow: one-byte masked entries only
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
        ld a,2
        ld (v_nh),a
pl_nh:  ld hl,LADDR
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
        ld a,(v_need)
        ld b,a
        ld a,(v_nspr)
        add a,b
        cp NSPR+1
        ccf
        ret c
        ld a,(v_nb)
        ld b,a
        ld a,(v_nh)
        add a,b
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl                               ; 6 bytes a line
        ld de,(v_savep)
        add hl,de
        ld de,SAVE_END+1
        or a
        sbc hl,de
        ccf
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

; ---- the entry's lines: save (6 bytes an item), fill, capture, put back ------------------------------------------
l_save: ld hl,(v_savep)
        ld (v_esave),hl
        ex de,hl
        ld hl,LADDR
        ld a,(v_nb)
        ld b,a
        ld a,(v_w)
        ld c,a
        call .one
        ld a,(v_nh)
        or a
        jr z,.e
        ld b,a
        ld c,1
        call .one
.e:     ld (v_savep),de
        ret
.one:   ld a,(hl)
        ld ixl,a
        ld (de),a
        inc de
        inc hl
        ld a,(hl)
        ld ixh,a
        ld (de),a
        inc de
        inc hl
        ld a,c
        ld (de),a
        inc de
        ld a,(ix+0)
        ld (de),a
        inc de
        ld a,(ix+1)
        ld (de),a
        inc de
        ld a,(ix+2)
        ld (de),a
        inc de
        djnz .one
        ret

; l_fill: A = the byte for every byte of the entry's lines
l_fill: ld (v_fill),a
        ld hl,LADDR
        ld a,(v_nb)
        ld b,a
        ld a,(v_w)
        ld c,a
        call fl_one
        ld a,(v_nh)
        or a
        ret z
        ld b,a
        ld c,1
fl_one: ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        ld a,(v_fill)
neg_fill:
        ld (ix+0),a
        bit 1,c
        jr z,fl_n
        ld (ix+1),a
        bit 0,c
        jr z,fl_n
        ld (ix+2),a
fl_n:   djnz fl_one
        ret

; l_cap: HL = CAP (pass over 0x00) or CAP + 3 (over 0xFF): 3 bytes a line, 6 apart
l_cap:  ex de,hl
        ld hl,LADDR
        ld a,(v_nb)
        ld b,a
        call .one
        ld a,(v_nh)
        or a
        ret z
        ld b,a
.one:   ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        ld a,(ix+0)
        ld (de),a
        inc de
        ld a,(ix+1)
        ld (de),a
        inc de
        ld a,(ix+2)
        ld (de),a
        inc de
        inc de
        inc de
        inc de
        djnz .one
        ret

; l_rest: this entry's items back (first to last)
l_rest: ld hl,(v_esave)
.l:     ld de,(v_savep)
        ld a,l
        cp e
        jr nz,.go
        ld a,h
        cp d
        ret z
.go:    call r_item
        jr .l

; l_restall: every item back, last to first: the screen as it was before the drawer
l_restall:
        ld hl,(v_savep)
.l:     ld de,SAVE
        or a
        sbc hl,de
        ret z
        add hl,de
        ld de,-6
        add hl,de
        push hl
        call r_item
        pop hl
        jr .l

; r_item: HL = item -> its bytes written back, HL = the next item. A, C, IX lost.
r_item: ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld (ix+0),a
        inc hl
        ld a,(hl)
        bit 1,c
        jr z,.a
        ld (ix+1),a
.a:     inc hl
        ld a,(hl)
        bit 1,c
        jr z,.b
        bit 0,c
        jr z,.b
        ld (ix+2),a
.b:     inc hl
        ret

; ---- l_sprites: the entry's bands -> patterns in the back half, attributes in ATTR -----------------------------------
l_sprites:
        ld a,(v_nband)
        ld b,a
        ld iy,BANDS
sp_band:
        push bc
        ld a,(iy+4)
        ld (v_cw),a
        xor a
        ld (v_k0),a
sp_col: ld l,(iy+0)
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        ld de,CAP
        add hl,de
        ld a,(v_k0)
        ld e,a
        ld d,0
        add hl,de
        push hl
        pop ix                                  ; IX = the band's first line, this column's first byte
        ld a,(v_k0)
        inc a
        ld hl,v_cw
        cp (hl)
        sbc a,a
        ld (v_k1),a                             ; FF: a second byte in this sprite
        ld a,(v_pnum)
        ld e,a
        srl a
        ld d,a
        ld a,(v_pslot)
        add a,d
        or 0xC0
        ld (v_a3),a                             ; visible, 5-byte form, pattern slot
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        ld (v_a4),a                             ; 4-bit, N6
        ld a,e
        rrca
        and 0x80
        ld d,a
        ld a,(v_a3)
        and 0x3F
        or d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld b,(iy+1)
sp_row: ld d,(ix+0)
        ld a,(ix+3)
        or d
        cpl
        ld e,a
        call emit4
        ld a,(v_k1)
        or a
        jr z,sp_z4
        ld d,(ix+1)
        ld a,(ix+4)
        or d
        cpl
        ld e,a
        call emit4
        jr sp_rn
sp_z4:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
sp_rn:  ld de,6
        add ix,de
        djnz sp_row
        ld a,16
        sub (iy+1)
        jr z,sp_att
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
sp_zz:  out (0x5B),a
        djnz sp_zz
sp_att: ld a,(v_nspr)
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
        ld a,(v_pal)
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
        ld hl,v_pnum
        inc (hl)
        ld a,(v_k0)
        add a,2
        ld (v_k0),a
        ld hl,v_cw
        cp (hl)
        jp c,sp_col
        ld de,5
        add iy,de
        pop bc
        dec b
        jp nz,sp_band
        ret

; emit4: D = the byte over 0x00 (ink), E = NOT (over 0x00 OR over 0xFF) (mask holes) -> 4 pattern bytes
emit4:  ld h,high SPREAD
        ld l,e
        ld a,(hl)
        add a,a
        ld l,d
neg_ink:
        or (hl)
        out (0x5B),a
        inc h
        ld l,e
        ld a,(hl)
        add a,a
        ld l,d
        or (hl)
        out (0x5B),a
        inc h
        ld l,e
        ld a,(hl)
        add a,a
        ld l,d
        or (hl)
        out (0x5B),a
        inc h
        ld l,e
        ld a,(hl)
        add a,a
        ld l,d
        or (hl)
        out (0x5B),a
        ret

        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_commit.asm"
hcode_end:
        ASSERT hcode_end <= LADDR
        ASSERT HLIB_V_PACE + 26 <= STK - 0x100

; ---- setup, called once by the stub (stub bank, 0xD000) -------------------------------------------------------------
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        ld hl,pal
        ld b,6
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
pal:    db 0x11,COL_PLAYER,0x12,0x00,0x21,COL_BULLET,0x22,0x00,0x31,COL_OTHER,0x32,0x00
setup_end:

        SAVEBIN "ns_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "ns_hpage.bin",SPREAD,hcode_end-SPREAD
        SAVEBIN "ns_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

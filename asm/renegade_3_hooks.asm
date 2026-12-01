; Renegade III - The Final Chapter (Imagine, 1989, 128K): moving figures as hardware sprites.
;
; The game (games/renegade_3.md "Design") draws every figure masked into a screen-layout back buffer in
; bank 0 ($C000-$D3FF, char rows 0-19), saving the background under it on an undo stack ($BFC0 down),
; copies the buffer to the screen once a game update ($9C11, unrolled LDI / LDD), and restores the
; backgrounds at the top of the next update ($9887). Nothing else reads the buffer. This engine:
;  - e_copy (the CALL $9C11 at $87AD): builds the sprites from the draw list ($8E00) and the object
;    records ($8F00), then runs the game's own restore early, so the buffer holds scenery only, then
;    the game's copy: the ULA only ever gets scenery. The restore's registers and M1 count are kept;
;  - e_top (the CALL $9887 at $876D): the restore again unless e_copy already ran it (V_DONE), with the
;    registers and R it left;
;  - e_draw (the CALL $A155 at $9849, every draw pass): V_DONE off, so a draw that follows an early
;    restore (a life lost: the screen is set up again) gets its own restore;
;  - e_cls (the screen clear $A043): no sprites, cache emptied (zone data changes).
; Sprites: 16x16, 4-bit (1 = ink, black; 2 = body, the figure kind's colour by the palette offset),
; built at 28 MHz into pattern slots no sprite on show uses, then the attributes in draw order (later
; on top, as the game's own order), clip window = the play area.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

; ------------------------------------------------------------------ game addresses
G_LIST  EQU $8E00               ; draw order: record offsets, $FF = none
G_REC   EQU $8F00               ; object records, 32 bytes each
G_ZONE  EQU $A034
G_RESTORE EQU $9887
G_COPY  EQU $9C11
G_A155  EQU $A155
G_DEATH EQU $87B1               ; the operand of the loop's LD A,n at $87B0: non-zero = a life lost

; ------------------------------------------------------------------ the work page (slot 2 while a hook runs)
W_PAGE  EQU 25
SCR_PAGE EQU 10
TB0     EQU $4000               ; 4 tables: (mask OR graphic) -> 2 pixels of body (nibble 2) where the bit is 0
TG0     EQU $4400               ; 4 tables: graphic -> 2 pixels of ink (nibble 1)
STAMP   EQU $4800               ; per pattern slot: the commit that last used it
OWNER   EQU $4900               ; per pattern slot: cache entry + 1 (0 none)
ENT     EQU $4A00               ; 64 entries x 24 bytes
FIG     EQU $5000               ; 8 figures x 16 bytes
VARS    EQU $5100
COLR    EQU $5200               ; 5 zones x 128: ranges lo(2) hi(2) offset(1), $FF ends
STK     EQU $6000

NENT    EQU 64
ENT_SZ  EQU 24
E_USED  EQU 0                   ; the commit that last used it
E_VALID EQU 1
E_GFX   EQU 2
E_W     EQU 4
E_H     EQU 5
E_MIR   EQU 6
E_N     EQU 7
E_SLOT  EQU 8                   ; 16 slots

F_COL   EQU 0                   ; signed column
F_LINE  EQU 1                   ; signed line (2)
F_W     EQU 3
F_H     EQU 4
F_MIR   EQU 5
F_GFX   EQU 6                   ; 2
F_PAL   EQU 8                   ; palette offset << 4
F_ENT   EQU 9                   ; 2: entry address, 0 = not built
F_TW    EQU 11
F_TH    EQU 12

V_DONE  EQU VARS+0
V_SP    EQU VARS+1              ; 2
V_SPD   EQU VARS+3
HLIB_V_R EQU VARS+4             ; 3
V_MR    EQU VARS+7              ; the early restore's M1s (the original's CALL included)
V_RA    EQU VARS+8
V_ZONE  EQU VARS+9
V_FLUSH EQU VARS+10
V_CUR   EQU VARS+11
V_PREV  EQU VARS+12
V_NFIG  EQU VARS+13
V_SHOWN EQU VARS+14
V_SRING EQU VARS+15
V_ERING EQU VARS+16
V_EIDX  EQU VARS+17
V_DROP  EQU VARS+18
V_NSPR  EQU VARS+19
V_GIX   EQU VARS+20             ; the game's IX, IY, alternates at e_copy
V_GIY   EQU VARS+22
V_GAF2  EQU VARS+24
V_GBC2  EQU VARS+26
V_GDE2  EQU VARS+28
V_GHL2  EQU VARS+30
V_TAF   EQU VARS+32             ; the early restore's exit registers
V_TBC   EQU VARS+34
V_TDE   EQU VARS+36
V_THL   EQU VARS+38
V_TIX   EQU VARS+40
V_TIY   EQU VARS+42
V_TAF2  EQU VARS+44
V_TBC2  EQU VARS+46
V_TDE2  EQU VARS+48
V_THL2  EQU VARS+50
T_PTR   EQU VARS+52             ; tile upload: first row's first byte pair
T_STEP2 EQU VARS+54             ; to the second column: +2 or -2
T_STRIDE EQU VARS+56
T_ROWS  EQU VARS+58
T_C2    EQU VARS+59
T_MIR   EQU VARS+60
T_N     EQU VARS+61
V_FIGP  EQU VARS+62             ; 2
V_CUT   EQU VARS+64             ; figures dropped (no free slot), saturating
V_GSP   EQU VARS+65             ; 2: the game's SP for the copy
V_START EQU VARS+70             ; trainer: the zone a new game starts in (0 = the game's own, zone 1)
HLIB_V_PACE EQU VARS+80         ; 26 bytes, zero at start
HLIB_PACE_NL EQU 311            ; lines a frame, 128K timing
; The copy's time in the original, 1/16 lines (228 T a line): 99,800-104,300 T in JNext (probes at $87AD and $87B0),
; contention and the interrupts that land in it included (the window's wait absorbs those). games/renegade_3.md.
TGT_COPY EQU 7050
U_COMMIT EQU 8                  ; the commit's 3.5 MHz entry (HLIB_SPEED_IN, the register saves), 1/16 lines

; R (card patch.preserve-r): delta = original M1s - hook M1s before HLIB_R_IN - after its LD R,A.
; D_COPY = the original's M1s from the CALL $9C11 through the copy's RET Z (constant: the copy has no
; data-dependent path), mod 128. The constants below are the hook M1s (games/renegade_3.md "R").
D_COPY  EQU 65
E_COPY  EQU 21                  ; CALL, NEXTREG, HLIB_SPEED_IN, HLIB_R_IN
N_COPY  EQU 4                   ; LD A,(nn), NEXTREG, RET
E_SMALL EQU 6                   ; CALL, NEXTREG, HLIB_R_IN
N_RET   EQU 4                   ; LD A,(nn), NEXTREG, RET / JP
E_CLS   EQU 8                   ; CALL, two NEXTREGs, HLIB_R_IN
N_CLS   EQU 5                   ; LD A,(nn), NEXTREG, LD HL,nn, RET

        ORG $2000
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; ------------------------------------------------------------------ e_top ($876D: CALL $9887)
e_top:  nextreg $52,W_PAGE
        HLIB_R_IN
        push af
        ld a,(V_DONE)
        or a
        jr z,.run
        xor a
        ld (V_DONE),a
        ld a,(V_MR)             ; the restore's M1s, the original's CALL included
        sub E_SMALL+N_RET
        call hlib_r_set
        pop af
        exx
        ld bc,(V_TBC2)
        ld de,(V_TDE2)
        ld hl,(V_TAF2)
        push hl
        ld hl,(V_THL2)
        exx
        pop af
        ex af,af'
        ld ix,(V_TIX)
        ld iy,(V_TIY)
        ld bc,(V_TBC)
        ld de,(V_TDE)
        ld hl,(V_TAF)
        push hl
        pop af
        ld hl,(V_THL)
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        ret
.run:   ld a,1-(E_SMALL+N_RET)&$7F
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        jp G_RESTORE

; ------------------------------------------------------------------ e_draw ($9849: CALL $A155)
e_draw: nextreg $52,W_PAGE
        HLIB_R_IN
        push af
        xor a
        ld (V_DONE),a
        ld a,1-(E_SMALL+N_RET)&$7F
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        jp G_A155

; ------------------------------------------------------------------ e_cls ($A043: LD HL,$5AFF)
e_cls:  nextreg $15,0
        nextreg $52,W_PAGE
        HLIB_R_IN
        push af
        ld a,1
        ld (V_FLUSH),a
        ld a,1-(E_CLS+N_CLS)&$7F
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        ld hl,$5AFF
        ret

; ------------------------------------------------------------------ e_new ($65EB: LD HL,$A035, a new game)
; The trainer byte V_START (0 by default) becomes the zone the game starts in.
e_new:  nextreg $52,W_PAGE
        HLIB_R_IN
        push af
        ld a,(V_START)
        or a
        jr z,.n
        ld (G_ZONE),a
.n:     ld a,1-(E_SMALL+N_CLS)&$7F
        call hlib_r_set
        pop af
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        ld hl,$A035
        ret

; ------------------------------------------------------------------ e_copy ($87AD: CALL $9C11)
e_copy: nextreg $52,W_PAGE
        HLIB_SPEED_IN V_SPD
        HLIB_R_IN
        ld (V_SP),sp
        ld sp,STK
        ld (V_GIX),ix
        ld (V_GIY),iy
        ex af,af'
        push af
        ex af,af'
        pop hl
        ld (V_GAF2),hl
        exx
        ld (V_GBC2),bc
        ld (V_GDE2),de
        ld (V_GHL2),hl
        exx
        call hlib_debt_open             ; the commit's time goes to the debt, which the copy's window repays
        call commit
        ld a,U_COMMIT
        call hlib_debt_close
        ld a,(G_DEATH)                  ; a life lost (or the game over): after its copy the original leaves for
        or a                            ; $9661 and never runs the loop's restore, so neither does the build: its copy
        jr nz,e_late                    ; shows the composed buffer, whose figures the sprites cover exactly
        ; the game's restore, as the loop top would run it: C = 0 (the copy leaves BC = 0), its IY and
        ; alternates; at the caller's speed (it is the original's own time)
        ld a,(V_SPD)
        nextreg $07,a
        ld iy,(V_GIY)
        ld ix,(V_GIX)
        ld bc,0
        ld a,r
        ld (V_RA),a
e_rest: call G_RESTORE
        ld (V_THL),hl
        push af
        ld a,r
        ld hl,V_RA
        sub (hl)
        sub 5                   ; LD (nn),A, PUSH AF, LD A,R (2), LD (nn),HL after the CALL: the CALL stays
        and $7F
        ld (V_MR),a
        pop hl
        ld (V_TAF),hl
        ld (V_TBC),bc
        ld (V_TDE),de
        ld (V_TIX),ix
        ld (V_TIY),iy
        ex af,af'
        push af
        ex af,af'
        pop hl
        ld (V_TAF2),hl
        exx
        ld (V_TBC2),bc
        ld (V_TDE2),de
        ld (V_THL2),hl
        ld bc,(V_GBC2)          ; the game's alternates back for the copy
        ld de,(V_GDE2)
        ld hl,(V_GAF2)
        push hl
        ld hl,(V_GHL2)
        exx
        pop af
        ex af,af'
        ld a,1
        ld (V_DONE),a
e_late: call hlib_pace_open             ; the window: the copy at 28 MHz stands in for the original's copy
        ld iy,(V_GIY)
        ld ix,(V_GIX)
        nextreg $07,3
r_copy: ld a,D_COPY-E_COPY-N_COPY&$7F
        call hlib_r_set
        ; the copy at 28 MHz on the game's stack, the screen back in slot 2
        ld sp,(V_SP)
        nextreg $52,SCR_PAGE
        call G_COPY
        nextreg $52,W_PAGE
        ld (V_GSP),sp
        ld sp,STK
        push af
        push bc
        push de
        push hl
        ld a,(V_SPD)
        nextreg $07,a                   ; the caller's speed: the wait, and the interrupts in it, at its clock
        ld hl,TGT_COPY
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_GSP)
        HLIB_R_OUT
        nextreg $52,SCR_PAGE
        ret

; ------------------------------------------------------------------ commit (28 MHz, private stack)
; Builds the sprites of every figure the draw pass drew, in its order. AF BC DE HL IX lost.
commit: ld a,(V_CUR)
        ld (V_PREV),a
        inc a
        jr nz,.c1
        inc a
.c1:    ld (V_CUR),a
        ld a,(V_FLUSH)
        or a
        jr nz,.flush
        ld a,(G_ZONE)
        ld hl,V_ZONE
        cp (hl)
        jr z,.list
.flush: ld a,(G_ZONE)
        ld (V_ZONE),a
        xor a
        ld (V_FLUSH),a
        ld hl,ENT+E_VALID
        ld de,ENT_SZ
        ld b,NENT
.fl:    ld (hl),a
        add hl,de
        djnz .fl
.list:  ld hl,FIG
        ld (V_FIGP),hl
        xor a
        ld (V_NFIG),a
        ld hl,G_LIST
        ld b,8
.next:  ld a,l
        cp low G_LIST+$70       ; the list is $8E00-$8E6F (the restore walks it down from $8E6F)
        jr nc,.built
        ld a,(hl)
        inc l
        cp $FF
        jr z,.next
        push hl
        push bc
        ld ixh,high G_REC
        ld ixl,a
        bit 0,(ix+0)
        call nz,figure
        pop bc
        pop hl
        djnz .next
.built: call build              ; patterns for the figures not in the cache
        jp attrs

; figure: IX = an object record the draw pass draws. Adds it to FIG if any part is on the play area.
figure: ld a,(ix+4)             ; w
        or a
        ret z
        cp 9
        ret nc
        ld c,a
        ld a,(ix+3)             ; h
        or a
        ret z
        cp 65
        ret nc
        ld b,a
        ld a,(ix+6)
        sub 8                   ; column, signed
        ld e,a
        jp p,.right
        add a,c                 ; left: col + w > 0
        ret z
        ret m
        jr .vert
.right: cp 32
        ret nc
.vert:  ld a,(ix+5)             ; line: 0-$9F, $D8-$FF = -40..-1; $A0-$D7 not drawn
        ld l,a
        ld h,0
        cp $D8
        jr nc,.neg
        cp $A0
        ret nc
        jr .vis
.neg:   dec h
        add a,b                 ; line + h > 0
        ret z
        ret nc
.vis:   push hl
        ld hl,(V_FIGP)
        ld (hl),e               ; F_COL
        inc hl
        pop de
        ld (hl),e               ; F_LINE
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c               ; F_W
        inc hl
        ld (hl),b               ; F_H
        inc hl
        ld a,(ix+7)
        and 1
        ld (hl),a               ; F_MIR
        inc hl
        ld a,(ix+1)
        ld (hl),a               ; F_GFX
        inc hl
        ld a,(ix+2)
        ld (hl),a
        inc hl
        push hl
        ld e,(ix+1)
        ld d,(ix+2)
        call colour             ; A = palette offset << 4
        pop hl
        ld (hl),a               ; F_PAL
        inc hl
        ld (hl),0               ; F_ENT
        inc hl
        ld (hl),0
        inc hl
        ld a,c
        inc a
        srl a
        ld (hl),a               ; F_TW
        inc hl
        ld a,b
        add a,15
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (hl),a               ; F_TH
        ld hl,(V_FIGP)
        ld de,16
        add hl,de
        ld (V_FIGP),hl
        ld hl,V_NFIG
        inc (hl)
        ret

; colour: DE = graphic address -> A = palette offset << 4 from the zone's ranges (0 = none matched). BC kept.
colour: ld a,(G_ZONE)
        cp 5
        jr c,.z
        xor a
.z:     rrca                    ; zone * 128
        and $80
        ld l,a
        ld a,(G_ZONE)
        cp 5
        jr c,.z2
        xor a
.z2:    srl a
        add a,high COLR
        ld h,a
.r:     ld a,(hl)               ; lo low
        inc hl
        cp $FF
        jr nz,.r1
        ld a,(hl)
        cp $FF
        jr z,.none
.r1:    push bc
        ld c,a
        ld b,(hl)               ; BC = lo
        inc hl
        ld a,e
        sub c
        ld a,d
        sbc a,b                 ; DE - lo
        jr c,.no2
        ld a,(hl)
        inc hl
        sub e
        ld a,(hl)
        dec hl
        sbc a,d                 ; hi - DE
        jr c,.no2
        inc hl
        inc hl
        ld a,(hl)
        pop bc
        ret
.no2:   pop bc
        ld a,l
        and $F8
        ld l,a
        ld a,l
        add a,5
        jr .adv
.none:  xor a
        ret
.adv:   ; entries are 8 bytes (5 used): next entry
        ld a,l
        add a,8
        ld l,a
        jr .r

; build: every figure without a cache entry gets one, its patterns uploaded.
build:  ld a,(V_NFIG)
        or a
        ret z
        ld b,a
        ld ix,FIG
.f:     push bc
        call lookup             ; HL = entry or Z clear when none
        jr z,.hit
        call alloc_entry        ; HL = the new entry, V_EIDX
        jr c,.drop
        call fill               ; slots + patterns; C: no free slot
        jr c,.drop
.hit:   ld (ix+F_ENT),l
        ld (ix+F_ENT+1),h
        jr .n
.drop:  ld a,(V_CUT)
        inc a
        jr z,.n
        ld (V_CUT),a
.n:     ld de,16
        add ix,de
        pop bc
        djnz .f
        ret

; lookup: IX = figure -> Z and HL = a valid entry of the same graphic, size and mirror; its slots marked used.
lookup: ld hl,ENT
        ld b,NENT
.e:     push hl
        inc hl
        ld a,(hl)               ; valid
        or a
        jr z,.no
        inc hl
        ld a,(hl)
        cp (ix+F_GFX)
        jr nz,.no
        inc hl
        ld a,(hl)
        cp (ix+F_GFX+1)
        jr nz,.no
        inc hl
        ld a,(hl)
        cp (ix+F_W)
        jr nz,.no
        inc hl
        ld a,(hl)
        cp (ix+F_H)
        jr nz,.no
        inc hl
        ld a,(hl)
        cp (ix+F_MIR)
.lk_mir: jr nz,.no
        pop hl
        jp mark
.no:    pop hl
        ld de,ENT_SZ
        add hl,de
        djnz .e
        or 1                    ; NZ
        ret

; mark: HL = entry: used now, its slots stamped. -> Z, HL kept.
mark:   push hl
        ld a,(V_CUR)
        ld (hl),a               ; E_USED
        ld de,E_N
        add hl,de
        ld b,(hl)
        inc hl
        ld d,high STAMP
.m:     ld e,(hl)
        ld (de),a
        inc hl
        djnz .m
        pop hl
        xor a
        ret

; alloc_entry: -> HL = an entry no figure of this commit uses (its old content dropped), V_EIDX. NC.
alloc_entry:
        ld a,(V_ERING)
        ld b,NENT
.l:     inc a
        cp NENT
        jr c,.a1
        xor a
.a1:    ld c,a
        call ent_addr
        ld a,(V_CUR)
        cp (hl)
        ld a,c
        jr nz,.got
        djnz .l
        scf
        ret
.got:   ld (V_ERING),a
        ld (V_EIDX),a
        inc hl
        ld (hl),0               ; not valid until filled
        dec hl
        or a
        ret

; ent_addr: A = entry index -> HL = ENT + 24 A. DE lost.
ent_addr:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld de,ENT
        add hl,de
        ret

; fill: IX = figure, HL = its new entry: key, slots, patterns. C: no free slot (entry left invalid).
fill:   push hl
        ld a,(V_CUR)
        ld (hl),a               ; E_USED
        inc hl
        inc hl
        ld a,(ix+F_GFX)
        ld (hl),a
        inc hl
        ld a,(ix+F_GFX+1)
        ld (hl),a
        inc hl
        ld a,(ix+F_W)
        ld (hl),a
        inc hl
        ld a,(ix+F_H)
        ld (hl),a
        inc hl
        ld a,(ix+F_MIR)
        ld (hl),a
        inc hl
        ld a,(ix+F_TW)
        ld e,a
        ld a,(ix+F_TH)
        ld d,a
        xor a
.mul:   add a,e
        dec d
        jr nz,.mul
        ld (hl),a               ; E_N
        inc hl
        ld (V_FIGP),hl          ; (reused: the next slot byte to write)
        ; tiles row by row
        ld c,0                  ; ty
.ty:    ld b,0                  ; tx
.tx:    push bc
        call alloc_slot         ; A = slot
        jr c,.fail
        ld hl,(V_FIGP)
        ld (hl),a
        inc hl
        ld (V_FIGP),hl
        pop bc
        push bc
        IFDEF ENHANCED
        call tile_e             ; A = slot, B = tx, C = ty
        ELSE
        call tile               ; A = slot, B = tx, C = ty
        ENDIF
        pop bc
        inc b
        ld a,b
        cp (ix+F_TW)
        jr c,.tx
        inc c
        ld a,c
        cp (ix+F_TH)
        jr c,.ty
        pop hl
        inc hl
        ld (hl),1               ; valid
        dec hl
        or a
        ret
.fail:  pop bc
        pop hl
        scf
        ret

; alloc_slot: -> A = a pattern slot no shown sprite (this commit or the last) uses, stamped, owned by
; V_EIDX (its old owner dropped). C: none. BC kept.
alloc_slot:
        push bc
        ld a,(V_SRING)
        ld b,128
.l:     inc a
        and 127
        ld l,a
        ld h,high STAMP
        ld c,a
        ld a,(V_CUR)
        cp (hl)
        jr z,.busy
        ld a,(V_PREV)
        cp (hl)
        jr z,.busy
        ld a,(V_CUR)
        ld (hl),a
        ld a,c
        ld (V_SRING),a
        ld h,high OWNER
        ld a,(hl)
        or a
        jr z,.own
        dec a
        push hl
        call ent_addr
        inc hl
        ld (hl),0               ; the old owner is no longer valid
        pop hl
.own:   ld a,(V_EIDX)
        inc a
        ld (hl),a
        ld a,c
        pop bc
        or a
        ret
.busy:  ld a,c
        djnz .l
        pop bc
        scf
        ret

; tile: IX = figure, A = slot, B = tx, C = ty: converts the 16x16 piece and uploads it.
tile:   push bc
        ld e,a
        srl a
        bit 0,e
        jr z,.n6
        or $80
.n6:    ld bc,$303B
        out (c),a
        pop bc
        ; rows: min(16, h - 16 ty)
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a                  ; 16 ty
        ld a,(ix+F_H)
        sub d
        cp 16
        jr c,.r1
        ld a,16
.r1:    ld (T_ROWS),a
        ; stride 2w
        ld a,(ix+F_W)
        add a,a
        ld l,a
        ld h,0
        ld (T_STRIDE),hl
        ; first row pointer = gfx + 2w * 16 ty
        push bc
        ld hl,0
        ld a,d
        or a
        jr z,.p2
        ld de,(T_STRIDE)
.p1:    add hl,de
        dec a
        jr nz,.p1
.p2:    ld e,(ix+F_GFX)
        ld d,(ix+F_GFX+1)
        add hl,de
        pop bc
        ; columns: c1 = 2 tx (normal) or w - 1 - 2 tx (mirrored); c2 = c1 + 1 or c1 - 1, if 2 tx + 1 < w
        ld a,b
        add a,a
        ld e,a                  ; 2 tx
        inc a
        cp (ix+F_W)
        ld a,0
        jr nc,.c2
        inc a
.c2:    ld (T_C2),a
        ld a,(ix+F_MIR)
        ld (T_MIR),a
        or a
        jr nz,.mir
        ld a,e
        ld de,2
        jr .ptr
.mir:   ld a,(ix+F_W)
        dec a
        sub e
        ld de,-2
.ptr:   ld (T_STEP2),de
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld (T_PTR),hl
        ; the rows
        ex de,hl
        ld a,(T_ROWS)
        ld (T_N),a
.row:   push de
        call pr2
        ld a,(T_C2)
        or a
        jr z,.z4
        ld hl,(T_STEP2)
        add hl,de
        ex de,hl
        call pr2
        jr .rn
.z4:    xor a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
.rn:    pop de
        ld hl,(T_STRIDE)
        add hl,de
        ex de,hl
        ld hl,T_N
        dec (hl)
        jr nz,.row
        ld a,(T_ROWS)
        neg
        add a,16
        ret z
        ld b,a
        xor a
.zr:    out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        djnz .zr
        ret

; pr2: DE = a (mask, graphic) pair -> 4 pattern bytes (8 pixels), mirrored when T_MIR. DE kept; AF BC HL lost.
pr2:   ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        dec de
        ld b,a
        ld a,(T_MIR)
        or a
pr2_m:  jr z,.p
        ld a,c
        mirror a
        ld c,a
        ld a,b
        mirror a
        ld b,a
.p:     ld a,b
        or c
        ld c,a                  ; C = mask OR graphic, B = graphic
        ld h,high TB0
        ld l,c
        ld a,(hl)
        ld h,high TG0
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+1
        ld l,c
        ld a,(hl)
        ld h,high TG0+1
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+2
        ld l,c
        ld a,(hl)
        ld h,high TG0+2
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+3
        ld l,c
        ld a,(hl)
        ld h,high TG0+3
        ld l,b
        or (hl)
        out ($5B),a
        ret

; attrs: the attributes of every figure's tiles in draw order (later on top), the rest hidden, sprites on.
attrs:  ld bc,$303B
        xor a
        out (c),a
        ld (V_NSPR),a
        ld a,(V_NFIG)
        or a
        jp z,.hide
        ld b,a
        ld ix,FIG
.f:     push bc
        ld l,(ix+F_ENT)
        ld h,(ix+F_ENT+1)
        ld a,h
        or l
        jr z,.nf
        ld de,E_SLOT
        add hl,de               ; HL = slots
        ld c,0                  ; ty
.ty:    ld b,0                  ; tx
.tx:    push bc
        push hl
        ; Y = 32 + line + 16 ty (9 bits)
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld l,(ix+F_LINE)
        ld h,(ix+F_LINE+1)
        add hl,de
        ld de,32
        add hl,de
        push hl                 ; Y
        ; X = 32 + 8 col + 16 tx (9 bits)
        ld a,(ix+F_COL)
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,32
        add hl,de               ; X
        ld a,l
        out ($57),a             ; X low
        pop de                  ; Y
        ld a,e
        out ($57),a             ; Y low
        ld a,h
        and 1
        or (ix+F_PAL)
        out ($57),a             ; palette offset, X8
        pop hl
        ld a,(hl)               ; slot
        inc hl
        push hl
        ld c,a
        srl a
        or $C0
        out ($57),a             ; visible, 5th byte, N5-N0
        ld a,c
        rrca
        rrca
        and $40
        or $80
        ld c,a
        ld a,d
        and 1
        or c
        out ($57),a             ; 4-bit, N6, Y8
        ld hl,V_NSPR
        inc (hl)
        pop hl
        pop bc
        inc b
        ld a,b
        cp (ix+F_TW)
        jp c,.tx
        inc c
        ld a,c
        cp (ix+F_TH)
        jp c,.ty
.nf:    ld de,16
        add ix,de
        pop bc
        dec b
        jp nz,.f
.hide:  ld a,(V_NSPR)
        ld c,a
        ld a,(V_SHOWN)
        sub c
        jr z,.done
        jr c,.done
        ld b,a
        xor a
.h:     out ($57),a
        out ($57),a
        out ($57),a
        out ($57),a
        djnz .h
.done:  ld a,(V_NSPR)
        ld (V_SHOWN),a
        nextreg $15,1
        ret

; ------------------------------------------------------------------ boot
; boot_resume: the start-up tail jumps here with every register restored. The snapshot's bytes under the
; tail go back, then the game's own start ($6064, inside its interrupt routine, interrupts off).
TAIL    EQU $BC00
TAIL_N  EQU 64
boot_resume:
        nextreg $52,W_PAGE
        ld (V_SP),sp
        ld sp,STK
        push af
        push bc
        push de
        push hl
        ld hl,tail_bytes
        ld de,TAIL
        ld bc,TAIL_N
        ldir
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg $52,SCR_PAGE
        jp $6064
tail_bytes:                     ; filled by the builder from the start snapshot
        DS TAIL_N

        ASSERT $ < $3D00
hooks_end:
        IFNDEF ENHANCED
        SAVEBIN "r3_hooks.bin",$2000,$-$2000
        ENDIF

        ORG $3E00
regblock:
        DS 20
        ORG $3E40
rom_end:

        IFDEF ENHANCED
; ------------------------------------------------------------------ Enhanced colours (work page code, $5500)
; asm/renegade_3_enhanced.asm (games/renegade_3.md "Version 1.1"). The same hooks; fill calls tile_e, which
; runs from the work page because it maps the pen pages into slot 1 (NR $51) while it converts. A pen page
; holds 4 bytes a (mask, graphic) pair: pair A's 8 pens at $2000 + (2 A AND $1FFF), the page from PMAP by
; the zone row and A's 4K. The code patches its own operands (pr2e), so it lives in RAM. The builder fills TB0 with body masks ($F0 / $0F where mask OR graphic is 0),
; so a body pixel takes its pen; ink stays 1 (black), the rest 0. The interrupt routine reads only
; $0000-$00EF of the ROM, never slot 1 (its 7FFD writes put the ROM back there: pr2e).
PMAP    EQU $5500               ; 4 zone rows x 16 4Ks x 4: the pen page, its check byte's address and value
V_PZ    EQU VARS+110            ; 64 x the zone row
V_PIX   EQU VARS+111            ; the PMAP entry the copy is patched for ($FF: none)
V_PEN   EQU VARS+112            ; 4: the pair's pens
V_PHL   EQU VARS+116            ; 2: their address
        ORG $5600
wcode:
; tile_e: tile, with the body pixels in their painted pens. A commit with many new patterns can now run longer
; than a frame: the debt is read every tile, or the line count wraps unseen (hlib_debt_tick).
tile_e: push af
        push bc
        call hlib_debt_tick
        pop bc
        pop af
        push bc
        ld e,a
        srl a
        bit 0,e
        jr z,.n6
        or $80
.n6:    ld bc,$303B
        out (c),a
        ld a,(G_ZONE)           ; the zone row: zones 0-3, 4 as 3, above as 0 (colour's ranges alike)
        cp 4
        jr c,.zr0
        ld a,3
        jr z,.zr0
        xor a
.zr0:   rrca                    ; x 64
        rrca
        and $C0
        ld (V_PZ),a
        ld a,$FF
        ld (V_PIX),a
        pop bc
        ; rows: min(16, h - 16 ty)
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,a
        ld d,a                  ; 16 ty
        ld a,(ix+F_H)
        sub d
        cp 16
        jr c,.r1
        ld a,16
.r1:    ld (T_ROWS),a
        ld a,(ix+F_W)
        add a,a
        ld l,a
        ld h,0
        ld (T_STRIDE),hl
        push bc
        ld hl,0
        ld a,d
        or a
        jr z,.p2
        ld de,(T_STRIDE)
.p1:    add hl,de
        dec a
        jr nz,.p1
.p2:    ld e,(ix+F_GFX)
        ld d,(ix+F_GFX+1)
        add hl,de
        pop bc
        ld a,b
        add a,a
        ld e,a                  ; 2 tx
        inc a
        cp (ix+F_W)
        ld a,0
        jr nc,.c2
        inc a
.c2:    ld (T_C2),a
        ld a,(ix+F_MIR)
        ld (T_MIR),a
        or a
        jr nz,.mir
        ld a,e
        ld de,2
        jr .ptr
.mir:   ld a,(ix+F_W)
        dec a
        sub e
        ld de,-2
.ptr:   ld (T_STEP2),de
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld (T_PTR),hl
        ex de,hl
        ld a,(T_ROWS)
        ld (T_N),a
.row:   push de
        call pr2e
        ld a,(T_C2)
        or a
        jr z,.z4
        ld hl,(T_STEP2)
        add hl,de
        ex de,hl
        call pr2e
        jr .rn
.z4:    xor a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
.rn:    pop de
        ld hl,(T_STRIDE)
        add hl,de
        ex de,hl
        ld hl,T_N
        dec (hl)
        jr nz,.row
        nextreg $51,$FF         ; slot 1: the alt ROM (the hooks) again
        ld a,(T_ROWS)
        neg
        add a,16
        ret z
        ld b,a
        xor a
.zr:    out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        out ($5B),a
        djnz .zr
        ret

; pr2e: DE = a (mask, graphic) pair -> 4 pattern bytes (8 pixels), mirrored when T_MIR; a body pixel takes
; the pair's pen (mirrored: the pen bytes in reverse order, nibbles swapped). DE kept; AF BC HL lost.
; The game's interrupt routine writes 7FFD every frame, and an unlocked 7FFD write puts the ROM back in
; slots 0-1 (docs/NEXT_REGISTERS.md); interrupts stay on (a DI window loses them in JNext). So the page is
; mapped for every pair, its 4 pen bytes copied to V_PEN, then the page's check byte (one the ROM images
; do not hold there) read back: the ROM in its place means an interrupt came between, and the copy is
; made again.
pr2e:   ld a,d                  ; the PMAP entry of DE's 4K: row x 64 + 4K x 4
        swapnib
        and $0F
        add a,a
        add a,a
        ld hl,V_PZ
        or (hl)
        ld hl,V_PIX
        cp (hl)
        jr z,.same
        ld (hl),a               ; another page: its number, check address and byte into the copy below
        ld l,a
        ld h,high PMAP
        ld a,(hl)
        ld (pe_pg+3),a
        inc l
        ld a,(hl)
        ld (pe_chk+1),a
        inc l
        ld a,(hl)
        ld (pe_chk+2),a
        inc l
        ld a,(hl)
        ld (pe_val+1),a
.same:  push de
        ld a,e                  ; HL = $2000 + (2 DE AND $1FFF)
        add a,a
        ld l,a
        ld a,d
        adc a,a
        and $1F
        or $20
        ld h,a
        ld (V_PHL),hl
pe_map: ld de,V_PEN
pe_pg:  nextreg $51,0           ; the page (patched above)
        ldi
        ldi
        ldi
        ldi
pe_chk: ld a,($2000)            ; its check byte (patched)
pe_val: cp 0
        jr z,pe_ok
pe_retry:
        ld hl,(V_PHL)           ; an interrupt put the ROM back: again
        jr pe_map
pe_ok:  pop de
        ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        dec de
        ld b,a
        ld a,(T_MIR)
        or a
pr2e_m: jr nz,.m
        ld a,b
        or c
        ld c,a                  ; C = mask OR graphic, B = graphic
        ld h,high TB0
        ld l,c
        ld a,(V_PEN)
        and (hl)
        ld h,high TG0
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+1
        ld l,c
        ld a,(V_PEN+1)
        and (hl)
        ld h,high TG0+1
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+2
        ld l,c
        ld a,(V_PEN+2)
        and (hl)
        ld h,high TG0+2
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+3
        ld l,c
        ld a,(V_PEN+3)
        and (hl)
        ld h,high TG0+3
        ld l,b
        or (hl)
        out ($5B),a
        ret
.m:     ld a,c
        mirror a
        ld c,a
        ld a,b
        mirror a
        ld b,a
        or c
        ld c,a
        ld h,high TB0
        ld l,c
        ld a,(V_PEN+3)
        swapnib
        and (hl)
        ld h,high TG0
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+1
        ld l,c
        ld a,(V_PEN+2)
        swapnib
        and (hl)
        ld h,high TG0+1
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+2
        ld l,c
        ld a,(V_PEN+1)
        swapnib
        and (hl)
        ld h,high TG0+2
        ld l,b
        or (hl)
        out ($5B),a
        ld h,high TB0+3
        ld l,c
        ld a,(V_PEN)
        swapnib
        and (hl)
        ld h,high TG0+3
        ld l,b
        or (hl)
        out ($5B),a
        ret
        ASSERT $ < $5F00                ; the stack lives above
wcode_end:
        ENDIF

; ------------------------------------------------------------------ setup (stub bank, $D000)
        ORG $D000
setup:  nextreg $43,%00100000   ; sprite palette 0, auto-increment
        nextreg $40,0
        ld hl,palette
        ld b,0
.p:     ld a,(hl)
        nextreg $44,a
        inc hl
        ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .p
        nextreg $4B,0           ; 4-bit index 0 transparent
        nextreg $15,0
        nextreg $1C,2           ; sprite clip window: the play area (char rows 0-19)
        nextreg $19,0
        nextreg $19,255
        nextreg $19,0
        nextreg $19,159
        ld b,128
        xor a
.h:     nextreg $34,a
        nextreg $38,0
        inc a
        djnz .h
        ret
palette:                        ; 256 x 9-bit (two bytes), filled by the builder
        DS 512
setup_end:
        IFNDEF ENHANCED
        SAVEBIN "r3_setup.bin",setup,$-setup
        ENDIF

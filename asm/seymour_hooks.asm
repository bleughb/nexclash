; Seymour Goes to Hollywood (Code Masters, Big Red Software, 1991, 128K) - figures as hardware sprites.
; Facts and decisions: games/seymour.md. Module: nexclash/seymour.py (atlas, site table, verifier).
;
; The target is the packed TOSEC tape. The build starts at the tape loader's entry 0x80A4: the loader's LD-BYTES at
; 0x8000 jumps to t_feed, which copies each block from the player's tape (held in Next pages 32-40 by the .nxc), and
; the loader's last jump into the unpacked game (operand of LD HL,0xA980 at 0x816F) goes to t_inst, which puts a
; jump to t_inst2 into the game's entry code after its copy into place; t_inst2 checks and writes the game sites
; (table in the hook page).
; In play:
;   Seymour (masked TID-family plotter run by the IM 2 handler): t_plot at the plot 0x8FD5 shows his frame in bright
;     white from the atlas (his own detail black), the plot's ten screen writes and the eraser's six are NOPs; t_erase
;     at 0x9244 marks a pending hide, cleared by the plot that follows; t_isr (the handler's music call 0x88A3) hides
;     him when no plot followed.
;   Objects drawn by 0xB3FB: t_obj (its plot call 0xB431) runs the game's plot with the nine pixel writes NOPed and
;     shows the object in its own colour byte (XOR draws toggle); t_fill (0xB42C) skips the colour fill into the
;     screen attributes; t_objs (0xB1A5) keeps the room's scenery-only attribute buffer and t_acopy (0xB1A8) copies
;     that one to the screen (the game's own buffer, objects included, stays for its floor test); t_clear (0xA4A5,
;     the room clear's wipe) hides and frees every object.
;   Boxes and text: the game freezes Seymour (34943 = 0) and draws its speech bubbles character by character over
;     whatever is on the ULA, Seymour and the objects included (0x9D6F, then the text). t_char (the print routine
;     0xA091) takes each character's cell out of the figures shown under it: their patterns again from the atlas into
;     a shadow page, the pixels under the cell made transparent, uploaded over the pattern shown. A figure drawn
;     again is whole again (fig_show), as the game's next plot draws it over the box; the box's close redraws the
;     room (t_clear, the objects, the plot).
; Hook RAM: Next page HP at slot 3 (0x6000) while a hook runs (state, tables, the atlas index and the helpers at
; 0x7A00), the atlas page at slot 2 (0x4000) during an upload,
; both with interrupts off; slots 2 / 3 back to pages 10 / 11 after. 28 MHz inside, the caller's speed kept on the
; stack (card patch.restore-speed); IFF read twice (card patch.iff-safe-read). The game never reads R (no LD A,R in
; 94 episodes): R is not preserved.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

HP      EQU 25                  ; hook page (16K bank 12's upper half; the lower half is the alt ROM image)
PEND    EQU 0x6000              ; player hide pending (an erase not yet followed by a plot)
PHALF   EQU 0x6001              ; player pattern half shown
PSHOWN  EQU 0x6002              ; player shown
INSTALLED EQU 0x6003            ; 1 = the installer wrote the game sites
V_ENT   EQU 0x6004              ; fig_show: atlas entry
V_PAT   EQU 0x6006              ;   first 4-bit pattern
V_SPR   EQU 0x6007              ;   first sprite
V_PAL   EQU 0x6008              ;   palette offset << 4
V_X     EQU 0x6009              ;   origin x, screen pixels (signed 16)
V_Y     EQU 0x600B              ;   origin y
V_SLOT  EQU 0x600D              ; t_obj: slot entry (0 = none: the game draws on the ULA)
V_P     EQU 0x6066              ; fig_show loop: pattern, sprites left, rows, cols, row y, column x
V_LEFT  EQU 0x6067
V_NR    EQU 0x6060
V_NC    EQU 0x6061
V_RY    EQU 0x6062
V_CX    EQU 0x6064
OPT_ORIG EQU 0x60F0             ; .nxc options, one byte each (0 off): original graphics, infinite lives, energy
OPT_LIVES EQU 0x60F1
OPT_ENERGY EQU 0x60F2
OBJT    EQU 0x6010              ; 9 object slots x 8: ixl ixh frame mirror x y colour flags (7 used, 0 shown, 1 half)
NSLOT   EQU 9
SITES   EQU 0x6100              ; installer: DW addr / DB n / n original / n new ... DW 0
SAVEBUF EQU 0x6400              ; scenery-only attribute buffer (544 bytes)
ATLAS   EQU 0x6800              ; 8 bytes an entry: page, offset (0x0000-0x1FFF), patterns, cols, rows, dx, dy
OBJ_E   EQU 56                  ; first object entry (player: frame x 2 + mirror, 28 frames)
PSPR    EQU 122                 ; player sprites 122-127; patterns 108 + 6 x half
PPAT    EQU 108
FIG     EQU 0x6620              ; 10 figures (objects 0-8 by slot, Seymour 9) x 16: shown, atlas entry (2), first
                                ; pattern, x, y (screen, signed 16), cols, rows, shadows valid (bit k), number
NFIG    EQU 10
CH_X0   EQU 0x66C0              ; t_char: the cell the character covers, screen pixels (16 bit): x0, x1, y0, y1
CH_X1   EQU 0x66C2
CH_Y0   EQU 0x66C4
CH_Y1   EQU 0x66C6
C_CX    EQU 0x66C8              ;   the sprite cell's x, y; rows and columns left; pattern k; its pixels covered
C_CY    EQU 0x66CA
C_R     EQU 0x66CC
C_C     EQU 0x66CD
C_K     EQU 0x66CE
C_LX0   EQU 0x66CF
C_LX1   EQU 0x66D0
C_LY0   EQU 0x66D1
C_LY1   EQU 0x66D2
BOUNCE  EQU 0x6700              ; 128 bytes: a pattern on its way from the atlas page to the shadow page
SHP     EQU 26                  ; shadow page (bank 13): figure f pattern k at 0x4000 + 768 f + 128 k while mapped
PRINTCOL EQU 34935              ; the print position: column (4-pixel units), row; double-size text; 48K mode
PRINTROW EQU 34934
DOUBLE  EQU 34940
MODE48  EQU 35071
CLIPX   EQU 0xA4FC              ; the plotter's clip window: x min, x max (4-pixel units + 32), y min, y max
CLIPY   EQU 0xA4FE

FRAME   EQU 34950               ; player frame, X (4-pixel units), Y (row below the figure), flags (bit 7)
PX      EQU 34816
PY      EQU 34815
PFLAGS  EQU 34818
HIDEREQ EQU 34946               ; 0 = the plot draws
PDRAWN  EQU 34944
OFRAME  EQU 34846               ; object plot: frame, x (4-pixel units + 32), y, colour, mirror, XOR mode
OX      EQU 34848
OY      EQU 34847
OCOL    EQU 34842
OMIR    EQU 34843
OMODE   EQU 34844
ABASE   EQU 34853               ; colour fill target base (0x5800 screen, 0xA540 the attribute buffer)

        MACRO HK_IN                     ; registers kept, caller's IFF (P/V) and speed on the stack, 28 MHz, HP mapped
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x53,HP
        ENDM
        MACRO HK_OUT
        nextreg 0x53,11
        HLIB_SPEED_OUT_SP
        pop af
        HLIB_IFF_EI
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        ORG 0x386E
; ---- 0x8000 (the loader's LD-BYTES): HL = destination, DE = length ----------------------------------------
t_feed: push bc
        push hl
        push de
        ld a,d                  ; the block by its length
        ld b,32
        cp 5354 >> 8
        jr z,.k
        ld b,33
        cp 4883 >> 8
        jr z,.k
        ld b,34
        cp 32375 >> 8
        jr z,.k
        ld b,38
        cp 10191 >> 8
        jr z,.k
        ld b,40
.k:     ld a,b
        ex de,hl                ; HL = length, DE = destination
.pg:    nextreg 0x53,a          ; ED 92 53: page A at 0x6000 (NEXTREG reg,A)
        push af
        ld bc,0x2000
        or a
        sbc hl,bc
        jr c,.last
        jr z,.last
        push hl                 ; more than a page left
        ld hl,0x6000
        ldir
        pop hl
        pop af
        inc a
        jr .pg
.last:  add hl,bc
        ld b,h
        ld c,l
        ld hl,0x6000
        ldir
        pop af
        nextreg 0x53,11
        pop de                  ; what the game's routine leaves: IX past the data, DE 0, H 0, A 0, CP 1's flags,
        pop hl                  ; B, C, L as they came; AF' as the recording's; border 0; 32919 = 3
        push hl
        add hl,de
        push hl
        pop ix
        pop hl
        ld h,0
        ld de,0
        ex af,af'
        ld bc,0x0045
        push bc
        pop af
        ex af,af'
        xor a
        out (254),a
        ld a,3
        ld (32919),a
        ld bc,0x0093            ; A = 0, F = CP 1 on 0: S H N C
        push bc
        pop af
        pop bc
        ret

; ---- the loader's last jump (A = 0 after SUB A): the game's own entry code copies the game into place first
; (0x5F80 -> 0x5B00, 18,944 bytes, at 0xA9A7), so the sites go in after that: a JP into t_inst2 over its next
; instruction (XOR 255 / LD (35071),A at 0xA9AB), checked first; then the game
t_inst: push af
        push hl
        ld hl,0xA9AB
        ld a,(hl)
        cp 0xEE
        jr nz,.no
        inc hl
        ld a,(hl)
        cp 0xFF
        jr nz,.no
        inc hl
        ld a,(hl)
        cp 0x32
        jr nz,.no
        ld (hl),t_inst2 >> 8
        dec hl
        ld (hl),t_inst2 & 255
        dec hl
        ld (hl),0xC3
.no:    pop hl
        pop af
        jp 0xA980

; ---- 0xA9AB, after the game's copy into place: every game site checked, then written; XOR 255 / LD (35071),A
t_inst2:
        push af
        push bc
        push de
        push hl
        nextreg 0x53,HP
        ld a,(OPT_ORIG)
        or a
        jr nz,.out              ; the option "Original graphics": no site
        ld hl,SITES             ; first every original checked
.c:     call site
        jr z,.w
.cl:    ld a,(de)
        cp (hl)
        jr nz,.out              ; one differs: the game runs unpatched
        inc de
        inc hl
        djnz .cl
        add hl,bc               ; skip the new bytes (C = n)
        jr .c
.w:     ld hl,SITES
.w1:    call site
        jr z,.ok
        ld b,0
        add hl,bc               ; past the original bytes
        ldir                    ; the new bytes over the site
        jr .w1
.ok:    ld a,1
        ld (INSTALLED),a
.out:   ld a,(OPT_LIVES)        ; the cheats, each over its own original byte
        or a
        jr z,.e
        ld hl,0xABA3            ; DEC (HL) on the lives -> NOP
        ld a,(hl)
        cp 0x35
        jr nz,.e
        ld (hl),0
.e:     ld a,(OPT_ENERGY)
        or a
        jr z,.d
        ld hl,0xC24C            ; SUB B on the energy (bank 0) -> NOP
        ld a,(hl)
        cp 0x90
        jr nz,.d
        ld (hl),0
.d:     nextreg 0x53,11
        pop hl
        pop de
        pop bc
        pop af
        xor 255
        ld (35071),a
        jp 0xA9B0
; HL = entry -> DE = site, B = C = n, HL at the original bytes; Z = end of table
site:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld c,(hl)
        ld b,c
        inc hl
        ld a,1
        or a
        ret

; ---- 0x8FD5, the player plot (LD A,(34946) displaced) ------------------------------------------------------
t_plot: HK_IN
        call p_body
        HK_OUT
        ld a,(HIDEREQ)
        jp 0x8FD8

; ---- 0x9244, the player erase (LD A,255 / LD (34945),A displaced) -------------------------------------------
t_erase: HK_IN
        ld a,(PDRAWN)
        or a
        jr z,.n
        ld a,(PSHOWN)
.neg:
        ld (PEND),a
.n:     HK_OUT
        ld a,255
        ld (34945),a
        jp 0x9249

; ---- 0x88A3, the handler's music call (CALL 0x8A08): a pending hide happens here ---------------------------
t_isr:  HK_IN
        call i_body
.neg:
        HK_OUT
        jp 0x8A08

; ---- 0xB431, an object's plot (CALL 0xA20D) inside 0xB3FB, IX = the object --------------------------------
t_obj:  HK_IN
        call oslot              ; HL = slot entry or 0
        ld (V_SLOT),hl
        ld a,h
        or l
        jr nz,.go
        HK_OUT
        jp 0xA20D               ; no slot free: the game draws it on the ULA
.go:    HK_OUT
        push af
        xor a
.neg:
        ld (0xA366),a
        ld (0xA3F2),a
        ld (0xA3FA),a
        ld (0xA41F),a
        ld (0xA42D),a
        ld (0xA455),a
        ld (0xA45D),a
        ld (0xA48E),a
        ld (0xA49C),a
        pop af
        call 0xA20D
        push af
        ld a,0x77               ; LD (HL),A back at each
        ld (0xA366),a
        ld (0xA3F2),a
        ld (0xA3FA),a
        ld (0xA41F),a
        ld (0xA42D),a
        ld (0xA455),a
        ld (0xA45D),a
        ld (0xA48E),a
        ld (0xA49C),a
        pop af
        HK_IN
        call oshow
        HK_OUT
        ret

; ---- 0xB42C, an object's colour fill (CALL Z,0xA15D): none into the screen attributes ---------------------
t_fill: push af
        ld a,(ABASE+1)
        cp 0x5B
        jr nc,.k
        xor a
.neg:
        ld (0xA1FD),a
        pop af
        call 0xA15D
        push af
        ld a,0x77
        ld (0xA1FD),a
        pop af
        ret
.k:     pop af
        jp 0xA15D

; ---- 0xB1A5, the room's objects drawn (CALL 0xB0DC): the scenery-only attribute buffer kept first ----------
t_objs: HK_IN
        call hp_save
        HK_OUT
        jp 0xB0DC

; ---- 0xB1A8, the attribute copy (LD HL,0xA601 and its loop): the scenery-only buffer to the screen ---------
t_acopy: HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x53,HP
        call hp_copy
        nextreg 0x53,11
        HLIB_SPEED_OUT_SP
        pop af
        HLIB_IFF_EI
        ld a,(0xA81E)           ; the registers the game's loop leaves
        or 64
        ld b,a
        ld c,0x42
        push bc
        pop af
        ld bc,0
        ld hl,0xA821
        ld de,0x5AE1
        jp 0xB1C1

; ---- 0xA4A5, the room clear's wipe (JP 0xB2BD): every object hidden and freed ------------------------------
t_clear: HK_IN
        call hp_clear
        HK_OUT
        jp 0xB2BD

; ---- 0xA091, the print routine (PUSH AF / PUSH BC / PUSH DE displaced), A = the character: the cell it is about
; to cover taken out of the figures shown under it (the box and the text cover them on the ULA)
t_char: push af
        push bc
        push de
        push hl
        push ix
        ld e,a                  ; the character (DE kept above)
        HLIB_IFF_DI
        push af
        HLIB_SPEED_IN_SP
        nextreg 0x53,HP
.neg:
        call c_body
        HK_OUT
        push af
        push bc
        push de
        jp 0xA094
rom_end:

; ---- helpers in the hook page (run at 0x7A00 while it is mapped) -------------------------------------------
        ORG 0x7A00
hp_code:
p_body:
        ld a,(HIDEREQ)
        or a
        jr nz,.h
        ld a,(38860)
        cp 254
        jr z,.h
        ld a,(FRAME)
        ld l,a
        ld h,0
        add hl,hl
        ld a,(PFLAGS)
        rlca
        and 1
        or l
        ld l,a
        call entry
        ld a,(PHALF)
        xor 1
        ld (PHALF),a
        ld b,a
        add a,a
        add a,b
        add a,a
        add a,PPAT
        ld (V_PAT),a
        ld a,PSPR
        ld (V_SPR),a
        ld a,0xF0               ; bright white
        ld (V_PAL),a
        ld a,(PX)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld (V_X),hl
        ld a,(PY)
        ld l,a
        ld h,0
        ld (V_Y),hl
        call fig_show
        ld a,1
        jr .s
.h:     ld c,PSPR
        call fig_hide
        xor a
.s:     ld (PSHOWN),a
        xor a
        ld (PEND),a
        ret

i_body: ld a,(PEND)
        or a
        ret z
        ld c,PSPR
        call fig_hide
        xor a
        ld (PEND),a
        ld (PSHOWN),a
        ret
; slot of the object IX: its own, else a free one (marked used); HL = entry, or 0 when all nine are used
oslot:  ld hl,OBJT
        ld b,NSLOT
.f:     push hl
        pop de
        ld a,7
        add a,e
        ld e,a
        ld a,(de)
        bit 7,a
        jr z,.nx
        ld a,(hl)
        cp ixl
        jr nz,.nx
        inc hl
        ld a,(hl)
        dec hl
        cp ixh
        ret z
.nx:    ld de,8
        add hl,de
        djnz .f
        ld hl,OBJT
        ld b,NSLOT
.g:     push hl
        ld de,7
        add hl,de
        bit 7,(hl)
        jr nz,.u
        ld (hl),0x80
        pop hl
        ld a,ixl
        ld (hl),a
        inc hl
        ld a,ixh
        ld (hl),a
        dec hl
        ret
.u:     pop hl
        ld de,8
        add hl,de
        djnz .g
        ld hl,0
        ret

; show / toggle the object of slot V_SLOT: frame OFRAME, mirror OMIR, at OX, OY, colour OCOL; XOR draws toggle
oshow:  ld hl,(V_SLOT)
        push hl
        pop ix                  ; IX = slot entry (the caller's IX is on the stack)
        ld a,(OMIR)
        or a
        jr z,.m
        ld a,1
.m:     ld c,a
        ld a,(OMODE)
        or a
        jr z,.show
        bit 0,(ix+7)            ; XOR: the same picture shown -> hide it
        jr z,.show
        ld a,(OFRAME)
        cp (ix+2)
        jr nz,.show
        ld a,c
        cp (ix+3)
        jr nz,.show
        ld a,(OX)
        cp (ix+4)
        jr nz,.show
        ld a,(OY)
        cp (ix+5)
        jr nz,.show
        res 0,(ix+7)
        call sprbase
        jp fig_hide
.show:  ld a,(OFRAME)
        ld (ix+2),a
        ld (ix+3),c
        ld a,(OX)
        ld (ix+4),a
        ld a,(OY)
        ld (ix+5),a
        ld a,(OCOL)
        ld (ix+6),a
        ld a,(ix+7)
        xor 2
        or 1
        ld (ix+7),a
        ld l,(ix+2)             ; entry OBJ_E + frame x 2 + mirror
        ld h,0
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld de,OBJ_E
        add hl,de
        call entry
        call slotno             ; A = slot number
        ld b,a
        add a,a
        add a,b
        add a,a
        ld (V_SPR),a            ; 6 x slot
        add a,a                 ; 12 x slot
        bit 1,(ix+7)
        jr z,.p
        add a,6
.p:     ld (V_PAT),a
        ld a,(ix+6)             ; palette offset = ink + 8 x BRIGHT
        and 0x40
        rrca
        rrca
        rrca
        ld b,a
        ld a,(ix+6)
        and 7
        or b
        rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        ld a,(ix+4)
        sub 32
        ld l,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        ld (V_X),hl
        ld l,(ix+5)
        ld h,0
        ld (V_Y),hl
        jp fig_show

; A = slot number of the entry in IX; C = its first sprite (sprbase)
slotno: push ix
        pop hl
        ld de,-OBJT
        add hl,de
        ld a,l
        rrca
        rrca
        rrca
        ret
sprbase: call slotno
        ld b,a
        add a,a
        add a,b
        add a,a
        ld c,a
        ret

; HL = atlas index -> V_ENT
entry:  add hl,hl
        add hl,hl
        add hl,hl
        ld de,ATLAS
        add hl,de
        ld (V_ENT),hl
        ret

; the figure at V_ENT: patterns uploaded from V_PAT on, sprites V_SPR.. at V_X + dx + 16 c, V_Y + dy + 16 r
; (+32 border), palette V_PAL; the slot's other sprites of its six hidden
fig_show:
        ld ix,(V_ENT)
        call f_rec
        ld a,(ix+0)
        nextreg 0x52,a          ; the atlas page at 0x4000
        ld a,(V_PAT)
        ld c,a
        srl a
        bit 0,c
        jr z,.e
        or 0x80
.e:     ld bc,0x303B
        out (c),a
        ld l,(ix+1)
        ld a,(ix+2)
        or 0x40
        ld h,a
        ld d,(ix+3)             ; patterns (1-6)
        ld c,0x5B
.u:     ld b,128
        otir
        dec d
        jr nz,.u
        nextreg 0x52,10
        ld a,(V_SPR)
        ld bc,0x303B
        out (c),a
        ld a,(V_PAT)
        ld (V_P),a
        ld a,6
        ld (V_LEFT),a
        ld hl,(V_Y)
        ld a,(ix+7)
        call addsx
        ld bc,32
        add hl,bc
        ld (V_RY),hl
        ld a,(ix+5)
        ld (V_NR),a
.r:     ld hl,(V_X)
        ld a,(ix+6)
        call addsx
        ld bc,32
        add hl,bc
        ld (V_CX),hl
        ld a,(ix+4)
        ld (V_NC),a
.c:     ld hl,(V_CX)
        ld bc,(V_RY)
        ld a,(V_P)
        ld e,a
        call attr5
        ld hl,V_P
        inc (hl)
        ld hl,V_LEFT
        dec (hl)
        ld hl,(V_CX)
        ld bc,16
        add hl,bc
        ld (V_CX),hl
        ld hl,V_NC
        dec (hl)
        jr nz,.c
        ld hl,(V_RY)
        ld bc,16
        add hl,bc
        ld (V_RY),hl
        ld hl,V_NR
        dec (hl)
        jr nz,.r
        ld a,(V_LEFT)
        or a
        ret z
        ld d,a
.hz:    call hid5
        dec d
        jr nz,.hz
        ret
; HL += A (signed)
addsx:  ld c,a
        rlca
        sbc a,a
        ld b,a
        add hl,bc
        ret
; one visible sprite: HL = x, BC = y, E = 4-bit pattern, V_PAL
attr5:  ld a,l
        out (0x57),a
        ld a,c
        out (0x57),a
        ld a,(V_PAL)
        bit 0,h
        jr z,.x
        or 1
.x:     out (0x57),a
        ld a,e
        srl a
        or 0xC0
        out (0x57),a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        bit 0,b
        jr z,.y
        or 1
.y:     out (0x57),a
        ret
hid5:   xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        ld a,0x40
        out (0x57),a
        ld a,0x80
        out (0x57),a
        ret
; the six sprites from C hidden
fig_hide:
        push bc
        ld a,c
        call figno
        ld (hl),0               ; not shown
        pop bc
        ld a,c
        ld bc,0x303B
        out (c),a
        ld b,6
.h:     call hid5
        djnz .h
        ret

hp_save: ld hl,0xA601
        ld de,SAVEBUF
        ld bc,544
        ldir
        ret
hp_copy:
.neg:
        ld hl,SAVEBUF
        ld de,0x58C1
        ld c,17
.r:     ld b,30
.c:     ld a,(hl)
        or 64
        ld (de),a
        inc hl
        inc de
        djnz .c
        inc hl
        inc hl
        inc de
        inc de
        dec c
        jr nz,.r
        ret
hp_clear:
        ld ix,OBJT
        ld b,NSLOT
.o:     push bc
        ld (ix+7),0
        call sprbase
.neg:
        call fig_hide
        ld de,8
        add ix,de
        pop bc
        djnz .o
        ret

; A = a figure's first sprite (Seymour 122, object slot n 6 n) -> A = figure number, HL = its FIG entry
figno:  ld b,9
        cp PSPR
        jr z,.k
        ld b,0
.d:     sub 6
        jr c,.k
        inc b
        jr .d
.k:     ld a,b
        add a,a
        add a,a
        add a,a
        add a,a
        add a,FIG & 255
        ld l,a
        ld h,FIG >> 8
        ld a,b
        ret
; fig_show's figure (IX = its atlas entry) recorded: shown, entry, first pattern, first sprite's x / y, cols, rows;
; no shadow valid (its patterns are the atlas's again)
f_rec:  ld a,(V_SPR)
        call figno
        push hl
        ld de,11
        add hl,de
        ld (hl),a               ; number
        pop hl
        ld (hl),1
        inc hl
        ld de,(V_ENT)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(V_PAT)
        ld (hl),a
        inc hl
        push hl
        ld hl,(V_X)
        ld a,(ix+6)
        call addsx
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        push hl
        ld hl,(V_Y)
        ld a,(ix+7)
        call addsx
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(ix+4)
        ld (hl),a
        inc hl
        ld a,(ix+5)
        ld (hl),a
        inc hl
        ld (hl),0
        ret

; t_char: E = the character. Its cell as the plotter draws it (8 x 8; 16 x 16 for double-size text in 128K mode),
; clipped to the plotter's window, taken out of every figure shown under it
c_body: ld a,e
        cp 0x20
        ret c                   ; a control code draws nothing
        ld bc,0x0802            ; B = rows, C = columns (4-pixel units)
        cp 0x80
        jr nc,.sz               ; the box's own characters
        ld a,(MODE48)
        or a
        jr nz,.sz
        ld a,(DOUBLE)
        or a
        jr z,.sz
        ld bc,0x1004
.sz:    ld a,(PRINTCOL)         ; columns [ox, ox + C) within [x min, x max)
        add a,32
        ld l,a
        add a,c
        ld h,a
        ld de,(CLIPX)
        ld a,l
        cp e
        jr nc,.x0
        ld l,e
.x0:    ld a,h
        cp d
        jr c,.x1
        ld h,d
.x1:    ld a,l
        cp h
        ret nc
        ld a,l
        sub 32
        ld l,a
        ld a,h
        sub 32
        ld e,a
        ld h,0
        add hl,hl
        add hl,hl
        ld (CH_X0),hl
        ex de,hl
        ld h,0
        add hl,hl
        add hl,hl
        ld (CH_X1),hl
        ld a,(PRINTROW)         ; rows [y, y + B) within [y min, y max)
        ld e,a
        add a,b
        jr nc,.y
        ld a,255
.y:     ld d,a
        ld hl,(CLIPY)
        ld a,e
        cp l
        jr nc,.y0
        ld e,l
.y0:    ld a,d
        cp h
        jr c,.y1
        ld d,h
.y1:    ld a,e
        cp d
        ret nc
        ld l,e
        ld h,0
        ld (CH_Y0),hl
        ld l,d
        ld (CH_Y1),hl
        ld ix,FIG
        ld b,NFIG
.f:     push bc
        ld a,(ix+0)
        or a
        call nz,c_fig
        ld de,16
        add ix,de
        pop bc
        djnz .f
        nextreg 0x52,10
        ret
; IX = a figure shown: each of its sprite cells
c_fig:  ld l,(ix+6)
        ld h,(ix+7)
        ld (C_CY),hl
        xor a
        ld (C_K),a
        ld a,(ix+9)
        ld (C_R),a
.r:     ld l,(ix+4)
        ld h,(ix+5)
        ld (C_CX),hl
        ld a,(ix+8)
        ld (C_C),a
.c:     call c_cell
        ld hl,C_K
        inc (hl)
        ld hl,(C_CX)
        ld de,16
        add hl,de
        ld (C_CX),hl
        ld hl,C_C
        dec (hl)
        jr nz,.c
        ld hl,(C_CY)
        ld de,16
        add hl,de
        ld (C_CY),hl
        ld hl,C_R
        dec (hl)
        jr nz,.r
        ret
; the sprite cell at C_CX, C_CY (pattern C_K): the part under the character made transparent
c_cell: ld de,(C_CX)
        ld hl,(CH_X0)
        or a
        sbc hl,de
        call clamp
        ld (C_LX0),a
        ld hl,(CH_X1)
        or a
        sbc hl,de
        call clamp
        ld (C_LX1),a
        ld hl,C_LX0
        cp (hl)
        ret z
        ret c
        ld de,(C_CY)
        ld hl,(CH_Y0)
        or a
        sbc hl,de
        call clamp
        ld (C_LY0),a
        ld hl,(CH_Y1)
        or a
        sbc hl,de
        call clamp
        ld (C_LY1),a
        ld hl,C_LY0
        cp (hl)
        ret z
        ret c
        call c_shadow
        call c_mask
        jp c_upload
; HL (signed) -> A = HL limited to 0..16
clamp:  bit 7,h
        jr nz,.z
        ld a,h
        or a
        jr nz,.m
        ld a,l
        cp 17
        ret c
.m:     ld a,16
        ret
.z:     xor a
        ret
; -> HL = the shadow of pattern C_K of figure IX, the shadow page at 0x4000; the atlas's pattern first if not valid
c_shadow:
        ld a,(ix+11)
        ld b,a
        add a,a
        add a,b
        add a,0x40
        ld h,a                  ; 0x4000 + 768 f
        ld a,(C_K)
        ld c,a
        srl a
        add a,h
        ld h,a
        ld a,c
        rrca
        and 0x80
        ld l,a                  ; + 128 k
        ld b,c
        ld a,1
        inc b
.sh:    dec b
        jr z,.sv
        add a,a
        jr .sh
.sv:    ld c,a                  ; bit k
        and (ix+10)
        jr nz,.have
        ld a,(ix+10)
        or c
        ld (ix+10),a
        push hl
        ld l,(ix+1)
        ld h,(ix+2)
        ld a,(hl)
        nextreg 0x52,a          ; the atlas page at 0x4000
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        or 0x40
        ld d,a
        ex de,hl
        ld a,(C_K)
        ld b,a
        ld c,0
        srl b
        rr c
        add hl,bc
        ld de,BOUNCE
        ld bc,128
        ldir
        nextreg 0x52,SHP
        pop de
        push de
        ld hl,BOUNCE
        ld bc,128
        ldir
        pop hl
        ret
.have:  nextreg 0x52,SHP
        ret
; HL = a 4-bit pattern: the pixels C_LX0..C_LX1-1 of rows C_LY0..C_LY1-1 made 0 (transparent); HL kept
c_mask: ld a,(C_LY0)
        ld b,a
.my:    push hl
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,l
        ld l,a
        jr nc,$+3
        inc h
        ld a,(C_LX0)
        ld c,a
.mx:    push hl
        ld a,c
        srl a
        add a,l
        ld l,a
        jr nc,$+3
        inc h
        ld a,0x0F
        bit 0,c
        jr z,.e
        ld a,0xF0
.e:     and (hl)
        ld (hl),a
        pop hl
        inc c
        ld a,(C_LX1)
        cp c
        jr nz,.mx
        pop hl
        inc b
        ld a,(C_LY1)
        cp b
        jr nz,.my
        ret
; HL = the shadow: uploaded over pattern (first pattern + C_K), the one shown
c_upload:
        ld a,(C_K)
        add a,(ix+3)
        ld c,a
        srl a
        bit 0,c
        jr z,.e
        or 0x80
.e:     ld bc,0x303B
        out (c),a
        ld bc,0x805B
        otir
        ret
hp_end:

; ---- start-up, called once by the stub (3.5 MHz, interrupts off) ------------------------------------------
        ORG 0xD000
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off for the index
        ld hl,colours           ; offset n: index 1 = Spectrum colour n (BRIGHT n >= 8), index 2 = black
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        add a,2
        nextreg 0x40,a
        nextreg 0x41,0
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0          ; pixel value 0 transparent
        nextreg 0x1C,2          ; sprite clip window: the play area
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,48
        nextreg 0x19,183
        ld bc,0x303B
        xor a
        out (c),a
        ld d,128
.h:     ld b,5
        xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        ld a,0x40
        out (0x57),a
        ld a,0x80
        out (0x57),a
        dec d
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, over the ULA
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sey_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sey_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "sey_hp.bin",0x7A00,hp_end-0x7A00

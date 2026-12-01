; RoboCop (Ocean 1988, 128K) - every figure, shot and the hostage scenes' crosshair become 4-bit hardware
; sprites; scenery, HUD and text stay on the ULA. Facts and design: games/robocop.md.
;
; The game redraws its 4K back buffer (bank 0 0xF000-0xFFFF) every update from tiles, draws the figure parts
; (0x8B4F) and the shots (0x9AF2) into it with masks, then copies it to the screen (stack blit 0x94B1).
; Method - the game's own code runs unchanged, only where it writes changes:
;   plot / shot entry  MMU slot 7 = a scratch page while the plot runs (interrupts are off there in the
;                      original too): the figures land in a page nobody shows; the buffer keeps the scenery.
;   0x8B52 0x8D58 0x9B41  log each part (record, D, E, mirrored, dissolving, kind) and each shot.
;   0x720E / 0x7222    log the crosshair (vertical column, horizontal row) in the hostage scenes.
;   0x94B1 (the blit)  the commit: the log becomes sprites (pattern half not shown, one attribute burst).
;   0x61E0 0x6501 0x620B 0x62E7   level start, scene end, screen clear, reveal: every sprite hidden.
; Hook code: alt ROM image 0 (the game runs with ROM 0 selected and never reads the ROM). Hook state: page
; HPG mapped at MMU slot 2 (0x4000) only while a hook runs (the ISR never touches slot 2), back to page 10.
; R is set on every exit to what the original would leave (the game takes random numbers from R).
;
; Patch sites (original bytes verified by robocop.py):
;   0x8B52 7A 96 23        LD A,D/SUB (HL)/INC HL -> JP e_ls             part log (as stored)
;   0x8D58 7A 96 23        LD A,D/SUB (HL)/INC HL -> JP e_lm             part log (mirrored; also level code's JP)
;   0x8C0C F3 ED 73 9F 8C  DI / LD (0x8C9F),SP    -> JP e_pe / NOP NOP   (as stored)
;   0x8E25 F3 ED 73 9F 8C  DI / LD (0x8C9F),SP    -> JP e_pm / NOP NOP   (mirrored)
;   0x8C9E 31 xx xx        LD SP,nn (rewritten)   -> JP e_px             plot exit
;   0x9AF2 F3 ED 73 78 9B  DI / LD (0x9B78),SP    -> JP e_be / NOP NOP   shots
;   0x9B41 C1 41 CB 38     POP BC/LD B,C/SRL B    -> JP e_sh / NOP       one shot
;   0x9B77 31 xx xx        LD SP,nn (rewritten)   -> JP e_bx             shots exit
;   0x94B1 F3 21 2F 40     DI / LD HL,0x402F      -> JP e_cm / NOP       commit, then the blit at 28 MHz
;   0x857D 21 A1 94        LD HL,0x94A1           -> JP e_cx1            blit returned: pad to its time, speed back
;   0x61EF 3A CD 9C        LD A,(0x9CCD)          -> JP e_cx2            (the level start's blit)
;   0x61E0 21 FF EF        LD HL,0xEFFF           -> JP e_h1             level start (buffer fill)
;   0x6501 21 00 F0        LD HL,0xF000           -> JP e_h2             scene end (buffer fill)
;   0x620B 21 00 40        LD HL,0x4000           -> JP e_h3             screen clear
;   0x62E7 0E 00 16 01     LD C,0 / LD D,1        -> JP e_h4 / NOP       reveal (buffer to screen)
;   0x720E 01 10 C7        LD BC,0xC710           -> JP e_xv             crosshair, vertical (level code)
;   0x7222 3A 46 72        LD A,(0x7246)          -> JP e_xh             crosshair, horizontal (level code)

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"    ; macros only

HPG     EQU 26                  ; hook page, MMU slot 2 while a hook runs
SCRPG   EQU 27                  ; scratch page, MMU slot 7 while a plot runs
SPG     EQU 10                  ; the screen page (bank 5 low) = the game's slot 2
GPG7    EQU 1                   ; bank 0 high: the game's slot 7 at every plot (7FFD bank 0; robocop.py checks)
MAXP    EQU 24                  ; parts logged per update (the recording: 14)
MAXB    EQU 24                  ; shots logged per update (18 slots)
MAXS    EQU 128
MAXPAT  EQU 64                  ; 4-bit patterns in a half of pattern memory
INK     EQU 1                   ; palette indexes (slice 0): ink, the crosshair / shot slices use 1 and 2
PALX    EQU 1                   ; crosshair palette offset: 1 ink black, 2 the play area's paper
PALS    EQU 2                   ; shots palette offset: 1 and 2 = the shot colour
TN0     EQU 0x2000              ; conversion tables (Python fills them): index = mask nibble << 4 | data nibble ->
TN1     EQU 0x2100              ;   pixels 0-1 / 2-3 of the 4: 1 ink, 2 body, 0 transparent
TS0     EQU 0x2200              ; the same with body = 3 (skin): a figure's head rows
TS1     EQU 0x2300
PVERT   EQU 0x2400              ; crosshair patterns, 128 bytes each (Python): vertical, horizontal
PHORZ   EQU 0x2480

; ---- page H at 0x4000 ----
V_SPL   EQU 0x4000              ; game SP in e_log / e_cm / e_h*
V_SPP   EQU 0x4002              ; game SP across a plot (e_pe .. e_px)
V_NP    EQU 0x4004              ; parts logged
V_NB    EQU 0x4005              ; shots logged
V_XF    EQU 0x4006              ; crosshair: bit 0 vertical, bit 1 horizontal
V_XC    EQU 0x4007              ; vertical: buffer column (L at 0x720E)
V_XY    EQU 0x4008              ; horizontal: (0x7246)
V_R0    EQU 0x4009              ; R read at a hook's entry
V_RT    EQU 0x400A
V_THL   EQU 0x400B              ; 2 bytes
V_TSP   EQU 0x400D              ; 2 bytes
HLIB_V_DB EQU 0x4010            ; +0 back half's first slot, +1 sprites shown
V_RND   EQU 0x4012
V_PC    EQU 0x4013              ; patterns used this commit
V_NS    EQU 0x4014              ; sprites built this commit
V_SPT   EQU 0x4015              ; 2: next sprite table entry
V_DROP  EQU 0x4017              ; tiles dropped (no pattern / sprite left): counted, never in the recording
V_PBODY EQU 0x4018              ; player palette slice
V_PHR   EQU 0x4019              ; player head rows (upper part)
V_LBODY EQU 0x401A              ; level figures (0x744C, 0xAE82 callers) palette slice
; part being built
V_G     EQU 0x4020              ; 2: data (graphic + 2)
V_W     EQU 0x4022
V_B     EQU 0x4023
V_TOP   EQU 0x4024              ; signed top line
V_LEFT  EQU 0x4025              ; signed left column
V_FL    EQU 0x4026              ; bit 0 mirrored, bit 1 dissolving, bit 2 upper part
V_BODY  EQU 0x4027              ; body byte (index in both nibbles)
V_SKIN  EQU 0x4028              ; skin byte
V_HR    EQU 0x4029              ; head rows
V_TY    EQU 0x402A              ; tile row start r0
V_TX    EQU 0x402B              ; tile column start c0
V_SY    EQU 0x402C              ; tile y (signed line)
V_SX    EQU 0x402D              ; tile x (signed column)
V_ROW   EQU 0x402E              ; 2: row pointer
V_R     EQU 0x4030              ; current row
V_PAL   EQU 0x4031              ; palette offset << 4
V_PAP   EQU 0x4032              ; play area paper colour (8-bit RRRGGGBB) last written
V_UPD   EQU 0x4033              ; commits so far (pattern stamps)
V_K     EQU 0x4034              ; 4: a tile's cache key [graphic lo, hi, tile row << 4 | column, head rows << 2 | flags]
V_GR    EQU 0x4038              ; 2: the part's graphic
V_OE    EQU 0x403A              ; 2: column item offsets in even rows
V_OO    EQU 0x403C              ; 2: ... in odd rows
V_TP    EQU 0x403E              ; the row's table page
V_LL    EQU 0x403F              ; 1: the last part entry was logged
V_SPD   EQU 0x40A2              ; the speed the commit found
V_CMF   EQU 0x40A3              ; 1: a commit's window is open
V_DEBT  EQU 0x40A4              ; 2: sixteenths of a line the small hooks took since the last window
V_CPEND EQU 0x40A6              ; 1: a commit's attributes wait for the blit's return
V_IMGP  EQU 0x40A7              ; the part's painted image: its page (0 = none, the default colours)
V_IMGO  EQU 0x40A8              ; 2: its offset in the page
V_ITEM  EQU 0x40AA              ; 2: the graphics byte pair being converted
V_B4    EQU 0x40AC              ; 4: its default pattern bytes
V_NIMG  EQU 0x40B0              ; 1 = this build has painted images (Python), 0 = none: no lookups
V_IMGI  EQU 0x40B1              ; 2: the painted image's directory entry (its pattern cache key)
V_KS    EQU 0x40B3              ; the painted part's own slice << 4: its unpainted pixels' body colour
DIRPG   EQU 28                  ; image directory, at slot 7 for the lookup: 1024 x 8 bytes [level, graphic lo,
                                ;   hi, 0, page, offset lo, hi, 0], level 0xFF = empty (Python fills it)
V_LP    EQU 0x40A0              ; 2: its flags byte
KEYS    EQU 0x4A00              ; 128 x 4: each pattern's key (0xFF: none)
STAMP   EQU 0x4C00              ; 128: the update each pattern was last used
LOG     EQU 0x4100              ; parts: 8 bytes [record lo, hi, D, E, flags, body, head rows, 0]
BLOG    EQU 0x4200              ; shots: 4 bytes [E, D, SP lo, SP hi]
SPRTAB  EQU 0x4300              ; 128 x 5 attribute bytes
KTAB    EQU 0x4600              ; enemy type (IY+10) -> palette slice (Python)
HTAB    EQU 0x4700              ; enemy type -> head rows (Python)
PAPTAB  EQU 0x4800              ; attribute paper (with bright) 0-15 -> 8-bit colour (Python)
HSTK    EQU 0x5FF0

K_LOG   EQU 112
K_PE    EQU 119
K_PX    EQU 115
K_BE    EQU 119
K_BX    EQU 115
K_SH    EQU 120
K_XV    EQU 111
K_XH    EQU 111
K_HIDE  EQU 112
K_CM    EQU 113
K_CX    EQU 113
K_CX2   EQU 112
PACE_T  EQU 4021                ; the blit's own time, 0x94B1 to its return: 57,300 T = 4,021 sixteenths of a 228 T line
HLIB_DB_HALF EQU 32
HLIB_DB_SPR0 EQU 0

; DEBT k: k sixteenths of a line (this hook's 3.5 MHz time) owed: the next blit window waits that much less. A, F lost.
        MACRO DEBT k
        ld a,(V_DEBT)
        add a,k
        ld (V_DEBT),a
        ld a,(V_DEBT + 1)
        adc a,0
        ld (V_DEBT + 1),a
        ENDM

; R = (V_R0 & 0x80) | ((V_R0 + k) & 0x7F). A, F, L lost.
        MACRO R_SET k
        ld a,(V_R0)
        add a,k
        and 0x7F
        ld l,a
        ld a,(V_R0)
        and 0x80
        or l
        ld r,a
        ENDM

        ORG 0x2500

; ---- part log (0x8B52 as stored, 0x8D58 mirrored: LD A,D / SUB (HL) / INC HL, reached from 0x8B4F's JP C and
; directly from level code at 0x7451 / 0x7457 / 0x745F). Interrupts as found; the stack is page H's ----
e_ls:   nextreg 0x52,HPG
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push hl
        push de
        push bc
        ld e,0
        call log
        pop bc
        pop de
        DEBT 57
        R_SET K_LOG
        pop hl
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld a,d
        sub (hl)
        inc hl
        jp 0x8B55
e_lm:   nextreg 0x52,HPG
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push hl
        push de
        push bc
        ld e,1
        call log
        pop bc
        pop de
        DEBT 57
        R_SET K_LOG
        pop hl
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld a,d
        sub (hl)
        inc hl
        jp 0x8D5B

; log: E = 1 mirrored; the part's record HL, D, E on the H stack (pushed HL, DE). The game stack (V_SPL) holds
; the plot's return address. A, F, BC, DE, HL lost.
log:    xor a
        ld (V_LL),a
        ld a,(V_NP)
        cp MAXP
        ret nc
        ld a,1
        ld (V_LL),a
        ld a,(V_NP)
        inc a
        ld (V_NP),a
        dec a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,high LOG
        ld hl,(HSTK - 4)        ; the record (pushed HL)
        ld a,l
        ld (bc),a
        inc c
        ld a,h
        ld (bc),a
        inc c
        ld hl,(HSTK - 6)        ; pushed DE: L = E, H = D
        ld a,h
        ld (bc),a
        inc c
        ld a,l
        ld (bc),a
        inc c
        ld a,e
        or a
        jr nz,.mir
        ld a,(0x8C21)           ; dissolving: the plotter's patched jumps (0x9879)
        cp 0xAD
        jr .dis
.mir:   ld a,(0x8E3C)
        cp 0x02
.dis:   jr nz,.nd
        set 1,e
.nd:    ld hl,(V_SPL)           ; the caller: the return address on the game stack
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld d,0                  ; D = head rows
        ld a,h
        cp 0x89
        jr nz,.nopl
        ld a,l
        cp 0x1E
        jr nz,.plo
        set 2,e                 ; player, upper part
        ld a,(V_PHR)
        ld d,a
.plo:   ld a,(V_PBODY)
        jr .st
.nopl:  cp 0x87
        jr nz,.lev
        ld a,l
        cp 0x6A
        jr z,.eu
        cp 0x84
        jr nz,.lev
        ld a,(iy+10)            ; enemy legs
        jr .ek
.eu:    set 2,e                 ; enemy, upper part
        ld a,(iy+10)
        ld l,a
        ld h,high HTAB
        ld d,(hl)
.ek:    ld l,a
        ld h,high KTAB
        ld a,(hl)
        jr .st
.lev:   ld a,h                  ; 0x8513: the player's third part (JP from 0x8943)
        cp 0x85
        jr nz,.lv2
        ld a,l
        cp 0x13
        jr z,.plo
.lv2:   ld a,(V_LBODY)
.st:    ld h,a
        ld (V_LP),bc            ; the entry's flags byte (e_pe / e_pm may mark it not drawn)
        ld a,e
        ld (bc),a
        inc c
        ld a,h
        ld (bc),a
        inc c
        ld a,d
        ld (bc),a
        ret

; ---- plot entry (0x8C0C as stored, 0x8E25 mirrored): DI, scratch page at slot 7. A, F free ----
e_pe:   di
        nextreg 0x52,HPG
        ld (V_SPP),sp
        ld a,r
        ld (V_R0),a
        nextreg 0x57,SCRPG
        ld (V_THL),hl
        ld a,(0x8C21)           ; dissolving (0x8CAD) with C >= 8: the game draws nothing (0x8CB6)
        cp 0xAD
        jr nz,.go
        ld a,c
        cp 8
        jr c,.go
        ld a,(V_LL)             ; the part just logged: not drawn
        or a
        jr z,.go
        ld hl,(V_LP)
        set 3,(hl)
.go:    DEBT 32
        R_SET K_PE
        ld hl,(V_THL)
        nextreg 0x52,SPG
        jp 0x8C11
e_pm:   di
        nextreg 0x52,HPG
        ld (V_SPP),sp
        ld a,r
        ld (V_R0),a
        nextreg 0x57,SCRPG
        ld (V_THL),hl
        ld a,(0x8E3C)           ; dissolving (0x8D02) with C' - 1 >= 7: the game draws nothing (0x8D06)
        cp 0x02
        jr nz,.go
        exx
        ld a,c
        exx
        dec a
        cp 7
        jr c,.go
        ld a,(V_LL)             ; the part just logged: not drawn
        or a
        jr z,.go
        ld hl,(V_LP)
        set 3,(hl)
.go:    DEBT 32
        R_SET K_PE
        ld hl,(V_THL)
        nextreg 0x52,SPG
        jp 0x8E2A

; ---- plot exit (0x8C9E: LD SP,nn / RET): the game's page back at slot 7 ----
e_px:   nextreg 0x52,HPG
        ld sp,HSTK
        push af
        push hl
        ld a,r
        ld (V_R0),a
        nextreg 0x57,GPG7
        R_SET K_PX
        pop hl
        pop af
        ld sp,(V_SPP)
        nextreg 0x52,SPG
        ret

; ---- shots entry (0x9AF2) / exit (0x9B77): as the plot ----
e_be:   di
        nextreg 0x52,HPG
        ld (V_SPP),sp
        ld a,r
        ld (V_R0),a
        nextreg 0x57,SCRPG
        ld (V_THL),hl
        DEBT 29
        R_SET K_BE
        ld hl,(V_THL)
        nextreg 0x52,SPG
        jp 0x9AF7
e_bx:   nextreg 0x52,HPG
        ld sp,HSTK
        push af
        push hl
        ld a,r
        ld (V_R0),a
        nextreg 0x57,GPG7
        R_SET K_BX
        pop hl
        pop af
        ld sp,(V_SPP)
        nextreg 0x52,SPG
        ret

; ---- one shot (0x9B41): SP = its graphic, DE = its buffer address; A, F, BC, HL free, no stack ----
e_sh:   nextreg 0x52,HPG
        ld a,r
        ld (V_R0),a
        ld (V_TSP),sp
        ld a,(V_NB)
        cp MAXB
        jr nc,.full
        inc a
        ld (V_NB),a
        dec a
        add a,a
        add a,a
        ld l,a
        ld h,high BLOG
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld bc,(V_TSP)
        ld (hl),c
        inc l
        ld (hl),b
        DEBT 17
.full:  R_SET K_SH
        nextreg 0x52,SPG
        pop bc
        ld b,c
        srl b
        jp 0x9B45

; ---- crosshair (level code of the two hostage scenes) ----
e_xv:   nextreg 0x52,HPG        ; 0x720E LD BC,0xC710: L = the column
        ld (V_TSP),sp
        ld sp,HSTK
        push af
        push hl
        ld a,r
        ld (V_R0),a
        ld a,l
        ld (V_XC),a
        ld a,(V_XF)
        or 1
        ld (V_XF),a
        DEBT 21
        R_SET K_XV
        pop hl
        pop af
        ld sp,(V_TSP)
        nextreg 0x52,SPG
        ld bc,0xC710
        jp 0x7211
e_xh:   nextreg 0x52,HPG        ; 0x7222 LD A,(0x7246)
        ld (V_TSP),sp
        ld sp,HSTK
        push af
        push hl
        ld a,r
        ld (V_R0),a
        ld a,(0x7246)
        ld (V_XY),a
        ld a,(V_XF)
        or 2
        ld (V_XF),a
        DEBT 21
        R_SET K_XH
        pop hl
        pop af
        ld sp,(V_TSP)
        nextreg 0x52,SPG
        ld a,(0x7246)
        jp 0x7225

; ---- hide hooks: every sprite off, the log emptied. Interrupts as found ----
        MACRO HIDEHOOK
        nextreg 0x52,HPG
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push bc
        push de
        push hl
        call hideall
        pop hl
        pop de
        pop bc
        ld (V_THL),hl
        R_SET K_HIDE
        ld hl,(V_THL)
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ENDM
e_h1:   HIDEHOOK
        ld hl,0xEFFF
        jp 0x61E3
e_h2:   HIDEHOOK
        ld hl,0xF000
        jp 0x6504
e_h3:   HIDEHOOK
        ld hl,0x4000
        jp 0x620E
e_h4:   HIDEHOOK
        ld c,0
        ld d,1
        jp 0x62EB

hideall:xor a
        ld (V_CPEND),a
        ld (V_NP),a
        ld (V_NB),a
        ld (V_XF),a
        ld hl,KEYS              ; a level change may put other graphics at the same addresses: the cache emptied
        ld de,KEYS + 1
        ld bc,128 * 4 - 1
        ld (hl),0xFF
        ldir
        call hlib_commit        ; A = 0: nothing shown, every sprite shown last time off
        ret

; ---- commit (0x94B1, the blit): the log -> sprites, then DI / LD HL,0x402F and the blit ----
e_cm:   di
        nextreg 0x52,HPG
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push bc
        push de
        push hl
        push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        HLIB_SPEED_IN V_SPD             ; 28 MHz until the blit returns (e_cx): the speed it found latched
        ld a,1
        ld (V_CMF),a
        call hlib_pace_open             ; the window: commit + blit, padded to the blit's own time at e_cx
        call build
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        R_SET K_CM
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld hl,0x402F
        jp 0x94B5

; ---- the blit's return (0x857D main loop, 0x61EF level start): wait out the blit's own time, speed back ----
e_cx1:  nextreg 0x52,HPG                ; 0x857D LD HL,0x94A1
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push bc
        push de
        push hl
        call pace
        pop hl
        pop de
        pop bc
        R_SET K_CX
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld hl,0x94A1
        jp 0x8580
e_cx2:  nextreg 0x52,HPG                ; 0x61EF LD A,(0x9CCD)
        ld (V_SPL),sp
        ld sp,HSTK
        push af
        ld a,r
        ld (V_R0),a
        push bc
        push de
        push hl
        call pace
        pop hl
        pop de
        pop bc
        ld (V_THL),hl
        R_SET K_CX2
        ld hl,(V_THL)
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld a,(0x9CCD)
        jp 0x61F2
pace:   ld a,(V_CPEND)          ; the commit's attributes, in one burst, right after the game's blit
        or a
        jr z,.nc
        xor a
        ld (V_CPEND),a
        ld hl,SPRTAB
        ld a,(V_NS)
        call hlib_commit
.nc:    ld a,(V_CMF)
        or a
        ret z
        xor a
        ld (V_CMF),a
        ld hl,PACE_T            ; less the 3.5 MHz time the other hooks took since the last window
        ld de,(V_DEBT)
        or a
        sbc hl,de
        jr nc,.ok
        ld hl,0
.ok:    ld de,0
        ld (V_DEBT),de
        ld a,(V_SPD)
        call hlib_pace_wait
        ld a,(V_SPD)
        nextreg 0x07,a                  ; the caller's speed back (latched at the commit)
        ret

build:  ld hl,V_UPD             ; this update's stamp: patterns used now or shown now are never overwritten
        inc (hl)
        xor a
        ld (V_NS),a
        ld hl,SPRTAB
        ld (V_SPT),hl
        ld a,(V_NP)             ; the figure parts, in plot order (later on top)
        or a
        jr z,.shots
        ld b,a
        ld hl,LOG
.parts: push bc
        push hl
        call part
        pop hl
        ld bc,8
        add hl,bc
        pop bc
        djnz .parts
.shots: ld a,(V_NB)
        or a
        jr z,.cross
        ld b,a
        ld hl,BLOG
.sh:    push bc
        push hl
        call shot
        pop hl
        ld bc,4
        add hl,bc
        pop bc
        djnz .sh
.cross: ld a,(V_XF)             ; the crosshair last: on top of every figure
        or a
        call nz,cross
        xor a
        ld (V_NP),a
        ld (V_NB),a
        ld (V_XF),a
        inc a
        ld (V_CPEND),a          ; the attribute burst waits for the blit's return (e_cx): the new sprites
        ret                     ; then switch with the screen the blit has just drawn

; part: HL = log entry [record lo, hi, D, E, flags, palette slice, head rows] -> its 16x16 tiles
part:   ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = record [y off][x off][graphic]
        inc hl
        ld b,(hl)               ; B = D (y)
        inc hl
        ld c,(hl)               ; C = E (x)
        inc hl
        ld a,(hl)
        ld (V_FL),a
        bit 3,a
        ret nz                  ; dissolving where the game draws nothing
        inc hl
        ld a,(hl)               ; palette slice
        inc hl
        rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        ld a,(V_FL)
        and 4
        jr z,.nh
        ld a,(hl)               ; head rows (upper parts only)
.nh:    ld (V_HR),a
        ex de,hl                ; HL = record
        ld a,b
        sub (hl)                ; top = D - y off
        cp 0x80
        jr c,.tp
        and 0xFE                ; above the buffer: the game skips an even number of rows (0x8B67)
.tp:    ld (V_TOP),a
        inc hl
        ld a,(V_FL)
        rrca
        ld a,c
        jr c,.mx
        sub (hl)                ; as stored: left column = E - x off + 1
        inc a
        jr .lx
.mx:    add a,(hl)              ; mirrored: right column = E + x off + 1
        inc a
.lx:    ld (V_LEFT),a
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; HL = graphic [rows][width bytes] (mask, data) pairs
        ld (V_GR),hl
        ld a,(hl)
        ld (V_B),a
        inc hl
        ld a,(hl)
        ld (V_W),a
        inc hl
        ld (V_G),hl
        call imgfind
        ld a,(V_FL)
        rrca
        jr nc,tiles
        ld a,(V_W)              ; mirrored: leftmost column = right - (W - 1)
        dec a
        ld b,a
        ld a,(V_LEFT)
        sub b
        ld (V_LEFT),a
; tiles: every 16x16 tile of the part that reaches lines 0-127, columns 1-27
tiles:  xor a
        ld (V_TY),a
.ty:    ld a,(V_TOP)
        ld hl,V_TY
        add a,(hl)
        ld (V_SY),a
        cp 0x80
        jr c,.yok
        cp 0xF1
        jr c,.yn                ; wholly above line 0, or at line 128 and below
.yok:   xor a
        ld (V_TX),a
.tx:    ld a,(V_LEFT)
        ld hl,V_TX
        add a,(hl)
        ld (V_SX),a
        cp 28
        jr nc,.xn               ; columns x, x+1: none of 1-27
        call tile
.xn:    ld a,(V_TX)
        add a,2
        ld (V_TX),a
        ld hl,V_W
        cp (hl)
        jr c,.tx
.yn:    ld a,(V_TY)
        add a,16
        ld (V_TY),a
        ld hl,V_B
        cp (hl)
        jr c,.ty
        ret

; tile: the tile's pattern from the cache (key: graphic, tile row and column, mirrored, head rows) or built,
; then its sprite at (V_SX, V_SY). Dissolving tiles are built every time (the static changes).
tile:   ld hl,(V_GR)
        ld a,(V_IMGP)
        or a
        jr z,.k0
        ld hl,(V_IMGI)          ; painted: the image's entry instead of the graphic (a kind's own painting)
.k0:    ld (V_K),hl
        ld a,(V_TY)
        and 0xF0
        ld b,a
        ld a,(V_TX)
        rrca
        and 0x0F
        or b
        ld (V_K + 2),a          ; tile row << 4 | tile column
        ld a,(V_FL)
        and 3                   ; mirrored, dissolving
        ld b,a
        ld a,(V_HR)
        rlca
        rlca
        or b
        ld b,a
        ld a,(V_IMGP)
        or a
        ld a,b
        jr z,.k1
        or 0x80                 ; painted
.k1:    ld (V_K + 3),a          ; painted << 7 | head rows << 2 | flags
        ld a,(V_FL)
        and 2
        jr nz,.build            ; dissolving: no cache
        call lookup
        jr c,.build
        jp emit
.build: call alloc
        ret c
        push de
        call pattern
        pop de
        jp emit

; lookup: the key V_K in the cache -> E = pattern number (stamped this update), carry = not there
lookup: call khash
        ld b,8                  ; probes
.p:     push hl
        ld de,V_K
        ld c,4
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc de
        inc hl
        dec c
        jr nz,.c
        pop hl
        ld a,l                  ; found: number = (HL - KEYS) / 4
        sub low KEYS
        ld e,a
        ld a,h
        sbc a,high KEYS
        rra
        rr e
        rra
        rr e                    ; E = slot index 0-127
        call stamp
        or a
        ret
.no:    pop hl
        call knext
        djnz .p
        scf
        ret

; khash: HL = the key's first probe (KEYS + 4 x ((g lo ^ g hi ^ tile) & 127))
khash:  ld a,(V_K)
        ld hl,V_K + 1
        xor (hl)
        inc hl
        xor (hl)
        inc hl
        xor (hl)
        and 127
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,KEYS
        add hl,de
        ret
knext:  ld de,4                 ; the next probe, wrapping inside the table
        add hl,de
        ld a,h
        cp high (KEYS + 512)
        ret c
        ld hl,KEYS
        ret

; stamp: E = pattern number -> used this update
stamp:  ld hl,STAMP
        ld a,e
        add a,l
        ld l,a
        ld a,(V_UPD)
        ld (hl),a
        ret

; alloc: a pattern neither shown now nor used this update, its key written, selected for upload.
; -> E = pattern number; carry = none left (the tile is dropped, counted in V_DROP)
alloc:  ld a,(V_NS)
        cp MAXS
        jr nc,.no
        call khash              ; start at the key's home, then every slot once
        ld a,l
        sub low KEYS
        ld e,a
        ld a,h
        sbc a,high KEYS
        rra
        rr e
        rra
        rr e
        ld b,128
.f:     ld hl,STAMP
        ld a,e
        add a,l
        ld l,a
        ld a,(V_UPD)
        sub (hl)
        cp 2
        jr nc,.ok               ; last used two or more updates ago
        ld a,e
        inc a
        and 127
        ld e,a
        djnz .f
.no:    ld hl,V_DROP
        inc (hl)
        scf
        ret
.ok:    ld a,(V_UPD)
        ld (hl),a               ; stamped this update
        ld a,(V_FL)
        and 2
        ld a,e                  ; its key (a dissolving tile's: 0xFF, never matched)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,KEYS
        add hl,bc
        jr z,.key
        ld (hl),0xFF
        inc hl
        ld (hl),0xFF
        inc hl
        ld (hl),0xFF
        inc hl
        ld (hl),0xFF
        jr .sel
.key:   ld bc,(V_K)
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld bc,(V_K + 2)
        ld (hl),c
        inc hl
        ld (hl),b
.sel:   ld a,e                  ; 0x303B: slot = number / 2, bit 7 = its second 128 bytes
        srl a
        ld d,a
        ld a,e
        and 1
        rrca
        or d
        ld bc,0x303B
        out (c),a
        or a
        ret

; emit: the attributes of a sprite showing pattern E at column V_SX, line V_SY (palette V_PAL)
emit:   ld hl,(V_SPT)
        ld a,(V_SX)
        add a,a
        add a,a
        add a,a
        add a,32
        ld (hl),a               ; X = 8 x + 32 (columns 0-27: no bit 8)
        inc hl
        ld a,(V_SY)
        add a,40
        ld (hl),a               ; Y = line + 8 + 32 (lines -15..127)
        inc hl
        ld a,(V_PAL)
        ld (hl),a
        inc hl
        ld a,e
        srl a
        or 0xC0                 ; visible, 5-byte form, pattern slot
        ld (hl),a
        inc hl
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit, N6 = the 128-byte half
        ld (hl),a
        inc hl
        ld (V_SPT),hl
        ld hl,V_NS
        inc (hl)
        ret

; pattern: rows V_TY.. (16), columns V_TX, V_TX + 1 -> 128 bytes to port 0x5B
pattern:ld a,(V_IMGP)           ; a painted image: its page at slot 7 for this tile (the buffer is not read here)
        or a
        jr z,.p0
        nextreg 0x57,a
.p0:    ld a,(V_W)              ; the two columns' item offsets in even and odd rows (0xFF: past the part)
        ld b,a
        ld a,(V_TX)
        call coloff
        ld a,e
        ld (V_OE),a
        ld a,d
        ld (V_OO),a
        ld a,(V_TX)
        inc a
        call coloff
        ld a,e
        ld (V_OE + 1),a
        ld a,d
        ld (V_OO + 1),a
        ld a,(V_TY)
        ld (V_R),a
        ld hl,(V_G)             ; row pointer = graphic data + 2 W x row
        ld a,(V_W)
        add a,a
        ld e,a
        ld d,0
        ld a,(V_TY)
        or a
        jr z,.r0
        ld b,a
.m:     add hl,de
        djnz .m
.r0:    ld b,16
.row:   push bc
        push hl
        ld a,(V_B)
        ld c,a
        ld a,(V_R)
        cp c
        jr nc,.zr
        ld c,a
        ld a,(V_HR)             ; head rows: the skin tables
        cp c
        ld a,high TN0
        jr c,.t
        jr z,.t
        ld a,high TS0
.t:     ld (V_TP),a
        ld a,c
        rrca
        ld de,(V_OE)            ; E, D: the two columns' offsets in this row
        jr nc,.ev
        ld de,(V_OO)
.ev:    push de
        ld a,e
        call pb
        pop de
        ld a,d
        call pb
        jr .nx
.zr:    xor a
        ld b,8
.z:     out (0x5B),a
        djnz .z
.nx:    pop hl
        ld a,(V_W)
        add a,a
        add a,l
        ld l,a
        jr nc,.nc
        inc h
.nc:    ld a,(V_R)
        inc a
        ld (V_R),a
        pop bc
        djnz .row
        ld a,(V_IMGP)
        or a
        ret z
        nextreg 0x57,GPG7
        ret

; coloff: A = column c, B = W -> E = item byte offset in even rows, D = in odd rows (0xFF both: c >= W)
coloff: cp b
        jr c,.in
        ld de,0xFFFF
        ret
.in:    ld c,a                  ; c
        ld a,b
        dec a
        sub c                   ; W - 1 - c
        add a,a
        ld d,a
        ld a,c
        add a,a
        ld e,a                  ; as stored: even rows c, odd rows W - 1 - c
        ld a,(V_FL)
        rrca
        ret nc
        ld a,e                  ; mirrored: the other way round
        ld e,d
        ld d,a
        ret

; pb: A = item offset in the row (0xFF: 4 transparent bytes), HL = row pointer (kept) -> 4 pattern bytes
pb:     cp 0xFF
        jr z,.blank
        push hl
        add a,l
        ld l,a
        jr nc,.n1
        inc h
.n1:    ld a,(V_IMGP)
        or a
        jp nz,pbp
        ld d,(hl)               ; mask
        inc hl
        ld e,(hl)               ; data
        ld a,(V_FL)
        rrca
        jr nc,.nm
        ld h,0x80               ; mirrored through the game's table at 0x8000
        ld l,d
        ld d,(hl)
        ld l,e
        ld e,(hl)
.nm:    ld a,(V_FL)
        and 2
        jr z,.nd
        call rnd                ; dissolving: random ink in the silhouette, the data unused (0x8CBA)
        ld c,a
        ld a,d
        cpl
        and c
        ld e,a
.nd:    ld a,(V_TP)
        ld h,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        xor d
        and 0x0F
        xor d                   ; mask high nibble << 4 | data high nibble
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        dec h
        ld a,d
        rlca
        rlca
        rlca
        rlca
        ld c,a
        xor e
        and 0x0F
        xor c                   ; mask low nibble << 4 | data low nibble
        ld l,a
        ld a,(hl)
        out (0x5B),a
        inc h
        ld a,(hl)
        out (0x5B),a
        pop hl
        ret
.blank: xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; pbp: pb for a painted part: the default 4 bytes, then each nibble the painting sets over them (HL = the pair)
pbp:    ld (V_ITEM),hl
        ld d,(hl)
        inc hl
        ld e,(hl)
        ld a,(V_FL)
        rrca
        jr nc,.nm
        ld h,0x80
        ld l,d
        ld d,(hl)
        ld l,e
        ld e,(hl)
.nm:    ld a,(V_TP)
        ld h,a
        ld a,e
        rrca
        rrca
        rrca
        rrca
        xor d
        and 0x0F
        xor d
        ld l,a
        ld a,(hl)
        ld (V_B4),a
        inc h
        ld a,(hl)
        ld (V_B4 + 1),a
        dec h
        ld a,d
        rlca
        rlca
        rlca
        rlca
        ld c,a
        xor e
        and 0x0F
        xor c
        ld l,a
        ld a,(hl)
        ld (V_B4 + 2),a
        inc h
        ld a,(hl)
        ld (V_B4 + 3),a
        ld hl,(V_ITEM)          ; image byte = offset + 2 x (pair - data start), 4 bytes a pair, at slot 7
        ld de,(V_G)
        or a
        sbc hl,de
        add hl,hl
        ld de,(V_IMGO)
        add hl,de
        ld de,0xE000
        add hl,de
        ld de,V_B4
        ld a,(V_FL)
        rrca
        jr c,.mr
        ld b,4
.lp:    ld c,(hl)
        inc hl
        call merge
        djnz .lp
        pop hl
        ret
.mr:    inc hl                  ; mirrored: the image's bytes the other way, each byte's two pixels swapped
        inc hl
        inc hl
        ld b,4
.lm:    ld a,(hl)
        swapnib
        ld c,a
        dec hl
        call merge
        djnz .lm
        pop hl
        ret

; merge: C = painted byte (nibble 0 = not painted), (DE) = default byte (nibbles 0 clear, 1 ink, 2 body, 3 skin)
; -> the byte in palette slice 0 out to 0x5B (clear stays clear, ink 1, skin 2, body = the kind's slice number),
; DE + 1. B kept.
merge:  ld a,(de)
        inc de
        push de
        ld d,a
        and 0xF0
        jr z,.h                 ; clear
        ld a,c
        and 0xF0
        jr nz,.h                ; painted
        ld a,d
        and 0xF0
        cp 0x20
        jr c,.h                 ; ink
        jr nz,.hs
        ld a,(V_KS)             ; body
        jr .h
.hs:    ld a,0x20               ; skin
.h:     ld e,a
        ld a,d
        and 0x0F
        jr z,.l
        ld a,c
        and 0x0F
        jr nz,.l
        ld a,d
        and 0x0F
        cp 2
        jr c,.l
        jr nz,.ls
        ld a,(V_KS)
        rrca
        rrca
        rrca
        rrca
        jr .l
.ls:    ld a,2
.l:     or e
        out (0x5B),a
        pop de
        ret

; imgfind: the painted image of (level 0x9CCD, graphic V_GR) -> V_IMGP page (0 = none), V_IMGO, V_IMGI;
; found: V_KS = the kind's slice, V_PAL = slice 0 (the painting's palette). Dissolving parts: none (static, own colour).
; Commit only (interrupts off): the directory page at slot 7 for the search.
imgfind:xor a
        ld (V_IMGP),a
        ld a,(V_NIMG)
        or a
        ret z
        ld a,(V_FL)
        and 2
        ret nz
        nextreg 0x57,DIRPG
        ld a,(0x9CCD)
        ld c,a
        ld de,(V_GR)
        ld a,e
        xor c
        ld l,a
        ld a,d
        and 3
        ld h,a                  ; entry (g lo ^ level) | (g hi & 3) << 8, 8 bytes each from 0xE000
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or 0xE0
        ld h,a
.p:     ld a,(hl)
        cp 0xFF
        jr z,.out               ; an empty entry: not painted
        cp c
        jr nz,.nx
        inc l
        ld a,(hl)
        cp e
        jr nz,.n1
        inc l
        ld a,(hl)
        cp d
        jr nz,.n2
        inc l
        inc l
        ld a,(hl)
        ld (V_IMGP),a
        inc l
        ld a,(hl)
        ld (V_IMGO),a
        inc l
        ld a,(hl)
        ld (V_IMGO + 1),a
        ld a,l
        and 0xF8
        ld l,a
        ld a,h
        and 0x1F
        srl a
        rr l
        srl a
        rr l
        srl a
        rr l
        ld h,a
        ld a,(V_PAL)
        ld (V_KS),a
        or h                    ; the key: entry | the kind's slice (unpainted pixels take its colour)
        ld h,a
        ld (V_IMGI),hl
        xor a
        ld (V_PAL),a
        jr .out
.n2:    dec l
.n1:    dec l
.nx:    ld a,l
        add a,8
        ld l,a
        jr nc,.p
        inc h
        ld a,h
        or 0xE0                 ; past 0xFFFF: back to 0xE000
        ld h,a
        jr .p
.out:   nextreg 0x57,GPG7
        ret

rnd:    ld a,(V_RND)
        ld c,a
        add a,a
        add a,a
        add a,c
        add a,0x3B
        ld (V_RND),a
        ld c,a
        ld a,r
        xor c
        ret

; shot: HL = log entry [E, D, SP lo, SP hi]; graphic at SP = [lines][x] then 2 x lines (mask, data) pairs
shot:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (V_GR),hl
        ld a,e
        and 0xE0
        rrca
        ld b,a
        ld a,d
        and 15
        add a,b
        ld (V_TOP),a            ; line = band x 16 + (D & 15)
        ld a,e
        and 31
        ld (V_LEFT),a           ; column
        ld a,(hl)
        and 0xFE                ; the game draws two lines a pass (0x9B42 SRL B)
        ld (V_B),a
        inc hl
        inc hl
        ld (V_G),hl
        ld a,2
        ld (V_W),a
        xor a
        ld (V_FL),a
        ld (V_HR),a
        ld (V_IMGP),a
        ld a,PALS << 4
        ld (V_PAL),a
        jp tiles

; cross: the crosshair of the hostage scenes as sprites over everything (paper borders, ink line)
cross:  nextreg 0x52,SPG         ; the play area's attribute (0x61F7, screen page): its paper for the borders
        ld a,(0x5821)
        nextreg 0x52,HPG
        ld c,a
        rrca
        rrca
        rrca
        and 7
        ld b,a
        ld a,c
        and 0x40
        rrca
        rrca
        rrca
        or b
        ld l,a
        ld h,high PAPTAB
        ld a,(hl)
        nextreg 0x43,0x20
        nextreg 0x40,PALX * 16 + 2
        nextreg 0x41,a
        ld a,PALX << 4
        ld (V_PAL),a
        ld a,(V_XF)
        rrca
        jr nc,.hz
        ld hl,PVERT             ; vertical: one pattern, 8 sprites down column (V_XC & 31)
        call fixed
        ret c
        ld a,(V_XC)
        and 31
        ld (V_SX),a
        xor a
.v:     ld (V_SY),a
        push af
        call emit
        pop af
        add a,16
        cp 128
        jr c,.v
.hz:    ld a,(V_XF)
        and 2
        ret z
        ld hl,PHORZ             ; horizontal: 14 sprites over columns 1-28 (the clip window ends at 27)
        call fixed
        ret c
        ld a,(V_XY)             ; as 0x7222-0x7232: C = Y rotated, H = 0xF4 + (C & 8), L = (C << 1) & 0xE0
        rlca
        rlca
        rlca
        ld c,a
        and 8
        add a,2                 ; first line in the band: (H & 15) - 2
        ld b,a
        ld a,c
        rlca
        and 0xE0
        rrca                    ; band x 16
        add a,b
        ld (V_SY),a
        ld a,1
.h:     ld (V_SX),a
        push af
        call emit
        pop af
        add a,2
        cp 29
        jr c,.h
        ret

; fixed: HL = a 128-byte pattern in the ROM -> from the cache (key: its address) or uploaded; E = number;
; carry = none left
fixed:  ld (V_K),hl
        ld a,0xFF
        ld (V_K + 2),a          ; tile byte 0xFF: no graphic tile has it
        xor a
        ld (V_K + 3),a
        ld (V_FL),a
        call lookup
        ret nc
        call alloc
        ret c
        ld hl,(V_K)
        ld bc,0x005B
        ld a,128
.f:     outi                    ; B counts down from 0: 128 bytes
        dec a
        jr nz,.f
        or a
        ret

HLIB_V_PACE EQU 0x4040             ; hlib_pace.asm variables (hlib_beam_wait needs hlib_line)
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_commit.asm"

rom_end:

; --- setup (stub bank, 0xD000): palette, transparency, every sprite hidden, clip window, sprites on ---
        ORG 0xD000
setup:  nextreg 0x43,0x20               ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,pal
        ld b,0                          ; 256 entries: 16 slices of 16
.p:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .p
        nextreg 0x4B,0                  ; index 0 transparent
        xor a
.h:     nextreg 0x34,a                  ; sprites left by a previous program: off
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2                  ; sprite clip window = the play area (columns 1-27, rows 1-16)
        nextreg 0x19,8
        nextreg 0x19,223
        nextreg 0x19,8
        nextreg 0x19,135
        nextreg 0x15,0x01               ; sprites on, SLU, higher number on top
        ret
pal:                                    ; 256 palette bytes appended by Python (16 slices)

        SAVEBIN "rc_rom.bin",0x2500,rom_end-0x2500
        SAVEBIN "rc_setup.bin",0xD000,pal-0xD000

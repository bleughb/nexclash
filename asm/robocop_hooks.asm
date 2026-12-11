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
;   0x61E0 0x6501 0x620B   level start, scene end, screen clear: every sprite hidden.
;   0x62E7 / 0x62F4    the reveal (buffer to screen line by line, 186 frames at a level start): the figures the game
;                      plotted before it become sprites, clipped to the lines the reveal has copied.
; Colours: the owner's approved painting (nexclash/robocop_paint.py imports his sheet; robocop.py builds the pages):
; per (graphic, kind, level) an image, a colour field over the graphic's box in palette slice indices, found
; through a directory (pages DIRPG, DIRPG + 1) and a memo; a tile's pattern = the image's bytes ANDed with the
; game's own opaque pixels (prow / prowm), so the patch carries colours, the shapes come from the game.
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
;   0x62E7 0E 00 16 01     LD C,0 / LD D,1        -> JP e_h4 / NOP       reveal (buffer to screen): the logged figures
;                                                                       shown, the clip window empty
;   0x62F4 01 1B 00 ED B0  LD BC,27 / LDIR        -> JP e_rl / NOP NOP   each line the reveal copies: the clip window
;                                                                       down to it, the copy at 28 MHz
;   0x720E 01 10 C7        LD BC,0xC710           -> JP e_xv             crosshair, vertical (level code)
;   0x7222 3A 46 72        LD A,(0x7246)          -> JP e_xh             crosshair, horizontal (level code)

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"    ; macros only
        INCLUDE "lib/hlib_iff.asm"      ; macros only

HPG     EQU 26                  ; hook page, MMU slot 2 while a hook runs
SCRPG   EQU 27                  ; scratch page, MMU slot 7 while a plot runs
SPG     EQU 10                  ; the screen page (bank 5 low) = the game's slot 2
GPG7    EQU 1                   ; bank 0 high: the game's slot 7 at every plot (7FFD bank 0; robocop.py checks)
MAXP    EQU 24                  ; parts logged per update (the recording: 14)
MAXB    EQU 24                  ; shots logged per update (18 slots)
MAXS    EQU 128
MAXPAT  EQU 64                  ; 4-bit patterns in a half of pattern memory
PALX    EQU 1                   ; crosshair palette slice: 1 the line, 2 its borders (the owner's approved painting)
TN0     EQU 0x2000              ; conversion tables for a graphic with no painting (Python fills them): index = mask
TN1     EQU 0x2100              ;   nibble << 4 | data nibble -> pixels 0-1 / 2-3 of the 4: 1 ink, 2 body, 0 clear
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
V_PBODY EQU 0x4018              ; player kind (KPLAY)
V_PHR   EQU 0x4019              ; player head rows (upper part)
V_LBODY EQU 0x401A              ; level figures (0x744C, 0xAE82 callers) kind (KLEV)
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
V_KIND  EQU 0x40B3              ; the part's kind: object type (IY+10), KPLAY, KLEV or KSHOT
V_DPG   EQU 0x40B4              ; the directory page being searched
V_CNT   EQU 0x40B5              ; a loop count
V_PRW   EQU 0x40B6              ; this tile's rows: 0 pb per pair, 1 prow (painted), 3 prowm (painted, mirrored)
V_IROW  EQU 0x40B7              ; 2: the painted image's current row at slot 7 (4 W bytes a row)
V_SPR   EQU 0x40B9              ; the speed the reveal hook found
V_W2    EQU 0x40BA              ; a painted tile: 2 W (the game's row step), 4 W (the image's)
V_W4    EQU 0x40BB
IPG0    EQU 30                  ; the first image page (the pattern cache key holds the page less this)
DIRPG   EQU 28                  ; image directory, two pages (graphic bit 10 picks one) at slot 7 for the lookup:
                                ;   1024 x 8 bytes each [graphic lo, hi, kind, level (0xFF any, 0xFE empty),
                                ;   page, offset lo, hi, palette slice] (Python fills them)
KPLAY   EQU 0xF0                ; kinds besides the object types: RoboCop, level objects, shots, any kind
KLEV    EQU 0xF1
KSHOT   EQU 0xF2
KANY    EQU 0xFD
FTAB    EQU 0x4900              ; kind -> palette slice for a graphic with no painting (Python)
TM0     EQU 0x5000              ; 4 x 256: opaque pixel byte -> AND mask of output byte k (pixels 2k, 2k + 1)
MEMO    EQU 0x5400              ; 256 x 8: imgfind's last answers (0xFF at the start: none)
V_LP    EQU 0x40A0              ; 2: its flags byte
KEYS    EQU 0x4A00              ; 128 x 4: each pattern's key (0xFF: none)
STAMP   EQU 0x4C00              ; 128: the update each pattern was last used
LOG     EQU 0x4100              ; parts: 8 bytes [record lo, hi, D, E, flags, kind, head rows, 0]
BLOG    EQU 0x4200              ; shots: 4 bytes [E, D, SP lo, SP hi]
SPRTAB  EQU 0x4300              ; 128 x 5 attribute bytes
KTAB    EQU 0x4600              ; enemy type (IY+10) -> its kind (Python: the type itself)
HTAB    EQU 0x4700              ; enemy type -> head rows (Python)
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
K_RVL   EQU 112                 ; e_h4: the same entry and tail as a hide hook
K_RL    EQU 117                 ; e_rl: R read 3 after the site, 63 after the R write, the original's 55 (LDIR: 2 a byte)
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
; ---- the reveal (0x62E7): the figures the game plotted into the buffer before it become sprites now, with the
; clip window empty; e_rl opens it line by line as the reveal copies the buffer to the screen. Interrupts as found ----
e_h4:   nextreg 0x52,HPG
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
        HLIB_IFF_DI                 ; read twice (card patch.iff-safe-read); was LD A,I / DI
        push af                 ; P/V = IFF2
        call hlib_debt_open             ; the build's time: debt the commit after the reveal repays (same update)
        HLIB_SPEED_IN V_SPR
        call build
        xor a
        ld (V_CPEND),a
        nextreg 0x1C,2          ; the sprite clip window: no line yet
        nextreg 0x19,8
        nextreg 0x19,223
        nextreg 0x19,8
        nextreg 0x19,7
        ld hl,SPRTAB
        ld a,(V_NS)
        call hlib_commit
        ld a,(V_SPR)
        nextreg 0x07,a
        xor a
        call hlib_debt_close
        pop af
        jp po,.di
        ei
.di:    ex af,af'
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
        ld (V_THL),hl
        R_SET K_RVL
        ld hl,(V_THL)
        pop af
        ld sp,(V_SPL)
        nextreg 0x52,SPG
        ld c,0
        ld d,1
        jp 0x62EB

; ---- each reveal line (0x62F4: HL = the buffer line it copies next, DE its screen address): the clip window's last
; line = that line (the first pass, even lines, top down; the second pass, odd lines: every line), then the line's
; copy (LD BC,27 / LDIR) at 28 MHz, the speed found given back for the delay that follows (the sweep's sound):
; the copy's time saved pays for the hook. A, F dead (XOR A at 0x62FA); B', E' dead (set at 0x62FB / 0x62FC).
; Interrupts as found; no memory touched but the screen line ----
e_rl:   ld a,r
        ld b,a                  ; B = R
        exx
        ld e,c
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld b,a                  ; B' = the speed the reveal runs at
        ld c,e
        exx
        bit 0,h
        ld a,135
        jr nz,.y                ; odd lines: the second pass, the figures whole
        ld a,l
        dec a
        and 0xE0
        rrca                    ; the band x 16
        ld c,a
        ld a,h
        and 15
        add a,c
        add a,8                 ; its screen line
.y:     nextreg 0x1C,2
        nextreg 0x19,8
        nextreg 0x19,223
        nextreg 0x19,8
        nextreg 0x19,a
        ld a,b
        add a,K_RL
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld r,a
        nextreg 0x07,3
        ld bc,27
        ldir
        exx
        ld a,b
        exx
        nextreg 0x07,a
        jp 0x62F9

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
        ld a,(hl)               ; kind
        inc hl
        ld (V_KIND),a
        push hl
        ld l,a
        ld h,high FTAB
        ld a,(hl)               ; its slice for a graphic with no painting (imgfind sets the painting's)
        pop hl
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
        ld hl,(V_IMGO)          ; painted: the image's place instead of the graphic (shared by every kind with it)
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
        ld a,(V_IMGP)
        or a
        jr z,.hr
        sub IPG0                ; painted: 0x80 | its page << 2 | flags
        rlca
        rlca
        or 0x80
        jr .k1
.hr:    ld a,(V_HR)             ; not painted: head rows << 2 | flags
        rlca
        rlca
.k1:    or b
        ld (V_K + 3),a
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
.r0:    xor a
        ld (V_PRW),a
        ld a,(V_IMGP)
        or a
        jr z,.r1
        ld a,(V_FL)
        bit 1,a
        jr nz,.r1               ; dissolving: pb, pair by pair
        and 1
        add a,a
        inc a
        ld (V_PRW),a            ; 1 as stored, 3 mirrored
        push hl                 ; the image row: 0xE000 + offset + 2 x (row pointer - data start)
        ld de,(V_G)
        or a
        sbc hl,de
        add hl,hl
        ld de,(V_IMGO)
        add hl,de
        ld de,0xE000
        add hl,de
        ld (V_IROW),hl
        pop hl
        jp prows
.r1:    ld b,16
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
.ev:    ld a,(V_PRW)
        or a
        jr z,.pp
        cp 1
        jr nz,.pm
        call prow
        jr .nx
.pm:    call prowm
        jr .nx
.pp:    push de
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
.nc:    ld a,(V_PRW)
        or a
        jr z,.ni
        ex de,hl                ; (HL: the row pointer, kept)
        ld a,(V_W)              ; the image's next row: 4 W bytes on
        add a,a
        add a,a
        ld hl,(V_IROW)
        add a,l
        ld l,a
        jr nc,.ic
        inc h
.ic:    ld (V_IROW),hl
        ex de,hl
.ni:    ld a,(V_R)
        inc a
        ld (V_R),a
        pop bc
        djnz .row
        ld a,(V_IMGP)
        or a
        ret z
        nextreg 0x57,GPG7
        ret

; prows: pattern's 16 rows for a painted tile (V_PRW 1 as stored, 3 mirrored; HL = the first row, V_IROW its image
; row): prow / prowm a row, blank rows past the graphic; then the game's slot 7 back.
prows:  ld ix,prow
        ld a,(V_PRW)
        cp 1
        jr z,.s
        ld ix,prowm
.s:     ld a,(V_W)
        add a,a
        ld (V_W2),a
        add a,a
        ld (V_W4),a
        ld a,(V_B)
        ld c,a
        ld a,(V_R)
        ld b,16
.row:   cp c
        jr nc,.z                ; past the graphic: the rest blank
        push bc
        push hl
        rrca
        ld de,(V_OE)
        jr nc,.e
        ld de,(V_OO)
.e:     call .cx
        pop hl
        ld a,(V_W2)
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     ex de,hl
        ld a,(V_W4)
        ld hl,(V_IROW)
        add a,l
        ld l,a
        jr nc,.m
        inc h
.m:     ld (V_IROW),hl
        ex de,hl
        pop bc
        ld a,(V_R)
        inc a
        ld (V_R),a
        djnz .row
        jr .out
.z:     xor a                   ; B rows left x 8 blank bytes
.zb:    out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        djnz .zb
.out:   nextreg 0x57,GPG7
        ret
.cx:    jp (ix)

; prow: a painted row, as stored: E, D = the two columns' item offsets (0xFF: none), HL = the row pointer. Each
; item: its 4 image bytes ANDed with the masks of its opaque pixels (TM0-TM3). A, BC, DE, HL lost.
prow:   ld a,d
        push af
        ld a,e
        call .one
        pop af
.one:   cp 0xFF
        jr z,prowb
        ld c,a
        add a,l
        ld e,a
        ld a,h
        adc a,0
        ld d,a                  ; DE = the pair
        ld a,(de)
        cpl
        ld b,a                  ; not the mask
        inc de
        ld a,(de)
        or b
        ld e,a                  ; E = its opaque pixels
        push hl
        ld a,c
        add a,a
        ld hl,(V_IROW)
        add a,l
        ld l,a
        jr nc,.i
        inc h
.i:     ld d,high TM0
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        pop hl
        ret
prowb:  xor a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        out (0x5B),a
        ret

; prowm: prow mirrored: the pair through the game's table at 0x8000, the image's bytes 3-0, nibbles swapped.
prowm:  ld a,d
        push af
        ld a,e
        call .one
        pop af
.one:   cp 0xFF
        jr z,prowb
        ld c,a
        push hl
        add a,l
        ld l,a
        jr nc,.p
        inc h
.p:     ld e,(hl)               ; mask
        inc hl
        ld d,(hl)               ; data
        ld h,0x80
        ld l,e
        ld e,(hl)
        ld l,d
        ld a,e
        cpl
        or (hl)
        ld e,a                  ; E = its opaque pixels, mirrored
        ld a,c
        add a,a
        add a,3
        ld hl,(V_IROW)
        add a,l
        ld l,a
        jr nc,.q
        inc h
.q:     ld d,high TM0
        ld b,4
.m:     ld a,(hl)
        swapnib
        ex de,hl
        and (hl)
        ex de,hl
        out (0x5B),a
        dec hl
        inc d
        djnz .m
        pop hl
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

; pbp: pb for a painted part: the image's 4 bytes (a colour field over the graphic's box) masked by the game's own
; pixels: clear stays clear (TM0-TM3: the pair's opaque bits -> AND masks). A dissolving part: the mask's
; silhouette with random static (0x8CBA) drawn black (index 1). HL = the pair; pb pushed the row pointer.
pbp:    ld (V_ITEM),hl
        ld d,(hl)
        inc hl
        ld e,(hl)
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
        jr nz,.ds
        ld a,d
        cpl
        or e
        ld c,a                  ; C = opaque pixels (mask clear or data set)
        ld b,0
        jr .ad
.ds:    call rnd
        ld b,a
        ld a,d
        cpl
        ld c,a                  ; C = the silhouette (mask clear)
        and b
        ld b,a                  ; B = static in it
.ad:    ld hl,(V_ITEM)          ; image byte = offset + 2 x (pair - data start), 4 bytes a pair, at slot 7
        ld de,(V_G)
        or a
        sbc hl,de
        add hl,hl
        ld de,(V_IMGO)
        add hl,de
        ld de,0xE000
        add hl,de
        ld d,high TM0
        ld e,c
        ld a,b
        or a
        jr nz,.sd
        ld a,(V_FL)
        rrca
        jr c,.mr
        ld a,(de)               ; as stored: bytes 0-3
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        inc hl
        inc d
        ld a,(de)
        and (hl)
        out (0x5B),a
        pop hl
        ret
.mr:    inc hl                  ; mirrored: bytes 3-0, each byte's two pixels swapped
        inc hl
        inc hl
        ld b,4
.ml:    ld a,(hl)
        swapnib
        ex de,hl
        and (hl)
        ex de,hl
        out (0x5B),a
        dec hl
        inc d
        djnz .ml
        pop hl
        ret
.sd:    ld a,(V_FL)             ; dissolving: (image AND silhouette) with the static pixels set to 1
        rrca
        jr nc,.s0
        inc hl
        inc hl
        inc hl
.s0:    ld a,4
        ld (V_CNT),a
.sl:    ld a,(V_FL)
        rrca
        ld a,(hl)
        jr nc,.s1
        swapnib
        dec hl
        jr .s2
.s1:    inc hl
.s2:    push hl
        ld l,a                  ; the image byte
        ld e,c
        ld a,(de)
        and l
        ld l,a                  ; ... in the silhouette
        ld e,b
        ld a,(de)
        ld h,a                  ; the static's mask
        cpl
        and l
        ld l,a
        ld a,h
        and 0x11
        or l
        out (0x5B),a
        pop hl
        inc d
        ld a,(V_CNT)
        dec a
        ld (V_CNT),a
        jr nz,.sl
        pop hl
        ret

; imgfind: the painting of (graphic V_GR, kind V_KIND, level 0x9CCD) -> V_IMGP page (0 = none), V_IMGO (its place:
; the pattern cache key), V_PAL = its slice (left as the kind's fallback when there is none). A memo of the last
; answers (MEMO, 256 x 8 bytes [graphic lo, hi, kind, level, page, offset lo, hi, slice << 4]) first; then the
; directory: the kind's own entry, then the graphic's entry for any kind. Commit only (interrupts off): a directory
; page at slot 7 for the search.
imgfind:xor a
        ld (V_IMGP),a
        ld a,(V_NIMG)
        or a
        ret z
        ld de,(V_GR)
        ld a,(V_KIND)
        ld c,a
        ld a,(0x9CCD)
        ld b,a
        ld a,e
        add a,d
        xor c
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high MEMO
        ld h,a                  ; HL = its memo entry
        ld a,(hl)
        cp e
        jr nz,.miss
        inc l
        ld a,(hl)
        cp d
        jr nz,.m1
        inc l
        ld a,(hl)
        cp c
        jr nz,.m2
        inc l
        ld a,(hl)
        cp b
        jr nz,.m3
        inc l
        ld a,(hl)
        or a
        ret z                   ; known: no painting
        ld (V_IMGP),a
        inc l
        ld a,(hl)
        ld (V_IMGO),a
        inc l
        ld a,(hl)
        ld (V_IMGO + 1),a
        inc l
        ld a,(hl)
        ld (V_PAL),a
        ret
.m3:    dec l
.m2:    dec l
.m1:    dec l
.miss:  push hl
        ld a,(V_KIND)
        call ifind
        ld a,(V_IMGP)
        or a
        jr nz,.out
        ld a,KANY
        call ifind
.out:   nextreg 0x57,GPG7
        pop hl                  ; the answer into the memo
        ld de,(V_GR)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld a,(V_KIND)
        ld (hl),a
        inc l
        ld a,(0x9CCD)
        ld (hl),a
        inc l
        ld a,(V_IMGP)
        ld (hl),a
        inc l
        ld a,(V_IMGO)
        ld (hl),a
        inc l
        ld a,(V_IMGO + 1)
        ld (hl),a
        inc l
        ld a,(V_PAL)
        ld (hl),a
        ret

; ifind: A = kind -> the V_IMG* variables when an entry matches (graphic, kind, level 0xFF or the game's)
ifind:  ld c,a
        ld de,(V_GR)
        ld a,d
        and 4
        rrca
        rrca
        add a,DIRPG
        ld (V_DPG),a
        nextreg 0x57,a
        ld a,e
        xor c
        ld l,a
        ld a,d
        and 3
        ld h,a                  ; entry (g lo ^ kind) | (g hi & 3) << 8, 8 bytes each from 0xE000
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or 0xE0
        ld h,a
.p:     inc l
        inc l
        inc l
        ld a,(hl)               ; level: 0xFE = an empty entry, not painted
        dec l
        dec l
        dec l
        cp 0xFE
        ret z
        ld a,(hl)
        cp e
        jr nz,.nx
        inc l
        ld a,(hl)
        cp d
        jr nz,.n1
        inc l
        ld a,(hl)
        cp c
        jr nz,.n2
        inc l
        ld a,(hl)
        cp 0xFF
        jr z,.hit
        ld b,a
        ld a,(0x9CCD)
        cp b
        jr z,.hit
        dec l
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
.hit:   inc l
        ld a,(hl)
        ld (V_IMGP),a
        inc l
        ld a,(hl)
        ld (V_IMGO),a
        inc l
        ld a,(hl)
        ld (V_IMGO + 1),a
        inc l
        ld a,(hl)
        rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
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
        ld a,KSHOT
        ld (V_KIND),a
        ld a,(FTAB + KSHOT)
        rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        call imgfind
        jp tiles

; cross: the crosshair of the hostage scenes as sprites over everything (slice PALX: 1 the line, 2 its borders,
; the owner's approved painting)
cross:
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
        ld b,0                          ; 256 entries: 16 slices of 16, nine bits each (two writes)
.p:     ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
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
pal:                                    ; 512 palette bytes appended by Python (16 slices, RRRGGGBB then B0)

        SAVEBIN "rc_rom.bin",0x2500,rom_end-0x2500
        SAVEBIN "rc_setup.bin",0xD000,pal-0xD000

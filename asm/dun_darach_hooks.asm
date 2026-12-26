; Dun Darach (Gargoyle Games, 48K) - the hero and the street people as hardware sprites (games/dun_darach.md).
; Every game address is a SITE_* name (docs/sites/dun_darach.json); hardware values are HW_* names.
; The game composes a 34-byte-a-line back buffer, copies it to the screen at the start of each cycle, erases the
; figures by save-under and draws them again. The patch:
; - the figure stores (hero loop, the shared plotter's three stores) become NOP: the buffer keeps the scenery only;
; - every figure is solid inside the game's own mask (owner default 2026-12-21): its graphic in the ink, every pixel
;   the mask clears and the graphic leaves unset in the paper colour (the mask surround: the outline, on by default),
;   the pixels the mask keeps see-through, exactly as the original composes buffer AND mask OR graphic;
; - e_hero (after the hero draw): the hero's graphic (pointer, lines, bytes a line left by the plotter) is the ink
;   plane; mask OR graphic goes into a clean scratch buffer at the hero's place; both become 16 x 16 sprites;
; - e_fig (the CALL of the shared plotter for a street figure, A = 0): the plotter runs (stores off), then the
;   same plotter, copied into the hook page by the build with its buffer base and save list moved to scratch areas,
;   draws the figure twice: into the clean scratch buffer (the graphic: the ink plane, saved compactly) and into the
;   same rectangle filled with 0xFF (mask OR graphic); both become sprites (alternate registers, IX, IY kept);
; - e_commit (the CALL of the window copier; the JP after an area change: e_cut): the copy, then the sprites made
;   since the last copy are shown and the rest hidden; patterns alternate between two halves of the pattern RAM so no
;   shown pattern is overwritten; the loop's first copy after an area change keeps the sprites of the change (V_WAS);
; - the street scrolls in half pixels every frame between the game's own steps: the game moves its buffer 4 pixels a
;   cycle (5 frames) and copies it to the ULA. At the copy the new picture is put back by those 4 pixels with the ULA
;   scroll registers (NextREG 0x26, 0x68 bit 2), on the street's lines only (Copper), and the offset goes to 0 over
;   the cycle: 8 half pixels as 2, 1, 2, 1, 2. The street people's sprites go the same way, each by what its own place
;   on the screen changed. Option (data only): `smooth` 0 and the sprite clip at full width: the game's own steps;
; - the window copy and the two shift loops run at 28 MHz; the copy waits while the beam is on the street.
; Hooks are in the alt ROM image at ROM_ORG; the work is in the state page, mapped at slot 0 inside the hooks with
; interrupts as the caller had them (the game runs IM 1 with interrupts on; one taken there is deferred: isr, LEAVE).

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; not-address: state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
STRIDE  EQU 34          ; not-address: back buffer bytes a line
GSAVE   EQU 0x0400      ; not-address: the ink plane of the figure being made, V_W bytes a line (at most 0x400)
COPY    EQU 0x0800      ; not-address: the plotter copy in the state page (the build puts it there)
PATBUF  EQU 0x0B00      ; not-address: the pattern being made, 128 bytes
T1H     EQU 0x0C        ; not-address: high byte of table 1 (4 x 256) in the state page
SCR     EQU 0x1000      ; not-address: the clean scratch buffer, 88 lines of STRIDE
SLIST   EQU 0x1BB0      ; not-address: the copy's save list
STAGE   EQU 0x1E00      ; not-address: 64 staged sprites x 5 attribute bytes
V_SPD   EQU 0x1F40      ; the caller's speed
V_DROP  EQU 0x1F41      ; sprites left out (no room)
V_N     EQU 0x1F42      ; sprites staged since the last commit
V_SHOWN EQU 0x1F43      ; sprites shown by the last commit
V_HALF  EQU 0x1F44      ; first pattern number of the half being filled (0 / 64)
V_CLS   EQU 0x1F45
V_COL   EQU 0x1F46
V_ROW   EQU 0x1F47
V_W     EQU 0x1F48
V_H     EQU 0x1F49
V_TX    EQU 0x1F4A
V_TY    EQU 0x1F4B
V_RECT  EQU 0x1F4C      ; 2
V_ANY   EQU 0x1F4E
V_LINES EQU 0x1F4F
V_M2    EQU 0x1F50

V_PEND  EQU 0x1F51      ; an interrupt came while the state page was in (isr below): the handler is owed
V_GP    EQU 0x1F52      ; 2: the ink plane of the rectangle (V_W bytes a line)
V_GQ    EQU 0x1F54      ; 2: the ink plane's next line in tile
V_G1    EQU 0x1F56      ; the ink byte of the line, left
V_G2    EQU 0x1F57      ; the ink byte of the line, right (0 past the rectangle)

; the street between the steps
EDGE    EQU 4                   ; not-address: pixels hidden at both sides: the ULA scroll wraps round there
FRAMES5 EQU 5                   ; not-address: the game's cycle in frames (its own CP 5)
COP_X   EQU 3                   ; not-address: byte of the Copper list: the street's NextREG 0x26
COP_H   EQU 5                   ; not-address: byte of the Copper list: the street's NextREG 0x68
SG      EQU 0x1F60              ; not-address: 64 bytes: half pixels each staged sprite has to go
GL      EQU 0x1FA0              ; not-address: gliding sprites: number, x low, attribute 2, half pixels; GLMAX of them
GLMAX   EQU 24                  ; not-address
RT      EQU 0x0B80              ; not-address: RTN people x (record 2, place 2, cycle 1)
RTN     EQU 8                   ; not-address
V_G     EQU 0x0BB0              ; the figure being made: half pixels to go
V_PD    EQU 0x0BB1              ; the street's steps since the last copy, half pixels (+ = it moved left)
V_REM0  EQU 0x0BB2              ; half pixels to go at the last copy
V_REM   EQU 0x0BB3              ; ... now
V_PREV  EQU 0x0BB4              ; ... in the frame before
V_K     EQU 0x0BB5              ; frames shown since the copy (at most FRAMES5)
V_ON    EQU 0x0BB6              ; the Copper runs
V_CUT   EQU 0x0BB7              ; this copy is another place: no glide
V_EARLY EQU 0x0BB8              ; the copy came before the street's lines of its frame
V_GN    EQU 0x0BB9              ; entries in GL
V_CYC   EQU 0x0BBA              ; cycles counted
V_RI    EQU 0x0BBB              ; next entry of RT to give away
V_IDLE  EQU 0x0BBC              ; frames without a copy
V_F     EQU 0x0BBD              ; the frame's share left, of 256
V_DONE  EQU 0x0BBE              ; the interrupt inside a hook has moved the offsets
V_WAS   EQU 0x0BBF              ; the copy before was an area change
V_RHL   EQU 0x0BC0
V_RDE   EQU 0x0BC2
V_RBC   EQU 0x0BC4

; Interrupts stay as the caller had them inside the hooks (card patch.isr-deferral): one accepted while the state
; page is at slot 0 lands on isr (page 0x0038), which notes it and returns with interrupts off; LEAVE then runs the
; ROM's IM 1 handler (RST 0x38, it ends with EI) at the caller's speed, so no frame interrupt is lost.
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        ld a,i                  ; HLIB_IFF_DI with the second read 38 T later: P/V 0 can be an interrupt accepted
        jp pe,$+7               ; at the end of the first read; the read after it is past that window
        ex (sp),hl
        ex (sp),hl
        ld a,i
        di
        push af
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        xor a
        ld (V_PEND),a
        pop af
        push af
        HLIB_IFF_EI
        ENDM
        MACRO LEAVE
        di
        HLIB_SPEED_OUT_A V_SPD
        ld a,(V_PEND)
        ld l,a
        nextreg HW_NR_MMU0,ROMPG
        pop af
        jp po,$+10              ; interrupts were off: stay off
        dec l
        jr nz,$+5               ; none owed: EI
        rst 0x38                ; the owed handler (ends with EI)
        jr $+3
        ei
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

        ORG 0x386E
; ---- LD A,(depth flags) after the hero draw -> JP e_hero ----
e_hero: ENTER
neg_hero:
        call hero_make
        LEAVE
        ld a,(SITE_LOCAL_DEPTH_FLAGS)
        jp SITE_LOCAL_HERO_NEXT
; ---- CALL plotter (A = 0) -> CALL e_fig: the plotter, then the figure's sprites (IX = the record) ----
e_fig:  call SITE_LOCAL_STREET_PLOTTER
        ENTER
neg_fig:
        call fig_make
        LEAVE
        ret
; ---- CALL copier -> CALL e_commit; the JP copier after an area change -> JP e_cut ----
e_cut:  ENTER
        ld a,1
        jr ec_1
e_commit:
        ENTER
        xor a
ec_1:   ld (V_CUT),a
        call guard
        call SITE_LOCAL_COPIER_ENTRY
        ld (V_RHL),hl           ; the copier's registers are what the game gets back; it leaves interrupts on
        ld (V_RDE),de
        ld (V_RBC),bc
        push af
        pop hl
        pop bc
        set 2,c                 ; P/V: LEAVE turns interrupts on
        pop de
        pop de
        pop de
        pop de
        push hl
        ld hl,(V_RBC)
        push hl
        ld hl,(V_RDE)
        push hl
        ld hl,(V_RHL)
        push hl
        push bc
neg_commit:
        call commit
        LEAVE
        ret

; the caller's speed back and the two words off the stack; A, F, DE, HL kept, BC = 0 as the loop leaves it
        MACRO SCROLL_OUT
        pop bc
        push af
        ld a,b
        nextreg 0x07,a
        pop af
        ld bc,0
        inc sp
        inc sp
        ENDM
; ---- the two shift loops at 28 MHz (the same instructions, so the same registers and flags) ----
e_left: push af
        ld a,8
        call e_pend
        HLIB_SPEED_IN_SP
        pop bc                  ; the game's A and F again (A's low half goes into the first byte), both words kept
        pop af
        push af
        push bc
        ld c,2
        ld hl,SITE_LOCAL_SCROLL_END
.l:     ld b,170
.b:     REPT 8
        rld
        dec hl
        ENDR
        djnz .b
        dec c
        jr nz,.l
        SCROLL_OUT
        jp SITE_LOCAL_SCROLL_LEFT_DONE
e_right:
        push af
        ld a,-8
        call e_pend
        HLIB_SPEED_IN_SP
        pop bc
        pop af
        push af
        push bc
        ld c,2
        ld hl,SITE_LOCAL_WINDOW_BUFFER-1
.l:     ld b,170
.b:     REPT 8
        rrd
        inc hl
        ENDR
        djnz .b
        dec c
        jr nz,.l
        SCROLL_OUT
        jp SITE_LOCAL_SCROLL_RIGHT_DONE
; e_pend: A = the half pixels this step moved the street
e_pend: ENTER
        ld hl,9
        add hl,sp
        ld a,(hl)
        ld hl,V_PD
neg_pend:
        add a,(hl)
        ld (hl),a
        LEAVE
        ret

; ---- once a frame: JP from ROM 0x0038 over PUSH AF / PUSH HL / the first byte of LD HL,(FRAMES) ----
e_isr:  push af
        push hl
        push bc
        push de
        HLIB_SPEED_IN_SP
        nextreg HW_NR_MMU0,STATE
        ld hl,V_DONE            ; LEAVE's owed interrupt: isr has moved the offsets already
        ld a,(hl)
        ld (hl),0
        dec a
neg_tick:
        call nz,tick
        nextreg HW_NR_MMU0,ROMPG
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        ld hl,(HW_FRAMES)
        jp 0x003D               ; not-address: the ROM handler, after LD HL,(FRAMES)

; tick: the next frame's offsets, written before the street's lines. It may come inside a hook (isr): it writes sprites
; through NextREG 0x34-0x37 only, whose sprite number is not port 0x303B's, so a pattern upload goes on undisturbed.
tick:   ld a,(V_ON)
        or a
        ret z
        ld a,(V_REM)
        ld (V_PREV),a
        ld hl,V_K
        ld a,(hl)
        cp FRAMES5
        jr nc,tk_idle
        inc (hl)
        ld hl,share
        add hl,a
        ld a,(hl)
        ld (V_F),a
        ld a,(V_REM0)
        call scale
        ld (V_REM),a
neg_sign:
        neg                     ; to the right by A half pixels = to the left by -A
        sra a
        push af
        nextreg 0x61,COP_X
        nextreg 0x62,0xC0
        nextreg 0x60,a
        pop af
        ld a,0
        rla
        add a,a
        add a,a
        nextreg 0x61,COP_H
neg_half:
        nextreg 0x60,a
        ld a,(V_GN)
        or a
        ret z
        ld b,a
        ld hl,GL
.g:     push bc
        ld a,(hl)
        inc hl
        nextreg 0x34,a
        ld c,(hl)               ; x low
        inc hl
        ld b,(hl)               ; attribute 2: palette, x bit 8
        inc hl
        ld a,(hl)
        inc hl
        call scale
        inc a
        sra a                   ; whole pixels
        ld e,a
        rla
        sbc a,a
        ld d,a                  ; its sign
        ld a,c
        add a,e
        nextreg 0x35,a
        ld a,d
        adc a,0
        and 1
        xor b
        nextreg 0x37,a
        pop bc
        djnz .g
        ret
tk_idle:
        ld hl,V_IDLE            ; two seconds without a copy (a menu, the end): the edges back, the Copper off
        inc (hl)
        ld a,(hl)
        cp 100
        ret c
        nextreg 0x62,0
        xor a
        ld (V_ON),a
        ret
share:  db 205,154,102,51,0     ; 4/5, 3/5, 2/5, 1/5, 0 of 256

; scale: A = signed half pixels -> A x V_F / 256, rounded; keeps HL, BC
scale:  or a
        jp p,.p
        neg
        call .p
        neg
        ret
.p:     ld d,a
        ld a,(V_F)
        ld e,a
        mul d,e
        ld a,e
        add a,128
        ld a,d
        adc a,0
        ret

; sm_commit: after the copy and its sprites: what has to glide, from the sprites staged since the last copy
sm_commit:
        ld hl,V_CYC
        inc (hl)
        xor a
        ld (V_IDLE),a
        ld (V_GN),a
        ld (V_K),a
        ld a,(V_CUT)
        or a
        jr z,.go
        inc (hl)                ; another place: nobody's old place counts
        ld (V_WAS),a
        xor a
        ld (V_REM),a
        ld (V_PREV),a
        ld (V_REM0),a
        jr .on
.go:    ld a,(V_EARLY)
        or a
        ld a,(V_REM)
        jr z,.r
        ld a,(V_PREV)
.r:     ld hl,V_PD
        add a,(hl)
        ld (V_REM0),a
        ld a,(V_SHOWN)
        or a
        jr z,.on
        push ix
        ld b,a
        ld c,0
        ld ix,STAGE
        ld de,GL
        ld hl,SG
.s:     ld a,(hl)
        or a
        jr z,.n
        ld a,(V_GN)
        cp GLMAX
        jr nc,.n
        inc a
        ld (V_GN),a
        ld a,c
        ld (de),a
        inc e
        ld a,(ix+0)
        ld (de),a
        inc e
        ld a,(ix+2)
        ld (de),a
        inc e
        ld a,(hl)
        ld (de),a
        inc e
.n:     push bc
        ld bc,5
        add ix,bc
        pop bc
        inc c
        inc l
        djnz .s
        pop ix
.on:    xor a
        ld (V_PD),a
        ld a,(V_ON)
        or a
        jr nz,.t
        ld a,(smooth)           ; the option: 0 = never on, so no offset is ever set
        or a
        ret z
        ld (V_ON),a
        nextreg 0x61,COP_X
        nextreg 0x62,0xC0
.t:     ld a,(V_EARLY)
        or a
        ret z
        jp tick

; sm_fig: IX = a street figure's record -> V_G = half pixels from its new place on the screen back to its old one.
; The place as the game's plotter works it out. A figure not drawn in the last cycle, or one that jumped, goes with
; the street.
sm_fig: ld a,(V_PD)
        ld (V_G),a
        ld a,(SITE_LOCAL_DEPTH_FLAGS)
        bit 0,a
        jr z,.o
        ld hl,(SITE_LOCAL_VIEW_EW)
        ld e,(ix+5)
        ld d,(ix+6)
        jr .c
.o:     ld hl,(SITE_LOCAL_VIEW_NS)
        ld e,(ix+7)
        ld d,(ix+8)
.c:     bit 1,a
        jr nz,.s
        ex de,hl
.s:     or a
        sbc hl,de
        ld b,h
        ld c,l                  ; BC = the place, 4 pixels a unit
        push ix
        pop de
        ld hl,RT
        ld a,RTN
.f:     push af
        ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr z,.hit
.n:     inc hl
        inc hl
        inc hl
        inc hl
        pop af
        dec a
        jr nz,.f
        ld a,(V_RI)             ; new: the next entry of the ring
        inc a
        cp RTN
        jr c,.i
        xor a
.i:     ld (V_RI),a
        ld l,a
        add a,a
        add a,a
        add a,l
        add a,low RT
        ld l,a
        ld h,high RT
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        jr sm_put
.hit:   pop af
        inc hl
        push hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(V_CYC)
        cp (hl)                 ; written in the cycle before this one?
        jr nz,sm_old
        ex de,hl
        or a
        sbc hl,bc               ; old - new, 4 pixels a unit
        ld a,l
        add a,2
        cp 5
        jr nc,sm_old              ; more than 2 units: a jump
        ld a,l
        add a,a
        add a,a
        add a,a
neg_own:
        ld (V_G),a
sm_old:   pop hl
sm_put:   ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld a,(V_CYC)
        inc a
        ld (hl),a
        ret
rom_end:

; ---- the state page ----
        ORG 0
        ds 0x38
; isr: an IM 1 interrupt while the state page is in: noted for LEAVE; interrupts stay off until then
isr:    push af
        ld a,1
neg_isr:
        ld (V_PEND),a
        ld (V_DONE),a
        push bc                 ; a hook can last past the first line of the street: its offsets cannot wait for LEAVE
        push de
        push hl
        call tick
        pop hl
        pop de
        pop bc
        pop af
        ret
; hero_make: the hero's graphic into the scratch buffer at its place, then sprites. Keeps nothing.
hero_make:
        xor a
        ld (V_G),a              ; the hero stands still on the screen
        ld a,(SITE_LOCAL_HERO_FRAME)
        or a
        ret z
        ld a,(SITE_LOCAL_PLOT_GRAPHIC+2)
        or a
        ret z
        ld (V_H),a
        ld a,(SITE_LOCAL_PLOT_GRAPHIC+3)
        or a
        ret z
        ld (V_W),a
        ld hl,(SITE_LOCAL_PLOT_GRAPHIC)
        ld (V_GP),hl            ; the graphic is the ink plane (V_W bytes a line)
        ld de,SCR+SITE_LOCAL_HERO_POS-SITE_LOCAL_WINDOW_BUFFER
        cp 2
        jr nz,hm_w
        inc de
hm_w:     push de
        push ix
        ld ix,(SITE_LOCAL_HERO_MASK)
        ld a,(V_H)
        ld c,a
hm_row:   push bc
        push de
        ld a,(V_W)
        ld b,a
neg_mask:
hm_byte:  ld a,(ix+0)             ; mask OR graphic: 0 where the original shows the paper
        or (hl)
        ld (de),a
        inc hl
        inc de
        inc ix
        djnz hm_byte
        pop de
        ex de,hl
        ld bc,STRIDE
        add hl,bc
        ex de,hl
        pop bc
        dec c
        jr nz,hm_row
        pop ix
        pop hl
        ld a,1
        jp rect

; fig_make: IX = the record. The plotter copy draws the figure into the scratch buffer, then sprites.
; Keeps the alternate registers, IX and IY (the copy uses EXX and EX AF,AF').
fig_make:
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        push ix
        push iy
        call sm_fig             ; how far this figure's place moved since the last cycle
        ld hl,0
        ld (SLIST),hl
        xor a
        call COPY
        ld hl,(SLIST)
        ld a,h
        or l
        jr z,fm_out
        ld a,(SLIST+2)
        or a
        jr z,fm_out
        ld (V_W),a
        ld a,(SLIST+3)
        or a
        jr z,fm_out
        ld (V_H),a
        ld a,(V_W)
        cp 12                   ; the ink plane fits GSAVE (11 bytes x 88 lines)
        jr nc,fm_big
        ld de,GSAVE             ; the graphic (ink plane) saved compactly, the rectangle filled with 0xFF
        ld (V_GP),de
        ld a,(V_H)
        ld c,a
fm_g:     push hl
        ld a,(V_W)
        ld b,a
fm_gb:    ld a,(hl)
        ld (de),a
neg_fill:
        ld (hl),0xFF
        inc hl
        inc de
        djnz fm_gb
        pop hl
        push de
        ld de,STRIDE
        add hl,de
        pop de
        dec c
        jr nz,fm_g
        ld hl,0
        ld (SLIST),hl
        xor a
        call COPY               ; again over 0xFF: mask OR graphic
        ld hl,(SLIST)
        ld a,2
        call rect
fm_out:   pop iy
        pop ix
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        ret
fm_big:   ld a,(V_H)              ; too wide for GSAVE: left out (counted), the scratch rectangle cleared
        ld c,a
fm_bc:    push hl
        ld a,(V_W)
        ld b,a
fm_bb:    ld (hl),0
        inc hl
        djnz fm_bb
        pop hl
        ld de,STRIDE
        add hl,de
        dec c
        jr nz,fm_bc
        ld hl,V_DROP
        inc (hl)
        jr nz,fm_out
        dec (hl)
        jr fm_out

; rect: HL = the rectangle's first byte in the scratch buffer (mask OR graphic), A = class, V_W bytes x V_H lines,
; V_GP = its ink plane (V_W bytes a line). Every 16 x 16 block with a pixel becomes a staged sprite; the rectangle
; is cleared.
rect:   ld (V_CLS),a
        ld (V_RECT),hl
        ld de,SCR
        or a
        sbc hl,de
        ld bc,STRIDE
        ld e,0
.dv:    or a
        sbc hl,bc
        jr c,.dd
        inc e
        jr .dv
.dd:    add hl,bc
        ld a,l
        ld (V_COL),a
        ld a,e
        ld (V_ROW),a
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    call tile
        ld a,(V_TX)
        inc a
        ld (V_TX),a
        add a,a
        ld hl,V_W
        cp (hl)
        jr c,.tx
        ld a,(V_TY)
        inc a
        ld (V_TY),a
        add a,a
        add a,a
        add a,a
        add a,a
        ld hl,V_H
        cp (hl)
        jr c,.ty
        ret

; tile: the block (V_TX, V_TY) of the rectangle -> PATBUF (cleared from the scratch buffer), then a staged sprite
tile:   ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_H)
        sub c
        cp 16
        jr c,tl_l1
        ld a,16
tl_l1:    ld (V_LINES),a
        ld hl,(V_RECT)
        ld a,(V_TY)
        or a
        jr z,tl_t0
        ld b,a
        ld de,STRIDE*16
tl_t1:    add hl,de
        djnz tl_t1
tl_t0:    ld a,(V_TX)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        inc a
        ld b,a
        ld a,(V_W)
        cp b
        ld a,0
        jr c,tl_n2
        jr z,tl_n2
        dec a
tl_n2:    ld (V_M2),a
        xor a
        ld (V_ANY),a
        push hl                 ; the ink plane: V_GP + 16 V_TY lines + 2 V_TX
        ld a,(V_W)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld hl,(V_GP)
        ld a,(V_TY)
        or a
        jr z,tl_q0
        ld b,a
tl_q1:    add hl,de
        djnz tl_q1
tl_q0:    ld a,(V_TX)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld (V_GQ),hl
        pop hl
        ld de,PATBUF
        ld a,(V_LINES)
        ld b,a
tl_ln:    push bc
        push hl
        ld hl,(V_GQ)
        ld a,(hl)
        ld (V_G1),a
        inc hl
        ld a,(V_M2)
        and (hl)
        ld (V_G2),a
        dec hl
        ld a,(V_W)
        ld c,a
        ld b,0
        add hl,bc
        ld (V_GQ),hl
        pop hl
neg_clear:
        ld a,(hl)
        ld (hl),0
neg_paper1:
        cpl                     ; the paper plane: what the mask clears and the graphic leaves unset
        ld c,a
        ld a,(V_G1)
        call pat4
        inc hl
        ld a,(V_M2)
        or a
        jr z,tl_s2
        ld a,(hl)
        ld (hl),0
neg_paper2:
        cpl
tl_s2:    ld c,a
        ld a,(V_G2)
        call pat4
        dec hl
        ld bc,STRIDE
        add hl,bc
        pop bc
        djnz tl_ln
        ld a,(V_LINES)
        ld b,a
        ld a,16
        sub b
        jr z,tl_full
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
tl_z:     ld (de),a
        inc de
        djnz tl_z
tl_full:  ld a,(V_ANY)
        or a
        ret z
        ld a,(V_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_TX)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,32
        add hl,de
        push hl
        ld de,32+256
        or a
        sbc hl,de
        pop hl
        ret nc
        ld a,(V_N)
        cp 64
        jr c,tl_ok
        ld a,(V_DROP)
        inc a
        jr z,tl_cap
        ld (V_DROP),a
tl_cap:   ret
tl_ok:    ld b,a
        ld a,(V_HALF)
        add a,b
        ld c,a
        push hl
        push bc
        srl a
        jr nc,tl_e
        or 0x80
tl_e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,PATBUF
        ld bc,0x805B            ; not-address: 128 bytes to the pattern port 0x5B
        otir
        pop bc
        ld a,b
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,STAGE
        add hl,de
        ex de,hl
        pop hl
        ld a,l
        ld (de),a
        inc de
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32+48
        ld l,a
        ld a,(V_ROW)
        add a,l
        ld (de),a
        inc de
        ld a,(V_CLS)
        rlca
        rlca
        rlca
        rlca
        or h
        ld (de),a
        inc de
        ld a,c
        srl a
        or 0xC0
        ld (de),a
        inc de
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (de),a
        ld hl,V_N
        ld a,(hl)
        add a,low SG
        ld e,a
        ld d,high SG
        ld a,(V_G)
        ld (de),a
        inc (hl)
        ret

; pat4: A = 8 ink pixels, C = 8 paper pixels (none in both) -> 4 pattern bytes at DE (DE + 4): index 1 ink,
; 2 paper, 0 see-through; V_ANY gets them. Keeps HL, BC.
pat4:   push hl
        push bc
        ld b,a
        or c
        jr z,pat4_0             ; nothing here: 4 see-through bytes
        ld l,a
        ld a,(V_ANY)
        or l
        ld (V_ANY),a
        ld h,T1H
        REPT 4
        ld l,c
        ld a,(hl)
        add a,a
        ld l,b
        or (hl)
        ld (de),a
        inc de
        inc h
        ENDR
        pop bc
        pop hl
        ret
pat4_0: ex de,hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ex de,hl
        pop bc
        pop hl
        ret

; commit: the paper colour of the copied window (one paper a street: cyan, green, magenta, yellow...) into the
; classes' paper entries, the staged sprites shown (sprite 0 up), the rest of the last ones hidden, the other
; pattern half next
commit:
        ld hl,V_WAS             ; the loop's first copy after an area change shows the same buffer again, with the figures
        ld a,(hl)               ; that came with the change: they stay as they are
        ld (hl),0
        or a
        jr z,.new
        ld a,(V_N)
        or a
        ret z
.new:
        ld a,(HW_ATTR+12*32+16)    ; the window cell at the hero's middle (screen row 12, column 16)
        rrca
        rrca
        rrca
        and 15                  ; paper + bright * 8
        ld l,a
        ld h,0
        ld de,paper_rgb
        add hl,de
        ld e,(hl)
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,18         ; class 1 (hero) paper: index 16 + 2
        ld a,e
        nextreg 0x41,a
        nextreg 0x40,34         ; class 2 (street people) paper: index 32 + 2
        nextreg 0x41,a
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
        or a
        jr z,.h
        ld b,a
        ld hl,STAGE
        ld c,0x57               ; not-address: the sprite attribute port
.s:     push bc
        ld b,5
        otir
        pop bc
        djnz .s
.h:     ld a,(V_N)
        ld e,a
        ld a,(V_SHOWN)
        sub e
        jr c,.d
        jr z,.d
        ld b,a
        ld c,0x57               ; not-address: the sprite attribute port
        xor a
.hd:    out (c),a
        out (c),a
        out (c),a
        out (c),a
        djnz .hd
.d:     ld a,(V_N)
        ld (V_SHOWN),a
        call sm_commit
        xor a
        ld (V_N),a
        ld a,(V_HALF)
        xor 64
        ld (V_HALF),a
        ret

; guard: the copy and the new offset must come together while the beam is off the street's lines. The copy at 28 MHz
; takes 34 lines. Before line 6 or from line 250: this frame shows it (V_EARLY 1); lines 128-185: the next one does;
; else wait (the frame interrupt comes at line 248, or 224 at 60 Hz: not in the middle of the copy, which has it off).
guard:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E               ; not-address: NextREG number, video line high
        out (c),a
        inc b
        in a,(c)
        rrca
        jr c,.early
        dec b
        ld a,0x1F               ; not-address: NextREG number, video line low
        out (c),a
        inc b
        in a,(c)
        cp 6
        jr c,.early
        cp 128
        jr c,guard
        cp 186
        jr c,.late
        cp 250
        jr c,guard
.early: ld a,1
        jr .s
.late:  xor a
.s:     ld (V_EARLY),a
        ret
smooth: db 1                    ; 1 the street glides, 0 the game's own 4-pixel steps (NXC option)
paper_rgb:                      ; RRRGGGBB of the Spectrum colours 0-7, then bright 0-7
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; class n: index 16 n + 1 = ink, 16 n + 2 = paper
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
        inc hl
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 4
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
neg_depth:
        nextreg 0x15,0x01       ; sprites on, S over L over U, sprite 127 on top: later drawn in front
        nextreg 0x1C,2          ; the sprite clip window from its first value: as the street's (x 4-251)
clip_x: nextreg 0x19,EDGE       ; the option without smooth scrolling: 0, 255
        nextreg 0x19,255-EDGE
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x4A,0          ; what shows behind a clipped ULA: black
        nextreg 0x62,0          ; the Copper stopped, index 0
        nextreg 0x61,0
        ld hl,coplist
        ld b,coplist_end-coplist
.c:     ld a,(hl)
        nextreg 0x60,a
        inc hl
        djnz .c
        ret
; the street's lines (48-127) with their own scroll and clip; the text, the compass and the frame with none.
; The Copper counts the left border of line n + 1 as line n: a WAIT at H 40 (dot 320) is in the right border.
coplist:
        db 0x80|(40<<1),47
        db 0x26,0               ; data at byte COP_X
        db 0x68,0               ; data at byte COP_H: bit 2 = half a pixel more to the left
        db 0x1C,4, 0x1A,EDGE, 0x1A,255-EDGE
        db 0x80|(40<<1),127
        db 0x26,0, 0x68,0
        db 0x1C,4, 0x1A,0, 0x1A,255
        db 0xFF,0xFF
coplist_end:
colours:                        ; RRRGGGBB ink, paper: 0 -, 1 the hero, 2 street people, 3 -
        db 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
setup_end:

        SAVEBIN "dund_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dund_page.bin",0,page_end
        SAVEBIN "dund_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

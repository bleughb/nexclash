; Navy Moves, part 1 (Dinamic, 1988, 48K) - every moving figure as hardware sprites. Engine nexclash/navy_moves.py, facts and
; decisions games/navy_moves.md, places docs/sites/navy_moves.json (SITE_* names); hardware values are HW_* names.
;
; The game draws scenery and figures into a buffer (240 x 96) and copies it to the screen, about 7 times a second. In the build:
; - its two figure plotters start in a hook that notes the picture (record, place, way round, the lines it may show in);
; - zones 2 and 3: that hook turns the plotter's own two stores into loads: the plotter does all its work in its own time and writes
;   nothing. For a piece of scenery (the water surface, the dock's ground: told by the return address) the stores stay stores;
; - zone 1: the game never empties all of its buffer, so there the buffer stays the original's to the byte, figures and all, and
;   the window is made from the only scenery it has, the five waves, noted like the figures;
; - every copy of the buffer is a hook: the noted pictures' patterns go to the half of the sprite memory that is not on show;
;   then the beam is waited for until it has left the window; then sprites and window change in one go at 28 MHz with
;   interrupts off, never while line 248 (the frame interrupt) can come; then the time that is left of the original's slow
;   copy is waited out (asm/lib/hlib_pace.asm), less what the notes took;
; - the notes are dropped where the game drops its figures: the end of its undo, and the buffer emptied;
; - the one place that clears the screen itself clears the window first, then takes every sprite off, then goes on; the page between
;   two zones wipes the window on the screen too: every sprite off after it;
; - the front waves of zone 1 hide the boat: they stay scenery and are shown a second time as sprites, in the game's order.
; The hook page is at slot 0 only while a hook runs. The game reads ROM bytes for its random numbers (0xF4D3), so the ROM is
; back for the game; its interrupt handler reads 0x0400-0x04FF only (sound noise): those bytes are in the hook page too, and
; interrupts stay on in every hook but for the change itself. R: the handler's noises read it, so every hook gives it back as the
; original leaves it (rfix), the fetches of an interrupt inside the hook counted in.
        DEVICE ZXSPECTRUMNEXT

        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

PAGE    EQU 24                  ; not-address: Next page of the hooks (slot 0 while one runs)
PATPAGE EQU 25                  ; not-address: first Next page of the patterns (slot 1 while they are sent)
WORKPAGE EQU 33                 ; not-address: the last of them: its second half is the work area of zone 1's window
SEA     EQU 0x3000              ; not-address: 20 lines x 32 bytes: the waves
RINGS   EQU 0x3300              ; not-address: 4 x 180 bytes: the waves' black rings, by the engine
SRCS    EQU 0x3600              ; not-address: 54 words: where each line of the lower six rows comes from, by the engine
MOST    EQU 100                 ; not-address: sprites
FULL    EQU 64                  ; not-address: notes, and patterns of one half of the sprite memory
SPRP    EQU 0x57                ; not-address: the sprite attribute port
PATP    EQU 0x5B                ; not-address: the sprite pattern port
NL      EQU 312                 ; not-address: lines a frame, 48K, 50 Hz
NOTECOST EQU 24                 ; not-address: what a noted picture costs at 3.5 MHz, 1/16 lines

; R as the original has it: read, k added, bit 7 kept. k = the original's opcode fetches - the hook's up to and with LD A,R - those
; after LD R,A. A, F and C are lost
        MACRO R_ADD k           ; interrupts off, or in the interrupt routine
        ld a,r
        R_SET k
        ENDM
        MACRO R_FIX k           ; interrupts as they come (rfix). B is lost too
        ld b,(k) - 3            ; not-address: LD B and CALL before the read, RET after the write
        call rfix
        ENDM
        MACRO R_SET k           ; the same for a value read before
        ld c,a
        add a,k
        xor c
        and 0x7F
        xor c
        ld r,a
        ENDM

; ---- entry stubs in game RAM nobody uses -------------------------------------------------------------------------------------
        ORG SITE_SCRATCH_AREA
stubs:
f_hook: db 0                    ; 1 while a hook runs at 28 MHz (the handler then runs at the caller's speed)
f_notes: db 0x80                ; pictures noted + 0x80: never the 0 the game has there, so a state check knows the byte as the build's
s_note: nextreg HW_NR_MMU0,PAGE
        jp note
x_note: nextreg HW_NR_MMU0,0xFF
        ld a,(hl)
        and 0x3F
        ld c,a
        jp SITE_PLOTTER_ENTRY + 4
s_fig1: nextreg HW_NR_MMU0,PAGE
        jp fig1
x_fig1: nextreg HW_NR_MMU0,0xFF
        ld a,(hl)
        and 0x7F
        ld b,a
        jp SITE_LOCAL_BOAT_ENTRY + 4
s_clear: push af
        push bc
        ld a,0x80
        ld (f_notes),a
        R_FIX 1 - 7 - 4
        pop bc
        pop af
        ld hl,SITE_LOCAL_LIST_START
        jp SITE_LOCAL_LIST_EMPTY + 3
s_empty: push af
        push bc
        ld a,0x80
        ld (f_notes),a
        R_FIX 1 - 7 - 4
        pop bc
        pop af
        ld hl,SITE_BUFFER_BASE
        jp SITE_LOCAL_BUFFER_EMPTY + 3
s_six:  ld a,low k_six
        jr s_copy
s_ten:  ld a,low k_ten
        jr s_copy
s_all:  ld a,low k_all
        jr s_copy
s_fight: ld a,low k_fight
        jr s_copy               ; every copy comes in after the same count of fetches
s_copy: nextreg HW_NR_MMU0,PAGE
        jp copy
x_copy: nextreg HW_NR_MMU0,0xFF
        ret
s_cls:  ld hl,HW_SCREEN         ; the upper two thirds, with the window; when its last line is gone the sprites go too
        ld bc,0x1000            ; not-address: a size
        call SITE_LOCAL_CLEAR_FILL
        nextreg HW_NR_MMU0,PAGE
        call hide
        nextreg HW_NR_MMU0,0xFF
        R_FIX K_CLS
        xor a
        ld hl,HW_SCREEN + 0x1000        ; not-address: a size
        ld bc,0x0800            ; not-address: a size
        jp SITE_LOCAL_CLEAR_FILL
s_page: nextreg HW_NR_MMU0,PAGE ; the page between two zones: the window has just been wiped on the screen itself
        call hide
        nextreg HW_NR_MMU0,0xFF
        R_FIX K_PAGE
        jp SITE_LOCAL_BUFFER_EMPTY
s_isr_in: push af               ; the handler's first instructions; a hook's own time stops here
        push bc
        push de
        ld a,(f_hook)
        or a
        jr nz,.in
        R_ADD 3 - 9 - 1
        jp SITE_IRQ_HANDLER + 3
.in:    push hl                 ; the hook sets R itself
        call isr_in
        pop hl
        jp SITE_IRQ_HANDLER + 3
s_isr_out: ld a,(f_hook)
        or a
        call nz,isr_out
        ld a,r
        ld e,a
        ld hl,12                ; not-address: the interrupted address, over IY, IX, HL, DE, BC, AF
        add hl,sp
        ld a,(hl)
        sub low rfix + 1
        cp 8                    ; not-address: up to the LD R,A
        jr nc,.r
        inc hl
        ld a,(hl)
        cp high rfix
        jr nz,.r
        dec hl
        ld a,(hl)
        sub low rfix
        ld (hl),low rfix
        cp 6                    ; not-address: past the AND n, two bytes and one fetch
        jr c,.p
        dec a
.p:     ld d,a
        dec hl
        dec hl
        dec hl                  ; the interrupted B
        ld a,(hl)
        sub d
        ld (hl),a
.r:     ld a,e
        R_SET 4 - 6 - 5
        pop iy
        pop ix
        jp SITE_LOCAL_IRQ_END + 4
; R = R + B, bit 7 kept. Interrupts stay on: holding them off so long at 3.5 MHz (over 32 T) can lose one. One that comes between the read and
; the write would lose its own fetches: s_isr_out sends it back to the start, the fetches already made here taken off B
rfix:   ld a,r
        ld c,a
        add a,b
        xor c
        and 0x7F
        xor c
        ld r,a
        ret
        ASSERT high rfix == high ($ - 1)
stubs_end:
K_COPY  EQU -67                 ; not-address
K_NOTE  EQU -69                 ; not-address: counts, as K_CLS, one for each way through a note
K_FIG1  EQU -71                 ; not-address
K_FRONT EQU -76                 ; not-address
K_REAR  EQU -76                 ; not-address
K_LAST  EQU -75                 ; not-address
K_WATER EQU -26                 ; not-address: the ways of a piece of scenery
K_QUAYA EQU -27                 ; not-address
K_QUAYB EQU -30                 ; not-address
K_SEE   EQU -29                 ; not-address
K_FULL  EQU -37                 ; not-address
K_PAGE  EQU -3                  ; not-address
K_CLS   EQU -12                 ; not-address: a count, found by the unit case (the hook has no branch)

; ---- the hook page -----------------------------------------------------------------------------------------------------------
        ORG 0x0000              ; not-address: slot 0
        ds 16,0                 ; not-address: nothing at the restarts
see:    db 0xFF                 ; the option "Original see-through": 3 = the pictures the game draws without a mask stay its own
V_SPD   db 0                    ; the caller's speed
V_OLD   db 0                    ; sprites on show
V_HALF  db 0                    ; the half of the pattern memory to fill next: 0 or 64
V_NEXT  db 0                    ; the next free pattern in it
V_CNT   db 0                    ; sprites of this picture
V_SP    dw 0
V_X     dw 0                    ; the figure's place, as sprite coordinates
V_Y     db 0
V_BUF   dw 0                    ; the next free byte in ATTRS
V_PASS: db 0                    ; 0: the outlines behind, 1: the figures
V_FREE  dw 0                    ; the next free place in SENT
V_TOP   db 0                    ; the lines of the figure's tile that show
V_END   db 0
V_COLS  db 0
V_CUT   db 0
V_MIRR  db 0
V_R     db 0                    ; R at the hook's start
V_RI    db 0                    ; fetches of the interrupts inside a copy's hook
V_RS    db 0                    ; R when such an interrupt began
V_FLAG  db 0
V_Z1    db 0                    ; this copy is zone 1's: the window is made from the noted waves
V_ADJ   db 0                    ; lines a frame is shorter than NL
V_PACE  ds 26,0

; the copies: list, lines, loop; first beam phase and last one the change may start at (phase 0 = line 105); the original's time
; in 1/16 lines; the clip window; the original's opcode fetches from the site to its caller
        MACRO KIND lst,n,loop,a1,a2,time,x1,y1,rk
        dw lst
        db n
        dw loop
        db a1,a2
        dw time
        db x1,y1
        db (rk + K_COPY) & 0x7F
        ENDM
        align 16
k_six:  KIND SITE_LOCAL_ROWS_SIX,54,SITE_LOCAL_LINES_MAIN,102,227,T_SIX,8,56,54*75+4
k_ten:  KIND SITE_LOCAL_ROWS_TEN,90,SITE_LOCAL_LINES_MAIN,88,181,T_TEN,8,24,90*75+4
k_all:  KIND SITE_LOCAL_ROWS_ALL,108,SITE_LOCAL_LINES_MAIN,80,157,T_ALL,8,8,108*75+3
k_fight: KIND SITE_LOCAL_ROWS_TEN,90,SITE_LOCAL_LINES_FIGHT,98,191,T_FIGHT,72,24,90*62+3
; the original's copies: 54 / 90 / 108 x 601 T and 90 x 491 T; 40,770, 64,480 and 53,890 T measured where buffer and screen are
; contended memory, as on a Next at 3.5 MHz. Half of that difference is given: the rest is what the interrupt's and the plotters'
; hooks cost and nothing here measures (whole passes then last as long as the original's: games/navy_moves.md, Pace)
T_SIX   EQU 2616                ; not-address: 36,620 T
T_TEN   EQU 4235                ; not-address: 59,290 T
T_ALL   EQU 5083                ; not-address: 71,160 T
T_FIGHT EQU 3503                ; not-address: 49,040 T

HLIB_V_PACE EQU V_PACE
HLIB_PACE_NL EQU NL
        INCLUDE "lib/hlib_pace.asm"

        ASSERT $ <= 0x0400      ; not-address: the ROM bytes the game's noise reads
        ORG 0x0400              ; not-address: as above, filled in by the engine
        ds 0x100,0              ; not-address: as above

; ---- 0xC3DD, zones 2 and 3: HL = record, D = x / 2, E = line; A, F, B, C are free ---------------------------------------------
note:   ld (V_BC),bc
        pop bc
        push bc
        ld a,b
        cp high (SITE_LOCAL_WATER_CALL + 3)
        jr z,.water
        cp high (SITE_LOCAL_QUAY_CALL_A + 3)
        jr z,.quay
.fig:   ld a,(see)
        ld c,a
        ld a,(SITE_LOCAL_MASK_MODE)
        cp c
        ld b,K_SEE - 3          ; not-address: as in R_FIX
        jr z,.scen
        call record
        ld a,K_FULL - 3         ; not-address
        jr z,.full              ; no room (never seen): the game draws it
        ld a,(SITE_LOCAL_CLIP_TOP)
        ld (bc),a
        inc c
        ld a,(SITE_LOCAL_CLIP_BOTTOM)
        ld (bc),a
        ld a,0x7E               ; LD A,(HL)
        ld (SITE_PLOTTER_WRITE),a
        ld (SITE_LOCAL_PLOTTER_COLOUR),a
        R_FIX K_NOTE
        ld bc,(V_BC)
        jp x_note
.water: ld a,c
        cp low (SITE_LOCAL_WATER_CALL + 3)
        jr nz,.fig
        ld b,K_WATER - 3        ; not-address
        jr .scen
.quay:  ld a,c
        cp low (SITE_LOCAL_QUAY_CALL_A + 3)
        jr z,.qa
        cp low (SITE_LOCAL_QUAY_CALL_B + 3)
        jr nz,.fig
        ld b,K_QUAYB - 3        ; not-address
        jr .scen
.full:  ld b,a
        jr .scen
.qa:    ld b,K_QUAYA - 3        ; not-address
.scen:  ld a,0x77               ; LD (HL),A
.set:   ld (SITE_PLOTTER_WRITE),a
        ld (SITE_LOCAL_PLOTTER_COLOUR),a
        call rfix               ; B: each way's own count
        ld bc,(V_BC)
        jp x_note

; a picture into the list -> BC = its place for the lines it may show in; Z: the list is full
record: ld a,(f_notes)
        cp FULL + 0x80
        ret z
        ld c,a
        inc a
        ld (f_notes),a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,high NOTES
        adc a,0
        ld b,a
        ld a,l
        ld (bc),a
        inc c
        ld a,h
        ld (bc),a
        inc c
        ld a,d
        ld (bc),a
        inc c
        ld a,e
        ld (bc),a
        inc c
        ld a,(hl)
        and 0x80                ; turned round now
        ld (bc),a
        inc c                   ; NZ
        ret

; ---- 0xD327, zone 1: HL = record, E = x / 4, D = line. Flags of a note: 1 this plotter's scale, 2 a wave, 4 with its black ring,
; 8 in front of the boat: shown as sprites too ------------------------------------------------------------------------------------
fig1:   ld (V_BC),bc
        pop bc
        push bc
        ld a,b
        cp high (SITE_LOCAL_WAVE_CALL + 3)
        jr z,.wave
        cp high (SITE_LOCAL_WAVE_END_CALL + 3)
        jr z,.last
.fig:   R_FIX K_FIG1            ; from here on every way is as long as the next
        ld a,1
.rec:   ld (V_FLAG),a
        call record
        jr z,.out               ; no room (never seen)
        dec c
        ld a,(V_FLAG)
        push hl
        ld h,b
        ld l,c
        or (hl)
        ld (hl),a
        pop hl
        inc c
        xor a
        ld (bc),a
        inc c
        ld a,(SITE_LOCAL_BOAT_BOTTOM + 1)
        dec a
        ld (bc),a
.out:   ld bc,(V_BC)
        jp x_fig1
.wave:  ld a,c
        cp low (SITE_LOCAL_WAVE_CALL + 3)
        jr nz,.fig
        ld a,(SITE_LOCAL_MASK_SPREAD)
        or a
        jr z,.rear
        R_FIX K_FRONT
        ld a,1 + 2 + 4 + 8
        jr .rec
.rear:  R_FIX K_REAR
        ld a,1 + 2
        jr .rec
.last:  ld a,c
        cp low (SITE_LOCAL_WAVE_END_CALL + 3)
        jr nz,.fig
        R_FIX K_LAST
        ld a,1 + 2 + 4
        jr .rec

; ---- a copy of the buffer: A = its line in the table (low byte); the original leaves AF, BC, DE, HL as the line loop does --------
copy:   ld b,a
        push af                 ; the line loop leaves S, Z and carry as they came
        pop hl
        ld a,l
        ld (V_F),a
        xor a
        ld (V_RI),a
        ld a,b
        ld (V_SP),sp
        ld sp,STACK
        push ix
        push iy
        ld h,high k_six
        ld l,a
        push hl
        pop ix                  ; IX = the copy's line in the table
        HLIB_SPEED_IN_ABC V_SPD
        HLIB_IFF_DI             ; a few instructions: an interrupt comes before R is read, or is one of the hook's own
        push af
        ld a,r
        ld (V_R),a
        ld a,1
        ld (f_hook),a
        pop af
        push af
        pop bc
        HLIB_IFF_EI
        ld a,c
        ld (V_IFF),a
        call hlib_pace_open
        push ix
        call figures
        call waves
        pop ix
        ; the notes' own time at the game's speed goes to the debt
        ld a,(f_notes)
        and 0x7F
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl               ; x NOTECOST
        ASSERT NOTECOST == 24   ; not-address: as computed above
        call hlib_debt_add
        ; until the beam is where the change has time: sprites and window before it comes back to the window's first line, and
        ; no frame interrupt (line 248) in between
        ld hl,0
        ld (POLLS),hl
.beam:  ld hl,(POLLS)
        dec hl
        ld (POLLS),hl
        ld a,h
        or l
        jr z,.go                ; no line counter: go on
        call hlib_now
        ld de,-105              ; not-address: phase 0 = the line after the window
        add hl,de
        bit 7,h
        jr z,.ph
        ld de,NL
        add hl,de
.ph:    ld a,h
        or a
        jr nz,.beam
        ld a,l
        cp (ix+5)
        jr c,.go
        cp 147                  ; not-address: line 252: the frame interrupt is over
        jr c,.beam
        ld a,(V_ADJ)
        add a,l
        jr c,.beam
        cp (ix+6)
        jr nc,.beam
.go:    di
        call hlib_line          ; for the tests: the line the change starts at
        ld (B_START),hl
        nextreg 0x1C,0x02       ; not-address: the clip window's first value next
        ld a,(ix+9)
        nextreg 0x19,a          ; not-address: x from
        nextreg 0x19,247        ; not-address: to
        ld a,(ix+10)
        nextreg 0x19,a          ; not-address: y from
        nextreg 0x19,103        ; not-address: to
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,SPRP
        ld hl,(V_BUF)
        ld de,ATTRS
        or a
        sbc hl,de
        ex de,hl                ; HL = ATTRS, DE = bytes
        ld a,d
        or a
        jr z,.tail
.blk:   ld b,0
        otir
        dec d
        jr nz,.blk
.tail:  ld b,e
        ld a,e
        or a
        jr z,.sent
        otir
.sent:  ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        ld a,(V_Z1)
        or a
        jr z,.whole
        ld a,b                  ; zone 1: the rows above its window (its first copy only), its last line for the registers' sake, then
        sub 54                  ; not-address: the lines of the lower six rows
        ld b,a
        call nz,.loop
        call .flags
        ld hl,SITE_LOCAL_ROWS_SIX + 53 * 4
        ld b,1
        call SITE_LOCAL_LINES_MAIN
        push af
        push bc
        push de
        push hl
        push ix
        call sea
        pop ix
        jr .shown
.whole: call .flags
        call .loop
        push af
        push bc
        push de
        push hl
.shown: call hlib_line
        ld (B_STOP),hl
.done:
        ld a,(V_CNT)
        ld (V_OLD),a
        ld a,(V_IFF)
        and 0x04                ; P/V
        jr z,.off
        ei
.off:   ld l,(ix+7)
        ld h,(ix+8)
        ld a,(V_SPD)
        call hlib_pace_wait
        di                      ; a few instructions at 28 MHz, as at the start
        ld a,(V_RI)
        add a,(ix+11)
        ld b,a
        ld a,(V_R)
        R_SET b
        xor a
        ld (f_hook),a
        ld a,(V_IFF)
        and 0x04                ; P/V
        ld a,(V_SPD)
        jr z,.o2
        ei                      ; an interrupt waits for one more instruction: the speed is the caller's then
.o2:    nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af
        pop iy
        pop ix
        ld sp,(V_SP)
        jp x_copy
.flags: ld a,(V_F)
        ld e,a
        push de
        pop af
        ret
.loop:  push hl
        ld l,(ix+3)
        ld h,(ix+4)
        ex (sp),hl
        ret

; ---- the noted pictures -> their patterns in the half not on show, their sprites in ATTRS -------------------------------------------
figures: ld hl,ATTRS
        ld (V_BUF),hl
        xor a
        ld (V_CNT),a
        ld a,(V_HALF)
        ld (V_NEXT),a
        ld hl,SENT
        ld (V_FREE),hl
        ld a,(f_notes)
        and 0x7F
        jp z,.end
        xor a                   ; first the outlines that lie behind every part of a figure, then the figures
.pass:  ld (V_PASS),a
        ld a,(f_notes)
        and 0x7F
        ld b,a
        ld iy,NOTES
.one:   push bc
        call figure
        pop bc
        ld de,8
        add iy,de
        djnz .one
        ld a,(V_PASS)
        xor 1                   ; not-address: a flag
        jr nz,.pass
.fr:    ld hl,(V_FREE)          ; a picture's patterns are this list's only
        ld a,l
        cp low SENT
        jr z,.end
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)
        ld (V_FREE),hl
        ld a,0xFF
        ld (de),a
        jr .fr
.end:   ld a,(V_HALF)
        xor FULL
        ld (V_HALF),a
        ld a,(V_CNT)            ; the sprites left over from the last picture: four 0 bytes each
        ld c,a
        ld a,(V_OLD)
        sub c
        ret c
        ret z
        ld b,a
        ld hl,(V_BUF)
        xor a
.hd:    ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        djnz .hd
        ld (V_BUF),hl
        ret

; one note at IY: +0 record, +2 D, +3 E, +4 bit 7 turned round, bit 0 zone 1's scale, +5 first line, +6 last line it may show in.
figure: ld a,(iy+4)
        and 2 + 8
        cp 2
        ret z                   ; a wave that hides nothing
        ld c,(iy+5)
        ld a,(iy+6)
        inc a
        ld b,a                  ; B = end, C = top
        ld (V_TOP),bc
        ld a,(iy+1)
        sub high SITE_GFX_TABLE
        cp HSIZE
        ret nc
        add a,a
        ld l,a
        ld h,high HTAB
        ld e,(hl)
        inc l
        ld d,(hl)
.find:  ld a,(de)
        inc de
        cp (iy+0)
        jr z,.found
        inc a
        ret z                   ; 0xFF: no such picture
        inc de
        inc de
        jr .find
.found: ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        pop ix                  ; IX = the picture: palette offset, tiles, page, address (2), slot, height, then dx, dy, dx turned
        ld a,(V_PASS)
        or a
        jr nz,.front
        bit 7,(ix+6)            ; not-address: a flag: the same of its outline behind the parts follows
        ret z
        ld a,(ix+1)
        ld e,a
        add a,a
        add a,e
        add a,7                 ; not-address: the bytes before the tiles' places
        ld e,a
        ld d,0
        add ix,de
.front:
        ld a,(iy+4)
        and 0x80
        ld (V_MIRR),a
        bit 0,(iy+4)
        jr nz,.z1
        ld a,(iy+2)
        ld e,(iy+3)
        jr .xy
.z1:    ld a,(iy+3)
        ld e,(iy+2)
.xy:    ld l,a                  ; the x step count, signed; E = line
        rlca
        sbc a,a
        ld h,a
        add hl,hl
        bit 0,(iy+4)
        jr z,.x2
        add hl,hl
.x2:    ld bc,40                ; not-address: 32 (sprite border) + 8 (window)
        add hl,bc
        ld (V_X),hl
        ld a,e
        add a,40                ; not-address: as above
        ld (V_Y),a
        ; does the game cut it at the top or the bottom inside the window?
        ld a,(ix+6)             ; height, no more than 63
        and 0x7F                ; not-address: without the flag
        ld d,a
        ld bc,(V_TOP)           ; C = top, B = end
        xor a
        ld (V_CUT),a
        ld a,e
        cp 192                  ; not-address: above the window
        jr nc,.above
        cp c
        jr c,.cut
        add a,d
        cp b
        jr z,.whole
        jr c,.whole
        ld a,b
        cp 96                   ; not-address: the window's own end: the clip window does it
        jr z,.whole
        jr .cut
.above: ld a,c
        or a
        jr z,.whole
.cut:   ld a,1
        ld (V_CUT),a
.whole: ld a,(ix+1)
        or a
        ret z
        ld c,a                  ; C = tiles
        ld a,(V_CNT)
        add a,c
        cp MOST + 1
        ret nc
        ld a,(V_CUT)
        or a
        jr nz,.send
        ld a,(ix+5)
        cp 0xFF
        jr nz,.have
.send:  ld a,(V_HALF)
        add a,FULL + 1
        ld b,a
        ld a,(V_NEXT)
        add a,c
        cp b
        ret nc                  ; no pattern left (never seen: 49 is the most)
        ld b,a
        sub c
        push af
        ld a,b
        ld (V_NEXT),a
        pop af
        push af
        call upload
        pop bc                  ; B = the first pattern's number
        ld a,(V_CUT)
        or a
        jr nz,.cutd
        ld (ix+5),b
        push ix
        pop hl
        ld de,5
        add hl,de
        ex de,hl
        ld hl,(V_FREE)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (V_FREE),hl
.cutd:  ld a,b
.have:  ld d,a                  ; D = pattern number
        push ix
        pop hl
        ld bc,7
        add hl,bc               ; HL = the tiles' places
        ld b,(ix+1)
        ld a,(V_CNT)
        add a,b
        ld (V_CNT),a
.tile:  push bc
        ld e,(hl)               ; dx
        inc hl
        ld b,(hl)               ; dy
        inc hl
        ld a,(V_MIRR)
        or a
        jr z,.dx
        ld e,(hl)
.dx:    inc hl
        push hl
        ld hl,(V_X)
        ld a,e
        rlca
        sbc a,a
        push de
        ld d,a
        add hl,de
        pop de
        ex de,hl                ; DE = x, H = pattern
        ld c,h
        ld hl,(V_BUF)
        ld (hl),e
        inc hl
        ld a,(V_Y)
        add a,b
        ld (hl),a
        inc hl
        ld a,d
        and 1
        or (ix+0)
        ld b,a
        ld a,(V_MIRR)
        rlca
        rlca
        rlca
        rlca                    ; bit 7 -> bit 3: turned in the sprite itself
        or b
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,c
        rrca
        and 0x80
        srl a
        or 0x80                 ; bit 7: 4 bits a pixel; bit 6: the odd half
        ld (hl),a
        inc hl
        ld (V_BUF),hl
        pop hl
        ld d,c
        inc d
        pop bc
        djnz .tile
        ret

; IX = the picture, A = its first pattern number: its tiles to the pattern memory, without the lines the game cuts
upload: ld bc,HW_PORT_SPRITE_SLOT
        srl a
        jr nc,.e
        or 0x80
.e:     out (c),a
        ld a,(ix+2)
        nextreg HW_NR_MMU0 + 1,a
        ld l,(ix+3)
        ld h,(ix+4)
        ld e,(ix+1)
        ld a,(V_CUT)
        or a
        jr nz,.cut
.t:     ld bc,PATP              ; 128 bytes a tile, B = 0
        ld b,128
        otir
        dec e
        jr nz,.t
        jr .done
.cut:   push iy
        push ix
        pop iy
.tc:    ld a,(V_Y)
        sub 40                  ; not-address: the line again
        add a,(iy+8)            ; + the tile's dy
        ld d,a                  ; D = the tile row's line
        inc iy
        inc iy
        inc iy
        ld b,16
.r:     push bc
        ld bc,PATP + 0x800      ; not-address: B = 8 bytes a row
        ld a,(V_END)
        dec a
        cp d
        jr c,.no
        ld a,d
        cp 192                  ; not-address: above the window
        jr nc,.no
        ld a,(V_TOP)
        dec a
        cp d
        jr c,.yes
        ld a,(V_TOP)
        or a
        jr nz,.no
.yes:   otir
        jr .n
.no:    xor a
.z:     out (c),a
        inc hl
        djnz .z
.n:     inc d
        pop bc
        djnz .r
        dec e
        jr nz,.tc
        pop iy
.done:  nextreg HW_NR_MMU0 + 1,0xFF
        ret

; ---- zone 1's window, ahead of the change: the noted waves in the game's order on 20 empty lines in the work page ------------------
waves:  xor a
        ld (V_Z1),a
        ld a,(f_notes)
        and 0x7F
        ret z
        ld b,a
        ld a,(NOTES + 4)
        and 1
        ret z
        ld (V_Z1),a
        nextreg HW_NR_MMU0 + 1,WORKPAGE
        push bc
        ld hl,SEA
        ld de,SEA + 1
        ld bc,20 * 32 - 1       ; not-address: a size
        ld (hl),0
        ldir
        pop bc
        ld iy,NOTES
.one:   push bc
        bit 1,(iy+4)
        call nz,wave
        ld de,8
        add iy,de
        pop bc
        djnz .one
        nextreg HW_NR_MMU0 + 1,0xFF
        ret
; one wave: 9 bytes a line, always on byte columns; the columns -8 to 29 are possible
wave:   ld a,(iy+3)
        sra a                   ; the first column, signed
        ld c,a
        ld b,9                  ; B = columns shown
        ld e,0                  ; E = columns left out on the left
        bit 7,a
        jr z,.right
        neg
        ld e,a
        ld a,9
        sub e
        ret z
        ret c
        ld b,a
        ld c,0
        jr .go
.right: ld a,30
        sub c
        ret z
        ret c
        cp 9
        jr nc,.go
        ld b,a
.go:    ld a,b
        ld (V_COLS),a
        ld l,(iy+0)
        ld h,(iy+1)
        ld d,0
        inc hl
        inc hl
        add hl,de               ; HL = the picture's bytes
        push hl
        ld a,(iy+0)             ; which of the four: by its low byte
        ld hl,WAVELOW
        ld b,0                  ; not-address: a count
.n:     cp (hl)
        jr z,.m0
        inc hl
        inc b
        jr .n
.m0:    ld a,b
        ld hl,RINGS
        push de
        ld de,180               ; not-address: bytes of a wave's ring
        or a
        jr z,.r0
.rn:    add hl,de
        dec a
        jr nz,.rn
.r0:    pop de
        add hl,de
        push hl
        pop ix                  ; IX = its ring's bytes
        ld hl,SEA
        ld b,0
        add hl,bc
        pop de                  ; HL = place in the work lines, DE = the picture's bytes
        ld c,20                 ; not-address: lines
        bit 2,(iy+4)
        jr nz,.ring
.row:   push bc
        push hl
        ld a,(V_COLS)
        ld c,a
        ld b,0
        push de
        ex de,hl
        ldir
        pop hl
        ld c,9
        add hl,bc
        ex de,hl
        pop hl
        ld c,32
        add hl,bc
        pop bc
        dec c
        jr nz,.row
        ret
.ring:  push bc
        push hl
        push de
        push ix
        ld a,(V_COLS)
        ld b,a
.b:     ld a,(hl)
        and (ix+0)
        ld c,a
        ld a,(de)
        or c
        ld (hl),a
        inc hl
        inc de
        inc ix
        djnz .b
        pop ix
        ld de,9
        add ix,de
        pop hl
        add hl,de
        ex de,hl
        pop hl
        ld bc,32
        add hl,bc
        pop bc
        dec c
        jr nz,.ring
        ret

WAVELOW: db 0x30,0x0A,0xE4,0xBE ; not-address: the low bytes of the four waves' records

; the lower six rows of the window from the work page: screen places from the game's own line list, sources from SRCS
sea:    nextreg HW_NR_MMU0 + 1,WORKPAGE
        ld hl,SITE_LOCAL_ROWS_SIX
        ld ix,SRCS
        ld a,54                 ; not-address: lines
.l:     ld (V_COLS),a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        push hl
        ld l,(ix+0)
        ld h,(ix+1)
        inc ix
        inc ix
        call SITE_LOCAL_LINE_COPY
        pop hl
        ld a,(V_COLS)
        dec a
        jr nz,.l
        nextreg HW_NR_MMU0 + 1,0xFF
        ret

; every sprite off, for the screen's clearing: A, BC and HL are free there, DE is kept
hide:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,MOST
.h:     out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        djnz .h
        ld (V_OLD),a
        ret

; ---- the frame interrupt inside a hook: its own time does not count, and it runs at the caller's speed (it plays the sound) ------------
isr_in: call hlib_pace_hold
        HLIB_SPEED_OUT_A V_SPD
        ld a,r
        ld (V_RS),a
        ret
isr_out: ld a,r
        ld hl,V_RS
        sub (hl)
        add a,5                 ; not-address: + 15 fetches before and after, - 10 of the stubs
        ld hl,V_RI
        add a,(hl)
        ld (hl),a
        nextreg 0x07,3          ; not-address: 28 MHz again for the hook
        jp hlib_pace_resume

POLLS:  dw 0
V_F:    db 0                    ; the caller's flags
V_IFF:  db 0                    ; the caller's IFF: P/V of LD A,I
V_BC:   dw 0                    ; BC at a note's start: an interrupt just after the hook puts it on the stack
B_START: dw 0                   ; for the tests: the change's first and last line
B_STOP: dw 0
code_end:
        ASSERT $ <= 0x0C80      ; not-address: the tables
        ORG 0x0C80              ; not-address
        ds 128,0                ; not-address: the hooks' stack
STACK:
        ORG 0x0D00              ; not-address
HTAB:   ds 2 * HSIZE,0          ; not-address: by a record's high byte: a list of (low byte, picture's address), 0xFF ends it
HSIZE   EQU 36                  ; not-address: 0x75 to 0x98
        ORG 0x0E00              ; not-address
NOTES:  ds 8 * FULL,0           ; not-address
ATTRS:  ds 5 * MOST,0           ; not-address: 5 bytes a sprite, 4 for one that goes
        ds (-$) & 0xFF,0        ; not-address
SENT:   ds 2 * FULL,0                ; not-address: the pictures whose patterns this list sent: the address of their slot byte
INFO:                           ; the pictures: written by the engine from here to the page's end
        ORG 0x1FFF              ; not-address
        db 0
page_end:

; ---- start-up, once, in the loader stub ------------------------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; not-address: sprites off while they are set up
        xor a
.h:     nextreg 0x34,a          ; not-address
        nextreg 0x38,0          ; not-address
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; not-address: sprite palette 1 for writes, auto-increment
        nextreg 0x40,0          ; not-address
        ld hl,palette
        ld b,palette_end - palette
.c:     ld a,(hl)
        nextreg 0x41,a          ; not-address
        inc hl
        djnz .c
        nextreg 0x4B,0          ; not-address: colour 0 of a 4-bit picture is clear
        ld bc,0x243B            ; not-address: 60 Hz: the frame is 48 lines shorter
        ld a,5
        out (c),a
        inc b
        in a,(c)
        and 4                   ; not-address: NR 5 bit 2
        jr z,.hz
        nextreg HW_NR_MMU0,PAGE
        ld a,48
        ld (V_ADJ),a
        ld hl,264               ; not-address
        ld (V_PACE + 6),hl
        nextreg HW_NR_MMU0,0xFF
.hz:    nextreg 0x15,0x01       ; not-address: sprites on, over the ULA; the higher number in front
        ret
; 8 figure types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's one fixed colour, 2 black (outline and closed gaps), 3-15 the
; Spectrum's for painting: blue, red, magenta, green, cyan, yellow, white, then the bright ones
        MACRO TYPE body
        db 0,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0xE3,0x1C,0x1F,0xFC
        ENDM
palette:
        TYPE 0xB6               ; 0 the player: man, diver, submarine: dark white
        TYPE 0x16               ; 1 boat, enemy divers, sharks, octopus, crew, splashes: cyan
        TYPE 0xE3               ; 2 mines: bright magenta
        TYPE 0xB4               ; 3 jet-ski, its rider, crates: yellow
        TYPE 0x14               ; 4 mast, green fish: green
        TYPE 0xA0               ; 5 the monster, crane, explosions: red
        TYPE 0xB6               ; 6 shots, bubbles: white
        TYPE 0xB6               ; 7 the front waves (colours 9 and 7: the sea's own)
palette_end:
setup_end:

        SAVEBIN "navy_stubs.bin",stubs,stubs_end-stubs
        SAVEBIN "navy_page.bin",0x0000,code_end    ; not-address: the hook page up to its tables
        SAVEBIN "navy_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

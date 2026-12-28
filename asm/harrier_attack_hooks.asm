; Harrier Attack (Durell 1983, 16K) - everything that moves as hardware sprites BEHIND the screen's ink.
; Engine nexclash/harrier_attack.py, facts games/harrier_attack.md, sites docs/sites/harrier_attack.json
; (every game address is a SITE_* name).
;
; Every picture is one 8x8 cell of the printer (local.figure.print) and every figure stands on the sky's paper (5). The game
; reads the attributes back as its collision map, so they stay the original's; the 8 bytes of a figure are printed as 0. The
; sky's colour is see-through and the sprites lie between the screen and the sky, so clouds, ground and panel hide them.
;   h_print  the printer from its cloud test on: a figure goes into the map (GRID), its pixels stay 0
;   h_bump   the frame's scroll begins: the map scrolls too (its first column moves, the new one is empty)
;   h_shift  the scroll is done: sprites placed        h_tail   the frame is drawn: sprites placed
;   h_crash  the pieces of a crash took a step         h_land   the landing Harrier is printed
;   h_pilot  the pilot fell a cell (landing loops)     h_hide   play ends: all hidden, map empty
; GRID: 16 rows of 32 codes, a ring in each row (off = the first column). A figure leaves the map when its cell's attribute is
; no longer the figure's. The Harrier, his rocket and the crash pieces come from the game's variables.
; The pictures are all in sprite memory from the start. The hooks keep every register, the speed and R (the game draws its
; chances from R: card patch.preserve-r). An interrupt inside a hook goes through IM 2 (irq), which counts its fetches: the
; hook's last LD R,A would lose them. The switch stands before R is read and behind R's setting (irq leaves R as IM 1 would).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

P_ATTR  EQU 0x57                ; not-address: sprite attribute port (low byte)
SKY     EQU 45                  ; not-address: the sky's attribute
CLOUD   EQU 47                  ; not-address: a cloud's attribute: the printer leaves such a cell alone
XORED   EQU 5                   ; not-address: a crash piece over a cell turns its attribute by this
OWN     EQU 0xFF                ; not-address: FATTR: shown from the game's variables, never through the map
MAXG    EQU 110                 ; not-address: sprites of the map; from here on pieces, rocket, Harrier
ROWS    EQU 16                  ; not-address: rows of the play area
LIB     EQU 26                  ; not-address: Next page of the patterns
PSLOT   EQU 0x57                ; not-address: NextReg of MMU slot 7
LIBAT   EQU 7*0x2000            ; not-address: slot 7's first byte
ROW_PIECE EQU 0x20              ; not-address: palette rows of the figures without a map code
ROW_ROCKET EQU 0x60             ; not-address: the same
ROW_PLANE EQU 0x00              ; not-address: the same
GAME_I  EQU 0x3F                ; not-address: I as the game runs (IM 1: the ROM's own routine)
IRQ_PAGE EQU 0x9D               ; not-address: I inside the hooks: 257 bytes of IRQ_BYTE there
IRQ_BYTE EQU 0x9C               ; not-address: so the vector is irq at 0x9C9C
; R as the original leaves it: M1 counts (hooklib.r_check)
R_PRINT EQU 62                  ; not-address: a count
R_CLOUD EQU 113                   ; not-address: a count
R_BUMP  EQU 109                  ; not-address: a count
R_SHIFT EQU 109                  ; not-address: a count
R_TAIL  EQU 109                  ; not-address: a count
R_CRASH EQU 109                  ; not-address: a count
R_LAND  EQU 108                  ; not-address: a count
R_PILOT EQU 108                  ; not-address: a count
R_HIDE  EQU 109                  ; not-address: a count

        ORG SITE_SCRATCH_AREA
GRID:   DS 512
FATTR:  DS 256                  ; code -> the attribute that makes it a figure (the build fills the tables)
FROW:   DS 256                  ; code -> palette row
FAT3:   DS 256                  ; code -> sprite attribute byte 3
FAT4:   DS 256                  ; code -> sprite attribute byte 4
ROWF:   DS 16                   ; a row of the map holds something: only such rows are read

HLIB_V_R EQU vr
; R: own interrupt routine: irq (below) adds the fetches of an interrupt inside a hook to vr
        INCLUDE "lib/hlib_r.asm"

; an interrupt inside a hook is taken through irq (the counts of R: 7 fetches each way)
        MACRO IM_IN
        ld (im_a),a
        ld a,IRQ_PAGE
        ld i,a
        im 2
        ld a,(im_a)
        ENDM
        MACRO IM_OUT            ; no stack: h_land's lies above the game's by then
        ld (im_a),a
        ld a,GAME_I
        im 1                    ; before I: an interrupt with IM 2 and the game's I would take its vector from the ROM
        ld i,a
        ld a,(im_a)
        ENDM

; ---- the printer: B = code, C = attribute, H = row, L = column, DE = attribute address; the stack: its caller ----------
h_print:
        IM_IN
        HLIB_R_IN
        HLIB_SPEED_IN speed
        push hl
        ld h,FATTR>>8
        ld l,b
        ld a,(hl)
        pop hl
        ld (blank),a
        inc a
        jr z,.own
        dec a
        cp c
        ld a,b
        jr z,.fig
        xor a
        ld (blank),a
.fig:   ld (val),a
        ld a,h
        cp ROWS
        jr nc,.own
        push hl
        ld a,(val)
        or a
        jr z,.none
        push hl
        ld l,h
        ld h,ROWF>>8
        ld (hl),a
        pop hl
.none:  ld a,(off)
        add a,l
        and 31
        ld l,a
        ld a,h
        rrca
        rrca
        rrca
        ld h,a
        and 0xE0
        or l
        ld l,a
        ld a,h
        and 1
        add a,GRID>>8
        ld h,a
        ld a,(val)
.neg_map: ld (hl),a
        pop hl
.own:   ld a,(de)
        cp CLOUD
        jp z,.cloud
        ld a,c
        ld (de),a
        push hl
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,SITE_LOCAL_CHARBASE
        add hl,de
        ex de,hl                ; DE = the character
        pop hl
        ld a,h
        rrca
        rrca
        rrca
        and 0xE0
        or l
        ld l,a
        ld a,h
        and 0x18
        or HW_SCREEN>>8
        ld h,a                  ; HL = the cell
        ld c,l
        ld a,(blank)
        ld b,0
.neg_bare: or a
        jr nz,.bare
        DUP 8
        ld a,(de)
        ld (hl),a
        inc de
        inc h
        EDUP
        jr .done
.bare:
        DUP 8
        ld a,(de)
        ld (hl),b
        inc de
        inc h
        EDUP
.done:  HLIB_SPEED_OUT speed
        push af
        ld a,R_PRINT
.r:
.neg_r: call hlib_r_set
        pop af
        HLIB_R_OUT
        IM_OUT
        ret
.cloud: HLIB_SPEED_OUT speed
        push af
        ld a,R_CLOUD
        jr .r

; ---- the scroll begins ------------------------------------------------------------------------------------------------
h_bump: IM_IN
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN speed
        ld a,(off)
.neg_off: inc a
        and 31
        ld (off),a
        dec a
        and 31
        ld l,a                  ; the column that comes in at the right
        ld h,GRID>>8
        ld de,32
        ld b,ROWS
        xor a
.neg_col: ld (hl),a
        add hl,de
        djnz .neg_col
        HLIB_SPEED_OUT speed
        pop hl
        pop de
        pop bc
        ld a,R_BUMP
        call hlib_r_set
        pop af
        ld a,(SITE_LOCAL_STATE_STAGE)
        HLIB_R_OUT
        IM_OUT
        ret

; ---- the places where the sprites are set -------------------------------------------------------------------------------
h_shift: IM_IN
        HLIB_R_IN
        push af
        ld a,0xFF               ; not-address: all bits: yes
        ld (live),a
        ld (plane),a
        ld a,R_SHIFT
        call place
        pop af
        HLIB_R_OUT
        IM_OUT
        jp SITE_LOCAL_BOMB_STEP

h_tail: IM_IN
        HLIB_R_IN
        push af
        ld a,R_TAIL
        call place
        pop af
        HLIB_R_OUT
        IM_OUT
        jp SITE_KEYS_READ

h_crash: IM_IN
        HLIB_R_IN
        push af
        ld a,(SITE_LOCAL_STATE_DEAD)
        or a
        ld a,R_CRASH
        jr nz,.go
        call hlib_r_set         ; nobody crashed: nothing to show
        jr .out
.go:    call place
.out:   pop af
        ld a,(SITE_LOCAL_STATE_PLACE)
        HLIB_R_OUT
        IM_OUT
        ret

h_land: IM_IN
        HLIB_R_IN
        push af
        xor a
        ld (plane),a            ; the landing Harrier is in the map
        ld a,R_LAND
        call place
        pop af
        HLIB_R_OUT
        IM_OUT                  ; a held interrupt is taken here, with the game's word still on the stack
        pop hl
        ld a,(SITE_LOCAL_STATE_LANDING)
        jp SITE_LOCAL_LAND_DRAWN+4

h_pilot: call SITE_LOCAL_PILOT_STEP
        IM_IN
        HLIB_R_IN
        push af
        ld a,R_PILOT
        call place
        pop af
        HLIB_R_OUT
        IM_OUT
        ret

h_hide: IM_IN
        HLIB_R_IN
        push af
        push bc
        push hl
        ld hl,GRID
        xor a
        ld (live),a
        ld (plane),a
        ld b,a
.neg_clr: ld (hl),a
        inc l
        djnz .neg_clr
        inc h
.b:     ld (hl),a
        inc l
        djnz .b
        pop hl
        pop bc
        ld a,R_HIDE
        call place
        pop af
        HLIB_R_OUT
        IM_OUT
        jp SITE_LOCAL_PLAY_END

; place: every figure's sprite set, the others hidden. A = R's delta. AF lost.
place:  push bc
        push de
        push hl
        HLIB_SPEED_IN speed
        push af
        call scan
        pop af
.neg_spd: HLIB_SPEED_OUT speed
        call hlib_r_set
        pop hl
        pop de
        pop bc
        ret

scan:   xor a
        ld (nspr),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld b,a
.r:     ld h,ROWF>>8
        ld l,b
        ld a,(hl)
        or a
        jp z,.skip
        push bc
        ld a,(nspr)
        ld (was),a
        ld a,b
        rrca
        rrca
        rrca
        ld h,a
        and 0xE0
        ld l,a
        ld a,h
        and 1
        add a,GRID>>8
        ld h,a
        DUP 32
        ld a,(hl)
        or a
        call nz,cell
        inc l
        EDUP
        pop bc
        ld a,(nspr)
        cp MAXG
        jr nc,.skip
        ld c,a
        ld a,(was)
        cp c
        jr nz,.skip
        ld h,ROWF>>8
        ld l,b
        ld (hl),0               ; nothing in this row
.skip:  inc b
        ld a,b
        cp ROWS
        jp nz,.r
        ld a,(nspr)             ; the sprites of the time before that are left over
        ld c,a
        ld a,(nprev)
        sub c
        jr z,.same
        jr c,.same
        ld b,a
.neg_left: call nospr
        djnz .neg_left
.same:  ld a,c
        ld (nprev),a
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,MAXG
        out (c),a
; the pieces of the crash, the rocket, the Harrier
        ld hl,SITE_LOCAL_PIECES
        ld b,3
.p:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        inc hl
        inc hl
        ld a,(SITE_LOCAL_STATE_DEAD)
        cp 2
        jr nz,.no
        ld a,(live)
        and (hl)
        and 1
        jr z,.no
        ld a,e
.m:     cp 79                   ; not-address: codes past the wreck's last: the wreck's again
        jr c,.k
.neg_code: sub 3
        jr .m
.k:     cp 77                   ; not-address: the two shared with the enemy's wreck have their own pictures here
        jr c,.q
        add a,27                ; not-address: codes 104, 105
.q:     ld e,a
        ld d,ROW_PIECE
        push hl
        call spr
        pop hl
        jr .pn
.no:    call nospr
.pn:    inc hl
        inc hl
        pop bc
        djnz .p
        ld a,(live)
        ld c,a
        ld a,(SITE_LOCAL_STATE_ROCKET)
        and c
        jr z,.nr
        ld a,(SITE_LOCAL_STATE_ROCKET+3)
        cp 3
.neg_early: jr c,.nr
        ld bc,(SITE_LOCAL_STATE_ROCKET+1)
        ld e,93                 ; not-address: the rocket's code
        ld d,ROW_ROCKET
        call spr
        jr .h
.nr:    call nospr
.h:     ld a,(plane)
        or a
        jr z,.nh
        ld a,(SITE_LOCAL_STATE_DEAD)
        cp 2
.neg_hit: jr nc,.nh
        ld bc,(SITE_LOCAL_STATE_PLANE)
        ld e,102                ; not-address: the Harrier's codes 102, 103
        ld d,ROW_PLANE
        push bc
        call spr
        pop bc
        inc c
        ld e,103                ; not-address: a code
        ld d,ROW_PLANE
        jr spr
.nh:    call nospr
; nospr: the selected sprite hidden, the next one selected. A lost.
nospr:  xor a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        ret

; cell: HL = a place of the map, A = its code: a sprite if the cell's attribute still is the figure's, else out of the map.
; Keeps HL.
cell:   ld e,a
        push hl
        ld a,(off)
        ld d,a
        ld a,l
        sub d
        and 31
        ld c,a                  ; C = column
        ld a,l
        and 0xE0
        or c
        ld l,a
        ld a,h
        sub GRID>>8
        ld d,a
        add a,HW_ATTR>>8
        ld h,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        bit 0,d
        jr z,.t
        or 8
.t:     ld b,a                  ; B = row
        ld a,(hl)               ; the attribute
        ld h,FATTR>>8
        ld l,e
        cp CLOUD
        jr z,.ok
        cp (hl)
        jr z,.ok
        xor XORED
        cp (hl)
        jr z,.ok
        cp SKY^XORED
        jr nz,.drop
        ld a,e                  ; a cell of the hit enemy that the game took back: it stays till the wreck comes
        and 0xFE
        cp 88                   ; not-address: codes 88, 89
        jr nz,.drop
        ld a,(SITE_LOCAL_STATE_ENEMY)
        cp 3
        jr z,.ok
.drop:
.neg_drop: pop hl
        ld (hl),0
        ret
.ok:    ld a,(nspr)
        cp MAXG
        jr nc,.full
        inc a
        ld (nspr),a
        ld h,FROW>>8
        ld d,(hl)
        call spr
.full:  pop hl
        ret

; spr: the selected sprite = code E at column C, row B, palette row D; the next one selected. A, D, HL lost.
spr:    ld a,c
        add a,a
        add a,a
        add a,a
        add a,31                ; not-address: 32 + 8 * column - the picture's margin of one dot
        out (P_ATTR),a
        ld a,0
        adc a,d
        ld d,a
        ld a,b
        add a,a
        add a,a
        add a,a
.neg_y:  add a,31                ; not-address: the same for the row
        out (P_ATTR),a
        ld a,d
        out (P_ATTR),a
        ld h,FAT3>>8
        ld l,e
.neg_show: ld a,(hl)
        out (P_ATTR),a
        inc h
        ld a,(hl)
        out (P_ATTR),a
        ret

vr:     DS 3
irq_r:  DB 0
irq_a:  DB 0
im_a:   DB 0
speed:  DB 0
off:    DB 0
val:    DB 0
blank:  DB 0
live:   DB 0
plane:  DB 0
nspr:   DB 0
nprev:  DB 0
was:    DB 0

; ---- the interrupt inside a hook: the ROM's routine as in IM 1; the fetches of the original's interrupt (1 + routine) are
; added to the hook's R (entry and, if already worked out, the one to set); R goes on as IM 1 would have left it.
        ORG IRQ_BYTE*0x101
irq:    push af
        ld a,r
        ld (irq_r),a
        pop af
        rst 0x38                ; the ROM's routine (it ends EI / RET)
        push af
        push bc
        ld a,r
        ld (irq_a),a
        ld b,a
        ld a,(irq_r)
        ld c,a
        ld a,b
        sub c
        sub 6                   ; not-address: a count: what irq itself fetched between the two readings, less the acknowledge
        ld c,a
        ld a,(vr)
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b                   ; bit 7 as it was
.neg_vr: ld (vr),a
        ld a,(vr+1)
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
        ld (vr+1),a
        ld a,(irq_a)
        ld b,a
        sub 13                  ; not-address: a count: irq's own fetches, those still to come too
        xor b
        and 0x7F
        xor b
        ld r,a
        pop bc
        pop af
        ret

        ORG IRQ_PAGE*0x100
        DS 257,IRQ_BYTE
hook_end:

; ---- start-up, called once by the stub ------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0
        nextreg 0x14,0xE3       ; not-address: the see-through colour
        nextreg 0x4A,0x16       ; behind everything: the computer's cyan, the sky
        nextreg 0x43,0          ; the screen's first palette, all 32 entries: a machine may hold the see-through value in any
        nextreg 0x40,0          ; (paper of bright black did); only ink 5 and paper 5 are see-through here
        ld hl,ula
        ld b,32
.u:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .u
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        nextreg 0x4B,0          ; entry 0 of each row: see-through
        ld hl,colours
        ld b,0                  ; not-address: 256 bytes and COLS*32-256 more
.c1:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c1
        ld b,COLS*32-256
.c2:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c2
        nextreg 0x43,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,PSLOT
        out (c),a
        inc b
        in e,(c)
        nextreg PSLOT,LIB
        ld hl,LIBAT
        ld c,0x5B               ; not-address: the pattern port
        ld d,32                 ; not-address: 32 x 256 bytes
        ld b,0
.o:     otir
        dec d
        jr nz,.o
        ld a,e
        nextreg PSLOT,a
        nextreg 0x15,0x11       ; sprites on; the screen in front, the sprites behind it
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a               ; NextReg 7 selected, as every hook leaves it
        ret
; inks 0-7, bright inks, papers 0-7, bright papers: the Next's own values of the ZX colours
ula:    DB 0x00,0x02,0xA0,0xA2,0x14,0xE3,0xB4,0xB6   ; not-address: colours
        DB 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF   ; not-address: colours
        DB 0x00,0x02,0xA0,0xA2,0x14,0xE3,0xB4,0xB6   ; not-address: colours
.neg_bright:
        DB 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF   ; not-address: colours
COLS    EQU 10                  ; not-address: palette rows
colours: DS COLS*32             ; the build stores them
setup_end:

        SAVEBIN "ha_ram.bin",SITE_SCRATCH_AREA,hook_end-SITE_SCRATCH_AREA
        SAVEBIN "ha_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

; Zombie Calavera Prologue (Ubhres Productions, 2010, 48K) - the moving figures as hardware sprites.
; Every figure is a sprite of the game's own sprite library: one entry moves it (local.sprite.move), one draws every
; changed cell (local.redraw). The build blanks the figures' graphics in the game's memory, so the library does all its
; own work in its own time and stores scenery only. After each redraw in play a hook reads each library sprite's own record
; (row, column, pixel offsets, first cell's graphic pointer) and puts four hardware sprites (18 x 18: the 16 x 16 figure
; and its 1-pixel outline) exactly where the library drew it; a small shot takes one. The explosion keeps its graphics
; and stays the library's: its sprites go off. The game has no frame sync (DI throughout): before a figure's sprites
; change the hook lets the beam pass their lines (bounded), so no figure is torn.
; The library draws a new room in four or five frames, cell by cell from the top, old figures and all. While it does (and
; when a figure goes or comes), the redraw itself calls a step before every 8 cells: a figure of the old picture goes once
; the redraw has drawn its middle, one of the new picture comes at the same point, in a second set of sprites. For that the
; redraw's own code gets a jump for the length of that one redraw. The wipe takes the figures the same way, as it blackens
; their cells. The hooks' entries live in alt ROM image 1, their work and a few bytes of state in Next page 27 (memory slot 0
; while a hook runs), 28 MHz inside; they give back every register, the flags and R.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

CHANGED EQU SITE_LOCAL_CHANGED
ROWS_ON EQU 20          ; not-address: rows of the library's play window; a figure is parked at rows 20-253
COLS_ON EQU 32          ; not-address: columns of the screen
OFFS    EQU 31          ; not-address: sprite border 32, less the outline's one pixel
SHOT    EQU 16          ; not-address: the shot's frame number (one hardware sprite)
NONE    EQU 0xFF        ; not-address: no sprite for that graphic (the explosion)
NSPR    EQU 20          ; not-address: hardware sprites in a set
SETS    EQU 2*NSPR      ; not-address: both sets
; state, page 27 in memory slot 0 while a hook runs
PAGE    EQU 27          ; not-address: the Next page
OWNPAGE EQU 0xFF        ; not-address: the ROM back
PAGE_ORG EQU 0x1000     ; not-address: in page 27: the hooks' code, behind the last pattern
v_set   EQU 0x1F00      ; not-address: in page 27: the set on show, 0 or 20
v_nset  EQU 0x1F01      ; not-address: in page 27: the set the new picture's figures go to
v_armed EQU 0x1F02      ; not-address: in page 27: the redraw calls e_step
v_diff  EQU 0x1F03      ; not-address: in page 27: a figure goes or comes
v_idx   EQU 0x1F04      ; not-address: in page 27: how far the redraw or the wipe is, in groups of 8 cells
v_sp    EQU 0x1F05      ; not-address: in page 27: the game's stack pointer, two bytes
v_slot  EQU 0x1F08      ; not-address: in page 27: seven entries, the figure now and on show, and what waits
E_NOW   EQU 0           ; group of the figure's middle (255: none), then its sprite y
E_OLD   EQU 2           ; the same of the figure on show
E_COME  EQU 4           ; group after which it is to come (255: not)
E_GO    EQU 5           ; group after which the one on show is to go (255: not)
E_SIZE  EQU 6
; a library sprite's record
S_ROW   EQU 0
S_COL   EQU 1
S_X     EQU 4
S_Y     EQU 5
S_CELL  EQU 6           ; high byte first
C_GFX   EQU 7           ; in the cell: its graphic pointer, low byte first

        ORG 0x386E
; R as the original leaves it: A = the R read at the hook's start, off the stack; delta mod 128. Keeps BC
        MACRO R_BACK delta
        pop af
        push bc
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        add a,delta
        and 0x7F
        or c
        pop bc
        ld r,a
        ENDM

; a hook's frame: every register kept, 28 MHz, page 27 in slot 0 (the game runs with
; interrupts off and nothing here needs the ROM), then body
        MACRO HOOK work
        push af
        ld a,r
        push af
        push hl
        ld hl,work
        call run
        pop hl
        ENDM
run:    push bc
        push de
        push ix
        push iy
        HLIB_SPEED_IN_SP
        nextreg 0x50,PAGE
        ld (v_sp),sp            ; the game's stack has no room for more: the hooks' own, at the end of page 27
        ld sp,0x2000            ; not-address: the end of memory slot 0
        call .go
        ld sp,(v_sp)
        nextreg 0x50,OWNPAGE
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop de
        pop bc
        ret
.go:    jp (hl)

; ---- local.loop.shown, local.room.shown, local.text.shown (CALL, 3 bytes): the LD HL,nn right after a redraw call.
; The displaced load, then every figure's sprites. Every register, the flags and R as the original: R is read 6 M1s
; after the site (CALL, LD HL, JR, PUSH AF, LD A,R), the original is 1 on, 2 follow LD R,A (POP AF, RET): 1 - 2 - 6 ----
e_loop: ld hl,8                 ; not-address: the displaced operand
        jr e_go
e_room: ld hl,5                 ; not-address: the displaced operand
        jr e_go
e_text: ld hl,1                 ; not-address: the displaced operand
        jr e_go
e_go:   HOOK show
neg_r:  R_BACK 0x79             ; not-address: -7 mod 128
        pop af
        ret

; ---- local.redraw (JP, 3 bytes): the redraw begins, every figure's record already holds its new place. A new room (rows
; 5, 10 and 15 wholly marked): all figures of the old picture go and all new ones come as the redraw reaches them. Else
; only a figure that goes or comes; the ones that only move are set after the redraw. R: read 4 M1s after the site
; (JP, PUSH AF, LD A,R), the original is 1 on, 3 follow LD R,A (POP AF, LD DE, JP): 1 - 3 - 4 ------------------------
e_start: HOOK start
        R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld de,0x4000            ; not-address: the displaced instruction
        jp SITE_LOCAL_REDRAW + 3

; ---- local.redraw.byte (JP, 3 bytes, only while a redraw is armed): before each marked group of 8 cells is drawn. R as at
; e_start ------------------------------------------------------------------------------------------------------------
e_step: HOOK step_body
        R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld bc,4                 ; not-address: the displaced instruction
        jp SITE_LOCAL_REDRAW_BYTE + 3

; ---- local.wipe.part (JP, 3 bytes): the wipe blackens 765 colour cells in three parts of 255; here in 24 of 32 (the last of
; 29), and before each the figures go whose cells are black already. A, F and HL are free here (the loop and 0x8EB5 load
; them). R: read 4 M1s after the site, 1 follows LD R,A (JP). Three parts count as the original's (2 on), the other 21 also
; give back their own PUSH, LD and the POP, DJNZ before them: 2 - 4 - 1 and -2 - 4 - 1 -----------------------------------
PARTS   EQU 24          ; not-address: parts of the wipe
e_part: HOOK part_body
        pop hl                  ; H = the R read at the hook's start
        pop af
        ld a,d
        cp high 0x5800          ; not-address: the first colour cell: a wipe begins
        jr nz,.on
        ld a,e
        or a
        jr nz,.on
        ld b,PARTS
.on:    ld a,b
        cp PARTS - 2
        ld l,0x7D               ; not-address: -3 mod 128
        jr nc,.own
        ld l,0x79               ; not-address: -7 mod 128
.own:   push bc
        ld b,32                 ; not-address: cells of a part
        dec a
        jr nz,.len
        ld b,29                 ; not-address: of the last one
.len:   ld a,h
        add a,l
        and 0x7F
        ld l,a
        ld a,h
        and 0x80
        or l
        ld r,a
        jp SITE_LOCAL_WIPE_PART + 3

; ---- local.wipe.done (JP, 3 bytes): all colours black: the figures left go, none is on show any more. Eight times a wipe,
; the first does the work. R as at e_start ---------------------------------------------------------------------------
e_black: HOOK black_body
        R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld hl,0x4000            ; not-address: the displaced instruction
        jp SITE_LOCAL_WIPE_DONE + 3

; ---- local.picture (JP, 3 bytes): the screen is filled with a picture without the library: every sprite off. R as at
; e_start ------------------------------------------------------------------------------------------------------------
e_picture: HOOK picture_body
        R_BACK 0x7A             ; not-address: -6 mod 128
        pop af
        ld de,SITE_LOCAL_PACKED_ADDRESS
        jp SITE_LOCAL_PICTURE + 3
rom_end:

; ==== the hooks' work, page 27 in memory slot 0 while a hook runs ====================================================
        ORG PAGE_ORG
show:   call scenery
        ld a,(v_armed)
        or a
        jr z,.plain
        call finish             ; what the redraw's steps left
        ld a,(v_nset)
        ld (v_set),a
        xor a
        ld (v_armed),a
        ld a,1                  ; the redraw's own LD BC,4 back
        ld (SITE_LOCAL_REDRAW_BYTE),a
        ld hl,4                 ; not-address: its operand
        ld (SITE_LOCAL_REDRAW_BYTE + 1),hl
.plain: ld iy,0x007F            ; not-address: IYl a bit a slot still to set, IYh rounds left (0: 256)
.round: ld hl,slots
.next:  ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = where the game keeps this sprite's record address
        inc hl
        ld a,d
        or a
        jr z,.end
        ld a,(v_set)
        add a,(hl)
        ld c,a                  ; C = first hardware sprite, B = how many
        inc hl
        ld b,(hl)
        inc hl
        ld a,iyl
        rrca                    ; this slot's bit: to carry and to bit 7
        ld iyl,a
        jr nc,.next
        push hl
        call record
        call figure
        pop hl
        jr c,.next              ; the beam is on it: the next round
        ld a,iyl
        and 0x7F
        ld iyl,a
        jr .next
.end:   ld a,iyl
        rrca                    ; the eighth turn: the bits are back in place
        ld iyl,a
        and 0x7F
        jr z,.done
        dec iyh
        jr nz,.round
.done:  ld hl,v_slot            ; what is on show now
        ld b,7
.k:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        inc hl
        inc hl
        djnz .k
        ret

; DE = where a record address is kept -> IX = the record
record: ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix
        ret

start:
neg_arm: ld hl,(v_sp)
        ld de,20                ; not-address: stack depth: the redraw caller's return address
        add hl,de
        ld a,(hl)
        cp low (SITE_LOCAL_ENDING_SHOW + 3)     ; before the ending picture and the title: no figure is set there
        ret z
        cp low (SITE_LOCAL_TITLE_SHOW + 3)
        ret z
        xor a
        ld (v_diff),a
        ld hl,slots
        ld iy,v_slot
.w:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.mode
        inc hl
        ld b,(hl)
        inc hl
        push hl
        call record
        call where
        pop hl
        ld (iy+E_NOW),a
        ld (iy+E_NOW+1),e
        inc a                   ; 0: none now
        ld c,a
        ld a,(iy+E_OLD)
        inc a
        jr z,.o
        ld a,c                  ; one on show: a difference when none now
        or a
        jr nz,.n
        jr .d
.o:     ld a,c                  ; none on show: a difference when one now
        or a
        jr z,.n
.d:     ld a,1
        ld (v_diff),a
.n:     ld de,E_SIZE
        add iy,de
        jr .w
.mode:  ld hl,CHANGED + 5*4 + 1
        ld a,(hl)
        ld l,low (CHANGED + 10*4 + 1)
        and (hl)
        ld l,low (CHANGED + 15*4 + 1)
        and (hl)
        inc a
        jr nz,.few
        ld a,(v_set)            ; a new room: the other set for the new figures
        xor NSPR
        ld (v_nset),a
        ld hl,v_slot
        ld b,7
.a:     ld a,(hl)               ; now
        inc hl
        inc hl
        ld d,(hl)               ; on show
        inc hl
        inc hl
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        djnz .a
        jr .arm
.few:   ld a,(v_diff)
        or a
        ret z
        ld a,(v_set)
        ld (v_nset),a
        ld hl,v_slot
        ld b,7
.b:     ld e,(hl)
        inc hl
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        ld a,e                  ; one of the two is none: that change; else nothing to do
        and d
        inc a
        jr z,.both
        ld a,e
        inc a
        jr z,.go
        ld a,d
        inc a
        jr z,.go
.both:  ld de,0xFFFF            ; not-address: nothing waits
.go:    ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        djnz .b
.arm:   ld a,1
        ld (v_armed),a
        ld a,0xC3
        ld (SITE_LOCAL_REDRAW_BYTE),a
        ld hl,e_step
        ld (SITE_LOCAL_REDRAW_BYTE + 1),hl
        ret

; IX = library sprite, B = its hardware sprites -> A = the group of 8 cells its middle is in, E = its sprite y; A = 255: none,
; or nothing of it inside the window (pixels 8-247, 0-159). Loses B, C, D, HL
where:  ld a,(ix+S_COL)
        ld c,a
        inc a
        cp COLS_ON              ; column 31 is past the window, 255 is -1
        jr nc,nowhere
        ld a,(ix+S_ROW)
        ld d,a
        add a,2                 ; rows 254 and 255 are -2 and -1
        cp ROWS_ON+2
        jr nc,nowhere
        dec b
        jr z,.shot              ; a shot is one cell: its middle is its own; else one down, one right
        inc c
        inc d
.shot:  inc d
        ld a,c                  ; 0: only its last pixels can be inside, not with a pixel offset of 0
        or a
        jp m,nowhere
        jr nz,.cin
        ld a,(ix+S_X)
        or a
        jr z,nowhere
.cin:   ld a,d
        or a
        jp m,nowhere
        jr nz,.rin
        ld a,(ix+S_Y)
        or a
        jr z,nowhere
.rin:   call graphic
        cp NONE
        jr z,nowhere
        ld a,(ix+S_ROW)
        add a,a
        add a,a
        add a,a
        add a,(ix+S_Y)
        add a,OFFS
        ld e,a
        ld a,d                  ; the middle's row + 1
        dec a
        jp p,.r
        xor a
.r:     add a,a
        add a,a
        ld d,a
        ld a,c
        rrca
        rrca
        rrca
        and 7
neg_due: add a,d
        ret
nowhere: ld a,255               ; not-address: none
        ret

step_body:
        ld a,d                  ; DE = the screen address of the group's first cell
        and 0x18
        add a,a
        add a,a
        ld d,a
; D = 32 times the third of the screen, E = the cell in it
steps:  ld a,e
        rrca
        rrca
        rrca
        and 0x1F
        or d
        ld iy,0x0200            ; not-address: IYh: not the last round
; A = how far it is: every figure whose time has come and that the beam is not on
step:   ld (v_idx),a
        ld de,slots
        ld hl,v_slot + E_COME
        ld b,7
.n:     ld a,(v_idx)
        ld c,a
        ld a,(hl)
        cp c
        jr nc,.o
        push bc
        push de
        push hl
        call come
        pop hl
        pop de
        pop bc
        jr c,.o
        ld (hl),255             ; not-address: done
.o:     inc hl
        ld a,(v_idx)
        ld c,a
        ld a,(hl)
        cp c
        jr nc,.x
        push bc
        push de
        push hl
        call go
        pop hl
        pop de
        pop bc
        jr c,.x
        ld (hl),255             ; not-address: done
.x:     push de
        ld de,E_SIZE - 1
        add hl,de
        pop de
        inc de
        inc de
        inc de
        inc de
        djnz .n
        ret

; DE = a slot's table entry: its figure in the new set. Carry: not yet, the beam
come:   ld hl,2
        add hl,de
        ld a,(v_nset)
        add a,(hl)
        ld c,a
        inc hl
        ld b,(hl)
        ld a,(de)
        ld l,a
        inc de
        ld a,(de)
        ld d,a
        ld e,l
        push bc
        call record
        pop bc
        jp figure
; the same slot's figure on show, its E_GO at HL: off. Carry: not yet, the beam
go:     dec hl
        dec hl
        ld a,(hl)               ; its sprite y
        push de
        ld e,a
        call beam
        pop hl
        ret c
        inc hl
        inc hl
        ld a,(v_set)
        add a,(hl)
        ld c,a
        inc hl
        ld b,(hl)
        jp off

; everything that still waits, at most 256 rounds
finish: ld iy,0                 ; not-address: IYh: 256 rounds
.f:     ld hl,v_slot + E_COME
        ld de,E_SIZE - 1
        ld a,255                ; not-address: nothing waits
        ld b,7
.p:     and (hl)
        inc hl
        and (hl)
        add hl,de
        djnz .p
        inc a
        ret z
        ld a,255                ; not-address: past every group
        call step
        dec iyh
        jr nz,.f
        ret

; painted scenery can be added here later: called after every redraw
scenery: ret

part_body:
        push de
        call leave
        pop de
        ld a,d                  ; DE = the next colour cell
        and 3
        rrca
        rrca
        rrca
        ld d,a
        jp steps

; every figure on show is to go, none to come
leave:  ld a,(v_set)
        ld (v_nset),a
        ld hl,v_slot + E_OLD
        ld b,7
.l:     ld a,(hl)
        inc hl
        inc hl
        ld (hl),255             ; not-address: none
        inc hl
        ld (hl),a
        inc hl
        inc hl
        inc hl
        djnz .l
        ret

black_body:
        call leave
neg_ao: call finish
; no figure is on show
none:   ld hl,v_slot + E_OLD
        ld de,E_SIZE
        ld b,7
.z:     ld (hl),255             ; not-address: none
        add hl,de
        djnz .z
        ret

picture_body:
        ld bc,SETS*256
        call off
        jr none

; IX = library sprite -> HL = the entry of its graphic's block, A = the block's first frame or NONE, E = the graphic's low
; address byte. Keeps BC, D
graphic: ld h,(ix+S_CELL)
        ld l,(ix+S_CELL+1)
        ld a,C_GFX
        add hl,a
        ld a,(ix+S_Y)
        add a,a                 ; the library moved the pointer up two bytes a pixel row
        add a,(hl)
        ld e,a                  ; E = the frame's low address byte: its high nibble names the block, bit 0 clear the second frame
        swapnib
        and 15
        ld hl,blocks
        add hl,a
        ld a,(hl)
        ret

; B sprites from C on: not shown. Carry clear
off:    ld a,c
        nextreg 0x34,a
        xor a
        nextreg 0x38,a
        inc c
        djnz off
        ret

; IX = library sprite, C = first hardware sprite, B = how many (4, or 1 for a shot). Carry: not set, the beam is on it
figure: push bc
        call where
        pop bc
        inc a
        jr z,off
        ld d,e                  ; D = its sprite y
        call graphic
        bit 0,e
        jr nz,.f1
        inc a                   ; A = frame 0-16
.f1:    ld e,d
        ld d,a
        ld a,16                 ; not-address: the second half of the table
        add hl,a
        push bc
        ld b,(hl)               ; B = palette offset << 4 (the figure type)
        push bc
        call beam
        pop bc
        jr nc,.set
        pop bc
        ret                     ; carry set: later
.set:
        ld a,(ix+S_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+S_X)
        add a,OFFS
        add hl,a                ; HL = x (9 bits)
        ld a,h
        and 1
        or b
        ld h,a                  ; H = attribute 2
        pop bc
        ld a,d
        add a,a
        or 0xC0
        ld d,a                  ; D = attribute 3 of the first two parts (pattern slot = 2 * frame)
        ld a,0x80
        call part               ; top left
        dec b
        ret z
        ld a,l
        add a,16
        ld l,a
        jr nc,.r
        inc h
.r:     ld a,0xC0
        call part               ; top right
        inc d
        ld a,e
        add a,16
        ld e,a
        ld a,0xC0
        call part2              ; bottom right
        ld a,l
        sub 16
        ld l,a
        jr nc,.l
        dec h
.l:     ld a,0x80               ; bottom left

; one 4-bit sprite: C = number (then + 1), L = x, H = attribute 2, E = y, D = attribute 3, A = attribute 4
part:
part2:  push af
        ld a,c
        nextreg 0x34,a
        inc c
        ld a,l
        nextreg 0x35,a
        ld a,e
        nextreg 0x36,a
        ld a,h
        nextreg 0x37,a
        ld a,d
        nextreg 0x38,a
        pop af
        nextreg 0x39,a
        or a                    ; carry clear: done
        ret

; E = sprite y (+32) -> carry: the beam is on the figure's lines (4 above to 19 below its top). In the last round never
; (a machine with no line counter goes on). Keeps DE, IX, IY; loses A, BC, HL
beam:   ld a,iyh
        dec a
        jr z,.last              ; the last of 256 rounds
        ld a,e
        sub 36
        ld h,a                  ; H = first line to keep clear of
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in l,(c)                ; bit 0: line 256 and up
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        bit 0,l
        jr z,.low
        cp 4                    ; the picture may have begun between the two reads (311 / 0): look again
        ret c
        sub 56                  ; not-address: 312 lines: 256-311 count as -56 to -1, the lines before the picture's first
.low:   sub h
        cp 24
        ret
.last:  or a
        ret

; record address place, first hardware sprite, how many. The higher number is in front: enemies (and the platform),
; shots, the player
slots:  dw SITE_LOCAL_ENEMY_SPRITES
        db 0,4
        dw SITE_LOCAL_ENEMY_SPRITES + 2
        db 4,4
        dw SITE_LOCAL_ENEMY_SPRITES + 4
        db 8,4
        dw SITE_LOCAL_SHOT_SPRITES
        db 12,1
        dw SITE_LOCAL_SHOT_SPRITES + 2
        db 13,1
        dw SITE_LOCAL_SHOT_SPRITES + 4
        db 14,1
neg_pl: dw SITE_LOCAL_PLAYER_SPRITE
        db 16,4
        dw 0

; by the high nibble of the graphic's low address byte: first frame number, then palette offset << 4
blocks: db 10,NONE,14,0,SHOT,4,NONE,8,NONE,12,NONE,NONE,2,NONE,6,NONE
        db 0x20,0,0x40,0,0x50,0,0,0x10,0,0x30,0,0,0,0,0,0
page_end:

; ---- start-up, called once by the stub ----------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
PATPAGE EQU 26          ; not-address: Next pages 26-27 hold the 65 patterns
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x53,PATPAGE    ; slot 3 for a moment
        ld hl,0x6000            ; not-address: memory slot 3, setup only
        ld a,32
        call up
        nextreg 0x53,PATPAGE+1
        ld hl,0x6000            ; not-address: memory slot 3, setup only
        ld a,1
        call up
        nextreg 0x53,11         ; the game's own page back
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 96
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the library's own (columns 1-30, rows 0-19)
        nextreg 0x19,8
        nextreg 0x19,247
        nextreg 0x19,0
neg_cw: nextreg 0x19,159
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; A times 256 pattern bytes from HL
up:     ld bc,0x005B            ; not-address: the sprite pattern port, 256 bytes
.b:     otir
        dec a
        jr nz,.b
        ret
; 6 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 the outline's, 3-15 the Spectrum's for painting.
; Entry 1 is black, as the original draws every figure; the builder writes the type's colour there for the coloured look
        MACRO TYPE
        db 0,0x00,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        TYPE                    ; zombie (the player)
        TYPE                    ; skeleton
        TYPE                    ; spider
        TYPE                    ; bat
        TYPE                    ; platform
        TYPE                    ; bullet
setup_end:

        SAVEBIN "zcp_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "zcp_page.bin",PAGE_ORG,page_end-PAGE_ORG
        SAVEBIN "zcp_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

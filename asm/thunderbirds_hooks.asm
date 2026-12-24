; Thunderbirds (Grandslam, 1989, 128K): the moving figures as hardware sprites over the game's own screen.
;
; The game plots each figure's ink into a back buffer (0xE000, 32 bytes x 96 rows) with a masked plotter, ANDed with a
; depth map, and copies the buffer to the screen. Three store sites of that plotter hold the figure's ink byte (ANDed
; with the depth map, so already hidden behind the foreground) in a register. The hooks note each non-zero ink byte
; (buffer address, ink, record) in a log. Before the window copy the copier's hook lays the log out in one plane for each
; figure, cuts the planes into 16 x 16 tiles and makes each non-empty tile a 4-bit sprite over exactly those pixels,
; one colour for each figure type. The original plot runs as the game wrote it, so the screen keeps every byte.
;
; The sprites and the game's copy change the picture together, on the same side of the beam: the patterns go into the
; set not shown (0-23 or 32-55) first; with the beam on the window (or close above it) the hook waits for the window's
; end; then the new set is shown, the old one hidden, and the copy runs at once at 28 MHz, ahead of the beam's next pass.
; Every call of the copier goes this way: a copy outside a pass (a room's scenery) hides the sprites with it.
;
; A figure pass runs at 28 MHz inside a pace window, and its wait gives back the original's time. That time is counted,
; not scaled from the hook's own clock (the copy gains far more from 28 MHz than the plot does): the copy and the fixed
; part, each figure shown, each store. The interrupt's handler runs at the game's own speed and stays out of the window.
; The equipment menu's passes take the same window; they show no sprites.
;
; Memory: code, tables and state in page CODE_PAGE, mapped at 0x2000 only while a hook body runs (the game never reads
; or runs the ROM). Its interrupt handler writes port 0x7FFD (the music lies in bank 6), and on the Next that write puts
; the ROM back into slots 0 and 1: v_int runs the handler and gives slot 1 back the page the interrupt found there.
; The veneers are in the ROM the game sees and in the code page, the same bytes.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24                ; not-address: a Next page number
; the original's times, sixteenths of a line at 3.5 MHz (fitted over every pass of the recording, memory contention included)
T_COPY  EQU 4216                ; not-address: the window copy
T_FIX   EQU 414                 ; not-address: a pass's save-under, plot and restore with no figure in them
T_BODY  EQU 908                 ; not-address: more for each 24 x 24 figure shown
T_SMALL EQU 673                 ; not-address: more for each 16 x 16 figure shown
T_SHIFT EQU 30                  ; not-address: more for each store of the shifted plot, less 1.625 for each pixel of its shift
T_EVEN  EQU 12                  ; not-address: more for each store of the unshifted plot
T_OWN   EQU 40                  ; not-address: the hooks' own time outside a pass's window
T_OWNC  EQU 24                  ; not-address: the same for a copy outside a pass
BEAM_LO EQU 72                  ; not-address: the first line on which a change could still be seen (the window starts at 88)
BEAM_HI EQU 184                 ; not-address: the first line behind the window
OBJ_ID  EQU 43                  ; not-address: figure numbers from here on (body type) are objects, not characters
LOG_N   EQU 320                 ; not-address: entries the log holds
PLANE_LEN EQU 128               ; not-address: 32 rows of 4 bytes
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311            ; not-address: lines a frame, 128K timing
        INCLUDE "lib/hlib_speed.asm"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_pace.asm"

; ---------------------------------------------------------------- the pass: open
; Entered from the veneer at the pass's first CALL, every register the game's. Every pass opens a window (v_open: 1 the
; main loop's, whose stores are noted; 2 another caller's: the equipment menu, no sprites).
pass_open:
        push af
        push bc
        push de
        push hl
        ld hl,0
        ld (v_nsh),hl
        ld (v_nev),hl
        ld (v_sh),hl
        add hl,sp
        ld de,10                ; not-address: the pass caller's return address, past four pushes and this CALL
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,log
        ld (v_logp),hl
        ld hl,SITE_LOCAL_PASS_CALLER_MAIN + 3
        or a
        sbc hl,de
        ld a,1
        jr z,.m
        inc a
.m:     ld (v_open),a
        call win_open
        pop hl
        pop de
        pop bc
        pop af
        ret

; win_open: 28 MHz and a pace window. AF, BC, DE, HL lost.
win_open:
        HLIB_SPEED_IN v_speed
        ld a,1
        ld (v_win),a            ; from here the interrupt runs at the game's speed and is left out of the window
        jp hlib_pace_open

; win_close: the caller's speed, then HL sixteenths of a line for the window. AF, BC, DE, HL lost.
win_close:
        HLIB_SPEED_OUT v_speed
        ld a,(v_speed)
        call hlib_pace_wait
        xor a
        ld (v_win),a
        ret

; ---------------------------------------------------------------- the pass: close (after the restore)
pass_close:
        push af
        push bc
        push de
        push hl
        xor a
        ld (v_open),a
        ld hl,(v_nsh)
        ld a,T_SHIFT
        call hlib_mul8
        push hl
        ld hl,(v_nev)
        ld a,T_EVEN
        call hlib_mul8
        pop de
        add hl,de
        ld de,T_COPY + T_FIX - T_OWN
        add hl,de
        push hl
        ld hl,(v_sh)
        ld a,13
        call hlib_mul8
        ld b,3
.q:     srl h
        rr l
        djnz .q                 ; x 1.625
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ld bc,SITE_FIGURE_TABLE + 2
.f:     ld a,(bc)               ; the figure's number
        and 0x7F
        inc c
        cp 0x7F
        jr z,.n
        ld de,T_BODY
        ld a,(bc)
        or a
        jr z,.b
        ld de,T_SMALL
.b:     add hl,de
.n:     inc c
        inc c
        inc c
        ld a,c
        cp LOW (SITE_FIGURE_TABLE + 26)
        jr nz,.f
        call win_close
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---------------------------------------------------------------- the window copy: before it, after it
; Every register kept by both.
copy_open:
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld a,(v_open)
        or a
        jr nz,.in
        ld a,3                  ; a copy outside a pass: a window of its own
        ld (v_open),a
        call win_open
.in:    call hlib_pace_tick     ; (the window can be longer than a frame: counted in parts)
        xor a
        ld (v_k),a
        ld a,(v_open)
        dec a
        call z,make_set
        ld a,(v_k)
        ld hl,v_n
        or (hl)
        call nz,present         ; neither old nor new sprites: nothing to hold together
        call hlib_pace_tick
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

copy_close:
        push af
        ld a,(v_open)
        cp 3
        jr nz,.x
        push bc
        push de
        push hl
        xor a
        ld (v_open),a
        ld hl,T_COPY - T_OWNC
        call win_close
        pop hl
        pop de
        pop bc
.x:     pop af
        ret

; beam: back when no line from BEAM_LO to BEAM_HI - 1 is on display. AF, BC, DE, HL lost.
beam:   ld de,0                 ; at most 65536 polls (no line counter: never a hang)
.p:     call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp BEAM_LO
        ret c
        cp BEAM_HI
        ret nc
        dec de
        ld a,d
        or e
        jr nz,.p
        ret

; ---------------------------------------------------------------- the interrupt inside a window
; int_in: the clock held, the game's own speed for the handler. int_out: the clock on, the speed as it was. AF, BC lost.
int_in: ld a,(v_win)
        or a
        ret z
        push hl
        ld bc,0x243B            ; not-address: the register select port
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_ispd),a
        call hlib_pace_hold
        pop hl
        ld a,(v_speed)
        nextreg 0x07,a
        ret
int_out:
        ld a,(v_win)
        or a
        ret z
        ld a,(v_ispd)
        nextreg 0x07,a
        push hl
        call hlib_pace_resume
        pop hl
        ret

; hide_all: every sprite of the set shown off. Every register kept.
hide_all:
        push af
        ld a,(v_n)
        or a
        jr z,.x
        push bc
        ld b,a
        ld a,(v_base)
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        xor a
        ld (v_n),a
        pop bc
.x:     pop af
        ret

; ---------------------------------------------------------------- the stores
; c34: the shifted plot's left byte (ink in D); c42: its right byte (ink in E); c62: the unshifted byte (ink in E).
; HL = the buffer byte, IX = the record. Every register kept. c34 and c62 count what the plot does, for the window's time.
c34:    push af
        push hl
        ld a,(v_open)
        or a
        jr z,x_hl
        ld hl,(v_nsh)
        inc hl
        ld (v_nsh),hl
        ld a,(ix+0)
        and 7
        ld hl,v_sh
        add a,(hl)
        ld (hl),a
        jr nc,.c
        inc hl
        inc (hl)
.c:     pop hl
        ld a,d
        jr note
c62:    push af
        push hl
        ld a,(v_open)
        or a
        jr z,x_hl
        ld hl,(v_nev)
        inc hl
        ld (v_nev),hl
        pop hl
        jr c42.e
x_hl:   pop hl
        pop af
        ret
c42:    push af
.e:     ld a,e
note:   or a
        jr z,x_af
        push bc
        ld c,a
        ld a,(v_open)
        dec a
        jr nz,.no               ; only the main loop's pass is noted
        push de
        ex de,hl                ; DE = the buffer byte
        ld hl,(v_logp)
        ld a,h                  ; the log is full when its pointer reaches LOG_END
        cp HIGH LOG_END
        jr nc,.ovf
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld a,ixl
        ld (hl),a
        inc hl
        ld (v_logp),hl
        jr .back
.ovf:   ld hl,v_ovf
        inc (hl)
.back:  ex de,hl
        pop de
.no:    pop bc
x_af:   pop af
        ret

; ---------------------------------------------------------------- the pass's sprites, made before the window copy
; The buffer is ready. AF, BC, DE, HL, IX, IY lost.
make_set:
; the planes cleared
        ld hl,planes
        ld de,planes + 1
        ld bc,6 * PLANE_LEN - 1
        ld (hl),0
        ldir
; the figure table: one 8-byte entry for each record: first column, top row (capped), palette offset, tile rows, plane
        ld ix,SITE_FIGURE_TABLE
        ld iy,s_tab
        ld hl,planes
        ld b,6
.rec:   ld a,(ix+0)
        rrca
        rrca
        rrca
        and 31
        ld (iy+0),a
        ld a,(ix+1)
        cp 0x78
        jr c,.y
        ld a,0x78
.y:     ld (iy+1),a
        ld c,0
        ld a,(ix+3)
        or a
        jr nz,.pal
        ld a,(ix+2)
        and 0x7F
        cp OBJ_ID
        jr c,.pal
        ld c,0x10               ; palette offset 1
.pal:   ld (iy+2),c
        ld a,(ix+2)
        and 0x7F
        ld c,0
        cp 0x7F
        jr z,.on
        inc c                   ; a 16 x 16 figure: one tile row
        ld a,(ix+3)
        or a
        jr nz,.on
        inc c                   ; a body: two
.on:    ld (iy+3),c
        ld (iy+4),l
        ld (iy+5),h
        ld de,PLANE_LEN
        add hl,de
        ld de,4
        add ix,de
        ld de,8
        add iy,de
        djnz .rec
; the log laid out in the planes
        ld iy,log
.ent:   ld hl,(v_logp)
        push iy
        pop de
        or a
        sbc hl,de
        jp z,.cut
        ld a,(iy+3)
        sub 0x0D                ; not-address: the first record's pointer's low byte (4 bytes to a record)
        add a,a                 ; 8 an entry
        ld l,a
        ld h,HIGH s_tab
        ld a,(iy+0)
        and 31                  ; the column
        sub (hl)
        jr c,.skip
        cp 4
        jr nc,.skip
        ld d,a                  ; D = the column inside the plane
        ld a,(iy+1)
        sub HIGH SITE_BUFFER_BASE
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(iy+0)
        rlca
        rlca
        rlca
        and 7
        add a,e                 ; the buffer row, 0-95
        add a,24                ; not-address: the game's address is 0xDD00 + y x 32 + x / 8: the buffer row is y - 24
        inc hl
        sub (hl)                ; the row inside the figure
        jr c,.skip
        cp 24
        jr nc,.skip
        add a,a
        add a,a
        add a,d                 ; row x 4 + column
        ld e,a
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        add a,e
        ld e,a                  ; a plane is 128 aligned: no carry
        inc hl
        ld d,(hl)
        ld l,e
        ld h,d
        ld a,(iy+2)
        push hl
        ld l,(iy+0)
        ld h,(iy+1)
        and (hl)                ; the ink the buffer still holds: a figure drawn later may have cleared it
        pop hl
        or (hl)
        ld (hl),a
.skip:  ld de,4
        add iy,de
        jp .ent
; the planes cut in tiles: sprites in the set not shown
.cut:   ld a,(v_base)
        xor 32
        ld (v_nb),a
        xor a
        ld (v_k),a
        ld iy,s_tab + 40        ; the last figure drawn first: the lowest sprite numbers are in front
        ld a,6
        ld (v_s),a
.slot:  ld a,(iy+3)
        or a
        jr z,.next
        xor a
        ld (v_tx),a
.tx:    xor a
        ld (v_ty),a
.ty:    call tile
        ld a,(v_ty)
        inc a
        ld (v_ty),a
        cp (iy+3)
        jr c,.ty
        ld a,(v_tx)
        inc a
        ld (v_tx),a
        cp 2
        jr c,.tx
.next:  ld de,-8
        add iy,de
        ld a,(v_s)
        dec a
        ld (v_s),a
        jr nz,.slot
        ret

; present: with the beam off the window the attributes in one burst, the new set on, then the old set off; the copy is next.
; AF, BC, DE, HL lost.
present:
        call beam
        ld a,(v_k)
        or a
        jr z,.old
        ld (v_s),a
        ld hl,a_tab
        ld a,(v_nb)
        ld e,a
.sp:    ld a,e
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x0557
        otir
        inc e
        ld a,(v_s)
        dec a
        ld (v_s),a
        jr nz,.sp
.old:   call hide_all
        ld a,(v_k)
        or a
        ret z                   ; none made: the set stays the one just hidden
        ld a,(v_nb)
        ld (v_base),a
        ld a,(v_k)
        ld (v_n),a
        ret

; tile: IY = the figure's entry, v_tx / v_ty the tile: its 16 x 16 pixels (two plane bytes a row) as a 4-bit pattern;
; when it holds a pixel it is shown as the next sprite of the set.
tile:   ld l,(iy+4)
        ld h,(iy+5)
        ld a,(v_ty)
        or a
        jr z,.r
        ld de,64
        add hl,de
.r:     ld a,(v_tx)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        push hl
        pop ix
        ld a,(v_nb)
        ld e,a
        ld a,(v_k)
        add a,e
        ld (v_cur),a            ; the sprite and its pattern
        ld e,a
        srl a
        bit 0,e
        jr z,.p0
        or 0x80
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x5B
        ld d,0                  ; every plane byte ORed
        ld b,16
.row:   ld a,(ix+0)
        call expand
        ld a,(ix+1)
        call expand
        inc ix
        inc ix
        inc ix
        inc ix
        djnz .row
        ld a,d
        or a
        ret z                   ; nothing in the tile: the next one takes its sprite
; the sprite: x = first column x 8 + 16 x tile column + 32, y = top row + 96 + 16 x tile row
        ld a,(v_tx)
        add a,a
        add a,a
        add a,a
        add a,a                 ; 16 x the tile column
        ld l,a
        ld h,0
        ld a,(iy+0)
        ld e,a
        ld d,0
        sla e
        rl d
        sla e
        rl d
        sla e
        rl d                    ; x 8
        add hl,de
        ld de,32
        add hl,de               ; HL = x on the sprite plane
        ld a,(v_ty)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,(iy+1)
        add a,96                ; not-address: 88 (the window's top) - 24 (buffer row = y - 24) + 32 (the sprite plane's origin)
        ld d,a                  ; D = y
        ld a,(v_k)              ; the attributes wait in a table: they are written in one burst
        ld c,a
        add a,a
        add a,a
        add a,c                 ; 5 x the sprite's place in the set
        ld c,a
        ld b,0
        push hl
        ld hl,a_tab
        add hl,bc
        pop bc                  ; BC = x on the sprite plane
        ld (hl),c               ; attribute 0: x, low 8 bits
        inc hl
        ld (hl),d               ; attribute 1: y
        inc hl
        ld a,(iy+2)
        or b                    ; palette offset, x bit 8
        ld (hl),a
        inc hl
        ld a,(v_cur)
        srl a
        or 0xC0                 ; shown, a fifth byte follows
        ld (hl),a
        inc hl
        ld a,(v_cur)
        rrca
        rrca
        and 0x40
        or 0x80                 ; a 4-bit pattern, and which half of its 256 bytes
        ld (hl),a
        ld a,(v_k)
        inc a
        ld (v_k),a
        ret

; expand: A = eight pixels (bit 7 the left) as four pattern bytes of two 4-bit pixels (1 set, 0 clear) to port C; D has
; the byte ORed in. AF, E, HL lost.
expand: ld e,a
        or d
        ld d,a
        ld a,e
        and 0xF0
        rrca
        rrca
        rrca
        ld l,a
        ld h,HIGH lut
        ld a,(hl)
        out (c),a
        inc l
        ld a,(hl)
        out (c),a
        ld a,e
        and 0x0F
        add a,a
        ld l,a
        ld a,(hl)
        out (c),a
        inc l
        ld a,(hl)
        out (c),a
        ret

code_end:
        ASSERT code_end <= 0x2F00

        ORG 0x2F00
lut:                            ; four pixels (a nibble, bit 3 the left) as two pattern bytes
        db 0x00, 0x00, 0x00, 0x01, 0x00, 0x10, 0x00, 0x11
        db 0x01, 0x00, 0x01, 0x01, 0x01, 0x10, 0x01, 0x11
        db 0x10, 0x00, 0x10, 0x01, 0x10, 0x10, 0x10, 0x11
        db 0x11, 0x00, 0x11, 0x01, 0x11, 0x10, 0x11, 0x11

; ---------------------------------------------------------------- state
        ORG 0x3000
s_tab:  ds 48                   ; 6 x 8: first column, top row, palette offset, tile rows, plane (2 bytes), 2 spare
v_open: db 0                    ; 0 no window; 1 a pass of the main loop: its stores are noted; 2 another pass; 3 a copy outside a pass
v_win:  db 0                    ; a pace window runs (its wait included)
v_ispd: db 0                    ; the speed an interrupt found
v_speed: db 0
v_ovf:  db 0                    ; notes lost to a full log (the verifier fails on it)
v_logp: dw 0
v_base: db 0                    ; the first sprite of the set shown
v_n:    db 0                    ; sprites in it
v_nb:   db 0                    ; the set being made
v_k:    db 0                    ; sprites made
v_s:    db 0
v_tx:   db 0
v_ty:   db 0
v_cur:  db 0
v_nsh:  dw 0                    ; the shifted plot's stores in the open pass
v_nev:  dw 0                    ; the unshifted plot's
v_sh:   dw 0                    ; the shifts of the first, added up
v_pace: ds 26
a_tab:  ds 5 * 24              ; the set's attributes
        ORG 0x3100
log:    ds LOG_N * 4
LOG_END EQU log + LOG_N * 4
        ASSERT LOW LOG_END == 0
        ORG 0x3980
planes: ds 6 * PLANE_LEN
planes_end:
        ASSERT planes_end <= 0x3D00
page_end:

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
; the pass's first CALL (save-under): open the window, then the call
v_pass: nextreg 0x51,CODE_PAGE
        call pass_open
        nextreg 0x51,255
        call SITE_LOCAL_PASS_SAVE_UNDER
        jp SITE_LOCAL_PASS_ENTRY + 3
; the pass's restore CALL (after the window copy): the restore, close the window, the pass's RET
v_exit: call SITE_LOCAL_PASS_RESTORE
        nextreg 0x51,CODE_PAGE
        call pass_close
        nextreg 0x51,255
        jp SITE_LOCAL_PASS_EXIT + 3
; LD (HL),A / INC L / SET 4,H
v_s34:  nextreg 0x51,CODE_PAGE
        call c34
        nextreg 0x51,255
        ld (hl),a
        inc l
        set 4,h
        jp SITE_PLOTTER_WRITE + 4
; LD (HL),A / EX DE,HL / DEC E
v_s42:  nextreg 0x51,CODE_PAGE
        call c42
        nextreg 0x51,255
        ld (hl),a
        ex de,hl
        dec e
        jp SITE_LOCAL_PLOT_STORE_RIGHT + 3
; LD (HL),A / EX DE,HL / JP the row advance
v_s62:  nextreg 0x51,CODE_PAGE
        call c62
        nextreg 0x51,255
        ld (hl),a
        ex de,hl
        jp SITE_LOCAL_PLOT_STORE_RIGHT + 3
; LD HL,buffer: the window copier is entered, from the pass or from elsewhere: the sprites, the whole copy, its RET
v_copy: nextreg 0x51,CODE_PAGE
        call copy_open
        nextreg 0x51,255
        ld hl,SITE_BUFFER_BASE
        call SITE_COPIER_ENTRY + 3
        nextreg 0x51,CODE_PAGE
        call copy_close
        nextreg 0x51,255
        ret
; the interrupt: the vector's JP comes here instead of to the game's handler (which keeps every register and ends in
; EI / RET). Slot 1 and the selected register number are read before it and put back after it. Every register kept.
v_int:  push af
        push bc
        ld bc,0x243B            ; not-address: the register select port
        in a,(c)
        push af                 ; the number a hook may have selected
        ld a,0x51
        out (c),a
        inc b
        in a,(c)
        push af                 ; the page in slot 1
        nextreg 0x51,CODE_PAGE
        call int_in
        nextreg 0x51,255
        call SITE_LOCAL_ISR_HANDLER
        nextreg 0x51,CODE_PAGE
        call int_out
        pop af
        nextreg 0x51,a
        pop af
        ld bc,0x243B            ; not-address: the register select port
        out (c),a
        pop bc
        pop af
        ret
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3D00

; ---- setup (stub bank, 0xD000): the sprite palette (colour 1 of each 16: dark white, yellow), transparency, clip window
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; a 4-bit pattern's colour 0 is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,pal
        ld b,32
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,88
        nextreg 0x19,183        ; the play window: x 0-255, y 88-183
        nextreg 0x15,0x01       ; sprites on, in front of the screen
        ret
; colour 1 of the first 16 the characters' dark white (0x41 sets the ninth bit from the two blue bits: 5,5,5 as the
; ULA's white without BRIGHT), colour 1 of the second the objects' yellow
pal:    db 0x00,0xB6,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0x00,0xFC,0,0,0,0,0,0,0,0,0,0,0,0,0,0
setup_end:

        SAVEBIN "thunderbirds_page.bin",page,page_end-page
        SAVEBIN "thunderbirds_ven.bin",ven,ven_end-ven
        SAVEBIN "thunderbirds_setup.bin",setup,setup_end-setup

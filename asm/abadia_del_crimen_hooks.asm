; La Abadia del Crimen (Opera Soft, 1988, 128K): the figures as hardware sprites.
;
; The game shows bank 7's screen and composes every sprite record's rectangle in a buffer (0xB600..): scenery tile
; layers and figures back to front, by depth, then the tiles in front; the rectangle is then copied to the screen.
; One ink, one paper: nothing in the picture says which pixel is a monk's and which a column's.
;
; Here every game byte stays the original's and the screen keeps every write. Beside the buffer there is one owner
; bit for each of its bits (the data page, 0x1800 + buffer address - 0xB600): the buffer clear clears it, a tile's
; opaque bits clear it, a figure's opaque bits set it. The copy carries each row's owner bits to a plane laid out
; like the screen (the data page, 0x0000-0x17FF), and every 16 x 16 screen cell the copy touched is then looked at:
; a cell with owned pixels gets a sprite from the pool whose pattern is those pixels (ink where the screen bit is
; set, paper where it is clear, transparent where the pixel is not a figure's), a cell with none gives its sprite
; back. The sprites sit in front of the screen and show what is under them, in the figures' own colours.
;
; The update (0x875F to its RET at 0x879A) runs at 28 MHz; its time is given back at the end (to come: the pace
; window). Memory: code and state in page CODE_PAGE at 0x2000 and the two planes in page DATA_PAGE at 0x0000, both
; mapped only inside a hook body; the game never reads or runs the ROM, selects ROM 1 only, and its interrupt
; handler touches neither slot. The veneers are in the ROM the game sees and in the code page, the same bytes.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
DATA_PAGE EQU 26
BACKUP_PAGE EQU 27              ; the in-game menu's copy of the screen
ART_PAGE EQU 28                 ; the menu's two pictures, at slot 0 while the menu is up (the engine writes them)
MENU_KEY_MASK EQU 0x0F          ; 1 back, 2 options, 3 and 4 the trainers
HOME_ART EQU 0x0000
OPTIONS_ART EQU 0x1000
T_OBEY  EQU SITE_LOCAL_TRAINER_OBEDIENCE              ; Infinite obedience: LD (682F),A / LD A,(682F)
T_DAYS  EQU SITE_LOCAL_TRAINER_DAYS              ; Infinite days: INC A / NOP
NSPR    EQU 96                  ; sprites, and 4-bit patterns, in the pool
NCELL   EQU 160                 ; 16 x 10 cells of 16 x 16 in the 256 x 160 window
OWN_HI  EQU HIGH (SITE_BUFFER_BASE - (HW_ATTR - HW_SCREEN)) ; buffer address - (this)00: its owner byte in the data page (after the 6,144-byte screen plane)
BUF_HI_LO EQU HIGH SITE_BUFFER_BASE   ; the sprite buffers' first and last page
BUF_HI_HI EQU HIGH (SITE_BUFFER_BASE + SITE_BUFFER_SIZE)

G_BANK4 EQU SITE_LOCAL_BANK4              ; the game's "bank 4 at 0xC000"
G_BANK7 EQU SITE_LOCAL_BANK7              ; "bank 7 at 0xC000"
G_COPY  EQU SITE_COPIER_ENTRY              ; copy one record's buffer to the screen
G_STRIDE EQU SITE_LOCAL_TILE_STEP+1             ; tile drawer's operand: bytes from a row's second byte to the next row
G_CNT   EQU SITE_LOCAL_COPY_COUNT+1              ; copy's operand: bytes a row

UPD_K   EQU 104                 ; the update's original time for each unit of its 28 MHz time, x 16 (to be measured)
NPEND   EQU 32                  ; cells one copy can change (a 48 x 56 rectangle off the 16 x 16 grid: 4 x 5 = 20)
; the small hooks' own time inside the update's window, each kind's in 1/16 lines x UPD_K / 16 (measured: the window's
; wait would count it UPD_K / 16 times; the update's end takes it out)
C_BYTE  EQU 38                  ; 82 T
C_TILE  EQU 120                 ; 263 T, its reading every TICK_N in it (measured, both ends of the recording)
C_ROW   EQU 50                  ; a copied row: 110 T and 3.23 T a byte (measured, 1 to 32 bytes)
C_ROWB  EQU 94                  ; its bytes: 1.47 sixteenths each, in 1/64 (credited >> 6)
C_DARK  EQU 68                  ; 150 T: one block of the darkness, its reading every TICK_N in it (measured)
; the buffer clear and the darkness fills move as many owner bytes as the game's own fill moves buffer bytes: their
; time is in nest windows (hlib_nest_*), exact whatever the length
TICK_N  EQU 8                   ; the tile and darkness hooks bring the window up to date every TICK_N runs: one late
                                ; update ran them for 545 lines (lamp-lit library) with no other reading, and a reading
                                ; more than a frame after the last loses that frame (hlib_since allows one wrap)
; R: each hook leaves it as the original's own instructions there would (card patch.preserve-r; measured, hooklib.r_check)
R_IN    EQU 116
R_OUT   EQU 114
R_CLR   EQU 116
R_TILE  EQU 115
R_BYTE  EQU 116
R_PRE   EQU 116
R_ROW   EQU 116
R_POST  EQU 118
R_FILL  EQU 116
R_AND   EQU 116
R_HIDE  EQU 116
HLIB_V_R EQU v_r
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "pause/shortcut.inc"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_pace.asm"

; R_SET n: R at the hook's exit = R at its entry + n (bit 7 kept). AF lost.
        MACRO R_SET n
        ld a,(n) & 0x7F
        call hlib_r_set
        ENDM

; ---------------------------------------------------------------- 879B / 8796: the update's two ends
; 879B is where the update goes on once it has found a record to draw (its sort comes back there for every pass, and
; the update itself for every round); 8796 is its one way out. An update with nothing to draw opens no window.
; The game's own update runs at 28 MHz inside a pace window; the wait at the end, at the caller's clock, makes it last
; what it would have. The hooks inside it that do real work (copy_post) take their time out of the window.
upd_open:
        HLIB_R_IN
        push af
        ld a,(v_open)
        or a
        jr nz,.x                ; the sort's next pass, or the update's next round: the same window
        inc a
        ld (v_open),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_pace_open
        ld hl,0
        ld (v_nbyte),hl
        ld (v_ntile),hl
        ld (v_nrow),hl
        ld (v_ndark),hl
        ld (v_nrowb),hl
        pop hl
        pop de
        pop bc
.x:
!neg_rin:
        R_SET R_IN
        pop af
        HLIB_R_OUT
        ret
upd_close:
        HLIB_R_IN
        push af
        ld a,(v_open)
        or a
        jr z,.x                 ; nothing was drawn: no window
        xor a
        ld (v_open),a
        push bc
        push de
        push hl
        call hlib_pace_tick     ; the window's lines so far
        ld de,(HLIB_V_PACE + 2)
        ld a,UPD_K
        call mul24              ; C:HL = the original's time, sixteenths: 24 bits, as hlib_pace_waitk's 16 saturate at
        ld (v_tgt),hl           ; 4,096 lines and a late update's window (hooks and all) came near it
        ld a,c
        ld (v_tgt+2),a
!neg_debt:
        call credit             ; less the small hooks' time, by their counts
!neg_spd:
        HLIB_SPEED_OUT v_speed
!neg_wait:
        call wait_long
        pop hl
        pop de
        pop bc
.x:     pause_chord .k          ; G and H: the in-game menu (interrupts are off here)
!neg_pz: call pz_menu
.k:     R_SET R_OUT
        pop af
        HLIB_R_OUT
        ret

; mul24: C:HL = DE x A. AF, B lost.
mul24:  ld hl,0
        ld c,l
        ld b,8
.l:     add hl,hl
        rl c
        rla
        jr nc,.n
        add hl,de
        jr nc,.n
        inc c
.n:     djnz .l
        ret

; credit: the target (v_tgt, 24 bits) less each small hook kind's count x its time; 0 if they come to more. AF, BC,
; DE, HL lost.
credit: ld hl,credits
.l:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld a,(hl)               ; its time a run
        inc hl
        ld b,(hl)               ; >> this
        inc hl
        push hl
        push bc
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the kind's count
        call mul24
        pop af
        or a
        jr z,.s
.sh:    srl c
        rr h
        rr l
        dec a
        jr nz,.sh
.s:     ex de,hl
        ld hl,(v_tgt)
        or a
        sbc hl,de
        ld (v_tgt),hl
        ld a,(v_tgt+2)
        sbc a,c
        ld (v_tgt+2),a
        pop hl
        jr nc,.l
        ld hl,0
        ld (v_tgt),hl
        xor a
        ld (v_tgt+2),a
        ret
credits:                        ; the count, its time a run (sixteenths), the product's shift
        dw v_nbyte
        db C_BYTE,0
        dw v_ntile
        db C_TILE,0
        dw v_nrow
        db C_ROW,0
        dw v_nrowb
        db C_ROWB,6
        dw v_ndark
        db C_DARK,0
        dw 0

; wait_long: the wait for v_tgt (sixteenths) in waits of at most WCHUNK (hlib_pace_wait's target is 16 bits): the first
; in the update's window, each further one in a window opened for it. AF, BC, DE, HL lost.
WCHUNK  EQU 0xF000                ; not-address: a wait's most sixteenths (hlib_pace_wait's target is 16 bits)
wait_long:
        ld hl,(v_tgt)
        ld a,(v_tgt+2)
        ld c,a
.l:     ld a,c
        or a
        jr nz,.ch
        ld a,(v_speed)
        jp hlib_pace_wait
.ch:    push bc
        push hl
        ld hl,WCHUNK
        ld a,(v_speed)
        call hlib_pace_wait
        call hlib_pace_open
        pop hl
        pop bc
        ld de,WCHUNK
        or a
        sbc hl,de
        jr nc,.l
        dec c
        jr .l

; tick_n: every TICK_N-th call, the window's elapsed lines brought up to now (hlib_pace_tick). AF, BC, DE, HL lost.
tick_n: ld hl,v_tickc
        dec (hl)
        ret nz
        ld (hl),TICK_N
        jp hlib_pace_tick

; ---------------------------------------------------------------- 886A: the buffer is cleared
; DE = its first byte, BC = its length. Every register kept.
clr_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call hlib_nest_open     ; its time is the hook's, not the original's
        pop hl
        pop de
        pop bc
        push bc
        push de
        push hl
        ld a,d
        sub OWN_HI
        ld h,a
        ld l,e
        nextreg 0x50,DATA_PAGE
        ld (hl),0
        dec bc
        ld a,b
        or c
        jr z,.x
        ld d,h
        ld e,l
        inc de
        ldir
.x:     nextreg 0x50,255
        xor a
        call hlib_nest_close
        R_SET R_CLR
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 8DAA: a tile into the buffer
; A = the tile, DE' = its first buffer byte. Its eight rows of two mask bytes clear the owners. Every register kept.
tile_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call tick_n
        ld hl,7
        add hl,sp
        ld a,(hl)               ; the tile, back from its push (A above F)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,0xE0
        ld h,a                  ; mask, ink, mask, ink for each row
        exx
        push de
        exx
        pop de
        ld a,d
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld d,a
        ld a,(G_STRIDE)
        ld c,a
        nextreg 0x50,DATA_PAGE
        ld b,8
.r:     ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc hl
        inc de
        ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc hl
        ld a,c
        add a,e
        ld e,a
        jr nc,.k
        inc d
.k:     djnz .r
        nextreg 0x50,255
        ld hl,(v_ntile)
        inc hl
        ld (v_ntile),hl
.x:
!neg_rt: R_SET R_TILE
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 898C: a figure's byte into the buffer
; DE = the buffer byte, C' = the AND mask (the other nibble's bits already 1). A and F are the site's to lose.
byte_body:
        HLIB_R_IN
        push bc
        push hl
        exx
        ld a,c
        exx
!neg_byte:
        cpl
        ld c,a                  ; the opaque bits
        ld a,d
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        ld l,e
        nextreg 0x50,DATA_PAGE
        ld a,(hl)
        or c
        ld (hl),a
        nextreg 0x50,255
        ld hl,(v_nbyte)
        inc hl
        ld (v_nbyte),hl
.x:     R_SET R_BYTE
        pop hl
        pop bc
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 89DE, 8A2B: the lamp's darkness, filled above and below
; HL = the first byte, BC = how many follow it: black, nobody's. Every register kept.
dfill_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld a,h
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        push hl
        push bc
        call hlib_nest_open     ; the owners' fill matches the game's own: its time is the hook's, not the original's
        pop bc
        pop hl
        push hl
        ex de,hl
        ld hl,0x1FFF
        or a
        sbc hl,de               ; owner bytes after this one
        ld a,h
        cp b
        jr c,.c
        jr nz,.k
        ld a,l
        cp c
        jr nc,.k
.c:     ld b,h
        ld c,l
.k:     pop hl
        nextreg 0x50,DATA_PAGE
        ld (hl),0
        ld a,b
        or c
        jr z,.d
        ld d,h
        ld e,l
        inc de
        ldir
.d:     nextreg 0x50,255
        xor a
        call hlib_nest_close
.x:     R_SET R_FILL
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; 8A4D: the darkness, one block of 4 x 4 pixels: C = the AND mask for IX+0, +10, +20, +30. Every register kept.
dand_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld hl,(v_ndark)
        inc hl
        ld (v_ndark),hl
        call tick_n
        ld hl,4
        add hl,sp
        ld c,(hl)               ; the mask, back from its push
        push ix
        pop hl
        ld a,h
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        nextreg 0x50,DATA_PAGE
        ld de,10
        ld b,4
.l:     bit 5,h
        jr nz,.e                ; past the buffer's end
        ld a,(hl)
        and c
        ld (hl),a
        add hl,de
        djnz .l
.e:     nextreg 0x50,255
.x:     R_SET R_AND
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 8A80: one record's copy
copy_pre:
        HLIB_R_IN
        push af
        xor a
        ld (v_rows),a
        R_SET R_PRE
        pop af
        HLIB_R_OUT
        ret

; 8B2E: one row of it. HL = the screen row's first byte (bank 7 at 0xC000), HL' = the buffer's. Every register kept.
crow_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld a,h
        and 0x1F
        ld h,a                  ; the row in the screen-shaped plane
        ld a,(v_rows)
        or a
        jr nz,.n
        ld (v_first),hl
.n:     inc a
        ld (v_rows),a
        exx
        push hl
        exx
        pop de
        ld a,d
        sub OWN_HI
        ld d,a
        ex de,hl                ; HL = the owners' row, DE = the plane's
        ld a,(G_CNT)
        or a
        jr z,.x
        ld c,a
        ld b,0
        nextreg 0x50,DATA_PAGE
!neg_row:
        ldir
        nextreg 0x50,255
        ld hl,(v_nrow)
        inc hl
        ld (v_nrow),hl
        ld hl,(v_nrowb)
        ld a,(G_CNT)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld (v_nrowb),hl
.x:     R_SET R_ROW
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; after the copy: the cells its rows touched. Two passes (card patch.display-atomic-switch): every changed cell's
; new pattern goes into a sprite not on show; then the new sprites are shown and the old ones hidden in one run of
; attribute writes, and the old ones go back to the pool.
copy_post:
        HLIB_R_IN
        ld (v_sp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        push ix
        ld a,(v_rows)
        or a
        jp z,.x
        call hlib_nest_open
        xor a
        ld (v_npend),a
        ld hl,(v_first)
        ld a,l
        and 31
        ld e,a                  ; first byte column
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or d
        ld d,a
        ld a,h
        and 7
        or d
        ld d,a                  ; first line
        ld a,(G_CNT)
        add a,e
        dec a
        srl a
        ld (c_cx1),a            ; last cell column
        srl e
        ld a,e
        ld (c_cx0),a
        ld a,(v_rows)
        add a,d
        dec a
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (c_cy1),a
        ld a,d
        rrca
        rrca
        rrca
        rrca
        and 15
        ld d,a                  ; D = cell row
.cy:    ld a,(c_cx0)
        ld e,a
.cx:    push de
        call cell
        pop de
        ld a,(c_cx1)
        cp e
        jr z,.nx
        inc e
        jr .cx
.nx:    ld a,(c_cy1)
        cp d
        jr z,.e
        inc d
        jr .cy
.e:     call commit
        xor a
        call hlib_nest_close
.x:     R_SET R_POST
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_R_OUT
        ret

; cell: D = cell row (0-9), E = cell column (0-15). The cell's 16 lines of owners and screen bytes are read into
; c_buf. With an owner bit: a pattern is made in a sprite from the pool (in the cell's own when the pool is empty)
; and (cell, new, old) is noted. With none: (cell, none, old) when the cell had a sprite.
cell:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        add a,e
        ld (c_idx),a
        ld a,d
        and 0x0C
        add a,a
        ld h,a
        ld a,d
        and 3
        rrca
        rrca
        ld l,a
        ld a,e
        add a,a
        or l
        ld l,a                  ; the cell's first line in the plane
        nextreg 0x50,DATA_PAGE
        ld ix,c_buf
        ld c,0                  ; every owner byte ORed
        ld a,2
.half:  ld (c_half),a
        ld b,8
.row:   ld a,(hl)
        ld (ix+0),a
        or c
        ld c,a
        inc l
        ld a,(hl)
        ld (ix+1),a
        or c
        ld c,a
        set 7,h
        set 6,h                 ; the screen itself
        ld a,(hl)
        ld (ix+3),a
        dec l
        ld a,(hl)
        ld (ix+2),a
        res 7,h
        res 6,h
        inc h
        ld de,4
        add ix,de
        djnz .row
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        jr nc,.k
        ld a,h
        add a,8
        ld h,a
.k:     ld a,(c_half)
        dec a
        jr nz,.half
        nextreg 0x50,255
        ld a,(c_idx)
        ld e,a
        ld d,0
        ld hl,cell_spr
        add hl,de
        ld b,(hl)               ; B = the cell's sprite now, or 0xFF
        ld a,(v_npend)
        cp NPEND
!neg_full:
        ret nc                  ; no room to note a change (never in the recording; a unit case): the cell keeps its sprite
        ld a,c
        or a
        jr nz,.own
        ld a,b
        cp 0xFF
        ret z
        ld c,0xFF               ; no figure pixel left here
        jr .note
.own:   ld a,1
        ld (v_any),a
        ld a,(v_nfree)
        or a
        jr nz,.pool
        ld a,b                  ; the pool is empty: the cell's own sprite again, or none (the screen shows the figure)
        cp 0xFF
        ret z
        ld c,b
        ld b,0xFF
        jr .make
.pool:  dec a
        ld (v_nfree),a
        ld e,a
        ld d,0
        ld hl,free
        add hl,de
        ld c,(hl)               ; C = the new sprite
.make:  push bc
        ld a,c
        call pattern
        pop bc
.note:  ld a,(v_npend)
        ld e,a
        inc a
        ld (v_npend),a
        ld d,0
        ld hl,pend
        add hl,de
        add hl,de
        add hl,de
        ld a,(c_idx)
        ld (hl),a
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        ret

; pattern: A = the sprite. c_buf's 16 lines as its 4-bit pattern: 0 transparent, 1 the figure's paper, 2 its ink.
pattern:
        ld e,a
        srl a
        bit 0,e
        jr z,.p0
        or 0x80                 ; the second half of the 256 bytes
.p0:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld ix,c_buf
        ld e,16
.line:  ld d,(ix+0)             ; owners
        ld a,(ix+2)
!neg_ink:
        and d
        call .eight
        ld d,(ix+1)
        ld a,(ix+3)
        and d
        call .eight
        ld bc,4
        add ix,bc
        dec e
        jr nz,.line
        ret
; D = owner bits, A = owned ink bits: four bytes of two pixels to the pattern port
.eight: ld l,a
        ld c,0x5B
        ld h,HIGH xtab
        ld b,4
.q:     ld a,(hl)               ; the ink bits' share: 1 a pixel
        ld (.o+1),a
        push hl
        ld l,d
        ld a,(hl)               ; the owners' share: 1 a pixel
        pop hl
.o:     add a,0
        out (c),a
        inc h
        djnz .q
        ret

; commit: the noted cells' sprites, all attribute writes together
commit: ld a,(v_npend)
        or a
        ret z
        ld b,a
        ld hl,pend
.s:     ld e,(hl)               ; the cell
        inc hl
        ld a,(hl)               ; its new sprite, or none
        inc hl
        inc hl
        push hl
        push bc
        ld d,0
        ld hl,cell_spr
        add hl,de
        ld (hl),a
        cp 0xFF
        call nz,show
        pop bc
        pop hl
        djnz .s
        ld a,(v_npend)
        ld b,a
        ld hl,pend
.h:     inc hl
        inc hl
        ld a,(hl)               ; the sprite it had
        inc hl
        cp 0xFF
        jr z,.n
!neg_free:
        nextreg 0x34,a
        nextreg 0x38,0
        push hl
        push bc
        ld e,a
        ld a,(v_nfree)
        ld c,a
        ld b,0
        inc a
        ld (v_nfree),a
        ld hl,free
        add hl,bc
        ld (hl),e
        pop bc
        pop hl
.n:     djnz .h
        ret

; show: A = the sprite, E = the cell: its five attribute bytes
show:   ld d,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        ld a,e
        and 15
        ld h,a                  ; cell column
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        out (c),a               ; x, low 8 bits
        ld a,e
        and 0xF0
        add a,32
        out (c),a               ; y
        ld a,h
        cp 14
        ld a,0
        jr c,.x8
        inc a                   ; x is 256 or more
.x8:    out (c),a
        ld a,d
        srl a
        or 0xC0                 ; shown, a fifth byte follows
!neg_show:
        out (c),a
        ld a,d
        rrca
        rrca
        and 0x40
        or 0x80                 ; a 4-bit pattern, and which half of its 256 bytes
        out (c),a
        ret

; ---------------------------------------------------------------- 553B, 8CE7, 7D84: the whole window is drawn again
; Every sprite hidden and given back, the screen plane cleared. Every register kept.
hide1_body:
        HLIB_R_IN
        call hide
        push af
        R_SET R_HIDE
        pop af
        HLIB_R_OUT
        ret
hide2_body:
        HLIB_R_IN
        call hide
        push af
        R_SET R_HIDE + 1
        pop af
        HLIB_R_OUT
        ret
hide:   ld (v_sp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed2
        call hlib_nest_open
        xor a                   ; every sprite hidden, ours or not: nothing of a room is left over another
.h:
!neg_hide:
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld hl,cell_spr
        ld b,NCELL
.c:     ld (hl),0xFF
        inc hl
        djnz .c
        ld hl,free
        xor a
.f:     ld (hl),a
        inc hl
        inc a
        cp NSPR
        jr nz,.f
        ld (v_nfree),a
        ld a,(v_any)            ; the screen plane has owner bits only after a cell had them
        or a
        jr z,.d
        xor a
        ld (v_any),a
        nextreg 0x50,DATA_PAGE
        ld hl,0
        ld de,1
        ld bc,0x17FF
        ld (hl),l
        ldir
        nextreg 0x50,255
.d:     xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed2
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ret
; ---------------------------------------------------------------- the in-game menu
; The sound is the AY's, played by the interrupt handler: its three volumes are kept and set to 0 while the menu is up.
        MACRO pause_sound
        ld hl,v_ay
        ld e,8
.ps:    ld bc,HW_PORT_AY_REG
        out (c),e
        in a,(c)
        ld (hl),a
        inc hl
        ld b,0xBF
        xor a
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.ps
        ENDM
        MACRO resume_sound
        ld hl,v_ay
        ld e,8
.rs:    ld bc,HW_PORT_AY_REG
        out (c),e
        ld a,(hl)
        inc hl
        ld b,0xBF
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.rs
        ENDM
        MACRO draw_settings
        call pz_show
        ENDM
        MACRO handle_settings
        call pz_keys
        ENDM
home_art EQU HOME_ART
options_art EQU OPTIONS_ART
; the shared menu's colours, as the other games with it have them (RGB333 pairs)
menu_palette: db 0x00,0x00, 0x00,0x01, 0x24,0x01, 0x45,0x01, 0x69,0x00, 0xFA,0x00, 0x2F,0x01, 0xFF,0x01

; pz_menu: from the update's end, interrupts off. The menu's own stack; the pictures' page at slot 0; the runtime's
; "controller attached" byte (0xBEF0, in this game's interrupt vector table) zero while it runs; the NextREG selection
; and every register kept.
pz_menu:
        ld (v_msp),sp
        ld sp,stack_top
        push af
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
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld hl,controller_page
        ld a,(hl)
        push af
        ld (hl),0
        nextreg 0x50,ART_PAGE
        call menu
        nextreg 0x50,255
        pop af
        ld (controller_page),a
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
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
        pop af
        ld sp,(v_msp)
        ret

pz_show:
        ld a,(T_OBEY)
        cp 0x3A
        ld a,1
        jr z,.o
        xor a
.o:     ld de,HW_ATTR+32*8+25
        call state
        ld a,(T_DAYS)
        or a
        ld a,1
        jr z,.d
        xor a
.d:     ld de,HW_ATTR+32*11+25
        jp state

pz_keys:
        ld a,0xF7
        in a,(0xFE)
        bit 2,a                 ; 3
        jr z,.obey
        bit 3,a                 ; 4
        ret nz
        ld hl,T_DAYS
        ld a,(hl)
        or a
        ld (hl),0
        jr nz,.done
        ld (hl),0x3C
        jr .done
.obey:  ld hl,T_OBEY
        ld a,(hl)
        cp 0x3A
        ld (hl),0x3A
        jr nz,.done
        ld (hl),0x32
.done:  call pz_show
        jp release

        INCLUDE "pause/runtime.inc"
code_end:
        ASSERT code_end <= 0x3000

; ---------------------------------------------------------------- state (at a fixed place: the pace library's
; optional parts change the code's length between the assembler's passes)
        ORG 0x3000
v_sp:   dw 0
v_msp:  dw 0
v_ay:   ds 3
v_r:    ds 3
v_npend: db 0
v_open: db 0                    ; the update's window is open
v_nbyte: dw 0                   ; small hooks run in this update, by kind
v_ntile: dw 0
v_nrow: dw 0
v_ndark: dw 0
v_nrowb: dw 0                   ; bytes the copied rows moved
v_tgt:  ds 3                    ; the update window's target, sixteenths
v_tickc: db TICK_N
pend:   ds NPEND*3              ; cell, new sprite or 0xFF, old sprite or 0xFF
v_speed: db 0
v_speed2: db 0
v_pace: ds 26
v_rows: db 0                    ; rows the copy in hand has moved
v_first: dw 0                   ; its first row, in the screen plane
v_any:  db 0                    ; a cell has had figure pixels since the last hide
v_nfree: db NSPR
c_cx0:  db 0
c_cx1:  db 0
c_cy1:  db 0
c_idx:  db 0
c_half: db 0
c_buf:  ds 64                   ; a cell: 16 lines of owner, owner, screen, screen
free:
N = 0
        DUP NSPR
        db N
N = N + 1
        EDUP
cell_spr: ds NCELL,0xFF
stack:  ds 200
stack_top:
state_end:
        ASSERT state_end <= xtab

; xtab: four tables of 256, one for each pair of a byte's bits: 0x10 for the left bit, 0x01 for the right
; (the engine fills them: nexclash/abadia_del_crimen.py)
        ORG 0x3400
xtab:   ds 0x400
page_end:
        ASSERT page_end <= 0x386E

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
; 879B LD SP,(6B40): there is something to draw. Interrupts are off here. The instruction's own load comes first: the
; sort's list is above that SP and live, the stack below it is free.
h_open: ld sp,(SITE_LOCAL_UPDATE_SAVED_SP)
        nextreg 0x51,CODE_PAGE
        call upd_open
        nextreg 0x51,255
        jp SITE_LOCAL_UPDATE_OPEN+4
; 8796 CALL 8DDF / EI / RET: the update ends
x_out:  nextreg 0x51,CODE_PAGE
        call upd_close
        nextreg 0x51,255
        push hl
        ld hl,SITE_LOCAL_UPDATE_EXIT+3
        ex (sp),hl
        jp G_BANK4
; 886A LD L,E / LD H,D / INC DE
h_clr:  nextreg 0x51,CODE_PAGE
        call clr_body
        nextreg 0x51,255
        ld l,e
        ld h,d
        inc de
        ret
; 8DAA EXX / LD L,A / LD H,0
h_tile: nextreg 0x51,CODE_PAGE
        call tile_body
        nextreg 0x51,255
        exx
        ld l,a
        ld h,0
        ret
; 898C LD A,(DE) / EXX / AND C
h_byte: nextreg 0x51,CODE_PAGE
        call byte_body
        nextreg 0x51,255
        ld a,(de)
        exx
        and c
        ret
; 8A80 CALL 8AA8
h_copy: nextreg 0x51,CODE_PAGE
        call copy_pre
        nextreg 0x51,255
        call G_COPY
        nextreg 0x51,CODE_PAGE
        call copy_post
        nextreg 0x51,255
        ret
; 8B2E PUSH HL / EXX / POP DE
h_crow: nextreg 0x51,CODE_PAGE
        call crow_body
        nextreg 0x51,255
        push hl
        exx
        pop de
        ret
; 89DE LD (HL),0 / INC DE
h_dfill:
        nextreg 0x51,CODE_PAGE
        call dfill_body
        nextreg 0x51,255
        ld (hl),0
        inc de
        ret
; 8A2B LD E,L / LD D,H / INC DE
h_dfill2:
        nextreg 0x51,CODE_PAGE
        call dfill_body
        nextreg 0x51,255
        ld e,l
        ld d,h
        inc de
        ret
; 8A4D LD A,(IX+0)
h_dand: nextreg 0x51,CODE_PAGE
        call dand_body
        nextreg 0x51,255
        ld a,(ix+0)
        ret
; 7D84 LD HL,0: the spiral wipe
h_hide3:
        nextreg 0x51,CODE_PAGE
        call hide1_body
        nextreg 0x51,255
        ld hl,0
        ret
; the window clear's LD B,160 / LD (fill),A: both of its ways in (its own entry and the JR from 0x5533) pass here
h_hide1:
        nextreg 0x51,CODE_PAGE
        call hide1_body
        nextreg 0x51,255
        ld b,160
        ld (SITE_LOCAL_WINDOW_FILL+1),a
        jp SITE_LOCAL_WINDOW_CLEAR+5    ; the site is a JP over both instructions: on past them, no padding run
; 8CE7 CALL 8DDA
h_hide2:
        nextreg 0x51,CODE_PAGE
        call hide2_body
        nextreg 0x51,255
        jp G_BANK7
regblock:
        ds 20
ven_end:
        ASSERT ven_end <= 0x3D00

; ---- setup (stub bank, 0xD000): sprite palette, transparency, clip window, every sprite hidden
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; a 4-bit pattern's colour 0 is transparent
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,pal
        ld b,16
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
        nextreg 0x19,0          ; the play window: x 0-255, y 0-159
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,159
        nextreg 0x15,0x01       ; sprites on, in front of the screen
        ret
; colour 1 the figures' paper, colour 2 their ink: the window's blue and yellow
pal:    db 0x00,0x02,0xB4,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00
setup_end:

        SAVEBIN "abadia_page.bin",page,page_end-page
        SAVEBIN "abadia_ven.bin",ven,ven_end-ven
        SAVEBIN "abadia_setup.bin",setup,setup_end-setup

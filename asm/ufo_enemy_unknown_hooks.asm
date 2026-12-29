; UFO: Enemy Unknown (1995, TR-DOS disk, 128K): the disk's blocks from the Next's memory, the saved game on the SD card.
; Engine nexclash/ufo_enemy_unknown.py, facts games/ufo_enemy_unknown.md, places docs/sites (SITE_* names).
;
;   load    the sector reader of the game's own loader (it runs at SITE_LOCAL_READER_MAIN; its bytes lie backwards in bank 0):
;           B sectors from track D, sector E to HL, out of the Next pages PG_DISK up
;   save    the saved game is put together in the blacked-out screen, not over the game's own code as on the disk; the card's
;           entry (nexclash/sdsave.py EngineTape) follows it
;   after   the game goes on behind a save (the disk game ended there); the border turns white when the card refused
        DEVICE ZXSPECTRUMNEXT
PG_DISK  EQU 50                 ; not-address: the first Next page of the disk's sectors
FIRST    EQU 630                ; not-address: the first sector kept, from the disk's start: block 2
WINDOW   EQU 0x2000             ; not-address: the MMU slot 1 window
RECORD   EQU 0x0700             ; not-address: bytes of a saved game

        ORG SITE_LOCAL_READER_MAIN
load:   di
        push de
        push hl
        ld a,e                  ; HL = the sector's number among those kept
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x10000 - FIRST - 1       ; not-address: sectors count from 1
        add hl,de
        add hl,a
.next:  ld a,l
        and 31
        add a,high WINDOW
        ld d,a
        ld e,0
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,PG_DISK
        nextreg 0x51,a
        pop hl
        inc hl
        ex (sp),hl
        ex de,hl                ; HL = the sector, DE = where it goes
        push bc
        ld bc,256
        ldir
        pop bc
        ex de,hl
        ex (sp),hl
        djnz .next
        nextreg 0x51,0xFF
        pop hl                  ; behind the last byte, as the disk reader left it
        pop de
        xor a                   ; read: Z, no carry
        ret
load_end:
        ASSERT load_end <= SITE_LOCAL_READER_END

        ORG SITE_LOCAL_SAVE_MAIN
save:   call SITE_LOCAL_BLANK           ; the screen black on black: the record is built in it
        ld a,3
        call SITE_LOCAL_PAGE_MAIN
        ld de,HW_SCREEN
        ld hl,SITE_LOCAL_STATE
        ld bc,0xC7
        ldir
        ld hl,SITE_LOCAL_TABLES
        ld b,9
.part:  push bc
        ld bc,0xC7
        ldir
        inc h                   ; the next 256 bytes: B is 0
        ld l,b
        pop bc
        djnz .part
        ld a,6
        call SITE_LOCAL_PAGE_MAIN
        ld de,HW_SCREEN
        ld bc,RECORD - 1
        ld ix,SITE_LOCAL_KEY
        ld l,b
.code:  ld a,(de)               ; the disk game's own code and sum, so that its load reads it
        add a,(ix+0)
        ld (de),a
        add a,l
        ld l,a
        inc de
        inc ix
        dec bc
        ld a,c
        or b
        jr nz,.code
        ld a,l
        ld (de),a
save_end:

        ORG SITE_LOCAL_SAVE_PROMPT      ; in the place of the box "insert the disk"
after:  jr SITE_LOCAL_SAVE_PROMPT + 22          ; not-address: over it, to the save
after_saved:
        call SITE_LOCAL_PAGE_OWN        ; the save leaves bank 6 paged; both keep the carry: set = saved
        call SITE_LOCAL_BLANK
        ccf
        sbc a,a
        out (HW_PORT_ULA),a
        jp SITE_LOCAL_WORLD
after_end:
        ASSERT after_end <= SITE_LOCAL_SAVE_PROMPT + 22

        SAVEBIN "ufo_load.bin",load,load_end-load
        SAVEBIN "ufo_save.bin",save,save_end-save
        SAVEBIN "ufo_after.bin",after,after_end-after


; ==== the figures ==========================================================================================================
; The game composes its view afresh each pass in a buffer (figures, then the scenery that stands in front of them) and copies it to
; the shown screen. All of that stays, dot for dot, but runs at 28 MHz; the colours go on a Layer 2 picture beside it:
;   own       a bit a dot, laid out as the buffer: set where a figure's ready picture has a dot, taken off where a tile covers it
;   list      the figures of the pass in their order. A dot of `own` belongs to the last figure in the list that has a dot there
;   frame     at the first piece of a view copy: the hidden Layer 2 picture is put together from the two, the original's time is
;             waited out, and outside the view's lines the pictures change places and the view is copied
; Entries: small pieces in unused bytes of ROM 1 (alternate ROM image, slot 1); the code: page PG_CODE in slot 0, its own stack.
; Interrupts are off at every place (the game's battle runs with DI). Every register and R leave as the original leaves them.
; Time: a place that is done quicker than the original writes the rest down (v_credit, units of 8 T); frame waits for all of it.
PG_CODE  EQU 16                 ; not-address: Next pages
PG_OWN   EQU 17                 ; not-address
PG_MASK  EQU 18                 ; not-address: 18, 19: 208 bytes for two pictures, 39 of these a page
PG_L2    EQU 28                 ; not-address: 28-33 one picture, 34-39 the other
PG_PIC   EQU 40                 ; not-address: 40-48: 512 bytes a picture, 4 bits a dot, 16 a page
CLEAR    EQU 0xE3               ; not-address: the transparent colour
MAXFIG   EQU 32                 ; the design's limit (9 seen)
NPIC     EQU 134                ; not-address: pictures
ROWS     EQU 26                 ; lines of a ready picture, margin included
CELLS    EQU 4                  ; places of the cursor kept for wiping
; What a place is quicker than the original, in units of 8 T (a tile line in 1/8 units), stands in c_table: the original
; as the Next runs it at 3.5 MHz, where the picture's fetches hold up banks 5 and 7 (measured in an emulator, mean over the frame); ours for 28 MHz with memory waits (the
; older cores: about 6.5 times 3.5 MHz) and without (8 times): the start-up measures which it is
O_WIDE   EQU 889                ; the original's own time for a character row of the view, of the small view
O_SMALL  EQU 720
K_WAY    EQU 28                 ; the way into and out of a copy at 3.5 MHz, 1/16 lines

        ORG SITE_LOCAL_ENTRIES
s_full:  nextreg 0x50,PG_CODE
        jp h_full
s_left:  nextreg 0x50,PG_CODE
        jp h_left
s_right: nextreg 0x50,PG_CODE
        jp h_right
s_fig:  pop hl                  ; displaced: LD B,24 : POP HL
        ld b,24
        nextreg 0x50,PG_CODE
        jp h_fig
s_rest: xor a                   ; displaced, up to the copy itself: a write to port 0x7FFD puts the ROM back in slots 0 and 1
        ld (SITE_LOCAL_VIEW_CHANGED),a
        ld de,SITE_LOCAL_BUFFER
        ld hl,SITE_LOCAL_CLEAN_VIEW
        call SITE_LOCAL_PAGE_VIEW
        nextreg 0x50,PG_CODE
        jp h_rest
s_wide: nextreg 0x50,PG_CODE
        jp h_wide
s_small: nextreg 0x50,PG_CODE
        jp h_small
s_off:  nextreg 0x50,PG_CODE
        jp h_off
s_scan: nextreg 0x50,PG_CODE
        jp h_scan
s_pause: nextreg 0x50,PG_CODE
        jp h_pause
s_leave: nextreg 0x50,PG_CODE
        jp h_leave
s_curs: ld de,SITE_LOCAL_CURSOR_SAVED
        nextreg 0x50,PG_CODE
        jp h_curs
s_curr: ld de,SITE_LOCAL_CURSOR_SAVED
        nextreg 0x50,PG_CODE
        jp h_curr
        MACRO WAY_OUT name,to
name:   nextreg 0x50,0xFF
        jp to
        ENDM
        WAY_OUT x_full,SITE_LOCAL_EXIT_TILE_FULL
        WAY_OUT x_left,SITE_LOCAL_EXIT_TILE_LEFT
        WAY_OUT x_right,SITE_LOCAL_EXIT_TILE_RIGHT
        WAY_OUT x_fig,SITE_LOCAL_EXIT_FIGURE_PLOT
        WAY_OUT x_rest,SITE_LOCAL_EXIT_VIEW_RESTORE
        WAY_OUT x_wide,SITE_LOCAL_EXIT_COPY_WIDE
        WAY_OUT x_small,SITE_LOCAL_EXIT_COPY_SMALL
        WAY_OUT x_off,SITE_LOCAL_LAYER2_OFF + 3
        WAY_OUT x_scan,SITE_LOCAL_SCAN_START + 3
        WAY_OUT x_pause,SITE_LOCAL_PAGE_VIEW
        WAY_OUT x_leave,SITE_LOCAL_BOX_CLEAR
        WAY_OUT x_curs,SITE_LOCAL_CURSOR_DRAW + 3
        WAY_OUT x_curr,SITE_LOCAL_CURSOR_REST + 3
stubs_end:
        ASSERT stubs_end <= SITE_LOCAL_ROOM_END

        ORG 0
; not-address (all of this page lies in slot 0 only while a hook runs)
v_sp:   dw 0
v_r:    ds 3
v_spd:  db 0
v_pace: ds 26
v_credit: dw 0
v_rows: db 0
v_hl:   dw 0
v_de:   dw 0
v_bc:   dw 0
v_s:    db 0                    ; the figure's shift 0, 2, 4, 6
v_count: db 0                   ; figures of this pass
v_show: db 0                    ; of them shown
v_over: db 0                    ; figures beyond MAXFIG (never seen)
v_kind: db 0                    ; 0 the wide view, 1 the small one
v_hid:  db 0                    ; the hidden picture, 0 or 1
v_shot: db 0                    ; the shown one
v_x:    db 0
v_m:    db 0
v_r0:   db 0
v_n:    db 0
v_v1:   db 0
v_v2:   db 0
v_m6:   db 0
v_m7:   db 0
v_curon: db 0
v_curhl: dw 0
v_cur:  ds 64
v_pic:  dw 0
c_table:
c_full: dw 121                  ; a tile, both columns: a line, in 1/8
c_half: dw 92                   ; one column
c_tile: dw 0x10000 - 60         ; a tile, once
c_fig:  dw 360,855,953,855      ; a figure, by its shift
c_rest: dw 11770
c_wide: dw 809                  ; a character row of the view: behind the first piece
c_small: dw 656
c_copy: dw 0x10000 - 59         ; a copy, once
c_cell: dw 0x10000 - 90         ; a cell of the cursor
c_end:
c_quick: dw 130,98,0x10000 - 55,408,922,1020,922,11950,822,667,0x10000 - 54,0x10000 - 80
        ASSERT $ - c_quick == c_end - c_table
list:   ds 4 * MAXFIG           ; picture, shift, buffer address
RECLEN  EQU 2 + 2 * MAXFIG + 2 * CELLS
recs:   ds 2 * RECLEN           ; for each Layer 2 picture: figures, then x, line of each; cells, then x, y of each
        ds 96                   ; the hooks' own stack
STACK:
HLIB_V_R EQU v_r
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311            ; not-address: lines of a 128K's frame
        DEFINE HLIB_PACE_LEAN
; R: interrupts off: they are off at all 13 places (8 recordings, 2,500 frames each); the verify compares R at every hook
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_pace.asm"

        MACRO ENTER
        ld (v_sp),sp
        ld sp,STACK
        HLIB_R_IN
        HLIB_SPEED_IN v_spd
        ENDM
; A = R's delta, less what every hook has in common: 10 fetches to the reading, 7 behind the writing
        MACRO LEAVE to
        HLIB_SPEED_OUT v_spd
        HLIB_R_OUT
        ld sp,(v_sp)
        jp to
        ENDM
RFIX    EQU 0x100 - 17

; DE = units (signed) for the next frame to wait. AF, HL lost
credit: ld hl,(v_credit)
        add hl,de
        bit 7,d
        jr nz,.neg
        jr nc,.ok
        ld hl,0xFFFF
        jr .ok
.neg:   jr c,.ok
        ld hl,0
.ok:    ld (v_credit),hl
        ret

; ---- a tile in front: buffer = (buffer OR mask) XOR picture; own loses the mask's and the picture's dots -------------------
; C, M = mask and picture byte from (DE), into (HL); own lies at HL with H XOR 0x60
        MACRO TILE_BYTE
        ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        or c
        cpl
        ld iyl,a                ; what stays of own
        ld a,h
        xor 0x60
        ld h,a
        ld a,(hl)
        and iyl
.neg_cut: ld (hl),a
        ld a,h
        xor 0x60
        ld h,a
        ld a,c
        or (hl)
        ld c,a
        xor b
        ld (hl),a
        ENDM
; the original's last ADD A,L : JR NC : INC H once more, for its flags; D' = what it adds. B = 0
        MACRO LAST_ADD step
        ld a,l
        sub step
        ld l,a
        jr nc,.n
        dec h
.n:     ld a,step
        add a,l
        ld l,a
        jr nc,.e
        inc h
.e:     ld b,0
        ENDM

h_full: ENTER
        push ix
        push iy
        ld (v_hl),hl
        ld a,b
        ld (v_rows),a
        ld ixl,b
        nextreg 0x51,PG_OWN
.row:   TILE_BYTE
        inc hl
        TILE_BYTE
        ld a,0x1F
        add a,l
        ld l,a
        jr nc,.nc
        inc h
.nc:    dec ixl
        jp nz,.row
        nextreg 0x51,0xFF
        pop iy
        pop ix
        LAST_ADD 0x1F
        push af
        push bc
        push de
        push hl
        ld a,(v_rows)
        ld d,a
        ld a,(c_full)
        ld e,a
        call book
        ld e,22                 ; R: 22 fetches a line
        call fetches
        ld a,(v_hl)
        cpl
        and 31                  ; column 31: INC HL carries, not INC H
        jr z,.r
        call carries
.r:     pop hl
        pop de
        pop bc
        pop af
        LEAVE x_full

; D = lines, E = units a line in 1/16: written down. D kept
book:   push de
        mul d,e
        ld b,3
        bsrl de,b
        ld hl,(c_tile)
        add hl,de
        ex de,hl
        call credit
        pop de
        ret
; D = lines, E = fetches a line: R's delta
fetches: mul d,e
        ld a,e
        add a,RFIX
        and 0x7F
        jp hlib_r_set
; the INC Hs of a loop from (v_hl) to HL on the hook's stack (under the return address)
carries: ld hl,3                ; not-address: over the return address and L
        add hl,sp
        ld a,(v_hl + 1)
        neg
        add a,(hl)
        jp hlib_r_add

        MACRO HALF skip,goes
        ENTER
        push ix
        push iy
        ld (v_hl),hl
        ld a,b
        ld (v_rows),a
        ld ixl,b
        nextreg 0x51,PG_OWN
.row:
        IF skip
        inc de
        inc de
        ENDIF
        TILE_BYTE
        IF skip == 0
        inc de
        inc de
        ENDIF
        ld a,0x20
        add a,l
        ld l,a
        jr nc,.nc
        inc h
.nc:    dec ixl
        jr nz,.row
        nextreg 0x51,0xFF
        pop iy
        pop ix
        LAST_ADD 0x20
        push af
        push bc
        push de
        push hl
        ld a,(v_rows)
        ld d,a
        ld a,(c_half)
        ld e,a
        call book
        ld e,15
        call fetches
        call carries
        pop hl
        pop de
        pop bc
        pop af
        LEAVE goes
        ENDM
h_left: HALF 0,x_left
h_right: HALF 1,x_right

; ---- a figure: DE = the game's picture, HL = its place in the buffer, B = 24 ----------------------------------------------
h_fig:  ENTER
        ld (v_de),de
        ld (v_hl),hl
        ld (v_bc),bc
        ld a,(SITE_LOCAL_FIGURE_CALL)       ; the game's routine for this shift
        ld bc,p0
        push hl
        ld l,0
        cp low SITE_LOCAL_FIGURE_SHIFT0
        jr z,.go
        ld bc,p2
        ld l,2
        cp low SITE_LOCAL_FIGURE_SHIFT2
        jr z,.go
        ld bc,p4
        ld l,4
        cp low SITE_LOCAL_FIGURE_SHIFT4
        jr z,.go
        ld bc,p6
        ld l,6
.go:    ld a,l
        ld (v_s),a
        ld (.c1 + 1),bc
        ld (.c2 + 1),bc
        pop hl
        ld bc,(v_bc)            ; B = 24 lines
.row:
.c1:    call p0
.c2:    call p0
        ld a,0x1E
        add a,l
        ld l,a
        jr nc,.nc
        inc h
.nc:    djnz .row
        push af
        push bc
        push de
        push hl
        ; ---- R and the time
        ld a,(v_s)
        rrca                    ; 0, 1, 2, 3
        ld hl,t_fetch
        add hl,a
        ld a,(hl)
        call hlib_r_set
        ld a,(v_hl)
        and 31
        cp 30
        ld a,3
        call c,hlib_r_add
        ld a,(v_s)
        ld hl,c_fig
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        call credit
        call remember
        pop hl
        pop de
        pop bc
        pop af
        LEAVE x_fig
; 2 + 24 x (2 x the routine's 10, 28, 32, 28 + 7), and the stub's POP HL, LD B
t_fetch: db (2 + 24 * 27 + RFIX - 2) & 127,(2 + 24 * 63 + RFIX - 2) & 127,(2 + 24 * 71 + RFIX - 2) & 127,(2 + 24 * 63 + RFIX - 2) & 127
; the game's own four routines
        MACRO PLOT_BYTE turn,left,right
        ld a,(de)
        inc de
        turn
        ld c,a
        and left
        or (hl)
        ld (hl),a
        ld a,c
        and right
        inc hl
        or (hl)
        ld (hl),a
        dec hl
        ld a,(de)
        inc de
        turn
        ld c,a
        and left
        xor (hl)
        ld (hl),a
        ld a,c
        and right
        inc hl
        xor (hl)
        ld (hl),a
        ret
        ENDM
p0:     ld a,(de)
        inc de
        or (hl)
        ld (hl),a
        ld a,(de)
        inc de
        xor (hl)
        ld (hl),a
        inc hl
        ret
        MACRO TURN2
        rrca
        rrca
        ENDM
        MACRO TURN4
        swapnib
        ENDM
        MACRO TURN6
        rlca
        rlca
        ENDM
p2:     PLOT_BYTE TURN2,0x3F,0xC0
p4:     PLOT_BYTE TURN4,0x0F,0xF0
p6:     PLOT_BYTE TURN6,0x03,0xFC

; the figure into the list, its dots into own
remember:
        ld a,(v_count)
        cp MAXFIG
        jr c,.room
        ld (v_over),a
        ret
.room:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56               ; which bank stands at 0xC000: its even page
        out (c),a
        inc b
        in a,(c)
        ld hl,(v_de)
        ld de,SITE_LOCAL_PICTURES_WALKS
        ld b,0
        cp 2                    ; not-address: page of bank 1
        jr z,.bank
        ld de,SITE_LOCAL_PICTURES_MORE
        ld b,63                 ; not-address: pictures before it
        cp 12                   ; not-address: page of bank 6
        jr z,.bank
        ld de,SITE_LOCAL_PICTURES_BLAST
        ld b,126                ; not-address: pictures before it
        cp 6                    ; not-address: page of bank 3
        ret nz
.bank:  or a
        sbc hl,de
        ret c
        ld a,b
        ex de,hl
        ld b,5
        bsrl de,b               ; / 32, then / 3
        ld b,a
        ld d,171                ; not-address
        mul d,e
        ld a,d
        srl a
        add a,b
        cp NPIC
        ret nc
        ld c,a
        ; the list
        ld a,(v_count)
        add a,a
        add a,a
        ld hl,list
        add hl,a
        ld (hl),c
        inc hl
        ld a,(v_s)
        ld (hl),a
        inc hl
        ld de,(v_hl)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,v_count
        inc (hl)
        ; its mask
        ld a,c
        srl a                   ; two pictures side by side
        cp 39                   ; not-address: pairs a page
        ld b,PG_MASK
        jr c,.pg
        sub 39                  ; not-address
        inc b
.pg:    ld e,a
        ld a,b
        nextreg 0x52,a
        nextreg 0x51,PG_OWN
        ld d,8 * ROWS
        mul d,e
        ld a,d
        add a,0x40              ; not-address: slot 2
        ld b,a
        ld a,c
        and 1
        add a,a
        add a,a
        or e
        ld c,a                  ; BC = the mask
        ld hl,(v_hl)
        ld a,h
        xor 0x60                ; own: slot 1
        ld h,a
        ld de,-32
        add hl,de               ; the margin's line
        ld a,(v_s)
        or a
        ld e,2                  ; 7 dots to the right of the byte before
        jr z,.k0
        ld e,128
        cp 2
        jr z,.k
        ld e,32
        cp 4
        jr z,.k
        ld e,8
        jr .k
.k0:    dec hl
.k:     ld a,e
        ld (.m1 + 1),a
        ld (.m2 + 1),a
        ld (.m3 + 1),a
        push ix
        ld ixl,ROWS
.row:   ld a,(bc)
        inc bc
        ld d,a
.m1:    ld e,0
        mul d,e
        ld a,(hl)
        or d
        ld (hl),a
        inc hl
        ld ixh,e
        ld a,(bc)
        inc bc
        ld d,a
.m2:    ld e,0
        mul d,e
        ld a,ixh
        or d
        or (hl)
.neg_own: ld (hl),a
        inc hl
        ld ixh,e
        ld a,(bc)
        inc bc
        ld d,a
.m3:    ld e,0
        mul d,e
        ld a,ixh
        or d
        or (hl)
        ld (hl),a
        inc hl
        ld a,(hl)
        or e
        ld (hl),a
        ld a,29                 ; not-address: to the next line
        add hl,a
        ld a,5
        add bc,a
        dec ixl
        jr nz,.row
        pop ix
        nextreg 0x51,0xFF
        nextreg 0x52,10         ; not-address: the game's buffer page
        ret

; ---- the clean view comes back: a new pass begins ---------------------------------------------------------------------------
h_rest: ENTER
        ld bc,0x1000            ; not-address: bytes of the view
        ldir
        push af
        push bc
        push de
        push hl
        nextreg 0x51,PG_OWN
        ld a,(v_count)
        or a
        jr z,.none
        push ix
        ld ixl,a
        ld de,list + 2
.fig:   ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        ex de,hl
        push de
        ld a,h
        xor 0x60
        ld h,a
        ld de,-33
        add hl,de               ; the margin's line, the byte before
        xor a
        ld b,ROWS
        ld de,28                ; not-address
.l:     ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        add hl,de
        djnz .l
        pop de
        dec ixl
        jr nz,.fig
        pop ix
        xor a
.neg_list: ld (v_count),a
.none:  nextreg 0x51,0xFF
        ld de,(c_rest)
        call credit
        ld a,(R_REST + RFIX) & 127
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        LEAVE x_rest
; the original's fetches from the copy on: LD BC, 4096 times LDIR
R_REST  EQU 1 + 2 * 4096

; ---- the copies of the view: C character rows from HL to DE -----------------------------------------------------------------
h_wide: ENTER
        push ix
        push de
        push hl
        push bc
        ld a,h
        cp high SITE_LOCAL_BUFFER
        jr nz,.more
        ld a,l
        or a
        jr nz,.more
        ld de,O_WIDE            ; the first piece
        ld a,c
        call rows
        xor a
        call frame
        jr .go
.more:  ld de,(c_wide)
        ld a,c
        call rows
        ld de,(c_copy)
        call credit
.go:    pop bc
        pop hl
        pop de
        ld ixh,c
        ld a,c
        rrca
        and 0x80
        rrca                    ; R: 576 fetches a row: 64 when odd
        add a,RFIX
        and 127
        call hlib_r_set
.char:  ld ixl,8
        push de
.line:  push de
        inc de
        inc de
        inc hl
        inc hl
        DUP 28
        ldi
        EDUP
        inc hl
        inc hl
        pop de
        inc d
        dec ixl
        jp nz,.line
        pop de
        ld a,0x20
        add a,e
        ld e,a
        dec ixh
        jp nz,.char
        call copied
        pop ix
        LEAVE x_wide
; A rows of DE units: written down. HL kept
rows:   push hl
        push de
        ld b,a
        ld hl,0
.a:     add hl,de
        djnz .a
        ex de,hl
        call credit
        pop de
        pop hl
        ret
; behind a copy: the debt of the first piece; the flags of ADD A,E : DEC C; BC = 0
copied: push hl
        push de
        ld a,(v_debt)
        or a
        ld a,K_WAY
        call nz,hlib_debt_close
        xor a
        ld (v_debt),a
        pop de
        pop hl
        ld a,e
        sub 0x20
        ld e,a
        ld a,0x20
        add a,e
        ld e,a
        ld bc,1
        dec c
        ret
v_debt: db 0

h_small: ENTER
        push ix
        push de
        push hl
        push bc
        ld de,SITE_LOCAL_BUFFER + 0x205         ; not-address: line 16, column 5
        or a
        sbc hl,de
        jr nz,.more
        ld de,O_SMALL           ; the first piece
        ld a,c
        call rows
        ld a,1
        call frame
        jr .go
.more:  ld de,(c_small)
        ld a,c
        call rows
        ld de,(c_copy)
        call credit
.go:    pop bc
        pop hl
        pop de
        ld ixh,c
        ld b,c
        xor a
.r:     add a,72                ; R: 456 fetches a row
        djnz .r
        add a,RFIX
        and 127
        call hlib_r_set
.char:  ld ixl,8
        push de
.line:  push de
        DUP 22
        ldi
        EDUP
        ld a,10                 ; not-address: to the next line
        add hl,a
        pop de
        inc d
        dec ixl
        jp nz,.line
        pop de
        ld a,0x20
        add a,e
        ld e,a
        dec ixh
        jp nz,.char
        call copied
        pop ix
        LEAVE x_small

; ---- the hidden Layer 2 picture is made and shown; A = 0 the wide view, 1 the small one ------------------------------------
frame:  ld (v_kind),a
        call hlib_pace_open
        push iy
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (v_m6),a
        nextreg 0x56,PG_OWN
        ; a buffer the game has filled anew holds no figures: seen by who asked for the copy
        ld a,(v_count)
        ld (v_show),a
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,SITE_LOCAL_FILLED_MESSAGE
        or a
        sbc hl,de
        jr z,.none
        ld hl,SITE_LOCAL_FILLED_OTHER
        or a
        sbc hl,de
        jr nz,.some
.none:  xor a
        ld (v_show),a
.some:  call record             ; HL = the hidden picture's record
        ; wipe what it shows
        ld a,(hl)
        inc hl
        or a
        jr z,.cells
        ld b,a
.wipe:  push bc
        ld a,(hl)
        ld (v_x),a
        inc hl
        ld a,(hl)
        ld (v_m),a
        inc hl
        push hl
        call clip
        call nc,wipe
        pop hl
        pop bc
        djnz .wipe
.cells: call record
        ld a,1 + 2 * MAXFIG
        add hl,a
        ld b,(hl)
        ld (hl),0
        inc hl
        inc b
        jr .cn
.cell:  push bc
        ld a,(v_hid)
        ld c,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        call at_cell
        ld a,CLEAR
        ld b,8
.cl:    push hl
        DUP 8
        ld (hl),a
        inc l
        EDUP
        pop hl
        inc h
        djnz .cl
        pop hl
        pop bc
.cn:    djnz .cell
        call hlib_pace_tick
        ; the figures in their order
        call record
        ld a,(v_show)
        ld (hl),a
        inc hl
        or a
        jr z,.drawn
        ld b,a
        ld iy,list
.fig:   push bc
        push hl
        call place
        pop hl
        ld a,(v_x)
        ld (hl),a
        inc hl
        ld a,(v_m)
        ld (hl),a
        inc hl
        push hl
        call clip
        call nc,draw
        call hlib_pace_tick
        ld de,4
        add iy,de
        pop hl
        pop bc
        djnz .fig
.drawn: ld a,(v_m6)
        nextreg 0x56,a
        nextreg 0x51,0xFF
        nextreg 0x52,10         ; not-address: the game's pages
        nextreg 0x53,11         ; not-address
        ; the original's time of this pass
        ld hl,(v_credit)        ; x 8 T / 228 T x 16 = x 144 / 256
        ld d,l
        ld e,144                ; not-address
        mul d,e
        ld a,d
        ld d,h
        ld e,144                ; not-address
        mul d,e
        ld h,d
        ld l,e
        add hl,a
        ld de,0
        ld (v_credit),de
        ld a,(v_spd)
.neg_wait: call hlib_pace_wait
        call hlib_debt_open
        ld a,1
        ld (v_debt),a
        ; outside the view's lines: from line 136 on the copy is ahead of the beam
        ld de,0
.beam:  dec de
        ld a,d
        or e
        jr z,.go                ; no line counter
        call hlib_line
        ld a,h
        or a
        jr nz,.go
        ld a,l
        cp 136                  ; not-address: a video line
        jr c,.beam
.go:    ld a,(v_hid)
        ld (v_shot),a
        ld b,a
        add a,a
        add a,b
        add a,PG_L2 / 2
.neg_flip: nextreg 0x12,a
        ld a,b
        xor 1
        ld (v_hid),a
        nextreg 0x1C,1          ; the clip window: what the game copies
        ld a,(v_kind)
        or a
        jr nz,.small
        nextreg 0x18,16
        nextreg 0x18,239
        nextreg 0x18,8
        nextreg 0x18,135
        jr .on
.small: nextreg 0x18,40
        nextreg 0x18,215
        nextreg 0x18,24
        nextreg 0x18,119
.on:    ld a,2
        call layer2
        pop iy
        ret

; A = 2: Layer 2 shown, 0: not. BC lost
layer2: ld bc,HW_PORT_LAYER2
        out (c),a
        ret
; HL = the record of the hidden picture. AF, DE lost
record: ld a,(v_hid)
.of:    ld hl,recs
        or a
        ret z
        ld de,RECLEN
        add hl,de
        ret

; IY = an entry of the list: v_x = the ready picture's first column, v_m = its first line, counted from 0x4000
place:  ld l,(iy + 2)
        ld h,(iy + 3)
        ld a,l
        and 31
        add a,a
        add a,a
        add a,a
        add a,(iy + 1)
        dec a
        ld (v_x),a
        ex de,hl
        ld b,5
        bsrl de,b
        ld a,e
        dec a
        ld (v_m),a
        ret

; v_m -> v_r0, v_n: the lines inside the view (buffer lines 0-127 = 32-159 here); carry: none
clip:   ld a,(v_m)
        ld c,0
        cp 32
        jr nc,.top
        ld b,a
        ld a,32
        sub b
        ld c,a
        cp ROWS
        jr nc,.not
.top:   ld a,c
        ld (v_r0),a
        ld a,(v_m)
        ld b,a
        ld a,160
        sub b
        jr c,.not
        jr z,.not
        cp ROWS + 1
        jr c,.few
        ld a,ROWS
.few:   sub c
        jr c,.not
        jr z,.not
        ld (v_n),a
        or a
        ret
.not:   scf
        ret

; HL = the hidden Layer 2 picture's dot at v_x, line v_m + v_r0 (slots 2 and 3)
at_l2:  ld a,(v_hid)
        ld c,a
        ld a,(v_m)
        ld b,a
        ld a,(v_r0)
        add a,b
        sub 24                  ; buffer line 0 = screen line 8
        ld d,a
        ld a,(v_x)
        ld e,a
; C = the picture, D = screen line, E = column -> HL, slots 2 and 3
at_cell: ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,PG_L2
        bit 0,c
        jr z,.a
        add a,6                 ; not-address: pages of a picture
.a:     nextreg 0x52,a
        inc a
        nextreg 0x53,a
        ld a,d
        and 31
        or 0x40                 ; not-address: slot 2
        ld h,a
        ld l,e
        ret

wipe:   call at_l2
        ld a,(v_n)
        ld b,a
        ld a,CLEAR
.l:     ld c,l
        DUP 18
        ld (hl),a
        inc l
        EDUP
        ld l,c
        inc h
        djnz .l
        ret

; the picture IY, lines v_r0 on, v_n of them: every dot it has whose bit stands in own
draw:   call at_l2
        push hl
        ld a,(iy + 0)
        ld e,a
        ld hl,t_block
        add hl,a
        ld c,(hl)               ; its 16 colours
        ld a,e
        rrca
        rrca
        rrca
        rrca
        and 15
        add a,PG_PIC
        nextreg 0x51,a
        ld a,e
        and 15
        add a,a
        add a,0x20              ; not-address: slot 1
        ld d,a
        ld a,(v_r0)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld (v_pic),de
        ; own: line x 32 + column / 8, and the dots before the picture's first in that byte
        ld a,(v_m)
        ld d,a
        ld a,(v_r0)
        add a,d
        ld d,a
        ld e,32
        mul d,e
        ld a,(v_x)
        rrca
        rrca
        rrca
        and 31
        or e
        ld e,a
        ld a,d
        add a,0xC0              ; not-address: slot 6
        ld d,a
        push de
        ld a,(v_x)
        and 7
        ld b,a
        ld a,1
        jr z,.k
.sh:    add a,a
        djnz .sh
.k:     ld (.k0 + 1),a
        ld (.k1 + 1),a
        ld (.k2 + 1),a
        ld (.k3 + 1),a
        ld a,(v_n)
        ld ixl,a
        pop hl
.row:   push hl
        ld d,(hl)
.k0:    ld e,0
        mul d,e
        ld a,e
        inc hl
        ld d,(hl)
.k1:    ld e,0
        mul d,e
        or d
        ld b,a                  ; the first 8 dots
        ld a,e
        inc hl
        ld d,(hl)
.k2:    ld e,0
        mul d,e
        or d
        ld (v_v1),a
        ld a,e
        inc hl
        ld d,(hl)
.k3:    ld e,0
        mul d,e
        or d
        ld (v_v2),a
        pop hl
        ld de,32
        add hl,de
        ex (sp),hl              ; HL = Layer 2, own on the stack
        push hl
        ld de,(v_pic)
        call dots8
        ld a,(v_v1)
        ld b,a
        call dots8
        ld a,(v_v2)
        and 0xC0
        jr z,.next
        ld b,a
        ld de,(v_pic)
        inc d
        call dots2
.next:  ld hl,(v_pic)
        ld a,8
        add hl,a
        ld (v_pic),hl
        pop hl
        inc h
        ex (sp),hl
        dec ixl
        jp nz,.row
        pop hl
        ret
; 8 dots: B = which are to be seen, DE = the picture's bytes, HL = Layer 2, C = the colours
dots8:  ld a,b
        or a
        jr nz,dots_some
        ld a,4
        add de,a
        ld a,8
        add a,l
        ld l,a
        ret
dots_some:
        DUP 3
        call dots2
        EDUP
dots2:  sla b
        jr nc,.a
        ld a,(de)
        and 0xF0
        jr z,.a
        swapnib
        or c
        ld (hl),a
.a:     inc l
        sla b
        jr nc,.b
        ld a,(de)
        and 0x0F
        jr z,.b
        or c
        ld (hl),a
.b:     inc l
        inc de
        ret

; ---- Layer 2 off: the other screen is shown, a box covers the view -------------------------------------------------------------
        MACRO HIDE to,fix
        ENTER
        push af
        push bc
        ld a,(fix + RFIX) & 127
        call hlib_r_set
        xor a
        call layer2
        pop bc
        pop af
        LEAVE to
        ENDM
h_off:  ENTER
        push bc
        push af
        ld a,(1 + RFIX) & 127
        call hlib_r_set
        xor a
.neg_off: call layer2
        pop af
        pop bc
        ld a,(SITE_LOCAL_SHADOW)            ; displaced
        LEAVE x_off
h_pause: HIDE x_pause,1
h_leave: HIDE x_leave,1

; ---- the scan map is painted over the whole view, cell by cell: Layer 2 goes off before the first ----------------------------
h_scan: ENTER
        ld (SITE_LOCAL_SCAN_PLACE),hl       ; displaced
        push af
        push bc
        ld a,(1 + RFIX) & 127
        call hlib_r_set
        xor a
        call layer2
        pop bc
        pop af
        LEAVE x_scan

; D = row, E = column -> HL = that cell of the shown Layer 2 picture
shown_cell:
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(v_shot)
        ld c,a
        jp at_cell
wipe_cell:
        ld a,CLEAR
        ld b,8
.l:     push hl
        DUP 8
        ld (hl),a
        inc l
        EDUP
        pop hl
        inc h
        djnz .l
        ret
game_pages:
        nextreg 0x52,10         ; not-address: the game's pages
        nextreg 0x53,11         ; not-address
        ret

; ---- the cursor: HL = its cell in the shown screen; the game keeps the 8 bytes under it and puts them back in the next pass, over
; the new view too. The Layer 2 dots go the same way -----------------------------------------------------------------------------
h_curs: ENTER
        push af
        push bc
        push de
        push hl
        ld a,RFIX & 127         ; the entry's own LD DE is one
        call hlib_r_set
        ld (v_curhl),hl
        call screen_cell
        call shown_cell
        push hl
        ld de,v_cur
        ld b,8
.l:     push bc
        push hl
        ld bc,8
        ldir
        pop hl
        pop bc
        inc h
        djnz .l
        pop hl
        call wipe_cell
        ld a,1
        ld (v_curon),a
        call cursor_end
        pop hl
        pop de
        pop bc
        pop af
        LEAVE x_curs
cursor_end:
        call game_pages
        ld de,(c_cell)
        jp credit
h_curr: ENTER
        push af
        push bc
        push de
        push hl
        ld a,RFIX & 127         ; the entry's own LD DE is one
        call hlib_r_set
        ld a,(v_curon)
        or a
        jr z,.end
        call screen_cell
        push de
        ld a,(v_shot)
        call record.of          ; the cell may show dots outside the figures' boxes: wiped with them
        ld a,1 + 2 * MAXFIG
        add hl,a
        ld a,(hl)
        cp CELLS
        pop de
        jr nc,.end
        inc (hl)
        inc hl
        add a,a
        add hl,a
        push hl
        call shown_cell
        ex (sp),hl
        ld (hl),e
        inc hl
        ld (hl),d
        pop de
        ld hl,v_cur
        ld b,8
.l:     push bc
        push de
        ld bc,8
        ldir
        pop de
        pop bc
        inc d
        djnz .l
.end:   call cursor_end
        pop hl
        pop de
        pop bc
        pop af
        LEAVE x_curr
; HL = a cell's first byte in the shown screen -> D = row, E = column
screen_cell:
        ld a,h
        and 0x18
        ld d,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or d
        ld d,a
        ld a,l
        and 31
        ld e,a
        ret

t_block: ds NPIC                ; the colours of each picture: 16 + 16 x its kind (the build writes them)
code_end:
        ASSERT code_end <= 0x2000

; ---- start-up, called once by the loader stub: both Layer 2 pictures clear, the colours, the registers --------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
SETUP_WINDOW EQU 0xA000         ; not-address: the MMU slot 5 window
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2              ; no stack while slot 5 is changed: the game's own may lie there
.p:     nextreg 0x55,a
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),CLEAR
        ldir
        inc a
        cp PG_L2 + 12           ; not-address: pages of the two pictures
        jr nz,.p
        nextreg 0x55,5          ; the game's own page
; how fast is memory at 28 MHz? 290,000 T from picture line 0 on: 160 lines, or 190 when it waits
        ld bc,HW_PORT_NEXT_REG_SELECT
.sync:  ld a,0x1E
        call .read
        rrca
        jr c,.sync
        ld a,0x1F
        call .read
        or a
        jr nz,.sync
        ld de,11153
.work:  dec de
        ld a,d
        or e
        jr nz,.work             ; 26 T
        ld a,0x1F
        call .read
        cp 175
        jr nc,.slow
        nextreg 0x55,PG_CODE
        ld hl,SETUP_WINDOW + c_quick
        ld de,SETUP_WINDOW + c_table
        ld bc,c_end - c_table
        ldir
.slow:  nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes, auto-increment on: it stays so
        nextreg 0x40,0
        ld hl,colours
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a pixel
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,CLEAR
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        xor a
        out (c),a               ; hidden until a view is copied
        ret
.read:  out (c),a
        inc b
        in a,(c)
        dec b
        ret
colours: ds 256,CLEAR           ; Layer 2 colours by entry (the build writes them)
setup_end:

        SAVEBIN "ufo_stubs.bin",s_full,stubs_end-s_full
        SAVEBIN "ufo_code.bin",0,code_end
        SAVEBIN "ufo_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

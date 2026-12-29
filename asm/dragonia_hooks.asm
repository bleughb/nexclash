; Dragonia (Astros Productions 1988, 128K): the two figures (hero, companion) as hardware sprites.
; Engine nexclash/dragonia.py, facts games/dragonia.md, addresses docs/sites/dragonia.json.
; The drawer (0xBE05) still saves the background under the figure and computes its bytes; its one store (0xBE79) is a NOP
; for a picture the build holds, so the screen keeps the bare scenery and the registers leave as the original's. The restore
; puts back what the drawer saved (the same bytes). The hooks only add: sprite show, sprite hide.
; R: interrupts off: none falls inside the drawer's hooks (they run long after the HALT of 0xBDE3, long before the next).
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 40                                  ; not-address: 8K page of the worker, at slot 3
PG_PAT  EQU 42                                  ; not-address: first page of the patterns, 10 pictures a page, at slot 7
CODE_ORG EQU 0x6000                             ; not-address: where the worker stands (slot 3)
GAME_P3 EQU 11                                  ; not-address: the game's own page of slot 3 (bank 5, upper)
PICS    EQU 48                                  ; not-address: pictures
PICLEN  EQU 768                                 ; not-address: pattern bytes of a picture
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup (stub bank, at 0xC000)
STUB_HI EQU 21                                  ; not-address: the stub bank's upper page (z80tonex.STUB_BANK 10)
        INCLUDE "lib/hlib_speed.asm"
HLIB_V_R EQU v_r

D_ALL   EQU 116                                 ; not-address: R delta of every entry

; ================= resident: the game's dead bytes 0xBA78-0xBB45 =================
        ORG SITE_LOCAL_SCRATCH_AREA
v_r:    DB 0,0,0
v_sp:   DB 0
        INCLUDE "lib/hlib_r.asm"
r_gate:                                         ; HL = worker routine. Keeps every register and flag but HL
        HLIB_R_IN
        push af
        push bc
        push de
        push ix
        HLIB_SPEED_IN v_sp
        nextreg 0x53,PG_HOOK
        call jphl
        nextreg 0x53,GAME_P3
        HLIB_SPEED_OUT v_sp
        ld a,D_ALL
        call hlib_r_set
neg_ix: pop ix
        pop de
        pop bc
        HLIB_R_OUT
        pop af
        ret
jphl:   jp (hl)
        MACRO ENTRY worker
        push hl
        ld hl,worker
        call r_gate
        pop hl
        ENDM
r_drw:  ENTRY h_draw
        ld hl,SITE_LOCAL_TABLE_LINES
        jp SITE_LOCAL_DRAWER_ENTRY+3
r_rst:  ENTRY h_restore
        ld hl,SITE_LOCAL_TABLE_LINES
        jp SITE_LOCAL_RESTORE_ENTRY+3
r_scr:  ENTRY h_tile
        ld hl,0x4021                            ; not-address: the view shift's own first value
        ret
r_win:  ENTRY h_word
        ld hl,3                                 ; not-address: the window's own first value
        ret
r_mrk:  ENTRY h_word
        ld hl,65                                ; not-address: the marker's own first value
        ret
res_end:

; ================= the worker's page, slot 3 =================
        ORG CODE_ORG
; Only the figures the redraw writes over go off (a tile far from a standing figure leaves it on the screen)
h_tile:                                         ; a room tile: six columns from the tile's own column + 1
        ld a,(SITE_LOCAL_TILE_COLUMN)
        inc a
        ld d,a
        add a,5
        ld e,a
        jr h_over
h_word: ld de,0x030D                            ; not-address: the word window's columns 3 to 13
sprites_off:                                    ; the sprites under a redraw go off (a second name for h_over)
h_over:                                         ; D..E = the columns written
        ld ix,v_fig
        call .one
        ld ix,v_fig+FIGLEN
        call .one
        jp h_attrs
.one:   ld a,(ix+6)                             ; the figure's three columns
        add a,2
        cp d
        ret c
        ld a,e
        cp (ix+6)
neg_far: ret c
        ld (ix+0),0
        ret

h_restore:
        ld a,(SITE_LOCAL_VAR_MODE)                    ; 2: restore then draw (the draw replaces), 0: the figure leaves
        or a
        ret nz
        call h_slot
        ld (ix+0),0
        jp h_attrs

h_slot:                                         ; IX = the figure record of the slot (0xBF04), A = 0 or 1
        ld a,(SITE_LOCAL_VAR_SLOT)                    ; low byte of the save buffer: 0x0E hero, 0x86 companion
        ld ix,v_fig
        cp 0x86                                 ; not-address: the companion's buffer, low byte
        ld a,0
        ret nz
        ld ix,v_fig+FIGLEN
        inc a
        ret

h_draw:
        push ix
        call h_draw2
        pop ix
        ret
h_draw2:
        ld hl,(SITE_LOCAL_VAR_PICTURE)
        ld de,v_pics
        ld b,PICS
.find:  ld a,(de)
        inc de
        cp l
        jr nz,.no
        ld a,(de)
        cp h
        jr z,.got
.no:    inc de
        djnz .find
        ld a,0x12                               ; not-address: LD (DE),A - an unlisted picture is drawn as the game does
        ld (SITE_LOCAL_DRAWER_STORE),a
        call h_slot
        ld (ix+0),0
        jp h_attrs
.got:
neg_store: ld a,0
        ld (SITE_LOCAL_DRAWER_STORE),a                ; NOP: the figure stays off the screen
        ld a,PICS
        sub b
        ld (v_n),a
        ld hl,(SITE_LOCAL_VAR_MAP)
        ld de,0x07E0                              ; not-address: the depth bytes in the map
        add hl,de
        ld bc,0x0300                            ; not-address: B = 3 columns, C = their bits
.col:   ld a,(hl)
        inc hl
        dec a
        jr nz,.open
        scf
        jr .bit
.open:  or a
.bit:   rl c                                    ; column 0 ends as bit 2
        djnz .col
        ld a,c
        ld (v_shut),a
        call h_slot
        ld (v_s),a
        ld a,(v_n)
        ld e,a
        ld d,0
        ld hl,v_kind
        add hl,de
        ld a,(hl)
        ld (ix+1),a                             ; the palette offset of the kind
        ld a,(SITE_LOCAL_VAR_COLUMN)
        ld (ix+6),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,30                                ; not-address: sprite X 32 is screen 0; the box starts 2 left
        add hl,de
        ld (ix+2),l
        ld (ix+3),h
        ld a,(ix+4)                             ; upload into the buffer that is not shown
        xor 6
        ld (ix+4),a
        ld b,a
        ld a,(v_s)
        or a
        ld a,b
        jr z,.base
        add a,12
.base:  ld (ix+5),a                             ; first pattern (128-byte units) of the figure
        call h_load
        ld (ix+0),1
        ld a,(v_s)
        ld (v_last),a
        jp h_attrs

h_load:                                         ; picture v_n into the patterns (ix+5), shut columns cleared
        ld a,(ix+5)
        rrca                                    ; slot = n / 2, half = bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_n)
        ld c,PG_PAT
.page:  cp 10
        jr c,.in
        sub 10
        inc c
        jr .page
.in:    ld b,a
        ld a,c
        nextreg 0x57,a
        ld a,b
        add a,a
        add a,b                                 ; a picture is 768 bytes: n * 3 pages of 256
        add a,0xE0                              ; not-address: slot 7
        ld h,a
        ld l,0
        ld a,(v_shut)
        or a
        jr z,.send
        ld de,v_work
        ld bc,PICLEN
        ldir
        push ix
        call h_cut
        pop ix
        ld hl,v_work
.send:  ld bc,0x005B                            ; not-address: the pattern port; B = 0: 256 bytes
        otir
        otir
        otir
        ld a,(SITE_LOCAL_VAR_BANKM)
        and 7
        add a,a
        inc a
        nextreg 0x57,a
        ret

h_cut:                                          ; a byte = two dots; the box's dots 2..25 are the picture's 24
        ld a,(v_shut)
        ld c,a
        bit 2,c
        ld de,0x0005                            ; not-address: from byte 0, five (the margin with it)
        call nz,.run
        bit 1,c
        jr z,.two
        ld de,0x0503                            ; not-address: from byte 5, three
        call .run
        ld de,0x8001                            ; not-address: the right pattern's byte 0
        call .run
.two:   bit 0,c
        ld de,0x8105                            ; not-address: the right pattern's bytes 1 to 5
        ret z
.run:                                           ; D = start in a pattern pair (256 bytes), E = bytes, rows of 8
        ld hl,v_work
        ld a,d
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld b,48                                 ; not-address: rows of the box
        ld ixl,16                               ; not-address: rows of a pattern
.row:   push hl
        ld ixh,e
.byte:  ld (hl),0
        inc hl
        dec ixh
        jr nz,.byte
        pop hl
        ld a,l
        add a,8
        ld l,a
        adc a,h
        sub l
        ld h,a
        dec ixl
        jr nz,.next
        ld ixl,16                               ; not-address: the next pair: 256 bytes on from the pair's start
        ld a,l
        add a,128                               ; not-address: the other pattern of the pair
        ld l,a
        adc a,h
        sub l
        ld h,a
.next:  djnz .row
        ret

h_attrs:                                        ; sprites 0-5 the figure drawn before, 6-11 the last drawn (in front)
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_last)
        or a
        ld ix,v_fig+FIGLEN
        jr z,.first
        ld ix,v_fig
.first: call .one
        ld a,(v_last)
        or a
        ld ix,v_fig
        jr z,.second
        ld ix,v_fig+FIGLEN
.second:
.one:   ld d,95                                 ; not-address: Y 32 is line 0; the box starts a line above 64
        ld e,0                                  ; patterns in order
        ld b,3
.rows:  push bc
        ld l,(ix+2)
        ld h,(ix+3)
        call .spr
        ld bc,16
        add hl,bc
        call .spr
        ld a,d
        add a,16
        ld d,a
        pop bc
        djnz .rows
        ret
.spr:   ld a,l
        out (0x57),a
        ld a,d
        out (0x57),a
        ld a,(ix+1)
        or h
        out (0x57),a
        ld a,(ix+5)
        add a,e
        inc e
        rra                                     ; pattern slot; carry = the half
        ld c,0x80                               ; not-address: 4 bits a dot
        jr nc,.low
        ld c,0xC0                               ; not-address: the second half
.low:   and 0x3F
        bit 0,(ix+0)
        jr z,.off
        or 0x80                                 ; not-address: visible
.off:   or 0x40                                 ; not-address: a fifth byte follows
        out (0x57),a
        ld a,c
        out (0x57),a
        ret

FIGLEN  EQU 7                                   ; not-address: on, palette, X low, X high, buffer, pattern, column
v_fig:  DS FIGLEN*2
v_last: DB 0
v_s:    DB 0
v_n:    DB 0
v_shut: DB 0
v_pics: DS PICS*2                               ; the pictures' addresses
v_kind: DS PICS                                 ; palette offsets (kind * 16)
v_work: DS PICLEN
code_end:

; ================= the loader stub's set-up =================
        ORG SETUP_ORG
setup:  ld (stub_sp),sp
        ld sp,stack_top
        nextreg 0x15,0x01                       ; sprites on
        nextreg 0x4B,0x00                       ; not-address: index 0 see-through
        nextreg 0x43,0x20                       ; not-address: the sprites' first palette
        ld hl,colours
        ld b,7                                  ; not-address: kinds
        ld d,1
.kind:  ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        ld a,d
        add a,16
        ld d,a
        djnz .kind
        nextreg 0x43,0x00
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128                                ; not-address: every sprite off
.off:   xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz .off
        nextreg 0x53,PG_HOOK
        call h_draw                             ; the hero stands on the start screen
        ld a,0x12                               ; not-address: the game's own store again
        ld (SITE_LOCAL_DRAWER_STORE),a
        nextreg 0x53,GAME_P3
        nextreg 0x57,STUB_HI                    ; the stub's own upper page again
        ld sp,(stub_sp)
        ret
stub_sp: DW 0
        DS 64
stack_top:
colours: DS 21
setup_end:

        SAVEBIN "dragonia_res.bin",SITE_LOCAL_SCRATCH_AREA,res_end-SITE_LOCAL_SCRATCH_AREA
        SAVEBIN "dragonia_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "dragonia_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

; Sai Combat (Mirrorsoft 1986, 48K): both fighters, the throwing star and the hit mark as hardware sprites over the game's own
; clean scene. Engine nexclash/sai_combat.py, facts games/sai_combat.md, sites docs/sites/sai_combat.json.
; The game composes scene and men in the work page and copies it to the screen. The build keeps the work page as it stands
; BEFORE the first man (h_keep), lets the game's plotters run unchanged, and at the copy sends the kept scene and two sets of
; sprites (h_show), then waits out the rest of the original copy's time (a table by the raster line it started at).
; Stubs: RAM nothing touches (STUB). Hook code, tables and the kept scene: one 8K page in slot 0, the picture library in
; slot 1, only with interrupts off (the game reads the ROM's bytes when they are on).
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 32                                  ; not-address: 8K page of the hooks
STUB    EQU 0x5E00                              ; not-address: see docs/sites (local.scratch.stubs)
HSTACK  EQU 0x0800                              ; not-address: top of the hooks' own stack
PINFO   EQU 0x0800                              ; not-address: 8 bytes a picture 0-53: tiles, page, address, tile list
KEPT    EQU 0x1000                              ; not-address: the 2,048 bytes of the scene before the men
LINES   EQU 0x1800                              ; not-address: 312 bytes: lines the original copy takes less LBASE, by start line
LBASE   EQU 100                                 ; not-address: added to a LINES byte
PALS    EQU 0x1C00                              ; not-address: 5 palettes of entries 1-15 (the build and a paint file write them)
SPR_STAR EQU 40                                 ; not-address: sprite ids
SPR_MARK EQU 41                                 ; not-address
NSPR    EQU 42                                  ; not-address
HALF    EQU 60                                  ; not-address: patterns of one half
PAT_STAR EQU 120                                ; not-address: two star pictures, then the mark
PAT_MARK EQU 122                                ; not-address
PAL_STAR EQU 0x20                               ; not-address: palette offsets << 4
PAL_RED EQU 0x30                                ; not-address
PAL_GREEN EQU 0x40                              ; not-address
D_KEEP  EQU 122                                   ; not-address: R: see hlib_r; set from the verifier
D_SHOW  EQU 123                                   ; not-address
D_STAR  EQU 113                                   ; not-address
D_MARK  EQU 109                                   ; not-address
D_HON   EQU 109                                   ; not-address
D_HOFF  EQU 111                                   ; not-address
D_WIPE  EQU 112                                   ; not-address
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; =============================== stubs in RAM ===============================
        ORG STUB
        INCLUDE "lib/hlib_r.asm"
        MACRO PAGEIN
        nextreg 0x50,PG_HOOK
        ENDM
        MACRO PAGEOUT
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ENDM
; a hook reached with interrupts on: AF and HL kept, IFF restored, R as the original
        MACRO WRAP handler, delta
        push af
        push hl
        ld hl,handler
        ld a,delta
        call common
        pop af
        HLIB_R_OUT
        ENDM
common: ld (v_call+1),hl
        ld (v_d),a
        pop hl                                  ; the way back ...
        ex (sp),hl                              ; ... under it, and HL is the caller's again
        HLIB_R_IN
        HLIB_IFF_DI
        push af
        PAGEIN
v_call: call 0
        PAGEOUT
        ld a,(v_d)
        call hlib_r_set
        pop af
        HLIB_IFF_EI
        ret
v_d:    db 0

; 0x6923 LD A,(order) -> CALL s_keep (interrupts off here: inside the view routine)
s_keep: push af
        HLIB_R_IN
        PAGEIN
        call h_keep
        PAGEOUT
        ld a,D_KEEP
        call hlib_r_set
        pop af
        ld a,(SITE_LOCAL_VAR_MOVE1)
        HLIB_R_OUT
        ret

; 0x6955 the copy of the view -> CALL s_show : JR to the EI behind it (interrupts off). Leaves what the LDIR leaves:
; BC = 0, DE and HL past the two areas, A kept, F as its last step
s_show: push af
        HLIB_R_IN
        PAGEIN
        call h_show
        PAGEOUT
!neg_r:  ld a,D_SHOW
        call hlib_r_set
        pop af
neg_reg_from:
        ld hl,SITE_LOCAL_WORK_LAST
        ld de,scrap
        ld bc,1
        ldir
!neg_de: ld de,SITE_LOCAL_VIEW_END
        HLIB_R_OUT
        ret
scrap:  db 0,0

; 0x7173 CALL star plotter -> CALL s_star
s_star: call SITE_LOCAL_STAR_PLOT
        WRAP h_star, D_STAR
        ret

; 0x6328 LD (DE),A : LD (mark.cell),DE -> CALL s_mark : NOP NOP
s_mark: ld (v_a),a
        ld (SITE_LOCAL_VAR_MARKCELL),de
        ld (v_de),de
        WRAP h_mark, D_MARK
        ret

; 0x7380 LD HL,(star.cell) : LD A,(IX+9) : LD (HL),A -> CALL s_hon : 4 NOP
s_hon:  ld hl,(SITE_LOCAL_VAR_STARCELL)
        ld a,(ix+9)
        ld (v_a),a
        WRAP h_hon, D_HON
        ret

; 0x73A2 LD HL,(star.cell) : LD (HL),0x30 -> CALL s_hoff : 2 NOP
s_hoff: ld hl,(SITE_LOCAL_VAR_STARCELL)
        ld (hl),0x30
        WRAP h_hoff, D_HOFF
        ret

; 0x8399 LD BC,0x0020 in the scene painter -> CALL s_wipe
s_wipe: ld bc,0x20                             ; not-address: one row of cells
        ld (v_de),hl
        WRAP h_wipe, D_WIPE
        ret

        db 0                                   ; the last RET and the variables lie apart (the divergence check reads the byte after it)
HLIB_V_R:
        ds 3
v_a:    db 0
v_de:   dw 0
stub_end:
        ASSERT stub_end <= STUB + 0x180

; =============================== the hook page ===============================
        ORG 0x0000
h_keep: ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call rline                              ; this hook's own lines: h_show's wait is that much shorter
        ld (v_k0),hl
        ld hl,SITE_LOCAL_WORK_VIEW
        ld de,KEPT
        ld bc,0x800                            ; not-address: a third's pixels
!neg_keep: ldir
        ; which man is drawn last, in front: the game's own test (two tables of ten moves)
        ld a,(SITE_LOCAL_VAR_MOVE1)
        cp 13
        jr z,.other
        ld hl,SITE_LOCAL_TABLE_ORDER1
        ld bc,10                               ; not-address
        cpir
        ld a,1                                 ; not found: the right man in front
        jr nz,.set
        xor a
        jr .set
.other: ld a,(SITE_LOCAL_VAR_MOVE2)
        ld hl,SITE_LOCAL_TABLE_ORDER2
        ld bc,10                               ; not-address
        cpir
        ld a,1
        jr z,.set
        xor a
.set:
!neg_order: ld (v_front),a
        call rline
        ld de,(v_k0)
        call since
        ld (v_keepn),hl
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld sp,(v_sp)
        ret

; HL = the raster line 0-311. A, BC lost
rline:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        cp h
        jr nz,rline
        ret

; HL = the line now, DE = an earlier line -> HL = the lines between them
since:  or a
        sbc hl,de
        ret nc
        ld de,312                              ; not-address: lines of a 48K frame
        add hl,de
        ret

h_show: ld (v_sp),sp
        ld sp,HSTACK
        push ix
        HLIB_SPEED_IN_SP
        call rline
        ld (v_line0),hl
        ld a,(v_half)
!neg_half: xor HALF
        ld (v_half),a
        ld (v_pat),a
        xor a
        ld (v_n),a
        ld a,(v_front)                         ; the back man first
        xor 1
        call man
        ld a,(v_front)
        call man
        ; nothing changes while the beam is on the view or just above it
.w128:  call rline
        ld a,h
        or a
        jr nz,.go
        ld a,l
        cp 40
        jr c,.go
!neg_beam: cp 128
        jr c,.w128
.go:    ld hl,list
        xor a
.attr:  ld (v_id),a
        nextreg 0x34,a
        ld b,a
        ld a,(v_n)
        ld c,a
        ld a,b
        cp c
        jr nc,.off
        ld a,(hl)
        nextreg 0x35,a
        inc hl
        ld a,(hl)
        nextreg 0x36,a
        inc hl
        ld a,(hl)
        nextreg 0x37,a
        inc hl
        ld a,(hl)
        nextreg 0x38,a
        inc hl
        ld a,(hl)
        nextreg 0x39,a
        inc hl
        jr .next
.off:   nextreg 0x38,0
.next:  ld a,(v_id)
        inc a
!neg_off: cp NSPR
        jr c,.attr
        ld a,64
        call clip
        ld a,(v_cont)
        or a
        jr nz,.known
        ; the first time: the original's copy at 3.5 MHz, timed, says whether this machine has memory waits
        HLIB_SPEED_OUT_SP                       ; the game's own speed, as for the original's copy
        call rline
        ld (v_k0),hl
        ld hl,KEPT
        ld de,SITE_LOCAL_VIEW_SCREEN
        ld bc,0x800                            ; not-address: a third's pixels
        ldir
        call rline
        HLIB_SPEED_IN_SP                       ; BC and A only
        ld de,(v_k0)
        call since
        push hl
        ld hl,(v_k0)
        ld de,LINES
        add hl,de
        ld a,(hl)
        add a,LBASE - 19                       ; not-address: half the least difference between the two
        pop hl
        ld e,a
        ld d,0
        or a
        sbc hl,de
        ld a,1                                 ; 1: with memory waits
        jr nc,.meas
        inc a                                  ; 2: without
.meas:  ld (v_cont),a
        jr .done
.known: ld hl,KEPT
        ld de,SITE_LOCAL_VIEW_SCREEN
        ld bc,0x800                            ; not-address: a third's pixels
!neg_copy: ldir
        ; wait out the original copy: its length in lines by the line it started at
        ld a,(v_cont)
        ld hl,192                              ; not-address: lines of the copy without memory waits (43,008 T)
        cp 2
        jr z,.need
        ld hl,(v_line0)
        ld de,LINES
        add hl,de
        ld l,(hl)
        ld h,0
        ld de,LBASE
        add hl,de
.need:  ld de,(v_keepn)
        or a
        sbc hl,de
        ld (v_need),hl
.wait:  call rline
        ld de,(v_line0)
        call since
        ld de,(v_need)
        or a
        sbc hl,de
!neg_wait: jr c,.wait
.done:  HLIB_SPEED_OUT_SP
!neg_ix: pop ix
        ld sp,(v_sp)
        ret

; sprite clip window: the view from line A down
clip:   nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        nextreg 0x19,127
        ret

; A = 0 the left man, 1 the right man: his picture's tiles into the free half and into the list
man:    ld (v_who),a
        or a
        ld ix,SITE_LOCAL_REC_LEFT
        ld a,0
        jr z,.r
        ld ix,SITE_LOCAL_REC_RIGHT
        ld a,0x10                              ; not-address: palette offset 1
.r:
!neg_pal: ld (v_pal),a
        ld a,(ix+6)
        and 63
        ret z
        cp 54
        ret nc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,PINFO
        add hl,de
        ld b,(hl)                              ; tiles
        inc hl
        ld a,(hl)
        nextreg 0x51,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                              ; DE = the patterns
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                 ; HL = the tile offsets
        push hl
        push de
        ; the place: line 0-63 of the bottom row and the column, from the work address
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        and 7
        ld c,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or c
        add a,96                               ; view's first line + the sprites' border
!neg_y:  ld (v_y),a
        ld a,l
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        ld a,(ix+3)
        or a
        jr nz,.n
!neg_mir: ld de,32+88                           ; not-address: mirrored: 103 - x, the tile's left edge
.n:     add hl,de
        ld (v_x),hl
        ld a,(ix+3)
        ld (v_face),a
        pop de
        pop ix                                 ; IX = the tile offsets
.tile:  push bc
        ; the pattern v_pat
        ld a,(v_pat)
        srl a
        ld c,a
        ld a,0
        rra
        or c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ex de,hl
        ld bc,0x005B                           ; not-address: port 0x5B
        ld b,128
        otir
        ex de,hl
        ; the list entry
        ld a,(v_n)
        ld c,a
        add a,a
        add a,a
        add a,c
        ld c,a
        ld b,0
        ld hl,list
        add hl,bc
        push hl
        ld a,(ix+0)                            ; x offset, signed
        ld c,a
        add a,a
        sbc a,a
        ld b,a
        ld a,(v_face)
        or a
        ld hl,(v_x)
        jr z,.mx
        add hl,bc
        ld a,0
        jr .xs
.mx:    or a
        sbc hl,bc
        ld a,8                                 ; mirror
.xs:    ld b,a
        ld a,h
        and 1
        or b
        ld b,a
        ld a,(v_pal)
        or b
        ld b,a                                 ; attribute 2
        ld c,l
        pop hl
        ld (hl),c
        inc hl
        ld a,(v_y)
        add a,(ix+1)
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld a,(v_pat)
        ld c,a
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (hl),a
        inc ix
        inc ix
        ld hl,v_pat
        inc (hl)
        ld hl,v_n
        inc (hl)
        pop bc
!neg_tiles: djnz .tile
        ret

; the star, just drawn by the game: its sprite over it
h_star: ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x34,SPR_STAR
        ld de,(SITE_LOCAL_VAR_STARAT)
        ld a,(SITE_LOCAL_VAR_STARPIC)
        and 1
        add a,PAT_STAR
        ld c,PAL_STAR
!neg_star: call small
        jp hout

; the hit mark: v_de = its cell, v_a = the colour the game would write
h_mark: ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x34,SPR_MARK
        call hitpal
        ; attribute address -> the cell's screen address
        ld de,(v_de)
        ld a,d
        and 3
        add a,a
        add a,a
        add a,a
        or 0x40
        ld d,a
        ld a,PAT_MARK
!neg_mark: call small
        jp hout

; a 16 x 16 sprite whose 8 x 8 picture starts at (1,1): DE = screen address of the cell, A = pattern, C = palette
small:  ld b,a
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        push de
        ld de,31
        add hl,de
        pop de
        ld a,l
        nextreg 0x35,a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or l
        add a,31
        nextreg 0x36,a
        ld a,h
        and 1
        or c
        nextreg 0x37,a
        ld a,b
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret

; C = the palette of the colour v_a (ink 2 = red, else green)
hitpal: ld a,(v_a)
        and 7
        cp 2
        ld c,PAL_RED
        ret z
        ld c,PAL_GREEN
        ret

hout:   HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld sp,(v_sp)
        ret

; a star that hits: its sprite takes the colour of the flash, then its own again
h_hon:  ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        call hitpal
        nextreg 0x34,SPR_STAR
        ld a,c
!neg_hon: nextreg 0x37,a
        jp hout
h_hoff: ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x34,SPR_STAR
!neg_hoff: nextreg 0x37,PAL_STAR
        jp hout

; a new scene is painted row by row over the men: v_de = the row just painted (second third = the view)
h_wipe: ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,(v_de)
        ld a,h
        and 0xF8
        cp 0x48
        jp nz,hout
        ld a,l
        and 0xE0
        rrca
        rrca
        add a,72
        cp 128
        jr c,.c
        ld b,NSPR
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        jp hout
.c:
!neg_wipe: call clip
        jp hout

v_sp:   dw 0
v_front: db 0
v_half: db 0
v_pat:  db 0
v_n:    db 0
v_id:   db 0
v_who:  db 0
v_pal:  db 0
v_face: db 0
v_y:    db 0
v_x:    dw 0
v_line0: dw 0
v_need: dw 0
v_k0:   dw 0
v_keepn: dw 0
v_cont: db 0                                   ; 0 not yet timed, 1 memory waits, 2 none
list:   ds 40 * 5
code_end:
        ASSERT code_end <= 0x07C0

; =============================== start-up, called once by the loader stub ===============================
        ORG 0xD000                              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x4B,0
        nextreg 0x50,PG_HOOK
        ld hl,PALS
        ld d,0                                  ; offset
.p:     ld a,d
        inc a
        nextreg 0x40,a
        ld b,15
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        ld a,d
        add a,16
        ld d,a
        cp 80
        jr c,.p
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,64
        nextreg 0x19,127
        nextreg 0x15,0x01
        ld a,PAT_STAR / 2
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,0x1E80                            ; not-address: the three small patterns, at the hook page's end (paint_figures)
        ld de,384                               ; not-address: 3 x 128
.u:     ld a,(hl)
        out (0x5B),a
        inc hl
        dec de
        ld a,d
        or e
        jr nz,.u
        nextreg 0x50,0xFF
        ret
setup_end:

        SAVEBIN "sc_stub.bin",STUB,stub_end-STUB
        SAVEBIN "sc_code.bin",0,code_end
        SAVEBIN "sc_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

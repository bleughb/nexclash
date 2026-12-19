; Snare (Holburn, 128K) - the moving figures become hardware sprites.
;
; The game draws every figure with one record-driven plotter (one call site, C = the record's index, the record's
; fields copied to seven bytes). The hook replaces it for the types that move (palette index per type in `tcol`):
; the figure becomes sprite number = record index, its 16x16 bitmap a 4-bit pattern (ink = the type's colour, paper
; transparent) cached by graphic address. The colour cells under it are never painted, so there is no clash. Every
; other type (animated scenery, items, bricks, explosions) goes through the game's own plotter on the ordinary screen;
; a record whose sprite is shown loses it then (a figure that dies turns into an explosion on the screen). A record
; last drawn on the screen that becomes a sprite first has its screen footprint blanked by the game's own plotter
; (the blank graphic), as the game itself erases it. The skull's dissolve effect reads its picture from the screen:
; at its entry the figure is drawn on the screen at the source position and its sprite hidden, so the particles appear.
; Sprites are cleared and the layer switched on at the start of a level loop and off at its end. No speed change, no
; interrupt change, no game register left different (the plotter's own register results are dead at its return).
        DEVICE ZXSPECTRUMNEXT

FLD     EQU SITE_LOCAL_PLOT_FIELDS      ; row, col, y step, x step, type, frame, anim
LIST    EQU SITE_LOCAL_RECORD_LIST
NLIST   EQU 0x10000-SITE_LOCAL_RECORD_LIST
NREC    EQU 128                         ; not-address: record states kept (the sprite slots)
NPAT    EQU 128                         ; not-address: pattern slots (4-bit patterns)

        ORG SITE_SCRATCH_AREA

; ---- the plotter: C = record index; the fields are in memory ----
h_plot: push af
        push bc
        push de
        push hl
        ld a,c
        ld (v_idx),a
        ld a,(FLD+4)
        cp 5
        jp nc,.ula
        ld e,a
        ld d,0
        ld hl,tcol
        add hl,de
        ld a,(hl)
        or a
        jp z,.ula
        ld (v_col),a
        ld a,(v_idx)
        cp NPAT
        jp nc,.ula
        ld e,a
        ld d,0
        ld hl,state
        add hl,de
        ld a,(hl)
        cp 2
        jr nz,.nr
        call erase
.nr:    ld a,(FLD+4)                    ; graphic: pointer table, type * 8 + frame * 2
        add a,a
        add a,a
        add a,a
        ld l,a
        ld a,(FLD+5)
        add a,a
        add a,l
        ld l,a
        ld h,0
        ld de,SITE_LOCAL_GFX_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jp z,.ula                       ; a pointer into the ROM: not a figure here
        ex de,hl
        ld a,(FLD+6)
        ld e,a
        ld d,33
        mul d,e
        add hl,de                       ; HL = graphic: the attribute byte, then 16 rows of 2 bytes
        push hl
        inc hl
        ld b,32
        xor a
.z:     or (hl)
        inc hl
        djnz .z
        pop hl
        jr z,.hide                      ; a blank graphic: the figure is gone
        call pat
        jr c,.full
        ld (v_p),a
        ld a,(FLD+1)                    ; x = col * 8 + x step * 2 + 32
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(FLD+3)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,32
        add hl,de
        ld a,(FLD)                      ; y = row * 8 + y step * 2 + 32
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(FLD+2)
        add a,a
        add a,e
        add a,32
        ld e,a
        ld a,(v_idx)
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,e
        nextreg 0x36,a
        ld a,h
        and 1
        nextreg 0x37,a
        ld a,(v_p)
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,(v_p)
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,(v_idx)
        ld e,a
        ld d,0
        ld hl,state
        add hl,de
        ld (hl),1
        ld hl,look                      ; the graphic last drawn for this record: frame * 8 + anim (the dissolve needs it)
        add hl,de
        ld a,(FLD+5)
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(FLD+6)
        or b
        ld (hl),a
        jr .out
.full:  ld hl,v_ovf
        inc (hl)
.hide:  ld a,(v_idx)
        ld e,a
        ld d,0
        ld hl,state
        add hl,de
        ld a,(hl)
        or a
        jr z,.out
        ld (hl),0
        ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
.out:   pop hl
        pop de
        pop bc
        pop af
        ret
.ula:   ld a,(v_idx)
        cp NREC
        jr nc,.go
        ld e,a
        ld d,0
        ld hl,state
        add hl,de
        ld a,(hl)
        cp 1
        jr nz,.mk
        ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
.mk:    ld (hl),2
.go:    pop hl
        pop de
        pop bc
        pop af
orig:   ld ix,FLD                       ; the replaced first instruction, then the game's own plotter
        jp SITE_PLOTTER_ENTRY+4

; the screen footprint of a record last drawn on the screen: the blank graphic drawn by the game's own plotter
erase:  push bc
        ld hl,FLD
        ld de,sv
        ld bc,7
        ldir
        ld a,3
        ld (FLD+4),a
        ld a,7
        ld (FLD+6),a
        call orig
        ld hl,sv
        ld de,FLD
        ld bc,7
        ldir
        pop bc
        ret

; HL = graphic -> A = pattern number (uploaded when new), carry = the cache is full. Keeps HL.
pat:    ld a,l
        xor h
        and NPAT-1
        ld (v_i),a
        ld b,NPAT
.p:     push hl
        ld a,(v_i)
        ld l,a
        ld h,0
        add hl,hl
        ld de,tags
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jr z,.new
        pop hl
        push hl
        or a
        sbc hl,de
        jr z,.hit
        pop hl
        ld a,(v_i)
        inc a
        and NPAT-1
        ld (v_i),a
        djnz .p
        scf
        ret
.hit:   pop hl
        ld a,(v_i)
        or a
        ret
.new:   dec hl
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        ex de,hl
        call build
        ld a,(v_i)
        or a
        ret

; HL = graphic: upload pattern v_i (16 rows x 8 bytes, ink = v_col, paper 0)
build:  push hl
        ld a,(v_col)
        ld (pt+1),a
        swapnib
        ld (pt+2),a
        ld hl,v_col
        or (hl)
        ld (pt+3),a
        xor a
        ld (pt),a
        ld a,(v_i)
        ld c,a
        srl a
        bit 0,c
        jr z,.l
        or 0x80
.l:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop ix
        inc ix
        ld c,0x5B
        ld b,32
.byte:  ld d,(ix+0)
        inc ix
        ld e,4
.pair:  ld a,d
        and 0xC0
        rlca
        rlca
        ld hl,pt
        add a,l
        ld l,a
        ld a,(hl)
        out (c),a
        ld a,d
        add a,a
        add a,a
        ld d,a
        dec e
        jr nz,.pair
        djnz .byte
        ret

; ---- the skull dissolve effect: IX = record, DE = source y:x ----
h_diss: push af
        push bc
        push de
        push hl
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        ld (v_de),de
        push ix
        pop hl
        ld de,NLIST
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,l
        ld (v_idx),a
        cp NREC
        jr nc,.done
        ld e,a
        ld d,0
        ld hl,state
        add hl,de
        ld a,(hl)
        cp 1
        jr nz,.done                     ; the figure is not a shown sprite
        ld (hl),2
        ld a,e
        nextreg 0x34,a
        nextreg 0x38,0
        ld hl,FLD
        ld de,sv
        ld bc,7
        ldir
        ld de,(v_de)
        ld a,d
        and 7
        srl a
        ld (FLD+2),a
        ld a,d
        rrca
        rrca
        rrca
        and 31
        ld (FLD),a
        ld a,e
        and 7
        srl a
        ld (FLD+3),a
        ld a,e
        rrca
        rrca
        rrca
        and 31
        ld (FLD+1),a
        ld a,(ix+5)
        ld (FLD+4),a
        ld a,(v_idx)                    ; the picture on the original's screen is the graphic last drawn, not the record's now
        ld e,a
        ld d,0
        ld hl,look
        add hl,de
        ld a,(hl)
        rrca
        rrca
        rrca
        and 3
        ld (FLD+5),a
        ld a,(hl)
        and 7
        ld (FLD+6),a
        call orig
        ld hl,sv
        ld de,FLD
        ld bc,7
        ldir
.done:  exx
        pop hl
        pop de
        pop bc
        exx
        ex af,af'
        pop af
        ex af,af'
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
re_dis: DB 0,0,0                        ; the replaced LD (nn),HL, filled in from the game's bytes
        jp SITE_LOCAL_DISSOLVE_ENTRY+3

; ---- level loop start: sprites cleared, palette, layer on ----
h_begin:
re_begin: DB 0,0,0                      ; the replaced LD (nn),A
        push af
        push bc
        push de
        push hl
        call clear
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,4
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0
        nextreg 0x4B,0
        nextreg 0x15,0x01
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_LOOP_BEGIN+3

; ---- level loop end: sprites cleared, layer off ----
h_exit: push af
        push bc
        push de
        push hl
        call clear
        nextreg 0x15,0
        pop hl
        pop de
        pop bc
        pop af
re_exit: DB 0,0,0,0                     ; the replaced LD SP,(nn)
        jp SITE_LOCAL_LOOP_EXIT+4

clear:  ld b,NPAT
        xor a
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        ld hl,state
        ld de,state+1
        ld bc,NREC-1
        ld (hl),0
        ldir
        ret

; palette indices (RRRGGGBB): 1 type 0 bright green, 2 type 2 bright red, 3 type 4 bright white
colours: DB 0,0x1C,0xE0,0xFF
tcol:   DB 1,0,2,0,3
look:   DS NREC

code_end:
        ORG SITE_LOCAL_SCRATCH_DATA
v_idx:  DB 0
v_col:  DB 0
v_p:    DB 0
v_i:    DB 0
v_ovf:  DB 0
v_de:   DW 0
sv:     DS 7
        ALIGN 4
pt:     DS 4
tags:   DS NPAT*2
state:  DS NREC
hooks_end:

        SAVEBIN "snare_code.bin",SITE_SCRATCH_AREA,code_end-SITE_SCRATCH_AREA
        SAVEBIN "snare_data.bin",SITE_LOCAL_SCRATCH_DATA,hooks_end-SITE_LOCAL_SCRATCH_DATA

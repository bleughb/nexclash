; Shadow Warriors, "Painted scenery": the six streets on Layer 2 behind the game's figures, and every figure painted, from the picture pack
; beside the patch (nexclash/shadow_warriors_painted.py, games/shadow_warriors.md). The hooks are those of shadow_warriors_hooks.asm, each
; with a look at P_ON first: 1 = the round's pictures are in memory. Without them a round looks as in the build without this line.
;
; The street lies in memory as Layer 2 shows it at 320 x 256: 256 bytes a column, 64 columns a bank, 31 banks. A scroll step is five
; registers and no copy. Of a column's 256 bytes the street has 192; the other 64 hold the round's sprite patterns, two columns a pattern.
; The game's own copy of its view goes on underneath, for the time it takes and for what the game reads there.
;
; The panel is Layer 2, too, with that layer's second palette. Its 80 lines lie where the street's last 16 pages have room: 64 in the first
; eight, 16 in the others. The Copper turns from the one to the other beside line 63, to the street beside line 79 and back beside line 191:
; the hooks write the street's place into the Copper's list, behind the view, and colours only there, too (the Copper's own write to
; NEXTREG 0x43 would take the next one astray). Digits and icons are drawn when the game draws its own.
; A text of the game is a sprite a letter: the view is dark then, the sprites' colours are lent to the letters till the next picture.
        DEFINE PAINTED
PG_READ EQU 16                                  ; not-address: the pack's reader, at slot 7: a bank's lower page (INF1 nxb 8:1024)
PG_PNT  EQU 17                                  ; not-address: this page, at slot 0
PG_TAB  EQU 27                                  ; not-address: PG_PAT, here the round's tables, at slot 1
PG_BUF  EQU 29                                  ; not-address: five pages for what comes from the card; the silhouettes' are among them
PG_ART  EQU 20                                  ; not-address: the small pictures (A_*), at slot 1
PG_UNP  EQU 21                                  ; not-address: the reader's, for a page of the street that shares its place with the panel
PG_ST   EQU 34                                  ; not-address: the street, 62 pages: to page 95, the last of a Next with 1 MB
PG_PAN  EQU 80                                  ; not-address: the panel's first page
PG_PAL  EQU 22                                  ; not-address: the colours of the pictures behind the texts, 448 bytes each, at slot 1
PG_PIC  EQU 96                                  ; not-address: 2 MB: the pictures: the title's 8 pages, then two of the others in 8, one below the other
PG_PIC1 EQU 88                                  ; not-address: 1 MB: one at a time, over the street's last 8 pages, which are read again
; ---- the small pictures (one page, from the pack) ----
A_FONT  EQU 0                                   ; three letterings of 64 cells, 4 bits a dot
A_DIGIT EQU 0x1800                              ; not-address: ten digits, then the four icons: 64 bytes, a column after the other
A_PAL   EQU 0x1B80                              ; not-address: the panel's 80 colours
A_TPAL  EQU 0x1C20                              ; not-address: 16 for each lettering
A_MAP   EQU 0x1C80                              ; not-address: character - 32 -> cell, 0xFF none
; ---- a round's tables (one page, from the pack) ----
T_L2    EQU 0x2000                              ; not-address: 224 colours of the street
T_SPR   EQU 0x2200                              ; not-address: 256 of the sprites; T_SPR2 with the round's last enemy
T_SPR2  EQU 0x2400                              ; not-address: a place in our own pages
T_DIR   EQU 0x2600                              ; not-address: its graphics: end, start, list of entries (0: none)
T_DIR2  EQU 0x2680                              ; not-address: a place in our own pages
; ---- this page ----
p_sp    EQU 0x0080                              ; not-address: v_sp's place, so that the ways out are the same
PSTACK  EQU 0x2000                              ; not-address: a page's size
PSLOT   EQU 0x1AA0                              ; not-address: pattern -> slot, 0xFF none: 1,024; the stack is behind it
PKEYLO  EQU 0x1000                              ; not-address: slot -> pattern
PKEYHI  EQU 0x1080                              ; not-address: 0xFF: none
PMARK   EQU 0x1100                              ; not-address: slot -> the last pass that uses it
PSTAGED EQU 0x1200                              ; not-address: the new patterns: slot, pattern (2)
PLIST   EQU 0x1300                              ; not-address: 128 sprites of 5 bytes
PCELL   EQU 0x1580                              ; not-address: a digit on its way
p_dig   EQU 0x15C0                              ; not-address: the digits on show, by column
PCOL    EQU 0x1600                              ; not-address: the colours of a step of the fade: 448 + 512
PTEXT   EQU 0x19C0                              ; not-address: the letters on show: column, row
PLETT   EQU 100                                 ; so many at most
PNEW    EQU 80                                  ; at most so many new patterns a pass
L2_ON   EQU 0x02                                ; not-address: port 0x123B
PGATE   EQU 26                                  ; the same of a digit or the boxes
POWN    EQU 8                                   ; the hook's own way in and out, in sixteenths of a line: measured against the original, HALT to HALT, in the fullest street

        INCLUDE "shadow_warriors_hooks.asm"

        MODULE pnt
        MMU 0,PG_PNT
        ORG 0x0080                              ; not-address: this page at slot 0
        DW 0                                    ; p_sp
@p_on:  DB 0                                    ; 1: the round's pictures are in memory
@p_dir: DW 0                                    ; T_DIR or T_DIR2
@p_pal: DW 0                                    ; T_SPR or T_SPR2
@p_pals: DB 0                                   ; 1: the palettes do not hold the round's colours: the next picture sets them
@p_pan: DB 0                                    ; 1: the panel is painted
@p_all: DB 0                                    ; 1: every icon is to be drawn
p_box:  DB 0                                    ; the icons lit: energy, lives
@p_text: DB 0                                   ; 1: letters on show
@p_tn:  DB 0                                    ; so many
@p_n:   DB 0                                    ; sprites in the list
@p_new: DB 0                                    ; new patterns
p_was:  DB 0                                    ; sprites on show
@p_show: DB 0                                   ; 1: the street is on show
@p_page: DB 0                                   ; the picture behind the text, + 1; 0: none
@p_full: DB 0                                   ; 1: the title's has the whole screen, or had it last: the panel is off, the Copper stands
@p_shown: DB 4                                  ; bit 2 of NEXTREG 0x43: Layer 2's palette on show while the hooks write
@p_back: DB 0                                   ; 1: the street's window, the panel or the street's last pages are to be put back
@p_big: DB 0                                    ; 1: 2 MB: the pictures stay in memory
@p_pics: DB 0                                   ; a bit for each picture that is there
@p_in:  DB 0                                    ; 1 MB: the picture in the street's last pages, + 1; 0: the street
@p_jsp: DW 0
p_first: DB 0                                   ; a text's first letter
p_at:   DW 0                                    ; a letter's column, row
p_gen:  DB 1                                    ; this pass
p_rr:   DB 0                                    ; the last slot given
@p_lost: DB 0                                   ; blocks for which there was no room, and figures without a picture (for the checks)
p_spd:  DB 0
p_mir:  DB 0                                    ; 8: mirrored
p_att:  DB 0                                    ; the figure's colours
p_wide: DW 0                                    ; mirrored: 8 x its cells less 16
p_x0:   DW 0
p_y0:   DW 0
p_x:    DW 0
p_pat:  DW 0
p_w:    DB 0
p_t:    DW 0, 0, 0, 0, 0, 0
HLIB_PACE_NL EQU 311
HLIB_V_PACE: DS 26
        INCLUDE "lib/hlib_pace.asm"

; ---- a figure: IX = its record, IY = the graphic, HL = the stream at the first row seen, B = that row, C = rows seen
@pk_plot: push hl
        push bc
        HLIB_SPEED_IN_ABC p_spd
        call hlib_pace_open
        pop bc
        push bc
        ld a,(iy+0)
        ld (p_w),a
        ld a,(ix+7)                             ; rows cut off above
        neg
        bit 7,(ix+7)
        jr nz,.cut
        xor a
.cut:   ld c,a
        ld a,b                                  ; its top line: row 0 of the view = 112 of the sprites
        add a,14
        sub c
        call times8
        ld (p_y0),hl
        ld a,(ix+6)                             ; its left dot: table column 10 = 48
        sub 4
        call times8
        ld (p_x0),hl
        ld hl,pt_norm
        ld a,(ix+3)
        and 15
        ld a,0
        jr z,.nm
        ld hl,pt_mirr
        ld a,8
.nm:    ld (p_mir),a
        ld de,p_t
        ld bc,12
        ldir
        ld a,(p_w)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,-16
        add hl,de
        ld (p_wide),hl
        nextreg 0x51,PG_TAB
        push iy
        pop de
        call entry
        call nc,sprites
        nextreg 0x51,0xFF
        pop bc
        pop hl
        call walk
        push iy                                 ; units of 4 T -> sixteenths of a line: x 72 / 256
        pop hl
        srl h
        rr l
        srl h
        rr l
        ld d,h
        ld e,l
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        add hl,de
        ld de,-POWN
        add hl,de
        ld a,(p_spd)
        call hlib_pace_wait
        HLIB_SPEED_OUT_A p_spd
        jp x_plot
pt_norm: TIMES 110, 28, 37, 10, 219, 120
pt_mirr: TIMES 158, 35, 36, 10, 322, 228

times8: ld l,a                                  ; A with its sign x 8 -> HL
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ret

; the entry of the graphic DE -> HL. CF: none
entry:  ld hl,(p_dir)
.g:     ld c,(hl)
        inc hl
        ld b,(hl)                               ; the end of a table
        inc hl
        ld a,b
        or c
        jr z,.no
        ld a,e
        sub c
        ld a,d
        sbc a,b
        jr c,.in
        inc hl
        inc hl
        inc hl
        inc hl
        jr .g
.in:    ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ex de,hl
        or a
        sbc hl,bc
        jr c,.no
        srl h                                   ; 4 bytes a graphic, 2 a place in the list
        rr l
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret nz
.no:    ld hl,p_lost
        inc (hl)
        scf
        ret

; the entry HL: number of blocks, colours by the game's set (address), then dx, dy, pattern (2) each
sprites: ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(ix+3)
        rrca
        rrca
        rrca
        rrca
        and 7
        add de,a
        ld a,(de)
        ld c,a
        ld a,(p_mir)
        or c
        ld (p_att),a
.l:     push bc
        ld a,(hl)                               ; dx
        inc hl
        ld c,(hl)                               ; dy
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (p_pat),de
        push hl
        ld l,a
        ld h,0
        ld a,(p_mir)
        or a
        jr z,.nm
        ex de,hl
        ld hl,(p_wide)
        sbc hl,de
.nm:    ld de,(p_x0)
        add hl,de
        ld (p_x),hl
        ld de,-33                               ; the view is 48 to 263: a sprite at 33 to 263 is seen
        add hl,de
        ld a,h
        or a
        jr nz,.off
        ld a,l
        cp 231
        jr nc,.off
        ld hl,(p_y0)                            ; and 112 to 223: 97 to 223
        ld b,0
        add hl,bc
        ld a,h
        or a
        jr nz,.off
        ld a,l
        ld (.y),a
        sub 97
        cp 127
        jr nc,.off
        ld a,(p_n)
        cp NSPR
        jr nc,.full
        ld de,(p_pat)
        call slot
        jr c,.full
        ld b,a
        ld a,(p_n)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,PLIST
        add hl,de
        inc a
        ld (p_n),a
        ld de,(p_x)
        ld (hl),e
        inc hl
.y:     EQU $ + 1
        ld (hl),0
        inc hl
        ld a,(p_att)
        or d
        ld (hl),a
        inc hl
        ld a,b
        srl a
        ld b,0
        rr b                                    ; bit 7: the half
        srl b
        or 0xC0
        ld (hl),a
        inc hl
        ld a,b
        or 0x80
        ld (hl),a
.off:   pop hl
        pop bc
        dec b
        jp nz,.l
        ret
.full:  ld hl,p_lost
        inc (hl)
        jr .off

; the slot of the pattern DE -> A. CF: no room
slot:   ld hl,PSLOT
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr nz,.have
        ld a,(p_new)
        cp PNEW
        ccf
        ret c
        push hl
        push de
        ld a,(p_gen)
        ld c,a
        ld b,NSPR
        ld d,PMARK >> 8
        ld a,(p_rr)
        ld e,a
.f:     inc e
        res 7,e
        ld a,(de)
        cp c
        jr nz,.got
        djnz .f
        pop de
        pop hl
        scf
        ret
.got:   ld a,e
        ld (p_rr),a
        ld b,a                                  ; B = the slot
        ld h,PKEYLO >> 8                        ; what it held is forgotten
        ld l,a
        ld e,(hl)
        set 7,l
        ld d,(hl)
        inc d
        jr z,.new
        dec d
        push hl
        ld hl,PSLOT
        add hl,de
        ld (hl),0xFF
        pop hl
.new:   pop de
        ld (hl),d
        res 7,l
        ld (hl),e
        pop hl
        ld (hl),b
        ld a,(p_new)
        ld c,a
        inc a
        ld (p_new),a
        ld a,c
        add a,a
        add a,c
        ld l,a
        ld h,PSTAGED >> 8
        ld (hl),b
        inc l
        ld (hl),e
        inc l
        ld (hl),d
        ld a,b
.have:  ld l,a
        ld h,PMARK >> 8
        ld b,a
        ld a,(p_gen)
        ld (hl),a
        ld a,b
        or a
        ret

; the time the original takes for C rows of the stream HL -> IY, in units of 4 T (READ_ROW's, shadow_warriors_hooks.asm)
walk:   ld iy,(p_t)
.row:   ld a,c
        or a
        ret z
        dec c
        push bc
        ld de,(p_t + 2)
        add iy,de
        ld a,(p_w)
        ld b,a
.cell:  ld a,(hl)
        and 7
        jr z,.at
        ld c,a
        ld de,(p_t + 4)
        add iy,de
        ld de,(p_t + 6)
.sk:    add iy,de
        dec b
        dec c
        jr nz,.sk
        ld a,b
        dec a
        cp MAXW
        jr c,.at
        inc hl
        inc hl
        jr .end
.at:    inc hl
        ld a,(hl)
        or a
        jr z,.none
        dec hl
        ld a,(hl)
        and 0xF8
        ld e,a
        inc hl
        ld a,(hl)
        and 0x7F
        ld d,a
        push hl
        ld hl,-SITE_LOCAL_CELL_PICTURES
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld de,SITE_LOCAL_CELL_ATTRS
        add hl,de
        ld a,(hl)
        ld de,(p_t + 8)
        cp 0x40
        jr z,.edge
        ld de,(p_t + 10)
.edge:  add iy,de
        pop hl
        ld a,(hl)
        inc hl
        dec b
        jr z,.end
        rlca
        jr nc,.cell
        ld de,(p_t + 6)
.rest:  add iy,de
        djnz .rest
        jr .end
.none:  inc hl
        djnz .cell
.end:   pop bc
        jr .row

; ---- behind row 5 of the copy: DE, IX and the other set are the copier's
@pk_show: push de
        HLIB_SPEED_IN_ABC p_spd
        ld a,(p_back)
        or a
        call nz,again
        call hlib_debt_open
        ld a,(p_pals)
        or a
        call nz,colour
        ld a,(p_new)
        or a
        jp z,.nop
        ld b,a
        ld de,PSTAGED
.p:     push bc
        ld a,(de)
        inc e
        rrca                                    ; bit 7: the half, bits 0-5 the pattern
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(de)
        inc e
        ld l,a
        ld a,(de)
        inc e
        ld h,a
        push de
        ld a,l
        and 15
        add a,a
        add a,0x20                              ; not-address: its first column, at slot 1
        ld e,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,PG_ST
        nextreg 0x51,a
        ld h,e
        ld l,0xC0
        ld bc,0x005B                            ; not-address: port, B = 0
        DUP 64
        outi
        EDUP
        ld l,0xC0
        DUP 64
        outi
        EDUP
        pop de
        pop bc
        dec b
        jp nz,.p
        nextreg 0x51,0xFF
.nop:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,0x57
        ld a,(p_n)
        or a
        jr z,.hide
        ld d,a
        ld hl,PLIST
.a:     outi
        outi
        outi
        outi
        outi
        dec d
        jr nz,.a
.hide:  call unused
        nextreg 0x1C,2                          ; the view's window: 16-231, 80-191
        nextreg 0x19,16
        nextreg 0x19,231
        nextreg 0x19,80
        nextreg 0x19,191
        xor a
        ld (p_text),a
        nextreg 0x15,1
        ld a,(SITE_LOCAL_VIEW_COLUMN)           ; its first column at 48
        ld e,a
        rrca
        rrca
        rrca
        and 0x1F
        add a,PG_ST / 2
        nextreg 0x61,C_VIEW                     ; the Copper's list: the beam is behind the view
        nextreg 0x62,0xC0
        nextreg 0x60,0x12
        nextreg 0x60,a
        ld a,e
        and 7
        add a,a
        add a,a
        add a,a
        sub 48
        ld e,0
        jr nc,.r
        add a,64                                ; + 320
        inc e
.r:     nextreg 0x60,0x16
        nextreg 0x60,a
        ld a,e
        nextreg 0x60,0x71
        nextreg 0x60,a
        ld a,(SITE_LOCAL_VIEW_LINE)             ; its first row at 112
        add a,a
        add a,a
        add a,a
        sub 112
        nextreg 0x60,0x17
        nextreg 0x60,a
        nextreg 0x61,C_LAST
        nextreg 0x60,223
        ld a,1
        ld (p_show),a
        call next_pass
        ld a,56 + 47                            ; the rows' own calls and the update's five looks at the pad
        call hlib_debt_close
        HLIB_SPEED_OUT_A p_spd
        pop de
        jp x_show
next_pass: xor a
        ld (p_n),a
        ld (p_new),a
        ld hl,p_gen
        inc (hl)
        ret nz
        inc (hl)
        ld hl,PMARK
        ld b,NSPR
.m:     ld (hl),a
        inc l
        djnz .m
        ret

; the sprites behind the list's are off
unused: ld a,(p_n)
        ld d,a
        ld a,(p_was)
        sub d
        jr z,.done
        jr c,.done
        ld d,a
        ld bc,0x0057                            ; not-address: port, behind the last one written
        xor a
.h:     out (c),a                               ; attribute 3 = 0: off, four bytes
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,.h
.done:  ld a,(p_n)
        ld (p_was),a
        ret

; ---- a round's load begins: no street, and no pictures till the pack's reader has them. A text stays
@pk_load: ld a,(p_text)
        or a
        ld a,(p_page)
        jr nz,.s
        xor a
.s:     or a
        call z,hide                             ; a text's picture stays, too
        ld a,(p_text)
        or a
        jr nz,.t
        nextreg 0x15,0
.t:     xor a
        ld (p_on),a
        ld (p_n),a
        ld (p_new),a
        jp x_pload
hide:   xor a
        ld (p_show),a
        ld a,(p_pan)
        or a
        ret z
        ld a,(p_full)
        or a
        jr nz,.full
        nextreg 0x61,C_LAST
        nextreg 0x62,0xC0
        nextreg 0x60,0                          ; its last line before its first
        ret
.full:  ; the title stays there, black: the game's own panel lies below it
black:  call away                               ; every colour of the first palette
        ld a,(p_shown)
        or 0x10
        nextreg 0x43,a
        nextreg 0x40,0
        ld b,224
.z:     nextreg 0x44,0
        nextreg 0x44,0
        djnz .z
        ret

; ---- a step of the view's fade: every colour x E / 7. The last one (0): the street and the sprites off
@pk_fade: ld a,(p_show)
        ld hl,p_text
        or (hl)
        jp z,x_fade
        HLIB_SPEED_IN_ABC p_spd
        ld a,e
        or a
        jr nz,.s
        nextreg 0x15,0
        call hide
        ld a,1
        ld (p_pals),a
        ld a,(p_text)
        or a
        call z,next_pass
        xor a
        ld (p_text),a
        ld (p_page),a
        jr .out
.s:     call paint
.out:   HLIB_SPEED_OUT_A p_spd
        jp x_fade

; waits till the beam is behind the view, or far enough before it: the Copper writes to NEXTREG 0x43 beside lines 79 and 191. The title's
; picture begins at line 0: behind it only. DE, HL kept
away:   ld a,(p_full)
        or a
        ld a,60
        jr z,behind.s
behind: xor a                                   ; behind the view, not before it
.s:     ld (.lim + 1),a
        push de
        ld de,0
.w:     dec de
        ld a,d
        or e
        jr z,.go                                ; a machine without a line counter
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        jr c,.go
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
.lim:   cp 60
        jr c,.go
        cp 193
        jr c,.w
.go:    pop de
        ret
; the round's own colours
colour: xor a
        ld (p_pals),a
        nextreg 0x51,PG_TAB
        ld hl,T_L2
        ld de,(p_pal)
        call both
        nextreg 0x51,0xFF
        ret
; 224 colours of the street from HL, 256 of the sprites from DE
both:   push de
        call l2cols
        pop hl
        nextreg 0x43,0x24
        nextreg 0x40,0
        ld a,2 * 256 / 16
        jr blast
; 224 colours from HL into Layer 2's first palette; on show in the panel: its second. HL behind them
l2cols: call away
.now:   ld a,(p_shown)
        or 0x10
        nextreg 0x43,a
        nextreg 0x40,0
        ld a,2 * 224 / 16
; A x 16 bytes from HL to NEXTREG 0x44
blast:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld d,a
        ld a,0x44
        out (c),a
        ld b,0x26                               ; OUTI counts B down first
.b:     DUP 16
        outi
        inc b
        EDUP
        dec d
        jp nz,.b
        ret

; ---- a character E of the game's (D: its address, the high byte), or 0: the lives and the energy may have changed
@pk_gate: HLIB_SPEED_IN_ABC p_spd
        ld a,e
        or a
        jr z,.boxes
        ld a,(SITE_LOCAL_CHAR_COLUMN + 1)
        cp 10
        jr nc,.letter
        push de
        call hlib_debt_open
        pop de
        ld a,e
        sub '0'
        cp 10
        jr nc,.end
        ld a,(SITE_LOCAL_CHAR_COLUMN)
        and 31
        ld c,a
        ld h,p_dig >> 8
        add a,p_dig & 255
        ld l,a
        ld a,e
        cp (hl)
        jr z,.end                               ; there already
        ld (hl),a
        sub '0'
        ld d,a
        ld a,(SITE_LOCAL_CHAR_COLUMN + 1)
        ld b,a
        call cell
.end:   ld a,PGATE
        call hlib_debt_close
        jr .out
.boxes: call hlib_debt_open
        call icons
        jr .end
.letter: push de
        ld a,e
        ld (p_first),a
        ld a,(p_text)
        or a
        call z,texts
        pop de
        ld hl,(SITE_LOCAL_CHAR_COLUMN)          ; L = column, H = row
        ld (p_at),hl
        call letter
.out:   HLIB_SPEED_OUT_A p_spd
        jp x_gate

; the small picture D (0-9 digits, 10-13 icons) into the panel's cell B (row, 0-7), C (column)
cell:   push bc
        ld e,64
        mul d,e
        ld hl,A_DIGIT + 0x2000                  ; not-address: the first byte of slot 1
        add hl,de
        nextreg 0x51,PG_ART
        ld de,PCELL
        ld bc,64
        ldir
        pop bc
        ld a,c
        srl a
        srl a
        add a,PG_PAN
        nextreg 0x51,a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        add a,0x20                              ; not-address: the first byte of slot 1
        ld d,a
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,192
        ld e,a
        ld hl,PCELL
        ld a,8
.c:     push de
        DUP 8
        ldi
        EDUP
        pop de
        inc d
        dec a
        jr nz,.c
        nextreg 0x51,0xFF
        ret

; energy (row 5) and lives (row 7) as the game's own cells show them: a cell with an ink is lit
icons:  ld hl,SITE_LOCAL_BOXES_ENERGY
        ld b,4
        ld c,0
.e:     call .bit
        djnz .e
        ld hl,SITE_LOCAL_BOXES_LIFE
        ld b,4
.l:     call .bit
        djnz .l
        ld a,(p_all)
        or a
        ld a,c
        ld hl,p_box
        jr nz,.go
        cp (hl)
        ret z
.go:    xor (hl)                                ; E = those that change
        ld e,a
        ld (hl),c
        ld a,(p_all)
        or a
        jr z,.some
        ld e,0xFF
        xor a
        ld (p_all),a
.some:  ld b,8
.i:     ld a,8                                  ; the bits come out from the left: energy's first cell first
        sub b
        rl e
        jr nc,.not
        push bc
        push de
        ld d,10
        bit 2,a
        ld b,5
        jr z,.en
        ld d,12
        ld b,7
.en:    rl c
        jr c,.lit
        inc d
.lit:   and 3
        add a,2
        ld c,a
        call cell
        pop de
        pop bc
.not:   rl c
        djnz .i
        ret
.bit:   ld a,(hl)
        inc hl
        and 7
        add a,0xFF                              ; carry: an ink
        rl c
        ret

; ---- the first letter of a text: the view is dark and stays so. The letters' colours, the whole screen as window, no pattern in a slot
texts:  ld a,1
        ld (p_text),a
        ld (p_pals),a
        xor a
        ld (p_n),a
        ld (p_tn),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        call unused
        ld hl,PSLOT
        ld de,PSLOT + 1
        ld bc,1023
        ld (hl),0xFF
        ldir
        ld hl,PKEYHI
        ld de,PKEYHI + 1
        ld bc,NSPR - 1
        ld (hl),0xFF
        ldir
        call backdrop
        call away
        nextreg 0x51,PG_ART
        ld a,(p_shown)
        or 0x20
        nextreg 0x43,a
        nextreg 0x40,0
        ld hl,A_TPAL + 0x2000                   ; not-address: the first byte of slot 1
        ld a,2 * 48 / 16
        call blast
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,1
        ld a,1
        ld (p_all),a
        call icons
        ld a,(p_page)                           ; no panel with the title: the best score, if there is one, at the picture's upper right
        dec a
        ret nz
        ld a,(p_dig + HICOL)
        or a
        ret z
        ld hl,HIAT
        ld e,'H'
        call .put
        ld hl,HIAT + 1
        ld e,'I'
        call .put
        ld hl,HICOL
.d:     ld a,l
        add a,p_dig & 255
        ld e,a
        ld d,p_dig >> 8
        ld a,(de)
        or a
        ret z
        ld e,a
        push hl
        ld bc,0x0100 + HIAT - HICOL             ; not-address: a row lower
        add hl,bc
        call .put
        pop hl
        inc l
        ld a,l
        cp HICOL + 5
        jr c,.d
        ret
.put:   ld (p_at),hl
        ld b,1                                  ; ice blue
        jr glyph
HICOL   EQU 24                                  ; the panel's column of its first digit
HIAT    EQU 27                                  ; the title's

; the character E at the game's place, D: the high byte of its address
letter: ld a,(p_page)                           ; the title's picture has the name in it
        dec a
        jr nz,.all
        ld a,(p_at + 1)
        cp 12                                   ; not-address: the name's row
        ret z
.all:   ld a,(SITE_LOCAL_CHAR_COLOUR)           ; the lettering: 0 gold, 1 ice blue, 2 crimson
        and 7
        ld c,a
        ld a,d
        cp SITE_LOCAL_TITLE_TEXTS >> 8
        ld hl,.own
        jr nz,.t
        ld hl,.title
.t:     ld b,0
        add hl,bc
        ld b,(hl)
        jr glyph
.own:   DB 0, 0, 2, 0, 0, 1, 1, 2               ; by the ink: red CONTINUE and ROUND CLEAR, white GAME OVER, green, cyan, yellow
.title: DB 0, 0, 0, 0, 0, 1, 1, 1               ; the title and the ending: red the game's name, white the line at the bottom
; the character E in the lettering B at P_AT
glyph:  nextreg 0x51,PG_ART
        ld d,0
        ld hl,A_MAP + 0x2000 - 32               ; not-address: the first byte of slot 1
        add hl,de
        ld a,(hl)
        cp 64
        jp nc,.none                             ; a space
        ld l,a
        ld a,b
        rrca
        rrca
        or l                                    ; 64 cells a lettering: 0 or 64 or 128
        ld d,a
        ld e,32
        mul d,e
        ld hl,0x2000 + A_FONT                   ; not-address: the first byte of slot 1
        add hl,de
        push hl                                 ; its picture
        push bc                                 ; B = the lettering
        ld de,(p_at)                            ; E = column, D = row
        ld hl,PTEXT
        ld a,(p_tn)
        ld c,a
        ld b,a
        or a
        jr z,.new
.f:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        ld a,c                                  ; a letter there already: its sprite
        sub b
        jr .at
.n:     inc hl
        djnz .f
.new:   ld a,c
        cp PLETT
        jr nc,.full
        ld (hl),e
        inc hl
        ld (hl),d
        inc a
        ld (p_tn),a
        ld (p_was),a
        ld a,c
.at:    pop bc
        pop hl
        push de
        push bc
        ld e,a                                  ; E = the sprite and its half pattern
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,8
        ld bc,0x005B                            ; not-address: port, B = 0
        ld d,b
.r:     outi
        outi
        outi
        outi
        out (c),d
        out (c),d
        out (c),d
        out (c),d
        dec a
        jr nz,.r
        ld a,64
.z:     out (c),d
        dec a
        jr nz,.z
        ld a,e
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        ld a,e
        pop de                                  ; D = the lettering
        pop hl                                  ; L = column, H = row
        push af
        ld a,l
        add a,4
        cp 32
        ld l,0
        jr c,.x
        inc l
.x:     add a,a
        add a,a
        add a,a
        out (c),a
        ld a,h
        add a,4
        add a,a
        add a,a
        add a,a
        out (c),a
        ld a,d
        swapnib
        or l
        out (c),a
        pop af
        srl a
        ld e,0
        rr e
        srl e
        or 0xC0
        out (c),a
        ld a,e
        or 0x80
        out (c),a
.none:  nextreg 0x51,0xFF
        ret
.full:  pop bc
        pop hl
        jr .none

; ---- the pictures behind the texts ----
; the text's first letter says which one: its row, the character, the picture + 1 (THE DEMON is printed before its PREPARE TO MEET)
firsts: DB 12, 'S', 1, 14, 'M', 1, 15, 'G', 2, 12, 'P', 3, 13, 'T', 4, 15, 'R', 5, 23, 'C', 6, 16, 'G', 7, 12, 'Y', 8, 0       ; not-address: two numbers, not a place
c_pic:  DB 0x12, 0, 0x16, 288 - 256, 0x71, 1, 0x17, 0, 0x1C, 1, 0x18, 16, 0x18, 143, 0x18, 112, 0x18, 223            ; not-address: two numbers, not a place
backdrop: ld de,(p_first)
        ld a,(SITE_LOCAL_CHAR_COLUMN + 1)
        ld d,a
        ld hl,firsts
.f:     ld a,(hl)
        inc hl
        or a
        jr z,.is                                ; no picture
        cp d
        ld a,(hl)
        inc hl
        jr nz,.n
        cp e
        jr z,.got
.n:     inc hl
        jr .f
.got:   ld a,(hl)
.is:    ld (p_page),a
        or a
        jr z,.no
        ld b,a
        ld a,(p_pics)
.b:     rrca
        djnz .b
        jr nc,.no
        ld a,(p_big)
        or a
        jr nz,.here
        ld a,(p_page)
        ld hl,p_in
        cp (hl)
        jr z,.here
        ld e,a
        ld d,1
        call x_job                              ; from the card
        ld a,(p_page)
        ld hl,p_in
        cp (hl)
        jr z,.here
.no:    xor a
        ld (p_page),a
        jp panel_on
.here:  ld a,1
        ld (p_back),a
        nextreg 0x51,PG_PAL
        call palat
        ld a,(p_page)
        dec a
        jr z,big_one
        push hl
        call panel_on
        pop hl
        call l2cols
        ld de,(PG_PIC1 / 2) << 8 | (256 - 112)  ; not-address: D = the 16K bank, E = Layer 2's lines from 112 on: the picture's first
        ld a,(p_big)
        or a
        jr z,.set
        ld a,(p_page)
        sub 2
        srl a
        jr nc,.up
        ld e,0                                  ; the lower one of two
.up:    add a,a
        add a,a
        add a,PG_PIC / 2 + 4
        ld d,a
.set:   ld bc,16 << 8 | 143                     ; not-address: the window's first and last column, halves
; the view onto the bank D from its line E on, columns B to C
look:   ld a,d
        ld (c_pic + 1),a
        ld a,e
        ld (c_pic + 7),a
        ld a,b
        ld (c_pic + 11),a
        ld a,c
        ld (c_pic + 13),a
        nextreg 0x61,C_VIEW
        nextreg 0x62,0xC0
        ld hl,c_pic
        ld b,18
.c:     ld a,(hl)
        inc hl
        nextreg 0x60,a
        djnz .c
        ret
big_one: ld a,1                                  ; the title's: the whole screen
        ld (p_full),a
        call away
        nextreg 0x62,0                          ; the Copper stands
        xor a
        ld (p_shown),a
        call l2cols.now
        nextreg 0x43,0x10
        ld a,(p_big)
        or a
        ld a,PG_PIC1 / 2
        jr z,.t
        ld a,PG_PIC / 2
.t:     nextreg 0x12,a
        nextreg 0x16,288 - 256
        nextreg 0x71,1
        nextreg 0x17,256 - 32
        nextreg 0x1C,1
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,223
        ret
; the colours of the picture P_PAGE -> HL, at slot 1
palat:  ld a,(p_page)
        dec a
        ld d,a
        ld e,56
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x2000                            ; not-address: the first byte of slot 1
        add hl,de
        ret
; behind the title: the panel and the Copper again, the view dark
panel_on: ld a,(p_full)
        or a
        ret z
        call away
        xor a
        ld (p_full),a
        ld a,4
        ld (p_shown),a
        nextreg 0x43,0x14
        nextreg 0x12,PG_PAN / 2
        nextreg 0x17,160
        nextreg 0x1C,1
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,111
        jp hide
; before the first picture of the street
again:  xor a
        ld (p_back),a
        ld (p_page),a
        call panel_on
        call away
        nextreg 0x61,C_VIEW + 10
        nextreg 0x62,0xC0
        nextreg 0x60,0x18
        nextreg 0x60,24
        nextreg 0x60,0x18
        nextreg 0x60,131
        ld a,(p_in)
        or a
        ret z
        call black                              ; the game has its first rows on its own screen by now: something black over them meanwhile
        ld de,(PG_PIC1 / 2) << 8 | (256 - 112)  ; not-address: two numbers, not a place
        ld bc,24 << 8 | 131                     ; not-address: two numbers, not a place
        call look
        ld d,2
        call x_job                              ; the street's last pages
        call behind
        jp hide

; the round's colours x E / 7 into the palettes
paint:  ld a,e
        add a,a
        add a,a
        add a,a
        add a,shade & 255
        ld l,a
        ld h,shade >> 8                         ; HL = the eight steps of this shade
        ld de,p_shade
        ld bc,8
        ldir
        push iy
        ld a,(p_text)
        or a
        jr nz,.text
        nextreg 0x51,PG_TAB
        ld iy,PCOL
        ld hl,T_L2
        ld b,224
        call .c
        ld hl,(p_pal)
        ld b,0
        call .c
        nextreg 0x51,0xFF
        pop iy
        ld hl,PCOL
        ld de,PCOL + 2 * 224
        jp both
.text:  nextreg 0x51,PG_ART
        ld iy,PCOL
        ld hl,A_TPAL + 0x2000                   ; not-address: the first byte of slot 1
        ld b,48
        call .c
        ld a,(p_page)
        or a
        jr z,.dark
        nextreg 0x51,PG_PAL
        call palat
        ld b,224
        call .c
.dark:  nextreg 0x51,0xFF
        pop iy
        call away
        ld a,(p_shown)
        or 0x20
        nextreg 0x43,a
        nextreg 0x40,0
        ld hl,PCOL
        ld a,2 * 48 / 16
        call blast
        ld a,(p_page)
        or a
        ret z
        jp l2cols.now                           ; HL = the picture's
.c:     ld a,(hl)                               ; RRRGGGBB, B
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld l,a
        ld h,p_shade >> 8
        rr c                                    ; blue: its low bit into the carry
        rla
        and 7
        add a,p_shade & 255
        ld c,l
        ld l,a
        ld e,(hl)                               ; E = blue
        ld a,c
        rrca
        rrca
        and 7
        add a,p_shade & 255
        ld l,a
        ld d,(hl)                               ; D = green
        ld a,c
        rlca
        rlca
        rlca
        and 7
        add a,p_shade & 255
        ld l,a
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        or d
        add a,a
        add a,a
        srl e
        rl d                                    ; blue's low bit
        or e
        ld (iy+0),a
        ld a,d
        and 1
        ld (iy+1),a
        inc iy
        inc iy
        pop hl
        djnz .c
        ret
        ALIGN 128
shade:
.e = 0
        DUP 8
.v = 0
        DUP 8
        DB (.v * .e + 3) / 7
.v = .v + 1
        EDUP
.e = .e + 1
        EDUP
p_shade: DS 8
@pnt_end:
        ASSERT pnt_end <= PKEYLO
        ASSERT PTEXT + 2 * PLETT <= PSLOT
        DISPLAY "painted page ends at ",/H,pnt_end
        ENDMODULE

        INCLUDE "shadow_warriors_pack.asm"

        MMU 0,PG_HOOK
        SAVEBIN "shadow_warriors_code.bin",0x0080,code_end - 0x0080
        MMU 0,PG_SHP
        SAVEBIN "shadow_warriors_shapes.bin",0x0080,shp_end - 0x0080
        MMU 0,PG_PNT
        SAVEBIN "shadow_warriors_paint.bin",0x0080,pnt_end - 0x0080
        SAVEBIN "shadow_warriors_rom.bin",ROM_ORG,rom_end - ROM_ORG
        MMU 7,PG_READ
        SAVEBIN "shadow_warriors_pack.bin",0xE000,pack_end - 0xE000      ; not-address: the reader's page at slot 7
        SAVEBIN "shadow_warriors_way.bin",PACKRUN,3

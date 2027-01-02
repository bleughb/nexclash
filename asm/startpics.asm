; The start-up picture maker (nexclash/startpics.py; docs/ENGINE_CONTRACT.md, "Pictures made at start-up").
; The loader stub calls it ONCE, before the engine's own setup and before the game starts, interrupts off. It reads a recipe
; and makes the build's picture banks from the game's own banks in memory: a .nex or a patch carries the recipe, no picture.
; Nothing here runs during play. No game address stands here: every place comes from the recipe.
;
; One 8K page in slot 1 holds this code; the recipe is read through slot 0 (this page's own rest, or a page of its own).
; Slots 2-3: the bank read or written. Slots 4-5: the canvas, a byte a dot, 128 to a line; row 0 and column 0 are a rim.
; An op is one byte and its fixed bytes (tables: `op_table`); lists follow some. Each has its twin in startpics.py.
; Four programs come from this source: the small one (ops 0-16), with MORE defined (asm/startpics_more.asm) the one that also has
; ops 17-25, a mask for the bytes read and recipes of several pages, with PAIRS as well (asm/startpics_pairs.asm) op 26, and with RUN too
; (asm/startpics_run.asm) op 27. A recipe goes with the smallest that has its ops, so a new op changes no other game's build.

        DEVICE ZXSPECTRUMNEXT
CODE_ORG EQU 0x2000                             ; not-address: slot 1
CANVAS  EQU 0x8000                              ; not-address: slots 4-5
WINDOW  EQU 0x4000                              ; not-address: slots 2-3
LINE    EQU 128                                 ; not-address: dots of a canvas line
        IFDEF RUN
OPS     EQU 27
        ELSE
        IFDEF PAIRS
OPS     EQU 26
        ELSE
        IFDEF MORE
OPS     EQU 25
        ELSE
OPS     EQU 16
        ENDIF
        ENDIF
        ENDIF

        MACRO NEXTOP
        jp main
        ENDM

        ORG CODE_ORG
start:  jp go
magic:  db "NXPICS1",0
v_recipe: dw 0                                  ; the recipe's place in slot 0
v_rpage: db 0                                   ; its page
v_canvas: db 0,0                                ; the canvas's pages (the second may be the first again: a small canvas)
v_end:  dw code_end                             ; where the recipe may start
        IFDEF RUN
v_work: db 0,0                                  ; op 27's work pages: the first, how many (for the tools)
        ENDIF

go:     ld (oldsp),sp
        ld sp,stack_top
        ld bc,0x243B                            ; not-address: the NextReg ports
        ld hl,saved
        ld de,0x0750                            ; not-address: NextRegs 0x50 on, and 0x07
.sv:    out (c),e
        inc b
        in a,(c)
        dec b
        ld (hl),a
        inc hl
        inc e
        ld a,e
        cp 0x56                                 ; not-address: a NextReg
        jr nz,.sv
        out (c),d
        inc b
        in a,(c)
        and 3
        ld (hl),a
        nextreg 0x07,3                          ; 28 MHz
        ld a,(v_rpage)
        nextreg 0x50,a
        ld a,(v_canvas)
        nextreg 0x54,a
        ld a,(v_canvas+1)
        nextreg 0x55,a
        ld hl,(v_recipe)
        ld (rp),hl

main:   ld hl,(rp)                              ; the next op: its fixed bytes to `par`, its list behind (rp)
        ld a,(hl)
        inc hl
        ld e,a
        add a,a
        add a,e                                 ; three bytes an entry
        ld e,a
        ld d,0
        ld ix,op_table
        add ix,de
        ld c,(ix+0)
        ld b,0
        ld a,c
        or a
        jr z,.none
        ld de,par
        ldir
.none:  ld (rp),hl
        ld l,(ix+1)
        ld h,(ix+2)
        jp (hl)

op_table:
        db 0 : dw o_end                         ; 0
        db 2 : dw o_size                        ; 1 width, height
        db 21 : dw o_read                       ; 2 see `par`
        db 3 : dw o_map                         ; 3 mode, constant, pairs; list
        db 3 : dw o_near                        ; 4 touch, forbid, set
        db 3 : dw o_flood                       ; 5 and, equal, set
        db 7 : dw o_places                      ; 6 and, equal, mark, most (2), set, set for the larger ones
        db 4 : dw o_limit                       ; 7 bits, most (2), keep
        db 12 : dw o_cells                      ; 8 see below; list
        db 3 : dw o_dest                        ; 9 page, offset
        db 2 : dw o_cut                         ; 10 mode, count; list
        db 11 : dw o_copy                       ; 11 pages (2), place, pages to (2), place, bytes, turn
        db 2 : dw o_put                         ; 12 mode, count; list
        db 2 : dw o_call                        ; 13 place of a shared piece
        db 13 : dw o_pack                       ; 14 see below
        db 5 : dw o_keep                        ; 15 canvas place (2), dots, lines, bits that stay
        db 4 : dw o_fill                        ; 16 and, equal, set, count; list
        IFDEF MORE
        db 1 : dw o_more                        ; 17 count; list
        db 1 : dw o_next                        ; 18 page
        db 7 : dw o_turn                        ; 19 mode, pairs, page, offset, bytes; list
        db 3 : dw o_spots                       ; 20 mode, count, page; list
        db 6 : dw o_beside                      ; 21 touch, which neighbours, least, forbid, set, turned bits
        db 5 : dw o_box                         ; 22 canvas place (2), dots, lines, bits
        db 6 : dw o_rect                        ; 23 mode, dots, lines, step a line (2), count; list
        db 6 : dw o_span                        ; 24 touch, forbid, how far, down, set, only
        db 0 : dw o_flip                        ; 25 the canvas mirrored, left for right
        ENDIF
        IFDEF PAIRS
        db 10 : dw o_pairs                      ; 26 bytes a line, lines, pages (2), place, four values
        ENDIF
        IFDEF RUN
        db 22 : dw o_run                        ; 27 see below; list
        ENDIF
op_table_end:
        ASSERT op_table_end - op_table == 3 * (OPS + 1)

; ---- 0: the end, or the end of a shared piece
o_end:  ld hl,(back)
        ld a,h
        or l
        jr z,.done
        ld (rp),hl
        ld hl,0
        ld (back),hl
        NEXTOP
.done:  ld hl,saved
        ld a,(hl)
        nextreg 0x50,a
        inc hl
        inc hl                                  ; slot 1 is this page: the caller gives it back
        ld a,(hl)
        nextreg 0x52,a
        inc hl
        ld a,(hl)
        nextreg 0x53,a
        inc hl
        ld a,(hl)
        nextreg 0x54,a
        inc hl
        ld a,(hl)
        nextreg 0x55,a
        inc hl
        ld a,(hl)
        nextreg 0x07,a
        ld sp,(oldsp)
        ret

; ---- 13: a shared piece of the recipe, one level deep
o_call: ld hl,(rp)
        ld (back),hl
        ld hl,(par)
        ld (rp),hl
        NEXTOP

; ---- 1: a canvas of width x height dots, empty, and 16 dots behind it
o_size: ld a,(par)
        ld (wide),a
        add a,17 + 15                           ; the rim and what a cut reaches, in steps of 16
        jr c,.full
        cp LINE
        jr c,.w
.full:  ld a,LINE
.w:     and 0xF0
        ld l,a
        rrca
        rrca
        rrca
        rrca
        ld c,a                                  ; sixteens a line
        ld a,(par+1)
        ld (high_),a
        add a,17
        ld b,a                                  ; lines, the rim's first
        ld h,high CANVAS                        ; behind the first line's last dot
        ld (.sp+1),sp
        ld de,0
.l:     ld sp,hl
        ld a,c
.n:     DUP 8
        push de
        EDUP
        dec a
        jr nz,.n
        ld a,l                                  ; not-address: the next line
        add a,LINE
        ld l,a
        jr nc,.in
        inc h
        ld a,h
        cp high (CANVAS + 0x4000)
        jr nc,.sp
.in:    djnz .l
.sp:    ld sp,0
        NEXTOP

; ---- 2: dots of the game's bytes to the canvas
; par: bits to set, canvas place (2), step a dot (2), 8 steps (2), step a line (2), bytes a line, lines, step a byte (2),
;      step a line (2), pages (2), place in the window (2), turned bits (0xFF: the empty dots)
r_set   EQU 0
r_at    EQU 1
r_dot   EQU 3
r_dot8  EQU 5
r_line  EQU 7
r_wide  EQU 9
r_high  EQU 10
r_byte  EQU 11
r_next  EQU 13
r_page  EQU 15
r_from  EQU 17
r_flip  EQU 19
r_free  EQU 20
o_read:
        IFDEF MORE
        ld hl,par                               ; op 17 reads on with these
        ld de,rpar
        ld bc,21
        ldir
        call readit
        NEXTOP
readit: ld a,(par+r_free)                       ; the bits of a byte that are not the picture's
        cpl
        ld (.a+1),a
        ENDIF
        ld a,(par+r_page)
        nextreg 0x52,a
        ld a,(par+r_page+1)
        nextreg 0x53,a
        ld a,(par+r_set)
        ld (.v+1),a
        ld a,(par+r_flip)
        ld (.x+1),a
        exx
        ld bc,(par+r_byte)
        ld hl,(par+r_from)
        exx
        ld hl,(par+r_at)
        ld de,(par+r_dot)
        ld a,(par+r_high)
        ld ixh,a
.line:  push hl
        ld a,(par+r_wide)
        ld ixl,a
.byte:  exx
        ld a,(hl)
        add hl,bc
        exx
.x:     xor 0
        IFDEF MORE
.a:     and 0xFF
        ENDIF
        jr nz,.some
        ld bc,(par+r_dot8)
        add hl,bc
        jr .nb
.some:  ld c,a
        ld b,8
.bit:   sla c
        jr nc,.no
        ld a,(hl)
.v:     or 0
        ld (hl),a
.no:    add hl,de
        djnz .bit
.nb:    dec ixl
        jr nz,.byte
        pop hl
        ld bc,(par+r_line)
        add hl,bc
        exx
        ld hl,(par+r_from)
        ld de,(par+r_next)
        add hl,de
        ld (par+r_from),hl
        exx
        dec ixh
        jr nz,.line
        IFDEF MORE
        ret
        ELSE
        NEXTOP
        ENDIF

; ---- 3: every dot through a table. mode 0: the others stay, 1: the others become the constant. list: from, to
o_map:  ld hl,lut
        ld a,(par)
        or a
        ld a,(par+1)
        jr nz,.same
.id:    ld (hl),l
        inc l
        jr nz,.id
        jr .pairs
.same:  ld (hl),a
        inc l
        jr nz,.same
.pairs: ld a,(par+2)
        or a
        jr z,.go
        ld b,a
        ld de,(rp)
.p:     ld a,(de)
        inc de
        ld l,a
        ld a,(de)
        inc de
        ld (hl),a
        djnz .p
        ld (rp),de
.go:    ld d,high lut
        call rect
.l:     push bc
        push hl
        ld b,c
.d:     ld e,(hl)
        ld a,(de)
        ld (hl),a
        inc l
        djnz .d
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        NEXTOP

; HL = the first dot, B lines, C dots a line
rect:   ld hl,(wide)
        ld c,l
        ld b,h
        ld hl,CANVAS + LINE + 1
        ret

; ---- 4: a dot without `forbid` that has a `touch` dot up, down, left or right gets `set`
o_near: ld a,(par)
        ld (.t+1),a
        ld a,(par+1)
        ld (.f+1),a
        ld a,(par+2)
        ld (.s+1),a
        call rect
.l:     push bc
        push hl
        ld a,c
        ld d,h
        ld e,l
        ld bc,LINE
        add hl,bc
        ex de,hl                                ; HL the dot, DE the one below
        push hl
        or a
        sbc hl,bc
        ld b,h
        ld c,l                                  ; BC the one above
        pop hl
        ld ixl,a
.d:     ld a,(hl)
.f:     and 0
        jr nz,.no
        ld a,(bc)
        dec l
        or (hl)
        inc l
        inc l
        or (hl)
        dec l
        ex de,hl
        or (hl)
        ex de,hl
.t:     and 0
        jr z,.no
        ld a,(hl)
.s:     or 0
        ld (hl),a
.no:    inc l
        inc c
        inc e
        dec ixl
        jr nz,.d
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        NEXTOP

; ---- 5: the dots with (dot AND a) = b that hang together with the edge get `set`
o_flood:
        ld hl,(par)
        ld a,(par+2)
        call rules
        ld a,0xFF
        call rim
        call rect
        ld a,c
        dec a
        ld (reach),a                            ; from the left edge to the right one
.l:     push bc
        push hl
        call try                                ; the left dot of each line
        pop hl
        push hl
        ld a,(reach)
        add a,l
        ld l,a
        call try                                ; the right one
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        ld hl,CANVAS + LINE + 1                 ; the first line, then the last
        call edge
        ld a,(high_)
        call line_a
        call edge
        xor a
        call rim
        NEXTOP

edge:   ld a,(wide)
        ld b,a
.d:     push bc
        push hl
        call try
        pop hl
        pop bc
        inc l
        djnz .d
        ret

; HL = the first dot of line A (1 the first)
line_a: ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,high CANVAS
        ld h,a
        inc l
        ret

; the rim round the canvas: A
rim:    ld e,a
        call rect
        inc b
        inc b
        ld a,c
        inc a
        ld ixl,a                                ; from the left rim to the right one
        ld hl,CANVAS
.l:     ld (hl),e
        ld a,l
        push hl
        add a,ixl
        ld l,a
        ld (hl),e
        pop hl
        push bc
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        ld hl,CANVAS
        call .row
        ld a,(high_)
        inc a
        call line_a
        dec l
.row:   ld b,ixl
.r:     ld (hl),e
        inc l
        djnz .r
        ret

; a fill's rule: L = and, H = equal, A = set
rules:  ld (fill.s+1),a
        ld (rule),hl
        ld a,l
        ld (try.a+1),a
        ld a,h
        ld (try.c+1),a
        ret

; HL: fill from here if the rule fits
try:    ld a,(hl)
.a:     and 0
.c:     cp 0
        ret nz
; the 4-connected place round HL gets the set bits; its dots counted in `count`. IX the line above (+128), IY the line below
fill:   ld de,0
        ld (count),de
        push de                                 ; the end of the open runs
        ld de,(rule)
        ld a,d
        ld d,e
        ld e,a                                  ; D and, E equal
        jr .left
.next:  ld a,l                                  ; the run's dots
        ld hl,(count)
.from:  sub 0
        add hl,a
        ld (count),hl
.open:  pop hl
        ld a,h
        or a
        ret z
.left:  ld a,(hl)
        and d
        cp e
        jr nz,.first
        dec l
        jr .left
.first: inc l
        ld a,(hl)
        and d
        cp e
        jr nz,.open                             ; filled since it was noted
        ld a,l
        ld (.from+1),a
        ld ixl,a
        add a,LINE
        ld iyl,a
        ld a,h
        ld ixh,a
        adc a,0
        ld iyh,a
        ld bc,0                                 ; no run open above (B), below (C)
.right: ld a,(hl)
        and d
        cp e
        jr nz,.next
        ld a,(hl)
.s:     or 0
        ld (hl),a
        ld a,(ix-128)
        and d
        cp e
        jr nz,.nou
        ld a,b
        or a
        jr nz,.down
        inc b
        push hl
        ld a,l
        sub LINE
        ld l,a
        jr nc,.up
        dec h
.up:    ex (sp),hl
        jr .down
.nou:   ld b,0
.down:  ld a,(iy+0)
        and d
        cp e
        jr nz,.nod
        ld a,c
        or a
        jr nz,.on
        inc c
        push iy
        jr .on
.nod:   ld c,0
.on:    inc l
        inc ixl
        inc iyl
        jr .right

; ---- 6: the places with (dot AND a) = b, each with its size: up to `most` dots `set`, the larger ones the other bits.
; `mark`: a bit no dot has yet; it is taken off again
o_places:
        ld a,0xFF
        call rim
        call rect
        ld de,(par)
        ld a,d
        ld d,e
        ld e,a                                  ; D and, E equal
.l:     push bc
        push hl
        ld b,c
.d:     ld a,(hl)
        and d
        cp e
        jr z,.place
.no:    inc l
        djnz .d
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        xor a
        call rim
        NEXTOP
.place: push bc
        push de
        push hl
        ld hl,(par)
        ld a,(par+2)
        call rules
        pop hl
        push hl
        call fill
        ld hl,(count)
        ld de,(par+3)
        or a
        sbc hl,de                               ; C or Z: up to `most`
        ld a,(par+5)
        jr c,.small
        jr z,.small
        ld a,(par+6)
.small: ld (what),a
        pop hl
        push hl
        call second
        pop hl
        pop de
        pop bc
        jr .no
; the marked place at HL: the mark turned into the bits asked for (they must hold a bit of `a`)
second: push hl
        ld a,(par+2)
        ld l,a
        ld h,a
        call rules
        ld a,(what)
        ld c,a
        ld a,(par+2)
        xor c                                   ; mark off, bits on, by XOR: neither overlaps
        ld (fill.s+1),a
        ld a,0xEE                               ; not-address: XOR n in place of OR n
        ld (fill.s),a
        pop hl
        call fill
        ld a,0xF6                               ; not-address: OR n
        ld (fill.s),a
        ret

; ---- 7: more than `most` dots with one of the bits: every dot keeps only `keep`
o_limit:
        ld a,(par)
        ld (.b+1),a
        ld de,0
        call rect
.l:     push bc
        push hl
        ld b,c
.d:     ld a,(hl)
.b:     and 0
        jr z,.no
        inc de
.no:    inc l
        djnz .d
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        ld hl,(par+1)
        or a
        sbc hl,de
        jr nc,.end
        ld a,(par+3)
        ld (.k+1),a
        call rect
.l2:    push bc
        push hl
        ld b,c
.d2:    ld a,(hl)
.k:     and 0
        ld (hl),a
        inc l
        djnz .d2
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l2
.end:   NEXTOP

; ---- 8: a byte of the game for each 8 x 8 cell -> bits on its 64 dots. par: canvas place (2), cells a line, lines,
; pages (2), place (2), step a line (2), entries, spare; list: byte, bits (a byte not listed: none)
o_cells:
        ld a,(par+4)
        nextreg 0x52,a
        ld a,(par+5)
        nextreg 0x53,a
        ld hl,(par)
        ld a,(par+3)
        ld ixh,a
.line:  push hl
        ld de,(par+6)
        ld a,(par+2)
        ld ixl,a
.cell:  ld a,(de)
        inc de
        push de
        push hl
        ld c,a
        ld hl,(rp)
        ld a,(par+10)
        ld b,a
        ld a,c
.find:  cp (hl)
        inc hl
        jr z,.got
        inc hl
        djnz .find
        pop hl
        push hl
        jr .none
.got:   ld a,(hl)
        ld (.v+1),a
        pop hl
        push hl
        ld c,8
.r:     ld b,8
.d:     ld a,(hl)
.v:     or 0
        ld (hl),a
        inc l
        djnz .d
        ld de,LINE - 8
        add hl,de
        dec c
        jr nz,.r
.none:  pop hl
        ld de,8
        add hl,de
        pop de
        dec ixl
        jr nz,.cell
        ld hl,(par+6)
        ld de,(par+8)
        add hl,de
        ld (par+6),hl
        pop hl
        ld de,8 * LINE
        add hl,de
        dec ixh
        jr nz,.line
        ld a,(par+10)
        add a,a
        ld e,a
        ld d,0
        ld hl,(rp)
        add hl,de
        ld (rp),hl
        NEXTOP

; ---- 9: where the next cuts go
o_dest: ld hl,(par)
        ld a,l
        ld (dpage),a
        ld a,(par+2)
        ld l,h
        ld h,a
        ld (doff),hl
        NEXTOP

; ---- 10: 16 x 16 dots of the canvas, a pattern each. mode 0: 4 bits a dot, 1: 8 bits. list: canvas places
o_cut:  ld a,(par+1)
        ld b,a
.one:   push bc
        ld a,(dpage)
        nextreg 0x52,a
        ld hl,(rp)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (rp),hl
        ld hl,(doff)
        ld bc,WINDOW
        add hl,bc
        ex de,hl                                ; HL the canvas, DE the pattern
        ld c,16
        ld a,(par)
        or a
        jr nz,.wide
.r4:    ld b,8
.d4:    ld a,(hl)
        inc l
        swapnib
        or (hl)
        inc hl
        ld (de),a
        inc de
        djnz .d4
        push bc
        ld bc,LINE - 16
        add hl,bc
        pop bc
        dec c
        jr nz,.r4
        jr .put
.wide:  push bc
        ld bc,16
        ldir
        ld bc,LINE - 16
        add hl,bc
        pop bc
        dec c
        jr nz,.wide
.put:   ld a,d
        sub high WINDOW
        ld d,a
        ld (doff),de
        cp high 0x2000                          ; not-address: a page is full
        jr nz,.in
        ld de,0
        ld (doff),de
        ld hl,dpage
        inc (hl)
.in:    pop bc
        djnz .one
        NEXTOP

; ---- 11: bytes of the game as they are. par: pages (2), place in the window, pages to (2), place in slots 4-5, bytes, turn
o_copy: ld a,(par)
        nextreg 0x52,a
        ld a,(par+1)
        nextreg 0x53,a
        ld a,(par+4)
        nextreg 0x54,a
        ld a,(par+5)
        nextreg 0x55,a
        ld hl,(par+2)
        ld de,(par+6)
        ld bc,(par+8)
        ld a,(par+10)
        or a
        jr nz,.turn
        ldir
        jr .end
.turn:  ld a,(hl)
        mirror
        ld (de),a
        inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.turn
.end:   ld a,(v_canvas)
        nextreg 0x54,a
        ld a,(v_canvas+1)
        nextreg 0x55,a
        NEXTOP

; ---- 12: colours of our own. mode 0: list canvas place, value: this dot; mode 1: canvas place, 4 bytes: eight values of
; 4 bits for eight dots, only where the picture has a dot and the value is not 0
o_put:  ld hl,(rp)
        ld a,(par+1)
        ld b,a
.one:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(par)
        or a
        jr nz,.eight
        ld a,(hl)
        inc hl
        ld (de),a
        djnz .one
        jr .end
.eight: ld c,4
.two:   ld a,(hl)
        swapnib
        call .dot
        ld a,(hl)
        inc hl
        call .dot
        dec c
        jr nz,.two
        djnz .one
.end:   ld (rp),hl
        NEXTOP
.dot:   and 15
        jr z,.no
        push af
        ld a,(de)
        or a
        jr z,.empty
        pop af
        ld (de),a
.no:    inc e
        ret
.empty: pop af
        inc e
        ret

; ---- 14: dots of the canvas as bits. par: bits that count, canvas place (2), bytes a line, lines, page, place in the window (2),
; step a byte (2), step a line (2), 0 store / 1 OR with what is there
o_pack: ld a,(par+5)
        nextreg 0x52,a
        inc a
        nextreg 0x53,a
        ld a,(par)
        ld (.b+1),a
        ld a,(par+4)
        ld ixh,a
        ld hl,(par+1)
        ld de,(par+6)
.line:  push hl
        push de
        ld a,(par+3)
        ld ixl,a
.byte:  ld bc,0x0800                            ; not-address: eight dots, no bits yet
.dot:   ld a,(hl)
.b:     and 0
        add a,0xFF                              ; carry: the dot counts
        rl c
        inc l
        djnz .dot
        ld a,(par+12)
        or a
        ld a,c
        jr z,.st
        ex de,hl
        or (hl)
        ex de,hl
.st:    ld (de),a
        push hl
        ld hl,(par+8)
        add hl,de
        ex de,hl
        pop hl
        dec ixl
        jr nz,.byte
        pop de
        ld hl,(par+10)
        add hl,de
        ex de,hl
        pop hl
        ld bc,LINE
        add hl,bc
        dec ixh
        jr nz,.line
        NEXTOP

; ---- 15: the dots of a box keep only `keep`
o_keep: ld a,(par+4)
        ld (.k+1),a
        ld hl,(par)
        ld a,(par+3)
        ld c,a
.l:     push hl
        ld a,(par+2)
        ld b,a
.d:     ld a,(hl)
.k:     and 0
        ld (hl),a
        inc l
        djnz .d
        pop hl
        ld de,LINE
        add hl,de
        dec c
        jr nz,.l
        NEXTOP

; ---- 16: from each dot of a list: the place it stands in, (dot AND a) = b, gets `set`. Closed places only: no rim is drawn
o_fill: ld hl,(par)
        ld a,(par+2)
        call rules
        ld a,(par+3)
        ld b,a
.one:   push bc
        ld hl,(rp)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (rp),hl
        ex de,hl
        call try
        pop bc
        djnz .one
        NEXTOP

        IFDEF MORE
; ---- 17: the last read again at other places. list: canvas place (2), pages (2), place in the window (2), bits that do not count
o_more: ld a,(par)
        ld b,a
.one:   push bc
        ld hl,rpar
        ld de,par
        ld bc,21
        ldir
        ld hl,(rp)
        ld de,par+r_at
        ldi
        ldi
        ld de,par+r_page
        ldi
        ldi
        ldi
        ldi
        ld a,(hl)
        inc hl
        ld (par+r_free),a
        ld (rp),hl
        call readit
        pop bc
        djnz .one
        NEXTOP

; ---- 18: the recipe goes on at the start of another page
o_next: ld a,(par)
        nextreg 0x50,a
        ld hl,0
        ld (rp),hl
        NEXTOP

; ---- 19: finished pictures through a table of colours. par: mode (0: 4 bits a dot, 1: 8), pairs, page, offset (2), bytes (2);
; list: from, to. The bytes may go on in the next page
o_turn: ld hl,lut
.id:    ld (hl),l
        inc l
        jr nz,.id
        ld a,(par+1)
        ld b,a
        ld de,(rp)
.p:     ld a,(de)
        inc de
        ld l,a
        ld a,(de)
        inc de
        ld (hl),a
        djnz .p
        ld (rp),de
        ld a,(par+2)
        call window
        ld hl,(par+3)
        ld bc,WINDOW
        add hl,bc
        ld bc,(par+5)
        ld d,high lut
        ld a,(par)
        or a
        jr nz,.b8
.b4:    push bc
        ld a,(hl)
        swapnib
        and 15
        ld e,a
        ld a,(de)
        swapnib
        ld c,a
        ld a,(hl)
        and 15
        ld e,a
        ld a,(de)
        or c
        ld (hl),a
        inc hl
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,.b4
        NEXTOP
.b8:    ld e,(hl)
        ld a,(de)
        ld (hl),a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.b8
        NEXTOP

; page A and the one behind it in slots 2-3
window: nextreg 0x52,a
        inc a
        nextreg 0x53,a
        ret

; ---- 20: colours of our own on finished pictures. par: mode (bit 0: 8 bits a dot, bit 1: also where the picture has no dot), count,
; page; list: offset (2), eight dots' values (4 or 8 bytes); 0 leaves the dot
o_spots:
        ld a,(par+2)
        call window
        ld hl,(rp)
        ld a,(par+1)
        ld b,a
.one:   push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ex de,hl
        ld bc,WINDOW
        add hl,bc
        ex de,hl                                ; HL the list, DE the picture
        ld a,(par)
        rrca
        ld b,4
        jr nc,.b
        ld b,8
.b:     ld a,(par)
        rrca
        jr c,.wide
        ld c,(hl)                               ; two dots in a byte
        ld a,c
        and 0xF0
        call nz,.high
        ld a,c
        and 15
        call nz,.low
        jr .on
.wide:  ld c,(hl)
        ld a,c
        or a
        jr z,.on
        ld a,(par)
        and 2
        jr nz,.w
        ld a,(de)
        or a
        jr z,.on
.w:     ld a,c
        ld (de),a
.on:    inc hl
        inc de
        djnz .b
        pop bc
        djnz .one
        ld (rp),hl
        NEXTOP
.high:  push bc
        ld b,a
        ld c,0xF0
        jr .half
.low:   push bc
        ld b,a
        ld c,0x0F
.half:  ld a,(par)
        and 2
        ld a,(de)
        jr nz,.h
        and c
        jr z,.no
        ld a,(de)
.h:     push hl
        ld l,a
        ld a,c
        cpl
        and l
        or b
        ld (de),a
        pop hl
.no:    pop bc
        ret

; ---- 21: a dot without `forbid` with at least `least` of the chosen neighbours that hold a `touch` bit gets `set`. The checks are
; written out once, eight bytes each. par: touch, neighbours (bit 0 up left, up, up right, left, right, down left, down, bit 7 down
; right), least, forbid, set, turned (0, or 1: neighbours that hold none of `touch`)
o_beside:
        ld a,(par+1)
        inc a
        ld hl,(par+1)
        dec h
        or h
        jp z,block                              ; all eight, one of them: the three columns are carried along
        ld hl,.where
        ld de,checks
        ld a,(par+1)
        ld b,8
.build: rrca
        jr c,.put
        inc hl
        inc hl
        jr .nb
.put:   push af
        ldi                                     ; DD or FD
        inc bc
        ld a,0x7E                               ; not-address: LD A,(IX+d)
        ld (de),a
        inc de
        ldi
        inc bc
        ld a,0xE6                               ; not-address: AND n
        ld (de),a
        inc de
        ld a,(par)
        ld (de),a
        inc de
        ld a,(par+5)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,0x28                               ; not-address: JR Z / JR NZ over the count
        sub c
        ld (de),a
        inc de
        ld a,1
        ld (de),a
        inc de
        ld a,0x0C                               ; not-address: INC C
        ld (de),a
        inc de
        pop af
.nb:    djnz .build
        ld a,0xC3                               ; not-address: JP
        ld (de),a
        inc de
        ld hl,.count
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        ld a,(par+3)
        ld (.f+1),a
        ld a,(par+4)
        ld (.s+1),a
        ld a,(par+2)
        ld (.n+1),a
        call rect
.l:     push bc
        push hl
        push hl
        ld a,c
        ld de,LINE
        add hl,de
        push hl
        pop iy
        pop hl
        push hl
        or a
        sbc hl,de
        push hl
        pop ix
        pop hl
        ld b,a
.d:     ld a,(hl)
.f:     and 0
        jr nz,.no
        ld c,a
        jp checks
.count: ld a,c
.n:     cp 0
        jr c,.no
        ld a,(hl)
.s:     or 0
        ld (hl),a
.no:    inc l
        inc ixl
        inc iyl
        djnz .d
        pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        NEXTOP
.where: db 0xDD,-1, 0xDD,0, 0xDD,1, 0xDD,127, 0xFD,-127, 0xFD,-1, 0xFD,0, 0xFD,1       ; not-address: index register, distance

; ---- 21 with all eight neighbours and `least` 1; the dot itself counts too. C, E, D: is there one in the column to the right, here, to the left
block:  ld a,(par)
        ld (.t1+1),a
        ld (.t2+1),a
        ld (.t3+1),a
        ld a,(par+3)
        ld (.f+1),a
        ld a,(par+4)
        ld (.s+1),a
        ld a,(par+5)                            ; none: a column counts when a dot of it holds nothing
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,0x20                               ; not-address: JR NZ / JR Z
        add a,b
        ld (.j1),a
        ld (.j2),a
        ld a,0x28                               ; not-address: JR Z / JR NZ
        sub b
        ld (.j3),a
        ld a,b
        or a
        jr z,.k
        ld a,1
.k:     ld (.e+1),a                             ; outside the canvas: nothing there
        call rect
.l:     push bc
        push hl
        ld b,c
        push hl
        ld de,LINE
        add hl,de
        push hl
        pop iy                                  ; the lines below and above, a dot on
        pop hl
        push hl
        or a
        sbc hl,de
        push hl
        pop ix
        pop hl
        dec hl                                  ; begins with the edge left of the line, for the first column
        inc b
.e:     ld de,0
.d:     ld c,0
        ld a,(ix+0)
.t1:    and 0
.j1:    jr nz,.hit
        inc l
        ld a,(hl)
        dec l
.t2:    and 0
.j2:    jr nz,.hit
        ld a,(iy+0)
.t3:    and 0
.j3:    jr z,.miss
.hit:   inc c
.miss:  ld a,(hl)
.f:     and 0
        jr nz,.no
        ld a,c
        or d
        or e
        jr z,.no
        ld a,(hl)
.s:     or 0
        ld (hl),a
.no:    ld d,e
        ld e,c
        inc l
        inc ixl
        inc iyl
        djnz .d
        pop hl
        dec hl
        ld (hl),0                               ; the edge stays empty
        ld bc,LINE + 1
        add hl,bc
        pop bc
        djnz .l
        NEXTOP

; ---- 25: every line of the canvas turned round
o_flip: call rect
.l:     push bc
        push hl
        ld d,h
        ld a,l
        add a,c
        dec a
        ld e,a                                  ; its last dot
        srl c
        jr z,.o
        ld b,c
.d:     ld c,(hl)
        ld a,(de)
        ld (hl),a
        ld a,c
        ld (de),a
        inc l
        dec e
        djnz .d
.o:     pop hl
        ld bc,LINE
        add hl,bc
        pop bc
        djnz .l
        NEXTOP

; ---- 22: the dots of a box get `bits`
o_box:  ld a,(par+4)
        ld (.k+1),a
        ld hl,(par)
        ld a,(par+3)
        ld c,a
.l:     push hl
        ld a,(par+2)
        ld b,a
.d:     ld a,(hl)
.k:     or 0
        ld (hl),a
        inc l
        djnz .d
        pop hl
        ld de,LINE
        add hl,de
        dec c
        jr nz,.l
        NEXTOP

; ---- 23: a rectangle of the canvas, its lines `step` bytes apart. par: mode (0: 4 bits a dot, 1: 8), dots a line, lines, step (2), count;
; list: canvas places. The next one starts lines x step further on
o_rect: ld a,(par+5)
        ld b,a
.one:   push bc
        ld a,(dpage)
        call window
        ld hl,(rp)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (rp),hl
        ld hl,(doff)
        ld bc,WINDOW
        add hl,bc
        ex de,hl
        ld a,(par+2)
        ld c,a
.l:     push bc
        push de
        push hl
        ld a,(par+1)
        ld b,a
        ld a,(par)
        or a
        jr nz,.wide
        srl b
.d4:    ld a,(hl)
        inc l
        swapnib
        or (hl)
        inc hl
        ld (de),a
        inc de
        djnz .d4
        jr .nl
.wide:  ld c,b
        ld b,0
        ldir
.nl:    pop hl
        ld bc,LINE
        add hl,bc
        ex de,hl
        pop hl
        ld bc,(par+3)
        add hl,bc
        ex de,hl
        pop bc
        dec c
        jr nz,.l
        ld a,d
        sub high WINDOW
        cp high 0x2000                          ; not-address: a page is full
        jr c,.in
        sub high 0x2000                         ; not-address: the same
        ld hl,dpage
        inc (hl)
.in:    ld d,a
        ld (doff),de
        pop bc
        djnz .one
        NEXTOP
; ---- 24: a dot without `forbid` between two dots with a `touch` bit, each up to `far` dots away, on its line (down 0) or in its column
; (down 1), gets `set`. only 1: no dot gets it, those that have it and are not between two lose it. A pass forwards, a pass back
o_span: ld a,(par)
        ld (.t+1),a
        ld a,(par+1)
        ld (.f+1),a
        ld a,(par+2)
        inc a
        ld (.far+1),a
        ld a,(par+4)
        ld (.s+1),a
        cpl
        ld (.c+1),a
        call rect
        ld a,(par+3)
        or a
        jr z,.go
        ld a,b                                  ; columns: lines and dots change places
        ld b,c
        ld c,a
.go:    push bc
        push hl
        ld a,(par+3)
        or a
        ld de,1
        jr z,.fw
        ld de,LINE
.fw:    ld a,(par+5)
        push bc
        call .pass
        pop bc
        or a
        sbc hl,de                               ; the last dot again, and back
        ld a,e
        cpl
        ld e,a
        ld a,d
        cpl
        ld d,a
        inc de
        ld a,1
        call .pass
        pop hl
        ld a,(par+3)
        or a
        ld de,LINE
        jr z,.nx
        ld de,1
.nx:    add hl,de
        pop bc
        djnz .go
        NEXTOP
; C dots from HL on, DE apart; A: 1 no dot gets the bit here
.pass:  ld (.only+1),a
        ld b,c
        ld c,0xFF                               ; dots since the last one: none yet
.d:     ld a,(hl)
.t:     and 0
        jr z,.off
        ld c,0
        jr .f0
.off:   inc c
        jr nz,.f0
        dec c
.f0:    ld a,(hl)
.f:     and 0
        jr nz,.no
        ld a,c
.far:   cp 0
        jr nc,.clr
.only:  ld a,0
        or a
        jr nz,.no
        ld a,(hl)
.s:     or 0
        jr .st
.clr:   ld a,(hl)
.c:     and 0
.st:    ld (hl),a
.no:    add hl,de
        djnz .d
        ret
rpar:   ds 21
checks: ds 8 * 8 + 3
        ENDIF
        IFDEF PAIRS

; ---- 26: a figure of byte pairs (mask, ink), line behind line, to the canvas's first dot: light edge, dark edge, light inside, dark inside
; get the four values. Solid is a dot the mask closes or the ink sets, and one open dot between four of those; the edge is a solid dot
; with an open one above, below, left or right. Three lines of each plane are held, a bit a dot, in the table's page:
; slot + 0x10 solid (p_s), + 0x50 closed or set (p_o), + 0x90 ink (p_i); a byte in front of a line and one behind it stay 0
p_o     EQU 0x40
p_i     EQU 0x80
        MACRO AROUND                            ; A = the dots of (HL) with all four neighbours set: DE the line above, IY below
        dec l
        ld a,(hl)
        inc l
        rra
        ld a,(hl)
        rra
        ld c,a
        inc l
        ld a,(hl)
        dec l
        rla
        ld a,(hl)
        rla
        and c
        ld c,a
        ld a,(de)
        and c
        and (iy+0)
        ENDM
        MACRO DOT n                             ; the next dot of the three planes, its value to the canvas
        xor a
        sla b
        rla
        sla c
        rla
        sla d
        rla
        ld l,a
        ld a,(hl)
        ld (ix+n),a
        ENDM
o_pairs:
        ld a,(par+2)
        nextreg 0x52,a
        ld a,(par+3)
        nextreg 0x53,a
        ld hl,lut
        ld de,lut+1
        ld bc,0xFF
        ld (hl),0
        ldir
        ld hl,par+6                             ; the values by solid, inside, ink
        ld de,lut+4
        ld c,4
        ldir
        ld hl,(par+4)
        ld (.src+1),hl
        ld ix,CANVAS + LINE + 1
        ld a,(par)
        inc a
        ld (.end+1),a
        ld a,(par+1)
        ld (.left+1),a
        inc a
        ld (.rows),a
        ld a,1
        ld (.first),a
        ld hl,0x3020                            ; not-address: the slots of the lines before the first
        ld (.i0),hl
        ld a,0x10
        ld (.i2),a
        ld d,high lut
        ld iyh,d
        call .row
.line:  ld hl,.i0                               ; the slots go round
        ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        ld (hl),a
        dec hl
        ld (hl),c
        dec hl
        ld (hl),b
        call .row
        ld h,high lut                           ; ---- solid: this line, between the last and the next one
        ld d,h
        ld a,(.i0)
        add a,p_o+1
        ld e,a
        ld a,(.i2)
        add a,p_o+1
        ld iyl,a
        ld a,(.i1)
        add a,p_o+1
        ld l,a
        ld a,(par)
        ld b,a
.s:     AROUND
        or (hl)
        res 6,l
        ld (hl),a
        set 6,l
        inc l
        inc e
        inc iyl
        djnz .s
        ld a,(.first)
        or a
        ld a,0
        ld (.first),a
        jp nz,.next
        ld a,(.i2)                              ; ---- the line before this one to the canvas
        inc a
        ld e,a
        ld a,(.i1)
        inc a
        ld iyl,a
        ld a,(.i0)
        inc a
        ld l,a
.byte:  ld a,(hl)
        or a
        jp z,.none
        AROUND
        ld c,a
        ld b,(hl)
        push bc
        set 7,l
        ld a,(hl)
        res 7,l
        exx
        pop bc                                  ; B solid, C inside, D ink
        ld d,a
        ld h,high lut
        ld a,c
        inc a
        jp nz,.dots
        ld a,d
        or a
        ld l,6
        jr z,.all
        inc a
        jr nz,.dots
        inc l
.all:   ld a,(hl)
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+2),a
        ld (ix+3),a
        ld (ix+4),a
        ld (ix+5),a
        ld (ix+6),a
        ld (ix+7),a
        jr .wrote
.dots:
        DOT 0
        DOT 1
        DOT 2
        DOT 3
        DOT 4
        DOT 5
        DOT 6
        DOT 7
.wrote: exx
.none:  ld a,ixl
        add a,8
        ld ixl,a
        inc l
        inc e
        inc iyl
        ld a,l
        and 15
.end:   cp 0
        jp nz,.byte
        ld a,(par)                              ; the next line's first dot
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,LINE
        sub c
        ld c,a
        ld b,0
        add ix,bc
.next:  ld hl,.rows
        dec (hl)
        jp nz,.line
        NEXTOP
.row:   ld a,(par)                              ; the picture's next line to slot .i2; behind its last one: nothing
        ld b,a
        ld a,(.i2)
        add a,p_o+1
        ld e,a
        ld d,high lut
.left:  ld a,0
        or a
        jr z,.empty
        dec a
        ld (.left+1),a
.src:   ld hl,0
.r:     ld a,(hl)
        cpl
        inc hl
        ld c,(hl)
        inc hl
        or c
        ld (de),a
        ld a,e
        xor p_o | p_i
        ld e,a
        ld a,c
        ld (de),a
        ld a,e
        xor p_o | p_i
        ld e,a
        inc e
        djnz .r
        ld (.src+1),hl
        ret
.empty: ld (de),a
        inc e
        djnz .empty
        ret
.i0:    db 0
.i1:    db 0
.i2:    db 0
.rows:  db 0
.first: db 0
        ENDIF

        IFDEF RUN
; ---- 27: a Z80 routine, the game's own or a small one of the engine's, called once. par: the pages of slots 2-7 (6), the place to
; call (2), AF, BC, DE, HL, IX, IY (12), bytes of the list (2); list: place (2), count, bytes: written there before the call.
; What it may do is proven at the build (startpics.py, _call()): it writes to work pages alone, touches no port and no NextReg, leaves
; the interrupts off and comes back. Its stack is the maker's, unless it sets its own in a work page
r_call  EQU 6
r_regs  EQU 8
r_list  EQU 20
o_run:  ld hl,0x5657                            ; not-address: NextRegs: slots 6 and 7 are the loader stub's
        ld bc,0x243B                            ; not-address: the NextReg ports
        out (c),h
        inc b
        in a,(c)
        ld (run_six+3),a
        dec b
        out (c),l
        inc b
        in a,(c)
        ld (run_seven+3),a
        ld hl,par
        ld a,(hl)
        inc hl
        nextreg 0x52,a
        ld a,(hl)
        inc hl
        nextreg 0x53,a
        ld a,(hl)
        inc hl
        nextreg 0x54,a
        ld a,(hl)
        inc hl
        nextreg 0x55,a
        ld a,(hl)
        inc hl
        nextreg 0x56,a
        ld a,(hl)
        nextreg 0x57,a
        ld hl,(rp)
        ld bc,(par+r_list)
        push hl
        add hl,bc
        ld (rp),hl                              ; the next op
        pop hl
.put:   ld de,(rp)
        or a
        sbc hl,de
        add hl,de
        jr z,.go
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,0
        ldir
        jr .put
.go:    ld hl,(par+r_call)
        ld (run_call+1),hl
        ld sp,par+r_regs
        pop af
        pop bc
        pop de
        pop hl
        pop ix
        pop iy
        ld sp,stack_top
run_call:
        call 0
run_back:
        ld sp,stack_top
run_six:
        nextreg 0x56,0
run_seven:
        nextreg 0x57,0
        ld a,(v_canvas)
        nextreg 0x54,a
        ld a,(v_canvas+1)
        nextreg 0x55,a
        NEXTOP
        ENDIF

; ---- the maker's own memory
saved:  ds 7
oldsp:  dw 0
rp:     dw 0
back:   dw 0
wide:   db 0                                    ; dots a line, then lines: read as one word
high_:  db 0
count:  dw 0
reach:  db 0
rule:   dw 0                                    ; a fill's and, equal
dpage:  db 0
what:   db 0                                    ; bits for the place just counted
doff:   dw 0
par:    ds 24
stack_low:
        ds 510                                  ; open runs of a fill: bounded by the picture's shape, proven at the build
stack_top: dw 0
        ALIGN 256
lut:    ds 256
code_end:
        IFNDEF MORE
        SAVEBIN "startpics_code.bin",CODE_ORG,code_end-CODE_ORG
        ENDIF

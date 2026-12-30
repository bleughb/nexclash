; ---- the panel: the game writes its numbers, words and faces to its own screen, as ever. A cell of it that has changed is drawn on the painted
; panel: its ink in the panel's colours, and between the ink the painting; on the monitor the paper as well. 32 cells a call
cells:  ld a,(s_on)
        or a
        ret z
.go:    nextreg 0x54,10                         ; the game's screen at slot 4
        nextreg 0x55,PG_CELLS
        ld a,(z_at)
        or a
        call z,extras
        ld b,32
.c:     ld a,(z_at)
        ld l,a
        inc a
        ld (z_at),a
        ld h,z_mask >> 8
        ld a,(hl)
        or a
        call nz,cell
        ld a,b
        and 7
        call z,poll
        djnz .c
        ld a,(z_at)
        or a
        jr nz,.r
        ld hl,z_all                             ; once round: everything has been drawn
        ld a,(hl)
        or a
        jr z,.r
        inc a
        cp 3
        jr c,.a
        xor a
.a:     ld (hl),a
.r:     jp game_slots

cell:   cp 2
        jr nz,.c0
        ld a,(s_face)
        inc a
        ret nz                                  ; a painted portrait is there
        ld a,2
.c0:    ld e,8                                  ; its rows
        cp 3
        jr nz,.c1                               ; 3: the lowest three are a piece of the game's own frame
        ld e,5
        ld a,1
.c1:    ld (.mask + 1),a
        ld a,e
        ld (.rows + 1),a
        push bc
        ld a,l
        ld (.n + 1),a
        ld h,0xA0 >> 4                          ; not-address: 16 bytes a cell in the copy
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld l,a
        ld h,0x80                               ; not-address: slot 4
        ld bc,0x0800                            ; C: anything that differs
.b:     ld a,(de)
        xor (hl)
        or c
        ld c,a
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        djnz .b
        ld h,0x98                               ; not-address: the attributes
        ld a,(de)
        xor (hl)
        or c
        ld c,a
        ld a,(hl)
        ld (de),a
        ld b,a
        ld a,(z_all)
        or c
        jp z,.end
        ld a,b                                  ; the two colours
        and 0x40
        rrca
        rrca
        rrca
        add a,112
        ld c,a
        ld a,b
        and 7
        add a,c
        ld (.ink + 1),a
        ld a,b
        rrca
        rrca
        rrca
        and 7
        add a,c
        ld (.paper + 1),a
        ld c,a
        ld a,(.ink + 1)
        sub c                                   ; ink on ink: nothing to be seen
        ld (.show + 1),a
        ld a,e
        and 0xF0
        ld e,a
        push de                                 ; the eight bytes
.n:     ld a,0
        ld b,a
        rlca
        rlca
        rlca
        and 7
        add a,a
        add a,a
        add a,a
        ld l,a                                  ; the row of dots
        ld e,a
        ld a,b
        and 0x1F
        rrca
        rrca
        and 7
        add a,PG_SET + 1
        nextreg 0x57,a
        ld a,b
        and 3
        add a,a
        add a,a
        add a,a
        or 0xE0                                 ; not-address: slot 7
        ld h,a
        ld a,b
        rlca
        rlca
        rlca
        rlca
        and 1
        add a,PG_PANEL
        nextreg 0x56,a
        ld a,b
        and 15
        add a,a
        or 0xC0                                 ; not-address: slot 6
        ld d,a                                  ; DE = the painting, 64 bytes a column
        pop bc
        exx
.rows:  ld b,8
.row:   exx
        ld a,(bc)
        inc c
        push bc
        push de
        push hl
        ld c,a
.show:  ld a,0
        or a
        jr nz,.s1
        ld c,a
.s1:    ld b,8
.dot:   rl c
        jr nc,.off
.ink:   ld (hl),0
        jr .next
.off:
.mask:  ld a,0
        dec a
        jr nz,.paper
        ld a,(de)
        ld (hl),a
        jr .next
.paper: ld (hl),0
.next:  inc h
        ld a,64
        add a,e
        ld e,a
        jr nc,.d
        inc d
.d:     djnz .dot
        pop hl
        pop de
        pop bc
        inc l
        inc e
        exx
        djnz .row
        exx
.end:   pop bc
        ret
; ---- once a round: the roof lights and the portrait, while the beam is below them
extras: ld a,(z_all)
        dec a
        jr nz,.go                               ; everything again: these as well
        dec a
        ld (s_face),a
        ld l,a
        ld h,a
        ld (s_lights),hl
.go:    ld a,(s_page)                           ; a page is drawn from line 192 on: nothing of the panel is seen then
        or a
        jr nz,.now
        ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rrca
        ret c
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        cp 64
        ret c
        cp 200
        ret nc
.now:   ld a,(0x9820)                           ; not-address: the attributes of the left one's first cell, and the right one's
        ld hl,s_lights
        ld de,0xC0 << 8 | (PG_SET + 1)          ; not-address: column 32 of the picture
        call light
        ld a,(0x983B)                           ; not-address
        ld hl,s_lights + 1
        ld de,0xD8 << 8 | (PG_SET + 7)          ; not-address: column 248
        call light
        ; is one of the four portraits on the monitor?
        nextreg 0x55,11                         ; the game's 0x6000
        ld b,4
        ld hl,(0x9CF2)                          ; not-address: 0x5CF2: the pilot's, where a stage has one
        jr .p1
.p:     ld hl,.at - 2
        ld a,b
        add a,a
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
.p1:    ld a,h
        sub 0x60                                ; not-address
        cp 0x20                                 ; not-address
        jr nc,.no
        ld a,h
        add a,0x40
        ld h,a
        call same
        jr z,.yes
.no:    djnz .p
        nextreg 0x55,PG_CELLS
        ld a,(s_face)                           ; none: the game's own dots there, all of them
        inc a
        ret z
        ld a,0xFF
        ld (s_face),a
        ld hl,0xA000 + 16 * 32 + 16 * 22 + 8    ; not-address: 20 cells of the copy
        ld c,5
.f:     ld b,4
        push hl
.f1:    ld (hl),a
        ld de,16
        add hl,de
        djnz .f1
        pop hl
        inc h
        inc h
        dec c
        jr nz,.f
        ret
.yes:   ld a,4
        sub b                                   ; 0 the pilot, 1 to 3 the others: B 4 -> 0, 3 -> 3, 2 -> 2, 1 -> 1
        jr z,.pic
        ld a,b
.pic:   ld hl,s_face
        cp (hl)
        jr z,.done
        ld (hl),a
        nextreg 0x55,PG_FACE
        ld d,a
        ld e,5                                  ; 1280 a portrait
        mul d,e
        ld a,e
        add a,0xA0                              ; not-address: slot 5
        ld h,a
        ld l,0
        ld ixl,PG_SET + 6                       ; column 208
        ld de,0xD0 << 8 | 8                     ; not-address
        ld bc,32 << 8 | 40
        call block
.done:  nextreg 0x55,PG_CELLS
        ret
.at:    dw 0x7BE9,0x7C9D,0x7D51                 ; not-address: portraits 1 to 3

; does the monitor show the portrait at HL? Z: yes. B kept
same:   push bc
        ld de,0x8036                            ; not-address: 0x4036
        ld c,40
.r:     push de
        ld b,4
.b:     ld a,(de)
        cp (hl)
        jr nz,.not
        inc hl
        inc e
        djnz .b
        pop de
        inc d
        ld a,d
        and 7
        jr nz,.n
        ld a,d
        sub 8
        ld d,a
        ld a,e
        add a,32
        ld e,a
.n:     dec c
        jr nz,.r
        pop bc
        ret
.not:   pop de
        pop bc
        ret                                     ; NZ

; A = a light's attribute: HL = as it was, D and E: the first column's address in slot 6 and its page
light:  and 0x48
        cp (hl)
        ret z
        ld (hl),a
        ld c,0
        bit 3,a                                 ; its paper: 1 blue, 2 red
        jr z,.red
        set 1,c
.red:   bit 6,a
        jr z,.off
        set 0,c
.off:   ld a,e
        ld ixl,a
        push de
        ld d,c
        ld e,1920 >> 7
        mul d,e
        ld b,7
        bsla de,b
        ld hl,0xA000                            ; not-address: slot 5
        add hl,de
        pop de
        ld e,0
        nextreg 0x55,PG_LIGHT
        ld bc,40 << 8 | 48
        ; into Layer 2: HL = the dots, column by column, D = 0xC0 + column & 31, E = the row, IXL = the page, B columns of C rows
block:  ld a,ixl
        nextreg 0x56,a
        push bc
        push de
        ld b,0
        ldir
        pop de
        pop bc
        inc d
        ld a,d
        cp 0xE0                                 ; not-address
        jr c,.n
        ld d,0xC0                               ; not-address
        inc ixl
.n:     djnz block
        ret
        ALIGN 256
z_mask: ds 32,0
        DUP 2
        ds 6,0
        ds 15,1
        db 0,2,2,2,2,0
        ds 5,0
        EDUP
        ds 6,0
        ds 7,1
        ds 8,0
        db 0,2,2,2,2,0
        ds 5,0
        ds 6,0
        ds 15,1
        db 0,2,2,2,2,0
        ds 5,0
        ds 6,0
        db 3
        ds 14,1
        db 0,2,2,2,2,0
        ds 5,0
        ds 64,1
        ASSERT $ - z_mask == 256

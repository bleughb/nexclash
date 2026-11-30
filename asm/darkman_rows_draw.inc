        ORG $389a
; Entry replaces CALL $ac76 at $86b0. The game stack is still in bank 5.
entry:
        nextreg 7,2
        nextreg $50,122
        jp begin
; Only a normal screen flip enters this path.
resume_row:
        nextreg $50,122
        jp finish
; Alternate-ROM bridges restore ROM in slot zero before native code resumes.
native_row:
        nextreg $50,255
        jp $ac76
left_again:
        nextreg $50,255
        jp $acd0
right_again:
        nextreg $50,255
        jp $b028
left_tile:
        nextreg $50,255
        nextreg 7,0
        jp $ace7
right_tile:
        nextreg $50,255
        nextreg 7,0
        jp $b092
next_row:
        nextreg $50,122
        jp first_end
install_dispatch:
        nextreg $52,123
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        and 1
        rrca
        ld l,a
        ld h,$5c
        ld de,$9088
        ld bc,40
        ldir
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld ($9081),de
        ld ($9086),de
        inc hl
        ld de,$90c0
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        nextreg $52,10
        ld a,0
        ret
rom_end:
        ORG $d10
begin:
        ld ($470),sp
        ld sp,$1fe0
        push af
        ld a,r
        ld ($472),a
        push bc
        push de
        push hl
        push ix
; Derive the same four-byte descriptions the painter will use this turn.
        MACRO record addr, slot, height
        ld hl,(addr)
        ld ($500+4*(slot)),hl
        ld a,(addr+2)
        ld e,a
        ld ($502+4*(slot)),de
        ENDM
        nextreg 7,3
        ld d,10
        record $b875,0,10
        xor a
        ld ($504),a
        ld ($506),a
        ld a,5
        ld ($27),a
; Replace both halves for Ocean's two split poses, using a 256-entry map
; to a fixed 8-byte descriptor pair. The ordinary player was copied above.
        ld hl,($500)
        ld ($20),hl
        ld hl,($502)
        ld ($22),hl
        ld a,($8bbc)
        ld l,a
        ld h,1
        ld l,(hl)
        ld h,0
        ld de,$500
        ld bc,8
        ldir
        ld d,5
        record $b83a,2,5
        record $b83d,3,5
        record $b841,4,5
        record $b844,5,5
        record $b848,6,5
        record $b84b,7,5
        record $b84f,8,5
        record $b852,9,5
        ld d,4
        DUP 6,i
        record $b85d+4*i,10+i,4
        EDUP
        ld a,1
        ld ($454),a
        ; The regular painter will capture this page again. Use its explicit
        ; descriptors directly here, leaving the normal exit paths available.
        ld a,($b92c)
        and 1
        rrca
        rrca
        rrca
        ld ($455),a
        add a,a
        ld ($457),a
        xor a
        ld ($456),a
        ld ix,$500
        call warehouse_tile_loop
        nextreg $34,0
        ; Select the original or accelerated entry for this display page.
        ; Rows carry the replacement bytes for the two original preambles.
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        and 1
        add a,a
        ld b,a
        ld a,($b92c)
        and 1
        or b
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,$80
        add hl,de
        ld a,($81f9)
        neg
        sbc a,a
        and $40
        add a,l
        ld l,a
        ld de,$a173
        ldi
        ldi
        ldi
        ld de,$a17f
        DUP 4
        ldi
        EDUP
        ld de,$86a2
        ldi
        ldi
        ld de,$9ffd
        DUP 4
        ldi
        EDUP
        nextreg 7,2
        ld hl,$b928
        ld ($86ab),hl
        ld a,($ac7b)
        and 2
        ld hl,$ad67
        jr z,first_kind
        ld hl,$b157
first_kind:
        push hl
        ld hl,left_again
        jr z,set_gate
        ld hl,right_again
set_gate:
        ld (dispatch+1),hl
        pop hl
        ld a,($ac91)
        and 3
        jr z,arm
        ld a,($ac7b)
        and 2
        ld hl,$acc9
        jr z,arm
        ld hl,$b021
arm:    ld ($474),hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld ($476),de
        ld de,next_row
        ld (hl),d
        dec hl
        ld (hl),e
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,($470)
        jp native_row
end_begin:
        ASSERT end_begin < $1000
        ORG $1b80
first_end: ld ($470),sp
        ld sp,$1fe0
        push af
        push bc
        push de
        push hl
        ld hl,($474)
        ld de,($476)
        ld (hl),e
        inc hl
        ld (hl),d
        ; Replace with a derived pad and a fetch correction per layout.
        ld a,($ac7b)
        and 2
        jr nz,arm_right
        ld bc,$ace6
        ld hl,$ad5c
        ld de,$3311
        jr arm_count
arm_right:
        ld bc,$b091
        ld hl,$b107
        ld de,$6edd
arm_count:
        ld ($47a),bc
        ld ($47c),hl
        ld ($47e),de
        ld a,(hl)
        inc hl
        inc hl
        ld a,(hl)
        ld ($480),a
        ld (hl),HIGH resume_row
        dec hl
        ld (hl),LOW resume_row
        dec hl
        ld (hl),$c3
        ld a,($ac91)
        and 3
        ld l,a
        ld a,($ac7b)
        and 2
        add a,a
        or l
        ld l,a
        ld h,0
        ld de,tile_counts
        add hl,de
        ld a,(hl)
        ld (bc),a
        ld a,($ac91)
        and 3
        jr z,full
        pop hl
        pop de
        pop bc
        pop af
        ld a,8
        jp row_restored
full:   pop hl
        pop de
        pop bc
        pop af
row_restored:
        ld sp,($470)
dispatch:
        jp left_again        ; patched to the fast bridge in begin
tile_counts:
        db 3,3,5,6,2,2,4,5

finish:
        ld ($470),sp
        ld sp,$1fe0
        push af
        push de
        push hl
        ld hl,($47c)
        ld de,($47e)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,($480)
        ld (hl),a
        ld hl,($47a)
        ld a,($ac7b)
        and 2
        ld a,13
        jr z,left_count
        dec a
left_count:
        ld b,a
        sub (hl)
        ld (hl),b
        ld b,a
        ld a,($ac7b)
        and 2
        ld hl,left_tile
        jr z,choose
        ld hl,right_tile
choose: ld (tile_end+1),hl
        push bc
        nextreg $52,123
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        and 1
        rlca
        rlca
        rlca
        or $40
        ld h,a
        ld a,($ac7b)
        and 2
        add a,a
        ld l,a
        ld a,($ac91)
        and 3
        or l
        or h
        ld h,a
        ld a,($456)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld c,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        ld (adjust+1),a
        ld (fine+1),bc
        nextreg 7,3
delay:  dec de
        ld a,d
        or e
        jp nz,delay
fine:   call $5000
        nextreg 7,2
        nextreg $52,10
        ld a,($472)
        ld b,a
adjust: add a,0
        xor b
        and 127
        xor b
        ld r,a
        pop bc
        pop hl
        pop de
        pop af
        ld sp,($470)
tile_end:
        jp left_tile
end_finish:

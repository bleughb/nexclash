; A normal player draw can copy its opaque samples straight from the atlas.
; Slots 0 and 5 hold the live owner plane and the source strip respectively.
paint_from_atlas:
        ld a,(border_mode)
        or a
        ret z
        ld a,(mask_owner)
        cp 2
        jp nz,.miss
        ld hl,($fb80)
        ld a,l
        and 31
        cp 28
        jp nc,.miss
        ld a,h
        cp $64
        jp c,.miss
        cp $6d
        jp nc,.miss
        ld a,($fba8)
        cp 18
        jp nc,.miss
        add a,a
        add a,a
        add a,88
        ld b,a
        ld a,($fb4c)
        or a
        ld a,b
        jr z,.page
        add a,2
.page:  ld (.first+3),a
        nextreg $50,a
        ld hl,$1d00
        ld de,pose_bytes
        ld bc,320
        call same_bytes
        jp nz,.miss
        ld a,(.first+3)
        inc a
        ld (.second+3),a
        nextreg $50,a
        ld hl,$1d00
        ld de,$6000
        ld b,1
        call same_bytes
        jp nz,.miss
        ld de,$ae00
        ld b,2
        call same_bytes
        jp nz,.miss

        ; Touch each tile row intersected by the 64-line rectangle.
        ld hl,($fb80)
        ld b,5
.mark:  push bc
        call mark_row
        inc hl
        inc hl
        call mark_row
        inc hl
        inc hl
        call mark_row
        ld de,508
        add hl,de
        pop bc
        djnz .mark
.first: nextreg $55,0
        ld hl,($fb80)
        ld de,$ab00              ; strip 1, first non-padding row
        call .wide
.second:nextreg $55,0
        ld hl,($fb80)
        inc hl
        inc hl
        ld de,$a100              ; strip 3
        call .wide
        ld hl,($fb80)
        ld de,4
        add hl,de
        ld de,$b500              ; strip 5, final eight samples
        ld a,8
        jr .width
.miss:  or a
        ret
.wide:  ld a,16
.width: ld (.skip+1),a
        push de
        call map_row
        ex de,hl                 ; DE is the first destination
        pop hl
        ld a,64
.row:   push af
        push de
        xor a
        DUP 8
        ldix
        EDUP
.skip:  ld a,16
        cp 16
        jr nz,.half
        xor a
        DUP 8
        ldix
        EDUP
        jr .next
.half:  ld bc,8
        add hl,bc
.next:  pop de
        inc d
        bit 5,d
        jr z,.mapped
        res 5,d
        ld a,(mapped)
        inc a
        ld (mapped),a
        nextreg $50,a
.mapped:pop af
        dec a
        jr nz,.row
        ld a,(.skip+1)
        cp 16
        ret z
        nextreg $55,5
        scf
        ret

; BC bytes, HL and DE advance together. Return NZ on the first different byte.
same_bytes:
.loop:  ld a,(de)
        cpi
        ret nz
        inc de
        jp pe,.loop
        ret

object_numbers:
        db 4
        ds 13
        db 6
        ds 13
        db 8
        ds 13
        db 10
        ds 13
        db 12

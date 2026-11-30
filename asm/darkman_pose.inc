; HL points to Ocean's table of 16-bit graphic addresses. IX describes a
; pose's geometry. Descriptors contain only offsets, never picture data.
poses:  push bc
        push ix
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        res 6,b                 ; C000..FFFF mapped at 8000..BFFF
        IFDEF WAREHOUSE
        res 7,b                 ; bank 0 source at $0000
        ENDIF
        push bc
        pop iy
        push de
.byte:  ld l,(ix+0)
        ld h,(ix+1)
        bit 7,h
        jr nz,.done
        add hl,de
        push de
        push hl
        push iy
        pop hl
        ld e,(ix+2)
        ld d,(ix+3)
        add hl,de
        ld b,(hl)               ; native mask
        ld e,(ix+4)             ; signed distance from mask to ink
        ld d,0
        bit 7,e
        jr z,.forward
        dec d
.forward:
        add hl,de
        ld c,(hl)
        pop hl
        ld d,4
.pair:  call pixel
        rlca
        rlca
        rlca
        rlca
        ld e,a
        call pixel
        or e
        ld (hl),a
        inc hl
        dec d
        jr nz,.pair
        pop de
        ld bc,5
        add ix,bc
        jr .byte
.done:  res 7,h                 ; final word gives the decoded pose size
        pop de
        add hl,de
        ex de,hl
        pop hl
        pop ix
        pop bc
        djnz poses
        ret
pixel:  sla b
        ld a,1
        jr nc,.masked
        dec a
.masked:
        sla c
        ret nc
        ld a,2
        ret


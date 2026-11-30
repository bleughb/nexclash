; Tile IDs select screen positions. A separate permutation assigns each
; tile a pattern. Only the IRQ changes the binding of a visible sprite.
; All three callers of stage_pattern hold the existing producer lock.
stage_pattern:
        ld hl,preloaded
        add hl,de
        ld (hl),0
        ld a,c
        or a
        ret z
        ld hl,binding
        add hl,de
        ld c,(hl)
        ld b,0
        push hl
        ld hl,references
        add hl,bc
        ld a,(hl)
        or a
        jr z,.available
        ; Borrow an unused physical pattern from an empty logical tile.
        ld de,binding
        ld hl,active_tiles
        ld b,128
.find:  ld a,(hl)
        or a
        jr nz,.next
        push hl
        push bc
        ld a,(de)
        ld c,a
        ld b,0
        ld hl,references
        add hl,bc
        ld a,(hl)
        or a
        pop bc
        pop hl
        jr z,.swap
.next:  inc hl
        inc de
        djnz .find
        ; All 128 physical patterns are in use. Upload at the border.
        pop hl
        ret
.swap:  ld a,(de)
        ld b,a
        ld a,c
        ld (de),a
        ld c,b
.available:
        pop hl
        ld (hl),c
        ld a,(tile_id)
        ld e,a
        ld d,0
        ld hl,preloaded
        add hl,de
        ld (hl),1
        ld a,c
        rrca
        ld bc,$303b
        out (c),a
        ; The producer lock keeps IM 1 away from the sprite port. Individual
        ; OUTI instructions accept a frame pulse between bytes at turbo.
        ld hl,(upload_addr)
        ld bc,$805b
.stream:
        DUP 16
        outi
        EDUP
        jp nz,.stream
        ret
send_pattern:
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(upload_addr)
        ld (pattern_source),hl
        ld hl,pattern_dma
        ld bc,(pattern_end-pattern_dma)*256+$6b
        otir
        ret

commit_binding:
        ld (tile_id),a
        ld e,a
        ld d,0
        call record_binding
        jr nz,.active
        ld a,e
        nextreg $34,a
        nextreg $38,0
        ret
.active:
        ld hl,preloaded
        add hl,de
        ld a,(hl)
        or a
        jr nz,.bind
        push bc
        ld a,e
        ld h,a
        call cache_address
        ld (upload_addr),de
        pop bc
        push bc
        ld a,c
        call send_pattern
        pop bc
.bind:  ld a,(tile_id)
        nextreg $34,a
        ld a,c
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ld a,c
        srl a
        or $c0
        nextreg $38,a
        ret

record_binding:
        ld hl,visible_pattern
        add hl,de
        ld c,(hl)
        ld (hl),$ff
        inc c
        jr z,.new
        dec c
        ld b,0
        ld hl,references
        add hl,bc
        dec (hl)
.new:   ld hl,active_tiles
        add hl,de
        ld a,(hl)
        or a
        ret z
        ld hl,binding
        add hl,de
        ld c,(hl)
        ld b,0
        ld hl,visible_pattern
        add hl,de
        ld (hl),c
        ld hl,references
        add hl,bc
        inc (hl)
        ld a,1
        or a
        ret

preloaded: ds 128,0

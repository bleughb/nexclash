; Cobra Enhanced colours: prepared patterns for top-clipped figures, in the hook page at 0x4B90. Built by
; nexclash/cobra_enhanced.py with the clip index and entries it writes beside it.
; Fast top-clipped figures. The original clipper removes whole row pairs from
; the start. Its exclusive end therefore identifies the same prepared image.
    device zxspectrumnext
    org $4b90
clip_store:
    ld a,($4008)
    ld e,a
    ld d,12
    mul d,e
    ld hl,($4004)
    add hl,de
    ld a,h
    sub $b5
    jr c,.miss
    cp $3c
    jr nc,.miss
    ex de,hl                    ; DE graphics end
    ld hl,clip_index
    add hl,a
    ld a,(hl)
    ld hl,clip_entries
    ld c,e
    ld b,d
    ld d,6
    ld e,a
    mul d,e
    add hl,de
.search:
    ld a,(hl)
    cp b
    jr nz,.miss
    inc hl
    ld a,(hl)
    cp c
    inc hl
    jr nz,.next
    ld a,($4008)
    ld e,a
    ld a,(hl)
    sub e
    jr nc,.found
.next:
    ld de,4
    add hl,de
    jr .search
.miss:
    or 1
    ret
.found:
    add a,a                     ; clipped scanlines
    ld (skip_rows),a
    inc hl
    ld a,(hl)
    nextreg $56,a
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (image_ptr),de
    ld a,($4008)
    add a,a
    ld (visible),a
    xor a
.pattern:
    ld (pattern_index),a
    ld e,a
    ld a,($400b)
    add a,e
    call $3b07                  ; setpat, 4-bit pattern slot
    ld hl,(image_ptr)
    ld a,(pattern_index)
    rrca
    jr nc,.left
    add hl,128
.left:
    ld a,(pattern_index)
    and 2
    rlca
    rlca
    rlca                        ; 0 or 16 rows into the clipped figure
    ld c,a
    ld a,(skip_rows)
    add a,c
    cp 16
    jr c,.within
    sub 16
    inc h                       ; skip one full pair of source patterns
.within:
    ld d,a
    rlca
    rlca
    rlca
    add hl,a
    ld a,(visible)
    sub c
    cp 16
    jr c,.height
    ld a,16
.height:
    ld e,a
    ld c,$5b
    ld a,16
    sub e
    ld (padding),a
.row:
    dup 8
    outi
    edup
    inc d
    ld a,d
    cp 16
    jr nz,.same_band
    add hl,128                  ; hop over the other horizontal pattern
.same_band:
    dec e
    jr nz,.row
    ld a,(padding)
    or a
    jr z,.done_pattern
    rlca
    rlca
    rlca
    ld b,a
    ld hl,zeroes
    otir
.done_pattern:
    ld a,(pattern_index)
    inc a
    cp 2
    jr c,.pattern
    cp 4
    jr nc,.done
    ld e,a
    ld a,(visible)
    cp 17
    ld a,e
    jp nc,.pattern
.done:
    nextreg $56,0
    xor a
    ret
image_ptr: dw 0
pattern_index: db 0
visible: db 0
padding: db 0
skip_rows: db 0
zeroes: ds 128
clip_index: incbin "clipidx.bin"
clip_entries: incbin "clipframes.bin"
    db $ff
    assert $ <= $5000
    savebin "clipped.bin",$4b90,$-$4b90

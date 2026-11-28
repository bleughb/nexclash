; Attribute-shadow diagnostic. The 48K game normally maps page 4 in slot 4.
; Page 27 stores the original game's 768 colours at offset $1800.
    DEVICE ZXSPECTRUMNEXT
    ORG $386e
start:
    MACRO shadow_hl
    nextreg $54,27
    set 7,h
    res 6,h
    ENDM
    MACRO game_hl
    res 7,h
    set 6,h
    nextreg $54,4
    ENDM

; Reads in the plotter and wipes may use ANY address, including ROM.
; Preserve flags for LD r,(HL). Map the page only for a real attribute.
read_hl:
    push de
    push af
    ld a,h
    cp $58
    jr c,.lower
    cp $5b
    jr nc,.upper
    shadow_hl
    ld e,(hl)
    game_hl
    jr .done
.lower:
    cp $38
    jr c,.plain
    cp $3c
    jr c,.lookup
    jr .plain
.upper:
    cp $cc
    jr c,.plain
.lookup:
    ; Sparse lookup for game code, alt-ROM hooks and the loader register block.
    ; Page directory at $8000, masks at $8100+, saved original bytes at $9700.
    push hl
    ld l,h
    ld h,$80
    nextreg $54,27
    ld a,(hl)
    pop hl
    or a
    jr z,.unmap
    push hl
    ld h,a
    ld a,(hl)
    or a
    jr z,.miss
    ld l,a
    ld h,$97
    ld e,(hl)
    pop hl
    nextreg $54,4
    jr .done
.miss:
    pop hl
.unmap:
    nextreg $54,4
.plain:
    ld e,(hl)
.done:
    pop af
    ld a,e
    pop de
    ret

; A foreground store changes only the shadow. write_both also updates the ULA.
write_both:
    ld (hl),a
write_shadow:
    push af
    ld a,h
    cp $58
    jr c,.other
    cp $5b
    jr nc,.other
    pop af
    shadow_hl
    ld (hl),a
    game_hl
    ret
.other:
    pop af
    ld (hl),a
    ret

; The two register layouts of the generic graphics-word fetch.
gfx_de:
    push af
    call read_hl
    ld d,a
    inc hl
    call read_hl
    ld e,a
    pop af
    jp $cff6
gfx_ad:
    call read_hl
    inc hl
    push af
    call read_hl
    ld d,a
    pop af
    jp $d033

bright:
    call read_hl
    and $40
    jp $d0bd
place:
    call read_hl
    cp 7
    jp $d4f8

; Each row tests bright on the shadow, exactly as the original figure painter.
paint:
    call read_hl
    bit 6,a
    jp nz,$e360
    and $f8
    or d
    call write_shadow
    jp $e360
platform:
    call write_shadow
    inc hl
    call write_shadow
    jp $d1f9

tile:
    push af
    ld a,e
    call write_both
    pop af
    inc hl
    ld ($fff8),hl
    jp $d118
text:
    ex de,hl
    call write_both
    ex de,hl
    pop de
    ld a,c
    jp $e187
; The wipe also walks through SP. Fetch a possible stack operand before any
; temporary PUSH; ordinary stack bytes use that original fetch directly.
wipe_de:
    ld a,(de)
    push af
    ld a,d
    cp $5b
    jr c,.lookup
    cp $cc
    jr nc,.lookup
    pop af
    jr .done
.lookup:
    pop af
    ex de,hl
    call read_hl
    ex de,hl
.done:
    push de
    ld d,a
    jp $e027
wipe_hl:
    ld a,(de)
    and (hl)
    push af
    ld a,h
    cp $5b
    jr c,.lookup
    cp $cc
    jr nc,.lookup
    pop af
    jr .done
.lookup:
    pop af
    push bc
    ld a,(de)
    ld b,a
    call read_hl
    and b
    pop bc
.done:
    ld (de),a
    jp $e8aa

    MACRO fill_cell colour, resume
    push af
    ld a,colour
    call write_both
    pop af
    inc hl
    jp resume
    ENDM
title_fill:
    fill_cell $47,$e893
start_fill:
    fill_cell $47,$e013
wheel_fill:
    ld (hl),d
    ld a,d
    call write_shadow
    inc hl
    jp $e0a4

; Pure scenery effects operate independently on each file, shadow pass last.
    MACRO cycle_ink direction
    ld a,(hl)
    direction a
    and 7
    ld e,a
    ld a,(hl)
    and $f8
    or e
    ld (hl),a
    ENDM
cycle_down:
    cycle_ink dec
    shadow_hl
    cycle_ink dec
    game_hl
    jp $d9fe
cycle_up:
    cycle_ink inc
    shadow_hl
    cycle_ink inc
    game_hl
    jp $e0bf

    MACRO xor_cell mask,resume
    ld a,(hl)
    xor mask
    ld (hl),a
    shadow_hl
    ld a,(hl)
    xor mask
    ld (hl),a
    game_hl
    jp resume
    ENDM
heart:
    xor_cell $42,$d5db
flash:
    xor_cell $55,$dd30

; Known fixed HUD destinations. The original source of the LDIR is in slot 5.
hud_copy:
    push hl
    push de
    push bc
    ldir
    pop bc
    pop de
    pop hl
    nextreg $54,27
    set 7,d
    res 6,d
    ldir
    res 7,d
    set 6,d
    nextreg $54,4
    ret

    MACRO hud_fill resume
.loop:
    ld (hl),d
    shadow_hl
    ld (hl),d
    game_hl
    inc hl
    djnz .loop
    jp resume
    ENDM
hud_left:
    hud_fill $eb8d
hud_right:
    hud_fill $eb95

    MACRO hud_zero
    ld (hl),0
    shadow_hl
    ld (hl),0
    game_hl
    ENDM
hud_clear:
    ld hl,$5aa0
    hud_zero
    ld de,32
    add hl,de
    hud_zero
    dec hl
    hud_zero
    add hl,de
    hud_zero
    ret
end_colour:
    call write_both
    inc hl
    inc de
    jp $f214
; A frame counter can index any 48K memory, even when a recording does not
; happen to sample $5800-$5aff. Use the same virtual read for those callers.
random_xor:
    push bc
    ld b,a
    call read_hl
    xor b
    pop bc
    cp 10
    jp $d1a2
random_direction:
    call read_hl
    and 3
    jp $d524
random_rise:
    call read_hl
    cp 10
    jp $f16d
; E290's interleaved row plotter has the same two graphics-word fetches as CFBB.
row_de:
    push af
    call read_hl
    ld d,a
    inc hl
    call read_hl
    ld e,a
    pop af
    jp $e312
row_ad:
    call read_hl
    inc hl
    push af
    call read_hl
    ld d,a
    pop af
    jp $e348
final_fill:
    fill_cell 7,$dd6f
finish:
    ASSERT finish+20 < $3d00
    SAVEBIN "metabolis_rom.bin",start,finish-start

; Cobra Enhanced colours: Layer 2 scenery, the tilemap ground and the painted instrument panel (page 42 at
; 0xC000). Built by nexclash/cobra_enhanced.py with the stage palettes, maps and HUD palette it writes beside it.
    device zxspectrumnext
    org $c000
    jp map_entry
    jp ground_entry
    jp stars_entry
    jp refresh_hud
; All three hooks run in Cobra's DI draw pass. Stack remains in original RAM.
    macro save
    push af
    push bc
    push de
    push hl
    push ix
    ld bc,$243b
    ld a,7
    out (c),a
    inc b
    in a,(c)
    and 3
    ld (speed),a
    nextreg 7,3
    endm
leave:
    nextreg $52,10
    nextreg $55,5
    nextreg $57,1
    ld a,(speed)
    nextreg 7,a
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ret

map_entry:
    save
    call erase_stars
    ld a,($fcdd)
    ld b,a
    ld a,(stage)
    cp b
    call nz,init_stage
    ld a,($8bf2)
    ld hl,$aef0
    bit 7,a
    jr z,.even
    inc hl
.even:
    ld a,(hl)
    and $fe
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,-224
    add hl,de
    ld a,($89fe)
    add a,a
    ld e,a
    ld d,0
    or a
    sbc hl,de
    ld a,h
    and 7
    ld h,a
    ld (world),hl
    ld a,l
    and $f8
    ld l,a
    ld (aligned),hl
    ld de,(last)
    or a
    sbc hl,de
    jr z,.ready
    ld a,h
    and 7
    ld h,a
    ld a,l
    cp 8
    jr nz,.back
    ld a,h
    or a
    jr nz,.refill
    ld hl,(aligned)
    ld de,248
    add hl,de
    call stripe
    jr .ready
.back:
    ld de,2040
    or a
    sbc hl,de
    ld hl,(aligned)
    jr nz,.refill
    call stripe
    jr .ready
.refill:
    ld hl,(aligned)
    ld b,32
.loop:
    push bc
    push hl
    call stripe
    pop hl
    ld de,8
    add hl,de
    pop bc
    djnz .loop
.ready:
    ld hl,(aligned)
    ld (last),hl
    ld a,(world)
    nextreg $16,a
    ld a,(stage)
    cp 2
    call z,cycle_ribs
    nextreg $55,5
    nextreg $57,1
    nextreg $52,10
    call hud_update
    nextreg $6b,$81
    nextreg $69,$80
    jp leave

; Write one eight-pixel stripe at its circular screen position. The world map
; stores 16 (tile in page, physical page) pairs per stripe.
stripe:
    ld a,l
    ld (dstx),a
    add hl,hl
    add hl,hl
    ld a,h
    and $1f
    or $e0
    ld h,a
    push hl
    pop ix
    ld a,(map_page)
    nextreg $57,a
    ld c,0
.tile:
    ld a,c
    rrca
    rrca
    and 3
    add a,78
    nextreg $52,a
    ld a,(ix+1)
    nextreg $55,a
    ld a,(ix)
    rrca
    rrca
    ld l,a
    and $3f
    or $a0
    ld h,a
    ld a,l
    and $c0
    ld l,a
    ld a,c
    and 3
    rlca
    rlca
    rlca
    or $40
    ld d,a
    ld a,(dstx)
    ld e,a
    ld b,8
.column:
    rept 8
    ldws
    endr
    ld a,d
    sub 8
    ld d,a
    inc e
    djnz .column
    inc ix
    inc ix
    inc c
    ld a,c
    cp 16
    jr nz,.tile
    ret

init_stage:
    ld a,b
    ld (stage),a
    ld e,a
    ld d,0
    ld hl,map_pages
    add hl,de
    ld a,(hl)
    ld (map_page),a
    ld hl,stage_pals
    add hl,de
    add hl,de
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    ld b,(hl)
    inc hl
    nextreg $43,$10
    nextreg $40,0
    call upload_palette
    nextreg $40,254
    nextreg $44,$e3             ; global transparency lets the ULA star show through
    nextreg $44,0
    nextreg $43,$20
    nextreg $40,0
    ld hl,sprite_pal
    ld b,16
    call upload_palette
    nextreg $12,39
    nextreg $70,0
    nextreg $17,0
    nextreg $1c,1
    nextreg $18,24
    nextreg $18,239
    nextreg $18,0
    nextreg $18,127
    ; In bank 7, patterns 0..47 are all four fine phases of the ground.
    ; 48..209 hold the fixed HUD. Only rows 20..27 of the map are visible.
    ld a,(map_page)
    inc a
    nextreg $57,a
    nextreg $52,14
    ld hl,$e000
    ld de,$4000
    ld bc,1536
    ldir
    ld b,16
    nextreg $43,$30
    nextreg $40,0
    call upload_palette
    ld hl,hud_pal
    ld b,15
    nextreg $40,16
    call upload_palette
    ld hl,$5400+22*80+7*2       ; ULA x24 = tilemap column 7
    ld de,48                    ; E tile number
    ld c,6
.hrow:
    ld b,27
.hcell:
    ld (hl),e
    inc hl
    ld (hl),$10                 ; HUD palette 1
    inc hl
    inc e
    djnz .hcell
    add hl,26                   ; (40 - 27) * 2
    dec c
    jr nz,.hrow
    nextreg $57,1
    nextreg $52,10
    nextreg $6c,0
    nextreg $6e,$94
    nextreg $6f,$80
    nextreg $4c,15
    nextreg $1c,8
    nextreg $1b,28
    nextreg $1b,135
    nextreg $1b,160
    nextreg $1b,223
    nextreg $2f,0
    nextreg $30,0
    nextreg $31,0
    ld a,255
    ld (old_phase),a
    ld (old_weapon),a
    ld hl,$5555                  ; neither a stripe boundary nor a neighbour
    ld (last),hl
    ret

upload_palette:
    ld a,(hl)
    inc hl
    nextreg $44,a
    ld a,(hl)
    inc hl
    nextreg $44,a
    djnz upload_palette
    ret

cycle_ribs:
    ld a,($8bfe)
    cp $ff
    ret z
    ld b,0
.find:
    rlca
    jr nc,.found
    inc b
    jr .find
.found:
    ld a,(world)
    add a,b
    neg
    and 7
    add a,a
    ld e,a
    ld d,0
    ld hl,ribs
    add hl,de
    nextreg $43,$10
    nextreg $40,240
    ld b,8
    jp upload_palette

ground_entry:
    push af
    push bc
    ld a,($9d91)                ; last PUSH selects one of three 16-pixel groups
    ld b,0
    cp $c5
    jr z,.group
    ld b,16
    cp $d5
    jr z,.group
    ld b,32
.group:
    ld a,($8bfb)
    add a,a
    ld c,a
    ld a,b
    add a,8                     ; x=24 relative to the game origin x=16
    sub c
    jr nc,.positive
    add a,48
.positive:
    cp 48
    jr c,.phase
    sub 48
.phase:
    ld c,a
    ld a,(old_phase)
    cp c
    jr z,.done
    ld a,c
    ld (old_phase),a
    ; 108 bytes per fine/coarse combination. The HUD map stays stationary.
    push de
    push hl
    ld bc,$243b
    ld a,7
    out (c),a
    inc b
    in a,(c)
    and 3
    ld (.clock+3),a
    nextreg 7,3
    ld a,(old_phase)
    ld d,a
    ld e,54
    mul d,e
    ld hl,$e620
    add hl,de
    ld a,(map_page)
    inc a
    nextreg $57,a
    nextreg $52,14
    ld de,$5400+20*80+14
    ld bc,54
    ldir
    ld de,$5400+21*80+14
    ld bc,54
    ldir
    nextreg $52,10
    nextreg $57,1
.clock: nextreg 7,0              ; speed: inside the hook: operand patched with the caller's speed at line 357, so the exit gives it back
    pop hl
    pop de
.done:
    pop bc
    pop af
    ret

; Preserve the byte under each live star so scrolling past it leaves the painting intact.
erase_stars:
    ld a,(star_count)
    or a
    ret z
    ld b,a
    dec a
    add a,a
    add a,a
    ld ix,star_save
    ld e,a
    ld d,0
    add ix,de
.erase:
    ld a,(ix+0)
    nextreg $52,a
    ld l,(ix+1)
    ld h,(ix+2)
    ld a,(ix+3)
    ld (hl),a
    ld de,-4
    add ix,de
    djnz .erase
    xor a
    ld (star_count),a
    nextreg $52,10
    ret

stars_entry:
    save
    ld a,(stage)
    or a
    jp nz,leave
    ld a,($a04c)
    or a
    jp z,leave
    ld c,0
.bit:
    rlca
    jr c,.bit_done
    inc c
    jr .bit
.bit_done:
    ld ix,$8c47
    ld b,8
.next:
    ld e,(ix+0)
    ld d,(ix+1)
    inc ix
    inc ix
    ld a,(de)
    inc a
    jr nz,.skip
    inc d
    ld a,($a04c)
    cpl
    ld h,a
    ld a,(de)
    cp h
    jr nz,.skip
    ld a,d
    and $18
    rlca
    rlca
    rlca
    ld h,a
    ld a,e
    and $e0
    rrca
    rrca
    or h
    ld h,a
    ld a,d
    and 7
    or h
    cp 128
    jr nc,.skip
    ld h,a                       ; y
    ld a,e
    rlca
    rlca
    rlca
    and $f8
    add a,c
    cp 24
    jr c,.skip
    cp 240
    jr nc,.skip
    ld e,a
    ld a,(world)
    add a,e
    ld l,a
    push bc
    ld a,h
    rlca
    rlca
    rlca
    and 3
    add a,78
    nextreg $52,a
    ld c,a
    ld a,h
    and 31
    or $40
    ld h,a
    ld a,(star_count)
    inc a
    ld (star_count),a
    dec a
    add a,a
    add a,a
    ld de,star_save
    add de,a
    ld a,c
    ld (de),a
    inc de
    ld a,l
    ld (de),a
    inc de
    ld a,h
    ld (de),a
    inc de
    ld a,(hl)
    ld (de),a
    ld (hl),254                  ; expose this ULA pixel
    nextreg $52,10
    pop bc
.skip:
    dec b
    jp nz,.next
    jp leave

refresh_hud:
    save
    ld a,255                    ; picking up the same weapon refills the duck
    ld (old_weapon),a
    call hud_update
    jp leave

    include "cobra_enhanced_hud.asm"
hud_pal: incbin "hudpal.bin"
old_phase: db 255
speed: db 0
stage: db 255
map_page: db 0
world: dw 0
aligned: dw 0
last: dw $5555
dstx: db 0
star_count: db 0
star_save: ds 32
    include "maps.inc"
stage_pals: dw city,country,factory
city: incbin "stage0.bin"
country: incbin "stage1.bin"
factory: incbin "stage2.bin"
sprite_pal: incbin "palette.bin"
ribs: incbin "stripes.bin"
    savebin "display.bin",$c000,$-$c000

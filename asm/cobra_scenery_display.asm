; Cobra Painted scenery (1.5): each stage's painting on Layer 2 and its ground on the tilemap's rows 20-21 (page 43 at
; 0xC000). Built by nexclash/cobra_enhanced.py. The paintings are not in the .nex: at each round start the stage's
; entry is read from the .nxb beside the patch (the reader's page 44, asm/cobra_nxb.asm) into the stage pages 46-51
; (STAGE_PAGE: the map, the ground with the stage's palettes, the tiles), unless they hold it already. s_scen (bank 2)
; is 1 while they hold this round's stage; otherwise this page does nothing and the game shows its own scenery.
; Enhanced colours' panel shares the tilemap (rows 22-27): the clip window shows the rows of the options that are on.
    device zxspectrumnext
    INCLUDE "bridge.inc"        ; e_cfg, s_scen (nexclash/cobra_enhanced.py writes it from the bridge's symbols)
    INCLUDE "reader.inc"        ; nxb_run, pk_tstack, pk_held (from the reader page's symbols)
STAGE_PAGE equ 46               ; the stage pages: map, ground (palettes at 0x1800, 0x1A00), tiles
READER_PAGE equ 44
    org $c000
    jp s_frame                  ; 0xC000: before DrawStars, once a game update (interrupts off)
    jp ground_entry             ; 0xC003: after PushGroundGraphics (interrupts off)
    jp stars_entry              ; 0xC006: after DrawStars (interrupts off)
    jp s_round                  ; 0xC009: a round's start, before SetupRound (the bridge turned interrupts off)
    jp s_capture                ; 0xC00C: BuildScrollCode's ground x (interrupts off)
; Stack remains in original RAM (slot 3).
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

; A round's start: Layer 2 and the tilemap off for the text screens; the round's stage from the .nxb into the stage
; pages, if the pages do not hold it (the reader reads it at most once a session: a failed entry is not read again).
s_round:
    save
    nextreg $69,0
    nextreg $6b,0
    ld a,($fcdd)                ; RoundNumber: 0 City, 1 Country, 2 Factory (slot 7 holds the game's page here)
    ld e,a
    ld d,0
    ld (gsp),sp
    nextreg $57,READER_PAGE
    ld sp,pk_tstack
    call nxb_run                ; gives back every register, the speed, slots 4 to 6
    ld sp,(gsp)
    ld a,(pk_held)              ; the stage the pages hold now (255: none)
    ld b,a
    nextreg $57,1
    ld a,($fcdd)
    cp b
    ld a,0
    jr nz,.scen
    inc a
.scen:
    ld (s_scen),a
    jp leave

s_capture:                      ; HL = ($8BF6), loaded by the bridge; everything else kept
    push af
    ld a,l
    cp $92
    jr z,.odd
    cp $60
    jr nz,.done
    ld a,($89fd)
    ld (cap),a
    jr .done
.odd:
    ld a,($89fd)
    ld (cap+1),a
.done:
    pop af
    ret

s_frame:
    save
    ld a,(s_scen)
    or a
    jp z,leave                  ; no picture for this stage: the game's own scenery
    call erase_stars
    ld a,($fcdd)
    ld b,a
    ld a,(stage)
    cp b
    call nz,init_stage
    ld a,($8bf2)
    ld hl,cap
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
    nextreg $57,STAGE_PAGE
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

; A new stage in the pages (or the first): its palette and Layer 2, its ground's tiles and palette on the tilemap.
init_stage:
    ld a,b
    ld (stage),a
    nextreg $57,STAGE_PAGE+1    ; the ground page: its patterns, its palette, then the stage's palettes
    ld hl,$f800                 ; the stage's palette: its count, then the colours
    ld b,(hl)
    inc hl
    nextreg $43,$10
    nextreg $40,0
    call upload_palette
    nextreg $40,254
    nextreg $44,$e3             ; global transparency lets the ULA star show through
    nextreg $44,0
    nextreg $12,39
    nextreg $70,0
    nextreg $17,0
    nextreg $1c,1
    nextreg $18,24
    nextreg $18,239
    nextreg $18,0
    nextreg $18,127
    ; In bank 7, patterns 0..47 are all four fine phases of the ground (Enhanced colours' panel: 48 on).
    nextreg $52,14
    ld hl,$e000
    ld de,$4000
    ld bc,1536
    ldir
    ld b,16
    nextreg $43,$30
    nextreg $40,0
    call upload_palette         ; HL = $E600: the ground's palette
    nextreg $57,1
    nextreg $52,10
    nextreg $6c,0
    nextreg $6e,$94
    nextreg $6f,$80
    nextreg $4c,15
    ld a,(e_cfg)                ; Enhanced colours' panel (rows 22-27) shows too in a build that has it
    or a
    ld a,175
    jr z,.clip
    ld a,223
.clip:
    nextreg $1c,8
    nextreg $1b,28
    nextreg $1b,135
    nextreg $1b,160
    nextreg $1b,a
    nextreg $2f,0
    nextreg $30,0
    nextreg $31,0
    ld a,255
    ld (old_phase),a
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
    nextreg $57,STAGE_PAGE+1    ; the stripe's eight colours, twice, at 0x1A00 of the ground page
    ld hl,$fa00
    add hl,de
    nextreg $43,$10
    nextreg $40,240
    ld b,8
    jp upload_palette

ground_entry:
    push af
    push bc
    ld a,(s_scen)
    or a
    jr z,.done                  ; no picture for this stage: the game's own ground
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
    ; 108 bytes per fine/coarse combination. The panel's rows stay as they are.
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
    nextreg $57,STAGE_PAGE+1
    nextreg $52,14
    ld de,$5400+20*80+14
    ld bc,54
    ldir
    ld de,$5400+21*80+14
    ld bc,54
    ldir
    nextreg $52,10
    nextreg $57,1
.clock: nextreg 7,0              ; speed: inside the hook: operand patched with the caller's speed above, so the exit gives it back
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
    ld a,(s_scen)
    or a
    jp z,leave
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

old_phase: db 255
speed: db 0
stage: db 255
world: dw 0
aligned: dw 0
last: dw $5555
dstx: db 0
cap: dw 0                       ; the ground x BuildScrollCode had for the even and odd scroll code
gsp: dw 0                       ; s_round: the game's SP while the reader runs
star_count: db 0
star_save: ds 32
    savebin "scenery.bin",$c000,$-$c000

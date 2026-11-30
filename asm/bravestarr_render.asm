; Extension to the original packed-start trainer installer, assembled independently.
    DEVICE ZXSPECTRUMNEXT
    ORG $2201
projectiles equ $2200
install_projectiles:
    push ix
    nextreg 7,3
    nextreg $4b,0
    nextreg $43,$20          ; first sprite palette, incrementing
    nextreg $40,1
    nextreg $41,0            ; all four original projectile shapes use black ink
    ld bc,$303b
    xor a
    out (c),a                ; select pattern 0, then upload four 256-byte patterns
    ld ix,$c788
    ld h,4
.pattern:
    ld l,8
.row:
    ld d,(ix)
    inc ix
    ld e,8
.pixel:
    xor a
    sla d
    adc a,0
    out ($5b),a
    dec e
    jr nz,.pixel
    xor a
    ld e,8
.pad:
    out ($5b),a
    dec e
    jr nz,.pad
    dec l
    jr nz,.row
    ld e,128
.bottom:
    out ($5b),a
    dec e
    jr nz,.bottom
    ld de,8                  ; next source at 16-byte stride
    add ix,de
    dec h
    jr nz,.pattern
    ld b,128
    xor a
.hide:
    nextreg $34,a
    nextreg $38,0
    inc a
    djnz .hide
    nextreg $1c,2
    nextreg $19,0
    nextreg $19,255
    nextreg $19,64
    nextreg $19,175
    ld a,(projectiles)
    cp 2
    jp z,install_figures
    ld hl,gate_source
    ld de,gate
    ld bc,gate_end-gate_source
    ldir
    ld hl,gate
    ld ($ca0b),hl            ; original CALL to the display copy after HALT
    nextreg 7,0
    pop ix
    ret

gate equ $5b80
gate_source:
    di
    nextreg $51,21
    jp draw_projectiles
gate_exit:
    nextreg $51,$ff
    ei                       ; this caller just resumed from HALT
    ret                      ; native copy already completed at full hook speed
gate_end:

draw_projectiles:
    ld (saved_sp+1),sp
    ld sp,$3f80
    push af
    push bc
    ld a,r                   ; 11 fetches since the original CALL returned control
    ld b,a
    sub 18                   ; those 11 plus the seven exit fetches
    and $7f
    bit 7,b
    jr z,.low
    or $80
.low:
    ld (saved_r+1),a
    push de
    push ix
    nextreg 7,3
    ld ix,$eeee
    ld b,0
.slot:
    ld a,b
    nextreg $34,a
    bit 7,(ix)
    jr z,.off
    ld a,(ix+2)
    and $fc                  ; the plotter floors X to a byte before doubling
    cp 16
    jr c,.off
    cp 144
    jr nc,.off
    add a,a
    nextreg $35,a
    ld a,0
    rla
    nextreg $37,a
    ld a,(ix+3)
    cp 112
    jr nc,.off
    add a,96
    nextreg $36,a
    ld a,b
    and 3
    or $80
    jr .visibility
.off:
    xor a
.visibility:
    nextreg $38,a
    ld de,9
    add ix,de
    inc b
    ld a,b
    cp 16
    jr nz,.slot
    nextreg $15,1
    pop ix
    pop de
    pop bc
    pop af
    ld sp,(saved_sp+1)
    ; The original caller's stack remains in game RAM. Enable its music interrupt
    ; during the native copy and the time it normally spends transferring 4032 bytes.
    ei
    call $f7d8
    nextreg 7,0
    di
    ld (saved_sp+1),sp
    ld sp,$3f80
    push af
    push bc
    ei
    ld bc,2750
.delay:
    dec bc
    ld a,b
    or c
    jr nz,.delay
    di
    pop bc
saved_r:
    ld a,0
    ld r,a
    pop af
saved_sp:
    ld sp,0
    jp gate+(gate_exit-gate_source)
    INCLUDE "bravestarr_figures.asm"
    SAVEBIN "bravestarr_render.bin",install_projectiles,$-install_projectiles

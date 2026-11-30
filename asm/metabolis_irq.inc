; EC6D is the IM2 game clock call, after the original handler saved
; AF, HL, BC, IX and DE. Slot 3 is always RAM page 11 in the live game.
; Use it for this short dispatcher and leave the interrupted stack intact.
    ORG $6000
irq_page:
    ds 256,0
irq_clock:
    ld (irq_sp),sp
    ld hl,12
    add hl,sp                 ; saved interrupt PC above CALL and five pushes
    ld a,h
    cp $5b
    jp c,.clock               ; renderer has its private stack
    cp $61
    jp nc,.clock
    cp $60
    jr c,.read
    ; Read the hidden game stack through a temporary alias. Slot 6
    ; normally holds page zero for this 48K game, including all hooks.
    nextreg $56,11
    set 7,h
    res 5,h
.read:
    ld e,(hl)
    inc hl
    ld d,(hl)
    nextreg $56,0
    ld a,d
    cp $c0
    jr c,.clock               ; ROM gateway or an incomplete publication
    ld hl,irq_waits
.wait:
    ld a,(hl)
    inc hl
    or a
    jr z,.sample
    cp d
    jr nz,.next
    ld a,(hl)
    cp e
    jr z,.clock
.next:
    inc hl
    jr .wait
.sample:
    ; E086 rolls the whole screen before the wheel fill. There are no
    ; figure publications during the roll. Restore the native clock once.
    ld a,d
    cp $e0
    jr nz,.render
    ld a,e
    cp $86
    jr c,.render
    cp $99
    jr nc,.render
    ld a,$6d
    ld ($ecf4),a
    jr .clock
.render:
    ld sp,irq_stack
    push iy
    ; Native PC and game stack. No register-select/data pair is in flight.
    ld bc,$243b
    ld a,$54
    out (c),a
    inc b
    in a,(c)
    push af
    dec b
    ld a,$55
    out (c),a
    inc b
    in a,(c)
    push af
    HLIB_SPEED_IN irq_speed
    nextreg $54,39
    call mask_frame
    HLIB_SPEED_OUT irq_speed
    pop af
    nextreg $55,a
    pop af
    nextreg $54,a
    pop iy
    ld sp,(irq_sp)
.clock:
    ld hl,($5c78)
    inc hl
    ld ($5c78),hl
    jp $dd2f                  ; NEXTREG $53,11 / RET from EC6D
irq_waits:
    db $d3,$d2,$da,$f7,$dd,$2b,$dd,$2c,0
irq_speed: db 0
irq_sp: dw 0
    ds 256,0
irq_stack:

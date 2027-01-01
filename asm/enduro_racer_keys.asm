; Enduro Racer: the pad and the pause. INCLUDEd by enduro_racer_hooks.asm and enduro_racer_painted.asm.
; ---- the controls. D as the game's own routine leaves it, and the pad's directions and button; its Start is the pause
h_keys: call SITE_KEYS_READ
        call menu_keys
        jr nz,.pad
        res 5,d
.pad:   in a,(0x1F)
        rra
        jr nc,.l
        set 3,d
.l:     rra
        jr nc,.d
        set 2,d
.d:     rra
        jr nc,.u
        set 1,d
.u:     rra
        jr nc,.f
        set 0,d
.f:     rra
        jr nc,.s
        set 4,d
.s:     bit 2,a                                 ; bit 7 of the port
        ret z
        set 5,d
        ret
menu_keys:                                      ; Z: G and H are both down
        ld a,0xBF
        in a,(0xFE)
        and 0x10
        ret nz
        ld a,0xFD
        in a,(0xFE)
        and 0x10
        ret
; the game's wait at 0x8548 again, with the pad read in every mode, and G and H looked for
h_pause:
        call menu_keys
        ret z
        call .look
        jr nz,h_pause
.up:    call menu_keys
        ret z
        call .look
        jr z,.up
        ret
.look:  ld bc,0x9A13                            ; not-address: the game's own count for the delay. Z when nothing is pressed
        call SITE_LOCAL_KEYS_DELAY
        call SITE_LOCAL_KEYS_SCAN
        inc a
        ret nz
        in a,(0x1F)
        and 0x1F
        ret

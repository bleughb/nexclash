; ZX0 "standard" decoder, v2 format, by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0). HL = packed data, DE = where to unpack it. AF, BC, DE, HL lost;
; 4 bytes of stack. The same bytes as the copies in super_tank_simulator_hooks.asm and stock_car_3d_hooks.asm.
dzx0:   ld bc,0xFFFF
        push bc
        inc bc
        ld a,0x80
.lit:   call .elias
        ldir
        add a,a
        jr c,.new
        call .elias
.copy:  ex (sp),hl
        push hl
        add hl,de
        ldir
        pop hl
        ex (sp),hl
        add a,a
        jr nc,.lit
.new:   pop bc
        ld c,0xFE
        call .loop
        inc c
        ret z
        ld b,c
        ld c,(hl)
        inc hl
        rr b
        rr c
        push bc
        ld bc,1
        call nc,.back
        inc bc
        jr .copy
.elias: inc c
.loop:  add a,a
        jr nz,.skip
        ld a,(hl)
        inc hl
        rla
.skip:  ret c
.back:  add a,a
        rl c
        rl b
        jr .loop

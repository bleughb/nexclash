; An ordinary IM 1 has no display work when the last picture is current or
; a producer still owns it. Use the original keyboard code at turbo. The
; padding includes the interrupt acknowledge at the interrupted clock.
irq_non_tone:
        ld de,irq_locked_pad
        ld a,(locked)
        or a
        jr nz,.pad
        ld a,(refresh)
        or a
        jp nz,dirty_irq
        ld de,irq_clean_pad
.pad:   ld hl,9                  ; AF saved by irq before mapping the work bank
        add hl,sp
        ld a,(hl)
        ld l,a
        ld h,0
        add hl,hl
        add a,l
        ld l,a
        add hl,de
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
.loop:  nop
        nop
        nop
        nop
        djnz .loop
        ex de,hl
        jp (hl)
        ds 29,0
irq_pad_end:
        ret
irq_locked_pad:
        db 115
        dw irq_pad_end-28
        db 147
        dw irq_pad_end-13
        db 161
        dw irq_pad_end-20
        db 170
        dw irq_pad_end-9
irq_clean_pad:
        db 110
        dw irq_pad_end-27
        db 142
        dw irq_pad_end-12
        db 156
        dw irq_pad_end-19
        db 165
        dw irq_pad_end-8

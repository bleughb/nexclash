; Bank 7 holds the deadline loop, its private stack and the raster sampler.
        ORG $bb00
bank_start:
        nextreg 7,3
        ld bc,$193b
        ld a,$57
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,7
        out (c),a
        xor a
        out (c),a
        ret
bank_read:
        ld bc,$193b
        in a,(c)
        push af
        dec b
        ld hl,0
        ld d,h
bank_sample:
        in e,(c)
        add hl,de
        ld a,e
        inc hl
        DUP 15
        in e,(c)
        add hl,de
        jp $+3
        EDUP
        ld e,a
        ld a,l
        neg
        inc a
        and 15
        ld d,a
        ld a,e
        neg
        ld e,a
        swapnib
        and $f0
        or d
        ld l,a
        ld a,e
        swapnib
        and 15
        ld h,a
        inc b
        in c,(c)
        ld a,e
        rlca
        sbc a,a
        ld d,a
        pop af
        xor c
        and d
        xor c
        neg
        ld d,a
        swapnib
        and $f0
        or h
        ld h,a
        ld a,d
        swapnib
        and 15
bank_result:
        ret
bank_delay:
        push bc
        ld a,l
        and 63
        ld e,a
        add hl,hl
        add hl,hl
        ld b,h
        inc b
        jr .test
.burn:  DUP 10
        nop
        EDUP
        add hl,de
.test:  djnz .burn             ; 40+11+13
        ld a,e
        rrca
        rrca
        and 15
        cpl
        add a,17
        ld (.jump+1),a
        ld a,e
        and 3
        ld hl,.tails
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        scf
        jp (hl)
.tails: nop
        jp .jump
        ret nc
        jp .jump
        inc de
        jp .jump
        ld e,(hl)
        jp .jump
.jump:  jr $
        DUP 16
        nop
        EDUP
        pop bc
        ret

bank_due: ds 3
bank_wait:
        ld (bank_sp+1),sp
        ld sp,$bff0
.loop:  call bank_read
        ex de,hl
        ld b,a
        ld hl,(bank_due)
        or a
        sbc hl,de
        ld a,(bank_due+2)
        sbc a,b
        jr c,bank_short
        or a
        jr nz,.loop
        ld a,h
        cp 24
        jr nc,.loop
        call bank_delay
.done:
bank_sp:ld sp,0
        nextreg 7,2
        ret

; Complete a deadline when the last coarse sample falls inside its short tail.
bank_short:
        ; HL is deadline minus sampled time. The read and the return path
        ; leave 265 ticks from this branch even when the sample is late.
        ; Dispatch costs 106 ticks including the shortest tail and final JP.
        ld de,159
        add hl,de
        jr nc,bank_sp
        add hl,hl
        ld de,.jumps
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        scf
        jp (hl)
.jumps: DUP 159, ticks
        dw .tail0+(ticks&3)*(.tail1-.tail0)-(ticks>>2)
        EDUP
        DUP 39
        nop
        EDUP
.tail0: nop
        jp bank_sp
        DUP 39
        nop
        EDUP
.tail1: ret nc
        jp bank_sp
        DUP 39
        nop
        EDUP
        inc de
        jp bank_sp
        DUP 39
        nop
        EDUP
        ld a,(hl)
        jp bank_sp

; Sample successive raster lines to locate the edge to one master tick.
bank_scroll:
        ld (beam_sp+1),sp
        ld sp,$bfde
        call bank_start
        ld bc,$243b
        ld a,$1f
        out (c),a
        inc b
        in d,(c)
        ld hl,0
.coarse:inc hl
        in a,(c)
        cp d
        jp z,.coarse
        ld (sample_count),hl
        ld (sample_line),a
        ld d,a
        ld e,0
        exx
        IFDEF HYSTERIA_128
        ld b,132
        ELSE
        ld b,129
        ENDIF
        djnz $
        exx
        IFNDEF HYSTERIA_128
        or 0
        ENDIF
        DUP 4
        nop
        EDUP
        in a,(c)
        cp d
        jr z,.later4
        set 4,e
        DUP 4
        nop
        EDUP
        jp .join4
.later4:
        or 0
        inc hl
        DUP 8
        nop
        EDUP
.join4:
        inc d
        exx
        IFDEF HYSTERIA_128
        ld b,133
        ELSE
        ld b,130
        ENDIF
        djnz $
        exx
        IFNDEF HYSTERIA_128
        or 0
        ENDIF
        DUP 4
        nop
        EDUP
        in a,(c)
        cp d
        jr z,.later3
        set 3,e
        DUP 4
        nop
        EDUP
        jp .join3
.later3:
        or 0
        inc hl
        DUP 6
        nop
        EDUP
.join3:
        inc d
        exx
        IFDEF HYSTERIA_128
        ld b,133
        ELSE
        ld b,130
        ENDIF
        djnz $
        exx
        IFNDEF HYSTERIA_128
        or 0
        ENDIF
        DUP 5
        nop
        EDUP
        in a,(c)
        cp d
        jr z,.later2
        set 2,e
        DUP 4
        nop
        EDUP
        jp .join2
.later2:
        or 0
        inc hl
        DUP 5
        nop
        EDUP
.join2:
        inc d
        exx
        IFDEF HYSTERIA_128
        ld b,133
        ELSE
        ld b,131
        ENDIF
        djnz $
        exx
        IFDEF HYSTERIA_128
        inc hl
        ENDIF
        DUP 4
        nop
        EDUP
        in a,(c)
        cp d
        jr z,.later1
        set 1,e
        DUP 4
        nop
        EDUP
        jp .join1
.later1:
        or 0
        DUP 6
        nop
        EDUP
.join1:
        inc d
        exx
        IFDEF HYSTERIA_128
        ld b,133
        ELSE
        ld b,131
        ENDIF
        djnz $
        exx
        or 0
        IFDEF HYSTERIA_128
        DUP 4
        nop
        EDUP
        ELSE
        inc hl
        nop
        ENDIF
        in a,(c)
        cp d
        jr z,.later0
        set 0,e
.later0:

        ld a,(sample_line)
        add a,8
        ld d,a
        ld a,e
        IFDEF HYSTERIA_128
        ld e,228
        ELSE
        ld e,224
        ENDIF
        mul d,e
        push de
        ld hl,(sample_count)
        DUP 5
        add hl,hl
        EDUP
        ld de,1916
        add hl,de
        ld e,a
        ld d,0
        or a
        sbc hl,de
        DUP 3
        srl h
        rr l
        EDUP
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ld (sample_phase),hl
beam_sp:ld sp,0
        ret
sample_phase: dw 0
sample_count: dw 0
sample_line: db 0
bank_capture:
        ld (capture_sp+1),sp
        ld sp,$bfde
        nextreg 7,3
        call bank_read
capture_sp:ld sp,0
        ret
bank_end:
        ASSERT bank_end < $bfc0

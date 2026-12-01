; Estimate the stock draw duration for the experimental cached renderer.
; HL counts elapsed raster lines. Reconcile that with the CTC low byte, remove
; the capture hooks, and account for the stock ULA stalls during active video.
        ; One 48K scanline has seven 256-master-tick CTC periods.
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        pop de
        or a
        sbc hl,de
        ld a,(ctc_delta)
        sub l
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        add hl,de
        ld (nominal),hl
        ; Nominal Z80 time in sixteenths of a scanline. One 256-master-tick
        ; timer period at 14 MHz represents 128 original Z80 T states.
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        pop de
        add hl,de
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        add hl,de
        ; Each capture adds 315 nominal T, or 22.5 sixteenths. A record
        ; is twelve bytes, so that is 1.875 sixteenths per byte.
        ld de,(event_bytes)
        or a
        sbc hl,de
        sbc hl,de
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        add hl,de
        push hl
        ; Estimate how many active scanlines the stock renderer crosses.
        ; A busy ULA adds stalls only during those portions of its draw.
        ld de,500
        add hl,de
        ld b,4
.lines: srl h
        rr l
        djnz .lines
        push hl
        ld hl,(HLIB_V_PACE+4)
        ld b,4
.debt:  srl h
        rr l
        djnz .debt
        ex de,hl
        ld hl,(origin)
        or a
        sbc hl,de
        jr nc,.start
        ld de,312
        add hl,de
.start: push hl
        call paper
        pop bc
        ex (sp),hl
        add hl,bc
        call paper
        pop de
        or a
        sbc hl,de
        pop de
        add hl,de
        ; Fixed road and capture overhead measured against the native draw.
        ld a,d
        srl a
        ld e,a
        ld d,0
        DUP 6
        or a
        sbc hl,de
        EDUP
        ld a,($9709)
        ld e,a
        or a
        sbc hl,de
        srl e
        srl e
        add hl,de
        ld de,230
        add hl,de

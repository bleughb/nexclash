; 48K PAL draw timing. MMU page 31, mapped in slot 1 or 4 as marked.
; The builder fills the four page directories from the native ULA bus schedule.
paper_holds: dw 0
sky_phase: dw 0
phase_retail EQU $2000+($-$8000)
        ; DMA sampled the low byte at four master clocks per read.
        ; Locate the first line transition by binary search.
        ld hl,raster
        ld a,(hl)
        add a,9
        ld d,a
        ld e,224
        mul d,e
        push de
        ld a,(hl)
        ld de,256
.search:add hl,de
        cp (hl)
        jr z,.keep
        or a
        sbc hl,de
.keep:  srl d
        rr e
        jr nc,.search
        inc hl
        ld de,raster
        or a
        sbc hl,de
        add hl,hl
        add hl,hl
        ld de,2074
        add hl,de
        DUP 3
        srl h
        rr l
        EDUP
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ex de,hl
        ld a,($8ad0)
        ld (scroll_dir-$6000),a
        ld hl,31776
        or a
        jr z,.sum
        dec a
        ld hl,32452
        jr z,.sum
        ld hl,33287
.sum:   add hl,de
        ld (sky_phase-$6000),hl
        ld a,h
        swapnib
        and 15
        add a,200
        nextreg $55,a
        ld a,h
        and 15
        ld h,a
        add hl,hl
        set 7,h
        set 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (paper_holds-$6000),de
        nextreg $55,5
        ret
; HL is the phase at the first contended read. D is the directory's high byte.
; Return DE = ULA stalls and preserve HL (the starting phase).
lookup_hold:
        push hl
        ld e,h
        ld a,(de)
        ld h,a
        swapnib
        and 15
        add a,218
        nextreg $55,a
        ld a,h
        and 15
        ld h,a
        add hl,hl
        set 7,h
        set 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ret
phase_now:
        ld hl,(sky_phase)
        ld de,(native_total)
        add hl,de
        ld de,-4352
        add hl,de
        ret
add_holds:
        ld hl,(native_total)
        add hl,de
        ld (native_total),hl
        ret nc
        ld hl,native_total+2
        inc (hl)
        ret
ground_stalls:
        call phase_now
        ; The first store is 249 (or 248) T after CALL, the
        ; displaced LD HL,nn adds 10 at our measurement point.
        ld de,249-4492-10
        add hl,de
        ld d,high dir_ground
        call lookup_hold
        call add_holds
        nextreg $55,5
        ret
figure_stalls:
        call phase_now
        ld de,60-20
        add hl,de
        ld ix,0
        ld a,(pairs)
        ld b,a
        ld iy,(destination)
.pair:  ld a,(width)
        cp 3
        ld d,high dir_w2
        ld c,123              ; last write is 4*15+3*21 after first read
        jr nz,.lookup
        ld d,high dir_w3
        ld c,195
.lookup:call lookup_hold
        add ix,de
        add hl,de
        ld e,c
        ld d,0
        add hl,de
        inc iyh
        inc iyh
        ld a,iyh
        and 6
        ld e,57
        jr nz,.advance
        ld a,iyl
        add a,32
        ld iyl,a
        ld e,79
        jr c,.advance
        ld a,iyh
        sub 8
        ld iyh,a
        ld e,89
.advance:add hl,de
        djnz .pair
        push ix
        pop de
        call add_holds
        nextreg $55,5
        ret
scroll_dir: db 0
decor_stalls:
        ld a,(scroll_dir)
        or a
        ret z
        call phase_now
        ld de,-971
        add hl,de
        ld d,high dir_decoration
        call lookup_hold
        call add_holds
        nextreg $55,5
        ret

        ALIGN 256
dir_ground: ds 256
dir_w2: ds 256
dir_w3: ds 256
dir_decoration: ds 256

wall_read:
        ld bc,$193b
        in a,(c)
        push af
        dec b
        ld hl,0
        ld d,h
wall_sample:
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
wall_result:
        ret
; Use the independent 0/1 cascade anchored at the original scroll.
; Calculate the 20-bit target for the native game logic one field earlier.
choose_phase:
        ld a,(scroll_dir)
        ld de,31776
        or a
        jr z,.base
        dec a
        ld de,32452
        jr z,.base
        ld de,33287
.base:  ld hl,(native_total)
        ld a,(native_total+2)
        add hl,de
        adc a,0
        DUP 3
        add hl,hl
        rla
        EDUP
        ld de,(-559104-3564)&65535
        add hl,de
        adc a,((-559104-3564)>>16)&255
        ld (due),hl
        ld (due+2),a
        ld hl,559104&65535
        ld (lead_time),hl
        ld a,559104>>16
        ld (lead_time+2),a
        call wall_read
        ; Pick the finish_entry equivalent line that leaves time to finish this hook.
        ld de,4000
        add hl,de
        adc a,0
        ld de,(due)
        or a
        sbc hl,de
        ld b,a
        ld a,(due+2)
        ld c,a
        ld a,b
        sbc a,c
        jp c,wait_due
        ld de,1791
        add hl,de
        adc a,0
        ld l,h
        ld h,a
        ld de,-7
        ld b,0
.count: add hl,de
        jr nc,.adjust
        inc b
        jr .count
.adjust:ld d,b
        ld e,7
        mul d,e
        ld c,d
        ld d,e
        ld e,0
        ld hl,(due)
        add hl,de
        ld (due),hl
        ld a,(due+2)
        adc a,c
        ld (due+2),a
        ld hl,(lead_time)
        or a
        sbc hl,de
        ld (lead_time),hl
        ld a,(lead_time+2)
        sbc a,c
        ld (lead_time+2),a
        jp wait_due
remember_finish:
        call wall_read
        ld (finish_entry),hl
        ld (finish_entry+2),a
        ld de,(lead_time)
        add hl,de
        ld b,a
        ld a,(lead_time+2)
        adc a,b
        ld de,-4670&65535
        add hl,de
        adc a,(-4670>>16)&255
        ld (due),hl
        ld (due+2),a
        ret
wait_finish:
        ld a,(due+2)
        cp 16
        jr c,wait_due
        ; Preparation ran while the timer advanced. A sample lower than the
        ; finish-entry sample marks the rollover, even if it occurred in DMA.
        sub 16
        ld (due+2),a
.wrap:  call wall_read
        ld de,(finish_entry)
        or a
        sbc hl,de
        ld b,a
        ld a,(finish_entry+2)
        ld c,a
        ld a,b
        sbc a,c
        jr nc,.wrap
wait_due:
        call wall_read
        ex de,hl
        ld b,a
        ld hl,(due)
        or a
        sbc hl,de
        ld a,(due+2)
        sbc a,b
        ret c
        or a
        jr nz,wait_due
        ld a,h
        cp 24
        jr nc,wait_due
        call delay_hl
        ret
due: ds 3
finish_entry: ds 3
lead_time: ds 3

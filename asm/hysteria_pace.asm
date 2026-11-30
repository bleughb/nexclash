; 48K PAL draw timing. MMU page 31, mapped in slot 1 or 4 as marked.
; The builder fills the four page directories from the native ULA bus schedule.
paper_holds: dw 0
sky_phase: dw 0
phase_retail EQU $2000+($-$8000)
        nextreg $55,14
        ld de,(sample_phase)
        nextreg $55,5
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
        IFDEF HYSTERIA_128
        ld bc,$243b
        ld a,8
        out (c),a
        inc b
        in a,(c)
        and $40
        ld (hold_mode),a
        jr z,.paper
        ld de,0
        ld (paper_holds-$6000),de
        ret
.paper:
        ENDIF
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
        add a,22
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
        IFDEF HYSTERIA_128
        ld de,-5372
        ELSE
        ld de,-4352
        ENDIF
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
        nextreg $55,14
        call bank_read
        nextreg $55,5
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
        IFDEF HYSTERIA_128
        ld de,(-567264-4001)&65535
        ELSE
        ld de,(-559104-4001)&65535
        ENDIF
        add hl,de
        IFDEF HYSTERIA_128
        adc a,((-567264-4001)>>16)&255
        ELSE
        adc a,((-559104-4001)>>16)&255
        ENDIF
        ld (due),hl
        ld (due+2),a
        IFDEF HYSTERIA_128
        ld hl,567264&65535
        ELSE
        ld hl,559104&65535
        ENDIF
        ld (lead_time),hl
        IFDEF HYSTERIA_128
        ld a,567264>>16
        ELSE
        ld a,559104>>16
        ENDIF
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
        IFDEF HYSTERIA_128
        ld de,1823
        ELSE
        ld de,1791
        ENDIF
        add hl,de
        adc a,0
        IFDEF HYSTERIA_128
        ; Divide by 32, then 57. Each 128K PAL line is 1,824 ticks.
        DUP 5
        srl a
        rr h
        rr l
        EDUP
        ld de,-57
        ELSE
        ld l,h
        ld h,a
        ld de,-7
        ENDIF
        ld b,0
.count: add hl,de
        jr nc,.adjust
        inc b
        jr .count
.adjust:ld d,b
        IFDEF HYSTERIA_128
        ld e,57
        ELSE
        ld e,7
        ENDIF
        mul d,e
        IFDEF HYSTERIA_128
        ld c,0
        DUP 5
        sla e
        rl d
        rl c
        EDUP
        ELSE
        ld c,d
        ld d,e
        ld e,0
        ENDIF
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
        nextreg $55,14
        call bank_capture
        nextreg $55,5
        ld (finish_entry),hl
        ld (finish_entry+2),a
        ld de,(lead_time)
        add hl,de
        ld b,a
        ld a,(lead_time+2)
        adc a,b
        ld de,-5296&65535
        add hl,de
        adc a,(-5296>>16)&255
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
        nextreg $55,14
        ld hl,(due)
        ld (bank_due),hl
        ld a,(due+2)
        ld (bank_due+2),a
        call bank_wait
        nextreg $55,5
        ret
due: ds 3
finish_entry: ds 3
lead_time: ds 3
        INCLUDE "hysteria_project.asm"

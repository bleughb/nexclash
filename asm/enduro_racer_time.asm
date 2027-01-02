; Enduro Racer: where a plot goes and how long the original's takes. INCLUDEd by enduro_racer_hooks.asm and enduro_racer_painted.asm.
; In: the plot in s_* (its entry and registers). Out: f_col, f_w, f_row, f_rows; v_owed.
; place: the bytes and rows the plot in s_* covers -> f_col, f_w, f_row, f_rows. Carry: nothing of it shows (or it leaves the picture)
place:  ld hl,(s_af)                            ; H = bytes, L = flags
        ld a,(s_hl + 1)
        ld d,a                                  ; x
        ld c,h
        ld a,(s_ent)
        cp low PLOT29
        jr z,.k
        ld a,d
        and 7
        jr nz,.p
        ld a,(s_de + 1)
        cp high COPIED
        jr nz,.k
.p:     inc c                                   ; to the dot: a byte more
.k:     ld a,d
        rrca
        rrca
        rrca
        and 31
        ld e,a                                  ; column
        bit 0,l
        jr z,.right
        ld a,32
        sub e                                   ; bytes left of the picture
        cp h
        ccf
        ret c                                   ; the plotter's own test
        ld b,a
        ld a,c
        sub b
        ld c,a
        ld e,0
.right: ld a,e
        add a,c
        cp 33
        jr c,.fit
        ld a,32
        sub e
        ld c,a
.fit:   ld a,e
        ld (f_col),a
        ld a,c
        ld (f_w),a
        ld a,(s_hl)
        ld (f_row),a
        ld e,a
        ld a,(s_bc + 1)
        ld (f_rows),a
        add a,e
        ret c
        cp 193
        ccf
        ret

; owe: the time of this plot at 3.5 MHz, in T, added to v_owed (nexclash/enduro_racer.py plot_time is the same sum, checked against runs)
owe_none:
        ld de,159
        ld c,0
        jp owe_add
owe:    ld a,(f_w)                              ; a row: 113 + 31 a byte shown, 4 less for an odd number
        ld d,a
        ld e,31
        mul d,e
        ld hl,113
        add hl,de
        rrca
        jr nc,.even
        dec hl
        dec hl
        dec hl
        dec hl
.even:  ld bc,438                               ; and once: to the byte
        ld a,(s_ent)
        cp low PLOT29
        jr z,.sum
        ld bc,521                               ; to the dot, x a multiple of 8
        ld a,(s_de + 1)
        xor high COPIED
        ld (v_tmp),a                            ; 0: a turned picture, in its place already
        jr nz,.own
        ld bc,826
.own:   ld a,(s_hl + 1)
        and 7
        jr z,.sum
        cp 4
        jr c,.rr
        ld b,a                                  ; 4 to 7: 8 - n passes to the left
        ld a,8
        sub b
        ld de,834
        ld bc,41
        jr .pass
.rr:    ld de,820
        ld bc,44
.pass:  ex de,hl                                ; HL = once, DE = a row; A = passes, BC = once a pass
        push af
.n:     add hl,bc
        dec a
        jr nz,.n
        pop af
        push hl
        push de
        ld c,a
        ld a,(s_af + 1)                         ; 32 + 19 a byte, a pass
        ld d,a
        ld e,19
        mul d,e
        ld hl,32
        add hl,de
        ex de,hl
        pop hl
        ld b,c
.m:     add hl,de
        djnz .m
        pop bc
        ld a,(v_tmp)
        or a
        jr z,.turned
        ld a,(s_af + 1)                         ; the copy to 0x8000: 24 + 16 a byte
        ld d,a
        ld e,16
        mul d,e
        add hl,de
        ld de,24
        add hl,de
        jr .sum
.turned:
        ld a,c                                  ; 33 less without it
        sub 33
        ld c,a
        jr nc,.sum
        dec b
.sum:   ld a,(f_rows)                           ; HL a row, BC once
        ld d,l
        ld e,a
        mul d,e
        push de
        ld d,h
        ld e,a
        mul d,e                                 ; the upper part, * 256
        ld a,e
        ld h,d
        pop de
        add a,d
        ld d,a
        jr nc,.nc
        inc h
.nc:    ex de,hl                                ; HL + 65536 * D
        add hl,bc
        ld a,d
        adc a,0
        ld c,a
        ex de,hl
owe_add:                                        ; C DE
        ld hl,(v_owed)
        add hl,de
        ld (v_owed),hl
        ld a,(v_owed + 2)
        adc a,c
        ld (v_owed + 2),a
        ret

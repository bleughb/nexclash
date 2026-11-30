; Experimental renderer for timing measurements on both supported starts.
; Batman painted dirty rectangle. MMU1 holds code and the six-byte-stride
; companion. MMU0 is temporary artwork or display RAM. Its ROM is restored.
        DEVICE ZXSPECTRUMNEXT
        ORG $2800
start:
TRANSPARENT EQU 255
L2_PAGE EQU 84
MMU_ROM EQU 255
scene_begin:
        push hl
        ld hl,irq
        ld ($39ff),hl
        nextreg 7,2
        pop hl
        push af
        push bc
        push de
        push hl
        xor a
        ld (regular),a
        call gate_open
        nextreg 7,2
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        call $883d
        push af
        push bc
        push de
        push hl
        call stock_stop
        nextreg 7,3
prepare_paint:
        call geometry
        call palette_room
        call transfer_path
        ld a,(columns)
        ld (rect_columns),a
        add a,a
        add a,a
        add a,a
        add a,a
        neg
        add a,low blank_end
        ld (wall_blank+1),a
        xor a
        ld hl,row_tags
        DUP 43
        ld (hl),a
        inc l
        EDUP
        nextreg 7,2
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        ret

; Turn wall bitmap bytes into eight colour indices using the existing table.
; HL is an original wall pointer and DE is the target. A counts source bytes.
geometry:
        ld hl,($8cd1)
        ld a,l
        sub h
        rrca
        rrca
        and 7
        ld (columns),a
        ld a,h
        sub 64
        add a,a
        ld (screen_x),a
        ld hl,($8cd3)
        ld a,l
        sub h
        ld (rows),a
        ld a,($830d)
        ld b,a
        ld a,h
        sub b
        ld (screen_y),a
        ret
advance_comp:
        ld hl,(comp_row)
        ld bc,48
        add hl,bc
        res 3,h
        ld (comp_row),hl
        ret
palette_room:
        ld hl,($658b)
        ld de,(last_room)
        or a
        sbc hl,de
        ret z
        ld hl,($658b)
        ld (last_room),hl
        ; Look up the material record directly by floor and room coordinates.
        ld a,l
        swapnib
        and 15
        add a,$10
        ld l,h
        ld h,a
        nextreg $50,26
        ld a,(hl)
        nextreg $50,MMU_ROM
        cp 255
        ret z
        ld e,a
        ld d,5
        mul d,e
        ld hl,room_colours+3
        add hl,de
        nextreg $43,$10
        nextreg $40,29
        ld b,3
.shade:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .shade
        ret

save_source:
        ld (unshifted),hl
        ld a,($8cd5)
        ret
save_crop:
        ld (crop+1),bc
        add hl,bc
        ex de,hl
        add hl,bc
        ret

plot:
        push af
        push bc
        push de
        push hl
        push hl
        call stock_stop
        nextreg 7,3
        ld hl,plot_count
        inc (hl)
        ld hl,(overhead)
        ld a,(cost_fraction)
        add a,192
        ld (cost_fraction),a
        ld de,47
        adc hl,de
        ld (overhead),hl
        pop hl
        exx
        ld (bits_row),de
        ld (keep_row),hl
        ld a,c
        exx
        push af
        push hl
        call cover_rows
        pop hl
        pop af
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        set 5,h
        ld (comp_row),hl
        ; DE still holds the original indirect blitter. Its low byte is
        ; unique for each of the twelve paths.
        ld h,widths >> 8
        ld l,e
        ld a,(hl)
        ld (columns),a
        add a,a
        add a,a
        add a,a
        ld (span),a
        add a,a
        neg
        add a,low copy_ink_end
        ld (copy_ink+1),a
        ld a,($8cd6)
        ld (rows),a
        ld hl,(unshifted)
        ld a,h
        cp $fe
        jp nc,generated
        ld a,($9692)
        ld c,a
        and $7f
        cp $17
        jr nz,.graphic
        ; 67B3 toggles the middle byte of each of three boot rows.
        ; CAC5 is F1 (or 8F mirrored) at rest, F9 (or 9F) lifted.
        ld a,($cac5)
        cp $f9
        jr z,.lifted
        cp $9f
        ld a,$17
        jr nz,.graphic
.lifted: ld a,$0e            ; unused atlas slot, same source coordinates
.graphic:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,metadata
        add hl,de
        ld a,(unshifted)
        sub (hl)
        ld e,a
        inc hl
        ld a,c
        and $7f
        cp $50
        jr nc,.four
        ld d,171              ; (3*y)*171 mod 256 = y
        mul d,e
        jr .row
.four:  srl e
        srl e
.row:   ; The two orientations share a page, in two aligned strips.
        ld a,(hl)
        inc hl
        bit 7,c
        jr z,.orientation
        ld a,(hl)
.orientation:
        inc hl
        ld b,a
        ld a,(hl)
        nextreg $50,a
        ld d,64
        mul d,e
        ld a,b
        add a,d
        ld d,a
        ld a,($8cd5)
        and 3
        add a,a
        neg
        add a,8
        add a,e
        ld e,a
crop:   ld bc,0
        ld a,c
        add a,a
        add a,a
        add a,a
        add a,e
        ld e,a
        ex de,hl
        ld de,(comp_row)
        ld a,(rows)
        ld b,a
plot_row:
        push bc
        push hl
        push de
        xor a
copy_ink:
        call copy_ink_end
        pop de
        pop hl
        ld bc,64
        add hl,bc
        ld a,48
        add a,e
        ld e,a
        adc a,d
        sub e
        and $27
        ld d,a
        pop bc
        djnz plot_row
plot_done:
        nextreg $50,MMU_ROM
        nextreg 7,2
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        ld a,($8cd6)
        jp $8e1c

; Constructed door pillars have no fixed artwork. Use both original planes.
generated:
        ; Expand the two live door planes a nibble at a time, including
        ; opaque black. The lookup page is shared with the wall expander.
        nextreg $50,26
        push ix
        push iy
        ld ix,(bits_row)
        ld iy,(keep_row)
        ld de,(comp_row)
        ld a,(rows)
        ld b,a
.row:   push bc
        push de
        push ix
        push iy
        ld a,(columns)
.byte:  push af
        ld a,(ix+0)
        and $f0
        ld c,a
        ld a,(iy+0)
        swapnib
        and 15
        or c
        call gen_four
        ld a,(ix+0)
        swapnib
        and $f0
        ld c,a
        ld a,(iy+0)
        and 15
        or c
        call gen_four
        inc ix
        inc iy
        pop af
        dec a
        jr nz,.byte
        pop iy
        pop ix
        ld a,($9691)
        ld c,a
        ld b,0
        add ix,bc
        add iy,bc
        pop de
        ld a,48
        add a,e
        ld e,a
        adc a,d
        sub e
        and $27
        ld d,a
        pop bc
        djnz .row
        pop iy
        pop ix
        jp plot_done
gen_four:
        ld l,a
        ld h,2
        add hl,hl
        add hl,hl
        xor a
        DUP 4
        ldix
        EDUP
        ret

scene_copy:
        push af
        ld a,1
        ld (scene),a
        pop af
        jp display
display:
        push hl
        ld hl,irq
        ld ($39ff),hl
        nextreg 7,2
        pop hl
        push af
        push bc
        push de
        push hl
        ld a,(scene)
        and a
        call nz,stock_stop
        nextreg 7,3
        ld a,(scene)
        and a
        call z,gate_open
        call geometry
        ld hl,2
        ld (mono_ticks),hl
        call surface_rows
        jp display_finish
glyph_enter:
        push hl
        ld hl,irq
        ld ($39ff),hl
        nextreg 7,2
        pop hl
        push af
        push bc
        push de
        push hl
        ld b,a
        cp 8
        jp c,wide_text
        dec c
        jp nz,wide_text
        ld a,($8cd4)
        ld d,a
        ld a,($830d)
        ld e,a
        ld a,d
        sub e
        ld d,a
        and 31
        ld h,a
        add a,b
        cp 33
        jp nc,wide_text
        ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,L2_PAGE
        nextreg $50,a
        ld a,($8cd2)
        sub 64
        add a,a
        ld e,a
        ld c,255
        ld a,b
        ld (glyph_height),a
glyph_row:
        ld l,e
        DUP 7
        ld (hl),c
        inc l
        EDUP
        ld (hl),c
        inc h
        djnz glyph_row
        jp glyph_pad
display_finish:
        nextreg $50,MMU_ROM
        ld a,(scene)
        or a
        jr z,.ui_finish
        xor a
        ld (scene),a
        call gate_plan
        call clock
        ld de,(deadline)
        ld bc,48
        add hl,bc
        or a
        sbc hl,de
        bit 7,h
copy_branch: jr z,display_finish.use_copy_time
display_finish.stock_copy:
        ld a,(regular)
        or a
        jp nz,exact_return
        call gate_until
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,0
        push hl
        ld hl,$ffff
        ld ($39ff),hl
        pop hl
        ld hl,($8cd1)
        jp $82ed
display_finish.use_copy_time:
        ; Finish an expensive paint inside the existing bitmap copy's budget.
        call geometry
        call copy_budget
        ld de,(deadline)
        add hl,de
        ld (deadline),hl
        pop hl
        pop de
        pop bc
        pop af
        call mono_copy
        push af
        push bc
        push de
        push hl
        call gate_until
        jr display_return
display_finish.ui_finish:
        pop hl
        pop de
        pop bc
        pop af
        call mono_copy
        push af
        push bc
        push de
        push hl
        call gate_wait
display_return:
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,0
        push hl
        ld hl,$ffff
        ld ($39ff),hl
        pop hl
        ret
; MMU0 supplies the wall lookup while MMU2 receives Layer 2 pixels.
; Each line is written only once, after all five original lists have run.
surface_rows:
        push ix
        ld ix,row_tags
        nextreg $50,26
        ld hl,$a000
        ld (mono_row),hl
        ld hl,$2000
        ld (comp_row),hl
        ld a,(rect_columns)
        add a,a
        add a,a
        add a,a
        add a,a
        neg
        add a,low copy_screen_end
        ld (surface_copy+1),a
        ld a,(screen_y)
        ld d,a
        rlca
        rlca
        rlca
        and 7
        add a,L2_PAGE
        ld (surface_page),a
        nextreg $52,a
        ld a,d
        and 31
        or $40
        ld d,a
        ld a,(screen_x)
        ld e,a
.row:   push de
        ld a,(ix+0)
        or a
        jr z,surface_wall
        ld hl,(comp_row)
surface_copy:
        call copy_screen_end
        jr surface_next
surface_wall:
        ld hl,(mono_row)
        ld a,(rect_columns)
        call wall_bytes
surface_next:
        ld hl,(mono_row)
        ld a,6
        add a,l
        ld l,a
        ld (mono_row),hl
        call advance_comp
        inc ix
        pop de
        ld hl,rows
        dec (hl)
        jr z,.done
        inc d
        bit 5,d
        jr z,surface_rows.row
        ld d,$40
        ld a,(surface_page)
        inc a
        ld (surface_page),a
        nextreg $52,a
        jr surface_rows.row
.done:  ld a,10
        ld (surface_page),a
        nextreg $52,a
        pop ix
        ret
mono_copy:
        ld hl,($8cd1)
        jp $82ed

clear_screen:
        push hl
        ld hl,irq
        ld ($39ff),hl
        pop hl
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        call gate_open
        ld c,L2_PAGE
.page:  ld a,c
        nextreg $50,a
        ld hl,0
        ld a,TRANSPARENT
        ld b,32
.row:   call clear_line
        inc h
        djnz .row
        inc c
        ld a,c
        cp L2_PAGE + 6
        jr nz,.page
        nextreg $50,MMU_ROM
        ld hl,28
        ld (overhead),hl
        ld hl,29957
        ld (mono_ticks),hl
        pop hl
        pop de
        pop bc
        pop af
        call mono_clear
        push af
        push bc
        push de
        push hl
        call gate_wait
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,0
        push hl
        ld hl,$ffff
        ld ($39ff),hl
        pop hl
        ret
mono_clear:
        ld hl,$4000
        jp $83e6
irq:
        push af
        push bc
        push hl
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 7,2
        call raw_fine
        push hl
        nextreg $52,10
        nextreg 7,0
        call $66f3
        di
        nextreg 7,2
        call raw_fine
        pop bc
        or a
        sbc hl,bc
        push hl
        ; Convert to nominal game IRQ time in coarse units.
        ld bc,-22
        add hl,bc
        srl h
        rr l
        srl h
        rr l
        ld bc,(irq_elapsed)
        add hl,bc
        ld (irq_elapsed),hl
        pop hl
        ld bc,74
        add hl,bc
        ld bc,(irq_fine)
        add hl,bc
        ld (irq_fine),hl
        ld a,(surface_page)
        nextreg $52,a
        pop af
        nextreg 7,a
        pop hl
        pop bc
        pop af
        ei
        ret
; CTC0 divides the master clock by 64. CTC1 and CTC2 count its pulses. No CTC interrupts enabled.
; Convert the down counter to increasing time, leaving out time in the game ISR.
gate_open:
        ld a,(clock_ready)
        or a
        jr nz,.ready
        ld bc,$1a3b
        ld a,$57
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,$57
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,$07
        out (c),a
        xor a
        out (c),a
        inc a
        ld (clock_ready),a
.ready: call clock
        ld (opened),hl
        ld a,(subtick)
        ld (open_subtick),a
        ld a,($658e)
        ld hl,last_phase
        cp (hl)
        jr z,.same
        ld (hl),a
        ld hl,0
        ld (debt),hl
.same:
        ld hl,0
        ld (stock),hl
        ld a,(cost_fraction)
        add a,40
        ld (cost_fraction),a
        ld hl,117
        jr nc,.rounded
        inc hl
.rounded:
        ld (overhead),hl
        ret
raw_fine:
        ; Either high read can straddle the reload. At low values 1..128
        ; take the earlier high byte, at 129..255 or zero take the later one.
        ; Both paths cost the same number of uncontended 14 MHz T-states.
        ld bc,$193b
        in h,(c)
        dec b
        in l,(c)
        inc b
        in a,(c)
        ld b,a
        ld a,l
        dec a
        rlca
        sbc a,a
        ld c,a
        ld a,h
        xor b
        and c
        xor h
        neg
        ld h,a
        xor a
        sub l
        ld l,a
        ret
; The three down-counters form a 24-bit clock in units of 16 master ticks.
; Divide by four for deadlines, retaining the two wraps of the fine clock.
raw_clock:
        ld bc,$1a3b
        in a,(c)
        push af
        call raw_fine
        ld bc,$1a3b
        in a,(c)
        ld b,a
        pop af
        cp b
        jr nz,raw_clock
        ld b,a
        ld a,l
        and 3
        ld (subtick),a
        ld a,b
        neg
        rra
        rr h
        rr l
        rra
        rr h
        rr l
        ret
work_clock:
        ld de,(irq_fine)
        call phase_clock
        ld bc,(irq_fine)
        ex de,hl
        or a
        sbc hl,bc
        jr nz,work_clock
        ex de,hl
        or a
        sbc hl,bc
        ret
clock:
        ld de,(irq_elapsed)
        call raw_clock
        ld bc,(irq_elapsed)
        ex de,hl
        or a
        sbc hl,bc
        jr nz,clock
        ex de,hl
        or a
        sbc hl,bc
        ret
stock_start:
        call work_clock
        ld (stock_at),hl
        ld a,(sample_rem)
        ld (start_rem),a
        ret
stock_stop:
        ld hl,(overhead)
        ld de,23
        add hl,de
        ld (overhead),hl
        call work_clock
        ld de,(stock_at)
        or a
        sbc hl,de
        jp add_sample
gate_wait:
        call gate_plan
        jp gate_until
gate_plan:
        ld hl,(stock)
        ld de,(mono_ticks)
        add hl,de
        ld de,(overhead)
        or a
        sbc hl,de
        jr nc,.positive
        ld hl,0
.positive:
        ld de,(opened)
        add hl,de
        ld de,(debt)
        or a
        sbc hl,de
        ld (deadline),hl
        ret
gate_until:
        ; Stay in the long comparison until the deadline is within half
        ; a revolution of CTC0. The final loop samples only that channel.
        nextreg 7,2
.wait:  call clock
        ld de,(deadline)
        or a
        sbc hl,de
        bit 7,h
        jr z,.done
        ld a,h
        inc a
        jr nz,.wait
        ld a,l
        cp 230
        jr c,.wait
        ld hl,(irq_elapsed)
        ld (irq_before),hl
        add hl,de
        ld a,l
        add a,a
        add a,a
        ld c,a
        ld a,(open_subtick)
        add a,c
        ld c,a
        ld a,(late_subtick)
        sub c
        ld d,a
        ld bc,$183b
.tight: in a,(c)
        sub d
        jr z,.check
        jp p,.tight
.check: neg
        ld e,a
        ld hl,(irq_before)
        ld bc,(irq_elapsed)
        or a
        sbc hl,bc
        jr nz,.wait
        ld a,e
        ld (late_subtick),a
        jr .store
.done:  xor a
        ld (late_subtick),a
        ld a,h
        cp $20
        jr c,.store
        ld hl,$2000
.store: ld (debt),hl
        nextreg 7,3
        ret
; Original copier T-states: setup and return 329, 77/93/109/125/140
; per row, and 43 extra on each 8-line Spectrum bitmap boundary.
copy_budget:
        ld a,(columns)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,61
        cp 141
        jr nz,.row
        dec a
.row:   ld d,a
        ld a,(rows)
        ld e,a
        mul d,e
        ld hl,329+4             ; round stock T-states / 8 to CTC ticks
        add hl,de
        ld a,(screen_y)
        and 7
        ld e,a
        ld a,(rows)
        add a,e
        rrca
        rrca
        rrca
        and 31
        ld e,a
        ld d,43
        mul d,e
        add hl,de
        DUP 3
        srl h
        rr l
        EDUP
        ld (mono_ticks),hl
        ret
mono_ticks: dw 0
surface_page: db 10
rect_columns: db 0
last_phase: db 0
debt: dw 0
cost_fraction: db 0
irq_before: dw 0
subtick: db 0
open_subtick: db 0
late_subtick: db 0
clock_ready: db 0
opened: dw 0
stock_at: dw 0
stock: dw 0
overhead: dw 0
deadline: dw 0
        ds 2
irq_fine: dw 0
irq_elapsed: dw 0
        ds 1
unshifted: dw 0
mono_row: dw 0
comp_row: dw 0
art_row: dw 0
bits_row: dw 0
keep_row: dw 0
last_room: dw $ffff
span: db 0
columns: db 0
rows: db 0
scene: db 0
screen_x: db 0
screen_y: db 0
        ALIGN 256
        DUP 40
        ldix
        EDUP
copy_ink_end: ret
        DUP 40
        ldi
        EDUP
copy_screen_end: ret

; Delay all painting setup until the first room so the title keyboard loop
; makes the same number of RNG calls as the original. Restore the displaced
; instruction and install the hooks after the stock bootstrap has finished.
        ASSERT $ < $3000
        ORG $3000
widths: ds 256
metadata: ds 512
room_colours: ds 1 + 5*151
        ALIGN 256
        DUP 40
        ld (hl),a
        inc l
        EDUP
ui_end: ret
clear_line:
        DUP 256
        ld (hl),a
        inc l
        EDUP
        ret
        ALIGN 256
row_tags: ds 43
        DUP 40
        ld (hl),a
        inc hl
        EDUP
blank_end: ret
        ASSERT $ < $39ff
        ORG $3a20
activate:
        push af
        push hl
        ld hl,$53ed
        ld ($8d35),hl
        ld hl,$8cd3
        ld ($8d37),hl
        ld a,$cd
        ld ($8d39),a
        ld hl,scene_begin
        ld ($8d3a),hl
        ld a,$cd
        ld ($8de2),a
        ld hl,save_source
        ld ($8de3),hl
        ld a,$cd
        ld ($8df7),a
        ld hl,save_crop
        ld ($8df8),hl
        ld a,$c3
        ld ($8e19),a
        ld hl,plot
        ld ($8e1a),hl
        ld a,$c3
        ld ($8d9a),a
        ld hl,scene_copy
        ld ($8d9b),hl
        ld a,$c3
        ld ($840d),a
        ld hl,glyph_enter
        ld ($840e),hl
        ld hl,ui_fence
        ld ($8422),hl
        ld hl,ui_scratch
        ld ($7f21),hl
        ld a,$c3
        ld ($83e3),a
        ld hl,clear_screen
        ld ($83e4),hl
        ld hl,sweep_enter
        ld ($6715),hl
        ld a,$c3
        ld ($6735),a
        ld hl,sweep_exit
        ld ($6736),hl
layer_init: ds 196             ; filled from the painting palette at build time
        pop hl
        pop af
        ld ($8cd3),de
        jp scene_begin
wall_bytes:
        push hl
        ld b,a
        xor a
.check: or (hl)
        inc l
        djnz .check
        pop hl
        jr nz,wall_mixed
        inc a
        ex de,hl
wall_blank:
        jp blank_end
wall_mixed:
        ld a,(rect_columns)
.byte:  push af
        push hl
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        DUP 8
        ldi
        EDUP
        pop hl
        inc l
        pop af
        dec a
        jr nz,.byte
        ret

; Expand just the rows about to receive their first masked plot. Until that
; plot runs, the original six-byte row at A000 still holds its wall bitmap.
cover_rows:
        nextreg $50,26
        push ix
        ld e,a
        ld d,171
        mul d,e
        srl d
        srl d
        ld l,d
        ld h,0
        ld bc,row_tags
        add hl,bc
        push hl
        pop ix
        ld a,d
        add a,a
        add a,d
        add a,a
        ld l,a
        ld h,$a0
        ld a,($8cd6)
.row:   push af
        ld a,(ix+0)
        or a
        jr nz,.next
        inc (ix+0)
        push hl
        ld e,l
        ld d,4
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld a,(rect_columns)
        call wall_bytes
        pop hl
.next:  inc ix
        ld a,6
        add a,l
        ld l,a
        pop af
        dec a
        jr nz,.row
        pop ix
        ret

; Called after saving the scene registers and the original 8D39 return.
transfer_path:
        ld hl,12
        add hl,sp
        ld a,(hl)
        cp $22
        jr nz,.normal
        inc hl
        ld a,(hl)
        cp $67
        jr nz,.normal
        xor a
        jr .apply
.normal: ld a,display_finish.use_copy_time-copy_branch-2
.apply: ld (copy_branch+1),a
        ret
native_scene:
        ld a,($6a3f)
        push hl
        ld hl,irq
        ld ($39ff),hl
        nextreg 7,2
        pop hl
        push af
        push bc
        push de
        push hl
        call now14
        ld (marked_hi),hl
        ld (marked_lo),a
        xor a
        ld (plot_count),a
        ld (fraction14),a
        inc a
        ld (regular),a
        call gate_open
        ld hl,(overhead)
        ld de,-34
        add hl,de
        ld (overhead),hl
        nextreg 7,3
        jp prepare_paint
sweep_enter:
        push hl
        ld hl,scene_begin
        ld ($8d3a),hl
        ld hl,$3f3a
        ld ($8d3c),hl
        ld a,$6a
        ld ($8d3e),a
        pop hl
        ld a,8
        jp $6780
sweep_exit:
        jp nc,$671d
        push af
        push hl
        ld hl,$883d
        ld ($8d3a),hl
        ld a,$cd
        ld ($8d3c),a
        ld hl,native_scene
        ld ($8d3d),hl
        pop hl
        pop af
        ret
phase_clock:
        push de
        ld bc,$193b
        in h,(c)
        dec b
        in l,(c)
        ld a,l
        cp 0
        DUP 7
        in e,(c)
        add a,e
        cp 0
        EDUP
        neg
        sub 77
        and 7
        ld (sample_rem),a
        inc b
        in a,(c)
        ld b,a
        ld a,l
        dec a
        rlca
        sbc a,a
        ld c,a
        ld a,h
        xor b
        and c
        xor h
        neg
        ld h,a
        xor a
        sub l
        ld l,a
        pop de
        ret
add_sample:
        ld de,-32
        add hl,de
        ld a,(start_rem)
        ld b,a
        ld a,(sample_rem)
        sub b
        ld b,a
        ld a,(fraction14)
        add a,b
        add a,2
        ld b,a
        and 7
        ld (fraction14),a
        ld a,b
        sra a
        sra a
        sra a
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        add hl,de
        ld de,(stock)
        add hl,de
        ld (stock),hl
        ret
start_rem: db 0
sample_rem: db 0
fraction14: db 0
        ASSERT $ < $3d00
        ORG $3d00
now14:
        ld hl,(irq_elapsed)
        push hl
        ld bc,$1a3b
        in a,(c)
        push af
        call phase_clock
        ld bc,$1a3b
        in a,(c)
        ld c,a
        pop af
        xor c
        ld b,a
        ld a,h
        add a,a
        sbc a,a
        and b
        xor c
        neg
        ld d,a
        ld a,l
        and 3
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(sample_rem)
        add a,e
        ld e,a
        ld a,d
        rra
        rr h
        rr l
        rra
        rr h
        rr l
        ld a,e
        ex (sp),hl
        ld bc,(irq_elapsed)
        or a
        sbc hl,bc
        pop hl
        jr nz,now14
        sbc hl,bc
        ret

exact_return:
        ld hl,room_resume
        ld (resume+1),hl
        ; Native 8D3C..82ED includes one more measured span per fragment.
        ld a,(plot_count)
        ld d,a
        ld e,141
        mul d,e
        ex de,hl
        add hl,hl
        add hl,hl
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        ld de,571
        add hl,de
        ; HL = 571 + 566*n in original T states.
        ld a,l
        and 7
        ld b,a
        ld a,(fraction14)
        sub b
        add a,a
        add a,a
        ld b,a
        ld a,(marked_lo)
        add a,b
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        push hl
        ld hl,-427
        add hl,de
        ld a,l
        and 31
        ld (goal_lo),a
        DUP 5
        sra h
        rr l
        EDUP
        ld de,(marked_hi)
        add hl,de
        ld de,(stock)
        add hl,de
        pop de
        or a
        sbc hl,de
        ld (goal_hi),hl

wait_ready:
        nextreg 7,2
exact_wait:
        call now14
        ld c,a
        ex de,hl
        ld hl,(goal_hi)
        or a
        sbc hl,de
        bit 7,h
        jr nz,return_now
        ld a,h
        or a
        jr nz,exact_wait
        ld a,l
        cp 110
        jr nc,exact_wait
        DUP 5
        add hl,hl
        EDUP
        ld a,(goal_lo)
        ld d,0
        sub c
        ld e,a
        sbc a,a
        ld d,a
        add hl,de
        ld de,1478
        or a
        sbc hl,de
        jr c,return_now
        ld a,l
        and 15
        add a,a
        ld e,a
        ld d,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        inc b
delay_loop:
        dec b
        jr nz,delay_loop
        ld hl,delays
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jp (hl)
return_now:
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,0
        push hl
        ld hl,$ffff
        ld ($39ff),hl
        pop hl
resume: jp room_resume
room_resume:
        ld hl,($8cd1)
        jp $82ed
plot_count: db 0
regular: db 0
marked_hi: dw 0
marked_lo: db 0
goal_hi: dw 0
goal_lo: db 0

delays:
        dw delay0,delay1,delay2,delay3,delay4,delay5,delay6,delay7,delay8,delay9,delay10,delay11,delay12,delay13,delay14,delay15
delay0:
        nop
        nop
        nop
        jp return_now
delay1:
        inc de
        ld d,0
        jp return_now
delay2:
        nop
        nop
        inc de
        jp return_now
delay3:
        nop
        nop
        ld d,0
        jp return_now
delay4:
        nop
        nop
        nop
        nop
        jp return_now
delay5:
        nop
        inc de
        ld d,0
        jp return_now
delay6:
        nop
        nop
        nop
        inc de
        jp return_now
delay7:
        nop
        nop
        nop
        ld d,0
        jp return_now
delay8:
        nop
        nop
        nop
        nop
        nop
        jp return_now
delay9:
        nop
        nop
        inc de
        ld d,0
        jp return_now
delay10:
        nop
        nop
        nop
        nop
        inc de
        jp return_now
delay11:
        nop
        nop
        nop
        nop
        ld d,0
        jp return_now
delay12:
        nop
        nop
        nop
        nop
        nop
        nop
        jp return_now
delay13:
        nop
        nop
        nop
        inc de
        ld d,0
        jp return_now
delay14:
        nop
        nop
        nop
        nop
        nop
        inc de
        jp return_now
delay15:
        nop
        nop
        nop
        nop
        nop
        ld d,0
        jp return_now
        MACRO UIMARK
        push hl
        ld hl,irq
        ld ($39ff),hl
        nextreg 7,2
        pop hl
        push af
        push bc
        push de
        push hl
        call now14
        ld (marked_hi),hl
        ld (marked_lo),a
        nextreg 7,3
        call geometry
        call ui_wipe
        ENDM
ui_text:
        call now14
        ld (marked_hi),hl
        ld (marked_lo),a
        nextreg 7,3
        call geometry
        call ui_wipe
        ld a,(columns)
        ld d,37
        ld e,a
        mul d,e
        ld a,42
        add a,e
        ld d,a
        ld a,(rows)
        ld e,a
        mul d,e
        ld hl,22
        add hl,de
        ld de,-314
        call ui_target
        ld hl,$82ea
        ld (resume+1),hl
        pop hl
        pop de
        pop bc
        pop af
        ld hl,$a000
        jp $8410
ui_scratch:
        UIMARK
        ld hl,9996
        ld de,-243
        call ui_target
        ld hl,ui_ret
        ld (resume+1),hl
        pop hl
        pop de
        pop bc
        pop af
        call $8ed6
ui_fence:
        push af
        push bc
        push de
        push hl
        jp wait_ready
ui_ret: ret
ui_target:
        ; HL = known original T states. DE adjusts mark and return time in 14 MHz cycles.
        ld a,l
        and 7
        ld b,a
        ld a,(marked_lo)
        add a,b
        add a,b
        add a,b
        add a,b
        ld c,a
        ld b,0
        ex de,hl
        add hl,bc
        ld a,l
        and 31
        ld (goal_lo),a
        DUP 5
        sra h
        rr l
        EDUP
        ex de,hl
        DUP 3
        srl h
        rr l
        EDUP
        add hl,de
        ld de,(marked_hi)
        add hl,de
        ld (goal_hi),hl
        ret
ui_wipe:
        ld a,(columns)
        add a,a
        add a,a
        add a,a
        add a,a
        neg
        add a,low ui_end
        ld (wipe_row+1),a
        ld a,(screen_y)
        ld d,a
        ld a,(screen_x)
        ld l,a
        ld a,(rows)
        ld b,a
.row:   ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,L2_PAGE
        nextreg $50,a
        ld a,d
        and 31
        ld h,a
        push hl
        ld a,255
wipe_row: call ui_end
        pop hl
        inc d
        djnz ui_wipe.row
        nextreg $50,MMU_ROM
        ret
wide_text:
        ld hl,ui_fence
        ld ($8422),hl
        jp ui_text
glyph_pad:
        nextreg $50,MMU_ROM
        ld hl,glyph_finish
        ld ($8422),hl
        ; A one-byte source row costs 79 original T-states. At 14 MHz
        ; the colour fill and source loop leave 132 clocks per row.
        ld a,(glyph_height)
        sub 7
        ld b,a
.padrow:
        call ui_ret
        call ui_ret
        call ui_ret
        ex (sp),hl
        ex (sp),hl
        djnz .padrow
        call ui_ret
        call ui_ret
        ld hl,0
        ld hl,0
        ld a,0
        ld a,0
        pop hl
        pop de
        pop bc
        pop af
        ld hl,$a000
        jp $8410
glyph_finish:
        nextreg 7,0
        push hl
        ld hl,$ffff
        ld ($39ff),hl
        pop hl
        jp $82ea
glyph_height: db 0
        ASSERT $ <= $4000
        SAVEBIN "batman_colour.bin",start,$-start

; Batman painted dirty rectangle. MMU1 holds code and the six-byte-stride
; companion. MMU0 is temporary artwork or display RAM. Its ROM is restored.
        DEVICE ZXSPECTRUMNEXT
        ORG $2800
start:
TRANSPARENT EQU 255
L2_PAGE EQU 84
MMU_ROM EQU 255
scene_begin:
        nextreg $51,24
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
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,1
        call $883d
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        call stock_stop
        call geometry
        call palette_room
        ld hl,$a000
        ld (mono_row),hl
        ld hl,$2000
        ld (comp_row),hl
        nextreg $50,26
.bg_row:
        ld hl,(mono_row)
        ld de,(comp_row)
        ld a,(columns)
        ld b,a
.bg_byte:
        push bc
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
        pop bc
        djnz .bg_byte
        ld hl,(mono_row)
        ld a,6
        add a,l
        ld l,a
        ld (mono_row),hl
        call advance_comp
        ld hl,rows
        dec (hl)
        jr nz,.bg_row
        nextreg $50,MMU_ROM
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,1
        ret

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
        ; Five bytes per original room: ID and three material shades.
        ex de,hl
        ld hl,room_colours
        ld b,(hl)
        inc hl
.find:
        ld a,(hl)
        inc hl
        cp e
        jr nz,.next
        ld a,(hl)
        cp d
        jr z,.found
.next:  inc hl
        inc hl
        inc hl
        inc hl
        djnz .find
        ret
.found: inc hl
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
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        push hl
        call stock_stop
        ld hl,(overhead)
        ld de,19
        add hl,de
        ld (overhead),hl
        pop hl
        exx
        ld (bits_row),de
        ld (keep_row),hl
        ld a,c
        exx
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
        ld (art_row),hl
plot_row: ld hl,(art_row)
        ld de,(comp_row)
        xor a                 ; LDIX skips holes, writes opaque black too
copy_ink:
        call copy_ink_end
        ld hl,(art_row)
        ld bc,64
        add hl,bc
        ld (art_row),hl
        call advance_comp
        ld hl,rows
        dec (hl)
        jr nz,plot_row
plot_done:
        nextreg $50,MMU_ROM
        call stock_start
        pop hl
        pop de
        pop bc
        pop af
        nextreg 7,1
        ld a,($8cd6)
        jp $8e1c

; Constructed door pillars have no fixed artwork. Use both original planes.
generated:
        ld hl,(bits_row)
        ld (gen_bits+1),hl
        ld hl,(keep_row)
        ld (gen_keep+1),hl
gen_row:
        ld hl,(comp_row)
        ld a,(columns)
        ld b,a
        ld c,0
gen_byte: push bc
        ld b,0
        push hl
gen_bits: ld hl,0
        add hl,bc
        ld d,(hl)
gen_keep: ld hl,0
        add hl,bc
        ld e,(hl)
        pop hl
        ld b,8
.bit:   sla e
        ld a,1
        jr nc,.opaque
        xor a
.opaque:
        sla d
        jr nc,.paper
        ld a,30
.paper: or a
        jr z,.skip
        ld (hl),a
.skip:  inc hl
        djnz .bit
        pop bc
        inc c
        djnz gen_byte
        ld a,($9691)
        ld e,a
        ld d,0
        ld hl,(gen_bits+1)
        add hl,de
        ld (gen_bits+1),hl
        ld hl,(gen_keep+1)
        add hl,de
        ld (gen_keep+1),hl
        call advance_comp
        ld hl,rows
        dec (hl)
        jr nz,gen_row
        jr plot_done

scene_copy:
        push af
        ld a,1
        ld (scene),a
        pop af
        jp $82ea
display:
        nextreg $51,24
        push hl
        ld hl,irq
        ld ($39ff),hl
        pop hl
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        ld a,(scene)
        and a
        call nz,stock_stop
        ld a,(scene)
        and a
        call z,gate_open
        call geometry
        call copy_budget
        ld hl,$2000
        ld (comp_row),hl
        ld a,(columns)
        add a,a
        add a,a
        add a,a
        ld (span),a
        add a,a
        neg
        add a,low copy_screen_end
        ld (copy_screen+1),a
        add a,(low ui_end - low copy_screen_end) & 255
        ld (ui_copy+1),a
.row:   ld a,(screen_y)
        ld d,a
        and 31
        ld h,a
        ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,L2_PAGE
        nextreg $50,a
        ld a,(screen_x)
        ld l,a
        ld a,(scene)
        and a
        jr z,display_ui
        ex de,hl
        ld hl,(comp_row)
copy_screen:
        call copy_screen_end
        jr display_next
display_ui:
        ld a,TRANSPARENT
ui_copy: call ui_end
display_next: call advance_comp
        ld hl,screen_y
        inc (hl)
        ld hl,rows
        dec (hl)
        jr nz,display.row
        xor a
        ld (scene),a
        nextreg $50,MMU_ROM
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
mono_copy:
        ld hl,($8cd1)
        jp $82ed

clear_screen:
        nextreg $51,24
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
        nextreg 7,3
        call raw_clock
        push hl
        nextreg 7,0
        call $66f3
        di
        nextreg 7,3
        call raw_clock
        pop bc
        or a
        sbc hl,bc
        ld bc,(irq_elapsed)
        add hl,bc
        ld (irq_elapsed),hl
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
        ld a,4
        out (c),a
        ld (clock_ready),a
.ready: ld a,($658e)         ; 82B3 alternates the dirty-list generation each update
        ld hl,last_phase
        cp (hl)
        jr z,.same
        ld (hl),a
        ld hl,0
        ld (debt),hl
.same:  call clock
        ld (opened),hl
        ld hl,0
        ld (stock),hl
        ld hl,55
        ld (overhead),hl
        ret
raw_clock:
        ld bc,$1a3b
.retry: in h,(c)
        dec b
        in l,(c)
        inc b
        in a,(c)
        cp h
        jr nz,.retry
        ld a,h
        cpl
        ld h,a
        xor a                 ; CTC reads 0 for 256 on the reload tick
        sub l
        ld l,a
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
        call clock
        ld (stock_at),hl
        ret
stock_stop:
        ld hl,(overhead)
        ld de,12
        add hl,de
        ld (overhead),hl
        call clock
        ld de,(stock_at)
        or a
        sbc hl,de
        ld de,(stock)
        add hl,de
        ld (stock),hl
        ret
gate_wait:
        ld hl,(stock)
        add hl,hl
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
        ld hl,$ffff
        ld (polls),hl
.wait:  call clock
        ld de,(deadline)
        or a
        sbc hl,de
        bit 7,h
        jr z,.done
        ld hl,(polls)
        dec hl
        ld (polls),hl
        ld a,h
        or l
        jr nz,.wait
        ld hl,0
.done:  ld a,h
        cp $20
        jr c,.store
        ld hl,$2000
.store: ld (debt),hl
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
last_phase: db 0
debt: dw 0
polls: dw 0
clock_ready: db 0
opened: dw 0
stock_at: dw 0
stock: dw 0
overhead: dw 0
deadline: dw 0
        ds 2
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
        ld ($82ea),a
        ld hl,display
        ld ($82eb),hl
        ld a,$c3
        ld ($83e3),a
        ld hl,clear_screen
        ld ($83e4),hl
layer_init: ds 196             ; filled from the painting palette at build time
        pop hl
        pop af
        ld ($8cd3),de
        jp scene_begin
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
        ASSERT $ < $39ff
        SAVEBIN "batman_colour.bin",start,$-start

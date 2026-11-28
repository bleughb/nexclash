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
        nextreg 7,3
        call $883d
        push af
        push bc
        push de
        push hl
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
        pop hl
        pop de
        pop bc
        pop af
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
        push af
        push bc
        push de
        push hl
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
        pop hl
        pop de
        pop bc
        pop af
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
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        call geometry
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
display_ui: ld a,(span)
        ld b,a
        ld a,TRANSPARENT
.fill:  ld (hl),a
        inc l
        djnz .fill
display_next: call advance_comp
        ld hl,screen_y
        inc (hl)
        ld hl,rows
        dec (hl)
        jr nz,display.row
        xor a
        ld (scene),a
        nextreg $50,MMU_ROM
        nextreg 7,0
        pop hl
        pop de
        pop bc
        pop af
        ld hl,($8cd1)
        jp $82ed

clear_screen:
        nextreg $51,24
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        ld a,L2_PAGE
.page:  nextreg $50,a
        ld hl,0
        ld de,1
        ld bc,8191
        ld (hl),TRANSPARENT
        ldir
        inc a
        cp L2_PAGE + 6
        jr nz,.page
        nextreg $50,MMU_ROM
        nextreg 7,0
        pop hl
        pop de
        pop bc
        pop af
        ld hl,$4000
        jp $83e6
irq:
        push af
        push bc
        push hl
        nextreg $51,24
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        ld (saved_clock),a
        nextreg 7,0
        jp $66f6
irq_done:
        ld a,(saved_clock)
        nextreg 7,a
        pop af
        ei
        ret
saved_clock: db 0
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
        ASSERT $ < $3000
        ORG $3000
widths: ds 256
metadata: ds 512
room_colours: ds 1 + 5*151
        SAVEBIN "batman_colour.bin",start,$-start

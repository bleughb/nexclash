; Opening playfield, 160 by 96. The native plotter writes its clipped pose
; and XOR effects into game RAM. The visible ink comes from real 4-bit
; patterns over a black Layer 2 window. Keep all other scenery on the ULA.
ship_tiles:
        ld a,(ship_started)
        or a
        jr nz,.ready
        inc a
        ld (ship_started),a
        nextreg $12,40
        nextreg $1c,1
        nextreg $18,48
        nextreg $18,207
        nextreg $18,0
        nextreg $18,95
        nextreg $43,$10
        nextreg $40,0
        nextreg $41,0
        nextreg $43,$20
        nextreg $69,$80
.ready: ld hl,ship_addresses
        ld (ship_entry),hl
        ld hl,ship_cached
        ld (ship_cache_ptr),hl
        xor a
.tile:  ld (ship_slot),a
        ld hl,(ship_entry)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (ship_entry),hl
        ex de,hl
        ld de,ship_bits
        DUP 2, half
        DUP 8
        ldi
        ldi
        dec l
        dec l
        inc h
        EDUP
        IF half == 0
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        ENDIF
        EDUP
        ld hl,(ship_cache_ptr)
        ld de,ship_bits
        ld b,32
.check: ld a,(de)
        cp (hl)
        jr nz,.changed
        inc hl
        inc de
        djnz .check
        jr .next
.changed:
        ld hl,ship_bits
        ld de,(ship_cache_ptr)
        ld bc,32
        ldir
        ld hl,ship_bits
        xor a
        DUP 32
        or (hl)
        inc hl
        EDUP
        or a
        call nz,ship_upload
        jr nz,.next
        ld a,(ship_slot)
        nextreg $34,a
        nextreg $38,0
.next:  ld hl,(ship_cache_ptr)
        ld de,32
        add hl,de
        ld (ship_cache_ptr),hl
        ld a,(ship_slot)
        inc a
        cp 60
        jp nz,.tile
        ret

ship_upload:
        ld a,(ship_slot)
        rrca
        ld bc,$303b
        out (c),a
        ld de,ship_bits
        ld b,32
.byte:  ld a,(de)
        inc de
        ld l,a
        ld h,high ship_pairs
        DUP 4, pair_no
        ld a,(hl)
        out ($5b),a
        IF pair_no < 3
        inc h
        ENDIF
        EDUP
        djnz .byte
        ld a,(ship_slot)
        nextreg $34,a
        ld l,a
        ld h,high ship_x
        ld a,(hl)
        nextreg $35,a
        inc h
        ld a,(hl)
        nextreg $36,a
        nextreg $37,0
        ld a,l
        srl a
        or $c0
        nextreg $38,a
        ld a,l
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        or a                         ; NZ: the tile was uploaded
        ret

; Switch the ROM while executing in RAM. The erase loop tests off-screen
; bytes for zero before advancing its PRNG. Its writes to ROM stay ignored.
ship_erase_native:
        nextreg $8c,$90
        call .original
        nextreg $8c,$80
        ret
.original:
        ld hl,($7348)
        jp $6de3

ship_started: db 0
ship_slot: db 0
ship_entry: dw 0
ship_cache_ptr: dw 0
ship_bits: ds 32
ship_addresses:
        DUP 60, tile
        dw $4006 + ((tile / 10) / 4) * $800 + ((tile / 10) & 3) * 64 + (tile % 10) * 2
        EDUP
        ALIGN 256
ship_x:
        DUP 60, tile
        db 80 + (tile % 10) * 16
        EDUP
        ALIGN 256
ship_y:
        DUP 60, tile
        db 32 + (tile / 10) * 16
        EDUP
        ALIGN 256
ship_pairs:
        DUP 4, pair_no
        DUP 256, bitmap_value
        db $11 + (((bitmap_value >> (7 - pair_no*2)) & 1)*$e0) + (((bitmap_value >> (6 - pair_no*2)) & 1)*$0e)
        EDUP
        EDUP
ship_cached: ds 60 * 32

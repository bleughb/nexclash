; Trantor diagnostic. The title and death draw calls bracket a pure XOR pass.
; The original bitmap remains at $6400. Find the net coverage before publishing.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $386e

        MACRO WORK_ENTER
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg $54,30
        ENDM
        MACRO WORK_LEAVE
        nextreg $54,4
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ENDM

capture_gate:
        WORK_ENTER
        ld hl,$6400
        ld de,before
        ld bc,4096
        ldir
        WORK_LEAVE
        jp $dde8

present_gate:
        call $d53a
        WORK_ENTER
        call particles
        WORK_LEAVE
        ret

; During a title/death sequence the post-copy XOR erases only the logical
; buffer. Retire the hardware slots at the exit, after the final visible copy.
title_exit:
        WORK_ENTER
        call hide_all
        WORK_LEAVE
        xor a
        ld ($db01),a
        jp $e640

death_exit:
        WORK_ENTER
        call hide_all
        WORK_LEAVE
        jp $e33a

        INCLUDE "trantor_owners.asm"
; Run the native mirror and bit shifts at the caller clock. Raw copies and
; ownership work use the surrounding fast window. The IRQ thunk ends at $fe2b.
shift_suspended EQU $fe2c
shift_begin:
        push af
        xor a
        ld (shift_suspended),a
        bit 0,(ix+13)
        call nz,suspend
        pop af
        push hl
        push af
        ld a,(ix+13)
        jp $ebd7
rotate_begin:
        ld a,(shift_suspended)
        or a
        call z,suspend
        pop af
        and 7
        jp $ebf4
suspend:
        push hl
        ld hl,($feff)
        ld a,h
        cp $fe
        jr nz,.done
        ld a,l
        cp $20
        jr nz,.done
        call fast_end
        ld a,1
        ld (shift_suspended),a
.done:  pop hl
        ret
shift_end:
        push af
        ld a,(shift_suspended)
        or a
        call nz,fast_start
        pop af
        jp object_gate

rom_end:
        ASSERT rom_end < $3d00
        SAVEBIN "trantor_rom.bin",$386e,rom_end-$386e

        ORG $8000
particles:
        ; One net toggle per odd hit. Even repeated hits recover the exact
        ; underlying sample, including pixels whose original bitmap bit was one.
        ld hl,$6400
        ld de,before
        ld c,16
.parity_page:
        ld b,0
.parity:ld a,(de)
        xor (hl)
        ld (de),a
        inc hl
        inc de
        djnz .parity
        dec c
        jr nz,.parity_page
        xor a
        ld (tile_id),a
        ld hl,before
.tile:  ld (mask_base),hl
        ld de,31
        xor a
        DUP 16
        or (hl)
        inc hl
        or (hl)
        add hl,de
        EDUP
        or a
        jr nz,.draw
        ld a,(tile_id)
        nextreg $34,a
        nextreg $38,0
        jr .next
.draw:  call pack_tile
        call publish
.next:  ld hl,(mask_base)
        inc hl
        inc hl
        ld a,(tile_id)
        inc a
        cp 128
        ret z
        ld (tile_id),a
        and 15
        jr nz,.tile
        ld de,480
        add hl,de
        jr .tile

pack_tile:
        ld hl,(mask_base)
        ld de,packed
        ld b,16
.row:   push bc
        push hl
        call pack_byte
        inc hl
        call pack_byte
        pop hl
        ld bc,32
        add hl,bc
        pop bc
        djnz .row
        ret

; Return HL unchanged, DE advanced by four packed bytes. C=source mask,
; B=final bitmap, colours come from the original cell's ink and paper.
pack_byte:
        push hl
        ld a,(hl)
        or a
        jr nz,.used
        DUP 4
        ld (de),a
        inc de
        EDUP
        pop hl
        ret
.used:  ld c,a
        ld a,h
        sub high before
        add a,$64
        ld h,a
        ld b,(hl)
        ld a,h
        sub $64
        ld h,0
        push bc
        ld c,a
        ld b,0
        ld a,l
        and 31
        ld l,c
        DUP 5
        add hl,hl
        EDUP
        ld c,a
        add hl,bc
        ld bc,$6100
        add hl,bc
        ld a,(hl)
        ld l,a
        ld h,high ink_table
        ld a,(hl)
        ld (ink_value),a
        inc h
        ld a,(hl)
        ld (paper_value),a
        pop bc
        push de
        ld hl,nibbles
        DUP 8
        xor a
        rlc b
        rlc c
        jr nc,2f
        bit 0,b
        jr z,1f
        ld a,(ink_value)
        jr 2f
1:      ld a,(paper_value)
2:      ld (hl),a
        inc hl
        EDUP
        pop de
        ld hl,nibbles
        DUP 4
        ld a,(hl)
        swapnib
        inc hl
        or (hl)
        inc hl
        ld (de),a
        inc de
        EDUP
        pop hl
        ret
; Colours for the eight unrolled pixels of this byte.
ink_value: db 0
paper_value: db 0

publish:
        ld hl,packed
publish_from:
        ld a,(tile_id)
        rrca
        ld bc,$303b
        out (c),a
        ld bc,$805b
        otir
        ld a,(tile_id)
        nextreg $34,a
        and 15
        swapnib
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,(tile_id)
        and $70
        add a,96                ; sprite origin 32 + first playfield line 64
        nextreg $36,a
        ld a,(tile_id)
        srl a
        or $c0
        nextreg $38,a
        ld a,(tile_id)
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ret

hide_all:
        xor a
.loop:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.loop
        ret

tile_id: db 0
mask_base: dw 0
nibbles: ds 8
packed: ds 128
        ALIGN 256
ink_table: ds 256
paper_table: ds 256
        INCLUDE "trantor_draw.asm"
work_end:
before EQU $9000
        ASSERT work_end <= before
        SAVEBIN "trantor_work.bin",$8000,work_end-$8000

        ORG $d000
setup:  ; The dissolve reads above the visible top of the screen, into
        ; Sinclair ROM. Give it a read-only copy without hooks or boot data.
        nextreg $8c,$d0
        nextreg $54,25
        ld hl,$8000
        ld de,0
        ld bc,$2000
        ldir
        nextreg $54,24
        ld hl,$8000
        ld de,$2000
        ld bc,$2000
        ldir
        ld hl,$386e
        ld bc,rom_end-$386e
.fill:  ld (hl),$ff
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.fill
        nextreg $8c,0
        nextreg $54,30
        call hide_all
        nextreg $54,4
        nextreg $43,$20
        nextreg $40,0
        ld hl,palette
        ld b,16
.colour:ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .colour
        nextreg $4b,0
        nextreg $15,1
        ; NEXLOAD uses $5b00. Reconstruct it from runs in the supplied
        ; snapshot's mapped RAM, without embedding loader/game bytes in bank 10.
        ld ix,printer_runs
        ld de,$5b00
.run:   ld c,(ix+2)
        ld b,0
        ld a,c
        or a
        ret z
        ld l,(ix+0)
        ld h,(ix+1)
        ldir
        inc ix
        inc ix
        inc ix
        jr .run
; zero transparent, one opaque black, then the seven normal and seven bright inks.
palette: db 0,0,$02,$a0,$a2,$14,$16,$b4,$b6,$03,$e0,$e7,$1c,$1f,$fc,$ff
printer_runs:
        SAVEBIN "trantor_setup.bin",setup,$-setup


        ORG $8000
        INCLUDE "trantor_ship.asm"
        ASSERT $ <= $a000
        SAVEBIN "trantor_ship.bin",$8000,$-$8000

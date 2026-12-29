; Trantor diagnostic. The title and death draw calls bracket a pure XOR pass.
; The original bitmap remains at $6400. Find the net coverage before publishing.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"      ; macros only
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
 ; Only an ordinary composer installs this beeper wrapper. The title and
; HUD keep their own interrupt handlers. Save the selected register and
; slot 4 across a clock reading, including IRQs inside an atlas compare.
inner_irq EQU $fe2c
paced_irq:
        nextreg $52,84
        jp irq_private_entry
paced_return:
        nextreg $52,84
        jp irq_private_return
irq_to_native:
        nextreg $52,10
        jp inner_irq
irq_to_game:
        nextreg $52,10
        nextreg 7,3
        ret
read_irq_clock:
        push af
        push bc
        push de
        ld bc,$243b
        in a,(c)
        push af
        ld a,$54
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg $54,30
        call .invoke
        pop af
        nextreg $54,a
        pop af
        ld bc,$243b
        out (c),a
        pop de
        pop bc
        pop af
        ret
.invoke:jp (hl)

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
        ds $9200-$
        ; The game handler and its beeper data are outside slot 5.
        ; Keep slot 4 on the work page and expand the eight independent bits.
xor_pair:
        nextreg $55,a
        ld d,h
        set 7,d
        set 5,d
        ld e,l
        DUP 8
        rlc c
        rlc b
        jr nc,3f
        ld a,(hl)
        and $fe
        cp ixl
        jr z,1f
        ld a,(hl)
        ld (de),a
        ld a,c
        and 1
        or ixl
        jr 2f
1:      ld a,(de)
2:      ld (hl),a
3:      inc l
        inc e
        EDUP
        nextreg $55,5
        ret
; IX+12..19 mirror the native caller and its saved object IX.
native_private:
        ld hl,($3100)
        ld de,$3000
        ld bc,8
        ldir
        ld ix,0
        add ix,sp
        ld hl,($3000)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld bc,($3100)
        ld a,l
        ld (bc),a
        inc bc
        ld a,h
        ld (bc),a
        ld hl,native.done
        push hl
        push de
        ld l,(ix+4)
        ld h,(ix+5)
        ld e,(ix+6)
        ld d,(ix+7)
        ld c,(ix+8)
        ld b,(ix+9)
        ld a,(ix+11)
        ret
        INCLUDE "trantor_pace.asm"
        INCLUDE "trantor_strips.asm"
irq_ram_image:
        DISP $4100
irq_private_entry:
        ld ($4000),sp
        ld sp,$5ffe
        nextreg 7,3
        push hl
        ld hl,hlib_pace_hold
        call read_irq_clock
        pop hl
        ld ($4002),hl
        ld sp,($4000)
        pop hl
        ld ($4004),hl
        ld hl,paced_return
        push hl
        ld hl,($4002)
        jp irq_to_native
irq_private_return:
        ld ($4002),hl
        ld sp,$5ffe
        ld hl,hlib_pace_resume
        call read_irq_clock
        ld hl,($4004)
        ld sp,($4000)
        inc sp
        inc sp
        push hl
        ld hl,($4002)
        jp irq_to_game
        ENT
irq_ram_end:
        ASSERT $ <= shown_kind
        SAVEBIN "trantor_work.bin",$8000,$-$8000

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

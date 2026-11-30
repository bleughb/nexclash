; The list lives in the unused second half of page 30. The setup at
; $d000 executes in the boot bank, never in this page.
cell_count EQU $d100
full_copy EQU $d101
current_cell EQU $d102
glyph_open EQU $d104
glyph_speed EQU $d105
transfer_speed EQU $d106
cell_list EQU $d200
; Fallback when the foreground packet cannot be built. A short cell list
; copies eight bitmap bytes and the attribute. Carry requests full DMA.
sparse_ok: db 0
copy_cells:
        ld a,(sparse_ok)
        or a
        jr z,.full
        ld a,(refresh)
        cp 2
        jr z,.full
        ld a,(full_copy)
        ld hl,glyph_open
        or (hl)
        jr nz,.full
        ld a,(cell_count)
        cp 48
        jr nc,.full
        or a
        ret z
        ld b,a
        ld hl,cell_list
.cell:  ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        push hl
        ld h,d
        ld l,e
        ld a,d
        add a,$60
        ld d,a
        DUP 7
        ld a,(hl)
        ld (de),a
        inc h
        inc d
        EDUP
        ld a,(hl)
        ld (de),a
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        add a,$60
        ld d,a
        ld a,(hl)
        ld (de),a
        pop hl
        djnz .cell
        or a
        ret
.full:  scf
        ret
; A beeper loop touches neither bitmap nor sprites. Once the pending
; picture has actually reached the border, use the original 48K interrupt
; handler for the rest of the tone. The foreground restores image 0 on exit.
tone_open EQU $d108
quiet_irq:
        ld a,(refresh)
        or a
        ret nz
        nextreg $8c,$80
        ret
finish_glyph:
        ld a,1
        ld (locked),a
        call reconcile_packet
        call stage_glyph
        push hl
        push de
        ld hl,(current_cell)
        call queue_cell
        pop de
        pop hl
        xor a
        ld (glyph_open),a
        push hl
        ld hl,print_count
        inc (hl)
        jr nz,.counted
        inc hl
        inc (hl)
.counted:
        pop hl
        xor a
        ld (locked),a
        inc a
        ld (refresh),a
        ld a,(glyph_speed)
        ret
pending_count EQU $d109
pending_tiles EQU $d300
pattern_dma: db $83,$c3,$7d
pattern_source: dw 0,128
        db $14,$28,$ad
        dw $005b
        db $82,$cf,$87
pattern_end:

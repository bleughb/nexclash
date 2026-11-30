; Work page 31 occupies slot 4 at turbo. Each queued aligned screen word
; holds its latest value. A later producer updates the same entry.
packet_plot:
        ; Only the current rectangle needs new values. Previously queued
        ; words keep their entries until the next complete presentation.
        nextreg $57,1
        ld a,($e72f)
        neg
        add a,175
        ld (plot_y),a
        ld a,($e752)
        ld b,a
        ld a,($e759)
        ld c,a
        nextreg $57,46
        call seal_tail
.row:   push bc
        ld a,(plot_y)
        ld l,a
        and $c0
        rrca
        rrca
        rrca
        ld h,a
        ld a,l
        and 7
        or h
        or $40
        ld h,a
        ld a,l
        and $38
        add a,a
        add a,a
        ld l,a
        ld a,(first_x)
        or l
        ld l,a
        and 1
        add a,c
        inc a
        srl a
        ld b,a
        res 0,l
.word:  push bc
        call queue_word
        pop bc
        inc l
        inc l
        djnz .word
        ld hl,plot_y
        inc (hl)
        pop bc
        djnz .row
        jp packet_sprites
plot_y: db 0
packet_glyph:
        call seal_tail
        ld hl,(current_cell)
        call inspect_cell
        jp packet_sprites
packet_restore:
        ; Refresh already queued values first. A restore can put a word
        ; back to the displayed value after an earlier plot queued it.
        call seal_tail
        ld hl,packet_words
.queued:
        ld a,(hl)
        cp $21
        jr nz,.compare
        inc hl
        push hl
        inc hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        sub $60
        ld d,a
        inc hl
        ex (sp),hl
        ld a,(de)
        ld (hl),a
        inc e
        inc hl
        ld a,(de)
        ld (hl),a
        pop hl
        jr .queued
.compare:
        ld hl,$4000
        ld de,$a000
.scan:  ld a,(de)
        cp (hl)
        jr nz,.changed
        inc l
        inc e
        ld a,(de)
        cp (hl)
        jr nz,.second
        inc hl
        inc de
        bit 4,h
        jr z,.scan
        jp packet_sprites
.second:
        dec l
        dec e
.changed:
        push de
        call queue_word
        pop de
        inc l
        inc hl
        inc e
        inc de
        bit 4,h
        jr z,.scan
        jp packet_sprites

; After the native LDIR, a restored room often differs in just a few
; attributes. Use the word packet there. For dense changes retain a DMA
; range from the first to the last changed word.
packet_attrs:
        call seal_tail
        ld hl,$5840
        ld de,$b840
        ld bc,$017e
        push hl
        ld hl,0
        ld (attr_start),hl
        ld (attr_count),hl
        pop hl
.check: ld a,(de)
        cp (hl)
        jr z,.next
        push hl
        ld hl,(attr_count)
        inc hl
        ld (attr_count),hl
        ld a,l
        dec a
        or h
        pop hl
        jr nz,.last
        ld (attr_start),hl
.last:  ld (attr_end),hl
.next:  inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.check
        ld hl,(attr_count)
        ld a,h
        or a
        ret nz
        ld a,l
        cp 49
        ret nc
        ld hl,$5840
.words: call queue_word
        inc hl
        inc hl
        ld a,h
        cp $59
        jr nz,.words
        ld a,l
        cp $be
        jr nz,.words
        ld hl,0
        ld (attr_start),hl
        jp use_raw_words
attr_count: dw 0

packet_sprites:
        ld a,(pending_count)
        ld hl,pending_tiles
        ld de,packet_registers
        or a
        jr z,.seal
        ld b,a
.tile:  push bc
        ld c,(hl)
        inc hl
        push hl
        ld a,c
        ld b,$34
        call append_reg
        ld b,0
        ld hl,active_tiles
        add hl,bc
        ld a,(hl)
        or a
        jr z,.hide
        ld hl,preloaded
        add hl,bc
        ld a,(hl)
        or a
        jr z,.fallback
        ld hl,binding
        add hl,bc
        ld c,(hl)
        ld a,c
        and 1
        rrca
        rrca
        or $80
        ld b,$39
        call append_reg
        ld a,c
        srl a
        or $c0
.hide:  ld b,$38
        call append_reg
        pop hl
        pop bc
        djnz .tile
.seal:  ld a,$c9
        ld (de),a
        jp use_raw_words
.fallback:
        pop hl
        pop bc
        ld a,1
        ld (full_copy),a
        ret
append_reg:
        push af
        ld a,$ed
        ld (de),a
        inc de
        ld a,$91
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        pop af
        ld (de),a
        inc de
        ret

inspect_cell:
        res 0,l
        DUP 8
        call queue_word
        inc h
        EDUP
        ld a,h
        sub 8
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
; The two bytes at $E000 + (source - $4000) are a hint to the queued
; immediate. Validate the address against the live packet after each reset.
queue_word:
        push hl
        ld c,(hl)
        inc l
        ld b,(hl)
        dec l
        ld a,h
        add a,$a0
        ld h,a
        ld e,(hl)
        inc l
        ld d,(hl)
        dec l
        ld a,d
        cp high packet_words
        jr c,.new
        ld hl,(packet_tail)
        or a
        sbc hl,de
        jr c,.new
        jr z,.new
        ; Each entry is LD HL,nn / LD (shadow),HL. A repeated pointer
        ; is valid only for the same destination, even after re-use.
        ex de,hl                ; DE was the immediate-value pointer
        inc hl
        inc hl
        inc hl
        pop de
        ld a,(hl)
        cp e
        jr nz,.again
        inc hl
        ld a,d
        add a,$60
        cp (hl)
        jr nz,.again
        dec hl
        dec hl
        dec hl
        ld (hl),b
        dec hl
        ld (hl),c
        ex de,hl
        ret
.again: push de
.new:   pop hl
        push hl
        ld a,h
        add a,$60
        ld h,a
        ld a,(hl)
        cp c
        jr nz,.emit
        inc l
        ld a,(hl)
        cp b
        jr nz,.emit
        pop hl
        ret
.emit:  pop de
        ld hl,(packet_tail)
        ld a,h
        cp $9f
        jr nc,.full
        ld (hl),$21
        inc hl
        push de
        ld a,d
        add a,$a0
        ld d,a
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        pop de
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),$22
        inc hl
        ld (hl),e
        inc hl
        ld a,d
        add a,$60
        ld (hl),a
        inc hl
        ld (hl),$c9
        ld (packet_tail),hl
        ex de,hl
        ret
.full:  ld a,1
        ld (full_copy),a
        ex de,hl
        ret

seal_tail:
        ld hl,(packet_tail)
        ld (hl),$c9
        ret

use_raw_words:
        ld a,$c3
        ld (packet_compact),a
        ld hl,packet_words
        ld (packet_compact+1),hl
        ret
compact_words:
        call seal_tail
        ld de,packet_compact
        ld hl,packet_words
.next:  ld a,(hl)
        cp $21
        jr nz,.end
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ld a,(hl)
        cp c
        jr z,.lo_same
        inc l
        ld a,(hl)
        dec l
        cp b
        jr z,.one
        ld a,$21
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        ld a,$22
        jr .destination
.lo_same:
        inc l
        ld a,(hl)
        cp b
        jr z,.skip
        ld c,b
.one:   ld a,$3e
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,$32
.destination:
        ld (de),a
        inc de
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
.skip:  pop hl
        inc hl
        ld a,d
        cp high compact_end
        jr c,.next
        ; The unsimplified list remains valid for a larger scene.
        ld a,$c3
        ld (packet_compact),a
        ld hl,packet_words
        ld (packet_compact+1),hl
        ret
.end:   ld a,$c9
        ld (de),a
        ret

flush_packet:
        ld a,(glyph_open)
        ld hl,attr_stream
        or (hl)
        jr nz,.copy
        ld hl,(packet_tail)
        ld de,packet_words+48*6
        or a
        sbc hl,de
        jr nc,.flip
        ld hl,(attr_start)
        ld a,h
        or a
        jr z,.copy
.flip:  ld a,1
        ld (live_screen),a
        call flush_bindings
        xor a                   ; completed bank 5 is ready for scanout
        ret
.copy:  call flush_screen
        call flush_bindings
        ld a,$40
        ret

flush_screen:
        ld hl,(packet_tail)
        ld (hl),$c9
        ld de,packet_words
        or a
        sbc hl,de
        call nz,packet_compact
        ld hl,packet_words
        ld (packet_tail),hl
        ld (hl),$c9
        ld a,$c9
        ld (packet_compact),a
        ld a,(glyph_open)
        or a
        call nz,copy_open_cell
        ld hl,(attr_start)
        ld a,h
        or a
        jp nz,flush_attrs
        ret

flush_bindings:
        ld a,(pending_count)
        or a
        jr z,.clean
        call packet_registers
        ld a,1
        ld (tone_committed),a
.clean: xor a
        ld (cell_count),a
        ld (noncell_changes),a
        ret
sync_hidden:
        call flush_screen
        nextreg $69,$40
        xor a
        ld (live_screen),a
        ret

; A scenery PO-CHAR may be interrupted between its original scanline
; stores. Read the live bytes, including its attribute, at this border.
copy_open_cell:
        ld hl,(current_cell)
        ld e,l
        ld a,h
        add a,$60
        ld d,a
        DUP 8
        ld a,(hl)
        ld (de),a
        inc h
        inc d
        EDUP
        ld a,h
        sub 8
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
        ret

area_dma: db $83,$c3,$7d
area_source: dw 0
area_length: dw 0
        db $54,2,$50,2,$ad
area_dest: dw 0
        db $82,$cf,$87
area_dma_end:

flush_attrs:
        ld de,(attr_end)
        ld a,(attr_stream)
        cp 2
        jr nz,.linear
        ; The compiled clear visits 28 columns in each 32-column row.
        ; Keep the last address live across the IRQ preceding its store.
        ld (attr_start),de
        jr .range
.linear:
        or a
        jr z,.closed
        inc de
        ld (attr_start),de
        dec de
        jr .range
.closed: ld bc,0
        ld (attr_start),bc
.range: push hl
        ex de,hl
        or a
        sbc hl,de
        jr c,.empty
        inc hl
        ld b,h
        ld c,l
        pop hl
        ld e,l
        ld a,h
        add a,$60
        ld d,a
        ld a,b
        or a
        jr nz,.dma
        ld a,c
        cp 16
        jr nc,.dma
        ; Jump into a 15-byte burst at the length of this dirty span.
        neg
        add a,15
        add a,a
        ld (.short+1),a
.short: jr .burst
.burst: DUP 15
        ldi
        EDUP
        ret
.empty: pop hl
        ret
.dma:   ld (area_source),hl
        ld (area_length),bc
        ld (area_dest),de
        ld hl,area_dma
        ld bc,(area_dma_end-area_dma)*256+$6b
        DUP area_dma_end-area_dma
        outi
        EDUP
        ret
packet_code_end:
packet_compact EQU $8400
compact_end EQU $8a00
cell_hint EQU $8b00
packet_registers EQU $8c00
packet_words EQU $9300
        ASSERT packet_code_end <= packet_compact
        ASSERT compact_end+6 <= cell_hint
        ASSERT packet_registers + 128*12+1 <= packet_words

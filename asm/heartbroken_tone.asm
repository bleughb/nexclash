; The foreground beeper leaves both screens stationary. Build the short
; bank-7 change list while bank 5 is complete and before the first OUT.
; No visible state changes until the IRQ executes the finished list.
tone_cells_ready: db 0
tone_stores EQU $db80
tone_committed: db 0
tone_pad: db 0
open_tone:
        ld a,1
        ld (locked),a
        call reconcile_packet
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        push ix
        ld ix,0
        ld a,1
        ld (tone_pad),a
        call prepare_tone_cells
        pop ix
        nextreg $55,5
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        ld a,1
        ld (tone_open),a
        xor a
        ld (locked),a
        call quiet_irq
        ret

prepare_tone_cells:
        xor a
        ld (tone_cells_ready),a
        ld a,(refresh)
        cp 1
        ret nz
        ld a,(noncell_changes)
        or a
        ret nz
        ld hl,(attr_start)
        ld a,h
        or a
        ret nz
        ld a,(sparse_ok)
        or a
        ret z
        ld a,(full_copy)
        or a
        ret nz
        ld a,(cell_count)
        cp 31
        jp nc,.large
        ld a,(pending_count)
        cp 9
        jp nc,.large
        ld a,(cell_count)
        ld b,a
        nextreg $55,14
        ld de,tone_stores
        ld hl,cell_list
        or a
        jr z,.finish
.cell:  ld a,d
        cp $df                  ; space for one glyph, eight bindings and padding
        ret nc
        ld a,(hl)
        inc l
        ld c,(hl)
        inc l
        push hl
        ld h,c
        ld l,a
        DUP 8
        call tone_byte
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
        call tone_byte
        pop hl
        djnz .cell
.finish:
        ld a,(pending_count)
        cp 33
        ret nc
        or a
        jr z,.seal
        ld b,a
        ld hl,pending_tiles
.tile:  push bc
        push hl
        ld a,(hl)
        ld c,a
        ld b,$34
        call emit_nextreg
        push de
        ld e,c
        ld d,0
        ld hl,active_tiles
        add hl,de
        ld a,(hl)
        or a
        jr z,.hide
        ld hl,preloaded
        add hl,de
        ld a,(hl)
        or a
        jr z,.fallback
        ld hl,binding
        add hl,de
        ld c,(hl)
        pop de
        ld a,c
        and 1
        rrca
        rrca
        or $80
        ld b,$39
        call emit_nextreg
        ld a,c
        srl a
        or $c0
        jr .attr
.hide:  pop de
.attr:  ld b,$38
        call emit_nextreg
        pop hl
        inc hl
        pop bc
        djnz .tile
; At the 3.5 MHz game entry clock the original no-key IM 1 is 882 T.
; The ready path takes 551 T before the command cost. Each emitted store
; pair or immediate NEXTREG costs 20 turbo ticks. Spend the balance in
; four-tick NOPs. A list larger than the budget goes straight to RET.
.seal:  ld a,(tone_pad)
        or a
        jr z,.return
        push de
        push ix
        pop hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        ld hl,662
        or a
        sbc hl,de
        pop de
        jr c,.return
        ; Eight NOPs are 32 turbo clocks. Emit a counted 32-clock loop
        ; for the coarse delay, then at most nine individual NOPs.
        ld a,h
        or a
        jr nz,.coarse
        ld a,l
        cp 10
        jr c,.pad
.coarse:
        dec hl
        dec hl
        ld a,l
        and 7
        push af
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,$06                ; LD B,count
        ld (de),a
        inc de
        ld a,l
        ld (de),a
        inc de
        ld hl,delay_bytes
        ld bc,delay_bytes_end-delay_bytes
        ldir
        pop af
        ld l,a
        ld h,0
.pad:   ld a,h
        or l
        jr z,.return
        xor a
        ld (de),a
        inc de
        dec hl
        jr .pad
.return:
        ld a,$c9
        ld (de),a
        ld a,1
        ld (tone_cells_ready),a
        ret
.fallback:
        pop de
        pop hl
        pop bc
        ret

; A large completed picture already exists in bank 5. Publish its
; bindings and switch the ULA in the same calibrated interrupt. The
; generated store marks the hidden bank for catch-up at the next writer.
.large: ld de,tone_stores
        ld hl,.mark_live
        ld bc,5
        ldir
        ld ix,1
        call .finish
        ld a,(tone_cells_ready)
        or a
        ret z
        xor a
        ld (tone_bank+3),a
        ret
.mark_live:
        ld a,1
        ld (live_screen),a

emit_nextreg:
        inc ix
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

; The original handler owns the interrupt through the rest of the tone.
; Reconcile the visible bindings before the next producer can allocate.
finish_tone:
        ld a,(locked)
        push af
        ld a,1
        ld (locked),a
        call sync_if_live
        ld a,(tone_committed)
        or a
        jr z,.closed
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,(pending_count)
        or a
        jr z,.clean
        ld b,a
        ld hl,pending_tiles
.next:  push bc
        push hl
        ld e,(hl)
        ld d,0
        ld hl,pending
        add hl,de
        ld (hl),0
        call record_binding
        pop hl
        inc hl
        pop bc
        djnz .next
.clean: xor a
        ld (pending_count),a
        ld (tone_committed),a
        ld hl,packet_words
        ld (packet_tail),hl
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
.closed:
        xor a
        ld (tone_open),a
        ld (tone_cells_ready),a
        ld a,$40
        ld (tone_bank+3),a
        pop af
        ld (locked),a
        ret

; The generated loop is 32 clocks per turn. LD B,n and INC HL pay
; eight clocks together after the five-clock shorter final DJNZ.
delay_bytes:
        ld a,0
        jr $+2
        djnz delay_bytes
        inc hl
delay_bytes_end:

; Emit LD A,value / LD (screen address),A for a changed byte.
tone_byte:
        ld c,(hl)
        ld a,h
        add a,$60
        ld h,a
        ld a,c
        cp (hl)
        jr z,.next
        inc ix
        ld a,$3e
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        inc de
        ld a,$32
        ld (de),a
        inc de
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
.next:  ld a,h
        sub $60
        ld h,a
        ret
        ASSERT $deff+9*5+8*12+17 < $e000


; The 400-iteration native delay leaves the logical picture still. Use
; its existing turbo window to prepare an immediate border handoff.
delay_window_open:
        jp hlib_pace_open
delay_window_wait:
        call hlib_pace_wait
        jp finish_tone

; The native 4 KiB LDIR and the owner copy share a single pace window.
; Keep all registers returned by the game's transfer.
transfer_wait:
        push bc
        push de
        push hl
        ld hl,6350
        ld a,(transfer_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        ret

; Page 31 contains the compiled dirty-word list. The CPU and ULA still use
; banks 5 and 7. Foreground calls arrive at turbo with normal slots 4/5.
packet_tail: dw packet_words
attr_start: dw 0
attr_end: dw 0
attr_stream: db 0
live_screen: db 0
noncell_changes: db 0

        MACRO STAGE name,worker
name:   push af
        push bc
        push de
        push hl
        ld hl,worker
        jr stage_common
        ENDM
        STAGE stage_plot,packet_plot
        STAGE stage_restore,packet_restore
        STAGE stage_glyph,packet_glyph
        STAGE stage_attrs,packet_attrs
        STAGE stage_sync,sync_hidden
        STAGE stage_stream,compact_words
stage_common:
        ld (stage_call+1),hl
        nextreg $54,31
        nextreg $55,14
        nextreg $57,46
stage_call: call 0
        nextreg $57,1
        nextreg $55,5
        nextreg $54,4
        pop hl
        pop de
        pop bc
        pop af
        ret

; A prepared sprite binding has gone live. Retire its predecessor before
; another producer edits active_tiles or tries to borrow a free pattern.
reconcile_packet:
        call sync_if_live
        push af
        ld a,(attr_stream)
        cp 2
        jr nz,.bindings
        ; The clear loop calls no producer. Its last column is complete
        ; by the time any figure or glyph reaches this gate.
        xor a
        ld (attr_stream),a
        inc a
        ld (refresh),a
.bindings:
        ld a,(tone_committed)
        or a
        call nz,finish_tone
        pop af
        ret

sync_if_live:
        push af
        ld a,(live_screen)
        or a
        jr z,.done
        push bc
        HLIB_SPEED_IN_SP
        call stage_sync
        HLIB_SPEED_OUT_SP
        pop bc
.done:  pop af
        ret
start_clear:
        push af
        ld a,1
        ld (locked),a
        call sync_if_live
        push hl
        ld hl,$5842
        ld (attr_start),hl
        ld (attr_end),hl
        ld a,2
        ld (attr_stream),a
        jr stream_started
start_attrs:
        push af
        ld a,1
        ld (locked),a
        call sync_if_live
        push bc
        HLIB_SPEED_IN_SP
        call stage_stream
        HLIB_SPEED_OUT_SP
        pop bc
        push hl
        ld hl,$5840
        ld (attr_start),hl
        dec hl
        ld (attr_end),hl
        ld a,1
        ld (attr_stream),a
stream_started:
        ld a,2
        ld (refresh),a
        ld (noncell_changes),a
        xor a
        ld (tone_cells_ready),a
        ld (locked),a
        pop hl
        pop af
        ret

packet_commit:
        ld a,(full_copy)
        or a
        scf
        ret nz
        ld bc,$243b
        ld a,$54
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg $54,31
        call flush_packet
        ld e,a
        pop af
        nextreg $54,a
        ld a,e
        or a
        ret

; The outer IM 1 already saved BC, DE, HL, slot 6, the port selector
; and the foreground clock. A dirty non-tone interrupt can use that frame.
dirty_irq:
        pop hl                  ; discard irq_non_tone's return
        ld hl,14
        add hl,sp
        ld a,(hl)
        inc hl
        cp $2c
        jr nz,.keys
        ld a,(hl)
        cp $ff
        jr nz,.keys
        ld hl,2
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec de
        ld (attr_end),de
.keys:  ld hl,($5c78)
        inc hl
        ld ($5c78),hl
        ld a,h
        or l
        jr nz,.scan
        inc (iy+$40)
.scan:  call $02bf
        ld bc,$243b
        ld a,$55
        out (c),a
        inc b
        in a,(c)
        push af
        ld hl,(HLIB_V_PACE+16)
        ld a,h
        or a
        jr nz,.skip
        ld a,l
        cp 192
        jr c,.skip
        cp 254
        jr nc,.skip
        call present_commit
.skip:
        pop af
        nextreg $55,a
        ; 48K frame pulse at ULA line 248. Return in the native service
        ; window; test both bounds before polling so a late IRQ never wraps.
        ld bc,$243b
        ld a,$1f
        out (c),a
        inc b
.wait:  in a,(c)
        cp 248
        jr c,.done
        cp 251
        jr c,.wait
.done:  ld hl,HLIB_V_PACE+16
        sub (hl)
        ld e,a
        ld d,0
        ld hl,(HLIB_V_PACE+14)
        add hl,de
        ld (HLIB_V_PACE+14),hl
        jp dirty_irq_exit

close_attrs:
        push af
        push bc
        HLIB_SPEED_IN_SP
        ld a,1
        ld (locked),a
        call reconcile_packet
        call stage_attrs
        xor a
        ld (locked),a
        HLIB_SPEED_OUT_SP
        pop bc
        push hl
        push af
        ld a,1
        ld (refresh),a
        xor a
        ld (attr_stream),a
        pop af
        pop hl
        pop af
        ret


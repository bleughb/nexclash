        DEVICE ZXSPECTRUMNEXT
        ORG $D000
; NEXLOAD may have used the printer buffer. In the original 48K main dump,
; bank 0 at $FB9A holds an exact copy. Read it through slot 4 while the
; startup bank and its return address remain mapped at the top of memory.
setup:
        nextreg $54,1
        ld hl,$9B9A
        ld de,$5B00
        ld bc,256
        ldir
        nextreg $54,4

        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        ret
        SAVEBIN "equinox_setup.bin",setup,$-setup

; Keep the diagnostic startup block above independently reproducible.
; The gate lives in the unused upper BASIC ROM area. Only the duration of a
; hook maps the work page over BASIC. Its RET maps the original ROM back.
        ORG $386e
gate_rom:
        MACRO GATE label_
label_: nextreg $51,30
        ds 3,0
        ENDM
        GATE gate_draw
        GATE gate_cell
        GATE gate_room
        GATE gate_screen
        GATE gate_beam
        GATE gate_erase
gate_exit:
        ds 4,0
        ret
font_window:
        ds 4,0
        call native_cell
        nextreg $51,30
        ds 1,0
native_cell:
        push bc
        push hl
        push de
        jp $ceb5
        SAVEBIN "equinox_gates.bin",gate_rom,$-gate_rom

        ORG $d100
sprite_setup:
        call setup
        nextreg $15,1
        nextreg $4b,0
        nextreg $43,$20
        nextreg $40,0
        ld hl,ula_colours
        ld b,16
.palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .palette
        nextreg $43,0
        ld bc,$243b
        ld a,$c0
        out (c),a
        inc b
        in a,(c)
        and 1
        ret nz
        dec b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $ff
        ret z
        cp $30
        ret c
        nextreg $54,30
        ld a,1
        ld (dma_ready+$6000),a
        nextreg $54,4
        ret
; The native Next ULA uses $e7 for bright magenta to avoid transparency.
ula_colours:
        db 0,2,160,162,20,22,180,182,0,3,224,231,28,31,252,255
        SAVEBIN "equinox_spritesetup.bin",sprite_setup,$-sprite_setup

        ORG $2000
work_start:
        INCLUDE "lib/hlib_speed.asm"
        ; Work page is writable. Each hook is non-nesting (native routines
        ; called below never enter another gate, including the clear helper).
        MACRO SAVE_MAIN
        push af
        push bc
        push de
        push hl
        push ix
        ENDM
        MACRO LOAD_MAIN
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        ; Sample R immediately after the native work. Rotation retains bit 7
        ; when the low seven refresh bits wrap. Each entry has a fixed excess
        ; up to its sample and a common fixed exit after LD R,A.
        MACRO NATIVE_R excess
        push af
        ld a,r
        rlca
        sub (2*(excess)) & 255
        rrca
        ld (resume_r),a
        pop af
        ENDM

draw_entry:
        HLIB_SPEED_IN clock
        call open_window
        ld (entry_sp),sp
        ld (new_xy),bc
        ld (old_xy),de
        call native_outer
        NATIVE_R 41
        SAVE_MAIN
        ld a,(new_xy+1)
        and 7
        rlca
        rlca
        rlca
        ld e,a
        ld a,(old_xy+1)
        and 7
        or e
        ld e,a
        ld a,($cc66)
        cp 16
        ld a,e
        jr c,.priced
        jr z,.medium
        or 128
        jr .priced
.medium:or 64
.priced:ld (price_id),a
        ; Native code reads and writes the real ULA at its original addresses.
        ; The two prepared buffers include the third shifted byte at each edge.
        ; The game uses the blank first 16-row pose to fill its fixed draw quota.
        ld a,($cc66)
        cp 32
        jr z,.paint
        ld hl,($cad7)
        ld de,$e710
        or a
        sbc hl,de
        jr nz,.paint
        ld hl,($cae2)
        or a
        sbc hl,de
        jp z,finish
.paint: xor a
        ld (native_brush),a
        ld hl,(entry_sp)
        ld a,(hl)               ; low byte of the CAB3 caller's return PC
        ld e,a
        ld d,high brush_by_return
        ld a,(de)
        cp $ff
        jr nz,.explicit
        ld (native_brush),a     ; HUD and unpainted emitters use native cells
        jr .brush_ready
.explicit:
        or a
        jr nz,.set
        ld a,($cce8)
.set:   call select_brush
.brush_ready:
        ld bc,(old_xy)
        ld hl,($cad7)
        ld de,$cbc6
        call stroke
        ld bc,(new_xy)
        ld hl,($cae2)
        ld de,$cb66
        call stroke
finish:
        call publish
        call close_window
        nextreg $50,$ff
        nextreg $55,5
        LOAD_MAIN
        HLIB_SPEED_OUT clock
        push af
        ld a,(resume_r)
        ld r,a
        pop af
        jp gate_exit

native_outer:
        push hl
        ld hl,$cab2
        jp $cab7

; Map the two-pixel transition atlas for this Spectrum attribute. Each packed
; nibble independently becomes transparent or takes the source ink/paper.
; Pair indices depend only on the incoming art and native result. RGB black
; uses nibble eight, so paper can be opaque over a moving strip.
select_brush:
        and 127
        srl a
        ld d,$a9
        jr nc,.low
        ld d,$b9
.low:   add a,40
        cp 94
        jr c,.map
        add a,2                 ; pages 94-95 hold the Sinclair ROM at startup
.map:   nextreg $55,a
        ld a,d
        ld (pair_page+1),a
        ret

; Use the ahead-of-play pose for normal drawings. Unrecognised source pointers
; use the native shifted bytes. Both paths visit exactly the Z80's ULA addresses.
stroke:
        push de
        ld de,$e6f0
        or a
        sbc hl,de
        jr c,.native
        ld a,h
        cp $0e
        jr c,.bound_ok
        jr nz,.native
        ld a,l
        cp $80
        jr nc,.native
        cp $60
        jr c,.bound_ok
        ld a,($cc66)
        cp 32
        jr z,.native
.bound_ok:
        ld a,l
        and 31
        jr nz,.native
        pop de
        add hl,hl               ; original 32 bytes per pose, atlas 64 bytes
        ld a,h
        or $80
        ld h,a
        push hl
        ld a,b
        and 7
        add a,106
        nextreg $54,a
        ld e,b
        ld d,c
        pixelad
        pop de
        ld a,($cc66)
        ld (rows_left),a
.row:   ld a,(de)
        inc de
        or a
        jr z,.blank
        push hl
        DUP 3
        ld a,(de)
        inc de
        or a
        call nz,change_byte
        inc l
        EDUP
        pop hl
        jr .next
.blank: inc de
        inc de
        inc de
.next:  pixeldn
        ld a,(rows_left)
        dec a
        ld (rows_left),a
        jr nz,.row
        nextreg $54,4
        ret
.native:
        pop de
        call $cc78
        ld a,($cc66)
        ld (rows_left),a
.native_row:
        push hl
        DUP 3
        ld a,(de)
        inc de
        or a
        call nz,change_byte
        inc l
        EDUP
        pop hl
        call $cc69
        ld a,(rows_left)
        dec a
        ld (rows_left),a
        jr nz,.native_row
        ret

; The draw order for a move is old then new, so common ink inherits the new
; brush. The parity mask itself commutes. Apply the entire old image even
; where an opaque tile previously cleared some of its texels.
change_byte:
        bit 5,h
        ret nz
        push de
        push hl
        ld c,a
        ld a,h
        cp $58
        jp nc,byte_done
        ld a,(native_brush)
        or a
        jr z,.pen_ready
        push hl
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        ld a,(hl)
        call select_brush
        pop hl
.pen_ready:
        ld b,(hl)               ; native result chooses source ink or paper
        push bc
        call packed_address
        call dirty
        pop bc
        ld a,c                  ; low source nibble : low native nibble
        swapnib
        xor b
        and $f0
        xor b
        push af
        ld a,b                  ; high source nibble : high native nibble
        swapnib
        xor c
        and 15
        xor c
        ld c,a
pair_page:
        ld b,$a9
        MACRO TWO_PIXELS
        ld a,(bc)               ; table of operations for the two source bits
        ld d,a
        ld e,(hl)               ; previous packed pair, including its colours
        ld a,(de)
        ld (hl),a
        inc hl
        ENDM
        TWO_PIXELS
        inc b
        TWO_PIXELS
        pop af
        ld c,a
        dec b
        TWO_PIXELS
        inc b
        TWO_PIXELS
byte_done: pop hl
        pop de
        ret

; HL = ULA address. Returns tile id in A, its four packed bytes at HL in
; slot zero. The three 8K pages correspond to the three Spectrum thirds.
packed_address:
        ld a,h
        rrca
        rrca
        rrca
        and 3
        add a,32
        nextreg $50,a
        ld a,h
        and 7
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,l
        and 1
        rlca
        rlca
        or d
        ld d,a
        ld a,l
        and $20
        add a,a
        or d
        ld d,a
        ld a,l
        rrca
        and 15
        ld e,a
        ld a,l
        and $c0
        rrca
        rrca
        or e
        ld e,a
        ld a,h
        and $18
        rlca
        rlca
        rlca
        or e
        push af
        ld a,e
        rrca
        ld h,a
        and $80
        or d
        ld l,a
        ld a,h
        and 31
        ld h,a
        pop af
        ret

dirty:
        push hl
        ld h,high dirty_flags
        ld l,a
        bit 0,(hl)
        jr nz,.known
        inc (hl)
        ld hl,(list_tail)
        ld (hl),a
        inc hl
        ld (list_tail),hl
.known: pop hl
        ret

cell_entry:
        HLIB_SPEED_IN clock
        call open_window
        ld (cell_xy),de
        ld (cell_char),bc
        call font_window
        NATIVE_R 45
        SAVE_MAIN
        ld de,(cell_xy)
        ld a,193
        ld (price_id),a
        ld a,(cell_char)
        cp $21
        jr nc,.unclipped
        ld a,194
        ld (price_id),a
        ld a,d
        cp 24
        jp nc,.end
        cp 6
        jr nc,.column
        ld a,196
        ld (price_id),a
        ld a,($cec2)            ; the room builder switches JP C to CEFC
        cp $fc
        jr z,.end
.column:
        ld a,195
        ld (price_id),a
        bit 5,e
        jr nz,.end
        ld a,192
        ld (price_id),a
.unclipped:
        ld a,d
        and $f8
        add a,$40
        ld h,a
        ld a,d
        and 7
        rrca
        rrca
        rrca
        add a,e
        ld l,a
        ld a,h
        cp $58
        jr nc,.end
        call packed_address
        ; An empty, never allocated tile cannot contain figure pixels.
        ld c,a
        push hl
        ld h,high tile_slot
        ld l,a
        ld a,(hl)
        pop hl
        or a
        jr z,.end
        ld a,c
        call dirty
        ld de,4
        xor a
        DUP 8
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        add hl,de
        EDUP
.end:   jp finish
room_entry:
        HLIB_SPEED_IN clock
        call open_window
        call native_room
        NATIVE_R 35
        SAVE_MAIN
        ld a,197
        ld (price_id),a
        ld a,48                 ; keep the upper 48 screen lines (HUD)
        jr clear_from
native_room:
        push hl
        call $9f78
        jp $9f2a
screen_entry:
        HLIB_SPEED_IN clock
        call open_window
        call native_screen
        NATIVE_R 35
        SAVE_MAIN
        ld a,198
        ld (price_id),a
        xor a
        jr clear_from
native_screen:
        push bc
        push de
        push hl
        jp $9f58

clear_from:
        ld (tile_id),a
.loop:  ld a,(tile_id)
        call tile_address
        push hl
        pop de
        inc de
        ld bc,127
        ld (hl),0
        ldir
        ld a,(tile_id)
        ld l,a
        ld h,high tile_slot
        ld a,(hl)
        or a
        ld a,l
        call nz,dirty
        ld a,(tile_id)
        inc a
        ld (tile_id),a
        cp 192
        jr c,.loop
        jp finish
beam_entry:
        ld (beam_mask),a
        pop hl
        xor (hl)
        ld (hl),a
        push hl
        ld hl,$9d7a
        ex (sp),hl
        NATIVE_R 16
        jr beam_change
erase_entry:
        ld (beam_mask),a
        pop hl
        xor (hl)
        ld (hl),a
        push hl
        ld hl,$9dc7
        ex (sp),hl
        NATIVE_R 16
beam_change:
        HLIB_SPEED_IN clock
        call open_window
        SAVE_MAIN
        xor a
        ld (native_brush),a
        ld a,199                ; both laser sites displace POP, XOR, store
        ld (price_id),a
        ld a,$42
        call select_brush
        ld a,(beam_mask)
        call change_byte
        jp finish

tile_address:
        ld e,a
        rlca
        rlca
        and 3
        add a,32
        nextreg $50,a
        ld a,e
        and 63
        rrca
        ld h,a
        and $80
        ld l,a
        ld a,h
        and 31
        ld h,a
        ret

publish:
        ld hl,dirty_list
.next:  ld de,(list_tail)
        ld a,h
        cp d
        jr nz,.item
        ld a,l
        cp e
        jr z,.end
.item:  ld a,(hl)
        inc hl
        push hl
        ld h,high dirty_flags
        ld l,a
        ld (hl),0
        ld (tile_id),a
        call stage_tile
        pop hl
        jr .next
.end:   ld hl,dirty_list
        ld (list_tail),hl
        ld a,(pending_count)
        or a
        ret z
        jp commit_slots

stage_tile:
        call tile_address
        push hl
        ld b,128
        xor a
.scan:  or (hl)
        inc hl
        jr nz,.live
        djnz .scan
        pop hl
        ld a,(tile_id)
        ld l,a
        ld h,high tile_slot
        ld a,(hl)
        or a
        ret z
        dec a
        ld l,a
        ld h,high wanted
        ld (hl),0
        jp mark_slot
.live:  pop hl
        ld a,(tile_id)
        ld e,a
        ld d,high tile_slot
        ld a,(de)
        or a
        jr nz,.assigned
        push hl
        ld hl,slot_tile
.free:  ld a,(hl)
        or a
        jr z,.allocate
        inc l
        bit 6,l
        jr z,.free
        ld a,1
        ld (overflow),a
        pop hl
        ret
.allocate:
        ld a,e
        inc a
        ld (hl),a
        ld a,l
        inc a
        ld (de),a
        pop hl
.assigned:
        dec a
        ld e,a
        ld d,high displayed_half
        ld a,(de)
        xor $80
        or e
        ld d,high wanted
        ld (de),a               ; bit 6 marks a wanted visible binding
        ld a,(de)
        or $40
        ld (de),a
        and $bf
        ld bc,$303b
        out (c),a
        ld a,(dma_ready)
        or a
        jp z,.cpu
        ld (dma_src),hl
        ld hl,dma_job
        ld bc,(dma_end-dma_job)*256+$6b
        otir
        jp .uploaded
.cpu:   ld c,$5b
        ld b,128
        DUP 8
        DUP 16
        outi
        EDUP
        EDUP
.uploaded:
        ld l,e
mark_slot:
        ld h,high pending
        ld a,(hl)
        or a
        ret nz
        inc (hl)
        ld hl,pending_count
        inc (hl)
        ret

; Slots keep a fixed tile until the hide is published, so the old and new
; row ranges coincide. Revisit an unsafe slot on the next hook. Never wait.
commit_slots:
        ld hl,pending
.loop:  ld a,(hl)
        or a
        jr z,.next
        push hl
        ld h,high slot_tile
        ld a,(hl)
        dec a
        ld (tile_id),a
        and $f0
        ld d,a
        ; The original is DI throughout. Read both raster bytes coherently.
        call hlib_line
        ld a,h
        or a
        ld a,l
        jr z,.check
        cp 52
        jr c,.safe
        ld a,254                ; guard rows 0 and 1 at PAL wrap
.check: add a,2
        sub d
        cp 18
        jr c,.later
.safe:  pop hl
        ld (hl),0
        push hl
        ld hl,pending_count
        dec (hl)
        pop hl
        ld a,l
        nextreg $34,a
        ld h,high wanted
        bit 6,(hl)
        jr nz,.show
        nextreg $38,0
        ld h,high slot_tile
        ld a,(hl)
        ld (hl),0
        dec a
        ld e,a
        ld d,high tile_slot
        xor a
        ld (de),a
        jr .next
.show:  ld a,(tile_id)
        and 15
        swapnib
        add a,32
        ld e,0
        rl e
        nextreg $35,a
        ld a,(tile_id)
        and $f0
        add a,32
        nextreg $36,a
        ld a,e
        nextreg $37,a
        ld a,l
        or $c0
        nextreg $38,a
        ld a,(hl)
        and $80
        ld h,high displayed_half
        ld (hl),a
        rrca
        or $80
        nextreg $39,a
        jr .next
.later: pop hl
.next:  ld h,high pending
        inc l
        ld a,(pending_count)
        or a
        ret z
        bit 6,l
        jp z,.loop
        ret

dma_job:
        db $83,$c3,$7d
dma_src: dw 0
        dw 128
        db $14,$28,$ad
        dw $005b
        db $82,$cf,$87
dma_end:
dma_ready: db 0
price_id: db 0
; The original has no ISR. Ignore the variable refresh cost of the line
; reads and keep all game registers, including the alternate set.
open_window:
        push af
        ld a,r
        ld (open_r),a
        push bc
        push de
        push hl
        call hlib_pace_open
        pop hl
        pop de
        pop bc
        ld a,(open_r)
        ld r,a
        pop af
        ret
open_r: db 0

close_window:
        ld a,(price_id)
        ld e,a
        rlca
        rlca
        and 3
        add a,114
        nextreg $54,a
        ld a,e
        and 63
        rrca
        ld h,a
        and $80
        ld l,a
        ld a,h
        and 31
        or $80
        ld h,a
        ld de,(HLIB_V_PACE)
        srl d
        rr e
        srl e
        srl e
        sla e
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        nextreg $54,4
        ex de,hl
        ; Charge the entry at the incoming speed and the fixed outer exit.
        ld de,14                ; sixteenths of a line, 196 stock T-states
        or a
        sbc hl,de
        jr nc,.target
        ld hl,0
.target:ld a,(clock)
        jp hlib_pace_wait

HLIB_V_PACE EQU $3d00
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"

rows_left: db 0
clock:  db 0
resume_r: db 0
entry_sp: dw 0
native_brush: db 0
new_xy: dw 0
old_xy: dw 0
cell_xy: dw 0
cell_char: dw 0
beam_mask: db 0
tile_id: db 0
overflow: db 0
pending_count: db 0
list_tail: dw dirty_list
        ASSERT $ < $3200
        ALIGN 256
dirty_flags: ds 256
tile_slot: ds 256
slot_tile: ds 256
displayed_half: ds 256
wanted: ds 256
pending: ds 256
dirty_list: ds 192
        ALIGN 256
brush_by_return: ds 256
        ASSERT $ < gate_rom
        ORG gate_rom
        MACRO ENTER_WORK destination
        ds 4,0
        jp destination
        ENDM
        ENTER_WORK draw_entry
        ENTER_WORK cell_entry
        ENTER_WORK room_entry
        ENTER_WORK screen_entry
        ENTER_WORK beam_entry
        ENTER_WORK erase_entry
        ASSERT $ = gate_exit
        nextreg $51,$ff
        ds 1,0
        ASSERT $ = font_window
        nextreg $51,$ff
        ds 7,0
        ret
        SAVEBIN "equinox_work.bin",work_start,$-work_start

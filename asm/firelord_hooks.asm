; Firelord actor publisher. The game keeps its native bitmap and attributes.
; The mutable work page is visible only outside the game's borrowed-SP draws.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ; The native instruction pages itself out. At the same address in
        ; private page 35, the return instruction pages the game back in.
        ORG $8133
gate_start:
window_return:
        nextreg $53,11
        nextreg $54,4
        nextreg $53,30
        jp window_work
        ds $8276-$,0
show_return:
        nextreg $53,11
show:   nextreg $54,4
        nextreg $53,30
        jp show_work
        ds $8e28-$,0
clear:  ds 4
        nextreg $53,30
        jp clear_work
        ds $8e44-$,0
clear_return:
        nextreg $53,11
        nextreg $54,4            ; resume inside the original callee at 8E4C
gate_end:
        SAVEBIN "fl_gate.bin",gate_start,gate_end-gate_start

        ORG $6000
work:
        MACRO enter_work target, correction
        nextreg $54,4
        ld (game_sp),sp
        ld sp,private_top
        push af
        ld a,r
        push af
        call target
        pop af
        rlca
        sub correction           ; excess opcode fetches times two, keep R7
        rrca
        ld r,a
        pop af
        ld sp,(game_sp)
        ENDM
window_work:
        enter_work open_window,48
        ld hl,$abcf
        ld b,5
        nextreg $54,35
        jp window_return

open_window:
        push bc
        push de
        push hl
        HLIB_SPEED_IN_ABC caller_speed
        call hlib_pace_open
        call clock_read
        ld (clock_start),hl
        pop hl
        pop de
        pop bc
        ret

show_work:
        enter_work final_list,46
        ld ($829b),sp            ; displaced native instruction
        nextreg $54,35
        jp show_return
clear_work:
        enter_work retire,50
        xor a                    ; displaced XOR A and CALL 8E4C
        push hl
        ld hl,$8e2c
        ex (sp),hl
        nextreg $54,35
        jp clear_return

; 8151 calls the same restore with HL=5BB3 before the actor draw.
; Only the final foreground list (HL=5B00) publishes a sprite set.
final_list:
        ld a,h
        cp $5b
        ret nz
        ld a,l
        or a
        ret nz
        push bc
        push de
        push hl
        ld a,(spare+10)
        or a
        jr z,.unpaced
        call clock_elapsed
        ld a,h
        or l
        jr z,.beam              ; a core without the counter
        ; Native draw at 3.5 MHz versus 28 MHz, including ULA contention.
        ; Subtract the two bank crossings and alternate restore service.
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        or a
        sbc hl,de
        srl d
        rr e
        srl d
        rr e
        add hl,de
        srl d
        rr e
        srl d
        rr e
        or a
        sbc hl,de               ; target = 7 + 3/16 times the elapsed ticks
        ld de,1540
        or a
        sbc hl,de
        jr nc,.positive
        ld hl,0
.positive:
        ld a,(caller_speed)
        or a
        jr z,.scaled
        ld b,a
.scale: srl h
        rr l
        djnz .scale
.scaled:
        push hl
        call present
        pop de
        ld a,(caller_speed)
        nextreg 7,a
        ld bc,0                 ; bounded if the peripheral stops counting
.wait:  push bc
        push de
        call clock_elapsed
        pop de
        pop bc
        or a
        sbc hl,de
        jr nc,.complete
        dec bc
        ld a,b
        or c
        jr nz,.wait
.complete:
        xor a
        ld (spare+10),a
        jr .done
.beam:  call hlib_pace_tick
        ld hl,(spare+2)
        ld a,98
        call hlib_mul8
        push hl
        call present
        pop hl
        ld a,(caller_speed)
        nextreg 7,a
        call hlib_pace_wait
        jr .done
.unpaced:
        call present
.done:  pop hl
        pop de
        pop bc
        ret

clock_elapsed:
        call clock_read
        ex de,hl
        ld hl,(clock_start)
        or a
        sbc hl,de
        ret

; Channel 2 counts the master clock / 16. Channel 3 counts its wraps.
; Check the upper byte twice to avoid a torn read at the wrap.
clock_read:
        ld bc,$1b3b
.retry: in h,(c)
        dec b
        in l,(c)
        inc b
        in a,(c)
        cp h
        jr nz,.retry
        ret

present:
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        xor a
        ld (count),a
        ld hl,cell_cache
        ld (cache_pos),hl
        ld (over_limit),a
        ld hl,paper_rows
        ld (paper_ptr),hl
        inc a
        call mark_restores
        ld ix,$abd3
        ld b,5
.actor: push bc
        call draw
        ld de,24
        add ix,de
        pop bc
        djnz .actor
        ld ix,$ac3c
        call draw
        call publish_paper
        ; Protect this packet until the next attribute commit has completed.
        ; Two bits per pattern track the previous and pending display.
        ld hl,protected
        ld b,128
.release:
        srl (hl)
        inc hl
        djnz .release
        xor a
        call mark_restores
        ld a,(count)
        ld hl,attributes
        call hlib_commit
        nextreg $54,4
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

retire: push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        xor a
        ld hl,attributes
        call hlib_commit
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ret

; Each foreground save covers exactly one ULA cell, including pixels whose
; native value happens to agree with the paint underneath it.
mark_restores:
        ld e,a
        ld hl,$5b00
.loop:  ld c,(hl)
        inc hl
        ld a,(hl)
        or a
        ret z
        rrca
        rrca
        rrca
        and 3
        add a,high covers
        ld b,a
        ld a,e
        ld (bc),a
        ld bc,9
        add hl,bc
        jr .loop

draw:   ld a,(ix+1)
        or a
        ret z
        neg
        add a,191
        ld (top),a
        ld a,(ix+0)
        rrca
        rrca
        rrca
        and 31
        ld (left),a
        ld a,(ix+4)
        and 7
        jr z,.black
        add a,8
        jr .colour
.black: inc a
.colour:ld (group),a
        ld a,(ix-1)
        ld (bands),a
        ld e,(ix+2)
        ld d,(ix+3)
        ld (native),de
.band:  ld a,(left)
        ld (bx),a
        ld b,3
.column:
        push bc
        call paint_cell
        ld hl,(native)
        inc hl
        ld (native),hl
        ld hl,bx
        inc (hl)
        pop bc
        djnz .column
        ld hl,(native)
        ld de,21
        add hl,de
        ld (native),hl
        ld a,(top)
        add a,8
        ld (top),a
        ld hl,bands
        dec (hl)
        jr nz,.band
        ret

; The hash directory selects a bucket. All eight mask bytes must match.
; A missing clipped mask uses individual rows from the same immutable atlas.
lookup:
        ld hl,raw
        ld bc,0
        DUP 8
        ld a,(hl)
        add a,b
        ld b,a
        ld a,(hl)
        xor c
        rlca
        ld c,a
        inc hl
        EDUP
        ld a,b
        and 7
        ld h,a
        ld l,c
        add hl,hl
        add hl,hl
        set 7,h
        nextreg $54,33
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        nextreg $54,a
        ex de,hl
        ld b,(hl)
        inc hl
        inc b
        jr .test
.try:   push hl
        ld de,raw
        ld c,8
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.miss
        inc hl
        inc de
        dec c
        jr nz,.cmp
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        scf
        ret
.miss:  pop hl
        ld de,10
        add hl,de
.test:  djnz .try
        or a
        ret

        MACRO read_row offset
        ld c,(hl)
        inc hl
        inc hl
        inc hl
        ld a,c
        or a
        jr z,2F
        ld a,(bx)
        add a,(ix+offset*2)
        ld e,a
        ld a,(ix+offset*2+1)
        rrca
        rrca
        rrca
        and 3
        add a,high covers
        ld d,a
        ld a,(de)
        or a
        jr z,1F
        ld c,0
        jr 2F
1:
        ld d,(ix+offset*2+1)
        ld a,(de)
        cpl
        and c
        call nz,add_paper
2:   ld a,c
        ld (raw+offset),a
        or b
        ld b,a
        ENDM

; The union of paper pixels is shared by overlapping sprites. The address
; list visits only occupied byte rows and clears them immediately after use.
add_paper:
        push hl
        ld h,d
        ld l,e
        set 7,h
        res 6,h
        ld d,(hl)
        or d
        ld (hl),a
        ld a,d
        or a
        jr nz,.done
        res 7,h
        set 6,h
        ex de,hl
        ld hl,(paper_ptr)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (paper_ptr),hl
.done:  pop hl
        ret

paint_cell:
        push ix
        ld a,(top)
        ld (sprite_y),a
        ld l,a
        ld h,0
        add hl,hl
        ld de,screen_rows
        add hl,de
        push hl
        pop ix
        ld hl,(native)
        nextreg $54,32
        ld b,0
        DUP 8,j
        read_row j
        EDUP
        ld hl,(cache_pos)
        ld de,10
        add hl,de
        ld (cache_pos),hl
        ld a,b
        or a
        jr z,.done
        ld de,10
        or a
        sbc hl,de
        push hl
        ld de,raw
        ld b,8
.match: ld a,(de)
        cp (hl)
        jr nz,.changed
        inc de
        inc hl
        djnz .match
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        jr .selected
.changed:
        pop de
        ld hl,raw
        ld bc,8
        ldir
        push de
        call lookup
        jr c,.remember
        ld de,$ffff
.remember:
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
.selected:
        ld a,d
        cp $ff
        jr z,.rows
        call publish_piece
        jr .done
.rows:  ld ix,raw
        ld b,8
.row:   ld a,(ix)
        or a
        jr z,.next
        ld e,a
        ld d,0
        push bc
        call publish_piece
        pop bc
.next:  inc ix
        ld hl,sprite_y
        inc (hl)
        djnz .row
.done:  pop ix
        ret

publish_paper:
        ld ix,paper_rows
.loop:  push ix
        pop hl
        ld de,(paper_ptr)
        or a
        sbc hl,de
        ret z
        ld e,(ix)
        ld d,(ix+1)
        inc ix
        inc ix
        ld a,e
        and 31
        ld (bx),a
        ld a,e
        and $e0
        rrca
        rrca
        ld c,a
        ld a,d
        and 7
        or c
        ld c,a
        ld a,d
        and $18
        rlca
        rlca
        rlca
        or c
        ld (sprite_y),a
        nextreg $54,32
        ld l,e
        ld h,d
        set 7,h
        res 6,h
        ld b,(hl)
        ld (hl),0
        ld a,d
        rrca
        rrca
        rrca
        and 3
        add a,$58
        ld h,a
        ld a,(hl)
        and $78
        rrca
        rrca
        rrca
        ld hl,paper_index
        add hl,a
        ld a,(hl)
        ld (group),a
        ld e,b
        ld d,0
        call publish_piece
        jr .loop

; Allocate each pattern once per back buffer, even if many sprites use it.
publish_piece:
        ld a,(count)
        cp 128
        jp nc,overflow
        ld a,d
        and $80
        jr z,.flags
        ld a,$18
.flags: ld (flags),a
        res 7,d
        nextreg $54,34
        ld hl,$8000
        add hl,de
        ld a,(hl)
        or a
        jr z,.new
        dec a
        ld (pattern_no),a
        ld hl,protected
        add hl,a
        set 1,(hl)
        jp describe
.new:   push hl                 ; reverse map for the new atlas ID
        ld a,(victim)
        ld b,128
.scan:  inc a
        and 127
        ld hl,protected
        add hl,a
        bit 0,(hl)
        jr nz,.next
        bit 1,(hl)
        jr z,.free
.next:  djnz .scan
        pop hl
        jr overflow
.free:  set 1,(hl)
        ld (victim),a
        ld (pattern_no),a
        ld hl,cached_id
        add a,a
        add hl,a
        ld c,(hl)
        ld (hl),e
        inc hl
        ld b,(hl)
        ld (hl),d
        ld a,b
        cp $ff
        jr z,.unused
        set 7,b
        xor a
        ld (bc),a
.unused:
        pop hl
        ld a,(pattern_no)
        inc a
        ld (hl),a
        ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        ld a,h
        add a,48
        nextreg $54,a
        ld a,e
        and 63
        srl a
        ld l,0
        rr l
        or $80
        ld h,a
        ld (upload_src),hl
        ld a,(pattern_no)
        rrca
        ld bc,$303b
        out (c),a
        ld hl,upload
        ld bc,(upload_end-upload)*256+$6b
        otir
        jr describe
overflow:
        ld a,1
        ld (over_limit),a
        ret
describe:
        ld a,(count)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,attributes
        add hl,de
        ld a,(flags)
        ld d,a
        ld a,(bx)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,0
        ld a,32
        bit 4,d
        jr z,.x
        sub 8
.x:     add a,c
        ld (hl),a
        rl b
        inc hl
        ld a,(sprite_y)
        add a,32
        bit 5,d
        jr z,.y
        sub 8
.y:     ld (hl),a
        inc hl
        ld a,d
        and $0e
        or b
        ld e,a
        ld a,(group)
        swapnib
        or e
        ld (hl),a
        inc hl
        ld a,(pattern_no)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(pattern_no)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        ld hl,count
        inc (hl)
        ret
upload: db $83,$c3,$7d
upload_src: dw 0
        dw 128
        db $14,$28,$ad
        dw $005b
        db $82,$cf,$87
upload_end:
db:     dw 0
HLIB_V_DB EQU db
HLIB_DB_HALF EQU 64
HLIB_DB_SPR0 EQU 0
        INCLUDE "lib/hlib_commit.asm"
; beam helper's link target, unused by this immediate-present diagnostic
HLIB_PACE_NL EQU 312
HLIB_V_PACE EQU spare
        INCLUDE "lib/hlib_pace.asm"
spare: ds 26
caller_speed: db 0
clock_start: dw 0
private_top EQU $7ff0
game_sp: dw 0
cached_id: ds 256,$ff
protected: ds 128
victim: db 127
cache_pos: dw 0
cell_cache: ds 64*10
over_limit: db 0
native: dw 0
bands:  db 0
left:   db 0
top:    db 0
sprite_y: db 0
bx:     db 0
group:  db 0
flags:  db 0
count:  db 0
pattern_no: db 0
raw: ds 8
paper_index: db 1,2,3,4,5,6,7,8,1,9,10,11,12,13,14,15
attributes: ds 128*5
paper_ptr: dw 0
; Six 24x24 actor boxes can touch at most 432 byte rows.
paper_rows: ds 432*2
        ALIGN 256
covers: ds 768
screen_rows:
        DUP 192,y
        dw $4000+((y & 192)<<5)+((y & 56)<<2)+((y & 7)<<8)
        EDUP
work_end:
        ASSERT work_end <= private_top-128
        SAVEBIN "fl_work.bin",work,work_end-work

        ORG $d000
setup:  nextreg 7,3
        ld bc,$1b3b
        ld a,$47
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,$07
        out (c),a
        xor a
        out (c),a
        nextreg $43,$20
        nextreg $40,0
        ld hl,palette
        ld b,0
.palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .palette
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        nextreg 7,0
        ret
palette:
        ; Generated from this RGB332 table in the builder. Group n maps
        ; nibble 1 to colour n; the other fourteen pens retain native paper.
        ds 256
setup_end:
        SAVEBIN "fl_setup.bin",setup,setup_end-setup

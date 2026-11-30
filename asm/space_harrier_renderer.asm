        DEVICE ZXSPECTRUMNEXT
        ORG 0
work:
        ; Enter here from $950e with the game stack intact. Keep the native
        ; bitmap as the source for all game reads, including the plotters.
begin_scene:
        ld ($fd04),sp
        ld (saved_sp),sp
        ld sp,privstack
        push af
        ld a,r
        ld (saved_r),a
        push bc
        push de
        push hl
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (speed),a
        nextreg 7,3
        call hlib_pace_open
        IFDEF CACHE_SPRITES
        ld hl,(HLIB_V_PACE)
        ld (origin),hl
        ENDIF
        ld a,($e630)
        or a
        jr z,.clean
        nextreg $51,32
        ld hl,$3000
        ld de,$3001
        ld bc,4095
        ld (hl),0
        ldir
        nextreg $51,$ff
.clean: xor a
        ld ($e630),a
        ld (count),a
        ld (patterns),a
        ld (ngroups),a
        ld (missing),a
        ld hl,slots
        ld (tailptr),hl
        ld hl,event_store_end
        ld (event_top),hl
        push ix
        ld hl,hook_bytes
        call install
        pop ix
        call hlib_pace_tick
        ld (start_lines),hl
        IFDEF CACHE_SPRITES
        ; At 14 MHz memory operations take their nominal Z80 times.
        ; Sample the fine timer and the beam around the native instruction span.
        nextreg 7,2
        ld a,$1b
        in a,($3b)
        ld (ctc_start),a
        ENDIF
        pop hl
        pop de
        pop bc
        ld a,(saved_r)
        rlca
        sub 26
        rrca
        ld r,a
        pop af
        ld sp,(saved_sp)
        ld hl,$e040
        jp $9515

        MACRO SAVE_REGS
        ld (saved_sp),sp
        ld sp,privstack
        push af
        ld a,r
        ld (saved_r),a
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO RESTORE_REGS correction
        nextreg $51,$ff
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(saved_r)
        rlca
        sub correction
        rrca
        ld r,a
        pop af
        ld sp,(saved_sp)
        ENDM
        MACRO CAPTURE label, tag
label:  ld (.restore_sp+1),sp
        ld sp,(event_top)
        push af
        ld a,r
        push bc
        push de
        push hl
        ld (.restore_hl+1),hl
        ld hl,(.restore_sp+1)
        push hl
        ld hl,tag
        push hl
        ld (event_next),sp
        ld sp,(event_top)
        ld hl,(event_next)
        ld (event_top),hl
        dec sp
        dec sp
.restore_hl:
        ld hl,0
        rlca
        sub 22
        rrca
        ld r,a
        pop af
.restore_sp:
        ld sp,0
        ENDM
        CAPTURE wide,0
        push bc
        exx
        pop de
        jp $83fd
        CAPTURE med,1
        push bc
        exx
        pop de
        jp $84e2
        CAPTURE shot,2
        ld ($fd0e),sp
        jp $84a1
        CAPTURE player,3
        ld ($fd0e),sp
        jp $853a
        CAPTURE small,4
        ld ($fd0e),sp
        jp $857e
        CAPTURE effect,5
        pop de
        ld a,(hl)
        or e
        jp $9af5
        CAPTURE glyph,6
        ld a,(de)
        ld (hl),a
        inc h
        jp $8e54

; Resolve the descriptors after the native plotter has finished. A record
; contains type, game SP, HL, DE, BC, AF. Process them in native draw order.
make_slots:
        ld ix,event_store_end
.loop:  ld hl,(event_top)
        push ix
        pop de
        or a
        sbc hl,de
        ret z
        ld de,-12
        add ix,de
        ld a,(ix+0)
        cp 6
        jr z,.text
        ld (key),a
        ld e,(ix+6)
        ld d,(ix+7)
        ld l,(ix+4)
        ld h,(ix+5)
        cp 5
        jr nz,.source
        ex de,hl
        ld l,(ix+2)
        ld h,(ix+3)
.source:
        ld (key+3),hl
        ld c,0
        cp 2
        jr c,.scaled
        cp 5
        jr z,.inline
        cp 4
        jr nz,.height
        ld c,(ix+8)
.height:
        ld a,(ix+11)
        jr .store
.scaled:
        ld c,(ix+9)
        ld a,(ix+8)
        jr .store
.inline:ld a,2
.store: ld (key+1),a
        ld a,c
        ld (key+2),a
        call resolve_figure
        jr .loop
.text:  ld l,(ix+4)
        ld h,(ix+5)
        ld e,(ix+6)
        ld d,(ix+7)
        call add_glyph
        jr .loop

; X is in byte columns including the border. Y is in scanlines.
xy:     ld a,e
        and 31
        add a,4
        ld (xbase),a
        ld a,d
        and $18
        rlca
        rlca
        rlca
        ld b,a
        ld a,e
        and $e0
        rrca
        rrca
        or b
        ld b,a
        ld a,d
        and 7
        or b
        add a,32
        ld (ybase),a
        ret

resolve_figure:
        call xy
        ld a,($fd14)
        ld b,a
        ld a,(key)
        cp 5
        jr nz,.pair
        ld a,($fd15)
        ld b,a
.pair:  ld a,b
        ld (native_attr),a
        ld hl,key
        ld b,5
        xor a
.hash:  xor (hl)
        inc hl
        djnz .hash
        ld l,a
        ld h,0
        add hl,hl
        set 5,h
        nextreg $51,32
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
.bucket:
        ld a,(hl)
        cp 255
        jp z,miss
        push hl
        ld de,key
        ld b,5
.compare:
        ld a,(de)
        cp (hl)
        jr nz,.next
        inc hl
        inc de
        djnz .compare
        pop de
        set 4,d
        ld (cacheptr),de
        ld a,(de)
        or a
        jr z,.readptr
        inc de
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jr .pose
.next:  pop hl
        ld de,8
        add hl,de
        jr .bucket
.readptr:
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        nextreg $51,a
        ld b,(hl)
        inc hl
        inc b
        dec b
        jr z,.leaf
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(key+3)
        add hl,de
        ld a,(hl)
        pop hl
.branch:
        cp (hl)
        inc hl
        jr z,.readptr
        inc hl
        inc hl
        inc hl
        djnz .branch
        jr miss
.leaf:  ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        nextreg $51,32
        ld hl,(cacheptr)
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ex de,hl
.pose:  nextreg $51,a
        IFDEF PAINTED
        ; Ring descriptors carry both stage variants. The resolver cache stores
        ; their common address, so a change of sky ink takes effect on a hit.
        bit 7,(hl)
        jr z,.ordinary
        ld a,(native_attr)
        and 7
        jr z,.ordinary
        ld a,(hl)
        and 127
        add a,a
        add a,a
        add a,2
        add hl,a
.ordinary:
        ld a,(hl)
        and 127
        ld b,a
        inc hl
        ld a,(hl)
        ld (native_attr),a
        ELSE
        ld b,(hl)
        ENDIF
        inc hl
        inc b
        dec b
        ret z
.tiles: ld a,(xbase)
        add a,(hl)
        ld d,a
        inc hl
        ld a,(ybase)
        add a,(hl)
        ld e,a
        inc hl
        push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        call append
        pop hl
        pop bc
        djnz .tiles
        ret

miss:   ld hl,missing
        inc (hl)
        ret

; Append [X column,Y,pattern,ULA colour pair]. Glyphs use the same native
; priority as the object list. Only a pair crossing an earlier tile is emitted.
append: ld a,(count)
        cp 128
        jr nc,miss
        inc a
        ld (count),a
        ld hl,(tailptr)
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld a,(native_attr)
        ld (hl),a
        inc hl
        ld (tailptr),hl
        ret

add_glyph:
        push de
        push hl
        ex de,hl
        call xy
        ld a,(count)
        ld b,a
        or a
        jr z,.empty
        ld hl,slots
.scan:  ld a,(xbase)
        sub (hl)
        cp 2
        jr nc,.skip
        inc hl
        ld a,(ybase)
        sub (hl)
        inc a
        cp 17
        dec hl
        jr c,.hit
.skip:  ld de,5
        add hl,de
        djnz .scan
.empty: pop hl
        pop de
        jr .done
.hit:   pop hl
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        ld a,(hl)
        or $80
        ld (native_attr),a
        pop hl
        ld de,$3c00
        or a
        sbc hl,de
        bit 5,h
        jr z,.rom
        ld de,$1d00
        or a
        sbc hl,de               ; (source-$5d00)+1024
.rom:   set 5,h
        nextreg $51,35
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld a,(xbase)
        ld d,a
        ld a,(ybase)
        ld e,a
        call append
.done:  ret

install:ld ix,sites
        ld b,7
.loop:  ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        DUP 3
        ld a,(hl)
        ld (de),a
        inc de
        inc hl
        EDUP
        djnz .loop
        ret
sites:  dw $83fa,$84df,$849d,$8536,$857a,$9af2,$8e51
hook_bytes:
        jp wide
        jp med
        jp shot
        jp player
        jp small
        jp effect
        jp glyph
stock_bytes:
        db $c5,$d9,$d1,$c5,$d9,$d1
        db $ed,$73,$0e,$ed,$73,$0e,$ed,$73,$0e
        db $d1,$7e,$b3,$1a,$77,$24

finish_scene:
        SAVE_REGS
        IFDEF CACHE_SPRITES
        ld a,$1b
        in a,($3b)
        ld b,a
        ld a,(ctc_start)
        sub b
        ld (ctc_delta),a
        nextreg 7,3
        ENDIF
        call hlib_pace_tick
        ; Convert the measured turbo path to the original time. Each captured
        ; record displaces a fixed hook cost from the measured window.
        ld hl,event_store_end
        ld de,(event_top)
        or a
        sbc hl,de
        ld (event_bytes),hl
        ld hl,(HLIB_V_PACE+2)
        ld de,(start_lines)
        or a
        sbc hl,de
        IFDEF CACHE_SPRITES
        INCLUDE "space_harrier_draw_time.inc"
        ELSE
        ld a,106                  ; measured 6.56 stock ticks per turbo tick
        call hlib_mul8
        ld de,295                 ; fixed road term less the measured entry and exit costs
        add hl,de
        push hl
        ld hl,(event_bytes)
        add hl,hl
        push hl
        ld hl,(event_bytes)
        srl h
        rr l
        srl h
        rr l
        ex de,hl
        pop hl
        or a
        sbc hl,de                 ; subtract 21 sixteenths of a line per record
        ex de,hl
        pop hl
        or a
        sbc hl,de
        jr nc,.target
        ld hl,0
        ENDIF
.target:
        ld (pace_target),hl
        call make_slots
        ld hl,stock_bytes
        call install
        IFDEF CACHE_SPRITES
        ; When the complete visible slot list repeats, its uploaded half and
        ; palette are still live. This includes the decoded glyph and its colours.
        nextreg $51,33
        ld hl,slots
        ld de,prior_slots
        ld a,(count)
        ld b,a
        ld a,(previous_count)
        cp b
        jr nz,.changed
        ld a,b
        or a
        jr z,.unchanged
.compare_slot:
        DUP 5
        ld a,(de)
        cp (hl)
        jr nz,.changed
        inc hl
        inc de
        EDUP
        djnz .compare_slot
.unchanged:
        ld iy,attributes
        jp .wait
.changed:
        ld hl,slots
        ld de,prior_slots
        ld bc,(tailptr)
        push hl
        ld h,b
        ld l,c
        ld bc,slots
        or a
        sbc hl,bc
        ld b,h
        ld c,l
        pop hl
        ld a,b
        or c
        jr z,.encode
        ldir
.encode:
        ENDIF
        ld ix,slots
        ld iy,attributes
        ld a,(count)
        or a
        jr z,.ready
.loop:  push af
        call encode
        ld bc,5
        add ix,bc
        add iy,bc
        pop af
        dec a
        jr nz,.loop
.ready: ld a,(previous_count)
        ld b,a
        ld a,(count)
        ld (previous_count),a
        sub b
        jr nc,.wait
        neg
        ld b,a
.hide:  ld (iy+3),$40
        ld (iy+4),$80
        ld de,5
        add iy,de
        djnz .hide
.wait:  ld (attr_end),iy
        ld hl,(pace_target)
        ld a,(speed)
        call hlib_pace_wait
        ld a,1
        ld ($e632),a
        ld a,(speed)
        nextreg 7,a
        RESTORE_REGS 28
        jp $e600

; The native sound and HUD have returned. Gate code waits with the original
; ROM, stack, clock and interrupts enabled. Mask interrupts for the burst only.
        IFDEF CACHE_SPRITES
; Charge the full late-border poll to the next draw, including time before DMA.
late_start:
        push hl
        push de
        push bc
        nextreg 7,3
        call hlib_debt_open
        ld a,(speed)
        nextreg 7,a
        pop bc
        pop de
        pop hl
        jp late_return

        ENDIF
post_sound:
        SAVE_REGS
        nextreg 7,3
        IFDEF CACHE_SPRITES
        ld a,($e633)
        or a
        call z,hlib_debt_open
        ELSE
        call hlib_debt_open
        ENDIF
        ld iy,(attr_end)
        nextreg $51,14
publish:
        ld hl,screen_dma
        ld bc,17*256+$6b
        otir
        ld bc,$303b
        xor a
        out (c),a
        ld hl,attributes
        push iy
        pop de
        ex de,hl
        or a
        sbc hl,de
        ld a,h
        or l
        IFDEF CACHE_SPRITES
        jr z,.show
        ELSE
        jr z,.palette
        ENDIF
        ld (attr_dma+5),hl
        ld hl,attr_dma
        ld bc,17*256+$6b
        otir
.palette:
        ld a,(ngroups)
        or a
        IFDEF PAINTED
        jr z,.swap
        ELSE
        jr z,.show
        ENDIF
        ld b,a
        ld hl,groups
        IFDEF PAINTED
        ld d,$f1
        ELSE
        ld d,1
        ENDIF
.pair:  ld a,d
        nextreg $40,a
        ld a,(hl)
        and $40
        rrca
        rrca
        rrca
        ld e,a
        ld a,(hl)
        and 7
        or e
        call palette_value
        ld a,(hl)
        rrca
        rrca
        rrca
        and 7
        or e
        bit 7,(hl)
        jr z,.figure
        add a,16
.figure: call palette_value
        inc hl
        ld a,d
        IFDEF PAINTED
        sub 16
        ELSE
        add a,16
        ENDIF
        ld d,a
        djnz .pair
.swap:
        IFDEF CACHE_SPRITES
        ld a,(back)
        xor 64
        ld (back),a
.show:  nextreg $69,$40
        nextreg $15,1
        ld a,($e633)
        or a
        ld a,24
        jr z,.repay
        ld a,35
.repay: call hlib_debt_close
        ELSE
.show:  nextreg $69,$40
        nextreg $15,1
        ld a,(back)
        xor 64
        ld (back),a
        ld a,24
        call hlib_debt_close
        ENDIF
        ld a,(speed)
        nextreg 7,a
        RESTORE_REGS 28
        jp irq_exit

encode: ld a,(ix+0)
        ld h,0
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld (iy+0),l
        ld a,(ix+1)
        ld (iy+1),a
        push hl
        IFDEF PAINTED
        ld a,(ix+4)
        bit 7,a
        jr z,.bank_selected
        ENDIF
        ld a,(ngroups)
        ld b,a
        ld hl,groups
        ld c,(ix+4)
        or a
        jr z,.newgroup
.groups:
        ld a,c
        cp (hl)
        jr z,.group
        inc hl
        djnz .groups
.newgroup:
        ld (hl),c
        ld a,(ngroups)
        IFDEF PAINTED
        cp 4                     ; upper four banks are native glyph colour pairs
        ELSE
        cp 16
        ENDIF
        jp nc,.overflow
        inc a
        ld (ngroups),a
.group: ld de,groups
        or a
        sbc hl,de
        ld a,l
        IFDEF PAINTED
        xor 15
.bank_selected:
        ENDIF
        swapnib
        pop hl
        or h
        ld (iy+2),a
        ld e,(ix+2)
        ld d,(ix+3)
        ld hl,used
        ld a,(patterns)
        ld b,a
        or a
        jr z,.newpat
.search:ld a,(hl)
        cp e
        inc hl
        jr nz,.next
        ld a,(hl)
        cp d
        jr z,.found
.next:  inc hl
        djnz .search
.newpat:ld a,(patterns)
        cp 64
        jp nc,miss
        ld (hl),e
        inc hl
        ld (hl),d
        inc a
        ld (patterns),a
        dec a
        ld hl,back
        or (hl)
        push af
        rrca
        ld bc,$303b
        out (c),a
        IFDEF CACHE_SPRITES
        ; The inactive pattern half retains the last atlas tile written
        ; at each physical index. Tile IDs include the native font patterns.
        pop af
        push af
        ld l,a
        ld h,0
        add hl,hl
        ld de,resident_patterns
        add hl,de
        ld e,(ix+2)
        ld d,(ix+3)
        ld a,(hl)
        cp e
        jr nz,.refresh
        inc hl
        ld a,(hl)
        cp d
        jr z,.resident
        dec hl
.refresh:
        ld (hl),e
        inc hl
        ld (hl),d
        ld l,e
        ld h,d
        ELSE
        ld l,(ix+2)
        ld h,(ix+3)
        ENDIF
        ld d,h
        ld e,l
        ld b,6
        bsrl de,b
        ld a,e
        add a,36
        cp 92
        jr c,.bank
        IFDEF PAINTED
        sub 70
        ELSE
        add a,12
        ENDIF
.bank:  nextreg $51,a
        ld a,l
        and 63
        rrca
        ld h,a
        and $80
        ld l,a
        ld a,h
        and 31
        or $20
        ld h,a
        ld (pattern_dma+3),hl
        ld hl,pattern_dma
        ld bc,17*256+$6b
        otir
        IFDEF CACHE_SPRITES
.resident:
        ENDIF
        pop af
        jr .attr
.found: ld a,(patterns)
        sub b
        ld hl,back
        or (hl)
.attr:  ld c,a
        srl a
        or $c0
        ld (iy+3),a
        ld a,c
        and 1
        rrca
        rrca
        or $80
        ld (iy+4),a
        ret
.overflow:
        pop hl
        jp miss

        IFDEF CACHE_SPRITES
paper:  ld bc,0
.frame: ld de,312
        or a
        sbc hl,de
        jr c,.partial
        push hl
        ld hl,192
        add hl,bc
        ld b,h
        ld c,l
        pop hl
        jr .frame
.partial:
        add hl,de
        ld de,192
        or a
        sbc hl,de
        jr c,.tail
        ld hl,0
.tail:  add hl,de
        add hl,bc
        ret
origin: dw 0
        ENDIF
screen_dma:
        db $83,$c3,$7d
        dw $4000,6912
        db $54,2,$50,2,$ad
        dw $2000
        db $82,$cf,$87
attr_dma:
        db $83,$c3,$7d
        dw attributes,0
        db $54,2,$68,2,$ad
        dw $0057
        db $82,$cf,$87
pattern_dma:
        db $83,$c3,$7d
        dw 0,128
        db $54,2,$68,2,$ad
        dw $005b
        db $82,$cf,$87
palette_value:
        push hl
        add a,a
        ld hl,colours
        add hl,a
        ld a,(hl)
        nextreg $44,a
        inc hl
        ld a,(hl)
        nextreg $44,a
        pop hl
        ret
        IFDEF CACHE_SPRITES
ctc_start: db 0
ctc_delta: db 0
nominal: dw 0
        ENDIF
colours: ds 64
event_top: dw 0
event_next: dw 0
event_bytes: dw 0
pace_target: dw 0
start_lines: dw 0
attr_end: dw 0
HLIB_PACE_NL EQU 312
HLIB_V_PACE: ds 26
        INCLUDE "lib/hlib_pace.asm"
saved_sp: dw 0
saved_r: db 0
speed: db 0
key: ds 5
cacheptr: dw 0
tailptr: dw 0
native_attr: db 0
xbase: db 0
ybase: db 0
count: db 0
patterns: db 0
previous_count: db 0
back: db 0
ngroups: db 0
missing: db 0
groups: ds 16
used: ds 128
        IFDEF CACHE_SPRITES
resident_patterns: ds 256,$ff
prior_slots EQU $2000         ; MMU1 page 33, beside the directory in bank 16
        ENDIF
slots: ds 640
attributes: ds 640
        ds 160
privstack:
        ds 256*12
event_store_end:
work_end:
        ASSERT work_end<$2000
        IFNDEF CACHE_SPRITES
        SAVEBIN "sh_work.bin",work,work_end-work
        ENDIF

        ORG $e600
gate:
        nextreg $50,$ff
        res 4,(iy+$20)
        jp $ba7d
invalidate_job:
        ld ($a98e),hl
        push af
        ld a,1
        ld ($e630),a
        pop af
        jp $a994
invalidate_stage:
        ld hl,$fd36
        push af
        ld a,1
        ld ($e630),a
        pop af
        jp $a26b
        ORG $e640
post_gate:
        ; The game made its last HUD write. A late IRQ during sound leaves
        ; the prepared frame pending until this gate.
        IFDEF CACHE_SPRITES
        ; Atomically claim the post-sound handoff. An IRQ seeing state 1
        ; changes it to 3. An IRQ seeing 2 publishes and clears it. INC
        ; therefore leaves 4 only when sound already consumed its interrupt.
        push af
        push hl
        ld hl,$e632
        inc (hl)
        ld a,(hl)
        pop hl
        cp 4
        jr z,.late
        ELSE
        push af
        ld a,($e632)
        cp 3
        jr z,.late
        ld a,2
        ld ($e632),a
        ENDIF
        pop af
        bit 4,(iy+$20)
        jp $ba88
; The native interrupt can finish while the sound routine is running.
; In that case its return has already consumed the frame interrupt.
.late:  xor a
        ld ($e632),a
        ld a,1
        ld ($e633),a
        IFDEF CACHE_SPRITES
        nextreg $50,34
        jp late_start
late_return:
        nextreg $50,$ff
        ENDIF
        push bc
.poll:  ld bc,$243b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        jr nz,.high
        dec b
        ld a,$1f
        out (c),a
        inc b
        in a,(c)
        cp 192
        jr c,.poll
        jr .burst
.high:  dec b
        ld a,$1f
        out (c),a
        inc b
        in a,(c)
        IFDEF CACHE_SPRITES
        cp 32
        ELSE
        cp 35
        ENDIF
        jr nc,.poll
        dec b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        jr z,.poll
.burst: pop bc
        pop af
        nextreg $50,34
        jp post_sound
irq_gate:
        push af
        ld a,($e632)
        cp 2
        jr z,.show
        cp 1
        jr nz,.native
        ld a,3
        ld ($e632),a
.native:
        pop af
        ex (sp),hl
        ld ($fd59),hl
        jp $94ea
.show:  xor a
        ld ($e633),a
        ld ($e632),a
        pop af
        nextreg $50,34
        jp post_sound
irq_exit:
        nextreg $50,$ff
        push af
        ld a,($e633)
        or a
        jr z,.isr
        pop af
        bit 4,(iy+$20)
        jp $ba88
.isr:   pop af
        ex (sp),hl
        ld ($fd59),hl
        jp $94ea
menu_gate:
        nextreg $15,0
        nextreg $69,0
        ld hl,$4000
        jp $9c71
gate_end:
        ASSERT gate_end <= $e700
        ORG $d000
setup:
        IFDEF CACHE_SPRITES
        ld bc,$1b3b
        ld a,$27
        out (c),a
        xor a
        out (c),a
        ENDIF
        ; The player patterns end at $E5EF and graphics scratch starts at
        ; $E700. Install the gates in the intervening page of physical bank 0.
        nextreg $55,1
        ld hl,gate_image
        ld de,$a600
        ld bc,gate_end-gate
        ldir
        ld a,1
        ld ($a630),a
        nextreg $55,5
        nextreg $50,34
        nextreg $43,0
        ld hl,colours
        ld e,0
.pal:   ld a,e
        nextreg $40,a
        ld bc,$243b
        ld a,$41
        out (c),a
        inc b
        in a,(c)
        ld (hl),a
        inc hl
        dec b
        ld a,$44
        out (c),a
        inc b
        in a,(c)
        and 1
        ld (hl),a
        inc hl
        inc e
        ld a,e
        cp 32
        jr nz,.pal
        nextreg $50,$ff
        nextreg $4b,0
        nextreg $43,$20
        IFDEF PAINTED
        ; Sprite pen zero is transparent in each bank. The table stores the
        ; exact RRRGGGBB byte for each opaque pen, including black.
        nextreg $51,35
        nextreg $40,0
        ld hl,$2800
        ld b,192
.actor_palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .actor_palette
        nextreg $51,$ff
        ENDIF
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        ret
gate_image:
        DUP gate_end-gate, i
        db {b gate+i}
        EDUP
        IFNDEF CACHE_SPRITES
        SAVEBIN "sh_setup.bin",setup,$-setup
        ENDIF

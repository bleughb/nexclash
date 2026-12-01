; Private code and tables in MMU0. The alt-ROM gateways restore ROM on return.
        DEVICE ZXSPECTRUMNEXT
        ORG 0
photo_work EQU 126
saved_sp EQU $1f00
saved_r  EQU $1f02
scene_id EQU $1f05
active   EQU $1f06
src_ptr  EQU $1f08
attr_ptr EQU $1f0a
cursor_x EQU $1f0c
cursor_y EQU $1f0d
delay_sp EQU $1f0e
        MACRO save_all
        ld (saved_sp),sp
        ld sp,$1fe0
        push af
        ld a,r
        ld (saved_r),a
        push bc
        push de
        push hl
        push ix
        push iy
        ENDM
        MACRO restore_all delta
        pop iy
        pop ix
        pop hl
        pop de
        ld a,(saved_r)
        ld b,a
        add a,delta
        xor b
        and 127
        xor b
        ld r,a
        pop bc
        pop af
        ld sp,(saved_sp)
        ENDM

; Predecode three sets of patterns after the first load. Page $80 + 4*round
; holds descriptors, pages +2/+3 hold 128 patterns of 128 bytes.
prepare:
        ; The camera switches between identical palettes except for face paper.
        nextreg $43,$60
        nextreg $40,0
        ld hl,palette
        ld b,64
.flash_palette:
        ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .flash_palette
        nextreg $40,17
        nextreg $44,$ff
        nextreg $44,1
        nextreg $43,$20
        nextreg $56,8
        nextreg $57,9
        ld a,128
.next_scene:
        push af
        nextreg $51,a
        add a,2
        nextreg $52,a
        inc a
        nextreg $53,a
        ld ix,$3a00
        ld de,$4000
.pattern:
        ld l,(ix+0)
        ld h,(ix+1)
        ld b,(ix+2)
        ld a,b
        or a
        jr z,.done
        push bc
.row:   call expand_byte
        call expand_byte
        inc hl
        inc hl
        djnz .row
        pop bc
        ld a,16
        sub b
        jr z,.full
        ld b,a
        xor a
.empty: DUP 8
        ld (de),a
        inc de
        EDUP
        djnz .empty
.full:  ld bc,3
        add ix,bc
        jr .pattern
.done:  ld ix,$3c00
.accent:
        ld l,(ix+0)
        ld h,(ix+1)
        ld e,(ix+2)
        ld d,(ix+3)
        ld a,(ix+4)
        or a
        jr z,.scene_done
.accent_row:
        push af
        ld c,(hl)
        push hl
        ld b,4
.pair:  xor a
        rl c
        rla
        rl c
        rla
        ld hl,blue_pairs
        add hl,a
        ld a,(hl)
        ld (de),a
        inc de
        djnz .pair
        pop hl
        DUP 4
        inc hl
        inc de
        EDUP
        pop af
        dec a
        jr nz,.accent_row
        ld bc,5
        add ix,bc
        jr .accent
.scene_done:
        pop af
        add a,4
        cp 140
        jp c,.next_scene
        nextreg $52,10
        nextreg $53,11
        nextreg $51,255
        ret

blue_pairs: db 0,9,$90,$99

expand_byte:
        push hl
        ld l,(hl)
        ld h,HIGH face_bytes
        add hl,hl
        add hl,hl
        DUP 4
        ldi
        EDUP
        inc bc
        inc bc
        inc bc
        inc bc
        pop hl
        inc hl
        ret

photo_enter:
        save_all
        ld a,($c0fc)
        ld (scene_id),a
        nextreg 7,2
        ld a,(scene_id)
        add a,a
        add a,a
        add a,130
        nextreg $52,a
        inc a
        nextreg $53,a
        ld bc,$303b
        xor a
        out (c),a
        ld hl,pattern_dma
        ld bc,(pattern_dma_end-pattern_dma-1)*256+$6b
        otir
        ; Page 14 executes the 28 MHz DMA enable without SRAM wait states
        ; on both core revisions. Save and restore the off-screen bytes.
        nextreg $55,14
        ld hl,$bff0
        ld de,$1e00
        ld bc,dma_fast_end-dma_fast
        ldir
        ld hl,dma_fast
        ld de,$bff0
        ld bc,dma_fast_end-dma_fast
        ldir
        ld bc,$006b
        ld a,$87
        call $bff0
        ld hl,$1e00
        ld de,$bff0
        ld bc,dma_fast_end-dma_fast
        ldir
        nextreg $55,5
        nextreg $52,10
        nextreg $53,11
        nextreg $43,$20
        nextreg $40,0
        ld hl,palette
        ld b,64
.pal:   ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .pal
        ld a,1
        ld (active),a
        nextreg $15,1
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        ; Reproduce the native bank-4 fill at $C605 during the upload window.
        ld (delay_sp),sp
        ld sp,$cca8
        ld hl,$aaaa
        ld de,$5555
        ld b,144
.fill:  push hl
        push hl
        push de
        push de
        djnz .fill
        ld sp,(delay_sp)
        ld a,(scene_id)
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,140
        ld hl,face_pages+$d0
        ld de,5
        DUP 5
        ld (hl),a
        inc a
        add hl,de
        EDUP
        ld hl,attribute_dma
        ld bc,(attribute_dma_end-attribute_dma)*256+$6b
        otir
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        sbc a,a
        and 2
        ld e,a
        ld d,0
        ld hl,face_timing
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (face_delay+1),de
        ld de,292
.pad:   dec de
        ld a,e
        or d
        jp nz,.pad
        ld a,0
        ld a,0
        nextreg 7,0
        restore_all 29
        jp return_enter
dma_fast:
        nextreg 7,3
        out (c),a
        nextreg 7,2
        ret
dma_fast_end:
pattern_dma:
        db $83,$c3,$7d
        dw $4000,120*128
        db $14,$28,$ad
        dw $005b
        db $82,$cf,$87
pattern_dma_end:
attribute_dma:
        db $83,$c3,$7d
        dw $2000,30
        db $14,$28,$ad
        dw $0057
        db $82
attribute_dma_end:

photo_face:
        ; This replaces the native setup up to the first contended write.
        ld ($d0a9),sp
        ld (saved_sp),bc
        ld a,r
        ld (saved_r),a
        ld a,ixl
        ld l,a
        ld h,HIGH face_slots
        ld a,(hl)
        ld bc,$303b
        out (c),a
        inc h
        ld a,(hl)
        nextreg $51,a
        ld d,(ix+0)
        ld e,32
        mul d,e
        ld a,(ix+3)
        add a,a
        add a,d
        or $20
        ld d,a
        ld bc,$006b
        ld a,$1d
        out (c),a
        out (c),e
        out (c),d
        ld a,$cf
        out (c),a
        ld a,$87
        out (c),a
        nextreg $51,255
face_delay: jp face_303
face_302:
        ld b,13
.loop:  djnz .loop
        inc de
        inc de
        inc de
        jp face_resume
face_303:
        ld b,29
.loop:  djnz .loop
        ld a,0
        nop
        jp face_resume
face_timing: dw face_303,face_302
face_resume:
        ld a,(saved_r)
        ld b,a
        sub 18
        xor b
        and 127
        xor b
        ld r,a
        ld bc,(saved_sp)
        ld e,(ix+2)
        ld d,0
        ld hl,$c000
        add hl,de
        ld sp,hl
        ld a,(ix+1)
        and $fc
        rrca
        rrca
        ld ($d050),a
        ld ($d080),a
        ld a,(ix+0)
        ld l,a
        ld h,0
        ld de,$ce95
        add hl,de
        ld a,(hl)
        and a
        jp return_face

; Cursor rendering is run in the original DI busy wait with Ocean's stack in the row table.
        MACRO draw_cursor_byte i,odd
        push hl
        push ix
        pop hl
        ld de,(i/2)*128+(i%2)*4
        add hl,de
        ex de,hl
        pop hl
        IF odd
        ld b,(iy+(4-i)*2+1)
        ld c,(iy+(4-i)*2)
        ELSE
        ld b,(iy+i*2)
        ld c,(iy+i*2+1)
        ENDIF
        call paint_cursor_byte
        inc hl
        ENDM
photo_cursor:
        save_all
        nextreg 7,2
        ld a,($c46e)
        and $fc
        add a,a
        add a,40
        ld (cursor_x),a
        ld a,($c434)
        add a,32
        ld (cursor_y),a
        ; Each pair of source bytes becomes four indices into the ULA colour LUT.
        ; The original row order alternates. The resident stream is linear.
        ld a,($c46e)
        and 3
        add a,a
        ld l,a
        ld h,0
        ld de,$fed4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (src_ptr),de
        ; Attribute address of the first cursor byte.
        ld a,($c434)
        ld c,a
        and $f8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,($c46e)
        srl a
        srl a
        inc a
        ld e,a
        ld d,$58
        add hl,de
        ld (attr_ptr),hl
        ld ix,cursor_tiles
        ld b,24
.row:   push bc
        ld hl,(attr_ptr)
        ld iy,(src_ptr)
        bit 0,b
        jp nz,.odd
        DUP 5,column
        draw_cursor_byte column,0
        EDUP
        jp .nextrow
.odd:   DUP 5,column
        draw_cursor_byte column,1
        EDUP
.nextrow:
        ld de,10
        add iy,de
        ld (src_ptr),iy
        ld de,8
        add ix,de
        pop bc
        inc c
        ld a,c
        and 7
        jr nz,.same
        ld hl,(attr_ptr)
        ld de,32
        add hl,de
        ld (attr_ptr),hl
.same:  ld a,b
        cp 9
        jr nz,.cont
        ld ix,cursor_tiles+384
.cont:  djnz .near
        jr .publish
.near:  jp .row
.publish:
        ld bc,$303b
        ld a,60
        out (c),a
        ld hl,cursor_tiles
        DUP 3
        ld bc,$005b
        otir
        EDUP
        ld bc,$303b
        ld a,120
        out (c),a
        ld bc,$8057
        DUP 6,i
        ld a,(cursor_x)
        add a,(i%3)*16
        out (c),a
        ld a,0
        rla
        ld d,a
        ld a,(cursor_y)
        add a,(i/3)*16
        out (c),a
        ld a,d
        out (c),a
        ld a,$c0+60+i/2
        out (c),a
        ld a,$80+(i%2)*64
        out (c),a
        EDUP
cursor_ready:
        ; At 14 MHz this fixed hold restores the original 284,240-tick dwell.
        ld de,1500
.hold:  dec de
        ld a,e
        or d
        jp nz,.hold
        ld a,0
        nop
        nop
        nop
        nop
        DUP 6,i
        nextreg $34,120+i
        nextreg $38,0
        EDUP
        nextreg 7,0
        restore_all 13
        jp return_cursor

paint_cursor_byte:
        push hl
        ld a,(hl)
        and $7f
        rlca
        rlca
        rlca
        rlca
        ld l,a
        and $f0
        ld (.low+1),a
        ld a,l
        and 7
        add a,HIGH cursor_lookup
        ld h,a
        DUP 4
        call .pair
        EDUP
        pop hl
        ret
.pair:  xor a
        sla b
        rla
        sla c
        rla
        sla b
        rla
        sla c
        rla
.low:   or 0
        ld l,a
        ld a,(hl)
        ld (de),a
        inc de
        ret
        ALIGN 256
face_slots:
        defs $d0
        DUP 5,column
        db column*6,0,0,0,0
        EDUP
        ALIGN 256
face_pages: defs 256
palette:
        defs 64
        ALIGN 1024
face_bytes EQU $/4
        DUP 256,v
        DUP 4,p
        db $11 + ((v >> (7-2*p)) & 1)*$e0 + ((v >> (6-2*p)) & 1)*14
        EDUP
        EDUP
        ALIGN 256
cursor_lookup:
        defs 2048
cursor_tiles:
        defs 768
        ASSERT $ <= $1f00
        SAVEBIN "photo_code.bin",0,$

        ORG $39d0
        MACRO gate routine
        nextreg $50,photo_work
        jp routine
        ENDM
gate_enter: gate photo_enter
return_enter:
        nextreg $50,255
        ld hl,$cca8
        ld b,0
        ld a,$aa
        jp $c620
gate_face:
        nextreg 7,3
        gate photo_face
return_face:
        nextreg $50,255
        nextreg 7,0
        jp $d049
gate_cursor: gate photo_cursor
return_cursor:
        nextreg $50,255
        ld hl,0
        xor a
        jp $c4df
        ; The original exit spins for 65536 turns in DI at $C756.
        ; Use the last 207 turns to retire the five windows. The delay,
        ; hardware writes and both jumps consume the same T and M1 counts.
gate_leave:
        ld hl,65536-207
.wait:  dec hl
        ld a,l
        or h
        jp nz,.wait
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 30
        jp nz,.hide
        ld a,122
.pad:   nop
        nop
        nop
        dec a
        jp nz,.pad
        ld a,0
        ld a,0
        ld a,0
        xor a
        jp $c75f
        ; Same 34 T and four fetches to the first ULA read as Ocean. On the
        ; first two bytes replace INC L / taken DJNZ (17 T, two fetches)
        ; with LD L,n / LD rr,nn. Those restore the row-loop state.
        MACRO camera_flash selector
        ld hl,$5803
        nextreg $43,selector
        nop
        ld a,(hl)
        xor $38
        ld (hl),a
        ld l,4
        ld de,6
        ld a,(hl)
        xor $38
        ld (hl),a
        ld l,5
        ld bc,$1812
.first_row:
        ld a,(hl)
        xor $38
        ld (hl),a
        inc l
        djnz .first_row
        add hl,de
        dec c
        jp .later_rows
.later_rows:
        ld b,26
.inner:  ld a,(hl)
        xor $38
        ld (hl),a
        inc l
        djnz .inner
        add hl,de
        dec c
        jp nz,.later_rows
        ret
        ENDM
flash_on: camera_flash $28
flash_off: camera_flash $20
        ASSERT $ <= $3c00       ; photo text uses the ROM font
        SAVEBIN "photo_gates.bin",gate_enter,$-gate_enter

; Original-tape level 5. The native drawing and its SMC still run in game RAM.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $2600
rope_rom:
work_page EQU 26
saved_sp EQU $400
speed EQU $402
refresh EQU $403
next_attr EQU $404
attrs EQU $500
        INCLUDE "darkman_cpu.inc"

rope_small:
        enter_draw
        ld a,(ix+1)
        add a,a                 ; four two-pixel shifts in each ULA byte
        ld c,a
        ld a,(ix+0)
        and $fe
        ld b,a
        ld a,(ix+2)
        call tile
        leave_draw 18
        ld ($d35e),sp
        jp $d2f7

rope_tall:
        enter_draw
        ld a,(ix+2)
        add a,a
        ld l,a
        add a,a
        add a,l
        add a,18
        call byte_xy
        ld de,$0302             ; 3 rows of 2 tiles
        call rect
        leave_draw 18
        ld ($d5dd),sp
        jp $d585

rope_short:
        enter_draw
        ld a,(ix+2)
        add a,a
        add a,42
        call byte_xy
        ld de,$0201
        call rect
        leave_draw 18
        ld ($d630),sp
        jp $d5e4

byte_xy:
        ld b,(ix+0)
        push af
        ld a,(ix+1)
        add a,a
        add a,a
        add a,a
        ld c,a
        pop af
        ret

; The helicopter is the final masked painter. Its opaque pixels have priority
; over earlier actors, and both its windows and its black strokes retain depth.
rope_end:
        enter_draw
        ld hl,($c3ee)           ; end of the narrow section's graphics
        ld de,-504
        add hl,de
        ld de,$d17d
        ld b,6
        ld c,62
.pose:  ld a,(de)
        inc de
        cp l
        ld a,(de)
        inc de
        jr nz,.next
        cp h
        jr z,.found
.next:  ld a,c
        add a,9
        ld c,a
        djnz .pose
        jr .commit
.found: ld a,($d168)
        and $fc                 ; shape already contains the sub-byte shift
        add a,a
        ld b,a
        ld a,c
        ld c,b
        ld hl,$d167
        ld b,(hl)
        ld de,$0303
        call rect
.commit:
        ld a,(count)
        ld hl,attrs
        call hlib_commit
        xor a
        ld (count),a
        ld hl,attrs
        ld (next_attr),hl
        leave_draw 18
        ld sp,$d16d
        jp $c41f

rect:
.row:   push bc
        push de
.col:   call tile
        inc a
        push af
        ld a,c
        add a,16
        ld c,a
        pop af
        dec e
        jr nz,.col
        pop de
        pop bc
        push af
        ld a,b
        add a,16
        ld b,a
        pop af
        dec d
        jr nz,.row
        ret

; A = resident 4-bit pattern, B = world Y (screen + 48), C = screen X.
tile:   push af
        ld a,b
        cp 33
        jr c,.out
        cp 192
        jr nc,.out
        ld hl,(next_attr)
        ld a,c
        add a,32
        ld (hl),a
        inc hl
        ld a,0
        rla
        push af
        ld a,b
        sub 16
        ld (hl),a
        inc hl
        pop af
        ld (hl),a
        inc hl
        pop af
        push af
        srl a
        or $c0
        ld (hl),a
        inc hl
        pop af
        push af
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (next_attr),hl
        ld hl,count
        inc (hl)
.out:   pop af
        ret
count EQU $407
HLIB_V_DB EQU $408
HLIB_DB_HALF EQU 0             ; the entire atlas is resident
HLIB_DB_SPR0 EQU 0
HLIB_V_PACE EQU $410
        INCLUDE "lib/hlib_commit.asm"
hlib_line: ret
        SAVEBIN "sprites_rope.bin",rope_rom,$-rope_rom

        ORG $d000
setup:
        HLIB_SPEED_IN_ABC setup_speed
        nextreg $52,84          ; empty private bank for the 116 decoded tiles
        nextreg $53,85
        nextreg $54,12          ; original level 5 image at $8000
        nextreg $55,13
        ld hl,$4000
        ld de,$4001
        ld bc,116*128-1
        ld (hl),0
        ldir
        ld de,$4000
        ld hl,$92cf
        ld ix,small_shape
        ld b,18
        call poses
        ld hl,$9565+20
        ld ix,tall_shape
        ld b,4
        call poses
        ld hl,$9565
        ld ix,short_shape
        ld b,10
        call poses
        ld hl,$917d
        ld ix,heli_shape
        ld b,6
        call poses
        xor a
        ld bc,$303b
        out (c),a
        ld a,1                  ; setup owns DMA, before game entry
        call hlib_dma_init
        ld hl,$4000
        ld b,58
.upload:
        push bc
        push hl
        call hlib_dma_sprite
        pop hl
        inc h
        pop bc
        djnz .upload
        nextreg $52,10
        nextreg $53,11
        nextreg $54,4
        nextreg $55,5
        nextreg $50,work_page
        ld hl,attrs
        ld (next_attr),hl
        nextreg $50,255
        nextreg $43,$20
        nextreg $40,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,$1f
        nextreg $44,1
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $1c,2
        nextreg $19,24
        nextreg $19,231
        nextreg $19,0
        nextreg $19,143
        nextreg $15,1
        HLIB_SPEED_OUT_A setup_speed
        ret

        INCLUDE "darkman_pose.inc"

; Width in ULA bytes, height and width in 16x16 tiles.
        MACRO snake_shape cols, height, tiles
        DUP height,yy
        DUP cols,xx
        dw ((yy/16)*tiles+xx/2)*128+(yy&15)*8+(xx&1)*4
        IF yy & 1
        dw (yy*cols+cols-1-xx)*2
        ELSE
        dw (yy*cols+xx)*2
        ENDIF
        db 1
        EDUP
        EDUP
        ENDM
small_shape:
        DUP 16,yy
        DUP 2,xx
        dw yy*8+xx*4,yy*4+2+xx
        db -2
        EDUP
        EDUP
        dw $8000+128
tall_shape:
        snake_shape 3,48,2
        dw $8000+6*128
short_shape:
        snake_shape 2,24,1
        dw $8000+2*128
heli_shape:
        snake_shape 6,36,3
        DUP 12,yy
        DUP 3,xx
        dw (((yy+36)/16)*3+(xx+2)/2)*128+((yy+36)&15)*8+((xx+2)&1)*4
        IF yy & 1
        dw 432+(yy*3+2-xx)*2
        ELSE
        dw 432+(yy*3+xx)*2
        ENDIF
        db 1
        EDUP
        EDUP
        dw $8000+9*128
setup_speed: db 0
        DEFINE HLIB_PC_OTIR
        INCLUDE "lib/hlib_dma.asm"
        ASSERT $ < $e000
        SAVEBIN "sprites_setup.bin",setup,$-setup

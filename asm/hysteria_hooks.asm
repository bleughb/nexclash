; Hysteria gameplay diagnostic. Keep the machine's native screen and replay
; the art stencils into a one-bit plane. At publication, each owned bit
; uses its native cell's ink or paper. Sprite index zero is transparent.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $386e
        MACRO ENTER name, task
name:
        nextreg $53,30
        jp task
        ENDM
        ENTER regular,standard_draw
        ENTER giant,large_draw
        ENTER effect,sampled_draw
        ENTER raw,raw_draw
        ENTER ground,ground_clear
        ENTER sky,sky_clear
        ENTER middle,middle_clear
        ENTER low_band,low_clear
        ENTER bolt,bolt_draw
        ENTER print8,clear_glyph
        ENTER print1,clear_line
        ENTER begin,fast_begin
        ENTER normal,fast_end
        ENTER finish,present
        ENTER reset,reset_tiles
        MACRO RESUME name, address
name:   nextreg $53,11
        jp address
        ENDM
        RESUME regular_end,$a0fd
        RESUME giant_end,$9999
        RESUME effect_end,$a188
        RESUME raw_end,$a236
        RESUME ground_end,$a3e6
        RESUME sky_end,$a798
        RESUME middle_end,$a2af
        RESUME low_end,$a482
        RESUME clear_end,$ac37
        RESUME present_end,$a53f
bolt_end: nextreg $53,11
        bit 2,(iy+14)
        jp $a7e1
        RESUME glyph_end,$ab86
        RESUME line_end,$ad3f
        RESUME begin_end,$a38a
        RESUME normal_end,$919f
rom_end:

        ORG $6000
        MACRO R_START
        push af
        ld a,r
        ld (initial_r),a
        pop af
        ENDM
        MACRO R_END correction
        push af
        ld a,(initial_r)
        rlca
        sub correction*2
        rrca
        ld r,a
        pop af
        ENDM
        MACRO SAVE
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_SP
        nextreg $50,32
        nextreg $51,33
        ENDM
        MACRO RESTORE
        nextreg $51,$ff
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; The borrowed screen/source stack is confined to the native drawing pass.
; Latch the user's clock once and return it before game logic and sound.
fast_begin:
        R_START
        push af
        push bc
        HLIB_SPEED_IN_ABC native_speed
        pop bc
        pop af
        R_END 11
        jp begin_end
fast_end:
        R_START
        HLIB_SPEED_OUT native_speed
        R_END 11
        jp normal_end
bolt_draw:
        R_START
        SAVE
        res 6,h
        ld c,3
        ld iyh,high active
.row:   push hl
        call .byte
        inc l
        call .byte
        pop hl
        inc h
        dec c
        jr nz,.row
        RESTORE
        R_END 12
        jp bolt_end
.byte:  ld (hl),255
        set 5,h
        ld a,(hl)
        res 5,h
        ld iyl,a
        ld (iy+0),1
        ret
clear_glyph:
        R_START
        SAVE
        res 6,h
        ld b,8
.erase: ld (hl),0
        dec h
        djnz .erase
        RESTORE
        R_END 11
        jp glyph_end
clear_line:
        R_START
        SAVE
        res 6,h
        ld (hl),0
        RESTORE
        R_END 11
        jp line_end

; All four sites precede LD SP,art. Keep the game's real stack available
; until the companion is done. The return gates execute outside slot 3.
standard_draw:
        R_START
        ld (source),hl
        exx
        ld (destination),hl
        exx
        ex af,af'
        ld (pairs),a
        ex af,af'
        SAVE
        ld a,ixl
        cp $03
        ld a,2
        jr nz,.width
        inc a
.width: ld (width),a
        xor a
        ld (solid),a
        call draw
        RESTORE
        ld ($aaba),sp
        R_END 10
        jp regular_end
large_draw:
        R_START
        ld (source),hl
        exx
        ld (destination),hl
        exx
        SAVE
        ld a,6
        ld (width),a
        ld a,28
        ld (pairs),a
        xor a
        ld (solid),a
        call draw
        RESTORE
        ld ($aaba),sp
        R_END 10
        jp giant_end
raw_draw:
        R_START
        ld (source),hl
        exx
        ld (destination),hl
        exx
        SAVE
        ld a,1
        ld (solid),a
        ld a,3
        ld (width),a
        ld a,8
        ld (pairs),a
        call draw
        RESTORE
        ld ($aaba),sp
        R_END 10
        jp raw_end
sampled_draw:
        R_START
        SAVE
        ld hl,$def0
        ld (source),hl
        ld hl,$48ef
        ld (destination),hl
        ld a,3
        ld (width),a
        ld a,16
        ld (pairs),a
        xor a
        ld (solid),a
        call draw
        RESTORE
        ld ($aaba),sp
        R_END 10
        jp effect_end

; Source pairs are stored in serpentine order. Hysteria uses a preserve
; mask and ORs the graphic. An OR claims even a previously set bit.
draw:
        ld de,(source)
        ld hl,(destination)
        res 6,h
        ld a,(pairs)
        ld b,a
        ld iyh,high active
.pair:  push bc
        ld a,(width)
        ld c,a
        push hl
.forward:
        call claim
        inc l
        dec c
        jr nz,.forward
        dec l
        inc h
        ld a,(width)
        ld c,a
.back:  call claim
        dec l
        dec c
        jr nz,.back
        pop hl
        inc h
        inc h
        ld a,h
        and 7
        jr nz,.next
        ld a,l
        add a,32
        ld l,a
        jr c,.next
        ld a,h
        sub 8
        ld h,a
.next:  pop bc
        djnz .pair
        ret

claim:  ld a,(solid)
        or a
        ld a,$ff
        jr nz,.cover
        ld a,(de)
        inc de
        cpl
        ld b,a
        ld a,(de)
        inc de
        or b
        ret z
.cover: or (hl)
        ld (hl),a
        set 5,h
        ld a,(hl)
        res 5,h
        ld iyl,a
        ld (iy+0),1
        ret

; Strip origins are the same as the game's first destination. Ground
; and the lower stripe can move one byte sideways independently.
ground_clear:
        R_START
        SAVE
        ld a,($a388)
        cp 4
        ld hl,$1062       ; y 152, byte 2
        jr c,.left
        inc l
.left:  ld bc,16*256+28
        call clear_strip
        RESTORE
        ld hl,$88ba
        R_END 11
        jp ground_end
sky_clear:
        ; The game's SP still points into video. Restore it before SAVE.
        ld sp,($aaba)
        R_START
        SAVE
        ld hl,$00c2
        ld bc,32*256+28
        call clear_strip
        RESTORE
        R_END 12
        jp sky_end
middle_clear:
        ld sp,($aaba)
        R_START
        SAVE
        ld hl,$0843
        ld bc,56*256+27
        call clear_strip
        RESTORE
        R_END 12
        jp middle_end
low_clear:
        ld sp,($aaba)
        R_START
        SAVE
        ld a,($a389)
        cp 4
        ld hl,$1022
        jr c,.left
        inc l
.left:  ld bc,16*256+28
        call clear_strip
        RESTORE
        R_END 12
        jp low_end

clear_strip:
.row:   push hl
        ld a,c
        cp 28
        ld a,0
        jr nz,.common
        ld (hl),a
        inc l
.common:
        DUP 26
        ld (hl),a
        inc l
        EDUP
        ld (hl),a
        pop hl
        inc h
        ld a,h
        and 7
        jr nz,.next
        ld a,l
        add a,32
        ld l,a
        jr c,.next
        ld a,h
        sub 8
        ld h,a
.next:  djnz .row
        ret

reset_tiles:
        R_START
        SAVE
        ld hl,0
        ld de,1
        ld bc,6143
        ld (hl),0
        ldir
        call hide_all
        nextreg $69,0
        RESTORE
        ld bc,6143
        R_END 11
        jp clear_end

; Pixels are expanded only in tiles touched by a figure. Each 256-entry
; table maps (four cover bits, four native ink bits) to two packed bytes.
present:
        R_START
        SAVE
        ld hl,active
        xor a
        ld (slots),a
.scan:  ld a,(hl)
        or a
        jr z,.advance
        push hl
        ld a,l
        call make_tile
        pop hl
        ld (hl),a
.advance:
        inc l
        ld a,l
        cp 192
        jr c,.scan
        ; Inactive patterns are ready. Transfer the logical bitmap and
        ; switch all attributes at one border. Unused slots stay hidden.
        nextreg $55,14
        ld bc,$243b
        ld a,$1e
        out (c),a
        inc b
.high:  in a,(c)
        and 1
        jr z,.high
        dec b
        ld a,$1f
        out (c),a
        inc b
.zero:  in a,(c)
        or a
        jr nz,.zero
        dec b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        jr z,.high
        dec b
        ld a,$1f
        out (c),a
        inc b
.edge:  in a,(c)
        or a
        jr z,.edge
.commit:
        ld hl,screen_dma
        ld bc,(screen_dma_end-screen_dma)*256+$6b
        otir
        ld bc,$303b
        xor a
        out (c),a
        ld hl,attributes
        ld bc,$0057
        otir
        ld b,64
        otir
        nextreg $69,$40
        nextreg $55,5
        ld a,(half)
        xor 64
        ld (half),a
        ld hl,attributes+3
        ld de,5
        ld b,64
.hide:  ld (hl),$40
        add hl,de
        djnz .hide
        RESTORE
        R_END 11
        jp present_end

make_tile:
        ld (tile),a
        ld l,a
        ld h,0
        add hl,hl
        ld de,addresses
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld ix,pattern
        xor a
        ld (nonempty),a
        call cell_band
        ; Advance eight bitmap rows from the upper left 8x8 cell.
        ld a,l
        add a,32
        ld l,a
        jr nc,.bottom
        ld a,h
        add a,8
        ld h,a
.bottom:
        ld ix,pattern+64
        call cell_band
        ld a,(nonempty)
        or a
        ret z
        ld a,(slots)
        cp 64
        ret nc
        ld e,a
        ld a,(half)
        or e
        ld (pattern_id),a
        rrca
        ld bc,$303b
        out (c),a
        ld hl,pattern_dma
        ld bc,(pattern_dma_end-pattern_dma)*256+$6b
        otir
        ld a,(slots)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,attributes
        add hl,de
        ld a,(tile)
        and 15
        swapnib
        add a,32
        ld (hl),a
        inc hl
        ld d,0
        rl d
        ld a,(tile)
        and $f0
        add a,32
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld a,(pattern_id)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(pattern_id)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        ld a,(slots)
        inc a
        ld (slots),a
        ld a,1
        ret
cell_band:
        call expand_cell
        inc l
        ld de,4
        add ix,de
        call expand_cell
        dec l
        ret

; There are sixteen attributes per MMU page. Each selects a pair of
; 256-byte tables for the left and right two pixels of a four-pixel group.
; Bind the cell's ink/paper once for all eight rows.
expand_cell:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,(hl)
        ld d,a
        swapnib
        and 7
        add a,34
        nextreg $55,a
        ld a,d
        and 15
        add a,a
        add a,$a0
        ld d,a
        pop hl
        push hl
        DUP 8, row
        ld a,(hl)
        or a
        jr z,1F
        ld b,a
        ld (nonempty),a
        set 6,h
        ld c,(hl)
        res 6,h
        ld a,c
        swapnib
        and 15
        ld e,a
        ld a,b
        and $f0
        or e
        ld e,a
        ld a,(de)
        ld (ix+row*8),a
        inc d
        ld a,(de)
        ld (ix+row*8+1),a
        ld a,b
        swapnib
        and $f0
        ld b,a
        ld a,c
        and 15
        or b
        ld e,a
        ld a,(de)
        ld (ix+row*8+3),a
        dec d
        ld a,(de)
        ld (ix+row*8+2),a
        jr 2F
1:  ld (ix+row*8),a
        ld (ix+row*8+1),a
        ld (ix+row*8+2),a
        ld (ix+row*8+3),a
2:      inc h
        EDUP
        pop hl
        ret
hide_all:
        xor a
.loop:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.loop
        ret
native_speed: db 0
initial_r: db 0
source: dw 0
destination: dw 0
width: db 0
pairs: db 0
solid: db 0
tile: db 0
slots: db 0
pattern_id: db 0
half: db 0
screen_dma:
        db $83,$c3,$7d
        dw $4000,6912
        db $54,2,$50,2,$ad
        dw $a000
        db $82,$cf,$87
screen_dma_end:
pattern_dma:
        db $83,$c3,$7d
        dw pattern,128
        db $54,2,$68,2,$ad
        dw $005b
        db $82,$cf,$87
pattern_dma_end:
attributes:
        DUP 64
        db 0,0,0,$40,$80
        EDUP
nonempty: db 0
pattern: ds 128
        ALIGN 256
active: ds 256
addresses: ds 384
work_end:
        ASSERT work_end <= $8000
        ORG $d000
setup:  nextreg $43,$20
        nextreg $40,1
        ld hl,palette
        ld b,15
.colour:ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .colour
        nextreg $4b,0
        xor a
.loop:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.loop
        nextreg $15,1
        ret
; RGB332 encodes the ULA's two brightness levels exactly. Bright magenta
; uses the Next's non-keyed shade. Both black attributes use opaque index 1.
palette: db $00,$02,$a0,$a2,$14,$16,$b4,$b6
         db $03,$e0,$e7,$1c,$1f,$fc,$ff
; Regenerate the retail row-address table after NEXLOAD.
setup_retail:
        ld hl,$5b00
.row:   ld a,l
        add a,a
        add a,a
        and $e0
        ld (hl),a
        inc l
        ld a,l
        cp 192
        jr c,.row
        xor a
.zeros: ld (hl),a
        inc l
        jr nz,.zeros
        jp setup
setup_end:
        SAVEBIN "hy_rom.bin",$386e,rom_end-$386e
        SAVEBIN "hy_work.bin",$6000,work_end-$6000
        SAVEBIN "hy_setup.bin",setup,setup_end-setup

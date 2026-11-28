; Hysteria gameplay diagnostic. Keep the machine's native screen and replay
; the art stencils into a one-bit plane. At publication, each owned bit
; uses its native cell's ink or paper. Sprite index zero is transparent.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ; The native screen exchange ends at $6207 and the next graphics
        ; start at $6300. Mirror these gates at the same offset in both
        ; pages, so the JP after each MMU switch is fetched from its new page.
        ORG $6208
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
        ENTER scroll,paced_scroll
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
        RESUME scroll_end,$a2b0
        RESUME present_end,$aa5a
bolt_end: nextreg $53,11
        bit 2,(iy+14)
        jp $a7e1
        RESUME glyph_end,$ab86
        RESUME line_end,$ad3f
        RESUME begin_end,$a38a
        RESUME normal_end,$919f
rom_end:
        ASSERT rom_end <= $6300

        ORG $6300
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
        push hl
        push de
        push ix
        nextreg $50,32
        ; Sample the beam at the exit from the EI wait. Only the bottom
        ; border has room for the bitmap and the full sprite attribute burst.
        call border_window
present.commit:
        nextreg $55,14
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
        nextreg $55,43
        ld hl,mask_dma
        ld bc,(mask_dma_end-mask_dma)*256+$6b
        otir
        nextreg $55,5
        nextreg $50,$ff
        pop ix
        pop de
        pop hl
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
        ld (destination),hl
        push hl
        ld hl,$b000
        bit 2,(iy+14)
        jr z,.descriptor
        ld l,$10
.descriptor:
        ld (source),hl
        ld a,2
        ld (width),a
        xor a
        ld (pairs),a
        call select_figure
        pop hl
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
        ld (iy+0),2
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
; until the companion is done. The return gates occupy the same addresses in both pages.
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
        call select_figure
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
        ld (iy+0),2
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

; Prepare attributes and changed patterns from the completed picture.
; Protect visible patterns until the attribute list switches at the wait exit.
present:
        R_START
        SAVE
        nextreg $51,43          ; previous wait's mask
        nextreg $54,14          ; previous wait's bitmap and attributes
        call free_patterns
        ld hl,attributes+3
        ld de,5
        ld b,64
.hide:  ld (hl),$40
        add hl,de
        djnz .hide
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
        ; The beeper wait leaves screen RAM and ownership unchanged.
        ; Keep these attributes staged until the original wait returns.
        nextreg $55,5
        nextreg $54,4
        RESTORE
        R_END 11
        jp present_end

; The scroll is entirely in uncontended bank 2. All three native branch
; times are fixed. Spend its 3.5 MHz allowance at 28 MHz, including the
; raster DMA, and run every original rotate or stationary iteration.
paced_scroll:
        R_START
        push af
        push bc
        push hl
        nextreg $50,32
        ld bc,$243b
        ld a,$1f
        out (c),a
        ld hl,raster_dma
        ld bc,(raster_dma_end-raster_dma)*256+$6b
        otir
        nextreg $50,$ff
        ld a,(native_speed)
        or a
        jr nz,.done
        ld a,($8ad0)
        or a
        jr z,.stationary
        dec a
        jr z,.right
.left:  ld bc,8854
        jr .delay
.right: ld bc,8629
        jr .delay
.stationary:
        ld bc,8447
        add hl,bc               ; remaining eleven 28 MHz ticks
        jr .delay
.delay: dec bc
        ld a,b
        or c
        jr nz,.delay
.done:  pop hl
        pop bc
        pop af
        R_END 11
        jp scroll_end

border_window:
        ; NR $1F is the low byte of the nine-bit raster. DMA reads a little
        ; more than one line. The last transition locates the beam within
        ; that sample. Register $1E distinguishes lines above 255.
        ld bc,$243b
        ld a,$1f
        out (c),a
        ld hl,raster_dma
        ld bc,(raster_dma_end-raster_dma)*256+$6b
        otir
        ld a,(raster+511)
        ld e,a
        ld bc,$243b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        jr z,.low
        ld a,e
        cp 29                   ; 256..284 leave at least 26 complete lines
        ret c
        jr nz,.wait
        ; On line 285 accept only its first 127 DMA intervals. A different
        ; earlier sample proves the crossing was inside this sub-line window.
        ld a,(raster+384)
        cp e
        ret nz
        jr .wait
.low:   ld a,e
        cp 192
        ret nc
.wait:  dec b
        ld a,$1f
        out (c),a
        inc b
.line:  in a,(c)
        cp 192
        jr nz,.line
        ret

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
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        ld a,(de)
        or a
        jr z,.changed
        call same_tile
        or a
        jr z,.changed
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        ld a,(de)
        dec a
        ld (group),a
        ld d,high cached_ids
        ld a,(de)
        ld (pattern_id),a
        jr .describe
.changed:
        ld a,(tile)
        ld e,a
        ld d,high cached_groups
        xor a
        ld (de),a
        ld (group),a
        call try_atlas
        or a
        ret z
.selected:
        ld a,(free_count)
        or a
        ret z
        dec a
        ld (free_count),a
        ld l,a
        ld h,high free_ids
        ld a,(hl)
        ld (pattern_id),a
        rrca
        ld bc,$303b
        out (c),a
        ld hl,pattern_dma
        ld bc,(pattern_dma_end-pattern_dma)*256+$6b
        otir
        ld a,(tile)
        ld l,a
        ld h,high cached_ids
        ld a,(pattern_id)
        ld (hl),a
        ld h,high cached_groups
        ld a,(group)
        inc a
        ld (hl),a
.describe:
        ld a,(pattern_id)
        ld l,a
        ld h,high used_patterns
        ld (hl),1
        ld a,(slots)
        cp 64
        ret nc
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
        ld a,(group)
        or d
        ld (hl),a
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
; Choose a column of the compiled figure for each screen tile it touches.
; A later draw can replace a candidate. The mask and the visible ink bits
; must still match at presentation before the hardware uses that pattern.
select_figure:
        jp activate_tracking
figure_ready:
        ld de,(source)
        ld a,(de)
        ld (source_byte),a
        ld a,(pairs)
        add a,a
        jr nz,.height
        xor a
        ld (source_byte),a
        ld a,3
.height:ld (figure_height),a
        nextreg $55,44
        ld hl,(source)
        ld a,h
        sub $b0
        jp c,.done
        ld h,a
        DUP 3
        srl h
        rr l
        EDUP
        set 7,h
        set 5,h
.next:  ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or a
        jp z,.done
        ex de,hl
        push hl
        ld a,(figure_height)
        cp (hl)
        jr nz,.other
        inc hl
        ld a,(width)
        cp (hl)
        jr nz,.other
        inc hl
        ld a,(source_byte)
        cp (hl)
        jr z,.match
.other: pop hl
        ld de,3
        add hl,de
        jr .next
.match: pop hl
        ld de,5
        add hl,de
        push hl
        pop ix
        ld hl,(destination)
        res 6,h
        set 5,h
        ld a,(hl)
        ld (first_tile),a
        ld a,h
        and 7
        bit 5,l
        jr z,.phase
        or 8
.phase: ld c,a
        add a,a
        add a,a
        ld (strip_skip),a
        ld a,(figure_height)
        add a,c
        add a,15
        swapnib
        and 15
        ld (tile_rows),a
        ld a,(width)
        bit 0,l
        jr nz,.odd
        ld de,3
        add ix,de
        dec a
.odd:   srl a
        inc a
        ld b,a
.col:   push bc
        ld a,(first_tile)
        ld c,a
        ld a,(tile_rows)
        ld b,a
        ld e,(ix+0)
        ld d,(ix+1)
        ld a,(strip_skip)
        ld l,a
        ld a,e
        sub l
        ld e,a
        jr nc,.row
        dec d
.row:   ld a,c
        cp 192
        jr nc,.endcol
        ld l,c
        ld h,high atlas_pages
        ld a,(ix+2)
        ld (hl),a
        ld h,high atlas_low
        ld (hl),e
        ld h,high atlas_high
        ld (hl),d
        ld a,64
        add a,e
        ld e,a
        jr nc,.nocarry
        inc d
.nocarry:
        ld a,c
        add a,16
        ld c,a
        djnz .row
.endcol:ld de,6
        add ix,de
        ld a,(first_tile)
        inc a
        ld (first_tile),a
        and 15
        pop bc
        jr z,.done
        djnz .col
.done:  nextreg $55,5
        ret

; Compare the compiled strip against the completed tile, including transparent
; bytes and the pixels the sampled effect can contribute. On success DMA can
; use the 128 contiguous packed bytes already present in the mapped page.
; Validate the four source cells against the retained ownership and image.
; Empty quadrants impose no palette constraint. A mixed tile copies matching
; 8x8 patterns in their own colours and repaints only the differing cells.
try_atlas:
        xor a
        ld (nonempty),a
        ld (group),a
        ld (single_group),a
        ld (unmatched),a
        ld a,(tile)
        ld e,a
        ld d,high atlas_pages
        ld a,(de)
        ld (strip_page),a
        or a
        jr z,.compose
        nextreg $55,a
        ld d,high atlas_high
        ld a,(de)
        ld b,a
        ld d,high atlas_low
        ld a,(de)
        ld e,a
        ld d,b
        ld (strip_start),de
        ld iy,cell_info
        push hl
        call inspect_band
        call lower_cell
        call inspect_band
        pop hl
        ld a,(unmatched)
        or a
        jr nz,.compose
        ld a,(nonempty)
        or a
        ret z
        ld a,(single_group)
        ld (group),a
        ld hl,(strip_start)
        add hl,hl
        ld a,h
        add a,$70
        ld h,a
        ld (pattern_dma+3),hl
        ld a,1
        ret
.compose:
        ld de,pattern
        ld (pattern_dma+3),de
        ld iy,cell_info
        ld ix,pattern
        call compose_band
        call lower_cell
        ld ix,pattern+64
        call compose_band
        ld a,(nonempty)
        ret

lower_cell:
        ld a,l
        add a,32
        ld l,a
        ret nc
        ld a,h
        add a,8
        ld h,a
        ret

inspect_band:
        push de
        call inspect_cell
        inc l
        inc de
        inc de
        call inspect_cell
        dec l
        pop de
        ex de,hl
        ld bc,32
        add hl,bc
        ex de,hl
        ret

inspect_cell:
        push de
        push hl
        ld (verify_sp+1),sp
        ex de,hl
        ld sp,hl
        ex de,hl
        DUP 8, row
        pop bc
        ld a,(hl)
        cp c
        jp nz,.miss
        set 6,h
        and (hl)
        res 6,h
        cp b
        jp nz,.miss
        IF row < 7
        inc sp
        inc sp
        inc h
        ENDIF
        EDUP
        scf
        jr verify_sp
.miss:  or a
verify_sp:
        ld sp,0
        pop hl
        pop de
        jr nc,piece_miss
        push hl
        push de
        ex de,hl
        set 3,h                 ; coloured column directory at offset $800
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl                  ; restore native DE below, after saving offset
        ld (iy+1),e
        ld (iy+2),d
        ex de,hl
        pop hl
        ld a,(iy+1)
        or (iy+2)
        jr z,piece_empty
        ld (nonempty),a
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,(hl)
        and 127
        ld h,high colour_groups
        ld l,a
        ld a,(hl)
        pop hl
        or a
        jr z,piece_miss
        ld (iy+0),a
        ld b,a
        ld a,(single_group)
        or a
        jr z,.first
        cp b
        jr z,piece_next
        ld a,1
        ld (unmatched),a
        jr piece_next
.first: ld a,b
        ld (single_group),a
        jr piece_next
piece_empty:
        ld (iy+0),1
        jr piece_next
piece_miss:
        xor a
        ld (iy+0),a
        inc a
        ld (unmatched),a
piece_next:
        inc iy
        inc iy
        inc iy
        ret

compose_band:
        call compose_cell
        inc l
        ld de,4
        add ix,de
        call compose_cell
        dec l
        ret

compose_cell:
        ld a,(strip_page)
        or a
        jp z,.native
        ld a,(iy+0)
        or a
        jp z,.native
        push hl
        ld l,(iy+1)
        ld h,(iy+2)
        ; Group 1 starts at page 104. Offset zero is the transparent cell.
        and $f0
        jr nz,.colour
        ld a,16
.colour:srl a
        add a,96
        ld b,a
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,b
        nextreg $55,a
        ld a,h
        and 31
        or $a0
        ld h,a
        push ix
        pop de
        DUP 8, row
        DUP 4
        ldi
        EDUP
        IF row < 7
        add de,4
        ENDIF
        EDUP
        pop hl
        jp piece_next
.native:call expand_cell
        jp piece_next

; At entry to each publication, only patterns used by the preceding picture
; need protection. A retained tile names that same hardware pattern directly.
free_patterns:
        ld hl,used_patterns
        ld de,free_ids
        ld b,128
.loop:  ld a,(hl)
        ld (hl),0
        or a
        jr nz,.used
        ld a,l
        ld (de),a
        inc e
.used:  inc l
        djnz .loop
        ld a,e
        ld (free_count),a
        ret

; Compare a previously published tile against the new bitmap, coverage and
; cell attributes. Unowned bitmap changes can never affect the pattern. If
; all four attributes are black on black only coverage can change its image.
same_tile:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,h
        add a,$40
        ld d,a
        ld e,l
        ld c,0
        DUP 4, cell
        ld a,(de)
        cp (hl)
        jp nz,.changed
        or c
        ld c,a
        IF cell == 1
        ld a,31
        add a,l
        ld l,a
        ld e,a
        ELSE
        inc l
        inc e
        ENDIF
        EDUP
        pop hl
        push hl
        ld e,l
        ld a,h
        or $20
        ld d,a
        call compare_mask
        jr nz,.changed
        ld a,c
        and $3f
        jr z,.equal
        pop hl
        push hl
        ld e,l
        ld a,h
        or $80
        ld d,a
        set 6,h
        call compare_ink
        jr nz,.changed
.equal: pop hl
        ld a,1
        ret
.changed:
        pop hl
        xor a
        ret

        MACRO NEXT_BAND dest
        ld a,l
        add a,32
        ld l,a
        ld e,a
        jr c,dest
        ld a,h
        sub 8
        ld h,a
        ld a,d
        sub 8
        ld d,a
dest:
        ENDM

compare_mask:
        ld b,2
.band:
        DUP 8
        ld a,(de)
        cp (hl)
        ret nz
        inc e
        inc l
        ld a,(de)
        cp (hl)
        ret nz
        dec e
        dec l
        inc h
        inc d
        EDUP
        NEXT_BAND .next
        djnz .band
        xor a
        ret

compare_ink:
        ld b,2
.band:  DUP 8
        DUP 2, side
        ld a,(de)
        xor (hl)
        jr z,1F
        res 6,h
        and (hl)
        set 6,h
        ret nz
1:
        IF side == 0
        inc l
        inc e
        ELSE
        dec l
        dec e
        ENDIF
        EDUP
        inc h
        inc d
        EDUP
        NEXT_BAND .next
        dec b
        jp nz,.band
        xor a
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
strip_start: dw 0
strip_page: db 0
single_group: db 0
unmatched: db 0
cell_info: ds 12
free_count: db 0
; Title text and clears run at the native clock until a figure first owns
; a pixel. The builder guards every site before emitting this install list.
activate_tracking:
        ld hl,late_sites
        ld b,7
.site:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push bc
        ld bc,3
        ldir
        pop bc
        djnz .site
        ld hl,figure_ready
        ld (select_figure+1),hl
        jp figure_ready
late_sites: ds 7*5
source_byte: db 0
figure_height: db 0
first_tile: db 0
strip_skip: db 0
tile_rows: db 0
group: db 0
mask_dma:
        db $83,$c3,$7d
        dw 0,6144
        db $54,2,$50,2,$ad
        dw $a000
        db $82,$cf,$87
mask_dma_end:
raster_dma:
        db $83,$c3,$7d
        dw $253b,512
        db $6c,2,$50,2,$ad
        dw raster
        db $82,$cf,$87
raster_dma_end:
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
atlas_pages: ds 256
atlas_low: ds 256
atlas_high: ds 256
colour_groups: ds 256
raster EQU $1800  ; spare bytes after the retained mask in slot zero
cached_ids: ds 256
cached_groups: ds 256
used_patterns: ds 128
        ALIGN 256
free_ids: ds 128
addresses: ds 384
work_end:
        ASSERT work_end <= $8000
        ORG $d000
setup:  nextreg 7,3
        nextreg $43,$20
        nextreg $40,1
        ld hl,palette
        ld b,15
.colour:ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .colour
        ld hl,atlas_palette
        ld b,12
        ld c,17
.group: ld a,c
        nextreg $40,a
        ld a,(hl)
        nextreg $41,a
        inc hl
        ld a,(hl)
        nextreg $41,a
        inc hl
        ld a,c
        add a,16
        ld c,a
        djnz .group
        nextreg $4b,0
        xor a
.loop:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.loop
        nextreg $15,1
        ; The retail title polls in six M1 fetches every 336 ticks. Match
        ; both its keyboard phase and R at the first physical interrupt.
        ld bc,822
.phase: dec bc
        ld a,b
        or c
        jr nz,.phase
        inc hl
        nop
        nextreg 7,0
        ret
; RGB332 encodes the ULA's two brightness levels exactly. Bright magenta
; uses the Next's non-keyed shade. Both black attributes use opaque index 1.
palette: db $00,$02,$a0,$a2,$14,$16,$b4,$b6
         db $03,$e0,$e7,$1c,$1f,$fc,$ff
; Ink and paper entries for the twelve precoloured atlas groups.
atlas_palette: db $00,$00,$00,$1f,$00,$b6,$00,$ff,$00,$1c,$00,$fc,$00,$b4,$00,$14,$03,$fc,$03,$1c,$03,$ff,$00,$16
; Regenerate the retail row-address table after NEXLOAD.
setup_retail:
        nextreg 7,3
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
        SAVEBIN "hy_rom.bin",$6208,rom_end-$6208
        SAVEBIN "hy_work.bin",$6000,work_end-$6000
        SAVEBIN "hy_setup.bin",setup,setup_end-setup

; Hysteria hardware sprites. Keep the machine's native screen and replay
; the art stencils into a one-bit plane. At publication, each owned bit
; takes the colour of the figure kind that last covered it: owned ink stays
; black, and black-on-black cells stay black. Sprite index zero is transparent.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
; MMU page 45 holds this picture's figure list per screen tile. It is mapped
; at $C000 (the 48K top bank's first page) only while figures are selected
; and while patterns are prepared.
KINDS_PAGE EQU 45
k_head  EQU $c000               ; newest entry for each tile, zero for none
k_sig   EQU $c100               ; the tile's colour group, $ff for several
k_cached EQU $c200              ; k_sig when the tile's pattern was made
e_low   EQU $c300               ; entry: strip window for the tile
e_high  EQU $c400
e_page  EQU $c500
e_group EQU $c600               ; entry: colour group << 4
e_next  EQU $c700               ; entry: the next older entry of the tile
k_rem   EQU $c800               ; eight owned rows still without a figure
k_sel   EQU $c808               ; eight rows the current figure owns
k_gattr EQU $c810               ; group -> ULA attribute (built from the kinds)
k_top   EQU $c820
k_fig   EQU $c821
k_shimmer EQU $c822             ; the hit shimmer's group << 4 (built)
k_entry EQU $c823
k_offset EQU $c824
k_cand  EQU $c825
k_ntouch EQU $c826              ; tiles listed this picture
k_touched EQU $c900             ; those tiles, cleared after publication
k_ptr   EQU $c827               ; the current entry's rows for this cell
k_nslots EQU $c829
k_slots EQU $c840               ; eight of: colour group, eight rows
k_list  EQU $c890               ; the figures with pixels in this cell
k_tp    EQU $c8a0               ; four XOR values for two pixels (aligned)
k_gink  EQU $c8b0               ; group -> palette index of its ink (built)
k_gpaper EQU $c8c0              ; group -> palette index of its paper (built)
k_base  EQU $c82a               ; the slot painted first
k_bgroup EQU $c82b
k_nnew  EQU $c82c
k_nold  EQU $c82d
k_row   EQU $c82e
k_zx81  EQU $c830               ; the game's COLOUR option is ZX81 ($8AE0)
k_gzx   EQU $c8d0               ; group -> its ZX81 group (built): bright white
ZX81_GROUP EQU $e0              ; bright white ink on black: a bolt in ZX81
k_c0    EQU $d000               ; hash of the figure list when a mixed
k_c1    EQU $d100               ; tile's pattern was made (24 bits)
k_c2    EQU $d200
k_h2tmp EQU $c82f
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
        RESUME scroll_end,$918e
        RESUME present_end,$8ebf
bolt_end: nextreg $53,11
        bit 2,(iy+14)
        jp $a7e1
        RESUME glyph_end,$ab86
        RESUME line_end,$ad3f
        RESUME begin_end,$8ec6
        RESUME normal_end,$919f
        ENTER resume_turbo,repaint_fast
        RESUME repaint_end,$a767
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
        MACRO PUSH_RENDER_STATE
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_SP
        ENDM
        MACRO POP_RENDER_STATE
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        MACRO SAVE
        PUSH_RENDER_STATE
        nextreg $50,32
        nextreg $51,33
        ENDM
        MACRO RESTORE
        nextreg $51,$ff
        nextreg $50,$ff
        POP_RENDER_STATE
        ENDM

; The retail printer also runs with interrupts enabled during game over.
; Leave both low-memory pages visible to the ISR. The native 48K top bank
; is bank 0. Repeat the page write to preserve both NEXTREG instruction times.
        MACRO GLYPH_ENTER
        PUSH_RENDER_STATE
        nextreg $56,32
        nextreg $56,32
        set 7,h
        ENDM
        MACRO GLYPH_LEAVE
        nextreg $56,0
        nextreg $56,0
        POP_RENDER_STATE
        ENDM

; Low part of MMU 3 is available before the common game gateways.
        ORG $6000
bootstrap:
        R_START
        push de
        push ix
        push iy
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (native_speed),a
        nextreg 7,2
        nextreg $55,14
        call bank_start
        nextreg $55,5
        nextreg $50,32
        nextreg $51,33
start_records:
        jp first_records
level_capture:
        nextreg $51,31
        call level_capture_aux
        nextreg $51,33
        ld ix,records
        call collect_shape
        xor a
        ld (records+3),a
        nextreg $51,31
        call clear_bands
        nextreg $51,33
first_records:
        ld ix,records
        ld b,4
.collect:
        push bc
        ld a,(ix+3)
        or a
        call nz,collect_shape
        ld de,4
        add ix,de
        pop bc
        djnz .collect
        ld hl,restore_scroll
        ld de,records
        ld bc,restore_scroll_end-restore_scroll
        ldir
        ld hl,$acf1
        ld ($a0d2),hl
        ld hl,resume_opening
        ld (start_records+1),hl
opening_init:
        call init_patterns
resume_opening:
        call prepare_frame
        ; Invert the original bytes with the game's live XOR operand.
        ld hl,($918f)
        ld bc,896
        call $9194
        push hl
        nextreg $55,14
        ld hl,375475&65535
        ld (bank_due),hl
        ld a,375475>>16
        ld (bank_due+2),a
        call bank_wait
        nextreg $55,5
        ld bc,$183b
        ld a,3
        out (c),a
        inc b
        out (c),a
        nextreg $51,$ff
        nextreg $50,$ff
        HLIB_SPEED_OUT native_speed
        pop hl
        pop iy
        pop ix
        pop de
        ld bc,256
        ld a,b
        or c
        R_END 9
        jp boot_return

collect_shape:
        push ix
        ld e,(ix+0)
        ld d,(ix+1)
        pixelad
        ld (destination),hl
        ld a,e
        and 6
        ld c,a
        ld a,(ix+2)
        ld e,a
        add a,a
        add a,e
        add a,$4b
        ld l,a
        ld h,$88
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld a,(hl)
        add a,$33
        ld l,a
        ld a,(hl)
        cp $03
        ld a,2
        jr nz,.width
        inc a
.width: ld (width),a
        inc l
        inc l
        ld a,(hl)
        ld (pairs),a
        inc l
        ld a,(hl)
        add a,c
        ld l,a
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        add hl,de
        ld (source),hl
        xor a
        ld (solid),a
        call draw
        pop ix
        ret
restart_records:
        nextreg $51,31
        call restart_clean
        nextreg $51,33
        jp first_records
; $9D55 tests the death flag and $8F58 decrements the countdown.
; Arm only the last ground pass, leaving normal draw deadlines untouched.
arm_game_over:
        ld ($a0fb),a
        ld a,($8ac7)
        or a
        ret z
        ld a,($9e02)
        dec a
        ret nz
        nextreg $51,31
        call unhook_game
        nextreg $51,33
        ret

game_over_wait:
        nextreg $55,5
        ld hl,$73ed
        ld ($a0f9),hl
        ld hl,$ba21
        ld ($a3e3),hl
        ld a,$ba
        ld ($a0fb),a
        ld a,$88
        ld ($a3e5),a
        ld hl,opening_xy
        ld ($a0d2),hl
        ld hl,bank_wait
        ld (terminal_wait+1),hl
        nextreg $69,0
        nextreg $15,0
        nextreg $55,14
        jp bank_wait
        ASSERT $ <= $61af

        ORG $61af
; Burn HL ticks plus a fixed call cost. The coarse loop is 64 ticks.
; The four short tails cost 4, 5, 6 or 7 extra ticks (using RET NC).
delay_hl:
        push bc
        ld a,l
        and 63
        ld e,a
        add hl,hl
        add hl,hl
        ld b,h
        inc b
        jr .test
.burn:  DUP 10
        nop
        EDUP
        add hl,de
.test:  djnz .burn             ; 40+11+13
        ld a,e
        rrca
        rrca
        and 15
        cpl
        add a,17
        ld (.jump+1),a
        ld a,e
        and 3
        ld hl,.tails
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        scf
        jp (hl)
.tails: nop
        jp .jump
        ret nc
        jp .jump
        inc de
        jp .jump
        ld e,(hl)
        jp .jump
.jump:  jr $
        DUP 16
        nop
        EDUP
        pop bc
        ret
        ASSERT $ <= $6208

        ORG $b900
; PIXELAD frees the cycles used by the original shifts at $ACF1.
; Observe native opening figure arguments at the original speed and R.
opening_xy:
        ld hl,records
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld (hl),c
        inc l
        ld (hl),l
        inc l
        res 4,l
        ld (opening_xy+1),hl
        nop
        ld a,r
        rlca
        add a,20
        rrca
        ld r,a
        pixelad
        ld a,l
        or a
        ret
        ASSERT $ <= $b920
        ORG $b920
records: ds 16
boot_gate:
        nextreg $53,30
        jp bootstrap
boot_return:
        nextreg $53,11
        jp $9194
        ASSERT $ <= $b940
        ORG $b940
leave_gate:
        nextreg $53,30
        jp leave_level
        ORG $b948
finish_uc:
        nextreg $53,30
        jp present
finish_out_uc:
        nextreg $53,11
        jp $8ebf
normal_out_uc:
        nextreg $53,11
        jp $919f
scratch_end:

        ORG $6300
; The borrowed screen/source stack is confined to the native drawing pass.
; Latch the user's clock once and return it before game logic and sound.
fast_begin:
        ; A38A replaces AF, BC, DE, HL and IX before reading them.
        ld a,r
        ld (initial_r),a
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (native_speed),a
        nextreg 7,2
        nextreg $55,14
        call bank_start
        nextreg $55,5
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
        ld hl,attribute_dma
        ld bc,(attribute_dma_end-attribute_dma)*256+$6b
        otir
        nextreg $69,$40
        nextreg $55,5
        nextreg $50,$ff
        ld a,(initial_r)
        rlca
        sub 12
        rrca
        ld r,a
        call $a38a
after_first_ground:
        R_START
        push af
        push hl
        ld a,$c3
        ld ($a0f9),a
        ld ($a3e3),a
        ld hl,regular
        ld ($a0fa),hl
        ld hl,ground
        ld ($a3e4),hl
        push de
ground_time:
        ld hl,0
        nextreg $55,14
        ld de,-3103
        add hl,de
        ld (bank_due),hl
        xor a
        ld (bank_due+2),a
terminal_wait:
        call bank_wait
        nextreg $55,5
        pop de
        pop hl
        ld a,(initial_r)
        rlca
        sub 22
        rrca
        ld r,a
        ld a,(native_speed)
        nextreg 7,a
        pop af
        jp begin_end
fast_end:
        R_START
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        nextreg $51,31
        call project_late
        nextreg $51,$ff
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af

        push af
        push hl
        nextreg $51,31
        call restore_stripes
        push bc
        push de
        nextreg $54,31
        call choose_phase
        nextreg $54,4
        pop de
        pop bc
        nextreg $51,$ff
        pop hl
        pop af
        HLIB_SPEED_OUT native_speed
        R_END 11
        jp normal_out_uc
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
        GLYPH_ENTER
        ld b,8
.erase: ld (hl),0
        dec h
        djnz .erase
        GLYPH_LEAVE
        R_END 11
        jp glyph_end
clear_line:
        R_START
        GLYPH_ENTER
        ld (hl),0
        GLYPH_LEAVE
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
        nextreg $54,31
        nextreg $54,4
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
        ld a,2                  ; masked, in the hit shimmer's colour
        ld (solid),a
        call draw
        xor a
        ld (solid),a
        RESTORE
        ld ($aaba),sp
        R_END 10
        jp effect_end

; Source pairs are stored in serpentine order. Hysteria uses a preserve
; mask and ORs the graphic. An OR claims even a previously set bit.
draw:
        call select_figure
        nextreg $54,31
        call claim_shape
        nextreg $54,4
        ret

; Strip origins are the same as the game's first destination. Ground
; and the lower stripe can move one byte sideways independently.
ground_clear:
        R_START
        SAVE
        nextreg $54,31
        nextreg $54,4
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

; Clear B rows of C (27 or 28) mask bytes from HL, keeping DE. With
; interrupts off (every recorded caller) PUSH writes two bytes at a time.
clear_strip:
        ld a,i
        jp pe,clear_bytes
        ld a,i                  ; off, or an interrupt was accepted at the end of the first read (card patch.iff-safe-read)
        jp pe,clear_bytes
        ld (.done+1),sp
        ld (.keep+1),de
        ld de,0
.row:   ld a,l
        add a,c
        ld (.top+1),a
        ld a,h
        ld (.top+2),a
.top:   ld sp,0
        ld (hl),d
        DUP 13
        push de
        EDUP
        bit 0,c
        jr nz,.odd
        push de
.odd:   inc h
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
.done:  ld sp,0
.keep:  ld de,0
        ret
clear_bytes:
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
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 7,2
        nextreg $50,32
        nextreg $51,33
        call meter_prep
        call prepare_frame
        call stage_mask
        call meter_settle
        RESTORE
        R_END 11
        jp finish_out_uc
leave_level:
        R_START
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        nextreg 7,2
        nextreg $50,32
        nextreg $51,33
        call meter_prep
        nextreg $51,31
        call stage_message
        nextreg $51,33
        call meter_settle
        RESTORE
        R_END 11
        jp scroll_end
prepare_frame:
        nextreg $51,43          ; previous wait's mask
        nextreg $54,14          ; previous wait's bitmap and attributes
        nextreg $56,KINDS_PAGE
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
        call kinds_reset        ; the next picture's figures start a new list
        nextreg $56,0
        ld a,(slots)
        ld b,a
        ld a,(last_slots)
        cp b
        jr nc,.larger
        ld a,b
.larger:or a
        jr nz,.length
        inc a
.length:ld d,a
        ld e,5
        mul d,e
        ld (attribute_dma+5),de
        ld a,b
        ld (last_slots),a
        ; The beeper wait leaves screen RAM and ownership unchanged.
        ; Keep these attributes staged until the original wait returns.
        nextreg $55,5
        nextreg $54,4
        nextreg $51,33
        ld hl,($88ba)
        ld (standing_shape),hl
        ld a,($88bc)
        ld (standing_shape+2),a
        ld a,($a388)
        and 4
        rrca
        rrca
        add a,$62
        ld (standing_col+1),a
        ld hl,5792*8
        ld a,($a388)
        cp 4
        jr c,.offset
        ld de,-8               ; JR C vs INC L, seven extra clock ticks saved
        add hl,de
.offset:ex de,hl
        ld a,($8ad0)
        add a,a
        add a,60
        ld l,a
        ld h,$8b
        ld c,(hl)
        ld a,c
        or a
        jr z,.ground_time
        ex de,hl
        push de
        ld de,8*57
        add hl,de
        pop de
        ex de,hl
        inc l
        ld a,($a388)
        add a,c
        and 7
        cp (hl)
        jr nz,.ground_time
        ex de,hl
        ld de,8*339
        dec c
        jr z,.rotates
        ld de,8*344
.rotates:add hl,de
        ex de,hl
.ground_time:
        ld (ground_time+1),de
        ; The next native ground pass can draw directly at 28 MHz.
        ld hl,$ba21
        ld ($a3e3),hl
        ld a,$88
        ld ($a3e5),a
        ld hl,$73ed
        ld ($a0f9),hl
        ld a,$ba
        jp arm_game_over
        ret                     ; retain subsequent gameplay hook addresses

; The scroll is entirely in uncontended bank 2. All three native branch
; times are fixed. Spend its 3.5 MHz allowance at 28 MHz, including the
; raster DMA, and run every original rotate or stationary iteration.
paced_scroll:
        R_START
        push af
        push bc
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (native_speed),a
        nextreg 7,2
        push hl
        push de
        nextreg $55,14
        call bank_scroll
        nextreg $55,5
        nextreg $50,32
        nextreg $51,31
        call phase_retail
        ld a,(ready)
        or a
        call z,stage_mask
        xor a
        ld (ready),a
        push de
        nextreg $51,31
        call early_stripes
        nextreg $51,$ff
        pop de
        nextreg $50,$ff
        pop de
        pop hl
        pop bc
        pop af
        R_END 8
        call $a2b0
end_scroll_pass:
        R_START
        push af
        ld a,(initial_r)
        rlca
        sub 22
        rrca
        ld r,a
        ld a,(native_speed)
        jp records
restore_scroll:
        nextreg $53,11
        nextreg 7,a
        pop af
        jp $8ecf
restore_scroll_end:

repaint_fast:
        R_START
        nextreg 7,3
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        nextreg $51,31
        call project_draw
        nextreg $51,$ff
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        R_END 11
        jp repaint_end

ready: db 0
stage_mask:
        nextreg $55,43
        ld hl,mask_dma
        ld bc,(mask_dma_end-mask_dma)*256+$6b
        otir
        nextreg $55,5
        nextreg $51,33
        push ix
        push iy
standing_col:
        ld hl,$1062
        ld bc,16*256+28
        call clear_strip
        ld ix,standing_shape
        call collect_shape
        pop iy
        pop ix
        ld hl,$00c2
        ld bc,32*256+28
        call clear_strip
        ld hl,$0843
        ld bc,56*256+27
        call clear_strip
        ld a,1
        ld (ready),a
        ret
border_window:
        ld bc,$243b
.read:  ld bc,$243b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        ld d,a
        dec b
        ld a,$1f
        out (c),a
        inc b
        in e,(c)
        dec b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        and 1
        cp d
        jr nz,.read
        or a
        jr z,.low
        ld a,e
        cp 29
        ret c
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
        ld h,high k_sig         ; the colours this pattern was made with
        ld a,(hl)
        inc h
        ld (hl),a
        inc a
        jr nz,.describe
        ld a,l                  ; several colours: keep the list hash too
        call list_hash
        ld h,high k_c0
        ld (hl),c
        inc h
        ld (hl),b
        inc h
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
; Bind the cell's ink/paper once for all eight rows. expand_attr takes the
; attribute in A (a figure kind's colours) instead of the cell's own.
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
        pop hl
expand_attr:
        push hl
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
        nextreg $56,KINDS_PAGE
        ld a,(solid)
        cp 2
        ld a,(hl)               ; the figure kind's colour group
        jr nz,.kind
        ld a,(k_shimmer)
.kind:  ld (k_fig),a
        ld a,(k_zx81)           ; the player chose black and white
        or a
        jr z,.colour
        ld a,(k_fig)
        swapnib
        and 15
        add a,low k_gzx
        ld e,a
        ld d,high k_gzx
        ld a,(de)
        ld (k_fig),a
.colour:inc hl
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
        call push_candidate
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
        nextreg $56,0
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
        ld (strip_page),a
        ; The newest figure of this picture in the tile is the candidate.
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
        or a
        jr z,.compose
        ld e,a
        ld d,high e_group
        ld a,(de)
        ld (k_cand),a
        ld d,high e_page
        ld a,(de)
        ld (strip_page),a
        nextreg $55,a
        ld d,high e_high
        ld a,(de)
        ld b,a
        ld d,high e_low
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
        pop hl
        ; A matching cell belongs to the candidate. Black on black stays
        ; black through the per-cell path.
        and 63
        ld a,$d0                ; black on black: palette offset 13
        jr z,.black
        ld a,(k_cand)
.black: ld (iy+0),a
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
        jp z,.miss
        ld a,(iy+0)
        or a
        jp z,.miss
        cp $d0
        jp z,.black
        cp ZX81_GROUP           ; no coloured pieces: expand the cell
        jp z,.miss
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
.miss:  call kind_cell
        jp piece_next
.black: call expand_cell
        jp piece_next

; At entry to each publication, only patterns used by the preceding picture
; need protection. A retained tile names that same hardware pattern directly.
init_patterns:
        call free_patterns
        ld hl,attributes+3
        ld de,5
        ld b,64
.hide:  ld (hl),$40
        add hl,de
        djnz .hide
        ret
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
        jr .next
.used:  jr $+2
        jp $+3
.next:  inc l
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
        ; Figure colours: the same kind colour, or for several colours the
        ; same figures in the same order (the list hash).
        ld a,(tile)
        ld e,a
        ld d,high k_sig
        ld a,(de)
        inc d
        ex de,hl
        cp (hl)
        ex de,hl
        jr nz,.changed
        inc a
        jr nz,.colours
        ld a,(tile)
        call list_hash
        ld (k_h2tmp),a
        ld a,(tile)
        ld e,a
        ld d,high k_c0
        ld a,(de)
        cp c
        jr nz,.changed
        inc d
        ld a,(de)
        cp b
        jr nz,.changed
        inc d
        ld a,(k_h2tmp)
        ex de,hl
        cp (hl)
        ex de,hl
        jr nz,.changed
.colours:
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
last_slots: db 0
standing_shape: ds 3
scroll_pads: dw 6755,7391,9140
meter_start:
        push af
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_start
        jp meter_return
meter_stop:
        push af
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_stop
        jp meter_return
meter_open:
        push af
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_open
        jp meter_return
meter_prep:
        push af
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_prep
        jp meter_return
meter_settle:
        push af
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_settle
        jp meter_return
meter_0:
        push af
        ld a,0
        jr meter_charge
meter_10:
        push af
        ld a,10
        jr meter_charge
meter_20:
        push af
        ld a,20
        jr meter_charge
meter_charge:
        push bc
        push de
        push hl
        nextreg $54,31
        call aux_charge
meter_return:
        nextreg $54,4
        pop hl
        pop de
        pop bc
        pop af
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
        nextreg $43,$20         ; sprite palette offset 13: black on black
        nextreg $40,16*13+1
        nextreg $41,0
        nextreg $41,0
        nextreg $40,16*14+1     ; offset 14: bright white ink on black
        nextreg $41,$ff
        nextreg $41,0
        ; Latch the game's COLOUR option for this game (set at CHOOSE).
        ld a,($8ae0)
        nextreg $56,KINDS_PAGE
        ld (k_zx81),a
        nextreg $56,0
        ld hl,late_sites
        ld b,12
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
late_sites: ds 12*5
source_byte: db 0
figure_height: db 0
first_tile: db 0
strip_skip: db 0
tile_rows: db 0
group: db 0
attribute_dma:
        db $83,$c3,$7d
        dw attributes,320
        db $54,2,$68,2,$ad
        dw $0057
        db $82,$cf,$87
attribute_dma_end:
mask_dma:
        db $83,$c3,$7d
        dw 0,6144
        db $54,2,$50,2,$ad
        dw $a000
        db $82,$cf,$87
mask_dma_end:
beam_dma:
        db $83,$c3,$7d
        dw $253b,64
        db $6c,2,$50,2,$ad
        dw raster
        db $82,$cf,$87
beam_dma_end:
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
attributes EQU $1b00
nonempty: db 0
pattern EQU $1a00
        ALIGN 256
active: ds 256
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
        IFDEF HYSTERIA_128
        inc hl                  ; two extra master ticks at the 128K title
        ELSE
        nop
        ENDIF
        nextreg 7,0
        ret
; RGB332 encodes the ULA's two brightness levels exactly. Bright magenta
; uses the Next's non-keyed shade. Both black attributes use opaque index 1.
palette: db $00,$02,$a0,$a2,$14,$16,$b4,$b6
         db $03,$e0,$e7,$1c,$1f,$fc,$ff
; Ink and paper entries for the twelve atlas groups, one per figure colour.
; The builder writes them from the kinds table.
atlas_palette: ds 24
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

        ORG $2000
early_stripes:
        call init_patterns
        jr clear_low_only
clear_bands:
        ld hl,$00c2
        ld bc,32*256+28
        call clear_strip
        ld hl,$0843
        ld bc,56*256+27
        call clear_strip
clear_low_only:
        ld a,($a389)
        and 4
        rrca
        rrca
        add a,$22
        ld l,a
        ld h,$10
        ld bc,16*256+28
        call clear_strip
native_stripes:
        ld hl,$7bed           ; original LD SP,($AABA)
        ld ($a794),hl
        ld ($a2ab),hl
        ld ($a47e),hl
        ld a,$ba
        ld ($a796),a
        ld ($a2ad),a
        ld ($a480),a
        ret
restore_stripes:
        ld a,$c3
        ld ($a794),a
        ld ($a2ab),a
        ld ($a47e),a
        ld hl,sky
        ld ($a795),hl
        ld hl,middle
        ld ($a2ac),hl
        ld hl,low_band
        ld ($a47f),hl
        ret
scroll_deadline:
        ld a,($8ad0)
        ld hl,scroll_pads
        add a,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        ld bc,$193b
.coarse:in a,(c)
        cp 1
        jr nz,.coarse
        dec b
.fine:  in a,(c)
        cp 144
        jr c,.fine
        cp 216
        jr nc,.fine
        ld hl,0
        ld d,h
        DUP 16
        in e,(c)
        add hl,de
        jp $+3
        EDUP
        pop de
        add hl,de
        call delay_hl
        ld a,3
        out (c),a
        inc b
        out (c),a
        ret
        ASSERT $ < $2100
        ORG $8100
; All source data is in the upper 20K. MMU 4 is available after selection.
; The mask and screen-tile index are in slots 0 and 1.
claim_shape:
        ld hl,(destination)
        res 6,h
        ld a,(pairs)
        ld b,a
        ld de,(source)
        ld a,(width)
        ld c,a
        ld a,(solid)
        dec a
        jp z,raw3
        ld a,c
        cp 2
        jp z,mask2
        cp 3
        jp z,mask3
        jp mask6
mask2:
        ld iyh,high active
        jr .mark
.pair:
        ld a,h
        and 7
        cp 2
        jr nc,.paint
.mark:
        push hl
        set 5,h
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        pop hl
.paint:
        push hl
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc h
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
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
.next:  dec b
        jp nz,.pair
        ret
mask3:
        ld iyh,high active
        jr .mark
.pair:
        ld a,h
        and 7
        cp 2
        jr nc,.paint
.mark:
        push hl
        set 5,h
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        pop hl
.paint:
        push hl
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc h
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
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
.next:  dec b
        jp nz,.pair
        ret
mask6:
        ld iyh,high active
        jr .mark
.pair:
        ld a,h
        and 7
        cp 2
        jr nc,.paint
.mark:
        push hl
        set 5,h
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        pop hl
.paint:
        push hl
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        inc h
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
        dec l
        ld a,(de)
        inc de
        cpl
        ld c,a
        ld a,(de)
        inc de
        or c
        or (hl)
        ld (hl),a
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
.next:  dec b
        jp nz,.pair
        ret
raw3:
        ld iyh,high active
        jr .mark
.pair:
        ld a,h
        and 7
        cp 2
        jr nc,.paint
.mark:
        push hl
        set 5,h
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        inc l
        ld a,(hl)
        ld iyl,a
        ld (iy+0),2
        pop hl
.paint:
        push hl
        ld (hl),255
        inc l
        ld (hl),255
        inc l
        ld (hl),255
        inc h
        ld (hl),255
        dec l
        ld (hl),255
        dec l
        ld (hl),255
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
.next:  dec b
        jp nz,.pair
        ret

; The counter divides the 28 MHz clock by 16, then by 256 twice.
clock_reset:
        ld bc,$1b3b
        ld a,$57
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,7
        out (c),a
        xor a
        out (c),a
        ret
clock_stop:
        ld a,3
        ld bc,$1a3b
        out (c),a
        inc b
        out (c),a
        ret
; Return A:HL = master ticks modulo 2^20 at the first low-counter sample.
; Sixteen samples 33 ticks apart visit all prescaler residues. Wraps only
; add multiples of 256 to the sum, leaving its low four bits unchanged.
clock_read:
        ld bc,$1b3b
        in a,(c)
        push af
        dec b
        ld hl,0
        ld d,h
clock_sample:
        in e,(c)
        add hl,de
        ld a,e
        inc hl
        DUP 15
        in e,(c)
        add hl,de
        jp $+3
        EDUP
        ld e,a
        ld a,l
        neg
        inc a
        and 15
        ld d,a
        ld a,e
        neg
        ld e,a
        swapnib
        and $f0
        or d
        ld l,a
        ld a,e
        swapnib
        and 15
        ld h,a
        inc b
        in c,(c)
        ld a,e
        rlca
        sbc a,a
        ld d,a
        pop af
        xor c
        and d
        xor c
        neg
        ld d,a
        swapnib
        and $f0
        or h
        ld h,a
        ld a,d
        swapnib
        and 15
clock_result:
        ret
aux_start:
        call clock_reset
        ld hl,(paper_holds)
        ld (native_total),hl
        ld hl,0
        ld (native_total+2),hl
        call clock_read
        ld de,4
        add hl,de
        ld (resume_tick),hl
        ret
aux_open:
        call clock_read
        ld (resume_tick),hl
        ret
aux_charge:
        push af
        call clock_read
        ld de,(resume_tick)
        or a
        sbc hl,de
        pop af
        ld e,a
        ld d,0
        add hl,de
        ; Subtract the 943 + 279 ticks in the hook exit and entry paths.
        ld de,-1222
        add hl,de
        ld de,(native_total)
        add hl,de
        ld (native_total),hl
        ret nc
        ld hl,native_total+2
        inc (hl)
        ret
aux_stop:
        call clock_read
        ld (elapsed),hl
        ld (elapsed+2),a
        ld de,(resume_tick)
        or a
        sbc hl,de
        ; The final native segment ends at the speed-restoration hook.
        ld de,-1199
        add hl,de
        ld de,(native_total)
        add hl,de
        ld (native_total),hl
        ld a,(native_total+2)
        adc a,0
        ld (native_total+2),a
        call decor_stalls
        ld hl,(native_total)
        ld a,(native_total+2)
        ; A:HL is the original contended duration in 3.5 MHz T states.
        DUP 3
        add hl,hl
        rla
        EDUP
        ld de,(elapsed)
        or a
        sbc hl,de
        ld e,a
        ld a,(elapsed+2)
        ld d,a
        ld a,e
        sbc a,d
        ld de,0
        add hl,de
        adc a,0
        ld (credit),hl
        ld (credit+2),a
        jp clock_stop
aux_prep:
        jp remember_finish
; Spend the unused native duration after preparation, before the real wait.
aux_settle:
        call wait_finish
        ld a,3
        ld bc,$183b
        out (c),a
        inc b
        out (c),a
        ret
resume_tick: dw 0
native_total: ds 4
elapsed: ds 3
credit: ds 3
target: ds 3


stage_message EQU $2000+($-$8000)
        ; Every level end shows the game's own screen until the next level's
        ; first picture is published: the native ULA and no sprites.
        nextreg $69,0
        call hide_all
        ; The final victory script has its own print layout.
        ld a,($8ade)
        inc a
        cp 3
        jr nz,.short_message
        ; The last level returns to the original victory text and menu.
        ; The game clears the bitmap before it starts a fresh playthrough.
        ld hl,$ab86
        ld ($ab67),hl
        jr .unhook
.short_message:
        ld a,($8e83)
        ld e,a
        ld a,($8e84)
        add a,a
        add a,a
        add a,a
        ld d,a
        pixelad
        ; PIXELAD takes the pixel X in E, while this text cursor is in cells.
        ld a,($8e83)
        ld e,a
        ld a,l
        and $e0
        or e
        ld l,a
        res 6,h
        push hl
        ld hl,$8e89
        ld c,0
.length:ld a,(hl)
        cp 32
        jr c,.area
        inc c
        inc hl
        jr .length
.area:  pop hl
        ld a,($8e86)
        add a,a
        add a,a
        add a,a
        ld b,a
.row:   push hl
        push bc
        ld b,c
.byte:  ld (hl),0
        inc l
        djnz .byte
        pop bc
        pop hl
        pixeldn
        djnz .row
.unhook:
        call native_stripes
        ld a,$cd
        ld ($ab7b),a
        ld hl,$ad3f
        ld ($ab7c),hl
        ld hl,$73ed
        ld ($a0f9),hl
        ld a,$ba
        ld ($a0fb),a
        ld hl,$ba21
        ld ($a3e3),hl
        ld a,$88
        ld ($a3e5),a
        ld hl,records
        ld (opening_xy+1),hl
        ld de,records+1
        ld bc,15
        ld (hl),0
        ldir
        ld hl,opening_xy
        ld ($a0d2),hl
        ld hl,level_capture
        ld (start_records+1),hl
        ret
level_capture_aux EQU $2000+($-$8000)
        ; The first native ground pass has already painted this band.
        ld hl,$1062
        ld a,($a388)
        cp 4
        jr c,.left
        inc l
.left:  ld bc,16*256+28
        call clear_strip
        ld hl,print8
        ld ($ab67),hl
        ld hl,print1
        ld ($ab7c),hl
        ; Keep the allocator prepared by the preceding scroll.
        ld hl,resume_opening
        ld (opening_init+1),hl
        ld a,$c3
        ld (opening_init),a
        ret

        INCLUDE "hysteria_pace.asm"

unhook_game EQU $2000+($-$8000)
        ; The final picture is staged. Restore native title and print
        ; routines before entering the wait. Keep this picture visible
        ; until its ground pass has completed.
        ld hl,native_late
        ld b,12
.restore:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push bc
        ld bc,3
        ldir
        pop bc
        djnz .restore
        ld hl,records
        ld (opening_xy+1),hl
        ld de,records+1
        ld bc,15
        ld (hl),0
        ldir
        ld hl,restart_records
        ld (start_records+1),hl
        ld hl,init_patterns
        ld (opening_init+1),hl
        ld a,$cd
        ld (opening_init),a
        ld hl,game_over_wait
        ld (terminal_wait+1),hl
        ret

native_late EQU $2000+($-$8000)
        ds 12*5

; The native opening has collected its figure descriptors in records.
; Retire every tile of the old picture before replaying those descriptors.
restart_clean EQU $2000+($-$8000)
        ld hl,activate_tracking
        ld (select_figure+1),hl
        call hide_all
        nextreg $15,1
        xor a
        ld (ready),a
        ld (last_slots),a
        ld hl,0
        ld de,1
        ld bc,6143
        ld (hl),a
        ldir
        ld hl,active
        ld de,active+1
        ld bc,255
        ld (hl),a
        ldir
        ld hl,cached_groups
        ld de,cached_groups+1
        ld bc,256+128-1
        ld (hl),a
        ldir
        nextreg $56,KINDS_PAGE
        call kinds_clear
        nextreg $56,0
        ret

claim_end:

; Figure kinds, in MMU page 45 at $C000 (KINDS_PAGE). Each draw adds its
; strip window and colour group to every tile it touches. At publication a
; cell the newest figure explains exactly uses that figure's colour; any
; other owned bit takes the newest listed figure that covers it.
        ORG $d400
; C = tile, DE = strip window, (IX+2) = strip page. Keeps BC, DE and IX.
; A full pool keeps the older entries (255 a picture).
push_candidate:
        ld hl,k_top
        ld a,(hl)
        inc a
        ret z
        ld (hl),a
        ld l,a
        ld h,high e_low
        ld (hl),e
        inc h
        ld (hl),d
        inc h
        ld a,(ix+2)
        ld (hl),a
        inc h
        ld a,(k_fig)
        ld (hl),a
        push de
        ld e,l
        ld l,c
        ld h,high k_head
        ld d,(hl)
        ld (hl),e
        ld l,e
        ld h,high e_next
        ld (hl),d
        ld a,d
        or a
        jr nz,.listed
        ld hl,k_ntouch          ; the tile's first entry: remember to clear it
        ld l,(hl)
        ld h,high k_touched
        ld (hl),c
        ld hl,k_ntouch
        inc (hl)
.listed:ld l,c
        ld h,high k_sig
        ld a,(k_fig)
        ld e,a
        ld a,(hl)
        or a
        jr z,.set
        cp e
        jr z,.same
        ld e,$ff
.set:   ld (hl),e
.same:  pop de
        ret

; A = tile -> C, B, A = a hash of its figure list (windows, pages, groups).
list_hash:
        push hl
        push de
        ld l,a
        ld h,high k_head
        ld a,(hl)
        ld bc,0
        ld d,b
.entry: or a
        jr z,.done
        ld l,a
        sla c
        rl b
        jr nc,.rot
        inc c
.rot:   ld h,high e_low
        ld a,(hl)
        xor c
        ld c,a
        ld h,high e_page
        ld a,(hl)
        add a,c
        ld c,a
        ld h,high e_high
        ld a,(hl)
        xor b
        ld b,a
        ld h,high e_group
        ld a,(hl)
        add a,b
        ld b,a
        ld a,d
        rlca
        ld h,high e_low
        add a,(hl)
        ld h,high e_high
        add a,(hl)
        ld d,a
        ld h,high e_next
        ld a,(hl)
        jr .entry
.done:  ld a,d
        pop de
        pop hl
        ret

; After publication: clear the lists of the tiles this picture touched.
kinds_reset:
        ld a,(k_ntouch)
        or a
        jr z,.done
        ld b,a
        ld de,k_touched
.tile:  ld a,(de)
        inc e
        ld l,a
        ld h,high k_head
        ld (hl),0
        inc h
        ld (hl),0
        djnz .tile
        xor a
        ld (k_ntouch),a
.done:  ld (k_top),a
        ret
; Every list, on a restart.
kinds_clear:
        ld hl,k_head
        ld de,k_head+1
        ld bc,511
        ld (hl),0
        ldir
        xor a
        ld (k_ntouch),a
        ld (k_top),a
        ret

; A cell the newest figure does not explain. HL = mask address of its first
; row, IX = its place in the pattern. Keeps HL, IX and IY.
kind_cell:
        push hl
        ld a,h
        and $18
        rrca
        rrca
        rrca
        add a,$58
        ld h,a
        ld a,(hl)
        pop hl
        ld c,a
        and 63
        ld a,c
        jp z,expand_attr        ; black on black stays black
        ld a,(tile)
        ld e,a
        ld d,high k_sig
        ld a,(de)
        or a
        ld a,c
        jp z,expand_attr        ; no figure listed: the cell's own colours
        ld a,(de)
        inc a
        jr z,overlay            ; several kind colours meet in this tile
        dec a
        call group_attr
        jp expand_attr

; A = group << 4 -> A = the ULA attribute with that group's colours.
group_attr:
        swapnib
        and 15
        push hl
        ld hl,k_gattr
        add hl,a
        ld a,(hl)
        pop hl
        ret

overlay:
        push hl
        ld de,k_rem
        ld c,0
        DUP 8
        ld a,(hl)
        ld (de),a
        or c
        ld c,a
        inc e
        inc h
        EDUP
        pop hl
        ld a,c
        or a
        jp z,expand_cell        ; nothing owned: a transparent cell
        ; The cell in the strip window: +2 for the right column, +32 lower.
        ld a,l
        and 1
        add a,a
        bit 5,l
        jr z,.upper
        add a,32
.upper: ld (k_offset),a
        ; List the figures with pixels in this cell, newest first.
        ld b,0
        ld a,(tile)
        ld e,a
        ld d,high k_head
        ld a,(de)
.scan:  or a
        jr z,.listed
        ld (k_entry),a
        push bc
        call cover_here
        pop bc
        jr z,.skip
        ld a,b
        cp 16
        jr nc,.listed
        add a,low k_list
        ld e,a
        ld d,high k_list
        ld a,(k_entry)
        ld (de),a
        inc b
.skip:  ld a,(k_entry)
        ld e,a
        ld d,high e_next
        ld a,(de)
        jr .scan
.listed:ld a,b
        or a
        jp z,expand_cell        ; no listed figure: the cell's own colours
        xor a
        ld (k_nslots),a
        dec b
        jr nz,.two
        ld a,(k_list)           ; one figure owns every owned bit here
        jp .whole
.two:   dec b
        jr nz,.three
        call pair_cell          ; two figures: done unless a bolt is one
        ret z
        ld b,1
        jr .several
.three: inc b
        ; Several figures: each takes the owned bits it covers; the oldest
        ; takes the rest. Bits of one colour collect in one slot.
.several:
        ld de,k_list
.take:  push bc
        push de
        ld a,(de)
        ld (k_entry),a
        call cover_here
        call take_rows
        call nz,slot_merge
        pop de
        pop bc
        inc de
        djnz .take
        ld a,(de)
        ld (k_entry),a
        push hl
        ld hl,k_rem
        ld de,k_sel
        ld bc,8
        ldir
        pop hl
        call rem_any
        call nz,slot_merge
        ld a,(k_nslots)
        dec a
        jr nz,.paint
        ld a,(k_slots)          ; still a single colour
        jp group_expand
.paint: call slots_plain
        jp nz,.painted
        ; Every colour has black ink: paint all owned bits in the colour that
        ; owns most rows, then switch the other colours' paper bits by XOR.
        call pick_base
        ld a,(de)
        call group_attr
        call expand_attr
        push iy
        ld de,k_slots
        ld a,(k_nslots)
        ld b,a
        ld c,0
.recolour:
        push bc
        push de
        ld a,(k_base)
        cp c
        call nz,recolour_slot
        pop de
        ld a,e
        add a,9
        ld e,a
        pop bc
        inc c
        djnz .recolour
        pop iy
        ret
.painted:
        ld de,k_slots
        call slot_rows
        push de
        call paint_store
        pop de
        ld a,(k_nslots)
        dec a
        ld b,a
.more:  push bc
        call slot_rows
        push de
        call paint_rows
        pop de
        pop bc
        djnz .more
        ret
.whole: ld e,a
        ld d,high e_group
        ld a,(de)
group_expand:
        call group_attr
        jp expand_attr

; Two figures in the cell (k_list: the newer, then the older). Paint every
; owned bit in the colour that owns more rows, then XOR the other colour's
; paper bits. NZ (nothing written) if either colour has coloured ink.
pair_cell:
        ld a,(k_list)
        ld e,a
        ld d,high e_group
        ld a,(de)
        ld (k_bgroup),a         ; the newer figure's group
        ld c,a
        ld a,(k_list+1)
        ld e,a
        ld a,(de)
        ld b,a                  ; the older figure's group
        cp c
        jr nz,.colours
        call group_attr         ; one colour after all
        call expand_attr
        xor a
        ret
.colours:
        push bc
        ld a,b
        call ink_black
        pop bc
        ret nz
        ld a,c
        push bc
        call ink_black
        pop bc
        ret nz
        push bc
        ld a,(k_list)
        call cover_here         ; k_ptr: the newer figure's cover rows
        pop bc
        ; k_sel = owned bits the newer figure covers, k_rem = the older's.
        push bc
        push hl
        ld bc,(k_ptr)
        ld de,k_rem
        xor a
        ld (k_nnew),a           ; rows owned by the newer figure
        ld (k_nold),a           ; rows owned by the older figure
        DUP 8, row
        ld a,(bc)
        and (hl)
        ld (k_sel+row),a
        jr z,1F
        ld a,(k_nnew)
        inc a
        ld (k_nnew),a
1:      ld a,(bc)
        cpl
        and (hl)
        ld (de),a
        jr z,2F
        ld a,(k_nold)
        inc a
        ld (k_nold),a
2:      inc e
        inc h
        IF row < 7
        add bc,4
        ENDIF
        EDUP
        pop hl
        pop bc
        ; Paint in the colour with more rows; recolour the other's rows.
        ld a,(k_nold)
        ld d,a
        ld a,(k_nnew)
        cp d
        jr c,.older
        ld a,c                  ; base: the newer figure, recolour k_rem
        ld (k_bgroup),a
        push bc
        call group_attr
        call expand_attr
        pop bc
        ld a,b
        ld de,k_rem
        jr .recolour
.older: ld a,b                  ; base: the older figure, recolour k_sel
        ld (k_bgroup),a
        push bc
        call group_attr
        call expand_attr
        pop bc
        ld a,c
        ld de,k_sel
.recolour:
        push iy
        call recolour_rows
        pop iy
        xor a
        ret

; A = group << 4. Z if its ink is black.
ink_black:
        swapnib
        and 15
        add a,low k_gink
        ld e,a
        ld d,high k_gink
        ld a,(de)
        cp 1
        ret

; Z if every slot's colour has black ink (all but a bolt).
slots_plain:
        push hl
        ld hl,k_slots
        ld a,(k_nslots)
        ld b,a
.slot:  ld a,(hl)
        swapnib
        and 15
        add a,low k_gink
        ld e,a
        ld d,high k_gink
        ld a,(de)
        cp 1
        jr nz,.done
        ld a,l
        add a,9
        ld l,a
        djnz .slot
        xor a
.done:  pop hl
        ret

; DE = the slot with the most owned rows; k_base = its index, k_bgroup its group.
pick_base:
        push hl
        ld hl,k_slots
        ld a,(k_nslots)
        ld b,a
        ld c,0
        ld de,0
.slot:  push hl
        push bc
        inc hl
        ld b,8
        ld c,0
.row:   ld a,(hl)
        or a
        jr z,.zero
        inc c
.zero:  inc hl
        djnz .row
        ld a,c
        pop bc
        pop hl
        cp d
        jr c,.less
        jr z,.less
        ld d,a
        ld e,c
.less:  ld a,l
        add a,9
        ld l,a
        inc c
        djnz .slot
        ld a,e
        ld (k_base),a
        ld l,a
        add a,a
        add a,a
        add a,a
        add a,l
        add a,low k_slots
        ld e,a
        ld d,high k_slots
        ld a,(de)
        ld (k_bgroup),a
        pop hl
        ret

; DE = a slot whose colour differs from the base: XOR its owned paper bits
; from the base paper colour to its own. Uses IY.
recolour_slot:
        ld a,(de)
        inc de
; A = the group, DE = its eight rows.
recolour_rows:
        push de
        pop iy
        swapnib
        and 15
        add a,low k_gpaper
        ld e,a
        ld d,high k_gpaper
        ld a,(de)
        ld b,a
        ld a,(k_bgroup)
        swapnib
        and 15
        add a,low k_gpaper
        ld e,a
        ld a,(de)
        xor b
        ld (k_tp+1),a
        ld b,a
        swapnib
        ld (k_tp+2),a
        or b
        ld (k_tp+3),a
        xor a
        ld (k_tp),a
        push hl
        ld d,high k_tp
        DUP 8, row
        ld a,(iy+row)
        or a
        jr z,1F
        ld c,a
        set 6,h
        ld a,(hl)
        res 6,h
        cpl
        and c
        jr z,1F
        ld c,a
        DUP 4, nib
        ld a,c
        rlca
        rlca
        ld c,a
        and 3
        or low k_tp
        ld e,a
        ld a,(de)
        xor (ix+row*8+nib)
        ld (ix+row*8+nib),a
        EDUP
1:      inc h
        EDUP
        pop hl
        ret

; DE = a slot: copy its rows to k_sel, A = its attribute, DE = the next slot.
slot_rows:
        ld a,(de)
        inc de
        push hl
        ex de,hl
        ld de,k_sel
        ld bc,8
        ldir
        ex de,hl
        pop hl
        call group_attr
        ret

; Entry A: map its strip page and point k_ptr at the cell's rows. NZ if the
; figure has any pixel in this cell (its coloured piece is not empty).
cover_here:
        ld e,a
        ld d,high e_page
        ld a,(de)
        nextreg $55,a
        ld d,high e_low
        ld a,(de)
        ld c,a
        ld d,high e_high
        ld a,(de)
        ld b,a
        ld a,(k_offset)
        add bc,a
        ld (k_ptr),bc
        set 3,b                 ; coloured piece directory at offset $800
        ld a,(bc)
        inc bc
        ld e,a
        ld a,(bc)
        or e
        ret

; OR k_sel into the slot of entry k_entry's colour group (eight at most).
slot_merge:
        push hl
        ld a,(k_entry)
        ld e,a
        ld d,high e_group
        ld a,(de)
        ld c,a
        ld hl,k_slots
        ld a,(k_nslots)
        or a
        jr z,.new
        ld b,a
.find:  ld a,(hl)
        cp c
        jr z,.found
        ld de,9
        add hl,de
        djnz .find
.new:   ld a,(k_nslots)
        cp 8
        jr nc,.found0           ; never reached: eight colours in one cell
        inc a
        ld (k_nslots),a
        ld (hl),c
        inc hl
        ex de,hl
        ld hl,k_sel
        ld bc,8
        ldir
        pop hl
        ret
.found0:ld hl,k_slots
.found: inc hl
        ld de,k_sel
        ld b,8
.or:    ld a,(de)
        or (hl)
        ld (hl),a
        inc de
        inc hl
        djnz .or
        pop hl
        ret

; A = OR of the eight k_rem rows.
rem_any:
        push hl
        ld hl,k_rem
        xor a
        DUP 8
        or (hl)
        inc l
        EDUP
        pop hl
        or a
        ret

; After cover_here: for each row k_sel = k_rem AND cover and k_rem = k_rem
; AND NOT cover. NZ if the figure owns any bit here.
take_rows:
        ld bc,(k_ptr)
        push hl
        ld hl,k_rem
        ld e,0
        DUP 8, row
        ld a,(bc)
        ld d,a
        and (hl)
        ld (k_sel+row),a
        or e
        ld e,a
        ld a,d
        cpl
        and (hl)
        ld (hl),a
        inc l
        IF row < 7
        add bc,4
        ENDIF
        EDUP
        pop hl
        ld a,e
        or a
        ret

; OR the k_sel bits of each row into the pattern in attribute A's colours.
; paint_store clears the cell first. Both are only used where a bolt shares
; a cell with another colour.
paint_store:
        push af
        xor a
        DUP 8, row
        ld (ix+row*8),a
        ld (ix+row*8+1),a
        ld (ix+row*8+2),a
        ld (ix+row*8+3),a
        EDUP
        inc a
        ld (nonempty),a
        pop af
paint_rows:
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
        push hl
        push ix
        xor a
        ld (k_row),a
.row:   ld a,(k_row)
        add a,low k_sel
        ld e,a
        push de
        ld d,high k_sel
        ld a,(de)
        pop de
        or a
        jr z,.next
        ld b,a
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
        or (ix+0)
        ld (ix+0),a
        inc d
        ld a,(de)
        or (ix+1)
        ld (ix+1),a
        ld a,b
        swapnib
        and $f0
        ld b,a
        ld a,c
        and 15
        or b
        ld e,a
        ld a,(de)
        or (ix+3)
        ld (ix+3),a
        dec d
        ld a,(de)
        or (ix+2)
        ld (ix+2),a
.next:  inc h
        ld bc,8
        add ix,bc
        ld a,(k_row)
        inc a
        ld (k_row),a
        cp 8
        jr c,.row
        pop ix
        pop hl
        ret
kinds_end:
        ASSERT kinds_end <= $e000

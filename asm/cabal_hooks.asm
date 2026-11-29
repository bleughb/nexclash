        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

; Keep the stock masked draw, including its reads of the ULA and its SP scratch.
; The fifteen poses are resident in the hardware pattern store from startup.
        ORG $386e
rom:
player:
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld a,($ff09)
        sub 5
        jr nc,.pose
        ld a,($ff09)
.pose:  add a,a
        ld b,a
        add a,a
        add a,b                 ; six 16x16 patterns per 32x40 pose
        ld c,a
        nextreg $50,28
        ld (first_pat),a
        xor a
        ld (cached_tiles),a
        ld (screen_top),de
        ld a,e
        and 31
        ld (player_col),a
        ld a,1
        ld (active),a
        nextreg $50,$ff
        ld hl,($ff05)            ; x in L, y in H as latched by the native draw
        ld a,l
        and $f8
        ld l,a
        ld b,0                   ; first hardware sprite
        call draw_six
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld ($8f22),sp
        jp $8edc

; Input: top left in native coordinates, first pattern C, first sprite B.
; The palette uses the scene's normal white and black. This slice exercises
; atlas geometry and depth before assigning the remaining producer colours.
draw_six:
        ld d,3
.row:   call tile
        ld a,l
        add a,16
        ld l,a
        call tile
        ld a,l
        sub 16
        ld l,a
        ld a,h
        add a,16
        ld h,a
        dec d
        jr nz,.row
        ret

tile:   ld a,b
        nextreg $34,a
        ld a,l
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,h
        add a,32
        nextreg $36,a
        ld a,c
        srl a
        or $c0
        nextreg $38,a
        ld a,c
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        inc b
        inc c
        ret

erase_player:
        ; Executed before the stock restoration and the damage blink branch.
        push af
        push bc
        nextreg $50,28
        xor a
        ld (active),a
        nextreg $50,$ff
        ld bc,$0600
.hide:  ld a,c
        nextreg $34,a
        nextreg $38,0
        inc c
        djnz .hide
        pop bc
        pop af
        ld de,($ff05)
        jp $8e9a
; Private page in slot 0 only while the native draw has interrupts disabled.
active     EQU 0
first_pat  EQU 1
screen_top EQU 2
player_col EQU 4
rect_col   EQU 5
rect_y     EQU 6
width      EQU 7
height     EQU 8
tile_index EQU 9
changed    EQU 10
rows_left  EQU 11
saved_return EQU 12
cached_tiles EQU 14
col_skip   EQU 15
cols       EQU 16
row_skip   EQU 17
tile_ptr   EQU 18
cache_bit  EQU 20
tile_buf   EQU $1a00
pose_rows  EQU $0300
lut_first  EQU $1d00
lut_last   EQU $1e00

; Called at the native SP-save, before SP is repurposed as a graphics pointer.
; Quick rejection uses the topmost band that can reach the player (up to 32 rows).
        MACRO XOR_ENTRY label, columns, back
label:  push af
        ld a,d
        cp $48                   ; y < 64 cannot reach the player's band
        jr c,.fast
        push bc
        ld a,($ff05)
        rrca
        rrca
        rrca
        and 31
        ld c,a
        ld a,e
        and 31
        sub c
        add a,columns-1
        cp 4+columns-1
        jr nc,.miss
        ld a,d
        and $18
        rlca
        rlca
        rlca
        ld c,a
        ld a,e
        and $e0
        rrca
        rrca
        or c
        ld c,a
        ld a,d
        and 7
        or c
        ld c,a                   ; rectangle top in pixels
        ld a,($ff06)
        sub c
        jr z,.hit_y
        jr c,.below
        dec a
        srl a
        cp b
        jr nc,.miss
        jr .hit_y
.below: neg
        cp 40
        jr nc,.miss
.hit_y: nextreg $50,28
        ld a,(active)
        or a
        jr z,.unmap
        ld a,e
        and 31
        ld (rect_col),a
        ld a,b
        add a,a
        ld (height),a
        ld a,c
        ld (rect_y),a
        ld a,columns
        ld (width),a
        ; The original RET resumes the wrapper on a crossing only. Rebuild
        ; the original word and SP before returning to the game's caller.
        push hl
        ld hl,6
        add hl,sp
        ld a,(hl)
        ld (saved_return),a
        ld (hl),low xor_out
        inc hl
        ld a,(hl)
        ld (saved_return+1),a
        ld (hl),high xor_out
        pop hl
.unmap: nextreg $50,$ff
.miss:  pop bc
.fast:  pop af
        ld ($8f22),sp
        jp back
        ENDM
        XOR_ENTRY shot_in,2,$87ae
        XOR_ENTRY blast_in,4,$a739

xor_out:
        push hl
        nextreg $50,28
        ld hl,(saved_return)
        ex (sp),hl
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        xor a
        ld (tile_index),a
.tile:  call check_tile
        ld a,(tile_index)
        inc a
        ld (tile_index),a
        cp 6
        jr nz,.tile
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        nextreg $50,$ff
        ret

; Restrict regeneration to a real XOR crossing and keep all other tiles in
; the immutable atlas. A second XOR exposes the original texels again.
check_tile:
        ld a,(tile_index)
        and 1
        add a,a
        ld b,a
        ld a,(player_col)
        add a,b
        ld b,a
        ld a,(width)
        ld c,a
        ld a,(rect_col)
        sub b
        ld b,2
        call clip_span
        ret nc
        ld a,d
        ld (col_skip),a
        ld a,e
        ld (cols),a
        ld a,(tile_index)
        and 6
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,($ff06)
        add a,b
        ld b,a
        ld a,(height)
        ld c,a
        ld a,(rect_y)
        sub b
        ld b,16
        call clip_span
        ret nc
        ld a,d
        ld (row_skip),a
        ld a,e
        ld (rows_left),a

        ; Make a private copy only on the first crossing of this tile in the
        ; current pose. Opening another hole must preserve all earlier holes.
        ld a,(tile_index)
        ld e,a
        ld d,0
        ld hl,bits
        add hl,de
        ld a,(hl)
        ld (cache_bit),a
        ld a,(cached_tiles)
        and (hl)
        push af
        ld d,128
        mul d,e
        ld hl,tile_buf
        add hl,de
        ld (tile_ptr),hl
        ex de,hl
        pop af
        jr nz,.have_copy
        ld a,(tile_index)
        ld b,a
        ld a,(first_pat)
        add a,b
        cp 64
        ld b,26
        jr c,.page
        inc b
.page:  and 63
        ld h,a
        ld l,0
        srl h
        rr l
        set 6,h
        ld a,b
        nextreg $52,a
        ld bc,128
        ldir
        nextreg $52,10
.have_copy:
        push ix
        ld hl,(screen_top)
        ld a,(tile_index)
        ld b,a
        and 1
        add a,a
        ld d,a
        ld a,(col_skip)
        add a,d
        add a,l
        ld l,a
        ld a,b
        and 6
        rrca
        rrca
        rrca                    ; two 8-line bands per 16-line tile
        add a,l
        ld l,a
        ld a,(row_skip)
        or a
        jr z,.screen_ready
        ld b,a
.step:  call $99b7
        djnz .step
.screen_ready:
        push hl
        ld a,(first_pat)
        ld l,a
        ld h,0
        DUP 6
        add hl,hl
        EDUP
        ld de,pose_rows
        add hl,de
        push hl
        ld a,(tile_index)
        add a,a
        ld e,a
        ld d,0
        ld hl,tile_offsets
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        add hl,de
        ld a,(row_skip)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(col_skip)
        add a,a
        add a,c
        ld e,a
        ld d,0
        add hl,de
        push hl
        pop ix
        ld hl,(tile_ptr)
        ld a,(col_skip)
        add a,a
        add a,a
        add a,c
        ld e,a
        add hl,de
        ex de,hl
        pop hl
        xor a
        ld (changed),a
.row:   ld b,(ix+1)
        ld c,(ix+0)
        call expand_byte
        ld a,(cols)
        cp 2
        jr nz,.one
        inc l
        ld b,(ix+3)
        ld c,(ix+2)
        call expand_byte
        dec l
        jr .next
.one:   inc de
        inc de
        inc de
        inc de
.next:  ld bc,8
        add ix,bc
        call $99b7
        ld a,(rows_left)
        dec a
        ld (rows_left),a
        jr nz,.row
        pop ix
        ld a,(cache_bit)
        ld b,a
        ld a,(cached_tiles)
        and b
        jr nz,.publish
        ld a,(changed)
        or a
        ret z
        ld a,(cached_tiles)
        or b
        ld (cached_tiles),a
.publish:
        ld a,(tile_index)
        nextreg $34,a
        add a,120
        push af
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(tile_ptr)
        ld bc,$805b
        otir
        pop af
        ld b,a
        srl a
        or $c0
        nextreg $38,a
        ld a,b
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ret

; A = signed start relative to tile, C = rectangle length, B = tile length.
; Return carry with D = first covered coordinate and E = covered length.
clip_span:
        or a
        jp p,.inside
        add a,c
        ret nc
        or a
        ret z
        ld c,a
        xor a
.inside:cp b
        ret nc
        ld d,a
        ld a,b
        sub d
        cp c
        jr c,.length
        ld a,c
.length:ld e,a
        scf
        ret

expand_byte:
        ld a,(hl)
        xor b
        and c
        jr z,.same
        ld (changed),a
.same:  xor c                   ; covered bits with native parity
        ld c,a
        push hl
        and $f0
        ld l,a
        ld a,b
        swapnib
        and $0f
        or l
        call expand_four
        ld a,c
        swapnib
        and $f0
        ld l,a
        ld a,b
        and $0f
        or l
        call expand_four
        pop hl
        ret
expand_four:
        ld l,a
        ld h,high lut_first
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        ret
bits: db 1,2,4,8,16,32
tile_offsets: dw 0,4,128,132,256,260
rom_end:

        ORG $d000
setup:
        nextreg $15,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $4b,0
        nextreg $43,$20
        nextreg $40,1
        nextreg $44,$b6          ; normal Spectrum white, RGB333 = (5,5,5)
        nextreg $44,1
        nextreg $44,0            ; opaque black
        nextreg $44,0
        ld bc,$303b
        xor a
        out (c),a
        nextreg $50,26
        call upload_page
        nextreg $50,27
        call upload_page
        nextreg $50,$ff
        nextreg $15,1
        ret
upload_page:
        ld hl,0
        ld d,32
        ld c,$5b
.loop:  ld b,0
        otir
        dec d
        jr nz,.loop
        ret
setup_end:
        SAVEBIN "cabal_rom.bin",rom,rom_end-rom
        SAVEBIN "cabal_setup.bin",setup,setup_end-setup

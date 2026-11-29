        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

; Keep the stock masked draw, including its reads of the ULA and its SP scratch.
; The fifteen poses are resident in the hardware pattern store from startup.
        ORG $386e
rom:
player:
        ; The player writes the ULA directly, below the central strip copy.
        ; Keep its destination until the last native row and SP restore.
        push de
        call .native
        ex (sp),hl              ; HL = original screen address, stack = result HL
        push af
        push bc
        push de
        ex de,hl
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
        nextreg $15,1
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        pop af
        pop hl
        ld ($8f22),sp           ; restore the stock scratch word as well
        ret
.native:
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

; Both the full screen clear and its animated wipe lead out of play.
; Disable every sprite at entry. Clear the hardware slots before allowing
; a later player draw to enable the layer in a new game.
clear_screen:
        call hide_all
        ld hl,$5800
        jp $9c9e
wipe_screen:
        call hide_all
        ld hl,$5800
        jp $9cbe
hide_all:
        nextreg $15,0
        push af
        push bc
        HLIB_SPEED_IN_SP
        ld b,128
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        djnz .hide
        nextreg $50,28
        xor a
        ld (active),a
        nextreg $50,30
        call strip_reset
        nextreg $50,$ff
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ret

; Strip figures (the approved boss silhouettes): bodies in page 30 at slot 0.
; Every body returns through ret30, which maps the ROM back first.
ret30:  nextreg $50,$ff
        ret
raw_in: nextreg $50,30
        jp raw_body
present_in:
        nextreg $50,30
        jp present_body
restore_in:
        nextreg $50,30
        jp restore_body
rebuild_in:                     ; $82E9: the whole screen is rebuilt from the buffer
        call hide_all
        ld hl,$f600
        jp $82ec
cursor_in:
        nextreg $50,30
        jp cursor_body
uncursor_in:
        nextreg $50,30
        jp uncursor_body
rect_in:
        nextreg $50,30
        jp rect_body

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
        MACRO XOR_ENTRY label, columns, back, strip
label:  push af
        nextreg $50,30               ; boss tiles under the XOR fall back to the ULA
        ld a,(st_vis)
        or a
        jr z,.nostrip
        push hl
        ld a,d                       ; character row of the top line
        and $18
        ld h,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or h
        ld hl,st_rmax
        cp (hl)
        jr z,.band
        jr nc,.out                   ; below the tiles
.band:  add a,4                      ; at most 32 rows tall
        dec hl
        cp (hl)
        jr c,.out                    ; above the tiles
        pop hl
        call strip
        jr .nostrip
.out:   pop hl
.nostrip:
        nextreg $50,$ff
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
        XOR_ENTRY shot_in,2,$87ae,xor2_body
        XOR_ENTRY blast_in,4,$a739,xor4_body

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

rom_end:

; Page 28 code (the player's XOR repair), called by xor_out with page 28 at slot 0.
        ORG $9000
p28:
        DISP $0020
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
p28_code_end:
        ENT
p28_end:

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

; Page 30 (bank 15), mapped at slot 0 by the ROM stubs with interrupts off.
; The raw boss images the owner approved as sprites: each draw since the last strip
; restore becomes 16x16 tiles, opaque black on the clear art bits inside its silhouette
; and transparent elsewhere, so set bits keep the ULA's own ink. Tiles are published
; after the game's strip copy; anything that later writes over a tile hides that tile
; and the original ULA picture shows until the next copy.
FIRST_SLOT EQU 64
MAX_TILES  EQU 48
MAX_PEND   EQU 16
st_pend_n  EQU $0c00             ; pending raw draws since the strip restore
st_level   EQU $0c01             ; their boss level
st_loaded  EQU $0c02             ; level whose tiles are in the pattern store
st_used    EQU $0c03             ; slots written by the last publish
st_live    EQU $0c04             ; live table entries
st_k       EQU $0c05
st_i       EQU $0c06
st_tx      EQU $0c07
st_ty      EQU $0c08
st_y0      EQU $0c09
st_cnt     EQU $0c0a
st_x0      EQU $0c0c             ; word
st_ptr     EQU $0c0e             ; word
st_dest    EQU $0c10             ; word
st_rec     EQU $0c12             ; word
st_bc      EQU $0c14             ; word
st_xmin    EQU $0c16             ; box of the visible tiles: x, x end, y, y end
st_xmax    EQU $0c17
st_ymin    EQU $0c18
st_ymax    EQU $0c19
st_vis     EQU $0c1a             ; visible tiles
st_any     EQU $0c1b             ; a later draw overlaps the current entry
st_base    EQU $0c1c             ; tiles visible at the last full publish
st_last_n  EQU $0c1d             ; entries of that publish
st_last    EQU $0e40             ; its pending list (MAX_PEND x 4)
st_rmin    EQU $0c1e             ; character rows of the visible box
st_rmax    EQU $0c1f
st_table   EQU $0d00             ; MAX_TILES x (x, y, attr3 hidden, visible)
st_pend    EQU $0e00             ; MAX_PEND x (strip address, image record)
LEVELS     EQU $0f00             ; dw descriptors for levels 3, 4, 5 (nexclash/cabal.py)

        ORG $a000
strip:
        DISP $0000

; CALL $9962 at the raw copy: HL = strip address, the source under the return address.
raw_body:
        call $9962
        ld (st_dest),hl
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld hl,10
        add hl,sp                ; return address: $B444, $B3CC or $B3E6
        ld a,(hl)
        ld c,3
        cp $44
        jr z,.level
        inc c
        cp $cc
        jr z,.level
        inc c
        cp $e6
        jr nz,.out
.level: inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                ; DE = image source
        ld a,(st_level)
        cp c
        jr z,.same
        ld a,c
        ld (st_level),a
        xor a
        ld (st_pend_n),a
.same:  call find_image
        jr c,.out
        ld (st_rec),hl
        call dedupe
        ld a,(st_pend_n)
        cp MAX_PEND
        jr nc,.out
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,st_pend
        add hl,de
        ld de,(st_dest)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld de,(st_rec)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,st_pend_n
        inc (hl)
.out:   HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        jp ret30

; C = level, DE = source -> HL = image record (NC) or carry when unknown.
; Record: dw source, db width px, db rows, db tiles, tiles x (tx, ty, min x, max x, pattern).
find_image:
        ld a,c
        sub 3
        add a,a
        ld l,a
        ld h,high LEVELS
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld b,(hl)                ; images
        inc hl
        inc hl
        inc hl
        inc hl
.next:  ld a,(hl)
        cp e
        jr nz,.skip
        inc hl
        ld a,(hl)
        dec hl
        cp d
        ret z
.skip:  push de
        ld de,4
        add hl,de
        ld a,(hl)
        inc hl
        ld e,a
        add a,a
        add a,a
        add a,e
        ld e,a
        ld d,0
        add hl,de
        pop de
        djnz .next
        scf
        ret

; A redraw at the same strip address and size replaces the older pending entry.
dedupe:
        ld a,(st_pend_n)
        or a
        ret z
        ld b,a
        ld hl,st_pend
.loop:  ld a,(st_dest)
        cp (hl)
        jr nz,.no
        inc hl
        ld a,(st_dest+1)
        cp (hl)
        dec hl
        jr nz,.no
        push hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(st_rec)
        inc hl
        inc hl
        inc de
        inc de
        ld a,(de)
        cp (hl)
        jr nz,.diff
        inc hl
        inc de
        ld a,(de)
        cp (hl)
.diff:  pop hl
        jr z,.remove
.no:    inc hl
        inc hl
        inc hl
        inc hl
        djnz .loop
        ret
.remove:
        dec b
        jr z,.last
        ld d,h
        ld e,l
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,b
        add a,a
        add a,a
        ld c,a
        ld b,0
        ldir
.last:  ld hl,st_pend_n
        dec (hl)
        ret

; JP from $98A5: run the game's strip copy, then publish the tiles of the pending draws.
present_body:
        di
        ld hl,$e501
        call $98a9
        push af
        ld a,(st_pend_n)
        push hl
        ld hl,st_used
        or (hl)
        pop hl
        jr nz,.full
        pop af
        jp ret30
.full:  push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        call publish
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp ret30

publish:
        ld a,(st_pend_n)
        ld hl,st_last_n
        cp (hl)
        jr nz,.full
        or a
        jr z,.full
        add a,a
        add a,a
        ld b,a
        ld hl,st_pend
        ld de,st_last
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.full
        inc hl
        inc de
        djnz .cmp
        jp reshow                ; same draws: show again what was hidden since
.full:  ld a,(st_pend_n)
        ld (st_last_n),a
        add a,a
        add a,a
        jr z,.nocopy
        ld c,a
        ld b,0
        ld hl,st_pend
        ld de,st_last
        ldir
.nocopy:
        xor a
        ld (st_k),a
        ld (st_vis),a
        ld (st_xmax),a
        ld (st_ymax),a
        dec a
        ld (st_xmin),a
        ld (st_ymin),a
        ld a,(st_pend_n)
        or a
        jp z,.rest
        ld a,(st_level)
        ld hl,st_loaded
        cp (hl)
        call nz,upload
        ld hl,st_pend
        ld (st_ptr),hl
        ld a,(st_pend_n)
        ld (st_i),a
.entry: ld hl,(st_ptr)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix                   ; image record
        ld hl,(st_ptr)
        ld bc,4
        add hl,bc
        ld (st_ptr),hl           ; the later draws start here
        call rect_xy             ; DE strip address -> A = y, C = x
        ld (st_y0),a
        ld l,e
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (st_x0),hl
        ld a,l                   ; does any later draw overlap this one at all?
        ld (st_tx),a
        ld a,(st_y0)
        ld (st_ty),a
        ld a,(ix+2)              ; the entry's tiles reach a multiple of 16
        add a,15
        and $f0
        ld (later_overlap.cw+1),a
        ld a,(ix+3)
        add a,15
        and $f0
        ld (later_overlap.ch+1),a
        call later_overlap
        ld (st_any),a
        ld a,16
        ld (later_overlap.cw+1),a
        ld (later_overlap.ch+1),a
        ld b,(ix+4)
        ld de,5
        add ix,de
.tile:  push bc
        call one_tile
        ld de,5
        add ix,de
        pop bc
        djnz .tile
        ld hl,st_i
        dec (hl)
        jr nz,.entry
.rest:  ld a,(st_k)
        ld b,a
        ld a,(st_used)
        sub b
        jr c,.done
        jr z,.done
        ld c,a
        ld a,b
        add a,FIRST_SLOT
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        dec c
        jr nz,.hide
.done:  ld a,(st_k)
        ld (st_used),a
        ld (st_live),a
        ld a,(st_ymin)
        rrca
        rrca
        rrca
        and 31
        ld (st_rmin),a
        ld a,(st_ymax)
        rrca
        rrca
        rrca
        and 31
        ld (st_rmax),a
        ld a,(st_vis)
        ld (st_base),a
        ld a,(st_k)
        or a
        ret z
        nextreg $15,1
        ret

; Bit 1 of a table entry: visible at the full publish; bit 0: visible now.
reshow:
        ld a,(st_live)
        or a
        ret z
        ld b,a
        ld c,FIRST_SLOT
        ld hl,st_table+3
.r:     ld a,(hl)
        cp 2                     ; base visible, hidden since
        jr nz,.n
        ld (hl),3
        ld a,c
        nextreg $34,a
        dec hl
        ld a,(hl)
        or $80
        nextreg $38,a
        inc hl
.n:     inc hl
        inc hl
        inc hl
        inc hl
        inc c
        djnz .r
        ld a,(st_base)
        ld (st_vis),a
        ret

; DE = strip address -> A = screen row, C = pixel column (both 8-bit).
rect_xy:
        ld a,e
        and 31
        rlca
        rlca
        rlca
        ld c,a
        ld a,d
        sub $de
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        add a,b
        ret

; IX -> tile (tx, ty, min x, max x, pattern). Writes slot FIRST_SLOT + st_k.
one_tile:
        ld a,(st_k)
        cp MAX_TILES
        ret nc
        ld hl,(st_x0)
        ld e,(ix+0)
        ld d,0
        add hl,de
        ld a,(st_y0)
        add a,(ix+1)
        ld (st_ty),a
        ld a,l
        ld (st_tx),a
        ld c,0
        ld a,h
        or a
        jr nz,.write             ; past the right edge
        ld a,l
        add a,(ix+2)
        jr c,.write
        cp 8                     ; column 0 is not presented
        jr c,.write
        ld a,l
        add a,(ix+3)
        jr c,.write
        cp 248                   ; nor column 31
        jr nc,.write
        ld a,(st_any)
        or a
        jr z,.shown
        call later_overlap
        jr nz,.write
.shown: ld c,3
        call grow_box
.write: ld a,(st_k)
        ld e,a
        add a,FIRST_SLOT
        nextreg $34,a
        ld d,0
        ld hl,st_table
        add hl,de
        add hl,de
        add hl,de
        add hl,de
        ld a,(st_tx)
        ld (hl),a
        inc hl
        ld a,(st_ty)
        ld (hl),a
        inc hl
        ld a,(ix+4)
        srl a
        or $40
        ld (hl),a
        inc hl
        ld (hl),c
        ld b,a
        ld a,c
        or a
        jr z,.hidden
        ld a,(st_tx)
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,(st_ty)
        add a,32
        nextreg $36,a
        ld a,(ix+4)
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        ld a,b
        or $80
        nextreg $38,a
        jr .next
.hidden:
        ld a,b
        nextreg $38,a
.next:  ld hl,st_k
        inc (hl)
        ret

; NZ when a later pending draw's rectangle overlaps the tile at (st_tx, st_ty).
later_overlap:
        ld a,(st_i)
        dec a
        ret z
        ld b,a
        ld hl,(st_ptr)
.loop:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        push bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        inc hl
        inc hl                   ; -> width
        call rect_xy
        ld b,a                   ; rect y
        ld a,(st_tx)
        sub c
        cp (hl)
        jr c,.xin
        ld a,(st_tx)
        neg
        add a,c                  ; rect x - tile x
.cw:    cp 16                    ; subject width (patched by publish)
        jr nc,.miss
.xin:   inc hl                   ; -> rows
        ld a,(st_ty)
        sub b
        cp (hl)
        jr c,.hit
        ld a,(st_ty)
        neg
        add a,b
.ch:    cp 16                    ; subject height
        jr c,.hit
.miss:  pop bc
        pop hl
        inc hl
        inc hl
        djnz .loop
        xor a
        ret
.hit:   pop bc
        pop hl
        or 1
        ret

; Widen the visible box by the tile at (st_tx, st_ty); count it.
grow_box:
        push hl
        ld a,(st_tx)
        ld hl,st_xmin
        cp (hl)
        jr nc,$+3
        ld (hl),a
        add a,15
        jr nc,$+4
        ld a,255
        inc hl
        cp (hl)
        jr c,$+3
        ld (hl),a
        ld a,(st_ty)
        inc hl
        cp (hl)
        jr nc,$+3
        ld (hl),a
        add a,15
        inc hl
        cp (hl)
        jr c,$+3
        ld (hl),a
        ld hl,st_vis
        inc (hl)
        pop hl
        ret

; HL = screen address, B = rows, C = width in bytes -> NZ when it can touch the visible box.
bbox_hit:
        push de
        ld a,l
        and 31
        rlca
        rlca
        rlca
        ld e,a                   ; x
        ld a,(st_xmax)
        cp e
        jr c,.miss
        ld a,c
        rlca
        rlca
        rlca
        add a,e
        jr c,.xok
        ld d,a                   ; x + width
        ld a,(st_xmin)
        cp d
        jr nc,.miss
.xok:   ld a,l
        rrca
        rrca
        and $38
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        rlca
        rlca
        rlca
        and $c0
        or e
        ld e,a                   ; y
        ld a,(st_ymax)
        cp e
        jr c,.miss
        ld a,e
        add a,b
        jr c,.hit
        ld d,a                   ; y + rows
        ld a,(st_ymin)
        cp d
        jr nc,.miss
.hit:   pop de
        or 1
        ret
.miss:  pop de
        xor a
        ret

; A = boss level: expand its 1-bit tile masks (black = 1) into 4-bit patterns 90 on
; (126 on after 30, as 120-125 hold the player's repair copies).
upload:
        ld (st_loaded),a
        sub 3
        add a,a
        ld l,a
        ld h,high LEVELS
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        inc hl
        ld b,(hl)                ; distinct tiles
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                   ; masks
        ld d,0
        ld a,45
        call .select
.t:     ld a,d
        cp 30
        jr nz,.go
        ld a,63
        call .select
.go:    ld c,32
.m:     ld a,(hl)
        inc hl
        ld e,a
        call .nib
        call .nib
        dec c
        jr nz,.m
        inc d
        djnz .t
        ret
.select:
        push bc
        ld bc,$303b
        out (c),a
        pop bc
        ret
.nib:   xor a                    ; two texels per byte from the top two bits of E
        sla e
        jr nc,$+4
        or $20
        sla e
        jr nc,$+4
        or $02
        out ($5b),a
        xor a
        sla e
        jr nc,$+4
        or $20
        sla e
        jr nc,$+4
        or $02
        out ($5b),a
        ret

; HL = screen address, C = width in bytes, B = rows: hide the live tiles it touches.
disturb_fast:
        ld a,(st_live)
        or a
        ret z
        ld (st_bc),bc
        HLIB_SPEED_IN_SP
        ld bc,(st_bc)
        call disturb
        HLIB_SPEED_OUT_SP
        ret
disturb:
        ld a,l
        and 31
        rlca
        rlca
        rlca
        ld e,a                   ; x
        ld a,h
        and 7
        ld d,a
        ld a,l
        rrca
        rrca
        and $38
        or d
        ld d,a
        ld a,h
        rlca
        rlca
        rlca
        and $c0
        or d
        ld d,a                   ; y
        ld a,c
        rlca
        rlca
        rlca
        ld c,a                   ; width in pixels
        ld a,(st_live)
        ld (st_cnt),a
        ld hl,st_table
.l:     inc hl
        inc hl
        inc hl
        ld a,(hl)
        dec hl
        dec hl
        dec hl
        and 1
        jr z,.n
        ld a,(hl)
        sub e
        cp c
        jr c,.xin
        ld a,e
        sub (hl)
        cp 16
        jr nc,.n
.xin:   inc hl
        ld a,(hl)
        dec hl
        sub d
        cp b
        jr c,.hit
        inc hl
        ld a,d
        sub (hl)
        dec hl
        cp 16
        jr nc,.n
.hit:   ld a,l
        rrca
        rrca
        and 63
        add a,FIRST_SLOT
        nextreg $34,a
        push hl
        inc hl
        inc hl
        ld a,(hl)
        nextreg $38,a
        inc hl
        res 0,(hl)
        ld hl,st_vis
        dec (hl)
        pop hl
.n:     inc hl
        inc hl
        inc hl
        inc hl
        ld a,(st_cnt)
        dec a
        ld (st_cnt),a
        jr nz,.l
        ret

; From XOR_ENTRY when tiles are live: DE = screen address, B = row pairs. AF is saved there.
xor2_body:
        ld a,2
        jr xor_common
xor4_body:
        ld a,4
xor_common:
        push bc
        push de
        push hl
        ex de,hl
        sla b
        ld c,a
        call bbox_hit
        call nz,disturb_fast
        pop hl
        pop de
        pop bc
        ret

; JP from $8FDD (cursor draw, DE = screen address, 16 x 16).
cursor_body:
        push af
        ld a,(st_vis)
        or a
        jr z,.quick
        push bc
        push de
        push hl
        ex de,hl
        ld bc,$1002
        call bbox_hit
        call nz,disturb_fast
        pop hl
        pop de
        pop bc
.quick: pop af
        ld ($8f22),sp
        push hl
        ld hl,$8fe1
        ex (sp),hl
        jp ret30

; CALL $9999 at $8E5F (cursor restore, 16 x 16).
uncursor_body:
        call $9999
        push af
        ld a,(st_vis)
        or a
        jr z,.quick
        push bc
        push de
        push hl
        ld bc,$1002
        call bbox_hit
        call nz,disturb_fast
        pop hl
        pop de
        pop bc
.quick: pop af
        jp ret30

; CALL $9999 at $8E20 (32 x 40 rectangle restore). Restoring the player's own
; rectangle ($7CC2, $7D87, $7FFB and the main erase) also retires the player sprite.
rect_body:
        push de
        ld hl,($ff05)
        or a
        sbc hl,de
        pop de
        call z,hide_player
        call $9999
        push af
        ld a,(st_vis)
        or a
        jr z,.quick
        push bc
        push de
        push hl
        ld bc,$2804
        call bbox_hit
        call nz,disturb_fast
        pop hl
        pop de
        pop bc
.quick: pop af
        jp ret30

hide_player:
        push af
        nextreg $52,28           ; the player's flag, page 28 offset 0
        ld a,($4000)
        or a
        jr z,.done               ; already hidden (the main erase at $8E96)
        push bc
        ld bc,$0600
.h:     ld a,c
        nextreg $34,a
        nextreg $38,0
        inc c
        djnz .h
        xor a
        ld ($4000),a
        pop bc
.done:  nextreg $52,10
        pop af
        ret

; JP from $9899: the strip restore empties the pending list.
restore_body:
        push af
        xor a
        ld (st_pend_n),a
        pop af
        ld hl,$989c
        push hl
        ld hl,$f600
        jp ret30

; The screen clears and the $82E9 rebuild hide all 128 slots themselves.
strip_reset:
        push af
        xor a
        ld (st_used),a
        ld (st_live),a
        ld (st_vis),a
        ld (st_last_n),a
        ld (st_pend_n),a
        pop af
        ret
strip_code_end:
        ENT
strip_end:

        SAVEBIN "cabal_rom.bin",rom,rom_end-rom
        SAVEBIN "cabal_setup.bin",setup,setup_end-setup
        SAVEBIN "cabal_strip.bin",strip,strip_end-strip
        SAVEBIN "cabal_p28.bin",p28,p28_end-p28

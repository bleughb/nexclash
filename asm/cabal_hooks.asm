        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"      ; macros only

; Keep the stock masked draw, including its reads of the ULA and its SP scratch.
; The fifteen poses are resident in the hardware pattern store from startup.
        ORG $386e
rom:
player:
        ; The player writes the ULA directly, below the central strip copy.
        ; Keep its destination until the last native row and SP restore.
        push de
        call fig_call           ; the native draw at 28 MHz inside a window of its original time
        dw win_open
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
        call stream_pose         ; patterns 0-5 hold the pose (the atlas stays in bank 13)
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
        ld bc,0                  ; first hardware sprite, first pattern
        call draw_six
        nextreg $15,1
        HLIB_SPEED_OUT_SP
        pop de
        pop bc
        pop af
        pop hl
        ld ($8f22),sp           ; restore the stock scratch word as well
        call fig_call
        dw win_player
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
        call iff_di              ; P/V = IFF2: interrupts off while private pages are mapped
        push af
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
        call fig_call
        dw reset
        HLIB_SPEED_OUT_SP
        pop af
        jp po,.di
        ei
.di:    pop bc
        pop af
        ret

; Strip figures (the approved boss silhouettes): bodies in page 30 at slot 0.
; Every body returns through ret30, which maps the ROM back first.
ret30:  nextreg $50,$ff
ret_rom:
        ret
raw_in: nextreg $50,30
        jp raw_body
; JP from $98A5: the copy runs at 28 MHz inside a window that lasts the original copy's time.
present_in:
        call fig_call
        dw present_open
        nextreg $50,30
        call present_body
        push af
        ld a,(st_used)
        call fig_call
        dw present_close
        pop af
        jp ret30
restore_in:                     ; JP from $9899: the LDIR ran in page 32
        call fig_call
        dw restore
        nextreg $50,30
        call restore_body
        jp ret30
rebuild_in:                     ; $82E9: the whole screen is rebuilt from the buffer
        call hide_all
        ld hl,$f600
        jp $82ec
cursor_in:
        call fig_call
        dw cur
        nextreg $50,30
        jp cursor_body
uncursor_in:
        nextreg $50,30
        call uncursor_body
        push bc
        ld bc,$1002
        jr rest_tail
rect_in:                        ; CALL $9999 at $8E20 (the 32 x 40 restore): then the copy in a window
        nextreg $50,30
        call rect_body
        call fig_call
        dw rect_win
        ret
ret2_rom:                       ; rect_win returns here: drop the CALL's $8E23, back to the routine's caller
        inc sp
        inc sp
        ret
; CALL $9999 sites of the restores from the buffer: the direct figures under the rectangle go.
rexp_in:                        ; $8DFF, an explosion's 32 x 32
        call $9999
        push bc
        ld bc,$2004
        jr rest_tail
rpick_in:                       ; $8E0F, the pickup's 32 x 16
        call $9999
        push bc
        ld bc,$1004
        jr rest_tail
rxobj_in:                       ; $8DB1, the top-band helicopter's 40 x 24
        call $9999
        push bc
        ld bc,$1805
        jr rest_tail
rheli_in:                       ; JP from $B3C6, boss 1's 64 x 24 restore at 28 MHz in a window
        call fig_call
        dw rheli_full
        ret
rest_tail:
        call fig_call
        dw hide_rect
        pop bc
        ret

; fig_call: CALL with the page-32 routine's address in the next word. Keeps every register and flag;
; the routine runs with page 32 in slot 0 and the ROM is mapped back on return.
; The caller's speed is latched first and 28 MHz set (about 110 T at 3.5 MHz); fig_speed is written back
; on return (present_open keeps 28 MHz for the copy that way). Interrupts stay off while page 32 is mapped
; and come back on return if they were on (the game's interrupt must never meet page 32 in slot 0).
fig_call:
        push af
        push bc
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        nextreg $07,3
        and 3
        ld c,a
        call iff_di             ; P/V = IFF2
        push af
        ld a,c
        nextreg $50,FIG_PAGE
        ld (fig_speed),a
        pop af
        ld a,0
        jp po,.off
        inc a
.off:   ld (fig_iff),a
        push de
        push hl
        ld hl,8                 ; the entry and exit at 3.5 MHz go to the debt
        call hlib_debt_add
        pop hl
        pop de
        pop bc
        pop af
        ex (sp),hl
        push af
        ld a,(hl)
        ld (fig_jp+1),a
        inc hl
        ld a,(hl)
        ld (fig_jp+2),a
        inc hl
        pop af
        ex (sp),hl
        call fig_jp
        push af
        ld a,(fig_speed)
        nextreg $07,a
        ld a,(fig_iff)
        nextreg $50,$ff
        or a
        jr z,.di
        pop af
        ei
        ret
.di:    pop af
        ret

; Strip plots (LD ($8F22),SP before the masked loop): the cover plane first.
plot3_in:                      ; the plot ran in page 32: back to the routine's caller
        call fig_call
        dw plot3
        ret
plot4_in:                      ; the plot ran in page 32: back to the routine's caller
        call fig_call
        dw plot4
        ret
plot5_in:                      ; the plot ran in page 32: back to the routine's caller
        call fig_call
        dw plot5
        ret
fg_in:                          ; JP from $8B15: the copy ran in page 32
        call fig_call
        dw fgrect
        ret
stamp_in:                       ; JP from $B40A (LD A,C / SRL B), boss 2
        call fig_call
        dw stamp
        ld a,c
        srl b
        jp $b40d
pick_in:                        ; $83FC
        call fig_call
        dw pick
        ld ($8f22),sp
        jp $8400
xobj_in:                        ; $9282
        call fig_call
        dw xobj
        ld ($8f22),sp
        jp $9286
shot_pre:                       ; $87AA; the idle slots' XOR at x 248, y 0 stays on the ULA
        push af
        ld a,d
        cp $40
        jr nz,.go
        ld a,e
        cp $1f
        jr z,.idle
.go:    pop af
        call fig_call
        dw shot
        jp shot_in
.idle:  pop af                  ; row 0 meets neither the player nor a boss tile
        ld ($8f22),sp
        jp $87ae
blast_pre:                      ; $A735
        call fig_call
        dw blast
        jp blast_in
heliw_in:                       ; JP from $B377, boss 1: the helicopter routine at 28 MHz in a window
        call fig_call
        dw heli_full
        ret
heli_trap:                      ; its RET comes here: page 32 back (the sprite hook inside unmapped it)
        nextreg $50,FIG_PAGE
        jp heli_after
heli_in:                        ; CALL $9999 at $B393, boss 1
        call $9999
        call fig_call
        dw heli
        ret
cursattr_in:                    ; JP from $8F73: the cursor colour stays in the shadow
        call fig_call
        dw cursattr
        ret
uncursattr_in:                  ; JP from $8F29
        call fig_call
        dw uncursattr
        ld hl,($ff01)
        jp $8f2c
; LD HL,$5900 before the three message boxes the game prints over the play area (level start, CONTINUE,
; the third at $812D): the attributes are saved into the strip buffer and the box drawn on the ULA, so
; every sprite goes (the next strip copy and draws bring them back).
msg1_in:
        call hide_all
        ld hl,$5900
        jp $7c37
msg2_in:
        call hide_all
        ld hl,$5900
        jp $7e51
msg3_in:
        call hide_all
        ld hl,$5900
        jp $8130
curread_in:                     ; CALL from $8BCF (LD A,(HL) / AND $3F)
        call fig_call
        dw cur_read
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
loaded_pat EQU 21               ; the atlas pose in patterns 0-5 (setup loads pose 0)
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

; The caller's IFF, read twice (card patch.iff-safe-read), then DI: P/V = IFF2, A = I. A CALL is as long as the LD A,I / DI
; it replaced, so no hook moved: the game reads ROM bytes under the hooks (rom_paths_known in the record).
iff_di:
        HLIB_IFF_DI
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
        add a,120
        push af
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(tile_ptr)
        ld bc,$805b
        otir
        ld a,(tile_index)
        nextreg $34,a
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
; A = the pose's first atlas pattern: patterns 0-5 hold that pose afterwards. Keeps BC, DE.
stream_pose:
        ld hl,loaded_pat
        cp (hl)
        ret z
        ld (hl),a
        push bc
        ld c,a
        xor a
        push bc
        ld bc,$303b
        out (c),a
        pop bc
        ld b,6
.p:     ld a,c
        rlca
        rlca
        and 3
        add a,26
        nextreg $52,a
        ld a,c
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        set 6,h
        push bc
        ld bc,$805b
        otir
        pop bc
        inc c
        djnz .p
        nextreg $52,10
        pop bc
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
        nextreg $1c,2            ; sprite clip window: columns 1-30, as the game shows its play area
        nextreg $19,8            ; (columns 0 and 31 are ink on ink paper: nothing shows there)
        nextreg $19,247
        nextreg $19,0
        nextreg $19,191
        nextreg $43,$20
        IFDEF ENHANCED
        nextreg $50,33           ; all 16 sprite palettes (nexclash/cabal_paint.py)
        nextreg $40,0
        ld hl,E_PALS
        ld de,512
.pal:   ld a,(hl)
        nextreg $44,a
        inc hl
        dec de
        ld a,d
        or e
        jr nz,.pal
        ELSE
        nextreg $40,1
        nextreg $44,$b6          ; normal Spectrum white, RGB333 = (5,5,5)
        nextreg $44,1
        nextreg $44,0            ; opaque black
        nextreg $44,0
        nextreg $50,33           ; palettes 1-8: the figure colours (nexclash/cabal.py)
        nextreg $40,16
        ld hl,$1f00
        ld b,0
.pal:   ld a,(hl)
        nextreg $44,a
        inc hl
        djnz .pal
        ENDIF
        ld bc,$303b
        xor a
        out (c),a
        nextreg $50,26
        call upload_page
        nextreg $50,27
        call upload_page
        ld a,39                  ; the fixed direct figures (bank 17, nexclash/cabal.py): patterns 39-89
        rrca
        ld bc,$303b
        out (c),a
        nextreg $50,34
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
FIRST_SLOT EQU 6               ; slots 6-53; the strip grid follows the tiles in use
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
        IFDEF ENHANCED
st_pal     EQU $0c20             ; the loaded level's tile palette (offset << 4)
        ENDIF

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

; CALL from present_in: run the game's strip copy, then publish the tiles of the pending draws.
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
        ret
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
        ret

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
        IFDEF ENHANCED
        ld a,(st_pal)            ; the level's painted palette (LD keeps the carry)
        ELSE
        ld a,0
        ENDIF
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
        IFDEF ENHANCED
; Head: entries, tiles, page, offset / 128 of the painted 4-bit tiles (nexclash/cabal_paint.py). Tiles
; 0-29 go to patterns 90-119, 30-31 to 126-127, 32-35 to 35-38 (the grid stops at 34 meanwhile).
        add a,6
        swapnib
        ld (st_pal),a            ; palettes 9, 10, 11 for bosses 3, 4, 5
        ld a,(st_loaded)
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
        nextreg $51,a            ; their page at slot 1
        inc hl
        ld e,(hl)
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,$20
        ld h,a                   ; HL = the first tile at slot 1
        ld a,b
        or a
        jr z,.edone
        ld d,0
        ld a,45
        call .select
.et:    ld a,d
        cp 30
        jr nz,.e32
        ld a,63
        call .select
.e32:   cp 32
        jr nz,.ego
        ld a,$91                 ; pattern 35 (4-bit, second half of slot 17)
        call .select
.ego:   push bc
        ld bc,$805b
        otir
        pop bc
        inc d
        djnz .et
.edone: nextreg $51,$ff
        ret
        ELSE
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
        ENDIF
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
        IFDEF ENHANCED
        ret                      ; the shot or explosion sprite covers what its XOR changes: painted tiles stay
        ENDIF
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

; CALL from uncursor_in (CALL $9999 at $8E5F, cursor restore, 16 x 16).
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
        ret

; CALL from rect_in (CALL $9999 at $8E20, 32 x 40 rectangle restore). Restoring the player's own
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
        ret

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
        ret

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


; Page 32 (bank 16), mapped at slot 0 by the ROM stubs with interrupts off: every other moving
; figure as sprites in its own colour (games/cabal.md "Round 6").
; Strip figures (street soldiers, vehicles, boss 2) keep a cover plane beside the game's strip
; buffer: each masked plot claims its covered bits (clear mask bits and image bits), the foreground
; copies and the strip restore give them back to the scenery. At the strip copy the 16x16 tiles that
; hold figure bits become sprites: covered set bits in the figure's colour, covered clear bits black.
; Direct figures (cursor, pickup, shots, explosions, the top-band helicopter, boss 1) are drawn on
; the ULA; each becomes the sprites of its own graphic at its draw and goes when the game restores
; the rectangle under it, copies the strip over it or XORs it away. Page 33 holds the colour lookups.
FIG_PAGE   EQU 32
LUT_PAGE   EQU 33
OBJ_SIZE   EQU 12
N_OBJ      EQU 19
F_DEC      EQU $3000              ; a direct figure's (cover, ink) rows, 512 bytes (page 33 at slot 1)
F_COV      EQU $1000              ; strip cover, mirrors $E500-$ECFF
F_KIND     EQU $1800              ; strip kind of the last writer, per byte
        IFDEF ENHANCED
; Enhanced colours (games/cabal.md "Version 1.1"): no kind plane. The colour plane (page 25, 4 bytes =
; 8 pens per strip byte) holds each covered pixel's pen, resolved when its figure is drawn, and is zero
; wherever the cover is zero. Vars, flags and objects move above the cover; the tables follow.
F_VARS     EQU $1800              ; 128 bytes
F_DIRTY    EQU $1880              ; 60 tile flags (bit 1: the level's vehicle drew here)
F_OBJ      EQU $18c0              ; 19 objects x OBJ_SIZE
E_DIRK     EQU $1a00              ; per kind: dw its frame list (addr, page, offset / 32; addr 0 ends)
E_DIR      EQU $1a10
E_KEEP     EQU $1f00              ; new pens -> the plane bits they leave (256 bytes)
E_PALS     EQU $0a00              ; page 33: the 16 sprite palettes (setup, page 33 at slot 0)
E_HELI     EQU $3940              ; page 33 ($1940) at slot 1: 4 x (dw sum, page, offset / 128)
PLANE_PAGE EQU 25
PLANE      EQU $4000              ; the plane at slot 2
PAL_B      EQU $c0                ; palette 12: the strip palette of tiles the vehicle drew in
f_pflag    EQU F_VARS+75          ; the tile's palette, written by grid
f_psrc     EQU F_VARS+76          ; word: source pointer (plane passes)
f_tmp      EQU F_VARS+78          ; 4 bytes
f_sst      EQU F_VARS+82          ; word: the boss 2 stamp's strip address
f_tp       EQU F_VARS+84          ; word: table pointer (ports)
f_gcap     EQU F_VARS+86          ; the grid's pattern cap
        ELSE
F_OBJ      EQU $0efc              ; 19 objects x OBJ_SIZE, to $0FE0
F_VARS     EQU $0e40              ; 128 bytes (the code ends below)
F_DIRTY    EQU $0ec0              ; 60 tile flags
        ENDIF
P_GRID     EQU 6                  ; patterns 6-45
GRID_MAX   EQU 33
SLOT_GRID  EQU 6                  ; after the boss tiles in use
PAL_STRIP  EQU $10
f_speed    EQU F_VARS+0
f_gused    EQU F_VARS+1
f_bused    EQU F_VARS+2
f_kind     EQU F_VARS+3
f_over     EQU F_VARS+4
f_n        EQU F_VARS+5
f_w        EQU F_VARS+6
f_rows     EQU F_VARS+7
f_fmt      EQU F_VARS+8
f_tw       EQU F_VARS+9
f_th       EQU F_VARS+10
f_x        EQU F_VARS+11
f_y        EQU F_VARS+12
f_t        EQU F_VARS+13
f_ty       EQU F_VARS+14
f_tx       EQU F_VARS+15
f_gfirst   EQU F_VARS+16
f_max      EQU F_VARS+17
f_bx       EQU F_VARS+18          ; rectangle: x, y, w, h (pixels)
f_by       EQU F_VARS+19
f_bw       EQU F_VARS+20
f_bh       EQU F_VARS+21
f_src      EQU F_VARS+22          ; word
f_cov      EQU F_VARS+24          ; word
f_gfx      EQU F_VARS+26          ; word
f_scr      EQU F_VARS+28          ; word
f_cur_on   EQU F_VARS+30          ; the cursor's four attribute cells hold its colour (not shown)
f_cur_col  EQU F_VARS+31
f_cur_at   EQU F_VARS+32          ; word: top-left attribute address
f_r0       EQU F_VARS+34
f_c0       EQU F_VARS+35
f_c1       EQU F_VARS+36
f_r1       EQU F_VARS+37
f_pal      EQU F_VARS+38
f_saved    EQU F_VARS+39          ; 4 bytes: the attributes saved at colouring
f_lat      EQU F_VARS+43          ; the incoming speed of a hook
f_inside   EQU F_VARS+44          ; 0: the plot lies wholly inside the strip
f_flash    EQU F_VARS+45          ; 1: the vehicle flash (mask only)
f_grp      EQU F_VARS+46
f_plist    EQU F_VARS+47          ; word: the group's pattern list (page 33 at slot 1)
f_nogrp    EQU F_VARS+49          ; direct draws of an unknown graphic (left on the ULA)
f_any      EQU F_VARS+50          ; any_dirty: a flagged tile seen
f_hl       EQU F_VARS+51          ; words: the registers at a plot site
f_de       EQU F_VARS+53
f_bc       EQU F_VARS+55
f_loop     EQU F_VARS+57          ; word: the game's loop
f_end      EQU F_VARS+59          ; word: its LD SP,($8F22)
f_save     EQU F_VARS+61          ; 3 bytes there
f_sp       EQU F_VARS+64          ; word
f_s0       EQU F_VARS+66          ; word
f_rp       EQU F_VARS+68          ; row pairs
f_k        EQU F_VARS+69          ; sixteenths of a line a row pair
f_tgt      EQU F_VARS+70          ; word: a window's target
f_hspeed   EQU F_VARS+72          ; the helicopter window's incoming speed
f_inwin    EQU F_VARS+73          ; 1: inside the helicopter window
f_wspeed   EQU F_VARS+74          ; win_open's incoming speed
GROUPS     EQU $3800              ; page 33 at slot 1: 31 x (generated, 9 patterns)
G_SIZE     EQU 10
HLIB_V_PACE EQU F_VARS+$60        ; 26 bytes
HLIB_PACE_NL EQU 311
T_COPY     EQU 2590               ; the strip copy's original time, 1/16 lines (34,493 T and contention)
K_SMALL    EQU 1
K_LARGE    EQU 2
K_TANK     EQU 3
K_TRUCK    EQU 4
K_HULL     EQU 5
K_PORT     EQU 6
; object: +0 visible, +1 first sprite, +2 first pattern, +3 palette (offset << 4), +4 x, +5 y,
; +6 width (bytes), +7 rows, +8/+9 graphic (cache tag), +10 rows of the cached graphic, +11 sprites shown
O_SHOT     EQU 0
O_BLAST    EQU 12
O_PICK     EQU 15
O_CUR      EQU 16
O_XOBJ     EQU 17
O_HELI     EQU 18

        ORG $6000
fig:
        DISP $0000
fig_jp: jp 0                    ; fig_call's target (written before each call)
fig_speed: db 0                 ; the caller's speed, written back when fig_call returns
fig_iff: db 0                   ; 1: interrupts were on at fig_call

; ---- strip plots: HL = graphic (mask, image pairs), DE = strip address, B = row pairs ----
; Each is a pace window: the cover plane, then the game's own masked loop at 28 MHz (a JP back to
; plot_trap over its LD SP,($8F22) until it ends), then the wait for the original loop's time.
plot3:  ld (f_hl),hl
        ld (f_de),de
        ld (f_bc),bc
        ld a,3
        ld (f_w),a
        ld a,K_SMALL
        ld (f_kind),a
        ld hl,$90af
        ld (f_loop),hl
        ld a,20                 ; 283 T a row pair, sixteenths of a line
        jr plotw
plot4:  ld (f_hl),hl
        ld (f_de),de
        ld (f_bc),bc
        ld a,4
        ld (f_w),a
        ld a,K_LARGE
        ld (f_kind),a
        ld hl,$9143
        ld (f_loop),hl
        ld a,25                 ; 359 T
        jr plotw
plot5:  ld (f_hl),hl            ; the tank's frames start at $B7C0, the level's vehicle below
        ld (f_de),de
        ld (f_bc),bc
        ld a,($9434)            ; $00: the vehicle flash draws the mask only
        or a
        ld a,0
        jr nz,.img
        inc a
.img:   ld (f_flash),a
        ld a,5
        ld (f_w),a
        ld a,h
        cp $b7
        ld a,K_TANK
        jr nc,.k
        ld a,K_TRUCK
.k:     ld (f_kind),a
        ld hl,$942d
        ld (f_loop),hl
        ld a,12                 ; the loop sets its own count
        ld (f_rp),a
        ld a,31                 ; 435 T
        jr plotw.k
plotw:  ld (f_k),a
        ld a,(f_bc+1)
        ld (f_rp),a             ; row pairs
        ld a,(f_k)
.k:     ld (f_k),a
        ld hl,4
        add hl,sp
        ld (f_s0),hl            ; the game's SP at the site (fig_call's and the stub's returns above)
        call hlib_pace_open
        ld hl,(f_hl)
        ld de,(f_de)
        ld a,(f_rp)
        ld b,a
        ld a,(f_w)
        ld c,a
        ld a,(f_kind)
        call plot_body
        IFDEF ENHANCED
        call plane_plot
        ENDIF
        xor a
        ld (f_flash),a
        ; the game's loop at 28 MHz: its LD SP,($8F22) / RET come back to plot_trap
        ld hl,(f_loop)
        ld (.go+1),hl
        ld hl,plot_trap
        push hl
        ld ($8f22),sp
        ld hl,(f_hl)
        ld de,(f_de)
        ld bc,(f_bc)
.go:    jp 0
plot_trap:
        push af
        push bc
        push de
        push hl
        ld hl,(f_s0)
        ld ($8f22),hl           ; as the original's LD ($8F22),SP left it
        ld a,(f_rp)
        ld e,a
        ld a,(f_k)
        ld d,a
        mul d,e
        ex de,hl
        ld de,4                 ; entry and exit
        add hl,de
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret

; A = kind, C = width, B = row pairs, HL = source pairs, DE = strip address.
plot_body:
        push de
        push hl
        ld (f_kind),a
        ld a,c
        ld (f_w),a
        ld a,b
        add a,a
        ld (f_rows),a
        ld a,(f_flash)          ; the image OR, or OR A for the vehicle flash
        or a
        ld a,$b6
        jr z,.op
        inc a
.op:    ld (.fi1),a
        ld (.fi2),a
        ld (pl_img),a
        call mark_dirty         ; DE strip address, f_w, f_rows
        pop hl
        pop de
        push de
        push hl
        ex de,hl
        ld bc,F_COV-$e500
        add hl,bc
        ex de,hl                ; DE = cover address of the first byte
        pop hl
        push hl
        ld a,(f_kind)
        ld c,a
        ld a,(f_rows)
        srl a
        ld (f_n),a              ; row pairs
        ld a,(f_inside)
        or a
        jr nz,.slow
.pair:  ld a,(f_w)              ; wholly inside the strip: no checks
        ld b,a
.e:     ld a,(hl)
        cpl
        inc hl
.fi1:   or (hl)
        inc hl
        jr z,.e0
        ex de,hl
        or (hl)
        ld (hl),a
        IFNDEF ENHANCED
        set 3,h
        ld (hl),c
        res 3,h
        ENDIF
        ex de,hl
.e0:    inc de
        djnz .e
        ld a,31                 ; the odd row runs back from its last byte
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_w)
        ld b,a
.o:     ld a,(hl)
        cpl
        inc hl
.fi2:   or (hl)
        inc hl
        jr z,.o0
        ex de,hl
        or (hl)
        ld (hl),a
        IFNDEF ENHANCED
        set 3,h
        ld (hl),c
        res 3,h
        ENDIF
        ex de,hl
.o0:    dec de
        djnz .o
        ld a,33
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_n)
        dec a
        ld (f_n),a
        jr nz,.pair
        jr .done
.slow:  ld a,(f_w)
        ld b,a
.se:    call pl_chk
        inc de
        djnz .se
        ld a,31
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_w)
        ld b,a
.so:    call pl_chk
        dec de
        djnz .so
        ld a,33
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_n)
        dec a
        ld (f_n),a
        jr nz,.slow
.done:  pop hl
        pop de
        ret

; pl_chk: one byte at a cover address that may lie outside the plane
pl_chk: ld a,d
        cp high F_COV
        jr c,.out
        cp high F_KIND
        jr c,pl_byte
.out:   inc hl
        inc hl
        ret
pl_byte:
        ld a,(hl)               ; mask
        cpl
        inc hl
pl_img: or (hl)                 ; image (OR A for the vehicle flash)
        inc hl
        ret z
        ex de,hl
        or (hl)
        ld (hl),a
        IFNDEF ENHANCED
        set 3,h
        ld (hl),c
        res 3,h
        ENDIF
        ex de,hl
        ret

; DE = strip address of the top-left byte, f_w bytes, f_rows rows: the tiles it reaches,
; flagged (mark_dirty) or tested (any_dirty: NZ when one is flagged).
tile_walk:
        ex de,hl
        ld bc,-$e500
        add hl,bc               ; offset (signed)
        ld a,1
        ld (f_inside),a         ; 1 = check every byte (cleared below when wholly inside)
        ld a,l
        and 31
        ld (f_c0),a
        ld b,a
        ld a,(f_w)
        add a,b
        cp 33
        jr nc,.wrap             ; runs past column 31 into the next row
        ld a,h
        cp $08
        jr nc,.wrap             ; below the strip (or above it: negative)
        push hl
        ld a,(f_rows)
        dec a
        ld e,a
        ld d,32
        mul d,e
        add hl,de
        ld a,h
        pop hl
        cp $08
        jr nc,.wrap             ; the last row is below the strip
        xor a
        ld (f_inside),a
.wrap:
        add hl,hl
        add hl,hl
        add hl,hl               ; H = row (signed: offset >> 5)
        ld a,h
        ld (f_r0),a
        ; rows r0 .. r0 + rows - 1 clipped to 0..63
        ld b,a
        ld a,(f_rows)
        add a,b
        dec a                   ; last row
        ld (f_r1),a
        bit 7,b
        jr z,.r0ok
        ld b,0                  ; starts above the strip
        bit 7,a
        ret nz                  ; wholly above
.r0ok:  ld a,b
        cp 64
        ret nc                  ; wholly below
        ld a,(f_r1)
        bit 7,a
        ret nz
        cp 64
        jr c,.r1ok
        ld a,63
.r1ok:  ld (f_r1),a
        ld a,b
        ld (f_r0),a
        ; columns c0 .. c0 + w - 1 clipped to 1..30
        ld a,(f_c0)
        ld c,a
        ld a,(f_w)
        add a,c
        dec a
        cp 31
        jr c,.c1ok
        ld a,30
.c1ok:  ld (f_c1),a
        ld a,c
        or a
        jr nz,.c0ok
        inc a
.c0ok:  ld (f_c0),a
        ld c,a
        ld a,(f_c1)
        cp c
        ret c
        ; tiles: ty from r0/16 to r1/16, tx from (c0-1)/2 to (c1-1)/2
        ld a,(f_r0)
        rrca
        rrca
        rrca
        rrca
        and 3
        ld (f_ty),a
.ty:    ld a,(f_ty)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,a
        sub b                   ; ty * 15
        ld e,a
        ld a,(f_c0)
        dec a
        srl a
        ld c,a                  ; tx
        add a,e
        ld e,a
        ld d,0
        ld hl,F_DIRTY
        add hl,de
.tx:
.op:    call op_flag            ; op_flag or op_test
        inc hl
        inc c
        ld a,(f_c1)
        dec a
        srl a
        cp c
        jr nc,.tx
        ld a,(f_r1)
        rrca
        rrca
        rrca
        rrca
        and 3
        ld b,a
        ld a,(f_ty)
        cp b
        ret nc
        inc a
        ld (f_ty),a
        jr .ty

mark_dirty:
        ld hl,op_flag
        ld (tile_walk.op+1),hl
        jp tile_walk
any_dirty:
        ld hl,op_test
        ld (tile_walk.op+1),hl
        xor a
        ld (f_any),a
        push de
        call tile_walk
        pop de
        ld a,(f_any)
        or a
        ret
op_flag:
        IFDEF ENHANCED
        ld a,(f_kind)           ; the level's vehicle also sets bit 1 (grid: palette 12)
        cp K_TRUCK
        ld a,1
        jr nz,.o
        ld a,3
.o:     or (hl)
        ld (hl),a
        ELSE
        ld (hl),1
        ENDIF
        ret
op_test:
        ld a,(hl)
        or a
        ret z
        ld (f_any),a
        ret

; ---- boss 2 stamp (JP from $B40A): its body runs in page 33 ----
stamp:  nextreg $51,LUT_PAGE
        call stamp33
        nextreg $51,$ff
        IFDEF ENHANCED
        jp plane_stamp
        ELSE
        ret
        ENDIF

; ---- foreground copy ($8B15, A = rectangle index), a pace window: the cover under it returns to the
; scenery, then the game's copy runs at 28 MHz (its RET comes back to fg_trap) and the wait.
fgrect: ld (f_hl),hl
        ld (f_de),de
        ld (f_bc),bc
        ld (f_k),a              ; the index
        call hlib_pace_open
        ld a,(f_k)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,$7ad0
        add hl,de
        ld e,(hl)
        inc hl
        ld a,(hl)
        and $3f
        add a,$de
        ld d,a                  ; strip address
        inc hl
        ld a,(hl)
        ld (f_w),a
        inc hl
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        ld (f_rows),a
        ld hl,7                 ; no rows: the prologue only
        jr z,.tgt
        push de
        call any_dirty          ; NZ: a figure may lie under it
        pop de
        call nz,fg_clear
        ld a,(f_w)              ; (118 + 35 w) T a row = 2 w + w / 2 + 8 sixteenths
        ld b,a
        add a,a
        srl b
        add a,b
        add a,8
        ld e,a
        ld a,(f_rows)
        ld d,a
        mul d,e
        ex de,hl
        ld de,7
        add hl,de
.tgt:   ld (f_tgt),hl
        ld hl,fg_trap
        push hl
        ld hl,(f_hl)
        ld de,(f_de)
        ld bc,(f_bc)
        ld a,(f_k)
        add a,a
        add a,a
        ld e,a
        jp $8b18
fg_trap:
        push af
        push bc
        push de
        push hl
        ld hl,(f_tgt)
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret
; DE = strip address, f_w bytes, f_rows rows: those cover bytes cleared
fg_clear:
        ex de,hl
        ld bc,F_COV-$e500
        add hl,bc
        IFDEF ENHANCED
        nextreg $52,PLANE_PAGE  ; the plane under the cleared cover goes too
        ENDIF
        ld a,(f_rows)
        ld c,a
.row:   ld a,h
        cp high F_COV
        jr c,.nr
        cp high F_KIND
        jr nc,.nr
        push hl
        IFDEF ENHANCED
        push hl
        call cov_plane
        ex de,hl                ; DE = plane
        pop hl
        ENDIF
        ld a,(f_w)
        ld b,a
.b:     ld (hl),0
        inc hl
        IFDEF ENHANCED
        xor a
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ENDIF
        djnz .b
        pop hl
.nr:    ld de,32
        add hl,de
        dec c
        jr nz,.row
        IFDEF ENHANCED
        nextreg $52,10
        ENDIF
        ret

; ---- strip restore ($9899), a pace window: tiles still flagged become scenery again, then the
; game's LDIR at 28 MHz and the wait for its original time. Returns with the LDIR's registers.
restore:
        push af
        call hlib_pace_open
        ld hl,F_DIRTY
        ld c,0                  ; tile
.t:     ld a,(hl)
        or a
        jr z,.n
        ld (hl),0
        push hl
        call tile_cover
        call tile_zero
        pop hl
.n:     inc hl
        inc c
        ld a,c
        cp 60
        jr nz,.t
        pop af
        ld hl,$f600
        ld de,$e500
        ld bc,$0800
        ldir
        push af
        push bc
        push de
        push hl
        ld hl,3022              ; 43,076 T
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret

; C = tile 0-59 -> HL = cover address of its top-left byte, f_tx / f_ty set. Keeps BC.
tile_cover:
        push bc
        ld a,c
        ld b,0
.d:     cp 15
        jr c,.m
        sub 15
        inc b
        jr .d
.m:     ld (f_tx),a
        ld a,b
        ld (f_ty),a
        add a,a                 ; ty * 16 rows * 32 bytes = (2 ty) << 8
        add a,high F_COV
        ld h,a
        ld a,(f_tx)
        add a,a
        inc a                   ; column 1 + 2 tx
        ld l,a
        pop bc
        ret

; ---- whole reset (screen clears, the $82E9 rebuild): sprites are hidden by the caller ----
reset:  push af
        push bc
        push de
        push hl
        IFDEF ENHANCED
        nextreg $52,PLANE_PAGE  ; the plane is zero where the cover is: clear it under any cover
        ld hl,F_COV
        ld de,PLANE
.c:     ld a,(hl)
        or a
        jr z,.cn
        xor a
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        dec de
        dec de
        dec de
.cn:    inc de
        inc de
        inc de
        inc de
        inc hl
        ld a,h
        cp high F_KIND
        jr nz,.c
        nextreg $52,10
        ENDIF
        ld hl,F_COV
        ld de,F_COV+1
        ld bc,2047
        ld (hl),0
        ldir
        ld hl,F_DIRTY
        ld b,60
.d:     ld (hl),0
        inc hl
        djnz .d
        xor a
        ld (f_gused),a
        ld (f_cur_on),a
        nextreg $51,LUT_PAGE    ; the helicopters' patterns may have gone to the boss tiles
        ld (GROUPS+27*G_SIZE),a
        ld (GROUPS+28*G_SIZE),a
        ld (GROUPS+29*G_SIZE),a
        ld (GROUPS+30*G_SIZE),a
        nextreg $51,$ff
        push ix
        ld ix,F_OBJ
        ld b,N_OBJ
        ld de,OBJ_SIZE
.o:     xor a
        ld (ix+0),a             ; not visible
        ld (ix+8),a             ; no graphic
        ld (ix+9),a
        ld (ix+10),a
        ld (ix+11),a            ; no sprites shown
        add ix,de
        djnz .o
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the strip copy window ----
; present_open: before the game's copy. Latches the speed, 28 MHz, opens the window.
present_open:
        push af
        push bc
        push de
        push hl
        ld a,(fig_speed)
        ld (f_speed),a
        ld a,3
        ld (fig_speed),a        ; the copy runs at 28 MHz
        call hlib_pace_open
        pop hl
        pop de
        pop bc
        pop af
        ret

; present_close: after the copy and the boss tiles: the grid, the direct figures under the strip,
; then the wait for the original copy's time less the debt. A = boss tiles in use.
present_close:
        push af
        push bc
        push de
        push hl
        push ix
        ld (f_bused),a
        call grid
        ld a,8                  ; the copy wrote x 8-247, y 56-119
        ld (f_bx),a
        ld a,56
        ld (f_by),a
        ld a,240
        ld (f_bw),a
        ld a,64
        ld (f_bh),a
        nextreg $51,LUT_PAGE
        call hide_box
        nextreg $51,$ff
        ld hl,T_COPY
        ld a,(f_speed)
        call hlib_pace_wait
        ld a,(f_speed)
        ld (fig_speed),a        ; fig_call returns at the game's own speed
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; grid: the tiles flagged since the restore with any cover become sprites SLOT_GRID + boss tiles on.
; The cover is read once: each tile's bytes and flag are cleared as it goes (the next composition
; starts with a strip restore; the restore hook clears any tile still flagged).
grid:   ld a,(f_bused)
        ld b,a
        add a,SLOT_GRID
        ld (f_gfirst),a
        ld a,48
        sub b
        jr nc,.m
        xor a
.m:     cp GRID_MAX
        jr c,.mx
        ld a,GRID_MAX
.mx:    ld (f_max),a
        IFDEF ENHANCED
        nextreg $51,30          ; boss 5's tiles 32-35 sit in patterns 35-38: the grid stops at 34
        ld a,($2000+st_loaded)
        cp 5
        jr nz,.cap
        ld a,(f_max)
        cp 29
        jr c,.cap
        ld a,29
        ld (f_max),a
.cap:
        ENDIF
        xor a
        ld (f_n),a
        nextreg $51,LUT_PAGE
        ld c,0
.t:     ld hl,F_DIRTY
        ld b,0
        add hl,bc
        ld a,(hl)
        or a
        jp z,.next
        IFDEF ENHANCED
        and 2                   ; the level's vehicle drew here: palette 12
        ld a,PAL_STRIP
        jr z,.pa
        ld a,PAL_B
.pa:    ld (f_pflag),a
        ENDIF
        ld (hl),0
        push bc
        call tile_cover         ; HL = cover of the first byte
        push hl
        ld b,16                 ; any cover left?
        ld de,31
        xor a
.scan:  or (hl)
        inc hl
        or (hl)
        add hl,de
        djnz .scan
        pop hl
        or a
        jr z,.skip
        ld a,(f_max)
        ld b,a
        ld a,(f_n)
        cp b
        jr c,.room
        ld a,(f_over)
        inc a
        ld (f_over),a
        call tile_zero
        jr .skip
.room:  add a,P_GRID
        rrca
        ld bc,$303b
        out (c),a
        call grid_tile
        ld a,(f_gfirst)
        ld b,a
        ld a,(f_n)
        add a,b
        nextreg $34,a
        ld a,(f_tx)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,8+32
        nextreg $35,a
        IFDEF ENHANCED
        ld a,(f_pflag)
        ELSE
        ld a,PAL_STRIP
        ENDIF
        adc a,0                 ; x bit 8
        nextreg $37,a
        ld a,(f_ty)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,56+32
        nextreg $36,a
        ld a,(f_n)
        add a,P_GRID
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
        ld hl,f_n
        inc (hl)
.skip:  pop bc
.next:  inc c
        ld a,c
        cp 60
        jp nz,.t
        nextreg $51,$ff
        ld a,(f_n)
        or a
        jr z,.none
        nextreg $15,1
.none:  ; hide the grid sprites of the last publish beyond this one
        ld a,(f_gused)
        ld b,a
        ld a,(f_n)
        ld (f_gused),a
        ld c,a
        ld a,b
        sub c
        ret c
        ret z
        ld b,a
        ld a,(f_gfirst)
        add a,c
.h:     nextreg $34,a
        nextreg $38,0
        inc a
        djnz .h
        ret

; HL = cover address of a tile's first byte: its 16 x 2 bytes cleared.
tile_zero:
        IFDEF ENHANCED
        push hl                 ; and its plane, 16 x 8 bytes
        call cov_plane
        nextreg $52,PLANE_PAGE
        ld b,16
        ld de,120
.p:     xor a
        REPT 8
        ld (hl),a
        inc hl
        ENDR
        add hl,de
        djnz .p
        nextreg $52,10
        pop hl
        ENDIF
        ld b,16
        ld de,31
.r:     ld (hl),0
        inc hl
        ld (hl),0
        add hl,de
        djnz .r
        ret
        IFDEF ENHANCED
; HL = cover address -> HL = its plane address at slot 2. DE lost.
cov_plane:
        ld de,-F_COV
        add hl,de
        add hl,hl
        add hl,hl
        ld de,PLANE
        add hl,de
        ret
        ENDIF

; ---- direct figures ----
; IX = object; DE = screen address; HL = graphic; A = its pattern group; f_w, f_rows, f_fmt set: show it.
; Formats: 0 XOR bytes, 1 AND bytes, 2 opaque bytes, 3 (mask, image) pairs; serpentine rows.
; A group's patterns are made once (the level's helicopters again after each reset).
obj_show:
        ld (f_grp),a
        ld (f_gfx),hl
        ld (f_scr),de
        call scr_xy             ; f_x, f_y
        ld a,(f_x)
        ld (ix+4),a
        ld a,(f_y)
        ld (ix+5),a
        ld a,(f_w)
        ld (ix+6),a
        ld a,(f_rows)
        ld (ix+7),a
        ld (ix+8),l
        ld (ix+9),h
        ld a,(f_w)              ; tiles across: (w * 8 + 15) / 16
        inc a
        srl a
        ld (f_tw),a
        ld a,(f_rows)
        add a,15
        rrca
        rrca
        rrca
        rrca
        and 15
        ld (f_th),a
        nextreg $51,LUT_PAGE
        ld a,(f_grp)
        ld e,a
        ld d,G_SIZE
        mul d,e
        ld hl,GROUPS
        add hl,de
        ld a,(hl)
        inc hl
        ld (f_plist),hl
        or a
        jr nz,.place
        dec hl
        ld (hl),1
        IFDEF ENHANCED
        ld a,(f_grp)            ; the helicopters: their painted patterns when the graphic is the expected one
        cp 27
        jr c,.gen
        call heli_paint
        jr nc,.made
.gen:
        ENDIF
        call decode
        call gen_tiles
.made:  ld a,(f_grp)
        cp 27                   ; the helicopters use the boss tiles' patterns: those reload
        jr c,.place
        nextreg $51,30
        xor a
        ld ($2000+st_loaded),a
        nextreg $51,LUT_PAGE
.place: ld (ix+0),1
        nextreg $15,1
        xor a
        ld (f_ty),a
        ld c,0                  ; tile
.ty:    xor a
        ld (f_tx),a
.tx:    ld a,(ix+1)
        add a,c
        nextreg $34,a
        ld a,(f_tx)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(f_x)
        add a,b
        ld l,a
        ld a,0
        adc a,0
        ld h,a
        ld de,32
        add hl,de
        ld a,l
        nextreg $35,a
        ld a,h
        and 1
        or (ix+3)
        nextreg $37,a
        ld a,(f_ty)
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(f_y)
        add a,b
        add a,32
        nextreg $36,a
        ld hl,(f_plist)
        ld a,c
        add hl,a
        ld b,(hl)               ; the tile's pattern
        ld a,b
        srl a
        or $c0
        nextreg $38,a
        ld a,b
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        inc c
        ld a,(f_tx)
        inc a
        ld (f_tx),a
        ld b,a
        ld a,(f_tw)
        cp b
        jr nz,.tx
        ld a,(f_ty)
        inc a
        ld (f_ty),a
        ld b,a
        ld a,(f_th)
        cp b
        jr nz,.ty
        nextreg $51,$ff
        ; hide the object's sprites beyond these
        ld a,(ix+11)
        ld (ix+11),c
        sub c
        ret c
        ret z
        ld b,a
        ld a,(ix+1)
        add a,c
.h:     nextreg $34,a
        nextreg $38,0
        inc a
        djnz .h
        ret

; IX = object, DE = screen address, HL = graphic, A = group: an XOR draw. The same graphic again at
; the same place cancels it; anything else shows it.
obj_xor:
        ld (f_grp),a
        ld a,(ix+0)
        or a
        jr z,.show
        ld a,(ix+8)
        cp l
        jr nz,.show
        ld a,(ix+9)
        cp h
        jr nz,.show
        call scr_xy_de
        ld a,(f_x)
        cp (ix+4)
        jr nz,.show
        ld a,(f_y)
        cp (ix+5)
        jr nz,.show
        jp obj_hide              ; page 33 (group_of left it in slot 1)
.show:  ld a,(f_grp)
        jp obj_show

; DE = screen address -> f_x, f_y. Keeps BC, DE, HL.
scr_xy_de:
scr_xy: ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld (f_x),a
        ld a,d
        and 7
        push bc
        ld b,a
        ld a,e
        rrca
        rrca
        and $38
        or b
        ld b,a
        ld a,d
        add a,a
        add a,a
        add a,a
        and $c0
        or b
        pop bc
        ld (f_y),a
        ret

; HL = screen address of a restored rectangle, C = width (bytes), B = rows: hide what it meets.
hide_rect:
        push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ex de,hl
        call scr_xy
        ld a,(f_x)
        ld (f_bx),a
        ld a,(f_y)
        ld (f_by),a
        ld a,c
        add a,a
        add a,a
        add a,a
        ld (f_bw),a
        ld a,b
        ld (f_bh),a
        nextreg $51,LUT_PAGE
        call hide_box
        nextreg $51,$ff
        call debt_close
        ld a,12
        call debt_k
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; HL = graphic, DE -> (dw graphic, db group) list ending in dw 0: A = its group, NC; carry if none.
; Keeps HL; BC, DE lost. Leaves page 33 at slot 1 (obj_show maps the ROM back).
group_of:
        nextreg $51,LUT_PAGE
.l:     ld a,(de)
        ld c,a
        inc de
        ld a,(de)
        ld b,a
        inc de
        or c
        scf
        ret z
        ld a,(de)
        inc de
        push af
        ld a,l
        cp c
        jr nz,.n
        ld a,h
        cp b
        jr nz,.n
        pop af
        or a
        ret
.n:     pop af
        jr .l
; a draw of a graphic with no group stays on the ULA (counted)
no_group:
        ld hl,f_nogrp
        inc (hl)
        nextreg $51,LUT_PAGE
        call obj_hide
        nextreg $51,$ff
        ret
; the graphic -> group lists live in page 33 (nexclash/cabal.py lut_page), read at slot 1
TABS       EQU $3e00
pick_tab   EQU TABS+0
cur_tab    EQU TABS+$20
xobj_tab   EQU TABS+$30
heli_tab   EQU TABS+$40
shot_tab   EQU TABS+$50
blast_tab  EQU TABS+$80
spec_rgb   EQU TABS+$a0

; object entry points: IX = object, f_w, f_rows, f_fmt; DE screen, HL graphic. Keep everything.
        MACRO DIRECT m_lab, m_obj, m_wid, m_row, m_fmt, m_xor, m_tab, m_k
m_lab:  push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ld ix,F_OBJ+m_obj*OBJ_SIZE
        ld a,m_wid
        ld (f_w),a
        ld a,m_row
        ld (f_rows),a
        ld a,m_fmt
        ld (f_fmt),a
        push de
        ld de,m_tab
        call group_of
        pop de
        jr c,.no
        IF m_xor
        call obj_xor
        ELSE
        call obj_show
        ENDIF
        jr .out
.no:    call no_group
.out:   nextreg $51,$ff         ; slot 1 back to the ROM before any return through it
        call debt_close
        IF m_k
        ld a,m_k
        call debt_k
        ENDIF
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM
        DIRECT pick, O_PICK, 3, 16, 1, 0, pick_tab, 0
        DIRECT cur, O_CUR, 2, 16, 2, 0, cur_tab, 10
        DIRECT xobj, O_XOBJ, 5, 24, 0, 1, xobj_tab, 0

; $87AA: IX = the projectile ($5B2A + 8 n), DE screen, HL graphic, B = row pairs (8: thrown, 2: bullet).
shot:   push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ld a,b
        add a,a
        ld (f_rows),a
        push hl
        push ix
        pop hl
        ld bc,-$5b2a
        add hl,bc
        ld a,h
        or a
        jr nz,.bad
        ld a,l
        and 7
        jr nz,.bad
        ld a,l
        rrca
        rrca
        rrca
        cp 12
        jr nc,.bad
        ld e,a
        ld d,OBJ_SIZE
        mul d,e
        ld ix,F_OBJ
        add ix,de
        pop hl                  ; the graphic
        ld a,(f_rows)
        cp 16
        ld a,$50                ; bullets: palette 5
        jr nz,.p
        ld a,$80                ; thrown grenades: palette 8
.p:     ld (ix+3),a
        ld a,2
        ld (f_w),a
        xor a
        ld (f_fmt),a
        ld de,shot_tab
        call group_of
        push af
        ld de,6                 ; the saved DE (below the group, the saved HL and IX)
        ex de,hl
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ex de,hl                ; DE = screen, HL = graphic
        pop af
        jr c,.no
        call obj_xor
        jr .out
.no:    call no_group
        jr .out
.bad:   pop hl
.out:   nextreg $51,$ff         ; slot 1 back to the ROM before any return through it
        call debt_close
        ld a,10
        call debt_k
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        push af                 ; XOR_ENTRY would pass it through: the loop at 28 MHz in a window
        push bc
        push hl
        ld a,2
        call xor_plain
        pop hl
        pop bc
        jr c,.native
        pop af
        push hl
        ld hl,$87ae
        ld (f_loop),hl
        ld a,11
        ld (f_k),a
        pop hl
        jp xor_win
.native:
        pop af
        ret

; $A735: the explosion slot from the caller's return ($A69F, $A6D6, $A70D); B = row pairs.
blast:  push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ld a,b
        add a,a
        ld (f_rows),a
        ld hl,14                ; five saved words, fig_call's and the stub's returns: the game's
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld c,0
        ld de,$a69f
        or a
        sbc hl,de
        jr z,.s
        inc c
        ld de,$a6d6-$a69f
        or a
        sbc hl,de
        jr z,.s
        inc c
        ld de,$a70d-$a6d6
        or a
        sbc hl,de
        jp nz,.out
.s:     ld a,c
        add a,O_BLAST
        ld e,a
        ld d,OBJ_SIZE
        mul d,e
        ld ix,F_OBJ
        add ix,de
        ld a,4
        ld (f_w),a
        xor a
        ld (f_fmt),a
        ld hl,2
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; the saved HL: the graphic
        ld de,blast_tab
        call group_of
        jr c,.no
        ld b,a
        ld a,(f_rows)
        cp 32
        ld a,b
        jr z,.g
        add a,5                 ; 24 rows: the short variant's group
.g:     push af
        ld hl,6                 ; the group, IX, then the saved HL and DE
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; the saved DE: the screen
        ld hl,4
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; the saved HL: the graphic
        pop af
        call obj_xor
        jr .out
.no:    call no_group
.out:   nextreg $51,$ff         ; slot 1 back to the ROM before any return through it
        call debt_close
        ld a,10
        call debt_k
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        push af                 ; XOR_ENTRY would pass it through: the loop at 28 MHz in a window
        push bc
        push hl
        ld a,4
        call xor_plain
        pop hl
        pop bc
        jr c,.native
        pop af
        push hl
        ld hl,$a739
        ld (f_loop),hl
        ld a,20
        ld (f_k),a
        pop hl
        jp xor_win
.native:
        pop af
        ret

; A window around a game routine the caller runs itself at 28 MHz (the player's draw): win_open keeps
; 28 MHz on return, win_player waits for the draw's original time (about 8,000 T with contention) and
; gives the caller its own speed back. Every register is kept.
win_open:
        push af
        push bc
        push de
        push hl
        ld a,33                 ; the erase just before ($8E96, about 470 T at 3.5 MHz)
        call debt_k
        ld a,(fig_speed)
        ld (f_wspeed),a
        ld a,3
        ld (fig_speed),a
        call hlib_pace_open
        pop hl
        pop de
        pop bc
        pop af
        ret
win_player:
        push af
        push bc
        push de
        push hl
        ld hl,489               ; 6,970 T measured in JNext (boss 1; street 6,670)
        ld a,(f_wspeed)
        call hlib_pace_wait
        ld a,(f_wspeed)
        ld (fig_speed),a
        pop hl
        pop de
        pop bc
        pop af
        ret

; The 32 x 40 restore ($8E1C) after its CALL $9999 at $8E20: the direct figures under it go, then the
; game's copy runs at 28 MHz (its RET at $8E5E patched to rect_trap meanwhile) in a window of about
; 5,700 T; fig_call returns through ret2_rom to the routine's caller.
rect_win:
        ld (f_hl),hl
        ld (f_de),de
        ld (f_bc),bc
        ld bc,$2804
        call hide_rect
        ld hl,2
        add hl,sp
        ld (hl),low ret2_rom
        inc hl
        ld (hl),high ret2_rom
        call hlib_pace_open
        ld hl,$8e5e
        ld a,(hl)
        ld (f_save),a
        ld (hl),$c3
        inc hl
        ld a,(hl)
        ld (f_save+1),a
        ld (hl),low rect_trap
        inc hl
        ld a,(hl)
        ld (f_save+2),a
        ld (hl),high rect_trap
        ld hl,(f_hl)
        ld de,(f_de)
        ld bc,(f_bc)
        jp $8e23
rect_trap:
        push af
        push bc
        push de
        push hl
        ld hl,$8e5e
        ld a,(f_save)
        ld (hl),a
        inc hl
        ld a,(f_save+1)
        ld (hl),a
        inc hl
        ld a,(f_save+2)
        ld (hl),a
        ld hl,420               ; 5,600-6,300 T measured in JNext
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret

; boss 1's restore of the helicopter's 64 x 24 ($B3C6, DE = position): its sprites go, then the game's
; routine at 28 MHz in a window (about 5,200 T with contention); its RET comes back here.
rheli_full:
        ld (f_de),de
        ld (f_bc),bc
        call hlib_pace_open
        ld de,(f_de)
        ld bc,(f_bc)
        call $9999              ; the routine's first instruction
        push af
        push bc
        push de
        push hl
        ld bc,$1808
        call hide_rect
        pop hl
        pop de
        pop bc
        pop af
        ld (f_hl),hl
        ld hl,.back
        push hl
        ld hl,(f_hl)
        jp $b3c9
.back:  push af
        push bc
        push de
        push hl
        ld hl,365
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret

; boss 1: the game's helicopter routine ($B377) at 28 MHz inside a window of its original time; its
; RET comes back through heli_trap (ROM). The sprite hook at $B393 runs inside (its time is the window's).
heli_full:
        ld a,(fig_speed)
        ld (f_hspeed),a
        ld a,1
        ld (f_inwin),a
        call hlib_pace_open
        ld (f_sp),sp
        ld hl,heli_trap
        push hl
        ld a,($b388)
        jp $b37a
heli_after:
        push af
        push bc
        push de
        push hl
        xor a
        ld (f_inwin),a
        ld hl,900               ; about 13,000 T with the ULA's contention
        ld a,(f_hspeed)
        call hlib_pace_wait
        ld a,(f_hspeed)
        ld (fig_speed),a
        pop hl
        pop de
        pop bc
        pop af
        ret

; Carry clear when no boss tile is shown: the XOR then needs nothing from XOR_ENTRY. Its other job, the
; player's repair copies (round 5), is not needed now that shots and explosions are sprites drawn over the
; player: they cover exactly the pixels the XOR changed. AF lost.
xor_plain:
        nextreg $51,30
        ld a,($2000+st_vis)
        nextreg $51,$ff
        or a
        ret z
        scf
        ret

; jp here with the site's HL, DE, BC and the stack as at the hook's entry (fig_call's return, the stub's
; return): the game's XOR loop (f_loop) runs at 28 MHz, its LD SP,($8F22) / RET come to xor_trap; the
; wait is f_k sixteenths a row pair; fig_call then returns to a ROM RET, back to the game's caller.
xor_win:
        ld (f_hl),hl
        ld (f_de),de
        ld (f_bc),bc
        ld hl,4
        add hl,sp
        ld (f_s0),hl             ; the game's SP at the site
        ld hl,2
        add hl,sp
        ld (hl),low ret_rom
        inc hl
        ld (hl),high ret_rom
        call hlib_pace_open
        ld hl,xor_trap
        push hl
        ld ($8f22),sp
        ld hl,(f_loop)
        ld (.go+1),hl
        ld hl,(f_hl)
        ld de,(f_de)
        ld bc,(f_bc)
.go:    jp 0
xor_trap:
        push af
        push bc
        push de
        push hl
        ld hl,(f_s0)
        ld ($8f22),hl
        ld a,(f_bc+1)
        ld e,a
        ld a,(f_k)
        ld d,a
        mul d,e
        ex de,hl
        ld de,3                 ; JNext: 2 x 8 rows 1,260-1,310 T, 4 x 32 rows 4,720 T
        add hl,de
        ld a,(fig_speed)
        call hlib_pace_wait
        pop hl
        pop de
        pop bc
        pop af
        ret

; boss 1 helicopter: after CALL $9999 at $B393, HL = screen address, the graphic under our return.
heli:   push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ex de,hl                ; DE = screen
        ld hl,16                ; five saved words, fig_call's, the stub's and the game's returns
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; the graphic pushed at $B392
        ld ix,F_OBJ+O_HELI*OBJ_SIZE
        ld a,8
        ld (f_w),a
        ld a,24
        ld (f_rows),a
        ld a,3
        ld (f_fmt),a
        push de
        ld de,heli_tab
        call group_of
        pop de
        jr c,.no
        call obj_show
        jr .out
.no:    call no_group
.out:   nextreg $51,$ff
        ld a,(f_inwin)          ; inside the helicopter window: its time is the window's
        or a
        call z,debt_close
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; ---- the cursor's colour: JP from $8F73. The four attributes are saved as the original saves them but
; keep their colour; $8BCF reads the cursor colour through cur_read. The sprite palette shows it.
cursattr:
        push bc
        ld hl,($ff03)
        srl h
        srl h
        srl h
        srl l
        srl l
        srl l
        ld a,h
        and 7
        rrca
        rrca
        rrca
        or l
        ld l,a
        ld a,h
        rra
        rra
        rra
        and 3
        or $58
        ld h,a
        ld (f_cur_at),hl
        ld de,$8f25
        ld a,(hl)
        ld (de),a
        ld (f_saved),a
        inc de
        inc l
        ld a,(hl)
        ld (de),a
        ld (f_saved+1),a
        inc de
        ld a,l
        add a,$1f
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ld (de),a
        ld (f_saved+2),a
        inc de
        inc l
        ld a,(hl)
        ld (de),a
        ld (f_saved+3),a
        ld a,($8f62)
        ld (f_cur_col),a
        ld a,1
        ld (f_cur_on),a
        ; sprite palette offset 2, index 2: the attribute's ink with its brightness
        ld a,(f_cur_col)
        ld b,a
        and 7
        bit 6,b
        jr z,.nb
        or 8
.nb:    add a,a
        ld e,a
        ld d,0
        ld hl,spec_rgb
        add hl,de
        nextreg $51,LUT_PAGE
        nextreg $43,$20
        nextreg $40,$22
        ld a,(hl)
        nextreg $44,a
        inc hl
        ld a,(hl)
        nextreg $44,a
        nextreg $51,$ff
        ld a,($ff2e)            ; the original's own tail: the next colour
        rra
        and $0f
        ld e,a
        ld d,$00
        pop bc
        ld hl,$8f63
        add hl,de
        ld a,(hl)
        ld ($8f62),a
        ret

; JP from $8F29: the saved attributes go back, the cursor colour is over.
uncursattr:
        push af
        xor a
        ld (f_cur_on),a
        pop af
        ret

; CALL from $8BCF (LD A,(HL) / AND $3F): A = the attribute the original reads there, AND $3F.
cur_read:
        ld a,(f_cur_on)
        or a
        jr z,.phys
        push de
        push bc
        ld de,(f_cur_at)
        ld b,0
        ld a,l
        sub e
        ld c,a
        ld a,h
        sbc a,d
        jr nz,.no               ; not in the cells' two rows
        ld a,c
        cp 2
        jr c,.cell
        sub 32
        cp 2
        jr nc,.no
        add a,2
.cell:  ld c,a                  ; cell 0-3
        push hl
        ld hl,f_saved
        add hl,bc
        ld a,(hl)
        pop hl
        cp (hl)                 ; written since the colouring: the original reads that value
        jr nz,.no
        ld a,(f_cur_col)
        pop bc
        pop de
        and $3f
        ret
.no:    pop bc
        pop de
.phys:  ld a,(hl)
        and $3f
        ret

; debt_k: A = sixteenths of a line the hook's companion code (round 5's page 28 / 30 bodies, run at the
; game's speed) spends: into the debt the windows repay. Keeps every register.
debt_k: push af
        push de
        push hl
        ld l,a
        ld h,0
        call hlib_debt_add
        pop hl
        pop de
        pop af
        ret
debt_open:
        push af
        push bc
        push de
        push hl
        call hlib_debt_open
        pop hl
        pop de
        pop bc
        pop af
        ret
debt_close:
        push af
        push bc
        push de
        push hl
        xor a
        call hlib_debt_close
        pop hl
        pop de
        pop bc
        pop af
        ret

        IFDEF ENHANCED
; ---- Enhanced: the colour plane (page 25 at slot 2) ----
; plane_plot, after plot_body: f_hl source pairs, f_de strip address, f_rp row pairs, f_w, f_kind,
; f_flash. A frame in the kind's E_DIR list has a table (four new-pen bytes a pair, zero where the
; pair covers nothing); another frame, or the vehicle flash, takes the kind's lookup in page 33.
; Each new pen replaces the plane's (E_KEEP keeps the rest), as the masked draw replaces its bits.
plane_plot:
        push ix
        ld hl,(f_de)
        call strip_plane
        push hl
        ld a,(f_rp)
        ld (f_n),a
        ld a,(f_flash)
        or a
        jr nz,.lut
        ld hl,(f_hl)
        ld a,(f_kind)
        call dir_find           ; NC: A = page, DE = table at slot 1
        jr c,.lut
        nextreg $51,a
        pop hl
        nextreg $52,PLANE_PAGE
        call walk_t
        jr .done
.lut:   ld hl,(f_hl)
        ld (f_psrc),hl
        nextreg $51,LUT_PAGE
        pop hl
        nextreg $52,PLANE_PAGE
        call walk_l
.done:  nextreg $52,10
        nextreg $51,$ff
        pop ix
        ret

; plane_stamp, after stamp33 (boss 2): the hull's AND (a table: its pens where it clears bits) or a
; firing port's XOR (its pens where the XOR sets a bit, black where it clears one). An unknown graphic
; leaves the plane alone.
plane_stamp:
        push af
        push bc
        push de
        push hl
        push ix
        ld hl,(f_sst)
        call strip_plane
        push hl
        ld a,(f_rows)
        srl a
        ld (f_n),a
        ld hl,(f_gfx)
        ld (f_psrc),hl
        ld a,($b417)
        cp $ae
        ld a,K_PORT
        jr z,.k
        ld a,K_HULL
.k:     ld (f_kind),a
        call dir_find
        pop hl
        jr c,.out
        nextreg $51,a
        nextreg $52,PLANE_PAGE
        ld a,(f_kind)
        cp K_PORT
        jr z,.p
        call walk_t
        jr .done
.p:     ld (f_tp),de
        call walk_p
.done:  nextreg $52,10
        nextreg $51,$ff
.out:   pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; HL = strip address -> HL = its plane address. DE lost.
strip_plane:
        ld de,F_COV-$e500
        add hl,de
        jp cov_plane

; A = kind, HL = graphic -> NC: A = the table's page, DE = the table at slot 1; carry: not listed.
dir_find:
        add a,a
        ld e,a
        ld d,0
        ld ix,E_DIRK
        add ix,de
        ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        push de
        pop ix
.l:     ld a,(ix+0)
        or (ix+1)
        scf
        ret z
        ld a,(ix+0)
        cp l
        jr nz,.n
        ld a,(ix+1)
        cp h
        jr nz,.n
        ld l,(ix+3)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,$20
        ld h,a
        ex de,hl
        ld a,(ix+2)
        or a
        ret
.n:     ld de,4
        add ix,de
        jr .l

; The serpentine walk of a draw over the plane (HL): even rows forward, odd rows back from their last
; byte, f_n row pairs of f_w bytes; m_one does one byte and leaves HL 4 on.
        MACRO WALK m_lab, m_one
m_lab:  ld b,high E_KEEP
.pair:  ld a,(f_w)
        ld ixl,a
.e:     call m_one
        dec ixl
        jr nz,.e
        ld a,124
        add hl,a
        ld a,(f_w)
        ld ixl,a
.o:     call m_one
        ld a,l
        sub 8
        ld l,a
        jr nc,.k
        dec h
.k:     dec ixl
        jr nz,.o
        ld a,132
        add hl,a
        ld a,(f_n)
        dec a
        ld (f_n),a
        jr nz,.pair
        ret
        ENDM
        WALK walk_t, pl_tbyte
        WALK walk_l, pl_lbyte
        WALK walk_p, pl_pbyte

; One byte from a table: DE = four new-pen bytes, HL = plane, B = high E_KEEP. HL and DE 4 on.
pl_tbyte:
        ld a,h
        sub high PLANE
        cp $20
        jr nc,.skip
        REPT 4
        ld a,(de)
        inc de
        ld c,a
        ld a,(bc)
        and (hl)
        or c
        ld (hl),a
        inc hl
        ENDR
        ret
.skip:  ld a,4
        add de,a
        add hl,a
        ret

        ENDIF

        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"
fig_code_end:
        IFDEF ENHANCED
        ASSERT fig_code_end <= F_COV
        ELSE
        ASSERT fig_code_end <= F_VARS
        ENDIF
        BLOCK F_OBJ-fig_code_end, 0
; objects: visible, first sprite, first pattern, palette, x, y, w, rows, graphic, cached rows, shown
fig_objects:
        db 0, 83, 46, $50, 0,0,0,0, 0,0,0, 0    ; shot 0
        db 0, 84, 47, $50, 0,0,0,0, 0,0,0, 0    ; shot 1
        db 0, 85, 48, $50, 0,0,0,0, 0,0,0, 0    ; shot 2
        db 0, 86, 49, $50, 0,0,0,0, 0,0,0, 0    ; shot 3
        db 0, 87, 50, $50, 0,0,0,0, 0,0,0, 0    ; shot 4
        db 0, 88, 51, $50, 0,0,0,0, 0,0,0, 0    ; shot 5
        db 0, 89, 52, $50, 0,0,0,0, 0,0,0, 0    ; shot 6
        db 0, 90, 53, $50, 0,0,0,0, 0,0,0, 0    ; shot 7
        db 0, 91, 54, $50, 0,0,0,0, 0,0,0, 0    ; shot 8
        db 0, 92, 55, $50, 0,0,0,0, 0,0,0, 0    ; shot 9
        db 0, 93, 56, $50, 0,0,0,0, 0,0,0, 0    ; shot 10
        db 0, 94, 57, $50, 0,0,0,0, 0,0,0, 0    ; shot 11
        db 0, 71, 58, $40, 0,0,0,0, 0,0,0, 0    ; explosion 0
        db 0, 75, 62, $40, 0,0,0,0, 0,0,0, 0    ; explosion 1
        db 0, 79, 66, $40, 0,0,0,0, 0,0,0, 0    ; explosion 2
        db 0, 69, 70, $30, 0,0,0,0, 0,0,0, 0      ; pickup
        db 0, 68, 72, $20, 0,0,0,0, 0,0,0, 0      ; cursor
        db 0, 62, 73, $60, 0,0,0,0, 0,0,0, 0      ; top-band helicopter
        db 0, 54, 79, $70, 0,0,0,0, 0,0,0, 0      ; boss 1
        ENT
fig_end:

; Page 33 code at $1200 (slot 1: $3200), run with page 33 in slot 1: the direct figures' decode and
; pattern generation, the grid's tile writer, object hiding, the boss 2 stamp (nexclash/cabal.py lut_page).
        ORG $7000
figx:
        DISP $3200
; f_gfx graphic, f_w, f_rows, f_fmt -> F_DEC rows of (cover, ink) pairs, row-major.
decode: ld hl,(f_gfx)
        ld de,F_DEC
        ld a,(f_rows)
        ld c,a
        ld b,0                  ; row index
.row:   push bc
        ; odd rows run right to left: start at the row's last pair
        ld a,(f_w)
        bit 0,b
        jr z,.even
        dec a
        add a,a
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_w)
        ld b,a
.bo:    call dec_one
        dec de
        dec de
        dec de
        dec de
        djnz .bo
        ; DE is one pair before the row start: to the next row's start
        ld a,(f_w)
        add a,a
        add a,2
        jr .adv
.even:  ld b,a
.be:    call dec_one
        djnz .be
        xor a
.adv:   add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        pop bc
        inc b
        dec c
        jr nz,.row
        ret
; one source item at HL -> (cover, ink) at DE, DE += 2
dec_one:
        ld a,(f_fmt)
        or a
        jr nz,.n0
        ld a,(hl)               ; XOR: the set bits
        inc hl
        ld (de),a
        inc de
        ld (de),a
        inc de
        ret
.n0:    dec a
        jr nz,.n1
        ld a,(hl)               ; AND: the cleared bits, in the figure's colour
        cpl
        inc hl
        ld (de),a
        inc de
        ld (de),a
        inc de
        ret
.n1:    dec a
        jr nz,.n2
        ld a,$ff                ; opaque
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ret
.n2:    ld a,(hl)               ; mask, image
        cpl
        inc hl
        or (hl)
        ld (de),a
        inc de
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ret

; F_DEC (f_w bytes x f_rows) -> the object's patterns from (ix+2), f_tw x f_th tiles.
gen_tiles:
        xor a
        ld (f_t),a
        ld (f_ty),a
.ty:    xor a
        ld (f_tx),a
.tx:    ld hl,(f_plist)
        ld a,(f_t)
        add hl,a
        ld a,(hl)
        rrca
        ld bc,$303b
        out (c),a
        ld c,0                  ; row in tile
.r:     ld a,(f_ty)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,c                 ; row
        ld b,a
        ld a,(f_rows)
        cp b
        jr z,.blank
        jr c,.blank
        ; pair (row, 2 tx) at F_DEC + (row * w + 2 tx) * 2
        ld e,b
        ld a,(f_w)
        ld d,a
        mul d,e
        ld a,(f_tx)
        add a,a
        add de,a
        ex de,hl
        add hl,hl
        ld de,F_DEC
        add hl,de
        ld a,(f_tx)
        add a,a
        ld b,a                  ; column of the first byte
        ld a,(f_w)
        sub b
        ld b,a                  ; bytes left in the row (1 or more)
        ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push hl
        ld h,$20
        call emit
        pop hl
        dec b
        jr z,.half
        ld d,(hl)
        inc hl
        ld e,(hl)
        ld h,$20
        call emit
        jr .nr
.half:  xor a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        jr .nr
.blank: xor a
        ld b,8
.bl:    out ($5b),a
        djnz .bl
.nr:    inc c
        ld a,c
        cp 16
        jr nz,.r
        ld hl,f_t
        inc (hl)
        ld a,(f_tx)
        inc a
        ld (f_tx),a
        ld b,a
        ld a,(f_tw)
        cp b
        jp nz,.tx
        ld a,(f_ty)
        inc a
        ld (f_ty),a
        ld b,a
        ld a,(f_th)
        cp b
        jp nz,.ty
        ret

; D = cover, E = ink, H = lookup page: four pixels pairs -> 4 pattern bytes. Keeps BC, DE.
emit:   ld a,e
        swapnib
        and $0f
        ld l,a
        ld a,d
        and $f0
        or l
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        dec h
        ld a,d
        swapnib
        and $f0
        ld l,a
        ld a,e
        and $0f
        or l
        ld l,a
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        ret

        IFDEF ENHANCED
; HL = cover address of a tile's first byte: its 16 rows of 8 plane bytes into the pattern port (the
; pens as drawn; zero where nothing covers), plane and cover cleared. The plane at slot 2.
grid_tile:
        push hl
        call cov_plane
        ex de,hl                ; DE = plane
        pop hl
        nextreg $52,PLANE_PAGE
        ld b,16
.r:     push bc
        ld (hl),0
        inc hl
        ld (hl),0
        ld bc,31
        add hl,bc
        ex de,hl
        ld bc,$085b
        otir
        xor a
        ld b,8
.z:     dec hl
        ld (hl),a
        djnz .z
        ld a,128
        add hl,a
        ex de,hl
        pop bc
        djnz .r
        nextreg $52,10
        ret

; The helicopters (groups 27-30): when the live graphic's byte sum is the build's, the painted patterns
; (page and offset in E_HELI) go to the group's patterns. Carry: not the expected graphic.
heli_paint:
        push ix                 ; the object
        ld a,(f_grp)
        sub 27
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld ix,E_HELI
        add ix,de
        ld a,(f_rows)           ; bytes: w x rows, twice for the (mask, image) format
        ld e,a
        ld a,(f_w)
        ld d,a
        mul d,e
        ld a,(f_fmt)
        cp 3
        jr nz,.n
        ex de,hl
        add hl,hl
        ex de,hl
.n:     ld hl,(f_gfx)
        ld bc,0
.s:     ld a,(hl)
        inc hl
        add a,c
        ld c,a
        jr nc,.c
        inc b
.c:     dec de
        ld a,d
        or e
        jr nz,.s
        ld a,(ix+0)
        cp c
        jr nz,.no
        ld a,(ix+1)
        cp b
        jr nz,.no
        ld a,(ix+2)
        nextreg $52,a
        ld l,(ix+3)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,high PLANE
        ld h,a                  ; the painted patterns at slot 2
        ld a,(f_tw)
        ld e,a
        ld a,(f_th)
        ld d,a
        mul d,e
        ld b,e                  ; tiles
        ld de,(f_plist)
.t:     push bc
        ld a,(de)
        inc de
        rrca
        ld bc,$303b
        out (c),a
        ld bc,$805b
        otir
        pop bc
        djnz .t
        nextreg $52,10
        pop ix
        or a
        ret
.no:    pop ix
        scf
        ret
        ELSE
; HL = cover address of a tile's first byte: 16 rows x 2 bytes into the pattern port, cover cleared.
grid_tile:
        ld b,16
.r:     push bc
        call grid_byte
        inc l
        call grid_byte
        ld bc,31
        add hl,bc
        pop bc
        djnz .r
        ret
grid_byte:
        ld a,(hl)               ; cover
        or a
        jr z,.zero
        ld (hl),0
        ld b,a
        set 3,h
        ld a,(hl)               ; kind
        res 3,h
        add a,a
        add a,$20
        ld d,a                  ; its lookup page at slot 1
        ld a,h
        add a,$e5-high F_COV
        ld h,a
        ld c,(hl)               ; the strip byte: ink
        ld a,h
        sub $e5-high F_COV
        ld h,a
        ld a,c
        swapnib
        and $0f
        ld e,a
        ld a,b
        and $f0
        or e
        ld e,a
        ld a,(de)
        out ($5b),a
        inc d
        ld a,(de)
        out ($5b),a
        dec d
        ld a,b
        swapnib
        and $f0
        ld e,a
        ld a,c
        and $0f
        or e
        ld e,a
        ld a,(de)
        out ($5b),a
        inc d
        ld a,(de)
        out ($5b),a
        ret
.zero:  out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        ret

        ENDIF

; IX = object: hide its sprites (page 33 in slot 1).
obj_hide:
        ld (ix+0),0
        ld a,(ix+11)
        or a
        ret z
        ld b,a
        ld (ix+11),0
        ld a,(ix+1)
.h:     nextreg $34,a
        nextreg $38,0
        inc a
        djnz .h
        ret

; f_bx, f_by, f_bw, f_bh: hide every visible object that meets the rectangle (page 33 in slot 1).
hide_box:
        ld ix,F_OBJ
        ld b,N_OBJ
.o:     push bc
        ld a,(ix+0)
        or a
        jr z,.n
        ; x overlap: (ox - bx) mod 256 < bw or (bx - ox) mod 256 < ow
        ld a,(ix+6)
        add a,a
        add a,a
        add a,a
        ld c,a                  ; object width in pixels
        ld a,(f_bx)
        ld b,a
        ld a,(ix+4)
        sub b
        ld b,a
        ld a,(f_bw)
        ld e,a
        ld a,b
        cp e
        jr c,.xin
        neg
        cp c
        jr nc,.n
.xin:   ld a,(f_by)
        ld b,a
        ld a,(ix+5)
        sub b
        ld b,a
        ld a,(f_bh)
        ld e,a
        ld a,b
        cp e
        jr c,.hit
        neg
        cp (ix+7)
        jr nc,.n
.hit:   call obj_hide
.n:     ld de,OBJ_SIZE
        add ix,de
        pop bc
        djnz .o
        ret

; boss 2 stamp: HL = graphic bytes, DE = (x, y), C = width, B = rows (page 33 in slot 1)
stamp33:
        push af
        push bc
        push de
        push hl
        push ix
        call debt_open
        ld a,c
        ld (f_w),a
        ld a,b
        and $fe
        ld (f_rows),a
        ld (f_gfx),hl
        ; strip address: $DE00 + y * 32 + x / 8 (as $9982)
        ld a,e
        rrca
        rrca
        rrca
        and 31
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add a,l
        ld l,a
        ld a,h
        add a,$de
        ld h,a
        ex de,hl
        IFDEF ENHANCED
        ld (f_sst),de           ; for plane_stamp
        ld a,K_HULL             ; no vehicle flag (op_flag reads the kind)
        ld (f_kind),a
        ENDIF
        push de
        call mark_dirty
        pop hl
        ld bc,F_COV-$e500
        add hl,bc
        ex de,hl                ; DE = cover
        ld hl,(f_gfx)
        ld a,($b417)
        cp $ae                  ; XOR: the firing ports claim their set bits
        ld c,K_PORT
        ld a,$00                ; NOP (keep the byte)
        jr z,.mode
        ld c,K_HULL
        ld a,$2f                ; CPL: the AND clears the hull's bits
.mode:  ld (.op),a
        ld a,(f_rows)
        ld (f_n),a
.row:   ld a,d
        cp high F_COV
        jr c,.skip
        cp high F_KIND
        jr nc,.skip
        ld a,(f_w)
        ld b,a
        ld a,(f_n)
        ld (f_t),a
.byte:  ld a,(hl)
.op:    cpl
        inc hl
        or a
        jr z,.nb
        ex de,hl
        or (hl)
        ld (hl),a
        IFNDEF ENHANCED
        set 3,h
        ld (hl),c
        res 3,h
        ENDIF
        ex de,hl
.nb:    ld a,(f_n)              ; the stamp counts rows down from an even total: odd = second of a pair
        rra
        jr c,.dn
        inc de
        jr .bn
.dn:    dec de
.bn:    djnz .byte
        jr .nrow
.skip:  ld a,(f_w)
        ld b,a
.sk:    inc hl
        ld a,(f_n)
        rra
        jr c,.skd
        inc de
        jr .skn
.skd:   dec de
.skn:   djnz .sk
.nrow:  ld a,(f_n)
        rra
        ld a,31
        jr nc,.add
        ld a,33
.add:   add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld a,(f_n)
        dec a
        ld (f_n),a
        jr nz,.row
        call debt_close
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

        IFDEF ENHANCED
; Page 33 (slot 1) parts of the plane walks: the lookup and firing-port bytes (their tables are here).
; One (mask, image) pair at f_src through the kind's page-33 lookup (cover, image nibbles -> pens).
pl_lbyte:
        push hl
        ld hl,(f_psrc)
        ld a,(hl)
        cpl
        ld c,a
        inc hl
        ld a,(f_flash)
        or a
        ld a,0
        jr nz,.f
        ld a,(hl)
.f:     inc hl
        ld (f_psrc),hl
        ld e,a                  ; image
        or c
        ld c,a                  ; cover
        ld a,(f_kind)
        add a,a
        add a,$20
        ld h,a
        ld a,e
        swapnib
        and $0f
        ld l,a
        ld a,c
        and $f0
        or l
        ld l,a
        ld a,(hl)
        ld (f_tmp),a
        inc h
        ld a,(hl)
        ld (f_tmp+1),a
        dec h
        ld a,c
        swapnib
        and $f0
        ld l,a
        ld a,e
        and $0f
        or l
        ld l,a
        ld a,(hl)
        ld (f_tmp+2),a
        inc h
        ld a,(hl)
        ld (f_tmp+3),a
        pop hl
        ld de,f_tmp
        jp pl_tbyte

; One firing-port byte (f_psrc) and its table (f_tp: its pens at the graphic's set bits): the strip
; byte before the XOR decides, pixel by pixel, the port's pen (set after the XOR) or black (cleared).
pl_pbyte:
        ld a,h
        sub high PLANE
        cp $20
        jr nc,.skip
        push hl
        ld de,-PLANE
        add hl,de
        srl h
        rr l
        srl h
        rr l
        ld de,$e500
        add hl,de
        ld a,(hl)
        ld hl,(f_psrc)
        xor (hl)
        ld c,(hl)
        inc hl
        ld (f_psrc),hl
        ld e,a
        and c
        ld d,a                  ; set by the XOR
        ld a,e
        cpl
        and c
        ld e,a                  ; cleared by the XOR
        ld hl,(f_tp)
        call pp_pair
        ld (f_tmp),a
        call pp_pair
        ld (f_tmp+1),a
        call pp_pair
        ld (f_tmp+2),a
        call pp_pair
        ld (f_tmp+3),a
        ld (f_tp),hl
        pop hl
        ld de,f_tmp
        jp pl_tbyte
.skip:  ld de,(f_psrc)
        inc de
        ld (f_psrc),de
        ld de,(f_tp)
        ld a,4
        add de,a
        ld (f_tp),de
        add hl,a
        ret
; D, E: the next pixel pair in their top bits (set, cleared) -> A = its new-pen byte; D, E, HL on.
pp_pair:
        xor a
        sla d
        jr nc,.a
        or $f0
.a:     sla d
        jr nc,.b
        or $0f
.b:     and (hl)
        inc hl
        ld c,a
        xor a
        sla e
        jr nc,.c
        or $10
.c:     sla e
        jr nc,.d
        or $01
.d:     or c
        ret
        ENDIF
figx_code_end:
        ASSERT figx_code_end <= $3800
        ENT
figx_end:

        IFNDEF ENHANCED                 ; asm/cabal_enhanced.asm saves its own
        SAVEBIN "cabal_rom.bin",rom,rom_end-rom
        SAVEBIN "cabal_setup.bin",setup,setup_end-setup
        SAVEBIN "cabal_strip.bin",strip,strip_end-strip
        SAVEBIN "cabal_p28.bin",p28,p28_end-p28
        SAVEBIN "cabal_fig.bin",fig,fig_end-fig
        SAVEBIN "cabal_figx.bin",figx,figx_end-figx
        ENDIF

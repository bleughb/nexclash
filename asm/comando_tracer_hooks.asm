; Comando Tracer. All game graphics come from the input snapshot.
        DEVICE ZXSPECTRUMNEXT
        ORG $e500
; Enter from game RAM; restore the original ROM mapping on every return.
g_actor:nextreg $51,21
        jp actor
g_dot:  nextreg $51,21
        jp dot
g_begin:nextreg $51,21
        jp begin
g_show: nextreg $51,21
        jp show
g_hide: push af
        ld a,h
        cp $40
        jr z,.low
        cp $58
        jr z,.low
        cp $59
        jr nz,.resume
.low:   ld a,l
        or a
        jr nz,.resume
        nextreg $15,0
        nextreg $62,0
        nextreg $69,0
        ld a,1
        ld ($e4ff),a
.resume:pop af
        ld d,h
        ld e,l
        inc de
        jp $deb1
g_panel_start: nextreg $51,21
        jp panel_start
exit_panel_start: nextreg $51,$ff
        ld hl,$e800
        ret
g_panel_reveal: nextreg $51,21
        jp panel_reveal
g_panel_hide: call $d5db
        jr panel_done
g_panel_add: call $d66e
panel_done: nextreg $51,21
        jp panel_refresh
exit_actor: nextreg $51,$ff
        jp $de14
exit_dot: nextreg $51,$ff
        jp $cc08
exit_begin: nextreg $51,$ff
        jp $b755
exit_show: nextreg $51,$ff
        ret
; Game over and a completed planet leave the draw loop and draw over the
; playfield themselves: show the native screen from here on, as the
; menu's screen clear does. The next show restarts the split.
g_over: call native_screen
        jp $c5f9
g_level:call native_screen
        jp $da96
native_screen:
        nextreg $15,0
        nextreg $62,0
        nextreg $69,0
        push af
        ld a,1
        ld ($e4ff),a
        pop af
        ret
        SAVEBIN "ct_gates.bin",$e500,$-$e500

        ORG $2000
HLIB_V_PACE EQU $2b00
HLIB_PACE_NL EQU 312
        DEFINE HLIB_PACE_LEAN
        MACRO ENTER_PRIVATE
        ld (saved_sp),sp
        ld sp,$2ffe
        push af
        push bc
        push de
        push hl
        nextreg $07,3
        ENDM
        MACRO LEAVE_PRIVATE
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(saved_sp)
        ENDM

begin:  ENTER_PRIVATE
        ld a,(ready)
        or a
        call z,initialise
        ld a,(panel_mode)
        or a
        call nz,reset_field
        call hlib_pace_open
        ; Budgets are in sixteenths of a scanline at the native speed.
        ; Five measured plot paths add their costs to this base. The
        ; hlib window includes the attribute copy and the slot publication.
        ld hl,478                 ; dispatcher and foreground budget
        ld (window),hl
        ld hl,queue
        ld (cursor),hl
        ld a,1
        ld (playing),a
        push iy
        call stars
        pop iy
        LEAVE_PRIVATE
        jp exit_begin

dot:    jp exit_dot
; The native interruptible plot is intact. Its ten row/column positions
; and first-star bit select the same pixels once the game itself executes DI.
stars:  ld iy,$cc54
        push ix
        ld a,(iy+0)
        and 7
        ld (starbit),a
        ld e,64
        ld b,10
.loop:  push bc
        push de
        ld h,(iy+0)
        ld l,e
        push hl
        call $de14
        call $de0a
        ld a,(hl)
        pop hl
        cp 7
        jr nz,.skip
        ld a,h
        and $f8
        ld c,a
        ld a,(starbit)
        or c
        ld h,a
        ld a,7
        ld (palette),a
        ld de,dot_part
        call draw
.skip:  inc iy
        pop de
        inc e
        inc e
        inc e
        inc e
        pop bc
        djnz .loop
        pop ix
        ret
starbit:db 0
actor:  ENTER_PRIVATE
        ld a,(playing)
        or a
        jr nz,.in_play
        call panel_capture
        jp .done
.in_play:push hl
        ld a,(ix+15)
        ld de,57                  ; negative type: four-row effect
        or a
        jp m,.cost
        ld de,63                  ; 2-byte plot
        cp 4
        jr c,.cost
        ld de,84                  ; narrow plot
        cp 7
        jr c,.cost
        ld de,190                 ; three-byte actor
        cp 13
        jr c,.cost
        ld de,330                 ; four-byte actor
.cost:  ld hl,(window)
        add hl,de
        ld (window),hl
        pop hl
        ; The game's byte plot rounds X down to the current byte.
        ld a,h
        and $f8
        ld h,a
        ; One native cell ink per moving object. Sample within the field
        ; at its anchor, so clipped side entries cannot select the border.
        push hl
        ld a,h
        cp 16
        jr nc,.left
        ld a,16
.left:  cp 224
        jr c,.right
        ld a,223
.right: ld h,a
        ld a,l
        cp 144
        jr c,.bottom
        ld l,143
.bottom:call $de14
        call $de0a
        ld a,(hl)
        ld c,a
        and 7
        bit 6,c
        jr z,.ink
        or 8
.ink:   ld (palette),a
        pop hl
        push hl
        ld l,(ix+9)
        ld h,(ix+10)
        ; Two bytes per 16-byte-aligned source in $8000..$bfff.
        ex de,hl
        ld b,4
        bsrl de,b
        ld a,d
        and 3
        ld d,a
        ex de,hl
        add hl,hl
        ld de,$3000
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ld a,d
        or a
        call nz,draw
.done:  ld a,(playing)
        or a
        jr nz,.turbo
        nextreg $07,0
.turbo: LEAVE_PRIVATE
        jp exit_actor

; H/L = native pixel X/Y, DE = count then (offset X,offset Y,pattern ID).
draw:   ld a,(de)
        or a
        ret z
        ld b,a
        ld (origin),hl
.part:  push bc
        inc de
        ld a,(de)
        ld c,a
        ld a,(origin+1)
        add a,c
        ld h,a
        inc de
        ld a,(de)
        ld c,a
        ld a,(origin)
        add a,c
        ld l,a
        inc de
        ld a,(de)
        push de
        call emit_visible
        pop de
        pop bc
        djnz .part
        ret

; A tile wholly outside the live field owns no visible sprite slot. For
; edge tiles inspect just the candidate rows/columns of the resident mask.
emit_visible:
        ld (piece_xy),hl
        ld (piece_id),a
        ld a,h
        cp 224
        ret nc
        cp 1
        ret c
        ld a,l
        cp 144
        ret nc
        cp 49
        ret c
        cp 64
        jr c,.edge
        cp 129
        jr nc,.edge
        ld a,h
        cp 16
        jr c,.edge
        cp 209
        jr c,.visible
.edge:  ld a,(piece_xy)
        cp 64
        jr c,.top
        cp 129
        ld e,15
        jr c,.limits
        neg
        add a,143
        ld e,a
        jr .limits
.top:   neg
        add a,80
        ld e,a
.limits:ld a,(piece_id)
        ld d,32
        ld c,e
        ld e,a
        mul d,e
        ex de,hl
        ld a,c
        add hl,a
        set 7,h
        nextreg $54,34
        ld a,(hl)
        nextreg $54,4
        cp $f0
        ret z
        ld c,a
        and 15
        ld h,a
        ld a,(piece_xy+1)
        add a,h
        cp 16
        ret c
        ld a,c
        swapnib
        and 15
        ld h,a
        ld a,(piece_xy+1)
        add a,h
        cp 224
        ret nc
.visible:
        ld a,(piece_id)
        call ensure_pattern
        ld b,a
        ld de,(piece_xy)
        ld hl,(cursor)
        ld a,d
        add a,32
        ld (hl),a
        inc hl
        ld a,e
        add a,32
        ld (hl),a
        inc hl
        ld a,(palette)
        swapnib
        ld (hl),a               ; field's right edge is X=223
        inc hl
        ld a,b
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,b
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (cursor),hl
        ret
piece_xy:dw 0
piece_id:db 0

show:   call $ca51
        ENTER_PRIVATE
        ; A write to bank 7 affects the scanned field immediately. Copy
        ; only where the beam will not reach the playfield during this pass.
        ld a,($e4ff)
        or a
        call z,wait_hidden         ; the first shadow copy is still offscreen
        nextreg $54,14
        ld hl,$4800
        ld de,$8800
        ld b,64
        call copy_rows
        ld hl,$5000
        ld de,$9000
        ld a,8
.tail:  push af
        push hl
        push de
        ld b,2
        call copy_rows
        pop de
        pop hl
        inc d
        inc h
        pop af
        dec a
        jr nz,.tail
        ld hl,$5900
        ld de,$9900
        ld b,10
        call copy_rows
        nextreg $54,4
        ld a,($e4ff)
        or a
        call nz,start_split
        nextreg $15,1
        call publish_slots
.finish:ld hl,(window)
        xor a
        call hlib_pace_wait
        nextreg $07,0
        xor a
        ld (playing),a
        LEAVE_PRIVATE
        jp exit_show

publish_slots:
        ld hl,queue
        ld de,(cursor)
        ld bc,$303b
        xor a
        out (c),a
        ld c,$57
.next:  ld a,l
        cp e
        jr nz,.emit
        ld a,h
        cp d
        jr z,.end
.emit:  dup 5
        outi
        edup
        jr .next
.end:   ld hl,(cursor)
        ld de,(previous)
        ld (previous),hl
.retire:or a
        sbc hl,de
        ret nc
        add hl,de
        xor a
        dup 4
        out (c),a
        edup
        ld a,5
        add hl,a
        jr .retire

copy_rows:
        push bc
        dup 32
        ldi
        edup
        pop bc
        djnz copy_rows
        ret
wait_hidden:
        call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp 28
        ret c
        cp 144
        jr c,wait_hidden
        ret

start_split:
        nextreg $62,0
        nextreg $61,0
        ld hl,copper
        ld b,copper_end-copper
.load:  ld a,(hl)
        nextreg $63,a
        inc hl
        djnz .load
        nextreg $62,$c0
        xor a
        ld ($e4ff),a
        ret
copper: db $d0,63,$69,$40,$d0,143,$69,0,$ff,$ff
copper_end:

ensure_pattern:
        push hl
        ld l,a
        ld h,$2c
        bit 0,(hl)
        jp nz,.loaded
        set 0,(hl)
        push af
        push bc
        push de
        ld e,a
        ld d,128
        mul d,e
        set 7,d
        ex de,hl
        rrca
        ld bc,$303b
        out (c),a
        nextreg $54,32
        nextreg $55,33
        ld c,$5b
        dup 128
        outi
        edup
        nextreg $54,4
        nextreg $55,5
        pop de
        pop bc
        pop af
.loaded:pop hl
        ret

ready: db 0
window: dw 0
saved_sp: dw 0
cursor: dw queue
previous: dw queue
playing: db 0
origin: dw 0
palette: db 0
dot_part: db 1,0,0,0
initialise:
        ld a,1
        ld (ready),a
        ld ($e4ff),a
        ld hl,g_hide
        ld ($dd83),hl
        ld ($d4ae),hl
        nextreg $43,$20
        ld hl,colours
        ld b,16
        ld e,0
.pal:   ld a,e
        inc a
        nextreg $40,a
        nextreg $41,0
        ld a,(hl)
        nextreg $41,a
        inc hl
        ld a,e
        add a,16
        ld e,a
        djnz .pal
reset_field:
        xor a
        ld (panel_mode),a
        ld (panel_open),a
        nextreg $43,$20
        nextreg $4b,0
        nextreg $1c,2
        nextreg $19,16
        nextreg $19,223
        nextreg $19,64
        nextreg $19,143
        ret
colours:db 0,$02,$a0,$a2,$14,$16,$b4,$b6,0,$03,$e0,$e7,$1c,$1f,$fc,$ff
        INCLUDE "lib/hlib_iff.asm"      ; macros only
        INCLUDE "lib/hlib_pace.asm"
        ASSERT $<$2800
queue   EQU $2800
        SAVEBIN "ct_hooks.bin",$2000,$-$2000

        ORG $d000
setup:  nextreg $55,1
        ld hl,$b397
        ld de,$5b00
        ld bc,$0100
        ldir
        nextreg $55,5
        ld b,128
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        djnz .hide
        ret
        SAVEBIN "ct_setup.bin",setup,$-setup

        ORG $3c00
; Three direct calls draw the puzzle's seven lower and three upper
; icons. Only a successful native plot reaches this capture.
panel_capture:
        ld a,(panel_mode)
        or a
        ret z
        ld a,h
        and $f8
        ld h,a
        rrca
        rrca
        rrca
        cp 32
        ret nc
        ld e,a
        ld a,l
        cp 88
        jr z,.top
        cp 136
        ret nz
        set 5,e
.top:   ld d,$2d
        ld a,(ix+9)
        cp $9b
        ld a,1
        jr nz,.put
        inc a
.put:   ld (de),a
        ret

panel_start:
        ENTER_PRIVATE
        ld hl,$2d00
        ld de,$2d01
        ld bc,63
        ld (hl),0
        ldir
        ld a,1
        ld (panel_mode),a
        xor a
        ld (panel_open),a
        nextreg $07,0
        LEAVE_PRIVATE
        jp exit_panel_start

panel_reveal:
        call publish_panel
        ld a,$58
        ld ($de11),a
        jp exit_show

; These calls run on the native stack. The original returns from both
; with its normal interrupt state. The publish below uses its own stack.
panel_refresh:
        call publish_panel
        jp exit_show

publish_panel:
        ; Save the caller's interrupt state before staging cell colours.
        ; The native path can deliberately enter with interrupts disabled.
        ld (panel_sp),sp
        ld sp,$2ff0
        push af
        HLIB_IFF_DI             ; read twice (card patch.iff-safe-read); was LD A,I / DI
        push af
        push hl
        push de
        push bc
        push ix
        push iy
        nextreg $07,3
        ld hl,queue
        ld (cursor),hl
        ld a,(panel_mode)
        or a
        jr z,.return
        nextreg $62,0
        nextreg $69,0
        nextreg $43,$68
        nextreg $1c,2
        nextreg $19,16
        nextreg $19,223
        nextreg $19,64
        nextreg $19,159
        ld a,1
        ld (panel_open),a
        xor a
        ld (pal_count),a
        ld ix,$2d00
.scan:  ld a,(ix+0)
        or a
        call nz,panel_object
        inc ixl
        ld a,ixl
        bit 6,a
        jr z,.scan
        nextreg $15,1
        call publish_slots
.return:nextreg $07,0
        pop iy
        pop ix
        pop bc
        pop de
        pop hl
        pop af
        jp po,.di
        pop af
        ld sp,(panel_sp)
        ei
        ret
.di:    pop af
        ld sp,(panel_sp)
        ret
panel_object:
        ld iy,panel_parts
        dec a
        jr z,.shape
        ld de,6
        add iy,de
.shape: ld a,ixl
        and 31
        rlca
        rlca
        rlca
        ld h,a
        ld l,88
        ld a,ixl
        bit 5,a
        jr z,.row
        ld l,136
.row:   ld b,2
.y:     push hl
        ld c,3
.x:     push bc
        push hl
        call $de14
        call $de0a
        ld a,(hl)
        and $7f
        pop hl
        jr z,.off
        push hl
        call panel_palette
        ld (palette),a
        pop hl
        ld (piece_xy),hl
        ld a,(iy+0)
        ld (piece_id),a
        push hl
        call emit_visible.visible
        pop hl
.off:   inc iy
        ld a,h
        add a,8
        ld h,a
        pop bc
        dec c
        jr nz,.x
        pop hl
        ld a,l
        add a,8
        ld l,a
        djnz .y
        ret

; Puzzle cells select both ink and paper. Up to sixteen distinct pairs
; share the secondary palette during one publication.
panel_palette:
        ld d,a
        ld hl,groups
        ld a,(pal_count)
        ld b,a
        ld c,0
        or a
        jr z,.new
.find:  ld a,d
        cp (hl)
        ld a,c
        ret z
        inc hl
        inc c
        djnz .find
.new:   ld a,c
        cp 16
        ret nc
        ld (hl),d
        inc a
        ld (pal_count),a
        ld a,c
        swapnib
        inc a
        nextreg $40,a
        ld a,d
        rrca
        rrca
        rrca
        and 7
        call .colour
        ld a,d
        and 7
        call .colour
        ld a,c
        ret
.colour:
        bit 6,d
        jr z,.lookup
        or 8
.lookup:ld hl,colours
        add hl,a
        ld a,(hl)
        nextreg $41,a
        ret

panel_parts: ds 12
panel_mode: db 0
panel_open: db 0
pal_count: db 0
groups: ds 16
panel_sp: dw 0

        ASSERT $<=$4000
        SAVEBIN "ct_panel.bin",$3c00,$-$3c00

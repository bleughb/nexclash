; Firelord actor publisher. The game keeps its native bitmap and attributes.
; The mutable work page is visible only outside the game's borrowed-SP draws.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $5d38
gate_start:
show:   nextreg $53,30
        ld (game_sp),sp
        ld sp,private_top
        push af
        ld a,r
        push af
        call present
        pop af
        rlca
        sub 28                   ; 8 extra fetches at sampling, 6 after LD R,A
        rrca
        ld r,a
        pop af
        ld sp,(game_sp)
        nextreg $53,11
        jp $8cae                ; original CALL frame, including its stack writes
clear:  nextreg $53,30
        ld (game_sp),sp
        ld sp,private_top
        push af
        ld a,r
        push af
        call retire
        pop af
        rlca
        sub 28
        rrca
        ld r,a
        pop af
        ld sp,(game_sp)
        nextreg $53,11
        jp $8e4c                ; displaced CALL, shared by both clear entries
gate_end:
        SAVEBIN "fl_gate.bin",gate_start,gate_end-gate_start

        ORG $6000
work:
present:
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        xor a
        ld (count),a
        ld (cell_id),a
        inc a
        call mark_restores
        ld ix,$abd3
        ld b,5
.actor: push bc
        call draw
        ld de,24
        add ix,de
        pop bc
        djnz .actor
        ld ix,$ac3c
        call draw
        xor a
        call mark_restores
        ld a,(count)
        ld hl,attributes
        call hlib_commit
        nextreg $54,4
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

retire: push af
        push bc
        push de
        push hl
        xor a
        ld hl,attributes
        call hlib_commit
        pop hl
        pop de
        pop bc
        pop af
        ret

; Each foreground save covers exactly one ULA cell, including pixels whose
; native value happens to agree with the paint underneath it.
mark_restores:
        ld e,a
        ld hl,$5b00
.loop:  ld c,(hl)
        inc hl
        ld a,(hl)
        or a
        ret z
        rrca
        rrca
        rrca
        and 3
        add a,high covers
        ld b,a
        ld a,e
        ld (bc),a
        ld bc,9
        add hl,bc
        jr .loop

draw:   ld a,(ix+1)
        or a
        ret z
        neg
        add a,191
        ld (top),a
        ld a,(ix+0)
        rrca
        rrca
        rrca
        and 31
        ld (left),a
        ld a,(ix+4)
        and 7
        jr z,.black
        add a,8
        jr .colour
.black: inc a
.colour:ld (group),a
        ld a,(ix-1)
        ld (bands),a
        ld e,(ix+2)
        ld d,(ix+3)
        ld (native),de
        ; Directory entries are (source pointer, bands, cell table address).
        ; Unknown shapes take the same changed-range path as rewritten ones.
        nextreg $54,32
        ld hl,$8000
.find:  ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or c
        jr z,.dynamic
        ld a,c
        cp e
        jr nz,.next
        ld a,b
        cp d
        jr nz,.next
        ld a,(bands)
        cp (hl)
        jr z,.found
.next:  inc hl
        inc hl
        inc hl
        jr .find
.found: inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr .start
.dynamic:
        ld hl,0
.start: ld (entry),hl
.band:  ld a,(left)
        ld (bx),a
        ld b,3
.column:
        push bc
        call paint_cell
        ld hl,(native)
        inc hl
        ld (native),hl
        ld hl,bx
        inc (hl)
        ld hl,cell_id
        inc (hl)
        pop bc
        djnz .column
        ld hl,(native)
        ld de,21
        add hl,de
        ld (native),hl
        ld a,(top)
        add a,8
        ld (top),a
        ld hl,bands
        dec (hl)
        jr nz,.band
        ret

; An 8x8 piece occupies a corner of a 16x16 hardware pattern.
; Read the game's actual eight source bytes. Static entries additionally
; compare with the build's bytes, so even an unexpected rewrite falls back.
paint_cell:
        ld hl,(native)
        ld de,raw
        ld c,0
        DUP 8
        ld a,(hl)
        ld (de),a
        or c
        ld c,a
        inc de
        inc hl
        inc hl
        inc hl
        EDUP
        ld hl,(entry)
        ld a,h
        or l
        jr z,.no_entry
        nextreg $54,32
        push hl
        ld de,12
        add hl,de
        ld (entry),hl
        pop hl
.no_entry:
        ld a,c
        or a
        ret z
        ld a,h
        or l
        jr z,.changed
        ld de,raw
        ld b,8
.match: ld a,(de)
        cp (hl)
        jr nz,.changed
        inc de
        inc hl
        djnz .match
        ld a,(hl)
        ld (page),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (art),de
        inc hl
        ld a,(hl)
        ld (flags),a
        jr .select
.changed:
        call changed_range
.select:
        ; Screen pointer and ownership table per scanline. A native foreground
        ; restore will erase the entire row. A set XOR bit over lit scenery
        ; must instead show the native paper colour.
        push ix
        call clean_cell
        pop ix
        jp c,publish_piece
        ld hl,raw
        ld (read_raw+1),hl
        ld a,(top)
        ld l,a
        ld h,0
        add hl,hl
        ld de,screen_rows
        add hl,de
        ld (read_xy+1),hl
        ld hl,visible
        ld (save_row+1),hl
        xor a
        ld (repair),a
        ld (nonempty),a
        ld b,8
screen_loop: push bc
read_xy:ld hl,0
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (read_xy+1),hl
        ld a,(bx)
        add a,e
        ld e,a
        ld l,a
        ld a,d
        rrca
        rrca
        rrca
        and 3
        add a,high covers
        ld h,a
read_raw:
        ld bc,0
        ld a,(bc)
        inc bc
        ld (read_raw+1),bc
        ld c,a
        ld a,(hl)
        or a
        jr z,.not_restored
        ld a,c
        or a
        jr z,.store
        ld (repair),a
        ld c,0
        xor a
        jr .store
.not_restored:
        ld a,(de)
        cpl
        and c
        jr z,.store
        ld (repair),a
.store: ld b,a                  ; paper mask (zero when restored)
        ld a,c
        ld de,nonempty
        ex de,hl
        or (hl)
        ld (hl),a
        ex de,hl
        ld a,h
        sub high covers-$58
        ld h,a
        ld a,(hl)
        and $78
        rrca
        rrca
        rrca                    ; native PAPER plus BRIGHT in bit 3
        ld e,a
        ld d,0
        ld hl,paper_index
        add hl,de
        ld a,(hl)
        ld e,a
        ld a,(group)
        cp e
        jr nz,.different
        ld a,1
        jr .paper
.different:
        ld a,e
        cp 1
        jr nz,.paper
        ld a,(group)
.paper:
save_row:
        ld hl,0
        ld (hl),c               ; surviving source mask
        inc hl
        ld (hl),b               ; subset needing opaque paper
        inc hl
        ld (hl),a               ; nibble in this sprite palette group
        inc hl
        ld (save_row+1),hl
        pop bc
        dec b
        jp nz,screen_loop
        ld a,(nonempty)
        or a
        ret z
        ld a,(repair)
        or a
        jr z,.ready
        call compose
.ready: jp publish_piece

 ; Fast classification checks at most two foreground flags. Only if a source
; bit needs paper, or scenery covers a row, take the ownership path.
clean_cell:
        ld a,(top)
        ld l,a
        ld h,0
        add hl,hl
        ld de,screen_rows
        add hl,de
        ld (row_table),hl
        ld a,(bx)
        add a,(hl)
        ld e,a
        inc hl
        ld a,(hl)
        rrca
        rrca
        rrca
        and 3
        add a,high covers
        ld d,a
        ld a,(de)
        or a
        ret nz
        ld a,(top)
        and 7
        jr z,.bits
        ld hl,32
        add hl,de
        ld a,(hl)
        or a
        ret nz
.bits:  ld hl,(row_table)
        ld ix,raw
        ld a,(bx)
        ld c,a
        ld b,8
.check: ld a,(hl)
        add a,c
        ld e,a
        inc hl
        ld d,(hl)
        inc hl
        ld a,(de)
        cpl
        and (ix)
        ret nz
        inc ix
        djnz .check
        scf
        ret

; Stable dynamic staging indexed by draw-list cell. Compare complete masks.
; The separate ready-to-upload copy survives transient clipping.
changed_range:
        xor a
        ld (flags),a
        ld a,(cell_id)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,shadow
        add hl,de
        push hl
        ld de,raw
        ld b,8
.cmp:   ld a,(de)
        cp (hl)
        jr nz,.miss
        inc hl
        inc de
        djnz .cmp
        pop hl
        call dynamic_address
        ret
.miss:  pop de
        ld hl,raw
        ld bc,8
        ldir
        call dynamic_address
        nextreg $54,34
        ld de,(art)
        ld hl,raw
        ld b,8
.expand:
        ld a,(hl)
        inc hl
        push hl
        push bc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,expand_one
        add hl,bc
        dup 4
        ldi
        edup
        inc de
        inc de
        inc de
        inc de
        pop bc
        pop hl
        djnz .expand
        ret
dynamic_address:
        ld a,34
        ld (page),a
        ld a,(cell_id)
        rrca
        ld l,0
        jr nc,.aligned
        ld l,$80
.aligned:
        and $3f
        or $80
        ld h,a
        ld (art),hl
        ret

; Only a touched 8x8 cell takes this path. Expand from the ownership mask,
; with distinct pens for the source ink and the final paper.
compose:
        ld hl,visible
        ld de,scratch
        ld b,8
.row:   push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld a,(hl)
        ld (paper+1),a
        inc hl
        push hl
        ld h,4
.pair:  call pen
        swapnib
        ld l,a
        call pen
        or l
        ld (de),a
        inc de
        dec h
        jr nz,.pair
        inc de
        inc de
        inc de
        inc de
        pop hl
        pop bc
        djnz .row
        xor a
        ld (page),a
        ld (flags),a
        ld hl,scratch
        ld (art),hl
        ret
pen:    xor a
        sla b
        jr c,.off
        sla c
        adc a,0
        ret
.off:   sla c
paper:  ld a,0
        ret

publish_piece:
        ld a,(page)
        or a
        jr z,.local
        nextreg $54,a
.local: ld a,(count)
        ld c,a
        ld a,(db)
        add a,c
        ld (pattern_no),a
        ld e,a
        ld d,0
        ld hl,cached_page
        add hl,de
        ld a,(page)
        cp 40
        jr c,.invalidate
        cp (hl)
        ld (hl),a
        ld hl,cached_page+128
        add hl,de
        ld a,(art+1)
        jr nz,.new_address
        cp (hl)
        jr nz,.new_address
        ld hl,cached_page+256
        add hl,de
        ld a,(art)
        cp (hl)
        jr z,.described
        jr .low
.new_address:
        ld (hl),a
        ld hl,cached_page+256
        add hl,de
        ld a,(art)
.low:   ld (hl),a
        jr .send
.invalidate:
        ld (hl),0
.send:  ld a,(pattern_no)
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(art)
        ld (upload_src),hl
        ld hl,upload
        ld bc,(upload_end-upload)*256+$6b
        otir
.described:
        ld a,(count)
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,attributes
        add hl,de
        ld a,(flags)
        ld d,a
        ld a,(bx)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld b,0
        ld a,32
        bit 4,d
        jr z,.x
        sub 8
.x:     add a,c
        ld (hl),a
        rl b
        inc hl
        ld a,(top)
        add a,32
        bit 5,d
        jr z,.y
        sub 8
.y:     ld (hl),a
        inc hl
        ld a,d
        and $0e
        or b
        ld e,a
        ld a,(group)
        swapnib
        or e
        ld (hl),a
        inc hl
        ld a,(pattern_no)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(pattern_no)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        ld hl,count
        inc (hl)
        ret
upload: db $83,$c3,$7d
upload_src: dw 0
        dw 128
        db $14,$28,$ad
        dw $005b
        db $82,$cf,$87
upload_end:
db:     dw 0
HLIB_V_DB EQU db
HLIB_DB_HALF EQU 64
HLIB_DB_SPR0 EQU 0
        INCLUDE "lib/hlib_commit.asm"
; beam helper's link target, unused by this immediate-present diagnostic
HLIB_PACE_NL EQU 312
HLIB_V_PACE EQU spare
        INCLUDE "lib/hlib_pace.asm"
spare: ds 26
private_top EQU $7ff0
game_sp: dw 0
row_table: dw 0
cached_page: ds 3*128
native: dw 0
entry:  dw 0
art:    dw 0
bands:  db 0
left:   db 0
top:    db 0
bx:     db 0
group:  db 0
flags:  db 0
page:   db 0
cell_id: db 0
count:  db 0
pattern_no: db 0
nonempty: db 0
repair: db 0
raw: ds 8
visible: ds 24
paper_index: db 1,2,3,4,5,6,7,8,1,9,10,11,12,13,14,15
scratch: ds 128
attributes: ds 64*5
shadow: ds 64*8
        ALIGN 256
covers: ds 768
screen_rows:
        DUP 192,y
        dw $4000+((y & 192)<<5)+((y & 56)<<2)+((y & 7)<<8)
        EDUP
expand_one:
        DUP 256,n
        db ((n & 128)>>3)|((n & 64)>>6),((n & 32)>>1)|((n & 16)>>4)
        db ((n & 8)<<1)|((n & 4)>>2),((n & 2)<<3)|(n & 1)
        EDUP
work_end:
        ASSERT work_end <= $8000
        SAVEBIN "fl_work.bin",work,work_end-work

        ORG $d000
setup:  nextreg 7,3
        nextreg $43,$20
        nextreg $40,0
        ld hl,palette
        ld b,0
.palette:
        ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .palette
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        nextreg 7,0
        ret
palette:
        ; Generated from this RGB332 table in the builder. Group n maps
        ; nibble 1 to colour n; the other fourteen pens retain native paper.
        ds 256
setup_end:
        SAVEBIN "fl_setup.bin",setup,setup_end-setup

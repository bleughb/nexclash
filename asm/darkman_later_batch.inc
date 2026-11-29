; The ten large enemies and thirteen small figures have stable descriptors
; through the draw pass. Visit them in Ocean's order, at one caller-speed
; crossing. The ordinary player is still in its live descriptor at this point.
        MACRO batch_actor record, draw, lowest
        ld a,(record)
        cp lowest
        jr c,.skip
        ld ix,record
        call draw
.skip:
        ENDM

room_batch:
        enter_draw
        ld a,($9aa2)
        and $7f
        cp 9
        ld hl,$8894
        ld de,$885b
        jr z,.pieces
        cp 11
        ld hl,$891b
        ld de,$88d9
        jr z,.pieces
        xor a
        ld (short_pose),a
        ld ix,$931e
        call batch_large
        jr .enemies
.pieces:
        ld a,($9aa2)
        rlca
        jr nc,.first
        ex de,hl
.first: ld a,1
        ld (short_pose),a
        push hl
        call batch_piece
        pop hl
        ld de,27
        add hl,de
        call batch_piece
.enemies:
        ld a,1
        ld (short_pose),a
        DUP 5,i
        batch_actor $92ef+i*7,batch_large,5
        batch_actor $92f2+i*7,batch_large,5
        EDUP
        DUP 10,i
        batch_actor $94bd+i*4,batch_small,9
        EDUP
        DUP 3,i
        batch_actor $9312+i*4,batch_small,9
        EDUP
        leave_draw 18
        ld ix,$92ef
        jp $8969

batch_piece:
        ld ix,$41d
        inc hl
        ld a,(hl)               ; X, Y, pose are the three LD A,n operands
        ld (ix+1),a
        ld de,5
        add hl,de
        ld a,(hl)
        ld (ix+0),a
        add hl,de
        ld a,(hl)
        ld (ix+2),a
batch_large:
        ld a,(ix+0)
        or a
        ret z
        ld a,2
        ld (wide),a
        ld a,(ix+2)
        ld b,a
        and 7
        add a,a
        add a,a
        add a,$60
        ld h,a
        ld l,0
        ld a,b
        rrca
        rrca
        rrca
        and 31
        add a,96
        ld b,a
        ld a,(short_pose)
        xor 1
        add a,2
        jp batch_rows
batch_small:
        cp 48                    ; A is the Y already tested by batch_actor
        ret nc
        add a,a
        add a,a
        sub 16
        ld d,a
        ld a,(ix+1)
        add a,a
        add a,a
        add a,32
        ld e,a
        ld a,0
        rla
        ld c,a
        push bc
        push de
        call begin_page
        ld a,(ix+2)
        add a,LOW (row_map+320)
        ld l,a
        ld h,HIGH (row_map+320)
        ld a,(hl)
        or a
        jr nz,.ready
        ld (row_key),hl
        ld a,(ix+2)
        ld b,106
        bit 5,a
        jr z,.source
        inc b
.source:
        and 31
        add a,$60
        ld h,a
        ld l,0
        ld (src),hl
        ld a,b
        ld (source_page),a
        call acquire_pair
.ready: pop de
        pop bc
        or a
        ret z
        dec a
        ld l,a
        ld a,(mark_page)
        ld h,a
        ld (hl),1
        ld a,l
        or $c0
        ld hl,(list_p)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld (hl),a
        inc hl
        ld (hl),$80
        inc hl
        ld (list_p),hl
        ld hl,(page_count_ptr)
        inc (hl)
        ret

; The same decoded row can be used by several actors and both ULA pages.
; Map (atlas page, 256-byte row) to a physical pattern pair. Evict a pair
; only when neither page needs it. Zero in the forward map means absent.
used5 EQU $b00
used7 EQU $c00
row_map EQU $d00               ; 12 atlas pages of 32 rows
reverse_map EQU $f00           ; 64 pointers into row_map
mark_page EQU $417
victim EQU $418
row_key EQU $419
page_count_ptr EQU $41b

batch_rows:
        ld (src),hl
        ld (rows_left),a
        ld a,(ix+0)
        cp 48
        ret nc
        ld (world_y),a
        ld a,(ix+1)
        add a,a
        add a,a
        ld (sprite_x),a
        ld a,b
        ld (source_page),a
        sub 96
        rrca
        rrca
        rrca
        ld c,a
        and 3
        add a,HIGH row_map
        ld d,a
        ld a,c
        and $e0
        ld e,a
        ld a,h
        sub $60
        add a,e
        ld e,a
        ld (row_key),de
.row:   ld a,(world_y)
        cp 48
        ret nc
        cp 9
        jr c,.advance
        call begin_page
        ld hl,(row_key)
        ld a,(hl)
        or a
        call z,acquire_pair
        or a
        jr z,.advance
        dec a
        ld l,a
        ld a,(mark_page)
        ld h,a
        ld (hl),1
        ld a,l
        or $c0
        ld e,a                  ; attribute 3 is common to both columns
        ld hl,(list_p)
        ld a,(world_y)
        add a,a
        add a,a
        sub 16
        ld d,a
        ld a,(sprite_x)
        add a,32
        ld c,a
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld a,0
        rla
        ld b,a
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),$80
        inc hl
        ld a,(wide)
        dec a
        jr z,.one
        ld a,c
        add a,16
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld a,b
        adc a,0
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),$c0
        inc hl
.one:   ld (list_p),hl
        ld hl,(page_count_ptr)
        ld a,(wide)
        add a,(hl)
        ld (hl),a
.advance:
        ld hl,rows_left
        dec (hl)
        ret z
        ld a,(world_y)
        add a,4
        ld (world_y),a
        ld a,(short_pose)
        add a,a
        inc a
        ld hl,src+1
        add a,(hl)
        ld (hl),a
        sub $60
        and 31
        ld b,a
        ld hl,row_key
        ld a,(hl)
        and $e0
        or b
        ld (hl),a
        jp .row

acquire_pair:
        ld b,64
        ld a,(victim)
.search:
        inc a
        and 63
        ld l,a
        ld h,HIGH used5
        ld c,(hl)
        inc h
        ld a,(hl)
        or c
        jr z,.free
        ld a,l
        djnz .search
        xor a
        ret
.free:  ld a,l
        ld (victim),a
        add a,a
        ld l,a
        ld h,HIGH reverse_map
        ld e,(hl)
        inc l
        ld d,(hl)
        ld a,d
        or a
        jr z,.install
        xor a
        ld (de),a
.install:
        ld de,(row_key)
        ld (hl),d
        dec l
        ld (hl),e
        ld a,(victim)
        ld bc,$303b
        out (c),a
        inc a
        ld (de),a
        push af
        ld a,(source_page)
        IFDEF TAPE_LATER
atlas_delta:
        add a,0                 ; the render writes 0 (chapter 4) or LATER6_DELTA (chapter 6)
        ENDIF
        nextreg $53,a
        ld hl,(src)
        call hlib_dma_sprite
        nextreg $53,11
        pop af
        ret

; Chapter 5 (the rope and the helicopter) from tape. Installed after the second
; side's BK3 checksum. Ocean's painters still write the bitmap the game reads;
; sprites follow its actor tables, published by the Copper below the playfield.
        DEVICE ZXSPECTRUMNEXT
; Entry points of the checkpoint rope renderer (darkman_sprites.asm), copied to
; $2600 of the rope work bank. The installer checks them against that profile.
rope_rom EQU $2600
rect    EQU $27bc
tile    EQU $27d7
byte_xy EQU $271c
upload  EQU $f110                       ; atlas upload, split from the decode (installer)

; Gates: identical bytes in both ROM copies and in work banks 86 and 88.
        ORG $2534
fade_gate:
        nextreg 7,2
        nextreg $51,177
        jp fade_enter
        SAVEBIN "rope5_fadegate.bin",fade_gate,$-fade_gate
        ORG $25b0
; setup_hud writes JP clock_gate over Ocean's C010 EI / HALT / DI.
clock_gate:
        nextreg 7,2
        nextreg $51,177
        jp game_timer
        SAVEBIN "rope5_clockgate.bin",clock_gate,$-clock_gate
        ORG $25d8
bk3:
        nextreg 7,2
        call $bb43
        nextreg $51,177
        jp decode
decoded_gate:
        nextreg $51,177
        jp decoded
crc_done:
        nextreg $51,255
        ret
upload_gate:
        nextreg 7,2
        nextreg $51,177
        jp loading_wait
        ASSERT $ <= $2600
        SAVEBIN "rope5_bridges.bin",bk3,$-bk3

; Bank 86: the chapter 4 render chains the chapter 5 entry into $5C43.
        ORG $3f00
chain:  ld hl,upload_gate
        ld ($5c44),hl
        nextreg $50,26
        ret
        SAVEBIN "rope5_chain.bin",chain,$-chain

; Rope work bank 88 (page 177 at $2000).
        ORG $2000
; Fine phase pads for the clock hook's CTC wait (timer_end).
game_table:
        DUP 64,group
        dw end_0-(5+group),end_13-(2+group)
        dw end_6-(4+group),end_7-(4+group)
        EDUP
        DUP 70
        nop
        EDUP
end_0:  jp phase_done
        DUP 70
        nop
        EDUP
end_13: ld a,($3100)
        jp phase_done
        DUP 70
        nop
        EDUP
end_6:  inc de
        jp phase_done
        DUP 70
        nop
        EDUP
end_7:  ld a,0
        jp phase_done
        SAVEBIN "rope5_table.bin",game_table,$-game_table
        ORG $2c00
; Clock hook, before the frame's HALT: build the next actor list from Ocean's
; tables and stage it for the Copper, then wait out a fixed CTC budget.
game_timer:
        ld ($3e58),sp
        ld sp,$3ef0
        push af
        ld a,r
        ld ($3e5a),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$183b
        ld a,$27
        out (c),a
        ld a,0
        out (c),a
        inc b
        ld a,7
        out (c),a
        xor a
        out (c),a
        nextreg $50,26
        xor a
        ld ($407),a
        ld hl,$500
        ld ($404),hl
        ld a,$c3
        ld ($cb12),a
        ld hl,$2534
        ld ($cb13),hl
        ld ix,$d15d
        ld a,($d160)
        or a
        jr nz,.first
        ld ix,$cf51
        call tall_actor
        jr .others
.first: call object
.others:
        MACRO actor ptr
        ld ix,ptr
        ld a,(ptr+3)
        or a
        call nz,object
        ENDM
        actor $d162
        actor $d13f
        actor $d144
        actor $d149
        actor $d14e
        actor $d153
        actor $d135
        actor $d13a
        actor $d158
        ld ix,$d16a
        ld a,($c325)
        dec a
        jr z,.player
        ld a,($c32e)
        xor 1
        jr nz,.player
        ld ix,$cf51
.player:
        call small_actor
        ld a,($d169)
        add a,4
        cp 12
        jr nz,.phase
        xor a
.phase: ld b,a
        ld a,($d168)
        and 3
        add a,b
        srl a
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,b
        add a,62
        ld c,a
        ld a,($d168)
        and $fc
        add a,a
        ld b,a
        ld a,c
        ld c,b
        ld hl,$d167
        ld b,(hl)
        ld de,$0303
        call rect
        xor a
        ld ($410),a
        nextreg $54,182
        nextreg $55,183
        call cable
        call ending
        nextreg $54,4
        nextreg $55,5
        call stage_list
        nextreg $50,255
        jp timer_end
object: cp 3
        jr c,short_actor
        cp 6
        jr c,tall_actor
        cp 8
        jr c,small_actor
        jr z,tall_actor
        cp 9
        jr z,short_actor
small_actor:
        ld a,(ix+1)
        add a,a
        ld c,a
        ld a,(ix+0)
        and $fe
        ld b,a
        ld a,(ix+2)
        jp tile
short_actor:
        ld a,(ix+2)
        add a,a
        add a,42
        call byte_xy
        ld de,$0201
        jp rect
tall_actor:
        ld a,(ix+2)
        add a,a
        ld l,a
        add a,a
        add a,l
        add a,18
        call byte_xy
        ld de,$0302
        jp rect
stage_list:
        nextreg $62,$c0
        nextreg $61,tail_offset
        ; Hold the attribute packet behind a WAIT that cannot match a line.
        nextreg $63,$ff
        nextreg $63,$ff
        nextreg $63,$1c
        nextreg $63,2
        nextreg $63,$19
        nextreg $63,24
        nextreg $63,$19
        nextreg $63,231
        nextreg $63,$19
        ld a,($410)
        nextreg $63,a
        nextreg $63,$34
        nextreg $63,0
        ld a,($407)
        ld e,a
        or a
        ld hl,$500
        jr z,.hide
        ld d,e
.sprite:
        DUP 4,i
        nextreg $63,$35+i
        ld a,(hl)
        nextreg $63,a
        inc hl
        EDUP
        nextreg $63,$79
        ld a,(hl)
        nextreg $63,a
        inc hl
        dec d
        jr nz,.sprite
.hide:  ld a,($409)
        sub e
        jr c,.done
        jr z,.done
        ld d,a
.clear: nextreg $63,$78
        nextreg $63,0
        DUP 8
        nextreg $63,0
        EDUP
        dec d
        jr nz,.clear
.done:  ld a,e
        ld ($409),a
        ret
        ASSERT $ <= $2ea0
        SAVEBIN "rope5_predict.bin",game_timer,$-game_timer
        ORG $2ea0
fade_enter:
        nextreg $54,182
        nextreg $55,183
        jp fade_timer
fade_return:
        nextreg $54,4
        nextreg $55,5
        nextreg 7,0
        exx
        djnz .taken
.taken: jp $cadf
        SAVEBIN "rope5_fadeenter.bin",fade_enter,$-fade_enter
        ORG $3100
; After the HALT: arm the Copper publish and run Ocean's C013..C02A at 14 MHz.
wake:
        nextreg 7,2
        ; The copper will publish after the last playfield scanline.
        nextreg $62,$c0
        nextreg $61,tail_offset
        nextreg $63,$80
        nextreg $63,145
        ld a,($3100)
        jp $+3
        jp $+3
        jp $+3
        jp $+3
        nop
        nop
        ld a,r
        rlca
        add a,210
        rrca
        ld r,a
        ld a,($c014)
        and 7
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,$f72f
        add hl,de
        ld sp,hl
        pop de
        pop hl
        ld ($c166),hl
        ld ($c17b),de
        nextreg 7,0
        jp $c02b
        SAVEBIN "rope5_wake.bin",wake,$-wake
        ORG $3200
; BK3 checksum: decode the rope atlas, then pad to the original CRC time (core
; 3.03 and older cores differ) and restore R.
decode:
        push af
        ld a,r
        ld ($3e50),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld ($3e52),sp
        ld sp,$3ef0
        nextreg $56,180
        nextreg $57,181
        ld hl,decoded_gate
        push hl
        jp $d000
decoded:
        nextreg $52,10
        nextreg $53,11
        nextreg $54,4
        nextreg $55,5
        nextreg $56,12
        nextreg $57,13
        ld sp,($3e52)
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        ld b,5
        ld de,62096
        jr nz,.delay
        ld b,6
        ld de,12270
.delay: dec de
        ld a,d
        or e
        jp nz,.delay
        djnz .delay
        nextreg 7,3
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        jr z,.new
        ld a,($3e50)
        ld a,($3e50)
        jp $+3
        nop
        nop
        ld b,214
        jr .back
.new:   ld a,($3e50)
        ld a,($3e50)
        jp $+3
        inc de
        ld b,214
.back:  ld a,($3e50)
        rlca
        add a,b
        rrca
        nextreg 7,0
        ld r,a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        jp crc_done
        SAVEBIN "rope5_decode.bin",decode,$-decode
        ORG $3400
; Ocean's screen-clear wait at $5C43: upload the atlas by DMA, then wait out
; the original time on the CTC.
loading_wait:
        ld ($3e58),sp
        ld sp,$3ef0
        push af
        ld a,r
        ld ($3e5a),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$183b
        ld a,$27
        out (c),a
        ld a,255
        out (c),a
        inc b
        ld a,7
        out (c),a
        xor a
        out (c),a
        nextreg $62,0
        nextreg $15,0
        nextreg $56,180
        nextreg $57,181
        nextreg $52,178
        nextreg $53,179
        ; Set up DMA, upload the decoded atlas, then set the palette.
        call upload
        jp setup_hud
continue_upload:
        nextreg $50,26
        xor a
        ld ($407),a
        ld ($408),a
        ld ($409),a
        nextreg $50,255
        ; Ocean enables the screen after this wait. Leave sprites hidden
        ; until the first native batch sets the display list.
        ld bc,$183b
        in a,(c)
        and $f0
        sub 2
        ld e,a
.poll:  in a,(c)
        cp e
        jr nz,.poll
        inc b
        xor a
        DUP 8
        in d,(c)
        add a,d
        ld e,0
        EDUP
        ld l,a
        ld h,0
        add hl,hl
        ld de,load_table
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jp (hl)
load_done:
        ld a,0
        jr $+2
        ld bc,$193b
        ld a,3
        out (c),a
        dec b
        out (c),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,($3e5a)
        rlca
        add a,30
        rrca
        ld r,a
        pop af
        ld sp,($3e58)
        nextreg 7,0
        jp $b7fc
        ASSERT $ <= $3600
        SAVEBIN "rope5_loading.bin",loading_wait,$-loading_wait
        ORG $3600
; Copper program for the score panel clip, and the clock gateway at C010.
setup_hud:
        ld hl,$c4ee
        ld ($5c66),hl
        ld hl,hud
        nextreg $62,0
        nextreg $61,0
        ld bc,$243b
        ld a,$60
        out (c),a
        inc b
        ld d,hud_end-hud
.loop:  ld a,(hl)
        out (c),a
        inc hl
        dec d
        jr nz,.loop
        ; Give every packet the same permanent stop. A longer packet can then
        ; never replace an instruction beneath the running Copper.
        xor a
        ld d,32
.clear: DUP 32
        out (c),a
        EDUP
        dec d
        jr nz,.clear
        dec a
        out (c),a
        out (c),a
        nextreg $62,$c0
        nextreg $56,12
        nextreg $57,13
        ld a,$c3
        ld ($c010),a
        ld hl,clock_gate
        ld ($c011),hl
        nextreg $56,14
        nextreg $57,15
        jp continue_upload
hud:
        DUP 8,row
        db $80,128+row,$1c,2,$19,24,$19,159
        db $80+2*24,128+row,$1c,2,$19,224,$19,231
        EDUP
        db $80,136,$1c,2,$19,24,$19,231
        db $80,145
tail_offset EQU $-hud
        db $ff,$ff
hud_end:
        SAVEBIN "rope5_hud.bin",setup_hud,$-setup_hud
        ORG $3780
; End of the clock hook: CTC phase alignment, R restored, Ocean's HALT.
timer_end:
        ld bc,$183b
        in a,(c)
        and $f0
        sub 2
        ld e,a
.poll:  in a,(c)
        cp e
        jr nz,.poll
        inc b
        xor a
        DUP 8
        in d,(c)
        add a,d
        ld e,0
        EDUP
        ld l,a
        ld h,0
        add hl,hl
        ld de,game_table
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jp (hl)
phase_done:
        
        ld a,0
        jr $+2
        ld bc,$193b
        ld a,3
        out (c),a
        dec b
        out (c),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,($3e5a)
        rlca
        add a,126
        rrca
        ld r,a
        pop af
        ld sp,($3e58)
        nextreg 7,0
        ei
        halt
        di
        jp wake
        ASSERT $ <= $3a00
        SAVEBIN "rope5_timer.bin",timer_end,$-timer_end
        ORG $3a00
; Fine phase pads for the loading wait.
load_table:
        DUP 64,group
        dw load_0-(5+group),load_13-(2+group)
        dw load_6-(4+group),load_7-(4+group)
        EDUP
        DUP 70
        nop
        EDUP
load_0:  jp load_done
        DUP 70
        nop
        EDUP
load_13: ld a,($3100)
        jp load_done
        DUP 70
        nop
        EDUP
load_6:  inc de
        jp load_done
        DUP 70
        nop
        EDUP
load_7:  ld a,0
        jp load_done
        SAVEBIN "rope5_loadtable.bin",load_table,$-load_table

; Ending bank 91 (pages 182/183 at $8000).
        ORG $8000
ending:
        ; Ocean enters C818 to draw the climbing actor before advancing the
        ; ending. Other callers of the game loop can share C81C's zero value.
        ld hl,($3e58)
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,$c81b
        or a
        sbc hl,de
        ret nz
        ld a,($c81c)
        cp 2
        ret c
        ld hl,($c913)
        ld a,l
        and $e0
        rrca
        rrca
        ld b,a
        ld a,h
        and $18
        rlca
        rlca
        rlca
        or b
        add a,8
        ld ($410),a
        ld a,($c81c)
        cp 3
        ret nz
        ld a,($c878)
        ld e,a
        ld d,0
        ld hl,$c860
        add hl,de
        ld a,(hl)
        ld e,a
        ld hl,slots
        add hl,de
        ld a,(hl)
        ld (base_tile),a
        ld hl,resident
        add hl,de
        bit 0,(hl)
        jr nz,.place
        set 0,(hl)
        ld hl,$e868
        add hl,de
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex af,af'
        push af
        ex af,af'
        call unpack
        ex af,af'
        pop af
        ex af,af'
        ld a,(base_tile)
        srl a
        ld bc,$303b
        out (c),a
        ld c,$5b
        ld hl,pixels
        DUP 4
        ld b,0
        otir
        EDUP
        ld b,128
        otir
.place: ld bc,$8060             ; ULA x=96 y=80, world y=128
        ld de,$0303
        ld a,(base_tile)
        jp rect

; 42 snake-ordered rows of six (mask,ink) pairs. The two lookup pages
; expand a nibble of each into four 4-bit hardware pixels.
unpack: ld (back_sp+1),sp
        ex de,hl
        ld sp,hl
        ld ix,offsets
        ld b,252
.loop:  pop de
        ld a,e
        swapnib
        and $f0
        ld c,a
        ld a,d
        and 15
        or c
        ex af,af'
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,e
        and $f0
        ld c,a
        ld a,d
        swapnib
        and 15
        or c
        ex de,hl
        ld l,a
        ld h,HIGH pairs
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        ex de,hl
        ex af,af'
        ex de,hl
        ld l,a
        ld h,HIGH pairs
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc ix
        inc ix
        djnz .loop
back_sp: ld sp,0
        ret
slots:  db 116,82,92
resident: db 0,0,0
base_tile: db 0
offsets:
        DUP 42,y
        DUP 6,x
        IF y&1
        dw pixels+((y/16)*3+(5-x)/2)*128+(y&15)*8+((5-x)&1)*4
        ELSE
        dw pixels+((y/16)*3+x/2)*128+(y&15)*8+(x&1)*4
        ENDIF
        EDUP
        EDUP
        ALIGN 256
pairs:
        ; Two pages: the high and the low pixel of each (mask,ink) nibble pair.
        ; Ink 1 gives colour 2, transparent mask 0, otherwise black (1).
        DUP 2,half
        DUP 256,n
        db 16*((((n>>(3-2*half))&1)*2)+(1-((n>>(3-2*half))&1))*(1-((n>>(7-2*half))&1)))+((((n>>(2-2*half))&1)*2)+(1-((n>>(2-2*half))&1))*(1-((n>>(6-2*half))&1)))
        EDUP
        EDUP
pixels: defs 1152
        SAVEBIN "rope5_ending.bin",ending,$-ending
        ORG $a000
; Ocean's helicopter painter can fall behind the beam in the cable rows
; (helicopter rows 30-39, X 16-23) and catch up below them. Where those cells
; are bright cyan on black, the sprite colours, and no other sprite lies under
; the rows, the sprite leaves them transparent and Ocean's own screen write
; shows them, on the native frame.
cable:
        ; The ending's climbing figure re-enters through C818 with C81C >= 2.
        ld hl,($3e58)
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,$c81b
        or a
        sbc hl,de
        jr nz,.flight
        ld a,($c81c)
        cp 2
        ret nc
.flight:
        ld a,($d167)                    ; world Y of the helicopter's top row
        cp 48
        ret c
        cp 144
        ret nc                          ; all nine tiles were listed
        sub 48-30                       ; screen Y of cable row 30
        ld b,a
        ld a,($d168)
        and $fc
        rrca
        rrca
        add a,2                         ; cell column of heli X 16..23
        ld e,a
        ld a,b
        and $f8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl                       ; row * 32
        ld d,0
        add hl,de
        ld de,$5800
        add hl,de
        ld a,b
        add a,9
        and $f8
        ld c,a
        ld a,b
        and $f8
        ld d,a                          ; D = first cell row * 8, C = last
.check: ld a,(hl)
        cp $45
        ret nz
        ld a,d
        cp c
        jr z,.clear
        add a,8
        ld d,a
        ld a,l
        add a,32
        ld l,a
        jr nc,.check
        inc h
        jr .check
.clear:
        ; Entries 4 and 7 of the helicopter are its centre column, rows 16-47.
        ld a,($407)
        sub 9
        ret c
        ld e,a
        ld d,0
        ld hl,$500+5*4
        DUP 5
        add hl,de
        EDUP
        ; No other sprite may cover the cable cells: Ocean's later write hides
        ; what lies under the helicopter, a transparent sprite row would not.
        ld a,(hl)
        ld (cable_x),a
        inc hl
        ld a,(hl)
        ld (cable_y),a
        dec hl
        push hl
        ld a,e
        or a
        jr z,.alone
        ld b,a
        ld hl,$500
.other: ld a,(cable_x)
        add a,8
        sub (hl)                        ; X4 + 8 - Xj > 0
        jr c,.next
        jr z,.next
        cp 24                           ; and Xj + 16 - X4 > 0
        jr nc,.next
        inc hl
        ld a,(cable_y)
        add a,24
        sub (hl)                        ; Y4 + 24 - Yj > 0
        dec hl
        jr c,.next
        jr z,.next
        cp 26                           ; and Yj + 16 - (Y4 + 14) > 0
        jr nc,.next
        pop hl
        ret
.next:  inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .other
.alone: pop hl
        push hl
        ld de,3
        add hl,de
        ld a,(hl)
        and 63
        add a,a
        inc hl
        bit 6,(hl)
        jr z,.even
        inc a
.even:  srl a
        ld l,0
        rr l
        add a,$40
        ld h,a
        nextreg $52,178
        nextreg $53,179
        ld de,split
        ld bc,128
        ldir
        inc h
        ld bc,128
        ldir
        nextreg $52,10
        nextreg $53,11
        ; Rows 14-23 of the pair are helicopter rows 30-39; X 0-7 holds the cable.
        ld hl,split+14*8
        ld b,10
        xor a
.row:   ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .row
        ld a,(buffer)
        xor 2
        ld (buffer),a
        add a,58
        ld e,a
        ld bc,$303b
        out (c),a
        ld c,$5b
        ld hl,split
        ld b,0
        otir
        pop hl
        ld bc,3
        add hl,bc
        ld a,e
        or $c0
        ld (hl),a
        inc hl
        ld (hl),$80
        ld bc,14
        add hl,bc
        ld (hl),a
        inc hl
        ld (hl),$c0
        ret
cable_x: db 0
cable_y: db 0
buffer: db 0
split:  defs 256
        SAVEBIN "rope5_cable.bin",cable,$-cable
        ORG $9000
; Ending fade at CB12: clip sprites behind Ocean's foreground columns, in the
; time of the original EXX / DJNZ step.
fade_timer:
        ld ($3e58),sp
        ld sp,$3ef0
        push af
        ld a,r
        ld ($3e5a),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld bc,$183b
        ld a,$27
        out (c),a
        ld a,0
        out (c),a
        inc b
        ld a,7
        out (c),a
        xor a
        out (c),a
        ; Ocean has already cleared this frame's attribute cells and
        ; advanced its 18 counters. Clip at the first remaining column.
        exx
        ld a,b
        exx
        cp 2
        jr nz,.rows
        ld hl,$10d9
        ld ($cb12),hl
        ld a,$ca
        ld ($cb14),a
.rows:  nextreg $62,0
        nextreg $61,0
        ld hl,$caba
        ld d,0
.row:   nextreg $63,$80
        ld a,d
        nextreg $63,a
        nextreg $63,$1c
        nextreg $63,2
        nextreg $63,$19
        ld a,(hl)
        sub 21
        jr nc,.positive
        xor a
.positive:
        cp 26
        jr c,.limit
        ld a,26
.limit: add a,a
        add a,a
        add a,a
        add a,24
        nextreg $63,a
        nextreg $63,$19
        nextreg $63,231
        ld a,d
        add a,8
        ld d,a
        inc hl
        cp 144
        jr c,.row
        nextreg $63,$ff
        nextreg $63,$ff
        nextreg $62,$c0
        ld bc,$183b
        in a,(c)
        and $f0
        sub 2
        ld e,a
.poll:  in a,(c)
        cp e
        jr nz,.poll
        inc b
        xor a
        DUP 8
        in d,(c)
        add a,d
        ld e,0
        EDUP
        ld l,a
        ld h,0
        add hl,hl
        ld de,fade_table
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jp (hl)
fade_aligned:
        
        nop
        ld a,0
        jr $+2
        ld bc,$193b
        ld a,3
        out (c),a
        dec b
        out (c),a
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,($3e5a)
        rlca
        add a,122
        rrca
        ld r,a
        pop af
        ld sp,($3e58)
        jp fade_return
        ASSERT $ <= $9800
        SAVEBIN "rope5_fadetimer.bin",fade_timer,$-fade_timer
        ORG $9800
fade_table:
        DUP 64,group
        dw fade_phase_0-(5+group),fade_phase_13-(2+group)
        dw fade_phase_6-(4+group),fade_phase_7-(4+group)
        EDUP
        DUP 70
        nop
        EDUP
fade_phase_0:  jp fade_aligned
        DUP 70
        nop
        EDUP
fade_phase_13: ld a,($3100)
        jp fade_aligned
        DUP 70
        nop
        EDUP
fade_phase_6:  inc de
        jp fade_aligned
        DUP 70
        nop
        EDUP
fade_phase_7:  ld a,0
        jp fade_aligned
        SAVEBIN "rope5_fadetable.bin",fade_table,$-fade_table

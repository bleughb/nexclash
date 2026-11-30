; Slot 1 maps the timing page so the native object table stays visible at $8800.
        DISP $- $6000
project_draw:
        ; Native effect flags and boss inputs live in the upper half of bank 5.
        nextreg $53,11
        call project_draw_body
        nextreg $53,30
        ret
project_draw_body:
        ld hl,(paper_holds-$6000)
        ld de,32604+4502
        add hl,de
        ld a,($a389)
        cp 4
        jr c,.low
        dec hl
.low:   ld (total),hl
        xor a
        ld (total+2),a
        ld a,($a388)
        ld (old_ground),a
        ld a,($a16b)
        ld (old_effect),a
        jp early_objects

project_late:
        ; Native effect flags and boss inputs live in the upper half of bank 5.
        nextreg $53,11
        call project_late_body
        nextreg $53,30
        ret
project_late_body:
        push iy                 ; keep the native effect flags across actor lookups
        ld de,17
        call charge
        ld ix,$8897
        call optional_actor
        ld ix,$88a3
        call optional_actor
        ld a,($8ad5)
        or a
        jr nz,.trio
        ld de,29
        jr .player
.trio:  ld de,41
        call charge
        ld ix,$88a8
        ld b,3
.group: push bc
        ld de,39
        call charge
        call project_actor
        ld de,48
        call charge
        ld de,6
        add ix,de
        pop bc
        djnz .group
        IFDEF HYSTERIA_128
        ld de,22
        ELSE
        ld de,27-5              ; the last DJNZ falls through
        ENDIF
        jr .body_base
.player:call charge
        ld de,27
.body_base:
        pop iy
        ld ix,$8894
        call charge
        ld a,($8acf)
        or a
        jr z,.alive
        bit 2,(iy+12)
        ld de,39
        jr z,.body
        ld de,7+20+7+10+13+4
        call charge
        ld a,(old_effect)
        or a
        ld de,12+10
        jr z,.effect
        bit 7,a
        ld de,7+10
        jr nz,.body
        ld de,7+10+4+13+7+13+10
        jr .body
.effect:call sampled_time
        jr .enemies
.alive: ld a,($8ac9)
        or a
        ld de,41
        jr nz,.body
        ld de,70
.body:  call charge
        call project_actor
.enemies:ld ix,$88bd
        ld de,34
        call charge
        ld b,6
.enemy: push bc
        ld de,47
        call charge
        bit 7,(ix+0)
        jr nz,.next
        ld de,7
        call charge
        inc ix
        call project_actor
        dec ix
.next:  ld de,48
        call charge
        ld de,11
        add ix,de
        pop bc
        djnz .enemy
        ld de,5
        call charge
        ld a,(old_ground)
        cp 4
        ld de,249
        jr c,.ground
        dec de
.ground:ld b,high(dir_ground-$6000)
        call holds_at
        call charge
        ld a,(old_ground)
        cp 4
        ld de,4492+27
        jr c,.feet
        dec de
.feet:  call charge
        ld ix,$88ba
        call project_actor
        ld de,57
        call charge
        ld a,($8ad0)
        add a,a
        ld hl,$8b3c
        add hl,a
        ld a,(hl)
        or a
        jr z,.decor
        ld c,a
        ld de,57
        call charge
        ld a,($8ad0)
        add a,a
        ld hl,$8b3d
        add hl,a
        ld a,(old_ground)
        add a,c
        and 7
        cp (hl)
        jr nz,.decor
        dec c
        ld de,339
        jr z,.rotate
        ld de,344
.rotate:call charge
.decor: ld a,($8ad0)
        or a
        ld de,45
        jp z,charge
        ld de,0
        ld b,high(dir_decoration-$6000)
        call holds_at
        call charge
        ld de,971
        jp charge

optional_actor:
        ld de,35
        call charge
        ld a,(ix+0)
        or a
        ret z
        ld de,7
        call charge
        inc ix
        jp project_actor

; Native $A0C5 clips on Y. The descriptor chooses the painter and its height.
project_actor:
        ld d,(ix+1)
        ld a,d
        cp 48
        ld de,36
        jp c,charge
        ld d,(ix+1)
        ld e,(ix+0)
        pixelad
        ld (pair_dest),hl
        ld a,(ix+2)
        ld e,a
        add a,a
        add a,e
        add a,$4d
        ld l,a
        ld h,$88
        ld a,(hl)
        add a,$33
        ld l,a
        ld a,(hl)
        cp 3
        ld a,high(dir_w2-$6000)
        ld de,123
        jr nz,.width
        ld a,high(dir_w3-$6000)
        ld de,195
.width: ld (.dir+1),a
        ld (.row+1),de
        inc l
        inc l
        ld a,(hl)
        ld (rows_left),a
        ld de,393+60
        call charge
        ld hl,(total)
        ld de,(sky_phase-$6000)
        add hl,de
        IFDEF HYSTERIA_128
        ld de,-5372
        ELSE
        ld de,-4352
        ENDIF
        add hl,de
        ; At the regular actor pass the background has crossed the field
        ; boundary. HL advances from one screen read to the next.
        push hl
        ld iy,(pair_dest)
.pair:
.dir:   ld b,0
        push hl
        call lookup_phase
        pop hl
        add hl,de
.row:   ld de,0
        add hl,de
        inc iyh
        inc iyh
        ld a,iyh
        and 6
        ld de,57
        jr nz,.advance
        ld a,iyl
        add a,32
        ld iyl,a
        ld e,79
        jr c,.advance
        ld a,iyh
        sub 8
        ld iyh,a
        ld e,89
.advance:add hl,de
        ld a,(rows_left)
        dec a
        ld (rows_left),a
        jr nz,.pair
        pop de
        or a
        sbc hl,de
        ld de,11
        add hl,de
        ex de,hl
        jp charge
charge: ld hl,(total)
        add hl,de
        ld (total),hl
        ret nc
        ld hl,total+2
        inc (hl)
        ret
; DE is the offset to the first screen access. B selects its timing table.
holds_at:
        ld hl,(total)
        ld a,(total+2)
        add hl,de
        adc a,0
        ld de,(sky_phase-$6000)
        add hl,de
        adc a,0
        or a
        jr z,.lookup
        IFDEF HYSTERIA_128
        ld de,5372
        ELSE
        ld de,4352
        ENDIF
        or a
        sbc hl,de
        dec a
        jr nz,.second
        jr nc,.lookup
        ld de,0
        ret
.second:or a
        sbc hl,de
.lookup:
        IFDEF HYSTERIA_128
lookup_phase:
        ld a,(hold_mode)
        or a
        jr nz,.blank
        ld a,h
        cp 228
        jr nc,.blank
        ld c,h
        ld a,l
        ld h,high(page_column)
        ld l,c
        add a,(hl)
        ld h,high(page_row)
        ld c,(hl)
        jr c,.cross
        cp 228
        jr c,.index
        sub 228
        inc c
        jr .index
.cross: add a,28
        inc c
        cp 228
        jr c,.index
        sub 228
        inc c
.index: ld l,a
        ELSE
lookup_phase:ld c,h
        ENDIF
        ld a,(bc)
        ld h,a
        swapnib
        and 15
.bank:  add a,22
        nextreg $55,a
        ld a,h
        and 15
        ld h,a
        add hl,hl
        set 7,h
        set 5,h
        ld e,(hl)
        inc hl
        ld d,(hl)
        nextreg $55,5
        ret
        IFDEF HYSTERIA_128
.blank: ld de,0
        ret
        ALIGN 256
page_column:
        DUP 256, page
        db (page * 256) % 228
        EDUP
page_row:
        DUP 256, page
        db ((page * 256) / 228) & 255
        EDUP
hold_mode: db 0
        ENDIF
old_ground: db 0
old_effect: db 0
; The native raw plotter checks two records. A visible record draws eight row pairs.
raw_actor:
        bit 7,(ix+0)
        ld de,22
        jp nz,charge
        bit 7,(ix+3)
        ld de,64
        jp nz,charge
        ld e,(ix+1)
        ld d,(ix+2)
        pixelad
        ld a,l
        cp 192
        ld de,338+1034
        jr nc,.add
        ld de,338+1044
.add:   jp charge

early_objects:
        ld a,($8adb)
        or a
        jr nz,.boss
        ld ix,$8aad
        call raw_actor
        ld ix,$8ab3
        call raw_actor
        ld de,81
        call charge
        jr .bolt
.boss:  call boss_target
.bolt:  ld a,($88a3)
        or a
        ld de,74
        jr z,.base
        ld de,167
.base:  call charge
        ld a,($8acb)
        or a
        ret z
        add a,96
        ld l,a
        ld h,$89
        ld a,($8acc)
        add a,(hl)
        ld de,86
        jp z,charge
        bit 2,(iy+14)
        ld de,371
        jp z,charge
        ld de,368
        jp charge

; The boss first tries to spawn an enemy in one of five slots. Compute the
; taken native branches from their inputs before the game changes the records.
boss_target:
        ld a,($8adc)
        or a
        ld de,72
        jp nz,charge
        ld de,44+22
        call charge
        ld a,($8ac7)
        or a
        ld de,29
        jp nz,.move
        ld a,($8ae4)
        add a,a
        inc a
        ld b,a
        ld a,($7d71)
        and b
        ld de,24+54
        jp nz,.move
        ld de,24+49+24+24
        call charge
        ld ix,$88bd
        ld b,5
.find:  bit 7,(ix+0)
        jr nz,.spawn
        ld de,56
        call charge
        ld de,11
        add ix,de
        djnz .find
        ld de,-5+14+12
        jr .move
.spawn: ld de,34+7+52+70+194+24+24+133+38
        call charge
        ld a,($7d71)
        and 32
        ld a,2
        jr z,.offset
        ld de,2
        call charge
        ld a,32
.offset:ld b,a
        ld a,($9912)
        add a,b
        ld b,a
        ld a,($7d73)
        and 63
        add a,100
        ld c,a
        ld a,b
        sub c
        jr nc,.xd
        cpl
        ld de,6
        call charge
.xd:    ld b,a
        ld a,($8895)
        add a,20
        ld c,a
        ld a,($9913)
        add a,16
        sub c
        jr nc,.yd
        cpl
        ld de,6
        call charge
.yd:    cp b
        jr z,.horiz
        jr nc,.sound
.horiz: ld de,7
        call charge
.sound: ld a,($aa32)
        or a
        ld de,33+87
        jr z,.move
        cp 4
        ld de,28+16+87
        jr z,.move
        ld de,28+11+11
        jr nc,.move
        ld de,28+11+5+87
.move:  call charge
        ld a,($9914)
        dec a
        ld de,29
        jr nz,.phase
        ld a,28
        ld de,31
.phase: call charge
        add a,44
        ld l,a
        ld h,$89
        ld a,96
        sub (hl)
        and 254
        ld d,a
        ld a,($9915)
        ld b,a
        ld a,($9912)
        add a,b
        ld e,a
        pixelad
        ld (boss_byte),hl
        ld de,128+19
        cp 200
        jr nz,.edge
        ld de,133+25
        jr .art
.edge:  cp 24
        jr nz,.art
        ld de,128+14+25
.art:   call charge
        and 4
        ld de,62+141
        jr z,.giant
        ld de,57+10+141
.giant: call charge
        ; 28 row pairs have seven ULA character-row crossings. Seven
        ; additions of 32 carry if the initial byte offset is at least 32.
        ld hl,(boss_byte)
        ld a,l
        cp 32
        ld de,37+28*(455+13)+7*32-5+30
        jp c,charge
        IFDEF HYSTERIA_128
        dec de
        dec de
        ld hl,-8
        add hl,de
        ex de,hl
        ELSE
        ld de,37+28*(455+13)+7*32-5+30-10
        ENDIF
        jp charge
boss_byte: dw 0

total EQU native_total-$6000
pair_dest: dw 0
rows_left: db 0
sampled_time:
        ; BC reads the destination, HL samples another screen byte, then
        ; BC writes the composite. Charge these stalls at the native entry.
        call charge
        ld de,0
        ld b,high(effect_dir)
        ld a,16
        ld (lookup_phase.bank+1),a
        call holds_at
        ld a,22
        ld (lookup_phase.bank+1),a
        call charge
        ld de,7018
        jp charge
        ALIGN 256
effect_dir: ds 256
dir_effect EQU effect_dir+$6000
        ENT

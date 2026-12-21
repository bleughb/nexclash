street_wait:
        nextreg $50,26
        ld (oldsp),sp
        ld sp,$1ff0
        push af
        ld a,r
        ld (rentry),a
        push bc
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (speed),a
        ; At 14 MHz both measured cores have the same read timing.
        nextreg 7,2
        push hl
        push de
        push ix
        push iy
        ; Current toggle 0 selects display 5 on the upcoming flip (1 selects 7).
        ld a,($9029)
        and 1
        rrca
        rrca
        rrca
        rrca                    ; 1 -> 16
        add a,a                 ; physical half of the 64 pattern pairs
        ld (half),a
        ld (pattern),a
        ld bc,$303b
        out (c),a
        ld iy,attrs
        ld a,($98ad)
        ld l,a
        ld h,HIGH modes
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,a                 ; 32 bytes: four eight-byte descriptors
        ld l,a
        ld h,HIGH player
        DUP 4
        call player_row
        EDUP
        DUP 3,g
        ld a,($9839+11*g)
        sub 1
        sbc a,a                 ; FF when the game's pair is enabled
        ld (enable),a
        DUP 2,i
        ld ix,$9833+11*g+3*i
        call enemy
        EDUP
        EDUP
        ld a,$ff
        ld (enable),a
        ld ix,$983a
        call small_row
        ld ix,$9845
        call small_row
        ld ix,$9850
        call small_row
        ld ix,$9854
        call small_row
        ld ix,$923c
        call small_row
        ld ix,$9240
        call small_row
        nextreg $53,11
        ; Border delay, then publish the hidden page's attributes for the flip.
        ; End on a 3.5 MHz HALT fetch boundary. The hook costs 514176
        ; master ticks beyond the original CALL, or 16068 HALT fetches.
        ld de,4436
.delay: dec de
        ld a,e
        or d
        jp nz,.delay
        ld bc,$303b
        xor a
        out (c),a
        ld hl,attrs
        ld bc,$8057
        ; 1.2: timing only. JR $+2 takes OUT (C),A's 12 T-states; the bytes go
        ; out after Ocean's own frame interrupt (publish), so the overlay follows
        ; each step of the page scroll.
        DUP 220
        ld a,(hl)
        jr $+2
        inc hl
        EDUP
        ; Fixed padding makes the window an exact multiple of 32 master ticks.
        ld bc,0
        inc de
        nop
        nop
        DUP 7
        nop
        EDUP
        pop iy
        pop ix
        pop de
        pop hl
        ld a,(rentry)
        ld b,a
        ; The capture and return instructions already contribute 15 M1 fetches.
        add a,(514176 / 32 - 15) & $7f
        xor b
        and $7f
        xor b
        ld c,a
        ld a,(speed)
        nextreg 7,a
        ld a,c
        ld r,a
        pop bc
        pop af
        ld sp,(oldsp)
        nextreg $50,255
        jp publish
player_row:
        ld a,($9830)
        add a,(hl)              ; Y offset
        inc hl
        ld b,a
        ld a,($9831)
        add a,(hl)              ; X offset
        inc hl
        ld c,a
        ld e,(hl)
        inc hl
        ld d,(hl)               ; address of Ocean's actual pose index
        inc hl
        ld a,(de)
        ld e,(hl)               ; atlas row
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        push hl
        ld hl,enable
        ld (hl),d
        call big_row
        pop hl
        ret
enemy: ld b,(ix+0)
        ld c,(ix+1)
        ld a,(ix+2)
        ld e,0
        call big_row
        ld a,(ix+0)
        add a,4
        ld b,a
        ld c,(ix+1)
        ld a,(ix+2)
        ld e,3
big_row:
        ld d,a
        and 7
        add a,a
        add a,a
        add a,e
        add a,$60
        ld h,a
        ld a,d
        rrca
        rrca
        rrca
        and 15
        add a,96
        ld e,$80
        jr draw_row
small_row:
        ld b,(ix+0)
        ld c,(ix+1)
        ld a,(ix+2)
        and 31
        add a,$60
        ld h,a
        ld a,106
        ld e,0
draw_row:
        nextreg $53,a
        ld l,0
        push bc
        ld bc,$805b
        DUP 256
        ld a,(hl)
        out (c),a
        inc l
        EDUP
        pop bc
        ld a,c
        add a,a
        add a,a
        ld c,a
        add a,32
        ld (iy+0),a
        ld a,0
        rla
        ld (iy+2),a
        ld a,c
        add a,48
        ld (iy+5),a
        ld a,0
        rla
        ld (iy+7),a
        ld a,b
        add a,a
        add a,a
        sub 16
        ld (iy+1),a
        ld (iy+6),a
        ld h,HIGH visible
        ld l,b
        ld a,(enable)
        and (hl)
        ld c,a
        ld a,(pattern)
        or $40
        ld b,a
        or c
        ld (iy+3),a
        ld a,c
        and e
        or b
        ld (iy+8),a
        ld (iy+4),$80
        ld (iy+9),$c0
        ld hl,pattern
        inc (hl)
        ld bc,10
        add iy,bc
        ret

; Ocean's $9025 is EI / HALT / DI: run it here, then send the 220 attribute
; bytes after the game's own frame interrupt, and re-arm the CALL $9025 at
; $8843 (the scroll step's wait) to this hook.
        ALIGN 16
publish:
        ei
        halt
        di
        push af
        push bc
        push hl
        nextreg $50,26
        nextreg 7,3
        ld hl,street_wait
        ld ($8844),hl
        ld bc,$303b
        xor a
        out (c),a
        ld hl,attrs
        ld bc,220*256+$57
        otir
        ld a,(speed)
        nextreg 7,a
        nextreg $50,255
        pop hl
        pop bc
        pop af
        jp $9028

        ALIGN 256
modes:  DUP 256,i
        IF (i&127)==9
        db 1+(i>>7)
        ELSEIF (i&127)==11
        db 3+(i>>7)
        ELSE
        db 0
        ENDIF
        EDUP
visible: DUP 256,i
        IF i>=9 && i<48
        db $80
        ELSE
        db 0
        ENDIF
        EDUP
        MACRO player_part y,x,frame,row,show
        db y,x
        dw frame
        db row,show,0,0
        ENDM
        ALIGN 256
player:
        player_part 0,0,$9832,0,255
        player_part 4,0,$9832,1,255
        player_part 8,0,$9832,2,255
        player_part 0,0,$9832,0,0
        MACRO split x1,x2,p1,p2
        player_part 0,x1,p1,0,255
        player_part 4,x1,p1,3,255
        player_part 5,x2,p2,0,255
        player_part 9,x2,p2,3,255
        ENDM
        split -1,0,$9104,$9124
        split 1,0,$90c9,$90e9
        split 0,-1,$918d,$91aa
        split 0,1,$9150,$916d
oldsp EQU $400
speed EQU $402
rentry EQU $403
pattern EQU $404
half EQU $405
enable EQU $406
attrs EQU $600

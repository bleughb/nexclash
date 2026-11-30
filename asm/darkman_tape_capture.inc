; Each hook replaces a figure's uncontended row and pose lookup. Record the
; caller's Y, X, pose and height at 14 MHz, within the native lookup's time.
; The CALL return address identifies both halves of the split player.
        MACRO capture name, table, operand, dest, resume, even_big, is_tiny
name:
        nextreg 7,2
        nextreg $50,122
        ld e,a
        ld a,r
        ld d,a
        pop hl                 ; Ocean replaces SP below, and already saved it
        ld h,HIGH caller_slots
        ld l,(hl)
        ld h,HIGH figures
        ld (hl),e
        inc l
        ld a,(ix+1)
        ld (hl),a
        inc l
        ld a,(ix+2)
        ld (hl),a
        inc l
        IF is_tiny
        ld a,4
        ELSE
        ld a,($b37b)
        ENDIF
        ld (hl),a
        ld a,e
        ld (dirty),a
        IF even_big
        DUP 3
        nop
        EDUP
        ELSEIF is_tiny
        DUP 13
        nop
        EDUP
        inc hl
        ELSE
        DUP 13
        nop
        EDUP
        ENDIF
        ld a,d
        sub 15+even_big
        xor d
        and 127
        xor d
        ld r,a
        nextreg $50,255
        ld a,e
        and a
        ld l,a
        ld h,0
        ld de,(operand)
        add hl,hl
        add hl,de
        ld sp,hl
        ld l,(ix+2)
        ld h,0
        ld de,table
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (dest),de
        nextreg 7,0
        jp resume
        ENDM

        ORG ROOM_ORIGIN
        capture big_even,$ab0c,$b364,$b387,$b37a,1,0
        capture big_odd,$ab0c,$b364,$b459,$b44b,0,0
        capture small_even,$aad8,$b364,$b663,$b656,0,1
        capture small_odd,$aad8,$b364,$b6f6,$b6e9,0,1

warehouse_wait:
        nextreg $50,122
        ld (old_sp),sp
        ld sp,$1ff0
        push af
        ld a,r
        ld (r_start),a
        nextreg 7,2
        push bc
        push de
        push hl
        push ix
        call draw_page
        pop ix
        pop hl
        pop de
        ld a,0
        ld a,0
        ld a,(cache_misses)
        ld a,(cache_misses)
        ld d,a
        ld e,74
        mul d,e
        ld a,(r_start)
        ld b,a
        add a,e
        add a,(43264 / 32 - 15) & 127
        xor b
        and 127
        xor b
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        ld sp,(old_sp)
        nextreg $50,255
        jp $b928
; The native OUT ran at the original tick. Switch the two page anchors
; while reproducing Ocean's eight uncontended table/operand instructions.
        MACRO finish_flip name, anchor, table, rows, ram, screen
name:   nextreg 7,2
        push af
        ld a,r
        ld h,a
        sub 15
        xor h
        and 127
        xor h
        ld h,0
        nop
        ld r,a
        pop af
        nextreg $38,$7f
        nextreg $34,anchor
        nextreg $38,$ff
        ld hl,table
        ld ($aca4),hl
        ld hl,rows
        ld ($b364),hl
        ld a,ram
        ld ($ad77),a
        ld a,screen
        ld ($ad79),a
        nextreg 7,0
        ret
        ENDM
        finish_flip switch5,0,$aa88,$abfe,$10,$17
        finish_flip switch7,64,$a988,$ab9e,$18,$1f

; Damage can temporarily choose page 5 while page 7 is displayed. Keep
; both sets of relative sprites resident. Only arm the exceptional return
; through $A060 after Ocean actually makes that temporary change.
damage5:
        ; The hidden bitmap may already have new figures since it was last
        ; displayed. Prepare that exact page before Ocean reselects it.
        nextreg $50,122
        ld (old_sp),sp
        ld sp,$1ff0
        push af
        ld a,r
        ld (r_start),a
        nextreg 7,2
        push bc
        push de
        push hl
        push ix
        call draw_page
        pop ix
        pop hl
        pop de
        ld a,(r_start)
        ld b,a
        sub 15
        xor b
        and 127
        xor b
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        ld sp,(old_sp)
        nextreg $50,255
        call $8323
        push af
        push hl
        ld a,r
        ld h,a
        nextreg 7,2
        nextreg $34,64
        nextreg $38,$7f
        nextreg $34,0
        nextreg $38,$ff
        ld a,h
        ld hl,damage_return
        ld ($a064),hl
        ld hl,$8323
        ld ($a184),hl
        ld ($a1b6),hl
        jr damage_done
damage_return:
        call $8303
        push af
        push hl
        ld a,r
        ld h,a
        nextreg 7,2
        ld a,($ad79)
        and 8
        jr z,.same
        nextreg $34,0
        nextreg $38,$7f
        nextreg $34,64
        nextreg $38,$ff
        ld a,h
        ld hl,damage5
        ld ($a184),hl
        ld ($a1b6),hl
        jr .disarm
.same:  ld a,h
.disarm:
        ld hl,$8303
        ld ($a064),hl
damage_done:
        ld h,a
        sub 8
        xor h
        and 127
        xor h
        nextreg 7,0
        ld r,a
        pop hl
        pop af
        ret
; Both the normal exit and game over call Ocean's fade setup. Retire
; the overlay inside its uncontended preamble before either screen clears.
warehouse_leave:
        nextreg 7,2
        ld a,r
        ld l,a
        nextreg $15,0
        ld a,($9fda)
        ld ($8178),a
        ld a,($b92c)
        and a
        jr z,.zero
        MACRO fade_tail turns, zero_page, adjustment, screen
        ld h,turns
.delay: dec h
        jr nz,.delay
        IF zero_page
        nop
        nop
        nop
        ELSE
        ld a,($b92c)
        ENDIF
        ld a,l
        sub adjustment
        xor l
        and 127
        xor l
        ld r,a
        ld a,1-zero_page
        and a
        ld a,screen
        ld ($8173),a
        ld hl,($815f)
        ld ($8175),hl
        nextreg 7,0
        jp $8164
        ENDM
        fade_tail 4,0,3,$40
.zero:  fade_tail 8,1,2,$c0
room_size EQU $-room_rom

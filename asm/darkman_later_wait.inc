        ORG $3800
timer:
        ; Entered by changing only the address in Ocean's CALL. Record R
        ; before any variable-time work and leave the game stack alone.
        ld ($3e92),sp
        ld sp,$3ef0
        push af
        ld a,r
        ld ($3e91),a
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
        call render
        ; CTC0 selects the next 4096-tick boundary. Eight CTC1 reads
        ; at 14 MHz resolve its phase. Each 4096 ticks displaces exactly
        ; 128 HALT fetches, so only the fixed tail contributes to R.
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
        ld de,phase_table
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        jp (hl)
phase_done:
        ld a,($3100)
        inc de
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
        ld a,($3e91)
        rlca
        add a,94
        rrca
        ld r,a
        pop af
        ld sp,($3e92)
        nextreg 7,0
        jp $941b
render:
        ; Only the chapter-five handoff calls this gateway. Ordinary fades
        ; and game-over paths keep Ocean's original entry.
        ld hl,arm_gate
        ld ($5c37),hl
        nextreg $50,26
        xor a
        ld (pending),a
        ; The upcoming physical display is the bitmap the native painters just filled.
        call begin_page
        ld ix,actors
.loop:  ld hl,(cursor)
        push ix
        pop de
        or a
        sbc hl,de
        jr z,.publish
        ld a,(ix+3)
        cp 4
        jr z,.small
        cp 5
        ld a,0
        jr nz,.large
        inc a
.large: ld (short_pose),a
        call batch_large
        jr .next
.small: ld a,(ix+0)
        cp 9
        call nc,batch_small
.next:  ld de,4
        add ix,de
        jr .loop
.publish:
        ld hl,actors
        ld (cursor),hl
        ld hl,(page_count_ptr)
        ld e,(hl)
        ld a,(BIG+26)
        cp $ca
        ld hl,$600
        jr nz,.table
        ld h,8
.table: ; Arm one copper program for the start of paper. All sprite entries
        ; are installed above the game's first drawable row.
        nextreg $62,0
        nextreg $61,0
        nextreg $60,$80
        nextreg $60,0
        nextreg $60,$34
        nextreg $60,0
        ld a,e
        or a
        jr z,.hide
        ld d,e
.sprite:
        DUP 4,i
        nextreg $60,$35+i
        ld a,(hl)
        nextreg $60,a
        inc hl
        EDUP
        nextreg $60,$79
        ld a,(hl)
        nextreg $60,a
        inc hl
        dec d
        jr nz,.sprite
.hide:  ld a,(HLIB_V_DB+1)
        sub e
        jr c,.done
        jr z,.done
        ld d,a
.clear: nextreg $60,$78
        nextreg $60,0
        dec d
        jr nz,.clear
.done:  ld a,e
        ld (HLIB_V_DB+1),a
        nextreg $60,$ff
        nextreg $60,$ff
        nextreg $62,$40
        nextreg $50,255
        ret

        ORG $3a00
phase_table:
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
        ASSERT $ <= $3e80

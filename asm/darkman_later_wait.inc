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
        call lines_left
        cp FAST_LINES
        jp c,fast               ; too late even for the CTC wait: no list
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
        ; At 14 MHz throughout: the CTC phase reads assume the 14 MHz clock phase.
        ; Only the chapter-five handoff calls this gateway. Ordinary fades
        ; and game-over paths keep Ocean's original entry.
        ld hl,arm_gate
        ld ($5c37),hl
        ; The same wipe follows chapter 6 (the ending) and game over.
        ld hl,arm6_gate
        ld ($678f),hl
        ld ($5d79),hl
        ; Their first wait shows the page the last update drew: render it too.
        ld hl,wait_gate
        ld ($6786),hl
        ld ($5d70),hl
        ; Chapter 6 runs this code with its own poses and Ocean's cyan.
        ld a,($5ba0)            ; Ocean's level number
        cp 6
        ld a,0
        ld bc,$fc00             ; level 4 yellow
        jr nz,.level
        ld a,LATER6_DELTA
        ld bc,$1f01             ; level 6 cyan
.level: ld (atlas_delta+1),a
        nextreg $43,$20
        nextreg $40,2
        ld a,b
        nextreg $44,a
        ld a,c
        nextreg $44,a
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
        call deadline
        jp c,closed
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
.table: ; Arm one copper program for the top border (line 300), after the
        ; interrupt and Ocean's flip and before paper line 0: chapter 6
        ; figures reach line 0, whose sprites the Next prepares on line 310.
        nextreg $62,0
        nextreg $61,0
        call next_frame
        nextreg $60,$81         ; WAIT line 300 ($12C)
        nextreg $60,$2c
        ; Open the sprite clip as the chapter entry does: chapter 5's last
        ; Copper program and a list-less update (closed) shut it.
        nextreg $60,$1c
        nextreg $60,2
        nextreg $60,$19
        nextreg $60,24
        nextreg $60,$19
        nextreg $60,231
        nextreg $60,$19
        nextreg $60,0
        nextreg $60,$19
        nextreg $60,143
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
        ASSERT $ <= $3a00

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

        ; Updates Ocean starts too late for a full sprite list. The play area
        ; of chapters 4 and 6 is one attribute in the figure colour, so with
        ; every sprite hidden Ocean's own bitmap shows the same picture
        ; (patch.xor-overlay-keep-ula).
        ORG $3d40
lines_left:
        ; -> A = video lines before Ocean's interrupt (line 248), 255 after it.
        ; Fixed cost on the path that returns a count.
        ld bc,$243b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        or a
        jr nz,.after
        dec b
        ld a,$1f
        out (c),a
        inc b
        in a,(c)
        sub 248
        jr nc,.after
        neg
        ret
.after: ld a,255
        ret
next_frame:
        ; After a missed interrupt Ocean flips at the next one: when the beam
        ; is already past it (line 248 on), wait for line 128 before line 300.
        ; Line 128, not 0: the Copper may start after the beam wraps to line 0.
        push hl
        push bc
        call lines_left
        pop bc
        pop hl
        inc a
        ret nz
        nextreg $60,$80
        nextreg $60,128
        ret
deadline:
        ; Carry when the lines left cannot hold another figure, this page's
        ; list (about four entries a line) and the CTC wait.
        call lines_left
        ld b,a
        ld hl,(page_count_ptr)
        ld a,(hl)
        srl a
        srl a
        add a,RESERVE_LINES
        ld c,a
        ld a,b
        cp c
        ret
closed:
        ; From the render's figure loop: this update shows no sprites.
        call hide_all
        nextreg $50,255
        ret
hide_all:
        ld hl,actors
        ld (cursor),hl
        nextreg $62,0
        nextreg $61,0
        call next_frame
        nextreg $60,$81         ; WAIT line 300, then an empty sprite clip
        nextreg $60,$2c
        nextreg $60,$1c
        nextreg $60,2
        nextreg $60,$19
        nextreg $60,255
        nextreg $60,$19
        nextreg $60,0
        nextreg $60,$ff
        nextreg $60,$ff
        nextreg $62,$40
        ret
fast:
        ; Too late for the CTC wait as well: a fixed cost instead, a whole
        ; number of HALT fetches (32 ticks), with R repaid as the timed exit does.
        ; The beam is in the bottom border (line 240 on), so closing the sprite
        ; clip now changes no visible line; no Copper program may follow it.
        ld hl,actors
        ld (cursor),hl
        nextreg $62,0
        nextreg $1c,2
        nextreg $19,255
        nextreg $19,0
        ld bc,$193b
        ld a,3
        out (c),a
        dec b
        out (c),a
        FAST_PAD
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,($3e91)
        rlca
        add a,FAST_R*2 & 255
        rrca
        ld r,a
        pop af
        ld sp,($3e92)
        nextreg 7,0
        jp $941b
        ASSERT $ <= $3e60

        ORG $3400
draw_start:
; Save only the registers which survive the native preamble. HL is
; overwritten before use in each painter. Use the SMC's own saved SP.
        MACRO capture_start op
        nextreg 7,2
        ld (op),sp
        ld sp,$2ff0
        push af
        ENDM
        MACRO capture_resume op,native,adjust
        ld a,r
        rlca
        add a,2*adjust & 255
        rrca
        ld r,a
        pop af
        ld sp,(op)
        jp native
        ENDM
cap_car:
        capture_start $8f1b
        ld hl,($8e92)
        ld ($2d00),hl
        ld a,($8eb6)
        ld ($2d01),a
        ld a,($8e9c)
        ld ($2d02),a
        DUP 9
        ld a,($2d00)
        EDUP
        DUP 4
        nop
        EDUP
        capture_resume $8f1b,$8e88,-37
car_end:
        ld ($8f13),a
        nextreg 7,0
        jp $8eb1
cap_projectile:
        capture_start $8cb6
        ld a,($8c12)
        ld ($2d04),a
        ld a,($8c1a)
        ld ($2d05),a
        ld hl,($8c3d)
        ld ($2d06),hl
        DUP 15
        ld a,($2d00)
        EDUP
        jp $+3
        capture_resume $8cb6,$8c11,-40
projectile_end:
        ld ($8cae),a
        nextreg 7,0
        jp $8c44
cap_blast:
        nextreg 7,2
        ld ($8e81),sp
        ld hl,($8e28)
        ld ($2d0a),hl
        DUP 3
        ld a,($2d00)
        EDUP
        nop
        nop
        ; AND $1f in the native preamble defines F after its three shifts.
        ld a,r
        rlca
        add a,2*-20 & 255
        rrca
        ld r,a
        jp $8e11
blast_end:
        ld ($8e78),a
        nextreg 7,0
        jp $8e2f
        MACRO scroll_entry name, src, resume
name:
        nextreg 7,2
        ld (scroll_sp),sp
        ld sp,$2ff0
        push af
        ld a,r
        ld (scroll_r),a
        ld hl,src
        ld (copy_source+1),hl
        ld hl,resume
        ld (copy_return+1),hl
        jp scroll_work
        ENDM
scroll_sp EQU $2d20
scroll_r  EQU $2d22
        scroll_entry run_scroll0,$a2b6,$8abf
        scroll_entry run_scroll1,$a2b6,$8adb
        scroll_entry run_scroll2,$a2b5,$8b34
scroll_work:
        ; $8AB4, $8AD0 and $8B29 each spend 70,088 master ticks copying
        ; 416 bytes between uncontended addresses. The faster copy pays for
        ; the live sprites. CTC0 measures coarse time. Eight CTC1 reads
        ; spaced 23 T-states apart recover the low eight bits of elapsed time.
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
        call render_lists

        ld bc,$183b
.poll:  in a,(c)
        cp 46
        jr nc,.poll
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
        DUP 20
        ld a,($2d00)
        EDUP
        DUP 3
        nop
        EDUP

        ld bc,$193b
        ld a,3
        out (c),a
        dec b
        out (c),a
        ld a,(scroll_r)
        rlca
        add a,-31*2 & 255
        rrca
        ld r,a
        pop af
        ld sp,(scroll_sp)
copy_source:
        ld hl,$a2b6
        ld de,$a115
        ld bc,416
.copy:  DUP 32
        ldi
        EDUP
        jp pe,.copy
        nextreg 7,0
copy_return:
        jp $8abf

; The live page needs one car, one projectile and up to five copies of one
; explosion pose. Upload a pose once and share its hardware pattern indices.
        INCLUDE "darkman_road_display.inc"
        ASSERT $ <= $3b00
        defs $3b00-$
phase_table:
        ; Each group accounts for another four 14 MHz T-states. The four
        ; tails spend the residue modulo four without a variable-time branch.
        DUP 64,group
        dw end_0-(5+group),end_13-(2+group)
        dw end_6-(4+group),end_7-(4+group)
        EDUP
        DUP 70
        nop
        EDUP
end_0:

        jp phase_done
        DUP 70
        nop
        EDUP
end_13:
        ld a,($2d00)
        jp phase_done
        DUP 70
        nop
        EDUP
end_6:
        inc de
        jp phase_done
        DUP 70
        nop
        EDUP
end_7:
        ld a,0
        jp phase_done
dash_data:
        DUP 24,row
        db $80,112+row,$1c,2,$19,24,$19,183
        db $80+2*25,112+row,$1c,2,$19,224,$19,231
        EDUP
        db $80,136,$1c,2,$19,24,$19,231,$ff,$ff
dash_end:
        ASSERT $ <= $4000

draw_end:

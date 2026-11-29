; Side-two walking figures, installed after the original tape CRC.
        DEVICE ZXSPECTRUMNEXT
        DEFINE TAPE_LATER
        INCLUDE "darkman_later_layout.inc"
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
; Chapter 6's BK6 checksum pad, measured on each core against Ocean's.
BK6_PAD_302 EQU 25253
BK6_PAD_303 EQU 39757
BK6_R EQU -15
; The render's deadlines (darkman_later_wait.inc), in video lines before the interrupt.
FAST_LINES EQU 8
RESERVE_LINES EQU 14
FAST_R EQU 35
END6_R EQU 35
        MACRO FAST_PAD
        inc de
        inc de
        ENDM
        MACRO BK6_FINE_302
        DUP 6
        nop
        EDUP
        ld a,0
        ld a,0
        ENDM
        MACRO BK6_FINE_303
        DUP 5
        ld a,0
        EDUP
        ENDM
        SAVEBIN "later_room.bin",room_rom,room_size
        SAVEBIN "later_setup.bin",setup,setup_size
        ORG $f100
later_clock:
        nextreg 7,0
        ret
        SAVEBIN "later_clock.bin",later_clock,$-later_clock

        ORG $250b
later_entry:
        nextreg $51,173
        jp scene
resume: nextreg $51,173
        jp installed
        defs $2548-$
bk0:
        nextreg 7,2
        call $bb43
        nextreg $51,173
        jp prepare
back:
        nextreg $51,173
        jp prepared
end_crc:
        nextreg $51,255
        ret
        defs $2570-$
wait_gate:
        nextreg 7,2
        nextreg $51,173
        jp timer
        MACRO gate name,target
name:
        nextreg 7,2
        nextreg $51,173
        jp target
        ENDM
        gate large_even,cap_le
        gate large_odd,cap_lo
        gate small_even,cap_se
        gate small_odd,cap_so
        defs $25a8-$
wipe_back:
        nextreg $51,255
        jp $816b
        defs $25c0-$
wipe_gate:
        nextreg 7,2
        nextreg $51,173
        jp wipe_start
arm_gate:
        nextreg $51,173
        jp arm
        SAVEBIN "later_gates.bin",later_entry,$-later_entry
        ORG $3000
scene:
        nextreg 7,3
        push af
        push hl
        push de
        push bc
        push ix
        push iy
        ld ($3ff0),sp
        nextreg $56,174
        nextreg $57,175
        ld sp,$fff0
        nextreg $50,26
        xor a
        ld hl,$400
        ld (hl),a
        ld de,$401
        ld bc,$bff
        ldir
        nextreg $50,255
        ld hl,resume
        push hl
        jp later_palette
        SAVEBIN "later_scene.bin",scene,$-scene
        ORG $3200
prepare:
        push af
        ld a,r
        ld ($3fe8),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld ($3fea),sp
        ; Remember both upper MMU pages while the loader is in BK0.
        ld bc,$243b
        ld a,$56
        out (c),a
        inc b
        in a,(c)
        ld ($3fec),a
        dec b
        ld a,$57
        out (c),a
        inc b
        in a,(c)
        ld ($3fed),a
        ld hl,later_entry
        ld ($5cf8),hl
        nextreg $56,174
        nextreg $57,175
        ld sp,$fff0
        ld hl,back
        push hl
        jp $d000
prepared:
        nextreg $15,0
        ld a,($3fec)
        nextreg $56,a
        ld a,($3fed)
        nextreg $57,a
        ld sp,($3fea)
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        ld de,7383
        jr nz,.delay
        ld de,21867
.delay: dec de
        ld a,d
        or e
        jp nz,.delay
        nextreg 7,3
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        jr z,.new
        DUP 21
        nop
        EDUP
        DUP 4
        jp $+3
        EDUP
        jr .padded
.new:   DUP 42
        nop
        EDUP
        ld a,0
.padded: nextreg 7,0
        pop iy
        pop ix
        pop hl
        pop de
        ld a,($3fe8)
        rlca
        add a,-15*2 & 255
        rrca
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        jp end_crc
        SAVEBIN "later_preload.bin",prepare,$-prepare
        ORG $3100
installed:
        nextreg $51,173
        nextreg $56,14
        nextreg $57,15
        ld sp,($3ff0)
        ld hl,wait_gate
        ld ($95b8),hl
        ld hl,actors
        ld (cursor),hl
        ld a,$c3
        ld ($8e15),a
        ld ($8ee5),a
        ld ($90f0),a
        ld ($9183),a
        ld hl,large_even
        ld ($8e16),hl
        ld hl,large_odd
        ld ($8ee6),hl
        ld hl,small_even
        ld ($90f1),hl
        ld hl,small_odd
        ld ($9184),hl
        pop iy
        pop ix
        pop bc
        pop de
        pop hl
        pop af
        jp repay
        ASSERT $ <= $3180
        SAVEBIN "later_install.bin",installed,$-installed
        ORG $3350
repay:
        nextreg 7,3
        ; Ocean copies four blocks inside fixed, uncontended bank 2.
        ; Use its original order and instruction semantics for overlaps and flags.
        call $a6e8
        push af
        push bc
        push de
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        jr z,new_core
        ld de,2239
.delay: dec de
        ld a,d
        or e
        jr nz,.delay
        ld a,(cursor)
        ld a,(cursor)
        ld a,(cursor)
        ld b,248
        jr recover
new_core:
        ld de,3233
.delay: dec de
        ld a,d
        or e
        jr nz,.delay
        ld a,(cursor)
        ld a,(cursor)
        ld a,(cursor)
        ld a,(cursor)
        ld a,0
        ld b,230
recover:
        ld a,r
        rlca
        add a,b
        rrca
        ld r,a
        pop de
        pop bc
        pop af
        nextreg 7,0
        ret
        SAVEBIN "later_repay.bin",repay,$-repay

        ; Chapter 6's poses, prepared during the BK6 checksum. At its start
        ; Ocean exchanges BK6 bytes $2180-$3A07 (bank 3) into bank 0 at $1950;
        ; compose that bank 0 in pages 196-197, then decode it into 184-195
        ; with the chapter 4 tables. The pad repays Ocean's 3.5 MHz checksum.
        ORG $33b0
prepare6:
        push af
        ld a,r
        ld ($3fe8),a
        push bc
        push de
        push hl
        push ix
        push iy
        ld ($3fea),sp
        ld bc,$243b
        ld a,$56
        out (c),a
        inc b
        in a,(c)
        ld ($3fec),a
        dec b
        ld a,$57
        out (c),a
        inc b
        in a,(c)
        ld ($3fed),a
        nextreg $56,0
        nextreg $57,LATER6_SOURCE
        call .page
        nextreg $56,1
        nextreg $57,LATER6_SOURCE+1
        call .page
        nextreg $56,7
        nextreg $57,LATER6_SOURCE
        ld hl,$c180
        ld de,$f950
        ld bc,$2000-$1950
        ldir
        nextreg $57,LATER6_SOURCE+1
        ld de,$e000
        ld bc,$1888-($2000-$1950)
        ldir
        nextreg $56,LATER6_SETUP
        nextreg $57,LATER6_SETUP+1
        ld sp,$fff0
        ld hl,back6
        push hl
        jp $d000
.page:  ld hl,$c000
        ld de,$e000
        ld bc,$2000
        ldir
        ret
prepared6:
        nextreg 7,0
        ld a,($3fec)
        nextreg $56,a
        ld a,($3fed)
        nextreg $57,a
        ld sp,($3fea)
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        ld de,BK6_PAD_302
        jr nz,.delay
        ld de,BK6_PAD_303
.delay: dec de
        ld a,d
        or e
        jp nz,.delay
        nextreg 7,3
        ld bc,$243b
        ld a,1
        out (c),a
        inc b
        in a,(c)
        cp $33
        jr z,.new
        BK6_FINE_302
        jr .padded
.new:   BK6_FINE_303
.padded: nextreg 7,0
        pop iy
        pop ix
        pop hl
        pop de
        ld a,($3fe8)
        rlca
        add a,BK6_R*2 & 255
        rrca
        nextreg 7,0
        ld r,a
        pop bc
        pop af
        jp end_crc
        ASSERT $ <= $3500
        SAVEBIN "later_prepare6.bin",prepare6,$-prepare6

        ; The same bytes are in the ROM image and bank 86: the gate keeps
        ; running across its own NEXTREG $51,173.
        ORG $3300
bk6:
        nextreg 7,2
        call $bb43
        nextreg $51,173
        jp prepare6
back6:
        nextreg $51,173
        jp prepared6
arm6_gate:
        nextreg $51,173
        jp arm6
wipe6_gate:
        nextreg 7,2
        nextreg $51,173
        jp wipe6_start
        ASSERT $ <= $3350
        SAVEBIN "later_bk6.bin",bk6,$-bk6
        INCLUDE "darkman_later_capture.inc"
        SAVEBIN "later_capture.bin",worker,$-worker
        INCLUDE "darkman_later_wait.inc"
        SAVEBIN "later_timer.bin",timer,$-timer

        ; The wipe after chapter 4 ($5C36) and the same wipe after chapter 6 and
        ; game over ($678E, $5D78: both a HALT before, so one timing) differ only
        ; in the HALT phase their extra time leaves: their own pad and R.
        MACRO arm_entry a_lbl, a_tgt
a_lbl:
        nextreg 7,2
        push af
        push hl
        ld a,$c3
        ld ($816b),a
        ld hl,a_tgt
        ld ($816c),hl
        pop hl
        pop af
        nextreg 7,0
        jp $ada1
        ENDM
        MACRO wipe_entry w_lbl, w_fix, w_pd
w_lbl:
        ld ($3e60),sp
        ld sp,$3ee0
        push af
        ld a,r
        ld ($3e62),a
        push hl
        push de
        push bc
        ld hl,$76fb
        ld ($816b),hl
        ld a,$f3
        ld ($816d),a
        nextreg $62,0
        nextreg $61,0
        ld hl,program
        ld bc,$243b
        ld a,$60
        out (c),a
        inc b
        ld d,end_program-program
.copy:  ld a,(hl)
        out (c),a
        inc hl
        dec d
        jr nz,.copy
        nextreg $62,$40
        nop
        nop
        w_pd
        ld a,($3e62)
        rlca
        add a,2*w_fix & 255
        rrca
        ld r,a
        pop bc
        pop de
        pop hl
        pop af
        ld sp,($3e60)
        nextreg 7,0
        jp wipe_back
        ENDM
        MACRO wipe_same
        ENDM
        MACRO wipe_end6
        nop
        ENDM

        ORG $23c0
        arm_entry arm,wipe_gate

        ORG $2400
        wipe_entry wipe_start,38,wipe_same
program:
        ; First pass of the native 192-line AND wipe, from its HALT.
        ; Raise the clip one byte at a time where the beam passes the writer.
        MACRO split row,column
        db $80,255,$80,0,$15,0,$80,row,$1c,2,$19,column,$19,231,$15,1
        db $80,row+1,$1c,2,$19,24,$19,231
        ENDM
        split 12,112
        split 80,184
        db $80,255,$15,0,$ff,$ff
end_program:
        ASSERT $ <= $2500

        SAVEBIN "later_wipe.bin",arm,$-arm

        ORG $2c80
        arm_entry arm6,wipe6_gate
        wipe_entry wipe6_start,END6_R,wipe_end6
        ASSERT $ <= actors
        SAVEBIN "later_wipe6.bin",arm6,$-arm6

; Ocean calls $BA82 with HL=destination and DE=length, with interrupts off.
; Leave its name comparison, both CRCs, unpacker and bank exchanges in place.
        DEVICE ZXSPECTRUMNEXT
        ORG $2000
work    EQU 26                  ; private MMU0 page, absent during game code
saved_r EQU 0
saved_iy EQU 1
next_data EQU 3
read:
        ld a,r                  ; one JP and this two-M1 instruction since entry
        nextreg $50,work
        ld (saved_r),a
        ld (saved_iy),iy
        push hl
        ld a,d
        or a
        jr nz,.data
        ld a,e
        cp 16
        jr nz,.data
        ld ix,6                 ; dest, return, header buffer, requested name
        add ix,sp
        ld e,(ix+0)
        ld d,(ix+1)
        ld hl,directory
.find:  ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld c,a
        or b
        jp z,.fail
        ld a,c
        cp e
        jr nz,.next
        ld a,b
        cp d
        jr z,.found
.next:  inc hl
        inc hl
        inc hl
        inc hl
        jr .find
.found: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        ld (next_data),a
        inc hl
        ld a,(hl)
        ld (next_data+1),a
        push de
        pop iy
        jr .copy
.data:  ld iy,(next_data)
.copy:  pop de                  ; the game's destination in its current bank
        ld a,(iy+0)             ; EAR sampler's final C
        ld c,a
        and $20
        or $45
        ; Bit 3 of F' also follows the final EAR state.
        bit 3,c
        jr z,.flags
        or 8
.flags: ld b,c
        ld c,a
        push bc
        pop af
        ex af,af'
        ld a,(saved_r)
        ld c,a
        add a,(iy+1)            ; modulo 128, keep R bit 7
        sub 3+3                 ; first three fetches; three after LD R,A
        xor c
        and $7f
        xor c
        push af
        ld a,(iy+2)             ; number of page spans
        push bc                 ; B contains final C
        ld bc,3
        add iy,bc
.span:  push af
        ld a,(iy+0)
        nextreg $50,a
        ld l,(iy+1)
        ld h,(iy+2)
        ld c,(iy+3)
        ld b,(iy+4)
        ldir
        ld bc,5
        add iy,bc
        pop af
        dec a
        jr nz,.span
        ld l,(hl)               ; the tape's XOR byte follows its last span
        ld h,0
        push de
        pop ix
        ld de,0
        nextreg $50,work
        ld iy,(saved_iy)
        nextreg $50,255
        ld a,1
        ld ($bb19),a            ; Ocean switches its border colour after sync
        xor a
        out ($fe),a
        pop bc
        ld c,b
        ld b,$c0
        pop af
        ld r,a
        xor a
        cp 1
        ret
.fail:  pop hl
        nextreg $50,255
        or a
        ret
; Apply menu selections only after Ocean accepted every file. The default table
; contains the original operand/opcode. Both exits have bank 7 in the top slot.
first_table EQU $100
later_table EQU $140
after_first:
        push af
        ld a,r
        push hl
        ld hl,first_table
        jr install
after_later:
        push af
        ld a,r
        push hl
        ld hl,later_table
install:
        nextreg $50,work
        ld (saved_r),a
        push de
.loop:  ld a,(hl)
        inc hl
        or a
        jr z,.done
        nextreg $56,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (de),a
        jr .loop
.done:  nextreg $56,14
        ld a,(saved_r)
        ; The original JP is one fetch. JP hook, PUSH AF, LD A,R are four.
        ; LD R,A is followed by three POPs and one JP on either exit.
        ld e,a
        sub 7                  ; saved refresh minus three, minus four final M1s
        xor e
        and $7f
        xor e
        ld e,a
        ld a,l
        cp $40
        ld a,e
        nextreg $50,255
        jr nc,.later
        ld r,a
        pop de
        pop hl
        pop af
.first_done:
        jp $84a3
.later: ld r,a
        pop de
        pop hl
        pop af
.later_done:
        jp $5b00
directory EQU $2200
        ASSERT $ <= directory
        SAVEBIN "darkman_reader.bin",read,$-read

; Level 5 prototype. One private replay of the actor batch on the complement
; of its finished ULA pixels. Bits equal on both backgrounds are opaque.
        ORG $2600
rope_rom:
RWORK EQU 26
RCLONE EQU 84
RIMAGE EQU 85
RSTACK EQU 86
PRE EQU $400
POST EQU $420
REFRESH EQU $440
ORIG_A EQU $441
SPEED EQU $442
TILE EQU $443
USED EQU $444
ATTR_P EQU $445
CANDIDATES EQU $a00
CLONED EQU $44b
LEFTCOL EQU $44c
COLCOUNT EQU $44d
ROW EQU $447
HLIB_V_DB EQU $449
HLIB_DB_HALF EQU 64
HLIB_DB_SPR0 EQU 0
ATTRS EQU $600
PIXELS EQU $900
LUT1 EQU $1000
LUT2 EQU $1100

        MACRO save_cpu base
        nextreg $50,RWORK
        ld sp,base+20
        push af
        ld a,r
        ld (REFRESH),a
        push bc
        push de
        push hl
        push ix
        push iy
        exx
        ex af,af'
        push af
        push bc
        push de
        push hl
        ld sp,$1ff0
        ENDM

        MACRO restore_cpu base
        ld sp,base
        pop hl
        pop de
        pop bc
        pop af
        ex af,af'
        exx
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        MACRO restore_r
        ld (ORIG_A),a
        ld a,(REFRESH)
        ld r,a
        ld a,(ORIG_A)
        nextreg $50,255
        ENDM

rope_begin:
        save_cpu PRE
        call adjust_r
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        ld (SPEED),a
        nextreg 7,3
        call mark_actors
        nextreg $54,RCLONE
        ld a,(CLONED)
        or a
        jr nz,.refresh
        inc a
        ld (CLONED),a
        ld hl,$c000
        ld de,$8000
        ld bc,8192
        ldir
        jr .redirect
.refresh:
        ; The scrolling background code never runs in the private pass. Restore
        ; the actor state, operands and address tables that the batch can read.
        ld hl,$c321
        ld de,$8321
        ld bc,$c41c-$c321
        ldir
        ld hl,($c4d2)
        ld ($84d2),hl
        ld hl,$cf51
        ld de,$8f51
        ld bc,4
        ldir
        ld hl,$d135
        ld de,$9135
        ld bc,$d633-$d135
        ldir
.redirect:
        ; In the private replay, a foreground store must clear actor ownership.
        ; Complement its input and output so opaque foreground ends opposite
        ; the live ULA, while transparent foreground preserves the actor.
        ld a,$c3
        ld ($838c),a
        ld ($83f1),a
        ld hl,foreground_wide
        ld ($838d),hl
        ld hl,foreground_narrow
        ld ($83f2),hl
        ld hl,rope_shadow_done
        ld ($841d),hl          ; C41C already contains JP in this copy
        nextreg $54,4
        restore_cpu PRE
        restore_r
        ld sp,($c4d2)          ; native instruction replaced at C31D
        jp $c321

adjust_r:
        ld a,(REFRESH)
        ld e,a
        sub 11                 ; reconcile entry and exit fetches
        xor e
        and $7f
        xor e
        ld (REFRESH),a
        ret

rope_end:
        save_cpu POST
        call adjust_r
        ld a,(CLONED)
        or a
        jp z,rope_resume        ; a directed snapshot can start halfway through the draw
        nextreg 7,3
        nextreg $53,RIMAGE
        ld ix,CANDIDATES
        ld iy,rows
        ld a,144                ; native row table clips below row 143
.inverse_tile:
        bit 0,(ix+0)
        jr z,.skip
        push af
        ld l,(iy+0)
        ld h,(iy+1)
        ld e,l
        ld a,h
        add a,$20
        ld d,a
        ld c,2
.half:  ld b,8
.row:   ld a,(hl)
        cpl
        ld (de),a
        inc l
        inc e
        ld a,(hl)
        cpl
        ld (de),a
        dec l
        dec e
        inc h
        inc d
        djnz .row
        call next_band
        dec c
        jr nz,.half
        pop af
.skip:  inc ix
        inc iy
        inc iy
        dec a
        jr nz,.inverse_tile
        nextreg $52,RIMAGE
        nextreg $53,RSTACK
        nextreg $56,RCLONE
        restore_cpu PRE
        nextreg $50,255        ; clipped game rows may write below $4000
        ld sp,($c4d2)
        jp $c321

rope_shadow_done:
        nextreg $50,RWORK
        ld sp,$1ff0
        nextreg $52,10
        nextreg $53,RIMAGE
        nextreg $56,12
        xor a
        ld (USED),a
        ld (TILE),a
        ld hl,ATTRS
        ld (ATTR_P),hl
        ld a,(HLIB_V_DB)
        rrca
        ld bc,$303b
        out (c),a
.tile:
        ld a,(TILE)
        ld l,a
        ld h,HIGH CANDIDATES
        bit 0,(hl)
        jr z,.next
        ld h,0
        add hl,hl
        ld de,rows
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld (ROW),hl
        call visible_tile
        jr z,.next
        ld a,(USED)
        cp 64
        jr nc,.publish
        call paint_tile
        call attributes
.next:  ld a,(TILE)
        inc a
        ld (TILE),a
        cp 144
        jr nz,.tile
.publish:
        ld hl,ATTRS
        ld a,(USED)
        call hlib_commit
        nextreg $53,11
        ld a,(SPEED)
        nextreg 7,a
rope_resume:
        restore_cpu POST
        restore_r
        ld sp,$d16d            ; native instruction at C41C
        jp $c41f

mark_actors:
        ld hl,CANDIDATES
        ld de,CANDIDATES+1
        ld bc,143
        ld (hl),0
        ldir
        ld ix,$d135
        ld b,10
.slot:  ld a,(ix+3)
        or a
        jr z,.next
        push bc
        ld hl,dimensions-3
        ld b,0
        ld c,a
        add hl,bc
        add hl,bc
        add hl,bc
        ld b,(hl)               ; width in bitmap bytes, rounded for subpixel shift
        inc hl
        ld d,(hl)               ; height
        inc hl
        ld a,(ix+1)
        bit 0,(hl)
        call nz,quarter_byte
        call mark_rect
        pop bc
.next:  ld de,5
        add ix,de
        djnz .slot
        ld ix,$d16a             ; Darkman on the rope
        ld b,3
        ld d,16
        ld a,(ix+1)
        call quarter_byte
        call mark_rect
        ld ix,$d167             ; helicopter: 36 lines + its 12-line lower part
        ld b,6
        ld d,48
        ld a,(ix+1)
        call quarter_byte
        call mark_rect
        ld ix,$cf51             ; flashing / absent actor record
        ld b,3
        ld d,48
        ld a,(ix+1)
        jp mark_rect
quarter_byte:
        srl a
        srl a
        ret
dimensions:
        db 2,24,0, 2,24,0, 3,48,0, 3,48,0, 3,48,0
        db 3,16,1, 3,16,1, 3,48,0, 2,24,0, 3,16,1
mark_rect:
        cp 32
        ret nc
        ld c,a
        srl a
        ld (LEFTCOL),a
        ld e,a
        ld a,c
        add a,b
        dec a
        cp 32
        jr c,.width
        ld a,31
.width: srl a
        sub e
        inc a
        ld (COLCOUNT),a
        ld a,(ix+0)
        and $fe
        cp 192
        ret nc
        ld c,a
        add a,d
        dec a
        sub 48
        ret c
        cp 144
        jr c,.endrow
        ld a,143
.endrow: and $f0
        ld d,a                  ; last tile row times 16
        ld a,c
        sub 48
        jr nc,.startrow
        xor a
.startrow:
        and $f0
        ld c,a
.markrow:
        ld a,(LEFTCOL)
        add a,c
        ld l,a
        ld h,HIGH CANDIDATES
        ld a,(COLCOUNT)
        ld b,a
.markcol:
        ld (hl),1
        inc l
        djnz .markcol
        ld a,c
        cp d
        ret z
        add a,16
        ld c,a
        jr .markrow

; Return NZ at the first opaque bit in this 16x16 tile.
visible_tile:
        ld e,l
        ld a,h
        add a,$20
        ld d,a
        ld c,2
.half:  ld b,8
.row:   ld a,(de)
        xor (hl)
        inc a
        ret nz
        inc e
        inc l
        ld a,(de)
        xor (hl)
        inc a
        ret nz
        dec e
        dec l
        inc h
        inc d
        djnz .row
        call next_band
        dec c
        jr nz,.half
        ret

; HL and DE point eight pixel rows below their first row in Spectrum order.
; All tile starts are on a 16-line boundary, so adding 32 cannot cross a third.
next_band:
        ld a,h
        sub 8
        ld h,a
        add a,$20
        ld d,a
        ld a,l
        add a,32
        ld l,a
        ld e,a
        ret

paint_tile:
        ld hl,(ROW)
        ld e,l
        ld a,h
        add a,$20
        ld d,a
        ld ix,PIXELS
        ld c,2
.half:
        ld b,8
.row:   call paint_byte
        inc e
        inc l
        call paint_byte
        dec e
        dec l
        inc h
        inc d
        djnz .row
        call next_band
        dec c
        jr nz,.half
        ld hl,PIXELS
        ld bc,$805b
        otir
        ret

; LUT key is (native nibble << 4) | replay nibble.
paint_byte:
        push hl
        push bc
        ld b,(hl)
        ld a,(de)
        ld c,a
        ; Read the original cell's attributes, skipping invisible cells.
        ld a,h
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        ld a,(hl)
        and 7
        jr nz,.opaque
        xor a
        ld (ix+0),a
        ld (ix+1),a
        ld (ix+2),a
        ld (ix+3),a
        jr .advance
.opaque:
        ld a,c
        swapnib
        and $0f
        ld l,a
        ld a,b
        and $f0
        or l
        ld l,a
        ld h,HIGH LUT1
        ld a,(hl)
        ld (ix+0),a
        inc h
        ld a,(hl)
        ld (ix+1),a
        ld a,c
        and $0f
        ld l,a
        ld a,b
        swapnib
        and $f0
        or l
        ld l,a
        ld a,(hl)
        ld (ix+3),a
        dec h
        ld a,(hl)
        ld (ix+2),a
.advance:
        ld bc,4
        add ix,bc
        pop bc
        pop hl
        ret

attributes:
        ld hl,(ATTR_P)
        ld a,(TILE)
        ld c,a
        and 15
        swapnib
        add a,32
        ld (hl),a
        inc hl
        ld a,0
        rla
        ld b,a
        ld a,c
        and $f0
        add a,32
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld a,(HLIB_V_DB)
        ld b,a
        ld a,(USED)
        add a,b
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(USED)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (ATTR_P),hl
        ld hl,USED
        inc (hl)
        ret

        MACRO inverse_foreground
        ld a,(hl)
        cpl
        and e
        or d
        cpl
        ld (hl),a
        ENDM

        ; The first POP DE of each row runs in the cloned game code.
foreground_wide:
        DUP 5
        inverse_foreground
        inc l
        pop de
        EDUP
        inverse_foreground
        inc h
        pop de
        DUP 5
        inverse_foreground
        dec l
        pop de
        EDUP
        inverse_foreground
        jp $c3d2

foreground_narrow:
        DUP 2
        inverse_foreground
        inc l
        pop de
        EDUP
        inverse_foreground
        inc h
        pop de
        DUP 2
        inverse_foreground
        dec l
        pop de
        EDUP
        inverse_foreground
        jp $c413

        INCLUDE "lib/hlib_commit.asm"
; hlib_beam_wait is unused by this component experiment.
hlib_line: ret
HLIB_V_PACE EQU $450
rows:
        DUP 12,ty
        DUP 16,tx
        DW $4000+((ty >> 2)*$800)+((ty & 3)*64)+tx*2
        EDUP
        EDUP
        SAVEBIN "darkman_rope.bin",rope_rom,$-rope_rom
        ORG $d000
rope_setup:
        nextreg $43,$20
        nextreg $40,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,$1f
        nextreg $44,1
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        ret
        SAVEBIN "darkman_setup.bin",rope_setup,$-rope_setup

; Clash fix off (1.1): the tape start state carries the reader, its directory and
; the cheat records, with no start-up code to map the reader's page over the ROM.
; Ocean's call maps it itself; both exits map it again for the cheat install, and
; the reader's two final jumps (.first_done, .later_done) come back here to put the
; ROM back. The exits sit in bank 2's free bytes after BOOT's loader.
        ORG $ba82
plain_call:
        nextreg $51,24
        jp read
        SAVEBIN "darkman_plain_call.bin",plain_call,$-plain_call
        ORG $bfd0
plain_exits:
plain_first:
        nextreg $51,24
        jp after_first
plain_later:
        nextreg $51,24
        jp after_later
plain_first_done:
        nextreg $51,255
        jp $84a3
plain_later_done:
        nextreg $51,255
        jp $5b00
        SAVEBIN "darkman_plain_exits.bin",plain_exits,$-plain_exits

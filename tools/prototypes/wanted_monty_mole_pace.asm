; Wanted! Monty Mole independent-play timing experiment.
; Recorded timing budgets still fail. Build with wanted_monty_mole_pace.py.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "../../asm/lib/hlib_speed.asm"
; Entry points of the checked development renderer page.
base_e_crusher equ $39fd
base_e_prepare equ $3a22
base_e_room_save equ $3c45
base_irq_end_mine equ $3b67
base_irq_mine equ $3b03
base_irq_pending equ $3be3
base_private_vector equ $3bff

        ORG $2400
        MACRO SAVE
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ENDM
        MACRO RESTORE
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ENDM
; Line clock. Elapsed calls in the main thread omit time spent inside the ISR.
line:   ld bc,$243b
.retry: ld a,$1e
        out (c),a
        inc b
        in h,(c)
        dec b
        ld a,$1f
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,$1e
        out (c),a
        inc b
        in a,(c)
        xor h
        and 1
        jr z,.stable
        dec b
        jr .retry
.stable: ld a,h
        and 1
        ld h,a
        ret
delta:  or a
        sbc hl,de
        ret nc
        ld de,312
        add hl,de
        ret
line16: add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ret
open:   call line
        ld (fgline),hl
        ld hl,(irqsum)
        ld (fgirq),hl
        ret
; DE = original duration in sixteenths of a line. Add savings to the
; signed foreground balance. IRQ corrections have their own accumulator.
close:  push de
        call line
        ld de,(fgline)
        call delta
        ld de,(fgirq)
        add hl,de
        ld de,(irqsum)
        or a
        sbc hl,de
        call line16
        ex de,hl
        pop hl
        or a
        sbc hl,de
        ld de,(fgbalance)
        add hl,de
        ld (fgbalance),hl
        ret
open_plot:
        SAVE
        call open
        RESTORE
        jp base_e_prepare
close_plot:
        SAVE
        ld a,($ecde)
        and 7
        add a,a
        ld e,a
        ld d,0
        ld hl,targets
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        call close
        RESTORE
        and $f8
        srl a
        jp $ec48
open_coal:
        SAVE
        call open
        xor a
        ld (coals),a
        RESTORE
        ld ix,$c53f
        jp $95b7
see_coal:
        push af
        ld a,(coals)
        inc a
        ld (coals),a
        pop af
        ld l,(ix+2)
        jp $95eb
close_coal:
        pop bc
        djnz .more
        SAVE
        ld a,(coals)
        ld hl,1194
        ld de,77
.loop:  or a
        jr z,.done
        add hl,de
        dec a
        jr .loop
.done:  ex de,hl
        call close
        RESTORE
        ret
.more:  jp $95c6
open_erase:
        SAVE
        call open
        RESTORE
        ld l,a
        ld h,0
        jp $8455
close_erase:
        dec hl
        dec hl
        djnz .more
        SAVE
        ld de,38
        call close
        RESTORE
        ret
.more:  jp $845f
; Measure the added ISR time. The remainder of the original handler, including
; the beeper, runs live. Its time is never counted as a drawing saving.
start_irq:
        push af
        push bc
        ld bc,$243b
        in a,(c)
        ld (irqselect),a
        pop bc
        pop af
        SAVE
        call line
        ld (irqline),hl
        ld hl,0
        ld (crushcost),hl
        RESTORE
        jp base_irq_mine
start_crush:
        SAVE
        call line
        ld (crushline),hl
        RESTORE
        jp base_e_crusher
crush_light:
        call $8e9b
        SAVE
        call line
        ld de,(crushline)
        call delta
        call line16
        ex de,hl
        ld hl,263         ; original 8E2C to return from attribute changes
        or a
        sbc hl,de
        ld (crushcost),hl
        RESTORE
        ret
finish_irq:
        SAVE
        call line
        ld de,(irqline)
        call delta
        ld de,(irqsum)
        add hl,de
        ld (irqsum),hl
        ld hl,(crushcost)
        ld de,IRQEXTRA
        or a
        sbc hl,de
        ld de,(irqbalance)
        add hl,de
        ld (irqbalance),hl
        ld a,(irqselect)
        ld bc,$243b
        out (c),a
        RESTORE
        jp base_irq_end_mine
before_halt:
        SAVE
        call open
        pop af
        push af
        nextreg 7,a
.spin:  call line
        ld de,(fgline)
        call delta
        ld de,(fgirq)
        add hl,de
        ld de,(irqsum)
        or a
        sbc hl,de
        call line16
        ex de,hl
        ld hl,(fgbalance)
        ld bc,(irqbalance)
        add hl,bc
        or a
        sbc hl,de
        bit 7,h
        jr nz,.done
        ld a,h
        or l
        jr nz,.spin
.done:  ld hl,0
        ld (fgbalance),hl
        ld (irqbalance),hl
        RESTORE
        jp $943c
; Plot from the shift routine's entry to EC44, measured on the original.
targets: dw 881,1090,1291,1496,1698,1498,1292,1091
IRQEXTRA equ 57
fgline: dw 0
fgirq:  dw 0
irqsum: dw 0
irqline: dw 0
fgbalance: dw 0
irqbalance: dw 0
crushline: dw 0
crushcost: dw 0
irqselect: db 0
coals: db 0
; Normal game interrupts remain live while the IM2 vector changes. The
; private handler only pushes AF and latches a byte in the fixed ROM view.
map_entry:
        push af
        ld a,i
        jp pe,.read
        ld a,i
.read:  push af
        jp po,.masked
        cp $c7
        jr nz,.masked
        ld a,high base_private_vector
        ld i,a
        jr .map
.masked:di
.map:   nextreg $53,26
        jp $387c
map_exit:
        ld a,($3bed)
        nextreg 7,a
        pop af
        jp po,.done
        ld i,a
        ei
        ld a,(base_irq_pending)
        or a
        jr z,.done
        di
        xor a
        ld (base_irq_pending),a
        pop af
        jp $5b5b
.done:  pop af
        ret
room_ready:
        push hl
        ld hl,0
        ld (fgbalance),hl
        ld (irqbalance),hl
        pop hl
        ld a,($9649)
        jp $9437
        SAVEBIN "monty_timing.bin",$2400,$-$2400

        ORG $2800
; The death copy is called after the gameplay display has been installed.
copy:   ld hl,$4000
        jp $d257
; The foreground only plays the ROM beeper while the death ISR animates.
; Use the original register stack and clock during this sequence.
arm:    push hl
        ld hl,death_entry
        ld ($8fa0),hl
        ld hl,death_leave
        ld ($9049),hl
        pop hl
        ld ix,$8d52
        jp $8d9b
death_entry:  push af
        push bc
        push de
        jp $8fa2
death_leave:  pop iy
        pop ix
        jp $904c
disarm: ld hl,start_irq
        ld ($8fa0),hl
        ld hl,finish_irq
        ld ($9049),hl
        ld hl,$964a
        jp $9474
plot:   SAVE
        call line
        ld (startline),hl
        RESTORE
        call $ebe0
        SAVE
        ld a,($ecde)
        and 7
        add a,a
        ld e,a
        ld d,0
        ld hl,death_targets
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
.spin:  call line
        ld de,(startline)
        call delta
        call line16
        pop de
        push de
        or a
        sbc hl,de
        jr c,.spin
        pop de
        RESTORE
        ret
startline: dw 0
death_targets: dw 869,1074,1293,1486,1696,1489,1294,1076
        SAVEBIN "monty_death.bin",$2800,$-$2800

        ORG $2a00
; The self-modified opener calls D254 immediately before switching to IM2.
; Preserve the time spent in the interruptible original screen copy.
room_copy:  push af
        push hl
        ld hl,4
        add hl,sp
        ld a,(hl)
        cp $d6
        jr nz,.normal
        inc hl
        ld a,(hl)
        cp $f7
        jr nz,.normal
        pop hl
        pop af
        ld hl,$4000
        jp $d257
.normal:pop hl
        pop af
        jp base_e_room_save
        SAVEBIN "monty_title.bin",$2a00,$-$2a00

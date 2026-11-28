; Wanted! Monty Mole independent-play timing experiment.
; Unstamped experiment. Build with wanted_monty_mole_pace.py --ctc.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "../../asm/lib/hlib_speed.asm"
; Entry points of the checked development renderer page.
base_init_display equ $640d
base_strip_entry equ $6243
base_floor_rows equ $628d
; Measured base T-states spent in dispatch outside the timed action.
DISPATCH_OVERHEAD equ 405
plot_setup_rest equ $3943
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
; CTC channels 0 and 1 count in two-base-T-state ticks.
line:   ld bc,$193b
.retry: in h,(c)
        dec b
        in l,(c)
        inc b
        in a,(c)
        cp h
        jr nz,.retry
        ld a,l
        neg
        ld l,a
        ld a,h
        neg
        ld h,a
        ret
delta:  or a
        sbc hl,de
        ret
pacing_units: srl h
        rr l
        srl h
        rr l
        ret
open:   call line
        ld (fgline),hl
        ld hl,(irqsum)
        ld (fgirq),hl
        ret
; DE = original duration in units of eight base T-states. Add savings to the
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
        call pacing_units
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
        ld hl,0
        ld (bus_sum),hl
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
        call plot_stalls
        call close
        RESTORE
        and $f8
        srl a
        jp $ec48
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
        dec sp
        dec sp
        SAVE
        ld a,(coals)
        ld hl,2090
        ld de,135
.loop:  or a
        jr z,.done
        add hl,de
        dec a
        jr .loop
.done:  ex de,hl
        call close
        RESTORE
        inc sp
        inc sp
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
        ld de,66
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
        call pacing_units
        ex de,hl
        ld hl,464         ; original 8E2C to return from attribute changes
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
        push hl
        ld de,(fgline)
        call delta
        ld de,(fgirq)
        add hl,de
        ld de,(irqsum)
        or a
        sbc hl,de
        call pacing_units
        ex de,hl
        pop hl
        ld (fgline),hl
        ld hl,(irqsum)
        ld (fgirq),hl
        ld hl,(fgbalance)
        or a
        sbc hl,de
        ld (fgbalance),hl
        ld de,(irqbalance)
        add hl,de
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
targets: dw 1519,1869,2223,2577,2935,2582,2228,1874
IRQEXTRA equ 100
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
bus_sum: dw 0
action_start_tick: dw 0
action_native: dw 0
action_elapsed: dw 0
open_coal:
        SAVE
        call open
        xor a
        ld (coals),a
        RESTORE
        ld ix,$c53f
clear_entry: jp $95b7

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
        call choose_clear
        push hl
        ld hl,0
        ld (fgbalance),hl
        ld (irqbalance),hl
        pop hl
        ld a,($9649)
        jp $9437
        ASSERT $ <= $2800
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
        call pacing_units
        pop de
        push de
        or a
        sbc hl,de
        jr c,.spin
        pop de
        RESTORE
        ret
startline: dw 0
death_targets: dw 1521,1880,2263,2600,2968,2606,2264,1883
        ASSERT $ <= $2a00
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
        ASSERT $ <= $2b00
        SAVEBIN "monty_title.bin",$2a00,$-$2a00

        ORG $2b00
; Every ordinary mine interrupt counts 64 status flags. Only the game timer
; reads these bytes during the scan (IFF is already clear). Leave AF, HL
; and BC exactly as they stand after the native final DJNZ.
scan_flags:
        ex af,af'
        push af
        ex af,af'
        push bc
        HLIB_SPEED_IN_SP
        ; On the crusher reversal the native ISR plays the ROM beeper.
        ; Its scan time is still needed before the first sound edge.
        ld a,($c52a)
        or a
        jr nz,.fast
        ld a,($c52b)
        rrca
        jr nc,.fast
        ld a,($c528)
        sub 2
        ld hl,$c529
        cp (hl)
        jr c,.sound
        jr z,.sound
.fast:  ld hl,$964c
        xor a
        ld b,64
        call .scan
        ex af,af'
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld b,0
        ex af,af'
        jp $f65b
.sound: ld hl,$964c
        xor a
        ld b,20
        call .scan
        ex af,af'
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        ld b,64-20
        ex af,af'
        jp $f653
.scan:  inc hl
        bit 7,(hl)
        jr nz,.next
        inc a
.next:  djnz .scan
        ret


; The CTC runs at the 28 MHz master clock. It measures the bus stalls
; of native-speed stack accesses interleaved with the actual game rows.
boot_measure:
        ld bc,$243b
        ld a,$85
        out (c),a
        inc b
        in a,(c)
        or 8
        nextreg $85,a
        ld bc,$193b
        ld a,$57
        out (c),a
        xor a
        out (c),a
        dec b
        ld a,7
        out (c),a
        xor a
        out (c),a
        ld sp,boot_stack_top
        call prepare_gameplay
        ld sp,(boot_sp)
trampoline: jp 0
boot_sp: dw 0

sampled_pixels:
        push af
        ld a,b
        and 3
        jr nz,.leave
        push bc
        push de
        push hl
        ld hl,(irqsum)
        ld bc,$183b
        in a,(c)
        ld e,a
        DUP 12
        push hl
        pop hl
        EDUP
        in a,(c)
        ld d,a
        ld a,e
        sub d
        sub 134
        jr c,.out
        ld e,a
        ld d,0
        ld bc,(irqsum)
        or a
        sbc hl,bc
        jr nz,.out
        ld hl,(bus_sum)
        add hl,de
        ld (bus_sum),hl
.out:   pop hl
        pop de
        pop bc
.leave: pop af
        jp base_pixels
base_pixels equ 0x3aab
plot_stalls:
        push de
        ld a,($ecde)
        and 7
        cp 5
        jr c,.shift
        neg
        add a,8
.shift: add a,a
        add a,10
        ld e,a
        ld hl,(bus_sum)
        ld d,l
        mul d,e
        ld a,h
        or a
        jr z,.divide
        ; Up to four samples. Retain the upper byte if the sum crosses 255.
        ld a,($ecde)
        and 7
        cp 5
        jr c,.high
        neg
        add a,8
.high:  add a,a
        add a,10
        add a,d
        ld d,a
.divide:ex de,hl
        ld c,0
        ld b,16
.div:   add hl,hl
        rl c
        ld a,c
        sub 8
        jr c,.next
        ld c,a
        inc l
.next:  djnz .div
        pop de
        add hl,de
        ex de,hl
        ret
; At room setup select the clear from the live pickup workload. The small
; pass leaves the game's LDIR in place. Three or more pickup draws can
; spend more on sprite updates than the native clear and the HALT allow.
choose_clear:
        push af
        push bc
        push de
        push hl
        push ix
        ld ix,$c53f
        ld b,5
        ld c,0
.slot:  ld l,(ix+0)
        ld h,0
        ld de,$964d
        add hl,de
        bit 7,(hl)
        jr z,.next
        ld a,(ix+1)
        or (ix+2)
        jr z,.next
        inc c
.next:  ld de,3
        add ix,de
        djnz .slot
        ld a,c
        cp 3
        ld hl,$95b7
        jr c,.patch
        ld hl,clear_markers
.patch: ld (clear_entry+1),hl
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
; Clear the 768 markers in address order at the caller's speed. The final
; LDI reproduces the flags of the original LDIR.
clear_markers:
        ld hl,0
        DUP 383,i
        ld ($cf54+2*i),hl
        EDUP
        ld hl,$d252
        ld (hl),0
        ld de,$d253
        ld bc,1
        ldi
        jp $95c4
        ds 16,0
boot_stack_top:
; The snapshot stub has restored I and keeps interrupts disabled here.
; Allocate the gameplay display before resuming a snapshot in the mine.
prepare_gameplay:
        call choose_clear
        ld a,i
        cp $c7
        ret nz
        HLIB_SPEED_IN_SP
        nextreg $53,26
        call base_init_display
        nextreg $54,4
        nextreg $55,5
        nextreg $53,36
        HLIB_SPEED_OUT_SP
        ret
; Time the private strip action within the existing turbo dispatch. The
; native three-row routine costs 63*C+222 base T-states (C=0 means 256).
timed_strip:
        ld a,c
        dec a
        ld e,a
        ld d,63
        mul d,e
        ld hl,222+63
        add hl,de
        ld (action_native),hl
        call start_action
        call base_strip_entry
        ld de,DISPATCH_OVERHEAD
        jr finish_action
timed_floor:
        ; The original costs 16+127*B base T-states for the two native
        ; writers on each row, including the final shorter DJNZ.
        push bc
        push de
        ld a,b
        dec a
        ld e,a
        ld d,127
        mul d,e
        ld hl,16+127
        add hl,de
        ld (action_native),hl
        call start_action
        pop de
        pop bc
        call base_floor_rows
        ld de,DISPATCH_OVERHEAD
finish_action:
        push de
        call line
        ld de,(action_start_tick)
        call delta
        ld (action_elapsed),hl
        add hl,hl
        pop de
        add hl,de
        ex de,hl
        ld hl,(action_native)
        or a
        sbc hl,de
        DUP 3
        sra h
        rr l
        EDUP
        ld de,(irqbalance)
        add hl,de
        ld (irqbalance),hl
        ret
start_action:
        call line
        ld (action_start_tick),hl
        ret
        ASSERT $ <= $386e
        SAVEBIN "monty_extra.bin",$2b00,$-$2b00

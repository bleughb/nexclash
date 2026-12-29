; Sparse 16x16 tiles. A pattern byte is two independently coloured pixels.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"
; Measured base T-states spent in dispatch outside the timed action.
DISPATCH_OVERHEAD equ 405

        ORG $2400
pace_start:
        MACRO SAVE
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ENDM
; Foreground bookkeeping can be interrupted inside the CTC reader or plot
; estimator. Publish the incoming clock before selecting turbo. Each wrapper
; still keeps its own restore value on the stack.
        MACRO FOREGROUND_SAVE
        push af
        push bc
        push de
        push hl
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        push af
        ld (timing_clock),a
        nextreg 7,3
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
open:   call net_time
        ld (fgline),hl
        ret
; Charge the native target less elapsed foreground time, in eight-T units.
close:  push de
        call net_time
        ld de,(fgline)
        call delta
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
        FOREGROUND_SAVE
        ld hl,0
        ld (bus_sum),hl
        call open
        RESTORE
        jp e_prepare
close_plot:
        FOREGROUND_SAVE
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
        FOREGROUND_SAVE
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
        FOREGROUND_SAVE
        call open
        RESTORE
        ld l,a
        ld h,0
        jp $8455
close_erase:
        dec hl
        dec hl
        djnz .more
        FOREGROUND_SAVE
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
        ld (irq_clock),a
        call line
        ld (irqline),hl
        ld hl,0
        ld (crushcost),hl
        pop af
        cp 3
        jr nz,.clock
        ; The interrupted PC is above the four saved register pairs. Only
        ; the timing wrappers and their stall estimator use timing_clock.
        ; The renderer handles its own row and prepare bursts in irq_mine.
        ld hl,8
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,pace_start-1
        or a
        sbc hl,de
        jr nc,.other
        ld hl,map_entry-1
        or a
        sbc hl,de
        jr nc,.timing
        ld hl,plot_stalls-1
        or a
        sbc hl,de
        jr nc,.other
        ld hl,choose_clear-1
        or a
        sbc hl,de
        jr c,.other
.timing:ld a,(timing_clock)
        jr .clock
.other: ld a,3
.clock: nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        jp irq_mine
start_crush:
        SAVE
        call line
        ld (crushline),hl
        RESTORE
        jp e_crusher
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
        pop af
        ld a,(irq_clock)
        nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        jp irq_end_mine
; Poll one deadline at turbo. Dividing the total elapsed time once per
; poll keeps the fractional ticks that were lost when summing short polls.
; Retire only the IRQ credit observed by the successful poll. An IRQ at
; the return boundary remains in the balance for the next update.
before_halt:
        FOREGROUND_SAVE
        call net_time
        ld (fgline),hl
.spin:  call net_time
        ld de,(fgline)
        or a
        sbc hl,de
        call pacing_units
        ex de,hl
        ld hl,(fgbalance)
        ld bc,(irqbalance)
        add hl,bc
        or a
        sbc hl,de
        ld de,(paid_irq)
        or a
        sbc hl,de
        ld de,HALT_TRIM
        add hl,de
        bit 7,h
        jr nz,.done
        ld a,h
        or l
        jr nz,.spin
.done:  ld hl,0
        ld (fgbalance),hl
        ld (paid_irq),bc
        RESTORE
        jp $943c
; A handler between the CTC and accumulator reads invalidates the pair.
; Retrying keeps that interrupt out of the foreground exactly once.
net_time:
        ld de,(irqsum)
        call line
        ld bc,(irqsum)
        ld a,b
        cp d
        jr nz,net_time
        ld a,c
        cp e
        jr nz,net_time
        or a
        sbc hl,de
        ret
; Plot from the shift routine's entry to EC44, measured on the original.
targets: dw 1519,1869,2223,2577,2935,2582,2228,1874
; Eight base T-states per unit. The fixed IRQ allowance excludes measured
; pickup/erase synchronization. HALT_TRIM is the measured residual after
; switching the poll to the faster clock.
IRQEXTRA equ 65
HALT_TRIM equ 20
fgline: dw 0
irqsum: dw 0
irqline: dw 0
fgbalance: dw 0
irqbalance: dw 0
paid_irq: dw 0
crushline: dw 0
crushcost: dw 0
irq_clock: db 0
timing_clock: db 0
irqselect: db 0
coals: db 0
bus_sum: dw 0
action_start_tick: dw 0
action_native: dw 0
action_elapsed: dw 0
open_coal:
        FOREGROUND_SAVE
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
        ld a,high private_vector
        ld i,a
        jr .map
.masked:di
.map:   nextreg $53,26
        jp dispatch_save
map_exit:
        ld a,(saved_clock)
        nextreg 7,a
        pop af
        jp po,.done
        ld i,a
        ei
        ld a,(irq_pending)
        or a
        jr z,.done
        di
        xor a
        ld (irq_pending),a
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
        ld (paid_irq),hl
        pop hl
        ld a,($9649)
        jp $9437
        ASSERT $ <= $2800
        SAVEBIN "monty_timing.bin",$2400,$-$2400

        ORG $2800
death_start:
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
pose_call:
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
title_start:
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
        jp e_room_save
        ASSERT $ <= $2a30
        SAVEBIN "monty_title.bin",$2a00,$-$2a00

        ORG $2a30
player_start:
; The outdoor yard (room $2c) already shows the player as the game's black
; ULA silhouette. A white sprite over it drew Monty twice, a frame apart, so
; outdoors the player sprite uses ink 0 (no pixels). The mine keeps white.
player_ink:
        ld a,($9649)
        cp $2c
        ld a,0
        jr z,.ink
        ld a,15
.ink:   jp plot_setup_rest.ink
        ASSERT $ <= $2b00
        SAVEBIN "monty_player.bin",$2a30,$-$2a30

        ORG $2b00
extra_start:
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
        jp e_pixels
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
; pass uses the native LDIR when grounded. Three or more pickup draws can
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
        ld hl,light_clear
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
        ld a,i                  ; IFF once: I compared as a value, P/V never used; the start-up stub keeps interrupts off here
        cp $c7
        ret nz
        HLIB_SPEED_IN_SP
        nextreg $53,26
        call init_display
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
        call strip_entry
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
        call floor_rows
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

; Jump animation adds two short foreground erases. Clear the first 128
; marker bytes with ordered word stores to leave time for their uploads.
; The remaining LDIR has the original final pointers, count and flags.
JUMP_CLEAR_BYTES equ 128
light_clear:
        push af
        ld a,($848f)
        or a
        jr nz,.jump
        pop af
        jp $95b7
.jump:  pop af
        ld hl,0
        DUP JUMP_CLEAR_BYTES/2,i
        ld ($cf54+2*i),hl
        EDUP
        ld hl,$cf54+JUMP_CLEAR_BYTES
        ld (hl),0
        ld de,$cf55+JUMP_CLEAR_BYTES
        ld bc,767-JUMP_CLEAR_BYTES
        ldir
        jp $95c4
        ASSERT $ <= $386e
        SAVEBIN "monty_extra.bin",$2b00,$-$2b00

        ORG $386e
; Enter by JP. Save IFF before mapping, using a private stack for the work.
        MACRO ENTER
        push af
        HLIB_IFF_DI
        push af
        nextreg $53,26
dispatch_save equ $
        push bc
        HLIB_SPEED_IN_ABC speed
        pop bc
        ld (saved_sp),sp
        ld sp,$7ffe
        push bc
        push de
        push hl
        push ix
        push iy
        ; The gameplay IM2 vector uses I=C7. During the mapped work the
        ; private vector just latches its interrupt. Menus keep their own mode.
        jp dispatch_args
        ld a,(hl)
        and 4
        jr z,.masked
        inc hl
        ld a,(hl)
        cp $c7
        jr nz,.masked
        ld a,high private_vector
        ld i,a
        ei
.masked:
        ENDM
        MACRO WORK
        nextreg $52,32
        nextreg $54,28
        nextreg $55,29
        nextreg $56,30
        ENDM
        MACRO LEAVE
        nop                     ; private vector stays live until the game stack is back
        nextreg $50,255
        nextreg $52,10
        nextreg $56,0
        nextreg $55,5
        nextreg $54,4
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(saved_sp)
        ld a,(speed)
        ld (saved_clock),a
        ld a,(game_data_page)
        nextreg $53,a
        jp map_exit
        nextreg 7,a
        pop af
        jp po,.disabled
        ld i,a
        ld a,(irq_pending)
        or a
        jr z,.enable
        xor a
        ld (irq_pending),a
        pop af
        jp $5b5b             ; its EI/RET resumes the dispatch continuation
.enable: pop af
        ei
        jr .done
.disabled:
        pop af
.done:
        ENDM

; Each CALL carries a two-byte action address. The shared dispatcher restores
; the game's stack, interrupt state and clock before continuing after it.
dispatch:
        ENTER
dispatch_args:
        ld hl,(saved_sp)
        ld de,4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc de
        inc de
        ld (hl),d
        dec hl
        ld (hl),e
        dec de
        dec de
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,.return
        push hl
        push de
        ld hl,($7ff8)
        ld de,($7ffa)
        ld bc,($7ffc)
        ret
.return:
        LEAVE
        ret

e_plot: push af
        push bc
        HLIB_IFF_DI
        push af
        ld bc,$243b
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (game_speed),a
        pop af
        HLIB_IFF_EI
plot_setup_rest:
        push de
        push hl
        ld hl,8
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,$8b8f
        or a
        sbc hl,de
        jp z,player_ink      ; the player's ink depends on the room
        nop                  ; keeps the following code at its 1.0 addresses
        ld a,($9649)
        cp $2c               ; outside, the game draws silhouettes in black
        jr nz,.mine
        ld hl,($ece0)
        ld a,h
        cp $62               ; the outdoor bird frames are in the bright red sky ink
        ld a,10
        jr z,.ink
        ld a,8
        jr .ink
.mine:
        ld a,15              ; the mine's ordinary figure ink is bright white
        ld hl,$8843
        or a
        sbc hl,de
        jr nz,.ink
        ld a,(ix+0)
        or a
        ld a,15
        jr nz,.ink
        ld a,(ix+9)          ; the ink sent to the enemy attribute painter
        ld b,a
        and 7
        jr z,.black
        bit 6,b
        jr z,.ink
        or 8
        jr .ink
.black: ld a,8
.ink:   ld (plot_ink),a
        ld hl,($ece2)
        ld (plot_table),hl
        ld hl,($ed14)
        ld (plot_col),hl
        ld hl,$ece3
        ld (last_src),hl
        xor a
        ld (submitted),a
        inc a
        ld (pending),a
        pop hl
        pop de
        pop bc
        pop af
        ld de,$ece4
        jp $ec18

e_end:  call dispatch
        dw end_plot
        ld a,($ecdf)
        jp $ec44
e_erase_start:
        call dispatch
        dw prepare_erase
        ld de,$ea60
        jp $8459
e_pickup_start:
        call dispatch
        dw prepare_pickup
        ld iy,$c537
        jp $9634
e_rows: ld (hl),a
publish_erase:
        ld (small_cursor),hl
        inc hl
        inc de
        ret
e_last_row:
        ld (hl),a
publish_last:
        ld (small_cursor),hl
        call finish_secondary
        ld hl,($8499)
        jp $8487
e_clear: call dispatch
        dw restore_room
        jp $c640
e_title: call dispatch
        dw reset_overlay
        ld hl,$4000
        ret
e_crusher: call dispatch
        dw draw_crusher
        jp $8e76
e_coal: ld (de),a
publish_coal:
        ld (small_cursor),de
        call finish_secondary
        inc d
        inc h
        jp $963e
e_strip: call dispatch
        dw timed_strip
        jp $90bc
e_floor:
        call dispatch
        dw timed_floor
        jp $909a

; Both paths prepare the same 48-byte scratch area. Run the game's
; original copy and carry chain with its source page still mapped.
e_prepare:
        push af
        push bc
        HLIB_SPEED_IN_ABC game_speed
prep_fast:
        pop bc
        pop af
        cp 4
        jr nc,.left
        cp 0                    ; RRA preserves the parity flag from CP
        jr z,.left
        ld ($ecdc),a
        ld hl,$ece4
        ld de,($ece0)
        ld b,16
.right_copy:
        call .pair
        ld (hl),0
        inc hl
        djnz .right_copy
        ld a,($ecdc)
        ld b,a
.right_pass:
        push bc
        ld hl,$ece4
        ld b,48
.right_bit:
        ld a,(hl)
        rra
        ld (hl),a
        inc hl
        djnz .right_bit
        pop bc
        djnz .right_pass
        jr .done
.pair:  DUP 2
        ld a,(de)
        ld (hl),a
        inc hl
        inc de
        EDUP
        ret
.left:  ld ($ecdc),a
        ld hl,$ece4
        ld de,($ece0)
        ld b,16
.left_copy:
        ld (hl),0
        inc hl
        call .pair
        djnz .left_copy
        ld a,($ecdc)
        ld b,a
        cp 0
        jr z,.done
        ld a,8
        sub b
        ld b,a
.left_pass:
        push bc
        ld hl,$ed13
        ld b,48
.left_bit:
        ld a,(hl)
        rla
        ld (hl),a
        dec hl
        djnz .left_bit
        pop bc
        djnz .left_pass
.done:  push af
        ld a,(game_speed)
        nextreg 7,a
prep_normal:
        pop af
        ret

; EC1B..EC3E. Keep both visible stores and the intervening room-copy read.
; BC advances over the source, DE over the room copy, HL over the ULA.
; The row runs at 28 MHz. The game can still take its interrupt here.
e_pixels:
        nextreg 7,3
row_fast:
        ld hl,($ece2)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push de
        ld de,($ed14)
        add hl,de
        pop de
        push bc
        ld b,d
        ld c,e
        ld a,l
        add a,$60
        ld e,a
        ld a,h
        adc a,$92
        ld d,a
        DUP 3
        ld a,(bc)
        ld (hl),a
        ld (last_src),bc
        ld a,(de)
        or (hl)
        ld (hl),a
        inc bc
        inc de
        inc hl
        EDUP
        ld d,b
        ld e,c
        pop bc
        ld hl,($ece2)
        dec hl
        dec hl
        ld ($ece2),hl
        push af
        ld a,(game_speed)
        nextreg 7,a
row_normal:
        pop af
        pop bc
        jp $ec3f

; Both interrupt handlers save AF,BC,DE first and restore IY,IX first.
; Run the game's interrupt at its own clock. The interrupted return PC
; identifies a row burst even when the handler itself plots another row.
        MACRO IRQ_ENTER continuation
        push af
        push bc
        push de
        push hl
        ld hl,8
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        call interrupt_queue
        call row_pc
        jr nc,.done
        ld a,(game_speed)
        nextreg 7,a
        ; An interrupt can arrive after the ULA store and immediately
        ; before LD (last_src),BC. Finish that publication for this ISR.
        ld a,(de)
        cp $ed
        jr nz,.done
        inc de
        ld a,(de)
        cp $43
        jr nz,.done
        ld (last_src),bc
.done:  pop hl
        pop de
        pop bc
        pop af
        push af
        push bc
        push de
        jp continuation
        ENDM
irq_mine:
        IRQ_ENTER $8fa2
irq_outside:
        IRQ_ENTER $cdf2

        MACRO IRQ_LEAVE continuation
        ; The interrupted PC lies after IY, IX, HL, DE, BC and AF.
        push af
        push de
        push hl
        ld hl,18
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        call row_pc
        jr nc,.done
        nextreg 7,3
.done:  pop hl
        pop de
        pop af
        pop iy
        pop ix
        jp continuation
        ENDM
irq_end_mine:
        IRQ_LEAVE $904c
irq_end_outside:
        IRQ_LEAVE $ce13
row_pc: ; Only these two private code ranges run game-visible work at turbo.
        ld a,d
        cp high prep_fast
        jr z,.prep
        cp high row_normal
        jr nz,.outside
.prep:  ld hl,prep_normal
        or a
        sbc hl,de
        jr z,.outside
        jr c,.row
        ld hl,prep_fast
        or a
        sbc hl,de
        jr z,.inside
        jr nc,.outside
        jr .inside
.row:   ld hl,row_fast
        or a
        sbc hl,de
        jr z,.inside
        jr nc,.outside
        ld hl,row_normal
        or a
        sbc hl,de
        jr c,.outside
        jr z,.outside
.inside: scf
        ret
.outside: or a
        ret

; The upper ROM view is backed by private writable RAM. Every completed
; visible byte publishes its source address for an interrupting scenery writer.
deferred_irq:
        push af
        ld a,1               ; a mapped section is shorter than one interrupt period
        ld (irq_pending),a
        pop af
        ei
        ret
last_src: dw $ece3
irq_pending: db 0
game_speed: db 0
plot_table: dw 0
plot_col: dw 0
plot_ink: db 0
submitted: db 0
pending: db 0
game_data_page: db 11
saved_clock: db 0
display_on: db 0
        ASSERT $ <= $3bff
        ORG $3bff
private_vector: dw deferred_irq

; The source and geometry are fixed for six eraser bytes or eight coal rows.
; Each real ULA store then publishes just its destination. Submit exactly that
; prefix before an interrupt-side writer and the remainder at the last store.
finish_secondary:
        push af
        ld a,b
        dec a
        jr z,.flush
        pop af
        ret
.flush: pop af
        call dispatch
        dw finish_small
        ret

interrupt_queue:
        ld a,(small_busy)
        or a
        ret z
        ; A store can be interrupted one instruction before its publication.
        ld hl,publish_erase
        or a
        sbc hl,de
        jr z,.from_hl
        ld hl,publish_last
        or a
        sbc hl,de
        jr z,.from_hl
        ld hl,publish_coal
        or a
        sbc hl,de
        jr nz,.sync
        ld hl,4              ; interrupted DE, below saved HL and CALL
        jr .publish
.from_hl:
        ld hl,2
.publish:
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (small_cursor),hl
.sync:  call dispatch
        dw irq_submit_small
        ret
small_busy: db 0
small_cursor: dw 0
e_room_save:
        call dispatch
        dw save_room
        jp $d25f
e_attr_start:
        push af
        ld a,(display_on)
        or a
        jr nz,.ready
        call dispatch
        dw init_display
.ready: pop af
        ld a,h
        srl a
        jp $fc1b

e_text_attr:
        call dispatch
        dw text_attr
        jp $8121
e_key_attr:
        call dispatch
        dw one_attr
        ld (hl),a
        ld ($9647),bc
        jp $93cf
e_coal_attr:
        call dispatch
        dw one_attr
        ld (hl),a
        pop hl
        ld de,$cf54
        jp $9608
e_column_attr:
        ld a,(iy+0)
.loop:  call dispatch
        dw one_attr
        ld (hl),a
        add hl,de
        djnz .loop
        jp $f719
e_crusher_light:
        call dispatch
        dw light_top
        set 6,(hl)
        inc hl
        res 6,(hl)
        inc hl
        res 6,(hl)
        jp $8ecf
e_crusher_bright:
        call dispatch
        dw light_bottom
        set 6,(hl)
        inc hl
        set 6,(hl)
        inc hl
        set 6,(hl)
        jp $8edc
rom_end:
        ASSERT rom_end+20 < $3d00

        ORG $6000
end_plot:
        WORK
        call sync_plot
        xor a
        ld (pending),a
        ret

; Consume only the bytes the interrupted plot has written. The game can erase
; an earlier byte during the interrupt. Resuming starts at the next source byte.
sync_plot:
        ld a,(pending)
        or a
        ret z
        ld a,(last_src)
        sub $e3
        ld b,a
        ld a,(submitted)
        cp b
        ret z
        ld c,a
        ld a,(plot_ink)
        call set_ink
        ld a,b
        ld (submitted),a
        ld a,c
        or a
        jr nz,.partial
        ld a,b
        cp 48
        jr nz,.partial
        ld hl,(plot_table)
        ld (row_pointer),hl
        ld hl,$ece4
        ld a,16
        ld c,3
        ld de,(plot_col)
        jp rectangle
.partial:
        ; B = exclusive end, C = the next of the 48 shifted bytes.
.byte:  push bc
        ld l,c
        ld h,0
        ld de,row_offsets
        add hl,de
        ld e,(hl)
        ld d,0
        ld hl,(plot_table)
        or a
        sbc hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(plot_col)
        add hl,de
        ex de,hl
        ld hl,byte_columns
        ld b,0
        add hl,bc
        ld a,(hl)
        add a,e
        ld e,a
        jr nc,.col
        inc d
.col:   ld hl,$ece4
        add hl,bc
        ld a,(hl)
        call paint_byte
        pop bc
        inc c
        ld a,c
        cp b
        jr c,.byte
        jp flush
row_offsets:
        DUP 48,i
        db (i/3)*2
        EDUP
byte_columns:
        DUP 48,i
        db i%3
        EDUP

prepare_erase:
        ; HL at 8456 is twice the row index. Both destination rows come from
        ; the original's backwards row table and contain three adjacent bytes.
        ld de,$ea60
        add hl,de
        ld a,($5c7b)
        rrca
        rrca
        rrca
        and 31
        ld c,a
        ld ix,small_list
        ld b,2
.row:   ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        dec hl
        ld a,c
        add a,e
        ld e,a
        jr nc,.column
        inc d
.column:
        DUP 3
        ld (ix+0),e
        ld (ix+1),d
        ld (ix+2),0
        inc ix
        inc ix
        inc ix
        inc de
        EDUP
        djnz .row
        jr start_small
prepare_pickup:
        ld a,d
        rrca
        rrca
        rrca
        and 3
        or $58
        ld h,a
        ld l,e
        ld a,(hl)
        rrca
        rrca
        rrca
        and 15
        jr nz,.colour
        ld a,8
.colour: ld (small_ink),a
        ld hl,$c537
        ld a,(hl)
        inc a
        jr nz,.live
        ld hl,zeros
.live:  ld ix,small_list
        ld b,8
.row:   ld (ix+0),e
        ld (ix+1),d
        ld a,(hl)
        ld (ix+2),a
        inc ix
        inc ix
        inc ix
        inc hl
        inc d
        djnz .row
start_small:
        ld hl,small_list
        ld (small_next),hl
        ld hl,0
        ld (small_cursor),hl
        ld (small_seen),hl
        ld a,1
        ld (small_busy),a
        ret

finish_small:
        call submit_small
        xor a
        ld (small_busy),a
        ret
; A pickup or erase interrupted between ULA writes must publish its ready
; pixels before the ISR draws. This work lies inside irqsum, so the
; foreground clock excluded it. Debit the actual dispatch in the ISR.
irq_submit_small:
        call line
        push hl
        call submit_small
        call line
        pop de
        call delta
        call pacing_units
        ld de,(DISPATCH_OVERHEAD+4)/8
        add hl,de
        ex de,hl
        ld hl,(irqbalance)
        or a
        sbc hl,de
        ld (irqbalance),hl
        ret
submit_small:
        ld hl,(small_cursor)
        ld de,(small_seen)
        or a
        sbc hl,de
        ret z
        WORK
        ld a,(small_ink)
        call set_ink
        ld ix,(small_next)
.loop:  ld e,(ix+0)
        ld d,(ix+1)
        ld a,(ix+2)
        inc ix
        inc ix
        inc ix
        push de
        call paint_byte
        pop de
        ld hl,(small_cursor)
        or a
        sbc hl,de
        jr nz,.loop
        ld (small_seen),de
        ld (small_next),ix
        jp flush

 ; Store the displaced routine's surviving registers in the dispatch frame.
; The original AF sits just above the saved IFF on the caller's stack.
result_regs:
        ld ($7ffc),bc
        ld ($7ffa),de
        ld ($7ff8),hl
        push af
        pop bc
        ld hl,(saved_sp)
        inc hl
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        ret
load_flags:
        ld hl,(saved_sp)
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        push bc
        pop af
        ld bc,($7ffc)
        ld hl,($7ff8)
        ret
restore_room:
        ; The original copies the saved attributes and bitmap in this order.
        ; Neither source touches the private page at 6000.
        call load_flags
        ld hl,$cf54
        ld de,$5800
        ld bc,768
        ldir
        ld hl,$d260
        ld de,$4000
        ld bc,6144
        ldir
        call result_regs
reset_overlay:
        nextreg $69,0
        xor a
        ld (display_on),a
        xor a
        ld (pending),a
        WORK
        jp clear_tiles

strip_entry:
        call load_flags
        dec c
        ld b,3
.copy:  push bc
        ld b,0
        push hl
        ld a,(hl)
        rlca
        ld (hl),a
        ld d,h
        ld e,l
        inc de
        ldir
        pop hl
        inc h
        pop bc
        djnz .copy
        ld (strip_result),hl
        ld hl,($7ff8)
        ld (strip_start),hl
        ld hl,(strip_result)
        call result_regs
        ld hl,(strip_start)
        ld a,($7ffc)
        inc a
        push hl
        push af
        WORK
        call sync_plot
        pop af
        pop hl
        ld (width_),a
        jp erase_strip
floor_rows:
        ; Both original stores call the game's live, self-modified AND/OR
        ; routine. The moving floor runs inside the game's interrupt.
        ld (floor_start),de
        ld hl,$9260
        add hl,de
.rows:  call $90a3
        ex de,hl
        call $90a3
        ex de,hl
        inc h
        inc d
        djnz .rows
        call result_regs
        ld a,($90a4)
        cp $2f
        ret nz
        WORK
        call sync_plot
        ld de,(floor_start)
        ld a,($7ffc)
        ld c,a
        ; Skip three empty bytes without entering the tile painter.
        ld a,(de)
        inc d
        ld b,a
        ld a,(de)
        inc d
        or b
        ld b,a
        ld a,(de)
        or b
        and c
        ret z
        dec d
        dec d
        ld a,c
        cpl
        ld (floor_mask),a
        ld a,1
        ld (mask_only),a
        ld b,3
.clear: push bc
        push de
        ld a,(floor_mask)
        call paint_byte
        pop de
        pop bc
        inc d
        djnz .clear
        xor a
        ld (mask_only),a
        jp flush

; The conveyor copies its rotated source byte across each of three pixel rows.
; At this writer the whole destination belongs to the scenery again.
draw_crusher:
        ; A snapshot can begin in the middle of gameplay, before a room save.
        ld a,(game_data_page)
        cp 11
        call z,init_display
        nextreg $54,4
        nextreg $55,5
        call load_flags
        ld iy,$c527
        ld l,(iy+1)
        ld h,0
        add hl,hl
        ld de,$ea60
        add hl,de
        push hl
        pop ix
        ld b,9
        bit 0,(iy+4)
        ld iy,$8e80
        jr z,.rows
        ld iy,$8e7a
.rows:  push bc
        ld e,(ix+0)
        ld d,(ix+1)
        dec ix
        dec ix
        ld h,0
        ld a,($c527)
        ld l,a
        add hl,de
        ex de,hl
        ld hl,$9260
        add hl,de
        DUP 3
        ld a,(iy+0)
        ld (hl),a
        ld (de),a
        inc iy
        inc hl
        inc de
        EDUP
        pop bc
        djnz .rows
        ld ($7ff6),ix
        ld ($7ff4),iy
        call result_regs
        ld a,($c527)
        ld (erasecol),a
        ld a,($c528)
        ld e,a
        ld d,0
        ld hl,$ea60
        add hl,de
        add hl,de
        ld (row_pointer),hl
        ld a,($c52b)
        and 1
        ld hl,$8e80
        jr z,.source
        ld hl,$8e7a
.source:
        ; The source is in a slot the tile cache needs. Copy all nine rows first.
        ld de,crusher
        ld bc,27
        ldir
        WORK
        ld hl,(row_pointer)
        push hl
        call sync_plot
        pop hl
        ld (row_pointer),hl
        ld a,15
        call set_ink
        ld hl,crusher
        ld a,9
        ld c,3
        ld de,(erasecol)
        jp rectangle

erase_strip:
        push hl
        ld c,3
.test_row:
        push hl
        ld a,(width_)
        ld b,a
        xor a
.test_byte:
        or (hl)
        inc hl
        djnz .test_byte
        pop hl
        or a
        jr nz,.touch
        inc h
        dec c
        jr nz,.test_row
        pop hl
        ret
.touch: pop hl
        ld b,3
.row:   push bc
        push hl
        ex de,hl
        ld a,(width_)
        ld b,a
.byte:  push bc
        push de
        xor a
        call paint_byte
        pop de
        inc de
        pop bc
        djnz .byte
        pop hl
        inc h
        pop bc
        djnz .row
        jp flush

 ; Game reads and writes its normal 6912 bytes. Timex mode 2 reads the same
; bitmap but a private attribute byte for each eight pixels on a scanline.
; Preserve the game's 6000..7fff underneath the private dispatcher first.
save_room:
        call load_flags
        ld hl,$4000
        ld de,$d260
        ld bc,6144
        ldir
        call result_regs
        ld a,($9649)
        cp $2c
        ret z
        ld a,(display_on)
        or a
        ret nz
init_display:
        nextreg $54,11
        ld a,(game_data_page)
        cp 11
        jr nz,.expand
        nextreg $55,36
        ld hl,$8000
        ld de,$a000
        ld bc,8192
        ldir
        ld a,36
        ld (game_data_page),a
.expand:
        ld hl,$5800
        ld de,$8000
.third: ld a,8
.repeat:push hl
        ld bc,256
        ldir
        pop hl
        dec a
        jr nz,.repeat
        inc h
        ld a,h
        cp $5b
        jr nz,.third
        ld a,1
        ld (display_on),a
        nextreg $69,2
        ret

; Ordinary painters still change the visible colour. The enemy's attribute
; writer only changes the logical screen. Bit-only crusher stores preserve
; the other seven bits of the independently retained scenery attribute.
text_attr:
        ; One dispatch for both rows of a whole text field.
        call load_flags
        ld de,32
.copy:  ld (hl),a
        add hl,de
        ld (hl),c
        sbc hl,de
        inc hl
        djnz .copy
        push hl
        ld hl,($7ff8)
        ld (text_start),hl
        ld hl,($7ffc)
        ld (text_count),hl
        pop hl
        call result_regs
        ld a,(display_on)
        or a
        ret z
        nextreg $54,11
        ld bc,(text_count)
        ld hl,(text_start)
        ld de,(saved_sp)
        inc de
        inc de
        inc de
        ld a,(de)
.cell:  push af
        push hl
        ld d,a
        call attr_address
        ld a,d
        call c,eight_lines
        pop hl
        push hl
        ld de,32
        add hl,de
        call attr_address
        ld a,c
        call c,eight_lines
        pop hl
        inc hl
        pop af
        djnz .cell
        ret
one_attr:
        ld a,(display_on)
        or a
        ret z
        ld de,(saved_sp)
        inc de
        inc de
        inc de
        ld a,(de)           ; original A, above IFF and original F on the game stack
attr_byte:
        ld b,a
        ld a,(display_on)
        or a
        ret z
        nextreg $54,11
        call attr_address
        ret nc
        ld a,b
        jp eight_lines
attr_address:
        ld a,h
        sub $58
        cp 3
        ret nc
        rlca
        rlca
        rlca
        or $80
        ld h,a
        scf
        ret
eight_lines:
        cp (hl)
        ret z
        DUP 7
        ld (hl),a
        inc h
        EDUP
        ld (hl),a
        ret
light_top:
        ld b,1
        jr light
light_bottom:
        ld b,7
light:  ld a,(display_on)
        or a
        ret z
        nextreg $54,11
        ld c,3
.loop:  push hl
        call attr_address
        jr nc,.next
        ld a,(hl)
        and $bf
        bit 0,b
        jr z,.write
        or $40
.write: call eight_lines
.next:  pop hl
        inc hl
        srl b
        dec c
        jr nz,.loop
        ret

; Two read-only MMU pages hold four packed-pair lookups for each ink.
; Select the ink once per shape or partial submission.
set_ink:
        ld (ink),a
        push af
        rrca
        rrca
        rrca
        and 1
        or 34
        nextreg $50,a
        pop af
        and 7
        add a,a
        add a,a
        ld (ink_page),a
        ret

; A rows, C width, DE byte column, HL source pixels. Row table runs backwards in RAM.
rectangle:
        ld (nrows),a
        ld a,c
        ld (width_),a
        ld (column),de
        ld (src),hl
.row:   ld hl,(row_pointer)
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        dec hl
        ld (row_pointer),hl
        ld hl,(column)
        add hl,de
        ex de,hl
        ld hl,(src)
        ld a,(width_)
        ld b,a
.byte:  push bc
        push de
        ld a,(hl)
        inc hl
        push hl
        call paint_byte
        pop hl
        pop de
        inc de
        pop bc
        djnz .byte
        ld (src),hl
        ld hl,nrows
        dec (hl)
        jr nz,.row
        jp flush

; DE = exact ULA address, A = 8 figure bits. Decode from the actual address,
; including a third byte which crosses a Spectrum character row at the right edge.
paint_byte:
        ld c,a
        ld a,d
        sub $40
        cp $18
        ret nc
        ld a,(de)            ; previous figure bits at this ULA address
        ld b,a
        or c
        ret z
        ld a,(mask_only)
        or a
        jr z,.bits
        ld a,b
        and c
        cp b
        ret z
        ld c,a
.bits:  ld a,c
        ld (de),a
        push bc              ; original and new occupancy
        ld h,high low_col
        ld l,e
        ld a,(hl)
        inc h
        ld l,d
        or (hl)
        ld b,a
        inc h
        ld a,(hl)
        inc h
        ld l,e
        or (hl)
        ld h,a
        ld l,b
        ld a,l
        rlca
        ld a,h
        rla
        ld b,a               ; tile index, with the pattern address in HL
        ex de,hl             ; DE = four packed pixels pairs
        ld l,b
        ld h,high counts
        pop bc               ; B old bits, C new bits
        ld a,b
        or a
        jr nz,.was_set
        inc (hl)
        jr .changed
.was_set:
        ld a,c
        or a
        jr nz,.occupied
        dec (hl)
        jr nz,.changed
        inc h                ; tile now has no colour
        ld (hl),0
        dec h
        jr .changed
.occupied:
        cp b
        jr nz,.changed
        inc h
        ld a,(ink)
        cp (hl)
        ret z                ; identical bits in a tile known to use one ink
        dec h
.changed:
        ld b,l               ; tile index
        ld a,(mask_only)
        or a
        jr z,.replacement
        ex de,hl
        ld a,(floor_mask)
        ld b,8
.maskbit:
        rlca
        jr c,.keep
        ld d,a
        bit 0,b
        ld a,(hl)
        jr nz,.clear_low
        and 15
        jr .put
.clear_low:
        and $f0
.put:   ld (hl),a
        ld a,d
.keep:  bit 0,b
        jr z,.nextbit
        inc hl
.nextbit:
        djnz .maskbit
        ; Recover the tile index from the starting pattern address, including offset wrap.
        dec hl
        add hl,hl
        ld b,h
        jr .mark
.replacement:
        inc h                ; uniform ink, or FF for a mixed tile
        ld a,c
        or a
        jr z,.clear_group
        ld a,(ink)
        cp (hl)
        jr z,.colour_ready
        ld a,(hl)
        or a
        ld a,(ink)
        jr z,.record_colour
        ld a,255
.record_colour:
        ld (hl),a
.colour_ready:
        ex de,hl
        jr .nonblank
.clear_group:
        ex de,hl
        xor a
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld (hl),a
        jr .mark
.nonblank:
        ex de,hl
        ld a,(ink_page)
        ld h,a
        ld l,c
        DUP 3
        ld a,(hl)
        ld (de),a
        inc h
        inc e
        EDUP
        ld a,(hl)
        ld (de),a
.mark:  ld l,b
        ld h,high marked
        ld a,(hl)
        or a
        ret nz
        inc (hl)
        ld a,(ndirty)
        ld l,a
        ld h,high dirty
        ld (hl),b
        inc a
        ld (ndirty),a
        ret

flush:  ld hl,ndirty
        ld a,(hl)
        or a
        ret z
        dec (hl)
        dec a
        ld l,a
        ld h,high dirty
        ld e,(hl)
        ld l,e
        ld h,high marked
        ld (hl),0
        ld h,high slots
        ld d,(hl)            ; D = slot or FF, E = tile
        ld a,e
        rrca
        ld l,0
        jr nc,.even
        ld l,128
.even:  and $7f
        add a,$80
        ld h,a
        push hl
        ld l,e
        ld h,high counts
        ld a,(hl)
        or a
        jr nz,.occupied
        pop hl
        ld a,d
        cp 255
        jr z,flush
        nextreg $34,a
        nextreg $38,0
        ld l,e
        ld h,high slots
        ld (hl),255
        ld hl,nfree
        ld a,(hl)
        inc (hl)
        ld l,a
        ld h,high freelist
        ld (hl),d
        jr flush
.occupied:
        ld a,d
        cp 255
        jr nz,.upload
        ld hl,nfree
        ld a,(hl)
        or a
        jr nz,.allocate
        pop hl
        ld hl,overflow
        inc (hl)
        jr flush
.allocate:
        dec (hl)
        dec a
        ld l,a
        ld h,high freelist
        ld d,(hl)
        ld l,e
        ld h,high slots
        ld (hl),d
.upload:
        pop hl
        ld a,d
        srl a
        jr nc,.first
        or $80
.first: ld bc,$303b
        out (c),a
        ld c,$5b
upload_bytes:
        DUP 128
        outi
        EDUP
upload_done:
        ld a,d
        nextreg $34,a
        ld a,e
        and $0f
        swapnib
        add a,32
        nextreg $35,a
        ld a,0
        adc a,0
        nextreg $37,a
        ld a,e
        and $f0
        add a,32
        nextreg $36,a
        ld a,d
        srl a
        or $c0
        nextreg $38,a
        ld a,d
        and 1
        rrca
        rrca
        or $80
        nextreg $39,a
        jp flush

clear_tiles:
        xor a
        ld (ndirty),a
        ld hl,freelist
        ld b,128
.free:  ld (hl),a
        inc l
        inc a
        djnz .free
        ld (nfree),a
        ; Free tiles already contain zeros. Clear both cached representations
        ; of each occupied tile and hide its slot before discarding the index.
        ld hl,slots
        ld b,192
.tile:  ld a,(hl)
        cp 255
        jr z,.next
        nextreg $34,a
        nextreg $38,0
        ld (hl),255
        push hl
        push bc
        ld h,high counts
        ld (hl),0
        inc h
        ld (hl),0
        ld h,high raw_low
        ld e,(hl)
        inc h
        ld d,(hl)
        push hl
        ex de,hl
        ld b,2
.half:  push hl
        DUP 8
        ld (hl),0
        inc l
        ld (hl),0
        dec l
        inc h
        EDUP
        pop hl
        ld a,l
        add a,32
        ld l,a
        djnz .half
        pop hl
        ld a,l
        rrca
        ld l,0
        jr nc,.even
        ld l,128
.even:  and 127
        or $80
        ld h,a
        ld d,h
        ld e,l
        inc de
        ld (hl),0
        ld bc,127
        ldir
        pop bc
        pop hl
.next:  inc l
        dec b
        jp nz,.tile
        ret

        ALIGN 256
raw_low:
        DUP 256,i
        db ((i&15)*2)|((i&48)<<2)
        EDUP
raw_high:
        DUP 256,i
        db $40|((i&$c0)>>3)
        EDUP
        ALIGN 256
low_col:
        DUP 256,i
        db ((i&2)<<6)|((i&32)<<1)|((i&1)<<2)
        EDUP
low_row:
        DUP 256,i
        db (i&7)<<3
        EDUP
high_row:
        DUP 256,i
        db $80|((i&$18)<<2)
        EDUP
high_col:
        DUP 256,i
        db ((i&$c0)>>3)|((i&$1c)>>2)
        EDUP
        ALIGN 256
counts: ds 256
uniform: ds 256
slots:  ds 192,255
        ALIGN 256
marked: ds 192
        ALIGN 256
dirty:  ds 192
        ALIGN 256
freelist:
        DUP 128,i
        db 127-i
        EDUP
nfree:  db 128
ndirty: db 0
overflow: db 0
saved_sp: dw 0
speed:  db 0
ink:    db 15
ink_page: db 0
column: dw 0
erasecol: dw 0
nrows:  db 0
width_: db 0
src:    dw 0
text_count: dw 0
text_start: dw 0
strip_start: dw 0
strip_result: dw 0
zeros:  ds 48,0
crusher: ds 27
mask_only: db 0
floor_mask: db 0
floor_start: dw 0
small_list: ds 24
small_next: dw 0
small_seen: dw 0
small_ink: db 0
row_pointer: dw 0
page_end:
        ASSERT page_end < $7e00

        ORG $d000
setup:  nextreg $43,$20
        nextreg $40,0
        ld hl,palette
        ld b,16
.pal:   ld a,(hl)
        nextreg $41,a
        inc hl
        djnz .pal
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $15,1
        ret
palette: db 0,2,$a0,$a2,$14,$16,$b4,$b6,0,3,$e0,$e3,$1c,$1f,$fc,$ff
setup_end:
; Retain the qualified ROM layout, including the unreachable bytes after these jumps.
        ORG dispatch
        jp map_entry
        ORG e_plot+2
        jp plot_setup_rest
        SAVEBIN "wmm_rom.bin",$386e,rom_end-$386e
        SAVEBIN "wmm_page.bin",$6000,page_end-$6000
        SAVEBIN "wmm_setup.bin",$d000,setup_end-$d000

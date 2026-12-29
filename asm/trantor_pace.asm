; Window for EA36..EAEE. The original renders one player, up to five
; objects, the particle list and an optional shield. All costs are in
; sixteenths of a 48K video line. The caller's speed scales the target.
HLIB_PACE_NL EQU 312
HLIB_V_PACE: ds 26
        INCLUDE "lib/hlib_pace.asm"

pace_target: dw 0
start_window:
        ld hl,(irq_call)
        ld (inner_irq+5),hl
        ld a,(irq_speed)
        ld (inner_irq+3),a
        ld a,$c3
        ld (inner_irq+4),a
        ld b,a
        ld hl,paced_irq
        call set_irq_mode
        jp hlib_pace_open

scroll_open:
        ld hl,6800              ; 95,200 T at the original clock
        ld (pace_target),hl
        jp start_window

pace_open:
        call start_window
        ld hl,10870             ; Composer budget less the fixed private-stack entry/exit cost
        ld a,($fb4c)
        or a
        jr z,.shield
        ld de,47
        add hl,de
.shield:ld a,($fb6b)
        or a
        jr z,.objects
        ld de,7590
        add hl,de
.objects:
        nextreg $50,31
        ld ix,$fbb8
        ld b,5
.actor: ld a,(ix+0)
        or a
        jr z,.next
        push hl
        ld l,(ix+10)
        ld h,0
        DUP 5
        add hl,hl
        EDUP
        ld a,(ix+13)
        and 1
        rlca
        rlca
        rlca
        ld e,a
        ld a,(ix+8)
        and 7
        or e
        add a,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        add hl,de
.next:  ld de,14
        add ix,de
        djnz .actor
        nextreg $50,$ff
        ld a,($fb57)
        or a
        jr z,.done
        ld de,245             ; Original particle update and random search setup
        add hl,de
        ld bc,($fb72)
        ld ix,($fb7a)
.dots:  ld a,b
        or c
        jr z,.done
        ld de,7
        bit 7,(ix+2)
        jr nz,.add
        ld de,71
.add:   add hl,de
        inc ix
        inc ix
        inc ix
        dec bc
        jr .dots
.done:  ld (pace_target),hl
        ret

pace_finish:
        ld a,(irq_speed)
        ld hl,(pace_target)
        call hlib_pace_wait
        ld hl,(inner_irq+5)
        ld b,$cd
        ; Fall through. An IRQ must see both the opcode and its target together.
set_irq_mode:
        HLIB_IFF_DI             ; read twice (card patch.iff-safe-read); was LD A,I / DI
        ld (irq_call),hl
        ld a,b
        ld (irq_thunk+4),a
        ret po
        ei
        ret

tick_if_open:
        push af
        ld a,(HLIB_V_PACE+10)
        or a
        jr z,.done
        push bc
        push de
        push hl
        call hlib_pace_tick
        pop hl
        pop de
        pop bc
.done:  pop af
        ret

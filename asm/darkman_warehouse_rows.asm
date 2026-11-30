        DEVICE ZXSPECTRUMNEXT
        DEFINE WAREHOUSE_ROWS
warehouse_tile_loop EQU $1041
        ORG $3400
        INCLUDE "darkman_load_street.inc"
        SAVEBIN "rows_supervisor.bin",load_street,$-load_street
        INCLUDE "darkman_rows_draw.inc"
        SAVEBIN "rows_rom.bin",entry,rom_end-entry
        SAVEBIN "rows_begin.bin",begin,end_begin-begin
        SAVEBIN "rows_finish.bin",first_end,end_finish-first_end
        INCLUDE "darkman_rows_switch.inc"
        SAVEBIN "rows_switch.bin",hit302,$-hit302
        ASSERT $ <= $3dd0
; Subtract the excess opcode fetches modulo 128, preserving refresh bit 7.
        MACRO rewind_m1 count
        ld a,r
        rlca
        sub 2*count
        rrca
        ld r,a
        ENDM
        INCLUDE "darkman_rows_objects_code.inc"
        ASSERT dispatch_end <= $4000
        SAVEBIN "rows_objects.bin",dispatch_start,dispatch_end-dispatch_start
; Temporary game-RAM dispatcher for core 3.02.05.
        ORG $9088
old_mid_start:
        nextreg 7,3
        cp 8
        jp c,old_low
        cp 16
        jr nc,$90c0
        push af
        rewind_m1 8
        nop
        pop af
        nextreg 7,0
old_mid_native:
        push bc
        call $a173
        pop bc
        jp $90e7
old_mid_end:
        ASSERT $ <= $90b0
        SAVEBIN "rows_old.bin",$9088,$-$9088
; Temporary game-RAM dispatcher for core 3.03.03.
        ORG $9088
new_mid_start:
        nextreg 7,3
        cp 8
        jr c,$90c3
        cp 16
        jr nc,$90c0
        push af
        rewind_m1 10
        ex (sp),hl
        ex (sp),hl
        nop
        pop af
        nextreg 7,0
new_mid_native:
        push bc
        call $a173
        pop bc
        jp $90e7
new_mid_end:
        ASSERT $ <= $90b0
        SAVEBIN "rows_new.bin",$9088,$-$9088

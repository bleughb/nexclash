; Ocean's walking engine. Original-tape layout for street.
        DEVICE ZXSPECTRUMNEXT
        DEFINE WAREHOUSE
FAMILY EQU 1
BIG EQU $9268
SMALL EQU $9543
SHADOW_ROWS EQU $97b8
BIG_TABLE EQU $99ff
SMALL_TABLE EQU $9b55
BIG_COUNT EQU 75
SMALL_COUNT EQU 15
MIN_SMALL_COUNT EQU 15
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "walk_room.bin",room_rom,room_size
        SAVEBIN "walk_dma.bin",dma_code,dma_size
        SAVEBIN "walk_setup.bin",setup,setup_size

; Alternative street checkpoint. It takes the place of the regular wait CALL.
        ORG $2600
wait_rom:
        MODULE timed_street
        INCLUDE "darkman_street_wait.inc"
        ENDMODULE
        SAVEBIN "walk_wait.bin",wait_rom,$-wait_rom

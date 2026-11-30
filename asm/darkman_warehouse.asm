; Ocean's walking engine. Original-tape layout for warehouse.
        DEVICE ZXSPECTRUMNEXT
        DEFINE WAREHOUSE
FAMILY EQU 2
BIG EQU $b34a
SMALL EQU $b625
SHADOW_ROWS EQU $abfe
BIG_TABLE EQU $ab0c
SMALL_TABLE EQU $aad8
BIG_COUNT EQU 73
SMALL_COUNT EQU 26
MIN_SMALL_COUNT EQU 26
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "walk_room.bin",room_rom,room_size
        SAVEBIN "walk_dma.bin",dma_code,dma_size
        SAVEBIN "walk_setup.bin",setup,setup_size

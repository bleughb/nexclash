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
        DEFINE TAPE_ATLAS
        DEFINE TAPE_WAREHOUSE
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        ASSERT room_rom+room_size <= $39d0  ; start of photo gates
        ASSERT hlib_dma_init == $1002       ; called by the street supervisor
        SAVEBIN "warehouse_room.bin",room_rom,room_size
        SAVEBIN "warehouse_setup.bin",setup,setup_size
        SAVEBIN "warehouse_dma.bin",dma_code,dma_size

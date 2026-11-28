; Ocean's walking engine. Original-tape layout for later.
        DEVICE ZXSPECTRUMNEXT
        DEFINE WAREHOUSE
FAMILY EQU 4
BIG EQU $8dff
SMALL EQU $90da
SHADOW_ROWS EQU $86ca
BIG_TABLE EQU $85d8
SMALL_TABLE EQU $832a
BIG_COUNT EQU 73
SMALL_COUNT EQU 44
MIN_SMALL_COUNT EQU 32
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "walk_room.bin",room_rom,room_size
        SAVEBIN "walk_dma.bin",dma_code,dma_size
        SAVEBIN "walk_setup.bin",setup,setup_size

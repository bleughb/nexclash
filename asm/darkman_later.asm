; Ocean's walking engine. Original-tape layout for later.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "darkman_later_layout.inc"
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "walk_room.bin",room_rom,room_size
        SAVEBIN "walk_dma.bin",dma_code,dma_size
        SAVEBIN "walk_setup.bin",setup,setup_size

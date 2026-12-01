        DEFINE PAINTED
        DEFINE CACHE_SPRITES
        INCLUDE "space_harrier_renderer.asm"
        SAVEBIN "sh_work.bin",work,work_end-work
        SAVEBIN "sh_setup.bin",setup,$-setup

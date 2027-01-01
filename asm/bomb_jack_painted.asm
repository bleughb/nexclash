; Bomb Jack with "Painted scenery": the hooks of asm/bomb_jack_hooks.asm with their ways into the page PAINTPG, and that page.
        DEFINE PAINTED
        INCLUDE "bomb_jack_hooks.asm"
        INCLUDE "bomb_jack_paint.asm"

        SAVEBIN "bj_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "bj_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "bj_page.bin",0x0000,p_end

; Dynamite Dan II 1.1 Enhanced colours: the same hooks and entry points with Dan's painted poses
; (games/dynamite_dan_2.md "Version 1.1"; nexclash/dynamite_dan_2_paint.py builds the pen planes and tables).
        DEFINE ENHANCED
        INCLUDE "dynamite_dan_2_hooks.asm"
        SAVEBIN "dd2e_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dd2e_setup.bin",0xD000,setup_end-0xD000

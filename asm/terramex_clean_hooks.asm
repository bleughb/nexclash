; Terramex, the build with the option "Clean scenery": the hooks of terramex_hooks.asm with CLEAN_SCENERY defined, plus the
; option's own page (asm/lib/clean_scenery.asm). The default build is assembled from terramex_hooks.asm alone.
        DEFINE CLEAN_SCENERY
        INCLUDE "terramex_hooks.asm"
        SAVEBIN "terramex_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "terramex_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin
        SAVEBIN "terramex_page.bin",CS_ORG,cs_end-CS_ORG

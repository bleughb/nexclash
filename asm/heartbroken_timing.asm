; Experimental original-timing build. The release gate still measures every gap.
        DEFINE HB_TIMING
        DEFINE HB_PRESENT
        INCLUDE "heartbroken_hooks.asm"
        SAVEBIN "hb_rom.bin",$386e,rom_end-$386e
        SAVEBIN "hb_work.bin",$c000,work_end-$c000
        SAVEBIN "hb_setup.bin",$e000,setup_end-setup

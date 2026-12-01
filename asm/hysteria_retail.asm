; Contention-paced variant for the original 48K snapshot.
        INCLUDE "hysteria_hooks.asm"
        INCLUDE "hysteria_clock.asm"
        SAVEBIN "hy_scratch.bin",$b900,scratch_end-$b900
        SAVEBIN "hy_rom.bin",$6208,rom_end-$6208
        SAVEBIN "hy_work.bin",$6000,$2000
        SAVEBIN "hy_setup.bin",setup,setup_end-setup
        SAVEBIN "hy_aux.bin",$2000,$100
        SAVEBIN "hy_claim.bin",$8100,claim_end-$8100
        SAVEBIN "hy_clock.bin",bank_start,bank_end-bank_start
        SAVEBIN "hy_kinds.bin",$d400,kinds_end-$d400

; Renegade III 1.1 Enhanced colours: the same hooks, fill calling the painted converter in the work page
; (games/renegade_3.md "Version 1.1").
        DEFINE ENHANCED
        INCLUDE "renegade_3_hooks.asm"
        SAVEBIN "r3e_hooks.bin",$2000,hooks_end-$2000
        SAVEBIN "r3e_setup.bin",setup,setup_end-setup
        SAVEBIN "r3e_wcode.bin",wcode,wcode_end-wcode

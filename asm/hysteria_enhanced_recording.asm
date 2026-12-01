; Enhanced colours for the 128K recording start: only the Enhanced blocks are saved.
        DEFINE HYSTERIA_128
        INCLUDE "hysteria_hooks.asm"
        INCLUDE "hysteria_clock.asm"
        INCLUDE "hysteria_enhanced.asm"
        SAVEBIN "he_ecode.bin",e_code_start,e_code_end-e_code_start
        SAVEBIN "he_ework.bin",e_work_start,e_work_end-e_work_start
        SAVEBIN "he_ecode2.bin",e_code2_start,e_code2_end-e_code2_start
        SAVEBIN "he_epatch.bin",epatch,epatch_end-epatch

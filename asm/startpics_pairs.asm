; The start-up picture maker with ops 17-26 (asm/startpics.asm says what each does): recipes with figures of mask and ink bytes side by
; side, made in one step.
        DEFINE MORE
        DEFINE PAIRS
        INCLUDE "startpics.asm"
        SAVEBIN "startpics_pairs_code.bin",CODE_ORG,code_end-CODE_ORG

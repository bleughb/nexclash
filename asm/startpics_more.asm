; The start-up picture maker with ops 17-24 (asm/startpics.asm says what each does): recipes that read many short pieces, take more
; than one page, or change finished pictures.
        DEFINE MORE
        INCLUDE "startpics.asm"
        SAVEBIN "startpics_more_code.bin",CODE_ORG,code_end-CODE_ORG

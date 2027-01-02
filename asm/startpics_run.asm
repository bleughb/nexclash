; The start-up picture maker with ops 17-27 (asm/startpics.asm says what each does): recipes that call a routine, the game's own or one of the
; engine's, for pictures that stand in the game packed, as run lengths or in tables of its own.
        DEFINE MORE
        DEFINE PAIRS
        DEFINE RUN
        INCLUDE "startpics.asm"
        SAVEBIN "startpics_run_code.bin",CODE_ORG,code_end-CODE_ORG

; Enduro Racer, "Painted scenery" with "Enhanced movement" (nexclash/enduro_racer_painted.py, games/enduro_racer.md): the source of the painted
; hooks and of the pack's reader once more, with MOVE, and the page of the pictures in between. The three pages lie in the .nex where Layer 2's pictures
; come later; mv_look (enduro_racer_pages.asm) puts them in the places of the others when the line is on and the core has the DMA's second dimension.
        DEFINE MOVE
        INCLUDE "enduro_racer_painted.asm"
        INCLUDE "enduro_racer_move.asm"

        MMU 1,PG_HOOK
        SAVEBIN "enduro_racer_ahead.bin",hooks_org,page_end - hooks_org
        MMU 7,PG_READ
        SAVEBIN "enduro_racer_reader.bin",0xE000,pack_end - 0xE000; not-address: the page in slot 7
        SAVEBIN "enduro_racer_reader_way.bin",PACKRUN,3
        MMU 7,PG_MOVE
        SAVEBIN "enduro_racer_move.bin",0xE000,move_end - 0xE000; not-address: the page in slot 7

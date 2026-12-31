; Chase H.Q., "Painted scenery" and "Enhanced movement". games/chase_hq.md says how it works. Three pages of code and the page of the alternate ROM:
; the drawing code at slots 2 and 3 (PG_CODE), the pack's reader at slot 7 (PG_READ), the doors at 0x2000.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "chase_hq_shared.asm"
        INCLUDE "chase_hq_work.asm"
        INCLUDE "chase_hq_hook.asm"
        SAVEBIN "chase_hq_painted_hook.bin", 0x2000, hook_end - 0x2000
        ORG 0x4000
        INCLUDE "chase_hq_view.asm"
        INCLUDE "chase_hq_road.asm"
        INCLUDE "chase_hq_things.asm"
        INCLUDE "chase_hq_fx.asm"
        INCLUDE "chase_hq_tables.asm"
        INCLUDE "chase_hq_run.asm"
        INCLUDE "chase_hq_sound.asm"
        INCLUDE "chase_hq_music.asm"
        INCLUDE "chase_hq_state.asm"
        INCLUDE "chase_hq_cells.asm"
code_end:
        ASSERT $ <= 0x8000
        SAVEBIN "chase_hq_painted_code.bin", 0x4000, code_end - 0x4000
        MMU 7,PG_SCR
        INCLUDE "chase_hq_screens.asm"
        SAVEBIN "chase_hq_painted_scr.bin", 0xE000, scr_end - 0xE000
        MMU 7,PG_SPK
        INCLUDE "chase_hq_speech.asm"
        SAVEBIN "chase_hq_painted_say.bin", 0xE000, speech_end - 0xE000
        MMU 7,PG_READ
        INCLUDE "chase_hq_pack.asm"
        SAVEBIN "chase_hq_painted_pack.bin", 0xE000, pack_end - 0xE000
        SAVEBIN "chase_hq_painted_way.bin", PACKRUN, 3

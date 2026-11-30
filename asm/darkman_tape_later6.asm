; Chapter 6's pose decoder: the chapter 4 tables over bank 0 as Ocean
; exchanges it for chapter 6 (composed by darkman_tape_later.asm prepare6).
        DEVICE ZXSPECTRUMNEXT
        DEFINE TAPE_LATER
        DEFINE TAPE_LATER6
        INCLUDE "darkman_later_layout.inc"
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
later_clock EQU $f100             ; after the RET above, never reached
        SAVEBIN "later6_setup.bin",setup,setup_size

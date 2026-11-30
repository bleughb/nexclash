; Ocean's walking engine. Original-tape layout for street.
        DEVICE ZXSPECTRUMNEXT
        DEFINE WAREHOUSE
FAMILY EQU 1
BIG EQU $9268
SMALL EQU $9543
SHADOW_ROWS EQU $97b8
BIG_TABLE EQU $93ff
SMALL_TABLE EQU $9555
BIG_COUNT EQU 75
SMALL_COUNT EQU 15
MIN_SMALL_COUNT EQU 15
        DEFINE TAPE_ATLAS
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "tape_setup.bin",setup,setup_size
        ORG $3400
        INCLUDE "darkman_load_street.inc"
        SAVEBIN "tape_supervisor.bin",load_street,$-load_street
        INCLUDE "darkman_tape_crc.inc"
        SAVEBIN "tape_crc.bin",crc_header,$-crc_header

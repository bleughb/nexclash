; Synthetic adapter for exercising the shared menu without game data.
    DEVICE NOSLOT64K
    OPT --zxnext
    ORG $8000
    INCLUDE "shortcut.inc"
    di
    ld sp,$9ff0
    ld a,$38
    ld hl,$5800
    ld de,$5801
    ld bc,767
    ld (hl),a
    ldir
    ld a,$aa
    ld ($4000),a
poll_keys:
    push af
    pause_chord continue_game
    push bc
    push de
    push hl
    ld bc,$243b
    in a,(c)
    push af
    call menu
    pop af
    ld bc,$243b
    out (c),a
    ld hl,resumes
    inc (hl)
    pop hl
    pop de
    pop bc
continue_game:
    pop af
    jr poll_keys
    ASSERT $ <= $8100
    ds $8100-$
resumes: db 0
setting: db 0

; The example retains its private stack and executes from bank 2 throughout.
BACKUP_PAGE equ 89
MENU_KEY_MASK equ 7
    MACRO pause_sound
    ; The fixture has no sound source.
    ENDM
    MACRO resume_sound
    ENDM
    MACRO draw_settings
    ld a,(setting)
    ld de,$5800+32*13+26
    call state
    ENDM
    MACRO handle_settings
    ld a,$f7
    in a,($fe)
    bit 2,a
    jr nz,.keep
    ld a,(setting)
    xor 1
    ld (setting),a
    draw_settings
    call release
.keep:
    ENDM
    INCLUDE "runtime.inc"
home_art:
    DUP 48
    db $ff,0
    EDUP
    DUP 6
    db $ff,$38
    EDUP
options_art:
    DUP 48
    db $ff,0
    EDUP
    DUP 6
    db $ff,$17
    EDUP
menu_palette: db 0,0, $03,0, $1c,0, $1f,0, $e0,0, $e3,0, $fc,0, $ff,0
    ASSERT $ < $9f00

; Cobra Enhanced colours (1.5): the coloured sprites' palette and the painted instrument panel on the tilemap's
; rows 22-27 (page 42 at 0xC000). Built by nexclash/cobra_enhanced.py with the sprite and panel palettes it writes
; beside it. The painted stages are Painted scenery's (asm/cobra_scenery_display.asm, page 43): this page never
; draws them. The tilemap is shared with Painted scenery's ground (rows 20-21): the clip window shows the rows of the
; options that are on (s_scen, Painted scenery's state in bank 2, read here while slot 5 holds the game's page).
    device zxspectrumnext
    INCLUDE "bridge.inc"        ; e_cfg, s_scen: the bridge's state bytes (nexclash/cobra_enhanced.py writes it)
    org $c000
    jp map_entry                ; 0xC000: DrawMap's epilogue, once a game update (interrupts off)
    jp refresh_hud              ; 0xC003: the snake, duck and life counter changed (interrupts off)
; Both run in Cobra's DI draw pass, or with interrupts turned off by the bridge. Stack remains in original RAM.
    macro save
    push af
    push bc
    push de
    push hl
    push ix
    ld bc,$243b
    ld a,7
    out (c),a
    inc b
    in a,(c)
    and 3
    ld (speed),a
    nextreg 7,3
    endm
leave:
    nextreg $52,10
    nextreg $55,5
    nextreg $57,1
    ld a,(speed)
    nextreg 7,a
    pop ix
    pop hl
    pop de
    pop bc
    pop af
    ret

map_entry:
    save
    ld a,($fcdd)
    ld b,a
    ld a,(stage)
    cp b
    call nz,init_stage
    call hud_update
    nextreg $6b,$81
    jp leave

; A new round's stage (or the first): the sprites' palette, the panel's tiles, palette and map, and the tilemap.
init_stage:
    ld a,b
    ld (stage),a
    nextreg $43,$20
    nextreg $40,0
    ld hl,sprite_pal
    ld b,16
    call upload_palette
    nextreg $43,$30
    nextreg $40,16
    ld hl,hud_pal
    ld b,15
    call upload_palette
    nextreg $52,14              ; bank 7: the tilemap at $5400
    ld hl,$5400+22*80+7*2       ; ULA x24 = tilemap column 7
    ld de,48                    ; E tile number
    ld c,6
.hrow:
    ld b,27
.hcell:
    ld (hl),e
    inc hl
    ld (hl),$10                 ; HUD palette 1
    inc hl
    inc e
    djnz .hcell
    add hl,26                   ; (40 - 27) * 2
    dec c
    jr nz,.hrow
    nextreg $52,10
    nextreg $6c,0
    nextreg $6e,$94
    nextreg $6f,$80
    nextreg $4c,15
    ld a,(s_scen)               ; Painted scenery's ground (rows 20-21) shows too while it has this stage
    or a
    ld a,176
    jr z,.clip
    ld a,160
.clip:
    nextreg $1c,8
    nextreg $1b,28
    nextreg $1b,135
    nextreg $1b,a
    nextreg $1b,223
    nextreg $2f,0
    nextreg $30,0
    nextreg $31,0
    ld a,255
    ld (old_weapon),a
    ret

upload_palette:
    ld a,(hl)
    inc hl
    nextreg $44,a
    ld a,(hl)
    inc hl
    nextreg $44,a
    djnz upload_palette
    ret

refresh_hud:
    save
    ld a,255                    ; picking up the same weapon refills the duck
    ld (old_weapon),a
    call hud_update
    jp leave

HUD_PAGE equ 60                 ; the panel's four pictures, one a weapon: pages 60-63
    include "cobra_enhanced_hud.asm"
hud_pal: incbin "hudpal.bin"
speed: db 0
stage: db 255
sprite_pal: incbin "palette.bin"
    savebin "display.bin",$c000,$-$c000

; Cobra Enhanced colours and Painted scenery (1.5): the game-side trampolines in bank 2's free run 0xAE36-0xAF0F,
; and the clipped-plane fit check in the hook page (0x5F40). Built by nexclash/cobra_enhanced.py.
; The two options are separate toggles of the .nxc, so the bytes each one writes are its own: Enhanced colours' part
; of the run (bridge_e, 0xAE36 on) and Painted scenery's (bridge_s, after it) never overlap, and neither changes a
; byte the other changes. Each part is all zero in a build without its option (the sprite build's bytes there).
; Each reads the other's one state byte: e_cfg (1 in a build with Enhanced colours), s_scen (1 while Painted
; scenery shows this round's stage). Both are read only where slot 5 holds bank 2 (the game's own mapping).
    device zxspectrumnext
    INCLUDE "lib/hlib_iff.asm"       ; macros only
    org $ae36
; ---- Enhanced colours: the panel, the coloured sprites' palette and the tilemap's panel rows (page 42) ----
bridge_e:
e_cfg:  db 1                    ; 1: this build has Enhanced colours (the reading side's test; 0 is the sprite build)
e_map:                          ; 0x9D0B, DrawMap's epilogue (JP here): the panel, once a game update, interrupts off
    ld iy,$fcb0                 ; displaced
    nextreg $56,42
    call $c000
    nextreg $56,0
    ret
e_duck:                         ; 0xA241 (JP here): the snake and duck attributes, then the panel
    ld de,$1311
    call $a260
    jr e_hud
e_life:                         ; 0x8EA4 (CALL here): the life counter's store, then the panel
    ld ($fcd8),a
    ; DrawPic and the life-loss sequence may have interrupts enabled. The IM2 vector and handler must see the game
    ; pages for the whole interrupt.
e_hud:
    push af
    HLIB_IFF_DI                 ; read twice (card patch.iff-safe-read)
    push af
    nextreg $56,42
    call $c003
    nextreg $56,0
    pop af
    jp po,.disabled
    pop af
    ei
    ret
.disabled:
    pop af
    ret
e_off:  nextreg $69,0           ; Layer 2 and the tilemap off for a text screen
    nextreg $6b,0
    ret
e_sprint:                       ; 0x8F15, GameOver's CALL Sprint (CALL here): Sprint consumes the return address
    call e_off
    jp $a369
e_swap:                         ; 0x8F2F, LevelComplete's CALL SwapInGameMap (CALL here)
    call e_off
    jp $a91b
e_round:                        ; 0x8DDD, PlayGameNoReset (JP here, as the sprite build's JP 0x3962)
    call e_off
    jp $3962                    ; the sprite build's round-start hook
bridge_e_end:
    savebin "bridge_e.bin",bridge_e,bridge_e_end-bridge_e

; ---- Painted scenery: the stage's picture on Layer 2 and its ground on the tilemap (page 43), read from the .nxb ----
bridge_s:
s_scen: db 0                    ; 1 while the stage pages hold this round's stage (s_round sets it at each round start)
s_cap:                          ; 0x9E24, BuildScrollCode's LD HL,($8BF6) (CALL here): the ground's x, for the picture
    ld hl,($8bf6)
    nextreg $56,43
    call $c00c
    nextreg $56,0
    ret
s_ground:                       ; 0x9D10, DrawGround's CALL PushGroundGraphics (CALL here)
    call $9d53                  ; PushGroundGraphics, before the game rotates its PUSH opcodes
    nextreg $56,43
    call $c003
    nextreg $56,0
    ret
s_stars:                        ; 0x8E48, MainLoop's CALL DrawStars (CALL here), straight after DrawMap
    nextreg $56,43
    call $c000                  ; the picture: stars erased, the stage's first use, the new stripes, Layer 2 on
    nextreg $56,0
    call $a04d                  ; DrawStars
    nextreg $56,43
    call $c006                  ; the stars shown through the picture
    nextreg $56,0
    ret
s_round:                        ; 0x8DF9, PlayGameNoReset's CALL SetupRound (CALL here): RoundNumber is this round's
    push af
    HLIB_IFF_DI                 ; interrupts may be on: the reader maps slot 7, where the IM2 jump is
    push af
    nextreg $56,43
    call $c009                  ; Layer 2 and the tilemap off; the stage read from the .nxb unless the pages hold it
    nextreg $56,0
    pop af
    jp po,.disabled
    ei
.disabled:
    pop af
    jp $9a17                    ; SetupRound
s_over:                         ; 0x8F08, the death sequence's POP AF / JR Z,GameOver (JP here): off before GAME UNDER
    pop af
    jp nz,$8f0b                 ; the instruction after the JR
    call s_off
    jp $8f15                    ; GameOver
s_level:                        ; 0x8F32, LevelComplete's INC (IY+$2C) (JP here)
    inc (iy+$2c)
    call s_off
    jp $8f35
s_off:  nextreg $69,0
    nextreg $6b,0
    ret
bridge_s_end:
    ASSERT bridge_s_end <= $af10    ; the game's own bytes start at 0xAF10
    savebin "bridge_s.bin",bridge_s,bridge_s_end-bridge_s

; Some of Ingrid's runtime poses start halfway through a drawn frame and span
; its neighbour. A clipped draw must fit in the chosen plane from start to end.
; At this point HL is the signed offset from its end, DE is its graphics length.
    org $5f40
plane_fits:
    push hl
    push de
    ld a,($4008)                ; row pairs, zero selects the four-line bullet
    or a
    jr nz,.size
    ld a,2
.size:
    ld d,12
    ld e,a
    mul d,e
    add hl,de
    jr nc,.fits
    ld a,h
    or l
    jr z,.fits
    pop de
    pop hl
    jp $4860                    ; skip to the next plane in the index
.fits:
    pop de
    pop hl
    add hl,de
    srl h
    jp $482d                    ; continue converting the offset to a plane address
    savebin "plane.bin",plane_fits,$-plane_fits

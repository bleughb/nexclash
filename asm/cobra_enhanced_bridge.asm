; Cobra Enhanced colours: the game-side trampolines in bank 2 (0xAE36) and the clipped-plane fit check in
; the hook page (0x5F40). Built by nexclash/cobra_enhanced.py.
    device zxspectrumnext
    INCLUDE "lib/hlib_iff.asm"       ; macros only
    org $ae36
    ; DrawPic and the life-loss sequence may have interrupts enabled. The IM2
    ; vector and handler must see the game pages for the whole interrupt.
hud_safe:
    push af
    HLIB_IFF_DI                 ; read twice (card patch.iff-safe-read); was LD A,I / DI
    push af
    nextreg $56,42
    call $c009
    nextreg $56,0
    pop af
    jp po,.disabled
    pop af
    ei
    ret
.disabled:
    pop af
    ret
    defs $ae60-$
    jp capture
    defs $ae70-$
    ld iy,$fcb0                 ; displaced DrawMap epilogue
    nextreg $56,42
    call $c000
    nextreg $56,0
    ret
    defs $ae80-$
    call $9d53                  ; PushGroundGraphics, before the game rotates its PUSH opcodes
    nextreg $56,42
    call $c003
    nextreg $56,0
    ret
    defs $ae90-$
    call $a04d                  ; DrawStars
    nextreg $56,42
    call $c006
    nextreg $56,0
    ret
capture:
    ld hl,($8bf6)
    push af
    ld a,l
    cp $92
    jr z,.odd
    cp $60
    jr nz,.done
    ld a,($89fd)
    ld ($aef0),a
    jr .done
.odd: ld a,($89fd)
    ld ($aef1),a
.done: pop af
    ret
    defs $aec0-$
    nextreg $69,0
    nextreg $6b,0
    jp $a369                    ; Sprint consumes the return address for inline text
    defs $aed0-$
    nextreg $69,0
    nextreg $6b,0
    jp $a91b                    ; SwapInGameMap
    defs $aee0-$
    nextreg $69,0
    nextreg $6b,0
    jp $3962                    ; original 1.2 round-start sprite hook
    defs $aef2-$
    ld de,$1311
    call $a260                  ; original snake / duck attributes
    jp hud_safe
    defs $aefd-$
    ld ($fcd8),a                ; original life counter store
    jp hud_safe
    savebin "bridge.bin",$ae36,$-$ae36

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

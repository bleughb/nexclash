; Atic Atac - Kempston Fire2 -> pickup (Z / Sym)
; Free RAM stub at 0xD510 (zeros in the start state). The toggle patches
; check_pickup_key at 0x938B to JP here. Lives in game RAM so the QAOP
; alt-ROM toggle can combine (different bytes; nxc refuses overlapping deltas).
; Bytes are embedded in nexclash/atic_atac_v14.py as KEMP2_STUB (not asm2profile).

        DEVICE ZXSPECTRUM48
        ORG 0xD510

h_kemp2:
        ld a,0x7E               ; V/C/X/Z/Shift + B/N/M/Sym/Space rows
        out (0xFD),a            ; as the original (incomplete decode)
        in a,(0xFE)
        cpl
        and 2                   ; Sym or Z
        ld (0x5E20),a           ; pickup_pressed, as the original
        ret nz                  ; pressed: A and F are the original's
        ld a,(0x5E00)           ; menu_selection
        and 6
        cp 2                    ; Kempston?
        jr nz,.none
        in a,(0x1F)
        and 0x20                ; Fire2
        jr z,.none
        ld a,2                  ; the same value Z gives
        and a                   ; and the flags the original's AND 2 leaves with it
        ld (0x5E20),a
        ret
.none:  and 0                   ; A = 0 and the flags the original's AND 2 leaves with it
        ret                     ; B C D E H L kept: the original changes A and F only

        ASSERT $ - h_kemp2 == 38
        SAVEBIN "ak_stub.bin",h_kemp2,$ - h_kemp2

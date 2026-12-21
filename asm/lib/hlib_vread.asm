; Shared hook library: the virtual read (card patch.virtual-read). NEW engines only.
; Unit tests and negative controls: nexclash/hooklib.py (vread_*, selftest.py --tools).
;
; A game reader whose address is not a screen address (a random routine walking memory, a checksum, a
; generic memory walk) must see the original byte for every byte the build changes. The hook at the read
; instruction puts the read address in HL and calls hlib_vread instead of reading: A = the byte the original
; game would read there. The engine never writes the table by hand: hooklib.vread_build makes it from the
; engine's own byte changes (Patch.sites, the stub, the tail, alt-ROM bytes in 0x0000-0x3FFF) plus the live
; ranges it keeps itself (a hidden attribute copy the painter writes instead of the screen).
;
; Table at HLIB_VREAD_TAB (hooklib.vread_build writes it, then the original bytes it points into):
;   +0 N (0-255), then N entries of 6 bytes: -start (2), length (2, 1-0xFFFF), source - start (2).
;   Ranges never overlap (vread_build refuses), so at most one entry hits and its delta is ORed in.
; Every entry is visited at the same cost whatever the address: one fixed time and M1 count per table.
;   T (no CALL, no wait states) = 273 + 242 N (N = 0: 279); M1 = 30 + 29 N (N = 0: 29). hooklib.vread_cost.
;   The M1 count is a constant, so patch.preserve-r's delta for the hook is a constant too.
;
; The engine defines, before the INCLUDE:
;   HLIB_V_VREAD   EQU <4 bytes of hook RAM>   +0 address, +2 delta high, +3 the byte
;   HLIB_VREAD_TAB EQU <the table, readable while the hook runs>
; One hook level (an interrupt-time hook calling it needs its own HLIB_V_VREAD). The read happens in the
; memory map current at the call: a hook that maps its own page over game memory calls it with the game's
; map back, or the reader sees the hook page.

; hlib_vread: HL = the read address -> A = the original's byte there. Every other register, F included, kept
; (as LD A,(HL)); 10 bytes of stack.
hlib_vread:
        ld (HLIB_V_VREAD),hl
        push af
        push bc
        push de
        push ix
        xor a
        ld (HLIB_V_VREAD + 2),a
        ld c,a                  ; C = delta low, (HLIB_V_VREAD + 2) = delta high
        ld ix,HLIB_VREAD_TAB + 1
        ld a,(HLIB_VREAD_TAB)
        or a
        jr z,.done
        ld b,a
.e:     ld hl,(HLIB_V_VREAD)
        ld e,(ix + 0)
        ld d,(ix + 1)
        add hl,de               ; offset into the range
        ld e,(ix + 2)
        ld d,(ix + 3)
        or a
        sbc hl,de               ; carry: offset < length
        sbc a,a                 ; 0xFF in the range, else 0
        ld d,a
        and (ix + 4)
        or c
        ld c,a
        ld a,d
        and (ix + 5)
        ld hl,HLIB_V_VREAD + 2
        or (hl)
        ld (hl),a
        ld de,6
        add ix,de
        djnz .e
.done:  ld hl,(HLIB_V_VREAD)
        ld a,(HLIB_V_VREAD + 2)
        ld d,a
        ld e,c
.sel:   add hl,de               ; the source of the original byte (delta 0: the live byte)
        ld a,(hl)
        ld (HLIB_V_VREAD + 3),a
        pop ix
        pop de
        pop bc
        pop af
        ld hl,(HLIB_V_VREAD)
        ld a,(HLIB_V_VREAD + 3)
        ret

        DEVICE ZXSPECTRUMNEXT
        ORG $D000
; NEXLOAD may have used the printer buffer. In the original 48K main dump,
; bank 0 at $FB9A holds an exact copy. Read it through slot 4 while the
; startup bank and its return address remain mapped at the top of memory.
setup:
        nextreg $54,1
        ld hl,$9B9A
        ld de,$5B00
        ld bc,256
        ldir
        nextreg $54,4

        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        ret
        SAVEBIN "equinox_setup.bin",setup,$-setup

        DEVICE ZXSPECTRUMNEXT
        ORG $d000
setup:
        ; The original copied this sound table before the snapshot was taken.
        ; Map its source page temporarily, out of the way of the stub's stack.
        nextreg $55,1
        ld hl,$b397
        ld de,$5b00
        ld bc,$0100
        ldir
        nextreg $55,5
        ld b,128
        xor a
hide:   nextreg $34,a
        nextreg $38,0
        inc a
        djnz hide
        ret
        SAVEBIN "ct_setup.bin",setup,$-setup

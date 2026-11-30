; Retail snapshot, immediately after the first key releases the freeze routine.
; NEXLOAD can reuse the printer buffer at $5B00. Restore the live renderer
; instruction from the same instruction in the player's attribute painter.
        DEVICE ZXSPECTRUMNEXT
        ORG $D000
resume_setup:
        ld hl,$878F
        ld de,$950E
        ld bc,3
        ldir
        ret
        SAVEBIN "sh_setup.bin",resume_setup,$-resume_setup

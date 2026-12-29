; UFO: Enemy Unknown (1995, TR-DOS disk, 128K): the disk's blocks from the Next's memory, the saved game on the SD card.
; Engine nexclash/ufo_enemy_unknown.py, facts games/ufo_enemy_unknown.md, places docs/sites (SITE_* names).
;
;   load    the sector reader of the game's own loader (it runs at SITE_LOCAL_READER_MAIN; its bytes lie backwards in bank 0):
;           B sectors from track D, sector E to HL, out of the Next pages PG_DISK up
;   save    the saved game is put together in the blacked-out screen, not over the game's own code as on the disk; the card's
;           entry (nexclash/sdsave.py EngineTape) follows it
;   after   the game goes on behind a save (the disk game ended there); the border turns white when the card refused
        DEVICE ZXSPECTRUMNEXT
PG_DISK  EQU 50                 ; not-address: the first Next page of the disk's sectors
FIRST    EQU 630                ; not-address: the first sector kept, from the disk's start: block 2
WINDOW   EQU 0x2000             ; not-address: the MMU slot 1 window
RECORD   EQU 0x0700             ; not-address: bytes of a saved game

        ORG SITE_LOCAL_READER_MAIN
load:   di
        push de
        push hl
        ld a,e                  ; HL = the sector's number among those kept
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x10000 - FIRST - 1       ; not-address: sectors count from 1
        add hl,de
        add hl,a
.next:  ld a,l
        and 31
        add a,high WINDOW
        ld d,a
        ld e,0
        push hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,PG_DISK
        nextreg 0x51,a
        pop hl
        inc hl
        ex (sp),hl
        ex de,hl                ; HL = the sector, DE = where it goes
        push bc
        ld bc,256
        ldir
        pop bc
        ex de,hl
        ex (sp),hl
        djnz .next
        nextreg 0x51,0xFF
        pop hl                  ; behind the last byte, as the disk reader left it
        pop de
        xor a                   ; read: Z, no carry
        ret
load_end:
        ASSERT load_end <= SITE_LOCAL_READER_END

        ORG SITE_LOCAL_SAVE_MAIN
save:   call SITE_LOCAL_BLANK           ; the screen black on black: the record is built in it
        ld a,3
        call SITE_LOCAL_PAGE_MAIN
        ld de,HW_SCREEN
        ld hl,SITE_LOCAL_STATE
        ld bc,0xC7
        ldir
        ld hl,SITE_LOCAL_TABLES
        ld b,9
.part:  push bc
        ld bc,0xC7
        ldir
        inc h                   ; the next 256 bytes: B is 0
        ld l,b
        pop bc
        djnz .part
        ld a,6
        call SITE_LOCAL_PAGE_MAIN
        ld de,HW_SCREEN
        ld bc,RECORD - 1
        ld ix,SITE_LOCAL_KEY
        ld l,b
.code:  ld a,(de)               ; the disk game's own code and sum, so that its load reads it
        add a,(ix+0)
        ld (de),a
        add a,l
        ld l,a
        inc de
        inc ix
        dec bc
        ld a,c
        or b
        jr nz,.code
        ld a,l
        ld (de),a
save_end:

        ORG SITE_LOCAL_SAVE_PROMPT      ; in the place of the box "insert the disk"
after:  jr SITE_LOCAL_SAVE_PROMPT + 22          ; not-address: over it, to the save
after_saved:
        call SITE_LOCAL_PAGE_OWN        ; the save leaves bank 6 paged; both keep the carry: set = saved
        call SITE_LOCAL_BLANK
        ccf
        sbc a,a
        out (HW_PORT_ULA),a
        jp SITE_LOCAL_WORLD
after_end:
        ASSERT after_end <= SITE_LOCAL_SAVE_PROMPT + 22

        SAVEBIN "ufo_load.bin",load,load_end-load
        SAVEBIN "ufo_save.bin",save,save_end-save
        SAVEBIN "ufo_after.bin",after,after_end-after

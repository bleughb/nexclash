; A disk on the SD card, sector by sector: the module page of asm/sdsave.asm with one entry more (nexclash/diskcard.py).
; A game with its own TR-DOS sector code (nexclash/betadisk.py) reads its levels from the player's disk image (.trd) in the
; program's folder and writes its saved games into a file of its own, laid out as a disk is: sector n at byte 256 x n.
; Every card call goes through the module's cell, in the layout proven on hardware (docs/SDSAVE.md).
;
; dk      called from the game's memory (diskcard.stub) with this page at slot 7, interrupts off:
;         L = the page the game had there, H = what to do: 0 read from the disk, 1 read from the saves, 2 write to the saves; (3: a read of saves with no file yet)
;         B = sectors (0: 256), D = logical track, E = sector 1-16; under the return address the game's HL, the place in memory
;      -> carry: failed. The game's HL on the stack behind the last byte; B = sectors left; D, E = the next sector to read
;         (a write leaves D and counts E on, as a game's loop over one track does); A = the game's page. C, IX, IY, I kept
; The saves file is made by the first write and grows as far as a write needs it, zeros in between: also one that is too short
; because the power went while it grew (a seek behind the end lands somewhere else without a word). What it does not hold yet
; reads as zeros, as an unused part of a disk: the game's own check of a saved game refuses that.
        INCLUDE "sdsave.asm"
        ORG mod_end
dk_start:
dk_disk: ds 13                  ; the disk image's name, 8.3 and a 0: nexclash/diskcard.py writes both names
dk_save: ds 13
dk_to:  dw 0
dk_op:  db 0
dk_bc:  dw 0
dk_de:  dw 0
dk_bad: db 0

dk:     ld (V_SP),sp
        ld sp,MSTACK
        ld (V_HL),hl
        ld a,h
        ld (dk_op),a
        ld (dk_bc),bc
        ld (dk_de),de
        ld (V_IX),ix
        ld hl,(V_SP)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (V_POS),de
        ld a,0xFF
        ld (V_C),a              ; mem_put loads (not: compares)
        call ctx_in
        call dk_do
        sbc a,a
        ld (dk_bad),a
        call ctx_out
        ld hl,(V_SP)
        inc hl
        inc hl
        ld de,(V_POS)
        ld (hl),e
        inc hl
        ld (hl),d
        ld bc,(dk_bc)
        ld de,(dk_de)
        ld ix,(V_IX)
        ld sp,(V_SP)
        ld a,(dk_bad)
        rra
        ld a,(V_HL)
        ret

dk_do:  ld de,(dk_de)
        ld a,e
        dec a
        cp 16
        ccf
        ret c                   ; no such sector on a track
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        or l
        ld l,a
        ld (V_SEEK + 1),hl      ; 256 x its number
        xor a
        ld (V_SEEK),a
        ld (V_SEEK + 3),a
        ld hl,dk_disk
        ld a,(dk_op)
        or a
        jr z,.name
        ld hl,dk_save
.name:  ld de,FNAME
        ld bc,13
        ldir
        cp 2
        jr nz,.read
        ld b,0x0A               ; write: the file as it is, or a new one
        call f_open
        ret c
        call dk_grow
        jr .at
.read:  ld b,0x01
        call f_open
        jr nc,.at
        ld hl,dk_op             ; no file: a disk is needed, saves are empty
        ld a,(hl)
        dec a
        scf
        ret nz
        ld (hl),3               ; nothing to read from: zeros
        jr .next
.at:    call nc,f_seek
        jr c,.end
.next:  ld hl,256
        ld (V_LEFT),hl
.piece: call chunk
        ld a,(dk_op)
        cp 2
        jr z,.wr
        cp 3
        push bc
        scf
        call nz,f_rd
        pop bc
        call c,dk_blank
        jr c,.end
        push bc
        call mem_put
        or a
        jr .on
.wr:    call mem_get
        push bc
        call f_wr
.on:    pop bc
        jr c,.end
        call advance
        ld hl,(V_LEFT)
        ld a,h
        or l
        jr nz,.piece
        ld hl,dk_de
        inc (hl)
        ld a,(dk_op)
        cp 2
        jr z,.count
        ld a,(hl)
        cp 17
        jr c,.count
        ld (hl),1
        inc hl
        inc (hl)
.count: ld hl,dk_bc + 1
        dec (hl)
        jr nz,.next
        or a
.end:   push af
        ld a,(dk_op)
        cp 3
        call nz,f_close
        pop af
        ret nc
        ld hl,(V_POS)           ; it stopped inside a sector: the place where this one begins
        ld de,(V_LEFT)
        add hl,de
        dec h
        ld (V_POS),hl
        scf
        ret

dk_blank: ld a,(dk_op)          ; a read that failed: of the saves, zeros instead -> no carry. BC kept
        rra
        ccf
        ret c
dk_zero: push bc                ; BOUNCE all zeros, no carry. BC kept
        ld hl,BOUNCE
        ld de,BOUNCE + 1
        ld (hl),0
        ld bc,BUFLEN - 1
        ldir
        pop bc
        xor a
        ret

dk_grow: ld hl,(V_SEEK + 1)     ; the open file made long enough for V_SEEK, which stays -> carry: failed
        ld (dk_to),hl
        ld ix,BOUNCE
        ld a,(V_HDL)
        ld e,0xA1               ; F_FSTAT: 11 bytes, the length at +7
        call esx
        jr c,.x
        ld hl,(BOUNCE + 7)
        ld (V_SEEK),hl
        ld hl,(BOUNCE + 9)
        ld (V_SEEK + 2),hl
        call f_seek             ; to the end
        jr c,.x
        call dk_zero
.w:     ld hl,(V_SEEK + 1)
        ld de,(dk_to)
        or a
        sbc hl,de
        jr nc,.ok
        ld bc,BUFLEN
        call f_wr
        jr c,.x
        ld hl,(V_SEEK)
        ld de,BUFLEN
        add hl,de
        ld (V_SEEK),hl
        jr nc,.w
        ld hl,V_SEEK + 2
        inc (hl)
        jr .w
.ok:    or a
.x:     ld hl,(dk_to)
        ld (V_SEEK + 1),hl
        ld a,0
        ld (V_SEEK),a
        ret
dk_end:
        ASSERT BUFLEN == 128
        ASSERT dk_end <= V_SP
        SAVEBIN "diskcard_code.bin", dk_start, dk_end - dk_start

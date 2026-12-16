; Shared hook library: the .nxb picture pack reader (docs/formats/NXB.md, "A game's reader").
; A game's painted pictures are in the .nxb beside its patch, not in the .nex. The loader writes the pack's absolute
; path into nxb_path (INF1 nxb=... BANK:1024) when the pack's option is on and the pack passed its menu check; an
; empty path means no pack, and the game shows its own scenery. The reader reaches the card through NextZXOS's esxDOS
; API (RST 8) as the card test proved it: the DivMMC automap on only around each call, the alternate ROM off and the
; 48K ROM in slots 0 and 1, interrupts off; the code, its stack, the path and every buffer above 0x4000.
;
; Where it goes: INCLUDE it at the start of a RAM page of its own that the build lists (an 8K page, ORG on its first
; byte, which must be a multiple of 0x2000 above 0x4000), mapped at that slot whenever the reader runs. The path is
; then always the page's offset 1024: INF1 nxb=<game_id> <fits> <choice> BANK:1024 (BANK = the page's 16K bank; the lower page only).
; The game defines, before the INCLUDE:
;   NXB_MAXE   the most entries its pack may hold: a multiple of 8, 8 to 248
;   NXB_BUF    the first of eight 8K pages (64K) the reader may use as a buffer: memory every Next has (below page 96)
;   NXB_STACK  the top of the reader's own stack, in this page (nxb_run switches to it)
; and after it, its own code with the label nxb_job (below). Needs lib/hlib_* nothing; no other include.
;
; The interface (all of it in this page; slots 4, 5 and 6 are the reader's while nxb_job runs, nxb_run puts them back):
;   nxb_run      the entry: called from the game's hook with this page at its slot and DE = the game's argument. Saves
;                every register (the alternate set, IX and IY too), the interrupt state, the CPU speed and slots 4 to
;                6; DI, 28 MHz; calls nxb_job with DE; puts all of it back. Its caller's stack may be anywhere.
;   nxb_avail    NC: a path is there and the pack has not failed this session. Carry: no pictures. A lost.
;   nxb_find     BC = the entry's number, HL = its kind (key = kind * 65536 + number). Opens the pack at first need
;                and checks its header and table once (header CRC; its game_id, fits and codec those in nxb_ids, so
;                that another game's pack, or one this build does not read, is refused even where nothing checked it
;                before; table CRC, keys ascending, entries in place within the file). NC: nxb_ent = the entry (key, offset, length, CRC-32, 4 bytes each, least significant
;                first), IX = its place in nxb_table. Carry: no pack, not in the pack, or it failed before this session.
;   nxb_load     after nxb_find; DE = the least length the codec accepts. Reads the whole entry (below 64K) into the
;                buffer, NXB_BUF on, 8K a page through slot 6, and checks its CRC-32 the first time it is read this
;                session (a bit an entry in nxb_pass). Carry: not loaded (too long, too short, the card's error, its
;                CRC): the entry is marked failed (nxb_bad) and never read again this session.
;   nxb_verify   after nxb_find: the entry's CRC-32 checked without keeping it (through NXB_BUF at slot 6, which it puts
;                back), once a session. For a game that reads an entry in pieces. Carry: it failed (marked).
;   nxb_range    after nxb_find: BC bytes (1 or more) from nxb_roff (4 bytes) within the entry to IX (mapped memory
;                above 0x4000, not this page). Runs nxb_verify first if the entry has not passed this session. Carry:
;                past the entry's end, the card's error, or the entry failed.
;   nxb_fail     marks the entry nxb_find found failed (a codec that refuses it). Carry set.
; The pack stays open for the session once opened.

NXB_HEADER EQU 512

nxb_crc:  ds 1024               ; CRC-32, a table for each of its four bytes (+0, +0x100, ...): the build writes it
nxb_path: ds 256                ; the pack's path, ending in 0: the loader writes it (INF1 nxb=... BANK:1024). 0: none
nxb_head: ds NXB_HEADER         ; the pack's header, as read
nxb_table: ds 16*NXB_MAXE       ; its table, as read: key, offset, length, CRC-32, 4 bytes each
nxb_state: db 0                 ; 0: the pack not opened yet; 1: open and checked; 2: no pictures this session
nxb_handle: db 0
nxb_pass: ds NXB_MAXE/8         ; a bit an entry: its CRC passed this session
nxb_bad:  ds NXB_MAXE/8         ; a bit an entry: it failed, it is not read again
nxb_sp:   dw 0                  ; nxb_run: its caller's SP
nxb_m4:   db 0                  ; slots 4, 5, 6 as nxb_run found them
nxb_m5:   db 0
nxb_m6:   db 0
nxb_0a:   db 0                  ; NR 0x0A, 0x8C, 0x50, 0x51 as a card call found them
nxb_8c:   db 0
nxb_50:   db 0
nxb_51:   db 0
nxb_key:  ds 4                  ; the key being looked for
nxb_idx:  db 0                  ; its place in the table
nxb_mask: db 0                  ; its bit in nxb_pass and nxb_bad
nxb_boff: dw 0                  ; and that bit's byte
nxb_ent:  ds 16                 ; its table entry
nxb_end:  ds 4                  ; the table check: where the entry before ends
nxb_crcv: ds 4                  ; a CRC-32 being worked out
nxb_roff: ds 4                  ; nxb_range: where in the entry
nxb_pos:  ds 4                  ; nxb_range: where in the file
nxb_pg:   db 0                  ; the buffer page at slot 6
nxb_s6:   db 0                  ; nxb_verify: slot 6 as it found it
nxb_magic: db "NXBP",1          ; magic and version_major
nxb_ids:  ds 256                ; the pack this build reads: its game_id, fits and codec, each ending in 0, one after the
                                ; other (INF1 nxb names the first two; the codec is the game's own): the build writes them (nxb.py reader_page)

; nxb_run: DE = the game's argument, handed to nxb_job. See above.
nxb_run:
        ld (nxb_sp),sp
        ld sp,NXB_STACK
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        ld a,i
        jp pe,.iff              ; on
        ld a,i                  ; off, or an interrupt taken at the end of the first read (card patch.iff-safe-read)
.iff:   push af                 ; P/V = interrupts were on
        di
        push de
        ld a,0x07
        call nxb_nrd
        and 3
        ld (.speed + 3),a       ; the speed the game runs at, put back at the end
        nextreg 0x07,3          ; 28 MHz for the reads, the checks and the game's job
        ld a,0x54
        call nxb_nrd
        ld (nxb_m4),a
        ld a,0x55
        call nxb_nrd
        ld (nxb_m5),a
        ld a,0x56
        call nxb_nrd
        ld (nxb_m6),a
        pop de
        call nxb_job
        ld a,(nxb_m4)
        nextreg 0x54,a
        ld a,(nxb_m5)
        nextreg 0x55,a
        ld a,(nxb_m6)
        nextreg 0x56,a
.speed: nextreg 0x07,0          ; (its value written above)
        pop af
        ld a,0xFB               ; EI, if interrupts were on
        jp pe,.ei
        xor a                   ; NOP
.ei:    ld (.eiop),a
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(nxb_sp)
.eiop:  nop
        ret

; nxb_avail: NC if there is a path and the pack has not failed this session.
nxb_avail:
        ld a,(nxb_path)
        or a
        scf
        ret z                   ; no pack: the loader found none, or an older loader that writes no path
        ld a,(nxb_state)
        cp 2
        scf
        ret z                   ; the pack failed its checks this session
        or a
        ret

; nxb_find: BC = number, HL = kind. See above.
nxb_find:
        ld (nxb_key),bc
        ld (nxb_key+2),hl
        call nxb_avail
        ret c
        ld a,(nxb_state)
        or a
        call z,nxb_open         ; first need: the pack opened, its header and table read and checked
        ld a,(nxb_state)
        dec a
        scf
        ret nz
        call nxb_search         ; IX = its entry, A = its place
        ret c                   ; not in the pack
        call nxb_bitof
        ld hl,nxb_bad
        add hl,de
        and (hl)
        scf
        ret nz                  ; it failed before: not read again
        push ix
        push ix
        pop hl
        ld de,nxb_ent
        ld bc,16
        ldir
        pop ix
        or a
        ret

; nxb_load: DE = the least length accepted. See above.
nxb_load:
        ld hl,(nxb_ent+10)
        ld a,h
        or l
        jr nz,nxb_fail          ; 64K or more: more than the buffer holds
        ld hl,(nxb_ent+8)
        or a
        sbc hl,de
        jr c,nxb_fail           ; shorter than the codec's least
        call nxb_read
        jr c,nxb_fail
        call nxb_passed
        ret nz                  ; its CRC passed before this session (NC)
        call nxb_check
        jr c,nxb_fail
nxb_pass_it:
        ld de,(nxb_boff)
        ld hl,nxb_pass
        add hl,de
        ld a,(nxb_mask)
        or (hl)
        ld (hl),a
        or a
        ret
; nxb_fail: the entry found marked failed. Carry.
nxb_fail:
        ld de,(nxb_boff)
        ld hl,nxb_bad
        add hl,de
        ld a,(nxb_mask)
        or (hl)
        ld (hl),a
        scf
        ret
; nxb_passed: NZ (and NC) if the entry found passed its CRC this session.
nxb_passed:
        ld de,(nxb_boff)
        ld hl,nxb_pass
        add hl,de
        ld a,(nxb_mask)
        and (hl)
        ret

; nxb_verify: the entry's CRC-32, once a session, through NXB_BUF at slot 6 (put back). Carry: it failed (marked).
nxb_verify:
        call nxb_passed
        ret nz                  ; passed before (NC)
        ld a,0x56
        call nxb_nrd
        ld (nxb_s6),a
        call .run
        push af
        ld a,(nxb_s6)
        nextreg 0x56,a
        pop af
        jr c,nxb_fail
        jr nxb_pass_it
.run:   ld de,(nxb_ent+4)
        ld bc,(nxb_ent+6)       ; BCDE = its offset
        call nxb_seek
        ret c
        call nxb_crc_init
        nextreg 0x56,NXB_BUF
        ld hl,(nxb_ent+8)
        ld (nxb_pos),hl
        ld hl,(nxb_ent+10)
        ld (nxb_pos+2),hl       ; nxb_pos = bytes left
.p:     ld hl,(nxb_pos+2)
        ld a,h
        or l
        ld bc,0x2000
        jr nz,.n                ; 64K or more left: a whole page
        ld hl,(nxb_pos)
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.n                ; 8K or more left
        ld b,h
        ld c,l
.n:     push bc
        ld ix,0xC000
        call nxb_fread
        pop bc
        ret c
        push bc
        ld hl,0xC000
        call nxb_crc_run
        pop bc
        ld hl,(nxb_pos)
        or a
        sbc hl,bc
        ld (nxb_pos),hl
        ld hl,(nxb_pos+2)
        ld de,0
        sbc hl,de
        ld (nxb_pos+2),hl
        ld a,h
        or l
        ld hl,(nxb_pos)
        or h
        or l
        jr nz,.p
        ld de,nxb_ent+12
        jp nxb_crc_cmp

; nxb_range: BC bytes from nxb_roff within the entry to IX. See above.
nxb_range:
        push ix
        push bc
        call nxb_verify
        pop bc
        pop ix
        ret c
        ld a,b
        or c
        scf
        ret z                   ; nothing asked for
        ld hl,(nxb_roff)        ; the end asked for: nxb_roff + BC, within the entry's length
        add hl,bc
        ld (nxb_pos),hl
        ld hl,(nxb_roff+2)
        ld de,0
        adc hl,de
        ld (nxb_pos+2),hl
        ret c
        push bc
        ld hl,nxb_ent+8
        ld de,nxb_pos
        call nxb_cmp32
        pop bc
        ret c                   ; the length < the end asked for
        ld hl,(nxb_ent+4)       ; the place in the file: its offset + nxb_roff
        ld de,(nxb_roff)
        add hl,de
        ld e,l
        ld d,h
        ld hl,(nxb_ent+6)
        push bc
        ld bc,(nxb_roff+2)
        adc hl,bc
        ld b,h
        ld c,l
        push ix
        call nxb_seek           ; BCDE (it sets IX to 0)
        pop ix
        pop bc
        ret c
        jp nxb_fread

; nxb_bitof: A = an entry's place -> A = (nxb_mask) its bit, DE = (nxb_boff) the bit's byte.
nxb_bitof:
        ld c,a
        srl a
        srl a
        srl a
        ld e,a
        ld d,0
        ld (nxb_boff),de
        ld a,c
        and 7
        ld b,a
        inc b
        ld a,0x80
.s:     rlca
        djnz .s
        ld (nxb_mask),a
        ret

; nxb_open: F_OPEN the path, read only; the header (512 bytes) and the table read and checked. nxb_state 1 if they
; pass, 2 if not (no pictures this session).
nxb_open:
        ld a,2
        ld (nxb_state),a
        ld ix,nxb_path
        ld a,'*'                ; the current drive, unless the path names one
        ld b,0x01               ; read; the file must be there
        call nxb_esx_pre
        rst 8
        db 0x9A                 ; F_OPEN: A = drive, IX = name, B = mode -> A = handle
        call nxb_esx_post
        ret c                   ; no such file, or the card's error
        ld (nxb_handle),a
        ld ix,nxb_head
        ld bc,NXB_HEADER
        call nxb_fread
        jp c,.close
        ld hl,nxb_head
        ld de,nxb_magic
        ld b,5
.m:     ld a,(de)
        cp (hl)
        jp nz,.close
        inc hl
        inc de
        djnz .m
        ld hl,(nxb_head+6)
        ld de,NXB_HEADER
        or a
        sbc hl,de
        jp nz,.close            ; header_size
        ld hl,(nxb_head+14)
        ld de,16
        sbc hl,de
        jp nz,.close            ; entry_size
        ld hl,(nxb_head+12)
        ld a,h
        or a
        jp nz,.close
        ld a,l
        or a
        jp z,.close
        cp NXB_MAXE+1
        jp nc,.close            ; entry_count: 1 to NXB_MAXE
        call nxb_crc_init
        ld hl,nxb_head
        ld bc,508
        call nxb_crc_run
        ld de,nxb_head+508
        call nxb_crc_cmp
        jp c,.close             ; header_crc
        ld de,nxb_ids
        ld hl,nxb_head+88
        call nxb_idcmp
        jp nz,.close            ; game_id: another game's pack
        ld hl,nxb_head+216
        call nxb_idcmp
        jp nz,.close            ; fits: pictures this build was not made for
        ld hl,nxb_head+280
        call nxb_idcmp
        jp nz,.close            ; codec: one this build does not unpack
        ld hl,(nxb_head+12)
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push hl
        ld b,h
        ld c,l
        ld ix,nxb_table
        call nxb_fread          ; the table follows the header
        pop bc
        jp c,.close
        push bc
        call nxb_crc_init
        ld hl,nxb_table
        call nxb_crc_run
        ld de,nxb_head+16
        call nxb_crc_cmp
        pop hl                  ; 16 x entry_count
        jp c,.close             ; table_crc
        ld de,NXB_HEADER
        add hl,de
        ld (nxb_end),hl         ; the first entry starts at or after the table's end
        ld hl,0
        ld (nxb_end+2),hl
        ld ix,nxb_table
        ld a,(nxb_head+12)
        ld b,a
.e:     push bc
        ld a,(nxb_head+12)
        cp b
        jr z,.first
        push ix
        pop de                  ; this key
        ld hl,-16
        add hl,de               ; the one before
        call nxb_cmp32
        jp nc,.out              ; keys strictly ascending
.first: push ix
        pop hl
        ld de,4
        add hl,de               ; its offset
        ld de,nxb_end
        call nxb_cmp32
        jp c,.out               ; before the end of the one before
        ld a,(ix+8)
        or (ix+9)
        or (ix+10)
        or (ix+11)
        jp z,.out               ; length 0
        ld l,(ix+4)             ; nxb_end = offset + length
        ld h,(ix+5)
        ld e,(ix+8)
        ld d,(ix+9)
        add hl,de
        ld (nxb_end),hl
        ld l,(ix+6)
        ld h,(ix+7)
        ld e,(ix+10)
        ld d,(ix+11)
        adc hl,de
        ld (nxb_end+2),hl
        jp c,.out
        ld hl,nxb_head+8        ; file_length
        ld de,nxb_end
        call nxb_cmp32
        jp c,.out               ; it ends past the file
        ld de,16
        add ix,de
        pop bc
        djnz .e
        ld a,1
        ld (nxb_state),a
        ret
.out:   pop bc
.close: ld a,(nxb_handle)
        call nxb_esx_pre
        rst 8
        db 0x9B                 ; F_CLOSE
        call nxb_esx_post
        ret

; nxb_fread: BC bytes from the pack where it stands to IX (above 0x4000). Carry: the card's error, or fewer bytes.
nxb_fread:
        push bc
        ld a,(nxb_handle)
        call nxb_esx_pre
        rst 8
        db 0x9D                 ; F_READ: A = handle, IX = where, BC = bytes -> BC = bytes read
        call nxb_esx_post
        pop hl
        ret c
        or a
        sbc hl,bc
        ret z
        scf
        ret

; nxb_seek: to BCDE from the start of the pack. Carry: the card's error.
nxb_seek:
        ld a,(nxb_handle)
        ld ix,0                 ; IXL = 0: from the start of the file
        call nxb_esx_pre
        rst 8
        db 0x9F                 ; F_SEEK
        jp nxb_esx_post

; nxb_search: nxb_key in the table (a binary search) -> IX = its entry, A = its place. Carry: not in the pack.
nxb_search:
        ld a,(nxb_head+12)
        ld b,a                  ; above the last place it can be
        ld c,0                  ; the first place it can be
.l:     ld a,c
        cp b
        ccf
        ret c                   ; none left: not there
        add a,b
        rra
        ld (nxb_idx),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,nxb_table
        add hl,de
        push hl
        pop ix
        ld de,nxb_key
        push bc
        call nxb_cmp32
        pop bc
        jr z,.f
        ld a,(nxb_idx)
        jr c,.up
        ld b,a                  ; it is before this one
        jr .l
.up:    inc a
        ld c,a                  ; it is after this one
        jr .l
.f:     ld a,(nxb_idx)
        or a
        ret

; nxb_idcmp: HL = one of the header's ID fields (zero-padded), DE = the wanted ID, ending in 0. Z: the same, its 0
; included; DE then on the next ID. NZ: not.
nxb_idcmp:
        ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        or a
        jr nz,nxb_idcmp
        ret

; nxb_cmp32: the 4-byte numbers at HL and DE (least significant first). Carry: (HL) < (DE); Z: equal. Keeps HL, DE.
nxb_cmp32:
        push hl
        push de
        inc hl
        inc hl
        inc hl
        inc de
        inc de
        inc de
        ld b,4
.l:     ld a,(de)
        ld c,a
        ld a,(hl)
        cp c
        jr nz,.x
        dec hl
        dec de
        djnz .l
.x:     pop de
        pop hl
        ret

; nxb_read: the entry nxb_ent names into the buffer, from page NXB_BUF on, 8K at a time through slot 6. Carry: not read.
nxb_read:
        ld de,(nxb_ent+4)
        ld bc,(nxb_ent+6)       ; BCDE = its offset
        call nxb_seek
        ret c
        ld hl,(nxb_ent+8)       ; HL = bytes left
        ld a,NXB_BUF
.p:     ld (nxb_pg),a
        nextreg 0x56,a
        ld bc,0x2000
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.n                ; 8K or more left: a whole page
        ld b,h
        ld c,l
.n:     push hl
        push bc
        ld ix,0xC000
        call nxb_fread
        pop de
        pop hl
        ret c
        or a
        sbc hl,de
        ret z                   ; all of it (NC)
        ld a,(nxb_pg)
        inc a
        jr .p

; nxb_check: the CRC-32 of the entry in the buffer, against its table's. Carry: it differs.
nxb_check:
        call nxb_crc_init
        ld hl,(nxb_ent+8)
        ld a,NXB_BUF
.p:     ld (nxb_pg),a
        nextreg 0x56,a
        ld bc,0x2000
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.n
        ld b,h
        ld c,l
.n:     push hl
        push bc
        ld hl,0xC000
        call nxb_crc_run
        pop de
        pop hl
        or a
        sbc hl,de
        jr z,.done
        ld a,(nxb_pg)
        inc a
        jr .p
.done:  ld de,nxb_ent+12
; nxb_crc_cmp: the CRC-32 worked out, against the 4 bytes at DE. Carry: they differ.
nxb_crc_cmp:
        ld hl,nxb_crcv
        ld b,4
.c:     ld a,(de)
        cpl                     ; (the value worked out is kept uncomplemented)
        cp (hl)
        scf
        ret nz
        inc hl
        inc de
        djnz .c
        or a
        ret
nxb_crc_init:
        ld hl,0xFFFF
        ld (nxb_crcv),hl
        ld (nxb_crcv+2),hl
        ret
; nxb_crc_run: BC bytes (1 or more) at HL into the CRC-32 being worked out (nxb_crcv): a table look-up a byte,
; 113 T-states. Uses the alternate set (nxb_run keeps the game's).
nxb_crc_run:
        ld a,c
        ld c,b
        ld b,a                  ; B = the count's low byte, C = its high byte, 1 more if the low byte is not 0
        or a
        jr z,.z
        inc c
.z:     exx
        ld de,(nxb_crcv)        ; E, D, C, B: the CRC's four bytes, the lowest first
        ld bc,(nxb_crcv+2)
        exx
.lp:    ld a,(hl)
        inc hl
        exx
        xor e
        ld l,a
        ld h,high nxb_crc
        ld a,(hl)
        xor d
        ld e,a
        inc h
        ld a,(hl)
        xor c
        ld d,a
        inc h
        ld a,(hl)
        xor b
        ld c,a
        inc h
        ld b,(hl)
        exx
        djnz .lp
        dec c
        jr nz,.lp
        exx
        ld (nxb_crcv),de
        ld (nxb_crcv+2),bc
        exx
        ret

; nxb_esx_pre, nxb_esx_post: around each RST 8. The DivMMC automap on, the alternate ROM off and the 48K ROM in slots
; 0 and 1, then each put back as it was. Keep AF, BC, DE, HL and IX.
nxb_esx_pre:
        push af
        push bc
        ld a,0x0A
        call nxb_nrd
        ld (nxb_0a),a
        or 0x10
        nextreg 0x0A,a          ; automap on: RST 8 maps the card's ROM and RAM in
        ld a,0x8C
        call nxb_nrd
        ld (nxb_8c),a
        ld a,0x50
        call nxb_nrd
        ld (nxb_50),a
        ld a,0x51
        call nxb_nrd
        ld (nxb_51),a
        nextreg 0x8C,0          ; the alternate ROM off: the 48K ROM itself, as the API wants it
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        pop bc
        pop af
        ret
nxb_esx_post:
        push af
        push bc
        ld a,(nxb_0a)
        nextreg 0x0A,a          ; automap off again
        ld a,(nxb_8c)
        nextreg 0x8C,a
        ld a,(nxb_50)
        nextreg 0x50,a
        ld a,(nxb_51)
        nextreg 0x51,a
        pop bc
        pop af
        ret
; nxb_nrd: A = a Next register -> A = its value. BC lost.
nxb_nrd:
        ld bc,0x243B
        out (c),a
        inc b
        in a,(c)
        ret

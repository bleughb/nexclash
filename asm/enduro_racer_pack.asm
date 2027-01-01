; Enduro Racer, "Painted scenery": the pack's reader (INCLUDEd by enduro_racer_painted.asm; docs/formats/NXB.md, codec
; nxc.enduro-racer-painted-zx0@1). Page 16, bank 8's lower page, at slot 7; the shared reader and this game's job.
; Called once, at the game's first clear of the screen: the whole pack comes from the card into the pages from PG_SKY on and stays there.
; J_OK = 1: all of it is in memory. 0 (no pack, a bad one, the card's error): the game shows its own pictures. The file is closed either way:
; nothing is read later.
PACKRUN EQU 0xFFFD                              ; not-address: the way in
j_ok    EQU 0xFFFC                              ; not-address: a word above the reader's stack
NBUF    EQU 5                                   ; pages of the buffer
JPAGES  EQU 6                                   ; pages of memory in an entry
SPAGES  EQU 9                                   ; and of the sizes for "Enhanced movement"
PG_BUF  EQU PG_L2A                              ; not-address: Layer 2's pictures are not in use yet

        MMU 7,PG_READ
        ORG 0xE000                              ; not-address: the page in slot 7
NXB_MAXE  EQU 16
NXB_BUF   EQU PG_BUF
NXB_STACK EQU 0xFFF0                            ; not-address: the reader's own stack
        INCLUDE "lib/nxb_reader.asm"

j_page: DB 0                                    ; where the entry's pages go
j_n:    DB 0                                    ; how many
j_part: DB 0
j_all:  DB 0                                    ; pages in the pack
j_at:   DW 0
j_left: DW 0
    IFDEF MOVE
j_lens: DS 2 * SPAGES
    ELSE
j_lens: DS 2 * JPAGES
    ENDIF

nxb_job: call job
        ld a,(nxb_state)
        dec a
        ret nz                                  ; it is not open: no pack, or refused and closed at once
        ld a,2
        ld (nxb_state),a
        jp nxb_open.close
job:    xor a
        ld (j_ok),a
        call nxb_avail
        ret c
        call j_art
        ld hl,0                                 ; kind 0: how many pages, a byte
        ld b,h
        ld c,l
        call nxb_find
        ret c
        ld de,1
        call nxb_load
        ret c
        nextreg 0x56,PG_BUF
        ld a,(0xC000)                           ; not-address: the page in slot 6
        ld (j_all),a
        or a
        jp z,nxb_fail
        cp 96 - PG_SKY + 1
        jp nc,nxb_fail                          ; more than a Next with 1 MB has
        xor a
.p:     ld (j_part),a
        ld c,a
        ld b,0
        ld hl,1                                 ; kind 1: six pages each
        call nxb_find
        ret c
        ld a,(j_part)
        ld e,a
        ld d,JPAGES
        mul d,e
        ld a,(j_all)
        sub e
        cp JPAGES
        jr c,.n
        ld a,JPAGES
.n:     ld b,a
        ld a,e
        add a,PG_SKY
        call pages
        ret c
        ld a,(j_part)
        inc a
        ld e,a
        ld d,JPAGES
        mul d,e
        ld a,(j_all)
        dec a
        cp e
        ld a,(j_part)
        inc a
        jr nc,.p
        ld a,1
        ld (j_ok),a
    IFDEF MOVE
        ; kind 3: every thing in many sizes, for the second megabyte if there is one (nexclash/enduro_racer_sizes.py). Not there, damaged: without them
        nextreg 0x54,PG_SIZES
        ld hl,0x8000                            ; not-address: the page in slot 4
        ld (hl),0x5A
        ld a,(hl)
        ld (hl),0xA5
        cp 0x5A
        ret nz
        ld a,(hl)
        cp 0xA5
        ret nz
        xor a
.z:     ld (j_part),a
        ld c,a
        ld b,0
        ld hl,3
        call nxb_find
        ret c
        ld a,(j_part)
        ld d,a
        ld e,SPAGES
        mul d,e
        ld b,SPAGES
        ld a,e
        or a
        jr z,.zn                                ; the first are nine, and in them how many there are
        ld c,a
        nextreg 0x54,PG_SIZES
        ld a,(T_FORM)
        sub c
        cp b
        ld a,c
        jr nc,.zn
        ld a,(T_FORM)
        sub c
        ld b,a
        ld a,c
.zn:    add a,PG_SIZES
        call pages
        ret c
        nextreg 0x54,PG_SIZES
        ld a,(j_part)
        inc a
        ld d,a
        ld e,SPAGES
        ld c,a
        mul d,e
        ld a,(T_FORM)
        dec a
        cp e
        ld a,c
        jr nc,.z
        ld hl,T_FORM + 2
        ld de,j_lens
        ld bc,8
        ldir
        xor a
        ld (j_part),a
        ld ix,j_lens                            ; the riders, then the vehicles, over the rider the others were made from
        call sets
        ld ix,j_lens + 4
        call sets
        ld a,1
        ld (v_big),a
    ENDIF
        ret
    IFDEF MOVE
; sets: the other sets of colours of a block of pages: IX its first page, the first one of the sets, pages a set, sets to make. J_PART the first of their
; tables of 256 numbers
sets:   ld a,(ix+1)
        add a,(ix+2)
        ld (ix+1),a
        ld d,a
        ld e,(ix+0)
        ld b,(ix+2)
.p:     push bc
        push de
        ld a,e
        nextreg 0x55,a
        ld a,d
        nextreg 0x54,a
        nextreg 0x56,PG_SIZES + 1
        ld a,(j_part)
        add a,0xC0                              ; not-address: slot 6
        ld b,a
        ld hl,0xA000                            ; not-address: the page in slot 5
        ld de,0x8000                            ; not-address: the page in slot 4
.b:     ld c,(hl)
        ld a,(bc)
        ld (de),a
        inc de
        inc hl
        bit 5,h
        jr nz,.b
        pop de
        inc d
        inc e
        pop bc
        djnz .p
        ld hl,j_part
        inc (hl)
        dec (ix+3)
        jr nz,sets
        ret
T_FORM  EQU 0x9A40                              ; not-address: at slot 4: how many pages, how the sets lie
    ENDIF

; the entry just found into the B pages from A on. Carry: it is not there as it should be (marked, not read again)
pages:  ld (j_page),a
        ld a,b
        ld (j_n),a
        ld hl,(nxb_ent + 10)
        ld a,h
        or l
        jp nz,nxb_fail
        ld hl,(nxb_ent + 8)
        ld de,NBUF * 0x2000 + 1
        or a
        sbc hl,de
        jp nc,nxb_fail                          ; longer than the buffer
        ld de,(nxb_ent + 4)
        ld bc,(nxb_ent + 6)
        call nxb_seek
        jp c,nxb_fail
        ld a,1
        ld (.what),a
        call each                               ; from the card
        jp c,nxb_fail
        call nxb_passed
        jr nz,.ok
        call nxb_crc_init
        xor a
        ld (.what),a
        call each                               ; its CRC, once a session
        ld de,nxb_ent + 12
        call nxb_crc_cmp
        jp c,nxb_fail
        call nxb_pass_it
.ok:    nextreg 0x55,PG_BUF
        ld a,(j_n)
        add a,a
        ld c,a
        ld b,0
        ld hl,0xA000                            ; not-address: the page in slot 5
        ld de,j_lens
        push bc
        ldir
        pop hl                                  ; HL = the first stream, within the entry
        push hl
        call lengths
        pop hl
        jp c,nxb_fail
        ld ix,j_lens
.s:     ld (j_at),hl
        ld a,(j_page)
        nextreg 0x54,a
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,PG_BUF
        nextreg 0x55,a                          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000                            ; not-address: the page in slot 4
        call dzx0
        ld a,d
        xor 0xA0                                ; not-address: the end of slot 4
        or e
        jp nz,nxb_fail
        ld hl,(j_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        inc ix
        inc ix
        ld a,(j_page)
        inc a
        ld (j_page),a
        ld a,(j_n)
        dec a
        ld (j_n),a
        jr nz,.s
        or a
        ret
.what:  DB 0

; every 2K of the entry in the buffer, at slot 6, PAGES.WHAT = 1: read from the card, 0: through the CRC. Carry: the card's error
each:   ld hl,(nxb_ent + 8)
        ld (j_left),hl
        ld a,PG_BUF
.p:     nextreg 0x56,a
        ld (nxb_pg),a
        ld hl,0xC000                            ; not-address: the page in slot 6
.k:     push hl
        ld hl,(j_left)
        ld a,(pages.what)
        or a
        ld bc,0x2000                            ; a whole page from the card at once
        jr nz,.w
        ld bc,0x0800
.w:     or a
        sbc hl,bc
        jr nc,.n
        add hl,bc
        ld b,h
        ld c,l
        ld hl,0
.n:     ld (j_left),hl
        pop hl
        ld a,b
        or c
        ret z                                   ; an entry that ends with a page
        push hl
        push bc
        ld a,(pages.what)
        or a
        jr z,.c
        push hl
        pop ix
        call nxb_fread
        jr .t
.c:     call nxb_crc_run
        or a
.t:     pop bc
        pop hl
        ret c
        push hl
        ld hl,(j_left)
        ld a,h
        or l
        pop hl
        ret z
        add hl,bc
        ld a,h
        cp 0xE0                                 ; not-address: slot 6's end
        jr nz,.k
        ld a,(nxb_pg)
        inc a
        jr .p

; J_N streams from HL within the entry, their lengths at J_LENS: each 1 to 8192, together the entry. Carry: not so
lengths: ld ix,j_lens
        ld a,(j_n)
        ld b,a
.l:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z
        add hl,de
        ret c
        dec de
        ld a,d
        cp 0x20                                 ; not-address: a page, high byte
        ccf
        ret c
        inc ix
        inc ix
        djnz .l
        ld de,(nxb_ent + 8)
        or a
        sbc hl,de
        ret z
        scf
        ret

        INCLUDE "lib/dzx0.inc"
        INCLUDE "enduro_racer_pages.asm"
pack_end:
        ASSERT pack_end <= 0xFF40               ; not-address: the reader's stack
        DISPLAY "the pack's reader ends at ",/H,pack_end
        ORG PACKRUN
        jp nxb_run

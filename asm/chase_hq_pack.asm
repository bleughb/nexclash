; Chase H.Q., "Painted scenery": the pack's reader (docs/formats/NXB.md, codec nxc.chase-hq-painted-zx0@2). Page PG_READ, bank 8's lower page, at
; slot 7; the shared reader and this game's job. Called twice at the end of the start-up, first for what the title needs, then for the rest: the whole pack
; comes from the card into memory and stays there.
; J_OK = 1: all of it is there. 0 (no pack, a bad one, the card's error): the game is the original. The file is closed either way: nothing is
; read later.
; kind 0, number 0: a byte each: how many entries of kind 1 there are, and of kind 2; how many of kind 1 come first, and how many last (those whose pages are
; the buffer of all others); a word each: how much the bar grows with a page, 256ths of a column, without and with the voice. kind 1, the painting, and kind 2, Arcade speech: a page's
; number, how many pages, a word each: how long, and as many streams; one of 8192 bytes is the page itself. Only what the menu's lines ask for is read.
PACKRUN EQU 0xFFFD                              ; not-address: the way in
PACKNAME EQU 0xFE00                             ; not-address: 256 bytes: the pack's name, from the loader
j_ok    EQU 0xFFFC                              ; not-address
JPAGES  EQU 10                                  ; pages of memory in an entry
        ORG 0xE000                              ; not-address: slot 7
NXB_MAXE  EQU 32
NXB_BUF   EQU PG_LATE                           ; pages of tiles, which are filled last, from a buffer of two pages of their own
NXB_STACK EQU 0xFFF0                            ; not-address
        INCLUDE "lib/nxb_reader.asm"

j_buf:  DB 0                                    ; the buffer's first page
j_page: DB 0                                    ; where the entry's pages go
j_n:    DB 0                                    ; how many
j_part: DB 0
j_all:  DB 0                                    ; entries of this kind
j_kind: DB 0
j_most: DB 0,0                                  ; entries of both kinds
j_first: DB 0
j_late: DB 0
j_steps: DW 0,0
j_on:   DB 0,0                                  ; and whether they are wanted
j_now:  DB 0                                    ; 1: the first ones, 0: the rest
j_step: DW 0
j_long: DW 0                                    ; the bar, 256ths of a column
j_key:  DB 0                                    ; 0: ENTER has been down since the menu, 1: it is up, 2: pressed again
j_at:   DW 0
j_left: DW 0
j_lens: DS 2 * JPAGES

nxb_job: ld a,e
        ld (j_now),a
        call job
        ld a,(j_now)
        or a
        jr z,.shut
        ld a,(j_ok)
        or a
        ret nz                                  ; the rest is still to come
.shut:  ld a,(nxb_state)
        dec a
        ret nz                                  ; it is not open: no pack, or refused and closed at once
        ld a,2
        ld (nxb_state),a
        jp nxb_open.close
job:    xor a
        ld (j_ok),a
        ld a,(g_paint)
        ld (j_on),a
        ld a,(g_say)
        ld (j_on + 1),a
        call nxb_avail
        ret c
        ld hl,0
        ld b,h
        ld c,l
        call nxb_find
        ret c
        ld de,8
        call nxb_load
        ret c
        nextreg 0x56,NXB_BUF
        ld hl,0xC000                            ; not-address: slot 6
        ld de,j_most
        ld bc,8
        ldir
        ld a,(j_now)
        or a
        jr z,.rest
        ld a,(j_on)
        or a
        jr z,.done
        ld a,(j_first)
        ld c,a
        xor a
        ld b,1
        call .kind
        ret c
.done:  ld a,1
        ld (j_ok),a
        ret
.rest:  ld a,(j_on + 1)
        or a
        ld hl,(j_steps)
        jr z,.r1
        ld hl,(j_steps + 2)
.r1:    ld (j_step),hl
        ld a,(j_on + 1)                         ; the voice before the painting, whose last pages are the buffer
        or a
        jr z,.r2
        ld a,(j_most + 1)
        ld c,a
        xor a
        ld b,2
        call .kind
        ret c
.r2:    ld a,(j_on)
        or a
        jr z,.done
        ld a,(j_most)
        ld c,a
        ld a,(j_first)
        ld b,1
        call .kind
        ret c
        jr .done
; the entries A to C - 1 of kind B
.kind:  ld (j_part),a
        ld a,b
        ld (j_kind),a
        ld a,c
        ld (j_all),a
        or a
        jp z,nxb_fail
        cp NXB_MAXE
        jp nc,nxb_fail
.p:     ld a,(j_part)
        ld c,a
        ld b,0
        ld hl,(j_kind)
        ld h,0
        call nxb_find
        ret c
        ld a,(j_kind)                           ; the painting's last ones are to go where the buffer is
        dec a
        ld a,NXB_BUF
        jr nz,.b
        ld a,(j_late)
        ld c,a
        ld a,(j_most)
        sub c
        ld c,a
        ld a,(j_part)
        cp c
        ld a,NXB_BUF
        jr c,.b
        ld a,PG_COP
.b:     ld (j_buf),a
        call pages
        ret c
        ld a,(j_part)
        inc a
        ld (j_part),a
        ld hl,j_all
        cp (hl)
        jr c,.p
        or a
        ret

; another page is there: the bar grows, and has ENTER, or a pad's first button, been pressed? IX is kept
grow:   ld a,(j_now)
        ld hl,j_on
        dec a
        ret z                                   ; no title yet
        ld a,0xBF
        in a,(0xFE)
        cpl
        and 1
        ld b,a
        in a,(0x1F)
        ld c,a
        inc a
        jr z,.k                                 ; nothing answers there
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 1
        or b
        ld b,a
.k:     ld a,(j_key)
        cp 2
        jr z,.g
        dec b
        jr z,.down
        ld a,1
        jr .k1
.down:  or a
        jr z,.g
        ld a,2
.k1:    ld (j_key),a
.g:     ld a,(hl)
        or a
        ret z                                   ; no title: Arcade speech alone
        ld hl,(j_long)
        ld c,h
        ld de,(j_step)
        add hl,de
        ld (j_long),hl
        ld a,h
        cp BAR_W - 3
        ret nc
        sub c
        ret z
        ld b,a
        ld a,c
        add a,BAR_X + 2
.c:     ld c,a
        rlca
        rlca
        rlca
        and 7
        add a,PG_SET
        nextreg 0x56,a
        ld a,c
        and 0x1F
        or 0xC0                                 ; not-address: slot 6
        ld h,a
        ld l,BAR_Y + 2
        ld a,126                                ; the panel's yellow
        DUP 4
        ld (hl),a
        inc l
        EDUP
        ld a,c
        inc a
        djnz .c
        ret

; the entry just found into its pages. Carry: it is not there as it should be (marked, not read again)
pages:  ld hl,(nxb_ent + 10)
        ld a,h
        or l
        jp nz,nxb_fail
        ld hl,(nxb_ent + 8)
        ld de,8 * 0x2000 - 1
        ld a,(j_buf)
        cp NXB_BUF
        jr z,.l
        ld de,2 * 0x2000
.l:     ex de,hl
        or a
        sbc hl,de
        jp c,nxb_fail                           ; longer than the buffer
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
.ok:    ld a,(j_buf)
        nextreg 0x55,a
        ld hl,(0xA000)                          ; not-address: slot 5
        ld a,l
        ld (j_page),a
        cp PG_SET
        jp c,nxb_fail
        ld a,h
        ld (j_n),a
        or a
        jp z,nxb_fail
        cp JPAGES + 1
        jp nc,nxb_fail
        add a,a
        ld c,a
        ld b,0
        ld hl,0xA002                            ; not-address
        ld de,j_lens
        push bc
        ldir
        pop hl
        inc hl
        inc hl                                  ; HL = the first stream, within the entry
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
        ld e,a
        ld a,(j_buf)
        add a,e
        nextreg 0x55,a                          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000                            ; not-address: slot 4
        ld a,(ix+1)
        cp 0x20                                 ; not-address: a page as it is
        jr nz,.z
        ld bc,0x2000                            ; not-address
        ldir
        jr .u
.z:     call dzx0
.u:     ld a,d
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
        push hl
        call grow
        pop hl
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
        ld a,(j_buf)
.p:     nextreg 0x56,a
        ld (nxb_pg),a
        ld hl,0xC000                            ; not-address: slot 6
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

; Atari ST music: the tunes' frames from PG_MUSIC into ten pages of their own. That page: how many bytes each of them takes, and the streams
tunes_in: ld a,(g_music)
        or a
        ret z
        nextreg 0x55,PG_MUSIC
        ld ix,0xA000                            ; not-address: slot 5
        ld hl,0xA000 + 2 * T_PAGES              ; not-address
        ld a,(p_tune)
        ld b,T_PAGES
.p:     push bc
        push af
        nextreg 0x54,a
        push hl
        ld de,0x8000                            ; not-address: slot 4
        call dzx0
        pop hl
        ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        add hl,de
        pop af
        inc a
        pop bc
        djnz .p
        ret
        INCLUDE "lib/dzx0.inc"
pack_end:
        ASSERT pack_end <= PACKNAME             ; and above that the reader's stack
        ORG PACKRUN
        jp nxb_run

; Shadow Warriors, "Painted scenery": the pack's reader (INCLUDEd by shadow_warriors_painted.asm; docs/formats/NXB.md, codec
; nxc.shadow-warriors-painted-zx0@1). Page 16, bank 8's lower page, at slot 7; the shared reader and this game's job.
; Called from the silhouettes' page while a round loads (PICTURES, shadow_warriors_shapes.asm) with E = the round, + 8 its last enemy's part.
; The street of the round and the patterns of both parts come from the card once and stay: the last enemy's part and a new life read nothing.
; J_OK = 1: the round's pictures are in memory and its colours are set. 0 (no pack, a bad one, the card's error): the round is not painted.
; All of it runs in the time the round's own unpacking leaves (s_tick, called more than once a frame).
PACKRUN EQU 0xFFFD                              ; not-address: the way in
j_ok    EQU 0xFFFC                              ; not-address
NBUF    EQU 5                                   ; pages of the buffer
JPAGES  EQU 6                                   ; pages of the street in an entry
JSTREET EQU 62
JOPEN   EQU 46                                  ; from here on a page of the street has the panel in its other 64 lines

        MMU 7,PG_READ
        ORG 0xE000                              ; not-address: slot 7
NXB_MAXE  EQU 80
NXB_BUF   EQU PG_BUF
NXB_STACK EQU 0xFFF0                            ; not-address
        INCLUDE "lib/nxb_reader.asm"

j_have: DB 0xFF                                 ; the round in memory
j_round: DB 0
j_page: DB 0                                    ; where the entry's pages go
j_n:    DB 0                                    ; how many
j_part: DB 0
j_panel: DB 0                                   ; 1: the panel's entry
j_to:   DB 0                                    ; the page a stream goes to
j_at:   DW 0
j_left: DW 0
j_lens: DS 2 * JPAGES

nxb_job: xor a
        ld (j_ok),a
        call nxb_avail
        ret c
        ld a,e
        ld (j_round),a
        nextreg 0x54,PG_PNT
        ld a,(p_pan + 0x8000)                   ; not-address: slot 4
        or a
        call z,panel                            ; once a session: the round's loads leave it alone
        ret c
        ld a,(j_round)
        and 7
        ld hl,j_have
        cp (hl)
        jr z,.have
        ld (hl),0xFF
        call round
        ret c
        ld a,(j_round)
        and 7
        ld (j_have),a
.have:  nextreg 0x54,PG_PNT                     ; the hooks' page: which part, and no pattern in a slot yet
        ld a,(j_round)
        and 8
        ld hl,T_DIR
        ld de,T_SPR
        jr z,.first
        ld hl,T_DIR2
        ld de,T_SPR2
.first: ld (p_dir + 0x8000),hl                  ; not-address: slot 4
        ld (p_pal + 0x8000),de                  ; not-address
        ld hl,PSLOT + 0x8000                    ; not-address
        ld de,PSLOT + 0x8001                    ; not-address
        ld bc,1023
        ld (hl),0xFF
        ldir
        ld hl,PKEYHI + 0x8000                   ; not-address
        ld de,PKEYHI + 0x8001                   ; not-address
        ld bc,NSPR - 1
        ld (hl),0xFF
        ldir
        nextreg 0x4B,0                          ; a sprite's empty dot
        ld a,1
        ld (p_on + 0x8000),a                    ; not-address
        ld (p_pals + 0x8000),a                  ; not-address: the first picture sets the round's colours
        ld (j_ok),a
        ret

; the panel: its picture into the lines that the street's last 16 pages leave free, its small pictures, its colours (Layer 2's second
; palette) and the Copper's list. Carry: it is not there
panel:  ld hl,1
        ld bc,0
        call nxb_find
        ret c
        ld a,1
        ld (j_panel),a
        xor a
        ld b,4
        call pages
        ld a,0
        ld (j_panel),a
        ret c
        nextreg 0x55,PG_ART
        ld bc,0x243B                            ; the beam behind the view: nothing of the panel is half there
        ld de,0
.w:     dec de
        ld a,d
        or e
        jr z,.go
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        dec b
        cp 200
        jr c,.w
.go:    nextreg 0x62,0                          ; the Copper stands
        nextreg 0x43,0x54                       ; Layer 2's second palette: to write, and on show
        nextreg 0x40,0
        ld hl,A_PAL + 0xA000                    ; not-address: slot 5
        ld b,80
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x61,0
        ld hl,copper
        ld b,copper_end - copper
.l:     ld a,(hl)
        inc hl
        nextreg 0x60,a
        djnz .l
        nextreg 0x70,0x10                       ; 320 x 256
        nextreg 0x12,PG_PAN / 2
        nextreg 0x16,288 - 256
        nextreg 0x71,1
        nextreg 0x17,160
        nextreg 0x1C,1
        nextreg 0x18,16
        nextreg 0x18,143
        nextreg 0x18,32
        nextreg 0x18,111
        nextreg 0x62,0xC0                       ; from the top in every frame
        ld bc,0x123B
        ld a,L2_ON
        out (c),a
        nextreg 0x54,PG_PNT
        ld a,1
        ld (p_pan + 0x8000),a                   ; not-address
        ld (p_all + 0x8000),a                   ; not-address: lives and energy all to be drawn
        ld hl,p_dig + 0x8000                    ; not-address
        ld b,32
.d:     ld (hl),0
        inc hl
        djnz .d
        or a
        ret
; the panel's first 64 lines are lines 192 to 255 of page 80 on, its last 16 lines 192 to 207 of page 88 on; the view between
copper: DB 0x80 | 34 << 1, 63                   ; WAIT right of the picture, line 63
        DB 0x12, PG_PAN / 2 + 4, 0x17, 96
        DB 0x80 | 34 << 1, 79
        DB 0x43, 0x10
c_view: DB 0x12, 0, 0x16, 0, 0x71, 0, 0x17, 0, 0x1C, 1, 0x18, 24, 0x18, 131, 0x18, 112, 0x18, 0       ; 0: no line of the street
c_viewe: DB 0x80 | 34 << 1, 191
        DB 0x43, 0x14, 0x12, PG_PAN / 2, 0x16, 288 - 256, 0x71, 1, 0x17, 160, 0x1C, 1, 0x18, 16, 0x18, 143, 0x18, 32, 0x18, 111
        DB 0xFF, 0xFF
copper_end:
C_VIEW  EQU c_view - copper
C_LAST  EQU c_viewe - copper - 1                ; the street's last line

; the round's tables and its street. Carry: not all of it is there
round:  ld a,(j_round)
        and 7
        ld c,a
        ld b,0
        ld hl,0                                 ; kind 0: the round's tables
        call nxb_find
        ret c
        ld a,PG_TAB
        ld b,1
        call pages
        ret c
        xor a
.p:     ld (j_part),a
        ld c,a
        ld a,(j_round)
        and 7
        swapnib                                 ; kind 2: round x 16 + part
        or c
        ld c,a
        ld b,0
        ld hl,2
        call nxb_find
        ret c
        ld a,(j_part)
        ld e,a
        ld d,JPAGES
        mul d,e
        ld a,JSTREET
        sub e
        cp JPAGES
        jr c,.n
        ld a,JPAGES
.n:     ld b,a
        ld a,e
        add a,PG_ST
        call pages
        ret c
        ld a,(j_part)
        inc a
        cp (JSTREET + JPAGES - 1) / JPAGES
        jr c,.p
        or a
        ret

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
        call s_tick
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
        ld hl,0xA000                            ; not-address: slot 5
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
        call target
        ld (j_to),a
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
        ld de,0x8000                            ; not-address: slot 4
        ex af,af'
        ld a,NTOK
        ex af,af'
        call unzx
        call s_tick
        ld a,(j_panel)
        or a
        ld bc,0xA000                            ; not-address: the end of slot 4
        jr nz,.whole
        ld a,(j_to)
        cp PG_UNP
        jr nz,.whole
        ld bc,0x8000 + 32 * 192                 ; not-address
.whole: ex de,hl
        or a
        sbc hl,bc
        jp nz,nxb_fail
        call spread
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

; the page that the stream for J_PAGE is unpacked into -> A
target: ld a,(j_panel)
        or a
        ld a,(j_page)
        jr z,.r
        cp 3
        ld a,PG_ART
        ret z
.u:     ld a,PG_UNP
        ret
.r:     cp PG_ST + JOPEN
        jr nc,.u
        ret
; what lies in PG_UNP to its lines
spread: ld a,(j_to)
        cp PG_UNP
        ret nz
        ld hl,0x8000                            ; not-address: slot 4
        ld a,(j_panel)
        or a
        ld a,(j_page)
        ld bc,1 * 256 + 192                     ; pages, lines
        ld e,0
        jr z,.p
        ld bc,4 * 256 + 64
        ld e,192
        cp 1
        ld a,PG_PAN
        jr c,.p
        ld a,PG_PAN + 4
        jr z,.p
        ld bc,8 * 256 + 16
        ld a,PG_PAN + 8
.p:     push bc
        push af
        nextreg 0x55,a
        ld d,0xA0                               ; not-address: slot 5
        ld b,32
.c:     push bc
        push de
        ld b,0
        ldir
        pop de
        pop bc
        inc d
        djnz .c
        call s_tick
        pop af
        inc a
        pop bc
        djnz .p
        ret

; every 2K of the entry in the buffer, at slot 6, PAGES.WHAT = 1: read from the card, 0: through the CRC. Carry: the card's error
each:   ld hl,(nxb_ent + 8)
        ld (j_left),hl
        ld a,PG_BUF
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
        call s_tick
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

; ZX0's decoder (lib/dzx0.inc, Einar Saukas and Urusergi, BSD-3-Clause) with a look at the clock every NTOK tokens (A': still to come)
NTOK    EQU 128
unzx:   ld bc,0xFFFF
        push bc
        inc bc
        ld a,0x80
.lit:   call .elias
        ldir
        add a,a
        jr c,.new
        call .elias
.copy:  ex (sp),hl
        push hl
        add hl,de
        ldir
        pop hl
        ex (sp),hl
        add a,a
        jr nc,.lit
.new:   ex af,af'
        dec a
        call z,.clock
        ex af,af'
        pop bc
        ld c,0xFE
        call .loop
        inc c
        ret z
        ld b,c
        ld c,(hl)
        inc hl
        rr b
        rr c
        push bc
        ld bc,1
        call nc,.back
        inc bc
        jr .copy
.elias: inc c
.loop:  add a,a
        jr nz,.skip
        ld a,(hl)
        inc hl
        rla
.skip:  ret c
.back:  add a,a
        rl c
        rl b
        jr .loop
.clock: call s_tick
        ld a,NTOK
        ret
pack_end:
        ASSERT pack_end <= 0xFF40               ; not-address: the reader's stack
        DISPLAY "the pack's reader ends at ",/H,pack_end
        ORG PACKRUN
        jp nxb_run
